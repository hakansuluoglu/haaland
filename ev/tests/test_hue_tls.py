"""hue.http_istek'in GERCEK TLS yolu — yalniz bu makinenin icinde (127.0.0.1).

Sahte bir "kopru": test sirasinda uretilen bir kok + o kokle imzali, ortak
adi (CN) kopru kimligi olan, IP/SAN icermeyen bir sertifika — gercek
koprunun belgelenen duzeni. Evdeki hicbir cihaza baglanilmaz.

Sinanan sey guvenlik sirasi: zincir ya da kopru kimligi tutmuyorsa uygulama
anahtari karsi tarafa HIC yazilmaz.
"""
import json
import shutil
import socket
import ssl
import subprocess
import threading

import pytest

from ev.suruculer import hue

OPENSSL = shutil.which("openssl")
pytestmark = pytest.mark.skipif(OPENSSL is None,
                                reason="openssl komutu yok")

ANAHTAR = "GIZLI-uygulama-anahtari-0123456789"
KOPRU = "001788fffe123456"

# Ozne (subject) ayar dosyasindan gelir: LibreSSL (macOS) `prompt = no`
# varken -subj'u yok sayiyor; bu bicim OpenSSL'de de ayni calisir.
_AYAR = """\
[req]
distinguished_name = dn
prompt = no
x509_extensions = kok
[dn]
C = NL
O = %s
CN = %s
[kok]
basicConstraints = critical,CA:TRUE
keyUsage = critical,keyCertSign,cRLSign
"""


def _kos(*arg, cwd):
    subprocess.run([OPENSSL] + list(arg), cwd=str(cwd), check=True,
                   capture_output=True)


@pytest.fixture(scope="module")
def sertifikalar(tmp_path_factory):
    d = tmp_path_factory.mktemp("hue_tls")
    (d / "kok.cnf").write_text(_AYAR % ("Deneme", "deneme-kok"))
    (d / "kopru.cnf").write_text(_AYAR % ("Philips Hue", KOPRU))
    for ad in ("kok", "kopru"):
        _kos("ecparam", "-name", "prime256v1", "-genkey", "-noout",
             "-out", ad + ".key", cwd=d)
    # -sha256 acikca: LibreSSL'in `x509 -req` varsayilani SHA-1, onu da
    # guncel OpenSSL "cok zayif" diye reddediyor.
    _kos("req", "-x509", "-new", "-sha256", "-key", "kok.key",
         "-config", "kok.cnf", "-days", "2", "-out", "kok.pem", cwd=d)
    _kos("req", "-new", "-sha256", "-key", "kopru.key",
         "-config", "kopru.cnf", "-out", "kopru.csr", cwd=d)
    _kos("x509", "-req", "-sha256", "-in", "kopru.csr", "-CA", "kok.pem",
         "-CAkey", "kok.key", "-CAcreateserial", "-days", "2",
         "-out", "kopru.pem", cwd=d)
    return d


class SahteKopru:
    """127.0.0.1'de tek is parcacikli kucuk bir HTTPS sunucusu."""

    def __init__(self, dizin):
        baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        baglam.load_cert_chain(str(dizin / "kopru.pem"),
                               str(dizin / "kopru.key"))
        self._baglam = baglam
        self._soket = socket.socket()
        self._soket.bind(("127.0.0.1", 0))
        self._soket.listen(5)
        self._soket.settimeout(0.2)
        self.adres = "127.0.0.1:%d" % self._soket.getsockname()[1]
        self.gelenler = []  # el sikismasi sonrasi okunan ham istekler
        self._dur = threading.Event()
        self._is = threading.Thread(target=self._dongu, daemon=True)
        self._is.start()

    def _dongu(self):
        while not self._dur.is_set():
            try:
                ham, _ = self._soket.accept()
            except OSError:
                continue
            try:
                ham.settimeout(2)
                with self._baglam.wrap_socket(ham, server_side=True) as s:
                    veri = self._istek_oku(s)
                    self.gelenler.append(veri)
                    if veri:
                        govde = json.dumps({"errors": [], "data": [
                            {"on": {"on": True}}]}).encode()
                        s.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: "
                                  b"application/json\r\nContent-Length: "
                                  + str(len(govde)).encode()
                                  + b"\r\nConnection: close\r\n\r\n" + govde)
            except OSError:
                self.gelenler.append(b"")  # istemci el sikismayi kesti
            finally:
                ham.close()

    @staticmethod
    def _istek_oku(s):
        """Basliklar + Content-Length kadar govde (ayri TLS kaydinda gelir)."""
        veri = b""
        while b"\r\n\r\n" not in veri:
            parca = s.recv(65536)
            if not parca:
                return veri
            veri += parca
        bas, _, govde = veri.partition(b"\r\n\r\n")
        uzunluk = 0
        for satir in bas.split(b"\r\n"):
            if satir.lower().startswith(b"content-length:"):
                uzunluk = int(satir.split(b":")[1])
        while len(govde) < uzunluk:
            parca = s.recv(65536)
            if not parca:
                break
            govde += parca
        return bas + b"\r\n\r\n" + govde

    def kapat(self):
        self._dur.set()
        self._is.join(timeout=3)
        self._soket.close()

    def bekle(self, adet=1):
        """Sunucu is parcacigi `adet` baglantiyi isleyene kadar bekler."""
        for _ in range(100):
            if len(self.gelenler) >= adet:
                return
            self._dur.wait(0.02)


