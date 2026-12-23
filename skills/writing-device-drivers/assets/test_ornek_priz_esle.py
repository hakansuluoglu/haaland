"""TEMPLATE tests for the ornek_priz_esle template pairing tool: a fake
plug, temporary files, no network, no waiting."""
import json
import stat

import pytest

from ev.arac import ornek_priz_esle as esle

TOKEN = "GIZLI-priz-token-0123456789"
ADRES = "192.0.2.10"


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("urllib.request.urlopen", patla)


class SahtePriz:
    """Stands in for ornek_priz.http_istek. dugme: on which pairing request
    the button counts as pressed (None = never)."""

    def __init__(self, dugme=1, hata=None):
        self.dugme, self.hata, self.istekler = dugme, hata, []

    def __call__(self, adres, port, yontem, yol, govde=None, token=None):
        self.istekler.append((adres, yontem, yol))
        if self.hata:
            raise self.hata
        if self.dugme is not None and len(self.istekler) >= self.dugme:
            return {"token": TOKEN}
        raise RuntimeError("priz hata: button not pressed")


class Saat:
    """A clock that only moves when the tool sleeps."""

    def __init__(self):
        self.an = 0.0

    def __call__(self):
        return self.an

    def bekle(self, sn):
        self.an += sn


def _kos(tmp_path, priz, kimlik="utu_prizi"):
    satirlar, saat = [], Saat()
    kod = esle.calistir(ADRES, kimlik, gizli_dosya=tmp_path / "gizli.json",
                        istek=priz, bekle=saat.bekle, saat=saat,
                        yaz=satirlar.append)
    return kod, "\n".join(satirlar)


def test_eslesir_token_dosyaya_yazilir_ekrana_yazilmaz(tmp_path):
    (tmp_path / "gizli.json").write_text(json.dumps({"ntfy_konu": "x"}))
    kod, cikti = _kos(tmp_path, SahtePriz(dugme=3))
    assert kod == 0
    gizli = json.loads((tmp_path / "gizli.json").read_text())
    assert gizli == {"ntfy_konu": "x", "ornek_priz_token_utu_prizi": TOKEN}
    assert TOKEN not in cikti
    kip = stat.S_IMODE((tmp_path / "gizli.json").stat().st_mode)
    assert kip == 0o600


def test_basilan_taslak_surucuyu_kurar(tmp_path):
    from ev import surucu
    kod, cikti = _kos(tmp_path, SahtePriz())
    taslak = json.loads(cikti[cikti.index("{"):])
    assert taslak["utu_prizi"]["adres"] == ADRES
    gizli = json.loads((tmp_path / "gizli.json").read_text())
    surucu.olustur(taslak, gizli)       # the pasted record + secret suffice


def test_dugmeye_basilmazsa_sure_dolar_ve_hicbir_sey_yazilmaz(tmp_path):
    priz = SahtePriz(dugme=None)
    kod, cikti = _kos(tmp_path, priz)
    assert kod == 1
    assert not (tmp_path / "gizli.json").exists()
    assert len(priz.istekler) == esle.SURE_SN // esle.ARALIK_SN + 1
    assert "ev.arac.ornek_priz_esle" in cikti


def test_ulasilamayan_priz_durust_hata(tmp_path):
    kod, cikti = _kos(tmp_path, SahtePriz(hata=OSError("timed out")))
    assert kod == 1
    assert "timed out" in cikti
    assert not (tmp_path / "gizli.json").exists()


def test_bozuk_gizli_dosyasi_dugmeden_once_yakalanir(tmp_path):
    (tmp_path / "gizli.json").write_text("{bozuk")
    priz = SahtePriz()
    kod, _ = _kos(tmp_path, priz)
    assert kod == 1
    assert priz.istekler == []


def test_main_argumanlari_iletir(monkeypatch):
    gelen = {}
    monkeypatch.setattr(esle, "calistir",
                        lambda adres, kimlik, port: gelen.update(
                            adres=adres, kimlik=kimlik, port=port) or 0)
    assert esle.main(["--adres", ADRES, "--kimlik", "utu_prizi"]) == 0
    assert gelen == {"adres": ADRES, "kimlik": "utu_prizi", "port": 80}
