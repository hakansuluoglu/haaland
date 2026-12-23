"""Kuru prova araci: ses dosyasi -> analizci -> sef -> sahte lambalar.
Hicbir test aga, lambaya ya da ses aygitina dokunmaz."""
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import muzik_prova, muzik_sentetik
from ses import muzik_sef

HIZ = 16000


def _wav(yol, veri, hiz, kanal=1, genislik=2):
    veri = np.asarray(veri, dtype=np.float64)
    if kanal > 1:
        veri = np.repeat(veri[:, None], kanal, axis=1).reshape(-1)
    if genislik == 1:
        ham = (veri * 127 + 128).astype(np.uint8).tobytes()
    elif genislik == 2:
        ham = (veri * 32767).astype("<i2").tobytes()
    elif genislik == 3:
        tam = (veri * (2 ** 23 - 1)).astype("<i4")
        ham = b"".join(int(x).to_bytes(4, "little", signed=True)[:3]
                       for x in tam)
    else:
        ham = (veri * (2 ** 31 - 1)).astype("<i4").tobytes()
    with wave.open(str(yol), "wb") as dosya:
        dosya.setnchannels(kanal)
        dosya.setsampwidth(genislik)
        dosya.setframerate(hiz)
        dosya.writeframes(ham)


def _sinus(hiz, sure, frekans=440.0, genlik=0.5):
    t = np.arange(int(hiz * sure)) / float(hiz)
    return genlik * np.sin(2 * np.pi * frekans * t)


# --- ses okuma ---------------------------------------------------------------

@pytest.mark.parametrize("hiz,kanal,genislik", [
    (16000, 1, 2), (44100, 2, 2), (48000, 2, 3), (8000, 1, 1), (22050, 1, 4)])
def test_wav_her_bicimden_16k_monoya(tmp_path, hiz, kanal, genislik):
    yol = tmp_path / "a.wav"
    _wav(yol, _sinus(hiz, 1.0), hiz, kanal, genislik)
    ses = muzik_prova.wav_oku(yol)
    assert ses.dtype == np.float32
    assert abs(len(ses) - HIZ) <= 2                 # sure korunur
    rms = float(np.sqrt(np.mean(ses[800:-800] ** 2)))
    assert abs(rms - 0.5 / np.sqrt(2)) < 0.03       # genlik korunur
    # frekans korunur: 440 Hz'te tepe
    izge = np.abs(np.fft.rfft(ses))
    assert abs(np.argmax(izge) * HIZ / len(ses) - 440.0) < 3.0


def test_wav_olmayan_dosya_turkce_hata(tmp_path):
    yol = tmp_path / "sarki.mp3"
    yol.write_bytes(b"ID3\x03 bu bir wav degil")
    with pytest.raises(ValueError) as hata:
        muzik_prova.wav_oku(yol)
    assert "ffmpeg" in str(hata.value)


def test_ornekleme_yuksek_frekansi_katlamaz():
    # 44.1 kHz'te 12 kHz ton, 16 kHz'e inince 4 kHz'e katlanmamali
    ses = muzik_prova.ornekle(_sinus(44100, 1.0, 12000.0), 44100)
    assert float(np.sqrt(np.mean(ses ** 2))) < 0.02


def test_wav_yaz_oku_gidis_donus(tmp_path):
    ses = _sinus(HIZ, 0.5, genlik=0.01).astype(np.float32)
    muzik_prova.wav_yaz(tmp_path / "b.wav", ses)
    geri = muzik_prova.wav_oku(tmp_path / "b.wav")
    assert len(geri) == len(ses)
    assert abs(float(np.max(np.abs(geri))) - 0.8) < 0.01  # duyulur duzey


# --- prova -------------------------------------------------------------------

@pytest.fixture(scope="module")
def tekno():
    return muzik_prova.prova(muzik_sentetik.mikrofon_gibi(
        muzik_sentetik.tekno(128, 30.0)))


@pytest.fixture(scope="module")
def romantik():
    return muzik_prova.prova(muzik_sentetik.mikrofon_gibi(
        muzik_sentetik.romantik(66, 30.0)))


def test_bes_lamba_sirayla(tekno):
    assert [l.kimlik for l in tekno.lambalar] == [
        "tv_sol", "tv_sag", "ayna", "hue_iris", "sari"]
    assert [l.aile for l in tekno.lambalar] == [
        "wiz", "wiz", "yeelight", "hue", "yeelight"]
    assert all(l.komutlar for l in tekno.lambalar)


