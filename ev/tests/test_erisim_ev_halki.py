"""`ev_halki` duzeyi (kamerayı görmez, sesli konuşabilir):
izin listesindeki giriste "duzey": "ev_halki". Gorunum misafirinki gibi
(`ozel` cihaz yok), sesli sohbet (POST /konus) acik, kilit kipinde girer.

Ag yok: komsu tablosu ve saat sahte, dosyalar tmp_path'te."""
import json

import pytest

from ev import erisim
from ev.tests.test_erisim import (BEN, TELEFON, TELEFON_MAC, YABANCI,
                                  YABANCI_MAC, Saat, Tablo, _sade)

HALK = "192.168.1.30"
HALK_MAC = "3c:22:fb:44:55:66"
TS = "100.64.0.22"
TS2 = "100.64.0.23"


@pytest.fixture()
def ortam(tmp_path):
    saat = Saat()
    tablo = Tablo({TELEFON: _sade(TELEFON_MAC), YABANCI: _sade(YABANCI_MAC),
                   HALK: _sade(HALK_MAC)})
    dosya = tmp_path / "erisim.json"
    e = erisim.Erisim(dosya=dosya, tablo_oku=tablo, saat=saat, sayac=saat)
    return e, dosya


def _yaz(dosya, veri):
    dosya.write_text(json.dumps(veri), encoding="utf-8")


def test_dosyadaki_duzey_okunur_yoksa_izinli(ortam):
    e, dosya = ortam
    _yaz(dosya, {"izinli": {
        TELEFON_MAC: {"ad": "Deniz telefon"},
        HALK_MAC: {"ad": "Ev arkadaşı", "duzey": "ev_halki"}},
        "tailscale": {TS: {"ad": "Arkadaş Mac", "duzey": "ev_halki"},
                      TS2: {"ad": "Deniz Mac"}}})
    assert e.tani(TELEFON, BEN) == erisim.Kimlik(
        erisim.IZINLI, _sade(TELEFON_MAC), "Deniz telefon")
    assert e.tani(HALK, BEN) == erisim.Kimlik(
        erisim.EV_HALKI, _sade(HALK_MAC), "Ev arkadaşı")
    assert e.tani(TS, "100.64.0.9").duzey == erisim.EV_HALKI
    assert e.tani(TS2, "100.64.0.9").duzey == erisim.IZINLI
    assert erisim.EV_HALKI in erisim.DUZEYLER


@pytest.mark.parametrize("duzey", ["yonetici", "misafir", "IZINLI", 5, None,
                                   ""])
def test_gecersiz_duzeyli_giris_atlanir_asla_yukselmez(ortam, capsys, duzey):
    e, dosya = ortam
    _yaz(dosya, {"izinli": {HALK_MAC: {"ad": "X", "duzey": duzey}},
                 "tailscale": {TS: {"ad": "Y", "duzey": duzey}}})
    assert e.tani(HALK, BEN).duzey == erisim.MISAFIR
    assert e.tani(TS, "100.64.0.9").duzey == erisim.MISAFIR
    assert "gecersiz" in capsys.readouterr().err


def test_izin_ver_duzeyle_ve_yeniden_adlandirmada_duzey_korunur(ortam):
    e, dosya = ortam
    c = e.izin_ver(HALK_MAC, "Ev arkadaşı", duzey=erisim.EV_HALKI)
    assert c["duzey"] == erisim.EV_HALKI
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    assert veri["izinli"][HALK_MAC] == {"ad": "Ev arkadaşı",
                                        "eklendi": 1_800_000_000,
                                        "duzey": "ev_halki"}
    # panelden ad degisikligi (duzey verilmez): duzey KORUNUR
    assert e.izin_ver(HALK_MAC, "Ada")["duzey"] == erisim.EV_HALKI
    assert e.tani(HALK, BEN).duzey == erisim.EV_HALKI
    # acikca izinli: yukselir
    e.izin_ver(HALK_MAC, "Ada", duzey=erisim.IZINLI)
    assert e.tani(HALK, BEN).duzey == erisim.IZINLI
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    assert "duzey" not in veri["izinli"][HALK_MAC]   # eski bicim


