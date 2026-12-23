"""Ev sunucusuna (ev/sunucu.py, port 8757) komut kopruleyen ince istemci.

Dinleyicideki sira: muzik modu -> ses komutu -> EV (bu kopru) -> sohbet.
Ev sunucusu kapaliyken None doner (baglanti hatasi yutulur): dinleyici, ev
katmani olmadan da tek basina yasamali — kopru zorunlu bagimlilik degil.
"""
import contextlib
import contextvars
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VARSAYILAN_TABAN = "http://127.0.0.1:%s" % os.environ.get("EV_PORT", "8757")
ZAMANASIMI_SN = 5.0

# Bu turun erisim duzeyi (telefon turu: ev sunucusunun /konus'a bildirdigi).
# None = bu makine (yonetici, her sey gorunur). Doluysa ev sunucusuna giden
# her istek DUZEY_BASLIGI tasir ve sunucu istegi o duzeye INDIRIR: ev
# halkinin turunda `ozel` cihazlar (kamera) ne komutla ne Claude'un ev
# araciyla gorunur (ev/erisim.py DUSURME_BASLIGI). contextvars: sohbet
# yurutucusu Claude'un is parcacigina baglami kopyalar (sohbet/yurutucu.py).
DUZEY = contextvars.ContextVar("ev_duzey", default=None)
DUZEY_BASLIGI = "X-Ev-Duzey"

# Bu turda degisen cihazlar (telefon turu: yanitin `degisen` alani). None =
# toplanmiyor (ses dugumu): istekler ve yanitlar bugunku gibi, basliksiz.
# Doluyken ev sunucusuna giden /komut ve /eylem DEGISEN_BASLIGI tasir;
# sunucu istegin gorunumuyle `degisen` dondurur (ev/degisen.py), burada
# birikir. Liste Claude'un is parcacigiyla PAYLASILIR (copy_context ayni
# nesneyi tasir); yalniz sunucunun dondurdugu kayitlar girer — Claude'un
# arac girdisinden kayit uretilmez.
DEGISEN = contextvars.ContextVar("ev_degisen", default=None)
DEGISEN_BASLIGI = "X-Ev-Degisen"
DEGISEN_SINIRI = 8


@contextlib.contextmanager
def duzeyle(duzey):
    """Blok boyunca ev sunucusuna giden istekler bu duzeyle gider."""
    jeton = DUZEY.set(duzey or None)
    try:
        yield
    finally:
        DUZEY.reset(jeton)


@contextlib.contextmanager
def degisenleri_topla():
    """Blok boyunca ev sunucusunun dondurdugu `degisen` kayitlari verilen
    listede birikir (ayni cihaz iki kez: son deger, ilk yerinde)."""
    liste = []
    jeton = DEGISEN.set(liste)
    try:
        yield liste
    finally:
        DEGISEN.reset(jeton)


def _degisen_ekle(yanit):
    liste = DEGISEN.get()
    if liste is None or not isinstance(yanit, dict):
        return
    for kayit in yanit.get("degisen") or []:
        if not isinstance(kayit, dict):
            continue
        anahtar = (kayit.get("tur") == "rutin", kayit.get("kimlik"))
        for i, eski in enumerate(liste):
            if (eski.get("tur") == "rutin", eski.get("kimlik")) == anahtar:
                liste[i] = kayit
                break
        else:
            if len(liste) < DEGISEN_SINIRI:
                liste.append(kayit)


def _basliklar():
    duzey = DUZEY.get()
    basliklar = {DUZEY_BASLIGI: duzey} if duzey else {}
    if DEGISEN.get() is not None:
        basliklar[DEGISEN_BASLIGI] = "1"
    return basliklar


