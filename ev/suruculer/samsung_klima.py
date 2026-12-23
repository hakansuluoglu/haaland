"""Samsung klima surucusu — yerel ag, bulutsuz, HA'siz (port 8888 REST).

Hedef cihaz: SSDP'de `SHP/1.0 Air_Conditioner` diye tanitan, 8888'de HTTPS
dinleyen Samsung oda klimalari (2016-2019 "yeni nesil"; 2878 portlu eski
XML protokolu ve 2020 sonrasi yalniz-bulut modeller BU surucu degil).

cihazlar.json kaydi:
  adres        klimanin IP'si (modemden sabit IP ver)
  token_adi    ops. — gizli.json'daki token'in adi; yoksa adresten turer
               ("samsung_klima_token_192_168_1_64")
  sertifika    ops. — istemci sertifikasinin yolu (asagida "Sertifika")
  parmak_izi   ops. — klimanin kendi sertifikasinin SHA-256'si; verilirse
               token baska bir cihaza gonderilmez (klima_esle basar)
  cihaz_no     ops. — /devices/<no>; vars. "0" (tek ic unite)

Kurulum: `python -m ev.arac.klima_esle --adres <ip>` — token'i alir,
ev/gizli.json'a yazar, yapistirilacak kaydi basar.

Eylemler (adlar diger suruculerle ayni, yenisi fan_hizi/salinim/ozel_mod):
  ac, kapat
  sicaklik_ayarla(16-30 °C; aralik disi deger sinira cekilir)
  mod(sogutma | isitma | nem_alma | fan | otomatik)
  fan_hizi(otomatik | dusuk | orta | yuksek | cok_yuksek; ya da 0-4)
  salinim(kapali | dikey | yatay | hepsi)
  ozel_mod(kapali | sessiz | uyku | hizli | konfor)  ("turbo" = hizli,
           eski ad: fan turbosuyla karismasin diye degisti)
  bip, oto_kurutma, hava_temizleme(ac | kapat) — tek anahtar; durumdaki
           ayni adli alan (True/False/None) anahtarin halidir
  durum -> {"acik", "sicaklik", "hedef_sicaklik", "mod", "fan_hizi",
            "salinim", "ozel_mod", "dis_sicaklik", "filtre_uyarisi", "bip",
            "oto_kurutma", "hava_temizleme", "fan_basamak", "model"}
mod/sicaklik_ayarla klimayi KENDILIGINDEN ACMAZ (gece rutininde surpriz
olmasin); acmak icin `ac`. Panelin "kapaliyken moda dokun" istegi
`eylem("ac", <mod>)`dir: acar, sonra o moda gecer (acilis_modu'nu ezer).
`ac` metodunun kendisi deger ALMAZ — eylem listesinde (Claude araci, rutin
adimlari) "ac" degersiz kalsin diye yonlendirme eylem()'dedir. Klimanin
desteklemedigi mod (orn. yalniz sogutan modelde isitma) klimanin verdigi
HTTP hatasi olarak cikar.

Secenekler (Mode.options) ONEKTEN okunur ("Volume_100", "OutdoorTemp_71");
sira numarasi modelden modele kayar. Gercek cihazda (TP6X_RAC_17K)
denenenler: Volume_Mute/Volume_100, Autoclean_On/Off, Spi_On/Off
klima acikken de kapaliyken de tuttu; Sleep_1 TUTMADI (cihaz tarafinda
kapanma zamanlayicisi yok: sunucuda, ev/kapanma.py); Comode_WindFree
reddedildi; Comode_Speed ve Comode_2Step fan hizini otomatige (0) ceker.
Dis sicaklik "OutdoorTemp_N - 55" YAKLASIKTIR (71 iken disarisi ~15 °C).
`supportedModes` GUVENILMEZ (klima isitirken listede Heat yok): hicbir
yerde kullanilmaz, durumda da tasinmaz. Filtre: `Alarms`'ta FilterAlarm ya
da FilterCleanAlarm_N (N>0) -> filtre_uyarisi; sifirlama komutu bilinmiyor.
FilterTime_N calisma saati DEGIL (kardes modelde de ayni 10000): okunmaz.
Yazmadan sonra cihaz yeni degeri ~3 sn sonra bildirir: o pencerede durum
sunucu onbelleginde kisa tutulur (DURUM_ONBELLEK_SN).

Protokol (kaynak: acik kaynak entegrasyonlarin kodu — resmi belge yok):
  GET  /devices                       tum durum ({"Devices": [{...}]})
  PUT  /devices/0                     {"Operation": {"power": "On"|"Off"}}
  PUT  /devices/0/temperatures/0      {"desired": 24}
  PUT  /devices/0/mode                {"modes": ["Cool"]} | {"options":
                                      ["Comode_Quiet"]}
  PUT  /devices/0/wind                {"speedLevel": 0-4} | {"direction":
                                      "Fix"}
  Her istekte `Authorization: Bearer <token>`.
  Kaynaklar: SebuZet/samsungrac `samsungrac.yaml` + `connection_request.py`
  (test_json), ismaelrivas/samsungrac `protocol_8888.py` (Samsung8888Client),
  jorgefspereira/home-assistant-custom-components `climate.py`
  (_http_request), cicciovo/homebridge-samsung-airconditioner `index.js`.

Tasima (tum politika TEK yerde: tls_baglami + http_istek):
  - http.client/urllib BILEREK yok: klimanin HTTP'si standart disi (bazi
    yazilimlar Content-Length de chunked da gondermeden govde yolluyor,
    baslik satirlari RFC'ye uymayabiliyor). Ham TLS soketi + toleransli
    cozucu (yanit_coz) kullanilir; `Connection: close`, her istek ayri
    baglanti; ayni adrese istekler siraya girer (cihaz tek baglanti
    kaldiriyor).
  - TLS: cihaz eski. TLS 1.0-1.2, `ALL:@SECLEVEL=0`, eski tip yeniden
    anlasma izni (OP_LEGACY_SERVER_CONNECT). Bu ayarlar YALNIZ bu
    surucunun baglamina uygulanir; makinenin geri kalani etkilenmez.
  - Klimanin sertifikasi DOGRULANMAZ (CERT_NONE): hicbir entegrasyon
    dogrulamiyor, hangi koke baglandigi belgelenmemis. Yerine istege bagli
    sabitleme var: kayittaki `parmak_izi` tutmazsa token gonderilmez.

Sertifika (ac14k_m.pem):
  Klima, istemci sertifikasi olmayan istegi HTTP 400 "No required SSL
  certificate was sent" ile reddeder. Butun topluluk entegrasyonlarinin
  kullandigi dosya `ac14k_m.pem`: konusu "CN=AC14K_M, O=Samsung
  Electronics", zinciri Samsung'un kendi kokunde bitiyor, icinde OZEL
  ANAHTAR var. Kokeni hicbir kaynakta belgelenmemis (Samsung'un kendi
  yazilimindan cikarildigi soylenir — TEYITSIZ). Bu dosya depoya KONMAZ:
  ucuncu tarafa ait anahtar malzemesi ve dagitan depolarda onu kapsayan
  bir lisans beyani yok.
  Surucu dosyayi su sirayla arar: kayittaki `sertifika` -> EV_KLIMA_SERTIFIKA
  ortam degiskeni -> ~/.config/ev/ac14k_m.pem. Nereden alinacagi:
  ev/README.md "Samsung klima".

⚠️ Gercek cihaz: yalniz bir klimada (TP6X_RAC_17K) durum okuma,
acma / kapama, sicaklik ayari ve yukaridaki secenekler denendi; sogutma
modu denenmedi. O denemenin hangi isletim sisteminden yapildigi ve
token'in eslestirme araciyla (ev/arac/klima_esle.py, kendi basligina bak)
alinip alinmadigi kayitli degil; baska modeller denenmedi. Baska bir klimada ilk bakilacak yerler: (1) token alma (bazi yeni yazilimlarda
calismadigi bildirildi), (2) TLS el sikismasi (cihazin istedigi sifre o
makinenin OpenSSL'inde derlenmemis olabilir: 3DES/RC4), (3) cercevesiz
yanitlarin okunmasi.
"""
import collections
import hashlib
import json
import math
import os
import re
import socket
import ssl
import threading
import time
import warnings
from pathlib import Path

