"""Hava durumu — Open-Meteo'dan (anahtarsiz, ucretsiz), yalniz stdlib.

"Hava nasil?", "yarin yagmur yagacak mi?" sorularinin cevabi: veriyi ceker,
onbellekler ve kisa, soylenebilir bir Turkce cumleye cevirir. Sunucu bunu
iki yerden kullanir: sesli komut (/komut, /soz — komut_ev'in hava sorusu
yolu) ve GET /hava (Claude'un `hava_durumu` araci, yazilim/ses/ev_koprusu).

Servis: https://api.open-meteo.com/v1/forecast — kosullari
kendi sayfasindan (open-meteo.com/en/terms, /en/pricing, /en/licence)
dogrulandi: ticari olmayan kullanim ucretsiz, ornekleri arasinda "Personal
home automation purposes" var; sinir gunde 10.000, saatte 5.000, dakikada
600 istek; anahtar yok; veri CC BY 4.0 — atif: "Weather data by
Open-Meteo.com" (KAYNAK; GET /hava yanitinda ve ev/README.md'de). Ucretsiz
servisin calisma garantisi yok: cevap gelmezse tek cumle soylenir.

Gizlilik: servise YALNIZ sehir duzeyinde koordinat gider (iki ondalik,
~1 km) — ad, adres, e-posta, cihaz bilgisi yok. Istege biz baslik
eklemeyiz; giden tek kimlik urllib'in genel "Python-urllib/3.x"
User-Agent'idir (kisiye/cihaza ozgu degil).
Konum ev/gunes.py'deki konum_oku()'dan (EV_KONUM, yoksa Istanbul); bozuksa
servis durmaz, Istanbul kullanilir (zamanlayici ile ayni kural). Servis
gunluklerinde koordinatlari 90 gun tutar (kendi gizlilik notu).

Internet yoksa ev calismaya devam eder: istek kisa zaman asimiyla yapilir
(ZAMANASIMI_SN; DNS'te takilsa bile cevap PAY_SN'den fazla gecikmez),
basarisizsa ULASILAMIYOR soylenir, baska hicbir sey bozulmaz. Basarili cevap
ONBELLEK_SN boyunca yeniden kullanilir (her soruda internete cikilmaz);
basarisizlik onbellege girmez, suresi gecmis veri "su an" diye sunulmaz.
Gun batimi hesabi (gunes.py) bu ise baglanmaz, yerel kalir.

Cumle kurallari: en cok iki cumle, sayilar tam ve soylenebilir ("eksi 3
derece"), kisaltma ve simge yok, "bugun / yarin" ayrimi net.
"""
import datetime as dt
import json
import math
import os
import sys
import threading
import time
import urllib.parse
import urllib.request

from ev import gunes

SERVIS = "https://api.open-meteo.com/v1/forecast"
KAYNAK = "Open-Meteo.com"
ZAMANASIMI_SN = 3.0     # dinleyicinin ev koprusu /komut'u 5 sn bekler
PAY_SN = 0.5            # zaman asimi + bu: cevap en gec bu kadar sonra
ONBELLEK_SN = 600       # basarili cevap 10 dakika yeniden kullanilir
YANIT_SINIRI = 512 * 1024   # bayt; gercek yanit ~10 KB
ULASILAMIYOR = "Hava durumuna şu an ulaşamıyorum"
ESIK = 50               # yuzde; saatlik yagis olasiligi bu ve ustu: "bekleniyor"
AKSAM_SAATI = 16        # bugun: bundan once "en yuksek", sonra "gece ... duser"
DUSUS_ESIGI = 2         # derece; gece dususu bundan azsa soylenmez

# Istenen alanlar (Open-Meteo adlari). Degistiren: tests/test_hava.py adres
# testi gizlilik icin alan listesini sabitler.
_ALANLAR = (
    ("current", "temperature_2m,weather_code"),
    ("hourly", "temperature_2m,precipitation_probability,weather_code"),
    ("daily", "weather_code,temperature_2m_max,temperature_2m_min"),
    ("timezone", "auto"),       # saatler konumun yerel saatiyle gelir
    ("forecast_days", "2"),     # bugun + yarin
)

