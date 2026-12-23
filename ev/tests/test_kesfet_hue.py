"""kesfet: Hue koprusu bulma — sahte mDNS + sahte HTTP, gercek ag YOK."""
import pytest

from ev.arac import kesfet
from ev.suruculer import hue

AYAR = {"name": "Philips hue", "datastoreversion": "172",
        "swversion": "1972004020", "apiversion": "1.78.0",
        "mac": "00:17:88:12:34:56", "bridgeid": "001788FFFE123456",
        "factorynew": False, "replacesbridgeid": None, "modelid": "BSB002",
        "starterkitid": ""}
MDNS_YANITI = b"\x48\x55\x84\x00...\x04_hue\x04_tcp\x05local\x00..."


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("http.client.HTTPSConnection.connect", patla)
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)


def _http(yanitlar):
    """yanitlar: {dogrula: (kod, govde) | Exception}; cagrilari kaydeder."""
    cagrilar = []

    def sahte(adres, yontem, yol, govde=None, anahtar=None,
              kopru_kimligi=None, dogrula=True):
        cagrilar.append((adres, yontem, yol, anahtar, dogrula))
        sonuc = yanitlar[dogrula]
        if isinstance(sonuc, Exception):
            raise sonuc
        return sonuc
    return sahte, cagrilar


def test_mdns_sorgusu_paketi():
    paket = kesfet.mdns_sorgusu("_hue._tcp.local")
    # baslik: kimlik, bayrak 0 (sorgu), 1 soru, 0 yanit/yetki/ek
    assert paket[2:12] == b"\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    # soru: etiketler + PTR (12) + IN sinifi, "tek yayin yanit" biti acik
    assert paket[12:] == (b"\x04_hue\x04_tcp\x05local\x00"
                          b"\x00\x0c\x80\x01")


def test_hue_yokla_kopruyu_tanir():
    http, cagrilar = _http({True: (200, AYAR)})
    assert kesfet.hue_yokla("192.0.2.10", http=http) == {
        "adres": "192.0.2.10", "kopru_kimligi": "001788fffe123456",
        "ad": "Philips hue", "model": "BSB002", "api": "1.78.0",
        "tls_sorunu": None}
    # anahtarsiz, dogrulamali, herkese acik ayar ucu
    assert cagrilar == [("192.0.2.10", "GET", "/api/0/config", None, True)]


@pytest.mark.parametrize("yanit", [
    (200, {"name": "baska bir cihaz"}),      # bridgeid yok: Hue taklidi/baska
    (404, None), (200, None), (200, ["liste"])])
def test_hue_yokla_hue_olmayana_none(yanit):
    http, _ = _http({True: yanit})
    assert kesfet.hue_yokla("192.0.2.11", http=http) is None


def test_hue_yokla_ilk_yol_tutmazsa_ikinciyi_dener():
    yollar = []

    def http(adres, yontem, yol, **k):
        yollar.append(yol)
        return (200, AYAR) if yol == "/api/config" else (404, None)

    bilgi = kesfet.hue_yokla("192.0.2.10", http=http)
    assert bilgi["kopru_kimligi"] == "001788fffe123456"
    assert yollar == ["/api/0/config", "/api/config"]


def test_hue_yokla_sertifika_tutmazsa_kimligi_yine_ogrenir():
    # Kopru orada ama zincir dogrulanamadi: "bulunamadi" demek yaniltir.
    # Herkese acik ayar dogrulamasiz okunur (sir gitmez), sorun bildirilir.
    http, cagrilar = _http({
        True: hue.HueSertifikaHatasi("self-signed certificate"),
        False: (200, AYAR)})
    bilgi = kesfet.hue_yokla("192.0.2.10", http=http)
    assert bilgi["kopru_kimligi"] == "001788fffe123456"
    assert "self-signed" in bilgi["tls_sorunu"]
    assert [c[4] for c in cagrilar] == [True, False]
    assert all(c[3] is None for c in cagrilar)


def test_hue_yokla_ulasilamazsa_oserror():
    http, _ = _http({True: OSError("connection refused")})
    with pytest.raises(OSError):
        kesfet.hue_yokla("192.0.2.12", http=http)


def test_hue_tara_yanit_verenleri_yoklar():
    cevaplar = [("192.0.2.10", MDNS_YANITI),
                ("192.0.2.10", MDNS_YANITI),          # ayni kopru iki kez
                ("192.0.2.20", b"alakasiz bir paket"),  # hue hizmeti degil
                ("192.0.2.30", MDNS_YANITI),          # yoklamada patlar
                ("192.0.2.40", MDNS_YANITI)]          # hue degilmis
    gonderilen, yoklanan = [], []

    def sahte_gonder_al(paket):
        gonderilen.append(paket)
        return cevaplar

    def sahte_yokla(adres):
        yoklanan.append(adres)
        if adres == "192.0.2.30":
            raise OSError("timed out")
        if adres == "192.0.2.40":
            return None
        return {"adres": adres, "kopru_kimligi": "001788fffe123456"}

    bulunan = kesfet.hue_tara(sahte_gonder_al, sahte_yokla)
    assert bulunan == [{"adres": "192.0.2.10",
                        "kopru_kimligi": "001788fffe123456"}]
    assert gonderilen == [kesfet.mdns_sorgusu("_hue._tcp.local")]
    assert yoklanan == ["192.0.2.10", "192.0.2.30", "192.0.2.40"]


def test_hue_tara_kimse_yanit_vermezse_bos():
    assert kesfet.hue_tara(lambda paket: [], lambda adres: 1 / 0) == []


def test_main_hue_adresi_yoklar(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["kesfet", "--hue-adres", "192.0.2.10"])
    monkeypatch.setattr(kesfet, "hue_yokla", lambda adres: {
        "adres": adres, "kopru_kimligi": "001788fffe123456",
        "ad": "Philips hue", "model": "BSB002", "api": "1.78.0",
        "tls_sorunu": None})
    kesfet.main()
    cikti = capsys.readouterr().out
    assert "192.0.2.10" in cikti and "001788fffe123456" in cikti
    assert "BSB002" in cikti


def test_main_hue_adresinde_kopru_yoksa_soyler(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["kesfet", "--hue-adres", "192.0.2.11"])

    def ulasilamaz(adres):
        raise OSError("timed out")

    monkeypatch.setattr(kesfet, "hue_yokla", ulasilamaz)
    kesfet.main()
    assert "bulunamad" in capsys.readouterr().out
