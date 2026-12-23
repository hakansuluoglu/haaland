"""Gorunen addan guvenli kimlik: "Çalışma odası" -> "calisma_odasi".

Oda adindan kroki klasoru ve rutin adindan rutin kimligi bununla turetilir.
Sonuc yalniz [a-z0-9_] tasir: "/" ya da ".." iceremez, dosya yolu parcasi
olarak da sozluk anahtari olarak da zararsizdir.
"""
_CEVIR = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiucgiosuaiu")


def sade(metin, sinir=40):
    """Kucuk harf, Turkce harfler ASCII'ye, geri kalan her sey "_"."""
    if not isinstance(metin, str):
        return ""
    harfler = []
    for harf in metin.translate(_CEVIR).lower():
        if harf.isascii() and harf.isalnum():
            harfler.append(harf)
        elif harfler and harfler[-1] != "_":
            harfler.append("_")
    return "".join(harfler)[:sinir].strip("_")
