"""Zamanli rutinler (ev/zamanlayici.py): gun batimi / gun dogumu / saat.

Hepsi sahte saat + sahte uyuyucu ile kosar (gercek bekleme yok), durum
dosyasi tmp_path'te, rutinler sahte bir `calistir`a gider (cihaz yok).

Sorular: (1) her rutin, programdaki gun basina BIR kez mi atesliyor —
yeniden baslatmada, saat geri/ileri alinmasinda, ust uste tiklerde;
(2) sunucu makinesi o an uyuyorsa/kapaliysa uyaninca telafi ediyor mu, ama
yalniz pencere icinde (sabah 09'da gece 01:30 kismasi OLMAZ);
(3) gece yarisini asan saatler dogru gune mi yaziliyor; (4) tek cihazin
hatasi ya da patlayan rutin donguyu oldurmuyor mu.
"""
import datetime as dt
import json
import os
import stat
import time
from zoneinfo import ZoneInfo

import pytest

from ev import gunes, zamanlayici

TR = ZoneInfo("Europe/Istanbul")
ISTANBUL = (41.01, 28.98)
DK, SA = 60, 3600

AKSAM = {"baslik": "Akşam ışığı", "tetik": [],
         "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
         "eylemler": [{"cihaz": "sari", "eylem": "parlaklik", "deger": 60},
                      {"cihaz": "iris", "eylem": "parlaklik", "deger": 60}]}
GECE = {"baslik": "Gece kısma", "tetik": [],
        "zaman": {"tur": "saat", "saat": "01:30", "gec_kalma_dk": 180},
        "kosul": {"sari": "aciksa"},
        "eylemler": [{"cihaz": "sol", "eylem": "kapat"},
                     {"cihaz": "sari", "eylem": "parlaklik", "deger": 15}]}


def an(metin, dilim=TR):
    """ "2026-12-21 17:00[:SS]" (yerel) -> epoch saniye."""
    return dt.datetime.fromisoformat(metin).replace(tzinfo=dilim).timestamp()


class Saat:
    """Duvar saati + tekduze saat. Tekduze saat makine uyurken DURUR
    (macOS/Linux time.monotonic boyledir)."""

    def __init__(self, metin, dilim=TR):
        self.dilim = dilim
        self.duvar = an(metin, dilim)
        self.tek = 5000.0

    def ilerle(self, sn):
        self.duvar += sn
        self.tek += sn

    def uyut(self, sn):
        self.duvar += sn                # makine uyudu: tekduze saat ilerlemez

    def kur(self, metin):
        self.duvar = an(metin, self.dilim)   # saat elle ayarlandi

    def git(self, metin):
        """Makine UYANIK kalarak o ana varir."""
        self.ilerle(an(metin, self.dilim) - self.duvar)

    def uyan(self, metin):
        """Makine uyuyarak o ana varir."""
        self.uyut(an(metin, self.dilim) - self.duvar)

    def yerel(self):
        return dt.datetime.fromtimestamp(self.duvar, self.dilim).strftime(
            "%m-%d %H:%M")


class Ortam:
    """Bir Zamanlayici + ona bagli sahte dunya."""

    def __init__(self, tmp_path, rutinler, saat, **secenekler):
        self.rutinler = rutinler
        self.saat = saat
        self.kosular = []           # (ad, "ay-gun saat:dk", adim cihazlari)
        self.satirlar = []
        self.bozuk = {}             # cihaz -> kalan hata sayisi
        self.patlat = False
        self.dosya = tmp_path / "durum" / "zamanlayici.json"
        secenekler.setdefault("dilim", saat.dilim)
        secenekler.setdefault("konum", ISTANBUL)
        self.z = zamanlayici.Zamanlayici(
            lambda: self.rutinler, self._calistir, durum_dosyasi=self.dosya,
            saat=lambda: saat.duvar, sayac=lambda: saat.tek,
            gunluk=self.satirlar.append, **secenekler)

    def _calistir(self, ad, r):
        self.kosular.append((ad, self.saat.yerel(),
                             [e["cihaz"] for e in r["eylemler"]]))
        if self.patlat:
            raise RuntimeError("surucu patladi")
        adimlar = []
        for e in r["eylemler"]:
            kalan = self.bozuk.get(e["cihaz"], 0)
            adimlar.append({"cihaz": e["cihaz"], "ad": e["cihaz"].title(),
                            "eylem": e["eylem"], "deger": e.get("deger"),
                            "tamam": kalan <= 0,
                            "hata": "ulasilamiyor" if kalan > 0 else None})
        for cihaz in {e["cihaz"] for e in r["eylemler"]}:
            if self.bozuk.get(cihaz, 0) > 0:
                self.bozuk[cihaz] -= 1
        kotu = [a["ad"] for a in adimlar if not a["tamam"]]
        return {"ozet": "%s — %s" % (ad, "ama " + kotu[0] if kotu else "tamam"),
                "adimlar": adimlar}

    def tik(self, kez=1, ara=30):
        for sira in range(kez):
            if sira:
                self.saat.ilerle(ara)
            self.z.tik()

    def anlar(self, ad=None):
        return [k[1] for k in self.kosular if ad in (None, k[0])]

    def kayit(self):
        return json.loads(self.dosya.read_text(encoding="utf-8"))

    def gunluk(self):
        return "\n".join(self.satirlar)


