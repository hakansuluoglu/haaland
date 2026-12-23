"""Aktif modun (ev/mod.py) sunucudaki yuzu ve ornek film rutinleri
(ev/rutinler.ornek.json: film_modu, film_bitti, iyi_geceler).

Sorular: (1) rutin HANGI yoldan kosarsa kossun (POST /rutin, sesli komut,
zamanlayici) mod kancasi isliyor mu; (2) GET / POST /rutinler mod eklerini
veriyor, denetliyor, eki bilmeyen istemcinin kaydi onlari silmiyor mu;
(3) calistir() mod takibini kurup zamanlayiciya ve ev agi denetimine
bagliyor mu; (4) ornek rutinler: temizleyiciye YALNIZ film modu aktifken
ve yalniz ACIKSA dokunuluyor mu. Gercek cihaz, ag, durum klasoru yok.
"""
import json
import threading

import pytest

from ev import kayit, mod, rutin, saglik, sunucu
from ev.surucu import Surucu
from ev.tests import ornekler
from ev.tests.test_sunucu_zaman import (
    SahteIsik, SahteSaat, _calistir, _dosya, _istek, _zamanlayici)

T = "temizleyici"


class SahteCihaz(SahteIsik):
    """Her seyi yapabilen sahte: isik + TV + temizleyici eylemleri."""

    def __init__(self, cihaz=None, gizli=None, acik=False):
        super().__init__(cihaz, gizli, acik)
        self.mod_, self.hiz, self.pm = "otomatik", 2, 20

    def renk(self, deger):
        self.cagrilar.append(("renk", deger))
        self.acik = True

    def uygulama(self, deger):
        self.cagrilar.append(("uygulama", deger))
        self.acik = True

    def mod(self, deger):
        self.cagrilar.append(("mod", deger))
        self.mod_ = deger

    def fan_hizi(self, deger):
        self.cagrilar.append(("fan_hizi", deger))
        self.mod_, self.hiz = "elle", deger

    def durum(self):
        if self.patlar:
            raise self.patlar
        return {"acik": self.acik, "mod": self.mod_, "fan_hizi": self.hiz,
                "hava_kalitesi": self.pm}


def _cihaz(ad):
    return {"ad": ad, "oda": "salon", "tur": "isik", "surucu": "wiz",
            "adres": "10.11.12.13", "takma_adlar": []}


CIHAZLAR = {"iris": _cihaz("Iris"), T: _cihaz("Temizleyici")}
BITIS = {"eylemler": [{"cihaz": T, "eylem": "mod", "deger": "otomatik"}],
         "kosul": {T: "aciksa"}}
