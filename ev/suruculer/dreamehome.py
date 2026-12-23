"""Dreamehome bulutu — Dreame'in kendi uygulamasina kayitli cihazlar icin
HTTP istemcisi (giris, belirtec yenileme, cihaz listesi, komut). Surucu
degil, tasima: surucu ev/suruculer/dreame.py (DreamehomeSupurge), giris
araci ev/arac/dreame_giris.py.

Neden bulut: Dreamehome'a kayitli supurgenin yerel kapisi kapali, Xiaomi
hesabinda da gorunmuyor (ev/README.md "Dreame robot supurge"). Bu yol
INTERNET ISTER ve Dreame'in belgelemedigi, uygulamasindan cikarilmis bir
protokole dayanir: Dreame uygulamayi degistirirse bozulabilir.

--- protokol ve kaynaklari (hicbiri resmi belge degil) ---
Dort acik kaynak istemci okundu:
  T25  Tasshack/dreame-vacuum v2.0.0b25 dreame/protocol.py (requests)
  T205 Tasshack/dreame-vacuum v2.0.5 dreame/protocol.py (elle yazilmis TLS)
  B    Brandawg93/dreame-vacuum-client dreame_vacuum.py (yalniz standart
       kutuphane, urllib; "verified on L40 Ultra Gen 2", 2026-12-14)
  M    genericJE/dreame-mocker client/ + README (httpx; X50 Ultra Complete)
  (+ consolesplayingconsoles/dreamehome-client protocol.py: urllib, L40,
   yalniz okuma)
  H    pgrootkop-cmyk/com.dreame.vacuum.cloud (Homey uygulamasi)
       lib/DreameApi.js, drivers/vacuum/driver.js — bolge bulma ve giris
       reddi ayrimi icin
  (+ TA2k/ioBroker.dreame main.js: hep `eu`, Dreame-Rlc "eu|en|DE")
Sunucu      https://<bolge>.iot.dreame.tech:13267  (hepsi)
Giris       POST /dreame-auth/oauth/token, form govdesi (B ile BIRE BIR):
            grant_type=password&username=<e-posta>&password=MD5(sifre+tuz)
            -> access_token, refresh_token, expires_in, uid, region,
               country, lang, tenant_id                        (T205, B, M)
            T25 ve M ayrica platform=IOS&scope=all&type=account yollar (M
            bir de country, lang); B yollamaz. Giris reddedilirse ILK
            bakilacak fark bu — ama denemeyle degil (bkz. "Hangi istek").
Yenileme    ayni adres, grant_type=refresh_token&refresh_token=… (B, M)
Kodla giris YALNIZ M'de var (client/auth.py + README "Email code login"):
            1) POST /dreame-auth/oauth/email, JSON {email, lang, sign,
               timestamp} -> {success, data: {codeKey, remains}}
            2) POST /dreame-auth/oauth/token?grant_type=email&email=…
               &country=…&lang=…  + basliklar Sms-Key: <codeKey>,
               Sms-Code: <koddaki rakamlar>
            Ikinci bir kaynak bulunamadi. M ve B'nin README'leri uyariyor:
            kodla giris, Google/Apple ile acilmis hesaptan AYRI bir kimlige
            dusebilir ve cihazlar orada gorunmeyebilir.
Cihazlar    POST /dreame-user-iot/iotuserbind/device/listV2 (govdesiz)
            -> data.page.records[]: did, model, customName,
               deviceInfo.displayName, online, bindDomain      (T205, B)
Komut       POST /dreame-iot-com-<bindDomain'in ilk parcasi>/device/
            sendCommand, JSON {did, id, data: {did, id, method, params}}
            -> {code, data: {result}}; method/params yerel miIO'daki MIoT
            ile ayni (get_properties / action), yalniz params icindeki
            "did" gercek cihaz numarasi                         (T205, B)
            B ve M yolu `-10000` diye sabit yazar; burada T205'in kurali
            (bindDomain'in ilk parcasi), bindDomain yoksa B'nin `10000`i.
Basliklar   B ve M'nin (iOS uygulamasi gorunumu) basliklari, HER istekte
            (giris dahil): Authorization: Basic <uygulamanin kendi kimligi —
            herkeste ayni, kisiye ozel degil>, Tenant-Id, Dreame-Meta,
            User-Agent, Dreame-Rlc = base64(AES-128-ECB("bolge|dil|ulke"));
            giristen sonra ayrica Dreame-Auth: bearer <belirtec>.
            Dreame-Rlc'deki bolge = istegin gittigi sunucu (B, M ve ioBroker
            adaptorunde ikisi hep ayni); dil/ulke giristen once aracin
            verdigi (en / TR), sonra sunucunun dondurdugu.
            Tenant-Id giristen once 000000, sonra giris yanitindaki
            tenant_id (T25, T205, dreamehome-client ve Homey istemcisi boyle;
            B ve M hep sabit yollar — deger zaten 000000 ise fark yok).
Hangi istek hangi kaynakla bire bir:
            sifreyle giris, yenileme, cihaz listesi, komut = B (ayni
            tasima: stdlib urllib; yazari 2026-12'de gercek cihazla
            dogrulamis). Kod istegi ve kodla giris = M (tek kaynak).
            Bilerek birakilan farklar: (1) Dreame-Rlc'de / kodla giriste
            ulke M'de "GB", B'de ayardan; burada hesabin ulkesi
            (varsayilan TR, `dreame_giris --ulke` ile degisir).
            (2) komut yolu eki bindDomain'den (T205), B'de sabit 10000 —
            eu/us'ta ayni deger. (3) istek sunucusu yanittaki `region`a
            gore KENDILIGINDEN degismez (bkz. "Bolge"). (4) Tenant-Id
            yanittan (yukarida). Giris hakki sinirli (hesap kilitlenebilir):
            bicim denemesi dongusu YAPILMAZ.
Bolge       HESAP ortak, CIHAZLAR sunucuya bagli: H (driver.js
            `_loginAndDiscover`): "EU/US/SG accounts are shared, devices are
            not" — giris birkac sunucuda da kabul edilir ama cihaz listesi
            yalniz cihazlarin kayitli oldugu sunucuda doludur; H her
            sunucuda AYRI giris yapip listeye bakar. Tasshack belgesi ayni
            belirtiyi anlatir: "Mismatched regions will result in 'login
            failed' or 'device not found'". E-posta bir sunucuda hic kayitli
            degilse giris 400 invalid_user doner (H; bu yanlis sifre
            denemesi degildir). Ayni belirtecin baska sunucuda gecip
            gecmedigi belirsiz: M girisi `eu`da yapip cihazlar icin baska
            sunucuya AYNI belirtecle gecer, B giris yanitindaki `region`a
            gecer; H ise guvenmeyip yeniden giris yapar.
            Burada: `bolge` = isteklerin gittigi sunucu (giris yapilan;
            yalniz cihaz listesi baska bir sunucuda bulunursa degisir,
            yenileme DEGISTIRMEZ), `hesap_bolgesi` = sunucunun bildirdigi
            (yalniz bilgi ve arama sirasi icin). Hangi ulkenin hangi
            sunucuda oldugunu veren bir kaynak YOK; bilinenler: AU / NZ /
            Israil `sg` (H), ABD / Kanada `us` (M). Turkiye bilinmiyor.
            Gercek giris (TR hesabi): `eu` girisi kabul etti,
            listesi bos dondu.
            ⚠️ Kaynaklar ayrisiyor: T25/T205 Dreame-Auth'u "bearer" on eki
            olmadan yollar; B ve M on ekle. Burada B/M.
Imza        JSON govdelerine `sign` + `timestamp` eklenir (T205 _signed, B
            sign_params; M yalniz kod isteginde): sign = MD5(birlestir(govde)
            + milisaniye + istemci anahtari). birlestir(): bkz. asagida.
Hata        code 80001 = "cihaz cevrimdisi olabilir, komut zaman asimina
            ugradi" (Tasshack issue #1856 kaydi); -1 / -9999 = cevrimdisi
            (M client/device.py).

TLS: T205 kendi TLS istemcisini yazmis; nedeni bakimcinin sozuyle
uygulamanin (BoringSSL) el sikisma parmak izini taklit etmek ("Python has
nothing that reproduces its TLS fingerprint", issue #1918) — sunucunun
standart istemciyi REDDETTIGINI soyleyen bir kaynak yok. T25 (requests), B
ve dreamehome-client (urllib), M (httpx) standart TLS ile calisiyor; B
2026-12-14'te gercek cihazla dogrulanmis. Sunucu sertifikasi genel bir
kokten (issue #1987: CN=*.iot.dreame.tech, RapidSSL / DigiCert). T205'teki
ozel kok sertifika yalniz MQTT baglantisinda kullaniliyor (`private_ca=True`
yalniz oradaki soket); MQTT burada YOK. Sonuc: standart `ssl`, dogrulama
ACIK, sistem kokleri (xiaomi_token.tls_baglami); depoya sertifika girmedi.

Gomulu sabitler (UYGULAMA_KIMLIGI, SIFRE_TUZU, ISTEMCI_ANAHTARI, AJAN, META)
uygulamadan cikarilmis, herkes icin ayni degerlerdir; T205 (DREAME_STRINGS
tablosu), B ve M'de ayni. AJAN ve META uygulama surumunu tasir (iOS 2.1.9,
cv=i_829): Dreame eski surumu reddetmeye baslarsa ilk bakilacak yer.

Sir kurali: istisna metinlerine yanit govdesi, belirtec, sifre, kod GIRMEZ
(belirtec yaniti yenileme belirtecini tasir). Sunucunun kisa hata sozu
_guvenli_metin'den gecerek girer.

Ag erisimi TEK yerden: http_istek. Testler onu sahteler.

⚠️ Gercek hesapla (tek hesap): kodla ve sifreyle giris `eu`da
kabul edildi, cihaz listesi bos dondu; `sg` sunucusunda giris, cihaz
listesi, durum okuma ve ozellik dokumu bir gercek supurgeyle (L20 Ultra
r2394a) calisti. Hicbir komut / ayar yazmasi gercek cihazla DENENMEDI;
yenileme belirteciyle oturum tazelemenin gercek hesapla denendigi kayitli
degil (denenmemis say).

Lisans notu: birlestir(), imza(), sifre_ozeti() ve rlc_basligi()
Brandawg93/dreame-vacuum-client'in (MIT, "Copyright (c) 2026 Brandon
McFarlin") _splice / sign_params / password_hash / region_header
kodundan cevrildi; _giris_reddi() pgrootkop-cmyk/com.dreame.vacuum.cloud'un
(MIT, "Copyright (c) 2025 p.grootkop") lib/DreameApi.js
classifyLoginFailure'indan uyarlandi. Bu kisimlar o projelerin MIT
kosullarina tabidir. Yukaridaki oteki kaynaklar (Tasshack, dreame-mocker,
dreamehome-client, ioBroker.dreame) yalniz protokol bilgisi icin okundu.
Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md (depo koku).
"""
import base64
import hashlib
import http.client
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