# WMO hava kodu -> "hava ..." cumlesinin sifati (Open-Meteo belgesindeki
# tablo). Bilinmeyen kod (su anki / gunluk) yaniti bozuk sayar.
DURUMLAR = {
    0: "açık", 1: "az bulutlu", 2: "parçalı bulutlu", 3: "kapalı",
    45: "sisli", 48: "sisli",
    51: "çisentili", 53: "çisentili", 55: "çisentili",
    56: "dondurucu çisentili", 57: "dondurucu çisentili",
    61: "hafif yağmurlu", 63: "yağmurlu", 65: "kuvvetli yağmurlu",
    66: "dondurucu yağmurlu", 67: "dondurucu yağmurlu",
    71: "hafif karlı", 73: "karlı", 75: "yoğun karlı", 77: "karlı",
    80: "hafif sağanaklı", 81: "sağanaklı", 82: "şiddetli sağanaklı",
    85: "kar sağanaklı", 86: "kar sağanaklı",
    95: "gök gürültülü", 96: "gök gürültülü ve dolulu",
    97: "şiddetli gök gürültülü", 99: "gök gürültülü ve dolulu",
}
# Saatlik kodlardan yagisin turu ("Öğleden sonra kar bekleniyor")
_CISENTI = {51, 53, 55, 56, 57}
_YAGMUR = {61, 63, 65, 66, 67}
_SAGANAK = {80, 81, 82}
_KAR = {71, 73, 75, 77, 85, 86}
_FIRTINA = {95, 96, 97, 99}
_YAGISLI = _CISENTI | _YAGMUR | _SAGANAK | _KAR | _FIRTINA

# Gunun dilimleri: [baslangic, bitis) saat -> soylenisi
DILIMLER = ((0, 6, "sabaha karşı"), (6, 12, "sabah"),
            (12, 18, "öğleden sonra"), (18, 22, "akşam"), (22, 24, "gece"))


class HavaYok(Exception):
    """Servise ulasilamadi ya da yanit anlasilmadi."""


def _neden(hata):
    """Gunluk icin hatanin TURU (iletisi degil: adres tasiyabilir).
    URLError icin alttaki neden de: "URLError/SSLCertVerificationError"."""
    if hata is None:
        return "zaman asimi"
    ad = type(hata).__name__
    alt = getattr(hata, "reason", None)
    if isinstance(alt, BaseException):
        ad += "/" + type(alt).__name__
    return ad


# --- istek ---

def adres(konum):
    """Istek adresi: yalniz iki ondalikli koordinat + sabit alanlar."""
    enlem, boylam = konum
    sorgu = [("latitude", "%.2f" % enlem), ("longitude", "%.2f" % boylam)]
    return SERVIS + "?" + urllib.parse.urlencode(list(sorgu) + list(_ALANLAR),
                                                 safe=",")


def indir(adres_, zaman_asimi):
    """Gercek istek (GET, bizden baslik yok) -> cozulmus JSON. Hata yukari
    cikar.

    TLS dogrulamasi ACIK: baglam dreamehome ile ayni yerden
    (xiaomi_token.tls_baglami) — python.org'un macOS Python'unda kendi kok
    sertifika dosyasi bos gelir, o zaman sistemin kokleri kullanilir; Linux'ta
    Python'un varsayilani. Dogrulama hicbir durumda kapatilmaz."""
    from ev.arac.xiaomi_token import tls_baglami    # tembel: yalniz gercek istekte
    istek = urllib.request.Request(adres_)
    with urllib.request.urlopen(istek, timeout=zaman_asimi,
                                context=tls_baglami()) as yanit:
        return json.loads(yanit.read(YANIT_SINIRI).decode("utf-8"))


# --- yanit -> Tahmin ---

class Tahmin:
    """Cozulmus, denetlenmis veri. simdi: konumun yerel saati (servisin
    `current.time`'i); saatler: [(an, sicaklik|None, olasilik|None,
    kod|None)]; gunler: {tarih: (kod, en_yuksek, en_dusuk)}."""
    __slots__ = ("simdi", "sicaklik", "kod", "saatler", "gunler")

    def __init__(self, simdi, sicaklik, kod, saatler, gunler):
        self.simdi, self.sicaklik, self.kod = simdi, sicaklik, kod
        self.saatler, self.gunler = saatler, gunler


def _sayi(deger):
    if (isinstance(deger, bool) or not isinstance(deger, (int, float))
            or not math.isfinite(deger)):
        raise ValueError("sayi degil")
    return float(deger)


def _sayi_ya_da_yok(deger):
    return None if deger is None else _sayi(deger)


def _kod(deger):
    kod = _sayi(deger)
    if kod != int(kod) or int(kod) not in DURUMLAR:
        raise ValueError("bilinmeyen hava kodu")
    return int(kod)


def _kod_ya_da_yok(deger):
    try:
        return _kod(deger)
    except ValueError:
        return None


def _an(metin):
    if not isinstance(metin, str):
        raise ValueError("zaman metin degil")
    return dt.datetime.fromisoformat(metin)


def _liste(sozluk, ad):
    deger = sozluk[ad]
    if not isinstance(deger, list):
        raise ValueError("%s liste degil" % ad)
    return deger


