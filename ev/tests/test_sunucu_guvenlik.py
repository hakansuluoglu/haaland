"""Sunucu ev agina acilmadan onceki guvenlik denetimi.

Uc soru: (1) istek yolu diskten panel sayfasindan baska dosya okutabilir mi,
(2) govde boyu sinirli mi, (3) hata yanitlari sir ya da yigin izi sizdirir mi.
Ek olarak: baska bir sitenin tarayici uzerinden komut gondermesi (Origin) ve
DNS rebinding (Host) kapali mi.
"""
import http.client
import json
import threading

import pytest

from ev import saglik, sunucu

SIR = "COK-GIZLI-ANAHTAR-123"
ADRES = "10.11.12.13"


class SirSacanSurucu:
    """Hata mesajina sir ve adres karistiran kotu huylu surucu."""

    def __init__(self):
        self.cagrilar = []

    def eylem(self, ad, deger=None):
        if ad == "patla":
            raise OSError("baglanti %s reddetti (token=%s)" % (ADRES, SIR))
        if ad == "durum":
            return {"acik": True}
        if ad not in ("ac", "kapat", "parlaklik"):
            raise KeyError(ad)
        self.cagrilar.append((ad, deger))

    def saglik(self):
        raise OSError("ulasilamadi: %s anahtar %s" % (ADRES, SIR))


