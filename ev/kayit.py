"""Cihaz kaydi: ev/cihazlar.json + ev/gizli.json okuma ve dogrulama.

cihazlar.json semasi (kimlik -> cihaz). Zorunlu (ZORUNLU): ad, oda, tur,
surucu; gerisi istege bagli:
  ad          gorunen ad ("Salon ışığı")
  takma_adlar sesli komutta gecen diger adlar (varsayilan [])
  oda         "salon", "yatak" ... (komutta "salondaki" ile eslesir; panelin
              oda kimligi bunun sade hali, ev/kimlik.py)
  tur         sesli komutun tanidigi turler (komut_ev.TUR_KOKLERI): "isik"
              | "klima" | "soundbar" | "tv" | "supurge" | "temizleyici" |
              "kahve"; panelin ayri kutucugu olanlar ayrica "kamera";
              baska her tur ("diger", "priz", "demlik" ...) genel kutucuk
  surucu      ev/suruculer/ altindaki surucunun kayit adi (@kaydet: "wiz",
              "yeelight", "hue", "webos", "cast", "samsung_klima", "miio",
              "dreame", "xiaomi_kamera", "homeconnect_yerel", "smartthings")
  adres       yerel suruculer icin IP; bulut suruculerde yok (adresi olan
              kayit "yerel" sayilir: ev agi disindayken ona gidilmez)
  port        varsayilan kapidan baska kapi (samsung_klima, homeconnect_yerel,
              cast)
  mac         MAC adresi (metin ya da liste): adres onariminin kimligi
              (onarim.py), webOS uyandirma; ag_mac ayni seyin ogrenileni
  model       cihaz modeli (miio / dreame / xiaomi_kamera tablosu; panelin
              simgesi de buna bakar, panel_bilgi.SIMGE_MODEL)
  token_adi   gizli.json'daki sirrin adi: miio ve yerel dreame (zorunlu,
              miIO token'i), samsung_klima (yoksa adresten turer).
              xiaomi_kamera kullanmaz (bulut oturumu); kayitta durursa
              ev/kamera.py yalniz hata mesajlarindan ayiklamak icin okur
  ozel        true: misafir bu cihazi HIC gormez (erisim.py, sunucu.py)
  kroki       oda krokisindeki isaretin kimligi; yalniz bu alan baglar
              (kroki.py)
  simge       panel simgesi (panel_bilgi.SIMGELER'den bir ad: "lambader",
              "iris", "priz" ...)
  muzik       false: isik muzik kipine katilmaz (muzik_lamba.py)
  (surucuye ozel ekstra alanlar serbest, orn. smartthings icin "st_id",
  hue icin "hue_id" / "kopru_kimligi"; her surucunun basliginda yazar)
  "DOLDUR" (YER_TUTUCU, cihazlar.ornek.json) KIMLIK alanlarinda deger
  sayilmaz: adres onariminin kimlikleri (onarim.STRATEJILER) ve ogrenilen
  dosyasinin ustune yazmasi; hue surucusu kopru_kimligi'nde onu reddeder.
  adres, st_id, hue_id gibi alanlarda surucuye oldugu gibi gider (cihaz
  bulunamaz, hata soylenir).

Gizli degerler (token'lar, ntfy konusu) ayri dosyada tutulur ve commit
edilmez — cihazlar.json paylasialabilir kalir.

Ogrenilenler (ev/ogrenilen.json — git'e girmez, servis yazar):
  Modem cihaza yeni adres verince adres onarimi (ev/onarim.py) cihazi
  agda kimliginden bulur. Buldugu adres cihazlar.json'a YAZILMAZ (o dosya
  elle duzenlenir ve git'te izlenir; servis yazsaydi her adres degisiminde
  commit edilmemis degisiklik ve yeniden bicimlenmis dosya kalirdi). Yerine
  bu ek dosyaya yazilir ve yukle() onu cihazlar.json'un USTUNE uygular:

    {"gece_lambasi": {"adres": "192.168.1.51", "kayitli_adres": "192.168.1.50",
                      "zaman": "2026-01-01T12:00:00",
                      "alanlar": {"yeelight_id": "0x00000000000053af"}}}

  adres          cihazin bulundugu yeni adres
  kayitli_adres  o sirada cihazlar.json'da yazan adres. cihazlar.json'daki
                 adres artik bu DEGILSE (elle duzeltilmis) ogrenilen adres
                 yok sayilir: elle yazilan her zaman kazanir.
  alanlar        cihaz sagliktayken ogrenilen kimlikler (OGRENILEN_ALANLAR);
                 yalniz kayitta o alan YOKSA (ya da "DOLDUR" yaziyorsa)
                 eklenir, var olani degistirmez.
  Dosya silinirse hicbir sey bozulmaz: kayit cihazlar.json'daki haline
  doner, kimlikler yeniden ogrenilir. Bozuk dosya uyariyla yok sayilir.

  Ayni dosyadaki "_ev_agi" girisi cihaz degildir: ev aginin taninan ag
  gecitleri (modemin adresi + MAC'i; ev/evagi.py):
    {"_ev_agi": {"gecitler": [{"adres": "192.168.1.1",
                               "mac": "aa:bb:cc:dd:ee:ff",
                               "zaman": "2026-01-01T12:00:00"}]}}
  Silinirse (ya da dosya silinirse) ev agi "taninmadi" durumuna doner ve
  kayitli cihazlarin cogu kimligiyle dogrulaninca yeniden taninir.
"""
import datetime
import ipaddress
import json
import os
import sys
import threading
from pathlib import Path

