from ev import panel_bilgi
from ev.suruculer import webos, wiz
from ev.surucu import eylem_listesi


def _bilgi(nesne, cihaz):
    return panel_bilgi.cihaz_paneli(cihaz, nesne, eylem_listesi(nesne))


def test_isik_parlaklik_surgusu():
    cihaz = {"surucu": "wiz", "tur": "isik", "adres": "192.0.2.1"}
    panel = _bilgi(wiz.WizSurucu(cihaz, {}), cihaz)
    e = panel["eylemler"]
    assert set(e) == {"ac", "kapat", "parlaklik", "durum", "renk",
                      "renk_sicakligi", "parlaklik_kis", "parlaklik_yukselt"}
    assert e["parlaklik"]["tip"] == "aralik"
    # WiZ 10'un altini kabul etmez: surucu kendi tabanini bildirir.
    assert (e["parlaklik"]["en_az"], e["parlaklik"]["en_cok"]) == (10, 100)
    assert e["ac"]["grup"] == "guc" and e["kapat"]["grup"] == "guc"
    assert e["durum"]["tip"] == "durum"
    assert e["renk"]["tip"] == "renk"
    assert e["renk_sicakligi"]["tip"] == "aralik"
    assert (e["renk_sicakligi"]["en_az"],
            e["renk_sicakligi"]["en_cok"]) == (2200, 6500)
    # Adim dugmeleri (sesli "kıs" icin) katlanir bolumde, Turkce etiketli.
    for ad, etiket in (("parlaklik_kis", "Kıs"),
                       ("parlaklik_yukselt", "Parlat")):
        assert e[ad] == dict(e[ad], etiket=etiket, tip="dugme", grup="diger")
    # Kartta sira: parlaklik, renk sicakligi, renk.
    assert (e["parlaklik"]["sira"] < e["renk_sicakligi"]["sira"]
            < e["renk"]["sira"])


def test_isik_suruculeri_kendi_kelvin_araligini_bildirir():
    from ev.suruculer import hue, yeelight
    cihaz = {"surucu": "x", "tur": "isik", "adres": "192.0.2.1",
             "hue_id": "k"}
    beklenen = {
        wiz.WizSurucu(cihaz, {}): (10, 2200, 6500),
        yeelight.YeelightSurucu(cihaz, {}): (1, 1700, 6500),
        hue.HueSurucu(cihaz, {"hue_anahtar": "a"}): (1, 2000, 6500),
    }
    for nesne, (taban, en_az, en_cok) in beklenen.items():
        e = _bilgi(nesne, cihaz)["eylemler"]
        assert e["parlaklik"]["en_az"] == taban, nesne
        assert (e["renk_sicakligi"]["en_az"],
                e["renk_sicakligi"]["en_cok"]) == (en_az, en_cok), nesne
        assert e["renk_sicakligi"]["birim"] == "K"


def test_tv_ses_ve_uygulama():
    cihaz = {"surucu": "webos", "tur": "tv", "adres": "192.0.2.1"}
    nesne = webos.WebosSurucu(cihaz, {"webos_anahtar": "x"})
    e = _bilgi(nesne, cihaz)["eylemler"]
    assert e["ses"]["tip"] == "aralik"
    assert e["ses_kis"]["tip"] == "dugme"
    assert e["uygulama"]["tip"] == "metin"
    assert {"etiket": "Netflix", "deger": "Netflix"} in e["uygulama"]["oneriler"]
    assert e["tus"]["tip"] == "secenek"
    assert e["tus"]["grup"] == "diger"
    # Her eylemin etiketi, tipi, grubu ve sirasi vardir.
    for ad, b in e.items():
        assert b["etiket"] and b["tip"] and b["grup"], ad
        assert isinstance(b["sira"], int), ad


class Bilinmeyen:
    def eylem(self, ad, deger=None):
        pass

    def buhar_ver(self):
        pass

    def hiz_ayarla(self, deger):
        """1-3 arasi hiz."""


def test_bilinmeyen_eylem_genel_denetim_olur():
    nesne = Bilinmeyen()
    e = _bilgi(nesne, {"surucu": "yeni", "tur": "diger"})["eylemler"]
    assert e["buhar_ver"] == {"etiket": "Buhar ver", "tip": "dugme",
                              "grup": "ana", "sira": 500}
    assert e["hiz_ayarla"]["tip"] == "metin"
    assert e["hiz_ayarla"]["etiket"] == "Hiz ayarla"


class RenkliIsik:
    """Surucu kendi eylemini tanitabilir: EYLEM_BILGI varsayilani ezer."""
    EYLEM_BILGI = {"parlaklik": {"en_az": 10},
                   "sahne": {"etiket": "Sahne", "tip": "secenek",
                             "oneriler": ["film", "okuma"]}}

    def eylem(self, ad, deger=None):
        pass

    def parlaklik(self, deger):
        pass

    def renk(self, deger):
        pass

    def renk_sicakligi(self, deger):
        pass

    def sahne(self, deger):
        pass


def test_surucu_kendi_bilgisini_verebilir():
    e = _bilgi(RenkliIsik(), {"surucu": "hue", "tur": "isik"})["eylemler"]
    assert e["parlaklik"]["en_az"] == 10          # ezildi
    assert e["parlaklik"]["en_cok"] == 100        # varsayilan kaldi
    assert e["renk"]["tip"] == "renk"
    assert e["renk_sicakligi"]["tip"] == "aralik"
    assert e["sahne"]["oneriler"] == [{"etiket": "film", "deger": "film"},
                                      {"etiket": "okuma", "deger": "okuma"}]


def test_bulut_suruculeri_seyrek_yoklanir():
    yerel = panel_bilgi.yoklama_sn({"surucu": "wiz"})
    bulut = panel_bilgi.yoklama_sn({"surucu": "smartthings"})
    assert 5 <= yerel <= 10
    assert bulut >= 60
    # kahve makinesi durum()'u onbellekten: sik sorulabilir
    assert panel_bilgi.yoklama_sn({"surucu": "homeconnect_yerel"}) == yerel
