"""Sahte Home Connect cihazi — 127.0.0.1'de TLS-PSK + websocket sunucusu.

test_hc_yerel_oturum.py ve test_kahve_dokum.py ortak kullanir. Gercek
hicbir cihaza baglanilmaz.

Davranis gercek makineden / kaynaklardan:
  * TLS 1.2, yalniz PSK, kimlik ipucu "HCCOM_Local_App" (bir Linux makineden
    elle yapilan yoklama: ECDHE-PSK-CHACHA20-POLY1305, istemci kimligi None).
  * Origin basligi tasiyan yukseltmeye CEVAP VERMEZ (WebSocket++/0.8.2,
    hcpy issue #283) — `origin_reddet` (vars. acik).
  * Ilk mesaj gercek makinedekinin bicimi (protokol surumu 2):
    {"sID":..,"msgID":..,"resource":"/ei/initialValues","version":2,
     "action":"POST","data":[{"edMsgID":..}]} — her baglantida yeni sID ve
    edMsgID.
  * Isteklere RESPONSE (ayni sID/msgID/resource/version), istenirse hata
    koduyla ("code") ya da hic cevapsiz.

Istemcinin yolladigi her mesaj `gelenler`e (baglanti_no, mesaj) olarak
yazilir; testler "cihaza ne gitti" sorusunu buradan cevaplar.

Senaryo adimlari (el sikisma bittikten sonra, baglanti numarasina gore):
  ("bildir", kaynak, veri)     NOTIFY yolla
  ("ham", metin)               metni oldugu gibi yolla (bozuk JSON vb.)
  ("parcali", metin)           metni iki parcada, araya ping koyarak yolla
  ("ping", veri)               cihazdan ping (pong `pong_verileri`ne)
  ("bekle", sn)                bu surece gelenlere cevap vererek bekle
  ("istek_bekle", kaynak)      o GET gelene dek bekle, ona CEVAP VERME
  ("kopar",)                   TCP'yi kapatma cercevesi olmadan kes
  ("kapat", kod)               kapatma cercevesi yolla
"""
import base64
import json
import socket
import ssl
import struct
import threading
import time

from ev.homeconnect_yerel import websoket as ws_

ANAHTAR = bytes(range(1, 33))           # 32 bayt SAHTE anahtar
ANAHTAR_B64 = base64.urlsafe_b64encode(ANAHTAR).decode().rstrip("=")
YANLIS_ANAHTAR = bytes(range(101, 133))
ILK_SID = 1700000001
ILK_ED_MSG_ID = 4100000001
ILK_CIHAZ_MSG_ID = 3700000001
SERI = "713000000000000001"
MAC = "AA-BB-CC-DD-EE-FF"
SHIP_SKI = "ABCDEF0123456789ABCDEF0123456789ABCDEF01"

SERVISLER = [{"service": "ci", "version": 3}, {"service": "ei", "version": 2},
             {"service": "iz", "version": 1}, {"service": "ni", "version": 1},
             {"service": "ro", "version": 1}]
BILGI = {"deviceID": SERI, "eNumber": "ORNEK01/01", "brand": "ORNEK",
         "vib": "ORNEK01", "mac": MAC, "haVersion": "12.0",
         "swVersion": "3.11.7.1", "hwVersion": "2.0.0.0",
         "deviceType": "CoffeeMaker", "deviceInfo": "", "customerIndex": "01",
         "serialNumber": SERI, "fdString": "0001", "shipSki": SHIP_SKI}
# Profil fiksturundeki (veri/homeconnect/ORNEK01_*) UID'ler: OperationState
# 552, PowerState 539,
# ChildLock 524, LastSelectedBeverage 4128, SelectedProgram 257,
# ProcessPhase 4096, BeverageCounterCoffee 4099.
DEGERLER = [{"uid": 552, "value": 1}, {"uid": 539, "value": 2},
            {"uid": 524, "value": False}, {"uid": 4128, "value": 8211},
            {"uid": 257, "value": 0}, {"uid": 4096, "value": 0},
            {"uid": 4099, "value": 1234}, {"uid": 60000, "value": 7}]
ACIKLAMA = [{"uid": 539, "parentUID": 258, "available": True,
             "access": "READWRITE"},
            {"uid": 524, "parentUID": 258, "available": True,
             "access": "READWRITE"}]


