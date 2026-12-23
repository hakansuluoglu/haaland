import importlib.util
import io
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import stt


def test_wav_bytes_gecerli_16bit_mono_wav():
    ses = np.zeros(1600, dtype=np.float32)
    veri = stt.wav_bytes(ses, 16000)
    with wave.open(io.BytesIO(veri)) as w:
        assert w.getnchannels() == 1
        assert w.getframerate() == 16000
        assert w.getsampwidth() == 2
        assert w.getnframes() == 1600


def test_wav_bytes_olcek_ve_kirpma_dogru():
    ses = np.array([0.0, 1.0, -1.0, 2.0, -2.0], dtype=np.float32)
    veri = stt.wav_bytes(ses, 16000)
    with wave.open(io.BytesIO(veri)) as w:
        cerceveler = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    assert list(cerceveler) == [0, 32767, -32767, 32767, -32767]


def test_wav_bytes_stereo_girdiyi_reddeder():
    ses = np.zeros((10, 2), dtype=np.float32)
    with pytest.raises(ValueError):
        stt.wav_bytes(ses, 16000)


def test_faster_whisper_stt_yanlis_ornek_hizi_hata_verir():
    # Model kurulmadan pinlenir: kontrol self kullaniminden once yapiliyor.
    with pytest.raises(ValueError):
        stt.FasterWhisperStt.cozumle(None, np.zeros(1600, dtype=np.float32), 8000)


def test_elevenlabs_stt_dogru_istek_kurar():
    yakalanan = {}

    def sahte_gonderici(url, headers, files, data):
        yakalanan.update(url=url, headers=headers, files=files, data=data)
        return {"text": "perdeyi kapat"}

    motor = stt.ElevenLabsStt("test-anahtar", gonderici=sahte_gonderici)
    metin = motor.cozumle(np.zeros(1600, dtype=np.float32), 16000)

    assert metin == "perdeyi kapat"
    assert yakalanan["url"].endswith("/v1/speech-to-text")
    assert yakalanan["headers"]["xi-api-key"] == "test-anahtar"
    assert yakalanan["data"]["model_id"] == stt.BULUT_MODEL_ID == "scribe_v3"
    assert yakalanan["data"]["language_code"] == "tr"
    assert yakalanan["files"]["file"][2] == "audio/wav"


def test_elevenlabs_stt_metinsiz_yanitta_hata_verir():
    def sahte_gonderici(url, headers, files, data):
        return {"beklenmedik": "alan"}

    motor = stt.ElevenLabsStt("test-anahtar", gonderici=sahte_gonderici)
    with pytest.raises(RuntimeError):
        motor.cozumle(np.zeros(1600, dtype=np.float32), 16000)


def test_elevenlabs_stt_string_olmayan_text_hata_verir():
    def sahte_gonderici(url, headers, files, data):
        return {"text": 123}

    motor = stt.ElevenLabsStt("test-anahtar", gonderici=sahte_gonderici)
    with pytest.raises(RuntimeError):
        motor.cozumle(np.zeros(1600, dtype=np.float32), 16000)


