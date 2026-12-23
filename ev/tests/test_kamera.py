"""Kamera geciti (ev/kamera.py) — hepsi sahte: go2rtc sureci, Unix soketi,
Xiaomi oturumu, ses motoru. Gercek go2rtc / ag / hesap / hoparlor YOK.

Ana sorular:
  - go2rtc'ye yalniz SABIT, izinli istekler mi gidiyor (yol, yayin adi)?
  - go2rtc'nin metin yanitlari (kaynak adresleri, anahtarlar) disari
    siziyor mu?
  - passToken gunluge, hata metnine, yanita giriyor mu; ayar dosyasi 600 mu?
  - kimse izlemiyorken go2rtc kapaniyor mu?
  - go2rtc / oturum yokken net bir Turkce neden var mi?
"""
import json
import os
import re
import signal
import stat
from collections import namedtuple
from urllib.parse import unquote

import pytest

from ev import kamera, surucu, xiaomi_bulut
from ev.suruculer import miio, xiaomi_kamera

PASS_TOKEN = "V1:PASSTOKEN-cok-gizli-0123456789abcdef"
SERVIS_TOKEN = "SERVISTOKEN-gizli-fedcba9876543210"
SSECURITY = "SSECURITY-gizli-aGVsbG8="
KULLANICI = "6001234567"
ADRES = "192.0.2.60"
DID = "1099887766"
MODEL = "chuangmi.camera.061a03"
MIIO_TOKEN = "00112233445566778899aabbccddeeff"

CIHAZ = {"ad": "Salon kamerası", "oda": "salon", "tur": "kamera",
         "surucu": "xiaomi_kamera", "adres": ADRES, "model": MODEL,
         "did": DID, "bolge": "sg", "token_adi": "miio_token_kamera",
         "mac": "AA:BB:CC:DD:EE:FF", "ozel": True, "takma_adlar": []}
GIZLI = {"miio_token_kamera": MIIO_TOKEN}
SIRLAR = (PASS_TOKEN, SERVIS_TOKEN, SSECURITY, KULLANICI, ADRES, DID,
          MIIO_TOKEN, "AA:BB:CC:DD:EE:FF")

Oturum = namedtuple("Oturum",
                    "kullanici_no ssecurity servis_token ajan pass_token")
OTURUM = Oturum(KULLANICI, SSECURITY, SERVIS_TOKEN, "ajan/1", PASS_TOKEN)

JPEG = b"\xff\xd8\xff\xe0" + b"kare" * 50
KIMLIK = "aB3dE6gH"
ANA_LISTE = ('#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=192000,'
             'CODECS="hvc1.1.6.L153.B0,mp4a.40.2"\n'
             "hls/playlist.m3u8?id=%s\n")
ALT_LISTE = ("#EXTM3U\n#EXT-X-VERSION:6\n#EXT-X-TARGETDURATION:1\n"
             "#EXT-X-MEDIA-SEQUENCE:%(n)d\n"
             '#EXT-X-MAP:URI="init.mp4?id=%(k)s"\n'
             "#EXTINF:0.500,\nsegment.m4s?id=%(k)s&n=%(n)d\n"
             "#EXTINF:0.500,\nsegment.m4s?id=%(k)s&n=%(m)d\n")
# go2rtc'nin /api/streams yaniti boyle seyler icerir — ASLA aktarilmamali.
SIZINTI = json.dumps({"producers": [{
    "url": "xiaomi://%s:sg@%s?did=%s&model=%s&client_private=OZELANAHTAR"
           % (KULLANICI, ADRES, DID, MODEL)}]}).encode()

# go2rtc'ye gitmesine izin verilen isteklerin TAMAMI.
IZINLI_ISTEKLER = [
    ("GET", re.compile(r"/api/frame\.jpeg\?src=kamera\Z")),
    ("GET", re.compile(r"/api/stream\.m3u8\?src=kamera&mp4\Z")),
    ("GET", re.compile(r"/api/hls/init\.mp4\?id=[A-Za-z0-9]{8}\Z")),
    ("GET", re.compile(
        r"/api/hls/segment\.m4s\?id=[A-Za-z0-9]{8}&n=[0-9]{1,9}\Z")),
    ("POST", re.compile(
        r"/api/streams\?dst=kamera&src=ffmpeg%3A[A-Za-z0-9%._-]+"
        r"%23audio%3Dkamera_opus%23input%3Dfile\Z")),
]


def izinli_mi(yontem, yol):
    return any(y == yontem and desen.match(yol)
               for y, desen in IZINLI_ISTEKLER)


