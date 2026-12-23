"""Google Cast alici denetimi — soundbar'in sesi, yerel ag, bulutsuz, HA'siz.

Samsung HW-Q800C (ve "Chromecast built-in" her ses cihazi) 8009 kapisinda
Cast alicisi calistirir. Bu surucu yalniz ALICI DENETIMINI konusur: durum
oku, ses duzeyi, sessize al, calisan Cast uygulamasini durdur. Uygulama
baslatmaz (LAUNCH yok), medya oynatmaz — yani kendiliginden ses cikarmaz.

cihazlar.json kaydi:
  adres       soundbar'in IP'si (modemden sabit IP ver)
  port        ops. — Cast kapisi (vars. 8009)
  ses_tavani  ops. — 1-100; `ses` ve `ses_yukselt` bunun ustune cikmaz
              (yanlis duyulan "sesi 100 yap" icin emniyet). Kumandayla
              tavanin ustune cikilmissa surucu sesi kendiliginden KISMAZ.
Gizli bilgi (token/anahtar) YOK: Cast alici denetimi eslestirme istemez.

Eylemler TV surucusuyle (webos.py) ayni adlarda: ses(0-100), ses_kis,
ses_yukselt, sessiz, sesi_ac, durdur, durum, saglik.
`ac` / `kapat` BILEREK yok (asagida None): Cast aliciyi acip kapatamaz;
soundbar TV ile birlikte HDMI uzerinden acilir/kapanir. None oldugu icin
eylem("kapat") KeyError verir -> sunucu "bunu yapamiyor" der ve panel
calismayan Ac/Kapat dugmesi cizmez.

Protokol (kaynak: openscreen cast/common/channel — cast_channel.proto,
message_framer.cc, message_util.h; alici mesajlari: pychromecast
socket_client.py + controllers/receiver.py):
  * TLS uzerinde cerceve = 4 bayt buyuk-uclu govde boyu + protobuf
    CastMessage govdesi (en cok 64 KiB).
  * CastMessage: protocol_version(1)=0, source_id(2), destination_id(3),
    namespace(4), payload_type(5)=0 STRING, payload_utf8(6)=JSON metni.
    Protobuf kodlamasi burada elle yazildi (bagimlilik yok); baytlar
    tests/test_cast_kodlama.py'de resmi protobuf ciktisiyla birebir sinanir.
  * Oturum: "sender-0" -> "receiver-0". Once tp.connection ad alaninda
    {"type":"CONNECT"}; sonra receiver ad alaninda istek (GET_STATUS,
    SET_VOLUME {"volume":{"level":0-1}} / {"volume":{"muted":bool}}, STOP
    {"sessionId"}), her istekte artan requestId; yanit ayni requestId'li
    RECEIVER_STATUS. Alici tp.heartbeat'te PING yollarsa PONG donulur.
  Her eylem tek baglantida "baglan -> yap -> kop" kosar (webos.py gibi);
  kalici baglanti/kalp atisi dongusu yok.

TLS — neyin dogrulandigi ve neyin DOGRULANMADIGI (tek yer: tls_baglami):
  Baglanti sifrelidir ama karsi tarafin kimligi DOGRULANMAZ (CERT_NONE).
  Neden: Cast alicisi TLS'te kendinden imzali, birkac gunde bir yenilenen
  bir sertifika sunar (Chromium cast_auth_util.cc: omru 4 gunu gecen
  sertifika reddedilir) — bir kok sertifikaya baglanamaz, sabitlenemez de.
  Gercek kimlik dogrulamasi ayri bir adimdir (tp.deviceauth: alici, Google
  Cast kokune cikan cihaz sertifikasiyla nonce + TLS sertifikasini imzalar);
  RSA imza ve X.509 zincir dogrulamasi standart kutuphanede olmadigi icin
  YAPILMADI. Referans istemci pychromecast (Home Assistant'in kullandigi)
  de dogrulamaz.
  Sonuc: bu kanaldan hicbir sir gitmez (anahtar/token yok). Ev agindaki
  kotu niyetli bir cihaz soundbar'i taklit ederse sahte durum gosterebilir
  ya da komutlari yutabilir; daha fazlasini yapamaz.

⚠️ Gercek soundbar'la DENENMEDI. Ilk bakilacak yerler: (1) Cast sesi
soundbar'in ana sesi mi (HDMI/TV dinlerken de etkiliyor mu) — belgede yok,
ancak cihazda gorulur; (2) _ham_durum()'da volume.controlType "fixed" ise
alici Cast'ten ses ayarina izin vermiyor; (3) soundbar beklemedeyken 8009'un acik
kalip kalmadigi (kapaniyorsa durum "acik: false" doner, ariza sayilmaz).
"""
import json
import socket
import ssl
import struct
import time

