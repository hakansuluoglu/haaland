"""Sunucunun /kamera yollari: kim gorur, ev disinda ne olur, aktarim.

Sorular:
  - duzey basina davranis: yonetici / izinli gorur; misafir icin /kamera,
    olmayan bir yolla AYNI mi (kod, govde, basliklar)?
  - karar yalniz erisim katmanindan (self._duzey / self.g) mi geliyor?
  - kesin evde degilken go2rtc'ye hic gidiliyor mu?
  - istemcinin sorgusundan yalniz `id` ve `n` mi geciyor?
  - baska bir siteden gelen istek kamerayi tetikleyebiliyor mu?
  - acilista kamera kayitta KALIYOR mu, surucusunu paylasiyor mu?
Kamera burada sahte (erisim_dunyasi.SahteKamera): gercek go2rtc / ag /
hesap yok. Ev: erisim testlerinin ortak sahte evi (B dunyasi: kayitta
`ozel` kamera var).
"""
import inspect
import json

import pytest

from ev import kamera, sunucu
from ev.tests.erisim_dunyasi import (ES, TELEFON, YABANCI, Ev,
                                     SahteKamera)

JPEG = SahteKamera.JPEG
KAMERA_YOLLARI = [
    ("GET", "/kamera"), ("GET", "/kamera/kare.jpg"),
    ("GET", "/kamera/canli.m3u8"),
    ("GET", "/kamera/hls/playlist.m3u8?id=aB3dE6gH"),
    ("GET", "/kamera/hls/init.mp4?id=aB3dE6gH"),
    ("GET", "/kamera/hls/segment.m4s?id=aB3dE6gH&n=1"),
    ("POST", "/kamera/eylem/ac"), ("POST", "/kamera/eylem/kapat"),
    ("POST", "/kamera/eylem/don"), ("POST", "/kamera/anons"),
    ("POST", "/kamera/yayin/kapat"),
    ("GET", "/kamera/"), ("GET", "/kamera/yok"), ("POST", "/kamera"),
]


@pytest.fixture()
def ev(tmp_path, monkeypatch):
    ev = Ev(tmp_path, monkeypatch, ozelli=True)
    yield ev
    ev.kapat()
    sunucu.kur({}, {}, {}, {}, None)


def iste(ev, yontem, yol, govde=None, es=None, basliklar=None):
    """(kod, govde baytlari, kucuk harfli basliklar). es: istegin geldigi
    adres; None = gercekten bu makine (yonetici)."""
    import http.client
    basliklar = dict(basliklar or {})
    if es:
        basliklar[ES] = es
    if yontem == "POST" and govde is None:
        govde = b""
    baglanti = http.client.HTTPConnection("127.0.0.1", ev.port, timeout=5)
    try:
        baglanti.request(yontem, yol, body=govde, headers=basliklar)
        yanit = baglanti.getresponse()
        return (yanit.status, yanit.read(),
                {a.lower(): d for a, d in yanit.getheaders()})
    finally:
        baglanti.close()


def ozet(yanit):
    """Karsilastirma icin: kod + govde + tarihsiz basliklar."""
    kod, govde, basliklar = yanit
    return kod, govde, {a: d for a, d in basliklar.items() if a != "date"}


def evden_uzakta(ev, monkeypatch):
    monkeypatch.setattr(ev.takip, "evde_degil", lambda: True, raising=False)


# --- duzey basina davranis ---

@pytest.mark.parametrize("es", [None, TELEFON])
def test_yonetici_ve_izinli_gorur(ev, es):
    kod, govde, _ = iste(ev, "GET", "/kamera", es=es)
    assert kod == 200 and json.loads(govde)["durum"] == "hazir"
    kod, govde, basliklar = iste(ev, "GET", "/kamera/kare.jpg", es=es)
    assert kod == 200 and govde == JPEG
    kod, govde, _ = iste(ev, "POST", "/kamera/eylem/kapat", es=es)
    assert kod == 200 and json.loads(govde) == {"tamam": True}
    assert [i[:2] for i in ev.kamera.istekler] == [
        ("GET", "/kamera"), ("GET", "/kamera/kare.jpg"),
        ("POST", "/kamera/eylem/kapat")]


