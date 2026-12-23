"""Sureli tur kaydi: ses ayirma yontemlerini gercek sesle olcebilmek icin
yalniz uyanma -> tur kapanisi arasindaki sesi iki kanalli kaydeder.

Bu, evin icinde bir mikrofon kaydidir: KENDILIGINDEN ACILMAZ, kendiliginden
biter. Kayit yalniz uc kosul birden saglaninca yapilir:
  SES_TUR_KAYIT=1
  SES_TUR_KAYIT_BITIS=<ISO tarih-saat>  zorunlu; gelecekte ve en cok 31 gun
                                        sonra (saat dilimsizse yerel saat)
  sinirlar asilmamis: SES_TUR_KAYIT_EN_COK (tur, vars. 200) ve
                      SES_TUR_KAYIT_EN_COK_MB (toplam, vars. 300)
Bitis gelince ya da sinir dolunca kayit durur, kayda tek satir duser.
Klasor: SES_TUR_KAYIT_KLASOR; varsayilani durum klasorundeki `tur-kayit`
(kurulum/kur.sh kurulumunda /var/lib/haaland/.local/state/haaland/tur-kayit).
Klasor 0700, dosyalar 0600.

Pencere: ses dugumu uyandi (ag is parcacigi, AgKaynagi.uyandi) -> dinleyici
o turu kapatti. Dinleyicinin acmadigi uyanma (muzik modu) diske gitmez;
oturum ici devam turlari ayri dosyadir; tur basina en cok TUR_UST_SN sn.
Tur basina uc dosya, ortak UTC zaman damgali ad (ornek
20260101T120000.000Z):
  <ad>-tur.wav   16 kHz, 16 bit; stereo: sol = kanal 0 (dinleyicinin
                 konusma yolu), sag = kanal 1 (dugumun ikinci kanali).
                 Kanal 1 hic gelmediyse mono.
  <ad>-stt.wav   STT'ye giden cumlenin birebir baytlari (turda birden cok
                 STT cagrisi olduysa -stt-2.wav ...); STT cagrilmadiysa yok.
  <ad>.json      tur bilgisi (zaman, tur turu, seviyeler, arka plan /
                 esikler, konusma indeksleri, dokum, sonuc, kisma durumu).

Musluk ag is parcaciginda yalniz bellege ekler; diske yazma tur
kapanisinda, arka planda. Kaydin hicbir hatasi konusma yolunu etkilemez.

Komut satiri:
    python -m ses.tur_kayit durum [--klasor YOL]
    python -m ses.tur_kayit sil   [--klasor YOL]
kurulum/kur.sh kurulumunda servis kullanicisiyla:
    sudo kurulum/arac.sh ses.tur_kayit durum
"""
import collections
import datetime
import io
import json
import os
import queue
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

ORNEK_HIZI = 16000
PARCA_ORNEK = 4000          # dinleyicinin parca boyu (0.25 sn)
TUR_UST_SN = 20             # tur basina en cok bu kadar ses
STT_EN_COK = 5              # tur basina en cok bu kadar STT dosyasi
VARSAYILAN_EN_COK_TUR = 200
VARSAYILAN_EN_COK_MB = 300
BITIS_EN_UZAK_GUN = 31      # unutulan kayit aylarca surmesin
KLASOR_ADI = "tur-kayit"

Ayar = collections.namedtuple(
    "Ayar", "acik neden bitis bitis_metni klasor en_cok_tur en_cok_bayt")


def klasor_varsayilan(ortam=None):
    """Durum klasoru (ses_secimi.durum_dizini) altindaki tur-kayit."""
    from ses import ses_secimi
    return ses_secimi.durum_dizini(ortam) / KLASOR_ADI


def _pozitif_tam(ham, varsayilan):
    try:
        deger = int(ham)
    except (TypeError, ValueError):
        return varsayilan
    return deger if deger > 0 else varsayilan


