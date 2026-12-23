"""Metin -> ses (TTS). Iki motor:

- yerel: macOS `say -v Yelda` (kurulumsuz, RAM'siz, aninda; robotik ama bedava);
  Linux'ta kuruluysa `espeak-ng -v tr` (zorunlu degil: yoksa YerelSesYok)
- bulut: ElevenLabs (dogal Turkce) + mp3 onbellegi: ayni cumle ikinci
  kez soylenirken diskten calinir — gecikme ve ucret yalniz ilk seferde

Strateji: onay cumleleri yerel, sohbet cevaplari bulut.
"""
import hashlib
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from ses.hatalar import AyarEksik, GecersizAyar


class Tts:
    def soyle(self, metin):
        raise NotImplementedError


class YerelSesYok(RuntimeError):
    """Bu makinede yerel konusma komutu yok (macOS `say` / Linux `espeak-ng`)."""


def _yerel_ses_komutu(ses_adi):
    """Yerel TTS komutunun basi; metin sona eklenir. Komut her cumlede
    yeniden aranir (sonradan kurulursa yeniden baslatmak gerekmez)."""
    if sys.platform == "darwin":
        return ["say", "-v", ses_adi]
    if shutil.which("espeak-ng"):
        return ["espeak-ng", "-v", "tr"]
    raise YerelSesYok("yerel ses komutu yok (istege bagli: espeak-ng kurulursa "
                      "yedek ses calisir)")


class SayTts(Tts):
    """Yerel ses: macOS'ta `say`, Linux'ta (kuruluysa) `espeak-ng`. Zorunlu
    yol degil; komut yoksa soyle() YerelSesYok atar, cagiran cumleyi atlar."""

    def __init__(self, ses_adi="Yelda", calistirici=None):
        self._ses_adi = ses_adi
        self._calistir = calistirici or (lambda komut: subprocess.run(komut, check=True))

    def soyle(self, metin):
        self._calistir(_yerel_ses_komutu(self._ses_adi) + [metin])


def _requests_gonderici(url, headers, json):
    import requests
    yanit = requests.post(url, headers=headers, json=json, timeout=30)
    yanit.raise_for_status()
    return yanit.content


def _afplay_calistir(komut):
    subprocess.run(komut, check=True)


def _afplay_calici(mp3_verisi, calistirici=None):
    calistir = calistirici or _afplay_calistir
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3_verisi)
        yol = f.name
    try:
        calistir(_calma_komutu() + [yol])  # macOS: afplay, Linux: mpg123 -q
    finally:
        if os.path.exists(yol):
            os.unlink(yol)


# Varsayilanlar. Ortam degiskeniyle gecici olarak degistirilebilir (deneme
# icin); kalici secim burada sabit olarak tutulur.
#   SES_TTS_SES          -> ses kimligi (ElevenLabs voice_id)
#   SES_TTS_MODEL        -> onay cumlelerinin modeli (onbelleklenir, kalite once)
#   SES_TTS_SOHBET_MODEL -> sohbet cevaplarinin modeli (dusuk gecikme once)
# "TR Ahmet - sakin derin" — ElevenLabs'in herkese acik ses kutuphanesinden,
# ana dili Turkce erkek ses. Kutuphane sesi: ucretsiz planda API'den
# calismayabilir; o durumda hazir ses "Rachel" 21m00Tcm4TlvDq8ikWAM ya da
# ses/sesler.json'daki baska bir ses (SES_TTS_SES, ya da sesle "sesini degistir").
VARSAYILAN_SES_ID = "ZsYcqahfiS2dy4J6XYC5"
# eleven_v4_turbo: dort model yan yana dinlenip secildi;
# olcum ~0,85 sn/cumle (flash ~0,55 sn). Onaylar da ayni modelde: ses ayni tinida kalsin.
ONAY_MODEL_ID = "eleven_v4_turbo"
SOHBET_MODEL_ID = "eleven_v4_turbo"


