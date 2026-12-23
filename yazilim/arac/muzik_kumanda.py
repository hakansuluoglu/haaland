"""Muzik modunun elle kumandasi (dinleyici calisirken, ayni makineden).

    cd yazilim
    .venv/bin/python -m arac.muzik_kumanda durum
    .venv/bin/python -m arac.muzik_kumanda ac            (muzige gore stil)
    .venv/bin/python -m arac.muzik_kumanda ac --stil sakin
    .venv/bin/python -m arac.muzik_kumanda ac --kapalilar-da
    .venv/bin/python -m arac.muzik_kumanda stil enerjik  (ya da: otomatik)
    .venv/bin/python -m arac.muzik_kumanda kapat
    .venv/bin/python -m arac.muzik_kumanda geri-yukle

ac / kapat / stil / durum: dinleyicinin icindeki kumanda sunucusuna
(127.0.0.1:8758, MUZIK_PORT) HTTP istegidir — konusma tanimaya bagli
olmayan durdurma yolu. Mod muzik calarken sesle kapatilamiyorsa: `kapat`.

geri-yukle: dinleyici CALISMIYORKEN lambalar muzik renginde kaldiysa
(cokme, elektrik) diskteki goruntuden eski hallerine dondurur. Lambalara
dogrudan baglanir; dinleyici calisiyorsa gerekmez (kendisi yapar).
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

YAZILIM = Path(__file__).resolve().parent.parent
if str(YAZILIM) not in sys.path:
    sys.path.insert(0, str(YAZILIM))

VARSAYILAN_PORT = 8758  # ses/muzik_modu.py VARSAYILAN_PORT ile ayni
ZAMANASIMI_SN = 5.0


def istek(yontem, yol, govde=None, port=VARSAYILAN_PORT,
          acan=urllib.request.urlopen):
    """(durum kodu, JSON). Dinleyiciye ulasilamazsa OSError."""
    veri = None if govde is None else json.dumps(govde).encode("utf-8")
    if yontem == "POST" and veri is None:
        veri = b"{}"
    talep = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, yol), data=veri, method=yontem,
        headers={"Content-Type": "application/json"})
    try:
        with acan(talep, timeout=ZAMANASIMI_SN) as yanit:
            return yanit.status, json.loads(yanit.read().decode("utf-8"))
    except urllib.error.HTTPError as hata:
        try:
            return hata.code, json.loads(hata.read().decode("utf-8"))
        except ValueError:
            return hata.code, {}


def durum_satirlari(durum):
    satirlar = ["mod: %s" % durum.get("durum", "?")]
    if durum.get("son_neden"):
        satirlar.append("son kapanis nedeni: %s" % durum["son_neden"])
    satirlar.append("stil secimi: %s" % durum.get("stil_secimi", "otomatik"))
    ses = durum.get("ses")
    if ses:
        satirlar.append(
            "ses: rms %s, %s, tempo %s, enerji %s -> analizcinin karari %s"
            % (ses.get("rms"), "SESSIZ" if ses.get("sessiz") else "ses var",
               ses.get("tempo_bpm") or "-", ses.get("enerji"),
               ses.get("stil") or "-"))
    isik = durum.get("isik")
    if isik:
        satirlar.append("isik: stil %s, lambalar %s" % (
            isik.get("stil"), ", ".join(isik.get("lambalar") or []) or "-"))
        for baslik, alan in (("katilmayan", "atlananlar"),
                             ("hata", "hatalar"), ("tani", "tani")):
            for kimlik, bilgi in sorted((isik.get(alan) or {}).items()):
                satirlar.append("  %s %s: %s" % (baslik, kimlik, bilgi))
    return satirlar


def geri_yukle(lamba_kur=None, depo=None):
    """Diskteki goruntuden geri yukler. (donen kimlikler, kalanlar)."""
    from ses import muzik_modu, muzik_sef
    depo = depo or muzik_sef.GoruntuDeposu()
    if not depo.oku():
        depo.sil()
        return [], []
    lambalar = list((lamba_kur or muzik_modu._ev_lambalari)())
    try:
        donen = muzik_sef.yarim_kalani_geri_yukle(lambalar, depo)
    finally:
        for lamba in lambalar:
            try:
                lamba.kapat()
            except Exception:
                pass
    return donen, sorted(depo.oku())


def main(argv=None, cikti=print, acan=urllib.request.urlopen,
         lamba_kur=None, depo=None):
    ayristirici = argparse.ArgumentParser(prog="arac.muzik_kumanda",
                                          description=__doc__.split("\n")[0])
    ayristirici.add_argument("komut", choices=("durum", "ac", "kapat", "stil",
                                               "geri-yukle"))
    ayristirici.add_argument("ad", nargs="?",
                             help="stil: enerjik | sakin | notr | otomatik")
    ayristirici.add_argument("--stil", help="ac ile: baslangic stili")
    ayristirici.add_argument("--kapalilar-da", action="store_true",
                             help="ac ile: kapali lambalar da katilsin")
    ayristirici.add_argument("--port", type=int, default=int(
        os.environ.get("MUZIK_PORT") or VARSAYILAN_PORT))
    secim = ayristirici.parse_args(argv)

    if secim.komut == "geri-yukle":
        donen, kalan = geri_yukle(lamba_kur, depo)
        if not donen and not kalan:
            cikti("Bekleyen goruntu yok: lambalar zaten kendi halinde.")
            return 0
        if donen:
            cikti("Geri yuklendi: %s" % ", ".join(donen))
        if kalan:
            cikti("Geri yuklenemedi (ulasilamadi?): %s — lamba acikken "
                  "yeniden dene" % ", ".join(kalan))
        return 1 if kalan else 0

    if secim.komut == "stil" and not secim.ad:
        cikti("Hangi stil? enerjik | sakin | notr | otomatik")
        return 2
    try:
        if secim.komut == "durum":
            kod, yanit = istek("GET", "/muzik", port=secim.port, acan=acan)
            durum = yanit
        elif secim.komut == "ac":
            govde = {"kapalilari_da": secim.kapalilar_da}
            if secim.stil:
                govde["stil"] = secim.stil
            kod, yanit = istek("POST", "/muzik/ac", govde, secim.port, acan)
            durum = yanit.get("durum")
        elif secim.komut == "kapat":
            kod, yanit = istek("POST", "/muzik/kapat", None, secim.port, acan)
            durum = yanit.get("durum")
        else:
            kod, yanit = istek("POST", "/muzik/stil/" + secim.ad, None,
                               secim.port, acan)
            durum = yanit.get("durum")
    except OSError as hata:
        cikti("Dinleyiciye ulasilamadi (127.0.0.1:%d): %s" % (secim.port,
                                                               hata))
        cikti("Dinleyici calisiyor mu? Calismiyorsa ve lambalar muzik "
              "renginde kaldiysa: python -m arac.muzik_kumanda geri-yukle")
        return 1
    if kod != 200:
        cikti("Olmadi (HTTP %d): %s" % (kod, yanit.get("hata") or yanit))
        return 1
    if yanit.get("cevap"):
        cikti(yanit["cevap"])
    for satir in durum_satirlari(durum or {}):
        cikti(satir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
