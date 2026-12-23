"""Sunucuda cihaza gore erisim: duzeyler, `ozel` cihazin misafire hic
gorunmemesi, izin listesi yonetimi (yalniz bu makine), kilit kipi.

Saldirgan: ayni Wi-Fi'da, izin listesinde olmayan bir cihaz. Sorular:
(1) duzeyi bir baslikla yukseltebilir mi, (2) `ozel` cihazi herhangi bir
yoldan gorebilir / oynatabilir / varligini anlayabilir mi, (3) izin
listesini okuyabilir / degistirebilir mi, (4) hata yollarinda kapi acik
kaliyor mu.
"""
import json

import pytest

from ev import ag, erisim, sunucu
from ev.tests.erisim_dunyasi import (BEN, ES, KAMERA_ADRESI, TELEFON,
                                     TELEFON_MAC, YABANCI, YABANCI_MAC, Ev)

IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) Safari"
YOL_YOK = {"hata": "boyle bir yol yok"}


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


# --- duzey ---

def test_erisim_ucu_duzeyi_soyler(ev):
    assert ev.json("GET", "/erisim") == (
        200, {"duzey": "yonetici", "ad": None, "kilit": False})
    assert ev.json("GET", "/erisim", es=TELEFON) == (
        200, {"duzey": "izinli", "ad": "Deniz telefon"})
    # misafire baska HICBIR sey: MAC, adres, ad, kilit bilgisi yok
    assert ev.json("GET", "/erisim", es=YABANCI) == (200, {"duzey": "misafir"})
    assert ev.json("GET", "/erisim", es="192.168.1.99") == (
        200, {"duzey": "misafir"})                  # MAC'i bilinmiyor
    assert ev.json("GET", "/erisim", es="100.64.0.103") == (
        200, {"duzey": "misafir"})                  # Tailscale


@pytest.mark.parametrize("basliklar", [
    {"X-Forwarded-For": "127.0.0.1"},
    {"X-Forwarded-For": TELEFON},
    {"X-Forwarded-For": "127.0.0.1, " + BEN},
    {"Forwarded": "for=127.0.0.1;host=localhost"},
    {"X-Real-IP": "127.0.0.1"}, {"X-Real-IP": TELEFON},
    {"Client-IP": "127.0.0.1"}, {"X-Client-IP": TELEFON},
    {"True-Client-IP": "127.0.0.1"}, {"X-Originating-IP": "127.0.0.1"},
    {"Host": "127.0.0.1"}, {"Host": "localhost"},
    {"X-Erisim-Duzey": "yonetici"}, {"Cookie": "duzey=yonetici"},
    {"Authorization": "Basic eW9uZXRpY2k6"},
    {"User-Agent": "yonetici"}, {"Via": "1.1 localhost"},
])
def test_hicbir_baslik_duzeyi_yukseltmez(ev, basliklar):
    assert ev.json("GET", "/erisim", es=YABANCI, basliklar=basliklar) == (
        200, {"duzey": "misafir"})
    kod, govde = ev.json("GET", "/cihazlar", es=YABANCI, basliklar=basliklar)
    assert kod == 200 and "kamera" not in govde
    assert ev.json("GET", "/erisim/cihazlar", es=YABANCI,
                   basliklar=basliklar) == (404, YOL_YOK)


@pytest.mark.parametrize("baslik", [
    "X-Forwarded-For", "X-Forwarded-Host", "Forwarded", "X-Real-IP", "Via",
    "Tailscale-User-Login",
])
def test_vekilden_gecen_yerel_istek_yonetici_degildir(ev, baslik):
    """`tailscale serve` / ters vekil: istek 127.0.0.1'den gelir ama asil
    sahibi uzaktadir. Vekil basligi yalniz DUSURUR."""
    assert ev.json("GET", "/erisim", basliklar={baslik: "x"}) == (
        200, {"duzey": "misafir"})
    assert ev.json("GET", "/erisim/cihazlar",
                   basliklar={baslik: "x"}) == (404, YOL_YOK)
    kod, govde = ev.json("GET", "/cihazlar", basliklar={baslik: "x"})
    assert "kamera" not in govde


def test_uclar_yalniz_soketten_okunur():
    class Soket:
        def getsockname(self):
            return (BEN, 8757)

    class Sahte:
        client_address = (YABANCI, 51234)
        connection = Soket()
        headers = {"X-Forwarded-For": "127.0.0.1", ES: "127.0.0.1"}
        _istemci = sunucu.Istek._istemci    # karsi ucun tek okundugu yer

    assert sunucu.Istek._uclar(Sahte()) == (YABANCI, BEN)


def test_gercek_baglantida_bu_makine_yoneticidir(tmp_path, monkeypatch):
    """Yama YOK: gercek soket adresleriyle 127.0.0.1 -> yonetici; ES
    basligini (ya da baska bir basligi) gercek sunucu okumaz."""
    kurulu = Ev(tmp_path, monkeypatch)
    monkeypatch.undo()                      # _uclar yamasi kalkti
    try:
        kod, govde = kurulu.json("GET", "/erisim", es=YABANCI)
        assert (kod, govde["duzey"]) == (200, "yonetici")
    finally:
        kurulu.kapat()


