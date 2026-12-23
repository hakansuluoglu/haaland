"""Her yol icin: misafir, `ozel` cihazli evde (B) o cihaz HIC OLMAMIS evle
(A) BIREBIR ayni yaniti alir.

Bu dosya iki is yapar:
  1. Sunucunun yonlendirme kodundaki (Istek._get / Istek._post) butun
     yollari SAYAR ve her birinin asagida bir sondasi olmasini sart kosar.
     Yeni bir yol eklenip buraya sonda yazilmazsa test duser — "ozel cihazi
     suzmeyi unutmus yol" sessizce gecemez.
  2. Sondalari once A'ya, sonra B'ye misafir olarak yollar; kod + govde ayni
     olmali. Alt dize aramasindan gucludur: sayaclardaki fark ("toplam": 4),
     hata metnindeki fark, fazladan bir alan da yakalanir.

Yeni yol ekleyene: SONDALAR'a (yontem, yol kalibi) anahtarini ekle; cihaz
donduren / cihaza dokunan her bicimi (var olan cihaz, `ozel` cihaz "kamera"
/ "kasa", `ozel` rutin "evden_cikis") sondala. Bir yol ailesi baska metoda
devrediliyorsa (`if self._kamera("GET", yol): return`) anahtari ("GET",
"self._kamera") olur. Yonlendirme `yol == "..."` / `yol.startswith("...")`
/ bu devir bicimi disinda yapiliyorsa asagidaki sayim onu goremez; test
bunu da hata sayar.
"""
import inspect
import json
import re

import pytest

from ev import sunucu
from ev.tests.test_konus import wav as _wav
from ev.tests.erisim_dunyasi import (KANARYALAR, TELEFON, TELEFON_MAC,
                                     YABANCI, Ev)

_YOL = re.compile(r'yol\s*==\s*"([^"]+)"|yol\.startswith\(\s*"([^"]+)"\s*\)')
# Bir yol ailesini baska bir metoda devreden dal: `if self._kamera("GET",
# yol): return` -> anahtar ("GET", "self._kamera"); o da sonda ister.
_DEVIR = re.compile(r'(self\._\w+)\(\s*"(?:GET|POST)"\s*,\s*yol\s*\)')
_DAL = re.compile(r"^ {8}(?:el)?if\b(.*)$")

J = {"Content-Type": "application/json"}


def _rutin(baslik, tetik=(), cihaz="lamba", eylem="ac"):
    return json.dumps({"baslik": baslik, "tetik": list(tetik),
                       "adimlar": [{"cihaz": cihaz, "eylem": eylem}]})


# /komut sondalarinin sozleri; /soz ayni sozleri kendi bicimiyle yollar.
_KOMUT_SOZLERI = [
    "lambayı kapat", "bebek kamerasını kapat", "bebek kamerasını aç",
    "gözcüyü kapat", "kasa kilidini aç", "kilerdeki kasa kilidini kapat",
    "kameraları kapat", "salondaki her şeyi kapat", "ışıkları kapat",
    "evden çıkıyorum", "iyi geceler", "film vakti", "anlamsiz bir cumle",
    "hava nasıl"]

