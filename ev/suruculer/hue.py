"""Philips Hue surucusu — kopruyle (bridge) yerel ag, bulutsuz, HA'siz.

Hue API v2 (CLIP v2): https://<kopru>/clip/v2/resource/<tur>/<kimlik>,
uygulama anahtari `hue-application-key` basliginda gider. v1 (/api/<anahtar>/
lights) BILEREK kullanilmadi: anahtar adresin icinde tasiniyor (hata
metinlerine/loglara sizar) ve yeni kopru yazilimi duz HTTP'yi reddediyor.

cihazlar.json'da bir kayit = bir Hue isigi ya da bir Hue odasinin tum
isiklari:
  adres          koprunun IP'si (isigin degil — isiklar Zigbee, IP'leri yok)
  hue_id         kaynagin kimligi (hue_esle araci listeler)
  hue_tur        "light" (varsayilan) | "grouped_light" (oda/bolge grubu)
  kopru_kimligi  ops. — koprunun kimligi; verilirse sertifikadaki adla
                 karsilastirilir (baska bir Hue koprusu kabul edilmez)
  anahtar_adi    ops. — gizli.json'daki anahtarin adi (vars. "hue_anahtar";
                 ikinci bir kopru icin)
  tls_dogrulama  ops. — yalniz `false` yazilirsa sertifika dogrulamasi
                 kapanir (asagidaki TLS notu)

Kurulum: `python -m ev.arac.hue_esle` — koprunun dugmesine basilir, anahtar
ev/gizli.json'a yazilir, isiklar yapistirilabilir taslak olarak listelenir.

Eylemler ev/isik.py'deki ortak isik sozlesmesidir (WiZ/Yeelight ile ayni):
ac, kapat, parlaklik(1-100), parlaklik_kis/yukselt, renk("#rrggbb"),
renk_sicakligi(Kelvin), durum, saglik.

Renk: CLIP v2'de renk CIE xy noktasidir ("color": {"xy": {"x", "y"}}).
"#rrggbb" -> xy donusumu rgb_xy'de; isik kendi renk ucgenini ("color.gamut")
bildirir, ucgenin disinda kalan nokta en yakin kenara cekilir. Renk
sicakligi mirek'tir ("color_temperature": {"mirek"}; mirek = 1 000 000 /
Kelvin), isigin "mirek_schema" araligina sikistirilir (tipik 153-500 =
6500-2000 K). Ikisi de "on" ile AYNI istekte gider (kapali isik acilir).
Isigin yetenekleri (renk var mi, ucgen, mirek araligi) ilk okunan durumdan
hatirlanir; "color" alani olmayan (yalniz beyaz) isikta `renk`,
"color_temperature" alani olmayan isikta `renk_sicakligi`
DesteklenmiyorHatasi verir. Oda grubu (grouped_light) ucgen/aralik
bildirmez: deger sikistirilmadan gonderilir, kopru/isiklar kendisi uydurur.

TLS (tum politika TEK yerde: tls_baglami + kopru_kontrol):
  Koprunun sertifikasi Signify'in ozel CA'siyla imzalidir, ortak adi (CN)
  kopru kimligidir, IP degil. Bu yuzden: zincir asagidaki iki kok
  sertifikaya sabitlenir, hostname denetimi kapatilir (IP'ye baglaniyoruz)
  ve CN'yi kopru_kimligi ile BIZ karsilastiririz — anahtar gonderilmeden
  once. Kokler openHAB deposundaki huebridge_cacert.pem'den alindi (resmi
  sayfa giris istiyor); parmak izleri KOK_PARMAK_IZLERI_SHA256'da.
  Dogrulama gercek kopruyle tutmazsa TEK kacis: cihaz kaydina
  "tls_dogrulama": false (hue_esle'de --tls-dogrulamasiz). O zaman baglanti
  sifreli ama karsi taraf dogrulanmaz; yalniz ev agi icin, bilerek secilir.

Gercek kopruyle durum okuma ve ac/kapat denendi (TLS dahil).
⚠️ DENENMEYENLER, bakilacak sirayla: (1) renk: xy donusumu gozle dogru
renk veriyor mu (rgb_xy), (2) renk sicakligi: isik "color_temperature"
bildirmiyorsa (eski yalniz-renkli modeller) hata verir, (3) durum()'daki
renk <-> renk_sicakligi ayrimi ("mirek_valid"), (4) grouped_light'ta renk,
(5) 207/"errors" yanitlari (fisi cekik ampulde `ac` hata verir).
Kaynak: resmi API belgesi ve resmi renk donusum sayfasi giris istiyor.
Uclar/alanlar (color.xy, color.gamut, color_temperature.mirek,
mirek_schema, mirek_valid, grouped_light'in bos color nesnesi) Home
Assistant'in kullandigi aiohue kutuphanesinin kaynagindan; RGB <-> xy
katsayilari ve ucgene cekme Home Assistant'in util/color.py dosyasindan
(o da Philips'in "RGB to xy Color conversion" SDK notundan cevrilmis) —
IKINCIL kaynak, resmi sayfayla karsilastirilamadi.

Lisans notu: rgb_xy / xy_rgb katsayilari ile _ucgenin_icinde,
_kenara_en_yakin ve ucgene_cek, Home Assistant'in (home-assistant/core,
homeassistant/util/color.py; Home Assistant yazarlari) Apache-2.0
lisansli kodundan uyarlanip degistirildi; bu kisim Apache-2.0 kosullarina
tabidir. Dosyanin geri kalani deponun lisansiyla (MIT) dagitilir.
Home Assistant o dosyada ucgen yardimcilarini benknight/hue-python-rgb-
converter'dan (MIT, "Copyright (c) 2014 Benjamin Knight"), katsayilari
Philips'in "RGB to xy Color conversion" notundan aldigini yaziyor.
Ayrinti ve Apache-2.0 metni: THIRD-PARTY-NOTICES.md (depo koku).
"""
import http.client
import json
import ssl
import time
from urllib.parse import quote

