"""Ev agi denetimi: "bu bilgisayar su an EV aginda mi?"

Neden: servis bir dizustunde kosuyor; dizustu baska Wi-Fi'lara, VPN'e
baglanabilir. Adres onarimi (ev/onarim.py) aga kesif yayini, /24 supurmesi
ve kimlik yoklamasi cikarir; saglik yoklamasi kayitli adreslere token'li
istek yollar. Bunlarin hicbiri yabanci bir agda yapilmamali: oradaki
192.168.1.50 baskasinin cihazidir.

Alt ag eslesmesi yetmez (192.168.1.x her yerde). Evi taniyan sey ag gecidinin
(modemin) MAC adresidir:
  - isletim sisteminin varsayilan ag gecidi (ev/ag.py varsayilan_gecit)
    bu makinenin /24'unde olmali, VE
  - komsu (ARP) tablosundaki MAC'i, ev aginda BIR KEZ ogrenilmis MAC'lerden
    biri olmali (ev/ogrenilen.json "_ev_agi").

Durumlar (Durum.kod; `evde` API'ye de cikar):
  evde         True   ag gecidinin MAC'i taninan MAC
  baska_ag     False  ag gecidi okunuyor ama MAC'i taninmiyor: baska bir ag
                      — ya da modem degisti (yeniden tanitma: asagida).
                      Ag gecidi bu makinenin /24'unde OLMASA da (genis ag:
                      otel, kampus) komsu tablosunda MAC'i gorunuyor ve
                      taninmiyorsa yine baska_ag.
  ag_yok       False  bu makine hicbir aga bagli degil
  okunamadi    None   ev agi biliniyor ama su an ag gecidi / MAC'i
                      okunamiyor (tum trafigi tasiyan VPN — tunel ag
                      gecidinin MAC'i olmaz —, birden cok varsayilan yol,
                      `arp` calismiyor). Emin degiliz: saglik/onarim KAPALI
                      tarafta kalir; sunucu komutlari ENGELLEMEZ (evde VPN).
  ogrenilmedi  None   ev agi henuz hic taninmadi

`evde` True olmadikca: kesif yok, supurme yok, kayitli olmayan adrese
yoklama yok, kayitli adrese saglik() (token) yok, cihazlara vurus yok,
bildirim yok. Bulut cihazlari (adresi olmayanlar) her durumda yoklanir.

Ogrenme (ag gecidini "ev" diye kaydetme):
  - Kendiliginden, YALNIZ hic taninmamisken: kayitli cihazlarin acik bir
    cogunlugu kayitli adreslerinde KIMLIKLERIYLE birebir dogrulaninca
    (onarim.py tanima_esigi). Yabanci agda baskasinin ampulu "cevap verir"
    ama kimligi tutmaz; cogunlugun kimligi tutuyorsa orasi evdir. O ana dek
    kayitli adreslere yalniz sirsiz kimlik yoklamasi gider (saglik() yok).
  - Taninan bir ag varken kendiliginden YENIDEN ogrenme yok: bunun icin
    "evde degil" sayilan agda cihazlari yoklamak gerekirdi — tam da
    yapilmamasi gereken sey. Modem degisince bilerek, elle:
        python -m ev.arac.onar --ev-agi-ogren
    (kimlikleri once kayitli adreslerde, yetmezse agda bir kez arayarak
    sayar; cogunluk tutarsa yeni ag gecidini kaydeder).

Bu modul aga yalniz TEK tur paket cikarir: ag gecidinin MAC'i komsu
tablosunda yoksa ona tek kucuk UDP datagrami (Ag.durt; en sik 30 sn'de
bir). Hedef kendi varsayilan ag gecidimizdir — butun trafigimizin zaten
gittigi yer. Gerisi yalniz okumadir (yol tablosu, komsu tablosu).

API'ye cikan metinler sabit Turkce cumlelerdir: adres ve MAC icermez.
"""
import collections
import threading
import time

from ev import ag as ag_

EVDE = "evde"
BASKA_AG = "baska_ag"
AG_YOK = "ag_yok"
OKUNAMADI = "okunamadi"
OGRENILMEDI = "ogrenilmedi"
BEKLIYOR = "bekliyor"           # yalniz ozet(): henuz hic denetlenmedi

MESAJLAR = {
    EVDE: "ev ağında",
    # Panel seridi bu iki cumleyi sahibine aynen gosterir (on ek atilir):
    # ozne ev sunucusu, teknik soz yok.
    BASKA_AG: ("ev ağında değil: ev sunucusu şu an başka bir ağa bağlı "
               "(modem değiştiyse ev ağı yeniden tanıtılmalı)"),
    AG_YOK: "ev sunucusu hiçbir ağa bağlı değil",
    OKUNAMADI: ("ev ağı doğrulanamadı: ağ geçidi okunamıyor (VPN açık "
                "olabilir)"),
    OGRENILMEDI: ("ev ağı henüz tanınmadı: kayıtlı cihazların çoğu "
                  "kimliğiyle doğrulanınca kendiliğinden tanınır"),
    BEKLIYOR: "henüz denetlenmedi",
}
_EVDE_DEGERI = {EVDE: True, BASKA_AG: False, AG_YOK: False,
                OKUNAMADI: None, OGRENILMEDI: None, BEKLIYOR: None}

GECERLILIK_SN = 10.0     # denetim sonucu bu kadar sure yeniden kullanilir

Durum = collections.namedtuple("Durum", "kod evde mesaj")


def _durum(kod):
    return Durum(kod, _EVDE_DEGERI[kod], MESAJLAR[kod])