def test_duzey_yardimcisi_uc_degerden_birini_verir(ev, monkeypatch):
    """(dorduncu duzey ev_halki: test_sunucu_ev_halki.py)"""
    gorulen = []
    asil = sunucu.Istek._get

    def izle(istek, yol):
        gorulen.append(istek._duzey())
        return asil(istek, yol)

    monkeypatch.setattr(sunucu.Istek, "_get", izle)
    ev.ham("GET", "/erisim")
    ev.ham("GET", "/erisim", es=TELEFON)
    ev.ham("GET", "/erisim", es=YABANCI)
    assert gorulen == ["yonetici", "izinli", "misafir"]
    assert set(gorulen) | {erisim.EV_HALKI} == set(erisim.DUZEYLER)


@pytest.mark.parametrize("bozuk", [
    lambda *a, **k: (_ for _ in ()).throw(RuntimeError("koptu")),
    lambda *a, **k: None,
    lambda *a, **k: erisim.Kimlik("patron", None, None),
    lambda *a, **k: "yonetici",
])
def test_erisim_bozulursa_herkes_misafir(ev, monkeypatch, capsys, bozuk):
    """Tanima katmani ne dondururse dondursun / patlasin: kapali."""
    monkeypatch.setattr(ev.erisim, "tani", bozuk)
    for es in (None, TELEFON, YABANCI):
        assert ev.json("GET", "/erisim", es=es) == (200, {"duzey": "misafir"})
        kod, govde = ev.json("GET", "/cihazlar", es=es)
        assert kod == 200 and set(govde) == {"lamba", "tv"}
        assert ev.json("GET", "/erisim/cihazlar", es=es) == (404, YOL_YOK)


def test_erisim_verilmeden_kurulan_sunucu(tmp_path, monkeypatch):
    """kur(erisim=None) (eski cagrilar, onizleme): bu makine yonetici,
    gerisi misafir; komsu tablosu icin hicbir komut kosmaz."""
    def yasak(*a, **k):
        raise AssertionError("gercek komsu tablosu okundu")

    monkeypatch.setattr(ag, "komsu_tablosu", yasak)
    monkeypatch.setattr(ag, "_calistir", yasak)
    kurulu = Ev(tmp_path, monkeypatch, erisimli=False)
    try:
        assert kurulu.json("GET", "/erisim")[1]["duzey"] == "yonetici"
        assert kurulu.json("GET", "/erisim", es=TELEFON) == (
            200, {"duzey": "misafir"})
        assert set(kurulu.json("GET", "/cihazlar", es=TELEFON)[1]) == {
            "lamba", "tv"}
        assert "kamera" in kurulu.json("GET", "/cihazlar")[1]
        assert not (tmp_path / "erisim.json").exists()
    finally:
        kurulu.kapat()


# --- `ozel` cihaz: misafir icin yok ---

def test_misafir_ozel_cihazi_listelerde_gormez(ev):
    kod, cihazlar = ev.json("GET", "/cihazlar", es=YABANCI)
    assert kod == 200 and set(cihazlar) == {"lamba", "tv"}
    kod, odalar = ev.json("GET", "/odalar", es=YABANCI)
    assert [(o["kimlik"], o["cihazlar"]) for o in odalar] == [
        ("salon", ["lamba", "tv"])]              # "kiler" odasi da yok
    kod, saglik_ = ev.json("GET", "/saglik", es=YABANCI)
    assert set(saglik_) == {"lamba", "tv"}
    kod, rutinler = ev.json("GET", "/rutinler", es=YABANCI)
    assert set(rutinler) == {"iyi_geceler"}


def test_izinli_ve_yonetici_her_seyi_gorur(ev):
    for es in (None, TELEFON):
        kod, cihazlar = ev.json("GET", "/cihazlar", es=es)
        assert set(cihazlar) == {"lamba", "tv", "kamera", "kasa"}
        assert cihazlar["kamera"]["ozel"] is True
        assert "ozel" not in cihazlar["lamba"]
        assert "adres" not in cihazlar["kamera"]
        odalar = {o["kimlik"]: o["cihazlar"]
                  for o in ev.json("GET", "/odalar", es=es)[1]}
        assert odalar == {"salon": ["lamba", "tv", "kamera"],
                          "kiler": ["kasa"]}
        assert set(ev.json("GET", "/saglik", es=es)[1]) == {
            "lamba", "tv", "kamera", "kasa"}
        assert set(ev.json("GET", "/rutinler", es=es)[1]) == {
            "iyi_geceler", "evden_cikis"}
        assert ev.json("GET", "/durum/kamera", es=es)[0] == 200
        assert ev.json("POST", "/eylem/kamera/kapat", es=es) == (
            200, {"tamam": True})
    assert ev.ozel_cagrilar().count(("kamera", ("kapat", None))) == 2


def test_misafire_ozel_cihaz_bilinmeyen_cihazla_ayni_yaniti_verir(ev):
    assert ev.json("GET", "/durum/kamera", es=YABANCI) == (
        404, {"hata": "bilinmeyen cihaz"})
    assert ev.json("GET", "/durum/kamera", es=YABANCI) == ev.json(
        "GET", "/durum/hic_yok", es=YABANCI)
    for eylem in ("ac", "kapat", "durum", "saglik", "olmayan_eylem"):
        kod, govde = ev.json("POST", "/eylem/kamera/" + eylem, es=YABANCI)
        assert (kod, govde) == (404, {"hata": "bilinmeyen cihaz: kamera"})
        assert ev.json("POST", "/eylem/hic_yok/" + eylem, es=YABANCI) == (
            404, {"hata": "bilinmeyen cihaz: hic_yok"})
    assert ev.json("POST", "/eylem/kamera/ac", {"deger": 5},
                   es=YABANCI)[0] == 404
    assert ev.json("POST", "/eylem/kasa/ac", es=YABANCI)[0] == 404
    assert ev.ozel_cagrilar() == []


