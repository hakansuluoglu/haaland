"""Marka stratejileri (ev/onarim.py) ve "calisirken adres degisince surucu
gercekten yeni adrese gidiyor mu" sinamalari. Ag dikisleri sahte; gercek
aga cikan her yol patlar."""
import json
import sys
import types

import pytest

from ev import ag as ag_, onarim, surucu
from ev.arac import kesfet
from ev.suruculer import (cast, hue, miio, samsung_klima as sk, webos, wiz,
                          yeelight)


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr("http.client.HTTPSConnection.connect", patla)
    monkeypatch.setattr("http.client.HTTPConnection.connect", patla)


class SahteAg:
    """Stratejilerin kullandigi tek sey: kapi_acik."""

    def __init__(self, acik=()):
        self.acik, self.denenen = set(acik), []

    def kapi_acik(self, adres, kapi):
        self.denenen.append((adres, kapi))
        return (adres, kapi) in self.acik


S = onarim.STRATEJILER


@pytest.mark.parametrize("ad", sorted(S))
@pytest.mark.parametrize("deger", ["DOLDUR", " doldur ", "Doldur"])
def test_ornek_kayittaki_yer_tutucu_hicbir_markada_kimlik_degil(ad, deger):
    strateji = S[ad]
    assert strateji.sade(deger) is None
    if strateji.ALAN:
        assert strateji.kayitli({strateji.ALAN: deger}) is None


@pytest.mark.parametrize("ad", sorted(S))
def test_ogrenilen_her_kimlik_alani_yeniden_baslatmada_kalir(ad, tmp_path):
    """Onarimin ogrenebildigi her kimlik alani (strateji ALAN'i) ogrenilen
    dosyasina yazilabilir ve kayit.yukle onu geri uygular — yoksa ogrenilen
    kimlik (klimanin parmak izi, Hue kopru kimligi) yalniz bellekte kalir,
    yeniden baslayinca kaybolurdu."""
    from ev import kayit
    alan = S[ad].ALAN
    if alan is None:
        return
    assert alan in kayit.OGRENILEN_ALANLAR, alan
    cihazlar = tmp_path / "cihazlar.json"
    cihazlar.write_text(json.dumps({"c": {
        "ad": "C", "oda": "salon", "tur": "diger", "surucu": ad,
        "adres": "192.0.2.5"}}), encoding="utf-8")
    deger = {"mac": "00:00:5e:00:53:05", "cast_kimligi": "ssdp_udn:abc",
             "parmak_izi": "ab" * 32}.get(alan, "kimlik-1")
    assert kayit.Ogrenilen(cihazlar).alan_yaz("c", alan, deger)
    yuklu, _ = kayit.yukle(cihazlar, tmp_path / "yok.json")
    assert yuklu["c"][alan] == deger


def test_kayitli_her_surucunun_stratejisi_var_ya_da_bilerek_yok():
    """Yeni bir surucu eklenince burada karar verilsin: agda kimliginden
    bulunabilir mi (strateji), yoksa bulut cihazi mi."""
    import pkgutil

    import ev.suruculer
    moduller = {m.name for m in pkgutil.iter_modules(ev.suruculer.__path__)}
    yerel = {"wiz", "yeelight", "hue", "cast", "webos", "samsung_klima",
             "miio", "dreame", "xiaomi_kamera"}
    # kahve_yerel.py surucusunun adi "homeconnect_yerel" (yalniz MAC)
    assert set(S) == yerel | {"homeconnect_yerel"}
    # dreamehome: Dreame bulut tasimasi (surucu degil, dreame.py kullanir;
    # adresi olmayan bulut kaydi aranmaz).
    # dreame_ozellik: surucu degil, Dreame ozellik/eylem tablosu.
    # dreame_harita: surucu degil, harita dosyasindan oda listesi cozucu.
    assert moduller - yerel == {"smartthings", "dreamehome",
                                "dreame_ozellik", "dreame_harita",
                                "kahve_yerel"}
    # dreame supurge miIO tasimasini kullanir: ayni selam kimligi, ayni
    # strateji nesnesi (bir turda tek kesif yayini ikisine de yeter)
    assert S["dreame"] is S["miio"]
    # kamera da ayni selam kimligiyle bulunur
    assert S["xiaomi_kamera"] is S["miio"]