def bekle_kosul(kosul, sure=5.0, adim=0.01):
    son = time.monotonic() + sure
    while time.monotonic() < son:
        if kosul():
            return True
        time.sleep(adim)
    return kosul()


class _Baglanti:
    def __init__(self, makine, sok, no):
        self.makine, self.sok, self.no = makine, sok, no
        self.tampon = bytearray()
        self.sid = ILK_SID + 1000 * no
        self.ed = ILK_ED_MSG_ID + 1000 * no
        self.cihaz_msg = ILK_CIHAZ_MSG_ID + 1000 * no
        self.parca = []

    def zamanlilari_yolla(self):
        """Makinenin zamani gelen olaylari (SahteKahveMakinesi): bildirimleri
        bu baglantidan yollar; ("kopar",) baglantiyi keser."""
        for adim in self.makine.zamani_gelenler():
            if adim[0] == "bildir":
                self.bildir(adim[1], adim[2])
            elif adim[0] == "kopar":
                self.kopar()

    def kopar(self):
        try:
            self.sok.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sok.close()
        raise ConnectionError("koparildi")

    # -- yazma --
    def cerceve(self, op, veri=b"", fin=True):
        self.sok.sendall(ws_.cerceve_yap(op, veri, maske=None, fin=fin))

    def metin(self, metin):
        self.cerceve(ws_.OP_METIN, metin.encode("utf-8"))

    def mesaj(self, mesaj):
        self.metin(json.dumps(mesaj, separators=(",", ":")))

    def yanit(self, istek, veri=None, kod=None):
        mesaj = {"sID": istek["sID"], "msgID": istek["msgID"],
                 "resource": istek["resource"], "version": istek["version"],
                 "action": "RESPONSE"}
        if kod is not None:
            mesaj["code"] = kod
        elif veri is not None:
            mesaj["data"] = veri
        self.mesaj(mesaj)

    def bildir(self, kaynak, veri):
        self.cihaz_msg += 1
        self.mesaj({"sID": self.sid, "msgID": self.cihaz_msg,
                    "resource": kaynak, "version": 1, "action": "NOTIFY",
                    "data": veri})

    # -- okuma --
    def _oku(self, son_an):
        kalan = son_an - time.monotonic()
        if kalan <= 0:
            return False
        self.sok.settimeout(min(kalan, 0.05))
        try:
            parca = self.sok.recv(65536)
        except (socket.timeout, ssl.SSLWantReadError):
            return True
        if not parca:
            raise ConnectionError("istemci kapatti")
        self.tampon += parca
        return True

    def cerceveler(self):
        while True:
            sonuc = ws_.cerceve_coz(self.tampon, maskeli_olmali=True)
            if sonuc is None:
                return
            fin, op, veri, tuketilen = sonuc
            del self.tampon[:tuketilen]
            yield fin, op, veri

    def servis(self, sure, dur=None, bitis=None):
        """`sure` boyunca gelenleri isler. dur(mesaj) True donerse o mesaj
        ISLENMEDEN (cevapsiz) doner -> mesaj; bitis() her mesajdan sonra
        True donerse hemen doner; yoksa None."""
        son_an = time.monotonic() + sure
        while not self.makine.durdu:
            for fin, op, veri in self.cerceveler():
                if op == ws_.OP_PING:
                    self.makine.istemci_pingleri += 1
                    if not self.makine.pong_verme:
                        self.cerceve(ws_.OP_PONG, veri)
                elif op == ws_.OP_PONG:
                    self.makine.pong_verileri.append(veri)
                elif op == ws_.OP_KAPAT:
                    try:
                        self.cerceve(ws_.OP_KAPAT, veri[:2])
                    except OSError:
                        pass
                    raise ConnectionError("istemci kapatti")
                else:
                    self.parca.append(veri)
                    if not fin:
                        continue
                    metin = b"".join(self.parca).decode("utf-8")
                    self.parca = []
                    mesaj = json.loads(metin)
                    with self.makine.kilit:
                        self.makine.gelenler.append((self.no, mesaj))
                    if dur is not None and dur(mesaj):
                        return mesaj
                    self.isle(mesaj)
                    if bitis is not None and bitis():
                        return None
            self.zamanlilari_yolla()
            if not self._oku(son_an):
                return None
        return None

    def isle(self, istek):
        m = self.makine
        kaynak, eylem = istek.get("resource"), istek.get("action")
        if eylem in ("RESPONSE", "NOTIFY"):
            return
        for bildirim in m.cevap_oncesi.get(kaynak, []):
            self.bildir(*bildirim)
        if kaynak in m.cevapsiz:
            return
        if kaynak in m.hata_kodlari:
            self.yanit(istek, kod=m.hata_kodlari[kaynak])
        elif eylem == "POST" and m.yazma_isle(self, istek):
            pass
        elif kaynak in m.ham_cevaplar:
            self.metin(m.ham_cevaplar[kaynak](istek))
        elif kaynak == "/ci/services":
            self.yanit(istek, m.servisler)
        elif kaynak in ("/iz/info", "/ci/info"):
            self.yanit(istek, [dict(m.bilgi)])
        elif kaynak == "/ci/authentication":
            self.yanit(istek, [{"response": "Y2V2YXA"}])
        elif kaynak == "/ro/allMandatoryValues":
            self.yanit(istek, m.mevcut_degerler())
        elif kaynak == "/ro/allDescriptionChanges":
            self.yanit(istek, m.mevcut_aciklama())
        else:
            self.yanit(istek, kod=404)
        if kaynak == "/ro/allDescriptionChanges":
            m.el_sikisma_bitti(self.no)


