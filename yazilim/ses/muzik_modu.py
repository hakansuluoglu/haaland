"""Muzik modu: dinleyici ile analizci + isik sefi arasindaki yapistirici.

Mod acikken dugumden gelen ses YAZIYA DOKULMEZ, buluta gitmez, sohbete
girmez, gunluk sayaca dokunmaz: yalniz MuzikAnalizci'ye (yerel, numpy)
gider. Dinleyici bu modulu su dar arayuzden kullanir:

  komut(metin)      "müzik modunu aç/kapat", "müzik modu romantik olsun"
                    -> sesli cevap metni; muzik komutu degilse None
  bekliyor          acilmasi istendi, dinleyici uygun ani bekliyor
  baslat(kaynak)    dinleyici turu kapattiktan sonra cagirir
  acik              True iken dinleyici sesi konusma yoluna SOKMAZ
  akis_basladi() / akis_durdu()   dugumden gelen akis olaylari
  parca(ornekler)   ham musluk (ham_alici) olmayan kaynaklarda ses
  adim()            bekci kontrolleri; False = mod bitti
  kapat(neden)      her yerden cagrilabilir (HTTP, sinyal, dinleyici)
  bekle(sure)       lambalarin geri yuklenmesini bekle (program kapanirken)

Acma / kapama yollari:
  ac     sesle ("müzik modunu aç" — mod kapaliyken siradan bir komut olarak
         yaziya dokulur) ya da HTTP POST /muzik/ac
  kapat  HTTP POST /muzik/kapat; dugumde "Okay Nabu" ya da orta dugme
         (firmware surekli akisi keser -> akis_durdu -> DURMA_BEKLEME_SN
         icinde yeniden baslamazsa mod biter); sessizlik / en uzun sure;
         ses akisi kesilirse; dinleyici kapanirsa (finally + SIGTERM).
Hicbiri konusma tanimaya dayanmaz.

Zamanlama: analizci ornek sayar; sef duvar saatiyle calisir. Kopru:
  ornek n'in odada duyuldugu an ~= t0 + n / 16000 - MIK_GECIKME_SN
t0, paketlerin varis anlarinin en erken olanindan kestirilir (ag gecikmesi
yalniz gec getirir, erken getirmez).
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from ses import komut as komut_modulu
from ses import muzik_sef
from ses.muzik_analiz import ORNEK_HIZI, MuzikAnalizci

TIK_SN = 0.025              # sef dongusu (40 Hz)
MIK_GECIKME_SN = 0.08       # mikrofon -> paket varisi (tahmin; dugumde olculmedi)
AKIS_BEKLEME_SN = 3.0       # anahtar acildi, akis baslamadi: yeniden dene
AKIS_DENEME = 3
DURMA_BEKLEME_SN = 2.0      # dugum akisi kesti: bu surede geri gelmezse bitir
PAKET_BEKLEME_SN = 5.0      # akis "acik" ama paket yok: anahtari yeniden ac
PAKET_BITIR_SN = 20.0       # hala paket yok: bitir
KOPUKLUK_SN = 0.5           # paketler arasi bundan uzun bosluk = akis koptu
SAAT_KAYMASI = 1e-4         # t0 kestirimi saniyede en cok bu kadar ileri kayar
VARSAYILAN_PORT = 8758
KAYIT_EN_UZUN_SN = 600.0
IZ_ARALIK_SN = 15.0         # kayda (log) bu aralikla bir olcum satiri
SON_KAPANIS_SN = 30.0       # "kapat" denince "zaten kapali" yerine "kapattim"

# Kelime BASLANGICLARI (sadelestirilmis: ç->c, ş->s, ı->i ...)
_AC_KOKLERI = ("ac", "basla", "uy", "gec", "yap", "ol", "calis", "oyna")
_KAPAT_KOKLERI = ("kapa", "bitir", "bitsin", "durdur", "dursun", "iptal",
                  "sondur", "cik")
_STIL_SOZLERI = {
    "enerjik": "enerjik", "tekno": "enerjik", "techno": "enerjik",
    "parti": "enerjik", "hareketli": "enerjik", "disko": "enerjik",
    "sakin": "sakin", "romantik": "sakin", "yavas": "sakin",
    "notr": "notr", "normal": "notr", "ambiyans": "notr",
    "otomatik": "otomatik",
}
_STIL_ADLARI = {"enerjik": "enerjik", "sakin": "sakin", "notr": "nötr",
                "otomatik": "otomatik"}
EN_COK_KELIME = 7

_SADE = str.maketrans("çğıöşüâî", "cgiosuai")


def _sade_kelimeler(metin):
    kucuk = metin.translate(komut_modulu._TR_INDIR).lower().translate(_SADE)
    return komut_modulu._kelimelere_ayir(kucuk)


def komut_coz(metin):
    """Cumle muzik modu komutu mu?  ("ac" | "kapat", stil | None) ya da None.

    Cumlede "müzik" + ("mod" ya da "ışık") gecmeli; uzun cumleler komut
    degil sohbettir. "ışıkları kapat" (müzik yok) BIZIM DEGIL: ev katmanina
    gider. "disko modu" da kabul edilir."""
    if not metin:
        return None
    kelimeler = _sade_kelimeler(metin)
    if not kelimeler or len(kelimeler) > EN_COK_KELIME:
        return None
    muzik = any(k.startswith(("muzik", "muzig")) for k in kelimeler)
    disko = any(k.startswith("disko") for k in kelimeler)
    mod = any(k.startswith("mod") for k in kelimeler)
    isik = any(k.startswith("isik") for k in kelimeler)
    if not ((muzik and (mod or isik)) or (disko and (mod or isik))):
        return None
    if any(k in ("acma", "baslatma", "yapma", "kapatma") for k in kelimeler):
        return None  # olumsuz: komut yok, cumle sohbete gider
    if any(k.startswith(_KAPAT_KOKLERI) for k in kelimeler):
        return ("kapat", None)
    stil = None
    for k in kelimeler:
        for soz, ad in _STIL_SOZLERI.items():
            if k.startswith(soz):
                stil = stil or ad
    # "müzik modu açık mı?" soru, komut degil: "açık" ac sayilmaz.
    ac = any(k.startswith(_AC_KOKLERI) and not k.startswith("acik")
             for k in kelimeler)
    if ac or stil or len(kelimeler) <= 2:
        return ("ac", stil)
    return None


class ArkaPlanLamba:
    """Lambayi sarar: gonder() asla beklemez. Bir is parcacigi en SON
    komutu yollar; lamba yavassa aradaki komutlar atilir (eski renk yerine
    guncel renk). Diger cagrilar dogrudan lambaya gider.

    Sefin guvenlik sayimi kendi yolladigi komutlar uzerindendir; komut
    atilinca lambaya ULASAN akis degisir. Bu yuzden iki kural burada, telin
    hemen onunde bir kez daha uygulanir:
      - Lambanin gercekte aldigi son parlakliga gore >= BUYUK_ADIM olan bir
        adim, sef onu "buyuk adim" diye saymadiysa (kucuk adimlar atilarak
        birikmisse) BUYUK_ADIM - 1'e kirpilir.
      - Gercek gonderimler arasinda da en az aralik birakilir (takilan
        komut bitince bekleyenler ust uste gitmesin)."""

    ARALIK_PAYI_SN = 0.03   # zamanlama oynamasi icin; normalde beklenmez

    def __init__(self, lamba):
        self._lamba = lamba
        self.kimlik, self.aile = lamba.kimlik, lamba.aile
        self._kilit = threading.Lock()
        self._olay = threading.Event()
        self._dur = threading.Event()
        self._bekleyen = None
        self._bekleyen_buyuk = False
        self._son_istenen = None    # sefin en son istedigi parlaklik
        self._son_giden = None      # lambaya gercekten giden son parlaklik
        self._son_gonderim = None
        self._hata = None
        self._bitti = False
        self._parcacik = None
        self.atilan = 0
        self.kirpilan = 0

    @property
    def aralik_sn(self):
        return self._lamba.aralik_sn

    @property
    def gecikme_sn(self):
        return self._lamba.gecikme_sn

    def goruntu_al(self):
        return self._lamba.goruntu_al()

    def baslat(self):
        self._lamba.baslat()
        self._parcacik = threading.Thread(target=self._dongu, daemon=True)
        self._parcacik.start()

    def gonder(self, rgb, parlaklik, gecis_ms):
        with self._kilit:
            if self._hata is not None:
                hata, self._hata = self._hata, None
                raise hata
            # Sef bu adimi buyuk adim olarak saydi mi? (ilk komut: sef onu
            # goruntudeki parlakliga gore sayar)
            buyuk = (self._son_istenen is None or abs(
                parlaklik - self._son_istenen) >= muzik_sef.BUYUK_ADIM)
            self._son_istenen = parlaklik
            if self._bekleyen is not None:
                self.atilan += 1
                # atilan komut sayilmis bir buyuk adimsa hakki yenisine gecer
                buyuk = buyuk or self._bekleyen_buyuk
            self._bekleyen = (rgb, parlaklik, gecis_ms)
            self._bekleyen_buyuk = buyuk
        self._olay.set()

    def _dongu(self):
        while True:
            self._olay.wait()
            if self._son_gonderim is not None:
                kalan = (self._son_gonderim + max(
                    muzik_sef.EN_AZ_ARALIK_SN,
                    self._lamba.aralik_sn - self.ARALIK_PAYI_SN)
                    - time.monotonic())
                if kalan > 0 and self._dur.wait(kalan):
                    return
            with self._kilit:
                if self._bitti:
                    return
                komut, buyuk = self._bekleyen, self._bekleyen_buyuk
                self._bekleyen, self._bekleyen_buyuk = None, False
                self._olay.clear()
            if komut is None:
                continue
            rgb, p, gecis = komut
            onceki = self._son_giden
            if (onceki is not None and not buyuk
                    and abs(p - onceki) >= muzik_sef.BUYUK_ADIM):
                p = onceki + (muzik_sef.BUYUK_ADIM - 1) * (
                    1 if p > onceki else -1)
                self.kirpilan += 1
            self._son_gonderim = time.monotonic()
            self._son_giden = p
            try:
                self._lamba.gonder(rgb, p, gecis)
            except Exception as hata:
                with self._kilit:
                    self._hata = hata

    def _durdur(self):
        with self._kilit:
            self._bitti = True
            self._bekleyen = None
        self._dur.set()
        self._olay.set()
        if self._parcacik is not None:
            self._parcacik.join(1.0)

    def geri_yukle(self, goruntu):
        self._durdur()  # geri yuklemenin ustune muzik komutu dusmesin
        self._lamba.geri_yukle(goruntu)

    def kapat(self):
        self._durdur()
        self._lamba.kapat()

    def tani(self):
        """Lambanin kendi tanisi (varsa) + atilan komut sayisi."""
        islev = getattr(self._lamba, "tani", None)
        bilgi = dict(islev() or {}) if callable(islev) else {}
        if self.atilan:
            bilgi["atilan"] = self.atilan
        if self.kirpilan:
            bilgi["kirpilan"] = self.kirpilan
        return bilgi


class MuzikModu:
    def __init__(self, lamba_kur, depo=None, saat=time.monotonic,
                 arka_planda=True, sef_ayar=None, analizci_kur=None,
                 kanal=0, kayit_klasoru=None, iz=None):
        self._lamba_kur = lamba_kur
        self._depo = depo
        self._saat = saat
        self._arka_planda = arka_planda
        self._sef_ayar = dict(sef_ayar or {})
        self._analizci_kur = analizci_kur or MuzikAnalizci
        self._kanal = 1 if kanal == 1 else 0
        self._kayit_klasoru = kayit_klasoru
        self._iz = iz or (lambda mesaj: None)
        self._kilit = threading.RLock()
        self.durum = "kapali"       # kapali | istendi | acik
        self.son_neden = None
        self._son_kapanis = None
        self._istenen_stil = None
        self._kapalilari_da = False
        self._sef = None
        self._analizci = None
        self._kaynak = None
        self._parcacik = None
        self._bitis = None
        self._musluk = False
        self._anahtarli = False
        self._akis = None           # bekleniyor | akiyor | durdu
        self._akis_ani = 0.0
        self._deneme = 0
        self._son_paket = None
        self._t0 = None
        self._beslenen = 0
        self._kayit = None
        self._bas_ani = None

    # --- dinleyicinin okudugu bayraklar ---

    @property
    def acik(self):
        return self.durum == "acik"

    @property
    def bekliyor(self):
        return self.durum == "istendi"

    # --- komutlar (ses ve HTTP ayni yerden gecer) ---

    def komut(self, metin):
        cozum = komut_coz(metin)
        if cozum is None:
            return None
        eylem, stil = cozum
        if eylem == "kapat":
            return self.kapat_iste()
        return self.ac_iste(stil)

    def ac_iste(self, stil=None, kapalilari_da=False):
        """Modu acmayi ister; sesli cevap metnini dondurur."""
        with self._kilit:
            if stil is not None and stil not in _STIL_ADLARI:
                return "Böyle bir ışık stili bilmiyorum."
            if self.durum == "acik":
                if stil is None:
                    return "Müzik modu zaten açık."
                self.stil_sec(stil)
                return "Işıklar %s stile geçti." % _STIL_ADLARI[stil]
            self._istenen_stil = stil
            self._kapalilari_da = bool(kapalilari_da)
            self.durum = "istendi"
            self.son_neden = None
        if stil in (None, "otomatik"):
            return "Müzik modu açılıyor."
        return "Müzik modu %s stilde açılıyor." % _STIL_ADLARI[stil]

    def kapat_iste(self):
        with self._kilit:
            if self.durum == "kapali":
                yeni = (self._son_kapanis is not None and
                        self._saat() - self._son_kapanis < SON_KAPANIS_SN)
                return ("Müzik modunu kapattım." if yeni
                        else "Müzik modu zaten kapalı.")
        self.kapat("istek")
        return "Müzik modunu kapattım."

    def stil_sec(self, ad):
        """ad: enerjik | sakin | notr | otomatik. Gecerliyse True."""
        if ad not in _STIL_ADLARI:
            return False
        with self._kilit:
            self._istenen_stil = ad
            if self._sef is not None:
                self._sef.stil_zorla(None if ad == "otomatik" else ad)
        return True

    # --- baslat ---

    def baslat(self, kaynak=None):
        """Dinleyici, acik bir konusma turu kalmayinca cagirir."""
        with self._kilit:
            if self.durum != "istendi":
                return
            if self._parcacik is not None and self._parcacik.is_alive():
                return  # onceki kosunun geri yuklemesi suruyor: sonra dene
            self.durum = "acik"
            self._bitis = None
            self._kaynak = kaynak
            self._analizci = self._analizci_kur()
            self._t0, self._beslenen, self._son_paket = None, 0, None
            self._bas_ani = self._saat()
            self._musluk = hasattr(kaynak, "ham_alici")
            self._anahtarli = bool(getattr(kaynak, "cihaz_uyandirma", False))
            self._kayit = _Kayit(self._kayit_klasoru) \
                if self._kayit_klasoru else None
        if self._musluk:
            kaynak.ham_alici = self._ham
        if self._anahtarli:
            self._akis, self._akis_ani, self._deneme = (
                "bekleniyor", self._saat(), 1)
            self._kaynak_cagir("dinlemeyi_ac")
        else:
            self._akis = "akiyor"
        self._iz("muzik modu: basliyor")
        if self._arka_planda:
            self._parcacik = threading.Thread(target=self._sef_dongusu,
                                              daemon=True)
            self._parcacik.start()
        else:
            self._sef_kur()

    def _sef_kur(self):
        """Lambalari kurar, goruntu alir. Basaramazsa modu bitirir."""
        try:
            lambalar = list(self._lamba_kur())
            if self._arka_planda:
                lambalar = [ArkaPlanLamba(l) for l in lambalar]
            ayar = dict(self._sef_ayar)
            ayar.setdefault("kapalilari_da", self._kapalilari_da)
            sef = muzik_sef.IsikSefi(lambalar, depo=self._depo, **ayar)
            with self._kilit:
                self._sef = sef
            katilan = sef.baslat()
            if self._istenen_stil:
                self.stil_sec(self._istenen_stil)
        except Exception as hata:
            self._iz("muzik modu: lambalar kurulamadi: %s" % hata)
            self._bitir("lambalar kurulamadı (%s)" % type(hata).__name__)
            return False
        if not katilan:
            self._bitir("açık lamba yok")
            return False
        self._iz("muzik modu: lambalar %s" % ", ".join(katilan))
        if sef.atlananlar:
            self._iz("muzik modu: katilmayanlar %s" % "; ".join(
                "%s (%s)" % cift for cift in sorted(sef.atlananlar.items())))
        tani = sef.ozet().get("tani")
        if tani:
            self._iz("muzik modu: lamba tanisi %s" % "; ".join(
                "%s %s" % cift for cift in sorted(tani.items())))
        return True

    # --- ses ---

    def _ham(self, ornekler, ek=None):
        """Ag is parcacigi: dugumun 32 ms'lik ham paketi (kanal 0, kanal 1)."""
        secilen = ek if (self._kanal == 1 and ek is not None) else ornekler
        self._besle(secilen, ornekler, ek)

    def parca(self, ornekler):
        """Dinleyici is parcacigi: musluksuz kaynaklarda (Mac mikrofonu,
        testler) 0.25 sn'lik parca. Musluk varsa yok sayilir (cift besleme
        olmasin)."""
        if not self._musluk:
            self._besle(ornekler, ornekler, None)

    def _besle(self, ornekler, kanal0, kanal1):
        simdi = self._saat()
        with self._kilit:
            if self.durum != "acik" or self._analizci is None:
                return
            if (self._son_paket is not None
                    and simdi - self._son_paket > KOPUKLUK_SN):
                # Akis koptu ve geri geldi: ornek sayaci artik saatle
                # eslesmiyor. Temiz baslangic.
                self._analizci.sifirla()
                self._t0, self._beslenen = None, 0
            kayma = 0.0 if self._son_paket is None else (
                (simdi - self._son_paket) * SAAT_KAYMASI)
            self._son_paket = simdi
            self._analizci.besle(ornekler)
            self._beslenen += len(ornekler)
            kestirim = simdi - self._beslenen / ORNEK_HIZI
            self._t0 = kestirim if self._t0 is None else min(
                self._t0 + kayma, kestirim)
            kayit = self._kayit
        if kayit is not None:
            kayit.yaz(kanal0, kanal1)

    def _analiz_ve_izgara(self, simdi):
        """Sefe verilecek (analiz, izgara). Ses 1 sn'dir gelmiyorsa None."""
        with self._kilit:
            if (self._analizci is None or self._son_paket is None
                    or simdi - self._son_paket > 1.0):
                return None, None
            analiz = self._analizci.durum()
            t0 = self._t0
        izgara = None
        if analiz.vurus_ornek is not None and analiz.periyot_ornek:
            izgara = (t0 + analiz.vurus_ornek / ORNEK_HIZI - MIK_GECIKME_SN,
                      analiz.periyot_ornek / ORNEK_HIZI)
        return analiz, izgara

    # --- sef dongusu ---

    def _sef_dongusu(self):
        try:
            if not self._sef_kur():
                return
            son_iz = self._saat()
            while self._bitis is None:
                self._sef_tiki()
                if self._saat() - son_iz >= IZ_ARALIK_SN:
                    son_iz = self._saat()
                    ses = self.ozet().get("ses") or {}
                    self._iz("muzik modu: rms=%s tempo=%s netlik=%s "
                             "enerji=%s stil=%s sessiz=%s" % tuple(
                                 ses.get(ad) for ad in (
                                     "rms", "tempo_bpm", "netlik", "enerji",
                                     "stil", "sessiz")))
                time.sleep(TIK_SN)
        except Exception as hata:  # ne olursa olsun lambalar geri yuklensin
            self._iz("muzik modu: sef hatasi: %s" % hata)
            self._bitir("hata (%s)" % type(hata).__name__)
        finally:
            self._geri_yukle()

    def _sef_tiki(self):
        simdi = self._saat()
        analiz, izgara = self._analiz_ve_izgara(simdi)
        if not self._sef.adim(simdi, analiz, izgara):
            self._bitir(self._sef.bitis_nedeni or "bitti")

    # --- dugum olaylari ve bekci ---

    def akis_basladi(self):
        with self._kilit:
            if self.durum == "acik":
                self._akis, self._akis_ani = "akiyor", self._saat()

    def akis_durdu(self):
        """Dugum akisi kendisi kesti ("Okay Nabu", orta dugme ya da hata).
        Surekli modda hata sonrasi kendiliginden yeniden baslar; baslamazsa
        (kullanici durdurdu) adim() modu bitirir."""
        with self._kilit:
            if self.durum == "acik" and self._akis == "akiyor":
                self._akis, self._akis_ani = "durdu", self._saat()

    def adim(self):
        """Dinleyici her parcada cagirir. False: mod bitti (dinleyici
        kaynagi normale dondurur)."""
        if self.durum != "acik":
            return False
        simdi = self._saat()
        if self._anahtarli:
            gecen = simdi - self._akis_ani
            if self._akis == "bekleniyor" and gecen >= AKIS_BEKLEME_SN:
                if self._deneme >= AKIS_DENEME:
                    self.kapat("ses akışı başlamadı")
                    return False
                # Dugum bostayken dinlemeye baslar; hala mesgulse istek
                # sessizce dusmus olabilir: kapat-ac.
                self._deneme += 1
                self._akis_ani = simdi
                self._kaynak_cagir("dinlemeyi_kapat")
                self._kaynak_cagir("dinlemeyi_ac")
            elif self._akis == "durdu" and gecen >= DURMA_BEKLEME_SN:
                self.kapat("düğümden durduruldu")
                return False
            elif self._akis == "akiyor":
                son = self._son_paket if self._son_paket is not None \
                    else self._akis_ani
                if simdi - son >= PAKET_BITIR_SN:
                    self.kapat("ses gelmiyor")
                    return False
                if (simdi - son >= PAKET_BEKLEME_SN
                        and simdi - self._akis_ani >= PAKET_BEKLEME_SN):
                    self._akis_ani = simdi
                    self._kaynak_cagir("dinlemeyi_kapat")
                    self._kaynak_cagir("dinlemeyi_ac")
        if not self._arka_planda and self._sef is not None:
            try:
                self._sef_tiki()
            except Exception as hata:
                self._iz("muzik modu: sef hatasi: %s" % hata)
                self.kapat("hata (%s)" % type(hata).__name__)
        return self.durum == "acik"

    def _kaynak_cagir(self, ad):
        islev = getattr(self._kaynak, ad, None)
        if islev is None:
            return
        try:
            islev()
        except Exception as hata:
            self._iz("muzik modu: kaynak.%s calismadi: %s" % (ad, hata))

    # --- kapat ---

    def kapat(self, neden="istek"):
        """Modu bitirir; lambalar geri yuklenir. Her is parcacigindan
        cagrilabilir, tekrar cagrilabilir."""
        with self._kilit:
            if self.durum == "istendi":
                self.durum, self.son_neden = "kapali", neden
                return
        if self.durum != "acik":
            return
        self._bitir(neden)

    def _bitir(self, neden):
        with self._kilit:
            if self._bitis is None:
                self._bitis = neden
            if self.durum == "acik":
                self.durum = "kapali"
                self.son_neden = self._bitis
                self._son_kapanis = self._saat()
            kaynak = self._kaynak
            kayit, self._kayit = self._kayit, None
        if kaynak is not None and getattr(kaynak, "ham_alici", None) \
                == self._ham:
            kaynak.ham_alici = None
        if kayit is not None:
            kayit.kapat()
        self._iz("muzik modu: bitti (%s)" % neden)
        if not self._arka_planda:
            self._geri_yukle()

    def _geri_yukle(self):
        with self._kilit:
            sef, self._sef = self._sef, None
        if sef is None:
            return
        hatalar = sef.bitir()
        if hatalar:
            self._iz("muzik modu: geri yuklenemeyen lambalar: %s (goruntu "
                     "diskte duruyor, bir sonraki acilista yeniden denenir)"
                     % ", ".join(sorted(hatalar)))

    def bekle(self, sure_sn=8.0):
        """Geri yukleme bitsin (program kapanirken)."""
        parcacik = self._parcacik
        if parcacik is not None:
            parcacik.join(sure_sn)

    # --- durum ---

    def ozet(self):
        with self._kilit:
            ozet = {"durum": self.durum, "son_neden": self.son_neden,
                    "stil_secimi": self._istenen_stil or "otomatik",
                    "akis": self._akis if self.durum == "acik" else None}
            sef, analizci = self._sef, self._analizci
            if self.durum == "acik":
                ozet["sure_sn"] = round(self._saat() - self._bas_ani, 1)
                if analizci is not None:
                    a = analizci.durum()
                    ozet["ses"] = {
                        "rms": round(float(a.rms or 0.0), 5),
                        "seviye": round(float(a.seviye or 0.0), 2),
                        "sessiz": bool(a.sessiz),
                        "tempo_bpm": (round(a.tempo_bpm, 1)
                                      if a.tempo_bpm else None),
                        "netlik": round(float(a.netlik or 0.0), 2),
                        "enerji": round(float(a.enerji or 0.0), 2),
                        "stil": a.stil}
        if sef is not None and ozet["durum"] == "acik":
            ozet["isik"] = sef.ozet()
        return ozet


