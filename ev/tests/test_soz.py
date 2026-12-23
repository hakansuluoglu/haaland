"""POST /soz — bas-konus istemcilerinin (Haaland uygulamasi, curl)
yolu: /komut'un "hep 200" hali.

Sinananlar:
  1. ev/soz.py tek basina: govde -> metin (JSON, duz metin, form), yanit bicimi.
  2. Sunucuda: eslesen / eslesmeyen soz, /komut ile ayni cevap metni,
     dikte bicimli girdi ("Işıkları kapat."), bozuk govdeler.
  3. /komut ile AYNI kapilar ve gorunum: misafir `ozel` cihazi oynatamaz,
     kilit, Host / Origin, ev kapisi; bu makine ev disindayken 200 icinde
     "Ev ağında değilim…".
  4. /komut degismedi: eslesmeyen cumle hala 404.

Her sey sahte (ev/tests/erisim_dunyasi.py): suruculer cagrilari yazar,
sunucu 127.0.0.1'de bos bir kapida kosar; gercek cihaz / ag / bulut yok.
"""
import json

import pytest

from ev import soz, sunucu
from ev.tests.erisim_dunyasi import TELEFON, YABANCI, Ev

J = {"Content-Type": "application/json"}
DUZ = {"Content-Type": "text/plain; charset=utf-8"}
FORM = {"Content-Type": "application/x-www-form-urlencoded"}
ANLASILMADI = {"eslesti": False, "cevap": "Bunu anlayamadım."}
EVDE_DEGIL = "Ev ağında değilim; cihazlara ulaşamam"
REDDI = {"hata": "Ev ağında değilim; erişim kapalı"}


def _j(metin):
    return json.dumps({"metin": metin})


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


# --- ev/soz.py: govde -> metin ---

@pytest.mark.parametrize("govde, tur, beklenen", [
    (b"lambay\xc4\xb1 kapat", None, "lambayı kapat"),
    (b"lambay\xc4\xb1 kapat", "text/plain", "lambayı kapat"),
    (b"lambay\xc4\xb1 kapat", "TEXT/PLAIN; charset=utf-8", "lambayı kapat"),
    (b"  \n lambay\xc4\xb1   kapat.\r\n", "text/plain", "lambayı kapat."),
    (_j("lambayı kapat").encode(), "application/json", "lambayı kapat"),
    (_j("  iyi\ngeceler ").encode(), "Application/JSON; charset=utf-8",
     "iyi geceler"),
    (json.dumps({"metin": "film modu", "baska": 1}).encode(),
     "application/json", "film modu"),
    # JSON yollayip basligi koymayan istemci (curl -d): nesne yine cozulur
    (_j("lambayı kapat").encode(), None, "lambayı kapat"),
    (_j("lambayı kapat").encode(), "application/x-www-form-urlencoded",
     "lambayı kapat"),
    # form gonderen istemci: metin alani
    (b"metin=lambay%C4%B1+kapat", "application/x-www-form-urlencoded",
     "lambayı kapat"),
    (b"lambay\xc4\xb1 kapat", "application/x-www-form-urlencoded",
     "lambayı kapat"),
])
def test_metin_coz(govde, tur, beklenen):
    assert soz.metin_coz(govde, tur) == beklenen


@pytest.mark.parametrize("govde, tur, kod", [
    (b"", None, 400),
    (b"   \n\t ", "text/plain", 400),
    (b"\xff\xfe\xfd", "text/plain", 400),
    (b"\xff\xfe\xfd", "application/json", 400),
    (b"{bozuk", "application/json", 400),
    (b"[1, 2]", "application/json", 400),
    (b'"lambayi kapat"', "application/json", 400),
    (b"{}", "application/json", 400),
    (b'{"metin": 5}', "application/json", 400),
    (b'{"metin": null}', "application/json", 400),
    (b'{"metin": ["a"]}', "application/json", 400),
    (b'{"metin": "   "}', "application/json", 400),
    (b'{"metin": ""}', "application/json", 400),
    (b"metin=", "application/x-www-form-urlencoded", 400),
    (b"--sinir\r\nContent-Disposition: form-data; name=\"metin\"\r\n\r\n"
     b"lambayi kapat\r\n--sinir--\r\n", "multipart/form-data; boundary=sinir",
     415),
])
def test_metin_coz_gecersiz(govde, tur, kod):
    with pytest.raises(soz.Gecersiz) as hata:
        soz.metin_coz(govde, tur)
    assert hata.value.kod == kod
    assert str(hata.value)


