"""Kamera geciti — goruntu, ses ve anons; arkada go2rtc.

Neden ayri bir katman: kamera (Xiaomi C500 Pro) goruntusunu yalniz kendi
P2P diliyle veriyor; bu dili go2rtc konusuyor. go2rtc'nin kendi HTTP arayuzu
ise tehlikeli (kaynak ekler, ayar yazar, kapanir). Bu dosya go2rtc'yi
kapali bir kutuda calistirir ve disariya yalniz birkac sabit istegi acar.

Kutu:
  - go2rtc bir alt surec; AG KAPISI ACMAZ. Arayuzu yalniz bir Unix soketinde
    (ayar klasoru kip 700): tarayicilar ve agdaki cihazlar ulasamaz. (127.0.0.1
    kapisi bilerek kullanilmadi: bu makinede acik herhangi bir web sayfasi
    yerel kapiya istek atabilir.)
  - go2rtc'de yalniz gereken moduller acilir (app.modules), yalniz gereken
    yollar kaydedilir (api.allow_paths): ayar, kapatma, web arayuzu, kaynak
    listesi gibi yollar go2rtc'de HIC yoktur.
  - Buradan go2rtc'ye giden istekler SABIT: yol ve yayin adi kodda yazili,
    istemciden gelen hicbir metin go2rtc'ye yol/sorgu olarak gitmez (tek
    istisna: bizim verdigimiz 8 karakterlik izleyici kimligi ve parca
    numarasi, bicimi denetlenerek).
  - go2rtc'nin metin yanitlari istemciye AKTARILMAZ (kaynak adresleri ve
    anahtarlar icerir); yalniz JPEG ve video parcalari gecer. HLS listeleri
    go2rtc'den aktarilmaz, burada yazilir.

Gizlilik: go2rtc ISTEK GELINCE baslar, BOSTA_SN saniye kimse izlemezse
kapatilir. Kimse izlemiyorken kameraya baglanti yoktur. Xiaomi oturumu
(passToken) ev/gizli.json'dan okunur, yalniz go2rtc'nin ayar dosyasina
(~/.config/ev-kamera/go2rtc.yaml, kip 600) yazilir; gunluge, hata metnine,
tarayiciya gitmez.

Yayin: HLS (fMP4). Goruntu kameradan geldigi gibi (HEVC), ses go2rtc'nin
ffmpeg ile AAC'ye cevirdigi ikinci kaynaktan. Her parca kisa, sonlu bir
GET oldugu icin her biri ayri ayri yetki denetiminden gecer. go2rtc'nin
HLS'i durumlu oldugu icin (parca numarasina bakmaz) cekilen parcalar
izleyici basina numarasiyla saklanir: ayni istek ayni baytlari verir.

Anons: yazi -> yerel ses motoru (macOS `say`, Linux `espeak-ng`, ya da
EV_KAMERA_TTS) -> dosya -> go2rtc kameranin hoparlorunden calar.

Ortam degiskenleri:
  EV_GO2RTC         go2rtc dosyasi (varsayilan ~/.local/opt/go2rtc/
                    go2rtc_<os>_<mimari>)
  EV_FFMPEG         ffmpeg dosyasi (varsayilan: PATH + bilinen yerler)
  EV_KAMERA_DIZIN   ayar klasoru (varsayilan ~/.config/ev-kamera)
  EV_KAMERA_TTS     ses motoru komutu; metni stdin'den okur, `{cikti}`
                    yerine yazilacak ses dosyasinin yolu konur
  EV_KAMERA_TTS_SES macOS `say` sesi (varsayilan Yelda)

Testler: surec, soket istemcisi, oturum okuyucu, ses motoru ve saat disaridan
verilir; gercek go2rtc / ag / hesap kullanilmaz.

⚠️ Gercek kamerada yalniz TEK KARE denendi (go2rtc v1.11.0,
bu gecitle degil, go2rtc'nin kendi kapisiyla). Canli yayin, ses, anons
gercek kamerada DENENMEDI; hepsi gercek go2rtc'ye verilen yapay bir
kaynakla (ffmpeg deneme deseni, HEVC + Opus) uctan uca denendi; canli
yayin Chrome'da (MSE) oynatildi. Safari / iPhone DENENMEDI.
"""
import http.client
import ipaddress
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections import deque, namedtuple
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

AKIS = "kamera"                 # go2rtc'deki yayin adi; istemciden GELMEZ
BOSTA_SN = 45                   # kimse izlemiyorsa go2rtc kapatilir
IZLEYICI_SINIRI = 3             # ayni anda canli izleyen
IZLEYICI_OMRU_SN = 20           # bu kadar parca istemeyen izleyici dusmus sayilir
HAZIR_BEKLEME_SN = 6            # go2rtc'nin soketi acmasi icin
KARE_ZAMANASIMI_SN = 25
PARCA_ZAMANASIMI_SN = 10
KARE_ONBELLEK_SN = 1.0          # ust uste gelen kare istekleri tek cekim
KARE_SINIRI = 8 * 1024 * 1024   # bayt
PARCA_SINIRI = 4 * 1024 * 1024
PARCA_ONBELLEGI = 4             # izleyici basina saklanan son parca
HIZLI_RET_SN = 1.0              # go2rtc bundan cabuk "yok" derse oturum bitmis
ILK_VERI_DENEME = 4             # ilk veri icin kac kez (3'er sn) beklenir
PARCA_DENEME = 2                # akis takilirsa parca kac kez beklenir
LISTE_SINIRI = 4096
ANONS_SINIRI = 200              # karakter
ANONS_ARALIGI_SN = 3
ANONS_SURESI_SN = 30            # anons calarken go2rtc bosta sayilmaz
ANONS_DOSYA_OMRU_SN = 120
TTS_ZAMANASIMI_SN = 20
SOKET_YOLU_SINIRI = 100         # Unix soket yolu ~104 bayt (macOS)
BOLGELER = ("de", "i2", "in", "ru", "sg", "tw", "us", "cn")

MODULLER = ["api", "hls", "mjpeg", "ffmpeg", "exec", "xiaomi"]
GO2RTC_YOLLARI = ["/api/frame.jpeg", "/api/stream.m3u8", "/api/hls/init.mp4",
                  "/api/hls/segment.m4s", "/api/streams"]
# Anons sesi: kameranin hoparloru OPUS/48000/2 istiyor (go2rtc #1982'deki
# bildirim); sona 1 sn sessizlik (son hece kesilmesin).
OPUS_SABLONU = ("-af apad=pad_dur=1 -c:a libopus -application:a lowdelay "
                "-min_comp 0 -ar:a 48000 -ac:a 2")

_KIMLIK = re.compile(r"[A-Za-z0-9]{8}\Z")
_SAYI = re.compile(r"[0-9]{1,9}\Z")
_ANA_LISTE = re.compile(
    r'CODECS="([A-Za-z0-9.,]{1,80})"\s+hls/playlist\.m3u8\?id=([A-Za-z0-9]{8})\s*\Z')