@pytest.fixture(autouse=True)
def gercek_yasak(monkeypatch, tmp_path):
    """Hicbir test gercek go2rtc'ye, aga, gercek ayar klasorune, gercek
    gizli.json'a ya da hoparlore dokunamaz."""
    def patla(*a, **k):
        raise AssertionError("test gercek kaynaga dokunmaya calisti")
    for ad in ("surec_baslat", "soket_istegi", "soket_acik", "_oturum_oku"):
        monkeypatch.setattr(kamera, ad, patla)
    monkeypatch.setattr(kamera.subprocess, "Popen", patla)
    monkeypatch.setattr(kamera.subprocess, "run", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    ev = tmp_path / "ev"
    ev.mkdir()
    for ad, deger in (("HOME", ev), ("XDG_CONFIG_HOME", ev / "ayar"),
                      ("EV_KAMERA_DIZIN", ev / "k"),
                      ("EV_GO2RTC", ev / "yok" / "go2rtc"),
                      ("EV_FFMPEG", ev / "yok" / "ffmpeg")):
        monkeypatch.setenv(ad, str(deger))
    monkeypatch.delenv("EV_KAMERA_TTS", raising=False)
    # pytest'in gecici klasoru Unix soket yolu icin uzun; sahte sokette
    # onemi yok. Sinirin kendisi ayri testte.
    monkeypatch.setattr(kamera, "SOKET_YOLU_SINIRI", 10000)


class Saat:
    def __init__(self):
        self.an = 1000.0

    def __call__(self):
        return self.an

    def bekle(self, sn):
        self.an += sn


class SahteSurec:
    sayac = 4000

    def __init__(self, komut, ortam, satirlar=(), olu=False):
        SahteSurec.sayac += 1
        self.pid = SahteSurec.sayac
        self.komut, self.ortam = komut, ortam
        self.stderr = [s.encode() + b"\n" for s in satirlar]
        self.bitti = 1 if olu else None
        self.sinyaller = []

    def poll(self):
        return self.bitti

    def terminate(self):
        self.sinyaller.append("term")
        self.bitti = 0

    def kill(self):
        self.sinyaller.append("kill")
        self.bitti = -9

    def wait(self, timeout=None):
        return self.bitti


class Sahne:
    """Sahte dunya: go2rtc ikilisi + sureci + soketi, oturum, ses motoru."""

    def __init__(self, tmp_path, cihaz=CIHAZ, oturum=OTURUM):
        self.kok = tmp_path / "s"
        self.kok.mkdir()
        self.ikili = self._calistirilabilir("go2rtc")
        self.ffmpeg = self._calistirilabilir("ffmpeg")
        self.dizin = self.kok / "k"
        self.ortam = {"HOME": str(self.kok), "EV_GO2RTC": str(self.ikili),
                      "EV_FFMPEG": str(self.ffmpeg),
                      "EV_KAMERA_DIZIN": str(self.dizin),
                      "EV_KAMERA_TTS": "sahte-tts --yaz {cikti}",
                      "PATH": "/usr/bin:/bin"}
        self.saat = Saat()
        self.oturum = oturum
        self.surecler = []
        self.satirlar = []          # yeni surecin stderr'i
        self.olu_basla = False
        self.hazir = True
        self.istekler = []
        self.zamanasimlari = []
        self.yanitlar = {}          # yol oneki -> (kod, govde) | Exception
        self.tts_cagrilari = []
        self.tts_hatasi = None
        self.komut_satirlari = {}   # pid -> metin
        self.oldurulenler = []
        self.gecit = kamera.Gecit(
            cihaz, gizli_dosya=self.kok / "gizli.json", ortam=self.ortam,
            saat=self.saat, bekle=self.saat.bekle,
            surec_baslat=self._surec_baslat, istek=self._istek,
            hazir_mi=lambda soket: self.hazir,
            oturum_oku=lambda dosya: self.oturum, tts=self._tts,
            komut_satiri=lambda pid: self.komut_satirlari.get(pid, ""),
            oldur=self._oldur, gozcu=False)

    def _calistirilabilir(self, ad):
        yol = self.kok / ad
        yol.write_text("#!/bin/sh\n")
        yol.chmod(0o755)
        return yol

    def _surec_baslat(self, komut, ortam):
        surec = SahteSurec(komut, ortam, self.satirlar, self.olu_basla)
        self.surecler.append(surec)
        return surec

    def _istek(self, soket, yontem, yol, zamanasimi, sinir):
        assert str(soket) == str(self.dizin / "go2rtc.sock")
        self.istekler.append((yontem, yol))
        self.zamanasimlari.append(zamanasimi)
        for onek, yanit in self.yanitlar.items():
            if yol.startswith(onek):
                if isinstance(yanit, Exception):
                    raise yanit
                if callable(yanit):
                    return yanit(yol)
                return yanit
        raise AssertionError("beklenmeyen go2rtc istegi: %s %s"
                             % (yontem, yol))

    def _tts(self, komut, metin, cikti):
        self.tts_cagrilari.append((komut, metin, str(cikti)))
        if self.tts_hatasi:
            raise self.tts_hatasi
        with open(cikti, "wb") as f:
            f.write(b"RIFF" + b"\0" * 100)

    def _oldur(self, pid, sinyal):
        self.oldurulenler.append((pid, sinyal))
        self.komut_satirlari.pop(pid, None)

    def canli(self, kimlik=KIMLIK):
        self.yanitlar["/api/stream.m3u8"] = (
            200, (ANA_LISTE % kimlik).encode())
        return self.gecit.canli_baslat()

    def surec_gunlugu(self, *satirlar):
        """Calisan go2rtc'nin stderr'ine satir dusmus gibi."""
        for satir in satirlar:
            self.gecit._gunluk.append(self.gecit._temizle(satir))
            self.gecit._gunluk_sayaci += 1


@pytest.fixture()
def sahne(tmp_path):
    return Sahne(tmp_path)


def sir_yok(metin):
    if isinstance(metin, bytes):
        metin = metin.decode("utf-8", "replace")
    elif not isinstance(metin, str):
        metin = json.dumps(metin, ensure_ascii=False)
    for sir in SIRLAR + ("OZELANAHTAR",):
        assert sir not in metin, "sir sizdi: " + sir[:6]


# --- yollar ---

def test_go2rtc_yolu_ortamdan_ya_da_ev_klasorunden(monkeypatch):
    assert str(kamera.go2rtc_yolu({"EV_GO2RTC": "/x/go2rtc"})) == "/x/go2rtc"
    monkeypatch.setattr(kamera.platform, "system", lambda: "Linux")
    monkeypatch.setattr(kamera.platform, "machine", lambda: "aarch64")
    assert str(kamera.go2rtc_yolu({"HOME": "/ev/a"})) == (
        "/ev/a/.local/opt/go2rtc/go2rtc_linux_arm64")
    monkeypatch.setattr(kamera.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(kamera.platform, "machine", lambda: "x86_64")
    assert kamera.go2rtc_yolu({"HOME": "/ev/a"}).name == "go2rtc_darwin_amd64"


def test_ayar_klasoru_cagri_aninda_cozulur():
    assert str(kamera.dizin_yolu({"HOME": "/ev/a"})) == (
        "/ev/a/.config/ev-kamera")
    assert str(kamera.dizin_yolu({"HOME": "/ev/a", "XDG_CONFIG_HOME": "/c"})
               ) == "/c/ev-kamera"
    assert str(kamera.dizin_yolu({"EV_KAMERA_DIZIN": "/kisa"})) == "/kisa"


# --- go2rtc ayari ---

def ayar():
    return kamera.ayar_uret(CIHAZ, KULLANICI, PASS_TOKEN, "/d/go2rtc.sock",
                            "/usr/bin/ffmpeg")


def test_ayar_ag_kapisi_acmaz():
    a = ayar()
    assert a["api"]["listen"] == ""
    assert a["api"]["unix_listen"] == "/d/go2rtc.sock"
    for bolum in ("rtsp", "webrtc", "srtp"):
        assert a[bolum] == {"listen": ""}


def test_ayar_yalniz_gereken_moduller_ve_yollar():
    a = ayar()
    assert a["app"]["modules"] == ["api", "hls", "mjpeg", "ffmpeg", "exec",
                                   "xiaomi"]
    for tehlikeli in ("webrtc", "rtsp", "ws", "http", "echo", "expr",
                      "debug", "mp4", "homekit", "ngrok", "pinggy"):
        assert tehlikeli not in a["app"]["modules"]
    assert sorted(a["api"]["allow_paths"]) == sorted([
        "/api/frame.jpeg", "/api/stream.m3u8", "/api/hls/init.mp4",
        "/api/hls/segment.m4s", "/api/streams"])
    for yasak in ("/", "/api", "/api/config", "/api/exit", "/api/restart",
                  "/api/ws", "/api/log", "/api/stream.mp4", "/api/webrtc",
                  "/api/xiaomi", "/api/hls/playlist.m3u8"):
        assert yasak not in a["api"]["allow_paths"]
    assert a["exec"]["allow_paths"] == ["/usr/bin/ffmpeg"]


def test_ayar_kaynagi_ve_oturumu():
    a = ayar()
    assert a["streams"] == {"kamera": [
        "xiaomi://%s:sg@%s?did=%s&model=%s" % (KULLANICI, ADRES, DID, MODEL),
        "ffmpeg:kamera#audio=aac"]}
    assert a["xiaomi"] == {KULLANICI: PASS_TOKEN}
    assert a["ffmpeg"]["bin"] == "/usr/bin/ffmpeg"
    assert "libopus" in a["ffmpeg"]["kamera_opus"]
    assert json.loads(json.dumps(a)) == a


@pytest.mark.parametrize("alan,deger", [
    ("adres", "kamera.local"), ("adres", "192.0.2.60#x"),
    ("adres", "192.0.2.60 exec:sh"), ("adres", None),
    ("did", "12&src=exec:sh"), ("did", "12 34"), ("did", "12#x"),
    ("did", ""), ("did", None),
    ("model", "chuangmi camera"), ("model", "x#y.z.w"), ("model", None),
    ("bolge", "xx"), ("bolge", "sg@evil"), ("bolge", None),
])
def test_bozuk_kayit_alani_kaynaga_giremez(alan, deger):
    cihaz = dict(CIHAZ, **{alan: deger})
    with pytest.raises(ValueError) as hata:
        kamera.kaynak_adresi(cihaz, KULLANICI)
    assert alan in str(hata.value)
    sir_yok(str(hata.value))


@pytest.mark.parametrize("kullanici", ["", "abc", "12 34", "1#2", None])
def test_bozuk_kullanici_no_kaynaga_giremez(kullanici):
    with pytest.raises(ValueError):
        kamera.kaynak_adresi(CIHAZ, kullanici)


@pytest.mark.parametrize("token", ["", None, "a b", "a\nb: c", 5])
def test_bozuk_pass_token_ayara_giremez(token):
    with pytest.raises(ValueError) as hata:
        kamera.ayar_uret(CIHAZ, KULLANICI, token, "/d/s", "/usr/bin/ffmpeg")
    assert "pass_token" in str(hata.value)
    if isinstance(token, str) and token:
        assert token not in str(hata.value)


def kip(yol):
    return stat.S_IMODE(os.stat(str(yol)).st_mode)


def test_gizli_yaz_kip_600_ve_eskisinin_ustune(tmp_path):
    dosya = tmp_path / "a.yaml"
    dosya.write_text("eski")
    dosya.chmod(0o644)
    kamera.gizli_yaz(dosya, "yeni")
    assert dosya.read_text() == "yeni" and kip(dosya) == 0o600
    assert not (tmp_path / "a.yaml.yeni").exists()


def test_gizli_yaz_gecici_dosyadaki_baglantiyi_izlemez(tmp_path):
    hedef = tmp_path / "baska"
    hedef.write_text("dokunma")
    (tmp_path / "a.yaml.yeni").symlink_to(hedef)
    kamera.gizli_yaz(tmp_path / "a.yaml", "sir")
    assert hedef.read_text() == "dokunma"


def test_dizin_hazirla_kip_700(tmp_path):
    d = tmp_path / "k"
    d.mkdir(mode=0o755)
    d.chmod(0o755)
    kamera.dizin_hazirla(d)
    assert kip(d) == 0o700
    assert kip(kamera.dizin_hazirla(tmp_path / "x" / "y")) == 0o700


# --- baslatma ---

def test_baslat_ayari_yazar_ve_go2rtcyi_calistirir(sahne, monkeypatch):
    monkeypatch.setenv("COK_GIZLI_ANAHTAR", "ortam-sirri")
    sahne.gecit.baslat()
    ayar_dosyasi = sahne.dizin / "go2rtc.yaml"
    assert kip(sahne.dizin) == 0o700 and kip(ayar_dosyasi) == 0o600
    yazilan = json.loads(ayar_dosyasi.read_text())
    assert yazilan["xiaomi"] == {KULLANICI: PASS_TOKEN}
    assert yazilan["api"]["unix_listen"] == str(sahne.dizin / "go2rtc.sock")
    assert yazilan["ffmpeg"]["bin"] == str(sahne.ffmpeg)
    [surec] = sahne.surecler
    assert surec.komut == [str(sahne.ikili), "-c", str(ayar_dosyasi)]
    # Alt surece ust surecin ortami aktarilmaz.
    assert sorted(surec.ortam) == ["HOME", "PATH"]
    assert "ortam-sirri" not in json.dumps(surec.ortam)
    sir_yok(" ".join(surec.komut) + json.dumps(surec.ortam))
    assert (sahne.dizin / "go2rtc.pid").read_text().strip() == str(surec.pid)
    assert kip(sahne.dizin / "go2rtc.pid") == 0o600
    assert sahne.gecit.calisiyor()


def test_baslat_iki_kez_tek_surec(sahne):
    sahne.gecit.baslat()
    sahne.gecit.baslat()
    assert len(sahne.surecler) == 1


def test_hazirlik_hicbir_sey_baslatmaz(sahne):
    assert sahne.gecit.hazirlik() is None
    assert sahne.surecler == [] and not sahne.dizin.exists()


def kurulmamis(sahne, parca):
    assert parca in sahne.gecit.hazirlik()
    sir_yok(sahne.gecit.hazirlik())
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.kare()
    assert hata.value.durum == "kurulmamis" and hata.value.kod == 503
    assert parca in hata.value.mesaj
    sir_yok(hata.value.mesaj)
    assert sahne.surecler == [] and sahne.istekler == []


def test_go2rtc_yoksa_net_neden(sahne):
    sahne.ikili.unlink()
    kurulmamis(sahne, "go2rtc kurulu değil")


def test_go2rtc_calistirilamiyorsa_net_neden(sahne):
    sahne.ikili.chmod(0o644)
    kurulmamis(sahne, "go2rtc kurulu değil")


def test_ffmpeg_yoksa_net_neden(sahne):
    sahne.ffmpeg.unlink()
    kurulmamis(sahne, "ffmpeg bulunamadı")


def test_oturum_yoksa_net_neden(sahne):
    sahne.oturum = None
    kurulmamis(sahne, "kayıtlı Xiaomi oturumu yok")
    assert "ev.arac.xiaomi_token" in sahne.gecit.hazirlik()


def test_oturumda_pass_token_yoksa_net_neden(sahne):
    sahne.oturum = OTURUM._replace(pass_token="")
    kurulmamis(sahne, "pass_token")


def test_oturum_okuyucu_patlarsa_sir_sizmaz(tmp_path):
    sahne = Sahne(tmp_path)

    def patla(dosya):
        raise RuntimeError("bozuk: " + PASS_TOKEN)
    sahne.gecit._oturum_oku = patla
    kurulmamis(sahne, "kayıtlı Xiaomi oturumu yok")


@pytest.mark.parametrize("alan", ["did", "bolge", "adres", "model"])
def test_kayit_eksikse_net_neden(tmp_path, alan):
    cihaz = {k: v for k, v in CIHAZ.items() if k != alan}
    sahne = Sahne(tmp_path, cihaz=cihaz)
    kurulmamis(sahne, alan)


def test_soket_yolu_uzunsa_net_neden(sahne, monkeypatch):
    monkeypatch.setattr(kamera, "SOKET_YOLU_SINIRI", 20)
    kurulmamis(sahne, "çok uzun")


def test_yolda_bosluk_varsa_net_neden(tmp_path):
    sahne = Sahne(tmp_path)
    yeni = sahne.kok / "go 2rtc"
    sahne.ikili.rename(yeni)
    sahne.ortam["EV_GO2RTC"] = str(yeni)
    kurulmamis(sahne, "boşluk")


def test_go2rtc_hemen_olurse_hata_ve_temizlik(sahne):
    sahne.olu_basla = True
    sahne.hazir = False
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.baslat()
    assert hata.value.kod == 503
    sir_yok(hata.value.mesaj)
    assert not sahne.gecit.calisiyor()
    assert not (sahne.dizin / "go2rtc.pid").exists()


def test_go2rtc_soketi_acmazsa_durdurulur(sahne):
    sahne.hazir = False
    with pytest.raises(kamera.GecitHatasi):
        sahne.gecit.baslat()
    assert sahne.surecler[0].sinyaller == ["term"]
    assert not sahne.gecit.calisiyor()


def test_gunlukteki_sirlar_ayiklanir(sahne):
    sahne.satirlar = [
        "INF [xiaomi] login userId=%s passToken=%s" % (KULLANICI, PASS_TOKEN),
        "WRN dial xiaomi://%s:sg@%s?did=%s&client_private=OZELANAHTAR&x=1"
        % (KULLANICI, ADRES, DID),
        "ERR serviceToken=%s ssecurity=%s" % (SERVIS_TOKEN, SSECURITY)]
    sahne.gecit.baslat()
    sahne.gecit._gunluk_oku(sahne.surecler[0])     # okuyucuyla ayni is
    assert len(sahne.gecit._gunluk) >= 3
    sir_yok("\n".join(sahne.gecit._gunluk))


def test_eski_go2rtc_ancak_bizimse_oldurulur(sahne):
    sahne.dizin.mkdir(mode=0o700)
    (sahne.dizin / "go2rtc.pid").write_text("7777\n")
    (sahne.dizin / "go2rtc.sock").write_text("")
    sahne.komut_satirlari[7777] = "%s -c %s" % (
        sahne.ikili, sahne.dizin / "go2rtc.yaml")
    sahne.gecit.baslat()
    assert sahne.oldurulenler == [(7777, signal.SIGTERM)]
    assert (sahne.dizin / "go2rtc.pid").read_text().strip() == str(
        sahne.surecler[0].pid)


@pytest.mark.parametrize("satir", [
    "", "/usr/bin/vim notlar.txt", "/baska/go2rtc -c /baska/go2rtc.yaml"])
def test_pid_baska_surece_gecmisse_dokunulmaz(sahne, satir):
    sahne.dizin.mkdir(mode=0o700)
    (sahne.dizin / "go2rtc.pid").write_text("7777\n")
    sahne.komut_satirlari[7777] = satir
    sahne.gecit.baslat()
    assert sahne.oldurulenler == []


@pytest.mark.parametrize("icerik", ["", "abc", "0", "1", "-5"])
def test_bozuk_pid_dosyasi_kimseyi_oldurmez(sahne, icerik):
    sahne.dizin.mkdir(mode=0o700)
    (sahne.dizin / "go2rtc.pid").write_text(icerik)
    sahne.komut_satirlari[1] = "%s -c %s" % (
        sahne.ikili, sahne.dizin / "go2rtc.yaml")
    sahne.gecit.baslat()
    assert sahne.oldurulenler == []


# --- tek kare ---

def test_kare_sabit_istek_ve_jpeg(sahne):
    sahne.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    assert sahne.gecit.kare() == JPEG
    assert sahne.istekler == [("GET", "/api/frame.jpeg?src=kamera")]


def test_kare_kisa_onbellek_tek_cekim(sahne):
    sahne.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    sahne.gecit.kare()
    sahne.gecit.kare()
    assert len(sahne.istekler) == 1
    sahne.saat.an += kamera.KARE_ONBELLEK_SN + 0.1
    sahne.gecit.kare()
    assert len(sahne.istekler) == 2


@pytest.mark.parametrize("kod,govde", [
    (200, b""), (200, SIZINTI), (500, SIZINTI), (404, b"404 page not found"),
    (200, b"<html>go2rtc</html>")])
def test_kare_jpeg_degilse_aktarilmaz(sahne, kod, govde):
    sahne.yanitlar["/api/frame.jpeg"] = (kod, govde)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.kare()
    assert hata.value.kod == 502
    sir_yok(hata.value.mesaj)
    assert "go2rtc" not in hata.value.mesaj and "producers" not in (
        hata.value.mesaj)


@pytest.mark.parametrize("satir,durum", [
    ("WRN [streams] start producer error=\"miss: read media: cs2: read tcp "
     "192.0.2.5:5000->192.0.2.60:20166: i/o timeout\"", "uykuda"),
    ("ERR probe: no video", "uykuda"),
    ("ERR xiaomi: 401 Unauthorized", "giris_dusmus"),
    ("ERR Get \"https://sg.api.io.mi.com/app/v2/x\": dial tcp: lookup "
     "sg.api.io.mi.com: no such host", "internet_yok"),
    ("ERR baska bir sey", "bilinmiyor")])
def test_kare_gelmezse_neden_gunlukten(sahne, satir, durum):
    sahne.gecit.baslat()

    def yanitla(*a):
        sahne.surec_gunlugu(satir)
        return 500, b"hata"
    sahne.gecit._istek = lambda soket, yontem, yol, z, s: yanitla()
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.kare()
    assert hata.value.durum == durum
    assert hata.value.mesaj == kamera.NEDENLER[durum]
    sir_yok(hata.value.mesaj)


def test_eski_gunluk_satiri_yeni_hatanin_nedeni_sayilmaz(sahne):
    sahne.gecit.baslat()
    sahne.surec_gunlugu("ERR xiaomi: 401 Unauthorized")     # onceki istek
    sahne.yanitlar["/api/frame.jpeg"] = (500, b"")
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.kare()
    assert hata.value.durum == "bilinmiyor"


def test_go2rtc_cevap_vermezse_uykuda_sayilir(sahne):
    sahne.yanitlar["/api/frame.jpeg"] = TimeoutError("timed out " + ADRES)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.kare()
    assert (hata.value.kod, hata.value.durum) == (504, "uykuda")
    sir_yok(hata.value.mesaj)


# --- canli yayin (HLS) ---

def test_canli_ana_liste_yeniden_yazilir(sahne):
    liste = sahne.canli()
    assert sahne.istekler == [("GET", "/api/stream.m3u8?src=kamera&mp4")]
    assert liste.split("\n") == [
        "#EXTM3U",
        '#EXT-X-STREAM-INF:BANDWIDTH=2000000,'
        'CODECS="hvc1.1.6.L153.B0,mp4a.40.2"',
        "hls/playlist.m3u8?id=" + KIMLIK, ""]


@pytest.mark.parametrize("govde", [
    b"", SIZINTI, b"#EXTM3U\nhttp://kotu.example/x.m3u8\n",
    b'#EXTM3U\n#EXT-X-STREAM-INF:CODECS="a"\nhls/playlist.m3u8?id=kisa\n',
    b'#EXTM3U\n#EXT-X-STREAM-INF:CODECS="a"\n'
    b"hls/playlist.m3u8?id=aB3dE6gH&src=baska\n",
    b'#EXTM3U\n#EXT-X-STREAM-INF:CODECS="a\nX"\nhls/playlist.m3u8?id=aB3dE6gH'
    b"\n"])
def test_canli_beklenmeyen_ana_liste_aktarilmaz(sahne, govde):
    sahne.yanitlar["/api/stream.m3u8"] = (200, govde)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.canli_baslat()
    sir_yok(hata.value.mesaj)
    assert sahne.gecit.ozet()["izleyici"] == 0


def test_izleyici_siniri(sahne):
    for i in range(kamera.IZLEYICI_SINIRI):
        sahne.canli("izleyic%d" % i)
    istek_sayisi = len(sahne.istekler)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.canli("fazladan")
    assert hata.value.kod == 429
    assert len(sahne.istekler) == istek_sayisi      # go2rtc'ye gitmedi
    # Parca istemeyi birakan izleyici dusmus sayilir, yer acilir.
    sahne.saat.an += kamera.IZLEYICI_OMRU_SN + 1
    sahne.canli("yenigeln")
    assert sahne.gecit.ozet()["izleyici"] == 1


def parcali(sahne):
    """go2rtc gibi: her parca istegi, numarasina bakmadan, SIRADAKI veriyi
    verir (durumlu). Donen liste cekilenleri tutar."""
    cekilen = []

    def ver(yol):
        cekilen.append(yol)
        return 200, b"veri-%d" % (len(cekilen) - 1)
    sahne.yanitlar["/api/hls/segment.m4s"] = ver
    sahne.yanitlar["/api/hls/init.mp4"] = (200, b"\0\0\0\x1cftyp")
    return cekilen


def test_hls_parcalari_sabit_yollarla(sahne):
    sahne.canli()
    parcali(sahne)
    tip, veri = sahne.gecit.hls("playlist.m3u8", KIMLIK)
    assert tip == "application/vnd.apple.mpegurl"
    assert veri.decode() == ALT_LISTE % {"k": KIMLIK, "n": 0, "m": 1}
    assert sahne.gecit.hls("init.mp4", KIMLIK) == (
        "video/mp4", b"\0\0\0\x1cftyp")
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0") == (
        "video/iso.segment", b"veri-0")
    # Liste go2rtc'den istenmez (bizim sayacimizdan yazilir).
    assert sahne.istekler[1:] == [
        ("GET", "/api/hls/init.mp4?id=" + KIMLIK),
        ("GET", "/api/hls/segment.m4s?id=%s&n=0" % KIMLIK)]


def test_hls_ayni_parca_hep_ayni_baytlar(sahne):
    """Chrome'un yerlesik HLS'i ilk parcayi iki kez ister; go2rtc ikincide
    BASKA veri verirdi. Gecit numarasiyla saklar: tek cekim, ayni bayt."""
    sahne.canli()
    cekilen = parcali(sahne)
    ilk = sahne.gecit.hls("segment.m4s", KIMLIK, "0")
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0") == ilk
    assert sahne.gecit.hls("init.mp4", KIMLIK) == sahne.gecit.hls(
        "init.mp4", KIMLIK)
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "1")[1] == b"veri-1"
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0") == ilk
    assert len(cekilen) == 2
    assert [y for _, y in sahne.istekler].count(
        "/api/hls/init.mp4?id=" + KIMLIK) == 1
    # Liste cekilen parca sayisini izler: siradaki iki numara.
    assert sahne.gecit.hls("playlist.m3u8", KIMLIK)[1].decode() == (
        ALT_LISTE % {"k": KIMLIK, "n": 2, "m": 3})