from ev.surucu import Surucu, kaydet

PORT = 8888
ZAMANASIMI_SN = 8.0
# Basliklar geldikten sonra cihaz susarsa (baglantiyi kapatmayan yazilim)
# bu kadar beklenir, eldeki yanit kullanilir.
BOSTA_SN = 2.0
PARMAK_IZI_ZAMANASIMI_SN = 4.0  # yalniz el sikismasi (parmak_izi_oku)
AZAMI_YANIT = 1 << 20
SIFRELER = "ALL:@SECLEVEL=0"
SERTIFIKA_ORTAM = "EV_KLIMA_SERTIFIKA"
VARSAYILAN_SERTIFIKA = "~/.config/ev/ac14k_m.pem"
# Dogru dosyayi tanimak icin: icindeki AC14K_M sertifikasinin (DER) SHA-256'si.
AC14K_M_SHA256 = ("6ab4638ff5eb3c4fa46f620bfd727eda"
                  "294652b5bca817a1c9509878d543dfe8")
VARSAYILAN_TOKEN_ONEKI = "samsung_klima_token_"
ESLESTIRME_KOMUTU = "python -m ev.arac.klima_esle --adres <klima IP>"
SICAKLIK_ARALIGI = (16, 30)

# (bizim ad, klimanin degeri, paneldeki etiket)
MODLAR = (("sogutma", "Cool", "Soğutma"), ("isitma", "Heat", "Isıtma"),
          ("nem_alma", "Dry", "Nem alma"), ("fan", "Wind", "Fan"),
          ("otomatik", "Auto", "Otomatik"))
FAN_HIZLARI = (("otomatik", 0, "Otomatik"), ("dusuk", 1, "Düşük"),
               ("orta", 2, "Orta"), ("yuksek", 3, "Yüksek"),
               ("cok_yuksek", 4, "Çok yüksek"))
SALINIMLAR = (("kapali", "Fix", "Kapalı"), ("dikey", "Up_And_Low", "Dikey"),
              ("yatay", "Left_And_Right", "Yatay"), ("hepsi", "All", "Hepsi"))
OZEL_MODLAR = (("kapali", "Comode_Off", "Kapalı"),
               ("sessiz", "Comode_Quiet", "Sessiz"),
               ("uyku", "Comode_Sleep", "Uyku"),
               ("hizli", "Comode_Speed", "Hızlı"),
               ("konfor", "Comode_Comfort", "Konfor"))
OZEL_MOD_ONEKI = "Comode_"
# Ayni anlama gelen diger soyleyisler (sesli komut / Claude araci icin).
ES_ANLAMLILAR = {
    "mod": {"cool": "sogutma", "soguk": "sogutma", "heat": "isitma",
            "sicak": "isitma", "dry": "nem_alma", "kurutma": "nem_alma",
            "nem": "nem_alma", "wind": "fan", "fan_only": "fan",
            "vantilator": "fan", "auto": "otomatik", "oto": "otomatik"},
    "fan hizi": {"auto": "otomatik", "oto": "otomatik", "low": "dusuk",
                 "medium": "orta", "high": "yuksek", "max": "cok_yuksek",
                 "turbo": "cok_yuksek", "en_yuksek": "cok_yuksek"},
    "salinim": {"off": "kapali", "sabit": "kapali", "vertical": "dikey",
                "horizontal": "yatay", "both": "hepsi", "all": "hepsi"},
    "ozel mod": {"off": "kapali", "yok": "kapali", "quiet": "sessiz",
                 "sleep": "uyku", "speed": "hizli", "turbo": "hizli",
                 "comfort": "konfor"},
}

