"""ElevenLabs anahtarini ~/.zshrc'ye yazar — anahtar sohbete/ekrana girmeden.

Kullanim (kendi terminalinde):
    python yazilim/arac/anahtar_ekle.py

Anahtari sorar (yazarken/yapistirirken GORUNMEZ), ElevenLabs'a sorup gecerli
oldugunu dogrular, ~/.zshrc'deki `export ELEVENLABS_API_KEY=...` satirini
degistirir (yoksa ekler). Once yedek alir: ~/.zshrc.yedek-<tarih>.
Standart kutuphane yeter (certifi varsa sertifika icin onu kullanir).
"""
import getpass
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

AD = "ELEVENLABS_API_KEY"
_GECERLI = re.compile(r"^[A-Za-z0-9_\-]{8,}$")


def temizle(ham):
    return ham.strip().strip("\"'").strip()


def gecerli_mi(anahtar):
    return bool(_GECERLI.match(anahtar))


def zshrc_guncelle(metin, ad, deger):
    """`export ad=...` satirini degistirir (yoksa sona ekler); gerisi aynen kalir."""
    yeni_satir = "export %s='%s'" % (ad, deger)
    kalip = re.compile(r"^\s*export\s+%s=" % re.escape(ad))
    satirlar, yazildi = [], False
    for satir in metin.splitlines():
        if kalip.match(satir):
            if not yazildi:
                satirlar.append(yeni_satir)
                yazildi = True
            continue
        satirlar.append(satir)
    if not yazildi:
        satirlar.append(yeni_satir)
    return "\n".join(satirlar) + "\n"


def _tls_baglami():
    # python.org / venv Python'u macOS'ta sistem sertifikalarini bulamayabilir;
    # certifi kuruluysa (requests ile gelir) onun paketini kullan.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _elevenlabs_dogrula(anahtar):
    istek = urllib.request.Request(
        "https://api.elevenlabs.io/v1/user/subscription",
        headers={"xi-api-key": anahtar})
    try:
        with urllib.request.urlopen(istek, timeout=15,
                                    context=_tls_baglami()) as yanit:
            return json.loads(yanit.read().decode("utf-8"))
    except urllib.error.HTTPError as hata:
        raise RuntimeError("ElevenLabs anahtari kabul etmedi (kod %d)" % hata.code)
    except urllib.error.URLError as hata:
        raise RuntimeError("ElevenLabs'a ulasilamadi: %s" % hata.reason)


def _atomik_yaz(dosya, metin):
    hedef = Path(os.path.realpath(dosya))  # sembolik bagsa bagi bozma
    gecici = hedef.with_name(hedef.name + ".gecici")
    fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(metin)
    os.replace(gecici, hedef)


def calistir(zshrc, oku=getpass.getpass, dogrula=_elevenlabs_dogrula):
    zshrc = Path(zshrc)
    anahtar = temizle(oku(
        "Yeni ElevenLabs anahtarini yapistir ve Enter'a bas "
        "(yapistirinca ekranda GORUNMEZ, bu normal): "))
    if not gecerli_mi(anahtar):
        print("Bu bir anahtara benzemiyor (bos, cok kisa ya da icinde bosluk "
              "var). Hicbir sey degistirilmedi; tekrar dene.")
        return 1
    try:
        bilgi = dogrula(anahtar)
    except RuntimeError as hata:
        print("Olmadi: %s. Hicbir sey degistirilmedi." % hata)
        return 1
    eski = zshrc.read_text(encoding="utf-8") if zshrc.exists() else ""
    if eski:
        yedek = zshrc.with_name(zshrc.name + ".yedek-" + time.strftime("%Y%m%d-%H%M%S"))
        fd = os.open(yedek, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(eski)
    _atomik_yaz(zshrc, zshrc_guncelle(eski, AD, anahtar))
    print("Tamam, anahtar kaydedildi: %s" % zshrc)
    print("Hesap: plan=%s, bu ay kullanilan=%s / %s" % (
        bilgi.get("tier"), bilgi.get("character_count"),
        bilgi.get("character_limit")))
    print("Simdi sohbete donup 'ekledim' yaz.")
    return 0


def main(argv=None):
    """Secenek yok. --help 0, bilinmeyen secenek 2 doner — anahtar
    sorulmadan, ElevenLabs'a gidilmeden, ~/.zshrc'ye dokunulmadan."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python yazilim/arac/anahtar_ekle.py",
        description="ElevenLabs anahtarini gizli sorar, ElevenLabs'a "
                    "sorarak dogrular, ~/.zshrc'deki `export %s=...` "
                    "satirini yazar (once yedek alir)." % AD)
    try:
        ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    return calistir(Path.home() / ".zshrc")


if __name__ == "__main__":
    sys.exit(main())
