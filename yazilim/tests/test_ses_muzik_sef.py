"""Isik sefi — sahte lambalar, sahte saat. Ag yok, gercek lamba yok.

Guvenlik kurallari sefin kendi sayaclarindan degil, sahte lambalara
GERCEKTEN GIDEN komut akisindan dogrulanir (_guvenlik_denetimi)."""
import itertools
import random
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import muzik_sef
from ses.muzik_analiz import Analiz
from ses.muzik_sef import GoruntuDeposu, IsikSefi

TIK = 0.025


class Saat:
    def __init__(self):
        self.an = 100.0


class SahteLamba:
    def __init__(self, kimlik, saat, aile="wiz", aralik_sn=0.2,
                 gecikme_sn=0.05, acik=True, parlaklik=60):
        self.kimlik, self.aile = kimlik, aile
        self.aralik_sn, self.gecikme_sn = aralik_sn, gecikme_sn
        self._saat = saat
        self.durum = {"acik": acik, "parlaklik": parlaklik, "renk": "#ffaa00"}
        self.komutlar = []   # (an, rgb, parlaklik, gecis_ms)
        self.olaylar = []
        self.goruntu_hatasi = self.baslat_hatasi = None
        self.geri_yukleme_hatalari = 0
        self.gonder_hatasi = None

    def goruntu_al(self):
        self.olaylar.append("goruntu")
        if self.goruntu_hatasi:
            raise self.goruntu_hatasi
        return dict(self.durum)

    def baslat(self):
        self.olaylar.append("baslat")
        if self.baslat_hatasi:
            raise self.baslat_hatasi

    def gonder(self, rgb, parlaklik, gecis_ms):
        if self.gonder_hatasi:
            raise self.gonder_hatasi
        self.komutlar.append((self._saat.an, rgb, parlaklik, gecis_ms))

    def geri_yukle(self, goruntu):
        self.olaylar.append(("geri_yukle", dict(goruntu)))
        if self.geri_yukleme_hatalari > 0:
            self.geri_yukleme_hatalari -= 1
            raise OSError("ulasilamadi")

    def kapat(self):
        self.olaylar.append("kapat")


def _analiz(stil="enerjik", seviye=0.8, sessiz=False, sessiz_sn=0.0,
            tempo=128.0):
    return Analiz(stil=None if sessiz else stil, seviye=seviye, sessiz=sessiz,
                  sessiz_sn=sessiz_sn, tempo_bpm=None if sessiz else tempo,
                  netlik=0.8)


def _bes_lamba(saat):
    """Ornek dizilis: iki WiZ, iki Yeelight, bir Hue."""
    return [SahteLamba("tv_sol", saat, "wiz", 0.2, 0.06),
            SahteLamba("tv_sag", saat, "wiz", 0.2, 0.06),
            SahteLamba("ayna", saat, "yeelight", 0.25, 0.08),
            SahteLamba("hue_iris", saat, "hue", 0.34, 0.2),
            SahteLamba("sari", saat, "yeelight", 0.25, 0.08)]


def _kos(sef, saat, sure_sn, analiz=None, bpm=128.0, analiz_uret=None,
         izgara_uret=None):
    """sure_sn boyunca TIK adimlariyla kosturur. False donerse durur."""
    bas = saat.an
    periyot = 60.0 / bpm if bpm else None
    while saat.an - bas < sure_sn:
        a = analiz_uret(saat.an) if analiz_uret else analiz
        if izgara_uret:
            izgara = izgara_uret(saat.an)
        else:
            izgara = (bas, periyot) if periyot else None
        if not sef.adim(saat.an, a, izgara):
            return False
        saat.an = round(saat.an + TIK, 6)
    return True


# --- guvenlik denetimi: lambalara giden akis uzerinden ---

