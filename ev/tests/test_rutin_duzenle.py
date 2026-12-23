"""Panelden rutin ekleme / duzenleme / silme.

Bu, ev agindaki sifresiz bir dosya yazma ucudur; o yuzden sorular:
(1) yalniz bilinen cihaz + eylem + metadata'ya uyan deger mi yaziliyor,
(2) boyutlar sinirli mi, kimlik sunucuda mi uretiliyor (yol olarak hic
kullanilmadan), (3) yazma atomik mi ve onceki surum .yedek'te mi,
(4) calisan sunucu ve sesli tetikler (POST /komut) yeniden baslatmadan
yeni hali goruyor mu, (5) Origin/Host/JSON denetimleri diger POST'larla ayni
mi, (6) ornek dosyadaki "iyi_geceler" oldugu gibi calisiyor mu.
"""
import http.client
import json
import threading

import pytest

from ev import kayit, rutin, saglik, sunucu
from ev.surucu import Surucu
from ev.tests import ornekler


class SahteIsik(Surucu):
    """Gercek Surucu alt sinifi: eylem listesi ve cizim bilgisi (parlaklik
    1-100, renk #rrggbb, renk_sicakligi 2700-6500) gercek yoldan cikar."""

    def __init__(self, cihaz=None, gizli=None):
        super().__init__(cihaz or {}, gizli or {})
        self.cagrilar = []

    def ac(self):
        self.cagrilar.append(("ac", None))

    def kapat(self):
        self.cagrilar.append(("kapat", None))

    def parlaklik(self, deger):
        self.cagrilar.append(("parlaklik", deger))

    def renk(self, deger):
        self.cagrilar.append(("renk", deger))

    def renk_sicakligi(self, deger):
        self.cagrilar.append(("renk_sicakligi", deger))

    def durum(self):
        return {"acik": True}

    def saglik(self):
        pass


class SahteTv(SahteIsik):
    EYLEM_BILGI = {"tus": {"tip": "secenek",
                           "oneriler": [("▲", "yukari"), ("▼", "asagi")]}}

    def uygulama(self, ad):
        self.cagrilar.append(("uygulama", ad))

    def tus(self, ad):
        self.cagrilar.append(("tus", ad))


def _cihaz(ad, tur="isik", takma=()):
    return {"ad": ad, "oda": "salon", "tur": tur, "surucu": "wiz",
            "adres": "10.11.12.13", "takma_adlar": list(takma)}


CIHAZLAR = {"lamba": _cihaz("Lamba"), "tv": _cihaz("Televizyon", "tv")}
ILK = {"iyi_geceler": {"baslik": "İyi geceler", "tetik": ["iyi geceler"],
                       "ozel_alan": 7,
                       "eylemler": [{"cihaz": "lamba", "eylem": "kapat"}]}}
GECERLI = {"baslik": "Film keyfi", "tetik": ["film keyfi", "sinema zamanı"],
           "adimlar": [{"cihaz": "lamba", "eylem": "parlaklik", "deger": 20},
                       {"cihaz": "tv", "eylem": "uygulama",
                        "deger": "Netflix"}]}