def test_metin_siniri_karakterle_sayilir():
    """Sinir karakter: Turkce harf iki bayt tutar ama bir karakterdir."""
    assert soz.METIN_SINIRI == 500
    tam = "ş" * 500
    assert soz.metin_coz(tam.encode("utf-8"), "text/plain") == tam
    assert soz.metin_coz(_j(tam).encode(), "application/json") == tam
    for govde, tur in (((tam + "ş").encode("utf-8"), "text/plain"),
                       (_j(tam + "ş").encode(), "application/json")):
        with pytest.raises(soz.Gecersiz) as hata:
            soz.metin_coz(govde, tur)
        assert hata.value.kod == 400 and "500" in str(hata.value)
    # bastaki / sondaki bosluk sayilmaz
    assert soz.metin_coz(("  " + tam + " \n").encode("utf-8"), None) == tam


def test_yanit_bicimi():
    assert soz.yanit("tamam") == {"eslesti": True, "cevap": "tamam"}
    assert soz.yanit(EVDE_DEGIL) == {"eslesti": True, "cevap": EVDE_DEGIL}
    assert soz.yanit(None) == ANLASILMADI


def test_soz_sunucuyu_ice_aktarmaz():
    """ev/soz.py saf kalir (yalniz standart kutuphane): sunucu onu ice
    aktarir, tersi dongu olurdu; ag / bulut / surucu de buradan cagrilmaz."""
    import ast
    import inspect
    aktarilan = set()
    for dugum in ast.walk(ast.parse(inspect.getsource(soz))):
        if isinstance(dugum, ast.Import):
            aktarilan |= {ad.name for ad in dugum.names}
        elif isinstance(dugum, ast.ImportFrom):
            aktarilan.add(dugum.module)
    assert aktarilan == {"json", "urllib.parse"}


# --- sunucuda: eslesen / eslesmeyen ---

def test_duz_metin_ve_json_govde_ayni_isi_yapar(ev):
    assert ev.json("POST", "/soz", "lambayı kapat") == (
        200, {"eslesti": True, "cevap": "tamam"})
    assert ev.json("POST", "/soz", "lambayı kapat", basliklar=DUZ) == (
        200, {"eslesti": True, "cevap": "tamam"})
    assert ev.json("POST", "/soz", _j("lambayı kapat"), basliklar=J) == (
        200, {"eslesti": True, "cevap": "tamam"})
    assert ev.json("POST", "/soz", "metin=lambay%C4%B1+kapat",
                   basliklar=FORM) == (200, {"eslesti": True,
                                             "cevap": "tamam"})
    assert ev.suruculer["lamba"].cagrilar == [("kapat", None)] * 4


def test_rutin_tetigi_rutini_kosturur_cevap_ozettir(ev):
    kod, govde = ev.json("POST", "/soz", _j("iyi geceler"), basliklar=J)
    assert (kod, govde) == (200, {"eslesti": True,
                                  "cevap": "iyi geceler — tamam"})
    assert ev.suruculer["lamba"].cagrilar == [("kapat", None)]


def test_eslesmeyen_soz_200_ve_sakin_cumle_hicbir_sey_calismaz(ev):
    for govde, basliklar in (("bugün hava güzel", None),
                             (_j("bugün hava güzel"), J),
                             (_j("şarkı söyle"), J)):
        assert ev.json("POST", "/soz", govde, basliklar=basliklar) == (
            200, ANLASILMADI)
    assert ev.suruculer["lamba"].cagrilar == []
    assert ev.suruculer["tv"].cagrilar == []
    assert ev.ozel_cagrilar() == []


