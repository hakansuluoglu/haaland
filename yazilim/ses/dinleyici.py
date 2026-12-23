"""Dinleyici servis: mikrofon / ses dugumu -> yazi -> (ses komutu | ev
komutu | sohbet) -> sesli cevap.

Kullanim:
    .venv/bin/python -m ses.dinleyici                  # bu makinenin mikrofonu
    .venv/bin/python -m ses.dinleyici --kaynak ag       # mikrofon = ses dugumu
    .venv/bin/python -m ses.dinleyici --kaynak ag --sohbet   # tam sohbet modu
    .venv/bin/python -m ses.dinleyici --sohbet --ev     # ev katmani da acik
    .venv/bin/python -m ses.dinleyici --help            # yalniz kullanim
--help hicbir seye dokunmaz; bilinmeyen secenek 2 koduyla reddedilir.
Telefon / Mac uygulamasi (bas-konus): ev sunucusu POST /konus sesi
127.0.0.1:8759'e (SES_KONUS_PORT; 0 = kapali) iletir; soz ayni siradan
gecer, cevap telefona doner (ses/telefon.py, sozlesme ev/konus.py).
Sira: muzik modu komutu (--ev) -> ses komutu ("sesini değiştir", "sesini
kıs"; ses/ses_komut.py) -> ev komutu (--ev) -> sohbet. Ev sunucusu
(python -m ev.sunucu, port 8757) kapaliysa cumle sessizce sohbete duser.
Sohbet icin ortam degiskenleri: ANTHROPIC_API_KEY, SOHBET_MODEL (vars.
claude-haiku-5-5), SOHBET_GUNLUK_SINIR (vars. 300).

Ortam degiskenleri: SES_STT / SES_TTS = yerel|bulut, ELEVENLABS_API_KEY,
SES_TTS_SES (ses kimligi; verilirse sesle secilen kalici sesi acilista ezer),
SES_TTS_MODEL / SES_TTS_SOHBET_MODEL,
SES_STT_BULUT_MODEL (varsayilanlar ses/tts.py ve ses/stt.py basinda).
SES_MIKROFON_YEDEGI=0: ses dugumu koparsa bu makinenin mikrofonuna hic
gecilmez. Varsayilan acik, ama yalniz dugume bu calismada en az bir kez
baglanildiysa; hic ulasilamayan dugumde mikrofon acilmaz (bu makinenin
mikrofonu icin acikca --kaynak mikrofon).
MacBook Air onerisi: SES_STT=bulut (RAM ~0, Turkce iyi). Yerel varsayilan
faster-whisper small'dur (~600MB RAM); 'medium' Air'de KULLANMA.
"""
import contextvars
import re
import signal
import sys
import threading
import time

import numpy as np

from ses import komut
from ses.hatalar import AyarEksik

ORNEK_HIZI = 16000
PARCA_SN = 0.25
# Biriken konusma bu sureyi (sn) asarsa STT'ye zorla gonderilir. Suresiz
# birikmeyi onler: klima/fan gibi surekli esik-ustu arka plan gurultusu
# olmadan bile bellek buyumesin ve kullanici hicbir cikti gormeden
# "sessizce olmesin" diye. Ornek sayisi uzerinden hesaplanir (parca sayisi
# uzerinden degil) cunku parca boyu sahte kaynaklarda gercek MikrofonKaynagi
# ile ayni olmayabilir.
MAKS_KONUSMA_SN = 10

# Cikis kodlari. 0: kullanici kapatti (Ctrl+C / SIGTERM) ya da kaynak bitti.
# CIKIS_AYAR_EKSIK (78 = EX_CONFIG): ayar/anahtar eksik oldugu icin HIC
# baslayamadi — yeniden baslatmak duzeltmez, once ayar tamamlanmali (systemd
# biriminde RestartPreventExitStatus=78 ile "failed" gorunur).
CIKIS_AYAR_EKSIK = 78

# Ses dugumu kopukken bu makinenin mikrofonuna gecis her adimda (saniyede 4
# kez) denenmez: ilk deneme hemen, sonra ustel artan araliklarla.
YEDEK_ILK_BEKLEME_SN = 5.0
YEDEK_EN_UZUN_BEKLEME_SN = 600.0

KESME_SN = 0.5  # TTS calarken bu kadar kesintisiz konusma sozu keser
# Yanlis tetik (oksuruk/kapi): kesme oldu ama ardindan soz gelmediyse Claude'a
# giden toparlama istegi.
TOPARLA_MESAJI = ("[yanlış alarm: sözünü kesen bir şey söylenmedi, "
                  "son cevabını tek cümleyle toparla]")

# Kendi sesimiz (onay, selam, cevap) bittikten sonra mikrofonun yok sayildigi
# sure: hoparlorden cikan sesin kuyrugu ag gecikmesiyle sonradan gelebilir.
SAGIR_SN = 0.5
# Cihaz uyandirmasi ("Okay Nabu"): dugum uyaninca ses akar, biz komutu bekleriz.
EFENDIM_SN = 2.5        # uyandi ama soz gelmedi -> "Efendim?"
CIHAZ_BEKLEME_SN = 6.0  # "Efendim?"den sonra da soz yoksa tur sessizce kapanir
CIHAZ_MAKS_SN = 8.0     # tek komut ust siniri (TV konusurken "sustu" ani gelmez)
CIHAZ_TUR_MAKS_SN = 25.0  # bir uyanmanin toplam dinleme suresi (bos cumleler dahil)
# Erken deneme (SES_ERKEN_DENEME=1; varsayilan kapali): TV / yayin kullanici
# kadar yuksekken sessizlik hic gelmez, tur CIHAZ_MAKS_SN'ye dayanir. Konusma
# basindan (biriken konusma, sn) bu anlarda o ana kadarki ses ARKA PLANDA
# STT'ye gider; metnin son sozcugu parcanin bitiminden en az ERKEN_BOSLUK_SN
# once bitmis VE metin ev katmaninin hizli yolunda eslesiyorsa tur o metinle
# biter (ikinci STT yok). Sohbete (Claude) asla erken gidilmez: STT kisa /
# gurultulu parcada cihaz adi uydurabiliyor ("Sarı ışığı açacağım.").
# (Eslesen metin her cumle gibi yonlendirilir: asil POST /komut o an
# basarisiz olursa o metin sohbete duser.)
ERKEN_DENEME_ANLARI = (3.0, 4.5, 6.0)
ERKEN_BOSLUK_SN = 0.6
# Denemenin STT istegi bundan uzun surerse vazgecilir (cumle sonu dokumu 30
# sn bekler): asili bir istek sonraki anlarin / turlarin denemesini tutmasin.
ERKEN_STT_ZAMANASIMI_SN = 5.0
ERKEN_METIN_SINIRI = 80   # gunluk satirinda metnin en cok bu kadari
# TV / ortam sesi ayrimi: kullanici dugume yakin, TV uzak. Turda duyulan en
# yuksek konusma seviyesinin bu oraninin altindaki ses "konusma" sayilmaz;
# kullanici susunca seviye TV duzeyine iner ve cumle biter.
CIHAZ_ESIK = 0.02
CIHAZ_ORAN = 0.2
# Uyandirmasiz "devam" turu (Haaland soru sordu): ust uste en cok bu kadar.
# Sinirsiz olursa TV'deki konusma cevap sanilir, "?" ile biten her cevap
# yeni tur acar ve Haaland TV ile sohbete girer (kredi yakar).
DEVAM_TURU_SINIRI = 2
WAKE_KONTROL_SN = 2.0  # BEKLEME'de wake on-kontrolu icin ilk N saniye
# STT "Haaland"i farkli yazabilir — canli testte gorulen/beklenen varyantlar.
# Kullanici testinde yenisi cikarsa buraya eklenir.
WAKE_VARYANTLARI = {"haaland", "haland", "halant", "halan", "holland",
                    "hollanda", "haalan", "alan"}


# Ev cevabinin basindaki "tamam" SOYLENIRKEN "Okey" olur. Yalniz bastaki
# tam kelime: "tamamlandı", "tamamen" ve cumle icindeki "tamam" ("evden
# çıkış — tamam. ...") aynen kalir. Tireli uyari
# ("tamam — ama X cevap vermedi") TTS'te dogal okunsun diye "Okey, ama ...".
_TAMAM_TIRELI = re.compile(r"^(\s*)tamam\s*[—–-]+\s*", re.IGNORECASE)
_TAMAM_BASTA = re.compile(r"^(\s*)tamam(?!\w)", re.IGNORECASE)


def ev_cevabi_soylenecek(cevap):
    """Ev sunucusunun cevabi -> soylenecek metin. Sunucunun metni (panel,
    uygulama ve testler ona bagli) DEGISMEZ; ceviri yalniz konusma noktasinda
    (Dinleyici._ev_dene) yapilir."""
    if not isinstance(cevap, str):
        return cevap
    yeni, kac = _TAMAM_TIRELI.subn(r"\1Okey, ", cevap, count=1)
    if kac:
        return yeni
    return _TAMAM_BASTA.sub(r"\1Okey", cevap, count=1)


def zaman_satiri(zaman, kanal=None):
    """Bir turun sure ozeti, TEK satir ("zaman: ..."; grep'lenebilir).
    zaman: Dinleyici._zaman. stt: STT cagrisi; yol: cumleyi isleyen katman
    ("-": yonlendirilmedi — bos / suzgece takildi / uyandirma bekleniyor;
    "yok": hicbir katman eslesmedi; "hata": yonlendirme istisna atti);
    ev / ev-yok: ev sunucusu cagrisi (eslesti / eslesmedi); claude: telefon
    turunda Claude'un cevabi (senkron); soz: cevabin soylenmesi; yonlendirme:
    _yonlendir'in toplami (ev yolunda ev + soz zaten yazili oldugundan
    yazilmaz). "claude arkada": dugumde Claude cevabi arka planda surer,
    suresi bu satirda YOK."""
    yol = zaman.get("yol", "-")
    parcalar = ["stt %.2f sn" % zaman["stt"], "yol %s" % yol]
    for ad in ("ev", "ev-yok", "claude", "soz"):
        if ad in zaman:
            parcalar.append("%s %.2f sn" % (ad, zaman[ad]))
    if yol != "ev" and "claude" not in zaman and "yonlendirme" in zaman:
        parcalar.append("yonlendirme %.2f sn" % zaman["yonlendirme"])
    if yol == "sohbet" and "claude" not in zaman:
        parcalar.append("claude arkada")
    if kanal:
        parcalar.append(kanal)
    return "zaman: " + " | ".join(parcalar)


def wake_mi(metin):
    """Tek kapi fonksiyonu: 'bu metin wake mi?'. Ileride yerel wake motoruna
    (openWakeWord/Porcupine) gecis yalniz bu fonksiyonun icini degistirir;
    durum makinesi degismez."""
    if not metin:
        return False
    kelimeler = komut._kelimelere_ayir(metin.translate(komut._TR_INDIR).lower())
    return any(k in WAKE_VARYANTLARI for k in kelimeler)


