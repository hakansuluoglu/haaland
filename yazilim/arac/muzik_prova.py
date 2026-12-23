"""Muzik modu kuru provasi: bir ses dosyasinda lambalar NE YAPARDI?

Hicbir lambaya, dugume ya da aga dokunmaz; ses calmaz. Sesi analizciden
(ses/muzik_analiz.py) ve isik sefinden (ses/muzik_sef.py) gecirir, sahte
lambalara giden komutlari toplar; ozetini yazar, istenirse tarayicida
izlenen tek dosyalik bir sayfa uretir (sanal lambalar + sesin kendisi).

Kullanim (yazilim/ klasorunden):
    .venv/bin/python -m arac.muzik_prova sarki.wav
    .venv/bin/python -m arac.muzik_prova sarki.wav --html /tmp/muzik.html
    .venv/bin/python -m arac.muzik_prova --ornek tekno --sure 30
    .venv/bin/python -m arac.muzik_prova sarki.wav --stil sakin --saniye
    .venv/bin/python -m arac.muzik_prova --mikrofon 20     (sounddevice varsa)

Dosya: sikistirilmamis WAV (her ornek hizi, mono/stereo). mp3/m4a icin once
cevir:  ffmpeg -i sarki.mp3 -ac 1 -ar 16000 sarki.wav
--oda: temiz dosyayi odadaki uzak mikrofona benzetir (bas zayif, kisik,
dip gurultulu) — gercek hayata daha yakin sonuc.

Zaman modeli: saat = sesin kendi zamani. Analizci bir ornegi, dugumdeki
gibi 32 ms'lik paketlerle ve MIK_GECIKME_SN gec gorur; sef 25 ms'de bir
adim atar; her sahte lamba komutu ailesinin gecikmesi kadar sonra
"gorunur". Yani sayfada gordugun zamanlama, gercek gecikmeler tahmin
edildigi kadariyla gercekteki zamanlamadir.
"""
import argparse
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

YAZILIM = Path(__file__).resolve().parent.parent
if str(YAZILIM) not in sys.path:
    sys.path.insert(0, str(YAZILIM))

from arac import muzik_sentetik  # noqa: E402
from ses import muzik_analiz, muzik_sef  # noqa: E402

ORNEK_HIZI = muzik_analiz.ORNEK_HIZI
PAKET = 512                 # dugumun paketi: 32 ms
TIK_SN = 0.025              # ses/muzik_modu.py TIK_SN ile ayni
MIK_GECIKME_SN = 0.08       # ses/muzik_modu.py MIK_GECIKME_SN ile ayni
# Analiz ve sefin harcadigi sure ISLEMCI suresiyle olculur (duvar saati
# degil): makine baska islerle yukluyken beklenen sure sayilmaz, "gercek
# zamanin N kati" orani yukle sallanmaz. Testler sahte saatle degistirir.
_islemci_saati = time.process_time

# aile -> (iki komut arasi en az sure, komut -> isik gecikmesi). Gercek
# degerler ev/muzik_lamba.py'de; tests/test_arac_muzik_prova.py ikisinin
# ayni kaldigini denetler.
AILELER = {
    "wiz": (0.20, 0.06),
    "yeelight": (0.25, 0.10),
    "hue": (0.34, 0.20),
}
# Ornek dizilis, bes sahte lamba (iki WiZ, iki Yeelight, bir Hue): ad, aile
VARSAYILAN_LAMBALAR = (
    ("tv_sol", "wiz"), ("tv_sag", "wiz"), ("ayna", "yeelight"),
    ("hue_iris", "hue"), ("sari", "yeelight"),
)


class ProvaLamba:
    """Sahte lamba: gelen komutlari, gorunecekleri anla birlikte yazar."""

    def __init__(self, kimlik, aile, aralik_sn=None, gecikme_sn=None):
        self.kimlik = kimlik
        self.aile = aile
        varsayilan = AILELER.get(aile, (0.25, 0.1))
        self.aralik_sn = varsayilan[0] if aralik_sn is None else aralik_sn
        self.gecikme_sn = varsayilan[1] if gecikme_sn is None else gecikme_sn
        self.simdi = 0.0
        self.komutlar = []   # (gonderim ani, gorunme ani, rgb, parlaklik, ms)

    def goruntu_al(self):
        return {"acik": True, "parlaklik": 60}

    def baslat(self):
        pass

    def gonder(self, rgb, parlaklik, gecis_ms):
        self.komutlar.append((self.simdi, self.simdi + self.gecikme_sn,
                              tuple(rgb), int(parlaklik), int(gecis_ms)))

    def geri_yukle(self, goruntu):
        pass

    def kapat(self):
        pass


