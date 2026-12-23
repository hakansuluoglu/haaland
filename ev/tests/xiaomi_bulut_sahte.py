"""Sahte Xiaomi bulutu (MIoT ozellik uclari) — test_xiaomi_bulut ve
test_xiaomi_kamera ortak kullanir. Gercek imza/sifreleme parcalariyla
istegi COZER ve dogrular; yanitini ayni anahtarla sifreler."""
import base64
import json
from collections import namedtuple

from ev.arac import xiaomi_token as x

KULLANICI_NO = "6001234567"
SSEC = base64.b64encode(b"0123456789abcdef").decode()
SERVIS_TOKEN = "SERVISTOKEN-gizli-fedcba9876543210"
PASS_TOKEN = "V1:PASSTOKEN-cok-gizli"
DID = "1099887766"
BOLGE = "sg"

Giris = namedtuple("Giris",
                   "kullanici_no ssecurity servis_token ajan pass_token")
GIRIS = Giris(KULLANICI_NO, SSEC, SERVIS_TOKEN, "ajan/1", PASS_TOKEN)
SIRLAR = (SSEC, SERVIS_TOKEN, PASS_TOKEN, KULLANICI_NO, DID)


class SahteBulut:
    """x.Oturum arayuzlu (istek). Kamera ozelliklerini tutar."""

    def __init__(self, servis_token=SERVIS_TOKEN):
        self.servis_token = servis_token
        # 2.1 acik, 2.3 gece gorusu (2 = otomatik), 3.1 gosterge, 5.1 hareket
        self.ozellikler = {(2, 1): True, (2, 3): 2, (3, 1): True,
                           (5, 1): False}
        self.kodlar = {}            # (siid, piid) -> okuma kodu
        self.yazma_kodu = 0
        self.hata = None            # Exception | http kodu | bayt | sozluk
        self.sonuc = None           # verilirse "result" olarak bu doner
        self.istekler = []          # (bolge, yol, veri)
        self.hamlar = []            # istek() argumanlari

    def istek(self, yontem, url, sorgu=None, form=None, basliklar=None,
              cerezler=None, zamanasimi=None):
        x.adres_denetle(url)
        self.hamlar.append({"yontem": yontem, "url": url, "form": form,
                            "basliklar": basliklar, "cerezler": cerezler})
        assert yontem == "POST" and not sorgu
        on_ek, ayrac, yol = url.partition(".api.io.mi.com/app")
        assert ayrac and on_ek.startswith("https://")
        bolge = on_ek[len("https://"):]
        if isinstance(self.hata, Exception):
            raise self.hata
        if isinstance(self.hata, int):
            return x.Yanit(self.hata, {}, b"")
        if isinstance(self.hata, bytes):
            return x.Yanit(200, {}, self.hata)
        if isinstance(self.hata, dict) and self.hata.get("_acik"):
            return x.Yanit(200, {}, json.dumps(
                {k: v for k, v in self.hata.items() if k != "_acik"}
            ).encode())
        assert cerezler["userId"] == KULLANICI_NO
        assert cerezler["yetAnotherServiceToken"] == cerezler["serviceToken"]
        if cerezler["serviceToken"] != self.servis_token:
            return x.Yanit(401, {}, b'{"code":401,"message":"auth err"}')
        assert basliklar["MIOT-ENCRYPT-ALGORITHM"] == "ENCRYPT-RC4"
        assert form["ssecurity"] == SSEC
        imzali = x.imzali_nonce(SSEC, form["_nonce"])
        anahtar = base64.b64decode(imzali)
        assert form["signature"] == x._imza(
            yol, {"data": form["data"], "rc4_hash__": form["rc4_hash__"]},
            imzali)
        veri = json.loads(x.rc4(anahtar, base64.b64decode(form["data"])))
        self.istekler.append((bolge, yol, veri))
        if isinstance(self.hata, dict):
            cevap = self.hata
        else:
            cevap = {"code": 0, "message": "ok",
                     "result": self._sonuc(yol, veri)}
        return x.Yanit(200, {}, base64.b64encode(
            x.rc4(anahtar, json.dumps(cevap).encode())))

    def _sonuc(self, yol, veri):
        if self.sonuc is not None:
            return self.sonuc
        kayitlar = []
        for o in veri["params"]:
            anahtar = (o["siid"], o["piid"])
            kayit = {"did": o["did"], "siid": o["siid"], "piid": o["piid"]}
            if yol == "/miotspec/prop/get":
                kayit["code"] = self.kodlar.get(anahtar, 0)
                if kayit["code"] == 0:
                    kayit["value"] = self.ozellikler[anahtar]
                    kayit["updateTime"] = 1700000000
            elif yol == "/miotspec/prop/set":
                kayit["code"] = self.yazma_kodu
                if self.yazma_kodu in (0, 1):
                    self.ozellikler[anahtar] = o["value"]
            else:
                raise AssertionError("beklenmeyen yol: " + yol)
            kayitlar.append(kayit)
        return kayitlar

    def yollar(self):
        return [yol for _, yol, _ in self.istekler]

    def yazilanlar(self):
        return [(o["siid"], o["piid"], o["value"])
                for _, yol, veri in self.istekler
                if yol == "/miotspec/prop/set" for o in veri["params"]]
