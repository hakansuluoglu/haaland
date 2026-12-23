"""ev.arac.komut: araclarin kendi ekranina yazdigi "simdi sunu calistir"
komutu calisan Python'dan kurulur; sunucu / surucu mesajlari ise yol
icermeyen duz `python -m ev.arac.<ad>` kullanir (panele, bildirime gider).
"""
import os
import sys

import pytest

from ev import arac, xiaomi_bulut
from ev.arac import dreame_giris, hue_esle, xiaomi_token
from ev.suruculer import dreamehome, hue, miio, samsung_klima


def test_depo_icindeki_ortam_goreli_yazilir(tmp_path):
    python = tmp_path / "yazilim" / ".venv" / "bin" / "python"
    assert arac.komut("hue_esle", str(python), str(tmp_path)) == (
        os.path.join("yazilim", ".venv", "bin", "python")
        + " -m ev.arac.hue_esle")


def test_depo_disindaki_ortam_tam_yol(tmp_path):
    depo = tmp_path / "depo"
    python = tmp_path / "ortamlar" / "ev" / "bin" / "python3"
    assert arac.komut("onar", str(python), str(depo)) == (
        "%s -m ev.arac.onar" % python)


def test_ayni_dizindeki_python_dizinden_calisir(tmp_path):
    """Tek parca ad PATH'te aranirdi: ./python yazilir."""
    python = tmp_path / "python"
    assert arac.komut("gunes", str(python), str(tmp_path)) == (
        os.curdir + os.sep + "python -m ev.arac.gunes")


def test_bosluklu_yol_tirnaklanir(tmp_path):
    python = tmp_path / "Benim Ortamim" / "bin" / "python"
    sonuc = arac.komut("hue_esle", str(python), str(tmp_path / "depo"))
    assert sonuc == "'%s' -m ev.arac.hue_esle" % python


def test_yorumlayici_bilinmiyorsa_python():
    assert arac.komut("hue_esle", "") == "python -m ev.arac.hue_esle"


def test_varsayilan_calisan_python(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "bin" / "python"))
    monkeypatch.chdir(tmp_path)
    assert arac.komut("hue_esle") == (
        os.path.join("bin", "python") + " -m ev.arac.hue_esle")


@pytest.mark.parametrize("komut, modul", [
    (hue_esle.KOMUT, "hue_esle"),
    (xiaomi_token.KOMUT, "xiaomi_token"),
    (dreame_giris.KOMUT, "dreame_giris"),
])
def test_arac_komutlari_calisan_pythonla(komut, modul):
    python, _, geri = komut.partition(" -m ")
    assert geri == "ev.arac." + modul
    assert os.path.basename(python.strip("'")) == os.path.basename(
        sys.executable)


@pytest.mark.parametrize("metin", [
    dreamehome.GIRIS_KOMUTU, xiaomi_bulut.GIRIS_KOMUTU, xiaomi_bulut.GIRIS_YOK,
    xiaomi_bulut.GIRIS_DUSMUS, hue.ESLESTIRME_KOMUTU, miio.TOKEN_KOMUTU,
    samsung_klima.ESLESTIRME_KOMUTU,
])
def test_sunucuya_giden_mesajlarda_yol_yok(metin):
    assert "python -m ev.arac." in metin
    assert "/" not in metin.split("python -m")[0]
    assert sys.executable not in metin and ".venv" not in metin
