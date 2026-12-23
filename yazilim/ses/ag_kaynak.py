"""Ses dugumunden (HA Voice PE) gelen sesi Dinleyici'ye kaynak yapar.

AgKaynagi saf veri donusumu (test edilir); ag_kaynak_kur() aioesphomeapi
istemcisini arka plan thread'inde kurup kaynagi besler (elle dogrulanir).
Cihaz bilgisi yazilim/ses-dugumu/cihaz.json'dan okunur.

Not: subscribe_voice_assistant geri cagirilari (basla/dur/ses) aioesphomeapi'de
async def olmak zorunda (cihazda canli dogrulandi); handle_audio iki
parametre alir (veri, ek=None) ve senkron kaynak.ekle()'yi sarar.
switch_command senkrondur, await edilmez.

Akis durunca: cihaz akisi durdurdugunda (handle_stop — mikrofon kanali tikaninca,
baglanti/hata durumunda ya da bizim kontrollu bir VOICE_ASSISTANT_ERROR
gonderdigimizde tetiklenir) bizden pipeline'in bittigini bildiren
VOICE_ASSISTANT_RUN_END olayini bekler; gelmezse akis "mesgul" state'te
kalip surekli dinleme (continuous mode) duzgun yeniden baslamayabilir. Bu
yuzden basla()'da RUN_START, dur()'da RUN_END gonderiyoruz —
send_voice_assistant_event senkron. Canli dogrulama: bir handle_stop'un
ardindan cihaz kendiliginden yeni bir handle_start ile akisi yeniden
baslattigi gozlemlendi (canli test, ESPHome voice_assistant
bileseninin firmware kaynagiyla dogrulandi).
"""
import asyncio
import json
import queue
import threading
from pathlib import Path

import numpy as np

ORNEK_HIZI = 16000
PARCA_ORNEK = 4000  # 0.25 sn — MikrofonKaynagi ile ayni tempo
CIHAZ_JSON = Path(__file__).resolve().parent.parent / "ses-dugumu" / "cihaz.json"
ISIK_RENGI = (0.1, 0.8, 0.2)  # uyanik: yesil
KOPUK_ESIK = 8  # ust uste bu kadar bos okuma (~8 x zaman_asimi) = baglanti koptu


def ayar_yukle(yol=CIHAZ_JSON):
    return json.loads(Path(yol).read_text())


