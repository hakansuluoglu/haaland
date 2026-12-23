"""Kroki cizici (ev/arac/kroki_ciz.py): oda tarifinden sunucunun okudugu
iki dosya.

Hakem cizicinin kendi ciktisi degil SUNUCUNUN okuyucusudur: her cizim
kroki.yukle / kroki.plan_temizle'den gecirilir (panelin gorecegi sey odur).
Sorular: (1) tarif -> iki dosya, sunucu bunlari okuyor mu; (2) panelin
sessizce bozdugu durumlar (dolgusuz sekil, beyaz zemin, donusumlu isaret,
uzun ozellik, yazi) uretilmiyor mu; (3) bozuk tarif dosya YAZMADAN ve
anahtar yoluyla mi reddediliyor; (4) `ozel` cihaz misafire sizmiyor mu;
(5) depodaki ornek tarif temiz ciziliyor ve onizlemenin sahte cihazlarina
baglaniyor mu.
"""
import copy
import json

import pytest

from ev import kimlik, kroki
from ev.arac import kroki_ciz

SEKILLER = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path"}


def _tarif(**ek):
    t = {"oda": {"ad": "Salon", "en": 400, "boy": 300},
         "cihazlar": [{"id": "lamba", "ad": "Lamba", "tur": "isik",
                       "x": 100, "y": 50}]}
    t.update(ek)
    return t


def _yaz(tmp_path, tarif, oda="salon"):
    """Tarifi cizer, iki dosyayi tmp_path/<oda>/ altina yazar -> (sonuc, klasor)."""
    sonuc = kroki_ciz.uret(tarif)
    klasor = tmp_path / oda
    klasor.mkdir(parents=True, exist_ok=True)
    kroki_ciz.dosyalari_yaz(sonuc, klasor, oda)
    return sonuc, klasor


def _yukle(tmp_path, tarif, kayit=None, oda="salon", **ek):
    _, klasor = _yaz(tmp_path, tarif, oda)
    return kroki.yukle(klasor, oda, kayit or {}, **ek)


def _dugumler(dugum):
    yield dugum
    for alt in dugum.get("cocuklar", []):
        yield from _dugumler(alt)


def _hata(tarif):
    with pytest.raises(kroki_ciz.TarifHatasi) as h:
        kroki_ciz.uret(tarif)
    return "\n".join(h.value.hatalar)


# --- tarif -> sunucunun okudugu kroki ---

def test_en_kucuk_tarif_sunucunun_okudugu_krokiyi_verir(tmp_path):
    kayit = {"salon_lambasi": {"ad": "Salon lambası", "oda": "Salon",
                               "tur": "isik", "kroki": "lamba"}}
    veri = _yukle(tmp_path, _tarif(), kayit)
    assert veri["oda"] == {"kimlik": "salon", "ad": "Salon"}
    assert veri["cihazlar"] == [{"id": "lamba", "ad": "Lamba", "tur": "isik",
                                 "no": 1, "x": 100, "y": 50,
                                 "kimlik": "salon_lambasi"}]
    x, y, en, boy = veri["gorunum"]
    assert x < 0 and y < 0 and x + en > 400 and y + boy > 300


def test_yazilan_dosyalar_ikidir_ve_adlari_odadan_gelir(tmp_path):
    _, klasor = _yaz(tmp_path, _tarif(), oda="calisma_odasi")
    assert sorted(p.name for p in klasor.iterdir()) == [
        "calisma_odasi-cihazlar.json", "calisma_odasi-plan.svg"]
    veri = json.loads((klasor / "calisma_odasi-cihazlar.json").read_text(
        encoding="utf-8"))
    assert set(veri) == {"_not", "oda", "bolgeler", "cihazlar"}
    assert veri["oda"] == {"ad": "Salon"}
    assert kroki_ciz.URETILDI in veri["_not"]


def test_cizim_tekrarlanabilir():
    a, b = kroki_ciz.uret(_tarif()), kroki_ciz.uret(_tarif())
    assert a["svg"] == b["svg"] and a["cihazlar"] == b["cihazlar"]


def test_dikdortgen_kisaltmasi_koselerle_ayni_cizimi_verir():
    koseli = _tarif(oda={"ad": "Salon", "koseler": [[0, 0], [400, 0],
                                                    [400, 300], [0, 300]]})
    assert kroki_ciz.uret(koseli)["svg"] == kroki_ciz.uret(_tarif())["svg"]


def test_kose_sirasi_ters_de_olsa_duvar_disaridadir(tmp_path):
    """Saat yonu / tersi: duvar kalinligi her zaman odanin DISINA cizilir;
    kapi boslugu da oyle (yoksa bosluk odanin icine duserdi)."""
    duz = [[0, 0], [400, 0], [400, 300], [0, 300]]
    for koseler in (duz, duz[::-1]):
        tarif = _tarif(oda={"ad": "Salon", "koseler": koseler},
                       kapilar=[{"bas": [100, 0], "son": [190, 0]}])
        plan = _yukle(tmp_path, tarif)["plan"]
        bosluk = [d for d in _dugumler(plan) if d["etiket"] == "polygon"
                  and d["oz"]["points"].startswith("100,0 ")][0]
        ysler = [float(n.split(",")[1]) for n in bosluk["oz"]["points"].split()]
        assert min(ysler) < 0 and max(ysler) == 0, koseler


def test_l_bicimli_oda(tmp_path):
    l_oda = {"ad": "Salon", "koseler": [[0, 0], [500, 0], [500, 260],
                                        [320, 260], [320, 420], [0, 420]]}
    tarif = _tarif(oda=l_oda, cihazlar=[
        {"id": "ic", "ad": "İçeride", "tur": "isik", "x": 100, "y": 380},
        {"id": "duvarda", "ad": "Duvarda", "tur": "klima", "x": 500, "y": 100}])
    sonuc, _ = _yaz(tmp_path, tarif)
    assert sonuc["uyarilar"] == []
    disarida = copy.deepcopy(tarif)
    disarida["cihazlar"][0].update(x=420, y=380)     # L'nin kesik kosesi
    uyarilar = kroki_ciz.uret(disarida)["uyarilar"]
    assert len(uyarilar) == 1 and "cihazlar[0]" in uyarilar[0]
    assert "dışında" in uyarilar[0]


