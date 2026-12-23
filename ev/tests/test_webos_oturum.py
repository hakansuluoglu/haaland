"""TV surucusunun kalici oturumu: ne zaman acilir, ne zaman kapanir,
kapali TV'de nasil davranir. Sahte istemci (bellekte); gercek TV yok."""
import asyncio
import threading
import time

import pytest

from ev.suruculer import webos
from ev.tests.webos_sahte import SahteIstemci

CIHAZ = {"ad": "Televizyon", "oda": "salon", "tur": "tv", "surucu": "webos",
         "adres": "192.0.2.26", "mac": ["aa:bb:cc:dd:ee:ff"]}
GIZLI = {"webos_anahtar": "ANAHTAR"}


class Saat:
    def __init__(self):
        self.an = 1000.0

    def __call__(self):
        return self.an


@pytest.fixture
def kur(monkeypatch):
    """(surucu, tv hali, olaylar, saat). Bekci kendiliginden calismaz
    (denetim cok seyrek); kapanis testleri bostaysa_kop'u elle cagirir."""
    acilan = []

    def yap(**tv):
        s = webos.WebosSurucu(dict(CIHAZ), dict(GIZLI))
        saat = Saat()
        olaylar = []
        hal = dict(tv)
        istemciler = []

        def istemci_kur(zamanasimi):
            ist = SahteIstemci(s.cihaz["adres"], hal, olaylar,
                               baglan_gecikme=hal.get("gecikme", 0.0))
            istemciler.append(ist)
            return ist
        monkeypatch.setattr(s, "_istemci_kur", istemci_kur)
        monkeypatch.setattr(s, "_saat", saat)
        monkeypatch.setattr(s, "_arkada", lambda islev: islev())
        s.BOSTA_DENETIM_SN = 3600
        s.istemciler = istemciler
        acilan.append(s)
        return s, hal, olaylar, saat
    yield yap
    for s in acilan:
        if s._oturum is not None:
            s._oturum.kapat()


def _bostaysa_kop(s):
    o = s._oturum
    return asyncio.run_coroutine_threadsafe(o.bostaysa_kop(), o._dongu).result(5)


def test_kurulurken_hicbir_sey_baslamaz():
    once = {t.name for t in threading.enumerate()}
    s = webos.WebosSurucu(dict(CIHAZ), dict(GIZLI))
    assert s._oturum is None
    assert {t.name for t in threading.enumerate()} == once


def test_kullanici_eylemleri_tek_baglantiyi_paylasir(kur):
    s, hal, olaylar, _ = kur()
    s.tus("yukari")
    s.tus("tamam")
    s.ses_arti()
    assert [o for o in olaylar if o[0] == "connect"] == [("connect", "192.0.2.26")]
    assert ("button", "UP") in olaylar and ("button", "ENTER") in olaylar
    assert ("volume_up",) in olaylar
    assert s._oturum.bagli_mi()


def test_durum_oturum_yokken_tek_seferlik_baglanir_arkada_oturum_birakmaz(kur):
    s, hal, olaylar, _ = kur(ses=33)
    d = s.durum()
    assert d["acik"] is True and d["ses"] == 33
    assert olaylar == [("connect", "192.0.2.26"), ("disconnect", "192.0.2.26")]
    assert s._oturum._dongu is None          # is parcacigi hic baslamadi
    assert not s._oturum.bagli_mi()


def test_durum_ve_saglik_bosta_sayacini_sifirlamaz(kur):
    s, hal, olaylar, saat = kur()
    s.tus("geri")
    son = s._oturum._son_dokunus
    saat.an += 60
    s.durum()
    s.saglik()
    assert s._oturum._son_dokunus == son
    # acik oturumdan okundu: yeni baglanti yok
    assert [o[0] for o in olaylar].count("connect") == 1


def test_bosta_kalinca_kapanir_kullanici_eylemi_uzatir(kur):
    s, hal, olaylar, saat = kur()
    s.tus("sol")
    saat.an += webos.BOSTA_SN - 1
    assert _bostaysa_kop(s) is False
    s.tus("sag")                               # sayac sifirlanir
    saat.an += webos.BOSTA_SN - 1
    assert _bostaysa_kop(s) is False
    saat.an += 2
    assert _bostaysa_kop(s) is True
    assert olaylar[-1] == ("disconnect", "192.0.2.26")
    assert not s._oturum.bagli_mi()
    # bostayken gelen durum yoklamasi oturumu yeniden ACMAZ
    s.durum()
    assert not s._oturum.bagli_mi()


