"""Xiaomi token araci — sahte bulut, gecici dosyalar, gercek ag YOK.

RC4 ve imza beklentileri kodun DISINDA uretildi (RFC 6229 vektorleri;
cryptography'nin ARC4'u ile hesaplanmis sabitler).
"""
import base64
import email.message
import hashlib
import json
import logging
import os
import stat
import tempfile
import urllib.error

import pytest

from ev import surucu
from ev.arac import xiaomi_token as x

EPOSTA = "kisi@example.com"
SIFRE = "Cok-Gizli-Sifre-9173"
OZET = hashlib.md5(SIFRE.encode()).hexdigest().upper()
SSEC = base64.b64encode(b"ssecurity-gizli!").decode()
SERVIS_TOKEN = "SERVIS+token/GIZLI=0123456789"
PASS_TOKEN = "PASS-token-GIZLI-abcdef"
KULLANICI_NO = "6001234567"
IMZA = "IMZA-degeri-123"
BAGLAM = "BAGLAM-xyz"
KOD = "482913"
CAPTCHA = "aB3x9"
RESIM = b"\xff\xd8\xff\xe0sahte-jpeg"
STS_URL = "https://sts.api.io.mi.com/sts?d=wb&ticket=0&pwd=1"
SIMDI = 1766200000.0

TEMIZLEYICI = {"did": "555001", "name": "Xiaomi Smart Air Purifier Elite",
               "model": "zhimi.airp.meb1", "localip": "192.0.2.43",
               "token": "a1" * 16, "mac": "00:00:5E:00:53:43"}
KAMERA = {"did": "555002", "name": "Salon Kamera",
          "model": "chuangmi.camera.061a03", "localip": "192.0.2.3",
          "token": "b2" * 16}
SUPURGE = {"did": "555003", "name": "Süpürge", "model": "dreame.vacuum.x1",
           "localip": "", "token": "c3" * 16}
TERMOMETRE = {"did": "blt.3.1abc", "name": "Termometre",
              "model": "miaomiaoce.sensor_ht.t2", "token": "d4" * 12}
SIRLAR = [SIFRE, OZET, SSEC, SERVIS_TOKEN, PASS_TOKEN, TEMIZLEYICI["token"],
          KAMERA["token"], SUPURGE["token"], TERMOMETRE["token"]]

KAYIT = {"temizleyici_salon": {
    "ad": "Salon hava temizleyici", "takma_adlar": [], "oda": "salon",
    "tur": "temizleyici", "surucu": "miio", "adres": "192.0.2.43",
    "model": "zhimi.airp.meb1",
    "token_adi": "miio_token_temizleyici_salon",
    "kroki": "temizleyici_salon"}}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch, tmp_path):
    def patla(*a, **k):
        raise AssertionError("test gercek aga / tarayiciya cikmaya calisti")
    monkeypatch.setattr("urllib.request.OpenerDirector.open", patla)
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("webbrowser.open", patla)
    gecici = tmp_path / "gecici"
    gecici.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(gecici))


def _json_yanit(veri, durum=200, basliklar=None):
    return x.Yanit(durum, basliklar or {},
                   ("&&&START&&&" + json.dumps(veri)).encode())


class SahteBulut:
    """Oturum arayuzlu sahte Xiaomi bulutu (hesap + bolge sunuculari)."""

    def __init__(self):
        self.cerezler = {}
        self.istekler = []
        self.captcha = False        # giriste guvenlik resmi istensin mi
        self.resim_sayisi = 0
        self.iki_adim = None        # None | 8 (e-posta) | 4 (telefon)
        self.kod_gonderim = {"code": 0}
        self.kod_captcha = False    # kod gondermeden once guvenlik resmi
        self.gonderilen_kod = 0
        self.sonu = "extractor"     # "extractor" | "alone" | "yok"
        self.dogrulandi = False
        self.yoklama_bos = 0        # baglanti girisinde kac kez zaman asimi
        self.yoklama_durumu = 200
        self.yoklama_sayisi = 0
        self.konum = "https://account.xiaomi.com/pass/yonlendir"
        self.evler = {"de": [{"id": "1001", "roomlist": [
            {"id": "9", "name": "Salon", "dids": ["555001"]}]}]}
        self.ev_cihazlari = {("de", 1001): [TEMIZLEYICI, KAMERA, SUPURGE]}
        self.paylasilan = {}
        self.eski_liste = {}
        self.bozuk = {}             # bolge -> http kodu | exception
        self.api_yollari = []       # (bolge, yol)

    # --- Oturum arayuzu ---

    def cerez(self, ad, alan=None):
        return self.cerezler.get(ad)

    def cerez_koy(self, ad, deger, alan):
        self.cerezler[ad] = deger

    def istek(self, yontem, url, sorgu=None, form=None, basliklar=None,
              cerezler=None, zamanasimi=None):
        # Adres denetimi burada YOK: akisin kendi denetimi (x._git) sinansin.
        assert "example.com" not in url, "Xiaomi disina istek gitti"
        kayit = {"yontem": yontem, "url": url, "sorgu": dict(sorgu or {}),
                 "form": dict(form or {}), "basliklar": dict(basliklar or {}),
                 "cerezler": dict(cerezler or {}), "zamanasimi": zamanasimi}
        self.istekler.append(kayit)
        ana, _, yol = url.partition("://")[2].partition("/")
        yol = "/" + yol.split("?")[0]
        if ana.endswith("api.io.mi.com") and ana != "sts.api.io.mi.com":
            bolge = ana.split(".")[0] if ana.count(".") == 4 else "cn"
            return self._api(bolge, yol[len("/app"):], kayit)
        return getattr(self, "_" + yontem.lower()
                       + yol.replace("/", "_").replace(".", "_"))(kayit)

    def yollar(self):
        return [i["url"].partition("://")[2].split("?")[0]
                for i in self.istekler]

    def say(self, parca):
        return sum(1 for y in self.yollar() if parca in y)

    # --- hesap sunucusu ---

    def _get_pass_serviceLogin(self, i):
        assert i["sorgu"] == {"sid": "xiaomiio", "_json": "true"}
        if self.dogrulandi:
            return _json_yanit({"code": 0, "ssecurity": SSEC,
                                "userId": int(KULLANICI_NO),
                                "passToken": PASS_TOKEN,
                                "location": self.konum})
        return _json_yanit({"code": 70016, "_sign": IMZA,
                            "qs": "%3Fsid%3Dxiaomiio"})

    def _post_pass_serviceLoginAuth2(self, i):
        form = i["form"]
        assert form["user"] == EPOSTA and form["_sign"] == IMZA
        assert form["sid"] == "xiaomiio" and form["_json"] == "true"
        assert form["callback"] == "https://sts.api.io.mi.com/sts"
        if self.captcha and form.get("captCode") != CAPTCHA:
            return _json_yanit({
                "code": 87001 if "captCode" in form else 0,
                "captchaUrl": "/pass/getCode?icodeType=login&0.42"})
        if form["hash"] != OZET:
            return _json_yanit({"code": 70016, "desc": "wrong password"})
        if self.iki_adim:
            return _json_yanit({"code": 0, "notificationUrl": (
                "https://account.xiaomi.com/fe/service/identity/authStart"
                "?sid=xiaomiio&context=%s&_locale=en_US" % BAGLAM)})
        return _json_yanit({"code": 0, "ssecurity": SSEC,
                            "userId": int(KULLANICI_NO),
                            "passToken": PASS_TOKEN, "location": self.konum})

    def _get_pass_getCode(self, i):
        self.resim_sayisi += 1
        self.cerezler["ick"] = "ICK-%d" % self.resim_sayisi
        return x.Yanit(200, {"Content-Type": "image/jpeg"}, RESIM)

    def _get_pass_yonlendir(self, i):
        return x.Yanit(302, {"Location": STS_URL}, b"")

    def _get_sts(self, i):
        self.cerezler["serviceToken"] = SERVIS_TOKEN
        self.cerezler["userId"] = KULLANICI_NO
        return x.Yanit(200, {}, b"ok")

    # --- iki adimli dogrulama ---

    def _get_fe_service_identity_authStart(self, i):
        return x.Yanit(200, {}, b"<html>")

    def _get_identity_list(self, i):
        assert i["sorgu"]["context"] == BAGLAM
        self.cerezler["identity_session"] = "KIMLIK-OTURUMU"
        return _json_yanit({"code": 2, "flag": self.iki_adim,
                            "options": [self.iki_adim]})

    def _get_identity_auth_verifyPhone(self, i):
        assert i["sorgu"] == {"_flag": "4", "_json": "true"}
        return _json_yanit({"code": 0})

    def _post_identity_auth_sendEmailTicket(self, i):
        assert self.iki_adim == 8 and i["sorgu"]["context"] == BAGLAM
        if self.kod_captcha and i["form"]["icode"] != CAPTCHA:
            return _json_yanit({"code": 87001, "captchaUrl": (
                "/pass/getCode?icodeType=login&0.77")})
        self.gonderilen_kod += 1
        return _json_yanit(self.kod_gonderim)

    def _post_identity_auth_sendPhoneTicket(self, i):
        assert self.iki_adim == 4 and i["form"]["_flag"] == "4"
        self.gonderilen_kod += 1
        return _json_yanit(self.kod_gonderim)

    def _dogrula(self, i, bayrak):
        assert i["form"]["_flag"] == bayrak and i["form"]["trust"] == "false"
        if i["form"]["ticket"] != KOD:
            return _json_yanit({"code": 70014, "tips": "wrong code"})
        self.dogrulandi = True
        return _json_yanit({"code": 0, "location": (
            "https://account.xiaomi.com/identity/result/check?sid=xiaomiio"
            "&context=%s" % BAGLAM)})

    def _post_identity_auth_verifyEmail(self, i):
        return self._dogrula(i, "8")

    def _post_identity_auth_verifyPhone(self, i):
        return self._dogrula(i, "4")

    def _get_identity_result_check(self, i):
        return x.Yanit(302, {"Location": (
            "https://account.xiaomi.com/pass/serviceLoginAuth2/end?x=1")},
            b"")

    def _get_pass_serviceLoginAuth2_end(self, i):
        if self.sonu == "extractor":
            return x.Yanit(302, {
                "extension-pragma": json.dumps({"ssecurity": SSEC,
                                                "psecurity": "P"}),
                "Location": STS_URL}, b"")
        return x.Yanit(200, {}, b"<html>Xiaomi Account - Tips</html>")

    # --- baglantiyla giris ---

    def _get_longPolling_loginUrl(self, i):
        assert i["sorgu"]["sid"] == "xiaomiio"
        return _json_yanit({
            "qr": "https://account.xiaomi.com/longPolling/qr?t=1",
            "loginUrl": "https://account.xiaomi.com/longPolling/login?t=LP1",
            "lp": "https://c3.lp.account.xiaomi.com/lp/s?k=LP1",
            "timeout": 300})

    def _get_lp_s(self, i):
        self.yoklama_sayisi += 1
        if self.yoklama_sayisi <= self.yoklama_bos:
            raise TimeoutError("zaman asimi")
        if self.yoklama_durumu != 200:
            return x.Yanit(self.yoklama_durumu, {}, b"")
        return _json_yanit({"code": 0, "userId": int(KULLANICI_NO),
                            "ssecurity": SSEC, "passToken": PASS_TOKEN,
                            "location": self.konum})

    # --- bolge sunuculari (RC4 + imza) ---

    def _api(self, bolge, yol, i):
        self.api_yollari.append((bolge, yol))
        durum = self.bozuk.get(bolge)
        if isinstance(durum, Exception):
            raise durum
        if isinstance(durum, int):
            return x.Yanit(durum, {}, b"")
        if isinstance(durum, bytes):
            return x.Yanit(200, {}, durum)
        form, cerezler = i["form"], i["cerezler"]
        assert i["yontem"] == "POST" and not i["sorgu"]
        assert cerezler["serviceToken"] == SERVIS_TOKEN
        assert cerezler["yetAnotherServiceToken"] == SERVIS_TOKEN
        assert cerezler["userId"] == KULLANICI_NO
        assert i["basliklar"]["MIOT-ENCRYPT-ALGORITHM"] == "ENCRYPT-RC4"
        assert form["ssecurity"] == SSEC
        imzali = x.imzali_nonce(SSEC, form["_nonce"])
        anahtar = base64.b64decode(imzali)
        assert form["signature"] == x._imza(
            yol, {"data": form["data"], "rc4_hash__": form["rc4_hash__"]},
            imzali)
        veri = json.loads(x.rc4(anahtar, base64.b64decode(form["data"])))
        sonuc = {"code": 0, "message": "ok",
                 "result": self._api_sonuc(bolge, yol, veri)}
        return x.Yanit(200, {}, base64.b64encode(
            x.rc4(anahtar, json.dumps(sonuc).encode())))

    def _api_sonuc(self, bolge, yol, veri):
        if yol == "/v2/homeroom/gethome":
            return {"homelist": self.evler.get(bolge)}
        if yol == "/v2/user/get_device_cnt":
            return {"share": {"share_family": self.paylasilan.get(bolge)}}
        if yol == "/v2/home/home_device_list":
            assert isinstance(veri["home_id"], int)
            assert isinstance(veri["home_owner"], int)
            return {"device_info": self.ev_cihazlari.get(
                (bolge, veri["home_id"]))}
        if yol == "/home/device_list":
            return {"list": self.eski_liste.get(bolge)}
        raise AssertionError("beklenmeyen uc: " + yol)