def test_tekno_enerjik_olur_ve_tempo_bulunur(tekno):
    assert tekno.stiller[0][1] == "notr"          # karar gelene kadar
    assert tekno.stiller[-1][1] == "enerjik"
    assert tekno.stiller[-1][0] < 15.0            # 15 sn icinde karar
    tempolar = [o["tempo"] for o in tekno.olcumler[10:] if o.get("tempo")]
    assert abs(float(np.median(tempolar)) - 128.0) <= 3.0


def test_romantik_sakin_olur_ve_nabiz_atmaz(romantik):
    assert romantik.stiller[-1][1] == "sakin"
    for lamba in romantik.lambalar:
        son = [k for k in lamba.komutlar if k[0] > 15.0]
        assert len(son) / 15.0 <= 1.3             # saniyede ~1 yavas komut
        assert all(k[4] >= 800 for k in son)      # hep uzun gecis


def test_sessizlikte_dinlenmeye_gecer():
    sonuc = muzik_prova.prova(muzik_sentetik.mikrofon_gibi(
        muzik_sentetik.sessizlik(25.0), dip_gurultu=0.0003))
    assert sonuc.stiller[-1][1] == "dinlenme"
    assert 14.0 <= sonuc.stiller[-1][0] <= 18.0


def test_uzun_sessizlikte_mod_kendiliginden_biter():
    sonuc = muzik_prova.prova(
        muzik_sentetik.sessizlik(12.0),
        sef_ayar={"sessiz_dinlen_sn": 3.0, "sessiz_bitir_sn": 8.0})
    assert sonuc.bitis_nedeni == "sessizlik"


@pytest.mark.parametrize("ad", sorted(muzik_sentetik.ORNEKLER))
def test_her_ornekte_guvenlik_denetimi_temiz(ad):
    ses = muzik_sentetik.mikrofon_gibi(muzik_sentetik.ORNEKLER[ad](25.0))
    sonuc = muzik_prova.prova(ses)
    assert sonuc.denetim["ihlaller"] == []
    assert sonuc.denetim["buyuk_adim_1sn"] <= muzik_sef.BUYUK_ADIM_SINIRI
    assert sonuc.denetim["yon_degisimi_1sn"] <= muzik_sef.YON_DEGISIMI_SINIRI
    alt, ust = sonuc.denetim["parlaklik"]
    assert muzik_sef.TABAN <= alt <= ust <= muzik_sef.TAVAN


def test_her_lamba_ailesinin_hizini_asmaz(tekno):
    for lamba in tekno.lambalar:
        anlar = [k[0] for k in lamba.komutlar]
        en_kisa = min(b - a for a, b in zip(anlar, anlar[1:]))
        assert en_kisa >= lamba.aralik_sn - 1e-6
        assert len(anlar) / tekno.sure_sn <= 1.0 / lamba.aralik_sn


def test_zorlanan_stil_hemen_uygulanir():
    ses = muzik_sentetik.mikrofon_gibi(muzik_sentetik.tekno(128, 12.0))
    sonuc = muzik_prova.prova(ses, stil="sakin")
    assert [s for _, s in sonuc.stiller] == ["sakin"]


def test_taban_tavan_uygulanir():
    ses = muzik_sentetik.mikrofon_gibi(muzik_sentetik.tekno(128, 15.0))
    sonuc = muzik_prova.prova(ses, taban=30, tavan=55)
    ps = [k[3] for l in sonuc.lambalar for k in l.komutlar]
    assert 30 <= min(ps) and max(ps) <= 55
    assert sonuc.denetim["ihlaller"] == []


def test_vurus_nabzi_gercek_vurusa_denk_gelir():
    """Uctan uca gecikme telafisi: tik izinde (120 BPM, vuruslar 0.5 sn'de
    bir) lambanin PARLADIGI an — komutun gorundugu an — gercek vurustan en
    cok 70 ms sapar. Mikrofon 80 ms, lamba 60-200 ms gecikmeli oldugu halde:
    sef vurusu ongorup komutu erken yollar."""
    ses = muzik_sentetik.mikrofon_gibi(muzik_sentetik.tik_izi(120, 30.0))
    sonuc = muzik_prova.prova(ses, stil="enerjik")
    for lamba in sonuc.lambalar:
        onceki = None
        sapmalar = []
        for gonderim, gorunme, _, p, _ in lamba.komutlar:
            if onceki is not None and p > onceki and gonderim > 12.0:
                en_yakin = round(gorunme / 0.5) * 0.5
                sapmalar.append(abs(gorunme - en_yakin))
            onceki = p
        assert len(sapmalar) >= 8, lamba.kimlik
        assert float(np.median(sapmalar)) <= 0.07, (lamba.kimlik, sapmalar)


