"""TV uygulama listesi, sabitlenmis uygulamalar ve logolar: yalniz TV'nin
kendi adresinden, boy/imza denetimiyle, depo disindaki klasore. Gercek TV
yok; indirme denemesi yalniz 127.0.0.1'deki kucuk sunucuya."""
import http.server
import json
import threading

import pytest

from ev.suruculer import webos
from ev.suruculer.webos import simge_dizini as SIMGE_DIZINI_ASIL
from ev.tests.test_webos_oturum import kur  # noqa: F401  (fikstur)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 40

UYGULAMALAR = [
    {"id": "com.plexapp.plex", "title": "Plex",
     "largeIcon": "http://192.0.2.26:3000/resources/a/plex.png",
     "icon": "http://192.0.2.26:3000/resources/a/plex-k.png"},
    {"id": "smartiptv", "title": "Smart IPTV",
     "icon": "http://192.0.2.26:3000/resources/b/siptv.png"},
    {"id": "youtube.leanback.v4", "title": "YouTube",
     "largeIcon": "/usr/palm/applications/youtube/large.png",
     "icon": "http://192.0.2.26:3000/resources/c/yt.png"},
    {"id": "netflix", "title": "Netflix",
     "icon": "http://baska-bir-yer.example/netflix.png"},
    {"id": "amazon", "title": "Prime Video"},
]
GIRISLER = [{"id": "HDMI_1", "label": "HDMI 1", "appId": "com.webos.app.hdmi1"}]


def test_simge_dizini_kurali(tmp_path):
    assert SIMGE_DIZINI_ASIL({"HAALAND_DURUM_DIZINI": str(tmp_path)}) == \
        tmp_path / "tv-simge"
    assert SIMGE_DIZINI_ASIL({"XDG_STATE_HOME": str(tmp_path)}) == \
        tmp_path / "haaland" / "tv-simge"
    yol = SIMGE_DIZINI_ASIL({})
    assert yol.parts[-4:] == (".local", "state", "haaland", "tv-simge")


def test_simge_turu():
    assert webos.simge_turu(PNG) == "image/png"
    assert webos.simge_turu(JPG) == "image/jpeg"
    assert webos.simge_turu(b"<svg") is None
    assert webos.simge_turu(b"GIF89a") is None


def test_depo_dosya_adini_istekten_turetmez(tmp_path):
    d = webos.SimgeDeposu(tmp_path / "tv")
    assert d.simge_yaz("../../kotu", PNG)
    dosyalar = sorted(p.name for p in (tmp_path / "tv").iterdir())
    assert "liste.json" in dosyalar
    adli = [n for n in dosyalar if n.endswith(".png")]
    assert len(adli) == 1 and "kotu" not in adli[0] and "/" not in adli[0]
    assert not (tmp_path / "kotu").exists()
    assert d.simge("../../kotu") == (PNG, "image/png")
    assert d.simge("baska") is None
    # yeni nesne ayni diskten okur
    assert webos.SimgeDeposu(tmp_path / "tv").simge("../../kotu")[1] == "image/png"


def test_depo_boy_ve_imza_denetler(tmp_path):
    d = webos.SimgeDeposu(tmp_path)
    assert not d.simge_yaz("a", b"<html>")
    assert not d.simge_yaz("a", PNG + b"\x00" * webos.SIMGE_SINIRI)
    assert d.simge_yaz("b", JPG)
    assert d.simgeli() == {"b"}


def test_depo_bozuk_liste_bos_sayilir_yazilamazsa_cokmez(tmp_path):
    (tmp_path / "liste.json").write_text("{bozuk")
    d = webos.SimgeDeposu(tmp_path)
    assert d.liste() == {"uygulamalar": [], "girisler": []}
    dosya = tmp_path / "dosya"
    dosya.write_text("klasor degil")
    d2 = webos.SimgeDeposu(dosya / "alt")
    assert d2.simge_yaz("a", PNG) is False
    d2.liste_yaz([{"kimlik": "a", "ad": "A"}], [])    # hata yutulur


