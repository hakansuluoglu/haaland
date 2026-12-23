"""ses/onbellek_isit: onay onbellegini SESSIZ isitan arac. Her sey sahte:
bulut ureticisi (gonderici) kayit tutar, her calma yolu patlar — arac
hoparlore hicbir sey gondermemeli, gercek ElevenLabs'e gitmemeli."""
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import dinleyici, onbellek_isit, ses_secimi, tts

ANAHTAR = "gizli-anahtar-123"


def _calma(*argumanlar, **adli):
    raise AssertionError("onbellek isitici ses CALMAMALI")


@pytest.fixture
def istekler(monkeypatch, tmp_path):
    """Temiz ortam: gercek durum klasoru / onbellek / API / hoparlor yok."""
    for ad in ("SES_TTS_SES", "SES_TTS_MODEL", "SES_TTS", "XDG_STATE_HOME"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    monkeypatch.setenv("ELEVENLABS_API_KEY", ANAHTAR)
    monkeypatch.setattr(tts, "ONBELLEK_KLASORU", tmp_path / "onbellek")
    kayit = []

    def gonderici(url, headers, json):
        kayit.append((url.rsplit("/", 1)[1], json["model_id"], json["text"]))
        return ("mp3:" + json["text"]).encode()
    monkeypatch.setattr(tts, "_requests_gonderici", gonderici)
    monkeypatch.setattr(tts, "_afplay_calici", _calma)
    monkeypatch.setattr(tts, "_afplay_calistir", _calma)
    monkeypatch.setattr(tts, "_surec_baslat", _calma)
    return kayit


def test_isitilan_cumleyi_canli_onay_sesi_buluta_gitmeden_calar(
        istekler, monkeypatch):
    assert onbellek_isit.main(["Okey"]) == 0
    assert [metin for _, _, metin in istekler] == ["Okey"]
    # Canli dinleyicinin onay TTS'i, main()'deki gibi kurulur (SES_TTS=bulut,
    # ayni ses secimi): ayni anahtar -> diskten calar, API'ye HIC gitmez.
    monkeypatch.setenv("SES_TTS", "bulut")
    monkeypatch.setattr(tts, "_requests_gonderici", _calma)
    calinan = []
    canli = tts.tts_kur(calici=calinan.append,
                        ses=dinleyici._ses_secimi_kur().kimlik)
    canli.soyle("Okey")
    assert calinan == [b"mp3:Okey"]


def test_birden_cok_cumle_ayri_dosyalar(istekler):
    assert onbellek_isit.main(["Okey", "Okey, ama Lamba cevap vermedi"]) == 0
    assert len(list((tts.ONBELLEK_KLASORU).glob("*.mp3"))) == 2


def test_dosya_varsa_buluta_gitmez_zaten_var_der(istekler, capsys):
    assert onbellek_isit.main(["Okey"]) == 0
    capsys.readouterr()
    assert onbellek_isit.main(["Okey"]) == 0
    assert len(istekler) == 1
    assert "zaten var" in capsys.readouterr().out


def test_ses_ve_model_servisle_ayni_anahtara_girer(istekler, monkeypatch):
    monkeypatch.setenv("SES_TTS_SES", "SES_X")
    monkeypatch.setenv("SES_TTS_MODEL", "model_y")
    assert onbellek_isit.main(["Okey"]) == 0
    assert istekler == [("SES_X", "model_y", "Okey")]
    ad = hashlib.sha1("SES_X|model_y\nOkey".encode("utf-8")).hexdigest()
    assert (tts.ONBELLEK_KLASORU / (ad + ".mp3")).read_bytes() == b"mp3:Okey"


def test_sesle_secilmis_kalici_ses_kullanilir(istekler, tmp_path):
    # Kullanici "sesini değiştir" demis: secim durum klasorunde. Isitici
    # servisle AYNI secimi okur (varsayilan sesin dosyasini uretmez).
    secim = ses_secimi.SesSecimi(
        durum_dosyasi=tmp_path / "durum" / ses_secimi.DURUM_DOSYA_ADI)
    baska = next(s for s in secim.sesler() if s.kimlik != secim.kimlik())
    secim.sec(baska)
    assert onbellek_isit.main(["Okey"]) == 0
    assert [ses for ses, _, _ in istekler] == [baska.kimlik]


def test_anahtar_yoksa_anlasilir_hata_ayar_eksik_kodu(istekler, monkeypatch,
                                                      capsys):
    monkeypatch.delenv("ELEVENLABS_API_KEY")
    assert onbellek_isit.main(["Okey"]) == dinleyici.CIKIS_AYAR_EKSIK
    assert "ELEVENLABS_API_KEY" in capsys.readouterr().out
    assert istekler == []
    assert not tts.ONBELLEK_KLASORU.exists()


def test_uretim_hatasinda_anahtar_yazdirilmaz_kod_sifir_degil(
        istekler, monkeypatch, capsys):
    def patlayan(url, headers, json):
        raise RuntimeError("401 reddedildi (xi-api-key: %s)" % ANAHTAR)
    monkeypatch.setattr(tts, "_requests_gonderici", patlayan)
    assert onbellek_isit.main(["Okey"]) != 0
    cikti = capsys.readouterr()
    assert ANAHTAR not in cikti.out + cikti.err
    assert "Okey" in cikti.out
    assert list(tts.ONBELLEK_KLASORU.glob("*")) == []


def test_argumansiz_kullanim_yazar(istekler, capsys):
    assert onbellek_isit.main([]) == onbellek_isit.CIKIS_KULLANIM
    assert "onbellek_isit" in capsys.readouterr().err
    assert onbellek_isit.main(["  "]) == onbellek_isit.CIKIS_KULLANIM
    assert istekler == []
    assert not tts.ONBELLEK_KLASORU.exists()