CIHAZLAR = {"lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                      "surucu": "wiz", "adres": ADRES, "takma_adlar": []}}
GIZLI = {"bir_token": SIR, "ic_ice": {"access_token": SIR + "-ic"}}
RUTINLER = {"dene": {"tetik": ["dene"],
                     "eylemler": [{"cihaz": "lamba", "eylem": "patla"}]}}


@pytest.fixture()
def servis(tmp_path, monkeypatch):
    # Panel sayfasi gecici bir dizinden okunur; yanina "sir" dosyalari konur
    # ki yol oyunlariyla onlara ulasilamadigi gercekten sinansin.
    (tmp_path / "panel.html").write_text("<!doctype html>PANEL",
                                         encoding="utf-8")
    (tmp_path / "gizli.json").write_text(json.dumps({"x": SIR}),
                                         encoding="utf-8")
    (tmp_path / "cihazlar.json").write_text(json.dumps({"x": SIR}),
                                            encoding="utf-8")
    monkeypatch.setattr(sunucu, "KOK", tmp_path)
    suruculer = {"lamba": SirSacanSurucu()}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR, esik=1)
    takip.kontrol_turu()  # /saglik'ta hata metni olussun
    sunucu.kur(CIHAZLAR, GIZLI, suruculer, RUTINLER, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield s.server_address[1], suruculer
    s.shutdown()
    s.server_close()


def _ham(port, yontem, yol, govde=None, basliklar=None):
    """http.client yolu oldugu gibi yollar (urllib gibi duzeltmez)."""
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        baglanti.request(yontem, yol, body=govde, headers=basliklar or {})
        yanit = baglanti.getresponse()
        return yanit.status, yanit.read().decode("utf-8", "replace"), yanit
    finally:
        baglanti.close()


# --- (1) diskten dosya okutma ---

YOL_OYUNLARI = [
    "/gizli.json", "/cihazlar.json", "/panel.html", "/ev/gizli.json",
    "/../gizli.json", "/../../etc/passwd", "/%2e%2e/gizli.json",
    "/..%2fgizli.json", "/%2e%2e%2fgizli.json", "/./gizli.json",
    "//gizli.json", "/panel.html/../gizli.json", "/static/../gizli.json",
    "/.git/config", "/sunucu.py", "/durum/../gizli.json",
    "/durum/..%2fgizli.json", "/rutinler/../gizli.json",
    "/cihazlar/../gizli.json", "/\\..\\gizli.json",
]


@pytest.mark.parametrize("yol", YOL_OYUNLARI)
def test_get_baska_dosya_okutmaz(servis, yol):
    port, _ = servis
    kod, govde, _ = _ham(port, "GET", yol)
    assert kod in (400, 404), "%s -> %d" % (yol, kod)
    assert SIR not in govde
    assert "PANEL" not in govde


@pytest.mark.parametrize("yol", [
    "/eylem/../gizli.json", "/eylem/lamba/../../gizli.json",
    "/eylem/..%2f..%2fgizli.json/ac", "/eylem/lamba%2f..%2f..%2fgizli/ac",
    "/rutin/../gizli.json", "/rutin/..%2fgizli.json", "/komut/../gizli.json",
])
def test_post_baska_dosya_okutmaz(servis, yol):
    port, suruculer = servis
    kod, govde, _ = _ham(port, "POST", yol, govde=b"")
    assert kod in (400, 404), "%s -> %d" % (yol, kod)
    assert SIR not in govde
    assert suruculer["lamba"].cagrilar == []


def test_kok_yalniz_panel_sayfasini_verir(servis):
    port, _ = servis
    for yol in ("/", "/?dosya=gizli.json", "/?../gizli.json", "/#x"):
        kod, govde, yanit = _ham(port, "GET", yol)
        assert kod == 200
        assert govde == "<!doctype html>PANEL"
        assert yanit.getheader("Content-Type").startswith("text/html")


def test_yanitlar_koruyucu_basliklar_tasir(servis):
    port, _ = servis
    _, _, sayfa = _ham(port, "GET", "/")
    assert sayfa.getheader("X-Content-Type-Options") == "nosniff"
    assert "frame-ancestors 'none'" in sayfa.getheader(
        "Content-Security-Policy")
    _, _, liste = _ham(port, "GET", "/cihazlar")
    assert liste.getheader("X-Content-Type-Options") == "nosniff"
    assert liste.getheader("Cache-Control") == "no-store"
    # Python/surum bilgisi disari verilmez.
    assert "Python" not in (liste.getheader("Server") or "")


# --- (2) govde siniri ---

def test_buyuk_govde_413(servis):
    port, suruculer = servis
    buyuk = b"x" * (sunucu.GOVDE_SINIRI + 1)
    kod, govde, _ = _ham(port, "POST", "/eylem/lamba/parlaklik", govde=buyuk)
    assert kod == 413
    assert "hata" in json.loads(govde)
    assert suruculer["lamba"].cagrilar == []


@pytest.mark.parametrize("yol", ["/komut", "/komut/dene"])
def test_buyuk_komut_govdesi_413(servis, yol):
    port, _ = servis
    buyuk = b"a" * (sunucu.GOVDE_SINIRI + 1)
    assert _ham(port, "POST", yol, govde=buyuk)[0] == 413


@pytest.mark.parametrize("boy", ["-1", "abc", "1e3", ""])
def test_bozuk_content_length_400(servis, boy):
    port, suruculer = servis
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        baglanti.putrequest("POST", "/eylem/lamba/ac")
        baglanti.putheader("Content-Length", boy)
        baglanti.endheaders()
        yanit = baglanti.getresponse()
        assert yanit.status == 400
        yanit.read()
    finally:
        baglanti.close()
    assert suruculer["lamba"].cagrilar == []


def test_sinir_altindaki_govde_gecer(servis):
    port, suruculer = servis
    kod, _, _ = _ham(port, "POST", "/eylem/lamba/parlaklik",
                     govde=json.dumps({"deger": 40}).encode())
    assert kod == 200
    assert suruculer["lamba"].cagrilar == [("parlaklik", 40)]


def test_deger_yalniz_sayi_ya_da_metin(servis):
    port, suruculer = servis
    for kotu in ({"deger": {"a": 1}}, {"deger": [1, 2]}):
        kod, _, _ = _ham(port, "POST", "/eylem/lamba/parlaklik",
                         govde=json.dumps(kotu).encode())
        assert kod == 400
    assert suruculer["lamba"].cagrilar == []


@pytest.mark.parametrize("yol", ["/komut", "/komut/dene"])
def test_komut_bozuk_utf8_400(servis, yol):
    port, _ = servis
    assert _ham(port, "POST", yol, govde=b"\xff\xfe\xfd")[0] == 400


# --- (3) hata yanitlari sir sizdirmaz ---

def test_surucu_hatasi_sir_ve_adres_sizdirmaz(servis):
    port, _ = servis
    kod, govde, _ = _ham(port, "POST", "/eylem/lamba/patla", govde=b"")
    assert kod == 502
    assert SIR not in govde and ADRES not in govde
    assert "reddetti" in json.loads(govde)["hata"]  # mesajin kalani durur


def test_saglik_hatasi_sir_sizdirmaz(servis):
    port, _ = servis
    kod, govde, _ = _ham(port, "GET", "/saglik")
    assert kod == 200
    veri = json.loads(govde)
    assert veri["lamba"]["kopuk"] is True
    assert "ulasilamadi" in veri["lamba"]["hata"]
    assert SIR not in govde and ADRES not in govde


def test_rutin_adim_hatasi_sir_sizdirmaz(servis):
    port, _ = servis
    kod, govde, _ = _ham(port, "POST", "/rutin/dene", govde=b"")
    assert kod == 200
    assert SIR not in govde and ADRES not in govde


def test_cihaz_listesi_sir_ve_adres_sizdirmaz(servis):
    port, _ = servis
    for yol in ("/cihazlar", "/rutinler", "/durum/lamba"):
        kod, govde, _ = _ham(port, "GET", yol)
        assert kod == 200, yol
        assert SIR not in govde and ADRES not in govde


def test_beklenmeyen_hata_500_ayrinti_vermez(servis, monkeypatch, capsys):
    port, _ = servis

    def patla():
        raise RuntimeError("ic hata %s" % SIR)

    monkeypatch.setattr(sunucu._TAKIP, "durum", patla)
    kod, govde, _ = _ham(port, "GET", "/saglik")
    assert kod == 500
    assert json.loads(govde) == {"hata": "sunucu hatasi"}
    assert SIR not in govde and "Traceback" not in govde
    # Ayrinti yalniz sunucunun kendi terminaline duser.
    assert "ic hata" in capsys.readouterr().err


def test_beklenmeyen_hata_post_500_ayrinti_vermez(servis, monkeypatch):
    port, _ = servis

    def patla(*a, **k):
        raise RuntimeError("ic hata %s" % SIR)

    monkeypatch.setattr(sunucu.rutin, "calistir", patla)
    kod, govde, _ = _ham(port, "POST", "/rutin/dene", govde=b"")
    assert kod == 500
    assert json.loads(govde) == {"hata": "sunucu hatasi"}


def test_gizli_eylem_adlari_cagrilamaz(servis):
    port, _ = servis
    for ad in ("_gonder", "__class__", "gizli", "cihaz", "eylem"):
        kod, govde, _ = _ham(port, "POST", "/eylem/lamba/" + ad, govde=b"")
        assert kod == 404, ad
        assert SIR not in govde


def test_gercek_surucude_gizli_alanlar_eylem_degil():
    """Gercek surucu sinifi: gizli/cihaz/_ozel adlar eylem olarak acilmaz."""
    from ev.suruculer import wiz

    s = wiz.WizSurucu({"adres": ADRES}, {"x": SIR})
    for ad in ("gizli", "cihaz", "_gonder", "eylem", "__dict__"):
        with pytest.raises(KeyError):
            s.eylem(ad)


# --- baska siteden gelen istekler ---

def test_baska_siteden_post_reddedilir(servis):
    port, suruculer = servis
    for origin in ("http://kotu.example", "null",
                   "http://127.0.0.1:%d.kotu.example" % port):
        kod, _, _ = _ham(port, "POST", "/eylem/lamba/ac", govde=b"",
                         basliklar={"Origin": origin})
        assert kod == 403, origin
    assert suruculer["lamba"].cagrilar == []


def test_ayni_siteden_ve_originsiz_post_gecer(servis):
    port, suruculer = servis
    kod, _, _ = _ham(port, "POST", "/eylem/lamba/ac", govde=b"",
                     basliklar={"Origin": "http://127.0.0.1:%d" % port})
    assert kod == 200
    kod, _, _ = _ham(port, "POST", "/eylem/lamba/kapat", govde=b"")
    assert kod == 200  # ses servisi gibi tarayici olmayan istemci
    assert suruculer["lamba"].cagrilar == [("ac", None), ("kapat", None)]


@pytest.mark.parametrize("host,beklenen", [
    ("192.168.1.50:8757", True), ("127.0.0.1", True), ("localhost:8757", True),
    ("benim-mac.local:8757", True), ("evpi:8757", True), ("[::1]:8757", True),
    ("kotu.example:8757", False), ("kotu.example", False),
    ("192.168.1.50.kotu.example", False), ("local.kotu.example", False),
])
def test_host_denetimi(host, beklenen):
    assert sunucu._host_gecerli(host) is beklenen


def test_yabanci_host_basligi_403(servis):
    port, suruculer = servis
    kod, govde, _ = _ham(port, "GET", "/cihazlar",
                         basliklar={"Host": "kotu.example:%d" % port})
    assert kod == 403
    assert "Lamba" not in govde
    kod, _, _ = _ham(port, "POST", "/eylem/lamba/ac", govde=b"",
                     basliklar={"Host": "kotu.example",
                                "Origin": "http://kotu.example"})
    assert kod == 403
    assert suruculer["lamba"].cagrilar == []


# --- EV_HOST ---

def test_varsayilan_yalniz_bu_makine():
    assert sunucu.host_oku({}) == "127.0.0.1"
    assert sunucu.host_oku({"EV_HOST": ""}) == "127.0.0.1"
    assert sunucu.host_oku({"EV_HOST": "0.0.0.0"}) == "0.0.0.0"


def test_sunucu_olustur_varsayilan_yerel():
    s = sunucu.sunucu_olustur(port=0)
    try:
        assert s.server_address[0] == "127.0.0.1"
    finally:
        s.server_close()


def test_adres_satirlari_yerel():
    satirlar = sunucu.adres_satirlari("127.0.0.1", 8757, lan=lambda: "x")
    assert satirlar == ["http://127.0.0.1:8757  (yalniz bu makine)"]


def test_adres_satirlari_ev_agi():
    satirlar = sunucu.adres_satirlari("0.0.0.0", 8757,
                                      lan=lambda: "192.168.1.50")
    metin = "\n".join(satirlar)
    assert "http://127.0.0.1:8757" in metin
    assert "http://192.168.1.50:8757" in metin


def test_adres_satirlari_ev_agi_adres_bulunamazsa():
    satirlar = sunucu.adres_satirlari("0.0.0.0", 8757, lan=lambda: None)
    metin = "\n".join(satirlar)
    assert "http://127.0.0.1:8757" in metin
    assert "bulunamadi" in metin


def test_lan_adresi_patlamaz():
    adres = sunucu.lan_adresi()
    assert adres is None or adres.count(".") == 3


def test_calistir_ev_agina_acilinca_adresi_ve_uyariyi_yazar(monkeypatch,
                                                             capsys):
    """calistir() gercek kayda/cihaza dokunmadan: hangi adrese baglandigi
    ve ne yazdigi."""
    baglanan = []

    class SahteSunucu:
        def serve_forever(self):
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    def sahte_olustur(port, host):
        baglanan.append((host, port))
        return SahteSunucu()

    monkeypatch.setattr(sunucu.kayit, "yukle", lambda: ({}, {}))
    monkeypatch.setattr(sunucu.surucu, "olustur", lambda c, g: {})
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: {})
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat", lambda takip: None)
    monkeypatch.setattr(sunucu, "sunucu_olustur", sahte_olustur)
    monkeypatch.setattr(sunucu, "lan_adresi", lambda: "192.168.1.50")

    monkeypatch.setenv("EV_HOST", "0.0.0.0")
    sunucu.calistir(port=8757)
    cikti = capsys.readouterr().out
    assert baglanan == [("0.0.0.0", 8757)]
    assert "http://192.168.1.50:8757" in cikti
    assert "sifre yok" in cikti

    monkeypatch.delenv("EV_HOST")
    sunucu.calistir(port=8757)
    cikti = capsys.readouterr().out
    assert baglanan[-1] == ("127.0.0.1", 8757)
    assert "192.168.1.50" not in cikti and "sifre yok" not in cikti
