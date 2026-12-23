"""Muzik analizcisi — tamami sentetik sesle (arac/muzik_sentetik), ag yok,
hoparlor yok. Sesler once "uzak-alan mikrofonu gibi" bozulur ve ev
duzeyine (RMS ~0.004-0.03) cekilir: dinleyicideki canli olcume gore acik
TV dugumde 0.003-0.018 RMS.

Hosgoruler:
  tempo   70-160 BPM: +-%2. Daha hizlisi (174) yari tempoya oturabilir.
  vurus   tahmin edilen izgara gercek vuruslarin +-25 ms yakininda.
  stil    tekno -> enerjik, balad/ped -> sakin, konusma/orta pop -> notr.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import muzik_sentetik as sentetik
from ses import muzik_analiz
from ses.muzik_analiz import MuzikAnalizci, StilSecici

FS = muzik_analiz.ORNEK_HIZI


def _analiz(ses, paket=512, **kw):
    """Sesi dugumun gonderdigi gibi 32 ms'lik paketlerle besler."""
    a = MuzikAnalizci(**kw)
    for i in range(0, len(ses), paket):
        a.besle(ses[i:i + paket])
    return a


def _mik(ses, rms=0.01):
    return sentetik.mikrofon_gibi(ses, rms=rms)


# --- tempo ---

@pytest.mark.parametrize("bpm", [70, 90, 100, 120, 128, 140, 160])
def test_tik_izinde_tempo_yuzde_iki_icinde(bpm):
    d = _analiz(_mik(sentetik.tik_izi(bpm, 15))).durum()
    assert d.tempo_bpm == pytest.approx(bpm, rel=0.02)
    assert d.netlik > 0.6


def test_cok_hizli_tempo_yari_katina_oturabilir():
    d = _analiz(_mik(sentetik.tik_izi(174, 15))).durum()
    assert (d.tempo_bpm == pytest.approx(174, rel=0.02)
            or d.tempo_bpm == pytest.approx(87, rel=0.02))


@pytest.mark.parametrize("rms", [0.004, 0.01, 0.03])
def test_dort_dortluk_kickte_tempo_seviyeden_bagimsiz(rms):
    d = _analiz(_mik(sentetik.tekno(128, 15), rms=rms)).durum()
    assert d.tempo_bpm == pytest.approx(128, rel=0.02)


def test_tempo_ilk_bes_saniyede_bulunur():
    d = _analiz(_mik(sentetik.tekno(128, 5))).durum()
    assert d.tempo_bpm == pytest.approx(128, rel=0.03)


def test_ritimsiz_seslerde_tempo_yok():
    for ses in (sentetik.ped(15), sentetik.romantik(66, 15)):
        d = _analiz(_mik(ses)).durum()
        assert d.tempo_bpm is None or d.netlik < 0.3
        assert d.vurus_ornek is None or d.netlik < 0.3


# --- vurus izgarasi ---

def _faz_hatasi_ms(a, bpm, ilk_vurus_sn):
    d = a.durum()
    periyot = 60.0 / bpm * FS
    hata = (d.vurus_ornek - ilk_vurus_sn * FS) % periyot
    if hata > periyot / 2:
        hata -= periyot
    return hata / FS * 1000.0


@pytest.mark.parametrize("bpm,ilk", [(100, 0.137), (120, 0.0), (128, 0.25),
                                     (140, 0.05)])
def test_izgara_tik_izindeki_vuruslara_25ms_yakin(bpm, ilk):
    a = _analiz(_mik(sentetik.tik_izi(bpm, 15, bas_sn=ilk)))
    assert abs(_faz_hatasi_ms(a, bpm, ilk)) < 25
    d = a.durum()
    assert d.periyot_ornek == pytest.approx(60.0 / bpm * FS, rel=0.02)


def test_izgara_kickte_ara_vurusa_degil_vurusa_oturur():
    # Ara vuruslarda hat + bas cizgisi var; izgara kick'e kilitlenmeli.
    a = _analiz(_mik(sentetik.tekno(128, 20)))
    assert abs(_faz_hatasi_ms(a, 128, 0.0)) < 25


def test_izgara_zamanla_ziplamaz():
    """Calma boyunca tahmin edilen vurus yeri +-25 ms icinde kalir."""
    ses = _mik(sentetik.tekno(128, 30))
    a = MuzikAnalizci()
    hatalar = []
    for i in range(0, len(ses), 512):
        a.besle(ses[i:i + 512])
        if i > 8 * FS and a.durum().vurus_ornek is not None:
            hatalar.append(_faz_hatasi_ms(a, 128, 0.0))
    assert len(hatalar) > 500
    assert max(abs(h) for h in hatalar) < 25


