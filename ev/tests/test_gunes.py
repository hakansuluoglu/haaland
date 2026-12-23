"""Gun dogumu / gun batimi hesabi (ev/gunes.py) — internetsiz, yalniz stdlib.

Referans degerler: ABD Deniz Gozlemevi (USNO) "Complete Sun and Moon Data
for One Day" servisi,
    https://aa.usno.navy.mil/api/rstt/oneday?date=<tarih>&coords=41.01,28.98&tz=3
(alanlar "Rise" / "Set" / "Upper Transit", yerel saat
UTC+3, dakikaya yuvarlanmis). Kis gundonumu icin timeanddate.com/sun/turkey/istanbul
17:38 der (sehir merkezi koordinati biraz farkli) — o da +-2 dk icinde.
Kabul: hesap referanstan en cok 2 dakika sapar.
"""
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from ev import gunes

ISTANBUL = (41.01, 28.98)
TR = ZoneInfo("Europe/Istanbul")

# (tarih, dogus, tepe, batis) — USNO, 41.01 K 28.98 D, UTC+3
USNO = [
    ("2026-02-10", "08:05", "13:18", "18:32"),
    ("2026-03-20", "07:08", "13:12", "19:16"),   # ilkbahar ekinoksu
    ("2026-06-21", "05:32", "13:06", "20:40"),   # yaz gundonumu
    ("2026-08-01", "06:00", "13:10", "20:20"),
    ("2026-09-23", "06:52", "12:56", "19:00"),   # sonbahar ekinoksu
    ("2026-11-05", "07:39", "12:48", "17:55"),
    ("2026-12-21", "08:25", "13:02", "17:39"),   # kis gundonumu
]


def _dk(an):
    return an.hour * 60 + an.minute + an.second / 60


def _beklenen(metin):
    saat, dakika = metin.split(":")
    return int(saat) * 60 + int(dakika)


@pytest.mark.parametrize("tarih,dogus,tepe,batis", USNO)
def test_istanbul_usno_ile_uyusur(tarih, dogus, tepe, batis):
    gun = dt.date.fromisoformat(tarih)
    sonuc = gunes.hesapla(gun, ISTANBUL, TR)
    for alan, beklenen in (("dogus", dogus), ("ogle", tepe), ("batis", batis)):
        an = sonuc[alan]
        assert an.date() == gun and an.utcoffset() == dt.timedelta(hours=3)
        # +-2 dk (USNO dakikaya yuvarlar; gercek sapma yarim dakikanin alti)
        assert abs(_dk(an) - _beklenen(beklenen)) <= 2, (alan, an)


def test_kisa_yollar_ayni_degeri_verir():
    gun = dt.date(2026, 12, 21)
    sonuc = gunes.hesapla(gun, ISTANBUL, TR)
    assert gunes.gun_batimi(gun, ISTANBUL, TR) == sonuc["batis"]
    assert gunes.gun_dogumu(gun, ISTANBUL, TR) == sonuc["dogus"]
    assert sonuc["kutup"] is None


def test_varsayilan_istanbul_ve_turkiye_saati():
    """Konum/dilim verilmezse ortamdan; ortam bossa Istanbul + Europe/Istanbul."""
    assert gunes.konum_oku({}) == ISTANBUL
    assert gunes.dilim_oku({}).key == "Europe/Istanbul"
    gun = dt.date(2026, 6, 21)
    assert (gunes.hesapla(gun, gunes.konum_oku({}), gunes.dilim_oku({}))
            == gunes.hesapla(gun, ISTANBUL, TR))


def test_saat_farki_koda_gomulu_degil():
    """Ayni an, baska dilimde baska duvar saati: fark zoneinfo'dan gelir.
    Berlin kisin UTC+1, yazin UTC+2 (yaz saati) — ikisi de dogru cikmali."""
    berlin = ZoneInfo("Europe/Berlin")
    for gun in (dt.date(2026, 12, 21), dt.date(2026, 6, 21)):
        tr = gunes.gun_batimi(gun, ISTANBUL, TR)
        de = gunes.gun_batimi(gun, ISTANBUL, berlin)
        assert abs((tr - de).total_seconds()) < 1     # ayni an
        assert de.utcoffset() == berlin.utcoffset(
            dt.datetime(gun.year, gun.month, gun.day, 12))
    assert gunes.gun_batimi(dt.date(2026, 6, 21), ISTANBUL,
                            berlin).utcoffset() == dt.timedelta(hours=2)