def _guvenlik_denetimi(lambalar, taban=muzik_sef.TABAN, tavan=muzik_sef.TAVAN):
    buyuk_anlar = set()
    for lamba in lambalar:
        onceki_p = lamba.durum["parlaklik"]
        onceki_an = None
        yon = 0
        tepeler = []
        for an, rgb, p, gecis in lamba.komutlar:
            assert taban <= p <= tavan, (lamba.kimlik, p)
            assert gecis >= muzik_sef.EN_AZ_GECIS_MS
            assert len(rgb) == 3 and max(rgb) == 255 and min(rgb) >= 0
            if onceki_an is not None:
                assert an - onceki_an >= max(lamba.aralik_sn,
                                             muzik_sef.EN_AZ_ARALIK_SN) - 1e-6
            if abs(p - onceki_p) >= muzik_sef.BUYUK_ADIM:
                buyuk_anlar.add(an)
            yeni_yon = (p > onceki_p) - (p < onceki_p)
            if yeni_yon == -1 and yon == 1:
                tepeler.append(an)  # yukari -> asagi: bir "yanip sonme"
            if yeni_yon:
                yon = yeni_yon
            onceki_p, onceki_an = p, an
        for t in tepeler:  # lamba basina saniyede en cok 3 nabiz
            assert sum(1 for u in tepeler if t <= u < t + 1.0) <= 3, \
                (lamba.kimlik, t)
    anlar = sorted(buyuk_anlar)
    for t in anlar:  # oda genelinde saniyede en cok 3 buyuk adim ani
        pencere = [u for u in anlar if t <= u < t + 1.0]
        assert len(pencere) <= muzik_sef.BUYUK_ADIM_SINIRI, pencere
    return anlar


@pytest.mark.parametrize("stil,bpm", list(itertools.product(
    ("enerjik", "notr", "sakin"), (60, 90, 128, 150, 174, 200))))
def test_guvenlik_her_stil_ve_tempoda(stil, bpm):
    saat = Saat()
    lambalar = _bes_lamba(saat)
    sef = IsikSefi(lambalar, stil=stil)
    sef.baslat()
    assert _kos(sef, saat, 30, _analiz(stil), bpm=bpm)
    _guvenlik_denetimi(lambalar)
    assert all(len(l.komutlar) > 3 for l in lambalar)


@pytest.mark.parametrize("stil", ("enerjik", "notr", "sakin", None))
def test_guvenlik_ses_seviyesi_cilginca_oynarken(stil):
    """Seviye 0 <-> 1 arasinda saniyede 5 kez ziplasa da (bozuk olcum,
    kesik kesik ses) buyuk adim siniri asilmaz."""
    saat = Saat()
    lambalar = _bes_lamba(saat)
    sef = IsikSefi(lambalar, stil=stil)
    sef.baslat()
    rng = random.Random(7)

    def uret(an):
        return _analiz(stil or rng.choice(["enerjik", "notr", "sakin"]),
                       seviye=float(int(an * 10) % 2))
    assert _kos(sef, saat, 30, analiz_uret=uret, bpm=140)
    _guvenlik_denetimi(lambalar)


def test_guvenlik_izgara_ve_stil_her_tikte_degisirken():
    """En kotu durum: analizci her tikte baska stil ve baska vurus yeri
    soyluyor (bozuk tempo takibi). Son kapi yine tutar."""
    saat = Saat()
    lambalar = _bes_lamba(saat)
    # ailelerin soyledigi araliktan bagimsiz: cok hizli lamba da olsa
    lambalar.append(SahteLamba("hizli", saat, "wiz", 0.01, 0.0))
    sef = IsikSefi(lambalar)
    sef.baslat()
    rng = random.Random(11)

    def uret(an):
        return _analiz(rng.choice(["enerjik", "notr", "sakin"]),
                       seviye=rng.random())

    def izgara(an):
        return (an - rng.random(), rng.choice([0.3, 0.35, 0.47, 0.6]))
    assert _kos(sef, saat, 40, analiz_uret=uret, izgara_uret=izgara)
    _guvenlik_denetimi(lambalar)