from ev import ag as ag_

KOK = Path(__file__).resolve().parent
CIHAZ_DOSYA = KOK / "cihazlar.json"
GIZLI_DOSYA = KOK / "gizli.json"
OGRENILEN_AD = "ogrenilen.json"
EV_AGI_ANAHTARI = "_ev_agi"     # ogrenilen.json'da cihaz OLMAYAN tek giris
EV_AGI_SINIRI = 4               # en cok bu kadar ag gecidi tutulur

ZORUNLU = ("ad", "oda", "tur", "surucu")
# cihazlar.ornek.json'daki "buraya yaz" degeri: deger SAYILMAZ (kimlik
# olarak karsilastirilmaz, ogrenilen kimligin yerine gecmesine engel olmaz)
YER_TUTUCU = "DOLDUR"

# Ogrenilen dosyasinin kayda ekleyebildigi alanlar — baska hicbir alan
# (ad, surucu, token adi ...) bu dosyadan gelemez. Hepsi yalniz kimliktir:
# adres onariminin (onarim.STRATEJILER) ogrendigi her protokol kimligi +
# MAC. kopru_kimligi (hue) ve parmak_izi (samsung_klima) surucunun kendisi
# de denetler: ogrenilince anahtar / token yalniz o cihaza gider, yeniden
# baslatmada da.
OGRENILEN_ALANLAR = ("mac", "ag_mac", "yeelight_id", "cast_kimligi",
                     "miio_kimligi", "kopru_kimligi", "parmak_izi")
# Yalniz samsung_klima kaydina, yalniz kayitta yoksa: token adi adresten
# turetildigi icin adres degisince eski ad sabitlenmeli (bkz. onarim.py).
OGRENILEN_KLIMA_ALANI = "token_adi"
DEGER_SINIRI = 200      # karakter; ogrenilen bir alanin degeri
OGRENILEN_NOTU = ("Bu dosyayi ev servisi yazar (adres onarimi): cihazlarin "
                  "agda bulunan yeni adresleri ve ogrenilen kimlikleri. "
                  "Silmek zararsizdir. Ayrinti: ev/README.md")


def yer_tutucu_mu(deger):
    """Kayittaki deger ornek dosyanin yer tutucusu mu ("DOLDUR")?"""
    return isinstance(deger, str) and deger.strip().upper() == YER_TUTUCU


