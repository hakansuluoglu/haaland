import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import dugum_hoparlor as dh

CALIYOR, BOSTA = 2, 1


class SahteSurec:
    def __init__(self):
        self.beklendi = False
        self.sonlandirildi = False

    def wait(self):
        self.beklendi = True

    def poll(self):
        return 0 if self.beklendi else None

    def terminate(self):
        self.sonlandirildi = True


def _hoparlor(**kw):
    klipler = []
    yedekler = []

    def yedek(mp3):
        s = SahteSurec()
        yedekler.append((mp3, s))
        return s

    h = dh.DugumHoparlor(klip_ekle=lambda mp3: klipler.append(mp3) or "http://x/%d.mp3" % len(klipler),
                         klip_cikar=lambda url: klipler.append(("cikti", url)),
                         yedek_baslat=yedek, **kw)
    return h, klipler, yedekler


# --- KlipSunucu -------------------------------------------------------------

def test_klip_sunucu_eklenen_klibi_verir_ve_tahmin_edilemez_ad_kullanir():
    s = dh.KlipSunucu("127.0.0.1")
    try:
        url1, url2 = s.ekle(b"BIR"), s.ekle(b"IKI")
        assert url1 != url2 and url1.endswith(".mp3")
        assert len(url1.rsplit("/", 1)[1]) >= 20
        with urllib.request.urlopen(url1, timeout=3) as y:
            assert y.read() == b"BIR"
            assert y.headers["Content-Type"] == "audio/mpeg"
    finally:
        s.kapat()


def test_klip_sunucu_bilinmeyen_ve_cikarilan_yol_404():
    s = dh.KlipSunucu("127.0.0.1")
    try:
        url = s.ekle(b"X")
        s.cikar(url)
        for yol in (url, url.rsplit("/", 1)[0] + "/", url.rsplit("/", 1)[0] + "/../etc/passwd"):
            with pytest.raises(urllib.error.HTTPError) as hata:
                urllib.request.urlopen(yol, timeout=3)
            assert hata.value.code == 404
    finally:
        s.kapat()


def test_klip_sunucu_eski_klipleri_atar():
    s = dh.KlipSunucu("127.0.0.1")
    try:
        ilk = s.ekle(b"0")
        for i in range(dh.KlipSunucu.AZAMI_KLIP):
            s.ekle(b"x")
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(ilk, timeout=3)
    finally:
        s.kapat()


# --- DugumHoparlor ----------------------------------------------------------

def test_bagli_degilken_yedek_hoparlorden_calar():
    h, klipler, yedekler = _hoparlor()
    surec = h.baslat(b"MP3")
    surec.wait()
    assert yedekler[0][0] == b"MP3" and yedekler[0][1].beklendi
    assert klipler == []
    assert surec.poll() == 0


def test_cihazda_calar_bitince_doner_ve_klibi_cikarir():
    h, klipler, yedekler = _hoparlor()
    gonderilen = []
    h.bagla(gonderilen.append)
    surec = h.baslat(b"MP3")
    assert gonderilen == ["http://x/1.mp3"]
    assert surec.poll() is None
    bitti = threading.Event()
    threading.Thread(target=lambda: (surec.wait(), bitti.set()), daemon=True).start()
    h.durum_bildir(CALIYOR)
    assert not bitti.wait(0.1)      # hala caliyor
    h.durum_bildir(BOSTA)
    assert bitti.wait(2)
    assert surec.poll() == 0
    assert ("cikti", "http://x/1.mp3") in klipler
    assert yedekler == []


def test_cihaz_calmaya_baslamazsa_yedekten_calar():
    h, klipler, yedekler = _hoparlor(baslama_sn=0.05)
    h.bagla(lambda url: None)
    h.cal(b"MP3")                   # durum hic gelmez
    assert yedekler[0][0] == b"MP3" and yedekler[0][1].beklendi


