"""Muzik modunun hizli lamba gondericileri. Hicbir test evdeki bir cihaza
ya da gercek kayda/gizli dosyaya dokunmaz: soketler sahte (muzik_sahte.py),
tek gercek soket testi yalniz 127.0.0.1 uzerinde."""
import http.client
import json
import socket
import threading

import pytest

from ev import kayit, muzik_lamba
from ev.muzik_lamba import HueMuzikLamba, WizMuzikLamba, YeelightMuzikLamba
from ev.suruculer import hue
from ev.tests.muzik_sahte import (ANAHTAR, KOPRU, SahteKopru, SahteWiz,
                                  SahteYeelight)


@pytest.fixture(autouse=True)
def yalniz_bu_makine(monkeypatch):
    """127.0.0.1 disina cikan her soket cagrisi testi dusurur."""
    def yalniz_yerel(asil):
        def sarili(self, adres, *a, **k):
            hedef = adres[0] if isinstance(adres, tuple) else adres
            assert hedef == "127.0.0.1", "test aga cikmaya calisti: %r" % (
                adres,)
            return asil(self, adres, *a, **k)
        return sarili

    monkeypatch.setattr(socket.socket, "connect",
                        yalniz_yerel(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "sendto", lambda self, veri, adres:
                        pytest.fail("test UDP gondermeye calisti: %r"
                                    % (adres,)))
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k:
                        pytest.fail("test baglanti acmaya calisti: %r" % (a,)))
    monkeypatch.setattr(kayit, "yukle", lambda *a, **k: pytest.fail(
        "test gercek kaydi / gizli dosyayi okumaya calisti"))


def _uyumaz(sure):
    pass


class Saat:
    def __init__(self):
        self.an = 1000.0

    def __call__(self):
        return self.an


# =============================== WiZ =========================================

def _wiz(ampul):
    return WizMuzikLamba("tv_sol", "192.0.2.10", soket_kur=lambda: ampul)


def test_wiz_goruntu_ham_durumu_saklar():
    ampul = SahteWiz()
    goruntu = _wiz(ampul).goruntu_al()
    assert goruntu["acik"] is True and goruntu["parlaklik"] == 70
    assert goruntu["ham"] == {"state": True, "sceneId": 0, "r": 255, "g": 100,
                              "b": 0, "c": 0, "w": 0, "dimming": 70}
    json.dumps(goruntu)  # diske yazilabilir
    assert ampul.gonderilen[0] == ({"method": "getPilot", "params": {}},
                                   ("192.0.2.10", 38899))


def test_wiz_baslat_gorunur_degisiklik_yapmadan_setpilotu_sinar():
    ampul = SahteWiz()
    lamba = _wiz(ampul)
    lamba.goruntu_al()
    onceki = dict(ampul.durum)
    lamba.baslat()
    assert ampul.komutlar("setPilot") == [{"state": True, "dimming": 70}]
    assert ampul.durum == onceki


def test_wiz_imzali_istek_isteyen_ampul_baslatta_reddedilir():
    ampul = SahteWiz(setpilot_hatasi={"code": -32602,
                                      "message": "Invalid params"})
    lamba = _wiz(ampul)
    lamba.goruntu_al()
    with pytest.raises(RuntimeError) as hata:
        lamba.baslat()
    assert "-32602" in str(hata.value)


def test_wiz_gonder_tek_datagram_onay_beklemez():
    ampul = SahteWiz()
    lamba = _wiz(ampul)
    lamba.goruntu_al()
    lamba.baslat()
    once = len(ampul.gonderilen)
    ampul.kayip = True             # ampul hic yanit vermese de takilmaz
    lamba.gonder((0, 70, 255), 64, 120)
    lamba.gonder((255, 0, 170), 5, 120)
    yeni = [m for m, _ in ampul.gonderilen[once:]]
    assert yeni == [
        {"method": "setPilot", "params": {"state": True, "r": 0, "g": 70,
                                          "b": 255, "dimming": 64}},
        {"method": "setPilot", "params": {"state": True, "r": 255, "g": 0,
                                          "b": 170, "dimming": 10}}]  # taban 10
    assert ampul.zamanasimi == 0   # engellemeyen soket
    assert lamba.onaysiz == 2
    assert lamba.tani() == {}