class EvKomut:
    def __init__(self, taban=VARSAYILAN_TABAN):
        self._taban = taban

    def __call__(self, metin):
        if not metin or not metin.strip():
            return None
        istek = urllib.request.Request(
            self._taban + "/komut", data=metin.encode("utf-8"),
            method="POST", headers=_basliklar())
        try:
            with urllib.request.urlopen(istek,
                                        timeout=ZAMANASIMI_SN) as yanit:
                veri = json.loads(yanit.read().decode("utf-8"))
            cevap = veri["cevap"]
            _degisen_ekle(veri)
            return cevap
        except urllib.error.HTTPError:
            return None      # 404: eslesme yok -> sohbete dus
        except Exception:
            return None      # sunucu kapali/ag yok: sessizce gec


# Erken deneme (ses/dinleyici.py, SES_ERKEN_DENEME): cumle surerken "bu
# metin hizli yolda eslesir mi?" diye sorulur — bu yol HICBIR seyi
# calistirmaz, yalniz eslestirir (ev/sunucu.py). Baslik degil ayri yol:
# yolu bilmeyen eski ev sunucusu 404 doner (= hayir), komutu calistirmaz.
DENE_YOLU = "/komut/dene"
DENE_ZAMANASIMI_SN = 2.0


class EvEslesir:
    """metin -> bool: ev sunucusunun hizli yolu (kural tabanli) bu metni
    eslestirir mi? Hicbir cihaz / rutin / hava cagrisi yapilmaz (kuru kosu).
    Yalniz {"eslesti": true} ile 200 "evet"tir; 404, baglanti hatasi, zaman
    asimi, bozuk yanit -> False (emin degilsen hayir). Duzey basligi
    (_basliklar) EvKomut'taki gibi tasinir."""

    def __init__(self, taban=VARSAYILAN_TABAN, zaman_asimi=DENE_ZAMANASIMI_SN):
        self._taban = taban
        self.zaman_asimi = zaman_asimi

    def __call__(self, metin):
        if not metin or not metin.strip():
            return False
        istek = urllib.request.Request(
            self._taban + DENE_YOLU, data=metin.encode("utf-8"),
            method="POST", headers=_basliklar())
        try:
            with urllib.request.urlopen(istek,
                                        timeout=self.zaman_asimi) as yanit:
                veri = json.loads(yanit.read().decode("utf-8"))
        except Exception:
            return False     # 404 (eslesme yok / eski sunucu), kapali, asim
        return isinstance(veri, dict) and veri.get("eslesti") is True


ARAC_ZAMANASIMI_SN = 10.0  # TV'ye baglan + islem + kop ~0.5 sn; pay birakildi


def cihaz_adlari(taban=VARSAYILAN_TABAN, ac=urllib.request.urlopen):
    """Ev sunucusundaki cihaz adlari + takma adlari (STT'ye ipucu: "Iris"
    "İrİce" diye yazilmasin). Sunucu yoksa bos liste."""
    try:
        with ac(taban + "/cihazlar", timeout=3) as yanit:
            cihazlar = json.loads(yanit.read().decode("utf-8"))
    except Exception:
        return []
    adlar = []
    for c in cihazlar.values():
        for ad in [c.get("ad")] + list(c.get("takma_adlar") or []):
            if ad and ad not in adlar and len(ad) < 50:
                adlar.append(ad)
    return adlar[:80]