@pytest.fixture()
def servis(tmp_path):
    dosya = tmp_path / "rutinler.json"
    dosya.write_text(json.dumps(ILK, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    suruculer = {"lamba": SahteIsik(), "tv": SahteTv()}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, rutin.yukle(dosya), takip,
               rutin_dosyasi=dosya)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield s.server_address[1], dosya, suruculer
    s.shutdown()
    s.server_close()


def _ham(port, yontem, yol, govde=None, basliklar=None):
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        baglanti.request(yontem, yol, body=govde, headers=basliklar or {})
        yanit = baglanti.getresponse()
        return yanit.status, yanit.read().decode("utf-8", "replace")
    finally:
        baglanti.close()


def _post(port, yol, veri=None, **basliklar):
    basliklar.setdefault("Content-Type", "application/json")
    govde = b"" if veri is None else json.dumps(veri).encode("utf-8")
    kod, metin = _ham(port, "POST", yol, govde, basliklar)
    return kod, json.loads(metin)


def _dosya(dosya):
    return json.loads(dosya.read_text(encoding="utf-8"))


def _degisik(**ek):
    return dict(GECERLI, **ek)


# --- ekle / duzenle / sil ---

def test_yeni_rutin_eklenir_ve_dosyaya_yazilir(servis):
    port, dosya, _ = servis
    kod, yanit = _post(port, "/rutinler", GECERLI)
    assert kod == 201
    assert yanit["tamam"] is True and yanit["kimlik"] == "film_keyfi"
    assert yanit["rutin"]["baslik"] == "Film keyfi"
    assert yanit["rutin"]["adimlar"][0] == {
        "cihaz": "lamba", "ad": "Lamba", "eylem": "parlaklik", "deger": 20}
    kayitli = _dosya(dosya)
    assert list(kayitli) == ["iyi_geceler", "film_keyfi"]
    assert kayitli["film_keyfi"] == {
        "baslik": "Film keyfi", "tetik": ["film keyfi", "sinema zamanı"],
        "eylemler": [{"cihaz": "lamba", "eylem": "parlaklik", "deger": 20},
                     {"cihaz": "tv", "eylem": "uygulama", "deger": "Netflix"}]}
    # dosya bicimi elle yazilanla ayni: 2 bosluk girinti, Turkce harf duz
    metin = dosya.read_text(encoding="utf-8")
    assert '\n  "film_keyfi": {' in metin and "sinema zamanı" in metin
    assert metin.endswith("}\n")
    _, liste = _ham(port, "GET", "/rutinler")
    assert json.loads(liste)["film_keyfi"]["tetik"] == ["film keyfi",
                                                        "sinema zamanı"]


def test_diger_rutinler_ve_bilinmeyen_alanlar_korunur(servis):
    port, dosya, _ = servis
    _post(port, "/rutinler", GECERLI)
    assert _dosya(dosya)["iyi_geceler"] == ILK["iyi_geceler"]
    kod, _ = _post(port, "/rutinler/iyi_geceler", {
        "baslik": "İyi geceler", "tetik": ["iyi geceler", "good night"],
        "adimlar": [{"cihaz": "tv", "eylem": "kapat"}]})
    assert kod == 200
    kayit = _dosya(dosya)["iyi_geceler"]
    assert kayit["ozel_alan"] == 7                  # tanimadigi alani atmaz
    assert kayit["tetik"] == ["iyi geceler", "good night"]
    assert kayit["eylemler"] == [{"cihaz": "tv", "eylem": "kapat"}]
    assert _dosya(dosya)["film_keyfi"]["baslik"] == "Film keyfi"


def test_duzenleme_kimligi_degistirmez(servis):
    port, dosya, _ = servis
    _post(port, "/rutinler", GECERLI)
    kod, yanit = _post(port, "/rutinler/film_keyfi",
                       _degisik(baslik="Sinema", tetik=["sinema"]))
    assert kod == 200 and yanit["kimlik"] == "film_keyfi"
    assert list(_dosya(dosya)) == ["iyi_geceler", "film_keyfi"]
    assert _dosya(dosya)["film_keyfi"]["baslik"] == "Sinema"


def test_silme(servis):
    port, dosya, _ = servis
    _post(port, "/rutinler", GECERLI)
    kod, yanit = _post(port, "/rutinler/film_keyfi/sil")
    assert (kod, yanit) == (200, {"tamam": True})
    assert list(_dosya(dosya)) == ["iyi_geceler"]
    assert _post(port, "/rutin/film_keyfi")[0] == 404
    assert _post(port, "/rutinler/film_keyfi/sil")[0] == 404
    assert _post(port, "/rutinler/film_keyfi", GECERLI)[0] == 404


def test_get_yaniti_oldugu_gibi_geri_yollanabilir(servis):
    """GET /rutinler'deki kayit (adimlarda cihazin gorunen "ad"i da var)
    duzenleme govdesi olarak kabul edilir."""
    port, dosya, _ = servis
    _post(port, "/rutinler", GECERLI)
    kayit = json.loads(_ham(port, "GET", "/rutinler")[1])["film_keyfi"]
    kod, _ = _post(port, "/rutinler/film_keyfi", kayit)
    assert kod == 200
    assert _dosya(dosya)["film_keyfi"]["eylemler"][1] == {
        "cihaz": "tv", "eylem": "uygulama", "deger": "Netflix"}


# --- yeniden yukleme: calisan motor + sesli tetik ---

def test_yeni_rutin_yeniden_baslatmadan_calisir_ve_sesle_tetiklenir(servis):
    port, _, suruculer = servis
    assert _ham(port, "POST", "/komut", "film keyfi".encode())[0] == 404
    _post(port, "/rutinler", GECERLI)
    kod, metin = _ham(port, "POST", "/komut", "Sinema zamanı!".encode())
    assert kod == 200
    assert json.loads(metin) == {"cevap": "film keyfi — tamam"}
    assert suruculer["lamba"].cagrilar == [("parlaklik", 20)]
    assert suruculer["tv"].cagrilar == [("uygulama", "Netflix")]
    kod, yanit = _post(port, "/rutin/film_keyfi")
    assert kod == 200 and [a["tamam"] for a in yanit["adimlar"]] == [True, True]


def test_duzenleme_ve_silme_sesli_tetige_hemen_yansir(servis):
    port, _, suruculer = servis
    _post(port, "/rutinler", GECERLI)
    _post(port, "/rutinler/film_keyfi", _degisik(
        tetik=["perdeyi aç"], adimlar=[{"cihaz": "lamba", "eylem": "kapat"}]))
    assert _ham(port, "POST", "/komut", "film keyfi".encode())[0] == 404
    assert _ham(port, "POST", "/komut", "perdeyi aç".encode())[0] == 200
    assert suruculer["lamba"].cagrilar == [("kapat", None)]
    _post(port, "/rutinler/film_keyfi/sil")
    assert _ham(port, "POST", "/komut", "perdeyi aç".encode())[0] == 404


def test_sesli_ozet_basligi_soyler(servis):
    """Kimlik ASCII'dir ("calisma_modu"); sesli cevap basliktan gelir."""
    port, _, _ = servis
    kod, yanit = _post(port, "/rutinler", _degisik(
        baslik="Çalışma Modu", tetik=["çalışma modu"]))
    assert yanit["kimlik"] == "calisma_modu"
    _, metin = _ham(port, "POST", "/komut", "çalışma modu".encode())
    assert json.loads(metin) == {"cevap": "çalışma modu — tamam"}


def test_elle_degisen_dosya_ezilmez(servis):
    """Yazmadan once dosya yeniden okunur: sunucu acikken elle eklenen
    rutin panelden yapilan kayitla kaybolmaz, ustelik yururluge girer."""
    port, dosya, _ = servis
    elle = _dosya(dosya)
    elle["elle"] = {"tetik": ["elle"], "eylemler": [
        {"cihaz": "lamba", "eylem": "ac"}]}
    dosya.write_text(json.dumps(elle), encoding="utf-8")
    assert _post(port, "/rutinler", GECERLI)[0] == 201
    assert list(_dosya(dosya)) == ["iyi_geceler", "elle", "film_keyfi"]
    assert _post(port, "/rutin/elle")[0] == 200


def test_bozuk_dosyanin_ustune_yazilmaz(servis):
    port, dosya, _ = servis
    dosya.write_text("{bozuk", encoding="utf-8")
    kod, yanit = _post(port, "/rutinler", GECERLI)
    assert kod == 500 and "rutin" in yanit["hata"]
    assert dosya.read_text(encoding="utf-8") == "{bozuk"
    assert _post(port, "/rutin/iyi_geceler")[0] == 200   # bellekteki calisir


# --- atomik yazma + yedek ---

def test_onceki_surum_yedekte_durur(servis):
    port, dosya, _ = servis
    onceki = dosya.read_text(encoding="utf-8")
    _post(port, "/rutinler", GECERLI)
    yedek = dosya.with_name("rutinler.json.yedek")
    assert yedek.read_text(encoding="utf-8") == onceki
    ikinci = dosya.read_text(encoding="utf-8")
    _post(port, "/rutinler/film_keyfi/sil")
    assert yedek.read_text(encoding="utf-8") == ikinci
    assert sorted(p.name for p in dosya.parent.iterdir()) == [
        "rutinler.json", "rutinler.json.yedek"]    # gecici dosya kalmaz


def test_yazma_yarida_kalirsa_eski_dosya_ve_bellek_bozulmaz(servis,
                                                             monkeypatch):
    port, dosya, _ = servis
    onceki = dosya.read_text(encoding="utf-8")

    def patla(kaynak, hedef):
        raise OSError("disk dolu")

    monkeypatch.setattr(rutin.os, "replace", patla)
    kod, yanit = _post(port, "/rutinler", GECERLI)
    assert kod == 500
    assert "disk" not in json.dumps(yanit)
    assert dosya.read_text(encoding="utf-8") == onceki
    assert "film_keyfi" not in json.loads(_ham(port, "GET", "/rutinler")[1])
    assert _ham(port, "POST", "/komut", "film keyfi".encode())[0] == 404


def test_kaydet_dogrudan(tmp_path):
    dosya = tmp_path / "r.json"
    rutin.kaydet({"a": {"tetik": ["ş"], "eylemler": []}}, dosya)
    assert rutin.yukle(dosya) == {"a": {"tetik": ["ş"], "eylemler": []}}
    assert not dosya.with_name("r.json.yedek").exists()   # ilk yazmada yok
    rutin.kaydet({}, dosya)
    assert rutin.yukle(dosya) == {}
    assert json.loads(dosya.with_name("r.json.yedek").read_text(
        encoding="utf-8")) == {"a": {"tetik": ["ş"], "eylemler": []}}


# --- kimlik ---

@pytest.mark.parametrize("baslik,beklenen", [
    ("Film keyfi", "film_keyfi"), ("  ÇAY   Saati! ", "cay_saati"),
    ("../../etc/passwd", "etc_passwd"), ("İyi Geceler", "iyi_geceler_2"),
    ("😀🎉", "rutin"), ("a/b\\c.json", "a_b_c_json"), ("x" * 40, "x" * 32),
])
def test_kimlik_sunucuda_basliktan_uretilir(servis, baslik, beklenen):
    port, dosya, _ = servis
    kod, yanit = _post(port, "/rutinler", _degisik(baslik=baslik, tetik=[]))
    assert kod == 201, yanit
    assert yanit["kimlik"] == beklenen
    assert beklenen in _dosya(dosya)
    assert sorted(p.name for p in dosya.parent.iterdir()) == [
        "rutinler.json", "rutinler.json.yedek"]    # kimlik dosya adi olmadi


def test_istemcinin_verdigi_kimlik_yok_sayilmaz_reddedilir(servis):
    port, dosya, _ = servis
    for ek in ({"kimlik": "../x"}, {"ad": "x"}, {"eylemler": []}, {"x": 1}):
        kod, yanit = _post(port, "/rutinler", dict(GECERLI, **ek))
        assert kod == 400, ek
    assert list(_dosya(dosya)) == ["iyi_geceler"]


@pytest.mark.parametrize("yol", [
    "/rutinler/../gizli.json", "/rutinler/..%2f..%2fgizli",
    "/rutinler/iyi_geceler/../x", "/rutinler/iyi_geceler/sil/x",
    "/rutinler/iyi_geceler%2fsil", "/rutinler/iyi_geceler/SIL",
    "/rutinler/", "/rutinler//sil", "/rutinler/yok", "/rutinler/yok/sil",
    "/rutinler/%C4%B0yi%20geceler", "/rutinler/iyi_geceler/",
])
def test_yol_oyunlari_hicbir_sey_yazmaz(servis, yol):
    port, dosya, _ = servis
    onceki = dosya.read_text(encoding="utf-8")
    kod, _ = _post(port, yol, GECERLI)
    assert kod in (400, 404), "%s -> %d" % (yol, kod)
    assert dosya.read_text(encoding="utf-8") == onceki
    assert [p.name for p in dosya.parent.iterdir()] == ["rutinler.json"]


# --- dogrulama ---

KOTU_GOVDELER = [
    ("liste govde", [1, 2]),
    ("metin govde", "selam"),
    ("baslik yok", {"tetik": [], "adimlar": GECERLI["adimlar"]}),
    ("baslik bos", _degisik(baslik="   ")),
    ("baslik sayi", _degisik(baslik=5)),
    ("baslik uzun", _degisik(baslik="a" * 41)),
    ("baslik denetim karakteri", _degisik(baslik="a\x00b")),
    ("baslik satir sonu", _degisik(baslik="a\nb")),
    ("baslik yon degistirici", _degisik(baslik="a‮b")),
    ("tetik liste degil", _degisik(tetik="film keyfi")),
    ("tetik cok", _degisik(tetik=["soz %d" % i for i in range(9)])),
    ("tetik uzun", _degisik(tetik=["a" * 61])),
    ("tetik sayi", _degisik(tetik=[5])),
    ("tetik bos", _degisik(tetik=[""])),
    ("tetik yalniz isaret", _degisik(tetik=["?!..."])),
    ("tetik 7 kelime", _degisik(tetik=["bir iki üç dört beş altı yedi"])),
    ("tetik baska rutinde", _degisik(tetik=["İyi geceler!"])),
    ("tetik cihaz komutu", _degisik(tetik=["lambayı kapat"])),
    ("tetik cihaz komutu 2", _degisik(tetik=["televizyonu aç"])),
    ("adim yok", _degisik(adimlar=[])),
    ("adimlar liste degil", _degisik(adimlar={"cihaz": "lamba"})),
    ("adim cok", _degisik(adimlar=[{"cihaz": "lamba", "eylem": "ac"}] * 21)),
    ("adim sozluk degil", _degisik(adimlar=["lamba ac"])),
    ("bilinmeyen cihaz", _degisik(adimlar=[{"cihaz": "yok", "eylem": "ac"}])),
    ("cihaz sayi", _degisik(adimlar=[{"cihaz": 5, "eylem": "ac"}])),
    ("bilinmeyen eylem", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "ucur"}])),
    ("gizli eylem", _degisik(adimlar=[{"cihaz": "lamba", "eylem": "_ozel"}])),
    ("surucu ic alani", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "eylem"}])),
    ("saglik eylem degil", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "saglik"}])),
    ("durum adim olmaz", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "durum"}])),
    ("baska cihazin eylemi", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "uygulama", "deger": "Netflix"}])),
    ("degersiz eyleme deger", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "ac", "deger": 1}])),
    ("deger eksik", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik"}])),
    ("deger null", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": None}])),
    ("aralik alti", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": 0}])),
    ("aralik ustu", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": 101}])),
    ("aralik metin", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": "50"}])),
    ("aralik bool", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": True}])),
    ("aralik liste", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": [50]}])),
    ("kelvin alti", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "renk_sicakligi", "deger": 1000}])),
    ("renk adi", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "renk", "deger": "kirmizi"}])),
    ("renk kisa", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "renk", "deger": "#fff"}])),
    ("renk sayi", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "renk", "deger": 16711680}])),
    ("secenek disi", _degisik(adimlar=[
        {"cihaz": "tv", "eylem": "tus", "deger": "patlat"}])),
    ("metin bos", _degisik(adimlar=[
        {"cihaz": "tv", "eylem": "uygulama", "deger": "  "}])),
    ("metin uzun", _degisik(adimlar=[
        {"cihaz": "tv", "eylem": "uygulama", "deger": "a" * 101}])),
    ("metin sozluk", _degisik(adimlar=[
        {"cihaz": "tv", "eylem": "uygulama", "deger": {"a": 1}}])),
    ("metin denetim karakteri", _degisik(adimlar=[
        {"cihaz": "tv", "eylem": "uygulama", "deger": "a\x07b"}])),
    ("adimda fazla alan", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "ac", "komut": "rm -rf"}])),
]