class Dinleyici:
    def __init__(self, kaynak, stt, tts=None,
                 enerji_esigi=0.01, sessiz_parca=3,
                 sohbet=None, wake_kontrol=None, sayac=None,
                 sinir_bildir=None, vad=None, kesme_acik=False,
                 yedek_kaynak_kur=None, dusme_bildir=None, ev_komut=None,
                 oturum_acilinca=None, oturum_kapaninca=None, muzik=None,
                 ses_komut=None, gurultu=None, dokum_suzgeci=None,
                 telefon=None, telefon_sesi=None, telefon_ses_komut=None,
                 tur_izleyicileri=(), efendim_sesli=True,
                 erken_deneme=False, ev_eslesir=None, erken_baslat=None):
        self._kaynak = kaynak
        self._stt = stt
        self._tts = tts
        self._esik = enerji_esigi
        self._sessiz_parca = sessiz_parca
        self._biriken = []
        self._biriken_ornek = 0
        self._sessiz_sayaci = 0
        # Sohbet katmani (sohbet=None ise eski, sohbetsiz davranis)
        self._sohbet = sohbet
        self._wake_kontrol = wake_kontrol or wake_mi
        self._sayac = sayac
        self._sinir_bildir = sinir_bildir
        self._sinir_bildirildi = False
        self.durum = "BEKLEME"
        self._wake_denendi = False
        self._yoksay = False
        # Soz kesme (barge-in): vad varsa konusma tespiti VAD'dan gelir.
        self._vad = vad
        self._kesme_acik = kesme_acik
        self._kesme_ornek = 0
        self._onceki_mesgul = False
        self._kesildi = False  # son kesmeden sonra henuz cumle islenmedi
        self._sagir_kalan = 0  # kendi sesimizden sonra yok sayilacak ornek
        # Ses dugumu koparsa bu makinenin mikrofonuna dusus (tek yonlu).
        # Yalniz dugume bu calismada en az bir kez baglanildiysa (kaynagin
        # bir_kez_baglandi bayragi; bayragi olmayan kaynak dusmez): hic
        # ulasilamayan dugum mikrofonu acip odanin sesini buluta gondermez.
        # Mikrofon yoksa (mikrofonsuz sunucu) seyrek araliklarla yeniden denenir.
        self._yedek_kaynak_kur = yedek_kaynak_kur
        self._dusme_bildir = dusme_bildir
        self._saat = time.monotonic
        self._yedek_deneme = 0
        self._yedek_sonraki = None  # bir sonraki denemenin en erken ani
        self._hic_baglanmadi_yazildi = False
        # Ev katmani koprusu (opsiyonel): ses komutu eslesmezse denenir.
        # None ise (varsayilan) cumle dogrudan sohbete gider.
        self._ev_komut = ev_komut
        # Oturum acilis/kapanis kancalari (orn. TV'yi sustur / geri ac).
        self._oturum_acilinca = oturum_acilinca
        self._oturum_kapaninca = oturum_kapaninca
        # Cihaz uyandirmasi turu: None | "dinliyor" | "cevap"
        self._cihaz_tur = None
        self._cihaz_ornek = 0
        self._cihaz_toplam = 0
        self._cihaz_tepe = 0.0
        self._cihaz_seviyeler = []
        self._cihaz_onceki = None
        # False: "Efendim?" SOYLENMEZ (susma / "bana soylenmedi" sonrasi);
        # dinleme ayni surelerle sessizce surer. systemd birimi: SES_EFENDIM=0.
        self._efendim_sesli = efendim_sesli
        self._efendim_dendi = False
        self._devam_turu = False
        self._devam_sayisi = 0
        # Muzik modu (opsiyonel, ses/muzik_modu.py): acikken ses konusma
        # yoluna HIC girmez (STT yok, sohbet yok, sayac yok), analizciye
        # gider. None ise (varsayilan) davranis bugunku gibi kalir.
        self._muzik = muzik
        self._muzik_acikti = False
        # Asistanin kendi sesi (opsiyonel, ses/ses_komut.py): "sesini
        # değiştir", "sesini kıs". Ev katmanindan ONCE denenir — ev, oznesiz
        # "sesini kıs"i soundbar/TV'ye cevirir. None ise bugunku davranis.
        self._ses_komut = ses_komut
        # Arka plan olcumu / uyarlanan esik (opsiyonel, ses/gurultu.py):
        # cihaz turunda konusmadan onceki gurultu tabanini olcer; `etkin`
        # ise baslangic / devam esigini ona gore sikilastirir. None ise
        # olcum de yok, sabit CIHAZ_ESIK / CIHAZ_ORAN.
        self._gurultu = gurultu
        # Soz olmayan dokum suzgeci (opsiyonel, ses/dokum_suzgeci.neden):
        # STT uydurmasi / dolgu sesi / uyandirma sozcugu tekrari bos dokum
        # gibi islenir (Claude'a ve ev katmanina gitmez). None ise suzulmez.
        self._dokum_suzgeci = dokum_suzgeci
        # Telefon (bas-konus) turu (opsiyonel, ses/telefon.py): kuyruktaki
        # is adim() basinda, bu ana dongude islenir. telefon_sesi: metin ->
        # mp3 (None: telefona yalniz yazi). telefon_ses_komut: telefon
        # turunun ses komutu (ses duzeyi dugumun hoparlorune dokunmaz);
        # verilmezse ses_komut.
        self._telefon = telefon
        self._telefon_sesi = telefon_sesi
        self._telefon_ses_komut = telefon_ses_komut
        # Tur izleyicileri (opsiyonel): cihaz turunun olaylarini dinler —
        # uyaninca kisma (ses/ev_koprusu.UyanincaKisici), tur kaydi
        # (ses/tur_kayit.py). Olaylar: tur_basladi(tur), konusma_basladi(i),
        # konusma_bitti(i), stt(ses, metin, neden), tur_kapandi(ozet), tik().
        # Izleyicide olmayan olay atlanir; hatasi konusma yolunu bozmaz.
        self._tur_izleyicileri = list(tur_izleyicileri or ())
        self._tur_acik = False    # izleyicilere acik bildirilmis tur var mi
        self._tur_sonuc = None    # "beyne gitti" | "suzgece takildi" | ...
        self._tur_yol = None      # _yonlendir'in dondurdugu katman
        # Islenen cumlenin sureleri (yalniz "zaman:" gunluk satiri icin;
        # her cumlede / telefon turunda sifirlanir, bkz. zaman_satiri).
        self._zaman = {}
        # Erken deneme (bkz. ERKEN_DENEME_ANLARI): yalniz anahtar acik, ev
        # sorusu (metin -> bool, kuru kosu) var ve STT sozcuk zamani veriyorsa
        # (bulut). Yerel STT'de sessizce kapali. erken_baslat: is -> arka
        # planda kosturur (testler deterministik kosturucu verir).
        self._erken_deneme = bool(erken_deneme)
        self._ev_eslesir = ev_eslesir
        self._erken_acik = (self._erken_deneme and ev_eslesir is not None
                            and hasattr(stt, "cozumle_ayrintili"))
        self._erken_baslat = erken_baslat or _arka_planda_baslat
        self._erken_kusak = 0     # her yeni cumlede artar (bayat sonuc ayrimi)
        self._erken_sira = 0      # bu cumlede siradaki an (ERKEN_DENEME_ANLARI)
        self._erken_ucus = None   # suren / sonucu bekleyen deneme (kutu)

    def _tur_olayi(self, ad, *argumanlar):
        for izleyici in self._tur_izleyicileri:
            islev = getattr(izleyici, ad, None)
            if islev is None:
                continue
            try:
                islev(*argumanlar)
            except Exception as hata:
                print("tur izleyicisi calismadi (%s): %s" % (ad, hata))

    def _tur_bitti(self, seviyeler, arka_plan=None, kesildi=False):
        """Acik cihaz turu kapandi (cevap bitti, sessiz kapandi, ust sinir,
        dugum kesti): izleyicilere TEK kez bildirilir."""
        if not self._tur_acik:
            return
        self._tur_acik = False
        self._tur_olayi("tur_kapandi", {
            "sonuc": self._tur_sonuc or "soz yok", "yol": self._tur_yol,
            "seviyeler": list(seviyeler), "arka_plan": arka_plan,
            "tepe": self._cihaz_tepe, "kesildi": kesildi,
            "esikler": {"cihaz_esik": CIHAZ_ESIK, "cihaz_oran": CIHAZ_ORAN}})

    def _dugumde_soyle(self, cumle):
        """Sabit cevabi ses dugumunden (bu dinleyicinin TTS'i) soyler."""
        if not self._tts:
            return
        try:
            self._tts.soyle(cumle)
        finally:
            self._kendi_sesinden_sonra()

    def _kendi_sesinden_sonra(self):
        """Akustik geri besleme onlemi: hoparlorden cikan kendi sesimiz
        (onay, selam, cevap) mikrofona geri girer. O ana kadar birikeni at,
        kaynakta bekleyen parcalari bosalt ve SAGIR_SN boyunca gelen sesi
        yok say — yoksa kendi cumlemiz kullanici sozu sanilip yaziya
        dokulur, komutu tekrar tetikler ya da Claude'a gider."""
        self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
        bosalt = getattr(self._kaynak, "bosalt", None)
        if bosalt:
            bosalt()
        self._sagir_kalan = int(SAGIR_SN * ORNEK_HIZI)

    def _ev_dene(self, metin, soyle=None):
        """Ev katmanina komutu sor. Eslesirse cevabi soyler (soyle: cikis;
        verilmezse ses dugumu) ve True doner (cumle sohbete DUSMEZ);
        eslesmezse / kopru yoksa False. Soylenen metinde bastaki "tamam"
        "Okey" olur (ev_cevabi_soylenecek); telefon turunda yazi da odur."""
        if not self._ev_komut:
            return False
        bas = self._saat()
        cevap = self._ev_komut(metin)
        # Cihaz eylemi bu cagrinin icinde biter; eslesmese de sure sohbetin
        # gecikmesine eklendigi icin yazilir.
        self._zaman["ev" if cevap else "ev-yok"] = self._saat() - bas
        if not cevap:
            return False
        bas = self._saat()
        try:
            (soyle or self._dugumde_soyle)(ev_cevabi_soylenecek(cevap))
        finally:
            self._zaman["soz"] = self._saat() - bas
        return True

    def _ses_dene(self, metin, soyle=None, ses_komut=None):
        """Cumle asistanin kendi sesiyle ilgiliyse ("sesini değiştir",
        "sesini kıs") uygular, onayi (yeni sesle) soyler ve True doner.
        Yeni sesle onay uretilemezse secim geri alinir ve bu, eski sesle
        soylenir. Eslesmezse False: cumle ev katmanina / sohbete gider."""
        ses_komut = ses_komut or self._ses_komut
        if not ses_komut:
            return False
        sonuc = ses_komut(metin)
        if not sonuc:
            return False
        soyle = soyle or self._dugumde_soyle
        try:
            soyle(sonuc.cevap)
        except Exception as hata:
            if sonuc.geri_al is None:
                raise
            print("yeni sesle konusamadim, eski sese donuyorum:", hata)
            sonuc.geri_al()
            if sonuc.hata_cevabi:
                soyle(sonuc.hata_cevabi)
        return True

    def _yonlendir(self, metin, soyle=None, sohbete=None, ses_komut=None):
        """Bir cumlenin TEK sirasi (ses dugumu de telefon da buradan gecer):
        muzik modu -> asistanin kendi sesi -> ev katmani (hepsi bedava,
        LLM'siz; eslesirse cevap soylenir, Claude'a HIC gitmez) -> Claude.
        soyle: sabit cevabin cikisi (verilmezse ses dugumu); sohbete: Claude
        turu (verilmezse sohbet.cevapla).
        Cumleyi isleyen katmani doner: "muzik" | "ses" | "ev" | "sohbet" |
        None (sohbet katmani yok ve eslesme yok). Katman ve sure "zaman:"
        satiri icin self._zaman'a yazilir (akis aynen)."""
        bas = self._saat()
        yol = "hata"
        try:
            yol = self._katmanlara_gonder(metin, soyle, sohbete, ses_komut)
            return yol
        finally:
            self._zaman["yol"] = yol or "yok"
            self._zaman["yonlendirme"] = self._saat() - bas

    def _katmanlara_gonder(self, metin, soyle, sohbete, ses_komut):
        if self._muzik_dene(metin, soyle):
            return "muzik"
        if self._ses_dene(metin, soyle, ses_komut):
            return "ses"
        if self._ev_dene(metin, soyle):
            return "ev"
        if self._sohbet is None:
            return None
        # Claude cagrisi da gunluk sayaca dahil (sinir STT + Claude toplamidir).
        self._sayac and self._sayac.artir()
        (sohbete or self._sohbet.cevapla)(metin)
        return "sohbet"

    def _yedek_kaynaga_dus(self):
        """Ses dugumu kopuk: bu makinenin mikrofonuna gecmeyi dener. Mikrofon
        yoksa (ornegin mikrofonsuz sunucu) her adimda yeniden denemek kaydi doldurur; ilk
        deneme hemen, sonrakiler ustel artan araliklarla (5, 10, 20 ... sn,
        en cok YEDEK_EN_UZUN_BEKLEME_SN) yapilir, deneme basina tek satir."""
        simdi = self._saat()
        if self._yedek_sonraki is not None and simdi < self._yedek_sonraki:
            return
        if self._yedek_deneme == 0:
            print("ses dugumu koptu — bu makinenin mikrofonuna geciyorum")
        yedek = self._yedek_kaynak_kur()
        if yedek is not None:
            # Eski kaynak (ses dugumu) birakiliyor: arka planda yeniden
            # baglanmayi surdurmesin (mikrofon burada, isik/hoparlor orada
            # yari bagli bir hal olusurdu).
            birak = getattr(self._kaynak, "birak", None)
            if birak is not None:
                birak()
            self._kaynak = yedek
            self._kesme_acik = False
            self._yedek_kaynak_kur = None  # tek yonlu dusus
            if self._dusme_bildir:
                self._dusme_bildir()
            return
        self._yedek_deneme += 1
        bekleme = min(YEDEK_ILK_BEKLEME_SN * 2 ** (self._yedek_deneme - 1),
                      YEDEK_EN_UZUN_BEKLEME_SN)
        self._yedek_sonraki = simdi + bekleme
        # Bu satir yalniz MIKROFON denemesidir; ses dugumune yeniden
        # baglanmayi ag_kaynak ayrica surdurur (kendi satirlariyla).
        print("ses dugumu kopuk ve bu makinede mikrofon yok (%d. deneme) — "
              "mikrofon %d sn sonra yeniden denenir; ses dugumune yeniden "
              "baglanma ayrica suruyor" % (self._yedek_deneme, bekleme))

    def adim(self):
        """Bir ses parcasi isle. Kaynak bittiyse False."""
        self._telefon_bak()
        # Zamanlayicilar (kismanin geri alinmasi, kaydin bitisi) muzik modu
        # acikken de islesin: tik muzik modunun erken donusunden ONCE.
        self._tur_olayi("tik")
        if self._muzik is not None and self._muzik_adimi():
            return True
        # Ses dugumu koptuysa bu makinenin mikrofonuna dus (soz kesme kapanir)
        # — yalniz dugume bu calismada en az bir kez baglanildiysa.
        if getattr(self._kaynak, "kopuk", False):
            if self._yedek_kaynak_kur is None:
                pass
            elif getattr(self._kaynak, "bir_kez_baglandi", False):
                self._yedek_kaynaga_dus()
            elif not self._hic_baglanmadi_yazildi:
                self._hic_baglanmadi_yazildi = True
                print("ses dugumune bu calismada hic baglanilamadi — bu "
                      "makinenin mikrofonuna gecilmez (yedek yalniz bir kez "
                      "baglanan dugum koparsa devreye girer); ses dugumune "
                      "baglanma suruyor")
        elif self._yedek_deneme:
            # Dugum geri geldi: sonraki kopusta bekleme bastan baslar.
            print("ses dugumu geri geldi")
            self._yedek_deneme = 0
            self._yedek_sonraki = None

        parca = self._kaynak.oku()
        if parca is None:
            self._konusmayi_bitir()  # kuyrukta kalan konusmayi kacirma
            return False

        self._cihaz_olaylari()

        # Erken denemenin sonucu (arka planda geldiyse): "evet" ve ayni
        # cumle suruyorsa tur o metinle biter; bu parca cumleye girmez.
        if self._erken_topla():
            return True

        if self._sagir_kalan > 0:
            self._sagir_kalan -= len(parca)
            return True

        if self._sohbet is not None and self.durum == "SOHBET":
            if self._sohbet.kapat_istendi() or self._sohbet.zamanasimi_mi():
                self._beklemeye_don()

        enerji = float(np.sqrt((parca ** 2).mean()))
        # Cihaz turunda taban esik (canli olcum: yakin konusma 0.04-0.30, uzak
        # ~0.02-0.04, acik TV 0.003-0.018): TV duzeyi "konusma" sayilmasin.
        uyarla = self._gurultu if self._cihaz_tur == "dinliyor" else None
        if uyarla is not None:
            esik = uyarla.baslangic()  # sakin odada CIHAZ_ESIK
        else:
            esik = CIHAZ_ESIK if self._cihaz_tur == "dinliyor" else self._esik
        if self._vad is not None:
            konusma_var = enerji >= esik and self._vad.konusma_var_mi(parca)
        else:
            konusma_var = enerji >= esik

        # Sohbet mesguliyet gecisleri (TTS caliyor mu?)
        if self._sohbet is not None and self.durum == "SOHBET":
            mesgul = self._sohbet.mesgul()
            if self._onceki_mesgul and not mesgul:
                # TTS bitti: tamponda kalan kendi sesimizi at (geri besleme).
                self._kendi_sesinden_sonra()
            self._onceki_mesgul = mesgul
            if mesgul:
                if not self._kesme_acik:
                    return True  # Mac mikrofonu: yanki iptali yok, sirali akis
                # Soz kesme: >= KESME_SN kesintisiz konusma gorulurse sus.
                if konusma_var:
                    self._kesme_ornek += len(parca)
                    if self._kesme_ornek >= int(KESME_SN * ORNEK_HIZI):
                        self._sohbet.kes()
                        self._kesme_ornek = 0
                        self._kesildi = True
                else:
                    self._kesme_ornek = 0
                # kesme_acik'te konusma birikmeye devam eder: kesen cumle
                # asagida normal akisa girer (komut mu, sohbet mi).

        if self._cihaz_tur == "dinliyor":
            self._cihaz_ornek += len(parca)
            self._cihaz_toplam += len(parca)
            self._cihaz_seviyeler.append(enerji)
            if uyarla is not None and hasattr(uyarla, "tur_parcasi"):
                uyarla.tur_parcasi(enerji)  # tur ici taban (arka planda konusma)
            if konusma_var:
                self._cihaz_tepe = max(self._cihaz_tepe, enerji)
                devam_esigi = (uyarla.devam(self._cihaz_tepe)
                               if uyarla is not None
                               else CIHAZ_ORAN * self._cihaz_tepe)
                if enerji < devam_esigi:
                    konusma_var = False  # uzaktaki ses (TV), kullanici degil
            if uyarla is not None and not konusma_var and not self._biriken:
                # Konusma baslamadan onceki konusma-disi ses = arka plan.
                uyarla.arka_plan(enerji)
            if (not self._biriken
                    and self._cihaz_toplam >= int(CIHAZ_TUR_MAKS_SN * ORNEK_HIZI)):
                self._cihaz_turu_kapat()
                return True
            if not self._biriken and not konusma_var:
                if self._cihaz_sessiz_bekleme():
                    return True

        if konusma_var:
            if not self._biriken:
                print("duyuyorum...")
                # Yeni cumle: onceki cumlenin denemesi bundan sonra bayattir.
                self._erken_kusak += 1
                self._erken_sira = 0
                if self._cihaz_tur == "dinliyor":
                    self._kaynak_cagir("konusma_basladi")
                    self._tur_olayi("konusma_basladi",
                                    len(self._cihaz_seviyeler) - 1)
                    if self._cihaz_onceki is not None:
                        # bir onceki parca da cumleye girer (ilk hece kirpilmasin)
                        self._biriken.append(self._cihaz_onceki)
            self._biriken.append(parca)
            self._biriken_ornek += len(parca)
            self._sessiz_sayaci = 0
            if (self._sohbet is not None and self.durum == "BEKLEME"
                    and not self._wake_denendi and not self._yoksay
                    and self._biriken_ornek >= int(WAKE_KONTROL_SN * ORNEK_HIZI)):
                self._wake_on_kontrol()
            ust = CIHAZ_MAKS_SN if self._cihaz_tur == "dinliyor" else MAKS_KONUSMA_SN
            if self._biriken_ornek >= ust * ORNEK_HIZI:
                self._konusmayi_bitir()  # surekli gurultu — sessizce olme
        elif self._biriken:
            if self._cihaz_tur == "dinliyor":
                # Cumle ici kisik heceler / kisa duraklar da yaziya gitsin:
                # yalniz "konusma" parcalarini biriktirmek kelime yutuyordu
                # ("on bes yap" -> "bes").
                self._biriken.append(parca)
            self._sessiz_sayaci += 1
            if self._sessiz_sayaci >= self._sessiz_parca:
                self._konusmayi_bitir()
        else:
            self._sessizlikte_sifirla()
        if self._cihaz_tur == "dinliyor":
            self._cihaz_onceki = parca
            self._erken_dene()
        return True

    # --- erken deneme (SES_ERKEN_DENEME), bkz. ERKEN_DENEME_ANLARI ---
    def _erken_dene(self):
        """Ana dongu: cihaz turunda biriken konusma siradaki ani gectiyse
        o ana kadarki sesi arka planda dener. Ucusta deneme varken, sessizlik
        sayilirken (cumle zaten bitmek uzere) ve gunluk sinir doluyken
        atilmaz. Ses okuma ASLA beklemez."""
        if (not self._erken_acik or self._erken_ucus is not None
                or not self._biriken or self._sessiz_sayaci != 0):
            return
        anlar = ERKEN_DENEME_ANLARI
        sira = self._erken_sira
        while (sira < len(anlar)
               and self._biriken_ornek >= int(anlar[sira] * ORNEK_HIZI)):
            sira += 1    # geride kalan anlar atlanir: tek deneme, en son an
        if sira == self._erken_sira:
            return
        # Sinir: _stt_izinli() DEGIL — o, doluysa soz ortasinda "sinir"
        # sesini calar; bildirim bugunku gibi cumle sonunda kalsin.
        if self._sayac is not None and self._sayac.asildi_mi():
            return
        self._erken_sira = sira
        self._sayac and self._sayac.artir()   # deneme de ucretli STT cagrisi
        kutu = {"kusak": self._erken_kusak,
                "an": self._biriken_ornek / ORNEK_HIZI,
                "ses": np.concatenate(self._biriken)}
        self._erken_ucus = kutu
        # Duzey / degisen baglami (ses/ev_koprusu.py) is parcacigina gecsin.
        baglam = contextvars.copy_context()
        self._erken_baslat(lambda: baglam.run(self._erken_is, kutu))

    def _erken_is(self, kutu):
        """ARKA PLAN is parcacigi: dinleyicinin durumuna DOKUNMAZ; sonucu
        tek atamayla kutuya birakir. Her hata "hayir"dir."""
        metin, neden, bosluk, stt_sn = "", None, None, None
        try:
            bas = self._saat()
            metin, son = self._stt.cozumle_ayrintili(
                kutu["ses"], ORNEK_HIZI, zaman_asimi=ERKEN_STT_ZAMANASIMI_SN)
            stt_sn = self._saat() - bas
            metin = metin or ""
            suzgec = (self._dokum_suzgeci(metin)
                      if self._dokum_suzgeci is not None and metin.strip()
                      else None)
            if not metin.strip():
                neden = "bos"
            elif suzgec:
                neden = "suzgec: %s" % suzgec
            elif son is None:
                neden = "zaman yok"
            else:
                bosluk = len(kutu["ses"]) / ORNEK_HIZI - son
                if bosluk < ERKEN_BOSLUK_SN:
                    neden = "soz suruyor %.2f sn" % bosluk
                elif not self._ev_eslesir(metin):
                    neden = "eslesmedi"
        except Exception as hata:
            neden = "hata: %s" % (str(hata)[:80] or type(hata).__name__)
        kutu["sonuc"] = {"evet": neden is None, "neden": neden,
                         "metin": metin, "bosluk": bosluk, "stt": stt_sn}

    def _erken_topla(self):
        """Ana dongu, her parcada: sonuc geldiyse alir. "Evet" ve AYNI cumle
        hala dinleniyorsa turu o metinle bitirir (normal cumle sonu akisi,
        ikinci STT yok) ve True doner. Bayat sonuc (cumle bitti, tur kapandi
        ya da yeni cumle basladi) yok sayilir; kayda tek kisa satir (deneme
        ucretli bir STT cagrisiydi, gorunsun)."""
        kutu = self._erken_ucus
        if kutu is None or "sonuc" not in kutu:
            return False
        self._erken_ucus = None
        s = kutu["sonuc"]
        if (kutu["kusak"] != self._erken_kusak
                or self._cihaz_tur != "dinliyor" or not self._biriken):
            print("erken deneme: +%.1f sn, bayat, yok sayildi (cumle "
                  "bitmisti; %s)" % (kutu["an"], "yakalardi" if s["evet"]
                                     else "olmadi: %s" % s["neden"]))
            return False
        if not s["evet"]:
            metin = " ".join(s["metin"].split())
            if len(metin) > ERKEN_METIN_SINIRI:
                metin = metin[:ERKEN_METIN_SINIRI] + "…"
            ek = "" if s["stt"] is None else ", stt %.2f sn" % s["stt"]
            print("erken deneme: +%.1f sn, olmadi (%s%s): %s"
                  % (kutu["an"], s["neden"], ek, metin))
            return False
        print("erken deneme: +%.1f sn'de yakalandi (stt %.2f sn, son "
              "sozcukten beri %.2f sn): %s"
              % (kutu["an"], s["stt"], s["bosluk"], s["metin"]))
        self._konusmayi_bitir(hazir=(s["metin"], kutu["ses"], s["stt"]))
        return True

    # --- muzik modu ---
    def _muzik_dene(self, metin, soyle=None):
        """Cumle muzik modu komutuysa ("müzik modunu aç") cevabi sesli
        soyler ve True doner; mod, tur kapaninca _muzik_adimi'nda baslar."""
        if self._muzik is None:
            return False
        cevap = self._muzik.komut(metin)
        if not cevap:
            return False
        (soyle or self._dugumde_soyle)(cevap)
        return True

    def _muzik_adimi(self):
        """Mod acikken parcayi burada tuketir (True); degilse False doner
        ve adim() her zamanki yolundan devam eder."""
        m = self._muzik
        if (m.bekliyor and self._cihaz_tur is None and not self._biriken
                and self._sagir_kalan <= 0
                and not (self._sohbet is not None and self._sohbet.mesgul())):
            m.baslat(self._kaynak)  # acik tur kalmadi: simdi baslayabilir
        if not m.acik:
            if self._muzik_acikti:
                self._muzik_kapandi()
            return False
        self._muzik_acikti = True
        if getattr(self._kaynak, "kopuk", False):
            # Mac mikrofonuna dusmeden ONCE bitir: baska mikrofonla isik
            # oynatilmaz.
            m.kapat("ses düğümü koptu")
            self._muzik_kapandi()
            return False
        parca = self._kaynak.oku()
        if parca is None:
            m.kapat("ses kaynağı bitti")
            self._muzik_kapandi()
            return False
        try:
            # Dugumun akis olaylari burada tuketilir: konusma turu ACMAZ.
            durdurma_al = getattr(self._kaynak, "durdurma_al", None)
            if durdurma_al is not None and durdurma_al() is not None:
                m.akis_durdu()
            uyanma_al = getattr(self._kaynak, "uyanma_al", None)
            if uyanma_al is not None and uyanma_al() is not None:
                m.akis_basladi()
            m.parca(parca)
            devam = m.adim()
        except Exception as hata:
            print("muzik modunda sorun, kapatiyorum:", hata)
            m.kapat("hata")
            devam = False
        if not devam:
            self._muzik_kapandi()
        return True

    def _muzik_kapandi(self):
        """Mod bitti: dugum uyandirma sozcugu bekleyen haline doner, modda
        biriken ses atilir (muzik konusma sanilmasin)."""
        self._muzik_acikti = False
        self._kaynak_cagir("dinlemeyi_kapat")
        bosalt = getattr(self._kaynak, "bosalt", None)
        if bosalt:
            bosalt()
        self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
        self._cihaz_tur = None

    # --- cihaz uyandirmasi ("Okay Nabu") ---
    def _kaynak_cagir(self, ad):
        islev = getattr(self._kaynak, ad, None)
        if islev is None:
            return
        try:
            islev()
        except Exception as hata:
            print("ses dugumune '%s' bildirilemedi: %s" % (ad, hata))

    def _cihaz_olaylari(self):
        """Dugumden gelen tur olaylari: uyandi / turu kendisi kesti; ayrica
        cevabi biten turu kapatir (dugum bosa donsun, isik sonsun)."""
        uyanma_al = getattr(self._kaynak, "uyanma_al", None)
        if uyanma_al is None:
            return
        durdurma_al = getattr(self._kaynak, "durdurma_al", None)
        if durdurma_al is not None and durdurma_al() is not None:
            # Dugum turu kendisi kesti: cevap sirasinda uyandirma sozcugu
            # soylendi (soz kesme) ya da dugumde hata. Konusuyorsak sus.
            if self._sohbet is not None and self._sohbet.mesgul():
                print("sozum kesildi")
                self._sohbet.kes()
                # Kesen kisi devam ediyor ("Okay Nabu, saat kac"): ikinci bir
                # uyandirma beklemeden dinle.
                self._kaynak_cagir("dinlemeyi_ac")
            self._cihaz_tur = None
            self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
            self._tur_bitti(self._cihaz_seviyeler, kesildi=True)
        if uyanma_al() is not None:
            self._cihaz_uyandi()
        elif (self._cihaz_tur == "cevap"
              and not (self._sohbet is not None and self._sohbet.mesgul())):
            # "Bana soylenmedi" bayragi BIR kez okunur: tur kapanmadan once
            # okunur ki tur sonucuna (izleyicilere) da yazilabilsin.
            yok_sayildi = self._yok_sayildi_oku()
            if yok_sayildi:
                self._tur_sonuc = "bana soylenmedi"
            self._cihaz_turu_kapat()
            if not self._yok_sayilan_icin_efendim(yok_sayildi):
                self._soru_sorulduysa_dinle()

    def _yok_sayildi_oku(self):
        yok = getattr(self._sohbet, "yok_sayildi", None)
        return bool(yok is not None and yok())

    def _yok_sayilan_icin_efendim(self, yok_sayildi=None):
        """Duyulan cumle bize soylenmemis (TV konusuyordu, Claude yok saydi):
        kullanici uyandirdi ama daha konusmadi. Bir kez "Efendim?" deyip
        uyandirmasiz dinle; ikincisinde tur sessizce kapanir. Yok sayildiysa
        True. yok_sayildi: bayrak zaten okunduysa degeri (None: simdi oku)."""
        if yok_sayildi is None:
            yok_sayildi = self._yok_sayildi_oku()
        if not yok_sayildi:
            return False
        print("bana soylenmedi (TV?)")
        if not self._efendim_dendi:
            if self._efendim_sesli:
                self._sohbet.selam_ver()  # "Efendim?" (senkron)
                self._kendi_sesinden_sonra()
            # Sessiz kipte de BIR kez daha dinlenir; ikinci red turu kapatir
            # (dongu yok: devam turunda _efendim_dendi True gelir).
            self._devam_turu = True   # sonraki tur: Efendim denmis sayilir
            self._kaynak_cagir("dinlemeyi_ac")
        return True

    def _soru_sorulduysa_dinle(self):
        """Haaland soru sorduysa ("Hangi ışığı?") kullanici "Okay Nabu"
        demeden cevap verebilsin: dugum bir tur daha dinlemeye alinir.
        Cevap gelmezse "Efendim?" denmez, tur sessizce kapanir."""
        soru = getattr(self._sohbet, "soru_soruldu", None)
        if soru is None or self._sohbet.kapat_istendi() or not soru():
            return
        if self._devam_sayisi >= DEVAM_TURU_SINIRI:
            return
        self._kendi_sesinden_sonra()
        self._devam_turu = True
        self._kaynak_cagir("dinlemeyi_ac")

    def _cihaz_uyandi(self):
        """Uyandirma sozcugu duyuldu. "Efendim?" DENMEZ: kullanici tek nefeste
        devam ediyor olabilir ("Okay Nabu, sesi kis"); yalniz susarsa denir."""
        print("uyandim")
        if self._sohbet is not None:
            if self._sohbet.mesgul():
                self._sohbet.kes()
            if self.durum != "SOHBET":
                self.durum = "SOHBET"
                self._kanca(self._oturum_acilinca)
                self._sohbet.baslat(selam=False)
        yok = getattr(self._sohbet, "yok_sayildi", None)
        if yok is not None:
            yok()  # onceki turdan kalan "bana soylenmedi" bayragi bu tura sarkmasin
        self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
        self._sagir_kalan = 0  # onceki sagirlik tek nefes komutu yutmasin
        self._yoksay = self._wake_denendi = False
        self._cihaz_tur = "dinliyor"
        self._cihaz_ornek = 0
        self._cihaz_toplam = 0
        self._cihaz_seviyeler = []
        self._cihaz_onceki = None
        # Devam turu (Haaland soru sordu): "Efendim?" denmis sayilir, cevap
        # gelmezse CIHAZ_BEKLEME_SN sonra sessizce kapanir. Onceki turun ses
        # tepesi korunur: cevap kullanicinin sesi duzeyinde olmali, TV
        # duzeyindeki ses cevap sayilmaz.
        tur = "devam" if self._devam_turu else "uyanma"
        if self._devam_turu:
            self._devam_sayisi += 1
        else:
            self._devam_sayisi = 0
            self._cihaz_tepe = 0.0
            if self._gurultu is not None:
                self._gurultu.sifirla()  # arka plan her turda yeniden olculur
        self._efendim_dendi, self._devam_turu = self._devam_turu, False
        vad_sifirla = getattr(self._vad, "sifirla", None)
        if vad_sifirla:
            vad_sifirla()
        # Her uyanmada (oturum icindekiler, devam turlari dahil) — oturum
        # kancasi (oturum_acilinca) yalniz oturumun ilk uyanmasinda calisir.
        self._tur_acik = True
        self._tur_sonuc = self._tur_yol = None
        self._tur_olayi("tur_basladi", tur)

    def _cihaz_sessiz_bekleme(self):
        """Uyandi ama soz yok. Once "Efendim?", sonra da yoksa turu kapat.
        Tur kapandiysa / selam verildiyse True (parca islenmez)."""
        if (not self._efendim_dendi
                and self._cihaz_ornek >= int(EFENDIM_SN * ORNEK_HIZI)):
            self._efendim_dendi = True
            self._cihaz_ornek = 0
            if not self._efendim_sesli:
                return False  # sessiz kip: ses yok, sagirlik yok, dinleme surer
            if self._sohbet is not None:
                self._sohbet.selam_ver()  # "Efendim?" (senkron)
                self._kendi_sesinden_sonra()
            return True
        if (self._efendim_dendi
                and self._cihaz_ornek >= int(CIHAZ_BEKLEME_SN * ORNEK_HIZI)):
            self._cihaz_turu_kapat()
            return True
        return False

    def _cihaz_turu_kapat(self):
        seviyeler, arka_plan = self._cihaz_seviyeler, None
        if self._cihaz_seviyeler:
            print("seviyeler:", " ".join("%.3f" % e for e in self._cihaz_seviyeler[:60]))
            self._cihaz_seviyeler = []
            arka_plan = self._arka_plani_kaydet()
        self._cihaz_tur = None
        self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
        bosalt = getattr(self._kaynak, "bosalt", None)
        if bosalt:
            bosalt()
        self._kaynak_cagir("oturum_bitti")
        self._tur_bitti(seviyeler, arka_plan)

    def _arka_plani_kaydet(self):
        """Canli dogrulama icin: bu turda olculen arka plan tabani ve
        uyarlanmis esikler (uyarlama kapaliyken de: 'acik olsaydi')."""
        g = self._gurultu
        taban = getattr(g, "taban", lambda: None)()
        kaynak = "konusma oncesi"
        if taban is None and hasattr(g, "tur_tabani"):
            # Arka planda konusma / muzik: olcum turun zayif parcalarindan.
            taban, kaynak = g.tur_tabani(self._cihaz_tepe), "tur ici"
        if taban is None or not hasattr(g, "uyarlanmis_devam"):
            return None
        esikler = (g.uyarlanmis_baslangic(),
                   g.uyarlanmis_devam(self._cihaz_tepe))
        etkin = bool(getattr(g, "etkin", True))
        ek = "" if kaynak == "konusma oncesi" else " (tur ici)"
        if etkin:
            print("arka plan%s: taban %.3f, baslangic esigi %.3f, "
                  "devam esigi %.3f" % ((ek, taban) + esikler))
        else:
            print("arka plan%s: taban %.3f (uyarlama kapali; acik olsaydi "
                  "baslangic %.3f, devam %.3f)" % ((ek, taban) + esikler))
        return {"taban": taban, "baslangic_esigi": esikler[0],
                "devam_esigi": esikler[1], "uyarlama": etkin,
                "kaynak": kaynak}

    def _sessizlikte_sifirla(self):
        """Tampon bosken gelen sessizlik parcasi: surmekte olan cumle bitti.

        Wake 2 sn kapisinda yakalanip kullanici hemen sustuysa kuyruk parcasi
        hic gelmez ve _konusmayi_bitir() cagrilmaz; bayraklar burada
        temizlenmezse _yoksay bir sonraki cumleye sizip oturumun ILK gercek
        cumlesini STT'siz yutar.
        """
        self._yoksay = False
        self._wake_denendi = False

    def _stt_izinli(self):
        """Sayac kontrolu: sinir asildiysa STT cagrilmaz, bir kez bildirilir."""
        if self._sayac is None:
            return True
        if self._sayac.asildi_mi():
            if not self._sinir_bildirildi:
                self._sinir_bildirildi = True
                if self._sinir_bildir:
                    self._sinir_bildir()
            return False
        return True

    def _wake_on_kontrol(self):
        """TV freni: cumlenin tamamini beklemeden ilk ~2 saniyeyi STT'ye
        gonderir ('Haaland' basta soylenir). Wake degilse cumlenin kalani
        STT'siz atilir — TV acikken her konusma parasi para yakmasin."""
        self._wake_denendi = True
        if not self._stt_izinli():
            self._yoksay = True
            return
        self._sayac and self._sayac.artir()
        bas = np.concatenate(self._biriken)[:int(WAKE_KONTROL_SN * ORNEK_HIZI)]
        metin = self._stt.cozumle(bas, ORNEK_HIZI)
        print("duydum (wake kontrol):", metin)
        if self._wake_kontrol(metin):
            self._sohbete_gec()
            self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
        # Her iki durumda da AYNI cumlenin kalani STT'siz atilir: wake degilse
        # TV freni, wake ise ilk 2 sn'yi zaten duyduk ("Haaland nasilsin"in
        # kalani ikinci bir STT cagrisi hak etmiyor). Bayrak yalnizca
        # SURMEKTE OLAN cumleyi kapsar; sessizlik bosluğu cumleyi bitirince
        # _sessizlikte_sifirla() onu temizler, yoksa oturumun ilk gercek
        # cumlesi de yutulurdu.
        self._yoksay = True

    def _isik(self, acik):
        """Ses dugumunun isik halkasi: uyanikken yanar (kaynak destekliyorsa)."""
        isik = getattr(self._kaynak, "isik", None)
        if isik is None:
            return
        try:
            isik(acik)
        except Exception as hata:
            print("isik ayarlanamadi:", hata)

    @staticmethod
    def _kanca(islev):
        if islev is None:
            return
        try:
            islev()
        except Exception as hata:
            print("oturum kancasi calismadi:", hata)

    def _sohbete_gec(self):
        self.durum = "SOHBET"
        self._isik(True)
        self._kanca(self._oturum_acilinca)
        self._sohbet.baslat()  # "Efendim?" der (senkron)
        self._kendi_sesinden_sonra()

    def _beklemeye_don(self):
        self.durum = "BEKLEME"
        self._isik(False)
        self._kanca(self._oturum_kapaninca)
        self._sohbet.bitir()

    def _konusmayi_bitir(self, hazir=None):
        """Biriken cumleyi isler. Cihaz uyandirmasi turundaysa once dugume
        "komutu aldim" der (mikrofon kapanir, 'dusunuyor' isigi doner); cevap
        beklenmiyorsa turu hemen kapatir, bekleniyorsa (Claude konusuyor)
        _cihaz_olaylari cevap bitince kapatir. hazir: (metin, ses, stt_sn) —
        erken denemenin metni; STT yeniden cagrilmaz, gerisi ayni akis."""
        cihaz = self._cihaz_tur == "dinliyor" and bool(self._biriken)
        if cihaz:
            self._cihaz_tur = "cevap"
            self._kaynak_cagir("dusunuyor")
            self._tur_olayi("konusma_bitti", len(self._cihaz_seviyeler) - 1)
        try:
            self._cumleyi_isle(hazir)
        finally:
            if (cihaz and self._cihaz_tur == "cevap"
                    and not (self._sohbet is not None and self._sohbet.mesgul())):
                self._cihaz_turu_kapat()

    def _cumleyi_isle(self, hazir=None):
        """STT'ye giden her cumleden sonra TEK "zaman:" satiri (yol ne olursa
        olsun, istisnada da; istisna yine yukari cikar)."""
        self._zaman = {}
        try:
            self._cumleyi_coz_ve_isle(hazir)
        finally:
            if "stt" in self._zaman:
                print(zaman_satiri(self._zaman))

    def _cumleyi_coz_ve_isle(self, hazir=None):
        if not self._biriken:
            return
        ses = np.concatenate(self._biriken)
        self._biriken, self._sessiz_sayaci, self._biriken_ornek = [], 0, 0
        yoksay, self._yoksay = self._yoksay, False
        self._wake_denendi = False
        if yoksay:
            return  # wake on-kontrolunden gecemedi, kalani isleme
        if hazir is not None:
            # Erken deneme: STT zaten yapildi (sayaca baslarken girdi); ses
            # denemenin parcasi, sure denemenin STT suresi.
            metin, ses, self._zaman["stt"] = hazir
        else:
            if not self._stt_izinli():
                return
            self._sayac and self._sayac.artir()
            bas = self._saat()
            metin = self._stt.cozumle(ses, ORNEK_HIZI)
            self._zaman["stt"] = self._saat() - bas
        print("duydum:", metin)
        _ayiklama_kaydi(ses)
        neden = None
        if self._dokum_suzgeci is not None and metin.strip():
            neden = self._dokum_suzgeci(metin)
            if neden:
                print("soz degil (%s), yok sayildi" % neden)
        cihaz_turu = self._cihaz_tur == "cevap"
        if cihaz_turu:
            self._tur_olayi("stt", ses, metin, neden)
            if neden:
                self._tur_sonuc = "suzgece takildi"
        if neden:
            metin = ""
        if self._cihaz_tur == "cevap":
            if not metin.strip():
                # Soz degildi (TV, tikirti): tur kapanmaz, dinlemeye donulur.
                self._cihaz_tur = "dinliyor"
                self._kaynak_cagir("konusma_basladi")
                return
            self._kaynak_cagir("dinleme_bitti")  # komut anlasildi: mikrofon kapanir
        if self._sohbet is None:
            # Eski (sohbetsiz) yol: dogrudan komut esle — geri uyumluluk.
            yol = self._yonlendir(metin)
            if cihaz_turu:
                self._tur_sonuc, self._tur_yol = "beyne gitti", yol
            return
        if self.durum == "BEKLEME":
            # BEKLEME'de komutlar yok sayilir; yalniz wake islenir.
            if self._wake_kontrol(metin):
                self._sohbete_gec()
            return
        # SOHBET: once siki komut (bedava, aninda), sonra Claude.
        kesilmisti, self._kesildi = self._kesildi, False
        if not metin.strip():
            # STT bir sey cikaramadi (oksuruk, kapi sesi). Soz kesilmisse
            # Haaland yarim kalan cevabini kisaca toparlasin; kesilmemisse
            # sessizce gec (bos metin Claude'a para yakmasin).
            if kesilmisti:
                self._sayac and self._sayac.artir()
                self._sohbet.cevapla(TOPARLA_MESAJI)
            return
        if cihaz_turu:
            # Claude cevabi surerken tur acik kalir; sonuc simdiden yazilir
            # ("bana soylenmedi" tur kapanirken bunu ezer).
            self._tur_sonuc = "beyne gitti"
        yol = self._yonlendir(metin)
        if cihaz_turu:
            self._tur_yol = yol

    # --- telefon (bas-konus) turu, ses/telefon.py ---
    def telefon_mesgul_mu(self):
        """Ses dugumunde tur suruyor mu? (uyandi/dinliyor/cevapliyor,
        sohbette cumle birikiyor, Claude konusuyor). HTTP is parcacigindan
        da okunur: yalniz basit alanlar, kilitsiz (karar yine ana dongude
        is alinirken verilir)."""
        return (self._cihaz_tur is not None
                or (self.durum == "SOHBET" and bool(self._biriken))
                or (self._sohbet is not None and self._sohbet.mesgul()))

    def _telefon_bak(self):
        """Kuyrukta telefon turu varsa BU ana dongude isler; is ne olursa
        olsun bitirilir (_dinle_dongusu hatayi yutar, telefon beklemesin)."""
        if self._telefon is None:
            return
        is_ = self._telefon.al()
        if is_ is None:
            return
        from ses import telefon
        sonuc = {"durum": "hata", "cevap": telefon.SORUN}
        try:
            sonuc = self.telefon_turu(is_.ses, getattr(is_, "duzey", None))
        except Exception as hata:
            print("telefon turunda sorun:", hata)
        finally:
            self._telefon.bitir(
                is_, sonuc if sonuc.get("mesgul")
                else telefon.yanit_govdesi(sonuc))

    def telefon_turu(self, ses, duzey=None):
        """Telefondan gelen tek soz (16 kHz float32): dugumdeki cumleyle
        ayni sira (_yonlendir), ayni oturum / hafiza / gunluk sayac; ama
        cevap telefona doner, ses dugumunden HICBIR sey calmaz (ne onay,
        ne "Efendim?", ne hazir sesler). duzey: ev sunucusunun bildirdigi
        erisim duzeyi; yonetici disindaysa (ev halki) tur boyunca ev
        sunucusuna giden her istek o duzeye indirilir — komut da Claude'un
        ev araci da `ozel` cihazi (kamera) goremez. Doner: {"durum",
        "duyulan", "cevap", "mp3", "devam", "yol", "degisen"} ya da dugum
        mesgulse {"mesgul": True}. degisen: tur boyunca ev sunucusunun
        (komut da Claude'un ev araci da) "degisti" dedigi cihazlar, ayni
        duzeyin gorunumuyle (ses/ev_koprusu.degisenleri_topla)."""
        from ses import ev_koprusu
        if self.telefon_mesgul_mu():
            return {"mesgul": True}
        kisit = None if duzey in (None, "", "yonetici") else duzey
        self._zaman = {}
        try:
            with ev_koprusu.duzeyle(kisit), \
                    ev_koprusu.degisenleri_topla() as degisen:
                sonuc = self._telefon_turu(ses)
        finally:
            if "stt" in self._zaman:   # gunluk sinir doluysa STT de yok
                print(zaman_satiri(self._zaman, "telefon"))
        # Claude gec kalip kesildiyse arkada biten arac cagrisi listeye
        # sonradan yazabilir: yanita o anki kopya gider. Bos ise alan yok.
        if degisen:
            sonuc = dict(sonuc, degisen=list(degisen))
        return sonuc

    def _telefon_turu(self, ses):
        from ses import telefon
        cikis = telefon.Cikis(self._telefon_sesi)

        def sonuc(durum, cevap, duyulan="", yol=None, devam=False):
            return {"durum": durum, "duyulan": duyulan, "cevap": cevap,
                    "mp3": cikis.mp3(), "devam": devam, "yol": yol}

        def sabit(durum, cumle, duyulan="", yol=None, sesli=True):
            if sesli:
                try:
                    cikis.soyle(cumle)
                except telefon.SesUretilemedi as hata:
                    print("telefon cevabi seslendirilemedi:", hata)
            return sonuc(durum, cumle, duyulan, yol)

        # Maliyet kapilari dugumdekiyle ayni: gunluk sinir, STT sayaci,
        # soz olmayan dokum suzgeci; bos soz Claude'a gitmez.
        if self._sayac is not None and self._sayac.asildi_mi():
            # sinir dolu: bulut TTS'e de gidilmez (uygulama yaziyi okur)
            return sabit("sinir", telefon.hazir_cumle("sinir"), sesli=False)
        self._sayac and self._sayac.artir()
        bas = self._saat()
        metin = (self._stt.cozumle(ses, ORNEK_HIZI) or "").strip()
        self._zaman["stt"] = self._saat() - bas
        print("telefondan duydum:", metin)
        if self._dokum_suzgeci is not None and metin:
            neden = self._dokum_suzgeci(metin)
            if neden:
                print("soz degil (%s), yok sayildi" % neden)
                metin = ""
        if not metin:
            return sabit("bos", telefon.DUYAMADIM)
        # Oturum dugumle ortak: acik degilse burada acilir (selamsiz, TV'ye
        # / isiga dokunmadan); dongu zaman asiminda / vedada kapatip
        # hafizayi gunceller.
        if self._sohbet is not None and self.durum != "SOHBET":
            self.durum = "SOHBET"
            self._sohbet.baslat(selam=False)
        claude = {}

        def sohbete(m):
            bas = self._saat()
            try:
                claude.update(self._telefon_sohbeti(m))
            finally:
                self._zaman["claude"] = self._saat() - bas
        try:
            yol = self._yonlendir(
                metin, soyle=cikis.soyle, sohbete=sohbete,
                ses_komut=self._telefon_ses_komut)
        except telefon.SesUretilemedi as hata:
            print("telefon cevabi seslendirilemedi:", hata)
            return sonuc("tamam", cikis.metin(hata_dahil=True), metin)
        if yol is None:
            return sabit("tamam", telefon.ANLASILMADI, metin)
        if yol == "sohbet":
            if claude.get("cevap"):
                bas = self._saat()
                try:
                    cikis.soyle(claude["cevap"])
                except telefon.SesUretilemedi as hata:
                    print("telefon cevabi seslendirilemedi:", hata)
                finally:
                    self._zaman["soz"] = self._saat() - bas
            return sonuc(claude["durum"], claude.get("cevap", ""), metin,
                         yol, claude.get("devam", False))
        cevap = cikis.metin()
        return sonuc("tamam", cevap, metin, yol, cevap.endswith("?"))

    def _telefon_sohbeti(self, metin):
        """Claude turu telefon icin: cumleler calinmaz, toplanir; tur
        bitene (en cok telefon.SOHBET_SN) beklenir. {"durum", "cevap",
        "devam"} doner."""
        from ses import telefon
        calici = telefon.ToplayanCalici()
        self._sohbet.cevapla(metin, calici=calici)
        if not self._sohbet.bekle(telefon.SOHBET_SN):
            print("telefon turunda Claude gec kaldi, kesiyorum")
            self._sohbet.kes()
            return {"durum": "hata", "cevap": telefon.hazir_cumle("yorgun")}
        son = self._sohbet.son_tur
        if son.get("hata"):
            return {"durum": "hata", "cevap": telefon.hazir_cumle("yorgun")}
        if son.get("yoksay"):
            # Bas-konus bilerek konusmaktir: "bana soylenmedi" sessizlik
            # yerine "anlayamadim" olur. Bayrak dugum turuna sarkmasin.
            self._sohbet.yok_sayildi()
            return {"durum": "tamam", "cevap": telefon.ANLASILMADI}
        cevap = son.get("metin", "")
        return {"durum": "tamam", "cevap": cevap,
                "devam": cevap.endswith("?") and not son.get("kapat")}


