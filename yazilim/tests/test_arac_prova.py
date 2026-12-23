import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import prova


# --- Ses dugumu kontrolu ---------------------------------------------------

class SahteSoket:
    def close(self):
        pass


def test_ses_dugumu_ulasilirsa_gecer(tmp_path):
    dosya = tmp_path / "cihaz.json"
    dosya.write_text(json.dumps({"adres": "192.168.1.50", "port": 6053}))
    ok, mesaj = prova.ses_dugumu_kontrol(
        baglan=lambda adres, timeout: SahteSoket(), cihaz_json=dosya)
    assert ok
    assert "192.168.1.50" in mesaj


def test_ses_dugumu_kapaliysa_dusme_mesaji(tmp_path):
    dosya = tmp_path / "cihaz.json"
    dosya.write_text(json.dumps({"adres": "192.168.1.50", "port": 6053}))

    def patlayan(adres, timeout):
        raise OSError("kapali")

    ok, mesaj = prova.ses_dugumu_kontrol(baglan=patlayan, cihaz_json=dosya)
    assert not ok
    assert "mikrofon" in mesaj.lower()


def test_cihaz_json_yoksa_kurulum_yolu_gosterilir(tmp_path):
    ok, mesaj = prova.ses_dugumu_kontrol(cihaz_json=tmp_path / "yok.json")
    assert not ok
    assert "cihaz.json" in mesaj


@pytest.mark.parametrize("icerik", ['{"ip": "192.168.1.50"}', "[]", '"metin"'])
def test_cihaz_json_semasi_bozuksa_patlamaz(tmp_path, icerik):
    """JSON gecerli ama beklenen alanlar yok — arac cokmeden ayni dostane
    mesaji vermeli (on-kontrol asla istisna atmaz sozlesmesi)."""
    dosya = tmp_path / "cihaz.json"
    dosya.write_text(icerik)
    ok, mesaj = prova.ses_dugumu_kontrol(
        baglan=lambda adres, timeout: SahteSoket(), cihaz_json=dosya)
    assert not ok
    assert "cihaz.json" in mesaj


def test_cihaz_ayar_kontrol_yalniz_dosyaya_bakar(tmp_path):
    """Servis baslaticisinin kullandigi kontrol: aga cikmaz, adresi basmaz."""
    dosya = tmp_path / "cihaz.json"
    dosya.write_text(json.dumps({"adres": "192.168.1.50", "port": 6053}))
    ok, mesaj = prova.cihaz_ayar_kontrol(cihaz_json=dosya)
    assert ok
    assert "192.168.1.50" not in mesaj


@pytest.mark.parametrize("icerik", [None, '{"ip": "x"}', "bozuk{"])
def test_cihaz_ayar_kontrol_eksikse_ayni_mesaj(tmp_path, icerik):
    dosya = tmp_path / "cihaz.json"
    if icerik is not None:
        dosya.write_text(icerik)
    ok, mesaj = prova.cihaz_ayar_kontrol(cihaz_json=dosya)
    assert not ok
    # ses_dugumu_kontrol ile birebir ayni cumle
    assert mesaj == prova.ses_dugumu_kontrol(cihaz_json=dosya)[1]


# --- Anahtar / sayac / model ----------------------------------------------

def test_anahtar_varsa_gecer():
    ok, _ = prova.anahtar_kontrol("ANTHROPIC_API_KEY",
                                  {"ANTHROPIC_API_KEY": "sk-x"})
    assert ok


def test_anahtar_yoksa_adiyla_soyler():
    ok, mesaj = prova.anahtar_kontrol("ELEVENLABS_API_KEY", {})
    assert not ok
    assert "ELEVENLABS_API_KEY" in mesaj


def test_sayac_varsayilan_bilgi_verir():
    ok, mesaj = prova.sayac_kontrol({})
    assert ok
    assert "300" in mesaj


def test_sayac_dusuk_sinirda_uyarir():
    ok, mesaj = prova.sayac_kontrol({"SOHBET_GUNLUK_SINIR": "3"})
    assert not ok
    assert "3" in mesaj


