"""Onizlemedeki sahte klima: gercek cihazda gorulen davranislar (yazma
~3 sn gec okunur, kapaliyken mod yok sayilir, tutmayan secenekler) ve
onizleme dugmeleri (ayarla(klima=...)). Gercek cihaz yok, ag yok."""
import pytest

from ev import kapanma, panel_demo, sunucu


class Saat:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def klima(monkeypatch):
    saat = Saat()
    panel_demo.kur()
    k = sunucu._SURUCULER["klima"]
    k._saat = saat
    return k, saat


def _durum(k):
    return k.eylem("durum")


def test_ilk_hal_gercek_cihaz_gibi(klima):
    k, _ = klima
    d = _durum(k)
    assert d["acik"] is True and d["mod"] == "isitma"
    assert d["fan_hizi"] == "otomatik" and d["fan_basamak"] == 4
    assert d["filtre_uyarisi"] is True
    assert d["dis_sicaklik"] == 8
    assert (d["bip"], d["oto_kurutma"], d["hava_temizleme"]) == (
        True, False, False)
    assert d["ozel_mod"] == "kapali"


def test_yazma_uc_saniye_sonra_okunur(klima):
    k, saat = klima
    k.eylem("sicaklik_ayarla", 26)
    assert _durum(k)["hedef_sicaklik"] == 23
    saat.t += 2.9
    assert _durum(k)["hedef_sicaklik"] == 23
    saat.t += 0.2
    assert _durum(k)["hedef_sicaklik"] == 26


def test_ust_uste_yazmalar_sirayla_gorunur(klima):
    k, saat = klima
    k.eylem("sicaklik_ayarla", 24)
    saat.t += 1
    k.eylem("sicaklik_ayarla", 25)
    saat.t += 2.5
    assert _durum(k)["hedef_sicaklik"] == 24
    saat.t += 1
    assert _durum(k)["hedef_sicaklik"] == 25
    saat.t += 60
    k.eylem("fan_hizi", "dusuk")
    assert _durum(k)["hedef_sicaklik"] == 25     # eski hal unutulmadi


def test_kapaliyken_mod_yok_sayilir(klima):
    k, saat = klima
    k.eylem("kapat")
    k.eylem("mod", "sogutma")
    saat.t += 5
    d = _durum(k)
    assert d["acik"] is False and d["mod"] == "isitma"


def test_tutmayan_secenekler_sessizce_yok_sayilir(klima):
    k, saat = klima
    k.eylem("ozel_mod", "sessiz")
    saat.t += 4
    k._istek("PUT", "/mode", {"options": ["Comode_WindFree"]})
    k._istek("PUT", "/mode", {"options": ["Sleep_1"]})
    saat.t += 4
    d = _durum(k)
    assert d["ozel_mod"] == "sessiz"


def test_hizli_fan_hizini_sifirlar(klima):
    k, saat = klima
    k.eylem("fan_hizi", "yuksek")
    k.eylem("ozel_mod", "hizli")
    saat.t += 4
    d = _durum(k)
    assert (d["ozel_mod"], d["fan_hizi"]) == ("hizli", "otomatik")


def test_anahtarlar_tutar(klima):
    k, saat = klima
    k.eylem("bip", "kapat")
    k.eylem("oto_kurutma", "ac")
    k.eylem("hava_temizleme", "ac")
    saat.t += 4
    d = _durum(k)
    assert (d["bip"], d["oto_kurutma"], d["hava_temizleme"]) == (
        False, True, True)


def test_ayarla_klima_kopuk_ve_dis_sicaklik(klima):
    k, saat = klima
    hal = panel_demo.ayarla(klima={"kopuk": True})
    assert hal["klima"]["kopuk"] is True
    assert sunucu._durum_oku("klima", sunucu._gorunum("yonetici"))[0] == 502
    panel_demo.ayarla(klima={"kopuk": False, "dis_sicaklik": False})
    assert _durum(k)["dis_sicaklik"] is None
    panel_demo.ayarla(klima={"dis_sicaklik": True})
    assert _durum(k)["dis_sicaklik"] == 8


def test_ayarla_klima_oda(klima):
    k, _ = klima
    panel_demo.ayarla(klima={"oda": 26.5})
    assert _durum(k)["sicaklik"] == 26.5
    with pytest.raises(ValueError):
        panel_demo.ayarla(klima={"oda": "sicak"})


def test_ayarla_klima_gecikme(klima):
    k, _ = klima
    panel_demo.ayarla(klima={"gecikme": 0})
    k.eylem("sicaklik_ayarla", 27)
    assert _durum(k)["hedef_sicaklik"] == 27
    # gecikme sonradan buyutulunce eski yazmalar geri gizlenmez
    panel_demo.ayarla(klima={"gecikme": 3})
    assert _durum(k)["hedef_sicaklik"] == 27
    with pytest.raises(ValueError):
        panel_demo.ayarla(klima={"gecikme": -1})
    with pytest.raises(ValueError):
        panel_demo.ayarla(klima={"bilinmeyen": 1})


def test_onizleme_kapanma_dongusu(monkeypatch):
    """calistir()'in taktigi dongu: bellekte (dosya yazmaz), vakti gelince
    sahte klimayi kapatir."""
    panel_demo.kur()
    assert sunucu._KAPANMA._dosya is None
    saat = Saat()
    monkeypatch.setattr(sunucu, "_KAPANMA", kapanma.Kapanma(saat=saat))
    panel_demo.ayarla(klima={"gecikme": 0})
    sunucu._KAPANMA.kur("klima", 1)
    dongu = panel_demo.kapanma_tak(tik_sn=0.01)
    try:
        saat.t += 61
        for _ in range(200):
            if not sunucu._KAPANMA.kimlikler():
                break
            import time
            time.sleep(0.01)
    finally:
        dongu.durdur()
    assert sunucu._KAPANMA.kimlikler() == []
    assert _durum(sunucu._SURUCULER["klima"])["acik"] is False
