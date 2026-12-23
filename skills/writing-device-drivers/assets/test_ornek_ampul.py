"""TEMPLATE tests for the ornek_ampul template driver (UDP, a light).

Copy to ev/tests/test_<your_name>.py and adapt. Same pattern as the
repository's driver tests: build the driver with a documentation address
(192.0.2.x), replace its single network method (`_gonder`) with a recorder,
then assert on what WOULD have been sent and on how answers are mapped.
One test runs the real `_gonder` against a fake socket class. No test may
open a socket; the fixture below turns any attempt into a failure instead
of a datagram on the home network.
"""
import json

import pytest

from ev import isik, surucu
from ev.suruculer import ornek_ampul

CIHAZ = {"ad": "Okuma lambası", "oda": "salon", "tur": "isik",
         "surucu": "ornek_ampul", "adres": "192.0.2.20", "takma_adlar": []}
BEYAZ = {"on": True, "bri": 40, "ct": 4000, "rgb": None}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr("urllib.request.urlopen", patla)


def _kur(monkeypatch, yanit=None, cihaz=CIHAZ):
    """Driver + the list of messages it tried to send."""
    s = ornek_ampul.OrnekAmpulSurucu(dict(cihaz), {})
    gidenler = []

    def sahte_gonder(mesaj):
        gidenler.append(mesaj)
        if isinstance(yanit, Exception):
            raise yanit
        if mesaj.get("cmd") == "get":
            return yanit if yanit is not None else dict(BEYAZ)
        return {"ok": True}

    monkeypatch.setattr(s, "_gonder", sahte_gonder)
    return s, gidenler


# --- the base contract: ac / kapat / durum / saglik ---