@pytest.mark.parametrize("yontem,yol", KAMERA_YOLLARI)
def test_misafire_kamera_olmayan_yolla_ayni(ev, yontem, yol):
    olmayan = ozet(iste(ev, yontem, "/boyle-bir-sey-yok", es=YABANCI))
    assert olmayan[0] == 404
    assert json.loads(olmayan[1]) == {"hata": "boyle bir yol yok"}
    assert ozet(iste(ev, yontem, yol, es=YABANCI)) == olmayan
    assert ev.kamera.istekler == [] and ev.kamera.kapatma == 0


def test_vekil_baslikli_yerel_istek_misafirdir(ev):
    """Ters vekil / `tailscale serve` arkasinda her istek bu makineden
    gelmis gorunur: vekil basligi tasiyan yerel istek kamerayi goremez."""
    assert iste(ev, "GET", "/kamera")[0] == 200
    ev.kamera.istekler.clear()
    olmayan = ozet(iste(ev, "GET", "/boyle-bir-sey-yok",
                        basliklar={"X-Forwarded-For": "100.64.0.9"}))
    for yontem, yol in KAMERA_YOLLARI:
        yanit = ozet(iste(ev, yontem, yol,
                          basliklar={"X-Forwarded-For": "100.64.0.9"}))
        assert yanit[0] == 404 and yanit[1] == olmayan[1], (yontem, yol)
    assert ev.kamera.istekler == []


@pytest.mark.parametrize("deger", ["misafir", "", None, "YONETICI", "admin",
                                   "izinli ", 1, True])
def test_bilinmeyen_duzey_de_kapali(ev, monkeypatch, deger):
    monkeypatch.setattr(sunucu.Istek, "_duzey", lambda self: deger)
    assert iste(ev, "GET", "/kamera")[0] == 404
    assert iste(ev, "POST", "/kamera/eylem/ac")[0] == 404
    assert ev.kamera.istekler == []


def test_erisim_katmani_patlarsa_kapali(ev, monkeypatch):
    """Kimlik tanima hata verirse istek misafirdir (bu makineden gelse de):
    kamera, olmayan yolla ayni."""
    def patla(*a, **k):
        raise RuntimeError("erisim katmani bozuk")
    olmayan = ozet(iste(ev, "GET", "/boyle-bir-sey-yok", es=YABANCI))
    monkeypatch.setattr(sunucu._ERISIM, "tani", patla)
    for es in (None, TELEFON):
        yanit = ozet(iste(ev, "GET", "/kamera/kare.jpg", es=es))
        assert yanit == olmayan and JPEG not in yanit[1]
    assert ev.kamera.istekler == []


def test_kilit_kipinde_misafire_kilit_yaniti(tmp_path, monkeypatch):
    ev = Ev(tmp_path, monkeypatch, ozelli=True, kilit=True)
    try:
        for yontem, yol in KAMERA_YOLLARI:
            kod, govde, _ = iste(ev, yontem, yol, es=YABANCI)
            assert kod == 403, (yontem, yol)
            assert json.loads(govde) == {"hata": sunucu.KILIT_MESAJI,
                                         "duzey": "misafir"}
        assert ev.kamera.istekler == []
        assert iste(ev, "GET", "/kamera", es=TELEFON)[0] == 200
    finally:
        ev.kapat()
        sunucu.kur({}, {}, {}, {}, None)


def test_karar_yalniz_gorunumden_kendi_adres_kodu_yok():
    """_kamera karsi ucu kendisi okumaz, duzey metni karsilastirmaz: tek
    olcu istegin gorunumu (self.g)."""
    kaynak = inspect.getsource(sunucu.Istek._kamera)
    for yasak in ("client_address", "_istemci", "_uclar", "getsockname",
                  "ipaddress", '"yonetici"', '"izinli"', "headers.get"):
        assert yasak not in kaynak, yasak
    assert "self.g" in kaynak and ".hepsi" in kaynak


def test_kamera_gorunumde_yoksa_yol_yok(ev, monkeypatch):
    """Kamera nesnesi baska bir kayittan kalmis olsa bile (kimligi bu
    sunucunun kaydinda yok) /kamera yoktur."""
    monkeypatch.setattr(ev.kamera, "kimlik", "baska_evin_kamerasi")
    olmayan = ozet(iste(ev, "GET", "/boyle-bir-sey-yok"))
    assert ozet(iste(ev, "GET", "/kamera")) == olmayan
    assert ev.kamera.istekler == []


