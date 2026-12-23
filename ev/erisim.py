"""Cihaza gore erisim: panele gelen istek KIMDEN geliyor?

Sifre yok (bilerek); yerine istegi yollayan CIHAZ taninir.
Dort duzey:
  yonetici  istek sunucunun kostugu makineden geliyor (127.0.0.1 ya da
            makinenin kendi ag adresi). Izin listesini yalniz o yonetir.
  izinli    istegi yollayan cihazin MAC adresi izin listesinde; ya da
            istek Tailscale'den (100.64.0.0/10) ve o Tailscale ADRESI
            listenin "tailscale" bolumunde. Tailscale adresi taklit
            edilemez: yanit tailnet uzerinden gercek cihaza gider, sahte
            gonderen TCP baglantisini kuramaz.
  ev_halki  ("ev halkı": kamerayı görmez, sesli konuşabilir)
            izin listesinde, girisinde "duzey": "ev_halki" olan cihaz (MAC
            ya da Tailscale). `ozel` cihazlar icin MISAFIR gibidir (ayni
            gorunum, ayni kod yolu: sunucu._gorunum yalniz yonetici/izinliye
            her seyi gosterir); sesli sohbet (POST /konus) acik, kilit
            kipinde girer, izin listesini yonetemez.
  misafir   geri kalan herkes — MAC'i bulunamayan da (emin degilsen kapat).

Duzey YALNIZ TCP baglantisinin karsi ucundan (es adres) cikarilir; hicbir
HTTP basligi duzeyi YUKSELTEMEZ. Tek baslik kurali dusurucudur: bu makineden
gelen istek vekil (proxy) basligi tasiyorsa misafir sayilir — `tailscale
serve` ya da ters vekil uzaktaki kisinin istegini 127.0.0.1'den getirir,
o kisi yonetici olmasin diye (vekil_basligi_var). Ikinci dusurucu
DUSURME_BASLIGI'dir (X-Ev-Duzey): yalniz bu makineden gelen (yonetici)
istekte okunur ve duzeyi o degere INDIRIR — dinleyici, ev halkinin telefon
turunda ev sunucusuna bununla doner (kamera Claude'a da kapali kalsin).
Baska her istekte yok sayilir; taninmayan deger misafirdir.

MAC nereden: isletim sisteminin komsu (ARP) tablosu, ev/ag.py okur
(macOS `arp -an`; Linux `ip -4 neigh show` / /proc/net/arp). Tablo kisa
sure onbellekte tutulur (KOMSU_OMRU_SN); onbellekte olmayan adres tabloyu
yeniden okutur ama en sik KOMSU_YENIDEN_SN'de bir. Ayni anda tek okuma;
bekleyen istek en cok KOMSU_BEKLEME_SN bekler, sonra misafir sayilir.
Tailscale (100.64.0.0/10) ve IPv6 adresleri MAC'e hic baglanmaz.

Dosyalar (ikisi de cihazlar.json'un yaninda, git'e GIRMEZ, kip 600):
  erisim.json          izin listesi. Yalniz yonetici islemi yazar (POST
                       /erisim/izin, /erisim/kaldir, `python -m
                       ev.arac.erisim`). Misafir trafigi bu dosyaya hic
                       dokunamaz. Calisan sunucu dosya degisince yeniden
                       okur. Bozuksa uyariyla BOS liste sayilir.
                         {"izinli": {"a4:83:e7:11:22:33":
                             {"ad": "Deniz telefon", "eklendi": 1766300000}},
                          "tailscale": {"100.64.0.22":
                             {"ad": "Deniz Mac", "eklendi": 1766300000}}}
                       Her giris istege bagli "duzey": "ev_halki" tasiyabilir;
                       yoksa izinli (eski dosyalar aynen calisir). Baska bir
                       deger gecersizdir: giris uyariyla ATLANIR (yukselmez).
  erisim-gorulen.json  paneli son acan cihazlar (MAC, son adres, ilk/son
                       gorulme, cihaz turu ipucu) — "telefonumu ekle" icin
                       MAC yazmak gerekmesin diye. Atilabilir: silinirse
                       yalniz gecmis kaybolur. Istek basina degil, en sik
                       GORULEN_YAZMA_SN'de bir yazilir (agdaki biri diski
                       yoramasin). Izinli cihazlarin "son gorulme"si de
                       burada durur ve okurken listeyle birlestirilir.

Sinirlar (README "Erişim" bolumunde uzun hali): MAC adresi taklit
edilebilir; bu bir sifre degil, ev agindaki cihazlari ayirmanin kolay
yoludur.
"""
import collections
import ipaddress
import json
import os
import sys
import threading
import time
import traceback
import unicodedata
from pathlib import Path

from ev import ag

KOK = Path(__file__).resolve().parent
DOSYA_AD = "erisim.json"
GORULEN_EKI = "-gorulen"

