"""Oda krokisi: ev/<oda>/ klasorundeki cizim panele nasil verilir.

Sorular: (1) yalniz sabit adli iki dosya mi okunuyor, (2) SVG'den sayfaya
gecen her sey izin listesinden mi (betik, olay ozniteligi, dis kaynak yok),
(3) krokideki eski 'sistem' metinleri (IP'ler) disari siziyor mu,
(4) klasor/dosya yoksa panel eskisi gibi mi calisiyor, (5) ikinci bir odanin
krokisi kod degismeden eklenebiliyor mu.
"""
import http.client
import json
import shutil
import threading

import pytest

from ev import kroki, saglik, sunucu

ORNEK = sunucu.KOK / "tests" / "veri" / "salon"
SIR = "COK-GIZLI-ANAHTAR-123"


class SahteSurucu:
    def eylem(self, ad, deger=None):
        return {"acik": True} if ad == "durum" else None

    def saglik(self):
        pass


def _cihaz(ad, kroki_kimligi=None):
    c = {"ad": ad, "oda": "salon", "tur": "isik", "surucu": "wiz",
         "adres": "10.11.12.13", "takma_adlar": []}
    if kroki_kimligi:
        c["kroki"] = kroki_kimligi
    return c


CIHAZLAR = {"tv_sol": _cihaz("TV solu ışığı", "tv_sol_lamba"),
            "ayna": _cihaz("Mirror", "ayna_lambasi"),
            "krokisiz": _cihaz("Salon tavanı"),
            "yatak_isik": dict(_cihaz("Gece lambası", "tv_sol_lamba"),
                               oda="Yatak odası")}


def _yukle(klasor=ORNEK, cihazlar=CIHAZLAR, **ek):
    return kroki.yukle(klasor, "salon", cihazlar, **ek)


def _dugumler(dugum):
    yield dugum
    for alt in dugum.get("cocuklar", []):
        yield from _dugumler(alt)


def _kopya(tmp_path):
    hedef = tmp_path / "salon"
    shutil.copytree(ORNEK, hedef)
    return hedef


# --- dosyadan okuma ---

def test_ornek_kroki_okunur():
    veri = _yukle()
    assert veri["oda"] == {"kimlik": "salon", "ad": "Salon"}
    assert [b["id"] for b in veri["bolgeler"]] == [
        "tv_kosesi", "klima_duvari", "ayna_rafi", "calisma"]
    cihazlar = {c["id"]: c for c in veri["cihazlar"]}
    assert cihazlar["tv"]["ad"] == "Televizyon"
    assert cihazlar["tv"]["no"] == 4 and cihazlar["tv"]["tur"] == "tv"
    assert veri["plan"]["etiket"] == "svg"
    assert veri["gorunum"] == [-20, -20, 440, 340]


def test_cihaz_yeri_cizimden_okunur_yoksa_jsondan():
    """Cizimdeki isaret JSON'daki x/y'den kaydirilmis olabilir (ust uste
    binmesin diye): gosterim icin cizimdeki yer esastir."""
    cihazlar = {c["id"]: c for c in _yukle()["cihazlar"]}
    assert (cihazlar["tv"]["x"], cihazlar["tv"]["y"]) == (17, 155)   # SVG
    assert (cihazlar["klima"]["x"], cihazlar["klima"]["y"]) == (205, 17)
    # cizimde grubu olmayan cihaz: JSON'daki yer
    t = cihazlar["temizleyici_salon"]
    assert (t["x"], t["y"]) == (300, 45)


def test_yeri_bilinmeyen_cihaz_yersiz_doner(tmp_path):
    klasor = _kopya(tmp_path)
    dosya = klasor / "salon-cihazlar.json"
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    veri["cihazlar"].append({"id": "kamera", "ad": "Kamera", "tur": "kamera",
                             "x": "sol", "y": None})
    dosya.write_text(json.dumps(veri), encoding="utf-8")
    kamera = [c for c in _yukle(klasor)["cihazlar"] if c["id"] == "kamera"][0]
    assert kamera["x"] is None and kamera["y"] is None
    assert kamera["tur"] == "kamera" and kamera["kimlik"] is None


