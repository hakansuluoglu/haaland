"""ses/telefon.py: telefon (bas-konus) turunun kuyrugu, loopback HTTP ucu,
toplayan calici ve cikis. Ag disari cikmaz: sunucu 127.0.0.1'de bos bir
kapida (port 0) acilir; STT / TTS / Claude yok."""
import base64
import http.client
import io
import json
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import telefon


def wav(sn=1.0, hiz=16000, kanal=1, deger=1000):
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(kanal)
        w.setsampwidth(2)
        w.setframerate(hiz)
        w.writeframes(np.full(int(sn * hiz) * kanal, deger,
                              dtype="<i2").tobytes())
    return tampon.getvalue()


# --- wav_oku ---

def test_wav_oku_float32_dizi():
    ses = telefon.wav_oku(wav(0.5, deger=16384))
    assert ses.dtype == np.float32 and ses.shape == (8000,)
    assert ses[0] == pytest.approx(0.5)


@pytest.mark.parametrize("govde,kod", [
    (b"", 400), (b"merhaba", 400), (wav(1.0, hiz=8000), 400),
    (wav(1.0, kanal=2), 400), (wav(0.02), 400),
    (wav(telefon.SURE_SINIRI_SN + 1), 413)],
    ids=["bos", "metin", "8khz", "stereo", "kisa", "uzun"])
def test_wav_oku_reddeder(govde, kod):
    with pytest.raises(telefon.Gecersiz) as hata:
        telefon.wav_oku(govde)
    assert hata.value.kod == kod


# --- kuyruk ---

def _ana_dongu(kuyruk, sonuc, dur, islenen):
    """Dinleyicinin ana dongusu gibi: isi alir, isler, bitirir."""
    while not dur.is_set():
        is_ = kuyruk.al()
        if is_ is None:
            time.sleep(0.005)
            continue
        islenen.append(is_.ses)
        kuyruk.bitir(is_, sonuc(is_))


def test_kuyruk_isi_ana_donguye_verir_sonucu_doner():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    dur, islenen = threading.Event(), []
    t = threading.Thread(target=_ana_dongu, daemon=True, args=(
        kuyruk, lambda is_: {"durum": "tamam", "cevap": "ok"}, dur, islenen))
    t.start()
    try:
        assert kuyruk.gonder("SES") == (200, {"durum": "tamam",
                                              "cevap": "ok"})
        assert islenen == ["SES"]
    finally:
        dur.set()


def test_kuyruk_mesgulken_hemen_409_ve_is_kuyruga_girmez():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    kod, govde = kuyruk.gonder("SES", mesgul_mu=lambda: True)
    assert kod == 409 and govde == telefon.MESGUL_YANITI
    assert kuyruk.al() is None


def test_kuyruk_ikinci_telefon_beklemeden_409():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    birinci = []
    t = threading.Thread(target=lambda: birinci.append(kuyruk.gonder("A")),
                         daemon=True)
    t.start()
    for _ in range(200):
        if kuyruk._is is not None:
            break
        time.sleep(0.005)
    basla = time.monotonic()
    assert kuyruk.gonder("B")[0] == 409
    assert time.monotonic() - basla < 1
    is_ = kuyruk.al()
    assert is_.ses == "A"
    kuyruk.bitir(is_, {"durum": "tamam"})
    t.join(5)
    assert birinci == [(200, {"durum": "tamam"})]


def test_ana_dongu_mesgul_derse_409():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    dur = threading.Event()
    threading.Thread(target=_ana_dongu, daemon=True, args=(
        kuyruk, lambda is_: {"mesgul": True}, dur, [])).start()
    try:
        assert kuyruk.gonder("SES")[0] == 409
    finally:
        dur.set()


def test_alinmadan_zaman_asimi_isi_geri_alir_sonra_hic_kosmaz():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=0.05)
    kod, govde = kuyruk.gonder("SES")
    assert kod == 504 and "hata" in govde
    assert kuyruk.al() is None          # gec kalan dongu onu islemez
    # kilit birakildi: yeni telefon turu kabul edilir
    t = threading.Thread(target=kuyruk.gonder, args=("YENI",), daemon=True)
    t.start()
    for _ in range(200):
        is_ = kuyruk.al()
        if is_ is not None:
            break
        time.sleep(0.005)
    assert is_.ses == "YENI"
    kuyruk.bitir(is_, {})
    t.join(5)