# --- panelin sessizce bozdugu seyler uretilmez ---

def _dolu_tarif():
    return _tarif(
        kapilar=[{"bas": [0, 40], "son": [0, 130]},
                 {"bas": [300, 300], "son": [390, 300], "mentese": "son",
                  "acilis": "dis"},
                 {"bas": [400, 200], "son": [400, 290], "tur": "surgulu"},
                 {"bas": [10, 300], "son": [90, 300], "tur": "aciklik"}],
        pencereler=[{"bas": [120, 0], "son": [300, 0]}],
        esyalar=[{"tur": tur, "x": 20 + 45 * n, "y": 150, "en": 40, "boy": 60,
                  "ad": tur} for n, tur in enumerate(kroki_ciz.ESYA_TURLERI)]
        + [{"tur": "masa", "sekil": "yuvarlak", "x": 300, "y": 40, "en": 60,
            "boy": 60, "renk": "ahsap"},
           {"tur": "koltuk", "x": 200, "y": 40, "en": 70, "boy": 70,
            "sirt": "sol", "aci": 30, "renk": "mavi", "ton": "koyu"}])


def test_her_sekil_dolgusunu_acikca_soyler(tmp_path):
    """Panelde `fill` yazilmamis sekil en koyu tonla DOLAR (yay, cizgi bile):
    cizici her sekle dolgu yazar ("none" dahil)."""
    plan = _yukle(tmp_path, _dolu_tarif())["plan"]
    sekiller = [d for d in _dugumler(plan) if d["etiket"] in SEKILLER]
    assert len(sekiller) > 40
    for d in sekiller:
        assert "dolgu" in d, d
    yaylar = [d for d in sekiller if d["etiket"] == "path"]
    assert len(yaylar) == 2 and all(d["dolgu"] == "yok" for d in yaylar)


def test_zemin_ve_duvar_tonlari(tmp_path):
    """Ton 0 panelde gorunmez (dolgusuz): zemin 1, duvar 5 olmali; baska
    hicbir sekil ton 0 ya da 5 dolgu tasimaz."""
    plan = _yukle(tmp_path, _dolu_tarif())["plan"]
    duvar, zemin = plan["cocuklar"][0], plan["cocuklar"][1]
    assert duvar["etiket"] == zemin["etiket"] == "polygon"
    assert duvar["cizgi"] == 5 and zemin["dolgu"] == 1
    assert duvar["oz"]["points"] == zemin["oz"]["points"]
    for d in list(_dugumler(plan))[3:]:
        assert d.get("dolgu") not in (0, 5), d
        assert d.get("cizgi") != 0, d


def test_taban_cizimde_yazi_ve_kimlik_yoktur(tmp_path):
    """Panel yaziyi gizler ama sunucu herkese yollar: esya adlari, cihaz
    adlari taban cizime girmez (yalniz --onizleme cizimindedir)."""
    tarif = _dolu_tarif()
    tarif["cihazlar"].append({"id": "kamera", "ad": "Bebek kamerası",
                              "tur": "kamera", "x": 380, "y": 20,
                              "ozel": True})
    sonuc, klasor = _yaz(tmp_path, tarif)
    plan = kroki.yukle(klasor, "salon", {})["plan"]
    assert all(d["etiket"] not in ("text", "tspan") for d in _dugumler(plan))
    assert "metin" not in json.dumps(plan)
    for ad in ("Bebek", "Lamba", "kanepe"):
        assert ad not in sonuc["svg"], ad


def test_cihaz_isareti_donusumsuz_ust_duzey_gruptur(tmp_path):
    """Yer cizimdeki gruptan okunur: grup ust duzeyde ve donusumsuz olmali."""
    sonuc, klasor = _yaz(tmp_path, _dolu_tarif())
    cizim = kroki.plan_temizle(sonuc["svg"].encode("utf-8"))
    assert cizim["yerler"] == {"lamba": (100.0, 50.0)}
    # JSON'daki x/y bozulsa da yer cizimden gelir
    dosya = klasor / "salon-cihazlar.json"
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    veri["cihazlar"][0].update(x=1, y=1)
    dosya.write_text(json.dumps(veri), encoding="utf-8")
    c = kroki.yukle(klasor, "salon", {})["cihazlar"][0]
    assert (c["x"], c["y"]) == (100, 50)


def test_dondurulmus_esya_grubu_donusum_tasir(tmp_path):
    plan = _yukle(tmp_path, _dolu_tarif())["plan"]
    donuk = [d for d in _dugumler(plan) if d["etiket"] == "g"
             and d["oz"].get("transform")]
    assert [d["oz"]["transform"] for d in donuk] == ["rotate(30 235 75)"]
    assert donuk[0]["cocuklar"]


def test_cok_koseli_odada_ozellik_siniri_asilmaz(tmp_path):
    """4000 karakterden uzun ozelligi sunucu sessizce atar (duvar kaybolur):
    kose sayisi sinirlidir ve sinirdaki cizim butun olarak gecer."""
    n = kroki_ciz.KOSE_SINIRI
    import math
    koseler = [[round(1500 + 1400 * math.cos(2 * math.pi * i / n), 2),
                round(1500 + 1400 * math.sin(2 * math.pi * i / n), 2)]
               for i in range(n)]
    tarif = _tarif(oda={"ad": "Kule", "koseler": koseler},
                   cihazlar=[{"id": "a", "ad": "A", "tur": "isik",
                              "x": 1500, "y": 1500}])
    plan = _yukle(tmp_path, tarif)["plan"]
    for d in plan["cocuklar"][:2]:
        assert len(d["oz"]["points"].split()) == n
    assert "oda.koseler" in _hata(_tarif(oda={
        "ad": "Kule", "koseler": koseler + [[1500, 1500]]}))