def test_guvenlik_parlaklik_tabani_ve_tavani_ayarlanir():
    saat = Saat()
    lambalar = _bes_lamba(saat)
    sef = IsikSefi(lambalar, stil="enerjik", taban=40, tavan=55)
    sef.baslat()
    _kos(sef, saat, 20, analiz_uret=lambda an: _analiz(
        seviye=float(int(an) % 2)))
    _guvenlik_denetimi(lambalar, taban=40, tavan=55)


def test_denetim_ihlali_gercekten_yakalar():
    """Denetimin kendisi: saniyede 4 buyuk adim -> AssertionError."""
    saat = Saat()
    lamba = SahteLamba("x", saat, aralik_sn=0.2)
    for i in range(6):
        lamba.komutlar.append((100 + i * 0.2, (255, 0, 0),
                               80 if i % 2 else 30, 200))
    with pytest.raises(AssertionError):
        _guvenlik_denetimi([lamba])


def test_paletlerde_doygun_kirmizi_yok():
    for stil in muzik_sef.STILLER.values():
        for r, g, b in stil.palet:
            assert r / (r + g + b) < 0.8, (stil.ad, (r, g, b))
            assert max(r, g, b) == 255  # ton: parlaklik ayri gider


def test_tek_vurus_nabzi_buyuk_adim_degildir():
    for stil in muzik_sef.STILLER.values():
        assert stil.nabiz < muzik_sef.BUYUK_ADIM
        alt, ust = stil.parlaklik
        assert muzik_sef.TABAN <= alt <= ust <= muzik_sef.TAVAN


# --- stiller ---

def test_enerjik_vurusta_nabiz_atar_ve_renk_kaydirir():
    saat = Saat()
    lamba = SahteLamba("tv_sol", saat, "wiz", 0.2, 0.0)
    sef = IsikSefi([lamba], stil="enerjik")
    sef.baslat()
    _kos(sef, saat, 20, _analiz("enerjik", seviye=1.0), bpm=120)
    periyot = 0.5
    # ilk saniyeler (yumusak giris) haric: parlaklik artislari vurus aninda
    yukselisler = [an for (an, _, p, _), (_, _, onceki, _) in zip(
        lamba.komutlar[1:], lamba.komutlar) if p > onceki and an > 105]
    assert len(yukselisler) >= 20
    for an in yukselisler:
        faz = (an - 100.0) % periyot
        assert min(faz, periyot - faz) <= 2 * TIK + 1e-6, an
    renkler = {rgb for _, rgb, _, _ in lamba.komutlar}
    assert len(renkler) >= 4  # palet dolasiyor
    assert renkler <= set(muzik_sef.STILLER["enerjik"].palet)


def test_enerjik_komut_gecikme_kadar_erken_gider():
    """Hue yavas (0.2 sn): komutu vurustan 0.2 sn ONCE yollanir ki isik
    vurusta degissin."""
    saat = Saat()
    hizli = SahteLamba("wiz", saat, "wiz", 0.2, 0.0)
    yavas = SahteLamba("hue", saat, "hue", 0.2, 0.2)
    sef = IsikSefi([hizli, yavas], stil="enerjik")
    sef.baslat()
    _kos(sef, saat, 20, _analiz("enerjik", seviye=1.0), bpm=60)

    def yukselis_fazlari(lamba):
        return [(an - 100.0) % 1.0 for (an, _, p, _), (_, _, o, _) in zip(
            lamba.komutlar[1:], lamba.komutlar) if p > o and an > 105]
    for faz in yukselis_fazlari(hizli):
        assert min(faz, 1.0 - faz) <= 2 * TIK + 1e-6
    for faz in yukselis_fazlari(yavas):
        assert abs(faz - 0.8) <= 2 * TIK + 1e-6  # 0.2 sn erken


def test_renkler_lambalar_arasinda_kaydirilir():
    saat = Saat()
    lambalar = _bes_lamba(saat)
    sef = IsikSefi(lambalar, stil="enerjik")
    sef.baslat()
    _kos(sef, saat, 10.3, _analiz("enerjik"), bpm=120)  # vurus ortasi
    son_renkler = [l.komutlar[-1][1] for l in lambalar]
    assert len(set(son_renkler)) >= 4  # ayni anda farkli renkler


