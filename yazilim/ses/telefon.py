"""Telefon (bas-konus) turu: telefondan / Mac uygulamasindan gelen tek bir
sozu, ses dugumundeki "Okay Nabu" cumlesiyle AYNI yoldan isler; cevap ses
dugumunden degil telefondan calar.

Akis: uygulama -> ev sunucusu POST /konus (erisim + WAV denetimi, ev/konus.py)
-> bu modulun loopback ucu (YALNIZ 127.0.0.1:SES_KONUS_PORT, vars. 8759;
8758 muzik kumandasinindir, ses/muzik_modu.py)
-> TelefonKuyrugu -> dinleyicinin ANA DONGUSU (Dinleyici.adim basinda,
Dinleyici.telefon_turu) -> yanit.

Neden ana dongu: Dinleyici ve sohbet yurutucusu kilitsizdir; telefon turu
baska bir is parcaciginda kossa oturum / gecmis ayni anda iki yerden
degisirdi. Tur ana dongude kostugu icin ses dugumu turuyla ASLA ic ice
gecmez ("ortak kilit" budur): dugumde tur suruyorsa telefon hemen "meşgul"
(409) alir; telefon turu surerken dugum uyanirsa o tur, telefon turu bitince
islenir (dugumun sesi kuyrukta bekler).

Muzik modu mesguliyet sayilmaz ("müzik modunu kapat" telefondan da
calissin); telefon turu surerken lambalarin muzige uyumu tur boyunca
duraklar (ana dongu bekler).

Bu modulde STT / Claude / TTS yok; onlari Dinleyici cagirir. Burada: WAV ->
dizi (wav_oku), kuyruk, loopback HTTP ucu, Claude cumlelerini calmadan
toplayan calici, sabit cevaplari seslendiren cikis ve yanit bicimi.
Yanit sozlesmesi ev/konus.py basligindadir.
"""
import base64
import io
import json
import os
import struct
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

VARSAYILAN_PORT = 8759  # 8758 muzik kumandasinin (ses/muzik_modu.py)
ORNEK_HIZI = 16000
SURE_SINIRI_SN = 30
EN_KISA_SN = 0.1
GOVDE_SINIRI = SURE_SINIRI_SN * ORNEK_HIZI * 2 + 8192
# Ana donguden cevap bekleme: STT + Claude (arac turlariyla) + TTS. Ev
# sunucusunun iletim zaman asimindan (ev/konus.py, 90 sn) kisa.
BEKLEME_SN = 75.0
# Claude turuna verilen en uzun sure; dolarsa tur kesilir.
SOHBET_SN = 50.0
ISTEK_ZAMANASIMI_SN = 15
TURLER = ("audio/wav", "audio/x-wav", "audio/wave")
# Ev sunucusu istegin erisim duzeyini bununla bildirir (ev/konus.py); ev
# halkinin turunda dinleyici ev sunucusuna ayni baslikla doner.
DUZEY_BASLIGI = "X-Ev-Duzey"
YEREL_ADLAR = ("127.0.0.1", "localhost", "[::1]")

MESGUL_YANITI = {"hata": "Şu an başka bir konuşma sürüyor.", "mesgul": True}
ZAMAN_ASIMI_YANITI = {"hata": "Cevap zamanında hazırlanamadı."}

# Telefon turunun sabit cumleleri (ses dugumu karsiliklari sohbet/sesler.py).
DUYAMADIM = "Seni duyamadım, tekrar söyler misin?"
ANLASILMADI = "Bunu anlayamadım."
SORUN = "Bir sorun oldu, birazdan tekrar dene."
SES_DUZEYI = ("Telefonda sesimi telefonun ses tuşlarıyla ayarlayabilirsin.")


def hazir_cumle(ad):
    """Dugumun hazir seslerinin cumlesi ("yorgun", "sinir") — telefonda
    calinmaz, yazisi seslendirilip telefona gider."""
    from sohbet import sesler
    return sesler.CUMLELER[ad]


class Gecersiz(ValueError):
    def __init__(self, mesaj, kod=400):
        super().__init__(mesaj)
        self.kod = kod


class SesUretilemedi(RuntimeError):
    """Cikis.soyle cumleyi seslendiremedi (yazisi Cikis'ta kalir)."""


def port_oku(ortam=os.environ):
    """SES_KONUS_PORT: "0" / "kapali" -> None (telefon ucu acilmaz)."""
    ham = (ortam.get("SES_KONUS_PORT") or "").strip().lower()
    if ham in ("0", "kapali", "kapalı"):
        return None
    if ham.isdigit() and 0 < int(ham) < 65536:
        return int(ham)
    return VARSAYILAN_PORT


