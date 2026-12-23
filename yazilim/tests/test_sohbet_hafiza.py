import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sohbet import hafiza


def test_hafiza_yokken_bos_metin(tmp_path):
    assert hafiza.hafiza_oku(tmp_path / "yok.md") == ""


def test_hafiza_yaz_oku(tmp_path):
    dosya = tmp_path / "hafiza.md"
    hafiza.hafiza_yaz("bitkiler: Fikus ve Begonya", dosya)
    assert hafiza.hafiza_oku(dosya) == "bitkiler: Fikus ve Begonya"


def test_not_ekle_madde_olarak_sona_eklenir(tmp_path):
    dosya = tmp_path / "hafiza.md"
    hafiza.hafiza_yaz("başlık", dosya)
    hafiza.hafiza_not_ekle("bitkiler yarın sulanacak", dosya)
    metin = hafiza.hafiza_oku(dosya)
    assert metin.startswith("başlık")
    assert "- bitkiler yarın sulanacak" in metin


def test_sinir_asilirsa_en_eski_satirlar_atilir(tmp_path):
    dosya = tmp_path / "hafiza.md"
    satirlar = "\n".join("satır %04d" % i for i in range(600))  # ~6000 kr
    sonuc = hafiza.hafiza_yaz(satirlar, dosya)
    assert len(sonuc) <= hafiza.SINIR
    assert "satır 0599" in sonuc      # en yeni kalır
    assert "satır 0000" not in sonuc  # en eski gider


def test_tek_dev_satir_kaba_kesilir(tmp_path):
    dosya = tmp_path / "hafiza.md"
    sonuc = hafiza.hafiza_yaz("x" * (hafiza.SINIR + 100), dosya)
    assert len(sonuc) == hafiza.SINIR


def test_arsiv_gunluk_jsonl_dosyasina_yazar(tmp_path):
    an = datetime(2026, 8, 14, 21, 5, 3)
    hafiza.arsiv_yaz({"kim": "kullanici", "metin": "selam"}, klasor=tmp_path, simdi=an)
    hafiza.arsiv_yaz({"kim": "haaland", "metin": "merhaba!"}, klasor=tmp_path, simdi=an)
    kayitlar = hafiza.arsiv_oku("2026-08-14", klasor=tmp_path)
    assert len(kayitlar) == 2
    assert kayitlar[0]["metin"] == "selam"
    assert kayitlar[0]["saat"] == "21:05:03"


def test_arsiv_olmayan_gun_bos_liste(tmp_path):
    assert hafiza.arsiv_oku("2020-01-01", klasor=tmp_path) == []