def ayar_oku(ortam=None, simdi=None):
    """Ortamdan kayit ayari. Kosullar saglanmazsa acik=False, neden dolu."""
    ortam = os.environ if ortam is None else ortam
    simdi = time.time() if simdi is None else simdi
    klasor = Path(ortam.get("SES_TUR_KAYIT_KLASOR")
                  or klasor_varsayilan(ortam))
    en_cok = _pozitif_tam(ortam.get("SES_TUR_KAYIT_EN_COK"),
                          VARSAYILAN_EN_COK_TUR)
    en_cok_bayt = _pozitif_tam(ortam.get("SES_TUR_KAYIT_EN_COK_MB"),
                               VARSAYILAN_EN_COK_MB) * 1024 * 1024

    def kapali(neden, bitis_metni=None):
        return Ayar(False, neden, None, bitis_metni, klasor, en_cok,
                    en_cok_bayt)
    if ortam.get("SES_TUR_KAYIT") != "1":
        return kapali(None)
    ham = (ortam.get("SES_TUR_KAYIT_BITIS") or "").strip()
    if not ham:
        return kapali("SES_TUR_KAYIT_BITIS yok — bitis zorunlu")
    try:
        bitis = datetime.datetime.fromisoformat(ham)
    except ValueError:
        return kapali("SES_TUR_KAYIT_BITIS okunamadi: %r" % ham[:40])
    if bitis.tzinfo is None:
        bitis = bitis.astimezone()   # saat dilimsiz: yerel saat
    bitis_sn = bitis.timestamp()
    metin = bitis.isoformat(timespec="seconds")
    if bitis_sn <= simdi:
        return kapali("bitis gecmiste: %s" % metin, metin)
    if bitis_sn > simdi + BITIS_EN_UZAK_GUN * 86400:
        return kapali("bitis %d gunden uzak: %s" % (BITIS_EN_UZAK_GUN, metin),
                      metin)
    return Ayar(True, None, bitis_sn, metin, klasor, en_cok, en_cok_bayt)


def acilis_satiri(ayar):
    if ayar.acik:
        return "tur kaydi: ACIK (bitis %s, klasor %s, en cok %d tur)" % (
            ayar.bitis_metni, ayar.klasor, ayar.en_cok_tur)
    if ayar.neden:
        return "tur kaydi: kapali (%s)" % ayar.neden
    return "tur kaydi: kapali"


def _kayit_dosyasi_mi(ad):
    return ad.endswith((".wav", ".json")) and not ad.startswith(".")


def klasor_ozeti(klasor):
    """(tur sayisi, toplam bayt, dosya sayisi) — klasor yoksa sifir."""
    tur = bayt = adet = 0
    try:
        girdiler = list(os.scandir(klasor))
    except OSError:
        return 0, 0, 0
    for g in girdiler:
        if not g.is_file() or not _kayit_dosyasi_mi(g.name):
            continue
        adet += 1
        bayt += g.stat().st_size
        if g.name.endswith(".json"):
            tur += 1
    return tur, bayt, adet


def _seviyeler(ses):
    if ses is None or not len(ses):
        return [] if ses is not None else None
    return [round(float(np.sqrt((ses[i:i + PARCA_ORNEK] ** 2).mean())), 4)
            for i in range(0, len(ses), PARCA_ORNEK)]


def _pcm16(ses):
    return (np.clip(ses, -1.0, 1.0) * 32767).astype(np.int16)


def _wav(kanallar):
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(len(kanallar))
        w.setsampwidth(2)
        w.setframerate(ORNEK_HIZI)
        if len(kanallar) == 1:
            w.writeframes(_pcm16(kanallar[0]).tobytes())
        else:
            w.writeframes(np.stack([_pcm16(k) for k in kanallar], axis=1)
                          .tobytes())
    return tampon.getvalue()


def _jsona(deger):
    """numpy sayilari vb. JSON'a: sayi ise sayi, degilse metin."""
    if hasattr(deger, "item"):
        return deger.item()
    return str(deger)


def _zaman_adi(t):
    return (time.strftime("%Y%m%dT%H%M%S", time.gmtime(t))
            + ".%03dZ" % int((t % 1) * 1000))


