"""Cevaplari ses dugumunun (HA Voice PE) KENDI hoparlorunden calar.

Neden: mikrofon dugumde, hoparlor Mac'teyken dugum Mac'ten cikan sesi
ayiklayamaz (yanki iptali yalniz kendi hoparlorune karsi calisir) ve
asistan kendi cevabini duyar.

Nasil: dugum sesi ham akis olarak almaz, bir adresten CEKER. Bu yuzden:
- KlipSunucu: uretilen mp3'leri bellekten, tahmin edilemez adlarla, yerel
  agda sunan kucuk HTTP sunucusu (klasor sunmaz; yalniz eklenen klipler).
- DugumHoparlor: klibi sunucuya koyar, dugume "su adresi cal" der, dugumun
  calici durumunu izleyip bitince doner. KesilebilirCalici'nin `baslatici`
  sozlesmesine uyar (Popen benzeri: wait/poll/terminate).

Dugume ulasilamiyorsa ya da calma baslamiyorsa ses yedekten (bu makinenin
hoparloru) calinir — cumle yutulmaz. aioesphomeapi'ye dogrudan bagimli
degildir: komut gonderme `bagla()` ile disaridan verilir (ag_kaynak).
"""
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASLAMA_SN = 3.0       # komuttan sonra bu surede calma baslamazsa yedege dus
EK_BEKLEME_SN = 5.0    # tahmini surenin ustune taninan pay (takilma onlemi)
MP3_BIT_HIZI = 128000  # ElevenLabs varsayilan cikisi (mp3_44100_128)
# aioesphomeapi MediaPlayerState: PLAYING=2, ANNOUNCING=4
CALIYOR_DURUMLARI = (2, 4)


def kendi_adresim(hedef_adres):
    """Bu makinenin, hedefe giden ag arayuzundeki adresi (paket gondermez)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((hedef_adres, 9))
        return s.getsockname()[0]
    finally:
        s.close()


def sure_tahmini(mp3):
    return len(mp3) * 8 / MP3_BIT_HIZI


class KlipSunucu:
    """Bellekteki mp3 kliplerini http://<adres>:<port>/<rastgele>.mp3 olarak sunar."""

    AZAMI_KLIP = 8

    def __init__(self, adres, port=0):
        self._klipler = {}
        self._kilit = threading.Lock()
        sunucu = self

        class Isleyici(BaseHTTPRequestHandler):
            def do_GET(self):
                veri = sunucu._al(self.path[1:])
                if veri is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(veri)))
                self.end_headers()
                self.wfile.write(veri)

            def log_message(self, *_):
                pass

        self._http = ThreadingHTTPServer((adres, port), Isleyici)
        self._taban = "http://%s:%d/" % (adres, self._http.server_address[1])
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def _al(self, ad):
        with self._kilit:
            return self._klipler.get(ad)

    def ekle(self, mp3):
        ad = secrets.token_urlsafe(18) + ".mp3"
        with self._kilit:
            self._klipler[ad] = bytes(mp3)
            while len(self._klipler) > self.AZAMI_KLIP:
                self._klipler.pop(next(iter(self._klipler)))
        return self._taban + ad

    def cikar(self, url):
        with self._kilit:
            self._klipler.pop(url.rsplit("/", 1)[-1], None)

    def kapat(self):
        self._http.shutdown()
        self._http.server_close()


def _yerel_baslat(mp3):
    from ses import tts
    return tts._surec_baslat(mp3)