def test_baska_odanin_cihazi_bu_krokiye_eslenmez():
    """"kroki" kimligi oda icinde gecerlidir: yatak odasindaki cihaz salon
    krokisindeki ayni adli isarete baglanmaz."""
    cihazlar = {c["id"]: c for c in _yukle()["cihazlar"]}
    assert cihazlar["tv_sol_lamba"]["kimlik"] == "tv_sol"
    yalniz_yatak = {"yatak_isik": CIHAZLAR["yatak_isik"]}
    cihazlar = {c["id"]: c for c in _yukle(cihazlar=yalniz_yatak)["cihazlar"]}
    assert cihazlar["tv_sol_lamba"]["kimlik"] is None


def test_oda_kimligi_dosya_adini_belirler(tmp_path):
    """Ikinci oda: ev/<oda>/<oda>-cihazlar.json + <oda>-plan.svg."""
    klasor = tmp_path / "yatak_odasi"
    shutil.copytree(ORNEK, klasor)
    (klasor / "salon-cihazlar.json").rename(klasor / "yatak_odasi-cihazlar.json")
    (klasor / "salon-plan.svg").rename(klasor / "yatak_odasi-plan.svg")
    veri = kroki.yukle(klasor, "yatak_odasi", CIHAZLAR)
    assert veri["oda"]["kimlik"] == "yatak_odasi"
    cihazlar = {c["id"]: c for c in veri["cihazlar"]}
    assert cihazlar["tv_sol_lamba"]["kimlik"] == "yatak_isik"
    assert kroki.yukle(klasor, "salon", CIHAZLAR) is None
    for kotu in ("../salon", "salon/..", "", "Salon", "a" * 31, "a.b"):
        assert kroki.yukle(klasor, kotu, CIHAZLAR) is None, kotu


def test_klasorler_krokisi_olan_odalari_bulur(tmp_path):
    shutil.copytree(ORNEK, tmp_path / "salon")
    (tmp_path / "tests").mkdir()                       # kroki degil
    (tmp_path / "bos_oda").mkdir()
    (tmp_path / "Buyuk").mkdir()
    (tmp_path / "Buyuk" / "Buyuk-cihazlar.json").write_text("{}")
    (tmp_path / "salon-cihazlar.json").write_text("{}")  # klasor degil
    assert kroki.klasorler(tmp_path) == {"salon": tmp_path / "salon"}
    assert kroki.klasorler(tmp_path / "yok") == {}


def test_kayit_kimligi_kroki_alanindan_eslenir():
    """Krokideki kimlik kayittakiyle AYNI DEGIL: eslesme cihazlar.json'daki
    "kroki" alanidir. Kayitta karsiligi olmayan cihaz kimliksiz doner
    (panelde "henüz bağlı değil")."""
    veri = _yukle()
    cihazlar = {c["id"]: c for c in veri["cihazlar"]}
    assert cihazlar["tv_sol_lamba"]["kimlik"] == "tv_sol"
    assert cihazlar["ayna_lambasi"]["kimlik"] == "ayna"
    for bagsiz in ("ps5", "klima", "tv", "temizleyici_salon"):
        assert cihazlar[bagsiz]["kimlik"] is None, bagsiz


def test_surucusu_olmayan_kayit_bagli_sayilmaz():
    veri = _yukle(bagli=["ayna"])
    cihazlar = {c["id"]: c for c in veri["cihazlar"]}
    assert cihazlar["ayna_lambasi"]["kimlik"] == "ayna"
    assert cihazlar["tv_sol_lamba"]["kimlik"] is None


def test_sistem_metinleri_ve_bilinmeyen_alanlar_verilmez():
    """Krokinin 'sistem' alani eski IP'ler tasiyor; yalniz izinli alanlar
    gecer."""
    veri = _yukle()
    metin = json.dumps(veri, ensure_ascii=False)
    assert "192.0.2." not in metin and "sistem" not in metin
    assert "_not" not in metin and '"duvar"' not in metin
    assert "uzun_kenar" not in metin
    for c in veri["cihazlar"]:
        assert set(c) <= {"id", "ad", "tur", "no", "x", "y", "kimlik"}
    for b in veri["bolgeler"]:
        assert set(b) == {"id", "ad", "cihazlar"}