class Ortam:
    def __init__(self, tmp_path):
        self.bulut = SahteBulut()
        self.gizli = tmp_path / "gizli.json"
        self.cihaz = tmp_path / "cihazlar.json"
        self.satirlar, self.sorular, self.gizli_sorular = [], [], []
        self.gosterilen = []
        self.simdi_ = 1000.0
        self.beklemeler = []

    def calistir(self, cevaplar=("", ""), sifre=SIFRE, eposta=EPOSTA,
                 **secenekler):
        cevaplar = list(cevaplar)
        if not secenekler.get("baglanti"):
            cevaplar.insert(0, eposta)

        def sor(soru):
            self.sorular.append(soru)
            assert cevaplar, "beklenmeyen soru: " + soru
            return cevaplar.pop(0)

        def gizli_sor(soru):
            self.gizli_sorular.append(soru)
            return sifre

        def goster(hedef):
            kayit = {"hedef": hedef}
            if "://" not in hedef:
                kayit["icerik"] = open(hedef, "rb").read()
                kayit["kip"] = stat.S_IMODE(os.stat(hedef).st_mode)
            self.gosterilen.append(kayit)

        def saat():
            self.simdi_ += 4
            return self.simdi_

        secenekler.setdefault("oturum", self.bulut)
        return x.calistir(
            gizli_dosya=self.gizli, cihaz_dosya=self.cihaz, sor=sor,
            gizli_sor=gizli_sor, yaz=self.satirlar.append, goster=goster,
            saat=saat, bekle=self.beklemeler.append,
            rastgele=lambda n: bytes(range(n)), simdi=lambda: SIMDI,
            **secenekler)

    def cikti(self):
        return "\n".join(self.satirlar)

    def taslak(self):
        cikti = self.cikti()
        bas, son = cikti.index("\n{"), cikti.rindex("\n}")
        return json.loads(cikti[bas:son + 2])

    def kayitli_gizli(self):
        """gizli.json, kayitli giris (xiaomi_oturum) haric."""
        gizli = json.loads(self.gizli.read_text())
        gizli.pop(x.OTURUM_ANAHTARI, None)
        return gizli

    def kayitli_oturum(self):
        return json.loads(self.gizli.read_text()).get(x.OTURUM_ANAHTARI)


@pytest.fixture
def ortam(tmp_path):
    return Ortam(tmp_path)


def _sizinti_yok(*metinler):
    for metin in metinler:
        for sir in SIRLAR:
            assert sir not in metin


# --- ilkeller: bilinen cevaplar ---

def test_rc4_rfc6229():
    anahtar = bytes.fromhex("0102030405")
    akis = x.rc4(anahtar, bytes(1040), atla=0)
    assert akis[:16].hex() == "b2396305f03dc027ccc3524a0a1118a8"
    assert akis[16:32].hex() == "6982944f18fc82d589c403a47a0d0919"
    assert akis[1024:1040].hex() == "30abbcc7c20b01609f23ee2d5f6bb7df"
    # Xiaomi'nin kullandigi bicim: ilk 1024 bayt atilir
    assert x.rc4(anahtar, bytes(16)).hex() == (
        "30abbcc7c20b01609f23ee2d5f6bb7df")
    uzun = bytes.fromhex("0102030405060708090a0b0c0d0e0f10")
    assert x.rc4(uzun, bytes(16), atla=0).hex() == (
        "9ac7cc9a609d1ef7b2932899cde41b97")


def test_imzali_alanlar_bilinen_cevap():
    # Beklenenler cryptography'nin ARC4'u + hashlib ile ayrica hesaplandi.
    ssec = base64.b64encode(bytes(range(16))).decode()
    nonce = "AQIDBAUGBwgBsFUV"
    assert x.imzali_nonce(ssec, nonce) == (
        "5ep+rMHy/Bph+UDBR3Cb6aW2JDdKFCrVRtJBDO5BLUQ=")
    assert x.sifreli_alanlar("/v2/homeroom/gethome", '{"fg": true}', ssec,
                             nonce) == {
        "data": "J+nUvavSeo0cS0bp",
        "rc4_hash__": "a7H8k/iLHKpbZ0vV6lT5BZUluI24DXbzc8CBJQ==",
        "signature": "JZxLRBE2r42ZmnTGzG7HgA5pcrI=",
        "ssecurity": ssec, "_nonce": nonce}