def test_ac_kapat_dogru_mesaj(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.ac()
    s.kapat()
    assert gidenler == [{"cmd": "set", "on": True},
                        {"cmd": "set", "on": False}]


def test_durum_beyaz_kipte(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    assert s.durum() == {"acik": True, "parlaklik": 40, "renk": None,
                         "renk_sicakligi": 4000}
    assert gidenler == [{"cmd": "get"}]


def test_durum_renk_kipinde_sicaklik_none(monkeypatch):
    # Of renk and renk_sicakligi, the one not in effect is None.
    s, _ = _kur(monkeypatch, yanit={"on": True, "bri": 70, "ct": 4000,
                                    "rgb": [128, 0, 0]})
    assert s.durum() == {"acik": True, "parlaklik": 70, "renk": "#ff0000",
                         "renk_sicakligi": None}


def test_durum_acik_hep_bool(monkeypatch):
    s, _ = _kur(monkeypatch, yanit={})
    assert s.durum() == {"acik": False, "parlaklik": None, "renk": None,
                         "renk_sicakligi": None}


def test_saglik_ulasamayinca_exception(monkeypatch):
    s, _ = _kur(monkeypatch, yanit=TimeoutError("timed out"))
    with pytest.raises(OSError):
        s.saglik()


def test_saglik_ulasinca_sessiz(monkeypatch):
    s, _ = _kur(monkeypatch)
    assert s.saglik() is None


def test_cihaz_hatasi_exception_olur():
    with pytest.raises(RuntimeError, match="overheated"):
        ornek_ampul._yanit_kontrol({"error": "overheated"})
    assert ornek_ampul._yanit_kontrol({"ok": True}) == {"ok": True}


# --- the light contract (ev/isik.py) ---

def test_parlaklik_acar_sinirlar_metin_sayi_kabul_eder(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    for deger in (40, 40.0, "55", 250, -3):
        s.parlaklik(deger)
    assert gidenler == [{"cmd": "set", "on": True, "bri": b}
                        for b in (40, 40, 55, 100, 1)]


def test_renk_sicakligi_acar_ve_sinirlar(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    for deger in (3000, "9000", 1000):
        s.renk_sicakligi(deger)
    assert gidenler == [{"cmd": "set", "on": True, "ct": k}
                        for k in (3000, 6500, 2700)]


def test_renk_yalniz_ton(monkeypatch):
    # "#400000" (dark red) is the same hue as "#ff0000".
    s, gidenler = _kur(monkeypatch)
    s.renk("#400000")
    s.renk("ff8800")
    assert gidenler == [{"cmd": "set", "on": True, "rgb": [255, 0, 0]},
                        {"cmd": "set", "on": True, "rgb": [255, 136, 0]}]


@pytest.mark.parametrize("eylem, deger", [
    ("parlaklik", "parlak"), ("renk_sicakligi", None),
    ("renk", "kirmizi"), ("renk", "#000000")])
def test_bozuk_deger_cihaza_gitmez(monkeypatch, eylem, deger):
    s, gidenler = _kur(monkeypatch)
    with pytest.raises(ValueError):
        getattr(s, eylem)(deger)
    assert gidenler == []


def test_kis_yukselt_acik_isikta_bir_adim(monkeypatch):
    s, gidenler = _kur(monkeypatch)             # on, 40
    s.parlaklik_kis()
    s.parlaklik_yukselt()
    assert [g for g in gidenler if g["cmd"] == "set"] == [
        {"cmd": "set", "on": True, "bri": 40 - isik.PARLAKLIK_ADIMI},
        {"cmd": "set", "on": True, "bri": 40 + isik.PARLAKLIK_ADIMI}]


def test_kis_kapali_isiga_dokunmaz_yukselt_yalniz_acar(monkeypatch):
    s, gidenler = _kur(monkeypatch, yanit=dict(BEYAZ, on=False))
    s.parlaklik_kis()
    assert [g for g in gidenler if g["cmd"] == "set"] == []
    s.parlaklik_yukselt()
    assert [g for g in gidenler if g["cmd"] == "set"] == [
        {"cmd": "set", "on": True}]


# --- how the upper layers see the driver ---

def test_surucu_kayitli_ve_aga_cikmadan_kurulur():
    nesneler = surucu.olustur({"lamba": dict(CIHAZ)}, {})
    assert isinstance(nesneler["lamba"], ornek_ampul.OrnekAmpulSurucu)


def test_eylem_metinle_cagrilir(monkeypatch):
    # HTTP, voice and routines all go through eylem(ad, deger).
    s, gidenler = _kur(monkeypatch)
    s.eylem("parlaklik", "15")
    s.eylem("kapat")
    assert gidenler == [{"cmd": "set", "on": True, "bri": 15},
                        {"cmd": "set", "on": False}]


def test_disariya_acik_eylemler_tam_bu_kadar():
    # Every public method is reachable from the network. This list is the
    # driver's whole remote surface; a helper that forgot its underscore
    # shows up here.
    s = ornek_ampul.OrnekAmpulSurucu(dict(CIHAZ), {})
    assert [e["ad"] for e in surucu.eylem_listesi(s)] == [
        "ac", "durum", "kapat", "parlaklik", "parlaklik_kis",
        "parlaklik_yukselt", "renk", "renk_sicakligi"]


def test_panel_gercek_araliklari_gorur():
    from ev import panel_bilgi
    s = ornek_ampul.OrnekAmpulSurucu(dict(CIHAZ), {})
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert bilgi["parlaklik"]["en_az"] == ornek_ampul.EN_AZ_PARLAKLIK
    assert (bilgi["renk_sicakligi"]["en_az"],
            bilgi["renk_sicakligi"]["en_cok"]) == ornek_ampul.KELVIN_ARALIGI
    assert bilgi["renk"]["tip"] == "renk"


# --- the registry record ---

def test_adres_yoksa_kurulmaz():
    kayit = {k: v for k, v in CIHAZ.items() if k != "adres"}
    with pytest.raises(ValueError, match="adres"):
        ornek_ampul.OrnekAmpulSurucu(kayit, {})


def test_gonder_adresi_ve_kapiyi_her_seferinde_kayittan_okur(monkeypatch):
    # Address repair rewrites cihaz["adres"] while the server runs; the very
    # next datagram must go to the new address. Here the real _gonder runs
    # and only the socket class is replaced.
    s = ornek_ampul.OrnekAmpulSurucu(dict(CIHAZ), {})
    gorulen = []

    class SahteSoket:
        def __init__(self, aile, tur):
            assert tur == ornek_ampul.socket.SOCK_DGRAM
            self.kayit = {}
            gorulen.append(self.kayit)

        def settimeout(self, sn):
            self.kayit["zamanasimi"] = sn

        def connect(self, hedef):
            self.kayit["hedef"] = hedef

        def send(self, veri):
            self.kayit["giden"] = json.loads(veri.decode("utf-8"))

        def recv(self, boy):
            return json.dumps(BEYAZ).encode("utf-8")

        def close(self):
            self.kayit["kapandi"] = True

    monkeypatch.setattr(ornek_ampul.socket, "socket", SahteSoket)
    s.durum()
    s.cihaz["adres"] = "192.0.2.77"
    s.cihaz["port"] = 40000
    s.durum()
    assert [k["hedef"] for k in gorulen] == [
        ("192.0.2.20", ornek_ampul.PORT), ("192.0.2.77", 40000)]
    assert all(k["zamanasimi"] == ornek_ampul.ZAMANASIMI_SN
               and k["giden"] == {"cmd": "get"} and k["kapandi"]
               for k in gorulen)
