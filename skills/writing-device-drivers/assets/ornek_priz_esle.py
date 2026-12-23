"""ornek_priz_esle: TEMPLATE pairing tool for the ornek_priz template driver.

Copy to ev/arac/<your_name>_esle.py only if the device needs a secret that
has to be fetched from the device or from an account. Run from the
repository root:

    python -m ev.arac.ornek_priz_esle --adres 192.168.1.X --kimlik utu_prizi

What every pairing tool in this repository does, and this one too:
  - tells the human what to do physically, BEFORE it starts waiting;
  - writes the secret to ev/gizli.json (atomic, mode 600) and never prints
    it, not even in an error message;
  - does not write ev/cihazlar.json: it prints a record to paste, so a
    wrong record cannot enter the registry silently;
  - is safe to run again;
  - takes its network function, clock and printer as arguments so the tests
    need no device and no waiting.

Invented pairing step: POST /pair answers {"token": "..."} only while the
button on the plug is held; otherwise {"error": "button not pressed"}.
"""
import argparse
import json
import sys
import time

from ev import arac, kayit
from ev.arac import hue_esle
from ev.suruculer import ornek_priz

SURE_SN = 30
ARALIK_SN = 2
DUGME_YOK = "button not pressed"
KOMUT = arac.komut("ornek_priz_esle")


class DugmeBasilmadi(RuntimeError):
    """Time ran out; the button was never seen pressed."""


def token_adi(kimlik):
    return "ornek_priz_token_%s" % kimlik


def token_iste(adres, port=ornek_priz.PORT, istek=None, bekle=time.sleep,
               saat=time.monotonic, sure_sn=SURE_SN, aralik_sn=ARALIK_SN):
    """Asks the plug for a token until the button is pressed -> token."""
    istek = istek or ornek_priz.http_istek
    bitis = saat() + sure_sn
    while True:
        try:
            return istek(adres, port, "POST", "/pair")["token"]
        except RuntimeError as hata:
            if DUGME_YOK not in str(hata):
                raise
        if saat() >= bitis:
            raise DugmeBasilmadi()
        bekle(aralik_sn)


def taslak(kimlik, adres, port=ornek_priz.PORT):
    """The registry record to paste. `ad` and `oda` are for the human."""
    kayitli = {"ad": "DOLDUR", "takma_adlar": [], "oda": "DOLDUR",
               "tur": "priz", "surucu": "ornek_priz", "adres": adres,
               "token_adi": token_adi(kimlik)}
    if port != ornek_priz.PORT:
        kayitli["port"] = port
    return {kimlik: kayitli}


def _maskele(hata, token):
    metin = str(hata)
    return metin.replace(token, "***") if token else metin


def _ekrana(satir):
    # flush: the "press the button" line must appear before the wait even
    # when the output goes to a pipe (an agent's shell).
    print(satir, flush=True)


def calistir(adres, kimlik, port=ornek_priz.PORT, gizli_dosya=None,
             istek=None, bekle=time.sleep, saat=time.monotonic, yaz=_ekrana):
    """The whole flow; returns the exit code. Never passes the token to
    `yaz`."""
    gizli_dosya = gizli_dosya or kayit.GIZLI_DOSYA
    token = None
    try:
        # A broken secrets file is found BEFORE the human presses anything.
        try:
            hue_esle.gizli_oku(gizli_dosya)
        except ValueError:
            yaz("ev/gizli.json geçerli JSON değil. Önce onu düzeltmek gerek.")
            return 1
        yaz("Şimdi prizin üstündeki düğmeyi basılı tut.")
        yaz("%d saniye bekliyorum..." % SURE_SN)
        try:
            token = token_iste(adres, port, istek, bekle, saat)
        except DugmeBasilmadi:
            yaz("Süre doldu: düğmeye basıldığını görmedim. Yeniden dene:")
            yaz("  %s --adres %s --kimlik %s" % (KOMUT, adres, kimlik))
            return 1
        hue_esle.gizli_yaz(token, gizli_dosya, token_adi(kimlik))
        yaz("Tamam, eşleşti. Token ev/gizli.json dosyasına kaydedildi "
            "(ekrana yazılmaz).")
        yaz("Bu kaydı ev/cihazlar.json dosyasına ekle; \"ad\" ve \"oda\" "
            "alanlarını doldur:")
        yaz(json.dumps(taslak(kimlik, adres, port), indent=2,
                       ensure_ascii=False))
        return 0
    except OSError as hata:
        yaz("Olmadı: prize ya da ev/gizli.json dosyasına ulaşamadım.")
        yaz("Teknik ayrıntı: %s: %s"
            % (type(hata).__name__, _maskele(hata, token)))
        return 1
    except (RuntimeError, KeyError, TypeError) as hata:
        yaz("Olmadı: priz beklenmeyen bir yanıt verdi (%s: %s)"
            % (type(hata).__name__, _maskele(hata, token)))
        return 1


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Örnek priz ile bir kerelik eşleştirme.")
    ayristirici.add_argument("--adres", metavar="IP", required=True,
                             help="prizin adresi")
    ayristirici.add_argument(
        "--kimlik", required=True,
        help="cihazlar.json'daki kimlik (a-z, 0-9, alt çizgi)")
    ayristirici.add_argument("--port", type=int, default=ornek_priz.PORT,
                             help="prizin kapısı (varsayılan %(default)s)")
    args = ayristirici.parse_args(argv)
    return calistir(args.adres, args.kimlik, args.port)


if __name__ == "__main__":
    sys.exit(main())
