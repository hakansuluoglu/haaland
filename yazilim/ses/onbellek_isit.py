"""Onay onbellegini SESSIZ isitir: verilen cumlelerin mp3'unu canli
dinleyicinin onay sesiyle uretip ses/onay_onbellek/'e yazar, hicbir sey
CALMAZ. Boylece cumlenin ilk soyleyisinde TTS uretimi (~0,85 sn) beklenmez.

Kullanim (yazilim/ klasorunde):
    .venv/bin/python -m ses.onbellek_isit "Okey" ["baska cumle" ...]

Anahtar canli servisle AYNI olmali (ses/tts.py OnbellekliTts: ses|model +
metin): ses secimi dinleyicinin kendi kurulumundan (_ses_secimi_kur:
SES_TTS_SES > durum klasorundeki ses_secimi.json), model SES_TTS_MODEL'den
(vars. ONAY_MODEL_ID), klasor ONBELLEK_KLASORU. Servisin ortamiyla
calistirilmazsa (orn. baska durum klasoru) baska sesin dosyasi uretilir:
zarari yok, yalniz kullanilmaz. Dosya zaten varsa buluta gidilmez.
Gereken: ELEVENLABS_API_KEY (hic yazdirilmaz). Cikis: 0 tamam, 1 bir cumle
uretilemedi, 2 kullanim, 78 anahtar yok.
"""
import os
import sys

from ses import dinleyici, tts

CIKIS_HATA = 1
CIKIS_KULLANIM = 2


def _calmaz(mp3):
    raise RuntimeError("onbellek isitici ses calmaz")


def _gizle(metin, anahtar):
    return metin.replace(anahtar, "***") if anahtar else metin


def isit(metinler, anahtar, gonderici=None, klasor=None, ortam=None):
    """Her cumleyi onbellege yazar (varsa dokunmaz). Hepsi hazirsa True."""
    secim = dinleyici._ses_secimi_kur(ortam)
    aktif = secim.aktif()
    print("ses: %s" % (aktif.takma_ad if aktif
                       else "%s (SES_TTS_SES)" % secim.kimlik()))
    motor = tts.onbellekli_bulut(anahtar, klasor=klasor, gonderici=gonderici,
                                 calici=_calmaz, ses=secim.kimlik)
    hepsi = True
    for metin in metinler:
        try:
            dosya, yeni = motor.isit(metin)
        except Exception as hata:
            hepsi = False
            print("uretilemedi: %r (%s: %s)" % (
                metin, type(hata).__name__, _gizle(str(hata), anahtar)))
            continue
        print("%s: %r (%s)" % ("uretildi" if yeni else "zaten var",
                               metin, dosya.name))
    return hepsi


def main(argv=None):
    """--help 0, eksik / bilinmeyen arguman 2 doner — ElevenLabs'a
    gitmeden. Dosyasi olmayan her cumle tek ucretli istektir."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m ses.onbellek_isit",
        description="Onay cumlelerinin mp3'unu dinleyicinin onay sesiyle "
                    "uretip ses/onay_onbellek/'e yazar; hicbir sey calmaz. "
                    "Dosyasi olan cumle icin buluta gidilmez. "
                    "ELEVENLABS_API_KEY gerekir; servisin ortamiyla "
                    "calistir (yazilim/README.md, \"Onbellek isitma\").")
    ayirici.add_argument("metinler", nargs="+", metavar="cumle",
                         help="onbellege yazilacak cumle (orn. \"Okey\")")
    try:
        secenek = ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    metinler = [m for m in secenek.metinler if m.strip()]
    if not metinler:
        print("bos cumle — onbellege yazilacak bir sey yok", file=sys.stderr)
        return CIKIS_KULLANIM
    anahtar = os.environ.get("ELEVENLABS_API_KEY")
    if not anahtar:
        print("ELEVENLABS_API_KEY yok — onbellek isitilamadi. Servisin "
              "ortamiyla calistir (komut: yazilim/README.md, "
              "\"Onbellek isitma\").")
        return dinleyici.CIKIS_AYAR_EKSIK
    return 0 if isit(metinler, anahtar) else CIKIS_HATA


if __name__ == "__main__":
    sys.exit(main())