def test_depo_sozlukte_klasor_disina_isaret_eden_ad_okunmaz(tmp_path):
    (tmp_path / "liste.json").write_text(json.dumps(
        {"simgeler": {"x": "../disari.png", "y": ".gizli"}}))
    (tmp_path.parent / "disari.png").write_bytes(PNG)
    d = webos.SimgeDeposu(tmp_path)
    assert d.simge("x") is None and d.simge("y") is None


def _indirme_sahtesi(s, monkeypatch, icerik=None):
    istenen = []

    def indir(url):
        istenen.append(url)
        return (icerik or {}).get(url, PNG)
    monkeypatch.setattr(s, "_simge_indir", indir)
    return istenen


def test_simge_yalniz_tvnin_kendi_adresinden(kur, monkeypatch):
    s, *_ = kur()
    istenen = _indirme_sahtesi(s, monkeypatch)
    assert s._simge_al("http://192.0.2.26:3000/r/a.png") == PNG
    assert s._simge_al("https://192.0.2.26:3001/r/a.png") == PNG
    for kotu in ("http://baska.example/a.png", "ftp://192.0.2.26/a.png",
                 "file:///etc/passwd", "http://192.0.2.260/a.png",
                 "http://192.0.2.26" "@evil.example/a.png", "/usr/palm/a.png"):
        assert s._simge_al(kotu) is None
    assert istenen == ["http://192.0.2.26:3000/r/a.png",
                       "https://192.0.2.26:3001/r/a.png"]


def test_simge_boy_ve_imza(kur, monkeypatch):
    s, *_ = kur()
    _indirme_sahtesi(s, monkeypatch, {
        "http://192.0.2.26/buyuk.png": PNG + b"\x00" * webos.SIMGE_SINIRI,
        "http://192.0.2.26/html.png": b"<html>"})
    assert s._simge_al("http://192.0.2.26/buyuk.png") is None
    assert s._simge_al("http://192.0.2.26/html.png") is None


def test_durum_listeyi_ve_logolari_saklar_menu_tvye_gitmez(kur, monkeypatch):
    s, hal, olaylar, _ = kur(uygulamalar=UYGULAMALAR, girisler=GIRISLER)
    istenen = _indirme_sahtesi(s, monkeypatch)
    s.durum()
    # yalniz TV'nin kendi adresindeki logolar; largeIcon yerel yolsa icon
    assert sorted(istenen) == sorted([
        "http://192.0.2.26:3000/resources/a/plex.png",
        "http://192.0.2.26:3000/resources/b/siptv.png",
        "http://192.0.2.26:3000/resources/c/yt.png"])
    once = len(olaylar)

    def yasak(*a, **k):
        raise AssertionError("menu TV'ye gitmemeli")
    monkeypatch.setattr(s, "_tv", yasak)
    m = s.menu()
    assert len(olaylar) == once
    assert m["sabitler"] == ["com.plexapp.plex", "smartiptv",
                             "youtube.leanback.v4", "netflix"]
    assert {u["kimlik"]: u["logo"] for u in m["uygulamalar"]} == {
        "com.plexapp.plex": True, "smartiptv": True,
        "youtube.leanback.v4": True, "netflix": False, "amazon": False}
    assert m["girisler"] == [{"kimlik": "HDMI_1", "ad": "HDMI 1"}]
    assert m["taze"] is True
    assert "192.0.2.26" not in json.dumps(m) and "http" not in json.dumps(m)
    assert s.logo("smartiptv") == (PNG, "image/png")
    assert s.logo("netflix") is None and s.logo("") is None
    assert s.logo(None) is None