class _Kayit:
    """MUZIK_KAYIT=<klasor>: dugumden gelen ham sesi wav olarak saklar
    (kanal 0 ve varsa kanal 1 yan yana). Ertesi gun arac.muzik_prova ile
    GERCEK dugum sesi uzerinde ayar yapmak icin. Yalniz bu makinede kalir."""

    def __init__(self, klasor):
        import wave
        self._dosya = None
        self._kalan = int(KAYIT_EN_UZUN_SN * ORNEK_HIZI)
        self._kanal = None
        self._kilit = threading.Lock()
        try:
            os.makedirs(klasor, exist_ok=True)
            self.yol = os.path.join(
                klasor, "muzik-%s.wav" % time.strftime("%Y%m%d-%H%M%S"))
            self._wave = wave
        except OSError as hata:
            print("muzik kaydi acilamadi:", hata)
            self._kalan = 0

    def yaz(self, kanal0, kanal1):
        with self._kilit:
            if self._kalan <= 0:
                return
            try:
                if self._dosya is None:
                    self._kanal = 2 if kanal1 is not None else 1
                    self._dosya = self._wave.open(self.yol, "wb")
                    self._dosya.setnchannels(self._kanal)
                    self._dosya.setsampwidth(2)
                    self._dosya.setframerate(ORNEK_HIZI)
                if self._kanal == 2:
                    n = len(kanal0)
                    ikinci = kanal1 if (kanal1 is not None
                                        and len(kanal1) == n) else kanal0
                    veri = np.stack([kanal0, ikinci], axis=1)
                else:
                    veri = np.asarray(kanal0)
                self._dosya.writeframes(
                    (np.clip(veri, -1, 1) * 32767).astype("<i2").tobytes())
                self._kalan -= len(kanal0)
                if self._kalan <= 0:
                    self._kapat()
            except Exception as hata:
                print("muzik kaydi yazilamadi:", hata)
                self._kalan = 0

    def _kapat(self):
        if self._dosya is not None:
            try:
                self._dosya.close()
            finally:
                self._dosya = None

    def kapat(self):
        with self._kilit:
            self._kalan = 0
            self._kapat()