def test_nonce_bicimi():
    ham = base64.b64decode(x.nonce_uret(lambda n: b"\x01\x02\x03\x04\x05\x06"
                                        b"\x07\x08", lambda: 1700000000.0))
    assert ham[:8] == bytes(range(1, 9))
    assert int.from_bytes(ham[8:], "big") == 1700000000 // 60
    assert x.nonce_uret(lambda n: bytes.fromhex("0102030405060708"),
                        lambda: 28333333 * 60.0) == "AQIDBAUGBwgBsFUV"


def test_api_yaniti_bilinen_cevap():
    ssec = base64.b64encode(bytes(range(16))).decode()
    giris = x.Giris("1", ssec, "T", "ajan")

    class Tek:
        def istek(self, yontem, url, **k):
            assert url == "https://de.api.io.mi.com/app/v2/homeroom/gethome"
            assert k["form"]["data"] == "J+nUvavSeo0cS0bp"
            return x.Yanit(200, {}, (
                b"J+nRte2NeMNeEgH5tm3wB8pz9ueuJUupNpq6ffGl7+QO45IjDdCP21uSYM/"
                b"UMSoPZ/s="))

    assert x.api_cagir(
        Tek(), giris, "de", "/v2/homeroom/gethome", {"fg": True},
        rastgele=lambda n: bytes.fromhex("0102030405060708"),
        simdi=lambda: 28333333 * 60.0) == {"homelist": []}


def test_sifre_ozeti_ve_adresler():
    assert x.sifre_ozeti("abc") == "900150983CD24FB0D6963F7D28E17F72"
    assert x.api_adresi("de", "/a") == "https://de.api.io.mi.com/app/a"
    assert x.api_adresi("cn", "/a") == "https://api.io.mi.com/app/a"


@pytest.mark.parametrize("url", [
    "https://account.xiaomi.com/pass/serviceLogin",
    "https://sts.api.io.mi.com/sts", "https://de.api.io.mi.com/app/x",
    "https://c3.lp.account.xiaomi.com/lp", "https://mi.com/"])
def test_izinli_adresler(url):
    x.adres_denetle(url)


@pytest.mark.parametrize("url", [
    "http://account.xiaomi.com/pass", "https://example.com/x",
    "https://xiaomi.com.example.net/", "https://sahtexiaomi.com/",
    "https://account.xiaomi.com@example.com/", "ftp://mi.com/", "", "/pass"])
def test_izinsiz_adresler(url):
    with pytest.raises(x.BulutHatasi):
        x.adres_denetle(url)


@pytest.mark.parametrize("token,gecerli", [
    ("a1" * 16, True), ("A1" * 16, True), ("0" * 32, False),
    ("a1" * 12, False),
    ("zz" * 16, False), ("", False), (None, False), (12345, False)])
def test_token_gecerli(token, gecerli):
    assert x.token_gecerli(token) is gecerli


# --- sifreyle giris: basarili akis ---

def test_basarili_akis_tokeni_yazar_kaydi_basar(ortam, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    assert ortam.calistir() == 0
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}
    assert stat.S_IMODE(os.stat(ortam.gizli).st_mode) == 0o600
    assert ortam.taslak() == KAYIT
    cikti = ortam.cikti()
    assert "Xiaomi Smart Air Purifier Elite" in cikti
    assert "zhimi.airp.meb1" in cikti and "192.0.2.43" in cikti
    assert "./haaland yeniden ev" in cikti
    yakalanan = capsys.readouterr()
    assert yakalanan.out + yakalanan.err == ""
    _sizinti_yok(cikti, caplog.text, " ".join(ortam.sorular),
                 " ".join(ortam.gizli_sorular))
    # sifre yalniz gizli girdiyle soruldu, e-posta acik girdiyle
    assert len(ortam.gizli_sorular) == 1
    assert "görünmez" in ortam.gizli_sorular[0]
    assert "e-posta" in ortam.sorular[0]


def test_taslak_surucunun_kabul_ettigi_kayit(ortam):
    ortam.calistir()
    nesneler = surucu.olustur(ortam.taslak(), ortam.kayitli_gizli())
    assert nesneler["temizleyici_salon"].cihaz["kroki"] == "temizleyici_salon"


def test_giris_istekleri_bicimi(ortam):
    ortam.calistir()
    b = ortam.bulut
    assert b.yollar()[:4] == [
        "account.xiaomi.com/pass/serviceLogin",
        "account.xiaomi.com/pass/serviceLoginAuth2",
        "account.xiaomi.com/pass/yonlendir",       # location + yonlendirme
        "sts.api.io.mi.com/sts"]
    ilk, ikinci = b.istekler[0], b.istekler[1]
    assert ilk["yontem"] == "GET" and ilk["cerezler"] == {"userId": EPOSTA}
    assert ikinci["yontem"] == "POST"
    assert ikinci["sorgu"] == {"_json": "true"}
    assert ikinci["form"]["hash"] == OZET
    assert ikinci["form"]["qs"] == "%3Fsid%3Dxiaomiio%26_json%3Dtrue"
    assert "APP/com.xiaomi.mihome" in ikinci["basliklar"]["User-Agent"]
    assert b.cerezler["sdkVersion"] and len(b.cerezler["deviceId"]) == 6


def test_sifre_hicbir_istege_ozet_yalniz_form_govdesine_girer(ortam):
    ortam.calistir()
    for i in ortam.bulut.istekler:
        metin = json.dumps(i, default=str)
        assert SIFRE not in metin
        if "serviceLoginAuth2" in i["url"] and i["yontem"] == "POST":
            assert i["form"]["hash"] == OZET
            del i["form"]["hash"]
            metin = json.dumps(i, default=str)
        assert OZET not in metin
        # giris anahtarlari adrese / sorguya asla yazilmaz
        adres = i["url"] + json.dumps(i["sorgu"])
        assert SSEC not in adres and SERVIS_TOKEN not in adres


def test_yanlis_sifre(ortam):
    assert ortam.calistir(sifre="yanlis-sifre-000") == 1
    assert not ortam.gizli.exists()
    assert ortam.bulut.say("serviceLoginAuth2") == 1   # kendiliginden denemez
    cikti = ortam.cikti()
    assert "kabul etmedi" in cikti and "--baglanti" in cikti
    assert "yanlis-sifre-000" not in cikti
    assert hashlib.md5(b"yanlis-sifre-000").hexdigest().upper() not in cikti
    assert "\n{" not in cikti


@pytest.mark.parametrize("eposta,sifre", [("", SIFRE), (EPOSTA, "")])
def test_bos_giris_bilgisi_aga_cikmaz(ortam, eposta, sifre):
    assert ortam.calistir(eposta=eposta, sifre=sifre) == 1
    assert ortam.bulut.istekler == []


def test_giris_sayfasi_degismisse(ortam, monkeypatch):
    monkeypatch.setattr(ortam.bulut, "_get_pass_serviceLogin",
                        lambda i: _json_yanit({"code": 70016}))
    assert ortam.calistir() == 1
    assert "yardımcına göster" in ortam.cikti()
    assert ortam.bulut.say("serviceLoginAuth2") == 0


def test_xiaomi_baska_adrese_yonlendirirse_durur(ortam):
    ortam.bulut.konum = "https://example.com/tuzak"
    assert ortam.calistir() == 1
    assert "example.com" in ortam.cikti() and "güvenlik" in ortam.cikti()
    assert not ortam.gizli.exists()
    assert all("example.com" not in y for y in ortam.bulut.yollar())


def test_sunucuya_ulasilamazsa(ortam, monkeypatch):
    def kopuk(*a, **k):
        raise OSError("bağlantı kurulamadı (gaierror)")
    monkeypatch.setattr(ortam.bulut, "istek", kopuk)
    assert ortam.calistir() == 1
    assert "ulaşamadım" in ortam.cikti()


# --- guvenlik resmi (captcha) ---

def test_captcha_dogru_yazilirsa(ortam):
    ortam.bulut.captcha = True
    assert ortam.calistir(cevaplar=[CAPTCHA, "", ""]) == 0
    assert ortam.bulut.resim_sayisi == 1
    gosterilen = ortam.gosterilen[0]
    assert gosterilen["icerik"] == RESIM and gosterilen["kip"] == 0o600
    assert not os.path.exists(gosterilen["hedef"])   # sonra silindi
    assert gosterilen["hedef"] in ortam.cikti()
    assert "güvenlik resmi" in ortam.cikti()
    son = [i for i in ortam.bulut.istekler
           if "serviceLoginAuth2" in i["url"]][-1]
    assert son["form"]["captCode"] == CAPTCHA
    assert ortam.kayitli_gizli()


def test_captcha_once_yanlis_sonra_dogru(ortam):
    ortam.bulut.captcha = True
    assert ortam.calistir(cevaplar=["yanlis", CAPTCHA, "", ""]) == 0
    assert ortam.bulut.resim_sayisi == 2
    assert "tutmadı" in ortam.cikti()