class AgKaynagi:
    """Dinleyici'nin kaynak sozlesmesi: oku() float32 parca dondurur,
    bosalt() bekleyenleri atar. ekle() ag thread'inden cagrilir."""

    def __init__(self, parca_ornek=PARCA_ORNEK, zaman_asimi_sn=1.0,
                 cihaz_uyandirma=False):
        # cihaz_uyandirma: dugum kendi uyandirma sozcugunu ("Okay Nabu")
        # duyunca ses akitir; bostayken ses GELMEZ (surekli dinleme kapali).
        self.cihaz_uyandirma = cihaz_uyandirma
        self._uyanmalar = queue.Queue()
        self._durdurmalar = queue.Queue()
        self._olay_gonder = None  # baglanti kurulunca ag_kaynak baglar
        self.oturum_acik = False  # dugum uyandi, tur henuz kapanmadi
        self._dinleme_bitti = False
        self._cevap_bildirildi = False
        # Soz kesildikten sonra uyandirma sozcugu beklemeden dinlemek icin
        # dugumun "surekli dinleme" anahtari gecici acilir (tur bitince kapanir).
        self._dinleme_anahtari = None  # baglanti kurulunca ag_kaynak baglar
        self._anahtar_acik = False
        self._kuyruk = queue.Queue()
        self._tampon = np.zeros(0, dtype=np.float32)
        self._parca = parca_ornek
        self._zaman_asimi = zaman_asimi_sn
        # Kopukluk algilama: ust uste bos okuma sayilir; Dinleyici bu bayragi
        # gorunce bu makinenin mikrofonuna duser — YALNIZ dugume bu calismada
        # en az bir kez baglanildiysa (bir_kez_baglandi). Hic ulasilamayan
        # dugum (yanlis adres, kapali dugum) mikrofonu acip odanin sesini
        # buluta gondermemeli.
        self.kopuk = False
        self.bir_kez_baglandi = False
        self._bos_okuma = 0
        self._isik_gonder = None  # baglanti kurulunca ag_kaynak baglar
        # Ham musluk (muzik modu): dugumun her paketi (32 ms) parcalara
        # bolunmeden, geldigi an bu islevle de paylasilir: alici(kanal0,
        # kanal1 | None), float32. Ag is parcaciginda calisir; hizli olmali.
        self.ham_alici = None
        # Tur kaydi muslugu (ses/tur_kayit.TurKaydi; yalniz SES_TUR_KAYIT
        # acikken baglanir): ham_alici'dan AYRI ikinci yuva — muzik modu
        # kendi yuvasini kullanmaya devam eder. Nesnenin iki islevi ag is
        # parcaciginda cagrilir: uyandi() (dugum uyandi, uyanma kuyruga
        # girmeden ONCE) ve paket(kanal0, kanal1 | None). Patlarsa yuva
        # bosaltilir; konusma yolu etkilenmez.
        self.tur_kaydi = None
        # Dinleyici baska bir kaynaga (bu makinenin mikrofonu) gecti: dugume
        # yeniden baglanma denemeleri durur (yari bagli hal olusmasin).
        self.birakildi = False

    def isik(self, acik):
        """Dugumun isik halkasi (uyanikken yanar). Baglanti yoksa sessizce gecer.
        Cihaz uyandirmasinda halkayi dugumun kendi evre animasyonlari surer."""
        if self._isik_gonder is not None and not self.cihaz_uyandirma:
            self._isik_gonder(acik)

    # --- cihaz uyandirmasi: dugum <-> Dinleyici arasi tur olaylari ---
    def uyandi(self, soz=""):
        """Ag thread'i: dugum uyandirma sozcugunu duydu, ses akmaya basliyor.
        Onceki turdan kuyrukta kalan ses atilir (yeni komuta karismasin)."""
        kayit = self.tur_kaydi
        if kayit is not None:
            try:
                kayit.uyandi()
            except Exception as hata:
                self.tur_kaydi = None
                print("tur kaydi muslugu kapatildi:", hata)
        while True:
            try:
                self._kuyruk.get_nowait()
            except queue.Empty:
                break
        self.oturum_acik = True
        self._dinleme_bitti = False
        self._cevap_bildirildi = False
        self._uyanmalar.put(soz or "")

    def uyanma_al(self):
        """Bekleyen uyanma varsa sozcugunu ('' olabilir), yoksa None."""
        try:
            return self._uyanmalar.get_nowait()
        except queue.Empty:
            return None

    def durduruldu(self):
        """Ag thread'i: dugum turu kendisi kesti (cevap sirasinda uyandirma
        sozcugu = soz kesme, ya da hata)."""
        if self.oturum_acik:
            self.oturum_acik = False
            self._durdurmalar.put(True)

    def durdurma_al(self):
        try:
            return self._durdurmalar.get_nowait()
        except queue.Empty:
            return None

    def _olay(self, ad):
        if self._olay_gonder is not None:
            self._olay_gonder(ad)

    def konusma_basladi(self):
        if self.oturum_acik and not self._dinleme_bitti:
            self._olay("konusma")

    def dusunuyor(self):
        """Cumle bitti, yaziya dokuluyor: 'dusunuyor' isigi (mikrofon acik
        kalir — yazi bos cikarsa konusma_basladi() ile dinlemeye donulur)."""
        if self.oturum_acik and not self._dinleme_bitti:
            self._olay("dusunuyor")

    def dinleme_bitti(self):
        """Komut anlasildi: dugum mikrofonu kapatir."""
        if self.oturum_acik and not self._dinleme_bitti:
            self._dinleme_bitti = True
            self._olay("dinleme_bitti")

    def cevap_basladi(self):
        """Hoparlor calmaya basladi: 'cevap veriyor' isigi (tur basina bir kez;
        dinleme surerken calan 'Efendim?' sayilmaz)."""
        if self.oturum_acik and self._dinleme_bitti and not self._cevap_bildirildi:
            self._cevap_bildirildi = True
            self._olay("cevap")

    def dinlemeyi_ac(self):
        """Uyandirma sozcugunu beklemeden dinlemeye basla (soz kesildikten
        hemen sonra: kullanici "Okay Nabu, saat kac" diye araya girdi)."""
        if self._dinleme_anahtari is not None:
            self._anahtar_acik = True
            self._dinleme_anahtari(True)

    def _anahtari_kapat(self):
        if self._anahtar_acik and self._dinleme_anahtari is not None:
            self._anahtar_acik = False
            self._dinleme_anahtari(False)

    def dinlemeyi_kapat(self):
        """Uyandirmasiz dinlemeyi (muzik modu) bitir: anahtar kapanir, acik
        tur varsa kapanir, bekleyen uyanma/durdurma olaylari atilir — eski
        bir olay sonradan konusma turu acmasin."""
        if self.oturum_acik:
            self.oturum_bitti()
        else:
            self._anahtari_kapat()
        for kuyruk in (self._uyanmalar, self._durdurmalar):
            while True:
                try:
                    kuyruk.get_nowait()
                except queue.Empty:
                    break

    def oturum_bitti(self):
        """Tur kapandi: dugum bosa doner, yeniden uyandirma sozcugunu bekler.
        HER cikis yolunda cagrilmali, yoksa dugum 'mesgul' kalir."""
        if self.oturum_acik:
            self.oturum_acik = False
            self._anahtari_kapat()  # once: yoksa dugum kendiliginden yeniden dinler
            self._olay("bitti")

    def baglanti_koptu(self):
        self.kopuk = True
        self.oturum_acik = False

    def baglanti_dustu(self):
        """Ag thread'i: CANLI baglanti koptu, yeniden baglanilacak. Dugume
        giden kancalar sokulur (olu baglantiya komut gitmesin); acik tur
        varsa "dugum turu kesti" yolundan kapanir (Dinleyici susar, biriken
        sesi atar). `kopuk` bayragina DOKUNMAZ: mikrofon yedegine dusus
        tetiklenmez, baglanti arka planda yeniden kurulur."""
        self._olay_gonder = None
        self._dinleme_anahtari = None
        self._anahtar_acik = False
        self._isik_gonder = None
        self.durduruldu()

    def baglanti_geldi(self):
        """Ag thread'i: dugume (yeniden) baglanildi, kancalar yeniden bagli.
        Bundan sonra kopma mikrofon yedegini tetikleyebilir. Bos okuma
        sayaci da sifirlanir: ulasilamayan surede birikmis sayac, ilk ses
        paketinden onceki tek bos okumada bayragi yeniden kaldirmasin."""
        self._bos_okuma = 0
        self.kopuk = False
        self.bir_kez_baglandi = True

    def birak(self):
        """Dinleyici bu kaynagi birakti: yeniden baglanma denemeleri durur."""
        self.birakildi = True

    def ekle(self, veri, ek=None):
        """veri: kanal 0 (16-bit PCM). ek: dugumun ikinci mikrofon kanali
        (varsa); yalniz ham musluga gider, konusma yolu kanal 0'i kullanir."""
        ornekler = np.frombuffer(veri, dtype=np.int16).astype(np.float32) / 32768.0
        alici, kayit = self.ham_alici, self.tur_kaydi
        ikinci = None
        if ek and (alici is not None or kayit is not None):
            try:
                ikinci = (np.frombuffer(ek, dtype=np.int16).astype(np.float32)
                          / 32768.0)
            except ValueError:
                ikinci = None   # tek sayida bayt: ikinci kanal yok sayilir
        if alici is not None:
            try:
                alici(ornekler, ikinci)
            except Exception as hata:
                # Musluk bozulursa konusma yolu etkilenmesin.
                self.ham_alici = None
                print("ses muslugu kapatildi:", hata)
        if kayit is not None:
            try:
                kayit.paket(ornekler, ikinci)
            except Exception as hata:
                self.tur_kaydi = None
                print("tur kaydi muslugu kapatildi:", hata)
        self._kuyruk.put(ornekler)

    def oku(self):
        while len(self._tampon) < self._parca:
            try:
                yeni = self._kuyruk.get(timeout=self._zaman_asimi)
            except queue.Empty:
                # Ag sustu (kopma/parazit). None donmek donguyu oldururdu;
                # sessizlik dondur ki baglanti gelince kaldigi yerden sursun.
                # Cihaz uyandirmasinda sessizlik olagan (bostayken ses yok);
                # kopukluk baglanti thread'inden bildirilir (baglanti_koptu).
                if not self.cihaz_uyandirma:
                    self._bos_okuma += 1
                    if self._bos_okuma >= KOPUK_ESIK:
                        self.kopuk = True
                return np.zeros(self._parca, dtype=np.float32)
            self._bos_okuma = 0
            if not self.cihaz_uyandirma:
                self.kopuk = False
            self._tampon = np.concatenate([self._tampon, yeni])
        parca = self._tampon[:self._parca]
        self._tampon = self._tampon[self._parca:]
        return parca

    def bosalt(self):
        while True:
            try:
                self._kuyruk.get_nowait()
            except queue.Empty:
                break
        self._tampon = np.zeros(0, dtype=np.float32)


