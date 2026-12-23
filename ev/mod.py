"""Aktif mod ("film modu") ve mod surerken isleyen sinirli otomatik dongusu.

Bir rutin modu baslatir ("mod_baslat": "film"), baska rutinler bitirir
("mod_bitir": true); sema ev/rutin.py basliginda. Bu modul bayragi tutar:

  Bayrak     Bellekte + kucuk bir durum dosyasinda (mod.json; zamanlayici ile
             ayni klasor: HAALAND_DURUM_DIZINI > XDG_STATE_HOME >
             ~/.local/state, alt klasor haaland). Servis yeniden baslasa da
             mod surer. Dosyada yalniz ad, baslatan rutin, baslangic/bitis
             ani ve dongunun cihaz basina hali durur; adimlar ve esikler her
             seferinde rutinler.json'dan okunur. Mod yokken dosya da yoktur.
  Bitis      Mod uc yoldan biter: "mod_bitir"li bir rutin kosar, suresi dolar
             ("mod_en_cok_saat", yoksa 6 saat), ya da BASKA bir mod baslar.
             Ucunde de modu baslatan rutinin "mod_bitis" adimlari kosar
             (ayni adimlar, ayni kosul). Ayni mod yeniden baslarsa sure ve
             dongu sifirlanir, bitis adimi kosmaz. Mod aktif DEGILKEN
             "mod_bitir"li rutin bitis adimlarini KOSTURMAZ (gece elle
             secilen ayar ezilmez).
  Zamanli    Zamanlayici (ev/zamanlayici.py) mod aktifken zamanli rutinleri
             ateslemez ("modda_da_kos": true olanlar haric); gun yazilmadigi
             icin mod bitince telafi penceresi icindeyse ateslerler.
  Dongu      "surekli" kurallari, tur "sinirli_otomatik": mod surerken
             DONGU_SN'de bir cihazin durum()'u okunur (hava_kalitesi =
             PM2.5) ve iki hal arasinda gidip gelinir:
               PM2.5 >= kirli  ->  fan_hizi <ust_kademe>   (elle mod)
               PM2.5 <= temiz  ->  mod uyku
               arada           ->  oldugu gibi kal (histerezis)
             Dongunun cihaza yazdigi BASKA HICBIR SEY yoktur: ust kademenin
             ustune hicbir yolda cikilmaz. Yalniz hal degisince yazar.
             Dokunmadigi durumlar:
               - cihaz kapali (acik True degil) ya da durumu okunamadi: o
                 tur atlanir, yazilmaz;
               - PM2.5 okunamadi: o tur atlanir;
               - ilk okumada cihaz sinirin disinda (uyku ya da elle +
                 kademe <= ust_kademe degil): cihaz BIRAKILIR — bilmedigimiz
                 bir halden baslanmaz (film modunun kendi adimi olmadiysa /
                 kullanici o arada degistirdiyse);
               - okunan mod / kademe son yazdigimiz degil: kullanici elle
                 degistirmis, cihaz BIRAKILIR;
               - ust uste HATA_SINIRI yazma hatasi: cihaz BIRAKILIR.
             Birakilan cihaza mod bitene dek dongu dokunmaz (bitis adimlari
             yine kosar); ayni mod yeniden baslatilirsa dongu bastan alir.
  Izin       `izin()` False iken (servis: ev aginda oldugu dogrulanamadi)
             sure dolsa da mod bitirilmez, dongu okumaz/yazmaz; izin gelince
             kaldigi yerden surer. Rutinle (elle/sesle) baslatma ve bitirme
             izne bakmaz — o yol kendi ev agi denetiminden gecer.

Sure ve dongu zamanlayicinin tikiyle isler (tik()): EV_ZAMANLAYICI=0 iken
bayrak kurulur/silinir ve bitis adimlari kosar, ama sure dolmaz, dongu
calismaz.

Mod kabiliyetli rutin ("mod_baslat" / "mod_bitir") yokken diske hic
dokunulmaz.
"""
import math
import os
import sys
import threading
import time
import traceback
import json
from pathlib import Path

from ev import rutin as rutin_, zamanlayici

