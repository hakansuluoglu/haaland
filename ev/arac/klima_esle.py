"""Samsung klimayla bir kerelik eslestirme (token alma).

Kullanim (depo kokunden):
    python -m ev.arac.klima_esle --adres 192.168.1.X

🧑 Klimanin yaninda, kumanda elinde ol. Klima fiste ama KAPALI olmali.
Arac "ŞİMDİ aç" deyince kumandadan klimayi ac (60 saniye bekler). Sonra:
  - token ev/gizli.json'a (samsung_klima_token_<adres>) yazilir — ekrana
    ASLA yazilmaz; dosya yalniz sahibince okunur (kip 600),
  - ev/cihazlar.json'a eklenecek kayit TASLAK olarak basilir (otomatik
    yazilmaz; hue_esle / kesfet ile ayni kural).
Yeniden kosmak zararsiz: token gecerliyse klimaya dokunmaz, yalniz kaydi
basar.

On kosul: istemci sertifikasi (ac14k_m.pem) yerinde olmali — varsayilan
~/.config/ev/ac14k_m.pem, baska yer icin --sertifika. Dosya depoda yok;
nereden alinacagi ev/README.md "Samsung klima" bolumunde.

Akis (kaynak: ismaelrivas/samsungrac `token_acquirer_yaml.py` +
`auth_flows/samsungrac_auth.yaml`; cicciovo/homebridge-samsung-
airconditioner README + `Server8889.py`; openHAB "NewGen Samsung AC
Protocol" basligi):
  1. Bu makinede 8889'da TLS sunucusu acilir (ayni sertifikayla).
  2. Klimaya POST https://<klima>:8888/devicetoken/request yollanir.
     Yaniti onemli degil (referans entegrasyon okuyup yok sayiyor):
     yalniz baglanamama ve "sertifika gonderilmedi" yaniti durdurur.
  3. Kullanici klimayi acar; klima bize baglanip
     POST /devicetoken/response {"DeviceToken": "..."} yollar.

⚠️ Bu aracin gercek bir klimadan token aldigi kayitli degil: suruculer
bir gercek klimada calisti (ev/suruculer/samsung_klima.py basligi), ama o
klimanin token'inin bu aracla alinip alinmadigi ve hangi isletim
sisteminde yapildigi yazili degil. Denenmemis say. Kaynaklar su uc noktada
ayrisiyor; ilk denemede tutmazsa buralara bak:
  - Istek bicimi: `DeviceToken` JSON govdede mi baslikta mi — ikisi
    birden gonderiliyor.
  - `Host` basligi: surdurulen entegrasyon "<bizim IP>:8889" yolluyor
    (burada da oyle); eski curl tarifinde klimanin kendi adresi gidiyordu.
  - Neyle acilacagi: cogu tarif "klimayi ac" (kumanda) diyor, biri ic
    unitenin ustundeki dugmeyi sart kosuyor; sure 20-60 sn arasi yaziyor.

Lisans notu: _TAMAM / _OLMADI hazir HTTP yanitlari ve _TOKEN_DESENI
ismaelrivas/samsungrac'in auth_flows/samsungrac_auth.yaml dosyasindan
uyarlandi. O deponun README'si lisansini MIT olarak bildiriyor (ayri bir
LICENSE dosyasi ve telif satiri yok). Oteki kaynaklar (cicciovo, openHAB)
yalniz protokol bilgisi icin okundu. Ayrinti: THIRD-PARTY-NOTICES.md (depo
koku).
"""
import argparse
import errno
import json
import re
import socket
import ssl
import sys
import time
from pathlib import Path

from ev import arac, kayit
from ev.arac import hue_esle
from ev.suruculer import samsung_klima as sk

DINLEME_PORTU = 8889
SURE_SN = 60
BAGLANTI_SN = 10.0
# Eslestirme isteginin yaniti icin beklenen sure; yanit gelmese de
# dinlemeye gecilir (referans entegrasyon 5 sn bekleyip yaniti yok sayiyor).
ISTEK_SN = 5.0
AZAMI_ISTEK = 64 * 1024
# Eslestirme isteginde giden yer tutucu; butun kaynaklarda bu deger.
YER_TUTUCU = "xxxxxxxxxxx"
KOMUT = arac.komut("klima_esle")