# Tek anahtarli secenekler: eylem adi -> (onek, acik deger, kapali deger).
# Durumdaki ayni adli alan anahtarin halidir (True / False / yoksa None).
ANAHTARLAR = {"bip": ("Volume_", "Volume_100", "Volume_Mute"),
              "oto_kurutma": ("Autoclean_", "Autoclean_On", "Autoclean_Off"),
              "hava_temizleme": ("Spi_", "Spi_On", "Spi_Off")}
_ACIK_SOZLER = ("ac", "acik", "on", "evet", "1", "true")
_KAPALI_SOZLER = ("kapat", "kapali", "off", "hayir", "0", "false")
DIS_SICAKLIK_FARKI = 55     # OutdoorTemp_N -> N - 55 °C (yaklasik)
FILTRE_ALARMI = "FilterAlarm"

_TR_DUZ = str.maketrans("İIıçğöşüÇĞÖŞÜ", "iiicgosucgosu")
_DURUM_SATIRI = re.compile(rb"^HTTP/\d\.\d\s+(\d{3})")
_BASLIK_SONU = re.compile(rb"\r?\n\r?\n")
_GECERSIZ_TOKEN = re.compile(r"token is not valid|invalid token")

Yanit = collections.namedtuple("Yanit", "kod veri metin bitti parmak_izi",
                               defaults=(None,))


class SamsungKlimaHatasi(RuntimeError):
    """Klima istegi reddetti, hata bildirdi ya da anlasilmayan yanit verdi."""


class SamsungKlimaYetkiHatasi(SamsungKlimaHatasi):
    """Klima token'i tanimiyor — yeniden eslestirmek gerekir."""


class SamsungKlimaSertifikaHatasi(SamsungKlimaHatasi):
    """Istemci sertifikasi (ac14k_m.pem) yok/bozuk ya da klimanin kendi
    sertifikasi kayittaki parmak iziyle tutmuyor."""


# --- sertifika + TLS politikasi: baska hicbir yerde ssl ayari yapilmaz ---

def sertifika_yolu(cihaz=None, ortam=None):
    """Istemci sertifikasinin yolu: kayit > ortam degiskeni > varsayilan."""
    ortam = os.environ if ortam is None else ortam
    yol = Path((cihaz or {}).get("sertifika") or ortam.get(SERTIFIKA_ORTAM)
               or VARSAYILAN_SERTIFIKA).expanduser()
    # goreli yol ev/ dizinine goredir (calisma dizinine degil)
    return yol if yol.is_absolute() else Path(__file__).resolve(
        ).parents[1] / yol


def _temel_baglam(sunucu=False):
    """Eski cihazin konusabildigi TLS ayari (sertifika yuklenmeden).

    Sira onemli: SECLEVEL=0 sertifika yuklenmeden ONCE ayarlanmali, yoksa
    SHA-1 imzali ac14k_m.pem "ca md too weak" diye reddedilir.
    """
    baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if sunucu
                            else ssl.PROTOCOL_TLS_CLIENT)
    baglam.check_hostname = False
    baglam.verify_mode = ssl.CERT_NONE
    baglam.set_ciphers(SIFRELER)
    with warnings.catch_warnings():
        # TLS 1.0 Python'da "kullanimdan kalkiyor" uyarisi verir; cihaz
        # yukseltilemedigi icin bilerek aciliyor.
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            baglam.minimum_version = ssl.TLSVersion.TLSv1
        except (ValueError, ssl.SSLError):
            pass  # bu OpenSSL TLS 1.0'siz derlenmis: elindekiyle dener
    # 1.3 selamlamasi eski sunuculari sasirtabiliyor; cihaz en cok 1.2.
    baglam.maximum_version = ssl.TLSVersion.TLSv1_2
    baglam.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0)
    return baglam


def tls_baglami(sertifika, sunucu=False):
    """Klimayla konusacak (sunucu=True: klimadan token bekleyecek) TLS
    baglami; sertifika dosyasi yoksa/bozuksa SamsungKlimaSertifikaHatasi."""
    yol = Path(sertifika)
    if not yol.is_file():
        raise SamsungKlimaSertifikaHatasi(
            "Samsung klima sertifika dosyasi yok: %s — ac14k_m.pem dosyasini "
            "oraya koy (nereden alinir: ev/README.md 'Samsung klima')" % yol)
    baglam = _temel_baglam(sunucu)
    try:
        baglam.load_cert_chain(str(yol))
    except (ssl.SSLError, OSError, ValueError) as hata:
        raise SamsungKlimaSertifikaHatasi(
            "Samsung klima sertifika dosyasi okunamadi: %s (%s) — dosya "
            "ac14k_m.pem'in tamami mi? (ev/README.md 'Samsung klima')"
            % (yol, getattr(hata, "reason", None) or type(hata).__name__)
        ) from hata
    return baglam


def parmak_izi_hesapla(der):
    """Sertifikanin (DER baytlari) SHA-256'si, kucuk harf onaltilik."""
    return hashlib.sha256(der or b"").hexdigest()


def _sade_iz(parmak_izi):
    return re.sub(r"[^0-9a-f]", "", str(parmak_izi).lower())


