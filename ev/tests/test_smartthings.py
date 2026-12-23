import pytest

from ev.suruculer import smartthings

CIHAZ = {"ad": "Soundbar", "oda": "salon", "tur": "soundbar",
         "surucu": "smartthings", "st_id": "abc-123", "takma_adlar": []}
GIZLI = {"smartthings_token": "TKN"}


def _kur(monkeypatch, yanit=None):
    s = smartthings.SmartthingsSurucu(CIHAZ, GIZLI)
    istekler = []

    def sahte_http(yontem, yol, govde=None):
        istekler.append((yontem, yol, govde))
        return yanit if yanit is not None else {}

    monkeypatch.setattr(s, "_http", sahte_http)
    return s, istekler


def _komut(istek):
    return istek[2]["commands"][0]


def test_ac(monkeypatch):
    s, istekler = _kur(monkeypatch)
    s.ac()
    yontem, yol, _ = istekler[0]
    assert (yontem, yol) == ("POST", "/devices/abc-123/commands")
    assert _komut(istekler[0]) == {"component": "main",
                                   "capability": "switch", "command": "on"}


def test_ses_sinirlanir(monkeypatch):
    s, istekler = _kur(monkeypatch)
    s.ses(150)
    k = _komut(istekler[0])
    assert k["capability"] == "audioVolume"
    assert k["command"] == "setVolume"
    assert k["arguments"] == [100]


def test_ses_kis_mevcut_sesten_dusurur(monkeypatch):
    s, istekler = _kur(monkeypatch)
    monkeypatch.setattr(s, "_ses_oku", lambda: 40)
    s.ses_kis()
    assert _komut(istekler[0])["arguments"] == [30]


def test_ses_okunamazsa_hata_kis_komut_gondermez(monkeypatch):
    # audioVolume yok (sessiz cihaz / okunamayan durum): varsayim yapip
    # sesi YUKSELTMEKtense durust hata ver.
    s, istekler = _kur(monkeypatch, yanit={"components": {"main": {}}})
    with pytest.raises(RuntimeError, match="ses seviyesi okunamadi"):
        s.ses_kis()
    assert all(yontem != "POST" for yontem, _, _ in istekler)


def test_sicaklik_ayarla(monkeypatch):
    s, istekler = _kur(monkeypatch)
    s.sicaklik_ayarla(24)
    k = _komut(istekler[0])
    assert k["capability"] == "thermostatCoolingSetpoint"
    assert k["arguments"] == [24]


def test_sicaklik_sinir_disi_hata(monkeypatch):
    s, _ = _kur(monkeypatch)
    with pytest.raises(ValueError):
        s.sicaklik_ayarla(35)


def test_saglik_offline_exception(monkeypatch):
    s, _ = _kur(monkeypatch, yanit={"state": "OFFLINE"})
    with pytest.raises(RuntimeError, match="OFFLINE"):
        s.saglik()


def test_token_yoksa_kurulusta_hata():
    with pytest.raises(ValueError, match="smartthings_token"):
        smartthings.SmartthingsSurucu(CIHAZ, {})


def test_ornek_dosyanin_aciklama_metni_token_diye_gonderilmez(monkeypatch):
    """gizli.ornek.json kopyalanip token yazilmadiysa aciklama cumlesi
    SmartThings bulutuna "Bearer ..." diye gitmez: istek hic acilmaz."""
    import json as json_
    from ev.tests import ornekler
    ornek = json_.loads(ornekler.GIZLI.read_text(encoding="utf-8"))
    s = smartthings.SmartthingsSurucu(CIHAZ, {"smartthings_token":
                                              ornek["smartthings_token"]})

    def ag_yasak(*a, **k):
        raise AssertionError("yer tutucu token buluta gitti")

    monkeypatch.setattr(smartthings.urllib.request, "urlopen", ag_yasak)
    with pytest.raises(ValueError, match="smartthings_token"):
        s.ac()
    assert smartthings.token_gecerli_bicimde("0a1b2c3d-aaaa-bbbb")
    assert not smartthings.token_gecerli_bicimde("token buraya")