def test_sessiz_olanlar_yalniz_tv_ve_soundbar():
    assert {ad for ad, s in S.items() if s.SESSIZ} == {"webos", "cast"}


# --- WiZ ---

def test_wiz_kimlik_mac_yazim_farki_onemsiz(monkeypatch):
    assert S["wiz"].kayitli({"mac": "00:00:5E:00:53:91"}) == "00005e005391"
    assert S["wiz"].kayitli({"mac": "DOLDUR"}) is None
    assert S["wiz"].kayitli({}) is None
    assert S["wiz"].yaz("00005e005391") == "00:00:5e:00:53:91"
    monkeypatch.setattr(kesfet, "wiz_yokla", lambda adres: "00005e005391")
    assert S["wiz"].yokla({}, "192.168.1.65", SahteAg()) == (
        True, "00005e005391")
    monkeypatch.setattr(kesfet, "wiz_yokla", lambda adres: None)
    assert S["wiz"].yokla({}, "192.168.1.65", SahteAg()) == (False, None)
    monkeypatch.setattr(kesfet, "wiz_yokla", lambda adres: "")
    assert S["wiz"].yokla({}, "192.168.1.65", SahteAg()) == (True, None)


def test_wiz_tara(monkeypatch):
    monkeypatch.setattr(kesfet, "wiz_tara", lambda: [
        {"adres": "192.168.1.65", "mac": "00005e005391"},
        {"adres": "192.168.1.67", "mac": None}])
    assert S["wiz"].tara() == [("192.168.1.65", "00005e005391"),
                               ("192.168.1.67", None)]


# --- Yeelight ---

def test_yeelight_ssdp_kimligi_yoksa_komut_kapisina_bakar(monkeypatch):
    monkeypatch.setattr(kesfet, "yeelight_yokla",
                        lambda adres: "0x00000000000053af")
    assert S["yeelight"].yokla({}, "192.168.1.69", SahteAg()) == (
        True, "0x00000000000053af")
    monkeypatch.setattr(kesfet, "yeelight_yokla", lambda adres: None)
    acik = SahteAg({("192.168.1.69", 55443)})
    assert S["yeelight"].yokla({}, "192.168.1.69", acik) == (True, None)
    assert S["yeelight"].yokla({}, "192.168.1.71", acik) == (False, None)
    assert S["yeelight"].kayitli({"yeelight_id": " 0x53AF "}) == "0x53af"


def test_yeelight_tara(monkeypatch):
    monkeypatch.setattr(kesfet, "yeelight_ara", lambda: [
        {"adres": "192.168.1.69", "model": "color", "kimlik": "0x1"},
        {"adres": "192.168.1.71", "model": "mono", "kimlik": None}])
    assert S["yeelight"].tara() == [("192.168.1.69", "0x1"),
                                    ("192.168.1.71", None)]


# --- Hue ---

def test_hue_kopru_kimligi_ve_mac_ipucu(monkeypatch):
    cihaz = {"kopru_kimligi": "001788FFFE005342"}
    assert S["hue"].kayitli(cihaz) == "001788fffe005342"
    assert S["hue"].ipucu_maclar(cihaz) == {"001788005342"}
    assert S["hue"].ipucu_maclar({"kopru_kimligi": "0011223344556677"}) \
        == set()
    assert S["hue"].ipucu_maclar({}) == set()
    acik = SahteAg({("192.168.1.76", 443)})
    monkeypatch.setattr(kesfet, "hue_yokla", lambda adres: {
        "adres": adres, "kopru_kimligi": "001788fffe005342"})
    assert S["hue"].yokla(cihaz, "192.168.1.76", acik) == (
        True, "001788fffe005342")
    monkeypatch.setattr(kesfet, "hue_yokla", lambda adres: None)
    assert S["hue"].yokla(cihaz, "192.168.1.76", acik) == (False, None)


def test_hue_kapali_adreste_https_denenmez(monkeypatch):
    def patla(adres):
        raise AssertionError("kapisi kapali adrese HTTPS denendi")

    monkeypatch.setattr(kesfet, "hue_yokla", patla)
    assert S["hue"].yokla({}, "192.168.1.76", SahteAg()) == (False, None)


