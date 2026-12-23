"""Konusma -> metin (STT). Iki motor:

- yerel: faster-whisper (ucretsiz, cevrimdisi; small+int8 ~600MB RAM,
  Turkce kalitesi vasat — MacBook Air'de RAM'e dikkat)
- bulut: ElevenLabs Scribe (ELEVENLABS_API_KEY gerekli; RAM ~0,
  Turkce kalitesi yuksek — Air icin onerilen)

Secim: stt_kur("yerel"|"bulut") ya da SES_STT ortam degiskeni.
"""
import io
import os
import re
import wave

import numpy as np

from ses.hatalar import AyarEksik, GecersizAyar


def wav_bytes(ses, ornek_hizi):
    """float32 [-1,1] mono sesi 16-bit PCM WAV baytlarina cevirir."""
    if ses.ndim != 1:
        raise ValueError("wav_bytes mono (1 boyutlu) ses bekler, sekil: " + str(ses.shape))
    pcm = (np.clip(ses, -1.0, 1.0) * 32767).astype(np.int16)
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ornek_hizi)
        w.writeframes(pcm.tobytes())
    return tampon.getvalue()


class Stt:
    def cozumle(self, ses, ornek_hizi):
        """16kHz mono float32 numpy ses -> metin."""
        raise NotImplementedError


class FasterWhisperStt(Stt):
    def __init__(self, model_adi="small", dil="tr"):
        # Tembel import: faster-whisper yalniz bu motor secilirse gerekir
        from faster_whisper import WhisperModel
        self._model = WhisperModel(model_adi, device="cpu", compute_type="int8")
        self._dil = dil

    def cozumle(self, ses, ornek_hizi):
        if ornek_hizi != 16000:
            raise ValueError("faster-whisper 16kHz bekler, gelen: " + str(ornek_hizi))
        parcalar, _ = self._model.transcribe(ses, language=self._dil)
        return " ".join(p.text.strip() for p in parcalar).strip()


ZAMANASIMI_SN = 30   # cumle sonu dokumu; erken deneme daha kisasini verir


def _requests_gonderici(url, headers, files, data, zaman_asimi=ZAMANASIMI_SN):
    import requests
    yanit = requests.post(url, headers=headers, files=files, data=data,
                          timeout=zaman_asimi)
    yanit.raise_for_status()
    return yanit.json()


# scribe_v1 kullanimdan kalkti (ElevenLabs "deprecated" isaretledi).
# SES_STT_BULUT_MODEL ile baska bir Scribe surumu denenebilir.
BULUT_MODEL_ID = "scribe_v3"
# Yaziya ceviriciye ogretilen ozel sozcukler ("keyterms"). Uyandirma sozcugu
# Turkce bir kelime olmadigi icin onsuz "Talent/Talat/Holland" diye cikiyor.
ANAHTAR_TERIMLER = ("Haaland",)
# Kisa komutlarda en cok bozulan sozcukler. Olcum (temiz yapay
# ses, scribe_v3, ucer deneme): bunlar ve cihazin soylenisi ("sarı ışık")
# ogretilmeden "sarı ışığı aç" 1/3, "sesini yüzde elli yap" 0/3 dogru
# ("Sarın şu ağaç", "Sesini yüzeysel yap"); ogretilince ikisi de 3/3.
KOMUT_TERIMLERI = ("aç", "kapat", "yak", "söndür", "kıs", "yüzde", "sesini")
TERIM_SINIRI = 100   # ElevenLabs keyterms ust siniri


def komut_terimleriyle(cihaz_adlari=()):
    """Cihaz turu icin ogretilecek sozcukler: uyandirma adi + cihaz adlari
    ve soylenisleri + komut sozcukleri (yinelenmeden, sinirli)."""
    terimler = []
    for terim in (tuple(ANAHTAR_TERIMLER) + tuple(cihaz_adlari)
                  + tuple(KOMUT_TERIMLERI)):
        if terim and terim not in terimler:
            terimler.append(terim)
    if len(terimler) > TERIM_SINIRI:
        # Komut sozcukleri her zaman kalsin: fazlalik cihaz adlarindan atilir.
        bas = [t for t in terimler if t not in KOMUT_TERIMLERI]
        terimler = bas[:TERIM_SINIRI - len(KOMUT_TERIMLERI)] + list(KOMUT_TERIMLERI)
    return terimler