from ev import isik
from ev.surucu import Surucu, kaydet

ZAMANASIMI_SN = 4.0
# Isik araligini bildirmezse (ve oda gruplarinda) kullanilan mirek araligi;
# panel surgusu de bunu Kelvin olarak gosterir (500 mirek = 2000 K).
MIREK_ARALIGI = (153, 500)
KELVIN_ARALIGI = (2000, 6500)
TURLER = ("light", "grouped_light")
VARSAYILAN_ANAHTAR_ADI = "hue_anahtar"
ESLESTIRME_KOMUTU = "python -m ev.arac.hue_esle"
# Kopru mesgulken (429/503) kisa aralarla yeniden denenir; grup komutlari
# saniyede ~1 ile sinirli, rutinler arka arkaya komut yollayabiliyor.
YENIDEN_DENEME_SN = (0.3, 0.7)

# Signify'in Hue kopruleri icin ozel kok sertifikalari (ikisi de EC P-256,
# kendinden imzali). Eski kopru sertifikalari "root-bridge" ile, 2025
# sonrasi yenilenenler "Hue Root CA 01" ile imzali.
KOK_PARMAK_IZLERI_SHA256 = {
    "root-bridge (Philips Hue, 2017-2038)":
        "f0bd8e6509e82f774d63bc009d5388c969fe3dcf7d6d541d6351b72b898d8acf",
    "Hue Root CA 01 (Signify Hue, 2025-2050)":
        "d8b89448b2af8e1676185ac07219ee9dcbc8f01c122a026a2a4b7b5cfe0328b8",
}
SIGNIFY_KOK_SERTIFIKALARI = """\
-----BEGIN CERTIFICATE-----
MIICMjCCAdigAwIBAgIUO7FSLbaxikuXAljzVaurLXWmFw4wCgYIKoZIzj0EAwIw
OTELMAkGA1UEBhMCTkwxFDASBgNVBAoMC1BoaWxpcHMgSHVlMRQwEgYDVQQDDAty
b290LWJyaWRnZTAiGA8yMDE3MDEwMTAwMDAwMFoYDzIwMzgwMTE5MDMxNDA3WjA5
MQswCQYDVQQGEwJOTDEUMBIGA1UECgwLUGhpbGlwcyBIdWUxFDASBgNVBAMMC3Jv
b3QtYnJpZGdlMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEjNw2tx2AplOf9x86
aTdvEcL1FU65QDxziKvBpW9XXSIcibAeQiKxegpq8Exbr9v6LBnYbna2VcaK0G22
jOKkTqOBuTCBtjAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBhjAdBgNV
HQ4EFgQUZ2ONTFrDT6o8ItRnKfqWKnHFGmQwdAYDVR0jBG0wa4AUZ2ONTFrDT6o8
ItRnKfqWKnHFGmShPaQ7MDkxCzAJBgNVBAYTAk5MMRQwEgYDVQQKDAtQaGlsaXBz
IEh1ZTEUMBIGA1UEAwwLcm9vdC1icmlkZ2WCFDuxUi22sYpLlwJY81Wrqy11phcO
MAoGCCqGSM49BAMCA0gAMEUCIEBYYEOsa07TH7E5MJnGw557lVkORgit2Rm1h3B2
sFgDAiEA1Fj/C3AN5psFMjo0//mrQebo0eKd3aWRx+pQY08mk48=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIBzDCCAXOgAwIBAgICEAAwCgYIKoZIzj0EAwIwPDELMAkGA1UEBhMCTkwxFDAS
BgNVBAoMC1NpZ25pZnkgSHVlMRcwFQYDVQQDDA5IdWUgUm9vdCBDQSAwMTAgFw0y
NTAyMjUwMDAwMDBaGA8yMDUwMTIzMTIzNTk1OVowPDELMAkGA1UEBhMCTkwxFDAS
BgNVBAoMC1NpZ25pZnkgSHVlMRcwFQYDVQQDDA5IdWUgUm9vdCBDQSAwMTBZMBMG
ByqGSM49AgEGCCqGSM49AwEHA0IABFfOO0jfSAUXGQ9kjEDzyBrcMQ3ItyA5krE+
cyvb1Y3xFti7KlAad8UOnAx0FBLn7HZrlmIwm1QnX0fK3LPM13mjYzBhMB0GA1Ud
DgQWBBTF1pSpsCASX/z0VHLigxU2CAaqoTAfBgNVHSMEGDAWgBTF1pSpsCASX/z0
VHLigxU2CAaqoTAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBBjAKBggq
hkjOPQQDAgNHADBEAiAk7duT+IHbOGO4UUuGLAEpyYejGZK9Z7V9oSfnvuQ5BQIg
IYSgwwxHXm73/JgcU9lAM6c8Bmu3UE3kBIUwBs1qXFw=
-----END CERTIFICATE-----
"""