def _iz(mesaj):
    """SES_AYIKLA=1 ise zaman damgali iz satiri (canli ayiklama)."""
    import os
    import time
    if os.environ.get("SES_AYIKLA") == "1":
        print("[%s] %s" % (time.strftime("%H:%M:%S"), mesaj), flush=True)


def _hoparloru_bagla(istemci, varliklar, hoparlor, dongu, kaynak=None):
    """Dugumun calicisini DugumHoparlor'a baglar: komutlar ag dongusune
    is parcacigi-guvenli gonderilir, calici durumu hoparlore bildirilir."""
    from aioesphomeapi import MediaPlayerCommand

    calicilar = [v for v in varliklar if type(v).__name__ == "MediaPlayerInfo"]
    if not calicilar:
        print("ses dugumu: hoparlor (media player) bulunamadi — ses bu makineden")
        return
    anahtar = calicilar[0].key

    def gonder(url):
        if url is None:
            komut = lambda: istemci.media_player_command(
                anahtar, command=MediaPlayerCommand.STOP, announcement=True)
        else:
            komut = lambda: istemci.media_player_command(
                anahtar, media_url=url, announcement=True)
        dongu.call_soon_threadsafe(komut)

    def ses_ayarla(oran):
        # "sesini kıs / yüzde 40 yap": calicinin ses duzeyi (0.0-1.0).
        dongu.call_soon_threadsafe(
            lambda: istemci.media_player_command(anahtar, volume=oran))

    def durum(d):
        if getattr(d, "key", None) == anahtar and hasattr(d, "state"):
            if hasattr(d, "volume"):
                hoparlor.ses_duzeyi_bildir(d.volume)
            hoparlor.durum_bildir(int(d.state))
            _iz("hoparlor durumu: %d" % int(d.state))
            if kaynak is not None and int(d.state) in (2, 4):  # caliyor
                kaynak.cevap_basladi()

    istemci.subscribe_states(durum)
    hoparlor.bagla(gonder)
    hoparlor.ses_bagla(ses_ayarla)
    print("ses dugumu: cevaplar dugumun hoparlorunden calinacak")