_TOKEN_DESENI = re.compile(r'DeviceToken["\s:=]+([^"\s}&]+)')
_TAMAM = (b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
          b"Content-Length: 2\r\nConnection: close\r\n\r\nOK")
_OLMADI = (b"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain\r\n"
           b"Content-Length: 15\r\nConnection: close\r\n\r\nToken not found")


# --- klimanin geri aramasi ---

def token_ayikla(ham):
    """Klimanin gonderdigi istekten (ham bayt) token; yoksa/yarimsa None.

    Beklenen govde {"DeviceToken": "..."}; govde yarim gelmisse (kapanmamis
    tirnak) None doner ki okuma surdurulsun.
    """
    metin = ham.decode("utf-8", "ignore")
    ayrac = re.search(r"\r?\n\r?\n", metin)
    govde = metin[ayrac.end():] if ayrac else metin
    try:
        veri = json.loads(govde)
        aday = veri.get("DeviceToken") if isinstance(veri, dict) else None
    except ValueError:
        aday = None
        if not govde.lstrip().startswith("{"):   # form bicimi: DeviceToken=..
            bulunan = _TOKEN_DESENI.search(govde)
            aday = bulunan.group(1) if bulunan else None
    if aday == YER_TUTUCU or not sk._token_gecerli_bicimde(aday):
        return None
    return aday


def istekten_token_oku(baglanti):
    """Acik (TLS) baglantidan klimanin istegini okur, yanitlar; token | None.
    Token yanita ASLA yazilmaz."""
    ham, token = b"", None
    while len(ham) < AZAMI_ISTEK:
        try:
            parca = baglanti.recv(4096)
        except OSError:   # zaman asimi, kopma, kapanis bildirimsiz EOF
            break
        if not parca:
            break
        ham += parca
        token = token_ayikla(ham)
        if token:
            break
    if ham:
        try:
            baglanti.sendall(_TAMAM if token else _OLMADI)
        except OSError:
            pass
    return token


class Dinleyici:
    """Klimanin token'i yollayacagi TLS sunucusu (8889)."""

    def __init__(self, baglam, soket):
        self._baglam, self._soket = baglam, soket

    def bekle(self, sure_sn, beklenen_adres=None, saat=time.monotonic):
        """sure_sn boyunca baglanti kabul eder; token gelirse dondurur,
        sure dolarsa None. Klimadan gelmeyen baglanti okunmadan kapatilir."""
        bitis = saat() + sure_sn
        while True:
            kalan = bitis - saat()
            if kalan <= 0:
                return None
            self._soket.settimeout(min(kalan, 1.0))
            try:
                ham, kimden = self._soket.accept()
            except socket.timeout:
                continue
            except OSError:
                return None
            baglanti = ham
            try:
                if beklenen_adres and kimden[0] != beklenen_adres:
                    continue
                ham.settimeout(BAGLANTI_SN)
                baglanti = self._baglam.wrap_socket(ham, server_side=True)
                token = istekten_token_oku(baglanti)
            except (ssl.SSLError, OSError):
                continue   # el sikisma tutmadi: sonraki denemeyi bekle
            finally:
                for s in {id(baglanti): baglanti, id(ham): ham}.values():
                    try:
                        s.close()
                    except OSError:
                        pass
            if token:
                return token

    def kapat(self):
        try:
            self._soket.close()
        except OSError:
            pass


def dinleyici_ac(sertifika, adres, port=DINLEME_PORTU):
    """Gercek dinleyiciyi kurar (testler bu fonksiyonu sahteler). Yalniz ev
    agindaki arayuze baglanir; port doluysa OSError."""
    baglam = sk.tls_baglami(sertifika, sunucu=True)
    soket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        soket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        soket.bind((adres, port))
        soket.listen(4)
    except BaseException:
        soket.close()
        raise
    return Dinleyici(baglam, soket)


