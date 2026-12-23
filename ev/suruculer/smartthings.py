"""SmartThings surucusu — Samsung klima/TV/soundbar, resmi bulut API.

Tek token tum Samsung cihazlarini surer. TV'nin bilinen siniri: kapaliyken
agdan duser, ac() calismayabilir (bulut kapali TV'ye ulasamaz).

Token bicimi her istekten once denetlenir: gizli.ornek.json'daki aciklama
cumlesi (bosluklu) token sanilip buluta "Bearer ..." diye gitmez.
"""
import json
import urllib.request

from ev.surucu import Surucu, kaydet

TABAN = "https://api.smartthings.com/v1"
ZAMANASIMI_SN = 10.0
SES_ADIMI = 10


def token_gecerli_bicimde(token):
    """Gercek kisisel erisim belirteci bosluksuz, yazdirilabilir ASCII'dir
    (ornek dosyanin aciklama metni degil)."""
    return (isinstance(token, str) and token != "" and token.isascii()
            and token.isprintable() and not any(h.isspace() for h in token))


GECERSIZ_TOKEN = ("ev/gizli.json'daki smartthings_token gecerli bicimde "
                  "degil (ornek dosyanin aciklama metni kalmis olabilir); "
                  "SmartThings kisisel erisim belirtecini yaz")


@kaydet("smartthings")
class SmartthingsSurucu(Surucu):
    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        if not gizli.get("smartthings_token"):
            raise ValueError("ev/gizli.json'da smartthings_token gerekli")

    def _http(self, yontem, yol, govde=None):
        """Tek HTTP istek/yanit. Testler bu metodu sahteler."""
        if not token_gecerli_bicimde(self.gizli["smartthings_token"]):
            raise ValueError(GECERSIZ_TOKEN)      # buluta hic gitmez
        veri = json.dumps(govde).encode("utf-8") if govde else None
        istek = urllib.request.Request(
            TABAN + yol, data=veri, method=yontem,
            headers={"Authorization": "Bearer " +
                     self.gizli["smartthings_token"],
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=ZAMANASIMI_SN) as yanit:
            return json.loads(yanit.read().decode("utf-8") or "{}")

    def _komut(self, capability, command, arguments=None):
        k = {"component": "main", "capability": capability, "command": command}
        if arguments is not None:
            k["arguments"] = arguments
        self._http("POST", "/devices/%s/commands" % self.cihaz["st_id"],
                   {"commands": [k]})

    def ac(self):
        self._komut("switch", "on")

    def kapat(self):
        self._komut("switch", "off")

    def ses(self, deger):
        self._komut("audioVolume", "setVolume",
                    [max(0, min(100, int(deger)))])

    def _ses_oku(self):
        d = self._http("GET", "/devices/%s/status" % self.cihaz["st_id"])
        try:
            return int(d["components"]["main"]["audioVolume"]
                       ["volume"]["value"])
        except (KeyError, TypeError, ValueError) as hata:
            # Varsayim yapmak tehlikeli: ses seviyesi okunamazken "orta nokta"
            # kabul etmek ses_kis()'i SESI YUKSELTEN bir komuta cevirebilir.
            raise RuntimeError("ses seviyesi okunamadi") from hata

    def ses_kis(self):
        self.ses(self._ses_oku() - SES_ADIMI)

    def ses_yukselt(self):
        self.ses(self._ses_oku() + SES_ADIMI)

    def sicaklik_ayarla(self, deger):
        deger = int(deger)
        if not 16 <= deger <= 30:
            raise ValueError("sicaklik 16-30 arasi olmali: %d" % deger)
        self._komut("thermostatCoolingSetpoint", "setCoolingSetpoint", [deger])

    def durum(self):
        d = self._http("GET", "/devices/%s/status" % self.cihaz["st_id"])
        try:
            acik = d["components"]["main"]["switch"]["switch"]["value"] == "on"
        except (KeyError, TypeError):
            acik = False
        return {"acik": acik}

    def saglik(self):
        d = self._http("GET", "/devices/%s/health" % self.cihaz["st_id"])
        if d.get("state") != "ONLINE":
            raise RuntimeError("SmartThings: %s" % d.get("state", "bilinmiyor"))