# Yeniden baglanma. Kopma YALNIZ kutuphanenin acik bildirimiyle algilanir:
# APIClient.connect(on_stop=...) geri cagrisi (soket kapandi, dugum
# DisconnectRequest yolladi, kutuphanenin kendi ping'i yanitsiz kaldi).
# "N sn ses gelmedi" gibi bir zaman asimi sezgisi YOK (cihaz uyandirmasinda
# sessizlik olagandir).
YENIDEN_ILK_BEKLEME_SN = 2.0
YENIDEN_EN_UZUN_BEKLEME_SN = 60.0


def _baglantiyi_sok(kaynak, hoparlor):
    """Canli baglanti gitti: acik tur kapanir, olu baglantiya komut gitmez,
    bekleyen calma serbest kalir. Tekrar cagrilmasi zararsizdir."""
    kaynak.baglanti_dustu()
    if hoparlor is not None:
        hoparlor.kopar()


class _Baglanti:
    """Tek bir baglanti denemesinin durumu (_surdur <-> _dongu arasi)."""

    def __init__(self, kaynak, hoparlor=None, baglaninca=None,
                 kutuphane_kaydi=True):
        # Kutuphanenin kendi "Connection error occurred" uyarisi: ilk
        # baglantida bugunku gibi acik (varsayilan), yeniden baglanma
        # denemelerinde kapali (deneme basina kayitta TEK satir kalsin).
        self.kutuphane_kaydi = kutuphane_kaydi
        self.istemci = None   # yarim kalan denemeyi kapatabilmek icin
        self.kuruldu = False  # kurulum (abonelikler) tamamlandi mi
        self.beklenen = False  # dugum kendisi mi kapatti (DisconnectRequest)
        self._kaynak = kaynak
        self._hoparlor = hoparlor
        self._baglaninca = baglaninca
        self._koptu = asyncio.Event()

    async def kopunca(self, beklenen):
        """aioesphomeapi `on_stop` geri cagrisi: baglanti kapandi."""
        self.beklenen = bool(beklenen)
        _baglantiyi_sok(self._kaynak, self._hoparlor)
        self._koptu.set()

    def hazir(self):
        """Kurulum bitti. Kurulum sirasinda kopmadiysa baglanti sayilir."""
        if self._kaynak.birakildi:
            # Deneme surerken Dinleyici bu makinenin mikrofonuna gecti:
            # baglanti tutulmaz (_surdur kapatir ve durur).
            self._koptu.set()
        if self._koptu.is_set():
            return
        self.kuruldu = True
        if self._baglaninca is not None:
            self._baglaninca()

    async def kopana_dek(self):
        """Baglanti yasadikca bekler (kopma bildirimi gelene dek)."""
        await self._koptu.wait()


