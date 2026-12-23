import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import vad


class SahteModel:
    """Pencere basina olasilik dondurur; kac kez cagrildigini sayar."""

    def __init__(self, olasiliklar):
        self.olasiliklar = list(olasiliklar)
        self.cagri = 0

    def __call__(self, pencere):
        assert len(pencere) == vad.PENCERE
        self.cagri += 1
        return self.olasiliklar.pop(0)


def test_konusma_penceresi_varsa_true():
    model = SahteModel([0.1, 0.9, 0.1])
    v = vad.Vad(model)
    assert v.konusma_var_mi(np.zeros(vad.PENCERE * 3, dtype=np.float32)) is True


def test_tum_pencereler_sessizse_false():
    model = SahteModel([0.1, 0.2, 0.05])
    v = vad.Vad(model)
    assert v.konusma_var_mi(np.zeros(vad.PENCERE * 3, dtype=np.float32)) is False


def test_pencereden_kisa_kalinti_atlanir():
    # 4000 orneklik parca (0.25 sn) 7 tam pencere + 416 kalinti icerir;
    # kalinti modele GONDERILMEZ (Silero 512 ister).
    model = SahteModel([0.0] * 7)
    v = vad.Vad(model)
    assert v.konusma_var_mi(np.zeros(4000, dtype=np.float32)) is False
    assert model.cagri == 7


def test_esik_ayarlanabilir():
    model = SahteModel([0.4])
    assert vad.Vad(model, esik=0.3).konusma_var_mi(
        np.zeros(vad.PENCERE, dtype=np.float32)) is True


def test_model_dosyasi_yoksa_anlasilir_hata(tmp_path):
    try:
        vad.SileroOnnxModel(tmp_path / "yok.onnx")
        assert False, "RuntimeError beklenirdi"
    except RuntimeError as hata:
        assert "silero" in str(hata).lower()
        assert "curl" in str(hata)  # indirme komutu yol gosterir
        assert vad.MODEL_SHA256 in str(hata)  # dogrulama ozeti de verilir


def test_model_adresi_surume_sabitlenmis():
    # "master" zamanla degisir; ozet (MODEL_SHA256) yalniz sabit surume uyar.
    assert "/raw/master/" not in vad.MODEL_URL
    assert "/raw/v6.2/" in vad.MODEL_URL
    assert len(vad.MODEL_SHA256) == 64


# --- Silero v5 baglami: her pencerenin basina onceki pencerenin son 64
# ornegi eklenmeli; yoksa model net konusmaya bile ~0 olasilik verir
# (canli testte dinleyici sagir kaldi) --------------------------------------

class _SahteOturum:
    def __init__(self):
        self.girdiler = []

    def run(self, _cikti, besleme):
        self.girdiler.append(besleme["input"].copy())
        return np.array([[0.9]], dtype=np.float32), besleme["state"]


def test_silero_modeline_baglam_eklenir():
    oturum = _SahteOturum()
    model = vad.SileroOnnxModel(oturum=oturum)
    bir = np.arange(512, dtype=np.float32)
    iki = np.full(512, 7.0, dtype=np.float32)
    assert model(bir) == pytest.approx(0.9)
    model(iki)
    assert oturum.girdiler[0].shape == (1, vad.BAGLAM + vad.PENCERE)
    assert np.all(oturum.girdiler[0][0, :vad.BAGLAM] == 0)      # ilk pencere: sifir baglam
    assert np.array_equal(oturum.girdiler[1][0, :vad.BAGLAM], bir[-vad.BAGLAM:])
    assert np.array_equal(oturum.girdiler[1][0, vad.BAGLAM:], iki)


def test_silero_sifirla_baglami_da_temizler():
    oturum = _SahteOturum()
    model = vad.SileroOnnxModel(oturum=oturum)
    model(np.ones(512, dtype=np.float32))
    model.sifirla()
    model(np.ones(512, dtype=np.float32))
    assert np.all(oturum.girdiler[1][0, :vad.BAGLAM] == 0)
