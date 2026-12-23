"""LG webOS TV surucusu — yerel ag, HA'siz (aiowebostv kutuphanesi).

Baglanti (dikis noktasi _tv): kullanici eylemi (panel, ses, rutin) TEK
kalici oturum acar (_Oturum: kendi asyncio dongusu olan tek is parcacigi,
tek WebOsClient). Oturum son kullanici eyleminden BOSTA_SN sonra kendiliginden
kapanir; bosta sayacini YALNIZ kullanici eylemi (_dokun) sifirlar — durum()
ve saglik() sifirlamaz, yoksa TV baglantisi hic kapanmazdi. Oturum acik
degilken durum() / saglik() bugunku gibi "baglan -> oku -> kop" yapar ve
arkada oturum birakmaz. Olculen fark (sahte TV): bir tus 110 ms -> 0.1 ms.

Kurulum: once `python -m ev.arac.webos_esle <ip>` — TV ekraninda onay cikar,
anahtar ev/gizli.json'a (webos_anahtar), MAC'ler cihazlar.json'a yazilir.

Kayit alanlari (cihazlar.json): adres, mac, ops. acilis_uygulamasi,
acilis_ses_cikisi, sabit_uygulamalar (panelin uygulama serididen once gelen
uygulamalarin ADLARI, sirayla; yoksa SABIT_UYGULAMALAR. TV'nin kendi
listesiyle ad eslesmesiyle bulunur, kimlik yazilmaz).

Dokunmatik yuzey: isaretci(islemler) — eylem DEGIL (surucu._LISTE_DISI;
rutin, ses, genel yaprak gormez), POST /isaretci/<kimlik> cagirir. Sirali
toplu liste; tamsayiya yuvarlanir, artik bir sonraki pakete tasinir, buyuk
adim eksen basina ISARETCI_PARCA'lik parcalara bolunur. TV'ye ulasilamazsa
KAPALI_HATIRLA_SN boyunca yeniden denenmez (yalniz bu yolda: her paket 3 sn
beklemesin).

Uygulama listesi ve logolar: durum() TV'nin abonelik halinden listeyi alir,
SimgeDeposu'na (depo DISINDA, durum klasorunde: guncelleme silmez)
yazar ve eksik logolari arka planda YALNIZ TV'nin kendi adresinden indirir
(yonlendirme yok, en cok SIMGE_SINIRI bayt, PNG/JPEG imzasi denetlenir).
menu() ve logo() yalniz bellekten/diskten okur, TV'ye gitmez: TV kapaliyken
ve internet yokken de calisir. Yanitlarda adres/URL yoktur.

Bilinen sinir: ac() Wake-on-LAN'dir, yanit gelmez; TV ayarinda "Wake on LAN"
/ "Wi-Fi ile ac" kapaliysa hicbir sey olmaz ve bunu buradan goremeyiz.
"""
import asyncio
import concurrent.futures
import hashlib
import json
import math
import os
import ssl
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from ev.surucu import KAPALI, Surucu, kaydet

SES_ADIMI = 5
BAGLANTI_ZAMANASIMI_SN = 3.0
# ac() sonrasi varsayilan uygulama (cihaz kaydinda "acilis_uygulamasi"):
ACILIS_YOKLAMA_SN = 1.0   # acik TV bu surede cevap verir; vermezse kapaliydi
ACILIS_BEKLEME_SN = 45.0  # TV'nin acilip uygulama acabilir hale gelmesi icin ust sinir
ACILIS_ARALIK_SN = 1.5
KAPANIS_BEKLEME_SN = 0.1  # olculdu: 0 -> soket sizar, 0.05 yetiyor; pay birakildi
# kalici oturum
BOSTA_SN = 120.0          # son kullanici eyleminden bu kadar sonra kopar
BOSTA_DENETIM_SN = 1.0
ISLEM_UST_SN = 25.0       # tek islemin (baglanma dahil) en uzun beklenecegi ek sure
KAPALI_HATIRLA_SN = 5.0   # imlec yolu: ulasilamayan TV bu sure yeniden denenmez
# dokunmatik yuzey
ISARETCI_PARCA = 40       # tek mesajda eksen basina en cok (buyuk adim dogrusal degil)
ISARETCI_EN_COK = 64      # bir paketteki adim sayisi
ISARETCI_SINIR = 4000     # tek adimda |dx|, |dy| ust siniri
METIN_SINIRI = 200        # tek "yaz" adimindaki harf
# Paketle gidebilen kumanda tuslari (soket mesajina ad olarak girer: yalniz
# bu sabit liste, serbest metin ASLA).
ISARETCI_TUSLARI = frozenset((
    "UP", "DOWN", "LEFT", "RIGHT", "ENTER", "BACK", "HOME", "EXIT", "QMENU",
    "MENU", "INFO", "PLAY", "PAUSE", "STOP", "REWIND", "FASTFORWARD"))
# uygulama logolari
SIMGE_SINIRI = 256 * 1024
SIMGE_ZAMANASIMI_SN = 5.0
SIMGE_YENIDEN_SN = 600.0  # indirilemeyen logo bu sure sonra yeniden denenir
SIMGE_EN_COK = 120        # en cok bu kadar uygulamanin logosu tutulur
LISTE_TAZE_SN = 30.0      # menu()'nun "taze" saydigi liste yasi
SABIT_UYGULAMALAR = ("Plex", "Smart IPTV", "YouTube", "Netflix")

# Ekran klavyesi (aiowebostv'de yardimci metot yok, uc sabitleri var)
IME_YAZ = "com.webos.service.ime/insertText"
IME_SIL = "com.webos.service.ime/deleteCharacters"
IME_ENTER = "com.webos.service.ime/sendEnterKey"

