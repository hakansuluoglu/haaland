"""Muzik modu icin sentetik ses uretici — testler ve `arac.muzik_prova --ornek`.

Gercek sarki yok, hoparlor yok: hepsi numpy ile uretilen 16 kHz mono
float32 dizileri. Tohum sabit oldugu icin her kosuda ayni ses cikar.

`mikrofon_gibi` uzak-alan ses mikrofonunu KABACA taklit eder (bas kesme,
sikistirma, dip gurultusu, ev duzeyinde seviye). Seviye dayanagi
dinleyicideki canli olcum: acik TV dugumde 0.003-0.018 RMS. Dugumun gercek
ses isleme zinciri (XMOS: yanki iptali, gurultu bastirma, otomatik kazanc)
burada MODELLENMEDI — o yalniz cihazdan alinan kayitla gorulur.
"""
import numpy as np

ORNEK_HIZI = 16000


def _zaman(sure_sn):
    return np.arange(int(sure_sn * ORNEK_HIZI)) / ORNEK_HIZI


def sessizlik(sure_sn):
    return np.zeros(int(sure_sn * ORNEK_HIZI), dtype=np.float32)


def gurultu(sure_sn, seviye=0.1, tohum=1):
    """Duragan beyaz gurultu (fan / klima)."""
    rng = np.random.default_rng(tohum)
    return (rng.standard_normal(int(sure_sn * ORNEK_HIZI))
            * seviye).astype(np.float32)


def _ekle(hedef, bas, parca):
    son = min(len(hedef), bas + len(parca))
    if bas < 0 or son <= bas:
        return
    hedef[bas:son] += parca[:son - bas]


def _tik(sure_sn=0.03, frekans=1500.0):
    t = _zaman(sure_sn)
    return np.sin(2 * np.pi * frekans * t) * np.exp(-t / 0.006)


def _kick():
    t = _zaman(0.18)
    faz = 2 * np.pi * (55 * t + (140 - 55) * 0.03 * (1 - np.exp(-t / 0.03)))
    govde = np.sin(faz) * np.exp(-t / 0.07)
    tik = np.sin(2 * np.pi * 1800 * t) * np.exp(-t / 0.004) * 0.5
    return govde + tik


def _hat(rng, sure_sn=0.05):
    t = _zaman(sure_sn)
    ham = rng.standard_normal(len(t))
    ham = np.diff(ham, prepend=0.0)  # tiz agirlikli
    return ham * np.exp(-t / 0.012) * 0.25


def tik_izi(bpm, sure_sn, bas_sn=0.0):
    """Metronom: bilinen tempoda kisa tikler. Ilk tik bas_sn'de."""
    ses = np.zeros(int(sure_sn * ORNEK_HIZI))
    periyot = 60.0 / bpm
    tik = _tik()
    an = bas_sn
    while an < sure_sn:
        _ekle(ses, int(round(an * ORNEK_HIZI)), tik)
        an += periyot
    return ses.astype(np.float32)


