"""Onceden kayitli hazir cumleler — internet yokken de calisan tepkiler.

OnbellekliTts sayesinde her cumle ILK soyleyiste ElevenLabs'tan uretilip
diske yazilir; sonraki soyleyisler (internet olmasa bile) diskten calinir.
`python -m sohbet.sesler` onbellegi onceden isitir. Bulut hic yoksa yerel
TTS'e (macOS say / dusuk kalite) dusulur; o da yoksa yalniz yazdirilir.
"""
CUMLELER = {
    "selam": "Efendim?",
    "yorgun": "Of, beynim şu an çok yorgun. Birazdan tekrar sor.",
    "sinir": "Bugün çok konuştuk, biraz dinleneyim. Yarın devam edelim mi?",
    "dusme": "Kulaklığım koptu, kendi kulaklarıma geçtim.",
    "veda": "Görüşürüz, ben buradayım.",
}


class SesCalar:
    def __init__(self, tts):
        self._tts = tts

    def cal(self, ad):
        cumle = CUMLELER[ad]
        try:
            self._tts.soyle(cumle)
        except Exception as hata:
            # Hazir sesler hicbir kosulda dongulari oldurmez.
            print("hazir ses calinamadi (%s): %s — soylenecekti: %s"
                  % (ad, hata, cumle))


def _onbellegi_isit():
    from ses import tts
    motor = tts.tts_kur("bulut")  # ELEVENLABS_API_KEY gerekli
    for ad, cumle in CUMLELER.items():
        print("uretiliyor:", ad)
        motor.soyle(cumle)
    print("hazir sesler onbellekte:", tts.ONBELLEK_KLASORU)


def main(argv=None):
    """`python -m sohbet.sesler`: hazir cumleleri ElevenLabs'tan uretip
    onbellege yazar (UCRETLI istek). --help 0, bilinmeyen secenek 2 doner;
    ikisi de buluta gitmeden."""
    import argparse
    import sys
    ayirici = argparse.ArgumentParser(
        prog="python -m sohbet.sesler",
        description="Hazir cumleleri (%s) ElevenLabs ile uretip diske "
                    "yazar; sonra internetsiz de calinirlar. "
                    "ELEVENLABS_API_KEY gerekir; her cumle ucretli bir "
                    "istektir." % ", ".join(CUMLELER))
    try:
        ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    _onbellegi_isit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
