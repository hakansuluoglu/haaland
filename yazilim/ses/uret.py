"""Medya kutuphanesi araci: bir cumleyi ElevenLabs'te mp3'e cevirip dosyaya yazar.

API'nin dondurdugu mp3 siradan bir ses dosyasidir — telefonda, tarayicida,
her yerde calinabilir. Ucret yalniz uretim aninda oder;
dosya sende kaldigi surece tekrar tekrar calmak bedavadir.

Kullanim (ELEVENLABS_API_KEY gerekli):
    .venv/bin/python -m ses.uret "Merhaba, ben Haaland!" medya/merhaba.mp3
"""
import os
import sys
from pathlib import Path

from ses.tts import ElevenLabsTts


def uret_ve_kaydet(metin, dosya, uretici=None):
    """Metni seslendirip dosyaya yazar; yazilan yolu dondurur."""
    if uretici is None:
        uretici = ElevenLabsTts(os.environ["ELEVENLABS_API_KEY"]).uret
    dosya = Path(dosya)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_bytes(uretici(metin))
    return dosya


def main(argv=None):
    """--help 0, eksik / bilinmeyen arguman 2 doner — ElevenLabs'a
    gitmeden. Uretim tek ucretli istektir."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m ses.uret",
        description="Bir cumleyi ElevenLabs ile mp3'e cevirip dosyaya yazar "
                    "(ELEVENLABS_API_KEY gerekir; her uretim ucretli bir "
                    "istektir).")
    ayirici.add_argument("metin", help="seslendirilecek cumle")
    ayirici.add_argument("cikti", help="yazilacak mp3 dosyasi")
    try:
        secenek = ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    if not os.environ.get("ELEVENLABS_API_KEY"):
        print("ELEVENLABS_API_KEY tanimli degil")
        return 1
    yol = uret_ve_kaydet(secenek.metin, secenek.cikti)
    print("yazildi:", yol)
    return 0


if __name__ == "__main__":
    sys.exit(main())
