"""Oda krokisi: bir odanin ustten cizimini panele (ve ileride baska
istemcilere) JSON olarak verir.

Kural: her odanin krokisi ev/<oda>/ klasorunde iki dosyadir —
    ev/<oda>/<oda>-cihazlar.json   oda, bolgeler, cihazlar (id/ad/tur/x/y)
    ev/<oda>/<oda>-plan.svg        ustten cizim; her cihaz <g id="cihaz-<id>">
<oda> = cihaz kaydindaki "oda" adinin sade hali (kimlik.sade: "salon",
"yatak", "calisma_odasi"). Yeni bir odanin krokisi bu iki dosyayi koymakla
eklenir; kod degismez. Krokisi olmayan oda panelde yalniz listedir.

Cizimi baska bir oturum uretir ve degistirir; o yuzden:
  - Her istekte yeniden okunur (onbellek yok), koordinat koda gomulmez.
  - Dosya adlari sabittir; istekten yol turetilmez (bkz. sunucu.py).
  - Krokideki kimlikler kayit kimligi DEGILDIR: eslesme cihazlar.json'daki
    "kroki" alanidir. Kayitta karsiligi olmayan cihaz "kimlik": null doner.
  - JSON'dan yalniz izinli alanlar gecer ("sistem" gibi eski IP'li notlar
    gecmez). SVG oldugu gibi verilmez: izin listesindeki etiket/ozelliklerden
    bir agac kurulur — betik, stil, baglanti, olay ozniteligi, dis kaynak
    tasiyamaz. Renkler de gecmez: her dolgu/cizgi 0 (en acik) .. 5 (en koyu)
    arasi bir TON'a cevrilir, istemci kendi temasina gore boyar. Renkli
    sekiller (sari puf, yesil bitki) taninsin diye tonun yaninda kaba bir
    renk ipucu gider (aci + doygunluk kademesi; bkz. renk_ailesi).
"""
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from ev import kimlik

JSON_SINIRI = 256 * 1024     # bayt
SVG_SINIRI = 512 * 1024      # bayt
DUGUM_SINIRI = 3000          # SVG ogesi
DERINLIK_SINIRI = 12
DEGER_SINIRI = 4000          # karakter; tek bir SVG ozelligi
METIN_SINIRI = 80            # karakter; ad, bolge adi, cizimdeki yazi
CIHAZ_SINIRI = 80
BOLGE_SINIRI = 24

SVG_AD_ALANI = "{http://www.w3.org/2000/svg}"
CIHAZ_ONEKI = "cihaz-"
_KIMLIK = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_ODA_KIMLIGI = re.compile(r"^[a-z0-9_]{1,30}$")

IZINLI_ETIKETLER = {"g", "rect", "circle", "ellipse", "line", "polyline",
                    "polygon", "path", "text", "tspan"}
_SAYISAL = re.compile(r"^[0-9eE+\-., %]*$")
_YOL = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9eE+\-., ]*$")
_DONUSUM = re.compile(r"^[A-Za-z0-9+\-., ()]*$")
_SOZCUK = re.compile(r"^[a-z0-9\-]*$")
_OZELLIK_KALIBI = dict(
    {ad: _SAYISAL for ad in (
        "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
        "width", "height", "points", "opacity", "fill-opacity",
        "stroke-opacity", "stroke-width", "stroke-dasharray", "font-size",
        "letter-spacing")},
    **{ad: _SOZCUK for ad in ("stroke-linecap", "stroke-linejoin",
                              "text-anchor", "font-weight", "font-style")},
    d=_YOL, transform=_DONUSUM)
IZINLI_OZELLIKLER = set(_OZELLIK_KALIBI)

