"""Isik suruculerinin (wiz, yeelight, hue) ortak yardimcilari.

Uc surucude AYNI olan isik sozlesmesi (panel ve sesli komut buna guvenir):
  parlaklik(deger)        1..100 (cihazin tabani daha yuksekse ona cekilir)
  renk(deger)             "#rrggbb" — yalniz TON (renk + doygunluk); isigin
                          parlakligi `parlaklik` ile ayri ayarlanir. Yani
                          "#400000" (koyu kirmizi) = "#ff0000"; siyah hatadir.
  renk_sicakligi(deger)   Kelvin; cihazin araligina sikistirilir
  parlaklik_kis()         PARLAKLIK_ADIMI kadar kisar; KAPALI isiga dokunmaz
                          ("ışıkları kıs" evi yakmasin).
  parlaklik_yukselt()     PARLAKLIK_ADIMI kadar yukseltir; kapali isigi
                          yalniz acar ("ışıkları biraz aç").
  durum()                 {"acik", "parlaklik", "renk", "renk_sicakligi"} —
                          renk/renk_sicakligi'ndan o an gecerli olmayan None.
parlaklik / renk / renk_sicakligi kapali isigi ACAR ("yüzde 30 yap" diyen
isigin yanmasini bekler). Renk yapamayan (yalniz beyaz) cihaz sessiz kalmaz:
DesteklenmiyorHatasi firlatir.

Bu dosya surucu degildir (ev/suruculer/ altinda olsaydi surucu diye
yuklenirdi); marka bilgisi icermez, yalniz bicim ve sinir hesabi.
"""
import math
import re

# "kıs" / "parlat" bir adimda kac puan oynatir (100 uzerinden). Tam
# araligi 5 adimda gecer; tek adim gozle rahat fark edilir.
PARLAKLIK_ADIMI = 20

_HEX = re.compile(r"#?([0-9a-fA-F]{6})\Z")


class DesteklenmiyorHatasi(RuntimeError):
    """Cihaz saglikli ama bu eylemi yapamiyor (orn. beyaz ampulde renk)."""


def hex_coz(deger):
    """ "#rrggbb" -> (r, g, b); bicim bozuksa Turkce ValueError."""
    eslesme = _HEX.match(deger.strip()) if isinstance(deger, str) else None
    if not eslesme:
        raise ValueError('renk "#rrggbb" biciminde olmali (orn. "#ff8800")')
    govde = eslesme.group(1)
    return tuple(int(govde[i:i + 2], 16) for i in (0, 2, 4))


def hex_yaz(r, g, b):
    return "#%02x%02x%02x" % tuple(
        max(0, min(255, int(round(k)))) for k in (r, g, b))


def ton(rgb):
    """En parlak bileseni 255'e ceker: rengin tonu kalir, koyulugu gider."""
    en_buyuk = max(rgb)
    if en_buyuk <= 0:
        raise ValueError("siyah bir isik rengi degil: kapatmak icin `kapat`, "
                         "kismak icin `parlaklik` kullan")
    return tuple(int(round(k * 255 / en_buyuk)) for k in rgb)


def renk_coz(deger):
    """Surucu `renk` eyleminin girisi: "#rrggbb" -> ton (r, g, b)."""
    return ton(hex_coz(deger))


def sinirla(deger, en_az, en_cok, ad):
    """Degeri tam sayiya cevirip [en_az, en_cok] araligina sikistirir.

    Sayi metin olarak da gelebilir (HTTP govdesi, sesli komut)."""
    try:
        sayi = float(deger)
        if not math.isfinite(sayi):
            raise ValueError(deger)
    except (TypeError, ValueError):
        raise ValueError("%s sayi olmali (gelen: %r)" % (ad, deger)) from None
    return max(en_az, min(en_cok, int(round(sayi))))


def adimla(simdiki, yon, en_az=1):
    """Bir adim kisilmis (yon=-1) / yukseltilmis (yon=+1) parlaklik.

    Degisecek bir sey yoksa (zaten uc deger, ya da cihaz parlaklik
    bildirmedi) None."""
    if simdiki is None:
        return None
    yeni = max(en_az, min(100, simdiki + yon * PARLAKLIK_ADIMI))
    return None if yeni == simdiki else yeni


def adim_at(surucu, yon, en_az=1):
    """Suruculerin parlaklik_kis / parlaklik_yukselt govdesi: durumu okur,
    isik ACIKSA bir adim oynatir.

    Kapali isik: kisma ona dokunmaz ("ışıkları kıs" evi yakmasin);
    yukseltme yalniz acar, adim atmaz ("ışıkları biraz aç" kapali lambada
    bos donmesin — son parlakliginda yanar)."""
    durum = surucu.durum()
    if not durum.get("acik"):
        if yon > 0:
            surucu.ac()
        return
    yeni = adimla(durum.get("parlaklik"), yon, en_az)
    if yeni is not None:
        surucu.parlaklik(yeni)
