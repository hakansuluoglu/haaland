"""Iki kapi birlikte: "evde degilim" kapisi (ev agi denetimi, ev/evagi.py)
ile cihaza gore erisim (ev/erisim.py).

Sira (Istek._isle): ev kapisi -> Host / Origin -> erisim duzeyi / kilit ->
gorunum -> yol. Bu dosya o sirayi ve kesisimi sabitler:
  - kesin evde degilken bu makine disindaki HER istemci — izinli cihaz da —
    ayni 403'u alir; kimse taninmaz (komsu tablosu okunmaz, ziyaret
    yazilmaz), kilit yaniti da verilmez;
  - bu makine evde degilken de yoneticidir;
  - ev kapisindan gecen ama yonetici olmayan tek istek (vekil basligi
    tasiyan yerel istek = misafir) icin `ozel` cihaz yine HIC yoktur:
    "evde degilim" (503) cevabi cihazin varligini ele vermez;
  - "bu makine" kuralinin ve karsi uc adresinin tek tanimi vardir.

Her sey sahte: ev disi durumu saglik takibinin `evde_degil` sorusu
degistirilerek canlandirilir (sunucunun sordugu tek yer)."""
import inspect
import json

import pytest

from ev import erisim, sunucu
from ev.tests.erisim_dunyasi import (BEN, KANARYALAR, TELEFON, TELEFON_MAC,
                                     YABANCI, Ev)
from ev.tests.test_sunucu_erisim_yollar import BILINMEYENLER, SONDALAR

REDDI = {"hata": "Ev ağında değilim; erişim kapalı"}
EVDE_DEGIL = "Ev ağında değilim; cihazlara ulaşamam"
VEKIL = {"X-Forwarded-For": "203.0.113.9"}    # yerel istek + vekil = misafir
UCU_BIRDEN = "lambayı televizyonu ve bebek kamerasını kapat"
# Ev disi karsilastirmasina eklenen sondalar: bulut + yerel + `ozel` karisik
# komutlar ("... atlandi" cumlesi yalniz karisik durumda kurulur).
EK_SONDALAR = [("POST", "/komut", UCU_BIRDEN, None),
               ("POST", "/komut", "gözcüyü ve televizyonu kapat", None),
               ("POST", "/komut", "lambayı ve televizyonu kapat", None)]


def _cik(ev, monkeypatch, disarida=True):
    """Bu bilgisayar KESIN ev aginda degil (ya da: eve dondu)."""
    monkeypatch.setattr(ev.takip, "evde_degil", lambda: disarida)


def _tv_bulutta(ev):
    """Televizyon bulut cihazi olsun (kaydinda adres yok): ev disinda da
    calisir; karisik rutin / komut yollari boylece denenir."""
    del ev.cihazlar["tv"]["adres"]


@pytest.fixture()
def ev(tmp_path, monkeypatch):
    kurulu = Ev(tmp_path, monkeypatch)
    yield kurulu
    kurulu.kapat()


@pytest.fixture()
def kilitli(tmp_path, monkeypatch):
    kurulu = Ev(tmp_path, monkeypatch, kilit=True)
    yield kurulu
    kurulu.kapat()


# --- ev kapisi erisim duzeyinden ONCE ---

YOLLAR = [("GET", "/"), ("GET", "/cihazlar"), ("GET", "/erisim"),
          ("GET", "/erisim/cihazlar"), ("GET", "/durum/lamba"),
          ("GET", "/durum/kamera"), ("GET", "/hic_yok"),
          ("POST", "/eylem/lamba/ac"), ("POST", "/eylem/kamera/ac"),
          ("POST", "/rutin/evden_cikis"), ("POST", "/komut"),
          ("POST", "/komut/dene"), ("POST", "/onar"), ("POST", "/erisim/izin")]


@pytest.mark.parametrize("es", [TELEFON, YABANCI])
def test_evde_degilken_izinli_cihaz_da_reddedilir_ve_kimse_taninmaz(
        ev, monkeypatch, es):
    assert ev.json("GET", "/erisim", es=TELEFON)[1]["duzey"] == "izinli"
    taninan = []
    asil = ev.erisim.tani
    monkeypatch.setattr(
        ev.erisim, "tani",
        lambda *a, **k: (taninan.append(a), asil(*a, **k))[1])
    _cik(ev, monkeypatch)
    for yontem, yol in YOLLAR:
        kod, yanit = ev.json(yontem, yol, "lambayı kapat"
                             if yol.startswith("/komut") else None, es=es)
        assert (kod, yanit) == (403, REDDI), (yontem, yol)   # `duzey` yok
    assert taninan == []                    # duzeye hic bakilmadi
    assert ev.suruculer["lamba"].cagrilar == []
    assert ev.ozel_cagrilar() == []
    # eve donunce: ev disindaki ziyaretler yazilmamis, izinli yine izinli
    _cik(ev, monkeypatch, disarida=False)
    gorulen = ev.json("GET", "/erisim/cihazlar")[1]["gorulen"]
    assert [c["son_adres"] for c in gorulen] == []
    assert ev.json("GET", "/erisim", es=TELEFON)[1]["duzey"] == "izinli"
    assert "kamera" in ev.json("GET", "/cihazlar", es=TELEFON)[1]