def _arka_planda_baslat(is_):
    """Erken denemenin varsayilan kosturucusu. daemon: takili bir STT
    cagrisi kapanisi (gorusuruz, SIGTERM) bekletmez."""
    threading.Thread(target=is_, daemon=True, name="erken-deneme").start()


def _ayiklama_kaydi(ses):
    """SES_AYIKLA_KAYIT=<klasor> ise yaziya dokulen her cumleyi wav olarak
    saklar (canli ayiklama: STT'ye tam olarak ne gitti?)."""
    import os
    klasor = os.environ.get("SES_AYIKLA_KAYIT")
    if not klasor:
        return
    try:
        import time
        os.makedirs(klasor, exist_ok=True)
        yol = os.path.join(klasor, time.strftime("%H%M%S") + ".wav")
        with open(yol, "wb") as dosya:
            from ses import stt as stt_modulu
            dosya.write(stt_modulu.wav_bytes(ses, ORNEK_HIZI))
    except Exception as hata:
        print("ayiklama kaydi yazilamadi:", hata)


class MikrofonKaynagi:
    def __init__(self, ornek_hizi=ORNEK_HIZI, parca_sn=PARCA_SN):
        import sounddevice
        self._akis = sounddevice.InputStream(
            samplerate=ornek_hizi, channels=1, dtype="float32")
        self._akis.start()
        self._adet = int(ornek_hizi * parca_sn)

    def oku(self):
        veri, _ = self._akis.read(self._adet)
        return veri[:, 0]

    def bosalt(self):
        """Tampondaki bekleyen parcalari bloklamadan okuyup atar (kendi
        TTS sesini mikrofonda birakmamak icin, onaydan hemen sonra
        cagrilir)."""
        bekleyen = self._akis.read_available
        if bekleyen:
            self._akis.read(bekleyen)