def test_wiz_onaylar_bosaltilir_ve_yanitsizlik_sayilir():
    ampul = SahteWiz()
    lamba = _wiz(ampul)
    lamba.goruntu_al()
    for _ in range(5):
        lamba.gonder((1, 2, 3), 50, 100)
    assert lamba.onaysiz == 1      # her gonderimde onceki onay okundu
    assert len(ampul.kuyruk) == 1
    ampul.kayip = True
    for _ in range(12):
        lamba.gonder((1, 2, 3), 50, 100)
    assert lamba.tani() == {"onaysiz": 12}


def test_wiz_onayli_istek_yeniden_dener_ve_gec_onaylari_atlar():
    ampul = SahteWiz()
    lamba = _wiz(ampul)
    lamba.gonder((9, 9, 9), 40, 100)       # onayi kuyrukta bekliyor
    ampul.sagir = 1                        # ilk getPilot kaybolur
    goruntu = lamba.goruntu_al()
    assert goruntu["ham"]["r"] == 9        # setPilot onayi durum sanilmadi
    assert len(ampul.komutlar("getPilot")) == 2


def test_wiz_ulasilamayan_ampul_oserror():
    ampul = SahteWiz()
    ampul.kayip = True
    with pytest.raises(OSError):
        _wiz(ampul).goruntu_al()
    assert len(ampul.komutlar("getPilot")) == muzik_lamba.WIZ_DENEME


@pytest.mark.parametrize("durum,beklenen", [
    ({"state": True, "sceneId": 0, "r": 255, "g": 100, "b": 0, "c": 0,
      "w": 30, "dimming": 70},
     {"state": True, "r": 255, "g": 100, "b": 0, "c": 0, "w": 30,
      "dimming": 70}),
    ({"state": True, "sceneId": 0, "temp": 2700, "dimming": 45},
     {"state": True, "temp": 2700, "dimming": 45}),
    ({"state": True, "sceneId": 4, "speed": 120, "dimming": 100},
     {"state": True, "sceneId": 4, "speed": 120, "dimming": 100}),
    ({"state": True, "sceneId": 11, "dimming": 80},
     {"state": True, "sceneId": 11, "dimming": 80}),
])
def test_wiz_geri_yukleme_her_isik_kipinde(durum, beklenen):
    ampul = SahteWiz(durum)
    lamba = _wiz(ampul)
    goruntu = lamba.goruntu_al()
    lamba.baslat()
    lamba.gonder((0, 229, 255), 90, 120)
    assert ampul.durum != durum
    lamba.geri_yukle(goruntu)
    assert ampul.komutlar("setPilot")[-1] == beklenen
    assert {k: ampul.durum.get(k) for k in durum} == durum
    lamba.kapat()
    assert ampul.kapali


def test_wiz_kapali_baslayan_lamba_eski_rengiyle_kapanir():
    durum = {"state": False, "sceneId": 0, "temp": 3000, "dimming": 60}
    ampul = SahteWiz(durum)
    lamba = _wiz(ampul)
    goruntu = lamba.goruntu_al()
    assert goruntu["acik"] is False
    lamba.baslat()
    assert ampul.komutlar("setPilot") == []      # kapali lambada sinama yok
    lamba.gonder((255, 0, 170), 50, 100)         # sahibi "kapalilar da" dedi
    lamba.geri_yukle(goruntu)
    assert ampul.durum["state"] is False
    assert ampul.durum["temp"] == 3000 and ampul.durum["dimming"] == 60
    assert ampul.komutlar("setState") == [{"state": False}]


def test_wiz_geri_yukleme_yeni_nesnede_de_calisir_ve_kayipta_hata_verir():
    """Cokme sonrasi: goruntu diskten gelir, lamba nesnesi yenidir."""
    ampul = SahteWiz({"state": True, "sceneId": 0, "r": 1, "g": 2, "b": 3,
                      "c": 0, "w": 0, "dimming": 20})
    goruntu = json.loads(json.dumps(_wiz(ampul).goruntu_al()))
    ampul.durum.update(r=255, g=0, b=170, dimming=90)
    _wiz(ampul).geri_yukle(goruntu)
    assert (ampul.durum["r"], ampul.durum["dimming"]) == (1, 20)
    ampul.kayip = True
    with pytest.raises(OSError):
        _wiz(ampul).geri_yukle(goruntu)


# ============================= Yeelight ======================================