def test_renk_tablosu_sunucunun_tonlarina_oturur():
    """Cizicinin sectigi her renk sunucuda hedeflenen tona duser; renk adi
    verilenler renk ipucu tasir, verilmeyenler notrdur."""
    for ton in (1, 2, 3, 4, 5):
        notr = kroki_ciz.renk(ton)
        assert kroki.ton(notr) == ton, (ton, notr)
        assert kroki.renk_ailesi(notr) is None, (ton, notr)
    aileler = {}
    for ad in kroki_ciz.RENKLER:
        for ton in (2, 3, 4):
            r = kroki_ciz.renk(ton, ad)
            assert kroki.ton(r) == ton, (ad, ton, r)
            assert kroki.renk_ailesi(r) is not None, (ad, ton, r)
        aileler[ad] = kroki.renk_ailesi(kroki_ciz.renk(3, ad))[0]
    assert len(set(aileler.values())) == len(kroki_ciz.RENKLER)   # ayirt edilir


# --- kapi, pencere ---

def test_kapi_kanadi_ve_yayi(tmp_path):
    """Menteşe ucu ve acilis yonu: kanat mentese ucundan duvara dik cikar,
    yay kanat ucundan obur pervaza iner."""
    def yay(**kapi):
        tarif = _tarif(kapilar=[dict({"bas": [100, 0], "son": [190, 0]},
                                     **kapi)])
        plan = _yukle(tmp_path, tarif)["plan"]
        return [d for d in _dugumler(plan) if d["etiket"] == "path"][0]["oz"]["d"]

    assert yay() == "M 100 90 A 90 90 0 0 0 190 0"
    assert yay(mentese="son") == "M 190 90 A 90 90 0 0 1 100 0"
    disa = yay(acilis="dis")
    assert disa.startswith("M 100 -") and disa.endswith("190 -%d" % kroki_ciz.DUVAR)


@pytest.mark.parametrize("tur", ["surgulu", "aciklik"])
def test_kanatsiz_kapida_yay_yoktur(tmp_path, tur):
    tarif = _tarif(kapilar=[{"bas": [100, 0], "son": [190, 0], "tur": tur}])
    plan = _yukle(tmp_path, tarif)["plan"]
    assert not [d for d in _dugumler(plan) if d["etiket"] == "path"]


def test_acikliklar_duvarin_ustunde_olmali():
    for anahtar in ("kapilar", "pencereler"):
        metin = _hata(_tarif(**{anahtar: [{"bas": [100, 20], "son": [190, 20]}]}))
        assert anahtar + "[0]" in metin and "duvar" in metin
        # iki uc ayri duvarlarda (kose donuyor)
        metin = _hata(_tarif(**{anahtar: [{"bas": [380, 0], "son": [400, 40]}]}))
        assert anahtar + "[0]" in metin
        metin = _hata(_tarif(**{anahtar: [{"bas": [100, 0], "son": [100, 0]}]}))
        assert anahtar + "[0]" in metin


def test_duvara_yakin_uc_duvara_oturtulur(tmp_path):
    """Olcu hatasi (1 cm) cizimi reddettirmez: uc duvara izdusurulur."""
    tarif = _tarif(pencereler=[{"bas": [100, 1], "son": [200, -1]}])
    plan = _yukle(tmp_path, tarif)["plan"]
    bosluk = [d for d in _dugumler(plan) if d["etiket"] == "polygon"][2]
    assert bosluk["oz"]["points"].startswith("100,0 200,0 ")


def test_kanadi_esyaya_carpan_kapi_uyaridir():
    """Cizimde kanat esyanin ustunden gecer: cizen bakmadan fark etsin.
    Hali ve disari acilan kapi sayilmaz."""
    def uyarilar(esya, **kapi):
        tarif = _tarif(kapilar=[dict({"bas": [100, 0], "son": [190, 0]},
                                     **kapi)], esyalar=[esya])
        return kroki_ciz.uret(tarif)["uyarilar"]

    dolap = {"tur": "dolap", "x": 60, "y": 30, "en": 60, "boy": 40,
             "ad": "gardırop"}
    sonuc = uyarilar(dolap)
    assert len(sonuc) == 1 and "kapilar[0]" in sonuc[0]
    assert "esyalar[0]" in sonuc[0] and "gardırop" in sonuc[0]
    assert uyarilar(dolap, acilis="dis") == []
    assert uyarilar(dolap, tur="surgulu") == []
    assert uyarilar(dict(dolap, tur="hali")) == []
    # kanadin supurdugu ceyrek dairenin disinda (karsi kose): carpmaz
    assert uyarilar(dict(dolap, x=170, y=70, en=30, boy=30)) == []
    assert uyarilar(dict(dolap, x=200)) == []


def test_ust_uste_binen_acikliklar_reddedilir():
    metin = _hata(_tarif(kapilar=[{"bas": [100, 0], "son": [190, 0]}],
                         pencereler=[{"bas": [150, 0], "son": [250, 0]}]))
    assert "pencereler[0]" in metin and "kapilar[0]" in metin


# --- esyalar ---

def test_esya_turleri_ve_sirt_yonu(tmp_path):
    """Her tur cizilir; `sirt` kenari degisince cizim degisir (kanepenin
    arkasi o kenardadir)."""
    for tur in kroki_ciz.ESYA_TURLERI:
        cizimler = set()
        for sirt in kroki_ciz.KENARLAR:
            tarif = _tarif(esyalar=[{"tur": tur, "x": 100, "y": 100, "en": 120,
                                     "boy": 80, "sirt": sirt}])
            plan = _yukle(tmp_path, tarif)["plan"]
            assert len(plan["cocuklar"]) == 3, tur        # duvar, zemin, esya
            cizimler.add(json.dumps(plan["cocuklar"][2], sort_keys=True))
        assert len(cizimler) == (4 if tur in kroki_ciz.YONLU_TURLER else 1), tur