def test_captcha_hep_yanlissa_birakir(ortam):
    ortam.bulut.captcha = True
    assert ortam.calistir(cevaplar=["a", "b", "c"]) == 1
    assert ortam.bulut.resim_sayisi == x.CAPTCHA_DENEME
    assert "--baglanti" in ortam.cikti()
    assert not ortam.gizli.exists()
    assert os.listdir(tempfile.gettempdir()) == []


def test_captcha_bos_birakilirsa(ortam):
    ortam.bulut.captcha = True
    assert ortam.calistir(cevaplar=["  "]) == 1
    assert "--baglanti" in ortam.cikti()
    assert os.listdir(tempfile.gettempdir()) == []


# --- e-posta / SMS kodu ---

def test_eposta_kodu(ortam):
    ortam.bulut.iki_adim = 8
    assert ortam.calistir(cevaplar=[KOD, "", ""]) == 0
    b = ortam.bulut
    assert b.gonderilen_kod == 1
    assert b.say("identity/auth/sendEmailTicket") == 1
    dogrula = [i for i in b.istekler if "verifyEmail" in i["url"]][0]
    assert dogrula["form"]["ticket"] == KOD
    assert dogrula["sorgu"]["context"] == BAGLAM
    assert "e-posta" in ortam.cikti() and "spam" in ortam.cikti()
    assert "3-5" in ortam.cikti()
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}
    _sizinti_yok(ortam.cikti())


def test_kod_yanlis_yazilirsa_yeni_kod_istenmez(ortam):
    ortam.bulut.iki_adim = 8
    assert ortam.calistir(cevaplar=["000000", KOD, "", ""]) == 0
    assert ortam.bulut.gonderilen_kod == 1   # gunluk sinir: yeniden gonderme
    assert ortam.bulut.say("verifyEmail") == 2
    assert "Kod tutmadı" in ortam.cikti()


def test_kod_hep_yanlissa(ortam):
    ortam.bulut.iki_adim = 8
    assert ortam.calistir(cevaplar=["1", "2", "3"]) == 1
    assert ortam.bulut.gonderilen_kod == 1
    assert "--baglanti" in ortam.cikti()
    assert not ortam.gizli.exists()


def test_kod_gonderimi_reddedilirse(ortam):
    ortam.bulut.iki_adim = 8
    ortam.bulut.kod_gonderim = {"code": 70022, "tips": "too many"}
    assert ortam.calistir(cevaplar=[]) == 1
    assert "70022" in ortam.cikti() and "--baglanti" in ortam.cikti()
    assert ortam.bulut.say("verifyEmail") == 0


def test_kod_gonderimi_guvenlik_resmi_isterse(ortam):
    ortam.bulut.iki_adim = 8
    ortam.bulut.kod_captcha = True
    assert ortam.calistir(cevaplar=[CAPTCHA, KOD, "", ""]) == 0
    assert ortam.bulut.gonderilen_kod == 1 and ortam.bulut.resim_sayisi == 1
    assert ortam.gosterilen[0]["icerik"] == RESIM
    assert "güvenlik resmi" in ortam.cikti()
    assert ortam.kayitli_gizli()


def test_kod_gonderimi_guvenlik_resmi_tutmazsa(ortam):
    ortam.bulut.iki_adim = 8
    ortam.bulut.kod_captcha = True
    assert ortam.calistir(cevaplar=["yanlis"]) == 1
    cikti = ortam.cikti()
    assert "güvenlik resmi tutmadı" in cikti and "--baglanti" in cikti
    assert "3-5 kod sınırı" not in cikti   # gunluk sinirla karistirilmaz
    assert ortam.bulut.gonderilen_kod == 0
    assert os.listdir(tempfile.gettempdir()) == []


def test_sms_kodu(ortam):
    ortam.bulut.iki_adim = 4
    assert ortam.calistir(cevaplar=[KOD, "", ""]) == 0
    b = ortam.bulut
    assert b.say("sendPhoneTicket") == 1 and b.say("sendEmailTicket") == 0
    assert "SMS" in ortam.cikti()
    assert ortam.kayitli_gizli()


def test_kod_sonrasi_anahtar_basliksiz_gelirse_yedek_yol(ortam):
    # al-one'in yolu: Auth2/end ssecurity vermez, serviceLogin yeniden sorulur
    ortam.bulut.iki_adim = 8
    ortam.bulut.sonu = "alone"
    assert ortam.calistir(cevaplar=[KOD, "", ""]) == 0
    assert ortam.bulut.say("pass/serviceLoginAuth2") == 3  # 1 giris + 2 "end"
    assert ortam.bulut.say("account.xiaomi.com/pass/serviceLogin") >= 2
    assert ortam.kayitli_gizli()


def test_dogrulama_turu_taninmazsa(ortam, monkeypatch):
    monkeypatch.setattr(
        ortam.bulut, "_post_pass_serviceLoginAuth2",
        lambda i: _json_yanit({"notificationUrl": "/fe/baska/sayfa?a=1"}))
    assert ortam.calistir(cevaplar=[]) == 1
    assert "--baglanti" in ortam.cikti()


# --- baglantiyla (sifresiz) giris ---

def test_baglantiyla_giris(ortam):
    ortam.bulut.yoklama_bos = 2
    assert ortam.calistir(baglanti=True) == 0
    assert ortam.gizli_sorular == []           # sifre hic sorulmaz
    assert not any("e-posta" in s for s in ortam.sorular)
    baglanti = "https://account.xiaomi.com/longPolling/login?t=LP1"
    kare = "https://account.xiaomi.com/longPolling/qr?t=1"
    assert baglanti in ortam.cikti() and kare in ortam.cikti()
    assert ortam.gosterilen == [{"hedef": kare}]   # telefonla okutulan kare
    assert ortam.bulut.yoklama_sayisi == 3
    yoklama = [i for i in ortam.bulut.istekler if "/lp/s" in i["url"]][0]
    assert yoklama["zamanasimi"] == x.UZUN_YOKLAMA_SN
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}
    _sizinti_yok(ortam.cikti())


def test_baglanti_kare_kod_yoksa_ya_da_yabanci_adresteyse_baglanti_acilir(
        ortam, monkeypatch):
    baglanti = "https://account.xiaomi.com/longPolling/login?t=LP1"
    for kare in (None, "https://ornek.com/qr.png", "http://account.xiaomi.com/q"):
        ortam.gosterilen.clear()
        ortam.bulut.yoklama_sayisi = 0
        ortam.gizli.unlink(missing_ok=True)    # kayitli giris kalmasin
        monkeypatch.setattr(
            ortam.bulut, "_get_longPolling_loginUrl",
            lambda i, kare=kare: _json_yanit({
                "qr": kare, "loginUrl": baglanti,
                "lp": "https://c3.lp.account.xiaomi.com/lp/s?k=LP1",
                "timeout": 300}))
        assert ortam.calistir(baglanti=True) == 0
        assert ortam.gosterilen == [{"hedef": baglanti}]
        assert "ornek.com" not in ortam.cikti()


def test_baglanti_suresi_dolarsa(ortam):
    ortam.bulut.yoklama_bos = 10 ** 6
    assert ortam.calistir(baglanti=True) == 1
    assert "süre doldu" in ortam.cikti()
    assert "--baglanti" not in ortam.cikti()   # zaten o yoldayiz
    assert 50 < ortam.bulut.yoklama_sayisi < 100   # ~300 sn / 4 sn
    assert not ortam.gizli.exists()


def test_baglanti_yoklamasi_hata_donerse_bekleyip_surdurur(ortam):
    ortam.bulut.yoklama_durumu = 500
    assert ortam.calistir(baglanti=True) == 1
    assert ortam.beklemeler and set(ortam.beklemeler) == {2}


# --- cihaz listesi ve bolgeler ---

def test_bolgeler_sirayla_denenir_hata_veren_atlanir(ortam):
    b = ortam.bulut
    b.bozuk = {"de": 500, "ru": OSError("zaman aşımı"), "us": b"cozulemez"}
    b.evler = {"sg": [{"id": 77}]}
    b.ev_cihazlari = {("sg", 77): [TEMIZLEYICI]}
    assert ortam.calistir() == 0
    assert [bolge for bolge, yol in b.api_yollari
            if yol == "/v2/homeroom/gethome"] == list(x.BOLGELER)
    cikti = ortam.cikti()
    assert "de sunucusu: cevap alınamadı" in cikti and "HTTP 500" in cikti
    assert "sg sunucusu: 1 cihaz" in cikti
    assert "tw sunucusu: cihaz yok" in cikti
    assert ortam.taslak()["temizleyici_salon"]["adres"] == "192.0.2.43"


def test_plausible_bolgeler_once():
    assert x.BOLGELER[0] == "de"
    assert set(x.BOLGELER) == {"cn", "de", "us", "ru", "tw", "sg", "in", "i2"}