class HueHatasi(RuntimeError):
    """Kopru istegi reddetti ya da hata bildirdi."""


class HueYetkiHatasi(HueHatasi):
    """Kopru uygulama anahtarini tanimiyor — yeniden eslestirmek gerekir."""


class HueSertifikaHatasi(HueHatasi):
    """Karsi tarafin gercek (ve dogru) Hue koprusu oldugu dogrulanamadi."""


# --- TLS politikasi: baska hicbir yerde ssl ayari yapilmaz ---

def tls_baglami(dogrula=True):
    """Kopru baglantisinin TLS ayari.

    dogrula=True (varsayilan): zincir yalniz gomulu Signify koklerine
    cikabilir. Hostname denetimi kapali cunku sertifikanin adi IP degil
    kopru kimligi; o karsilastirmayi kopru_kontrol yapar.
    dogrula=False: sifreli ama dogrulamasiz — yalniz kullanici acikca
    isterse (bkz. modul basligi).
    """
    baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    baglam.check_hostname = False
    if not dogrula:
        baglam.verify_mode = ssl.CERT_NONE
        return baglam
    baglam.verify_mode = ssl.CERT_REQUIRED
    # create_default_context()'in actigi kati RFC 5280 denetimi bilerek yok:
    # cihaz sertifikalari o denetimden gecmeyebiliyor.
    baglam.verify_flags &= ~ssl.VERIFY_X509_STRICT
    baglam.load_verify_locations(cadata=SIGNIFY_KOK_SERTIFIKALARI)
    return baglam


def _sade_kimlik(kimlik):
    return str(kimlik).replace(":", "").strip().lower()


