"""En kucuk RFC 6455 websocket istemcisi + Home Connect TLS-PSK baglantisi.

Yalniz standart kutuphane. Kapsam: istemci tarafi, metin mesajlari,
parcali (continuation) mesajlar, ping/pong, kapatma. Uzanti
(permessage-deflate vb.) ve alt protokol ISTENMEZ.

Kurallar (RFC 6455):
  * istemcinin her cercevesi rastgele 4 baytlik maskeyle maskelenir (5.3);
  * sunucudan maskeli cerceve gelirse protokol hatasi (5.1);
  * kontrol cerceveleri (ping/pong/kapat) en cok 125 bayt, parcalanmaz,
    parcali bir mesajin arasina girebilir (5.4, 5.5);
  * ping'e ayni veriyle pong donulur (5.5.3); kapatma cercevesine kapatma
    ile cevap verilir (5.5.1).

Home Connect'e ozgu: yol `/homeconnect`; yukseltme isteginde `Origin`
basligi BILEREK YOK — bazi cihaz yazilimlari (WebSocket++/0.8.2) Origin
tasiyan yukseltmeyi sessizce dusurur (hcpy issue #283).

TLS-PSK (tls_psk_baglan): TLS 1.2, yalniz PSK sifre takimlari, sertifika
yok. Cihaz kimlik ipucu olarak "HCCOM_Local_App" yollar; istemci kimligi
None (homeconnect_websocket gibi; hcpy "HCCOM_Local_App" yollar — gercek
anahtar reddedilirse ilk denenecek sey `psk_kimligi="HCCOM_Local_App"`).
Anahtar hicbir mesaja, hataya ya da gunluge yazilmaz.

Bu modul is parcacigi kullanmaz: tek bir is parcacigi (oturum.Oturum'un
G/C dongusu) hem okur hem yazar. Ayni SSL soketine iki is parcacigindan
ayni anda okuma + yazma YAPILMAZ.
"""
import base64
import collections
import hashlib
import os
import select
import socket
import ssl
import struct
import time

YOL = "/homeconnect"
PORT = 443
PSK_IPUCU = "HCCOM_Local_App"   # cihazin yolladigi kimlik ipucu (bilgi)
_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"   # RFC 6455 1.3
AZAMI_MESAJ = 4 * 1024 * 1024   # tek mesaj (parcalarin toplami) siniri
AZAMI_BASLIK = 16384            # HTTP yukseltme yanit basligi siniri
OKUMA_PARCASI = 65536

OP_DEVAM = 0x0
OP_METIN = 0x1
OP_IKILI = 0x2
OP_KAPAT = 0x8
OP_PING = 0x9
OP_PONG = 0xA
_KONTROL = (OP_KAPAT, OP_PING, OP_PONG)
_VERI = (OP_DEVAM, OP_METIN, OP_IKILI)

# TLS el sikismasinda "anahtar yanlis" demek olan OpenSSL nedenleri. Yanlis
# PSK'de sunucu Finished'i cozemez -> bad_record_mac / decrypt_error
# uyarisi; bilinmeyen kimlik -> unknown_psk_identity.
_ANAHTAR_NEDENLERI = ("BAD_RECORD_MAC", "DECRYPT_ERROR", "DECRYPTION_FAILED",
                      "UNKNOWN_PSK_IDENTITY", "PSK_IDENTITY_NOT_FOUND")


class WebSoketHatasi(Exception):
    """Protokol ihlali (bozuk cerceve, beklenmeyen yukseltme yaniti...)."""


class Kapandi(ConnectionError):
    """Baglanti kapandi (karsi taraf kapatti ya da TCP koptu)."""

    def __init__(self, neden, kod=None):
        super().__init__(neden)
        self.kod = kod


class AnahtarHatasi(Exception):
    """TLS-PSK el sikismasi anahtar yuzunden reddedildi. Yeniden denemek
    ise yaramaz: profil bu makinenin degil ya da anahtar degismis."""


# --- cerceve kodlama (saf islevler; testler RFC 6455 ornekleriyle sinar) ---