def _yee(ampul, **ek):
    ek.setdefault("uyku", _uyumaz)
    return YeelightMuzikLamba(
        "ayna", "192.0.2.20", baglanti_kur=ampul.baglanti_kur,
        dinleyici_kur=ampul.dinleyici_kur, yerel_adres=ampul.yerel_adres,
        **ek)


def test_yeelight_goruntu():
    ampul = SahteYeelight()
    goruntu = _yee(ampul).goruntu_al()
    assert goruntu["acik"] is True and goruntu["parlaklik"] == 80
    assert goruntu["ham"]["color_mode"] == "2" and goruntu["ham"]["ct"] == "3200"
    json.dumps(goruntu)
    assert ampul.kontrol_komutlari == [("get_prop", [
        "power", "bright", "color_mode", "ct", "rgb", "hue", "sat"])]


def test_yeelight_muzik_modu_kurulur_ve_hizlanir():
    ampul = SahteYeelight()
    lamba = _yee(ampul)
    assert lamba.aralik_sn == 1.5                 # kurulana kadar kota hizi
    lamba.goruntu_al()
    lamba.baslat()
    assert ampul.muzik_istegi == [1, "127.0.0.9", 54321]
    assert ampul.dinleyici_ip == "127.0.0.9"
    assert ampul.dinleyici_kapali                 # dinleme soketi birakildi
    assert lamba.mod == "muzik" and lamba.aralik_sn == 0.25
    assert lamba.tani() == {"mod": "muzik"}
    assert ampul.kontrol_baglantilari == 1        # tek kontrol baglantisi


def test_yeelight_muzik_modunda_tek_komut_ve_kota_harcanmaz():
    ampul = SahteYeelight()
    lamba = _yee(ampul)
    lamba.goruntu_al()
    lamba.baslat()
    kontrol_once = len(ampul.kontrol_komutlari)
    for i in range(300):                          # kotanin cok ustu
        lamba.gonder((0, 70, 255), 64, 120)
    assert len(ampul.kontrol_komutlari) == kontrol_once
    assert len(ampul.muzik_komutlari) == 300
    assert ampul.muzik_komutlari[0] == ("start_cf", [1, 1, "120,1,18175,64"])
    assert ampul.durum["rgb"] == "18175" and ampul.durum["bright"] == "64"


def test_yeelight_gecis_ve_parlaklik_sinirlari():
    ampul = SahteYeelight()
    lamba = _yee(ampul)
    lamba.goruntu_al()
    lamba.baslat()
    lamba.gonder((255, 255, 255), 0, 10)
    assert ampul.muzik_komutlari[-1] == ("start_cf",
                                         [1, 1, "50,1,16777215,1"])
    lamba.gonder((0, 0, 0), 500, 2000)
    assert ampul.muzik_komutlari[-1] == ("start_cf", [1, 1, "2000,1,1,100"])


def test_yeelight_ayri_komut_bicimi():
    ampul = SahteYeelight()
    lamba = _yee(ampul, bicim="ayri")
    assert lamba.aralik_sn == 3.0                 # kota: guncelleme = 2 komut
    lamba.goruntu_al()
    lamba.baslat()
    lamba.gonder((255, 120, 0), 55, 20)
    assert ampul.muzik_komutlari == [
        ("set_rgb", [16742400, "smooth", 30]),
        ("set_bright", [55, "smooth", 30])]


def test_yeelight_ampul_baglanmazsa_kota_moduna_duser():
    ampul = SahteYeelight(muzik_baglanir=False)
    lamba = _yee(ampul)
    lamba.goruntu_al()
    lamba.baslat()                                # hata firlatmaz
    assert lamba.mod == "kota" and lamba.aralik_sn == 1.5
    assert "timeout" in lamba.tani()["muzik_hatasi"].lower()
    assert ampul.dinleyici_kapali
    assert ampul.kontrol_komutlari[-1] == ("set_music", [0])
    lamba.gonder((0, 70, 255), 64, 120)
    assert ampul.kontrol_komutlari[-1] == ("start_cf",
                                           [1, 1, "120,1,18175,64"])
    assert ampul.muzik_komutlari == []


def test_yeelight_muzik_modu_istenmezse_denenmez():
    ampul = SahteYeelight()
    lamba = _yee(ampul, muzik_modu=False)
    lamba.goruntu_al()
    lamba.baslat()
    assert lamba.mod == "kota"
    assert all(m != "set_music" for m, _ in ampul.kontrol_komutlari)


