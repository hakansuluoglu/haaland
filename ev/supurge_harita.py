"""Robot supurgenin KENDI haritasi: panelin cizdigi kucuk bicim.

Sunucu (ev/sunucu.py, GET /harita/<kimlik>[/canli|/teshis]) bu modulu
kullanir; cozucu ev/suruculer/dreame_harita.py'de.

Kim gorur: yonetici, izinli, ev_halki.
Misafir bilinmeyen yolla ayni 404'u alir; tani yalniz yonetici.

Ne zaman buluta gidilir: YALNIZ biri bakarken (panel yapragi acikken).
- Duragan kisim (odalar, duvarlar): kayitli harita (6.8 dosyasi). 6.8'e
  en sik STATIK_TAZELE_SN'de bir bakilir; dosya yalniz adi / md5'i
  degisince indirilir. ETag cizimin ozetinden.
- Canli kisim (robot, iz, gorevdeki odalar, m2): eylem 6.1 (I-kare). Robot
  istasyonda / bostayken HIC istenmez; calisirken en sik CANLI_OMUR_SN'de
  bir (sayfa 5 sn'de bir sorar).
- Hata (oturum dusmus, bulut / ag yok, cozulemedi) olursa HATA_BEKLE_SN
  boyunca yeniden denenmez; son iyi harita "eski" diye, yaşıyla verilir.

Giris BASLATILMAZ: yalniz kayitli oturum ve olagan yenilemesi (surucunun
_oturum'u). Oturum dustuyse "eski" / "yok" doner, kullanici araci calistirir.

Disk: son iyi cizim (+ donusum) durum dizinine (XDG_STATE_HOME/haaland,
kurulum/kur.sh kurulumunda /var/lib/haaland/.local/state/haaland) 0600
yazilir, depoya degil.
Ham harita, dosya adi, indirme adresi yazilmaz; hicbir sey gunluge yazilmaz.
"""
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from ev.suruculer import dreame_harita, dreamehome, miio

STATIK_TAZELE_SN = 600
CANLI_OMUR_SN = 4
HATA_BEKLE_SN = 30
DOSYA_SURUMU = 1
# robot istasyonda / bostayken canli kare istenmez
CANLI_HALLER = ("calisiyor", "duraklatildi", "donuyor", "hata", "yarim")
DURUM_DIZINI = None     # None: XDG_STATE_HOME/haaland; testler / demo verir

_SERVISLER = {}
_KILIT = threading.Lock()