def test_hls_listedeki_ikinci_parca_once_istenirse_sira_bozulmaz(sahne):
    sahne.canli()
    cekilen = parcali(sahne)
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "1")[1] == b"veri-1"
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0")[1] == b"veri-0"
    assert cekilen == ["/api/hls/segment.m4s?id=%s&n=0" % KIMLIK,
                       "/api/hls/segment.m4s?id=%s&n=1" % KIMLIK]


def test_hls_listede_olmayan_ileri_numara_go2rtcye_gitmez(sahne):
    sahne.canli()
    cekilen = parcali(sahne)
    for sira in ("2", "7", "999999999"):
        with pytest.raises(kamera.GecitHatasi) as hata:
            sahne.gecit.hls("segment.m4s", KIMLIK, sira)
        assert hata.value.kod == 404
    assert cekilen == []


def gec_gelen(sahne, onek, yanitlar):
    """go2rtc gibi: veri hazir degilse ~3 sn bekleyip 404 der (saat ilerler);
    `yanitlar` sirayla tuketilir: None = bekleyip 404, bayt = veri."""
    kuyruk = list(yanitlar)

    def ver(yol):
        yanit = kuyruk.pop(0)
        if yanit is None:
            sahne.saat.an += 3.0
            return 404, b"404 page not found"
        return 200, yanit
    sahne.yanitlar[onek] = ver
    return kuyruk