def test_alindiktan_sonra_zaman_asimi_kilidi_is_bitene_dek_tutar():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=0.05)
    sonuc = []
    t = threading.Thread(target=lambda: sonuc.append(kuyruk.gonder("A")),
                         daemon=True)
    t.start()
    for _ in range(200):
        is_ = kuyruk.al()
        if is_ is not None:
            break
        time.sleep(0.005)
    t.join(5)
    assert sonuc[0][0] == 504
    assert kuyruk.gonder("B")[0] == 409   # A hala isleniyor
    kuyruk.bitir(is_, {"durum": "tamam"})
    t2 = threading.Thread(target=kuyruk.gonder, args=("C",), daemon=True)
    t2.start()
    for _ in range(200):
        is2 = kuyruk.al()
        if is2 is not None:
            break
        time.sleep(0.005)
    assert is2.ses == "C"
    kuyruk.bitir(is2, {})


# --- toplayan calici ve cikis ---

def test_toplayan_calici_calmaz_toplar():
    c = telefon.ToplayanCalici()
    c.tur_baslat()
    c.soyle("Bir.")
    c.soyle("İki?")
    assert c.soylenenler == ["Bir.", "İki?"] and not c.mesgul()
    c.kes()
    c.soyle("Üç.")
    assert c.soylenenler == ["Bir.", "İki?"]
    c.bekle()
    c.tur_baslat()
    assert c.soylenenler == []


def test_cikis_seslendirir_ve_birlestirir():
    cikis = telefon.Cikis(lambda metin: ("mp3:" + metin).encode())
    cikis.soyle("Tamam.")
    assert cikis.metin() == "Tamam."
    assert cikis.mp3() == b"mp3:Tamam."


def test_cikis_seslendiremezse_hata_atar_yazi_kalir():
    def patla(metin):
        raise RuntimeError("kota")
    cikis = telefon.Cikis(patla)
    with pytest.raises(telefon.SesUretilemedi):
        cikis.soyle("Yeni sesim bu.")
    assert cikis.metin(hata_dahil=True) == "Yeni sesim bu."
    assert cikis.metin() == ""
    assert cikis.mp3() is None


def test_cikis_tts_yoksa_yalniz_yazi():
    cikis = telefon.Cikis(None)
    cikis.soyle("Tamam.")
    assert (cikis.metin(), cikis.mp3()) == ("Tamam.", None)


def test_yanit_govdesi_base64():
    govde = telefon.yanit_govdesi({"durum": "tamam", "duyulan": "a",
                                   "cevap": "b", "mp3": b"\xff\xfb",
                                   "devam": True, "yol": "sohbet"})
    assert govde == {"durum": "tamam", "duyulan": "a", "cevap": "b",
                     "ses": base64.b64encode(b"\xff\xfb").decode(),
                     "devam": True, "yol": "sohbet"}
    assert telefon.yanit_govdesi({"durum": "bos"})["ses"] is None


# --- loopback HTTP ucu ---

class SahteKuyruk:
    def __init__(self, yanit=(200, {"durum": "tamam"})):
        self.yanit = yanit
        self.gelenler = []

    def gonder(self, ses, mesgul_mu=None, duzey=None):
        self.gelenler.append(ses)
        self.duzeyler = getattr(self, "duzeyler", []) + [duzey]
        return self.yanit


@pytest.fixture
def uc():
    kuyruk = SahteKuyruk()
    sunucu = telefon.KonusSunucu(kuyruk, port=0)
    sunucu.baslat()
    yield sunucu, kuyruk
    sunucu.kapat()


def _iste(sunucu, yontem="POST", yol="/konus", govde=None, basliklar=None):
    b = http.client.HTTPConnection("127.0.0.1", sunucu.port, timeout=5)
    try:
        b.request(yontem, yol, body=govde, headers=basliklar or {})
        y = b.getresponse()
        return y.status, json.loads(y.read().decode("utf-8"))
    finally:
        b.close()


W = {"Content-Type": "audio/wav"}


