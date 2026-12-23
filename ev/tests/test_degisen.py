"""ev/degisen.py: sesli turda degisen cihazin kisa degeri."""
import pytest

from ev import degisen, panel_bilgi
from ev.suruculer import samsung_klima


def _bilgiler(*adlar, ozel=None):
    """Eylem adlarindan panel cizim bilgisi (degersizler dugme)."""
    class Nesne:
        EYLEM_BILGI = ozel or {}
    return panel_bilgi.eylem_bilgisi(
        Nesne(), [{"ad": ad, "deger": ad not in ("ac", "kapat", "durum")}
                  for ad in adlar])


ISIK = _bilgiler("ac", "kapat", "durum", "parlaklik", "parlaklik_kis",
                 "renk", "renk_sicakligi")
KLIMA = _bilgiler("ac", "kapat", "durum", "sicaklik_ayarla", "mod",
                  "fan_hizi", ozel=samsung_klima.SamsungKlimaSurucu.EYLEM_BILGI)
TEMIZLEYICI = _bilgiler("ac", "kapat", "durum", "mod", "fan_hizi", ozel={
    "mod": {"tip": "secenek", "oneriler": [("Otomatik", "otomatik"),
                                           ("Elle", "elle")]},
    "fan_hizi": {"etiket": "Fan hızı (elle mod)", "tip": "aralik",
                 "en_az": 1, "en_cok": 3, "durum_alani": "fan_hizi"}})
TV = _bilgiler("ac", "kapat", "durum", "ses", "ses_yukselt", "sessiz",
               "uygulama")


@pytest.mark.parametrize("eylem, deger, durum, bilgiler, beklenen", [
    # isik
    ("parlaklik", 80, None, ISIK, "%80"),
    ("parlaklik", "45", None, ISIK, "%45"),
    ("kapat", None, None, ISIK, "Kapalı"),
    ("ac", None, {"acik": True, "parlaklik": 80}, ISIK, "%80"),
    ("ac", None, {"acik": True}, ISIK, "Açık"),
    ("ac", None, None, ISIK, "Açık"),
    # "ac" basarili ama durum henuz eski (kapali): komut kazanir
    ("ac", None, {"acik": False}, ISIK, "Açık"),
    ("parlaklik_kis", None, {"acik": True, "parlaklik": 40}, ISIK, "%40"),
    ("parlaklik_kis", None, {"acik": False}, ISIK, "Kapalı"),
    ("renk", "#ff0000", {"acik": True, "parlaklik": 100}, ISIK, "%100"),
    # klima: hedef sicaklik, oda sicakligi degil
    ("sicaklik_ayarla", 22, None, KLIMA, "22°"),
    ("ac", None, {"acik": True, "sicaklik": 27.5, "hedef_sicaklik": 22.5},
     KLIMA, "22,5°"),
    ("mod", "sogutma", None, KLIMA, "Soğutma"),
    ("fan_hizi", "orta", None, KLIMA, "Orta"),
    # temizleyici
    ("fan_hizi", 1, None, TEMIZLEYICI, "Kademe 1"),
    ("mod", "otomatik", None, TEMIZLEYICI, "Otomatik"),
    ("ac", None, {"acik": True, "mod": "otomatik", "fan_hizi": 2},
     TEMIZLEYICI, "Açık"),
    # tv
    ("ac", None, {"acik": True, "ses": 12}, TV, "Açık"),
    ("kapat", None, {"acik": True}, TV, "Kapalı"),
    ("ses", 15, None, TV, "Ses 15"),
    ("ses_yukselt", None, {"acik": True, "ses": 16}, TV, "Ses 16"),
    ("sessiz", None, None, TV, "Sessiz"),
    ("uygulama", "Netflix", None, TV, "Netflix"),
    ("uygulama", "youtube", None, TV, "YouTube"),
    # supurge: surucunun kendi Turkce durumu
    ("supur", None, {"acik": True, "durum": "Süpürüyor", "pil": 80},
     _bilgiler("supur", "durum"), "Süpürüyor"),
    ("supur", None, None, _bilgiler("supur", "durum"), "Süpürüyor"),
    ("sarja_gonder", None, {"acik": False, "durum": "istasyona dönüyor"},
     _bilgiler("sarja_gonder", "durum"), "İstasyona dönüyor"),
    ("duraklat", None, {"acik": False}, _bilgiler("duraklat", "durum"),
     "Kapalı"),
    ("sarja_gonder", None, {"acik": True, "durum": "istasyona dönüyor"},
     _bilgiler("sarja_gonder", "durum"), "İstasyona dönüyor"),
    # bilinmeyen cihaz / eylem: genel yol (etiket)
    ("kahve_yap", None, None, _bilgiler("kahve_yap"), "Kahve yap"),
    ("garip_is", None, None, {}, "Garip is"),
])
def test_ozet(eylem, deger, durum, bilgiler, beklenen):
    assert degisen.ozet(eylem, deger, durum, bilgiler) == beklenen


def test_kesin_degerde_cihaza_sorulmaz():
    assert not degisen.durum_gerekir_mi("kapat", None, ISIK["kapat"])
    assert not degisen.durum_gerekir_mi("parlaklik", 80, ISIK["parlaklik"])
    assert not degisen.durum_gerekir_mi(
        "sicaklik_ayarla", 22, KLIMA["sicaklik_ayarla"])
    assert degisen.durum_gerekir_mi("ac", None, ISIK["ac"])
    assert degisen.durum_gerekir_mi("parlaklik_kis", None,
                                    ISIK["parlaklik_kis"])


@pytest.mark.parametrize("eylem", ["durum", "ozet", "ayrinti", "saglik",
                                   "bildirim", "tus"])
def test_okuma_eylemleri_degisen_sayilmaz(eylem):
    assert not degisen.degistirir_mi(eylem)


def test_durum_tipli_eylem_degisen_sayilmaz():
    assert not degisen.degistirir_mi("rapor", {"tip": "durum"})
    assert degisen.degistirir_mi("ac", ISIK["ac"])


def test_uzun_yazi_kisalir():
    yazi = degisen.ozet("supur", None, {"acik": True, "durum": "ç" * 80}, {})
    assert len(yazi) == degisen.OZET_SINIRI and yazi.endswith("…")


def test_birlestir_son_deger_ilk_yerinde_ve_sinirli():
    liste = []
    degisen.birlestir(liste, [{"kimlik": "a", "tur": "isik", "ozet": "%10"},
                              {"kimlik": "b", "tur": "tv", "ozet": "Açık"}])
    degisen.birlestir(liste, [{"kimlik": "a", "tur": "isik", "ozet": "%90"},
                              {"kimlik": "a", "tur": "rutin", "ozet": "2 cihaz"},
                              "bozuk"])
    assert [(k["kimlik"], k["tur"], k["ozet"]) for k in liste] == [
        ("a", "isik", "%90"), ("b", "tv", "Açık"), ("a", "rutin", "2 cihaz")]
    degisen.birlestir(liste, [{"kimlik": str(i), "tur": "isik"}
                              for i in range(20)])
    assert len(liste) == degisen.LISTE_SINIRI