YONETICI, IZINLI, MISAFIR = "yonetici", "izinli", "misafir"
EV_HALKI = "ev_halki"
DUZEYLER = (YONETICI, IZINLI, EV_HALKI, MISAFIR)
# Izin listesine yazilabilen duzeyler (yonetici = bu makine, yazilamaz).
LISTE_DUZEYLERI = (IZINLI, EV_HALKI)
# Bu makineden gelen istegi indiren baslik (bkz. modul basligi).
DUSURME_BASLIGI = "X-Ev-Duzey"

KOMSU_OMRU_SN = 30.0        # komsu tablosu bu kadar onbellekte durur
KOMSU_YENIDEN_SN = 2.0      # iskalayan adres icin en sik yeniden okuma
KOMSU_BEKLEME_SN = 2.0      # tablo okunurken baska istek en cok bunu bekler
IZINLI_SINIRI = 50
GORULEN_SINIRI = 50
GORULEN_OMRU_SN = 7 * 24 * 3600
GORULEN_YAZMA_SN = 60.0     # gorulenler dosyasi en sik bu aralikla yazilir
AD_SINIRI = 40
AD_EK_KARAKTERLER = " -_.'’()+"
UA_SINIRI = 400             # User-Agent'in bakilan kismi

# Cihaz turu ipucu: User-Agent'ta aranan soz -> gosterilen ad. Sira onemli
# (iPhone/iPad "Mac OS X", Android "Linux" da der). Ham User-Agent hicbir
# yere yazilmaz: istemcinin elindedir, ev sahibinin ekraninda gorunecek.
_IPUCLARI = (("iphone", "iPhone"), ("ipad", "iPad"), ("android", "Android"),
             ("macintosh", "Mac"), ("mac os x", "Mac"),
             ("windows", "Windows"), ("linux", "Linux"))
IPUCU_ADLARI = frozenset(ad for _, ad in _IPUCLARI)

_VEKIL_BASLIKLARI = frozenset(("forwarded", "x-real-ip", "via"))
_VEKIL_ONEKLERI = ("x-forwarded-", "tailscale-")
_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
# Ev agi (modem DHCP'si). "Yalniz evden" eylemler (kahve baslatmak) bu
# agdaki baska bir cihazdan gelmeli — bkz. ev_lani_mi. Sunucu agi ortamdan
# okur (EV_LANI_ORTAM, ev_lani_oku); yoksa bu makinenin ana arayuzunun
# /24'unu her istekte yeniden turetir (ev_lani_turet). Bu sabit yalniz
# ev_lani_mi'nin `ag` verilmeden cagrildigi yerlerin (testler) varsayilanidir.
EV_LANI = ipaddress.ip_network("192.168.1.0/24")
EV_LANI_ORTAM = "EV_LANI"

_NOT = ("Panele girebilen cihazlar (MAC adresi -> ad; Tailscale adresi "
        "-> ad). Ev servisi ve "
        "`python -m ev.arac.erisim` yazar. Kisisel veridir, git'e girmez. "
        "Ayrinti: ev/README.md")
_GORULEN_NOTU = ("Paneli son acan cihazlar; ev servisi yazar. Silmek "
                 "zararsizdir. Kisisel veridir, git'e girmez.")

# mac: 12 hane (ag.mac_sade) | None. Misafirde mac de ad da None'dir.
Kimlik = collections.namedtuple("Kimlik", "duzey mac ad")
_MISAFIR = Kimlik(MISAFIR, None, None)


class Gecersiz(ValueError):
    """Kabul edilmeyen ad / MAC / dolu liste — mesaji istemciye gider."""


# --- yardimcilar ---

def dosya_yolu(cihaz_dosya=None):
    """Izin listesi dosyasi: her zaman cihazlar.json'un YANINDA."""
    if cihaz_dosya is None:
        return KOK / DOSYA_AD
    return Path(cihaz_dosya).with_name(DOSYA_AD)


def gorulen_yolu(dosya):
    """Gorulenler dosyasi: izin listesinin yaninda (erisim-gorulen.json)."""
    dosya = Path(dosya)
    return dosya.with_name(dosya.stem + GORULEN_EKI + dosya.suffix)


def kilit_acik(ortam=os.environ):
    """EV_ERISIM_KILIT=1: misafire panel tumuyle kapali (varsayilan acik
    panel, yalniz `ozel` cihazlar gizli)."""
    return (ortam.get("EV_ERISIM_KILIT") or "").strip().lower() in (
        "1", "evet", "acik", "true", "on")


def _adres(deger):
    """Metin -> ip adresi nesnesi (IPv4'e gomulu IPv6 IPv4'e cevrilir);
    adres degilse None."""
    if not isinstance(deger, str):
        return None
    try:
        adres = ipaddress.ip_address(deger)
    except ValueError:
        return None
    return getattr(adres, "ipv4_mapped", None) or adres


