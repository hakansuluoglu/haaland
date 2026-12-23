import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import dinleyici, gurultu


def _esik(**kw):
    return gurultu.UyarlamaliEsik(taban_esik=0.02, oran=0.2, **kw)


def test_arka_plan_olculmeden_bugunku_esikler():
    e = _esik()
    assert e.baslangic() == 0.02
    assert e.devam(tepe=0.2) == pytest.approx(0.04)   # oran x tepe
    assert e.devam(tepe=0.05) == 0.02                 # taban esigin altina inmez


def test_tek_ornek_yetmez_iki_ornekle_olculur():
    e = _esik()
    e.arka_plan(0.03)
    assert e.taban() is None and e.baslangic() == 0.02
    e.arka_plan(0.03)
    assert e.taban() == pytest.approx(0.03)


def test_sakin_odada_hicbir_sey_degismez():
    e = _esik()
    for seviye in (0.004, 0.006, 0.003, 0.008, 0.005):
        e.arka_plan(seviye)
    assert e.baslangic() == 0.02
    assert e.devam(tepe=0.2) == pytest.approx(0.04)
    assert e.devam(tepe=0.046) == 0.02  # kisik sesli kullanici korunur


def test_yuksek_arka_planda_baslangic_ve_devam_esigi_yukselir():
    # canli kayit: konusmadan once 0.030 0.016 0.036, tepe 0.196, sonra
    # 0.033-0.063 arka plan
    e = _esik()
    for seviye in (0.030, 0.016, 0.036):
        e.arka_plan(seviye)
    assert e.taban() == pytest.approx(0.030)
    assert e.baslangic() == pytest.approx(0.045)       # 1.5 x taban
    devam = e.devam(tepe=0.196)
    assert devam == pytest.approx(0.075)               # 2.5 x taban
    assert all(seviye < devam for seviye in (0.062, 0.058, 0.063, 0.047))
    assert all(seviye >= devam for seviye in (0.102, 0.101, 0.115))


def test_devam_esigi_tepenin_belli_oranini_asamaz():
    """Arka plan ne kadar yuksek olculurse olculsun, kullanicinin tepe
    seviyesinin UST_ORAN'i ustundeki ses hep konusma sayilir."""
    e = _esik()
    for _ in range(4):
        e.arka_plan(0.07)
    assert e.devam(tepe=0.30) == pytest.approx(gurultu.UST_ORAN * 0.30)
    assert e.devam(tepe=0.09) == pytest.approx(gurultu.UST_ORAN * 0.09)
    assert e.devam(tepe=0.09) >= 0.02


def test_medyan_tek_tuk_yuksek_parcadan_etkilenmez():
    e = _esik()
    for seviye in (0.004, 0.005, 0.060, 0.004, 0.006):  # bir tikirti
        e.arka_plan(seviye)
    assert e.taban() == pytest.approx(0.005)
    assert e.baslangic() == 0.02


def test_sifir_seviye_olcum_sayilmaz():
    # Ag sustugunda kaynak sifir dolu parca uretir: bu oda sessizligi degil.
    e = _esik()
    for seviye in (0.0, 0.0, 0.0, 0.03, 0.03):
        e.arka_plan(seviye)
    assert e.taban() == pytest.approx(0.03)


def test_pencere_eski_ornekleri_unutur():
    e = _esik(pencere=4)
    for seviye in (0.05, 0.05, 0.05, 0.05):
        e.arka_plan(seviye)
    for seviye in (0.004, 0.004, 0.004, 0.004):
        e.arka_plan(seviye)
    assert e.taban() == pytest.approx(0.004)


def test_sifirla_olcumu_atar():
    e = _esik()
    e.arka_plan(0.05)
    e.arka_plan(0.05)
    e.sifirla()
    assert e.taban() is None and e.baslangic() == 0.02


def test_varsayilanlar_dinleyici_sabitlerinden_gelir():
    e = gurultu.UyarlamaliEsik()
    assert e.baslangic() == dinleyici.CIHAZ_ESIK
    assert e.devam(tepe=0.2) == pytest.approx(dinleyici.CIHAZ_ORAN * 0.2)


def test_ortamdan_kur_varsayilan_kapali_yalniz_olcer():
    """Varsayilan: olcum var, uyarlama yok. Yalniz SES_UYARLAMALI_ESIK=1 acar."""
    assert gurultu.ortamdan_kur({}).etkin is False
    assert gurultu.ortamdan_kur({"SES_UYARLAMALI_ESIK": "0"}).etkin is False
    assert gurultu.ortamdan_kur({"SES_UYARLAMALI_ESIK": "1"}).etkin is True