async def _dongu(ayar, kaynak, hoparlor=None, baglanti=None):
    """Dugume baglanir, abonelikleri kurar ve baglanti KOPANA DEK bekler.
    Baglanilamazsa / kurulum patlarsa hata firlatir."""
    from aioesphomeapi import APIClient, VoiceAssistantEventType

    if baglanti is None:
        baglanti = _Baglanti(kaynak, hoparlor)
    istemci = APIClient(ayar["adres"], ayar["port"], None,
                        noise_psk=ayar["anahtar"])
    baglanti.istemci = istemci
    await istemci.connect(on_stop=baglanti.kopunca, login=True,
                          log_errors=baglanti.kutuphane_kaydi)

    E = VoiceAssistantEventType
    cihaz_uyandirma = getattr(kaynak, "cihaz_uyandirma", False)

    async def basla(conversation_id, flags, audio_settings, wake_word_phrase=None):
        # Cihaz pipeline'in gercekten basladigini bildiren onayi bekliyor.
        if cihaz_uyandirma:
            _iz("dugum uyandi: %r" % (wake_word_phrase,))
            kaynak.uyandi(wake_word_phrase)  # once: eski sesi at, turu ac
        istemci.send_voice_assistant_event(E.VOICE_ASSISTANT_RUN_START, None)
        if cihaz_uyandirma:
            # "komut bekliyorum" isigi
            istemci.send_voice_assistant_event(E.VOICE_ASSISTANT_STT_START, None)
        return 0  # ses API uzerinden aksin

    async def dur(stopped):
        # Cihaz akisi durdurdu (handle_stop) ve pipeline'in bittigini bildiren
        # RUN_END'i bekliyor; gelmezse "mesgul" kalip surekli dinleme
        # (continuous mode) yeniden akmaya baslamayabilir.
        if cihaz_uyandirma:
            _iz("dugum turu durdurdu (handle_stop)")
            kaynak.durduruldu()
        istemci.send_voice_assistant_event(E.VOICE_ASSISTANT_RUN_END, None)

    async def ses(veri: bytes, ek=None):
        kaynak.ekle(veri, ek)

    istemci.subscribe_voice_assistant(
        handle_start=basla, handle_stop=dur, handle_audio=ses)

    varliklar, _ = await istemci.list_entities_services()
    istemci_dongusu = asyncio.get_running_loop()
    for v in varliklar:
        if getattr(v, "object_id", "") == "wake_sound" and cihaz_uyandirma:
            # Uyanma "dit"i kapali: mikrofona cok yuksek giriyor, tek nefeste
            # soylenen komutun ilk kelimesini bozuyordu (isik zaten yaniyor).
            istemci.switch_command(v.key, False)
        if getattr(v, "object_id", "") == "surekli_dinleme":
            if cihaz_uyandirma:
                def anahtar(acik, k=v.key):
                    def gonder():
                        _iz("dinleme anahtari: %s" % acik)
                        istemci.switch_command(k, acik)
                    istemci_dongusu.call_soon_threadsafe(gonder)
                kaynak._dinleme_anahtari = anahtar
            istemci.switch_command(v.key, not cihaz_uyandirma)
            print("ses dugumu: " + ("uyandirma sozcugu bekleniyor (Okay Nabu)"
                                    if cihaz_uyandirma else "surekli dinleme acildi"))
    dongu = asyncio.get_running_loop()
    # Tur olaylari -> dugumun isik evreleri (firmware'in kendi animasyonlari).
    olaylar = {
        "konusma": [(E.VOICE_ASSISTANT_STT_VAD_START, None)],
        "dusunuyor": [(E.VOICE_ASSISTANT_STT_VAD_END, None)],
        "dinleme_bitti": [(E.VOICE_ASSISTANT_STT_END, {"text": ""})],
        "cevap": [(E.VOICE_ASSISTANT_TTS_START, {"text": ""})],
        "bitti": [(E.VOICE_ASSISTANT_RUN_END, None)],
    }

    def olay_gonder(ad):
        def gonder():
            _iz("olay: " + ad)
            for tip, veri in olaylar[ad]:
                istemci.send_voice_assistant_event(tip, veri)
        dongu.call_soon_threadsafe(gonder)
    kaynak._olay_gonder = olay_gonder
    isiklar = [v for v in varliklar if type(v).__name__ == "LightInfo"]
    if isiklar:
        def isik_gonder(acik, anahtar=isiklar[0].key):
            if acik:
                komut = lambda: istemci.light_command(
                    anahtar, state=True, rgb=ISIK_RENGI, brightness=0.7)
            else:
                komut = lambda: istemci.light_command(anahtar, state=False)
            dongu.call_soon_threadsafe(komut)
        kaynak._isik_gonder = isik_gonder
    if hoparlor is not None:
        _hoparloru_bagla(istemci, varliklar, hoparlor, dongu,
                         kaynak if cihaz_uyandirma else None)
    baglanti.hazir()
    await baglanti.kopana_dek()  # baglanti yasadikca thread yasar


