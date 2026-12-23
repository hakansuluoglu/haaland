"""Servis baslaticisi — iki servisi tek kisa komutla yonetir.

Kullanim (depo kokunden):
    ./haaland baslat | durdur | durum | yeniden | kayit   [ev|dinleyici]
    ./haaland demo     sahte cihazli onizleme (python -m ev.panel_demo), on planda
ya da:  cd yazilim && .venv/bin/python -m arac.servis <komut>

Iki servis:
    ev         python -m ev.sunucu          (panel + ev cihazlari, port 8757)
    dinleyici  python -m ses.dinleyici --kaynak ag --sohbet --ev

Degismez kurallar:
  - ASLA cift kopya. Bir servis baslatilmadan once surec listesi taranir;
    elle baslatilmis olanlar da bulunur. Tanima komut satirinin YAPISINA
    bakar (`-m ses.dinleyici`, `-m ev.sunucu`), yorumlayicinin yoluna ya
    da harf buyuklugune degil: macOS'ta surec `.../Python.app/Contents/
    MacOS/Python -m ses.dinleyici` diye gorunur ve `pgrep -f "python -m
    ses.dinleyici"` onu KACIRIR (iki dinleyici boyle ayni ses dugumu
    baglantisi icin kavga edebilir).
  - Durdurma: TERM -> gittigini dogrula -> sure dolarsa KILL -> hala
    duruyorsa acikca "kapatilamadi". Yalniz servislerden biri oldugu
    komut satirindan dogrulanan surece sinyal gider (pidfile'daki numara
    baska programa gecmis olabilir).
  - Anahtar (ELEVENLABS_API_KEY) yalniz dinleyicinin ORTAMINA konur; argv'ye,
    ekrana, kayda yazilmaz.
  - Otomatik yeniden baslatma YOK: olen servis olu kalir, `durum` soyler
    (port doluyken sonsuz dongude denemesin diye).

Dis dunyaya dokunan her sey (surec listesi, baslatma, sinyal, saat, port,
durum klasoru) `Dunya` dikislerinden gecer; gercekleri yalniz main() kurar.
Testler (tests/test_arac_servis.py) sahte dunya ile kosar. Yalniz standart
kutuphane; macOS ve Linux'ta ayni.

Linux'ta servisler systemd birimi olarak kuruluysa (kurulum/kur.sh) bu
dosyanin pidfile yolu KULLANILMAZ: main() ayni komutlari
arac/servis_systemd.py'ye yonlendirir (HAALAND_SYSTEMD=0 ile kapatilir).
`demo` ikisinden de once ele alinir: servis degildir, on planda kosar.
"""
import fcntl
import os
import re
import shlex
import signal
import socket
import stat
import subprocess
import sys
import time
from collections import namedtuple
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from arac import prova

EV_PORT = 8757
TERM_BEKLEME_SN = 10.0   # TERM'den sonra kendiliginden kapanmasi icin
KILL_BEKLEME_SN = 5.0    # KILL'den sonra surec listesinden dusmesi icin
YOKLAMA_SN = 0.25
KAYIT_SINIRI = 1024 * 1024   # bayt; asilirsa baslatirken .1'e cevrilir
KAYIT_SATIR = 30
HATA_SATIR = 15
ANAHTAR_ADI = "ELEVENLABS_API_KEY"
# Hicbir servise kabuktan miras gecmeyenler. SES_AYIKLA_KAYIT duyulan her
# cumleyi wav olarak kaydeder — baslatici bunu hic acmaz.
YASAK_ORTAM = ("SES_AYIKLA", "SES_AYIKLA_KAYIT", ANAHTAR_ADI)
KABUK_DOSYALARI = (".zshrc", ".zshenv", ".zprofile", ".bashrc",
                   ".bash_profile", ".profile")

# python, python3, python3.14, Python (macOS), pythonw, python3.14t
PYTHON_ADI = re.compile(r"^pythonw?[0-9.]*t?$", re.IGNORECASE)
_ANAHTAR_SATIRI = re.compile(r"^\s*export\s+" + ANAHTAR_ADI + r"=(.*)$")

# pid, kac saniyedir acik, calistirilan dosyanin kisa adi (ps ucomm), komut
Surec = namedtuple("Surec", "pid yas_sn ad komut")
# bizim: pidfile'daki numara (bu baslatici baslatti)
Ornek = namedtuple("Ornek", "pid yas_sn bizim")
Hedef = namedtuple("Hedef", "tur ad kalan")   # tur: "modul" | "betik"


class ServisHatasi(Exception):
    """Kullaniciya tek cumleyle soylenecek, beklenen hata."""


class SurecListesiHatasi(ServisHatasi):
    pass


class Servis:
    """Bir servisin tanimi: nasil taninir, nasil baslatilir."""

    def __init__(self, ad, baslik, tanir, komut, dizin, ortam, port=None,
                 bekleme_sn=5.0, hazirlik=None, ayikla_ortam=None,
                 kurulu=None):
        self.ad = ad              # komut satirindaki kisa ad
        self.baslik = baslik      # kullaniciya gorunen ad
        self.tanir = tanir        # (hedef, pid, dunya) -> True/False
        self.komut = komut        # (dunya, ayikla) -> argv
        self.dizin = dizin        # (dunya) -> calisma dizini
        self.ortam = ortam        # sabit ortam degiskenleri
        self.port = port          # dinledigi port (varsa)
        self.bekleme_sn = bekleme_sn  # "baslar baslamaz oldu mu" penceresi
        self.hazirlik = hazirlik  # (dunya) -> (sorun cumleleri, gizli ortam)
        self.ayikla_ortam = ayikla_ortam or {}   # yalniz --ayikla ile
        # (dunya) -> (kurulu mu, kurulu degilse kisa neden); None = hep
        # kurulu. Istege bagli eklenti (dinleyici) icin: `durum` kurulmamis
        # ve calismayan eklentiyi ariza saymaz.
        self.kurulu = kurulu