# Parlaklik esikleri: ton 0 = kagit beyazi ... ton 5 = murekkep.
TON_ESIKLERI = (0.985, 0.90, 0.75, 0.55, 0.33)
ORTA_TON = 3
# Renk ipucu: en parlak ile en sonuk kanal arasindaki fark (0..1) bu esigin
# altindaysa renk "notr" sayilir; CANLI_ESIGI ustu canli, arasi soluk.
RENK_ESIGI = 0.14
CANLI_ESIGI = 0.42
_RENK_ADLARI = {"white": "#ffffff", "black": "#000000"}
_HEX = re.compile(r"^#([0-9a-f]{3}|[0-9a-f]{6})$")


def ton(renk):
    """SVG rengi -> "yok" ya da 0..5. Taninmayan bicim orta tondur."""
    v = renk.strip().lower()
    if v in ("none", "transparent"):
        return "yok"
    es = _HEX.match(_RENK_ADLARI.get(v, v))
    if not es:
        return ORTA_TON
    h = es.group(1)
    if len(h) == 3:
        h = "".join(harf * 2 for harf in h)
    k, y, m = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    parlaklik = (0.299 * k + 0.587 * y + 0.114 * m) / 255
    for sira, esik in enumerate(TON_ESIKLERI):
        if parlaklik >= esik:
            return sira
    return len(TON_ESIKLERI)


def renk_ailesi(renk):
    """SVG rengi -> None (gri/beyaz/bej ya da taninmayan bicim) ya da
    [aci / 10 (0..35), doygunluk kademesi (1 soluk, 2 canli)]. Rengin kendisi
    degil kaba bir ipucu: aciklik/doygunluk yine istemcinin temasindan gelir."""
    es = _HEX.match(renk.strip().lower())
    if not es:
        return None
    h = es.group(1)
    if len(h) == 3:
        h = "".join(harf * 2 for harf in h)
    k, y, m = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    ust, alt = max(k, y, m), min(k, y, m)
    fark = ust - alt
    if fark < RENK_ESIGI:
        return None
    if ust == k:
        aci = ((y - m) / fark) % 6
    elif ust == y:
        aci = (m - k) / fark + 2
    else:
        aci = (k - y) / fark + 4
    return [int(round(aci * 6)) % 36, 2 if fark >= CANLI_ESIGI else 1]


def _sayi(v):
    """Sonlu sayi mi (bool degil)? Degilse None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v if math.isfinite(v) else None


def _ondalik(metin):
    try:
        v = float(metin)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _ad(v):
    if not isinstance(v, str):
        return None
    v = " ".join(v.split())
    return v[:METIN_SINIRI] or None


# --- SVG ---

def _kutu(oge):
    """Basit seklin (x0, y0, x1, y1) kutusu; bilinmeyen sekil None."""
    etiket = oge.tag[len(SVG_AD_ALANI):]
    al = lambda ad: _ondalik(oge.get(ad, "0"))
    if etiket == "circle":
        cx, cy, r = al("cx"), al("cy"), al("r")
        degerler = (cx, cy, r)
        kutu = None if None in degerler else (cx - r, cy - r, cx + r, cy + r)
    elif etiket == "ellipse":
        cx, cy, rx, ry = al("cx"), al("cy"), al("rx"), al("ry")
        degerler = (cx, cy, rx, ry)
        kutu = (None if None in degerler
                else (cx - rx, cy - ry, cx + rx, cy + ry))
    elif etiket == "rect":
        x, y, w, h = al("x"), al("y"), al("width"), al("height")
        degerler = (x, y, w, h)
        kutu = None if None in degerler else (x, y, x + w, y + h)
    elif etiket == "line":
        degerler = (al("x1"), al("y1"), al("x2"), al("y2"))
        kutu = (None if None in degerler else
                (min(degerler[0], degerler[2]), min(degerler[1], degerler[3]),
                 max(degerler[0], degerler[2]), max(degerler[1], degerler[3])))
    else:
        kutu = None
    return kutu


def _grup_merkezi(grup):
    """Cihaz grubunun cizimdeki merkezi (x, y); hesaplanamiyorsa None.
    Donusum (transform) tasiyan grup hesaplanmaz — JSON'daki x/y kullanilir."""
    kutular = []
    for oge in grup.iter():
        if oge.get("transform") is not None:
            return None
        if not isinstance(oge.tag, str) or not oge.tag.startswith(SVG_AD_ALANI):
            continue
        kutu = _kutu(oge)
        if kutu:
            kutular.append(kutu)
    if not kutular:
        return None
    x0 = min(k[0] for k in kutular)
    y0 = min(k[1] for k in kutular)
    x1 = max(k[2] for k in kutular)
    y1 = max(k[3] for k in kutular)
    return (round((x0 + x1) / 2, 2), round((y0 + y1) / 2, 2))