def test_evde_degilken_kilit_yaniti_degil_ev_kapisi_yaniti(kilitli,
                                                          monkeypatch):
    assert kilitli.json("GET", "/cihazlar", es=YABANCI)[1] == {
        "hata": sunucu.KILIT_MESAJI, "duzey": "misafir"}
    _cik(kilitli, monkeypatch)
    for yontem, yol in YOLLAR:
        for es in (YABANCI, TELEFON):
            kod, metin, _ = kilitli.ham(yontem, yol, es=es)
            assert (kod, json.loads(metin)) == (403, REDDI), (yontem, yol)
    assert sunucu.KILIT_SAYFASI not in kilitli.ham("GET", "/", es=YABANCI)[1]


def test_evde_degilken_bu_makine_yoneticidir(ev, monkeypatch):
    _cik(ev, monkeypatch)
    for es in (None, BEN):      # loopback / bu makinenin kendi ag adresi
        assert ev.json("GET", "/erisim", es=es) == (
            200, {"duzey": "yonetici", "ad": None, "kilit": False})
        assert "kamera" in ev.json("GET", "/cihazlar", es=es)[1]
        assert ev.ham("GET", "/", es=es)[0] == 200
    # izin listesi ev disinda da bu makineden yonetilir
    kod, liste = ev.json("GET", "/erisim/cihazlar")
    assert kod == 200 and [c["ad"] for c in liste["izinli"]] == [
        "Deniz telefon"]
    assert ev.json("POST", "/erisim/kaldir", {"mac": TELEFON_MAC})[0] == 200
    # gordugu yerel cihaza komut gitmez (onun icin 503: var, ulasilamiyor)
    assert ev.json("GET", "/durum/kamera") == (503, {"hata": EVDE_DEGIL})
    assert ev.json("POST", "/eylem/kamera/ac") == (503, {"hata": EVDE_DEGIL})
    assert ev.ozel_cagrilar() == []


# --- ev kapisindan gecen misafir: `ozel` cihaz 503 ile ele verilmez ---

def test_evde_degilken_vekilli_yerel_istek_misafirdir_ozel_cihaz_yoktur(
        ev, monkeypatch):
    _cik(ev, monkeypatch)
    assert ev.json("GET", "/erisim", basliklar=VEKIL) == (
        200, {"duzey": "misafir"})
    # gorunen yerel cihaz: "evde degilim"
    assert ev.json("GET", "/durum/lamba", basliklar=VEKIL) == (
        503, {"hata": EVDE_DEGIL})
    assert ev.json("POST", "/eylem/lamba/ac", basliklar=VEKIL) == (
        503, {"hata": EVDE_DEGIL})
    # `ozel` cihaz: hic var olmamis kimlikle AYNI 404 (503 degil)
    for kimlik in ("kamera", "kasa"):
        assert ev.json("GET", "/durum/" + kimlik, basliklar=VEKIL) == (
            404, {"hata": "bilinmeyen cihaz"})
        assert ev.json("GET", "/durum/" + kimlik, basliklar=VEKIL) == (
            ev.json("GET", "/durum/hic_yok", basliklar=VEKIL))
        kod, yanit = ev.json("POST", "/eylem/%s/ac" % kimlik, basliklar=VEKIL)
        assert (kod, yanit) == (404, {"hata": "bilinmeyen cihaz: " + kimlik})
    assert ev.json("POST", "/rutin/evden_cikis", basliklar=VEKIL) == (
        404, {"hata": "bilinmeyen rutin: evden_cikis"})
    assert ev.json("POST", "/komut", "bebek kamerasını kapat",
                   basliklar=VEKIL) == (404, {"hata": "eslesme yok"})
    assert ev.json("GET", "/erisim/cihazlar", basliklar=VEKIL)[0] == 404
    assert ev.suruculer["lamba"].cagrilar == []
    assert ev.ozel_cagrilar() == []


