"""Turkce metin yardimcilari: buyuk harf indirme ve kelime bolme.

Yaziya dokulen cumleyi kurala dayali (LLM'siz) eslestiren her katman bunlari
kullanir: uyandirma sozcugu (ses/dinleyici.wake_mi), asistanin kendi sesi
(ses/ses_komut.py, ses/ses_secimi.py), muzik modu komutlari
(ses/muzik_modu.py) ve soz olmayan dokum suzgeci (ses/dokum_suzgeci.py).
"""

# Turkce buyuk harfleri once elle indir: "I".lower()=="i" yanlisi ve
# "İ".lower() noktali-i sorunu yuzunden duz lower() yetmez.
_TR_INDIR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")


def _kelimelere_ayir(metin):
    """Metni harf-olmayan karakterlerden bolerek kelime listesi dondurur.

    str.isalpha() kullanilir (regex [a-z] degil): Turkce harfleri
    (ıçğöşü) de harf sayar, yoksa kelimeler yanlis yerden bolunur.
    """
    kelimeler = []
    gecici = []
    for harf in metin:
        if harf.isalpha():
            gecici.append(harf)
        elif gecici:
            kelimeler.append("".join(gecici))
            gecici = []
    if gecici:
        kelimeler.append("".join(gecici))
    return kelimeler