class DugumHoparlor:
    def __init__(self, klip_ekle, klip_cikar=None, yedek_baslat=_yerel_baslat,
                 baslama_sn=BASLAMA_SN, ek_bekleme_sn=EK_BEKLEME_SN):
        self._klip_ekle = klip_ekle
        self._klip_cikar = klip_cikar or (lambda url: None)
        self._yedek_baslat = yedek_baslat
        self._baslama_sn = baslama_sn
        self._ek_bekleme_sn = ek_bekleme_sn
        self._gonder = None  # gonder(url) = cal, gonder(None) = dur
        self._kosul = threading.Condition()
        self._caliyor = False
        # Ses duzeyi (0.0-1.0): dugumun calicisina "volume" komutu. Dugum
        # 0-1 araligini kendi DAC araligina (firmware: volume_min 0.4,
        # volume_max 0.85) kendisi esler; biz yalniz orani gondeririz.
        self._ses_ayarla = None
        self.ses_duzeyi = None  # dugumun son bildirdigi / son istenen oran

    def bagla(self, gonder):
        """Dugum baglantisi kuruldu: gonder(url)/gonder(None) is parcacigi-guvenli olmali."""
        self._gonder = gonder

    def ses_bagla(self, ayarla):
        """ayarla(oran): dugume ses duzeyi komutu (is parcacigi-guvenli)."""
        self._ses_ayarla = ayarla

    def ses_duzeyi_bildir(self, oran):
        """Dugumun calicisi ses duzeyini bildirdi (ag is parcacigindan)."""
        try:
            self.ses_duzeyi = float(oran)
        except (TypeError, ValueError):
            pass

    def ses_duzeyi_ayarla(self, oran):
        """Ses duzeyini 0.0-1.0 arasina sinirlayip dugume gonderir. Dugum
        bagli degilse / gonderilemezse False (hicbir sey degismez)."""
        ayarla = self._ses_ayarla
        if ayarla is None:
            return False
        oran = min(1.0, max(0.0, float(oran)))
        try:
            ayarla(oran)
        except Exception as hata:
            print("ses duzeyi ayarlanamadi:", hata)
            return False
        self.ses_duzeyi = oran
        return True

    def kopar(self):
        self._gonder = None
        self._ses_ayarla = None
        self.durum_bildir(None)

    def durum_bildir(self, durum):
        """Dugumun calici durumu degisti (ag is parcacigindan cagrilir)."""
        with self._kosul:
            self._caliyor = durum in CALIYOR_DURUMLARI
            self._kosul.notify_all()

    def baslat(self, mp3):
        """mp3'u calmaya baslar; Popen benzeri nesne doner (wait/poll/terminate)."""
        return _Oynatma(self, mp3)

    def cal(self, mp3):
        """Calar ve bitene kadar bekler (onay cumleleri icin)."""
        self.baslat(mp3).wait()


class _Oynatma:
    def __init__(self, hoparlor, mp3):
        self._h = hoparlor
        self._mp3 = mp3
        self._url = None
        self._yedek = None
        self._bitti = False
        self._durduruldu = False
        gonder = hoparlor._gonder
        if gonder is None:
            self._yedege_gec()
            return
        try:
            self._url = hoparlor._klip_ekle(mp3)
            with hoparlor._kosul:
                hoparlor._caliyor = False  # onceki klipten kalma durum sizmasin
            gonder(self._url)
        except Exception as hata:
            print("ses dugumunde calinamadi, bu makineden caliyorum:", hata)
            self._yedege_gec()

    def _yedege_gec(self):
        self._temizle()
        self._yedek = self._h._yedek_baslat(self._mp3)

    def _temizle(self):
        if self._url is not None:
            self._h._klip_cikar(self._url)
            self._url = None

    def wait(self):
        if self._yedek is not None:
            self._yedek.wait()
            self._bitti = True
            return
        h = self._h
        with h._kosul:
            basladi = h._kosul.wait_for(
                lambda: h._caliyor or self._durduruldu, timeout=h._baslama_sn)
        if not basladi:
            print("ses dugumu calmaya baslamadi, bu makineden caliyorum")
            self._yedege_gec()
            self._yedek.wait()
            self._bitti = True
            return
        with h._kosul:
            h._kosul.wait_for(
                lambda: not h._caliyor or self._durduruldu,
                timeout=sure_tahmini(self._mp3) + h._ek_bekleme_sn)
        self._temizle()
        self._bitti = True

    def poll(self):
        if self._yedek is not None and not self._bitti:
            return self._yedek.poll()
        return 0 if self._bitti else None

    def terminate(self):
        self._durduruldu = True
        if self._yedek is not None:
            self._yedek.terminate()
            return
        gonder = self._h._gonder
        if gonder is not None:
            try:
                gonder(None)
            except Exception as hata:
                print("ses dugumu durdurulamadi:", hata)
        with self._h._kosul:
            self._h._kosul.notify_all()