def test_sakin_yavas_akar_nabiz_atmaz():
    saat = Saat()
    lamba = SahteLamba("ayna", saat, "yeelight", 0.25, 0.08)
    sef = IsikSefi([lamba], stil="sakin")
    sef.baslat()
    _kos(sef, saat, 60, _analiz("sakin", seviye=0.6, tempo=None), bpm=None)
    parlakliklar = [p for _, _, p, _ in lamba.komutlar[3:]]
    assert max(parlakliklar) - min(parlakliklar) <= 6   # nabiz yok
    alt, ust = muzik_sef.STILLER["sakin"].parlaklik
    assert all(alt <= p <= ust for p in parlakliklar)
    araliklar = [b[0] - a[0] for a, b in zip(lamba.komutlar,
                                             lamba.komutlar[1:])]
    assert min(araliklar) >= muzik_sef.AKIS_ARALIK_SN - 1e-6
    # ardisik renkler birbirine yakin (yumusak akis), gecisler uzun
    for (_, a, _, _), (_, b, _, gecis) in zip(lamba.komutlar[1:],
                                             lamba.komutlar[2:]):
        assert muzik_sef._renk_farki(a, b) < 60
        assert gecis >= 800
    assert len({rgb for _, rgb, _, _ in lamba.komutlar}) > 20


def test_stiller_parlaklik_araliginda_farklidir():
    def ortalama(stil):
        saat = Saat()
        lamba = SahteLamba("x", saat, "wiz", 0.2, 0.0)
        sef = IsikSefi([lamba], stil=stil)
        sef.baslat()
        _kos(sef, saat, 30, _analiz(stil, seviye=1.0), bpm=128)
        degerler = [p for _, _, p, _ in lamba.komutlar[5:]]
        return sum(degerler) / len(degerler)
    assert ortalama("enerjik") > ortalama("notr") > ortalama("sakin")


def test_parlaklik_ses_seviyesini_izler():
    saat = Saat()
    lamba = SahteLamba("x", saat, "wiz", 0.2, 0.0)
    sef = IsikSefi([lamba], stil="notr")
    sef.baslat()
    _kos(sef, saat, 20, _analiz("notr", seviye=1.0), bpm=100)
    yuksek = lamba.komutlar[-1][2]
    _kos(sef, saat, 20, _analiz("notr", seviye=0.0), bpm=100)
    dusuk = lamba.komutlar[-1][2]
    assert yuksek - dusuk >= 15


def test_otomatik_stil_analizciyi_izler_zorlama_onu_ezer():
    saat = Saat()
    lamba = SahteLamba("x", saat, "wiz", 0.2, 0.0)
    sef = IsikSefi([lamba])
    sef.baslat()
    _kos(sef, saat, 5, _analiz("sakin"))
    assert sef.ozet()["stil"] == "sakin"
    _kos(sef, saat, 5, _analiz("enerjik"))
    assert sef.ozet()["stil"] == "enerjik"
    assert sef.stil_zorla("sakin") is True
    _kos(sef, saat, 5, _analiz("enerjik"))
    assert sef.ozet()["stil"] == "sakin"
    assert sef.ozet()["stil_secimi"] == "sakin"
    assert sef.stil_zorla("otomatik") is True
    _kos(sef, saat, 5, _analiz("enerjik"))
    assert sef.ozet()["stil"] == "enerjik"
    assert sef.stil_zorla("disko") is False
    assert sef.stil_zorla("dinlenme") is False  # elle secilmez


def test_analizci_karar_vermeden_once_notr():
    saat = Saat()
    lamba = SahteLamba("x", saat)
    sef = IsikSefi([lamba])
    sef.baslat()
    _kos(sef, saat, 3, _analiz(None))
    assert sef.ozet()["stil"] == "notr"