def test_canli_baslangici_tek_kare_kadar_bekler(sahne):
    """go2rtc ana listeyi kameraya baglandiktan sonra verir (anahtar alma +
    baglanti): kisa zaman asimi "uykuda" yanlis alarmi olurdu."""
    sahne.canli()
    assert sahne.zamanasimlari == [kamera.KARE_ZAMANASIMI_SN]
    assert kamera.KARE_ZAMANASIMI_SN >= 20


def test_hls_ilk_veri_gec_gelirse_beklenir(sahne):
    """Yayin yeni basliyor / siradaki anahtar kare bekleniyor: go2rtc init
    icin 3 sn bekleyip "yok" der. Gecit parca isteyerek bekler (go2rtc
    oturumu 5 sn parca istenmezse kapanir), gelen ilk veriyi saklar."""
    sahne.canli()
    gec_gelen(sahne, "/api/hls/init.mp4", [None, b"INIT"])
    gec_gelen(sahne, "/api/hls/segment.m4s", [None, b"ilk-veri", b"ikinci"])
    assert sahne.gecit.hls("init.mp4", KIMLIK) == ("video/mp4", b"INIT")
    assert [y for _, y in sahne.istekler[1:]] == [
        "/api/hls/init.mp4?id=" + KIMLIK,
        "/api/hls/segment.m4s?id=%s&n=0" % KIMLIK,
        "/api/hls/segment.m4s?id=%s&n=0" % KIMLIK,
        "/api/hls/init.mp4?id=" + KIMLIK]
    # Beklerken cekilen veri kaybolmaz: liste 0'dan baslar, 0. parca odur.
    assert sahne.gecit.hls("playlist.m3u8", KIMLIK)[1].decode() == (
        ALT_LISTE % {"k": KIMLIK, "n": 0, "m": 1})
    onceki = len(sahne.istekler)
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0")[1] == b"ilk-veri"
    assert len(sahne.istekler) == onceki            # yeniden cekilmedi
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "1")[1] == b"ikinci"
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0")[1] == b"ilk-veri"


def test_hls_ilk_veri_hic_gelmezse_sinirli_bekler(sahne):
    sahne.canli()
    gec_gelen(sahne, "/api/hls/init.mp4", [None])
    gec_gelen(sahne, "/api/hls/segment.m4s", [None] * 10)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls("init.mp4", KIMLIK)
    assert (hata.value.kod, hata.value.durum) == (404, "bitti")
    assert len(sahne.istekler) == 1 + 1 + kamera.ILK_VERI_DENEME
    assert sahne.gecit.ozet()["izleyici"] == 0


def test_hls_go2rtc_hemen_yok_derse_beklenmez(sahne):
    """Oturum go2rtc'de bitmis: aninda "yok" gelir -> tek istek, izleyici
    duser (dongu yok)."""
    sahne.canli()
    sahne.yanitlar["/api/hls/init.mp4"] = (404, b"404 page not found")
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls("init.mp4", KIMLIK)
    assert hata.value.durum == "bitti"
    assert len(sahne.istekler) == 2
    assert sahne.gecit.ozet()["izleyici"] == 0


def test_hls_akis_bir_kez_takilirsa_parca_beklenir(sahne):
    sahne.canli()
    gec_gelen(sahne, "/api/hls/segment.m4s", [b"a", None, b"b", None, None])
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "0")[1] == b"a"
    assert sahne.gecit.hls("segment.m4s", KIMLIK, "1")[1] == b"b"
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls("segment.m4s", KIMLIK, "2")
    assert hata.value.durum == "bitti"
    assert sahne.gecit.ozet()["izleyici"] == 0


def test_hls_eski_parca_onbellekten_cikar(sahne):
    sahne.canli()
    cekilen = parcali(sahne)
    for n in range(kamera.PARCA_ONBELLEGI + 3):
        sahne.gecit.hls("segment.m4s", KIMLIK, str(n))
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls("segment.m4s", KIMLIK, "0")
    assert (hata.value.kod, hata.value.durum) == (404, "bitti")
    assert len(cekilen) == kamera.PARCA_ONBELLEGI + 3
    izleyici = sahne.gecit._izleyiciler[KIMLIK]
    assert len(izleyici.parcalar) == kamera.PARCA_ONBELLEGI
    # Geride kalan izleyici dusmez; siradaki parcayla surer.
    assert sahne.gecit.hls("segment.m4s", KIMLIK, str(
        kamera.PARCA_ONBELLEGI + 3))[1].startswith(b"veri-")


@pytest.mark.parametrize("ad,kimlik,sira", [
    ("playlist.m3u8", "bilinmez", None),            # bizim vermedigimiz
    ("playlist.m3u8", KIMLIK + "&src=baska", None),
    ("playlist.m3u8", "../../x", None),
    ("playlist.m3u8", "", None), ("playlist.m3u8", None, None),
    ("playlist.m3u8", KIMLIK + "\n", None),
    ("segment.m4s", KIMLIK, None), ("segment.m4s", KIMLIK, "-1"),
    ("segment.m4s", KIMLIK, "7&src=x"), ("segment.m4s", KIMLIK, "7\n"),
    ("segment.m4s", KIMLIK, "1" * 10),
    ("segment.ts", KIMLIK, "1"), ("../config", KIMLIK, None),
    ("playlist.m3u8/../../config", KIMLIK, None), ("", KIMLIK, None),
    ("init.mp4?src=x", KIMLIK, None)])