def wav_oku(govde):
    """16 kHz / mono / 16 bit PCM WAV -> float32 [-1, 1] dizi. Degilse
    Gecersiz (400; 30 sn'den uzunsa 413). Ev sunucusu ayni denetimi zaten
    yapar; burasi yerel her surece acik oldugu icin yeniden denetler."""
    try:
        with wave.open(io.BytesIO(govde), "rb") as w:
            bicim = (w.getnchannels(), w.getsampwidth(), w.getframerate())
            kare = w.getnframes()
            if bicim != (1, 2, ORNEK_HIZI):
                raise Gecersiz("ses 16 kHz, mono, 16 bit PCM olmalı")
            if kare > SURE_SINIRI_SN * ORNEK_HIZI:
                raise Gecersiz("kayıt en çok %d saniye olabilir"
                               % SURE_SINIRI_SN, 413)
            veri = w.readframes(kare)
    except Gecersiz:
        raise
    except (wave.Error, EOFError, ValueError, struct.error):
        raise Gecersiz("gövde geçerli bir WAV değil")
    if len(veri) != kare * 2:
        raise Gecersiz("WAV verisi eksik")
    if kare < EN_KISA_SN * ORNEK_HIZI:
        raise Gecersiz("kayıt çok kısa")
    return (np.frombuffer(veri, dtype="<i2").astype(np.float32) / 32768.0)


# --- kuyruk: HTTP is parcacigi <-> dinleyicinin ana dongusu ---

class _Is:
    __slots__ = ("ses", "duzey", "alindi", "bitti", "sonuc")

    def __init__(self, ses, duzey=None):
        self.ses = ses
        self.duzey = duzey
        self.alindi = False
        self.bitti = threading.Event()
        self.sonuc = None


class TelefonKuyrugu:
    """Ayni anda TEK telefon turu. gonder() HTTP is parcacigindan cagrilir
    ve sonucu bekler; al() / bitir() ana donguden. Kabul ile vazgecme
    atomiktir: zaman asimiyla "olmadi" denmis bir is sonradan KOSMAZ;
    alinmis bir is bitene dek yeni telefon turu kabul edilmez."""

    def __init__(self, bekleme_sn=BEKLEME_SN):
        self._bekleme = bekleme_sn
        self._kilit = threading.Lock()
        self._is = None     # bekleyen ya da islenen is

    def gonder(self, ses, mesgul_mu=None, duzey=None):
        """-> (http kodu, yanit sozlugu). mesgul_mu: dugumde tur suruyor
        mu (ucuz, kilitsiz okuma) — oyleyse beklemeden 409. duzey: ev
        sunucusunun bildirdigi erisim duzeyi (DUZEY_BASLIGI)."""
        with self._kilit:
            if self._is is not None or (mesgul_mu is not None
                                        and mesgul_mu()):
                return 409, dict(MESGUL_YANITI)
            is_ = self._is = _Is(ses, duzey)
        if not is_.bitti.wait(self._bekleme):
            with self._kilit:
                if not is_.alindi:
                    self._is = None     # hic baslamadi: geri al
            return 504, dict(ZAMAN_ASIMI_YANITI)
        sonuc = is_.sonuc or {}
        if sonuc.get("mesgul"):
            return 409, dict(MESGUL_YANITI)
        return 200, sonuc

    def al(self):
        """Ana dongu: bekleyen is (yoksa None). Alinan is bitir()'e gider."""
        with self._kilit:
            is_ = self._is
            if is_ is None or is_.alindi:
                return None
            is_.alindi = True
            return is_

    def bitir(self, is_, sonuc):
        with self._kilit:
            is_.sonuc = sonuc
            if self._is is is_:
                self._is = None
        is_.bitti.set()


# --- Claude cumlelerini toplayan calici ve sabit cevap cikisi ---

class ToplayanCalici:
    """KesilebilirCalici sozlesmesi; hicbir sey CALMAZ, cumleleri toplar
    (telefon turu: cevap bir kerede seslendirilip telefona gider)."""

    def __init__(self):
        self.soylenenler = []
        self._kesildi = False

    def tur_baslat(self):
        self.soylenenler = []
        self._kesildi = False

    def soyle(self, cumle):
        if not self._kesildi:
            self.soylenenler.append(cumle)

    def kes(self):
        self._kesildi = True

    def mesgul(self):
        return False

    def bekle(self):
        pass


class Cikis:
    """Telefon turunun "soyle"si: cumle ANINDA seslendirilir (seslendir:
    metin -> mp3 bayt; None ise yalniz yazi). Seslendirilemezse
    SesUretilemedi atar — dugumdeki gibi "yeni sesle onay uretilemedi ->
    eski sese don" (Dinleyici._ses_dene) ayni sekilde isler."""

    def __init__(self, seslendir):
        self._seslendir = seslendir
        self._cumleler = []
        self._mp3 = []
        self._son_hata = None   # seslendirilemeyen son cumle

    def soyle(self, cumle):
        if self._seslendir is None:
            self._cumleler.append(cumle)
            return
        try:
            mp3 = self._seslendir(cumle)
        except Exception as hata:
            self._son_hata = cumle
            raise SesUretilemedi(str(hata)) from hata
        self._cumleler.append(cumle)
        if mp3:
            self._mp3.append(mp3)

    def metin(self, hata_dahil=False):
        cumleler = list(self._cumleler)
        if hata_dahil and self._son_hata:
            cumleler.append(self._son_hata)
        return " ".join(cumleler)

    def mp3(self):
        return b"".join(self._mp3) or None

    def bos_mu(self):
        return not self._cumleler and not self._son_hata


