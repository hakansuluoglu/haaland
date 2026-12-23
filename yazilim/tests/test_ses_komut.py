import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import komut


def _indir(metin):
    return metin.translate(komut._TR_INDIR).lower()


def test_turkce_buyuk_harfler_dogru_indirilir():
    # Duz lower(): "I" -> "i" (yanlis), "İ" -> "i̇" (iki karakter).
    assert _indir("IŞIĞI AÇ") == "ışığı aç"
    assert _indir("İKİ ÇÖĞÜŞ") == "iki çöğüş"


def test_kelimeler_noktalama_ve_bosluktan_bolunur():
    assert komut._kelimelere_ayir("haaland, ışığı kapat!") == [
        "haaland", "ışığı", "kapat"]


def test_kelime_bolme_turkce_harfleri_harf_sayar():
    assert komut._kelimelere_ayir("şöyle-böyle güzel") == [
        "şöyle", "böyle", "güzel"]


def test_rakamlar_kelime_degildir():
    assert komut._kelimelere_ayir("yüzde 40 yap") == ["yüzde", "yap"]


def test_bos_metin_bos_liste():
    assert komut._kelimelere_ayir("") == []
    assert komut._kelimelere_ayir(" ... ") == []
