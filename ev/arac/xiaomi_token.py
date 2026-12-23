"""Xiaomi Home hesabindan cihaz token'larini bir kerelik alma.

Kullanim (depo kokunden, KENDI terminalinde):
    python -m ev.arac.xiaomi_token
    python -m ev.arac.xiaomi_token --baglanti   # sifresiz

Neden: Xiaomi cihazlari yerel agdan yonetmek icin cihaza ozel 32 karakterlik
bir token gerekir; uygulama bunu gostermez. Tek yol hesaba bir kez giris
yapip cihaz listesini (ad, model, yerel adres, token) okumak.

🧑 Arac e-posta ve sifreyi sorar (sifre yazarken gorunmez). Sifre yalniz
Xiaomi'nin giris sunucusuna gider; komut satirindan verilemez, ekrana ya da
dosyaya yazilmaz. Bulunan cihazlar ad / model / adres olarak listelenir
(token ASLA yazilmaz); secilenlerin token'i ev/gizli.json'a
(`miio_token_<kimlik>`) islenir — dosya yalniz sahibince okunur (kip 600),
onceki hali ev/gizli-yedek/ altina yedeklenir. Sonda ev/cihazlar.json'a
yapistirilacak kayit basilir; cihazlar.json'a otomatik yazilmaz.
Surucusu olan modeller (hava temizleyici: ev/suruculer/miio.py MODELLER;
robot supurge: ev/suruculer/dreame.py MODELLER — kayit `supurge` kimligiyle)
Enter'la secilir; baska model yalniz numarasi yazilirsa saklanir.

Ek dogrulamalar (Xiaomi bugun cogu giriste birini ister):
  - guvenlik resmi (captcha): resim gecici dosyaya yazilip acilir, yazi sorulur
  - e-posta / SMS kodu: kod sorulur. Xiaomi gunde 3-5 kod gonderir; arac
    kendiliginden yeniden kod istemez
  - bunlar tutmazsa `--baglanti`: sifre sorulmaz, basilan baglanti
    tarayicida acilip Xiaomi'nin kendi sayfasinda giris yapilir

Giris ve cihaz listesi akisi PiotrMachowski/Xiaomi-cloud-tokens-extractor
(token_extractor.py) kaynagindan alindi; SMS kanali ve form govdesiyle
gonderim al-one/hass-xiaomi-miot (xiaomi_cloud.py) kaynagindan dogrulandi:
  1. GET  account.xiaomi.com/pass/serviceLogin?sid=xiaomiio&_json=true -> _sign
  2. POST /pass/serviceLoginAuth2 (user, hash = MD5(sifre) buyuk harf hex,
     _sign, callback, qs, sid) -> ssecurity + location | captchaUrl |
     notificationUrl
  3. GET  location -> serviceToken cerezi
  4. POST https://<bolge>.api.io.mi.com/app/... — alanlar RC4 ile sifreli,
     SHA1 imzali (bkz. sifreli_alanlar); yanit ayni anahtarla cozulur.
     Evler: /v2/homeroom/gethome + /v2/user/get_device_cnt, cihazlar:
     /v2/home/home_device_list; ev cikmazsa eski /home/device_list.
Hesabin hangi bolge sunucusunda oldugu bilinmedigi icin hepsi sirayla
denenir (BOLGELER; Avrupa once).

Ag erisimi TEK yerden: Oturum. Testler sahte oturum verir, gercek aga
cikilmaz. Oturum yalniz https + xiaomi.com / mi.com adreslerine gider
(adres_denetle): yonlendirme baska yere gosterirse sifre/cerez gitmez.

⚠️ Gercek hesapla DENENMEDI.

Lisans notu: giris akisi ile imzali / RC4 sifreli istek akisi (baslik ve
cerez takimi, ajan metni bicimi, nonce / imza sirasi)
PiotrMachowski/Xiaomi-cloud-tokens-extractor'dan (MIT, "Copyright (c) 2020
Piotr Machowski") uyarlanip yeniden yazildi; o kisim MIT kosullarina
tabidir. al-one/hass-xiaomi-miot'tan (Apache-2.0) yalniz hata kodlari ve
kanal bayraklari alindi. Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md (depo
koku).
"""
import argparse
import base64
import getpass
import hashlib
import http.cookiejar
import json
import os
import random
import re
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
from collections import namedtuple
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from ev import arac, kayit
from ev.arac import hue_esle
from ev.suruculer import dreame, miio

KOMUT = arac.komut("xiaomi_token")
HESAP = "https://account.xiaomi.com"
STS = "https://sts.api.io.mi.com/sts"
SERVIS = "xiaomiio"
# Xiaomi'nin bolge sunuculari (extractor'in listesi); Turkiye hesaplari icin
# en olasi olanlar basta. Hepsi denenir, cihaz bulunan her bolge toplanir.
BOLGELER = ("de", "sg", "ru", "us", "tw", "i2", "in", "cn")
IZINLI_ALANLAR = ("xiaomi.com", "mi.com")
ZAMANASIMI_SN = 20
UZUN_YOKLAMA_SN = 10
BAGLANTI_SURESI_SN = 300
YONLENDIRME_SINIRI = 8
GOVDE_SINIRI = 4 * 1024 * 1024
CAPTCHA_DENEME = 3
KOD_DENEME = 3
YEDEK_KLASORU = "gizli-yedek"
YEDEK_SAYISI = 5
TOKEN_ONEKI = "miio_token_"
OTURUM_ANAHTARI = "xiaomi_oturum"   # gizli.json: giris anahtarlari (yeniden kod istenmesin)
SISTEM_KOK_SERTIFIKALARI = (
    "/etc/ssl/cert.pem",                    # macOS
    "/etc/ssl/certs/ca-certificates.crt",   # Debian / Raspberry Pi OS
)
# Salon krokisinde cizili cihaz kimlikleri: kayda "kroki" alani yalniz
# bunlar icin eklenir (krokide olmayan kimlik uydurulmaz).
KROKI_KIMLIKLERI = ("temizleyici_salon",)
_ON_EK = "&&&START&&&"
_YANLIS_SIFRE_KODLARI = (70016, 70002, 20003)   # al-one: sifre reddedildi
_CAPTCHA_YANLIS = 87001
_KANALLAR = {8: "Email", 4: "Phone"}             # identity/list "flag"

# pass_token: uzun omurlu giris belirteci (kamera koprusu go2rtc bunu ister);
# her giris yolunda gelmeyebilir, o zaman bos kalir.
Giris = namedtuple("Giris", "kullanici_no ssecurity servis_token ajan "
                            "pass_token", defaults=("",))


class BulutHatasi(RuntimeError):
    """Xiaomi bulutu beklenmeyen bir yanit verdi. Metinde sir bulunmaz."""


class YanlisSifre(BulutHatasi):
    """Xiaomi e-posta/sifreyi kabul etmedi."""


class DogrulamaOlmadi(BulutHatasi):
    """Ek dogrulama (captcha / kod / baglanti) tamamlanamadi."""


# --- ag: tek kapi ---

def adres_denetle(url):
    """Yalniz https ve Xiaomi alan adlari; degilse BulutHatasi."""
    parca = urlsplit(str(url))
    ana = (parca.hostname or "").lower()
    izinli = any(ana == alan or ana.endswith("." + alan)
                 for alan in IZINLI_ALANLAR)
    if parca.scheme != "https" or not izinli:
        raise BulutHatasi(
            "Xiaomi beklenmeyen bir adrese yönlendirdi (%s); güvenlik için "
            "durdum" % (ana or "adres yok"))


class Yanit:
    def __init__(self, durum, basliklar, govde):
        self.durum = durum
        self.basliklar = {str(k).lower(): v for k, v in basliklar.items()}
        self.govde = govde

    @property
    def metin(self):
        return self.govde.decode("utf-8", "replace")

    def json(self):
        """Xiaomi JSON'un basina &&&START&&& koyar; atilip cozulur."""
        return json.loads(self.metin.replace(_ON_EK, ""))


