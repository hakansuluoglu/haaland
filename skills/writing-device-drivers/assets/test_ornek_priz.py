"""TEMPLATE tests for the ornek_priz template driver.

Copy to ev/tests/test_<your_name>.py and adapt. The pattern is the one the
repository's driver tests use: build the driver with a documentation
address (192.0.2.x), replace its single network method with a recorder,
then assert on what WOULD have been sent and on how answers are mapped.
No test may open a socket; the fixture below turns any attempt into a
failure instead of a packet on the home network.
"""
import pytest

from ev import surucu
from ev.suruculer import ornek_priz

CIHAZ = {"ad": "Ütü prizi", "oda": "salon", "tur": "priz",
         "surucu": "ornek_priz", "adres": "192.0.2.10", "takma_adlar": []}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr("urllib.request.urlopen", patla)


def _kur(monkeypatch, yanit=None, cihaz=CIHAZ, gizli=None):
    """Driver + the list of requests it tried to send."""
    s = ornek_priz.OrnekPrizSurucu(dict(cihaz), gizli or {})
    gidenler = []

    def sahte_istek(yontem, yol, govde=None):
        gidenler.append((yontem, yol, govde))
        if isinstance(yanit, Exception):
            raise yanit
        return yanit if yanit is not None else {"ok": True}

    monkeypatch.setattr(s, "_istek", sahte_istek)
    return s, gidenler


# --- the base contract: ac / kapat / durum / saglik ---

def test_ac_dogru_istek(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.ac()
    assert gidenler == [("POST", "/relay", {"on": True})]


def test_kapat_dogru_istek(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.kapat()
    assert gidenler == [("POST", "/relay", {"on": False})]


def test_durum_alanlari(monkeypatch):
    s, gidenler = _kur(monkeypatch,
                       yanit={"relay": True, "power_w": 12.5, "led": 40})
    assert s.durum() == {"acik": True, "guc_w": 12.5, "led": 40}
    assert gidenler == [("GET", "/status", None)]


def test_durum_acik_hep_bool(monkeypatch):
    # A missing or odd "relay" must not leak into the panel as a non-bool.
    s, _ = _kur(monkeypatch, yanit={})
    assert s.durum()["acik"] is False


def test_saglik_ulasamayinca_exception(monkeypatch):
    s, _ = _kur(monkeypatch, yanit=OSError("timed out"))
    with pytest.raises(OSError):
        s.saglik()


def test_saglik_ulasinca_sessiz(monkeypatch):
    s, _ = _kur(monkeypatch, yanit={"relay": False})
    assert s.saglik() is None


def test_cihaz_hatasi_exception_olur():
    with pytest.raises(RuntimeError, match="overheated"):
        ornek_priz._yanit_kontrol({"error": "overheated"})
    assert ornek_priz._yanit_kontrol({"ok": True}) == {"ok": True}


# --- a typed action: clamping, text numbers, bad input ---

def test_led_sinirlanir_ve_metin_sayi_kabul_eder(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.led(250)
    s.led(-3)
    s.led("40")
    assert [g[2] for g in gidenler] == [{"level": 100}, {"level": 0},
                                        {"level": 40}]


def test_led_bozuk_deger_cihaza_gitmez(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    with pytest.raises(ValueError):
        s.led("parlak")
    assert gidenler == []


# --- how the upper layers see the driver ---

def test_surucu_kayitli_ve_aga_cikmadan_kurulur():
    nesneler = surucu.olustur({"utu": dict(CIHAZ)}, {})
    assert isinstance(nesneler["utu"], ornek_priz.OrnekPrizSurucu)


def test_eylem_metinle_cagrilir(monkeypatch):
    # HTTP, voice and routines all go through eylem(ad, deger).
    s, gidenler = _kur(monkeypatch)
    s.eylem("led", "15")
    s.eylem("kapat")
    assert gidenler == [("POST", "/led", {"level": 15}),
                        ("POST", "/relay", {"on": False})]


def test_disariya_acik_eylemler_tam_bu_kadar():
    # Every public method is reachable from the network. This list is the
    # driver's whole remote surface; a helper that forgot its underscore
    # shows up here.
    s = ornek_priz.OrnekPrizSurucu(dict(CIHAZ), {})
    assert [e["ad"] for e in surucu.eylem_listesi(s)] == [
        "ac", "durum", "kapat", "led"]


def test_led_panelde_surgu():
    from ev import panel_bilgi
    s = ornek_priz.OrnekPrizSurucu(dict(CIHAZ), {})
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert bilgi["led"]["tip"] == "aralik"
    assert (bilgi["led"]["en_az"], bilgi["led"]["en_cok"]) == (0, 100)


# --- secrets and the registry record ---

def test_adres_yoksa_kurulmaz():
    kayit = {k: v for k, v in CIHAZ.items() if k != "adres"}
    with pytest.raises(ValueError, match="adres"):
        ornek_priz.OrnekPrizSurucu(kayit, {})


def test_token_adi_var_sir_yoksa_kurulmaz_ve_araci_soyler():
    kayit = dict(CIHAZ, token_adi="ornek_priz_token_utu")
    with pytest.raises(ValueError) as bilgi:
        ornek_priz.OrnekPrizSurucu(kayit, {})
    assert "ornek_priz_token_utu" in str(bilgi.value)
    assert "ev.arac.ornek_priz_esle" in str(bilgi.value)


def test_istek_adresi_her_seferinde_kayittan_okur(monkeypatch):
    # Address repair rewrites cihaz["adres"] while the server runs; the very
    # next request must go to the new address. Here the real _istek runs and
    # only urlopen is replaced.
    kayit = dict(CIHAZ, token_adi="ornek_priz_token_utu")
    s = ornek_priz.OrnekPrizSurucu(kayit, {"ornek_priz_token_utu": "S3CR3T"})
    gorulen = []

    class Yanit:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"relay": false}'

    def sahte_urlopen(istek, timeout):
        gorulen.append((istek.full_url, istek.get_header("X-token"), timeout))
        return Yanit()

    monkeypatch.setattr("urllib.request.urlopen", sahte_urlopen)
    s.durum()
    kayit_canli = s.cihaz
    kayit_canli["adres"] = "192.0.2.77"
    s.durum()
    assert gorulen == [
        ("http://192.0.2.10:80/status", "S3CR3T", ornek_priz.ZAMANASIMI_SN),
        ("http://192.0.2.77:80/status", "S3CR3T", ornek_priz.ZAMANASIMI_SN)]
