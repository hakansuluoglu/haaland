"""Muzik modu icin HIZLI lamba gondericileri (isik sefinin "lamba" arayuzu).

Neden ayri bir yol (ev/sunucu.py'nin /eylem ucu degil)?
  Suruculer her eylemde yeni baglanti acar: Yeelight'ta yeni TCP + 0.3 sn
  bekleme + set_power + asil komut (kotayi da yer: dakikada 60), Hue'da her
  seferinde yeni TLS el sikismasi. Renk ve parlaklik ayri eylemlerdir (lamba
  basina iki istek), ikisi de kapali lambayi ACAR, her eylem durum
  onbellegini ve saglik takibini tetikler. Bes lamba x saniyede 2-4
  guncelleme = saniyede 10-40 HTTP istegi. Buradaki gondericiler lamba
  basina TEK acik baglanti tutar, renk + parlaklik + gecisi tek mesajda
  yollar ve lambayi kendiliginden acmaz.

Sozlesme (yazilim/ses/muzik_sef.py):
  kimlik, aile, aralik_sn, gecikme_sn, goruntu_al(), baslat(),
  gonder(rgb, parlaklik, gecis_ms), geri_yukle(goruntu), kapat()
goruntu_al()'in dondurdugu sozluk JSON'a yazilabilir ve geri_yukle() onu
YENI kurulmus bir nesnede de (cokme sonrasi) uygulayabilir.

AILE HIZLARI VE DAYANAKLARI (aralik_sn = iki komut arasi en az sure):
  WiZ       0.20 sn (5/sn). Uretici hiz siniri yayimlamiyor; pywizlight
            (Home Assistant'in kutuphanesi) sinir koymuyor. Tutucu secim,
            GERCEK AMPULDE OLCULMEDI. setPilot'ta gecis suresi alani yok:
            yumusatmayi ampulun kendi solma ayari yapar.
  Yeelight  muzik modunda 0.25 sn (4/sn), kota modunda 1.5 sn (40/dk).
            Resmi belge (Yeelight WiFi Light Inter-Operation Spec): baglanti
            basina 60 komut/dk, tum LAN 144 komut/dk, ayni anda en cok 4
            baglanti; `set_music [1, host, port]` ile ampul BIZIM actigimiz
            TCP sunucusuna baglanir ve o baglantida "kota denetlenmez, yanit
            ve bildirim gonderilmez". En kisa "smooth" suresi 30 ms,
            start_cf adimi 50 ms. Muzik baglantisi kurulamazsa (guvenlik
            duvari, eski yazilim) kota moduna dusulur.
  Hue       tek isik 0.34 sn (~3/sn), oda grubu 1.0 sn. Resmi rehber
            (developers.meethue.com, "Hue System Performance"): /lights icin
            saniyede en cok ~10 komut, /groups icin saniyede 1; her komutta
            renk + parlaklik + gecis birlikte gittigi icin payli. Daha hizlisi
            (25-50 Hz) Entertainment API ister: DTLS-PSK (UDP 2100),
            eslesmede `clientkey`, uygulamada "eglence alani" — bu depoda
            YOK (Python standart kitapliginda DTLS yok).
gecikme_sn (komut -> gorunen isik) TAHMINDIR, hicbiri olculmedi.

GERCEK CIHAZDA DENENMEDI — ilk denemede bakilacaklar, sirayla:
  1. WiZ: imzasiz setPilot'u reddeden yeni yazilim (-32602). baslat() bunu
     gorunur bir degisiklik yapmadan sinar; reddederse lamba katilmaz.
  2. Yeelight: muzik baglantisi kuruluyor mu (macOS guvenlik duvari gelen
     baglantiyi engelleyebilir); `start_cf` tek adimlik akisi (renk +
     parlaklik tek komut) beklendigi gibi mi — degilse MUZIK_YEELIGHT_KOMUT=
     ayri (set_rgb + set_bright).
  3. Hue: "dynamics.duration" ve ust uste gelen komutlarda kopru kuyrugu.
  4. Geri yukleme: sahne (WiZ sceneId), renk akisi (Yeelight flowing) ve
     Hue efektleri (mum, somine) tam geri gelmeyebilir.

Bu modul gizli degerleri (Hue anahtari) yalniz calisma aninda ev/kayit.py
uzerinden okur; hicbir yere yazmaz, hata metnine koymaz.
"""
import http.client
import json
import os
import socket
import time

