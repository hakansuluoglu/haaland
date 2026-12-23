"""Ana ekran simgesi (PWA): iPhone "Ana Ekrana Ekle" ve tarayici sekmesi.

  GET /simge/180.png  /simge/192.png  /simge/512.png   sabit PNG dosyalari
  GET /manifest.webmanifest                            ad + simgeler

Yollar SABITTIR: istekten dosya adi turetilmez (/simge/../gizli.json 404).
Simge `logo/` ve iOS uygulamasinin simgesinden uretildi (opak kare; koseleri
iPhone yuvarlar).
"""
import json
import struct

import pytest

from ev import sunucu
from ev.tests.erisim_dunyasi import YABANCI, Ev


@pytest.fixture()
def ev(tmp_path, monkeypatch):
    kurulu = Ev(tmp_path, monkeypatch)
    yield kurulu
    kurulu.kapat()


def _png_boyu(veri):
    assert veri[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", veri[16:24])


@pytest.mark.parametrize("boy", [180, 192, 512])
def test_simge_dosyalari_dogru_boyda_png(boy):
    veri = (sunucu.SIMGE_DIZINI / ("simge-%d.png" % boy)).read_bytes()
    assert _png_boyu(veri) == (boy, boy)


@pytest.mark.parametrize("boy", [180, 192, 512])
def test_simge_yolu_png_verir_misafire_de(ev, boy):
    # misafir de alir: ana ekran simgesi gizli bir sey degil
    kod, _, yanit = ev.ham("GET", "/simge/%d.png" % boy, es=YABANCI)
    assert kod == 200
    assert yanit.getheader("Content-Type") == "image/png"
    assert yanit.getheader("X-Content-Type-Options") == "nosniff"


@pytest.mark.parametrize("yol", ["/simge/", "/simge/100.png",
                                 "/simge/../gizli.json", "/simge/180.png/x",
                                 "/simge/simge-180.png"])
def test_bilinmeyen_simge_yolu_404(ev, yol):
    assert ev.ham("GET", yol)[0] == 404


def test_manifest_ad_ve_simgeler(ev):
    kod, metin, yanit = ev.ham("GET", "/manifest.webmanifest", es=YABANCI)
    assert kod == 200
    assert yanit.getheader("Content-Type").startswith(
        "application/manifest+json")
    m = json.loads(metin)
    assert m["name"] == "Haaland" and m["short_name"] == "Haaland"
    assert m["display"] == "standalone" and m["start_url"] == "/"
    assert {s["src"] for s in m["icons"]} == {"/simge/192.png",
                                             "/simge/512.png"}


def test_panel_simgeyi_ve_manifesti_gosterir():
    sayfa = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")
    assert '<link rel="apple-touch-icon" href="/simge/180.png">' in sayfa
    assert '<link rel="manifest" href="/manifest.webmanifest">' in sayfa
    assert '<link rel="icon" type="image/png" href="/simge/192.png">' in sayfa
    assert '<meta name="apple-mobile-web-app-title" content="Haaland">' in sayfa
    assert "manifest-src 'self'" in sunucu.SAYFA_CSP
