"""ornek_priz: TEMPLATE driver. A smart plug with a local HTTP JSON API.

The device is invented, so the wire format below is only a placeholder.
Copy this file to ev/suruculer/<your_name>.py, rename the registered name
and the class, then replace `_istek` and the request shapes with the real
protocol. Keep the structure: one network seam, short timeouts, the address
read on every call, device errors turned into exceptions.

Replace this docstring with what the repository's own drivers carry:
  - the device and the control path (local or cloud, port, protocol);
  - the registry fields the driver reads (below);
  - the source of the protocol facts (official document or project + file),
    and the licence notice if any code was ported;
  - what was tried on real hardware and what was NOT.

Registry record (ev/cihazlar.json):
  adres      IP of the plug (required; makes this a local device)
  port       optional, default 80
  token_adi  optional: name of the key in ev/gizli.json that holds the
             plug's API token. Written by a pairing tool, never by hand.

Invented wire format:
  GET  /status          -> {"relay": true, "power_w": 12.5, "led": 40}
  POST /relay  {"on": true}     -> {"ok": true}
  POST /led    {"level": 40}    -> {"ok": true}
  failure               -> {"error": "text"}
  header "X-Token: <token>" when the record has token_adi
  POST /pair            -> {"token": "..."} while the plug's button is held
  GET  /info            -> {"type": "ornek-priz", "mac": "..."} (no token)
"""
import json
import urllib.request

from ev import isik
from ev.surucu import Surucu, kaydet

PORT = 80
# One request must finish well inside the panel's poll interval (8 s) and
# the server's request timeout (15 s). The health loop calls saglik() for
# every device in turn, so a long timeout here delays every other device.
ZAMANASIMI_SN = 3.0
# Public name used in messages. Never put a file-system path in a message:
# it reaches the panel and the notification channel.
ESLESTIRME_KOMUTU = "python -m ev.arac.ornek_priz_esle"


def _yanit_kontrol(yanit):
    """A device-side error becomes an exception. If it were swallowed, a
    broken plug would look like a plug that is switched off and saglik()
    would never fail."""
    if isinstance(yanit, dict) and "error" in yanit:
        raise RuntimeError("priz hata: %s" % (yanit["error"],))
    return yanit


def http_istek(adres, port, yontem, yol, govde=None, token=None):
    """One HTTP request and its JSON answer. The only function in this
    module that opens a socket; the pairing tool reuses it."""
    basliklar = {"Content-Type": "application/json"}
    if token:
        basliklar["X-Token"] = token
    veri = json.dumps(govde).encode("utf-8") if govde is not None else None
    istek = urllib.request.Request(
        "http://%s:%d%s" % (adres, int(port), yol), data=veri, method=yontem,
        headers=basliklar)
    with urllib.request.urlopen(istek, timeout=ZAMANASIMI_SN) as yanit:
        return _yanit_kontrol(json.loads(yanit.read().decode("utf-8")))


@kaydet("ornek_priz")
class OrnekPrizSurucu(Surucu):
    # Drawing hints for actions that ev/panel_bilgi.py does not know yet.
    # Without this entry `led` would be a free-text box.
    EYLEM_BILGI = {
        "led": {"etiket": "LED parlaklığı", "tip": "aralik", "en_az": 0,
                "en_cok": 100, "birim": "%", "grup": "diger"},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        # No network here: the server builds every driver at start-up and a
        # device that is switched off must not stop the server. Only check
        # what is on disk. ValueError makes the server exit with code 2 and
        # print this one line, so say exactly what the human must do.
        if not cihaz.get("adres"):
            raise ValueError("ornek_priz cihazi icin adres gerekli")
        self._token_adi = cihaz.get("token_adi")
        if self._token_adi and not gizli.get(self._token_adi):
            raise ValueError(
                "ev/gizli.json'da %s yok; once eslestir: %s"
                % (self._token_adi, ESLESTIRME_KOMUTU))

    def _istek(self, yontem, yol, govde=None):
        """The driver's network seam. Tests replace this method.

        The address is read from the record on EVERY call: address repair
        changes self.cihaz["adres"] in place while the server runs.
        """
        token = self.gizli[self._token_adi] if self._token_adi else None
        return http_istek(self.cihaz["adres"], self.cihaz.get("port", PORT),
                          yontem, yol, govde, token)

    # --- actions: every public method is callable over HTTP, by voice and
    # from routines. Helpers must start with an underscore. The first line
    # of the docstring is shown to the voice assistant as the action's
    # description, so state the value format there.

    def ac(self):
        self._istek("POST", "/relay", {"on": True})

    def kapat(self):
        self._istek("POST", "/relay", {"on": False})

    def led(self, deger):
        """Gösterge ışığının parlaklığı: 0-100."""
        # Values arrive as int, float or str (HTTP body, voice, routines).
        self._istek("POST", "/led",
                    {"level": isik.sinirla(deger, 0, 100, "led")})

    def durum(self):
        d = self._istek("GET", "/status")
        # "acik" must be a real bool. Other keys are free: the panel prints
        # numbers, strings and bools it does not know as "Key value" rows
        # and skips None, lists and dicts.
        return {"acik": d.get("relay") is True,
                "guc_w": d.get("power_w"),
                "led": d.get("led")}

    def saglik(self):
        # Must really reach the device and raise when it cannot. No return
        # value. A read-only request is enough.
        self.durum()