def ogrenilen_dosyasi(cihaz_dosya=CIHAZ_DOSYA):
    """Ogrenilenler dosyasi: her zaman cihazlar.json'un YANINDA (testlerin
    gecici cihazlar.json'u makinenin gercek ogrenilenlerini gormesin)."""
    return Path(cihaz_dosya).with_name(OGRENILEN_AD)


def yukle(cihaz_dosya=CIHAZ_DOSYA, gizli_dosya=GIZLI_DOSYA,
          ogrenilen_dosya=None):
    """(cihazlar, gizli) dondurur; eksik zorunlu alanda ValueError.

    Ogrenilenler (yeni adres, ogrenilen kimlik) kaydin ustune uygulanir;
    ogrenilen_dosya=False ile kapatilir (ham kayit)."""
    cihazlar = json.loads(Path(cihaz_dosya).read_text(encoding="utf-8"))
    for kimlik, cihaz in cihazlar.items():
        for alan in ZORUNLU:
            if alan not in cihaz:
                raise ValueError(
                    "cihaz %r icin zorunlu alan eksik: %s" % (kimlik, alan))
        cihaz.setdefault("takma_adlar", [])
    if ogrenilen_dosya is not False:
        ogrenilen_uygula(cihazlar, ogrenilen_oku(
            ogrenilen_dosya or ogrenilen_dosyasi(cihaz_dosya)))
    return cihazlar, gizli_oku(gizli_dosya)


def gizli_oku(gizli_dosya=None):
    """gizli.json -> sozluk; dosya yoksa {} (ilk kurulum: henuz sir yok).
    Bozuksa ValueError."""
    gizli_dosya = Path(gizli_dosya or GIZLI_DOSYA)
    if not gizli_dosya.exists():
        return {}
    return json.loads(gizli_dosya.read_text(encoding="utf-8"))


# --- ogrenilenler ---

def _ipv4_mu(adres):
    if not isinstance(adres, str):
        return False
    try:
        return ipaddress.ip_address(adres).version == 4
    except ValueError:
        return False


def _deger_gecerli(deger):
    """Ogrenilen alan degeri: kisa metin ya da kisa metin listesi."""
    if isinstance(deger, str):
        return 0 < len(deger) <= DEGER_SINIRI
    return (isinstance(deger, list) and 0 < len(deger) <= 8
            and all(isinstance(d, str) and 0 < len(d) <= DEGER_SINIRI
                    for d in deger))


def ogrenilen_oku(dosya):
    """Ogrenilenler dosyasi -> {kimlik: giris}. Dosya yoksa {}; bozuksa
    uyari yazilir ve {} doner (servis bu yuzden acilmamazlik etmez)."""
    return _ogrenilen_ayir(_ogrenilen_ham(dosya))[0]


def _ogrenilen_ayir(veri):
    """Ham dosya icerigi -> (cihaz girisleri, ev agi gecitleri)."""
    cihazlar = {kimlik: giris for kimlik, giris in veri.items()
                if not kimlik.startswith("_") and isinstance(giris, dict)}
    return cihazlar, _ev_agi_gecitleri(veri.get(EV_AGI_ANAHTARI))


def _ev_agi_gecitleri(giris):
    """"_ev_agi" girisi -> gecerli gecitler [{"adres", "mac", "zaman"}];
    bozuk / eksik satirlar atilir (ev agi o zaman "taninmadi" sayilir)."""
    liste = giris.get("gecitler") if isinstance(giris, dict) else None
    gecerli = []
    for g in liste if isinstance(liste, list) else ():
        if (isinstance(g, dict) and _ipv4_mu(g.get("adres"))
                and ag_.mac_sade(g.get("mac"))):
            gecerli.append({"adres": g["adres"],
                            "mac": ag_.mac_yaz(ag_.mac_sade(g["mac"])),
                            "zaman": g.get("zaman") if isinstance(
                                g.get("zaman"), str) else None})
    return gecerli[:EV_AGI_SINIRI]