def test_bekci_kendiliginden_kapatir(kur):
    s, hal, olaylar, saat = kur()
    s.BOSTA_DENETIM_SN = 0.02
    s.tus("sol")
    saat.an += webos.BOSTA_SN + 1
    son = time.monotonic() + 3
    while s._oturum.bagli_mi() and time.monotonic() < son:
        time.sleep(0.02)
    assert not s._oturum.bagli_mi()


def test_ucusta_islem_varken_kapanmaz(kur):
    s, hal, olaylar, saat = kur()
    s.tus("sol")
    basladi, birak = threading.Event(), threading.Event()

    async def uzun(tv):
        basladi.set()
        while not birak.is_set():
            await asyncio.sleep(0.01)
        return "bitti"
    sonuc = []
    t = threading.Thread(target=lambda: sonuc.append(s._tv(uzun)))
    t.start()
    assert basladi.wait(3)
    saat.an += webos.BOSTA_SN + 5
    assert _bostaysa_kop(s) is False
    birak.set()
    t.join(3)
    assert sonuc == ["bitti"]
    assert _bostaysa_kop(s) is True


def test_tv_islem_sirasinda_dustuyse_tv_kapali(kur):
    s, hal, olaylar, _ = kur()
    s.tus("sol")
    s.istemciler[-1].kop()
    hal["ulasilir"] = False
    with pytest.raises(webos.TvKapali):
        s.tus("sol")


def test_kopan_oturum_bir_sonraki_eylemde_yeniden_kurulur(kur):
    s, hal, olaylar, _ = kur()
    s.tus("sol")
    s.istemciler[-1].kop()                     # TV yeniden basladi
    s.tus("sag")
    assert [o[0] for o in olaylar].count("connect") == 2
    assert olaylar[-1] == ("button", "RIGHT")


def test_kapali_tvde_bekleyenler_tek_denemenin_sonucunu_alir(kur):
    s, hal, olaylar, _ = kur(ulasilir=False, gecikme=0.2)
    hatalar = []

    def dene():
        try:
            s.tus("sol")
        except webos.TvKapali as h:
            hatalar.append(h)
    isler = [threading.Thread(target=dene) for _ in range(3)]
    for i in isler:
        i.start()
    for i in isler:
        i.join(5)
    assert len(hatalar) == 3
    # uc istek; ama kapali TV'ye yalniz BIR kez 3 sn beklenir
    assert [o[0] for o in olaylar].count("connect") == 1


def test_adres_degisince_yeni_adrese_baglanir(kur):
    s, hal, olaylar, _ = kur()
    s.tus("sol")
    s.cihaz["adres"] = "192.0.2.77"            # onarim kaydi cevirdi
    s.tus("sag")
    assert ("disconnect", "192.0.2.26") in olaylar
    assert ("connect", "192.0.2.77") in olaylar


def test_eslesme_reddi_eslesme_hatasidir(kur):
    s, hal, olaylar, _ = kur(eslesme_reddi=True)
    with pytest.raises(webos.EslesmeHatasi):
        s.tus("sol")
    with pytest.raises(webos.EslesmeHatasi):
        s.saglik()


def test_kapali_tv_durumu_hata_degil(kur):
    s, hal, olaylar, _ = kur(ulasilir=False)
    assert s.durum() == {"acik": False, "ulasiliyor": False}
    assert s._oturum._dongu is None


def test_bekleme_modundaki_tv_kapali_sayilir(kur):
    """Hizli acilisli TV kapaninca agda kalir; baglanti var ama guc
    "Active Standby": panel "aç" gostermeli."""
    s, hal, olaylar, _ = kur(guc="Active Standby")
    assert s.durum() == {"acik": False}


def test_durum_ekran_kapali_ve_bilinmeyen_ses(kur):
    s, hal, olaylar, _ = kur(guc="Screen Off", ses=-1,
                              uygulama="com.webos.app.hdmi1",
                              girisler=[{"id": "HDMI_1", "label": "HDMI 1",
                                         "appId": "com.webos.app.hdmi1"}])
    d = s.durum()
    assert d["acik"] is True and d["ekran"] is False
    assert d["ses"] is None                    # soundbar'da TV sesi bilmez
    assert d["kaynak"] == "HDMI 1"


def test_yeni_eylemler(kur):
    s, hal, olaylar, _ = kur()
    s.ses_eksi()
    s.ekran("kapat")
    s.ekran("ac")
    s.geri_sar()
    s.ileri_sar()
    with pytest.raises(ValueError):
        s.ekran("belki")
    assert [o for o in olaylar if o[0] not in ("connect",)] == [
        ("volume_down",), ("set_screen_state", False),
        ("set_screen_state", True), ("rewind",), ("fast_forward",)]