class EvArac:
    """Claude'un `ev_kontrol` araci: ev sunucusundaki cihaz eylemlerini acar.

    tanim()   -> arac tanimi (Messages API `tools` girdisi); ev sunucusu
                 kapaliysa ya da cihaz yoksa None — arac hic tanitilmaz.
    __call__  -> araci yurutur; HER durumda metin doner (hata dahil): Claude
                 sonucu okuyup kullaniciya sesli soyler, exception sohbeti
                 bozmaz.

    Hizli yol (EvKomut, kural tabanli) basit cumleleri Claude'a gelmeden
    cozer; bu arac onun cozemedigi her sey icin ("Netflix'i ac", "sesi 15
    yap", "televizyon acik mi").
    """

    def __init__(self, taban=VARSAYILAN_TABAN):
        self._taban = taban

    def _cihazlar(self):
        try:
            with urllib.request.urlopen(self._taban + "/cihazlar",
                                        timeout=ZAMANASIMI_SN) as yanit:
                return json.loads(yanit.read().decode("utf-8"))
        except Exception:
            return None

    def tanim(self):
        cihazlar = self._cihazlar()
        if not cihazlar:
            return None
        satirlar = []
        for kimlik, c in sorted(cihazlar.items()):
            eylemler = []
            # panelin "rutin": false dedigi eylemler yalniz cihaz yapragina
            # ait (orn. supurgenin "isi bitir"i): Claude'a da tanitilmaz
            panel = (c.get("panel") or {}).get("eylemler") or {}
            for e in c.get("eylemler", []):
                if (panel.get(e["ad"]) or {}).get("rutin") is False:
                    continue
                ad = e["ad"] + ("(deger)" if e.get("deger") else "")
                eylemler.append(ad + (" — " + e["not"] if e.get("not") else ""))
            satirlar.append("- %s (%s, %s): %s" % (
                kimlik, c.get("ad", kimlik), c.get("oda", "?"),
                "; ".join(eylemler) or "eylem yok"))
        return {
            "name": "ev_kontrol",
            "description": (
                "Evdeki cihazlari yonetir (televizyon vb.). Kullanici bir ev "
                "cihaziyla ilgili bir sey ister ya da durumunu sorarsa kullan. "
                "Cihazlar ve eylemleri:\n" + "\n".join(satirlar) + "\n"
                "'(deger)' yazan eylemlerde `deger` ver, digerlerinde verme. "
                "Sonuc 'tamam' ya da istenen bilgidir. 'hata:' ile baslarsa "
                "ne oldugunu kullaniciya kisaca soyle, olmus gibi davranma."),
            "input_schema": {
                "type": "object",
                "properties": {
                    "cihaz": {"type": "string", "enum": sorted(cihazlar)},
                    "eylem": {"type": "string",
                              "description": "Yukaridaki eylem adlarindan biri"},
                    "deger": {"type": ["string", "number"],
                              "description": "Eylem deger istiyorsa: sayi ya "
                                             "da ad (uygulama/kaynak/tus adi)"},
                },
                "required": ["cihaz", "eylem"],
            },
        }

    def __call__(self, girdi):
        cihaz, eylem = girdi.get("cihaz"), girdi.get("eylem")
        if not cihaz or not eylem:
            return "hata: cihaz ve eylem gerekli"
        govde = {}
        if girdi.get("deger") is not None:
            govde["deger"] = girdi["deger"]
        istek = urllib.request.Request(
            "%s/eylem/%s/%s" % (self._taban, urllib.parse.quote(str(cihaz)),
                                urllib.parse.quote(str(eylem))),
            data=json.dumps(govde).encode("utf-8"), method="POST",
            headers=_basliklar())
        try:
            with urllib.request.urlopen(istek,
                                        timeout=ARAC_ZAMANASIMI_SN) as yanit:
                veri = json.loads(yanit.read().decode("utf-8"))
        except urllib.error.HTTPError as hata:
            try:
                mesaj = json.loads(hata.read().decode("utf-8")).get("hata")
            except Exception:
                mesaj = None
            return "hata: %s" % (mesaj or "HTTP %d" % hata.code)
        except Exception as hata:
            return "hata: ev sunucusuna ulasilamadi (%s)" % type(hata).__name__
        _degisen_ekle(veri)
        if "sonuc" in veri:
            return json.dumps(veri["sonuc"], ensure_ascii=False)
        return "tamam"


HAVA_ZAMANASIMI_SN = 8.0  # ev sunucusu hava servisini en cok ~3.5 sn bekler