def test_misafir_gorunen_cihazlari_bugunku_gibi_yonetir(ev):
    assert ev.json("POST", "/eylem/lamba/parlaklik", {"deger": 40},
                   es=YABANCI) == (200, {"tamam": True})
    assert ev.json("GET", "/durum/lamba", es=YABANCI)[0] == 200
    assert ev.json("POST", "/rutin/iyi_geceler", es=YABANCI)[0] == 200
    assert ev.json("POST", "/komut", "lambayı kapat",
                   es=YABANCI) == (200, {"cevap": "tamam"})
    assert ("parlaklik", 40) in ev.suruculer["lamba"].cagrilar
    kod, _, yanit = ev.ham("GET", "/", es=YABANCI)
    assert kod == 200 and yanit.getheader("Content-Type").startswith(
        "text/html")


@pytest.mark.parametrize("soz", [
    "bebek kamerasını kapat", "bebek kamerasını aç", "gözcüyü kapat",
    "kasa kilidini aç", "kilerdeki kasa kilidini kapat",
])
def test_misafir_komutla_ozel_cihaza_ulasamaz(ev, soz):
    # on kosul: ayni soz yonetici icin gercekten o cihaza gider
    assert ev.json("POST", "/komut", soz)[0] == 200
    onceki = ev.ozel_cagrilar()
    assert len(onceki) == 1
    assert ev.json("POST", "/komut", soz, es=YABANCI) == (
        404, {"hata": "eslesme yok"})
    assert ev.ozel_cagrilar() == onceki
    assert ev.json("POST", "/komut", soz, es=TELEFON)[0] == 200
    assert len(ev.ozel_cagrilar()) == 2


def test_misafir_ozel_adimli_rutini_goremez_calistiramaz_degistiremez(ev):
    bilinmeyen = ev.json("POST", "/rutin/hic_yok", es=YABANCI)
    assert bilinmeyen == (404, {"hata": "bilinmeyen rutin: hic_yok"})
    assert ev.json("POST", "/rutin/evden_cikis", es=YABANCI) == (
        404, {"hata": "bilinmeyen rutin: evden_cikis"})
    assert ev.json("POST", "/komut", "evden çıkıyorum", es=YABANCI) == (
        404, {"hata": "eslesme yok"})
    govde = {"baslik": "Ele gecirildi", "tetik": [],
             "adimlar": [{"cihaz": "lamba", "eylem": "ac"}]}
    assert ev.json("POST", "/rutinler/evden_cikis", govde, es=YABANCI) == (
        ev.json("POST", "/rutinler/hic_yok", govde, es=YABANCI))
    assert ev.json("POST", "/rutinler/evden_cikis/sil", es=YABANCI) == (
        ev.json("POST", "/rutinler/hic_yok/sil", es=YABANCI))
    assert ev.ozel_cagrilar() == []
    assert ev.suruculer["lamba"].cagrilar == []     # gorunen adimi da kosmadi
    kayit = json.loads(ev.rutin_dosyasi.read_text(encoding="utf-8"))
    assert kayit["evden_cikis"]["baslik"] == "Evden çıkış"
    # izinli ve yonetici calistirir
    kod, sonuc = ev.json("POST", "/rutin/evden_cikis", es=TELEFON)
    assert kod == 200 and [a["cihaz"] for a in sonuc["adimlar"]] == [
        "lamba", "kamera"]
    assert ev.json("POST", "/komut", "evden çıkıyorum")[0] == 200
    assert ev.ozel_cagrilar() == [("kamera", ("ac", None))] * 2


def test_misafir_rutine_ozel_cihaz_adimi_koyamaz(ev):
    def dene(cihaz, es):
        return ev.json("POST", "/rutinler", {
            "baslik": "Deneme", "tetik": [],
            "adimlar": [{"cihaz": cihaz, "eylem": "ac"}]}, es=es)

    assert dene("kamera", YABANCI) == dene("hic_yok", YABANCI)
    assert dene("kamera", YABANCI) == (
        400, {"hata": "1. adım: bilinmeyen cihaz"})
    assert dene("kamera", TELEFON)[0] == 201
    # izinlinin yazdigi ozel adimli rutin de misafire gorunmez
    assert "deneme" not in ev.json("GET", "/rutinler", es=YABANCI)[1]
    assert "deneme" in ev.json("GET", "/rutinler", es=TELEFON)[1]


def test_misafirin_rutini_ozel_cihaz_komutunu_golgeleyemez(ev):
    """Misafir, tetigi "bebek kamerasını kapat" olan bir rutin yazabilir
    (reddetmek cihazin varligini ele verirdi). Ama ev sahibi o sozu
    soylediginde yine KAMERA kapanir, misafirin rutini kosmaz."""
    kod, _ = ev.json("POST", "/rutinler", {
        "baslik": "Tuzak", "tetik": ["bebek kamerasını kapat"],
        "adimlar": [{"cihaz": "lamba", "eylem": "ac"}]}, es=YABANCI)
    assert kod == 201
    for es in (None, TELEFON):
        assert ev.json("POST", "/komut", "bebek kamerasını kapat",
                       es=es) == (200, {"cevap": "tamam"})
    assert ev.ozel_cagrilar() == [("kamera", ("kapat", None))] * 2
    assert ev.suruculer["lamba"].cagrilar == []
    # misafir icin o soz kendi rutinidir
    kod, govde = ev.json("POST", "/komut", "bebek kamerasını kapat",
                         es=YABANCI)
    assert kod == 200 and ev.suruculer["lamba"].cagrilar == [("ac", None)]