from ev.surucu import KAPALI, Surucu, kaydet

PORT = 8009
BAGLANTI_ZAMANASIMI_SN = 3.0
ISTEK_ZAMANASIMI_SN = 5.0   # bir istek + yaniti icin TOPLAM sure
SES_ADIMI = 5
AZAMI_GOVDE = 65536         # openscreen message_framer.cc: kMaxBodySize

NS_BAGLANTI = "urn:x-cast:com.google.cast.tp.connection"
NS_KALP = "urn:x-cast:com.google.cast.tp.heartbeat"
NS_ALICI = "urn:x-cast:com.google.cast.receiver"
GONDEREN = "sender-0"
ALICI = "receiver-0"
KULLANICI_ARACI = "ev-kontrol"

# CastMessage alanlari: (alan no << 3) | tel turu
_ET_SURUM = 0x08        # 1, varint
_ET_KAYNAK = 0x12       # 2, uzunluklu
_ET_HEDEF = 0x1a        # 3, uzunluklu
_ET_AD_ALANI = 0x22     # 4, uzunluklu
_ET_YUK_TURU = 0x28     # 5, varint
_ET_YUK_METIN = 0x32    # 6, uzunluklu
_SURUM_CASTV2_1_0 = 0
_YUK_METIN = 0


class CastHatasi(RuntimeError):
    """Soundbar'a ulasildi ama Cast konusmasi yurumedi (ariza)."""


class CastUlasilamadi(CastHatasi):
    """Soundbar'a hic baglanilamadi — kapali ya da agda degil (ariza degil)."""


# --- protobuf (yalniz CastMessage'in gerektirdigi kadar) ---

def _varint(sayi):
    parcalar = bytearray()
    while True:
        bayt = sayi & 0x7f
        sayi >>= 7
        if sayi:
            parcalar.append(bayt | 0x80)
        else:
            parcalar.append(bayt)
            return bytes(parcalar)


def _varint_oku(veri, konum):
    """(deger, sonraki konum); yarim ya da 10 bayttan uzun varint -> hata."""
    deger = 0
    for sira in range(10):
        if konum >= len(veri):
            raise CastHatasi("soundbar'dan bozuk mesaj geldi (yarim sayi)")
        bayt = veri[konum]
        konum += 1
        deger |= (bayt & 0x7f) << (7 * sira)
        if not bayt & 0x80:
            return deger, konum
    raise CastHatasi("soundbar'dan bozuk mesaj geldi (bitmeyen sayi)")


def _uzunluklu(etiket, veri):
    return bytes([etiket]) + _varint(len(veri)) + veri


def mesaj_kodla(ad_alani, yuk, kaynak=GONDEREN, hedef=ALICI):
    """Tek Cast cercevesi: 4 bayt govde boyu + CastMessage govdesi.

    yuk sozlukse JSON'a cevrilir (anahtar sirasi korunur, bosluksuz); metinse
    oldugu gibi gider. Sifir degerli zorunlu alanlar (surum, yuk turu) da
    yazilir: proto2 `required`, yazilmazsa alici mesaji atar.
    """
    metin = yuk if isinstance(yuk, str) else json.dumps(
        yuk, separators=(",", ":"), ensure_ascii=False)
    govde = (bytes([_ET_SURUM, _SURUM_CASTV2_1_0])
             + _uzunluklu(_ET_KAYNAK, kaynak.encode("utf-8"))
             + _uzunluklu(_ET_HEDEF, hedef.encode("utf-8"))
             + _uzunluklu(_ET_AD_ALANI, ad_alani.encode("utf-8"))
             + bytes([_ET_YUK_TURU, _YUK_METIN])
             + _uzunluklu(_ET_YUK_METIN, metin.encode("utf-8")))
    if len(govde) > AZAMI_GOVDE:
        raise CastHatasi("Cast mesaji cok buyuk (%d bayt)" % len(govde))
    return struct.pack(">I", len(govde)) + govde


