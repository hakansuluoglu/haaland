"""Dreamehome bulut tasimasi + dreame surucusunun bulut yolu — sahte
bulut, gercek ag YOK, gercek ev/gizli.json'a dokunulmaz.

Lisans notu: test_birlestir_kaynaktaki_ornekler'deki girdiler ve beklenen
metinler Brandawg93/dreame-vacuum-client'in test_dreame_vacuum.py
dosyasindan alindi (MIT, "Copyright (c) 2026 Brandon McFarlin"); o kisim
MIT kosullarina tabidir. Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md
(depo koku)."""
import base64
import hashlib
import http.client
import json
import os
import ssl
import stat
import time
import urllib.error
import urllib.request

import pytest

from ev import kayit, panel_bilgi, surucu
from ev.suruculer import dreame, dreamehome, miio
from ev.tests import dreame_sahte as sahte
from ev.tests.dreame_sahte import (CIHAZ_NO, EPOSTA, ERISIM, KOD,
                                   KOD_ANAHTARI, MODEL, PAROLA, SIRLAR,
                                   YENILEME)

GERCEK_ACICI = dreamehome._acici        # yalitim fixture'i bunu kapatir

CIHAZ = {"ad": "Süpürge", "oda": "mutfak", "tur": "supurge",
         "surucu": "dreame", "baglanti": "dreamehome", "model": MODEL,
         "takma_adlar": []}


def _oturum(bitis_sn=7200, **ek):
    return dict({"erisim": ERISIM, "yenileme": YENILEME,
                 "bitis": int(time.time() + bitis_sn), "kullanici_no": "U1",
                 "bolge": "eu", "ulke": "TR", "dil": "tr",
                 "kiraci": "000000", "an": 1}, **ek)


@pytest.fixture(autouse=True)
def yalitim(monkeypatch, tmp_path):
    """Gercek ag ve gercek gizli.json YASAK: surucu yenilenen oturumu
    kayit.GIZLI_DOSYA'ya yazar; burada o yol gecici klasore sabitlenir."""
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr(dreamehome, "_acici", patla)
    gercek = kayit.GIZLI_DOSYA
    gercek_hali = (gercek.stat().st_mtime_ns if gercek.exists() else None)
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", tmp_path / "gizli.json")
    yield
    assert (gercek.stat().st_mtime_ns if gercek.exists() else None) \
        == gercek_hali, "test gercek ev/gizli.json'a dokundu"


@pytest.fixture
def bulut(monkeypatch):
    b = sahte.SahteBulut()
    monkeypatch.setattr(dreamehome, "http_istek", b)
    return b


@pytest.fixture
def gizli(tmp_path):
    """Bellekteki gizli sozlugu + ayni icerikle gecici gizli.json."""
    icerik = {"hue_anahtar": "baska-bir-sir", "dreame_oturum": _oturum()}
    kayit.GIZLI_DOSYA.write_text(json.dumps(icerik), encoding="utf-8")
    return icerik


def _surucu(gizli, **ek):
    return dreame.DreameSupurge(dict(CIHAZ, **ek), gizli)


def _dosyadaki_oturum():
    return json.loads(kayit.GIZLI_DOSYA.read_text())["dreame_oturum"]


# --- ozet, imza, basliklar: bilinen cevaplar ---
# Gercek uygulamadan yakalanmis bir vektor YOK (kaynaklarda da yok).
# Beklenen metinler kuraldan (Tasshack _spliced / Brandawg93 _splice) ELLE
# turetildi; ozetler o metinlerin MD5'i. Brandawg93'un kendi birim
# testlerindeki ornekler ayrica: test_birlestir_kaynaktaki_ornekler.

def test_sifre_ozeti_bilinen_cevap():
    assert dreamehome.sifre_ozeti("hunter2") == \
        "896f62a2c27e7e4de690def77a795d22"
    assert dreamehome.sifre_ozeti("hunter2") == hashlib.md5(
        b"hunter2RAylYC%fmSKp7%Tq").hexdigest()


OKUMA_GOVDESI = {"did": "111", "id": 7, "data": {
    "did": "111", "id": 7, "method": "get_properties",
    "params": [{"did": "111", "siid": 2, "piid": 1}]}}
EYLEM_GOVDESI = {"did": "111", "id": 7, "data": {
    "did": "111", "id": 7, "method": "action",
    "params": {"did": "111", "siid": 2, "aiid": 1, "in": []}}}


def test_birlestir_okuma_govdesi():
    # ic liste (params) ATLANIR; ic metinler JSON tirnakli, ust duz
    assert dreamehome.birlestir(OKUMA_GOVDESI) == \
        'data=[did="111"&id=7&method="get_properties"]&did=111&id=7'
    assert dreamehome.imza(OKUMA_GOVDESI, 1700000000000) == \
        "63601c2944941f4a96754a913925d9cd"


def test_birlestir_eylem_govdesi():
    # ic sozluk (params) ad=[…] olur; onun icindeki liste (in) atlanir
    assert dreamehome.birlestir(EYLEM_GOVDESI) == (
        'data=[did="111"&id=7&method="action"'
        '&params=[aiid=1&did="111"&siid=2]]&did=111&id=7')
    assert dreamehome.imza(EYLEM_GOVDESI, 1700000000000) == \
        "0121ecab7ef9277ec81798907dec0960"


def test_birlestir_ozel_degerler():
    assert dreamehome.birlestir(
        {"b": True, "a": None, "l": [2, {"z": 1, "y": "ş"}], "s": {},
         "n": 1.5}) == 'a=null&b=true&l=[2,{"y":"ş","z":1}]&n=1.5&s=]'


def test_kod_istegi_imzasi_bilinen_cevap():
    # dreame-mocker make_request_sign: "email=…&lang=…" + ms + anahtar
    assert dreamehome.imza({"email": "a@example.com", "lang": "en"},
                           "1700000000000") == hashlib.md5(
        b"email=a@example.com&lang=en1700000000000EETjszu*XI5znHsI"
    ).hexdigest() == "183b022583732ed7ad5e5927a6588ffe"


def test_imzala_sign_ve_timestamp_ekler():
    imzali = dreamehome.imzala({"did": "123"}, simdi=lambda: 1700000000.5)
    assert imzali["timestamp"] == 1700000000500
    assert imzali["sign"] == hashlib.md5(
        b"did=1231700000000500EETjszu*XI5znHsI").hexdigest()
    assert imzali["did"] == "123"


def test_rlc_basligi():
    from cryptography.hazmat.primitives.ciphers import (
        Cipher, algorithms, modes)
    deger = dreamehome.rlc_basligi("eu", "en", "TR")
    assert deger == "bgP5jPPnHT1f4AADXDeLSA=="
    coz = Cipher(algorithms.AES(b"EETjszu*XI5znHsI"), modes.ECB()).decryptor()
    acik = coz.update(base64.b64decode(deger)) + coz.finalize()
    assert acik == b"eu|en|TR" + bytes([8]) * 8


