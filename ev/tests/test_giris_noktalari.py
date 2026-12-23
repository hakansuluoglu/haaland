"""Komut satiri giris noktalari: --help kullanimi yazip 0 ile cikar, HICBIR
seyden once (cihaza, aga, buluta, diske dokunmadan). Bilinmeyen secenek 2.

Her `python -m ev...` modulu burada: yeni bir arac (if __name__ ==
"__main__") eklenip listeye girmezse test_listede_eksik_giris_yok duser.
Kurallarin kaynagi AGENTS.md "argparse once" maddesi.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ev import sunucu
from ev.arac import webos_esle

KOK = Path(__file__).resolve().parents[2]       # depo koku
EV = KOK / "ev"

GIRISLER = [
    "ev.sunucu",
    "ev.panel_demo",
    "ev.arac.dreame_dokum",
    "ev.arac.dreame_giris",
    "ev.arac.dreame_odalar",
    "ev.arac.erisim",
    "ev.arac.gunes",
    "ev.arac.hue_esle",
    "ev.arac.kahve_dene",
    "ev.arac.kahve_dokum",
    "ev.arac.kesfet",
    "ev.arac.klima_esle",
    "ev.arac.kroki_ciz",
    "ev.arac.onar",
    "ev.arac.webos_esle",
    "ev.arac.xiaomi_token",
]


def _dosya_listesi():
    return sorted(str(p.relative_to(EV)) for p in EV.rglob("*")
                  if "__pycache__" not in p.parts)


def test_listede_eksik_giris_yok():
    bulunan = sorted(
        ".".join(p.relative_to(KOK).with_suffix("").parts)
        for p in EV.rglob("*.py")
        if "tests" not in p.parts
        and 'if __name__ == "__main__"' in p.read_text(encoding="utf-8"))
    assert bulunan == sorted(GIRISLER)


@pytest.mark.parametrize("modul", GIRISLER)
def test_help_kullanim_yazip_sifirla_cikar(modul, tmp_path):
    """Gecici HOME ve calisma klasoru; ev/ altinda yeni dosya olusmaz.
    Yanlislikla sunucu acilirsa bile yerel kalsin diye EV_HOST / EV_ONARIM /
    EV_ZAMANLAYICI guvenli degerde (test yine zaman asimiyla duser)."""
    once = _dosya_listesi()
    ortam = dict(os.environ, HOME=str(tmp_path), PYTHONPATH=str(KOK),
                 PYTHONDONTWRITEBYTECODE="1", EV_HOST="127.0.0.1",
                 EV_ONARIM="0", EV_ZAMANLAYICI="0",
                 XDG_STATE_HOME=str(tmp_path / "durum"), NO_COLOR="1")
    ortam.pop("FORCE_COLOR", None)
    sonuc = subprocess.run([sys.executable, "-m", modul, "--help"],
                           cwd=tmp_path, env=ortam, capture_output=True,
                           text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert sonuc.returncode == 0, sonuc.stderr
    assert "usage:" in sonuc.stdout and "-h, --help" in sonuc.stdout
    assert list(tmp_path.iterdir()) == []
    assert _dosya_listesi() == once


@pytest.fixture(autouse=True)
def _renksiz(monkeypatch):
    """argparse (3.14) renkli yazabilir; metin karsilastirmasi duz olsun."""
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("FORCE_COLOR", raising=False)


def test_sunucu_bilinmeyen_secenek_2_doner_sunucu_acmaz(monkeypatch, capsys):
    monkeypatch.setattr(sunucu, "calistir",
                        lambda *a, **k: pytest.fail("sunucu acilmamaliydi"))
    assert sunucu.main(["--port", "9000"]) == 2
    assert "unrecognized arguments" in capsys.readouterr().err
    assert sunucu.main(["--help"]) == 0
    assert "EV_PORT" in capsys.readouterr().out


def test_sunucu_secenek_yoksa_acilir(monkeypatch):
    acilan = []
    monkeypatch.setattr(sunucu, "calistir", lambda: acilan.append(True))
    assert sunucu.main([]) == 0
    assert acilan == [True]


def test_webos_esle_secenek_adres_sanilmaz(monkeypatch, capsys):
    """--help ve bilinmeyen secenek TV adresi sayilip eslestirme denenmez."""
    monkeypatch.setattr(webos_esle, "esle",
                        lambda *a, **k: pytest.fail("eslestirme denenmemeli"))
    assert webos_esle.main(["--help"]) == 0
    assert "192.168.1.X" in capsys.readouterr().out
    assert webos_esle.main(["--bilinmeyen"]) == 2
    assert webos_esle.main([]) == 2
    assert webos_esle.main(["192.0.2.26", "fazla"]) == 2
    assert "usage:" in capsys.readouterr().err