ALAN = ".iot.dreame.tech"
KAPI = 13267
# Tasshack hesap turu "dreame" icin sundugu sunucular (config_flow.py).
# Turkiye'nin hangisine dustugunu soyleyen kaynak yok; M listede olmayan
# her ulkeyi "eu"ya yollar. Giris yaniti hesabin bolgesini bildirir.
BOLGELER = ("eu", "us", "cn", "ru", "sg", "kr", "by")
VARSAYILAN_BOLGE = "eu"
OTURUM_ANAHTARI = "dreame_oturum"     # gizli.json'daki ad
# Surucu hatalarinda (panele, bildirime gider): makinenin yolu yazilmaz.
GIRIS_KOMUTU = "python -m ev.arac.dreame_giris"

UYGULAMA_KIMLIGI = "ZHJlYW1lX2FwcHYxOkFQXmR2QHpAU1FZVnhOODg="
SIFRE_TUZU = "RAylYC%fmSKp7%Tq"
ISTEMCI_ANAHTARI = b"EETjszu*XI5znHsI"
AJAN = "Dreame_Smarthome/2.1.9 (iPhone; iOS 18.4.1; Scale/3.00)"
META = "cv=i_829"
KIRACI = "000000"
VARSAYILAN_DIL = "en"
VARSAYILAN_ULKE = "TR"
KOMUT_SUNUCUSU = "10000"    # bindDomain yoksa (B'nin sabit yolu)
# Bolge aramasinda "eu"dan sonra bakilacak sira: Homey istemcisi (H)
# Avustralya, Yeni Zelanda ve Israil hesaplarinin `sg`de oldugunu yaziyor;
# Turkiye icin kaynak yok.
ARAMA_SIRASI = ("eu", "sg", "us", "ru", "kr", "cn", "by")

