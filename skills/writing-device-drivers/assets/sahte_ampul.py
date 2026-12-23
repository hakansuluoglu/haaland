#!/usr/bin/env python3
"""sahte_ampul: TEMPLATE fake device. The invented UDP bulb of ornek_ampul.py.

A stand-in for the device, for a rehearsal of the driver behind a trial
server when the real device is not at hand:

    python sahte_ampul.py                # a free port; prints the address
    python sahte_ampul.py --port 18791   # a port you choose

It listens on 127.0.0.1 ONLY, so nothing else on the network can reach it.
It prints one line per datagram, so you can see what the driver really
sent. Stop it with Ctrl+C.

Copy it OUTSIDE the checkout (it is not part of a driver contribution) and
rewrite the messages from your fact sheet. A rehearsal proves that the
driver's real network code, the registry record, the HTTP API and the
panel fit together. It proves nothing about the real device: the fake is
written from the same fact sheet as the driver.

Invented wire format (the one in ornek_ampul.py), one JSON datagram each
way:
  {"cmd": "get"}        -> {"on": true, "bri": 40, "ct": 4000, "rgb": null}
  {"cmd": "set", ...}   -> {"ok": true}     ("on", "bri", "ct", "rgb")
  {"cmd": "info"}       -> {"type": "ornek-ampul", "id": "AB12CD"}
  anything else         -> {"error": "text"}

Standard library only.
"""
import argparse
import json
import socket
import sys

ADRES = "127.0.0.1"                       # loopback only; do not change
KIMLIK = "AB12CD"                         # an invented device id

DURUM = {"on": False, "bri": 40, "ct": 4000, "rgb": None}


def _renk_mi(deger):
    return (isinstance(deger, list) and len(deger) == 3
            and all(isinstance(k, int) and 0 <= k <= 255 for k in deger))


def yanitla(mesaj):
    """One request -> the answer; changes DURUM for a valid "set"."""
    if not isinstance(mesaj, dict):
        return {"error": "bad message"}
    if mesaj.get("cmd") == "get":
        return dict(DURUM)
    if mesaj.get("cmd") == "info":
        return {"type": "ornek-ampul", "id": KIMLIK}
    if mesaj.get("cmd") != "set":
        return {"error": "unknown cmd"}
    yeni = {}
    for alan, gecerli in (
            ("on", lambda d: isinstance(d, bool)),
            ("bri", lambda d: isinstance(d, int) and 1 <= d <= 100),
            ("ct", lambda d: isinstance(d, int) and 2700 <= d <= 6500),
            ("rgb", _renk_mi)):
        if alan in mesaj:
            if not gecerli(mesaj[alan]):
                return {"error": "bad value: %s" % alan}
            yeni[alan] = mesaj[alan]
    if "rgb" in yeni:                     # colour mode: no white tone
        yeni["ct"] = None
    elif "ct" in yeni:                    # white mode: no colour
        yeni["rgb"] = None
    DURUM.update(yeni)
    return {"ok": True}


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Fake UDP bulb on 127.0.0.1 for rehearsing a driver.")
    ayristirici.add_argument("--port", type=int, default=0,
                             help="port to listen on (default: a free one)")
    args = ayristirici.parse_args(argv)
    soket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    soket.bind((ADRES, args.port))
    kapi = soket.getsockname()[1]
    print("sahte ampul: %s:%d  (\"adres\": \"%s\", \"port\": %d)"
          % (ADRES, kapi, ADRES, kapi), flush=True)
    try:
        while True:
            veri, kimden = soket.recvfrom(4096)
            try:
                mesaj = json.loads(veri.decode("utf-8"))
            except ValueError:
                mesaj = None
            print("UDP  %s" % (json.dumps(mesaj),), flush=True)
            soket.sendto(json.dumps(yanitla(mesaj)).encode("utf-8"), kimden)
    except KeyboardInterrupt:
        pass
    finally:
        soket.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
