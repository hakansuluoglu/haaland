"""`./haaland` komutlarinin systemd karsiligi (Linux sunucu).

Gelistirme makinesinde (macOS / Linux) servisleri `arac/servis.py` kendisi
baslatir (pidfile + kayit dosyasi). Kurulu bir Linux makinesinde
(kurulum/kur.sh) ayni servisler systemd birimidir (kurulum/*.service);
orada `./haaland durum|baslat|durdur|yeniden|kayit` ayni sozlerle
systemd'ye yonlenir:

    durum     systemctl show  (yetki istemez)
    baslat    systemctl start    haaland-<ad>.service   (yonetici ister)
    durdur    systemctl stop     ...                    (yonetici ister)
    yeniden   systemctl restart  ...                    (yonetici ister)
    kayit     journalctl -u ...  (systemd-journal/adm grubu ya da yonetici)

Ne zaman bu yol secilir (`kip`): YALNIZ Linux'ta; HAALAND_SYSTEMD=1 ise ya
da birim dosyasi kuruluysa. HAALAND_SYSTEMD=0 eski (pidfile) yola zorlar.
macOS'ta bu yol HICBIR kosulda secilmez — Mac davranisi degismez.

Ses eklentisi istege baglidir: yalniz ev birimi kuruluysa, servis adi
verilmeyen komutlar (`./haaland baslat`) yalniz KURULU birimlere gider;
`durum` kurulu olmayani ariza saymaz, nasil kurulacagini soyler.

Cift kopya kurali burada da gecerli: systemd'nin baslattigi surecin
disinda ayni servisten bir kopya (elle baslatilmis) gorulurse `durum`
soyler; systemd onu bilmez, kapatmak kullaniciya kalir.

Dis dunyaya dokunan her sey `Sistem` dikislerinden gecer; testler
(tests/test_arac_servis_systemd.py) sahte sistemle kosar. Yalniz standart
kutuphane.
"""
import os
import re
import shutil
import subprocess
import sys
import time

from arac import servis

BIRIM_ONEKI = "haaland-"
# Kurulu degilse nasil kurulur (servis adi -> kur.sh secenegi).
KURULUM_KOMUTU = {"ev": "sudo kurulum/kur.sh",
                  "dinleyici": "sudo kurulum/kur.sh --ses (ayrinti: "
                               "yazilim/README.md ya da "
                               "skills/setting-up-voice)"}
# Birimlerin ezilebilir ortami (kip 600, sahibi root): EV_PORT / EV_HOST
# buradan okunur; yetkisiz `durum` okuyamazsa birim varsayilani kullanilir.
ORTAM_DOSYASI = "/etc/haaland/ortam"
BIRIM_DIZINLERI = ("/etc/systemd/system", "/usr/local/lib/systemd/system",
                   "/usr/lib/systemd/system", "/lib/systemd/system")
OZELLIKLER = ("LoadState", "ActiveState", "SubState", "MainPID",
              "ActiveEnterTimestamp", "UnitFileState", "Result",
              "ExecMainStatus", "NRestarts")
OTURMA_SN = 8.0        # baslat/yeniden sonrasi "ayakta mi" icin bekleme
ILK_BEKLEME_SN = 2.0   # durumu ilk okumadan once (hemen olen servis icin)
KAPALI = ("0", "hayir", "kapali", "false", "off")
ACIK = ("1", "evet", "acik", "true", "on")


def birim_adi(servis_adi):
    return "%s%s.service" % (BIRIM_ONEKI, servis_adi)


def birim_kurulu(dizinler=BIRIM_DIZINLERI, var_mi=os.path.exists):
    """Birimlerden en az biri kurulu mu? (yalniz dosya varligina bakar)"""
    for dizin in dizinler:
        for s in servis.varsayilan_servisler():
            if var_mi(os.path.join(dizin, birim_adi(s.ad))):
                return True
    return False


def kip(ortam, platform, birim_var=birim_kurulu):
    """Komutlar systemd'ye mi yonlensin? Linux disinda her zaman False."""
    if not platform.startswith("linux"):
        return False
    secim = (ortam.get("HAALAND_SYSTEMD") or "").strip().lower()
    if secim in KAPALI:
        return False
    if secim in ACIK:
        return True
    return bool(birim_var())


