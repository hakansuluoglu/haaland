"""Komut satiri araclari: depo kokunden `python -m ev.arac.<ad>`."""
import os
import shlex
import sys


def komut(modul, yorumlayici=None, dizin=None):
    """Araci yeniden calistirma komutu — YALNIZ aracin kendi ekranina
    yazdigi "simdi sunu calistir" ipuclari icin: su an calisan Python +
    `-m ev.arac.<modul>`, kopyalanip ayni yerden calistirilabilsin.

    Python calisma dizininin altindaysa goreli yazilir (ornek: ortam depo
    icinde yazilim/.venv'deyse `yazilim/.venv/bin/python -m
    ev.arac.hue_esle`), degilse tam yol; bilinmiyorsa `python`. Sunucu / surucu mesajlarinda (panele, bildirime
    gidenler) KULLANILMAZ: orada makinenin dosya yolu sizmasin diye duz
    `python -m ev.arac.<modul>` yazilir.

    yorumlayici, dizin: testler icin (varsayilan sys.executable, os.getcwd)
    """
    yorumlayici = sys.executable if yorumlayici is None else yorumlayici
    if not yorumlayici:
        return "python -m ev.arac.%s" % modul
    try:
        goreli = os.path.relpath(yorumlayici, dizin or os.getcwd())
    except (OSError, ValueError):       # silinmis dizin, baska surucu (Windows)
        goreli = None
    if goreli and not goreli.startswith(os.pardir) and not os.path.isabs(
            goreli):
        # tek parca ad ("python") PATH'te aranir: bulundugu dizinden calissin
        yol = goreli if os.sep in goreli else os.curdir + os.sep + goreli
    else:
        yol = yorumlayici
    return "%s -m ev.arac.%s" % (shlex.quote(yol), modul)
