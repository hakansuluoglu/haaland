"""Oda krokisi cizici: bir odanin TARIFINDEN (JSON) sunucunun okudugu iki
dosyayi uretir. Kod degistirmeden her oda cizilir.

    ev/<oda>/<oda>-kroki-cihazlar.json   TARIF (sen yazarsin): oda olculeri,
                                         kapi, pencere, esya, bolge, cihaz
      -> ev/<oda>/<oda>-plan.svg         ustten cizim (sunucu okur)
      -> ev/<oda>/<oda>-cihazlar.json    cihaz listesi (sunucu okur)

Kullanim (depo kokunden):
    python -m ev.arac.kroki_ciz --yeni "Çalışma odası" --olcu 420x310
    python -m ev.arac.kroki_ciz ev/calisma_odasi/calisma_odasi-kroki-cihazlar.json
    python -m ev.arac.kroki_ciz TARIF --onizleme          # + <oda>-ustten.svg/.png
    python -m ev.arac.kroki_ciz TARIF --cikti KLASOR --oda salon
                                    # baska klasore, baska oda kimligiyle
    python -m ev.panel_demo --salon KLASOR
                                    # sahte evde bak: cizim kendi oda
                                    # kimligiyle (dosya adlarindan) gorunur

Ornek tarif: ev/salon/salon-kroki-cihazlar.ornek.json (uydurma bir oda).

Tarif (olculer SANTIMETRE; x saga, y asagi; ustten bakis):
  oda        {"ad": "Salon", "en": 520, "boy": 380}             dikdortgen
             {"ad": "Salon", "koseler": [[0,0],[520,0],...]}    cokgen (L vb.)
             "duvar": kalinlik (varsayilan 12). Olculer IC olcudur: duvar
             cizginin DISINA cizilir.
  kapilar    [{"bas": [x,y], "son": [x,y]}]  iki ucu ayni duvarin ustunde.
             "tur": "kapi" (kanatli, varsayilan) | "surgulu" (camli/balkon)
             | "aciklik" (kanatsiz gecit); "mentese": "bas" | "son";
             "acilis": "ic" | "dis"
  pencereler [{"bas": [x,y], "son": [x,y]}]
  esyalar    [{"tur": ..., "x", "y", "en", "boy"}]  x,y = sol ust kose.
             tur: kutu, kanepe, koltuk, yatak, masa, sandalye, dolap, hali,
             bitki. "sirt": arkasi hangi kenarda (ust | alt | sol | sag);
             "sekil": "yuvarlak" (kutu, masa, hali); "aci": derece (ortasi
             etrafinda); "ton": acik | orta | koyu; "renk": ahsap, sari,
             yesil, mavi, kirmizi; "ad": yalniz --onizleme ciziminde yazar
  bolgeler   [{"id", "ad", "cihazlar": [kroki kimlikleri]}]     istege bagli
  cihazlar   [{"id", "ad", "tur", "x", "y"}]  "ozel": true = misafire
             gosterilmez. Numara sirayla verilir, `ozel` olanlar sona gider.
  "not" ve "_" ile baslayan anahtarlar serbest nottur, cikti dosyalarina
  GIRMEZ.

Cizim panelin kurallarina gore yapilir (ev/kroki.py + panel.html):
  - Renk gecmez, TON gecer: zemin 1, esyalar 2-4, duvar 5. Ton 0 (beyaz)
    panelde gorunmez; dolgusu yazilmamis sekil en koyu tonla dolar — her
    sekle dolgu yazilir.
  - Panel yaziyi gostermez ama sunucu herkese yollar: taban cizimde yazi
    YOKTUR (esya ve cihaz adlari yalniz --onizleme cizimindedir).
  - Cihaz isareti ust duzeyde, donusumsuz <g id="cihaz-<id>"> grubudur;
    panel isareti kendi cizer, yerini bu gruptan alir.
  - Isik havuzlari cizim biriminde 70-170 yaricaplidir: birim cm olmali.

Bozuk tarifte hicbir dosya yazilmaz; hata tarifteki anahtar yoluyla soylenir
("esyalar[2].en: ..."). Yazdiktan sonra cizim sunucunun okuyucusundan
(kroki.yukle) gecirilir ve ev/cihazlar.json varsa "kroki" alanlariyla
eslesme raporu basilir. Yalniz standart kutuphane; aga ve cihaza dokunmaz.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from ev import kimlik, kroki

KOK = Path(__file__).resolve().parent.parent          # ev/
KAYNAK_EKI = "-kroki-cihazlar.json"
URETILDI = "URETILDI"
DUVAR = 12                    # varsayilan duvar kalinligi (cm)
DUVAR_ARALIGI = (4, 40)
OLCU_ARALIGI = (50, 5000)     # oda kenari (cm): 4 yazan metre yazmistir
KOSE_SINIRI = 200             # "points" ozelligi 4000 karakteri asmasin
ESYA_SINIRI = 150
ACIKLIK_SINIRI = 40
OTURTMA_PAYI = 3              # kapi/pencere ucu duvardan en cok bu kadar uzak
EN_KISA_ACIKLIK = 10
KENAR_PAYI = 30               # cizimin oda cevresindeki boslugu

ESYA_TURLERI = ("kutu", "kanepe", "koltuk", "yatak", "masa", "sandalye",
                "dolap", "hali", "bitki")
YONLU_TURLER = {"kanepe", "koltuk", "yatak", "sandalye"}
YUVARLAK_OLABILEN = {"kutu", "masa", "hali"}
KENARLAR = ("ust", "alt", "sol", "sag")
TONLAR = {"acik": 2, "orta": 3, "koyu": 4}
RENKLER = {"ahsap": 30, "sari": 48, "yesil": 105, "mavi": 208, "kirmizi": 6}
KAPI_TURLERI = ("kapi", "surgulu", "aciklik")
# Panelin simgesini bildigi turler (panel.html TUR_IKONU); oburu genel simge.
CIHAZ_TURLERI = ("isik", "tv", "ses", "soundbar", "oyun", "klima",
                 "temizleyici", "supurge", "kahve", "kamera", "priz", "diger")
_VARSAYILAN_TON = {"hali": "acik", "yatak": "acik"}
_VARSAYILAN_RENK = {"bitki": "yesil"}

_KIMLIK = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_ODA_KIMLIGI = re.compile(r"^[a-z0-9_]{1,30}$")
_OLCU = re.compile(r"^(\d{2,4})x(\d{2,4})$")

# Parlaklik hedefleri: kroki.TON_ESIKLERI araliklarinin ortasi.
_PARLAKLIK = {1: 0.945, 2: 0.83, 3: 0.655, 4: 0.45, 5: 0.18}
_NOTR = (36, 0.07)            # ilik gri: renk ipucu tasimaz (fark < 0.14)
_DOYGUNLUK = 0.26             # adli renkler: "soluk" renk ipucu
YAZI = "-apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif"
ISARET_RENGI = {"isik": "#E39A1B", "tv": "#3D6BFF", "ses": "#5B7BE0",
                "soundbar": "#5B7BE0", "oyun": "#7A5CFF", "klima": "#13A3B8",
                "temizleyici": "#2E9E62", "supurge": "#8A6A4F",
                "kahve": "#8C5A2B", "kamera": "#C2476B"}
ISARET_YARICAPI = 10


class TarifHatasi(Exception):
    """Tarif cizilemez. hatalar: ["anahtar yolu: neden", ...]."""

    def __init__(self, hatalar):
        super().__init__("\n".join(hatalar))
        self.hatalar = list(hatalar)


# --- renk ---

def renk(ton, ad=None):
    """Sunucuda `ton`a (1..5) dusen "#rrggbb". ad: RENKLER'den biri (renk
    ipucu tasir) ya da None (notr ilik gri)."""
    aci, fark = (RENKLER[ad], _DOYGUNLUK) if ad else _NOTR
    h = (aci % 360) / 60.0
    x = fark * (1 - abs(h % 2 - 1))
    k, y, m = ((fark, x, 0), (x, fark, 0), (0, fark, x), (0, x, fark),
               (x, 0, fark), (fark, 0, x))[int(h) % 6]
    taban = _PARLAKLIK[ton] - (0.299 * k + 0.587 * y + 0.114 * m)
    taban = min(max(taban, 0.0), 1.0 - fark)
    return "#%02X%02X%02X" % tuple(int(round((v + taban) * 255))
                                    for v in (k, y, m))


ZEMIN = renk(1)
DUVAR_RENGI = renk(5)
KENAR = renk(4)
SILIK = renk(3)
CAM = renk(3, "mavi")


# --- SVG parcalari (her sekil dolgusunu acikca yazar) ---

def _f(v):
    s = ("%.2f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _cizgi_oz(cizgi, kalinlik, ek):
    oz = ' stroke="%s" stroke-width="%s"' % (cizgi, _f(kalinlik)) if cizgi else ""
    return oz + (" " + ek if ek else "")


def _dikdortgen(x, y, en, boy, dolgu, cizgi=None, kalinlik=1.4, kose=0, ek=""):
    return ('<rect x="%s" y="%s" width="%s" height="%s"%s fill="%s"%s/>'
            % (_f(x), _f(y), _f(en), _f(boy),
               ' rx="%s"' % _f(kose) if kose else "", dolgu,
               _cizgi_oz(cizgi, kalinlik, ek)))


def _elips(x, y, en, boy, dolgu, cizgi=None, kalinlik=1.4, ek=""):
    """(x, y, en, boy) kutusuna oturan elips."""
    return ('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"%s/>'
            % (_f(x + en / 2), _f(y + boy / 2), _f(en / 2), _f(boy / 2), dolgu,
               _cizgi_oz(cizgi, kalinlik, ek)))


def _cizgi(a, b, cizgi, kalinlik=1.2, ek=""):
    return ('<line x1="%s" y1="%s" x2="%s" y2="%s" fill="none"%s/>'
            % (_f(a[0]), _f(a[1]), _f(b[0]), _f(b[1]),
               _cizgi_oz(cizgi, kalinlik, ek)))


def _noktalar(noktalar):
    return " ".join("%s,%s" % (_f(x), _f(y)) for x, y in noktalar)


def _cokgen(noktalar, dolgu, cizgi=None, kalinlik=1.4, ek=""):
    return ('<polygon points="%s" fill="%s"%s/>'
            % (_noktalar(noktalar), dolgu, _cizgi_oz(cizgi, kalinlik, ek)))


def _yazi(x, y, metin, boy=11, dolgu="#555555", hiza="middle", kalin=False,
          aci=0):
    donus = ' transform="rotate(%s %s %s)"' % (_f(aci), _f(x), _f(y)) if aci else ""
    return ('<text x="%s" y="%s" font-size="%s" fill="%s" text-anchor="%s"%s%s>'
            "%s</text>" % (_f(x), _f(y), _f(boy), dolgu, hiza,
                           ' font-weight="700"' if kalin else "", donus,
                           escape(str(metin))))


# --- geometri ---

def _topla(a, b, carpan=1.0):
    return (a[0] + b[0] * carpan, a[1] + b[1] * carpan)


def _alan(koseler):
    """Isaretli alan: ekran koordinatinda (y asagi) saat yonu > 0."""
    return sum(a[0] * b[1] - b[0] * a[1]
               for a, b in zip(koseler, koseler[1:] + koseler[:1])) / 2.0


def _kenarlar(koseler):
    return list(zip(koseler, koseler[1:] + koseler[:1]))


def _kesisir(p, q, r, s):
    """pq ile rs (uc paylasmayan) parcalari kesisiyor mu?"""
    def yon(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return (v > 1e-9) - (v < -1e-9)
    return (yon(p, q, r) != yon(p, q, s) and yon(r, s, p) != yon(r, s, q))


def _izdusum(nokta, a, b):
    """nokta'nin ab parcasina izdusumu -> (t 0..1, uzaklik)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    boy2 = dx * dx + dy * dy
    t = ((nokta[0] - a[0]) * dx + (nokta[1] - a[1]) * dy) / boy2
    t = min(max(t, 0.0), 1.0)
    return t, math.hypot(nokta[0] - (a[0] + t * dx), nokta[1] - (a[1] + t * dy))