def test_yeni_giris_varsayilan_izinli(ortam):
    e, _ = ortam
    assert e.izin_ver(TELEFON_MAC, "Deniz")["duzey"] == erisim.IZINLI
    assert e.tailscale_izin_ver(TS2, "Mac")["duzey"] == erisim.IZINLI


def test_baska_girisler_degisince_ev_halki_izinliye_donmez(ortam):
    """_izinli_degistir iki bolumu de dosyaya yeniden yazar: duzey yolda
    dusmemeli (yoksa her ekleme ev halkini izinliye yukseltir)."""
    e, dosya = ortam
    e.izin_ver(HALK_MAC, "Ev arkadaşı", duzey=erisim.EV_HALKI)
    e.tailscale_izin_ver(TS, "Arkadaş Mac", duzey=erisim.EV_HALKI)
    e.izin_ver(TELEFON_MAC, "Deniz")
    e.tailscale_izin_ver(TS2, "Deniz Mac")
    e.kaldir(TELEFON_MAC)
    e.tailscale_kaldir(TS2)
    yeni = erisim.Erisim(dosya=dosya, tablo_oku=Tablo(
        {HALK: _sade(HALK_MAC)}))
    assert yeni.tani(HALK, BEN).duzey == erisim.EV_HALKI
    assert yeni.tani(TS, "100.64.0.9").duzey == erisim.EV_HALKI


def test_gecersiz_duzey_verilemez(ortam):
    e, dosya = ortam
    for duzey in ("yonetici", "misafir", "x"):
        with pytest.raises(erisim.Gecersiz):
            e.izin_ver(HALK_MAC, "X", duzey=duzey)
        with pytest.raises(erisim.Gecersiz):
            e.tailscale_izin_ver(TS, "X", duzey=duzey)
    assert not dosya.exists()


def test_liste_duzeyi_gosterir(ortam):
    e, dosya = ortam
    e.izin_ver(HALK_MAC, "Ev arkadaşı", duzey=erisim.EV_HALKI)
    e.izin_ver(TELEFON_MAC, "Deniz")
    e.tailscale_izin_ver(TS, "Arkadaş Mac", duzey=erisim.EV_HALKI)
    for liste in (e.liste(), erisim.dosyadan_liste(dosya)):
        assert {c["ad"]: c["duzey"] for c in liste["izinli"]} == {
            "Ev arkadaşı": "ev_halki", "Deniz": "izinli"}
        assert [c["duzey"] for c in liste["tailscale"]] == ["ev_halki"]


# --- bu makineden dusurme isareti (dinleyicinin telefon turu) ---

@pytest.mark.parametrize("isaret,beklenen", [
    (None, erisim.YONETICI), ("", erisim.YONETICI),
    ("ev_halki", erisim.EV_HALKI), ("izinli", erisim.IZINLI),
    ("misafir", erisim.MISAFIR), ("yonetici", erisim.YONETICI),
    ("tanimsiz", erisim.MISAFIR)])
def test_bu_makineden_dusurme_isareti(ortam, isaret, beklenen):
    e, _ = ortam
    assert e.tani("127.0.0.1", "127.0.0.1", dusur=isaret).duzey == beklenen


def test_dusurme_isareti_asla_yukseltmez(ortam):
    e, _ = ortam
    e.izin_ver(HALK_MAC, "Ev arkadaşı", duzey=erisim.EV_HALKI)
    for isaret in ("yonetici", "izinli", "ev_halki"):
        assert e.tani(YABANCI, BEN, dusur=isaret).duzey == erisim.MISAFIR
        assert e.tani(HALK, BEN, dusur=isaret).duzey == erisim.EV_HALKI
        assert e.tani("127.0.0.1", "127.0.0.1", vekil=True,
                      dusur=isaret).duzey == erisim.MISAFIR
