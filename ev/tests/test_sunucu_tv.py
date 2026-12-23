"""TV yapraginin iki yolu (eylem DEGIL; rutin / ses bunlari goremez):

  POST /isaretci/<kimlik>          {"o": [[...], ...]} -> surucu.isaretci()
  GET  /logo/<kimlik>/<uygulama>   diskteki logo (PNG / JPEG)

Kapilar /eylem ile ayni (_isle: ev kapisi, Host / Origin, duzey, kilit);
gorunumde olmayan (`ozel`) cihaz bilinmeyenle ayni 404. Imlec paketi durum
onbellegini SILMEZ (her harekette /durum yeniden TV'ye gitmesin)."""
import pytest

from ev import sunucu
from ev.suruculer import webos
from ev.tests.erisim_dunyasi import HALK, TELEFON, YABANCI, Ev, SahteCihaz

J = {"Content-Type": "application/json"}
PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 40


class SahteTv(SahteCihaz):
    """isaretci + logo'su olan TV."""

    def __init__(self, cihaz):
        super().__init__(cihaz)
        self.paketler = []
        self.hata = None

    def isaretci(self, islemler):
        if self.hata is not None:
            raise self.hata
        self.paketler.append(webos.isaretci_coz(islemler))

    def logo(self, kimlik):
        return (PNG, "image/png") if kimlik == "plex" else None


@pytest.fixture()
def ev(tmp_path, monkeypatch):
    kurulu = Ev(tmp_path, monkeypatch, ev_halkli=True)
    kurulu.suruculer["tv"] = SahteTv(kurulu.cihazlar["tv"])
    # `ozel` kasa da dokunmatikli olsun: misafir yine goremesin
    kurulu.suruculer["kasa"] = SahteTv(kurulu.cihazlar["kasa"])
    yield kurulu
    kurulu.kapat()


def _paket(ev, kimlik, o, es=TELEFON):
    return ev.json("POST", "/isaretci/" + kimlik, {"o": o}, es=es)


@pytest.mark.parametrize("es", [None, TELEFON, HALK, YABANCI])
def test_isaretci_her_duzeyde_paketi_surucuye_verir(ev, es):
    kod, yanit = _paket(ev, "tv", [["m", 3, 4], ["c"]], es=es)
    assert (kod, yanit) == (200, {"tamam": True})
    assert ev.suruculer["tv"].paketler == [[("m", 3.0, 4.0), ("c",)]]


def test_isaretci_ozel_cihaz_misafire_bilinmeyenle_ayni(ev):
    ozel = _paket(ev, "kasa", [["c"]], es=YABANCI)
    yok = _paket(ev, "hic_yok", [["c"]], es=YABANCI)
    assert ozel == yok == (404, {"hata": "bilinmeyen cihaz"})
    assert ev.suruculer["kasa"].paketler == []
    # izinli gorur
    assert _paket(ev, "kasa", [["c"]])[0] == 200


def test_isaretci_dokunmatigi_olmayan_cihaz_404(ev):
    kod, yanit = _paket(ev, "lamba", [["c"]])
    assert kod == 404 and "dokunmatik" in yanit["hata"]
    assert ev.suruculer["lamba"].cagrilar == []


@pytest.mark.parametrize("govde", [
    {"o": [["m", "x", 1]]}, {"o": "c"}, {"baska": []}, [["c"]],
    {"o": [["b", "POWER"]]}, {"o": [["m", 1e9, 0]]}])
def test_isaretci_bozuk_paket_400(ev, govde):
    kod, yanit = ev.json("POST", "/isaretci/tv", govde, es=TELEFON)
    assert kod == 400 and yanit["hata"]
    assert ev.suruculer["tv"].paketler == []


def test_isaretci_json_olmayan_govde(ev):
    kod, _, _ = ev.ham("POST", "/isaretci/tv", '{"o": []}', es=TELEFON)
    assert kod == 415
    kod, _, _ = ev.ham("POST", "/isaretci/tv", "{bozuk", es=TELEFON,
                       basliklar=J)
    assert kod == 400