DOSYA_ADI = "mod.json"
DONGU_SN = 60               # sinirli otomatik bu aralikla okur
HATA_SINIRI = 3             # ust uste bu kadar yazma hatasinda cihaz birakilir
YENIDEN_DENEME_SN = zamanlayici.YENIDEN_DENEME_SN   # sure dolunca olmayan
#                                                     bitis adimlari icin
UYKU, ELLE = "uyku", "elle"             # cihazdaki mod adlari (miio)
YENI, BIRAKILDI = "yeni", "birakildi"   # dongunun kendi halleri
_HALLER = (YENI, UYKU, ELLE, BIRAKILDI)


def _stderr(satir):
    print(satir, file=sys.stderr, flush=True)


def durum_dosyasi(ortam=os.environ, ev_dizini=None):
    """mod.json'un yolu — zamanlayici.json ile ayni klasor."""
    return zamanlayici.durum_dosyasi(ortam, ev_dizini).with_name(DOSYA_ADI)


def _sayi(deger):
    return (isinstance(deger, (int, float)) and not isinstance(deger, bool)
            and math.isfinite(deger))


def _tam(deger):
    return isinstance(deger, int) and not isinstance(deger, bool)


def _yeni_hal():
    return {"hal": YENI, "kademe": None, "hata": 0, "yarim": False,
            "hedef": None}


def _temiz_hal(ham):
    """Dosyadan okunan dongu hali; anlasilmayan her sey BIRAKILDI olur."""
    if not isinstance(ham, dict) or ham.get("hal") not in _HALLER:
        return dict(_yeni_hal(), hal=BIRAKILDI)
    d = dict(_yeni_hal(), hal=ham["hal"])
    kademe, hata = ham.get("kademe"), ham.get("hata")
    if _tam(kademe) and 1 <= kademe <= rutin_.KADEME_SINIRI:
        d["kademe"] = kademe
    if _tam(hata) and 0 <= hata < HATA_SINIRI:
        d["hata"] = hata
    if ham.get("yarim") is True:
        d.update(yarim=True, hedef=ham.get("hedef"))
    if ((d["hal"] == ELLE and d["kademe"] is None)
            or (d["yarim"] and d["hedef"] not in (UYKU, ELLE))):
        return dict(_yeni_hal(), hal=BIRAKILDI)
    return d


def _temiz_mod(ham):
    """Dosyadaki mod kaydi -> bilinen bicim | None (bozuk = mod yok)."""
    if not isinstance(ham, dict):
        return None
    ad, kaynak = ham.get("ad"), ham.get("rutin")
    basladi, bitis = ham.get("basladi"), ham.get("bitis")
    if (not rutin_.mod_adi_mi(ad) or not isinstance(kaynak, str)
            or not 1 <= len(kaynak) <= 200
            or not _sayi(basladi) or not _sayi(bitis)):
        return None
    dongu = ham.get("dongu")
    return {"ad": ad, "rutin": kaynak, "basladi": basladi, "bitis": bitis,
            "dongu": {c: _temiz_hal(h) for c, h in dongu.items()
                      if isinstance(c, str)} if isinstance(dongu, dict)
            else {}}