def yerel_mi(es, yerel=None):
    """Istek bu makineden mi geliyor?

    es     TCP baglantisinin karsi ucu (client_address[0])
    yerel  ayni baglantinin BIZDEKI ucu (getsockname()[0])
    Iki durum: karsi uc loopback (127/8, ::1), ya da karsi uc ile bizim uc
    AYNI adres — bu makinedeki bir program kendi ag adresine baglandiginda
    cekirdek iki ucu da o adres yapar. Baska makine bizim adresimizle
    baglanti kuramaz (yanitlar ona degil bize doner). macOS ve Linux'ta
    ayni; arayuz listesi okumak gerekmez.

    Kuralin TEK tanimi budur: sunucunun "evde degilim" kapisi
    (sunucu.bu_makine) ve "yonetici" duzeyi ayni isleve bakar. `yerel`
    bilinmiyorsa (None) yalniz loopback sayilir.
    """
    es, yerel = _adres(es), _adres(yerel)
    if es is None or es.is_unspecified:
        return False
    return es.is_loopback or es == yerel


def _ev_agi_uygun(ag_):
    """Ev agi olabilecek bir IPv4 agi mi? Ozel (RFC 1918 vb.) olmali;
    loopback, Tailscale (100.64.0.0/10) ve genel internet adresleri olamaz
    — yazim hatasi ("192.168.1.0/2") kapiyi internete acmasin."""
    return (ag_.version == 4 and ag_.is_private and not ag_.is_loopback
            and not ag_.overlaps(_TAILSCALE))


def ev_lani_oku(ortam=os.environ):
    """EV_LANI -> ev agi listesi (IPv4Network demeti) ya da None.

    Deger virgulle ayrilmis IPv4 CIDR'lardir: "192.168.1.0/24" ya da
    "192.168.1.0/24,192.168.50.0/24". Makine adresiyle yazmak da olur
    ("192.168.1.50/24" -> 192.168.1.0/24). Bos/yok -> None: sunucu agi bu
    makinenin adresinden turetir (ev_lani_turet). Gecersiz, IPv6, ozel
    olmayan (genel internet), loopback ya da Tailscale araligindaki deger
    ValueError'dur — sessizce genisletilmez, sunucu acilmaz."""
    ham = (ortam.get(EV_LANI_ORTAM) or "").strip()
    if not ham:
        return None
    aglar = []
    for parca in ham.split(","):
        parca = parca.strip()
        if not parca:
            continue
        try:
            ag_ = ipaddress.ip_network(parca, strict=False)
        except ValueError:
            raise ValueError("%s gecersiz: %r (orn. 192.168.1.0/24)"
                             % (EV_LANI_ORTAM, parca[:40])) from None
        if not _ev_agi_uygun(ag_):
            raise ValueError("%s yalniz ozel IPv4 aglari olabilir (loopback "
                             "ve Tailscale 100.64.0.0/10 haric): %s"
                             % (EV_LANI_ORTAM, ag_))
        if ag_ not in aglar:
            aglar.append(ag_)
    if not aglar:
        raise ValueError("%s bos: virgulle ayrilmis ag yaz (orn. "
                         "192.168.1.0/24)" % EV_LANI_ORTAM)
    return tuple(aglar)


def ev_lani_turet(benim_bul=None):
    """EV_LANI yokken ev agi: bu makinenin ana arayuzunun (varsayilan yolun
    ciktigi arayuz, ag.yerel_adres) /24'u — ag.Ag ile ayni /24 varsayimi.
    Her cagrida yeniden okunur (adres degisebilir; paket gondermez). Adres
    yoksa ya da ev agi olamazsa (Tailscale cikis dugumu, genel adres) bos
    demet: hicbir istek "evden" sayilmaz."""
    try:
        benim = (benim_bul or ag.yerel_adres)()
    except Exception:
        return ()
    adres = _adres(benim)
    if adres is None or adres.version != 4:
        return ()
    ag_ = ipaddress.ip_network("%s/24" % adres, strict=False)
    return (ag_,) if _ev_agi_uygun(ag_) else ()


def ev_lani_mi(es, yerel=None, vekil=False, ag=EV_LANI):
    """Istek ev agindaki BASKA bir cihazdan mi geliyor (kahve gibi yalniz
    evden baslatilan eylemler icin)? YALNIZ TCP baglantisinin uclarindan;
    hicbir baslik bunu "evet"e cevirmez.

    ag: tek IPv4Network ya da bunlarin listesi (ev_lani_oku /
    ev_lani_turet); bos liste = hicbir adres evden degil.

    Hayir: vekil basligi tasiyan istek (`tailscale serve` / ters vekil
    uzaktakini getirir), bu makinenin kendisi (ses asistaninin araci,
    ssh tuneli — loopback ya da kendi adresi), Tailscale (100.64.0.0/10),
    ev agi disindaki ve okunamayan her adres."""
    if vekil or yerel_mi(es, yerel):
        return False
    adres = _adres(es)
    if adres is None or adres.version != 4 or adres in _TAILSCALE:
        return False
    tek = isinstance(ag, (ipaddress.IPv4Network, ipaddress.IPv6Network))
    aglar = (ag,) if tek else tuple(ag or ())
    return any(adres in a for a in aglar)


def vekil_basligi_var(baslik_adlari):
    """Istek bir vekilden (ters vekil, `tailscale serve`, tunel) gecmis mi?
    Yalniz DUSURMEK icin kullanilir (bkz. modul basligi)."""
    for ad in baslik_adlari:
        ad = str(ad).lower()
        if ad in _VEKIL_BASLIKLARI or ad.startswith(_VEKIL_ONEKLERI):
            return True
    return False