# (yontem, koddaki yol kalibi) -> [(yol, govde, basliklar)]
SONDALAR = {
    # /kamera ailesi (goruntu gecidi; B dunyasinda arkasinda SahteKamera)
    ("GET", "self._kamera"): [
        ("/kamera", None, None), ("/kamera/", None, None),
        ("/kamera/kare.jpg", None, None),
        ("/kamera/canli.m3u8", None, None),
        ("/kamera/hls/playlist.m3u8?id=aB3dE6gH", None, None),
        ("/kamera/hls/init.mp4?id=aB3dE6gH", None, None),
        ("/kamera/hls/segment.m4s?id=aB3dE6gH&n=1", None, None),
        ("/kamera/hic_yok", None, None),
        ("/kamera/eylem/kapat", None, None),
        ("/kamera%2fkare.jpg", None, None),
        ("/kamerax", None, None)],
    ("POST", "self._kamera"): [
        ("/kamera", None, None),
        ("/kamera/eylem/ac", None, None),
        ("/kamera/eylem/kapat", None, None),
        ("/kamera/eylem/don", '{"deger": "sol"}', J),
        ("/kamera/eylem/kapat", "{bozuk", J),
        ("/kamera/anons", '{"metin": "selam"}', J),
        ("/kamera/yayin/kapat", None, None),
        ("/kamera/hic_yok", None, None)],
    ("GET", "/"): [("/", None, None)],
    ("GET", "/yeni"): [("/yeni", None, None)],
    ("GET", "/surum"): [("/surum", None, None)],
    ("GET", "/simge/"): [("/simge/180.png", None, None),
                         ("/simge/yok.png", None, None)],
    ("GET", "/logo/"): [("/logo/tv/plex", None, None),
                        ("/logo/kamera/plex", None, None),
                        ("/logo/kasa/plex", None, None),
                        ("/logo/hic_yok/plex", None, None),
                        ("/logo/kamera", None, None),
                        ("/logo/kam%65ra/plex", None, None)],
    ("GET", "/manifest.webmanifest"): [("/manifest.webmanifest", None, None)],
    ("GET", "/cihazlar"): [("/cihazlar", None, None)],
    ("GET", "/rutinler"): [("/rutinler", None, None)],
    ("GET", "/odalar"): [("/odalar", None, None)],
    ("GET", "/kroki/"): [("/kroki/salon", None, None),
                         ("/kroki/kiler", None, None),
                         ("/kroki/kamera", None, None)],
    ("GET", "/harita/"): [("/harita/lamba", None, None),
                          ("/harita/kamera", None, None),
                          ("/harita/kasa", None, None),
                          ("/harita/hic_yok", None, None),
                          ("/harita/kamera/canli", None, None),
                          ("/harita/kamera/teshis", None, None)],
    ("GET", "/saglik"): [("/saglik", None, None)],
    ("GET", "/onar"): [("/onar", None, None)],
    ("GET", "/durum/"): [("/durum/lamba", None, None),
                         ("/durum/kamera", None, None),
                         ("/durum/kasa", None, None),
                         ("/durum/hic_yok", None, None),
                         ("/durum/kamera_isareti", None, None)],
    ("GET", "/menu/"): [("/menu/lamba", None, None),
                        ("/menu/kamera", None, None),
                        ("/menu/kasa", None, None),
                        ("/menu/hic_yok", None, None)],
    ("GET", "/erisim"): [("/erisim", None, None)],
    ("GET", "/erisim/cihazlar"): [("/erisim/cihazlar", None, None)],
    ("GET", "/hava"): [("/hava", None, None), ("/hava?gun=yarin", None, None)],
    ("POST", "/eylem/"): [
        ("/eylem/lamba/ac", None, None),
        ("/eylem/lamba/durum", None, None),
        ("/eylem/kamera/ac", None, None),
        ("/eylem/kamera/kapat", None, None),
        ("/eylem/kamera/durum", None, None),
        ("/eylem/kamera/saglik", None, None),
        ("/eylem/kamera/olmayan", None, None),
        ("/eylem/kamera/parlaklik", '{"deger": 5}', None),
        ("/eylem/kamera/ac", "{bozuk", None),
        ("/eylem/kasa/ac", None, None),
        ("/eylem/kamera", None, None),
        ("/eylem/kamera/ac/fazla", None, None),
        ("/eylem/kam%65ra/ac", None, None)],
    # kapanma zamanlayicisi: gorunen cihazda kurulup hemen iptal edilir
    # (sonraki okumalarda kalan sure saniyesi A/B'de kaymasin)
    ("POST", "/kapanma/"): [
        ("/kapanma/lamba", '{"dakika": 30}', J),
        ("/kapanma/lamba", '{"dakika": 0}', J),
        ("/kapanma/kamera", '{"dakika": 30}', J),
        ("/kapanma/kamera", '{"dakika": 0}', J),
        ("/kapanma/kasa", '{"dakika": 30}', J),
        ("/kapanma/kasa", '{"dakika": 0}', J),
        ("/kapanma/kamera", "{bozuk", J),
        ("/kapanma/kamera", '{"dakika": 30}', None),
        ("/kapanma/hic_yok", '{"dakika": 30}', J),
        ("/kapanma/kamera/fazla", '{"dakika": 30}', J),
        ("/kapanma/kam%65ra", '{"dakika": 30}', J)],
    ("POST", "/isaretci/"): [
        ("/isaretci/tv", '{"o": [["c"]]}', J),
        ("/isaretci/kamera", '{"o": [["c"]]}', J),
        ("/isaretci/kasa", '{"o": [["m", 5, 5]]}', J),
        ("/isaretci/hic_yok", '{"o": [["c"]]}', J),
        ("/isaretci/kamera", "{bozuk", J),
        ("/isaretci/kamera", '{"o": [["c"]]}', None),
        ("/isaretci/kamera/fazla", '{"o": []}', J),
        ("/isaretci/kam%65ra", '{"o": [["c"]]}', J)],
    ("POST", "/rutin/"): [("/rutin/iyi_geceler", None, None),
                          ("/rutin/evden_cikis", None, None),
                          ("/rutin/hic_yok", None, None)],
    ("POST", "/rutinler"): [
        ("/rutinler", _rutin("Kamera adimli", cihaz="kamera"), J),
        ("/rutinler", _rutin("Kasa adimli", cihaz="kasa", eylem="kapat"), J),
        ("/rutinler", _rutin("Tuzak", ["bebek kamerasını kapat"]), J),
        ("/rutinler", _rutin("Tuzak iki", ["gözcüyü kapat"]), J),
        ("/rutinler", _rutin("Tuzak uc", ["evden çıkıyorum"]), J),
        ("/rutinler", _rutin("Tuzak dort", ["kasa kilidini aç"]), J),
        ("/rutinler", _rutin("Olagan", ["film vakti"]), J),
        ("/rutinler", "{bozuk", J)],
    ("POST", "/rutinler/"): [
        ("/rutinler/evden_cikis", _rutin("Ele gecirildi"), J),
        ("/rutinler/evden_cikis/sil", None, None),
        ("/rutinler/evden_cikis/baska", None, None),
        ("/rutinler/iyi_geceler",
         _rutin("İyi geceler", ["iyi geceler", "evden çıkıyorum"]), J),
        ("/rutinler/iyi_geceler", _rutin("İyi geceler", cihaz="kamera"), J),
        ("/rutinler/hic_yok/sil", None, None)],
    ("POST", "/onar"): [("/onar", None, None), ("/onar", "kamera", None)],
    ("POST", "/komut"): [("/komut", soz, None) for soz in _KOMUT_SOZLERI],
    # kuru kosu (dinleyicinin erken denemesi): ayni sozler; misafire `ozel`
    # cihaz / rutin "eslesti" demez, ozelsiz evle ayni 404
    ("POST", "/komut/dene"): [("/komut/dene", soz, None)
                              for soz in _KOMUT_SOZLERI] + [
        ("/komut/dene", None, None), ("/komut/dene/kamera", "kamera", None)],
    # /soz = /komut'un isi, baska bicimle: ayni sozler hem duz metin hem
    # JSON govdeyle, ardindan reddedilen govdeler
    ("POST", "/soz"): [
        sonda for soz in _KOMUT_SOZLERI
        for sonda in (("/soz", soz, None),
                      ("/soz", json.dumps({"metin": soz}), J))] + [
        ("/soz", "metin=bebek+kameras%C4%B1n%C4%B1+kapat",
         {"Content-Type": "application/x-www-form-urlencoded"}),
        ("/soz", json.dumps({"metin": "bebek kamerasını kapat"}), None),
        ("/soz", None, None), ("/soz", "{bozuk", J),
        ("/soz", '{"metin": 5}', J), ("/soz", '{"kamera": "kapat"}', J),
        ("/soz", "bebek kamerasını kapat " * 30, None),
        ("/soz", json.dumps({"metin": "x" * 501}), J)],
    # sesli sohbet: misafire yol yok gibi (ayni 404), govde ne olursa olsun
    ("POST", "/konus"): [
        ("/konus", _wav(1.0), {"Content-Type": "audio/wav"}),
        ("/konus", _wav(1.0), J), ("/konus", "kamera", None),
        ("/konus", _wav(1.0, hiz=44100), {"Content-Type": "audio/wav"})],
    ("POST", "/erisim/izin"): [
        ("/erisim/izin", json.dumps({"mac": TELEFON_MAC, "ad": "Ben"}), J),
        ("/erisim/izin", None, None)],
    ("POST", "/erisim/kaldir"): [
        ("/erisim/kaldir", json.dumps({"mac": TELEFON_MAC}), J)],
}