def test_baska_sehir_yaz_saatiyle():
    """Berlin (52.52 K, 13.405 D) 2026-06-21: yaz saati (UTC+2) ile batis
    21:33 dolayi (USNO ayni servis, tz=2: Set 21:33)."""
    batis = gunes.gun_batimi(dt.date(2026, 6, 21), (52.52, 13.405),
                             ZoneInfo("Europe/Berlin"))
    assert batis.utcoffset() == dt.timedelta(hours=2)
    assert abs(_dk(batis) - _beklenen("21:33")) <= 2


@pytest.mark.parametrize("tarih,kutup", [
    ("2026-06-21", "gunduz"),    # gece yarisi gunesi: hic batmaz
    ("2026-12-21", "gece"),      # kutup gecesi: hic dogmaz
])
def test_kutupta_dogus_batis_yok(tarih, kutup):
    gun = dt.date.fromisoformat(tarih)
    oslo = ZoneInfo("Europe/Oslo")
    sonuc = gunes.hesapla(gun, (78.22, 15.65), oslo)      # Longyearbyen
    assert sonuc["dogus"] is None and sonuc["batis"] is None
    assert sonuc["kutup"] == kutup
    assert gunes.gun_batimi(gun, (78.22, 15.65), oslo) is None
    assert gunes.gun_dogumu(gun, (78.22, 15.65), oslo) is None


def test_gun_boyunca_sira_dogru():
    """Yilin her gunu: dogus < ogle < batis, hepsi istenen yerel gunde."""
    gun = dt.date(2026, 1, 1)
    while gun.year == 2026:
        s = gunes.hesapla(gun, ISTANBUL, TR)
        assert s["dogus"] < s["ogle"] < s["batis"]
        assert s["dogus"].date() == s["batis"].date() == gun
        gun += dt.timedelta(days=1)


def test_dogu_ve_bati_ucta_yerel_gun_tutar():
    """Tarih degistirme cizgisine yakin yerlerde de istenen YEREL gunun
    olaylari doner (UTC gunu baska olsa bile)."""
    gun = dt.date(2026, 3, 20)
    for konum, ad in (((-36.85, 174.76), "Pacific/Auckland"),
                      ((21.31, -157.86), "Pacific/Honolulu")):
        s = gunes.hesapla(gun, konum, ZoneInfo(ad))
        assert s["ogle"].date() == gun
        assert 11 * 60 <= _dk(s["ogle"]) <= 14 * 60
        assert s["dogus"] < s["ogle"] < s["batis"]


# --- ortam ---

@pytest.mark.parametrize("metin,beklenen", [
    ("41.01,28.98", (41.01, 28.98)),
    (" 39.93 , 32.86 ", (39.93, 32.86)),
    ("-33.9,18.4", (-33.9, 18.4)),
])
def test_konum_ortamdan(metin, beklenen):
    assert gunes.konum_oku({"EV_KONUM": metin}) == beklenen


@pytest.mark.parametrize("metin", [
    "istanbul", "41.01", "41.01,28.98,5", "91,0", "0,181", "nan,1", "41,01;28",
    "inf,0",
])
def test_bozuk_konum_reddedilir(metin):
    with pytest.raises(ValueError):
        gunes.konum_oku({"EV_KONUM": metin})


def test_dilim_ortamdan():
    assert gunes.dilim_oku({"EV_SAAT_DILIMI": "Europe/Berlin"}).key == \
        "Europe/Berlin"
    assert gunes.dilim_oku({"EV_SAAT_DILIMI": "  "}).key == "Europe/Istanbul"
    for bozuk in ("Mars/Olympus", "../etc/passwd", "UTC+3 ya da neyse"):
        with pytest.raises(ValueError):
            gunes.dilim_oku({"EV_SAAT_DILIMI": bozuk})
