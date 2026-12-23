"""Home Connect yerel oturum — salt okuma (faz 1) + izinli yazma (faz 2).

Akis (hcpy HCDevice.reconnect + homeconnect_websocket session._handshake
ile karsilastirilarak yazildi; ikisinin ayristigi yerler asagida):

  1. TCP 443 + TLS-PSK + websocket yukseltmesi (`/homeconnect`, Origin yok).
  2. Cihaz ilk konusur: POST /ei/initialValues {data: [{edMsgID}]}. Onun
     sID'si oturumun sID'si olur; bizim msgID sayacimiz edMsgID'den baslar
     ve yolladigimiz her istekte bir artar.
  3. initialValues'a RESPONSE (ayni sID/msgID/version): deviceType surum
     1'de 2, sonrasinda "Application"; deviceName/deviceID sabit
     (CIHAZ_ADI / CIHAZ_KIMLIGI — her baglantida ayni istemci gorunsun).
  4. GET /ci/services (surum 1) -> servis surumleri. Sonraki her mesajin
     "version"u kaynagin servisinin surumudur (/ro/.. -> "ro").
  5. ci < 3 ise GET /ci/authentication {nonce} + GET /ci/info (hata kodu
     tolere edilir); "iz" servisi varsa GET /iz/info.
  6. ei surumu 2 ise NOTIFY /ei/deviceReady (homeconnect_websocket; hcpy
     her zaman, surum 2 ile yollar). ei /ci/services'ta yoksa surumu
     initialValues mesajinin kendi surumu belirler (bu makinede 2).
  7. GET /ro/allMandatoryValues ve GET /ro/allDescriptionChanges — BIRBIRINDEN
     BAGIMSIZ: biri bozulursa oteki yine istenir (homeconnect_websocket
     issue #108).
  8. Sonra: NOTIFY /ro/values, /ro/descriptionChange akisi; 20 sn'de bir
     websocket ping'i, 10 sn'de pong gelmezse baglanti olu sayilir.

TEK YAZMA KAPISI: giden her mesaj _yaz()'dan gecer, _yaz() once
giden_denetimi()'ni cagirir:
  1. salt_okuma_denetimi() — faz 1 listesi, her oturumda gecerli:
       RESPONSE /ei/initialValues   (el sikismada, cihazin ilk mesajina)
       NOTIFY   /ei/deviceReady     (el sikismada, verisiz)
       GET      /ci/authentication  (el sikismada, yalniz {nonce})
       GET      OKUMA_IZINLI        (verisiz)
  2. Oturuma YazmaIzni verildiyse (faz 2; yazma.py basligi) ve el sikisma
     bittiyse: yalniz PowerState On/Standby, hedef icecegin secenekleri ve
     icecek programi baslatma. Geri kalan her sey — /ro/selectedProgram,
     temizlik programlari, ChildLock ve diger ayarlar, komutlar, /ci/*,
     /ni/*, /iz/*, yazilim guncelleme, WiFi — tek bayt yazilmadan
     YazmaYasak firlatir.
YazmaIzni verilmeyen oturum (ev/arac/kahve_dokum.py) KESIN salt okumadir.

Yazma API'si (faz 2; her biri cihazin RESPONSE'unu sureli bekler):
  yaz(kaynak, veri)       tek POST, kapidan gecer
  guc_yaz(acik)           PowerState On / Standby
  program_baslat(...)     icecek baslatir: once yerel on denetim (guc On,
                          OperationState Ready, uzaktan baslatma izni var,
                          makine elle kullanilmiyor — hepsi BU baglantida
                          okunmus degerlerle), sonra kapi, sonra
                          baslatma adimlari (YONTEMLER)
Cihaz hata kodlari Turkce mesajli turlere cevrilir (hata_cevir): 537/538
UzaktanKapali, 539 ElleKullaniliyor, 540/541/515 MakineHazirDegil,
400/527/531/532... SecenekReddedildi. Baslatma istegine cevap gelmezse
(zaman asimi / kopus) SonucBilinmiyor — KENDILIGINDEN YENIDEN DENENMEZ
(icecek baslamis olabilir).

Is parcaciklari: soketin sahibi TEK bir G/C is parcacigidir (baglanir, el
sikisir, okur, yazar, ping atar). Baska is parcaciklari yalniz kuyruga
istek birakir (istek(), yaz()) ve onbellegi okur (degerler()). Boylece ayni
SSL soketine iki is parcacigindan es zamanli okuma/yazma olmaz.

Yeniden baglanma: kopus, pong yoklugu, bozuk cerceve, el sikisma zaman
asimi -> artan bekleme (5, 10, 20 ... en cok 300 sn) ile yeniden. Her
asama zaman asimli (TCP, TLS, 101, ilk mesaj, her yanit) — hcpy issue
#244'te yeniden baglanma girisiminin kendisi asili kalmisti. Cihazlarin
36-48 saatte sessizce takildigi goruldugu icin oturum AZAMI_OTURUM_SN'de
bir planli olarak yenilenir. Anahtar reddi (AnahtarHatasi) KALICIDIR:
yeniden denenmez, durum "anahtar_hatasi" olur. baglanma_izni verildiyse
HER baglanma girisiminden once sorulur (ev agi denetimi: evde degilken
anahtarli el sikisma yapilmaz); izin yoksa durum "izin_yok", beklenir.
"""
import base64
import json
import os
import re
import socket
import sys
import threading
import time
import traceback

from ev.homeconnect_yerel import websoket as ws_
from ev.homeconnect_yerel.yazma import YazmaYasak

CIHAZ_ADI = "haaland-ev"
CIHAZ_KIMLIGI = "4841414c"        # sabit, 4 bayt onaltilik ("HAAL")
# Elle araclarin (kahve_dene, kahve_dokum) kimligi AYRI olmali: makine ayni
# deviceID ile gelen ikinci baglantiyi keser ("1000 Duplicate connection to
# this deviceID detected", gercek makinede). Ayni kimlikle sunucudaki
# servis geri baglanirken araci yarida dusururdu.
ARAC_CIHAZ_ADI = "haaland-arac"
ARAC_CIHAZ_KIMLIGI = "48414152"   # sabit, 4 bayt onaltilik ("HAAR")

BAGLANTI_SN = 10.0                # TCP, TLS, 101 ve ilk mesaj icin
ISTEK_SN = 10.0                   # her yanit icin
PING_ARALIGI_SN = 20.0            # homeconnect_websocket: aiohttp heartbeat=20
PONG_BEKLEME_SN = 10.0
ILK_GECIKME_SN = 5.0              # homeconnect_websocket const.py
AZAMI_GECIKME_SN = 300.0
KARARLI_SN = 60.0                 # bu kadar ayakta kalan oturum gecikmeyi sifirlar
AZAMI_OTURUM_SN = 24 * 3600.0     # planli yenileme (cihazlar ~36-48 sa'te takiliyor)
AZAMI_DONGU_BEKLEME_SN = 1.0
IZIN_BEKLEME_SN = 30.0            # baglanma izni yokken yeniden sorma araligi
YONTEMLER = ("birlikte", "once_yaz")  # icecek baslatma (baslatma_adimlari)