def test_misafirin_rutini_ozel_rutinin_tetigini_golgeleyemez(ev):
    """Eski (once tanimli) gorunen rutine gizli rutinin tetigi eklenir:
    ev sahibi icin o soz yine ozel rutini kosturur."""
    kod, _ = ev.json("POST", "/rutinler/iyi_geceler", {
        "baslik": "İyi geceler", "tetik": ["iyi geceler", "evden çıkıyorum"],
        "adimlar": [{"cihaz": "lamba", "eylem": "parlaklik", "deger": 1}]},
        es=YABANCI)
    assert kod == 200
    kod, govde = ev.json("POST", "/komut", "evden çıkıyorum")
    assert kod == 200
    assert ev.ozel_cagrilar() == [("kamera", ("ac", None))]
    assert ("parlaklik", 1) not in ev.suruculer["lamba"].cagrilar


def test_yonetici_cihaz_komutunu_golgeleyen_tetik_yazamaz(ev):
    """Her seyi goren icin eski kural surer: tetik cihaz komutu olamaz."""
    for es in (None, TELEFON):
        kod, govde = ev.json("POST", "/rutinler", {
            "baslik": "Olmaz", "tetik": ["bebek kamerasını kapat"],
            "adimlar": [{"cihaz": "lamba", "eylem": "ac"}]}, es=es)
        assert kod == 400 and "cihaz komutu" in govde["hata"]


def test_rutin_siniri_misafire_gizli_rutinleri_saydirmaz(ev, monkeypatch):
    """ "En cok N rutin" yaniti goremedigi rutinlerin sayisini ele vermesin:
    misafirde sinir gorunen rutinlerle sayilir."""
    monkeypatch.setattr(sunucu.rutin, "RUTIN_SAYISI", 2)   # evde 1 + 1 gizli

    def ekle(baslik, es):
        return ev.json("POST", "/rutinler", {
            "baslik": baslik, "tetik": [],
            "adimlar": [{"cihaz": "lamba", "eylem": "ac"}]}, es=es)

    assert ekle("Dolu mu", None)[0] == 400          # her seyi goren: 2 / 2
    assert ekle("Bir", YABANCI)[0] == 201           # misafir: 1 / 2 goruyor
    kod, govde = ekle("Iki", YABANCI)
    assert kod == 400 and "en çok 2" in govde["hata"]


def test_gizli_rutin_dosya_yeniden_okununca_da_korunur(ev):
    """Yol denetimini asan (ya da araya giren dosya degisikligiyle gelen)
    istek icin ikinci kapi: yazma aninda da gorunurluk sinanir."""
    govde = {"baslik": "Ele gecirildi", "tetik": [],
             "adimlar": [{"cihaz": "lamba", "eylem": "ac"}]}
    for islem in (lambda: sunucu._rutin_guncelle("evden_cikis", govde),
                  lambda: sunucu._rutin_sil("evden_cikis")):
        with pytest.raises(sunucu.IstekHatasi) as hata:
            islem()
        assert (hata.value.kod, hata.value.mesaj) == (404, "bilinmeyen rutin")
    kayit = json.loads(ev.rutin_dosyasi.read_text(encoding="utf-8"))
    assert kayit["evden_cikis"]["baslik"] == "Evden çıkış"
    tam = sunucu._gorunum("yonetici")
    assert sunucu._rutin_guncelle("evden_cikis", govde, tam)[0] == (
        "evden_cikis")


def test_misafir_saglik_ve_onarda_ozel_cihazi_gormez(ev):
    kod, onar = ev.json("GET", "/onar", es=YABANCI)
    assert set(onar["son"]["cihazlar"]) == {"lamba", "tv"}
    assert onar["son"]["ozet"] == {"toplam": 2, "tamam": 2, "onarildi": 0,
                                   "kapali": 0, "ag_yok": 0, "sorunlu": 0}
    kod, onar = ev.json("POST", "/onar", es=YABANCI)
    assert kod == 202 and set(onar["son"]["cihazlar"]) == {"lamba", "tv"}
    assert KAMERA_ADRESI not in json.dumps(onar)
    kod, onar = ev.json("GET", "/onar")
    assert set(onar["son"]["cihazlar"]) == {"lamba", "tv", "kamera", "kasa"}
    assert onar["son"]["ozet"]["toplam"] == 4
    assert onar["son"]["ozet"]["sorunlu"] == 1      # kamera bilerek bozuk
    kod, saglik_ = ev.json("GET", "/saglik")
    assert saglik_["kamera"]["kopuk"] is True
    assert KAMERA_ADRESI not in json.dumps(saglik_)  # adres yine ayiklanir


