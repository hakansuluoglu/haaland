"""Gun dogumu / gun batimi — internetsiz, yalniz stdlib.

Zamanli rutinler ("gun batiminda isiklari ac", ev/zamanlayici.py) bunu
kullanir; ev katmani internet olmadan da calismali, o yuzden saat bir web
servisinden sorulmaz, burada hesaplanir.

Yontem: NOAA Gunes Hesaplayicisi'nin (gml.noaa.gov/grad/solcalc, Jean Meeus
"Astronomical Algorithms" temelli) formulleri. Dogus/batis = gunes diskinin
ust kenarinin ufukta gorundugu an (basucu acisi 90.833 derece: 0.833 = disk
yaricapi + ortalama atmosfer kirilmasi). Dogruluk: +-72 enlem arasinda
dakika mertebesinde (testler USNO degerleriyle +-2 dk tutar). Rakim, dag
ufku ve o gunun havasi hesaba katilmaz.

Saat farki koda gomulu DEGIL: an UTC olarak bulunur, yerel saate zoneinfo
cevirir (Turkiye bugun sabit UTC+3; kural degisirse sistemin tz verisi
guncellenince bu da degisir).

Ortam:
  EV_KONUM        "enlem,boylam" (ondalik derece; kuzey ve dogu arti).
                  Varsayilan Istanbul: "41.01,28.98"
  EV_SAAT_DILIMI  IANA dilim adi. Varsayilan "Europe/Istanbul"
"""
import datetime as dt
import math
import os
from zoneinfo import ZoneInfo

VARSAYILAN_KONUM = (41.01, 28.98)          # Istanbul
VARSAYILAN_DILIM = "Europe/Istanbul"
UFUK_ACISI = 90.833                        # derece; bkz. baslik

_UTC = dt.timezone.utc
_J2000 = dt.datetime(2000, 1, 1, 12, tzinfo=_UTC)
_GUN = dt.timedelta(days=1)


# --- ortam ---

def konum_oku(ortam=os.environ):
    """EV_KONUM -> (enlem, boylam); bos/yok -> Istanbul. Bozuksa ValueError."""
    ham = (ortam.get("EV_KONUM") or "").strip()
    if not ham:
        return VARSAYILAN_KONUM
    parcalar = ham.split(",")
    try:
        if len(parcalar) != 2:
            raise ValueError
        enlem, boylam = (float(p) for p in parcalar)
    except ValueError:
        raise ValueError('EV_KONUM "enlem,boylam" olmali (orn. "41.01,28.98")'
                         ) from None
    if not (math.isfinite(enlem) and math.isfinite(boylam)
            and -90 <= enlem <= 90 and -180 <= boylam <= 180):
        raise ValueError("EV_KONUM aralik disi: enlem -90..90, boylam "
                         "-180..180")
    return enlem, boylam


def dilim_oku(ortam=os.environ):
    """EV_SAAT_DILIMI -> ZoneInfo; bos/yok -> Europe/Istanbul. Bilinmeyen
    ad ya da sistemde tz verisi yoksa ValueError."""
    ad = (ortam.get("EV_SAAT_DILIMI") or "").strip() or VARSAYILAN_DILIM
    try:
        return ZoneInfo(ad)
    except Exception:       # ZoneInfoNotFoundError, ValueError (bozuk ad) ...
        raise ValueError("EV_SAAT_DILIMI bilinmiyor: %s (orn. %s)"
                         % (ad[:40], VARSAYILAN_DILIM)) from None


# --- hesap ---