def _ortam(tmp_path, saat, rutinler=None, **secenekler):
    return Ortam(tmp_path, {"aksam_isigi": AKSAM} if rutinler is None
                 else rutinler, saat, **secenekler)


# --- program hesabi ---

def test_planlanan_gun_batimi_kaymayla():
    o = zamanlayici.planlanan(AKSAM["zaman"], dt.date(2026, 12, 21),
                              ISTANBUL, TR)
    batis = gunes.gun_batimi(dt.date(2026, 12, 21), ISTANBUL, TR)
    assert o == batis - dt.timedelta(minutes=15)
    assert o.strftime("%H:%M") == "17:23" and o.utcoffset() == dt.timedelta(
        hours=3)
    dogus = zamanlayici.planlanan({"tur": "gun_dogumu", "kayma_dk": 30},
                                  dt.date(2026, 6, 21), ISTANBUL, TR)
    assert dogus.strftime("%H:%M") == "06:02"


def test_planlanan_saat_ve_gunler():
    zaman = {"tur": "saat", "saat": "01:30", "gunler": ["pzt", "cum"]}
    pazartesi = dt.date(2026, 12, 21)
    assert pazartesi.weekday() == 0
    o = zamanlayici.planlanan(zaman, pazartesi, ISTANBUL, TR)
    assert o.isoformat() == "2026-12-21T01:30:00+03:00"
    assert zamanlayici.planlanan(zaman, dt.date(2026, 12, 22), ISTANBUL,
                                 TR) is None            # sali
    assert zamanlayici.planlanan(zaman, dt.date(2026, 12, 25), ISTANBUL,
                                 TR) is not None        # cuma


def test_planlanan_kutupta_gunes_olayi_yok():
    oslo = ZoneInfo("Europe/Oslo")
    assert zamanlayici.planlanan({"tur": "gun_batimi"}, dt.date(2026, 6, 21),
                                 (78.22, 15.65), oslo) is None
    assert zamanlayici.planlanan({"tur": "saat", "saat": "18:00"},
                                 dt.date(2026, 6, 21), (78.22, 15.65),
                                 oslo) is not None


# --- gunde bir kez ---

def test_vakti_gelince_bir_kez_atesler(tmp_path):
    saat = Saat("2026-12-21 17:00")
    o = _ortam(tmp_path, saat)
    o.tik()
    assert o.kosular == []
    saat.git("2026-12-21 17:23:30")
    o.tik()
    assert o.kosular == []                      # batis-15 dk = 17:23:47
    saat.git("2026-12-21 17:24:00")
    o.tik()
    assert o.kosular == [("aksam_isigi", "12-21 17:24", ["sari", "iris"])]
    o.tik(kez=200)                              # 100 dakika boyunca tikler
    assert len(o.kosular) == 1
    assert "aksam_isigi" in o.gunluk() and "tamam" in o.gunluk()