@pytest.fixture
def kopru(sertifikalar):
    sunucu = SahteKopru(sertifikalar)
    yield sunucu
    sunucu.kapat()


@pytest.fixture
def deneme_koku(sertifikalar, monkeypatch):
    """Gomulu Signify kokleri yerine test kokunu koyar."""
    monkeypatch.setattr(hue, "SIGNIFY_KOK_SERTIFIKALARI",
                        (sertifikalar / "kok.pem").read_text())


def test_dogru_kopru_anahtar_baslikta_gider(kopru, deneme_koku):
    kod, yanit = hue.http_istek(
        kopru.adres, "PUT", "/clip/v2/resource/light/abc",
        govde={"on": {"on": True}}, anahtar=ANAHTAR, kopru_kimligi=KOPRU)
    assert kod == 200 and yanit["data"] == [{"on": {"on": True}}]
    istek = kopru.gelenler[0].decode()
    assert istek.startswith("PUT /clip/v2/resource/light/abc HTTP/1.1")
    assert "hue-application-key: " + ANAHTAR in istek
    assert '{"on": {"on": true}}' in istek
    assert ANAHTAR not in istek.split("\r\n")[0]  # adreste degil, baslikta


def test_kimlik_buyuk_harfle_de_eslesir(kopru, deneme_koku):
    kod, _ = hue.http_istek(kopru.adres, "GET", "/x", anahtar=ANAHTAR,
                            kopru_kimligi=KOPRU.upper())
    assert kod == 200


def test_kimlik_verilmezse_zincir_yeter(kopru, deneme_koku):
    kod, _ = hue.http_istek(kopru.adres, "GET", "/api/0/config")
    assert kod == 200


def test_baska_kopru_kimligi_anahtar_gonderilmeden_reddedilir(
        kopru, deneme_koku):
    with pytest.raises(hue.HueSertifikaHatasi) as bilgi:
        hue.http_istek(kopru.adres, "GET", "/x", anahtar=ANAHTAR,
                       kopru_kimligi="001788fffeaaaaaa")
    assert ANAHTAR not in str(bilgi.value)
    kopru.bekle()
    assert all(ANAHTAR.encode() not in g for g in kopru.gelenler)
    assert all(b"hue-application-key" not in g for g in kopru.gelenler)


def test_signify_imzali_olmayan_sertifika_reddedilir(kopru):
    # Gomulu (gercek) kokler yerinde: test kokuyle imzali sunucu yabancidir.
    with pytest.raises(hue.HueSertifikaHatasi) as bilgi:
        hue.http_istek(kopru.adres, "GET", "/x", anahtar=ANAHTAR,
                       kopru_kimligi=KOPRU)
    assert ANAHTAR not in str(bilgi.value)
    kopru.bekle()
    assert all(ANAHTAR.encode() not in g for g in kopru.gelenler)


def test_dogrulamasiz_yalniz_acikca_istenince_baglanir(kopru):
    kod, _ = hue.http_istek(kopru.adres, "GET", "/x", anahtar=ANAHTAR,
                            kopru_kimligi=KOPRU, dogrula=False)
    assert kod == 200


def test_kapali_adres_oserror(deneme_koku):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    adres = "127.0.0.1:%d" % s.getsockname()[1]
    s.close()  # artik kimse dinlemiyor
    with pytest.raises(OSError) as bilgi:
        hue.http_istek(adres, "GET", "/x", anahtar=ANAHTAR)
    assert not isinstance(bilgi.value, ssl.SSLError)
    assert ANAHTAR not in str(bilgi.value)
