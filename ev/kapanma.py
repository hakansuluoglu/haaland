"""Kapanma zamanlayicisi: "N dakika sonra kapat" — cihazdan bagimsiz.

Klimada cihazin kendi uyku zamanlayicisi calismiyor (Sleep_1 tutmadi):
zamanlayici sunucuda yasar. Yalniz `kapat` eylemi olan her
cihaz icin calisir (TV de kullanabilir); bugun yalniz klima yapragi acar.

Sozlesme (testi: tests/test_kapanma.py):

  Kurmak     kur(kimlik, dakika): 1-720 tam dakika; ayni cihazda yenisi
             eskisini degistirir. ozet(kimlik) -> {"sure_dk", "kalan_sn"}
             | None. Kalan sure SUNUCUNUN saatiyle hesaplanir; panel bitis
             saatini kendi saatine ekler (telefonun saati kaymis olsa da
             halka ve "02.30'da" dogru cikar).
  Vakit      tik() vakti gelen cihazin once durumunu sorar: zaten kapaliysa
             komut gondermez (gece 02.30'da bos bir bip olmasin), yalniz
             siler; okunamazsa yine `kapat` der. Kapatma hata verirse kayit
             kalir, YENIDEN_DENEME_SN sonra yeniden denenir. Servis
             kapaliyken vakti gecen kayit GEC_KALMA_SN icinde acilirsa
             calisir; daha gec kalmissa atilir (sabah surpriz kapanma yok).
  Izin       izin(kimlik) False iken (sunucu ev aginda degil) o cihaza hic
             dokunulmaz; kayit bekler.
  Kendiliginden iptal
             Cihaz baska yoldan (kumanda, ses, rutin, panelin guc dugmesi)
             kapatilirsa kayit silinir: sunucu her taze durum okumasini
             gozlem()'e verir, kapat eylemi gecince iptal() cagirir; tik()
             de aktif kayit varken cihazi YOKLAMA_SN'de bir yoklar. Kurulduktan
             sonraki GOZLEM_ESIGI_SN icinde gelen "kapali" okumasi sayilmaz:
             "bu modda ac" ile hemen ardindan kurulan zamanlayici, cihazin
             birkac saniye eski kalan durumuyla kendini silmesin.
  Dosya      kapanma.json, zamanlayici.json ile ayni klasor
             (HAALAND_DURUM_DIZINI > XDG_STATE_HOME > ~/.local/state, alt
             klasor haaland; kurulum/kur.sh kurulumunda
             /var/lib/haaland/.local/state/haaland —
             kod klasoru DEGIL, guncelleme dokunmaz). Atomik yazilir;
             yazilamazsa bellekte surer (yeniden baslayinca kaybolur).
             dosya=None: yalniz bellek (testler, onizleme). Kayit yokken
             diske dokunulmaz.
"""
import json
import math
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from ev import zamanlayici

DOSYA_ADI = "kapanma.json"
EN_AZ_DK, EN_COK_DK = 1, 720
TIK_SN = 5                  # dongu bu aralikla bakar
GOZLEM_ESIGI_SN = 20        # kurulduktan sonra "kapali" okumasi sayilmaz
YOKLAMA_SN = 60             # aktif kayit varken cihaz en cok bu aralikla sorulur
YENIDEN_DENEME_SN = 30      # kapatma hata verdiyse
GEC_KALMA_SN = 30 * 60      # vakti bu kadar gecmisse calismaz, atilir


def _stderr(satir):
    print(satir, file=sys.stderr, flush=True)


def durum_dosyasi(ortam=os.environ, ev_dizini=None):
    """kapanma.json'un yolu — zamanlayici.json ile ayni klasor."""
    return zamanlayici.durum_dosyasi(ortam, ev_dizini).with_name(DOSYA_ADI)


def _sayi(deger):
    return (isinstance(deger, (int, float)) and not isinstance(deger, bool)
            and math.isfinite(deger))


def dakika_denetle(dakika):
    """Gecerli dakika -> int; degilse ValueError (mesaj kullaniciya gider)."""
    if (not isinstance(dakika, int) or isinstance(dakika, bool)
            or not EN_AZ_DK <= dakika <= EN_COK_DK):
        raise ValueError("süre %d–%d dakika arasında tam sayı olmalı"
                         % (EN_AZ_DK, EN_COK_DK))
    return dakika