class Sistem:
    """Dis dunyaya acilan dikisler (hepsi zorunlu, bkz. servis.Dunya)."""

    # cwd_bul: servis.tanimla() taniyicilara `dunya` olarak bu nesneyi
    # verir (servis.Dunya ile ayni dikis adi).
    ZORUNLU = ("calistir", "yaz", "yonetici_mi", "sudo_var", "listele",
               "cwd_bul", "lan_adresi", "port_dolu", "ortam_metni",
               "saat", "uyu", "servisler")

    def __init__(self, **dikisler):
        eksik = [a for a in self.ZORUNLU if a not in dikisler]
        fazla = [a for a in dikisler if a not in self.ZORUNLU]
        if eksik or fazla:
            raise TypeError("Sistem dikisleri — eksik: %s, bilinmeyen: %s"
                            % (eksik, fazla))
        self.__dict__.update(dikisler)
        self.oturma_sn = OTURMA_SN


# --- okuma -----------------------------------------------------------------

def ortamdan_ev_ayarlari(metin):
    """Ortam dosyasi metninden (EV_PORT, EV_HOST); yazmayan ya da bozuk
    olan birimin varsayilanidir (8757, 0.0.0.0). Son atama gecerli
    (systemd gibi)."""
    port, host = servis.EV_PORT, "0.0.0.0"
    for satir in metin.splitlines():
        ad, ayrac, deger = satir.strip().partition("=")
        if not ayrac:
            continue
        if ad == "EV_PORT" and deger.strip().isdigit():
            port = int(deger.strip())
        elif ad == "EV_HOST" and deger.strip():
            host = deger.strip()
    return port, host


def _ozellikleri_coz(cikti):
    sonuc = {}
    for satir in cikti.splitlines():
        ad, ayrac, deger = satir.partition("=")
        if ayrac:
            sonuc[ad.strip()] = deger.strip()
    return sonuc


def birim_oku(sistem, servis_adi):
    """Birimin systemd'deki hali -> sozluk; systemctl calismadiysa None."""
    kod, cikti = sistem.calistir(
        ["systemctl", "show", birim_adi(servis_adi), "--no-pager",
         "--timestamp=unix", "--property=" + ",".join(OZELLIKLER)])
    if kod != 0:
        return None
    return _ozellikleri_coz(cikti)


def _kurulu_degil(bilgi):
    return bilgi is not None and bilgi.get("LoadState") == "not-found"


def kurulu_servisler(sistem, servisler):
    """systemd'nin tanidigi (birim dosyasi kurulu) servisler. systemctl
    calismazsa hepsi (hatayi systemctl'in kendisi soylesin)."""
    return [s for s in servisler if not _kurulu_degil(birim_oku(sistem, s.ad))]


def _baslangic_ani(bilgi):
    """ActiveEnterTimestamp (`--timestamp=unix`: "@1766275200") -> epoch."""
    eslesme = re.match(r"@(\d+)", bilgi.get("ActiveEnterTimestamp", ""))
    return int(eslesme.group(1)) if eslesme else None


def _ana_pid(bilgi):
    try:
        return int(bilgi.get("MainPID", "0")) or None
    except ValueError:
        return None


def _fazla_kopyalar(sistem, s, bilinen_pidler, surecler):
    """systemd'nin baslattigi surecler DISINDA, ayni servis olarak taninan
    surecler (elle baslatilmis kopya). Surec listesi okunamadiysa []."""
    if surecler is None:
        return []
    pidler = []
    for surec in surecler:
        if surec.pid in bilinen_pidler:
            continue
        if servis.tanimla(s, surec, sistem):
            pidler.append(surec.pid)
    return pidler


