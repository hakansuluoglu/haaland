"""Yerel ag yardimcilari — adres onarimi (ev/onarim.py) icin.

Uc is:
  1. Bu makinenin ev agindaki adresi ve /24'u (yerel_adres, Ag.icinde).
     Arama HER ZAMAN bu /24'un icinde kalir; baska aga paket gitmez.
  2. Isletim sisteminin komsu (ARP) tablosu: IP <-> MAC (komsu_tablosu).
     macOS: `arp -an`; Linux: `ip -4 neigh show`, yoksa /proc/net/arp.
     Tablo yalniz IPUCUDUR: "bu MAC su adreste" bilgisi eskimis olabilir.
     Bir adrese gecmeden once cihaz orada yoklanir (onarim.py).
  3. Nazik supurme (supur): /24'teki her adrese TEK kucuk UDP datagrami
     (9 numarali "discard" kapisi). Amac cevap almak degil; cekirdek o adres
     icin ARP sorar ve agdaki cihazlar komsu tablosuna duser. Toplam ~250
     paket, aralarinda bekleme, en cok birkac saniye; arka planda en sik 10
     dakikada bir (Ag.supur).

MAC yazimi kaynaga gore degisir: kayitta "00:00:5e:00:53:91", WiZ yanitinda
"00005e005391", macOS `arp` ciktisinda bastaki sifirlar atilmis
("0:0:5e:0:53:91"). Karsilastirma hep mac_sade() ciktisi (12 kucuk
onaltilik hane) uzerinden yapilir.

  4. Varsayilan ag gecidi (varsayilan_gecit): "su an hangi modemin
     arkasindayim" sorusu icin (ev/evagi.py). macOS: `route -n get default`;
     Linux: `ip -4 route show default`, yoksa /proc/net/route. Yalniz OKUR.

Izin (Ag.izin): ev agi dogrulanmadikca (ev/evagi.py) bu sinif aga paket
cikarmaz. IZIN_YOK: hicbir adres "icinde" sayilmaz — yoklama, kapi denemesi,
supurme, tablo okuma bos doner. IZIN_YOKLAMA: yalniz tek adrese yoklama
(supurme ve kapi taramasi yok). IZIN_TAM: hepsi. Kimin cagirdigina
bakilmaz; denetim burada, en altta.

Gercek aga cikan her sey disaridan verilebilir (testler sahteler):
komsu_tablosu(calistir=), varsayilan_gecit(calistir=), supur(gonder=),
Ag(benim_bul=, tablo_oku=, supurucu=, kapi_dene=, gecit_bul=, durtucu=).
"""
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

SUPURME_KAPISI = 9             # "discard": kimse dinlemez, zararsiz
SUPURME_ARALIK_SN = 0.004      # iki datagram arasi (~250 adres ≈ 1 sn)
SUPURME_BEKLEME_SN = 1.0       # ARP yanitlarinin tabloya dusmesi icin
SUPURME_ARASI_SN = 600.0       # arka planda iki supurme arasi en az sure
SUPURME_ARASI_ELLE_SN = 20.0   # elle baslatilan turda (dugmeye art arda basma)
KAPI_ZAMANASIMI_SN = 0.8       # TCP kapi yoklamasi (uykulu Wi-Fi cihazi icin pay)
KAPI_IS_PARCACIGI = 16         # ayni anda en cok bu kadar kapi yoklamasi
KOMUT_ZAMANASIMI_SN = 5.0
DURTME_ARASI_SN = 30.0         # ag gecidine "orada misin" paketi en sik bu kadar
DURTME_BEKLEME_SN = 0.3        # ARP yanitinin tabloya dusmesi icin

IZIN_TAM, IZIN_YOKLAMA, IZIN_YOK = "tam", "yoklama", "yok"
KOMUT_DIZINLERI = ("/usr/sbin", "/sbin", "/usr/bin", "/bin")