def test_evde_degilken_atlanan_ozel_cihazin_adi_yalniz_gorene_soylenir(
        ev, monkeypatch):
    _tv_bulutta(ev)
    kod, yanit = ev.json("POST", "/rutinler", {
        "baslik": "Karisik", "tetik": ["karışık kip"],
        "adimlar": [{"cihaz": "tv", "eylem": "ac"},
                    {"cihaz": "kamera", "eylem": "ac"}]})
    assert (kod, yanit["kimlik"]) == (201, "karisik")
    _cik(ev, monkeypatch)

    # yonetici: bulut adimi kosar, yerel `ozel` adim GERCEK adiyla atlanir
    kod, yanit = ev.json("POST", "/rutin/karisik")
    assert kod == 200
    tv, kamera = yanit["adimlar"]
    assert (tv["tamam"], "atlandi" in tv) == (True, False)
    assert kamera == {"cihaz": "kamera", "ad": "Bebek kamerası",
                      "eylem": "ac", "deger": None, "tamam": False,
                      "hata": EVDE_DEGIL, "atlandi": True}
    assert yanit["ozet"].endswith(
        "Ev ağında değilim; Bebek kamerası atlandı")
    assert ev.suruculer["tv"].cagrilar == [("ac", None)]
    assert ev.json("POST", "/komut", "karışık kip")[1]["cevap"] == (
        yanit["ozet"])
    kod, yanit = ev.json("POST", "/komut", UCU_BIRDEN)
    assert kod == 200 and yanit["cevap"] == (
        "tamam. Ev ağında değilim; Bebek kamerası ve Lamba atlandı")
    assert ev.json("POST", "/komut", "bebek kamerasını kapat") == (
        200, {"cevap": EVDE_DEGIL})
    assert ev.ozel_cagrilar() == []         # kameraya hicbir sey gitmedi

    # ev kapisindan gecen misafir: ayni sozler, kamera hic anilmaz
    assert ev.json("POST", "/rutin/karisik", basliklar=VEKIL) == (
        404, {"hata": "bilinmeyen rutin: karisik"})
    assert ev.json("POST", "/komut", "karışık kip",
                   basliklar=VEKIL) == (404, {"hata": "eslesme yok"})
    kod, yanit = ev.json("POST", "/komut", UCU_BIRDEN, basliklar=VEKIL)
    assert (kod, yanit) == (
        200, {"cevap": "tamam. Ev ağında değilim; Lamba atlandı"})
    assert ev.ozel_cagrilar() == []


def _sondala_disarida(tmp_path, monkeypatch, ozelli):
    """test_sunucu_erisim_yollar'in sondalari; bu kez ev DISINDA ve ev
    kapisindan gecebilen tek misafirle (vekil baslikli yerel istek)."""
    ev = Ev(tmp_path, monkeypatch, ozelli=ozelli)
    _tv_bulutta(ev)
    _cik(ev, monkeypatch)
    sonuclar = []
    try:
        istekler = [(yontem, yol, govde, basliklar)
                    for (yontem, _), liste in SONDALAR.items()
                    for yol, govde, basliklar in liste] + BILINMEYENLER
        istekler += EK_SONDALAR
        okumalar = [i for i in istekler if i[0] == "GET"]
        yazmalar = [i for i in istekler if i[0] == "POST"]
        for yontem, yol, govde, basliklar in okumalar + yazmalar + okumalar:
            kod, metin, _ = ev.ham(yontem, yol, govde,
                                   basliklar=dict(basliklar or {}, **VEKIL))
            sonuclar.append((yontem, yol, govde, kod, metin))
        return sonuclar, ev.ozel_cagrilar()
    finally:
        ev.kapat()