class _CokBuyuk(Exception):
    pass


def _temizle(oge, derinlik, sayac, yerler, donusumlu):
    """Bir SVG ogesini izin listesinden gecirir; atilacaksa None."""
    if not isinstance(oge.tag, str) or not oge.tag.startswith(SVG_AD_ALANI):
        return None     # yorum, baska ad alani (xhtml vb.)
    etiket = oge.tag[len(SVG_AD_ALANI):]
    if etiket not in IZINLI_ETIKETLER:
        return None     # script, style, image, use, a, foreignObject ...
    sayac[0] += 1
    if sayac[0] > DUGUM_SINIRI or derinlik > DERINLIK_SINIRI:
        raise _CokBuyuk()
    kimlik_ = oge.get("id", "")
    if etiket == "g" and kimlik_.startswith(CIHAZ_ONEKI):
        # Cihaz isareti taban cizime girmez: yalniz yeri alinir, isareti
        # istemci canli duruma gore kendi cizer.
        cihaz = kimlik_[len(CIHAZ_ONEKI):]
        if _KIMLIK.match(cihaz) and not donusumlu and cihaz not in yerler:
            merkez = _grup_merkezi(oge)
            if merkez:
                yerler[cihaz] = merkez
        return None
    dugum = {"etiket": etiket, "oz": {}}
    for ad, deger in oge.attrib.items():
        if ad in ("fill", "stroke"):
            alan = "dolgu" if ad == "fill" else "cizgi"
            dugum[alan] = ton(deger)
            aile = renk_ailesi(deger)
            if aile:
                dugum[alan + "_renk"] = aile
        elif (ad in _OZELLIK_KALIBI and len(deger) <= DEGER_SINIRI
              and _OZELLIK_KALIBI[ad].match(deger)):
            dugum["oz"][ad] = deger
    if etiket in ("text", "tspan") and oge.text and oge.text.strip():
        dugum["metin"] = oge.text.strip()[:METIN_SINIRI]
    donusumlu = donusumlu or "transform" in oge.attrib
    cocuklar = [c for c in (_temizle(alt, derinlik + 1, sayac, yerler,
                                     donusumlu) for alt in oge) if c]
    if cocuklar:
        dugum["cocuklar"] = cocuklar
    return dugum


def plan_temizle(ham):
    """SVG baytlari -> {"gorunum": [x, y, en, boy], "plan": agac,
    "yerler": {cihaz: (x, y)}}; kabul edilmeyen cizimde None."""
    if len(ham) > SVG_SINIRI:
        return None
    kucuk = ham.lower()
    if b"<!doctype" in kucuk or b"<!entity" in kucuk:
        return None     # varlik genislemesi / dis DTD: hic cozumlenmez
    try:
        kok = ET.fromstring(ham)
    except ET.ParseError:
        return None
    if kok.tag != SVG_AD_ALANI + "svg":
        return None
    gorunum = [_ondalik(p) for p in
               kok.get("viewBox", "").replace(",", " ").split()]
    if (len(gorunum) != 4 or None in gorunum
            or gorunum[2] <= 0 or gorunum[3] <= 0):
        return None
    yerler, sayac = {}, [0]
    try:
        cocuklar = [c for c in (_temizle(alt, 1, sayac, yerler, False)
                                for alt in kok) if c]
    except _CokBuyuk:
        return None
    return {"gorunum": gorunum,
            "plan": {"etiket": "svg", "oz": {}, "cocuklar": cocuklar},
            "yerler": yerler}


