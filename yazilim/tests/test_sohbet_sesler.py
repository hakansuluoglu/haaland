import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sohbet import sesler


class SahteTts:
    def __init__(self, patla=False):
        self.soylenenler = []
        self.patla = patla

    def soyle(self, metin):
        if self.patla:
            raise RuntimeError("ag yok")
        self.soylenenler.append(metin)


def test_cal_hazir_cumleyi_soyler():
    tts = SahteTts()
    sesler.SesCalar(tts).cal("selam")
    assert tts.soylenenler == [sesler.CUMLELER["selam"]]


def test_cal_tts_patlarsa_sessizce_gecer(capsys):
    sesler.SesCalar(SahteTts(patla=True)).cal("yorgun")  # istisna FIRLATMAZ
    cikti = capsys.readouterr().out
    assert "yorgun" in cikti                      # hangi hazir ses patladi
    assert sesler.CUMLELER["yorgun"] in cikti     # soylenecek cumle yazdirilir


def test_gerekli_cumleler_tanimli():
    for ad in ("selam", "yorgun", "sinir", "dusme", "veda"):
        assert ad in sesler.CUMLELER
        assert sesler.CUMLELER[ad].strip()
