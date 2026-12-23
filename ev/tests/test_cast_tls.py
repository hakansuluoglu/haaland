"""cast.akis_ac'in GERCEK soket + TLS yolu — yalniz bu makinenin icinde
(127.0.0.1). Evdeki hicbir cihaza baglanilmaz.

Sahte alici: test sirasinda uretilen KENDINDEN IMZALI sertifikayla TLS
dinleyen, Cast cercevelerini konusan kucuk bir sunucu — gercek Cast
alicisinin sertifika duzeni de boyledir (kok sertifikaya baglanmaz).

Sinanan seyler: (1) surucu kendinden imzali sertifikali aliciyla uctan uca
konusabiliyor, (2) kapali kapi "ulasilamadi"dir (ariza degil), (3) kapi acik
ama TLS/Cast konusulmuyorsa bu arizadir ve surucu asili kalmaz.
"""
import json
import shutil
import socket
import ssl
import struct
import subprocess
import threading

import pytest

from ev.suruculer import cast

OPENSSL = shutil.which("openssl")

# Ozne ayar dosyasindan gelir: LibreSSL (macOS) `prompt = no` varken -subj'u
# yok sayiyor; bu bicim OpenSSL'de de ayni calisir (test_hue_tls.py ile ayni).
_AYAR = """\
[req]
distinguished_name = dn
prompt = no
[dn]
CN = sahte-cast-alicisi
"""


@pytest.fixture(scope="module")
def sertifika(tmp_path_factory):
    if OPENSSL is None:
        pytest.skip("openssl komutu yok")
    d = tmp_path_factory.mktemp("cast_tls")
    (d / "alici.cnf").write_text(_AYAR)

    def kos(*arg):
        subprocess.run([OPENSSL] + list(arg), cwd=str(d), check=True,
                       capture_output=True)
    kos("ecparam", "-name", "prime256v1", "-genkey", "-noout",
        "-out", "alici.key")
    kos("req", "-x509", "-new", "-sha256", "-key", "alici.key",
        "-config", "alici.cnf", "-days", "2", "-out", "alici.pem")
    return d


class SahteSunucu:
    """127.0.0.1'de tek is parcacikli sunucu; `tls` verilirse TLS + Cast
    konusur, verilmezse `duz_yanit` baytlarini yazip susar."""

    def __init__(self, tls=None, duz_yanit=b"", seviye=0.3):
        self._tls = tls
        self._duz_yanit = duz_yanit
        self.seviye = seviye
        self.gelenler = []
        self._soket = socket.socket()
        self._soket.bind(("127.0.0.1", 0))
        self._soket.listen(5)
        self._soket.settimeout(0.2)
        self.port = self._soket.getsockname()[1]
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
                if self._tls is None:
                    ham.sendall(self._duz_yanit)
                    self._dur.wait(1.0)   # yanit vermeden bekle
                else:
                    with self._tls.wrap_socket(ham, server_side=True) as s:
                        self._cast_konus(s)
            except OSError:
                pass
            finally:
                ham.close()

    def _cast_konus(self, s):
        tampon = b""
        while True:
            parca = s.recv(65536)
            if not parca:
                return
            tampon += parca
            while len(tampon) >= 4:
                boy = struct.unpack(">I", tampon[:4])[0]
                if len(tampon) < 4 + boy:
                    break
                m = cast.mesaj_coz(tampon[4:4 + boy])
                tampon = tampon[4 + boy:]
                yuk = json.loads(m["yuk"])
                self.gelenler.append(yuk["type"])
                if m["ad_alani"] != cast.NS_ALICI:
                    continue
                if yuk["type"] == "SET_VOLUME":
                    self.seviye = yuk["volume"].get("level", self.seviye)
                s.sendall(cast.mesaj_kodla(
                    cast.NS_ALICI,
                    {"requestId": yuk["requestId"], "type": "RECEIVER_STATUS",
                     "status": {"volume": {"controlType": "master",
                                           "level": self.seviye,
                                           "muted": False}}},
                    kaynak="receiver-0", hedef="sender-0"))

    def kapat(self):
        self._dur.set()
        self._is.join(timeout=3)
        self._soket.close()