OKUMA_IZINLI = frozenset({
    "/ci/services", "/ci/info", "/iz/info",
    "/ro/allMandatoryValues", "/ro/allDescriptionChanges",
})
_EYLEMLER = ("GET", "POST", "RESPONSE", "NOTIFY")
_KIMLIK_ALANLARI = frozenset({"deviceType", "deviceName", "deviceID"})

# Cihazin yanittaki hata kodu -> kendi kisa aciklamamiz (gunluk ve hata
# metni icin). Kodlar protokolun parcasidir (homeconnect_websocket'in
# tablosundan ogrenildi, adlar oradan alinmadi); makinenin kendi adlari
# profilin FeatureMapping'inde (errorDescription, profil.hatalar) durur.
HATA_KODLARI = {
    400: "istek bozuk", 403: "yasak", 404: "bulunamadi",
    405: "bu yontem desteklenmiyor", 500: "cihazin ic hatasi",
    503: "hizmet su an yok", 512: "bilinmeyen uid",
    513: "yazmada bilinmeyen uid", 514: "okumada bilinmeyen uid",
    515: "cihaz mesgul", 518: "erisim yok", 524: "kullanilamiyor",
    527: "secenek bu programda / su an kullanilamaz",
    530: "calistirilamadi", 531: "deger sinir disinda",
    532: "uid degeri gecersiz", 535: "komut kurala aykiri",
    536: "bicim gecersiz",
    537: "makinede uzaktan kontrol izni kapali",
    538: "uzaktan baslatma izni yok",
    539: "makine o an elle kullaniliyor",
    540: "makinenin durumu buna uygun degil",
    541: "islemin durumu buna uygun degil",
    542: "makinenin bulut baglantisi yok",
}

_MSGID = re.compile(r'"msgID"\s*:\s*(\d+)')


class Kopuk(ConnectionError):
    """Oturum bagli degil ya da istek beklerken baglanti koptu."""


class ElSikismaHatasi(Exception):
    """Cihaz beklenen el sikisma akisina uymadi."""


class MesajBozuk(ValueError):
    """Cihazdan gelen mesaj cozulemedi. msg_id: metinden okunabildiyse."""

    def __init__(self, neden, msg_id=None):
        super().__init__(neden)
        self.msg_id = msg_id


class CihazHatasi(Exception):
    """Cihaz istegi hata koduyla yanitladi."""

    def __init__(self, kod, kaynak):
        self.kod = kod
        self.kaynak = kaynak
        self.ad = HATA_KODLARI.get(kod, "bilinmeyen kod")
        super().__init__("%s: cihaz hatasi %s %s" % (kaynak, kod, self.ad))


# --- saf islevler ---

def _kimlik_cevabi_mi(veri):
    return (isinstance(veri, list) and len(veri) == 1
            and isinstance(veri[0], dict)
            and set(veri[0]) == _KIMLIK_ALANLARI)


def _nonce_mu(veri):
    return (isinstance(veri, list) and len(veri) == 1
            and isinstance(veri[0], dict) and set(veri[0]) == {"nonce"}
            and isinstance(veri[0]["nonce"], str))


def salt_okuma_denetimi(mesaj, el_sikismada=False, ilk_mesaj=None):
    """Giden mesaj faz 1 izin listesinde degilse YazmaYasak (modul
    basligi). el_sikismada: el sikisma suruyor mu; ilk_mesaj: cevap
    beklenen /ei/initialValues mesaji (yoksa None)."""
    eylem = mesaj.get("action")
    kaynak = mesaj.get("resource")
    veri = mesaj.get("data")
    if eylem == "GET":
        if kaynak in OKUMA_IZINLI and veri is None:
            return
        if (kaynak == "/ci/authentication" and el_sikismada
                and _nonce_mu(veri)):
            return
    elif eylem == "RESPONSE":
        if (kaynak == "/ei/initialValues" and el_sikismada
                and ilk_mesaj is not None
                and mesaj.get("sID") == ilk_mesaj.get("sID")
                and mesaj.get("msgID") == ilk_mesaj.get("msgID")
                and _kimlik_cevabi_mi(veri)):
            return
    elif eylem == "NOTIFY":
        if kaynak == "/ei/deviceReady" and el_sikismada and veri is None:
            return
    raise YazmaYasak("faz 1 salt okuma: %s %s cihaza gonderilmez"
                     % (eylem, kaynak))


def giden_denetimi(mesaj, el_sikismada=False, ilk_mesaj=None,
                   yazma_izni=None, program=None, canli=None):
    """TEK kapinin kurali (modul basligi): once faz 1 salt-okuma listesi;
    orada yoksa ve yazma izni varsa (el sikisma disinda) faz 2 listesi.
    Ikisinde de yoksa YazmaYasak."""
    try:
        salt_okuma_denetimi(mesaj, el_sikismada, ilk_mesaj)
        return
    except YazmaYasak:
        if yazma_izni is None or el_sikismada:
            raise
    yazma_izni.denetle(mesaj, program=program, canli=canli)


# --- yazma sonuclari: Turkce, soylenebilir hatalar ---

class KahveHatasi(Exception):
    """Komut yapilamadi; str() kullaniciya oldugu gibi soylenebilecek Turkce
    cumle (`soylenir`: ev/sunucu.py sesli cevapta "cevap vermedi" yerine
    bunu soyler). kod: cihazin hata kodu (yerel on denetimde None)."""
    soylenir = True

    def __init__(self, mesaj, kod=None, kaynak=None):
        super().__init__(mesaj)
        self.kod, self.kaynak = kod, kaynak


class UzaktanKapali(KahveHatasi):
    """537 / 538 ya da RemoteControlStartAllowed false."""


class ElleKullaniliyor(KahveHatasi):
    """539 ya da LocalControlActive true."""


class MakineHazirDegil(KahveHatasi):
    """540 / 541 / 515 ya da guc / OperationState uygun degil."""


class SecenekReddedildi(KahveHatasi):
    """Makine istegi / secenegi kabul etmedi (400, 527, 531, 532 ...)."""


class SonucBilinmiyor(KahveHatasi):
    """Baslatma istegi gitti ama cevap gelmedi (zaman asimi / kopus):
    icecek baslamis olabilir. Kendiliginden yeniden DENENMEZ."""