ILK = {
    "film_modu": {
        "baslik": "Film modu", "tetik": ["film modu"], "mod_baslat": "film",
        "mod_bitis": BITIS,
        "surekli": [{"cihaz": T, "tur": "sinirli_otomatik"}],
        "kosul": {T: "aciksa"},
        "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 5},
                     {"cihaz": T, "eylem": "fan_hizi", "deger": 1}]},
    "film_bitti": {
        "baslik": "Film bitti", "tetik": ["film bitti"], "mod_bitir": True,
        "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 60}]},
    "iyi_geceler": {
        "baslik": "İyi geceler", "tetik": ["iyi geceler"], "mod_bitir": True,
        "eylemler": [{"cihaz": "iris", "eylem": "kapat"}]},
    "aksam": {
        "baslik": "Akşam", "tetik": [],
        "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
        "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 60}]},
}


def _mod_kur(monkeypatch, tmp_path, saat, **secenekler):
    """calistir()'in kurdugu gibi baglanmis ModTakibi (sahte saat, tmp)."""
    m = mod.ModTakibi(
        lambda: sunucu._RUTINLER, sunucu._rutin_ev,
        sunucu._cihaz_eylem, durum_dosyasi=tmp_path / "durum" / "mod.json",
        saat=lambda: saat.duvar, sayac=lambda: saat.tek,
        gunluk=lambda satir: None, **secenekler)
    monkeypatch.setattr(sunucu, "_MOD", m)
    return m


@pytest.fixture()
def servis(tmp_path, monkeypatch):
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    monkeypatch.setattr(sunucu, "_MOD", None)
    dosya = tmp_path / "rutinler.json"
    dosya.write_text(json.dumps(ILK, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    suruculer = {"iris": SahteCihaz(), T: SahteCihaz(acik=True)}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, rutin.yukle(dosya), takip,
               rutin_dosyasi=dosya)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    saat = SahteSaat("2026-12-21 21:00")
    yield (s.server_address[1], dosya, suruculer, saat,
           _mod_kur(monkeypatch, tmp_path, saat))
    s.shutdown()
    s.server_close()


# --- kanca: rutin hangi yoldan kosarsa kossun ---

def test_post_rutin_modu_baslatir_ve_bitirir(servis, tmp_path):
    port, _, suruculer, _, m = servis
    kod, sonuc = _istek(port, "POST", "/rutin/film_modu")
    assert kod == 200 and sonuc["ozet"] == "film modu — tamam"
    assert m.aktif() == "film"
    assert suruculer[T].cagrilar == [("fan_hizi", 1)]
    assert (tmp_path / "durum" / "mod.json").exists()

    kod, sonuc = _istek(port, "POST", "/rutin/iyi_geceler")
    assert kod == 200 and sonuc["ozet"] == "iyi geceler — tamam"
    assert m.aktif() is None
    assert suruculer[T].cagrilar == [("fan_hizi", 1), ("mod", "otomatik")]
    # bitis adimi cevapta, rutinin kendi adimindan sonra, isaretli
    assert [(a["cihaz"], a["eylem"], a.get("mod_bitis"))
            for a in sonuc["adimlar"]] == [("iris", "kapat", None),
                                           (T, "mod", True)]
    assert not (tmp_path / "durum" / "mod.json").exists()


def test_mod_aktif_degilken_iyi_geceler_temizleyiciye_dokunmaz(servis):
    port, _, suruculer, _, m = servis
    suruculer[T].mod_ = "uyku"                  # gece elle secilmis
    kod, sonuc = _istek(port, "POST", "/rutin/iyi_geceler")
    assert kod == 200 and [a["cihaz"] for a in sonuc["adimlar"]] == ["iris"]
    assert suruculer[T].cagrilar == [] and suruculer[T].mod_ == "uyku"


def test_sesli_komut_da_ayni_kancadan_gecer(servis):
    _, _, suruculer, _, m = servis
    assert sunucu._komut_calistir("film modu") == "film modu — tamam"
    assert m.aktif() == "film"
    suruculer[T].patlar = OSError("ulasilamadi")
    assert sunucu._komut_calistir("film bitti") == (
        "film bitti — tamam. Film modu kapanırken Temizleyici'a ulaşamadım")
    assert m.aktif() is None


def test_mod_takibi_yokken_mod_ekli_rutin_duz_kosar(servis, monkeypatch):
    port, _, suruculer, _, _ = servis
    monkeypatch.setattr(sunucu, "_MOD", None)   # testler / panel_demo
    assert _istek(port, "POST", "/rutin/film_modu")[1]["ozet"] == (
        "film modu — tamam")
    kod, sonuc = _istek(port, "POST", "/rutin/film_bitti")
    assert [a["cihaz"] for a in sonuc["adimlar"]] == ["iris"]
    assert suruculer[T].cagrilar == [("fan_hizi", 1)]


def test_dongu_sunucunun_suruculerine_yazar_ve_durum_onbellegini_atar(servis):
    port, _, suruculer, saat, m = servis
    _istek(port, "POST", "/rutin/film_modu")
    suruculer[T].pm = 5
    assert _istek(port, "GET", "/durum/" + T)[1]["durum"]["mod"] == "elle"
    saat.git("2026-12-21 21:01")
    m.tik()
    assert suruculer[T].cagrilar == [("fan_hizi", 1), ("mod", "uyku")]
    # panel eski hali gostermesin
    assert _istek(port, "GET", "/durum/" + T)[1]["durum"]["mod"] == "uyku"


def test_zamanlayici_mod_aktifken_sunucu_rutinini_atlar(servis, tmp_path):
    port, _, suruculer, saat, m = servis
    saat.git("2026-12-21 17:00")
    z = _zamanlayici(tmp_path, saat, mod=m)
    _istek(port, "POST", "/rutin/film_modu")
    suruculer["iris"].cagrilar.clear()
    saat.git("2026-12-21 17:30")
    z.tik()
    assert suruculer["iris"].cagrilar == []
    _istek(port, "POST", "/rutin/film_bitti")
    suruculer["iris"].cagrilar.clear()
    z.tik()
    assert suruculer["iris"].cagrilar == [("parlaklik", 60)]


# --- GET / POST /rutinler ---

def test_get_rutinler_mod_eklerini_verir(servis):
    port, _, _, _, _ = servis
    liste = _istek(port, "GET", "/rutinler")[1]
    film = liste["film_modu"]
    assert film["mod_baslat"] == "film"
    assert film["mod_bitis"] == {"adimlar": BITIS["eylemler"],
                                 "kosul": BITIS["kosul"]}
    assert film["surekli"] == [{"cihaz": T, "tur": "sinirli_otomatik"}]
    assert liste["film_bitti"]["mod_bitir"] is True
    assert "mod_baslat" not in liste["aksam"]
    assert "mod_bitir" not in liste["aksam"]


def test_get_bicimi_geri_yollanabilir_dosya_degismez(servis):
    port, dosya, _, _, _ = servis
    liste = _istek(port, "GET", "/rutinler")[1]
    for ad in ("film_modu", "film_bitti", "iyi_geceler"):
        kod, _ = _istek(port, "POST", "/rutinler/" + ad, liste[ad])
        assert kod == 200
    assert _dosya(dosya) == ILK


def test_eki_bilmeyen_istemcinin_kaydi_mod_eklerini_silmez(servis):
    port, dosya, _, _, m = servis
    kod, _ = _istek(port, "POST", "/rutinler/film_modu", {
        "baslik": "Film modu", "tetik": ["film modu"],
        "adimlar": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 3}]})
    assert kod == 200
    kayit_ = _dosya(dosya)["film_modu"]
    assert kayit_["mod_baslat"] == "film" and kayit_["mod_bitis"] == BITIS
    assert kayit_["surekli"] == ILK["film_modu"]["surekli"]
    _istek(port, "POST", "/rutin/film_modu")
    assert m.aktif() == "film"


