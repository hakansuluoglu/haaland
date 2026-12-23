"""Konusma sesi secimi: hangi ElevenLabs sesiyle konusuyoruz?

- Liste: ses/sesler.json (izlenen veri dosyasi; elle secilmis kucuk liste —
  once ana dili Turkce sesler, sonra cok dilli hazir sesler).
- Secim kalicidir: <durum klasoru>/ses_secimi.json. Durum klasoru
  arac/servis.durum_dizini ile ayni oncelikle bulunur (tasinabilir):
  HAALAND_DURUM_DIZINI -> $XDG_STATE_HOME/haaland -> ~/.local/state/haaland.
- Baslangic onceligi: SES_TTS_SES ortam degiskeni > durum dosyasi > listedeki
  varsayilan. Ortam degiskeni verilmisse acilista HEP o kazanir; sesle
  yapilan degisiklik o calismada gecerlidir ve dosyaya da yazilir, ama bir
  sonraki acilista yine ortam degiskeni kazanir.

TTS motorlari sesi her cumlede `SesSecimi.kimlik`'ten okur (ses/tts.py):
secim degisince calisan butun motorlar yeni sese gecer, yeniden baslatmak
gerekmez.
"""
import json
import os
import tempfile
from pathlib import Path

from ses import komut

SESLER_DOSYASI = Path(__file__).resolve().parent / "sesler.json"
DURUM_DOSYA_ADI = "ses_secimi.json"
ORTAM_ANAHTARI = "SES_TTS_SES"


class Ses:
    def __init__(self, kayit):
        self.takma_ad = kayit["takma_ad"]
        self.kimlik = kayit["kimlik"]
        self.cinsiyet = kayit["cinsiyet"]
        self.dil = kayit.get("dil", "")
        self.varsayilan = bool(kayit.get("varsayilan"))
        self.soylenis = tuple(kayit.get("soylenis") or ())

    def __repr__(self):
        return "Ses(%s)" % self.takma_ad


def sesleri_yukle(yol=SESLER_DOSYASI):
    return [Ses(k) for k in json.loads(Path(yol).read_text("utf-8"))["sesler"]]


def durum_dizini(ortam=None, ev_dizini=None):
    """Kullaniciya ozel durum klasoru (arac/servis.durum_dizini ile ayni)."""
    ortam = os.environ if ortam is None else ortam
    ozel = ortam.get("HAALAND_DURUM_DIZINI")
    if ozel:
        return Path(ozel)
    xdg = ortam.get("XDG_STATE_HOME")
    ev = Path(ev_dizini) if ev_dizini is not None else Path.home()
    taban = Path(xdg) if xdg else ev / ".local" / "state"
    return taban / "haaland"


def durum_dosyasi(ortam=None, ev_dizini=None):
    return durum_dizini(ortam, ev_dizini) / DURUM_DOSYA_ADI


def _indir(metin):
    return metin.translate(komut._TR_INDIR).lower()


class SesSecimi:
    """Secili sesin tek sahibi. durum_dosyasi=None ise yalniz bellekte tutar
    (testler ve --sohbet'siz kullanim diske dokunmaz)."""

    def __init__(self, sesler=None, durum_dosyasi=None, ortam=None):
        self._sesler = list(sesler) if sesler is not None else sesleri_yukle()
        self._dosya = Path(durum_dosyasi) if durum_dosyasi else None
        ortam = os.environ if ortam is None else ortam
        kayit = self._oku()
        bilinen = {s.kimlik for s in self._sesler}
        self._onceki = kayit.get("onceki") if kayit.get("onceki") in bilinen else None
        if ortam.get(ORTAM_ANAHTARI):
            self._kimlik = ortam[ORTAM_ANAHTARI]
        elif kayit.get("ses") in bilinen:
            self._kimlik = kayit["ses"]
        else:
            self._kimlik = self.varsayilan().kimlik

    # --- okuma ---
    def kimlik(self):
        """Su anki ses kimligi (TTS motorlari her cumlede bunu cagirir)."""
        return self._kimlik

    def sesler(self):
        return list(self._sesler)

    def _kimlikten(self, kimlik):
        for s in self._sesler:
            if s.kimlik == kimlik:
                return s
        return None

    def aktif(self):
        """Listedeki kayit; kimlik listede yoksa (ortamdan geldi) None."""
        return self._kimlikten(self._kimlik)

    def varsayilan(self):
        for s in self._sesler:
            if s.varsayilan:
                return s
        return self._sesler[0]

    def onceki(self):
        return self._kimlikten(self._onceki) if self._onceki else None

    def bul(self, sozcuk):
        """Yaziya dokulmus tek kelimeden ses ("füsun", "George")."""
        sozcuk = _indir(sozcuk)
        for s in self._sesler:
            if sozcuk in s.soylenis:
                return s
        return None

    def siradaki(self, cinsiyet=None):
        """Liste sirasinda su ankinden sonraki ses (sona gelince basa sarar).
        cinsiyet verilirse yalniz o cinsiyetten; su anki ses atlanir. Baska
        aday yoksa None."""
        n = len(self._sesler)
        bas = next((i for i, s in enumerate(self._sesler)
                    if s.kimlik == self._kimlik), -1)
        for adim in range(1, n + 1):
            aday = self._sesler[(bas + adim) % n]
            if aday.kimlik == self._kimlik:
                continue
            if cinsiyet is None or aday.cinsiyet == cinsiyet:
                return aday
        return None

    # --- yazma ---
    def sec(self, ses):
        """Sesi degistirir ve kaydeder. Donen islev cagrilirsa degisiklik
        geri alinir (yeni ses calismadiysa)."""
        eski = (self._kimlik, self._onceki)
        if ses.kimlik != self._kimlik:
            self._onceki = self._kimlik
            self._kimlik = ses.kimlik
            self._yaz()

        def geri_al():
            self._kimlik, self._onceki = eski
            self._yaz()
        return geri_al

    def _oku(self):
        if self._dosya is None:
            return {}
        try:
            veri = json.loads(self._dosya.read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        return veri if isinstance(veri, dict) else {}

    def _yaz(self):
        """Atomik: ayni klasorde gecici dosya + os.replace. Yazilamazsa
        secim bellekte kalir (konusma surer), tek satir uyari basilir."""
        if self._dosya is None:
            return
        gecici = None
        try:
            self._dosya.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            tutamak, gecici = tempfile.mkstemp(
                dir=str(self._dosya.parent), prefix=".ses_secimi.", suffix=".tmp")
            with os.fdopen(tutamak, "w", encoding="utf-8") as dosya:
                json.dump({"ses": self._kimlik, "onceki": self._onceki}, dosya)
                dosya.flush()
                os.fsync(dosya.fileno())
            os.replace(gecici, self._dosya)
        except OSError as hata:
            print("ses secimi kaydedilemedi (bu calismada gecerli):", hata)
            if gecici and os.path.exists(gecici):
                os.unlink(gecici)