def test_analiz_gec_gorur_erken_degil():
    """Mikrofon gecikmesi benzetimi: ilk komut, ilk paket gelmeden once
    cikan ses bilgisine dayanamaz — vurus izgarasi ancak sesten sonra olusur."""
    ses = muzik_sentetik.mikrofon_gibi(muzik_sentetik.tik_izi(120, 12.0))
    sonuc = muzik_prova.prova(ses)
    assert sonuc.vuruslar and sonuc.vuruslar[0] > 2.0


def test_islemci_yuku_olculur(tekno):
    # Islemci suresi (process_time): makine yuklu olsa da bekleme sayilmaz,
    # oran duvar saatindeki gibi sallanmaz (bu makinede ~130 kat).
    assert muzik_prova._islemci_saati is time.process_time
    assert tekno.analiz_sn > 0
    assert tekno.hiz_kati > 20       # zayif makinede bile gercek zamandan hizli


def test_islemci_yuku_her_tikte_analiz_ve_sef_ayri_toplanir(monkeypatch):
    """Sahte saat (her okumada 1 ms): olcum ve hiz_kati hesabi belirli."""
    cagri = [0]

    def sahte_saat():
        cagri[0] += 1
        return cagri[0] * 0.001
    monkeypatch.setattr(muzik_prova, "_islemci_saati", sahte_saat)
    sonuc = muzik_prova.prova(muzik_sentetik.tekno(128, 2.0))
    tik = cagri[0] / 3               # tik basina uc okuma: bas, ara, son
    assert tik == int(2.0 / muzik_prova.TIK_SN) + 1
    assert sonuc.analiz_sn == pytest.approx(tik * 0.001)
    assert sonuc.sef_sn == pytest.approx(tik * 0.001)
    assert sonuc.hiz_kati == pytest.approx(2.0 / (2 * tik * 0.001))


# --- ciktilar ----------------------------------------------------------------

def test_yazi_ozeti(tekno):
    metin = "\n".join(muzik_prova.yazi(tekno))
    assert "enerjik" in metin
    assert "128 BPM" in metin
    assert "TEMIZ" in metin
    for ad in ("tv_sol", "hue_iris", "sari"):
        assert ad in metin


def test_saniye_dokumu_her_saniye_bir_satir(tekno):
    satirlar = muzik_prova.yazi(tekno, saniye=True)
    dokum = [s for s in satirlar if " | #" in s or " | -" in s]
    assert 27 <= len(dokum) <= 30
    assert "\x1b[" not in "\n".join(satirlar)
    renkli = muzik_prova.yazi(tekno, saniye=True, renkli=True)
    assert "\x1b[48;2;" in "\n".join(renkli)


def test_denetim_ihlali_yakalar():
    """Denetimin kendisi kor degil: kurallari cigneyen akis ihlal sayilir."""
    lamba = muzik_prova.ProvaLamba("x", "wiz")
    for i in range(12):                       # 10 Hz, 80 puanlik strob
        lamba.simdi = i * 0.1
        lamba.gonder((255, 255, 255), 10 if i % 2 else 90, 50)
    sonuc = muzik_prova.denetle([lamba], taban=15, tavan=100)
    metin = " ".join(sonuc["ihlaller"])
    assert "buyuk parlaklik adimi" in metin
    assert "yon degisimi" in metin
    assert "arayla komut" in metin
    assert "ms gecis" in metin
    assert "parlaklik 10..90" in metin