class ElevenLabsTts(Tts):
    """ses_id: ses kimligi (metin) ya da onu donduren islev. Islev verilirse
    (ses/ses_secimi.SesSecimi.kimlik) ses HER cumlede yeniden okunur: sesle
    "sesini değiştir" denince calisan motor yeni sese gecer. Islev verilince
    SES_TTS_SES'e burada bakilmaz (onceligi SesSecimi uygular)."""

    def __init__(self, api_anahtari, ses_id=None,
                 gonderici=None, calici=None,
                 model_id=None):
        self._anahtar = api_anahtari
        secim = ses_id or os.environ.get("SES_TTS_SES") or VARSAYILAN_SES_ID
        self._ses_kaynagi = secim if callable(secim) else (lambda: secim)
        self._model_id = (model_id or os.environ.get("SES_TTS_MODEL")
                          or ONAY_MODEL_ID)
        self._gonder = gonderici or _requests_gonderici
        self._cal = calici or _afplay_calici

    @property
    def _ses_id(self):
        return self._ses_kaynagi()

    @property
    def etiket(self):
        """Ses + model: onbellek anahtarina girer (ses degisince eski mp3 calmasin)."""
        return self._ses_id + "|" + self._model_id

    def anlik(self):
        """(uretici, etiket) cifti — ikisi de sesin AYNI okumasina bagli.
        Onbellek anahtari ile uretilen mp3 baska seslere ait olamaz (ses,
        ikisinin arasinda baska bir is parcacigindan degisse bile)."""
        ses = self._ses_id
        return (lambda metin: self.uret(metin, ses_id=ses),
                ses + "|" + self._model_id)

    def uret(self, metin, ses_id=None):
        """Metni bulutta seslendirir, mp3 baytlarini dondurur (calmaz)."""
        return self._gonder(
            "https://api.elevenlabs.io/v1/text-to-speech/"
            + (ses_id or self._ses_id),
            headers={"xi-api-key": self._anahtar},
            json={"text": metin, "model_id": self._model_id},
        )

    def soyle(self, metin):
        self._cal(self.uret(metin))


class OnbellekliTts(Tts):
    """Sabit cumleler (onaylar) icin mp3 onbellegi.

    Ilk soyleyiste bulut ureticiyle mp3 uretilir ve diske yazilir; sonraki
    soyleyisler dosyadan calar — gecikme ve API ucreti yalniz ilk seferde.
    Dosya adi metnin ozetinden (sha1) turetilir: Turkce karakter/valid-ad
    derdi olmadan her metne tekil dosya. etiket (ses + model) verilirse
    ozete katilir: ses ya da model degisince cumle yeniden uretilir, eski
    sesle kaydedilmis mp3 calinmaz. etiket bir islev de olabilir (her
    soyleyiste okunur). anlik verilirse (-> (uretici, etiket)) her soyleyiste
    cagrilir ve ikisinin yerine gecer: calisirken ses degisen motorlar icin
    (bkz. ElevenLabsTts.anlik) — onbellek ses basina ayrisir.
    """

    def __init__(self, uretici, klasor, calici=None, etiket="", anlik=None):
        self._uret = uretici
        self._klasor = Path(klasor)
        self._cal = calici or _afplay_calici
        self._etiket = etiket
        self._anlik = anlik

    def _anahtar(self, metin):
        """(uretici, dosya): soyle ve isit AYNI anahtari kullanir. Ses bir
        kez okunur (anlik): dosya adi ile uretilen mp3 ayni sese aittir."""
        if self._anlik is not None:
            uret, etiket = self._anlik()
        else:
            uret = self._uret
            etiket = self._etiket() if callable(self._etiket) else self._etiket
        ozetlenecek = (etiket + "\n" + metin) if etiket else metin
        dosya = self._klasor / (
            hashlib.sha1(ozetlenecek.encode("utf-8")).hexdigest() + ".mp3")
        return uret, dosya

    def _yaz(self, dosya, mp3):
        """Atomik: ayni klasorde gecici dosya + os.replace. Baska bir surec
        (isitici / servis) yarim yazilmis mp3'u okuyup calmasin."""
        self._klasor.mkdir(parents=True, exist_ok=True)
        fd, gecici = tempfile.mkstemp(dir=self._klasor, suffix=".gecici")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(mp3)
            os.replace(gecici, dosya)
        except BaseException:
            if os.path.exists(gecici):
                os.unlink(gecici)
            raise

    def soyle(self, metin):
        uret, dosya = self._anahtar(metin)
        if dosya.exists():
            mp3 = dosya.read_bytes()
        else:
            mp3 = uret(metin)
            self._yaz(dosya, mp3)
        self._cal(mp3)

    def isit(self, metin):
        """Cumleyi CALMADAN onbellege yazar (ilk soyleyiste TTS beklenmesin).
        Dosya varsa buluta gidilmez. (dosya, yeni_uretildi_mi) doner; bos
        mp3 gelirse yazilmaz (ValueError)."""
        uret, dosya = self._anahtar(metin)
        if dosya.exists():
            return dosya, False
        mp3 = uret(metin)
        if not mp3:
            raise ValueError("bos ses geldi, onbellege yazilmadi")
        self._yaz(dosya, mp3)
        return dosya, True


