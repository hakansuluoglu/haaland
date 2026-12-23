"""`degisen`: bas-konus turunda (X-Ev-Degisen) /komut ve /eylem yaniti
hangi cihazin neye dondugunu de tasir; /konus onu telefona gitmeden
istegin gorunumuyle yeniden suzer. Erisim: ev halki `ozel` cihazi (kamera)
ne adiyla ne kimligiyle gorur.

Sahte ev: ev/tests/erisim_dunyasi.py (lamba, TV; B'de kamera + kasa)."""
import json
import sys
import time
from pathlib import Path

import pytest

from ev import erisim, sunucu
from ev.tests.erisim_dunyasi import (HALK, KANARYALAR, TELEFON, YABANCI, Ev,
                                     SahteCihaz)
from ev.tests.test_konus import wav
from ev.tests.test_sunucu_erisim_yollar import SONDALAR, _sondala

sys.path.append(str(Path(__file__).resolve().parents[2] / "yazilim"))
from ses import ev_koprusu  # noqa: E402

ISARET = {sunucu.DEGISEN_BASLIGI: "1"}
HALK_ISARETI = {sunucu.DEGISEN_BASLIGI: "1",
                erisim.DUSURME_BASLIGI: "ev_halki"}


@pytest.fixture()
def ev(tmp_path, monkeypatch):
    e = Ev(tmp_path, monkeypatch, ozelli=True, ev_halkli=True)
    yield e
    e.kapat()


def _durum_okundu(ev, kimlik):
    return ("durum", None) in ev.suruculer[kimlik].cagrilar


# --- isaretsiz: bugunku gibi ---

def test_isaretsiz_komut_yaniti_ve_cihaz_trafigi_ayni(ev):
    kod, yanit = ev.json("POST", "/komut", "lambayı aç")
    assert (kod, yanit) == (200, {"cevap": "tamam"})
    kod, yanit = ev.json("POST", "/eylem/lamba/parlaklik", {"deger": 80})
    assert (kod, yanit) == (200, {"tamam": True})
    assert not _durum_okundu(ev, "lamba")
    assert sunucu.DEGISEN_BASLIGI == ev_koprusu.DEGISEN_BASLIGI


# --- isaretli: degisen ---

def test_komut_degisen_kesin_deger_cihaza_sormadan(ev):
    kod, yanit = ev.json("POST", "/komut", "lambayı kapat", basliklar=ISARET)
    assert kod == 200 and yanit["cevap"] == "tamam"
    assert yanit["degisen"] == [{"kimlik": "lamba", "ad": "Lamba",
                                 "tur": "isik", "ozet": "Kapalı"}]
    assert not _durum_okundu(ev, "lamba")


def test_ac_sonrasi_deger_cihazin_durumundan(ev, monkeypatch):
    monkeypatch.setattr(SahteCihaz, "durum", lambda self: (
        self.cagrilar.append(("durum", None)) or
        {"acik": True, "parlaklik": 80}))
    kod, yanit = ev.json("POST", "/komut", "lambayı aç", basliklar=ISARET)
    assert yanit["degisen"][0]["ozet"] == "%80"
    assert _durum_okundu(ev, "lamba")


def test_eylem_degisen_ve_claudea_giden_sonuc_ayni(ev):
    kod, yanit = ev.json("POST", "/eylem/lamba/parlaklik", {"deger": 80},
                         basliklar=ISARET)
    assert yanit == {"tamam": True, "degisen": [
        {"kimlik": "lamba", "ad": "Lamba", "tur": "isik", "ozet": "%80"}]}


def test_okuma_eylemi_degisen_degil(ev):
    kod, yanit = ev.json("POST", "/eylem/lamba/durum", basliklar=ISARET)
    assert kod == 200 and "degisen" not in yanit


def test_hata_veren_eylem_degisen_degil(ev, monkeypatch):
    def bozuk(self):
        raise OSError("lamba cevap vermedi")
    monkeypatch.setattr(SahteCihaz, "kapat", bozuk)
    kod, yanit = ev.json("POST", "/komut", "lambayı kapat", basliklar=ISARET)
    assert kod == 200 and "degisen" not in yanit
    kod, _ = ev.json("POST", "/eylem/lamba/kapat", basliklar=ISARET)
    assert kod == 502


