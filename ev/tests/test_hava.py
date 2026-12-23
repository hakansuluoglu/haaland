"""ev/hava.py — hava verisini ceker, onbellekler, soylenebilir cumleye cevirir.

Gercek ag YOK: servis yaniti sahte verilir (`getir=`), saat elle ilerletilir.
"""
import math
import ssl
import threading
import time
import urllib.parse

import pytest

from ev import hava

BUGUN, YARIN = "2026-12-21", "2026-12-22"


def yanit(simdi="2026-12-21T14:15", sicaklik=9.4, kod=2, saatler=None,
          gunler=None):
    """Open-Meteo /v1/forecast yanitinin bicimi (iki gun, saatlik + gunluk).
    saatler: {"2026-12-21T15:00": (sicaklik, olasilik, kod)} — verilmeyen
    saatler 8 derece, yuzde 0, parcali bulutlu."""
    saatler = saatler or {}
    zamanlar, sicak, olas, kodlar = [], [], [], []
    for gun in (BUGUN, YARIN):
        for s in range(24):
            z = "%sT%02d:00" % (gun, s)
            t, o, k = saatler.get(z, (8.0, 0, 2))
            zamanlar.append(z)
            sicak.append(t)
            olas.append(o)
            kodlar.append(k)
    gunler = gunler or {BUGUN: (2, 12.3, 4.6), YARIN: (3, 11.0, 5.0)}
    return {
        "latitude": 41.0, "longitude": 29.0, "timezone": "Europe/Istanbul",
        "current": {"time": simdi, "interval": 900,
                    "temperature_2m": sicaklik, "weather_code": kod},
        "hourly": {"time": zamanlar, "temperature_2m": sicak,
                   "precipitation_probability": olas, "weather_code": kodlar},
        "daily": {"time": list(gunler),
                  "weather_code": [v[0] for v in gunler.values()],
                  "temperature_2m_max": [v[1] for v in gunler.values()],
                  "temperature_2m_min": [v[2] for v in gunler.values()]},
    }


def saatlik(gun, saatler, sicaklik=8.0, olasilik=70, kod=61):
    return {"%sT%02d:00" % (gun, s): (sicaklik, olasilik, kod)
            for s in saatler}


class Saat:
    def __init__(self):
        self.an = 1000.0

    def __call__(self):
        return self.an


def kur(veri=None, **ek):
    """Sahte servisli Hava + cagri sayaci."""
    cagrilar = []

    def getir(adres, zaman_asimi):
        cagrilar.append((adres, zaman_asimi))
        if isinstance(veri, Exception):
            raise veri
        return yanit() if veri is None else veri

    ek.setdefault("saat", Saat())
    return hava.Hava(konum=(41.01, 28.98), getir=getir, **ek), cagrilar


def bugun(veri):
    return kur(veri)[0].cumle("bugun")


def yarin(veri):
    return kur(veri)[0].cumle("yarin")


# --- istek: yalniz sehir duzeyinde koordinat ---

def test_adres_yalniz_iki_ondalik_koordinat_ve_sabit_alanlar():
    adres = hava.adres((41.012345, 28.987654))
    parca = urllib.parse.urlsplit(adres)
    assert (parca.scheme, parca.netloc, parca.path) == (
        "https", "api.open-meteo.com", "/v1/forecast")
    alanlar = dict(urllib.parse.parse_qsl(parca.query))
    assert alanlar["latitude"] == "41.01"
    assert alanlar["longitude"] == "28.99"
    assert set(alanlar) == {"latitude", "longitude", "current", "hourly",
                            "daily", "timezone", "forecast_days"}
    assert alanlar["timezone"] == "auto"
    assert alanlar["forecast_days"] == "2"


def test_adres_eksi_koordinat_da_iki_ondalik():
    alanlar = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(
        hava.adres((-33.8688, -151.2093))).query))
    assert (alanlar["latitude"], alanlar["longitude"]) == ("-33.87",
                                                           "-151.21")