# --- HTTP kumanda (yalniz bu makine) ---

_YEREL_ADLAR = ("127.0.0.1", "localhost", "[::1]")


def _yerel_mi(deger, sema_ile=False):
    """Host ("127.0.0.1:8758") ya da Origin ("http://localhost:8757")
    bu makineyi mi gosteriyor?"""
    if not deger:
        return False
    deger = deger.strip().lower()
    if sema_ile:
        if not deger.startswith("http://"):
            return False
        deger = deger[len("http://"):]
    ad = deger
    if deger.startswith("["):
        ad = deger[:deger.find("]") + 1]
        kalan = deger[len(ad):]
    else:
        ad, _, port = deger.partition(":")
        kalan = ":" + port if port else ""
    if kalan and not (kalan.startswith(":") and kalan[1:].isdigit()):
        return False
    return ad in _YEREL_ADLAR


class KontrolSunucu:
    """GET  /muzik              durum (JSON)
       POST /muzik/ac           modu ac   (govde ops. {"stil", "kapalilari_da"})
       POST /muzik/kapat        modu kapat
       POST /muzik/stil/<ad>    enerjik | sakin | notr | otomatik

    Yalniz 127.0.0.1'e baglanir. Baska bir sitenin tarayicidan komut
    yollamasi (Origin) ve DNS rebinding (Host) reddedilir. Ev paneli
    (8757) buraya DOGRUDAN ulasamaz (CSP connect-src 'self', telefonlar
    yalniz ev sunucusunu gorur): ev sunucusu vekillik etmeli."""

    def __init__(self, mod, port=VARSAYILAN_PORT, host="127.0.0.1"):
        self._mod = mod
        sinif = self._isleyici_sinifi()
        self._sunucu = ThreadingHTTPServer((host, port), sinif)
        self._sunucu.daemon_threads = True
        self.port = self._sunucu.server_address[1]
        threading.Thread(target=self._sunucu.serve_forever,
                         daemon=True).start()

    def kapat(self):
        self._sunucu.shutdown()
        self._sunucu.server_close()

    def _isleyici_sinifi(self):
        mod = self._mod

        class Isleyici(BaseHTTPRequestHandler):
            timeout = 10

            def _yaz(self, kod, govde):
                veri = json.dumps(govde, ensure_ascii=False).encode("utf-8")
                self.send_response(kod)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(veri)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(veri)

            def _kapi(self):
                if not _yerel_mi(self.headers.get("Host")):
                    self._yaz(403, {"hata": "yalniz bu makineden"})
                    return False
                origin = self.headers.get("Origin")
                if origin is not None and not _yerel_mi(origin, True):
                    self._yaz(403, {"hata": "baska siteden istek"})
                    return False
                return True

            def _govde(self):
                try:
                    boy = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    boy = 0
                if boy <= 0 or boy > 4096:
                    return {}
                try:
                    veri = json.loads(self.rfile.read(boy).decode("utf-8"))
                    return veri if isinstance(veri, dict) else {}
                except ValueError:
                    return {}

            def do_GET(self):
                if not self._kapi():
                    return
                if self.path.rstrip("/") == "/muzik":
                    self._yaz(200, mod.ozet())
                else:
                    self._yaz(404, {"hata": "bilinmeyen yol"})

            def do_POST(self):
                if not self._kapi():
                    return
                yol = self.path.rstrip("/")
                govde = self._govde()
                if yol == "/muzik/ac":
                    cevap = mod.ac_iste(govde.get("stil"),
                                        govde.get("kapalilari_da") is True)
                elif yol == "/muzik/kapat":
                    cevap = mod.kapat_iste()
                elif yol.startswith("/muzik/stil/"):
                    ad = yol[len("/muzik/stil/"):]
                    if not mod.stil_sec(ad):
                        self._yaz(400, {"hata": "stil: enerjik | sakin | "
                                                "notr | otomatik"})
                        return
                    cevap = "tamam"
                else:
                    self._yaz(404, {"hata": "bilinmeyen yol"})
                    return
                self._yaz(200, {"cevap": cevap, "durum": mod.ozet()})

            def log_message(self, *args):
                pass

        return Isleyici