def test_mod_ekleri_api_ile_eklenir_ve_null_ile_kaldirilir(servis):
    port, dosya, suruculer, _, m = servis
    govde = {"baslik": "Akşam", "tetik": [], "modda_da_kos": True,
             "adimlar": [{"cihaz": "iris", "eylem": "parlaklik",
                          "deger": 60}]}
    kod, yanit = _istek(port, "POST", "/rutinler/aksam", govde)
    assert kod == 200 and yanit["rutin"]["modda_da_kos"] is True
    assert _dosya(dosya)["aksam"]["modda_da_kos"] is True
    assert _dosya(dosya)["aksam"]["zaman"] == ILK["aksam"]["zaman"]

    kod, _ = _istek(port, "POST", "/rutinler/film_modu", dict(
        govde, baslik="Film modu", tetik=["film modu"], modda_da_kos=None,
        mod_baslat=None, mod_bitis=None, surekli=None))
    assert kod == 200
    assert set(_dosya(dosya)["film_modu"]) == {"baslik", "tetik", "eylemler",
                                               "kosul"}
    _istek(port, "POST", "/rutin/film_modu")
    assert m.aktif() is None                    # artik mod baslatmiyor


@pytest.mark.parametrize("ek", [
    {"mod_baslat": "Film Modu"},
    {"mod_baslat": "film", "mod_bitir": True},
    {"mod_en_cok_saat": 0},
    {"mod_bitis": {"adimlar": [{"cihaz": T, "eylem": "patla"}]}},
    {"surekli": [{"cihaz": T, "tur": "sinirli_otomatik", "ust_kademe": 4}]},
    {"surekli": [{"cihaz": "yok", "tur": "sinirli_otomatik"}]},
    {"mod_bitir": "evet"},
])
def test_bozuk_mod_eki_400_hicbir_sey_yazilmaz(servis, ek):
    port, dosya, _, _, _ = servis
    once = dosya.read_bytes()
    govde = dict({"baslik": "Deneme", "tetik": [],
                  "adimlar": [{"cihaz": "iris", "eylem": "kapat"}]}, **ek)
    for yol in ("/rutinler", "/rutinler/aksam"):
        kod, yanit = _istek(port, "POST", yol, govde)
        assert kod == 400 and yanit["hata"]
    assert dosya.read_bytes() == once