def test_cihaz_isaretleri_taban_cizime_girmez():
    """Isareti panel canli duruma gore kendi cizer; cizimdeki sabit isaret
    (yanik gorunen lamba halesi vb.) tabana girmez, kimlik de tasinmaz."""
    veri = _yukle()
    metin = json.dumps(veri["plan"])
    assert "cihaz-" not in metin and '"id"' not in metin
    # ornek cizimde 5 taban sekli + 2 yazi var, 8 cihaz grubu atildi
    assert len(list(_dugumler(veri["plan"]))) == 1 + 7


def test_renkler_tona_cevrilir():
    """Cizimin kendi renkleri gecmez: 0 (en acik) .. 5 (en koyu) ton."""
    assert kroki.ton("#FFFFFF") == 0 and kroki.ton("white") == 0
    assert kroki.ton("#F6F1E8") == 1
    assert kroki.ton("#2F2F2F") == 5 and kroki.ton("#000") == 5
    assert kroki.ton("none") == "yok" and kroki.ton(" None ") == "yok"
    assert kroki.ton("url(#x)") == kroki.ORTA_TON
    assert kroki.ton("rgb(1,2,3)") == kroki.ORTA_TON
    tonlar = [kroki.ton("#%02x%02x%02x" % (v, v, v)) for v in range(256)]
    assert tonlar == sorted(tonlar, reverse=True) and set(tonlar) == set(range(6))
    veri = _yukle()
    zemin = veri["plan"]["cocuklar"][1]
    assert zemin["dolgu"] == 1 and zemin["cizgi"] == 5
    assert "fill" not in zemin["oz"] and "stroke" not in zemin["oz"]
    assert "#" not in json.dumps(veri["plan"])


def test_renk_ailesi_ipucu():
    """Renkli sekiller taninsin diye (sari puf, yesil bitki) tonun yaninda
    kaba bir renk ipucu gider: [aci/10 (0..35), doygunluk (1 soluk | 2 canli)].
    Rengin kendisi yine gecmez; gri/beyaz/bej icin ipucu yoktur."""
    assert kroki.renk_ailesi("#E3B64C") == [4, 2]        # hardal puf
    assert kroki.renk_ailesi("#B39580") == [2, 1]        # kahve berjer
    assert kroki.renk_ailesi("#9CC98A") == [10, 1]       # bitki
    assert kroki.renk_ailesi("#7FA7C2") == [20, 1]       # pencere cizgisi
    assert kroki.renk_ailesi("#E8722E") == [2, 2]        # turuncu perde
    assert kroki.renk_ailesi("#f00") == [0, 2]
    for notr in ("#FFFFFF", "#F6F1E8", "#7D7D7D", "#2F2F2F", "#000", "none",
                 "url(#x)", "rgb(200,0,0)", "red", ""):
        assert kroki.renk_ailesi(notr) is None, notr
    for v in range(0, 0x1000000, 4099):                  # her renk: sinirlar icinde
        r = kroki.renk_ailesi("#%06x" % v)
        assert r is None or (0 <= r[0] <= 35 and r[1] in (1, 2)
                             and all(type(x) is int for x in r))
    veri = _yukle()
    unite = veri["plan"]["cocuklar"][2]
    assert unite["dolgu"] == 2 and unite["dolgu_renk"] == [4, 1]
    assert unite["cizgi_renk"] == [4, 1]
    zemin = veri["plan"]["cocuklar"][1]
    assert "dolgu_renk" not in zemin and "cizgi_renk" not in zemin
    assert "#" not in json.dumps(veri["plan"])


@pytest.mark.parametrize("eksik", ["salon-cihazlar.json", "salon-plan.svg"])
def test_dosya_eksikse_kroki_yok(tmp_path, eksik):
    klasor = _kopya(tmp_path)
    (klasor / eksik).unlink()
    assert _yukle(klasor) is None


def test_klasor_yoksa_kroki_yok(tmp_path):
    assert _yukle(tmp_path / "yok") is None


@pytest.mark.parametrize("icerik", [
    "{bozuk", "[1, 2]", '{"cihazlar": "x"}', '{"cihazlar": []}', ""])
def test_bozuk_json_kroki_yok(tmp_path, icerik):
    klasor = _kopya(tmp_path)
    (klasor / "salon-cihazlar.json").write_text(icerik, encoding="utf-8")
    assert _yukle(klasor) is None