class _YonlendirmeYok(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None   # 3xx yanit oldugu gibi donsun; izlemek akisin isi


class _CerezKaynagi:
    """CookieJar.extract_cookies'in bekledigi asgari yanit."""

    def __init__(self, basliklar):
        self._basliklar = basliklar

    def info(self):
        return self._basliklar


def tls_baglami(yollar=None, var_mi=os.path.exists, certifi_yolu=None):
    """Sertifika dogrulamasi ACIK bir TLS baglami.

    python.org'un macOS kurulumunda Python'un kendi kok sertifika dosyasi
    bos gelir ("Install Certificates" calistirilmadiysa) ve her https
    baglantisi SSLCertVerificationError verir. O durumda sistemin kok
    sertifika dosyasi, o da yoksa certifi kullanilir; dogrulama hic
    kapatilmaz.
    """
    yollar = yollar or ssl.get_default_verify_paths()
    if yollar.cafile or yollar.capath:      # Python'un varsayilani calisiyor
        return ssl.create_default_context()
    adaylar = [a for a in SISTEM_KOK_SERTIFIKALARI if var_mi(a)]
    if not adaylar:
        if certifi_yolu is None:
            try:
                import certifi
                certifi_yolu = certifi.where()
            except ImportError:
                certifi_yolu = ""
        if certifi_yolu and var_mi(certifi_yolu):
            adaylar = [certifi_yolu]
    if not adaylar:
        return ssl.create_default_context()  # hata, baglanirken gorunur
    return ssl.create_default_context(cafile=adaylar[0])


class Oturum:
    """Tek HTTP alisverisi (yonlendirme izlemez) + cerez kavanozu.

    Gercek aga cikan TEK sinif; testler ayni arayuzlu sahtesini verir.
    Sertifika dogrulamasi her zaman acik (bkz. tls_baglami).
    """

    def __init__(self, zamanasimi=ZAMANASIMI_SN):
        self._zamanasimi = zamanasimi
        self._kavanoz = http.cookiejar.CookieJar()
        self._acici = urllib.request.build_opener(
            _YonlendirmeYok(),
            urllib.request.HTTPSHandler(context=tls_baglami()))

    def istek(self, yontem, url, sorgu=None, form=None, basliklar=None,
              cerezler=None, zamanasimi=None):
        adres_denetle(url)
        if sorgu:
            url += ("&" if "?" in url else "?") + urlencode(sorgu)
        veri = urlencode(form).encode("ascii") if form is not None else None
        istek = urllib.request.Request(url, data=veri, method=yontem,
                                       headers=dict(basliklar or {}))
        self._kavanoz.add_cookie_header(istek)
        if cerezler:
            mevcut = istek.get_header("Cookie")
            parcalar = [mevcut] if mevcut else []
            parcalar += ["%s=%s" % (ad, deger)
                         for ad, deger in cerezler.items()]
            istek.add_unredirected_header("Cookie", "; ".join(parcalar))
        kod, yanit_basliklari, govde = self._ac(
            istek, zamanasimi or self._zamanasimi)
        self._kavanoz.extract_cookies(_CerezKaynagi(yanit_basliklari), istek)
        return Yanit(kod, yanit_basliklari, govde)

    def _ac(self, istek, zamanasimi):
        """-> (durum kodu, basliklar, govde). Hata metinlerine adres/govde
        girmez (sorguda ve formda sir olabilir)."""
        try:
            try:
                yanit = self._acici.open(istek, timeout=zamanasimi)
            except urllib.error.HTTPError as hata:   # 3xx/4xx/5xx de yanittir
                yanit = hata
            if getattr(yanit, "fp", True) is None:   # govdesiz HTTPError
                return yanit.code, yanit.headers, b""
            with yanit:
                return (yanit.status, yanit.headers,
                        yanit.read(GOVDE_SINIRI))
        except urllib.error.URLError as hata:
            if isinstance(hata.reason, TimeoutError):
                raise TimeoutError("zaman aşımı") from None
            raise OSError("bağlantı kurulamadı (%s)"
                          % type(hata.reason).__name__) from None

    def cerez(self, ad, alan=None):
        """Kavanozdaki cerezin degeri; `alan` verilirse o alan adina ait
        olan yeglenir (ayni adli cerezi birden fazla sunucu koyabilir)."""
        adaylar = [c for c in self._kavanoz if c.name == ad]
        if alan:
            adaylar.sort(key=lambda c: not c.domain.lstrip(".").endswith(alan))
        return adaylar[0].value if adaylar else None

    def cerez_koy(self, ad, deger, alan):
        self._kavanoz.set_cookie(http.cookiejar.Cookie(
            0, ad, deger, None, False, "." + alan, True, True, "/", True,
            False, None, True, None, None, {}))


def _git(oturum, yontem, url, **secenekler):
    """Akistaki HER istek buradan gecer: adres denetimi oturum sahte de
    olsa yapilir."""
    adres_denetle(url)
    return oturum.istek(yontem, url, **secenekler)


def _izle(oturum, url, basliklar):
    """GET + yonlendirmeleri (yalniz Xiaomi adreslerine) izler."""
    for _ in range(YONLENDIRME_SINIRI):
        yanit = _git(oturum, "GET", url, basliklar=basliklar)
        hedef = yanit.basliklar.get("location")
        if yanit.durum not in (301, 302, 303, 307, 308) or not hedef:
            return yanit
        url = urljoin(url, hedef)
    raise BulutHatasi("Xiaomi girişi sonsuz yönlendirmeye girdi")


def _sozluk(yanit, adim):
    """200 + JSON nesnesi bekler; degilse BulutHatasi (govde yazilmaz)."""
    if yanit.durum != 200:
        raise BulutHatasi("Xiaomi %s adımında HTTP %d döndü"
                          % (adim, yanit.durum))
    try:
        veri = yanit.json()
    except ValueError:
        veri = None
    if not isinstance(veri, dict):
        raise BulutHatasi("Xiaomi %s adımında anlaşılmayan bir yanıt verdi"
                          % adim)
    return veri


def _ajan():
    """Extractor'in urettigi bicimde rastgele uygulama kimligi."""
    harf = "".join(random.choice("abcdefghijklmnopqrstuvwxyz")
                   for _ in range(18))
    kimlik = "".join(random.choice("ABCDE") for _ in range(13))
    return "%s-%s APP/com.xiaomi.mihome APPV/10.5.201" % (harf, kimlik)


def _basliklar(ajan):
    return {"User-Agent": ajan,
            "Content-Type": "application/x-www-form-urlencoded"}


# --- giris: sifreyle ---

def sifre_ozeti(parola):
    """Xiaomi'nin bekledigi bicim: MD5(sifre), buyuk harf hex."""
    return hashlib.md5(parola.encode("utf-8")).hexdigest().upper()


def _oturumu_hazirla(oturum):
    cihaz_no = "".join(random.choice("abcdefghijklmnopqrstuvwxyz")
                       for _ in range(6))
    for alan in IZINLI_ALANLAR:
        oturum.cerez_koy("sdkVersion", "accountsdk-18.8.15", alan)
        oturum.cerez_koy("deviceId", cihaz_no, alan)


def _adim1(oturum, ajan, kullanici=None):
    cerezler = {"userId": kullanici} if kullanici else None
    return _sozluk(_git(
        oturum, "GET", HESAP + "/pass/serviceLogin",
        sorgu={"sid": SERVIS, "_json": "true"}, basliklar=_basliklar(ajan),
        cerezler=cerezler), "giriş (1)")


def _servis_tokeni(oturum, ajan, konum):
    """location adresine gidip serviceToken cerezini alir."""
    yanit = _izle(oturum, konum, _basliklar(ajan))
    # extractor: STS sunucusunun (sts.api.io.mi.com) koydugu cerez
    token = oturum.cerez("serviceToken", urlsplit(STS).hostname)
    if yanit.durum != 200 or not token:
        raise BulutHatasi("Xiaomi giriş anahtarını vermedi (son adım, HTTP "
                          "%d)" % yanit.durum)
    return token


def _pass_token(oturum, veri):
    """Uzun omurlu giris belirteci: yanitta ya da cerezlerde; yoksa ""."""
    deger = (veri or {}).get("passToken") or oturum.cerez("passToken")
    return str(deger or "")


def sifreyle_gir(oturum, kullanici, parola, sor, yaz, goster):
    """E-posta + sifreyle giris -> Giris. Captcha ve kod adimlarini `sor`
    ile kullaniciya sorar."""
    ajan = _ajan()
    _oturumu_hazirla(oturum)
    ilk = _adim1(oturum, ajan, kullanici)
    if not ilk.get("_sign"):
        raise BulutHatasi("Xiaomi giriş sayfası beklenen bilgiyi vermedi "
                          "(kod %s)" % ilk.get("code"))
    form = {"sid": SERVIS, "hash": sifre_ozeti(parola), "callback": STS,
            "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue", "user": kullanici,
            "_sign": ilk["_sign"], "_json": "true"}
    captcha_sayisi = 0
    while True:
        veri = _sozluk(_git(
            oturum, "POST", HESAP + "/pass/serviceLoginAuth2",
            sorgu={"_json": "true"}, form=form,
            basliklar=_basliklar(ajan)), "giriş (2)")
        ssecurity = veri.get("ssecurity")
        if ssecurity and len(str(ssecurity)) > 4 and veri.get("location"):
            return Giris(str(veri.get("userId") or ""), ssecurity,
                         _servis_tokeni(oturum, ajan, veri["location"]),
                         ajan, _pass_token(oturum, veri))
        if veri.get("notificationUrl"):
            return _kodla_dogrula(oturum, ajan, veri["notificationUrl"],
                                  sor, yaz, goster)
        if veri.get("captchaUrl"):
            if captcha_sayisi >= CAPTCHA_DENEME:
                raise DogrulamaOlmadi("güvenlik resmi %d denemede tutmadı"
                                      % CAPTCHA_DENEME)
            if captcha_sayisi:
                yaz("Yazdığın tutmadı; Xiaomi yeni bir resim gösterdi.")
            captcha_sayisi += 1
            form["captCode"] = _captcha_sor(
                oturum, ajan, veri["captchaUrl"], sor, yaz, goster)
            continue
        kod = veri.get("code")
        if kod in _YANLIS_SIFRE_KODLARI:
            raise YanlisSifre("Xiaomi e-posta ya da şifreyi kabul etmedi "
                              "(kod %s)" % kod)
        raise BulutHatasi("Xiaomi girişi reddetti (kod %s)" % kod)


def _captcha_sor(oturum, ajan, captcha_url, sor, yaz, goster):
    """Resmi indirir, yalniz sahibin okuyabildigi gecici dosyaya yazar,
    acmayi dener, yaziyi sorar; dosya sonunda silinir."""
    yanit = _git(oturum, "GET", urljoin(HESAP, captcha_url),
                 basliklar={"User-Agent": ajan})
    if yanit.durum != 200 or not yanit.govde:
        raise DogrulamaOlmadi("güvenlik resmi indirilemedi (HTTP %d)"
                              % yanit.durum)
    fd, yol = tempfile.mkstemp(prefix="xiaomi-guvenlik-", suffix=".jpg")
    try:
        with os.fdopen(fd, "wb") as f:   # mkstemp: kip 600
            f.write(yanit.govde)
        yaz("")
        yaz("Xiaomi bir güvenlik resmi gösterdi: içindeki harf ve rakamları "
            "yazman gerekiyor.")
        yaz("Resmi şuraya kaydettim ve açmayı denedim: %s" % yol)
        yaz("(Kendiliğinden açılmadıysa bu dosyayı Finder'dan aç.)")
        goster(yol)
        cevap = sor("Resimdeki yazı (büyük/küçük harf önemli): ").strip()
    finally:
        try:
            os.unlink(yol)
        except OSError:
            pass
    if not cevap:
        raise DogrulamaOlmadi("güvenlik resmi boş bırakıldı")
    return cevap


def _kodla_dogrula(oturum, ajan, bildirim_url, sor, yaz, goster):
    """E-posta / SMS koduyla iki adimli dogrulama -> Giris.

    Extractor'in do_2fa_email_flow'u; kanal secimi (flag 8 = e-posta,
    4 = telefon) ve SMS uclari al-one kaynagindan.
    """
    basliklar = _basliklar(ajan)
    bildirim_url = urljoin(HESAP, bildirim_url)
    baglam = (parse_qs(urlsplit(bildirim_url).query).get("context")
              or [None])[0]
    if not baglam:
        raise DogrulamaOlmadi("Xiaomi ek doğrulama istedi ama türünü "
                              "tanıyamadım")
    try:
        _izle(oturum, bildirim_url, basliklar)
    except BulutHatasi:
        pass   # sayfanin kendisi gerekmiyor (al-one hic acmiyor)
    ortak = {"sid": SERVIS, "context": baglam, "_locale": "en_US"}
    liste = _git(oturum, "GET", HESAP + "/identity/list", sorgu=ortak,
                 basliklar=basliklar)
    try:
        secenek = liste.json()
    except ValueError:
        secenek = {}
    if not isinstance(secenek, dict):
        secenek = {}
    tercih = secenek.get("flag")
    olasi = [f for f in (secenek.get("options") or [tercih])
             if f in _KANALLAR]
    bayrak = tercih if tercih in olasi else (olasi[0] if olasi else 8)
    kanal = _KANALLAR[bayrak]

    if bayrak == 4:   # al-one: SMS'te kanal once oturumda secilir
        _git(oturum, "GET", HESAP + "/identity/auth/verifyPhone",
             sorgu={"_flag": "4", "_json": "true"}, basliklar=basliklar)
    resim_yazisi = ""
    for tur in range(2):
        gonder_formu = {"retry": "0", "icode": resim_yazisi,
                        "_json": "true", "ick": oturum.cerez("ick") or ""}
        if bayrak == 4:
            gonder_formu["_flag"] = "4"
        gonderim = _git(
            oturum, "POST", HESAP + "/identity/auth/send%sTicket" % kanal,
            sorgu=dict(ortak, _dc=str(int(time.time() * 1000)), mask="0"),
            form=gonder_formu, basliklar=basliklar)
        try:
            gonderim_verisi = gonderim.json()
            gonderim_kodu = gonderim_verisi.get("code")
        except (ValueError, AttributeError):
            # extractor: JSON olmayan yanit sorun sayilmaz
            gonderim_verisi, gonderim_kodu = {}, None
        if (gonderim_kodu != _CAPTCHA_YANLIS
                or not gonderim_verisi.get("captchaUrl")):
            break
        # al-one: kod gondermeden once guvenlik resmi istenebilir; yazi
        # `icode` alaniyla bir kez yeniden gonderilir.
        if tur:
            raise DogrulamaOlmadi("kod gönderimi için istenen güvenlik "
                                  "resmi tutmadı")
        resim_yazisi = _captcha_sor(
            oturum, ajan, gonderim_verisi["captchaUrl"], sor, yaz, goster)
    if gonderim_kodu not in (None, 0):
        raise DogrulamaOlmadi(
            "Xiaomi doğrulama kodu göndermeyi reddetti (kod %s). Günde 3-5 "
            "kod sınırı var; sınır dolduysa yarın dene ya da şifresiz yolu "
            "kullan" % gonderim_kodu)

    yaz("")
    if bayrak == 4:
        yaz("Xiaomi ek doğrulama istiyor: hesabına kayıtlı telefona SMS ile "
            "bir kod gönderdi.")
    else:
        yaz("Xiaomi ek doğrulama istiyor: hesabının e-posta adresine bir "
            "kod gönderdi.")
        yaz("Gelen kutuna bak (spam / gereksiz klasörü dahil); birkaç "
            "dakika sürebilir.")
    yaz("Not: Xiaomi günde yalnız 3-5 kod gönderir; bu komutu üst üste "
        "yeniden çalıştırma, gelen kodu bekle.")
    konum = None
    for deneme in range(KOD_DENEME):
        kod = sor("Gelen kod: ").strip()
        if not kod:
            raise DogrulamaOlmadi("doğrulama kodu girilmedi")
        yanit = _git(
            oturum, "POST", HESAP + "/identity/auth/verify%s" % kanal,
            sorgu=dict(ortak, _flag=str(bayrak), _json="true", mask="0"),
            form={"_flag": str(bayrak), "ticket": kod, "trust": "false",
                  "_json": "true", "ick": oturum.cerez("ick") or ""},
            basliklar=basliklar)
        if yanit.durum != 200:
            raise DogrulamaOlmadi("Xiaomi kodu doğrularken HTTP %d döndü"
                                  % yanit.durum)
        try:
            veri = yanit.json()
        except ValueError:
            veri = None
        if isinstance(veri, dict):
            if veri.get("code") in (None, 0):
                konum = veri.get("location")
                break
            if deneme + 1 < KOD_DENEME:
                yaz("Kod tutmadı. Yeniden yaz (yeni kod isteme; aynı "
                    "e-posta/SMS'teki kod).")
                continue
            raise DogrulamaOlmadi("doğrulama kodu %d denemede tutmadı"
                                  % KOD_DENEME)
        # JSON degil: extractor'in yedek yollari
        konum = yanit.basliklar.get("location")
        if not konum:
            bulunan = re.search(
                r'https://account\.xiaomi\.com/identity/result/check\?'
                r'[^"\']+', yanit.metin)
            konum = bulunan.group(0) if bulunan else None
        break
    if not konum:
        kontrol = _git(oturum, "GET", HESAP + "/identity/result/check",
                       sorgu=ortak, basliklar=basliklar)
        konum = kontrol.basliklar.get("location")
    if not konum:
        raise DogrulamaOlmadi("Xiaomi kodu kabul etti ama girişi "
                              "tamamlamadı")
    return _dogrulama_sonu(oturum, ajan, urljoin(HESAP, konum))


def _dogrulama_sonu(oturum, ajan, konum):
    """Kod kabul edildikten sonraki zincir: result/check -> Auth2/end
    (`extension-pragma` basliginda ssecurity) -> STS (serviceToken)."""
    basliklar = _basliklar(ajan)
    son = konum
    if "identity/result/check" in konum:
        yanit = _git(oturum, "GET", konum, basliklar=basliklar)
        son = yanit.basliklar.get("location")
    ssecurity, sts = None, None
    if son:
        son = urljoin(HESAP, son)
        yanit = _git(oturum, "GET", son, basliklar=basliklar)
        if yanit.durum == 200 and "Xiaomi Account - Tips" in yanit.metin:
            yanit = _git(oturum, "GET", son, basliklar=basliklar)
        try:
            ssecurity = json.loads(
                yanit.basliklar.get("extension-pragma") or "{}"
            ).get("ssecurity")
        except (ValueError, AttributeError):
            ssecurity = None
        sts = yanit.basliklar.get("location")
        if not sts:
            bulunan = re.search(re.escape(STS) + r'[^"\'\s<]*', yanit.metin)
            sts = bulunan.group(0) if bulunan else None
    kullanici_no, ilk = None, {}
    if not ssecurity or not sts:
        # al-one'in yolu: dogrulamadan sonra serviceLogin artik ssecurity
        # ve location verir (sifre yeniden gonderilmez).
        ilk = _adim1(oturum, ajan)
        ssecurity = ilk.get("ssecurity") or ssecurity
        sts = ilk.get("location") or sts
        kullanici_no = ilk.get("userId")
    if not ssecurity or len(str(ssecurity)) <= 4 or not sts:
        raise DogrulamaOlmadi("Xiaomi kodu kabul etti ama giriş anahtarını "
                              "vermedi")
    token = _servis_tokeni(oturum, ajan, urljoin(HESAP, sts))
    kullanici_no = kullanici_no or oturum.cerez("userId")
    return Giris(str(kullanici_no or ""), ssecurity, token, ajan,
                 _pass_token(oturum, ilk))


# --- giris: baglantiyla (sifresiz; extractor'in QR yolu) ---

def baglantiyla_gir(oturum, yaz, goster, saat=time.monotonic,
                    bekle=time.sleep):
    """Sifre sorulmaz: Xiaomi'nin verdigi giris baglantisi tarayicida
    acilir, kullanici orada giris yapar/onaylar; arac sonucu bekler."""
    ajan = _ajan()
    veri = _sozluk(_git(
        oturum, "GET", HESAP + "/longPolling/loginUrl",
        sorgu={"_qrsize": "480", "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
               "callback": STS, "_hasLogo": "false", "sid": SERVIS,
               "serviceParam": "", "_locale": "en_GB",
               "_dc": str(int(time.time() * 1000))},
        basliklar={"User-Agent": ajan}), "bağlantı")
    baglanti, yoklama = veri.get("loginUrl"), veri.get("lp")
    if not baglanti or not yoklama:
        raise BulutHatasi("Xiaomi giriş bağlantısı vermedi")
    adres_denetle(baglanti)
    try:
        sure = min(float(veri.get("timeout") or BAGLANTI_SURESI_SN),
                   BAGLANTI_SURESI_SN)
    except (TypeError, ValueError):
        sure = BAGLANTI_SURESI_SN
    kare = veri.get("qr")
    try:
        adres_denetle(kare)
    except BulutHatasi:
        kare = None   # kare kod yoksa/yabanci adresteyse yalniz baglanti
    yaz("")
    if kare:
        yaz("Şifresiz giriş. Tarayıcıda bir kare kod (QR) açıyorum.")
        yaz("Telefonda Xiaomi Home uygulamasını aç: Profil sekmesi → sağ "
            "üstteki tarama simgesi → ekrandaki kare kodu okut → onayla.")
        yaz("Kare kod açılmadıysa şu adresi tarayıcıya yapıştır:")
        yaz("  %s" % kare)
        yaz("Telefonla olmazsa: aşağıdaki bağlantıyı tarayıcıda açıp "
            "Xiaomi sayfasında hesabınla giriş yap:")
        yaz("  %s" % baglanti)
    else:
        yaz("Şifresiz giriş. Aşağıdaki bağlantıyı tarayıcıda aç (ben de "
            "açmayı deniyorum):")
        yaz("  %s" % baglanti)
        yaz("Açılan Xiaomi sayfasında hesabınla giriş yap ve onayla.")
    yaz("Bu pencereyi kapatma; %d dakika boyunca onayını bekliyorum..."
        % round(sure / 60))
    goster(kare or baglanti)
    bitis = saat() + sure
    while True:
        try:
            yanit = _git(oturum, "GET", yoklama,
                         basliklar={"User-Agent": ajan},
                         zamanasimi=UZUN_YOKLAMA_SN)
        except TimeoutError:
            yanit = None
        if yanit is not None and yanit.durum == 200:
            break
        if saat() >= bitis:
            raise DogrulamaOlmadi("süre doldu: bağlantıdan giriş yapıldığını "
                                  "görmedim")
        if yanit is not None:
            bekle(2)   # hata yaniti: sunucuyu dovme
    sonuc = _sozluk(yanit, "bağlantı onayı")
    if not sonuc.get("ssecurity") or not sonuc.get("location"):
        raise BulutHatasi("Xiaomi bağlantı onayından sonra giriş anahtarını "
                          "vermedi")
    return Giris(str(sonuc.get("userId") or ""), sonuc["ssecurity"],
                 _servis_tokeni(oturum, ajan, sonuc["location"]), ajan,
                 _pass_token(oturum, sonuc))


# --- imzali, RC4 sifreli bulut istegi ---

def rc4(anahtar, veri, atla=1024):
    """RC4; akisin ilk `atla` bayti atilir (Xiaomi: 1024). Standart
    kutuphanede yok, on satir — RFC 6229 vektorleriyle sinandi."""
    kutu = list(range(256))
    j = 0
    for i in range(256):
        j = (j + kutu[i] + anahtar[i % len(anahtar)]) & 0xFF
        kutu[i], kutu[j] = kutu[j], kutu[i]
    i = j = 0
    cikti = bytearray()
    for sira in range(atla + len(veri)):
        i = (i + 1) & 0xFF
        j = (j + kutu[i]) & 0xFF
        kutu[i], kutu[j] = kutu[j], kutu[i]
        if sira >= atla:
            cikti.append(
                veri[sira - atla] ^ kutu[(kutu[i] + kutu[j]) & 0xFF])
    return bytes(cikti)


def nonce_uret(rastgele=os.urandom, simdi=time.time):
    """8 rastgele bayt + dakika cinsinden zaman (4 bayt), base64."""
    dakika = int(simdi() * 1000 / 60000)
    return base64.b64encode(
        rastgele(8) + dakika.to_bytes(4, "big")).decode("ascii")


def imzali_nonce(ssecurity, nonce):
    ozet = hashlib.sha256(base64.b64decode(ssecurity)
                          + base64.b64decode(nonce)).digest()
    return base64.b64encode(ozet).decode("ascii")


def _imza(yol, alanlar, imzali):
    parcalar = ["POST", yol] + ["%s=%s" % (ad, deger)
                                for ad, deger in alanlar.items()] + [imzali]
    ozet = hashlib.sha1("&".join(parcalar).encode("utf-8")).digest()
    return base64.b64encode(ozet).decode("ascii")


def sifreli_alanlar(yol, veri_json, ssecurity, nonce):
    """Extractor'in generate_enc_params'i: once duz alanlarin imzasi
    (rc4_hash__), sonra her alan RC4 ile sifrelenir, sonra sifreli
    alanlarin imzasi (signature)."""
    imzali = imzali_nonce(ssecurity, nonce)
    anahtar = base64.b64decode(imzali)
    alanlar = {"data": veri_json}
    alanlar["rc4_hash__"] = _imza(yol, alanlar, imzali)
    for ad in list(alanlar):
        alanlar[ad] = base64.b64encode(
            rc4(anahtar, alanlar[ad].encode("utf-8"))).decode("ascii")
    alanlar["signature"] = _imza(yol, alanlar, imzali)
    alanlar["ssecurity"] = ssecurity
    alanlar["_nonce"] = nonce
    return alanlar


def api_adresi(bolge, yol):
    return "https://%sapi.io.mi.com/app%s" % (
        "" if bolge == "cn" else bolge + ".", yol)


def api_cagir(oturum, giris, bolge, yol, veri, rastgele=os.urandom,
              simdi=time.time):
    """Bolge sunucusuna imzali istek -> cozulmus yanitin "result" alani."""
    nonce = nonce_uret(rastgele, simdi)
    alanlar = sifreli_alanlar(yol, json.dumps(veri), giris.ssecurity, nonce)
    yanit = _git(
        oturum, "POST", api_adresi(bolge, yol), form=alanlar,
        basliklar={"Accept-Encoding": "identity", "User-Agent": giris.ajan,
                   "Content-Type": "application/x-www-form-urlencoded",
                   "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2",
                   "MIOT-ENCRYPT-ALGORITHM": "ENCRYPT-RC4"},
        cerezler={"userId": giris.kullanici_no,
                  "yetAnotherServiceToken": giris.servis_token,
                  "serviceToken": giris.servis_token, "locale": "en_GB",
                  "timezone": "GMT+02:00", "is_daylight": "1",
                  "dst_offset": "3600000", "channel": "MI_APP_STORE"})
    if yanit.durum != 200:
        raise BulutHatasi("HTTP %d" % yanit.durum)
    try:
        if yanit.govde.lstrip()[:1] == b"{":
            # sunucu hatayi sifrelemeden doner: {"code": 3, "message": ...}
            cozulmus = json.loads(yanit.metin)
        else:
            anahtar = base64.b64decode(imzali_nonce(giris.ssecurity, nonce))
            cozulmus = json.loads(rc4(
                anahtar, base64.b64decode(yanit.govde)).decode("utf-8"))
    except ValueError:
        raise BulutHatasi("anlaşılmayan yanıt") from None
    if not isinstance(cozulmus, dict) or cozulmus.get("code") not in (None, 0):
        kod = cozulmus.get("code") if isinstance(cozulmus, dict) else None
        raise BulutHatasi("sunucu isteği reddetti (kod %s)" % kod)
    sonuc = cozulmus.get("result")
    return sonuc if isinstance(sonuc, dict) else {}


# --- cihaz listesi ---

def token_gecerli(token):
    return (isinstance(token, str) and len(token) == 32
            and all(h in "0123456789abcdefABCDEF" for h in token)
            and token.strip("0") != "")


def _sayi(deger):
    try:
        return int(deger)
    except (TypeError, ValueError):
        return None


def _bolge_cihazlari(cagir, giris):
    """Bir bolgedeki ham cihaz kayitlari + {did: oda adi}."""
    evler, odalar = [], {}
    for ev in cagir("/v2/homeroom/gethome", {
            "fg": True, "fetch_share": True, "fetch_share_dev": True,
            "limit": 300, "app_ver": 7}).get("homelist") or []:
        if not isinstance(ev, dict) or _sayi(ev.get("id")) is None:
            continue
        evler.append((_sayi(ev["id"]), _sayi(giris.kullanici_no)))
        for oda in ev.get("roomlist") or []:
            if isinstance(oda, dict):
                for did in oda.get("dids") or []:
                    odalar[str(did)] = oda.get("name")
    paylasilan = (cagir("/v2/user/get_device_cnt", {
        "fetch_own": True, "fetch_share": True}).get("share") or {})
    for ev in paylasilan.get("share_family") or []:
        if isinstance(ev, dict) and _sayi(ev.get("home_id")) is not None:
            evler.append((_sayi(ev["home_id"]), _sayi(ev.get("home_owner"))))
    hamlar = []
    for ev_no, sahip in evler:
        hamlar += cagir("/v2/home/home_device_list", {
            "home_owner": sahip, "home_id": ev_no, "limit": 200,
            "get_split_device": True,
            "support_smart_home": True}).get("device_info") or []
    if not hamlar:
        # Eski uc (micloud / al-one): evlere baglanmamis hesaplarda liste
        # yalniz buradan geliyor.
        hamlar = cagir("/home/device_list", {
            "getVirtualModel": True, "getHuamiDevices": 1,
            "get_split_device": False,
            "support_smart_home": True}).get("list") or []
    return hamlar, odalar


def cihazlari_topla(oturum, giris, bolgeler, yaz, rastgele=os.urandom,
                    simdi=time.time):
    """Tum bolgelerdeki cihazlar -> (liste, yanit veren bolge sayisi).

    Her cihaz: {"ad", "model", "adres", "token", "did", "oda", "bolge"}.
    Bir bolgenin hata vermesi digerlerini durdurmaz.
    """
    cihazlar, gorulen, yanit_veren = [], set(), 0
    for bolge in bolgeler:
        def cagir(yol, veri, bolge=bolge):
            return api_cagir(oturum, giris, bolge, yol, veri, rastgele,
                             simdi)
        try:
            hamlar, odalar = _bolge_cihazlari(cagir, giris)
        except (BulutHatasi, OSError) as hata:
            yaz("  %s sunucusu: cevap alınamadı, atlandı (%s)"
                % (bolge, _maskele(hata, giris)))
            continue
        yanit_veren += 1
        sayi = 0
        for ham in hamlar:
            if not isinstance(ham, dict):
                continue
            did = str(ham.get("did") or "")
            # Ayni hesap birden cok bolge sunucusunda ayni cihazlari
            # dondurebiliyor (gercek hesapta sg/tw/in ayni 10 cihazi verdi):
            # cihaz kimligi (did) bir kez sayilir.
            if did and did in gorulen:
                continue
            gorulen.add(did)
            sayi += 1
            cihazlar.append({
                "ad": str(ham.get("name") or "adsız cihaz"),
                "model": str(ham.get("model") or ""),
                "adres": str(ham.get("localip") or ""),
                "token": ham.get("token"), "did": did,
                "oda": odalar.get(did), "bolge": bolge,
                "mac": str(ham.get("mac") or ""),
                "cevrimici": ham.get("isOnline"),
                "alanlar": sorted(str(a) for a in ham)})
        yaz("  %s sunucusu: %s" % (bolge, "%d cihaz" % sayi if sayi
                                   else "cihaz yok"))
    return cihazlar, yanit_veren


# --- gizli.json ---

def _yedekle(hedef, simdi=time.time):
    """gizli.json'un o anki halini yedek klasorune kopyalar -> yedek yolu.

    Klasor kendi .gitignore'unu (`*`) tasir: depo .gitignore'u bu adi
    bilmese de yedekler git'e giremez. Yedek yalniz sahibince okunur.
    """
    klasor = hedef.parent / YEDEK_KLASORU
    klasor.mkdir(mode=0o700, exist_ok=True)
    os.chmod(str(klasor), 0o700)
    yoksay = klasor / ".gitignore"
    if not yoksay.exists():
        yoksay.write_text("*\n", encoding="utf-8")
    damga = time.strftime("%Y%m%d-%H%M%S", time.gmtime(simdi()))
    yedek, sira = klasor / ("gizli-%s.json" % damga), 1
    while yedek.exists() or yedek.is_symlink():
        sira += 1
        yedek = klasor / ("gizli-%s-%d.json" % (damga, sira))
    fd = os.open(str(yedek), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(hedef.read_bytes())
    for eski in sorted(klasor.glob("gizli-*.json"))[:-YEDEK_SAYISI]:
        eski.unlink()
    return yedek


def gizli_guncelle(degerler, gizli_dosya=None, simdi=time.time):
    """{ad: token} degerlerini gizli.json'a isler -> yedek yolu | None.

    Once mevcut dosya yedeklenir; yazim hue_esle.gizli_yaz ile atomik ve
    kip 600 (sembolik bagda hedef guncellenir).
    """
    hedef = Path(gizli_dosya or kayit.GIZLI_DOSYA).resolve()
    # Dosyada yalniz bu aracin az once yazdigi giris kaydi varsa yedeklenecek
    # bir sey yok.
    doluydu = hedef.exists() and (
        set(hue_esle.gizli_oku(hedef)) - {OTURUM_ANAHTARI})
    yedek = _yedekle(hedef, simdi) if doluydu else None
    for ad, deger in degerler.items():
        hue_esle.gizli_yaz(deger, hedef, ad)
    return yedek


def oturum_kaydet(giris, gizli_dosya=None, simdi=time.time):
    """Giris anahtarlarini gizli.json'a yazar (kip 600): sonraki
    calistirmalarda sifre ve dogrulama kodu gerekmez. Xiaomi gunde yalniz
    birkac kod veriyor; her denemede yeniden giris o hakki yakar."""
    hue_esle.gizli_yaz(
        {"kullanici_no": giris.kullanici_no, "ssecurity": giris.ssecurity,
         "servis_token": giris.servis_token, "ajan": giris.ajan,
         "pass_token": giris.pass_token,
         "an": int(simdi())}, gizli_dosya, OTURUM_ANAHTARI)


def oturum_oku(gizli_dosya=None):
    """Kayitli giris -> Giris | None (yoksa ya da eksikse)."""
    try:
        kayitli = hue_esle.gizli_oku(
            Path(gizli_dosya or kayit.GIZLI_DOSYA)).get(OTURUM_ANAHTARI)
    except (OSError, ValueError):
        return None
    if not isinstance(kayitli, dict):
        return None
    alanlar = [kayitli.get(a) for a in
               ("kullanici_no", "ssecurity", "servis_token", "ajan")]
    if not all(isinstance(a, str) and a for a in alanlar):
        return None
    pass_token = kayitli.get("pass_token")
    return Giris(*alanlar, pass_token if isinstance(pass_token, str) else "")


def token_durumu(token):
    """Token'in kendisi degil, hali: "var" | "yok" | "bicimi farkli (N)"."""
    if token_gecerli(token):
        return "var"
    if token in (None, ""):
        return "yok"
    return "biçimi farklı (%d karakter)" % len(str(token))


def tani_yaz(cihazlar, dosya):
    """Cihaz listesinin SIRSIZ ozeti (ad, model, adres, alan adlari) —
    token'in yalniz hali yazilir. Yardimci bu dosyadan nedenini okur."""
    ozet = [{"ad": c["ad"], "model": c["model"], "adres": c["adres"],
             "mac": c.get("mac", ""), "did": c["did"], "bolge": c["bolge"],
             "oda": c["oda"], "cevrimici": c.get("cevrimici"),
             "token": token_durumu(c["token"]),
             "alanlar": c.get("alanlar", [])} for c in cihazlar]
    dosya = Path(dosya)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(ozet, indent=2, ensure_ascii=False) + "\n",
                     encoding="utf-8")


# --- akis ---

def _ekrana(satir):
    print(satir, flush=True)


def _goster(hedef):
    """Dosyayi/baglantiyi varsayilan uygulamada acmayi dener; acamazsa
    sessizce gecer (yol/baglanti zaten ekranda)."""
    try:
        if "://" not in hedef:
            hedef = Path(hedef).as_uri()
        webbrowser.open(hedef)
    except Exception:
        pass


def _maskele(hata, giris=None, ekstra=()):
    """Hata metni; icinde sir gecerse yildizlanir (son savunma hatti)."""
    metin = str(hata)
    sirlar = list(ekstra)
    if giris is not None:
        sirlar += [giris.ssecurity, giris.servis_token, giris.pass_token]
    for sir in sirlar:
        if sir:
            metin = metin.replace(str(sir), "***")
    return metin


def _gorunen_yol(yol):
    try:
        return str(Path(yol).relative_to(kayit.KOK.parent))
    except ValueError:
        return str(yol)


def _oda_adi(metin, yoksa="salon"):
    """Kayittaki `oda`: ilk kelime, kucuk ve duz harf ("Yatak Odası" ->
    "yatak"); sesli komut odayi tek kelimeyle eslestiriyor."""
    parcalar = hue_esle.kimlik_uret(metin or "").split("_")
    return parcalar[0] or yoksa


def _destek(model):
    """Modelin surucusu varsa -> {"surucu", "tur", "urun"}; yoksa None.
    Yalniz surucu tablolarinda TAM adiyla gecen model desteklidir."""
    if model in miio.MODELLER:
        return {"surucu": "miio", "tur": "temizleyici",
                "urun": miio.MODELLER[model]["ad"]}
    if model in dreame.MODELLER:
        ad = dreame.MODELLER[model]["ad"]
        return {"surucu": "dreame", "tur": "supurge",
                "urun": "robot süpürge" + (" — %s" % ad if ad else "")}
    return None


def _kayit_onerisi(cihaz, oda, kayitli, kullanilan):
    """Desteklenen bir cihaz icin -> (kimlik, kayit, durum).

    durum: "yeni" | "ayni" (kayit zaten var, yalniz token yenilenir) |
    "degisti" (kayit var ama adres/model farkli).
    """
    destek = _destek(cihaz["model"])
    surucu = destek["surucu"]
    supurge = destek["tur"] == "supurge"
    kimlik = "supurge" if supurge else "temizleyici_" + oda
    for ad, eski in kayitli.items():
        if (isinstance(eski, dict) and eski.get("surucu") == surucu
                and eski.get("adres") == cihaz["adres"]):
            kimlik = ad
            break
    eski = kayitli.get(kimlik)
    if isinstance(eski, dict) and eski.get("surucu") != surucu:
        eski = None   # ayni adda baska turde cihaz: ustune yazdirma
    if eski is None:
        taban, sira = kimlik, 1
        while kimlik in kayitli or kimlik in kullanilan:
            sira += 1
            kimlik = "%s_%d" % (taban, sira)
        yeni = {
            "ad": ("Süpürge" if supurge
                   else "%s hava temizleyici" % oda.capitalize()),
            "takma_adlar": [], "oda": oda, "tur": destek["tur"],
            "surucu": surucu, "adres": cihaz["adres"],
            "model": cihaz["model"], "token_adi": TOKEN_ONEKI + kimlik}
        if kimlik in KROKI_KIMLIKLERI:
            yeni["kroki"] = kimlik
        return kimlik, yeni, "yeni"
    yeni = dict(eski, adres=cihaz["adres"], model=cihaz["model"])
    yeni.setdefault("token_adi", TOKEN_ONEKI + kimlik)
    return kimlik, yeni, "ayni" if yeni == eski else "degisti"


def _secim_sor(cihazlar, sor, yaz):
    """Numarali listeden secim -> secilen cihazlar ([] = vazgecildi)."""
    secilebilir = [n for n, c in enumerate(cihazlar, 1) if c["yerel"]]
    varsayilan = [n for n in secilebilir if cihazlar[n - 1]["destekli"]]
    for _ in range(3):
        if varsayilan:
            soru = ("Hangi cihazların token'ı kaydedilsin? [Enter = %s] "
                    "(başka numara: 1,2 gibi yaz; vazgeçmek için h): "
                    % ",".join(str(n) for n in varsayilan))
        else:
            soru = ("Hangi cihazların token'ı kaydedilsin? (numara yaz, "
                    "örn. 1,2; vazgeçmek için Enter): ")
        cevap = sor(soru).strip().lower()
        if not cevap:
            return [cihazlar[n - 1] for n in varsayilan]
        if cevap in ("h", "hayir", "hayır", "q"):
            return []
        try:
            secim = sorted({int(p) for p in re.split(r"[,\s]+", cevap) if p})
        except ValueError:
            secim = None
        if secim and all(n in secilebilir for n in secim):
            return [cihazlar[n - 1] for n in secim]
        yaz("Anlamadım. Yalnız şu numaralar seçilebilir: %s"
            % ", ".join(str(n) for n in secilebilir))
    return []


def calistir(baglanti=False, bolgeler=None, gizli_dosya=None,
             cihaz_dosya=None, oturum=None, sor=input,
             gizli_sor=getpass.getpass, yaz=_ekrana, goster=_goster,
             saat=time.monotonic, bekle=time.sleep, rastgele=os.urandom,
             simdi=time.time, tani_dosya=None):
    """Tum akis; cikis kodu doner (0 = tamam). Sifreyi, ozetini, giris
    anahtarlarini ve token'lari asla `yaz`a vermez."""
    gizli_dosya = Path(gizli_dosya or kayit.GIZLI_DOSYA)
    cihaz_dosya = Path(cihaz_dosya or kayit.CIHAZ_DOSYA)
    bolgeler = tuple(bolgeler or BOLGELER)
    giris, sirlar = None, []
    try:
        # Dosya sorunu giristen ONCE yakalanir: Xiaomi gunde sinirli sayida
        # dogrulama kodu veriyor, bos yere harcanmasin.
        try:
            hue_esle.gizli_oku(gizli_dosya)
            kayitli = (json.loads(cihaz_dosya.read_text(encoding="utf-8"))
                       if cihaz_dosya.exists() else {})
            if not isinstance(kayitli, dict):
                raise ValueError("sozluk degil")
        except ValueError:
            yaz("ev/gizli.json ya da ev/cihazlar.json bozuk görünüyor "
                "(geçerli JSON değil). Önce onu düzeltmek gerek.")
            return 1
        if not os.access(str(gizli_dosya.resolve().parent), os.W_OK):
            yaz("ev/ klasörüne yazamıyorum; token'ı kaydedemeyeceğim için "
                "giriş yapmadan durdum.")
            return 1

        oturum = oturum or Oturum()
        yaz("Xiaomi cihaz token'ı alma aracı.")
        yaz("Xiaomi Home (Mi Home) hesabına bir kez giriş yapıp cihazlarının "
            "yerel kontrol anahtarını (token) ev/gizli.json dosyasına "
            "kaydeder.")
        cihazlar, yanit_veren = [], 0
        giris = oturum_oku(gizli_dosya)
        if giris is not None:
            yaz("Önceki giriş kayıtlı; şifre sormadan deniyorum...")
            cihazlar, yanit_veren = cihazlari_topla(
                oturum, giris, bolgeler, yaz, rastgele, simdi)
            if not yanit_veren:
                yaz("Kayıtlı giriş artık geçmiyor; yeniden giriş gerekiyor.")
                giris = None
        if giris is not None:
            pass
        elif baglanti:
            giris = baglantiyla_gir(oturum, yaz, goster, saat, bekle)
        else:
            yaz("Şifren yalnız Xiaomi'nin giriş sunucusuna gider; ekranda "
                "görünmez, hiçbir dosyaya yazılmaz.")
            yaz("")
            kullanici = sor("Xiaomi hesabının e-postası (ya da telefon / "
                            "hesap numarası): ").strip()
            parola = gizli_sor("Şifre (yazarken ekranda görünmez; yaz ve "
                               "Enter'a bas): ")
            if not kullanici or not parola:
                yaz("E-posta ya da şifre boş kaldı; bir şey yapmadan çıktım.")
                return 1
            sirlar += [parola, sifre_ozeti(parola)]
            yaz("Giriş yapılıyor...")
            giris = sifreyle_gir(oturum, kullanici, parola, sor, yaz, goster)
            del parola
        if not yanit_veren:     # yeni giris yapildi
            try:
                oturum_kaydet(giris, gizli_dosya, simdi)
                yaz("Giriş tamam ve kaydedildi (bir dahaki sefere şifre ve "
                    "kod istenmez).")
            except OSError:
                yaz("Giriş tamam (ama girişi kaydedemedim; bir dahaki sefere "
                    "yeniden sorulur).")
            yaz("Cihaz listesi alınıyor (bölge sunucuları sırayla "
                "deneniyor)...")
            cihazlar, yanit_veren = cihazlari_topla(
                oturum, giris, bolgeler, yaz, rastgele, simdi)
        sirlar += [c["token"] for c in cihazlar if c["token"]]
        if tani_dosya and cihazlar:
            try:
                tani_yaz(cihazlar, tani_dosya)
            except OSError:
                pass
        if not yanit_veren:
            yaz("Hiçbir Xiaomi sunucusu cihaz listesini vermedi (nedenler "
                "yukarıdaki satırlarda). İnternet bağlantını kontrol edip "
                "birkaç dakika sonra yeniden dene; yine olmazsa bu çıktıyı "
                "yardımcına göster.")
            return 1
        if not cihazlar:
            yaz("Bu hesapta hiç cihaz bulamadım. Xiaomi Home uygulamasına "
                "aynı hesapla girdiğinden ve cihazın uygulamada "
                "göründüğünden emin ol.")
            return 1

        for cihaz in cihazlar:
            cihaz["yerel"] = (token_gecerli(cihaz["token"])
                              and bool(cihaz["adres"]))
            cihaz["destekli"] = (cihaz["yerel"]
                                 and _destek(cihaz["model"]) is not None)
        yaz("")
        yaz("Bulunan cihazlar:")
        for n, cihaz in enumerate(cihazlar, 1):
            if cihaz["destekli"]:
                ek = "← bu araçla bağlanabilir (%s)" % (
                    _destek(cihaz["model"])["urun"])
            elif cihaz["yerel"] and cihaz["model"].startswith(
                    dreame.MODEL_ONEKI):
                ek = ("(Dreame süpürge, ama bu model için sürücü yok — "
                      "tabloya eklenmeli)")
            elif cihaz["yerel"]:
                ek = "(bu model için sürücü yok)"
            else:
                eksik = [ne for ne, var in (
                    ("yerel adres", bool(cihaz["adres"])),
                    ("token", token_gecerli(cihaz["token"]))) if not var]
                ek = "(%s yok — kaydedilemez)" % " ve ".join(eksik)
            yaz("  %d. %s — %s — %s  %s" % (
                n, cihaz["ad"], cihaz["model"] or "model yok",
                cihaz["adres"] or "adres yok", ek))
        if not any(".vacuum." in c["model"] for c in cihazlar):
            yaz("  (Listede robot süpürge yok. Süpürge Dreamehome gibi başka "
                "bir uygulamaya kayıtlıysa Xiaomi hesabında görünmez — "
                "ev/README.md \"Dreame robot süpürge\".)")
        yaz("")
        if not any(c["yerel"] for c in cihazlar):
            yaz("Bu cihazların hiçbiri yerel ağdan yönetilemiyor (adres ya "
                "da token yok). Cihaz açık ve Wi-Fi'a bağlıyken yeniden "
                "dene.")
            return 1
        secilen = _secim_sor(cihazlar, sor, yaz)
        if not secilen:
            yaz("Hiçbir cihaz seçilmedi; ev/gizli.json değişmedi.")
            return 1

        yazilacak, taslak, notlar, kullanilan = {}, {}, [], set()
        for cihaz in secilen:
            if not cihaz["destekli"]:
                kimlik = (hue_esle.kimlik_uret(cihaz["ad"])
                          or "xiaomi_" + hue_esle.kimlik_uret(cihaz["did"]))
                taban, sira = kimlik, 1
                while TOKEN_ONEKI + kimlik in yazilacak:
                    sira += 1
                    kimlik = "%s_%d" % (taban, sira)
                yazilacak[TOKEN_ONEKI + kimlik] = cihaz["token"]
                notlar.append(
                    "%s (%s): bu model için henüz sürücü yok; token "
                    "ileride kullanılmak üzere %s adıyla saklandı."
                    % (cihaz["ad"], cihaz["model"], TOKEN_ONEKI + kimlik))
                if cihaz["model"].startswith(dreame.MODEL_ONEKI):
                    notlar.append(
                        "  Bu bir Dreame süpürge: model adını (%s) "
                        "yardımcına söyle; ev/suruculer/dreame.py tablosuna "
                        "satırı eklenince yeniden giriş gerekmez."
                        % cihaz["model"])
                continue
            oda_onerisi = _oda_adi(cihaz["oda"])
            oda = _oda_adi(sor("'%s' hangi odada? [Enter = %s]: "
                               % (cihaz["ad"], oda_onerisi)), oda_onerisi)
            kimlik, kayit_, durum = _kayit_onerisi(cihaz, oda, kayitli,
                                                   kullanilan)
            kullanilan.add(kimlik)
            yazilacak[kayit_["token_adi"]] = cihaz["token"]
            if durum == "ayni":
                notlar.append("%s: ev/cihazlar.json'da zaten kayıtlı (%s); "
                              "yalnız token yenilendi." % (cihaz["ad"],
                                                           kimlik))
            else:
                taslak[kimlik] = kayit_
                if durum == "degisti":
                    notlar.append(
                        "%s: ev/cihazlar.json'daki \"%s\" kaydının adresi "
                        "ya da modeli değişmiş; kaydı aşağıdakiyle "
                        "değiştir." % (cihaz["ad"], kimlik))

        try:
            yedek = gizli_guncelle(yazilacak, gizli_dosya, simdi)
        except OSError as hata:
            yaz("Token'ları aldım ama ev/gizli.json dosyasına yazamadım; "
                "hiçbir şey kaydedilmedi.")
            yaz("Dosya sorununu giderip komutu yeniden çalıştır.")
            yaz("Teknik ayrıntı: %s: %s" % (type(hata).__name__,
                                           _maskele(hata, giris, sirlar)))
            return 1
        yaz("")
        yaz("Tamam. %d cihazın token'ı ev/gizli.json dosyasına kaydedildi "
            "(token ekrana yazılmaz)." % len(yazilacak))
        if yedek:
            yaz("Dosyanın önceki hali burada yedekli: %s"
                % _gorunen_yol(yedek))
        for satir in notlar:
            yaz(satir)
        if taslak:
            yaz("Şimdi aşağıdaki kaydı ev/cihazlar.json dosyasına ekle "
                "(dıştaki süslü parantezler hariç; önceki kayıttan sonra "
                "virgül koymayı unutma). \"ad\" ve \"oda\" alanlarını "
                "istersen düzelt:")
            yaz(json.dumps(taslak, indent=2, ensure_ascii=False))
        yaz("Sonra ev servisini yeniden başlat: ./haaland yeniden ev")
        return 0
    except YanlisSifre:
        yaz("Xiaomi e-posta ya da şifreyi kabul etmedi. Yazım hatası "
            "olabilir; bir kez daha dikkatle dene (üst üste çok deneme "
            "hesabı geçici kilitler).")
        yaz("Xiaomi Home'a Google / Apple / Facebook ile giriyorsan hesabının "
            "şifresi olmayabilir; o zaman şifresiz yolu kullan:")
        yaz("  %s --baglanti" % KOMUT)
        return 1
    except DogrulamaOlmadi as hata:
        yaz("Xiaomi'nin ek doğrulamasını tamamlayamadım: %s."
            % _maskele(hata, giris, sirlar))
        if baglanti:
            yaz("Komutu yeniden çalıştırıp bağlantıyı süre dolmadan aç.")
        else:
            yaz("Şifresiz yolu dene (şifre sormaz, tarayıcıda Xiaomi'nin "
                "kendi sayfasından giriş yaparsın):")
            yaz("  %s --baglanti" % KOMUT)
        return 1
    except BulutHatasi as hata:
        yaz("Olmadı: %s." % _maskele(hata, giris, sirlar))
        yaz("Xiaomi giriş adımlarını değiştirmiş olabilir; bu çıktıyı "
            "yardımcına göster.")
        return 1
    except OSError as hata:
        yaz("Xiaomi sunucularına ulaşamadım. İnternet bağlantın var mı?")
        yaz("Teknik ayrıntı: %s: %s" % (type(hata).__name__,
                                       _maskele(hata, giris, sirlar)))
        return 1
    except (KeyboardInterrupt, EOFError):
        yaz("")
        yaz("Yarıda kesildi.")
        return 1
    except Exception as hata:
        # Yigin izi basilmaz; metin maskelenir (Xiaomi beklenmeyen bicimde
        # bir yanit verdiyse icinde sir tasiyabilir).
        yaz("Beklenmeyen bir hata oldu; bu satırı yardımcına göster: %s: %s"
            % (type(hata).__name__, _maskele(hata, giris, sirlar)))
        return 1


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Xiaomi Home hesabından cihaz token'larını alır. "
                    "E-posta ve şifre çalışırken sorulur; komut satırından "
                    "verilemez.")
    ayristirici.add_argument(
        "--baglanti", action="store_true",
        help="şifre sormadan, tarayıcıda açılan Xiaomi bağlantısıyla giriş")
    ayristirici.add_argument(
        "--bolge", choices=BOLGELER,
        help="yalnız bu bölge sunucusuna bak (verilmezse hepsi denenir)")
    args = ayristirici.parse_args(argv)
    if not sys.stdin.isatty():
        # getpass uçbirim yoksa sifreyi EKRANA yansitarak okur.
        _ekrana("Bu aracı kendi terminal pencerende çalıştırmalısın (şifre "
                "gizli sorulabilsin diye):")
        _ekrana("  %s" % KOMUT)
        return 2
    durum_kok = Path(os.environ.get("XDG_STATE_HOME")
                     or Path.home() / ".local" / "state")
    return calistir(baglanti=args.baglanti,
                    bolgeler=(args.bolge,) if args.bolge else None,
                    tani_dosya=durum_kok / "haaland" / "xiaomi_cihazlar.json")


if __name__ == "__main__":
    sys.exit(main())
