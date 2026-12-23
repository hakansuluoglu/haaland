"""ev/homeconnect_yerel/websoket.py — cerceve kodlama (RFC 6455 ornek
baytlariyla), yukseltme, parcali mesaj, kontrol cerceveleri, TLS-PSK.

Yalniz bu makinenin icinde (socketpair / 127.0.0.1); hicbir cihaza
baglanilmaz.
"""
import socket
import ssl
import struct
import threading

import pytest

from ev.homeconnect_yerel import websoket as ws_
from ev.tests import hc_sahte


# --- RFC 6455 5.7 ornekleri ---

def test_maskesiz_hello_rfc_ornegi():
    assert ws_.cerceve_yap(ws_.OP_METIN, b"Hello") == bytes.fromhex(
        "810548656c6c6f")
    assert ws_.cerceve_coz(bytes.fromhex("810548656c6c6f"),
                           maskeli_olmali=False) == (True, 1, b"Hello", 7)


def test_maskeli_hello_rfc_ornegi():
    beklenen = bytes.fromhex("818537fa213d7f9f4d5158")
    assert ws_.cerceve_yap(ws_.OP_METIN, b"Hello",
                           maske=bytes.fromhex("37fa213d")) == beklenen
    assert ws_.cerceve_coz(beklenen, maskeli_olmali=True) == (
        True, 1, b"Hello", 11)


def test_parcali_rfc_ornegi():
    ilk = bytes.fromhex("010348656c")
    son = bytes.fromhex("80026c6f")
    assert ws_.cerceve_yap(ws_.OP_METIN, b"Hel", fin=False) == ilk
    assert ws_.cerceve_yap(ws_.OP_DEVAM, b"lo") == son
    assert ws_.cerceve_coz(ilk, False)[:3] == (False, ws_.OP_METIN, b"Hel")
    assert ws_.cerceve_coz(son, False)[:3] == (True, ws_.OP_DEVAM, b"lo")


def test_ping_rfc_ornegi():
    assert ws_.cerceve_yap(ws_.OP_PING, b"Hello") == bytes.fromhex(
        "890548656c6c6f")


def test_16_ve_64_bit_boy_rfc_ornegi():
    veri256 = bytes(256)
    cerceve = ws_.cerceve_yap(ws_.OP_IKILI, veri256)
    assert cerceve[:4] == bytes.fromhex("827e0100")
    assert ws_.cerceve_coz(cerceve, False)[2] == veri256
    veri64k = bytes(65536)
    cerceve = ws_.cerceve_yap(ws_.OP_IKILI, veri64k)
    assert cerceve[:10] == bytes.fromhex("827f0000000000010000")
    assert ws_.cerceve_coz(cerceve, False)[2] == veri64k


def test_kabul_anahtari_rfc_ornegi():
    assert ws_.kabul_anahtari("dGhlIHNhbXBsZSBub25jZQ==") == (
        "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")    # RFC 6455 1.3


def test_eksik_cerceve_none_doner_tampona_dokunmaz():
    tam = ws_.cerceve_yap(ws_.OP_METIN, b"x" * 300)
    for kes in (0, 1, 2, 3, 100, len(tam) - 1):
        assert ws_.cerceve_coz(tam[:kes], False) is None


@pytest.mark.parametrize("bayt, neden", [
    (bytes.fromhex("818537fa213d7f9f4d5158"), "maskeli"),     # sunucu maskesi
    (bytes.fromhex("c10548656c6c6f"), "RSV"),
    (bytes.fromhex("830548656c6c6f"), "opcode"),
    (bytes.fromhex("097e0100") + bytes(256), "kontrol"),      # 125'ten buyuk ping
    (bytes.fromhex("0900"), "kontrol"),                       # parcali ping
])
def test_bozuk_cerceve_reddedilir(bayt, neden):
    with pytest.raises(ws_.WebSoketHatasi):
        ws_.cerceve_coz(bayt, maskeli_olmali=False)


def test_azami_boy_asilirsa_red():
    with pytest.raises(ws_.WebSoketHatasi):
        ws_.cerceve_coz(bytes.fromhex("817f0000000001000000"), False,
                        azami=1024)


def test_kontrol_cercevesi_uretimi_sinirli():
    with pytest.raises(ws_.WebSoketHatasi):
        ws_.cerceve_yap(ws_.OP_PING, bytes(126))


# --- yukseltme + okuma (socketpair; TLS yok) ---

SABIT = lambda n: b"\x01" * n      # noqa: E731 — belirlenimci maske/anahtar


_ACIK = []