# --- Cast ---

def test_cast_ilk_ogrenmede_tercih_sirasi_sonra_ayni_alan(monkeypatch):
    acik = SahteAg({("192.168.1.72", 8008)})
    monkeypatch.setattr(kesfet, "cast_kimlikleri", lambda adres: {
        "ssdp_udn": "1f2e", "mac_address": "a4b5c6d7e8f9"})
    assert S["cast"].yokla({}, "192.168.1.72", acik) == (
        True, "ssdp_udn:1f2e")
    # mac_address ile ogrenildiyse hep onunla karsilastirilir
    cihaz = {"cast_kimligi": "mac_address:a4b5c6d7e8f9"}
    assert S["cast"].kayitli(cihaz) == "mac_address:a4b5c6d7e8f9"
    assert S["cast"].yokla(cihaz, "192.168.1.72", acik) == (
        True, "mac_address:a4b5c6d7e8f9")
    # ogrenilen alan artik gelmiyorsa baska alana KAYMAZ (kimlik bilinmiyor)
    monkeypatch.setattr(kesfet, "cast_kimlikleri",
                        lambda adres: {"ssdp_udn": "1f2e"})
    assert S["cast"].yokla(cihaz, "192.168.1.72", acik) == (True, None)
    monkeypatch.setattr(kesfet, "cast_kimlikleri", lambda adres: {})
    assert S["cast"].yokla({}, "192.168.1.72", acik) == (True, None)
    monkeypatch.setattr(kesfet, "cast_kimlikleri", lambda adres: None)
    assert S["cast"].yokla({}, "192.168.1.72", acik) == (False, None)


@pytest.mark.parametrize("deger", ["1f2e", "bilinmeyen:1f2e", "ssdp_udn:",
                                   "", None, 5])
def test_cast_bicimsiz_kayitli_kimlik_yok_sayilir(deger):
    assert S["cast"].kayitli({"cast_kimligi": deger}) is None


def test_cast_kapali_soundbarda_http_denenmez(monkeypatch):
    def patla(adres):
        raise AssertionError("kapali soundbar'a HTTP denendi")

    monkeypatch.setattr(kesfet, "cast_kimlikleri", patla)
    ag = SahteAg()
    assert S["cast"].yokla({}, "192.168.1.72", ag) == (False, None)
    assert ag.denenen == [("192.168.1.72", 8008)]


def test_cast_ve_webos_tara_yalniz_aday_verir(monkeypatch):
    monkeypatch.setattr(kesfet, "cast_tara",
                        lambda: [{"adres": "192.168.1.44", "ad": "x"}])
    monkeypatch.setattr(kesfet, "webos_tara",
                        lambda: [{"adres": "192.168.1.40"}])
    assert S["cast"].tara() == [("192.168.1.44", None)]
    assert S["webos"].tara() == [("192.168.1.40", None)]


# --- webOS ---

def test_webos_protokol_kimligi_yok_kapiya_bakar():
    assert S["webos"].ALAN is None
    assert S["webos"].kayitli({"mac": ["00:00:5e:00:53:0b"]}) is None
    assert S["webos"].yokla({}, "192.168.1.56",
                            SahteAg({("192.168.1.56", 3000)})) == (True, None)
    assert S["webos"].yokla({}, "192.168.1.56",
                            SahteAg({("192.168.1.56", 3001)})) == (True, None)
    assert S["webos"].yokla({}, "192.168.1.56", SahteAg()) == (False, None)


# --- Samsung klima ---

IZ = "ab" * 32


def test_klima_parmak_izi_yalniz_kapi_aciksa_okunur(monkeypatch):
    cagrilar = []

    def oku(adres, sertifika, kapi):
        cagrilar.append((adres, kapi))
        return IZ

    monkeypatch.setattr(sk, "parmak_izi_oku", oku)
    cihaz = {"parmak_izi": IZ.upper(), "port": 8890}
    assert S["samsung_klima"].kayitli(cihaz) == IZ
    assert S["samsung_klima"].kapi(cihaz) == 8890
    assert S["samsung_klima"].kapi({}) == 8888
    assert S["samsung_klima"].yokla(cihaz, "192.168.1.64", SahteAg()) == (
        False, None)
    assert cagrilar == []
    acik = SahteAg({("192.168.1.64", 8890)})
    assert S["samsung_klima"].yokla(cihaz, "192.168.1.64", acik) == (True, IZ)
    assert cagrilar == [("192.168.1.64", 8890)]