# Onay mp3'lerinin kalici yeri (gitignore'da; icerik anahtardan uretilir).
ONBELLEK_KLASORU = Path(__file__).resolve().parent / "onay_onbellek"


def onbellekli_bulut(api_anahtari, klasor=None, gonderici=None, calici=None,
                     ses=None):
    """Onay cumleleri icin: ElevenLabs + ses/model etiketli mp3 onbellegi.
    ses: ses kimligi ya da onu donduren islev (canli ses degisimi)."""
    motor = ElevenLabsTts(api_anahtari, ses_id=ses, gonderici=gonderici)
    return OnbellekliTts(motor.uret, klasor or ONBELLEK_KLASORU,
                         calici=calici, anlik=motor.anlik)


def sohbet_tts(api_anahtari, gonderici=None, ses=None):
    """Sohbet cevaplari icin: ayni ses, dusuk gecikmeli model."""
    return ElevenLabsTts(
        api_anahtari, ses_id=ses, gonderici=gonderici,
        model_id=os.environ.get("SES_TTS_SOHBET_MODEL") or SOHBET_MODEL_ID)


# --- Sohbet katmani: cumle cumle sentez + kesilebilir calma -----------------

_CUMLE_SONLARI = ".!?…:"


class CumleAyirici:
    """Akan metinden (Claude streaming) tamamlanan cumleleri cikarir.

    Cumle siniri: noktalama + ardindan bosluk. "3.14" gibi ondaliklar
    bolunmez cunku noktadan sonra bosluk yoktur.
    """

    def __init__(self):
        self._tampon = ""

    def besle(self, parca):
        self._tampon += parca
        cumleler = []
        bas = 0
        for i in range(len(self._tampon) - 1):
            if self._tampon[i] in _CUMLE_SONLARI and self._tampon[i + 1].isspace():
                cumle = self._tampon[bas:i + 1].strip()
                if cumle:
                    cumleler.append(cumle)
                bas = i + 1
        self._tampon = self._tampon[bas:]
        return cumleler

    def bitir(self):
        kalan = self._tampon.strip()
        self._tampon = ""
        return [kalan] if kalan else []


def _calma_komutu():
    # macOS: afplay (kurulumsuz). Linux/RPi: mpg123 (zorunlu yol degil, yedek).
    return ["afplay"] if sys.platform == "darwin" else ["mpg123", "-q"]


def _surec_baslat(mp3_verisi):
    f = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
    f.write(mp3_verisi)
    f.close()
    try:
        surec = subprocess.Popen(_calma_komutu() + [f.name])
    except Exception:
        os.unlink(f.name)  # calma komutu yok/baslamadi: gecici dosya kalmasin
        raise
    surec.gecici_dosya = f.name
    return surec