@pytest.mark.parametrize("neden,govde", KOTU_GOVDELER,
                         ids=[k[0] for k in KOTU_GOVDELER])
def test_gecersiz_rutin_reddedilir_hicbir_sey_yazilmaz(servis, neden, govde):
    port, dosya, suruculer = servis
    onceki = dosya.read_text(encoding="utf-8")
    for yol in ("/rutinler", "/rutinler/iyi_geceler"):
        if neden == "tetik baska rutinde" and yol.endswith("iyi_geceler"):
            continue    # kendi sozu: cakisma degil
        kod, yanit = _post(port, yol, govde)
        assert kod == 400, "%s (%s) -> %d %r" % (neden, yol, kod, yanit)
        assert yanit["hata"]
    assert dosya.read_text(encoding="utf-8") == onceki
    assert [p.name for p in dosya.parent.iterdir()] == ["rutinler.json"]
    assert suruculer["lamba"].cagrilar == [] and suruculer["tv"].cagrilar == []


def test_hata_mesaji_adimi_ve_araligi_soyler(servis):
    port, _, _ = servis
    _, yanit = _post(port, "/rutinler", _degisik(adimlar=[
        {"cihaz": "lamba", "eylem": "ac"},
        {"cihaz": "lamba", "eylem": "parlaklik", "deger": 500}]))
    assert yanit["hata"].startswith("2. adım")
    assert "1" in yanit["hata"] and "100" in yanit["hata"]