def test_ozel_olmayan_kamerayi_da_misafir_kamera_yolundan_goremez(
        ev, monkeypatch):
    """Kayitta `ozel` unutulsa bile /kamera yollari misafire kapali."""
    monkeypatch.delitem(ev.cihazlar["kamera"], "ozel")
    olmayan = ozet(iste(ev, "GET", "/boyle-bir-sey-yok", es=YABANCI))
    assert ozet(iste(ev, "GET", "/kamera/kare.jpg", es=YABANCI)) == olmayan
    assert ev.kamera.istekler == []
    assert iste(ev, "GET", "/kamera/kare.jpg", es=TELEFON)[0] == 200


def test_kamera_kurulu_degilse_yol_yok(ev, monkeypatch):
    monkeypatch.setattr(sunucu.Istek, "kamera", None)
    for yontem, yol in KAMERA_YOLLARI:
        beklenen = ozet(iste(ev, yontem, "/boyle-bir-sey-yok"))
        assert ozet(iste(ev, yontem, yol)) == beklenen


def test_sinif_varsayilaninda_kamera_yok():
    """kur() kameraya dokunmaz; calistir() kurmadikca /kamera yok."""
    assert sunucu.Istek.kamera is None


# --- ev disinda (kesin baska agdayiz) ---

def test_evde_degilken_bu_makineye_503_ve_gecide_hic_gidilmez(ev,
                                                              monkeypatch):
    evden_uzakta(ev, monkeypatch)
    for yontem, yol in KAMERA_YOLLARI:
        kod, govde, _ = iste(ev, yontem, yol)
        assert kod == 503, (yontem, yol)
        assert json.loads(govde) == {"hata": sunucu.EVDE_DEGIL}
    assert ev.kamera.istekler == []         # go2rtc baslatilmadi
    assert ev.kamera.kapatma == len(KAMERA_YOLLARI)   # calisiyorsa durdu


def test_evde_degilken_izinli_cihaz_da_ev_kapisinda_durur(ev, monkeypatch):
    evden_uzakta(ev, monkeypatch)
    for es in (TELEFON, YABANCI):
        kod, govde, _ = iste(ev, "GET", "/kamera/kare.jpg", es=es)
        assert kod == 403
        assert json.loads(govde) == {"hata": sunucu.ISTEMCI_REDDI}
    assert ev.kamera.istekler == [] and ev.kamera.kapatma == 0


def test_evde_degilken_vekil_baslikli_yerel_istek_yine_yol_yok(ev,
                                                               monkeypatch):
    """Sira: once gorunum (404), sonra ev agi (503) — goremeyene "var ama
    ulasilamiyor" denmez."""
    evden_uzakta(ev, monkeypatch)
    kod, govde, _ = iste(ev, "GET", "/kamera",
                         basliklar={"X-Forwarded-For": "100.64.0.9"})
    assert kod == 404
    assert json.loads(govde) == {"hata": "boyle bir yol yok"}
    assert ev.kamera.istekler == [] and ev.kamera.kapatma == 0


def test_kamera_ev_agi_denetiminin_kapsaminda(ev, monkeypatch):
    """Kamera kayitta adresiyle durur: genel yollar da (kart, eylem) evde
    degilken ona dokunmaz."""
    assert sunucu._yerel("kamera") is True
    evden_uzakta(ev, monkeypatch)
    assert sunucu._ulasilamayanlar(["kamera"]) == ["kamera"]
    assert iste(ev, "POST", "/eylem/kamera/kapat")[0] == 503
    assert ev.ozel_cagrilar() == []


# --- aktarim ---

def test_kare_bayt_olarak_ve_dogru_turle(ev):
    kod, govde, basliklar = iste(ev, "GET", "/kamera/kare.jpg")
    assert kod == 200 and govde == JPEG
    assert basliklar["content-type"] == "image/jpeg"
    assert basliklar["content-length"] == str(len(JPEG))
    assert basliklar["x-content-type-options"] == "nosniff"
    assert basliklar["cache-control"] == "no-store"


