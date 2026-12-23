"""Supurge harita servisi: seyreltme, disk (0600, atomik, gecici dizin),
geri dusme, giris yok, ETag. Yalniz sentetik harita; ag YOK."""
import json
import os
import stat

import pytest

from ev import supurge_harita as sh
from ev.suruculer import dreame_harita, dreamehome
from ev.tests import dreame_sahte as sahte


@pytest.fixture(autouse=True)
def dizin(tmp_path, monkeypatch):
    d = tmp_path / "durum" / "haaland"
    monkeypatch.setattr(sh, "DURUM_DIZINI", d)
    sh.unut()
    yield d
    sh.unut()


class Nesne:
    """Surucunun harita kancalari; her cagri sayilir."""
    _HARITA_VAR = True
    _gelismis = True

    def __init__(self, md5="m1", canli=None):
        self.md5 = md5
        self.kayitli = sahte.harita_dosyasi(
            [(11, sahte.yuk_paketle(sahte.sentetik_cerceve(),
                                    sahte.HARITA_ANAHTARI))], 11).decode()
        self.canli_yuk = canli
        self.cagrilar = []
        self.hata = None

    def _harita_kaydi(self):
        self.cagrilar.append("6.8")
        if self.hata:
            raise self.hata
        return "dosya-adi", None, self.md5

    def _dosya_metni(self, ad):
        self.cagrilar.append("indir")
        return self.kayitli

    def _harita_iv(self):
        return sahte.HARITA_IV

    def _harita_cercevesi_iste(self):
        self.cagrilar.append("6.1")
        if self.hata:
            raise self.hata
        return [{"piid": 1, "value": self.canli_yuk}, {"piid": 5,
                                                       "value": "1"}]


class Saat:
    def __init__(self):
        self.an = 1000.0

    def __call__(self):
        return self.an


def _servis(nesne, saat=None):
    return sh.HaritaServisi("supurge", nesne, saat=saat or Saat(),
                            duvar=lambda: 1766400000)


def test_statik_cizim_ve_etag():
    n = Nesne()
    y = _servis(n).statik()
    assert y["durum"] == "tamam" and y["mesaj"] is None
    assert len(y["cizim"]["odalar"]) == 6 and y["etag"]
    assert y["an"] == 1766400000
    assert n._harita_odalari[0] == ("Salon", 1)
    assert n.cagrilar == ["6.8", "indir"]


def test_statik_seyreltilir_ve_ayni_md5_indirilmez():
    n, saat = Nesne(), Saat()
    s = _servis(n, saat)
    etag = s.statik()["etag"]
    s.statik()
    assert n.cagrilar == ["6.8", "indir"]           # 10 dk dolmadi
    saat.an += sh.STATIK_TAZELE_SN + 1
    assert s.statik()["etag"] == etag
    assert n.cagrilar == ["6.8", "indir", "6.8"]    # md5 ayni: indirme yok
    n.md5 = "m2"
    saat.an += sh.STATIK_TAZELE_SN + 1
    s.statik()
    assert n.cagrilar[-2:] == ["6.8", "indir"]


def test_disk_0600_atomik_ve_ham_veri_yok(dizin):
    n = Nesne()
    _servis(n).statik()
    dosya = dizin / "dreame_harita_supurge.json"
    assert stat.S_IMODE(os.stat(dosya).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(dizin).st_mode) == 0o700
    assert [p.name for p in dizin.iterdir()] == [dosya.name]   # .tmp yok
    metin = dosya.read_text(encoding="utf-8")
    for sir in ("dosya-adi", sahte.HARITA_ANAHTARI, "seg_inf", "nei_id"):
        assert sir not in metin
    assert sahte.HARITA_ANAHTARI not in metin and "dosya-adi" not in metin
    assert set(json.loads(metin)) == {"surum", "cizim", "ic", "etag", "an",
                                      "kaynak"}


