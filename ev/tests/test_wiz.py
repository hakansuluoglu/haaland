import pytest

from ev import isik
from ev.suruculer import wiz

CIHAZ = {"ad": "Salon ışığı", "oda": "salon", "tur": "isik",
         "surucu": "wiz", "adres": "192.0.2.1", "takma_adlar": []}


def _kur(monkeypatch, yanit=None):
    s = wiz.WizSurucu(CIHAZ, {})
    gidenler = []

    def sahte_gonder(mesaj):
        gidenler.append(mesaj)
        return yanit if yanit is not None else {"result": {"success": True}}

    monkeypatch.setattr(s, "_gonder", sahte_gonder)
    return s, gidenler


def test_ac_dogru_paket(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.ac()
    assert gidenler == [{"method": "setState", "params": {"state": True}}]


def test_kapat_dogru_paket(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.kapat()
    assert gidenler == [{"method": "setState", "params": {"state": False}}]


def test_parlaklik_sinirlanir(monkeypatch):
    # WiZ 10 altini kabul etmez; 0-9 -> 10, 100 ustu -> 100.
    s, gidenler = _kur(monkeypatch)
    s.parlaklik(5)
    s.parlaklik(250)
    assert gidenler[0]["params"]["dimming"] == 10
    assert gidenler[1]["params"]["dimming"] == 100


def test_durum(monkeypatch):
    s, _ = _kur(monkeypatch,
                yanit={"result": {"state": True, "dimming": 80}})
    assert s.durum() == {"acik": True, "parlaklik": 80,
                         "renk": None, "renk_sicakligi": None}


def test_yanit_kontrol_cihaz_hatasi_firlatir():
    yanit = {"error": {"code": -32600, "message": "Invalid Request"}}
    with pytest.raises(RuntimeError) as bilgi:
        wiz._yanit_kontrol(yanit)
    assert "Invalid Request" in str(bilgi.value)


def test_yanit_kontrol_normal_yanit_gecer():
    yanit = {"result": {"state": True, "dimming": 80}}
    assert wiz._yanit_kontrol(yanit) is yanit


def test_saglik_ulasamayinca_exception(monkeypatch):
    s = wiz.WizSurucu(CIHAZ, {})

    def patlat(mesaj):
        raise OSError("timeout")

    monkeypatch.setattr(s, "_gonder", patlat)
    with pytest.raises(OSError):
        s.saglik()


def test_surucu_kayitli():
    from ev import surucu
    surucu.olustur({"x": CIHAZ}, {})  # ValueError firlatmamali


# --- renk, renk sicakligi, parlaklik adimi ---

RGB_AMPUL = {"result": {"moduleName": "ESP01_SHRGB1C_31", "fwVersion": "1.25.0"}}
TW_AMPUL = {"result": {"moduleName": "ESP01_SHTW1C_31"}}
DW_AMPUL = {"result": {"moduleName": "ESP06_SHDW9_01"}}


def _kur2(monkeypatch, sistem=RGB_AMPUL, pilot=None):
    """Yonteme gore yanit veren sahte ampul; setPilot'lar `ayarlar`da."""
    s = wiz.WizSurucu(CIHAZ, {})
    gidenler = []

    def sahte_gonder(mesaj):
        gidenler.append(mesaj)
        if mesaj["method"] == "getSystemConfig":
            if isinstance(sistem, Exception):
                raise sistem
            return sistem
        if mesaj["method"] == "getPilot":
            return {"result": pilot or {"state": True, "dimming": 80}}
        return {"result": {"success": True}}

    monkeypatch.setattr(s, "_gonder", sahte_gonder)
    return s, gidenler


def _ayarlar(gidenler):
    return [g["params"] for g in gidenler if g["method"] == "setPilot"]


def test_parlaklik_kapali_ampulu_de_acar(monkeypatch):
    # "yüzde 30 yap" kapali ampulde de gorunur olsun: state ayni datagramda.
    s, gidenler = _kur(monkeypatch)
    s.parlaklik(30)
    assert gidenler == [{"method": "setPilot",
                         "params": {"state": True, "dimming": 30}}]


def test_renk_hex_rgb_olarak_gider_ve_acar(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    s.renk("#ff8800")
    assert _ayarlar(gidenler) == [{"state": True, "r": 255, "g": 136, "b": 0}]


def test_renk_yalniz_ton_tasir(monkeypatch):
    # Koyu kirmizi = kirmizi; parlaklik (dimming) renkle birlikte degismez.
    s, gidenler = _kur2(monkeypatch)
    s.renk("#400000")
    assert _ayarlar(gidenler) == [{"state": True, "r": 255, "g": 0, "b": 0}]


def test_renk_bozuk_deger_ampule_gitmez(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    for bozuk in ("#000000", "mavi", "#12345", 255):
        with pytest.raises(ValueError):
            s.renk(bozuk)
    assert gidenler == []


def test_ampul_sinifi_bir_kez_sorulur(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    s.renk("#ff0000")
    s.renk("#00ff00")
    s.renk_sicakligi(3000)
    assert [g["method"] for g in gidenler] == [
        "getSystemConfig", "setPilot", "setPilot", "setPilot"]


@pytest.mark.parametrize("sistem", [TW_AMPUL, DW_AMPUL])
def test_beyaz_ampulde_renk_acik_hata_verir(monkeypatch, sistem):
    s, gidenler = _kur2(monkeypatch, sistem=sistem)
    with pytest.raises(isik.DesteklenmiyorHatasi) as bilgi:
        s.renk("#ff0000")
    assert "renk desteklemiyor" in str(bilgi.value)
    assert _ayarlar(gidenler) == []          # ampule dokunulmadi (acilmadi)


def test_renk_sicakligi_ayarli_beyazda_calisir_duz_beyazda_hata(monkeypatch):
    s, gidenler = _kur2(monkeypatch, sistem=TW_AMPUL)
    s.renk_sicakligi(4000)
    assert _ayarlar(gidenler) == [{"state": True, "temp": 4000}]
    s, gidenler = _kur2(monkeypatch, sistem=DW_AMPUL)
    with pytest.raises(isik.DesteklenmiyorHatasi) as bilgi:
        s.renk_sicakligi(4000)
    assert "renk sicakligi desteklemiyor" in str(bilgi.value)
    assert _ayarlar(gidenler) == []


@pytest.mark.parametrize("sistem", [
    {"result": {"success": True}},                 # moduleName yok (eski fw)
    {"result": {"moduleName": "tanimsiz"}},
    {"result": {"moduleName": "ESP25_SOMETHING_01"}},
    RuntimeError("wiz hata: Method not found"),    # ampul istegi tanimiyor
])
def test_sinif_bilinmiyorsa_yine_de_denenir(monkeypatch, sistem):
    # Yanlis "desteklemiyor" demektense ampule sor: reddederse hatasi gorunur.
    s, gidenler = _kur2(monkeypatch, sistem=sistem)
    s.renk("#0000ff")
    s.renk_sicakligi(2700)
    assert _ayarlar(gidenler) == [{"state": True, "r": 0, "g": 0, "b": 255},
                                  {"state": True, "temp": 2700}]
    assert [g["method"] for g in gidenler].count("getSystemConfig") == 1


def test_sinif_sorusu_ulasamazsa_hata_yukari(monkeypatch):
    s, gidenler = _kur2(monkeypatch, sistem=OSError("timed out"))
    with pytest.raises(OSError):
        s.renk("#0000ff")
    assert _ayarlar(gidenler) == []


@pytest.mark.parametrize("ad,sinif", [
    ("ESP01_SHRGB1C_31", "RGB"), ("ESP03_DHRGB_03", "RGB"),
    ("ESP01_SHTW1C_31", "TW"), ("ESP01_SHDW1C_31", "DW"),
    ("ESP01", None), ("", None), (None, None), (5, None)])
def test_sinif_coz(ad, sinif):
    assert wiz._sinif_coz(ad) == sinif


def test_renk_sicakligi_kelvin_sinirlanir(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    s.renk_sicakligi(1000)
    s.renk_sicakligi(9000)
    s.renk_sicakligi("2700")
    assert [a["temp"] for a in _ayarlar(gidenler)] == [2200, 6500, 2700]
    with pytest.raises(ValueError):
        s.renk_sicakligi("sicak")


def test_durum_renk_modu(monkeypatch):
    s, _ = _kur2(monkeypatch, pilot={"state": True, "sceneId": 0, "r": 255,
                                     "g": 128, "b": 0, "c": 0, "w": 0,
                                     "dimming": 40})
    assert s.durum() == {"acik": True, "parlaklik": 40, "renk": "#ff8000",
                         "renk_sicakligi": None}


def test_durum_beyaz_modu(monkeypatch):
    s, _ = _kur2(monkeypatch, pilot={"state": False, "sceneId": 0,
                                     "temp": 2700, "dimming": 100})
    assert s.durum() == {"acik": False, "parlaklik": 100, "renk": None,
                         "renk_sicakligi": 2700}


def test_durum_sahne_ve_tuhaf_degerler(monkeypatch):
    # Sahne modunda renk/temp gelmez; r=g=b=0 (yalniz beyaz kanal) renk degil.
    s, _ = _kur2(monkeypatch, pilot={"state": True, "sceneId": 4,
                                     "dimming": 60})
    assert s.durum()["renk"] is None and s.durum()["renk_sicakligi"] is None
    s, _ = _kur2(monkeypatch, pilot={"state": True, "r": 0, "g": 0, "b": 0,
                                     "w": 200, "temp": "x", "dimming": 60})
    assert s.durum() == {"acik": True, "parlaklik": 60, "renk": None,
                         "renk_sicakligi": None}


def test_parlaklik_kis_ve_yukselt(monkeypatch):
    s, gidenler = _kur2(monkeypatch, pilot={"state": True, "dimming": 80})
    s.parlaklik_kis()
    s.parlaklik_yukselt()
    assert _ayarlar(gidenler) == [{"state": True, "dimming": 60},
                                  {"state": True, "dimming": 100}]


def test_parlaklik_kis_tabanda_durur(monkeypatch):
    s, gidenler = _kur2(monkeypatch, pilot={"state": True, "dimming": 15})
    s.parlaklik_kis()
    assert _ayarlar(gidenler) == [{"state": True, "dimming": 10}]
    s, gidenler = _kur2(monkeypatch, pilot={"state": True, "dimming": 10})
    s.parlaklik_kis()
    assert _ayarlar(gidenler) == []


def test_kisma_kapali_ampulu_acmaz_yukseltme_yalniz_acar(monkeypatch):
    # "ışıkları kıs" kapali lambalari yakmamali; "ışıkları biraz aç" ise
    # kapali lambayi (adim atmadan, son parlakliginda) acar.
    s, gidenler = _kur2(monkeypatch, pilot={"state": False, "dimming": 80})
    s.parlaklik_kis()
    assert [g["method"] for g in gidenler] == ["getPilot"]
    s.parlaklik_yukselt()
    assert gidenler[-1] == {"method": "setState", "params": {"state": True}}
    assert _ayarlar(gidenler) == []


def test_ayar_reddedilince_ipucu_verir(monkeypatch):
    # Yeni WiZ yazilimi imzasiz setPilot'u -32602 ile reddediyor (pywizlight
    # README): kullanici "neden" sorusunun cevabini hatada gorsun.
    s = wiz.WizSurucu(CIHAZ, {})

    def reddet(mesaj):
        if mesaj["method"] == "setPilot":
            wiz._yanit_kontrol({"error": {"code": -32602,
                                          "message": "Invalid params"}})
        return {"result": {}}

    monkeypatch.setattr(s, "_gonder", reddet)
    with pytest.raises(RuntimeError) as bilgi:
        s.parlaklik(50)
    assert "Invalid params" in str(bilgi.value)
    assert "imzali" in str(bilgi.value)


def test_eylem_listesi_ve_panel_araliklari():
    from ev import panel_bilgi, surucu
    s = wiz.WizSurucu(CIHAZ, {})
    eylemler = surucu.eylem_listesi(s)
    assert {e["ad"]: e["deger"] for e in eylemler} == {
        "ac": False, "durum": False, "kapat": False, "parlaklik": True,
        "parlaklik_kis": False, "parlaklik_yukselt": False, "renk": True,
        "renk_sicakligi": True}
    assert all(e["not"] for e in eylemler if e["ad"].startswith(
        ("renk", "parlaklik")))             # LLM ne yaptigini okuyabilsin
    bilgi = panel_bilgi.eylem_bilgisi(s, eylemler)
    assert bilgi["parlaklik"]["en_az"] == 10
    assert (bilgi["renk_sicakligi"]["en_az"],
            bilgi["renk_sicakligi"]["en_cok"]) == (2200, 6500)
    assert bilgi["renk"]["tip"] == "renk"