def test_klima_parmak_izi_okunamazsa_kimlik_bilinmiyor(monkeypatch):
    def patla(*a):
        raise sk.SamsungKlimaSertifikaHatasi("ac14k_m.pem yok")

    monkeypatch.setattr(sk, "parmak_izi_oku", patla)
    acik = SahteAg({("192.168.1.64", 8888)})
    assert S["samsung_klima"].yokla({}, "192.168.1.64", acik) == (True, None)


def test_klima_token_adi_adresten_turuyorsa_eski_ad_sabitlenir():
    s = S["samsung_klima"]
    assert s.ek_alanlar({"adres": "192.168.1.64"}, "192.168.1.64") == {
        "token_adi": "samsung_klima_token_192_168_1_64"}
    assert s.ek_alanlar({"token_adi": "elle_verilen"}, "192.168.1.64") == {}


def test_klima_adresi_degisince_servis_yeniden_kurulabiliyor(tmp_path):
    """Uctan uca: token adi kayitta yok (adresten turuyor) -> onarim adresi
    degistiriyor -> ogrenilenler dosyasiyla yeniden yuklenen kayittan surucu
    KURULABILIYOR (token adi eski adresten sabitlendi)."""
    from ev import kayit
    kayit_dosyasi = tmp_path / "cihazlar.json"
    kayit_dosyasi.write_text(json.dumps({"klima": {
        "ad": "Klima", "oda": "salon", "tur": "klima",
        "surucu": "samsung_klima", "adres": "192.168.1.64",
        "parmak_izi": IZ}}), encoding="utf-8")
    gizli = {"samsung_klima_token_192_168_1_64": "TOKEN-0123456789"}
    cihazlar, _ = kayit.yukle(kayit_dosyasi, tmp_path / "yok.json")
    suruculer = surucu.olustur(cihazlar, gizli)

    class TekAdaySatrateji(type(S["samsung_klima"])):
        def yokla(self, cihaz, adres, ag):
            return adres == "192.168.1.33", IZ

    def sahte_saglik():                          # aga cikmasin
        if cihazlar["klima"]["adres"] != "192.168.1.33":
            raise OSError("ulasilamadi")

    suruculer["klima"].saglik = sahte_saglik
    ag = ag_.Ag(benim_bul=lambda: "192.168.1.50", tablo_oku=dict,
                supurucu=lambda benim: None,
                kapi_dene=lambda adres, kapi: adres == "192.168.1.33",
                gecit_bul=lambda: None, durtucu=lambda adres: None)
    o = onarim.Onarici(cihazlar, suruculer, ag=ag,
                       kalici=kayit.Ogrenilen(cihaz_dosya=kayit_dosyasi),
                       stratejiler={"samsung_klima": TekAdaySatrateji()})
    sonuc = o.kos(zorla=True)["klima"]
    assert sonuc["durum"] == onarim.ONARILDI and sonuc["kalici"] is True

    yeniden, _ = kayit.yukle(kayit_dosyasi, tmp_path / "yok.json")
    assert yeniden["klima"]["adres"] == "192.168.1.33"
    assert yeniden["klima"]["token_adi"] == "samsung_klima_token_192_168_1_64"
    surucu.olustur(yeniden, gizli)               # ValueError yok
    # ogrenilen token adi olmasaydi kurulamazdi:
    with pytest.raises(ValueError):
        surucu.olustur({"klima": dict(yeniden["klima"], token_adi=None)},
                       gizli)


# --- miIO ---