class Dunya:
    """Dis dunyaya acilan dikisler. Hepsi ZORUNLU: unutulan bir dikis
    sessizce gercek os.kill'e dusmesin, TypeError versin."""

    ZORUNLU = ("listele", "cwd_bul", "dinlenen_adresler", "sinyal", "calistir",
               "saat", "uyu", "port_dolu", "port_sahibi", "lan_adresi", "kok",
               "ortam", "ev_dizini", "depo", "python", "cihaz_json",
               "servisler", "yaz")

    def __init__(self, **dikisler):
        eksik = [a for a in self.ZORUNLU if a not in dikisler]
        fazla = [a for a in dikisler if a not in self.ZORUNLU]
        if eksik or fazla:
            raise TypeError("Dunya dikisleri — eksik: %s, bilinmeyen: %s"
                            % (eksik, fazla))
        self.__dict__.update(dikisler)
        self.term_bekleme_sn = TERM_BEKLEME_SN
        self.kill_bekleme_sn = KILL_BEKLEME_SN


# --- taniyici: surec listesindeki bir satir hangi servis? -------------------

def _hedef(args):
    """Yorumlayicidan SONRAKI parcalardan ne calistigini cikarir:
    `-m modul` -> Hedef("modul"), ilk secenek olmayan parca -> betik.
    `-c` (satir ici kod) ve bos komut -> None."""
    i = 0
    while i < len(args):
        p = args[i]
        if p in ("-W", "-X", "--check-hash-based-pycs"):
            i += 2
            continue
        if p == "-":
            return None
        if p.startswith("--"):
            i += 1
            continue
        if p.startswith("-"):
            harfler = p[1:]
            for j, harf in enumerate(harfler):   # birlesik: -um, -mmodul
                if harf == "c":
                    return None
                if harf == "m":
                    if harfler[j + 1:]:
                        return Hedef("modul", harfler[j + 1:],
                                     tuple(args[i + 1:]))
                    if i + 1 < len(args):
                        return Hedef("modul", args[i + 1], tuple(args[i + 2:]))
                    return None
                if harf in "WX":   # -Wignore: gerisi degerdir
                    break
            i += 1
            continue
        return Hedef("betik", p, tuple(args[i + 1:]))
    return None


def hedefler(komut):
    """Komut satirindan olasi hedefler. ps argumanlari bosluklarla
    birlestirir; yorumlayici yolunda bosluk varsa ("/Users/x/Ev Projesi/
    .venv/bin/python") yolun nerede bittigi belli olmaz — o yuzden yol
    parcasi gibi duran sonraki python adlari da denenir."""
    parcalar = komut.split()
    sonuc = []
    for i, p in enumerate(parcalar):
        if i > 0:
            if "/" not in p or not PYTHON_ADI.match(os.path.basename(p)):
                continue
            if any(o.startswith("-") for o in parcalar[1:i]):
                continue
        hedef = _hedef(parcalar[i + 1:])
        if hedef is not None:
            sonuc.append(hedef)
    return sonuc


def tanimla(servis, surec, dunya):
    """True: bu surec o servis. False: degil.

    Once surecin kendisi python mu diye bakilir (ps'in verdigi dosya adi:
    macOS'ta "Python", Linux'ta "python3") — boylece metninde komut gecen
    kabuk sarmalayicilari, grep, tail, editorler elenir."""
    if not PYTHON_ADI.match(os.path.basename(surec.ad.strip())):
        return False
    return any(servis.tanir(hedef, surec.pid, dunya)
               for hedef in hedefler(surec.komut))


def modul_tanir(modul):
    """`python -m <modul>` taniyicisi."""
    def tanir(hedef, pid, dunya):
        return hedef.tur == "modul" and hedef.ad.lower() == modul.lower()
    return tanir


def ornekleri_bul(dunya, servis, surecler=None):
    """Servisin su an calisan TUM kopyalari (elle baslatilanlar dahil)."""
    if surecler is None:
        surecler = dunya.listele()
    kayitli = _pid_oku(dunya, servis)
    return [Ornek(s.pid, s.yas_sn, s.pid == kayitli)
            for s in surecler if tanimla(servis, s, dunya)]


# --- anahtar ---------------------------------------------------------------

def _kabuk_degeri(ham):
    """`export AD=...` satirinin sag tarafindan degeri cikarir (tirnak,
    satir sonu yorumu, `;` ayiklanir). Degisken/komut acilimi isteyen
    deger cozulmez -> None. Hata mesajlarina deger ASLA girmez."""
    try:
        ayirici = shlex.shlex(ham, posix=True, punctuation_chars=True)
        ayirici.whitespace_split = True
        parcalar = list(ayirici)
    except ValueError:
        return None
    if not parcalar or not parcalar[0] or parcalar[0][0] in ";&|()<>":
        return None
    if "$" in parcalar[0] or "`" in parcalar[0]:
        return None
    return parcalar[0]


def anahtar_bul(ortam, ev_dizini):
    """ELEVENLABS_API_KEY: once ortam, yoksa kabuk ayar dosyalarindaki son
    `export ELEVENLABS_API_KEY=...` satiri (etkilesimsiz baslatmada kabuk
    dosyalari okunmadigi icin). Bulunamazsa None."""
    deger = ortam.get(ANAHTAR_ADI)
    if deger:
        return deger
    for ad in KABUK_DOSYALARI:
        try:
            metin = (Path(ev_dizini) / ad).read_text(errors="replace")
        except OSError:
            continue
        ham = None
        for satir in metin.splitlines():
            eslesme = _ANAHTAR_SATIRI.match(satir)
            if eslesme:
                ham = eslesme.group(1)
        if ham is not None:
            deger = _kabuk_degeri(ham)
            if deger:
                return deger
    return None


def _maskele(metin, anahtar):
    return metin.replace(anahtar, "***") if anahtar else metin


# --- hazirlik (prova.py'nin kontrolleri) -----------------------------------

def _dinleyici_hazirlik(dunya):
    """Dinleyici icin gerekenler: ses dugumu ayari, anahtar, Claude girisi.
    Kontroller arac/prova.py'den; hicbiri aga cikmaz."""
    sorunlar = []
    ok, mesaj = prova.cihaz_ayar_kontrol(dunya.cihaz_json)
    if not ok:
        sorunlar.append(mesaj)
    anahtar = anahtar_bul(dunya.ortam, dunya.ev_dizini)
    ok, _ = prova.anahtar_kontrol(ANAHTAR_ADI,
                                  {ANAHTAR_ADI: anahtar} if anahtar else {})
    if not ok:
        sorunlar.append("ElevenLabs anahtari bulunamadi: ortamda ya da kabuk "
                        "dosyasinda (~/.zshrc, ~/.bashrc...) `export %s=...` "
                        "satiri olmali" % ANAHTAR_ADI)
    ok, mesaj = prova.claude_giris_kontrol(
        dict(dunya.ortam, HOME=str(dunya.ev_dizini)))
    if not ok:
        sorunlar.append(mesaj)
    return sorunlar, ({ANAHTAR_ADI: anahtar} if anahtar else {})