# Soylenis -> webOS ses cikisi. (HDMI eARC'li soundbar = external_arc)
SES_CIKISLARI = {
    "soundbar": "external_arc", "ses sistemi": "external_arc",
    "arc": "external_arc", "external_arc": "external_arc",
    "tv": "tv_speaker", "televizyon": "tv_speaker",
    "tv hoparloru": "tv_speaker", "hoparlor": "tv_speaker",
    "tv_speaker": "tv_speaker",
    "optik": "external_optical", "external_optical": "external_optical",
}
# webOS ses cikisi -> durum()'da gorunen ad. Panel secenekleriyle
# (EYLEM_BILGI "oneriler": soundbar / tv) AYNI sozluk: secili cikis panelde
# isaretlenebilsin. Her ad ses_cikisi()'nin kabul ettigi bir degerdir;
# tabloda olmayan cikis (bluetooth, kulaklik...) TV'nin verdigi adla kalir.
CIKIS_ADLARI = {"external_arc": "soundbar", "tv_speaker": "tv",
                "external_optical": "optik"}

_TR_INDIR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")

# Turkce soylenis -> kumanda tusu. Kutuphanenin Ingilizce adlari da gecerli.
TUS_ADLARI = {
    "yukari": "UP", "asagi": "DOWN", "sol": "LEFT", "sag": "RIGHT",
    "tamam": "ENTER", "sec": "ENTER", "geri": "BACK", "anaekran": "HOME",
    "cikis": "EXIT", "menu": "MENU", "bilgi": "INFO", "rehber": "GUIDE",
}


# Uygulama listesinde gorunmeyen sistem ekranlari (durum() icin okunur ad).
SISTEM_EKRANLARI = {"com.webos.app.home": "Ana ekran",
                    "com.webos.app.livetv": "Canlı TV"}


class TvKapali(RuntimeError):
    """TV'ye ulasilamadi — buyuk olasilikla kapali (ariza degil)."""
    cihaz_kapali = True     # sunucu POST /isaretci'de 503 + "kapali" der


class EslesmeHatasi(RuntimeError):
    """TV eslestirme anahtarini reddetti — yeniden eslestirmek gerekir."""


def _sade(metin):
    """Karsilastirma icin: kucuk harf, Turkce harfler duzlestirilmis,
    harf/rakam disi her sey atilmis ("Ana Ekran" -> "anaekran")."""
    metin = str(metin).translate(_TR_INDIR).lower()
    metin = metin.translate(str.maketrans("ıçğöşü", "icgosu"))
    return "".join(h for h in metin if h.isalnum())


def _adla_bul(soylenen, adaylar):
    """adaylar: [(ad, deger)]. Once tam esitlik, sonra parca eslesmesi
    ("prime" ~ "Prime Video", "Prime Video'yu" ~ "Prime Video").
    Bulamazsa None."""
    aranan = _sade(soylenen)
    if not aranan:
        return None
    for ad, deger in adaylar:
        if _sade(ad) == aranan:
            return deger
    if len(aranan) < 3:
        return None  # "t" gibi kirpik STT ciktisi her seye uymasin
    for ad, deger in adaylar:
        sade = _sade(ad)
        if sade and (aranan in sade or sade in aranan):
            return deger
    return None


# --- dokunmatik yuzey paketi ---

def _sayi(v):
    if (isinstance(v, bool) or not isinstance(v, (int, float))
            or not math.isfinite(v) or abs(v) > ISARETCI_SINIR):
        raise ValueError("işaretçi adımı geçersiz sayı taşıyor")
    return float(v)


def isaretci_coz(islemler):
    """Paneldeki toplu listeyi denetler -> [(tur, ...)]. Gecersiz her sey
    ValueError (TV'ye hicbir sey gitmeden). Bicim:
      ["m", dx, dy]  imleci kaydir      ["c"]          tikla
      ["s", dx, dy]  sayfayi kaydir     ["b", "BACK"]  kumanda tusu
      ["t", "abc"]   TV'deki yazi kutusuna yaz
      ["d", 3]       son harfleri sil   ["e"]          Enter"""
    if not isinstance(islemler, list) or len(islemler) > ISARETCI_EN_COK:
        raise ValueError("işaretçi paketi en çok %d adımlık bir liste olmalı"
                         % ISARETCI_EN_COK)
    adimlar = []
    for o in islemler:
        if not isinstance(o, (list, tuple)) or not o or not isinstance(o[0], str):
            raise ValueError("işaretçi adımı tanınmadı")
        tur, arg = o[0], list(o[1:])
        if tur in ("m", "s") and len(arg) == 2:
            adimlar.append((tur, _sayi(arg[0]), _sayi(arg[1])))
        elif tur in ("c", "e") and not arg:
            adimlar.append((tur,))
        elif tur == "b" and len(arg) == 1 and arg[0] in ISARETCI_TUSLARI:
            adimlar.append((tur, arg[0]))
        elif (tur == "t" and len(arg) == 1 and isinstance(arg[0], str)
              and 0 < len(arg[0]) <= METIN_SINIRI
              and all(ord(h) >= 32 and h != "\x7f" for h in arg[0])):
            adimlar.append((tur, arg[0]))
        elif (tur == "d" and len(arg) == 1 and isinstance(arg[0], int)
              and not isinstance(arg[0], bool) and 0 < arg[0] <= METIN_SINIRI):
            adimlar.append((tur, arg[0]))
        else:
            raise ValueError("işaretçi adımı tanınmadı")
    return adimlar


