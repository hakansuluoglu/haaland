"""Panel sayfasi ve odalarin gorunen adlari.

  GET /      panel.html
  GET /yeni  ayni sayfa (eski adres; acik kalmis yer imleri bozulmasin)

Yollar SABITTIR: istekten dosya adi turetilmez. Erisim ve ev kapilari bu
yollara da aynen uygulanir (her yolun misafir sondasi:
test_sunucu_erisim_yollar.py).
"""
import json

import pytest

from ev import sunucu
from ev.tests import ornekler
from ev.tests.erisim_dunyasi import TELEFON, YABANCI, Ev

PANEL = "<!doctype html>PANEL"
SAYFA_YOLLARI = ["/", "/yeni"]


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


# --- /, /yeni ---

@pytest.mark.parametrize("yol", SAYFA_YOLLARI)
def test_sayfa_yollari_panel_sayfasini_verir(ev, yol):
    kod, metin, yanit = ev.ham("GET", yol)
    assert (kod, metin) == (200, PANEL), yol
    assert yanit.getheader("Content-Type").startswith("text/html")
    assert yanit.getheader("Content-Security-Policy") == sunucu.SAYFA_CSP
    assert yanit.getheader("Cache-Control") == "no-store"


def test_panel_tek_sabit_dosyadir():
    assert sunucu.PANEL_DOSYASI == "panel.html"


def test_sayfa_her_istekte_diskten_okunur(ev):
    for yol in SAYFA_YOLLARI:
        (sunucu.KOK / "panel.html").write_text(
            "<!doctype html>DEGISTI " + yol, encoding="utf-8")
        assert ev.ham("GET", yol)[1] == "<!doctype html>DEGISTI " + yol


@pytest.mark.parametrize("yol", [
    "/yeni/", "/yok/", "/yeni/../gizli.json", "/yok/gizli.json",
    "/panel.html", "/sunucu.py", "/yeni.html", "/Yeni", "/YOK",
    "/yeni%2f..%2fgizli.json", "/yeni//", "/./yeni"])
def test_sayfa_yollari_tam_eslesir_dosya_adi_turetilmez(ev, yol):
    kod, yanit = ev.json("GET", yol)
    assert (kod, yanit) == (404, {"hata": "boyle bir yol yok"}), yol


def test_sayfa_yollari_sorgu_ve_capa_ile_de_ayni(ev):
    assert ev.ham("GET", "/yeni?x=../gizli.json")[1] == PANEL
    assert ev.ham("GET", "/?dosya=gizli.json#a")[1] == PANEL


def test_sayfa_yollarina_post_yok(ev):
    assert ev.json("POST", "/yeni", govde="")[0] == 404


@pytest.mark.parametrize("yol", SAYFA_YOLLARI)
def test_sayfa_yollari_misafire_ve_izinliye_acik(ev, yol):
    for es in (YABANCI, TELEFON, None):
        assert ev.ham("GET", yol, es=es)[0] == 200


@pytest.mark.parametrize("yol", SAYFA_YOLLARI)
def test_kilit_kipinde_sayfa_yollari_izin_yok_sayfasini_verir(kilitli, yol):
    kod, metin, yanit = kilitli.ham("GET", yol, es=YABANCI)
    assert (kod, metin) == (403, sunucu.KILIT_SAYFASI)
    assert yanit.getheader("Content-Type").startswith("text/html")
    assert PANEL not in metin
    assert kilitli.ham("GET", yol, es=TELEFON)[0] == 200    # izinli girer
    assert kilitli.ham("GET", yol)[0] == 200                # bu makine


@pytest.mark.parametrize("yol", SAYFA_YOLLARI)
def test_evde_degilken_sayfa_yollari_yabanciya_kapali(ev, monkeypatch, yol):
    monkeypatch.setattr(sunucu, "_evde_degil", lambda: True)
    for es in (YABANCI, TELEFON):
        kod, yanit = ev.json("GET", yol, es=es)
        assert (kod, yanit) == (403, {"hata": sunucu.ISTEMCI_REDDI})
    assert ev.ham("GET", yol)[0] == 200         # bu makinenin kendisi


@pytest.mark.parametrize("yol", SAYFA_YOLLARI)
def test_sayfa_yollari_host_denetiminden_gecer(ev, yol):
    kod, yanit = ev.json("GET", yol, basliklar={"Host": "kotu.example"})
    assert kod == 403 and "IP adresiyle" in yanit["hata"]


# --- odalarin gorunen adlari (odalar.json) ---

def _odalar(ev, es=None):
    return {o["kimlik"]: o for o in ev.json("GET", "/odalar", es=es)[1]}