def _icinde(nokta, koseler, pay=0.0):
    """Nokta cokgenin icinde ya da kenarina `pay` kadar yakin mi?"""
    if any(_izdusum(nokta, a, b)[1] <= pay for a, b in _kenarlar(koseler)):
        return True
    x, y = nokta
    ic = False
    for a, b in _kenarlar(koseler):
        if (a[1] > y) != (b[1] > y):
            if x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                ic = not ic
    return ic


def _sinirla(v, alt, ust):
    return min(max(v, alt), ust)


# --- tarifi okuma / dogrulama ---

def _sayi(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v if math.isfinite(v) else None


def _nokta(v):
    if (isinstance(v, (list, tuple)) and len(v) == 2
            and _sayi(v[0]) is not None and _sayi(v[1]) is not None):
        return (float(v[0]), float(v[1]))
    return None


def _metin(v):
    if not isinstance(v, str):
        return None
    v = " ".join(v.split())
    return v if 0 < len(v) <= kroki.METIN_SINIRI else None


class _Okuyucu:
    """Tarifi dogrular; hatalari ve uyarilari biriktirir (ilk hatada durmaz
    ki hepsi bir kosuda duzeltilebilsin)."""

    def __init__(self):
        self.hatalar, self.uyarilar = [], []

    def hata(self, yol, neden):
        self.hatalar.append("%s: %s" % (yol, neden))

    def uyari(self, yol, neden):
        self.uyarilar.append("%s: %s" % (yol, neden))

    def anahtarlar(self, yol, nesne, izinli):
        """Yazim hatasi sessizce yok sayilmasin: bilinmeyen anahtar hatadir."""
        for anahtar in nesne:
            if (anahtar not in izinli and anahtar != "not"
                    and not str(anahtar).startswith("_")):
                self.hata("%s.%s" % (yol, anahtar) if yol else str(anahtar),
                          "bilinmeyen anahtar; geçerli: " + ", ".join(izinli))

    def liste(self, tarif, anahtar, sinir):
        deger = tarif.get(anahtar, [])
        if not isinstance(deger, list):
            self.hata(anahtar, "liste olmalı ([...])")
            return []
        if len(deger) > sinir:
            self.hata(anahtar, "en çok %d giriş olabilir (%d var)"
                      % (sinir, len(deger)))
            return []
        return deger

    def secenek(self, yol, nesne, anahtar, secenekler, varsayilan):
        deger = nesne.get(anahtar, varsayilan)
        if deger not in secenekler:
            self.hata("%s.%s" % (yol, anahtar), "%s bilinmiyor; geçerli: %s"
                      % (json.dumps(deger, ensure_ascii=False),
                         ", ".join(s for s in secenekler if s)))
            return varsayilan
        return deger

    # oda

    def oda(self, tarif):
        oda = tarif.get("oda")
        if not isinstance(oda, dict):
            self.hata("oda", 'nesne olmalı: {"ad": ..., "en": ..., "boy": ...}')
            return None
        self.anahtarlar("oda", oda, ("ad", "en", "boy", "koseler", "duvar"))
        ad = _metin(oda.get("ad"))
        if ad is None:
            self.hata("oda.ad", "odanın görünen adı gerekli (1-%d karakter)"
                      % kroki.METIN_SINIRI)
        duvar = oda.get("duvar", DUVAR)
        if (_sayi(duvar) is None
                or not DUVAR_ARALIGI[0] <= duvar <= DUVAR_ARALIGI[1]):
            self.hata("oda.duvar", "duvar kalınlığı %d-%d cm arası bir sayı "
                      "olmalı" % DUVAR_ARALIGI)
            duvar = DUVAR
        koseler = self._koseler(oda)
        if koseler is None:
            return None
        if _alan(koseler) < 0:
            koseler = koseler[::-1]       # hep saat yonu: dis normal belli
        return {"ad": ad or "", "duvar": duvar, "koseler": koseler}

    def _koseler(self, oda):
        if "koseler" in oda:
            if "en" in oda or "boy" in oda:
                self.hata("oda", '"koseler" ile "en"/"boy" birlikte yazılmaz')
                return None
            ham = oda["koseler"]
            if not isinstance(ham, list) or len(ham) < 3:
                self.hata("oda.koseler", "en az üç köşe gerekli: [[x, y], ...]")
                return None
            if len(ham) > KOSE_SINIRI:
                self.hata("oda.koseler", "en çok %d köşe olabilir (%d var)"
                          % (KOSE_SINIRI, len(ham)))
                return None
            koseler = []
            for n, k in enumerate(ham):
                nokta = _nokta(k)
                if nokta is None:
                    self.hata("oda.koseler[%d]" % n, "[x, y] sayı çifti olmalı")
                    return None
                koseler.append(nokta)
            return self._kose_denetimi(koseler)
        if "en" not in oda and "boy" not in oda:
            self.hata("oda", '"en" ve "boy" (dikdörtgen) ya da "koseler" '
                      "(çokgen) gerekli")
            return None
        olculer = []
        for anahtar in ("en", "boy"):
            v = _sayi(oda.get(anahtar))
            if v is None or not OLCU_ARALIGI[0] <= v <= OLCU_ARALIGI[1]:
                self.hata("oda." + anahtar, "%d-%d cm arası bir sayı olmalı; "
                          "ölçüler santimetredir (4 m = 400)" % OLCU_ARALIGI)
                return None
            olculer.append(float(v))
        en, boy = olculer
        return [(0.0, 0.0), (en, 0.0), (en, boy), (0.0, boy)]

    def _kose_denetimi(self, koseler):
        kenarlar = _kenarlar(koseler)
        if any(math.hypot(b[0] - a[0], b[1] - a[1]) < 1 for a, b in kenarlar):
            self.hata("oda.koseler", "art arda iki köşe aynı noktada")
            return None
        if abs(_alan(koseler)) < 1:
            self.hata("oda.koseler", "köşeler bir alan çevirmiyor (aynı "
                      "doğru üstünde)")
            return None
        n = len(kenarlar)
        for i in range(n):
            for j in range(i + 2, n):
                if i == 0 and j == n - 1:
                    continue              # komsu kenarlar (bastan sona)
                if _kesisir(*kenarlar[i], *kenarlar[j]):
                    self.hata("oda.koseler", "duvarlar birbirini kesiyor "
                              "(köşe %d-%d ile %d-%d); köşeleri duvar boyunca "
                              "sırayla yaz" % (i, (i + 1) % n, j, (j + 1) % n))
                    return None
        xs, ys = [k[0] for k in koseler], [k[1] for k in koseler]
        for ad, kenar in (("eni", max(xs) - min(xs)),
                          ("boyu", max(ys) - min(ys))):
            if not OLCU_ARALIGI[0] <= kenar <= OLCU_ARALIGI[1]:
                self.hata("oda.koseler", "odanın %s %s cm çıkıyor; %d-%d cm "
                          "arası olmalı, ölçüler santimetredir (4 m = 400)"
                          % ((ad, _f(kenar)) + OLCU_ARALIGI))
                return None
        return koseler

    # kapi, pencere

    def aciklik(self, yol, giris, oda, pencere):
        if not isinstance(giris, dict):
            self.hata(yol, 'nesne olmalı: {"bas": [x, y], "son": [x, y]}')
            return None
        self.anahtarlar(yol, giris, ("bas", "son") if pencere else
                        ("bas", "son", "tur", "mentese", "acilis"))
        uclar = []
        for anahtar in ("bas", "son"):
            nokta = _nokta(giris.get(anahtar))
            if nokta is None:
                self.hata("%s.%s" % (yol, anahtar), "[x, y] sayı çifti olmalı")
                return None
            uclar.append(nokta)
        en_iyi = None
        for n, (a, b) in enumerate(_kenarlar(oda["koseler"])):
            (t1, u1), (t2, u2) = _izdusum(uclar[0], a, b), _izdusum(uclar[1], a, b)
            if en_iyi is None or max(u1, u2) < en_iyi[0]:
                en_iyi = (max(u1, u2), n, a, b, t1, t2)
        uzaklik, n, a, b, t1, t2 = en_iyi
        if uzaklik > OTURTMA_PAYI:
            self.hata(yol, "iki ucu da aynı duvarın üstünde olmalı (en yakın "
                      "duvar [%s, %s] → [%s, %s], uzaklık %s cm)"
                      % (_f(a[0]), _f(a[1]), _f(b[0]), _f(b[1]), _f(uzaklik)))
            return None
        boy = math.hypot(b[0] - a[0], b[1] - a[1])
        if abs(t2 - t1) * boy < EN_KISA_ACIKLIK:
            self.hata(yol, "genişliği %d cm'den az (iki uç aynı duvar "
                      "üstünde ayrı noktalar olmalı)" % EN_KISA_ACIKLIK)
            return None
        yon = ((b[0] - a[0]) / boy, (b[1] - a[1]) / boy)
        sonuc = {"yol": yol, "kenar": n, "aralik": tuple(sorted((t1 * boy,
                                                                 t2 * boy))),
                 "bas": _topla(a, yon, t1 * boy), "son": _topla(a, yon, t2 * boy),
                 "dis": (yon[1], -yon[0]),    # saat yonunde dis normal
                 "tur": "pencere"}
        if not pencere:
            sonuc["tur"] = self.secenek(yol, giris, "tur", KAPI_TURLERI, "kapi")
            sonuc["mentese"] = self.secenek(yol, giris, "mentese",
                                            ("bas", "son"), "bas")
            sonuc["acilis"] = self.secenek(yol, giris, "acilis",
                                           ("ic", "dis"), "ic")
        return sonuc

    def aciklik_cakismalari(self, acikliklar):
        for i, a in enumerate(acikliklar):
            for b in acikliklar[i + 1:]:
                if (a["kenar"] == b["kenar"]
                        and a["aralik"][0] < b["aralik"][1] - 0.5
                        and b["aralik"][0] < a["aralik"][1] - 0.5):
                    self.hata(b["yol"], "%s ile üst üste biniyor"
                              % a["yol"])

    def kanat_cakismalari(self, acikliklar, esyalar, ham_esyalar):
        """Iceri acilan kapi kanadinin supurdugu ceyrek daireye giren esya
        (hali haric) uyaridir: cizimde kanat esyanin ustunden gecer."""
        for a in acikliklar:
            if a["tur"] != "kapi" or a["acilis"] != "ic":
                continue
            mentese, obur = ((a["bas"], a["son"]) if a["mentese"] == "bas"
                             else (a["son"], a["bas"]))
            en = math.hypot(obur[0] - mentese[0], obur[1] - mentese[1])
            uc = _topla(mentese, a["dis"], -en)
            koseler = (mentese, obur, uc, (obur[0] + uc[0] - mentese[0],
                                           obur[1] + uc[1] - mentese[1]))
            x0, x1 = min(k[0] for k in koseler), max(k[0] for k in koseler)
            y0, y1 = min(k[1] for k in koseler), max(k[1] for k in koseler)
            for e in esyalar:
                x, y, w, h = e["kutu"]
                if (e["tur"] == "hali" or e["aci"] or x >= x1 - 2
                        or x + w <= x0 + 2 or y >= y1 - 2 or y + h <= y0 + 2):
                    continue
                yakin = (_sinirla(mentese[0], x, x + w),
                         _sinirla(mentese[1], y, y + h))
                if math.hypot(yakin[0] - mentese[0],
                              yakin[1] - mentese[1]) < en - 2:
                    self.uyari(a["yol"], "kapı kanadı açılırken %s ile "
                               "çakışıyor (%s); menteşe ucunu, açılış yönünü "
                               "ya da eşyanın yerini kontrol et"
                               % (e["yol"], e["ad"] or e["tur"]))

    # esya

    def esya(self, yol, giris, oda):
        if not isinstance(giris, dict):
            self.hata(yol, 'nesne olmalı: {"tur": ..., "x": ..., "y": ..., '
                      '"en": ..., "boy": ...}')
            return None
        self.anahtarlar(yol, giris, ("tur", "x", "y", "en", "boy", "sirt",
                                     "sekil", "aci", "ton", "renk", "ad"))
        tur = self.secenek(yol, giris, "tur", ESYA_TURLERI, None)
        kutu = []
        for anahtar in ("x", "y", "en", "boy"):
            v = _sayi(giris.get(anahtar))
            if v is None or (anahtar in ("en", "boy") and v <= 0):
                self.hata("%s.%s" % (yol, anahtar), "sayı olmalı (cm)%s"
                          % (", sıfırdan büyük" if anahtar in ("en", "boy")
                             else ""))
                return None
            kutu.append(float(v))
        aci = giris.get("aci", 0)
        if _sayi(aci) is None:
            self.hata(yol + ".aci", "derece cinsinden sayı olmalı")
            aci = 0
        sekil = self.secenek(yol, giris, "sekil", ("dikdortgen", "yuvarlak"),
                             "dikdortgen")
        if sekil == "yuvarlak" and tur not in YUVARLAK_OLABILEN:
            self.hata(yol + ".sekil", '"yuvarlak" yalnız şu türlerde: '
                      + ", ".join(sorted(YUVARLAK_OLABILEN)))
        ad = giris.get("ad")
        if ad is not None and _metin(ad) is None:
            self.hata(yol + ".ad", "1-%d karakterlik metin olmalı"
                      % kroki.METIN_SINIRI)
            ad = None
        if tur is None:
            return None
        esya = {
            "yol": yol, "tur": tur, "kutu": tuple(kutu), "aci": aci,
            "sekil": sekil,
            "sirt": self.secenek(yol, giris, "sirt", KENARLAR, "ust"),
            "ton": TONLAR[self.secenek(yol, giris, "ton", tuple(TONLAR),
                                       _VARSAYILAN_TON.get(tur, "orta"))],
            "renk": self.secenek(yol, giris, "renk", tuple(RENKLER) + (None,),
                                 _VARSAYILAN_RENK.get(tur)),
            "ad": _metin(ad) if ad else None}
        x, y, en, boy = esya["kutu"]
        if not aci and not all(_icinde(k, oda["koseler"], 2.0) for k in (
                (x, y), (x + en, y), (x + en, y + boy), (x, y + boy))):
            self.uyari(yol, "%s odanın dışına taşıyor (x %s..%s, y %s..%s)"
                       % (esya["ad"] or tur, _f(x), _f(x + en), _f(y),
                          _f(y + boy)))
        return esya

    # cihaz, bolge

    def cihazlar(self, tarif, oda):
        ham = tarif.get("cihazlar")
        if not isinstance(ham, list) or not ham:
            self.hata("cihazlar", "en az bir cihaz gerekli (cihazsız krokiyi "
                      "sunucu göstermez)")
            return []
        if len(ham) > kroki.CIHAZ_SINIRI:
            self.hata("cihazlar", "en çok %d cihaz olabilir (%d var)"
                      % (kroki.CIHAZ_SINIRI, len(ham)))
            return []
        cihazlar, gorulen = [], {}
        for n, giris in enumerate(ham):
            yol = "cihazlar[%d]" % n
            if not isinstance(giris, dict):
                self.hata(yol, 'nesne olmalı: {"id": ..., "ad": ..., "tur": '
                          '..., "x": ..., "y": ...}')
                continue
            self.anahtarlar(yol, giris, ("id", "ad", "tur", "x", "y", "ozel"))
            tamam = True
            cihaz = giris.get("id")
            if not isinstance(cihaz, str) or not _KIMLIK.match(cihaz):
                self.hata(yol + ".id", "yalnız A-Z a-z 0-9 _ ve en çok 40 "
                          "karakter olmalı")
                tamam = False
            elif cihaz in gorulen:
                self.hata(yol + ".id", '"%s" cihazlar[%d] ile aynı'
                          % (cihaz, gorulen[cihaz]))
                tamam = False
            else:
                gorulen[cihaz] = n
            ad = _metin(giris.get("ad"))
            if ad is None:
                self.hata(yol + ".ad", "görünen ad gerekli (1-%d karakter)"
                          % kroki.METIN_SINIRI)
                tamam = False
            tur = _metin(giris.get("tur"))
            if tur is None:
                self.hata(yol + ".tur", "tür gerekli; panelin tanıdıkları: "
                          + ", ".join(CIHAZ_TURLERI))
                tamam = False
            elif tur not in CIHAZ_TURLERI:
                self.uyari(yol + ".tur", '"%s" panelin tanıdığı bir tür değil '
                           "(genel simgeyle çizilir); tanıdıkları: %s"
                           % (tur, ", ".join(CIHAZ_TURLERI)))
            yer = []
            for anahtar in ("x", "y"):
                v = _sayi(giris.get(anahtar))
                if v is None:
                    self.hata("%s.%s" % (yol, anahtar), "sayı olmalı (cm)")
                    tamam = False
                yer.append(v)
            ozel = giris.get("ozel", False)
            if not isinstance(ozel, bool):
                self.hata(yol + ".ozel", "true ya da false olmalı")
                tamam = False
            if not tamam:
                continue
            x, y = yer
            if oda and not _icinde((x, y), oda["koseler"], oda["duvar"] + 3):
                self.uyari(yol, '"%s" odanın dışında (x %s, y %s)'
                           % (cihaz, _f(x), _f(y)))
            for onceki in cihazlar:
                if math.hypot(onceki["x"] - x, onceki["y"] - y) < 5:
                    self.uyari(yol, '"%s", cihazlar[%d] ("%s") ile aynı '
                               "noktada; panel düğmeleri iterek ayırır"
                               % (cihaz, onceki["sira"], onceki["id"]))
                    break
            cihazlar.append({"id": cihaz, "ad": ad, "tur": tur, "x": x, "y": y,
                             "ozel": ozel, "sira": n})
        # `ozel` olanlar sona: misafirde aradan cikan numara bosluk birakmasin
        cihazlar.sort(key=lambda c: (c["ozel"], c["sira"]))
        for no, c in enumerate(cihazlar, 1):
            c["no"] = no
        return cihazlar

    def bolgeler(self, tarif, kimlikler):
        bolgeler, gorulen = [], set()
        for n, giris in enumerate(self.liste(tarif, "bolgeler",
                                             kroki.BOLGE_SINIRI)):
            yol = "bolgeler[%d]" % n
            if not isinstance(giris, dict):
                self.hata(yol, 'nesne olmalı: {"id": ..., "ad": ..., '
                          '"cihazlar": [...]}')
                continue
            self.anahtarlar(yol, giris, ("id", "ad", "cihazlar"))
            bolge = giris.get("id")
            if (not isinstance(bolge, str) or not _KIMLIK.match(bolge)
                    or bolge in gorulen):
                self.hata(yol + ".id", "benzersiz olmalı; yalnız A-Z a-z 0-9 _ "
                          "ve en çok 40 karakter")
                continue
            gorulen.add(bolge)
            ad = _metin(giris.get("ad"))
            if ad is None:
                self.hata(yol + ".ad", "görünen ad gerekli (1-%d karakter)"
                          % kroki.METIN_SINIRI)
                continue
            uyeler = giris.get("cihazlar")
            if not isinstance(uyeler, list):
                self.hata(yol + ".cihazlar", "kroki kimlikleri listesi olmalı")
                continue
            olmayan = [u for u in uyeler if u not in kimlikler]
            if olmayan:
                self.hata(yol + ".cihazlar", "cihazlar listesinde olmayan "
                          "kimlik: " + ", ".join(str(u) for u in olmayan))
                continue
            bolgeler.append({"id": bolge, "ad": ad, "cihazlar": list(uyeler)})
        return bolgeler


def oku(tarif):
    """Tarif -> (oda, acikliklar, esyalar, bolgeler, cihazlar, uyarilar).
    Bozuksa TarifHatasi (butun hatalarla)."""
    o = _Okuyucu()
    if not isinstance(tarif, dict):
        raise TarifHatasi(["tarif bir JSON nesnesi olmalı ({...})"])
    if str(tarif.get("_not", "")).startswith(URETILDI):
        raise TarifHatasi([
            "bu dosya çizicinin ÜRETTİĞİ çıktı (<oda>-cihazlar.json); tarif "
            "dosyası <oda>%s'dur, onu düzenleyip onu ver" % KAYNAK_EKI])
    o.anahtarlar("", tarif, ("oda", "kapilar", "pencereler", "esyalar",
                             "bolgeler", "cihazlar"))
    oda = o.oda(tarif)
    acikliklar, esyalar = [], []
    kapilar = o.liste(tarif, "kapilar", ACIKLIK_SINIRI)
    pencereler = o.liste(tarif, "pencereler", ACIKLIK_SINIRI)
    ham_esyalar = o.liste(tarif, "esyalar", ESYA_SINIRI)
    if oda:
        for anahtar, liste in (("kapilar", kapilar), ("pencereler", pencereler)):
            for n, giris in enumerate(liste):
                a = o.aciklik("%s[%d]" % (anahtar, n), giris, oda,
                              anahtar == "pencereler")
                if a:
                    acikliklar.append(a)
        o.aciklik_cakismalari(acikliklar)
        for n, giris in enumerate(ham_esyalar):
            e = o.esya("esyalar[%d]" % n, giris, oda)
            if e:
                esyalar.append(e)
        o.kanat_cakismalari(acikliklar, esyalar, ham_esyalar)
    cihazlar = o.cihazlar(tarif, oda)
    bolgeler = o.bolgeler(tarif, {c["id"] for c in cihazlar})
    if o.hatalar:
        raise TarifHatasi(o.hatalar)
    return oda, acikliklar, esyalar, bolgeler, cihazlar, o.uyarilar


# --- cizim ---

def _duvar_ve_zemin(oda):
    """Duvar = cift kalinlikta cizgi, ustune zemin: gorunen duvar kalinligi
    cizginin DISINDA kalir (olculer ic olcudur)."""
    k = oda["koseler"]
    return [_cokgen(k, DUVAR_RENGI, DUVAR_RENGI, oda["duvar"] * 2,
                    'stroke-linejoin="miter"'),
            _cokgen(k, ZEMIN)]


def _aciklik_ciz(a, duvar):
    bas, son, dis = a["bas"], a["son"], a["dis"]
    dis_bas, dis_son = _topla(bas, dis, duvar), _topla(son, dis, duvar)
    o = [_cokgen([bas, son, _topla(son, dis, duvar + 1),
                  _topla(bas, dis, duvar + 1)], ZEMIN),
         _cizgi(bas, dis_bas, DUVAR_RENGI, 1.6),
         _cizgi(son, dis_son, DUVAR_RENGI, 1.6)]
    if a["tur"] == "pencere":
        o += [_cizgi(bas, son, KENAR, 1.2), _cizgi(dis_bas, dis_son, KENAR, 1.2),
              _cizgi(_topla(bas, dis, duvar / 2), _topla(son, dis, duvar / 2),
                     CAM, 2.4)]
    elif a["tur"] == "surgulu":
        yon = ((son[0] - bas[0]), (son[1] - bas[1]))
        orta_ic = _topla(_topla(bas, yon, 0.56), dis, duvar * 0.36)
        orta_dis = _topla(_topla(bas, yon, 0.44), dis, duvar * 0.64)
        o += [_cizgi(_topla(bas, dis, duvar * 0.36), orta_ic, CAM, 2.6),
              _cizgi(orta_dis, _topla(son, dis, duvar * 0.64), CAM, 2.6)]
    elif a["tur"] == "kapi":
        mentese, obur = (bas, son) if a["mentese"] == "bas" else (son, bas)
        en = math.hypot(son[0] - bas[0], son[1] - bas[1])
        if a["acilis"] == "ic":
            yon = (-dis[0], -dis[1])
        else:
            yon = dis
            mentese, obur = _topla(mentese, dis, duvar), _topla(obur, dis, duvar)
        uc = _topla(mentese, yon, en)
        u, v = (uc[0] - mentese[0], uc[1] - mentese[1]), (
            obur[0] - mentese[0], obur[1] - mentese[1])
        o += [('<path d="M %s %s A %s %s 0 0 %d %s %s" fill="none" stroke="%s" '
               'stroke-width="1.2" stroke-dasharray="5 4"/>'
               % (_f(uc[0]), _f(uc[1]), _f(en), _f(en),
                  1 if u[0] * v[1] - u[1] * v[0] > 0 else 0,
                  _f(obur[0]), _f(obur[1]), SILIK)),
              _cizgi(mentese, uc, KENAR, 3, 'stroke-linecap="round"')]
    return o


def _yerel(kutu, sirt):
    """Esyanin yerel cercevesi: arkasi (sirt) v = 0 kenarinda, u arka boyunca.
    -> (uzunluk, derinlik, dikdortgen(u, v, du, dv), nokta(u, v))."""
    x, y, en, boy = kutu
    if sirt == "ust":
        return (en, boy, lambda u, v, du, dv: (x + u, y + v, du, dv),
                lambda u, v: (x + u, y + v))
    if sirt == "alt":
        return (en, boy,
                lambda u, v, du, dv: (x + en - u - du, y + boy - v - dv, du, dv),
                lambda u, v: (x + en - u, y + boy - v))
    if sirt == "sol":
        return (boy, en, lambda u, v, du, dv: (x + v, y + u, dv, du),
                lambda u, v: (x + v, y + u))
    return (boy, en,
            lambda u, v, du, dv: (x + en - v - dv, y + boy - u - du, dv, du),
            lambda u, v: (x + en - v, y + boy - u))


def _esya_ciz(e):
    ton, ad = e["ton"], e["renk"]
    govde = renk(ton, ad)
    ikinci = renk(ton + 1 if ton < 4 else 3, ad)      # sirt, kol, ortu
    kenar = renk(4 if ton < 4 else 5, ad)
    x, y, en, boy = e["kutu"]
    tur, yuvarlak = e["tur"], e["sekil"] == "yuvarlak"
    uzunluk, derinlik, dik, nokta = _yerel(e["kutu"], e["sirt"])

    def parca(u, v, du, dv, dolgu, cizgi=None, kose=0, kalinlik=1.4):
        return _dikdortgen(*dik(u, v, du, dv), dolgu, cizgi, kalinlik, kose)

    if tur in ("kanepe", "koltuk"):
        sirt = _sinirla(derinlik * 0.24, 8, 24)
        kol = (_sinirla(uzunluk * 0.09, 8, 20) if tur == "kanepe"
               else _sinirla(uzunluk * 0.17, 6, 18))
        o = [parca(0, 0, uzunluk, derinlik, govde, kenar, 7),
             parca(0, 0, uzunluk, sirt, ikinci, None, 5),
             parca(0, 0, kol, derinlik, ikinci, None, 5),
             parca(uzunluk - kol, 0, kol, derinlik, ikinci, None, 5)]
        minder = max(1, int(round((uzunluk - 2 * kol) / 80.0)))
        if tur == "kanepe":
            for n in range(1, minder):
                u = kol + n * (uzunluk - 2 * kol) / minder
                o.append(_cizgi(nokta(u, sirt), nokta(u, derinlik - 3), kenar, 1))
    elif tur == "yatak":
        baslik = _sinirla(derinlik * 0.05, 4, 9)
        yastik_boy = _sinirla(derinlik * 0.16, 14, 34)
        adet = 2 if uzunluk >= 130 else 1
        ara = _sinirla(uzunluk * 0.06, 4, 12)
        yastik_en = (uzunluk - ara * (adet + 1)) / adet
        ortu = baslik + 5 + yastik_boy + 8
        o = [parca(0, 0, uzunluk, derinlik, govde, kenar, 4),
             parca(0, 0, uzunluk, baslik, renk(4 if ton < 4 else 5, ad)),
             parca(0, ortu, uzunluk, derinlik - ortu, ikinci, None, 4)]
        o += [parca(ara + n * (yastik_en + ara), baslik + 5, yastik_en,
                    yastik_boy, renk(max(ton - 1, 1), ad), kenar, 5, 1)
              for n in range(adet)]
        o.append(_cizgi(nokta(0, ortu + 10), nokta(uzunluk, ortu + 10), kenar, 1))
    elif tur == "sandalye":
        o = [parca(0, 0, uzunluk, derinlik, govde, kenar, 5),
             parca(0, 0, uzunluk, _sinirla(derinlik * 0.2, 3, 8), ikinci, None, 3)]
    elif tur == "dolap":
        o = [_dikdortgen(x, y, en, boy, govde, kenar, 1.4),
             _cizgi((x, y), (x + en, y + boy), kenar, 0.8),
             _cizgi((x + en, y), (x, y + boy), kenar, 0.8)]
    elif tur == "hali":
        sekil = _elips if yuvarlak else _dikdortgen
        o = [sekil(x, y, en, boy, govde)]
        pay = 7
        if min(en, boy) > 4 * pay:
            o.append(sekil(x + pay, y + pay, en - 2 * pay, boy - 2 * pay,
                           "none", ikinci, 1.4))
    elif tur == "bitki":
        o = [_elips(x, y, en, boy, govde, kenar, 1.2),
             _elips(x + en * 0.24, y + boy * 0.24, en * 0.52, boy * 0.52,
                    ikinci)]
    elif yuvarlak:                                    # kutu, masa
        o = [_elips(x, y, en, boy, govde, kenar, 1.4)]
    else:
        o = [_dikdortgen(x, y, en, boy, govde, kenar, 1.4,
                         3 if tur == "masa" else 1.5)]
    donus = (' transform="rotate(%s %s %s)"'
             % (_f(e["aci"]), _f(x + en / 2), _f(y + boy / 2)) if e["aci"] else "")
    return ["<g%s>" % donus] + o + ["</g>"]


def _isaret(c, yaricap=ISARET_YARICAPI, kimlikli=True):
    """Cihaz isareti. Sunucu grubu taban cizime ALMAZ, yalniz yerini okur;
    renk ve numara cizimi dosyadan acan insan icindir."""
    return ['<g%s>' % (' id="%s%s"' % (kroki.CIHAZ_ONEKI, c["id"])
                       if kimlikli else ""),
            '<circle cx="%s" cy="%s" r="%s" fill="%s" stroke="#FFFFFF" '
            'stroke-width="2"/>' % (_f(c["x"]), _f(c["y"]), _f(yaricap),
                                    ISARET_RENGI.get(c["tur"], "#777777")),
            _yazi(c["x"], c["y"] + yaricap * 0.37, c["no"], yaricap * 1.05,
                  "#FFFFFF", kalin=True),
            "</g>"]


def _govde(oda, acikliklar, esyalar):
    o = _duvar_ve_zemin(oda)
    for e in sorted(esyalar, key=lambda e: e["tur"] != "hali"):   # hali altta
        o += _esya_ciz(e)
    for a in acikliklar:
        o += _aciklik_ciz(a, oda["duvar"])
    return o


def _sinir(oda):
    xs = [k[0] for k in oda["koseler"]]
    ys = [k[1] for k in oda["koseler"]]
    return min(xs), min(ys), max(xs), max(ys)


def _svg(gorunum, govde, piksel_en=None):
    x, y, en, boy = gorunum
    piksel_en = piksel_en or int(round(en * 2))
    return "\n".join(
        ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s" '
         'width="%d" height="%d" font-family="%s">'
         % (_f(x), _f(y), _f(en), _f(boy), piksel_en,
            int(round(piksel_en * boy / en)), escape(YAZI, {'"': "&quot;"}))]
        + govde + ["</svg>"]) + "\n"