def test_rutin_tek_kayit_cihaz_sayisiyla(ev):
    kod, yanit = ev.json("POST", "/komut", "iyi geceler", basliklar=ISARET)
    assert yanit["degisen"] == [{"kimlik": "iyi_geceler", "tur": "rutin",
                                 "ad": "İyi geceler", "ozet": "1 cihaz",
                                 "cihazlar": ["lamba"]}]


def test_yavas_cihaz_turu_bekletmez(ev, monkeypatch):
    monkeypatch.setattr(sunucu, "DEGISEN_OKUMA_SN", 0.2)

    def yavas(self):
        time.sleep(1.5)
        return {"acik": True, "parlaklik": 5}
    monkeypatch.setattr(SahteCihaz, "durum", yavas)
    once = time.monotonic()
    kod, yanit = ev.json("POST", "/komut", "lambayı aç", basliklar=ISARET)
    assert time.monotonic() - once < 1.2
    assert (kod, yanit["cevap"], yanit["degisen"][0]["ozet"]) == (
        200, "tamam", "Açık")


# --- erisim ---

def test_yonetici_kamerayi_degisende_gorur(ev):
    """Kontrol: ayni soz her seyi gorende kamerayi getirir (test bos
    gecmiyor)."""
    kod, yanit = ev.json("POST", "/komut", "gözcüyü kapat", basliklar=ISARET)
    assert [k["kimlik"] for k in yanit["degisen"]] == ["kamera"]
    assert yanit["degisen"][0]["ad"] == "Bebek kamerası"


@pytest.mark.parametrize("soz", ["gözcüyü kapat", "kameraları kapat",
                                 "bebek kamerasını aç", "evden çıkıyorum",
                                 "salondaki her şeyi kapat"])
def test_ev_halki_ozel_cihazi_degisende_hic_gormez(ev, soz):
    kod, metin, _ = ev.ham("POST", "/komut", soz, basliklar=HALK_ISARETI)
    for kanarya in KANARYALAR + ("kamera", "kasa"):
        assert kanarya not in metin, (soz, kanarya)
    kod, metin, _ = ev.ham("POST", "/eylem/kamera/kapat",
                           basliklar=HALK_ISARETI)
    assert kod == 404 and "Bebek" not in metin
    assert ev.ozel_cagrilar() == []


def test_gercek_kopru_ev_halki_turunda_kamera_degisene_girmez(ev):
    """Dinleyicinin GERCEK EvKomut / EvArac'i, gercek sunucuya, ev halkinin
    telefon turundaki gibi (duzeyle + toplayici)."""
    taban = "http://127.0.0.1:%d" % ev.port
    komut = ev_koprusu.EvKomut(taban=taban)
    arac = ev_koprusu.EvArac(taban=taban)
    with ev_koprusu.duzeyle("ev_halki"), \
            ev_koprusu.degisenleri_topla() as liste:
        assert komut("gözcüyü kapat") is None
        assert arac({"cihaz": "kamera", "eylem": "kapat"}).startswith("hata:")
        assert arac({"cihaz": "kasa", "eylem": "ac"}).startswith("hata:")
        assert komut("lambayı kapat") == "tamam"
    assert liste == [{"kimlik": "lamba", "ad": "Lamba", "tur": "isik",
                      "ozet": "Kapalı"}]
    assert ev.ozel_cagrilar() == []
    # kontrol: ayni kopru yonetici turunda kamerayi getirir
    with ev_koprusu.degisenleri_topla() as liste:
        arac({"cihaz": "kamera", "eylem": "kapat"})
    assert [k["kimlik"] for k in liste] == ["kamera"]


def _konus_yaniti(ev, monkeypatch, degisen):
    monkeypatch.setattr(sunucu, "_KONUS", lambda govde, duzey=None: (
        200, {"durum": "tamam", "duyulan": "x", "cevap": "Tamam.",
              "ses": None, "devam": False, "yol": "ev",
              "degisen": degisen}))