def test_sayac_sayisal_degilse_uyarir():
    ok, mesaj = prova.sayac_kontrol({"SOHBET_GUNLUK_SINIR": "abc"})
    assert not ok


def test_model_ayarsizsa_varsayilan_ucuz_model():
    # Varsayilan ucuz model; ayarsiz olmak uyari degil.
    ok, mesaj = prova.model_kontrol({})
    assert ok
    assert "claude-haiku-5-5" in mesaj


def test_model_ayarliysa_gecer():
    ok, mesaj = prova.model_kontrol({"SOHBET_MODEL": "claude-haiku-4-5"})
    assert ok


# --- Hazir sesler ----------------------------------------------------------

def test_hazir_sesler_eksikse_isitma_onerilir(tmp_path):
    ok, mesaj = prova.hazir_sesler_kontrol(klasor=tmp_path)
    assert not ok
    assert "sohbet.sesler" in mesaj


def test_hazir_sesler_tamsa_gecer(tmp_path):
    import hashlib
    from sohbet import sesler
    for cumle in sesler.CUMLELER.values():
        ad = hashlib.sha1(cumle.encode("utf-8")).hexdigest() + ".mp3"
        (tmp_path / ad).write_bytes(b"mp3")
    ok, _ = prova.hazir_sesler_kontrol(klasor=tmp_path)
    assert ok


# --- Birim test kosusu -----------------------------------------------------

class SahteKosu:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_testler_gecince_ok():
    ok, mesaj = prova.testleri_kos(
        kosucu=lambda *a, **k: SahteKosu(0, stdout="147 passed\n"))
    assert ok
    assert "147 passed" in mesaj


def test_testler_kalinca_kuyruk_gosterilir():
    ok, mesaj = prova.testleri_kos(
        kosucu=lambda *a, **k: SahteKosu(1, stdout="1 failed, 3 passed\n"))
    assert not ok
    assert "1 failed" in mesaj


def test_pytest_kosulamazsa_uyari():
    def patlayan(*a, **k):
        raise OSError("pytest yok")

    ok, mesaj = prova.testleri_kos(kosucu=patlayan)
    assert not ok
    assert "kosulamadi" in mesaj


def test_stdout_bossa_stderr_kuyrugu_gosterilir():
    """pytest toplama hatasi stdout'u bos birakip stderr'e yazabilir —
    sessiz 'cikti yok' yerine gercek hata gorunmeli."""
    ok, mesaj = prova.testleri_kos(
        kosucu=lambda *a, **k: SahteKosu(
            2, stdout="", stderr="ImportError: sohbet yok\n"))
    assert not ok
    assert "ImportError: sohbet yok" in mesaj


# --- Orkestrator -----------------------------------------------------------

def hep_iyi(ortam=None):
    """Her kontrolun 'gecti' dondugu varsayilan takim."""
    return dict(
        dugum=lambda: (True, "dugum ok"),
        testler=lambda: (True, "testler ok"),
        sesler=lambda: (True, "sesler ok"),
        ortam={"ANTHROPIC_API_KEY": "sk", "ELEVENLABS_API_KEY": "el",
               "SOHBET_MODEL": "claude-haiku-4-5"} if ortam is None else ortam,
        yaz=lambda *a: None,
    )


def test_hepsi_gecince_devam():
    karar = prova.kontrolleri_kos(sor=lambda soru: "e", **hep_iyi())
    assert karar.devam
    assert not karar.mik_dususu


def test_dugum_yok_evet_denirse_mik_dususu():
    ayarlar = hep_iyi()
    ayarlar["dugum"] = lambda: (False, "dugum yok")
    sorulan = []

    def sor(soru):
        sorulan.append(soru)
        return "E"

    karar = prova.kontrolleri_kos(sor=sor, **ayarlar)
    assert karar.devam
    assert karar.mik_dususu
    assert any("mikrofon" in s.lower() for s in sorulan)


def test_dugum_yok_hayir_denirse_durur():
    ayarlar = hep_iyi()
    ayarlar["dugum"] = lambda: (False, "dugum yok")
    karar = prova.kontrolleri_kos(sor=lambda soru: "h", **ayarlar)
    assert not karar.devam