def test_yeelight_kota_modunda_butce_asilmaz_ve_geri_yuklemeye_pay_kalir():
    ampul = SahteYeelight(muzik_baglanir=False)
    saat = Saat()
    lamba = _yee(ampul, saat=saat)
    goruntu = lamba.goruntu_al()
    lamba.baslat()
    for i in range(200):                          # 40 sn boyunca 5/sn dense de
        saat.an += 0.2
        lamba.gonder((0, 70, 255), 40 + i % 20, 120)
    assert len(ampul.kontrol_komutlari) <= muzik_lamba.YEELIGHT_KOTA_BUTCE
    lamba.geri_yukle(goruntu)                     # butce dolu olsa da gider
    assert len(ampul.kontrol_komutlari) < 60      # resmi sinir: 60/dk
    assert ampul.durum["ct"] == "3200" and ampul.durum["bright"] == "80"
    # bir dakika sonra butce yenilenir
    saat.an += 61.0
    once = len(ampul.kontrol_komutlari)
    lamba.gonder((1, 2, 3), 50, 100)
    assert len(ampul.kontrol_komutlari) == once + 1


def test_yeelight_kota_asildi_yanitinda_susar_bozulmaz():
    ampul = SahteYeelight(muzik_baglanir=False)
    saat = Saat()
    lamba = _yee(ampul, saat=saat)
    lamba.goruntu_al()
    lamba.baslat()
    ampul.komut_hatalari["start_cf"] = {"code": -1,
                                        "message": "client quota exceeded"}
    lamba.gonder((1, 2, 3), 50, 100)              # hata firlatmaz
    once = len(ampul.kontrol_komutlari)
    saat.an += 5.0
    lamba.gonder((1, 2, 3), 50, 100)              # susma suresinde: gitmez
    assert len(ampul.kontrol_komutlari) == once
    del ampul.komut_hatalari["start_cf"]
    saat.an += 6.0
    lamba.gonder((1, 2, 3), 50, 100)
    assert len(ampul.kontrol_komutlari) == once + 1


def test_yeelight_baska_ampul_hatasi_yukari_cikar():
    ampul = SahteYeelight(muzik_baglanir=False)
    lamba = _yee(ampul)
    lamba.goruntu_al()
    lamba.baslat()
    ampul.komut_hatalari["start_cf"] = {"code": -1,
                                        "message": "unsupported method"}
    with pytest.raises(RuntimeError):
        lamba.gonder((1, 2, 3), 50, 100)


def test_yeelight_muzik_baglantisi_koparsa_kota_modunda_surer():
    ampul = SahteYeelight()
    lamba = _yee(ampul)
    lamba.goruntu_al()
    lamba.baslat()
    ampul.muzik_hatasi = BrokenPipeError("koptu")
    lamba.gonder((1, 2, 3), 50, 100)              # hata firlatmaz
    assert lamba.mod == "kota" and lamba.aralik_sn == 1.5
    assert ampul.muzik_soketi_kapali
    lamba.gonder((0, 70, 255), 64, 120)
    assert ampul.kontrol_komutlari[-1][0] == "start_cf"


@pytest.mark.parametrize("durum,beklenen", [
    ({"power": "on", "bright": "80", "color_mode": "2", "ct": "3200",
      "rgb": "16711680", "hue": "0", "sat": "100"},
     ("set_scene", ["ct", 3200, 80])),
    ({"power": "on", "bright": "35", "color_mode": "1", "ct": "4000",
      "rgb": "65280", "hue": "120", "sat": "100"},
     ("set_scene", ["color", 65280, 35])),
    ({"power": "on", "bright": "100", "color_mode": "3", "ct": "4000",
      "rgb": "255", "hue": "300", "sat": "60"},
     ("set_scene", ["hsv", 300, 60, 100])),
])
def test_yeelight_geri_yukleme_muzik_baglantisindan_ve_dogrulanir(durum,
                                                                  beklenen):
    ampul = SahteYeelight(durum)
    lamba = _yee(ampul)
    goruntu = lamba.goruntu_al()
    lamba.baslat()
    lamba.gonder((0, 229, 255), 90, 120)
    kontrol_once = len(ampul.kontrol_komutlari)
    lamba.geri_yukle(goruntu)
    assert ampul.muzik_komutlari[-1] == beklenen  # kotasiz yoldan
    assert ampul.muzik_soketi_kapali              # sonra muzik modu kapandi
    # kontrol baglantisinda yalniz dogrulama okumasi
    assert [m for m, _ in ampul.kontrol_komutlari[kontrol_once:]] == [
        "get_prop"]
    for alan in ("power", "bright", "color_mode"):
        assert ampul.durum[alan] == durum[alan]
    lamba.kapat()
    assert ampul.kontrol_kapanan == 1