def sertifika_dogru_dosya_mi(sertifika):
    """Dosyada beklenen AC14K_M sertifikasi var mi? (yalniz bilgi icin;
    okunamayan dosyada False)."""
    try:
        metin = Path(sertifika).read_text(encoding="ascii", errors="ignore")
        bloklar = re.findall(r"-----BEGIN CERTIFICATE-----.*?"
                             r"-----END CERTIFICATE-----", metin, re.S)
        return any(parmak_izi_hesapla(ssl.PEM_cert_to_DER_cert(b))
                   == AC14K_M_SHA256 for b in bloklar)
    except (OSError, ValueError):
        return False


# --- tasima ---

_KILITLER = {}
_KILITLER_KILIDI = threading.Lock()


def _kilit(adres):
    """Ayni klimaya ayni anda tek baglanti (panel yoklamasi + komut)."""
    with _KILITLER_KILIDI:
        return _KILITLER.setdefault(adres, threading.Lock())


def token_adi(adres):
    """gizli.json'daki varsayilan token adi: adresten turer."""
    return VARSAYILAN_TOKEN_ONEKI + re.sub(r"[^0-9A-Za-z]+", "_", str(adres))


def _token_gecerli_bicimde(token):
    """Gercek token bosluksuz, yazdirilabilir ASCII'dir (gizli.ornek.json'daki
    aciklama satiri ya da satir sonu iceren deger basliga yazilmaz)."""
    return (isinstance(token, str) and token != "" and token.isascii()
            and token.isprintable() and " " not in token)


def istek_baytlari(yontem, yol, host, govde=None, token=None, basliklar=None):
    """HTTP/1.1 istegi bayt olarak. Baslik adlarinin harf buyuklugu oldugu
    gibi korunur (cihaz yazilimi kucuk harfli basliklari reddedebiliyor)."""
    satirlar = ["%s %s HTTP/1.1" % (yontem, yol), "Host: %s" % host,
                "Connection: close"]
    if token:
        satirlar.append("Authorization: Bearer %s" % token)
    for ad, deger in (basliklar or {}).items():
        satirlar.append("%s: %s" % (ad, deger))
    veri = b""
    if govde is not None:
        veri = json.dumps(govde, ensure_ascii=False).encode("utf-8")
        satirlar.append("Content-Type: application/json")
        satirlar.append("Content-Length: %d" % len(veri))
    elif yontem not in ("GET", "HEAD"):
        satirlar.append("Content-Length: 0")
    return "\r\n".join(satirlar).encode("utf-8") + b"\r\n\r\n" + veri


def _parcalari_birlestir(govde):
    """Transfer-Encoding: chunked govdesi -> (birlesik bayt, bitti mi)."""
    birlesik, konum = b"", 0
    while True:
        satir_sonu = govde.find(b"\n", konum)
        if satir_sonu < 0:
            return birlesik, False
        try:
            boyut = int(govde[konum:satir_sonu].split(b";")[0].strip(), 16)
        except ValueError:
            return birlesik, False
        if boyut == 0:
            return birlesik, True
        bas = satir_sonu + 1
        if len(govde) < bas + boyut:
            return birlesik + govde[bas:], False
        birlesik += govde[bas:bas + boyut]
        konum = bas + boyut
        while govde[konum:konum + 1] in (b"\r", b"\n"):
            konum += 1


def yanit_coz(ham):
    """O ana dek gelen ham baytlar -> Yanit(kod, veri, metin, bitti).

    kod   durum satiri okunamadiysa None
    veri  govdedeki ilk JSON degeri; yoksa/yarimsa None
    metin govde, metin olarak (hata mesajlari icin)
    bitti yanit tamam mi: Content-Length doldu / chunked bitti / cercevesiz
          govdede tam bir JSON degeri olustu / govdesiz kod (204)
    """
    ilk = _DURUM_SATIRI.match(ham)
    kod = int(ilk.group(1)) if ilk else None
    ayrac = _BASLIK_SONU.search(ham)
    if kod is None or ayrac is None:
        return Yanit(kod, None, "", False)
    basliklar = {}
    for satir in re.split(rb"\r?\n", ham[:ayrac.start()])[1:]:
        ad, iki_nokta, deger = satir.partition(b":")
        if iki_nokta and ad.strip():
            basliklar[ad.strip().lower()] = deger.strip()
    govde = ham[ayrac.end():]
    cercevesiz = False
    if kod in (204, 304) or kod < 200:
        govde, bitti = b"", True
    elif b"chunked" in basliklar.get(b"transfer-encoding", b"").lower():
        govde, bitti = _parcalari_birlestir(govde)
    elif basliklar.get(b"content-length", b"").isdigit():
        uzunluk = int(basliklar[b"content-length"])
        bitti, govde = len(govde) >= uzunluk, govde[:uzunluk]
    else:
        cercevesiz, bitti = True, False
    metin = govde.decode("utf-8", "replace")
    veri = None
    if bitti or cercevesiz:
        try:
            veri, _ = json.JSONDecoder().raw_decode(metin.lstrip())
        except ValueError:
            veri = None
    if cercevesiz:
        bitti = veri is not None
    return Yanit(kod, veri, metin, bitti)


def _baglan(adres, port, sertifika, zamanasimi):
    """Klimaya TLS baglantisi acar. GERCEK AGA CIKAN TEK YER — testler bu
    fonksiyonu sahteler. Sertifika sorunu baglanmadan ONCE yakalanir."""
    baglam = tls_baglami(sertifika)
    ham = socket.create_connection((adres, port), timeout=zamanasimi)
    try:
        return baglam.wrap_socket(ham)
    except BaseException:
        ham.close()
        raise