@pytest.mark.parametrize("icerik", [
    "<svg", "", "<html><body/></html>",
    '<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>',       # viewBox yok
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 0 10"/>',
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="a b c d"/>',
    '<svg viewBox="0 0 10 10"><rect/></svg>',                      # ad alani yok
])
def test_bozuk_svg_kroki_yok(tmp_path, icerik):
    klasor = _kopya(tmp_path)
    (klasor / "salon-plan.svg").write_text(icerik, encoding="utf-8")
    assert _yukle(klasor) is None


def test_buyuk_dosyalar_okunmaz(tmp_path):
    klasor = _kopya(tmp_path)
    svg = klasor / "salon-plan.svg"
    svg.write_text(svg.read_text(encoding="utf-8").replace(
        "</svg>", "<!--" + "x" * kroki.SVG_SINIRI + "--></svg>"),
        encoding="utf-8")
    assert _yukle(klasor) is None


def test_kotu_kimlikli_cihaz_ve_bolge_atlanir(tmp_path):
    klasor = _kopya(tmp_path)
    dosya = klasor / "salon-cihazlar.json"
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    veri["cihazlar"] += [{"id": "../gizli", "ad": "x"}, {"id": 7, "ad": "y"},
                         {"ad": "kimliksiz"}, "metin",
                         {"id": "tv", "ad": "ikinci tv"}]
    veri["bolgeler"] += [{"id": "a b", "ad": "kotu", "cihazlar": ["tv"]},
                         {"id": "yeni", "ad": "Yeni",
                          "cihazlar": ["tv", "olmayan", 5]}]
    dosya.write_text(json.dumps(veri), encoding="utf-8")
    sonuc = _yukle(klasor)
    kimlikler = [c["id"] for c in sonuc["cihazlar"]]
    assert len(kimlikler) == len(set(kimlikler)) == 9
    assert sonuc["bolgeler"][-1] == {"id": "yeni", "ad": "Yeni",
                                     "cihazlar": ["tv"]}
    assert all(b["id"] != "a b" for b in sonuc["bolgeler"])


# --- SVG temizligi ---

def _plan(govde, kok_ozellikleri=""):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" '
           'xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10" %s>'
           '%s</svg>' % (kok_ozellikleri, govde))
    sonuc = kroki.plan_temizle(svg.encode("utf-8"))
    return sonuc and sonuc["plan"]


KOTU_PARCALAR = [
    "<script>alert(1)</script>",
    '<script xlink:href="http://kotu.example/x.js"/>',
    '<style>rect{fill:url(http://kotu.example/a)}</style>',
    '<foreignObject><body xmlns="http://www.w3.org/1999/xhtml">'
    '<img src="x" onerror="alert(1)"/></body></foreignObject>',
    '<image xlink:href="http://kotu.example/a.png" width="5" height="5"/>',
    '<image href="data:image/svg+xml;base64,AAAA"/>',
    '<use xlink:href="http://kotu.example/a.svg#x"/>',
    '<a xlink:href="javascript:alert(1)"><rect width="5" height="5"/></a>',
    '<animate attributeName="x" values="0;1"/>',
    '<set attributeName="onclick" to="alert(1)"/>',
    '<iframe src="http://kotu.example"/>',
    '<rect width="5" height="5" onclick="alert(1)" onload="alert(2)"/>',
    '<rect width="5" height="5" style="fill:url(http://kotu.example/a)"/>',
    '<rect width="5" height="5" fill="url(http://kotu.example/a)"/>',
    '<rect width="5" height="5" fill="URL( #x )"/>',
    '<rect width="5" height="5" filter="url(#f)" mask="url(#m)" class="x"/>',
    '<rect width="5" height="5" xlink:href="http://kotu.example"/>',
    '<g id="baska"><rect id="uyari" width="1" height="1"/></g>',
    '<g id="cihaz-../x"><circle cx="1" cy="1" r="1"/></g>',
    '<g id="cihaz-x" onclick="alert(1)"><script>alert(1)</script></g>',
    '<rect width="5" height="5" font-family="x, url(http://kotu.example)"/>',
    '<rect width="5" height="5" transform="url(http://kotu.example)"/>',
    '<path d="M0 0 javascript:alert(1)"/>',
    '<text x="1" y="1" onmouseover="alert(1)">yazi</text>',
    '<html xmlns="http://www.w3.org/1999/xhtml"><script>alert(1)</script></html>',
]