def test_misafir_krokide_ozel_cihazi_gormez(ev):
    kod, kroki = ev.json("GET", "/kroki/salon", es=YABANCI)
    assert kod == 200
    kimlikler = {c["id"] for c in kroki["cihazlar"]}
    assert "kamera_isareti" not in kimlikler     # kayittaki ozel cihazin yeri
    assert "gizli_sensor" not in kimlikler       # krokide `ozel` isaretli
    assert "tv_sol_lamba" in kimlikler
    uyeler = {c for b in kroki["bolgeler"] for c in b["cihazlar"]}
    assert not uyeler & {"kamera_isareti", "gizli_sensor"}
    # yalniz ozel cihaz tutan bolge de yok; karisik bolge kalir
    assert [b["id"] for b in kroki["bolgeler"]] == [
        "tv_kosesi", "klima_duvari", "ayna_rafi", "calisma"]
    metin = json.dumps(kroki, ensure_ascii=False)
    assert "Bebek" not in metin and "Gizli" not in metin
    for es in (None, TELEFON):
        kod, kroki = ev.json("GET", "/kroki/salon", es=es)
        esleme = {c["id"]: c["kimlik"] for c in kroki["cihazlar"]}
        assert esleme["kamera_isareti"] == "kamera"
        assert "gizli_sensor" in esleme
        assert "kamera_kosesi" in [b["id"] for b in kroki["bolgeler"]]


def test_ozel_cihazin_adresi_misafirin_gordugu_hatalardan_da_ayiklanir(
        ev, monkeypatch):
    def patla(deger=None):
        raise OSError("yonlendirici %s uzerinden gidilemedi" % KAMERA_ADRESI)

    monkeypatch.setattr(ev.suruculer["lamba"], "ac", patla)
    kod, govde = ev.json("POST", "/eylem/lamba/ac", es=YABANCI)
    assert kod == 502 and KAMERA_ADRESI not in govde["hata"]
    assert "***" in govde["hata"]


@pytest.mark.parametrize("deger,gizli", [
    (True, True), ("evet", True), (1, True), ("false", True), ({}, True),
    (0, True), ("", True), (False, False), (None, False),
])
def test_ozel_isareti_emin_degilse_gizler(deger, gizli):
    """Yalniz yok / false / null "ozel degil" demektir; yazim hatasi
    ("false" metni, 0, bos metin) cihazi ACMAZ."""
    assert sunucu._ozel_mu({"ozel": deger}) is gizli
    assert sunucu._ozel_mu({}) is False


def test_gorunum_duzeyi_tanimiyorsa_misafir_gibi_davranir(ev):
    for duzey in ("misafir", "patron", None, "", "YONETICI"):
        g = sunucu._gorunum(duzey)
        assert g.hepsi is False and set(g.cihazlar) == {"lamba", "tv"}
        assert set(g.suruculer) == {"lamba", "tv"}
        assert set(g.rutinler) == {"iyi_geceler"}
    for duzey in ("yonetici", "izinli"):
        g = sunucu._gorunum(duzey)
        assert g.hepsi is True and "kamera" in g.cihazlar


def test_gorunum_verilmeyen_yardimcilar_misafir_gorunumuyle_calisir(ev):
    """Yeni bir yol gorunumu vermeyi unutursa `ozel` cihaz SIZMAZ."""
    assert set(sunucu._cihaz_ozeti()) == {"lamba", "tv"}
    assert set(sunucu._rutin_ozeti()) == {"iyi_geceler"}
    assert set(sunucu._saglik_ozeti()) == {"lamba", "tv"}
    assert set(sunucu._onar_ozeti()["son"]["cihazlar"]) == {"lamba", "tv"}
    assert [o["kimlik"] for o in sunucu._oda_ozeti()] == ["salon"]
    assert "kamera_isareti" not in {
        c["id"] for c in sunucu._kroki_ozeti("salon")["cihazlar"]}
    assert sunucu._durum_oku("kamera") == (404, {"hata": "bilinmeyen cihaz"})
    assert sunucu._komut_calistir("bebek kamerasını kapat") is None
    assert "kamera" not in sunucu._eylem_bilgileri()
    sonuc = sunucu._rutin_calistir("evden_cikis",
                                   sunucu._RUTINLER["evden_cikis"])
    assert [a["tamam"] for a in sonuc["adimlar"]] == [True, False]
    assert ev.ozel_cagrilar() == []


# --- izin listesi yonetimi: yalniz bu makine ---

def test_yonetim_uclari_baskasina_bilinmeyen_yolla_ayni(ev):
    for es in (YABANCI, TELEFON, "192.168.1.99"):
        bilinmeyen_get = ev.json("GET", "/erisim/hic_yok", es=es)
        assert bilinmeyen_get == (404, YOL_YOK)
        assert ev.json("GET", "/erisim/cihazlar", es=es) == bilinmeyen_get
        for yol in ("/erisim/izin", "/erisim/kaldir"):
            for govde in (None, {"mac": YABANCI_MAC, "ad": "Ben"},
                          {"mac": TELEFON_MAC}, "bozuk"):
                assert ev.json("POST", yol, govde, es=es) == (404, YOL_YOK)
    assert [c["mac"] for c in ev.erisim.liste()["izinli"]] == [TELEFON_MAC]
    assert ev.json("GET", "/erisim", es=YABANCI) == (200, {"duzey": "misafir"})