class KesilebilirCalici:
    """Cumleleri arka plan thread'inde sirayla sentezleyip calar.

    kes() ani susturur: calan surec terminate edilir, kuyruktaki soylenmemis
    cumleler ve uretim atlanir. soylenenler bu turda BASTAN SONA calinmis
    cumleleri tutar — soz kesmede gecmise yalniz bunlar yazilir (yarim kalan
    cumle sayilmaz; cumle bazinda yaklasiklik bilincli).

    Calma arizasi (baslatici ya da bekleme hata atti: calma komutu kurulu
    degil, ses dugumu calmayi baslatamadi) isciyi OLDURMEZ: kayda tek satir
    yazilir, o cumle atlanir, sonraki cumle denenir. Ust uste
    CALMA_HATA_UYARI_ESIGI cumle calinamazsa kayda acik bir uyari duser.

    uretici: metin -> mp3 bytes. baslatici: mp3 -> Popen benzeri nesne
    (poll/terminate/wait). Testler ikisini de sahteler.

    yedek: metin -> None (kendisi calar, senkron). Uretim patlarsa (ag yok,
    kota bitti, anahtar reddedildi) cumle sessizce yutulmasin diye yedek
    sesle soylenir. Yedek kesilemez; bu yalniz ariza yoludur.
    """

    CALMA_HATA_UYARI_ESIGI = 3

    def __init__(self, uretici, baslatici=_surec_baslat, yedek=None):
        self._uret = uretici
        self._baslat = baslatici
        self._yedek = yedek
        self._kuyruk = queue.Queue()
        self._iptal = threading.Event()
        self._kilit = threading.Lock()
        self._surec = None
        self._is = None
        self._ust_uste_calma_hatasi = 0
        self.soylenenler = []

    def tur_baslat(self):
        # Onceki turdan calan ses varsa once sustur: yoksa yarim kalan eski
        # cumle yeni turun soylenenler listesine yazilir.
        self.kes()
        self.bekle()
        self._iptal.clear()
        self.soylenenler = []

    def soyle(self, cumle):
        # put + isci kararinin ikisi de _kilit altinda: isci "kuyruk bos, cikiyorum"
        # dedigi anda araya giren bir soyle() cumleyi oksuz birakmasin.
        with self._kilit:
            self._kuyruk.put(cumle)
            if self._is is None:
                self._is = threading.Thread(target=self._calistir, daemon=True)
                self._is.start()

    def _calistir(self):
        while True:
            try:
                cumle = self._kuyruk.get_nowait()
            except queue.Empty:
                with self._kilit:
                    # kilit altinda son bir bakis: bu arada soyle() gelmis olabilir
                    if self._kuyruk.empty():
                        self._is = None
                        return
                continue
            if self._iptal.is_set():
                continue  # kes() sonrasi kuyruk bosaltilir, calinmaz
            try:
                mp3 = self._uret(cumle)
            except Exception as hata:
                print("tts uretilemedi:", hata)
                self._yedekle_soyle(cumle)
                continue
            if self._iptal.is_set():
                continue
            try:
                self._cal(cumle, mp3)
            except Exception as hata:
                # Isci olurse soyle() yeni isci acmaz: kalici sessizlik olurdu.
                self._calma_hatasi(hata)
            else:
                self._ust_uste_calma_hatasi = 0

    def _cal(self, cumle, mp3):
        with self._kilit:
            surec = self._baslat(mp3)
            self._surec = surec
            # Bu cumlenin ait oldugu turun listesi: arada tur_baslat()
            # olursa gec gelen kayit eski listeye gider, yeniyi kirletmez.
            turun_listesi = self.soylenenler
        try:
            surec.wait()
        finally:
            dosya = getattr(surec, "gecici_dosya", None)
            if dosya and os.path.exists(dosya):
                os.unlink(dosya)
        if not self._iptal.is_set():
            turun_listesi.append(cumle)

    def _calma_hatasi(self, hata):
        self._ust_uste_calma_hatasi += 1
        print("ses calinamadi, cumle atlandi:", hata)
        if self._ust_uste_calma_hatasi == self.CALMA_HATA_UYARI_ESIGI:
            print("UYARI: ust uste %d cumle calinamadi — cevaplar DUYULMUYOR. "
                  "Calma komutu (%s) kurulu mu, ses dugumu bagli mi?"
                  % (self._ust_uste_calma_hatasi, _calma_komutu()[0]))

    def _yedekle_soyle(self, cumle):
        if self._yedek is None or self._iptal.is_set():
            return
        turun_listesi = self.soylenenler
        try:
            self._yedek(cumle)
        except Exception as hata:
            print("yedek ses de calinamadi:", hata)
            return
        if not self._iptal.is_set():
            turun_listesi.append(cumle)

    def kes(self):
        self._iptal.set()
        with self._kilit:
            if self._surec is not None and self._surec.poll() is None:
                self._surec.terminate()

    def mesgul(self):
        with self._kilit:
            calisiyor = self._is is not None and self._is.is_alive()
        return calisiyor or not self._kuyruk.empty()

    def bekle(self):
        # Referansi kilit altinda al: isci kendini _is = None yapabilir.
        with self._kilit:
            calisan = self._is
        if calisan is not None:
            calisan.join(timeout=10)


def secimi_denetle(secim=None, ortam=None):
    """TTS motor secimi + gereken anahtar; motor KURULMAZ. Gecerli secimi
    dondurur, degilse AyarEksik / GecersizAyar atar (bkz. stt.secimi_denetle)."""
    ortam = os.environ if ortam is None else ortam
    secim = secim or ortam.get("SES_TTS", "yerel")
    if secim == "bulut" and not ortam.get("ELEVENLABS_API_KEY"):
        raise AyarEksik("bulut TTS icin ELEVENLABS_API_KEY gerekli")
    if secim not in ("yerel", "bulut"):
        raise GecersizAyar("SES_TTS 'yerel' ya da 'bulut' olmali: " + secim)
    return secim


def tts_kur(secim=None, calici=None, ses=None):
    """calici (mp3 -> None): bulut sesinin nereden calinacagi; verilmezse bu
    makinenin hoparloru. Yerel ses (say) her zaman bu makineden calar.
    ses: bulut sesinin kimligi ya da onu donduren islev (ses_secimi)."""
    secim = secimi_denetle(secim)
    if secim == "yerel":
        return SayTts()
    return onbellekli_bulut(os.environ["ELEVENLABS_API_KEY"], calici=calici,
                            ses=ses)