def test_kanepenin_sirti_soylenen_kenardadir(tmp_path):
    def sirt_seridi(sirt):
        tarif = _tarif(esyalar=[{"tur": "kanepe", "x": 100, "y": 100,
                                 "en": 200, "boy": 90, "sirt": sirt}])
        esya = _yukle(tmp_path, tarif)["plan"]["cocuklar"][2]
        return esya["cocuklar"][1]["oz"]              # govdeden sonraki ilk parca

    alt, ust = sirt_seridi("alt"), sirt_seridi("ust")
    assert float(ust["y"]) == 100 and float(ust["width"]) == 200
    assert float(alt["y"]) + float(alt["height"]) == 190
    sol = sirt_seridi("sol")
    assert float(sol["x"]) == 100 and float(sol["height"]) == 90


def test_hali_obur_esyalarin_altina_cizilir(tmp_path):
    tarif = _tarif(esyalar=[
        {"tur": "kanepe", "x": 100, "y": 200, "en": 200, "boy": 90},
        {"tur": "hali", "x": 80, "y": 100, "en": 240, "boy": 160}])
    plan = _yukle(tmp_path, tarif)["plan"]
    hali, kanepe = plan["cocuklar"][2], plan["cocuklar"][3]
    assert hali["cocuklar"][0]["oz"]["width"] == "240"
    assert kanepe["cocuklar"][0]["oz"]["width"] == "200"


def test_odadan_tasan_esya_uyaridir_hata_degil():
    tarif = _tarif(esyalar=[{"tur": "kutu", "x": 350, "y": 100, "en": 120,
                             "boy": 50, "ad": "dolap"}])
    uyarilar = kroki_ciz.uret(tarif)["uyarilar"]
    assert len(uyarilar) == 1 and "esyalar[0]" in uyarilar[0]


@pytest.mark.parametrize("esya, beklenen", [
    ({"tur": "sedir", "x": 1, "y": 1, "en": 5, "boy": 5}, "tur"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 0, "boy": 5}, "en"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": "2 m"}, "boy"),
    ({"tur": "kutu", "x": None, "y": 1, "en": 5, "boy": 5}, "x"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": 5, "sirt": "kuzey"}, "sirt"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": 5, "ton": "siyah"}, "ton"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": 5, "renk": "#ff0000"}, "renk"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": 5, "sekil": "ucgen"}, "sekil"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": 5, "aci": True}, "aci"),
    ({"tur": "kutu", "x": 1, "y": 1, "en": 5, "boy": 5, "renkk": "ahsap"}, "renkk"),
    ("kanepe", "esyalar[0]"),
])
def test_bozuk_esya_anahtar_yoluyla_reddedilir(esya, beklenen):
    metin = _hata(_tarif(esyalar=[esya]))
    assert "esyalar[0]" in metin and beklenen in metin


# --- cihazlar, bolgeler ---

def test_numaralar_sirayla_verilir_ozel_cihaz_sona_gider(tmp_path):
    """Misafirde aradan cikan numara bosluk birakmasin: `ozel` en sonda."""
    tarif = _tarif(cihazlar=[
        {"id": "kamera", "ad": "Kamera", "tur": "kamera", "x": 10, "y": 10,
         "ozel": True},
        {"id": "a", "ad": "A", "tur": "isik", "x": 100, "y": 100},
        {"id": "b", "ad": "B", "tur": "tv", "x": 200, "y": 100}],
        bolgeler=[{"id": "kose", "ad": "Köşe", "cihazlar": ["a", "b"]},
                  {"id": "kamera_kosesi", "ad": "Kamera köşesi",
                   "cihazlar": ["kamera"]}])
    _, klasor = _yaz(tmp_path, tarif)
    herkes = kroki.yukle(klasor, "salon", {})
    assert [(c["id"], c["no"]) for c in herkes["cihazlar"]] == [
        ("a", 1), ("b", 2), ("kamera", 3)]
    misafir = kroki.yukle(klasor, "salon", {}, gizle=set())
    assert [(c["id"], c["no"]) for c in misafir["cihazlar"]] == [
        ("a", 1), ("b", 2)]
    assert [b["id"] for b in misafir["bolgeler"]] == ["kose"]
    assert "amera" not in json.dumps(misafir, ensure_ascii=False)


def test_cikti_jsonu_yalniz_sunucunun_alanlarini_tasir(tmp_path):
    tarif = _tarif(cihazlar=[{"id": "a", "ad": "A", "tur": "isik", "x": 10.5,
                              "y": 20, "not": "priz arkasında"}])
    _, klasor = _yaz(tmp_path, tarif)
    veri = json.loads((klasor / "salon-cihazlar.json").read_text(
        encoding="utf-8"))
    assert veri["cihazlar"] == [{"no": 1, "id": "a", "ad": "A", "tur": "isik",
                                 "x": 10.5, "y": 20}]
    assert "priz" not in json.dumps(veri, ensure_ascii=False)


@pytest.mark.parametrize("cihazlar, beklenen", [
    ([], "cihazlar"),
    ([{"id": "a b", "ad": "A", "tur": "isik", "x": 1, "y": 1}], "cihazlar[0].id"),
    ([{"id": "a" * 41, "ad": "A", "tur": "isik", "x": 1, "y": 1}], "cihazlar[0].id"),
    ([{"id": "a", "ad": "A", "tur": "isik", "x": 1, "y": 1},
      {"id": "a", "ad": "B", "tur": "isik", "x": 2, "y": 2}], "cihazlar[1].id"),
    ([{"id": "a", "ad": "", "tur": "isik", "x": 1, "y": 1}], "cihazlar[0].ad"),
    ([{"id": "a", "ad": "A" * 81, "tur": "isik", "x": 1, "y": 1}], "cihazlar[0].ad"),
    ([{"id": "a", "ad": "A", "tur": "isik", "x": "1", "y": 1}], "cihazlar[0].x"),
    ([{"id": "a", "ad": "A", "tur": "isik", "x": 1}], "cihazlar[0].y"),
    ([{"id": "a", "ad": "A", "tur": "isik", "x": 1, "y": 1, "ozel": "evet"}],
     "cihazlar[0].ozel"),
    ([{"id": "a%d" % n, "ad": "A", "tur": "isik", "x": 1 + n, "y": 1}
      for n in range(kroki.CIHAZ_SINIRI + 1)], "cihazlar"),
])
def test_bozuk_cihaz_anahtar_yoluyla_reddedilir(cihazlar, beklenen):
    assert beklenen in _hata(_tarif(cihazlar=cihazlar))