@pytest.mark.parametrize("adim", [
    {"cihaz": "lamba", "eylem": "parlaklik", "deger": 1},
    {"cihaz": "lamba", "eylem": "parlaklik", "deger": 100},
    {"cihaz": "lamba", "eylem": "parlaklik", "deger": 42.5},
    {"cihaz": "lamba", "eylem": "renk_sicakligi", "deger": 2700},
    {"cihaz": "lamba", "eylem": "renk", "deger": "#FFaa00"},
    {"cihaz": "tv", "eylem": "tus", "deger": "yukari"},
    {"cihaz": "tv", "eylem": "uygulama", "deger": "Disney+"},
    {"cihaz": "tv", "eylem": "kapat"},
    {"cihaz": "tv", "eylem": "kapat", "deger": None},
])
def test_gecerli_adimlar(servis, adim):
    port, dosya, _ = servis
    kod, yanit = _post(port, "/rutinler", _degisik(adimlar=[adim], tetik=[]))
    assert kod == 201, yanit
    beklenen = {k: v for k, v in adim.items() if v is not None}
    assert _dosya(dosya)["film_keyfi"]["eylemler"] == [beklenen]


def test_tetik_sozleri_sadelesir(servis):
    port, dosya, _ = servis
    kod, _ = _post(port, "/rutinler", _degisik(
        tetik=["  film   keyfi ", "Film Keyfi!", "her şeyi kapat"]))
    assert kod == 201
    # ayni soz iki kez yazilmaz; hedefi olmayan "kapat" cumlesi serbest
    assert _dosya(dosya)["film_keyfi"]["tetik"] == ["film keyfi",
                                                    "her şeyi kapat"]