class EvAgi:
    """ag: ev.ag.Ag (servisin kullandigiyla AYNI nesne). kalici:
    kayit.Ogrenilen benzeri (ev_agi_oku / ev_agi_yaz); None ise taninan ag
    yalniz bellekte tutulur (testler)."""

    def __init__(self, ag, kalici=None, saat=time.monotonic,
                 duvar=time.time):
        self._ag, self._kalici = ag, kalici
        self._saat, self._duvar = saat, duvar
        self._kilit = threading.Lock()
        self._bellek = []           # kalici yokken: [{"adres", "mac"}]
        self._son = None            # (tekduze an, Durum)
        self._son_zaman = None      # duvar saati (API)
        self._gorulen = (None, None)

    # --- kayitli ag gecitleri ---

    def bilinen(self):
        """Taninan ag gecitleri: [{"adres", "mac"}]; okunamazsa []."""
        if self._kalici is None:
            return list(self._bellek)
        try:
            return list(self._kalici.ev_agi_oku())
        except Exception:
            return []

    def _bilinen_maclar(self):
        return {m for m in (ag_.mac_sade(g.get("mac"))
                            for g in self.bilinen()) if m}

    # --- denetim ---

    def denetle(self, taze=False, durt=True):
        """Su anki durum (Durum). Sonuc GECERLILIK_SN boyunca yeniden
        kullanilir; taze=True yeniden okutur. durt=False: ag gecidine o tek
        paket de gonderilmez (yalniz okuma)."""
        with self._kilit:
            simdi = self._saat()
            if (not taze and self._son is not None
                    and simdi - self._son[0] < GECERLILIK_SN):
                return self._son[1]
            sonuc = self._denetle(durt)
            self._son = (simdi, sonuc)
            self._son_zaman = self._duvar()
            return sonuc

    def _gecit_oku(self, durt):
        """(ag gecidi adresi | None, sade MAC | None) — su an gorulen."""
        gecit = self._ag.gecit()
        mac = self._ag.ham_mac(gecit) if gecit else None
        if gecit and mac is None and durt and self._ag.durt(gecit):
            mac = self._ag.ham_mac(gecit)
        self._gorulen = (gecit, mac)
        return gecit, mac

    def _denetle(self, durt):
        if not self._ag.yenile():
            self._gorulen = (None, None)
            return _durum(AG_YOK)
        bilinen = self._bilinen_maclar()
        gecit, mac = self._gecit_oku(durt)
        if not bilinen:
            return _durum(OGRENILMEDI)
        if gecit is None and self._yabanci_gecit(bilinen):
            return _durum(BASKA_AG)
        if gecit is None or mac is None:
            return _durum(OKUNAMADI)
        return _durum(EVDE if mac in bilinen else BASKA_AG)

    def _yabanci_gecit(self, bilinen):
        """Ag gecidi /24'umuzde degil (gecit() None). Tunel mi, yoksa genis
        bir yabanci ag mi? Ayni baglantidaki gercek ag gecidinin komsu
        tablosunda MAC'i olur; o MAC taninan MAC degilse baska bir agdayiz.
        Yalniz okur: /24 disina durtme paketi GONDERILMEZ. (MAC taninan bir
        MAC ise "evde" denmez — o yine /24 eslesmesi ister — emin degiliz.)"""
        ham = self._ag.ham_gecit()
        if ham is None:
            return False
        mac = self._ag.komsu_mac(ham)
        return mac is not None and mac not in bilinen

    def gorulen(self):
        """Son denetimde gorulen (ag gecidi adresi, sade MAC) — yalniz komut
        satiri araci icin; API'ye cikmaz."""
        return self._gorulen

    def ozet(self):
        """API icin son denetimin ozeti (adres/MAC icermez):
        {"evde": True | False | None, "durum", "mesaj", "zaman"}."""
        with self._kilit:
            d = self._son[1] if self._son is not None else _durum(BEKLIYOR)
            zaman = self._son_zaman
        return {"evde": d.evde, "durum": d.kod, "mesaj": d.mesaj,
                "zaman": None if zaman is None else int(zaman)}

    # --- ogrenme ---

    def ogren(self, degistir=False):
        """Su anki ag gecidini "ev agi" olarak kaydeder -> (oldu mu, kisa
        Turkce neden). Kimin cagirabilecegi burada DENETLENMEZ: cagiran
        (onarim.py) once cihaz kimliklerinin cogunlugunu dogrulamis olmali.
        degistir=True: onceki ag gecitleri unutulur."""
        with self._kilit:
            if not self._ag.yenile():
                return False, MESAJLAR[AG_YOK]
            gecit, mac = self._gecit_oku(durt=True)
            if gecit is None:
                return False, ("ağ geçidi okunamadı (VPN açık olabilir ya "
                               "da birden çok varsayılan yol var)")
            if mac is None:
                return False, "ağ geçidinin MAC adresi okunamadı"
            try:
                if self._kalici is not None:
                    self._kalici.ev_agi_yaz(gecit, ag_.mac_yaz(mac),
                                            degistir=degistir)
                else:
                    eski = [] if degistir else [
                        g for g in self._bellek
                        if ag_.mac_sade(g["mac"]) != mac]
                    self._bellek = [{"adres": gecit,
                                     "mac": ag_.mac_yaz(mac)}] + eski
            except Exception as hata:
                return False, ("ev ağı kaydedilemedi (%s)"
                               % type(hata).__name__)
            self._son = None        # bir sonraki denetim taze okusun
            return True, "ev ağı tanındı"