def test_yeelight_muzik_yolundan_geri_yukleme_tutmazsa_kontrolden_yollar():
    ampul = SahteYeelight()
    lamba = _yee(ampul)
    goruntu = lamba.goruntu_al()
    lamba.baslat()
    lamba.gonder((0, 229, 255), 90, 120)
    ampul.yutulan_muzik = True                    # ampul son komutu islemedi
    lamba.geri_yukle(goruntu)
    assert ampul.kontrol_komutlari[-1] == ("set_scene", ["ct", 3200, 80])
    assert ampul.durum["color_mode"] == "2" and ampul.durum["bright"] == "80"


def test_yeelight_kapali_baslayan_lamba_acilir_ve_eski_rengiyle_kapanir():
    durum = {"power": "off", "bright": "40", "color_mode": "1", "ct": "4000",
             "rgb": "255", "hue": "240", "sat": "100"}
    ampul = SahteYeelight(durum)
    lamba = _yee(ampul)
    goruntu = lamba.goruntu_al()
    assert goruntu["acik"] is False
    lamba.baslat()
    assert ampul.kontrol_komutlari[1] == ("set_power", ["on", "smooth", 300])
    lamba.gonder((255, 0, 170), 60, 120)
    lamba.geri_yukle(goruntu)
    assert ampul.durum["power"] == "off"
    assert ampul.durum["rgb"] == "255" and ampul.durum["bright"] == "40"


def test_yeelight_cokme_sonrasi_yeni_nesne_kontrolden_geri_yukler():
    ampul = SahteYeelight()
    goruntu = json.loads(json.dumps(_yee(ampul).goruntu_al()))
    ampul.durum.update(color_mode="1", rgb="18175", bright="90")
    yeni = _yee(ampul)
    yeni.geri_yukle(goruntu)
    assert ampul.kontrol_komutlari[-1] == ("set_scene", ["ct", 3200, 80])
    assert ampul.muzik_komutlari == []


def test_yeelight_kontrol_baglantisi_koparsa_bir_kez_yeniden_kurar():
    ampul = SahteYeelight()
    lamba = _yee(ampul)
    lamba.goruntu_al()
    ampul.kontrol_hatalari = [OSError("baglanti kapandi")]
    assert lamba.goruntu_al()["parlaklik"] == 80
    assert ampul.kontrol_baglantilari == 2
    ampul.kontrol_hatalari = [OSError("yok"), OSError("yok")]
    with pytest.raises(OSError):
        lamba.goruntu_al()


def test_yeelight_gercek_soketle_muzik_baglantisi_yalniz_bu_makinede():
    """Dinleme soketi, ampulun baglanmasi ve satir bicimi gercek TCP ile
    (127.0.0.1): "ampul" set_music istegini alinca bize baglanir."""
    ampul = SahteYeelight()
    alinan = []
    hazir = threading.Event()

    class Kontrol:
        def istek(self, metot, params):
            if metot == "set_music" and params[0] == 1:
                def baglan():
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(3.0)
                    s.connect((params[1], params[2]))
                    dosya = s.makefile("rb")
                    for _ in range(2):
                        alinan.append(json.loads(dosya.readline()))
                    hazir.set()
                    s.close()
                threading.Thread(target=baglan, daemon=True).start()
                return {"result": ["ok"]}
            return ampul.baglanti_kur("x").istek(metot, params)

        def kapat(self):
            pass

    lamba = YeelightMuzikLamba("ayna", "192.0.2.20",
                               baglanti_kur=lambda adres: Kontrol(),
                               yerel_adres=lambda hedef: "127.0.0.1",
                               uyku=_uyumaz)
    lamba.goruntu_al()
    lamba.baslat()
    assert lamba.mod == "muzik", lamba.muzik_hatasi
    lamba.gonder((0, 70, 255), 64, 120)
    lamba.gonder((255, 0, 170), 70, 120)
    assert hazir.wait(3.0)
    assert [m["method"] for m in alinan] == ["start_cf", "start_cf"]
    assert alinan[0]["params"] == [1, 1, "120,1,18175,64"]
    assert alinan[0]["id"] != alinan[1]["id"]
    lamba.kapat()