@pytest.mark.parametrize("soylenen", [
    "Işıkları kapat.", "IŞIKLARI KAPAT", "Lambayı kapat, lütfen.",
    "  lambayı   kapat \n", "“Lambayı kapat”"])
def test_dikte_bicimli_girdi_eslesir(ev, soylenen):
    """Telefon diktesi buyuk harfle baslatir, sonuna nokta koyar."""
    assert ev.json("POST", "/soz", _j(soylenen), basliklar=J) == (
        200, {"eslesti": True, "cevap": "tamam"})
    assert ev.suruculer["lamba"].cagrilar == [("kapat", None)]


@pytest.mark.parametrize("soylenen", ["İyi geceler", "İyi geceler.\n",
                                      "İYİ GECELER!"])
def test_dikte_bicimli_rutin_tetigi_eslesir(ev, soylenen):
    assert ev.json("POST", "/soz", soylenen)[1]["eslesti"] is True
    assert ev.suruculer["lamba"].cagrilar == [("kapat", None)]


SOZLER = ["lambayı kapat", "televizyonu aç", "ışıkları kapat", "iyi geceler",
          "evden çıkıyorum", "bebek kamerasını kapat", "gözcüyü kapat",
          "kasa kilidini aç", "salondaki her şeyi kapat", "kameraları kapat",
          "lambayı televizyonu ve bebek kamerasını kapat",
          "lambayı uçur", "bugün hava güzel", "anlamsiz bir cumle"]


@pytest.mark.parametrize("es", [None, TELEFON, YABANCI])
def test_cevap_komut_ucuyla_ayni(tmp_path, monkeypatch, es):
    """Ayni soz, ayni evde, ayni istemciden: /soz'un cevabi /komut'unkiyle
    ayni metindir; /komut'un 404'u /soz'da eslesti: false olur. Cihazlara
    giden cagrilar da aynidir."""
    komut = Ev(tmp_path / "komut", monkeypatch)
    try:
        beklenen = [komut.json("POST", "/komut", s, es=es) for s in SOZLER]
        komut_cagrilari = {k: list(s.cagrilar)
                           for k, s in komut.suruculer.items()}
    finally:
        komut.kapat()
    soz_evi = Ev(tmp_path / "soz", monkeypatch)
    try:
        for soylenen, (kod, govde) in zip(SOZLER, beklenen):
            yanit = soz_evi.json("POST", "/soz", _j(soylenen), es=es,
                                 basliklar=J)
            if kod == 404:
                assert yanit == (200, ANLASILMADI), soylenen
            else:
                assert kod == 200
                assert yanit == (200, {"eslesti": True,
                                       "cevap": govde["cevap"]}), soylenen
        assert {k: list(s.cagrilar)
                for k, s in soz_evi.suruculer.items()} == komut_cagrilari
    finally:
        soz_evi.kapat()
    assert {kod for kod, _ in beklenen} == {200, 404}   # ikisi de denendi


# --- bozuk govde ---

@pytest.mark.parametrize("govde, basliklar", [
    (None, None), ("", None), ("   \n ", DUZ), ("x" * 501, None),
    (_j("x" * 501), J), ("{bozuk", J), ("[1]", J), ("{}", J),
    ('{"metin": 5}', J), ('{"metin": ""}', J), (b"\xff\xfe\xfd", None),
    (b"\xff\xfe\xfd", J)])
def test_bozuk_govde_400_hicbir_sey_calismaz(ev, govde, basliklar):
    kod, yanit = ev.json("POST", "/soz", govde, basliklar=basliklar)
    assert kod == 400
    assert set(yanit) == {"hata"} and yanit["hata"]
    assert ev.suruculer["lamba"].cagrilar == []


def test_bes_yuz_karakter_kabul_edilir(ev):
    assert ev.json("POST", "/soz", "x" * 500) == (200, ANLASILMADI)
    assert ev.json("POST", "/soz", _j("ş" * 500), basliklar=J) == (
        200, ANLASILMADI)