def test_surekli_kurali_yalniz_mod_ve_fan_hizi_olan_cihaza(servis):
    port, _, suruculer, _, _ = servis
    sunucu._SURUCULER["iris"] = SahteIsik()     # fan_hizi / mod yok
    kod, yanit = _istek(port, "POST", "/rutinler/film_modu", {
        "baslik": "Film modu", "tetik": ["film modu"],
        "adimlar": [{"cihaz": "iris", "eylem": "kapat"}],
        "surekli": [{"cihaz": "iris", "tur": "sinirli_otomatik"}]})
    assert kod == 400 and "fan" in yanit["hata"]


# --- calistir() ---

def test_calistir_mod_takibini_kurar_ve_baglar(monkeypatch, tmp_path):
    monkeypatch.delenv("EV_ZAMANLAYICI", raising=False)
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    gorulen = {}
    z = _calistir(monkeypatch, {}, evde=None, gorulen=gorulen)
    m = gorulen["mod"]
    assert isinstance(m, mod.ModTakibi) and z._mod is m
    assert m._rutinler_al() is sunucu._RUTINLER
    assert m._calistir is sunucu._rutin_ev
    assert m._cihaz_eylem is sunucu._cihaz_eylem
    assert m._izin() is False and gorulen["denetim"] == 1   # ev agi denetimi
    assert sunucu._MOD is None                  # kapanirken birakildi
    assert not (tmp_path / "durum").exists()    # mod yok: diske dokunulmadi


def test_calistir_zamanlayici_kapaliyken_de_mod_takibini_kurar(
        monkeypatch, tmp_path):
    monkeypatch.setenv("EV_ZAMANLAYICI", "0")
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    gorulen = {}
    assert _calistir(monkeypatch, ILK, gorulen=gorulen) is None
    assert isinstance(gorulen["mod"], mod.ModTakibi)
    assert sunucu._MOD is None


def test_calistir_bos_serviste_var_olan_mod_dosyasina_dokunmaz(
        monkeypatch, tmp_path):
    """Rutinsiz acilip kapanan servis (baska testler boyle kosar) suresi
    dolmus bir mod dosyasini okumaz, silmez."""
    klasor = tmp_path / "durum"
    klasor.mkdir()
    dosya = klasor / "mod.json"
    dosya.write_text(json.dumps({"surum": 1, "mod": {
        "ad": "film", "rutin": "film_modu", "basladi": 1, "bitis": 2}}))
    monkeypatch.delenv("EV_ZAMANLAYICI", raising=False)
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(klasor))
    monkeypatch.setattr(sunucu.zamanlayici, "ILK_BEKLEME_SN", 0)
    once = dosya.read_bytes()
    _calistir(monkeypatch, {})
    assert dosya.read_bytes() == once


# --- ornek film rutinleri (ev/rutinler.ornek.json) ---

@pytest.fixture()
def ornek(tmp_path, monkeypatch):
    """ev/cihazlar.ornek.json + ev/rutinler.ornek.json (yalniz okunur;
    duzenleme tmp'deki kopyaya), sahte cihazlar, sahte saatli mod takibi."""
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    cihazlar, _ = kayit.yukle(ornekler.CIHAZLAR, tmp_path / "yok.json",
                              ogrenilen_dosya=False)
    kopya = tmp_path / "rutinler.json"
    kopya.write_bytes(ornekler.RUTINLER.read_bytes())
    suruculer = {k: SahteCihaz(c, {}) for k, c in cihazlar.items()}
    sunucu.kur(cihazlar, {}, suruculer, rutin.yukle(kopya),
               saglik.SaglikTakibi(suruculer, cihazlar), rutin_dosyasi=kopya)
    saat = SahteSaat("2026-12-21 21:00")
    return suruculer, saat, _mod_kur(monkeypatch, tmp_path, saat), kopya