def test_miio_selam_kimligi(monkeypatch):
    monkeypatch.setattr(kesfet, "miio_yokla", lambda adres: "0a1b2c3d")
    assert S["miio"].yokla({}, "192.168.1.40", SahteAg()) == (
        True, "0a1b2c3d")
    monkeypatch.setattr(kesfet, "miio_yokla", lambda adres: "")
    assert S["miio"].yokla({}, "192.168.1.40", SahteAg()) == (True, None)
    monkeypatch.setattr(kesfet, "miio_yokla", lambda adres: None)
    assert S["miio"].yokla({}, "192.168.1.40", SahteAg()) == (False, None)
    monkeypatch.setattr(kesfet, "miio_tara", lambda: [
        {"adres": "192.168.1.40", "kimlik": "0A1B2C3D"}])
    assert S["miio"].tara() == [("192.168.1.40", "0a1b2c3d")]
    assert S["miio"].kayitli({"miio_kimligi": "0A1B2C3D"}) == "0a1b2c3d"


# --- calisirken adres degisimi: surucu bir sonraki istekte yeni adrese gider

ESKI, YENI = "192.0.2.7", "192.0.2.23"


def test_wiz_adres_degisince_yeni_adrese_gonderir(monkeypatch):
    hedefler = []

    class SahteSoket:
        def __init__(self, *a):
            pass

        def settimeout(self, sn):
            pass

        def sendto(self, veri, hedef):
            hedefler.append(hedef)

        def recvfrom(self, boyut):
            return json.dumps({"result": {"state": True}}).encode(), None

        def close(self):
            pass

    monkeypatch.setattr(wiz.socket, "socket", SahteSoket)
    cihaz = {"adres": ESKI}
    s = wiz.WizSurucu(cihaz, {})
    s.durum()
    cihaz["adres"] = YENI
    s.durum()
    assert hedefler == [(ESKI, 38899), (YENI, 38899)]


def test_yeelight_adres_degisince_yeni_adrese_baglanir(monkeypatch):
    hedefler = []

    class Dosya:
        def readline(self):
            return b'{"result":["on","50","2","4000","0","0","0"]}\r\n'

        def close(self):
            pass

    class SahteSoket:
        def sendall(self, veri):
            pass

        def makefile(self, kip):
            return Dosya()

        def close(self):
            pass

    def baglan(hedef, timeout=None):
        hedefler.append(hedef)
        return SahteSoket()

    monkeypatch.setattr(yeelight.socket, "create_connection", baglan)
    monkeypatch.setattr(yeelight.time, "sleep", lambda sn: None)
    cihaz = {"adres": ESKI}
    s = yeelight.YeelightSurucu(cihaz, {})
    assert s.durum()["acik"] is True
    cihaz["adres"] = YENI
    s.durum()
    s.parlaklik(40)             # tek baglantili yol da yeni adrese gider
    assert hedefler == [(ESKI, 55443), (YENI, 55443), (YENI, 55443)]


def test_hue_adres_degisince_yeni_adrese_gider(monkeypatch):
    hedefler = []

    def http(adres, yontem, yol, **secenekler):
        hedefler.append(adres)
        return 200, {"data": [{"on": {"on": True}}], "errors": []}

    monkeypatch.setattr(hue, "http_istek", http)
    cihaz = {"adres": ESKI, "hue_id": "abc"}
    s = hue.HueSurucu(cihaz, {"hue_anahtar": "ANAHTAR0123456789"})
    s.durum()
    cihaz["adres"] = YENI
    s.durum()
    assert hedefler == [ESKI, YENI]


def test_cast_adres_degisince_yeni_adrese_baglanir(monkeypatch):
    hedefler = []

    def akis_ac(adres, port):
        hedefler.append((adres, port))
        raise cast.CastUlasilamadi("kapali")

    monkeypatch.setattr(cast, "akis_ac", akis_ac)
    cihaz = {"adres": ESKI}
    s = cast.CastSurucu(cihaz, {})
    assert s.durum() == {"acik": False, "ulasiliyor": False}
    cihaz["adres"] = YENI
    assert s.saglik() == "kapali"
    assert hedefler == [(ESKI, 8009), (YENI, 8009)]