def test_hls_bozuk_istek_go2rtcye_gitmez(sahne, ad, kimlik, sira):
    sahne.canli()
    onceki = len(sahne.istekler)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls(ad, kimlik, sira)
    assert hata.value.kod == 404
    assert len(sahne.istekler) == onceki


def test_hls_yayin_yokken_go2rtc_baslatilmaz(sahne):
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls("playlist.m3u8", KIMLIK)
    assert hata.value.kod == 404
    assert sahne.surecler == []


def test_hls_go2rtc_oturumu_bittiyse_izleyici_duser(sahne):
    sahne.canli()
    sahne.yanitlar["/api/hls/segment.m4s"] = (404, SIZINTI)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.hls("segment.m4s", KIMLIK, "0")
    assert (hata.value.kod, hata.value.durum) == (404, "bitti")
    sir_yok(hata.value.mesaj)
    assert sahne.gecit.ozet()["izleyici"] == 0


# --- bosta kapanma ---

def test_bostayken_go2rtc_kapatilir(sahne):
    sahne.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    sahne.gecit.kare()
    sahne.saat.an += kamera.BOSTA_SN - 1
    assert sahne.gecit.bosta_denetle() is False and sahne.gecit.calisiyor()
    sahne.saat.an += 2
    assert sahne.gecit.bosta_denetle() is True
    assert not sahne.gecit.calisiyor()
    assert sahne.surecler[0].sinyaller == ["term"]
    assert not (sahne.dizin / "go2rtc.pid").exists()
    # Oturum anahtarinin kopyasi go2rtc kapaninca diskte kalmaz.
    assert not (sahne.dizin / "go2rtc.yaml").exists()


def test_izleme_surdukce_kapanmaz(sahne):
    sahne.canli()
    sahne.yanitlar["/api/hls/segment.m4s"] = (200, b"x")
    for n in range(40):
        sahne.saat.an += 5
        sahne.gecit.hls("segment.m4s", KIMLIK, str(n))
        assert sahne.gecit.bosta_denetle() is False
    assert sahne.gecit.calisiyor()


def test_durdur_baglantiyi_ve_izleyicileri_kapatir(sahne):
    sahne.canli()
    sahne.gecit.durdur()
    assert not sahne.gecit.calisiyor()
    assert sahne.gecit.ozet()["izleyici"] == 0
    with pytest.raises(kamera.GecitHatasi):
        sahne.gecit.hls("playlist.m3u8", KIMLIK)
    assert len(sahne.surecler) == 1                 # yeniden baslatmadi


def test_inatci_surec_zorla_kapatilir(sahne):
    sahne.gecit.baslat()
    surec = sahne.surecler[0]

    def bekle(timeout=None):
        if surec.bitti == 0:
            surec.bitti = None
            raise TimeoutError("kapanmadi")
        return surec.bitti
    surec.wait = bekle
    sahne.gecit.durdur()
    assert surec.sinyaller == ["term", "kill"]


def test_kendiliginden_olen_surec_temizlenir_ve_yeniden_baslar(sahne):
    sahne.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    sahne.gecit.kare()
    sahne.surecler[0].bitti = 2
    assert sahne.gecit.bosta_denetle() is False
    assert not (sahne.dizin / "go2rtc.pid").exists()
    sahne.gecit.kare()
    assert len(sahne.surecler) == 2


# --- anons ---

def test_anons_sesi_uretir_ve_kameraya_calar(sahne):
    sahne.yanitlar["/api/streams"] = (200, SIZINTI)
    assert sahne.gecit.anons("  Yemek   hazır  ") is None
    [(komut, metin, cikti)] = sahne.tts_cagrilari
    assert metin == "Yemek hazır"
    assert komut == ["sahte-tts", "--yaz", "{cikti}"]
    assert "Yemek" not in " ".join(komut)
    assert cikti.startswith(str(sahne.dizin / "anons" / "anons-"))
    assert kip(sahne.dizin / "anons") == 0o700 and kip(cikti) == 0o600
    [(yontem, yol)] = sahne.istekler
    assert yontem == "POST"
    assert yol.startswith("/api/streams?dst=kamera&src=")
    assert unquote(yol.split("&src=", 1)[1]) == (
        "ffmpeg:%s#audio=kamera_opus#input=file" % cikti)
    assert izinli_mi(yontem, yol)


@pytest.mark.parametrize("metin", [
    "", "   ", "a" * (kamera.ANONS_SINIRI + 1), None, 5, ["a"], {"a": 1},
    "zil\x07", "a\x00b"])
def test_anons_gecersiz_metin(sahne, metin):
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.anons(metin)
    assert hata.value.kod == 400
    assert sahne.tts_cagrilari == [] and sahne.surecler == []


def test_anons_ust_uste_yapilamaz(sahne):
    sahne.yanitlar["/api/streams"] = (200, b"{}")
    sahne.gecit.anons("bir")
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.anons("iki")
    assert hata.value.kod == 429
    sahne.saat.an += kamera.ANONS_ARALIGI_SN + 0.1
    sahne.gecit.anons("uc")
    assert [m for _, m, _ in sahne.tts_cagrilari] == ["bir", "uc"]


def test_anons_ses_motoru_yoksa_net_neden(sahne, monkeypatch):
    del sahne.ortam["EV_KAMERA_TTS"]
    monkeypatch.setattr(kamera.platform, "system", lambda: "Linux")
    monkeypatch.setattr(kamera.shutil, "which", lambda *a, **k: None)
    assert "ses motoru yok" in sahne.gecit.anons_hazirligi()
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.anons("merhaba")
    assert hata.value.durum == "kurulmamis"
    assert "ses motoru yok" in hata.value.mesaj


def test_anons_ses_uretilemezse_go2rtcye_gidilmez(sahne):
    sahne.tts_hatasi = OSError("say: " + PASS_TOKEN)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.anons("merhaba")
    assert hata.value.durum == "ses"
    sir_yok(hata.value.mesaj)
    assert sahne.istekler == []


def test_anons_go2rtc_reddederse_yaniti_sizmaz(sahne):
    sahne.yanitlar["/api/streams"] = (500, SIZINTI)
    with pytest.raises(kamera.GecitHatasi) as hata:
        sahne.gecit.anons("merhaba")
    assert hata.value.kod == 502
    sir_yok(hata.value.mesaj)


def test_anons_calarken_go2rtc_kapanmaz_sonra_kapanir(sahne):
    sahne.yanitlar["/api/streams"] = (200, b"{}")
    sahne.gecit.anons("merhaba")
    sahne.saat.an += kamera.BOSTA_SN + 1
    assert sahne.gecit.bosta_denetle() is False
    sahne.saat.an += kamera.ANONS_SURESI_SN
    assert sahne.gecit.bosta_denetle() is True
    assert list((sahne.dizin / "anons").glob("anons-*")) == []


def test_tts_komutu_secimi():
    def bul(*adlar):
        return lambda ad, **k: "/usr/bin/" + ad if ad in adlar else None
    assert kamera.tts_komutu({"EV_KAMERA_TTS": "piper -f {cikti}"}) == (
        ["piper", "-f", "{cikti}"], ".wav")
    komut, uzanti = kamera.tts_komutu({}, sistem="Darwin", bul=bul("say"))
    # -o olmadan `say` hoparlorden KONUSUR; dosyaya yazmali.
    assert komut == ["say", "-v", "Yelda", "-o", "{cikti}"]
    assert uzanti == ".aiff"
    assert kamera.tts_komutu({"EV_KAMERA_TTS_SES": "Cem"}, sistem="Darwin",
                             bul=bul("say"))[0][2] == "Cem"
    assert kamera.tts_komutu({}, sistem="Linux", bul=bul("espeak-ng")) == (
        ["espeak-ng", "-v", "tr", "--stdin", "-w", "{cikti}"], ".wav")
    assert kamera.tts_komutu({}, sistem="Linux", bul=bul()) is None
    assert kamera.tts_komutu({}, sistem="Darwin", bul=bul("espeak-ng"))[0][
        0] == "espeak-ng"


def test_tts_metni_komut_satirina_degil_stdine_verir(tmp_path, monkeypatch):
    cikti = tmp_path / "a.wav"
    cagrilar = []

    def kos(komut, **k):
        cagrilar.append((komut, k))
        cikti.write_bytes(b"x" * 100)
    monkeypatch.setattr(kamera.subprocess, "run", kos)
    kamera.tts_calistir(["say", "-o", "{cikti}"], "gizli söz", cikti)
    [(komut, k)] = cagrilar
    assert komut == ["say", "-o", str(cikti)]
    assert "gizli" not in " ".join(komut)
    assert k["input"] == "gizli söz".encode("utf-8")
    assert k["check"] is True and k["timeout"] > 0
    assert "shell" not in k


def test_tts_dosya_uretmezse_ya_da_yer_tutucu_yoksa_hata(tmp_path,
                                                        monkeypatch):
    monkeypatch.setattr(kamera.subprocess, "run", lambda *a, **k: None)
    with pytest.raises(OSError):
        kamera.tts_calistir(["say", "-o", "{cikti}"], "x",
                            tmp_path / "yok.wav")
    with pytest.raises(OSError):
        kamera.tts_calistir(["say"], "x", tmp_path / "yok.wav")