# Koddaki hicbir kaliba uymayan yollar (son `else`) ve kok POST'u.
BILINMEYENLER = [
    ("GET", "/hic_yok", None, None), ("GET", "/kamera", None, None),
    ("GET", "/cihazlar/kamera", None, None),
    ("GET", "/erisim/kamera", None, None),
    ("POST", "/", None, None), ("POST", "/hic_yok", "kamera", None),
    ("POST", "/cihazlar", None, None), ("POST", "/erisim", None, None),
]


def _koddaki_yollar():
    """{(yontem, kalip)} + yonlendirme disinda kalmis dal satirlari."""
    yollar, tanimsiz = set(), []
    for yontem, islev in (("GET", sunucu.Istek._get),
                          ("POST", sunucu.Istek._post)):
        for satir in inspect.getsource(islev).splitlines():
            dal = _DAL.match(satir)
            if not dal:
                continue
            bulunan = ([tam or onek for tam, onek in _YOL.findall(satir)]
                       + _DEVIR.findall(satir))
            if not bulunan:
                tanimsiz.append("%s: %s" % (yontem, satir.strip()))
            for kalip in bulunan:
                yollar.add((yontem, kalip))
    return yollar, tanimsiz


def test_her_yolun_sondasi_var():
    yollar, tanimsiz = _koddaki_yollar()
    assert not tanimsiz, (
        "yonlendirmede taninmayan dal bicimi — bu testin sayimi onu "
        "goremiyor; `yol == \"...\"` / `yol.startswith(\"...\")` kullan ya "
        "da sayimi genislet: %s" % tanimsiz)
    assert len(yollar) >= 17
    eksik = sorted(yollar - set(SONDALAR))
    assert not eksik, (
        "yeni yol(lar) icin `ozel` cihaz sondasi yok — SONDALAR'a ekle ve "
        "misafirin o yoldan `ozel` cihazi goremedigini / oynatamadigini "
        "sondala: %s" % eksik)
    fazla = sorted(set(SONDALAR) - yollar)
    assert not fazla, "kodda artik olmayan yol: %s" % fazla