@pytest.mark.parametrize("url", [
    "http://eu.iot.dreame.tech:13267/x",
    "https://eu.iot.dreame.tech/x",
    "https://eu.iot.dreame.tech:443/x",
    "https://eu.iot.dreame.tech.kotu.example:13267/x",
    "https://kotu.example:13267/x",
    "https://xx.iot.dreame.tech:13267/x",
    "https://a.eu.iot.dreame.tech:13267/x"])
def test_adres_denetle_yabanci_adresi_reddeder(url):
    with pytest.raises(dreamehome.BulutHatasi, match="beklenmeyen adres"):
        dreamehome.adres_denetle(url)


def test_adres_denetle_bolge_sunuculari():
    for bolge in dreamehome.BOLGELER:
        dreamehome.adres_denetle("https://%s.iot.dreame.tech:13267/a"
                                 % bolge)


# --- giris ---

def test_sifreyle_giris_istegi_ve_oturum(bulut):
    oturum = dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu",
                                     simdi=lambda: 1000.0)
    istek, = bulut.istekler
    assert istek["ana"] == "eu.iot.dreame.tech"
    assert istek["yol"] == "/dreame-auth/oauth/token"
    # Brandawg93 istemcisiyle bire bir: uc alan, bu sirayla; basliklarda
    # Dreame-Rlc var (giristen once aracin verdigi dil / ulke), Dreame-Auth
    # yok.
    assert istek["govde"] == urllib.parse.urlencode([
        ("grant_type", "password"), ("username", EPOSTA),
        ("password", sahte.PAROLA_OZETI)]).encode()
    assert PAROLA.encode() not in istek["govde"]      # ham sifre gitmez
    assert istek["basliklar"] == {
        "Authorization": "Basic " + dreamehome.UYGULAMA_KIMLIGI,
        "Tenant-Id": "000000", "Dreame-Meta": "cv=i_829",
        "Dreame-Rlc": dreamehome.rlc_basligi("eu", "en", "TR"),
        "User-Agent": dreamehome.AJAN,
        "Content-Type": "application/x-www-form-urlencoded"}
    assert oturum == {
        "erisim": ERISIM + "-1", "yenileme": YENILEME + "-1",
        "bitis": 1000 + 7200, "kullanici_no": sahte.KULLANICI_NO,
        "bolge": "eu", "hesap_bolgesi": "eu", "ulke": "TR", "dil": "tr",
        "kiraci": "000000", "an": 1000,
        # tani icin sirsiz ozet: degerler + yanitin alan ADLARI
        "giris_ozeti": {
            "sunucu": "eu", "yol": "sifre", "region": "eu",
            "domain": "eu.iot.dreame.tech", "domain_var": True,
            "country": "TR", "lang": "tr", "kiraci_var": True,
            "kiraci_varsayilan": True, "omur_sn": 7200,
            "alanlar": ["access_token", "country", "domain", "expires_in",
                        "lang", "refresh_token", "region", "tenant_id",
                        "token_type", "uid"]}}
    for sir in SIRLAR + sahte.KIMLIKLER:
        assert sir not in json.dumps(oturum["giris_ozeti"])


def test_giris_ozeti_bicimsiz_degerleri_yazmaz():
    # Yanit alanlari sunucudan gelir: kaliba uymayan deger (belirtec
    # olabilecek uzun / bosluklu metin) ozete GIRMEZ.
    ozet = dreamehome.giris_ozeti({
        "access_token": ERISIM, "region": "eu " + ERISIM,
        "domain": "https://sg.iot.dreame.tech:13267/", "country": ERISIM,
        "lang": None, "tenant_id": "000002", ERISIM + " alan": 1,
        "expires_in": "bilinmiyor"}, "sg", "kod")
    assert ozet["region"] is None and ozet["country"] is None
    assert ozet["domain"] == "sg.iot.dreame.tech:13267"
    assert ozet["kiraci_varsayilan"] is False and ozet["omur_sn"] is None
    assert ozet["alanlar"] == ["access_token", "country", "domain",
                               "expires_in", "lang", "region", "tenant_id"]
    assert ERISIM not in json.dumps(ozet)
    assert dreamehome.giris_ozeti({"domain": "a b"}, "eu", "sifre")[
        "domain"] is None


def test_sunucu_ve_bildirilen_bolge_ayri_tutulur(bulut):
    # Istekler giris yapilan sunucuya gider; yanittaki `region` yalniz
    # bilgi. Dreame-Rlc'deki bolge HER ZAMAN istegin gittigi sunucu
    # (Brandawg93, dreame-mocker, ioBroker adaptorunde ikisi hep ayni).
    bulut.yanit_bolgesi = "SG"
    oturum = dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu")
    assert oturum["bolge"] == "eu" and oturum["hesap_bolgesi"] == "sg"
    bulut.kayitlar["eu"] = []
    dreamehome.cihazlari_al(oturum)
    istek = bulut.istekler[-1]
    assert istek["bolge"] == "eu" and istek["rlc"] == "eu|tr|TR"
    dreamehome.cihazlari_al(oturum, "sg")       # baska sunucuya sorulursa
    assert bulut.istekler[-1]["rlc"] == "sg|tr|TR"
    bulut.yanit_bolgesi = "bir bolge degil!"
    assert dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu")[
        "hesap_bolgesi"] is None


def test_yenileme_sunucuyu_degistirmez(bulut):
    # Arac cihazlari `sg` sunucusunda buldu; sunucu yenilemede yine "eu"
    # bildirse de istekler `sg`de kalir.
    eski = _oturum(bolge="sg", hesap_bolgesi="eu")
    yeni = dreamehome.yenile(eski)
    assert bulut.istekler[-1]["bolge"] == "sg"      # yenileme de oraya
    assert yeni["bolge"] == "sg" and yeni["hesap_bolgesi"] == "eu"


def test_yanlis_sifre_girisreddedildi_ve_sir_sizmaz(bulut):
    with pytest.raises(dreamehome.GirisReddedildi) as bilgi:
        dreamehome.sifreyle_gir(EPOSTA, "yanlis-parola", "eu")
    assert bilgi.value.durum == 401
    assert bilgi.value.aciklama == "user password not match"
    assert (bilgi.value.tur, bilgi.value.kalan) == ("yanlis_sifre", 4)
    metin = str(bilgi.value) + bilgi.value.aciklama
    # sahte sunucu ret govdesine yenileme belirteci koyuyor: sizmamali
    for sir in SIRLAR + ("yanlis-parola",):
        assert sir not in metin
    assert len(bulut.istekler) == 1     # kendiliginden yeniden deneme yok