def _durum_satiri(sistem, s, bilgi, simdi):
    """(calisiyor mu, kullaniciya satir)."""
    if bilgi is None:
        return False, ("  ⚠️ %s: systemd'ye sorulamadi (systemctl calismadi)"
                       % s.baslik)
    if _kurulu_degil(bilgi):
        return False, ("  ❌ %s: systemd birimi kurulu degil (%s) — kurulum: "
                       "%s" % (s.baslik, birim_adi(s.ad),
                               KURULUM_KOMUTU.get(s.ad, "sudo kurulum/kur.sh")))
    acilista = bilgi.get("UnitFileState") == "enabled"
    acilis_notu = ("acilista kendiliginden baslar" if acilista else
                   "acilista BASLAMAZ (sudo systemctl enable %s)"
                   % birim_adi(s.ad))
    durum, alt = bilgi.get("ActiveState", "?"), bilgi.get("SubState", "?")
    if durum == "active" and alt == "running":
        an = _baslangic_ani(bilgi)
        ne_zaman = ""
        if an is not None:
            yas = max(0, simdi - an)
            ne_zaman = " — baslangic: %s, %s" % (
                servis._baslangic_metni(simdi, yas), servis.sure_metni(yas))
        return True, ("  ✅ %s: calisiyor%s (PID %s, systemd; %s)"
                      % (s.baslik, ne_zaman, bilgi.get("MainPID", "?"),
                         acilis_notu))
    if durum == "activating":
        return False, ("  ⚠️ %s: baslatiliyor / yeniden deneniyor (%s) — "
                       "surekli boyle kaliyorsa: ./haaland kayit %s"
                       % (s.baslik, alt, s.ad))
    if durum == "failed" and bilgi.get("Result") == "start-limit-hit":
        # StartLimitBurst: 5 dakikada 5'ten fazla baslatma (art arda
        # kur.sh / guncelle.sh / yeniden). Sayac sifirlanmadan baslamaz.
        return False, ("  ❌ %s: baslatma siniri doldu (5 dakikada 5'ten "
                       "fazla baslatildi) — sifirlayip baslatmak icin: sudo "
                       "systemctl reset-failed %s && ./haaland baslat %s; "
                       "neden sik yeniden basladigi: ./haaland kayit %s"
                       % (s.baslik, birim_adi(s.ad), s.ad, s.ad))
    if durum == "failed":
        return False, ("  ❌ %s: HATA ile kapandi (%s, cikis kodu %s) — "
                       "nedeni: ./haaland kayit %s"
                       % (s.baslik, bilgi.get("Result", "?"),
                          bilgi.get("ExecMainStatus", "?"), s.ad))
    # inactive / deactivating: durdurulmus ya da hatasiz (kod 0) cikmis.
    # (Dinleyici ayar eksikken 78 ile cikar ve "failed" gorunur — yukarida.)
    return False, ("  ❌ %s: calismiyor (%s; %s) — baslatmak icin: ./haaland "
                   "baslat %s; kendiliginden kapandiysa: ./haaland kayit %s"
                   % (s.baslik, durum, acilis_notu, s.ad, s.ad))


def durum(sistem):
    """Salt okunur ozet; yetki istemez."""
    yaz = sistem.yaz
    try:
        surecler = sistem.listele()
    except servis.ServisHatasi:
        surecler = None
    simdi = sistem.saat()
    calisan = {}
    yaz("Haaland servisleri (systemd):")
    for s in sistem.servisler:
        bilgi = birim_oku(sistem, s.ad)
        if _kurulu_degil(bilgi) and s.ad != "ev":
            # Istege bagli eklenti: kurulu degilse ariza degil.
            yaz("  ℹ️ %s: systemd birimi kurulu degil (%s) — istege bagli; "
                "kurmak icin: %s" % (s.baslik, birim_adi(s.ad),
                                     KURULUM_KOMUTU.get(s.ad, "sudo kurulum/kur.sh")))
        else:
            calisan[s.ad], satir = _durum_satiri(sistem, s, bilgi, simdi)
            yaz(satir)
        fazla = _fazla_kopyalar(
            sistem, s, {_ana_pid(bilgi or {})}, surecler)
        if fazla:
            yaz("       ⚠️ systemd DISINDA calisan kopya var (PID %s) — tek "
                "olmali, kopyalar birbiriyle kavga eder. Onu kapat: kill %s"
                % (", ".join(str(p) for p in fazla),
                   " ".join(str(p) for p in fazla)))
    if "ev" in calisan:
        metin = sistem.ortam_metni()
        port, host = ortamdan_ev_ayarlari(metin or "")
        if calisan["ev"]:
            yaz("Ev paneli:")
            if not sistem.port_dolu(port):
                yaz("  ⚠️ %d numarali port henuz cevap vermiyor — biraz sonra "
                    "yeniden bak; surerse: ./haaland kayit ev" % port)
                if metin is None:
                    yaz("     (%s okunamadi: EV_PORT orada degistirildiyse "
                        "panel o porttadir; dogru adres icin: sudo "
                        "./haaland durum)" % ORTAM_DOSYASI)
        else:
            yaz("Ev paneli su an KAPALI; ev sunucusu acilinca adresi:")
        if servis._yerel_mi(host):
            yaz("  evdeki telefon/bilgisayardan: yok — EV_HOST=%s (yalniz "
                "bu makine: http://%s:%d); ev agina acmak icin %s "
                "icindeki EV_HOST satirini kaldir" % (host, host, port,
                                                     ORTAM_DOSYASI))
        else:
            lan = (host if host not in servis._HER_ARAYUZ
                   else sistem.lan_adresi())
            adres = ("http://%s:%d" % (lan, port) if lan else
                     "ev agi adresi bulunamadi (bu makinenin IP'sinin sonuna "
                     ":%d ekle)" % port)
            yaz("  evdeki telefon/bilgisayardan: %s  (ayni agda olmali)"
                % adres)
    return all(calisan.values())