def _mikrofon_ac(sessiz=False):
    """MikrofonKaynagi() kurar; mikrofon yoksa / izin verilmemisse (ya da
    baska bir PortAudio hatasinda) traceback yerine Turkce yonlendirme
    basip None doner. sessiz=True: hic yazmaz (yinelenen denemeler icin)."""
    try:
        return MikrofonKaynagi()
    except Exception as hata:
        if not sessiz:
            print("mikrofona erisilemedi:", hata)
            if sys.platform == "darwin":
                print("Sistem Ayarlari -> Gizlilik ve Guvenlik -> Mikrofon'dan "
                      "Terminal'e (veya kullandigin uygulamaya) izin ver.")
            else:
                print("Bu makinede ses giris aygiti (mikrofon) bagli ve "
                      "erisilebilir mi? (mikrofon ses dugumundeyse bu olagan)")
        return None


def _yedek_mikrofon():
    """Ses dugumu koptugunda denenecek mikrofon kurucusu: yonlendirme
    yalniz ilk denemede basilir, sonraki denemeler sessizdir (deneme
    satirini Dinleyici kendisi yazar)."""
    denendi = []

    def kur():
        kaynak = _mikrofon_ac(sessiz=bool(denendi))
        denendi.append(1)
        return kaynak
    return kur