class HavaArac:
    """Claude'un `hava_durumu` araci: ev sunucusunun GET /hava ucundan bugunun
    ve yarinin hava cumlesini alir (veri Open-Meteo'dan, ev/hava.py).

    tanim()   -> SABIT arac tanimi: sunucuya sormaz (oturum boyunca arac
                 listesi degismesin; sunucu kapaliysa cagri "hata:" doner).
    __call__  -> HER durumda metin: "Bugün: ...\\nYarın ..." ya da "hata: ...".

    Hizli yol ("hava nasıl", "yarın yağmur yağacak mı") Claude'a gelmeden
    cevaplanir; bu arac serbest sohbet icin ("mont giyeyim mi", "şemsiye
    alayım mı", "bugün ve yarın hava nasıl").
    """

    TANIM = {
        "name": "hava_durumu",
        "description": (
            "Evin bulundugu sehrin hava durumu: bugun (su anki sicaklik, "
            "gunun kalaninda yagis, en yuksek ya da gece en dusuk) ve yarin "
            "(sicaklik araligi, yagis). Kullanici hava, yagmur, kar, "
            "sicaklik, ne giyecegi ya da semsiye gibi hava ile ilgili bir "
            "sey sorarsa ONCE bunu cagir, cevabi sonuca dayandir; sonucta "
            "olmayan bilgiyi (baska sehir, baska gun, saat saat ayrinti) "
            "uydurma. 'hata:' ile baslarsa hava bilgisine su an "
            "ulasilamadigini kisaca soyle."),
        "input_schema": {"type": "object", "properties": {}},
    }

    def __init__(self, taban=VARSAYILAN_TABAN):
        self._taban = taban

    def tanim(self):
        return json.loads(json.dumps(self.TANIM))   # cagiran degistiremesin

    def __call__(self, girdi=None):
        try:
            istek = urllib.request.Request(self._taban + "/hava",
                                           headers=_basliklar())
            with urllib.request.urlopen(istek,
                                        timeout=HAVA_ZAMANASIMI_SN) as yanit:
                veri = json.loads(yanit.read().decode("utf-8"))
            return "Bugün: %s\n%s" % (veri["bugun"], veri["yarin"])
        except urllib.error.HTTPError as hata:
            try:
                mesaj = json.loads(hata.read().decode("utf-8")).get("hata")
            except Exception:
                mesaj = None
            return "hata: %s" % (mesaj or "HTTP %d" % hata.code)
        except (KeyError, TypeError, ValueError):
            return "hata: hava yaniti anlasilmadi"
        except Exception as hata:
            return "hata: ev sunucusuna ulasilamadi (%s)" % type(hata).__name__