TS = "temizleyici_salon"
BITIRENLER = ("film_bitti", "iyi_geceler")


def test_ornek_film_modu(ornek):
    suruculer, saat, m, _ = ornek
    r = sunucu._RUTINLER["film_modu"]
    ayar, nedenler = rutin.mod_al(r)
    assert nedenler == []
    assert ayar == {
        "ad": "film", "en_cok_saat": 6,
        "bitis": {"eylemler": [{"cihaz": TS, "eylem": "mod",
                                "deger": "otomatik"}],
                  "kosul": {TS: "aciksa"}},
        "surekli": [{"cihaz": TS, "tur": "sinirli_otomatik", "ust_kademe": 1,
                     "kirli": 35, "temiz": 15}]}
    assert r["kosul"] == {TS: "aciksa"}
    # renkli lamba: once kisilir, sonra renk alir (tam parlak renk cakmasin)
    assert [(e["eylem"], e.get("deger")) for e in r["eylemler"]
            if e["cihaz"] == "renkli_lamba"] == [("parlaklik", 5),
                                                 ("renk", "#4030ff")]

    suruculer[TS].acik = True
    sonuc = sunucu._rutin_calistir("film_modu")
    assert sonuc["ozet"] == "film modu — tamam" and m.aktif() == "film"
    assert suruculer[TS].cagrilar == [("fan_hizi", 1)]
    assert suruculer["renkli_lamba"].cagrilar == [("parlaklik", 5),
                                                  ("renk", "#4030ff")]
    assert suruculer["tv"].cagrilar == [("uygulama", "Netflix")]
    assert suruculer["salon_avize"].cagrilar == [("kapat", None)]
    assert suruculer["lambader"].cagrilar == [("parlaklik", 10)]

    # sinirli otomatik: temiz -> uyku, kirli -> kademe 1, baska hicbir sey
    for pm, beklenen in [(8, ("mod", "uyku")), (25, None),
                         (60, ("fan_hizi", 1)), (20, None),
                         (12, ("mod", "uyku"))]:
        suruculer[TS].pm = pm
        suruculer[TS].cagrilar.clear()
        saat.git_sn(60)
        m.tik()
        assert suruculer[TS].cagrilar == ([beklenen] if beklenen else []), pm


def test_ornek_film_modu_kapali_temizleyiciye_dokunmaz(ornek):
    suruculer, saat, m, _ = ornek
    assert suruculer[TS].acik is False
    assert sunucu._rutin_calistir("film_modu")["ozet"] == "film modu — tamam"
    suruculer[TS].pm = 5
    for _ in range(3):
        saat.git_sn(60)
        m.tik()
    for bitiren in BITIRENLER:
        sunucu._rutin_calistir("film_modu")
        assert sunucu._rutin_calistir(bitiren)["ozet"].endswith("— tamam")
    assert suruculer[TS].cagrilar == []


@pytest.mark.parametrize("bitiren", BITIRENLER)
def test_ornek_rutinler_temizleyiciye_yalniz_film_modu_aktifken_dokunur(
        ornek, bitiren):
    suruculer, _, m, _ = ornek
    r = sunucu._RUTINLER[bitiren]
    assert rutin.mod_bitir_al(r) is True
    assert TS not in {e["cihaz"] for e in r["eylemler"]}
    suruculer[TS].acik, suruculer[TS].mod_ = True, "uyku"   # elle secilmis

    sonuc = sunucu._rutin_calistir(bitiren)     # film modu aktif degil
    assert suruculer[TS].cagrilar == [] and suruculer[TS].mod_ == "uyku"
    assert not any(a.get("mod_bitis") for a in sonuc["adimlar"])

    sunucu._rutin_calistir("film_modu")
    suruculer[TS].cagrilar.clear()
    sonuc = sunucu._rutin_calistir(bitiren)     # film modu aktif
    assert m.aktif() is None
    assert suruculer[TS].cagrilar == [("mod", "otomatik")]
    assert sonuc["adimlar"][-1]["mod_bitis"] is True
    assert sonuc["ozet"].endswith("— tamam")


