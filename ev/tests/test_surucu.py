import pytest

from ev import surucu


@surucu.kaydet("sahte")
class SahteSurucu(surucu.Surucu):
    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self.cagrilar = []

    def ac(self):
        self.cagrilar.append(("ac", None))

    def kapat(self):
        self.cagrilar.append(("kapat", None))

    def parlaklik(self, deger):
        self.cagrilar.append(("parlaklik", deger))


CIHAZLAR = {"x": {"ad": "X", "oda": "salon", "tur": "isik",
                  "surucu": "sahte", "takma_adlar": []}}


def test_olustur_surucu_nesneleri_kurar():
    nesneler = surucu.olustur(CIHAZLAR, {})
    assert isinstance(nesneler["x"], SahteSurucu)
    assert nesneler["x"].cihaz["ad"] == "X"


def test_olustur_bilinmeyen_surucu_hata():
    bozuk = {"x": {"ad": "X", "oda": "s", "tur": "isik", "surucu": "yok"}}
    with pytest.raises(ValueError, match="yok"):
        surucu.olustur(bozuk, {})


def test_eylem_metoda_yonlendirir():
    s = SahteSurucu(CIHAZLAR["x"], {})
    s.eylem("kapat")
    s.eylem("parlaklik", 10)
    assert s.cagrilar == [("kapat", None), ("parlaklik", 10)]


def test_eylem_bilinmeyen_ad_keyerror():
    s = SahteSurucu(CIHAZLAR["x"], {})
    with pytest.raises(KeyError):
        s.eylem("ucus_modu")


def test_taban_sinif_notimplemented():
    s = surucu.Surucu({"ad": "Y"}, {})
    with pytest.raises(NotImplementedError):
        s.ac()


class IcHataliSurucu(surucu.Surucu):
    def ac(self):
        return {}["yok"]            # surucunun ic hatasi (KeyError)

    def kapat(self):
        pass

    def isim(self, deger, ek=None):
        return (deger, ek)


def test_eylemin_icinden_kacan_keyerror_bilinmeyen_eylem_sanilmaz():
    """Bilinmeyen eylem KeyError'dur (ust katman 404 / "bunu yapamıyor"
    der); surucunun ICINDEN kacan KeyError ise ic hatadir (502 / "cevap
    vermedi") — eskiden "boyle eylem yok" diye 404 olurdu."""
    s = IcHataliSurucu({}, {})
    with pytest.raises(KeyError):
        s.eylem("ucus")
    with pytest.raises(RuntimeError, match="ac") as bilgi:
        s.eylem("ac")
    assert not isinstance(bilgi.value, KeyError)


def test_deger_isteyen_eylem_degersiz_kisa_hata_verir():
    """Ham Python TypeError metni ("missing 1 required positional
    argument") yerine kisa Turkce cumle; sunucu 400 der."""
    s = IcHataliSurucu({}, {})
    with pytest.raises(surucu.DegerGerekli, match="isim") as bilgi:
        s.eylem("isim")
    assert "positional" not in str(bilgi.value)
    assert isinstance(bilgi.value, TypeError)       # eski yakalayicilar
    assert s.eylem("isim", 3) == (3, None)
    s.eylem("kapat")                                  # degersiz eylem