_URL_SIRLARI = re.compile(
    r"(client_private|client_public|device_public|sign|password|passToken"
    r"|serviceToken|ssecurity)=[^&\s\"']+")
_HLS_TURLERI = {"playlist.m3u8": "application/vnd.apple.mpegurl",
                "init.mp4": "video/mp4", "segment.m4s": "video/iso.segment"}

Yanit = namedtuple("Yanit", "durum tip govde")


class _Izleyici:
    """Bir canli yayin izleyicisi (go2rtc HLS oturumu).

    go2rtc'nin HLS'i durumludur: her parca istegi, numarasina BAKMADAN,
    "son istekten beri biriken veriyi" verir. Ayni parcayi iki kez isteyen
    oynatici (Chrome'un yerlesik HLS'i ilk parcayi iki kez ister) ikincide
    baska veri alir ve bozulur. Bu yuzden cekilen parcalar numarasiyla
    saklanir: ayni numara hep ayni baytlari verir, liste de bizim
    sayacimizdan yazilir."""

    def __init__(self, an):
        self.son = an               # son istek ani
        self.sayac = 0              # go2rtc'den cekilen parca sayisi
        self.parcalar = {}          # numara -> bayt (son PARCA_ONBELLEGI)
        self.bekleyen = None        # cekilmis ama henuz numara verilmemis veri
        self.init = None
        self.kilit = threading.Lock()


class GecitHatasi(Exception):
    """Istemciye gosterilebilir kamera hatasi: http kodu + durum anahtari +
    Turkce neden. Metinde sir/adres OLMAZ (sabit cumleler)."""

    def __init__(self, kod, durum, mesaj):
        super().__init__(mesaj)
        self.kod, self.durum, self.mesaj = kod, durum, mesaj


NEDENLER = {
    "giris_dusmus": ("Xiaomi oturumu geçersiz ya da süresi dolmuş — "
               "`python -m ev.arac.xiaomi_token` ile yeniden giriş yap"),
    "internet_yok": ("Xiaomi sunucusuna ulaşılamadı (internet yok mu?) — kamera "
                 "her bağlantıda anahtarını internetten alır"),
    "uykuda": ("kamera görüntü vermedi — kapalı (uykuda) ya da ağda değil"),
    "bilinmiyor": "kamera görüntüsü alınamadı",
}


def _neden_bul(satirlar):
    """go2rtc gunluk satirlarindan durum anahtari. Satirlar istemciye
    gitmez; yalniz hangi sabit cumlenin soylenecegi secilir."""
    metin = "\n".join(satirlar).lower()
    if not metin:
        return "bilinmiyor"
    if ("401" in metin or "unauthorized" in metin or "passtoken" in metin
            or "missing userid" in metin or "servicetoken" in metin):
        return "giris_dusmus"
    if ("no such host" in metin or "network is unreachable" in metin
            or "tls handshake timeout" in metin
            or ("dial tcp" in metin and "mi.com" in metin)
            or "client.timeout exceeded" in metin):
        return "internet_yok"
    if ("i/o timeout" in metin or "no video" in metin or "cs2" in metin
            or "eof" in metin):
        return "uykuda"
    return "bilinmiyor"


# --- yollar (her cagrida ortamdan yeniden cozulur) ---

def _ev(ortam):
    return Path(ortam.get("HOME") or Path.home())


def dizin_yolu(ortam=os.environ):
    ozel = ortam.get("EV_KAMERA_DIZIN")
    if ozel:
        return Path(ozel)
    kok = ortam.get("XDG_CONFIG_HOME")
    return (Path(kok) if kok else _ev(ortam) / ".config") / "ev-kamera"


def go2rtc_yolu(ortam=os.environ):
    ozel = ortam.get("EV_GO2RTC")
    if ozel:
        return Path(ozel)
    makine = platform.machine().lower()
    mimari = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64",
              "amd64": "amd64", "armv7l": "arm", "armv6l": "armv6"}.get(
                  makine, makine)
    return (_ev(ortam) / ".local" / "opt" / "go2rtc"
            / ("go2rtc_%s_%s" % (platform.system().lower(), mimari)))


def ffmpeg_yolu(ortam=os.environ):
    ozel = ortam.get("EV_FFMPEG")
    if ozel:
        return Path(ozel)
    bulunan = shutil.which("ffmpeg", path=ortam.get("PATH"))
    if bulunan:
        return Path(bulunan)
    for aday in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg",
                 "/usr/bin/ffmpeg"):
        if os.access(aday, os.X_OK):
            return Path(aday)
    return None


# --- go2rtc ayari ---

def _alan(deger, desen, ne):
    metin = str(deger if deger is not None else "")
    if not re.fullmatch(desen, metin):
        raise ValueError("kamera kaydında %s eksik ya da biçimi yanlış" % ne)
    return metin


def kaynak_adresi(cihaz, kullanici_no):
    """go2rtc'nin `xiaomi://` kaynagi. Alanlar tek tek denetlenir: bosluk,
    `#`, `&` gibi go2rtc icin anlam tasiyan karakterler giremez."""
    try:
        adres = str(ipaddress.IPv4Address(str(cihaz.get("adres"))))
    except ValueError:
        raise ValueError(
            "kamera kaydında adres eksik ya da IP değil") from None
    did = _alan(cihaz.get("did"), r"[A-Za-z0-9._-]{1,40}", "did")
    model = _alan(cihaz.get("model"), r"[a-z0-9]+(\.[a-z0-9]+){2,3}", "model")
    bolge = str(cihaz.get("bolge") or "")
    if bolge not in BOLGELER:
        raise ValueError("kamera kaydında bolge eksik ya da bilinmiyor "
                         "(%s)" % ", ".join(BOLGELER))
    kullanici = _alan(kullanici_no, r"[0-9]{1,20}", "Xiaomi kullanıcı no")
    return "xiaomi://%s:%s@%s?did=%s&model=%s" % (
        kullanici, bolge, adres, did, model)


def ayar_uret(cihaz, kullanici_no, pass_token, soket, ffmpeg):
    """go2rtc ayari (sozluk). JSON olarak yazilir — JSON gecerli YAML'dir,
    token'i elle tirnaklamak gerekmez."""
    if (not isinstance(pass_token, str) or not pass_token
            or any(ord(h) < 0x21 or ord(h) == 0x7f for h in pass_token)):
        raise ValueError("kayıtlı Xiaomi oturumunda pass_token yok")
    kaynak = kaynak_adresi(cihaz, kullanici_no)
    return {
        "app": {"modules": list(MODULLER)},
        "api": {"listen": "", "unix_listen": str(soket),
                "allow_paths": list(GO2RTC_YOLLARI)},
        "rtsp": {"listen": ""},
        "webrtc": {"listen": ""},
        "srtp": {"listen": ""},
        "ffmpeg": {"bin": str(ffmpeg), "kamera_opus": OPUS_SABLONU},
        "exec": {"allow_paths": [str(ffmpeg)]},
        "xiaomi": {str(kullanici_no): pass_token},
        "streams": {AKIS: [kaynak, "ffmpeg:%s#audio=aac" % AKIS]},
    }