from ev import kayit
from ev.suruculer import hue, wiz, yeelight

# aile -> (aralik_sn, gecikme_sn). yazilim/arac/muzik_prova.py ayni tabloyu
# tasir; bir test ikisinin ayni kaldigini denetler.
AILELER = {
    "wiz": (0.20, 0.06),
    "yeelight": (0.25, 0.10),
    "hue": (0.34, 0.20),
}
YEELIGHT_KOTA_ARALIK_SN = 1.5      # komut basina; 40/dk (sinir 60/dk)
YEELIGHT_KOTA_BUTCE = 45           # 60 sn'de en cok bu kadar; kalani geri
                                   # yukleme icin ayrilir
HUE_GRUP_ARALIK_SN = 1.0
MUZIK_KABUL_SN = 3.0               # ampulun bize baglanmasi icin beklenen sure
WIZ_YANIT_SN = 0.6
WIZ_DENEME = 3
HUE_ZAMANASIMI_SN = 2.0


# --- WiZ ---------------------------------------------------------------------

class WizMuzikLamba:
    aile = "wiz"

    def __init__(self, kimlik, adres, soket_kur=None, port=wiz.PORT):
        self.kimlik = kimlik
        self.aralik_sn, self.gecikme_sn = AILELER["wiz"]
        self._adres = (adres, port)
        self._soket_kur = soket_kur or (lambda: socket.socket(
            socket.AF_INET, socket.SOCK_DGRAM))
        self._soket = None
        self._ham = None
        self.onaysiz = 0     # son onaydan beri yanitsiz kalan komut sayisi

    def _soket_al(self):
        if self._soket is None:
            self._soket = self._soket_kur()
        return self._soket

    def _sor(self, metot, params):
        """Onayli istek: yanit gelene dek birkac kez yollar."""
        s = self._soket_al()
        mesaj = json.dumps({"method": metot, "params": params}).encode("utf-8")
        for _ in range(WIZ_DENEME):
            s.settimeout(WIZ_YANIT_SN)
            s.sendto(mesaj, self._adres)
            for _ in range(40):  # baska komutlarin gec kalan onaylarini atla
                try:
                    veri, _ = s.recvfrom(4096)
                except (socket.timeout, TimeoutError, BlockingIOError):
                    break
                try:
                    yanit = json.loads(veri.decode("utf-8"))
                except ValueError:
                    continue
                if not isinstance(yanit, dict) or yanit.get("method") != metot:
                    continue
                if "error" in yanit:
                    raise RuntimeError("wiz hata: %s" % (yanit["error"],))
                self.onaysiz = 0
                return yanit
        raise OSError("wiz ampul yanit vermedi (%s)" % metot)

    def goruntu_al(self):
        sonuc = self._sor("getPilot", {}).get("result")
        if not isinstance(sonuc, dict):
            raise OSError("wiz: anlasilmayan durum yaniti")
        ham = {k: sonuc[k] for k in ("state", "sceneId", "speed", "temp",
                                     "r", "g", "b", "c", "w", "dimming")
               if k in sonuc}
        self._ham = ham
        return {"acik": bool(sonuc.get("state")),
                "parlaklik": sonuc.get("dimming"), "ham": ham}

    def baslat(self):
        """Ampul setPilot'u kabul ediyor mu? Gorunur bir sey degistirmeden
        (su anki parlakligi yeniden yazarak) sinar; reddederse hata."""
        ham = self._ham or {}
        if ham.get("state") and isinstance(ham.get("dimming"), int):
            self._sor("setPilot", {"state": True,
                                   "dimming": max(wiz.EN_AZ_PARLAKLIK,
                                                  ham["dimming"])})

    def gonder(self, rgb, parlaklik, gecis_ms):
        """Onay beklemeden tek datagram. gecis_ms kullanilamaz (protokolde
        yok); ampul kendi solma hiziyla gecer."""
        s = self._soket_al()
        s.settimeout(0)
        for _ in range(20):  # birikmis onaylari bosalt
            try:
                s.recvfrom(4096)
            except (socket.timeout, TimeoutError, BlockingIOError, OSError):
                break
            self.onaysiz = 0
        mesaj = {"method": "setPilot", "params": {
            "state": True, "r": int(rgb[0]), "g": int(rgb[1]),
            "b": int(rgb[2]),
            "dimming": max(wiz.EN_AZ_PARLAKLIK, min(100, int(parlaklik)))}}
        try:
            s.sendto(json.dumps(mesaj).encode("utf-8"), self._adres)
        except BlockingIOError:
            return  # gonderim kuyrugu dolu: bu kareyi atla
        self.onaysiz += 1

    @staticmethod
    def _geri_params(ham):
        p = {}
        sahne, sicaklik = ham.get("sceneId"), ham.get("temp")
        if isinstance(sahne, int) and sahne > 0:
            p["sceneId"] = sahne
            hiz = ham.get("speed")
            if isinstance(hiz, int) and 10 <= hiz <= 200:
                p["speed"] = hiz
        elif isinstance(sicaklik, int) and sicaklik > 0:
            p["temp"] = sicaklik
        else:
            kanallar = {k: ham[k] for k in ("r", "g", "b", "c", "w")
                        if isinstance(ham.get(k), int)}
            if any(kanallar.values()):
                p.update(kanallar)
        parlaklik = ham.get("dimming")
        if isinstance(parlaklik, int):
            p["dimming"] = max(wiz.EN_AZ_PARLAKLIK, min(100, parlaklik))
        return p

    def geri_yukle(self, goruntu):
        ham = goruntu.get("ham") or {}
        params = self._geri_params(ham)
        if params:
            # Kapaliydiysa da once eski renk yazilir: ampul "son renk"
            # olarak muzik rengini hatirlamasin.
            self._sor("setPilot", dict(state=True, **params))
        if not ham.get("state", goruntu.get("acik")):
            self._sor("setState", {"state": False})

    def kapat(self):
        if self._soket is not None:
            try:
                self._soket.close()
            finally:
                self._soket = None

    def tani(self):
        """Ampul onay vermeyi kestiyse (ulasilamiyor / reddediyor) soyler."""
        return {"onaysiz": self.onaysiz} if self.onaysiz >= 10 else {}