def ipucu(ua):
    """User-Agent -> "iPhone" / "iPad" / "Android" / "Mac" / "Windows" /
    "Linux" ya da None. Yalniz bu kapali listeden bir ad doner."""
    if not isinstance(ua, str):
        return None
    ua = ua[:UA_SINIRI].lower()
    for soz, ad in _IPUCLARI:
        if soz in ua:
            return ad
    return None


def ad_dogrula(ad):
    """Cihaza verilen ad -> temiz ad; uygun degilse Gecersiz.
    Harf, rakam, bosluk ve - _ . ' ( ) + ; en cok AD_SINIRI karakter."""
    if not isinstance(ad, str):
        raise Gecersiz("ad metin olmalı")
    ad = unicodedata.normalize("NFC", ad)
    for harf in ad:     # sekme, satir sonu, gorunmez karakter de buraya takilir
        if not (harf.isalnum() or harf in AD_EK_KARAKTERLER):
            raise Gecersiz("adda yalnız harf, rakam, boşluk ve - _ . ' ( ) + "
                           "olabilir")
    ad = " ".join(parca for parca in ad.split(" ") if parca)
    if not ad:
        raise Gecersiz("ad boş olamaz")
    if len(ad) > AD_SINIRI:
        raise Gecersiz("ad en çok %d karakter olabilir" % AD_SINIRI)
    return ad


def mac_dogrula(mac):
    """Yazilan MAC -> 12 hane (ag.mac_sade); MAC degilse Gecersiz."""
    sade = ag.mac_sade(mac)
    if sade is None:
        raise Gecersiz("geçersiz MAC adresi (örnek: a4:83:e7:11:22:33)")
    return sade


def tailscale_mi(deger):
    """Metin bir Tailscale IPv4 adresi mi (100.64.0.0/10)?"""
    adres = _adres(deger)
    return (adres is not None and adres.version == 4
            and adres in _TAILSCALE)


def tailscale_dogrula(adres):
    """Yazilan Tailscale adresi -> duz metin; degilse Gecersiz."""
    if not tailscale_mi(adres) or "/" in adres or "%" in adres:
        raise Gecersiz("geçersiz Tailscale adresi (örnek: 100.64.0.22)")
    return str(_adres(adres))


def duzey_dogrula(duzey):
    """Izin listesi girisinin duzeyi: "izinli" | "ev_halki"; degilse
    Gecersiz."""
    if duzey not in LISTE_DUZEYLERI:
        raise Gecersiz("geçersiz düzey (izinli ya da ev_halki olmalı)")
    return duzey


def _giris_duzeyi(giris):
    """Dosyadaki girisin duzeyi; alan yoksa izinli, gecersizse Gecersiz."""
    return duzey_dogrula(giris.get("duzey", IZINLI))


def _giris_yaz(giris):
    """Bellekteki giris -> dosya bicimi: duzey yalniz ev_halki ise yazilir
    (izinli girisler eski bicimde kalir)."""
    veri = {"ad": giris["ad"], "eklendi": giris["eklendi"]}
    if giris.get("duzey", IZINLI) != IZINLI:
        veri["duzey"] = giris["duzey"]
    return veri


def _tam(deger):
    """Epoch saniye -> int; sayi degilse None."""
    if isinstance(deger, bool) or not isinstance(deger, (int, float)):
        return None
    return int(deger)


def _uyar(dosya, neden):
    print("uyari: %s %s" % (Path(dosya).name, neden), file=sys.stderr)


def _json_oku(dosya):
    """(veri, durum): durum "yok" | "tamam" | "bozuk"."""
    try:
        return json.loads(Path(dosya).read_text(encoding="utf-8")), "tamam"
    except FileNotFoundError:
        return None, "yok"
    except (OSError, ValueError) as hata:   # UnicodeDecodeError da ValueError
        _uyar(dosya, "okunamadi (%s)" % type(hata).__name__)
        return None, "bozuk"


def _atomik_yaz(dosya, veri):
    """Gecici dosya (kip 600) + fsync + yeniden adlandirma. Yarida
    kesilirse eski dosya oldugu gibi kalir."""
    dosya = Path(dosya)
    metin = json.dumps(veri, ensure_ascii=False, indent=2) + "\n"
    gecici = dosya.with_name(dosya.name + ".yeni")
    try:
        tanitici = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC
                           | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(tanitici, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)   # eskiden kalmis genis kipli dosya
            f.write(metin)
            f.flush()
            os.fsync(f.fileno())
        os.replace(gecici, dosya)
    finally:
        try:
            gecici.unlink()
        except OSError:
            pass    # yerine tasindi (olagan) ya da hic olusmadi