def test_giris_reddi_turleri(bulut):
    # Ayrim Homey istemcisinden (lib/DreameApi.js classifyLoginFailure)
    bulut.bilinmeyen_bolgeler = {"sg"}
    with pytest.raises(dreamehome.GirisReddedildi) as bilgi:
        dreamehome.sifreyle_gir(EPOSTA, PAROLA, "sg")
    assert (bilgi.value.durum, bilgi.value.tur) == (400, "bilinmeyen_hesap")
    assert bilgi.value.aciklama == "username or password error"
    bulut.kalan_deneme = 0
    with pytest.raises(dreamehome.GirisReddedildi) as bilgi:
        dreamehome.sifreyle_gir(EPOSTA, "yanlis-parola", "eu")
    assert (bilgi.value.tur, bilgi.value.kalan) == ("kilitli", 0)
    bulut.giris_durumu, bulut.giris_govdesi = 403, {"msg": "forbidden"}
    with pytest.raises(dreamehome.GirisReddedildi) as bilgi:
        dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu")
    assert (bilgi.value.tur, bilgi.value.kalan) == ("diger", None)


def test_bilinmeyen_bolge_aga_cikmadan_reddedilir(bulut):
    with pytest.raises(dreamehome.BulutHatasi, match="bilinmeyen bölge"):
        dreamehome.sifreyle_gir(EPOSTA, PAROLA, "tr")
    assert bulut.istekler == []


@pytest.mark.parametrize("durum,parca", [(429, "çok sık"), (500, "HTTP 500"),
                                         (404, "HTTP 404")])
def test_giriste_sunucu_reddi(bulut, durum, parca):
    bulut.giris_durumu = durum
    with pytest.raises(dreamehome.SunucuReddi, match=parca):
        dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu")


def test_giris_yanitinda_belirtec_yoksa_govde_yazilmaz(bulut):
    bulut.giris_durumu = 200
    bulut.giris_govdesi = {"refresh_token": YENILEME, "code": 0}
    with pytest.raises(dreamehome.SunucuReddi) as bilgi:
        dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu")
    assert "code, refresh_token" in str(bilgi.value)    # yalniz alan adlari
    assert YENILEME not in str(bilgi.value)


def test_kodla_giris_akisi(bulut):
    anahtar, kalan = dreamehome.kod_iste(EPOSTA, "eu", "en", "TR",
                                         simdi=lambda: 1700000000.9)
    assert (anahtar, kalan) == (KOD_ANAHTARI, 3)
    istek, = bulut.istekler
    assert istek["yol"] == "/dreame-auth/oauth/email"
    assert istek["json"]["email"] == EPOSTA and istek["json"]["lang"] == "en"
    assert istek["json"]["timestamp"] == "1700000000000"   # metin, saniye
    # genericJE/dreame-mocker ile bire bir (ulke degeri disinda: orada GB)
    assert list(istek["json"]) == ["email", "lang", "sign", "timestamp"]
    ortak = {"Authorization": "Basic " + dreamehome.UYGULAMA_KIMLIGI,
             "Tenant-Id": "000000", "Dreame-Meta": "cv=i_829",
             "Dreame-Rlc": dreamehome.rlc_basligi("eu", "en", "TR"),
             "User-Agent": dreamehome.AJAN}
    assert istek["basliklar"] == dict(
        ortak, **{"Content-Type": "application/json"})
    oturum = dreamehome.kodla_gir(EPOSTA, anahtar, KOD, "eu", "en", "TR")
    istek = bulut.istekler[1]
    assert istek["yol"] == "/dreame-auth/oauth/token"
    assert istek["sorgu"] == {"grant_type": "email", "email": EPOSTA,
                              "country": "TR", "lang": "en"}
    assert istek["ham_govde"] is None           # govdesiz, Content-Type yok
    assert istek["basliklar"] == dict(
        ortak, **{"Sms-Key": KOD_ANAHTARI, "Sms-Code": KOD})
    assert oturum["erisim"] == ERISIM + "-1"


def test_yanlis_kod_girisreddedildi(bulut):
    with pytest.raises(dreamehome.GirisReddedildi) as bilgi:
        dreamehome.kodla_gir(EPOSTA, KOD_ANAHTARI, "000000", "eu")
    assert KOD_ANAHTARI not in str(bilgi.value) + bilgi.value.aciklama
    assert "000000" not in str(bilgi.value)


def test_kod_gonderilmezse_sunucu_reddi(bulut):
    bulut.kod_govdesi = {"code": 10007, "success": False,
                         "msg": "send too frequently"}
    with pytest.raises(dreamehome.SunucuReddi, match="send too frequently"):
        dreamehome.kod_iste(EPOSTA, "eu")


# --- yenileme ---

def test_yenile_yeni_oturum_verir_eksik_alanlar_kalir(bulut):
    eski = _oturum(ulke="TR", dil="tr")
    yeni = dreamehome.yenile(eski, simdi=lambda: 5000.0)
    istek, = bulut.istekler
    assert istek["govde"] == urllib.parse.urlencode([
        ("grant_type", "refresh_token"),
        ("refresh_token", YENILEME)]).encode()
    assert "Dreame-Auth" not in istek["basliklar"]
    assert istek["basliklar"]["Dreame-Rlc"] == \
        dreamehome.rlc_basligi("eu", "tr", "TR")
    # ilk girisin ozeti yenilemede KALIR; eski oturumda yoksa yenilemeninki
    assert yeni["giris_ozeti"]["yol"] == "yenileme"
    ilk = dict(yeni, giris_ozeti={"sunucu": "eu", "yol": "kod"})
    assert dreamehome.yenile(ilk)["giris_ozeti"] == ilk["giris_ozeti"]
    assert yeni["erisim"] == ERISIM + "-1"
    assert yeni["yenileme"] == YENILEME + "-1"
    assert yeni["bitis"] == 5000 + 7200 and yeni["bolge"] == "eu"


@pytest.mark.parametrize("durum", [400, 401, 403])
def test_yenileme_reddi_oturum_dustu(bulut, durum):
    bulut.yenileme_durumu = durum
    with pytest.raises(dreamehome.OturumDustu) as bilgi:
        dreamehome.yenile(_oturum())
    assert "ev.arac.dreame_giris" in str(bilgi.value)
    assert YENILEME not in str(bilgi.value)


def test_yenilemede_sunucu_arizasi_oturum_dustu_degil(bulut):
    bulut.yenileme_durumu = 503
    with pytest.raises(dreamehome.SunucuReddi) as bilgi:
        dreamehome.yenile(_oturum())
    assert not isinstance(bilgi.value, dreamehome.OturumDustu)
    assert YENILEME not in str(bilgi.value)     # ret sozu belirteci tasiyor


def test_yenileme_gerek():
    assert not dreamehome.yenileme_gerek({"bitis": 2000}, simdi=lambda: 1000)
    assert dreamehome.yenileme_gerek({"bitis": 1500}, simdi=lambda: 1000)
    assert dreamehome.yenileme_gerek({}, simdi=lambda: 1000)
    assert dreamehome.yenileme_gerek({"bitis": "x"}, simdi=lambda: 1000)