def _yaniti_oku(soket):
    """Yanit tamamlanana, karsi taraf kapatana ya da susana dek okur."""
    ham = b""
    while len(ham) < AZAMI_YANIT:
        try:
            parca = soket.recv(65536)
        except (ssl.SSLEOFError, ssl.SSLZeroReturnError,
                ConnectionResetError):
            break  # eski cihaz kapanis bildirimi gondermeden kapatir
        except socket.timeout:
            if ham:
                break
            raise
        if not parca:
            break
        ham += parca
        yanit = yanit_coz(ham)
        if yanit.bitti:
            break
        if yanit.kod is not None and _BASLIK_SONU.search(ham):
            soket.settimeout(BOSTA_SN)
    return ham


def http_istek(adres, yontem, yol, govde=None, token=None, sertifika=None,
               parmak_izi=None, port=PORT, host=None, basliklar=None,
               zamanasimi=ZAMANASIMI_SN, yanitsiz_olur=False):
    """Klimaya tek HTTPS istek/yanit -> Yanit (parmak_izi: klimanin
    sertifikasinin gorulen SHA-256'si).

    Token bicimi ve (verildiyse) klimanin parmak izi istek GONDERILMEDEN
    once denetlenir: token yanlis cihaza yazilmaz.

    yanitsiz_olur=True: istek GITTIKTEN sonra yanit gelmezse/anlasilmazsa
    hata yerine kod=None'li Yanit doner (eslestirme istegi icin: orada
    onemli olan istegin gitmesi). Baglanamama her durumda exception'dir.
    """
    if token is not None and not _token_gecerli_bicimde(token):
        raise SamsungKlimaYetkiHatasi(
            "kayitli klima token'i gecerli bicimde degil; `%s` ile yeniden "
            "esle" % ESLESTIRME_KOMUTU)
    istek = istek_baytlari(yontem, yol, host or "%s:%d" % (adres, port),
                           govde, token, basliklar)
    with _kilit(adres):
        try:
            soket = _baglan(adres, port, sertifika or sertifika_yolu(),
                            zamanasimi)
        except ssl.SSLError as hata:
            raise SamsungKlimaHatasi(
                "klimayla guvenli baglanti (TLS) kurulamadi: %s"
                % (getattr(hata, "reason", None) or hata)) from hata
        try:
            gorulen = parmak_izi_hesapla(soket.getpeercert(binary_form=True))
            if parmak_izi and _sade_iz(parmak_izi) != gorulen:
                raise SamsungKlimaSertifikaHatasi(
                    "klimanin sertifikasi kayittaki parmak iziyle tutmuyor "
                    "(bu adreste baska bir cihaz olabilir); token "
                    "gonderilmedi. Klima degistiyse `%s` yeni parmak izini "
                    "basar" % ESLESTIRME_KOMUTU)
            soket.sendall(istek)
            try:
                ham = _yaniti_oku(soket)
            except OSError:
                if not yanitsiz_olur:
                    raise
                ham = b""
        finally:
            soket.close()
    yanit = yanit_coz(ham)
    if yanit.kod is None:
        if yanitsiz_olur:
            return Yanit(None, None, "", False, gorulen)
        raise SamsungKlimaHatasi("klima anlasilmayan bir yanit verdi "
                                 "(HTTP degil ya da bos)")
    return yanit._replace(parmak_izi=gorulen)


def parmak_izi_oku(adres, sertifika=None, port=PORT,
                   zamanasimi=PARMAK_IZI_ZAMANASIMI_SN):
    """Adresteki cihazin TLS sertifikasinin SHA-256'si — "bu adresteki
    klima kayitli klima mi?" sorusu icin (adres onarimi, ev/onarim.py).

    Yalniz TLS el sikismasi yapilir, HTTP istegi GONDERILMEZ: token hic
    yazilmaz, klimanin durumu sorulmaz. Baglanamama OSError (ssl.SSLError
    dahil), sertifika dosyasi sorunu SamsungKlimaSertifikaHatasi firlatir.
    """
    with _kilit(adres):
        soket = _baglan(adres, port, sertifika or sertifika_yolu(),
                        zamanasimi)
        try:
            return parmak_izi_hesapla(soket.getpeercert(binary_form=True))
        finally:
            soket.close()


def _hata_metni(yanit, token):
    """Klimanin hata govdesinden okunur kisa metin; token asla icinde
    kalmaz (bu metin panele ve ntfy bildirimine gider)."""
    veri = yanit.veri
    if isinstance(veri, dict) and veri.get("errorDescription"):
        metin = str(veri["errorDescription"])
    else:
        baslik = re.search(r"<title>(.*?)</title>", yanit.metin, re.S | re.I)
        metin = baslik.group(1) if baslik else yanit.metin
    metin = " ".join(metin.split())[:200]
    if token and isinstance(token, str):
        metin = metin.replace(token, "***")
    return metin


def yanit_denetle(yanit, token=None):
    """Klimanin yaniti hata ise uygun exception'i firlatir; degilse govdeyi
    (JSON | None) dondurur.

    Sessizce yutulan hata, arizali klimayi kapali klimadan ayirt edilemez
    kilar ve saglik() patlamaz.
    """
    if 200 <= yanit.kod < 300:
        return yanit.veri
    aciklama = _hata_metni(yanit, token)
    if yanit.kod in (401, 403) or _GECERSIZ_TOKEN.search(aciklama.lower()):
        raise SamsungKlimaYetkiHatasi(
            "klima token'i tanimiyor (HTTP %d); `%s` ile yeniden esle"
            % (yanit.kod, ESLESTIRME_KOMUTU))
    if "ssl certificate" in aciklama.lower():
        raise SamsungKlimaSertifikaHatasi(
            "klima istemci sertifikasini kabul etmedi (HTTP %d: %s) — "
            "ac14k_m.pem dogru dosya mi?" % (yanit.kod, aciklama))
    raise SamsungKlimaHatasi("klima hata verdi (HTTP %d): %s"
                             % (yanit.kod, aciklama or "aciklama yok"))