def test_rutin_sayisi_sinirli(servis):
    port, dosya, _ = servis
    for i in range(rutin.RUTIN_SAYISI - 1):
        kod, yanit = _post(port, "/rutinler",
                           _degisik(baslik="Rutin %d" % i, tetik=[]))
        assert kod == 201, yanit
    kod, yanit = _post(port, "/rutinler", _degisik(baslik="Fazla", tetik=[]))
    assert kod == 400 and "en çok" in yanit["hata"]
    assert len(_dosya(dosya)) == rutin.RUTIN_SAYISI
    # sinirdayken duzenleme ve silme calisir
    assert _post(port, "/rutinler/rutin_0", _degisik(tetik=[]))[0] == 200
    assert _post(port, "/rutinler/rutin_1/sil")[0] == 200


def test_buyuk_govde_413(servis):
    port, dosya, _ = servis
    govde = json.dumps(_degisik(baslik="a" * sunucu.GOVDE_SINIRI)).encode()
    kod, _ = _ham(port, "POST", "/rutinler", govde,
                  {"Content-Type": "application/json"})
    assert kod == 413
    assert list(_dosya(dosya)) == ["iyi_geceler"]


# --- kapi: JSON, Origin, Host, GET ---

def test_yalniz_json_kabul_edilir(servis):
    port, dosya, _ = servis
    govde = json.dumps(GECERLI).encode()
    for tip in (None, "text/plain", "application/x-www-form-urlencoded",
                "multipart/form-data", "text/json"):
        basliklar = {"Content-Type": tip} if tip else {}
        kod, _ = _ham(port, "POST", "/rutinler", govde, basliklar)
        assert kod == 415, tip
    for bozuk in (b"", b"{bozuk", b"\xff\xfe", b"null", b"baslik=x"):
        kod, _ = _ham(port, "POST", "/rutinler", bozuk,
                      {"Content-Type": "application/json"})
        assert kod == 400, bozuk
    kod, _ = _ham(port, "POST", "/rutinler", govde,
                  {"Content-Type": "application/json; charset=utf-8"})
    assert kod == 201
    assert list(_dosya(dosya)) == ["iyi_geceler", "film_keyfi"]