# --- oda ---

def _ozel_mu(c):
    """Kroki kaydi "ozel" isaretli mi? Yalniz yok / null / false "degil"dir
    (sunucu._ozel_mu ile ayni kural: emin degilsen gizle)."""
    deger = c.get("ozel")
    return deger is not None and deger is not False


def _gizlenenleri_at(veri, gizle):
    """Misafir gorunumu: `ozel` cihazlari kroki verisinden, hic yazilmamis
    gibi cikarir -> (cihaz kayitlari, bolge kayitlari).

    Gizlenen = gizle'deki kroki kimlikleri + kroki dosyasinda "ozel"
    isaretli kayitlar. Sinirlar (CIHAZ_SINIRI, BOLGE_SINIRI) bundan SONRA
    uygulanir ki sonuc, o cihazin hic olmadigi dosyaninkiyle ayni olsun.
    Butun uyeleri gizlenen bolge de (orn. "Kamera kosesi") tumuyle cikar:
    adi cihazi ele verirdi. Karisik bolge kalir, yalniz uyesi eksilir."""
    kayitlar, bolgeler = veri["cihazlar"], veri.get("bolgeler")
    gizlenen = {k for k in gizle if isinstance(k, str)}
    gizlenen |= {c["id"] for c in kayitlar
                 if isinstance(c, dict) and isinstance(c.get("id"), str)
                 and _ozel_mu(c)}
    kayitlar = [c for c in kayitlar
                if not (isinstance(c, dict) and isinstance(c.get("id"), str)
                        and c["id"] in gizlenen)]

    def yalniz_gizli(b):
        uyeler = b.get("cihazlar") if isinstance(b, dict) else None
        uyeler = [u for u in uyeler if isinstance(u, str)] if isinstance(
            uyeler, list) else []
        return bool(uyeler) and all(u in gizlenen for u in uyeler)

    if isinstance(bolgeler, list):
        bolgeler = [b for b in bolgeler if not yalniz_gizli(b)]
    return kayitlar, bolgeler


def _cihazlar(veri, yerler, eslesme):
    sonuc, gorulen = [], set()
    for c in veri[:CIHAZ_SINIRI]:
        if not isinstance(c, dict):
            continue
        cihaz = c.get("id")
        if (not isinstance(cihaz, str) or not _KIMLIK.match(cihaz)
                or cihaz in gorulen):
            continue
        gorulen.add(cihaz)
        x, y = yerler.get(cihaz, (_sayi(c.get("x")), _sayi(c.get("y"))))
        if x is None or y is None:
            x = y = None    # yeri bilinmiyor: listede var, cizimde yok
        no = c.get("no")
        sonuc.append({
            "id": cihaz, "ad": _ad(c.get("ad")) or cihaz,
            "tur": _ad(c.get("tur")) or "diger",
            "no": no if isinstance(no, int) and not isinstance(no, bool)
            and 0 <= no < 1000 else None,
            "x": x, "y": y, "kimlik": eslesme.get(cihaz)})
    return sonuc


def _bolgeler(veri, bilinen):
    sonuc, gorulen = [], set()
    for b in (veri if isinstance(veri, list) else [])[:BOLGE_SINIRI]:
        if not isinstance(b, dict):
            continue
        bolge = b.get("id")
        if (not isinstance(bolge, str) or not _KIMLIK.match(bolge)
                or bolge in gorulen):
            continue
        gorulen.add(bolge)
        uyeler = []
        for c in b.get("cihazlar") if isinstance(b.get("cihazlar"),
                                                  list) else []:
            if isinstance(c, str) and c in bilinen and c not in uyeler:
                uyeler.append(c)
        sonuc.append({"id": bolge, "ad": _ad(b.get("ad")) or bolge,
                      "cihazlar": uyeler})
    return sonuc