def test_html_tek_dosya_ve_dis_kaynaksiz(tmp_path, tekno):
    yol = muzik_prova.html_yaz(tmp_path / "alt" / "p.html", tekno, "deneme",
                               "file:///tmp/a.wav")
    metin = yol.read_text(encoding="utf-8")
    assert "__VERI__" not in metin
    assert "http://" not in metin and "https://" not in metin
    assert "<script src" not in metin and "<link" not in metin
    ham = metin.split("const VERI = ", 1)[1].split(";\nconst STIL_RENGI")[0]
    veri = json.loads(ham.replace("<\\/", "</"))
    assert veri["ses"] == "file:///tmp/a.wav"
    assert [l["ad"] for l in veri["lambalar"]][0] == "tv_sol"
    assert len(veri["lambalar"][0]["komutlar"]) == len(
        tekno.lambalar[0].komutlar)
    assert veri["stiller"][-1][1] == "enerjik"


def test_html_baslik_betik_kapatamaz(tmp_path, tekno):
    yol = muzik_prova.html_yaz(tmp_path / "p.html", tekno,
                               "</script><b>x", None)
    assert "</script><b>x" not in yol.read_text(encoding="utf-8")


# --- komut satiri ------------------------------------------------------------

def test_cli_ornek(tmp_path):
    satirlar = []
    kod = muzik_prova.main(["--ornek", "tekno", "--sure", "14",
                            "--html", str(tmp_path / "t.html"),
                            "--json", str(tmp_path / "t.json")],
                           cikti=satirlar.append)
    assert kod == 0
    assert any("enerjik" in s for s in satirlar)
    assert (tmp_path / "t.html").exists()
    assert (tmp_path / "t.wav").exists()           # dinlenecek ses yaninda
    veri = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert veri["ses"].startswith("file://")


def test_cli_wav_dosyasi(tmp_path):
    yol = tmp_path / "sarki.wav"
    _wav(yol, muzik_sentetik.pop(100, 12.0) * 0.5, 16000)
    satirlar = []
    kod = muzik_prova.main([str(yol), "--oda", "--saniye"],
                           cikti=satirlar.append)
    assert kod == 0
    assert satirlar[0].startswith("sarki.wav")


def test_cli_kaynak_yoksa_ya_da_cift_kaynakta_yardim():
    satirlar = []
    assert muzik_prova.main([], cikti=satirlar.append) == 2
    assert muzik_prova.main(["a.wav", "--ornek", "pop"],
                            cikti=satirlar.append) == 2


def test_cli_okunamayan_dosya(tmp_path):
    satirlar = []
    kod = muzik_prova.main([str(tmp_path / "yok.wav")],
                           cikti=satirlar.append)
    assert kod == 1 and satirlar


def test_cli_mikrofon_sahte_aygitla():
    class SahteSd:
        def __init__(self):
            self.cagri = None

        def rec(self, adet, samplerate, channels, dtype):
            self.cagri = (adet, samplerate, channels, dtype)
            return muzik_sentetik.mikrofon_gibi(
                muzik_sentetik.pop(100, adet / 16000.0)).reshape(-1, 1)

        def wait(self):
            pass

    sd = SahteSd()
    satirlar = []
    kod = muzik_prova.main(["--mikrofon", "8"], cikti=satirlar.append, sd=sd)
    assert kod == 0
    assert sd.cagri == (8 * 16000, 16000, 1, "float32")


# --- gercek lambalara yol yok ------------------------------------------------

def test_arac_gercek_gondericilere_ulasamaz():
    """Kuru prova hicbir sekilde gercek lambaya komut gonderemez: ag
    modulleri, ev katmani ve canli mod ice aktarilmaz."""
    import ast
    agac = ast.parse(Path(muzik_prova.__file__).read_text(encoding="utf-8"))
    aktarilan = set()
    for dugum in ast.walk(agac):
        if isinstance(dugum, ast.Import):
            aktarilan.update(ad.name for ad in dugum.names)
        elif isinstance(dugum, ast.ImportFrom):
            aktarilan.add(dugum.module or "")
            aktarilan.update("%s.%s" % (dugum.module, ad.name)
                             for ad in dugum.names)
    for ad in aktarilan:
        kok = ad.split(".")[0]
        assert kok not in ("socket", "ev", "urllib", "http", "asyncio",
                           "aioesphomeapi", "requests", "subprocess"), ad
        assert "muzik_lamba" not in ad and "muzik_modu" not in ad, ad


def test_zamanlama_sabitleri_canli_modla_ayni():
    from ses import muzik_modu
    assert muzik_prova.TIK_SN == muzik_modu.TIK_SN
    assert muzik_prova.MIK_GECIKME_SN == muzik_modu.MIK_GECIKME_SN