def test_bilinmeyen_tur_uyaridir(tmp_path):
    """Sunucu turu serbest birakir; panel tanimadigina genel simge cizer."""
    tarif = _tarif(cihazlar=[{"id": "a", "ad": "A", "tur": "akvaryum",
                              "x": 10, "y": 10}])
    sonuc, klasor = _yaz(tmp_path, tarif)
    assert len(sonuc["uyarilar"]) == 1 and "cihazlar[0].tur" in sonuc["uyarilar"][0]
    assert kroki.yukle(klasor, "salon", {})["cihazlar"][0]["tur"] == "akvaryum"


def test_bolge_bilinmeyen_cihazi_gosteremez():
    metin = _hata(_tarif(bolgeler=[{"id": "kose", "ad": "Köşe",
                                    "cihazlar": ["lamba", "yok"]}]))
    assert "bolgeler[0].cihazlar" in metin and "yok" in metin
    metin = _hata(_tarif(bolgeler=[{"id": "a b", "ad": "x", "cihazlar": []}]))
    assert "bolgeler[0].id" in metin
    cok = [{"id": "b%d" % n, "ad": "B", "cihazlar": []}
           for n in range(kroki.BOLGE_SINIRI + 1)]
    assert "bolgeler" in _hata(_tarif(bolgeler=cok))


def test_ayni_noktadaki_cihazlar_uyaridir():
    tarif = _tarif(cihazlar=[
        {"id": "tv", "ad": "TV", "tur": "tv", "x": 100, "y": 10},
        {"id": "soundbar", "ad": "Soundbar", "tur": "ses", "x": 100, "y": 10}])
    uyarilar = kroki_ciz.uret(tarif)["uyarilar"]
    assert len(uyarilar) == 1 and "cihazlar[1]" in uyarilar[0]


# --- oda ---

@pytest.mark.parametrize("oda, beklenen", [
    (None, "oda"),
    ({"en": 400, "boy": 300}, "oda.ad"),
    ({"ad": "Salon"}, "oda"),
    ({"ad": "Salon", "en": 400}, "oda.boy"),
    ({"ad": "Salon", "en": -4, "boy": 300}, "oda.en"),
    ({"ad": "Salon", "en": 4, "boy": 3}, "oda.en"),            # metre yazilmis
    ({"ad": "Salon", "en": 400, "boy": 300, "koseler": [[0, 0]]}, "oda"),
    ({"ad": "Salon", "koseler": [[0, 0], [400, 0]]}, "oda.koseler"),
    ({"ad": "Salon", "koseler": [[0, 0], [400, 0], [400, "x"]]},
     "oda.koseler[2]"),
    ({"ad": "Salon", "koseler": [[0, 0], [400, 0], [0, 300], [400, 300]]},
     "oda.koseler"),                                            # kesisen kenar
    ({"ad": "Salon", "koseler": [[0, 0], [400, 0], [800, 0]]}, "oda.koseler"),
    ({"ad": "Salon", "en": 400, "boy": 300, "duvar": 80}, "oda.duvar"),
    ({"ad": "S" * 81, "en": 400, "boy": 300}, "oda.ad"),
])
def test_bozuk_oda_anahtar_yoluyla_reddedilir(oda, beklenen):
    assert beklenen in _hata(_tarif(oda=oda))


def test_butun_hatalar_birlikte_soylenir():
    metin = _hata(_tarif(
        kapilar=[{"bas": [100, 20], "son": [190, 20]}],
        esyalar=[{"tur": "sedir", "x": 1, "y": 1, "en": 5, "boy": 5}],
        cihazlar=[{"id": "a b", "ad": "A", "tur": "isik", "x": 1, "y": 1}]))
    for yol in ("kapilar[0]", "esyalar[0]", "cihazlar[0].id"):
        assert yol in metin


def test_bilinmeyen_ust_anahtar_reddedilir():
    """Yazim hatasi ("esyalr") sessizce bos oda cizdirmesin."""
    assert "esyalr" in _hata(_tarif(esyalr=[]))
    kroki_ciz.uret(_tarif(_not="serbest not"))        # "_" ile baslayan serbest


def test_uretilmis_dosya_tarif_diye_verilirse_soylenir(tmp_path):
    _, klasor = _yaz(tmp_path, _tarif())
    veri = json.loads((klasor / "salon-cihazlar.json").read_text(
        encoding="utf-8"))
    metin = _hata(veri)
    assert "kroki-cihazlar.json" in metin


# --- komut satiri ---

def _kaynak(tmp_path, tarif=None, oda="salon"):
    klasor = tmp_path / "ev" / oda
    klasor.mkdir(parents=True, exist_ok=True)
    dosya = klasor / (oda + kroki_ciz.KAYNAK_EKI)
    dosya.write_text(json.dumps(tarif or _tarif(), ensure_ascii=False),
                     encoding="utf-8")
    return dosya


def test_komut_iki_dosyayi_kaynagin_yanina_yazar(tmp_path, capsys):
    dosya = _kaynak(tmp_path, oda="yatak")
    assert kroki_ciz.main([str(dosya)], kok=tmp_path / "ev") == 0
    assert sorted(p.name for p in dosya.parent.iterdir()) == [
        "yatak-cihazlar.json", "yatak-kroki-cihazlar.json", "yatak-plan.svg"]
    assert kroki.klasorler(tmp_path / "ev") == {"yatak": dosya.parent}
    assert kroki.yukle(dosya.parent, "yatak", {}) is not None
    cikti = capsys.readouterr().out
    assert "yatak-plan.svg" in cikti and "1 cihaz" in cikti