def test_yonlendirme_yalniz_get_ve_post_ve_tek_duzey_yardimcisi():
    """Sayim yalniz _get / _post'a bakar: baska bir HTTP yontemi (do_PUT
    ...) eklenirse sayim onu goremez — once burasi duser. _duzey de TEK
    olmali: ikinci bir tanim (birlestirmede kalan yer tutucu) sinifta
    sonradan geldigi icin gercek olani sessizce ezerdi."""
    yontemler = {ad for ad in dir(sunucu.Istek) if ad.startswith("do_")}
    assert yontemler == {"do_GET", "do_POST"}
    kaynak = inspect.getsource(sunucu.Istek)
    assert kaynak.count("def _duzey(") == 1
    assert kaynak.count("def _isle(") == 1
    assert "_ERISIM.tani(" in inspect.getsource(sunucu.Istek._kimlik)


def test_sayim_yeni_yolu_ve_yeni_dal_bicimini_yakalar(monkeypatch):
    """Sayimin kendisi calisiyor mu: eklenen yol ve taninmayan dal gorulur."""
    def _get(self, yol):
        if self._yeni_aile("GET", yol):
            return
        if yol == "/":
            pass
        elif yol.startswith("/goruntu/"):
            pass
        elif yol in ("/gizli_kapi",):
            pass
        else:
            pass

    monkeypatch.setattr(sunucu.Istek, "_get", _get)
    yollar, tanimsiz = _koddaki_yollar()
    assert {("GET", "/goruntu/"), ("GET", "self._yeni_aile")} <= (
        yollar - set(SONDALAR))
    assert tanimsiz == ['GET: elif yol in ("/gizli_kapi",):']


def _sondala(tmp_path, monkeypatch, ozelli, es, ev_halkli=False,
            ek_baslik=None):
    """Butun sondalari sirayla yollar -> [(yontem, yol, govde, kod, yanit)]
    + ozel suruculere gelen eylemler. ek_baslik: her istege eklenir."""
    ev = Ev(tmp_path, monkeypatch, ozelli=ozelli, ev_halkli=ev_halkli)
    sonuclar = []
    try:
        istekler = [(yontem, yol, govde, basliklar)
                    for (yontem, _), liste in SONDALAR.items()
                    for yol, govde, basliklar in liste] + BILINMEYENLER
        # Once okumalar, sonra yazmalar, sonra okumalar bir kez daha:
        # yazmalarin (rutin ekleme, /onar) ardindan da ayni gorunmeli.
        okumalar = [i for i in istekler if i[0] == "GET"]
        yazmalar = [i for i in istekler if i[0] == "POST"]
        for yontem, yol, govde, basliklar in okumalar + yazmalar + okumalar:
            kod, metin, _ = ev.ham(yontem, yol, govde, es=es,
                                   basliklar=dict(basliklar or {},
                                                  **(ek_baslik or {})))
            sonuclar.append((yontem, yol, govde, kod, metin))
        return sonuclar, ev.ozel_cagrilar()
    finally:
        ev.kapat()