def test_ev_disinda_da_misafire_ozel_cihazli_ev_ozel_cihazsiz_evle_ayni(
        tmp_path, monkeypatch):
    """A/B karsilastirmasi "evde degilim" yollarinda (503, "atlandı"
    cumlesi, atlanan rutin adimi): bu yollara misafir yalniz bu durumda
    ulasir; evdeki karsilastirma onlari hic gormez."""
    a, _ = _sondala_disarida(tmp_path / "a", monkeypatch, ozelli=False)
    b, ozel_cagrilar = _sondala_disarida(tmp_path / "b", monkeypatch,
                                         ozelli=True)
    assert len(a) == len(b) > 80
    for (yontem, yol, govde, kod_a, metin_a), (_, _, _, kod_b, metin_b) in (
            zip(a, b)):
        neresi = "%s %s %r" % (yontem, yol, govde)
        assert (kod_b, metin_b) == (kod_a, metin_a), neresi
        for kanarya in KANARYALAR:
            assert kanarya not in metin_b, (neresi, kanarya)
    assert ozel_cagrilar == []
    # karsilastirma gercekten ev disi yollardan gecti mi
    kodlar = {(yontem, yol): kod for yontem, yol, _, kod, _ in b}
    assert kodlar[("GET", "/durum/lamba")] == 503
    assert kodlar[("GET", "/durum/kamera")] == 404
    assert kodlar[("POST", "/eylem/kamera/ac")] == 404
    metinler = [metin for _, _, _, _, metin in b]
    assert any("Lamba atlandı" in metin for metin in metinler)
    assert any('"atlandi": true' in metin for metin in metinler)
    assert not any(REDDI["hata"] in metin for metin in metinler)


# --- tek tanim, tek dikis ---

def test_bu_makine_kuralinin_tek_tanimi_erisimdedir(monkeypatch):
    """sunucu.bu_makine (ev kapisi) ile "yonetici" duzeyi AYNI isleve
    bakar: kural bir yerde degisirse ikisi birlikte degisir."""
    sorulan = []
    monkeypatch.setattr(
        erisim, "yerel_mi",
        lambda es, yerel=None: (sorulan.append((es, yerel)), True)[1])
    assert sunucu.bu_makine(YABANCI, BEN) is True
    assert sunucu.bu_makine(YABANCI) is True
    kim = erisim.Erisim(tablo_oku=dict).tani(YABANCI, BEN)
    assert kim.duzey == "yonetici"
    assert sorulan == [(YABANCI, BEN), (YABANCI, None), (YABANCI, BEN)]


def test_karsi_uc_adresi_tek_yerden_okunur():
    """Istek sinifinda soket adresi yalniz _istemci (karsi uc) ve _uclar
    (bizdeki uc) icinde okunur; ev kapisi da duzey de _uclar'dan gecer."""
    kaynak = inspect.getsource(sunucu.Istek)
    assert kaynak.count("self.client_address") == 1
    assert kaynak.count("getsockname") == 1
    for ad in ("_istemci", "_uclar", "_bu_makineden", "_ev_kapisi"):
        assert kaynak.count("def %s(" % ad) == 1
    assert "self.client_address" in inspect.getsource(sunucu.Istek._istemci)
    assert "self._istemci()" in inspect.getsource(sunucu.Istek._uclar)
    assert "self._uclar()" in inspect.getsource(sunucu.Istek._bu_makineden)
    assert "self._uclar()" in inspect.getsource(sunucu.Istek._kimlik)
    assert "headers" not in (inspect.getsource(sunucu.Istek._istemci)
                             + inspect.getsource(sunucu.Istek._uclar)
                             + inspect.getsource(sunucu.Istek._bu_makineden)
                             + inspect.getsource(sunucu.Istek._ev_kapisi))


@pytest.mark.parametrize("istemci, evde, disarida", [
    (TELEFON, "izinli", 403), (YABANCI, "misafir", 403)])
def test_istemci_dikisi_iki_kapiyi_birden_surer(ev, monkeypatch, istemci,
                                                evde, disarida):
    """Onarim testlerinin kullandigi dikis (Istek._istemci degistirilir):
    hem ev kapisi hem erisim duzeyi ayni adresi gorur."""
    monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: istemci)
    assert ev.json("GET", "/erisim")[1]["duzey"] == evde
    assert ("kamera" in ev.json("GET", "/cihazlar")[1]) == (evde == "izinli")
    _cik(ev, monkeypatch)
    assert ev.json("GET", "/erisim") == (disarida, REDDI)


def test_bizdeki_uc_okunamazsa_yalniz_loopback_bu_makinedir():
    class Soket:
        def getsockname(self):
            raise OSError("soket kapandi")

    class Sahte:
        connection = Soket()
        _istemci = sunucu.Istek._istemci
        _uclar = sunucu.Istek._uclar

        def __init__(self, es):
            self.client_address = (es, 51234)

    assert sunucu.Istek._uclar(Sahte(BEN)) == (BEN, None)
    assert sunucu.Istek._bu_makineden(Sahte(BEN)) is False
    assert sunucu.Istek._bu_makineden(Sahte("127.0.0.1")) is True
    assert erisim.yerel_mi(BEN) is False and erisim.yerel_mi("::1") is True