def test_komut_baska_klasore_baska_oda_adiyla_yazar(tmp_path):
    """Onizleme yalniz `salon` odasini yukler: baska odanin krokisi gecici
    bir klasore salon-... adiyla yazilip orada denenir."""
    dosya = _kaynak(tmp_path, oda="yatak")
    hedef = tmp_path / "onizleme"
    assert kroki_ciz.main([str(dosya), "--cikti", str(hedef), "--oda",
                           "salon"], kok=tmp_path / "ev") == 0
    assert sorted(p.name for p in hedef.iterdir()) == [
        "salon-cihazlar.json", "salon-plan.svg"]
    assert [p.name for p in dosya.parent.iterdir()] == [dosya.name]
    assert kroki.yukle(hedef, "salon", {}) is not None


def test_komut_bozuk_tarifte_dosya_yazmaz(tmp_path, capsys):
    dosya = _kaynak(tmp_path, _tarif(cihazlar=[]))
    assert kroki_ciz.main([str(dosya)], kok=tmp_path / "ev") == 2
    assert [p.name for p in dosya.parent.iterdir()] == [dosya.name]
    assert "cihazlar" in capsys.readouterr().err
    dosya.write_text("{bozuk", encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=tmp_path / "ev") == 2
    assert kroki_ciz.main([str(tmp_path / "yok.json")], kok=tmp_path) == 2
    hata = capsys.readouterr().err
    assert "JSON" in hata and "yok.json" in hata


def test_komut_eski_cizimi_bozuk_tarifle_ezmez(tmp_path):
    dosya = _kaynak(tmp_path)
    assert kroki_ciz.main([str(dosya)], kok=tmp_path / "ev") == 0
    onceki = (dosya.parent / "salon-plan.svg").read_bytes()
    dosya.write_text(json.dumps(_tarif(oda={"ad": "Salon"})), encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=tmp_path / "ev") == 2
    assert (dosya.parent / "salon-plan.svg").read_bytes() == onceki


@pytest.mark.parametrize("ad", ["salon.json", "Salon-kroki-cihazlar.json",
                                "a b-kroki-cihazlar.json",
                                "a" * 31 + "-kroki-cihazlar.json"])
def test_komut_oda_kimligini_dosya_adindan_alir(tmp_path, ad, capsys):
    dosya = tmp_path / ad
    dosya.write_text(json.dumps(_tarif()), encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=tmp_path) == 2
    assert "--oda" in capsys.readouterr().err
    assert kroki_ciz.main([str(dosya), "--oda", "salon", "--cikti",
                           str(tmp_path / "c")], kok=tmp_path) == 0


def test_komut_klasor_adi_odayla_ayni_degilse_uyarir(tmp_path, capsys):
    """Sunucu ev/<oda>/<oda>-... arar: baska adli klasordeki cizimi bulamaz."""
    dosya = tmp_path / "ev" / "oturma" / "salon-kroki-cihazlar.json"
    dosya.parent.mkdir(parents=True)
    dosya.write_text(json.dumps(_tarif()), encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=tmp_path / "ev") == 0
    assert "oturma" in capsys.readouterr().out


def test_yeni_oda_klasoru_ve_bos_tarif(tmp_path, capsys):
    kok = tmp_path / "ev"
    kok.mkdir()
    assert kroki_ciz.main(["--yeni", "Çalışma odası", "--olcu", "420x310"],
                          kok=kok) == 0
    dosya = kok / "calisma_odasi" / "calisma_odasi-kroki-cihazlar.json"
    tarif = json.loads(dosya.read_text(encoding="utf-8"))
    assert tarif["oda"] == {"ad": "Çalışma odası", "en": 420, "boy": 310}
    assert str(dosya) in capsys.readouterr().out
    # bos tarif cizilemez (cihaz yok) ama cihaz eklenince cizilir
    assert kroki_ciz.main([str(dosya)], kok=kok) == 2
    tarif["cihazlar"] = [{"id": "a", "ad": "A", "tur": "isik", "x": 9, "y": 9}]
    dosya.write_text(json.dumps(tarif), encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=kok) == 0
    # var olanin ustune yazmaz
    assert kroki_ciz.main(["--yeni", "Çalışma odası"], kok=kok) == 2
    assert json.loads(dosya.read_text(encoding="utf-8")) == tarif
    # kayit varsa ve o adla oda yoksa kayittaki odalar soylenir
    (kok / "cihazlar.json").write_text(json.dumps(KAYIT), encoding="utf-8")
    capsys.readouterr()
    assert kroki_ciz.main(["--yeni", "Yatak"], kok=kok) == 0
    cikti = capsys.readouterr().out
    assert "UYARI" in cikti and "yatak_odasi" in cikti
    assert kroki_ciz.main(["--yeni", "Yatak odası"], kok=kok) == 0
    assert "UYARI" not in capsys.readouterr().out
    for kotu in ("😀", "!!!"):
        assert kroki_ciz.main(["--yeni", kotu], kok=kok) == 2
    assert kroki_ciz.main(["--yeni", "Oda", "--olcu", "4x3m"], kok=kok) == 2


def test_yeni_kayit_durumunu_uc_ayri_satirla_soyler(tmp_path, capsys):
    """Kayit yok / kayitta bu oda var / kayitta bu oda yok: uc ayri cumle.
    (Kayit yokken "kayittaki oda degeri sadelesmeli" demek, okuyana odanin
    denetlendigini dusundururdu.)"""
    kok = tmp_path / "ev"
    kok.mkdir()
    assert kroki_ciz.main(["--yeni", "Yatak odası"], kok=kok) == 0
    cikti = capsys.readouterr().out
    assert "kayıt yok" in cikti and '"yatak_odasi"' in cikti
    assert "UYARI" not in cikti and "kayıtta var" not in cikti
    (kok / "cihazlar.json").write_text(json.dumps(KAYIT), encoding="utf-8")
    assert kroki_ciz.main(["--yeni", "Salon"], kok=kok) == 0
    cikti = capsys.readouterr().out
    assert 'oda kimliği "salon" kayıtta var (3 cihaz)' in cikti
    assert "UYARI" not in cikti and "kayıt yok" not in cikti
    assert kroki_ciz.main(["--yeni", "Mutfak"], kok=kok) == 0
    cikti = capsys.readouterr().out
    assert 'UYARI: kayıtta "mutfak" odasında cihaz yok' in cikti
    assert "kayıttaki odalar: salon, yatak_odasi" in cikti


