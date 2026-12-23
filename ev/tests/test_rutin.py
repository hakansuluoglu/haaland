import json

from ev import rutin
from ev.tests import ornekler


class SahteSurucu:
    def __init__(self, patlar=False):
        self.patlar = patlar
        self.cagrilar = []

    def eylem(self, ad, deger=None):
        if self.patlar:
            raise OSError("ulasilamiyor")
        self.cagrilar.append((ad, deger))


RUTIN = {"tetik": ["iyi geceler"],
         "eylemler": [
             {"cihaz": "salon_isik", "eylem": "kapat"},
             {"cihaz": "tv", "eylem": "kapat"},
             {"cihaz": "gece_lambasi", "eylem": "parlaklik", "deger": 10}]}
CIHAZLAR = {"salon_isik": {"ad": "Salon ışığı"},
            "tv": {"ad": "Televizyon"},
            "gece_lambasi": {"ad": "Gece lambası"}}


def test_yukle_ve_tetik_listesi(tmp_path):
    dosya = tmp_path / "rutinler.json"
    dosya.write_text(json.dumps({"iyi_geceler": RUTIN}), encoding="utf-8")
    r = rutin.yukle(dosya)
    assert rutin.tetik_listesi(r) == [("iyi_geceler", ["iyi geceler"])]


def test_calistir_hata_durdurmaz():
    suruculer = {"salon_isik": SahteSurucu(), "tv": SahteSurucu(patlar=True),
                 "gece_lambasi": SahteSurucu()}
    sonuclar = rutin.calistir(RUTIN, suruculer)
    assert sonuclar[0] == ("salon_isik", True, None)
    assert sonuclar[1][0:2] == ("tv", False)
    assert sonuclar[2] == ("gece_lambasi", True, None)
    # deger tasinmis mi?
    assert suruculer["gece_lambasi"].cagrilar == [("parlaklik", 10)]


def test_ozet_hepsi_tamam():
    sonuclar = [("salon_isik", True, None)]
    assert rutin.ozet("iyi_geceler", sonuclar, CIHAZLAR) == \
        "iyi geceler — tamam"


def test_ozet_kismi_hata():
    sonuclar = [("salon_isik", True, None), ("tv", False, "ulasilamiyor")]
    assert rutin.ozet("iyi_geceler", sonuclar, CIHAZLAR) == \
        "iyi geceler — ama Televizyon'a ulaşamadım"


def test_bilinmeyen_cihaz_hata_sayilir():
    sonuclar = rutin.calistir(
        {"tetik": [], "eylemler": [{"cihaz": "yok", "eylem": "ac"}]}, {})
    assert sonuclar[0][0:2] == ("yok", False)
    assert "tanimli degil" in sonuclar[0][2]


def test_ornek_rutinler_cihazlari_ornek_kayitta_var():
    """rutinler.ornek.json yalniz cihazlar.ornek.json'daki cihazlari anmali
    (adimlar, mod bitis adimlari, surekli kurallar, kosullar)."""
    from ev import kayit

    cihazlar, _ = kayit.yukle(ornekler.CIHAZLAR, ornekler.KOK / "yok.json",
                              ogrenilen_dosya=False)
    for ad, r in rutin.yukle(ornekler.RUTINLER).items():
        adimlar = (r.get("eylemler", []) + r.get("surekli", [])
                   + r.get("mod_bitis", {}).get("eylemler", []))
        kosullu = list(r.get("kosul", {})) + list(
            r.get("mod_bitis", {}).get("kosul", {}))
        for kimlik in kosullu:
            assert kimlik in cihazlar, \
                "%s rutininin kosulu bilinmeyen cihaz aniyor: %s" % (ad, kimlik)
        for e in adimlar:
            assert e["cihaz"] in cihazlar, \
                "%s rutini bilinmeyen cihaz aniyor: %s" % (ad, e["cihaz"])