_MAC_AYRAC = re.compile(r"[:\-.]")
_ONALTILIK = set("0123456789abcdef")
_ARP_SATIRI = re.compile(r"\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+(\S+)")


# --- MAC ---

def mac_sade(deger):
    """MAC'i 12 kucuk onaltilik haneye cevirir; MAC degilse None.

    "00:00:5E:00:53:91", "00-00-5e-00-53-91", "00005e005391",
    "0000.5e00.5391" ve macOS'in sifir atilmis "0:0:5e:0:53:91" yazimi
    ayni sonucu verir. Bos (00..), yayin (ff..) ve cok alicili adresler
    cihaz kimligi olamaz: None.
    """
    if not isinstance(deger, str):
        return None
    metin = deger.strip().lower()
    if _MAC_AYRAC.search(metin):
        parcalar = _MAC_AYRAC.split(metin)
        if len(parcalar) == 6 and all(1 <= len(p) <= 2 for p in parcalar):
            metin = "".join(p.zfill(2) for p in parcalar)
        elif len(parcalar) == 3 and all(len(p) == 4 for p in parcalar):
            metin = "".join(parcalar)
        else:
            return None
    if len(metin) != 12 or not set(metin) <= _ONALTILIK:
        return None
    if metin in ("000000000000", "ffffffffffff") or int(metin[:2], 16) & 1:
        return None
    return metin


def mac_yaz(sade):
    """12 hane -> "00:00:5e:00:53:91" (kayitlardaki yazim)."""
    return ":".join(sade[i:i + 2] for i in range(0, 12, 2))


def mac_kumesi(deger):
    """Kayittaki "mac" alani (tek metin ya da liste) -> sade MAC kumesi."""
    if isinstance(deger, str):
        deger = [deger]
    if not isinstance(deger, (list, tuple, set)):
        return set()
    return {m for m in (mac_sade(d) for d in deger) if m}


# --- adres ---

def yerel_cihaz(cihaz):
    """Kayit YEREL bir cihaz mi — ev agindaki bir adrese mi konusuyor?
    Olcu: kaydinda bos olmayan bir `adres` var (IPv4 olmasa da: ad,
    "ip:kapi" — emin degilsek yerel sayilir). Bulut cihazlarinin adresi
    yoktur. Ev agi denetiminin (ev/evagi.py) "evde degilken dokunma"
    kurali her yerde bu olcuyle uygulanir (onarim, saglik, sunucu)."""
    return bool((cihaz or {}).get("adres"))


def ipv4_mu(adres):
    """Duz IPv4 adresi mi ("192.168.1.50")? Ad, IPv6, bos deger: False."""
    if not isinstance(adres, str):
        return False
    try:
        return ipaddress.ip_address(adres).version == 4
    except ValueError:
        return False


def yerel_adres():
    """Bu makinenin ev agindaki IPv4 adresi; aga bagli degilse None.

    UDP soketinde connect() paket GONDERMEZ, yalniz "bu hedefe hangi
    arayuzden cikardim" sorusunu cekirdege sordurur (sunucu.lan_adresi ile
    ayni yontem); macOS ve Linux'ta ayni calisir.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        adres = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if adres.startswith(("127.", "0.", "169.254.")) else adres


def ag_adresleri(benim):
    """Bu makinenin /24'undeki diger adresler (kendisi haric), sirali."""
    ag = ipaddress.ip_network(benim + "/24", strict=False)
    return [str(a) for a in ag.hosts() if str(a) != benim]


def _adres_sirasi(adres):
    return tuple(int(p) for p in adres.split("."))


# --- komsu (ARP) tablosu ---

def arp_coz(metin):
    """`arp -an` ciktisi (macOS/BSD ve Linux net-tools) -> {ip: sade mac}.

    "? (192.168.1.50) at 00:00:5e:00:53:91 on en0 ifscope [ethernet]"
    Tamamlanmamis ("(incomplete)" / "<incomplete>"), yayin ve cok alicili
    kayitlar atlanir.
    """
    tablo = {}
    for satir in metin.splitlines():
        eslesme = _ARP_SATIRI.search(satir)
        if not eslesme:
            continue
        mac = mac_sade(eslesme.group(2))
        if mac:
            tablo[eslesme.group(1)] = mac
    return tablo