# --- cihaz listesi, komut ---

def test_kiraci_giris_yanitindan_alinir(bulut):
    # Tasshack (b25, 2.0.5), dreamehome-client ve Homey istemcisi giris
    # yanitindaki tenant_id'yi sonraki isteklerde Tenant-Id diye yollar.
    bulut.kiraci = "000007"
    oturum = dreamehome.sifreyle_gir(EPOSTA, PAROLA, "eu")
    assert bulut.istekler[0]["basliklar"]["Tenant-Id"] == "000000"
    assert oturum["kiraci"] == "000007"
    assert oturum["giris_ozeti"]["kiraci_varsayilan"] is False
    dreamehome.cihazlari_al(oturum)
    dreamehome.komut(oturum, CIHAZ_NO, "10000", "action",
                     {"did": CIHAZ_NO, "siid": 2, "aiid": 1, "in": []}, 1)
    dreamehome.yenile(oturum)
    assert [i["basliklar"]["Tenant-Id"] for i in bulut.istekler[1:]] == [
        "000007"] * 3
    # bicimsiz deger basliga girmez
    assert dreamehome._basliklar({"kiraci": "a b\r\nX: y", "bolge": "eu"})[
        "Tenant-Id"] == "000000"


def test_liste_dene_sonuc_siniflari(bulut):
    oturum = _oturum()
    bulut.kayitlar = {"eu": [dict(sahte.SUPURGE)], "sg": []}
    bulut.yetkisiz_bolgeler = {"us"}
    bulut.liste_hatali_bolgeler = {"ru"}
    cihazlar, tani = dreamehome.liste_dene(oturum)
    assert len(cihazlar) == 1
    assert tani == {"bolge": "eu", "bicim": "olagan", "rlc": "eu|tr|TR",
                    "http": 200, "kod": "0", "soz": "", "toplam": 1,
                    "kayit": 1, "sonuc": "cihaz_var"}
    assert dreamehome.liste_dene(oturum, "sg")[1]["sonuc"] == "bos"
    assert dreamehome.liste_dene(oturum, "sg")[1]["rlc"] == "sg|tr|TR"
    cihazlar, tani = dreamehome.liste_dene(oturum, "us")
    assert (cihazlar, tani["sonuc"], tani["http"]) == (
        [], "belirtec_reddedildi", 401)
    tani = dreamehome.liste_dene(oturum, "ru")[1]
    assert (tani["sonuc"], tani["http"], tani["kod"], tani["soz"]) == (
        "sunucu_hatasi", 500, "500", "internal error")
    bulut.ag_yok = True
    tani = dreamehome.liste_dene(oturum, "kr")[1]
    assert tani["sonuc"] == "ulasilamadi" and "internet var mı" in tani[
        "neden"]
    for sir in SIRLAR + sahte.KIMLIKLER:
        assert sir not in json.dumps(tani)


def test_liste_dene_homey_bicimi(bulut):
    # Homey istemcisinin istegi bire bir: Rlc / Meta yok, Dreame-Auth on
    # eksiz, govde {}. Yalniz tani icin.
    bulut.yalniz_homey_bicimi = {"eu"}
    oturum = _oturum()
    assert dreamehome.liste_dene(oturum)[1]["sonuc"] == "bos"
    cihazlar, tani = dreamehome.liste_dene(oturum, bicim="homey")
    assert len(cihazlar) == 1 and tani["rlc"] is None
    istek = bulut.istekler[-1]
    assert istek["govde"] == b"{}"
    assert istek["basliklar"] == {
        "Authorization": "Basic " + dreamehome.UYGULAMA_KIMLIGI,
        "Tenant-Id": "000000", "User-Agent": dreamehome.AJAN,
        "Content-Type": "application/json", "Dreame-Auth": ERISIM}


def test_cihazlari_al(bulut):
    bulut.kayitlar["eu"].append(
        {"did": 42, "model": "dreame.humidifier.x", "customName": "",
         "deviceInfo": {"displayName": "Nemlendirici"}, "bindDomain": ""})
    bulut.kayitlar["eu"].append({"model": "did-siz"})
    cihazlar = dreamehome.cihazlari_al(_oturum())
    assert cihazlar == [
        {"cihaz_no": CIHAZ_NO, "model": MODEL, "ad": "Toz",
         "cevrimici": True, "sunucu": "10000", "surum": "4.3.9_1252"},
        {"cihaz_no": "42", "model": "dreame.humidifier.x",
         "ad": "Nemlendirici", "cevrimici": None, "sunucu": "",
         "surum": None}]
    istek, = bulut.istekler
    assert istek["yol"] == "/dreame-user-iot/iotuserbind/device/listV2"
    assert istek["basliklar"]["Dreame-Auth"] == "bearer " + ERISIM
    assert istek["basliklar"]["Dreame-Rlc"] == \
        dreamehome.rlc_basligi("eu", "tr", "TR")


def test_cihazlari_al_baska_bolgeye_sorabilir(bulut):
    bulut.kayitlar = {"sg": [dict(sahte.SUPURGE)]}
    assert dreamehome.cihazlari_al(_oturum()) == []
    assert len(dreamehome.cihazlari_al(_oturum(), "sg")) == 1
    assert [i["bolge"] for i in bulut.istekler] == ["eu", "sg"]


def test_komut_govdesi_ve_yolu(bulut):
    sonuc = dreamehome.komut(_oturum(), CIHAZ_NO, "10000", "action",
                             {"did": CIHAZ_NO, "siid": 2, "aiid": 1,
                              "in": []}, 7)
    assert sonuc["code"] == 0
    istek, = bulut.istekler
    assert istek["yol"] == "/dreame-iot-com-10000/device/sendCommand"
    govde = istek["json"]
    assert {k: govde[k] for k in ("did", "id", "data")} == {
        "did": CIHAZ_NO, "id": 7, "data": {
            "did": CIHAZ_NO, "id": 7, "method": "action",
            "params": {"did": CIHAZ_NO, "siid": 2, "aiid": 1, "in": []}}}
    assert set(govde) == {"did", "id", "data", "sign", "timestamp"}
    # basliklar ve govde bicimi Brandawg93 ile bire bir
    assert istek["basliklar"] == {
        "Authorization": "Basic " + dreamehome.UYGULAMA_KIMLIGI,
        "Tenant-Id": "000000", "Dreame-Meta": "cv=i_829",
        "Dreame-Rlc": dreamehome.rlc_basligi("eu", "tr", "TR"),
        "User-Agent": dreamehome.AJAN, "Content-Type": "application/json",
        "Dreame-Auth": "bearer " + ERISIM}
    assert istek["govde"] == json.dumps(govde,
                                        separators=(",", ":")).encode()
    assert list(govde) == ["did", "id", "data", "sign", "timestamp"]
    # sunucu eki yoksa ya da yola yazilamayacak bicimdeyse Brandawg93'un
    # sabit yolu (10000)
    for ek in ("", None, "../x", "a/b?c"):
        dreamehome.komut(_oturum(), CIHAZ_NO, ek, "get_properties",
                         [{"did": CIHAZ_NO, "siid": 2, "piid": 1}], 8)
        assert bulut.istekler[-1]["yol"] == \
            "/dreame-iot-com-10000/device/sendCommand"