def test_yeni_oda_kimligi_sunucununkiyle_aynidir(tmp_path):
    """Klasor adi = sunucunun oda kimligi (kimlik.sade, 30 karakter)."""
    kok = tmp_path / "ev"
    kok.mkdir()
    uzun = "Çok uzun adlı misafir yatak odası ve giyinme bölümü"
    assert kroki_ciz.main(["--yeni", uzun], kok=kok) == 0
    assert [p.name for p in kok.iterdir()] == [kimlik.sade(uzun, 30)]


def test_onizleme_cizimi_yazi_ve_olcu_tasir(tmp_path):
    dosya = _kaynak(tmp_path, _dolu_tarif())
    assert kroki_ciz.main([str(dosya), "--onizleme"], kok=tmp_path / "ev",
                          tarayici=None) == 0
    adlar = sorted(p.name for p in dosya.parent.iterdir())
    assert adlar == ["salon-cihazlar.json", "salon-kroki-cihazlar.json",
                     "salon-plan.svg", "salon-ustten.svg"]
    ustten = (dosya.parent / "salon-ustten.svg").read_text(encoding="utf-8")
    for metin in ("Salon", "400 cm", "300 cm", "Lamba", "kanepe"):
        assert metin in ustten, metin
    import xml.etree.ElementTree as ET
    ET.fromstring(ustten)                             # gecerli XML


def _etiket(ustten, ad):
    """Onizleme cizimindeki esya adinin (x, y, yazi boyu) degerleri."""
    import re
    es = re.search(r'<text x="([-0-9.]+)" y="([-0-9.]+)" font-size="([0-9.]+)"'
                   r'[^>]*>%s</text>' % re.escape(ad), ustten)
    assert es, ad
    return tuple(float(v) for v in es.groups())


def _isaretin_altinda(etiket, cihaz, ad):
    x, y, boyut = etiket
    yari = len(ad) * boyut * 0.3 + kroki_ciz.ISARET_YARICAPI
    return (abs(cihaz["x"] - x) < yari
            and abs(cihaz["y"] - (y - boyut * 0.35)) < kroki_ciz.ISARET_YARICAPI)


def test_onizlemede_kucuk_esyanin_adi_isaretin_altinda_kalmaz():
    """Komodin + ustunde lamba: esya isaretten buyuk degil, ad kutunun icine
    sigmaz. Ad kutunun DISINA (odanin icinde kalan yana) yazilir."""
    lamba = {"id": "lamba", "ad": "Lamba", "tur": "isik", "x": 108, "y": 20}
    ustte = {"tur": "kutu", "x": 88, "y": 0, "en": 40, "boy": 40,
             "ad": "nightstand"}
    ustten = kroki_ciz.uret(_tarif(esyalar=[ustte], cihazlar=[lamba]))["ustten"]
    etiket = _etiket(ustten, "nightstand")
    assert not _isaretin_altinda(etiket, lamba, "nightstand")
    assert etiket[1] > 40                      # kutunun altinda, duvarda degil
    # alt duvara dayali esyada ad kutunun ustune cikar (alti duvar)
    lamba = dict(lamba, y=280)
    altta = dict(ustte, y=260)
    ustten = kroki_ciz.uret(_tarif(esyalar=[altta], cihazlar=[lamba]))["ustten"]
    etiket = _etiket(ustten, "nightstand")
    assert not _isaretin_altinda(etiket, lamba, "nightstand")
    assert 0 < etiket[1] < 260


def test_onizlemede_esyanin_adi_ustundeki_esyanin_altinda_kalmaz():
    """TV sehpasi + ustunde ince koyu ekran + ekranda TV isareti: sehpanin
    adi ekranin ustune yazilmaz (koyu seritte okunmazdi); sehpanin icinde
    bos yer yoksa hemen disina yazilir."""
    sehpa = {"tur": "kutu", "x": 20, "y": 70, "en": 45, "boy": 160,
             "ad": "TV unit"}
    ekran = {"tur": "kutu", "x": 30, "y": 90, "en": 8, "boy": 120,
             "ton": "koyu"}
    tv = {"id": "tv", "ad": "Televizyon", "tur": "tv", "x": 34, "y": 150}
    ustten = kroki_ciz.uret(_tarif(esyalar=[sehpa, ekran],
                                   cihazlar=[tv]))["ustten"]
    x, y, boyut = _etiket(ustten, "TV unit")
    orta, yari_en, yari_boy = y - boyut * 0.35, 7 * boyut * 0.3, boyut * 0.6
    assert not (x - yari_en < 38 and x + yari_en > 30
                and orta - yari_boy < 210 and orta + yari_boy > 90)
    assert not _isaretin_altinda((x, y, boyut), tv, "TV unit")


def test_onizlemede_isaretsiz_esyanin_adi_ortasindadir():
    esya = {"tur": "kutu", "x": 88, "y": 0, "en": 40, "boy": 40, "ad": "komodin"}
    ustten = kroki_ciz.uret(_tarif(esyalar=[esya]))["ustten"]
    x, y, _ = _etiket(ustten, "komodin")
    assert x == 108 and 15 < y < 30


def test_onizleme_png_tarayici_varsa_cizilir(tmp_path, capsys):
    dosya = _kaynak(tmp_path)
    cagrilar = []

    def sahte(svg, png, en, boy):
        cagrilar.append((svg.name, png.name, en > 0 and boy > 0))
        png.write_bytes(b"PNG")
        return True

    assert kroki_ciz.main([str(dosya), "--onizleme"], kok=tmp_path / "ev",
                          tarayici=sahte) == 0
    assert cagrilar == [("salon-ustten.svg", "salon-ustten.png", True)]
    assert "salon-ustten.png" in capsys.readouterr().out


