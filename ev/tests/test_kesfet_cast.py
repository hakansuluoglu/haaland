"""kesfet: Cast alicisi (soundbar) bulma — sahte mDNS + sahte HTTP, gercek
ag YOK."""
import pytest

from ev.arac import kesfet

# 8008/setup/eureka_info?params=name,device_info yanitinin kullandigimiz
# alanlari (alan adlari: pychromecast dial.py)
BILGI = {"name": "Living Room speaker",
         "device_info": {"manufacturer": "Samsung", "model_name": "Q800C",
                         "capabilities": {"display_supported": False}}}
MDNS_YANITI = b"\x48\x55\x84\x00...\x0b_googlecast\x04_tcp\x05local\x00..."


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("http.client.HTTPConnection.connect", patla)
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)


def _http(yanit):
    cagrilar = []

    def sahte(adres, yol):
        cagrilar.append((adres, yol))
        if isinstance(yanit, Exception):
            raise yanit
        return yanit
    return sahte, cagrilar


def test_cast_yokla_aliciyi_tanir():
    http, cagrilar = _http((200, BILGI))
    assert kesfet.cast_yokla("192.0.2.17", http=http) == {
        "adres": "192.0.2.17", "ad": "Living Room speaker",
        "model": "Q800C", "uretici": "Samsung", "ekran": False}
    assert cagrilar == [
        ("192.0.2.17", "/setup/eureka_info?params=name,device_info")]


def test_cast_yokla_eksik_bilgiyle_de_calisir():
    http, _ = _http((200, {"name": "Hoparlor"}))
    assert kesfet.cast_yokla("192.0.2.17", http=http) == {
        "adres": "192.0.2.17", "ad": "Hoparlor", "model": None,
        "uretici": None, "ekran": None}


@pytest.mark.parametrize("yanit", [
    (404, None), (200, None), (200, ["liste"]),
    (200, {"baska": "cihaz"})])                 # name yok: Cast degil
def test_cast_yokla_cast_olmayana_none(yanit):
    http, _ = _http(yanit)
    assert kesfet.cast_yokla("192.0.2.17", http=http) is None


def test_cast_yokla_bozuk_cihaz_bilgisi_patlatmaz():
    http, _ = _http((200, {"name": "x", "device_info": "bozuk"}))
    sonuc = kesfet.cast_yokla("192.0.2.17", http=http)
    assert sonuc["ad"] == "x" and sonuc["model"] is None


def test_cast_yokla_ulasilamayan_adres_oserror():
    http, _ = _http(ConnectionRefusedError("kapali"))
    with pytest.raises(OSError):
        kesfet.cast_yokla("192.0.2.17", http=http)


def test_cast_tara_mdns_adaylarini_yoklar():
    sorgular = []

    def gonder_al(paket):
        sorgular.append(paket)
        return [("192.0.2.17", MDNS_YANITI),
                ("192.0.2.17", MDNS_YANITI),               # yinelenen yanit
                ("192.0.2.50", b"\x00...\x04_hue\x04_tcp"),  # baska hizmet
                ("192.0.2.60", MDNS_YANITI),               # yoklamada patlar
                ("192.0.2.70", MDNS_YANITI)]               # Cast cikmaz

    def yokla(adres):
        if adres == "192.0.2.60":
            raise OSError("ulasilamadi")
        if adres == "192.0.2.70":
            return None
        return {"adres": adres, "ad": "Living Room speaker",
                "model": "Q800C", "uretici": "Samsung", "ekran": False}

    bulunan = kesfet.cast_tara(gonder_al, yokla)
    assert [c["adres"] for c in bulunan] == ["192.0.2.17"]
    assert sorgular == [kesfet.mdns_sorgusu("_googlecast._tcp.local")]


def test_cast_taslagi_yapistirilabilir_kayit():
    bilgi = {"adres": "192.0.2.17", "ad": "Living Room speaker",
             "model": "Q800C", "uretici": "Samsung", "ekran": False}
    assert kesfet.cast_taslagi(bilgi) == {
        "ad": "Living Room speaker", "takma_adlar": [], "oda": "DOLDUR",
        "tur": "soundbar", "surucu": "cast", "adres": "192.0.2.17"}
    # ekranli Cast cihazi (TV, Nest Hub) soundbar diye onerilmez
    assert kesfet.cast_taslagi({**bilgi, "ekran": True})["tur"] == "diger"


def test_cast_satiri_okunur():
    satir = kesfet._cast_satiri({"adres": "192.0.2.17", "ad": "Salon",
                                 "model": "Q800C", "uretici": "Samsung",
                                 "ekran": False})
    assert "192.0.2.17" in satir and "Q800C" in satir and "Salon" in satir