_HATA_TURLERI = {
    537: (UzaktanKapali, "Makinede uzaktan kontrol kapalı."),
    538: (UzaktanKapali, "Uzaktan başlatma makinede kapalı."),
    539: (ElleKullaniliyor, "Makine şu an elle kullanılıyor."),
    540: (MakineHazirDegil, "Makine şu an buna hazır değil."),
    541: (MakineHazirDegil, "Makine şu an başka bir iş yapıyor."),
    515: (MakineHazirDegil, "Makine meşgul."),
}
_SECENEK_KODLARI = (400, 512, 513, 518, 524, 527, 530, 531, 532, 535, 536)

# OperationState / guc degerlerinin kullaniciya soylenen hali
CALISMA_TR = {"Inactive": "bekleme modunda", "Ready": "hazır",
              "DelayedStart": "gecikmeli başlatmada", "Run": "çalışıyor",
              "Pause": "duraklatılmış", "ActionRequired": "senden bir şey "
              "bekliyor", "Finished": "işini bitirdi", "Error": "hata "
              "veriyor", "Aborting": "iptal ediyor"}
_CALISIYOR = ("Run", "Pause", "DelayedStart", "Aborting", "ActionRequired")

_GUC = "BSH.Common.Setting.PowerState"
_SECILI = "BSH.Common.Root.SelectedProgram"
_CALISMA = "BSH.Common.Status.OperationState"
_UZAKTAN_BASLATMA = "BSH.Common.Status.RemoteControlStartAllowed"
_ELLE = "BSH.Common.Status.LocalControlActive"


def hata_cevir(hata):
    """CihazHatasi -> KahveHatasi alt turu (Turkce mesajli)."""
    kod = getattr(hata, "kod", None)
    kaynak = getattr(hata, "kaynak", None)
    if kod in _HATA_TURLERI:
        tur, mesaj = _HATA_TURLERI[kod]
    elif kod in _SECENEK_KODLARI:
        tur = SecenekReddedildi
        mesaj = ("Makine bu ayarı kabul etmedi (kod %s)." % kod
                 if kaynak == "/ro/values" else
                 "Makine isteği kabul etmedi (kod %s)." % kod)
    else:
        tur, mesaj = KahveHatasi, "Makine isteği reddetti (kod %s)." % kod
    return tur(mesaj, kod=kod, kaynak=kaynak)


def _oku(aciklama, degerler, ad):
    uid = aciklama.uid(ad)
    if uid is None or uid not in degerler:
        return None
    return aciklama.deger_coz(uid, degerler[uid])


def baslatma_on_denetimi(aciklama, degerler, taze):
    """Icecek baslatmadan ONCE, cihaza bir sey gondermeden: uygun degilse
    Turkce mesajli KahveHatasi. taze: degerler bu baglantida okundu mu."""
    if not taze:
        raise MakineHazirDegil("Makinenin güncel durumu henüz okunmadı; "
                               "birazdan yeniden dene.")
    guc = _oku(aciklama, degerler, _GUC)
    if guc != "On":
        raise MakineHazirDegil("Makine bekleme modunda; önce aç."
                               if guc == "Standby" else
                               "Makinenin açık olduğu okunamadı.")
    if _oku(aciklama, degerler, _ELLE) is True:
        raise ElleKullaniliyor("Makine şu an elle kullanılıyor.")
    calisma = _oku(aciklama, degerler, _CALISMA)
    if calisma != "Ready":
        raise MakineHazirDegil("Makine hazır değil (şu an %s)."
                               % CALISMA_TR.get(calisma, calisma
                                                or "bilinmiyor"))
    if _oku(aciklama, degerler, _UZAKTAN_BASLATMA) is not True:
        raise UzaktanKapali("Uzaktan başlatma makinede kapalı. Makinenin "
                            "Home Connect ayarlarından aç.")


def secili_program(aciklama, degerler):
    """Makinede o an secili programin uid'i (onbellekten; yoksa None)."""
    uid = aciklama.uid(_SECILI)
    return degerler.get(uid) if uid is not None else None


def secili_program_denetimi(aciklama, degerler, program):
    """once_yaz yonteminde secenekler /ro/values ile makinenin O AN SECILI
    programina yazilir (canli tarif secili programa gore; gercek dokumde
    secili program bir favoriydi). Secili program hedef degilse secenekler
    baska icecege yazilir ve hedef baska ayarla akar: gondermeden reddet.
    (/ro/selectedProgram yazmasi kapida yasak.)"""
    secili = secili_program(aciklama, degerler)
    if secili != program:
        raise SecenekReddedildi(
            "Makinede seçili içecek farklı (%s); ayarlar ona yazılırdı. "
            "Seçenekleri başlatmayla birlikte yolla (yontem birlikte) ya da "
            "makinede önce bu içeceği seç."
            % (_kisa(aciklama.ad(secili)) if secili else "okunamadı"))


def _kisa(ad):
    """Program adinin kisa gorunumu: "...Favorite.001" -> "Favori 1"."""
    kisa = (ad or "?").rsplit(".", 1)[-1]
    if ".Program.Favorite." in (ad or "") and kisa.isdigit():
        return "Favori %d" % int(kisa)
    return kisa


def kapatma_on_denetimi(aciklama, degerler):
    """Icecek hazirlanirken bekleme moduna gecilmez."""
    calisma = _oku(aciklama, degerler, _CALISMA)
    if calisma in _CALISIYOR:
        raise MakineHazirDegil("Makine şu an %s; bitince kapat."
                               % CALISMA_TR.get(calisma, calisma))


def _msgid_bul(metin):
    eslesme = _MSGID.search(metin or "")
    return int(eslesme.group(1)) if eslesme else None


def _eksik_koseli_onar(metin):
    """Bilinen cihaz kusuru (homeconnect_websocket issue #108): data
    dizisinin kapanisi yok, mesaj `...}}` ile bitiyor (`...}]}` olmaliydi).
    Yalniz bu durum onarilir; olmazsa None."""
    temiz = metin.rstrip()
    if not temiz.endswith("}}") or not re.search(r'"data"\s*:\s*\[', temiz):
        return None
    try:
        sonuc = json.loads(temiz[:-1] + "]}")
    except ValueError:
        return None
    return sonuc if isinstance(sonuc, dict) else None


def mesaj_coz(metin):
    """Cihaz metni -> mesaj sozlugu (sID, msgID, version tamsayi; data
    liste). Cozulemezse MesajBozuk (msgID okunabildiyse tasir)."""
    try:
        mesaj = json.loads(metin)
    except ValueError:
        mesaj = _eksik_koseli_onar(metin)
        if mesaj is None:
            raise MesajBozuk("JSON cozulemedi", _msgid_bul(metin)) from None
    if not isinstance(mesaj, dict):
        raise MesajBozuk("mesaj nesne degil", _msgid_bul(metin))
    try:
        for alan in ("sID", "msgID", "version"):
            mesaj[alan] = int(mesaj[alan])
        if (not isinstance(mesaj["resource"], str)
                or mesaj["action"] not in _EYLEMLER):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise MesajBozuk("eksik/gecersiz alan", _msgid_bul(metin)) from None
    if "data" in mesaj and not isinstance(mesaj["data"], list):
        mesaj["data"] = [mesaj["data"]]
    return mesaj