def tekno(bpm=128, sure_sn=20.0, tohum=2):
    """Dort-dortluk kick + ara vuruslarda hat + sekizlik bas cizgisi."""
    rng = np.random.default_rng(tohum)
    ses = np.zeros(int(sure_sn * ORNEK_HIZI))
    periyot = 60.0 / bpm
    kick = _kick()
    bas_notalari = (55.0, 55.0, 65.4, 49.0)
    n = 0
    an = 0.0
    while an < sure_sn:
        i = int(round(an * ORNEK_HIZI))
        _ekle(ses, i, kick * 0.9)
        _ekle(ses, i + int(periyot / 2 * ORNEK_HIZI), _hat(rng))
        # bas: vurus arasi sekizlik (kick'in altinda degil, ardinda)
        t = _zaman(periyot * 0.4)
        f = bas_notalari[(n // 4) % len(bas_notalari)]
        bas = (np.sign(np.sin(2 * np.pi * f * t)) * 0.12
               + np.sin(2 * np.pi * 2 * f * t) * 0.1) * np.exp(-t / 0.15)
        _ekle(ses, i + int(periyot / 2 * ORNEK_HIZI), bas)
        if n % 4 == 2:  # trampet/alkis
            _ekle(ses, i, _hat(rng, 0.12) * 2.0)
        n += 1
        an += periyot
    return (ses * 0.6).astype(np.float32)


def _nota(frekans, sure_sn, atak_sn=0.02, sonum_sn=0.8):
    t = _zaman(sure_sn)
    zarf = np.minimum(1.0, t / atak_sn) * np.exp(-t / sonum_sn)
    govde = sum(np.sin(2 * np.pi * frekans * k * t) / (k * k)
                for k in (1, 2, 3, 4))
    return govde * zarf


def romantik(bpm=66, sure_sn=20.0, tohum=3):
    """Yavas balad: uzun yayli akorlar + seyrek, yumusak piyano notalari."""
    rng = np.random.default_rng(tohum)
    ses = np.zeros(int(sure_sn * ORNEK_HIZI))
    periyot = 60.0 / bpm
    akorlar = ((220.0, 261.6, 329.6), (174.6, 220.0, 261.6),
               (196.0, 246.9, 293.7), (164.8, 207.7, 246.9))
    olcu = periyot * 4
    for i, akor in enumerate(akorlar * (int(sure_sn / olcu / 4) + 2)):
        bas = i * olcu
        if bas >= sure_sn:
            break
        t = _zaman(min(olcu * 1.1, sure_sn - bas))
        zarf = np.minimum(1.0, t / 1.2) * np.minimum(1.0, (t[-1] - t) / 1.0
                                                     + 1e-3)
        yayli = sum(np.sin(2 * np.pi * f * t
                           + 0.3 * np.sin(2 * np.pi * 0.25 * t))
                    for f in akor) * zarf * 0.08
        _ekle(ses, int(bas * ORNEK_HIZI), yayli)
    an, n = 0.0, 0
    while an < sure_sn:
        if n % 2 == 0:  # iki vurusta bir nota
            akor = akorlar[int(an / olcu) % len(akorlar)]
            f = akor[int(rng.integers(0, 3))] * 2
            _ekle(ses, int(an * ORNEK_HIZI),
                  _nota(f, 1.6, atak_sn=0.04, sonum_sn=0.9) * 0.10)
        n += 1
        an += periyot
    return ses.astype(np.float32)


def ped(sure_sn=20.0):
    """Baslangicsiz, yavas degisen ambiyans (drone)."""
    t = _zaman(sure_sn)
    ses = sum(np.sin(2 * np.pi * f * t + faz) * (0.5 + 0.5 * np.sin(
        2 * np.pi * hiz * t + faz))
        for f, hiz, faz in ((110.0, 0.05, 0.0), (164.8, 0.07, 1.0),
                            (220.0, 0.04, 2.0), (329.6, 0.03, 3.0)))
    return (ses * 0.06).astype(np.float32)


def pop(bpm=100, sure_sn=20.0, tohum=4):
    """Orta tempo: yumusak kick 1-3, trampet 2-4, sekizlik hat, akor."""
    rng = np.random.default_rng(tohum)
    ses = np.zeros(int(sure_sn * ORNEK_HIZI))
    periyot = 60.0 / bpm
    kick = _kick() * 0.5
    akorlar = ((196.0, 246.9, 293.7), (220.0, 261.6, 329.6),
               (174.6, 220.0, 261.6), (196.0, 246.9, 293.7))
    n, an = 0, 0.0
    while an < sure_sn:
        i = int(round(an * ORNEK_HIZI))
        if n % 2 == 0:
            _ekle(ses, i, kick)
        else:
            _ekle(ses, i, _hat(rng, 0.10) * 1.2)
        _ekle(ses, i + int(periyot / 2 * ORNEK_HIZI), _hat(rng) * 0.5)
        if n % 4 == 0:
            akor = akorlar[(n // 4) % len(akorlar)]
            for f in akor:
                _ekle(ses, i, _nota(f, periyot * 3.5, sonum_sn=1.5) * 0.06)
        n += 1
        an += periyot
    return ses.astype(np.float32)


def konusma(sure_sn=20.0, tohum=5):
    """Konusma benzeri: duzensiz heceler (3-6 Hz), aralarda duraklar,
    perde + formant benzeri filtreli govde. Ritmi YOK."""
    rng = np.random.default_rng(tohum)
    ses = np.zeros(int(sure_sn * ORNEK_HIZI))
    an = 0.0
    while an < sure_sn:
        cumle_sonu = an + rng.uniform(1.0, 3.0)
        perde = rng.uniform(110, 190)
        while an < min(cumle_sonu, sure_sn):
            hece = rng.uniform(0.09, 0.22)
            t = _zaman(hece)
            zarf = np.sin(np.pi * t / hece) ** 2
            f1, f2 = rng.uniform(300, 800), rng.uniform(1000, 2400)
            govde = (np.sign(np.sin(2 * np.pi * perde * t)) * 0.3
                     * (np.sin(2 * np.pi * f1 * t)
                        + 0.6 * np.sin(2 * np.pi * f2 * t)))
            if rng.random() < 0.25:  # s/ş gibi surtunmeli
                govde = rng.standard_normal(len(t)) * 0.2
            _ekle(ses, int(an * ORNEK_HIZI), govde * zarf * 0.3)
            an += hece + rng.uniform(0.0, 0.08)
        an += rng.uniform(0.25, 0.9)  # cumle arasi durak
    return ses.astype(np.float32)


def mikrofon_gibi(ses, rms=0.01, dip_gurultu=0.0004, tohum=9, sikistir=True):
    """Odadaki uzak-alan ses mikrofonuna benzet: ~120 Hz alti zayiflar,
    tepeler bastirilir, ev duzeyinde seviye + dip gurultusu eklenir."""
    ses = np.asarray(ses, dtype=np.float64)
    # birinci derece yuksek geciren (~120 Hz), frekans uzayinda
    izge = np.fft.rfft(ses)
    f = np.fft.rfftfreq(len(ses), 1.0 / ORNEK_HIZI)
    cikis = np.fft.irfft(izge * (f / np.sqrt(f * f + 120.0 ** 2)), len(ses))
    tepe = np.sqrt(np.mean(cikis ** 2)) + 1e-12
    cikis = cikis / tepe
    if sikistir:
        cikis = np.tanh(cikis / 2.5) * 2.5  # tepeleri yumusak kirp
        cikis /= np.sqrt(np.mean(cikis ** 2)) + 1e-12
    cikis = cikis * rms
    rng = np.random.default_rng(tohum)
    cikis = cikis + rng.standard_normal(len(cikis)) * dip_gurultu
    return cikis.astype(np.float32)


ORNEKLER = {
    "tekno": lambda sure: tekno(128, sure),
    "romantik": lambda sure: romantik(66, sure),
    "pop": lambda sure: pop(100, sure),
    "konusma": konusma,
    "ped": ped,
    "tik": lambda sure: tik_izi(120, sure),
}