# --- kurulum (dinleyici main()'i cagirir) ---

def _ev_lambalari():
    """Ev katmaninin hizli lamba gondericileri. `ev` paketi depo kokunde
    (yazilim/'in bir ustu); dinleyici yazilim/ icinden calistigi icin yol
    burada eklenir. Adresler ve Hue anahtari ev/kayit.py ile CALISMA
    ANINDA okunur."""
    kok = str(Path(__file__).resolve().parents[2])
    if kok not in sys.path:
        sys.path.append(kok)
    from ev import muzik_lamba
    return muzik_lamba.lambalari_kur()


def _iz(mesaj):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), mesaj), flush=True)


def kur(ortam=os.environ, lamba_kur=_ev_lambalari):
    """Dinleyici icin MuzikModu + kumanda sunucusu. (mod, sunucu | None).

    Ortam: MUZIK_PORT (vars. 8758; 0 = kumanda sunucusu yok),
    MUZIK_KANAL (0 | 1: dugumun hangi mikrofon kanali), MUZIK_KAYIT
    (klasor: ham ses wav olarak saklanir), MUZIK_SESSIZ_ESIK (RMS),
    MUZIK_TABAN / MUZIK_TAVAN (parlaklik siniri)."""
    def sayi(ad, varsayilan, tur=float):
        try:
            return tur(ortam[ad])
        except (KeyError, ValueError):
            return varsayilan

    esik = sayi("MUZIK_SESSIZ_ESIK", None)
    analizci_kur = (lambda: MuzikAnalizci(sessiz_esik=esik)) if esik \
        else MuzikAnalizci
    sef_ayar = {"taban": sayi("MUZIK_TABAN", muzik_sef.TABAN, int),
                "tavan": sayi("MUZIK_TAVAN", muzik_sef.TAVAN, int)}
    depo = muzik_sef.GoruntuDeposu()
    mod = MuzikModu(lamba_kur, depo=depo, sef_ayar=sef_ayar,
                    analizci_kur=analizci_kur,
                    kanal=sayi("MUZIK_KANAL", 0, int),
                    kayit_klasoru=ortam.get("MUZIK_KAYIT") or None, iz=_iz)
    sunucu = None
    port = sayi("MUZIK_PORT", VARSAYILAN_PORT, int)
    if port:
        try:
            sunucu = KontrolSunucu(mod, port)
        except OSError as hata:
            print("muzik kumanda sunucusu acilamadi (port %d): %s — mod "
                  "sesle ve dugumden yine yonetilir" % (port, hata))
    if depo.yol.exists():
        # Onceki kosu lambalari geri yukleyemeden kapandi: simdi dondur.
        def toparla():
            try:
                lambalar = list(lamba_kur())
                try:
                    donen = muzik_sef.yarim_kalani_geri_yukle(lambalar, depo)
                finally:
                    for lamba in lambalar:
                        try:
                            lamba.kapat()
                        except Exception:
                            pass
                if donen:
                    _iz("muzik modu: yarim kalan goruntu geri yuklendi: "
                        + ", ".join(donen))
            except Exception as hata:
                _iz("muzik modu: yarim kalan goruntu geri yuklenemedi: %s"
                    % hata)
        threading.Thread(target=toparla, daemon=True).start()
    return mod, sunucu