@pytest.mark.parametrize("hata, mesaj", [
    (dreamehome.OturumDustu("x"), "oturumu düşmüş"),
    (dreamehome.Ulasilamadi("x"), "ulaşılamadı"),
    (dreamehome.SunucuReddi("x"), "vermedi"),
])
def test_bulut_yokken_son_harita_eski_diye(hata, mesaj):
    n = Nesne()
    _servis(n).statik()                     # diske yazildi
    sh.unut()
    n2 = Nesne()
    n2.hata = hata
    y = _servis(n2).statik()
    assert y["durum"] == "eski" and mesaj in y["mesaj"]
    assert y["an"] == 1766400000 and len(y["cizim"]["odalar"]) == 6
    assert n2._harita_odalari                # diskten de bildirilir


def test_hic_harita_yoksa_yok_ve_hata_seyreltilir():
    n, saat = Nesne(), Saat()
    n.hata = dreamehome.Ulasilamadi("x")
    s = _servis(n, saat)
    assert s.statik()["durum"] == "yok"
    s.statik()
    assert n.cagrilar == ["6.8"]                    # 30 sn bekle
    saat.an += sh.HATA_BEKLE_SN + 1
    s.statik()
    assert n.cagrilar == ["6.8", "6.8"]


def test_cozulemeyen_harita_yok_ve_tani(dizin):
    n = Nesne()
    n.kayitli = sahte.harita_dosyasi([(11, sahte.yuk_paketle(
        sahte.sentetik_cerceve(seg_inf=False)[:40]))], 11).decode()
    s = _servis(n)
    y = s.statik()
    assert y["durum"] == "yok" and y["mesaj"] == "harita çözülemedi"
    t = s.teshis()
    assert t["kayitli"]["cerceve_hatasi"]
    assert '"pikseller":' not in json.dumps(t)
    assert not (dizin / "dreame_harita_supurge.json").exists()


def test_ev_disinda_buluta_gidilmez():
    n = Nesne()
    y = _servis(n).statik(bulut=False)
    assert y["durum"] == "yok" and n.cagrilar == []


# --- canli ---

def _canli_yuk(**k):
    return sahte.yuk_paketle(sahte.sentetik_cerceve(**k))


def test_canli_istasyondayken_istenmez():
    n = Nesne(canli=_canli_yuk(ilerleme=0.4))
    s = _servis(n)
    s.statik()
    for hal in ("rihtim", "istasyon", "bosta", None):
        assert s.canli(hal)["durum"] == "bosta"
    assert "6.1" not in n.cagrilar


def test_canli_calisirken_seyreltilir():
    n, saat = Nesne(canli=_canli_yuk(ilerleme=0.5)), Saat()
    s = _servis(n, saat)
    s.statik()
    y = s.canli("calisiyor")
    assert y["durum"] == "tamam" and y["canli"]["robot"]
    assert y["canli"]["gorevde"] == [1, 3, 2] and y["canli"]["iz"]
    assert y["etag"] == s.statik()["etag"]
    s.canli("calisiyor")
    assert n.cagrilar.count("6.1") == 1
    saat.an += sh.CANLI_OMUR_SN + 0.1
    s.canli("calisiyor")
    assert n.cagrilar.count("6.1") == 2


def test_canli_hatada_son_canli_eski():
    n, saat = Nesne(canli=_canli_yuk(ilerleme=0.5)), Saat()
    s = _servis(n, saat)
    s.statik()
    once = s.canli("calisiyor")["canli"]
    n.hata = dreamehome.Ulasilamadi("x")
    saat.an += sh.CANLI_OMUR_SN + 0.1
    y = s.canli("calisiyor")
    assert y["durum"] == "eski" and y["canli"] == once
    s.canli("calisiyor")
    assert n.cagrilar.count("6.1") == 2             # hata seyreltildi