def varsayilan_lambalar():
    return [ProvaLamba(ad, aile) for ad, aile in VARSAYILAN_LAMBALAR]


# --- ses okuma ---------------------------------------------------------------

def wav_oku(yol):
    """WAV -> (float32 mono, 16 kHz). Her ornek hizi / kanal sayisi; 8, 16,
    24, 32 bit PCM. Baska bicim: ValueError (Turkce, ne yapilacagi yazili)."""
    try:
        with wave.open(str(yol), "rb") as dosya:
            kanal = dosya.getnchannels()
            genislik = dosya.getsampwidth()
            hiz = dosya.getframerate()
            ham = dosya.readframes(dosya.getnframes())
    except (wave.Error, EOFError) as hata:
        raise ValueError(
            "%s okunamadi (%s). Sikistirilmamis WAV gerekli; cevirmek icin: "
            "ffmpeg -i dosya -ac 1 -ar 16000 cikti.wav" % (yol, hata))
    if genislik == 1:
        veri = (np.frombuffer(ham, dtype=np.uint8).astype(np.float32)
                - 128.0) / 128.0
    elif genislik == 2:
        veri = np.frombuffer(ham, dtype="<i2").astype(np.float32) / 32768.0
    elif genislik == 3:
        b = np.frombuffer(ham, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        tam = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        tam = np.where(tam >= 1 << 23, tam - (1 << 24), tam)
        veri = tam.astype(np.float32) / float(1 << 23)
    elif genislik == 4:
        veri = np.frombuffer(ham, dtype="<i4").astype(np.float32) / float(
            1 << 31)
    else:
        raise ValueError("%s: %d baytlik ornek desteklenmiyor"
                         % (yol, genislik))
    if kanal > 1:
        veri = veri[:len(veri) // kanal * kanal].reshape(-1, kanal).mean(
            axis=1)
    return ornekle(veri, hiz)


def ornekle(veri, hiz):
    """Ornek hizini 16 kHz'e cevirir (asagi inerken once kaba bir alcak
    geciren: analiz icin yeterli, dinlemek icin degil)."""
    veri = np.asarray(veri, dtype=np.float32)
    if hiz == ORNEK_HIZI or len(veri) == 0:
        return veri
    if hiz > ORNEK_HIZI:
        izge = np.fft.rfft(veri)
        f = np.fft.rfftfreq(len(veri), 1.0 / hiz)
        izge[f > 0.45 * ORNEK_HIZI] = 0.0
        veri = np.fft.irfft(izge, len(veri))
    adet = int(round(len(veri) * ORNEK_HIZI / float(hiz)))
    eski = np.arange(len(veri)) / float(hiz)
    yeni = np.arange(adet) / float(ORNEK_HIZI)
    return np.interp(yeni, eski, veri).astype(np.float32)


def wav_yaz(yol, ses):
    """float32 mono 16 kHz -> 16 bit WAV (sentetik ornegi sayfada dinlemek
    icin). Kisik sesi duyulur duzeye ceker."""
    ses = np.asarray(ses, dtype=np.float32)
    tepe = float(np.max(np.abs(ses))) if len(ses) else 0.0
    if tepe > 0:
        ses = ses * (0.8 / tepe)
    with wave.open(str(yol), "wb") as dosya:
        dosya.setnchannels(1)
        dosya.setsampwidth(2)
        dosya.setframerate(ORNEK_HIZI)
        dosya.writeframes((np.clip(ses, -1, 1) * 32767).astype("<i2")
                          .tobytes())


def mikrofondan(sure_sn, sd=None):
    """Varsayilan mikrofondan sure_sn kayit (sounddevice kuruluysa)."""
    if sd is None:
        try:
            import sounddevice as sd
        except Exception as hata:
            raise ValueError("mikrofon icin sounddevice gerekli (%s)" % hata)
    kayit = sd.rec(int(sure_sn * ORNEK_HIZI), samplerate=ORNEK_HIZI,
                   channels=1, dtype="float32")
    sd.wait()
    return np.asarray(kayit, dtype=np.float32).reshape(-1)


# --- prova -------------------------------------------------------------------

class Sonuc:
    """Provanin ciktisi (yalniz veri)."""

    def __init__(self):
        self.sure_sn = 0.0
        self.lambalar = []        # ProvaLamba
        self.olcumler = []        # saniyede bir: {"t", "rms", "seviye", ...}
        self.stiller = []         # (an, stil adi) — degisim anlari
        self.vuruslar = []        # sefin kullandigi izgaradan vurus anlari
        self.bitis_nedeni = None
        self.analiz_sn = 0.0      # analizcinin harcadigi islemci suresi
        self.sef_sn = 0.0
        self.denetim = {}

    @property
    def hiz_kati(self):
        """Gercek zamanin kac kati hizli (analiz + sef)."""
        harcanan = self.analiz_sn + self.sef_sn
        return self.sure_sn / harcanan if harcanan > 0 else float("inf")


def prova(ses, lambalar=None, stil=None, taban=muzik_sef.TABAN,
          tavan=muzik_sef.TAVAN, mik_gecikme_sn=MIK_GECIKME_SN,
          tik_sn=TIK_SN, sessiz_esik=None, sef_ayar=None):
    """ses: float32 mono 16 kHz. Sonuc dondurur."""
    ses = np.asarray(ses, dtype=np.float32)
    sonuc = Sonuc()
    sonuc.sure_sn = len(ses) / float(ORNEK_HIZI)
    sonuc.lambalar = list(lambalar) if lambalar is not None \
        else varsayilan_lambalar()
    analizci = muzik_analiz.MuzikAnalizci(
        **({} if sessiz_esik is None else {"sessiz_esik": sessiz_esik}))
    ayar = dict(sef_ayar or {})
    sef = muzik_sef.IsikSefi(sonuc.lambalar, depo=None, taban=taban,
                             tavan=tavan, stil=stil, **ayar)
    sef.baslat()

    beslenen = 0
    son_stil = None
    son_vurus = None
    sonraki_olcum = 1.0
    adim_sayisi = int(sonuc.sure_sn / tik_sn) + 1
    for i in range(adim_sayisi):
        t = i * tik_sn
        # t aninda dugumden gelmis olan paketler
        gelen = int(max(0.0, t - mik_gecikme_sn) * ORNEK_HIZI) // PAKET * PAKET
        bas = _islemci_saati()
        while beslenen + PAKET <= min(gelen, len(ses)):
            analizci.besle(ses[beslenen:beslenen + PAKET])
            beslenen += PAKET
        analiz = analizci.durum() if beslenen else None
        ara = _islemci_saati()
        sonuc.analiz_sn += ara - bas
        izgara = None
        if (analiz is not None and analiz.vurus_ornek is not None
                and analiz.periyot_ornek):
            izgara = (analiz.vurus_ornek / float(ORNEK_HIZI),
                      analiz.periyot_ornek / float(ORNEK_HIZI))
        for lamba in sonuc.lambalar:
            lamba.simdi = t
        devam = sef.adim(t, analiz, izgara)
        sonuc.sef_sn += _islemci_saati() - ara
        if not devam:
            sonuc.bitis_nedeni = sef.bitis_nedeni
            break
        ozet = sef.ozet()
        if ozet["stil"] != son_stil:
            son_stil = ozet["stil"]
            sonuc.stiller.append((round(t, 3), son_stil))
        if izgara is not None and not (analiz and analiz.sessiz):
            # izgaradaki, t'den onceki son vurus
            periyot = izgara[1]
            vurus = izgara[0] + np.floor((t - izgara[0]) / periyot) * periyot
            if son_vurus is None or vurus - son_vurus > 0.5 * periyot:
                son_vurus = float(vurus)
                sonuc.vuruslar.append(round(son_vurus, 3))
        if t >= sonraki_olcum:
            sonraki_olcum += 1.0
            sonuc.olcumler.append(_olcum(t, analiz, son_stil))
    sef.bitir(0.5)
    sonuc.denetim = denetle(sonuc.lambalar, taban, tavan)
    return sonuc


def _olcum(t, analiz, stil):
    if analiz is None:
        return {"t": round(t, 2), "stil": stil, "sessiz": True}

    def yuvarla(deger, hane):
        return None if deger is None else round(float(deger), hane)

    return {
        "t": round(t, 2), "stil": stil, "sessiz": bool(analiz.sessiz),
        "rms": yuvarla(analiz.rms, 5), "seviye": yuvarla(analiz.seviye, 2),
        "tempo": yuvarla(analiz.tempo_bpm, 1),
        "netlik": yuvarla(analiz.netlik, 2),
        "enerji": yuvarla(analiz.enerji, 2),
        "karar": analiz.stil,
        "baslangic_hizi": yuvarla(analiz.baslangic_hizi, 1),
    }


def denetle(lambalar, taban=muzik_sef.TABAN, tavan=muzik_sef.TAVAN):
    """Lambalara GIDEN komut akisinda guvenlik kurallari tutmus mu?
    Sayilari dondurur; "ihlaller" bos olmali."""
    ihlaller = []
    buyuk_anlar = set()
    en_kisa_aralik = None
    en_kisa_gecis = None
    en_cok_donus = 0
    alt, ust = None, None
    for lamba in lambalar:
        onceki_p, onceki_an, yon = None, None, 0
        donusler = []
        for an, _, _, p, gecis in lamba.komutlar:
            alt = p if alt is None else min(alt, p)
            ust = p if ust is None else max(ust, p)
            en_kisa_gecis = gecis if en_kisa_gecis is None else min(
                en_kisa_gecis, gecis)
            if onceki_an is not None:
                aralik = an - onceki_an
                en_kisa_aralik = aralik if en_kisa_aralik is None else min(
                    en_kisa_aralik, aralik)
                if aralik < max(muzik_sef.EN_AZ_ARALIK_SN,
                                lamba.aralik_sn) - 1e-6:
                    ihlaller.append("%s: %.3f sn arayla komut (%.2f sn'de)"
                                    % (lamba.kimlik, aralik, an))
            if onceki_p is not None:
                if abs(p - onceki_p) >= muzik_sef.BUYUK_ADIM:
                    buyuk_anlar.add(round(an, 6))
                yeni = (p > onceki_p) - (p < onceki_p)
                if yeni and yon and yeni != yon:
                    donusler.append(an)
                if yeni:
                    yon = yeni
            onceki_p, onceki_an = p, an
        for i, an in enumerate(donusler):
            adet = sum(1 for d in donusler[i:] if d - an < 1.0)
            en_cok_donus = max(en_cok_donus, adet)
    anlar = sorted(buyuk_anlar)
    en_cok_buyuk = 0
    for i, an in enumerate(anlar):
        adet = sum(1 for d in anlar[i:] if d - an < 1.0)
        en_cok_buyuk = max(en_cok_buyuk, adet)
    if en_cok_buyuk > muzik_sef.BUYUK_ADIM_SINIRI:
        ihlaller.append("1 sn'de %d buyuk parlaklik adimi" % en_cok_buyuk)
    if en_cok_donus > muzik_sef.YON_DEGISIMI_SINIRI:
        ihlaller.append("1 sn'de %d yon degisimi" % en_cok_donus)
    if en_kisa_gecis is not None and en_kisa_gecis < muzik_sef.EN_AZ_GECIS_MS:
        ihlaller.append("%d ms gecis" % en_kisa_gecis)
    if alt is not None and (alt < taban or ust > tavan):
        ihlaller.append("parlaklik %d..%d (sinir %d..%d)"
                        % (alt, ust, taban, tavan))
    return {
        "ihlaller": ihlaller,
        "buyuk_adim_1sn": en_cok_buyuk,
        "yon_degisimi_1sn": en_cok_donus,
        "en_kisa_aralik_sn": en_kisa_aralik,
        "en_kisa_gecis_ms": en_kisa_gecis,
        "parlaklik": (alt, ust),
    }


# --- yazi ciktisi ------------------------------------------------------------

def _sure_yaz(t):
    return "%d:%02d" % (int(t) // 60, int(t) % 60)


def _lamba_durumu(lamba, t):
    """t aninda gorunen (rgb, parlaklik) — gecisler hesaba katilmaz."""
    son = None
    for _, gorunme, rgb, p, _ in lamba.komutlar:
        if gorunme > t:
            break
        son = (rgb, p)
    return son


def yazi(sonuc, saniye=False, renkli=False):
    """Insan icin ozet (satir listesi). saniye=True: saniye saniye dokum."""
    satirlar = []
    ekle = satirlar.append
    ekle("sure %s — analiz+sef gercek zamanin %.0f kati hizinda "
         "(analiz %.2f sn, sef %.2f sn islemci)"
         % (_sure_yaz(sonuc.sure_sn), sonuc.hiz_kati, sonuc.analiz_sn,
            sonuc.sef_sn))
    if sonuc.bitis_nedeni:
        ekle("mod kendiliginden biterdi: %s" % sonuc.bitis_nedeni)
    ekle("")
    ekle("stil akisi:")
    for i, (an, stil) in enumerate(sonuc.stiller):
        son = sonuc.stiller[i + 1][0] if i + 1 < len(sonuc.stiller) \
            else sonuc.sure_sn
        ekle("  %s - %s  %s" % (_sure_yaz(an), _sure_yaz(son), stil))
    tempolar = [o["tempo"] for o in sonuc.olcumler if o.get("tempo")]
    if tempolar:
        ekle("tempo: ortanca %.0f BPM (olcumlerin %%%d'inde vurus bulundu)"
             % (float(np.median(tempolar)),
                100 * len(tempolar) // max(1, len(sonuc.olcumler))))
    else:
        ekle("tempo: vurus bulunamadi (isik vurussuz, yavas akar)")
    seviyeler = [o["rms"] for o in sonuc.olcumler if o.get("rms")]
    if seviyeler:
        ekle("ses duzeyi (rms): ortanca %.4f, en az %.4f, en cok %.4f"
             % (float(np.median(seviyeler)), min(seviyeler), max(seviyeler)))
    ekle("")
    ekle("lambalar (komut sayisi, saniyede ortalama, parlaklik araligi):")
    for lamba in sonuc.lambalar:
        ps = [k[3] for k in lamba.komutlar]
        ekle("  %-9s %-8s %5d komut  %.2f/sn  parlaklik %s"
             % (lamba.kimlik, lamba.aile, len(lamba.komutlar),
                len(lamba.komutlar) / max(1e-9, sonuc.sure_sn),
                "%d-%d" % (min(ps), max(ps)) if ps else "-"))
    d = sonuc.denetim
    ekle("")
    ekle("guvenlik denetimi: %s"
         % ("TEMIZ" if not d.get("ihlaller") else "IHLAL VAR"))
    ekle("  1 sn'de en cok %d buyuk parlaklik adimi (sinir %d), "
         "%d yon degisimi (sinir %d)"
         % (d.get("buyuk_adim_1sn", 0), muzik_sef.BUYUK_ADIM_SINIRI,
            d.get("yon_degisimi_1sn", 0), muzik_sef.YON_DEGISIMI_SINIRI))
    if d.get("en_kisa_aralik_sn") is not None:
        ekle("  en kisa komut araligi %.2f sn, en kisa gecis %d ms"
             % (d["en_kisa_aralik_sn"], d["en_kisa_gecis_ms"]))
    for ihlal in d.get("ihlaller", []):
        ekle("  ! " + ihlal)
    if saniye:
        ekle("")
        ekle("  an   stil     tempo enerji seviye | "
             + " ".join("%-12s" % l.kimlik for l in sonuc.lambalar))
        for o in sonuc.olcumler:
            hucreler = []
            for lamba in sonuc.lambalar:
                durum = _lamba_durumu(lamba, o["t"])
                if durum is None:
                    hucreler.append("%-12s" % "-")
                    continue
                rgb, p = durum
                metin = "#%02x%02x%02x %3d" % (rgb[0], rgb[1], rgb[2], p)
                if renkli:
                    k = 0.3 + 0.7 * p / 100.0
                    metin = "\x1b[48;2;%d;%d;%dm  \x1b[0m %s" % (
                        int(rgb[0] * k), int(rgb[1] * k), int(rgb[2] * k),
                        metin)
                    hucreler.append(metin + " ")
                else:
                    hucreler.append("%-12s" % metin)
            ekle("%5s %-8s %5s %6s %6s | %s" % (
                _sure_yaz(o["t"]), o.get("stil") or "-",
                "-" if not o.get("tempo") else "%.0f" % o["tempo"],
                "-" if o.get("enerji") is None else "%.2f" % o["enerji"],
                "sessiz" if o.get("sessiz") else (
                    "-" if o.get("seviye") is None else "%.2f" % o["seviye"]),
                " ".join(hucreler)))
    return satirlar


# --- sayfa -------------------------------------------------------------------

_SAYFA = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Müzik modu provası</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #0b0c0f; color: #d9dbe1;
         font: 15px/1.45 -apple-system, "Segoe UI", system-ui, sans-serif; }
  main { max-width: 980px; margin: 0 auto; padding: 28px 20px 48px; }
  h1 { font-size: 17px; font-weight: 600; margin: 0 0 2px; }
  .alt { color: #8a8f9c; font-size: 13px; margin: 0 0 22px; }
  .oda { display: flex; justify-content: space-between; gap: 8px;
         background: #101216; border-radius: 14px; padding: 46px 18px 20px; }
  .lamba { flex: 1; text-align: center; min-width: 0; }
  .isik { width: 74px; height: 74px; border-radius: 50%; margin: 0 auto 30px;
          background: #15171c; }
  .ad { font-size: 13px; color: #c3c6cf; }
  .aile { font-size: 11px; color: #6f7481; letter-spacing: .04em; }
  .deger { font: 11px ui-monospace, Menlo, monospace; color: #6f7481;
           margin-top: 4px; }
  .durum { display: flex; flex-wrap: wrap; gap: 6px 26px; margin: 20px 2px 10px;
           font-size: 13px; color: #8a8f9c; }
  .durum b { color: #e6e8ee; font-weight: 600; }
  canvas { width: 100%; height: 120px; display: block; background: #101216;
           border-radius: 10px; cursor: pointer; }
  .kumanda { display: flex; align-items: center; gap: 14px; margin: 14px 0; }
  button { background: #e6e8ee; color: #0b0c0f; border: 0; border-radius: 8px;
           padding: 8px 18px; font: inherit; font-weight: 600; cursor: pointer; }
  audio { flex: 1; height: 34px; }
  .not { color: #6f7481; font-size: 12px; margin-top: 16px; }
</style>
</head>
<body>
<main>
  <h1>Müzik modu provası</h1>
  <p class="alt" id="baslik"></p>
  <div class="oda" id="oda"></div>
  <div class="durum">
    <span>stil <b id="stil">-</b></span>
    <span>tempo <b id="tempo">-</b></span>
    <span>enerji <b id="enerji">-</b></span>
    <span>ses düzeyi <b id="seviye">-</b></span>
    <span>an <b id="an">0:00</b></span>
  </div>
  <canvas id="cizgi" width="1880" height="240"></canvas>
  <div class="kumanda">
    <button id="oynat">Oynat</button>
    <audio id="ses" controls preload="auto"></audio>
  </div>
  <p class="not">Bu sayfa bir provadır: hiçbir lambaya komut gitmedi.
  Üstteki şerit ses düzeyini (çizgi), enerjiyi (soluk dolgu), bulunan
  vuruşları (çentikler) ve stili (alt bant) gösterir; tıklayınca o ana
  gider. Ses dosyası açılamazsa prova sessiz oynar.</p>
</main>
<script>
const VERI = __VERI__;
const STIL_RENGI = {enerjik: "#ff3fb4", notr: "#5ad1c4", sakin: "#ff9a4a",
                    dinlenme: "#6f7481"};
const oda = document.getElementById("oda");
const kutular = VERI.lambalar.map(l => {
  const d = document.createElement("div");
  d.className = "lamba";
  d.innerHTML = '<div class="isik"></div><div class="ad"></div>' +
                '<div class="aile"></div><div class="deger"></div>';
  d.children[1].textContent = l.ad;
  d.children[2].textContent = l.aile;
  oda.appendChild(d);
  return {isik: d.children[0], deger: d.children[3], komutlar: l.komutlar};
});
document.getElementById("baslik").textContent = VERI.baslik;

// komutlar: [gorunme, r, g, b, p, gecis_ms]. gecisler ust uste binebildigi icin durum, komut komut ilerletilir
function durumIlerlet(komutlar, t) {
  let s = null;
  for (let i = 0; i < komutlar.length; i++) {
    const k = komutlar[i];
    if (k[0] > t) break;
    const son = (i + 1 < komutlar.length && komutlar[i + 1][0] <= t)
      ? komutlar[i + 1][0] : t;
    const hedef = [k[1], k[2], k[3], k[4]];
    if (s === null) { s = hedef; continue; }
    const oran = Math.min(1, (son - k[0]) * 1000 / Math.max(1, k[5]));
    s = s.map((v, j) => v + (hedef[j] - v) * oran);
  }
  return s;
}
function lambalariCiz(t) {
  for (const k of kutular) {
    const s = durumIlerlet(k.komutlar, t);
    if (!s) {
      k.isik.style.background = "#15171c"; k.isik.style.boxShadow = "none";
      k.deger.textContent = "-"; continue;
    }
    const p = s[3] / 100, g = 0.25 + 0.75 * p;
    const c = [s[0] * g, s[1] * g, s[2] * g].map(Math.round);
    k.isik.style.background = `rgb(${c[0]},${c[1]},${c[2]})`;
    k.isik.style.boxShadow =
      `0 0 ${18 + 70 * p}px ${4 + 26 * p}px rgba(${c[0]},${c[1]},${c[2]},${0.25 + 0.5 * p})`;
    k.deger.textContent = "%" + Math.round(s[3]);
  }
}
const tuval = document.getElementById("cizgi"), cz = tuval.getContext("2d");
function seritCiz(t) {
  const W = tuval.width, H = tuval.height, S = VERI.sure;
  cz.clearRect(0, 0, W, H);
  const x = an => an / S * W;
  // stil bandi
  VERI.stiller.forEach((s, i) => {
    const son = i + 1 < VERI.stiller.length ? VERI.stiller[i + 1][0] : S;
    cz.fillStyle = STIL_RENGI[s[1]] || "#444";
    cz.fillRect(x(s[0]), H - 14, x(son) - x(s[0]), 14);
  });
  // enerji dolgusu
  cz.fillStyle = "rgba(255,255,255,0.07)";
  cz.beginPath(); cz.moveTo(0, H - 18);
  for (const o of VERI.olcumler)
    cz.lineTo(x(o.t), H - 18 - (o.enerji || 0) * (H - 40));
  cz.lineTo(W, H - 18); cz.fill();
  // vuruslar
  cz.fillStyle = "rgba(255,255,255,0.22)";
  for (const v of VERI.vuruslar) cz.fillRect(x(v), 0, 1, 10);
  // ses duzeyi
  cz.strokeStyle = "#d9dbe1"; cz.lineWidth = 2; cz.beginPath();
  VERI.olcumler.forEach((o, i) => {
    const y = H - 18 - (o.sessiz ? 0 : (o.seviye || 0)) * (H - 40);
    if (i) cz.lineTo(x(o.t), y); else cz.moveTo(x(o.t), y);
  });
  cz.stroke();
  // oynatma cizgisi
  cz.fillStyle = "#ffffff"; cz.fillRect(x(t) - 1, 0, 2, H);
}
function yaziCiz(t) {
  let o = null;
  for (const m of VERI.olcumler) { if (m.t > t + 1) break; o = m; }
  const yaz = (id, v) => document.getElementById(id).textContent = v;
  yaz("stil", o && o.stil ? o.stil : "-");
  yaz("tempo", o && o.tempo ? Math.round(o.tempo) + " BPM" : "-");
  yaz("enerji", o && o.enerji != null ? o.enerji.toFixed(2) : "-");
  yaz("seviye", o ? (o.sessiz ? "sessiz" : (o.seviye ?? 0).toFixed(2)) : "-");
  yaz("an", Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0"));
}
const ses = document.getElementById("ses"), dugme = document.getElementById("oynat");
let sesVar = false, sessizBas = null, sessizAn = 0, oynuyor = false;
if (VERI.ses) {
  ses.src = VERI.ses;
  ses.addEventListener("canplay", () => { sesVar = true; });
  ses.addEventListener("error", () => { sesVar = false; ses.style.display = "none"; });
  ses.addEventListener("play", () => { oynuyor = true; dugme.textContent = "Duraklat"; });
  ses.addEventListener("pause", () => { oynuyor = false; dugme.textContent = "Oynat"; });
} else { ses.style.display = "none"; }
function simdi() {
  if (sesVar) return ses.currentTime;
  if (sessizBas === null) return sessizAn;
  return Math.min(VERI.sure, sessizAn + (performance.now() - sessizBas) / 1000);
}
dugme.addEventListener("click", () => {
  if (sesVar) { if (ses.paused) ses.play(); else ses.pause(); return; }
  if (sessizBas === null) {
    if (sessizAn >= VERI.sure) sessizAn = 0;
    sessizBas = performance.now(); dugme.textContent = "Duraklat";
  } else {
    sessizAn = simdi(); sessizBas = null; dugme.textContent = "Oynat";
  }
});
tuval.addEventListener("click", e => {
  const r = tuval.getBoundingClientRect();
  const t = (e.clientX - r.left) / r.width * VERI.sure;
  if (sesVar) ses.currentTime = t;
  else { sessizAn = t; if (sessizBas !== null) sessizBas = performance.now(); }
});
function kare() {
  const t = simdi();
  lambalariCiz(t); seritCiz(t); yaziCiz(t);
  requestAnimationFrame(kare);
}
kare();
</script>
</body>
</html>
"""


def sayfa_verisi(sonuc, baslik="", ses_adresi=None):
    return {
        "baslik": baslik,
        "sure": round(sonuc.sure_sn, 3),
        "ses": ses_adresi,
        "lambalar": [{
            "ad": lamba.kimlik, "aile": lamba.aile,
            "komutlar": [[round(gorunme, 3), rgb[0], rgb[1], rgb[2], p, ms]
                         for _, gorunme, rgb, p, ms in lamba.komutlar],
        } for lamba in sonuc.lambalar],
        "stiller": [list(s) for s in sonuc.stiller],
        "vuruslar": sonuc.vuruslar,
        "olcumler": sonuc.olcumler,
    }


def html_yaz(yol, sonuc, baslik="", ses_adresi=None):
    """Tek dosyalik sayfa (dis kaynak yok). ses_adresi: sayfanin calacagi
    ses dosyasinin adresi (file://...), yoksa sessiz oynar."""
    veri = json.dumps(sayfa_verisi(sonuc, baslik, ses_adresi),
                      ensure_ascii=False).replace("</", "<\\/")
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(_SAYFA.replace("__VERI__", veri), encoding="utf-8")
    return yol


# --- komut satiri ------------------------------------------------------------

def main(argv=None, cikti=print, sd=None):
    ayristirici = argparse.ArgumentParser(
        prog="arac.muzik_prova",
        description="Muzik modu kuru provasi: lambalara dokunmadan, bir ses "
                    "dosyasinda isiklarin ne yapacagini gosterir.")
    ayristirici.add_argument("dosya", nargs="?", help="WAV dosyasi")
    ayristirici.add_argument("--ornek", choices=sorted(
        muzik_sentetik.ORNEKLER), help="dosya yerine sentetik ornek")
    ayristirici.add_argument("--mikrofon", type=float, metavar="SN",
                             help="varsayilan mikrofondan SN saniye kaydet "
                                  "(sounddevice varsa)")
    ayristirici.add_argument("--sure", type=float, default=30.0,
                             help="--ornek suresi (sn)")
    ayristirici.add_argument("--stil", choices=muzik_sef.SECILEBILIR,
                             help="stili zorla (yoksa muzige gore)")
    ayristirici.add_argument("--oda", action="store_true",
                             help="temiz dosyayi uzak oda mikrofonuna benzet")
    ayristirici.add_argument("--taban", type=int, default=muzik_sef.TABAN)
    ayristirici.add_argument("--tavan", type=int, default=muzik_sef.TAVAN)
    ayristirici.add_argument("--saniye", action="store_true",
                             help="saniye saniye dokum")
    ayristirici.add_argument("--renkli", action="store_true",
                             help="dokumde renk kutulari (24 bit terminal)")
    ayristirici.add_argument("--html", metavar="YOL",
                             help="tarayicida izlenecek sayfayi buraya yaz")
    ayristirici.add_argument("--json", metavar="YOL",
                             help="ham sonucu (komutlar, olcumler) buraya yaz")
    secim = ayristirici.parse_args(argv)

    kaynaklar = [k for k in (secim.dosya, secim.ornek, secim.mikrofon)
                 if k is not None]
    if len(kaynaklar) != 1:
        cikti("Tek bir kaynak ver: bir WAV dosyasi, --ornek AD ya da "
              "--mikrofon SN.")
        return 2
    ses_adresi = None
    try:
        if secim.dosya:
            ses = wav_oku(secim.dosya)
            baslik = Path(secim.dosya).name
            ses_adresi = Path(secim.dosya).resolve().as_uri()
        elif secim.ornek:
            ses = muzik_sentetik.ORNEKLER[secim.ornek](secim.sure)
            baslik = "sentetik örnek: %s" % secim.ornek
        else:
            ses = mikrofondan(secim.mikrofon, sd=sd)
            baslik = "mikrofon kaydı"
    except (ValueError, OSError) as hata:
        cikti(str(hata))
        return 1
    if len(ses) < ORNEK_HIZI:
        cikti("Ses 1 saniyeden kisa; prova icin en az birkac saniye gerek.")
        return 1
    dinlenecek = ses
    if secim.oda or secim.ornek:
        ses = muzik_sentetik.mikrofon_gibi(ses)
        baslik += " (oda mikrofonu benzetimi)"

    sonuc = prova(ses, stil=secim.stil, taban=secim.taban, tavan=secim.tavan)
    cikti(baslik)
    for satir in yazi(sonuc, saniye=secim.saniye, renkli=secim.renkli):
        cikti(satir)
    if secim.html:
        yol = Path(secim.html)
        if ses_adresi is None:
            ses_dosyasi = yol.with_suffix(".wav")
            yol.parent.mkdir(parents=True, exist_ok=True)
            wav_yaz(ses_dosyasi, dinlenecek)
            ses_adresi = ses_dosyasi.resolve().as_uri()
        html_yaz(yol, sonuc, baslik, ses_adresi)
        cikti("")
        cikti("sayfa: %s  (tarayicida ac; Oynat'a bas)" % yol)
    if secim.json:
        Path(secim.json).write_text(json.dumps(
            sayfa_verisi(sonuc, baslik, ses_adresi), ensure_ascii=False),
            encoding="utf-8")
        cikti("json: %s" % secim.json)
    return 0 if not sonuc.denetim.get("ihlaller") else 3


if __name__ == "__main__":
    sys.exit(main())