def test_baska_siteden_gelen_yazma_reddedilir(servis):
    port, dosya, _ = servis
    for yol, veri in (("/rutinler", GECERLI),
                      ("/rutinler/iyi_geceler", GECERLI),
                      ("/rutinler/iyi_geceler/sil", None)):
        for origin in ("http://kotu.example", "null",
                       "http://127.0.0.1:%d.kotu.example" % port):
            assert _post(port, yol, veri, Origin=origin)[0] == 403
        assert _post(port, yol, veri, Host="kotu.example")[0] == 403
    assert _dosya(dosya) == ILK
    kod, _ = _post(port, "/rutinler", GECERLI,
                   Origin="http://127.0.0.1:%d" % port)
    assert kod == 201


def test_get_ile_yazilmaz_silinmez(servis):
    port, dosya, _ = servis
    for yol in ("/rutinler/iyi_geceler", "/rutinler/iyi_geceler/sil",
                "/rutinler/"):
        assert _ham(port, "GET", yol)[0] == 404
    assert _dosya(dosya) == ILK


def test_dosya_verilmediyse_duzenleme_kapali(tmp_path):
    """Testler/eski cagri bicimi: rutin_dosyasi verilmeden kurulan sunucu
    hicbir yere yazmaz (kullanicinin ev/rutinler.json'u yanlislikla
    ezilmesin; dosya makinede olsa da olmasa da)."""
    suruculer = {"lamba": SahteIsik(), "tv": SahteTv()}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, dict(ILK), takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yedek = ornekler.hal(rutin.RUTIN_DOSYA.with_name("rutinler.json.yedek"))
    try:
        port = s.server_address[1]
        onceki = ornekler.hal(rutin.RUTIN_DOSYA)
        for yol, veri in (("/rutinler", GECERLI),
                          ("/rutinler/iyi_geceler", GECERLI),
                          ("/rutinler/iyi_geceler/sil", None)):
            kod, yanit = _post(port, yol, veri)
            assert kod == 403 and "kapalı" in yanit["hata"]
        assert ornekler.hal(rutin.RUTIN_DOSYA) == onceki
        assert ornekler.hal(rutin.RUTIN_DOSYA.with_name(
            "rutinler.json.yedek")) == yedek
    finally:
        s.shutdown()
        s.server_close()