def mesaj_yaz(mesaj):
    return json.dumps(mesaj, separators=(",", ":"))


def gecikme(deneme, ilk=ILK_GECIKME_SN, azami=AZAMI_GECIKME_SN):
    """Yeniden baglanma beklemesi: ilk * 2^deneme, en cok azami."""
    return min(azami, ilk * (2 ** min(deneme, 20)))


def _ozet(hata):
    metin = (str(hata) or type(hata).__name__).splitlines()[0]
    return "%s: %s" % (type(hata).__name__, metin[:200])


class _Bekleyen:
    def __init__(self, kaynak, eylem="GET", veri=None, program=None):
        self.kaynak = kaynak
        self.eylem, self.veri, self.program = eylem, veri, program
        self.baglanti_no = None     # kuyruga girdigi baglanti
        self.msg_id = None
        self.son_an = None
        self.sonuc = None
        self.hata = None
        self.olay = threading.Event()

    def bitir(self, sonuc=None, hata=None):
        if not self.olay.is_set():
            self.sonuc, self.hata = sonuc, hata
            self.olay.set()


class Oturum:
    """Tek cihazla kalici oturum: salt okuma, yazma izni verildiyse izinli
    yazmalar (modul basligi).

    adres, anahtar      cihazin IP'si, TLS-PSK anahtari (bayt)
    dinleyici           her NOTIFY'da (G/C is parcacigindan) cagrilir:
                        dinleyici(mesaj). Hatasi yutulur, gunluge yazilir.
    yeniden_baglan      False: ilk kopus/hatada durur (dokum araci)
    yazma_izni          yazma.YazmaIzni | None (None: KESIN salt okuma)
    baglanma_izni       () -> bool | None; her baglanma girisiminden once
                        sorulur, True degilse baglanilmaz ("izin_yok")
    gunluk              tek satirlik metin alan islev (vars. stderr).
                        Anahtar ve mesaj icerigi gunluge YAZILMAZ.
    Sureler (sn) testlerde kucultulur: baglanti_sn, istek_sn, ping_araligi,
    pong_bekleme, ilk_gecikme, azami_gecikme, kararli_sn, azami_oturum_sn.

    durum: "kapali" (baslatilmadi) | "baglaniyor" | "el_sikisma" | "bagli"
           | "bekliyor" (yeniden baglanmadan once) | "izin_yok" (baglanma
           izni yok, bekliyor) | "anahtar_hatasi" (kalici) | "durdu"
    """

    def __init__(self, adres, anahtar, port=ws_.PORT, dinleyici=None,
                 yeniden_baglan=True, cihaz_adi=CIHAZ_ADI,
                 cihaz_kimligi=CIHAZ_KIMLIGI, psk_kimligi=None, gunluk=None,
                 baglanti_sn=BAGLANTI_SN, istek_sn=ISTEK_SN,
                 ping_araligi=PING_ARALIGI_SN, pong_bekleme=PONG_BEKLEME_SN,
                 ilk_gecikme=ILK_GECIKME_SN, azami_gecikme=AZAMI_GECIKME_SN,
                 kararli_sn=KARARLI_SN, azami_oturum_sn=AZAMI_OTURUM_SN,
                 yazma_izni=None, baglanma_izni=None,
                 izin_bekleme=IZIN_BEKLEME_SN):
        if not anahtar:
            raise ValueError("bos anahtar")
        self._adres, self._port = adres, port
        self._yazma_izni = yazma_izni
        self._baglanma_izni = baglanma_izni
        self._izin_bekleme = izin_bekleme
        self.__anahtar = bytes(anahtar)
        self._dinleyici = dinleyici
        self._yeniden_baglan = yeniden_baglan
        self._cihaz_adi, self._cihaz_kimligi = cihaz_adi, cihaz_kimligi
        self._psk_kimligi = psk_kimligi
        self._gunluk = gunluk or (lambda satir: print(
            "hc-yerel: " + satir, file=sys.stderr, flush=True))
        self._baglanti_sn, self._istek_sn = baglanti_sn, istek_sn
        self._ping_araligi, self._pong_bekleme = ping_araligi, pong_bekleme
        self._ilk_gecikme, self._azami_gecikme = ilk_gecikme, azami_gecikme
        self._kararli_sn, self._azami_oturum_sn = kararli_sn, azami_oturum_sn

        self._kilit = threading.Lock()
        self._degisim = threading.Condition(self._kilit)
        self._durum = "kapali"
        self._son_hata = None
        self._dur = threading.Event()
        self._tetik = threading.Event()     # bekleyen dongu: simdi dene
        self._is = None
        self._uyandir_al, self._uyandir_ver = None, None

        # yalniz G/C is parcacigi
        self._ws = None
        self._sid = None
        self._msg_no = 0
        self._el_sikismada = False
        self._ilk_mesaj = None
        self._bekleyenler = {}

        # paylasilan (kilitle)
        self._giden = []
        self._servisler = {}
        self._bilgi = {}
        self._degerler = {}
        self._aciklama_degisiklikleri = {}
        self._son_guncelleme = None
        self._el_sikisma_hatalari = []
        self._gonderilenler = []    # bu baglantida yollanan (eylem, kaynak)
        self._baglanti_no = 0       # el sikismasi baslayan baglanti sayisi
        self._tam_okuma_no = None   # allMandatoryValues'in geldigi baglanti
        self.deneme_sayisi = 0      # baglanma girisimi
        self.baglanti_sayisi = 0    # tamamlanan el sikisma

    def __repr__(self):
        return "Oturum(%s:%s, durum=%s)" % (self._adres, self._port,
                                            self._durum)

    # --- disaridan (her is parcacigindan) ---

    @property
    def durum(self):
        with self._kilit:
            return self._durum

    @property
    def son_hata(self):
        with self._kilit:
            return self._son_hata

    def servisler(self):
        with self._kilit:
            return dict(self._servisler)

    def bilgi(self):
        with self._kilit:
            return dict(self._bilgi)

    def degerler(self):
        """{uid: ham deger} — son bilinen degerler (kopus sonrasi da kalir;
        tazeligi son_guncelleme ve durum soyler)."""
        with self._kilit:
            return dict(self._degerler)

    def aciklama_degisiklikleri(self):
        with self._kilit:
            return {u: dict(d) for u, d in
                    self._aciklama_degisiklikleri.items()}

    def el_sikisma_hatalari(self):
        with self._kilit:
            return list(self._el_sikisma_hatalari)

    def gonderilenler(self):
        """Son baglantida cihaza yollanan mesajlar: [(eylem, kaynak)]
        (oz denetim: salt okumanin kaniti, dokume yazilir)."""
        with self._kilit:
            return list(self._gonderilenler)

    @property
    def son_guncelleme(self):
        with self._kilit:
            return self._son_guncelleme

    def baslat(self):
        if self._is is not None:
            raise RuntimeError("oturum zaten baslatildi")
        self._uyandir_al, self._uyandir_ver = socket.socketpair()
        self._uyandir_al.setblocking(False)
        self._is = threading.Thread(target=self._calis, daemon=True,
                                    name="hc-yerel-%s" % self._adres)
        self._is.start()

    def durdur(self, zaman_asimi=5.0):
        self._dur.set()
        self._tetik.set()
        self._uyandir()
        if self._is is not None:
            self._is.join(zaman_asimi)
        for sok in (self._uyandir_al, self._uyandir_ver):
            if sok is not None:
                try:
                    sok.close()
                except OSError:
                    pass

    def simdi_dene(self):
        """Bekleyen oturum ("izin_yok" / "bekliyor") beklemeyi kisar ve
        hemen yeniden dener (izin yine her girisimde sorulur)."""
        self._tetik.set()

    def hazir_bekle(self, zaman_asimi):
        """En az bir el sikisma tamamlanana (True) ya da oturum kalici
        olarak bitene / sure dolana (False) dek bekler."""
        son_an = time.monotonic() + zaman_asimi
        with self._degisim:
            while (self.baglanti_sayisi == 0 and self._durum
                   not in ("anahtar_hatasi", "durdu")):
                kalan = son_an - time.monotonic()
                if kalan <= 0:
                    break
                self._degisim.wait(kalan)
            return self.baglanti_sayisi > 0

    def istek(self, kaynak, zaman_asimi=None):
        """Okuma istegi (GET, verisiz) -> cihazin RESPONSE mesaji.
        Izin listesi disi -> YazmaYasak; bagli degil / koptu -> Kopuk; hata
        kodu -> CihazHatasi; yanit yok -> TimeoutError."""
        salt_okuma_denetimi({"action": "GET", "resource": kaynak})
        return self._kuyruga(_Bekleyen(kaynak), zaman_asimi)

    def _kuyruga(self, bekleyen, zaman_asimi):
        """Istegi G/C is parcacigina birakir ve sonucunu bekler. Istek
        kuyruga girdigi BAGLANTIYA aittir: o baglanti koparsa Kopuk ile
        duser, sonraki baglantida GONDERILMEZ (_gidenleri_yaz)."""
        with self._kilit:
            if self._durum != "bagli":
                raise Kopuk("oturum bagli degil (%s)" % self._durum)
            bekleyen.baglanti_no = self._baglanti_no
            self._giden.append(bekleyen)
        return self._bekle(bekleyen, zaman_asimi)

    def _bekle(self, bekleyen, zaman_asimi):
        self._uyandir()
        if not bekleyen.olay.wait(zaman_asimi or self._istek_sn + 1.0):
            bekleyen.bitir(hata=TimeoutError("%s: yanit gelmedi"
                                             % bekleyen.kaynak))
        if bekleyen.hata is not None:
            raise bekleyen.hata
        return bekleyen.sonuc

    # --- yazma (faz 2; yalniz yazma_izni verilen oturumda) ---

    @property
    def yazma_izni(self):
        return self._yazma_izni

    def taze_mi(self):
        """Degerler BU baglantida (allMandatoryValues) okundu mu? Kopus
        sonrasi onbellek kalir ama eskidir: yazmadan once buna bakilir."""
        with self._kilit:
            return (self._durum == "bagli" and self._tam_okuma_no is not None
                    and self._tam_okuma_no == self._baglanti_no)

    def denetle(self, kaynak, veri, program=None):
        """Bu POST kapidan gecer mi? (hicbir sey gondermez) Gecmezse
        YazmaYasak. Canli tarif (aciklama_degisiklikleri) dahil."""
        giden_denetimi({"action": "POST", "resource": kaynak, "data": veri},
                       yazma_izni=self._yazma_izni, program=program,
                       canli=self.aciklama_degisiklikleri())

    def yaz(self, kaynak, veri, program=None, zaman_asimi=None):
        """Tek POST -> cihazin RESPONSE mesaji. Kapi disi -> YazmaYasak
        (hicbir sey gonderilmez); bagli degil / koptu -> Kopuk; hata kodu ->
        CihazHatasi; yanit yok -> TimeoutError. program: /ro/values secenek
        yazmasinin hedef icecegi (uid)."""
        self.denetle(kaynak, veri, program)
        return self._kuyruga(_Bekleyen(kaynak, "POST", veri, program),
                             zaman_asimi)

    def _izin(self):
        if self._yazma_izni is None:
            raise YazmaYasak("bu oturum salt okuma (yazma izni verilmedi)")
        return self._yazma_izni

    def guc_yaz(self, acik, zaman_asimi=None):
        """PowerState On (acik) / Standby. Bekleme moduna gecis icecek
        hazirlanirken yapilmaz (MakineHazirDegil). Bekleme modundan acilan
        makine once durular (SkipRinseOn kapaliysa): ciktan biraz sicak su
        akar, OperationState bir sure Run, sonra Ready."""
        izin = self._izin()
        if not acik:
            kapatma_on_denetimi(izin.aciklama, self.degerler())
        veri = [{"uid": izin.guc_uid, "value": izin.guc_degeri(acik)}]
        try:
            return self.yaz("/ro/values", veri, zaman_asimi=zaman_asimi)
        except CihazHatasi as hata:
            raise hata_cevir(hata) from None
        except (TimeoutError, Kopuk):
            raise KahveHatasi("Makine cevap vermedi.") from None

    def baslatma_adimlari(self, program, secenekler=(), yontem="birlikte"):
        """Icecek baslatmak icin SIRAYLA gidecek POST'lar: [(kaynak, veri)].
        Hicbir sey gondermez; her adim kapidan gecer, gecmezse YazmaYasak.

        yontem (YONTEMLER; secenek yoksa ikisi ayni tek mesaj):
          birlikte  (vars.) tek POST /ro/activeProgram {program, options:
                    [...]} — hcpy ve homeconnect_websocket boyle baslatir
          once_yaz  secenekler varsa once POST /ro/values [{uid, value}...],
                    sonra POST /ro/activeProgram {program, options: []}
                    (gorev tarifindeki EQ.700 iddiasi: secenekler baslatmayla
                    birlikte yollaninca 400; kaynaklarda dogrulanamadi).
                    /ro/values makinenin O AN SECILI programina uygulanir:
                    secili program hedef degilse program_baslat gondermeden
                    reddeder (secili_program_denetimi).
        """
        secenekler = [{"uid": s["uid"], "value": s["value"]}
                      for s in secenekler]
        if yontem not in YONTEMLER:
            raise ValueError("bilinmeyen baslatma yontemi: %r" % (yontem,))
        if yontem == "birlikte":
            adimlar = [("/ro/activeProgram",
                        [{"program": program, "options": secenekler}])]
        else:
            adimlar = ([("/ro/values", secenekler)] if secenekler else []) + [
                ("/ro/activeProgram", [{"program": program, "options": []}])]
        self._izin()
        for kaynak, veri in adimlar:
            self.denetle(kaynak, veri, program)
        return adimlar

    def on_denetim(self, program=None, secenekler=(), yontem="birlikte"):
        """Baslatma on denetimi (cihaza bir sey gitmez); uygun degilse
        KahveHatasi. once_yaz + secenek: secili program hedef olmali."""
        izin = self._izin()
        degerler = self.degerler()
        baslatma_on_denetimi(izin.aciklama, degerler, self.taze_mi())
        if yontem == "once_yaz" and secenekler:
            secili_program_denetimi(izin.aciklama, degerler, program)

    def baslatma_denetimi(self, program, secenekler=(), yontem="birlikte"):
        """Gondermeden: once yerel on denetim (KahveHatasi — kullaniciya
        soylenir: "once ac" vb.), sonra kapi (YazmaYasak). -> adimlar."""
        self.on_denetim(program, secenekler, yontem)
        return self.baslatma_adimlari(program, secenekler, yontem)

    def program_baslat(self, program, secenekler=(), yontem="birlikte",
                       zaman_asimi=None):
        """Icecek baslatir. Once baslatma_denetimi (on denetim + kapi; ikisi
        de tek bayt gondermeden reddeder), sonra adimlar sirayla, her
        birinin RESPONSE'u beklenerek gider; biri reddedilirse sonrakiler
        GITMEZ. Cihaz kodu -> hata_cevir; baslatmaya cevap yok ->
        SonucBilinmiyor (yeniden denenmez)."""
        adimlar = self.baslatma_denetimi(program, secenekler, yontem)
        for kaynak, veri in adimlar:
            try:
                self.yaz(kaynak, veri, program=program,
                         zaman_asimi=zaman_asimi)
            except CihazHatasi as hata:
                raise hata_cevir(hata) from None
            except (TimeoutError, Kopuk):
                if kaynak == "/ro/activeProgram":
                    raise SonucBilinmiyor(
                        "Makineden cevap gelmedi; içecek başlamış olabilir, "
                        "makineye bak.", kaynak=kaynak) from None
                raise KahveHatasi("Makine ayar yazımına cevap vermedi; "
                                  "içecek başlatılmadı.",
                                  kaynak=kaynak) from None
        return adimlar

    # --- ic ---

    def _uyandir(self):
        if self._uyandir_ver is not None:
            try:
                self._uyandir_ver.send(b"x")
            except OSError:
                pass

    def _durum_yaz(self, durum, hata=None):
        with self._degisim:
            self._durum = durum
            if hata is not None:
                self._son_hata = hata
            self._degisim.notify_all()

    def _baglanabilir(self):
        if self._baglanma_izni is None:
            return True
        try:
            return self._baglanma_izni() is True
        except Exception:
            self._gunluk("baglanma izni sorulamadi:\n"
                         + traceback.format_exc(limit=3))
            return False

    def _calis(self):
        deneme = 0
        while not self._dur.is_set():
            if not self._baglanabilir():
                # ev agi dogrulanmadi: anahtarli el sikisma YAPILMAZ
                self._durum_yaz("izin_yok", "baglanma izni yok (ev agi "
                                "dogrulanmadi)")
                if not self._yeniden_baglan:
                    break
                self._uyu(self._izin_bekleme)
                continue
            baslangic = time.monotonic()
            self.deneme_sayisi += 1
            try:
                self._oturum_kos()
            except ws_.AnahtarHatasi as hata:
                self._kapat()
                self._durum_yaz("anahtar_hatasi", _ozet(hata))
                self._gunluk("anahtar reddedildi; yeniden denenmeyecek")
                return
            except Exception as hata:   # oturum her hatada yeniden kurulur
                with self._kilit:
                    self._son_hata = _ozet(hata)
                if not isinstance(hata, (OSError, TimeoutError, ws_.Kapandi,
                                         ws_.WebSoketHatasi, MesajBozuk,
                                         ElSikismaHatasi, CihazHatasi)):
                    self._gunluk("beklenmeyen hata:\n"
                                 + traceback.format_exc(limit=5))
                else:
                    self._gunluk("baglanti bitti: " + _ozet(hata))
            finally:
                self._kapat()
            if self._dur.is_set() or not self._yeniden_baglan:
                break
            if time.monotonic() - baslangic >= self._kararli_sn:
                deneme = 0
            bekle = gecikme(deneme, self._ilk_gecikme, self._azami_gecikme)
            deneme += 1
            self._durum_yaz("bekliyor")
            self._uyu(bekle)
        self._durum_yaz("durdu")

    def _uyu(self, sure):
        """sure kadar ya da durdur() / simdi_dene() gelene dek bekler."""
        self._tetik.wait(sure)
        self._tetik.clear()

    def _kapat(self):
        """Baglantiyi kapatir, bekleyen istekleri Kopuk ile dusurur."""
        if self._ws is not None:
            self._ws.kapat()
            self._ws = None
        self._el_sikismada = False
        self._ilk_mesaj = None
        dusenler = list(self._bekleyenler.values())
        self._bekleyenler.clear()
        with self._degisim:
            dusenler += self._giden
            self._giden = []
            if self._durum == "bagli":
                # ayni kilitte: bundan sonra yaz()/istek() kuyruga girmez
                self._durum = "bekliyor"
                self._degisim.notify_all()
        for bekleyen in dusenler:
            bekleyen.bitir(hata=Kopuk("baglanti koptu"))

    def _oturum_kos(self):
        self._durum_yaz("baglaniyor")
        sok = ws_.tls_psk_baglan(self._adres, self.__anahtar, port=self._port,
                                 zaman_asimi=self._baglanti_sn,
                                 psk_kimligi=self._psk_kimligi)
        try:
            self._ws = ws_.WebSoket.el_sik(sok, self._adres, port=self._port,
                                           zaman_asimi=self._baglanti_sn)
        except BaseException:
            sok.close()
            raise
        with self._kilit:
            self._baglanti_no += 1
        self._durum_yaz("el_sikisma")
        self._el_sik()
        with self._kilit:
            self.baglanti_sayisi += 1
        self._durum_yaz("bagli")
        self._dongu()

    # -- yazma: TEK kapi --

    def _denetle(self, mesaj, program=None):
        giden_denetimi(mesaj, el_sikismada=self._el_sikismada,
                       ilk_mesaj=self._ilk_mesaj,
                       yazma_izni=self._yazma_izni, program=program,
                       canli=(self.aciklama_degisiklikleri()
                              if self._yazma_izni is not None else None))

    def _yaz(self, mesaj, program=None):
        """TEK yazma yolu: kapi (giden_denetimi) gecilmeden bayt gitmez."""
        self._denetle(mesaj, program)
        if self._ws is None:
            raise Kopuk("baglanti yok")
        self._ws.gonder_metin(mesaj_yaz(mesaj))
        with self._kilit:
            self._gonderilenler.append((mesaj["action"], mesaj["resource"]))

    def _yeni_mesaj(self, kaynak, eylem="GET", veri=None, surum=None):
        if surum is None:
            surum = self._servisler.get(kaynak[1:3], 1)
        mesaj = {"sID": self._sid, "msgID": self._msg_no,
                 "resource": kaynak, "version": surum, "action": eylem}
        self._msg_no += 1
        if veri is not None:
            mesaj["data"] = veri if isinstance(veri, list) else [veri]
        return mesaj

    # -- el sikisma (G/C is parcacigi, engelleyici) --

    def _el_sik(self):
        try:
            ilk = mesaj_coz(self._ws.al(self._baglanti_sn))
        except TimeoutError:
            raise ElSikismaHatasi("cihaz ilk mesaji (/ei/initialValues) "
                                  "yollamadi") from None
        if ilk["action"] != "POST" or ilk["resource"] != "/ei/initialValues":
            raise ElSikismaHatasi("ilk mesaj %s %s (initialValues "
                                  "bekleniyordu)" % (ilk["action"],
                                                     ilk["resource"]))
        try:
            ed_msg_id = int(ilk["data"][0]["edMsgID"])
        except (KeyError, IndexError, TypeError, ValueError):
            raise ElSikismaHatasi("initialValues'ta edMsgID yok") from None
        self._sid, self._msg_no = ilk["sID"], ed_msg_id
        self._bekleyenler.clear()
        with self._kilit:
            self._servisler = {}
            self._el_sikisma_hatalari = []
            self._gonderilenler = []
        self._el_sikismada, self._ilk_mesaj = True, ilk
        try:
            self._yaz({"sID": ilk["sID"], "msgID": ilk["msgID"],
                       "resource": "/ei/initialValues",
                       "version": ilk["version"], "action": "RESPONSE",
                       "data": [{"deviceType": (2 if ilk["version"] == 1
                                                else "Application"),
                                 "deviceName": self._cihaz_adi,
                                 "deviceID": self._cihaz_kimligi}]})
            self._ilk_mesaj = None
            self._esli("/ci/services", surum=1)
            if self._servisler.get("ci", 1) < 3:
                nonce = base64.urlsafe_b64encode(os.urandom(32)).decode(
                    "ascii").rstrip("=")
                self._esli("/ci/authentication", veri=[{"nonce": nonce}])
                self._tolere("/ci/info")
            if "iz" in self._servisler:
                self._tolere("/iz/info")
            # ei servisi listede yoksa surumu initialValues'in kendisi
            # soyler (o bir ei mesaji; bu makinede 2).
            ei_surumu = self._servisler.get("ei", ilk["version"])
            if ei_surumu == 2:
                self._yaz(self._yeni_mesaj("/ei/deviceReady", "NOTIFY",
                                           surum=ei_surumu))
        finally:
            self._el_sikismada, self._ilk_mesaj = False, None
        # Degerler ve aciklama degisiklikleri birbirinden bagimsiz: biri
        # (zaman asimi dahil) bozulursa oteki yine istenir. Gec gelen yanit
        # _mesaj_isle'de yine onbellege islenir.
        self._tolere("/ro/allMandatoryValues", zaman_asimi_da=True)
        self._tolere("/ro/allDescriptionChanges", zaman_asimi_da=True)

    def _tolere(self, kaynak, zaman_asimi_da=False):
        hatalar = (CihazHatasi, MesajBozuk) + ((TimeoutError,)
                                               if zaman_asimi_da else ())
        try:
            return self._esli(kaynak)
        except hatalar as hata:
            self._el_sikisma_hatasi(kaynak, hata)
            return None

    def _el_sikisma_hatasi(self, kaynak, hata):
        kayit = {"kaynak": kaynak, "hata": _ozet(hata)}
        if isinstance(hata, CihazHatasi):
            kayit["kod"] = hata.kod
        with self._kilit:
            self._el_sikisma_hatalari.append(kayit)
        self._gunluk("%s okunamadi: %s" % (kaynak, _ozet(hata)))

    def _esli(self, kaynak, veri=None, surum=None):
        """Istek yolla, yanitini bekle (arada gelenleri isle). G/C is
        parcacigindan, el sikismada."""
        mesaj = self._yeni_mesaj(kaynak, "GET", veri, surum)
        self._yaz(mesaj)
        son_an = time.monotonic() + self._istek_sn
        while True:
            kalan = son_an - time.monotonic()
            if kalan <= 0:
                raise TimeoutError("%s: yanit gelmedi" % kaynak)
            try:
                metin = self._ws.al(kalan)
            except TimeoutError:
                raise TimeoutError("%s: yanit gelmedi" % kaynak) from None
            try:
                gelen = mesaj_coz(metin)
            except MesajBozuk as hata:
                if hata.msg_id == mesaj["msgID"]:
                    raise
                self._gunluk("cozulemeyen mesaj atlandi")
                continue
            if (gelen["action"] == "RESPONSE"
                    and gelen["msgID"] == mesaj["msgID"]):
                if gelen.get("code") is not None:
                    raise CihazHatasi(gelen["code"], kaynak)
                self._veri_isle(gelen)
                return gelen
            self._mesaj_isle(gelen)

    # -- surekli dongu (G/C is parcacigi) --

    def _dongu(self):
        ws = self._ws
        simdi = time.monotonic()
        sonraki_ping = simdi + self._ping_araligi
        ping_ani = None
        bitis = (simdi + self._azami_oturum_sn
                 if self._azami_oturum_sn else None)
        while not self._dur.is_set():
            for metin in ws.mesajlar():
                self._metin_isle(metin)
            self._gidenleri_yaz()
            simdi = time.monotonic()
            if ping_ani is not None:
                if ws.son_pong is not None and ws.son_pong >= ping_ani:
                    ping_ani = None
                elif simdi >= ping_ani + self._pong_bekleme:
                    raise ws_.Kapandi("pong gelmedi (%.0f sn)"
                                      % self._pong_bekleme)
            if simdi >= sonraki_ping:
                ws.ping()
                if ping_ani is None:
                    ping_ani = simdi
                sonraki_ping = simdi + self._ping_araligi
            if bitis is not None and simdi >= bitis:
                raise ws_.Kapandi("planli yenileme (%.0f sa)"
                                  % (self._azami_oturum_sn / 3600))
            for msg_id, bekleyen in list(self._bekleyenler.items()):
                if simdi >= bekleyen.son_an:
                    del self._bekleyenler[msg_id]
                    bekleyen.bitir(hata=TimeoutError(
                        "%s: yanit gelmedi" % bekleyen.kaynak))
            anlar = [sonraki_ping] + [b.son_an for b in
                                      self._bekleyenler.values()]
            if ping_ani is not None:
                anlar.append(ping_ani + self._pong_bekleme)
            if bitis is not None:
                anlar.append(bitis)
            bekle = min(AZAMI_DONGU_BEKLEME_SN, max(0.0, min(anlar) - simdi))
            soket_hazir, uyandirici_hazir = ws.okunabilir_bekle(
                bekle, self._uyandir_al)
            if uyandirici_hazir:
                try:
                    while self._uyandir_al.recv(4096):
                        pass
                except (BlockingIOError, InterruptedError):
                    pass
            if soket_hazir:
                ws.oku(self._baglanti_sn)

    def _gidenleri_yaz(self):
        with self._kilit:
            liste, self._giden = self._giden, []
            baglanti_no = self._baglanti_no
        for sira, bekleyen in enumerate(liste):
            try:
                self._gideni_yaz(bekleyen, baglanti_no)
            except BaseException:
                # baglanti bu yazmada koptu: sirada kalanlar gitmeyecek
                for kalan in liste[sira + 1:]:
                    kalan.bitir(hata=Kopuk("baglanti koptu"))
                raise

    def _gideni_yaz(self, bekleyen, baglanti_no):
        if bekleyen.olay.is_set():          # cagiran vazgecti (zaman asimi)
            return
        if bekleyen.baglanti_no != baglanti_no:
            # onceki baglantida kuyruga girdi: yeni baglantida GITMEZ
            bekleyen.bitir(hata=Kopuk("baglanti koptu; istek gonderilmedi"))
            return
        taslak = {"action": bekleyen.eylem, "resource": bekleyen.kaynak}
        if bekleyen.veri is not None:
            taslak["data"] = bekleyen.veri
        try:
            # msgID ayrilmadan once: reddedilen istek numara harcamaz
            self._denetle(taslak, bekleyen.program)
        except YazmaYasak as hata:
            bekleyen.bitir(hata=hata)
            return
        mesaj = self._yeni_mesaj(bekleyen.kaynak, bekleyen.eylem,
                                 bekleyen.veri)
        bekleyen.msg_id = mesaj["msgID"]
        bekleyen.son_an = time.monotonic() + self._istek_sn
        # once kayit: gonderirken koparsa _kapat Kopuk ile dusurur
        self._bekleyenler[bekleyen.msg_id] = bekleyen
        try:
            self._yaz(mesaj, program=bekleyen.program)
        except YazmaYasak as hata:          # hicbir bayt gitmedi
            self._bekleyenler.pop(bekleyen.msg_id, None)
            bekleyen.bitir(hata=hata)

    def _metin_isle(self, metin):
        try:
            mesaj = mesaj_coz(metin)
        except MesajBozuk as hata:
            bekleyen = self._bekleyenler.pop(hata.msg_id, None)
            if bekleyen is not None:
                bekleyen.bitir(hata=hata)
            self._gunluk("cozulemeyen mesaj (msgID %s)" % hata.msg_id)
            return
        self._mesaj_isle(mesaj)

    def _mesaj_isle(self, mesaj):
        eylem, kaynak = mesaj["action"], mesaj["resource"]
        if eylem == "RESPONSE":
            bekleyen = self._bekleyenler.pop(mesaj["msgID"], None)
            if bekleyen is None:
                # Zaman asimindan sonra gelen yanit: verisi yine islenir.
                self._gunluk("gec/beklenmeyen yanit: %s msgID %s"
                             % (kaynak, mesaj["msgID"]))
                if mesaj.get("code") is None and kaynak in OKUMA_IZINLI:
                    self._veri_isle(mesaj)
                return
            if mesaj.get("code") is not None:
                bekleyen.bitir(hata=CihazHatasi(mesaj["code"], kaynak))
                return
            # Yazma (POST) yanitindaki veri cihazin durumu sayilmaz (yalniz
            # yankisi olabilir): degerler yalniz okuma ve NOTIFY'dan gelir.
            if kaynak in OKUMA_IZINLI:
                self._veri_isle(mesaj)
            bekleyen.bitir(sonuc=mesaj)
        elif eylem == "NOTIFY":
            self._veri_isle(mesaj)
            if self._dinleyici is not None:
                try:
                    self._dinleyici(mesaj)
                except Exception:
                    self._gunluk("dinleyici hatasi:\n"
                                 + traceback.format_exc(limit=3))
        elif eylem == "POST" and kaynak == "/ei/initialValues":
            raise ws_.Kapandi("cihaz oturumu yeniden baslatti")
        else:
            # Cihazdan gelen istek: faz 1'de CEVAP VERILMEZ.
            self._gunluk("cihazdan beklenmeyen %s %s (cevapsiz)"
                         % (eylem, kaynak))

    def _veri_isle(self, mesaj):
        kaynak = mesaj["resource"]
        veri = mesaj.get("data") or []
        with self._kilit:
            if kaynak == "/ci/services":
                for oge in veri:
                    if isinstance(oge, dict) and "service" in oge:
                        try:
                            self._servisler[str(oge["service"])] = int(
                                oge.get("version", 1))
                        except (TypeError, ValueError):
                            pass
            elif kaynak in ("/iz/info", "/ci/info"):
                if veri and isinstance(veri[0], dict):
                    self._bilgi = dict(veri[0])
            elif kaynak in ("/ro/allMandatoryValues", "/ro/values"):
                for oge in veri:
                    uid = _uid(oge)
                    if uid is not None and "value" in oge:
                        self._degerler[uid] = oge["value"]
                self._son_guncelleme = time.time()
                if kaynak == "/ro/allMandatoryValues":
                    self._tam_okuma_no = self._baglanti_no
            elif kaynak in ("/ro/allDescriptionChanges",
                            "/ro/descriptionChange"):
                for oge in veri:
                    uid = _uid(oge)
                    if uid is not None:
                        hedef = self._aciklama_degisiklikleri.setdefault(
                            uid, {})
                        hedef.update({k: v for k, v in oge.items()
                                      if k != "uid"})


def _uid(oge):
    if not isinstance(oge, dict):
        return None
    try:
        return int(oge["uid"])
    except (KeyError, TypeError, ValueError):
        return None