# --- genel: go2rtc'ye giden HER istek izinli listeden ---

def test_butun_islemlerde_yalniz_izinli_istekler_gider(sahne):
    sahne.yanitlar.update({
        "/api/frame.jpeg": (200, JPEG),
        "/api/hls/init.mp4": (200, b"i"),
        "/api/hls/segment.m4s": (200, b"s"),
        "/api/streams": (200, b"{}")})
    sahne.gecit.kare()
    sahne.canli()
    sahne.gecit.hls("playlist.m3u8", KIMLIK)
    sahne.gecit.hls("init.mp4", KIMLIK)
    sahne.gecit.hls("segment.m4s", KIMLIK, "0")
    sahne.gecit.hls("segment.m4s", KIMLIK, "1")
    sahne.gecit.anons("deneme")
    assert len(sahne.istekler) == 6
    for yontem, yol in sahne.istekler:
        assert izinli_mi(yontem, yol), (yontem, yol)
    yollar = " ".join(yol for _, yol in sahne.istekler)
    for yasak in ("/api/config", "/api/exit", "/api/restart", "/api/ws",
                  "exec%3A", "exec:", "echo", "expr", "rtsp", "webrtc"):
        assert yasak not in yollar
    # src yalniz iki yerde: sabit yayin adi ve anons dosyasi.
    assert yollar.count("src=kamera") == 2 and yollar.count("src=") == 3


def test_ozet(sahne):
    ozet = sahne.gecit.ozet()
    assert ozet == {"kurulu": True, "neden": None, "calisiyor": False,
                    "izleyici": 0, "izleyici_siniri": kamera.IZLEYICI_SINIRI,
                    "ses": True, "bosta_kapanma_sn": kamera.BOSTA_SN}
    assert sahne.surecler == []


# --- kayittaki kamera ---

def test_kamera_kaydi_ilk_kamerayi_bulur_kayda_dokunmaz():
    cihazlar = {"lamba": {"ad": "Lamba", "tur": "isik"},
                "bozuk": "metin",
                "kamera": dict(CIHAZ),
                "ikinci": dict(CIHAZ, ad="Ikinci")}
    once = repr(cihazlar)
    kimlik, kayit_ = kamera.kamera_kaydi(cihazlar)
    assert kimlik == "kamera" and kayit_ is cihazlar["kamera"]
    assert repr(cihazlar) == once
    assert kamera.kamera_kaydi({"lamba": {"tur": "isik"}}) == (None, None)
    assert kamera.kamera_kaydi({}) == (None, None)


def test_gecit_kaydin_kendisini_tutar_onarilan_adres_gecer(sahne):
    """Adres onarimi kaydi YERINDE duzeltir; gecit kopya tutarsa bir
    sonraki baslatma eski adrese giderdi."""
    kayit_ = dict(CIHAZ)
    gecit = kamera.Gecit(kayit_, gozcu=False)
    assert gecit._cihaz is kayit_
    kayit_["adres"] = "192.0.2.99"
    assert "192.0.2.99" in kamera.kaynak_adresi(gecit._cihaz, "123")


# --- Kamera: surucu + gecit + istek dagitimi ---

class SahteSurucu(surucu.Surucu):
    """Kamera surucusunun yerine: cagrilari kaydeder."""

    EYLEM_BILGI = xiaomi_kamera.XiaomiKamera.EYLEM_BILGI

    def __init__(self):
        super().__init__(CIHAZ, GIZLI)
        self.cagrilar = []
        self.deger = {"acik": True, "gece_gorusu": "otomatik",
                      "gosterge": True, "hareket_algilama": False}
        self.hata = None
        self.saglik_hatasi = None

    def _dene(self):
        if self.hata:
            raise self.hata

    def ac(self):
        """kamerayi uyandirir"""
        self._dene()
        self.cagrilar.append(("ac", None))
        self.deger["acik"] = True

    def kapat(self):
        """kamerayi uyutur"""
        self._dene()
        self.cagrilar.append(("kapat", None))
        self.deger["acik"] = False

    def gece_gorusu(self, deger):
        """gece gorusu"""
        self._dene()
        if deger not in ("otomatik", "acik", "kapali"):
            raise ValueError("gece görüşü: otomatik / acik / kapali")
        self.cagrilar.append(("gece_gorusu", deger))

    def don(self, deger):
        """dondurur"""
        raise xiaomi_kamera.Desteklenmiyor(
            "kamerayı döndürme henüz desteklenmiyor")

    def durum(self):
        self._dene()
        self.cagrilar.append(("durum", None))
        return dict(self.deger)

    def saglik(self):
        self.cagrilar.append(("saglik", None))
        if self.saglik_hatasi:
            raise self.saglik_hatasi

    def gizli_is(self):
        """eylem listesinde gorunur ama testte cagrilmamali"""
        self.cagrilar.append(("gizli_is", None))


@pytest.fixture()
def ev(sahne):
    sahne.surucu = SahteSurucu()
    sahne.kamera = kamera.Kamera(CIHAZ, sahne.surucu, sahne.gecit, GIZLI,
                                 saat=sahne.saat)
    return sahne


def al(ev, yol, sorgu=None):
    return ev.kamera.istek_isle("GET", yol, sorgu or {}, b"")


def gonder(ev, yol, govde=None):
    ham = b"" if govde is None else (
        govde if isinstance(govde, bytes) else json.dumps(govde).encode())
    return ev.kamera.istek_isle("POST", yol, {}, ham)


def test_ozet_hazir(ev):
    yanit = al(ev, "/kamera")
    assert yanit.durum == 200 and yanit.tip == "application/json"
    ozet = yanit.govde
    assert ozet["durum"] == "hazir" and ozet["neden"] is None
    assert ozet["izlenebilir"] is True
    assert ozet["kamera"] == {"ad": "Salon kamerası", "oda": "salon",
                              "tur": "kamera"}
    assert ozet["ayarlar"] == {"acik": True, "gece_gorusu": "otomatik",
                               "gosterge": True, "hareket_algilama": False}
    assert ozet["kontrol"] == {"var": True, "tur": "tamam", "neden": None}
    assert ozet["yayin"]["kurulu"] is True
    assert ozet["yayin"]["calisiyor"] is False
    assert ozet["anons"] == {"var": True, "neden": None,
                             "en_cok": kamera.ANONS_SINIRI}
    adlar = [e["ad"] for e in ozet["eylemler"]]
    assert "ac" in adlar and "don" in adlar and "durum" not in adlar
    assert "saglik" not in adlar
    assert ozet["panel"]["eylemler"]["don"]["desteklenmiyor"] is True
    assert ozet["panel"]["eylemler"]["gece_gorusu"]["tip"] == "secenek"
    assert ozet["panel"]["yoklama_sn"] >= 30      # bulut: seyrek yokla
    # Ozet go2rtc'yi baslatmaz: bakmak kameraya baglanmak degildir.
    assert ev.surecler == []
    # Ayar okunabildiyse yerel selama gerek yok.
    assert ("saglik", None) not in ev.surucu.cagrilar
    sir_yok(ozet)
    json.dumps(ozet)


def test_ozet_kapali_kamera(ev):
    ev.surucu.deger["acik"] = False
    ozet = al(ev, "/kamera").govde
    assert ozet["durum"] == "kapali" and ozet["izlenebilir"] is False
    assert "kapalı" in ozet["neden"]
    assert ozet["kontrol"]["var"] is True      # uyandirilabilir
    assert ozet["anons"]["var"] is False and "kapalı" in (
        ozet["anons"]["neden"])


def test_ozet_internet_yok(ev):
    """Xiaomi sunucusuna ulasilamiyor ama kamera evde (selama cevap
    veriyor): bozuk degil, internet yok. Goruntu de internetsiz gelmez."""
    ev.surucu.hata = xiaomi_bulut.Ulasilamadi()
    ozet = al(ev, "/kamera").govde
    assert ozet["durum"] == "internet_yok" and ozet["izlenebilir"] is False
    assert "internet" in ozet["neden"]
    assert ozet["kontrol"] == {"var": False, "tur": "internet_yok",
                               "neden": ozet["neden"]}
    assert ("saglik", None) in ev.surucu.cagrilar


def test_ozet_giris_dusmus(ev):
    """Xiaomi oturumu dusmus: ayarlar calismaz, net mesaj; goruntu ayri
    anahtarla (passToken) calisabilir, o yuzden yine denenebilir."""
    ev.surucu.hata = xiaomi_bulut.GirisDusmus()
    ozet = al(ev, "/kamera").govde
    assert ozet["durum"] == "giris_dusmus" and ozet["izlenebilir"] is True
    assert "Xiaomi girişi düşmüş" in ozet["neden"]
    assert ozet["kontrol"]["tur"] == "giris_dusmus"
    assert ozet["yayin"]["kurulu"] is True


def test_ozet_kamera_agda_degil(ev):
    """Bulut ne derse desin: yerel selama cevap yoksa kamera agda degil."""
    for hata in (xiaomi_bulut.Ulasilamadi(), xiaomi_bulut.GirisDusmus(),
                 xiaomi_bulut.BulutHatasi("kamera durumunu bildirmedi")):
        ev.kamera._ayar = None
        ev.surucu.hata = hata
        ev.surucu.saglik_hatasi = miio.MiioUlasilamadi(
            "kameraya ulaşılamadı (%s)" % ADRES)
        ozet = al(ev, "/kamera").govde
        assert ozet["durum"] == "ulasilamiyor"
        assert ozet["izlenebilir"] is False
        assert "ulaşılamadı" in ozet["neden"]
        sir_yok(ozet)