def yanit_govdesi(sonuc):
    """Dinleyicinin tur sonucu ({"mp3": bayt, ...}) -> JSON yaniti.
    `degisen` yalniz bir sey degistiyse eklenir (eski istemci gormez)."""
    mp3 = sonuc.get("mp3")
    govde = {"durum": sonuc.get("durum", "tamam"),
             "duyulan": sonuc.get("duyulan", ""),
             "cevap": sonuc.get("cevap", ""),
             "ses": base64.b64encode(mp3).decode("ascii") if mp3 else None,
             "devam": bool(sonuc.get("devam")),
             "yol": sonuc.get("yol")}
    degisen = [k for k in sonuc.get("degisen") or [] if isinstance(k, dict)]
    if degisen:
        govde["degisen"] = degisen
    return govde


# --- loopback HTTP ucu ---

def _host_yerel(host):
    if not host:
        return False
    ad = host.strip().lower()
    if ad.startswith("["):
        ad = ad.split("]", 1)[0] + "]"
    else:
        ad = ad.split(":", 1)[0]
    return ad in YEREL_ADLAR


class _Istek(BaseHTTPRequestHandler):
    timeout = ISTEK_ZAMANASIMI_SN
    server_version = "haaland-dinleyici"
    sys_version = ""
    kuyruk = None
    mesgul_mu = None

    def _gonder(self, kod, govde):
        veri = json.dumps(govde, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(veri)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(veri)

    def do_GET(self):
        self.close_connection = True
        self._gonder(404, {"hata": "boyle bir yol yok"})

    def do_POST(self):
        self.close_connection = True
        try:
            self._post()
        except Gecersiz as hata:
            self._gonder(hata.kod, {"hata": str(hata)})
        except (TimeoutError, ConnectionError):
            pass
        except Exception as hata:
            print("telefon ucunda sorun:", hata)
            self._gonder(500, {"hata": "dinleyici hatasi"})

    def _post(self):
        # Tarayici uzerinden gelen istek (baska site, DNS rebinding) burada
        # durur: Origin tasiyan ya da yerel adla gelmeyen istek reddedilir.
        if (self.headers.get("Origin") is not None
                or not _host_yerel(self.headers.get("Host"))):
            raise Gecersiz("yalnız bu makineden", 403)
        if self.path.split("?", 1)[0] != "/konus":
            raise Gecersiz("boyle bir yol yok", 404)
        tur = (self.headers.get("Content-Type") or "").split(";")[0]
        if tur.strip().lower() not in TURLER:
            raise Gecersiz("gövde audio/wav olmalı", 415)
        ham = self.headers.get("Content-Length") or ""
        if not ham.strip().isdigit():
            raise Gecersiz("geçersiz Content-Length", 400)
        if int(ham) > GOVDE_SINIRI:
            raise Gecersiz("gövde çok büyük", 413)   # okunmadan
        ses = wav_oku(self.rfile.read(int(ham)))
        kod, govde = self.kuyruk.gonder(
            ses, mesgul_mu=self.mesgul_mu,
            duzey=self.headers.get(DUZEY_BASLIGI) or None)
        self._gonder(kod, govde)

    def log_message(self, *args):
        pass


class KonusSunucu:
    """Telefon turu ucu: POST /konus. Adres SABIT 127.0.0.1 — baska bir
    adrese baglanma secenegi bilerek yok (disaridan gelen istek once ev
    sunucusunun erisim denetiminden gecmeli)."""

    def __init__(self, kuyruk, port=VARSAYILAN_PORT, mesgul_mu=None):
        isleyici = type("TelefonIstegi", (_Istek,), {
            "kuyruk": kuyruk, "mesgul_mu": staticmethod(mesgul_mu)
            if mesgul_mu is not None else None})
        self._http = ThreadingHTTPServer(("127.0.0.1", port), isleyici)
        self._http.daemon_threads = True
        self._is = None

    @property
    def adres(self):
        return self._http.server_address

    @property
    def port(self):
        return self._http.server_address[1]

    def baslat(self):
        self._is = threading.Thread(target=self._http.serve_forever,
                                    kwargs={"poll_interval": 0.1},
                                    daemon=True)
        self._is.start()
        return self

    def kapat(self):
        self._http.shutdown()
        self._http.server_close()


def sunucu_baslat(kuyruk, port, mesgul_mu=None):
    """Ucu acar; kapi doluysa tek satir yazip None doner (dinleyici
    telefon turu olmadan calismaya devam eder)."""
    try:
        sunucu = KonusSunucu(kuyruk, port, mesgul_mu=mesgul_mu).baslat()
    except OSError as hata:
        print("telefon ucu acilamadi (127.0.0.1:%s: %s) — telefondan sesli "
              "sohbet kapali" % (port, hata))
        return None
    print("telefon ucu hazir: 127.0.0.1:%d/konus (ev sunucusu /konus "
          "buraya iletir)" % sunucu.port)
    return sunucu