# --- yonetim (yonetici ister) ----------------------------------------------

def _yonetici_komutu(sistem, argv):
    """argv'yi yonetici olarak kosacak komut; yol yoksa None."""
    if sistem.yonetici_mi():
        return list(argv)
    if sistem.sudo_var():
        return ["sudo"] + list(argv)
    return None


def _yonet(sistem, eylem, secilen):
    """systemctl start|stop|restart; True = komut hatasiz dondu."""
    birimler = [birim_adi(s.ad) for s in secilen]
    komut = _yonetici_komutu(sistem, ["systemctl", eylem] + birimler)
    if komut is None:
        sistem.yaz("❌ Bu komut yonetici yetkisi ister ve bu makinede `sudo` "
                   "yok. Yonetici (root) olarak baglanip su komutu calistir:")
        sistem.yaz("    systemctl %s %s" % (eylem, " ".join(birimler)))
        return False
    kod, cikti = sistem.calistir(komut)
    if kod != 0:
        sistem.yaz("❌ `%s` basarisiz (cikis kodu %s)." % (" ".join(komut), kod))
        for satir in cikti.splitlines()[-servis.HATA_SATIR:]:
            sistem.yaz("    " + satir)
        if komut[0] == "sudo":
            sistem.yaz("   (sudo sifre istediyse ve giremediysen: komutu "
                       "kendi terminalinde calistir ya da root olarak baglan)")
        return False
    return True


def _oturmasini_bekle(sistem, secilen):
    """Baslatilan birimler 'calisiyor'a gecene (ya da hata verene) dek kisa
    bir sure bekler; durum() son hali zaten yeniden okur. Once sabit bir
    pay: `systemctl start` surec dogar dogmaz doner; baslar baslamaz olen
    servis (port dolu, ayar eksik) ancak bir-iki saniye sonra belli olur."""
    basla = sistem.saat()
    sistem.uyu(min(ILK_BEKLEME_SN, sistem.oturma_sn))
    while sistem.saat() - basla < sistem.oturma_sn:
        haller = [(birim_oku(sistem, s.ad) or {}).get("ActiveState")
                  for s in secilen]
        if all(h in ("active", "failed", "inactive") for h in haller):
            return
        sistem.uyu(servis.YOKLAMA_SN)


def baslat(sistem, secilen, eylem="start"):
    tamam = _yonet(sistem, eylem, secilen)
    if tamam:
        _oturmasini_bekle(sistem, secilen)
    sistem.yaz("")
    hepsi = durum(sistem)
    if not tamam or not hepsi:
        sistem.yaz("Bir seyler eksik kaldi (yukaridaki ❌/⚠️ satirlari). "
                   "Ayrinti icin: ./haaland kayit")
    return tamam and all(
        (birim_oku(sistem, s.ad) or {}).get("ActiveState") == "active"
        for s in secilen)


def durdur(sistem, secilen):
    # systemctl birimleri verilen sirayla durdurur: once dinleyici.
    tamam = _yonet(sistem, "stop", list(reversed(list(secilen))))
    if tamam:
        for s in secilen:
            sistem.yaz("✅ %s durduruldu." % s.baslik)
    return tamam