class SahteMakine:
    def __init__(self, anahtar=ANAHTAR, ei_surum=2, servisler=None,
                 degerler=None, aciklama=None, bilgi=None, senaryolar=None,
                 origin_reddet=True, yukseltme_yok=False, ilk_mesaj_yok=False,
                 pong_verme=False, hata_kodlari=None, ham_cevaplar=None,
                 cevapsiz=(), cevap_oncesi=None):
        self.anahtar = anahtar
        self.ei_surum = ei_surum
        self.servisler = SERVISLER if servisler is None else servisler
        self.degerler = DEGERLER if degerler is None else degerler
        self.aciklama = ACIKLAMA if aciklama is None else aciklama
        self.bilgi = BILGI if bilgi is None else bilgi
        self.senaryolar = senaryolar or {}
        self.origin_reddet = origin_reddet
        self.yukseltme_yok = yukseltme_yok
        self.ilk_mesaj_yok = ilk_mesaj_yok
        self.pong_verme = pong_verme
        self.hata_kodlari = hata_kodlari or {}
        self.ham_cevaplar = ham_cevaplar or {}
        self.cevapsiz = set(cevapsiz)
        self.cevap_oncesi = cevap_oncesi or {}

        self.kilit = threading.Lock()
        self.gelenler = []
        self.istek_basliklari = []
        self.psk_kimlikleri = []
        self.pong_verileri = []
        self.istemci_pingleri = 0
        self.tcp_sayisi = 0
        self.tls_sayisi = 0
        self.bitenler = []
        self.durdu = False
        self._soketler = []

        self._baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self._baglam.maximum_version = ssl.TLSVersion.TLSv1_2
        self._baglam.set_ciphers("PSK")
        self._baglam.set_psk_server_callback(self._psk,
                                             identity_hint=ws_.PSK_IPUCU)
        self._dinle = socket.create_server(("127.0.0.1", 0))
        self.port = self._dinle.getsockname()[1]
        self._is = threading.Thread(target=self._kabul, daemon=True)
        self._is.start()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.kapat()

    def _psk(self, kimlik):
        self.psk_kimlikleri.append(kimlik)
        return self.anahtar

    # -- SahteKahveMakinesi'nin ezdigi kancalar --

    def yazma_isle(self, baglanti, istek):
        """POST istegi: True -> cevaplandi. Temel sahte cihaz yazma bilmez
        (404)."""
        return False

    def mevcut_degerler(self):
        return self.degerler

    def mevcut_aciklama(self):
        return self.aciklama

    def zamani_gelenler(self):
        return []

    def el_sikisma_bitti(self, no):
        with self.kilit:
            self.bitenler.append(no)

    def mesajlar(self, no=None):
        with self.kilit:
            return [m for n, m in self.gelenler if no is None or n == no]

    def kapat(self):
        self.durdu = True
        try:
            self._dinle.close()
        except OSError:
            pass
        for sok in list(self._soketler):
            try:
                sok.close()
            except OSError:
                pass

    def _kabul(self):
        no = 0
        while not self.durdu:
            try:
                sok, _ = self._dinle.accept()
            except OSError:
                return
            self.tcp_sayisi += 1
            self._soketler.append(sok)
            threading.Thread(target=self._baglanti, args=(sok, no),
                             daemon=True).start()
            no += 1

    def _baglanti(self, tcp, no):
        try:
            tcp.settimeout(5)
            try:
                sok = self._baglam.wrap_socket(tcp, server_side=True)
            except (ssl.SSLError, OSError):
                return
            self._soketler.append(sok)
            self.tls_sayisi += 1
            self._yukselt_ve_konus(sok, no)
        except (ConnectionError, OSError, ssl.SSLError):
            pass
        finally:
            try:
                tcp.close()
            except OSError:
                pass

    def _yukselt_ve_konus(self, sok, no):
        baglanti = _Baglanti(self, sok, no)
        tampon = bytearray()
        while b"\r\n\r\n" not in tampon:
            sok.settimeout(5)
            parca = sok.recv(4096)
            if not parca:
                return
            tampon += parca
        bitis = tampon.index(b"\r\n\r\n")
        baslik = bytes(tampon[:bitis]).decode("latin-1")
        baglanti.tampon += tampon[bitis + 4:]
        satirlar = baslik.split("\r\n")
        basliklar = {}
        for satir in satirlar[1:]:
            ad, _, deger = satir.partition(":")
            basliklar[ad.strip().lower()] = deger.strip()
        with self.kilit:
            self.istek_basliklari.append((satirlar[0], basliklar))
        if self.yukseltme_yok or (self.origin_reddet
                                  and "origin" in basliklar):
            self._sessiz_bekle(sok)
            return
        kabul = ws_.kabul_anahtari(basliklar["sec-websocket-key"])
        sok.sendall(("HTTP/1.1 101 Switching Protocols\r\n"
                     "Connection: upgrade\r\nUpgrade: websocket\r\n"
                     "Sec-WebSocket-Accept: %s\r\n"
                     "Server: WebSocket++/0.8.2\r\n\r\n" % kabul).encode())
        if self.ilk_mesaj_yok:
            self._sessiz_bekle(sok)
            return
        baglanti.mesaj({"sID": baglanti.sid, "msgID": baglanti.cihaz_msg,
                        "resource": "/ei/initialValues",
                        "version": self.ei_surum, "action": "POST",
                        "data": [{"edMsgID": baglanti.ed}]})
        # el sikisma: allDescriptionChanges cevaplanana dek
        baglanti.servis(5, bitis=lambda: no in self.bitenler)
        for adim in self.senaryolar.get(no, []):
            self._adim(baglanti, adim)
        while not self.durdu:
            baglanti.servis(0.2)

    def _sessiz_bekle(self, sok):
        while not self.durdu:
            sok.settimeout(0.1)
            try:
                if not sok.recv(4096):
                    return
            except (socket.timeout, ssl.SSLWantReadError):
                continue

    def _adim(self, b, adim):
        tur = adim[0]
        if tur == "bildir":
            b.bildir(adim[1], adim[2])
        elif tur == "ham":
            b.metin(adim[1])
        elif tur == "parcali":
            veri = adim[1].encode("utf-8")
            yari = len(veri) // 2
            b.cerceve(ws_.OP_METIN, veri[:yari], fin=False)
            b.cerceve(ws_.OP_PING, b"arada")
            b.cerceve(ws_.OP_DEVAM, veri[yari:], fin=True)
        elif tur == "ping":
            b.cerceve(ws_.OP_PING, adim[1])
        elif tur == "bekle":
            b.servis(adim[1])
        elif tur == "istek_bekle":
            kaynak = adim[1]
            b.servis(5, dur=lambda m: m.get("resource") == kaynak
                     and m.get("action") == "GET")
        elif tur == "kopar":
            try:
                b.sok.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            b.sok.close()
            raise ConnectionError("koparildi")
        elif tur == "kapat":
            b.cerceve(ws_.OP_KAPAT, struct.pack("!H", adim[1]))
            b.servis(0.5)
            raise ConnectionError("kapatildi")


