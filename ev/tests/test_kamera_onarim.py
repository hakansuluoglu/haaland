"""Kamera kayitta kaldigi icin adres onarimi (Onarici) ve saglik takibi onu
da gorur. Kameranin surucusu icin onarim stratejisi HENUZ YOK (ev/onarim.py
STRATEJILER); bu dosya o haldeyken hicbir seyin patlamadigini, kameranin
adresine dokunulmadigini ve agin taranmadigini sabitler. Strateji eklenince
(bkz. ev/README.md "Kamera → Sınırlar") son test duser: o zaman guncellenir.

Hepsi sahte: sahte ag, sahte surucu; gercek paket / `arp` / dosya yok."""
import json
from pathlib import Path

import pytest

from ev import ag as ag_, kamera, onarim, saglik
from ev.tests.test_onarim import Dunya

ORNEK = json.loads((Path(kamera.__file__).resolve().parent
                    / "cihazlar.ornek.json").read_text(encoding="utf-8"))
ADRES = "192.168.1.60"


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr("subprocess.run", patla)
    monkeypatch.setattr("subprocess.Popen", patla)


class SahteKameraSurucusu:
    def __init__(self, hata=None):
        self.hata, self.yoklama = hata, 0

    def saglik(self):
        self.yoklama += 1
        if self.hata:
            raise self.hata


def kur(hata=None):
    cihazlar = {"kamera_salon": dict(ORNEK["kamera_salon"], adres=ADRES)}
    suruculer = {"kamera_salon": SahteKameraSurucusu(hata)}
    dunya = Dunya()
    o = onarim.Onarici(cihazlar, suruculer, ag=dunya.ag())  # GERCEK tablo
    return o, cihazlar, suruculer, dunya


def test_kamera_yerel_cihaz_sayilir():
    """Ev agi denetimi (evde degilken dokunma) kamerayi kapsar."""
    assert ag_.yerel_cihaz(ORNEK["kamera_salon"]) is True


@pytest.mark.parametrize("hata", [None, OSError("kameraya ulaşılamadı")])
def test_onarici_kimligi_ogrenilmemis_kamerada_patlamaz_adrese_dokunmaz(hata):
    """Kamera miIO stratejisiyle aranir ama kimligi henuz ogrenilmediyse
    (saglikliyken hic gorulmedi) baska adreste ARANMAZ: adres degismez,
    alt ag supurulmez."""
    o, cihazlar, suruculer, dunya = kur(hata)
    for zorla in (False, True, True):
        sonuc = o.kos(zorla=zorla)["kamera_salon"]
        if hata:
            assert sonuc["durum"] != onarim.TAMAM
            assert sonuc["istisna"] is hata
        assert sonuc["yeni_adres"] is None
    assert cihazlar["kamera_salon"]["adres"] == ADRES
    assert dunya.supurmeler == 0
    assert suruculer["kamera_salon"].yoklama == 3
    assert o.eski_adresler() == set()


def test_saglik_takibi_onariciyla_kamerayi_yoklar():
    o, cihazlar, suruculer, _ = kur(OSError("kameraya ulaşılamadı"))
    takip = saglik.SaglikTakibi(suruculer, cihazlar, esik=1, onarici=o,
                                arkada=lambda islev: islev())
    takip.kontrol_turu()
    ozet = takip.durum()["kamera_salon"]
    assert ozet["kopuk"] is True and ozet["ulasiliyor"] is False
    assert ozet["durum"] == onarim.KOPUK
    assert suruculer["kamera_salon"].yoklama >= 1
    assert cihazlar["kamera_salon"]["adres"] == ADRES


def test_kamera_miio_stratejisiyle_aranir():
    """Karar (koordinator): kamera miIO selam kimligiyle aranir
    (supurgedeki gibi, ayni strateji nesnesi)."""
    assert onarim.STRATEJILER["xiaomi_kamera"] is onarim.STRATEJILER["miio"]