def _mikrofon_yedegi_kur(ortam):
    """Ses dugumu koparsa denenecek mikrofon kurucusu ya da None.
    SES_MIKROFON_YEDEGI=0: yedek hic yok — dugum ne olursa olsun bu
    makinenin mikrofonu acilmaz (odanin sesi buluta gitmez, "kulakligim
    koptu" calinmaz). Varsayilan acik; yine de yalniz dugume bu calismada
    bir kez baglanildiysa devreye girer (Dinleyici.adim)."""
    if ortam.get("SES_MIKROFON_YEDEGI", "1") == "0":
        print("mikrofon yedegi: kapali (SES_MIKROFON_YEDEGI=0) — ses dugumu "
              "koparsa bu makinenin mikrofonuna gecilmez")
        return None
    return _yedek_mikrofon()


def _ayar_eksik(mesaj):
    """Ayar/anahtar eksik: tek satir acik mesaj + sabit cikis kodu."""
    print("baslayamadim, ayar eksik (cikis kodu %d): %s"
          % (CIKIS_AYAR_EKSIK, mesaj))
    return CIKIS_AYAR_EKSIK


def _dugum_hoparloru_kur(dugum_adresi):
    """Ses dugumunun hoparloru icin klip sunucusu + DugumHoparlor kurar.
    Kurulamazsa None doner (ses bu makinenin hoparlorunden calar)."""
    from ses import dugum_hoparlor
    try:
        sunucu = dugum_hoparlor.KlipSunucu(
            dugum_hoparlor.kendi_adresim(dugum_adresi))
    except OSError as hata:
        print("klip sunucusu acilamadi (%s) — ses bu makineden calinacak" % hata)
        return None
    return dugum_hoparlor.DugumHoparlor(sunucu.ekle, sunucu.cikar)


