"""ev/konus.py: POST /konus govdesinin (WAV) denetimi + dinleyiciye iletim.

Ag yok: iletim sahte `ac` ile; gercek 8759'e hicbir sey gitmez."""
import io
import json
import struct
import urllib.error
import wave

import pytest

from ev import konus


def wav(sn=1.0, hiz=16000, kanal=1, genislik=2, ara_parca=False):
    """Test WAV'i. ara_parca: fmt ile data arasina bilinmeyen bir parca
    (iOS kayitlarindaki "FLLR" dolgusu gibi)."""
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(kanal)
        w.setsampwidth(genislik)
        w.setframerate(hiz)
        w.writeframes(b"\x01\x00" * kanal * (genislik // 2)
                      * int(sn * hiz))
    ham = tampon.getvalue()
    if not ara_parca:
        return ham
    data = ham.index(b"data")
    dolgu = b"FLLR" + struct.pack("<I", 8) + b"\0" * 8
    govde = ham[12:data] + dolgu + ham[data:]
    return b"RIFF" + struct.pack("<I", 4 + len(govde)) + b"WAVE" + govde


def test_gecerli_wav_suresi_doner():
    assert konus.wav_denetle(wav(1.5)) == pytest.approx(1.5)


def test_ara_parcali_wav_kabul_edilir():
    assert konus.wav_denetle(wav(1.0, ara_parca=True)) == pytest.approx(1.0)


@pytest.mark.parametrize("govde", [
    b"", b"merhaba", b"RIFF\x00\x00\x00\x00WAVE",
    wav(1.0, hiz=44100), wav(1.0, kanal=2), wav(1.0, genislik=1),
    wav(0.0), wav(0.05)],
    ids=["bos", "metin", "riff_kirpik", "44khz", "stereo", "8bit", "0sn",
         "50ms"])
def test_gecersiz_wav_400(govde):
    with pytest.raises(konus.Gecersiz) as hata:
        konus.wav_denetle(govde)
    assert hata.value.kod == 400


def test_kirpik_veri_400():
    with pytest.raises(konus.Gecersiz) as hata:
        konus.wav_denetle(wav(1.0)[:-100])
    assert hata.value.kod == 400


def test_uzun_kayit_413():
    with pytest.raises(konus.Gecersiz) as hata:
        konus.wav_denetle(wav(konus.SURE_SINIRI_SN + 0.5))
    assert hata.value.kod == 413


def test_sinirdaki_kayit_govde_sinirina_sigar():
    assert len(wav(konus.SURE_SINIRI_SN)) <= konus.GOVDE_SINIRI
    assert konus.wav_denetle(wav(konus.SURE_SINIRI_SN)) == pytest.approx(
        konus.SURE_SINIRI_SN)


@pytest.mark.parametrize("tur,gecerli", [
    ("audio/wav", True), ("audio/x-wav", True), ("audio/wave", True),
    ("Audio/WAV; charset=binary", True), (None, False), ("", False),
    ("application/json", False), ("audio/mpeg", False),
    ("application/octet-stream", False)])
def test_icerik_turu(tur, gecerli):
    assert konus.tur_gecerli(tur) is gecerli


class _Yanit:
    def __init__(self, kod, govde):
        self.status = kod
        self._govde = govde

    def read(self):
        return self._govde

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _ac_kaydeden(yanit=None, hata=None):
    cagrilar = []

    def ac(istek, timeout):
        cagrilar.append((istek, timeout))
        if hata is not None:
            raise hata
        return yanit
    return ac, cagrilar


def test_iletici_yalniz_loopbacke_yollar_ve_yaniti_doner():
    sonuc = {"durum": "tamam", "duyulan": "selam", "cevap": "İyiyim.",
             "ses": None, "devam": False, "yol": "sohbet"}
    ac, cagrilar = _ac_kaydeden(_Yanit(200, json.dumps(sonuc).encode()))
    ilet = konus.Iletici(port=9999, ac=ac)
    assert ilet(b"WAVDATA") == (200, sonuc)
    istek, zaman = cagrilar[0]
    assert istek.full_url == "http://127.0.0.1:9999/konus"
    assert istek.get_method() == "POST"
    assert istek.data == b"WAVDATA"
    assert istek.get_header("Content-type") == "audio/wav"
    assert zaman == konus.ILETIM_ZAMANASIMI_SN
    assert istek.get_header("X-ev-duzey") is None


def test_iletici_duzeyi_basliga_koyar():
    ac, cagrilar = _ac_kaydeden(_Yanit(200, b'{"durum": "tamam"}'))
    konus.Iletici(port=1, ac=ac)(b"x", duzey="ev_halki")
    assert cagrilar[0][0].get_header("X-ev-duzey") == "ev_halki"


def _http_hatasi(kod, govde):
    return urllib.error.HTTPError("http://127.0.0.1:1/konus", kod, "x", {},
                                  io.BytesIO(govde))


def test_iletici_mesgul_409_aynen_gecer():
    govde = {"hata": "Şu an başka bir konuşma sürüyor.", "mesgul": True}
    ac, _ = _ac_kaydeden(hata=_http_hatasi(409, json.dumps(govde).encode()))
    assert konus.Iletici(port=1, ac=ac)(b"x") == (409, govde)


def test_iletici_dinleyici_kapali_503():
    ac, _ = _ac_kaydeden(hata=urllib.error.URLError(
        ConnectionRefusedError(61, "refused")))
    kod, govde = konus.Iletici(port=1, ac=ac)(b"x")
    assert kod == 503 and govde == {"hata": konus.KAPALI}


def test_iletici_zaman_asimi_504():
    ac, _ = _ac_kaydeden(hata=TimeoutError("timed out"))
    kod, govde = konus.Iletici(port=1, ac=ac)(b"x")
    assert kod == 504 and govde == {"hata": konus.ZAMAN_ASIMI}


def test_iletici_bozuk_yanit_502():
    ac, _ = _ac_kaydeden(_Yanit(200, b"<html>"))
    kod, govde = konus.Iletici(port=1, ac=ac)(b"x")
    assert kod == 502 and "hata" in govde
    ac, _ = _ac_kaydeden(hata=_http_hatasi(500, b"patladi"))
    kod, govde = konus.Iletici(port=1, ac=ac)(b"x")
    assert kod == 502


@pytest.mark.parametrize("ortam,port", [
    ({}, 8759), ({"SES_KONUS_PORT": "9001"}, 9001),
    ({"SES_KONUS_PORT": "bozuk"}, 8759), ({"SES_KONUS_PORT": "0"}, None),
    ({"SES_KONUS_PORT": "kapali"}, None)])
def test_port_ortamdan(ortam, port):
    assert konus.port_oku(ortam) == port
