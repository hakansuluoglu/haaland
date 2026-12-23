"""Kapsayicida onizlemeyi (ev.panel_demo) disariya acan kucuk TCP aktarici.

ev.panel_demo bilerek YALNIZ 127.0.0.1'i dinler (EV_HOST'a bakmaz). Bir
kapsayicinin 127.0.0.1'ine ise yayinlanan porttan ulasilamaz. Bu betik
komutu (varsayilan: python -m ev.panel_demo) alt surec olarak, baska bir ic
portta (EV_DEMO_PORT) baslatir; kendisi --dinle adresinde dinler ve gelen
her baglantiyi oldugu gibi 127.0.0.1:<ic port>'a aktarir. Onizleme
baglantiyi 127.0.0.1'den gelmis gorur (bilgisayarinda calistirmakla ayni).
Alt surec bitince betik de ayni cikis koduyla biter; TERM/INT alt surece
iletilir (ve boyle istenen durus 0 ile biter).

    python kurulum/docker/aktar.py [--dinle 0.0.0.0:8780] [--ic-port 18780]
                                   [-- komut ...]

Yalniz standart kutuphane. Yalniz onizleme icindir: gercek ev sunucusu
EV_HOST ile kendisi dinler, aktariciya ihtiyac duymaz.
"""
import argparse
import os
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time

VARSAYILAN_DINLE = "0.0.0.0:8780"
VARSAYILAN_IC_PORT = 18780
HAZIR_BEKLEME_SN = 60.0
PARCA = 64 * 1024


def adres_coz(metin):
    """"host:port" -> (host, port); bozuksa ValueError."""
    host, ayrac, port = metin.rpartition(":")
    if not ayrac or not host:
        raise ValueError("adres host:port olmali: %r" % metin)
    port = int(port)
    if not 0 < port < 65536:
        raise ValueError("port 1-65535 olmali: %r" % metin)
    return host, port


def secenekler(argv):
    ayirici = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ayirici.add_argument("--dinle", default=VARSAYILAN_DINLE)
    ayirici.add_argument("--ic-port", type=int, default=VARSAYILAN_IC_PORT)
    ayirici.add_argument("komut", nargs=argparse.REMAINDER)
    s = ayirici.parse_args(argv)
    komut = s.komut[1:] if s.komut[:1] == ["--"] else s.komut
    s.komut = komut or [sys.executable, "-m", "ev.panel_demo"]
    s.dinle = adres_coz(s.dinle)
    return s


def port_acik(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def _pompala(kaynak, hedef):
    """kaynak -> hedef, kaynak kapanana dek; sonra hedefin yazma ucunu kapatir."""
    try:
        while True:
            veri = kaynak.recv(PARCA)
            if not veri:
                break
            hedef.sendall(veri)
    except OSError:
        pass
    finally:
        try:
            hedef.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def cikis_kodu(kod, iletilen):
    """Alt surecin donus kodu -> betigin cikis kodu. Alt surec bizim
    ilettigimiz TERM/INT ile bittiyse istenen durustur (0); baska bir
    sinyalle olduyse kabuk gelenegi 128+n."""
    if kod is not None and kod < 0:
        return 0 if -kod in iletilen else 128 - kod
    return kod


class _Aktarici(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            ic = socket.create_connection(("127.0.0.1", self.server.ic_port),
                                          timeout=10)
        except OSError:
            return
        ic.settimeout(None)
        self.request.settimeout(None)
        geri = threading.Thread(target=_pompala, args=(ic, self.request),
                                daemon=True)
        geri.start()
        _pompala(self.request, ic)
        geri.join()
        ic.close()


class _Sunucu(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv=None):
    s = secenekler(sys.argv[1:] if argv is None else argv)
    ortam = dict(os.environ, EV_DEMO_PORT=str(s.ic_port))
    surec = subprocess.Popen(s.komut, env=ortam)
    iletilen = []

    def durdur(numara, _cerceve):
        if surec.poll() is None:
            iletilen.append(numara)
            surec.send_signal(numara)

    signal.signal(signal.SIGTERM, durdur)
    signal.signal(signal.SIGINT, durdur)

    bitis = time.monotonic() + HAZIR_BEKLEME_SN
    while not port_acik(s.ic_port):
        if surec.poll() is not None:
            return cikis_kodu(surec.returncode, iletilen)
        if time.monotonic() > bitis:
            print("aktar: %d sn icinde 127.0.0.1:%d acilmadi" %
                  (HAZIR_BEKLEME_SN, s.ic_port), file=sys.stderr)
            surec.terminate()
            surec.wait(timeout=10)
            return 1
        time.sleep(0.2)

    sunucu = _Sunucu(s.dinle, _Aktarici)
    sunucu.ic_port = s.ic_port
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    print("aktar: %s:%d -> 127.0.0.1:%d (ustteki adres ic adrestir; tarayicida "
          "kapsayicinin yayinlanan portunu ac, compose ile "
          "http://127.0.0.1:8780)" % (s.dinle[0], s.dinle[1], s.ic_port),
          flush=True)
    try:
        kod = surec.wait()
    finally:
        sunucu.shutdown()
        sunucu.server_close()
    return cikis_kodu(kod, iletilen)


if __name__ == "__main__":
    sys.exit(main())
