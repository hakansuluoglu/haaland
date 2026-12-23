"""Silero VAD sarmalayici: "bu ses parcasinda konusma var mi?" tek sorusu.

Soz kesme (barge-in) ve cumle-bitti algilamanin temeli. Model ~2 MB'lik
silero_vad.onnx; onnxruntime ile kosulur (torch YOK — RPi tasinabilirligi).
Testler gercek modeli degil, ayni cagri sozlesmesine sahip sahteleri kullanir:
model(float32[512]) -> konusma olasiligi.

Model depoda YOK (MIT lisansli, snakers4/silero-vad). Bir kez indirilir
(yazilim/ klasorunden):
    curl -L -o ses/silero_vad.onnx \\
      https://github.com/snakers4/silero-vad/raw/v6.2/src/silero_vad/data/silero_vad.onnx
    shasum -a 256 ses/silero_vad.onnx    # MODEL_SHA256 ile ayni olmali
Model yoksa dinleyici yine calisir: enerji esigine duser, soz kesme kapanir.
"""
from pathlib import Path

import numpy as np

PENCERE = 512   # Silero 16 kHz'de 512 orneklik pencere ister
BAGLAM = 64     # ...ve basina onceki pencerenin son 64 ornegini (v5 modeli)
ESIK = 0.5
MODEL_DOSYASI = Path(__file__).resolve().parent / "silero_vad.onnx"
# Surum sabit: "master" degisir (v6.2 sonrasi baska bir dosya), denenen bu.
MODEL_URL = ("https://github.com/snakers4/silero-vad/raw/v6.2/"
             "src/silero_vad/data/silero_vad.onnx")
MODEL_SHA256 = ("1a153a22f4509e292a94e67d6f9b85e8"
                "deb25b4988682b7e174c65279d8788e3")


class Vad:
    def __init__(self, model, esik=ESIK):
        self._model = model
        self._esik = esik

    def konusma_var_mi(self, parca):
        # Parcayi 512'lik pencerelere boler; pencereden kisa kalinti atlanir.
        for i in range(0, len(parca) - PENCERE + 1, PENCERE):
            if self._model(parca[i:i + PENCERE]) >= self._esik:
                return True
        return False


class SileroOnnxModel:
    """silero_vad.onnx'i onnxruntime ile kosturur; icsel durum (state) tutar."""

    def __init__(self, yol=MODEL_DOSYASI, oturum=None):
        if oturum is None:
            yol = Path(yol)
            if not yol.exists():
                raise RuntimeError(
                    "silero_vad.onnx bulunamadi (%s). Indirmek icin:\n"
                    "  curl -L -o %s \\\n    %s\n"
                    "Dogrulama: shasum -a 256 %s\n    beklenen: %s"
                    % (yol, yol, MODEL_URL, yol, MODEL_SHA256))
            try:
                import onnxruntime
            except ImportError:
                raise RuntimeError(
                    "silero_vad.onnx var ama onnxruntime kurulu degil: "
                    ".venv/bin/pip install onnxruntime") from None
            oturum = onnxruntime.InferenceSession(
                str(yol), providers=["CPUExecutionProvider"])
        self._oturum = oturum
        self.sifirla()

    def sifirla(self):
        self._durum = np.zeros((2, 1, 128), dtype=np.float32)
        self._baglam = np.zeros(BAGLAM, dtype=np.float32)

    def __call__(self, pencere):
        pencere = np.asarray(pencere, dtype=np.float32)
        girdi = np.concatenate([self._baglam, pencere])
        self._baglam = pencere[-BAGLAM:]
        cikti, self._durum = self._oturum.run(None, {
            "input": girdi.reshape(1, -1).astype(np.float32),
            "state": self._durum,
            "sr": np.array(16000, dtype=np.int64),
        })
        return float(cikti[0, 0])


def vad_kur(esik=ESIK):
    return Vad(SileroOnnxModel(), esik=esik)
