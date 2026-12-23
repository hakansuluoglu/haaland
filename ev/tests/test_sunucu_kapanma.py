"""POST /kapanma/<kimlik> + GET /durum'daki `kapanma` (ev/kapanma.py'nin
sunucu baglantisi). Erisim sondalari test_sunucu_erisim_yollar.py'de."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from ev import kapanma, saglik, sunucu
from ev.surucu import Surucu


class Klima(Surucu):
    """Gercek Surucu alt sinifi: eylem listesi gercek yoldan cikar."""

    def __init__(self, cihaz):
        super().__init__(cihaz, {})
        self.cagrilar = []
        self.acik = True

    def ac(self):
        self.cagrilar.append("ac")
        self.acik = True

    def kapat(self):
        self.cagrilar.append("kapat")
        self.acik = False

    def durum(self):
        return {"acik": self.acik}


class Sensor(Surucu):
    """`kapat` eylemi yok: zamanlayici kurulamaz."""

    def durum(self):
        return {"sicaklik": 21}


CIHAZLAR = {
    "klima": {"ad": "Klima", "oda": "salon", "tur": "klima",
              "surucu": "samsung_klima", "takma_adlar": []},
    "sensor": {"ad": "Sensör", "oda": "salon", "tur": "sensor",
               "surucu": "x", "takma_adlar": []},
}


class Saat:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def servis(monkeypatch):
    suruculer = {"klima": Klima(CIHAZLAR["klima"]),
                 "sensor": Sensor(CIHAZLAR["sensor"], {})}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, {}, takip)
    saat = Saat()
    monkeypatch.setattr(sunucu, "_KAPANMA", kapanma.Kapanma(saat=saat))
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], suruculer, saat
    s.shutdown()


def _istek(taban, yol, govde=None, tur="application/json"):
    veri = None
    if govde is not None:
        veri = govde if isinstance(govde, bytes) else json.dumps(govde).encode()
    istek = urllib.request.Request(taban + yol, data=veri,
                                   method="POST" if veri is not None
                                   or yol.startswith("/kapanma") else "GET")
    if veri is not None and tur:
        istek.add_header("Content-Type", tur)
    try:
        with urllib.request.urlopen(istek) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


def test_kurulur_ve_durumda_gorunur(servis):
    taban, _, _ = servis
    kod, yanit = _istek(taban, "/kapanma/klima", {"dakika": 30})
    assert (kod, yanit) == (200, {"tamam": True, "kapanma": {
        "sure_dk": 30, "kalan_sn": 1800}})
    kod, yanit = _istek(taban, "/durum/klima")
    assert kod == 200
    assert yanit["durum"] == {"acik": True, "kapanma": {"sure_dk": 30,
                                                        "kalan_sn": 1800}}


def test_kalan_sure_onbellekten_bagimsiz_akar(servis):
    taban, _, saat = servis
    _istek(taban, "/kapanma/klima", {"dakika": 60})
    _istek(taban, "/durum/klima")       # onbellege girer
    saat.t += 90
    _, yanit = _istek(taban, "/durum/klima")
    assert yanit["durum"]["kapanma"]["kalan_sn"] == 3600 - 90


def test_sifir_dakika_iptal_eder_ve_durumdan_duser(servis):
    taban, _, _ = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    _istek(taban, "/durum/klima")       # onbellege girer
    kod, yanit = _istek(taban, "/kapanma/klima", {"dakika": 0})
    assert (kod, yanit) == (200, {"tamam": True, "kapanma": None})
    _, yanit = _istek(taban, "/durum/klima")
    assert "kapanma" not in yanit["durum"]


def test_zamanlayici_yokken_durumda_alan_yok(servis):
    taban, _, _ = servis
    _, yanit = _istek(taban, "/durum/klima")
    assert yanit["durum"] == {"acik": True}


def test_yenisi_eskisini_degistirir(servis):
    taban, _, _ = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    _, yanit = _istek(taban, "/kapanma/klima", {"dakika": 120})
    assert yanit["kapanma"] == {"sure_dk": 120, "kalan_sn": 7200}


@pytest.mark.parametrize("govde", [
    {"dakika": -5}, {"dakika": 721}, {"dakika": 2.5}, {"dakika": "30"},
    {"dakika": True}, {"dakika": None}, {}, [30], "30"])
def test_gecersiz_sure_400_ve_kurulmaz(servis, govde):
    taban, suruculer, _ = servis
    kod, yanit = _istek(taban, "/kapanma/klima", govde)
    assert kod == 400 and "hata" in yanit
    assert sunucu._KAPANMA.kimlikler() == []
    assert suruculer["klima"].cagrilar == []


def test_bozuk_json_400_json_olmayan_415(servis):
    taban, _, _ = servis
    assert _istek(taban, "/kapanma/klima", b"{bozuk")[0] == 400
    assert _istek(taban, "/kapanma/klima", b"dakika=30",
                  tur="text/plain")[0] == 415
    assert sunucu._KAPANMA.kimlikler() == []


def test_bilinmeyen_cihaz_404(servis):
    taban, _, _ = servis
    kod, yanit = _istek(taban, "/kapanma/yok", {"dakika": 30})
    assert kod == 404
    assert _istek(taban, "/kapanma/klima/fazla", {"dakika": 30})[0] == 404
    assert _istek(taban, "/kapanma/", {"dakika": 30})[0] == 404


def test_kapat_eylemi_olmayan_cihazda_kurulmaz(servis):
    taban, _, _ = servis
    kod, yanit = _istek(taban, "/kapanma/sensor", {"dakika": 30})
    assert kod == 400
    assert "kapatılamaz" in yanit["hata"]
    assert sunucu._KAPANMA.kimlikler() == []


def test_evde_degilken_kurulmaz_ama_iptal_edilir(servis, monkeypatch):
    taban, _, _ = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    monkeypatch.setattr(sunucu, "_ulasilamayanlar", lambda k: list(k))
    kod, yanit = _istek(taban, "/kapanma/klima", {"dakika": 60})
    assert kod == 503 and yanit["hata"] == sunucu.EVDE_DEGIL
    assert sunucu._KAPANMA.ozet("klima")["sure_dk"] == 30
    kod, yanit = _istek(taban, "/kapanma/klima", {"dakika": 0})
    assert (kod, yanit) == (200, {"tamam": True, "kapanma": None})


def test_panelden_kapatinca_zamanlayici_silinir(servis):
    taban, suruculer, _ = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    kod, _ = _istek(taban, "/eylem/klima/kapat", b"")
    assert kod == 200
    assert sunucu._KAPANMA.kimlikler() == []


def test_baska_eylem_zamanlayiciya_dokunmaz(servis):
    taban, _, _ = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    _istek(taban, "/eylem/klima/ac", b"")
    assert sunucu._KAPANMA.kimlikler() == ["klima"]


def test_baska_yoldan_kapaninca_taze_okuma_siler(servis):
    taban, suruculer, saat = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    suruculer["klima"].acik = False     # kumandadan kapatildi
    sunucu._durum_unut(["klima"])
    _, yanit = _istek(taban, "/durum/klima")
    # kurulduktan hemen sonra: cihazin eski kalmis durumu sayilmaz
    assert yanit["durum"]["kapanma"]["sure_dk"] == 30
    saat.t += kapanma.GOZLEM_ESIGI_SN + 1
    sunucu._durum_unut(["klima"])
    _, yanit = _istek(taban, "/durum/klima")
    assert "kapanma" not in yanit["durum"]
    assert sunucu._KAPANMA.kimlikler() == []


def test_vakti_gelince_dongu_cihazi_kapatir(servis):
    """calistir()'in bagladigi islevler: kapat + durum_oku sunucunun kendi
    yollarindan gecer."""
    taban, suruculer, saat = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    saat.t += 30 * 60
    sunucu._KAPANMA.tik(sunucu._kapanma_kapat, sunucu._kapanma_durum)
    assert suruculer["klima"].cagrilar == ["kapat"]
    assert sunucu._KAPANMA.kimlikler() == []
    _, yanit = _istek(taban, "/durum/klima")
    assert yanit["durum"] == {"acik": False}


def test_kur_bellekte_temiz_baslar(servis):
    _istek(servis[0], "/kapanma/klima", {"dakika": 30})
    sunucu.kur(CIHAZLAR, {}, servis[1], {}, None)
    assert sunucu._KAPANMA.kimlikler() == []


def test_sesle_kapatinca_zamanlayici_silinir(servis):
    taban, suruculer, _ = servis
    _istek(taban, "/kapanma/klima", {"dakika": 30})
    assert sunucu._komut_calistir("klimayı kapat",
                                  sunucu._gorunum("yonetici")) is not None
    assert suruculer["klima"].cagrilar == ["kapat"]
    assert sunucu._KAPANMA.kimlikler() == []


def test_rutin_kapatinca_zamanlayici_silinir(servis):
    _, suruculer, _ = servis
    sunucu._KAPANMA.kur("klima", 30)
    r = {"eylemler": [{"cihaz": "klima", "eylem": "kapat"}]}
    sunucu._rutin_calistir("gece", r, sunucu._gorunum("yonetici"))
    assert suruculer["klima"].cagrilar == ["kapat"]
    assert sunucu._KAPANMA.kimlikler() == []


def test_rutinin_baska_adimi_zamanlayiciya_dokunmaz(servis):
    _, _, _ = servis
    sunucu._KAPANMA.kur("klima", 30)
    r = {"eylemler": [{"cihaz": "klima", "eylem": "ac"}]}
    sunucu._rutin_calistir("sabah", r, sunucu._gorunum("yonetici"))
    assert sunucu._KAPANMA.kimlikler() == ["klima"]


def test_onizlemede_ac_kapat_eylemi_olmayan_gercek_surucu_400():
    """Gercek Cast surucusu (soundbar): ac/kapat yok -> kurulmaz."""
    from ev import panel_demo
    panel_demo.kur()
    with pytest.raises(sunucu.IstekHatasi) as hata:
        sunucu._kapanma_kur("soundbar", {"dakika": 30},
                            sunucu._gorunum("yonetici"))
    assert hata.value.kod == 400
    assert sunucu._kapanma_kur("klima", {"dakika": 30},
                               sunucu._gorunum("yonetici"))["kapanma"][
        "sure_dk"] == 30


def test_calistir_dosyali_kapanmayi_ve_dongusunu_kurar(monkeypatch, tmp_path):
    """calistir() (gercek kayit, ag, port yok): kapanma.json durum
    klasorunde; dongu sunucunun kendi kapat / durum yollarina ve ev agi
    denetimine bagli; kapanirken durur."""
    from ev.tests.test_sunucu_zaman import _calistir
    monkeypatch.setenv("EV_ZAMANLAYICI", "0")
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    gorulen = {}
    asil = kapanma.baslat

    def baslat(k, kapat, durum_oku, izin=None, tik_sn=kapanma.TIK_SN):
        gorulen.update(k=k, kapat=kapat, durum_oku=durum_oku, izin=izin)
        gorulen["dongu"] = asil(k, kapat, durum_oku, izin, tik_sn=3600)
        return gorulen["dongu"]

    monkeypatch.setattr(kapanma, "baslat", baslat)
    _calistir(monkeypatch, {}, evde=True)
    assert gorulen["k"]._dosya == tmp_path / "durum" / "kapanma.json"
    assert gorulen["kapat"] is sunucu._kapanma_kapat
    assert gorulen["durum_oku"] is sunucu._kapanma_durum
    assert gorulen["izin"]("klima") is True
    assert not gorulen["dongu"]._is.is_alive()          # kapanirken durdu