def oku(dosya=None):
    """Durum dosyasindaki aktif mod ({"ad", "rutin", "basladi", "bitis",
    "dongu"}) | None. Yalniz okur, hata firlatmaz (komut satiri araci)."""
    try:
        ham = json.loads(Path(dosya or durum_dosyasi()).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _temiz_mod(ham.get("mod") if isinstance(ham, dict) else None)


def birlestir(on, sonuc):
    """Biten modun bitis adimlarinin sonucunu (rutin_kosuyor'un dondurdugu)
    rutinin kendi sonucuna ekler: adimlar rutinin adimlarindan SONRA ve
    "mod_bitis": true isaretiyle; olmayan varsa ozet cumlesi soyler."""
    if not on:
        return sonuc
    ekler = [dict(a, mod_bitis=True) for a in on.get("adimlar") or []]
    kotu = list(dict.fromkeys(
        a.get("ad") or a.get("cihaz") for a in ekler
        if not a.get("tamam") and not a.get("atlandi")))
    ozet = sonuc.get("ozet")
    if kotu:
        ozet = "%s. %s kapanırken %s'a ulaşamadım" % (
            ozet, on.get("baslik"), " ve ".join(str(k) for k in kotu))
    return dict(sonuc, ozet=ozet,
                adimlar=list(sonuc.get("adimlar") or []) + ekler)


class ModTakibi:
    """rutinler_al()          -> guncel rutin sozlugu
    calistir(ad, rutin)       -> {"ozet", "adimlar"} — sunucu._rutin_calistir;
                                 bitis adimlari bununla kosar
    cihaz_eylem(kimlik, eylem, deger=None) -> sonuc; dongunun cihaza tek
                                 yolu ("durum", "mod", "fan_hizi"). None:
                                 dongu calismaz
    durum_dosyasi             Path | None (None: ortamdan, ilk gerektiginde)
    saat / sayac              duvar saati (epoch sn), tekduze saat
    izin()                    -> bool; bkz. baslik "Izin"
    gunluk(satir)             kayit satiri (varsayilan stderr)
    """

    def __init__(self, rutinler_al, calistir, cihaz_eylem=None,
                 durum_dosyasi=None, saat=time.time, sayac=time.monotonic,
                 izin=None, gunluk=None):
        self._rutinler_al = rutinler_al
        self._calistir = calistir
        self._cihaz_eylem = cihaz_eylem
        self._dosya = Path(durum_dosyasi) if durum_dosyasi else None
        self._saat, self._sayac = saat, sayac
        self._izin = izin
        self._gunluk = gunluk or _stderr
        self._kilit = threading.RLock()     # _mod + dosya + _bitis_tekrar
        # Cihaza giden isler sirayla: dongunun okuma+yazmasi ile bitis
        # adimlari ust uste binmez (bitis adimi son sozu soyler).
        self._is_kilidi = threading.RLock()
        self._mod = None                    # aktif mod kaydi (bkz. _temiz_mod)
        self._yuklendi = False
        self._dongu_tek = None              # dongunun bir sonraki vakti
        self._bitis_tekrar = None           # sure dolunca olmayan adimlar
        self._yazilan = {}

    # --- kayit satirlari ---

    def _yaz(self, satir):
        try:
            self._gunluk("mod: " + satir)
        except Exception:
            pass

    def _bir_kez(self, anahtar, satir):
        if self._yazilan.get(anahtar) != satir:
            if len(self._yazilan) > 200:
                self._yazilan.clear()
            self._yazilan[anahtar] = satir
            self._yaz(satir)

    # --- durum dosyasi ---

    def _yol(self):
        if self._dosya is None:
            self._dosya = durum_dosyasi()
        return self._dosya

    def _yukle(self):
        """(kilit altinda) Dosyadaki modu bir kez okur."""
        if self._yuklendi:
            return
        self._yuklendi = True
        try:
            ham = json.loads(self._yol().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as hata:
            self._yaz("durum dosyasi okunamadi, mod yok sayildi (%s)"
                      % type(hata).__name__)
            return
        self._mod = _temiz_mod(ham.get("mod") if isinstance(ham, dict)
                               else None)
        if self._mod is None:
            self._yaz("durum dosyasi okunamadi, mod yok sayildi (bicim)")
        else:
            self._dongu_tek = None          # ilk tikte bakilir
            self._yaz("%s modu suruyor (%s; dosyadan)"
                      % (self._mod["ad"], self._mod["rutin"]))

    def _kaydet(self):
        """(kilit altinda) Modu dosyaya yazar; mod yoksa dosyayi siler.
        Yazilamazsa bellekteki bayrak yine gecerlidir."""
        yol = self._yol()
        try:
            if self._mod is None:
                try:
                    yol.unlink()
                except FileNotFoundError:
                    pass
            else:
                zamanlayici.atomik_yaz(yol, {"surum": 1, "mod": self._mod})
        except OSError as hata:
            self._bir_kez("yaz", "durum dosyasi yazilamadi (%s); yeniden "
                                 "baslatmada mod unutulabilir"
                          % type(hata).__name__)
            return False
        self._yazilan.pop("yaz", None)
        return True

    # --- sorgu ---

    def _rutinler(self):
        rutinler = self._rutinler_al()
        return rutinler if isinstance(rutinler, dict) else {}

    @staticmethod
    def _modlu(rutinler):
        """Bu rutinlerden biri mod baslatabilir / bitirebilir mi?"""
        return any(isinstance(r, dict) and (r.get("mod_baslat") is not None
                                            or r.get("mod_bitir") is not None)
                   for r in rutinler.values())

    def aktif(self):
        """Aktif modun adi | None. Diske BAKMAZ: dosyadaki mod ilk tik()
        ya da mod kabiliyetli ilk rutinle yuklenir."""
        with self._kilit:
            return self._mod["ad"] if self._mod else None

    def ozet(self, rutinler=None):
        """{"ad", "rutin", "basladi", "bitis"} | None (gerekirse yukler)."""
        rutinler = self._rutinler() if rutinler is None else rutinler
        with self._kilit:
            if not self._yuklendi and self._modlu(rutinler):
                self._yukle()
            if self._mod is None:
                return None
            return {alan: self._mod[alan]
                    for alan in ("ad", "rutin", "basladi", "bitis")}

    def _ayar(self, mod, rutinler):
        """Modu baslatan rutinin SU ANKI mod ayari | None (rutin silinmis /
        artik bu modu baslatmiyor)."""
        ayar, nedenler = rutin_.mod_al(rutinler.get(mod["rutin"]))
        if ayar is None or ayar["ad"] != mod["ad"]:
            return None
        for neden in nedenler:
            self._bir_kez(("ayar", mod["rutin"], neden),
                          "%s: %s" % (mod["rutin"], neden))
        return ayar

    def _izin_var(self):
        if self._izin is None:
            return True
        try:
            izin = bool(self._izin())
        except Exception:
            izin = False
        if izin:
            self._yazilan.pop("izin", None)
        else:
            self._bir_kez("izin", "ev aginda oldugu dogrulanamadi; mod "
                                  "bekliyor (sure, dongu, bitis adimlari)")
        return izin

    # --- rutin kancasi ---

    def rutin_kosuyor(self, ad, rutin):
        """Bir rutin kosmak UZERE (adimlarindan once) cagrilir. Rutin mod
        baslatiyorsa bayragi kurar, bitiriyorsa siler; biten modun bitis
        adimlarini kosturur -> onlarin sonucu ({"baslik", "ozet",
        "adimlar"}; birlestir() ile rutinin sonucuna eklenir) | None.
        Hata firlatmaz: mod isi rutini durdurmaz."""
        try:
            ayar, nedenler = rutin_.mod_al(rutin)
            for neden in nedenler:
                self._bir_kez(("ayar", ad, neden), "%s: %s" % (ad, neden))
            if ayar is not None:
                return self._baslat(ad, ayar)
            if rutin_.mod_bitir_al(rutin):
                return self._bitir("%s rutini" % ad)
            return None
        except Exception:
            self._yaz("%s: mod isi patladi:\n%s"
                      % (ad, traceback.format_exc()))
            return None

    def _baslat(self, ad, ayar):
        with self._kilit:
            self._yukle()
            eski, simdi = self._mod, self._saat()
            self._mod = {"ad": ayar["ad"], "rutin": ad, "basladi": simdi,
                         "bitis": simdi + ayar["en_cok_saat"] * 3600,
                         "dongu": {}}
            self._dongu_tek = self._sayac() + DONGU_SN
            self._bitis_tekrar = None
            self._kaydet()
        self._yaz("%s modu basladi (%s); en gec %s saat sonra kendiliginden "
                  "biter" % (ayar["ad"], ad, ayar["en_cok_saat"]))
        if eski is not None and eski["ad"] != ayar["ad"]:
            return self._bitis_kostur(eski, "%s modu basladi" % ayar["ad"])
        return None

    def _bitir(self, neden):
        with self._kilit:
            self._yukle()
            eski = self._mod
            if eski is None:
                return None
            self._mod = None
            self._kaydet()
        return self._bitis_kostur(eski, neden)

    # --- bitis adimlari ---

    def _bitis_kostur(self, mod, neden, tekrar=False):
        """Bayrak silindikten SONRA: modu baslatan rutinin "mod_bitis"
        adimlarini kosturur -> sonuc | None (adim yok)."""
        rutinler = self._rutinler()
        ayar = self._ayar(mod, rutinler)
        bitis = ayar["bitis"] if ayar else None
        self._yaz("%s modu bitti (%s)%s" % (
            mod["ad"], neden,
            "; baslatan rutin (%s) degismis, bitis adimlari bulunamadi"
            % mod["rutin"] if ayar is None else ""))
        if not bitis:
            return None
        kaynak = rutinler.get(mod["rutin"])
        baslik = (kaynak.get("baslik") if isinstance(kaynak, dict)
                  else None) or mod["ad"]
        kucuk = dict(bitis, baslik="%s bitişi" % baslik, tetik=[])
        return self._bitis_calistir(mod["rutin"], baslik, kucuk, tekrar, 0)

    def _bitis_calistir(self, ad, baslik, kucuk, tekrar, sira):
        with self._is_kilidi:
            try:
                sonuc = self._calistir(ad, kucuk)
                adimlar = list(sonuc.get("adimlar") or [])
            except Exception:
                self._yaz("%s: bitis adimlari patladi:\n%s"
                          % (ad, traceback.format_exc()))
                return None
        self._yaz("%s bitis adimlari%s -> %s" % (
            ad, " (yeniden deneme %d/%d)" % (sira, len(YENIDEN_DENEME_SN))
            if sira else "", sonuc.get("ozet")))
        for a in adimlar:
            if not a.get("tamam") or a.get("hata"):
                self._yaz("  %s %s %s: %s" % (
                    a.get("ad") or a.get("cihaz"), a.get("eylem"),
                    "atlandi/not" if a.get("tamam") else "olmadi",
                    a.get("hata") or "?"))
        kotu = {a.get("cihaz") for a in adimlar if not a.get("tamam")}
        if tekrar and kotu:
            if sira < len(YENIDEN_DENEME_SN):
                with self._kilit:
                    self._bitis_tekrar = {
                        "ad": ad, "baslik": baslik, "sira": sira + 1,
                        "tek": self._sayac() + YENIDEN_DENEME_SN[sira],
                        "rutin": dict(kucuk, eylemler=[
                            e for e in kucuk["eylemler"]
                            if e.get("cihaz") in kotu])}
            else:
                self._yaz("%s: %d cihazin bitis adimi hala olmadi, "
                          "vazgecildi" % (ad, len(kotu)))
        return dict(sonuc, baslik=baslik, adimlar=adimlar)

    def _tekrar_dene(self, tek):
        """Sure dolunca olmayan bitis adimlarinin yeniden denemesi ->
        vaktine kalan sn | None."""
        with self._kilit:
            b = self._bitis_tekrar
            if b is None:
                return None
            if tek < b["tek"]:
                return b["tek"] - tek
        if not self._izin_var():
            return DONGU_SN
        with self._kilit:
            if self._bitis_tekrar is not b:
                return None             # o arada yeni mod basladi
            self._bitis_tekrar = None
        self._bitis_calistir(b["ad"], b["baslik"], b["rutin"], True,
                             b["sira"])
        return None

    # --- tik: sure + dongu ---

    def tik(self, rutinler=None):
        """Zamanlayicinin her tikinde: suresi dolan modu bitirir, dongu
        vakti geldiyse isletir -> bir sonraki ise kalan sn | None (is yok).
        Hata firlatmaz."""
        try:
            return self._tik(self._rutinler() if rutinler is None
                             else rutinler)
        except Exception:
            self._yaz("tik hatasi:\n" + traceback.format_exc())
            return None

    def _tik(self, rutinler):
        simdi, tek = self._saat(), self._sayac()
        with self._kilit:
            if not self._yuklendi:
                if not self._modlu(rutinler):
                    return None         # diske dokunma
                self._yukle()
            mod = self._mod
        kalanlar = [self._tekrar_dene(tek)]
        if mod is not None:
            kalanlar.append(self._mod_tik(mod, rutinler, simdi, tek))
        kalanlar = [k for k in kalanlar if k is not None]
        return max(0.0, min(kalanlar)) if kalanlar else None

    def _mod_tik(self, mod, rutinler, simdi, tek):
        if not self._izin_var():
            return DONGU_SN
        with self._kilit:
            if self._mod is not mod:
                return None
            if simdi < mod["basladi"]:
                # Saat geri alinmis: mod, gozlenen sureden uzun surmesin.
                mod["bitis"] -= mod["basladi"] - simdi
                mod["basladi"] = simdi
                self._kaydet()
            doldu = simdi >= mod["bitis"]
            if doldu:
                self._mod = None
                self._kaydet()
        if doldu:
            self._bitis_kostur(mod, "sure doldu", tekrar=True)
            with self._kilit:
                b = self._bitis_tekrar
            return None if b is None else max(0.0, b["tek"] - self._sayac())
        if self._dongu_tek is None or tek >= self._dongu_tek:
            self._dongu_tek = tek + DONGU_SN
            self._dongu(mod, rutinler)
        return min(mod["bitis"] - simdi, self._dongu_tek - tek)

    def _dongu(self, mod, rutinler):
        ayar = self._ayar(mod, rutinler)
        if ayar is None or self._cihaz_eylem is None:
            return
        for kural in ayar["surekli"]:
            cihaz = kural["cihaz"]
            with self._is_kilidi:
                with self._kilit:
                    if self._mod is not mod:
                        return          # o arada bitti / yeniden basladi
                    hal = dict(mod["dongu"].get(cihaz) or _yeni_hal())
                try:
                    yeni = self._dongu_adimi(mod, kural, hal)
                except Exception:
                    self._yaz("%s: dongu patladi:\n%s"
                              % (cihaz, traceback.format_exc()))
                    continue
                if yeni is None:
                    continue
                with self._kilit:
                    if self._mod is mod:
                        mod["dongu"][cihaz] = yeni
                        self._kaydet()

    def _birak(self, cihaz, hal, neden):
        self._yaz("%s: %s; mod bitene dek birakildi" % (cihaz, neden))
        return dict(hal, hal=BIRAKILDI, yarim=False, hedef=None)

    def _dongu_adimi(self, mod, kural, hal):
        """Tek cihaz, tek tur -> yeni hal (degistiyse) | None. Cihaza
        gidebilecek iki yazma: `mod uyku`, `fan_hizi <ust_kademe>`."""
        cihaz = kural["cihaz"]
        ust = min(kural["ust_kademe"], rutin_.KADEME_SINIRI)
        if hal["hal"] == BIRAKILDI:
            return None
        try:
            durum = self._cihaz_eylem(cihaz, "durum")
        except Exception as hata:
            self._bir_kez(("oku", cihaz), "%s: durumu okunamadi, tur atlandi "
                          "(%s)" % (cihaz, str(hata) or type(hata).__name__))
            return None
        self._yazilan.pop(("oku", cihaz), None)
        if not isinstance(durum, dict) or durum.get("acik") is not True:
            return None                 # kapali cihaza dokunulmaz
        eski = dict(hal)
        okunan, kademe = durum.get("mod"), durum.get("fan_hizi")
        kademe = kademe if _tam(kademe) else None
        if not hal["yarim"]:
            neden = None
            if hal["hal"] == YENI:
                if okunan == UYKU:
                    hal.update(hal=UYKU, kademe=None)
                elif (okunan == ELLE and kademe is not None
                      and 1 <= kademe <= ust):
                    hal.update(hal=ELLE, kademe=kademe)
                else:
                    neden = "baslangicta sinirin disinda"
            elif hal["hal"] == UYKU:
                if okunan != UYKU:
                    neden = "elle degistirilmis"
            elif okunan != ELLE or (kademe is not None
                                    and kademe != hal["kademe"]):
                neden = "elle degistirilmis"
            if neden:
                return self._birak(cihaz, hal, "%s (mod %s, kademe %s)" % (
                    neden, str(okunan)[:20], kademe))
        pm = durum.get("hava_kalitesi")
        if not _sayi(pm):
            return hal if hal != eski else None
        if pm >= kural["kirli"]:
            hedef = ELLE
        elif pm <= kural["temiz"]:
            hedef = UYKU
        elif hal["yarim"]:
            hedef = hal["hedef"]        # yarim kalan yazma tamamlanir
        else:
            return hal if hal != eski else None     # arada: oldugu gibi kal
        hedef_kademe = ust if hedef == ELLE else None
        if not hal["yarim"] and (hal["hal"], hal["kademe"]) == (
                hedef, hedef_kademe):
            return hal if hal != eski else None
        with self._kilit:
            if self._mod is not mod:
                return None             # okurken mod bitti: yazma
        try:
            if hedef == UYKU:
                self._cihaz_eylem(cihaz, "mod", UYKU)
            else:
                self._cihaz_eylem(cihaz, "fan_hizi", ust)
        except Exception as hata:
            hal.update(yarim=True, hedef=hedef, hata=hal["hata"] + 1)
            self._yaz("%s: yazilamadi (%s), %d/%d" % (
                cihaz, str(hata) or type(hata).__name__, hal["hata"],
                HATA_SINIRI))
            if hal["hata"] >= HATA_SINIRI:
                return self._birak(cihaz, hal, "ust uste %d yazma hatasi"
                                   % HATA_SINIRI)
            return hal
        hal.update(hal=hedef, kademe=hedef_kademe, yarim=False, hedef=None,
                   hata=0)
        self._yaz("%s: PM2.5 %s -> %s" % (
            cihaz, pm, "uyku" if hedef == UYKU else "kademe %d" % ust))
        return hal