def test_paket_boyu_sonucu_degistirmez():
    ses = _mik(sentetik.tekno(128, 10))
    a, b = _analiz(ses, paket=512).durum(), _analiz(ses, paket=4000).durum()
    # Islenen kare sayisi ayni olana kadar karsilastir (son yarim paket)
    assert a.tempo_bpm == pytest.approx(b.tempo_bpm, rel=0.01)
    assert a.enerji == pytest.approx(b.enerji, abs=0.05)


# --- baslangic / seviye / bantlar ---

def test_baslangic_sayisi_tik_sayisina_yakin():
    d = _analiz(_mik(sentetik.tik_izi(120, 10))).durum()
    assert 17 <= d.baslangic_sayisi <= 21  # 20 tik
    assert d.baslangic_hizi == pytest.approx(2.0, abs=0.4)


def test_duragan_gurultu_baslangic_yagmuru_uretmez():
    d = _analiz(_mik(sentetik.gurultu(15, 0.1))).durum()
    assert d.baslangic_hizi < 2.5
    assert d.netlik < 0.3


def test_bas_agir_seste_bas_payi_yuksek_tizde_dusuk():
    t = np.arange(5 * FS) / FS
    bas = (np.sin(2 * np.pi * 110 * t) * 0.05).astype(np.float32)
    tiz = (np.sin(2 * np.pi * 4000 * t) * 0.05).astype(np.float32)
    assert _analiz(bas).durum().bas > 0.9
    d = _analiz(tiz).durum()
    assert d.tiz > 0.9 and d.bas < 0.05


def test_seviye_tepeye_gore_olculur_kisilinca_duser():
    t = np.arange(4 * FS) / FS
    ton = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    a = MuzikAnalizci()
    a.besle(ton * 0.02)
    yuksek = a.durum().seviye
    a.besle(ton * 0.004)  # 14 dB kisildi
    dusuk = a.durum().seviye
    assert yuksek > 0.9
    assert dusuk < 0.5


def test_seviye_mutlak_kazançtan_bagimsiz():
    ses = sentetik.tekno(128, 10)
    a = _analiz(_mik(ses, rms=0.004)).durum()
    b = _analiz(_mik(ses, rms=0.03)).durum()
    assert a.seviye == pytest.approx(b.seviye, abs=0.15)


# --- sessizlik ---

def test_sessizlik_ve_dip_gurultusu_sessiz_sayilir():
    for ses in (sentetik.sessizlik(5), sentetik.gurultu(5, 0.0004)):
        d = _analiz(ses).durum()
        assert d.sessiz is True
        assert d.stil is None and d.tempo_bpm is None
        assert d.seviye == 0.0
        assert d.sessiz_sn >= 3.0


def test_muzik_sustuktan_sonra_sessize_gecer_ve_sure_sayar():
    ses = np.concatenate([_mik(sentetik.tekno(128, 10)),
                          sentetik.gurultu(6, 0.0004)])
    d = _analiz(ses).durum()
    assert d.sessiz is True
    assert 3.0 <= d.sessiz_sn <= 6.0
    assert d.tempo_bpm is None and d.vurus_ornek is None


def test_tv_duzeyindeki_ses_sessiz_sayilmaz():
    # canli olcumun alt ucu: 0.003 RMS
    d = _analiz(_mik(sentetik.pop(100, 8), rms=0.003)).durum()
    assert d.sessiz is False


def test_sessiz_esik_ayarlanabilir():
    ses = _mik(sentetik.pop(100, 6), rms=0.003)
    assert _analiz(ses, sessiz_esik=0.01).durum().sessiz is True


# --- stil ---

@pytest.mark.parametrize("uret,beklenen", [
    (lambda: sentetik.tekno(128, 20), "enerjik"),
    (lambda: sentetik.tekno(140, 20), "enerjik"),
    (lambda: sentetik.romantik(66, 20), "sakin"),
    (lambda: sentetik.ped(20), "sakin"),
    (lambda: sentetik.pop(100, 20), "notr"),
    (lambda: sentetik.konusma(20), "notr"),
])
def test_stil_onerisi(uret, beklenen):
    assert _analiz(_mik(uret())).durum().stil == beklenen


@pytest.mark.parametrize("rms", [0.004, 0.03])
def test_stil_seviyeden_bagimsiz(rms):
    assert _analiz(_mik(sentetik.tekno(128, 20), rms=rms)).durum().stil \
        == "enerjik"
    assert _analiz(_mik(sentetik.romantik(66, 20), rms=rms)).durum().stil \
        == "sakin"


