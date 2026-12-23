"""Komut satirindan calistirilan her giris noktasi (`python -m ...` ya da
betik) seceneklerini gercek bir ayristiriciyla okur:

  --help / -h   kullanimi yazar ve 0 ile cikar; HICBIR yan etki yok
                (mikrofon, ses dugumu, bulut istegi, ~/.zshrc, dosya silme)
  bilinmeyen    secenek 2 ile cikar ve neyin bilinmedigini soyler

Eskiden dinleyici `--help`'i tanimiyor, bilinmeyen secenegi yok sayiyordu:
`python -m ses.dinleyici --help` gercek bir dinleyici baslatiyordu.
Testler yan etkili islevleri "cagrilirsa patla" ile degistirir; alt surec
testleri ayrica korunakli bir ortamda (anahtar yok, ev klasoru gecici,
terminal yok) kosar, bir gerileme olsa bile hicbir yere dokunmasin diye.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

YAZILIM = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(YAZILIM))

from arac import anahtar_ekle, prova  # noqa: E402
from ses import dinleyici, olcum, onbellek_isit, tur_kayit, uret  # noqa: E402
from sohbet import sesler  # noqa: E402


def _betik_yukle(goreli, ad):
    tanim = importlib.util.spec_from_file_location(ad, str(YAZILIM / goreli))
    modul = importlib.util.module_from_spec(tanim)
    tanim.loader.exec_module(modul)
    return modul


def _patla(ad):
    def islev(*a, **k):
        raise AssertionError("%s cagrilmamaliydi" % ad)
    return islev


@pytest.fixture
def yan_etkisiz(monkeypatch, tmp_path):
    """Her giris noktasinin yan etkili islevleri: cagrilirsa test duser."""
    from ses import ag_kaynak, stt, tts
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path))
    for hedef, ad in ((dinleyici, "_mikrofon_ac"), (ag_kaynak, "ayar_yukle"),
                      (ag_kaynak, "ag_kaynak_kur"), (stt, "secimi_denetle"),
                      (tts, "secimi_denetle"), (prova, "kontrolleri_kos"),
                      (prova, "surecleri_calistir"),
                      (sesler, "_onbellegi_isit"), (anahtar_ekle, "calistir"),
                      (uret, "uret_ve_kaydet"), (olcum, "tablo"),
                      (tur_kayit, "klasor_ozeti"), (onbellek_isit, "isit")):
        monkeypatch.setattr(hedef, ad, _patla("%s.%s" % (hedef.__name__, ad)))
    baglanti = _betik_yukle("ses-dugumu/baglanti_dene.py", "baglanti_dene")
    monkeypatch.setattr(baglanti, "ana", _patla("baglanti_dene.ana"))
    return {"ses.dinleyici": dinleyici.main, "arac.prova": prova.main,
            "sohbet.sesler": sesler.main, "arac.anahtar_ekle": anahtar_ekle.main,
            "ses.uret": uret.main, "ses.tur_kayit": tur_kayit.main,
            "ses.olcum": olcum.main, "ses.onbellek_isit": onbellek_isit.main,
            "baglanti_dene": baglanti.main}


GIRISLER = ("ses.dinleyici", "arac.prova", "sohbet.sesler",
            "arac.anahtar_ekle", "ses.uret", "ses.tur_kayit", "ses.olcum",
            "ses.onbellek_isit", "baglanti_dene")


@pytest.mark.parametrize("ad", GIRISLER)
@pytest.mark.parametrize("bayrak", ["--help", "-h"])
def test_yardim_kullanim_yazar_ve_hicbir_seye_dokunmadan_sifirla_cikar(
        yan_etkisiz, capsys, ad, bayrak):
    assert yan_etkisiz[ad]([bayrak]) == 0
    cikti = capsys.readouterr().out
    assert "usage:" in cikti and "--help" in cikti


# Zorunlu argumani olanlara gecerli argumanlar da verilir: yoksa
# ayristirici once eksik argumandan yakinir.
GECERLI_ARGUMAN = {"ses.uret": ["Merhaba", "/yok/a.mp3"],
                   "ses.tur_kayit": ["durum"],
                   "ses.onbellek_isit": ["Okey"]}


@pytest.mark.parametrize("ad", GIRISLER)
def test_bilinmeyen_secenek_iki_ile_cikar_ve_adini_soyler(
        yan_etkisiz, capsys, ad):
    assert yan_etkisiz[ad](GECERLI_ARGUMAN.get(ad, []) + ["--zipla"]) == 2
    assert "--zipla" in capsys.readouterr().err


def test_dinleyici_yardimi_secenekleri_anlatir(yan_etkisiz, capsys):
    assert yan_etkisiz["ses.dinleyici"](["--help"]) == 0
    cikti = capsys.readouterr().out
    for parca in ("--kaynak", "--sohbet", "--ev", "yazilim/README.md"):
        assert parca in cikti, parca


def test_dinleyici_yanlis_kaynak_degerinde_mikrofona_dusmez(yan_etkisiz, capsys):
    """Eskiden `--kaynak mikrofonn` sessizce bu makinenin mikrofonunu
    aciyordu; artik kullanim hatasi."""
    assert yan_etkisiz["ses.dinleyici"](["--kaynak", "dugum"]) == 2
    assert "--kaynak" in capsys.readouterr().err


def test_dinleyici_argv_verilmezse_sys_argv_okur(yan_etkisiz, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["dinleyici", "--help"])
    assert dinleyici.main() == 0


def test_uret_eksik_argumanda_iki_ile_cikar_ve_istek_atmaz(yan_etkisiz, capsys):
    assert yan_etkisiz["ses.uret"](["yalniz metin"]) == 2
    assert "usage:" in capsys.readouterr().err


def test_tur_kayit_bilinmeyen_komut_iki(yan_etkisiz, capsys):
    assert yan_etkisiz["ses.tur_kayit"](["kaydet"]) == 2
    assert yan_etkisiz["ses.tur_kayit"](["durum", "--klasor"]) == 2


# --- gercek alt surec: `__main__` yolu ayristiriciya bagli mi ---------------

def _korunakli_ortam(tmp_path):
    """Gerileme olsa bile zararsiz: bulut secili ama anahtar yok (dinleyici
    78 ile cikar, hazir ses uretilemez), ev klasoru gecici (~/.zshrc'ye
    dokunulmaz)."""
    ortam = {k: v for k, v in os.environ.items()
             if not k.endswith(("_API_KEY", "_AUTH_TOKEN"))}
    ortam.update(HOME=str(tmp_path), HAALAND_DURUM_DIZINI=str(tmp_path),
                 SES_STT="bulut", SES_TTS="bulut", PYTHONDONTWRITEBYTECODE="1")
    return ortam


@pytest.mark.parametrize("komut", [
    ["-m", "ses.dinleyici"], ["-m", "arac.prova"], ["-m", "sohbet.sesler"],
    ["-m", "ses.uret"], ["-m", "ses.tur_kayit"], ["-m", "ses.olcum"],
    ["-m", "ses.onbellek_isit"], ["arac/anahtar_ekle.py"],
], ids=lambda k: k[-1])
def test_alt_surec_yardimi_sifirla_cikar(tmp_path, komut):
    sonuc = subprocess.run(
        [sys.executable] + komut + ["--help"], cwd=str(YAZILIM),
        env=_korunakli_ortam(tmp_path), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=120, start_new_session=True)
    assert sonuc.returncode == 0, sonuc.stdout + sonuc.stderr
    assert "usage:" in sonuc.stdout
    assert list(tmp_path.iterdir()) == []          # hicbir dosya yazilmadi


def test_baglanti_denemesi_yardimi_esphome_paketi_olmadan_da_calisir(tmp_path):
    """Yardim icin aioesphomeapi gerekmez: paket ice aktarilamaz olsa da
    `--help` 0 ile cikar (paket yalniz baglanirken yuklenir)."""
    kod = ("import runpy, sys\n"
           "sys.modules['aioesphomeapi'] = None\n"
           "sys.argv = ['baglanti_dene.py', '--help']\n"
           "runpy.run_path('ses-dugumu/baglanti_dene.py', run_name='__main__')\n")
    sonuc = subprocess.run(
        [sys.executable, "-c", kod], cwd=str(YAZILIM),
        env=_korunakli_ortam(tmp_path), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=60, start_new_session=True)
    assert sonuc.returncode == 0, sonuc.stdout + sonuc.stderr
    assert "usage:" in sonuc.stdout