def test_yavas_lamba_seyrek_komut_alir():
    """Kota modundaki Yeelight (1.5 sn): araligina uyulur, nabiz atmaz."""
    saat = Saat()
    yavas = SahteLamba("ayna", saat, "yeelight", 1.5, 0.1)
    sef = IsikSefi([yavas], stil="enerjik")
    sef.baslat()
    _kos(sef, saat, 60, _analiz("enerjik"), bpm=128)
    assert len(yavas.komutlar) <= 60 / 1.5 + 1
    araliklar = [b[0] - a[0] for a, b in zip(yavas.komutlar,
                                             yavas.komutlar[1:])]
    assert min(araliklar) >= 1.5 - 1e-6


# --- sessizlik / bitis ---

def test_sessizlikte_once_dinlenir_sonra_biter():
    saat = Saat()
    lambalar = _bes_lamba(saat)
    sef = IsikSefi(lambalar, sessiz_dinlen_sn=15, sessiz_bitir_sn=60)
    sef.baslat()
    _kos(sef, saat, 10, _analiz("enerjik"))
    bas = saat.an
    surdu = _kos(sef, saat, 120, analiz_uret=lambda an: _analiz(
        sessiz=True, sessiz_sn=an - bas))
    assert surdu is False
    assert sef.bitis_nedeni == "sessizlik"
    assert 59 <= saat.an - bas <= 61
    # dinlenme: son komutlar sabit sicak ton, sabit parlaklik
    dinlenme = muzik_sef.STILLER["dinlenme"]
    for lamba in lambalar:
        _, rgb, p, _ = lamba.komutlar[-1]
        assert rgb == dinlenme.palet[0]
        assert p == dinlenme.parlaklik[0]
        assert lamba.komutlar[-1][0] < bas + 30  # sonra komut yagmuru yok
    _guvenlik_denetimi(lambalar)


def test_kisa_sessizlik_stili_bozmaz():
    """Sarki arasi (5 sn): dinlenmeye gecilmez."""
    saat = Saat()
    lamba = SahteLamba("x", saat)
    sef = IsikSefi([lamba])
    sef.baslat()
    _kos(sef, saat, 10, _analiz("enerjik"))
    bas = saat.an
    _kos(sef, saat, 5, analiz_uret=lambda an: _analiz(
        sessiz=True, sessiz_sn=an - bas))
    assert sef.ozet()["stil"] == "enerjik"
    _kos(sef, saat, 5, _analiz("enerjik"))
    assert sef.bitis_nedeni is None


def test_ses_geri_gelince_dinlenmeden_cikar():
    saat = Saat()
    lamba = SahteLamba("x", saat)
    sef = IsikSefi([lamba], sessiz_dinlen_sn=5, sessiz_bitir_sn=600)
    sef.baslat()
    bas = saat.an
    _kos(sef, saat, 10, analiz_uret=lambda an: _analiz(
        sessiz=True, sessiz_sn=an - bas))
    assert sef.ozet()["stil"] == "dinlenme"
    _kos(sef, saat, 5, _analiz("enerjik"))
    assert sef.ozet()["stil"] == "enerjik"


def test_analiz_hic_gelmezse_sessiz_sayilir_ve_biter():
    """Ses akisi koptu (analiz=None): once dinlenme, sonra bitis."""
    saat = Saat()
    lamba = SahteLamba("x", saat)
    sef = IsikSefi([lamba], sessiz_dinlen_sn=5, sessiz_bitir_sn=20)
    sef.baslat()
    assert _kos(sef, saat, 60, analiz=None) is False
    assert sef.bitis_nedeni == "sessizlik"


def test_en_uzun_sure_dolunca_biter():
    saat = Saat()
    lamba = SahteLamba("x", saat)
    sef = IsikSefi([lamba], en_uzun_sn=30)
    sef.baslat()
    assert _kos(sef, saat, 60, _analiz("notr")) is False
    assert sef.bitis_nedeni == "sure doldu"
    assert 29 <= saat.an - 100.0 <= 31


# --- goruntu / geri yukleme ---