def ip_neigh_coz(metin):
    """Linux `ip -4 neigh show` ciktisi -> {ip: sade mac}.

    "192.168.1.50 dev wlan0 lladdr 00:00:5e:00:53:91 REACHABLE"
    FAILED / INCOMPLETE (yanit alinamamis) kayitlar atlanir; STALE gecerli
    ama teyitsiz kayittir, ipucu olarak alinir.
    """
    tablo = {}
    for satir in metin.splitlines():
        parcalar = satir.split()
        if len(parcalar) < 4 or "lladdr" not in parcalar[:-1]:
            continue
        if parcalar[-1] in ("FAILED", "INCOMPLETE") or not ipv4_mu(parcalar[0]):
            continue
        mac = mac_sade(parcalar[parcalar.index("lladdr") + 1])
        if mac:
            tablo[parcalar[0]] = mac
    return tablo


def proc_arp_coz(metin):
    """Linux /proc/net/arp -> {ip: sade mac} (`ip` komutu yoksa).

    Sutunlar: IP address, HW type, Flags, HW address, Mask, Device.
    Flags'te 0x2 biti "tamamlandi" demektir; 0x0 yanit alinamamis kayit.
    """
    tablo = {}
    for satir in metin.splitlines()[1:]:
        parcalar = satir.split()
        if len(parcalar) < 4 or not ipv4_mu(parcalar[0]):
            continue
        try:
            tamam = int(parcalar[2], 16) & 0x2
        except ValueError:
            continue
        mac = mac_sade(parcalar[3])
        if tamam and mac:
            tablo[parcalar[0]] = mac
    return tablo


def _komut_yolu(ad):
    """Komutun tam yolu. Servis olarak (launchd/systemd) kosarken PATH dar
    olabilir; bilinen sistem dizinlerine de bakilir."""
    yol = shutil.which(ad)
    if yol:
        return yol
    for dizin in KOMUT_DIZINLERI:
        aday = os.path.join(dizin, ad)
        if os.access(aday, os.X_OK):
            return aday
    return None