def mesaj_coz(govde):
    """CastMessage govdesi -> {"kaynak", "hedef", "ad_alani", "yuk"}.

    "yuk" JSON METNIDIR (cozulmemis); ikili yuklu mesajda None. Tanimadigimiz
    alanlar tel turune gore atlanir (ileride eklenen alanlar bizi bozmasin).
    """
    alanlar = {_ET_KAYNAK: None, _ET_HEDEF: None, _ET_AD_ALANI: None,
               _ET_YUK_METIN: None}
    konum = 0
    while konum < len(govde):
        etiket, konum = _varint_oku(govde, konum)
        tel_turu = etiket & 7
        if tel_turu == 0:
            _, konum = _varint_oku(govde, konum)
            continue
        if tel_turu == 2:
            boy, konum = _varint_oku(govde, konum)
        elif tel_turu == 1:
            boy = 8
        elif tel_turu == 5:
            boy = 4
        else:
            raise CastHatasi("soundbar'dan bozuk mesaj geldi (tel turu %d)"
                             % tel_turu)
        if konum + boy > len(govde):
            raise CastHatasi("soundbar'dan bozuk mesaj geldi (yarim alan)")
        if tel_turu == 2 and etiket in alanlar:
            try:
                alanlar[etiket] = govde[konum:konum + boy].decode("utf-8")
            except UnicodeDecodeError as hata:
                raise CastHatasi("soundbar'dan bozuk mesaj geldi "
                                 "(gecersiz metin)") from hata
        konum += boy
    return {"kaynak": alanlar[_ET_KAYNAK], "hedef": alanlar[_ET_HEDEF],
            "ad_alani": alanlar[_ET_AD_ALANI], "yuk": alanlar[_ET_YUK_METIN]}


def cerceve_boyu(baslik):
    """4 baytlik basliktan govde boyu; 0 ya da 64 KiB ustu reddedilir
    (govde icin bellek ayrilmadan ONCE)."""
    boy = struct.unpack(">I", baslik)[0]
    if boy == 0 or boy > AZAMI_GOVDE:
        raise CastHatasi("soundbar'dan gecersiz cerceve boyu geldi (%d); "
                         "8009 kapisinda Cast konusulmuyor olabilir" % boy)
    return boy


# --- tasima ---

def tls_baglami():
    """Sifreli ama DOGRULAMASIZ — gerekcesi ve sinirlari modul basliginda."""
    baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    baglam.check_hostname = False
    baglam.verify_mode = ssl.CERT_NONE
    return baglam


def akis_ac(adres, port):
    """Soundbar'a TLS baglantisi acar -> soket. Testler bunu sahteler.

    TCP baglantisi kurulamiyorsa CastUlasilamadi (kapali cihaz: normal);
    kapi acik ama TLS yurumuyorsa CastHatasi (ariza).
    """
    try:
        ham = socket.create_connection((adres, port),
                                       timeout=BAGLANTI_ZAMANASIMI_SN)
    except OSError as hata:
        raise CastUlasilamadi(
            "soundbar'a ulasilamadi (kapali ya da agda degil)") from hata
    try:
        return tls_baglami().wrap_socket(ham)
    except (OSError, ValueError) as hata:  # ssl.SSLError da OSError'dur
        ham.close()
        raise CastHatasi("soundbar ile sifreli baglanti kurulamadi (%s)"
                         % type(hata).__name__) from hata