def test_tek_bolge_secilirse(ortam):
    assert ortam.calistir(bolgeler=("de",)) == 0
    assert {bolge for bolge, _ in ortam.bulut.api_yollari} == {"de"}


def test_hic_cihaz_yoksa(ortam):
    ortam.bulut.evler, ortam.bulut.ev_cihazlari = {}, {}
    assert ortam.calistir(cevaplar=[]) == 1
    assert "hiç cihaz bulamadım" in ortam.cikti()
    assert ortam.kayitli_gizli() == {}     # yalniz giris kaydi
    # ev cikmayan bolgede eski liste ucu da denendi
    assert ("de", "/home/device_list") in ortam.bulut.api_yollari


def test_hicbir_sunucu_cevap_vermezse(ortam):
    ortam.bulut.bozuk = {b: 401 for b in x.BOLGELER}
    assert ortam.calistir(cevaplar=[]) == 1
    assert "Hiçbir Xiaomi sunucusu" in ortam.cikti()
    assert "hiç cihaz bulamadım" not in ortam.cikti()


def test_sunucu_sifresiz_hata_donerse(ortam):
    ortam.bulut.bozuk = {b: b'{"code":3,"message":"auth err"}'
                         for b in x.BOLGELER}
    assert ortam.calistir(cevaplar=[]) == 1
    assert "kod 3" in ortam.cikti()


def test_paylasilan_ev_ve_eski_liste(ortam):
    b = ortam.bulut
    b.evler = {"de": None}
    b.paylasilan = {"de": [{"home_id": "2002", "home_owner": "42"}]}
    b.ev_cihazlari = {("de", 2002): [KAMERA]}
    b.eski_liste = {"sg": [TEMIZLEYICI, TEMIZLEYICI, "bozuk-kayit"]}
    assert ortam.calistir() == 0
    cikti = ortam.cikti()
    assert "Salon Kamera" in cikti and "sg sunucusu: 1 cihaz" in cikti
    istek = [i for i in b.istekler if "home_device_list" in i["url"]][0]
    assert istek["url"].startswith("https://de.api.io.mi.com/app/")
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}


def test_liste_ad_model_adres_gosterir_token_gostermez(ortam):
    ortam.bulut.ev_cihazlari[("de", 1001)].append(TERMOMETRE)
    ortam.calistir()
    cikti = ortam.cikti()
    assert "1. Xiaomi Smart Air Purifier Elite — zhimi.airp.meb1 — " \
           "192.0.2.43" in cikti
    assert "2. Salon Kamera — chuangmi.camera.061a03 — 192.0.2.3" in cikti
    assert "sürücü yok" in cikti
    assert "3. Süpürge — dreame.vacuum.x1 — adres yok" in cikti
    assert "4. Termometre" in cikti and "kaydedilemez" in cikti
    _sizinti_yok(cikti)


def test_yerel_cihaz_yoksa(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [SUPURGE, TERMOMETRE]}
    assert ortam.calistir(cevaplar=[]) == 1
    assert "yerel ağdan yönetilemiyor" in ortam.cikti()
    assert ortam.kayitli_gizli() == {}     # yalniz giris kaydi


# --- secim ---

def test_enter_yalniz_desteklenenleri_secer(ortam):
    ortam.calistir()
    assert "[Enter = 1]" in ortam.sorular[1]
    assert list(ortam.kayitli_gizli()) == ["miio_token_temizleyici_salon"]


def test_surucusu_olmayan_cihaz_secilirse_token_saklanir_kayit_basilmaz(ortam):
    assert ortam.calistir(cevaplar=["1, 2", ""]) == 0
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"],
        "miio_token_salon_kamera": KAMERA["token"]}
    assert list(ortam.taslak()) == ["temizleyici_salon"]
    assert "miio_token_salon_kamera" in ortam.cikti()
    assert "sürücü yok" in ortam.cikti()


def test_yalniz_surucusuz_cihaz_secilirse(ortam):
    assert ortam.calistir(cevaplar=["2"]) == 0
    assert ortam.kayitli_gizli() == {
        "miio_token_salon_kamera": KAMERA["token"]}
    assert "\n{" not in ortam.cikti()


def test_gecersiz_secim_yeniden_sorulur(ortam):
    assert ortam.calistir(cevaplar=["3", "elma", "1", ""]) == 0
    assert "Anlamadım" in ortam.cikti()
    assert ortam.kayitli_gizli()


def test_secimden_vazgecilirse(ortam):
    assert ortam.calistir(cevaplar=["h"]) == 1
    assert ortam.kayitli_gizli() == {}     # yalniz giris kaydi
    assert "değişmedi" in ortam.cikti()


def test_desteklenen_yoksa_enter_hicbir_sey_kaydetmez(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [KAMERA]}
    assert ortam.calistir(cevaplar=[""]) == 1
    assert "[Enter" not in ortam.sorular[1]
    assert ortam.kayitli_gizli() == {}     # yalniz giris kaydi


# --- kayit onerisi ---

def test_oda_xiaomi_odasindan_onerilir_ve_degistirilebilir(ortam):
    ortam.bulut.evler["de"][0]["roomlist"][0]["name"] = "Yatak Odası"
    assert ortam.calistir(cevaplar=["", ""]) == 0
    assert "[Enter = yatak]" in ortam.sorular[2]
    assert ortam.taslak()["temizleyici_yatak"]["oda"] == "yatak"
    assert "miio_token_temizleyici_yatak" in ortam.kayitli_gizli()


def test_oda_elle_yazilirsa(ortam):
    assert ortam.calistir(cevaplar=["", "Çalışma odası"]) == 0
    kayit = ortam.taslak()["temizleyici_calisma"]
    assert kayit["oda"] == "calisma"
    assert "kroki" not in kayit   # krokide cizili olmayan kimlik uydurulmaz
    assert kayit["ad"] == "Calisma hava temizleyici"


def test_iki_temizleyici_ayni_odada_cakismaz(ortam):
    ikinci = dict(TEMIZLEYICI, did="555009", localip="192.0.2.44",
                  token="e5" * 16, model="xiaomi.airp.meb1")
    ortam.bulut.ev_cihazlari = {("de", 1001): [TEMIZLEYICI, ikinci]}
    assert ortam.calistir(cevaplar=["", "", ""]) == 0
    taslak = ortam.taslak()
    assert taslak["temizleyici_salon"]["adres"] == "192.0.2.43"
    assert taslak["temizleyici_salon_2"]["adres"] == "192.0.2.44"
    assert taslak["temizleyici_salon_2"]["model"] == "xiaomi.airp.meb1"
    assert taslak["temizleyici_salon"]["kroki"] == "temizleyici_salon"
    assert "kroki" not in taslak["temizleyici_salon_2"]
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"],
        "miio_token_temizleyici_salon_2": "e5" * 16}
    surucu.olustur(taslak, ortam.kayitli_gizli())


def test_zaten_kayitliysa_yalniz_token_yenilenir(ortam):
    ortam.cihaz.write_text(json.dumps(
        {"hava": dict(KAYIT["temizleyici_salon"], token_adi="miio_token_x",
                      kroki="hava")}))
    ortam.gizli.write_text(json.dumps({"miio_token_x": "0f" * 16}))
    assert ortam.calistir() == 0
    assert ortam.kayitli_gizli() == {"miio_token_x": TEMIZLEYICI["token"]}
    assert "zaten kayıtlı" in ortam.cikti() and "\n{" not in ortam.cikti()


def test_adres_degismisse_ayni_kimlikle_guncel_kayit(ortam):
    ortam.cihaz.write_text(json.dumps({"temizleyici_salon": dict(
        KAYIT["temizleyici_salon"], adres="192.0.2.99", ad="Temizleyici")}))
    assert ortam.calistir() == 0
    taslak = ortam.taslak()
    assert list(taslak) == ["temizleyici_salon"]
    assert taslak["temizleyici_salon"]["adres"] == "192.0.2.43"
    assert taslak["temizleyici_salon"]["ad"] == "Temizleyici"  # elle ad kalir
    assert "değişmiş" in ortam.cikti()


def test_ayni_kimlikte_baska_cihaz_varsa_ustune_yazdirmaz(ortam):
    ortam.cihaz.write_text(json.dumps({"temizleyici_salon": {
        "ad": "x", "oda": "salon", "tur": "diger", "surucu": "wiz",
        "adres": "192.0.2.50"}}))
    assert ortam.calistir() == 0
    assert list(ortam.taslak()) == ["temizleyici_salon_2"]


# --- gizli.json ---