def test_isaretci_kapali_tv_503_ve_isaret(ev):
    ev.suruculer["tv"].hata = webos.TvKapali("televizyona ulasilamadi")
    kod, yanit = _paket(ev, "tv", [["c"]])
    assert kod == 503
    assert yanit == {"hata": "Televizyon kapalı", "kapali": True}


def test_isaretci_baska_hata_502_temiz(ev):
    ev.suruculer["tv"].hata = RuntimeError("TV'de açık bir yazı kutusu yok")
    assert _paket(ev, "tv", [["t", "a"]]) == (
        502, {"hata": "TV'de açık bir yazı kutusu yok"})


def test_isaretci_evde_degilken_503_ve_tvye_gitmez(ev, monkeypatch):
    monkeypatch.setattr(sunucu, "_ulasilamayanlar",
                        lambda kimlikler: list(kimlikler))
    assert _paket(ev, "tv", [["c"]], es=None) == (
        503, {"hata": sunucu.EVDE_DEGIL})
    assert ev.suruculer["tv"].paketler == []


def test_isaretci_durum_onbellegini_silmez(ev):
    nesil = dict(sunucu._DURUM_NESLI)
    sunucu._DURUM["tv"] = "onceki"
    try:
        for _ in range(3):
            assert _paket(ev, "tv", [["m", 1, 1]])[0] == 200
        assert sunucu._DURUM.get("tv") == "onceki"
        assert sunucu._DURUM_NESLI.get("tv") == nesil.get("tv")
    finally:
        sunucu._DURUM.pop("tv", None)


def test_isaretci_rutin_ve_eylem_degil(ev):
    kod, yanit = ev.json("POST", "/eylem/tv/isaretci", {"deger": "c"},
                         es=TELEFON)
    assert kod == 404
    eylemler = {e["ad"] for e in
                ev.json("GET", "/cihazlar", es=TELEFON)[1]["tv"]["eylemler"]}
    assert not {"isaretci", "logo", "menu"} & eylemler


def test_logo_png_ve_onbellek_basligi(ev):
    kod, metin, yanit = ev.ham("GET", "/logo/tv/plex", es=YABANCI)
    assert kod == 200
    assert yanit.getheader("Content-Type") == "image/png"
    assert yanit.getheader("X-Content-Type-Options") == "nosniff"
    assert yanit.getheader("Cache-Control") == "private, max-age=3600"
    assert metin.endswith("PNG\r\n\x1a\n" + "p" * 40)


@pytest.mark.parametrize("yol", [
    "/logo/tv/netflix", "/logo/tv", "/logo/tv/", "/logo/tv/plex/x",
    "/logo/lamba/plex", "/logo/hic_yok/plex", "/logo/tv%2fplex",
    "/logo/tv/..%2fgizli.json"])
def test_logo_olmayan_404(ev, yol):
    assert ev.ham("GET", yol, es=TELEFON)[0] == 404


def test_logo_ozel_cihaz_misafire_bilinmeyenle_ayni(ev):
    ozel = ev.json("GET", "/logo/kasa/plex", es=YABANCI)
    yok = ev.json("GET", "/logo/hic_yok/plex", es=YABANCI)
    assert ozel == yok == (404, {"hata": "bilinmeyen cihaz"})
    assert ev.ham("GET", "/logo/kasa/plex", es=TELEFON)[0] == 200


def test_sabit_uygulamalar_sir_sayilmaz():
    """Uygulama adlari hata metninden karartilmasin (gizli deger degil)."""
    assert "sabit_uygulamalar" in sunucu.SIR_OLMAYANLAR


def test_tv_kapali_hatasi_isaretli():
    assert webos.TvKapali("x").cihaz_kapali is True
    assert not getattr(RuntimeError("x"), "cihaz_kapali", False)


def test_menu_yolu_tvye_de_acik(ev):
    ev.suruculer["tv"].menu = lambda: {"uygulamalar": [], "sabitler": []}
    assert ev.json("GET", "/menu/tv", es=TELEFON) == (
        200, {"uygulamalar": [], "sabitler": []})