def _ses_secimi_kur(ortam=None):
    """Kalici konusma sesi secimi: durum klasorundeki ses_secimi.json
    (SES_TTS_SES verilmisse acilista o kazanir). Onay onbelleginin anahtari
    sese bagli oldugundan onbellek isitici (ses/onbellek_isit.py) da sesi
    BURADAN okur."""
    import os
    from ses import ses_secimi
    ortam = os.environ if ortam is None else ortam
    return ses_secimi.SesSecimi(
        durum_dosyasi=ses_secimi.durum_dosyasi(ortam), ortam=ortam)


def _ses_komutu_kur(hoparlor, cihaz_adlari=(), ortam=None):
    """Kalici ses secimi + ses komutlari ("sesini değiştir", "sesini kıs").
    Secim durum klasorundeki ses_secimi.json'dan okunur (SES_TTS_SES
    verilmisse acilista o kazanir). Bulut sesi yoksa (ELEVENLABS_API_KEY)
    ses degistirilemez, yalniz ses duzeyi komutlari calisir.
    (secim, ses_komut) doner."""
    import os
    from ses import ses_komut
    ortam = os.environ if ortam is None else ortam
    secim = _ses_secimi_kur(ortam)
    aktif = secim.aktif()
    print("konusma sesi: %s" % (aktif.takma_ad if aktif else
                                "%s (SES_TTS_SES)" % secim.kimlik()))
    return secim, ses_komut.SesKomut(
        secim, hoparlor=hoparlor, cihaz_adlari=cihaz_adlari,
        degistirilebilir=bool(ortam.get("ELEVENLABS_API_KEY")))


def _telefon_kur(ses_secimi_nesnesi, cihaz_adlari=(), ortam=None):
    """Telefon (bas-konus) turu: (kuyruk, telefon_sesi, telefon_ses_komut,
    port). SES_KONUS_PORT=0 ise hepsi None (uc acilmaz). Cevap sesi dugumun
    sohbet sesiyle AYNI (ElevenLabs, secili ses); anahtar yoksa telefona
    yalniz yazi gider. Ses duzeyi komutu telefonda dugumun hoparlorune
    dokunmaz; ses degistirme ortaktir (kalici secim)."""
    import os
    from ses import ses_komut, telefon, tts
    ortam = os.environ if ortam is None else ortam
    port = telefon.port_oku(ortam)
    if port is None:
        print("telefon ucu kapali (SES_KONUS_PORT)")
        return None, None, None, None
    anahtar = ortam.get("ELEVENLABS_API_KEY")
    telefon_sesi = (tts.sohbet_tts(anahtar, ses=ses_secimi_nesnesi.kimlik).uret
                    if anahtar else None)
    telefon_ses_komut = ses_komut.SesKomut(
        ses_secimi_nesnesi, hoparlor=None, cihaz_adlari=cihaz_adlari,
        degistirilebilir=bool(anahtar), ayarlanamiyor=telefon.SES_DUZEYI)
    return telefon.TelefonKuyrugu(), telefon_sesi, telefon_ses_komut, port


def _dinle_dongusu(d):
    """d.adim()'i dinleyici bitene kadar tekrar tekrar cagirir.

    STT/ag gibi gecici bir hata (ornegin yanlis API anahtari, gecici baglanti
    sorunu) tek bir adimi patlatirsa butun dinleyiciyi oldurmez: Turkce tek
    satir basilir ve dinlemeye devam edilir. KeyboardInterrupt (Ctrl+C)
    burada YAKALANMAZ, oldugu gibi yukari firlatilir — main() temiz cikis
    icin onu kendisi yakalar.
    """
    while True:
        try:
            devam = d.adim()
        except KeyboardInterrupt:
            raise
        except Exception as hata:
            print("bir sorun oldu, dinlemeye devam ediyorum:", hata)
            continue
        if not devam:
            return