@pytest.mark.parametrize("parca", KOTU_PARCALAR)
def test_svg_yalniz_izinli_etiket_ve_ozellik_tasir(parca):
    plan = _plan(parca + '<rect x="1" y="2" width="3" height="4" fill="#fff"/>')
    metin = json.dumps(plan)
    for yasak in ("script", "alert", "kotu.example", "javascript", "onclick",
                  "onload", "onerror", "onmouseover", "href", "style", "url",
                  "foreignObject", "iframe", "animate", "filter", "mask",
                  "class", "data:", "baska", "uyari", ".."):
        assert yasak not in metin, yasak
    for d in _dugumler(plan):
        assert d["etiket"] in kroki.IZINLI_ETIKETLER | {"svg"}
        assert set(d["oz"]) <= kroki.IZINLI_OZELLIKLER
        assert set(d) <= {"etiket", "oz", "dolgu", "cizgi", "dolgu_renk",
                          "cizgi_renk", "metin", "cocuklar"}
    # zararsiz kardes dugum yerinde
    assert any(d["etiket"] == "rect" and d.get("dolgu") == 0
               and d["oz"] == {"x": "1", "y": "2", "width": "3", "height": "4"}
               for d in _dugumler(plan))


def test_svg_kok_olay_ozelligi_tasimaz():
    plan = _plan("", 'onload="alert(1)" width="10" height="10" id="x"')
    assert plan == {"etiket": "svg", "oz": {}, "cocuklar": []}


def test_donusumlu_cihaz_grubunun_yeri_cizimden_alinmaz():
    """transform hesaba katilmadigi icin yanlis yer vermektense JSON'a dus."""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
           '<g id="cihaz-a"><circle cx="2" cy="3" r="1"/>'
           '<rect x="1" y="1" width="4" height="6"/></g>'
           '<g id="cihaz-b" transform="translate(5 5)">'
           '<circle cx="2" cy="3" r="1"/></g>'
           '<g transform="scale(2)"><g id="cihaz-c">'
           '<circle cx="2" cy="3" r="1"/></g></g>'
           '<g id="cihaz-d"><text x="1" y="1">4</text></g>'
           '<g id="cihaz-a"><circle cx="9" cy="9" r="1"/></g></svg>')
    assert kroki.plan_temizle(svg.encode())["yerler"] == {"a": (3.0, 4.0)}


def test_svg_metni_duz_metin_olarak_tasinir():
    plan = _plan('<text x="1" y="2">A &lt;b&gt; &amp; C</text>')
    yazi = [d for d in _dugumler(plan) if d["etiket"] == "text"][0]
    assert yazi["metin"] == "A <b> & C"


@pytest.mark.parametrize("svg", [
    '<!DOCTYPE svg [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">'
    '<text>&b;</text></svg>',
    '<!DOCTYPE svg SYSTEM "http://kotu.example/x.dtd">'
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>',
    '<?xml version="1.0"?><!doctype svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><text>&x;</text></svg>',
])
def test_svg_doctype_ve_varlik_tanimi_reddedilir(svg):
    assert kroki.plan_temizle(svg.encode("utf-8")) is None


def test_svg_dugum_sayisi_ve_derinlik_sinirli():
    cok = "<rect/>" * (kroki.DUGUM_SINIRI + 10)
    assert _plan(cok) is None
    derin = "<g>" * 60 + "</g>" * 60
    assert _plan(derin) is None
    assert _plan("<g>" * 5 + "<rect/>" + "</g>" * 5) is not None


def test_svg_uzun_deger_atilir():
    plan = _plan('<path d="M0 0%s" stroke="#000"/>' % (" L1 1" * 20000))
    yol = [d for d in _dugumler(plan) if d["etiket"] == "path"][0]
    assert "d" not in yol["oz"] and yol["cizgi"] == 5


# --- HTTP ---