def uret(tarif):
    """Tarif -> {"svg": <oda>-plan.svg metni, "cihazlar": <oda>-cihazlar.json
    icerigi, "uyarilar": [...], "ustten": onizleme cizimi (SVG metni),
    "boyut": onizlemenin (en, boy) pikseli}. Bozuk tarifte TarifHatasi."""
    oda, acikliklar, esyalar, bolgeler, cihazlar, uyarilar = oku(tarif)
    x0, y0, x1, y1 = _sinir(oda)
    pay = oda["duvar"] + KENAR_PAYI
    govde = _govde(oda, acikliklar, esyalar)
    isaretler = [s for c in cihazlar for s in _isaret(c)]
    svg = _svg((x0 - pay, y0 - pay, x1 - x0 + 2 * pay, y1 - y0 + 2 * pay),
               govde + isaretler)
    cikti = {
        "_not": URETILDI + ": bu dosyayı ev.arac.kroki_ciz yazdı; elle "
                "düzenleme, <oda>%s tarifini düzenleyip yeniden çiz."
                % KAYNAK_EKI,
        "oda": {"ad": oda["ad"]},
        "bolgeler": bolgeler,
        "cihazlar": [dict({"no": c["no"], "id": c["id"], "ad": c["ad"],
                           "tur": c["tur"], "x": c["x"], "y": c["y"]},
                          **({"ozel": True} if c["ozel"] else {}))
                     for c in cihazlar]}
    _sunucu_denetimi(svg, cikti, cihazlar)
    ustten, boyut = _ustten(oda, esyalar, cihazlar, govde)
    return {"svg": svg, "cihazlar": cikti, "uyarilar": uyarilar,
            "ustten": ustten, "boyut": boyut}