def kopru_kontrol(sertifika, kopru_kimligi):
    """Dogrulanmis sertifikanin ortak adi (CN) beklenen kopru mu?

    sertifika: SSLSocket.getpeercert() sozlugu. kopru_kimligi bossa yalniz
    zincir dogrulamasiyla yetinilir (herhangi bir gercek Hue koprusu).
    """
    if not kopru_kimligi:
        return
    if _sade_kimlik(kopru_kimligi) == "doldur":
        # ornek kayittan kalan yer tutucu (kayit.YER_TUTUCU): "baska kopru"
        # diye yaniltma; anahtar yine gitmez
        raise HueSertifikaHatasi(
            "kayıtta kopru_kimligi doldurulmamış (DOLDUR yazıyor); "
            "`%s` doğru değeri yazar, ya da alanı sil" % ESLESTIRME_KOMUTU)
    adlar = [deger for parca in (sertifika or {}).get("subject", ())
             for alan, deger in parca if alan == "commonName"]
    if _sade_kimlik(kopru_kimligi) not in [_sade_kimlik(a) for a in adlar]:
        raise HueSertifikaHatasi(
            "Hue koprusunun sertifikasi baska bir kopruye ait "
            "(beklenen %s, gelen %s)"
            % (_sade_kimlik(kopru_kimligi), ", ".join(adlar) or "ad yok"))


# --- tasima ---

def _anahtar_gecerli_bicimde(anahtar):
    """Gercek anahtar bosluksuz, yazdirilabilir ASCII'dir."""
    return (isinstance(anahtar, str) and anahtar != ""
            and anahtar.isascii() and anahtar.isprintable()
            and " " not in anahtar)


def http_istek(adres, yontem, yol, govde=None, anahtar=None,
               kopru_kimligi=None, dogrula=True):
    """Kopruye tek HTTPS istek/yanit -> (durum kodu, cozulmus JSON | None).

    Sertifika (ve verildiyse kopru kimligi) istek GONDERILMEDEN once
    denetlenir: anahtar dogrulanmamis bir karsi tarafa hic yazilmaz.
    Testler bu fonksiyonu sahteler.
    """
    if anahtar is not None and not _anahtar_gecerli_bicimde(anahtar):
        # orn. gizli.ornek.json'daki aciklama satiri kopyalanmis: basliga
        # yazilamaz (UnicodeEncodeError) ya da baslik bozar — hic gonderme.
        raise HueYetkiHatasi(
            "kayitli Hue anahtari gecerli bicimde degil; `%s` ile yeniden "
            "esle" % ESLESTIRME_KOMUTU)
    baglanti = http.client.HTTPSConnection(
        adres, timeout=ZAMANASIMI_SN, context=tls_baglami(dogrula))
    try:
        try:
            baglanti.connect()
        except ssl.SSLCertVerificationError as hata:
            raise HueSertifikaHatasi(
                "Hue koprusunun sertifikasi dogrulanamadi: %s"
                % (getattr(hata, "verify_message", "") or hata)) from hata
        if dogrula:
            kopru_kontrol(baglanti.sock.getpeercert(), kopru_kimligi)
        basliklar = {"Accept": "application/json"}
        veri = None
        if govde is not None:
            veri = json.dumps(govde).encode("utf-8")
            basliklar["Content-Type"] = "application/json"
        if anahtar:
            basliklar["hue-application-key"] = anahtar
        baglanti.request(yontem, yol, body=veri, headers=basliklar)
        yanit = baglanti.getresponse()
        ham = yanit.read()
        try:
            cozulmus = json.loads(ham.decode("utf-8"))
        except ValueError:
            cozulmus = None
        return yanit.status, cozulmus
    finally:
        baglanti.close()


def _hata_metni(yanit, anahtar):
    """Koprunun "errors" dizisinden okunur metin; anahtar asla icinde kalmaz
    (bu metin panele ve ntfy bildirimine gider)."""
    hatalar = yanit.get("errors") if isinstance(yanit, dict) else None
    parcalar = [str(h.get("description", h)) if isinstance(h, dict)
                else str(h) for h in hatalar or []]
    metin = "; ".join(p for p in parcalar if p)
    if anahtar:
        metin = metin.replace(anahtar, "***")
    return metin