def _oda_dosyasi(ev, tmp_path, monkeypatch, icerik):
    dosya = tmp_path / "odalar.json"
    if icerik is not None:
        dosya.write_text(icerik if isinstance(icerik, str)
                         else json.dumps(icerik, ensure_ascii=False),
                         encoding="utf-8")
    monkeypatch.setattr(sunucu, "_ODA_DOSYASI", dosya)
    return dosya


def test_oda_dosyasi_verilmezse_ad_kayittaki_gibi(ev):
    assert sunucu._ODA_DOSYASI is None
    assert _odalar(ev)["salon"]["ad"] == "Salon"       # kayittaki "oda"
    assert "simge" not in _odalar(ev)["salon"]


def test_oda_adi_ve_simgesi_dosyadan_kimlik_degismez(ev, tmp_path,
                                                     monkeypatch):
    once = _odalar(ev)
    _oda_dosyasi(ev, tmp_path, monkeypatch, {
        "salon": {"ad": "Oturma odası", "simge": "koltuk"},
        "kiler": {"ad": "Kiler (alt kat)"}})
    sonra = _odalar(ev)
    assert sonra["salon"]["ad"] == "Oturma odası"
    assert sonra["salon"]["simge"] == "koltuk"
    assert sonra["kiler"]["ad"] == "Kiler (alt kat)"
    assert "simge" not in sonra["kiler"]
    for oda in once:        # ad / simge disinda hicbir sey degismedi
        for alan in ("kimlik", "kroki", "cihazlar"):
            assert sonra[oda][alan] == once[oda][alan]
    assert list(sonra) == list(once)                   # sira da kimlige gore


def test_oda_dosyasi_oda_eklemez_eksik_oda_eski_adiyla_kalir(ev, tmp_path,
                                                            monkeypatch):
    _oda_dosyasi(ev, tmp_path, monkeypatch, {
        "balkon": {"ad": "Balkon"}, "kiler": {"ad": "Kiler deposu"}})
    odalar = _odalar(ev)
    assert "balkon" not in odalar
    assert odalar["salon"]["ad"] == "Salon"
    assert odalar["kiler"]["ad"] == "Kiler deposu"


@pytest.mark.parametrize("icerik", [
    None, "", "{bozuk", "[]", "null", '"salon"',
    {"salon": "Oturma odası"}, {"salon": {"ad": ""}}, {"salon": {"ad": 7}},
    {"salon": {"ad": None, "simge": ["x"]}}, {"salon": {}}, {"salon": None}])
def test_oda_dosyasi_yok_ya_da_bozuksa_bugunku_davranis(ev, tmp_path,
                                                       monkeypatch, icerik):
    once = _odalar(ev)
    _oda_dosyasi(ev, tmp_path, monkeypatch, icerik)
    kod, sonra = ev.json("GET", "/odalar")
    assert kod == 200 and {o["kimlik"]: o for o in sonra} == once


def test_oda_dosyasi_her_istekte_okunur_ve_uzun_deger_kirpilir(
        ev, tmp_path, monkeypatch):
    dosya = _oda_dosyasi(ev, tmp_path, monkeypatch, {"salon": {"ad": "Bir"}})
    assert _odalar(ev)["salon"]["ad"] == "Bir"
    dosya.write_text(json.dumps({"salon": {"ad": "  " + "a" * 200,
                                           "simge": "s" * 99}}),
                     encoding="utf-8")
    salon = _odalar(ev)["salon"]
    assert salon["ad"] == "a" * sunucu.ODA_AD_SINIRI
    assert salon["simge"] == "s" * sunucu.ODA_SIMGE_SINIRI


def test_oda_adi_yalniz_gosterim_sesli_komut_ve_kayit_degismez(
        ev, tmp_path, monkeypatch):
    """Gorunen ad komut eslesmesine girmez: kayittaki "oda" degeri ve
    cihazlarin "oda" alani ayni kalir; "salon" diye soylenen komut calisir,
    yeni adla soylenen calismaz (once de calismiyordu)."""
    _oda_dosyasi(ev, tmp_path, monkeypatch,
                 {"salon": {"ad": "Oturma odası"}})
    assert ev.json("GET", "/cihazlar")[1]["lamba"]["oda"] == "Salon"
    assert ev.cihazlar["lamba"]["oda"] == "Salon"
    assert ev.json("POST", "/komut", "salon lambayı kapat")[0] == 200
    assert ("kapat", None) in ev.suruculer["lamba"].cagrilar
    onceki = len(ev.suruculer["lamba"].cagrilar)
    assert ev.json("POST", "/komut", "oturma odası lambayı aç")[0] in (
        200, 404)
    monkeypatch.setattr(sunucu, "_ODA_DOSYASI", None)
    ayni = ev.json("POST", "/komut", "oturma odası lambayı aç")
    monkeypatch.setattr(sunucu, "_ODA_DOSYASI", tmp_path / "odalar.json")
    assert ev.json("POST", "/komut", "oturma odası lambayı aç") == ayni
    assert len(ev.suruculer["lamba"].cagrilar) >= onceki