def _tailscale_ayikla(dosya, veri):
    """Dosyanin "tailscale" bolumu -> {adres: {"ad", "eklendi"}}. Yoksa bos;
    bozuk bolum / gecersiz giris uyariyla atlanir (MAC listesine dokunmaz)."""
    girisler = veri.get("tailscale") if isinstance(veri, dict) else None
    if girisler is None:
        return {}
    if not isinstance(girisler, dict):
        _uyar(dosya, "tailscale bolumu beklenen bicimde degil, yok sayildi")
        return {}
    tailscale = {}
    for adres, giris in girisler.items():
        try:
            if not isinstance(giris, dict):
                raise Gecersiz()
            adres = tailscale_dogrula(adres)
            ad = ad_dogrula(giris.get("ad"))
            duzey = _giris_duzeyi(giris)
        except Gecersiz:
            _uyar(dosya, "tailscale bolumunde gecersiz bir giris var, atlandi")
            continue
        if len(tailscale) >= IZINLI_SINIRI:
            _uyar(dosya, "tailscale bolumu cok uzun; ilk %d alindi"
                  % IZINLI_SINIRI)
            break
        tailscale[adres] = {"ad": ad, "eklendi": _tam(giris.get("eklendi")),
                            "duzey": duzey}
    return tailscale


def _dosya_oku(dosya):
    """(izinli, tailscale, durum) — bkz. _izinli_oku, _tailscale_ayikla."""
    veri, durum = _json_oku(dosya)
    if durum != "tamam":
        return {}, {}, durum
    izinli, durum = _izinli_ayikla(dosya, veri)
    return izinli, _tailscale_ayikla(dosya, veri), durum


def _izinli_oku(dosya):
    """(izinli, durum). izinli: {sade mac: {"ad", "eklendi"}}. Bozuk dosya
    ve gecersiz giris uyariyla atlanir — atlanan cihaz izinli SAYILMAZ."""
    izinli, _, durum = _dosya_oku(dosya)
    return izinli, durum


def _izinli_ayikla(dosya, veri):
    """Dosyanin "izinli" (MAC) bolumu -> (izinli, durum)."""
    girisler = veri.get("izinli") if isinstance(veri, dict) else None
    if not isinstance(girisler, dict):
        _uyar(dosya, "beklenen bicimde degil; izin listesi bos sayiliyor")
        return {}, "bozuk"
    izinli = {}
    for mac, giris in girisler.items():
        sade = ag.mac_sade(mac)
        try:
            if sade is None or not isinstance(giris, dict):
                raise Gecersiz()
            ad = ad_dogrula(giris.get("ad"))
            duzey = _giris_duzeyi(giris)
        except Gecersiz:
            _uyar(dosya, "icinde gecersiz bir giris var, atlandi")
            continue
        if len(izinli) >= IZINLI_SINIRI:
            _uyar(dosya, "cok uzun; ilk %d cihaz alindi" % IZINLI_SINIRI)
            break
        izinli[sade] = {"ad": ad, "eklendi": _tam(giris.get("eklendi")),
                        "duzey": duzey}
    return izinli, "tamam"


def dosyadan_tailscale(dosya):
    """Izin listesi dosyasinin Tailscale bolumu -> {adres: {"ad", "eklendi"}}."""
    return _dosya_oku(dosya)[1]


def izinli_oku(dosya):
    """Izin listesi dosyasi -> {sade mac: {"ad", "eklendi"}}."""
    return _izinli_oku(dosya)[0]


def _gorulen_oku(dosya):
    """Gorulenler dosyasi -> {sade mac: {"ilk", "son", "son_adres",
    "ipucu"}}; bozuk dosya / giris yok sayilir."""
    veri, durum = _json_oku(dosya)
    girisler = veri.get("gorulen") if isinstance(veri, dict) else None
    if not isinstance(girisler, dict):
        if durum == "tamam":
            _uyar(dosya, "beklenen bicimde degil, yok sayiliyor")
        return {}
    gorulen = {}
    for mac, giris in girisler.items():
        sade = ag.mac_sade(mac)
        if sade is None or not isinstance(giris, dict):
            continue
        ilk, son = _tam(giris.get("ilk")), _tam(giris.get("son"))
        if ilk is None or son is None:
            continue
        adres, tur = giris.get("son_adres"), giris.get("ipucu")
        gorulen[sade] = {
            "ilk": ilk, "son": son,
            "son_adres": adres if ag.ipv4_mu(adres) else None,
            "ipucu": tur if tur in IPUCU_ADLARI else None}
    return gorulen


def _liste_kur(izinli, gorulen, simdi, tailscale=None):
    """Izin listesi + gorulenler -> API bicimi (bkz. Erisim.liste)."""
    izinliler = []
    for mac, giris in izinli.items():
        g = gorulen.get(mac) or {}
        izinliler.append({
            "mac": ag.mac_yaz(mac), "ad": giris["ad"],
            "duzey": giris.get("duzey", IZINLI),
            "eklendi": giris["eklendi"], "son_gorulme": g.get("son"),
            "son_adres": g.get("son_adres"), "ipucu": g.get("ipucu")})
    izinliler.sort(key=lambda c: (c["ad"].lower(), c["mac"]))
    esik = int(simdi) - GORULEN_OMRU_SN
    gorulenler = [{"mac": ag.mac_yaz(mac), "ipucu": g["ipucu"],
                   "ilk": g["ilk"], "son": g["son"],
                   "son_adres": g["son_adres"]}
                  for mac, g in gorulen.items()
                  if mac not in izinli and g["son"] >= esik]
    gorulenler.sort(key=lambda g: (-g["son"], g["mac"]))
    ts = sorted(({"adres": adres, "ad": g["ad"], "eklendi": g["eklendi"],
                  "duzey": g.get("duzey", IZINLI)}
                 for adres, g in (tailscale or {}).items()),
                key=lambda c: (c["ad"].lower(), c["adres"]))
    return {"izinli": izinliler, "gorulen": gorulenler[:GORULEN_SINIRI],
            "tailscale": ts}