@pytest.fixture(autouse=True)
def _soketleri_kapat():
    yield
    while _ACIK:
        try:
            _ACIK.pop().close()
        except OSError:
            pass


def _cift():
    istemci, sunucu = socket.socketpair()
    istemci.settimeout(2)
    sunucu.settimeout(2)
    _ACIK.extend((istemci, sunucu))
    return istemci, sunucu


def _yanit_101(anahtar_b64, ek=b""):
    return (("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
             "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n"
             % ws_.kabul_anahtari(anahtar_b64)).encode() + ek)


def _istemci_anahtari():
    import base64
    return base64.b64encode(SABIT(16)).decode()


def test_yukseltme_origin_yollamaz_ve_ayni_okumadaki_cerceveyi_korur():
    istemci, sunucu = _cift()
    ilk = ws_.cerceve_yap(ws_.OP_METIN, b'{"a":1}')
    sunucu.sendall(_yanit_101(_istemci_anahtari(), ilk))
    ws = ws_.WebSoket.el_sik(istemci, "192.168.1.54", port=443,
                             zaman_asimi=2, rastgele=SABIT)
    istek = sunucu.recv(4096).decode()
    assert istek.startswith("GET /homeconnect HTTP/1.1\r\n")
    assert "origin" not in istek.lower()
    assert "Host: 192.168.1.54\r\n" in istek            # 443: port yazilmaz
    assert "Sec-WebSocket-Version: 13" in istek
    assert ws.al(1) == '{"a":1}'


def test_yukseltme_baska_portta_host_basligi_portlu():
    istemci, sunucu = _cift()
    sunucu.sendall(_yanit_101(_istemci_anahtari()))
    ws_.WebSoket.el_sik(istemci, "127.0.0.1", port=8443, zaman_asimi=2,
                        rastgele=SABIT)
    assert "Host: 127.0.0.1:8443\r\n" in sunucu.recv(4096).decode()


@pytest.mark.parametrize("yanit", [
    b"HTTP/1.1 426 Upgrade Required\r\n\r\n",
    b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
    b"Connection: Upgrade\r\nSec-WebSocket-Accept: yanlis=\r\n\r\n",
])
def test_yukseltme_reddi_ya_da_yanlis_kabul(yanit):
    istemci, sunucu = _cift()
    sunucu.sendall(yanit)
    with pytest.raises(ws_.WebSoketHatasi):
        ws_.WebSoket.el_sik(istemci, "h", zaman_asimi=2, rastgele=SABIT)


def test_101_gelmezse_zaman_asimi():
    istemci, _sunucu = _cift()
    with pytest.raises(TimeoutError):
        ws_.WebSoket.el_sik(istemci, "h", zaman_asimi=0.2, rastgele=SABIT)


def _bagli():
    istemci, sunucu = _cift()
    sunucu.sendall(_yanit_101(_istemci_anahtari()))
    ws = ws_.WebSoket.el_sik(istemci, "h", zaman_asimi=2, rastgele=SABIT)
    sunucu.recv(4096)
    return ws, sunucu


def _sunucu_okur(sunucu):
    tampon = bytearray(sunucu.recv(65536))
    cikti = []
    while True:
        sonuc = ws_.cerceve_coz(tampon, maskeli_olmali=True)
        if sonuc is None:
            return cikti
        fin, op, veri, n = sonuc
        del tampon[:n]
        cikti.append((op, veri))


def test_istemci_cerceveleri_maskeli():
    ws, sunucu = _bagli()
    ws.gonder_metin("merhaba")
    ham = sunucu.recv(100)
    assert ham[1] & 0x80                         # maske biti
    assert ws_.cerceve_coz(ham, maskeli_olmali=True)[2] == b"merhaba"


def test_parcali_mesaj_arasinda_ping_pong_doner():
    ws, sunucu = _bagli()
    sunucu.sendall(ws_.cerceve_yap(ws_.OP_METIN, "yarım ".encode(), fin=False)
                   + ws_.cerceve_yap(ws_.OP_PING, b"p1")
                   + ws_.cerceve_yap(ws_.OP_DEVAM, b"mesaj", fin=True))
    assert ws.al(1) == "yarım mesaj"
    assert _sunucu_okur(sunucu) == [(ws_.OP_PONG, b"p1")]


def test_cerceve_bayt_bayt_gelse_de_birlesir():
    ws, sunucu = _bagli()
    cerceve = ws_.cerceve_yap(ws_.OP_METIN, b"x" * 70000)
    sonuc = {}

    def oku():
        sonuc["m"] = ws.al(3)
    is_ = threading.Thread(target=oku)
    is_.start()
    for i in range(0, len(cerceve), 9000):
        sunucu.sendall(cerceve[i:i + 9000])
    is_.join(5)
    assert sonuc["m"] == "x" * 70000