def test_birlestir_kaynaktaki_ornekler():
    # Brandawg93/dreame-vacuum-client test_dreame_vacuum.py'deki ornekler
    # (test_splice_top_level, test_splice_quirks, test_sign_params) —
    # girdi ve beklenen metin oradan, oldugu gibi.
    assert dreamehome.birlestir(
        {"did": "123", "id": 7,
         "data": {"method": "action", "params": {"siid": 2}}}) == \
        'data=[method="action"&params=[siid=2]]&did=123&id=7'
    assert dreamehome.birlestir(
        {"a": True, "b": None, "c": [1, 2], "d": {"e": [3], "f": "x"}}) == \
        'a=true&b=null&c=[1,2]&d=[f="x"]'
    assert dreamehome.imza({"did": "123"}, 1700000000000) == hashlib.md5(
        b"did=123" + b"1700000000000"
        + dreamehome.ISTEMCI_ANAHTARI).hexdigest()


@pytest.mark.parametrize("kod", [80001, -1, -9999])
def test_komut_cihaz_cevrimdisi(bulut, kod):
    bulut.komut_yaniti = (200, {"code": kod, "success": False,
                                "msg": "设备可能不在线，指令发送超时。"})
    with pytest.raises(dreamehome.CihazCevrimdisi, match="çevrimdışı"):
        dreamehome.komut(_oturum(), CIHAZ_NO, "10000", "action", {}, 1)


def test_komut_hata_yollari(bulut):
    bulut.komut_yaniti = (200, {"code": 10001, "msg": "param error"})
    with pytest.raises(dreamehome.SunucuReddi, match="kod 10001: param"):
        dreamehome.komut(_oturum(), CIHAZ_NO, "10000", "action", {}, 1)
    bulut.komut_yaniti = (200, {"code": 0, "success": True, "data": {}})
    with pytest.raises(dreamehome.SunucuReddi, match="onay gelmedi"):
        dreamehome.komut(_oturum(), CIHAZ_NO, "10000", "action", {}, 1)
    bulut.komut_yaniti = (502, {})
    with pytest.raises(dreamehome.SunucuReddi, match="HTTP 502"):
        dreamehome.komut(_oturum(), CIHAZ_NO, "10000", "action", {}, 1)
    bulut.komut_yaniti = None
    bulut.erisimler = set()
    with pytest.raises(dreamehome.YetkiReddi):
        dreamehome.komut(_oturum(), CIHAZ_NO, "10000", "action", {}, 1)


# --- http_istek: hata cevirisi (sahte acici) ---

class _SahteAcici:
    def __init__(self, hata):
        self.hata = hata

    def open(self, istek, timeout):
        raise self.hata


URL = "https://eu.iot.dreame.tech:13267/dreame-auth/oauth/token?x=GIZLI-SORGU"


@pytest.mark.parametrize("hata,parca", [
    (urllib.error.URLError(ssl.SSLCertVerificationError("kotu sertifika")),
     "sertifikası doğrulanamadı"),
    (urllib.error.URLError(TimeoutError("timed out")), "zaman aşımı"),
    (TimeoutError("timed out"), "zaman aşımı"),
    (urllib.error.URLError(OSError("Name or service not known")),
     "internet var mı"),
    (ConnectionResetError("reset"), "internet var mı"),
    (http.client.IncompleteRead(b"yarim"), "internet var mı")])
def test_http_istek_ag_hatalari(monkeypatch, hata, parca):
    monkeypatch.setattr(dreamehome, "_acici", lambda: _SahteAcici(hata))
    with pytest.raises(dreamehome.Ulasilamadi, match=parca) as bilgi:
        dreamehome.http_istek("POST", URL, {"Dreame-Auth": "bearer " + ERISIM},
                              b"password=" + PAROLA.encode())
    metin = str(bilgi.value)
    assert "GIZLI-SORGU" not in metin and ERISIM not in metin
    assert PAROLA not in metin and "dreame.tech" not in metin
    assert bilgi.value.__cause__ is None        # zincirde de adres yok


class _SahteYanit:
    def __init__(self, durum, govde):
        self.status, self._govde = durum, govde

    def read(self, sinir):
        return self._govde[:sinir]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_http_istek_yanit_ve_http_hatasi(monkeypatch):
    istekler = []

    class Acici:
        def open(self, istek, timeout):
            istekler.append((istek, timeout))
            if len(istekler) == 1:
                return _SahteYanit(200, b'{"code":0}')
            import io
            raise urllib.error.HTTPError(istek.full_url, 401, "Unauthorized",
                                         {}, io.BytesIO(b'{"code":401}'))

    monkeypatch.setattr(dreamehome, "_acici", lambda: Acici())
    assert dreamehome.http_istek(
        "POST", URL, {"Dreame-Auth": "bearer x", "Content-Type": "a/b"},
        b"govde", zamanasimi=3) == (200, b'{"code":0}')
    istek, zamanasimi = istekler[0]
    assert istek.get_method() == "POST" and istek.data == b"govde"
    assert zamanasimi == 3
    # urllib baslik adlarini "Dreame-auth" bicimine cevirir (HTTP'de buyuk /
    # kucuk harf farki yok)
    assert istek.get_header("Dreame-auth") == "bearer x"
    # 4xx de yanittir: durum + govde doner, istisna degil
    assert dreamehome.http_istek("POST", URL, {}) == (401, b'{"code":401}')
    assert istekler[1][0].data is None


def test_gercek_acici_dogrulamali_ve_yonlendirme_izlemez(monkeypatch):
    # Aga cikmadan kurulur: HTTPS baglami sertifika + ad dogrular,
    # yonlendirme izlenmez (belirtec baska adrese gitmesin).
    monkeypatch.setattr(dreamehome, "_ACICI", None)
    acici = GERCEK_ACICI()
    https = [h for h in acici.handlers
             if isinstance(h, urllib.request.HTTPSHandler)]
    assert len(https) == 1
    baglam = https[0]._context
    assert baglam.verify_mode == ssl.CERT_REQUIRED and baglam.check_hostname
    yonlendirme = [h for h in acici.handlers
                   if isinstance(h, urllib.request.HTTPRedirectHandler)]
    assert [type(h) for h in yonlendirme] == [dreamehome._YonlendirmeYok]
    assert yonlendirme[0].redirect_request(None, None, 302, "", {}, "") \
        is None