def _zaman_iso(t):
    return (datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


class TurKaydi:
    """Iki yuzu var: ag is parcacigi (AgKaynagi.tur_kaydi yuvasi: uyandi,
    paket) ve dinleyicinin tur izleyicisi (tur_basladi ... tur_kapandi,
    tik). kisma_durumu: cagrilinca uyaninca kismanin anlik durumu (JSON'a)."""

    def __init__(self, ayar, kisma_durumu=None, saat=time.time,
                 arka_planda=True):
        self._ayar = ayar
        self._kisma_durumu = kisma_durumu
        self._saat = saat
        self._arka_planda = arka_planda
        self._ust_ornek = int(TUR_UST_SN * ORNEK_HIZI)
        self._kilit = threading.Lock()     # ag is parcacigi <-> ana dongu
        self._nesil = 0                    # ag tarafindaki uyanma sayisi
        self._ag = None                    # suren uyanmanin bellekteki sesi
        self._tur = None                   # dinleyicinin actigi tur
        self._durum_kilidi = threading.Lock()
        self.acik = bool(ayar.acik)
        self._sayi, self._bayt, _ = klasor_ozeti(ayar.klasor)
        self._kuyruk = None
        self._yazici = None

    # --- ag is parcacigi (hizli; yalniz bellek) ---

    def uyandi(self):
        if not self.acik:
            return
        with self._kilit:
            self._nesil += 1
            self._ag = {"nesil": self._nesil, "paketler": [], "ornek": 0,
                        "tasti": False}

    def paket(self, kanal0, kanal1):
        if not self.acik:
            return
        with self._kilit:
            ag = self._ag
            if ag is None:
                return
            if ag["ornek"] >= self._ust_ornek:
                ag["tasti"] = True
                return
            ag["paketler"].append((kanal0, kanal1))
            ag["ornek"] += len(kanal0)

    # --- dinleyicinin tur izleyicisi (ana dongu) ---

    def tik(self):
        self._izinli()

    def tur_basladi(self, tur="uyanma"):
        self._tur = None
        if not self._izinli():
            return
        with self._kilit:
            nesil = self._ag["nesil"] if self._ag is not None else None
        self._tur = {"tur": tur, "nesil": nesil, "zaman": self._saat(),
                     "konusma": [], "stt": []}

    def konusma_basladi(self, indeks):
        if self._tur is not None:
            self._tur["konusma"].append({"bas": indeks, "son": None})

    def konusma_bitti(self, indeks):
        if self._tur is not None and self._tur["konusma"]:
            son = self._tur["konusma"][-1]
            if son["son"] is None:
                son["son"] = indeks

    def stt(self, ses, metin, neden=None):
        if self._tur is not None and len(self._tur["stt"]) < STT_EN_COK:
            self._tur["stt"].append({"ses": ses, "metin": metin or "",
                                     "suzgec": neden})

    def tur_kapandi(self, ozet=None):
        tur, self._tur = self._tur, None
        if tur is None:
            return
        with self._kilit:
            ag = self._ag
            if ag is not None and ag["nesil"] == tur["nesil"]:
                self._ag = None          # bu uyanmanin sesi burada biter
            else:
                ag = None                # ses yeni uyanmaya ait: dokunma
        kisma = {"acik": False}
        if self._kisma_durumu is not None:
            try:
                kisma = self._kisma_durumu()
            except Exception as hata:
                kisma = {"acik": True, "hata": str(hata)[:80]}
        if not self._izinli():
            return                       # bitis tur icinde geldi: yazilmaz
        is_ = (tur, dict(ozet or {}), ag, kisma)
        if not self._arka_planda:
            self._yaz(is_)
            return
        if self._yazici is None:
            self._kuyruk = queue.Queue()
            self._yazici = threading.Thread(target=self._yazici_dongusu,
                                            daemon=True)
            self._yazici.start()
        self._kuyruk.put(is_)

    def kapat(self, zaman_asimi=5.0):
        """Bekleyen yazmalar bitsin (program kapanirken)."""
        if self._yazici is not None:
            self._kuyruk.put(None)
            self._yazici.join(timeout=zaman_asimi)

    # --- sinirlar ---

    def _durdur(self, neden):
        with self._durum_kilidi:
            if not self.acik:
                return
            self.acik = False
        with self._kilit:
            self._ag = None
        print("tur kaydi: durdu (%s)" % neden)

    def _izinli(self):
        if not self.acik:
            return False
        if self._saat() >= self._ayar.bitis:
            self._durdur("bitis zamani geldi: %s" % self._ayar.bitis_metni)
            return False
        if self._sayi >= self._ayar.en_cok_tur:
            self._durdur("en cok %d tur doldu" % self._ayar.en_cok_tur)
            return False
        if self._bayt >= self._ayar.en_cok_bayt:
            self._durdur("boyut siniri %d MB doldu"
                         % (self._ayar.en_cok_bayt // (1024 * 1024)))
            return False
        return True

    # --- diske yazma (arka planda) ---

    def _yazici_dongusu(self):
        while True:
            is_ = self._kuyruk.get()
            if is_ is None:
                return
            self._yaz(is_)

    def _yaz(self, is_):
        try:
            self._yaz_ic(*is_)
        except Exception as hata:
            print("tur kaydi yazilamadi:", hata)

    def _yaz_ic(self, tur, ozet, ag, kisma):
        taban = _zaman_adi(tur["zaman"])
        klasor = Path(self._ayar.klasor)
        while (klasor / (taban + ".json")).exists():
            taban += "-2"
        dosyalar = []          # (ad, bayt), JSON en sonda

        kanal0 = kanal1 = None
        kanal1_durumu = False
        if ag is not None and ag["paketler"]:
            kanal0 = np.concatenate([k0 for k0, _ in ag["paketler"]])
            ikinciler = [k1 for _, k1 in ag["paketler"]]
            if any(k1 is not None and len(k1) for k1 in ikinciler):
                eksik = any(k1 is None or not len(k1) for k1 in ikinciler)
                kanal1_durumu = "kismen" if eksik else True
                kanal1 = np.concatenate([
                    k1 if (k1 is not None and len(k1))
                    else np.zeros(len(k0), dtype=np.float32)
                    for (k0, _), k1 in zip(ag["paketler"], ikinciler)])
            if kanal1 is not None:
                # Kanallarin paket boylari ayri: toplamda kisa olana kirp.
                boy = min(len(kanal0), len(kanal1))
                kanal0, kanal1 = kanal0[:boy], kanal1[:boy]
                dosyalar.append((taban + "-tur.wav", _wav([kanal0, kanal1])))
            else:
                dosyalar.append((taban + "-tur.wav", _wav([kanal0])))

        from ses import stt as stt_modulu
        stt_listesi = []
        for i, s in enumerate(tur["stt"]):
            ad = taban + ("-stt.wav" if i == 0 else "-stt-%d.wav" % (i + 1))
            dosyalar.append((ad, stt_modulu.wav_bytes(
                np.asarray(s["ses"], dtype=np.float32), ORNEK_HIZI)))
            stt_listesi.append({"dosya": ad, "metin": s["metin"],
                                "suzgec": s["suzgec"]})

        bilgi = {
            "surum": 1,
            "zaman_utc": _zaman_iso(tur["zaman"]),
            "tur": tur["tur"],
            "sonuc": ozet.get("sonuc"),
            "yol": ozet.get("yol"),
            "kesildi": bool(ozet.get("kesildi")),
            "dokum": stt_listesi[-1]["metin"] if stt_listesi else "",
            "stt": stt_listesi,
            "ses": {
                "dosya": taban + "-tur.wav" if kanal0 is not None else None,
                "ornek_hizi": ORNEK_HIZI,
                "kanallar": (0 if kanal0 is None
                             else 2 if kanal1 is not None else 1),
                "kanal1": kanal1_durumu,
                "sure_sn": (round(len(kanal0) / ORNEK_HIZI, 3)
                            if kanal0 is not None else 0),
                "ust_sinira_takildi": bool(ag and ag["tasti"]),
                "not": "sol = kanal 0 (dinleyicinin konusma yolu), "
                       "sag = kanal 1; uyanmadan (ag) tur kapanisina",
            },
            "seviyeler_kanal0": _seviyeler(kanal0) or [],
            "seviyeler_kanal1": _seviyeler(kanal1),
            "dinleyici": {
                "seviyeler": [round(float(e), 4)
                              for e in ozet.get("seviyeler") or []],
                "konusma": tur["konusma"],
                "indeks_notu": "konusma indeksleri dinleyici.seviyeler "
                               "listesine gore (0.25 sn parcalar); tur.wav "
                               "ile ornek-hizali degil",
                "tepe": ozet.get("tepe"),
                "arka_plan": ozet.get("arka_plan"),
                "esikler": ozet.get("esikler"),
            },
            "kisma": kisma,
        }
        dosyalar.append((taban + ".json", json.dumps(
            bilgi, ensure_ascii=False, indent=1,
            default=_jsona).encode("utf-8")))

        toplam = sum(len(b) for _, b in dosyalar)
        if self._sayi + 1 > self._ayar.en_cok_tur:
            self._durdur("en cok %d tur doldu" % self._ayar.en_cok_tur)
            return
        if self._bayt + toplam > self._ayar.en_cok_bayt:
            self._durdur("boyut siniri %d MB doldu"
                         % (self._ayar.en_cok_bayt // (1024 * 1024)))
            return
        klasor.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(klasor, 0o700)
        for ad, bayt in dosyalar:
            fd = os.open(klasor / ad, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
            with os.fdopen(fd, "wb") as dosya:
                dosya.write(bayt)
        self._sayi += 1
        self._bayt += toplam
        if self._sayi >= self._ayar.en_cok_tur:
            self._durdur("en cok %d tur doldu" % self._ayar.en_cok_tur)


def kur(kaynak, ortam=None, kisma_durumu=None):
    """Acilista: ayari okur, tek satir yazar; aciksa kaydi ses dugumu
    kaynaginin muslugune (tur_kaydi yuvasi) baglar ve doner."""
    ayar = ayar_oku(ortam)
    if ayar.acik and not hasattr(kaynak, "tur_kaydi"):
        print("tur kaydi: kapali (yalniz ses dugumu kaynaginda)")
        return None
    print(acilis_satiri(ayar))
    if not ayar.acik:
        return None
    kayit = TurKaydi(ayar, kisma_durumu=kisma_durumu)
    kaynak.tur_kaydi = kayit
    return kayit


# --- komut satiri ---

def main(argv=None):
    """--help 0, kullanim hatasi 2 doner (hicbir dosyaya dokunmadan)."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m ses.tur_kayit",
        description="Sureli tur kaydinin klasoru: durum (kac tur, ne kadar "
                    "yer) ya da sil (kayit dosyalarini siler).",
        epilog="kurulu sunucuda: sudo kurulum/arac.sh ses.tur_kayit durum")
    ayirici.add_argument("komut", choices=("durum", "sil"))
    ayirici.add_argument("--klasor", metavar="YOL",
                         help="kayit klasoru (varsayilan: "
                              "SES_TUR_KAYIT_KLASOR ya da durum klasoru)")
    try:
        secenek = ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    ortam = os.environ
    klasor = Path(secenek.klasor or ortam.get("SES_TUR_KAYIT_KLASOR")
                  or klasor_varsayilan(ortam))
    if secenek.komut == "durum":
        tur, bayt, _ = klasor_ozeti(klasor)
        ayar = ayar_oku(ortam)
        print("klasor: %s" % klasor)
        print("tur: %d (en cok %d)" % (tur, ayar.en_cok_tur))
        print("boyut: %.1f MB (sinir %d MB)"
              % (bayt / (1024 * 1024), ayar.en_cok_bayt // (1024 * 1024)))
        if ayar.acik:
            print("bitis: %s (kayit acik)" % ayar.bitis_metni)
        elif ortam.get("SES_TUR_KAYIT") == "1":
            print("bitis: %s" % ayar.neden)
        else:
            print("bitis: bu ortamda yok — servisteki deger kayitta: "
                  "./haaland kayit dinleyici | grep 'tur kaydi'")
        return 0
    silinen = 0
    try:
        girdiler = list(os.scandir(klasor))
    except OSError:
        girdiler = []
    for g in girdiler:
        if g.is_file() and _kayit_dosyasi_mi(g.name):
            os.remove(g.path)
            silinen += 1
    print("%d dosya silindi (%s)" % (silinen, klasor))
    return 0


if __name__ == "__main__":
    sys.exit(main())
