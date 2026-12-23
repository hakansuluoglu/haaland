"""Gunluk bulut cagri sayaci — maliyet freni.

Yalniz Claude'u degil STT cagrilarini da sayar (TV / arka plan konusmasi
olan evde asil parayi STT yakar). Sinir asilinca dinleyici kendini
beklemeye alir ve "bugun cok konustuk" der.
"""
import datetime

VARSAYILAN_SINIR = 300  # gunluk STT + Claude cagri toplami


class GunlukSayac:
    def __init__(self, sinir=VARSAYILAN_SINIR, bugun=datetime.date.today):
        self._sinir = sinir
        self._bugun = bugun
        self._gun = bugun()
        self.sayi = 0

    def _tazele(self):
        if self._bugun() != self._gun:
            self._gun = self._bugun()
            self.sayi = 0

    def artir(self):
        self._tazele()
        self.sayi += 1

    def asildi_mi(self):
        self._tazele()
        return self.sayi >= self._sinir