def yerel_ip(hedef):
    """Bu makinenin, klimaya giden arayuzdeki IP'si; bulunamazsa None.

    UDP soketinde connect() paket GONDERMEZ, yalniz "bu hedefe hangi
    arayuzden cikardim" sorusunu cekirdege sordurur (ev/sunucu.py
    lan_adresi ile ayni yontem).
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((hedef, 9))
        adres = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if adres.startswith(("127.", "0.")) else adres


# --- akis ---

def _ekrana(satir):
    # flush: "ŞİMDİ aç" satiri beklemeden ONCE gorunsun (boru/dosya olsa da).
    print(satir, flush=True)


def _maskele(hata, *sirlar):
    """Hata metni; icinde token gecerse yildizlanir (son savunma hatti)."""
    metin = str(hata)
    for sir in sirlar:
        if sir and isinstance(sir, str):
            metin = metin.replace(sir, "***")
    return metin


def _klimayi_oku(adres, token, sertifika):
    """Token'la durumu okur -> (ilk cihaz sozlugu | None, parmak izi)."""
    yanit = sk.http_istek(adres, "GET", "/devices", token=token,
                          sertifika=sertifika)
    veri = sk.yanit_denetle(yanit, token)
    cihazlar = veri.get("Devices") if isinstance(veri, dict) else None
    ilk = cihazlar[0] if isinstance(cihazlar, list) and cihazlar else None
    return (ilk if isinstance(ilk, dict) else None), yanit.parmak_izi


def _tanit(yaz, cihaz):
    if not cihaz:
        return
    sicaklik = sk._al(cihaz, "Temperatures", 0, "current")
    guc = sk._al(cihaz, "Operation", "power")
    yaz("Klima yanıt veriyor: model %s, şu an %s%s."
        % (cihaz.get("description") or "bilinmiyor",
           {"On": "açık", "Off": "kapalı"}.get(guc, "durumu bilinmiyor"),
           ", oda %s °C" % sicaklik if sicaklik is not None else ""))


def _taslak_bas(yaz, kimlik, adres, token_adi, parmak_izi):
    kayit_ = {"ad": "Klima", "takma_adlar": [], "oda": "salon",
              "tur": "klima", "surucu": "samsung_klima", "adres": adres,
              "token_adi": token_adi}
    if parmak_izi:
        kayit_["parmak_izi"] = parmak_izi
    yaz("Aşağıdaki kaydı ev/cihazlar.json dosyasına ekle. \"ad\" ve \"oda\" "
        "alanlarını kendi söyleyişine göre düzelt:")
    yaz(json.dumps({kimlik: kayit_}, indent=2, ensure_ascii=False))
    yaz("Not: \"parmak_izi\" klimanın sertifikasının parmak izidir (sır "
        "değil); o satır durdukça token, o adrese sonradan yerleşen başka "
        "bir cihaza gönderilmez.")


def _sertifika_yok(yaz, sertifika, ayrinti):
    yaz("Klimayla konuşmak için gereken sertifika dosyasını kullanamadım:")
    yaz("  %s" % sertifika)
    yaz("ac14k_m.pem dosyasını tam bu konuma koy (ya da yerini --sertifika "
        "ile göster), sonra komutu yeniden çalıştır.")
    yaz("Dosyanın nereden alınacağı: ev/README.md, \"Samsung klima\" "
        "bölümü.")
    yaz("Teknik ayrıntı (yardımcına göster): %s" % ayrinti)
    return 1


def _sure_doldu(yaz, sure_sn):
    yaz("Süre doldu: %d saniyede klimadan token gelmedi. Hiçbir şey "
        "kaydedilmedi; klimada da bir değişiklik yok." % sure_sn)
    yaz("En sık nedenler, sırayla:")
    yaz("  1. Klima başta kapalı değildi. Kumandadan kapat, 10 saniye bekle, "
        "komutu yeniden çalıştır.")
    yaz("  2. Bu bilgisayar gelen bağlantıyı engelledi (%d numaralı kapı). "
        "macOS \"gelen bağlantılara izin ver?\" diye sorduysa \"İzin Ver\" "
        "de; güvenlik duvarı açıksa bu deneme için kapat." % DINLEME_PORTU)
    yaz("  3. Kumanda yetmedi: komutu yeniden çalıştır ve bu kez klimayı "
        "iç ünitenin üstündeki açma düğmesinden aç.")
    yaz("Üçü de olmadıysa bu klimanın yazılımı yerel eşleştirmeyi "
        "desteklemiyor olabilir; yardımcına bu çıktıyı göster.")
    return 1