# ================================ Hue ========================================

def _hue(kopru, **ek):
    ek.setdefault("uyku", _uyumaz)
    ek.setdefault("kopru_kimligi", KOPRU)
    return HueMuzikLamba("hue_iris", "192.0.2.30", ANAHTAR, "abc",
                         baglanti_kur=kopru.baglanti_kur, **ek)


def test_hue_goruntu_ve_anahtar_yalniz_dogrulamadan_sonra():
    kopru = SahteKopru()
    goruntu = _hue(kopru).goruntu_al()
    assert kopru.olaylar == ["connect", "request"]
    assert kopru.istekler == [("GET", "/clip/v2/resource/light/abc", None)]
    assert kopru.basliklar[0]["hue-application-key"] == ANAHTAR
    assert kopru.baglam.verify_mode.name == "CERT_REQUIRED"
    assert goruntu["acik"] is True and goruntu["parlaklik"] == 56
    assert goruntu["ham"] == {"on": True, "brightness": 55.5,
                              "xy": {"x": 0.4, "y": 0.35}}
    assert ANAHTAR not in json.dumps(goruntu)


def test_hue_yanlis_kopruye_anahtar_gonderilmez():
    kopru = SahteKopru(ortak_ad="001788fffe999999")
    lamba = _hue(kopru)
    with pytest.raises(hue.HueSertifikaHatasi):
        lamba.goruntu_al()
    assert kopru.olaylar == ["connect"]           # istek HIC yazilmadi
    assert kopru.kapanan == 1


def test_hue_gecersiz_anahtarla_kurulmaz():
    for anahtar in (None, "", "iki kelime", "türkçe"):
        with pytest.raises(ValueError) as hata:
            HueMuzikLamba("x", "192.0.2.30", anahtar, "abc")
        assert "türkçe" not in str(hata.value)


def test_hue_gonder_tek_istek_acik_baglantida_ve_isigi_acmaz():
    kopru = SahteKopru()
    lamba = _hue(kopru)
    lamba.goruntu_al()
    lamba.baslat()
    lamba.gonder((0, 70, 255), 64, 120)
    lamba.gonder((255, 0, 170), 70, 600)
    assert kopru.baglanti_sayisi == 1             # el sikisma bir kez
    yontem, yol, govde = kopru.istekler[1]
    assert (yontem, yol) == ("PUT", "/clip/v2/resource/light/abc")
    assert set(govde) == {"dimming", "color", "dynamics"}   # "on" yok
    assert govde["dimming"] == {"brightness": 64}
    assert govde["dynamics"] == {"duration": 120}
    x, y = hue.rgb_xy(0, 70, 255, ((0.6915, 0.3083), (0.17, 0.7),
                                   (0.1532, 0.0475)))
    assert govde["color"] == {"xy": {"x": x, "y": y}}
    assert kopru.istekler[2][2]["dynamics"] == {"duration": 600}


def test_hue_kapali_baslayan_lamba_yalniz_ilk_komutta_acilir():
    kopru = SahteKopru()
    kopru.kaynak["on"] = {"on": False}
    lamba = _hue(kopru)
    assert lamba.goruntu_al()["acik"] is False
    lamba.baslat()
    lamba.gonder((0, 70, 255), 64, 120)
    lamba.gonder((0, 70, 255), 66, 120)
    assert kopru.istekler[1][2]["on"] == {"on": True}
    assert "on" not in kopru.istekler[2][2]


def test_hue_kopru_mesgulse_bir_saniye_susar():
    kopru = SahteKopru()
    saat = Saat()
    lamba = _hue(kopru, saat=saat)
    lamba.goruntu_al()
    kopru.zorla = [429]
    lamba.gonder((1, 2, 3), 50, 100)              # hata firlatmaz
    once = len(kopru.istekler)
    saat.an += 0.5
    lamba.gonder((1, 2, 3), 50, 100)              # susuyor
    assert len(kopru.istekler) == once
    saat.an += 0.6
    lamba.gonder((1, 2, 3), 50, 100)
    assert len(kopru.istekler) == once + 1
    assert lamba.tani() == {"mesgul": 1}


