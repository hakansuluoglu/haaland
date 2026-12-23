import sys
from pathlib import Path

# ev/ paketini depo kokunden import edilebilir yap (pytest hangi dizinden
# kosarsa kossun).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _tv_logolari_gecici_klasorde(monkeypatch, tmp_path_factory):
    """TV surucusu uygulama listesini / logolari durum klasorune yazar
    (~/.local/state/haaland/tv-simge). Hicbir test gercek klasore yazmasin:
    her test kendi gecici klasorunu (ilk kullanimda) alir."""
    from ev.suruculer import webos
    yer = {}

    def gecici(ortam=None):
        if "d" not in yer:
            yer["d"] = tmp_path_factory.mktemp("tv-simge")
        return yer["d"]
    monkeypatch.setattr(webos, "simge_dizini", gecici)