class TvSusturucu:
    """Uyandirmada TV'yi sessize alir, oturum kapaninca geri acar.

    Neden: TV konusurken mikrofon TV'deki cumleleri de duyar; oturum
    acikken bunlar kullanici sozu sanilip cevaplanir.

    Kurallar: TV kapaliysa ya da zaten sessizdeyse dokunulmaz (ve geri
    acilmaz — kullanicinin sessizi korunur). Oturum icinde kullanici TV'yi
    sessize almak ya da kapatmak isterse geri acma yapilmaz. Ses seviyesi
    komutlari ("sesi kis") geri acmayi ENGELLEMEZ: kisik ama duyulur ses
    istenmistir.

    arac: EvArac gibi cagrilir ({"cihaz","eylem"} -> metin). Varsayilan
    olarak arka planda calisir ki "Efendim?" gecikmesin; islemler sirayla
    yurur (kilit).
    """

    BIRAKAN_EYLEMLER = ("sessiz", "kapat")

    def __init__(self, arac, cihaz="tv", arka_planda=True):
        self._arac = arac
        self._cihaz = cihaz
        self._arka_planda = arka_planda
        self._kilit = threading.Lock()
        self._biz_susturduk = False
        self._son_is = None

    def _calistir(self, is_):
        def kilitli():
            with self._kilit:
                try:
                    is_()
                except Exception as hata:
                    print("tv sesi ayarlanamadi:", hata)
        if not self._arka_planda:
            kilitli()
            return
        onceki = self._son_is

        def sirayla():
            if onceki is not None:
                onceki.join(timeout=15)
            kilitli()
        self._son_is = threading.Thread(target=sirayla, daemon=True)
        self._son_is.start()

    def _eylem(self, ad):
        return self._arac({"cihaz": self._cihaz, "eylem": ad})

    def sustur(self):
        def is_():
            try:
                durum = json.loads(self._eylem("durum"))
            except (TypeError, ValueError):
                return  # "hata: ..." ya da beklenmeyen cevap: dokunma
            if not durum.get("acik") or durum.get("sessiz"):
                return
            if self._eylem("sessiz") == "tamam":
                self._biz_susturduk = True
        self._calistir(is_)

    def geri_ac(self):
        def is_():
            if self._biz_susturduk:
                self._biz_susturduk = False
                self._eylem("sesi_ac")
        self._calistir(is_)

    def bekle(self, zaman_asimi=15):
        """Bekleyen arka plan isi bitsin (program kapanirken)."""
        if self._son_is is not None:
            self._son_is.join(timeout=zaman_asimi)

    def _kullanici_birakti(self):
        with self._kilit:
            self._biz_susturduk = False

    def araci_sar(self, arac):
        """Claude'un ev_kontrol cagrilarini izler (sessiz/kapat -> geri acma yok)."""
        def sarili(girdi):
            sonuc = arac(girdi)
            if (girdi.get("cihaz") == self._cihaz
                    and girdi.get("eylem") in self.BIRAKAN_EYLEMLER):
                self._kullanici_birakti()
            return sonuc
        return sarili

    def komutu_sar(self, komut):
        """Hizli yol cumlelerini izler: eslesen cumlede 'sessiz' ya da
        'kapat' geciyorsa geri acma yapilmaz."""
        def sarili(metin):
            cevap = komut(metin)
            if cevap and any(k in metin.lower() for k in ("sessiz", "kapat")):
                self._kullanici_birakti()
            return cevap
        return sarili


# --- Uyaninca kisma: konusurken TV / soundbar sesi mikrofona daha az karissin --

KISMA_CIHAZLARI = ("soundbar", "tv")
KISMA_ORANI = 0.35        # hedef = mevcut ses x oran (en az 1)
KISMA_BEKLEME_SN = 6.0    # cevap bittikten sonra geri almadan once bekleme
# Geri almada "hala bizim degerimiz mi?" karsilastirmasinin payi: cihaz
# yazilan sesi kendi adimina yuvarlayabilir (Cast seviye adimi).
KISMA_PAYI = 1
KISMA_KAPANIS_BEKLEME_SN = 12.0   # kapanista geri almanin en uzun beklemesi
# Kullanici bu eylemlerden birini o cihaz icin isterse kisma o cihazda
# geri alinmaz (sesi artik kullanici yonetiyor).
KISMAYI_BIRAKAN_EYLEMLER = ("ses", "ses_kis", "ses_yukselt", "sessiz",
                            "sesi_ac", "kapat")
_TR_KUCUK = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")
# Hizli yol cumlesinde cihazi adiyla anan sozcuk baslari.
_KISMA_CIHAZ_SOZLERI = {"tv": ("tv", "televizyon", "teve"),
                        "soundbar": ("soundbar", "saundbar", "hoparl")}


def kisma_ayari_oku(ortam=None):
    """SES_UYANINCA_KIS=1 ise {"oran", "bekleme_sn"}; degilse None.
    Bozuk SES_KISMA_ORANI (0 < oran < 1) / SES_KISMA_BEKLEME_SN (>= 0)
    varsayilana doner."""
    ortam = os.environ if ortam is None else ortam
    if ortam.get("SES_UYANINCA_KIS") != "1":
        return None
    oran, bekleme = KISMA_ORANI, KISMA_BEKLEME_SN
    try:
        deger = float(ortam.get("SES_KISMA_ORANI", oran))
        if 0 < deger < 1:
            oran = deger
    except ValueError:
        pass
    try:
        deger = float(ortam.get("SES_KISMA_BEKLEME_SN", bekleme))
        if deger >= 0:
            bekleme = deger
    except ValueError:
        pass
    return {"oran": oran, "bekleme_sn": bekleme}