def _gunes(an):
    """UTC aninda gunes -> (zaman denklemi [dakika], dik aciklik [radyan])."""
    yuzyil = (an - _J2000).total_seconds() / 86400 / 36525
    ort_boylam = math.radians(
        (280.46646 + yuzyil * (36000.76983 + yuzyil * 0.0003032)) % 360)
    ort_ayriklik = math.radians(
        357.52911 + yuzyil * (35999.05029 - 0.0001537 * yuzyil))
    dis_merkezlik = 0.016708634 - yuzyil * (0.000042037
                                            + 0.0000001267 * yuzyil)
    merkez = (math.sin(ort_ayriklik) * (1.914602 - yuzyil * (
                  0.004817 + 0.000014 * yuzyil))
              + math.sin(2 * ort_ayriklik) * (0.019993 - 0.000101 * yuzyil)
              + math.sin(3 * ort_ayriklik) * 0.000289)
    dugum = math.radians(125.04 - 1934.136 * yuzyil)
    gorunen_boylam = (ort_boylam + math.radians(merkez)
                      - math.radians(0.00569 + 0.00478 * math.sin(dugum)))
    egiklik = math.radians(
        23 + (26 + (21.448 - yuzyil * (46.815 + yuzyil * (
            0.00059 - yuzyil * 0.001813))) / 60) / 60
        + 0.00256 * math.cos(dugum))
    dik_aciklik = math.asin(math.sin(egiklik) * math.sin(gorunen_boylam))
    y = math.tan(egiklik / 2) ** 2
    denklem = 4 * math.degrees(
        y * math.sin(2 * ort_boylam)
        - 2 * dis_merkezlik * math.sin(ort_ayriklik)
        + 4 * dis_merkezlik * y * math.sin(ort_ayriklik)
        * math.cos(2 * ort_boylam)
        - 0.5 * y * y * math.sin(4 * ort_boylam)
        - 1.25 * dis_merkezlik ** 2 * math.sin(2 * ort_ayriklik))
    return denklem, dik_aciklik


def _saat_acisi(enlem, dik_aciklik):
    """Gunesin ufka indigi saat acisinin kosinusu: >1 hic dogmaz, <-1 hic
    batmaz."""
    enlem = math.radians(enlem)
    return (math.cos(math.radians(UFUK_ACISI))
            / (math.cos(enlem) * math.cos(dik_aciklik))
            - math.tan(enlem) * math.tan(dik_aciklik))


def hesapla(tarih, konum=None, dilim=None):
    """`tarih` (YEREL takvim gunu, datetime.date) icin gunes olaylari ->
    {"dogus", "ogle", "batis": dilimli yerel datetime | None,
     "kutup": None | "gece" (hic dogmaz) | "gunduz" (hic batmaz)}.

    konum  (enlem, boylam); verilmezse EV_KONUM / Istanbul
    dilim  tzinfo; verilmezse EV_SAAT_DILIMI / Europe/Istanbul
    Kutup gunlerinde dogus ve batis None'dir (ogle yine doner).
    """
    enlem, boylam = konum if konum is not None else konum_oku()
    dilim = dilim if dilim is not None else dilim_oku()
    # Bu boylamda ortalama gunes oglesi UTC gununun (720 - 4*boylam).
    # dakikasidir. Istenen yerel gunun oglesine en yakin olani secilir
    # (dilim ile boylam uyusmasa da dogru gun: Auckland, Honolulu ...).
    kayma = dt.timedelta(minutes=720 - 4 * boylam)
    yerel_ogle = dt.datetime(tarih.year, tarih.month, tarih.day, 12,
                             tzinfo=dilim).astimezone(_UTC)
    gece_yarisi = (yerel_ogle - kayma + _GUN / 2).replace(
        hour=0, minute=0, second=0, microsecond=0)

    def olay(yon):
        """yon: -1 dogus, 0 ogle, +1 batis. Her olay kendi anindaki gunes
        konumuyla hesaplanir (iki tur yeter: degerler gunde az oynar)."""
        an = gece_yarisi + kayma
        for _ in range(3):
            denklem, dik_aciklik = _gunes(an)
            dakika = 720 - 4 * boylam - denklem
            if yon:
                kosinus = _saat_acisi(enlem, dik_aciklik)
                if not -1 <= kosinus <= 1:
                    return None
                dakika += yon * 4 * math.degrees(math.acos(kosinus))
            an = gece_yarisi + dt.timedelta(minutes=dakika)
        return an.astimezone(dilim)

    ogle = olay(0)
    dogus, batis = olay(-1), olay(1)
    kutup = None
    if dogus is None or batis is None:
        dogus = batis = None
        _, dik_aciklik = _gunes(ogle)
        kutup = "gece" if _saat_acisi(enlem, dik_aciklik) > 1 else "gunduz"
    return {"dogus": dogus, "ogle": ogle, "batis": batis, "kutup": kutup}


def gun_dogumu(tarih, konum=None, dilim=None):
    """Yerel gunun gun dogumu (dilimli datetime) ya da None (kutup)."""
    return hesapla(tarih, konum, dilim)["dogus"]


def gun_batimi(tarih, konum=None, dilim=None):
    """Yerel gunun gun batimi (dilimli datetime) ya da None (kutup)."""
    return hesapla(tarih, konum, dilim)["batis"]