def clip_istek(adres, anahtar, yontem, yol, govde=None, kopru_kimligi=None,
               dogrula=True):
    """CLIP v2 istegi -> yanitin "data" listesi; her hata exception olur.

    Sessizce yutulan hata, arizali isigi kapali isiktan ayirt edilemez
    kilar ve saglik() patlamaz (wiz/yeelight _yanit_kontrol ile ayni dert).
    """
    for bekleme in YENIDEN_DENEME_SN + (None,):
        kod, yanit = http_istek(adres, yontem, yol, govde=govde,
                                anahtar=anahtar, kopru_kimligi=kopru_kimligi,
                                dogrula=dogrula)
        if kod not in (429, 503) or bekleme is None:
            break
        time.sleep(bekleme)
    if kod == 403:
        raise HueYetkiHatasi(
            "Hue koprusu anahtari tanimiyor; `%s` ile yeniden esle"
            % ESLESTIRME_KOMUTU)
    aciklama = _hata_metni(yanit, anahtar)
    if kod == 404:
        raise HueHatasi(
            "Hue koprusunde bu kimlikte kaynak yok — cihazlar.json'daki "
            "hue_id/hue_tur yanlis ya da isik silinmis (%s)"
            % (aciklama or "HTTP 404"))
    if kod in (429, 503):
        raise HueHatasi("Hue koprusu mesgul (HTTP %d), sonra yeniden dene"
                        % kod)
    if kod >= 400 or aciklama:
        raise HueHatasi("hue hata (HTTP %d): %s"
                        % (kod, aciklama or "aciklama yok"))
    if not isinstance(yanit, dict):
        raise HueHatasi("hue: anlasilmayan yanit (HTTP %d)" % kod)
    return yanit.get("data") or []


# --- renk hesabi (katsayilar: bkz. modul basligi, ikincil kaynak) ---

def _dogrusal(k):
    """sRGB bileseni (0-1) -> dogrusal isik (gamma duzeltmesi)."""
    return ((k + 0.055) / 1.055) ** 2.4 if k > 0.04045 else k / 12.92


def _gamali(k):
    return 12.92 * k if k <= 0.0031308 else 1.055 * k ** (1 / 2.4) - 0.055


def _ucgenin_icinde(p, ucgen):
    (kx, ky), (yx, yy), (mx, my) = ucgen
    v1, v2, q = (yx - kx, yy - ky), (mx - kx, my - ky), (p[0] - kx, p[1] - ky)
    payda = v1[0] * v2[1] - v1[1] * v2[0]
    if abs(payda) < 1e-9:
        return True  # bozuk ucgen bildirilmis: sikistirma yapma
    s = (q[0] * v2[1] - q[1] * v2[0]) / payda
    t = (v1[0] * q[1] - v1[1] * q[0]) / payda
    return s >= 0 and t >= 0 and s + t <= 1