@pytest.fixture
def alici(sertifika):
    baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    baglam.load_cert_chain(str(sertifika / "alici.pem"),
                           str(sertifika / "alici.key"))
    sunucu = SahteSunucu(tls=baglam)
    yield sunucu
    sunucu.kapat()


def _surucu(port):
    return cast.CastSurucu({"ad": "Soundbar", "oda": "salon",
                            "tur": "soundbar", "surucu": "cast",
                            "adres": "127.0.0.1", "port": port}, {})


def test_kendinden_imzali_aliciyla_uctan_uca(alici):
    s = _surucu(alici.port)
    assert s.durum() == {"acik": True, "ses": 30, "sessiz": False}
    s.ses_kis()
    assert alici.seviye == 0.25
    assert alici.gelenler[:3] == ["CONNECT", "GET_STATUS", "CLOSE"]
    assert "SET_VOLUME" in alici.gelenler


def test_tls_baglami_sifreli_ama_dogrulamasiz():
    # Bilincli tercih (gerekce cast.py basliginda); biri "duzeltirken"
    # sessizce degismesin diye sabitlendi.
    baglam = cast.tls_baglami()
    assert baglam.verify_mode == ssl.CERT_NONE
    assert baglam.check_hostname is False
    assert baglam.minimum_version >= ssl.TLSVersion.TLSv1_2


def test_kapali_kapi_ulasilamadi_sayilir_ariza_degil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # artik kimse dinlemiyor
    with pytest.raises(cast.CastUlasilamadi):
        cast.akis_ac("127.0.0.1", port)
    surucu = _surucu(port)
    assert surucu.durum() == {"acik": False, "ulasiliyor": False}
    assert surucu.saglik() == "kapali"  # patlamaz: surucu.KAPALI


def test_tls_konusmayan_kapi_arizadir_ulasilamadi_degil():
    sunucu = SahteSunucu(duz_yanit=b"HTTP/1.1 400 Bad Request\r\n\r\n")
    try:
        with pytest.raises(cast.CastHatasi) as bilgi:
            cast.akis_ac("127.0.0.1", sunucu.port)
        assert not isinstance(bilgi.value, cast.CastUlasilamadi)
        with pytest.raises(cast.CastHatasi):
            _surucu(sunucu.port).saglik()
    finally:
        sunucu.kapat()


def test_el_sikismada_susan_kapi_surucuyu_asili_birakmaz(monkeypatch):
    monkeypatch.setattr(cast, "BAGLANTI_ZAMANASIMI_SN", 0.3)
    sunucu = SahteSunucu(duz_yanit=b"")   # baglanti kabul, tek bayt yok
    try:
        with pytest.raises(cast.CastHatasi) as bilgi:
            cast.akis_ac("127.0.0.1", sunucu.port)
        assert not isinstance(bilgi.value, cast.CastUlasilamadi)
    finally:
        sunucu.kapat()


# --- kesfet._cast_http: 8008 bilgi ucunun gercek HTTP yolu (yine 127.0.0.1) ---

def test_kesfet_bilgi_ucu_duz_http_ile_okunur(monkeypatch):
    from ev.arac import kesfet

    govde = json.dumps({"name": "Living Room speaker", "device_info": {
        "manufacturer": "Samsung", "model_name": "Q800C",
        "capabilities": {"display_supported": False}}}).encode()
    sunucu = SahteSunucu(duz_yanit=(
        b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
        b"Content-Length: " + str(len(govde)).encode()
        + b"\r\nConnection: close\r\n\r\n" + govde))
    monkeypatch.setattr(kesfet, "CAST_BILGI_KAPISI", sunucu.port)
    try:
        assert kesfet.cast_yokla("127.0.0.1") == {
            "adres": "127.0.0.1", "ad": "Living Room speaker",
            "model": "Q800C", "uretici": "Samsung", "ekran": False}
    finally:
        sunucu.kapat()