def test_indir_basliksiz_istek_atar_ve_zaman_asimini_gecirir(monkeypatch):
    gorulen = {}

    class Yanit:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, sinir=-1):
            return b'{"a": 1}'

    def urlopen(istek, timeout=None, context=None):
        gorulen["istek"], gorulen["timeout"] = istek, timeout
        gorulen["context"] = context
        return Yanit()

    monkeypatch.setattr(hava.urllib.request, "urlopen", urlopen)
    assert hava.indir("https://api.open-meteo.com/v1/forecast?x=1", 2.5) == {
        "a": 1}
    istek = gorulen["istek"]
    # ad, e-posta, cihaz bilgisi yok: istege tek baslik eklenmez
    assert istek.header_items() == []
    assert istek.get_method() == "GET" and istek.data is None
    assert gorulen["timeout"] == 2.5
    # sertifika dogrulamasi ACIK (python.org Python'unda sistem kokleriyle)
    baglam = gorulen["context"]
    assert isinstance(baglam, ssl.SSLContext)
    assert baglam.verify_mode == ssl.CERT_REQUIRED and baglam.check_hostname


def test_ortamdan_konumu_ev_konumdan_okur():
    h = hava.ortamdan({"EV_KONUM": "39.9334,32.8597"})
    assert "latitude=39.93" in h.adres and "longitude=32.86" in h.adres


def test_ortamdan_konum_yoksa_istanbul():
    h = hava.ortamdan({})
    assert "latitude=41.01" in h.adres and "longitude=28.98" in h.adres


def test_ortamdan_bozuk_konum_servisi_durdurmaz_istanbul_kullanir():
    gunluk = []
    h = hava.ortamdan({"EV_KONUM": "bozuk"}, gunluk=gunluk.append)
    assert "latitude=41.01" in h.adres
    assert len(gunluk) == 1 and "EV_KONUM" in gunluk[0]


# --- cumleler: bugun ---

def test_bugun_ornek_cumle():
    veri = yanit(saatler=saatlik(BUGUN, (15, 16, 17)))
    assert bugun(veri) == ("Şu an 9 derece, hava parçalı bulutlu. Öğleden "
                           "sonra yağmur bekleniyor, en yüksek 12.")


def test_bugun_yagis_yoksa_soylenir():
    assert bugun(yanit()) == ("Şu an 9 derece, hava parçalı bulutlu. Yağış "
                              "beklenmiyor, en yüksek 12.")


def test_bugun_gecmis_saatin_yagmuru_sayilmaz():
    veri = yanit(saatler=saatlik(BUGUN, (8, 9, 14)))   # simdi 14:15
    assert "Yağış beklenmiyor" in bugun(veri)


def test_yarinin_yagmuru_bugune_karismaz():
    veri = yanit(saatler=saatlik(YARIN, (8, 9)))
    assert "Yağış beklenmiyor" in bugun(veri)


def test_aksam_en_yuksek_yerine_gece_dususu():
    saatler = {"%sT%02d:00" % (BUGUN, s): (t, 0, 0)
               for s, t in ((20, 6.0), (21, 5.0), (22, 4.2), (23, 3.1))}
    veri = yanit(simdi="2026-12-21T19:30", kod=0, saatler=saatler)
    assert bugun(veri) == ("Şu an 9 derece, hava açık. Yağış beklenmiyor, "
                           "gece 3 dereceye düşecek.")


def test_aksam_sicaklik_pek_dusmeyecekse_soylenmez():
    saatler = {"%sT%02d:00" % (BUGUN, s): (9.0, 0, 0)
               for s in range(20, 24)}
    veri = yanit(simdi="2026-12-21T19:30", kod=0, saatler=saatler)
    assert bugun(veri) == "Şu an 9 derece, hava açık. Yağış beklenmiyor."


def test_gece_yarisina_dogru_yalniz_su_an():
    veri = yanit(simdi="2026-12-21T23:20", kod=0)
    assert bugun(veri) == "Şu an 9 derece, hava açık."