def test_yayin_turleri_degismeden(ev):
    _, _, basliklar = iste(ev, "GET", "/kamera/canli.m3u8", es=TELEFON)
    assert basliklar["content-type"] == "application/vnd.apple.mpegurl"
    _, govde, basliklar = iste(ev, "GET",
                               "/kamera/hls/segment.m4s?id=aB3dE6gH&n=4",
                               es=TELEFON)
    assert basliklar["content-type"] == "video/iso.segment"
    assert govde == b"\0\0\0\x08moof"


def test_sorgudan_yalniz_id_ve_n_gecer(ev):
    iste(ev, "GET", "/kamera/hls/segment.m4s?id=aB3dE6gH&n=4"
         "&src=exec:sh&dst=rtmp://kotu&mp4=all&name=x&id=ikinci")
    [(yontem, yol, sorgu, govde)] = ev.kamera.istekler
    assert (yontem, yol) == ("GET", "/kamera/hls/segment.m4s")
    assert sorgu == {"id": "aB3dE6gH", "n": "4"}
    assert govde == b""


def test_sorgusuz_istekte_bos_sorgu(ev):
    iste(ev, "GET", "/kamera/kare.jpg?src=baska&x=1")
    assert ev.kamera.istekler == [("GET", "/kamera/kare.jpg", {}, b"")]


def test_post_govdesi_kameraya_gider(ev):
    kod, govde, _ = iste(ev, "POST", "/kamera/anons",
                         json.dumps({"metin": "selam"}).encode(),
                         basliklar={"Content-Type": "application/json"})
    assert kod == 200 and json.loads(govde) == {"tamam": True}
    assert ev.kamera.istekler == [
        ("POST", "/kamera/anons", {}, b'{"metin": "selam"}')]


def test_buyuk_govde_kameraya_gitmez(ev):
    kod, _, _ = iste(ev, "POST", "/kamera/anons",
                     b"x" * (sunucu.GOVDE_SINIRI + 1))
    assert kod == 413 and ev.kamera.istekler == []


def test_kamera_hatasi_json_olarak(ev):
    ev.kamera.yanitlar["/kamera/kare.jpg"] = kamera.Yanit(
        409, "application/json", {"hata": "kamera kapalı", "durum": "kapali"})
    kod, govde, basliklar = iste(ev, "GET", "/kamera/kare.jpg")
    assert kod == 409
    assert json.loads(govde) == {"hata": "kamera kapalı", "durum": "kapali"}
    assert basliklar["content-type"].startswith("application/json")


@pytest.mark.parametrize("yontem", ["PUT", "DELETE", "PATCH", "OPTIONS"])
def test_baska_yontem_kameraya_ulasmaz(ev, yontem):
    kod, _, _ = iste(ev, yontem, "/kamera/kare.jpg")
    assert kod in (405, 501) and ev.kamera.istekler == []


# --- baska siteden gelen istek ---