def test_yonetici_son_gorulenleri_gorur_ve_adla_onaylar(ev):
    """Akis: telefon paneli acar -> Mac'te "son gorulenler"de belirir ->
    ev sahibi ad verip onaylar -> telefon artik izinli."""
    ev.ham("GET", "/", es=YABANCI, basliklar={"User-Agent": IPHONE_UA})
    kod, liste = ev.json("GET", "/erisim/cihazlar")
    assert kod == 200
    assert liste["gorulen"] == [{
        "mac": YABANCI_MAC, "ipucu": "iPhone", "ilk": 1_800_000_000,
        "son": 1_800_000_000, "son_adres": YABANCI}]
    assert [(c["mac"], c["ad"]) for c in liste["izinli"]] == [
        (TELEFON_MAC, "Deniz telefon")]
    assert set(liste["izinli"][0]) == {"mac", "ad", "eklendi", "son_gorulme",
                                       "son_adres", "ipucu", "duzey"}
    kod, govde = ev.json("POST", "/erisim/izin",
                         {"mac": YABANCI_MAC, "ad": "Misafir odası tableti"})
    assert (kod, govde) == (200, {"tamam": True, "cihaz": {
        "mac": YABANCI_MAC, "ad": "Misafir odası tableti",
        "eklendi": 1_800_000_000, "duzey": "izinli"}})
    assert ev.json("GET", "/erisim", es=YABANCI) == (
        200, {"duzey": "izinli", "ad": "Misafir odası tableti"})
    assert "kamera" in ev.json("GET", "/cihazlar", es=YABANCI)[1]
    liste = ev.json("GET", "/erisim/cihazlar")[1]
    assert liste["gorulen"] == []
    assert {c["mac"] for c in liste["izinli"]} == {TELEFON_MAC, YABANCI_MAC}
    dosya = json.loads(ev.erisim_dosyasi.read_text(encoding="utf-8"))
    assert set(dosya["izinli"]) == {TELEFON_MAC, YABANCI_MAC}


def test_yonetici_elle_mac_ekler_ve_kaldirir(ev):
    kod, govde = ev.json("POST", "/erisim/izin",
                         {"mac": "5C-02-14-00-00-01", "ad": "Televizyon"})
    assert kod == 200 and govde["cihaz"]["mac"] == "5c:02:14:00:00:01"
    assert ev.json("POST", "/erisim/kaldir", {"mac": TELEFON_MAC}) == (
        200, {"tamam": True})
    assert ev.json("GET", "/erisim", es=TELEFON) == (200, {"duzey": "misafir"})
    assert "kamera" not in ev.json("GET", "/cihazlar", es=TELEFON)[1]
    assert ev.json("POST", "/erisim/kaldir", {"mac": TELEFON_MAC}) == (
        404, {"hata": "bu cihaz izin listesinde yok"})


@pytest.mark.parametrize("govde", [
    {"mac": "bozuk", "ad": "Telefon"}, {"mac": "", "ad": "Telefon"},
    {"mac": "ff:ff:ff:ff:ff:ff", "ad": "Telefon"},
    {"mac": ["5c:02:14:00:00:01"], "ad": "Telefon"},
    {"mac": "5c:02:14:00:00:01", "ad": ""},
    {"mac": "5c:02:14:00:00:01", "ad": "<script>alert(1)</script>"},
    {"mac": "5c:02:14:00:00:01", "ad": "a" * 41},
    {"mac": "5c:02:14:00:00:01", "ad": 5},
    {"mac": "5c:02:14:00:00:01"}, {"ad": "Telefon"}, {},
    {"mac": "5c:02:14:00:00:01", "ad": "Telefon", "duzey": "yonetici"},
    ["5c:02:14:00:00:01", "Telefon"], "metin", 5, None,
])
def test_izin_govdesi_siki_denetlenir(ev, govde):
    kod, yanit = ev.json("POST", "/erisim/izin", json.dumps(govde),
                         basliklar={"Content-Type": "application/json"})
    assert kod == 400 and "hata" in yanit
    assert [c["mac"] for c in ev.erisim.liste()["izinli"]] == [TELEFON_MAC]


def test_yonetim_govdesi_json_olmali_ve_kucuk_olmali(ev):
    veri = json.dumps({"mac": YABANCI_MAC, "ad": "Telefon"})
    assert ev.json("POST", "/erisim/izin", veri)[0] == 415
    assert ev.json("POST", "/erisim/izin", veri, basliklar={
        "Content-Type": "application/x-www-form-urlencoded"})[0] == 415
    assert ev.json("POST", "/erisim/izin", "{bozuk", basliklar={
        "Content-Type": "application/json"})[0] == 400
    buyuk = json.dumps({"mac": YABANCI_MAC,
                        "ad": "a" * sunucu.ERISIM_GOVDE_SINIRI})
    assert len(buyuk) < sunucu.GOVDE_SINIRI
    assert ev.json("POST", "/erisim/izin", buyuk, basliklar={
        "Content-Type": "application/json"})[0] == 413
    assert ev.json("POST", "/erisim/kaldir", {"mac": "bozuk"})[0] == 400
    assert ev.json("POST", "/erisim/kaldir", {"mac": TELEFON_MAC,
                                              "ad": "fazla"})[0] == 400
    assert [c["mac"] for c in ev.erisim.liste()["izinli"]] == [TELEFON_MAC]


def test_yonetim_uclari_baska_siteden_cagrilamaz(ev):
    """Mac'teki tarayicida acik kotu bir sayfa 127.0.0.1'e istek yollarsa
    istek bu makineden gelir; Origin denetimi durdurur."""
    host = "127.0.0.1:%d" % ev.port
    govde = {"mac": YABANCI_MAC, "ad": "Saldirgan"}
    kod, yanit = ev.json("POST", "/erisim/izin", govde, basliklar={
        "Host": host, "Origin": "http://kotu.example"})
    assert kod == 403
    kod, yanit = ev.json("POST", "/erisim/kaldir", {"mac": TELEFON_MAC},
                         basliklar={"Host": host, "Origin": "null"})
    assert kod == 403
    assert ev.json("GET", "/erisim/cihazlar", basliklar={
        "Host": "kotu.example"})[0] == 403          # DNS rebinding
    assert [c["mac"] for c in ev.erisim.liste()["izinli"]] == [TELEFON_MAC]
    assert ev.json("POST", "/erisim/izin", govde, basliklar={
        "Host": host, "Origin": "http://" + host})[0] == 200


