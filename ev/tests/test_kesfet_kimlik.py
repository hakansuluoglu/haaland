"""Kimlik yoklamalari (adres onarimi icin) — sahte soru/yanitla, gercek ag
YOK. Her islevin ag dikisi disaridan verilir; verilmeyen yol patlar."""
import json

import pytest

from ev.arac import kesfet
from ev.suruculer import miio, samsung_klima as sk


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)


def _sor(yanit, cagrilar=None):
    def sor(adres, kapi, veri):
        if cagrilar is not None:
            cagrilar.append((adres, kapi, veri))
        return yanit
    return sor


# --- WiZ ---

def test_wiz_yokla_mac_dondurur_ve_yalniz_durum_sorar():
    cagrilar = []
    yanit = json.dumps({"method": "getPilot", "env": "pro", "result": {
        "mac": "00005e005391", "rssi": -60, "state": True}}).encode()
    assert kesfet.wiz_yokla("192.0.2.7", _sor(yanit, cagrilar)) \
        == "00005e005391"
    (adres, kapi, veri), = cagrilar
    assert (adres, kapi) == ("192.0.2.7", 38899)
    assert json.loads(veri) == {"method": "getPilot", "params": {}}


def test_wiz_yokla_yanit_yoksa_none():
    assert kesfet.wiz_yokla("192.0.2.7", _sor(None)) is None


@pytest.mark.parametrize("yanit", [
    b"HTTP/1.1 200 OK", b"[1, 2]", b'{"error": {"code": -32601}}',
    b"\xff\xfe"])
def test_wiz_yokla_wiz_olmayan_yanit_none(yanit):
    assert kesfet.wiz_yokla("192.0.2.7", _sor(yanit)) is None


def test_wiz_yokla_mac_bildirmeyen_ampul_bos_metin():
    yanit = json.dumps({"result": {"state": False}}).encode()
    assert kesfet.wiz_yokla("192.0.2.7", _sor(yanit)) == ""


# --- Yeelight ---

SSDP_YEELIGHT = ("HTTP/1.1 200 OK\r\nCache-Control: max-age=3600\r\n"
                 "Location: yeelight://192.0.2.12:55443\r\n"
                 "Server: POSIX UPnP/1.0 YGLC/1\r\n"
                 "id: 0x00000000000053AF\r\nmodel: color\r\n"
                 "fw_ver: 18\r\npower: on\r\n\r\n")


def test_yeelight_ara_kimligi_de_dondurur_yineleneni_atar():
    def gonder_al(istek):
        assert "wifi_bulb" in istek
        return [("192.0.2.12", SSDP_YEELIGHT), ("192.0.2.12", SSDP_YEELIGHT),
                ("192.0.2.13", "HTTP/1.1 200 OK\r\nmodel: mono\r\n\r\n")]

    assert kesfet.yeelight_ara(gonder_al) == [
        {"adres": "192.0.2.12", "model": "color",
         "kimlik": "0x00000000000053af"},
        {"adres": "192.0.2.13", "model": "mono", "kimlik": None}]


def test_yeelight_tara_eski_bicimi_korur():
    assert kesfet.yeelight_tara(lambda istek: [("192.0.2.12", SSDP_YEELIGHT)]) \
        == [{"adres": "192.0.2.12", "model": "color"}]


def test_yeelight_yokla_ampule_dogrudan_sorar():
    cagrilar = []
    kimlik = kesfet.yeelight_yokla(
        "192.0.2.12", _sor(SSDP_YEELIGHT.encode(), cagrilar))
    assert kimlik == "0x00000000000053af"
    (adres, kapi, veri), = cagrilar
    assert (adres, kapi) == ("192.0.2.12", 1982)
    assert veri.startswith(b"M-SEARCH * HTTP/1.1\r\n") and b"wifi_bulb" in veri


def test_yeelight_yokla_yanit_yok_ve_kimliksiz_yanit():
    assert kesfet.yeelight_yokla("192.0.2.12", _sor(None)) is None
    assert kesfet.yeelight_yokla(
        "192.0.2.12", _sor(b"HTTP/1.1 200 OK\r\nmodel: mono\r\n\r\n")) == ""


# --- webOS ---

def test_webos_tara_yalniz_webos_yanitlarini_alir():
    istekler = []

    def gonder_al(istek):
        istekler.append(istek)
        return [("192.0.2.26", "HTTP/1.1 200 OK\r\nST: urn:lge-com:service:"
                               "webos-second-screen:1\r\nSERVER: WebOS/4.1.0 "
                               "UPnP/1.0\r\n\r\n"),
                ("192.0.2.26", "HTTP/1.1 200 OK\r\nSERVER: WebOS\r\n\r\n"),
                ("192.0.2.99", "HTTP/1.1 200 OK\r\nSERVER: Linux UPnP/1.0 "
                               "Sonos\r\n\r\n")]

    assert kesfet.webos_tara(gonder_al) == [{"adres": "192.0.2.26"}]
    assert "ST: urn:lge-com:service:webos-second-screen:1" in istekler[0]
    assert "HOST: 239.255.255.250:1900" in istekler[0]


def test_webos_tara_varsayilan_dikis_1900e_sorar(monkeypatch):
    hedefler = []

    def sahte_yayin(istek, hedef=None):
        hedefler.append(hedef)
        return []

    monkeypatch.setattr(kesfet, "_ssdp_yayin", sahte_yayin)
    assert kesfet.webos_tara() == []
    assert hedefler == [("239.255.255.250", 1900)]


# --- Cast ---

def _http(yanit):
    def http(adres, yol):
        if isinstance(yanit, BaseException):
            raise yanit
        return yanit
    return http