def test_eksi_derece_soylenebilir():
    veri = yanit(sicaklik=-2.6, kod=73)
    assert bugun(veri).startswith("Şu an eksi 3 derece, hava karlı.")


def test_sifirin_altina_yuvarlanan_kucuk_deger_eksi_sifir_olmaz():
    assert bugun(yanit(sicaklik=-0.4)).startswith("Şu an 0 derece,")


@pytest.mark.parametrize("saatler,beklenen", [
    ((7, 8), "Sabah yağmur bekleniyor"),
    ((2, 3), None),                                  # gecmis saat
    ((15,), "Öğleden sonra yağmur bekleniyor"),
    ((19, 20), "Akşam yağmur bekleniyor"),
    ((22, 23), "Gece yağmur bekleniyor"),
    ((15, 19), "Öğleden sonra ve akşam yağmur bekleniyor"),
    ((15, 19, 23), "Gün boyu yağmur bekleniyor"),
])
def test_bugun_yagis_dilimleri(saatler, beklenen):
    cumle = bugun(yanit(simdi="2026-12-21T05:10",
                        saatler=saatlik(BUGUN, saatler)))
    # None: 02-03 gecmiste kaldi (simdi 05:10) -> yalniz kalanlar sayilir
    assert (beklenen or "Yağış beklenmiyor") in cumle


# --- cumleler: yarin ---

def test_yarin_cumlesi():
    veri = yanit(saatler=saatlik(YARIN, (6, 7, 8, 9), olasilik=60, kod=71))
    assert yarin(veri) == ("Yarın hava kapalı, sıcaklık 5 ile 11 derece "
                           "arasında. Sabah kar bekleniyor.")


def test_yarin_yagissiz():
    assert yarin(yanit()) == ("Yarın hava kapalı, sıcaklık 5 ile 11 derece "
                              "arasında. Yağış beklenmiyor.")


def test_yarin_eksi_sicakliklar():
    veri = yanit(gunler={BUGUN: (2, 3.0, -1.0), YARIN: (71, 0.6, -4.4)})
    assert yarin(veri).startswith(
        "Yarın hava hafif karlı, sıcaklık eksi 4 ile 1 derece arasında.")


def test_yarin_en_dusuk_en_yuksek_ayniysa():
    veri = yanit(gunler={BUGUN: (2, 3.0, 1.0), YARIN: (3, 7.2, 6.8)})
    assert yarin(veri).startswith("Yarın hava kapalı, sıcaklık 7 derece "
                                  "civarında.")


def test_yarin_tarihle_bulunur_siraya_guvenilmez():
    """Gunluk dizinin basinda dun olsa da (past_days gibi) bugun ve yarin
    tarihten bulunur."""
    veri = yanit(gunler={"2026-12-20": (95, 30.0, 20.0),
                         BUGUN: (2, 12.3, 4.6), YARIN: (3, 11.0, 5.0)})
    assert yarin(veri).startswith("Yarın hava kapalı, sıcaklık 5 ile 11")
    assert "en yüksek 12" in bugun(veri)


@pytest.mark.parametrize("kodlar,tur", [
    ((61, 63), "yağmur"), ((80, 81), "sağanak"), ((51,), "çisenti"),
    ((71, 73), "kar"), ((61, 71), "karla karışık yağmur"),
    ((95, 61), "gök gürültülü sağanak"), ((3, 2), "yağış"),
])
def test_yagis_turu_saatlik_kodlardan(kodlar, tur):
    saatler = {}
    for i, k in enumerate(kodlar):
        saatler.update(saatlik(YARIN, (13 + i,), kod=k))
    assert ("Öğleden sonra %s bekleniyor." % tur) in yarin(
        yanit(saatler=saatler))


def test_olasilik_yoksa_hava_koduna_bakilir():
    saatler = {"%sT15:00" % YARIN: (8.0, None, 63),
               "%sT16:00" % YARIN: (8.0, None, 2)}
    assert "Öğleden sonra yağmur bekleniyor." in yarin(yanit(saatler=saatler))