def test_ertesi_gun_yine_atesler(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.tik()
    for gun in ("22", "23", "24"):
        saat.git("2026-12-%s 12:00" % gun)
        o.tik()
        saat.git("2026-12-%s 17:25" % gun)
        o.tik(kez=3)
    assert o.anlar() == ["12-21 17:24", "12-22 17:25", "12-23 17:25",
                         "12-24 17:25"]


def test_yeniden_baslatma_tekrar_ateslemez(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.tik()
    assert len(o.kosular) == 1
    saat.ilerle(5 * DK)
    yeni = _ortam(tmp_path, saat)               # ayni durum dosyasi
    yeni.tik(kez=10)
    assert yeni.kosular == []
    saat.git("2026-12-22 17:25")
    yeni.tik()
    assert yeni.anlar() == ["12-22 17:25"]


def test_durum_dosyasi_atomik_ve_ozel(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    assert not o.dosya.parent.exists()          # atesleyene dek disk yok
    o.tik()
    kayit = o.kayit()["rutinler"]["aksam_isigi"]
    assert kayit["atesler"] == ["2026-12-21"]
    assert kayit["son"]["gun"] == "2026-12-21"
    assert kayit["son"]["ates"] == saat.duvar
    assert abs(kayit["son"]["planlanan"] - an("2026-12-21 17:23:47")) < 60
    assert [p.name for p in o.dosya.parent.iterdir()] == ["zamanlayici.json"]
    assert stat.S_IMODE(os.stat(o.dosya.parent).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(o.dosya).st_mode) == 0o600


def test_kayit_rutin_kosmadan_once_yazilir(tmp_path):
    """Rutin kosarken surec olurse yeniden baslayinca TEKRAR kosmaz."""
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    gorulen = []
    asil = o.z._calistir

    def calistir(ad, r):
        gorulen.append(o.kayit()["rutinler"][ad]["atesler"])
        return asil(ad, r)

    o.z._calistir = calistir
    o.tik()
    assert gorulen == [["2026-12-21"]]


def test_zamansiz_rutinle_diske_dokunulmaz(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat, {"iyi_geceler": {
        "tetik": ["iyi geceler"],
        "eylemler": [{"cihaz": "sol", "eylem": "kapat"}]}})
    o.tik(kez=5)
    assert o.kosular == [] and not o.dosya.parent.exists()
    assert o.z.sonraki("iyi_geceler", o.rutinler["iyi_geceler"]) is None


# --- telafi: makine uyuyordu / servis kapaliydi ---

def test_uyurken_kacan_gun_batimi_uyaninca_telafi_edilir(tmp_path):
    saat = Saat("2026-12-21 15:00")
    o = _ortam(tmp_path, saat)
    o.tik()
    saat.uyan("2026-12-21 19:00")               # kapak 15:00-19:00 kapali
    o.tik()
    assert o.anlar() == ["12-21 19:00"]
    assert "uyku" in o.gunluk() and "dk gec" in o.gunluk()
    o.tik(kez=5)
    assert len(o.kosular) == 1


def test_pencere_kapandiysa_telafi_yok(tmp_path):
    saat = Saat("2026-12-21 15:00")
    o = _ortam(tmp_path, saat)
    o.tik()
    saat.uyan("2026-12-21 21:30")               # 17:23 + 4 sa = 21:23 gecti
    o.tik(kez=5)
    assert o.kosular == []
    assert o.gunluk().count("kacirildi") == 1   # bir kez yazilir
    saat.git("2026-12-22 17:25")
    o.tik()
    assert o.anlar() == ["12-22 17:25"]


@pytest.mark.parametrize("gecikme_sn,atesler", [(30, True), (110, True),
                                                (5 * DK, False)])
def test_gec_kalma_sifir_yalniz_zamaninda(tmp_path, gecikme_sn, atesler):
    rutin = dict(AKSAM, zaman={"tur": "saat", "saat": "18:00",
                               "gec_kalma_dk": 0})
    saat = Saat("2026-12-21 17:00")
    o = _ortam(tmp_path, saat, {"r": rutin})
    o.tik()
    saat.uyut(SA + gecikme_sn)
    o.tik()
    assert bool(o.kosular) is atesler


def test_servis_kapaliyken_kacan_acilinca_telafi_edilir(tmp_path):
    saat = Saat("2026-12-20 17:24")
    _ortam(tmp_path, saat).tik()                # dun atesledi, sonra kapandi
    saat.kur("2026-12-21 19:00")
    o = _ortam(tmp_path, saat)
    o.tik(kez=3)
    assert o.anlar() == ["12-21 19:00"]


def test_ilk_acilista_durum_yokken_de_telafi(tmp_path):
    """Hic durum dosyasi yok (ilk kurulum ya da dosya silinmis), servis
    19:00'da aciliyor: gun batimi pencere icinde -> atesler."""
    saat = Saat("2026-12-21 19:00")
    o = _ortam(tmp_path, saat)
    o.tik(kez=3)
    assert o.anlar() == ["12-21 19:00"]


# --- calisirken eklenen / saati degisen rutin ---

def test_calisirken_eklenen_rutin_gecmis_ani_telafi_etmez(tmp_path):
    """Panelden 09:30'da "saat 08:00" rutini eklendi: 30 sn sonra kendi
    kendine kosmaz; ilk kosusu yarin."""
    saat = Saat("2026-12-21 09:00")
    o = _ortam(tmp_path, saat, {})
    o.tik()
    saat.git("2026-12-21 09:30")
    sabah = dict(AKSAM, zaman={"tur": "saat", "saat": "08:00"})
    o.rutinler = {"sabah": sabah}
    assert o.z.sonraki("sabah", sabah) == an("2026-12-22 08:00")
    o.tik(kez=5)
    assert o.kosular == []
    # yeniden baslatma bunu unutturmaz
    yeni = _ortam(tmp_path, saat, {"sabah": sabah})
    yeni.tik(kez=5)
    assert yeni.kosular == []
    saat.git("2026-12-22 08:00")
    yeni.tik()
    assert yeni.anlar() == ["12-22 08:00"]


def test_calisirken_eklenen_rutin_bugunku_gelecek_ani_atesler(tmp_path):
    saat = Saat("2026-12-21 09:00")
    o = _ortam(tmp_path, saat, {})
    o.tik()
    o.rutinler = {"aksam_isigi": AKSAM}
    o.tik()
    saat.git("2026-12-21 17:24")
    o.tik()
    assert o.anlar() == ["12-21 17:24"]


def test_saati_degisen_rutin_gecmis_ani_telafi_etmez(tmp_path):
    saat = Saat("2026-12-21 12:00")
    r = dict(AKSAM, zaman={"tur": "saat", "saat": "21:00"})
    o = _ortam(tmp_path, saat, {"r": r})
    o.tik()
    saat.git("2026-12-21 19:00")
    o.rutinler = {"r": dict(r, zaman={"tur": "saat", "saat": "18:00"})}
    o.tik(kez=5)
    assert o.kosular == []                      # 18:00 degisiklikten once
    saat.git("2026-12-22 18:00")
    o.tik()
    assert o.anlar() == ["12-22 18:00"]


def test_ayni_gun_ikinci_kez_atesleme_yok_saat_degisse_de(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.tik()
    o.rutinler = {"aksam_isigi": dict(AKSAM, zaman={"tur": "saat",
                                                    "saat": "20:00"})}
    saat.git("2026-12-21 20:00")
    o.tik(kez=3)
    assert o.anlar() == ["12-21 17:24"]         # gunde bir
    saat.git("2026-12-22 20:00")
    o.tik()
    assert o.anlar() == ["12-21 17:24", "12-22 20:00"]


# --- saat oynamalari ---

def test_saat_geri_alininca_tekrar_ateslemez(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.tik()
    saat.kur("2026-12-21 16:00")                # 1,5 saat geri
    o.tik()
    assert "saat geri" in o.gunluk()
    saat.git("2026-12-21 17:30")                # ayni aksam "yeniden"
    o.tik(kez=3)
    assert o.anlar() == ["12-21 17:24"]
    saat.kur("2026-12-20 17:24")                # bir gun geri
    o.tik(kez=3)
    saat.git("2026-12-21 17:30")
    o.tik(kez=3)
    assert o.anlar() == ["12-21 17:24"]
    saat.git("2026-12-22 17:25")
    o.tik()
    assert o.anlar() == ["12-21 17:24", "12-22 17:25"]


def test_saat_ileri_atlayinca_firtina_olmaz(tmp_path):
    """Saat 10 gun ileri: aradaki 10 gun icin 10 atesleme DEGIL, en cok bir.
    Saat duzelince bugun yeniden ateslemez, ertesi gunler normal surer."""
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.tik()
    saat.kur("2026-12-31 18:00")
    o.tik(kez=20)
    assert o.anlar() == ["12-21 17:24", "12-31 18:00"]
    saat.kur("2026-12-21 18:10")                # duzeltildi
    o.tik(kez=20)
    assert len(o.kosular) == 2
    saat.git("2026-12-22 17:25")
    o.tik()
    assert o.anlar()[-1] == "12-22 17:25"       # gelecekteki kayit kilitlemez
    saat.git("2026-12-31 17:40")
    o.tik(kez=3)
    assert o.anlar().count("12-31 17:40") == 0  # o gun zaten yazilmisti


def test_ust_uste_tik_ve_ayni_anda_iki_zamanlayici(tmp_path):
    """Ayni dosyayi paylasan ikinci surec (yanlislikla iki servis) ayni gunu
    ikinci kez ateslemez: ateslemeden once dosya yeniden okunur."""
    saat = Saat("2026-12-21 12:00")
    bir, iki = _ortam(tmp_path, saat), _ortam(tmp_path, saat)
    bir.tik()
    iki.tik()
    saat.git("2026-12-21 17:24")
    bir.tik(kez=1)
    iki.tik(kez=1)
    bir.z.tik()
    assert len(bir.kosular) + len(iki.kosular) == 1


# --- gece yarisini asan saatler: "gece kisma" 01:30, pencere 180 dk ---

def test_gece_0010da_acilan_servis_0130da_bir_kez_atesler(tmp_path):
    saat = Saat("2026-12-22 00:10")
    o = _ortam(tmp_path, saat, {"gece_kisma": GECE})
    o.tik(kez=5)
    assert o.kosular == []                      # dunun 01:30'u coktan gecti
    assert o.z.sonraki("gece_kisma", GECE) == an("2026-12-22 01:30")
    saat.git("2026-12-22 01:30")
    o.tik(kez=5)
    assert o.anlar() == ["12-22 01:30"]
    saat.git("2026-12-22 09:00")
    o.tik(kez=5)
    assert len(o.kosular) == 1
    assert o.kayit()["rutinler"]["gece_kisma"]["atesler"] == ["2026-12-22"]


def test_gece_0200de_acilan_servis_hemen_bir_kez_atesler(tmp_path):
    saat = Saat("2026-12-22 02:00")
    o = _ortam(tmp_path, saat, {"gece_kisma": GECE})
    o.tik(kez=5)
    assert o.anlar() == ["12-22 02:00"]
    saat.git("2026-12-23 01:30")                # ertesi gece atlanmaz
    o.tik(kez=5)
    assert o.anlar() == ["12-22 02:00", "12-23 01:30"]


def test_sabah_uyanan_makine_gece_kismasini_yapmaz(tmp_path):
    saat = Saat("2026-12-21 23:00")
    o = _ortam(tmp_path, saat, {"gece_kisma": GECE})
    o.tik()
    saat.uyan("2026-12-22 09:00")               # pencere 04:30'da kapandi
    o.tik(kez=5)
    assert o.kosular == []
    assert "kacirildi" in o.gunluk()
    saat.uyan("2026-12-23 04:29")               # son dakikada uyandi
    o.tik()
    saat.git("2026-12-23 04:31")
    o.tik(kez=3)
    assert o.anlar() == ["12-23 04:29"]
    saat.git("2026-12-24 01:30")                # gec telafiden sonraki gece
    o.tik()
    assert o.anlar() == ["12-23 04:29", "12-24 01:30"]


def test_aksam_ve_gece_rutini_birbirini_etkilemez(tmp_path):
    saat = Saat("2026-12-21 12:00")
    o = _ortam(tmp_path, saat, {"aksam_isigi": AKSAM, "gece_kisma": GECE})
    for gun in (21, 22, 23):
        saat.git("2026-12-%d 17:26" % gun)
        o.tik(kez=2)
        saat.git("2026-12-%d 01:30" % (gun + 1))
        o.tik(kez=2)
    assert o.anlar("aksam_isigi") == ["12-21 17:26", "12-22 17:26",
                                      "12-23 17:26"]
    assert o.anlar("gece_kisma") == ["12-22 01:30", "12-23 01:30",
                                     "12-24 01:30"]


def test_gece_yarisindan_once_planlanan_ertesi_gun_telafi_edilir(tmp_path):
    """23:30 rutini, makine 23:00-00:40 uyudu: 00:40'ta DUNUN 23:30'u telafi
    edilir (dunun gunune yazilir); bugunun 23:30'u ayrica atesler."""
    r = dict(AKSAM, zaman={"tur": "saat", "saat": "23:30"})
    saat = Saat("2026-12-21 23:00")
    o = _ortam(tmp_path, saat, {"r": r})
    o.tik()
    saat.uyan("2026-12-22 00:40")
    o.tik(kez=3)
    assert o.anlar() == ["12-22 00:40"]
    assert o.kayit()["rutinler"]["r"]["atesler"] == ["2026-12-21"]
    saat.git("2026-12-22 23:30")
    o.tik(kez=3)
    assert o.anlar() == ["12-22 00:40", "12-22 23:30"]
    assert o.kayit()["rutinler"]["r"]["atesler"] == ["2026-12-21",
                                                    "2026-12-22"]


def test_gunler_disinda_ateslemez(tmp_path):
    r = dict(AKSAM, zaman={"tur": "saat", "saat": "08:00",
                           "gunler": ["cmt", "paz"]})
    saat = Saat("2026-12-21 07:00")             # pazartesi
    o = _ortam(tmp_path, saat, {"r": r})
    for gun in range(21, 29):
        saat.git("2026-12-%d 08:00" % gun)
        o.tik(kez=2)
    assert o.anlar() == ["12-26 08:00", "12-27 08:00"]
    assert o.z.sonraki("r", r) == an("2027-01-02 08:00")


def test_yaz_saati_gecislerinde_bir_kez(tmp_path):
    """Yaz saati olan dilimde 02:30: ileri alinan gece (02:30 yok) de, geri
    alinan gece (02:30 iki kez) de birer atesleme."""
    berlin = ZoneInfo("Europe/Berlin")
    r = dict(AKSAM, zaman={"tur": "saat", "saat": "02:30"})
    for baslangic, gun in (("2026-03-28 22:00", "03-29"),
                           ("2026-10-24 22:00", "10-25")):
        saat = Saat(baslangic, berlin)
        o = Ortam(tmp_path / gun, {"r": r}, saat)
        for _ in range(8 * 120):                # 8 saat, 30 sn'lik tikler
            o.z.tik()
            saat.ilerle(30)
        assert len(o.kosular) == 1 and o.anlar()[0].startswith(gun)


# --- ev mi? (takilabilir kosul) ---

def test_kosul_hayir_derse_ateslemez_evet_deyince_telafi_eder(tmp_path):
    evde = {"mi": False}
    sorular = []

    def ates_edilsin_mi(ad, rutin):
        sorular.append(ad)
        return evde["mi"]

    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat, ates_edilsin_mi=ates_edilsin_mi)
    o.tik(kez=10)
    assert o.kosular == [] and sorular and set(sorular) == {"aksam_isigi"}
    assert not o.dosya.exists() or \
        "atesler" not in o.kayit()["rutinler"].get("aksam_isigi", {})
    assert o.gunluk().count("izin verilmedi") == 1      # her tikte yazmaz
    evde["mi"] = True                           # eve gelindi (pencere icinde)
    saat.git("2026-12-21 19:00")
    o.tik()
    assert o.anlar() == ["12-21 19:00"]


def test_kosul_patlarsa_ateslemez_dongu_surer(tmp_path):
    def ates_edilsin_mi(ad, rutin):
        raise OSError("ag yok")

    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat, ates_edilsin_mi=ates_edilsin_mi)
    o.tik(kez=5)
    assert o.kosular == [] and "ag yok" in o.gunluk()


def test_kosul_vakti_gelmeden_sorulmaz(tmp_path):
    sorular = []
    saat = Saat("2026-12-21 12:00")
    o = _ortam(tmp_path, saat,
               ates_edilsin_mi=lambda ad, r: sorular.append(ad) or True)
    o.tik(kez=10)
    assert sorular == []


# --- hatalar ---

def test_patlayan_rutin_donguyu_oldurmez_ve_tekrar_kosmaz(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat, {"aksam_isigi": AKSAM,
                                "ikinci": dict(AKSAM)})
    o.patlat = True
    o.tik()
    assert sorted(o.anlar()) == ["12-21 17:24", "12-21 17:24"]   # ikisi de
    assert "surucu patladi" in o.gunluk()
    o.patlat = False
    o.tik(kez=20)
    assert len(o.kosular) == 2                  # en cok bir kez (yeniden yok)


def test_olmayan_cihazlar_yeniden_denenir_yalniz_onlar(tmp_path):
    """Uyanir uyanmaz ag hazir olmayabilir: olmayan cihazlarin adimlari 1 dk
    sonra, olmazsa 5 dk sonra yeniden denenir; olanlara dokunulmaz."""
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.bozuk = {"iris": 2}
    o.tik()
    assert o.kosular == [("aksam_isigi", "12-21 17:24", ["sari", "iris"])]
    assert "Iris" in o.gunluk() and "ulasilamiyor" in o.gunluk()
    o.tik(kez=2)                                # +30 sn: daha erken
    assert len(o.kosular) == 1
    o.tik(kez=2)                                # +60 sn
    assert o.kosular[1] == ("aksam_isigi", "12-21 17:25", ["iris"])
    o.tik(kez=9)                                # ikinci denemeye 5 dk var
    assert len(o.kosular) == 2
    o.tik(kez=3)
    assert o.kosular[2] == ("aksam_isigi", "12-21 17:30", ["iris"])
    o.tik(kez=60)
    assert len(o.kosular) == 3                  # oldu; baska deneme yok


def test_yeniden_deneme_iki_kezle_sinirli(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.bozuk = {"iris": 99}
    o.tik(kez=200)
    assert [k[2] for k in o.kosular] == [["sari", "iris"], ["iris"], ["iris"]]
    assert "vazgecildi" in o.gunluk()


def test_yeniden_deneme_rutin_degisince_ya_da_gec_kalinca_birakilir(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.bozuk = {"iris": 99}
    o.tik()
    o.rutinler = {"aksam_isigi": dict(AKSAM, baslik="Baska")}
    o.tik(kez=30)
    assert len(o.kosular) == 1

    saat = Saat("2026-12-22 01:30")
    o = _ortam(tmp_path / "b", saat, {"gece_kisma": GECE})
    o.bozuk = {"sol": 99}
    o.tik()
    saat.uyan("2026-12-22 09:00")               # yeniden deneme sabaha kaldi
    o.tik(kez=30)
    assert len(o.kosular) == 1                  # sabah isik kisilmaz


def test_yeniden_deneme_uyku_sonrasi_pencere_icindeyse_yapilir(tmp_path):
    saat = Saat("2026-12-22 01:30")
    o = _ortam(tmp_path, saat, {"gece_kisma": GECE})
    o.bozuk = {"sol": 1}
    o.tik()
    saat.uyan("2026-12-22 03:00")
    o.tik(kez=4)
    assert o.kosular[1:] == [("gece_kisma", "12-22 03:01", ["sol"])]


def test_bozuk_zaman_atlanir_bir_kez_yazilir_digerleri_kosar(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat, {
        "bozuk": dict(AKSAM, zaman={"tur": "saat", "saat": "25:00"}),
        "liste": ["rutin degil"],
        "aksam_isigi": AKSAM})
    o.tik(kez=5)
    assert o.anlar() == ["12-21 17:24"]
    assert o.gunluk().count("gecersiz") == 1
    assert o.z.sonraki("bozuk", o.rutinler["bozuk"]) is None


def test_durum_dosyasi_yazilamazsa_yine_bir_kez_atesler(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.dosya.parent.parent.joinpath("durum").write_text("klasor degil")
    o.tik(kez=10)
    assert len(o.kosular) == 1                  # bellekteki kayit korur
    assert "yazilamadi" in o.gunluk()


def test_bozuk_durum_dosyasi_bos_sayilir(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat)
    o.dosya.parent.mkdir(parents=True)
    o.dosya.write_text("{bozuk json", encoding="utf-8")
    o.tik(kez=3)
    assert len(o.kosular) == 1 and "okunamadi" in o.gunluk()
    assert o.kayit()["rutinler"]["aksam_isigi"]["atesler"] == ["2026-12-21"]
    for icerik in ('[1, 2]', '{"rutinler": 5}',
                   '{"rutinler": {"aksam_isigi": {"atesler": "dun"}}}'):
        o.dosya.write_text(icerik, encoding="utf-8")
        _ortam(tmp_path, saat).tik()            # cokmez


def test_silinen_rutinin_kaydi_temizlenir(tmp_path):
    saat = Saat("2026-12-21 17:24")
    o = _ortam(tmp_path, saat, {"aksam_isigi": AKSAM, "gece_kisma": GECE})
    o.tik()
    o.rutinler = {"gece_kisma": GECE}
    saat.git("2026-12-22 01:30")
    o.tik()
    assert set(o.kayit()["rutinler"]) == {"gece_kisma"}


# --- sonraki ---

def test_sonraki(tmp_path):
    saat = Saat("2026-12-21 12:00")
    o = _ortam(tmp_path, saat)
    bugun = o.z.sonraki("aksam_isigi", AKSAM)
    assert abs(bugun - an("2026-12-21 17:23:47")) < 60
    o.tik()
    saat.git("2026-12-21 17:24")
    assert o.z.sonraki("aksam_isigi", AKSAM) == bugun   # birazdan atesler
    o.tik()
    yarin = o.z.sonraki("aksam_isigi", AKSAM)
    assert abs(yarin - an("2026-12-22 17:24:17")) < 60
    saat.git("2026-12-22 03:00")
    assert o.z.sonraki("aksam_isigi", AKSAM) == yarin


def test_sonraki_pencere_kapandiysa_yarin(tmp_path):
    saat = Saat("2026-12-21 12:00")
    o = _ortam(tmp_path, saat, {"gece_kisma": GECE})
    o.tik()
    assert o.z.sonraki("gece_kisma", GECE) == an("2026-12-22 01:30")
    saat.uyan("2026-12-22 03:00")               # pencere acik, atesleyecek
    assert o.z.sonraki("gece_kisma", GECE) == an("2026-12-22 01:30")
    saat.uyan("2026-12-22 05:00")               # pencere kapandi
    assert o.z.sonraki("gece_kisma", GECE) == an("2026-12-23 01:30")


def test_sonraki_kutupta_ve_hatada_none(tmp_path):
    saat = Saat("2026-06-21 12:00", ZoneInfo("Europe/Oslo"))
    o = Ortam(tmp_path, {"aksam_isigi": AKSAM}, saat, konum=(78.22, 15.65))
    assert o.z.sonraki("aksam_isigi", AKSAM) is None
    o.tik(kez=3)
    assert o.kosular == []
    assert o.z.sonraki("x", None) is None
    assert o.z.sonraki("x", {"zaman": {"tur": "saat", "saat": 5}}) is None


# --- dongu ---

def test_dongu_30_saniyeden_uzun_uyumaz_ve_vaktinde_uyanir(tmp_path):
    saat = Saat("2026-12-21 17:20:00")
    uykular = []

    def uyu(sn):
        uykular.append(sn)
        saat.ilerle(sn)
        if saat.duvar >= an("2026-12-21 17:26"):
            o.z.durdur(bekle=0)

    o = _ortam(tmp_path, saat, uyu=uyu)
    o.z.dongu()
    assert o.anlar() == ["12-21 17:23"]         # 17:23:47'de, 30 sn beklemeden
    assert max(uykular) <= 30 and min(uykular) >= 1
    ates = o.kayit()["rutinler"]["aksam_isigi"]["son"]
    assert 0 <= ates["ates"] - ates["planlanan"] < 2


def test_dongu_tik_patlasa_da_surer(tmp_path):
    saat = Saat("2026-12-21 17:20")
    sayac = {"tik": 0}

    def uyu(sn):
        saat.ilerle(sn)
        if sayac["tik"] >= 3:
            o.z.durdur(bekle=0)

    o = _ortam(tmp_path, saat, uyu=uyu)

    def patlayan_tik():
        sayac["tik"] += 1
        raise RuntimeError("beklenmeyen")

    o.z.tik = patlayan_tik
    o.z.dongu()
    assert sayac["tik"] == 3 and "beklenmeyen" in o.gunluk()


def test_baslat_ve_durdur_is_parcacigi(tmp_path):
    """Gercek is parcacigi: zamansiz rutinle baslar, hemen durur, disk yok."""
    saat = Saat("2026-12-21 12:00")
    o = _ortam(tmp_path, saat, {})
    parcacik = o.z.baslat()
    assert parcacik.daemon
    o.z.durdur(bekle=5)
    assert not parcacik.is_alive()
    assert not o.dosya.parent.exists()


def test_is_parcacigi_ilk_tikten_once_bekler(tmp_path):
    """Acilir acilmaz kapanan servis (port hatasi, testler) hicbir sey
    ateslemez: ilk tik ILK_BEKLEME_SN sonra."""
    assert zamanlayici.ILK_BEKLEME_SN >= 1
    o = _ortam(tmp_path, Saat("2026-12-21 17:30"))     # pencerenin icinde
    parcacik = o.z.baslat()
    o.z.durdur(bekle=5)
    assert not parcacik.is_alive()
    assert o.kosular == [] and not o.dosya.parent.exists()


def test_is_parcacigi_bekledikten_sonra_tikler(tmp_path, monkeypatch):
    monkeypatch.setattr(zamanlayici, "ILK_BEKLEME_SN", 0)
    o = _ortam(tmp_path, Saat("2026-12-21 17:30"))
    o.z.baslat()
    son = time.monotonic() + 5
    while not o.kosular and time.monotonic() < son:
        time.sleep(0.01)
    o.z.durdur(bekle=5)
    assert o.anlar() == ["12-21 17:30"]


# --- ortam ---

@pytest.mark.parametrize("deger,beklenen", [
    (None, True), ("", True), ("1", True), ("evet", True),
    ("0", False), ("hayir", False), ("kapali", False), ("false", False),
    (" OFF ", False)])
def test_acik(deger, beklenen):
    ortam = {} if deger is None else {"EV_ZAMANLAYICI": deger}
    assert zamanlayici.acik(ortam) is beklenen


def test_durum_dosyasi_yeri_baslaticiyla_ayni_kural(tmp_path):
    ev = tmp_path / "ev"
    assert zamanlayici.durum_dosyasi({}, ev) == (
        ev / ".local" / "state" / "haaland" / "zamanlayici.json")
    assert zamanlayici.durum_dosyasi({"XDG_STATE_HOME": str(tmp_path / "x")},
                                     ev) == (
        tmp_path / "x" / "haaland" / "zamanlayici.json")
    assert zamanlayici.durum_dosyasi(
        {"HAALAND_DURUM_DIZINI": str(tmp_path / "ozel"),
         "XDG_STATE_HOME": str(tmp_path / "x")}, ev) == (
        tmp_path / "ozel" / "zamanlayici.json")


def test_ortamdan_bozuk_ayar_varsayilana_duser_ve_soyler(tmp_path):
    satirlar = []
    z = zamanlayici.ortamdan(
        lambda: {}, lambda ad, r: None,
        ortam={"EV_KONUM": "istanbul", "EV_SAAT_DILIMI": "Mars/Olympus"},
        durum_dosyasi=tmp_path / "z.json", gunluk=satirlar.append)
    assert z.konum == ISTANBUL and z.dilim.key == "Europe/Istanbul"
    assert sum("EV_KONUM" in s for s in satirlar) == 1
    assert sum("EV_SAAT_DILIMI" in s for s in satirlar) == 1
    z = zamanlayici.ortamdan(
        lambda: {}, lambda ad, r: None,
        ortam={"EV_KONUM": "39.93,32.86", "EV_SAAT_DILIMI": "Europe/Berlin"},
        durum_dosyasi=tmp_path / "z.json", gunluk=satirlar.append)
    assert z.konum == (39.93, 32.86) and z.dilim.key == "Europe/Berlin"
    assert len(satirlar) == 2


def test_baslat_ozet_yazar_kapaliysa_none(tmp_path):
    satirlar = []
    secenekler = dict(durum_dosyasi=tmp_path / "z.json",
                      gunluk=satirlar.append,
                      saat=lambda: an("2026-12-21 12:00"))
    assert zamanlayici.baslat(lambda: {"aksam_isigi": AKSAM},
                              lambda ad, r: None,
                              ortam={"EV_ZAMANLAYICI": "0"},
                              **secenekler) is None
    assert satirlar == []
    z = zamanlayici.baslat(lambda: {"aksam_isigi": AKSAM, "gece_kisma": GECE,
                                    "elle": {"eylemler": []}},
                           lambda ad, r: None, ortam={}, **secenekler)
    z.durdur(bekle=5)
    metin = "\n".join(satirlar)
    assert "41.01" in metin and "Europe/Istanbul" in metin
    assert "aksam_isigi -> 12-21 17:23" in metin
    assert "gece_kisma -> 12-22 01:30" in metin
    assert "elle" not in metin
    assert not (tmp_path / "z.json").exists()   # okumak dosya olusturmaz