def _dinleyici_kurulu(dunya):
    """Ses eklentisi bu kopyada ayarli mi: `./haaland`in dinleyicisi ses
    dugumuyle (--kaynak ag) calisir, ayari ses-dugumu/cihaz.json'dadir (git'e
    girmez). Yalniz VARLIGINA bakilir; icerigi baslatirken denetlenir."""
    yol = Path(dunya.cihaz_json)
    if yol.exists():
        return True, None
    try:
        goreli = os.path.relpath(str(yol), str(dunya.depo))
    except ValueError:
        goreli = str(yol)
    if goreli.startswith(".."):
        goreli = str(yol)
    return False, "%s yok" % goreli


def _ev_hazirlik(dunya):
    """ev/cihazlar.json (evin cihaz kaydi) git'e girmez; kullanici kendi
    kopyasinda olusturur. Sunucu o dosya yoksa BOS evle acilir (ilk kurulum
    uyarisini kaydina yazar) — arka planda baslatilan bos bir sunucu ise
    yaramaz ve yanlis klasorden baslatildigini gizler. O yuzden burada sart;
    ne yapilacagini soyler. Yalniz VARLIGINA bakilir, icerigi okunmaz.
    (ev/gizli.json sart degil: sifre isteyen cihazi olmayan ev de olur.)"""
    if not (Path(dunya.depo) / "ev" / "cihazlar.json").exists():
        return (["ev/cihazlar.json bu klasorde yok (evin cihaz kaydi): %s — "
                 "once ev/cihazlar.ornek.json'u ev/cihazlar.json olarak "
                 "kopyalayip doldur (ev/README.md \"Kurulum\"); sahte "
                 "cihazlarla denemek icin: ./haaland demo" % dunya.depo], {})
    return [], {}


def varsayilan_servisler():
    """Iki servis, BASLATMA sirasiyla (durdurma tersinden)."""
    def yazilim(dunya):
        return str(Path(dunya.depo) / "yazilim")

    return (
        Servis(ad="ev", baslik="Ev sunucusu (panel + ev cihazlari)",
               tanir=modul_tanir("ev.sunucu"),
               komut=lambda dunya, ayikla: [dunya.python, "-m", "ev.sunucu"],
               dizin=lambda dunya: str(dunya.depo),
               ortam={"EV_HOST": "0.0.0.0", "EV_PORT": str(EV_PORT)},
               port=EV_PORT, bekleme_sn=20.0, hazirlik=_ev_hazirlik),
        Servis(ad="dinleyici", baslik="Dinleyici (Haaland'in kulagi)",
               tanir=modul_tanir("ses.dinleyici"),
               komut=lambda dunya, ayikla: [
                   dunya.python, "-m", "ses.dinleyici",
                   "--kaynak", "ag", "--sohbet", "--ev"],
               dizin=yazilim,
               ortam={"SES_STT": "bulut", "SES_TTS": "bulut",
                      "EV_PORT": str(EV_PORT), "SOHBET_ZAMANASIMI_SN": "90"},
               bekleme_sn=5.0, hazirlik=_dinleyici_hazirlik,
               ayikla_ortam={"SES_AYIKLA": "1"}, kurulu=_dinleyici_kurulu),
    )


def ortam_kur(dunya, servis, gizli, ayikla):
    """Servisin ortami: kabuktan miras + servisin sabitleri. Ayiklama
    degiskenleri ve anahtar mirastan SILINIR; anahtar yalniz `gizli` ile
    (dinleyiciye) geri konur, SES_AYIKLA yalniz --ayikla ile."""
    ortam = dict(dunya.ortam)
    for ad in YASAK_ORTAM:
        ortam.pop(ad, None)
    ortam["PYTHONUNBUFFERED"] = "1"   # kayit canli aksin
    ortam.update(servis.ortam)
    ortam.update(gizli)
    if ayikla:
        ortam.update(servis.ayikla_ortam)
    return ortam


# --- durum klasoru: pidfile, kayit, kilit ----------------------------------

def durum_dizini(ortam, ev_dizini):
    """Kullaniciya ozel durum klasoru (depo disinda): pidfile + kayitlar."""
    ozel = ortam.get("HAALAND_DURUM_DIZINI")
    if ozel:
        return Path(ozel)
    xdg = ortam.get("XDG_STATE_HOME")
    taban = Path(xdg) if xdg else Path(ev_dizini) / ".local" / "state"
    return taban / "haaland"


def dizin_hazirla(kok):
    """Klasoru yalniz sahibine acik (0700) olusturur/daraltir."""
    kok = Path(kok)
    os.makedirs(str(kok), mode=0o700, exist_ok=True)
    bilgi = os.lstat(str(kok))
    if not stat.S_ISDIR(bilgi.st_mode):
        raise ServisHatasi("durum klasoru gercek bir klasor degil: %s" % kok)
    if bilgi.st_uid != os.getuid():
        raise ServisHatasi("durum klasoru baska bir kullaniciya ait: %s" % kok)
    if stat.S_IMODE(bilgi.st_mode) != 0o700:
        os.chmod(str(kok), 0o700)