@pytest.fixture()
def servis(tmp_path, monkeypatch):
    """Sunucu gecici bir kokten calisir; kroki klasorunun yanina ve ICINE
    "sir" dosyalari konur ki /kroki ile onlara ulasilamadigi sinansin."""
    (tmp_path / "panel.html").write_text("<!doctype html>PANEL",
                                         encoding="utf-8")
    (tmp_path / "gizli.json").write_text(json.dumps({"x": SIR}),
                                         encoding="utf-8")
    klasor = _kopya(tmp_path)
    (klasor / "gizli.json").write_text(json.dumps({"x": SIR}),
                                       encoding="utf-8")
    (klasor / "README.md").write_text(SIR, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    monkeypatch.setattr(sunucu, "KOK", tmp_path)
    suruculer = {kimlik: SahteSurucu() for kimlik in CIHAZLAR}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {"t": SIR}, suruculer, {}, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield s.server_address[1], klasor
    s.shutdown()
    s.server_close()


def _ham(port, yontem, yol, govde=None):
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        baglanti.request(yontem, yol, body=govde)
        yanit = baglanti.getresponse()
        return yanit.status, yanit.read().decode("utf-8", "replace"), yanit
    finally:
        baglanti.close()


def test_odalar_ucu_odalari_ve_krokisi_olani_soyler(servis):
    port, _ = servis
    kod, govde, yanit = _ham(port, "GET", "/odalar")
    assert kod == 200
    assert yanit.getheader("Content-Type").startswith("application/json")
    assert json.loads(govde) == [
        {"kimlik": "salon", "ad": "salon", "kroki": True,
         "cihazlar": ["tv_sol", "ayna", "krokisiz"]},
        {"kimlik": "yatak_odasi", "ad": "Yatak odası", "kroki": False,
         "cihazlar": ["yatak_isik"]}]


def test_ikinci_odanin_krokisi_kod_degismeden_eklenir(servis):
    """Klasoru koymak yeter; kayitta cihazi olmayan oda da listelenir."""
    port, klasor = servis
    for oda in ("yatak_odasi", "balkon"):
        hedef = klasor.parent / oda
        shutil.copytree(ORNEK, hedef)
        (hedef / "salon-cihazlar.json").rename(hedef / (oda + "-cihazlar.json"))
        (hedef / "salon-plan.svg").rename(hedef / (oda + "-plan.svg"))
    odalar = {o["kimlik"]: o for o in
              json.loads(_ham(port, "GET", "/odalar")[1])}
    assert odalar["yatak_odasi"]["kroki"] is True
    assert odalar["balkon"] == {"kimlik": "balkon", "ad": "balkon",
                                "kroki": True, "cihazlar": []}
    kod, govde, _ = _ham(port, "GET", "/kroki/yatak_odasi")
    assert kod == 200
    cihazlar = {c["id"]: c for c in json.loads(govde)["cihazlar"]}
    assert cihazlar["tv_sol_lamba"]["kimlik"] == "yatak_isik"
    assert _ham(port, "GET", "/kroki/balkon")[0] == 200


def test_kroki_ucu_krokiyi_verir(servis):
    port, _ = servis
    kod, govde, yanit = _ham(port, "GET", "/kroki/salon")
    assert kod == 200
    assert yanit.getheader("Content-Type").startswith("application/json")
    assert yanit.getheader("X-Content-Type-Options") == "nosniff"
    assert yanit.getheader("Cache-Control") == "no-store"
    veri = json.loads(govde)
    assert set(veri) == {"oda", "gorunum", "plan", "bolgeler", "cihazlar"}
    cihazlar = {c["id"]: c for c in veri["cihazlar"]}
    assert cihazlar["tv_sol_lamba"]["kimlik"] == "tv_sol"
    assert cihazlar["ps5"]["kimlik"] is None
    assert SIR not in govde and "192.0.2." not in govde
    assert "10.11.12.13" not in govde


def test_kroki_her_istekte_yeniden_okunur(servis):
    """Cizim baska bir oturumda degisiyor: onbellek yok."""
    port, klasor = servis
    dosya = klasor / "salon-cihazlar.json"
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    veri["cihazlar"] = [{"id": "yeni", "ad": "Yeni cihaz", "x": 1, "y": 2}]
    veri["bolgeler"] = []
    dosya.write_text(json.dumps(veri), encoding="utf-8")
    (klasor / "salon-plan.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 7 9"/>',
        encoding="utf-8")
    sonuc = json.loads(_ham(port, "GET", "/kroki/salon")[1])
    assert sonuc["gorunum"] == [0, 0, 7, 9]
    assert [c["id"] for c in sonuc["cihazlar"]] == ["yeni"]


def test_kroki_klasoru_sunucunun_yanindaki_sabit_klasordur(servis):
    """Klasor istekten degil KOK'ten gelir; sorgu parametresi yok sayilir."""
    port, klasor = servis
    kod, govde, _ = _ham(port, "GET", "/kroki/salon?klasor=/etc&dosya=gizli")
    assert kod == 200 and SIR not in govde
    shutil.rmtree(klasor)
    kod, govde, _ = _ham(port, "GET", "/kroki/salon")
    assert kod == 404
    assert json.loads(govde) == {"hata": "bu odanin krokisi yok"}
    odalar = json.loads(_ham(port, "GET", "/odalar")[1])
    assert [o["kroki"] for o in odalar] == [False, False]


@pytest.mark.parametrize("yol", [
    "/kroki", "/kroki/", "/kroki/gizli.json", "/kroki/salon/gizli.json",
    "/kroki/salon/README.md", "/kroki/salon/salon-plan.svg",
    "/kroki/salon-plan.svg", "/kroki/salon-cihazlar.json",
    "/kroki/../gizli.json", "/kroki/..", "/kroki/%2e%2e",
    "/kroki/..%2fgizli.json", "/kroki/salon%2f..%2fgizli.json",
    "/kroki/salon/../gizli.json", "/kroki/%2e%2e/gizli.json",
    "/kroki/./salon", "/kroki/Salon", "/kroki/tests", "/kroki/yok",
    "/kroki/salon%00", "/kroki//salon", "/kroki\\salon",
    "/salon/gizli.json", "/salon/salon-plan.svg", "/salon-plan.svg",
    "/ev/salon/gizli.json", "/odalar/salon", "/odalar/../gizli.json",
])
def test_kroki_baska_dosya_okutmaz(servis, yol):
    port, _ = servis
    kod, govde, _ = _ham(port, "GET", yol)
    assert kod in (400, 404), "%s -> %d" % (yol, kod)
    assert SIR not in govde and "gorunum" not in govde


def test_kroki_post_ile_cagrilmaz(servis):
    port, _ = servis
    assert _ham(port, "POST", "/kroki/salon", govde=b"")[0] == 404
    assert _ham(port, "POST", "/odalar", govde=b"")[0] == 404


def test_kroki_dosyasi_bozulursa_panel_calismaya_devam_eder(servis, capsys):
    port, klasor = servis
    (klasor / "salon-plan.svg").write_text("<svg", encoding="utf-8")
    assert _ham(port, "GET", "/kroki/salon")[0] == 404
    assert _ham(port, "GET", "/cihazlar")[0] == 200
    assert _ham(port, "GET", "/odalar")[0] == 200
    assert _ham(port, "GET", "/")[0] == 200
    assert "salon-plan.svg" in capsys.readouterr().err


def test_kur_ile_baska_klasor_verilebilir(tmp_path):
    """Onizleme (panel_demo --salon) klasoru kur() ile verir."""
    suruculer = {kimlik: SahteSurucu() for kimlik in CIHAZLAR}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, {}, takip, krokiler={"salon": ORNEK})
    assert sunucu._kroki_ozeti("salon")["oda"]["ad"] == "Salon"
    assert sunucu._oda_ozeti()[0]["kroki"] is True
    sunucu.kur(CIHAZLAR, {}, suruculer, {}, takip,
               krokiler={"salon": tmp_path / "yok"})
    assert sunucu._kroki_ozeti("salon") is None
    sunucu.kur(CIHAZLAR, {}, suruculer, {}, takip, krokiler={})
    assert sunucu._oda_ozeti()[0]["kroki"] is False
    sunucu.kur(CIHAZLAR, {}, suruculer, {}, takip)   # eski cagri bicimi


def test_kroki_kimligi_sir_sayilmaz():
    """"kroki" alani panele acik: hata metinlerinde *** ile ortulmez."""
    suruculer = {kimlik: SahteSurucu() for kimlik in CIHAZLAR}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, {}, takip)
    assert sunucu._temiz(OSError("tv_sol_lamba 10.11.12.13")) == \
        "tv_sol_lamba ***"


def test_sade_kimlik():
    from ev import kimlik
    assert kimlik.sade("salon") == "salon"
    assert kimlik.sade("Çalışma odası") == "calisma_odasi"
    assert kimlik.sade("İyi geceler!") == "iyi_geceler"
    assert kimlik.sade("  ../../etc/passwd ") == "etc_passwd"
    assert kimlik.sade("a" * 100, 30) == "a" * 30
    assert kimlik.sade("😀") == "" and kimlik.sade(None) == ""