def coz(veri):
    """Servis yaniti -> Tahmin. Eksik / bozuk / beklenmeyen her sey HavaYok
    (saatlik dizide bos deger o saati atlatir; su an ve gunlukte bozar)."""
    try:
        simdi_ = veri["current"]
        simdi = _an(simdi_["time"])
        sicaklik = _sayi(simdi_["temperature_2m"])
        kod = _kod(simdi_["weather_code"])
        s = veri["hourly"]
        saatler = []
        for an, t, o, k in zip(
                _liste(s, "time"), _liste(s, "temperature_2m"),
                _liste(s, "precipitation_probability"),
                _liste(s, "weather_code")):
            saatler.append((_an(an), _sayi_ya_da_yok(t), _sayi_ya_da_yok(o),
                            _kod_ya_da_yok(k)))
        g = veri["daily"]
        gunler = {}
        for gun, k, en_yuksek, en_dusuk in zip(
                _liste(g, "time"), _liste(g, "weather_code"),
                _liste(g, "temperature_2m_max"),
                _liste(g, "temperature_2m_min")):
            if not isinstance(gun, str):
                raise ValueError("tarih metin degil")
            gunler[dt.date.fromisoformat(gun)] = (
                _kod(k), _sayi(en_yuksek), _sayi(en_dusuk))
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise HavaYok("yanit anlasilmadi") from None
    bugun = simdi.date()
    if bugun not in gunler or bugun + dt.timedelta(days=1) not in gunler:
        raise HavaYok("yanitta bugun ya da yarin yok")
    return Tahmin(simdi, sicaklik, kod, saatler, gunler)


# --- cumle ---

def _tam(derece):
    """Yuvarlama: 2.5 -> 3, -2.6 -> -3, -0.4 -> 0 (eksi sifir yok)."""
    return int(math.floor(derece + 0.5)) or 0


def derece(deger):
    """Soylenebilir sayi: "9", "eksi 3" (simge yok)."""
    tam = _tam(deger)
    return "eksi %d" % -tam if tam < 0 else "%d" % tam


def _bas_harf(metin):
    return metin[:1].upper() + metin[1:]


def _islak(saat):
    _, _, olasilik, kod = saat
    if olasilik is not None:
        return olasilik >= ESIK
    return kod in _YAGISLI


def _yagis_turu(kodlar):
    kodlar = set(kodlar)
    if kodlar & _FIRTINA:
        return "gök gürültülü sağanak"
    if kodlar & _KAR:
        return ("karla karışık yağmur"
                if kodlar & (_YAGMUR | _SAGANAK | _CISENTI) else "kar")
    if kodlar & _SAGANAK:
        return "sağanak"
    if kodlar & _YAGMUR:
        return "yağmur"
    if kodlar & _CISENTI:
        return "çisenti"
    return "yağış"


def _dilim(saat):
    for bas, bit, ad in DILIMLER:
        if bas <= saat < bit:
            return ad
    return DILIMLER[-1][2]


def yagis_sozu(saatler):
    """Verilen saatlerden: "Öğleden sonra yağmur bekleniyor" ya da "Yağış
    beklenmiyor" (nokta yok)."""
    islak = [s for s in saatler if _islak(s)]
    if not islak:
        return "Yağış beklenmiyor"
    dilimler = []
    for an, _, _, _ in islak:
        ad = _dilim(an.hour)
        if ad not in dilimler:
            dilimler.append(ad)
    tur = _yagis_turu(k for _, _, _, k in islak if k is not None)
    if len(dilimler) >= 3:
        ne_zaman = "gün boyu"
    else:
        ne_zaman = " ve ".join(dilimler)
    return _bas_harf("%s %s bekleniyor" % (ne_zaman, tur))


def bugun_cumlesi(t):
    """ "Şu an 9 derece, hava parçalı bulutlu. Öğleden sonra yağmur
    bekleniyor, en yüksek 12." — gunun kalani yoksa yalniz ilk cumle."""
    ilk = "Şu an %s derece, hava %s." % (derece(t.sicaklik),
                                         DURUMLAR[t.kod])
    kalan = [s for s in t.saatler
             if s[0].date() == t.simdi.date() and s[0] > t.simdi]
    if not kalan:
        return ilk
    parcalar = [yagis_sozu(kalan)]
    if t.simdi.hour < AKSAM_SAATI:
        parcalar.append("en yüksek %s"
                        % derece(t.gunler[t.simdi.date()][1]))
    else:
        sicakliklar = [s[1] for s in kalan if s[1] is not None]
        if sicakliklar and (_tam(min(sicakliklar))
                            <= _tam(t.sicaklik) - DUSUS_ESIGI):
            parcalar.append("gece %s dereceye düşecek"
                            % derece(min(sicakliklar)))
    return "%s %s." % (ilk, ", ".join(parcalar))