@pytest.mark.parametrize("basliklar", [
    {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"},
    {"Referer": "http://kotu.example/sayfa"},
    {"Referer": "http://127.0.0.1:1/"},
    {"Sec-Fetch-Site": "cross-site", "Referer": "http://127.0.0.1:%(port)d/"},
])
def test_baska_siteden_gelen_get_kamerayi_tetikleyemez(ev, basliklar):
    basliklar = {a: d % {"port": ev.port} if "%" in d else d
                 for a, d in basliklar.items()}
    olmayan = ozet(iste(ev, "GET", "/boyle-bir-sey-yok"))
    for yol in ("/kamera", "/kamera/kare.jpg", "/kamera/canli.m3u8"):
        assert ozet(iste(ev, "GET", yol, basliklar=basliklar)) == olmayan
    assert ev.kamera.istekler == []


def test_ayni_siteden_ve_dogrudan_gelen_get_gecer(ev):
    for basliklar in ({}, {"Sec-Fetch-Site": "same-origin"},
                      {"Sec-Fetch-Site": "none"},
                      {"Referer": "http://127.0.0.1:%d/" % ev.port},
                      {"Sec-Fetch-Site": "same-origin",
                       "Referer": "http://127.0.0.1:%d/" % ev.port}):
        assert iste(ev, "GET", "/kamera/kare.jpg",
                    basliklar=basliklar)[0] == 200, basliklar


def test_baska_siteden_gelen_post_reddedilir(ev):
    kod, _, _ = iste(ev, "POST", "/kamera/eylem/ac", b"{}",
                     basliklar={"Origin": "http://kotu.example"})
    assert kod == 403 and ev.kamera.istekler == []
    kod, _, _ = iste(ev, "POST", "/kamera/eylem/ac", b"{}",
                     basliklar={"Sec-Fetch-Site": "cross-site"})
    assert kod == 404 and ev.kamera.istekler == []


def test_yabanci_host_adiyla_kamera_acilmaz(ev):
    kod, _, _ = iste(ev, "GET", "/kamera/kare.jpg",
                     basliklar={"Host": "kotu.example.com"})
    assert kod == 403 and ev.kamera.istekler == []


# --- panel sayfasi kamerayi gosterebilsin ---

def test_csp_ayni_kaynaktan_resim_ve_videoya_izin_verir():
    assert "img-src 'self' data:" in sunucu.SAYFA_CSP
    assert "media-src 'self'" in sunucu.SAYFA_CSP
    assert "default-src 'none'" in sunucu.SAYFA_CSP
    assert "frame-ancestors 'none'" in sunucu.SAYFA_CSP
    for yabanci in ("http:", "https:", "*"):
        assert yabanci not in sunucu.SAYFA_CSP


# --- genel yollar: kamera kayitta, gizlemeyi gorunum yapar ---

def test_misafir_genel_yollarda_kamerayi_goremez_izinli_gorur(ev):
    """Tek model: kamera kayitta durur; misafirin gorunumunde yoktur,
    izinli / yonetici onu siradan cihaz gibi de gorur."""
    for es, gorur in ((YABANCI, False), (TELEFON, True), (None, True)):
        cihazlar = json.loads(iste(ev, "GET", "/cihazlar", es=es)[1])
        assert ("kamera" in cihazlar) is gorur, es
        assert (iste(ev, "GET", "/durum/kamera", es=es)[0] != 404) is gorur
    assert cihazlar["kamera"]["ozel"] is True
    for alan in ("adres", "did", "bolge", "model", "token_adi"):
        assert alan not in cihazlar["kamera"]


def test_kamera_yolundan_eylem_kartin_durum_onbellegini_atar(ev):
    """/kamera/eylem/... ile degisen ayar, cihaz kartinda (GET /durum) eski
    haliyle kalmasin: genel /eylem yolundaki gibi onbellek atilir."""
    assert iste(ev, "GET", "/durum/kamera")[0] == 200
    assert "kamera" in sunucu._DURUM
    nesil = sunucu._DURUM_NESLI.get("kamera", 0)
    assert iste(ev, "GET", "/kamera/kare.jpg")[0] == 200    # GET: dokunmaz
    assert "kamera" in sunucu._DURUM
    assert iste(ev, "POST", "/kamera/eylem/kapat")[0] == 200
    assert "kamera" not in sunucu._DURUM
    assert sunucu._DURUM_NESLI["kamera"] == nesil + 1
    # misafirin denemesi hicbir sey atmaz
    iste(ev, "GET", "/durum/kamera")
    iste(ev, "POST", "/kamera/eylem/kapat", es=YABANCI)
    assert "kamera" in sunucu._DURUM


# --- acilis: calistir() kamerayi kayitta birakir, surucuyu paylasir ---

class _BirKezSunucu:
    def serve_forever(self):
        raise KeyboardInterrupt

    def shutdown(self):
        pass


class _SahteOgrenilen:
    def oku(self):
        return {}

    def ev_agi_oku(self):
        return []


def _calistir(tmp_path, monkeypatch, kayit_):
    """calistir()'i gercek kayda, aga, dosyaya, go2rtc'ye dokunmadan
    kosturur -> (suruculer, cikista kapatilacaklar, gecit kayitlari)."""
    suruculer = {kimlik: object() for kimlik in kayit_}
    cikis, gecitler = [], []

    class SahteGecit:
        def __init__(self, cihaz, gizli_dosya=None):
            gecitler.append(cihaz)

    monkeypatch.setattr(sunucu, "KOK", tmp_path)    # erisim dosyasi buraya
    monkeypatch.setenv("EV_ONARIM", "0")
    monkeypatch.setenv("EV_ZAMANLAYICI", "0")       # zamanlayici baslamasin
    monkeypatch.delenv("EV_HOST", raising=False)
    monkeypatch.setattr(sunucu.Istek, "kamera", None)   # sonunda geri alinir
    monkeypatch.setattr(sunucu.kayit, "yukle", lambda: (kayit_, {}))
    monkeypatch.setattr(sunucu.kayit, "Ogrenilen", _SahteOgrenilen)
    monkeypatch.setattr(sunucu.surucu, "olustur", lambda c, g: suruculer)
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: {})
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat", lambda takip: None)
    monkeypatch.setattr(sunucu, "sunucu_olustur",
                        lambda port, host: _BirKezSunucu())
    monkeypatch.setattr(kamera, "Gecit", SahteGecit)
    monkeypatch.setattr(kamera, "cikista_kapat", cikis.append)
    sunucu.calistir(port=0)
    return suruculer, cikis, gecitler