def calistir(adres, sertifika=None, token_adi=None, kimlik="klima",
             gizli_dosya=None, sure_sn=SURE_SN, sor=input, yaz=_ekrana):
    """Tum akis; cikis kodu doner (0 = tamam). Token'i asla `yaz`a vermez."""
    gizli_dosya = Path(gizli_dosya or kayit.GIZLI_DOSYA)
    sertifika = Path(sertifika).expanduser() if sertifika \
        else sk.sertifika_yolu()
    ad = token_adi or sk.token_adi(adres)
    token = eski = None
    dinleyici = None
    try:
        # Dosya sorunlari klimaya dokunmadan ONCE yakalanir: token alinip
        # kullanilamazsa/yazilamazsa klima bos yere acilmis olur.
        try:
            sk.tls_baglami(sertifika)
        except sk.SamsungKlimaSertifikaHatasi as hata:
            return _sertifika_yok(yaz, sertifika, hata)
        if not sk.sertifika_dogru_dosya_mi(sertifika):
            yaz("Uyarı: sertifika dosyasında beklenen AC14K_M sertifikasını "
                "bulamadım; yine de deniyorum (yanlış dosyaysa klima "
                "bağlantıyı reddeder).")
        try:
            gizli = hue_esle.gizli_oku(gizli_dosya)
        except ValueError:
            yaz("ev/gizli.json bozuk görünüyor (geçerli JSON değil). Önce "
                "onu düzeltmek gerek.")
            return 1

        eski = gizli.get(ad)
        if eski and sk._token_gecerli_bicimde(eski):
            try:
                cihaz, iz = _klimayi_oku(adres, eski, sertifika)
            except sk.SamsungKlimaYetkiHatasi:
                yaz("Kayıtlı token artık geçerli değil; yeniden "
                    "eşleştiriyorum.")
            else:
                yaz("Bu klimayla zaten eşleşmişsin; bir şey yapmana gerek "
                    "yok.")
                _tanit(yaz, cihaz)
                _taslak_bas(yaz, kimlik, adres, ad, iz)
                return 0

        bizim_ip = yerel_ip(adres)
        if not bizim_ip:
            yaz("Bu bilgisayarın ev ağındaki adresini bulamadım. Bilgisayar "
                "klimayla aynı Wi-Fi'a bağlı mı?")
            return 1
        # Dinleyici sorudan ONCE acilir: kapi doluysa (ya da macOS izin
        # soracaksa) kullanici klimaya dokunmadan ortaya ciksin.
        try:
            dinleyici = dinleyici_ac(sertifika, bizim_ip, DINLEME_PORTU)
        except OSError as hata:
            if hata.errno == errno.EADDRINUSE:
                yaz("%d numaralı kapıyı bu bilgisayarda başka bir program "
                    "kullanıyor (belki bu aracın açık kalmış bir kopyası). "
                    "Onu kapatıp yeniden dene." % DINLEME_PORTU)
            else:
                yaz("Klimanın cevabını dinleyecek kapıyı (%d) açamadım."
                    % DINLEME_PORTU)
            yaz("Teknik ayrıntı: %s: %s" % (type(hata).__name__, hata))
            return 1
        try:
            sor("Klima fişte ama KAPALI olmalı. Açıksa şimdi kumandadan "
                "kapat ve 10 saniye bekle. (macOS \"gelen bağlantılara izin "
                "ver?\" diye sorduysa \"İzin Ver\" de.) Hazırsan Enter'a "
                "bas: ")
        except EOFError:
            pass

        yaz("Klimaya eşleştirme isteği gönderiyorum (%s)..." % adres)
        yanit = sk.http_istek(
            adres, "POST", "/devicetoken/request",
            govde={"DeviceToken": YER_TUTUCU},
            basliklar={"DeviceToken": YER_TUTUCU},
            host="%s:%d" % (bizim_ip, DINLEME_PORTU), sertifika=sertifika,
            zamanasimi=ISTEK_SN, yanitsiz_olur=True)
        if yanit.kod is None:
            yaz("Not: klima isteğe yanıt vermedi; istek gitti, yine de "
                "bekliyorum.")
        elif yanit.kod >= 300:
            if "ssl certificate" in yanit.metin.lower():
                sk.yanit_denetle(yanit)   # -> SamsungKlimaSertifikaHatasi
            yaz("Not: klima isteğe beklenmeyen bir yanıt verdi (HTTP %d); "
                "yine de bekliyorum." % yanit.kod)

        yaz("ŞİMDİ kumandadan klimayı AÇ (açma/kapama tuşuna bir kez bas).")
        yaz("%d saniye bekliyorum..." % sure_sn)
        token = dinleyici.bekle(sure_sn, adres)
        dinleyici.kapat()
        dinleyici = None
        if not token:
            return _sure_doldu(yaz, sure_sn)

        try:
            hue_esle.gizli_yaz(token, gizli_dosya, ad)
        except OSError as hata:
            # Token ekrana yazilmadigi icin kurtarilamaz.
            yaz("Klima token'ı verdi ama ev/gizli.json dosyasına yazamadım, "
                "token kayboldu.")
            yaz("Dosya sorununu giderip klimayı kapat ve komutu yeniden "
                "çalıştır.")
            yaz("Teknik ayrıntı: %s: %s"
                % (type(hata).__name__, _maskele(hata, token)))
            return 1
        yaz("Tamam, eşleşti. Token ev/gizli.json dosyasına kaydedildi "
            "(ekrana yazılmaz).")

        iz = None
        try:
            cihaz, iz = _klimayi_oku(adres, token, sertifika)
            _tanit(yaz, cihaz)
        except (sk.SamsungKlimaHatasi, OSError) as hata:
            # Klima yeni acilmisken mesgul olabilir; eslestirme gecerli.
            yaz("Token kaydedildi ama klimadan durumu henüz okuyamadım "
                "(yeni açıldığı için olabilir). Bir dakika sonra aynı "
                "komutu yeniden çalıştır: düğmeye basmadan denetler.")
            yaz("Teknik ayrıntı: %s: %s"
                % (type(hata).__name__, _maskele(hata, token)))
        _taslak_bas(yaz, kimlik, adres, ad, iz)
        yaz("İstersen klimayı şimdi kumandadan kapatabilirsin.")
        return 0
    except sk.SamsungKlimaSertifikaHatasi as hata:
        yaz("Klima sertifikayı kabul etmedi ya da sertifika dosyasında "
            "sorun var; bu yüzden durdum.")
        yaz("Teknik ayrıntı (yardımcına göster): %s"
            % _maskele(hata, token, eski))
        return 1
    except sk.SamsungKlimaHatasi as hata:
        yaz("Olmadı: %s" % _maskele(hata, token, eski))
        return 1
    except OSError as hata:
        yaz("Klimaya ulaşamadım (%s). Klima fişte ve Wi-Fi'a bağlı mı? "
            "Adres doğru mu?" % adres)
        yaz("Teknik ayrıntı: %s: %s"
            % (type(hata).__name__, _maskele(hata, token, eski)))
        return 1
    finally:
        if dinleyici is not None:
            dinleyici.kapat()


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Samsung klimayla bir kerelik eşleştirme (token alma).")
    ayristirici.add_argument(
        "--adres", metavar="IP", required=True, help="klimanın adresi")
    ayristirici.add_argument(
        "--sertifika", metavar="DOSYA",
        help="ac14k_m.pem dosyasının yeri (varsayılan: %s)"
        % sk.VARSAYILAN_SERTIFIKA)
    ayristirici.add_argument(
        "--token-adi", metavar="AD",
        help="token'ın gizli.json'daki adı (varsayılan: adresten türer)")
    ayristirici.add_argument(
        "--kimlik", metavar="AD", default="klima",
        help="basılacak kaydın cihazlar.json kimliği (varsayılan: klima)")
    ayristirici.add_argument(
        "--sure", metavar="SN", type=int, default=SURE_SN,
        help="klimanın açılması için beklenecek süre (varsayılan: %d sn)"
        % SURE_SN)
    args = ayristirici.parse_args(argv)
    return calistir(adres=args.adres, sertifika=args.sertifika,
                    token_adi=args.token_adi, kimlik=args.kimlik,
                    sure_sn=args.sure)


if __name__ == "__main__":
    sys.exit(main())