def test_http_istek_yabanci_adrese_gitmez(monkeypatch):
    monkeypatch.setattr(dreamehome, "_acici", lambda: pytest.fail("acildi"))
    with pytest.raises(dreamehome.BulutHatasi):
        dreamehome.http_istek("POST", "https://kotu.example:13267/a", {})


def test_tls_baglami_dogrulamayi_kapatmaz(monkeypatch):
    # _acici'nin kurdugu baglam: sertifika + ad dogrulamasi ACIK
    from ev.arac import xiaomi_token
    baglam = xiaomi_token.tls_baglami()
    assert baglam.verify_mode == ssl.CERT_REQUIRED and baglam.check_hostname


# --- surucu: bulut yolu ---

def test_kayit_bulut_surucusunu_kurar(bulut, gizli):
    nesneler = surucu.olustur({"supurge": CIHAZ}, gizli)
    s = nesneler["supurge"]
    assert isinstance(s, dreame.DreamehomeSupurge)
    assert not isinstance(s, miio.MiioTasima)
    assert surucu.SURUCULER["dreame"] is dreame.DreameSupurge
    assert bulut.istekler == []         # kurulus aga cikmaz


def test_yerel_kayit_yerel_surucuyu_kurar():
    yerel = {"surucu": "dreame", "adres": "192.0.2.50",
             "model": "dreame.vacuum.r2228o", "token_adi": "t"}
    for ek in ({}, {"baglanti": "yerel"}):
        s = dreame.DreameSupurge(dict(yerel, **ek), {"t": "00" * 16})
        assert isinstance(s, miio.MiioTasima)


def test_bilinmeyen_baglanti_kurulusta_hata(gizli):
    with pytest.raises(ValueError, match="bilinmeyen baglanti"):
        _surucu(gizli, baglanti="bulut")


@pytest.mark.parametrize("gizli_hali", [
    {}, {"dreame_oturum": None}, {"dreame_oturum": "yer tutucu metin"},
    {"dreame_oturum": {"yenileme": "x"}}])
def test_oturum_yoksa_servis_acilir_kullanimda_arac_soylenir(bulut,
                                                            gizli_hali):
    # Kurulus hata VERMEZ (eksik oturum butun ev servisini durdurmasin);
    # ilk kullanimda "araci calistir" denir.
    s = dreame.DreameSupurge(CIHAZ, gizli_hali)
    for cagri in (s.durum, s.supur, s.saglik):
        with pytest.raises(dreamehome.OturumDustu,
                           match="ev.arac.dreame_giris"):
            cagri()
    assert bulut.istekler == []


def test_oturum_sonradan_yazilirsa_yeniden_baslatmadan_calisir(bulut):
    bellek = {}
    s = dreame.DreameSupurge(CIHAZ, bellek)
    with pytest.raises(dreamehome.OturumDustu):
        s.durum()
    kayit.GIZLI_DOSYA.write_text(json.dumps({"dreame_oturum": _oturum()}),
                                 encoding="utf-8")      # arac calisti
    assert s.durum()["pil"] == 87
    assert bellek["dreame_oturum"]["erisim"] == ERISIM


@pytest.mark.parametrize("model,parca", [
    (None, "model gerekli"),
    ("dreame.vacuum.r9309a", "tabloda yok"),
    ("dreame.vacuum.mc1808", "tabloda yok"),
    ("roborock.vacuum.s5", "Dreame süpürge modeli değil")])
def test_tablo_disi_modele_bulutta_da_komut_gitmez(bulut, gizli, model,
                                                   parca):
    with pytest.raises(ValueError, match=parca):
        _surucu(gizli, model=model)
    assert bulut.istekler == []


def test_durum_buluttan_okunur(bulut, gizli):
    s = _surucu(gizli)
    assert s.durum() == {"acik": False, "durum": "şarj oluyor", "pil": 87,
                         "hata": None}
    komut, = bulut.komutlar()
    assert komut["method"] == "get_properties"
    # bulutta "did" gercek cihaz numarasi
    assert komut["params"] == [
        {"did": CIHAZ_NO, "siid": 2, "piid": 1},
        {"did": CIHAZ_NO, "siid": 2, "piid": 2},
        {"did": CIHAZ_NO, "siid": 3, "piid": 1}]
    assert bulut.gecen("sendCommand")[0]["yol"] == \
        "/dreame-iot-com-10000/device/sendCommand"
    bulut.ozellikler.update({(2, 1): 1, (2, 2): 12})
    assert s.durum() == {"acik": True, "durum": "süpürüyor", "pil": 87,
                         "hata": "ana fırça sıkışmış (kod 12)"}
    assert len(bulut.gecen("listV2")) == 1      # cihaz bir kez aranir


def test_durum_yanit_sirasina_guvenmez(bulut, gizli):
    # Bulut sonucu baska sirayla ya da eksik dondurebilir: (siid, piid) ile
    # eslestirilir — pil yuzdesi durum numarasi diye okunmaz.
    s = _surucu(gizli)
    bulut.ters_sira = True
    assert s.durum() == {"acik": False, "durum": "şarj oluyor", "pil": 87,
                         "hata": None}
    bulut.dusur = {(3, 1)}                  # pil sonucta hic yok
    assert s.durum() == {"acik": False, "durum": "şarj oluyor", "pil": None,
                         "hata": None}
    bulut.dusur = {(2, 1)}                  # durum yok: uydurulmaz
    with pytest.raises(dreamehome.BulutHatasi, match="durumunu bildirmedi"):
        s.durum()


def test_okuma_sonucsuz_donerse_bir_kez_yinelenir(bulut, gizli):
    s = _surucu(gizli)
    s.durum()
    bulut.komut_yaniti = (200, {"code": 0, "success": True, "data": {}})
    with pytest.raises(dreamehome.YanitYok):
        s.durum()
    assert [k["method"] for k in bulut.komutlar()] == [
        "get_properties"] * 3               # 1 + (ilk deneme + bir yineleme)


def test_durum_okunamayan_alan_ve_bildirilmeyen_durum(bulut, gizli):
    s = _surucu(gizli)
    bulut.okuma_kodlari = {(3, 1): -1}
    assert s.durum()["pil"] is None
    bulut.okuma_kodlari = {(2, 1): -1}
    with pytest.raises(dreamehome.BulutHatasi, match="durumunu bildirmedi"):
        s.durum()
    bulut.okuma_kodlari = {}
    bulut.komut_yaniti = (200, {"code": 0, "data": {"result": "liste degil"}})
    with pytest.raises(dreamehome.BulutHatasi, match="anlaşılmayan yanıt"):
        s.durum()


@pytest.mark.parametrize("eylem,kimlik", [
    ("supur", (2, 1)), ("duraklat", (2, 2)), ("durdur", (4, 2)),
    ("sarja_gonder", (3, 1))])