def _cumledeki_ses_cihazlari(metin):
    """Hizli yol cumlesi bir kisma cihazinin sesini / sessizini / kapanisini
    ADIYLA istiyor mu? O cihazlarin kumesi. Oznesiz "sesi kıs" bos kume
    doner: hangi cihaza gittigi bilinmez (geri almadaki durum denetimi
    yakalar); "ışığı kapat" da bos kume."""
    kucuk = metin.translate(_TR_KUCUK).lower()
    kelimeler = re.findall(r"\w+", kucuk)
    ses_mi = any(k.startswith("ses") for k in kelimeler)
    kapat_mi = any(k.startswith("kapa") for k in kelimeler)
    if not (ses_mi or kapat_mi):
        return set()
    bulunan = {cihaz for cihaz, sozler in _KISMA_CIHAZ_SOZLERI.items()
               if any(k.startswith(sozler) for k in kelimeler)}
    if "ses sistem" in kucuk:
        bulunan.add("soundbar")
    return bulunan


class UyanincaKisici:
    """Uyandirma sozcugu duyulunca TV / soundbar sesini KISAR (sessize
    almaz), is bitince eski duzeye dondurur.

    Neden: kullanici konusurken TV / muzik sesi mikrofona daha az karissin.
    TvSusturucu'dan farki: ses oturum boyunca (90 sn) kapali kalmaz; asistan
    cevabini bitirince (ya da tur cevapsiz kapaninca) `bekleme_sn` sonra
    geri gelir — kullanici o sure icinde yeniden konusmaya baslamadiysa.
    Ayrica oturum kapaninca ve program kapanirken geri alinir.

    Kurallar: cihaz kapaliysa, sessizdeyse, ses okunamiyorsa ya da hedef
    mevcut sesten kucuk degilse dokunulmaz. Geri alma yalniz cihazin sesi
    hala bizim kistigimiz degerdeyse yapilir (kumandayla / panelden
    degistiyse dokunulmaz, kayda yazilir). Kisma suresince kullanici o cihaz
    icin ses / sessiz / kapat isterse o cihazda geri alma IPTAL.

    Dinleyicinin tur izleyicisidir: tur_basladi / konusma_basladi /
    tur_kapandi / tik. Cihaz islemleri arka planda ve SIRAYLA yurur
    ("Efendim?" ve cevap gecikmez); hicbir hata disari cikmaz.
    arac: EvArac gibi cagrilir ({"cihaz","eylem","deger"} -> metin).
    """

    def __init__(self, arac, cihazlar=KISMA_CIHAZLARI, oran=KISMA_ORANI,
                 bekleme_sn=KISMA_BEKLEME_SN, arka_planda=True,
                 saat=time.monotonic):
        self._arac = arac
        self.cihazlar = tuple(cihazlar)
        self.oran = oran
        self.bekleme_sn = bekleme_sn
        self._arka_planda = arka_planda
        self._saat = saat
        self._is_kilidi = threading.Lock()      # cihaz isleri sirayla
        self._durum_kilidi = threading.Lock()   # ag G/C sirasinda TUTULMAZ
        self._etkin = False       # kisma istendi, henuz geri alinmadi
        self._kisik = []          # [(cihaz, once, sonra)], kisma sirasiyla
        self._birakilan = set()   # bu kismada kullanicinin aldigi cihazlar
        self._geri_al_ani = None  # ana dongu zamanlayicisi
        self._son_is = None

    # --- dinleyicinin tur izleyicisi (ana dongu) ---

    def tur_basladi(self, tur="uyanma"):
        """Uyandirma sozcugu: kis, bekleyen geri almayi iptal et. "devam"
        turu (Haaland soru sordu, dugum uyandirmasiz dinliyor) kullanici
        konusmasi sayilmaz: zamanlayici surer."""
        if tur != "devam":
            self.kis()

    def konusma_basladi(self, *_):
        """Kullanici (yeniden) konusuyor: geri alma bekler; geri alindiysa
        yeniden kisilir."""
        self.kis()

    def tur_kapandi(self, *_):
        """Asistan cevabini bitirdi ya da tur cevapsiz kapandi."""
        if self._etkin:
            self._geri_al_ani = self._saat() + self.bekleme_sn

    def tik(self):
        if self._geri_al_ani is not None and self._saat() >= self._geri_al_ani:
            self.geri_al()

    # --- kis / geri al ---

    def kis(self):
        self._geri_al_ani = None
        with self._durum_kilidi:
            if self._etkin:
                return
            self._etkin = True
            self._birakilan.clear()
        self._calistir(self._kis_isi)

    def geri_al(self):
        self._geri_al_ani = None
        with self._durum_kilidi:
            if not self._etkin:
                return
            self._etkin = False
        self._calistir(self._geri_al_isi)

    def bekle(self, zaman_asimi=KISMA_KAPANIS_BEKLEME_SN):
        """Bekleyen arka plan isi bitsin (program kapanirken)."""
        if self._son_is is not None:
            self._son_is.join(timeout=zaman_asimi)

    def durum(self):
        """Tur kaydi icin anlik durum (JSON'a yazilabilir)."""
        with self._durum_kilidi:
            return {"acik": True, "etkin": self._etkin,
                    "cihazlar": [{"cihaz": c, "once": once, "sonra": sonra}
                                 for c, once, sonra in self._kisik],
                    "birakilan": sorted(self._birakilan)}

    # --- kullanici sesi kendisi yonetirse ---

    def _kullanici_aldi(self, cihaz):
        with self._durum_kilidi:
            if not self._etkin or cihaz not in self.cihazlar:
                return
            self._birakilan.add(cihaz)
            onceki = len(self._kisik)
            self._kisik = [k for k in self._kisik if k[0] != cihaz]
            if len(self._kisik) == onceki:
                return
        print("kisma: %s geri alinmayacak (kullanici ses komutu verdi)"
              % cihaz)

    def araci_sar(self, arac):
        """Claude'un ev_kontrol cagrilarini izler: kisilan cihaz icin ses /
        sessiz / kapat istenirse o cihazda geri alma yapilmaz."""
        def sarili(girdi):
            if girdi.get("eylem") in KISMAYI_BIRAKAN_EYLEMLER:
                self._kullanici_aldi(girdi.get("cihaz"))
            return arac(girdi)
        return sarili

    def komutu_sar(self, komut):
        """Hizli yol: eslesen cumle bir kisma cihazini ADIYLA anip ses /
        sessiz / kapat istiyorsa o cihazda geri alma yapilmaz."""
        def sarili(metin):
            cevap = komut(metin)
            if cevap:
                for cihaz in _cumledeki_ses_cihazlari(metin):
                    self._kullanici_aldi(cihaz)
            return cevap
        return sarili

    # --- arka plan isleri ---

    def _calistir(self, is_):
        def kilitli():
            with self._is_kilidi:
                try:
                    is_()
                except Exception as hata:
                    print("kisma: ses ayarlanamadi:", hata)
        if not self._arka_planda:
            kilitli()
            return
        onceki = self._son_is

        def sirayla():
            if onceki is not None:
                onceki.join(timeout=30)
            kilitli()
        self._son_is = threading.Thread(target=sirayla, daemon=True)
        self._son_is.start()

    def _durum(self, cihaz):
        """Cihazin durumu (dict) ya da okunamadiysa nedeni (str)."""
        try:
            cevap = self._arac({"cihaz": cihaz, "eylem": "durum"})
        except Exception as hata:
            return "durum okunamadi: %s" % type(hata).__name__
        try:
            durum = json.loads(cevap)
        except (TypeError, ValueError):
            return "durum okunamadi"
        return durum if isinstance(durum, dict) else "durum okunamadi"

    @staticmethod
    def _ses(durum):
        ses = durum.get("ses")
        if isinstance(ses, bool) or not isinstance(ses, (int, float)):
            return None
        return int(ses)

    def _ses_yaz(self, cihaz, deger):
        try:
            sonuc = self._arac({"cihaz": cihaz, "eylem": "ses",
                                "deger": deger})
        except Exception as hata:
            return "hata: %s" % type(hata).__name__
        return sonuc if isinstance(sonuc, str) else "hata: beklenmeyen cevap"

    def _okunan_ses(self, cihaz):
        durum = self._durum(cihaz)
        return self._ses(durum) if isinstance(durum, dict) else None

    def _kis_isi(self):
        for cihaz in self.cihazlar:
            with self._durum_kilidi:
                if (not self._etkin or cihaz in self._birakilan
                        or any(k[0] == cihaz for k in self._kisik)):
                    continue
            durum = self._durum(cihaz)
            if not isinstance(durum, dict):
                print("kisma: %s dokunulmadi (%s)" % (cihaz, durum))
                continue
            ses = self._ses(durum)
            neden = None
            if not durum.get("acik"):
                neden = "kapali"
            elif durum.get("sessiz"):
                neden = "sessizde"
            elif ses is None:
                neden = "ses okunamadi"
            else:
                hedef = max(1, int(round(ses * self.oran)))
                if hedef >= ses:
                    neden = "ses zaten dusuk: %d" % ses
            if neden:
                print("kisma: %s dokunulmadi (%s)" % (cihaz, neden))
                continue
            with self._durum_kilidi:
                if not self._etkin or cihaz in self._birakilan:
                    continue
            sonuc = self._ses_yaz(cihaz, hedef)
            if sonuc.startswith("hata"):
                print("kisma olmadi: %s (%s)" % (cihaz, sonuc))
                continue
            # Cihaz degeri kendi adimina yuvarlayabilir: geri almada
            # karsilastirilacak deger cihazin bildirdigidir. Hemen (sonraki
            # cihaz kisilmadan) okunur: TV'nin sesi soundbar'a bagliysa TV'yi
            # kismak soundbar'i da degistirir; o deger bizimki sayilmamali.
            okunan = self._okunan_ses(cihaz)
            sonra = hedef if okunan is None else okunan
            ek = "" if sonra == hedef else " (cihaz %d bildiriyor)" % sonra
            cikis = durum.get("ses_cikisi")
            if cikis and cihaz == "tv":
                ek += " (ses cikisi %s)" % cikis
            with self._durum_kilidi:
                self._kisik.append((cihaz, ses, sonra))
            print("kisma: %s %d -> %d%s" % (cihaz, ses, hedef, ek))

    def _geri_al_isi(self):
        with self._durum_kilidi:
            kisik, self._kisik = self._kisik, []
        # Kisma sirasinin TERSI: TV'nin sesi soundbar'a (ARC) baglanmissa
        # once TV, sonra soundbar geri alinir; boylece ikisi de dogru doner.
        for cihaz, once, sonra in reversed(kisik):
            durum = self._durum(cihaz)
            if not isinstance(durum, dict):
                print("kisma geri alinmadi: %s (%s)" % (cihaz, durum))
                continue
            ses = self._ses(durum)
            if not durum.get("acik"):
                neden = "kapali"
            elif durum.get("sessiz"):
                neden = "sessizde"
            elif ses is None:
                neden = "ses okunamadi"
            elif abs(ses - sonra) > KISMA_PAYI:
                neden = "ses %d; biz %d yapmistik" % (ses, sonra)
            else:
                neden = None
            if neden:
                print("kisma geri alinmadi: %s (%s)" % (cihaz, neden))
                continue
            sonuc = self._ses_yaz(cihaz, once)
            if sonuc.startswith("hata"):
                print("kisma geri alinamadi: %s (%s)" % (cihaz, sonuc))
                continue
            okunan = self._okunan_ses(cihaz)
            ek = ("" if okunan is None or abs(okunan - once) <= KISMA_PAYI
                  else " (cihaz %d bildiriyor)" % okunan)
            print("kisma geri: %s %d -> %d%s" % (cihaz, ses, once, ek))