def test_tv_kapaliyken_liste_ve_logolar_diskten(kur, monkeypatch):
    s, hal, olaylar, saat = kur(uygulamalar=UYGULAMALAR, girisler=GIRISLER)
    _indirme_sahtesi(s, monkeypatch)
    s.durum()
    # servis yeniden basladi, TV kapali, internet yok
    s2, hal2, olaylar2, _ = kur(ulasilir=False)
    assert s2.durum() == {"acik": False, "ulasiliyor": False}
    m = s2.menu()
    assert [u["ad"] for u in m["uygulamalar"]][:2] == ["Plex", "Smart IPTV"]
    assert m["taze"] is False
    assert s2.logo("com.plexapp.plex") == (PNG, "image/png")


def test_sabit_uygulamalar_kayittan_adla(kur, monkeypatch):
    s, *_ = kur(uygulamalar=UYGULAMALAR)
    _indirme_sahtesi(s, monkeypatch)
    s.durum()
    s.cihaz["sabit_uygulamalar"] = ["Netflix", "prime", "Olmayan", "netflix"]
    assert s.menu()["sabitler"] == ["netflix", "amazon"]
    s.cihaz["sabit_uygulamalar"] = []
    assert s.menu()["sabitler"] == []
    s.cihaz["sabit_uygulamalar"] = "Plex"           # bozuk: varsayilan
    assert s.menu()["sabitler"][0] == "com.plexapp.plex"


def test_indirilemeyen_logo_hemen_yeniden_denenmez(kur, monkeypatch):
    s, hal, olaylar, saat = kur(uygulamalar=UYGULAMALAR[:1])
    istenen = _indirme_sahtesi(s, monkeypatch, {
        "http://192.0.2.26:3000/resources/a/plex.png": b"bozuk"})
    s.durum()
    s.durum()
    assert len(istenen) == 1
    saat.an += webos.SIMGE_YENIDEN_SN + 1
    s.durum()
    assert len(istenen) == 2


# --- gercek indirme: yalniz 127.0.0.1 ---

class _Isleyici(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/yonlen.png":
            self.send_response(302)
            self.send_header("Location", "http://192.0.2.99/disari.png")
            self.end_headers()
            return
        govde = PNG if self.path == "/plex.png" else PNG + b"\x00" * (
            webos.SIMGE_SINIRI + 10)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def log_message(self, *a):
        pass


@pytest.fixture
def yerel_sunucu():
    sunucu = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Isleyici)
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    yield sunucu.server_address[1]
    sunucu.shutdown()
    sunucu.server_close()


def test_gercek_indirme_yonlendirme_izlemez_boy_sinirli(yerel_sunucu):
    s = webos.WebosSurucu({"adres": "127.0.0.1", "mac": []},
                          {"webos_anahtar": "A"})
    taban = "http://127.0.0.1:%d" % yerel_sunucu
    assert s._simge_al(taban + "/plex.png") == PNG
    assert s._simge_al(taban + "/yonlen.png") is None
    assert s._simge_al(taban + "/buyuk.png") is None


def test_depo_ayni_anda_istenince_tek_depo_kurulur(tmp_path, monkeypatch):
    """durum() ilk okumada depoyu iki is parcacigindan ister (liste yazan
    arka plan isi + eksik logolara bakan dongu). Iki depo kurulursa logolar
    birine, liste digerine yazilir; sayfa logoyu hic goremez (onizleme
    testinin yuk altinda dusmesinin nedeni). Depo kilitle, bir kez kurulur."""
    from ev.tests.test_webos_oturum import CIHAZ, GIZLI
    s = webos.WebosSurucu(dict(CIHAZ), dict(GIZLI))
    kurulan = []
    bekle = threading.Event()

    def yavas_kur():
        kurulan.append(threading.current_thread().name)
        bekle.wait(0.3)          # yariyi genislet: oteki de bu arada sorsun
        return webos.SimgeDeposu(tmp_path / str(len(kurulan)))

    monkeypatch.setattr(s, "_depo_kur", yavas_kur)
    alinan = []
    isler = [threading.Thread(target=lambda: alinan.append(s._depo_al()))
             for _ in range(2)]
    for i in isler:
        i.start()
    for i in isler:
        i.join(5)
    assert len(kurulan) == 1
    assert len(alinan) == 2 and alinan[0] is alinan[1] is s._depo_al()