def test_baslarken_goruntu_alinir_bitince_geri_yuklenir(tmp_path):
    saat = Saat()
    lambalar = _bes_lamba(saat)
    lambalar[2].durum = {"acik": True, "parlaklik": 33, "renk": "#12ab34"}
    depo = GoruntuDeposu(tmp_path / "goruntu.json")
    sef = IsikSefi(lambalar, depo=depo)
    assert sef.baslat() == [l.kimlik for l in lambalar]
    # goruntu, ilk komuttan ONCE diskte
    assert depo.oku()["ayna"] == {"acik": True, "parlaklik": 33,
                                  "renk": "#12ab34"}
    for l in lambalar:
        assert l.olaylar == ["goruntu", "baslat"]
    _kos(sef, saat, 5, _analiz("enerjik"))
    assert sef.bitir() == {}
    for l in lambalar:
        assert l.olaylar[2] == ("geri_yukle", l.durum)
        assert l.olaylar[3] == "kapat"
    assert depo.oku() == {}
    assert not depo.yol.exists()


def test_bitir_iki_kez_cagrilinca_bir_kez_geri_yukler():
    saat = Saat()
    lamba = SahteLamba("x", saat)
    sef = IsikSefi([lamba])
    sef.baslat()
    sef.bitir()
    sef.bitir()
    assert [o for o in lamba.olaylar if o != "kapat"
            and o[0] == "geri_yukle"].__len__() == 1
    assert sef.adim(saat.an, _analiz()) is False  # bittikten sonra komut yok
    assert lamba.komutlar == []


def test_kapali_lambaya_hic_dokunulmaz():
    saat = Saat()
    acik = SahteLamba("acik", saat)
    kapali = SahteLamba("kapali", saat, acik=False)
    sef = IsikSefi([acik, kapali])
    assert sef.baslat() == ["acik"]
    _kos(sef, saat, 10, _analiz("enerjik"))
    sef.bitir()
    assert kapali.olaylar == ["goruntu", "kapat"]   # baslat/geri_yukle yok;
    # "kapat" yalniz durum okurken acilan baglantiyi birakir
    assert kapali.komutlar == []
    assert sef.atlananlar == {"kapali": "kapaliydi"}
    assert acik.komutlar


def test_kapalilari_da_secenegi_kapali_lambayi_katar_ve_geri_kapatir():
    saat = Saat()
    kapali = SahteLamba("kapali", saat, acik=False)
    sef = IsikSefi([kapali], kapalilari_da=True)
    assert sef.baslat() == ["kapali"]
    _kos(sef, saat, 5, _analiz("enerjik"))
    sef.bitir()
    assert kapali.komutlar
    assert ("geri_yukle", {"acik": False, "parlaklik": 60,
                           "renk": "#ffaa00"}) in kapali.olaylar


def test_durumu_okunamayan_lambaya_dokunulmaz():
    saat = Saat()
    bozuk = SahteLamba("bozuk", saat)
    bozuk.goruntu_hatasi = OSError("zaman asimi")
    saglam = SahteLamba("saglam", saat)
    sef = IsikSefi([bozuk, saglam])
    assert sef.baslat() == ["saglam"]
    _kos(sef, saat, 5, _analiz("enerjik"))
    sef.bitir()
    assert bozuk.olaylar == ["goruntu", "kapat"]
    assert bozuk.komutlar == []
    assert "durumu okunamadi" in sef.atlananlar["bozuk"]


def test_baslatilamayan_lamba_atlanir_ama_yine_geri_yuklenir(tmp_path):
    saat = Saat()
    lamba = SahteLamba("ayna", saat)
    lamba.baslat_hatasi = OSError("muzik modu acilamadi")
    diger = SahteLamba("tv_sol", saat)
    depo = GoruntuDeposu(tmp_path / "g.json")
    sef = IsikSefi([lamba, diger], depo=depo)
    assert sef.baslat() == ["tv_sol"]
    _kos(sef, saat, 3, _analiz("enerjik"))
    assert lamba.komutlar == []
    sef.bitir()
    assert ("geri_yukle", lamba.durum) in lamba.olaylar


