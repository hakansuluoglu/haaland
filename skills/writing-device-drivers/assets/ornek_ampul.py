"""ornek_ampul: TEMPLATE driver. A colour bulb with a local UDP JSON API.

The device is invented, so the wire format below is only a placeholder.
Copy this file to ev/suruculer/<your_name>.py, rename the registered name
and the class, then replace `_gonder` and the message shapes with the real
protocol. Keep the structure: one network seam, a short timeout, address
and port read on every call, device errors turned into exceptions, and the
light contract of ev/isik.py.

Replace this docstring with what the repository's own drivers carry:
  - the device and the control path (local or cloud, port, protocol);
  - the registry fields the driver reads (below);
  - the source of the protocol facts (official document, project + file, or
    "description supplied by the owner"), and the licence notice if any
    code was ported;
  - what was tried on real hardware and what was NOT.

Registry record (ev/cihazlar.json):
  adres      IP of the bulb (required; makes this a local device)
  port       optional, default 30977

Invented wire format: one JSON datagram each way.
  {"cmd": "get"}        -> {"on": true, "bri": 40, "ct": 4000, "rgb": null}
                           ("rgb": [255, 136, 0] and "ct": null in colour
                           mode)
  {"cmd": "set", "on": true}                    -> {"ok": true}
  {"cmd": "set", "on": true, "bri": 40}         -> {"ok": true}
  {"cmd": "set", "on": true, "ct": 3000}        -> {"ok": true}
  {"cmd": "set", "on": true, "rgb": [255, 136, 0]} -> {"ok": true}
  {"cmd": "info"}       -> {"type": "ornek-ampul", "id": "AB12CD"}
  failure               -> {"error": "text"}
"""
import json
import socket

from ev import isik
from ev.surucu import Surucu, kaydet

PORT = 30977
# One exchange must finish well inside the panel's poll interval (8 s). The
# health loop calls saglik() for every device in turn, so a long timeout
# here delays every other device. UDP has no connection: a bulb that is
# unplugged simply never answers, and this timeout is the whole wait.
ZAMANASIMI_SN = 2.0
EN_AZ_PARLAKLIK = 1                 # the device's own floor; WiZ has 10
KELVIN_ARALIGI = (2700, 6500)


def _yanit_kontrol(yanit):
    """A device-side error becomes an exception. If it were swallowed, a
    broken bulb would look like one that is off and saglik() would never
    fail."""
    if isinstance(yanit, dict) and "error" in yanit:
        raise RuntimeError("ampul hata: %s" % (yanit["error"],))
    return yanit


@kaydet("ornek_ampul")
class OrnekAmpulSurucu(Surucu):
    # The light actions are standard names, so the panel already knows how
    # to draw them. Only the device's real ranges are reported here.
    EYLEM_BILGI = {
        "parlaklik": {"en_az": EN_AZ_PARLAKLIK},
        "renk_sicakligi": {"en_az": KELVIN_ARALIGI[0],
                           "en_cok": KELVIN_ARALIGI[1]},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        # No network here. ValueError makes the server exit with code 2 and
        # print this one line.
        if not cihaz.get("adres"):
            raise ValueError("ornek_ampul cihazi icin adres gerekli")

    def _gonder(self, mesaj):
        """The driver's network seam: one datagram out, one back. Tests
        replace this method.

        Address and port are read from the record on EVERY call: address
        repair changes self.cihaz["adres"] in place while the server runs.
        connect() on a UDP socket sends nothing; it makes the socket accept
        answers from that address only.
        """
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.settimeout(ZAMANASIMI_SN)
            s.connect((self.cihaz["adres"],
                       int(self.cihaz.get("port", PORT))))
            s.send(json.dumps(mesaj).encode("utf-8"))
            veri = s.recv(4096)
        finally:
            s.close()
        return _yanit_kontrol(json.loads(veri.decode("utf-8")))

    def _ayarla(self, **alanlar):
        # Every setting goes with "on": true, so one datagram both switches
        # a dark bulb on and sets it (the light contract asks for that).
        self._gonder(dict({"cmd": "set", "on": True}, **alanlar))

    # --- actions: every public method is callable over HTTP, by voice and
    # from routines. Helpers start with an underscore. The first docstring
    # line is what the voice assistant reads about the action.

    def ac(self):
        self._gonder({"cmd": "set", "on": True})

    def kapat(self):
        self._gonder({"cmd": "set", "on": False})

    def parlaklik(self, deger):
        """Parlaklığı ayarlar (1-100); kapalıysa açar."""
        # Values arrive as int, float or str (HTTP body, voice, routines).
        self._ayarla(bri=isik.sinirla(deger, EN_AZ_PARLAKLIK, 100,
                                      "parlaklik"))

    def parlaklik_kis(self):
        """Parlaklığı bir adım (20 puan) kısar; kapalı ışığa dokunmaz."""
        isik.adim_at(self, -1, EN_AZ_PARLAKLIK)

    def parlaklik_yukselt(self):
        """Parlaklığı bir adım (20 puan) yükseltir; kapalı ışığı yalnız açar."""
        isik.adim_at(self, +1, EN_AZ_PARLAKLIK)

    def renk_sicakligi(self, deger):
        """Beyazın tonunu ayarlar: Kelvin, 2700 (sıcak) - 6500 (soğuk). Kapalıysa açar."""
        self._ayarla(ct=isik.sinirla(deger, KELVIN_ARALIGI[0],
                                     KELVIN_ARALIGI[1], "renk sicakligi"))

    # A driver whose EVERY device is white-only: delete this method. The
    # panel then draws no colour control and a spoken colour command is
    # answered with "<name> bunu yapamıyor" (cannot do that). When colour
    # depends on the model or is only known at run time, keep the method
    # and raise isik.DesteklenmiyorHatasi for the white ones, as
    # ev/suruculer/wiz.py does.
    def renk(self, deger):
        """Rengi ayarlar: "#rrggbb" (yalnız ton; parlaklık ayrı). Kapalıysa açar."""
        self._ayarla(rgb=list(isik.renk_coz(deger)))

    def durum(self):
        d = self._gonder({"cmd": "get"})
        # Of renk and renk_sicakligi, the one not in effect is None.
        renk = None
        try:
            renk = isik.hex_yaz(*isik.ton(tuple(d["rgb"])))
        except (KeyError, TypeError, ValueError):
            pass                    # white mode, or an answer without rgb
        kelvin = d.get("ct")
        if renk or not isinstance(kelvin, (int, float)) or kelvin <= 0:
            kelvin = None
        return {"acik": d.get("on") is True,
                "parlaklik": d.get("bri"),
                "renk": renk,
                "renk_sicakligi": int(kelvin) if kelvin else None}

    def saglik(self):
        # Must really reach the device and raise when it cannot. A read is
        # enough. An unplugged bulb gives TimeoutError after ZAMANASIMI_SN.
        self.durum()