def _calistir(komut):
    """Komutu kabuksuz calistirir -> cikti metni; calismazsa None."""
    yol = _komut_yolu(komut[0])
    if yol is None:
        return None
    try:
        sonuc = subprocess.run([yol] + list(komut[1:]), capture_output=True,
                               text=True, timeout=KOMUT_ZAMANASIMI_SN,
                               stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return sonuc.stdout if sonuc.returncode == 0 else None


def _proc_arp_oku():
    with open("/proc/net/arp", encoding="ascii", errors="replace") as dosya:
        return dosya.read()


def komsu_tablosu(calistir=None, platform=None, proc_oku=None):
    """Isletim sisteminin komsu tablosu -> {ip: sade mac}; okunamazsa {}.

    Yalniz OKUR (ag trafigi uretmez). Linux'ta `ip -4 neigh show`, o yoksa
    /proc/net/arp; macOS'ta (ve ikisi de olmayan Linux'ta) `arp -an`.
    """
    calistir = calistir or _calistir
    platform = sys.platform if platform is None else platform
    if platform.startswith("linux"):
        cikti = calistir(["ip", "-4", "neigh", "show"])
        if cikti is not None:
            return ip_neigh_coz(cikti)
        try:
            return proc_arp_coz((proc_oku or _proc_arp_oku)())
        except OSError:
            pass
    cikti = calistir(["arp", "-an"])
    return arp_coz(cikti) if cikti is not None else {}


# --- varsayilan ag gecidi ---

_ROUTE_GECIT = re.compile(r"^\s*gateway:\s*(\S+)\s*$", re.M)


def route_get_coz(cikti):
    """macOS/BSD `route -n get default` -> ag gecidi adresi ya da None.
    Gecit IPv4 degilse (tunel: "link#22", arayuz adi) None."""
    bulunan = _ROUTE_GECIT.search(cikti or "")
    if not bulunan or not ipv4_mu(bulunan.group(1)):
        return None
    return bulunan.group(1)


def _tek_gecit(gecitler, tunel):
    """Varsayilan yollarin gecitleri -> tek adres ya da None. Gecitsiz
    varsayilan yol (tunel/VPN) ya da birden cok FARKLI gecit: belirsiz."""
    farkli = set(gecitler)
    if tunel or len(farkli) != 1:
        return None
    return farkli.pop()


def ip_route_coz(cikti):
    """Linux `ip -4 route show default` -> ag gecidi adresi ya da None.
    Ayni gecide giden birden cok yol (kablo + Wi-Fi) tek sayilir."""
    gecitler, tunel = [], False
    for satir in (cikti or "").splitlines():
        parcalar = satir.split()
        if not parcalar or parcalar[0] != "default":
            continue
        if "via" in parcalar[:-1]:
            adres = parcalar[parcalar.index("via") + 1]
            if ipv4_mu(adres):
                gecitler.append(adres)
                continue
        tunel = True
    return _tek_gecit(gecitler, tunel)


def proc_route_coz(metin):
    """Linux /proc/net/route -> ag gecidi adresi ya da None. Adresler
    onaltilik ve ters bayt sirasindadir ("0101A8C0" = 192.168.1.1)."""
    gecitler, tunel = [], False
    for satir in (metin or "").splitlines()[1:]:
        p = satir.split()
        if len(p) < 8 or p[1] != "00000000" or p[7] != "00000000":
            continue
        try:
            bayraklar, ham = int(p[3], 16), bytes.fromhex(p[2])
        except ValueError:
            continue
        if not bayraklar & 0x1:              # yol kapali (RTF_UP yok)
            continue
        if bayraklar & 0x2 and len(ham) == 4 and any(ham):   # RTF_GATEWAY
            gecitler.append(".".join(str(b) for b in reversed(ham)))
        else:
            tunel = True
    return _tek_gecit(gecitler, tunel)


def _proc_route_oku():
    with open("/proc/net/route", encoding="ascii", errors="replace") as dosya:
        return dosya.read()


def varsayilan_gecit(calistir=None, platform=None, proc_oku=None):
    """Bu makinenin varsayilan ag gecidinin (modemin) IPv4 adresi; yoksa,
    tunelse (VPN) ya da belirsizse None. Yalniz OKUR (ag trafigi uretmez)."""
    calistir = calistir or _calistir
    platform = sys.platform if platform is None else platform
    if platform.startswith("linux"):
        cikti = calistir(["ip", "-4", "route", "show", "default"])
        if cikti is not None:
            return ip_route_coz(cikti)
        try:
            return proc_route_coz((proc_oku or _proc_route_oku)())
        except OSError:
            return None
    cikti = calistir(["route", "-n", "get", "default"])
    return route_get_coz(cikti) if cikti is not None else None


def durt(adres, gonder_ac=None, uyu=time.sleep):
    """Tek adrese tek kucuk UDP datagrami: cekirdek o adres icin ARP sorar,
    MAC'i komsu tablosuna duser. Yalniz ag gecidi icin kullanilir."""
    gonder, kapat = (gonder_ac or _udp_gonder_ac)()
    try:
        gonder(adres)
    except OSError:
        pass
    finally:
        kapat()
    uyu(DURTME_BEKLEME_SN)


# --- supurme + kapi yoklamasi ---

def _udp_gonder_ac():
    """(gonder(adres), kapat()) — tek soket, engellemeyen gonderim."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)

    def gonder(adres):
        s.sendto(b"\x00", (adres, SUPURME_KAPISI))

    return gonder, s.close


def supur(benim, gonder_ac=None, uyu=time.sleep):
    """/24'teki her adrese tek kucuk UDP datagrami yollar (bkz. modul
    basligi). Yanit beklemez; gonderilemeyen adres (cekirdek "ulasilamiyor"
    der) atlanir. Doner: denenen adres sayisi."""
    gonder, kapat = (gonder_ac or _udp_gonder_ac)()
    adresler = ag_adresleri(benim)
    try:
        for adres in adresler:
            try:
                gonder(adres)
            except OSError:
                pass
            uyu(SUPURME_ARALIK_SN)
    finally:
        kapat()
    uyu(SUPURME_BEKLEME_SN)
    return len(adresler)


def kapi_acik(adres, kapi, zamanasimi=KAPI_ZAMANASIMI_SN):
    """Adresteki TCP kapisi baglanti kabul ediyor mu? (veri yollanmaz)"""
    try:
        s = socket.create_connection((adres, kapi), timeout=zamanasimi)
    except OSError:
        return False
    s.close()
    return True


class Ag:
    """Bir makinenin ev agina bakisi: /24 siniri, komsu tablosu, supurme.

    Uzun omurludur (sunucu boyunca tek nesne): supurmelerin araligini o
    tutar. `benim` her turun basinda yenile() ile yeniden okunur — bu
    makinenin kendi adresi de degismis olabilir.
    """

    def __init__(self, benim_bul=None, tablo_oku=None, supurucu=None,
                 kapi_dene=None, saat=time.monotonic, gecit_bul=None,
                 durtucu=None):
        self._benim_bul = benim_bul or yerel_adres
        self._tablo_oku = tablo_oku or komsu_tablosu
        self._supurucu = supurucu or supur
        self._kapi_dene = kapi_dene or kapi_acik
        self._gecit_bul = gecit_bul or varsayilan_gecit
        self._durtucu = durtucu or durt
        self._saat = saat
        self._son_supurme = None
        self._son_durtme = None
        self.benim = None
        # Aga ne kadar cikilabilir (modul basligi). Ev agi denetimi olmayan
        # kullanimda (testler) TAM; onarim her turun basinda ayarlar.
        self.izin = IZIN_TAM

    def yenile(self):
        """Bu makinenin adresini yeniden okur; aga bagli degilse None."""
        self.benim = self._benim_bul()
        return self.benim

    def icinde(self, adres):
        """Adres bu makinenin /24'unde, baska bir cihazin adresi olabilecek
        bir IPv4 mu? (kendi adresimiz, ag ve yayin adresleri: hayir)"""
        return self.izin != IZIN_YOK and self.ayni_ag(adres)

    def ayni_ag(self, adres):
        """icinde() ile ayni soru, izne bakmadan (ev agi denetimi icin:
        "ag gecidi benim /24'umde mi")."""
        if not self.benim or not ipv4_mu(adres) or adres == self.benim:
            return False
        ag = ipaddress.ip_network(self.benim + "/24", strict=False)
        ip = ipaddress.ip_address(adres)
        return ip in ag and ip not in (ag.network_address,
                                       ag.broadcast_address)

    # --- ag gecidi (ev agi denetimi; izne bagli DEGIL) ---

    def gecit(self):
        """Varsayilan ag gecidinin adresi — yalniz bu makinenin /24'undeyse;
        yoksa / tunelse / okunamiyorsa None. Paket gondermez."""
        adres = self.ham_gecit()
        return adres if self.ayni_ag(adres) else None

    def ham_gecit(self):
        """Varsayilan ag gecidinin IPv4 adresi, /24'e BAKMADAN (genis bir
        agda — otel, kampus: /16../22 — ag gecidi baska bir /24'te olur);
        yoksa / tunelse / okunamiyorsa None. Paket gondermez."""
        try:
            adres = self._gecit_bul()
        except Exception:
            return None
        return adres if ipv4_mu(adres) and adres != self.benim else None

    def ham_mac(self, adres):
        """Adresin komsu tablosundaki MAC'i, izne bakmadan (yalniz okur)."""
        return self.komsu_mac(adres) if self.ayni_ag(adres) else None

    def komsu_mac(self, adres):
        """Adresin komsu tablosundaki MAC'i; /24'e ve izne bakmadan, yalniz
        OKUR. (Tunel ag gecidinin MAC'i olmaz; ayni baglantidaki gercek bir
        ag gecidinin olur — ev agi denetimi ikisini bununla ayirir.)"""
        try:
            return self._tablo_oku().get(adres)
        except Exception:
            return None

    def durt(self, adres):
        """Ag gecidinin MAC'i tabloda yoksa ona tek kucuk paket yollar (en
        sik DURTME_ARASI_SN'de bir); yollandiysa True. Hedef, zaten butun
        trafigimizin gittigi kendi ag gecidimizdir."""
        if not self.ayni_ag(adres):
            return False
        simdi = self._saat()
        if (self._son_durtme is not None
                and simdi - self._son_durtme < DURTME_ARASI_SN):
            return False
        self._son_durtme = simdi
        try:
            self._durtucu(adres)
        except Exception:
            return False
        return True

    def tablo(self):
        """Komsu tablosunun /24'umuzdeki kismi: {ip: sade mac}."""
        try:
            ham = self._tablo_oku()
        except Exception:
            return {}
        return {ip: mac for ip, mac in ham.items() if self.icinde(ip)}

    def mac_bul(self, adres):
        """Adresin komsu tablosundaki MAC'i (sade) ya da None. Adresle az
        once konusulduysa kayit tazedir."""
        return self.tablo().get(adres)

    def adresler(self, maclar):
        """Komsu tablosunda bu MAC'lerden birini tasiyan adresler."""
        maclar = set(maclar or ())
        if not maclar:
            return []
        return sorted((ip for ip, mac in self.tablo().items()
                       if mac in maclar), key=_adres_sirasi)

    def canli(self):
        """Komsu tablosunda MAC'i gorunen (yakin zamanda yanit vermis)
        adresler."""
        return sorted(self.tablo(), key=_adres_sirasi)

    def supur(self, zorla=False):
        """/24'u nazikce supurur; yapildiysa True. Arka planda en sik
        SUPURME_ARASI_SN'de bir; zorla=True (elle baslatilan tur) bile
        SUPURME_ARASI_ELLE_SN'den sik olmaz."""
        if not self.benim or self.izin != IZIN_TAM:
            return False
        simdi = self._saat()
        en_az = SUPURME_ARASI_ELLE_SN if zorla else SUPURME_ARASI_SN
        if (self._son_supurme is not None
                and simdi - self._son_supurme < en_az):
            return False
        self._son_supurme = simdi
        try:
            self._supurucu(self.benim)
        except Exception:
            return False
        return True

    def kapi_acik(self, adres, kapi):
        return self.icinde(adres) and bool(self._kapi_dene(adres, kapi))

    def kapisi_aciklar(self, kapi, adresler=None):
        """Verilen (yoksa /24'teki tum) adreslerden `kapi`si acik olanlar.
        Kisa zaman asimi, sinirli sayida es zamanli deneme."""
        if not self.benim or self.izin != IZIN_TAM:
            return []
        hedefler = [a for a in (adresler if adresler is not None
                                else ag_adresleri(self.benim))
                    if self.icinde(a)]
        acik, kilit, sira = [], threading.Lock(), iter(hedefler)

        def calis():
            while True:
                with kilit:
                    adres = next(sira, None)
                if adres is None:
                    return
                if self._kapi_dene(adres, kapi):
                    with kilit:
                        acik.append(adres)

        isler = [threading.Thread(target=calis, daemon=True)
                 for _ in range(min(KAPI_IS_PARCACIGI, len(hedefler)))]
        for i in isler:
            i.start()
        for i in isler:
            i.join()
        return sorted(acik, key=_adres_sirasi)