def test_ornek_film_modu_suresi_dolunca_temizleyici_otomatige_doner(ornek):
    suruculer, saat, m, _ = ornek
    suruculer[TS].acik = True
    sunucu._rutin_calistir("film_modu")
    suruculer[TS].pm = 25
    saat.git_sn(6 * 3600)
    m.tik()
    assert m.aktif() is None
    assert suruculer[TS].cagrilar == [("fan_hizi", 1), ("mod", "otomatik")]


def test_ornek_zamanli_rutinler_film_modunda_bekler(ornek, tmp_path):
    suruculer, saat, m, _ = ornek
    saat.git("2026-12-21 23:00")
    z = _zamanlayici(tmp_path, saat, mod=m)
    z.tik()
    sunucu._rutin_calistir("film_modu")
    for s in suruculer.values():
        s.cagrilar.clear()
    suruculer["salon_avize"].acik = True        # film sirasinda biri yakti
    saat.git("2026-12-22 01:01")                # gece_kisma 01:00
    z.tik()
    assert all(s.cagrilar == [] for s in suruculer.values())
    for ad in ("aksam_isigi", "gece_kisma", "gunaydin"):
        assert not rutin.modda_da_kos(sunucu._RUTINLER[ad])
    saat.git("2026-12-22 02:00")
    sunucu._rutin_calistir("film_bitti")
    for s in suruculer.values():
        s.cagrilar.clear()
    z.tik()                                     # pencere 04:00'e dek: telafi
    assert suruculer["lambader"].cagrilar == [("parlaklik", 15)]
    assert suruculer["salon_avize"].cagrilar == [("kapat", None)]
    dokunulan = {k for k, s in suruculer.items() if s.cagrilar}
    assert dokunulan == {"lambader", "salon_avize"}


def test_ornek_film_rutinleri_denetimden_gecer(ornek):
    """Panelin yollayacagi bicimde yeniden kaydedilebilir, dosya degismez;
    ne ornek dosya ne kullanicinin ev/rutinler.json'u degisir."""
    _, _, _, kopya = ornek
    once = json.loads(kopya.read_text(encoding="utf-8"))
    ornek_once = ornekler.hal(ornekler.RUTINLER)
    kullanici_once = ornekler.hal(rutin.RUTIN_DOSYA)
    for ad in ("film_modu", "film_bitti", "iyi_geceler"):
        sunucu._rutin_guncelle(ad, sunucu._rutin_ozeti()[ad])
    assert json.loads(kopya.read_text(encoding="utf-8")) == once
    assert ornekler.hal(ornekler.RUTINLER) == ornek_once
    assert ornekler.hal(rutin.RUTIN_DOSYA) == kullanici_once


# --- gorunum: `ozel` cihaz (erisim duzeyleri) ---

@pytest.fixture()
def ozelli(tmp_path, monkeypatch):
    """Bir `ozel` cihaz (kamera) + ona modun bitis adimiyla dokunan rutin."""
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    cihazlar = dict(CIHAZLAR, kamera=dict(_cihaz("Kamera"), ozel=True))
    rutinler = {
        "gizli_film": dict(ILK["film_modu"], tetik=[], surekli=[], mod_bitis={
            "eylemler": [{"cihaz": T, "eylem": "mod", "deger": "otomatik"},
                         {"cihaz": "kamera", "eylem": "ac"}]},
            eylemler=[{"cihaz": "iris", "eylem": "parlaklik", "deger": 5}]),
        "iyi_geceler": ILK["iyi_geceler"],
        "sabah": {"baslik": "Sabah", "tetik": [],
                  "zaman": {"tur": "saat", "saat": "08:00"},
                  "eylemler": [{"cihaz": "kamera", "eylem": "kapat"}]},
    }
    suruculer = {"iris": SahteCihaz(), T: SahteCihaz(acik=True),
                 "kamera": SahteCihaz()}
    sunucu.kur(cihazlar, {}, suruculer, rutinler,
               saglik.SaglikTakibi(suruculer, cihazlar))
    saat = SahteSaat("2026-12-21 21:00")
    return suruculer, saat, _mod_kur(monkeypatch, tmp_path, saat)


