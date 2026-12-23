import pytest

from ev import isik
from ev.suruculer import yeelight

CIHAZ = {"ad": "Gece lambası", "oda": "yatak", "tur": "isik",
         "surucu": "yeelight", "adres": "192.0.2.2", "takma_adlar": []}


def _kur(monkeypatch, yanit=None):
    s = yeelight.YeelightSurucu(CIHAZ, {})
    gidenler = []

    def sahte_gonder(metot, params):
        gidenler.append((metot, params))
        return yanit if yanit is not None else {"id": 1, "result": ["ok"]}

    monkeypatch.setattr(s, "_gonder", sahte_gonder)
    return s, gidenler


def test_ac(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.ac()
    assert gidenler == [("set_power", ["on", "smooth", 300])]


def test_kapat(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.kapat()
    assert gidenler == [("set_power", ["off", "smooth", 300])]


def test_parlaklik_sinirlanir(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.parlaklik(0)
    s.parlaklik(500)
    s.parlaklik("40")
    assert [g for g in gidenler if g[0] == "set_bright"] == [
        ("set_bright", [1, "smooth", 300]),
        ("set_bright", [100, "smooth", 300]),
        ("set_bright", [40, "smooth", 300])]


def test_parlaklik_once_acar(monkeypatch):
    # Yeelight set_bright'i yalniz acikken kabul eder (resmi belge): kapali
    # ampulde "yüzde 30 yap" hicbir sey yapmiyordu.
    s, gidenler = _kur(monkeypatch)
    s.parlaklik(30)
    assert gidenler == [("set_power", ["on", "smooth", 300]),
                        ("set_bright", [30, "smooth", 300])]


def test_durum(monkeypatch):
    # Iki degerli (eski/kisa) yanit da kabul: yeni alanlar None olur.
    s, gidenler = _kur(monkeypatch, yanit={"id": 1, "result": ["on", "80"]})
    assert s.durum() == {"acik": True, "parlaklik": 80,
                         "renk": None, "renk_sicakligi": None}
    assert gidenler == [("get_prop", ["power", "bright", "color_mode", "ct",
                                      "rgb", "hue", "sat"])]


def test_yanit_kontrol_cihaz_hatasi_firlatir():
    yanit = {"id": 1, "error": {"code": -1, "message": "client quota exceeded"}}
    with pytest.raises(RuntimeError) as bilgi:
        yeelight._yanit_kontrol(yanit)
    assert "client quota exceeded" in str(bilgi.value)


def test_yanit_kontrol_normal_yanit_gecer():
    yanit = {"id": 1, "result": ["on", "80"]}
    assert yeelight._yanit_kontrol(yanit) is yanit


def test_saglik_hata_yukari(monkeypatch):
    s = yeelight.YeelightSurucu(CIHAZ, {})

    def patlat(metot, params):
        raise OSError("baglanti reddedildi")

    monkeypatch.setattr(s, "_gonder", patlat)
    with pytest.raises(OSError):
        s.saglik()


# --- renk, renk sicakligi, parlaklik adimi ---

def _kur2(monkeypatch, ozellikler=None, hatalar=None):
    """Sahte ampul: get_prop'a `ozellikler`, digerlerine "ok" doner;
    `hatalar` = {metot: cihazin "error" nesnesi}."""
    s = yeelight.YeelightSurucu(CIHAZ, {})
    gidenler = []

    def sahte_gonder(metot, params):
        gidenler.append((metot, params))
        if metot in (hatalar or {}):
            return yeelight._yanit_kontrol({"id": 1,
                                            "error": hatalar[metot]})
        if metot == "get_prop":
            return {"id": 1, "result": ozellikler or ["on", "80"]}
        return {"id": 1, "result": ["ok"]}

    monkeypatch.setattr(s, "_gonder", sahte_gonder)
    return s, gidenler


def test_renk_hex_tek_tam_sayi_olur_ve_once_acar(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    s.renk("#ff8800")
    assert gidenler == [("set_power", ["on", "smooth", 300]),
                        ("set_rgb", [0xFF8800, "smooth", 300])]
    assert 0xFF8800 == 255 * 65536 + 136 * 256 + 0   # belgedeki formul


def test_renk_yalniz_ton_tasir_ve_siyah_gitmez(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    s.renk("#000040")
    assert gidenler[-1] == ("set_rgb", [255, "smooth", 300])
    onceki = len(gidenler)
    for bozuk in ("#000000", "kirmizi", 16711680):
        with pytest.raises(ValueError):
            s.renk(bozuk)
    assert len(gidenler) == onceki              # ampul acilmadi bile


def test_renk_sicakligi_kelvin_sinirlanir(monkeypatch):
    s, gidenler = _kur2(monkeypatch)
    s.renk_sicakligi(1000)
    s.renk_sicakligi(9000)
    s.renk_sicakligi("2700")
    assert [g for g in gidenler if g[0] == "set_ct_abx"] == [
        ("set_ct_abx", [1700, "smooth", 300]),
        ("set_ct_abx", [6500, "smooth", 300]),
        ("set_ct_abx", [2700, "smooth", 300])]
    assert gidenler[0] == ("set_power", ["on", "smooth", 300])
    with pytest.raises(ValueError):
        s.renk_sicakligi("sicak")


def test_beyaz_ampulde_renk_acik_hata_verir(monkeypatch):
    s, gidenler = _kur2(monkeypatch, hatalar={
        "set_rgb": {"code": -1, "message": "unsupported method"}})
    with pytest.raises(isik.DesteklenmiyorHatasi) as bilgi:
        s.renk("#ff0000")
    assert "renk desteklemiyor" in str(bilgi.value)
    # Ogrenildi: ikinci istekte ampul bir daha acilmaz, komut hic gitmez.
    onceki = len(gidenler)
    with pytest.raises(isik.DesteklenmiyorHatasi):
        s.renk("#00ff00")
    assert len(gidenler) == onceki
    s.parlaklik(50)                              # baska eylemler etkilenmez
    assert gidenler[-1] == ("set_bright", [50, "smooth", 300])


def test_renk_sicakligi_desteklenmiyorsa_acik_hata(monkeypatch):
    s, _ = _kur2(monkeypatch, hatalar={
        "set_ct_abx": {"code": -1, "message": "method not supported"}})
    with pytest.raises(isik.DesteklenmiyorHatasi) as bilgi:
        s.renk_sicakligi(3000)
    assert "renk sicakligi desteklemiyor" in str(bilgi.value)


def test_baska_cihaz_hatasi_desteklenmiyor_sayilmaz(monkeypatch):
    s, gidenler = _kur2(monkeypatch, hatalar={
        "set_rgb": {"code": -1, "message": "client quota exceeded"}})
    with pytest.raises(RuntimeError) as bilgi:
        s.renk("#ff0000")
    assert not isinstance(bilgi.value, isik.DesteklenmiyorHatasi)
    with pytest.raises(RuntimeError):            # hatirlanmadi: yine dener
        s.renk("#ff0000")
    assert [g[0] for g in gidenler].count("set_rgb") == 2


@pytest.mark.parametrize("ozellikler,renk,sicaklik", [
    (["on", "40", "1", "4000", "16711680", "0", "100"], "#ff0000", None),
    (["on", "40", "1", "4000", "8388608", "", ""], "#ff0000", None),  # koyu
    (["on", "40", "2", "2700", "16711680", "0", "100"], None, 2700),
    (["on", "40", "3", "4000", "255", "240", "100"], "#0000ff", None),
    (["on", "40", "3", "4000", "255", "0", "0"], "#ffffff", None),
    (["on", "40", "", "", "", "", ""], None, None),       # tek renk ampul
    (["on", "40", "1", "4000", "0", "", ""], None, None),  # gecersiz rgb
    (["on", "40", "x", "y", "z", "t", "u"], None, None),
])
def test_durum_renk_modlari(monkeypatch, ozellikler, renk, sicaklik):
    s, _ = _kur2(monkeypatch, ozellikler=ozellikler)
    assert s.durum() == {"acik": True, "parlaklik": 40, "renk": renk,
                         "renk_sicakligi": sicaklik}


def test_renk_gidis_donus(monkeypatch):
    # hex -> set_rgb tam sayisi -> (ampul geri bildirir) -> ayni hex
    s, gidenler = _kur2(monkeypatch)
    for hex_renk in ("#ff8800", "#00ffcc", "#8000ff", "#ffffff"):
        s.renk(hex_renk)
        sayi = gidenler[-1][1][0]
        s2, _ = _kur2(monkeypatch, ozellikler=["on", "50", "1", "4000",
                                               str(sayi), "", ""])
        assert s2.durum()["renk"] == hex_renk


def test_parlaklik_kis_ve_yukselt(monkeypatch):
    s, gidenler = _kur2(monkeypatch, ozellikler=["on", "80"])
    s.parlaklik_kis()
    assert gidenler[0][0] == "get_prop"
    assert gidenler[-1] == ("set_bright", [60, "smooth", 300])
    s.parlaklik_yukselt()
    assert gidenler[-1] == ("set_bright", [100, "smooth", 300])


def test_parlaklik_kis_tabanda_durur(monkeypatch):
    s, gidenler = _kur2(monkeypatch, ozellikler=["on", "15"])
    s.parlaklik_kis()
    assert gidenler[-1] == ("set_bright", [1, "smooth", 300])
    s, gidenler = _kur2(monkeypatch, ozellikler=["on", "1"])
    s.parlaklik_kis()
    assert [g[0] for g in gidenler] == ["get_prop"]


def test_kisma_kapali_ampulu_acmaz_yukseltme_yalniz_acar(monkeypatch):
    s, gidenler = _kur2(monkeypatch, ozellikler=["off", "80"])
    s.parlaklik_kis()
    assert [g[0] for g in gidenler] == ["get_prop"]
    s.parlaklik_yukselt()
    assert gidenler[1:] == [("get_prop", yeelight.DURUM_OZELLIKLERI),
                            ("set_power", ["on", "smooth", 300])]


def test_eylem_listesi_ve_panel_araligi():
    from ev import panel_bilgi, surucu
    s = yeelight.YeelightSurucu(CIHAZ, {})
    eylemler = surucu.eylem_listesi(s)
    assert [e["ad"] for e in eylemler] == [
        "ac", "durum", "kapat", "parlaklik", "parlaklik_kis",
        "parlaklik_yukselt", "renk", "renk_sicakligi"]
    bilgi = panel_bilgi.eylem_bilgisi(s, eylemler)
    assert (bilgi["renk_sicakligi"]["en_az"],
            bilgi["renk_sicakligi"]["en_cok"]) == (1700, 6500)
    assert bilgi["parlaklik"]["en_az"] == 1


# --- tasima: sahte soket (gercek ag yok) ---

class SahteSoket:
    """Yazilan her komuta, `senaryo`daki siradaki satir grubunu dondurur."""

    def __init__(self, senaryo):
        self.senaryo = list(senaryo)
        self.yazilanlar, self.okunacak, self.kapandi = [], [], False

    def sendall(self, veri):
        import json
        assert veri.endswith(b"\r\n")
        komut = json.loads(veri.decode("utf-8"))
        self.yazilanlar.append(komut)
        for satir in self.senaryo.pop(0) if self.senaryo else []:
            if isinstance(satir, dict):
                satir = dict(satir)
                if satir.get("id") == "AYNI":
                    satir["id"] = komut["id"]
                satir = json.dumps(satir)
            self.okunacak.append(satir.encode("utf-8") + b"\r\n")

    def makefile(self, kip):
        soket = self

        class Dosya:
            def readline(self):
                return soket.okunacak.pop(0) if soket.okunacak else b""

            def close(self):
                pass

        return Dosya()

    def close(self):
        self.kapandi = True


@pytest.fixture()
def ag(monkeypatch):
    """socket.create_connection ve time.sleep'i sahteler -> kayit."""
    kayit = {"soketler": [], "beklemeler": [], "senaryolar": []}

    def baglan(adres, timeout=None):
        assert adres == ("192.0.2.2", 55443) and timeout == 3.0
        soket = SahteSoket(kayit["senaryolar"].pop(0))
        kayit["soketler"].append(soket)
        return soket

    monkeypatch.setattr(yeelight.socket, "create_connection", baglan)
    monkeypatch.setattr(yeelight.time, "sleep",
                        lambda sn: kayit["beklemeler"].append(sn))
    return kayit


TAMAM = {"id": "AYNI", "result": ["ok"]}
BILDIRIM = {"method": "props", "params": {"power": "on"}}


def test_tek_komut_baglanir_bekler_sorar_kapatir(ag):
    ag["senaryolar"].append([[TAMAM]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    s.ac()
    soket, = ag["soketler"]
    assert soket.yazilanlar == [{"id": 1, "method": "set_power",
                                 "params": ["on", "smooth", 300]}]
    assert ag["beklemeler"] == [yeelight.BAGLANTI_BEKLEME_SN]
    assert soket.kapandi


def test_parlaklik_iki_komutu_tek_baglantida_yollar(ag):
    # Ilk komutun yanitindan once/sonra "props" bildirimi gelir: atlanmali.
    ag["senaryolar"].append([[BILDIRIM, TAMAM], [BILDIRIM, TAMAM, BILDIRIM]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    s.parlaklik(30)
    soket, = ag["soketler"]                      # tek baglanti
    assert soket.yazilanlar == [
        {"id": 1, "method": "set_power", "params": ["on", "smooth", 300]},
        {"id": 2, "method": "set_bright", "params": [30, "smooth", 300]}]
    assert ag["beklemeler"] == [yeelight.BAGLANTI_BEKLEME_SN]  # bir kez
    assert soket.kapandi


def test_kis_durum_ve_ayari_tek_baglantida_yapar(ag):
    ag["senaryolar"].append([
        [{"id": "AYNI", "result": ["on", "80", "2", "4000", "0", "", ""]}],
        [TAMAM], [TAMAM]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    s.parlaklik_kis()
    soket, = ag["soketler"]
    assert [k["method"] for k in soket.yazilanlar] == [
        "get_prop", "set_power", "set_bright"]
    assert soket.yazilanlar[-1]["params"] == [60, "smooth", 300]
    assert [k["id"] for k in soket.yazilanlar] == [1, 2, 3]


def test_baska_idli_ve_bozuk_satirlar_atlanir(ag):
    ag["senaryolar"].append([[
        "bozuk json", {"id": 99, "result": ["eski"]},
        {"id": "AYNI", "result": ["off", "10"]}]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    assert s.durum()["acik"] is False


def test_idsiz_yanit_da_kabul_edilir(ag):
    ag["senaryolar"].append([[{"result": ["on", "55"]}]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    assert s.durum()["parlaklik"] == 55


def test_cihaz_hatasi_tasimadan_exception_olur_ve_soket_kapanir(ag):
    ag["senaryolar"].append([[TAMAM], [{"id": "AYNI", "error": {
        "code": -1, "message": "unsupported method"}}]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    with pytest.raises(isik.DesteklenmiyorHatasi):
        s.renk("#ff0000")
    assert ag["soketler"][0].kapandi


def test_yanitsiz_kapanan_baglanti_hata(ag):
    ag["senaryolar"].append([[]])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    with pytest.raises(OSError):
        s.durum()
    assert ag["soketler"][0].kapandi


def test_yalniz_bildirim_gelirse_sonsuza_beklemez(ag):
    ag["senaryolar"].append([[BILDIRIM] * 50])
    s = yeelight.YeelightSurucu(CIHAZ, {})
    with pytest.raises(OSError):
        s.durum()


def test_tek_baglanti_sonrasi_yeni_komut_yeni_baglanti_acar(ag):
    ag["senaryolar"] += [[[TAMAM], [TAMAM]], [[TAMAM]]]
    s = yeelight.YeelightSurucu(CIHAZ, {})
    s.parlaklik(30)
    s.kapat()
    assert len(ag["soketler"]) == 2
    assert all(soket.kapandi for soket in ag["soketler"])