def test_stt_kur_bulut_anahtarsiz_hata_verir(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ELEVENLABS_API_KEY"):
        stt.stt_kur("bulut")


def test_stt_kur_bulut_anahtarla_elevenlabs_doner(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")
    assert isinstance(stt.stt_kur("bulut"), stt.ElevenLabsStt)


def test_stt_kur_ses_stt_env_ile_secim_yapar(monkeypatch):
    monkeypatch.setenv("SES_STT", "bulut")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")
    assert isinstance(stt.stt_kur(), stt.ElevenLabsStt)


def test_stt_kur_gecersiz_secim_hata_verir():
    with pytest.raises(ValueError):
        stt.stt_kur("yanlis")


def test_stt_kur_yerel_faster_whisper_kurulu_degilse_yol_gosterir(monkeypatch):
    if importlib.util.find_spec("faster_whisper") is not None:
        pytest.skip("faster-whisper kurulu — bu test yalniz kurulu OLMADIGI durumu sinar")
    monkeypatch.delenv("SES_STT", raising=False)
    with pytest.raises(RuntimeError, match="faster-whisper"):
        stt.stt_kur("yerel")


def test_elevenlabs_stt_modeli_ortamdan_okunur(monkeypatch):
    monkeypatch.setenv("SES_STT_BULUT_MODEL", "scribe_baska")
    yakalanan = {}

    def sahte_gonderici(url, headers, files, data):
        yakalanan.update(data)
        return {"text": "x"}

    stt.ElevenLabsStt("a", gonderici=sahte_gonderici).cozumle(
        np.zeros(1600, dtype=np.float32), 16000)
    assert yakalanan["model_id"] == "scribe_baska"


def test_elevenlabs_stt_uyandirma_sozcugunu_anahtar_terim_olarak_gonderir():
    # Canli testte "Haaland" -> "Talent/Talat/Parlant" cikiyordu; anahtar
    # terim verilince ucunde de "Haaland" cikti.
    yakalanan = {}

    def sahte_gonderici(url, headers, files, data):
        yakalanan.update(data)
        return {"text": "x"}

    stt.ElevenLabsStt("a", gonderici=sahte_gonderici).cozumle(
        np.zeros(1600, dtype=np.float32), 16000)
    assert yakalanan["keyterms"] == ["Haaland"]


def test_elevenlabs_stt_anahtar_terim_bos_verilirse_gonderilmez():
    yakalanan = {}

    def sahte_gonderici(url, headers, files, data):
        yakalanan.update(data)
        return {"text": "x"}

    stt.ElevenLabsStt("a", gonderici=sahte_gonderici, anahtar_terimler=()).cozumle(
        np.zeros(1600, dtype=np.float32), 16000)
    assert "keyterms" not in yakalanan


def test_ses_etiketleri_metinden_atilir():
    from ses import stt
    assert stt.etiketsiz("[telefon sesi]") == ""
    assert stt.etiketsiz("(müzik) sesi kıs [alkış]") == "sesi kıs"
    assert stt.etiketsiz("Plex'i aç") == "Plex'i aç"


def test_komut_terimleriyle_ad_cihaz_ve_komut_sozcuklerini_birlestirir():
    # Olcum: "sarı ışık" ve komut sozcukleri ogretilmeden
    # "sarı ışığı aç" / "sesini yüzde elli yap" yanlis dokuluyordu.
    terimler = stt.komut_terimleriyle(["Yellow", "sarı ışık", "aç", "Yellow"])
    assert terimler[0] == "Haaland"
    assert terimler.count("Yellow") == 1 and terimler.count("aç") == 1
    assert "sarı ışık" in terimler
    for sozcuk in stt.KOMUT_TERIMLERI:
        assert sozcuk in terimler


def test_komut_terimleriyle_siniri_asmaz_komut_sozcuklerini_korur():
    terimler = stt.komut_terimleriyle(["cihaz %d" % i for i in range(300)])
    assert len(terimler) == stt.TERIM_SINIRI
    for sozcuk in stt.KOMUT_TERIMLERI:
        assert sozcuk in terimler


# --- Konusmaci secimi (diarize): arka planda konusmali yayin ------------------
# Uydurma ornek: "Önce elde kalan parça- Sarı şerit." — yayin
# konusmacisi + kullanici; kullanici mikrofona daha guclu gelir.

def _sozcuk(metin, bas, son, konusmaci):
    return {"text": metin, "start": bas, "end": son, "type": "word",
            "speaker_id": konusmaci}


def _iki_konusmacili_ses(aralik_seviye, sure_sn=4.0, taban=0.01):
    """aralik_seviye: [(bas_sn, son_sn, genlik)] — o araliklarda sabit genlik."""
    ses = np.full(int(sure_sn * 16000), taban, dtype=np.float32)
    for bas, son, genlik in aralik_seviye:
        ses[int(bas * 16000):int(son * 16000)] = genlik
    return ses


YAYIN_VE_KULLANICI = {
    "text": "Önce elde kalan parça- Sarı şerit.",
    "words": [
        _sozcuk("Önce", 0.14, 0.48, "speaker_0"),
        {"text": " ", "start": 0.48, "end": 0.72, "type": "spacing",
         "speaker_id": "speaker_0"},
        _sozcuk("elde", 0.72, 1.00, "speaker_0"),
        _sozcuk("kalan", 1.08, 1.38, "speaker_0"),
        _sozcuk("parça-", 1.46, 1.88, "speaker_0"),
        _sozcuk("Sarı", 2.02, 2.26, "speaker_1"),
        _sozcuk("şerit.", 2.32, 2.70, "speaker_1"),
    ],
}


def _secimli_motor(yanit, gorulen=None):
    def sahte_gonderici(url, headers, files, data):
        if gorulen is not None:
            gorulen.update(data)
        return yanit
    return stt.ElevenLabsStt("a", gonderici=sahte_gonderici,
                             konusmaci_secimi=True)


def test_konusmaci_secimi_kapaliyken_istek_ve_metin_eskisi_gibi():
    gorulen = {}

    def sahte_gonderici(url, headers, files, data):
        gorulen.update(data)
        return YAYIN_VE_KULLANICI
    motor = stt.ElevenLabsStt("a", gonderici=sahte_gonderici)
    ses = _iki_konusmacili_ses([(0.1, 1.9, 0.05), (2.0, 2.7, 0.2)])
    assert motor.cozumle(ses, 16000) == "Önce elde kalan parça- Sarı şerit."
    assert "diarize" not in gorulen


def test_konusmaci_secimi_mikrofona_guclu_gelen_konusmacinin_sozunu_alir(capsys):
    gorulen = {}
    motor = _secimli_motor(YAYIN_VE_KULLANICI, gorulen)
    ses = _iki_konusmacili_ses([(0.1, 1.9, 0.05), (2.0, 2.7, 0.2)])
    assert motor.cozumle(ses, 16000) == "Sarı şerit."
    assert gorulen["diarize"] == "true"
    kayit = capsys.readouterr().out
    assert "konusmaci secimi" in kayit and "Önce elde kalan parça-" in kayit


def test_konusmaci_secimi_yayin_gucluyse_yayini_secer_tek_blok():
    """Durust sinir: kullanici yayindan kisiksa secim yayina gider."""
    motor = _secimli_motor(YAYIN_VE_KULLANICI)
    ses = _iki_konusmacili_ses([(0.1, 1.9, 0.2), (2.0, 2.7, 0.05)])
    assert motor.cozumle(ses, 16000) == "Önce elde kalan parça-"


def test_konusmaci_secimi_tek_konusmacida_metne_dokunmaz():
    yanit = {"text": "Televizyonun sesini biraz kısar mısın?",
             "words": [_sozcuk("Televizyonun", 0.9, 1.4, "speaker_0"),
                       _sozcuk("sesini", 1.5, 1.8, "speaker_0"),
                       _sozcuk("biraz", 1.8, 2.0, "speaker_0"),
                       _sozcuk("kısar", 2.1, 2.4, "speaker_0"),
                       _sozcuk("mısın?", 2.4, 2.6, "speaker_0")]}
    motor = _secimli_motor(yanit)
    ses = _iki_konusmacili_ses([(0.9, 2.6, 0.2)])
    assert motor.cozumle(ses, 16000) == "Televizyonun sesini biraz kısar mısın?"


def test_konusmaci_secimi_secilenin_en_guclu_blogunu_alir():
    """Ayni etiket iki ayri yerde (0,8 sn'den uzun bosluk): guclu blok."""
    yanit = {"text": "Sarı ışığı aç. Yani bence. Geri dön.",
             "words": [_sozcuk("Sarı", 1.0, 1.2, "speaker_1"),
                       _sozcuk("ışığı", 1.3, 1.6, "speaker_1"),
                       _sozcuk("aç.", 1.7, 1.9, "speaker_1"),
                       _sozcuk("Yani", 2.2, 2.4, "speaker_0"),
                       _sozcuk("bence.", 2.5, 2.9, "speaker_0"),
                       _sozcuk("Geri", 4.0, 4.2, "speaker_1"),
                       _sozcuk("dön.", 4.3, 4.6, "speaker_1")]}
    motor = _secimli_motor(yanit)
    ses = _iki_konusmacili_ses([(1.0, 1.9, 0.2), (2.2, 2.9, 0.05),
                                (4.0, 4.6, 0.12)], sure_sn=5.0)
    assert motor.cozumle(ses, 16000) == "Sarı ışığı aç."


@pytest.mark.parametrize("yanit", [
    {"text": "Sarı ışığı aç."},                                   # words yok
    {"text": "Sarı ışığı aç.", "words": []},
    {"text": "Sarı ışığı aç.", "words": "bozuk"},
    {"text": "Sarı ışığı aç.", "words": [{"text": "Sarı", "type": "word"}]},
    {"text": "Sarı ışığı aç.",
     "words": [_sozcuk("Sarı", 1.0, 1.2, None), _sozcuk("aç.", 1.3, 1.5, None)]},
])
def test_konusmaci_secimi_eksik_ya_da_bozuk_yanitta_tam_metne_duser(yanit):
    motor = _secimli_motor(yanit)
    ses = _iki_konusmacili_ses([(1.0, 1.9, 0.2)])
    assert motor.cozumle(ses, 16000) == "Sarı ışığı aç."


def test_konusmaci_secimi_ses_etiketlerini_de_atar():
    yanit = {"text": "(müzik) Sarı şerit. [alkış] Evet.",
             "words": [_sozcuk("(müzik)", 0.1, 0.5, "speaker_0"),
                       _sozcuk("Sarı", 1.0, 1.2, "speaker_1"),
                       _sozcuk("şerit.", 1.3, 1.6, "speaker_1"),
                       _sozcuk("Evet.", 2.0, 2.3, "speaker_0")]}
    motor = _secimli_motor(yanit)
    ses = _iki_konusmacili_ses([(0.1, 0.5, 0.05), (1.0, 1.6, 0.2),
                                (2.0, 2.3, 0.05)])
    assert motor.cozumle(ses, 16000) == "Sarı şerit."


def test_stt_kur_konusmaci_secimini_ortamdan_okur(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "a")
    monkeypatch.delenv("SES_STT_KONUSMACI", raising=False)
    assert stt.stt_kur("bulut").konusmaci_secimi is False
    monkeypatch.setenv("SES_STT_KONUSMACI", "1")
    assert stt.stt_kur("bulut").konusmaci_secimi is True


# --- Erken deneme: metin + secilen metnin son sozcugunun bitisi (sn) --------
# Dinleyici cumle surerken "kullanici sustu mu?" sorusunu buna bakarak
# cevaplar (ses/dinleyici.py, SES_ERKEN_DENEME). cozumle'nin istegi ve
# donusu degismez; ayni istek, ek bilgi.

def _motor(yanit, konusmaci_secimi=False, gorulen=None):
    def sahte_gonderici(url, headers, files, data):
        if gorulen is not None:
            gorulen.append(dict(data))
        return yanit
    return stt.ElevenLabsStt("a", gonderici=sahte_gonderici,
                             konusmaci_secimi=konusmaci_secimi)


TEK_KONUSMACI = {
    "text": "Televizyonu durdur.",
    "words": [_sozcuk("Televizyonu", 0.30, 1.10, "speaker_0"),
              {"text": " ", "start": 1.10, "end": 1.20, "type": "spacing",
               "speaker_id": "speaker_0"},
              _sozcuk("durdur.", 1.20, 2.30, "speaker_0"),
              {"text": " ", "start": 2.30, "end": 2.90, "type": "spacing",
               "speaker_id": "speaker_0"}]}


@pytest.mark.parametrize("secim", [False, True])
def test_cozumle_ayrintili_tek_konusmacida_son_sozcugun_bitisi(secim):
    gorulen = []
    motor = _motor(TEK_KONUSMACI, konusmaci_secimi=secim, gorulen=gorulen)
    ses = _iki_konusmacili_ses([(0.3, 2.3, 0.2)], sure_sn=3.0)
    assert motor.cozumle_ayrintili(ses, 16000) == ("Televizyonu durdur.", 2.30)
    # ayni tek istek, cozumle ile birebir ayni veri
    assert motor.cozumle(ses, 16000) == "Televizyonu durdur."
    assert gorulen[0] == gorulen[1]


def test_cozumle_ayrintili_iki_konusmacida_secilen_blogun_sonu(capsys):
    motor = _motor(YAYIN_VE_KULLANICI, konusmaci_secimi=True)
    ses = _iki_konusmacili_ses([(0.1, 1.9, 0.05), (2.0, 2.7, 0.2)])
    assert motor.cozumle_ayrintili(ses, 16000) == ("Sarı şerit.", 2.70)
    assert "konusmaci secimi" in capsys.readouterr().out


def test_cozumle_ayrintili_secilen_yayin_bloguysa_onun_sonu():
    """Yayin gucluyse secim yayina gider: zaman da secilen blogun sonu
    (1.88), yanitin son sozcugu (2.70) DEGIL."""
    motor = _motor(YAYIN_VE_KULLANICI, konusmaci_secimi=True)
    ses = _iki_konusmacili_ses([(0.1, 1.9, 0.2), (2.0, 2.7, 0.05)])
    assert motor.cozumle_ayrintili(ses, 16000) == (
        "Önce elde kalan parça-", 1.88)


def test_cozumle_ayrintili_secimin_en_guclu_blogu_ortadaysa_onun_sonu():
    yanit = {"text": "Sarı ışığı aç. Yani bence. Geri dön.",
             "words": [_sozcuk("Sarı", 1.0, 1.2, "speaker_1"),
                       _sozcuk("ışığı", 1.3, 1.6, "speaker_1"),
                       _sozcuk("aç.", 1.7, 1.9, "speaker_1"),
                       _sozcuk("Yani", 2.2, 2.4, "speaker_0"),
                       _sozcuk("bence.", 2.5, 2.9, "speaker_0"),
                       _sozcuk("Geri", 4.0, 4.2, "speaker_1"),
                       _sozcuk("dön.", 4.3, 4.6, "speaker_1")]}
    motor = _motor(yanit, konusmaci_secimi=True)
    ses = _iki_konusmacili_ses([(1.0, 1.9, 0.2), (2.2, 2.9, 0.05),
                                (4.0, 4.6, 0.12)], sure_sn=5.0)
    assert motor.cozumle_ayrintili(ses, 16000) == ("Sarı ışığı aç.", 1.9)


def test_cozumle_ayrintili_secim_kapaliyken_yanitin_son_sozcugu():
    motor = _motor(YAYIN_VE_KULLANICI)
    ses = _iki_konusmacili_ses([(0.1, 1.9, 0.05), (2.0, 2.7, 0.2)])
    assert motor.cozumle_ayrintili(ses, 16000) == (
        "Önce elde kalan parça- Sarı şerit.", 2.70)


@pytest.mark.parametrize("yanit", [
    {"text": "Sarı ışığı aç."},                                   # words yok
    {"text": "Sarı ışığı aç.", "words": []},
    {"text": "Sarı ışığı aç.", "words": "bozuk"},
    {"text": "Sarı ışığı aç.", "words": [{"text": "Sarı", "type": "word"}]},
    {"text": "Sarı ışığı aç.",
     "words": [_sozcuk("Sarı", 1.0, 1.2, None), _sozcuk("aç.", 1.3, "?", None)]},
    {"text": "Sarı ışığı aç.",
     "words": [_sozcuk("Sarı", 1.0, 1.2, None), _sozcuk("aç.", 1.3, True, None)]},
    {"text": "Sarı ışığı aç.",
     "words": [{"text": " ", "start": 0.0, "end": 0.5, "type": "spacing"}]},
])
@pytest.mark.parametrize("secim", [False, True])
def test_cozumle_ayrintili_sozcuk_zamani_yoksa_none(yanit, secim):
    motor = _motor(yanit, konusmaci_secimi=secim)
    ses = _iki_konusmacili_ses([(1.0, 1.9, 0.2)])
    assert motor.cozumle_ayrintili(ses, 16000) == ("Sarı ışığı aç.", None)
    assert motor.cozumle(ses, 16000) == "Sarı ışığı aç."


def test_cozumle_ayrintili_metinsiz_yanitta_cozumle_gibi_hata_verir():
    motor = _motor({"words": []})
    with pytest.raises(RuntimeError):
        motor.cozumle_ayrintili(np.zeros(1600, dtype=np.float32), 16000)


# --- Istek zaman asimi: erken deneme kisa (5 sn), cumle sonu dokumu 30 sn ---

def test_zaman_asimi_verilmezse_gonderici_eskisi_gibi_dort_argumanla():
    # _motor'un sahte gondericisi tam dort arguman alir: fazlasi TypeError.
    motor = _motor(TEK_KONUSMACI)
    ses = np.zeros(1600, dtype=np.float32)
    assert motor.cozumle(ses, 16000) == "Televizyonu durdur."
    assert motor.cozumle_ayrintili(ses, 16000)[0] == "Televizyonu durdur."


def test_zaman_asimi_verilirse_gondericiye_iletilir():
    gorulen = []

    def gonderici(url, headers, files, data, zaman_asimi="yok"):
        gorulen.append(zaman_asimi)
        return TEK_KONUSMACI
    motor = stt.ElevenLabsStt("a", gonderici=gonderici)
    ses = np.zeros(1600, dtype=np.float32)
    motor.cozumle_ayrintili(ses, 16000, zaman_asimi=5.0)
    motor.cozumle(ses, 16000)
    motor.cozumle_ayrintili(ses, 16000)
    assert gorulen == [5.0, "yok", "yok"]


def test_varsayilan_gonderici_requests_zaman_asimi_30_ya_da_verilen(
        monkeypatch):
    """Gercek sinir: requests.post'a giden timeout (ag YOK: post sahte)."""
    import requests
    gorulen = []

    class Yanit:
        def raise_for_status(self):
            pass

        def json(self):
            return TEK_KONUSMACI

    def post(url, **kw):
        gorulen.append(kw["timeout"])
        return Yanit()
    monkeypatch.setattr(requests, "post", post)
    motor = stt.ElevenLabsStt("a")
    ses = np.zeros(1600, dtype=np.float32)
    assert motor.cozumle(ses, 16000) == "Televizyonu durdur."
    motor.cozumle_ayrintili(ses, 16000)
    motor.cozumle_ayrintili(ses, 16000, zaman_asimi=5.0)
    assert gorulen == [30, 30, 5.0]


def test_yerel_stt_ayrintili_yontem_tasimaz():
    """Yerel motor sozcuk zamani vermez: erken deneme sessizce kapali."""
    assert not hasattr(stt.FasterWhisperStt, "cozumle_ayrintili")