# --- sahte profil zip'i (homeconnect-profile-downloader 1.0.2 bicimi) ---

VERI = __import__("pathlib").Path(__file__).parent / "veri" / "homeconnect"
PROFIL_HA_ID = "900000000000000009"         # SAHTE (gercek haId degil)
PROFIL_SERI = "900000000000000009"
PROFIL_MAC = "AA-BB-CC-00-11-22"
# Profil XML'leri elle yazilmis SENTETIK bir tariftir (uydurma model; bkz.
# veri/homeconnect/README.md), uretici dosyasi degil.
PROFIL_MODELI = "ORNEK01"
PROFIL_DD = VERI / (PROFIL_MODELI + "_DeviceDescription.xml")
PROFIL_FM = VERI / (PROFIL_MODELI + "_FeatureMapping.xml")


def profil_bilgisi(**degisiklik):
    """<haId>.json icerigi — main.js'teki alanlar ve sirayla."""
    bilgi = {"haId": PROFIL_HA_ID, "type": "CoffeeMaker",
             "serialNumber": PROFIL_SERI, "brand": "ORNEK",
             "vib": PROFIL_MODELI, "mac": PROFIL_MAC,
             "featureMappingFileName": PROFIL_HA_ID + "_FeatureMapping.xml",
             "deviceDescriptionFileName":
                 PROFIL_HA_ID + "_DeviceDescription.xml",
             "created": "2026-01-01T12:00:00.000000000+00:00",
             "connectionType": "TLS", "key": ANAHTAR_B64}
    bilgi.update(degisiklik)
    return {k: v for k, v in bilgi.items() if v is not None}


