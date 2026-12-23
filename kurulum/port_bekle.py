"""Ev sunucusunun portu acilana dek (en cok N saniye) bekler.

haaland-dinleyici.service bunu ExecStartPre olarak kosar: dinleyici, Claude'a
tanitacagi ev aracinin tanimini ACILISTA bir kez ev sunucusundan (GET
/cihazlar) alir; ev sunucusu o an hazir degilse Claude ev araci olmadan
calisir ve dinleyici yeniden baslatilana dek oyle kalir. systemd'nin
`After=` sirasi surecin dogmasini bekler, portun acilmasini degil.

Kullanim:  python port_bekle.py [SANIYE]      (port: EV_PORT, vars. 8757)
           python port_bekle.py --help        (beklemez, baglanmaz)

Cikis kodu HER ZAMAN 0: sure dolsa da dinleyici baslar (ev sunucusu bilerek
kapali olabilir; sohbet onsuz da calisir). Yalniz bilinmeyen bir secenek
(birim vermez) 2 ile reddedilir. Yalniz 127.0.0.1'e baglanmayi
dener, veri yollamaz. Yalniz standart kutuphane.
"""
import os
import socket
import sys
import time

VARSAYILAN_PORT = 8757
VARSAYILAN_SURE_SN = 60.0
ARALIK_SN = 0.5


def port_acik(port, baglan=socket.create_connection):
    try:
        baglan(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def bekle(port, sure_sn, acik_mi=port_acik, saat=time.monotonic,
          uyu=time.sleep):
    """Port acilirsa True; sure dolarsa False."""
    bitis = saat() + sure_sn
    while True:
        if acik_mi(port):
            return True
        if saat() >= bitis:
            return False
        uyu(ARALIK_SN)


def _sayi(metin, varsayilan, tur=float):
    try:
        deger = tur(metin)
    except (TypeError, ValueError):
        return varsayilan
    return deger if deger > 0 else varsayilan


def secenekleri_oku(argv):
    """--help 0, bilinmeyen secenek 2 ile cikar (SystemExit), porta
    dokunmadan. SANIYE sayi degilse varsayilan kullanilir (birim hep "60"
    verir; bozuk deger dinleyiciyi durdurmamali)."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python kurulum/port_bekle.py",
        description="Ev sunucusunun portu (EV_PORT, vars. %d) 127.0.0.1'de "
                    "acilana dek bekler; cikis kodu her zaman 0."
                    % VARSAYILAN_PORT)
    ayirici.add_argument("saniye", nargs="?", metavar="SANIYE",
                         help="en cok bekleme (vars. %g)" % VARSAYILAN_SURE_SN)
    return ayirici.parse_args(argv)


def main(argv=None, ortam=None, yaz=print, **dikisler):
    try:
        secenek = secenekleri_oku(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    ortam = os.environ if ortam is None else ortam
    sure = _sayi(secenek.saniye, VARSAYILAN_SURE_SN)
    port = _sayi(ortam.get("EV_PORT"), VARSAYILAN_PORT, int)
    if bekle(port, sure, **dikisler):
        yaz("ev sunucusu hazir (port %d)" % port)
    else:
        yaz("ev sunucusu %d sn icinde acilmadi (port %d) — dinleyici yine "
            "baslatiliyor; Claude ev araci olmadan calisabilir" % (sure, port))
    return 0


if __name__ == "__main__":
    sys.exit(main())