def test_ozet_ayar_okunamadi_ama_kamera_agda(ev):
    ev.surucu.hata = xiaomi_bulut.BulutHatasi(
        "Xiaomi sunucusu isteği reddetti (kod -8)")
    ozet = al(ev, "/kamera").govde
    assert ozet["durum"] == "bilinmiyor" and ozet["izlenebilir"] is True
    assert "kod -8" in ozet["neden"]
    assert ozet["kontrol"]["tur"] == "hata"


def test_ozet_go2rtc_yokken(ev):
    ev.ikili.unlink()
    ozet = al(ev, "/kamera").govde
    assert ozet["durum"] == "kurulmamis" and ozet["izlenebilir"] is False
    assert "go2rtc kurulu değil" in ozet["neden"]
    assert ozet["kontrol"]["var"] is True      # ayarlar yine calisir
    assert ozet["anons"]["var"] is False


def test_ozet_surucu_kurulamadiysa(sahne):
    k = kamera.Kamera(CIHAZ, None, sahne.gecit, GIZLI, saat=sahne.saat)
    ozet = k.istek_isle("GET", "/kamera").govde
    assert ozet["kontrol"]["var"] is False and ozet["eylemler"] == []
    assert k.istek_isle("POST", "/kamera/eylem/ac") == kamera.YOK


def test_ayarlar_kisa_sure_onbellekte(ev):
    al(ev, "/kamera")
    al(ev, "/kamera")
    assert ev.surucu.cagrilar.count(("durum", None)) == 1
    ev.saat.an += kamera.AYAR_ONBELLEK_SN + 0.1
    al(ev, "/kamera")
    assert ev.surucu.cagrilar.count(("durum", None)) == 2


def test_kare_yolu(ev):
    ev.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    yanit = al(ev, "/kamera/kare.jpg")
    assert (yanit.durum, yanit.tip, yanit.govde) == (200, "image/jpeg", JPEG)


def test_yeni_acilan_kamera_kapali_bilgisine_takilmaz(ev):
    """Bulut "ac"i gec yansitabilir. "kapali" bilgisi kisa omurlu tutulur:
    birkac saniye sonra yeniden sorulur, 30 sn beklenmez."""
    ev.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    ev.surucu.deger["acik"] = False
    assert al(ev, "/kamera/kare.jpg").durum == 409
    ev.surucu.deger["acik"] = True              # bulut artik "acik" diyor
    ev.saat.an += kamera.KAPALI_ONBELLEK_SN + 0.1
    assert kamera.KAPALI_ONBELLEK_SN < kamera.AYAR_ONBELLEK_SN
    assert al(ev, "/kamera/kare.jpg").durum == 200


def test_kamera_kapaliyken_go2rtc_baslatilmaz(ev):
    ev.surucu.deger["acik"] = False
    for yanit in (al(ev, "/kamera/kare.jpg"), al(ev, "/kamera/canli.m3u8"),
                  gonder(ev, "/kamera/anons", {"metin": "selam"})):
        assert yanit.durum == 409
        assert yanit.govde["durum"] == "kapali"
        assert "kapalı" in yanit.govde["hata"]
    assert ev.surecler == [] and ev.tts_cagrilari == []


def test_kare_hatasi_json_ve_sirsiz(ev):
    ev.yanitlar["/api/frame.jpeg"] = (200, SIZINTI)
    yanit = al(ev, "/kamera/kare.jpg")
    assert yanit.durum == 502 and yanit.tip == "application/json"
    assert set(yanit.govde) == {"hata", "durum"}
    sir_yok(yanit.govde)


def test_canli_ve_hls_yollari(ev):
    ev.yanitlar["/api/stream.m3u8"] = (200, (ANA_LISTE % KIMLIK).encode())
    ev.yanitlar["/api/hls/segment.m4s"] = (200, b"parca")
    ana = al(ev, "/kamera/canli.m3u8")
    assert ana.durum == 200 and ana.tip == "application/vnd.apple.mpegurl"
    assert ana.govde.decode().endswith("hls/playlist.m3u8?id=%s\n" % KIMLIK)
    alt = al(ev, "/kamera/hls/playlist.m3u8", {"id": KIMLIK})
    assert alt.durum == 200 and b"segment.m4s?id=" in alt.govde
    parca = al(ev, "/kamera/hls/segment.m4s", {"id": KIMLIK, "n": "0"})
    assert (parca.durum, parca.tip, parca.govde) == (
        200, "video/iso.segment", b"parca")


def test_hls_izleyici_siniri_429(ev):
    for i in range(kamera.IZLEYICI_SINIRI):
        ev.yanitlar["/api/stream.m3u8"] = (
            200, (ANA_LISTE % ("izleyic%d" % i)).encode())
        assert al(ev, "/kamera/canli.m3u8").durum == 200
    yanit = al(ev, "/kamera/canli.m3u8")
    assert yanit.durum == 429 and yanit.govde["durum"] == "mesgul"


@pytest.mark.parametrize("yontem,yol", [
    ("GET", "/kamera/"), ("GET", "/kamera/yok"), ("GET", "/kamerax"),
    ("GET", "/kamera/api/config"), ("GET", "/kamera/api/exit"),
    ("GET", "/kamera/api/streams"), ("GET", "/kamera/api/ws"),
    ("GET", "/kamera/hls/../api/config"), ("GET", "/kamera/hls/"),
    ("GET", "/kamera/hls/playlist.m3u8/x"), ("GET", "/kamera/stream.mp4"),
    ("GET", "/kamera/canli.m3u8/"), ("GET", "/kamera/kare.jpg/"),
    ("GET", "/kamera/anons"), ("GET", "/kamera/eylem/ac"),
    ("GET", "/kamera/yayin/kapat"),
    ("POST", "/kamera"), ("POST", "/kamera/kare.jpg"),
    ("POST", "/kamera/canli.m3u8"), ("POST", "/kamera/hls/playlist.m3u8"),
    ("POST", "/kamera/api/exit"), ("POST", "/kamera/api/config"),
    ("POST", "/kamera/api/streams"), ("POST", "/kamera/eylem/"),
    ("POST", "/kamera/eylem/ac/x"), ("POST", "/kamera/eylem/durum"),
    ("POST", "/kamera/eylem/saglik"), ("POST", "/kamera/eylem/eylem"),
    ("POST", "/kamera/eylem/_gonder"), ("POST", "/kamera/eylem/_token"),
    ("POST", "/kamera/eylem/cihaz"), ("POST", "/kamera/eylem/gizli"),
    ("POST", "/kamera/eylem/bilinmeyen"), ("POST", "/kamera/anons/x"),
    ("PUT", "/kamera"), ("DELETE", "/kamera/kare.jpg"),
    ("PATCH", "/kamera/api/config")])
def test_bilinmeyen_her_sey_yok(ev, yontem, yol):
    yanit = ev.kamera.istek_isle(
        yontem, yol, {"id": KIMLIK, "src": "exec:sh", "dst": "x"}, b"{}")
    assert yanit == kamera.YOK
    assert yanit.govde == {"hata": "boyle bir yol yok"}
    assert ev.surecler == [] and ev.istekler == []
    assert [c for c in ev.surucu.cagrilar if c[0] not in ("durum",)] == []


def test_istemci_sorgusu_go2rtcye_tasinmaz(ev):
    ev.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    ev.yanitlar["/api/stream.m3u8"] = (200, (ANA_LISTE % KIMLIK).encode())
    ev.yanitlar["/api/hls/init.mp4"] = (200, b"i")
    kotu = {"src": "exec:sh -c id", "dst": "rtmp://kotu", "mp4": "all",
            "name": "x", "id": KIMLIK, "n": "1"}
    al(ev, "/kamera/kare.jpg", kotu)
    al(ev, "/kamera/canli.m3u8", kotu)
    al(ev, "/kamera/hls/init.mp4", kotu)
    assert ev.istekler == [
        ("GET", "/api/frame.jpeg?src=kamera"),
        ("GET", "/api/stream.m3u8?src=kamera&mp4"),
        ("GET", "/api/hls/init.mp4?id=" + KIMLIK)]


def test_eylem_surucuye_gider(ev):
    assert gonder(ev, "/kamera/eylem/ac").govde == {"tamam": True}
    yanit = gonder(ev, "/kamera/eylem/gece_gorusu", {"deger": "kapali"})
    assert yanit.durum == 200
    assert ev.surucu.cagrilar[-2:] == [("ac", None),
                                       ("gece_gorusu", "kapali")]


def test_eylem_sonrasi_ayarlar_yeniden_okunur(ev):
    al(ev, "/kamera")
    gonder(ev, "/kamera/eylem/kapat")
    assert al(ev, "/kamera").govde["durum"] == "kapali"


def test_kapat_eylemi_yayini_da_kapatir(ev):
    ev.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    al(ev, "/kamera/kare.jpg")
    assert ev.gecit.calisiyor()
    gonder(ev, "/kamera/eylem/kapat")
    assert not ev.gecit.calisiyor()


def test_don_henuz_desteklenmiyor(ev):
    yanit = gonder(ev, "/kamera/eylem/don", {"deger": "sol"})
    assert yanit.durum == 501
    assert yanit.govde["durum"] == "desteklenmiyor"
    assert "henüz desteklenmiyor" in yanit.govde["hata"]


@pytest.mark.parametrize("govde", [
    b"[1]", b"\"metin\"", b"{bozuk", b"\xff\xfe", b"{\"deger\": [1]}",
    b"{\"deger\": {\"a\": 1}}", b"x" * 5000])