def api_istek(adres, token, yontem, yol, govde=None, **secenekler):
    """Token'li istek -> yanit govdesi (JSON | None); her hata exception."""
    return yanit_denetle(http_istek(adres, yontem, yol, govde=govde,
                                    token=token, **secenekler), token)


# --- deger cevirileri ---

def _sade(deger):
    """ "Soğutma", "NEM ALMA" -> "sogutma", "nem_alma"."""
    metin = str(deger).strip().translate(_TR_DUZ).lower()
    return "_".join(re.split(r"[\s_\-]+", metin)).strip("_")


def _secenek(tablo, deger, ne):
    """Kullanicinin soyledigi -> klimanin degeri; bilinmiyorsa ValueError."""
    ad = _sade(deger)
    ad = ES_ANLAMLILAR.get(ne, {}).get(ad, ad)
    for bizim, klimanin, _etiket in tablo:
        if ad in (bizim, _sade(klimanin)):
            return klimanin
    raise ValueError("%s %r olamaz; secenekler: %s"
                     % (ne, deger, ", ".join(t[0] for t in tablo)))


def _bizim_ad(tablo, klimanin):
    """Klimanin degeri -> bizim ad; tabloda yoksa deger oldugu gibi."""
    for bizim, deger, _etiket in tablo:
        if deger == klimanin:
            return bizim
    return klimanin


def _oneriler(tablo):
    return [(etiket, bizim) for bizim, _klimanin, etiket in tablo]


def _sayi(deger, ne):
    """Sayiya cevirir ("21,5" de olur); cevrilemezse ValueError."""
    if isinstance(deger, bool) or deger is None:
        raise ValueError("%s sayi olmali: %r" % (ne, deger))
    try:
        sayi = float(str(deger).strip().replace(",", ".")
                     if isinstance(deger, str) else deger)
    except (TypeError, ValueError):
        raise ValueError("%s sayi olmali: %r" % (ne, deger)) from None
    if not math.isfinite(sayi):
        raise ValueError("%s sayi olmali: %r" % (ne, deger))
    return sayi


def _secenek_degeri(secenekler, onek):
    """Mode.options'tan oneki tutan ILK ogenin oneksiz kismi; yoksa None.
    ("OutdoorTemp_71", onek "OutdoorTemp_" -> "71")."""
    for s in secenekler:
        if isinstance(s, str) and s.startswith(onek):
            return s[len(onek):]
    return None


def _anahtar_hali(secenekler, onek, acik):
    """Tek anahtarli secenegin hali: True / False; secenek yoksa None.
    Volume_N (N>0) acik sayilir: bazi yazilimlar ses duzeyi bildirir."""
    deger = _secenek_degeri(secenekler, onek)
    if deger is None:
        return None
    if onek + deger == acik:
        return True
    return deger.isdigit() and int(deger) > 0


def _dis_sicaklik(secenekler):
    ham = _secenek_degeri(secenekler, "OutdoorTemp_")
    try:
        derece = int(ham) - DIS_SICAKLIK_FARKI
    except (TypeError, ValueError):
        return None
    return derece if -40 <= derece <= 60 else None


def _filtre_uyarisi(secenekler, alarmlar):
    temizle = _secenek_degeri(secenekler, "FilterCleanAlarm_")
    if temizle is not None and temizle.isdigit() and int(temizle) > 0:
        return True
    return any(isinstance(a, dict) and FILTRE_ALARMI in str(a.get("code", ""))
               for a in (alarmlar if isinstance(alarmlar, list) else []))


def _anahtar_degeri(deger, ne):
    """"ac" / "kapat" / True / False / 1 / 0 -> bool; anlamsizsa ValueError."""
    if isinstance(deger, bool):
        return deger
    if isinstance(deger, (int, float)) and deger in (0, 1):
        return bool(deger)
    ad = _sade(deger) if isinstance(deger, str) else None
    if ad in _ACIK_SOZLER:
        return True
    if ad in _KAPALI_SOZLER:
        return False
    raise ValueError("%s %r olamaz; secenekler: ac, kapat" % (ne, deger))


def _al(sozluk, *yol):
    """Ic ice sozluk/listeden guvenli okuma; yol yoksa None."""
    for anahtar in yol:
        try:
            sozluk = sozluk[anahtar]
        except (KeyError, IndexError, TypeError):
            return None
    return sozluk