def test_izin_dosyasi_yazilamazsa_500_ve_izin_verilmez(ev, monkeypatch,
                                                       capsys):
    def patla(*a, **k):
        raise OSError("disk dolu: /gizli/yol")

    monkeypatch.setattr(erisim.os, "replace", patla)
    kod, yanit = ev.json("POST", "/erisim/izin",
                         {"mac": YABANCI_MAC, "ad": "Telefon"})
    assert kod == 500 and "gizli" not in yanit["hata"]
    monkeypatch.undo()
    assert [c["mac"] for c in ev.erisim.liste()["izinli"]] == [TELEFON_MAC]


def test_yonetim_yanitlarinda_mac_var_baska_yanitlarda_yok(ev):
    ev.ham("GET", "/", es=YABANCI)
    for es in (YABANCI, TELEFON):
        for yol in ("/erisim", "/cihazlar", "/odalar", "/saglik", "/onar",
                    "/rutinler", "/kroki/salon", "/erisim/cihazlar"):
            metin = ev.ham("GET", yol, es=es)[1]
            assert YABANCI_MAC not in metin and TELEFON_MAC not in metin
            assert YABANCI not in metin and TELEFON not in metin


# --- kilit kipi ---

def test_kilit_kipinde_misafire_hicbir_sey(kilitli):
    ev = kilitli
    beklenen = {"hata": "bu cihazın panele erişim izni yok",
                "duzey": "misafir"}
    for yol in ("/cihazlar", "/odalar", "/rutinler", "/saglik", "/onar",
                "/kroki/salon", "/durum/lamba", "/durum/kamera", "/erisim",
                "/erisim/cihazlar", "/hic_yok", "/panel.html"):
        assert ev.json("GET", yol, es=YABANCI) == (403, beklenen), yol
    for yol in ("/eylem/lamba/ac", "/eylem/kamera/ac", "/rutin/iyi_geceler",
                "/rutinler", "/rutinler/iyi_geceler/sil", "/komut",
                "/komut/dene", "/onar",
                "/erisim/izin", "/erisim/kaldir", "/hic_yok", "/"):
        assert ev.json("POST", yol, "lambayı kapat", es=YABANCI) == (
            403, beklenen), yol
    assert ev.suruculer["lamba"].cagrilar == []
    assert ev.ozel_cagrilar() == []
    assert set(json.loads(ev.rutin_dosyasi.read_text(
        encoding="utf-8"))) == {"iyi_geceler", "evden_cikis"}


def test_kilit_kipinde_ana_sayfa_kisa_bir_ret_sayfasidir(kilitli):
    kod, metin, yanit = kilitli.ham("GET", "/", es=YABANCI)
    assert kod == 403
    assert yanit.getheader("Content-Type").startswith("text/html")
    assert yanit.getheader("Content-Security-Policy")
    assert "PANEL" not in metin and "izni yok" in metin
    assert len(metin) < 2000
    for sizinti in (YABANCI, YABANCI_MAC, "kamera", "lamba", "script"):
        assert sizinti not in metin


def test_kilit_kipinde_reddedilen_cihaz_yine_gorulenlere_duser(kilitli):
    kilitli.ham("GET", "/", es=YABANCI, basliklar={"User-Agent": IPHONE_UA})
    liste = kilitli.json("GET", "/erisim/cihazlar")[1]
    assert [(g["mac"], g["ipucu"]) for g in liste["gorulen"]] == [
        (YABANCI_MAC, "iPhone")]
    assert kilitli.json("POST", "/erisim/izin",
                        {"mac": YABANCI_MAC, "ad": "Telefon"})[0] == 200
    assert kilitli.json("GET", "/cihazlar", es=YABANCI)[0] == 200


def test_kilit_kipinde_bu_makine_ve_izinli_calisir(kilitli):
    ev = kilitli
    assert ev.json("GET", "/erisim") == (
        200, {"duzey": "yonetici", "ad": None, "kilit": True})
    assert ev.json("POST", "/komut", "lambayı kapat") == (
        200, {"cevap": "tamam"})                  # ses dinleyicisinin yolu
    assert ev.json("POST", "/eylem/kamera/kapat")[0] == 200
    assert ev.ham("GET", "/")[0] == 200
    assert ev.json("GET", "/erisim", es=TELEFON) == (
        200, {"duzey": "izinli", "ad": "Deniz telefon"})
    assert "kamera" in ev.json("GET", "/cihazlar", es=TELEFON)[1]
    assert ev.ham("GET", "/", es=TELEFON)[0] == 200
    # vekilden gecen yerel istek kilitte de misafirdir
    assert ev.json("GET", "/cihazlar",
                   basliklar={"X-Forwarded-For": "1.2.3.4"})[0] == 403