YOL_BELIRTEC = "/dreame-auth/oauth/token"
YOL_KOD_ISTE = "/dreame-auth/oauth/email"
YOL_CIHAZLAR = "/dreame-user-iot/iotuserbind/device/listV2"
YOL_KOMUT = "/dreame-iot-com%s/device/sendCommand"
YOL_DOSYA_ADRESI = "/dreame-user-iot/iotfile/getDownloadUrl"
# Dosya adresi isteginin govdesi iki bicimde gecer (kaynaklar ayrisiyor;
# ikisi de salt okuma, arac sirayla en cok ikisini dener):
#   "T"  {did, model, filename (oldugu gibi), region: sunucu bolgesi}
#        — Tasshack get_interim_file_url, Homey, ioBroker, dreamehome-client
#   "B"  {did, uid, model, filename (bastaki "/" atilmis), country: ulke}
#        — Brandawg93 (gercek cihazla, r5025b)
DOSYA_BICIMLERI = ("T", "B")
DOSYA_SINIRI = 8 * 1024 * 1024      # indirilen harita dosyasi en cok

ZAMANASIMI_SN = 15.0
GOVDE_SINIRI = 4 * 1024 * 1024
YENILEME_PAYI_SN = 600      # bitise bu kadar kala yenilenir (T205, B)
VARSAYILAN_OMUR_SN = 3600   # yanit expires_in vermezse
_CEVRIMDISI_KODLARI = (80001, -1, -9999)
_FORM = "application/x-www-form-urlencoded"
_JSON = "application/json"


class BulutHatasi(RuntimeError):
    """Dreame bulutuyla ilgili her hata. Metinde sir bulunmaz."""


class Ulasilamadi(BulutHatasi):
    """Sunucuya varilamadi: internet yok, zaman asimi, TLS."""


class GirisReddedildi(BulutHatasi):
    """Sunucu e-posta/sifreyi ya da kodu kabul etmedi. `durum` HTTP kodu,
    `aciklama` sunucunun kisa (temizlenmis) hata sozu, `tur` nedeni:
    "yanlis_sifre" | "kilitli" | "bilinmeyen_hesap" (e-posta BU bolge
    sunucusunda kayitli degil) | "diger"; `kalan` kilitlenmeden once kalan
    deneme (sunucu soylediyse)."""

    def __init__(self, mesaj, durum=None, aciklama="", tur="diger",
                 kalan=None):
        super().__init__(mesaj)
        self.durum, self.aciklama = durum, aciklama
        self.tur, self.kalan = tur, kalan


class OturumDustu(BulutHatasi):
    """Kayitli oturum artik gecmiyor; giris araci yeniden calistirilmali."""


class YetkiReddi(BulutHatasi):
    """Erisim belirteci reddedildi (HTTP 401). Cagiran bir kez yeniler."""


class SunucuReddi(BulutHatasi):
    """Sunucu istegi geri cevirdi ya da anlasilmaz yanit verdi."""


class YanitYok(SunucuReddi):
    """Bulut "tamam" dedi ama cihazin sonucu gelmedi (Tasshack: "success is
    true but no data"). Okumada bir kez yeniden denenebilir; harekette
    DENENMEZ."""


class CihazCevrimdisi(BulutHatasi):
    """Bulut ulasti ama cihaz cevap vermedi / cevrimdisi."""


# --- ag: tek kapi ---

_ACICI = None