def test_eylem_kimlikleri_l20(bulut, gizli, eylem, kimlik):
    # L20 Ultra satiri yalniz Tasshack kaynakli: START 2.1, PAUSE 2.2,
    # STOP 4.2, CHARGE 3.1
    assert dreame.MODELLER[MODEL]["kaynak"] == "tasshack"
    _surucu(gizli).eylem(eylem)
    komut, = bulut.komutlar()
    assert komut["method"] == "action"
    assert komut["params"] == {"did": CIHAZ_NO, "siid": kimlik[0],
                               "aiid": kimlik[1], "in": []}


def test_l20_ailesi_tabloda_ve_kaynagi_isaretli():
    l20 = {m: s for m, s in dreame.MODELLER.items()
           if s["ad"] in ("L20 Ultra", "L20 Ultra Complete")}
    assert len(l20) == 15 and "dreame.vacuum.r2253b" in l20
    assert all(s["kaynak"] == "tasshack" for s in l20.values())
    assert dreame.MODELLER["dreame.vacuum.r2228o"]["kaynak"] == "resmi"
    # X20 Pro Plus (resmi tanimi olan r2253) L20 ile karismaz
    assert dreame.MODELLER["dreame.vacuum.r2253"]["ad"] == "X20 Pro Plus"


def test_eylem_reddi(bulut, gizli):
    bulut.eylem_kodu = -4004
    with pytest.raises(dreamehome.BulutHatasi,
                       match=r"kabul etmedi \(eylem 2.1, kod -4004\)"):
        _surucu(gizli).supur()


def test_ac_kapat_yok_ve_eylem_listesi(bulut, gizli):
    s = _surucu(gizli)
    for ad in ("ac", "kapat"):
        with pytest.raises(KeyError):
            s.eylem(ad)
    assert [e["ad"] for e in surucu.eylem_listesi(s)] == [
        "devam", "duraklat", "durdur", "durum", "ozet", "sarja_gonder",
        "supur"]
    assert bulut.istekler == []


def test_cevrimdisi_supurge(bulut, gizli):
    bulut.komut_yaniti = (200, {"code": 80001, "success": False,
                                "msg": "设备可能不在线，指令发送超时。"})
    s = _surucu(gizli)
    with pytest.raises(dreamehome.CihazCevrimdisi, match="çevrimdışı"):
        s.saglik()
    with pytest.raises(dreamehome.CihazCevrimdisi):
        s.supur()
    assert len(bulut.komutlar()) == 2          # her biri TEK istek


def test_internet_yok(bulut, gizli):
    bulut.ag_yok = True
    with pytest.raises(dreamehome.Ulasilamadi, match="internet var mı"):
        _surucu(gizli).durum()


def test_hareket_komutu_zaman_asiminda_yeniden_denenmez(bulut, gizli):
    s = _surucu(gizli)
    s.durum()                                   # cihaz bulundu
    bulut.komut_hatasi = dreamehome.Ulasilamadi(
        "Dreame sunucusu cevap vermedi (zaman aşımı)")
    with pytest.raises(dreamehome.Ulasilamadi, match="zaman aşımı"):
        s.supur()
    assert [k["method"] for k in bulut.komutlar()] == [
        "get_properties", "action"]             # tek action istegi
    bulut.komut_hatasi = None
    bulut.komut_yaniti = (200, {"code": 0, "success": True, "data": {}})
    with pytest.raises(dreamehome.YanitYok, match="onay gelmedi"):
        s.supur()
    assert len(bulut.komutlar()) == 3           # hareket yinelenmez


def test_surucu_aracin_buldugu_sunucuda_kalir(bulut, gizli):
    # Oturumda sunucu `sg` (arac cihazlari orada buldu), bildirilen `eu`:
    # yenileme de komut da `sg`ye gider; yenileme sonrasi da oyle.
    bulut.kayitlar = {"sg": [dict(sahte.SUPURGE)]}
    gizli["dreame_oturum"] = _oturum(bitis_sn=60, bolge="sg",
                                     hesap_bolgesi="eu")
    s = _surucu(gizli)
    assert s.durum()["pil"] == 87
    assert {i["bolge"] for i in bulut.istekler} == {"sg"}
    assert gizli["dreame_oturum"]["bolge"] == "sg"
    assert _dosyadaki_oturum()["bolge"] == "sg"


def test_kayitli_kayit_ve_ornek_kayit_servis_yolundan_kurulur(bulut, gizli,
                                                             tmp_path):
    # Servisin yolu: kayit.yukle -> surucu.olustur (dogrudan sinif degil).
    from pathlib import Path
    ornek = json.loads((Path(dreame.__file__).resolve().parents[1]
                        / "cihazlar.ornek.json").read_text(encoding="utf-8"))
    dosya = tmp_path / "cihazlar.json"
    dosya.write_text(json.dumps({"supurge": ornek["supurge"]}),
                     encoding="utf-8")
    cihazlar, gizli_ = kayit.yukle(dosya, kayit.GIZLI_DOSYA)
    nesneler = surucu.olustur(cihazlar, gizli_)
    assert isinstance(nesneler["supurge"], dreame.DreamehomeSupurge)
    assert nesneler["supurge"].durum()["pil"] == 87


def test_suresi_dolan_belirtec_yenilenir_ve_dosyaya_yazilir(bulut, gizli):
    gizli["dreame_oturum"] = _oturum(bitis_sn=120)      # 10 dk'dan az
    s = _surucu(gizli)
    assert s.durum()["pil"] == 87
    assert [i["yol"].rsplit("/", 1)[1] for i in bulut.istekler] == [
        "token", "listV2", "sendCommand"]
    assert bulut.istekler[0]["form"]["grant_type"] == "refresh_token"
    # yeni belirtecle istendi
    assert bulut.istekler[2]["basliklar"]["Dreame-Auth"] == \
        "bearer %s-1" % ERISIM
    # bellekte ve dosyada yenisi; diger sirlar yerinde; kip 600
    assert gizli["dreame_oturum"]["yenileme"] == YENILEME + "-1"
    dosya = json.loads(kayit.GIZLI_DOSYA.read_text())
    assert dosya["dreame_oturum"] == gizli["dreame_oturum"]
    assert dosya["hue_anahtar"] == "baska-bir-sir"
    assert stat.S_IMODE(os.stat(kayit.GIZLI_DOSYA).st_mode) == 0o600
    # ikinci cagri yeniden yenilemez
    s.durum()
    assert len(bulut.gecen("oauth/token")) == 1


def test_gecerli_belirtec_yenilenmez(bulut, gizli):
    _surucu(gizli).durum()
    assert bulut.gecen("oauth/token") == []
    assert _dosyadaki_oturum()["erisim"] == ERISIM


def test_belirtec_reddedilirse_bir_kez_yenilenip_yeniden_yollanir(bulut,
                                                                 gizli):
    s = _surucu(gizli)
    s.durum()
    bulut.yetki_reddi = 1               # sunucu belirteci erken oldurmus
    s.supur()
    assert [k["method"] for k in bulut.komutlar()] == [
        "get_properties", "action", "action"]
    assert len(bulut.gecen("oauth/token")) == 1
    assert _dosyadaki_oturum()["erisim"] == ERISIM + "-1"