def profil_zip(yol, bilgi=None, dd=True, fm=True, ek=None):
    """Sahte anahtarli profil zip'i yazar -> yol. XML'ler sentetik
    fiksturden (PROFIL_DD / PROFIL_FM)."""
    import zipfile
    bilgi = profil_bilgisi() if bilgi is None else bilgi
    with zipfile.ZipFile(yol, "w") as arsiv:
        arsiv.writestr(PROFIL_HA_ID + ".json", json.dumps(bilgi, indent=2))
        if fm:
            arsiv.writestr(PROFIL_HA_ID + "_FeatureMapping.xml",
                           PROFIL_FM.read_bytes())
        if dd:
            arsiv.writestr(PROFIL_HA_ID + "_DeviceDescription.xml",
                           PROFIL_DD.read_bytes())
        for ad, icerik in (ek or {}).items():
            arsiv.writestr(ad, icerik)
    return yol


# --- yazma kabul eden kahve makinesi benzetimi (faz 2) ---

# Profil fiksturundeki UID'ler: durum / ayar
GUC, CALISMA, UZAKTAN, ELLE = 539, 552, 517, 535
SECILI, AKTIF, ILERLEME, EVRE, BITTI = 257, 256, 542, 4096, 540
ACIK, BEKLEME = 2, 3                         # PowerState
INAKTIF, HAZIR, CALISIYOR, BITTI_DURUMU = 0, 1, 3, 6   # OperationState
OGUTME, DEMLEME, DURULAMA = 2, 4, 11          # ProcessPhase
SAYAC_KAHVE = 4099
SECENEK_UIDLERI = (5121, 5122, 5123, 5125, 5126, 5136, 5148)
ESPRESSO, CAPPUCCINO, KAHVE, AMERICANO, DEADEYE = (8209, 8212, 8211, 20511,
                                                   20514)
FAVORI_PROGRAMLARI = {32828: 1, 32833: 2, 32838: 3, 32843: 4}

_GUCLULUK = (20, 40, 60, 80)                # BeanAmount sayimi
# Profil fiksturundeki program-ici secenek tarifleri (yalniz testlerin
# kullandigi programlar; fikstur bunlarla ayni tutulur):
# uid -> (izinli degerler | None, min, max, adim, varsayilan)
SAHTE_PROGRAMLAR = {
    ESPRESSO: {5121: (_GUCLULUK, None, None, None, 60),
               5122: (None, 35, 50, 5, 40),
               5125: ((False, True), None, None, None, False),
               5136: ((10, 20, 30), None, None, None, 20)},
    CAPPUCCINO: {5121: (_GUCLULUK, None, None, None, 60),
                 5122: (None, 140, 260, 40, 180),
                 5123: ((60, 65, 70, 75, 80), None, None, None, 70),
                 5125: ((False, True), None, None, None, False)},
    KAHVE: {5121: (_GUCLULUK, None, None, None, 60),
            5122: (None, 80, 140, 20, 120),
            5125: ((False, True), None, None, None, False),
            5136: ((10, 20, 30), None, None, None, 20)},
    AMERICANO: {5121: (_GUCLULUK, None, None, None, 60),
                5122: (None, 100, 160, 20, 140),
                5125: ((False, True), None, None, None, False)},
    DEADEYE: {5121: (_GUCLULUK, None, None, None, 60),
              5122: (None, 160, 280, 40, 240)},
}


