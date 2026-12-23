import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sohbet import sayac


class SahteTakvim:
    def __init__(self, gun):
        self.gun = gun

    def __call__(self):
        return self.gun


def test_sinira_kadar_asilmaz():
    s = sayac.GunlukSayac(sinir=3, bugun=SahteTakvim(date(2026, 8, 14)))
    s.artir()
    s.artir()
    assert not s.asildi_mi()
    s.artir()
    assert s.asildi_mi()


def test_gun_degisince_sifirlanir():
    takvim = SahteTakvim(date(2026, 8, 14))
    s = sayac.GunlukSayac(sinir=2, bugun=takvim)
    s.artir()
    s.artir()
    assert s.asildi_mi()
    takvim.gun = date(2026, 8, 15)
    assert not s.asildi_mi()
    assert s.sayi == 0


def test_varsayilan_sinir_mantikli():
    assert sayac.VARSAYILAN_SINIR == 300