def test_calistir_gercek_rutin_dosyasini_verir(monkeypatch):
    """Gercek sunucu (python -m ev.sunucu) duzenlemeyi ev/rutinler.json'a
    yapar — kur()'a o yol verilir."""
    verilen = {}

    class SahteSunucu:
        def serve_forever(self):
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    def sahte_kur(*a, **k):
        verilen.update(k)

    monkeypatch.setattr(sunucu.kayit, "yukle", lambda: ({}, {}))
    monkeypatch.setattr(sunucu.surucu, "olustur", lambda c, g: {})
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: {})
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat", lambda takip: None)
    monkeypatch.setattr(sunucu, "sunucu_olustur", lambda p, h: SahteSunucu())
    monkeypatch.setattr(sunucu, "kur", sahte_kur)
    sunucu.calistir(port=0, host="127.0.0.1")
    assert verilen["rutin_dosyasi"] == rutin.RUTIN_DOSYA


# --- ornek dosyadaki rutin (ev/rutinler.ornek.json) ---

class KayitEden(Surucu):
    """Ornek kayittaki her cihaz yerine: hangi eylem hangi sirayla geldi."""
    gunluk = []

    def ac(self):
        self.gunluk.append((self.cihaz["ad"], "ac", None))

    def kapat(self):
        self.gunluk.append((self.cihaz["ad"], "kapat", None))

    def parlaklik(self, deger):
        self.gunluk.append((self.cihaz["ad"], "parlaklik", deger))


    def durum(self):
        return {"acik": False}

    def saglik(self):
        pass


