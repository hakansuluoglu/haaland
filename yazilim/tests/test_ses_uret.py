import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import uret


def test_uret_ve_kaydet_mp3_dosyasi_yazar(tmp_path):
    hedef = tmp_path / "deneme.mp3"
    sonuc = uret.uret_ve_kaydet("Merhaba!", hedef, uretici=lambda m: b"MP3" + m.encode())
    assert sonuc == hedef
    assert hedef.read_bytes() == b"MP3Merhaba!"


def test_main_eksik_arguman_kullanim_hatasi_iki_doner(capsys):
    assert uret.main([]) == 2
    assert "usage:" in capsys.readouterr().err


def test_main_anahtar_yoksa_bir_doner_ve_istek_atmaz(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    assert uret.main(["Merhaba", str(tmp_path / "a.mp3")]) == 1
    assert "ELEVENLABS_API_KEY" in capsys.readouterr().out
    assert not (tmp_path / "a.mp3").exists()