def durum_dizini():
    """zamanlayici.durum_dosyasi ile ayni kural: HAALAND_DURUM_DIZINI >
    XDG_STATE_HOME/haaland > ~/.local/state/haaland."""
    if DURUM_DIZINI is not None:
        return Path(DURUM_DIZINI)
    if os.environ.get("HAALAND_DURUM_DIZINI"):
        return Path(os.environ["HAALAND_DURUM_DIZINI"])
    taban = os.environ.get("XDG_STATE_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "state")
    return Path(taban) / "haaland"


def destekler(nesne):
    """Bu surucunun haritasi var mi (yalniz bulut + dokumu olan model)."""
    return bool(getattr(nesne, "_HARITA_VAR", False)
                and getattr(nesne, "_gelismis", False))


def servis(kimlik, nesne):
    with _KILIT:
        s = _SERVISLER.get(kimlik)
        if s is None or s.nesne is not nesne:
            s = _SERVISLER[kimlik] = HaritaServisi(kimlik, nesne)
        return s


def unut():
    with _KILIT:
        _SERVISLER.clear()


def _mesaj(hata):
    """Istisna -> panelde gorunecek kisa Turkce cumle (ayrinti tanida)."""
    if isinstance(hata, dreamehome.OturumDustu):
        return "Dreame oturumu düşmüş; yeniden giriş gerekiyor"
    if isinstance(hata, (dreamehome.Ulasilamadi, dreamehome.CihazCevrimdisi,
                         miio.MiioHatasi)):
        return "Dreame'e ulaşılamadı"
    if isinstance(hata, dreame_harita.HaritaHatasi):
        return "harita çözülemedi"
    if isinstance(hata, NotImplementedError):
        return "bu süpürgenin haritası yok"
    return "Dreame haritayı vermedi"


_BEKLENEN = (dreamehome.BulutHatasi, miio.MiioHatasi,
             dreame_harita.HaritaHatasi, NotImplementedError, ValueError,
             OSError)


class HaritaServisi:
    def __init__(self, kimlik, nesne, saat=time.monotonic, duvar=time.time):
        self.kimlik, self.nesne = kimlik, nesne
        self._saat, self._duvar = saat, duvar
        self._kilit = threading.Lock()      # tek seferde tek bulut istegi
        self._kayit = None      # {"cizim", "ic", "etag", "an", "kaynak"}
        self._yuklendi = False
        self._taze = False
        self._kontrol = None    # son basarili 6.8 bakisi (monotonic)
        self._hata = None       # (monotonic, mesaj) duragan
        self._canli = None      # (monotonic, yanit)
        self._canli_hata = None
        self._son_acik = {}     # kaynak -> acilmis bayt (YALNIZ bellek)
        self._son_hata = {}     # kaynak -> istisna metni (tani)

    # --- disk ---

    def _dosya(self):
        ad = re.sub(r"[^A-Za-z0-9_-]", "_", str(self.kimlik))[:40]
        return durum_dizini() / ("dreame_harita_%s.json" % ad)

    def _diskten_yukle(self):
        if self._yuklendi:
            return
        self._yuklendi = True
        try:
            veri = json.loads(self._dosya().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if (isinstance(veri, dict) and veri.get("surum") == DOSYA_SURUMU
                and isinstance(veri.get("cizim"), dict)
                and isinstance(veri.get("ic"), dict)):
            self._kayit = {k: veri.get(k) for k in
                           ("cizim", "ic", "etag", "an", "kaynak")}
            self._odalari_bildir()

    def _diske_yaz(self):
        dizin = durum_dizini()
        hedef = self._dosya()
        gecici = hedef.with_name(hedef.name + ".%d.tmp" % os.getpid())
        try:
            dizin.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                         0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(dict(self._kayit, surum=DOSYA_SURUMU), f,
                          ensure_ascii=False, separators=(",", ":"))
            os.replace(gecici, hedef)
        except OSError:
            # yazilamadi: bellekteki harita yine gecerli
            try:
                os.unlink(gecici)
            except OSError:
                pass

    def _odalari_bildir(self):
        """Oda numarasiyla temizlik (panel haritasi) icin robotun odalari."""
        try:
            self.nesne._harita_odalari = [
                (o["ad"], o["no"]) for o in self._kayit["cizim"]["odalar"]]
        except (KeyError, TypeError):
            pass

    # --- duragan kisim ---

    def statik(self, bulut=True):
        """-> {"durum": "tamam" | "eski" | "yok", "mesaj", "an", "etag",
        "cizim"}. bulut=False: buluta hic gidilmez (ev disi)."""
        with self._kilit:
            self._diskten_yukle()
            simdi = self._saat()
            if not bulut:
                return self._yanit(self._taze and "tamam",
                                   None if self._taze else
                                   "ev ağı dışından harita yenilenmez")
            if (self._kayit and self._taze and self._kontrol is not None
                    and simdi - self._kontrol < STATIK_TAZELE_SN):
                return self._yanit("tamam")
            if self._hata and simdi - self._hata[0] < HATA_BEKLE_SN:
                return self._yanit(None, self._hata[1])
            try:
                self._tazele(simdi)
            except _BEKLENEN as hata:
                self._son_hata["kayitli"] = str(hata)[:200]
                self._hata = (simdi, _mesaj(hata))
                self._taze = False
                return self._yanit(None, self._hata[1])
            self._hata = None
            return self._yanit("tamam")

    def _yanit(self, durum, mesaj=None):
        if not self._kayit:
            return {"durum": "yok", "mesaj": mesaj or "harita yok",
                    "an": None, "etag": None, "cizim": None}
        return {"durum": durum or "eski", "mesaj": mesaj,
                "an": self._kayit.get("an"), "etag": self._kayit.get("etag"),
                "cizim": self._kayit["cizim"]}

    def _tazele(self, simdi):
        ad, anahtar, md5 = self.nesne._harita_kaydi()
        kaynak = hashlib.sha256(
            ("%s|%s" % (ad, md5)).encode("utf-8")).hexdigest()[:16]
        if self._kayit and md5 and self._kayit.get("kaynak") == kaynak:
            self._kontrol, self._taze = simdi, True
            self._kayit["an"] = int(self._duvar())
            self._diske_yaz()
            return
        iv = self.nesne._harita_iv()
        secilen = dreame_harita.guncel_kayit(self.nesne._dosya_metni(ad))
        if "rismobj" in secilen:
            # harita yuku ayri dosyada (bkz. ev/arac/dreame_odalar.py)
            ad2, _, anahtar2 = secilen["rismobj"].partition(",")
            acik = dreame_harita.yuk_ac(self.nesne._dosya_metni(ad2), iv,
                                        anahtar2 or None)
        else:
            acik = dreame_harita.yuk_ac(
                secilen["map"], iv,
                anahtar if secilen.get("sarmasiz") else None)
        self._son_acik["kayitli"] = acik
        self._son_hata.pop("kayitli", None)
        ciz, ic = dreame_harita.cizim(dreame_harita.cerceve(acik))
        etag = hashlib.sha256(json.dumps(
            ciz, sort_keys=True, ensure_ascii=False).encode(
                "utf-8")).hexdigest()[:20]
        self._kayit = {"cizim": ciz, "ic": ic, "etag": etag,
                       "an": int(self._duvar()), "kaynak": kaynak}
        self._kontrol, self._taze = simdi, True
        self._canli = None
        self._odalari_bildir()
        self._diske_yaz()

    # --- canli kisim ---

    def canli(self, hal, zorla=False):
        """-> {"durum": "tamam" | "bosta" | "eski" | "yok", "mesaj", "an",
        "etag" (duragan kismin), "canli": {...} | None}. `hal` durum()'un
        "hal"i; zorla (yalniz tani) istasyondayken de ister."""
        with self._kilit:
            self._diskten_yukle()
            if not self._kayit:
                return {"durum": "yok", "mesaj": "harita yok", "an": None,
                        "etag": None, "canli": None}
            etag = self._kayit.get("etag")
            if hal not in CANLI_HALLER and not zorla:
                return {"durum": "bosta", "mesaj": None, "an": None,
                        "etag": etag, "canli": None}
            simdi = self._saat()
            if (self._canli and simdi - self._canli[0] < CANLI_OMUR_SN
                    and self._canli[1]["etag"] == etag):
                return self._canli[1]
            if self._canli_hata and simdi - self._canli_hata[0] < \
                    HATA_BEKLE_SN:
                return self._canli_eski(self._canli_hata[1])
            try:
                acik = self._canli_al()
                veri = dreame_harita.canli(dreame_harita.cerceve(acik),
                                           self._kayit["ic"])
            except _BEKLENEN as hata:
                self._son_hata["canli"] = str(hata)[:200]
                self._canli_hata = (simdi, _mesaj(hata))
                return self._canli_eski(self._canli_hata[1])
            self._canli_hata = None
            self._son_hata.pop("canli", None)
            yanit = {"durum": "tamam", "mesaj": None,
                     "an": int(self._duvar()), "etag": etag, "canli": veri}
            self._canli = (simdi, yanit)
            return yanit

    def _canli_eski(self, mesaj):
        onceki = self._canli[1] if self._canli else None
        return {"durum": "eski", "mesaj": mesaj,
                "an": onceki["an"] if onceki else None,
                "etag": self._kayit.get("etag"),
                "canli": onceki["canli"] if onceki else None}

    def _canli_al(self):
        """6.1 "out" -> acilmis bayt (T _request_i_map: piid 1 ham harita,
        3 dosya adi, 13 eski bicim "0,ham" / "1,ad[,anahtar]")."""
        out = self.nesne._harita_cercevesi_iste()
        degerler = {p.get("piid"): p.get("value") for p in out
                    if isinstance(p, dict)}
        ham, ad = degerler.get(1), degerler.get(3)
        eski = degerler.get(13)
        if not ham and not ad and isinstance(eski, str) and eski:
            tur, _, geri = eski.partition(",")
            if tur == "0":
                ham = geri
            else:
                ad = geri
        iv = self.nesne._harita_iv()
        if isinstance(ham, str) and ham:
            acik = dreame_harita.yuk_ac(ham, iv)
        elif isinstance(ad, str) and ad:
            ad, _, anahtar = ad.partition(",")
            acik = dreame_harita.yuk_ac(self.nesne._dosya_metni(ad), iv,
                                        anahtar or None)
        else:
            raise dreame_harita.HaritaHatasi(
                "süpürge canlı harita göndermedi (6.1 çıktısı boş)")
        self._son_acik["canli"] = acik
        return acik

    # --- tani (yalniz yonetici) ---

    def teshis(self, canli_iste=False, bulut=True):
        """Sayimlar ve alan adlari; ham harita / piksel / JSON degeri yok.
        canli_iste: robot istasyondayken de bir canli kare istenir."""
        self.statik(bulut=bulut)
        if canli_iste:
            self.canli(None, zorla=True)
        with self._kilit:
            t = {"harita_var": self._kayit is not None, "taze": self._taze,
                 "an": self._kayit.get("an") if self._kayit else None,
                 "bicim": (self._kayit["cizim"].get("bicim")
                           if self._kayit else None),
                 "oda_sayisi": (len(self._kayit["cizim"].get("odalar") or ())
                                if self._kayit else 0),
                 "dosya": self._dosya().name,
                 "hata": self._hata[1] if self._hata else None,
                 "canli_hata": (self._canli_hata[1] if self._canli_hata
                                else None)}
            for kaynak in ("kayitli", "canli"):
                t[kaynak] = dreame_harita.teshis(
                    self._son_acik.get(kaynak), kaynak,
                    self._son_hata.get(kaynak))
            return t