def _sunucu_denetimi(svg, cikti, cihazlar):
    """Cizimi sunucunun okuyucusundan gecirir: sunucu bozuk cizimi SESSIZCE
    atar (oda listede kalir, kroki gorunmez); burada yuksek sesle soylenir."""
    ham = svg.encode("utf-8")
    cizim = kroki.plan_temizle(ham)
    sorun = None
    if cizim is None:
        sorun = ("sunucu çizimi kabul etmiyor (SVG en çok %d KB, %d öğe)"
                 % (kroki.SVG_SINIRI // 1024, kroki.DUGUM_SINIRI))
    elif len(json.dumps(cikti, ensure_ascii=False).encode("utf-8")) > kroki.JSON_SINIRI:
        sorun = "cihaz listesi %d KB'den büyük" % (kroki.JSON_SINIRI // 1024)
    else:
        for c in cihazlar:
            yer = cizim["yerler"].get(c["id"])
            if yer is None or abs(yer[0] - c["x"]) > 0.02 or abs(yer[1] - c["y"]) > 0.02:
                sorun = 'cihaz "%s" çizimden okunamıyor' % c["id"]
                break
    if sorun:
        raise TarifHatasi(["çizim: " + sorun])


# --- onizleme cizimi (insan icin; sunucu okumaz) ---

def _ad_yeri(e, boyut, dik, oda, esyalar, cihazlar):
    """Esya adinin onizlemedeki y'si (yazinin ortasi). Ad bir cihaz
    isaretinin ve ustteki baska bir esyanin (TV sehpasindaki ekran) altinda
    kalmasin diye sirayla denenir: kutunun ortasi, kutunun icinde asagi /
    yukari; olmazsa (isaret kadar kucuk esyada: komodin + lamba; ya da
    ustu kapali esyada) kutunun hemen alti / ustu — odanin icinde kalan ve
    baska esyanin ustune gelmeyen yan; o da olmazsa yalniz isaretten uzak
    ic yer. Hicbiri olmuyorsa orta."""
    x, y, en, boy = e["kutu"]
    ox = x + en / 2
    if e["tur"] == "hali":
        return y + 14
    yari_en = len(e["ad"]) * boyut * 0.3
    yari_boy = boyut * 0.6

    def acik(a):
        return not any(abs(c["x"] - ox) < yari_en + ISARET_YARICAPI
                       and abs(c["y"] - a) < ISARET_YARICAPI + yari_boy
                       for c in cihazlar)

    def odada(a):
        return all(_icinde((ox, v), oda["koseler"])
                   for v in (a - yari_boy, a + yari_boy))

    def bos(a):
        return not any(
            d is not e and d["tur"] != "hali"
            and ox - yari_en < d["kutu"][0] + d["kutu"][2]
            and ox + yari_en > d["kutu"][0]
            and a - yari_boy < d["kutu"][1] + d["kutu"][3]
            and a + yari_boy > d["kutu"][1]
            for d in esyalar)

    icte = [y + boy / 2 + kayma * boy for kayma in (0, 0.27, -0.27)]
    for a in icte:
        if acik(a) and bos(a):
            return a
    dista = [] if dik else [a for a in (y + boy + boyut * 0.8,
                                        y - boyut * 0.8)
                            if acik(a) and odada(a)]
    for a in dista:
        if bos(a):
            return a
    for a in icte:
        if acik(a):
            return a
    return dista[0] if dista else icte[0]


def _ustten(oda, esyalar, cihazlar, govde):
    """Olculu, yazili, lejantli cizim -> (SVG metni, (en, boy) piksel)."""
    x0, y0, x1, y1 = _sinir(oda)
    duvar = oda["duvar"]
    o = []
    for a, b in _kenarlar(oda["koseler"]):
        boy = math.hypot(b[0] - a[0], b[1] - a[1])
        if boy < 45:
            continue
        dis = ((b[1] - a[1]) / boy, -(b[0] - a[0]) / boy)
        orta = _topla(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), dis, duvar + 13)
        aci = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if aci > 90 or aci <= -90:
            aci += 180                                # yazi bas asagi olmasin
        o.append(_yazi(orta[0], orta[1] + 3.5, "%s cm" % _f(round(boy)), 10.5,
                       "#777777", aci=aci % 360))
    for e in esyalar:
        if not e["ad"]:
            continue
        x, y, en, boy = e["kutu"]
        boyut = _sinirla(min(en, boy) * 0.3, 7, 11)
        dik = boy > en and len(e["ad"]) * boyut * 0.55 > en   # dar, uzun esya
        if not dik:                       # yatay ad kutudan genis olmasin
            boyut = max(7, min(boyut, en / (len(e["ad"]) * 0.55)))
        yy = _ad_yeri(e, boyut, dik, oda, esyalar, cihazlar)
        o.append(_yazi(x + en / 2 + (boyut * 0.35 if dik else 0),
                       yy + (0 if dik else boyut * 0.35), e["ad"], boyut,
                       "#FFFFFF" if e["ton"] == 4 else "#4A4A4A",
                       aci=-90 if dik else 0))
    for c in cihazlar:
        o += _isaret(c, kimlikli=False)
    sol, ust = x0 - duvar - 36, y0 - duvar - 70
    lejant_x = x1 + duvar + 46
    satir = 26
    alt = max(y1 + duvar + 36, ust + 96 + satir * len(cihazlar))
    en = lejant_x + 250 - sol
    baslik = [
        _dikdortgen(sol, ust, en, alt - ust, "#FFFFFF"),
        _yazi(sol + 16, ust + 30, oda["ad"], 20, "#222222", "start", True),
        _yazi(sol + 16, ust + 48, "%s × %s cm · ölçüler iç ölçü, x sağa, y "
              "aşağı" % (_f(round(x1 - x0)), _f(round(y1 - y0))), 10.5,
              "#777777", "start"),
        _yazi(lejant_x, y0 - duvar + 6, "Cihazlar", 13, "#222222", "start",
              True)]
    lejant = []
    for n, c in enumerate(cihazlar):
        yy = y0 - duvar + 34 + n * satir
        lejant += _isaret(dict(c, x=lejant_x + 10, y=yy - 4), kimlikli=False)
        lejant.append(_yazi(lejant_x + 28, yy, c["ad"], 12, "#222222", "start"))
        lejant.append(_yazi(lejant_x + 28, yy + 11, "%s · %s%s" % (
            c["id"], c["tur"], " · özel" if c["ozel"] else ""), 8.5, "#888888",
            "start"))
    olcek = 1.7
    return (_svg((sol, ust, en, alt - ust), baslik + govde + o + lejant,
                 int(round(en * olcek))),
            (int(round(en * olcek)), int(round((alt - ust) * olcek))))


TARAYICILAR = ("google-chrome", "google-chrome-stable", "chromium",
               "chromium-browser", "chrome")
MAC_TARAYICILARI = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium")


def tarayici_bul(ortam=os.environ):
    """PNG icin basliksiz calisabilen Chrome/Chromium yolu ya da None.
    KROKI_TARAYICI ortam degiskeni one gecer."""
    adaylar = [ortam.get("KROKI_TARAYICI")] + [shutil.which(a)
                                              for a in TARAYICILAR]
    adaylar += list(MAC_TARAYICILARI)
    for aday in adaylar:
        if aday and os.path.isfile(aday) and os.access(aday, os.X_OK):
            return aday
    return None


def png_ciz(svg, png, en, boy):
    """SVG dosyasini basliksiz tarayiciyla PNG'ye cizer -> basarili mi.
    Tarayici gecici bir profille calisir (kullanicinin profiline dokunmaz)."""
    yol = tarayici_bul()
    if yol is None:
        return False
    png = Path(png)
    try:
        png.unlink()
    except OSError:
        pass
    try:
        with tempfile.TemporaryDirectory(prefix="kroki-tarayici-") as profil:
            subprocess.run(
                [yol, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                 "--no-first-run", "--user-data-dir=" + profil,
                 "--force-device-scale-factor=1",
                 "--window-size=%d,%d" % (en, boy),
                 "--screenshot=" + str(png.resolve()),
                 Path(svg).resolve().as_uri()],
                check=True, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return False
    return png.is_file()


# --- dosyalar ---

def dosyalari_yaz(sonuc, klasor, oda):
    """Sunucunun okudugu iki dosyayi yazar -> (plan yolu, cihazlar yolu)."""
    klasor = Path(klasor)
    plan = klasor / (oda + "-plan.svg")
    liste = klasor / (oda + "-cihazlar.json")
    plan.write_text(sonuc["svg"], encoding="utf-8")
    liste.write_text(json.dumps(sonuc["cihazlar"], ensure_ascii=False,
                                indent=2) + "\n", encoding="utf-8")
    return plan, liste


def kayit_oku(dosya):
    """ev/cihazlar.json -> {kimlik: cihaz}; yoksa / bozuksa None."""
    try:
        veri = json.loads(Path(dosya).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(veri, dict):
        return None
    return {k: c for k, c in veri.items() if isinstance(c, dict)}


def baglama_raporu(klasor, oda, kayit):
    """Krokideki isaretler kayittaki cihazlara nasil baglaniyor? Sunucuyla
    ayni kural (kroki.yukle): yalniz kayittaki "kroki" alani baglar.

    bagli               {kroki kimligi: kayit kimligi}
    bagsiz              kayitta karsiligi olmayan kroki kimlikleri
    krokisiz_kayitlar   bu odada olup "kroki" alani yazilmamis kayitlar
    olmayan_isaret      {kayit kimligi: "kroki" degeri} — cizimde oyle bir
                        isaret yok (ya da ayni isarete ikinci kayit)
    odalar              kayittaki oda kimlikleri (klasor adi bunlardan biri
                        olmali)
    """
    veri = kroki.yukle(klasor, oda, kayit)
    cihazlar = veri["cihazlar"] if veri else []
    bagli = {c["id"]: c["kimlik"] for c in cihazlar if c["kimlik"]}
    odadakiler = {k: c for k, c in kayit.items()
                  if kimlik.sade(c.get("oda"), 30) == oda}
    return {
        "bagli": bagli,
        "bagsiz": [c["id"] for c in cihazlar if not c["kimlik"]],
        "krokisiz_kayitlar": [k for k, c in odadakiler.items()
                              if not isinstance(c.get("kroki"), str)],
        "olmayan_isaret": {k: c["kroki"] for k, c in odadakiler.items()
                           if isinstance(c.get("kroki"), str)
                           and bagli.get(c["kroki"]) != k},
        "odalar": sorted({kimlik.sade(c.get("oda"), 30) or "diger"
                          for c in kayit.values()})}


def _goster(yol):
    try:
        return str(Path(yol).resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(yol)


def _rapor_yaz(rapor, oda, kayit_dosyasi, yaz):
    yaz("kayıt (%s):" % _goster(kayit_dosyasi))
    for isaret, kayit_kimligi in rapor["bagli"].items():
        yaz("  %-24s -> %s" % (isaret, kayit_kimligi))
    for isaret in rapor["bagsiz"]:
        yaz("  %-24s -> bağlı değil (panelde kesik çizgili)" % isaret)
    if rapor["bagsiz"] or rapor["krokisiz_kayitlar"]:
        yaz('  bağlamak için kayıttaki cihaza "kroki": "<işaretin kimliği>" '
            "yaz (kimlikler aynı olsa da yazılmalı).")
    if rapor["krokisiz_kayitlar"]:
        yaz('  bu odada "kroki" alanı olmayan kayıtlar: '
            + ", ".join(rapor["krokisiz_kayitlar"]))
    for kayit_kimligi, isaret in rapor["olmayan_isaret"].items():
        yaz('  %s: "kroki": "%s" — çizimde böyle bir işaret yok ya da başka '
            "kayıt aynı işareti almış" % (kayit_kimligi, isaret))
    if oda not in rapor["odalar"]:
        yaz('  UYARI: kayıtta "%s" odasında cihaz yok. Klasör adı kayıttaki '
            '"oda" değerinin sade hâli olmalı; kayıttaki odalar: %s'
            % (oda, ", ".join(rapor["odalar"]) or "(yok)"))


def _yeni(ad, olcu, kok, yaz, hata):
    oda = kimlik.sade(ad, 30)
    if not oda or _metin(ad) is None:
        hata("oda adı harf ya da rakam içermeli (1-%d karakter)"
             % kroki.METIN_SINIRI)
        return 2
    es = _OLCU.match(olcu)
    olculer = [int(v) for v in es.groups()] if es else []
    if not es or not all(OLCU_ARALIGI[0] <= v <= OLCU_ARALIGI[1]
                         for v in olculer):
        hata("--olcu ENxBOY biçiminde santimetre olmalı (ör. 420x310)")
        return 2
    dosya = Path(kok) / oda / (oda + KAYNAK_EKI)
    if dosya.exists():
        hata("%s zaten var; üstüne yazılmadı" % _goster(dosya))
        return 2
    tarif = {
        "_not": "Oda tarifi. Ölçüler santimetre, x sağa, y aşağı (üstten "
                "bakış). Alanlar: python -m ev.arac.kroki_ciz --help. Örnek: "
                "ev/salon/salon-kroki-cihazlar.ornek.json",
        "oda": {"ad": " ".join(ad.split()), "en": olculer[0],
                "boy": olculer[1]},
        "kapilar": [], "pencereler": [], "esyalar": [], "bolgeler": [],
        "cihazlar": []}
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(tarif, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    yaz(str(_goster(dosya)))
    kayit = kayit_oku(Path(kok) / "cihazlar.json")
    odalar = sorted({kimlik.sade(c.get("oda"), 30) or "diger"
                     for c in (kayit or {}).values()})
    if kayit is None:
        yaz('kayıt yok (ev/cihazlar.json bulunamadı ya da okunamadı): oda '
            'kimliği "%s" kayıtla karşılaştırılmadı. Cihazlar kaydedilirken '
            '"oda" değerleri bu kimliğe sadeleşmeli.' % oda)
    elif oda in odalar:
        yaz('oda kimliği "%s" kayıtta var (%d cihaz).' % (oda, sum(
            1 for c in kayit.values()
            if (kimlik.sade(c.get("oda"), 30) or "diger") == oda)))
    else:
        yaz('UYARI: kayıtta "%s" odasında cihaz yok; kayıttaki odalar: %s. '
            "Kroki, cihazların \"oda\" değerinin sade hâliyle aynı adlı "
            "klasörde olmalı: adı kayıttaki gibi ver."
            % (oda, ", ".join(odalar) or "(yok)"))
    return 0


_VARSAYILAN = object()


def main(argv=None, kok=KOK, tarayici=_VARSAYILAN):
    """kok: ev/ klasoru (--yeni ve varsayilan kayit icin). tarayici: PNG
    cizen islev (svg, png, en, boy) -> bool; None = PNG cizme."""
    secenekler = argparse.ArgumentParser(
        prog="python -m ev.arac.kroki_ciz",
        description="Oda tarifinden (<oda>%s) sunucunun okuduğu <oda>-plan.svg "
                    "ve <oda>-cihazlar.json dosyalarını üretir." % KAYNAK_EKI,
        epilog="Tarifin alanları ve çizim kuralları: ev/arac/kroki_ciz.py "
               "başındaki açıklama. Örnek tarif: "
               "ev/salon/salon-kroki-cihazlar.ornek.json")
    secenekler.add_argument("tarif", nargs="?", help="tarif dosyası")
    secenekler.add_argument("--yeni", metavar="AD", help="yeni oda: "
                            "ev/<oda>/ klasörünü ve boş tarifi oluşturur")
    secenekler.add_argument("--olcu", metavar="ENxBOY", default="400x300",
                            help="--yeni için oda ölçüsü, cm (varsayılan "
                                 "400x300)")
    secenekler.add_argument("--cikti", metavar="KLASOR", help="dosyaları "
                            "tarifin yanına değil bu klasöre yaz")
    secenekler.add_argument("--oda", metavar="KIMLIK", help="çıktı dosya "
                            "adlarındaki oda kimliği (varsayılan: tarif "
                            "dosyasının adından)")
    secenekler.add_argument("--onizleme", action="store_true",
                            help="ölçülü, yazılı <oda>-ustten.svg (Chrome / "
                                 "Chromium varsa .png) de çiz")
    secenekler.add_argument("--kayit", metavar="DOSYA", help="bağlama raporu "
                            "için cihaz kaydı (varsayılan: ev/cihazlar.json)")
    s = secenekler.parse_args(argv)
    yaz = print

    def hata(metin):
        print(metin, file=sys.stderr)

    if s.yeni is not None:
        return _yeni(s.yeni, s.olcu, kok, yaz, hata)
    if not s.tarif:
        secenekler.print_usage(sys.stderr)
        return 2
    kaynak = Path(s.tarif)
    try:
        tarif = json.loads(kaynak.read_text(encoding="utf-8"))
    except OSError as h:
        hata("%s okunamadı: %s" % (kaynak, h.strerror or h))
        return 2
    except ValueError as h:
        hata("%s geçerli JSON değil: %s" % (kaynak, h))
        return 2
    oda = s.oda
    if oda is None and kaynak.name.endswith(KAYNAK_EKI):
        oda = kaynak.name[:-len(KAYNAK_EKI)]
    if oda is None or not _ODA_KIMLIGI.match(oda):
        hata("oda kimliği dosya adından okunamadı: ad <oda>%s olmalı (<oda>: "
             "a-z 0-9 _, en çok 30 karakter) ya da --oda KIMLIK ver"
             % KAYNAK_EKI)
        return 2
    try:
        sonuc = uret(tarif)
    except TarifHatasi as h:
        hata("%s çizilemedi, dosya yazılmadı:" % _goster(kaynak))
        for satir in h.hatalar:
            hata("  " + satir)
        return 2
    klasor = Path(s.cikti) if s.cikti else kaynak.parent
    if (klasor / (oda + "-cihazlar.json")).resolve() == kaynak.resolve():
        hata("çıktı tarifin üstüne yazılırdı; tarifin adı <oda>%s olmalı"
             % KAYNAK_EKI)
        return 2
    klasor.mkdir(parents=True, exist_ok=True)
    for yol in dosyalari_yaz(sonuc, klasor, oda):
        yaz(_goster(yol))
    if s.onizleme:
        ustten = klasor / (oda + "-ustten.svg")
        ustten.write_text(sonuc["ustten"], encoding="utf-8")
        yaz(_goster(ustten))
        cizen = png_ciz if tarayici is _VARSAYILAN else tarayici
        png = klasor / (oda + "-ustten.png")
        if cizen and cizen(ustten, png, *sonuc["boyut"]):
            yaz(_goster(png))
        else:
            yaz("(PNG çizilmedi: Chrome / Chromium bulunamadı ya da "
                "çalışmadı; KROKI_TARAYICI ile yolunu ver ya da SVG'yi bir "
                "tarayıcıda aç)")
    cihazlar = sonuc["cihazlar"]["cihazlar"]
    yaz("%d cihaz, %d bölge, %d eşya" % (
        len(cihazlar), len(sonuc["cihazlar"]["bolgeler"]),
        len(tarif.get("esyalar", []))))
    for uyari in sonuc["uyarilar"]:
        yaz("uyarı: " + uyari)
    if not s.cikti and klasor.resolve().name != oda:
        yaz('uyarı: klasörün adı "%s", oda kimliği "%s": sunucu krokiyi '
            "ev/%s/ klasöründe arar" % (klasor.resolve().name, oda, oda))
    if kroki.yukle(klasor, oda, {}) is None:
        hata("sunucunun okuyucusu yazılan çizimi kabul etmedi (%s)"
             % _goster(klasor))
        return 2
    kayit_dosyasi = Path(s.kayit) if s.kayit else Path(kok) / "cihazlar.json"
    kayit = kayit_oku(kayit_dosyasi)
    if kayit is not None:
        _rapor_yaz(baglama_raporu(klasor, oda, kayit), oda, kayit_dosyasi, yaz)
    elif s.kayit:
        yaz("uyarı: %s okunamadı; bağlama raporu yok" % kayit_dosyasi)
    return 0


if __name__ == "__main__":
    sys.exit(main())