def test_enerji_siralamasi_tekno_pop_balad():
    tekno = _analiz(_mik(sentetik.tekno(128, 15))).durum().enerji
    pop = _analiz(_mik(sentetik.pop(100, 15))).durum().enerji
    balad = _analiz(_mik(sentetik.romantik(66, 15))).durum().enerji
    assert tekno > pop > balad
    assert tekno > muzik_analiz.ENERJIK_GIRIS
    assert balad < muzik_analiz.SAKIN_GIRIS


def test_stil_parca_degisince_gecikmeyle_degisir():
    ses = np.concatenate([_mik(sentetik.romantik(66, 25)),
                          _mik(sentetik.tekno(128, 30))])
    a = MuzikAnalizci()
    stiller = []
    for i in range(0, len(ses), 512):
        a.besle(ses[i:i + 512])
        stiller.append((i / FS, a.durum().stil))
    assert dict(stiller)[24.992] == "sakin"
    gecis = next(t for t, s in stiller if t > 25 and s == "enerjik")
    # hemen degil (en az bekleme suresi), ama 20 sn'yi de gecmez
    assert 25 + 4 <= gecis <= 25 + 20
    assert stiller[-1][1] == "enerjik"


def test_stil_kisa_arada_gidip_gelmez():
    """3 sn'de bir degisen ses: stil her degisimde donmez."""
    parcalar = []
    for i in range(8):
        uret = sentetik.tekno if i % 2 == 0 else sentetik.romantik
        parcalar.append(_mik(uret(128 if i % 2 == 0 else 66, 3)))
    ses = np.concatenate(parcalar)
    a = MuzikAnalizci()
    gorulen = []
    for i in range(0, len(ses), 512):
        a.besle(ses[i:i + 512])
        s = a.durum().stil
        if s is not None and (not gorulen or gorulen[-1] != s):
            gorulen.append(s)
    assert len(gorulen) <= 2  # 24 sn'de en cok bir degisim


# --- StilSecici (saf) ---

def test_secici_ilk_karari_bekleme_suresinden_sonra_verir():
    s = StilSecici(bekleme_sn=6, kalma_sn=15)
    assert s.guncelle(0.9, 0.0) is None
    assert s.guncelle(0.9, 5.9) is None
    assert s.guncelle(0.9, 6.0) == "enerjik"


def test_secici_kisa_sapmada_stil_degistirmez():
    s = StilSecici(bekleme_sn=6, kalma_sn=15)
    s.guncelle(0.9, 0.0)
    s.guncelle(0.9, 6.0)
    assert s.guncelle(0.1, 30.0) == "enerjik"   # aday basladi
    assert s.guncelle(0.1, 35.0) == "enerjik"   # 5 sn: yetmez
    assert s.guncelle(0.9, 35.5) == "enerjik"   # geri dondu, aday dustu
    assert s.guncelle(0.1, 36.0) == "enerjik"   # sayac bastan
    assert s.guncelle(0.1, 41.9) == "enerjik"
    assert s.guncelle(0.1, 42.0) == "sakin"


def test_secici_en_az_kalma_suresini_bekler():
    s = StilSecici(bekleme_sn=2, kalma_sn=15)
    s.guncelle(0.9, 0.0)
    assert s.guncelle(0.9, 2.0) == "enerjik"
    s.guncelle(0.1, 3.0)
    assert s.guncelle(0.1, 10.0) == "enerjik"   # aday 7 sn surdu ama stil genc
    assert s.guncelle(0.1, 17.0) == "sakin"


def test_secici_sinirda_gidip_gelmez():
    """Giris ve cikis esikleri ayri: 0.55 enerjik'e SOKMAZ ama cikarmaz da."""
    s = StilSecici(bekleme_sn=1, kalma_sn=1)
    s.guncelle(0.55, 0.0)
    assert s.guncelle(0.55, 5.0) == "notr"
    s.guncelle(0.7, 6.0)
    assert s.guncelle(0.7, 8.0) == "enerjik"
    assert s.guncelle(0.55, 20.0) == "enerjik"
    assert s.guncelle(0.55, 30.0) == "enerjik"


def test_analizci_sifirlaninca_temiz_baslar():
    a = _analiz(_mik(sentetik.tekno(128, 10)))
    a.sifirla()
    d = a.durum()
    assert d.tempo_bpm is None and d.stil is None and d.ornek == 0


def test_bos_ve_kisa_parcalar_sorun_cikarmaz():
    a = MuzikAnalizci()
    a.besle(np.zeros(0, dtype=np.float32))
    a.besle(np.zeros(100, dtype=np.float32))
    assert a.durum().ornek == 0
    a.besle(np.zeros(500, dtype=np.float32))
    assert a.durum().ornek == muzik_analiz.PENCERE
