"""Muzik lambasi testleri icin sahte cihazlar (soket duzeyinde). Hicbiri
aga cikmaz; her biri gercek cihazin belgelenen davranisini taklit eder ve
"ampulun su anki durumu"nu tutar — gosteriden sonra eski hale donuldu mu
uctan uca denetlenebilsin."""
import json
import socket

KOPRU = "001788fffe123456"
ANAHTAR = "GIZLI-uygulama-anahtari-0123456789"


# --- WiZ ---------------------------------------------------------------------

class SahteWiz:
    """UDP soketi + ampul. durum: getPilot'un "result"u."""

    def __init__(self, durum=None, setpilot_hatasi=None):
        self.durum = dict(durum or {"state": True, "sceneId": 0, "r": 255,
                                    "g": 100, "b": 0, "c": 0, "w": 0,
                                    "dimming": 70})
        self.setpilot_hatasi = setpilot_hatasi
        self.gonderilen = []       # (mesaj, adres)
        self.kuyruk = []
        self.zamanasimi = None
        self.kapali = False
        self.sagir = 0             # bu kadar datagrami yanitsiz birak
        self.kayip = False         # True: hicbir datagram ampule ulasmaz

    # soket yuzu
    def settimeout(self, sure):
        self.zamanasimi = sure

    def sendto(self, veri, adres):
        mesaj = json.loads(veri.decode("utf-8"))
        self.gonderilen.append((mesaj, adres))
        if self.kayip:
            return
        if self.sagir > 0:
            self.sagir -= 1
            return
        self.kuyruk.append(self._isle(mesaj))

    def recvfrom(self, boyut):
        if self.kuyruk:
            return json.dumps(self.kuyruk.pop(0)).encode("utf-8"), ("x", 1)
        raise socket.timeout()

    def close(self):
        self.kapali = True

    # ampul yuzu
    def _isle(self, mesaj):
        metot, params = mesaj["method"], mesaj.get("params", {})
        if metot == "getPilot":
            return {"method": "getPilot", "env": "pro",
                    "result": dict(self.durum)}
        if metot == "setState":
            self.durum["state"] = bool(params["state"])
            return {"method": metot, "env": "pro", "result": {"success": True}}
        if metot == "setPilot":
            if self.setpilot_hatasi:
                return {"method": metot, "env": "pro",
                        "error": self.setpilot_hatasi}
            if "sceneId" in params:
                for k in ("r", "g", "b", "c", "w", "temp"):
                    self.durum.pop(k, None)
            elif "temp" in params:
                for k in ("r", "g", "b", "c", "w"):
                    self.durum.pop(k, None)
                self.durum["sceneId"] = 0
            elif "r" in params:
                self.durum.pop("temp", None)
                self.durum["sceneId"] = 0
                self.durum.setdefault("c", 0)
                self.durum.setdefault("w", 0)
                if "c" not in params:
                    self.durum["c"] = self.durum["w"] = 0
            self.durum.update(params)
            return {"method": metot, "env": "pro", "result": {"success": True}}
        return {"method": metot, "error": {"code": -32601}}

    def komutlar(self, metot):
        return [m["params"] for m, _ in self.gonderilen if m["method"] == metot]


# --- Yeelight ----------------------------------------------------------------

class SahteYeelight:
    """Ampul + kontrol baglantisi + muzik baglantisi + dinleyici soketi."""

    def __init__(self, durum=None, muzik_baglanir=True):
        self.durum = dict(durum or {"power": "on", "bright": "80",
                                    "color_mode": "2", "ct": "3200",
                                    "rgb": "16711680", "hue": "0",
                                    "sat": "100"})
        self.muzik_baglanir = muzik_baglanir
        self.kontrol_komutlari = []   # (metot, params)
        self.muzik_komutlari = []
        self.kontrol_baglantilari = 0
        self.kontrol_kapanan = 0
        self.muzik_acik = False
        self.muzik_soketi_kapali = False
        self.dinleyici_kapali = False
        self.kontrol_hatalari = []    # sirayla firlatilacak hatalar
        self.muzik_hatasi = None      # sendall'da firlatilir
        self.komut_hatalari = {}      # metot -> RuntimeError metni
        self.yutulan_muzik = False    # True: muzik komutlari ampule islemez

    # ampul
    def _uygula(self, metot, params):
        d = self.durum
        if metot == "set_power":
            d["power"] = params[0]
        elif metot == "set_scene" and d["power"] in ("on", "off"):
            d["power"] = "on"
            tur = params[0]
            if tur == "color":
                d.update(color_mode="1", rgb=str(params[1]),
                         bright=str(params[2]))
            elif tur == "ct":
                d.update(color_mode="2", ct=str(params[1]),
                         bright=str(params[2]))
            elif tur == "hsv":
                d.update(color_mode="3", hue=str(params[1]),
                         sat=str(params[2]), bright=str(params[3]))
        elif d["power"] != "on":
            return  # kapali ampul renk / parlaklik komutunu kabul etmez
        elif metot == "start_cf":
            sure, mod, deger, parlaklik = params[2].split(",")[:4]
            d.update(color_mode="1", rgb=deger, bright=parlaklik)
        elif metot == "set_rgb":
            d.update(color_mode="1", rgb=str(params[0]))
        elif metot == "set_bright":
            d["bright"] = str(params[0])

    # kurucular (lambaya verilir)
    def baglanti_kur(self, adres):
        self.kontrol_baglantilari += 1
        return _Kontrol(self)

    def dinleyici_kur(self, yerel_ip):
        self.dinleyici_ip = yerel_ip
        self.dinleyici_kapali = False
        return _Dinleyici(self)

    @staticmethod
    def yerel_adres(hedef):
        return "127.0.0.9"