class _YonlendirmeYok(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None   # 3xx izlenmez: belirtec baska adrese gitmesin


def adres_denetle(url):
    """Yalniz https://<bolge>.iot.dreame.tech:13267; degilse BulutHatasi."""
    parca = urllib.parse.urlsplit(str(url))
    ana = (parca.hostname or "").lower()
    try:
        kapi = parca.port
    except ValueError:
        kapi = None
    if (parca.scheme != "https" or not ana.endswith(ALAN)
            or ana[:-len(ALAN)] not in BOLGELER or kapi != KAPI):
        raise BulutHatasi("Dreame: beklenmeyen adres; güvenlik için durdum")


def _acici():
    global _ACICI
    if _ACICI is None:
        # Sistem kok sertifikalarina dusen, dogrulamasi ACIK baglam.
        # Gec import: xiaomi_token bu paketin dreame modulunu import eder.
        from ev.arac.xiaomi_token import tls_baglami
        _ACICI = urllib.request.build_opener(
            _YonlendirmeYok(),
            urllib.request.HTTPSHandler(context=tls_baglami()))
    return _ACICI


def http_istek(yontem, url, basliklar, govde=None, zamanasimi=ZAMANASIMI_SN):
    """Tek HTTP alisverisi -> (durum kodu, govde bayt). Gercek aga cikan TEK
    yer; testler bunu sahteler. Hata metnine adres/govde/baslik girmez."""
    adres_denetle(url)
    istek = urllib.request.Request(url, data=govde, method=yontem,
                                   headers=dict(basliklar))
    try:
        try:
            yanit = _acici().open(istek, timeout=zamanasimi)
        except urllib.error.HTTPError as hata:   # 4xx/5xx de yanittir
            yanit = hata
        if getattr(yanit, "fp", True) is None:
            return yanit.code, b""
        with yanit:
            return yanit.status, yanit.read(GOVDE_SINIRI)
    except (OSError, http.client.HTTPException) as hata:
        # URLError, zaman asimi, TLS, kopan / bozuk baglanti
        neden = getattr(hata, "reason", hata)
        if isinstance(neden, ssl.SSLCertVerificationError):
            raise Ulasilamadi(
                "Dreame sunucusunun sertifikası doğrulanamadı; güvenlik "
                "için bağlanmadım") from None
        if isinstance(neden, TimeoutError):
            raise Ulasilamadi("Dreame sunucusu cevap vermedi "
                              "(zaman aşımı)") from None
        raise Ulasilamadi("Dreame sunucusuna ulaşılamadı — internet var "
                          "mı? (%s)" % type(neden).__name__) from None


# --- dosya indirme (kayitli harita listesi): AYRI kapi ---
# Dreame dosyayi kendi sunucusunda degil bir depolama servisinde tutar ve
# imzali, kisa omurlu bir adres verir. Depolama sunucusunun adi hicbir
# kaynakta yazmiyor ("signed OSS download URL" deniyor), bu yuzden sabit
# bir sunucu listesi YOK; yerine: yalniz https, yalniz 443 (Dreame'in kendi
# sunucusuysa onun kapisi), IP / tek parcali / yerel ag adi degil,
# yonlendirme izlenmez, boyut sinirli ve bu sunucuya HICBIR Dreame basligi
# (belirtec dahil) gitmez. Adresin kendisi imza tasir: hicbir yere
# yazilmaz, hata metnine girmez; yalniz sunucu adi gosterilebilir.
_YEREL_EKLER = (".local", ".localhost", ".internal", ".lan", ".home",
                ".arpa", ".test", ".invalid", ".example")


def dosya_sunucusu(url):
    """Indirme adresinin sunucu adi; adres guvenli bicimde degilse
    BulutHatasi (metinde adres yok)."""
    try:
        parca = urllib.parse.urlsplit(str(url))
        kapi = parca.port
        ana = (parca.hostname or "").lower().rstrip(".")
    except ValueError:
        parca, kapi, ana = None, None, ""
    uygun = (parca is not None and parca.scheme == "https"
             and (kapi in (None, 443)
                  or (kapi == KAPI and ana.endswith(ALAN)))
             and "@" not in parca.netloc
             and re.fullmatch(r"[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?", ana)
             and "." in ana and ".." not in ana
             and not re.fullmatch(r"[0-9.]+", ana)       # IPv4 yazimi
             and not ana.rsplit(".", 1)[1].isdigit()
             and not any(ana.endswith(ek) for ek in _YEREL_EKLER))
    if not uygun:
        raise BulutHatasi("Dreame: harita dosyası için beklenmeyen biçimde "
                          "bir adres verdi; güvenlik için indirmedim")
    return ana


def _ham_indir(url, zamanasimi=ZAMANASIMI_SN):
    """Depolama sunucusundan tek GET -> (durum, govde). Dosya indirmede
    gercek aga cikan TEK yer; testler bunu sahteler. Dreame basligi
    gitmez, yonlendirme izlenmez (bkz. _acici)."""
    istek = urllib.request.Request(url, method="GET",
                                   headers={"User-Agent": AJAN})
    try:
        yanit = _acici().open(istek, timeout=zamanasimi)
    except urllib.error.HTTPError as hata:
        return hata.code, b""
    with yanit:
        return yanit.status, yanit.read(DOSYA_SINIRI + 1)


def dosya_indir(url):
    """Imzali adresten dosyayi indirir -> bayt. Hata metnine adres,
    govde ya da imza girmez."""
    dosya_sunucusu(url)
    try:
        durum, govde = _ham_indir(url)
    except (OSError, http.client.HTTPException) as hata:
        neden = getattr(hata, "reason", hata)
        if isinstance(neden, ssl.SSLCertVerificationError):
            raise Ulasilamadi(
                "harita sunucusunun sertifikası doğrulanamadı; güvenlik "
                "için bağlanmadım") from None
        raise Ulasilamadi("harita sunucusuna ulaşılamadı (%s)"
                          % type(neden).__name__) from None
    if durum != 200:
        raise SunucuReddi("harita dosyası indirilemedi (HTTP %s)"
                          % _guvenli_metin(durum, 5))
    if len(govde) > DOSYA_SINIRI:
        raise SunucuReddi("harita dosyası beklenenden büyük; indirmedim")
    return govde


def dosya_adresi(oturum, cihaz_no, model, dosya, bicim="T"):
    """Buluttaki dosyanin (6.8'deki object_name) imzali indirme adresi.
    `bicim`: govde bicimi, bkz. DOSYA_BICIMLERI. Salt okuma. 401 ->
    YetkiReddi; sunucu adres vermezse SunucuReddi (metinde dosya adi yok)."""
    if bicim == "B":
        govde = {"did": str(cihaz_no),
                 "uid": str(oturum.get("kullanici_no") or ""),
                 "model": str(model), "filename": str(dosya).lstrip("/"),
                 "country": str(oturum.get("ulke") or VARSAYILAN_ULKE)}
    elif bicim == "T":
        govde = {"did": str(cihaz_no), "model": str(model),
                 "filename": str(dosya), "region": str(oturum.get("bolge"))}
    else:
        raise ValueError("bilinmeyen dosya adresi bicimi: %r" % (bicim,))
    veri = _yetkili_istek(oturum, YOL_DOSYA_ADRESI, govde, "dosya adresi")
    adres = veri.get("data")
    if isinstance(adres, dict):         # Homey: {"url": …} de gelebiliyor
        adres = adres.get("url")
    if veri.get("code") != 0 or not isinstance(adres, str) or not adres:
        soz = _guvenli_metin(veri.get("msg"), 60)
        raise SunucuReddi("Dreame harita dosyasının adresini vermedi "
                          "(kod %s%s)" % (_guvenli_metin(veri.get("code"), 20)
                                          or "?", ": " + soz if soz else ""))
    return adres


# --- ozet, imza, basliklar ---

def sifre_ozeti(parola):
    """Sunucuya giden: MD5(sifre + tuz), kucuk harf hex."""
    return hashlib.md5((parola + SIFRE_TUZU).encode("utf-8")).hexdigest()


def birlestir(nesne, ust=True):
    """Imzalanacak metin (T205 `_spliced`, B `_splice` ile ayni kural):
    anahtarlar sirali, `ad=deger` parcalari & ile birlesir; ic sozluk
    `ad=[…]` olur ve icindeki metinler JSON tirnagiyla yazilir; liste yalniz
    en ustte (sikisik JSON) yer alir, icte ATLANIR."""
    parcalar = []
    for ad in sorted(nesne):
        deger = nesne[ad]
        if isinstance(deger, dict):
            ic = birlestir(deger, False)
            parcalar.append("%s=[%s]" % (ad, ic) if ic else "%s=]" % ad)
        elif isinstance(deger, list):
            if ust:
                parcalar.append("%s=%s" % (ad, json.dumps(
                    deger, sort_keys=True, separators=(",", ":"),
                    ensure_ascii=False)))
        elif isinstance(deger, bool):
            parcalar.append("%s=%s" % (ad, "true" if deger else "false"))
        elif deger is None:
            parcalar.append("%s=null" % ad)
        elif ust:
            parcalar.append("%s=%s" % (ad, deger))
        else:
            parcalar.append("%s=%s" % (ad, json.dumps(deger,
                                                      ensure_ascii=False)))
    return "&".join(parcalar)


def imza(govde, an_ms):
    """MD5(birlestir(govde) + milisaniye + istemci anahtari)."""
    taban = birlestir(govde) + str(an_ms) + ISTEMCI_ANAHTARI.decode("ascii")
    return hashlib.md5(taban.encode("utf-8")).hexdigest()


def imzala(govde, simdi=time.time):
    """Govdenin `sign` ve `timestamp` (milisaniye, sayi) eklenmis kopyasi."""
    an_ms = int(simdi() * 1000)
    return dict(govde, sign=imza(govde, an_ms), timestamp=an_ms)


def rlc_basligi(bolge, dil, ulke):
    """Dreame-Rlc: base64(AES-128-ECB(PKCS7("bolge|dil|ulke")))."""
    try:
        from cryptography.hazmat.primitives.ciphers import (
            Cipher, algorithms, modes)
    except ImportError as hata:
        raise BulutHatasi(
            "Dreame bulutu için `cryptography` paketi gerekli: "
            "python -m pip install cryptography") from hata
    ham = ("%s|%s|%s" % (bolge, dil, ulke)).encode("utf-8")
    dolgu = 16 - len(ham) % 16
    sifre = Cipher(algorithms.AES(ISTEMCI_ANAHTARI), modes.ECB()).encryptor()
    return base64.b64encode(
        sifre.update(ham + bytes([dolgu]) * dolgu) + sifre.finalize()
    ).decode("ascii")


def _kiraci(oturum):
    """Tenant-Id: giris yanitindaki tenant_id; yoksa / bicimsizse 000000."""
    deger = str((oturum or {}).get("kiraci") or "")
    return deger if re.fullmatch(r"[0-9A-Za-z]{1,16}", deger) else KIRACI


def rlc_uclusu(oturum, bolge=None):
    """Dreame-Rlc'ye girecek (bolge, dil, ulke); bolge = istegin gittigi
    sunucu."""
    oturum = oturum or {}
    return (bolge or oturum.get("bolge"),
            oturum.get("dil") or VARSAYILAN_DIL,
            oturum.get("ulke") or VARSAYILAN_ULKE)


def _basliklar(oturum=None, icerik=None, yetkili=True, bolge=None):
    """Istek basliklari. `oturum`: giristen once yalniz {"bolge", "dil",
    "ulke"}; `bolge`: istek oturumunkinden baska sunucuya gidiyorsa o."""
    oturum = oturum or {}
    b = {"Authorization": "Basic " + UYGULAMA_KIMLIGI,
         "Tenant-Id": _kiraci(oturum),
         "Dreame-Meta": META,
         "User-Agent": AJAN}
    uclu = rlc_uclusu(oturum, bolge)
    if uclu[0]:
        b["Dreame-Rlc"] = rlc_basligi(*uclu)
    if icerik:
        b["Content-Type"] = icerik
    if yetkili and oturum.get("erisim"):
        b["Dreame-Auth"] = "bearer " + str(oturum["erisim"])
    return b


def _taban(bolge):
    if bolge not in BOLGELER:
        raise BulutHatasi("Dreame: bilinmeyen bölge (%s); geçerliler: %s"
                          % (_guvenli_metin(bolge), ", ".join(BOLGELER)))
    return "https://%s%s:%d" % (bolge, ALAN, KAPI)


def _guvenli_metin(deger, sinir=120):
    """Sunucunun hata sozunden gosterilebilir kisa metin: tek satir, uzun
    (belirtec olabilecek) parcalar atilmis, kirpilmis."""
    if not isinstance(deger, (str, int)) or isinstance(deger, bool):
        return ""
    metin = " ".join(str(deger).split())
    metin = re.sub(r"\S{24,}", "…", metin)
    return metin[:sinir]


def _json(govde):
    """Yanit govdesi -> sozluk; JSON degilse / sozluk degilse {}."""
    try:
        veri = json.loads(govde.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return veri if isinstance(veri, dict) else {}


def _hata_sozu(veri):
    """Hata yanitindan kisa soz (error_description / msg / error / code)."""
    for alan in ("error_description", "msg", "error", "code"):
        soz = _guvenli_metin(veri.get(alan))
        if soz:
            return soz
    return ""


def _sunucu_reddi(ne, durum, veri):
    if durum == 429:
        return SunucuReddi("Dreame sunucusu çok sık istek geldiği için "
                           "geri çevirdi (%s); bir süre bekle" % ne)
    soz = _hata_sozu(veri)
    return SunucuReddi("Dreame sunucusu isteği geri çevirdi (%s, HTTP %s%s)"
                       % (ne, durum, ": " + soz if soz else ""))


# --- giris, yenileme ---

def _kisa(deger, kalip=r"[A-Za-z0-9_-]{1,16}"):
    """Tani dosyasina yazilabilecek kisa deger; kaliba uymuyorsa None."""
    deger = str(deger) if isinstance(deger, (str, int)) and not isinstance(
        deger, bool) else ""
    return deger if re.fullmatch(kalip, deger) else None


def _alan_adi(deger):
    """Giris yanitindaki `domain` -> sunucu adi (yalniz ad bicimindeyse)."""
    deger = str(deger) if isinstance(deger, str) else ""
    deger = re.sub(r"^https?://", "", deger).rstrip("/")
    return _kisa(deger, r"[A-Za-z0-9.-]{1,80}(:\d{1,5})?")


def giris_ozeti(veri, bolge, yol):
    """Giris yanitinin SIRSIZ ozeti (tani icin): bolge / alan / ulke / dil
    degerleri, kiraci var mi, ve yanitin alan ADLARI. Belirtec, kullanici
    numarasi, e-posta YOK."""
    kiraci = veri.get("tenant_id")
    try:
        omur = int(float(veri.get("expires_in")))
    except (TypeError, ValueError):
        omur = None
    return {
        "sunucu": bolge, "yol": yol,
        "region": _kisa(veri.get("region")),
        "domain": _alan_adi(veri.get("domain")),
        "domain_var": veri.get("domain") not in (None, ""),
        "country": _kisa(veri.get("country")),
        "lang": _kisa(veri.get("lang")),
        "kiraci_var": kiraci not in (None, ""),
        "kiraci_varsayilan": str(kiraci) == KIRACI,
        "omur_sn": omur,
        "alanlar": sorted(a for a in map(str, veri)
                          if re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", a))[:40],
    }


def _oturum_kur(veri, bolge, onceki=None, simdi=time.time, dil=None,
                ulke=None, yol="sifre"):
    """Belirtec yaniti -> oturum sozlugu (gizli.json'a yazilan bicim).
    Yanitin vermedigi alanlar onceki oturumdan kalir; dil / ulke o da
    yoksa giriste kullanilandan (B: yanit ayardakinin yerine gecer)."""
    onceki = onceki or {}
    erisim = veri.get("access_token")
    if not isinstance(erisim, str) or not erisim:
        # Govde yazilmaz (yenileme belirteci tasiyabilir); alan adlari yeter.
        raise SunucuReddi(
            "Dreame giriş yanıtında erişim belirteci yok (gelen alanlar: %s)"
            % (", ".join(sorted(_guvenli_metin(a, 30) for a in veri))
               or "hiç"))
    try:
        omur = float(veri.get("expires_in"))
    except (TypeError, ValueError):
        omur = VARSAYILAN_OMUR_SN
    bildirilen = str(veri.get("region") or "").lower()
    if not re.fullmatch(r"[a-z0-9]{1,8}", bildirilen):
        bildirilen = onceki.get("hesap_bolgesi")

    def alan(ad, eski):
        deger = veri.get(ad)
        return str(deger) if deger not in (None, "") else onceki.get(eski)

    return {
        "erisim": erisim,
        "yenileme": alan("refresh_token", "yenileme"),
        "bitis": int(simdi() + omur),
        "kullanici_no": alan("uid", "kullanici_no"),
        # Isteklerin gittigi sunucu: giris yapilan. Yenileme bunu
        # DEGISTIRMEZ; yalniz cihaz listesi baska sunucuda bulunursa arac
        # degistirir (bkz. baslik "Bolge").
        "bolge": onceki.get("bolge") or bolge,
        "hesap_bolgesi": bildirilen,
        "ulke": alan("country", "ulke") or ulke,
        "dil": alan("lang", "dil") or dil,
        "kiraci": alan("tenant_id", "kiraci"),
        "an": int(simdi()),
        # Tani icin (sirsiz): giris yanitinin ozeti. Yenileme bunu
        # DEGISTIRMEZ — sonraki calistirmalar da ilk girisi gorebilsin.
        "giris_ozeti": onceki.get("giris_ozeti") or giris_ozeti(veri, bolge,
                                                              yol),
    }


def _giris_reddi(mesaj, durum, veri):
    """Belirtec ucunun reddi -> GirisReddedildi. Ayrim Homey istemcisinden
    (H, lib/DreameApi.js classifyLoginFailure): 401 / limit_attempts_
    unauthorized / "password not match" = yanlis sifre (`remains` = kalan
    deneme; 0 ise hesap ~15 dk kilitli); 400 / invalid_user = e-posta BU
    bolge sunucusunda kayitli degil."""
    hata = veri.get("error") if isinstance(veri.get("error"), str) else ""
    soz = " ".join(str(veri.get(a) or "") for a in (
        "error_description", "message", "msg"))
    try:
        kalan = int(veri.get("remains"))
    except (TypeError, ValueError):
        kalan = None
    if (durum == 401 or hata == "limit_attempts_unauthorized"
            or re.search(r"password not match", soz, re.I)):
        tur = "kilitli" if kalan == 0 else "yanlis_sifre"
    elif durum == 400 or hata == "invalid_user":
        tur = "bilinmeyen_hesap"
    else:
        tur = "diger"
    return GirisReddedildi(mesaj, durum, _hata_sozu(veri), tur, kalan)


def _belirtec_iste(bolge, form=None, sorgu=None, ek_basliklar=None,
                   on_oturum=None):
    """POST /dreame-auth/oauth/token -> (durum, yanit sozlugu)."""
    url = _taban(bolge) + YOL_BELIRTEC
    if sorgu:
        url += "?" + urllib.parse.urlencode(sorgu)
    # Govdesiz istekte (kodla giris) govde None: urllib b"" gorurse
    # kendiliginden form Content-Type'i ekler; kaynakta (M) o baslik yok.
    govde = urllib.parse.urlencode(form).encode("ascii") if form else None
    basliklar = _basliklar(on_oturum, _FORM if form else None,
                           yetkili=False)
    basliklar.update(ek_basliklar or {})
    durum, ham = http_istek("POST", url, basliklar, govde)
    return durum, _json(ham)


def sifreyle_gir(kullanici, parola, bolge=VARSAYILAN_BOLGE, simdi=time.time,
                 dil=VARSAYILAN_DIL, ulke=VARSAYILAN_ULKE):
    """E-posta + sifre -> oturum (istek B ile bire bir). Reddedilirse
    GirisReddedildi; cagiran KENDILIGINDEN yeniden denememeli (Dreame sifre
    denemelerini sinirliyor, hesap kilitlenebilir — B README)."""
    durum, veri = _belirtec_iste(bolge, form=[
        ("grant_type", "password"), ("username", kullanici),
        ("password", sifre_ozeti(parola))],
        on_oturum={"bolge": bolge, "dil": dil, "ulke": ulke})
    if durum in (400, 401, 403):
        raise _giris_reddi("Dreame e-posta ya da şifreyi kabul etmedi",
                           durum, veri)
    if durum != 200:
        raise _sunucu_reddi("giriş", durum, veri)
    return _oturum_kur(veri, bolge, simdi=simdi, dil=dil, ulke=ulke,
                       yol="sifre")


def kod_iste(eposta, bolge=VARSAYILAN_BOLGE, dil="en", ulke="TR",
             simdi=time.time):
    """E-postaya dogrulama kodu yollatir -> (kod anahtari, kalan hak | None).
    Tek kaynak: M (genericJE/dreame-mocker) — istek onunla bire bir: imzada
    yalniz email + lang, timestamp saniyeye yuvarlanmis milisaniye METNI."""
    an_ms = str(int(simdi()) * 1000)
    govde = {"email": eposta, "lang": dil}
    govde = dict(govde, sign=imza(govde, an_ms), timestamp=an_ms)
    durum, ham = http_istek(
        "POST", _taban(bolge) + YOL_KOD_ISTE,
        _basliklar({"bolge": bolge, "dil": dil, "ulke": ulke}, _JSON,
                   yetkili=False),
        json.dumps(govde, separators=(",", ":"),
                   ensure_ascii=False).encode("utf-8"))
    veri = _json(ham)
    bilgi = veri.get("data") if isinstance(veri.get("data"), dict) else {}
    anahtar = bilgi.get("codeKey")
    if durum != 200 or not veri.get("success") or not anahtar:
        if durum == 200:
            soz = _hata_sozu(veri)
            raise SunucuReddi("Dreame doğrulama kodu göndermedi%s"
                              % (": " + soz if soz else ""))
        raise _sunucu_reddi("kod isteği", durum, veri)
    kalan = bilgi.get("remains")
    kalan = kalan if isinstance(kalan, int) and not isinstance(
        kalan, bool) else None
    return str(anahtar), kalan


def kodla_gir(eposta, kod_anahtari, kod, bolge=VARSAYILAN_BOLGE, dil="en",
              ulke="TR", simdi=time.time):
    """E-postaya gelen kodla oturum (M: sorgu parametreleri + Sms-Key /
    Sms-Code basliklari). Kod yanlissa GirisReddedildi."""
    durum, veri = _belirtec_iste(
        bolge,
        sorgu=[("grant_type", "email"), ("email", eposta),
               ("country", ulke), ("lang", dil)],
        ek_basliklar={"Sms-Key": kod_anahtari, "Sms-Code": kod},
        on_oturum={"bolge": bolge, "dil": dil, "ulke": ulke})
    if durum in (400, 401, 403):
        raise GirisReddedildi("Dreame doğrulama kodunu kabul etmedi",
                              durum, _hata_sozu(veri))
    if durum != 200:
        raise _sunucu_reddi("kodla giriş", durum, veri)
    return _oturum_kur(veri, bolge, simdi=simdi, dil=dil, ulke=ulke,
                       yol="kod")


def yenileme_gerek(oturum, simdi=time.time):
    """Erisim belirtecinin omru bitmek uzere mi (ya da bitis bilinmiyor mu)."""
    try:
        return float(oturum.get("bitis") or 0) - simdi() <= YENILEME_PAYI_SN
    except (TypeError, ValueError):
        return True


def yenile(oturum, simdi=time.time):
    """Yenileme belirteciyle yeni oturum. Sunucu belirteci reddederse
    OturumDustu; ag / sunucu arizasinda (Ulasilamadi, SunucuReddi) eski
    oturum GECERLI kalir — cagiran onu atmamali."""
    belirtec = oturum.get("yenileme")
    if not belirtec:
        raise OturumDustu(_OTURUM_DUSTU)
    bolge = oturum.get("bolge") or VARSAYILAN_BOLGE
    durum, veri = _belirtec_iste(bolge, form=[
        ("grant_type", "refresh_token"), ("refresh_token", belirtec)],
        on_oturum={a: oturum.get(a) for a in ("bolge", "dil", "ulke",
                                              "kiraci")})
    if durum in (400, 401, 403):
        raise OturumDustu(_OTURUM_DUSTU)
    if durum != 200:
        raise _sunucu_reddi("oturum yenileme", durum, veri)
    return _oturum_kur(veri, bolge, onceki=oturum, simdi=simdi,
                       yol="yenileme")


_OTURUM_DUSTU = ("Dreame oturumu düşmüş — yeniden giriş gerekli: `%s`"
                 % GIRIS_KOMUTU)


# --- cihazlar, komut ---

def _yetkili_istek(oturum, yol, govde, ne, bolge=None):
    """Oturumlu POST -> yanit sozlugu. 401 -> YetkiReddi."""
    ham_govde = b""
    if govde is not None:
        ham_govde = json.dumps(imzala(govde),
                               separators=(",", ":")).encode("utf-8")
    bolge = bolge or oturum.get("bolge")
    durum, ham = http_istek(
        "POST", _taban(bolge) + yol,
        _basliklar(oturum, _JSON, bolge=bolge), ham_govde)
    if durum == 401:
        raise YetkiReddi("Dreame erişim belirtecini kabul etmedi")
    veri = _json(ham)
    if durum != 200:
        raise _sunucu_reddi(ne, durum, veri)
    if not veri:
        raise SunucuReddi("Dreame sunucusundan anlaşılmayan yanıt (%s)" % ne)
    return veri


def cihazlari_al(oturum, bolge=None):
    """Hesaptaki cihazlar -> [{"cihaz_no", "model", "ad", "cevrimici":
    bool | None, "sunucu": komut yolundaki ek, "surum": yazilim surumu |
    None}]. `bolge` verilirse o sunucuya sorulur (ayni belirtecle)."""
    veri = _yetkili_istek(oturum, YOL_CIHAZLAR, None, "cihaz listesi", bolge)
    if veri.get("code") != 0:
        soz = _hata_sozu(veri)
        raise SunucuReddi("Dreame cihaz listesini vermedi%s"
                          % (": " + soz if soz else ""))
    return _kayitlari_coz(veri)


def _sayfa(veri):
    sayfa = veri.get("data") if isinstance(veri.get("data"), dict) else {}
    return sayfa.get("page") if isinstance(sayfa.get("page"), dict) else {}


def _kayitlari_coz(veri):
    cihazlar = []
    kayitlar = _sayfa(veri).get("records")
    for kayit in kayitlar if isinstance(kayitlar, list) else []:
        if not isinstance(kayit, dict) or kayit.get("did") in (None, ""):
            continue
        bilgi = kayit.get("deviceInfo")
        bilgi = bilgi if isinstance(bilgi, dict) else {}
        model = str(kayit.get("model") or "")
        cevrimici = kayit.get("online")
        cihazlar.append({
            "cihaz_no": str(kayit["did"]),
            "model": model,
            "ad": str(kayit.get("customName") or bilgi.get("displayName")
                      or model or "adsız cihaz"),
            "cevrimici": cevrimici if isinstance(cevrimici, bool) else None,
            "sunucu": str(kayit.get("bindDomain") or "").split(".")[0],
            # yazilim surumu ("4.3.9_1252" gibi; H driver.js `d.ver`,
            # T `ver` / `fw_ver`) — yalniz surum bicimindeyse
            "surum": _kisa(kayit.get("ver") or kayit.get("fw_ver"),
                           r"[0-9A-Za-z._-]{1,40}"),
        })
    return cihazlar


LISTE_BICIMLERI = ("olagan", "homey")


def liste_dene(oturum, bolge=None, bicim="olagan"):
    """Cihaz listesini BIR sunucuda dener; istisna FIRLATMAZ ->
    (cihazlar, tani). `tani` sirsiz bir sozluk (tani dosyasina yazilir):
    bolge, bicim, rlc (yollanan "bolge|dil|ulke" ya da None), http, kod,
    soz, toplam, kayit, sonuc; sonuc: "cihaz_var" | "bos" |
    "belirtec_reddedildi" | "sunucu_hatasi" | "ulasilamadi" (+ neden).

    bicim "olagan": surucunun kullandigi istek (bkz. baslik). "homey":
    Homey istemcisinin (H, lib/DreameApi.js `_authHeaders` + `getDevices`)
    istegi bire bir — Dreame-Rlc ve Dreame-Meta YOK, Dreame-Auth "bearer"
    on eksiz, govde `{}`. Yalniz tani icin: olagan istek bos donerse fark
    istek biciminde mi diye bakilir."""
    bolge = bolge or oturum.get("bolge")
    tani = {"bolge": bolge, "bicim": bicim, "rlc": None, "http": None,
            "kod": None, "soz": "", "toplam": None, "kayit": 0}
    try:
        if bicim == "homey":
            basliklar = {"Authorization": "Basic " + UYGULAMA_KIMLIGI,
                         "Tenant-Id": _kiraci(oturum), "User-Agent": AJAN,
                         "Content-Type": _JSON,
                         "Dreame-Auth": str(oturum.get("erisim") or "")}
            govde = b"{}"
        else:
            basliklar = _basliklar(oturum, _JSON, bolge=bolge)
            govde = b""
            tani["rlc"] = "|".join(str(p) for p in rlc_uclusu(oturum, bolge))
        durum, ham = http_istek("POST", _taban(bolge) + YOL_CIHAZLAR,
                                basliklar, govde)
    except Ulasilamadi as hata:
        return [], dict(tani, sonuc="ulasilamadi", neden=str(hata))
    except BulutHatasi as hata:
        return [], dict(tani, sonuc="sunucu_hatasi", soz=str(hata)[:120])
    veri = _json(ham)
    tani["http"] = durum
    tani["kod"] = _kisa(veri.get("code"), r"-?[0-9]{1,9}")
    tani["soz"] = _guvenli_metin(veri.get("msg"), 80)
    if durum == 401 or (durum == 200 and veri.get("code") == 401):
        return [], dict(tani, sonuc="belirtec_reddedildi")
    if durum != 200 or veri.get("code") != 0:
        return [], dict(tani, sonuc="sunucu_hatasi")
    toplam = _kisa(_sayfa(veri).get("total"), r"[0-9]{1,6}")
    tani["toplam"] = int(toplam) if toplam is not None else None
    cihazlar = _kayitlari_coz(veri)
    tani["kayit"] = len(cihazlar)
    return cihazlar, dict(tani, sonuc="cihaz_var" if cihazlar else "bos")


def komut(oturum, cihaz_no, sunucu, metot, params, no):
    """Cihaza tek MIoT komutu (get_properties / action) -> "result".

    YENIDEN DENEMEZ: hareket komutu zaman asimina ugradiysa calismis
    olabilir. 401 -> YetkiReddi (komut calismadi; cagiran yenileyip bir kez
    daha yollayabilir)."""
    if not re.fullmatch(r"[A-Za-z0-9]{1,16}", str(sunucu or "")):
        sunucu = KOMUT_SUNUCUSU     # yok ya da yola yazilamayacak bicimde
    ek = "-" + str(sunucu)
    veri = _yetkili_istek(oturum, YOL_KOMUT % ek, {
        "did": str(cihaz_no), "id": no,
        "data": {"did": str(cihaz_no), "id": no, "method": metot,
                 "params": params}}, "komut")
    kod = veri.get("code")
    if kod in _CEVRIMDISI_KODLARI:
        raise CihazCevrimdisi(
            "süpürge çevrimdışı ya da cevap vermedi — açık ve Wi-Fi'a "
            "bağlı mı? (Dreame kodu %s)" % kod)
    if kod not in (0, None):
        soz = _guvenli_metin(veri.get("msg"), 80)
        raise SunucuReddi("Dreame bulutu komutu geri çevirdi (kod %s%s)"
                          % (_guvenli_metin(kod, 20) or "?",
                             ": " + soz if soz else ""))
    bilgi = veri.get("data") if isinstance(veri.get("data"), dict) else {}
    sonuc = bilgi.get("result")
    if sonuc is None:
        raise YanitYok("komut Dreame'e ulaştı ama süpürgeden onay "
                       "gelmedi; yapıldı mı bilinmiyor")
    return sonuc