def test_yenilenen_belirtec_de_reddedilirse_oturum_dustu(bulut, gizli):
    s = _surucu(gizli)
    s.durum()
    bulut.yetki_reddi = 5
    with pytest.raises(dreamehome.OturumDustu, match="ev.arac.dreame_giris"):
        s.supur()
    assert [k["method"] for k in bulut.komutlar()] == [
        "get_properties", "action", "action"]   # en cok iki deneme


def test_yenileme_reddi_oturum_dustu_ve_eski_oturum_silinmez(bulut, gizli):
    gizli["dreame_oturum"] = _oturum(bitis_sn=-10)
    bulut.yenileme_durumu = 400
    s = _surucu(gizli)
    with pytest.raises(dreamehome.OturumDustu) as bilgi:
        s.durum()
    assert "yeniden giriş gerekli" in str(bilgi.value)
    assert gizli["dreame_oturum"]["yenileme"] == YENILEME
    assert _dosyadaki_oturum()["yenileme"] == YENILEME
    assert bulut.komutlar() == []


def test_oturum_dusunce_aracin_yazdigi_yeni_oturum_dosyadan_alinir(bulut,
                                                                  gizli):
    # Servis calisirken ev sahibi giris aracini yeniden calistirdi: dosyada
    # yeni oturum var, bellekteki eski. Servis yeniden baslatilmadan surer.
    gizli["dreame_oturum"] = _oturum(bitis_sn=-10, yenileme="OLMUS-belirtec")
    yeni_erisim, yeni_yenileme = bulut._yeni_belirtecler()
    kayit.GIZLI_DOSYA.write_text(json.dumps({"dreame_oturum": _oturum(
        erisim=yeni_erisim, yenileme=yeni_yenileme)}), encoding="utf-8")
    s = _surucu(gizli)
    assert s.durum()["pil"] == 87
    assert gizli["dreame_oturum"]["erisim"] == yeni_erisim


def test_yenilemede_ag_arizasi_gecerli_belirtecle_devam(bulut, gizli):
    gizli["dreame_oturum"] = _oturum(bitis_sn=300)      # yenileme payinda
    bulut.yenileme_durumu = 503
    s = _surucu(gizli)
    assert s.durum()["pil"] == 87                       # eski belirtecle
    assert gizli["dreame_oturum"]["yenileme"] == YENILEME   # atilmadi
    # suresi tamamen dolmussa ariza yukari cikar; oturum yine atilmaz
    gizli["dreame_oturum"] = _oturum(bitis_sn=-10)
    with pytest.raises(dreamehome.SunucuReddi):
        s.durum()
    assert gizli["dreame_oturum"]["yenileme"] == YENILEME


def test_gizli_dosyasi_yazilamazsa_bellekteki_oturumla_surer(bulut, gizli,
                                                            monkeypatch):
    from ev.arac import hue_esle

    def yazamaz(*a, **k):
        raise PermissionError("yazilamadi")
    monkeypatch.setattr(hue_esle, "gizli_yaz", yazamaz)
    gizli["dreame_oturum"] = _oturum(bitis_sn=60)
    assert _surucu(gizli).durum()["pil"] == 87
    assert gizli["dreame_oturum"]["erisim"] == ERISIM + "-1"


def test_hesapta_cihaz_yoksa_anlasilir_hata(bulut, gizli):
    bulut.kayitlar = {"eu": []}
    with pytest.raises(dreamehome.BulutHatasi, match="görünmüyor"):
        _surucu(gizli).durum()
    assert bulut.komutlar() == []


def test_ayni_modelden_iki_cihaz_cihaz_adi_ister(bulut, gizli):
    bulut.kayitlar["eu"].append(dict(sahte.SUPURGE, did="555",
                                     customName="Üst kat"))
    with pytest.raises(dreamehome.BulutHatasi, match="cihaz_adi") as bilgi:
        _surucu(gizli).durum()
    assert CIHAZ_NO not in str(bilgi.value)     # cihaz numarasi yazilmaz
    s = _surucu(gizli, cihaz_adi="Üst kat")
    s.supur()
    assert bulut.komutlar()[0]["did"] == "555"


def test_hicbir_hata_metninde_sir_yok(bulut, gizli):
    """Butun hata yollari: istisna metninde (ve zincirinde) belirtec yok."""
    hazirliklar = [
        lambda: setattr(bulut, "ag_yok", True),
        lambda: setattr(bulut, "yetki_reddi", 9),
        lambda: setattr(bulut, "komut_yaniti", (500, {"msg": ERISIM})),
        lambda: setattr(bulut, "komut_yaniti",
                        (200, {"code": 7, "msg": "x " + YENILEME})),
        lambda: setattr(bulut, "komut_yaniti", (200, {"code": 80001})),
        lambda: setattr(bulut, "kayitlar", {}),
        lambda: setattr(bulut, "eylem_kodu", 5),
        lambda: setattr(bulut, "yenileme_durumu", 401),
    ]
    for hazirla in hazirliklar:
        bulut.__init__()
        gizli["dreame_oturum"] = _oturum(
            bitis_sn=-10 if hazirla is hazirliklar[-1] else 7200)
        hazirla()
        s = _surucu(gizli)
        yalniz_eylem = bulut.eylem_kodu != 0    # okuma bundan etkilenmez
        for cagri in ((s.supur,) if yalniz_eylem else (s.durum, s.supur)):
            with pytest.raises(dreamehome.BulutHatasi) as bilgi:
                cagri()
            hata, metin = bilgi.value, ""
            while hata is not None:
                metin += repr(hata) + str(hata)
                hata = hata.__cause__ or hata.__context__
            for sir in SIRLAR:
                assert sir not in metin, (hazirla, metin)
            assert CIHAZ_NO not in metin


def test_panel_karti_bulut_surucusunde_de_ayni(bulut, gizli):
    s = _surucu(gizli)
    panel = panel_bilgi.cihaz_paneli(CIHAZ, s, surucu.eylem_listesi(s))
    e = panel["eylemler"]
    sirali = sorted((ad for ad in e if e[ad]["tip"] == "dugme"),
                    key=lambda ad: e[ad]["sira"])
    assert [e[ad]["etiket"] for ad in sirali] == [
        "Başlat", "Duraklat", "Devam et", "Durdur", "Şarja gönder"]
    assert bulut.istekler == []


def test_supurge_seyrek_yoklanir():
    # Bulut hiz sinirli olabilir: durum 60 sn'de bir sorulur
    assert panel_bilgi.yoklama_sn(CIHAZ) == 60
    assert panel_bilgi.yoklama_sn(CIHAZ) > panel_bilgi.YOKLAMA_SN
