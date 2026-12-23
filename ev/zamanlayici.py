"""Zamanli rutinler: gun batimi / gun dogumu / saat gelince rutini kosturur.

rutinler.json'da "zaman" alani olan rutinler (bicim: ev/rutin.py basligi)
tek bir arka plan is parcaciginda izlenir. Gun batimi/dogumu internetsiz
hesaplanir (ev/gunes.py). Rutin, panelin POST /rutin/<ad> ile kosturdugu
AYNI islevle kosar (sunucu._rutin_calistir) — sonuc, kosul, sir ayiklama
ayni.

Kurallar (testi: tests/test_zamanlayici.py):

  Gunde bir   Her rutin, programdaki gun basina EN COK bir kez atesler.
              "Gun" = planlanan anin ait oldugu yerel takvim gunu (01:30
              rutini o gecenin sabahina aittir). Ateslenen gunler durum
              dosyasina rutin KOSMADAN ONCE yazilir: yeniden baslatma ya da
              rutinin ortasinda olen surec ayni gunu yeniden atesleyemez.
  Telafi      Sunucu makinesi o an uyuyorsa / servis kapaliysa, uyaninca
              gec de olsa atesler — ama yalniz planlanan andan sonraki
              `gec_kalma_dk` icinde (varsayilan 240; 0 = yalniz zamaninda,
              HOSGORU_SN'ye kadar). Pencere kapandiysa o gun atlanir
              ("kacirildi" diye yazilir). Her tikte dunun, bugunun ve
              yarinin programi yeniden degerlendirilir; uyku suresi
              sleep()'ten degil duvar saatinden anlasilir.
  Saat oyunu  Karar duvar saatine + ateslenen gunler listesine bakar:
              saat geri alinirsa ateslenmis gun yeniden ateslenmez, en eski
              kayittan onceki gunler de ateslenmez; saat gunlerce ileri
              atlarsa aradaki gunler icin degil yalniz varilan gun icin (en
              cok bir kez) atesler. Sistem saat dilimi onemsizdir: yerel gun
              EV_SAAT_DILIMI ile hesaplanir.
  Yeni rutin  Servis CALISIRKEN eklenen ya da zamani degisen rutin, o andan
              ONCEKI anlari telafi etmez (09:30'da eklenen "08:00" rutini
              hemen kosmaz). Servis acilirken dosyada buldugu rutinler icin
              telafi gecerlidir.
  Hatalar     Tek cihazin hatasi rutini durdurmaz, patlayan rutin donguyu
              oldurmez. Adimi olmayan cihazlar (uyanir uyanmaz ag hazir
              olmayabilir) YENIDEN_DENEME_SN araliklariyla, yalniz o
              cihazlarin adimlariyla yeniden denenir. Kosul yeniden
              sorulur; tek istisna: "kapaliysa" kosulu saglanip komutu yarim
              kalan cihaz (ilk komut onu yakmis olabilir) kosulsuz denenir.
  Mod         Aktif bir mod varken ("film modu"; ev/mod.py, `mod=`)
              zamanli rutin ATESLEMEZ, gunu de yazmaz: mod bitince pencere
              icindeyse atesler. "modda_da_kos": true olan rutin mod
              aktifken de atesler. Bekleyen yeniden denemeler de mod bitene
              dek bekler. Modun suresi ve dongusu bu tikle isler.
  Izin        `ates_edilsin_mi(ad, rutin)` False derse o tikte ateslemez,
              gunu de yazmaz: pencere icinde True olursa atesler. Servis
              buraya ev agi denetimini takar (sunucu.calistir): ev aginda
              oldugu dogrulanmadan zamanli rutin ateslemez.

Durum dosyasi: ~/.local/state/haaland/zamanlayici.json (baslatici ile ayni
kural: HAALAND_DURUM_DIZINI > XDG_STATE_HOME > ~/.local/state). Zamanli
rutin yoksa diske hic dokunulmaz.

Ortam: EV_ZAMANLAYICI=0 kapatir; EV_KONUM, EV_SAAT_DILIMI (ev/gunes.py).
"""
import datetime as dt
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from ev import gunes, rutin as rutin_