def test_var_olan_gizli_degerler_korunur_ve_yedeklenir(ortam):
    eski = {"hue_anahtar": "HUE-gizli", "ntfy_konu": "konu"}
    ortam.gizli.write_text(json.dumps(eski))
    os.chmod(ortam.gizli, 0o644)
    assert ortam.calistir() == 0
    assert ortam.kayitli_gizli() == dict(
        eski, miio_token_temizleyici_salon=TEMIZLEYICI["token"])
    assert stat.S_IMODE(os.stat(ortam.gizli).st_mode) == 0o600
    klasor = ortam.gizli.parent / "gizli-yedek"
    yedekler = sorted(klasor.glob("gizli-*.json"))
    assert len(yedekler) == 1
    yedek = json.loads(yedekler[0].read_text())
    yedek.pop(x.OTURUM_ANAHTARI)        # giris, yedekten once kaydedilir
    assert yedek == eski
    assert stat.S_IMODE(os.stat(yedekler[0]).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(klasor).st_mode) == 0o700
    # klasor kendini git'ten saklar: depo .gitignore'u bu adi bilmiyor
    assert (klasor / ".gitignore").read_text() == "*\n"
    assert "gizli-yedek" in ortam.cikti()
    assert "HUE-gizli" not in ortam.cikti()


def test_ilk_kez_yaziliyorsa_yedek_yok(ortam):
    assert ortam.calistir() == 0
    assert not (ortam.gizli.parent / "gizli-yedek").exists()
    assert "yedek" not in ortam.cikti()