def test_anthropic_yoksa_durur():
    ayarlar = hep_iyi(ortam={"ELEVENLABS_API_KEY": "el"})
    karar = prova.kontrolleri_kos(sor=lambda soru: "e", **ayarlar)
    assert not karar.devam


def test_elevenlabs_yoksa_uyari_ama_devam():
    ayarlar = hep_iyi(ortam={"ANTHROPIC_API_KEY": "sk",
                             "SOHBET_MODEL": "claude-haiku-4-5"})
    satirlar = []
    ayarlar["yaz"] = lambda *a: satirlar.append(" ".join(str(p) for p in a))
    karar = prova.kontrolleri_kos(sor=lambda soru: "e", **ayarlar)
    assert karar.devam
    assert any("ELEVENLABS_API_KEY" in s for s in satirlar)


def test_testler_kalirsa_sorulur_dur_denirse_durur():
    ayarlar = hep_iyi()
    ayarlar["testler"] = lambda: (False, "1 failed")
    karar = prova.kontrolleri_kos(sor=lambda soru: "h", **ayarlar)
    assert not karar.devam


def test_testler_kalirsa_devam_denirse_surer():
    ayarlar = hep_iyi()
    ayarlar["testler"] = lambda: (False, "1 failed")
    karar = prova.kontrolleri_kos(sor=lambda soru: "evet", **ayarlar)
    assert karar.devam


# --- Komut kurulumu ve surec yonetimi --------------------------------------

def test_komutlar_normalde_ag_kaynagi():
    karar = prova.Karar()
    komutlar = dict(prova.komutlari_kur(karar))
    assert list(komutlar) == ["dinleyici"]
    d = komutlar["dinleyici"]
    assert d[1:3] == ["-m", "ses.dinleyici"]
    assert "--kaynak" in d and d[d.index("--kaynak") + 1] == "ag"
    assert "--sohbet" in d


def test_komutlar_mik_dususunde_ag_bayragi_yok():
    karar = prova.Karar()
    karar.mik_dususu = True
    d = dict(prova.komutlari_kur(karar))["dinleyici"]
    assert "--kaynak" not in d
    assert "--sohbet" in d


class SahteSurec:
    """Popen taklidi: stdout birkac satir verip biter; poll() hep 0 doner
    (surec cikmis sayilir), boylece gozcu dongu ilk turda 'beklenmedik
    kapanis' gorur ve fonksiyon sonsuz donguye girmeden doner."""

    def __init__(self, satirlar=("merhaba\n",)):
        import io
        self.stdout = io.StringIO("".join(satirlar))
        self.sinyaller = []
        self.returncode = 0

    def poll(self):
        return 0

    def send_signal(self, s):
        self.sinyaller.append(s)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.sinyaller.append("KILL")


def test_surecler_etiketli_loglanir_ve_kapatilir():
    surecler = []

    def baslatici(argv, **k):
        s = SahteSurec(satirlar=("bir\n", "iki\n"))
        surecler.append(s)
        return s

    satirlar = []

    def yaz(*p):
        satirlar.append(" ".join(str(x) for x in p))

    prova.surecleri_calistir(
        [("sunucu", ["x"]), ("dinleyici", ["y"])],
        baslatici=baslatici, yaz=yaz, bekle_sn=0)
    cikti = "\n".join(satirlar)
    # Log thread'leri kapanista join edildigi icin satirlar donusten once
    # yazilmis olmali — yaris yok.
    assert "[sunucu] bir" in cikti
    assert "[dinleyici] iki" in cikti
    assert "kapandi" in cikti
    assert len(surecler) == 2