BOZUK_VE_GIZLI = [
    {"kimlik": "lamba", "ad": "Lamba", "tur": "isik", "ozet": "%80"},
    {"kimlik": "kamera", "ad": "Bebek kamerası", "tur": "kamera",
     "ozet": "Kapalı"},
    {"kimlik": "evden_cikis", "ad": "Evden çıkış", "tur": "rutin",
     "ozet": "2 cihaz", "cihazlar": ["lamba", "kamera"]},
    {"kimlik": "iyi_geceler", "ad": "İyi geceler", "tur": "rutin",
     "ozet": "2 cihaz", "cihazlar": ["lamba", "kamera", 5]},
    {"kimlik": "yok", "ad": "Yok", "tur": "isik", "ozet": "%1"},
    {"kimlik": "lamba", "ad": 5, "tur": "isik", "ozet": "%1"},
    "bozuk", None]


def test_konus_son_kapi_ev_halkina_ozeli_dusurur(ev, monkeypatch):
    _konus_yaniti(ev, monkeypatch, BOZUK_VE_GIZLI)
    kod, metin, _ = ev.ham("POST", "/konus", wav(1.0), es=HALK,
                           basliklar={"Content-Type": "audio/wav"})
    assert kod == 200
    for kanarya in KANARYALAR + ("kamera",):
        assert kanarya not in metin, kanarya
    assert json.loads(metin)["degisen"] == [
        {"kimlik": "lamba", "ad": "Lamba", "tur": "isik", "ozet": "%80"},
        {"kimlik": "iyi_geceler", "ad": "İyi geceler", "tur": "rutin",
         "ozet": "2 cihaz", "cihazlar": ["lamba"]}]


def test_konus_son_kapi_izinliye_ozeli_birakir(ev, monkeypatch):
    _konus_yaniti(ev, monkeypatch, BOZUK_VE_GIZLI)
    kod, yanit = ev.json("POST", "/konus", wav(1.0), es=TELEFON,
                         basliklar={"Content-Type": "audio/wav"})
    assert [k["kimlik"] for k in yanit["degisen"]] == [
        "lamba", "kamera", "evden_cikis", "iyi_geceler"]


def test_konus_degisensiz_yanit_aynen_gecer(ev, monkeypatch):
    yanit = {"durum": "tamam", "duyulan": "x", "cevap": "y", "ses": None,
             "devam": False, "yol": "sohbet"}
    monkeypatch.setattr(sunucu, "_KONUS", lambda g, d=None: (200, dict(yanit)))
    assert ev.json("POST", "/konus", wav(1.0), es=TELEFON, basliklar={
        "Content-Type": "audio/wav"}) == (200, yanit)
    _konus_yaniti(ev, monkeypatch, [])
    assert "degisen" not in ev.json("POST", "/konus", wav(1.0), es=TELEFON,
                                    basliklar={"Content-Type": "audio/wav"})[1]


# --- butun yollar: isaretle de `ozel` cihaz sizmaz (A/B) ---

def _ayni(a, b):
    assert len(a) == len(b) > 80
    for (yontem, yol, govde, kod_a, metin_a), (_, _, _, kod_b, metin_b) in (
            zip(a, b)):
        neresi = "%s %s %r" % (yontem, yol, govde)
        assert (kod_b, metin_b) == (kod_a, metin_a), neresi
        for kanarya in KANARYALAR:
            assert kanarya not in metin_b, (neresi, kanarya)


@pytest.mark.parametrize("es, ek", [(YABANCI, ISARET), (None, HALK_ISARETI)])
def test_isaretli_sondalar_ozelsiz_evle_ayni(tmp_path, monkeypatch, es, ek):
    a, _ = _sondala(tmp_path / "a", monkeypatch, ozelli=False, es=es,
                    ek_baslik=ek)
    b, ozel_cagrilar = _sondala(tmp_path / "b", monkeypatch, ozelli=True,
                                es=es, ek_baslik=ek)
    _ayni(a, b)
    assert ozel_cagrilar == []


def test_isaretli_sondalar_her_seyi_gorene_farkli(tmp_path, monkeypatch):
    """Kontrol: izinli cihaz isaretle /komut'ta kamerayi degisende gorur."""
    b, _ = _sondala(tmp_path / "b", monkeypatch, ozelli=True, es=TELEFON,
                    ek_baslik=ISARET)
    komutlar = [metin for yontem, yol, govde, kod, metin in b
                if yol == "/komut" and kod == 200]
    assert any('"kimlik": "kamera"' in m for m in komutlar)
    assert ("POST", "/komut") in SONDALAR