def test_yedekler_ezilmez_ve_budanir(tmp_path):
    hedef = tmp_path / "gizli.json"
    for n in range(x.YEDEK_SAYISI + 3):
        hedef.write_text(json.dumps({"surum": n}))
        x.gizli_guncelle({"a": "1"}, hedef, simdi=lambda: SIMDI + n // 2)
    yedekler = sorted((tmp_path / "gizli-yedek").glob("gizli-*.json"))
    assert len(yedekler) == x.YEDEK_SAYISI
    surumler = [json.loads(y.read_text())["surum"] for y in yedekler]
    assert len(set(surumler)) == x.YEDEK_SAYISI   # ayni saniyede ezilmedi
    assert x.YEDEK_SAYISI + 2 in surumler         # en yenisi duruyor


def test_gizli_sembolik_bagsa_hedef_guncellenir(ortam, tmp_path):
    asil = tmp_path / "asil"
    asil.mkdir()
    (asil / "gizli.json").write_text(json.dumps({"ntfy_konu": "k"}))
    ortam.gizli.symlink_to(asil / "gizli.json")
    assert ortam.calistir() == 0
    assert ortam.gizli.is_symlink()
    assert ortam.kayitli_gizli() == {
        "ntfy_konu": "k",
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}
    assert (asil / "gizli-yedek").is_dir()


@pytest.mark.parametrize("hangi", ["gizli", "cihaz"])
def test_bozuk_dosya_giristen_once_durdurur(ortam, hangi):
    getattr(ortam, hangi).write_text("{bozuk json")
    assert ortam.calistir(cevaplar=[]) == 1
    assert ortam.bulut.istekler == [] and ortam.gizli_sorular == []
    assert "bozuk" in ortam.cikti()


def test_klasore_yazilamiyorsa_giristen_once_durur(ortam, monkeypatch):
    monkeypatch.setattr(x.os, "access", lambda yol, kip: False)
    assert ortam.calistir(cevaplar=[]) == 1
    assert ortam.bulut.istekler == [] and ortam.gizli_sorular == []


def test_token_kaydedilemezse(ortam, monkeypatch):
    def yazilamaz(*a, **k):
        raise PermissionError("salt okunur: " + TEMIZLEYICI["token"])
    monkeypatch.setattr(x, "gizli_guncelle", yazilamaz)
    assert ortam.calistir() == 1
    cikti = ortam.cikti()
    assert "yazamadım" in cikti and "\n{" not in cikti
    _sizinti_yok(cikti)


# --- sizinti: sirlar hicbir ciktiya girmez ---

@pytest.mark.parametrize("senaryo", ["basarili", "captcha", "kod", "baglanti",
                                     "yanlis_sifre", "cihaz_yok"])
def test_sirlar_ciktiya_loga_sorulara_girmez(ortam, capsys, caplog, senaryo):
    caplog.set_level(logging.DEBUG)
    b = ortam.bulut
    b.ev_cihazlari[("de", 1001)].append(TERMOMETRE)
    secenek, cevaplar, sifre = {}, ["1,2", ""], SIFRE
    if senaryo == "captcha":
        b.captcha, cevaplar = True, [CAPTCHA, "1,2", ""]
    elif senaryo == "kod":
        b.iki_adim, cevaplar = 8, [KOD, "1,2", ""]
    elif senaryo == "baglanti":
        secenek = {"baglanti": True}
    elif senaryo == "yanlis_sifre":
        sifre = SIFRE + "x"
    elif senaryo == "cihaz_yok":
        b.evler, cevaplar = {}, []
    ortam.calistir(cevaplar=cevaplar, sifre=sifre, **secenek)
    yakalanan = capsys.readouterr()
    _sizinti_yok(ortam.cikti(), yakalanan.out, yakalanan.err, caplog.text,
                 " ".join(ortam.sorular), " ".join(ortam.gizli_sorular),
                 " ".join(k["hedef"] for k in ortam.gosterilen))
    assert SIFRE + "x" not in ortam.cikti()


def test_sunucu_sirlari_yankilarsa_maskelenir(ortam, monkeypatch):
    # Beklenmeyen bir hata metni sir tasisa bile ekrana yildizli gider.
    def patlar(oturum, giris, bolgeler, yaz, *a, **k):
        raise RuntimeError("beklenmeyen: %s %s %s %s" % (
            giris.ssecurity, giris.servis_token, SIFRE, OZET))
    monkeypatch.setattr(x, "cihazlari_topla", patlar)
    assert ortam.calistir(cevaplar=[]) == 1
    cikti = ortam.cikti()
    assert "RuntimeError" in cikti and "***" in cikti
    _sizinti_yok(cikti)


def test_istisnalar_sir_tasimaz(ortam):
    b = ortam.bulut
    for hazirla, beklenen in [
            (lambda: None, None),
            (lambda: setattr(b, "konum", "https://example.com/x"),
             x.BulutHatasi)]:
        hazirla()
        try:
            x.sifreyle_gir(b, EPOSTA, SIFRE, lambda s: "", lambda s: None,
                           lambda h: None)
        except x.BulutHatasi as hata:
            assert beklenen is not None
            _sizinti_yok(str(hata), repr(hata))
    with pytest.raises(x.YanlisSifre) as hata:
        x.sifreyle_gir(SahteBulut(), EPOSTA, "baska-sifre-777",
                       lambda s: "", lambda s: None, lambda h: None)
    assert "baska-sifre-777" not in str(hata.value)
    assert hashlib.md5(b"baska-sifre-777").hexdigest().upper() not in str(
        hata.value)


def test_yarida_kesilirse(ortam):
    def kes(soru):
        raise KeyboardInterrupt()
    assert x.calistir(
        gizli_dosya=ortam.gizli, cihaz_dosya=ortam.cihaz, oturum=ortam.bulut,
        sor=kes, gizli_sor=kes, yaz=ortam.satirlar.append) == 1
    assert "kesildi" in ortam.cikti()


# --- gercek Oturum: urllib'e inen tek metot (_ac) sahte ---

def _basliklar(*ciftler):
    mesaj = email.message.Message()
    for ad, deger in ciftler:
        mesaj[ad] = deger
    return mesaj


def test_oturum_cerezleri_alan_adina_gore_tasir(monkeypatch):
    oturum = x.Oturum()
    gelen = []

    def ac(istek, zamanasimi):
        gelen.append(istek)
        if "serviceLogin" in istek.full_url:
            return 200, _basliklar(
                ("Set-Cookie", "ick=ICK1; Path=/; Secure"),
                ("Set-Cookie", "pass=P1; Domain=.xiaomi.com; Path=/")), b"{}"
        return 302, _basliklar(("Location", "https://sts.api.io.mi.com/x"),
                               ("Extension-Pragma", "{}")), b""

    monkeypatch.setattr(oturum, "_ac", ac)
    oturum.cerez_koy("deviceId", "abcdef", "xiaomi.com")
    oturum.cerez_koy("deviceId", "abcdef", "mi.com")
    y = oturum.istek("GET", "https://account.xiaomi.com/pass/serviceLogin",
                     sorgu={"sid": "xiaomiio", "_json": "true"},
                     cerezler={"userId": "kisi@example.com"})
    assert y.durum == 200 and y.json() == {}
    assert gelen[0].full_url == ("https://account.xiaomi.com/pass/"
                                 "serviceLogin?sid=xiaomiio&_json=true")
    assert gelen[0].get_header("Cookie") == (
        "deviceId=abcdef; userId=kisi@example.com")
    assert oturum.cerez("ick") == "ICK1" and oturum.cerez("yok") is None

    y = oturum.istek("POST", "https://account.xiaomi.com/pass/x",
                     form={"hash": "H", "user": "a b"})
    assert y.durum == 302   # yonlendirme izlenmez, oldugu gibi doner
    assert y.basliklar["location"] == "https://sts.api.io.mi.com/x"
    assert y.basliklar["extension-pragma"] == "{}"
    assert gelen[1].data == b"hash=H&user=a+b"
    assert gelen[1].get_method() == "POST"
    cerez = gelen[1].get_header("Cookie")
    assert "ick=ICK1" in cerez and "pass=P1" in cerez
    assert "userId" not in cerez   # istege ozel cerez kavanoza girmez

    # hesap sunucusunun cerezleri bolge sunucusuna gitmez
    oturum.istek("POST", "https://de.api.io.mi.com/app/x", form={})
    cerez = gelen[2].get_header("Cookie")
    assert cerez == "deviceId=abcdef"


def test_oturum_ayni_adli_cerezde_istenen_alani_yegler(monkeypatch):
    oturum = x.Oturum()
    yanitlar = {
        "account.xiaomi.com": "serviceToken=HESAP; Path=/",
        "sts.api.io.mi.com": "serviceToken=STS; Path=/"}

    def ac(istek, zamanasimi):
        return 200, _basliklar(("Set-Cookie", yanitlar[istek.host])), b""

    monkeypatch.setattr(oturum, "_ac", ac)
    oturum.istek("GET", "https://account.xiaomi.com/a")
    oturum.istek("GET", "https://sts.api.io.mi.com/sts")
    assert oturum.cerez("serviceToken", "sts.api.io.mi.com") == "STS"
    assert oturum.cerez("serviceToken", "account.xiaomi.com") == "HESAP"
    assert oturum.cerez("serviceToken") in ("STS", "HESAP")
    assert oturum.cerez("yok", "sts.api.io.mi.com") is None


def test_oturum_xiaomi_disina_cikmaz(monkeypatch):
    oturum = x.Oturum()
    monkeypatch.setattr(oturum, "_ac", lambda *a: pytest.fail("aga cikti"))
    for url in ("https://example.com/", "http://account.xiaomi.com/"):
        with pytest.raises(x.BulutHatasi):
            oturum.istek("GET", url)


def test_oturum_yonlendirme_izlemez():
    assert x._YonlendirmeYok().redirect_request(
        None, None, 302, "Found", {}, "https://example.com/") is None


def test_oturum_ag_hatalari_adres_ve_govde_tasimaz(monkeypatch):
    oturum = x.Oturum()
    istek = x.urllib.request.Request(
        "https://account.xiaomi.com/pass/x?gizli=SORGU-SIRRI",
        data=b"hash=FORM-SIRRI")

    def zaman_asimi(*a, **k):
        raise urllib.error.URLError(TimeoutError("timed out"))
    monkeypatch.setattr(oturum._acici, "open", zaman_asimi)
    with pytest.raises(TimeoutError) as hata:
        oturum._ac(istek, 1)
    assert "SIRRI" not in str(hata.value)

    def kopuk(*a, **k):
        raise urllib.error.URLError(ConnectionRefusedError(61, "refused"))
    monkeypatch.setattr(oturum._acici, "open", kopuk)
    with pytest.raises(OSError) as hata:
        oturum._ac(istek, 1)
    assert "SIRRI" not in str(hata.value)
    assert "ConnectionRefusedError" in str(hata.value)

    def hata_yaniti(*a, **k):
        raise urllib.error.HTTPError(
            istek.full_url, 403, "Forbidden", _basliklar(("X-A", "1")), None)
    monkeypatch.setattr(oturum._acici, "open", hata_yaniti)
    kod, basliklar, govde = oturum._ac(istek, 1)
    assert (kod, basliklar["X-A"], govde) == (403, "1", b"")


def test_oturum_basarili_yaniti_okur_ve_kapatir(monkeypatch):
    oturum = x.Oturum(zamanasimi=7)
    olaylar = []

    class SahteYanit:
        status = 200
        headers = _basliklar(("Set-Cookie", "ick=I1; Path=/"))

        def read(self, boy):
            olaylar.append(("oku", boy))
            return b'&&&START&&&{"a": 1}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            olaylar.append(("kapat",))

    def ac(istek, timeout):
        olaylar.append(("ac", istek.full_url, timeout))
        return SahteYanit()

    monkeypatch.setattr(oturum._acici, "open", ac)
    y = oturum.istek("GET", "https://account.xiaomi.com/pass/a")
    assert y.durum == 200 and y.json() == {"a": 1}
    assert oturum.cerez("ick") == "I1"
    assert olaylar == [("ac", "https://account.xiaomi.com/pass/a", 7),
                       ("oku", x.GOVDE_SINIRI), ("kapat",)]


def test_izle_yonlendirme_siniri():
    class Dongu:
        def istek(self, yontem, url, **k):
            return x.Yanit(302, {"Location": "/pass/yine"}, b"")
    with pytest.raises(x.BulutHatasi, match="yönlendirme"):
        x._izle(Dongu(), "https://account.xiaomi.com/pass/a", {})


# --- komut satiri ---

class _Ucbirim:
    def __init__(self, tty):
        self._tty = tty

    def isatty(self):
        return self._tty


def test_ucbirim_degilse_calismaz(monkeypatch, capsys):
    monkeypatch.setattr(x.sys, "stdin", _Ucbirim(False))
    monkeypatch.setattr(x, "calistir", lambda **k: pytest.fail("calisti"))
    assert x.main([]) == 2
    assert "terminal" in capsys.readouterr().out


@pytest.mark.parametrize("secenek", ["--sifre", "--parola", "--password",
                                     "-p", "--kullanici", "--eposta", "-u"])
def test_sifre_komut_satirindan_verilemez(monkeypatch, capsys, secenek):
    monkeypatch.setattr(x.sys, "stdin", _Ucbirim(True))
    monkeypatch.setattr(x, "calistir", lambda **k: pytest.fail("calisti"))
    with pytest.raises(SystemExit):
        x.main([secenek, "deger"])
    assert "deger" not in capsys.readouterr().out


def test_main_secenekleri_aktarir(monkeypatch):
    monkeypatch.setattr(x.sys, "stdin", _Ucbirim(True))
    cagrilar = []
    monkeypatch.setattr(x, "calistir", lambda **k: cagrilar.append(k) or 0)
    assert x.main([]) == 0
    assert x.main(["--baglanti", "--bolge", "sg"]) == 0
    tani = [c.pop("tani_dosya") for c in cagrilar]
    assert all(t.name == "xiaomi_cihazlar.json" for t in tani)
    assert cagrilar == [{"baglanti": False, "bolgeler": None},
                        {"baglanti": True, "bolgeler": ("sg",)}]


def test_goster_dosyayi_ve_baglantiyi_acar(monkeypatch, tmp_path):
    acilan = []
    monkeypatch.setattr(x.webbrowser, "open", acilan.append)
    dosya = tmp_path / "resim.jpg"
    dosya.write_bytes(b"x")
    x._goster(str(dosya))
    x._goster("https://account.xiaomi.com/a")
    assert acilan == [dosya.as_uri(), "https://account.xiaomi.com/a"]

    def acamaz(hedef):
        raise RuntimeError("tarayici yok")
    monkeypatch.setattr(x.webbrowser, "open", acamaz)
    x._goster(str(dosya))   # sessizce gecer


# --- TLS: kok sertifikalar (python.org macOS kurulumunda Python'unki bos) ---

def _yollar(cafile=None, capath=None):
    from collections import namedtuple
    Y = namedtuple("Y", "cafile capath")
    return Y(cafile, capath)


def test_tls_baglami_dogrulamayi_hic_kapatmaz(tmp_path):
    import ssl
    for baglam in (
            x.tls_baglami(_yollar(cafile="/var/kok.pem")),
            x.tls_baglami(_yollar(), var_mi=lambda yol: False,
                          certifi_yolu="")):
        assert baglam.verify_mode == ssl.CERT_REQUIRED
        assert baglam.check_hostname is True


def test_tls_baglami_python_kokleri_bossa_sistem_dosyasini_yukler(
        monkeypatch):
    yuklenen = []
    gercek = x.ssl.create_default_context

    def sahte(cafile=None, **k):
        yuklenen.append(cafile)
        return gercek()
    monkeypatch.setattr(x.ssl, "create_default_context", sahte)
    # Python'un kendi yolu calisiyorsa dokunulmaz
    x.tls_baglami(_yollar(capath="/etc/ssl/certs"))
    # yoksa: ilk var olan sistem dosyasi
    x.tls_baglami(_yollar(),
                  var_mi=lambda yol: yol == x.SISTEM_KOK_SERTIFIKALARI[1])
    # sistem dosyasi da yoksa certifi
    x.tls_baglami(_yollar(), var_mi=lambda yol: yol == "/c/cacert.pem",
                  certifi_yolu="/c/cacert.pem")
    assert yuklenen == [None, x.SISTEM_KOK_SERTIFIKALARI[1], "/c/cacert.pem"]


# --- kayitli giris: yeniden sifre/kod istenmez ---

def test_giris_kaydedilir_ve_ikinci_calistirmada_sifre_sorulmaz(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [KAMERA]}     # token yazilmaz
    assert ortam.calistir(cevaplar=[""]) == 1
    kayit_ = ortam.kayitli_oturum()
    assert kayit_["ssecurity"] == SSEC
    assert kayit_["servis_token"] == SERVIS_TOKEN
    assert kayit_["pass_token"] == PASS_TOKEN      # kamera koprusu icin
    assert x.oturum_oku(ortam.gizli).pass_token == PASS_TOKEN
    assert stat.S_IMODE(os.stat(ortam.gizli).st_mode) == 0o600
    _sizinti_yok(ortam.cikti())
    # ikinci calistirma: e-posta/sifre sorulmaz, giris ucuna gidilmez
    ortam.sorular.clear(), ortam.gizli_sorular.clear()
    ortam.bulut.istekler.clear()
    ortam.bulut.ev_cihazlari = {("de", 1001): [TEMIZLEYICI]}
    assert ortam.calistir(cevaplar=["", ""]) == 0
    assert ortam.gizli_sorular == []
    assert not any("e-posta" in s for s in ortam.sorular)
    assert not any("serviceLogin" in i["url"] for i in ortam.bulut.istekler)
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}
    _sizinti_yok(ortam.cikti())