def test_alt_surecler_tamponsuz_baslatilir():
    """Boru ucundaki Python varsayilan olarak blok tamponlar; PYTHONUNBUFFERED
    verilmezse loglar prova bitene kadar ekrana dusmez."""
    cagrilar = []

    def baslatici(argv, **k):
        cagrilar.append(k)
        return SahteSurec()

    prova.surecleri_calistir(
        [("sunucu", ["x"])], baslatici=baslatici, yaz=lambda *p: None,
        bekle_sn=0)

    assert cagrilar
    k = cagrilar[0]
    assert k["env"]["PYTHONUNBUFFERED"] == "1"
    assert k["env"].get("PATH") == os.environ.get("PATH")  # ortam korunmus
    assert k["cwd"] == str(prova.YAZILIM)
    assert k["stderr"] == subprocess.STDOUT
    assert k["stdout"] == subprocess.PIPE


class AyaktaSurec(SahteSurec):
    """poll() None doner — surec hala yasiyor sayilir, boylece _kapat
    gercekten SIGINT gondermek zorunda kalir."""

    def poll(self):
        return None


def test_ikinci_surec_baslamazsa_ilki_yetim_kalmaz():
    """Ikinci surec baslatilamazsa (ornegin FileNotFoundError) ilki
    sinyalsiz arkada kalmamali; istisna da yutulmamali."""
    import signal

    ilk = AyaktaSurec()

    def baslatici(argv, **k):
        if argv == ["y"]:
            raise FileNotFoundError("dinleyici yok")
        return ilk

    satirlar = []

    def yaz(*p):
        satirlar.append(" ".join(str(x) for x in p))

    with pytest.raises(FileNotFoundError):
        prova.surecleri_calistir(
            [("sunucu", ["x"]), ("dinleyici", ["y"])],
            baslatici=baslatici, yaz=yaz, bekle_sn=0)

    assert signal.SIGINT in ilk.sinyaller
    assert any("kapandi" in s for s in satirlar)


class InatciSurec(AyaktaSurec):
    """Ilk wait(timeout=...) cagrisinda TimeoutExpired atar — nazik kapanisi
    reddeden surec taklidi; kill() sonrasi wait() normal doner."""

    def __init__(self, satirlar=("merhaba\n",)):
        super().__init__(satirlar=satirlar)
        self.zaman_asti = False

    def wait(self, timeout=None):
        if timeout is not None and not self.zaman_asti:
            self.zaman_asti = True
            raise subprocess.TimeoutExpired(cmd="x", timeout=timeout)
        return 0


def test_kapanmayan_surec_oldurulur():
    inatci = InatciSurec()
    satirlar = []

    def yaz(*p):
        satirlar.append(" ".join(str(x) for x in p))

    prova._kapat([("sunucu", inatci)], [], yaz)

    assert "KILL" in inatci.sinyaller
    assert any("olduruluyor" in s for s in satirlar)


# --- Claude girisi: anahtar YA DA `ant auth login` profili ------------------

def test_claude_girisi_anahtarla_gecer():
    ok, mesaj = prova.claude_giris_kontrol({"ANTHROPIC_API_KEY": "sk-x"})
    assert ok and "ANTHROPIC_API_KEY" in mesaj


def test_claude_girisi_ant_profiliyle_gecer(tmp_path):
    klasor = tmp_path / ".config" / "anthropic" / "credentials"
    klasor.mkdir(parents=True)
    (klasor / "default.json").write_text("{}")
    ok, mesaj = prova.claude_giris_kontrol({"HOME": str(tmp_path)})
    assert ok and "ant" in mesaj


def test_claude_girisi_hicbiri_yoksa_kalir(tmp_path):
    ok, mesaj = prova.claude_giris_kontrol({"HOME": str(tmp_path)})
    assert not ok
    assert "ant auth login" in mesaj and "ANTHROPIC_API_KEY" in mesaj
    assert prova.claude_giris_kontrol({})[0] is False


def test_kontroller_ant_profiliyle_devam_eder(tmp_path):
    klasor = tmp_path / ".config" / "anthropic" / "credentials"
    klasor.mkdir(parents=True)
    (klasor / "default.json").write_text("{}")
    karar = prova.kontrolleri_kos(sor=lambda soru: "e", **hep_iyi(
        ortam={"HOME": str(tmp_path), "ELEVENLABS_API_KEY": "el"}))
    assert karar.devam