def test_hic_acik_lamba_yoksa_bos_doner_dosya_yazilmaz(tmp_path):
    saat = Saat()
    depo = GoruntuDeposu(tmp_path / "g.json")
    sef = IsikSefi([SahteLamba("a", saat, acik=False)], depo=depo)
    assert sef.baslat() == []
    assert not depo.yol.exists()
    assert sef.bitir() == {}


def test_geri_yukleme_bir_kez_yeniden_denenir(tmp_path):
    saat = Saat()
    lamba = SahteLamba("x", saat)
    depo = GoruntuDeposu(tmp_path / "g.json")
    sef = IsikSefi([lamba], depo=depo)
    sef.baslat()
    lamba.geri_yukleme_hatalari = 1
    assert sef.bitir() == {}
    assert sum(1 for o in lamba.olaylar if o[0] == "geri_yukle") == 2
    assert not depo.yol.exists()


def test_geri_yuklenemeyen_lambanin_goruntusu_diskte_kalir(tmp_path):
    saat = Saat()
    iyi, kotu = SahteLamba("iyi", saat), SahteLamba("kotu", saat)
    depo = GoruntuDeposu(tmp_path / "g.json")
    sef = IsikSefi([iyi, kotu], depo=depo)
    sef.baslat()
    kotu.geri_yukleme_hatalari = 5
    hatalar = sef.bitir()
    assert list(hatalar) == ["kotu"]
    assert list(depo.oku()) == ["kotu"]     # sonraki kosu yeniden dener


def test_cokme_sonrasi_bir_sonraki_baslangic_once_eskiyi_geri_yukler(tmp_path):
    """Surec oldu (bitir() hic calismadi): dosya durur. Yeni kosu ONCE
    eski goruntuyu geri yukler, SONRA yeni goruntu alir — yoksa muzik
    renkleri 'eski durum' diye kaydedilirdi."""
    saat = Saat()
    depo = GoruntuDeposu(tmp_path / "g.json")
    lamba = SahteLamba("x", saat)
    lamba.durum = {"acik": True, "parlaklik": 77, "renk": "#00ff00"}
    sef = IsikSefi([lamba], depo=depo)
    sef.baslat()
    _kos(sef, saat, 3, _analiz("enerjik"))
    # ... cokme: bitir() yok. Lamba su an muzik renginde.
    lamba2 = SahteLamba("x", saat)
    lamba2.durum = {"acik": True, "parlaklik": 44, "renk": "#ff00aa"}
    sef2 = IsikSefi([lamba2], depo=depo)
    sef2.baslat()
    assert lamba2.olaylar[0] == ("geri_yukle", {"acik": True, "parlaklik": 77,
                                                "renk": "#00ff00"})
    assert lamba2.olaylar[1] == "goruntu"


def test_yarim_kalani_geri_yukle_tek_basina(tmp_path):
    saat = Saat()
    depo = GoruntuDeposu(tmp_path / "g.json")
    depo.yaz({"x": {"acik": True, "parlaklik": 10},
              "yok": {"acik": True, "parlaklik": 20}})
    lamba = SahteLamba("x", saat)
    assert muzik_sef.yarim_kalani_geri_yukle([lamba], depo) == ["x"]
    assert lamba.olaylar == [("geri_yukle", {"acik": True, "parlaklik": 10})]
    assert list(depo.oku()) == ["yok"]   # bu kosuda olmayan lamba bekler
    assert muzik_sef.yarim_kalani_geri_yukle([], GoruntuDeposu(
        tmp_path / "olmayan.json")) == []


def test_goruntu_dosyasi_yalniz_sahibine_acik_ve_bozuksa_bos(tmp_path):
    depo = GoruntuDeposu(tmp_path / "alt" / "g.json")
    depo.yaz({"x": {"acik": True}})
    assert depo.yol.stat().st_mode & 0o777 == 0o600
    depo.yol.write_text("{bozuk")
    assert depo.oku() == {}
    depo.sil()
    depo.sil()  # yokken de hata vermez