class Kapanma:
    def __init__(self, dosya=None, saat=time.time, gunluk=_stderr):
        self._dosya = Path(dosya) if dosya else None
        self._saat, self._gunluk = saat, gunluk
        self._kilit = threading.Lock()
        self._kayitlar = {}     # kimlik -> {"bitis", "sure_dk", "kuruldu"}
        self._son_yoklama = {}  # kimlik -> saat (tik'in kendi okumasi)
        self._son_deneme = {}   # kimlik -> saat (basarisiz kapatma)
        self._oku()

    # --- dosya ---

    def _oku(self):
        if self._dosya is None or not self._dosya.exists():
            return
        try:
            ham = json.loads(self._dosya.read_text(encoding="utf-8"))
            kayitlar = ham.get("kapanmalar") if isinstance(ham, dict) else None
        except (OSError, ValueError) as hata:
            self._gunluk("kapanma: dosya okunamadi (%s); bos baslandi" % hata)
            return
        for kimlik, k in (kayitlar or {}).items():
            if (isinstance(kimlik, str) and isinstance(k, dict)
                    and _sayi(k.get("bitis")) and _sayi(k.get("kuruldu"))
                    and isinstance(k.get("sure_dk"), int)):
                self._kayitlar[kimlik] = {"bitis": float(k["bitis"]),
                                          "sure_dk": k["sure_dk"],
                                          "kuruldu": float(k["kuruldu"])}

    def _yaz(self):
        if self._dosya is None:
            return
        metin = json.dumps({"kapanmalar": self._kayitlar}, indent=1) + "\n"
        try:
            self._dosya.parent.mkdir(parents=True, exist_ok=True)
            gecici = self._dosya.with_name(self._dosya.name + ".yeni")
            gecici.write_text(metin, encoding="utf-8")
            os.replace(gecici, self._dosya)
        except OSError as hata:
            self._gunluk("kapanma: dosya yazilamadi (%s); kayit yalniz "
                         "bellekte" % hata)

    # --- kurma / okuma ---

    def kur(self, kimlik, dakika):
        dakika = dakika_denetle(dakika)
        simdi = self._saat()
        with self._kilit:
            self._kayitlar[kimlik] = {"bitis": simdi + dakika * 60,
                                      "sure_dk": dakika, "kuruldu": simdi}
            self._son_yoklama[kimlik] = simdi
            self._son_deneme.pop(kimlik, None)
            self._yaz()
        # Yanit kurulan sure: saati yeniden okumak yogun makinede 1799 der
        return {"sure_dk": dakika, "kalan_sn": dakika * 60}

    def iptal(self, kimlik):
        with self._kilit:
            if self._kayitlar.pop(kimlik, None) is None:
                return False
            self._son_yoklama.pop(kimlik, None)
            self._son_deneme.pop(kimlik, None)
            self._yaz()
            return True

    def ozet(self, kimlik):
        with self._kilit:
            k = self._kayitlar.get(kimlik)
            if k is None:
                return None
            return {"sure_dk": k["sure_dk"],
                    "kalan_sn": max(0, int(round(k["bitis"] - self._saat())))}

    def kimlikler(self):
        with self._kilit:
            return sorted(self._kayitlar)

    def gozlem(self, kimlik, durum):
        """Cihazin taze durumu: kapali gorunuyorsa (esik sonrasi) kayit
        silinir."""
        if not isinstance(durum, dict) or durum.get("acik") is not False:
            return
        with self._kilit:
            k = self._kayitlar.get(kimlik)
            if k is None or self._saat() - k["kuruldu"] < GOZLEM_ESIGI_SN:
                return
        if self.iptal(kimlik):
            self._gunluk("kapanma: %s baska yoldan kapatilmis; zamanlayici "
                         "silindi" % kimlik)

    # --- dongu ---

    def tik(self, kapat, durum_oku, izin=None):
        """kapat(kimlik); durum_oku(kimlik) -> durum dict | None;
        izin(kimlik) -> bool (verilmezse hep evet)."""
        for kimlik in self.kimlikler():
            try:
                self._tek(kimlik, kapat, durum_oku, izin)
            except Exception:       # tek cihaz donguyu oldurmesin
                traceback.print_exc(file=sys.stderr)

    def _oku_guvenli(self, durum_oku, kimlik):
        try:
            return durum_oku(kimlik)
        except Exception:
            return None

    def _tek(self, kimlik, kapat, durum_oku, izin):
        with self._kilit:
            k = self._kayitlar.get(kimlik)
            if k is None:
                return
            k = dict(k)
        if izin is not None and not izin(kimlik):
            return
        simdi = self._saat()
        if simdi < k["bitis"]:
            son = self._son_yoklama.get(kimlik, k["kuruldu"])
            if simdi - son >= YOKLAMA_SN:
                self._son_yoklama[kimlik] = simdi
                self.gozlem(kimlik, self._oku_guvenli(durum_oku, kimlik))
            return
        if simdi - k["bitis"] > GEC_KALMA_SN:
            self.iptal(kimlik)
            self._gunluk("kapanma: %s icin vakit cok gecmis; calistirilmadi"
                         % kimlik)
            return
        son = self._son_deneme.get(kimlik)
        if son is not None and simdi - son < YENIDEN_DENEME_SN:
            return
        durum = self._oku_guvenli(durum_oku, kimlik)
        if isinstance(durum, dict) and durum.get("acik") is False:
            self.iptal(kimlik)
            return
        try:
            kapat(kimlik)
        except Exception as hata:
            self._son_deneme[kimlik] = simdi
            self._gunluk("kapanma: %s kapatilamadi (%s: %s); yeniden "
                         "denenecek" % (kimlik, type(hata).__name__, hata))
            return
        self.iptal(kimlik)
        self._gunluk("kapanma: %s zamanlayiciyla kapatildi" % kimlik)


class Dongu:
    def __init__(self, kapanma, kapat, durum_oku, izin=None, tik_sn=TIK_SN):
        self._dur = threading.Event()
        self._is = threading.Thread(
            target=self._calis, args=(kapanma, kapat, durum_oku, izin, tik_sn),
            name="kapanma", daemon=True)
        self._is.start()

    def _calis(self, kapanma, kapat, durum_oku, izin, tik_sn):
        while not self._dur.wait(tik_sn):
            try:
                kapanma.tik(kapat, durum_oku, izin)
            except Exception:
                traceback.print_exc(file=sys.stderr)

    def durdur(self):
        self._dur.set()
        self._is.join(timeout=2)


def baslat(kapanma, kapat, durum_oku, izin=None, tik_sn=TIK_SN):
    """Arka plan dongusu (duvar saatiyle; rutin zamanlayicisindan ayri:
    EV_ZAMANLAYICI=0 iken de calisir)."""
    return Dongu(kapanma, kapat, durum_oku, izin, tik_sn)