def yarin_cumlesi(t):
    """ "Yarın hava kapalı, sıcaklık 5 ile 11 derece arasında. Sabah kar
    bekleniyor." """
    yarin = t.simdi.date() + dt.timedelta(days=1)
    kod, en_yuksek, en_dusuk = t.gunler[yarin]
    if _tam(en_yuksek) == _tam(en_dusuk):
        sicaklik = "sıcaklık %s derece civarında" % derece(en_yuksek)
    else:
        sicaklik = "sıcaklık %s ile %s derece arasında" % (
            derece(en_dusuk), derece(en_yuksek))
    saatler = [s for s in t.saatler if s[0].date() == yarin]
    return "Yarın hava %s, %s. %s." % (DURUMLAR[kod], sicaklik,
                                        yagis_sozu(saatler))


CUMLELER = {"bugun": bugun_cumlesi, "yarin": yarin_cumlesi}


# --- servis ---

class Hava:
    """Onbellekli hava kaynagi. Sunucu tek bir tane tutar (sunucu.kur).

    konum       (enlem, boylam); adres() iki ondaliga indirir
    getir       (adres, zaman_asimi) -> JSON; varsayilan gercek istek (indir)
    saat        onbellek saati (monotonic); testte elle ilerletilir
    """

    def __init__(self, konum, getir=indir, saat=time.monotonic,
                 zaman_asimi=ZAMANASIMI_SN, onbellek_sn=ONBELLEK_SN):
        self.adres = adres(konum)
        self._getir, self._saat = getir, saat
        self._zaman_asimi, self._onbellek_sn = zaman_asimi, onbellek_sn
        self._son = None            # (alindigi an, Tahmin) — yalniz basarili

    def _sinirli_getir(self):
        """getir'i ayri is parcaciginda kosturur, en cok zaman asimi + PAY_SN
        bekler: urllib'in zaman asimi DNS cozumlemesini kapsamaz, takilan bir
        ad sorgusu sesli cevabi geciktirmesin. Gec kalan parcacik arkada
        biter, sonucu atilir."""
        kutu = {}

        def is_():
            try:
                kutu["veri"] = self._getir(self.adres, self._zaman_asimi)
            except Exception as hata:          # ag, TLS, JSON ... hepsi
                kutu["hata"] = hata

        parcacik = threading.Thread(target=is_, name="hava", daemon=True)
        parcacik.start()
        parcacik.join(self._zaman_asimi + PAY_SN)
        if "veri" not in kutu:
            neden = _neden(kutu.get("hata"))
            # Kullaniciya tek cumle; nedeni (ag mi, sertifika mi, eksik
            # paket mi) sunucunun gunlugune. Adres / koordinat yazilmaz.
            print("hava: servise ulasilamadi (%s)" % neden, file=sys.stderr)
            raise HavaYok("servise ulasilamadi (%s)" % neden)
        return kutu["veri"]

    def tahmin(self):
        """Onbellekteki ya da yeni cekilen Tahmin; olmazsa HavaYok."""
        son = self._son
        if son is not None and self._saat() - son[0] < self._onbellek_sn:
            return son[1]
        tahmin = coz(self._sinirli_getir())
        self._son = (self._saat(), tahmin)
        return tahmin

    def cumle(self, gun="bugun"):
        """Soylenecek cumle; HIC istisna firlatmaz (olmazsa ULASILAMIYOR).
        gun: "bugun" | "yarin" (baska deger bugun sayilir)."""
        try:
            return CUMLELER.get(gun, bugun_cumlesi)(self.tahmin())
        except HavaYok:
            return ULASILAMIYOR
        except Exception as hata:      # beklenmeyen: soyle, sunucuyu bozma
            print("hava: cumle kurulamadi: %s" % type(hata).__name__,
                  file=sys.stderr)
            return ULASILAMIYOR

    def ozet(self):
        """GET /hava govdesi: {"bugun", "yarin"}; olmazsa HavaYok."""
        tahmin = self.tahmin()
        try:
            return {gun: islev(tahmin) for gun, islev in CUMLELER.items()}
        except Exception as hata:
            raise HavaYok("cumle kurulamadi (%s)"
                          % type(hata).__name__) from None


def ortamdan(ortam=os.environ, gunluk=None):
    """Sunucunun kurdugu Hava: konum EV_KONUM'dan (gunes.konum_oku). Bozuk
    EV_KONUM servisi durdurmaz: soylenir, Istanbul kullanilir."""
    gunluk = gunluk or (lambda satir: print(satir, file=sys.stderr))
    try:
        konum = gunes.konum_oku(ortam)
    except ValueError as hata:
        gunluk("hava: %s — varsayilan konum (Istanbul) kullaniliyor" % hata)
        konum = gunes.VARSAYILAN_KONUM
    return Hava(konum)