def _gorunum(duzey):
    return sunucu._gorunum(getattr(sunucu.erisim_, duzey))


def test_modu_ozel_cihaza_dokunan_rutin_misafire_yok(ozelli):
    misafir = _gorunum("MISAFIR").rutinler
    assert "gizli_film" not in misafir and "sabah" not in misafir
    assert "iyi_geceler" in misafir
    assert "gizli_film" in _gorunum("YONETICI").rutinler
    r = sunucu._RUTINLER["gizli_film"]
    ozel = {"kamera": {}}
    assert sunucu._rutin_ozel_mu(r, ozel) is True
    assert sunucu._rutin_ozel_mu(dict(r, mod_bitis=None, surekli=[
        {"cihaz": "kamera", "tur": "sinirli_otomatik"}]), ozel) is True
    assert sunucu._rutin_ozel_mu(dict(r, mod_bitis=None), ozel) is False
    for bozuk in ("hepsi", 5, {"eylemler": 5}, {"eylemler": "kamera"}):
        assert sunucu._rutin_ozel_mu(dict(r, mod_bitis=bozuk, surekli=bozuk),
                                     ozel) is False


def test_misafir_modu_bitirince_bitis_adimlari_kosar_ozel_cihaz_sizmaz(ozelli):
    suruculer, _, m = ozelli
    sunucu._rutin_calistir("gizli_film", g=_gorunum("YONETICI"))
    assert m.aktif() == "film"
    suruculer["kamera"].patlar = None
    sonuc = sunucu._rutin_calistir("iyi_geceler", g=_gorunum("MISAFIR"))
    assert m.aktif() is None
    # evi eski haline getirmek modun isi: iki bitis adimi da kosar ...
    assert suruculer[T].cagrilar == [("mod", "otomatik")]
    assert suruculer["kamera"].cagrilar == [("ac", None)]
    # ... ama misafirin cevabinda ozel cihaz yok
    assert [a["cihaz"] for a in sonuc["adimlar"]] == ["iris", T]
    assert "amera" not in json.dumps(sonuc, ensure_ascii=False)


def test_misafire_ozel_cihazin_bitis_hatasi_da_soylenmez(ozelli):
    suruculer, _, m = ozelli
    sunucu._rutin_calistir("gizli_film", g=_gorunum("YONETICI"))

    def patla():
        raise OSError("kamera yok")
    suruculer["kamera"].ac = patla
    sonuc = sunucu._rutin_calistir("iyi_geceler", g=_gorunum("MISAFIR"))
    assert sonuc["ozet"] == "iyi geceler — tamam"
    assert "amera" not in json.dumps(sonuc, ensure_ascii=False)
    # yonetici ayni durumda hatayi duyar
    sunucu._rutin_calistir("gizli_film", g=_gorunum("YONETICI"))
    sonuc = sunucu._rutin_calistir("iyi_geceler", g=_gorunum("YONETICI"))
    assert sonuc["ozet"] == ("iyi geceler — tamam. Film modu kapanırken "
                             "Kamera'a ulaşamadım")


def test_servisin_kosturdugu_rutin_ozel_cihaza_dokunabilir(ozelli, tmp_path):
    suruculer, saat, m = ozelli
    saat.git("2026-12-22 08:00")
    z = _zamanlayici(tmp_path, saat, mod=m)
    z.tik()
    assert suruculer["kamera"].cagrilar == [("kapat", None)]
    # sure dolunca bitis adimlari da tam gorunumle kosar
    sunucu._rutin_calistir("gizli_film", g=_gorunum("YONETICI"))
    suruculer["kamera"].cagrilar.clear()
    saat.git_sn(6 * 3600)
    m.tik()
    assert suruculer["kamera"].cagrilar == [("ac", None)]