def favori_degeri(program, secenekler):
    """Favorite.00N.Program ayarinin gercek dokumdeki bicimi."""
    return {"length": 1, "list": [] if program is None else [
        {"options": [{"uid": u, "value": v} for u, v in secenekler],
         "program": program}]}


def kahve_degerleri(acik=False, secili=32828, uzaktan=True, elle=False):
    """Gercek bir dokumun (bekleme modu) bicimiyle kisaltilmis durum.
    Sayaclar (4099-4103, 4116 sut, 4117 sicak su fincani), bakima kalanlar
    (4112-4115) ve favori adlari UYDURMA yuvarlak degerlerdir; uygulamanin
    testleri (ios/HaalandCore KahveTestleri, KahveGercekVeriTestleri) ayni
    degerleri kullanir (test_kahve_arayuz.py denetler)."""
    return {
        21: 0, AKTIF: 0, SECILI: secili, UZAKTAN: uzaktan, 524: False,
        ELLE: elle, GUC: ACIK if acik else BEKLEME, BITTI: 0, ILERLEME: 0,
        CALISMA: HAZIR if acik else INAKTIF, EVRE: 0,
        SAYAC_KAHVE: 1200, 4100: 300, 4103: 500, 4112: 500, 4113: 150,
        4114: 450, 4115: 0, 4116: 10, 4117: 20, 4128: 8219, 4609: 0,
        4611: 0, 4615: 0, 4628: 0,
        4649: 0,
        32824: 1, 32825: "Sabah",
        32826: favori_degeri(AMERICANO, [(5121, 60), (5122, 160),
                                         (5125, False)]),
        32827: 36351,
        32829: 1, 32830: "Cappuccino",
        32831: favori_degeri(CAPPUCCINO, [(5121, 60), (5123, 70),
                                          (5122, 180), (5125, False)]),
        32832: 36351,
        32834: 1, 32835: "Öğle",
        32836: favori_degeri(DEADEYE, [(5121, 60), (5122, 240)]),
        32837: 36351,
        32839: 0, 32840: "", 32841: favori_degeri(None, ()), 32842: 14459,
    }