KAMERA_KAYDI = {"ad": "Salon kamerası", "oda": "salon", "tur": "kamera",
                "surucu": "xiaomi_kamera", "adres": "192.0.2.60",
                "model": "chuangmi.camera.061a03", "did": "1099887766",
                "bolge": "sg", "ozel": True, "takma_adlar": []}
LAMBA_KAYDI = {"ad": "Lamba", "oda": "salon", "tur": "isik", "surucu": "wiz",
               "adres": "192.0.2.10", "takma_adlar": []}


def test_acilista_kamera_kayitta_kalir_ve_surucuyu_paylasir(tmp_path,
                                                            monkeypatch):
    kayit_ = {"lamba": dict(LAMBA_KAYDI), "kamera_salon": dict(KAMERA_KAYDI)}
    once = json.dumps(kayit_, sort_keys=True)
    suruculer, cikis, gecitler = _calistir(tmp_path, monkeypatch, kayit_)
    try:
        kam = sunucu.Istek.kamera
        assert isinstance(kam, kamera.Kamera) and kam.kimlik == "kamera_salon"
        assert sunucu._CIHAZLAR is kayit_           # ayni sozluk, yerinde
        assert json.dumps(kayit_, sort_keys=True) == once   # dokunulmadi
        assert list(sunucu._SURUCULER) == ["lamba", "kamera_salon"]
        assert kam._surucu is suruculer["kamera_salon"]     # tek surucu
        assert gecitler == [kayit_["kamera_salon"]]
        assert gecitler[0] is kayit_["kamera_salon"]        # kaydin kendisi
        assert cikis == [kam]
        # gizleme gorunumde: misafirde yok, digerlerinde var
        assert "kamera_salon" not in sunucu._gorunum("misafir").cihazlar
        assert "kamera_salon" in sunucu._gorunum("izinli").cihazlar
    finally:
        sunucu.kur({}, {}, {}, {}, None)


def test_kamera_yoksa_acilis_ayni(tmp_path, monkeypatch):
    kayit_ = {"lamba": dict(LAMBA_KAYDI)}
    _, cikis, gecitler = _calistir(tmp_path, monkeypatch, kayit_)
    try:
        assert sunucu.Istek.kamera is None and cikis == [] and gecitler == []
        assert list(sunucu._CIHAZLAR) == ["lamba"]
    finally:
        sunucu.kur({}, {}, {}, {}, None)


def test_ozel_isareti_olmayan_kamera_acilista_uyarir(tmp_path, monkeypatch,
                                                     capsys):
    kayit_ = {"kamera_salon": dict(KAMERA_KAYDI, ozel=False)}
    _calistir(tmp_path, monkeypatch, kayit_)
    try:
        assert sunucu.Istek.kamera is not None      # yollar yine kurulur
        hata = capsys.readouterr().err
        assert "ozel" in hata and "kamera_salon" in hata
        # uyari riski kucultmez: kartla birlikte surucunun her eylemi acik
        assert "her eylemini" in hata and "hareket algilama" in hata
        assert "192.0.2.60" not in hata and "1099887766" not in hata
    finally:
        sunucu.kur({}, {}, {}, {}, None)


def test_ozel_isaretli_kamera_acilista_uyarmaz(tmp_path, monkeypatch, capsys):
    _calistir(tmp_path, monkeypatch, {"kamera_salon": dict(KAMERA_KAYDI)})
    try:
        assert "DIKKAT: kamera" not in capsys.readouterr().err
    finally:
        sunucu.kur({}, {}, {}, {}, None)