TIK_SN = 30                 # en gec bu kadar sonra yeniden bakilir
ILK_BEKLEME_SN = 2.0        # is parcacigi ilk tikten once bekler: acilir
#                             acilmaz kapanan servis hicbir sey ateslemez
EN_AZ_UYKU_SN = 1
HOSGORU_SN = 120            # "zamaninda" sayilan gecikme (gec_kalma_dk = 0)
BOSLUK_ESIGI_SN = 60        # duvar saati ile tekduze saat bu kadar ayrisirsa
#                             uyku / saat atlamasi sayilir (yalniz kayit icin)
YENIDEN_DENEME_SN = (60, 300)   # olmayan cihazlar icin, onceki denemeden sonra
GECMIS = 10                 # rutin basina saklanan ateslenmis gun sayisi
SONRAKI_UFUK_GUN = 8        # `sonraki` kac gun ileriye bakar
DOSYA_ADI = "zamanlayici.json"

_UTC = dt.timezone.utc
_GUN = dt.timedelta(days=1)


def _stderr(satir):
    print(satir, file=sys.stderr, flush=True)


def acik(ortam=os.environ):
    """EV_ZAMANLAYICI=0: zamanli rutinler kosmaz (elle/sesle calisir)."""
    return (ortam.get("EV_ZAMANLAYICI") or "1").strip().lower() not in (
        "0", "hayir", "kapali", "false", "off")


def durum_dosyasi(ortam=os.environ, ev_dizini=None):
    """Durum dosyasinin yolu — yazilim/arac/servis.py durum_dizini ile ayni
    kural (kullaniciya ozel, depo disinda)."""
    ozel = ortam.get("HAALAND_DURUM_DIZINI")
    if ozel:
        return Path(ozel) / DOSYA_ADI
    xdg = ortam.get("XDG_STATE_HOME")
    taban = Path(xdg) if xdg else (Path(ev_dizini) if ev_dizini
                                   else Path.home()) / ".local" / "state"
    return taban / "haaland" / DOSYA_ADI


def planlanan(zaman, tarih, konum, dilim):
    """Denetlenmis `zaman`in `tarih` (yerel gun) icin ani -> dilimli
    datetime | None (o gun `gunler`de yok / kutupta gunes olayi yok)."""
    gunler = zaman.get("gunler")
    if gunler and rutin_.GUNLER[tarih.weekday()] not in gunler:
        return None
    if zaman["tur"] == "saat":
        saat, dakika = zaman["saat"].split(":")
        yerel = dt.datetime(tarih.year, tarih.month, tarih.day, int(saat),
                            int(dakika), tzinfo=dilim)
        # UTC'den gecirilir: yaz saatine gecis gecesi var olmayan saat
        # (02:30) bir sonraki gecerli ana, iki kez yasanan saat ilkine duser.
        return yerel.astimezone(_UTC).astimezone(dilim)
    olay = gunes.hesapla(tarih, konum, dilim)[
        "batis" if zaman["tur"] == "gun_batimi" else "dogus"]
    if olay is None:
        return None
    return (olay.astimezone(_UTC) + dt.timedelta(
        minutes=zaman.get("kayma_dk", 0))).astimezone(dilim)


def pencere_sn(zaman):
    """Planlanan andan sonra ne kadar sure ateslenebilir."""
    return max(rutin_.gec_kalma_dk(zaman) * 60, HOSGORU_SN)


def _imza(zaman):
    """Programi belirleyen alanlar; degisirse rutin 'yeni' sayilir."""
    return json.dumps([zaman.get(alan) for alan in
                       ("tur", "kayma_dk", "saat", "gunler")])


def _gun_mu(metin):
    try:
        return (isinstance(metin, str) and len(metin) == 10
                and dt.date.fromisoformat(metin).isoformat() == metin)
    except ValueError:
        return False


def _sayi(deger):
    return isinstance(deger, (int, float)) and not isinstance(deger, bool)