class _Kontrol:
    def __init__(self, ampul):
        self._ampul = ampul

    def istek(self, metot, params):
        a = self._ampul
        if a.kontrol_hatalari:
            raise a.kontrol_hatalari.pop(0)
        a.kontrol_komutlari.append((metot, params))
        if metot in a.komut_hatalari:
            raise RuntimeError("yeelight hata: %s" % a.komut_hatalari[metot])
        if metot == "get_prop":
            return {"id": 1, "result": [a.durum.get(ad, "") for ad in params]}
        if metot == "set_music":
            a.muzik_istegi = list(params)
            if params[0] == 0:
                a.muzik_acik = False
            return {"id": 1, "result": ["ok"]}
        a._uygula(metot, params)
        return {"id": 1, "result": ["ok"]}

    def kapat(self):
        self._ampul.kontrol_kapanan += 1


class _Dinleyici:
    def __init__(self, ampul):
        self._ampul = ampul

    def getsockname(self):
        return ("127.0.0.9", 54321)

    def accept(self):
        if not self._ampul.muzik_baglanir:
            raise socket.timeout("ampul baglanmadi")
        self._ampul.muzik_acik = True
        self._ampul.muzik_soketi_kapali = False
        return _MuzikSoketi(self._ampul), ("127.0.0.8", 40000)

    def close(self):
        self._ampul.dinleyici_kapali = True


class _MuzikSoketi:
    def __init__(self, ampul):
        self._ampul = ampul

    def settimeout(self, sure):
        pass

    def sendall(self, veri):
        a = self._ampul
        if a.muzik_hatasi:
            raise a.muzik_hatasi
        for satir in veri.decode("utf-8").split("\r\n"):
            if not satir:
                continue
            mesaj = json.loads(satir)
            a.muzik_komutlari.append((mesaj["method"], mesaj["params"]))
            if not a.yutulan_muzik:
                a._uygula(mesaj["method"], mesaj["params"])

    def close(self):
        self._ampul.muzik_soketi_kapali = True
        self._ampul.muzik_acik = False


# --- Hue ---------------------------------------------------------------------

class SahteKopru:
    """Kopru + tek isik kaynagi. olaylar: baglanti ve istek sirasi."""

    def __init__(self, kaynak=None, ortak_ad=KOPRU):
        self.kaynak = kaynak or {
            "id": "abc", "type": "light",
            "on": {"on": True},
            "dimming": {"brightness": 55.5},
            "color": {"xy": {"x": 0.4, "y": 0.35},
                      "gamut": {"red": {"x": 0.6915, "y": 0.3083},
                                "green": {"x": 0.17, "y": 0.7},
                                "blue": {"x": 0.1532, "y": 0.0475}}},
            "color_temperature": {"mirek": None, "mirek_valid": False},
            "effects": {"status": "no_effect"},
        }
        self.ortak_ad = ortak_ad
        self.olaylar = []
        self.istekler = []         # (yontem, yol, govde)
        self.basliklar = []
        self.zorla = []            # sirayla donulecek durum kodlari
        self.istek_hatalari = []   # sirayla firlatilacak hatalar
        self.baglanti_sayisi = 0
        self.kapanan = 0

    def baglanti_kur(self, adres, baglam):
        self.baglanti_sayisi += 1
        self.adres, self.baglam = adres, baglam
        return _HueBaglanti(self)

    def _isle(self, yontem, govde):
        if self.zorla:
            kod = self.zorla.pop(0)
            if kod != 200:
                return kod, {"errors": [{"description": "hata %d" % kod}]}
        if yontem == "GET":
            return 200, {"errors": [], "data": [self.kaynak]}
        k = self.kaynak
        if "on" in govde:
            k["on"] = dict(govde["on"])
        if "dimming" in govde:
            k["dimming"] = dict(govde["dimming"])
        if "color" in govde:
            k["color"]["xy"] = dict(govde["color"]["xy"])
            k["color_temperature"] = {"mirek": None, "mirek_valid": False}
        if "color_temperature" in govde:
            k["color_temperature"] = {"mirek": govde["color_temperature"]
                                      ["mirek"], "mirek_valid": True}
        if "effects" in govde:
            k["effects"] = {"status": govde["effects"]["effect"]}
        elif "color" in govde or "color_temperature" in govde:
            k["effects"] = {"status": "no_effect"}
        return 200, {"errors": [], "data": [{"rid": k["id"]}]}


class _Yanit:
    def __init__(self, kod, govde):
        self.status = kod
        self._govde = govde

    def read(self):
        return json.dumps(self._govde).encode("utf-8")


class _Sock:
    def __init__(self, ortak_ad):
        self._ad = ortak_ad

    def getpeercert(self):
        return {"subject": ((("commonName", self._ad),),)}


class _HueBaglanti:
    def __init__(self, kopru):
        self._kopru = kopru
        self.sock = None
        self._son = None

    def connect(self):
        self._kopru.olaylar.append("connect")
        self.sock = _Sock(self._kopru.ortak_ad)

    def request(self, yontem, yol, body=None, headers=None):
        k = self._kopru
        if k.istek_hatalari:
            raise k.istek_hatalari.pop(0)
        govde = json.loads(body.decode("utf-8")) if body else None
        k.olaylar.append("request")
        k.istekler.append((yontem, yol, govde))
        k.basliklar.append(dict(headers or {}))
        self._son = k._isle(yontem, govde)

    def getresponse(self):
        return _Yanit(*self._son)

    def close(self):
        self._kopru.kapanan += 1