class SahteKahveMakinesi(SahteMakine):
    """Yazma kabul eden kahve makinesi (127.0.0.1). Durum ve icecek zaman
    cizelgesi MAKINEDE durur (baglanti koparsa da isler; yeniden baglanan
    istemci guncel degerleri okur).

    Davranis — kaynaklardan / gercek dokumden; [VARSAYIM] olanlar gercek
    cihazda gozlenmedi:
      * POST /ro/values PowerState On: bekleme modundan -> OperationState
        Run + ProcessPhase RinsePhase, `durulama_sn` sonra Ready.
        Standby: Inactive. [VARSAYIM] Acilinca secenekler secili programin
        sinirlariyla READWRITE olur (dokumde yalniz bekleme modu goruldu:
        hepsi READ, sinirlar secili programinki).
      * POST /ro/values secenek: makinenin SECILI programina yazilir
        (favori seciliyse favorinin temel programina). Bekleme modunda ya
        da secili programda yoksa 540, sinir disi 531.
      * POST /ro/activeProgram {program, options}: gecerli secenekler o
        icecege; secenek yollanmayanlar secili program hedefse ona
        yazilmis degerlerden, degilse varsayilandan. Icecek `icecekler`e
        (program, {secenek: deger}) olarak yazilir — testler "makine
        aslinda ne yapti"yi buradan sorar. Ret: elle kullanim 539,
        uzaktan baslatma kapali 538, acik/hazir degil 540, sinir disi
        531, `birlikte_400` iken secenekli baslatma 400, `tam_takim` iken
        secenekleri eksik (tam takim degil) baslatma 400 [VARSAYIM:
        profilde activeProgram fullOptionSet="true"].
      * Icecek: ProgramProgress 25/50/75/100 (`adim_sn` arayla), sonra
        Finished + ProgramFinished Present, sonra Ready. `kopus_ilerleme`
        o yuzdede baglantiyi keser (icecek makinede surer).
      * Her ogede `uid` ilk anahtar olmali, degilse 400 (hcpy).
    """

    def __init__(self, acik=False, secili=32828, uzaktan=True, elle=False,
                 durulama_sn=0.2, adim_sn=0.05, birlikte_400=False,
                 tam_takim=False, kopus_ilerleme=None, ek_degerler=None,
                 **kw):
        self.durum = kahve_degerleri(acik, secili, uzaktan, elle)
        self.durum.update(ek_degerler or {})
        self.durulama_sn, self.adim_sn = durulama_sn, adim_sn
        self.birlikte_400 = birlikte_400
        self.tam_takim = tam_takim
        self.kopus_ilerleme = kopus_ilerleme
        self.icecekler = []          # [(program, {uid: deger})]
        self.secili_secenekler = self._baslangic_secenekleri(secili)
        self._d_kilit = threading.RLock()
        self._zamanli = []           # [(an, sira, islev)]
        self._sira = 0
        super().__init__(**kw)      # dinlemeye baslar: durum hazir olmali

    # -- durum --

    def temel_program(self, program):
        """Favori seciliyse favorinin icecek programi."""
        no = FAVORI_PROGRAMLARI.get(program)
        if no is None:
            return program
        liste = self.durum.get(32826 + 5 * (no - 1), {}).get("list") or []
        return liste[0]["program"] if liste else None

    def _baslangic_secenekleri(self, program):
        temel = self.temel_program(program)
        secenekler = {u: t[4] for u, t in SAHTE_PROGRAMLAR.get(
            temel, {}).items()}
        no = FAVORI_PROGRAMLARI.get(program)
        if no is not None:
            for oge in (self.durum[32826 + 5 * (no - 1)].get("list")
                        or [{}])[0].get("options", []):
                secenekler[oge["uid"]] = oge["value"]
        return secenekler

    def mevcut_degerler(self):
        with self._d_kilit:
            return [{"uid": u, "value": v} for u, v in self.durum.items()]

    def mevcut_aciklama(self):
        return [{"uid": 257, "parentUID": 0, "access": "READ"},
                {"uid": 512, "parentUID": 261, "available": False}
                ] + self._secenek_tarifi()

    def _secenek_tarifi(self):
        with self._d_kilit:
            acik = self.durum[GUC] == ACIK
            tarifler = SAHTE_PROGRAMLAR.get(
                self.temel_program(self.durum[SECILI]), {})
        sonuc = []
        for uid in SECENEK_UIDLERI:
            tarif = tarifler.get(uid)
            oge = {"uid": uid, "parentUID": 262,
                   "access": "READWRITE" if acik and tarif else "READ"}
            if tarif is None:
                oge["available"] = False
            elif tarif[0] is None:
                oge.update(min=tarif[1], max=tarif[2], stepSize=tarif[3])
            sonuc.append(oge)
        return sonuc

    def _degistir(self, degisiklik):
        with self._d_kilit:
            self.durum.update(degisiklik)
        return ("bildir", "/ro/values",
                [{"uid": u, "value": v} for u, v in degisiklik.items()])

    def _tarif_bildirimi(self):
        return ("bildir", "/ro/descriptionChange", self._secenek_tarifi())

    # -- zaman cizelgesi --

    def zamanla(self, gecikme, islev):
        with self._d_kilit:
            self._sira += 1
            self._zamanli.append((time.monotonic() + gecikme, self._sira,
                                  islev))
            self._zamanli.sort()

    def zamani_gelenler(self):
        adimlar = []
        while True:
            with self._d_kilit:
                if (not self._zamanli
                        or self._zamanli[0][0] > time.monotonic()):
                    return adimlar
                islev = self._zamanli.pop(0)[2]
            adimlar.extend(islev())

    # -- yazma --

    @staticmethod
    def _gecerli(tarif, deger):
        izinli, en_az, en_cok, adim, _ = tarif
        if izinli is not None:
            return any(deger is d or (type(deger) is type(d) and deger == d)
                       for d in izinli)
        return (isinstance(deger, int) and not isinstance(deger, bool)
                and en_az <= deger <= en_cok and (deger - en_az) % adim == 0)

    def yazma_isle(self, baglanti, istek):
        kaynak = istek.get("resource")
        if kaynak not in ("/ro/values", "/ro/activeProgram"):
            return False
        veri = istek.get("data")
        if kaynak == "/ro/values":
            kod, bildirimler = self._degerleri_yaz(veri)
        else:
            kod, bildirimler = self._baslat(veri)
        baglanti.yanit(istek, kod=kod)
        for adim in bildirimler:
            baglanti.bildir(adim[1], adim[2])
        return True

    def _degerleri_yaz(self, veri):
        if not isinstance(veri, list) or not all(
                isinstance(o, dict) and list(o)[:1] == ["uid"] for o in veri):
            return 400, []
        with self._d_kilit:
            if any(o["uid"] == GUC for o in veri):
                return self._guc(veri[0]["value"])
            if self.durum[GUC] != ACIK:
                return 540, []
            tarifler = SAHTE_PROGRAMLAR.get(
                self.temel_program(self.durum[SECILI]), {})
            for oge in veri:
                tarif = tarifler.get(oge["uid"])
                if tarif is None:
                    return 540, []
                if not self._gecerli(tarif, oge.get("value")):
                    return 531, []
            for oge in veri:
                self.secili_secenekler[oge["uid"]] = oge["value"]
            return None, [self._degistir({o["uid"]: o["value"]
                                          for o in veri})]

    def _guc(self, deger):
        if deger == BEKLEME:
            return None, [self._degistir({GUC: BEKLEME, CALISMA: INAKTIF,
                                          EVRE: 0}),
                          self._tarif_bildirimi()]
        if deger != ACIK:
            return 400, []
        if self.durum[GUC] == ACIK:
            return None, []

        def hazir():
            return [self._degistir({CALISMA: HAZIR, EVRE: 0}),
                    self._tarif_bildirimi()]
        self.zamanla(self.durulama_sn, hazir)
        return None, [self._degistir({GUC: ACIK}),
                      self._degistir({CALISMA: CALISIYOR, EVRE: DURULAMA})]

    def _baslat(self, veri):
        if (not isinstance(veri, list) or len(veri) != 1
                or not isinstance(veri[0], dict)
                or list(veri[0])[:1] != ["program"]):
            return 400, []
        program = veri[0]["program"]
        secenekler = veri[0].get("options") or []
        if not all(isinstance(o, dict) and list(o)[:1] == ["uid"]
                   for o in secenekler):
            return 400, []
        if self.birlikte_400 and secenekler:
            return 400, []
        with self._d_kilit:
            d = self.durum
            if d[ELLE]:
                return 539, []
            if not d[UZAKTAN]:
                return 538, []
            if d[GUC] != ACIK or d[CALISMA] != HAZIR:
                return 540, []
            tarifler = SAHTE_PROGRAMLAR.get(program)
            if tarifler is None:
                return 400, []
            if self.tam_takim and {o["uid"] for o in secenekler} != set(
                    tarifler):
                return 400, []
            for oge in secenekler:
                tarif = tarifler.get(oge["uid"])
                if tarif is None or not self._gecerli(tarif, oge["value"]):
                    return 531, []
            etkin = {u: t[4] for u, t in tarifler.items()}
            if self.temel_program(d[SECILI]) == program:
                etkin.update({u: v for u, v in self.secili_secenekler.items()
                              if u in tarifler})
            etkin.update({o["uid"]: o["value"] for o in secenekler})
            self.icecekler.append((program, etkin))
            self.secili_secenekler = dict(etkin)
            bildirimler = [self._degistir({SECILI: program, AKTIF: program,
                                           CALISMA: CALISIYOR, ILERLEME: 0,
                                           EVRE: OGUTME})]
        for sira, yuzde in enumerate((25, 50, 75, 100), 1):
            self.zamanla(self.adim_sn * sira, self._ilerle(yuzde))
        self.zamanla(self.adim_sn * 5, lambda: [self._degistir(
            {CALISMA: BITTI_DURUMU, BITTI: 1,
             SAYAC_KAHVE: self.durum[SAYAC_KAHVE] + 1})])
        self.zamanla(self.adim_sn * 6, lambda: [self._degistir(
            {AKTIF: 0, CALISMA: HAZIR, EVRE: 0, ILERLEME: 0, BITTI: 0})])
        return None, bildirimler

    def _ilerle(self, yuzde):
        def adim():
            sonuc = [self._degistir({ILERLEME: yuzde, EVRE: DEMLEME})]
            if self.kopus_ilerleme == yuzde:
                sonuc.append(("kopar",))
            return sonuc
        return adim