def test_varsayilan_depo_yolu_depo_disinda(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert muzik_sef.varsayilan_depo_yolu() == (
        tmp_path / "haaland" / "muzik_goruntu.json")


def test_gonderimde_bozulan_lamba_digerlerini_durdurmaz():
    saat = Saat()
    bozuk, saglam = SahteLamba("bozuk", saat), SahteLamba("saglam", saat)
    bozuk.gonder_hatasi = OSError("soket kapandi")
    sef = IsikSefi([bozuk, saglam])
    sef.baslat()
    assert _kos(sef, saat, 5, _analiz("enerjik"))
    assert saglam.komutlar
    assert "OSError" in sef.ozet()["hatalar"]["bozuk"]
    sef.bitir()
    assert ("geri_yukle", bozuk.durum) in bozuk.olaylar


def test_geri_yukleme_asili_lambada_sinirli_sure_bekler():
    import threading
    import time
    saat = Saat()
    asili = SahteLamba("asili", saat)
    birak = threading.Event()
    asili.geri_yukle = lambda goruntu: birak.wait(10)
    hizli = SahteLamba("hizli", saat)
    sef = IsikSefi([asili, hizli])
    sef.baslat()
    bas = time.monotonic()
    hatalar = sef.bitir(sure_sn=0.3)
    birak.set()
    assert time.monotonic() - bas < 5
    assert hatalar == {"asili": "zaman asimi"}
    assert ("geri_yukle", hizli.durum) in hizli.olaylar


def test_bayat_goruntu_geri_yuklenmez_silinir(tmp_path):
    """Gunler once kalmis goruntu (lamba o an ulasilamadi) sonradan
    uygulanirsa sahibinin o gunden beri yaptigi ayari ezer: omru dolan
    kayit geri yuklenmez, atilir."""
    saat = Saat()
    depo = GoruntuDeposu(tmp_path / "g.json")
    eski = time.time() - muzik_sef.GORUNTU_OMRU_SN - 60
    depo.yaz({"x": {"acik": True, "parlaklik": 10}}, {"x": eski})
    assert depo.oku() == {}
    lamba = SahteLamba("x", saat)
    assert muzik_sef.yarim_kalani_geri_yukle([lamba], depo) == []
    assert lamba.olaylar == []
    assert not depo.yol.exists()


def test_yeni_goruntu_omru_dolana_kadar_gecerli(tmp_path):
    depo = GoruntuDeposu(tmp_path / "g.json")
    yeni = time.time() - muzik_sef.GORUNTU_OMRU_SN + 600
    depo.yaz({"x": {"acik": True, "parlaklik": 10}}, {"x": yeni})
    assert list(depo.oku()) == ["x"]
    assert abs(depo.zamanlar()["x"] - yeni) < 1e-3


def test_geri_yuklenemeyen_eski_kayit_yeni_kosuda_kaybolmaz(tmp_path):
    """x onceki kosuda geri yuklenemedi ve bu kosuda da ulasilamiyor;
    y ile yeni bir kosu baslayip temiz bitse de x'in kaydi (ve ilk
    zamani) diskte durur."""
    saat = Saat()
    depo = GoruntuDeposu(tmp_path / "g.json")
    ilk = time.time() - 3600
    depo.yaz({"x": {"acik": True, "parlaklik": 77}}, {"x": ilk})
    x = SahteLamba("x", saat)
    x.geri_yukleme_hatalari = 99
    x.goruntu_hatasi = OSError("ulasilamadi")
    y = SahteLamba("y", saat)
    sef = IsikSefi([x, y], depo=depo)
    assert sef.baslat() == ["y"]
    assert set(depo.oku()) == {"x", "y"}          # kosu sirasinda ikisi de
    assert depo.oku()["x"]["parlaklik"] == 77
    assert sef.bitir() == {}
    assert list(depo.oku()) == ["x"]              # y temiz bitti, x bekliyor
    assert abs(depo.zamanlar()["x"] - ilk) < 1e-3