def test_dusuk_olasilikli_yagmur_kodu_beklenmiyor_sayilir():
    saatler = saatlik(YARIN, (15,), olasilik=20, kod=61)
    assert "Yağış beklenmiyor." in yarin(yanit(saatler=saatler))


@pytest.mark.parametrize("kod", sorted(hava.DURUMLAR))
def test_her_kodda_cumle_kisa_ve_simgesiz(kod):
    saatler = saatlik(BUGUN, (15, 20)) | saatlik(YARIN, (9, 22), kod=kod)
    veri = yanit(sicaklik=-7.5, kod=kod, saatler=saatler,
                 gunler={BUGUN: (kod, 1.5, -9.5), YARIN: (kod, -0.5, -12.4)})
    for cumle in (bugun(veri), yarin(veri)):
        assert cumle.endswith(".")
        assert cumle.count(".") <= 2                    # en cok iki cumle
        for yasak in ("%", "°", "-", "km", "mm", "/", "(", ")"):
            assert yasak not in cumle, (yasak, cumle)
        for kelime in cumle.replace(",", " ").replace(".", " ").split():
            # sayilar tam sayi (ondalik, kisaltma yok)
            assert not any(h.isdigit() for h in kelime) or kelime.isdigit()


# --- internet yok, bozuk yanit ---

def test_internet_yoksa_tek_cumle():
    h, cagrilar = kur(OSError("ag yok"))
    assert h.cumle("bugun") == hava.ULASILAMIYOR
    assert h.cumle("yarin") == hava.ULASILAMIYOR
    assert hava.ULASILAMIYOR == "Hava durumuna şu an ulaşamıyorum"
    with pytest.raises(hava.HavaYok):
        h.ozet()


def _bozuk(**degisen):
    veri = yanit()
    for yol, deger in degisen.items():
        hedef = veri
        parcalar = yol.split("__")
        for p in parcalar[:-1]:
            hedef = hedef[p]
        hedef[parcalar[-1]] = deger
    return veri


@pytest.mark.parametrize("veri", [
    {}, [], "metin", 5, None, {"current": None},
    {"current": {}},
    _bozuk(current__temperature_2m=None),
    _bozuk(current__temperature_2m="9"),
    _bozuk(current__temperature_2m=True),
    _bozuk(current__temperature_2m=math.nan),
    _bozuk(current__weather_code=1234),
    _bozuk(current__weather_code=None),
    _bozuk(current__time="dun"),
    _bozuk(current__time=None),
    _bozuk(hourly__time=None),
    _bozuk(hourly__time=["bozuk"] * 48),
    _bozuk(daily__time=["2026-12-20", BUGUN]),         # yarin yok
    _bozuk(daily__temperature_2m_max=[12.3, None]),
    _bozuk(daily__weather_code=[2, 999]),
    _bozuk(daily=None),
])
def test_bozuk_yanit_tek_cumle_ve_hic_istisna(veri):
    h = hava.Hava(konum=(41.01, 28.98), getir=lambda adres, sure: veri,
                  saat=Saat())
    assert h.cumle("bugun") == hava.ULASILAMIYOR
    assert h.cumle("yarin") == hava.ULASILAMIYOR
    with pytest.raises(hava.HavaYok):
        h.ozet()


def test_saatlik_bos_deger_o_saati_atlar_cumle_yine_kurulur():
    saatler = {"%sT15:00" % BUGUN: (None, None, None)}
    saatler.update(saatlik(BUGUN, (16,)))
    assert "Öğleden sonra yağmur bekleniyor" in bugun(yanit(saatler=saatler))


def test_bilinmeyen_gun_varsayilan_bugun():
    h, _ = kur()
    assert h.cumle("dun") == h.cumle("bugun")


# --- onbellek ---