def kayit(sistem, secilen, n=servis.KAYIT_SATIR):
    for s in secilen:
        komut = ["journalctl", "-u", birim_adi(s.ad), "-n", str(n),
                 "--no-pager", "-o", "short-iso"]
        kod, cikti = sistem.calistir(komut)
        sistem.yaz("— %s — son %d satir (journalctl -u %s):"
                   % (s.baslik, n, birim_adi(s.ad)))
        for satir in cikti.splitlines():
            sistem.yaz("    " + satir)
        if "-- No entries --" in cikti and not sistem.yonetici_mi():
            # journalctl yetkisize hata vermez: 0 koduyla bos kayit gosterir.
            sistem.yaz("    Kayit bos gorunuyor; bu kullanici servisin "
                       "kaydini goremiyor olabilir. Sudo ile calistir: "
                       "sudo ./haaland kayit %s" % s.ad)
        elif kod != 0 or not cikti.strip() or "No journal files" in cikti:
            sistem.yaz("    (kayit okunamadiysa yetki eksiktir: `sudo "
                       "./haaland kayit %s` ya da kullaniciyi systemd-journal "
                       "grubuna ekle)" % s.ad)


def calis(argv, sistem):
    """Komutu kosar, cikis kodunu dondurur (0 iyi, 1 sorun, 2 kullanim)."""
    try:
        komut, secilen, ayikla, n = servis._coz(argv, sistem)
    except servis._Kullanim as hata:
        if hata.mesaj:
            sistem.yaz("Anlamadim: %s." % hata.mesaj)
            sistem.yaz("")
        sistem.yaz(servis.KULLANIM)
        return 2 if hata.mesaj else 0
    if ayikla:
        sistem.yaz("Not: bu makinede servisler systemd ile kosuyor; --ayikla "
                   "burada yok sayilir. Ayrintili izleme icin "
                   "/etc/haaland/ortam dosyasina SES_AYIKLA=1 yazip "
                   "`./haaland yeniden dinleyici` de.")
    if komut == "durum":
        durum(sistem)
        return 0
    adlar = {s.ad for s in sistem.servisler}
    if not any(p in adlar for p in argv):
        # Ad verilmedi: yalniz kurulu birimler (ses eklentisi istege bagli).
        secilen = kurulu_servisler(sistem, secilen)
        if not secilen:
            sistem.yaz("❌ Hicbir Haaland systemd birimi kurulu degil — "
                       "kurulum: sudo kurulum/kur.sh")
            return 1
    if komut == "kayit":
        kayit(sistem, secilen, n)
        return 0
    if komut == "durdur":
        return 0 if durdur(sistem, secilen) else 1
    eylem = "start" if komut == "baslat" else "restart"
    return 0 if baslat(sistem, secilen, eylem) else 1


# --- gercek dikisler (yalniz main() kullanir) ------------------------------

def gercek_calistir(argv):
    """Komutu kosar -> (cikis kodu, stdout+stderr metni). sudo sifre
    sorabilsin diye stdin terminalde kalir."""
    try:
        sonuc = subprocess.run(argv, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=120)
    except FileNotFoundError:
        return 127, "%s bulunamadi" % argv[0]
    except (OSError, subprocess.SubprocessError) as hata:
        return 1, "%s: %s" % (argv[0], type(hata).__name__)
    return sonuc.returncode, sonuc.stdout.decode("utf-8", "replace")


def gercek_ortam_metni(yol=ORTAM_DOSYASI):
    """Ortam dosyasinin metni; dosya yoksa "" (birim varsayilanlari),
    okunamiyorsa (yetkisiz kullanici) None. Anahtar satirlari da okunur ama
    hicbir yere yazilmaz: yalniz EV_PORT / EV_HOST cikarilir."""
    try:
        with open(yol, encoding="utf-8", errors="replace") as f:
            return f.read()
    except FileNotFoundError:
        return ""
    except OSError:
        return None


def gercek_sistem():
    return Sistem(
        calistir=gercek_calistir, yaz=servis._yaz,
        yonetici_mi=lambda: os.geteuid() == 0,
        sudo_var=lambda: shutil.which("sudo") is not None,
        listele=servis.gercek_listele, cwd_bul=servis.gercek_cwd_bul,
        lan_adresi=servis.gercek_lan_adresi,
        port_dolu=servis.gercek_port_dolu, ortam_metni=gercek_ortam_metni,
        saat=time.time, uyu=time.sleep,
        servisler=servis.varsayilan_servisler())


def main(argv=None):
    try:
        return calis(sys.argv[1:] if argv is None else argv, gercek_sistem())
    except KeyboardInterrupt:
        servis._yaz("\nYarida kesildi — son durum icin: ./haaland durum")
        return 130