def _temiz_kayit(ham):
    """Durum dosyasindan okunan tek rutin kaydi -> bilinen bicim."""
    ham = ham if isinstance(ham, dict) else {}
    atesler = ham.get("atesler")
    atesler = sorted({g for g in atesler if _gun_mu(g)}) if isinstance(
        atesler, list) else []
    return {"imza": ham.get("imza") if isinstance(ham.get("imza"), str)
            else None,
            "gorulme": ham.get("gorulme") if _sayi(ham.get("gorulme"))
            else None,
            "atesler": atesler[-GECMIS:],
            "son": ham.get("son") if isinstance(ham.get("son"), dict)
            else None}


def _bos_kayit():
    return {"imza": None, "gorulme": None, "atesler": [], "son": None}


def atomik_yaz(yol, veri):
    """JSON'u atomik yazar (gecici dosya + yerine tasima); klasor 0700,
    dosya 0600. Yazilamazsa OSError (gecici dosya birakilmaz)."""
    gecici = yol.with_name(yol.name + ".yeni")
    try:
        os.makedirs(str(yol.parent), mode=0o700, exist_ok=True)
        tutamak = os.open(str(gecici),
                          os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(tutamak, "w", encoding="utf-8") as f:
            f.write(json.dumps(veri, ensure_ascii=False, indent=2) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(gecici), str(yol))
    except OSError:
        try:
            gecici.unlink()
        except OSError:
            pass
        raise


def _engelli(atesler, gun):
    """Bu gun icin atesleme yasak mi: zaten ateslendi ya da saklanan en
    eski kayittan da eski (saat geri alinmis)."""
    return bool(atesler) and (gun in atesler or gun < atesler[0])


class Zamanlayici:
    """rutinler_al()       -> guncel rutin sozlugu (her tikte sorulur; panel
                              rutin duzenleyince sozluk degisir)
    calistir(ad, rutin)    -> {"ozet", "adimlar": [{"cihaz", "ad", "eylem",
                              "tamam", "hata"}]} — sunucu._rutin_calistir
    durum_dosyasi          Path | None (None: ortamdan, ilk gerektiginde)
    konum, dilim           (enlem, boylam), tzinfo; verilmezse Istanbul
    saat / sayac / uyu     duvar saati (epoch sn), tekduze saat, uyuyucu —
                           testler sahtesini verir
    ates_edilsin_mi(ad, rutin) -> bool; vakti gelen rutin icin sorulur
    mod                    ev.mod.ModTakibi | None: tik(rutinler) -> kalan sn,
                           aktif() -> mod adi | None, ozet(rutinler)
    gunluk(satir)          kayit satiri (varsayilan stderr)
    """

    def __init__(self, rutinler_al, calistir, durum_dosyasi=None, konum=None,
                 dilim=None, saat=time.time, sayac=time.monotonic, uyu=None,
                 ates_edilsin_mi=None, gunluk=None, mod=None):
        self._rutinler_al = rutinler_al
        self._calistir = calistir
        self._dosya = Path(durum_dosyasi) if durum_dosyasi else None
        self.konum = konum if konum is not None else gunes.VARSAYILAN_KONUM
        self.dilim = dilim if dilim is not None else gunes.dilim_oku({})
        self._saat, self._sayac = saat, sayac
        self._dur = threading.Event()
        self._uyu = uyu or self._dur.wait
        self._izin = ates_edilsin_mi
        self._mod = mod
        self._gunluk = gunluk or _stderr
        self._kilit = threading.RLock()     # _kayit + durum dosyasi
        self._kayit = None                  # {ad: kayit}; None = okunmadi
        self._kirli = False
        self._ilk_tik = True
        self._basladi = None                # ilk tikin duvar saati
        self._onceki = None                 # (duvar, tekduze) — onceki tik
        self._bekleyen = {}                 # ad -> yeniden deneme
        self._yazilan = {}                  # bir kez yazilan satirlar
        self._yakin = None                  # bir sonraki ise kalan sn
        self._parcacik = None

    # --- kayit satirlari ---

    def _yaz(self, satir):
        try:
            self._gunluk("zamanlayici: " + satir)
        except Exception:
            pass

    def _bir_kez(self, anahtar, satir):
        """Ayni anahtar + ayni satir ust uste yazilmaz (her tikte tekrar
        eden durumlar: izin yok, dosya yazilamiyor ...)."""
        if self._yazilan.get(anahtar) != satir:
            if len(self._yazilan) > 500:
                self._yazilan.clear()
            self._yazilan[anahtar] = satir
            self._yaz(satir)

    def _saat_yazisi(self, epoch):
        return dt.datetime.fromtimestamp(epoch, self.dilim).strftime("%H:%M")

    # --- durum dosyasi ---

    def _yol(self):
        if self._dosya is None:
            self._dosya = durum_dosyasi()
        return self._dosya

    def _oku(self):
        """Dosyadaki kayitlar -> {ad: kayit}; yoksa / bozuksa bos."""
        try:
            ham = json.loads(self._yol().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as hata:
            self._bir_kez("oku", "durum dosyasi okunamadi, bos sayildi (%s)"
                          % type(hata).__name__)
            return {}
        rutinler = ham.get("rutinler") if isinstance(ham, dict) else None
        if not isinstance(rutinler, dict):
            self._bir_kez("oku", "durum dosyasi okunamadi, bos sayildi "
                                 "(bicim)")
            return {}
        return {ad: _temiz_kayit(k) for ad, k in rutinler.items()
                if isinstance(ad, str)}

    def _yukle(self):
        if self._kayit is None:
            self._kayit = self._oku()

    def _kaydet(self):
        """Atomik yazar (gecici dosya + yerine tasima). Yazilamazsa bellekteki
        kayit yine korur; bir sonraki tikte yeniden denenir."""
        yol = self._yol()
        veri = {"surum": 1, "rutinler": {
            ad: {alan: deger for alan, deger in k.items()
                 if deger not in (None, [])}
            for ad, k in sorted((self._kayit or {}).items())
            if k["atesler"] or k["gorulme"] is not None}}
        try:
            atomik_yaz(yol, veri)
        except OSError as hata:
            self._bir_kez("yaz", "durum dosyasi yazilamadi (%s); yeniden "
                                 "baslatmada ayni gun tekrar atesleyebilir"
                          % type(hata).__name__)
            return False
        self._yazilan.pop("yaz", None)
        self._kirli = False
        return True

    # --- program ---

    def _zaman(self, ad, r):
        zaman, neden = rutin_.zaman_al(r)
        if neden:
            self._bir_kez(("zaman", ad), "%s: zaman alani gecersiz, rutin "
                          "zamansiz sayildi (%s)" % (ad, neden))
        return zaman

    def _bak(self, ad, zaman, simdi):
        """Rutinin kaydi, DEGISTIRMEDEN -> (atesler, gorulme, yeni mi).
        gorulme: bundan onceki anlar telafi edilmez (None = sinir yok)."""
        k = (self._kayit or {}).get(ad)
        if k is None or k["imza"] != _imza(zaman):
            # Yeni ya da zamani degismis. Servis acilirken (ilk tik) dosyada
            # bulunan rutin telafi edilir; calisirken gelen edilmez.
            return (k["atesler"] if k else [],
                    None if self._ilk_tik else simdi, True)
        gorulme = k["gorulme"]
        if gorulme is not None and gorulme > simdi:
            gorulme = simdi         # saat geri alinmis: gelecege kilitlenme
        return k["atesler"], gorulme, False

    def _gor(self, ad, zaman, simdi):
        atesler, gorulme, yeni = self._bak(ad, zaman, simdi)
        k = self._kayit.setdefault(ad, _bos_kayit())
        if yeni or gorulme != k["gorulme"]:
            k["imza"], k["gorulme"] = _imza(zaman), gorulme
            self._kirli = self._kirli or gorulme is not None or bool(atesler)
        return k

    def _gun(self, epoch):
        return dt.datetime.fromtimestamp(epoch, self.dilim).date()

    def _an(self, zaman, tarih):
        o = planlanan(zaman, tarih, self.konum, self.dilim)
        return None if o is None else o.timestamp()

    def sonraki(self, ad, rutin):
        """Rutinin bir sonraki ateslemesi (epoch sn) ya da None: zamani yok /
        gecersiz, ya da onumuzdeki SONRAKI_UFUK_GUN gunde atesleme yok.
        Telafi penceresindeki ateslenmemis an (birazdan atesleyecek) gecmis
        bir deger olarak doner. Hic istisna firlatmaz."""
        try:
            zaman, _ = rutin_.zaman_al(rutin)
            if zaman is None:
                return None
            simdi = self._saat()
            with self._kilit:
                self._yukle()
                atesler, gorulme, _ = self._bak(ad, zaman, simdi)
                atesler = list(atesler)
            bugun, pencere = self._gun(simdi), pencere_sn(zaman)
            for fark in range(-1, SONRAKI_UFUK_GUN + 1):
                tarih = bugun + fark * _GUN
                if _engelli(atesler, tarih.isoformat()):
                    continue
                t = self._an(zaman, tarih)
                if t is None or (gorulme is not None and t < gorulme):
                    continue
                if t > simdi or simdi - t <= pencere:
                    return t
            return None
        except Exception:
            return None

    def son_atesler(self):
        """{ad: {"gun", "planlanan", "ates"} | None} — durum dosyasindaki
        son ateslemeler (yalniz okur)."""
        with self._kilit:
            self._yukle()
            return {ad: k["son"] for ad, k in self._kayit.items()}

    def baslangic_satirlari(self):
        """Servis acilirken yazilacak ozet: her zamanli rutin + bir sonraki
        ateslemesi. Zamanli rutin yoksa bos (diske de dokunulmaz)."""
        satirlar = []
        for ad, r in self._rutinler().items():
            zaman, _ = rutin_.zaman_al(r)
            if zaman is None:
                continue
            sonraki = self.sonraki(ad, r)
            satirlar.append("%s -> %s" % (ad, "atesleme yok" if sonraki is None
                            else dt.datetime.fromtimestamp(
                                sonraki, self.dilim).strftime("%m-%d %H:%M")))
        if satirlar:
            satirlar.insert(0, "konum %s,%s, dilim %s; sonraki ateslemeler:"
                            % (self.konum[0], self.konum[1],
                               getattr(self.dilim, "key", self.dilim)))
        try:
            mod = self._mod.ozet() if self._mod is not None else None
        except Exception:
            mod = None
        if mod:
            satirlar.append(
                "aktif mod: %s (%s), en gec %s'de biter; zamanli rutinler o "
                "ana dek bekler" % (mod["ad"], mod["rutin"],
                                    dt.datetime.fromtimestamp(
                                        mod["bitis"], self.dilim).strftime(
                                            "%m-%d %H:%M")))
        return satirlar

    # --- tik ---

    def _bosluk(self, simdi, tek):
        """Onceki tikten beri duvar saati tekduze saatten ayristi mi?
        (Makine uyurken time.monotonic durur.) Yalniz kayit icindir: karar
        her tikte duvar saatinden yeniden verilir."""
        onceki, self._onceki = self._onceki, (simdi, tek)
        if onceki is None:
            return 0.0
        fark = (simdi - onceki[0]) - (tek - onceki[1])
        if fark > BOSLUK_ESIGI_SN:
            self._yaz("%d dk calismadi (uyku ya da saat ileri alindi); "
                      "kacan rutinlere bakiliyor" % round(fark / 60))
            return fark
        if fark < -BOSLUK_ESIGI_SN:
            self._yaz("saat geri alindi (%d dk); ateslenmis gunler yeniden "
                      "ateslenmez" % round(-fark / 60))
        elif tek - onceki[1] > TIK_SN + BOSLUK_ESIGI_SN:
            self._yaz("%d sn gecikmeyle uyanildi" % round(tek - onceki[1]))
            return tek - onceki[1]
        return 0.0

    def _rutinler(self):
        rutinler = self._rutinler_al()
        return dict(rutinler) if isinstance(rutinler, dict) else {}

    def _yaklas(self, kalan):
        if kalan > 0 and (self._yakin is None or kalan < self._yakin):
            self._yakin = kalan

    def tik(self):
        """Bir tur: vakti gelen rutinleri atesler, yeniden denemeleri yapar."""
        simdi, tek = self._saat(), self._sayac()
        self._yakin = None
        if self._basladi is None:
            self._basladi = simdi
        bosluk = self._bosluk(simdi, tek)
        rutinler = self._rutinler()
        mod_adi = self._mod_tik(rutinler)   # once: suresi dolan mod biter
        zamanlilar = {}
        for ad, r in rutinler.items():
            zaman = self._zaman(ad, r)
            if zaman is not None:
                zamanlilar[ad] = (r, zaman)

        vakti_gelen = []
        with self._kilit:
            if zamanlilar:
                self._yukle()
            if self._kayit is not None:
                for ad in [ad for ad in self._kayit if ad not in zamanlilar]:
                    del self._kayit[ad]
                    self._kirli = True
                bugun = self._gun(simdi)
                for ad, (r, zaman) in zamanlilar.items():
                    aday = self._aday(ad, zaman, simdi, bugun)
                    if aday is not None:
                        vakti_gelen.append((ad, r, zaman) + aday)
                if self._kirli:
                    self._kaydet()
        self._ilk_tik = False

        for ad, r, zaman, gun, t in vakti_gelen:
            if mod_adi and not rutin_.modda_da_kos(r):
                self._bir_kez(("mod", ad), "%s: vakti geldi ama %s modu "
                              "aktif; mod bitince (pencere icindeyse) kosacak"
                              % (ad, mod_adi))
                continue
            self._yazilan.pop(("mod", ad), None)
            if self._izin_var(ad, r):
                self._atesle(ad, r, zaman, gun, t, simdi, tek, bosluk)
        self._yeniden_dene(rutinler, simdi, tek, mod_adi)

    def _mod_tik(self, rutinler):
        """Modun suresini / dongusunu isletir -> aktif modun adi | None.
        Mod isi patlarsa zamanli rutinler engellenmez."""
        if self._mod is None:
            return None
        try:
            kalan = self._mod.tik(rutinler)
            if kalan is not None:
                self._yaklas(max(kalan, 0.001))
            return self._mod.aktif()
        except Exception:
            self._yaz("mod tiki hatasi:\n" + traceback.format_exc())
            return None

    def _aday(self, ad, zaman, simdi, bugun):
        """Simdi ateslenmesi gereken an -> (gun, epoch) | None. En yeni gun
        once: yarin (gun dogumundan onceye kayan program gece yarisindan
        once dusebilir), bugun, dun (gece yarisini asan telafi)."""
        k = self._gor(ad, zaman, simdi)
        pencere = pencere_sn(zaman)
        for fark in (1, 0, -1):
            gun = (bugun + fark * _GUN).isoformat()
            if _engelli(k["atesler"], gun):
                continue
            t = self._an(zaman, bugun + fark * _GUN)
            if t is None:
                continue
            if t > simdi:
                self._yaklas(t - simdi)
                continue
            if k["gorulme"] is not None and t < k["gorulme"]:
                continue
            if simdi - t <= pencere:
                return gun, t
            # Kacan an bir kez yazilir. Dunun kacagi yalniz biz calisirken
            # kapandiysa (servis acilmadan onceki eski kacaklar gurultu).
            if ((not k["atesler"] or gun > k["atesler"][-1])
                    and (fark == 0 or t + pencere >= self._basladi)):
                self._bir_kez(("kacti", ad), "%s: %s %s kacirildi (telafi "
                              "penceresi %s'de kapandi)"
                              % (ad, gun, self._saat_yazisi(t),
                                 self._saat_yazisi(t + pencere)))
            return None
        return None

    def _izin_var(self, ad, r):
        if self._izin is None:
            return True
        try:
            izin, neden = bool(self._izin(ad, r)), "kosul saglanmadi"
        except Exception as hata:
            izin, neden = False, "kosul sorulamadi: %s" % (
                str(hata) or type(hata).__name__)
        if izin:
            self._yazilan.pop(("izin", ad), None)
        else:
            self._bir_kez(("izin", ad), "%s: vakti geldi ama izin verilmedi "
                          "(%s); pencere icinde yeniden bakilacak"
                          % (ad, neden))
        return izin

    def _atesle(self, ad, r, zaman, gun, t, simdi, tek, bosluk):
        with self._kilit:
            # Ayni dosyayi paylasan baska bir surec (yanlislikla iki servis)
            # bu gunu ateslemis olabilir: yazmadan once yeniden okunur.
            k = self._kayit.setdefault(ad, _bos_kayit())
            diskteki = self._oku().get(ad, _bos_kayit())["atesler"]
            if gun in diskteki:
                k["atesler"] = sorted(set(k["atesler"]) | set(diskteki))[
                    -GECMIS:]
                self._yaz("%s: %s baska bir surecte ateslenmis, atlandi"
                          % (ad, gun))
                return
            k["atesler"] = sorted(set(k["atesler"]) | set(diskteki)
                                  | {gun})[-GECMIS:]
            k["imza"] = _imza(zaman)
            k["son"] = {"gun": gun, "planlanan": t, "ates": simdi}
            self._kaydet()          # rutin kosmadan ONCE
        gecikme = simdi - t
        ek = ""
        if gecikme > HOSGORU_SN:
            ek = ", %d dk gec%s" % (round(gecikme / 60),
                                    " — uyku sonrasi" if bosluk else "")
        self._bekleyen.pop(ad, None)
        kotu = self._kostur(ad, r, "atesledi (planlanan %s%s)"
                            % (self._saat_yazisi(t), ek))
        if kotu:
            self._bekleyen[ad] = {
                "rutin": r, "cihazlar": set(kotu), "sira": 0,
                "kesin": {c for c, kesin in kotu.items() if kesin},
                "tek": tek + YENIDEN_DENEME_SN[0],
                "son_an": max(t + pencere_sn(zaman),
                              simdi + sum(YENIDEN_DENEME_SN) + 2 * TIK_SN)}

    def _kostur(self, ad, r, baslik):
        """Rutini kosturur, sonucu yazar -> adimi olmayan cihazlar:
        {cihaz: kosulu kesinlesti mi}. "Kesinlesti" = cihazin hali okunmus,
        kosul saglanmis, ama komut olmamis (hali okunamayan cihazda kosul
        hic degerlendirilmedi). Hicbir istisna disari cikmaz."""
        try:
            sonuc = self._calistir(ad, r)
            adimlar = list(sonuc.get("adimlar") or [])
            self._yaz("%s %s -> %s" % (ad, baslik, sonuc.get("ozet")))
            for a in adimlar:
                if not a.get("tamam") or a.get("hata"):
                    self._yaz("  %s %s %s: %s" % (
                        a.get("ad") or a.get("cihaz"), a.get("eylem"),
                        "atlandi/not" if a.get("tamam") else "olmadi",
                        a.get("hata") or "?"))
            kotu = {}
            for a in adimlar:
                if not a.get("tamam"):
                    kotu[a.get("cihaz")] = (
                        kotu.get(a.get("cihaz"), False)
                        or not rutin_.hal_okunamadi(a.get("hata")))
            return kotu
        except Exception:
            self._yaz("%s %s -> rutin patladi:\n%s"
                      % (ad, baslik, traceback.format_exc()))
            return {}

    def _yeniden_dene(self, rutinler, simdi, tek, mod_adi=None):
        for ad, b in list(self._bekleyen.items()):
            if tek < b["tek"]:
                self._yaklas(b["tek"] - tek)
                continue
            if (mod_adi and not rutin_.modda_da_kos(b["rutin"])
                    and simdi <= b["son_an"]):
                continue                # mod bitince denenir
            del self._bekleyen[ad]
            if rutinler.get(ad) != b["rutin"]:
                self._yaz("%s: rutin degisti, yeniden deneme birakildi" % ad)
                continue
            if simdi > b["son_an"]:
                self._yaz("%s: yeniden deneme gec kaldi, birakildi" % ad)
                continue
            if not self._izin_var(ad, b["rutin"]):
                continue
            # (mod anahtarlari atilir: yeniden deneme modu yeniden
            # baslatmaz / bitirmez)
            alt = rutin_.modsuz(dict(b["rutin"], eylemler=[
                e for e in b["rutin"].get("eylemler", [])
                if e.get("cihaz") in b["cihazlar"]]))
            # "kapaliysa" kosulu onceki denemede saglanmis cihazda yeniden
            # sorulmaz: yarim kalan ilk komut lambayi yakmis olabilir,
            # "zaten acik" diye atlanirsa yanlis ayarda kalir. "aciksa"
            # her denemede yeniden sorulur (o arada kapatilan lamba yanmaz).
            kosullar = alt.get("kosul")
            if isinstance(kosullar, dict):
                alt["kosul"] = {
                    c: k for c, k in kosullar.items()
                    if not (c in b["kesin"] and k == "kapaliysa")}
            sira = b["sira"] + 1
            kotu = self._kostur(ad, alt, "yeniden deneme %d/%d"
                                % (sira, len(YENIDEN_DENEME_SN)))
            if not kotu:
                continue
            if sira < len(YENIDEN_DENEME_SN):
                self._bekleyen[ad] = dict(
                    b, cihazlar=set(kotu), sira=sira,
                    kesin=b["kesin"] | {c for c, kesin in kotu.items()
                                        if kesin},
                    tek=tek + YENIDEN_DENEME_SN[sira])
                self._yaklas(YENIDEN_DENEME_SN[sira])
            else:
                self._yaz("%s: %d cihaz hala olmadi, vazgecildi (yarin "
                          "yeniden)" % (ad, len(kotu)))

    # --- dongu ---

    def _bekleme(self):
        yakin = TIK_SN if self._yakin is None else self._yakin + 0.05
        return max(EN_AZ_UYKU_SN, min(TIK_SN, yakin))

    def dongu(self):
        """durdur() denene kadar: tik, sonra en cok TIK_SN uyku (vakti
        yaklasan is varsa tam o ana kadar). Tikteki hata donguyu oldurmez."""
        while not self._dur.is_set():
            try:
                self.tik()
            except Exception:
                self._yakin = None
                self._yaz("tik hatasi:\n" + traceback.format_exc())
            if self._dur.is_set():
                break
            self._uyu(self._bekleme())

    def _govde(self):
        if not self._dur.wait(ILK_BEKLEME_SN):
            self.dongu()

    def baslat(self):
        self._parcacik = threading.Thread(target=self._govde, daemon=True,
                                          name="ev-zamanlayici")
        self._parcacik.start()
        return self._parcacik

    def durdur(self, bekle=2.0):
        self._dur.set()
        parcacik = self._parcacik
        if (bekle and parcacik is not None
                and parcacik is not threading.current_thread()):
            parcacik.join(bekle)


def ortamdan(rutinler_al, calistir, ortam=os.environ, gunluk=None,
             **secenekler):
    """Konumu ve saat dilimini ortamdan okuyup Zamanlayici kurar. Bozuk
    EV_KONUM / EV_SAAT_DILIMI servisi durdurmaz: soylenir, varsayilan
    (Istanbul, Europe/Istanbul) kullanilir. Sistemde tz verisi hic yoksa
    ValueError."""
    gunluk = gunluk or _stderr
    try:
        konum = gunes.konum_oku(ortam)
    except ValueError as hata:
        gunluk("zamanlayici: %s — varsayilan konum (Istanbul) kullaniliyor"
               % hata)
        konum = gunes.VARSAYILAN_KONUM
    try:
        dilim = gunes.dilim_oku(ortam)
    except ValueError as hata:
        gunluk("zamanlayici: %s — varsayilan dilim (%s) kullaniliyor"
               % (hata, gunes.VARSAYILAN_DILIM))
        dilim = gunes.dilim_oku({})
    return Zamanlayici(rutinler_al, calistir, konum=konum, dilim=dilim,
                       gunluk=gunluk, **secenekler)


def baslat(rutinler_al, calistir, ortam=os.environ, **secenekler):
    """Servisin cagirdigi tek nokta: EV_ZAMANLAYICI kapali degilse
    zamanlayiciyi kurar ve is parcacigini baslatir -> Zamanlayici | None.
    `ates_edilsin_mi=` gibi secenekler Zamanlayici'ya gecer."""
    if not acik(ortam):
        return None
    try:
        z = ortamdan(rutinler_al, calistir, ortam=ortam, **secenekler)
    except ValueError as hata:
        _stderr("zamanlayici: baslatilamadi, zamanli rutinler kosmayacak "
                "(%s)" % hata)
        return None
    for satir in z.baslangic_satirlari():
        z._yaz(satir)
    z.baslat()
    return z
