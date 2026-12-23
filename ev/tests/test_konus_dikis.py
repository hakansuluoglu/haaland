"""Dikis: ev sunucusunun ileticisi (ev/konus.py) ile dinleyicinin loopback
ucu (yazilim/ses/telefon.py) GERCEKTEN konusuyor mu. Uc 127.0.0.1'de bos
bir kapida (port 0) acilir; arkasinda sahte kuyruk — STT / Claude yok.

ses/telefon.py numpy ister (ses eklentisi, requirements-ses.txt). Yalniz
requirements.txt + requirements-test.txt kurulu ortamda bu dosya atlanir."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy", reason="ses eklentisi (requirements-ses.txt) "
                                    "kurulu degil")

sys.path.append(str(Path(__file__).resolve().parents[2] / "yazilim"))

from ses import telefon  # noqa: E402

from ev import erisim, konus  # noqa: E402
from ev.tests.test_konus import wav  # noqa: E402


class Kuyruk:
    def __init__(self, yanit):
        self.yanit = yanit
        self.gelen = []

    def gonder(self, ses, mesgul_mu=None, duzey=None):
        self.gelen.append((len(ses), duzey))
        return self.yanit


def _uc(yanit):
    kuyruk = Kuyruk(yanit)
    return telefon.KonusSunucu(kuyruk, port=0).baslat(), kuyruk


def test_iletici_gercek_uca_ulasir_duzey_ve_ses_gider():
    sonuc = {"durum": "tamam", "duyulan": "selam", "cevap": "İyiyim.",
             "ses": None, "devam": False, "yol": "sohbet"}
    uc, kuyruk = _uc((200, sonuc))
    try:
        assert konus.Iletici(port=uc.port)(wav(1.0), "ev_halki") == (
            200, sonuc)
        assert kuyruk.gelen == [(16000, "ev_halki")]
    finally:
        uc.kapat()


def test_mesgul_uctan_gecer():
    uc, _ = _uc((409, dict(telefon.MESGUL_YANITI)))
    try:
        assert konus.Iletici(port=uc.port)(wav(1.0)) == (
            409, telefon.MESGUL_YANITI)
    finally:
        uc.kapat()


def test_iki_taraftaki_sabitler_ayni():
    assert konus.VARSAYILAN_PORT == telefon.VARSAYILAN_PORT
    assert konus.SURE_SINIRI_SN == telefon.SURE_SINIRI_SN
    assert konus.GOVDE_SINIRI == telefon.GOVDE_SINIRI
    assert konus.EN_KISA_SN == telefon.EN_KISA_SN
    assert konus.TURLER == telefon.TURLER
    assert konus.DUZEY_BASLIGI == erisim.DUSURME_BASLIGI
    assert konus.ILETIM_ZAMANASIMI_SN > telefon.BEKLEME_SN
    from ses import ev_koprusu
    assert ev_koprusu.DUZEY_BASLIGI == erisim.DUSURME_BASLIGI