def dosyadan_liste(dosya, simdi=None):
    """Dosyalardaki hal, Erisim.liste() bicimiyle — SALT OKUNUR (komut
    satiri araci icin: gorulenler dosyasini yalniz sunucu yazar). Calisan
    sunucunun henuz yazmadigi son dakikanin ziyaretcileri burada olmaz."""
    dosya = Path(dosya)
    izinli, tailscale, _ = _dosya_oku(dosya)
    return _liste_kur(izinli, _gorulen_oku(gorulen_yolu(dosya)),
                      time.time() if simdi is None else simdi, tailscale)


# --- asil nesne ---

class Erisim:
    """Sunucu boyunca tek nesne. Kurulurken hicbir dosya okunmaz, hicbir
    komut kosmaz; ilk is agdan gelen ilk istekte (ya da liste/izin
    isleminde) yapilir. Bu makineden gelen istek hicbirini tetiklemez.

    dosya      izin listesi dosyasi; None = yalniz bellekte (testler,
               onizleme) — hicbir sey yazilmaz
    tablo_oku  komsu tablosu okuyucusu -> {ip: mac}; None = ag.komsu_tablosu
    kilit      True: misafire panel tumuyle kapali (sunucu uygular)
    saat       duvar saati (epoch sn) — eklendi / ilk / son icin
    sayac      tekduze saat — onbellek ve yazma araligi icin
    """

    def __init__(self, dosya=None, tablo_oku=None, kilit=False,
                 saat=time.time, sayac=time.monotonic):
        self.dosya = Path(dosya) if dosya else None
        self.gorulen_dosya = gorulen_yolu(self.dosya) if self.dosya else None
        self.kilit = bool(kilit)
        self._tablo_oku = tablo_oku or ag.komsu_tablosu
        self._saat, self._sayac = saat, sayac
        self._kilit = threading.RLock()         # izinli + gorulen
        self._izinli = {}
        self._tailscale = {}                    # Tailscale adresi -> giris
        self._izinli_imza = False               # False = hic okunmadi
        self._gorulen = None                    # None = hic okunmadi
        self._gorulen_kirli = False
        self._gorulen_yazildi = None            # son yazma ani (sayac)
        self._yazilan_son = {}                  # mac -> dosyadaki "son"
        self._komsu_kilidi = threading.Lock()
        self._komsu = {}
        self._komsu_ani = None

    # --- duzey ---

    def tani(self, es, yerel, ua=None, vekil=False, dusur=None):
        """Istegin sahibi -> Kimlik(duzey, mac, ad). Hicbir hata disari
        cikmaz: emin olunamayan her durum misafirdir.

        es, yerel  baglantinin karsi ve bizdeki ucu (bkz. yerel_mi)
        ua         User-Agent — yalniz "son gorulenler"deki ipucu icin
        vekil      istek vekil basligi tasiyor mu (vekil_basligi_var)
        dusur      DUSURME_BASLIGI'nin degeri; yalniz yonetici istegi indirir
        """
        try:
            kim = self._tani(es, yerel, ua, vekil)
            if kim.duzey == YONETICI and dusur:
                if dusur in (IZINLI, EV_HALKI):
                    return Kimlik(dusur, None, None)
                if dusur != YONETICI:
                    return _MISAFIR
            return kim
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return _MISAFIR

    def _tani(self, es, yerel, ua, vekil):
        if yerel_mi(es, yerel):
            return _MISAFIR if vekil else Kimlik(YONETICI, None, None)
        if tailscale_mi(es):
            # MAC yok; yalniz listedeki Tailscale ADRESI izinli. Gorulenlere
            # yazilmaz (o liste MAC'le eklemek icin).
            with self._kilit:
                self._izinli_guncel()
                giris = self._tailscale.get(str(_adres(es)))
            if giris is None:
                return _MISAFIR
            return Kimlik(giris.get("duzey", IZINLI), None, giris["ad"])
        mac = self._mac_bul(es)
        if mac is None:
            return _MISAFIR
        with self._kilit:
            izinli = self._izinli_guncel()
            self._gordum(mac, es, ua, izinli)
            giris = izinli.get(mac)
        if giris is None:
            return _MISAFIR
        return Kimlik(giris.get("duzey", IZINLI), mac, giris["ad"])

    # --- komsu tablosu ---

    def _mac_bul(self, es):
        """Es adresin MAC'i (12 hane) ya da None."""
        adres = _adres(es)
        if adres is None or adres.version != 4 or adres in _TAILSCALE:
            return None
        es = str(adres)
        if not self._komsu_kilidi.acquire(timeout=KOMSU_BEKLEME_SN):
            return None     # tablo okunuyor ve uzadi: bu istek misafir
        try:
            simdi = self._sayac()
            yas = None if self._komsu_ani is None else simdi - self._komsu_ani
            if yas is not None and yas < KOMSU_OMRU_SN and es in self._komsu:
                return self._komsu[es]
            if yas is not None and yas < KOMSU_YENIDEN_SN:
                return None
            self._komsu = self._tablo_yenile()
            self._komsu_ani = self._sayac()
            return self._komsu.get(es)
        finally:
            self._komsu_kilidi.release()

    def _tablo_yenile(self):
        try:
            ham = self._tablo_oku()
        except Exception as hata:
            print("uyari: komsu tablosu okunamadi (%s)" % type(hata).__name__,
                  file=sys.stderr)
            return {}
        if not isinstance(ham, dict):
            return {}
        tablo = {}
        for adres, mac in ham.items():
            mac = ag.mac_sade(mac)
            if mac and ag.ipv4_mu(adres):
                tablo[adres] = mac
        return tablo

    # --- izin listesi ---

    def _imza(self):
        try:
            d = self.dosya.stat()
        except OSError:
            return None
        return (d.st_mtime_ns, d.st_size, d.st_ino)

    def _izinli_guncel(self):
        """Bellekteki liste; dosya degistiyse (komut satiri araci, elle
        duzenleme) yeniden okunur. Kilit altinda cagrilir."""
        if self.dosya is None:
            return self._izinli
        imza = self._imza()
        if imza != self._izinli_imza:
            if imza:
                self._izinli, self._tailscale, _ = _dosya_oku(self.dosya)
            else:
                self._izinli, self._tailscale = {}, {}
            self._izinli_imza = imza
        return self._izinli

    def _izinli_degistir(self, degistir, bolum="izinli"):
        """Dosyayi taze oku -> degistir -> atomik yaz -> bellege al.
        bolum: "izinli" (MAC) ya da "tailscale"; degistir yalniz o bolumu
        alir, oteki oldugu gibi geri yazilir. Yazilamazsa OSError; bellekteki
        liste degismez."""
        with self._kilit:
            if self.dosya is None:
                izinli, tailscale = dict(self._izinli), dict(self._tailscale)
                sonuc = degistir(izinli if bolum == "izinli" else tailscale)
                self._izinli, self._tailscale = izinli, tailscale
                return sonuc
            izinli, tailscale, durum = _dosya_oku(self.dosya)
            sonuc = degistir(izinli if bolum == "izinli" else tailscale)
            if durum == "bozuk":
                # Elle kurtarilabilsin: bozuk hali yaninda saklanir.
                try:
                    os.replace(self.dosya,
                               self.dosya.with_name(self.dosya.name
                                                    + ".bozuk"))
                except OSError:
                    pass
            veri = {"_not": _NOT,
                    "izinli": {ag.mac_yaz(mac): _giris_yaz(giris)
                               for mac, giris in izinli.items()}}
            if tailscale:
                veri["tailscale"] = {adres: _giris_yaz(giris) for adres, giris
                                     in sorted(tailscale.items())}
            _atomik_yaz(self.dosya, veri)
            self._izinli, self._tailscale = izinli, tailscale
            self._izinli_imza = self._imza()
            return sonuc

    def izin_ver(self, mac, ad, duzey=None):
        """Cihazi izin listesine ekler (varsa adini degistirir) ->
        {"mac", "ad", "eklendi", "duzey"}. duzey: "izinli" | "ev_halki";
        None = var olan giriste oldugu gibi kalir, yeni giris izinli (panel
        yalniz adi degistirir). Gecersiz girdi / dolu liste: Gecersiz."""
        mac, ad = mac_dogrula(mac), ad_dogrula(ad)
        if duzey is not None:
            duzey_dogrula(duzey)

        def degistir(izinli):
            eski = izinli.get(mac)
            if eski is None and len(izinli) >= IZINLI_SINIRI:
                raise Gecersiz("en çok %d cihaza izin verilebilir; önce "
                               "birini kaldır" % IZINLI_SINIRI)
            eklendi = eski["eklendi"] if eski else int(self._saat())
            yeni = duzey or (eski or {}).get("duzey", IZINLI)
            izinli[mac] = {"ad": ad, "eklendi": eklendi, "duzey": yeni}
            return {"mac": ag.mac_yaz(mac), "ad": ad, "eklendi": eklendi,
                    "duzey": yeni}

        return self._izinli_degistir(degistir)

    def kaldir(self, mac):
        """Cihazi izin listesinden cikarir; listede yoksa False."""
        mac = mac_dogrula(mac)
        with self._kilit:
            if mac not in self._izinli_guncel():
                return False
            return self._izinli_degistir(
                lambda izinli: izinli.pop(mac, None) is not None)

    def tailscale_izin_ver(self, adres, ad, duzey=None):
        """Tailscale adresine izin verir (varsa adini degistirir) ->
        {"adres", "ad", "eklendi", "duzey"}. duzey: izin_ver'deki gibi.
        Gecersiz girdi / dolu liste: Gecersiz."""
        adres, ad = tailscale_dogrula(adres), ad_dogrula(ad)
        if duzey is not None:
            duzey_dogrula(duzey)

        def degistir(tailscale):
            eski = tailscale.get(adres)
            if eski is None and len(tailscale) >= IZINLI_SINIRI:
                raise Gecersiz("en çok %d Tailscale adresine izin "
                               "verilebilir" % IZINLI_SINIRI)
            eklendi = eski["eklendi"] if eski else int(self._saat())
            yeni = duzey or (eski or {}).get("duzey", IZINLI)
            tailscale[adres] = {"ad": ad, "eklendi": eklendi, "duzey": yeni}
            return {"adres": adres, "ad": ad, "eklendi": eklendi,
                    "duzey": yeni}

        return self._izinli_degistir(degistir, "tailscale")

    def tailscale_kaldir(self, adres):
        """Tailscale adresinin iznini kaldirir; listede yoksa False."""
        adres = tailscale_dogrula(adres)
        with self._kilit:
            self._izinli_guncel()
            if adres not in self._tailscale:
                return False
            return self._izinli_degistir(
                lambda ts: ts.pop(adres, None) is not None, "tailscale")

    # --- son gorulenler ---

    def _gorulen_yukle(self):
        if self._gorulen is None:
            self._gorulen = (_gorulen_oku(self.gorulen_dosya)
                             if self.gorulen_dosya else {})
            self._yazilan_son = {mac: g["son"]
                                 for mac, g in self._gorulen.items()}
        return self._gorulen

    def _gordum(self, mac, adres, ua, izinli):
        """Paneli acan cihazi not eder. Kilit altinda cagrilir."""
        gorulen = self._gorulen_yukle()
        simdi, tur = int(self._saat()), ipucu(ua)
        giris = gorulen.get(mac)
        if giris is None:
            giris = gorulen[mac] = {"ilk": simdi, "son": simdi,
                                    "son_adres": adres, "ipucu": tur}
            self._gorulen_kirli = True
            self._gorulen_buda(izinli)
        else:
            if giris["son_adres"] != adres or (tur and giris["ipucu"] != tur):
                self._gorulen_kirli = True
            giris["son"], giris["son_adres"] = simdi, adres
            giris["ipucu"] = tur or giris["ipucu"]
            if simdi - self._yazilan_son.get(mac, 0) >= GORULEN_YAZMA_SN:
                self._gorulen_kirli = True
        self._gorulen_yaz()

    def _gorulen_buda(self, izinli):
        """Eskiyenleri ve sinirin ustundekileri atar (izinli cihazlarin
        kaydi kalir). Kilit altinda cagrilir."""
        gorulen = self._gorulen_yukle()
        esik = int(self._saat()) - GORULEN_OMRU_SN
        digerleri = sorted((mac for mac in gorulen if mac not in izinli),
                           key=lambda mac: gorulen[mac]["son"], reverse=True)
        for sira, mac in enumerate(digerleri):
            if sira >= GORULEN_SINIRI or gorulen[mac]["son"] < esik:
                del gorulen[mac]
                self._gorulen_kirli = True

    def _gorulen_yaz(self):
        """Degisiklik varsa ve son yazmadan yeterince sure gectiyse yazar.
        Yazilamamasi istegi bozmaz. Kilit altinda cagrilir."""
        if not self._gorulen_kirli or self.gorulen_dosya is None:
            return
        simdi = self._sayac()
        if (self._gorulen_yazildi is not None
                and simdi - self._gorulen_yazildi < GORULEN_YAZMA_SN):
            return
        self._gorulen_yazildi = simdi
        gorulen = self._gorulen_yukle()
        try:
            _atomik_yaz(self.gorulen_dosya, {
                "_not": _GORULEN_NOTU,
                "gorulen": {ag.mac_yaz(mac): giris
                            for mac, giris in gorulen.items()}})
        except OSError as hata:
            _uyar(self.gorulen_dosya,
                  "yazilamadi (%s)" % type(hata).__name__)
            return
        self._gorulen_kirli = False
        self._yazilan_son = {mac: g["son"] for mac, g in gorulen.items()}

    def liste(self):
        """{"izinli": [{"mac", "ad", "eklendi", "son_gorulme", "son_adres",
        "ipucu"}], "gorulen": [{"mac", "ipucu", "ilk", "son",
        "son_adres"}]} — izinliler ada gore, gorulenler (izinli OLMAYAN son
        ziyaretciler) en yeni ustte."""
        with self._kilit:
            izinli = dict(self._izinli_guncel())
            tailscale = dict(self._tailscale)
            self._gorulen_buda(izinli)
            self._gorulen_yaz()
            gorulen = {mac: dict(g)
                       for mac, g in self._gorulen_yukle().items()}
        return _liste_kur(izinli, gorulen, self._saat(), tailscale)