@contextmanager
def kilit(kok):
    """Ayni anda tek baslat/durdur/yeniden: iki komut yarisirsa ikisi de
    'calisan yok' gorup cift kopya baslatabilirdi."""
    fd = os.open(str(Path(kok) / "kilit"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ServisHatasi("baska bir haaland komutu su an calisiyor — "
                               "bitmesini bekleyip tekrar dene")
        yield
    finally:
        os.close(fd)


def _pid_yolu(dunya, servis):
    return Path(dunya.kok) / (servis.ad + ".pid")


def _kayit_yolu(dunya, servis):
    return Path(dunya.kok) / (servis.ad + ".log")


def _pid_oku(dunya, servis):
    try:
        return int(_pid_yolu(dunya, servis).read_text().strip())
    except (OSError, ValueError):
        return None


def _pid_yaz(dunya, servis, pid):
    yol = _pid_yolu(dunya, servis)
    gecici = str(yol) + ".yeni"
    fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("%d\n" % pid)
    os.replace(gecici, str(yol))


def _pid_sil(dunya, servis):
    try:
        os.unlink(str(_pid_yolu(dunya, servis)))
    except OSError:
        pass


def _kayit_hazirla(dunya, servis):
    """Kayit dosyasini baslatmaya hazirlar: sinir asildiysa `.1`'e cevirir
    (ondan eskisi silinir), 0600 ile acar, baslik satiri yazar."""
    yol = _kayit_yolu(dunya, servis)
    try:
        if os.path.getsize(str(yol)) > KAYIT_SINIRI:
            os.replace(str(yol), str(yol) + ".1")
    except OSError:
        pass
    fd = os.open(str(yol), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.fchmod(fd, 0o600)
        damga = time.strftime("%Y-%m-%d %H:%M:%S",
                              time.localtime(dunya.saat()))
        os.write(fd, ("\n=== %s  haaland baslatti: %s ===\n"
                      % (damga, servis.baslik)).encode("utf-8"))
    finally:
        os.close(fd)
    return yol


def _son_satirlar(yol, n):
    """Dosyanin son n satiri; dosya yoksa None."""
    try:
        with open(str(yol), "rb") as f:
            f.seek(0, os.SEEK_END)
            boy = f.tell()
            f.seek(max(0, boy - 256 * 1024))
            veri = f.read()
    except OSError:
        return None
    return veri.decode("utf-8", "replace").splitlines()[-n:]


# --- metin yardimcilari ----------------------------------------------------

def sure_metni(sn):
    dakika = int(sn // 60)
    if dakika < 1:
        return "az once"
    gun, kalan = divmod(dakika, 24 * 60)
    saat, dakika = divmod(kalan, 60)
    parcalar = []
    if gun:
        parcalar.append("%d gun" % gun)
    if saat:
        parcalar.append("%d saat" % saat)
    if dakika and not gun:
        parcalar.append("%d dakika" % dakika)
    return " ".join(parcalar) + " once"


def _baslangic_metni(simdi, yas_sn):
    b, s = time.localtime(simdi - yas_sn), time.localtime(simdi)
    fark = (date(s.tm_year, s.tm_mon, s.tm_mday).toordinal()
            - date(b.tm_year, b.tm_mon, b.tm_mday).toordinal())
    gun = {0: "bugun", 1: "dun"}.get(fark) or time.strftime("%d.%m.%Y", b)
    return "%s %s" % (gun, time.strftime("%H:%M", b))


def _pidler(ornekler):
    return ", ".join(str(o.pid) for o in ornekler)


def _baska_kopya(dunya, servis, pid):
    """Calisan kopya bu deponun disindaki bir klasorden (baska worktree)
    baslatilmissa o klasor; ayniysa ya da bilinmiyorsa None."""
    cwd = dunya.cwd_bul(pid)
    if not cwd:
        return None
    if os.path.realpath(cwd) == os.path.realpath(servis.dizin(dunya)):
        return None
    return cwd


# --- durum -----------------------------------------------------------------

_HER_ARAYUZ = ("0.0.0.0", "::")


def _yerel_mi(host):
    return host.startswith("127.") or host == "::1"


def panel_adresi(adresler):
    """Ev sunucusunun dinledigi adreslerden (port, dinledigi host).
    host None: her arayuz (ev agina acik); bilinmiyorsa EV_PORT'u ve None
    verir (`./haaland baslat ev` boyle baslatir)."""
    if not adresler:
        return EV_PORT, None
    portlar = sorted({port for _, port in adresler})
    port = EV_PORT if EV_PORT in portlar else portlar[0]
    hostlar = [h for h, p in adresler if p == port]
    if any(h in _HER_ARAYUZ for h in hostlar):
        return port, None
    yerel_olmayan = [h for h in hostlar if not _yerel_mi(h)]
    return port, (yerel_olmayan or hostlar)[0]


def durum(dunya):
    """Salt okunur ozet: surec listesi + pidfile (+ ev sunucusunun dinledigi
    adres, isletim sistemine sorulur). Hicbir seye baglanmaz, hicbir
    dosya/klasor olusturmaz."""
    yaz = dunya.yaz
    surecler = dunya.listele()
    simdi = dunya.saat()
    calisan = {}
    panel_pid = None
    yaz("Haaland servisleri:")
    for servis in dunya.servisler:
        ornekler = ornekleri_bul(dunya, servis, surecler)
        kopyalar = [(o, _baska_kopya(dunya, servis, o.pid)) for o in ornekler]
        bizimkiler = [o for o, baska in kopyalar if not baska]
        calisan[servis.ad] = bool(ornekler)
        if servis.ad == "ev" and ornekler:
            panel_pid = (bizimkiler or ornekler)[0].pid
        kurulu, neden = (servis.kurulu(dunya) if servis.kurulu
                         else (True, None))
        if not ornekler and not kurulu:
            # Istege bagli eklenti hic ayarlanmamis: ariza degil.
            yaz("  ℹ️ %s: kurulu degil (%s) — istege bagli ses eklentisi; "
                "kurulum: yazilim/README.md ('Ses dugumu') ya da "
                "skills/setting-up-voice" % (servis.baslik, neden))
        elif not ornekler:
            yaz("  ❌ %s: calismiyor — baslatmak icin: ./haaland baslat %s"
                % (servis.baslik, servis.ad))
        elif len(ornekler) > 1:
            yaz("  ⚠️ %s: %d KOPYA calisiyor (PID %s) — tek olmali, fazlasi "
                "birbiriyle kavga eder; duzeltmek icin: ./haaland yeniden %s"
                % (servis.baslik, len(ornekler), _pidler(ornekler), servis.ad))
            if len(bizimkiler) < len(ornekler):
                for o, baska in kopyalar:
                    yaz("       PID %d: %s" % (o.pid, baska or "bu kopya"))
        elif not bizimkiler:
            # Kodun baska bir kopyasi (worktree, ikinci clone) calisiyor:
            # bu kopya icin "calisiyor" denmez; ikinci kopya da baslatilamaz.
            o, baska = kopyalar[0]
            yaz("  ⚠️ %s: bu kopyadan degil, kodun baska bir kopyasindan "
                "calisiyor: %s (PID %d) — buradan calistirmak icin: "
                "./haaland yeniden %s (otekini durdurur)"
                % (servis.baslik, baska, o.pid, servis.ad))
        else:
            o = ornekler[0]
            yaz("  ✅ %s: calisiyor — baslangic: %s, %s (PID %d, %s)"
                % (servis.baslik, _baslangic_metni(simdi, o.yas_sn),
                   sure_metni(o.yas_sn), o.pid,
                   "haaland ile baslatildi" if o.bizim
                   else "elle baslatilmis"))
    adlar = set(calisan)
    if "ev" in adlar:
        port, host = panel_adresi(
            dunya.dinlenen_adresler(panel_pid) if panel_pid else None)
        if calisan["ev"]:
            yaz("Ev paneli:")
        else:
            yaz("Ev paneli su an KAPALI; ev sunucusu acilinca adresleri:")
        if host is not None and _yerel_mi(host):
            yaz("  evdeki telefon/bilgisayardan: yok — sunucu yalniz %s'i "
                "dinliyor (ev agina acmak icin EV_HOST=0.0.0.0 ile baslat; "
                "./haaland baslat ev boyle baslatir)" % host)
            yaz("  bu bilgisayardan:             http://%s:%d" % (host, port))
        elif host is not None:
            yaz("  evdeki telefon/bilgisayardan: http://%s:%d  (ayni Wi-Fi'da "
                "olmali)" % (host, port))
        else:
            lan = dunya.lan_adresi()
            ev_agi = ("http://%s:%d" % (lan, port) if lan else
                      "ev agi adresi bulunamadi (bu bilgisayarin IP'sinin "
                      "sonuna :%d ekle)" % port)
            yaz("  evdeki telefon/bilgisayardan: %s  (ayni Wi-Fi'da olmali)"
                % ev_agi)
            yaz("  bu bilgisayardan:             http://127.0.0.1:%d" % port)


# --- baslat ----------------------------------------------------------------

def _baslat_bir(dunya, servis, ayikla):
    """Servisi baslatir; True = calisiyor (yeni ya da zaten). Calisan bir
    kopya varsa ikincisi ASLA baslatilmaz."""
    yaz = dunya.yaz
    ornekler = ornekleri_bul(dunya, servis)
    if ornekler:
        yaz("✅ %s zaten calisiyor (PID %s) — ikinci kopya baslatilmadi."
            % (servis.baslik, _pidler(ornekler)))
        return True
    _pid_sil(dunya, servis)   # bayat pidfile: gosterdigi surec artik yok

    gizli = {}
    if servis.hazirlik is not None:
        sorunlar, gizli = servis.hazirlik(dunya)
        for sorun in sorunlar:
            yaz("❌ %s — %s baslatilmadi." % (sorun, servis.ad))
        if sorunlar:
            return False

    if servis.port and dunya.port_dolu(servis.port):
        sahip = dunya.port_sahibi(servis.port)
        yaz("❌ %s baslatilmadi: %d numarali portu baska bir program "
            "kullaniyor%s. O program kapanmadan burasi acilamaz."
            % (servis.baslik, servis.port, " — %s" % sahip if sahip else ""))
        return False

    anahtar = gizli.get(ANAHTAR_ADI)
    try:
        kayit_yolu = _kayit_hazirla(dunya, servis)
        surec = dunya.calistir(servis.komut(dunya, ayikla),
                               servis.dizin(dunya),
                               ortam_kur(dunya, servis, gizli, ayikla),
                               str(kayit_yolu))
    except OSError as hata:
        yaz("❌ %s baslatilamadi: %s" % (servis.baslik, hata))
        return False
    _pid_yaz(dunya, servis, surec.pid)

    # Baslar baslamaz oldu mu? Cikis koduna degil "hala ayakta mi"ya bakilir:
    # dinleyici ayar eksikken hatasiz (kod 0) cikar.
    basla = dunya.saat()
    cevap_veriyor = servis.port is None
    while True:
        kod = surec.poll()
        if kod is not None:
            yaz("❌ %s baslar baslamaz kapandi (cikis kodu %s). Kaydinin "
                "son satirlari:" % (servis.baslik, kod))
            for satir in _son_satirlar(kayit_yolu, HATA_SATIR) or []:
                yaz("    " + _maskele(satir, anahtar))
            _pid_sil(dunya, servis)
            return False
        if servis.port and dunya.port_dolu(servis.port):
            cevap_veriyor = True
            break
        if dunya.saat() - basla >= servis.bekleme_sn:
            break
        dunya.uyu(YOKLAMA_SN)

    yaz("✅ %s baslatildi (PID %d)." % (servis.baslik, surec.pid))
    if not cevap_veriyor:
        yaz("   ⚠️ %d sn gecti, %d numarali port henuz cevap vermiyor — biraz "
            "sonra `./haaland durum` ve `./haaland kayit %s` ile bak."
            % (servis.bekleme_sn, servis.port, servis.ad))
    gorunen = [o.pid for o in ornekleri_bul(dunya, servis)]
    if surec.pid not in gorunen:
        yaz("   ⚠️ Baslattigim sureci surec listesinde taniyamadim — cift "
            "kopya korumasi bu makinede ise yaramiyor olabilir; `./haaland "
            "durum` ciktisini kontrol et.")
    elif len(gorunen) > 1:
        yaz("   ⚠️ Ayni anda baska bir kopya daha acilmis (PID %s) — "
            "duzeltmek icin: ./haaland yeniden %s"
            % (", ".join(str(p) for p in gorunen), servis.ad))
    return True


def _ozet(dunya, iyi):
    dunya.yaz("")
    durum(dunya)
    if not iyi:
        dunya.yaz("Bir seyler eksik kaldi (yukaridaki ❌/⚠️ satirlari). "
                  "Ayrinti icin: ./haaland kayit")


def baslat(dunya, secilen, ayikla=False):
    iyi = True
    for servis in secilen:
        if not _baslat_bir(dunya, servis, ayikla):
            iyi = False
    _ozet(dunya, iyi)
    return iyi


# --- durdur ----------------------------------------------------------------

def _sinyal_gonder(dunya, pid, sinyal):
    try:
        dunya.sinyal(pid, sinyal)
    except ProcessLookupError:
        pass   # arada kendiliginden kapanmis
    except PermissionError:
        dunya.yaz("⚠️ PID %d'e sinyal gonderme iznim yok (baska kullanicinin "
                  "programi olabilir)." % pid)


def _gitmesini_bekle(dunya, servis, pidler, sure_sn):
    """pidler'den hala O SERVIS olarak calisanlari dondurur; hepsi gidince
    ya da sure dolunca doner. Her turda surec listesi yeniden okunur: PID
    baska programa gectiyse 'gitti' sayilir (ve ona sinyal gitmez)."""
    basla = dunya.saat()
    while True:
        canli = {o.pid for o in ornekleri_bul(dunya, servis)}
        kalan = [pid for pid in pidler if pid in canli]
        if not kalan or dunya.saat() - basla >= sure_sn:
            return kalan
        dunya.uyu(YOKLAMA_SN)


def _durdur_bir(dunya, servis):
    """Servisin tum kopyalarini durdurur; True = artik calismiyor."""
    yaz = dunya.yaz
    ornekler = ornekleri_bul(dunya, servis)
    if not ornekler:
        _pid_sil(dunya, servis)
        yaz("• %s zaten kapali." % servis.baslik)
        return True
    hedef = [o.pid for o in ornekler]
    for pid in hedef:
        _sinyal_gonder(dunya, pid, signal.SIGTERM)
    kalan = _gitmesini_bekle(dunya, servis, hedef, dunya.term_bekleme_sn)
    if kalan:
        for pid in kalan:
            yaz("⚠️ %s (PID %d) %d saniyede kapanmadi — zorla kapatiyorum."
                % (servis.baslik, pid, dunya.term_bekleme_sn))
            _sinyal_gonder(dunya, pid, signal.SIGKILL)
        kalan = _gitmesini_bekle(dunya, servis, kalan, dunya.kill_bekleme_sn)
    if kalan:
        yaz("❌ %s KAPATILAMADI: PID %s hala calisiyor. Yeni kopya "
            "baslatilmayacak."
            % (servis.baslik, ", ".join(str(p) for p in kalan)))
        return False
    _pid_sil(dunya, servis)
    yaz("✅ %s durduruldu." % servis.baslik)
    return True


def durdur(dunya, secilen):
    iyi = True
    for servis in reversed(list(secilen)):
        if not _durdur_bir(dunya, servis):
            iyi = False
    return iyi


def yeniden(dunya, secilen, ayikla=False):
    """Durdur, sonra baslat. Eskisi kapatilamadiysa yenisi baslatilmaz."""
    secilen = list(secilen)
    # Hazirlik kontrolu HERHANGI bir sinyalden once: eksik anahtar/ayar
    # yuzunden yenisi baslatilamayacaksa calisan kopya da oldurulmez.
    hazir = {}
    for servis in secilen:
        sorunlar = servis.hazirlik(dunya)[0] if servis.hazirlik else []
        for sorun in sorunlar:
            dunya.yaz("❌ %s — %s yeniden baslatilmadi, acik olan kopyaya "
                      "dokunulmadi." % (sorun, servis.ad))
        hazir[servis.ad] = not sorunlar
    secilen = [s for s in secilen if hazir[s.ad]]
    durdu = {}
    for servis in reversed(secilen):
        for o in ornekleri_bul(dunya, servis):
            baska = _baska_kopya(dunya, servis, o.pid)
            if baska:
                dunya.yaz("• Not: %s simdiye kadar %s klasorunden "
                          "calisiyordu; yenisi buradan baslayacak: %s"
                          % (servis.baslik, baska, servis.dizin(dunya)))
        durdu[servis.ad] = _durdur_bir(dunya, servis)
    iyi = all(hazir.values()) and all(durdu.values())
    for servis in secilen:
        if not durdu[servis.ad]:
            dunya.yaz("❌ %s yeniden baslatilmadi (eskisi kapanmadi; cift "
                      "kopya olmasin)." % servis.baslik)
            continue
        if not _baslat_bir(dunya, servis, ayikla):
            iyi = False
    _ozet(dunya, iyi)
    return iyi


# --- kayit -----------------------------------------------------------------

def kayit(dunya, secilen, n=KAYIT_SATIR):
    anahtar = anahtar_bul(dunya.ortam, dunya.ev_dizini)
    for servis in secilen:
        yol = _kayit_yolu(dunya, servis)
        satirlar = _son_satirlar(yol, n)
        if satirlar is None:
            dunya.yaz("— %s: kayit yok (haaland ile hic baslatilmamis; elle "
                      "baslatildiysa ciktisi baslatildigi pencerededir)"
                      % servis.baslik)
            continue
        dunya.yaz("— %s — son %d satir (%s):" % (servis.baslik, n, yol))
        for satir in satirlar:
            dunya.yaz("    " + _maskele(satir, anahtar))


# --- komut satiri ----------------------------------------------------------

KULLANIM = """Haaland servisleri — kullanim:

  ./haaland baslat     iki servisi baslatir (calisana dokunmaz, ikinci kopya acmaz)
  ./haaland durdur     ikisini de durdurur
  ./haaland durum      hangisi calisiyor, ne zamandan beri, panel adresi
  ./haaland yeniden    durdurup yeniden baslatir
  ./haaland kayit      servislerin son kayit (log) satirlari
  ./haaland demo       sahte cihazli panel onizlemesi (http://127.0.0.1:8780,
                       on planda; Ctrl-C ile biter, gercek cihaza dokunmaz)

Tek servis icin sonuna adini yaz: ev, dinleyici
  ornek: ./haaland yeniden dinleyici

Secenekler:
  --ayikla   (baslat/yeniden) dinleyiciyi ayrintili izle (SES_AYIKLA=1) baslatir
  -n SAYI    (kayit) kac satir gosterilsin (varsayilan %d)""" % KAYIT_SATIR

KOMUTLAR = ("baslat", "durdur", "durum", "yeniden", "kayit")


class _Kullanim(Exception):
    def __init__(self, mesaj=None):
        super().__init__(mesaj)
        self.mesaj = mesaj


def _coz(argv, dunya):
    ayikla, n, duz = False, KAYIT_SATIR, []
    i = 0
    while i < len(argv):
        p = argv[i]
        if p in ("-h", "--help", "yardim"):
            raise _Kullanim()
        if p == "--ayikla":
            ayikla = True
        elif p == "-n":
            i += 1
            if i >= len(argv) or not argv[i].isdigit() or int(argv[i]) < 1:
                raise _Kullanim("-n'den sonra bir sayi gelmeli (ornek: -n 50)")
            n = int(argv[i])
        elif p.startswith("-"):
            raise _Kullanim("bilinmeyen secenek: %s" % p)
        else:
            duz.append(p)
        i += 1
    if not duz:
        raise _Kullanim("bir komut yazmalisin")
    komut, adlar = duz[0], duz[1:]
    if komut not in KOMUTLAR:
        raise _Kullanim("bilinmeyen komut: %s" % komut)
    bilinen = {s.ad: s for s in dunya.servisler}
    for ad in adlar:
        if ad not in bilinen:
            raise _Kullanim("bilinmeyen servis: %s (olanlar: %s)"
                            % (ad, ", ".join(bilinen)))
    # sira her zaman tablodaki (baslatma) sirasi
    secilen = [s for s in dunya.servisler if not adlar or s.ad in adlar]
    return komut, secilen, ayikla, n


def calis(argv, dunya):
    """Komutu kosar, cikis kodunu dondurur (0 iyi, 1 sorun, 2 kullanim)."""
    try:
        komut, secilen, ayikla, n = _coz(argv, dunya)
    except _Kullanim as hata:
        if hata.mesaj:
            dunya.yaz("Anlamadim: %s." % hata.mesaj)
            dunya.yaz("")
        dunya.yaz(KULLANIM)
        return 2 if hata.mesaj else 0
    try:
        if komut == "durum":
            durum(dunya)
            return 0
        if komut == "kayit":
            kayit(dunya, secilen, n)
            return 0
        dizin_hazirla(dunya.kok)
        with kilit(dunya.kok):
            if komut == "baslat":
                iyi = baslat(dunya, secilen, ayikla)
            elif komut == "durdur":
                iyi = durdur(dunya, secilen)
            else:
                iyi = yeniden(dunya, secilen, ayikla)
        return 0 if iyi else 1
    except SurecListesiHatasi as hata:
        dunya.yaz("❌ Calisan programlarin listesi okunamadi (%s) — guvenli "
                  "tarafta kalip hicbir seyi baslatmadim/durdurmadim." % hata)
        return 1
    except ServisHatasi as hata:
        dunya.yaz("❌ %s." % hata)
        return 1
    except OSError as hata:   # durum klasoru yazilamiyor, disk dolu...
        dunya.yaz("❌ Dosya/klasor hatasi: %s" % hata)
        return 1


# --- gercek dikisler (yalniz main() kullanir) ------------------------------

def _ps(alanlar):
    komut = ["ps", "-A", "-ww"]
    for alan in alanlar:
        komut += ["-o", alan + "="]
    try:
        sonuc = subprocess.run(komut, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=15,
                               env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.SubprocessError) as hata:
        raise SurecListesiHatasi("ps: %s" % type(hata).__name__)
    if sonuc.returncode != 0 or not sonuc.stdout.strip():
        raise SurecListesiHatasi("ps hata verdi")
    return sonuc.stdout.decode("utf-8", "replace").splitlines()


def _etime_sn(metin):
    """ps etime: [[gun-]saat:]dakika:saniye -> saniye."""
    try:
        gun = 0
        if "-" in metin:
            ham, metin = metin.split("-", 1)
            gun = int(ham)
        sn = 0
        for parca in metin.split(":"):
            sn = sn * 60 + int(parca)
        return gun * 86400 + sn
    except ValueError:
        return 0


def gercek_listele():
    """`ps` ile tum surecler. Yalniz pid/sure/ad/komut istenir — ortam
    degiskenleri (anahtar!) ASLA listelenmez (macOS'ta `ps -e/-E` yok)."""
    adlar = {}
    for satir in _ps(("pid", "stat", "ucomm")):
        p = satir.split(None, 2)
        if len(p) == 3 and p[0].isdigit():
            adlar[int(p[0])] = (p[1], p[2].strip())
    liste = []
    for satir in _ps(("pid", "etime", "command")):
        p = satir.split(None, 2)
        if len(p) < 3 or not p[0].isdigit():
            continue
        pid = int(p[0])
        bilgi = adlar.get(pid)
        if bilgi is None or bilgi[0].startswith("Z"):   # zombi = olu
            continue
        liste.append(Surec(pid, _etime_sn(p[1]), bilgi[1], p[2]))
    return liste


def gercek_cwd_bul(pid):
    """Surecin calisma dizini: Linux'ta /proc, macOS'ta lsof; yoksa None."""
    try:
        return os.readlink("/proc/%d/cwd" % pid)
    except OSError:
        pass
    try:
        sonuc = subprocess.run(
            ["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    for satir in sonuc.stdout.decode("utf-8", "replace").splitlines():
        if satir.startswith("n/"):
            return satir[1:]
    return None


def lsof_adresleri(cikti):
    """`lsof -Fn` ciktisindaki dinlenen adresler -> [(host, port)]."""
    adresler = []
    for satir in cikti.splitlines():
        if not satir.startswith("n"):
            continue
        host, ayrac, port = satir[1:].rpartition(":")
        if not ayrac or not port.isdigit():
            continue
        host = host.strip("[]")
        adresler.append(("0.0.0.0" if host == "*" else host, int(port)))
    return adresler


def _proc_host(onaltilik):
    """/proc/net/tcp{,6} adres alani (kucuk-endian 32 bitlik kelimeler)."""
    ham = b"".join(bytes.fromhex(onaltilik[i:i + 8])[::-1]
                   for i in range(0, len(onaltilik), 8))
    aile = socket.AF_INET if len(ham) == 4 else socket.AF_INET6
    return socket.inet_ntop(aile, ham)


def proc_tcp_adresleri(metin, inode_lar):
    """/proc/net/tcp{,6} metninden, verilen soket inode'larinin DINLEYEN
    (durum 0A) adresleri -> [(host, port)]."""
    adresler = []
    for satir in metin.splitlines()[1:]:
        p = satir.split()
        if len(p) < 10 or p[3] != "0A" or p[9] not in inode_lar:
            continue
        host, _, port = p[1].partition(":")
        try:
            adresler.append((_proc_host(host), int(port, 16)))
        except ValueError:
            continue
    return adresler


def gercek_dinlenen_adresler(pid):
    """Surecin dinledigi TCP adresleri [(host, port)]; bulunamazsa None ya
    da []. Linux'ta /proc (yalniz kendi sureclerimiz), yoksa lsof (macOS).
    Yalniz okur, hicbir yere baglanmaz."""
    try:
        fdler = os.listdir("/proc/%d/fd" % pid)
    except OSError:
        fdler = None
    if fdler is not None:
        inode_lar = set()
        for fd in fdler:
            try:
                hedef = os.readlink("/proc/%d/fd/%s" % (pid, fd))
            except OSError:
                continue
            if hedef.startswith("socket:["):
                inode_lar.add(hedef[len("socket:["):-1])
        adresler = []
        for ad in ("tcp", "tcp6"):
            try:
                with open("/proc/%d/net/%s" % (pid, ad)) as f:
                    adresler += proc_tcp_adresleri(f.read(), inode_lar)
            except OSError:
                pass
        return adresler
    try:
        sonuc = subprocess.run(
            ["lsof", "-a", "-p", str(pid), "-iTCP", "-sTCP:LISTEN", "-nP",
             "-Fn"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return lsof_adresleri(sonuc.stdout.decode("utf-8", "replace"))


def gercek_calistir(argv, dizin, ortam, kayit_yolu):
    """Servisi terminalden KOPUK baslatir (kendi oturumu: pencere kapansa
    da yasar); ciktisi kayit dosyasina eklenir."""
    fd = os.open(kayit_yolu, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        return subprocess.Popen(argv, cwd=dizin, env=ortam,
                                stdin=subprocess.DEVNULL, stdout=fd,
                                stderr=subprocess.STDOUT,
                                start_new_session=True, close_fds=True)
    finally:
        os.close(fd)


def gercek_port_dolu(port):
    """Bu makinede o portu dinleyen var mi? (yalniz 127.0.0.1'e bakar)"""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def gercek_port_sahibi(port):
    """Portu tutan program ("PID 123 (ad)"); bulunamazsa None. lsof
    yoksa da calisir — yalniz bilgi amacli."""
    try:
        sonuc = subprocess.run(
            ["lsof", "-nP", "-iTCP:%d" % port, "-sTCP:LISTEN", "-Fpc"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    pid = ad = None
    for satir in sonuc.stdout.decode("utf-8", "replace").splitlines():
        if satir.startswith("p") and pid is None:
            pid = satir[1:]
        elif satir.startswith("c") and ad is None:
            ad = satir[1:]
    if not pid:
        return None
    return "PID %s (%s)" % (pid, ad) if ad else "PID %s" % pid


def gercek_lan_adresi():
    """Bu makinenin ev agindaki IP'si (ev/sunucu.py lan_adresi ile ayni
    yontem): UDP soketinde connect() paket GONDERMEZ, yalniz cekirdege
    'hangi arayuzden cikardim' diye sordurur; 192.0.2.1 hic aranmaz."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        adres = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if adres.startswith(("127.", "0.")) else adres


def python_bul(depo, calisan):
    """Servislerin yorumlayicisi: kodun yanindaki yazilim/.venv; worktree'de
    (.venv'siz) ana kopyanin .venv'i; o da yoksa calisan yorumlayici.
    Yol cozulmez (resolve yok): sembolik bagi izlemek venv'i kaybettirir."""
    adaylar = [Path(depo)]
    try:
        # worktree'de .git bir dosyadir: "gitdir: <ana>/.git/worktrees/<ad>"
        eslesme = re.match(r"gitdir:\s*(.+)",
                           (Path(depo) / ".git").read_text())
        git_dizini = Path(eslesme.group(1).strip()) if eslesme else None
        if git_dizini is not None and git_dizini.parent.name == "worktrees":
            adaylar.append(git_dizini.parent.parent.parent)
    except OSError:
        pass
    for kok in adaylar:
        aday = kok / "yazilim" / ".venv" / "bin" / "python"
        if aday.exists():
            return str(aday)
    return calisan


def _yaz(*parcalar):
    metin = " ".join(str(p) for p in parcalar)
    try:
        try:
            print(metin, flush=True)
        except UnicodeEncodeError:   # UTF-8 olmayan terminal (ssh, LANG=C)
            print(metin.encode("ascii", "replace").decode("ascii"),
                  flush=True)
    except BrokenPipeError:
        # Cikti `| head` gibi kapanan bir boruya gidiyordu. Is yarida
        # kalmasin (ornegin durdurma ortasinda): sessizce devam et.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def gercek_dunya():
    ev_dizini = Path(os.path.expanduser("~"))
    depo = Path(__file__).resolve().parent.parent.parent
    return Dunya(
        listele=gercek_listele, cwd_bul=gercek_cwd_bul,
        dinlenen_adresler=gercek_dinlenen_adresler, sinyal=os.kill,
        calistir=gercek_calistir, saat=time.time, uyu=time.sleep,
        port_dolu=gercek_port_dolu, port_sahibi=gercek_port_sahibi,
        lan_adresi=gercek_lan_adresi,
        kok=durum_dizini(os.environ, ev_dizini), ortam=dict(os.environ),
        ev_dizini=ev_dizini, depo=depo,
        python=python_bul(depo, sys.executable),
        cihaz_json=prova.CIHAZ_JSON,
        servisler=varsayilan_servisler(), yaz=_yaz)


def demo_komutu(argv, depo, python):
    """`demo [secenekler]` -> (argv, calisma dizini); demo degilse None.
    Onizleme depo kokunden calisir (`ev` paketi oradan ice aktarilir)."""
    if not argv or argv[0] != "demo":
        return None
    return [python, "-m", "ev.panel_demo"] + list(argv[1:]), str(depo)


def main():
    depo = Path(__file__).resolve().parent.parent.parent
    demo = demo_komutu(sys.argv[1:], depo, python_bul(depo, sys.executable))
    if demo is not None:
        argv, dizin = demo
        os.chdir(dizin)
        return os.execv(argv[0], argv)   # donmez (yalniz testte doner)
    # Linux'ta servisler systemd birimi olarak kuruluysa (kurulum/kur.sh)
    # ayni komutlar systemd'ye yonlenir; macOS'ta bu dal hic secilmez.
    from arac import servis_systemd
    if servis_systemd.kip(os.environ, sys.platform):
        return servis_systemd.main(sys.argv[1:])
    try:
        return calis(sys.argv[1:], gercek_dunya())
    except KeyboardInterrupt:
        # Baslatilmis servisler kendi oturumlarinda: Ctrl-C onlari etkilemez.
        _yaz("\nYarida kesildi — son durum icin: ./haaland durum")
        return 130


if __name__ == "__main__":
    sys.exit(main())
