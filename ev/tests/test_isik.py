"""Isik suruculerinin ortak yardimcilari (ev/isik.py)."""
import pytest

from ev import isik


def test_hex_coz_ve_yaz():
    assert isik.hex_coz("#ff8800") == (255, 136, 0)
    assert isik.hex_coz("FF8800") == (255, 136, 0)      # panel disi cagri
    assert isik.hex_coz("  #0a0B0c ") == (10, 11, 12)
    assert isik.hex_yaz(255, 136, 0) == "#ff8800"
    assert isik.hex_yaz(300, -4, 12.6) == "#ff000d"      # sinirlar + yuvarlar


@pytest.mark.parametrize("bozuk", [
    "", "#fff", "kirmizi", "#ff88zz", "#ff88001", None, 16711680, 3.5,
    ["#ff0000"]])
def test_hex_coz_bozuk_deger_turkce_hata(bozuk):
    with pytest.raises(ValueError) as bilgi:
        isik.hex_coz(bozuk)
    assert "#rrggbb" in str(bilgi.value)


def test_ton_en_parlak_bileseni_255e_ceker():
    # Renk yalniz TONU tasir (parlaklik ayri eylem): koyu kirmizi = kirmizi.
    assert isik.ton((64, 0, 0)) == (255, 0, 0)
    assert isik.ton((255, 128, 0)) == (255, 128, 0)
    assert isik.ton((10, 20, 40)) == (64, 128, 255)
    assert isik.renk_coz("#400000") == (255, 0, 0)


def test_siyah_renk_degildir():
    with pytest.raises(ValueError) as bilgi:
        isik.renk_coz("#000000")
    assert "siyah" in str(bilgi.value)


def test_sinirla():
    assert isik.sinirla(5, 10, 100, "parlaklik") == 10
    assert isik.sinirla(250, 10, 100, "parlaklik") == 100
    assert isik.sinirla("40", 1, 100, "parlaklik") == 40   # ses/HTTP metni
    assert isik.sinirla(39.6, 1, 100, "parlaklik") == 40
    assert isik.sinirla("2700", 1700, 6500, "renk sicakligi") == 2700


@pytest.mark.parametrize("bozuk", ["sicak", None, "", float("nan"),
                                   float("inf"), [30]])
def test_sinirla_sayi_olmayan_deger(bozuk):
    with pytest.raises(ValueError) as bilgi:
        isik.sinirla(bozuk, 1, 100, "parlaklik")
    assert "parlaklik" in str(bilgi.value)


def test_adimla():
    adim = isik.PARLAKLIK_ADIMI
    assert adim == 20
    assert isik.adimla(80, -1) == 60
    assert isik.adimla(80, +1) == 100
    assert isik.adimla(15, -1) == 1            # tabana oturur
    assert isik.adimla(15, -1, en_az=10) == 10
    assert isik.adimla(1, -1) is None          # zaten en kisik: is yok
    assert isik.adimla(100, +1) is None
    assert isik.adimla(None, -1) is None       # cihaz parlaklik bildirmedi