def test_cok_parcali_form_415_ve_dev_govde_413(ev):
    kod, yanit = ev.json(
        "POST", "/soz", "--s\r\nContent-Disposition: form-data; "
        "name=\"metin\"\r\n\r\nlambayı kapat\r\n--s--\r\n",
        basliklar={"Content-Type": "multipart/form-data; boundary=s"})
    assert kod == 415 and yanit["hata"]
    assert ev.json("POST", "/soz", "x" * (sunucu.GOVDE_SINIRI + 1))[0] == 413
    assert ev.suruculer["lamba"].cagrilar == []


def test_hata_metni_govdeyi_yankilamaz(ev):
    """Reddedilen govde hata metnine konmaz (uzun / garip girdi geri donmez)."""
    isaret = "KANARYA" * 80
    _, yanit = ev.json("POST", "/soz", isaret)
    assert "KANARYA" not in json.dumps(yanit)


def test_get_soz_yok(ev):
    assert ev.json("GET", "/soz") == (404, {"hata": "boyle bir yol yok"})
    assert ev.json("POST", "/soz/fazla", "lambayı kapat")[0] == 404
    assert ev.suruculer["lamba"].cagrilar == []


# --- gorunum: /komut ile ayni ---

def test_misafir_ozel_cihazi_sozle_oynatamaz_izinli_oynatir(ev):
    for soylenen in ("bebek kamerasını kapat", "gözcüyü kapat",
                     "kasa kilidini aç", "evden çıkıyorum"):
        assert ev.json("POST", "/soz", _j(soylenen), es=YABANCI,
                       basliklar=J) == (200, ANLASILMADI), soylenen
    assert ev.ozel_cagrilar() == []
    assert ev.suruculer["lamba"].cagrilar == []
    kod, govde = ev.json("POST", "/soz", _j("bebek kamerasını kapat"),
                         es=TELEFON, basliklar=J)
    assert (kod, govde) == (200, {"eslesti": True, "cevap": "tamam"})
    assert ev.ozel_cagrilar() == [("kamera", ("kapat", None))]
    # bu makine (ses dinleyicisinin yolu) de her seyi gorur
    assert ev.json("POST", "/soz", "kasa kilidini aç")[1]["eslesti"] is True


def test_misafirin_karisik_sozu_yalniz_gorebildigine_gider(ev):
    soylenen = "lambayı televizyonu ve bebek kamerasını kapat"
    assert ev.json("POST", "/soz", soylenen, es=YABANCI) == (
        200, {"eslesti": True, "cevap": "tamam"})
    assert ev.suruculer["lamba"].cagrilar == [("kapat", None)]
    assert ev.suruculer["tv"].cagrilar == [("kapat", None)]
    assert ev.ozel_cagrilar() == []
    # ayni soz izinli cihazdan: kamera da kapanir
    assert ev.json("POST", "/soz", soylenen, es=TELEFON)[0] == 200
    assert ev.ozel_cagrilar() == [("kamera", ("kapat", None))]


# --- kapilar: /komut ile ayni ---

def test_kilit_kipinde_misafire_ayni_ret_izinli_calisir(kilitli):
    ev = kilitli
    for govde, basliklar in (("lambayı kapat", None),
                             (_j("lambayı kapat"), J), ("", None)):
        assert ev.json("POST", "/soz", govde, es=YABANCI,
                       basliklar=basliklar) == (
            403, {"hata": sunucu.KILIT_MESAJI, "duzey": "misafir"})
    assert ev.suruculer["lamba"].cagrilar == []
    assert ev.json("POST", "/soz", "lambayı kapat", es=TELEFON) == (
        200, {"eslesti": True, "cevap": "tamam"})
    assert ev.json("POST", "/soz", "lambayı kapat") == (
        200, {"eslesti": True, "cevap": "tamam"})


@pytest.mark.parametrize("basliklar", [
    {"Host": "kotu.example.com"},
    {"Host": "ev.tailnet.ts.net:8757"},
    {"Origin": "http://kotu.example.com"},
    {"Host": "192.168.1.74:8757", "Origin": "http://192.168.1.99:8757"}])