def test_kayitli_giris_gecmiyorsa_yeniden_giris_yapilir(ortam):
    ortam.gizli.write_text(json.dumps({x.OTURUM_ANAHTARI: {
        "kullanici_no": "1", "ssecurity": "x", "servis_token": "y",
        "ajan": "z"}}))
    assert x.oturum_oku(ortam.gizli) is not None
    ortam.gizli.write_text(json.dumps({x.OTURUM_ANAHTARI: {"ssecurity": 1}}))
    assert x.oturum_oku(ortam.gizli) is None     # eksik kayit yok sayilir
    assert ortam.calistir() == 0                 # normal giris
    assert ortam.gizli_sorular != []


def test_tani_dosyasinda_sir_yok(ortam, tmp_path):
    cihazlar = [{"ad": "T", "model": "m", "adres": "", "mac": "aa:bb",
                 "did": "1", "bolge": "de", "oda": None, "cevrimici": True,
                 "token": TEMIZLEYICI["token"], "alanlar": ["did", "token"]},
                {"ad": "K", "model": "k", "adres": "1.2.3.4", "did": "2",
                 "bolge": "de", "oda": "Salon", "token": "kisa"}]
    dosya = tmp_path / "alt" / "tani.json"
    x.tani_yaz(cihazlar, dosya)
    metin = dosya.read_text()
    assert TEMIZLEYICI["token"] not in metin and "kisa" not in metin
    ozet = json.loads(metin)
    assert ozet[0]["token"] == "var" and ozet[0]["alanlar"] == ["did", "token"]
    assert ozet[1]["token"].startswith("biçimi farklı (4")
    assert x.token_durumu(None) == "yok"


def test_ayni_cihaz_birden_cok_bolgede_bir_kez_listelenir(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [TEMIZLEYICI],
                                ("sg", 1001): [TEMIZLEYICI]}
    assert ortam.calistir(cevaplar=["", ""]) == 0
    assert ortam.cikti().count("  1. ") == 1 and "  2. " not in ortam.cikti()
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"]}


# --- robot supurge (ev/suruculer/dreame.py tablosundaki modeller) ---

DESTEKLI_SUPURGE = {"did": "555009", "name": "Robot", "token": "e5" * 16,
                    "model": "dreame.vacuum.r2228o", "localip": "192.0.2.60"}
TABLOSUZ_SUPURGE = dict(DESTEKLI_SUPURGE, did="555010", token="f6" * 16,
                        model="dreame.vacuum.r9309a", localip="192.0.2.61")


def test_destekli_supurge_varsayilan_secilir_ve_kaydi_basilir(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [KAMERA, DESTEKLI_SUPURGE]}
    assert ortam.calistir(cevaplar=["", "Koridor"]) == 0
    cikti = ortam.cikti()
    assert ("2. Robot — dreame.vacuum.r2228o — 192.0.2.60  ← bu araçla "
            "bağlanabilir (robot süpürge — L10s Ultra)") in cikti
    assert "[Enter = 2]" in ortam.sorular[1]
    assert "'Robot' hangi odada?" in ortam.sorular[2]
    assert ortam.kayitli_gizli() == {
        "miio_token_supurge": DESTEKLI_SUPURGE["token"]}
    assert ortam.taslak() == {"supurge": {
        "ad": "Süpürge", "takma_adlar": [], "oda": "koridor",
        "tur": "supurge", "surucu": "dreame", "adres": "192.0.2.60",
        "model": "dreame.vacuum.r2228o", "token_adi": "miio_token_supurge"}}
    assert "Listede robot süpürge yok" not in cikti
    assert DESTEKLI_SUPURGE["token"] not in cikti
    _sizinti_yok(cikti)
    # basilan kayit surucunun kabul ettigi kayit
    nesneler = surucu.olustur(ortam.taslak(), ortam.kayitli_gizli())
    assert type(nesneler["supurge"]).__name__ == "DreameSupurge"


def test_supurge_ve_temizleyici_birlikte(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [TEMIZLEYICI,
                                               DESTEKLI_SUPURGE]}
    assert ortam.calistir(cevaplar=["", "", ""]) == 0
    assert "[Enter = 1,2]" in ortam.sorular[1]
    taslak = ortam.taslak()
    assert sorted(taslak) == ["supurge", "temizleyici_salon"]
    assert taslak["temizleyici_salon"]["surucu"] == "miio"
    assert "kroki" not in taslak["supurge"]
    assert ortam.kayitli_gizli() == {
        "miio_token_temizleyici_salon": TEMIZLEYICI["token"],
        "miio_token_supurge": DESTEKLI_SUPURGE["token"]}


def test_supurge_zaten_kayitliysa_yalniz_token_yenilenir(ortam):
    ortam.cihaz.write_text(json.dumps({"robot_supurge": {
        "ad": "Robot süpürge", "takma_adlar": [], "oda": "koridor",
        "tur": "supurge", "surucu": "dreame", "adres": "192.0.2.60",
        "model": "dreame.vacuum.r2228o", "token_adi": "miio_token_rs"}}))
    ortam.bulut.ev_cihazlari = {("de", 1001): [DESTEKLI_SUPURGE]}
    assert ortam.calistir() == 0
    assert ortam.kayitli_gizli() == {
        "miio_token_rs": DESTEKLI_SUPURGE["token"]}
    assert "zaten kayıtlı" in ortam.cikti() and "\n{" not in ortam.cikti()


def test_supurge_kimligi_baska_cihazdaysa_ustune_yazdirmaz(ortam):
    ortam.cihaz.write_text(json.dumps({"supurge": {
        "ad": "Eski", "surucu": "smartthings", "tur": "supurge"}}))
    ortam.bulut.ev_cihazlari = {("de", 1001): [DESTEKLI_SUPURGE]}
    assert ortam.calistir() == 0
    assert list(ortam.taslak()) == ["supurge_2"]
    assert list(ortam.kayitli_gizli()) == ["miio_token_supurge_2"]


def test_tabloda_olmayan_dreame_supurge_varsayilan_secilmez(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [TEMIZLEYICI,
                                               TABLOSUZ_SUPURGE]}
    assert ortam.calistir() == 0
    cikti = ortam.cikti()
    assert "Dreame süpürge, ama bu model için sürücü yok" in cikti
    assert "[Enter = 1]" in ortam.sorular[1]
    assert list(ortam.kayitli_gizli()) == ["miio_token_temizleyici_salon"]


def test_tabloda_olmayan_dreame_supurge_secilirse_token_saklanir(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [TABLOSUZ_SUPURGE]}
    assert ortam.calistir(cevaplar=["1"]) == 0
    cikti = ortam.cikti()
    assert ortam.kayitli_gizli() == {
        "miio_token_robot": TABLOSUZ_SUPURGE["token"]}
    assert "dreame.vacuum.r9309a" in cikti and "dreame.py" in cikti
    assert "\n{" not in cikti                  # kayit basilmaz
    assert TABLOSUZ_SUPURGE["token"] not in cikti


def test_listede_supurge_yoksa_dreamehome_notu(ortam):
    ortam.bulut.ev_cihazlari = {("de", 1001): [TEMIZLEYICI, KAMERA]}
    assert ortam.calistir() == 0
    assert "Listede robot süpürge yok" in ortam.cikti()
    assert "Dreamehome" in ortam.cikti()


def test_destek_yalniz_tam_model_adiyla():
    assert x._destek("zhimi.airp.meb1")["surucu"] == "miio"
    assert x._destek("dreame.vacuum.r2228o") == {
        "surucu": "dreame", "tur": "supurge",
        "urun": "robot süpürge — L10s Ultra"}
    for model in ("dreame.vacuum.x1", "dreame.vacuum.mc1808",
                  "dreame.vacuum.r2228", "roborock.vacuum.s5", ""):
        assert x._destek(model) is None