def test_kapaliyken_esikler_bugunku_sabit_kural_ama_olcum_surer():
    e = _esik(etkin=False)
    for seviye in (0.030, 0.016, 0.036):
        e.arka_plan(seviye)
    # uygulanan esikler: birebir eski kural (CIHAZ_ESIK, CIHAZ_ORAN x tepe)
    assert e.baslangic() == 0.02
    assert e.devam(tepe=0.196) == pytest.approx(0.2 * 0.196)
    assert e.devam(tepe=0.05) == pytest.approx(0.2 * 0.05)  # taban esige yuvarlanmaz
    # ama olcum ve "acik olsaydi" degerleri kayit icin hazir
    assert e.taban() == pytest.approx(0.030)
    assert e.uyarlanmis_baslangic() == pytest.approx(0.045)
    assert e.uyarlanmis_devam(0.196) == pytest.approx(0.075)


# --- Tur ici taban: arka planda KONUSMA / muzik varken -----------------------
# Gercek kayit (muzik + TV acik): "Sarı ışığı kapatsana."
# Soz 1.3-2.3 sn (parca 5-8); VAD arka plandaki konusmaya da "konusma" dedigi
# icin konusma-oncesi olcum YOK, eski kural turu 10 sn acik tuttu.
KONUSMALI_ARKA_PLAN = (0.020, 0.039, 0.046, 0.074, 0.031, 0.151, 0.129, 0.193,
                       0.167, 0.042, 0.017, 0.068, 0.078, 0.052, 0.078)


def test_on_olcum_yokken_taban_turun_zayif_parcalarindan_olculur():
    e = _esik()
    for seviye in KONUSMALI_ARKA_PLAN[:9]:
        e.tur_parcasi(seviye)
    assert e.taban() is None                  # konusma-oncesi olcum yok
    # zayif (< 0.5 x tepe): 0.020 0.039 0.046 0.074 0.031 -> medyan 0.039
    assert e.tur_tabani(tepe=0.193) == pytest.approx(0.039)
    # 2.5 x 0.039 = 0.0975, ama tepenin %40'ini asamaz
    assert e.devam(tepe=0.193) == pytest.approx(0.4 * 0.193)
    assert e.baslangic() == 0.02              # baslangic esigi degismez


# Sakin oda, uyaninca hemen baslayan uzun cumle: kisik heceler arka plan DEGIL.
KISIK_HECELI_CUMLE = (0.25, 0.06, 0.05, 0.27, 0.07, 0.06, 0.08, 0.07, 0.20, 0.06)


def test_soz_ilk_parcada_basladiysa_kisik_heceler_taban_sayilmaz():
    e = _esik()
    for seviye in KISIK_HECELI_CUMLE:
        e.tur_parcasi(seviye)
        assert e.tur_tabani(tepe=0.27) is None
    assert e.devam(tepe=0.27) == pytest.approx(0.2 * 0.27)   # bugunku kural


def test_tur_ici_taban_yalniz_ilk_guclu_parcadan_oncekilerden_olculur():
    e = _esik()
    for seviye in (0.03, 0.05, 0.20, 0.09, 0.08, 0.09):   # sonrakiler sayilmaz
        e.tur_parcasi(seviye)
    assert e.tur_tabani(tepe=0.20) == pytest.approx(0.04)
    tek = _esik()
    for seviye in (0.03, 0.20, 0.05, 0.05):               # bastaki tek parca
        tek.tur_parcasi(seviye)
    assert tek.tur_tabani(tepe=0.20) is None


def test_tur_ici_taban_sakin_odada_bir_sey_degistirmez():
    e = _esik()
    for seviye in (0.004, 0.006, 0.20, 0.10, 0.005, 0.004, 0.006):
        e.tur_parcasi(seviye)
    assert e.tur_tabani(tepe=0.20) == pytest.approx(0.005)
    assert e.devam(tepe=0.20) == pytest.approx(0.04)


def test_on_olcum_varsa_tur_ici_taban_kullanilmaz():
    e = _esik()
    for seviye in (0.004, 0.005, 0.006):
        e.arka_plan(seviye)
    for seviye in KONUSMALI_ARKA_PLAN[:9]:
        e.tur_parcasi(seviye)
    assert e.devam(tepe=0.193) == pytest.approx(0.2 * 0.193)


def test_tur_ici_taban_sifir_parcayi_saymaz_ve_sifirla_atar():
    e = _esik()
    for seviye in (0.0, 0.0, 0.03, 0.04, 0.03, 0.04, 0.2):
        e.tur_parcasi(seviye)
    assert e.tur_tabani(tepe=0.2) == pytest.approx(0.035)   # sifirlar yok
    e.sifirla()
    assert e.tur_tabani(tepe=0.2) is None


def test_kapaliyken_tur_ici_taban_esigi_degistirmez():
    e = _esik(etkin=False)
    for seviye in KONUSMALI_ARKA_PLAN[:9]:
        e.tur_parcasi(seviye)
    assert e.devam(tepe=0.193) == pytest.approx(0.2 * 0.193)
    assert e.uyarlanmis_devam(0.193) == pytest.approx(0.4 * 0.193)  # "acik olsaydi"