def _oku(dosya, sinir):
    """Dosyanin baytlari; yoksa ya da sinirdan buyukse None."""
    try:
        if not dosya.is_file() or dosya.stat().st_size > sinir:
            return None
        return dosya.read_bytes()
    except OSError:
        return None


def yukle(klasor, oda, cihazlar, bagli=None, gizle=None):
    """Odanin krokisi; klasor/dosya yoksa ya da bozuksa None.

    oda       odanin sade kimligi ("salon"); dosya adlari bundan kurulur
    cihazlar  cihaz kaydi — "kroki" alani krokideki kimligi soyler
    bagli     yonetilebilen (surucusu kurulmus) kayit kimlikleri; None =
              kayittaki hepsi
    gizle     None = her sey gorunur (izinli / yonetici). Kume (bos da
              olabilir) = misafir gorunumu: bu kroki kimlikleri ve kroki
              dosyasinda "ozel": true tasiyan kayitlar listeden, bolgelerden
              ve yer bilgisinden TUMUYLE cikar; butun uyeleri gizlenen bolge
              de cikar (bkz. _gizlenenleri_at, ev/erisim.py). Taban cizimin
              kendisi suzulmez: `ozel` cihaz yalniz <g id="cihaz-...">
              isareti olarak cizilmeli, cizime adi yazilmamali; "no"su en
              sonda olmali (aradan cikan numara bosluk birakir).
    """
    if not _ODA_KIMLIGI.match(oda):
        return None
    klasor = Path(klasor)
    ham_json = _oku(klasor / (oda + "-cihazlar.json"), JSON_SINIRI)
    ham_svg = _oku(klasor / (oda + "-plan.svg"), SVG_SINIRI)
    if ham_json is None or ham_svg is None:
        return None
    try:
        veri = json.loads(ham_json.decode("utf-8"))
    except ValueError:
        veri = None
    if (not isinstance(veri, dict) or not isinstance(veri.get("cihazlar"),
                                                     list)):
        print("kroki okunamadi: %s-cihazlar.json" % oda, file=sys.stderr)
        return None
    cizim = plan_temizle(ham_svg)
    if cizim is None:
        print("kroki okunamadi: %s-plan.svg" % oda, file=sys.stderr)
        return None
    eslesme = {}
    for kayit_kimligi, c in cihazlar.items():
        hedef = c.get("kroki")
        if (isinstance(hedef, str) and kimlik.sade(c.get("oda")) == oda
                and (bagli is None or kayit_kimligi in bagli)):
            eslesme.setdefault(hedef, kayit_kimligi)
    kayitlar, bolgeler = veri["cihazlar"], veri.get("bolgeler")
    if gizle is not None:
        kayitlar, bolgeler = _gizlenenleri_at(veri, gizle)
    liste = _cihazlar(kayitlar, cizim["yerler"], eslesme)
    if not liste:
        return None
    oda_bilgisi = veri.get("oda") if isinstance(veri.get("oda"), dict) else {}
    return {"oda": {"kimlik": oda, "ad": _ad(oda_bilgisi.get("ad")) or oda},
            "gorunum": cizim["gorunum"], "plan": cizim["plan"],
            "bolgeler": _bolgeler(bolgeler, {c["id"] for c in liste}),
            "cihazlar": liste}


def klasorler(kok):
    """Kok altinda krokisi olan odalar: {oda kimligi: klasor}.
    Bir klasor, icinde <ad>-cihazlar.json varsa oda krokisi sayilir."""
    bulunan = {}
    try:
        girdiler = sorted(Path(kok).iterdir())
    except OSError:
        return bulunan
    for girdi in girdiler:
        try:
            if (_ODA_KIMLIGI.match(girdi.name) and girdi.is_dir()
                    and (girdi / (girdi.name + "-cihazlar.json")).is_file()):
                bulunan[girdi.name] = girdi
        except OSError:
            continue
    return bulunan