def _sigterm_kur():
    """`kill` (SIGTERM) da Ctrl+C gibi temiz kapansin: main()'in `finally`
    blogu calisir (TV'nin sesi geri acilir, muzik modu lambalari eski
    haline dondurur). Tek atimlik: temizlik takilirsa ikinci TERM oldurur.
    Yalniz main() kurar; modul ice aktarilinca sinyal ayarina dokunulmaz."""
    def isleyici(_sinyal, _cerceve):
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, isleyici)
    except ValueError:
        pass  # ana is parcacigi degil (gomulu kullanim): sinyal kurulamaz


def _ev_araclari_kur(araclar_yurut):
    """--ev ile Claude'a ev araclarini tanitir; yurutuculeri araclar_yurut'a
    yazar. Doner: (ek_araclar, ses_ayarlayici | None) — ses_ayarlayici
    UyanincaKisici (SES_UYANINCA_KIS=1) ya da TvSusturucu (SES_TV_SUSTUR=1).

    `ev_kontrol`: ev sunucusu kapaliysa ya da cihaz yoksa hic tanitilmaz;
    sohbet onsuz da calisir. `hava_durumu`: SABIT tanim, her zaman listede
    (sunucuya sormaz; sunucu kapaliysa cagri "hata: ..." doner) — arac
    listesi oturum boyunca degismemeli."""
    import os
    from ses import ev_koprusu
    ek_araclar, tv_susturucu = [], None
    ev_araci = ev_koprusu.EvArac()
    ev_tanimi = ev_araci.tanim()
    kisma = ev_koprusu.kisma_ayari_oku(os.environ)
    if ev_tanimi:
        ek_araclar.append(ev_tanimi)
        cihazlar = ev_tanimi["input_schema"]["properties"]["cihaz"]["enum"]
        kisilacak = [c for c in ev_koprusu.KISMA_CIHAZLARI if c in cihazlar]
        if kisma is not None and kisilacak:
            # Uyaninca TV / soundbar KISILIR (sessize alinmaz); cevap
            # bitince bekleme_sn sonra geri gelir (ses/ev_koprusu.py).
            if os.environ.get("SES_TV_SUSTUR") == "1":
                print("uyari: SES_TV_SUSTUR ve SES_UYANINCA_KIS birlikte "
                      "verildi — yalniz kisma calisir")
            # Kisici sarilmamis araci kullanir: kendi ses yazmasi kullanici
            # komutu sayilmasin.
            tv_susturucu = ev_koprusu.UyanincaKisici(
                ev_araci, cihazlar=kisilacak, oran=kisma["oran"],
                bekleme_sn=kisma["bekleme_sn"])
            ev_araci = tv_susturucu.araci_sar(ev_araci)
            print("uyaninca kisma: ACIK (oran %g, bekleme %g sn; cihazlar: "
                  "%s)" % (kisma["oran"], kisma["bekleme_sn"],
                           ", ".join(kisilacak)))
        else:
            print("uyaninca kisma: kapali%s" % (
                " (soundbar/tv cihaz listesinde yok)" if kisma else ""))
            if "tv" in cihazlar and os.environ.get("SES_TV_SUSTUR") == "1":
                # Uyaninca TV sessize, oturum kapaninca geri. Varsayilan
                # KAPALI: her uyanmada sesin kesilmesi izlemeyi boluyor.
                tv_susturucu = ev_koprusu.TvSusturucu(ev_araci)
                ev_araci = tv_susturucu.araci_sar(ev_araci)
        araclar_yurut["ev_kontrol"] = ev_araci
        print("ev araci Claude'a tanitildi: %s" % ", ".join(cihazlar))
    else:
        print("ev sunucusu kapali ya da cihaz yok — Claude ev araci "
              "olmadan calisacak (once: python -m ev.sunucu)")
        print("uyaninca kisma: kapali%s" % (
            " (ev sunucusu yok)" if kisma else ""))
    hava_araci = ev_koprusu.HavaArac()
    ek_araclar.append(hava_araci.tanim())
    araclar_yurut["hava_durumu"] = hava_araci
    return ek_araclar, tv_susturucu