# Konusmaci secimi (SES_STT_KONUSMACI=1): arka planda konusmali yayin
# (podcast / video / TV) varken dokume yayinin sozleri de karisir ve cumle
# "bana soylenmedi" diye atilir ya da komut bozulur. Ayni tek istege
# `diarize=true` eklenir; sozcukleri mikrofona EN GUCLU gelen konusmacinin
# (kullanici dugume yakin) en guclu blogunun metni alinir. Ikinci STT cagrisi
# yok. Olcum (9 gercek tur): konusmali yayinda yalniz-komut dokum
# 12/15 (taban 0/15), muzikli oturumda bozulma yok; tutmadigi denemeler tam
# metne (eski davranisa) duser. Sinirlar: yayin kullanicidan gucluyse secim
# yayina gider; kullanici hic konusmadiysa yayinin sozu doner ("bana
# soylenmedi" suzgeci onu yine ayiklamali); kural az veriyle kuruldu.
KONUSMACI_BOSLUK_SN = 0.8   # ayni konusmacida bundan uzun bosluk = yeni blok


def _seviye_db(parca):
    if len(parca) == 0:
        return -120.0
    return float(10 * np.log10(np.mean(np.asarray(parca, np.float64) ** 2) + 1e-12))


def konusmaci_sec(yanit, ses, ornek_hizi):
    """Scribe diarize yanitindan, sozcukleri en yuksek seviyeli konusmacinin
    en guclu blogunu secer. -> (metin, bilgi) ya da None: secim yapilamadi /
    gerekmedi (tek konusmaci, sozcuk zamani yok) -> tam metin kullanilsin."""
    sozcukler = yanit.get("words") if isinstance(yanit, dict) else None
    if not isinstance(sozcukler, list):
        return None
    konusmacilar = {}
    for s in sozcukler:
        if not isinstance(s, dict) or s.get("type") != "word":
            continue
        kim, bas, son, metin = (s.get("speaker_id"), s.get("start"),
                                s.get("end"), s.get("text"))
        if (kim is None or not isinstance(metin, str)
                or not isinstance(bas, (int, float))
                or not isinstance(son, (int, float))):
            return None   # eksik alan: tahmin yurutme
        a = int(bas * ornek_hizi)
        b = max(int(son * ornek_hizi), a + ornek_hizi // 100)
        konusmacilar.setdefault(kim, []).append(
            (bas, son, _seviye_db(ses[a:b]), metin))
    if len(konusmacilar) < 2:
        return None
    ortanca = {k: float(np.median([x[2] for x in v]))
               for k, v in konusmacilar.items()}
    secilen = max(ortanca, key=ortanca.get)
    bloklar, blok = [], []
    for x in konusmacilar[secilen]:
        if blok and x[0] - blok[-1][1] > KONUSMACI_BOSLUK_SN:
            bloklar.append(blok)
            blok = []
        blok.append(x)
    bloklar.append(blok)
    en_guclu = max(bloklar, key=lambda bl: float(np.median([x[2] for x in bl])))
    metin = etiketsiz(" ".join(x[3] for x in en_guclu))
    if not metin:
        return None
    return metin, {"konusmaci": len(konusmacilar), "secilen": secilen,
                   "secilen_db": round(ortanca[secilen], 1),
                   "diger_db": round(max(v for k, v in ortanca.items()
                                         if k != secilen), 1),
                   "blok": len(bloklar),
                   "son": float(en_guclu[-1][1])}   # blogun son sozcugu (sn)


def son_sozcuk_bitisi(yanit):
    """Yanittaki son `type == "word"` sozcugun bitisi (sn); sozcuk zamani
    yoksa / sayi degilse None (tahmin yurutulmez)."""
    sozcukler = yanit.get("words") if isinstance(yanit, dict) else None
    if not isinstance(sozcukler, list):
        return None
    son = None
    for s in sozcukler:
        if isinstance(s, dict) and s.get("type") == "word":
            son = s
    bitis = son.get("end") if son is not None else None
    if isinstance(bitis, bool) or not isinstance(bitis, (int, float)):
        return None
    return float(bitis)


class ElevenLabsStt(Stt):
    URL = "https://api.elevenlabs.io/v1/speech-to-text"

    def __init__(self, api_anahtari, gonderici=None,
                 anahtar_terimler=ANAHTAR_TERIMLER, konusmaci_secimi=False):
        self._anahtar = api_anahtari
        self._gonder = gonderici or _requests_gonderici
        self._terimler = list(anahtar_terimler)
        self.konusmaci_secimi = bool(konusmaci_secimi)

    def cozumle(self, ses, ornek_hizi):
        return self.cozumle_ayrintili(ses, ornek_hizi)[0]

    def cozumle_ayrintili(self, ses, ornek_hizi, zaman_asimi=None):
        """cozumle ile AYNI tek istek -> (metin, son_sozcuk_bitisi).
        son_sozcuk_bitisi: donen metnin son sozcugunun sesteki bitisi (sn) —
        konusmaci secimi yapildiysa secilen blogun, degilse yanittaki son
        sozcugun; sozcuk zamani yoksa None. Erken deneme (ses/dinleyici.py)
        "kullanici sustu mu?" sorusunu buna bakarak cevaplar.
        zaman_asimi (sn): verilirse gondericiye `zaman_asimi=` olarak gider
        (erken deneme kisa tutar); verilmezse gonderici eskisi gibi dort
        argumanla cagrilir (varsayilan ZAMANASIMI_SN)."""
        # tag_audio_events kapali: "[telefon sesi]", "(muzik)" gibi ses
        # etiketleri komut sanilmasin.
        veri = {"model_id": os.environ.get("SES_STT_BULUT_MODEL") or BULUT_MODEL_ID,
                "language_code": "tr", "tag_audio_events": "false"}
        if self._terimler:
            veri["keyterms"] = self._terimler
        if self.konusmaci_secimi:
            veri["diarize"] = "true"
        ek = {} if zaman_asimi is None else {"zaman_asimi": zaman_asimi}
        yanit = self._gonder(
            self.URL,
            headers={"xi-api-key": self._anahtar},
            files={"file": ("ses.wav", wav_bytes(ses, ornek_hizi), "audio/wav")},
            data=veri,
            **ek,
        )
        metin = yanit.get("text") if isinstance(yanit, dict) else None
        if not isinstance(metin, str):
            raise RuntimeError("ElevenLabs yaniti gecerli bir 'text' alani icermiyor: " + str(yanit))
        tam = etiketsiz(metin)
        if self.konusmaci_secimi:
            try:
                secim = konusmaci_sec(yanit, ses, ornek_hizi)
            except Exception as hata:   # secim hicbir zaman dokumu dusurmesin
                print("konusmaci secimi yapilamadi, tam metin:", hata)
                secim = None
            if secim is not None and secim[0] != tam:
                bilgi = secim[1]
                print("konusmaci secimi: %d konusmaci, secilen %s (%.1f dB; "
                      "digeri %.1f dB) | tam metin: %s"
                      % (bilgi["konusmaci"], bilgi["secilen"],
                         bilgi["secilen_db"], bilgi["diger_db"], tam))
                return secim[0], bilgi.get("son")
            if secim is not None:
                # Secim tum metni verdi: zaman da secilen blogun sonu.
                return tam, secim[1].get("son")
        return tam, son_sozcuk_bitisi(yanit)


def etiketsiz(metin):
    """Ses etiketlerini ("[telefon sesi]", "(müzik)") atar."""
    return re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", metin).strip()


def secimi_denetle(secim=None, ortam=None):
    """STT motor secimi + gereken anahtar; motor KURULMAZ (ag/disk yok).
    Gecerli secimi dondurur, degilse AyarEksik / GecersizAyar atar. Dinleyici
    bunu ses dugumune baglanmadan once cagirir."""
    ortam = os.environ if ortam is None else ortam
    secim = secim or ortam.get("SES_STT", "yerel")
    if secim == "bulut" and not ortam.get("ELEVENLABS_API_KEY"):
        raise AyarEksik("bulut STT icin ELEVENLABS_API_KEY gerekli")
    if secim not in ("yerel", "bulut"):
        raise GecersizAyar("SES_STT 'yerel' ya da 'bulut' olmali: " + secim)
    return secim


def stt_kur(secim=None, anahtar_terimler=ANAHTAR_TERIMLER):
    secim = secimi_denetle(secim)
    if secim == "yerel":
        try:
            return FasterWhisperStt(os.environ.get("SES_STT_MODEL", "small"))
        except ModuleNotFoundError as e:
            if e.name != "faster_whisper":
                raise
            raise AyarEksik(
                "yerel STT icin 'faster-whisper' kurulu degil. "
                "Kurmak icin: .venv/bin/pip install faster-whisper "
                "(ya da SES_STT=bulut ile ElevenLabs Scribe kullan)."
            ) from e
    return ElevenLabsStt(os.environ["ELEVENLABS_API_KEY"],
                         anahtar_terimler=anahtar_terimler,
                         konusmaci_secimi=os.environ.get("SES_STT_KONUSMACI") == "1")