def test_on_dakika_icinde_ayni_veri_kullanilir():
    saat = Saat()
    h, cagrilar = kur(saat=saat)
    h.cumle("bugun")
    saat.an += 599
    h.cumle("yarin")
    h.ozet()
    assert len(cagrilar) == 1
    saat.an += 2                                   # 601 sn sonra
    h.cumle("bugun")
    assert len(cagrilar) == 2


def test_onbellek_en_az_on_dakika():
    assert hava.ONBELLEK_SN >= 600


def test_basarisizligin_turu_sunucu_gunlugune_yazilir(capsys):
    """Kullaniciya tek cumle; nedeni (ag mi, sertifika mi) gunlukte —
    "internet yok" ile "kurulum eksik" ayirt edilebilsin. Adres yazilmaz."""
    h, _ = kur(OSError("ag yok"))
    assert h.cumle("bugun") == hava.ULASILAMIYOR
    hata = capsys.readouterr().err
    assert "hava:" in hata and "OSError" in hata
    assert "latitude" not in hata and "open-meteo" not in hata


def test_basarisizlik_onbelleklenmez():
    durum = {"ag": False}
    cagrilar = []

    def getir(adres, zaman_asimi):
        cagrilar.append(1)
        if not durum["ag"]:
            raise OSError("ag yok")
        return yanit()

    h = hava.Hava(konum=(41.01, 28.98), getir=getir, saat=Saat())
    assert h.cumle("bugun") == hava.ULASILAMIYOR
    durum["ag"] = True
    assert h.cumle("bugun").startswith("Şu an 9 derece")
    assert len(cagrilar) == 2


def test_bozuk_yanit_onbellege_girmez():
    veriler = [{"bozuk": True}, yanit()]
    cagrilar = []

    def getir(adres, zaman_asimi):
        cagrilar.append(1)
        return veriler.pop(0)

    h = hava.Hava(konum=(41.01, 28.98), getir=getir, saat=Saat())
    assert h.cumle("bugun") == hava.ULASILAMIYOR
    assert h.cumle("bugun").startswith("Şu an 9 derece")


def test_eski_veri_suresi_gecince_ag_yoksa_eski_soylenmez():
    """Bayat veri "şu an" diye sunulmaz: sure doldu ve ag yoksa tek cumle."""
    saat = Saat()
    veriler = [yanit(), OSError("ag yok")]

    def getir(adres, zaman_asimi):
        sonraki = veriler.pop(0)
        if isinstance(sonraki, Exception):
            raise sonraki
        return sonraki

    h = hava.Hava(konum=(41.01, 28.98), getir=getir, saat=saat)
    assert h.cumle("bugun").startswith("Şu an 9 derece")
    saat.an += hava.ONBELLEK_SN + 1
    assert h.cumle("bugun") == hava.ULASILAMIYOR


# --- zaman asimi: takilan servis cevabi geciktirmez ---

def test_takilan_servis_kisa_surede_tek_cumle():
    birak = threading.Event()

    def getir(adres, zaman_asimi):
        birak.wait(5)
        return yanit()

    h = hava.Hava(konum=(41.01, 28.98), getir=getir, saat=Saat(),
                  zaman_asimi=0.1)
    try:
        bas = time.monotonic()
        assert h.cumle("bugun") == hava.ULASILAMIYOR
        assert time.monotonic() - bas < 1.5
    finally:
        birak.set()


def test_varsayilan_zaman_asimi_ses_koprusunden_kisa():
    # dinleyicinin ev koprusu /komut'u 5 sn bekler; hava ondan once bitmeli
    assert hava.ZAMANASIMI_SN + hava.PAY_SN < 5


def test_getire_kisa_zaman_asimi_verilir():
    h, cagrilar = kur()
    h.cumle("bugun")
    assert cagrilar[0][1] == hava.ZAMANASIMI_SN


# --- ozet (GET /hava'nin govdesi) ---

def test_ozet_bugun_ve_yarin():
    h, _ = kur()
    ozet = h.ozet()
    assert ozet == {"bugun": h.cumle("bugun"), "yarin": h.cumle("yarin")}