def test_hue_yetki_hatasi_yukari_cikar_ve_anahtar_metinde_yok():
    kopru = SahteKopru()
    lamba = _hue(kopru)
    lamba.goruntu_al()
    kopru.zorla = [403]
    with pytest.raises(hue.HueYetkiHatasi) as hata:
        lamba.gonder((1, 2, 3), 50, 100)
    assert ANAHTAR not in str(hata.value)


def test_hue_kopan_baglanti_bir_kez_yeniden_kurulur():
    kopru = SahteKopru()
    lamba = _hue(kopru)
    lamba.goruntu_al()
    kopru.istek_hatalari = [http.client.RemoteDisconnected("kapandi")]
    lamba.gonder((1, 2, 3), 50, 100)
    assert kopru.baglanti_sayisi == 2
    assert kopru.olaylar.count("connect") == 2    # sertifika yine denetlendi
    kopru.istek_hatalari = [OSError("yok"), OSError("yok")]
    with pytest.raises(OSError):
        lamba.gonder((1, 2, 3), 50, 100)


def test_hue_geri_yukleme_renk():
    kopru = SahteKopru()
    lamba = _hue(kopru)
    goruntu = lamba.goruntu_al()
    lamba.gonder((0, 70, 255), 90, 120)
    assert kopru.kaynak["dimming"] == {"brightness": 90}
    lamba.geri_yukle(goruntu)
    assert kopru.istekler[-1][2] == {
        "on": {"on": True}, "dimming": {"brightness": 55.5},
        "color": {"xy": {"x": 0.4, "y": 0.35}},
        "dynamics": {"duration": 400}}
    assert kopru.kaynak["color"]["xy"] == {"x": 0.4, "y": 0.35}
    lamba.kapat()
    assert kopru.kapanan == 1


def test_hue_geri_yukleme_beyaz_ton_ve_efekt():
    kopru = SahteKopru()
    kopru.kaynak["color_temperature"] = {"mirek": 366, "mirek_valid": True}
    kopru.kaynak["effects"] = {"status": "candle"}
    lamba = _hue(kopru)
    goruntu = lamba.goruntu_al()
    assert goruntu["ham"] == {"on": True, "brightness": 55.5, "mirek": 366,
                              "efekt": "candle"}
    lamba.gonder((0, 70, 255), 90, 120)
    assert kopru.kaynak["effects"] == {"status": "no_effect"}
    lamba.geri_yukle(goruntu)
    assert kopru.kaynak["color_temperature"] == {"mirek": 366,
                                                 "mirek_valid": True}
    assert kopru.kaynak["effects"] == {"status": "candle"}


def test_hue_kapali_baslayan_once_renk_sonra_kapat():
    kopru = SahteKopru()
    kopru.kaynak["on"] = {"on": False}
    lamba = _hue(kopru)
    goruntu = lamba.goruntu_al()
    lamba.gonder((0, 70, 255), 90, 120)
    lamba.geri_yukle(goruntu)
    assert "on" not in kopru.istekler[-2][2]
    assert kopru.istekler[-2][2]["color"] == {"xy": {"x": 0.4, "y": 0.35}}
    assert kopru.istekler[-1][2] == {"on": {"on": False}}
    assert kopru.kaynak["on"] == {"on": False}


def test_hue_geri_yukleme_mesgulde_yeniden_dener_hatada_firlatir():
    kopru = SahteKopru()
    lamba = _hue(kopru)
    goruntu = lamba.goruntu_al()
    kopru.zorla = [429, 503]
    lamba.geri_yukle(goruntu)                     # ucuncu denemede gecer
    assert kopru.kaynak["dimming"] == {"brightness": 55.5}
    kopru.zorla = [500]
    with pytest.raises(hue.HueHatasi):
        lamba.geri_yukle(goruntu)


def test_hue_oda_grubu_saniyede_bir():
    lamba = HueMuzikLamba("oda", "192.0.2.30", ANAHTAR, "g1",
                          tur="grouped_light")
    assert lamba.aralik_sn == 1.0
    with pytest.raises(ValueError):
        HueMuzikLamba("oda", "192.0.2.30", ANAHTAR, "g1", tur="scene")


