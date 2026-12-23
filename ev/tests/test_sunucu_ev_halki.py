"""`ev_halki` duzeyi sunucuda: `ozel` cihazlar icin misafirle AYNI yol
(her sondada A/B ayni), sesli sohbet acik, kilit kipinde girer, izin
listesini yonetemez. Bu makineden X-Ev-Duzey isaretiyle gelen istek
(dinleyicinin ev halki turu) de ayni gorunumu alir."""
import json

import pytest

from ev import erisim, sunucu
from ev.tests.erisim_dunyasi import (HALK, HALK_MAC, KANARYALAR, TELEFON,
                                     YABANCI_MAC,
                                     TELEFON_MAC, YABANCI, Ev)
from ev.tests.test_konus import wav
from ev.tests.test_sunucu_erisim_yollar import SONDALAR, _sondala

W = {"Content-Type": "audio/wav"}
ISARET = {erisim.DUSURME_BASLIGI: "ev_halki"}


def _ayni_ve_sizdirmaz(a, b):
    assert len(a) == len(b) > 80
    for (yontem, yol, govde, kod_a, metin_a), (_, _, _, kod_b, metin_b) in (
            zip(a, b)):
        neresi = "%s %s %r" % (yontem, yol, govde)
        assert (kod_b, metin_b) == (kod_a, metin_a), neresi
        for kanarya in KANARYALAR:
            assert kanarya not in metin_b, (neresi, kanarya)


def test_ev_halkina_ozel_cihazli_ev_ozelsiz_evle_ayni_gorunur(
        tmp_path, monkeypatch):
    a, _ = _sondala(tmp_path / "a", monkeypatch, ozelli=False, es=HALK,
                    ev_halkli=True)
    b, ozel_cagrilar = _sondala(tmp_path / "b", monkeypatch, ozelli=True,
                                es=HALK, ev_halkli=True)
    _ayni_ve_sizdirmaz(a, b)
    assert ozel_cagrilar == []


def test_isaretli_yerel_istek_de_ozeli_gormez(tmp_path, monkeypatch):
    """Dinleyici ev halkinin telefon turunda ev sunucusuna X-Ev-Duzey ile
    doner: bu makineden gelse de `ozel` cihaz yok."""
    a, _ = _sondala(tmp_path / "a", monkeypatch, ozelli=False, es=None,
                    ek_baslik=ISARET)
    b, ozel_cagrilar = _sondala(tmp_path / "b", monkeypatch, ozelli=True,
                                es=None, ek_baslik=ISARET)
    _ayni_ve_sizdirmaz(a, b)
    assert ozel_cagrilar == []


@pytest.fixture
def ev(tmp_path, monkeypatch):
    e = Ev(tmp_path, monkeypatch, ev_halkli=True)
    yield e
    e.kapat()


class SahteDinleyici:
    def __init__(self):
        self.gelenler = []

    def __call__(self, govde, duzey=None):
        self.gelenler.append(duzey)
        return 200, {"durum": "tamam", "cevap": "Tamam."}


def test_erisim_ozeti_ve_yonetim_yok(ev):
    assert ev.json("GET", "/erisim", es=HALK) == (
        200, {"duzey": "ev_halki", "ad": "Ev arkadaşı"})
    bilinmeyen = ev.ham("GET", "/hic_yok", es=HALK)[:2]
    assert ev.ham("GET", "/erisim/cihazlar", es=HALK)[:2] == bilinmeyen
    kod, _ = ev.json("POST", "/erisim/izin",
                     {"mac": HALK_MAC, "ad": "Yönetici"}, es=HALK)
    assert kod == 404


def test_yonetici_listede_duzeyi_gorur_panel_adlandirmasi_duzeyi_korur(ev):
    kod, liste = ev.json("GET", "/erisim/cihazlar")
    assert {c["mac"]: c["duzey"] for c in liste["izinli"]} == {
        TELEFON_MAC: "izinli", HALK_MAC: "ev_halki"}
    kod, govde = ev.json("POST", "/erisim/izin",
                         {"mac": HALK_MAC, "ad": "Ada"})
    assert kod == 200 and govde["cihaz"]["duzey"] == "ev_halki"
    assert ev.json("GET", "/erisim", es=HALK)[1]["duzey"] == "ev_halki"