def test_webos_adres_degisince_yeni_adrese_baglanir(monkeypatch):
    hedefler = []

    class Istemci:
        def __init__(self, adres, anahtar=None, connect_timeout=None):
            hedefler.append(adres)

        async def connect(self):
            pass

        async def disconnect(self):
            pass

    sahte = types.ModuleType("aiowebostv")
    sahte.WebOsClient = Istemci
    sahte.WebOsTvPairError = type("WebOsTvPairError", (Exception,), {})
    sahte.WebOsTvConnectionError = type("WebOsTvConnectionError",
                                        (Exception,), {})
    monkeypatch.setitem(sys.modules, "aiowebostv", sahte)
    monkeypatch.setattr(webos, "KAPANIS_BEKLEME_SN", 0)
    cihaz = {"adres": ESKI}
    s = webos.WebosSurucu(cihaz, {"webos_anahtar": "ANAHTAR"})
    s.saglik()
    cihaz["adres"] = YENI
    s.saglik()
    assert hedefler == [ESKI, YENI]


def test_klima_adres_degisince_yeni_adrese_ayni_tokenla_gider(monkeypatch):
    baglantilar, soketler = [], []
    yanit = json.dumps({"Devices": [{
        "id": "0", "Operation": {"power": "Off"},
        "Temperatures": [{"current": 22, "desired": 24}],
        "Mode": {"modes": ["Cool"], "options": []},
        "Wind": {"speedLevel": 0, "direction": "Fix"}}]}).encode()

    class SahteSoket:
        def __init__(self):
            self.giden, self.kalan = b"", [
                b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(yanit)
                + yanit]

        def sendall(self, veri):
            self.giden += veri

        def recv(self, boyut):
            return self.kalan.pop(0) if self.kalan else b""

        def getpeercert(self, binary_form=False):
            return b"sertifika"

        def settimeout(self, sn):
            pass

        def close(self):
            pass

    def baglan(adres, port, sertifika, zamanasimi):
        baglantilar.append(adres)
        soketler.append(SahteSoket())
        return soketler[-1]

    monkeypatch.setattr(sk, "_baglan", baglan)
    cihaz = {"adres": ESKI}            # token adi adresten turuyor
    s = sk.SamsungKlimaSurucu(
        cihaz, {sk.token_adi(ESKI): "TOKEN-0123456789"})
    assert s.durum()["acik"] is False
    cihaz["adres"] = YENI
    s.durum()
    assert baglantilar == [ESKI, YENI]
    # token adi surucude sabit: yeni adrese de ayni token gidiyor
    assert b"Authorization: Bearer TOKEN-0123456789" in soketler[1].giden
    assert ("Host: %s:8888" % YENI).encode() in soketler[1].giden


def test_miio_adres_degisince_yeni_adrese_gider(monkeypatch):
    hedefler = []

    def alisveris(adres, paket, zamanasimi):
        hedefler.append(adres)
        raise OSError("zaman asimi")

    monkeypatch.setattr(miio, "udp_alisveris", alisveris)
    cihaz = {"adres": ESKI, "token_adi": "t", "model": "zhimi.airp.meb1"}
    s = miio.MiioSurucu(cihaz, {"t": "00112233445566778899aabbccddeeff"})
    with pytest.raises(miio.MiioUlasilamadi):
        s.durum()
    cihaz["adres"] = YENI
    with pytest.raises(miio.MiioUlasilamadi):
        s.durum()
    assert set(hedefler) == {ESKI, YENI}
    assert hedefler[-1] == YENI and hedefler[0] == ESKI


def test_dreame_adres_degisince_yeni_adrese_gider(monkeypatch):
    """Dreame supurge miio tasimasini miras alir: adresi her istekte
    kayittan okur, onarim icin ek bir sey gerekmez."""
    from ev.suruculer import dreame

    hedefler = []

    def alisveris(adres, paket, zamanasimi):
        hedefler.append(adres)
        raise OSError("zaman asimi")

    monkeypatch.setattr(miio, "udp_alisveris", alisveris)
    cihaz = {"adres": ESKI, "token_adi": "t",
             "model": sorted(dreame.MODELLER)[0]}
    s = dreame.DreameSupurge(cihaz, {"t": "00112233445566778899aabbccddeeff"})
    with pytest.raises(miio.MiioUlasilamadi):
        s.saglik()
    cihaz["adres"] = YENI
    with pytest.raises(miio.MiioUlasilamadi):
        s.saglik()
    assert hedefler[0] == ESKI and hedefler[-1] == YENI
    assert set(hedefler) == {ESKI, YENI}