async def _surdur(ayar, kaynak, hoparlor=None, uyu=asyncio.sleep):
    """Dugum baglantisini yasatir. Baglanti hic kopmuyorsa _dongu'yu BIR kez
    cagirir ve onun icinde bekler; buradaki yeniden baglanma kodu hic
    kosmaz. Koparsa ustel beklemeyle (2, 4, 8 ... en cok 60 sn) _dongu'yu
    bastan cagirir: yeni istemci, abonelikler ilk baglantidaki gibi.
    Deneme basina kayda tek satir; baglaninca tek satir. Ses calinmaz."""
    hic_baglanmadi = True
    deneme = 0   # son basaridan beri basarisiz baglanma denemesi
    bekleme = 0  # son basaridan beri yapilan bekleme sayisi (ustel adim)
    while not kaynak.birakildi:
        def baglaninca():
            nonlocal hic_baglanmadi, deneme, bekleme
            if not hic_baglanmadi:
                print("ses dugumu: yeniden baglandi")
            elif deneme:
                print("ses dugumu: baglandi (%d. denemede)" % (deneme + 1))
            hic_baglanmadi = False
            deneme = bekleme = 0
            kaynak.baglanti_geldi()   # her baglantida: kopuk iner, yedek serbest

        ilk_deneme = hic_baglanmadi and deneme == 0
        baglanti = _Baglanti(kaynak, hoparlor, baglaninca,
                             kutuphane_kaydi=ilk_deneme)
        hata = None
        try:
            await _dongu(ayar, kaynak, hoparlor, baglanti)
        except Exception as h:
            hata = h
        # Buraya yalniz kopma ya da basarisiz deneme sonrasi gelinir.
        _baglantiyi_sok(kaynak, hoparlor)
        if kaynak.birakildi:
            await _yarim_baglantiyi_kapat(baglanti.istemci)
            break
        sure = min(YENIDEN_ILK_BEKLEME_SN * 2 ** bekleme,
                   YENIDEN_EN_UZUN_BEKLEME_SN)
        if baglanti.kuruldu:
            # Canli baglanti koptu (kutuphane bildirdi).
            print("ses dugumu baglantisi koptu (%s) — %d sn sonra yeniden "
                  "baglanacagim" % ("dugum kapatti" if baglanti.beklenen
                                    else "beklenmedik", sure))
        else:
            await _yarim_baglantiyi_kapat(baglanti.istemci)
            deneme += 1
            if hic_baglanmadi and deneme == 1:
                # Ilk baglanti kurulamadi: kopuk bayragi kalkar (muzik modu
                # kapanir). Dugume hic baglanilmadigi icin Dinleyici bu
                # makinenin mikrofonuna DUSMEZ (bir_kez_baglandi False).
                print("ses dugumu baglantisi koptu:", hata)
                kaynak.baglanti_koptu()
            else:
                print("ses dugumune baglanilamadi (%d. deneme): %s — %d sn "
                      "sonra yeniden" % (deneme, hata if hata is not None
                                         else "kurulum sirasinda koptu", sure))
        if kaynak.birakildi:
            break
        await uyu(sure)
        bekleme += 1


async def _yarim_baglantiyi_kapat(istemci):
    """Baglandi ama kurulum bitmeden patladi: acik kalan oturum dugumde
    ikinci bir dinleyici gibi durmasin."""
    if istemci is None:
        return
    try:
        await istemci.disconnect(force=True)
    except Exception:
        pass


def ag_kaynak_kur(ayar=None, hoparlor=None, cihaz_uyandirma=False):
    """AgKaynagi kurar, aioesphomeapi baglantisini daemon thread'de baslatir.

    hoparlor (DugumHoparlor) verilirse ayni baglanti uzerinden dugumun
    hoparlorune de baglanir; baglanti koparsa hoparlor yedege doner."""
    ayar = ayar or ayar_yukle()
    kaynak = AgKaynagi(cihaz_uyandirma=cihaz_uyandirma,
                       zaman_asimi_sn=0.25 if cihaz_uyandirma else 1.0)

    def calistir():
        try:
            asyncio.run(_surdur(ayar, kaynak, hoparlor))
        except Exception as hata:
            print("ses dugumu baglantisi koptu:", hata)
        finally:
            kaynak.baglanti_koptu()
            if hoparlor is not None:
                hoparlor.kopar()

    threading.Thread(target=calistir, daemon=True).start()
    return kaynak