def test_misafir_ozel_odanin_adini_dosyadan_da_goremez(ev, tmp_path,
                                                      monkeypatch):
    """Yalniz `ozel` cihaz tutan oda (kiler) misafirde hic yok; dosyada adi
    yazsa da listeye girmez."""
    _oda_dosyasi(ev, tmp_path, monkeypatch,
                 {"kiler": {"ad": "Gizli kiler"}, "salon": {"ad": "Oturma"}})
    misafir = _odalar(ev, es=YABANCI)
    assert set(misafir) == {"salon"} and misafir["salon"]["ad"] == "Oturma"
    assert "Gizli kiler" not in ev.ham("GET", "/odalar", es=YABANCI)[1]
    assert _odalar(ev, es=TELEFON)["kiler"]["ad"] == "Gizli kiler"


def test_kur_oda_dosyasini_alir_ve_sifirlar(ev, tmp_path):
    dosya = tmp_path / "o.json"
    dosya.write_text(json.dumps({"salon": {"ad": "Yeni ad"}}),
                     encoding="utf-8")
    sunucu.kur(ev.cihazlar, {}, ev.suruculer, {}, ev.takip,
               oda_dosyasi=dosya)
    assert sunucu._oda_ozeti()[0]["ad"] == "Yeni ad"
    sunucu.kur(ev.cihazlar, {}, ev.suruculer, {}, ev.takip)
    assert sunucu._ODA_DOSYASI is None


def test_ornek_oda_dosyasi_ornek_kayittaki_odalari_adlandirir(
        ev, monkeypatch):
    """ev/odalar.ornek.json: anahtarlari cihazlar.ornek.json'daki "oda"
    degerleriyle ayni (dosya oda EKLEMEZ, yalniz adlandirir); her odanin
    adi ve sirasi var. Sunucunun kendi okuyucusundan aynen gecer."""
    odalar = json.loads(ornekler.ODALAR.read_text(encoding="utf-8"))
    kayit = json.loads(ornekler.CIHAZLAR.read_text(encoding="utf-8"))
    assert set(odalar) == {c["oda"] for c in kayit.values()}
    assert sorted(o["sira"] for o in odalar.values()) == list(
        range(1, len(odalar) + 1))
    assert all(o["ad"].strip() for o in odalar.values())
    monkeypatch.setattr(sunucu, "_ODA_DOSYASI", ornekler.ODALAR)
    assert sunucu._oda_adlari() == odalar


def test_oda_sirasi_dosyadan(ev, tmp_path, monkeypatch):
    """`sira` veren odalar kucukten buyuge once gelir; vermeyenler sonra,
    kimlige gore. Bicimsiz sira (yazi, eksi, mantiksal) yok sayilir."""
    once = [o["kimlik"] for o in ev.json("GET", "/odalar")[1]]
    assert once == sorted(once) and len(once) >= 2
    son, ilk = once[0], once[-1]            # alfabenin tersine cevir
    _oda_dosyasi(ev, tmp_path, monkeypatch, {ilk: {"sira": 1}, son: {"sira": 2}})
    odalar = ev.json("GET", "/odalar")[1]
    sirali = [o["kimlik"] for o in odalar]
    assert sirali[:2] == [ilk, son]
    assert sirali[2:] == sorted(sirali[2:])
    assert {o["kimlik"]: o.get("sira") for o in odalar}[ilk] == 1
    for bozuk in ("1", -1, True, 1.5, 10000):
        _oda_dosyasi(ev, tmp_path, monkeypatch, {ilk: {"sira": bozuk}})
        odalar = ev.json("GET", "/odalar")[1]
        assert [o["kimlik"] for o in odalar] == once, bozuk
        assert all("sira" not in o for o in odalar), bozuk


# --- /surum: acik kalmis panel guncellemeyi fark etsin ---

def test_surum_sayfa_degisince_degisir(ev, monkeypatch):
    kod, metin, _ = ev.ham("GET", "/surum")
    assert kod == 200
    ilk = json.loads(metin)["panel"]
    assert isinstance(ilk, str) and len(ilk) == 12
    assert json.loads(ev.ham("GET", "/surum")[1])["panel"] == ilk
    (sunucu.KOK / sunucu.PANEL_DOSYASI).write_text(PANEL + "<!-- v2 -->")
    assert json.loads(ev.ham("GET", "/surum")[1])["panel"] != ilk


def test_surum_panel_dosyasinin_parmak_izidir(ev):
    surum = json.loads(ev.ham("GET", "/surum")[1])["panel"]
    assert surum == sunucu.panel_surumu()
    assert json.loads(ev.ham("GET", "/surum")[1])["panel"] == surum
