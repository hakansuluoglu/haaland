"""POST /konus: kim kullanabilir, govde denetimi, dinleyiciye iletim.

Dinleyici sahtedir (sunucu._KONUS yamalanir); gercek 8759'e gidilmez."""
import json

import pytest

from ev import konus, sunucu
from ev.tests.erisim_dunyasi import TELEFON, YABANCI, Ev
from ev.tests.test_konus import wav

W = {"Content-Type": "audio/wav"}
SONUC = {"durum": "tamam", "duyulan": "salonun ışığını aç",
         "cevap": "Salon ışığı açıldı.", "ses": None, "devam": False,
         "yol": "ev"}


class SahteDinleyici:
    def __init__(self, kod=200, yanit=None):
        self.kod, self.yanit = kod, yanit if yanit is not None else SONUC
        self.gelenler = []

    def __call__(self, govde, duzey=None):
        self.gelenler.append(govde)
        return self.kod, self.yanit


@pytest.fixture
def ev(tmp_path, monkeypatch):
    e = Ev(tmp_path, monkeypatch)
    e.dinleyici = SahteDinleyici()
    monkeypatch.setattr(sunucu, "_KONUS", e.dinleyici)
    yield e
    e.kapat()


@pytest.mark.parametrize("es", [None, TELEFON])
def test_yonetici_ve_izinli_konusur(ev, es):
    govde = wav(1.0)
    kod, yanit = ev.json("POST", "/konus", govde, es=es, basliklar=W)
    assert (kod, yanit) == (200, SONUC)
    assert ev.dinleyici.gelenler == [govde]


def test_misafire_yol_yok_gibi(ev):
    bilinmeyen = ev.ham("POST", "/hic_yok", wav(1.0), es=YABANCI,
                        basliklar=W)[:2]
    assert ev.ham("POST", "/konus", wav(1.0), es=YABANCI,
                  basliklar=W)[:2] == bilinmeyen
    assert bilinmeyen[0] == 404
    assert ev.dinleyici.gelenler == []


@pytest.mark.parametrize("yol", ["/konus", "/hic_yok"])
def test_misafirin_buyuk_govdesi_okunup_atilir(ev, yol):
    """Soketin tamponlarindan buyuk govde (28 sn ses, ~900 KB): sunucu
    okumadan yanitlayip kapatsaydi istemci gonderirken baglanti sifirlanirdi
    (ConnectionResetError / BrokenPipeError — yuk altinda A/B erisim
    testlerinin ara sira dusme nedeni). Okunup atilir, yanit temiz gelir."""
    kod, metin, _ = ev.ham("POST", yol, wav(28.0), es=YABANCI, basliklar=W)
    assert (kod, json.loads(metin)) == (404, {"hata": "boyle bir yol yok"})
    assert ev.dinleyici.gelenler == []


@pytest.mark.parametrize("govde,basliklar,kod", [
    (wav(1.0), {"Content-Type": "application/json"}, 415),
    (wav(1.0), None, 415),
    (b"merhaba", W, 400),
    (wav(1.0, hiz=44100), W, 400),
    (wav(konus.SURE_SINIRI_SN + 1), W, 413),
    (b"\0" * (konus.GOVDE_SINIRI + 1), W, 413)],
    ids=["json", "turu_yok", "wav_degil", "44khz", "uzun", "buyuk"])
def test_gecersiz_govde_iletilmez(ev, govde, basliklar, kod):
    sonuc, yanit = ev.json("POST", "/konus", govde, es=TELEFON,
                           basliklar=basliklar)
    assert sonuc == kod and "hata" in yanit
    assert ev.dinleyici.gelenler == []


def test_dinleyici_kurulmamissa_503(ev, monkeypatch):
    monkeypatch.setattr(sunucu, "_KONUS", None)
    assert ev.json("POST", "/konus", wav(1.0), basliklar=W) == (
        503, {"hata": konus.KAPALI})


def test_mesgul_oldugu_gibi_gecer(ev):
    ev.dinleyici.kod = 409
    ev.dinleyici.yanit = {"hata": "Şu an başka bir konuşma sürüyor.",
                          "mesgul": True}
    assert ev.json("POST", "/konus", wav(1.0), es=TELEFON, basliklar=W) == (
        409, ev.dinleyici.yanit)


def test_kur_varsayilan_dinleyicisiz():
    """kur() iletici verilmezse 8759'e hicbir sey yollanmaz (testler,
    onizleme); gercek ileticiyi yalniz calistir() kurar."""
    sunucu.kur({}, {}, {}, {}, None)
    assert sunucu._KONUS is None


def test_kilit_kipinde_misafir_kilitli_izinli_konusur(tmp_path, monkeypatch):
    e = Ev(tmp_path, monkeypatch, kilit=True)
    dinleyici = SahteDinleyici()
    monkeypatch.setattr(sunucu, "_KONUS", dinleyici)
    try:
        kod, yanit = e.json("POST", "/konus", wav(1.0), es=YABANCI,
                            basliklar=W)
        assert (kod, yanit) == (403, {"hata": sunucu.KILIT_MESAJI,
                                      "duzey": "misafir"})
        assert e.json("POST", "/konus", wav(1.0), es=TELEFON,
                      basliklar=W) == (200, SONUC)
        assert len(dinleyici.gelenler) == 1
    finally:
        e.kapat()