def test_terminate_cihaza_dur_gonderir_ve_beklemeyi_bitirir():
    h, _, _ = _hoparlor()
    gonderilen = []
    h.bagla(gonderilen.append)
    surec = h.baslat(b"MP3")
    h.durum_bildir(CALIYOR)
    bitti = threading.Event()
    threading.Thread(target=lambda: (surec.wait(), bitti.set()), daemon=True).start()
    surec.terminate()
    assert bitti.wait(2)
    assert gonderilen == ["http://x/1.mp3", None]
    assert surec.poll() == 0


def test_cihaz_hic_bitti_demezse_azami_sureden_sonra_doner():
    h, _, _ = _hoparlor(ek_bekleme_sn=0.05)
    h.bagla(lambda url: None)
    surec = h.baslat(b"")           # 0 bayt -> tahmini sure 0
    h.durum_bildir(CALIYOR)
    surec.wait()                    # takilmaz
    assert surec.poll() == 0


def test_onceki_klibin_eski_caliyor_durumu_yeni_klibe_sizmaz():
    h, _, yedekler = _hoparlor(baslama_sn=0.05)
    h.bagla(lambda url: None)
    h.durum_bildir(CALIYOR)         # eski klipten kalma
    h.cal(b"YENI")                  # yeni klip icin durum gelmedi -> yedek
    assert yedekler and yedekler[0][0] == b"YENI"


def test_kopunca_yedege_doner():
    h, _, yedekler = _hoparlor()
    h.bagla(lambda url: None)
    h.kopar()
    h.cal(b"MP3")
    assert len(yedekler) == 1


def test_gonderim_patlarsa_yedekten_calar():
    h, _, yedekler = _hoparlor()

    def patla(url):
        raise RuntimeError("baglanti yok")

    h.bagla(patla)
    h.cal(b"MP3")
    assert len(yedekler) == 1


def test_mp3_sure_tahmini():
    assert dh.sure_tahmini(b"x" * 16000) == pytest.approx(1.0)


# --- ses duzeyi (dugumun hoparloru) -----------------------------------------

def test_ses_duzeyi_bagli_degilken_ayarlanamaz():
    h, _, _ = _hoparlor()
    assert h.ses_duzeyi is None
    assert h.ses_duzeyi_ayarla(0.4) is False


def test_ses_duzeyi_ayarlanir_ve_sinirlanir():
    h, _, _ = _hoparlor()
    gidenler = []
    h.ses_bagla(gidenler.append)
    assert h.ses_duzeyi_ayarla(0.4) is True
    assert h.ses_duzeyi_ayarla(1.7) is True
    assert h.ses_duzeyi_ayarla(-1) is True
    assert gidenler == [0.4, 1.0, 0.0]
    # dugum onaylayana kadar da son istenen deger bilinir (ust uste "kıs")
    assert h.ses_duzeyi == 0.0


def test_dugumun_bildirdigi_ses_duzeyi_okunur():
    h, _, _ = _hoparlor()
    h.ses_bagla(lambda oran: None)
    h.ses_duzeyi_bildir(0.55)
    assert h.ses_duzeyi == pytest.approx(0.55)
    h.ses_duzeyi_bildir(None)       # gecersiz bildirim degeri bozmaz
    h.ses_duzeyi_bildir("bozuk")
    assert h.ses_duzeyi == pytest.approx(0.55)


def test_kopunca_ses_duzeyi_de_ayarlanamaz():
    h, _, _ = _hoparlor()
    h.ses_bagla(lambda oran: None)
    h.bagla(lambda url: None)
    h.kopar()
    assert h.ses_duzeyi_ayarla(0.4) is False


def test_ses_duzeyi_gonderimi_patlarsa_false(capsys):
    h, _, _ = _hoparlor()

    def patla(oran):
        raise RuntimeError("baglanti yok")

    h.ses_bagla(patla)
    assert h.ses_duzeyi_ayarla(0.4) is False
    assert "ayarlanamadi" in capsys.readouterr().out