def parcala(ix, iy, parca=ISARETCI_PARCA):
    """Tamsayi adimi eksen basina en cok `parca`lik esit parcalara boler
    (toplam korunur)."""
    n = max(1, -(-max(abs(ix), abs(iy)) // parca))
    for i in range(n):
        ax = ix * (i + 1) // n - ix * i // n
        ay = iy * (i + 1) // n - iy * i // n
        if ax or ay:
            yield ax, ay


# --- uygulama listesi ve logolar (depo disinda, durum klasorunde) ---

def simge_dizini(ortam=os.environ):
    """Logolarin klasoru: zamanlayici.durum_dosyasi ile ayni kural
    (HAALAND_DURUM_DIZINI > XDG_STATE_HOME > ~/.local/state, alt klasor
    haaland). kurulum/kur.sh kurulumunda
    /var/lib/haaland/.local/state/haaland/tv-simge: servis kullanicisinin
    StateDirectory'si, guncelleme dokunmaz."""
    ozel = ortam.get("HAALAND_DURUM_DIZINI")
    if ozel:
        return Path(ozel) / "tv-simge"
    xdg = ortam.get("XDG_STATE_HOME")
    taban = Path(xdg) if xdg else Path.home() / ".local" / "state"
    return taban / "haaland" / "tv-simge"


def simge_turu(bayt):
    """PNG / JPEG imzasi -> icerik turu; baska her sey None."""
    if bayt.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if bayt.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


class SimgeDeposu:
    """Bir TV'nin uygulama listesi + logolari. Dosya adlari uygulama
    kimliginin ozetinden (sha1) uretilir; istekten gelen hicbir sey dosya
    yoluna girmez: logo once liste.json'daki sozlukte aranir. Yazma
    atomiktir; disk hatasi sessizce yutulur (logo yalniz bezemedir)."""

    def __init__(self, dizin):
        self.dizin = Path(dizin)
        self._kilit = threading.Lock()
        self._bellek = None

    def _oku(self):
        if self._bellek is None:
            try:
                veri = json.loads((self.dizin / "liste.json").read_text("utf-8"))
            except (OSError, ValueError):
                veri = {}
            if not isinstance(veri, dict):
                veri = {}
            for alan, bos in (("uygulamalar", []), ("girisler", []),
                              ("simgeler", {})):
                if not isinstance(veri.get(alan), type(bos)):
                    veri[alan] = bos
            self._bellek = veri
        return self._bellek

    def _yaz(self, veri):
        try:
            self.dizin.mkdir(parents=True, exist_ok=True)
            gecici = self.dizin / "liste.json.yeni"
            gecici.write_text(json.dumps(veri, ensure_ascii=False), "utf-8")
            os.replace(gecici, self.dizin / "liste.json")
        except OSError as hata:
            print("webos: logo listesi yazilamadi:", type(hata).__name__)

    def liste(self):
        with self._kilit:
            v = self._oku()
            return {"uygulamalar": list(v["uygulamalar"]),
                    "girisler": list(v["girisler"])}

    def liste_yaz(self, uygulamalar, girisler):
        with self._kilit:
            v = dict(self._oku(), uygulamalar=uygulamalar, girisler=girisler)
            self._bellek = v
            self._yaz(v)

    def simgeli(self):
        with self._kilit:
            return set(self._oku()["simgeler"])

    def simge(self, kimlik):
        """(bayt, tur) | None."""
        with self._kilit:
            dosya = self._oku()["simgeler"].get(kimlik)
        if not isinstance(dosya, str) or "/" in dosya or dosya.startswith("."):
            return None
        try:
            bayt = (self.dizin / dosya).read_bytes()
        except OSError:
            return None
        tur = simge_turu(bayt)
        return (bayt, tur) if tur and len(bayt) <= SIMGE_SINIRI else None

    def simge_yaz(self, kimlik, bayt):
        tur = simge_turu(bayt)
        if not tur or len(bayt) > SIMGE_SINIRI:
            return False
        dosya = (hashlib.sha1(kimlik.encode("utf-8")).hexdigest()[:20]
                 + (".png" if tur == "image/png" else ".jpg"))
        with self._kilit:
            try:
                self.dizin.mkdir(parents=True, exist_ok=True)
                gecici = self.dizin / (dosya + ".yeni")
                gecici.write_bytes(bayt)
                os.replace(gecici, self.dizin / dosya)
            except OSError as hata:
                print("webos: logo yazilamadi:", type(hata).__name__)
                return False
            v = self._oku()
            v["simgeler"] = dict(v["simgeler"], **{kimlik: dosya})
            self._yaz(v)
        return True


class _YonlendirmeYok(urllib.request.HTTPRedirectHandler):
    """Logo isteginde yonlendirme izlenmez (TV disina cikilmasin)."""

    def redirect_request(self, *args, **kwargs):
        return None


def _simge_url(uygulama):
    """listLaunchPoints kaydindan logo adresi: largeIcon, yoksa icon."""
    for alan in ("largeIcon", "icon"):
        url = uygulama.get(alan)
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return url
    return None


# --- kalici oturum ---

class _Oturum:
    """Tek TV'ye kalici baglanti. Kendi asyncio dongusu olan TEK is
    parcacigi, ilk kullanimda baslar (kurulurken hicbir sey baslamaz);
    istemci ve kilitler o dongunun icinde kurulur (WebOsClient __init__
    calisan donguyu ister).

    kur(zamanasimi) -> istemci   (dongu icinde cagrilir)
    baglan(istemci)              async; TvKapali / EslesmeHatasi firlatir
    adres()                      su anki kayit adresi (degisirse yeniden baglanir)
    """

    def __init__(self, kur, baglan, adres, saat=time.monotonic,
                 bosta_sn=BOSTA_SN, denetim_sn=BOSTA_DENETIM_SN):
        self._kur, self._baglan, self._adres = kur, baglan, adres
        self._saat, self.bosta_sn, self.denetim_sn = saat, bosta_sn, denetim_sn
        self._son_dokunus = None
        self._istemci = None
        self._ucusta = 0
        self._son_hata = None          # (deneme no, hata): son basarisiz baglanma
        self._deneme = 0               # baglanma denemesi sayaci
        self._deneniyor = False
        self._dongu = None
        self._baglanma = None
        self._bekci = None
        self._kilit = threading.Lock()
        self.baglanma_sayisi = 0

    # --- is parcacigi disindan ---

    def dokun(self):
        """Kullanici eylemi: bosta sayaci sifirlanir."""
        self._son_dokunus = self._saat()

    def taze_mi(self):
        son = self._son_dokunus
        return son is not None and self._saat() - son < self.bosta_sn

    def bagli_mi(self):
        ist = self._istemci
        try:
            return ist is not None and bool(ist.is_connected())
        except Exception:
            return False

    def _dongu_al(self):
        with self._kilit:
            if self._dongu is None:
                dongu = asyncio.new_event_loop()
                hazir = threading.Event()

                def kos():
                    asyncio.set_event_loop(dongu)
                    dongu.call_soon(hazir.set)
                    try:
                        dongu.run_forever()
                    finally:
                        dongu.close()
                threading.Thread(target=kos, daemon=True,
                                 name="webos-oturum").start()
                hazir.wait()
                asyncio.run_coroutine_threadsafe(self._hazirla(), dongu).result()
                self._dongu = dongu
            return self._dongu

    async def _hazirla(self):
        self._baglanma = asyncio.Lock()
        self._bekci = asyncio.ensure_future(self._bosta_bekci())

    def calistir(self, islem, zamanasimi):
        """islem(istemci) coroutine'ini oturumda kosar (gerekirse baglanir)."""
        is_ = asyncio.run_coroutine_threadsafe(
            self._kos(islem, zamanasimi), self._dongu_al())
        try:
            return is_.result(zamanasimi + ISLEM_UST_SN)
        except concurrent.futures.TimeoutError:
            is_.cancel()
            raise RuntimeError("televizyon cevap vermedi") from None

    def kapat(self):
        """Oturumu ve is parcacigini durdurur (testler, kapanis)."""
        with self._kilit:
            dongu, self._dongu = self._dongu, None
        if dongu is None:
            return
        async def bitir():
            if self._bekci is not None:
                self._bekci.cancel()
            ist, self._istemci = self._istemci, None
            if ist is not None:
                await self._istemciyi_kapat(ist)
        try:
            asyncio.run_coroutine_threadsafe(bitir(), dongu).result(10)
        finally:
            dongu.call_soon_threadsafe(dongu.stop)

    # --- dongu icinde ---

    async def _kos(self, islem, zamanasimi):
        # Su an suren bir deneme varsa onun sonucu bu cagri icin de gecerli.
        gordugu = self._deneme - (1 if self._deneniyor else 0)
        self._ucusta += 1
        try:
            tv = await self._bagli(zamanasimi, gordugu)
            try:
                return await islem(tv)
            except (TvKapali, EslesmeHatasi):
                raise
            except Exception as hata:
                # TV islem sirasinda gitti (kapandi, agdan dustu)
                if not self.bagli_mi():
                    raise TvKapali("televizyona ulasilamadi (kapali olabilir)") \
                        from hata
                raise
        finally:
            self._ucusta -= 1

    async def _bagli(self, zamanasimi, gordugu):
        async with self._baglanma:
            ist = self._istemci
            if (ist is not None and self.bagli_mi()
                    and getattr(ist, "host", None) == self._adres()):
                return ist
            if ist is not None:
                self._istemci = None
                await self._istemciyi_kapat(ist)
            # Bu cagri beklerken baska biri denedi ve basaramadi: ayni sonuc
            # (siradaki her cagri 3 sn daha beklemesin).
            if self._son_hata is not None and self._son_hata[0] > gordugu:
                raise self._son_hata[1]
            self._deneme += 1
            self._deneniyor = True
            ist = self._kur(zamanasimi)
            try:
                await self._baglan(ist)
            except Exception as hata:
                self._son_hata = (self._deneme, hata)
                try:
                    await ist.disconnect()
                except Exception:
                    pass
                raise
            finally:
                self._deneniyor = False
            self._son_hata = None
            self._istemci = ist
            self.baglanma_sayisi += 1
            return ist

    async def _istemciyi_kapat(self, ist):
        try:
            await ist.disconnect()
        except Exception:
            pass
        # Sifreli (wss) soketin kapanisi dongunun birkac turunu ister.
        await asyncio.sleep(KAPANIS_BEKLEME_SN)

    async def bostaysa_kop(self):
        """Son kullanici eyleminden bosta_sn gectiyse ve ucusta islem yoksa
        baglantiyi kapatir -> kapatti mi."""
        if self._istemci is None or self._ucusta or self.taze_mi():
            return False
        async with self._baglanma:
            if self._ucusta or self.taze_mi():
                return False
            ist, self._istemci = self._istemci, None
        if ist is None:
            return False
        await self._istemciyi_kapat(ist)
        return True

    async def _bosta_bekci(self):
        while True:
            await asyncio.sleep(self.denetim_sn)
            try:
                await self.bostaysa_kop()
            except Exception as hata:      # bekci olmesin
                print("webos: oturum kapatilamadi:", type(hata).__name__)


@kaydet("webos")
class WebosSurucu(Surucu):
    EYLEM_BILGI = {
        "ses_cikisi": {
            "etiket": "Ses çıkışı", "tip": "secenek", "grup": "diger",
            "oneriler": [("Soundbar", "soundbar"), ("TV hoparlörü", "tv")]},
        "ekran": {
            "etiket": "Ekran", "tip": "secenek", "grup": "diger",
            "oneriler": [("Açık", "ac"), ("Kapalı, ses sürsün", "kapat")]},
        "ses_arti": {"etiket": "Ses bir adım +", "grup": "diger"},
        "ses_eksi": {"etiket": "Ses bir adım −", "grup": "diger"},
        "geri_sar": {"etiket": "Geri sar", "grup": "diger"},
        "ileri_sar": {"etiket": "İleri sar", "grup": "diger"},
    }
    BOSTA_SN = BOSTA_SN
    BOSTA_DENETIM_SN = BOSTA_DENETIM_SN

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        if not cihaz.get("adres"):
            raise ValueError("webos cihazi icin adres (IP) gerekli")
        if not gizli.get("webos_anahtar"):
            raise ValueError("TV eslestirilmemis: once "
                             "`python -m ev.arac.webos_esle <ip>` calistir")
        self._oturum = None
        self._kurulum_kilidi = threading.Lock()
        self._isaretci_kilidi = threading.Lock()
        self._artik = [0.0, 0.0]         # imlec: yuvarlamadan kalan
        self._kaydirma_artik = [0.0, 0.0]
        self._kapali_bitis = 0.0         # imlec yolu: bu ana dek "kapali"
        self._depo = None
        self._depo_kilidi = threading.Lock()
        self._liste = None               # son uygulama/giris listesi (bellek)
        self._liste_ani = None
        self._simge_urlleri = {}
        self._simge_basarisiz = {}       # kimlik -> son deneme ani
        self._simge_isi = False

    # --- dikis noktalari (testler bunlari sahteler) ---

    def _istemci_kur(self, zamanasimi):
        """Yeni (bagli olmayan) istemci; calisan bir asyncio dongusunde."""
        import aiowebostv  # tembel: yalniz gercek kullanimda gerekli
        return aiowebostv.WebOsClient(
            self.cihaz["adres"], self.gizli["webos_anahtar"],
            connect_timeout=zamanasimi)

    async def _baglan(self, istemci):
        """istemci.connect(); kutuphane hatalari bizim iki hataya cevrilir."""
        import aiowebostv
        try:
            bagli = await istemci.connect()
        except aiowebostv.WebOsTvPairError as hata:
            raise EslesmeHatasi(
                "TV eslestirme anahtarini reddetti; "
                "`python -m ev.arac.webos_esle` ile yeniden esle") from hata
        except aiowebostv.WebOsTvConnectionError as hata:
            raise TvKapali("televizyona ulasilamadi (kapali olabilir)") \
                from hata
        if bagli is False:
            raise TvKapali("televizyona ulasilamadi (baglanti durduruldu)")

    def _oturum_al(self):
        with self._kurulum_kilidi:
            if self._oturum is None:
                self._oturum = _Oturum(
                    self._istemci_kur, self._baglan,
                    adres=lambda: self.cihaz.get("adres"),
                    saat=lambda: self._saat(), bosta_sn=self.BOSTA_SN,
                    denetim_sn=self.BOSTA_DENETIM_SN)
            return self._oturum

    def _dokun(self):
        """Kullanici eylemi: kalici oturum acik kalsin / acilsin."""
        self._oturum_al().dokun()

    def _tv(self, islem, zamanasimi=None):
        """islem(istemci) -> sonuc. Yakinda kullanici eylemi olduysa (ya da
        oturum zaten acikken) kalici oturumdan; yoksa bugunku gibi baglan ->
        islem -> kop (arkada oturum kalmaz)."""
        sure = zamanasimi or BAGLANTI_ZAMANASIMI_SN
        oturum = self._oturum_al()
        if oturum.taze_mi() or oturum.bagli_mi():
            return oturum.calistir(islem, sure)
        return self._tek_sefer(islem, sure)

    def _tek_sefer(self, islem, sure):
        async def kos():
            istemci = self._istemci_kur(sure)
            await self._baglan(istemci)
            try:
                return await islem(istemci)
            finally:
                await istemci.disconnect()
                # Sifreli (wss) baglantinin soketi kapanisi dongunun birkac
                # turunda tamamlar; hemen cikilirsa soket acik kalir (canli
                # denemede ResourceWarning — uzun kosan sunucuda fd sizintisi).
                await asyncio.sleep(KAPANIS_BEKLEME_SN)
        return asyncio.run(kos())

    def _uyandir(self, maclar):
        async def kos():
            import aiowebostv
            istemci = aiowebostv.WebOsClient(self.cihaz["adres"])
            await istemci.turn_on(mac_addresses=maclar)
        asyncio.run(kos())

    def _arkada(self, islev):
        """Uzun isi arka planda kosar (ac() beklemesin)."""
        threading.Thread(target=islev, daemon=True).start()

    def _simge_indir(self, url):
        """Logonun baytlari (en cok SIMGE_SINIRI + 1). Adresi _simge_al
        denetler; yonlendirme izlenmez, vekil kullanilmaz. TV'nin wss/https
        sertifikasi kendinden imzalidir (aiowebostv de dogrulamaz)."""
        baglam = ssl.create_default_context()
        baglam.check_hostname = False
        baglam.verify_mode = ssl.CERT_NONE
        acici = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _YonlendirmeYok(),
            urllib.request.HTTPSHandler(context=baglam))
        with acici.open(url, timeout=SIMGE_ZAMANASIMI_SN) as yanit:
            return yanit.read(SIMGE_SINIRI + 1)

    _uyu = staticmethod(time.sleep)
    _saat = staticmethod(time.monotonic)

    # --- sozlesme ---

    def ac(self):
        """Kapali TV'yi agdan uyandirir; acilmasi birkac saniye surer."""
        maclar = list(self.cihaz.get("mac") or [])
        if not maclar:
            raise RuntimeError("TV'nin MAC adresi kayitli degil: "
                               "`python -m ev.arac.webos_esle` calistir")
        self._kapali_bitis = 0.0
        self._uyandir(maclar)
        uygulama = self.cihaz.get("acilis_uygulamasi")
        cikis = self.cihaz.get("acilis_ses_cikisi")
        if uygulama or cikis:
            self._arkada(lambda: self._acilis_ayarlari(uygulama, cikis))

    def _acilis_ayarlari(self, uygulama, cikis):
        """TV KAPALIYDIYSA acilmasini bekleyip varsayilan ses cikisini secer
        ve varsayilan uygulamayi acar. Zaten aciksa dokunmaz: izlenen sey
        bozulmasin. Hata yutulur (arka plan isi; "ac" komutunun kendisi
        basarilidir)."""
        async def yokla(tv):
            return None
        try:
            self._tv(yokla, zamanasimi=ACILIS_YOKLAMA_SN)
            return  # zaten acikti
        except TvKapali:
            pass
        except Exception as hata:
            print("webos: acilis uygulamasi atlandi:", type(hata).__name__)
            return
        self._acilinca(uygulama, cikis)

    def _acilinca(self, uygulama, cikis):
        """Uyandirilmis TV'nin acilmasini bekler; sonra (varsa) ses cikisini
        secer ve uygulamayi acar. Ust sinir ACILIS_BEKLEME_SN; hata yutulur
        (arka plan isi)."""
        son = self._saat() + ACILIS_BEKLEME_SN
        isler = [(ad, islev) for ad, islev in (
            ("ses cikisi " + str(cikis), lambda: self.ses_cikisi(cikis)),
            ("uygulama " + str(uygulama), lambda: self._uygulama_ac(uygulama)),
        ) if not ad.endswith("None")]
        hata = None
        while isler and self._saat() < son:
            self._uyu(ACILIS_ARALIK_SN)
            try:
                isler[0][1]()
                isler.pop(0)
            except Exception as h:  # TV daha acilmadi / listeler hazir degil
                hata = h
        if isler:
            print("webos: acilis ayari yapilamadi (%s): %s"
                  % (", ".join(ad for ad, _ in isler), hata))

    def kapat(self):
        self._dokun()
        self._tv(lambda tv: tv.power_off())

    def durum(self):
        """Acik mi, ses, sessiz, ekrandaki uygulama (adi + kimligi), giris,
        ekran acik mi, ses cikisi. TV'nin abonelik halinden okunur (baglanti
        kurulurken doldurulur; oturum acikken TV'ye istek gitmez)."""
        async def oku(tv):
            st = tv.tv_state
            self._liste_isle(st)
            if not st.is_on:
                return {"acik": False}
            kimlik = st.current_app_id
            uygulamalar = st.apps or {}
            ad = SISTEM_EKRANLARI.get(kimlik, kimlik)
            kayit = uygulamalar.get(kimlik) if kimlik else None
            if isinstance(kayit, dict) and kayit.get("title"):
                ad = kayit["title"]
            ses = st.volume
            # ARC'li soundbar'da TV sesi bilmeyebilir (-1 / yok): sayi yazilmaz
            if (isinstance(ses, bool) or not isinstance(ses, (int, float))
                    or ses < 0):
                ses = None
            durum = {"acik": True, "ses": ses if ses is None else int(ses),
                     "sessiz": bool(st.muted), "uygulama": ad,
                     "uygulama_kimlik": kimlik, "ekran": bool(st.is_screen_on)}
            for giris in (st.inputs or {}).values():
                if isinstance(giris, dict) and kimlik and \
                        giris.get("appId") == kimlik and giris.get("label"):
                    durum["kaynak"] = giris["label"]
                    break
            if st.sound_output:
                durum["ses_cikisi"] = CIKIS_ADLARI.get(st.sound_output,
                                                       st.sound_output)
            return durum
        try:
            return self._tv(oku)
        except TvKapali:
            # Kapali TV ile yanlis adres ayirt edilemez (ikisi de cevap
            # vermez): "acik degil" + cevap alinmadi. Bekleme modunda
            # cevap veren TV yalniz {"acik": False} der.
            return {"acik": False, "ulasiliyor": False}

    def saglik(self):
        # TV'nin kapali olmasi ariza degil; yalniz anahtar reddi arizadir.
        # Cevap yoksa KAPALI: saglik takibi "kapali" der, "tamam" demez.
        async def yokla(tv):
            return None
        try:
            self._tv(yokla)
        except TvKapali:
            return KAPALI
        return None

    # --- ses ---

    def ses(self, deger):
        """Ses seviyesi, 0-100."""
        seviye = max(0, min(100, int(deger)))
        self._dokun()
        self._tv(lambda tv: tv.set_volume(seviye))

    def _ses_kaydir(self, fark):
        async def kaydir(tv):
            simdiki = await tv.get_volume()
            if simdiki is None:
                # Tahmin yurutmek tehlikeli: bilinmeyen sesi "orta" saymak
                # ses_kis()'i SESI YUKSELTEN bir komuta cevirebilir.
                raise RuntimeError("ses seviyesi okunamadi")
            await tv.set_volume(max(0, min(100, int(simdiki) + fark)))
        self._dokun()
        self._tv(kaydir)

    def ses_kis(self):
        """Sesi 5 adim kisar."""
        self._ses_kaydir(-SES_ADIMI)

    def ses_yukselt(self):
        """Sesi 5 adim yukseltir."""
        self._ses_kaydir(SES_ADIMI)

    def ses_arti(self):
        """Sesi bir adim acar (soundbar'a giden seste de calisir)."""
        self._dokun()
        self._tv(lambda tv: tv.volume_up())

    def ses_eksi(self):
        """Sesi bir adim kisar (soundbar'a giden seste de calisir)."""
        self._dokun()
        self._tv(lambda tv: tv.volume_down())

    def sessiz(self):
        self._dokun()
        self._tv(lambda tv: tv.set_mute(True))

    def sesi_ac(self):
        self._dokun()
        self._tv(lambda tv: tv.set_mute(False))

    def ses_cikisi(self, deger):
        """Sesin nereden cikacagi; deger = soundbar | tv."""
        hedef = {_sade(ad): cikis for ad, cikis
                 in SES_CIKISLARI.items()}.get(_sade(str(deger)))
        if hedef is None:
            raise ValueError("'%s' bilinmeyen ses cikisi; secenekler: "
                             "soundbar, tv" % deger)
        self._dokun()
        self._tv(lambda tv: tv.change_sound_output(hedef))

    def ekran(self, deger):
        """Ekrani kapatir / acar, ses surer; deger = ac | kapat."""
        sade = _sade(str(deger))
        if sade in ("ac", "acik", "on", "1", "true"):
            acik = True
        elif sade in ("kapat", "kapali", "off", "0", "false"):
            acik = False
        else:
            raise ValueError("ekran icin 'ac' ya da 'kapat' de")
        self._dokun()
        self._tv(lambda tv: tv.set_screen_state(acik))

    # --- uygulama / kaynak / kumanda ---

    def uygulama(self, ad):
        """Uygulama acar; deger = uygulama adi (orn. Netflix, YouTube).
        TV kapaliysa once uyandirir, acilinca uygulamayi acar."""
        self._dokun()
        try:
            self._uygulama_ac(ad)
        except TvKapali:
            # Rutin ("film modu") kapali TV'de de calissin: uyandir, acilmasini
            # arka planda bekle, varsayilan uygulama yerine ISTENENI ac.
            maclar = list(self.cihaz.get("mac") or [])
            if not maclar:
                raise
            self._kapali_bitis = 0.0
            self._uyandir(maclar)
            cikis = self.cihaz.get("acilis_ses_cikisi")
            self._arkada(lambda: self._acilinca(ad, cikis))

    def _uygulama_ac(self, ad):
        async def baslat(tv):
            uygulamalar = [(u.get("title", ""), u.get("id"))
                           for u in await tv.get_apps() or []]
            kimlik = _adla_bul(ad, uygulamalar)
            if kimlik is None:
                raise ValueError(
                    "'%s' adinda uygulama yok. Kurulu olanlar: %s"
                    % (ad, ", ".join(sorted(a for a, _ in uygulamalar if a))))
            await tv.launch_app(kimlik)
        self._tv(baslat)

    def kaynak(self, ad):
        """Giris secer; deger = giris adi (orn. HDMI 1)."""
        async def sec(tv):
            girisler = await tv.get_inputs() or []
            adaylar = [(g.get("label", ""), g.get("id")) for g in girisler]
            adaylar += [(g.get("id", ""), g.get("id")) for g in girisler]
            kimlik = _adla_bul(ad, adaylar)
            if kimlik is None:
                raise ValueError(
                    "'%s' adinda kaynak yok. Olanlar: %s"
                    % (ad, ", ".join(g.get("label", "") for g in girisler)))
            await tv.set_input(kimlik)
        self._dokun()
        self._tv(sec)

    def tus(self, ad):
        """Kumanda tusu; deger = yukari/asagi/sol/sag/tamam/geri/ana ekran/cikis/menu."""
        from aiowebostv.buttons import BUTTONS
        sade = _sade(ad)
        tus = TUS_ADLARI.get(sade)
        if tus is None:
            ingilizce = {_sade(b): b for b in BUTTONS}
            tus = ingilizce.get(sade)
        if tus is None:
            raise ValueError("bilinmeyen tus: %s" % ad)
        self._dokun()
        self._tv(lambda tv: tv.button(tus))

    def oynat(self):
        self._dokun()
        self._tv(lambda tv: tv.play())

    def duraklat(self):
        self._dokun()
        self._tv(lambda tv: tv.pause())

    def durdur(self):
        self._dokun()
        self._tv(lambda tv: tv.stop())

    def geri_sar(self):
        """Oynatilani geri sarar."""
        self._dokun()
        self._tv(lambda tv: tv.rewind())

    def ileri_sar(self):
        """Oynatilani ileri sarar."""
        self._dokun()
        self._tv(lambda tv: tv.fast_forward())

    def bildirim(self, metin):
        """TV ekraninda kisa yazi gosterir; deger = metin."""
        self._dokun()
        self._tv(lambda tv: tv.send_message(str(metin)))

    # --- dokunmatik yuzey (eylem degil: POST /isaretci) ---

    def isaretci(self, islemler):
        """Toplu imlec / kaydirma / tus / yazi paketi (bkz. isaretci_coz).
        Bos liste baglantiyi isitir (yaprak acilinca). TV'ye ulasilamazsa
        TvKapali; sonraki KAPALI_HATIRLA_SN boyunca TV'ye gidilmeden."""
        adimlar = isaretci_coz(islemler)
        self._dokun()
        with self._isaretci_kilidi:
            if self._saat() < self._kapali_bitis:
                raise TvKapali("televizyon kapalı")
            mesajlar = self._mesajlar(adimlar)
            try:
                self._tv(lambda tv: self._isaretci_gonder(tv, mesajlar))
            except TvKapali:
                self._kapali_bitis = self._saat() + KAPALI_HATIRLA_SN
                self._artik = [0.0, 0.0]
                self._kaydirma_artik = [0.0, 0.0]
                raise

    def _mesajlar(self, adimlar):
        """Denetlenmis adimlar -> TV'ye gidecek sirali mesajlar. Kesirli
        hareket tamsayiya yuvarlanir; artik bir sonraki adima / pakete
        tasinir (yavas parmak da imleci yurutur)."""
        mesajlar = []
        for a in adimlar:
            if a[0] in ("m", "s"):
                artik = self._artik if a[0] == "m" else self._kaydirma_artik
                artik[0] += a[1]
                artik[1] += a[2]
                ix, iy = int(round(artik[0])), int(round(artik[1]))
                artik[0] -= ix
                artik[1] -= iy
                for ax, ay in parcala(ix, iy):
                    mesajlar.append((a[0], ax, ay))
            else:
                mesajlar.append(a)
        return mesajlar

    async def _isaretci_gonder(self, tv, mesajlar):
        for m in mesajlar:
            tur = m[0]
            if tur == "m":
                await tv.move(m[1], m[2])
            elif tur == "s":
                await tv.scroll(m[1], m[2])
            elif tur == "c":
                await tv.click()
            elif tur == "b":
                await tv.button(m[1])
            else:
                try:
                    if tur == "t":
                        await tv.request(IME_YAZ, {"text": m[1], "replace": 0})
                    elif tur == "d":
                        await tv.request(IME_SIL, {"count": m[1]})
                    else:
                        await tv.request(IME_ENTER)
                except (TvKapali, EslesmeHatasi):
                    raise
                except Exception as hata:
                    if hasattr(tv, "is_connected") and not tv.is_connected():
                        raise
                    raise RuntimeError("TV'de açık bir yazı kutusu yok") \
                        from hata

    # --- uygulama listesi ve logolar (menu / logo: eylem degil) ---

    def _depo_al(self):
        """Tek depo. Ilk durum() onu iki is parcacigindan birden ister
        (liste yazan arka plan isi + eksik logolara bakan dongu): kilitsiz
        iki depo kurulur, ayri bellekleriyle biri otekinin yazdigini ezerdi
        (logo diskte olur ama listede olmaz)."""
        with self._depo_kilidi:
            if self._depo is None:
                self._depo = self._depo_kur()
            return self._depo

    def _depo_kur(self):
        anahtar = "|".join(sorted(str(m).lower() for m in
                                  self.cihaz.get("mac") or [])) \
            or str(self.cihaz.get("adres"))
        return SimgeDeposu(
            simge_dizini() / hashlib.sha1(anahtar.encode()).hexdigest()[:12])

    def _liste_isle(self, st):
        """TV'nin abonelik halinden uygulama + giris listesi (dongu icinde,
        durum() okurken). Degistiyse diske yazilir; eksik logolar arka
        planda indirilir."""
        uygulamalar, urller = [], {}
        for kimlik, u in list((st.apps or {}).items())[:SIMGE_EN_COK]:
            if not isinstance(u, dict) or not isinstance(kimlik, str):
                continue
            uygulamalar.append({"kimlik": kimlik,
                                "ad": str(u.get("title") or kimlik)})
            url = _simge_url(u)
            if url:
                urller[kimlik] = url
        girisler = [{"kimlik": str(g.get("id")), "ad": str(g.get("label") or g.get("id"))}
                    for g in (st.inputs or {}).values()
                    if isinstance(g, dict) and g.get("id")]
        if not uygulamalar and not girisler:
            return
        self._liste_ani = self._saat()
        self._simge_urlleri = urller
        yeni = {"uygulamalar": uygulamalar, "girisler": girisler}
        if yeni != self._liste:
            self._liste = yeni
            self._arkada(lambda: self._depo_al().liste_yaz(uygulamalar, girisler))
        self._simgeleri_tazele()

    def _simgeleri_tazele(self):
        if self._simge_isi:
            return
        simdi = self._saat()
        try:
            var = self._depo_al().simgeli()
        except Exception:
            return
        eksik = [(k, u) for k, u in self._simge_urlleri.items()
                 if k not in var and simdi - self._simge_basarisiz.get(
                     k, -SIMGE_YENIDEN_SN) >= SIMGE_YENIDEN_SN]
        if not eksik:
            return
        self._simge_isi = True

        def getir():
            try:
                for kimlik, url in eksik:
                    bayt = self._simge_al(url)
                    if not bayt or not self._depo_al().simge_yaz(kimlik, bayt):
                        self._simge_basarisiz[kimlik] = self._saat()
            finally:
                self._simge_isi = False
        self._arkada(getir)

    def _simge_al(self, url):
        """Logo baytlari ya da None. Yalniz TV'nin kendi adresi; boy
        siniri ve PNG/JPEG imzasi denetlenir."""
        try:
            p = urlparse(url)
            if p.scheme not in ("http", "https") or not p.hostname or \
                    p.hostname != str(self.cihaz.get("adres")):
                return None
            bayt = self._simge_indir(url)
        except Exception:
            return None
        if not isinstance(bayt, bytes) or len(bayt) > SIMGE_SINIRI or \
                not simge_turu(bayt):
            return None
        return bayt

    def menu(self):
        """Uygulama + giris listesi ve sabitlenmis uygulamalar (GET
        /menu/<kimlik>). TV'ye GITMEZ: son okunan liste (bellek, yoksa disk).
        taze: liste az once TV'den mi geldi (degilse panel birazdan yeniden
        sorar). Adres / logo URL'si icermez."""
        liste = self._liste
        if liste is None:
            try:
                liste = self._depo_al().liste()
            except Exception:
                liste = {"uygulamalar": [], "girisler": []}
        try:
            simgeli = self._depo_al().simgeli()
        except Exception:
            simgeli = set()
        uygulamalar = [dict(u, logo=u["kimlik"] in simgeli)
                       for u in liste["uygulamalar"]]
        istenen = self.cihaz.get("sabit_uygulamalar")
        if not (isinstance(istenen, list)
                and all(isinstance(a, str) for a in istenen)):
            istenen = list(SABIT_UYGULAMALAR)
        adaylar = [(u["ad"], u["kimlik"]) for u in uygulamalar]
        sabitler = []
        for ad in istenen:
            kimlik = _adla_bul(ad, adaylar)
            if kimlik is not None and kimlik not in sabitler:
                sabitler.append(kimlik)
        son = self._liste_ani
        return {"uygulamalar": uygulamalar,
                "girisler": [{"kimlik": g["kimlik"], "ad": g["ad"]}
                             for g in liste["girisler"]],
                "sabitler": sabitler,
                "taze": son is not None and self._saat() - son < LISTE_TAZE_SN}

    def logo(self, kimlik):
        """Uygulamanin diskteki logosu: (bayt, icerik turu) | None. Eylem
        degil (GET /logo/<cihaz>/<uygulama>); TV'ye gitmez."""
        if not isinstance(kimlik, str) or not 0 < len(kimlik) <= 200:
            return None
        try:
            return self._depo_al().simge(kimlik)
        except Exception:
            return None