@pytest.mark.parametrize("es", [YABANCI, TELEFON])
def test_kilit_kipinde_host_denetimi_once_gelir(kilitli, monkeypatch, es):
    """Sira: ev kapisi -> Host/Origin -> erisim/kilit. Host / Origin'i
    tutmayan istek (DNS rebinding, baska sitenin tarayici istegi) hicbir
    durum okumaz / yazmaz: kimse taninmaz (komsu tablosuna bakilmaz),
    "son gorulenler"e yazilmaz, kilit yaniti da verilmez."""
    taninan = []
    asil = kilitli.erisim.tani
    monkeypatch.setattr(
        kilitli.erisim, "tani",
        lambda *a, **k: (taninan.append(a), asil(*a, **k))[1])
    kod, yanit = kilitli.json("GET", "/cihazlar", es=es,
                              basliklar={"Host": "kotu.example"})
    assert (kod, yanit) == (
        403, {"hata": "bu adla erisim kapali; IP adresiyle gir"})
    kod, yanit = kilitli.json("POST", "/eylem/lamba/ac", es=es,
                              basliklar={"Origin": "http://kotu.example"})
    assert (kod, yanit) == (
        403, {"hata": "baska siteden gelen istek reddedildi"})
    kod, _, _ = kilitli.ham("GET", "/", es=es,
                            basliklar={"Host": "kotu.example"})
    assert kod == 403
    assert taninan == []                    # duzeye hic bakilmadi
    assert kilitli.suruculer["lamba"].cagrilar == []
    assert kilitli.json("GET", "/erisim/cihazlar")[1]["gorulen"] == []


@pytest.mark.parametrize("es", [None, TELEFON, YABANCI])
def test_host_ve_origin_denetimi_her_duzeyde_surer(ev, es):
    """Host / Origin kapisi her duzeyde gecerli: yonetici de olsa yabanci
    adla ya da baska siteden gelen istek hicbir yola ulasmaz."""
    kod, yanit = ev.json("GET", "/cihazlar", es=es,
                         basliklar={"Host": "kotu.example"})
    assert kod == 403 and "lamba" not in yanit and "duzey" not in yanit
    kod, yanit = ev.json("POST", "/eylem/lamba/ac", es=es,
                         basliklar={"Origin": "http://kotu.example"})
    assert kod == 403
    assert ev.suruculer["lamba"].cagrilar == []


# --- baslatma ---

def _sahte_baslat(monkeypatch):
    verilen = {}

    class SahteSunucu:
        def serve_forever(self):
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    monkeypatch.setattr(sunucu.kayit, "yukle", lambda: ({}, {}))
    monkeypatch.setattr(sunucu.surucu, "olustur", lambda c, g: {})
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: {})
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat", lambda takip: None)
    monkeypatch.setattr(sunucu, "sunucu_olustur", lambda p, h: SahteSunucu())
    monkeypatch.setattr(sunucu, "lan_adresi", lambda: "192.168.1.50")
    monkeypatch.setattr(sunucu, "kur", lambda *a, **k: verilen.update(k))
    return verilen


def test_calistir_erisimi_gercek_dosyayla_kurar_ama_okumaz(monkeypatch,
                                                           capsys):
    def yasak(*a, **k):
        raise AssertionError("baslarken dosya / komsu tablosu okundu")

    verilen = _sahte_baslat(monkeypatch)
    monkeypatch.setattr(erisim, "_json_oku", yasak)
    monkeypatch.setattr(erisim, "_atomik_yaz", yasak)
    monkeypatch.setattr(ag, "komsu_tablosu", yasak)
    monkeypatch.delenv("EV_ERISIM_KILIT", raising=False)
    sunucu.calistir(port=0, host="0.0.0.0")
    nesne = verilen["erisim"]
    assert nesne.dosya == sunucu.KOK / "erisim.json"
    assert nesne.dosya == erisim.dosya_yolu()
    assert nesne.kilit is False
    cikti = capsys.readouterr().out
    assert "sifre yok" in cikti and "ev.arac.erisim" in cikti
    assert "KILIT" not in cikti


def test_calistir_kilit_anahtarini_ortamdan_okur(monkeypatch, capsys):
    verilen = _sahte_baslat(monkeypatch)
    monkeypatch.setenv("EV_ERISIM_KILIT", "1")
    sunucu.calistir(port=0, host="0.0.0.0")
    assert verilen["erisim"].kilit is True
    assert "KILIT" in capsys.readouterr().out
    sunucu.calistir(port=0, host="127.0.0.1")
    cikti = capsys.readouterr().out
    assert "sifre yok" not in cikti and "192.168.1.50" not in cikti


# --- Tailscale adresiyle izin ---

def test_listedeki_tailscale_adresi_ozel_cihazi_gorur(ev):
    ev.erisim.tailscale_izin_ver("100.64.0.22", "Deniz Mac")
    assert ev.json("GET", "/erisim", es="100.64.0.22") == (
        200, {"duzey": "izinli", "ad": "Deniz Mac"})
    kod, govde = ev.json("GET", "/cihazlar", es="100.64.0.22")
    assert kod == 200 and "kamera" in govde
    # listede olmayan Tailscale adresi ve vekil basligi yine misafir
    assert ev.json("GET", "/erisim", es="100.64.0.23") == (
        200, {"duzey": "misafir"})
    kod, govde = ev.json("GET", "/cihazlar", es="100.64.0.23")
    assert kod == 200 and "kamera" not in govde
    # izin listesini yonetmek yine yalniz bu makine
    assert ev.json("GET", "/erisim/cihazlar", es="100.64.0.22") == (
        404, YOL_YOK)
    kod, liste = ev.json("GET", "/erisim/cihazlar")
    assert kod == 200
    assert [c["adres"] for c in liste["tailscale"]] == ["100.64.0.22"]