def test_canli_eski_bicim_ve_dosya_adi():
    n = Nesne()
    s = _servis(n)
    s.statik()
    yuk = _canli_yuk(ilerleme=0.2)
    n._harita_cercevesi_iste = lambda: [{"piid": 13, "value": "0," + yuk}]
    assert s.canli("calisiyor")["durum"] == "tamam"
    s._canli = None
    n.kayitli = yuk
    n._harita_cercevesi_iste = lambda: [{"piid": 3, "value": "canli-ad"}]
    assert s.canli("calisiyor")["canli"]["robot"]
    s._canli = None
    n._harita_cercevesi_iste = lambda: [{"piid": 5, "value": "1"}]
    assert s.canli("calisiyor")["mesaj"] == "harita çözülemedi"


def test_haritasiz_canli_yok():
    n = Nesne()
    n.hata = dreamehome.OturumDustu("x")
    s = _servis(n)
    s.statik()
    assert s.canli("calisiyor")["durum"] == "yok"
    assert "6.1" not in n.cagrilar


def test_teshis_canli_zorla():
    n = Nesne(canli=_canli_yuk())
    t = _servis(n).teshis(canli_iste=True)
    assert t["harita_var"] and t["oda_sayisi"] == 6 and t["bicim"] == "v1"
    assert t["canli"]["baslik"]["robot_var"] is True
    assert "histogram" in t["kayitli"]
    metin = json.dumps(t, ensure_ascii=False)
    assert "Salon" not in metin and sahte.HARITA_ANAHTARI not in metin


# --- gercek surucuyle uctan uca (sahte bulut) ---

def test_surucuyle_uctan_uca(monkeypatch, tmp_path):
    from ev import kayit
    from ev.suruculer import dreame
    import time
    b = sahte.haritali_bulut(sahte.SahteBulut(), sahte.harita_dosyasi(
        [(11, sahte.yuk_paketle(sahte.sentetik_cerceve(),
                                sahte.HARITA_ANAHTARI))], 11))
    monkeypatch.setattr(dreamehome, "http_istek", b)
    monkeypatch.setattr(dreamehome, "_ham_indir", b.indir)

    def patla(*a, **k):
        raise AssertionError("gercek ag")
    monkeypatch.setattr(dreamehome, "_acici", patla)
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", tmp_path / "gizli.json")
    gizli = {"dreame_oturum": {
        "erisim": sahte.ERISIM, "yenileme": sahte.YENILEME,
        "bitis": int(time.time() + 7200), "kullanici_no": "U1",
        "bolge": "eu", "ulke": "TR", "dil": "tr", "kiraci": "000000",
        "an": 1}}
    s = dreame.DreameSupurge(
        {"ad": "S", "tur": "supurge", "surucu": "dreame",
         "baglanti": "dreamehome", "model": sahte.MODEL_L20}, gizli)
    assert sh.destekler(s)
    b.eylem_ciktisi[(6, 1)] = [{"piid": 1, "value": sahte.yuk_paketle(
        sahte.sentetik_cerceve(ilerleme=0.5))}]
    servis = sh.servis("supurge", s)
    assert servis.statik()["durum"] == "tamam"
    assert servis.canli("calisiyor")["canli"]["oda"] in (1, 2, 3)
    assert not b.yazilanlar
    assert [e for e, _ in b.eylemler()] == [(6, 1)]
    # giris ucu hic cagrilmadi
    assert not b.gecen(dreamehome.YOL_BELIRTEC)
    assert dreame_harita.HARITA_IV[sahte.MODEL_L20] == sahte.HARITA_IV


def test_durum_dizini_zamanlayiciyla_ayni_kural(monkeypatch, tmp_path):
    from ev import supurge_harita, zamanlayici

    monkeypatch.setattr(supurge_harita, "DURUM_DIZINI", None)
    monkeypatch.delenv("HAALAND_DURUM_DIZINI", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert supurge_harita.durum_dizini() == tmp_path / "xdg" / "haaland"
    assert zamanlayici.durum_dosyasi().parent == supurge_harita.durum_dizini()
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "ozel"))
    assert supurge_harita.durum_dizini() == tmp_path / "ozel"
    assert zamanlayici.durum_dosyasi().parent == supurge_harita.durum_dizini()