def test_host_ve_origin_kapisi(ev, basliklar):
    for yol, govde in (("/soz", "lambayı kapat"), ("/komut", "lambayı kapat")):
        kod, yanit = ev.json("POST", yol, govde, basliklar=basliklar)
        assert kod == 403 and set(yanit) == {"hata"}, yol
    assert ev.suruculer["lamba"].cagrilar == []


def test_ayni_kaynakli_origin_ve_ip_host_gecer(ev):
    assert ev.json("POST", "/soz", _j("lambayı kapat"), basliklar=dict(
        J, Host="192.168.1.74:8757",
        Origin="http://192.168.1.74:8757"))[0] == 200
    assert ev.json("POST", "/soz", "lambayı kapat",
                   basliklar={"Host": "evpi.local:8757"})[0] == 200


def test_bu_makine_ev_disindayken_200_icinde_ev_aginda_degilim(ev, monkeypatch):
    monkeypatch.setattr(ev.takip, "evde_degil", lambda: True)
    assert ev.json("POST", "/soz", _j("lambayı kapat"), basliklar=J) == (
        200, {"eslesti": True, "cevap": EVDE_DEGIL})
    assert ev.json("POST", "/soz", "iyi geceler") == (
        200, {"eslesti": True, "cevap": EVDE_DEGIL})
    assert ev.json("POST", "/soz", "bugün hava güzel") == (200, ANLASILMADI)
    assert ev.suruculer["lamba"].cagrilar == []
    # /komut'un ayni durumdaki cevabiyla ayni metin
    assert ev.json("POST", "/komut", "lambayı kapat") == (
        200, {"cevap": EVDE_DEGIL})


@pytest.mark.parametrize("es", [TELEFON, YABANCI])
def test_ev_disindayken_baska_istemci_ev_kapisinda_durur(ev, monkeypatch, es):
    monkeypatch.setattr(ev.takip, "evde_degil", lambda: True)
    for govde, basliklar in (("lambayı kapat", None),
                             (_j("lambayı kapat"), J), ("", None),
                             ("x" * (sunucu.GOVDE_SINIRI + 1), None)):
        assert ev.json("POST", "/soz", govde, es=es,
                       basliklar=basliklar) == (403, REDDI)
    assert ev.suruculer["lamba"].cagrilar == []
    assert ev.ozel_cagrilar() == []


# --- /komut degismedi ---

def test_komut_ucu_degismedi(ev):
    assert ev.json("POST", "/komut", "lambayı kapat") == (
        200, {"cevap": "tamam"})
    assert ev.json("POST", "/komut", "bugün hava güzel") == (
        404, {"hata": "eslesme yok"})
    # /komut JSON govdeyi COZMEZ: govde oldugu gibi metindir (eski davranis)
    assert ev.json("POST", "/komut", _j("bugün hava güzel"), basliklar=J) == (
        404, {"hata": "eslesme yok"})
    assert ev.json("POST", "/komut", "")[0] == 404


def test_anlasilmayan_cumle_gunluk_satiri():
    """Anlasilmayan cumle sunucu gunlugune yazilir (dikte ne yazdi?).
    repr: satir sonu / kontrol karakteri gunlukte sahte satir acamaz; uzun
    metin kirpilir."""
    assert soz.anlasilmadi_satiri("Salon ışığını aç") == (
        "soz: anlasilmadi: 'Salon ışığını aç'")
    satir = soz.anlasilmadi_satiri("a\nsahte satir\x1b[31m")
    assert "\n" not in satir and "\x1b" not in satir
    assert len(soz.anlasilmadi_satiri("x" * 500)) < 160


def test_sunucu_anlasilmayani_gunluge_yazar(tmp_path, monkeypatch, capsys):
    from ev.tests.erisim_dunyasi import Ev
    ev = Ev(tmp_path, monkeypatch)
    try:
        kod, govde = ev.json("POST", "/soz", {"metin": "zzz qqq anlamsiz"})
        assert kod == 200 and govde["eslesti"] is False
    finally:
        ev.kapat()
    assert "soz: anlasilmadi: 'zzz qqq anlamsiz'" in capsys.readouterr().err