def test_misafire_ozel_cihazli_ev_ozel_cihazsiz_evle_ayni_gorunur(
        tmp_path, monkeypatch):
    a, _ = _sondala(tmp_path / "a", monkeypatch, ozelli=False, es=YABANCI)
    b, ozel_cagrilar = _sondala(tmp_path / "b", monkeypatch, ozelli=True,
                                es=YABANCI)
    assert len(a) == len(b) > 80
    for (yontem, yol, govde, kod_a, metin_a), (_, _, _, kod_b, metin_b) in (
            zip(a, b)):
        neresi = "%s %s %r" % (yontem, yol, govde)
        assert (kod_b, metin_b) == (kod_a, metin_a), neresi
        for kanarya in KANARYALAR:
            assert kanarya not in metin_b, (neresi, kanarya)
    assert ozel_cagrilar == []


def test_sondalar_bos_degil_her_seyi_goren_ozel_cihazi_gorur(tmp_path,
                                                             monkeypatch):
    """Karsilastirma anlamli mi: ayni sondalar izinli cihazdan yollaninca
    `ozel` cihaz gorunur, oynar; A ile B FARKLI cikar."""
    a, _ = _sondala(tmp_path / "a", monkeypatch, ozelli=False, es=TELEFON)
    b, ozel_cagrilar = _sondala(tmp_path / "b", monkeypatch, ozelli=True,
                                es=TELEFON)
    farkli = {(yontem, yol) for (yontem, yol, _, kod_a, metin_a),
              (_, _, _, kod_b, metin_b) in zip(a, b)
              if (kod_a, metin_a) != (kod_b, metin_b)}
    for yontem, yol in [
            ("GET", "/cihazlar"), ("GET", "/odalar"), ("GET", "/rutinler"),
            ("GET", "/kroki/salon"), ("GET", "/saglik"), ("GET", "/onar"),
            ("GET", "/durum/kamera"), ("POST", "/eylem/kamera/ac"),
            ("POST", "/rutin/evden_cikis"), ("POST", "/onar"),
            ("POST", "/komut"), ("POST", "/komut/dene"), ("POST", "/soz"),
            ("POST", "/kapanma/kamera"),
            ("GET", "/kamera"), ("GET", "/kamera/kare.jpg"),
            ("GET", "/kamera/canli.m3u8"),
            ("POST", "/kamera/eylem/kapat"), ("POST", "/kamera/anons")]:
        assert (yontem, yol) in farkli, (yontem, yol)
    kimler = {kimlik for kimlik, _ in ozel_cagrilar}
    assert kimler == {"kamera", "kasa"}
    # goruntu gecidine de ulasildi (izinli cihaz /kamera'yi kullanabiliyor)
    assert ("kamera", ("gecit", "GET", "/kamera/kare.jpg")) in ozel_cagrilar


@pytest.mark.parametrize("ozelli", [False, True])
def test_kilit_kipinde_her_yol_ayni_ret(tmp_path, monkeypatch, ozelli):
    ev = Ev(tmp_path, monkeypatch, ozelli=ozelli, kilit=True)
    try:
        for (yontem, _), liste in SONDALAR.items():
            for yol, govde, basliklar in liste:
                kod, metin, _ = ev.ham(yontem, yol, govde, es=YABANCI,
                                       basliklar=basliklar)
                assert kod == 403, (yontem, yol)
                if yontem == "GET" and yol in ("/", "/yeni"):
                    assert metin == sunucu.KILIT_SAYFASI    # sayfa yollari
                else:
                    assert json.loads(metin) == {
                        "hata": sunucu.KILIT_MESAJI, "duzey": "misafir"}
        assert ev.ozel_cagrilar() == []
        assert ev.suruculer["lamba"].cagrilar == []
    finally:
        ev.kapat()


def test_bilinen_sinir_gizli_rutinle_ayni_baslik_sira_eki_alir(tmp_path,
                                                               monkeypatch):
    """KAPATILAMAYAN artik (README "Erişim → Sınırlar"): rutin kimligi
    basliktan uretilir ve gizli rutinin ustune yazilamaz; misafir, gizli
    bir rutinle AYNI basligi tahmin ederse yeni rutini "_2" ekiyle gelir.
    Ogrendigi: "bu baslikta goremedigim bir rutin var" — cihazin kendisi,
    adi, durumu degil. Bu test davranisi sabitler; biri kapatirsa README'yi
    de duzeltsin."""
    ev = Ev(tmp_path, monkeypatch)
    try:
        kod, govde = ev.json("POST", "/rutinler", _rutin("Evden çıkış"),
                             es=YABANCI, basliklar=J)
        assert (kod, govde["kimlik"]) == (201, "evden_cikis_2")
        kayit = json.loads(ev.rutin_dosyasi.read_text(encoding="utf-8"))
        assert [e["cihaz"] for e in kayit["evden_cikis"]["eylemler"]] == [
            "lamba", "kamera"]              # gizli rutinin ustune yazilmadi
    finally:
        ev.kapat()