def secenekleri_oku(argv):
    """Komut satiri. --help kullanimi yazip 0, bilinmeyen secenek ya da
    gecersiz deger 2 ile cikar (SystemExit) — ikisi de mikrofona, ses
    dugumune, ev sunucusuna ve buluta DOKUNMADAN, her seyden once."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m ses.dinleyici",
        description="Dinleyici: mikrofon ya da ses dugumu -> yazi -> ses "
                    "komutu / ev komutu / sohbet -> sesli cevap.",
        epilog="Ortam degiskenleri (SES_STT, SES_TTS, ELEVENLABS_API_KEY, "
               "ANTHROPIC_API_KEY, ...) ve kurulum: yazilim/README.md ve "
               "skills/setting-up-voice.")
    ayirici.add_argument(
        "--kaynak", choices=("ag", "mikrofon"), default="mikrofon",
        help="ag: ses dugumu (ses-dugumu/cihaz.json); mikrofon: bu "
             "makinenin mikrofonu (varsayilan)")
    ayirici.add_argument("--sohbet", action="store_true",
                         help="sohbet katmani (Claude) acik")
    ayirici.add_argument("--ev", action="store_true",
                         help="ev komutlari, muzik modu ve Claude'un ev "
                              "araclari acik (ev sunucusu gerekir)")
    return ayirici.parse_args(argv)


def main(argv=None):
    """Dinleyiciyi kosturur; surecin cikis kodunu dondurur (bkz. CIKIS_*).
    argv verilmezse sys.argv[1:]; --help 0, kullanim hatasi 2 dondurur."""
    try:
        secenek = secenekleri_oku(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    # On denetim: motor secimi / bulut anahtari ses dugumune baglanmadan ve ev
    # sunucusuna sormadan ONCE dogrulanir. Yoksa anahtarsiz bir makine her
    # yeniden denemede tek dinleyicili dugumu kapip sonra cikardi.
    from ses import stt, tts
    try:
        stt.secimi_denetle()
        tts.secimi_denetle()
    except AyarEksik as hata:
        return _ayar_eksik(str(hata))

    # Kaynak karari BIR kez verilir: soz kesme ve ag kopmasi dususu de bunu
    # kullanir. Bu makinenin mikrofonunda yanki iptali olmadigi icin soz
    # kesme orada ACILMAMALI: asistan kendi TTS sesini duyup her cevabinda
    # kendini keser. (Yanlis yazilmis --kaynak degeri ayristiricida kullanim
    # hatasidir; sessizce mikrofona dusulmez.)
    ag_kaynagi_mi = secenek.kaynak == "ag"
    hoparlor = None  # ses dugumunun kendi hoparloru (yalniz --kaynak ag)
    if ag_kaynagi_mi:
        from ses import ag_kaynak
        # Ayar dosyasi baglanmadan ONCE dogrulanir; icerigi (anahtar) kayda
        # yazilmaz, yalniz neyin eksik oldugu.
        try:
            ayar = ag_kaynak.ayar_yukle()
        except FileNotFoundError:
            return _ayar_eksik(
                "cihaz.json yok — once ses dugumunu kur (bkz. "
                "yazilim/README.md 'Ses dugumu' ya da "
                "skills/setting-up-voice)")
        except OSError as hata:
            # Dosya var ama okunamiyor (izin/sahiplik): icerik degil neden.
            return _ayar_eksik("cihaz.json okunamadi (%s)" % hata.strerror)
        except ValueError:
            return _ayar_eksik("cihaz.json okunamadi (gecerli JSON degil)")
        eksik_alanlar = [alan for alan in ("adres", "port", "anahtar")
                         if not isinstance(ayar, dict) or alan not in ayar]
        if eksik_alanlar:
            return _ayar_eksik("cihaz.json'da eksik alan: %s"
                               % ", ".join(eksik_alanlar))
        hoparlor = _dugum_hoparloru_kur(ayar["adres"])
        # Varsayilan: dugumun kendi uyandirma sozcugu ("Okay Nabu") —
        # bostayken ses akmaz, buluta yalniz komut gider. SES_UYANDIRMA=
        # metin: dugum surekli dinler, uyandirma yazidan ("Haaland") aranir.
        import os
        cihaz_uyandirma = os.environ.get("SES_UYANDIRMA", "cihaz") != "metin"
        kaynak = ag_kaynak.ag_kaynak_kur(ayar, hoparlor=hoparlor,
                                         cihaz_uyandirma=cihaz_uyandirma)
    else:
        kaynak = _mikrofon_ac()
    if kaynak is None:
        return _ayar_eksik("mikrofon acilamadi (yukaridaki satira bak)")

    # Ev cihaz adlari bir kez sorulur: STT ipucu + ses komutu cakisma kurali.
    ev_cihaz_adlari = ()
    if secenek.ev:
        from ses import ev_koprusu as ev_kopru_modulu
        ev_cihaz_adlari = tuple(ev_kopru_modulu.cihaz_adlari())
    # Konusma sesi: sesle degistirilebilir, kalici (ses/ses_secimi.py). Uc
    # TTS motoru da (sohbet, hazir cumleler, onaylar) sesi buradan okur.
    ses_secimi_nesnesi, ses_komut_nesnesi = _ses_komutu_kur(
        hoparlor, ev_cihaz_adlari)
    ses_kimligi = ses_secimi_nesnesi.kimlik

    sohbet_katmani = None
    tv_susturucu = None
    kisici = None   # uyaninca kisma (ses/ev_koprusu.UyanincaKisici)
    vad_nesnesi = None
    kesme_acik = False
    yedek_kur = None
    dusme_bildir = None
    sayac_nesnesi = None
    sinir_bildir = None
    if secenek.sohbet:
        import os
        from ses import vad as vad_modulu
        from sohbet import beyin, sayac as sayac_modulu, sesler, yurutucu
        anahtar = os.environ.get("ELEVENLABS_API_KEY")
        if anahtar:
            # Bulut sesi uretilemezse (kota, ag) cumle yerel sesle soylenir.
            calici = tts.KesilebilirCalici(
                tts.sohbet_tts(anahtar, ses=ses_kimligi).uret,
                yedek=tts.SayTts().soyle,
                **({"baslatici": hoparlor.baslat} if hoparlor else {}))
            hazir_tts = tts.onbellekli_bulut(
                anahtar, calici=hoparlor.cal if hoparlor else None,
                ses=ses_kimligi)
        else:
            # ElevenLabs yok -> yerel TTS'e dusus (zorunlu yol degil, yedek).
            # YerelCalici KesilebilirCalici sozlesmesine uyar ama kesemez:
            # sohbet sirali akar (kesme_acik zaten kapali kalacak).
            print("ELEVENLABS_API_KEY yok — yerel TTS'e dusuluyor, soz kesme kapali")
            yerel = tts.SayTts()

            class YerelCalici:
                def __init__(self):
                    self.soylenenler = []

                def tur_baslat(self):
                    self.soylenenler = []

                def soyle(self, cumle):
                    yerel.soyle(cumle)  # senkron calar
                    self.soylenenler.append(cumle)

                def kes(self):
                    pass

                def mesgul(self):
                    return False

                def bekle(self):
                    pass

            calici = YerelCalici()
            hazir_tts = yerel
        calar = sesler.SesCalar(hazir_tts)
        from sohbet import hafiza as hafiza_modulu
        araclar_yurut = {
            "hafizaya_not": lambda girdi: (
                hafiza_modulu.hafiza_not_ekle(girdi.get("metin", "")) and "not alindi"),
        }
        # Ev araclari (--ev): `ev_kontrol` (cihazlar) + `hava_durumu`.
        ek_araclar = []
        if secenek.ev:
            from ses import ev_koprusu
            ek_araclar, tv_susturucu = _ev_araclari_kur(araclar_yurut)
            if isinstance(tv_susturucu, ev_koprusu.UyanincaKisici):
                kisici, tv_susturucu = tv_susturucu, None
        beyin_nesnesi = beyin.Beyin(araclar_yurut=araclar_yurut,
                                    ek_araclar=ek_araclar)
        sohbet_katmani = yurutucu.SohbetYurutucu(
            beyin_nesnesi, calici,
            selam_ver=lambda: calar.cal("selam"),
            hata_ver=lambda: calar.cal("yorgun"))
        try:
            vad_nesnesi = vad_modulu.vad_kur()
        except RuntimeError as hata:
            print(hata)
            print("VAD'siz devam: enerji esigi kullanilacak, soz kesme kapali")
        # Soz kesme yalniz ses dugumu kaynaginda (XMOS yanki iptali), VAD ve
        # kesilebilir (bulut) calici varken acilir.
        # Varsayilan KAPALI: canli denemede dugum kendi hoparlorunden cikan
        # sesi tam ayiklayamadi (cumle mikrofona geri dondu); kanitlanana
        # kadar yalniz SES_SOZ_KESME=1 ile acilir.
        kesme_acik = (ag_kaynagi_mi and vad_nesnesi is not None
                      and anahtar is not None
                      and os.environ.get("SES_SOZ_KESME") == "1")
        # Ag kopmasi dususu soz kesmeden BAGIMSIZ: ses dugumundeysek, VAD ya da
        # bulut TTS olmasa bile CALISMIS dugum koptugunda bu makinenin
        # mikrofonuna gecebilmeliyiz (yoksa olu bir dugumun basinda susup
        # kaliriz). Hic baglanilamayan dugumde gecilmez (Dinleyici.adim);
        # SES_MIKROFON_YEDEGI=0 yedegi tamamen kapatir.
        if ag_kaynagi_mi:
            yedek_kur = _mikrofon_yedegi_kur(os.environ)
            dusme_bildir = lambda: calar.cal("dusme")
        try:
            gunluk_sinir = int(os.environ.get("SOHBET_GUNLUK_SINIR",
                                              sayac_modulu.VARSAYILAN_SINIR))
        except ValueError:
            gunluk_sinir = sayac_modulu.VARSAYILAN_SINIR
        sayac_nesnesi = sayac_modulu.GunlukSayac(sinir=gunluk_sinir)
        sinir_bildir = lambda: calar.cal("sinir")

    # Ev katmani opsiyonel: --ev verilmezse dinleyici bugunku gibi calisir.
    ev_komut_nesnesi = None
    if secenek.ev:
        from ses import ev_koprusu
        ev_komut_nesnesi = ev_koprusu.EvKomut()
        if tv_susturucu is not None:
            ev_komut_nesnesi = tv_susturucu.komutu_sar(ev_komut_nesnesi)
        if kisici is not None:
            ev_komut_nesnesi = kisici.komutu_sar(ev_komut_nesnesi)
        print("ev katmani acik (%s)" % ev_koprusu.VARSAYILAN_TABAN)

    # Muzik modu (--ev ile): "müzik modunu aç" deyince lambalar muzige uyar.
    # Ses yerelde cozumlenir; mod acikken STT/sohbet calismaz. MUZIK_MODU=0
    # ile kapatilir. Kurulamazsa dinleyici onsuz devam eder.
    muzik_modu_nesnesi = None
    if secenek.ev:
        import os
        if os.environ.get("MUZIK_MODU", "1") != "0":
            try:
                from ses import muzik_modu
                muzik_modu_nesnesi, _ = muzik_modu.kur()
                print("muzik modu hazir (\"müzik modunu aç\")")
            except Exception as hata:
                print("muzik modu kurulamadi, onsuz devam:", hata)

    # Cihaz uyandirmasinda "Haaland" yazidan aranmiyor: anahtar terim verilirse
    # STT belirsiz kisa sesleri "Haaland" diye yaziyor (canli testte goruldu).
    cihaz_modu = getattr(kaynak, "cihaz_uyandirma", False)
    # Gurultuye dayaniklilik (yalniz cihaz uyandirmasi turunda etkili):
    # arka plan her turda OLCULUR ve kayda yazilir; esikler yalniz
    # SES_UYARLAMALI_ESIK=1 ise uyarlanir (varsayilan kapali: gercek seste
    # dogrulanmadi, bkz. ses/gurultu.py).
    from ses import gurultu as gurultu_modulu
    gurultu_esigi = gurultu_modulu.ortamdan_kur() if cihaz_modu else None
    if gurultu_esigi is not None:
        print("arka plana uyarlanan esik: %s" % (
            "ACIK" if gurultu_esigi.etkin
            else "kapali, yalniz olcum (acmak icin SES_UYARLAMALI_ESIK=1)"))
    # Soz olmayan dokumler (STT uydurmasi, dolgu, uyandirma tekrari) Claude'a
    # gitmesin. SES_DOKUM_SUZGECI=0 ile kapatilir.
    import os
    dokum_suzgeci = None
    if cihaz_modu and os.environ.get("SES_DOKUM_SUZGECI", "1") != "0":
        from ses import dokum_suzgeci as dokum_suzgeci_modulu
        dokum_suzgeci = dokum_suzgeci_modulu.neden
    # Motor kurulurken cikan ayar eksigi (on denetimin goremedigi: yerel STT
    # paketi kurulu degil) de tek satir + sabit cikis kodu. Yalniz AyarEksik:
    # gecici arizalar (ag, model indirme) eskisi gibi traceback + kod 1 ile
    # cikar, denetleyici yeniden baslatabilir.
    try:
        if cihaz_modu:
            # "Iris", "sol ışık"... (--ev yoksa bos) + komut sozcukleri
            stt_nesnesi = stt.stt_kur(
                anahtar_terimler=stt.komut_terimleriyle(ev_cihaz_adlari))
        else:
            stt_nesnesi = stt.stt_kur()
        onay_tts = tts.tts_kur(calici=hoparlor.cal if hoparlor else None,
                               ses=ses_kimligi)
    except AyarEksik as hata:
        return _ayar_eksik(str(hata))
    # Telefon / Mac uygulamasindan bas-konus (ev sunucusu POST /konus ->
    # 127.0.0.1:8759): ayni sira, ayni oturum; cevap telefona doner.
    telefon_kuyrugu, telefon_sesi, telefon_ses_komut, konus_portu = (
        _telefon_kur(ses_secimi_nesnesi, ev_cihaz_adlari))
    # Sureli tur kaydi (ses/tur_kayit.py): KAPALI gelir; yalniz
    # SES_TUR_KAYIT=1 + gelecekte bir SES_TUR_KAYIT_BITIS ile ve yalniz ses
    # dugumu kaynaginda acilir; uyanma -> tur kapanisi arasini kaydeder.
    from ses import tur_kayit
    tur_kaydi = tur_kayit.kur(
        kaynak, kisma_durumu=kisici.durum if kisici is not None else None)
    # SES_EFENDIM=0: dugum uyandiktan sonra susulursa ya da duyulan cumle
    # "bana soylenmedi" sayilirsa "Efendim?" SOYLENMEZ, dinleme sessizce surer.
    efendim_sesli = os.environ.get("SES_EFENDIM") != "0"
    if cihaz_modu:
        print("\"Efendim?\": %s" % ("sesli" if efendim_sesli
                                    else "sessiz (SES_EFENDIM=0)"))
        print("konusmaci secimi (STT): %s" % (
            "ACIK" if getattr(stt_nesnesi, "konusmaci_secimi", False)
            else "kapali (acmak icin SES_STT_KONUSMACI=1)"))
    # Erken deneme (SES_ERKEN_DENEME=1; kodda varsayilan KAPALI): cumle
    # sonunu beklemeden ev komutunu yakalar (TV / yayin cumlenin bitmesini
    # engellerken ise yarar; TV'ye bakmaz). Bulut STT
    # (sozcuk zamani) ve ev katmani (--ev: kuru kosu sorusu) ister.
    ev_eslesir = None
    if cihaz_modu:
        if os.environ.get("SES_ERKEN_DENEME") != "1":
            print("erken deneme: kapali (acmak icin SES_ERKEN_DENEME=1)")
        elif not hasattr(stt_nesnesi, "cozumle_ayrintili"):
            print("erken deneme: kapali (STT sozcuk zamani vermiyor: "
                  "yerel STT)")
        elif ev_komut_nesnesi is None:
            print("erken deneme: kapali (ev katmani yok: --ev)")
        else:
            from ses import ev_koprusu
            ev_eslesir = ev_koprusu.EvEslesir()
            print("erken deneme: ACIK (anlar %s sn, bosluk %.1f sn)" % (
                "/".join("%.1f" % an for an in ERKEN_DENEME_ANLARI),
                ERKEN_BOSLUK_SN))
    d = Dinleyici(kaynak, stt_nesnesi,
                  tts=onay_tts,
                  sohbet=sohbet_katmani, vad=vad_nesnesi,
                  kesme_acik=kesme_acik, sayac=sayac_nesnesi,
                  sinir_bildir=sinir_bildir,
                  yedek_kaynak_kur=yedek_kur, dusme_bildir=dusme_bildir,
                  ev_komut=ev_komut_nesnesi,
                  oturum_acilinca=tv_susturucu.sustur if tv_susturucu else None,
                  oturum_kapaninca=(tv_susturucu.geri_ac if tv_susturucu
                                    else kisici.geri_al if kisici else None),
                  muzik=muzik_modu_nesnesi, ses_komut=ses_komut_nesnesi,
                  gurultu=gurultu_esigi, dokum_suzgeci=dokum_suzgeci,
                  telefon=telefon_kuyrugu, telefon_sesi=telefon_sesi,
                  telefon_ses_komut=telefon_ses_komut,
                  tur_izleyicileri=[i for i in (kisici, tur_kaydi)
                                    if i is not None],
                  efendim_sesli=efendim_sesli,
                  erken_deneme=ev_eslesir is not None, ev_eslesir=ev_eslesir)
    telefon_ucu = None
    if telefon_kuyrugu is not None:
        from ses import telefon
        # YALNIZ 127.0.0.1; kapi doluysa dinleyici telefonsuz devam eder.
        telefon_ucu = telefon.sunucu_baslat(telefon_kuyrugu, konus_portu,
                                            mesgul_mu=d.telefon_mesgul_mu)
    print("dinliyorum... (Ctrl+C ile cik)")
    _sigterm_kur()
    try:
        _dinle_dongusu(d)
    except KeyboardInterrupt:
        print("\ngorusuruz")
    finally:
        # SIGTERM (guncelle.sh, systemctl) de buraya gelir (_sigterm_kur).
        # Her adim ayri korunur: biri patlarsa digerleri yine calisir.
        # Kisilan ses ILK istenir (arka planda; muzik modunun beklemesini
        # beklemez); toplam bekleme birimin TimeoutStopSec=30'u icinde.
        if kisici is not None:
            _guvenle(kisici.geri_al)
        if telefon_ucu is not None:
            _guvenle(telefon_ucu.kapat)
        if muzik_modu_nesnesi is not None:
            # Mod acikken kapatildiysak lambalar eski haline donsun.
            _guvenle(lambda: muzik_modu_nesnesi.kapat("dinleyici kapanıyor"))
            _guvenle(lambda: muzik_modu_nesnesi.bekle(7.0))
        if tv_susturucu is not None:
            # Oturum ortasinda kapatildiysa TV sessizde kalmasin.
            _guvenle(tv_susturucu.geri_ac)
            _guvenle(tv_susturucu.bekle)
        if kisici is not None:
            _guvenle(kisici.bekle)
        if tur_kaydi is not None:
            _guvenle(lambda: tur_kaydi.kapat(5.0))
    return 0


def _guvenle(islev):
    """Kapanis adimi: hatasi tek satir, sonraki adimlar yine calisir."""
    try:
        islev()
    except Exception as hata:
        print("kapanirken sorun (devam ediyorum):", hata)


if __name__ == "__main__":
    sys.exit(main())