def test_ozel_olmayan_cihazi_yonetir_kamerayi_gormez(ev):
    assert ev.json("POST", "/eylem/lamba/ac", es=HALK)[0] == 200
    assert ev.suruculer["lamba"].cagrilar[-1] == ("ac", None)
    assert "kamera" not in ev.json("GET", "/cihazlar", es=HALK)[1]
    assert ev.json("POST", "/eylem/kamera/kapat", es=HALK)[0] == 404
    assert ev.ozel_cagrilar() == []


def test_konus_ev_halkina_acik_duzeyi_dinleyiciye_iletilir(ev, monkeypatch):
    dinleyici = SahteDinleyici()
    monkeypatch.setattr(sunucu, "_KONUS", dinleyici)
    assert ev.json("POST", "/konus", wav(1.0), es=HALK, basliklar=W)[0] == 200
    assert ev.json("POST", "/konus", wav(1.0), es=TELEFON,
                   basliklar=W)[0] == 200
    assert ev.json("POST", "/konus", wav(1.0), basliklar=W)[0] == 200
    assert ev.json("POST", "/konus", wav(1.0), es=YABANCI,
                   basliklar=W)[0] == 404
    assert dinleyici.gelenler == ["ev_halki", "izinli", "yonetici"]


def test_baslik_ag_uzerinden_duzey_degistirmez(ev, monkeypatch):
    dinleyici = SahteDinleyici()
    monkeypatch.setattr(sunucu, "_KONUS", dinleyici)
    for deger in ("yonetici", "izinli", "ev_halki"):
        b = {erisim.DUSURME_BASLIGI: deger}
        assert ev.json("GET", "/erisim", es=YABANCI, basliklar=b)[1] == {
            "duzey": "misafir"}
        assert ev.json("GET", "/erisim", es=TELEFON,
                       basliklar=b)[1]["duzey"] == "izinli"
        assert ev.json("POST", "/konus", wav(1.0), es=YABANCI,
                       basliklar=dict(W, **b))[0] == 404


def test_kilit_kipinde_ev_halki_girer(tmp_path, monkeypatch):
    e = Ev(tmp_path, monkeypatch, kilit=True, ev_halkli=True)
    dinleyici = SahteDinleyici()
    monkeypatch.setattr(sunucu, "_KONUS", dinleyici)
    try:
        kod, cihazlar = e.json("GET", "/cihazlar", es=HALK)
        assert kod == 200 and "lamba" in cihazlar and "kamera" not in cihazlar
        assert e.json("POST", "/konus", wav(1.0), es=HALK,
                      basliklar=W)[0] == 200
        # isaretli yerel istek (dinleyicinin ev halki turu) de kilitte girer
        kod, cihazlar = e.json("GET", "/cihazlar", basliklar=ISARET)
        assert kod == 200 and "kamera" not in cihazlar
        assert e.json("GET", "/cihazlar", es=YABANCI)[0] == 403
    finally:
        e.kapat()


def test_her_sondalanan_yol_listede():
    """Yeni yol eklenince ev halki sondasi da otomatik: ayni SONDALAR."""
    assert ("POST", "/konus") in SONDALAR


def test_kaldirip_geri_almak_duzeyi_geri_getirir(ev):
    """Panelin "Geri al"i kaldirilan girisi {mac, ad, duzey} ile yeniden
    yazar: ev halki izinliye (kameraya) yukselmesin."""
    assert ev.json("POST", "/erisim/kaldir", {"mac": HALK_MAC})[0] == 200
    kod, govde = ev.json("POST", "/erisim/izin",
                         {"mac": HALK_MAC, "ad": "Ev arkadaşı",
                          "duzey": "ev_halki"})
    assert kod == 200 and govde["cihaz"]["duzey"] == "ev_halki"
    assert ev.json("GET", "/erisim", es=HALK)[1]["duzey"] == "ev_halki"


@pytest.mark.parametrize("duzey", ["yonetici", "misafir", "", 5, None])
def test_izin_ucunda_gecersiz_duzey_400(ev, duzey):
    kod, _ = ev.json("POST", "/erisim/izin",
                     {"mac": YABANCI_MAC, "ad": "X", "duzey": duzey})
    assert kod == 400
    assert ev.json("GET", "/erisim", es=YABANCI)[1] == {"duzey": "misafir"}
