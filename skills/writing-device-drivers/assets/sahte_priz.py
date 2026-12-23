#!/usr/bin/env python3
"""sahte_priz: TEMPLATE fake device. The invented plug of ornek_priz.py.

A stand-in for the device, for a rehearsal of the driver behind a trial
server when the real device is not at hand:

    python sahte_priz.py                # a free port; prints the address
    python sahte_priz.py --port 18790   # a port you choose

It listens on 127.0.0.1 ONLY, so nothing else on the network can reach it.
It prints one line per request, so you can see what the driver really
sent. Stop it with Ctrl+C.

Copy it OUTSIDE the checkout (it is not part of a driver contribution) and
rewrite the paths and JSON bodies from your fact sheet. A rehearsal proves
that the driver's real network code, the registry record, the HTTP API and
the panel fit together. It proves nothing about the real device: the fake
is written from the same fact sheet as the driver.

Invented wire format (the one in ornek_priz.py):
  GET  /status          -> {"relay": true, "power_w": 12.5, "led": 40}
  GET  /info            -> {"type": "ornek-priz", "mac": "..."}
  POST /relay  {"on": true}     -> {"ok": true}
  POST /led    {"level": 40}    -> {"ok": true}
  anything else         -> {"error": "text"}

Standard library only.
"""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ADRES = "127.0.0.1"                       # loopback only; do not change
MAC = "00:00:5e:00:53:0a"                 # a documentation MAC

DURUM = {"relay": False, "led": 40}


class Priz(BaseHTTPRequestHandler):
    def _yanit(self, govde):
        veri = json.dumps(govde).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, bicim, *parcalar):
        pass                              # do_* print their own line

    def do_GET(self):
        print("GET  %s" % self.path, flush=True)
        if self.path == "/status":
            self._yanit({"relay": DURUM["relay"],
                         "power_w": 12.5 if DURUM["relay"] else 0.0,
                         "led": DURUM["led"]})
        elif self.path == "/info":
            self._yanit({"type": "ornek-priz", "mac": MAC})
        else:
            self._yanit({"error": "unknown path"})

    def do_POST(self):
        boy = int(self.headers.get("Content-Length") or 0)
        try:
            govde = json.loads(self.rfile.read(boy) or b"{}")
        except ValueError:
            govde = None
        print("POST %s %s" % (self.path, govde), flush=True)
        if not isinstance(govde, dict):
            self._yanit({"error": "bad body"})
        elif self.path == "/relay" and isinstance(govde.get("on"), bool):
            DURUM["relay"] = govde["on"]
            self._yanit({"ok": True})
        elif self.path == "/led" and isinstance(govde.get("level"), int):
            DURUM["led"] = govde["level"]
            self._yanit({"ok": True})
        else:
            self._yanit({"error": "bad request"})


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Fake plug on 127.0.0.1 for rehearsing a driver.")
    ayristirici.add_argument("--port", type=int, default=0,
                             help="port to listen on (default: a free one)")
    args = ayristirici.parse_args(argv)
    sunucu = ThreadingHTTPServer((ADRES, args.port), Priz)
    print("sahte priz: %s:%d  (\"adres\": \"%s\", \"port\": %d)"
          % (ADRES, sunucu.server_address[1], ADRES,
             sunucu.server_address[1]), flush=True)
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sunucu.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