def _ogrenilen_ham(dosya):
    """Dosyanin tamami (sozluk); yoksa / bozuksa {} (bozuksa uyariyla)."""
    dosya = Path(dosya)
    try:
        veri = json.loads(dosya.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as hata:
        print("uyari: %s okunamadi, yok sayiliyor (%s)"
              % (dosya.name, type(hata).__name__), file=sys.stderr)
        return {}
    if not isinstance(veri, dict):
        print("uyari: %s beklenen bicimde degil, yok sayiliyor" % dosya.name,
              file=sys.stderr)
        return {}
    return veri


def ogrenilen_uygula(cihazlar, ogrenilen):
    """Ogrenilenleri kaydin ustune YERINDE uygular; ne uygulandigini
    [(kimlik, alan, deger)] olarak dondurur.

    Kurallar (hepsi "emin degilsen dokunma"):
      - kayitta olmayan cihazin girisi yok sayilir;
      - adres yalniz gecerli bir IPv4 ise VE cihazlar.json'daki adres hala
        ogrenildigi andaki adresse (kayitli_adres) uygulanir;
      - alanlar yalniz izin listesindekiler, yalniz kayitta yoksa (ya da
        yalniz yer tutucu "DOLDUR" yaziyorsa) eklenir.
    """
    uygulanan = []
    for kimlik, giris in ogrenilen.items():
        cihaz = cihazlar.get(kimlik)
        if not isinstance(cihaz, dict):
            continue
        adres = giris.get("adres")
        if (_ipv4_mu(adres) and "adres" in cihaz
                and giris.get("kayitli_adres") == cihaz["adres"]
                and adres != cihaz["adres"]):
            cihaz["adres"] = adres
            uygulanan.append((kimlik, "adres", adres))
        alanlar = giris.get("alanlar")
        for alan, deger in (alanlar.items() if isinstance(alanlar, dict)
                            else ()):
            izinli = alan in OGRENILEN_ALANLAR or (
                alan == OGRENILEN_KLIMA_ALANI
                and cihaz.get("surucu") == "samsung_klima")
            bos = alan not in cihaz or yer_tutucu_mu(cihaz[alan])
            if izinli and bos and _deger_gecerli(deger):
                cihaz[alan] = deger
                uygulanan.append((kimlik, alan, deger))
    return uygulanan


class Ogrenilen:
    """Ogrenilenler dosyasinin yazari (adres onarimi kullanir).

    Her yazma: dosyayi yeniden oku -> tek girisi degistir -> gecici dosya +
    yeniden adlandirma (atomik). Yarida kesilirse eski dosya oldugu gibi
    kalir. cihazlar.json'a ve gizli.json'a ASLA yazmaz; cihazlar.json'dan
    yalniz cihazin kayitli adresini okur.
    """

    def __init__(self, cihaz_dosya=CIHAZ_DOSYA, dosya=None,
                 saat=datetime.datetime.now):
        self._cihaz_dosya = Path(cihaz_dosya)
        self.dosya = Path(dosya) if dosya else ogrenilen_dosyasi(cihaz_dosya)
        self._saat = saat
        self._kilit = threading.Lock()

    def oku(self):
        return ogrenilen_oku(self.dosya)

    def kayitli_adres(self, kimlik):
        """cihazlar.json'da (ogrenilenler uygulanmadan) yazan adres; kayit
        okunamazsa ya da cihaz/adres yoksa None."""
        try:
            ham = json.loads(self._cihaz_dosya.read_text(encoding="utf-8"))
            adres = ham[kimlik]["adres"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return adres if isinstance(adres, str) else None

    def adres_yaz(self, kimlik, yeni):
        """Cihazin bulundugu yeni adresi kalici yapar. Cihaz cihazlar.json'da
        yazan adrese geri donduyse ogrenilen adres silinir (kayit yeter).
        Kayitli adres okunamiyorsa OSError: neyin ustune yazildigi
        bilinmeden adres ogrenilmez."""
        if not _ipv4_mu(yeni):
            raise ValueError("gecersiz adres")
        taban = self.kayitli_adres(kimlik)
        if taban is None:
            raise OSError("%s icin cihazlar.json'daki adres okunamadi"
                          % kimlik)

        def degistir(giris):
            if yeni == taban:
                giris.pop("adres", None)
                giris.pop("kayitli_adres", None)
            else:
                giris["adres"], giris["kayitli_adres"] = yeni, taban
        self._degistir(kimlik, degistir)

    def alan_yaz(self, kimlik, alan, deger):
        """Ogrenilen bir kimlik alanini kalici yapar; var olan deger
        DEGISTIRILMEZ (kimlik bir kez ogrenilir). Yazildiysa True."""
        if alan not in OGRENILEN_ALANLAR + (OGRENILEN_KLIMA_ALANI,):
            raise ValueError("ogrenilemeyen alan: %s" % alan)
        if not _deger_gecerli(deger):
            raise ValueError("gecersiz deger")
        yazildi = []

        def degistir(giris):
            alanlar = giris.get("alanlar")
            if not isinstance(alanlar, dict):
                alanlar = giris["alanlar"] = {}
            if alan not in alanlar:
                alanlar[alan] = deger
                yazildi.append(alan)
        self._degistir(kimlik, degistir)
        return bool(yazildi)

    # --- ev agi (ev/evagi.py) ---

    def ev_agi_oku(self):
        """Taninan ag gecitleri: [{"adres", "mac", "zaman"}] (yenisi once)."""
        return _ogrenilen_ayir(_ogrenilen_ham(self.dosya))[1]

    def ev_agi_yaz(self, adres, mac, degistir=False):
        """Bir ag gecidini "ev agi" olarak kaydeder (listenin basina; ayni
        MAC varsa yenilenir; en cok EV_AGI_SINIRI). degistir=True: onceki
        gecitler silinir. Cihaz girislerine dokunmaz."""
        sade = ag_.mac_sade(mac)
        if not _ipv4_mu(adres) or not sade:
            raise ValueError("gecersiz ag gecidi")
        with self._kilit:
            cihazlar, gecitler = _ogrenilen_ayir(_ogrenilen_ham(self.dosya))
            yeni = {"adres": adres, "mac": ag_.mac_yaz(sade),
                    "zaman": self._saat().isoformat(timespec="seconds")}
            eski = [] if degistir else [
                g for g in gecitler if ag_.mac_sade(g["mac"]) != sade]
            self._yaz(cihazlar, ([yeni] + eski)[:EV_AGI_SINIRI])

    def ev_agi_unut(self):
        """Taninan ag gecitlerini siler (ev agi yeniden ogrenilir)."""
        with self._kilit:
            cihazlar, gecitler = _ogrenilen_ayir(_ogrenilen_ham(self.dosya))
            if gecitler:
                self._yaz(cihazlar, [])

    def _degistir(self, kimlik, degistir):
        with self._kilit:
            veri, gecitler = _ogrenilen_ayir(_ogrenilen_ham(self.dosya))
            giris = dict(veri.get(kimlik) or {})
            onceki = json.dumps(giris, sort_keys=True)
            degistir(giris)
            if json.dumps(giris, sort_keys=True) == onceki:
                return
            giris["zaman"] = self._saat().isoformat(timespec="seconds")
            if set(giris) - {"zaman"} and (giris.get("adres")
                                           or giris.get("alanlar")):
                veri[kimlik] = giris
            else:
                veri.pop(kimlik, None)
            self._yaz(veri, gecitler)

    def _yaz(self, veri, gecitler):
        cikti = {"_not": OGRENILEN_NOTU}
        if gecitler:
            cikti[EV_AGI_ANAHTARI] = {"gecitler": gecitler}
        cikti.update(veri)
        metin = json.dumps(cikti, ensure_ascii=False, indent=2) + "\n"
        gecici = self.dosya.with_name(self.dosya.name + ".yeni")
        try:
            with open(gecici, "w", encoding="utf-8") as f:
                f.write(metin)
                f.flush()
                os.fsync(f.fileno())
            os.replace(gecici, self.dosya)
        finally:
            try:
                gecici.unlink()
            except OSError:
                pass    # yerine tasindi (olagan) ya da hic olusmadi