def test_uc_yalniz_loopbackte_dinler(uc):
    sunucu, _ = uc
    assert sunucu.adres[0] == "127.0.0.1"


def test_uc_sesi_kuyruga_verir(uc):
    sunucu, kuyruk = uc
    kod, govde = _iste(sunucu, govde=wav(0.5), basliklar=W)
    assert (kod, govde) == (200, {"durum": "tamam"})
    assert kuyruk.gelenler[0].shape == (8000,)


@pytest.mark.parametrize("yontem,yol,govde,basliklar,kod", [
    ("POST", "/konus", wav(0.5), {"Content-Type": "text/plain"}, 415),
    ("POST", "/konus", b"merhaba", W, 400),
    ("POST", "/konus", wav(0.5), dict(W, Origin="http://kotu.site"), 403),
    ("POST", "/konus", wav(0.5), dict(W, Host="kotu.site:8759"), 403),
    ("POST", "/baska", wav(0.5), W, 404),
    ("GET", "/konus", None, {}, 404)],
    ids=["tur", "wav_degil", "origin", "host", "yol", "get"])
def test_uc_reddeder(uc, yontem, yol, govde, basliklar, kod):
    sunucu, kuyruk = uc
    assert _iste(sunucu, yontem, yol, govde, basliklar)[0] == kod
    assert kuyruk.gelenler == []


def test_uc_buyuk_govdeyi_okumadan_413(uc):
    sunucu, kuyruk = uc
    b = http.client.HTTPConnection("127.0.0.1", sunucu.port, timeout=5)
    try:
        b.putrequest("POST", "/konus")
        b.putheader("Content-Type", "audio/wav")
        b.putheader("Content-Length", str(telefon.GOVDE_SINIRI + 1))
        b.endheaders()
        assert b.getresponse().status == 413
    finally:
        b.close()
    assert kuyruk.gelenler == []


def test_kapi_doluysa_sunucu_kurulmaz_dinleyici_yasar(capsys):
    birinci = telefon.sunucu_baslat(SahteKuyruk(), 0)
    try:
        assert telefon.sunucu_baslat(SahteKuyruk(), birinci.port) is None
        assert "telefon" in capsys.readouterr().out
    finally:
        birinci.kapat()


@pytest.mark.parametrize("ortam,port", [
    ({}, 8759), ({"SES_KONUS_PORT": "9001"}, 9001),
    ({"SES_KONUS_PORT": "x"}, 8759), ({"SES_KONUS_PORT": "0"}, None),
    ({"SES_KONUS_PORT": "kapali"}, None)])
def test_port_ortamdan(ortam, port):
    assert telefon.port_oku(ortam) == port


def test_uc_duzey_basligini_kuyruga_tasir(uc):
    sunucu, kuyruk = uc
    _iste(sunucu, govde=wav(0.5), basliklar=dict(W, **{"X-Ev-Duzey":
                                                       "ev_halki"}))
    _iste(sunucu, govde=wav(0.5), basliklar=W)
    assert kuyruk.duzeyler == ["ev_halki", None]


def test_kuyruk_isin_duzeyini_tasir():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    sonuc = []
    t = threading.Thread(target=lambda: sonuc.append(
        kuyruk.gonder("SES", duzey="ev_halki")), daemon=True)
    t.start()
    for _ in range(200):
        is_ = kuyruk.al()
        if is_ is not None:
            break
        time.sleep(0.005)
    assert is_.duzey == "ev_halki"
    kuyruk.bitir(is_, {})
    t.join(5)


def test_yanit_govdesi_degisen_yalniz_bir_sey_degistiyse():
    sonuc = {"durum": "tamam", "duyulan": "x", "cevap": "y", "mp3": None,
             "devam": False, "yol": "ev"}
    assert "degisen" not in telefon.yanit_govdesi(sonuc)
    assert "degisen" not in telefon.yanit_govdesi(dict(sonuc, degisen=[]))
    kayit = {"kimlik": "salon", "ad": "Salon ışığı", "tur": "isik",
             "ozet": "%80"}
    govde = telefon.yanit_govdesi(dict(sonuc, degisen=[kayit, "bozuk"]))
    assert govde["degisen"] == [kayit]