def test_hue_dogrulama_kapatilirsa_baglam_dogrulamasiz():
    kopru = SahteKopru(ortak_ad="baska")
    lamba = _hue(kopru, dogrula=False)
    lamba.goruntu_al()                            # kimlik de sorulmaz
    assert kopru.baglam.verify_mode.name == "CERT_NONE"


# ============================ kayittan kurulum ===============================

CIHAZLAR = {
    "tv": {"ad": "TV", "oda": "salon", "tur": "tv", "surucu": "webos",
           "adres": "192.0.2.1"},
    "tv_sol": {"ad": "Sol", "oda": "salon", "tur": "isik", "surucu": "wiz",
               "adres": "192.0.2.10"},
    "ayna": {"ad": "Ayna", "oda": "salon", "tur": "isik",
             "surucu": "yeelight", "adres": "192.0.2.20"},
    "hue_iris": {"ad": "Iris", "oda": "salon", "tur": "isik", "surucu": "hue",
                 "adres": "192.0.2.30", "hue_id": "abc",
                 "kopru_kimligi": KOPRU},
    "priz": {"ad": "Priz", "oda": "salon", "tur": "isik",
             "surucu": "smartthings"},
    "koridor": {"ad": "Koridor", "oda": "koridor", "tur": "isik",
                "surucu": "wiz", "adres": "192.0.2.11", "muzik": False},
}


def test_lambalar_kayit_sirasiyla_ve_aga_cikmadan_kurulur():
    atlanan = {}
    lambalar = muzik_lamba.lambalari_kur(CIHAZLAR, {"hue_anahtar": ANAHTAR},
                                         ortam={}, atlananlar=atlanan)
    assert [(l.kimlik, l.aile) for l in lambalar] == [
        ("tv_sol", "wiz"), ("ayna", "yeelight"), ("hue_iris", "hue")]
    assert [l.aralik_sn for l in lambalar] == [0.2, 1.5, 0.34]
    assert set(atlanan) == {"priz", "koridor"}
    assert "muzik: false" in atlanan["koridor"]
    for lamba in lambalar:                        # arayuz tam
        for ad in ("kimlik", "aile", "aralik_sn", "gecikme_sn", "goruntu_al",
                   "baslat", "gonder", "geri_yukle", "kapat", "tani"):
            assert hasattr(lamba, ad), (lamba.kimlik, ad)


def test_hue_anahtari_yoksa_yalniz_o_lamba_atlanir_ve_sir_sizmaz():
    atlanan = {}
    lambalar = muzik_lamba.lambalari_kur(
        CIHAZLAR, {"hue_anahtar": "bozuk anahtar GIZLI"}, ortam={},
        atlananlar=atlanan)
    assert [l.kimlik for l in lambalar] == ["tv_sol", "ayna"]
    assert "GIZLI" not in atlanan["hue_iris"]
    assert [l.kimlik for l in muzik_lamba.lambalari_kur(CIHAZLAR, None,
                                                        ortam={})] == [
        "tv_sol", "ayna"]


def test_ortamla_tek_lamba_secilir_ve_yeelight_ayarlanir():
    lambalar = muzik_lamba.lambalari_kur(
        CIHAZLAR, {"hue_anahtar": ANAHTAR},
        ortam={"MUZIK_LAMBALAR": " ayna ", "MUZIK_YEELIGHT_KOMUT": "ayri",
               "MUZIK_YEELIGHT_MUZIK": "0"})
    assert [l.kimlik for l in lambalar] == ["ayna"]
    assert lambalar[0].aralik_sn == 3.0


def test_varsayilan_kayit_calisma_aninda_kayit_modulunden_okunur(monkeypatch):
    cagri = []

    def yukle():
        cagri.append(1)
        return CIHAZLAR, {"hue_anahtar": ANAHTAR}

    monkeypatch.setattr(kayit, "yukle", yukle)
    assert len(muzik_lamba.lambalari_kur(ortam={})) == 3
    assert cagri == [1]


def test_modul_gizli_dosyayi_kendisi_acmaz():
    kaynak = open(muzik_lamba.__file__, encoding="utf-8").read()
    assert "gizli.json" not in kaynak.replace("ev/kayit.py", "")
    assert "open(" not in kaynak