def test_pong_kaydedilir():
    ws, sunucu = _bagli()
    assert ws.son_pong is None
    sunucu.sendall(ws_.cerceve_yap(ws_.OP_PONG, b""))
    ws.oku(1)
    assert ws.mesajlar() == []
    assert ws.son_pong is not None


def test_kapatma_cercevesine_kapatmayla_cevap_ve_kapandi():
    ws, sunucu = _bagli()
    sunucu.sendall(ws_.cerceve_yap(ws_.OP_KAPAT, struct.pack("!H", 1001)))
    with pytest.raises(ws_.Kapandi) as bilgi:
        ws.al(1)
    assert bilgi.value.kod == 1001
    assert _sunucu_okur(sunucu)[0][0] == ws_.OP_KAPAT
    assert ws.kapandi


def test_tcp_kapanirsa_kapandi():
    ws, sunucu = _bagli()
    sunucu.close()
    with pytest.raises(ws_.Kapandi):
        ws.al(1)


def test_ikili_mesaj_beklenmiyor():
    ws, sunucu = _bagli()
    sunucu.sendall(ws_.cerceve_yap(ws_.OP_IKILI, b"\x00"))
    with pytest.raises(ws_.WebSoketHatasi):
        ws.al(1)


def test_birden_cok_mesaj_sirayla():
    ws, sunucu = _bagli()
    sunucu.sendall(b"".join(ws_.cerceve_yap(ws_.OP_METIN, m.encode())
                            for m in ("1", "2", "3")))
    assert [ws.al(1), ws.al(1), ws.al(1)] == ["1", "2", "3"]


# --- TLS-PSK ---

def _psk_sunucu(anahtar):
    baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    baglam.maximum_version = ssl.TLSVersion.TLSv1_2
    baglam.set_ciphers("PSK")
    kimlikler = []
    baglam.set_psk_server_callback(
        lambda kimlik: (kimlikler.append(kimlik), anahtar)[1],
        identity_hint=ws_.PSK_IPUCU)
    dinle = socket.create_server(("127.0.0.1", 0))
    sonuc = {}

    def kabul():
        sok, _ = dinle.accept()
        tls = None
        try:
            tls = baglam.wrap_socket(sok, server_side=True)
            sonuc["takim"] = tls.cipher()
            tls.sendall(b"ok")
            tls.recv(10)
        except (ssl.SSLError, OSError) as hata:
            sonuc["hata"] = hata
        finally:
            if tls is not None:
                tls.close()
            sok.close()
            dinle.close()
    is_ = threading.Thread(target=kabul, daemon=True)
    is_.start()
    return dinle.getsockname()[1], kimlikler, sonuc, is_


def test_tls_psk_baglanir_kimlik_none_tls12():
    port, kimlikler, sonuc, is_ = _psk_sunucu(hc_sahte.ANAHTAR)
    sok = ws_.tls_psk_baglan("127.0.0.1", hc_sahte.ANAHTAR, port=port,
                             zaman_asimi=3)
    assert sok.recv(2) == b"ok"
    assert sok.version() == "TLSv1.2"
    assert "PSK" in sok.cipher()[0]
    sok.close()
    is_.join(3)
    assert kimlikler == [None]


def test_tls_psk_yanlis_anahtar_anahtar_hatasi_ve_anahtar_sizmaz():
    port, _, _, is_ = _psk_sunucu(hc_sahte.ANAHTAR)
    with pytest.raises(ws_.AnahtarHatasi) as bilgi:
        ws_.tls_psk_baglan("127.0.0.1", hc_sahte.YANLIS_ANAHTAR, port=port,
                           zaman_asimi=3)
    is_.join(3)
    metin = str(bilgi.value) + repr(bilgi.value)
    assert hc_sahte.YANLIS_ANAHTAR.hex() not in metin
    assert bilgi.value.__cause__ is None


def test_tls_psk_kapali_kapi_baglanti_hatasi():
    dinle = socket.create_server(("127.0.0.1", 0))
    port = dinle.getsockname()[1]
    dinle.close()
    with pytest.raises(OSError):
        ws_.tls_psk_baglan("127.0.0.1", hc_sahte.ANAHTAR, port=port,
                           zaman_asimi=1)


def test_bos_anahtar_reddedilir():
    with pytest.raises(ValueError):
        ws_.tls_psk_baglami(b"")