def maske_uygula(veri, maske):
    """veri XOR maske (4 bayt, dongusel). RFC 6455 5.3."""
    if not veri:
        return b""
    tekrar = (maske * (len(veri) // 4 + 1))[:len(veri)]
    sayi = int.from_bytes(veri, "big") ^ int.from_bytes(tekrar, "big")
    return sayi.to_bytes(len(veri), "big")


def cerceve_yap(op, veri=b"", maske=None, fin=True):
    """Tek cerceve baytlari. maske: 4 bayt (istemci) | None (sunucu)."""
    if op in _KONTROL and (len(veri) > 125 or not fin):
        raise WebSoketHatasi("kontrol cercevesi 125 bayti asamaz, "
                             "parcalanamaz")
    b0 = (0x80 if fin else 0) | op
    maske_biti = 0x80 if maske is not None else 0
    boy = len(veri)
    if boy < 126:
        bas = struct.pack("!BB", b0, maske_biti | boy)
    elif boy < 65536:
        bas = struct.pack("!BBH", b0, maske_biti | 126, boy)
    else:
        bas = struct.pack("!BBQ", b0, maske_biti | 127, boy)
    if maske is None:
        return bas + veri
    return bas + maske + maske_uygula(veri, maske)


def cerceve_coz(tampon, maskeli_olmali, azami=AZAMI_MESAJ):
    """Tamponun basindaki TAM cerceve -> (fin, op, veri, tuketilen) | None
    (cerceve henuz tamamlanmadi). Tampona dokunmaz.

    maskeli_olmali: istemci okurken False (sunucu cercevesi maskesiz
    olmali), sunucu okurken True. Uymazsa WebSoketHatasi.
    """
    if len(tampon) < 2:
        return None
    b0, b1 = tampon[0], tampon[1]
    if b0 & 0x70:
        raise WebSoketHatasi("RSV bitleri acik (uzanti istenmedi)")
    fin = bool(b0 & 0x80)
    op = b0 & 0x0F
    if op not in _KONTROL and op not in _VERI:
        raise WebSoketHatasi("bilinmeyen opcode %d" % op)
    maskeli = bool(b1 & 0x80)
    if maskeli != maskeli_olmali:
        raise WebSoketHatasi("maskeli cerceve beklenmiyordu" if maskeli
                             else "maskesiz istemci cercevesi")
    boy = b1 & 0x7F
    konum = 2
    if boy == 126:
        if len(tampon) < 4:
            return None
        boy = struct.unpack_from("!H", tampon, 2)[0]
        konum = 4
    elif boy == 127:
        if len(tampon) < 10:
            return None
        boy = struct.unpack_from("!Q", tampon, 2)[0]
        konum = 10
        if boy >> 63:
            raise WebSoketHatasi("64 bit boyun en ust biti acik")
    if op in _KONTROL and (boy > 125 or not fin):
        raise WebSoketHatasi("gecersiz kontrol cercevesi")
    if boy > azami:
        raise WebSoketHatasi("cerceve cok buyuk (%d bayt)" % boy)
    maske = None
    if maskeli:
        if len(tampon) < konum + 4:
            return None
        maske = bytes(tampon[konum:konum + 4])
        konum += 4
    if len(tampon) < konum + boy:
        return None
    veri = bytes(tampon[konum:konum + boy])
    if maske is not None:
        veri = maske_uygula(veri, maske)
    return fin, op, veri, konum + boy


def kabul_anahtari(istemci_anahtari):
    """Sec-WebSocket-Accept degeri (RFC 6455 4.2.2)."""
    ozet = hashlib.sha1((istemci_anahtari + _GUID).encode("ascii")).digest()
    return base64.b64encode(ozet).decode("ascii")


def kapatma_verisi(veri):
    """Kapatma cercevesi verisi -> (kod | None, neden metni)."""
    if len(veri) >= 2:
        kod = struct.unpack_from("!H", veri)[0]
        return kod, veri[2:].decode("utf-8", "replace")
    return None, ""


# --- TLS-PSK ---

def tls_psk_baglami(anahtar, psk_kimligi=None):
    """Home Connect TLS-PSK istemci baglami: TLS 1.2, yalniz PSK takimlari,
    sertifika ve ad denetimi yok (PSK'de sertifika yoktur; kimlik
    dogrulamasini anahtarin kendisi yapar)."""
    if not getattr(ssl, "HAS_PSK", False) or not hasattr(
            ssl.SSLContext, "set_psk_client_callback"):
        raise RuntimeError("bu Python/OpenSSL TLS-PSK desteklemiyor "
                           "(Python 3.13+ gerekli)")
    if not anahtar:
        raise ValueError("bos anahtar")
    baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    baglam.check_hostname = False
    baglam.verify_mode = ssl.CERT_NONE
    baglam.maximum_version = ssl.TLSVersion.TLSv1_2
    baglam.set_ciphers("PSK")
    anahtar = bytes(anahtar)
    baglam.set_psk_client_callback(lambda _ipucu: (psk_kimligi, anahtar))
    return baglam


def anahtar_hatasi_mi(hata):
    """ssl.SSLError anahtar reddi mi (yeniden denemenin anlami yok)?"""
    metin = "%s %s" % (getattr(hata, "reason", "") or "", hata)
    metin = metin.upper()
    return any(neden in metin for neden in _ANAHTAR_NEDENLERI)


def _tcp_canli_tut(sok):
    """TCP keepalive: olu baglanti isletim sistemi duzeyinde de fark
    edilsin (hcpy issue #244). Desteklenmeyen secenek sessizce atlanir."""
    try:
        sok.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except OSError:
        return
    for ad, deger in (("TCP_KEEPIDLE", 30), ("TCP_KEEPALIVE", 30),
                      ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
        secenek = getattr(socket, ad, None)
        if secenek is None:
            continue
        try:
            sok.setsockopt(socket.IPPROTO_TCP, secenek, deger)
        except OSError:
            pass


def tls_psk_baglan(adres, anahtar, port=PORT, zaman_asimi=10.0,
                   psk_kimligi=None):
    """TCP + TLS-PSK el sikismasi -> ssl.SSLSocket. Her adim zaman
    asimli. Anahtar reddi -> AnahtarHatasi; ag hatalari oldugu gibi."""
    baglam = tls_psk_baglami(anahtar, psk_kimligi)
    tcp = socket.create_connection((adres, port), timeout=zaman_asimi)
    try:
        _tcp_canli_tut(tcp)
        tcp.settimeout(zaman_asimi)
        return baglam.wrap_socket(tcp, server_hostname=None)
    except ssl.SSLError as hata:
        tcp.close()
        if anahtar_hatasi_mi(hata):
            raise AnahtarHatasi(
                "cihaz TLS-PSK anahtarini reddetti (%s)"
                % (getattr(hata, "reason", None) or type(hata).__name__)
            ) from None
        raise
    except BaseException:
        tcp.close()
        raise


# --- websocket istemcisi ---

class WebSoket:
    """Bagli (TLS) bir soket uzerinde websocket istemcisi.

    Okuma iki katmanli: oku() soketten bir kez okuyup tampona ekler;
    isle() / mesajlar() tampondaki tam cerceveleri isler. Boylece bir cerceve iki
    TCP parcasina bolunse de zaman asimi cerceveyi bozmaz.
    """

    def __init__(self, sok, rastgele=os.urandom, azami_mesaj=AZAMI_MESAJ):
        self._sok = sok
        self._rastgele = rastgele
        self._azami = azami_mesaj
        self._tampon = bytearray()
        self._parca_op = None
        self._parcalar = []
        self._parca_boy = 0
        self._kuyruk = collections.deque()
        self.kapandi = False
        self.son_pong = None        # time.monotonic() — son pong ani
        self.son_okuma = None       # time.monotonic() — son okunan bayt

    # -- kurulum --

    @classmethod
    def el_sik(cls, sok, host, port=PORT, yol=YOL, zaman_asimi=10.0,
               rastgele=os.urandom, azami_mesaj=AZAMI_MESAJ):
        """HTTP/1.1 Upgrade -> 101. Origin basligi YOK (modul basligi).
        101 basligindan sonra ayni okumada gelen baytlar tamponda kalir."""
        istemci_anahtari = base64.b64encode(rastgele(16)).decode("ascii")
        host_basligi = host if port == PORT else "%s:%d" % (host, port)
        istek = ("GET %s HTTP/1.1\r\n"
                 "Host: %s\r\n"
                 "Upgrade: websocket\r\n"
                 "Connection: Upgrade\r\n"
                 "Sec-WebSocket-Key: %s\r\n"
                 "Sec-WebSocket-Version: 13\r\n"
                 "\r\n") % (yol, host_basligi, istemci_anahtari)
        ws = cls(sok, rastgele=rastgele, azami_mesaj=azami_mesaj)
        son_an = time.monotonic() + zaman_asimi
        sok.settimeout(zaman_asimi)
        sok.sendall(istek.encode("ascii"))
        while b"\r\n\r\n" not in ws._tampon:
            if len(ws._tampon) > AZAMI_BASLIK:
                raise WebSoketHatasi("yukseltme yaniti basligi cok uzun")
            ws._bir_kez_oku(son_an)
        bitis = ws._tampon.index(b"\r\n\r\n")
        baslik = bytes(ws._tampon[:bitis]).decode("latin-1")
        del ws._tampon[:bitis + 4]
        satirlar = baslik.split("\r\n")
        parcalar = satirlar[0].split(" ", 2)
        if len(parcalar) < 2 or parcalar[1] != "101":
            raise WebSoketHatasi("yukseltme reddedildi: %s"
                                 % satirlar[0][:80])
        basliklar = {}
        for satir in satirlar[1:]:
            ad, _, deger = satir.partition(":")
            basliklar[ad.strip().lower()] = deger.strip()
        if basliklar.get("upgrade", "").lower() != "websocket":
            raise WebSoketHatasi("Upgrade: websocket yok")
        if "upgrade" not in basliklar.get("connection", "").lower():
            raise WebSoketHatasi("Connection: Upgrade yok")
        if (basliklar.get("sec-websocket-accept")
                != kabul_anahtari(istemci_anahtari)):
            raise WebSoketHatasi("Sec-WebSocket-Accept tutmuyor")
        if basliklar.get("sec-websocket-extensions"):
            raise WebSoketHatasi("istenmeyen uzanti: %s"
                                 % basliklar["sec-websocket-extensions"])
        return ws

    # -- yazma (yalniz G/C is parcacigindan) --

    def _yaz(self, op, veri=b"", fin=True):
        if self.kapandi:
            raise Kapandi("websocket kapali")
        self._sok.sendall(cerceve_yap(op, veri, maske=self._rastgele(4),
                                      fin=fin))

    def gonder_metin(self, metin):
        self._yaz(OP_METIN, metin.encode("utf-8"))

    def ping(self, veri=b""):
        self._yaz(OP_PING, veri)

    def kapat(self, kod=1000, neden=""):
        """Kapatma cercevesi yollar (elden geldigince) ve soketi kapatir."""
        if not self.kapandi:
            try:
                self._sok.settimeout(1.0)
                self._yaz(OP_KAPAT, struct.pack("!H", kod)
                          + neden.encode("utf-8")[:123])
            except (OSError, Kapandi, ValueError):
                pass
        self.kapandi = True
        try:
            self._sok.close()
        except OSError:
            pass

    # -- okuma (yalniz G/C is parcacigindan) --

    def fileno(self):
        return self._sok.fileno()

    def bekleyen_var(self):
        """Soket okunmadan islenecek bayt var mi (tampon ya da TLS'in kendi
        tamponu)? select() TLS tamponunu goremez; once buna bakilir."""
        if self._tampon or self._kuyruk:
            return True
        bekleyen = getattr(self._sok, "pending", None)
        return bool(bekleyen and bekleyen())

    def _bir_kez_oku(self, son_an):
        """Soketten bir kez okur (son_an'a dek bekler) -> tampona ekler.
        Zaman asimi -> TimeoutError (tampon bozulmaz); EOF -> Kapandi."""
        kalan = None if son_an is None else son_an - time.monotonic()
        if kalan is not None and kalan <= 0:
            raise TimeoutError("websocket: zaman asimi")
        self._sok.settimeout(kalan)
        try:
            parca = self._sok.recv(OKUMA_PARCASI)
        except socket.timeout:
            raise TimeoutError("websocket: zaman asimi") from None
        except ssl.SSLError as hata:
            raise Kapandi("TLS hatasi: %s"
                          % (getattr(hata, "reason", None) or hata)) from None
        if not parca:
            self.kapandi = True
            raise Kapandi("karsi taraf baglantiyi kapatti")
        self._tampon += parca
        self.son_okuma = time.monotonic()

    def oku(self, zaman_asimi):
        """Soketten bir kez okur (en cok zaman_asimi sn bekler)."""
        self._bir_kez_oku(time.monotonic() + zaman_asimi)

    def isle(self):
        """Tampondaki tam cerceveleri isler; tamamlanan metin mesajlari
        sirayla kuyruga girer (mesajlar() / al() ceker). Ping'e pong
        doner, pong'u kaydeder; kapatma cercevesine kapatmayla cevap verip
        Kapandi firlatir."""
        while True:
            sonuc = cerceve_coz(self._tampon, maskeli_olmali=False,
                                azami=self._azami)
            if sonuc is None:
                return
            fin, op, veri, tuketilen = sonuc
            del self._tampon[:tuketilen]
            if op == OP_PING:
                self._yaz(OP_PONG, veri)
            elif op == OP_PONG:
                self.son_pong = time.monotonic()
            elif op == OP_KAPAT:
                kod, neden = kapatma_verisi(veri)
                self.kapat(kod if kod is not None and kod >= 1000
                           else 1000)
                raise Kapandi("karsi taraf kapatti (%s %s)"
                              % (kod, neden), kod=kod)
            else:
                mesaj = self._parca_ekle(fin, op, veri)
                if mesaj is not None:
                    self._kuyruk.append(mesaj)

    def mesajlar(self):
        """isle() + kuyruktaki butun tam metin mesajlarini (sirayla) ceker."""
        self.isle()
        cikan = list(self._kuyruk)
        self._kuyruk.clear()
        return cikan

    def _parca_ekle(self, fin, op, veri):
        if op == OP_DEVAM:
            if self._parca_op is None:
                raise WebSoketHatasi("baslangici olmayan devam cercevesi")
        else:
            if self._parca_op is not None:
                raise WebSoketHatasi("parcali mesaj bitmeden yeni mesaj")
            self._parca_op = op
            self._parcalar = []
            self._parca_boy = 0
        self._parcalar.append(veri)
        self._parca_boy += len(veri)
        if self._parca_boy > self._azami:
            raise WebSoketHatasi("mesaj cok buyuk")
        if not fin:
            return None
        op, butun = self._parca_op, b"".join(self._parcalar)
        self._parca_op, self._parcalar, self._parca_boy = None, [], 0
        if op != OP_METIN:
            raise WebSoketHatasi("ikili mesaj beklenmiyordu (TLS kipinde "
                                 "cihaz metin yollar)")
        try:
            return butun.decode("utf-8")
        except UnicodeDecodeError:
            raise WebSoketHatasi("metin mesaji UTF-8 degil") from None

    def okunabilir_bekle(self, zaman_asimi, uyandirici=None):
        """select(): soket ya da uyandirici okunabilir olana dek bekler ->
        (soket_hazir, uyandirici_hazir). Tamponda is varsa beklemez."""
        if self.bekleyen_var():
            return True, False
        izlenen = [self._sok] + ([uyandirici] if uyandirici is not None
                                 else [])
        hazir, _, _ = select.select(izlenen, [], [], max(0.0, zaman_asimi))
        return self._sok in hazir, (uyandirici is not None
                                    and uyandirici in hazir)

    def al(self, zaman_asimi):
        """Siradaki metin mesaji (ping/pong arada islenir). Engelleyici:
        el sikismada ve testlerde kullanilir. Zaman asimi -> TimeoutError."""
        son_an = time.monotonic() + zaman_asimi
        while True:
            self.isle()
            if self._kuyruk:
                return self._kuyruk.popleft()
            self._bir_kez_oku(son_an)