@kaydet("samsung_klima")
class SamsungKlimaSurucu(Surucu):
    # Panel cizimi (ev/panel_bilgi.py): tablodaki varsayilani alan alan ezer.
    EYLEM_BILGI = {
        # "ac" panelden degerle de gelir ("bu modda ac", eylem()), ama
        # kartta / rutinde duz dugmedir
        "ac": {"tip": "dugme"},
        "sicaklik_ayarla": {"en_az": SICAKLIK_ARALIGI[0],
                            "en_cok": SICAKLIK_ARALIGI[1],
                            "durum_alani": "hedef_sicaklik"},
        "mod": {"tip": "secenek", "oneriler": _oneriler(MODLAR),
                "durum_alani": "mod"},
        "fan_hizi": {"etiket": "Fan hızı", "tip": "secenek", "sira": 145,
                     "oneriler": _oneriler(FAN_HIZLARI),
                     "durum_alani": "fan_hizi"},
        "salinim": {"etiket": "Kanat salınımı", "tip": "secenek",
                    "grup": "diger", "sira": 146,
                    "oneriler": _oneriler(SALINIMLAR),
                    "durum_alani": "salinim"},
        "ozel_mod": {"etiket": "Özel mod", "tip": "secenek",
                     "grup": "diger", "sira": 147,
                     "oneriler": _oneriler(OZEL_MODLAR),
                     "durum_alani": "ozel_mod"},
        "bip": {"etiket": "Bip sesi", "tip": "secenek", "grup": "diger",
                "sira": 148, "oneriler": [("Açık", "ac"), ("Kapalı", "kapat")],
                "durum_alani": "bip"},
        "oto_kurutma": {"etiket": "Kapanınca kurut", "tip": "secenek",
                        "grup": "diger", "sira": 149,
                        "oneriler": [("Açık", "ac"), ("Kapalı", "kapat")],
                        "durum_alani": "oto_kurutma"},
        "hava_temizleme": {"etiket": "Hava temizleme", "tip": "secenek",
                           "grup": "diger", "sira": 150,
                           "oneriler": [("Açık", "ac"), ("Kapalı", "kapat")],
                           "durum_alani": "hava_temizleme"},
    }
    # Yazmadan sonra bu kadar sure durum sunucuda kisa tutulur: cihaz yeni
    # degeri ~3 sn gec bildirir; yazmanin hemen ardindan okunan ESKI durum
    # 15 sn onbellekte kalip panelin "ayarlaniyor" yoklamalarini aldatmasin.
    TAZE_PENCERE_SN = 20.0
    TAZE_ONBELLEK_SN = 1.0

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        if not cihaz.get("adres"):
            raise ValueError("samsung_klima cihazi icin adres gerekli")
        self._token_adi = cihaz.get("token_adi") or token_adi(cihaz["adres"])
        if not gizli.get(self._token_adi):
            raise ValueError(
                "Samsung klima eslestirilmemis (gizli.json'da %s yok): once "
                "`%s` calistir" % (self._token_adi, ESLESTIRME_KOMUTU))
        self._cihaz_no = str(cihaz.get("cihaz_no", "0"))
        self._aralik = SICAKLIK_ARALIGI
        self._son_yazma = None      # time.monotonic(); DURUM_ONBELLEK_SN

    @property
    def DURUM_ONBELLEK_SN(self):
        """Sunucunun durum onbellegi (ev/sunucu.py _durum_oku): yazmadan
        sonraki pencerede kisa; disinda None (sunucunun varsayilani)."""
        if (self._son_yazma is not None and time.monotonic()
                - self._son_yazma < self.TAZE_PENCERE_SN):
            return self.TAZE_ONBELLEK_SN
        return None

    def eylem(self, ad, deger=None):
        """Panelin "bu modda ac" istegi: ("ac", mod). Geri kalan her sey
        ortak yoldan (ev/surucu.py)."""
        if ad == "ac" and deger is not None:
            return self._ac(mod=deger)
        return super().eylem(ad, deger)

    def _istek(self, yontem, alt_yol="", govde=None, cihaza=True):
        """Bu klimaya tek istek -> yanit govdesi. Token her seferinde
        gizli'den okunur (yeniden eslestirme surucuyu yeniden kurmadan
        gecerli olsun)."""
        yol = "/devices"
        if cihaza:
            yol += "/" + self._cihaz_no + alt_yol
        if yontem != "GET":
            self._son_yazma = time.monotonic()
        return api_istek(
            self.cihaz["adres"], self.gizli.get(self._token_adi), yontem,
            yol, govde, sertifika=sertifika_yolu(self.cihaz),
            parmak_izi=self.cihaz.get("parmak_izi"),
            port=int(self.cihaz.get("port", PORT)))

    def ac(self):
        """Klimayi acar. Kayitta `acilis_modu` varsa (orn. "isitma")
        acildiktan sonra o moda gecer; yoksa son ayarlariyla acilir."""
        self._ac()

    def _ac(self, mod=None):
        """Acar; mod verildiyse (panel) ya da kayitta acilis_modu varsa
        acildiktan sonra arka planda o moda gecer."""
        mod = mod or self.cihaz.get("acilis_modu")
        if mod:
            _secenek(MODLAR, mod, "mod")  # yanlis yazilmissa acmadan soyle
        self._istek("PUT", govde={"Operation": {"power": "On"}})
        if mod:
            self._arkada(lambda: self._acilis_modunu_uygula(mod))

    # Klima KAPALIYKEN mod istegini "tamam" deyip yok sayar (gercek cihazda
    # goruldu), acildiktan hemen sonra da durumu birkac saniye eski kalir:
    # mod, acilistan sonra arka planda, tutana kadar birkac kez denenir.
    ACILIS_BEKLEME_SN = 2.0
    ACILIS_DENEME = 4

    def _arkada(self, islev):
        threading.Thread(target=islev, daemon=True).start()

    _uyu = staticmethod(time.sleep)

    def _acilis_modunu_uygula(self, mod):
        hedef = _bizim_ad(MODLAR, _secenek(MODLAR, mod, "mod"))
        sonuc = None
        for _ in range(self.ACILIS_DENEME):
            self._uyu(self.ACILIS_BEKLEME_SN)
            try:
                self.mod(mod)
                self._uyu(self.ACILIS_BEKLEME_SN)
                sonuc = self.durum().get("mod")
                if sonuc == hedef:
                    return True
            except Exception as hata:  # arka plan isi: "ac" basarilidir
                sonuc = "%s: %s" % (type(hata).__name__, hata)
        print("samsung_klima: acilis modu '%s' tutmadi (klima: %s)"
              % (hedef, sonuc))
        return False

    def kapat(self):
        """Klimayi kapatir."""
        self._istek("PUT", govde={"Operation": {"power": "Off"}})

    def sicaklik_ayarla(self, deger):
        """Hedef sicaklik, °C (16-30; aralik disi deger sinira cekilir)."""
        en_az, en_cok = self._aralik
        derece = int(math.floor(_sayi(deger, "sicaklik") + 0.5))
        self._istek("PUT", "/temperatures/0",
                    {"desired": max(en_az, min(en_cok, derece))})

    def mod(self, deger):
        """Calisma modu: sogutma | isitma | nem_alma | fan | otomatik."""
        self._istek("PUT", "/mode",
                    {"modes": [_secenek(MODLAR, deger, "mod")]})

    def fan_hizi(self, deger):
        """Fan hizi: otomatik | dusuk | orta | yuksek | cok_yuksek (ya da 0-4)."""
        if isinstance(deger, (int, float)) or str(deger).strip().isdigit():
            hiz = _sayi(deger, "fan hizi")
            if hiz not in [h for _ad, h, _etiket in FAN_HIZLARI]:
                raise ValueError("fan hizi 0-4 arasi tam sayi olmali: %r"
                                 % (deger,))
            hiz = int(hiz)
        else:
            hiz = _secenek(FAN_HIZLARI, deger, "fan hizi")
        self._istek("PUT", "/wind", {"speedLevel": hiz})

    def salinim(self, deger):
        """Kanat salinimi: kapali | dikey | yatay | hepsi."""
        self._istek("PUT", "/wind",
                    {"direction": _secenek(SALINIMLAR, deger, "salinim")})

    def ozel_mod(self, deger):
        """Ozel mod: kapali | sessiz | uyku | hizli | konfor."""
        self._istek("PUT", "/mode",
                    {"options": [_secenek(OZEL_MODLAR, deger, "ozel mod")]})

    def _anahtar(self, ad, deger):
        onek, acik, kapali = ANAHTARLAR[ad]
        secilen = acik if _anahtar_degeri(deger, ad.replace("_", " ")) else kapali
        self._istek("PUT", "/mode", {"options": [secilen]})

    def bip(self, deger):
        """Bip sesi: ac | kapat (klima komut alinca oter)."""
        self._anahtar("bip", deger)

    def oto_kurutma(self, deger):
        """Kapaninca kurutma: ac | kapat (kapanirken icini kurutur)."""
        self._anahtar("oto_kurutma", deger)

    def hava_temizleme(self, deger):
        """Hava temizleme (iyonlu temizleyici): ac | kapat."""
        self._anahtar("hava_temizleme", deger)

    def durum(self):
        """Klimanin o anki durumu (acik mi, sicakliklar, mod, fan)."""
        veri = self._istek("GET", cihaza=False)
        cihazlar = _al(veri, "Devices")
        if not isinstance(cihazlar, list) or not cihazlar:
            raise SamsungKlimaHatasi("klima anlasilmayan bir durum yaniti "
                                     "verdi (Devices yok)")
        secilen = [c for c in cihazlar if isinstance(c, dict)
                   and str(c.get("id", "0")) == self._cihaz_no]
        if not secilen:
            raise SamsungKlimaHatasi(
                "klimada %s numarali cihaz yok (cihazlar.json'daki cihaz_no "
                "yanlis)" % self._cihaz_no)
        c = secilen[0]
        guc = _al(c, "Operation", "power")
        if guc not in ("On", "Off"):
            # "kapali" varsaymak tehlikeli: arizali klima kapali gorunur
            raise SamsungKlimaHatasi("klima anlasilmayan bir durum yaniti "
                                     "verdi (Operation.power yok)")
        en_az, en_cok = (_al(c, "Temperatures", 0, "minimum"),
                         _al(c, "Temperatures", 0, "maximum"))
        if (isinstance(en_az, (int, float)) and isinstance(en_cok, (int, float))
                and 10 <= en_az < en_cok <= 40):
            self._aralik = (int(math.ceil(en_az)), int(math.floor(en_cok)))
        secenekler = _al(c, "Mode", "options")
        if not isinstance(secenekler, list):
            secenekler = []
        ozel = _secenek_degeri(secenekler, OZEL_MOD_ONEKI)
        basamak = _al(c, "Wind", "maxSpeedLevel")
        return {
            "acik": guc == "On",
            "sicaklik": _al(c, "Temperatures", 0, "current"),
            "hedef_sicaklik": _al(c, "Temperatures", 0, "desired"),
            "mod": _bizim_ad(MODLAR, _al(c, "Mode", "modes", 0)),
            "fan_hizi": _bizim_ad(FAN_HIZLARI, _al(c, "Wind", "speedLevel")),
            "salinim": _bizim_ad(SALINIMLAR, _al(c, "Wind", "direction")),
            "ozel_mod": (_bizim_ad(OZEL_MODLAR, OZEL_MOD_ONEKI + ozel)
                         if ozel is not None else None),
            "dis_sicaklik": _dis_sicaklik(secenekler),
            "filtre_uyarisi": _filtre_uyarisi(secenekler, c.get("Alarms")),
            **{ad: _anahtar_hali(secenekler, onek, acik)
               for ad, (onek, acik, _kapali) in ANAHTARLAR.items()},
            "fan_basamak": (basamak if isinstance(basamak, int)
                            and not isinstance(basamak, bool)
                            and 1 <= basamak <= 10 else None),
            "model": c.get("description"),
        }

    def saglik(self):
        # Klimaya ulasir + sertifikayi + token'i sinar; ulasamazsa
        # OSError/SamsungKlimaHatasi yukari cikar.
        self.durum()