def gizli_yaz(yol, metin):
    """Dosyayi kip 600 ile, atomik yazar (once gecici dosya, sonra tasi)."""
    yol = Path(yol)
    gecici = yol.with_name(yol.name + ".yeni")
    if gecici.exists() or gecici.is_symlink():
        gecici.unlink()
    fd = os.open(str(gecici), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(metin)
        os.replace(str(gecici), str(yol))
    except BaseException:
        if gecici.exists():
            gecici.unlink()
        raise


def dizin_hazirla(dizin):
    dizin = Path(dizin)
    dizin.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(str(dizin), 0o700)
    return dizin


# --- go2rtc ile konusma (Unix soketi) ---

class _SoketBaglantisi(http.client.HTTPConnection):
    def __init__(self, yol, zamanasimi):
        super().__init__("go2rtc", timeout=zamanasimi)
        self._yol = str(yol)

    def connect(self):
        soket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        soket.settimeout(self.timeout)
        soket.connect(self._yol)
        self.sock = soket


def soket_istegi(soket, yontem, yol, zamanasimi, sinir):
    """-> (http kodu, govde). Govde `sinir` bayttan uzunsa OSError."""
    baglanti = _SoketBaglantisi(soket, zamanasimi)
    try:
        baglanti.request(yontem, yol, headers={"Connection": "close"})
        yanit = baglanti.getresponse()
        govde = yanit.read(sinir + 1)
        if len(govde) > sinir:
            raise OSError("yanit cok buyuk")
        return yanit.status, govde
    finally:
        baglanti.close()


def soket_acik(soket):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.settimeout(0.5)
            s.connect(str(soket))
            return True
        finally:
            s.close()
    except OSError:
        return False


def surec_baslat(komut, ortam):
    """go2rtc alt sureci. Ust surecin ortam degiskenleri (API anahtarlari
    vb.) aktarilmaz; gunluk stderr'den okunur."""
    return subprocess.Popen(komut, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            env=ortam, close_fds=True)


def komut_satiri(pid):
    """Calisan surecin komut satiri ("" = yok/okunamadi). macOS ve Linux."""
    try:
        sonuc = subprocess.run(["ps", "-p", str(int(pid)), "-o", "command="],
                               capture_output=True, text=True, timeout=5)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    return sonuc.stdout.strip()


# --- ses motoru (anons) ---

def tts_komutu(ortam=os.environ, sistem=None, bul=shutil.which):
    """-> (komut listesi, dosya uzantisi) | None. Komuttaki `{cikti}` ses
    dosyasinin yoluyla degistirilir; metin stdin'den verilir (komut
    satirinda gorunmez)."""
    ozel = ortam.get("EV_KAMERA_TTS")
    if ozel:
        return shlex.split(ozel), ".wav"
    sistem = sistem or platform.system()
    if sistem == "Darwin" and bul("say"):
        # -o: dosyaya yazar, HOPARLORDEN CALMAZ.
        return (["say", "-v", ortam.get("EV_KAMERA_TTS_SES") or "Yelda",
                 "-o", "{cikti}"], ".aiff")
    if bul("espeak-ng"):
        return ["espeak-ng", "-v", "tr", "--stdin", "-w", "{cikti}"], ".wav"
    return None


def tts_calistir(komut, metin, cikti):
    """Ses motorunu kosturur; cikti dosyasi olusmazsa OSError."""
    if not any("{cikti}" in parca for parca in komut):
        raise OSError("ses motoru komutunda {cikti} yok")
    dolu = [parca.replace("{cikti}", str(cikti)) for parca in komut]
    subprocess.run(dolu, input=metin.encode("utf-8"), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=TTS_ZAMANASIMI_SN)
    if not Path(cikti).is_file() or Path(cikti).stat().st_size < 64:
        raise OSError("ses motoru dosya uretmedi")


def _oturum_oku(gizli_dosya):
    from ev.arac import xiaomi_token
    return xiaomi_token.oturum_oku(gizli_dosya)


# --- gecit ---

class Gecit:
    """go2rtc alt surecini yonetir ve ona giden sabit istekleri yapar.

    Disaridan verilenler (testler sahtesini verir):
      surec_baslat(komut, ortam) -> Popen benzeri (poll, terminate, kill,
                                    wait, stderr, pid)
      istek(soket, yontem, yol, zamanasimi, sinir) -> (kod, govde)
      hazir_mi(soket) -> bool
      oturum_oku(gizli_dosya) -> Giris | None
      tts(komut, metin, cikti)
    """

    def __init__(self, cihaz, gizli_dosya=None, ortam=None,
                 saat=time.monotonic, bekle=time.sleep, surec_baslat=None,
                 istek=None, hazir_mi=None, oturum_oku=None, tts=None,
                 komut_satiri=None, oldur=None, gozcu=True):
        # Verilmeyenler modulden CAGRI ANINDA alinir (testler modul
        # duzeyinde yasaklayabilsin diye varsayilan deger olarak baglanmaz).
        bu = sys.modules[__name__]
        # Kaydin KENDISI (kopya degil): adres onarimi kaydi yerinde
        # duzeltir, bir sonraki baslatma yeni adresi kullanir.
        self._cihaz = cihaz
        self._gizli_dosya = gizli_dosya
        self._ortam = os.environ if ortam is None else ortam
        self._saat, self._bekle = saat, bekle
        self._surec_baslat = surec_baslat or bu.surec_baslat
        self._istek = istek or bu.soket_istegi
        self._hazir_mi = hazir_mi or bu.soket_acik
        self._oturum_oku = oturum_oku or bu._oturum_oku
        self._tts = tts or bu.tts_calistir
        self._komut_satiri = komut_satiri or bu.komut_satiri
        self._oldur = oldur or os.kill
        self._gozcu_acik = gozcu
        self._kilit = threading.RLock()      # baslat / durdur
        self._kare_kilidi = threading.Lock()
        self._anons_kilidi = threading.Lock()
        self._surec = None
        self._gozcu = None
        self._gunluk = deque(maxlen=80)      # go2rtc stderr, sirlar ayiklanmis
        self._gunluk_sayaci = 0
        self._sirlar = []
        self._son_etkinlik = 0.0
        self._izleyiciler = {}               # kimlik -> _Izleyici
        self._kare = None                    # (an, bayt)
        self._son_anons = None

    # -- yollar --

    def _dizin(self):
        return dizin_yolu(self._ortam)

    def _soket(self):
        return self._dizin() / "go2rtc.sock"

    def _ayar_dosyasi(self):
        return self._dizin() / "go2rtc.yaml"

    def _pid_dosyasi(self):
        return self._dizin() / "go2rtc.pid"

    # -- hazirlik --

    def _girdiler(self):
        """Baslatmak icin gerekenler -> (ikili, ffmpeg, oturum). Eksikse
        GecitHatasi("kurulmamis")."""
        def eksik(mesaj):
            return GecitHatasi(503, "kurulmamis", mesaj)
        ikili = go2rtc_yolu(self._ortam)
        if not os.access(str(ikili), os.X_OK):
            raise eksik("go2rtc kurulu değil — kamera görüntüsü için gerekli "
                        "(beklenen yer: ~/.local/opt/go2rtc/, ya da "
                        "EV_GO2RTC)")
        ffmpeg = ffmpeg_yolu(self._ortam)
        if ffmpeg is None or not os.access(str(ffmpeg), os.X_OK):
            raise eksik("ffmpeg bulunamadı — kamera görüntüsü için gerekli")
        for yol in (ikili, ffmpeg):
            if re.search(r"[\s#]", str(yol)):
                raise eksik("go2rtc/ffmpeg yolunda boşluk ya da # olamaz")
        if len(str(self._soket())) > SOKET_YOLU_SINIRI:
            raise eksik("kamera ayar klasörünün yolu çok uzun "
                        "(EV_KAMERA_DIZIN ile kısa bir yol ver)")
        try:
            oturum = self._oturum_oku(self._gizli_dosya)
        except Exception:
            oturum = None
        if oturum is None:
            raise eksik("kayıtlı Xiaomi oturumu yok — önce "
                        "`python -m ev.arac.xiaomi_token` çalıştır")
        if not getattr(oturum, "pass_token", ""):
            raise eksik("kayıtlı Xiaomi oturumunda kamera için gereken "
                        "anahtar (pass_token) yok — "
                        "`python -m ev.arac.xiaomi_token` ile yeniden giriş "
                        "yap")
        return ikili, ffmpeg, oturum

    def hazirlik(self):
        """None = baslatilabilir; yoksa Turkce neden. Hicbir sey
        baslatmaz, aga cikmaz."""
        try:
            ikili, ffmpeg, oturum = self._girdiler()
            ayar_uret(self._cihaz, oturum.kullanici_no, oturum.pass_token,
                      self._soket(), ffmpeg)
        except GecitHatasi as hata:
            return hata.mesaj
        except ValueError as hata:
            return str(hata)
        return None

    # -- surec --

    def calisiyor(self):
        surec = self._surec
        return surec is not None and surec.poll() is None

    def _temizle(self, satir):
        satir = _URL_SIRLARI.sub(r"\1=***", satir)
        for sir in self._sirlar:
            satir = satir.replace(sir, "***")
        return satir[:400]

    def _gunluk_oku(self, surec):
        akis = getattr(surec, "stderr", None)
        if akis is None:
            return
        try:
            for ham in akis:
                if isinstance(ham, bytes):
                    ham = ham.decode("utf-8", "replace")
                self._gunluk.append(self._temizle(ham.rstrip()))
                self._gunluk_sayaci += 1
        except (OSError, ValueError):
            pass

    def _son_satirlar(self, sayactan):
        yeni = self._gunluk_sayaci - sayactan
        if yeni <= 0:
            return []
        return list(self._gunluk)[-min(yeni, len(self._gunluk)):]

    def _eskiyi_temizle(self, ikili):
        """Onceki ev servisinden kalmis go2rtc'yi kapatir. Pid dosyasindaki
        surec ancak komut satiri BIZIM ikiliyi ve BIZIM ayar dosyasini
        iceriyorsa oldurulur (pid baska bir surece gecmis olabilir)."""
        pid_dosyasi = self._pid_dosyasi()
        try:
            pid = int(pid_dosyasi.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            pid = None
        if pid and pid > 1:
            satir = self._komut_satiri(pid)
            if str(ikili) in satir and str(self._ayar_dosyasi()) in satir:
                try:
                    self._oldur(pid, signal.SIGTERM)
                except OSError:
                    pass
                for _ in range(20):
                    if not self._komut_satiri(pid):
                        break
                    self._bekle(0.1)
                else:
                    try:
                        self._oldur(pid, signal.SIGKILL)
                    except OSError:
                        pass
        for artik in (pid_dosyasi, self._soket()):
            try:
                artik.unlink()
            except OSError:
                pass

    def baslat(self):
        """go2rtc calismiyorsa baslatir ve soketi acmasini bekler."""
        with self._kilit:
            self._son_etkinlik = self._saat()
            if self.calisiyor():
                return
            ikili, ffmpeg, oturum = self._girdiler()
            dizin = dizin_hazirla(self._dizin())
            try:
                ayar = ayar_uret(self._cihaz, oturum.kullanici_no,
                                 oturum.pass_token, self._soket(), ffmpeg)
            except ValueError as hata:
                raise GecitHatasi(503, "kurulmamis", str(hata)) from None
            self._sirlar = [s for s in (
                oturum.pass_token, getattr(oturum, "servis_token", ""),
                getattr(oturum, "ssecurity", ""), str(oturum.kullanici_no),
                str(self._cihaz.get("did") or ""),
                str(self._cihaz.get("adres") or "")) if s and len(s) >= 4]
            self._eskiyi_temizle(ikili)
            gizli_yaz(self._ayar_dosyasi(),
                      json.dumps(ayar, indent=1) + "\n")
            sayac = self._gunluk_sayaci
            ortam = {"PATH": os.pathsep.join(
                [str(Path(ffmpeg).parent), os.defpath]),
                "HOME": str(dizin)}
            try:
                surec = self._surec_baslat(
                    [str(ikili), "-c", str(self._ayar_dosyasi())], ortam)
            except OSError:
                raise GecitHatasi(503, "kurulmamis",
                                  "go2rtc başlatılamadı") from None
            self._surec = surec
            threading.Thread(target=self._gunluk_oku, args=(surec,),
                             daemon=True).start()
            try:
                gizli_yaz(self._pid_dosyasi(), "%d\n" % surec.pid)
            except (OSError, TypeError, ValueError):
                pass
            son = self._saat() + HAZIR_BEKLEME_SN
            while not self._hazir_mi(self._soket()):
                if surec.poll() is not None or self._saat() > son:
                    self._durdur_kilitli()
                    neden = _neden_bul(self._son_satirlar(sayac))
                    if neden in ("giris_dusmus", "internet_yok"):
                        raise GecitHatasi(503, neden, NEDENLER[neden])
                    raise GecitHatasi(503, "bilinmiyor", "go2rtc açılmadı")
                self._bekle(0.05)
            self._son_etkinlik = self._saat()
            if self._gozcu_acik and (self._gozcu is None
                                     or not self._gozcu.is_alive()):
                self._gozcu = threading.Thread(target=self._gozcu_dongusu,
                                               daemon=True)
                self._gozcu.start()

    def _durdur_kilitli(self):
        surec, self._surec = self._surec, None
        self._izleyiciler.clear()
        self._kare = None
        if surec is not None and surec.poll() is None:
            try:
                surec.terminate()
                try:
                    surec.wait(timeout=3)
                except Exception:
                    surec.kill()
                    surec.wait(timeout=3)
            except OSError:
                pass
        # Ayar dosyasi da silinir: oturum anahtarinin kopyasi yalniz go2rtc
        # calisirken diskte durur (her baslatmada yeniden yazilir).
        for artik in (self._pid_dosyasi(), self._soket(),
                      self._ayar_dosyasi()):
            try:
                artik.unlink()
            except OSError:
                pass
        self._anons_supur(hepsi=True)

    def durdur(self):
        """go2rtc'yi kapatir: kameraya acik baglanti kalmaz."""
        with self._kilit:
            self._durdur_kilitli()

    def bosta_denetle(self):
        """BOSTA_SN saniyedir kimse bir sey istemediyse go2rtc'yi kapatir
        -> kapatildi mi."""
        with self._kilit:
            if not self.calisiyor():
                if self._surec is not None:      # kendiliginden olmus
                    self._durdur_kilitli()
                return False
            if self._saat() - self._son_etkinlik < BOSTA_SN:
                return False
            self._durdur_kilitli()
            return True

    def _gozcu_dongusu(self):
        while self._surec is not None:
            self._bekle(5)
            try:
                self.bosta_denetle()
            except Exception:
                pass

    # -- sabit istekler --

    def _git(self, yontem, yol, zamanasimi, sinir):
        """go2rtc'ye tek istek -> (kod, govde, gunluk sayaci). Baglanti
        kurulamazsa GecitHatasi."""
        self.baslat()
        sayac = self._gunluk_sayaci
        try:
            kod, govde = self._istek(self._soket(), yontem, yol, zamanasimi,
                                     sinir)
        except (OSError, http.client.HTTPException):
            neden = _neden_bul(self._son_satirlar(sayac))
            if neden == "bilinmiyor":
                neden = "uykuda"      # zaman asimi: go2rtc kameradan veri bekliyor
            raise GecitHatasi(504, neden, NEDENLER[neden]) from None
        self._son_etkinlik = self._saat()
        return kod, govde, sayac

    def _basarisiz(self, sayac):
        neden = _neden_bul(self._son_satirlar(sayac))
        return GecitHatasi(502, neden, NEDENLER[neden])

    def kare(self):
        """Tek kare (JPEG bayt)."""
        with self._kare_kilidi:
            if self._kare and self._saat() - self._kare[0] < KARE_ONBELLEK_SN:
                return self._kare[1]
            kod, govde, sayac = self._git(
                "GET", "/api/frame.jpeg?src=" + AKIS, KARE_ZAMANASIMI_SN,
                KARE_SINIRI)
            # go2rtc kamera cevap vermeyince 200 + bos govde de donebiliyor;
            # o yuzden icerige bakilir. Metin yaniti ASLA aktarilmaz.
            if kod != 200 or govde[:3] != b"\xff\xd8\xff":
                raise self._basarisiz(sayac)
            self._kare = (self._saat(), govde)
            return govde

    def _izleyici_say(self):
        an = self._saat()
        for kimlik in [k for k, i in self._izleyiciler.items()
                       if an - i.son > IZLEYICI_OMRU_SN]:
            del self._izleyiciler[kimlik]
        return len(self._izleyiciler)

    def canli_baslat(self):
        """Yeni izleyici -> HLS ana listesi (metin). Liste go2rtc'ninkinden
        AKTARILMAZ, denetlenen iki degerden (kodek, izleyici kimligi)
        yeniden yazilir."""
        with self._kilit:
            if self._izleyici_say() >= IZLEYICI_SINIRI:
                raise GecitHatasi(
                    429, "mesgul", "kamerayı aynı anda en çok %d cihaz "
                    "izleyebilir" % IZLEYICI_SINIRI)
        # go2rtc bu cevabi kameraya baglandiktan sonra verir (anahtar alma +
        # baglanti); tek kareyle ayni sure taninir.
        kod, govde, sayac = self._git(
            "GET", "/api/stream.m3u8?src=%s&mp4" % AKIS, KARE_ZAMANASIMI_SN,
            LISTE_SINIRI)
        eslesme = _ANA_LISTE.search(govde.decode("ascii", "replace")) \
            if kod == 200 else None
        if not eslesme:
            raise self._basarisiz(sayac)
        kodekler, kimlik = eslesme.groups()
        with self._kilit:
            self._izleyiciler[kimlik] = _Izleyici(self._saat())
        return ('#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000,CODECS="%s"\n'
                "hls/playlist.m3u8?id=%s\n" % (kodekler, kimlik))

    def _bitti(self, kimlik=None):
        if kimlik is not None:
            with self._kilit:
                self._izleyiciler.pop(kimlik, None)
        return GecitHatasi(404, "bitti", "yayın kapandı; yeniden aç")

    def _hls_iste(self, yol, kimlik):
        """go2rtc'den HLS verisi -> bayt | None.

        go2rtc veri hazir degilse ~3 sn bekleyip "yok" der; oturum bitmisse
        HEMEN "yok" der. Ikisi sureyle ayirt edilir: None = veri henuz yok
        (beklemeye deger), GecitHatasi = oturum bitmis (izleyici duser)."""
        once = self._saat()
        kod, govde, _ = self._git("GET", yol, PARCA_ZAMANASIMI_SN,
                                  PARCA_SINIRI)
        if kod == 200 and govde:
            return govde
        if self._saat() - once < HIZLI_RET_SN:
            raise self._bitti(kimlik)
        return None

    def _veri_cek(self, kimlik, izleyici, deneme):
        """go2rtc'de biriken siradaki veri (durumlu cekim) -> bayt | None."""
        for _ in range(deneme):
            veri = self._hls_iste("/api/hls/segment.m4s?id=%s&n=%d"
                                  % (kimlik, izleyici.sayac), kimlik)
            if veri is not None:
                return veri
        return None

    def _init_cek(self, kimlik, izleyici):
        yol = "/api/hls/init.mp4?id=" + kimlik
        init = self._hls_iste(yol, kimlik)
        if init is None:
            # Veri henuz akmiyor (yayin yeni basliyor ya da siradaki anahtar
            # kare bekleniyor). go2rtc, 5 sn parca istenmeyen oturumu
            # kapatir: parca isteyerek hem beklenir hem oturum acik tutulur.
            # Gelen veri saklanir, ilk parca istegine o verilir.
            izleyici.bekleyen = self._veri_cek(kimlik, izleyici,
                                               ILK_VERI_DENEME)
            if izleyici.bekleyen is not None:
                init = self._hls_iste(yol, kimlik)
        if init is None:
            raise self._bitti(kimlik)
        return init

    def hls(self, ad, kimlik, sira=None):
        """HLS parcasi -> (icerik turu, bayt). ad: playlist.m3u8 | init.mp4 |
        segment.m4s. Yalniz bizim verdigimiz izleyici kimligi kabul edilir;
        ayni parca numarasi hep ayni baytlari verir (bkz. _Izleyici)."""
        if (ad not in _HLS_TURLERI or not isinstance(kimlik, str)
                or not _KIMLIK.match(kimlik)):
            raise GecitHatasi(404, "yok", "boyle bir yol yok")
        if ad == "segment.m4s":
            if not isinstance(sira, str) or not _SAYI.match(sira):
                raise GecitHatasi(404, "yok", "boyle bir yol yok")
        with self._kilit:
            self._izleyici_say()
            izleyici = self._izleyiciler.get(kimlik)
            if izleyici is None or not self.calisiyor():
                raise self._bitti()
            izleyici.son = self._saat()
            self._son_etkinlik = self._saat()
        if ad == "playlist.m3u8":
            # go2rtc'nin listesiyle ayni bicim; numaralar bizim sayacimizdan.
            n = izleyici.sayac
            return _HLS_TURLERI[ad], (
                "#EXTM3U\n#EXT-X-VERSION:6\n#EXT-X-TARGETDURATION:1\n"
                "#EXT-X-MEDIA-SEQUENCE:%d\n"
                '#EXT-X-MAP:URI="init.mp4?id=%s"\n'
                "#EXTINF:0.500,\nsegment.m4s?id=%s&n=%d\n"
                "#EXTINF:0.500,\nsegment.m4s?id=%s&n=%d\n"
                % (n, kimlik, kimlik, n, kimlik, n + 1)).encode("ascii")
        with izleyici.kilit:
            if ad == "init.mp4":
                if izleyici.init is None:
                    izleyici.init = self._init_cek(kimlik, izleyici)
                return _HLS_TURLERI[ad], izleyici.init
            n = int(sira)
            if n > izleyici.sayac + 1:       # listede hic yer almadi
                raise GecitHatasi(404, "yok", "boyle bir yol yok")
            while izleyici.sayac <= n:
                parca, izleyici.bekleyen = izleyici.bekleyen, None
                if parca is None:
                    parca = self._veri_cek(kimlik, izleyici, PARCA_DENEME)
                if parca is None:
                    raise self._bitti(kimlik)
                izleyici.parcalar[izleyici.sayac] = parca
                izleyici.sayac += 1
                for eski in [k for k in izleyici.parcalar
                             if k < izleyici.sayac - PARCA_ONBELLEGI]:
                    del izleyici.parcalar[eski]
            if n not in izleyici.parcalar:   # cok eski: onbellekten cikti
                raise self._bitti()
            izleyici.son = self._saat()
            return _HLS_TURLERI[ad], izleyici.parcalar[n]

    # -- anons --

    def anons_hazirligi(self):
        """None = anons yapilabilir; yoksa Turkce neden."""
        if tts_komutu(self._ortam) is None:
            return ("bu makinede ses motoru yok (macOS `say`, Linux "
                    "`espeak-ng`, ya da EV_KAMERA_TTS)")
        return self.hazirlik()

    def _anons_dizini(self):
        return self._dizin() / "anons"

    def _anons_supur(self, hepsi=False):
        try:
            dosyalar = list(self._anons_dizini().glob("anons-*"))
        except OSError:
            return
        an = time.time()
        for dosya in dosyalar:
            try:
                if hepsi or an - dosya.stat().st_mtime > ANONS_DOSYA_OMRU_SN:
                    dosya.unlink()
            except OSError:
                pass

    def anons(self, metin):
        """Metni kameranin hoparlorunden soyletir."""
        if not isinstance(metin, str):
            raise GecitHatasi(400, "gecersiz", "anons metni yazı olmalı")
        metin = " ".join(metin.split())
        if not metin or len(metin) > ANONS_SINIRI or any(
                ord(h) < 0x20 or ord(h) == 0x7f for h in metin):
            raise GecitHatasi(400, "gecersiz", "anons metni 1-%d karakter "
                              "olmalı" % ANONS_SINIRI)
        komut = tts_komutu(self._ortam)
        if komut is None:
            raise GecitHatasi(503, "kurulmamis", self.anons_hazirligi())
        if not self._anons_kilidi.acquire(blocking=False):
            raise GecitHatasi(429, "mesgul", "önceki anons bitmedi")
        try:
            an = self._saat()
            if (self._son_anons is not None
                    and an - self._son_anons < ANONS_ARALIGI_SN):
                raise GecitHatasi(429, "mesgul", "önceki anons bitmedi")
            self._girdiler()          # go2rtc yoksa ses uretmeye gerek yok
            dizin = dizin_hazirla(self._anons_dizini())
            self._anons_supur()
            dosya = dizin / ("anons-%s%s" % (secrets.token_hex(8), komut[1]))
            if re.search(r"[\s#]", str(dosya)):
                raise GecitHatasi(503, "kurulmamis", "kamera ayar klasörünün "
                                  "yolunda boşluk ya da # olamaz")
            try:
                self._tts(komut[0], metin, dosya)
            except (OSError, subprocess.SubprocessError):
                raise GecitHatasi(502, "ses", "ses üretilemedi") from None
            os.chmod(str(dosya), 0o600)
            kaynak = "ffmpeg:%s#audio=kamera_opus#input=file" % dosya
            kod, _, sayac = self._git(
                "POST", "/api/streams?dst=%s&src=%s" % (
                    AKIS, quote(kaynak, safe="")),
                KARE_ZAMANASIMI_SN, 256 * 1024)
            if kod != 200:
                raise self._basarisiz(sayac)
            self._son_anons = self._saat()
            # ffmpeg dosyayi gercek zamanli calar; o surede go2rtc kapanmasin.
            self._son_etkinlik = self._saat() + ANONS_SURESI_SN
        finally:
            self._anons_kilidi.release()

    # -- ozet --

    def ozet(self):
        neden = self.hazirlik()
        with self._kilit:
            izleyici = self._izleyici_say()
        return {"kurulu": neden is None, "neden": neden,
                "calisiyor": self.calisiyor(), "izleyici": izleyici,
                "izleyici_siniri": IZLEYICI_SINIRI, "ses": True,
                "bosta_kapanma_sn": BOSTA_SN}


# --- kamera: surucu + gecit + istek dagitimi ---

AYAR_ONBELLEK_SN = 30       # ayarlar Xiaomi bulutundan okunur: seyrek
KAPALI_ONBELLEK_SN = 5      # "kapali" bilgisi cabuk eskir (yeni acilmis olabilir)
EYLEM_GOVDE_SINIRI = 2048
_ACIK_ALANLAR = ("ad", "oda", "tur", "kroki")
YOK = Yanit(404, "application/json", {"hata": "boyle bir yol yok"})


def ayni_kaynak(basliklar):
    """Istek panelin kendi sayfasindan (ya da dogrudan adres cubugundan) mi
    geliyor? Baska bir sitenin sayfasina gomulmus <img>/<video> kamerayi
    tetikleyemesin diye: tarayicinin soyledigi Sec-Fetch-Site (guvenli
    baglamda) ve Referer (duz HTTP'de) denetlenir. Ikisi de yoksa istek
    tarayici disi ya da dogrudan acilmistir; yetki denetimi zaten ayridir."""
    site = (basliklar.get("Sec-Fetch-Site") or "").strip().lower()
    if site and site not in ("same-origin", "none"):
        return False
    kaynak = basliklar.get("Referer")
    if kaynak:
        host = (basliklar.get("Host") or "").strip().lower()
        return bool(host) and urlparse(kaynak).netloc.lower() == host
    return True


def sorgu_coz(yol):
    """Istek yolundaki sorgudan YALNIZ `id` ve `n` (ilk degerleri) alinir;
    baska hicbir parametre kameraya / go2rtc'ye tasinmaz."""
    sorgu = parse_qs(str(yol).partition("?")[2].split("#", 1)[0])
    return {ad: sorgu[ad][0] for ad in ("id", "n") if ad in sorgu}


def kamera_kaydi(cihazlar):
    """Kayittaki ilk kamera -> (kimlik, kayit) | (None, None). Olcu:
    `tur: "kamera"`. Kayit genel kayitta KALIR; kimin gorecegine sunucunun
    gorunumu (`"ozel": true` -> yalniz yonetici / izinli) karar verir."""
    for kimlik, cihaz in cihazlar.items():
        if isinstance(cihaz, dict) and cihaz.get("tur") == "kamera":
            return kimlik, cihaz
    return None, None


def acilista_kur(cihazlar, gizli, suruculer=None, gizli_dosya=None):
    """Sunucu acilisinda tek cagri -> Kamera | None. Kayda DOKUNMAZ; kamera
    kayittaki surucuyu (suruculer[kimlik]) paylasir: tek oturum kilidi, tek
    "giris dusmus" hafizasi. Cikista go2rtc'nin kapanmasini ayarlar."""
    kimlik, cihaz = kamera_kaydi(cihazlar)
    if kimlik is None:
        return None
    deger = cihaz.get("ozel")
    if deger is None or deger is False:
        print("DIKKAT: kamera kaydinda (%s) \"ozel\": true yok — misafir "
              "ve ev halki cihazlari da kamera kartini gorur, ayarlarini "
              "okur ve surucunun her eylemini "
              "calistirabilir: kamerayi uyutma / uyandirma, gece gorusu, "
              "gosterge isigi, hareket algilama. (Goruntu ve /kamera "
              "yollari yine yalniz yonetici / izinli.)"
              % kimlik, file=sys.stderr)
    kamera = Kamera(cihaz, (suruculer or {}).get(kimlik),
                    Gecit(cihaz, gizli_dosya), gizli, kimlik=kimlik)
    cikista_kapat(kamera)
    return kamera


def cikista_kapat(kamera):
    """Ev servisi kapanirken go2rtc de kapansin (Ctrl+C, normal cikis ve
    SIGTERM). SIGKILL'de kalan surec bir sonraki baslatmada temizlenir."""
    import atexit
    atexit.register(kamera.kapat)
    try:
        if signal.getsignal(signal.SIGTERM) is signal.SIG_DFL:
            signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    except (ValueError, OSError):
        pass                      # ana is parcacigi degil


class Kamera:
    """Sunucunun /kamera yollari icin tek giris: istek_isle(). Yetki
    denetimi SUNUCUDA yapilir; buraya gelen istek izinli sayilir."""

    def __init__(self, cihaz, surucu, gecit, gizli=None, saat=time.monotonic,
                 kimlik=None):
        self.kimlik = kimlik        # kayittaki kimligi (sunucu gorunume sorar)
        self._cihaz, self._surucu, self._gecit = cihaz, surucu, gecit
        self._gizli = gizli or {}
        self._saat = saat
        self._ayar = None           # (an, sozluk)
        self._ayar_kilidi = threading.Lock()
        bagla = getattr(surucu, "_yazinca_bagla", None)
        if callable(bagla):
            bagla(self._yazildi)

    @property
    def gecit(self):
        return self._gecit

    def kapat(self):
        self._gecit.durdur()

    def _yazildi(self, ad, deger):
        """Surucu bir ayari yazdi (hangi yoldan olursa olsun: /kamera,
        cihaz karti, rutin, sesli komut): ozet tazelensin; kamera
        uyutulduysa acik yayin baglantisi kalmasin."""
        self._ayar = None
        if ad == "guc" and deger is False:
            self._gecit.durdur()

    # -- sir ayiklama --

    def _temiz(self, hata):
        metin = str(hata) or type(hata).__name__
        sirlar = [str(self._cihaz.get(a)) for a in ("adres", "did", "mac")
                  if self._cihaz.get(a)]
        token_adi = self._cihaz.get("token_adi")
        if token_adi and isinstance(self._gizli.get(token_adi), str):
            sirlar.append(self._gizli[token_adi])
        for sir in sorted(sirlar, key=len, reverse=True):
            if len(sir) >= 4:
                metin = metin.replace(sir, "***")
        return metin[:300]

    # -- ayarlar (surucu) --

    def _ayarlar(self):
        """Surucunun durum()'u (Xiaomi bulutu), onbellekli ->
        {"var", "tur", "neden", "ulasildi", "degerler"}.

        tur: "tamam" | "giris_dusmus" (Xiaomi oturumu dusmus/yok) | "internet_yok"
        (Xiaomi sunucusuna ulasilamadi) | "hata". Ayar okunamazsa kameranin
        agda olup olmadigi yerel selamla ogrenilir (ulasildi)."""
        if self._surucu is None:
            return {"var": False, "tur": "hata", "ulasildi": None,
                    "degerler": None,
                    "neden": "kamera ayarları için sürücü kurulamadı"}
        with self._ayar_kilidi:
            if self._ayar:
                degerler = self._ayar[1]["degerler"]
                # Bulut "ac"i gec yansitabilir: "kapali" bilgisine uzun sure
                # guvenilirse yeni uyanan kameradan goruntu istenemez.
                omur = (KAPALI_ONBELLEK_SN if degerler
                        and degerler.get("acik") is False
                        else AYAR_ONBELLEK_SN)
                if self._saat() - self._ayar[0] < omur:
                    return self._ayar[1]
            from ev import xiaomi_bulut
            from ev.suruculer import miio
            try:
                sonuc = {"var": True, "tur": "tamam", "ulasildi": True,
                         "neden": None, "degerler": self._surucu.durum()}
            except Exception as hata:
                tur = "hata"
                if isinstance(hata, xiaomi_bulut.GirisDusmus):
                    tur = "giris_dusmus"
                elif isinstance(hata, xiaomi_bulut.Ulasilamadi):
                    tur = "internet_yok"
                sonuc = {"var": False, "tur": tur, "ulasildi": None,
                         "degerler": None, "neden": self._temiz(hata)}
                # Kamera agda mi: token/internet istemeyen yerel selam.
                try:
                    self._surucu.saglik()
                    sonuc["ulasildi"] = True
                except miio.MiioUlasilamadi as hata2:
                    sonuc.update(ulasildi=False, neden=self._temiz(hata2))
                except Exception:
                    pass
            self._ayar = (self._saat(), sonuc)
            return sonuc

    def _uykuda_mi(self):
        """Kamera KESIN kapaliysa True (ayar okunabiliyorsa); bilinmiyorsa
        False — o zaman go2rtc denenir."""
        ayar = self._ayarlar()
        return bool(ayar["degerler"]) and ayar["degerler"].get("acik") is False

    def _uyanik_olmali(self):
        if self._uykuda_mi():
            raise GecitHatasi(409, "kapali", "kamera kapalı (uykuda) — önce "
                              "aç")

    # -- ozet --

    def _hal(self, ayar, yayin):
        """-> (durum, neden, izlenebilir). Sira onemli: en kesin bilgi once."""
        if not yayin["kurulu"]:
            return "kurulmamis", yayin["neden"], False
        if ayar["ulasildi"] is False:
            return "ulasilamiyor", ayar["neden"], False
        if ayar["degerler"]:
            if ayar["degerler"].get("acik") is False:
                return "kapali", "kamera kapalı (uykuda)", False
            return "hazir", None, True
        if ayar["tur"] == "internet_yok":
            # Goruntu de her baglantida internetten anahtar ister.
            return "internet_yok", ayar["neden"], False
        if ayar["tur"] == "giris_dusmus":
            return "giris_dusmus", ayar["neden"], True
        return "bilinmiyor", ("kameranın açık olup olmadığı bilinmiyor: "
                              + ayar["neden"]), True

    def ozet(self):
        from ev import panel_bilgi, surucu as surucu_
        ayar = self._ayarlar()
        yayin = self._gecit.ozet()
        durum, neden, izlenebilir = self._hal(ayar, yayin)
        anons_nedeni = self._gecit.anons_hazirligi()
        if anons_nedeni is None and not izlenebilir:
            anons_nedeni = neden
        ozet = {
            "kamera": {a: self._cihaz[a] for a in _ACIK_ALANLAR
                       if a in self._cihaz},
            "durum": durum, "neden": neden, "izlenebilir": izlenebilir,
            "ayarlar": ayar["degerler"],
            "kontrol": {"var": ayar["var"], "tur": ayar["tur"],
                        "neden": None if ayar["var"] else ayar["neden"]},
            "yayin": yayin,
            "anons": {"var": anons_nedeni is None, "neden": anons_nedeni,
                      "en_cok": ANONS_SINIRI},
            "yollar": {"kare": "/kamera/kare.jpg",
                       "canli": "/kamera/canli.m3u8",
                       "eylem": "/kamera/eylem/<ad>",
                       "anons": "/kamera/anons",
                       "yayini_kapat": "/kamera/yayin/kapat"},
            "eylemler": [],
            "panel": {"yoklama_sn": panel_bilgi.yoklama_sn(self._cihaz),
                      "eylemler": {}},
        }
        if self._surucu is not None:
            eylemler = [e for e in surucu_.eylem_listesi(self._surucu)
                        if e["ad"] != "durum"]
            ozet["eylemler"] = eylemler
            ozet["panel"]["eylemler"] = panel_bilgi.eylem_bilgisi(
                self._surucu, eylemler)
        return ozet

    # -- istek dagitimi --

    def istek_isle(self, yontem, yol, sorgu=None, govde=b""):
        """(yontem, "/kamera/...", sorgu sozlugu, govde bayt) -> Yanit.

        Bilinmeyen her sey YOK (sunucunun bilinmeyen yol yanitiyla ayni).
        Hata yanitlari {"hata": cumle, "durum": anahtar}; cumleler sabit ya
        da sirlari ayiklanmis."""
        sorgu = sorgu or {}
        try:
            return self._dagit(yontem, yol, sorgu, govde)
        except GecitHatasi as hata:
            if hata.durum == "yok":
                return YOK
            return Yanit(hata.kod, "application/json",
                         {"hata": hata.mesaj, "durum": hata.durum})

    def _dagit(self, yontem, yol, sorgu, govde):
        if yontem == "GET":
            if yol == "/kamera":
                return Yanit(200, "application/json", self.ozet())
            if yol == "/kamera/kare.jpg":
                self._uyanik_olmali()
                return Yanit(200, "image/jpeg", self._gecit.kare())
            if yol == "/kamera/canli.m3u8":
                self._uyanik_olmali()
                return Yanit(200, "application/vnd.apple.mpegurl",
                             self._gecit.canli_baslat().encode("ascii"))
            if yol.startswith("/kamera/hls/"):
                tip, veri = self._gecit.hls(yol[len("/kamera/hls/"):],
                                            sorgu.get("id"), sorgu.get("n"))
                return Yanit(200, tip, veri)
            return YOK
        if yontem == "POST":
            if yol == "/kamera/anons":
                self._uyanik_olmali()
                self._gecit.anons(self._json(govde).get("metin"))
                return Yanit(200, "application/json", {"tamam": True})
            if yol == "/kamera/yayin/kapat":
                self._gecit.durdur()
                return Yanit(200, "application/json", {"tamam": True})
            if yol.startswith("/kamera/eylem/"):
                return self._eylem(yol[len("/kamera/eylem/"):], govde)
        return YOK

    @staticmethod
    def _json(govde):
        if len(govde) > EYLEM_GOVDE_SINIRI:
            raise GecitHatasi(413, "gecersiz", "govde cok buyuk")
        try:
            cozulen = json.loads(govde.decode("utf-8")) if govde else {}
        except ValueError:
            cozulen = None
        if not isinstance(cozulen, dict):
            raise GecitHatasi(400, "gecersiz", "gecersiz govde")
        return cozulen

    def _eylem(self, ad, govde):
        from ev import surucu as surucu_
        if self._surucu is None or ad == "durum" or ad not in {
                e["ad"] for e in surucu_.eylem_listesi(self._surucu)}:
            return YOK
        deger = self._json(govde).get("deger")
        if not isinstance(deger, (str, int, float, type(None))):
            raise GecitHatasi(400, "gecersiz", "deger sayi ya da metin "
                              "olmali")
        from ev import xiaomi_bulut
        from ev.suruculer import xiaomi_kamera
        try:
            sonuc = self._surucu.eylem(ad, deger)
        except KeyError:
            return YOK
        except xiaomi_kamera.Desteklenmiyor as hata:
            raise GecitHatasi(501, "desteklenmiyor", self._temiz(hata))
        except (ValueError, TypeError) as hata:
            raise GecitHatasi(400, "gecersiz", self._temiz(hata))
        except xiaomi_bulut.GirisDusmus as hata:
            raise GecitHatasi(502, "giris_dusmus", self._temiz(hata))
        except xiaomi_bulut.Ulasilamadi as hata:
            raise GecitHatasi(502, "internet_yok", self._temiz(hata))
        except Exception as hata:
            raise GecitHatasi(502, "kontrol", self._temiz(hata))
        finally:
            self._ayar = None
        if ad == "kapat":
            # Uyuyan kameraya acik yayin baglantisi kalmasin.
            self._gecit.durdur()
        yanit = {"tamam": True}
        if sonuc is not None:
            yanit["sonuc"] = sonuc
        return Yanit(200, "application/json", yanit)