def test_cast_kimlikleri_device_info_icinden_okur():
    http = _http((200, {"name": "Soundbar", "device_info": {
        "ssdp_udn": "UUID:1F2E3D4C-5b6a-7988-0011-223344556677",
        "mac_address": "A4:B5:C6:D7:E8:F9", "model_name": "HW-Q800C"}}))
    assert kesfet.cast_kimlikleri("192.0.2.17", http=http) == {
        "ssdp_udn": "1f2e3d4c5b6a79880011223344556677",
        "mac_address": "a4b5c6d7e8f9"}


def test_cast_kimlikleri_ust_duzey_alanlari_da_kabul_eder():
    http = _http((200, {"name": "x", "ssdp_udn": "abc-def",
                        "device_info": "bozuk"}))
    assert kesfet.cast_kimlikleri("192.0.2.17", http=http) == {
        "ssdp_udn": "abcdef"}


def test_cast_kimlikleri_kimlik_alani_yoksa_bos_sozluk():
    http = _http((200, {"name": "x", "device_info": {"model_name": "m"}}))
    assert kesfet.cast_kimlikleri("192.0.2.17", http=http) == {}


@pytest.mark.parametrize("yanit", [(404, None), (200, None), (200, []),
                                   (200, {"device_info": {}})])
def test_cast_kimlikleri_cast_degilse_none(yanit):
    assert kesfet.cast_kimlikleri("192.0.2.17", http=_http(yanit)) is None


def test_cast_kimlikleri_ulasilamayan_adres_oserror():
    with pytest.raises(OSError):
        kesfet.cast_kimlikleri("192.0.2.17",
                               http=_http(ConnectionRefusedError("kapali")))


def test_cast_yokla_eski_bicimi_korur():
    http = _http((200, {"name": "Soundbar", "device_info": {
        "ssdp_udn": "abc", "model_name": "HW-Q800C",
        "manufacturer": "Samsung"}}))
    assert kesfet.cast_yokla("192.0.2.17", http=http) == {
        "adres": "192.0.2.17", "ad": "Soundbar", "model": "HW-Q800C",
        "uretici": "Samsung", "ekran": None}


# --- miIO ---

KIMLIK = bytes.fromhex("0a1b2c3d")


def _merhaba_yaniti(kimlik=KIMLIK, damga=1234):
    return (bytes.fromhex("21310020") + bytes(4) + kimlik
            + damga.to_bytes(4, "big") + b"\xff" * 16)


def test_miio_yokla_selam_yanitindan_kimlik():
    cagrilar = []
    assert kesfet.miio_yokla("192.0.2.40",
                             _sor(_merhaba_yaniti(), cagrilar)) == "0a1b2c3d"
    assert cagrilar == [("192.0.2.40", 54321, miio.MERHABA)]


def test_miio_yokla_yanit_yoksa_none_bozuksa_bos():
    assert kesfet.miio_yokla("192.0.2.40", _sor(None)) is None
    assert kesfet.miio_yokla("192.0.2.40", _sor(b"miio degil")) == ""
    # kimlik doldurulmamis (kurulmamis cihaz): kimlik sayilmaz
    assert kesfet.miio_yokla(
        "192.0.2.40", _sor(_merhaba_yaniti(b"\xff" * 4))) == ""


def test_miio_tara_yayin_yanitlarini_toplar():
    gonderilen = []

    def gonder_al(veri):
        gonderilen.append(veri)
        return [("192.0.2.40", _merhaba_yaniti()),
                ("192.0.2.40", _merhaba_yaniti()),          # yinelenen
                ("192.0.2.41", _merhaba_yaniti(bytes.fromhex("00112233"))),
                ("192.0.2.42", b"baska bir sey"),
                ("192.0.2.43", _merhaba_yaniti(bytes(4)))]  # kimliksiz

    assert kesfet.miio_tara(gonder_al) == [
        {"adres": "192.0.2.40", "kimlik": "0a1b2c3d"},
        {"adres": "192.0.2.41", "kimlik": "00112233"}]
    assert gonderilen == [miio.MERHABA]


# --- Samsung klima: parmak izi (yalniz el sikismasi) ---

class SahteSoket:
    def __init__(self, der):
        self.der, self.giden, self.kapandi = der, b"", False

    def getpeercert(self, binary_form=False):
        assert binary_form is True
        return self.der

    def sendall(self, veri):
        self.giden += veri

    def close(self):
        self.kapandi = True


def test_parmak_izi_oku_istek_gondermeden_sertifikayi_okur(monkeypatch):
    soketler, baglantilar = [], []

    def baglan(adres, port, sertifika, zamanasimi):
        baglantilar.append((adres, port, sertifika, zamanasimi))
        soketler.append(SahteSoket(b"klima-sertifikasi"))
        return soketler[-1]

    monkeypatch.setattr(sk, "_baglan", baglan)
    iz = sk.parmak_izi_oku("192.0.2.6", sertifika="/tmp/ac14k_m.pem")
    assert iz == sk.parmak_izi_hesapla(b"klima-sertifikasi")
    assert baglantilar == [("192.0.2.6", 8888, "/tmp/ac14k_m.pem",
                            sk.PARMAK_IZI_ZAMANASIMI_SN)]
    assert soketler[0].giden == b""          # token/istek hic yazilmadi
    assert soketler[0].kapandi is True


def test_parmak_izi_oku_baglanamazsa_hata_yukari(monkeypatch):
    def baglan(*a):
        raise ConnectionRefusedError("kapali")

    monkeypatch.setattr(sk, "_baglan", baglan)
    with pytest.raises(OSError):
        sk.parmak_izi_oku("192.0.2.6", sertifika="/tmp/ac14k_m.pem")