def test_ornek_iyi_geceler_degismeden_calisir(tmp_path):
    """ev/rutinler.ornek.json + ev/cihazlar.ornek.json (yalniz okunur;
    duzenleme tmp'deki kopyaya): duzenleme ozelligi acikken iyi_geceler
    ayni adimlari ayni sirayla kosar, ayni cumleyi soyler; baska bir rutin
    eklemek onu degistirmez."""
    cihazlar, _ = kayit.yukle(ornekler.CIHAZLAR, tmp_path / "yok.json",
                              ogrenilen_dosya=False)
    gercek = rutin.yukle(ornekler.RUTINLER)
    kullanici_once = ornekler.hal(rutin.RUTIN_DOSYA)
    kopya = tmp_path / "rutinler.json"
    kopya.write_bytes(ornekler.RUTINLER.read_bytes())
    KayitEden.gunluk = []
    suruculer = {k: KayitEden(c, {}) for k, c in cihazlar.items()}
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    sunucu.kur(cihazlar, {}, suruculer, rutin.yukle(kopya), takip,
               rutin_dosyasi=kopya)
    beklenen = [(cihazlar[e["cihaz"]]["ad"], e["eylem"], e.get("deger"))
                for e in gercek["iyi_geceler"]["eylemler"]]
    assert beklenen[-1] == ("Gece lambası", "parlaklik", 10)

    assert sunucu._komut_calistir("iyi geceler") == "iyi geceler — tamam"
    assert KayitEden.gunluk == beklenen

    ozet = sunucu._rutin_ozeti()["iyi_geceler"]
    sunucu._rutin_ekle({"baslik": "Deneme", "tetik": ["deneme bir"],
                        "adimlar": [{"cihaz": "lambader", "eylem": "ac"}]})
    assert json.loads(kopya.read_text(encoding="utf-8"))["iyi_geceler"] == \
        gercek["iyi_geceler"]
    assert sunucu._rutin_ozeti()["iyi_geceler"] == ozet
    KayitEden.gunluk = []
    assert sunucu._komut_calistir("Good night.") == "iyi geceler — tamam"
    assert KayitEden.gunluk == beklenen
    # panelin yollayacagi bicimde, oldugu gibi yeniden kaydedilebilir
    sunucu._rutin_guncelle("iyi_geceler", {
        "baslik": ozet["baslik"], "tetik": ozet["tetik"],
        "adimlar": ozet["adimlar"]})
    assert json.loads(kopya.read_text(encoding="utf-8"))["iyi_geceler"] == \
        gercek["iyi_geceler"]
    assert rutin.yukle(ornekler.RUTINLER) == gercek     # ornege dokunulmadi
    assert ornekler.hal(rutin.RUTIN_DOSYA) == kullanici_once