def _kenara_en_yakin(a, b, p):
    ab = (b[0] - a[0], b[1] - a[1])
    boy2 = ab[0] * ab[0] + ab[1] * ab[1]
    t = 0.0 if boy2 == 0 else max(0.0, min(1.0, (
        (p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / boy2))
    return (a[0] + ab[0] * t, a[1] + ab[1] * t)


def ucgene_cek(p, ucgen):
    """xy noktasi isigin renk ucgeninin disindaysa en yakin kenar noktasi."""
    if ucgen is None or _ucgenin_icinde(p, ucgen):
        return p
    kirmizi, yesil, mavi = ucgen
    adaylar = [_kenara_en_yakin(a, b, p) for a, b in (
        (kirmizi, yesil), (yesil, mavi), (mavi, kirmizi))]
    return min(adaylar,
               key=lambda n: (n[0] - p[0]) ** 2 + (n[1] - p[1]) ** 2)


def rgb_xy(r, g, b, ucgen=None):
    """(r, g, b) 0-255 -> CIE (x, y); ucgen verilirse icine cekilir."""
    r, g, b = (_dogrusal(k / 255) for k in (r, g, b))
    X = r * 0.664511 + g * 0.154324 + b * 0.162028
    Y = r * 0.283881 + g * 0.668433 + b * 0.047685
    Z = r * 0.000088 + g * 0.072310 + b * 0.986039
    toplam = X + Y + Z
    if toplam <= 0:
        raise ValueError("siyahin xy karsiligi yok")
    x, y = ucgene_cek((X / toplam, Y / toplam), ucgen)
    return round(x, 4), round(y, 4)


def xy_rgb(x, y):
    """CIE (x, y) -> ton olarak (r, g, b): en parlak bilesen 255.

    Parlaklik xy'de yoktur (ayri "dimming"); ters donusum tam parlaklikta
    yapilir, sRGB'nin gosteremedigi (eksi cikan) bilesenler 0'a cekilir.
    """
    y = max(float(y), 1e-6)
    X, Y, Z = x / y, 1.0, (1 - x - y) / y
    dogrusal = [max(0.0, k) for k in (
        X * 1.656492 - Y * 0.354851 - Z * 0.255038,
        -X * 0.707196 + Y * 1.655397 + Z * 0.036152,
        X * 0.051713 - Y * 0.121364 + Z * 1.011530)]
    en_buyuk = max(dogrusal)
    if en_buyuk <= 0:
        raise ValueError("xy noktasi renge cevrilemedi")
    return tuple(int(round(255 * _gamali(k / en_buyuk))) for k in dogrusal)


def _ozellik_oku(kaynak):
    """Isik kaynagindan yetenekler: renk var mi, renk ucgeni, mirek araligi
    (None = renk sicakligi yok)."""
    renk, sicaklik = kaynak.get("color"), kaynak.get("color_temperature")
    ucgen = None
    if isinstance(renk, dict):
        try:
            ucgen = tuple((float(renk["gamut"][k]["x"]),
                           float(renk["gamut"][k]["y"]))
                          for k in ("red", "green", "blue"))
        except (KeyError, TypeError, ValueError):
            ucgen = None
    mirek = None
    if isinstance(sicaklik, dict):
        sema = sicaklik.get("mirek_schema")
        sema = sema if isinstance(sema, dict) else {}
        en_az, en_cok = sema.get("mirek_minimum"), sema.get("mirek_maximum")
        # Bazi cihazlar 0 / 65535 gibi anlamsiz sinir bildiriyor (aiohue de
        # ayni duzeltmeyi yapiyor).
        if not isinstance(en_az, (int, float)) or not 50 <= en_az <= 1000:
            en_az = MIREK_ARALIGI[0]
        if not isinstance(en_cok, (int, float)) or not en_az < en_cok <= 1000:
            en_cok = MIREK_ARALIGI[1]
        mirek = (int(en_az), int(en_cok))
    return {"renk": isinstance(renk, dict), "ucgen": ucgen, "mirek": mirek}


_GRUP_OZELLIGI = {"renk": True, "ucgen": None, "mirek": MIREK_ARALIGI}


def kaynak_yolu(tur, kimlik=None):
    yol = "/clip/v2/resource/" + tur
    return yol if kimlik is None else yol + "/" + quote(str(kimlik), safe="")


@kaydet("hue")
class HueSurucu(Surucu):
    EYLEM_BILGI = {
        "renk_sicakligi": {"en_az": KELVIN_ARALIGI[0],
                           "en_cok": KELVIN_ARALIGI[1]},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._ozellik = None  # ilk durum() okumasinda dolar (yalniz "light")
        for alan in ("adres", "hue_id"):
            if not cihaz.get(alan):
                raise ValueError("hue cihazi icin %s gerekli" % alan)
        self._tur = cihaz.get("hue_tur", "light")
        if self._tur not in TURLER:
            raise ValueError("hue_tur %r olamaz; secenekler: %s"
                             % (self._tur, ", ".join(TURLER)))
        self._anahtar_adi = cihaz.get("anahtar_adi", VARSAYILAN_ANAHTAR_ADI)
        if not gizli.get(self._anahtar_adi):
            raise ValueError("Hue eslestirilmemis (gizli.json'da %s yok): "
                             "once `%s` calistir"
                             % (self._anahtar_adi, ESLESTIRME_KOMUTU))

    def _istek(self, yontem, govde=None):
        """Bu kaydin kaynagina tek istek -> "data" listesi."""
        return clip_istek(
            self.cihaz["adres"], self.gizli[self._anahtar_adi], yontem,
            kaynak_yolu(self._tur, self.cihaz["hue_id"]), govde,
            kopru_kimligi=self.cihaz.get("kopru_kimligi"),
            # yalniz acikca `false` kapatir; bos/yanlis deger dogrulamayi
            # sessizce dusurmesin
            dogrula=self.cihaz.get("tls_dogrulama") is not False)

    def ac(self):
        self._istek("PUT", {"on": {"on": True}})

    def kapat(self):
        self._istek("PUT", {"on": {"on": False}})

    def _ozellikler(self):
        """Isigin yetenekleri; bilinmiyorsa bir kez durum okunur."""
        if self._tur != "light":
            return _GRUP_OZELLIGI
        if self._ozellik is None:
            self.durum()
        return self._ozellik

    def parlaklik(self, deger):
        """Parlakligi ayarlar (1-100); kapaliysa acar."""
        # Hue'da 0 "en kisik"tir, kapatmaz; yeelight gibi 1-100. Kapali
        # isikta yalniz "dimming" gorunur bir sey yapmadigi icin birlikte
        # acilir (aiohue set_brightness de boyle yapiyor).
        deger = isik.sinirla(deger, 1, 100, "parlaklik")
        self._istek("PUT", {"on": {"on": True},
                            "dimming": {"brightness": deger}})

    def parlaklik_kis(self):
        """Parlakligi bir adim (20 puan) kisar; kapali isiga dokunmaz."""
        isik.adim_at(self, -1)

    def parlaklik_yukselt(self):
        """Parlakligi bir adim (20 puan) yukseltir; kapali isigi yalniz acar."""
        isik.adim_at(self, +1)

    def renk(self, deger):
        """Rengi ayarlar: "#rrggbb" (yalniz ton; parlaklik ayri). Kapaliysa acar."""
        r, g, b = isik.renk_coz(deger)
        ozellik = self._ozellikler()
        if not ozellik["renk"]:
            raise isik.DesteklenmiyorHatasi(
                "bu Hue isigi renk desteklemiyor (yalniz beyaz)")
        x, y = rgb_xy(r, g, b, ozellik["ucgen"])
        self._istek("PUT", {"on": {"on": True},
                            "color": {"xy": {"x": x, "y": y}}})

    def renk_sicakligi(self, deger):
        """Beyazin tonunu ayarlar: Kelvin, 2000 (sicak) - 6500 (soguk). Kapaliysa acar."""
        kelvin = isik.sinirla(deger, 1000, 20000, "renk sicakligi")
        ozellik = self._ozellikler()
        if ozellik["mirek"] is None:
            raise isik.DesteklenmiyorHatasi(
                "bu Hue isigi renk sicakligi desteklemiyor")
        en_az, en_cok = ozellik["mirek"]
        mirek = max(en_az, min(en_cok, int(round(1000000 / kelvin))))
        self._istek("PUT", {"on": {"on": True},
                            "color_temperature": {"mirek": mirek}})

    def durum(self):
        veri = self._istek("GET")
        if not veri or not isinstance(veri[0], dict):
            raise HueHatasi("hue: kopru bos durum dondurdu")
        kaynak = veri[0]
        if self._tur == "light":
            self._ozellik = _ozellik_oku(kaynak)
        parlaklik = (kaynak.get("dimming") or {}).get("brightness")
        if parlaklik is not None:
            parlaklik = max(1, min(100, int(round(parlaklik))))
        # Isik beyaz tonundaysa mirek gecerlidir; renkteyken kopru
        # "mirek_valid": false der ve renk xy'den okunur.
        renk = renk_sicakligi = None
        sicaklik = kaynak.get("color_temperature")
        sicaklik = sicaklik if isinstance(sicaklik, dict) else {}
        mirek = sicaklik.get("mirek")
        if (sicaklik.get("mirek_valid", True)
                and isinstance(mirek, (int, float)) and mirek > 0):
            renk_sicakligi = int(round(1000000 / mirek))
        else:
            try:
                xy = kaynak["color"]["xy"]
                renk = isik.hex_yaz(*xy_rgb(float(xy["x"]), float(xy["y"])))
            except (KeyError, TypeError, ValueError):
                renk = None  # renksiz isik ya da oda grubu (bos "color")
        return {"acik": bool((kaynak.get("on") or {}).get("on")),
                "parlaklik": parlaklik,
                "renk": renk,
                "renk_sicakligi": renk_sicakligi}

    def saglik(self):
        # Kopruye ulasir + anahtari + kaynagin varligini sinar. Ampulun
        # kendisi (fisi cekik mi) buradan gorunmez — kopru son bildigini
        # soyler; ulasamazsa OSError/HueHatasi yukari cikar.
        self.durum()