def test_eylem_bozuk_govde(ev, govde):
    yanit = gonder(ev, "/kamera/eylem/gece_gorusu", govde)
    assert yanit.durum in (400, 413)
    assert [c for c in ev.surucu.cagrilar if c[0] != "durum"] == []


def test_eylem_gecersiz_deger_400(ev):
    yanit = gonder(ev, "/kamera/eylem/gece_gorusu", {"deger": "mor"})
    assert yanit.durum == 400 and "otomatik" in yanit.govde["hata"]


@pytest.mark.parametrize("hata,durum", [
    (xiaomi_bulut.GirisDusmus(), "giris_dusmus"),
    (xiaomi_bulut.Ulasilamadi(), "internet_yok"),
    (xiaomi_bulut.BulutHatasi("cihaz ayarı kabul etmedi"), "kontrol")])
def test_eylem_bulut_hatasi_turuyle(ev, hata, durum):
    ev.surucu.hata = hata
    yanit = gonder(ev, "/kamera/eylem/ac")
    assert yanit.durum == 502 and yanit.govde["durum"] == durum
    assert yanit.govde["hata"] == str(hata)


def test_eylem_hatasinda_sirlar_ayiklanir(ev):
    ev.surucu.hata = OSError("baglanti %s reddetti token=%s did=%s mac=%s"
                             % (ADRES, MIIO_TOKEN, DID, CIHAZ["mac"]))
    yanit = gonder(ev, "/kamera/eylem/ac")
    assert yanit.durum == 502 and yanit.govde["durum"] == "kontrol"
    assert "reddetti" in yanit.govde["hata"]
    sir_yok(yanit.govde)


def test_anons_yolu(ev):
    ev.yanitlar["/api/streams"] = (200, SIZINTI)
    yanit = gonder(ev, "/kamera/anons", {"metin": "Yemek hazır"})
    assert (yanit.durum, yanit.govde) == (200, {"tamam": True})
    assert ev.tts_cagrilari[0][1] == "Yemek hazır"
    sir_yok(yanit.govde)


@pytest.mark.parametrize("govde", [
    None, {}, {"metin": ""}, {"metin": 5}, {"metin": ["a"]}, b"[]",
    b"{bozuk", {"metin": "a" * 500}])
def test_anons_yolu_bozuk_govde(ev, govde):
    yanit = gonder(ev, "/kamera/anons", govde)
    assert yanit.durum == 400
    assert ev.tts_cagrilari == []


def test_yayini_kapat_yolu(ev):
    ev.yanitlar["/api/frame.jpeg"] = (200, JPEG)
    al(ev, "/kamera/kare.jpg")
    assert gonder(ev, "/kamera/yayin/kapat").govde == {"tamam": True}
    assert not ev.gecit.calisiyor()


def test_hicbir_yanitta_sir_yok(ev):
    """Butun yollar, basarili ve basarisiz: yanitlarin hicbirinde adres,
    did, token, oturum, go2rtc kaynak adresi yok."""
    ev.yanitlar.update({
        "/api/frame.jpeg": (200, SIZINTI),
        "/api/stream.m3u8": (200, SIZINTI),
        "/api/streams": (500, SIZINTI)})
    ev.satirlar = ["ERR passToken=%s did=%s %s" % (PASS_TOKEN, DID, ADRES)]
    yanitlar = [al(ev, "/kamera"), al(ev, "/kamera/kare.jpg"),
                al(ev, "/kamera/canli.m3u8"),
                al(ev, "/kamera/hls/playlist.m3u8", {"id": KIMLIK}),
                gonder(ev, "/kamera/anons", {"metin": "x"}),
                gonder(ev, "/kamera/eylem/don", {"deger": "sol"}),
                gonder(ev, "/kamera/yayin/kapat")]
    for yanit in yanitlar:
        sir_yok(yanit.govde)


# --- sunucu yardimcilari ---

@pytest.mark.parametrize("yol,beklenen", [
    ("/kamera/kare.jpg", {}),
    ("/kamera/hls/segment.m4s?id=aB3dE6gH&n=4", {"id": "aB3dE6gH", "n": "4"}),
    ("/kamera/x?id=bir&id=iki&src=exec:sh&dst=y&mp4=all#id=uc",
     {"id": "bir"}),
    ("/kamera/x?n=1&name=z", {"n": "1"}),
    ("/kamera/x?src=kamera", {}), ("/kamera/x?", {}),
    ("/kamera/x?id=", {})])
def test_sorgudan_yalniz_id_ve_n(yol, beklenen):
    assert kamera.sorgu_coz(yol) == beklenen


@pytest.mark.parametrize("basliklar,beklenen", [
    ({}, True), ({"Sec-Fetch-Site": "same-origin"}, True),
    ({"Sec-Fetch-Site": "none"}, True),
    ({"Sec-Fetch-Site": "cross-site"}, False),
    ({"Sec-Fetch-Site": "same-site"}, False),
    ({"Referer": "http://192.168.1.63:8757/", "Host": "192.168.1.63:8757"},
     True),
    ({"Referer": "http://kotu.example/", "Host": "192.168.1.63:8757"}, False),
    ({"Referer": "http://192.168.1.63:8757/"}, False),
    ({"Sec-Fetch-Site": "cross-site",
      "Referer": "http://192.168.1.63:8757/", "Host": "192.168.1.63:8757"},
     False)])
def test_ayni_kaynak(basliklar, beklenen):
    assert kamera.ayni_kaynak(basliklar) is beklenen


def test_acilista_kur_kayda_dokunmaz_surucuyu_paylasir(monkeypatch, capsys):
    cikis = []
    monkeypatch.setattr(kamera, "cikista_kapat", cikis.append)
    cihazlar = {"lamba": {"ad": "Lamba", "tur": "isik", "surucu": "wiz"},
                "kamera": dict(CIHAZ)}
    once = repr(cihazlar)
    surucu_ = SahteSurucu()
    k = kamera.acilista_kur(cihazlar, GIZLI, {"kamera": surucu_},
                            "/yok/gizli.json")
    assert isinstance(k, kamera.Kamera) and cikis == [k]
    assert k.kimlik == "kamera" and k._surucu is surucu_
    assert isinstance(k.gecit, kamera.Gecit)
    assert k.gecit._cihaz is cihazlar["kamera"]
    assert repr(cihazlar) == once               # kayit oldugu gibi kaldi
    assert capsys.readouterr().err == ""        # ozel: true -> uyari yok


def test_acilista_kur_kamera_yoksa(monkeypatch):
    cikis = []
    monkeypatch.setattr(kamera, "cikista_kapat", cikis.append)
    cihazlar = {"lamba": {"ad": "Lamba", "tur": "isik", "surucu": "wiz"}}
    assert kamera.acilista_kur(cihazlar, {}, {}) is None
    assert cikis == [] and list(cihazlar) == ["lamba"]


def test_acilista_kur_surucu_yoksa_kamera_yine_kurulur(monkeypatch):
    """Surucu sozlugu verilmezse / kamera icinde yoksa ayarlar "kurulamadi"
    der, goruntu yollari calisir."""
    monkeypatch.setattr(kamera, "cikista_kapat", lambda k: None)
    k = kamera.acilista_kur({"kamera": dict(CIHAZ)}, GIZLI)
    assert isinstance(k, kamera.Kamera) and k._surucu is None


@pytest.mark.parametrize("ozel", [None, False])
def test_acilista_kur_ozel_degilse_uyarir(monkeypatch, capsys, ozel):
    monkeypatch.setattr(kamera, "cikista_kapat", lambda k: None)
    kayit_ = dict(CIHAZ, ozel=ozel)
    if ozel is None:
        del kayit_["ozel"]
    assert kamera.acilista_kur({"kamera": kayit_}, GIZLI, {}) is not None
    hata = capsys.readouterr().err
    assert "ozel" in hata and "kamera" in hata
    sir_yok(hata)


# --- surucu yazinca (hangi yoldan olursa olsun) ---

def test_gercek_surucu_kameraya_baglanir_kapatinca_yayin_durur(sahne,
                                                               monkeypatch):
    """Kamera cihaz kartindan / rutinden / sesli komutla kapatilirsa (yani
    /kamera yollarindan gecmeden) acik yayin da kapanir, ozet tazelenir."""
    from ev import xiaomi_bulut
    yazilan = []
    monkeypatch.setattr(xiaomi_kamera, "oturum_oku", lambda: OTURUM)
    monkeypatch.setattr(xiaomi_bulut, "ozellik_yaz",
                        lambda giris, bolge, did, siid, piid, deger:
                        yazilan.append((siid, piid, deger)))
    surucu_ = xiaomi_kamera.XiaomiKamera(dict(CIHAZ), GIZLI)
    k = kamera.Kamera(CIHAZ, surucu_, sahne.gecit, GIZLI, saat=sahne.saat,
                      kimlik="kamera")
    sahne.gecit.baslat()
    assert sahne.gecit.calisiyor()
    k._ayar = (0.0, {"eski": True})
    surucu_.eylem("gosterge", "kapat")          # baska ayar: yayin surer
    assert sahne.gecit.calisiyor() and k._ayar is None
    k._ayar = (0.0, {"eski": True})
    surucu_.eylem("kapat")                      # genel yoldan uyutma
    assert not sahne.gecit.calisiyor() and k._ayar is None
    assert yazilan == [(3, 1, False), (2, 1, False)]
    sahne.gecit.baslat()
    surucu_.eylem("ac")                         # acmak yayini durdurmaz
    assert sahne.gecit.calisiyor()