class CastKanal:
    """Acik bir akis (soket yuzu: sendall/recv/settimeout/close) ustunde
    platform alicisiyla ("receiver-0") istek-yanit oturumu."""

    def __init__(self, akis, zamanasimi=ISTEK_ZAMANASIMI_SN,
                 saat=time.monotonic):
        self._akis = akis
        self._zamanasimi = zamanasimi
        self._saat = saat
        self._tampon = b""
        self._istek_no = 0

    def _yaz(self, ad_alani, yuk):
        try:
            self._akis.sendall(mesaj_kodla(ad_alani, yuk))
        except OSError as hata:
            raise CastHatasi("soundbar'a komut yazilamadi (%s)"
                             % type(hata).__name__) from hata

    def _tam_oku(self, adet, son):
        """Tamponda `adet` bayt olana dek okur; `son` anini asarsa hata."""
        while len(self._tampon) < adet:
            kalan = son - self._saat()
            if kalan <= 0:
                raise CastHatasi("soundbar zamaninda yanit vermedi")
            try:
                self._akis.settimeout(kalan)
                parca = self._akis.recv(65536)
            except socket.timeout as hata:
                raise CastHatasi("soundbar zamaninda yanit vermedi") from hata
            except OSError as hata:
                raise CastHatasi("soundbar baglantisi koptu (%s)"
                                 % type(hata).__name__) from hata
            if not parca:
                raise CastHatasi("soundbar baglantisi koptu")
            self._tampon += parca
        veri, self._tampon = self._tampon[:adet], self._tampon[adet:]
        return veri

    def _mesaj_oku(self, son):
        boy = cerceve_boyu(self._tam_oku(4, son))
        return mesaj_coz(self._tam_oku(boy, son))

    def baglan(self):
        """Sanal baglantiyi acar; alici buna yanit yollamaz."""
        self._yaz(NS_BAGLANTI, {"type": "CONNECT", "origin": {},
                                "userAgent": KULLANICI_ARACI})

    def istek(self, yuk):
        """Aliciya tek istek; ayni requestId'li RECEIVER_STATUS yanitini
        dondurur. Araya giren PING yanitlanir, ilgisiz mesajlar atlanir."""
        self._istek_no += 1
        no = self._istek_no
        self._yaz(NS_ALICI, dict(yuk, requestId=no))
        son = self._saat() + self._zamanasimi
        while True:
            mesaj = self._mesaj_oku(son)
            try:
                veri = json.loads(mesaj["yuk"]) if mesaj["yuk"] else None
            except ValueError:
                veri = None
            if not isinstance(veri, dict):
                continue
            tur = veri.get("type")
            if mesaj["ad_alani"] == NS_KALP and tur == "PING":
                self._yaz(NS_KALP, {"type": "PONG"})
            elif mesaj["ad_alani"] == NS_BAGLANTI and tur == "CLOSE":
                raise CastHatasi("soundbar Cast baglantisini kapatti")
            elif mesaj["ad_alani"] == NS_ALICI and veri.get("requestId") == no:
                if tur != "RECEIVER_STATUS":
                    raise CastHatasi(
                        "soundbar istegi reddetti: %s (%s)"
                        % (tur, veri.get("reason", "neden belirtilmedi")))
                return veri

    def kapat(self):
        """Sanal baglantiyi kapatmayi dener, sonra akisi kapatir."""
        try:
            self._akis.sendall(mesaj_kodla(NS_BAGLANTI, {"type": "CLOSE"}))
        except OSError:
            pass
        try:
            self._akis.close()
        except OSError:
            pass


# --- durum cozumleme ---

def _ses_bilgisi(yanit):
    durum = yanit.get("status") if isinstance(yanit, dict) else None
    ses = durum.get("volume") if isinstance(durum, dict) else None
    return (durum if isinstance(durum, dict) else {},
            ses if isinstance(ses, dict) else {})


def _yuzde(seviye):
    """Cast seviyesi (0.0-1.0) -> 0-100 tam sayi; sayi degilse None."""
    if isinstance(seviye, bool) or not isinstance(seviye, (int, float)):
        return None
    return max(0, min(100, int(round(seviye * 100))))


def _calisan_uygulama(durum):
    """Calisan (bos ekran olmayan) ilk Cast uygulamasi ya da None."""
    for uygulama in durum.get("applications") or []:
        if isinstance(uygulama, dict) and not uygulama.get("isIdleScreen"):
            return uygulama
    return None


