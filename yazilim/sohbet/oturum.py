"""Sohbet oturumu: son ~20 turluk gecmis, zamanasimi karari.

bekleyen_sonuclar: uzun suren dis gorevler (ileride) icin sonuc
kuyrugunun YERI. V1'de kuyruga yazan kimse yoktur ama olay dongusu uygun
ilk anda sonuc_al() ile kontrol edecek sekilde kurulur — ileride dis sistem
baglaninca donguye dokunulmaz, sadece sonuc_ekle() cagiran istemci eklenir.
"""
import os
import time

MAKS_TUR = 20        # kullanici+asistan cifti; Claude'a giden pencere


def _zamanasimi_ayari(ortam=os.environ, varsayilan=10.0):
    """Son etkinlikten sonra oturumun acik kaldigi sure (devam sorusu
    penceresi). Akilli hoparlor gibi kisa: uzun olunca isik yanik kalip
    odadaki/TV'deki her cumle cevaplaniyordu (canli test, 60 sn'ydi)."""
    try:
        deger = float(ortam.get("SOHBET_ZAMANASIMI_SN", varsayilan))
    except ValueError:
        return varsayilan
    return deger if deger > 0 else varsayilan


ZAMANASIMI_SN = _zamanasimi_ayari()  # bu kadar sure etkinlik yoksa oturum kapanir


class Oturum:
    def __init__(self, saat=time.monotonic, zamanasimi_sn=ZAMANASIMI_SN,
                 maks_tur=MAKS_TUR):
        self._saat = saat
        self._zamanasimi = zamanasimi_sn
        self._maks = maks_tur
        self.gecmis = []            # [{"rol": "kullanici"|"asistan", "metin": ...}]
        self.bekleyen_sonuclar = []
        self._son_etkinlik = saat()

    def kullanici_dedi(self, metin):
        self._ekle("kullanici", metin)

    def son_kullaniciyi_geri_al(self):
        """Son kullanici cumlesi aslinda bize soylenmemis (TV): gecmisten at."""
        if self.gecmis and self.gecmis[-1]["rol"] == "kullanici":
            self.gecmis.pop()

    def asistan_dedi(self, metin):
        self._ekle("asistan", metin)

    def ara_ekle(self, mesajlar):
        """Bir turun arac mesajlarini (assistant tool_use + user tool_result)
        OLDUGU GIBI gecmise yazar — Claude sonraki turlarda ne yaptigini ve
        sonucunu gorur. Soylenen cumleden ONCE cagrilir."""
        for mesaj in mesajlar:
            self.gecmis.append({"rol": "ham", "mesaj": mesaj})
        self._kirp()

    def _ekle(self, rol, metin):
        self.gecmis.append({"rol": rol, "metin": metin})
        self._kirp()
        self._son_etkinlik = self._saat()

    def _kirp(self):
        self.gecmis = self.gecmis[-(self._maks * 2):]
        # Kirpma bir arac ciftini ortadan bolebilir (tool_use gider,
        # tool_result kalir -> API hatasi). Bastaki arac mesajlarini at:
        # arac cifti ancak kendi kullanici cumlesiyle birlikte anlamlidir.
        atildi = False
        while self.gecmis and self.gecmis[0]["rol"] == "ham":
            self.gecmis.pop(0)
            atildi = True
        # O ciftin cevabi da sahipsiz kaldi: sorusu ve arac kaydi yokken
        # "Plex acildi." cumlesi tek basina yaniltici olur.
        while atildi and self.gecmis and self.gecmis[0]["rol"] == "asistan":
            self.gecmis.pop(0)

    def mesajlar(self):
        return [k["mesaj"] if k["rol"] == "ham" else
                {"role": "user" if k["rol"] == "kullanici" else "assistant",
                 "content": k["metin"]} for k in self.gecmis]

    def zamanasimi_mi(self):
        return self._saat() - self._son_etkinlik >= self._zamanasimi

    def sonuc_ekle(self, sonuc):
        self.bekleyen_sonuclar.append(sonuc)

    def sonuc_al(self):
        return self.bekleyen_sonuclar.pop(0) if self.bekleyen_sonuclar else None