def test_onizlemede_ozel_cihazin_adi_yazar_ama_taban_cizimde_yazmaz(tmp_path):
    """Onizleme sahibi icindir (sunucu okumaz); taban cizim herkese gider."""
    tarif = _tarif(cihazlar=[
        {"id": "lamba", "ad": "Lamba", "tur": "isik", "x": 100, "y": 50},
        {"id": "kamera", "ad": "Bebek kamerası", "tur": "kamera", "x": 380,
         "y": 20, "ozel": True}])
    dosya = _kaynak(tmp_path, tarif)
    assert kroki_ciz.main([str(dosya), "--onizleme"], kok=tmp_path / "ev",
                          tarayici=None) == 0
    assert "Bebek" in (dosya.parent / "salon-ustten.svg").read_text("utf-8")
    assert "Bebek" not in (dosya.parent / "salon-plan.svg").read_text("utf-8")


# --- kayda baglama raporu ---

KAYIT = {
    "salon_lambasi": {"ad": "Salon lambası", "oda": "Salon", "tur": "isik",
                      "kroki": "lamba"},
    "tv": {"ad": "Televizyon", "oda": "salon", "tur": "tv"},
    "eski": {"ad": "Eski", "oda": "Salon", "tur": "isik", "kroki": "sokuldu"},
    "gece": {"ad": "Gece lambası", "oda": "Yatak odası", "tur": "isik",
             "kroki": "lamba"},
}


def test_baglama_raporu(tmp_path):
    tarif = _tarif(cihazlar=[
        {"id": "lamba", "ad": "Lamba", "tur": "isik", "x": 100, "y": 50},
        {"id": "tv", "ad": "TV", "tur": "tv", "x": 200, "y": 10}])
    _, klasor = _yaz(tmp_path, tarif)
    rapor = kroki_ciz.baglama_raporu(klasor, "salon", KAYIT)
    assert rapor["bagli"] == {"lamba": "salon_lambasi"}
    # kimlikler ayni olsa da "kroki" alani yazilmadikca baglanmaz
    assert rapor["bagsiz"] == ["tv"]
    assert rapor["krokisiz_kayitlar"] == ["tv"]
    assert rapor["olmayan_isaret"] == {"eski": "sokuldu"}
    assert rapor["odalar"] == ["salon", "yatak_odasi"]


def test_komut_baglama_raporunu_yazar(tmp_path, capsys):
    kok = tmp_path / "ev"
    dosya = _kaynak(tmp_path)
    (kok / "cihazlar.json").write_text(json.dumps(KAYIT), encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=kok) == 0
    cikti = capsys.readouterr().out
    assert "lamba" in cikti and "salon_lambasi" in cikti
    assert '"kroki"' in cikti and "sokuldu" in cikti
    # kayitta bu odada cihaz yoksa klasor adi yanlis olabilir: odalari soyle
    dosya = _kaynak(tmp_path, oda="oturma")
    assert kroki_ciz.main([str(dosya)], kok=kok) == 0
    cikti = capsys.readouterr().out
    assert "yatak_odasi" in cikti and "oturma" in cikti


def test_komut_kayit_yoksa_ya_da_bozuksa_yine_cizer(tmp_path, capsys):
    kok = tmp_path / "ev"
    dosya = _kaynak(tmp_path)
    assert kroki_ciz.main([str(dosya)], kok=kok) == 0
    (kok / "cihazlar.json").write_text("{bozuk", encoding="utf-8")
    assert kroki_ciz.main([str(dosya)], kok=kok) == 0
    assert (dosya.parent / "salon-plan.svg").is_file()


# --- depodaki ornek ---

ORNEK = kroki_ciz.KOK / "salon" / "salon-kroki-cihazlar.ornek.json"


def test_ornek_tarif_uyarisiz_cizilir(tmp_path):
    tarif = json.loads(ORNEK.read_text(encoding="utf-8"))
    sonuc, klasor = _yaz(tmp_path, tarif)
    assert sonuc["uyarilar"] == []
    veri = kroki.yukle(klasor, "salon", {})
    assert veri["oda"]["ad"] == "Salon"
    assert len(veri["cihazlar"]) == len(tarif["cihazlar"]) >= 8
    assert len(veri["bolgeler"]) >= 2
    assert all(c["x"] is not None for c in veri["cihazlar"])
    # ornek her ozelligi gostersin: koseli oda, uc kapi turu, pencere
    assert "koseler" in tarif["oda"] and len(tarif["oda"]["koseler"]) >= 6
    assert {k.get("tur", "kapi") for k in tarif["kapilar"]} >= {"kapi", "surgulu"}
    assert tarif["pencereler"]
    assert len({e["tur"] for e in tarif["esyalar"]}) >= 6


def test_ornek_tarif_onizlemenin_sahte_cihazlarina_baglanir(tmp_path):
    """`python -m ev.panel_demo --salon <klasor>` ile ornek denenince
    isaretler tiklanabilir olmali: onizlemenin salon cihazlarinin "kroki"
    kimlikleri ornek tarifte bulunur; bagsiz isaret de gosterilir."""
    from ev import panel_demo
    tarif = json.loads(ORNEK.read_text(encoding="utf-8"))
    _, klasor = _yaz(tmp_path, tarif)
    kayit = {k: c for k, (c, _) in panel_demo.TANIMLAR.items()}
    rapor = kroki_ciz.baglama_raporu(klasor, "salon", kayit)
    assert rapor["olmayan_isaret"] == {}
    assert len(rapor["bagli"]) >= 8
    assert len(rapor["bagsiz"]) == 1          # "henüz bağlı değil" hali gorunsun


def test_cihaz_turleri_panelin_simge_turleriyle_ayni():
    """"Panelin tanidigi tur" listesi panel.html TUR_IKONU anahtarlari (+
    genel simgeli "diger"): panel yeni bir tur ogrenince (priz) arac da
    uyarmayi birakir."""
    import re
    sayfa = (kroki_ciz.KOK / "panel.html").read_text(encoding="utf-8")
    blok = re.search(r"const TUR_IKONU = \{(.*?)\};", sayfa, re.S).group(1)
    assert set(kroki_ciz.CIHAZ_TURLERI) == (
        set(re.findall(r"(\w+):", blok)) | {"diger"})