# --- Yeelight ----------------------------------------------------------------

def _yerel_adres(hedef):
    """Bu makinenin, hedefe giden arayuzdeki IP'si. UDP "connect" paket
    gondermez; yalniz yol secimi yapilir."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((hedef, 9))
        return s.getsockname()[0]
    finally:
        s.close()


def _dinleyici_kur(yerel_ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((yerel_ip, 0))
        s.listen(1)
        s.settimeout(MUZIK_KABUL_SN)
    except BaseException:
        s.close()
        raise
    return s


def _tam(deger):
    try:
        return int(deger)
    except (TypeError, ValueError):
        return None


class YeelightMuzikLamba:
    aile = "yeelight"
    OZELLIKLER = list(yeelight.DURUM_OZELLIKLERI)

    def __init__(self, kimlik, adres, baglanti_kur=None, dinleyici_kur=None,
                 yerel_adres=None, bicim="cf", muzik_modu=True,
                 saat=time.monotonic, uyku=time.sleep):
        self.kimlik = kimlik
        self._adres = adres
        self._baglanti_kur = baglanti_kur or yeelight._Baglanti
        self._dinleyici_kur = dinleyici_kur or _dinleyici_kur
        self._yerel_adres = yerel_adres or _yerel_adres
        self._bicim = bicim if bicim in ("cf", "ayri") else "cf"
        self._muzik_istendi = muzik_modu
        self._saat, self._uyku = saat, uyku
        self.gecikme_sn = AILELER["yeelight"][1]
        self.mod = "kota"          # "muzik" | "kota"
        self.muzik_hatasi = None
        self.aralik_sn = self._kota_araligi()
        self._kontrol = None
        self._muzik = None
        self._kimlik_no = 0
        self._kota = []            # kontrol baglantisindaki komut anlari
        self._sus_kadar = 0.0
        self._ham = None

    def _kota_araligi(self):
        return YEELIGHT_KOTA_ARALIK_SN * (2 if self._bicim == "ayri" else 1)

    # --- kontrol baglantisi (kotali, yanitli) ---

    def _kontrol_istek(self, metot, params):
        self._kota.append(self._saat())
        for deneme in (0, 1):
            try:
                if self._kontrol is None:
                    self._kontrol = self._baglanti_kur(self._adres)
                return self._kontrol.istek(metot, params)
            except OSError:
                self._kontrol_kapat()
                if deneme:
                    raise

    def _kontrol_kapat(self):
        if self._kontrol is not None:
            try:
                self._kontrol.kapat()
            except OSError:
                pass
            self._kontrol = None

    def _ham_oku(self):
        yanit = self._kontrol_istek("get_prop", self.OZELLIKLER)
        degerler = list(yanit.get("result") or [])
        degerler += [None] * (len(self.OZELLIKLER) - len(degerler))
        return dict(zip(self.OZELLIKLER, degerler))

    def goruntu_al(self):
        ham = self._ham_oku()
        self._ham = ham
        return {"acik": ham.get("power") == "on",
                "parlaklik": _tam(ham.get("bright")), "ham": ham}

    # --- muzik baglantisi (kotasiz, yanitsiz) ---

    def baslat(self):
        if (self._ham or {}).get("power") != "on":
            # start_cf / set_rgb yalniz acik ampulde kabul edilir
            self._kontrol_istek("set_power", ["on", "smooth", 300])
        if not self._muzik_istendi:
            return
        try:
            self._muzik_ac()
        except (OSError, RuntimeError) as hata:
            # kota modunda devam: yavas ama calisir
            self.muzik_hatasi = "%s: %s" % (type(hata).__name__, hata)

    def _muzik_ac(self):
        ip = self._yerel_adres(self._adres)
        dinleyici = self._dinleyici_kur(ip)
        try:
            port = dinleyici.getsockname()[1]
            self._kontrol_istek("set_music", [1, ip, port])
            try:
                baglanti, _ = dinleyici.accept()
            except OSError:
                try:  # ampul yarim kalmis muzik modunda kalmasin
                    self._kontrol_istek("set_music", [0])
                except (OSError, RuntimeError):
                    pass
                raise
        finally:
            dinleyici.close()
        baglanti.settimeout(1.0)
        self._muzik = baglanti
        self.mod, self.aralik_sn = "muzik", AILELER["yeelight"][0]

    def _muzik_kapat(self):
        if self._muzik is not None:
            try:
                self._muzik.close()
            except OSError:
                pass
            self._muzik = None
        self.mod, self.aralik_sn = "kota", self._kota_araligi()

    def _muzik_yaz(self, komutlar):
        for metot, params in komutlar:
            self._kimlik_no += 1
            satir = json.dumps({"id": self._kimlik_no, "method": metot,
                                "params": params}) + "\r\n"
            self._muzik.sendall(satir.encode("utf-8"))

    def _komutlar(self, rgb, parlaklik, gecis_ms):
        renk = (int(rgb[0]) << 16) | (int(rgb[1]) << 8) | int(rgb[2])
        renk = max(1, renk)
        p = max(1, min(100, int(parlaklik)))
        if self._bicim == "ayri":
            ms = max(30, int(gecis_ms))
            return [("set_rgb", [renk, "smooth", ms]),
                    ("set_bright", [p, "smooth", ms])]
        # Tek adimlik renk akisi: renk + parlaklik + gecis TEK komut;
        # action 1 = akis bitince o durumda kal.
        return [("start_cf", [1, 1, "%d,1,%d,%d"
                              % (max(50, int(gecis_ms)), renk, p)])]

    def gonder(self, rgb, parlaklik, gecis_ms):
        komutlar = self._komutlar(rgb, parlaklik, gecis_ms)
        if self._muzik is not None:
            try:
                self._muzik_yaz(komutlar)
                return
            except OSError as hata:
                self.muzik_hatasi = "%s: %s" % (type(hata).__name__, hata)
                self._muzik_kapat()  # kota modunda surer
                return
        simdi = self._saat()
        if simdi < self._sus_kadar:
            return
        self._kota = [t for t in self._kota if simdi - t < 60.0]
        if len(self._kota) + len(komutlar) > YEELIGHT_KOTA_BUTCE:
            return  # kalan kota geri yukleme icin
        try:
            for metot, params in komutlar:
                self._kontrol_istek(metot, params)
        except RuntimeError as hata:
            if "quota" not in str(hata).lower():
                raise
            self._sus_kadar = simdi + 10.0

    # --- geri yukleme ---

    @staticmethod
    def _geri_komutlari(ham):
        komutlar = []
        parlaklik = _tam(ham.get("bright"))
        parlaklik = None if parlaklik is None else max(1, min(100, parlaklik))
        mod = _tam(ham.get("color_mode"))
        rgb, sicaklik = _tam(ham.get("rgb")), _tam(ham.get("ct"))
        ton, doygunluk = _tam(ham.get("hue")), _tam(ham.get("sat"))
        if parlaklik is not None:
            if mod == 1 and rgb:
                komutlar.append(("set_scene", ["color", rgb, parlaklik]))
            elif mod == 2 and sicaklik:
                komutlar.append(("set_scene", ["ct", sicaklik, parlaklik]))
            elif mod == 3 and ton is not None and doygunluk is not None:
                komutlar.append(("set_scene", ["hsv", ton, doygunluk,
                                               parlaklik]))
            else:
                komutlar.append(("set_bright", [parlaklik, "smooth", 300]))
        if ham.get("power") != "on":
            komutlar.append(("set_power", ["off", "smooth", 300]))
        return komutlar

    @staticmethod
    def _ayni(simdiki, ham):
        if simdiki.get("power") != ham.get("power"):
            return False
        if ham.get("power") != "on":
            return True
        if _tam(simdiki.get("bright")) != _tam(ham.get("bright")):
            return False
        mod = _tam(ham.get("color_mode"))
        if _tam(simdiki.get("color_mode")) != mod:
            return False
        alanlar = {1: ("rgb",), 2: ("ct",), 3: ("hue", "sat")}.get(mod, ())
        return all(_tam(simdiki.get(a)) == _tam(ham.get(a)) for a in alanlar)

    def geri_yukle(self, goruntu):
        ham = goruntu.get("ham") or {}
        komutlar = self._geri_komutlari(ham)
        if self._muzik is not None:
            # Once kotasiz yoldan; sonra baglanti kapanir (ampul muzik
            # modundan cikar) ve sonuc kontrol baglantisindan dogrulanir.
            try:
                self._muzik_yaz(komutlar)
                self._uyku(0.15)
            except OSError:
                pass
            self._muzik_kapat()
            self._uyku(0.2)
            try:
                if self._ayni(self._ham_oku(), ham):
                    return
            except (OSError, RuntimeError):
                pass
        for metot, params in komutlar:
            self._kontrol_istek(metot, params)

    def kapat(self):
        self._muzik_kapat()
        self._kontrol_kapat()

    def tani(self):
        bilgi = {"mod": self.mod}
        if self.muzik_hatasi:
            bilgi["muzik_hatasi"] = self.muzik_hatasi
        return bilgi


# --- Hue ---------------------------------------------------------------------

class HueMuzikLamba:
    aile = "hue"

    def __init__(self, kimlik, adres, anahtar, hue_id, tur="light",
                 kopru_kimligi=None, dogrula=True, baglanti_kur=None,
                 saat=time.monotonic, uyku=time.sleep):
        if tur not in hue.TURLER:
            raise ValueError("hue_tur %r olamaz" % (tur,))
        if not hue._anahtar_gecerli_bicimde(anahtar):
            raise ValueError("Hue anahtari yok ya da gecersiz bicimde; `%s` "
                             "ile esle" % hue.ESLESTIRME_KOMUTU)
        self.kimlik = kimlik
        self.aralik_sn, self.gecikme_sn = AILELER["hue"]
        if tur == "grouped_light":
            self.aralik_sn = HUE_GRUP_ARALIK_SN
        self._adres, self._anahtar = adres, anahtar
        self._yol = hue.kaynak_yolu(tur, hue_id)
        self._kopru_kimligi, self._dogrula = kopru_kimligi, dogrula
        self._baglanti_kur = baglanti_kur or (
            lambda adres, baglam: http.client.HTTPSConnection(
                adres, timeout=HUE_ZAMANASIMI_SN, context=baglam))
        self._saat, self._uyku = saat, uyku
        self._baglanti = None
        self._ucgen = None
        self._xy = {}
        self._ac_gerek = False
        self._sus_kadar = 0.0
        self.mesgul = 0      # koprunun "mesgul" (429/503) dedigi komut sayisi

    def _baglan(self):
        baglanti = self._baglanti_kur(self._adres,
                                      hue.tls_baglami(self._dogrula))
        try:
            baglanti.connect()
            if self._dogrula:
                # Anahtar GONDERILMEDEN once: karsi taraf beklenen kopru mu?
                hue.kopru_kontrol(baglanti.sock.getpeercert(),
                                  self._kopru_kimligi)
        except BaseException:
            baglanti.close()
            raise
        self._baglanti = baglanti

    def _kes(self):
        if self._baglanti is not None:
            try:
                self._baglanti.close()
            except OSError:
                pass
            self._baglanti = None

    def _istek(self, yontem, govde=None):
        """Acik tutulan baglantida tek istek -> (durum kodu, JSON | None).
        Baglanti kopmussa bir kez yeniden kurar."""
        veri = None
        basliklar = {"Accept": "application/json",
                     "hue-application-key": self._anahtar}
        if govde is not None:
            veri = json.dumps(govde).encode("utf-8")
            basliklar["Content-Type"] = "application/json"
        for deneme in (0, 1):
            try:
                if self._baglanti is None:
                    self._baglan()
                self._baglanti.request(yontem, self._yol, body=veri,
                                       headers=basliklar)
                yanit = self._baglanti.getresponse()
                ham = yanit.read()
                break
            except hue.HueHatasi:
                self._kes()
                raise
            except (OSError, http.client.HTTPException):
                self._kes()
                if deneme:
                    raise
        try:
            return yanit.status, json.loads(ham.decode("utf-8"))
        except ValueError:
            return yanit.status, None

    def _hata(self, kod, yanit):
        if kod == 403:
            return hue.HueYetkiHatasi(
                "Hue koprusu anahtari tanimiyor; `%s` ile yeniden esle"
                % hue.ESLESTIRME_KOMUTU)
        return hue.HueHatasi("hue hata (HTTP %d): %s" % (
            kod, hue._hata_metni(yanit, self._anahtar) or "aciklama yok"))

    def goruntu_al(self):
        kod, yanit = self._istek("GET")
        veri = yanit.get("data") if isinstance(yanit, dict) else None
        if kod >= 400 or not veri or not isinstance(veri[0], dict):
            raise self._hata(kod, yanit)
        kaynak = veri[0]
        self._ucgen = hue._ozellik_oku(kaynak)["ucgen"]
        acik = bool((kaynak.get("on") or {}).get("on"))
        parlaklik = (kaynak.get("dimming") or {}).get("brightness")
        ham = {"on": acik, "brightness": parlaklik}
        sicaklik = kaynak.get("color_temperature")
        sicaklik = sicaklik if isinstance(sicaklik, dict) else {}
        mirek = sicaklik.get("mirek")
        if (sicaklik.get("mirek_valid", True)
                and isinstance(mirek, (int, float)) and mirek > 0):
            ham["mirek"] = int(mirek)
        else:
            try:
                xy = kaynak["color"]["xy"]
                ham["xy"] = {"x": float(xy["x"]), "y": float(xy["y"])}
            except (KeyError, TypeError, ValueError):
                pass
        efekt = (kaynak.get("effects") or {}).get("status")
        if isinstance(efekt, str) and efekt != "no_effect":
            ham["efekt"] = efekt
        self._ac_gerek = not acik
        return {"acik": acik,
                "parlaklik": None if parlaklik is None else max(
                    1, min(100, int(round(parlaklik)))),
                "ham": ham}

    def baslat(self):
        if self._baglanti is None:
            self._baglan()

    def gonder(self, rgb, parlaklik, gecis_ms):
        simdi = self._saat()
        if simdi < self._sus_kadar:
            return
        rgb = tuple(int(k) for k in rgb)
        xy = self._xy.get(rgb)
        if xy is None:
            if len(self._xy) > 512:
                self._xy.clear()
            xy = self._xy[rgb] = hue.rgb_xy(rgb[0], rgb[1], rgb[2],
                                            self._ucgen)
        govde = {"dimming": {"brightness": max(1, min(100, int(parlaklik)))},
                 "color": {"xy": {"x": xy[0], "y": xy[1]}},
                 "dynamics": {"duration": max(0, int(gecis_ms))}}
        if self._ac_gerek:
            # yalniz baslangicta kapali olup sahibinin "kapalilar da" dedigi
            # lamba: ilk komut acar. Sonradan kapatilan lamba acilmaz.
            govde["on"] = {"on": True}
        kod, yanit = self._istek("PUT", govde)
        if kod in (429, 503):
            self.mesgul += 1
            self._sus_kadar = simdi + 1.0   # kopru doldu: bir saniye sus
            return
        if kod in (401, 403, 404):
            raise self._hata(kod, yanit)
        if kod < 300:
            self._ac_gerek = False
        # diger hatalar (orn. 207: "isik kapali, komut etkisiz") yutulur

    def _kesin_yaz(self, govde):
        """Geri yukleme istegi: mesgulse bekleyip yeniden dener, hata
        varsa exception."""
        for bekleme in hue.YENIDEN_DENEME_SN + (None,):
            kod, yanit = self._istek("PUT", govde)
            if kod not in (429, 503) or bekleme is None:
                break
            self._uyku(bekleme)
        if kod >= 300:
            raise self._hata(kod, yanit)

    def geri_yukle(self, goruntu):
        ham = goruntu.get("ham") or {}
        acik = bool(ham.get("on", goruntu.get("acik")))
        govde = {"dynamics": {"duration": 400}}
        if isinstance(ham.get("brightness"), (int, float)):
            govde["dimming"] = {"brightness": ham["brightness"]}
        if ham.get("mirek"):
            govde["color_temperature"] = {"mirek": ham["mirek"]}
        elif isinstance(ham.get("xy"), dict):
            govde["color"] = {"xy": ham["xy"]}
        if acik:
            govde["on"] = {"on": True}
            self._kesin_yaz(govde)
        else:
            # Once eski renk (isik gosteriden dolayi acik), sonra kapat:
            # kapali isiga yazilan renk etkisiz kalabiliyor.
            if len(govde) > 1:
                self._kesin_yaz(govde)
            self._kesin_yaz({"on": {"on": False}})
        if acik and ham.get("efekt"):
            try:  # mum / somine gibi efekt: olursa geri gelsin
                self._istek("PUT", {"effects": {"effect": ham["efekt"]}})
            except (OSError, http.client.HTTPException, hue.HueHatasi):
                pass

    def kapat(self):
        self._kes()

    def tani(self):
        return {"mesgul": self.mesgul} if self.mesgul else {}


# --- kayittan kurulum --------------------------------------------------------

def _wiz_kur(kimlik, cihaz, gizli, ortam):
    return WizMuzikLamba(kimlik, cihaz["adres"])


def _yeelight_kur(kimlik, cihaz, gizli, ortam):
    return YeelightMuzikLamba(
        kimlik, cihaz["adres"],
        bicim=ortam.get("MUZIK_YEELIGHT_KOMUT", "cf"),
        muzik_modu=ortam.get("MUZIK_YEELIGHT_MUZIK", "1") != "0")


def _hue_kur(kimlik, cihaz, gizli, ortam):
    if not cihaz.get("hue_id"):
        raise ValueError("hue_id yok")
    anahtar = gizli.get(cihaz.get("anahtar_adi", hue.VARSAYILAN_ANAHTAR_ADI))
    return HueMuzikLamba(
        kimlik, cihaz["adres"], anahtar, cihaz["hue_id"],
        tur=cihaz.get("hue_tur", "light"),
        kopru_kimligi=cihaz.get("kopru_kimligi"),
        dogrula=cihaz.get("tls_dogrulama") is not False)


_KURUCULAR = {"wiz": _wiz_kur, "yeelight": _yeelight_kur, "hue": _hue_kur}


def lambalari_kur(cihazlar=None, gizli=None, ortam=None, atlananlar=None):
    """Kayittaki isiklardan muzik lambalari (kayit sirasiyla). Aga cikmaz.

    Bir lamba muzik moduna hic katilmasin: cihaz kaydina "muzik": false.
    Yalniz bazilari denensin (ilk deneme icin TEK lamba onerilir):
    MUZIK_LAMBALAR=lambader,gece_lambasi
    atlananlar: verilirse {kimlik: neden} ile doldurulur (gizli deger
    icermez)."""
    if cihazlar is None:
        cihazlar, gizli = kayit.yukle()
    gizli = gizli or {}
    ortam = os.environ if ortam is None else ortam
    secilenler = [k.strip() for k in ortam.get("MUZIK_LAMBALAR", "").split(",")
                  if k.strip()]
    lambalar = []
    for kimlik, cihaz in cihazlar.items():
        if cihaz.get("tur") != "isik":
            continue
        neden = None
        kurucu = _KURUCULAR.get(cihaz.get("surucu"))
        if secilenler and kimlik not in secilenler:
            neden = "MUZIK_LAMBALAR'da yok"
        elif cihaz.get("muzik") is False:
            neden = "kayitta muzik: false"
        elif kurucu is None:
            neden = "%s surucusunun hizli yolu yok" % cihaz.get("surucu")
        elif not cihaz.get("adres"):
            neden = "adres yok"
        else:
            try:
                lambalar.append(kurucu(kimlik, cihaz, gizli, ortam))
            except ValueError as hata:
                neden = str(hata)
        if neden is not None and atlananlar is not None:
            atlananlar[kimlik] = neden
    return lambalar
