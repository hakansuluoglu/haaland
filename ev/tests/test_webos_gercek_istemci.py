"""Kalici oturum GERCEK aiowebostv istemcisiyle: istemci oturumun kendi
dongusunde kurulur, imlec mesajlari TV'nin imlec soketine sirayla varir,
ikinci paket ayni baglantiyi kullanir. TV yerine 127.0.0.1'de sahte TV."""
import time

import pytest
from aiowebostv import webos_client

from ev.suruculer import webos
from ev.tests.webos_sahte import SahteTvSunucusu


@pytest.fixture
def sahte_tv(monkeypatch):
    tv = SahteTvSunucusu()
    kapi = tv.baslat()
    monkeypatch.setattr(webos_client, "WS_PORT", kapi)
    yield tv
    tv.durdur()


def _bekle(kosul, sure=3.0):
    son = time.monotonic() + sure
    while not kosul() and time.monotonic() < son:
        time.sleep(0.01)
    return kosul()


def test_gercek_istemci_kalici_oturumla(sahte_tv, monkeypatch):
    s = webos.WebosSurucu({"adres": "127.0.0.1", "mac": []},
                          {"webos_anahtar": "sahte"})
    gercek_kur = s._istemci_kur

    def kur(zamanasimi):
        ist = gercek_kur(zamanasimi)
        ist._prefer_wss = False          # sahte TV duz ws konusur
        return ist
    monkeypatch.setattr(s, "_istemci_kur", kur)
    monkeypatch.setattr(s, "_arkada", lambda islev: None)
    try:
        s.isaretci([["m", 5, 0], ["c"], ["b", "BACK"]])
        assert _bekle(lambda: len(sahte_tv.alinan) >= 3)
        assert sahte_tv.alinan[:3] == ["type:move\ndx:5\ndy:0\ndown:0\n\n",
                                       "type:click\n\n",
                                       "type:button\nname:BACK\n\n"]
        s.isaretci([["s", 0, -7]])
        assert _bekle(lambda: len(sahte_tv.alinan) >= 4)
        assert sahte_tv.alinan[3] == "type:scroll\ndx:0\ndy:-7\n\n"
        assert sahte_tv.baglanti_sayisi == 1        # ayni oturum
        d = s.durum()                               # oturumdan, TV'ye gitmeden
        assert d["acik"] is True and d["ses"] == 12
        assert d["uygulama"] == "Ana ekran"
        assert sahte_tv.baglanti_sayisi == 1
        assert s.menu()["uygulamalar"] == [
            {"kimlik": "plex", "ad": "Plex", "logo": False}]
    finally:
        s._oturum.kapat()