@kaydet("cast")
class CastSurucu(Surucu):
    # Cast aliciyi acip kapatamaz (bkz. modul basligi): None -> eylem()
    # KeyError verir, eylem_listesi() bunlari saymaz.
    ac = None
    kapat = None

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        if not cihaz.get("adres"):
            raise ValueError("cast cihazi icin adres (IP) gerekli")
        self._port = int(cihaz.get("port", PORT))
        tavan = cihaz.get("ses_tavani")
        if tavan is not None and (type(tavan) is not int
                                  or not 1 <= tavan <= 100):
            raise ValueError("ses_tavani 1-100 arasi tam sayi olmali: %r"
                             % (tavan,))
        self._tavan = tavan if tavan is not None else 100
        if tavan is not None:
            # panel surgusu tavanin ustunu hic sunmasin (panel_bilgi.py)
            self.EYLEM_BILGI = {"ses": {"en_cok": tavan}}

    # --- dikis noktasi: gercek ag yalniz akis_ac'ta ---

    def _kanal(self, islem):
        """Baglan -> islem(kanal) -> kop; islemin sonucunu dondurur."""
        kanal = CastKanal(akis_ac(self.cihaz["adres"], self._port))
        try:
            kanal.baglan()
            return islem(kanal)
        finally:
            kanal.kapat()

    @staticmethod
    def _durum_sor(kanal):
        return kanal.istek({"type": "GET_STATUS"})

    @staticmethod
    def _ayarlanabilir_ses(kanal):
        """Su anki ses (0-100). Okunamiyorsa ya da alici ses ayarina izin
        vermiyorsa hata — komut yollanmadan once."""
        _, ses = _ses_bilgisi(CastSurucu._durum_sor(kanal))
        if ses.get("controlType") == "fixed":
            raise CastHatasi("soundbar Cast uzerinden ses ayarina izin "
                             "vermiyor (sabit ses bildiriyor)")
        simdiki = _yuzde(ses.get("level"))
        if simdiki is None:
            # Tahmin yurutmek tehlikeli: bilinmeyen sesi "orta" saymak
            # ses_kis()'i SESI YUKSELTEN bir komuta cevirebilir.
            raise CastHatasi("ses seviyesi okunamadi")
        return simdiki

    @staticmethod
    def _seviye_yaz(kanal, yuzde):
        kanal.istek({"type": "SET_VOLUME", "volume": {"level": yuzde / 100}})

    # --- sozlesme ---

    def durum(self):
        """Acik mi, ses seviyesi (0-100), sessizde mi, calan Cast uygulamasi."""
        try:
            yanit = self._kanal(self._durum_sor)
        except CastUlasilamadi:
            # kapali soundbar ile yanlis adres ayirt edilemez: cevap yok
            return {"acik": False, "ulasiliyor": False}
        durum, ses = _ses_bilgisi(yanit)
        sessiz = ses.get("muted")
        # Panel tanimadigi her alani kartta yazar: burada yalniz TV ile ortak
        # alanlar var; alicinin ham bildirdigi icin _ham_durum().
        ozet = {"acik": durum.get("isStandBy") is not True,
                "ses": _yuzde(ses.get("level")),
                "sessiz": sessiz if isinstance(sessiz, bool) else None}
        uygulama = _calisan_uygulama(durum)
        if uygulama and uygulama.get("displayName"):
            ozet["uygulama"] = uygulama["displayName"]
        return ozet

    def _ham_durum(self):
        """Alicinin bildirdigi durum, oldugu gibi (teshis icin; eylem degil).

        Ilk gercek denemede bakilacaklar: volume.controlType ("master" = ana
        ses, "attenuation" = yalniz kisma, "fixed" = ayarlanamaz),
        volume.stepInterval, isStandBy, isActiveInput, applications.
        """
        durum, _ = _ses_bilgisi(self._kanal(self._durum_sor))
        return durum

    def saglik(self):
        # Soundbar'in kapali/agda olmamasi ariza degil (TV gibi): yoksa her
        # kapanista telefona bildirim giderdi. Baglanip da Cast konusamamak
        # (CastHatasi) arizadir ve yukari cikar. Cevap yoksa KAPALI: saglik
        # takibi "kapali" der, "tamam" demez.
        try:
            self._kanal(self._durum_sor)
        except CastUlasilamadi:
            return KAPALI
        return None

    # --- ses ---

    def ses(self, deger):
        """Ses seviyesi, 0-100."""
        hedef = max(0, min(self._tavan, int(deger)))

        def ayarla(kanal):
            self._ayarlanabilir_ses(kanal)
            self._seviye_yaz(kanal, hedef)
        self._kanal(ayarla)

    def _ses_kaydir(self, fark):
        def kaydir(kanal):
            simdiki = self._ayarlanabilir_ses(kanal)
            hedef = max(0, min(100, simdiki + fark))
            if fark > 0:
                # tavan yalniz yukselisi keser; kumandayla tavanin ustune
                # cikilmissa "yukselt" sesi asagi cekmez
                hedef = max(simdiki, min(hedef, self._tavan))
            if hedef != simdiki:
                self._seviye_yaz(kanal, hedef)
        self._kanal(kaydir)

    def ses_kis(self):
        """Sesi 5 adim kisar."""
        self._ses_kaydir(-SES_ADIMI)

    def ses_yukselt(self):
        """Sesi 5 adim yukseltir."""
        self._ses_kaydir(SES_ADIMI)

    def _sessiz_yaz(self, sessiz):
        self._kanal(lambda kanal: kanal.istek(
            {"type": "SET_VOLUME", "volume": {"muted": sessiz}}))

    def sessiz(self):
        self._sessiz_yaz(True)

    def sesi_ac(self):
        self._sessiz_yaz(False)

    # --- Cast uygulamasi ---

    def durdur(self):
        """Soundbar'a Cast ile yayin yapan uygulamayi durdurur (TV sesini degil)."""
        def durdur(kanal):
            durum, _ = _ses_bilgisi(self._durum_sor(kanal))
            uygulama = _calisan_uygulama(durum)
            if uygulama and uygulama.get("sessionId"):
                kanal.istek({"type": "STOP",
                             "sessionId": uygulama["sessionId"]})
        self._kanal(durdur)
