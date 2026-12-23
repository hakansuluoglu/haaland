"""Sureli tur kaydi (ses/tur_kayit.py): yalniz uyanma -> tur kapanisi arasi,
yalniz bitis zamani verilmisse, sinirlar icinde. Gercek ses dugumu yok:
ag is parcaciginin cagrilari (uyandi / paket) elle yapilir."""
import datetime
import json
import os
import stat
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import ses_secimi, stt as stt_modulu, tur_kayit  # noqa: E402

SIMDI = 1_800_000_000.0     # 2027-01-15T08:00:00Z


def _iso(saniye_sonra, tz=datetime.timezone.utc):
    return datetime.datetime.fromtimestamp(SIMDI + saniye_sonra, tz).isoformat()


def _ortam(tmp_path, **ek):
    ortam = {"SES_TUR_KAYIT": "1", "SES_TUR_KAYIT_BITIS": _iso(3600),
             "SES_TUR_KAYIT_KLASOR": str(tmp_path / "kayit")}
    ortam.update(ek)
    return ortam


class _Saat:
    def __init__(self, t=SIMDI):
        self.t = t

    def __call__(self):
        return self.t


def _kayit(tmp_path, saat=None, kisma=None, **ek):
    saat = saat or _Saat()
    ayar = tur_kayit.ayar_oku(_ortam(tmp_path, **ek), simdi=saat())
    assert ayar.acik, ayar.neden
    return tur_kayit.TurKaydi(ayar, kisma_durumu=kisma, saat=saat,
                              arka_planda=False), saat


def _paketler(kayit, adet, k0=0.2, k1=0.05, boy=512, ek=True):
    for _ in range(adet):
        kayit.paket(np.full(boy, k0, dtype=np.float32),
                    np.full(boy, k1, dtype=np.float32) if ek else None)


def _ozet(**ek):
    ozet = {"sonuc": "beyne gitti", "yol": "sohbet",
            "seviyeler": [0.0, 0.2, 0.2, 0.0], "arka_plan": None, "tepe": 0.2,
            "kesildi": False,
            "esikler": {"cihaz_esik": 0.02, "cihaz_oran": 0.2}}
    ozet.update(ek)
    return ozet


def _bir_tur(kayit, tur="uyanma", stt=("ışığı aç",), ozet=None):
    kayit.uyandi()                       # ag is parcacigi: dugum uyandi
    _paketler(kayit, 4)                  # dinleyici turu acmadan gelen ses
    kayit.tur_basladi(tur)
    _paketler(kayit, 20)
    kayit.konusma_basladi(1)
    kayit.konusma_bitti(5)
    for metin in stt:
        kayit.stt(np.full(8000, 0.1, dtype=np.float32), metin, None)
    kayit.tur_kapandi(ozet or _ozet())


def _dosyalar(klasor):
    return sorted(p.name for p in Path(klasor).iterdir())


# --- ayar: uc kosul birden ---------------------------------------------------

def test_ayar_istenmediyse_kapali():
    ayar = tur_kayit.ayar_oku({}, simdi=SIMDI)
    assert not ayar.acik
    assert tur_kayit.acilis_satiri(ayar) == "tur kaydi: kapali"


@pytest.mark.parametrize("bitis, neden", [
    (None, "SES_TUR_KAYIT_BITIS yok"),
    ("yarin aksam", "okunamadi"),
    (_iso(-1), "gecmiste"),
    (_iso(40 * 86400), "31 gunden"),
])
def test_ayar_bitis_zorunlu_gecerli_ve_gelecekte(tmp_path, bitis, neden):
    ortam = _ortam(tmp_path)
    if bitis is None:
        del ortam["SES_TUR_KAYIT_BITIS"]
    else:
        ortam["SES_TUR_KAYIT_BITIS"] = bitis
    ayar = tur_kayit.ayar_oku(ortam, simdi=SIMDI)
    assert not ayar.acik and neden in ayar.neden
    assert tur_kayit.acilis_satiri(ayar).startswith("tur kaydi: kapali (")


def test_ayar_acik_satiri_ve_varsayilan_sinirlar(tmp_path):
    ayar = tur_kayit.ayar_oku(_ortam(tmp_path), simdi=SIMDI)
    assert ayar.acik and ayar.en_cok_tur == 200
    assert ayar.en_cok_bayt == 300 * 1024 * 1024
    satir = tur_kayit.acilis_satiri(ayar)
    assert satir.startswith("tur kaydi: ACIK (bitis ")
    assert "klasor %s" % (tmp_path / "kayit") in satir
    assert satir.endswith("en cok 200 tur)")


def test_ayar_saat_dilimsiz_bitis_yerel_saattir(tmp_path, monkeypatch):
    yerel = datetime.datetime.fromtimestamp(SIMDI + 7200)   # yerel, tz'siz
    ortam = _ortam(tmp_path, SES_TUR_KAYIT_BITIS=yerel.strftime(
        "%Y-%m-%dT%H:%M:%S"))
    ayar = tur_kayit.ayar_oku(ortam, simdi=SIMDI)
    assert ayar.acik and abs(ayar.bitis - (SIMDI + 7200)) < 1


def test_ayar_sinirlar_ortamdan_bozuksa_varsayilan(tmp_path):
    ayar = tur_kayit.ayar_oku(_ortam(
        tmp_path, SES_TUR_KAYIT_EN_COK="5", SES_TUR_KAYIT_EN_COK_MB="2"),
        simdi=SIMDI)
    assert ayar.en_cok_tur == 5 and ayar.en_cok_bayt == 2 * 1024 * 1024
    ayar = tur_kayit.ayar_oku(_ortam(
        tmp_path, SES_TUR_KAYIT_EN_COK="cok", SES_TUR_KAYIT_EN_COK_MB="-1"),
        simdi=SIMDI)
    assert ayar.en_cok_tur == 200 and ayar.en_cok_bayt == 300 * 1024 * 1024


def test_varsayilan_klasor_durum_dizininde():
    ortam = {"XDG_STATE_HOME": "/var/lib/haaland/.local/state"}
    assert tur_kayit.klasor_varsayilan(ortam) == (
        ses_secimi.durum_dizini(ortam) / "tur-kayit")


# --- pencere: yalniz uyanma -> tur kapanisi ----------------------------------

def test_tur_uc_dosya_yazar_stereo_sol_kanal0_sag_kanal1(tmp_path):
    kayit, _ = _kayit(tmp_path)
    _bir_tur(kayit)
    klasor = tmp_path / "kayit"
    adlar = _dosyalar(klasor)
    assert len(adlar) == 3
    taban = [a for a in adlar if a.endswith(".json")][0][:-len(".json")]
    assert set(adlar) == {taban + ".json", taban + "-stt.wav",
                          taban + "-tur.wav"}
    assert taban == "20270115T080000.000Z"          # UTC zaman damgasi
    with wave.open(str(klasor / (taban + "-tur.wav"))) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == \
            (2, 2, 16000)
        veri = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    sol, sag = veri[0::2], veri[1::2]
    assert len(sol) == 24 * 512              # uyanmadan itibaren (on ses dahil)
    assert abs(int(sol[0]) - int(0.2 * 32767)) <= 1
    assert abs(int(sag[0]) - int(0.05 * 32767)) <= 1


def test_stt_dosyasi_stt_ye_giden_baytlarin_aynisi(tmp_path):
    kayit, _ = _kayit(tmp_path)
    ses = np.linspace(-0.5, 0.5, 8000, dtype=np.float32)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    kayit.stt(ses, "ışığı aç", None)
    kayit.tur_kapandi(_ozet())
    stt_dosyasi = [p for p in (tmp_path / "kayit").iterdir()
                   if p.name.endswith("-stt.wav")][0]
    assert stt_dosyasi.read_bytes() == stt_modulu.wav_bytes(ses, 16000)


def test_json_tur_bilgilerini_tasir(tmp_path):
    kisma = {"acik": True, "etkin": True,
             "cihazlar": [{"cihaz": "soundbar", "once": 25, "sonra": 9}],
             "birakilan": []}
    kayit, _ = _kayit(tmp_path, kisma=lambda: kisma)
    arka_plan = {"taban": 0.01, "baslangic_esigi": 0.02, "devam_esigi": 0.04,
                 "uyarlama": True}
    _bir_tur(kayit, tur="devam", stt=("Nothing.", "ışığı aç"),
             ozet=_ozet(arka_plan=arka_plan))
    j = json.loads(next((tmp_path / "kayit").glob("*.json")).read_text())
    assert j["zaman_utc"] == "2027-01-15T08:00:00.000Z"
    assert j["tur"] == "devam"
    assert j["sonuc"] == "beyne gitti" and j["yol"] == "sohbet"
    assert j["dokum"] == "ışığı aç"
    assert [s["metin"] for s in j["stt"]] == ["Nothing.", "ışığı aç"]
    assert j["stt"][0]["dosya"].endswith("-stt.wav")
    assert j["stt"][1]["dosya"].endswith("-stt-2.wav")
    assert j["ses"]["kanal1"] is True and j["ses"]["kanallar"] == 2
    assert len(j["seviyeler_kanal0"]) == 4         # 24 x 512 -> 4000'lik bloklar
    assert j["seviyeler_kanal0"][0] == pytest.approx(0.2, abs=1e-3)
    assert j["seviyeler_kanal1"][0] == pytest.approx(0.05, abs=1e-3)
    assert j["dinleyici"]["seviyeler"] == [0.0, 0.2, 0.2, 0.0]
    assert j["dinleyici"]["konusma"] == [{"bas": 1, "son": 5}]
    assert j["dinleyici"]["arka_plan"] == arka_plan
    assert j["dinleyici"]["esikler"] == {"cihaz_esik": 0.02,
                                         "cihaz_oran": 0.2}
    assert j["kisma"] == kisma


def test_kanal1_gelmezse_mono_ve_jsonda_belirtilir(tmp_path):
    kayit, _ = _kayit(tmp_path)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    _paketler(kayit, 10, ek=False)
    kayit.tur_kapandi(_ozet(sonuc="soz yok", yol=None))
    klasor = tmp_path / "kayit"
    with wave.open(str(next(klasor.glob("*-tur.wav")))) as w:
        assert w.getnchannels() == 1
    j = json.loads(next(klasor.glob("*.json")).read_text())
    assert j["ses"]["kanal1"] is False and j["seviyeler_kanal1"] is None
    assert j["stt"] == [] and j["sonuc"] == "soz yok"
    assert not list(klasor.glob("*-stt.wav"))      # STT cagrilmadi


def test_kanallarin_paket_boylari_farkliysa_kisa_olana_kirpilir(tmp_path):
    kayit, _ = _kayit(tmp_path)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    kayit.paket(np.full(600, 0.1, dtype=np.float32),
                np.full(400, 0.1, dtype=np.float32))
    kayit.paket(np.full(400, 0.1, dtype=np.float32),
                np.full(500, 0.1, dtype=np.float32))
    kayit.tur_kapandi(_ozet())
    with wave.open(str(next((tmp_path / "kayit").glob("*-tur.wav")))) as w:
        assert w.getnframes() == 900


def test_uyanma_disinda_gelen_ses_yazilmaz(tmp_path):
    kayit, _ = _kayit(tmp_path)
    _paketler(kayit, 50)                 # uyanma yok (muzik modu, bosta)
    kayit.tur_basladi("uyanma")          # ag tarafinda uyanma gorulmedi
    kayit.tur_kapandi(_ozet())
    klasor = tmp_path / "kayit"
    assert not list(klasor.glob("*-tur.wav"))
    _paketler(kayit, 50)                 # tur kapandiktan sonra gelen
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    _paketler(kayit, 2)
    kayit.tur_kapandi(_ozet())
    with wave.open(str(sorted(klasor.glob("*-tur.wav"))[-1])) as w:
        assert w.getnframes() == 2 * 512


def test_muzik_modundaki_onaysiz_uyanma_diske_gitmez(tmp_path):
    kayit, _ = _kayit(tmp_path)
    kayit.uyandi()                       # muzik modu: dinleyici turu acmaz
    _paketler(kayit, 200)
    assert not (tmp_path / "kayit").exists()


def test_tur_ust_suresi_asilinca_kesilir(tmp_path):
    kayit, _ = _kayit(tmp_path)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    _paketler(kayit, 1000)               # 32 sn
    kayit.tur_kapandi(_ozet())
    klasor = tmp_path / "kayit"
    with wave.open(str(next(klasor.glob("*-tur.wav")))) as w:
        assert w.getnframes() <= tur_kayit.TUR_UST_SN * 16000 + 512
    j = json.loads(next(klasor.glob("*.json")).read_text())
    assert j["ses"]["ust_sinira_takildi"] is True


def test_yeni_uyanma_onceki_turun_kapanisindan_once_gelirse_karismaz(tmp_path):
    # Soz kesme: dugum turu kesti ve hemen yeniden uyandi; ag is parcacigi
    # yeni turu, dinleyici eski turu kapatmadan baslatir.
    kayit, saat = _kayit(tmp_path)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    _paketler(kayit, 3)
    kayit.uyandi()                       # yeni tur (ag)
    _paketler(kayit, 5, k0=0.4)
    kayit.tur_kapandi(_ozet(kesildi=True))   # eski tur (dinleyici)
    saat.t += 1
    kayit.tur_basladi("uyanma")
    _paketler(kayit, 2, k0=0.4)
    kayit.tur_kapandi(_ozet())
    wavlar = sorted((tmp_path / "kayit").glob("*-tur.wav"))
    assert len(wavlar) == 1              # eski turun sesi yeni turla ezildi
    with wave.open(str(wavlar[0])) as w:
        assert w.getnframes() == 7 * 512   # yeni turun sesi eksiksiz
    assert len(list((tmp_path / "kayit").glob("*.json"))) == 2


def test_klasor_0700_dosyalar_0600(tmp_path):
    kayit, _ = _kayit(tmp_path)
    _bir_tur(kayit)
    klasor = tmp_path / "kayit"
    assert stat.S_IMODE(klasor.stat().st_mode) == 0o700
    for p in klasor.iterdir():
        assert stat.S_IMODE(p.stat().st_mode) == 0o600, p.name


# --- kendiliginden biter -----------------------------------------------------

def test_bitis_gelince_durur_tek_satir(tmp_path, capsys):
    kayit, saat = _kayit(tmp_path)
    _bir_tur(kayit)
    saat.t += 3601
    kayit.tik()
    kayit.tik()
    _bir_tur(kayit)
    assert len(list((tmp_path / "kayit").glob("*.json"))) == 1
    cikti = capsys.readouterr().out
    assert cikti.count("tur kaydi: durdu") == 1
    assert "bitis" in cikti


def test_tur_ortasinda_bitis_gecerse_o_tur_yazilmaz(tmp_path):
    kayit, saat = _kayit(tmp_path)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    _paketler(kayit, 5)
    saat.t += 3601
    kayit.tur_kapandi(_ozet())
    assert not (tmp_path / "kayit").exists()


def test_tur_siniri_dolunca_durur(tmp_path, capsys):
    kayit, saat = _kayit(tmp_path, SES_TUR_KAYIT_EN_COK="2")
    for _ in range(4):
        _bir_tur(kayit)
        saat.t += 1
    assert len(list((tmp_path / "kayit").glob("*.json"))) == 2
    assert capsys.readouterr().out.count("tur kaydi: durdu") == 1


def test_boyut_siniri_dolunca_durur(tmp_path, capsys):
    kayit, saat = _kayit(tmp_path, SES_TUR_KAYIT_EN_COK_MB="1")
    for _ in range(20):                  # tur basina ~200 KB
        _bir_tur(kayit)
        saat.t += 1
    toplam = sum(p.stat().st_size for p in (tmp_path / "kayit").iterdir())
    assert toplam <= 1024 * 1024
    assert capsys.readouterr().out.count("tur kaydi: durdu") == 1


def test_sinir_yeniden_baslatmada_sifirlanmaz(tmp_path, capsys):
    kayit, saat = _kayit(tmp_path, SES_TUR_KAYIT_EN_COK="2")
    _bir_tur(kayit)
    saat.t += 1
    _bir_tur(kayit)
    yeni, _ = _kayit(tmp_path, saat=_Saat(saat.t + 5),
                     SES_TUR_KAYIT_EN_COK="2")
    _bir_tur(yeni)
    assert len(list((tmp_path / "kayit").glob("*.json"))) == 2


def test_yazma_hatasi_sessizce_gecer(tmp_path, capsys):
    (tmp_path / "kayit").write_text("klasor degil")      # yazilamaz
    kayit, _ = _kayit(tmp_path)
    _bir_tur(kayit)                      # exception yok
    assert "tur kaydi yazilamadi" in capsys.readouterr().out


def test_arka_planda_yazar_ve_kapanista_bekler(tmp_path):
    ayar = tur_kayit.ayar_oku(_ortam(tmp_path), simdi=SIMDI)
    kayit = tur_kayit.TurKaydi(ayar, saat=_Saat())
    _bir_tur(kayit)
    kayit.kapat(5)
    assert len(list((tmp_path / "kayit").glob("*.json"))) == 1


# --- kur: yalniz ses dugumu kaynaginda ---------------------------------------

class _Dugum:
    def __init__(self):
        self.tur_kaydi = None


def test_kur_kapaliyken_kaynaga_dokunmaz(tmp_path, capsys):
    dugum = _Dugum()
    assert tur_kayit.kur(dugum, {}) is None
    assert dugum.tur_kaydi is None
    assert "tur kaydi: kapali" in capsys.readouterr().out


def test_kur_acikken_musluga_baglanir(tmp_path, capsys):
    dugum = _Dugum()
    kayit = tur_kayit.kur(dugum, _ortam(tmp_path))
    assert dugum.tur_kaydi is kayit is not None
    assert "tur kaydi: ACIK (bitis " in capsys.readouterr().out


def test_kur_mikrofon_kaynaginda_kapali(tmp_path, capsys):
    assert tur_kayit.kur(object(), _ortam(tmp_path)) is None
    assert "yalniz ses dugumu" in capsys.readouterr().out


# --- komut satiri: durum / sil -----------------------------------------------

def test_komut_durum_ve_sil(tmp_path, capsys, monkeypatch):
    kayit, saat = _kayit(tmp_path)
    for _ in range(3):
        _bir_tur(kayit)
        saat.t += 1
    for ad in ("SES_TUR_KAYIT", "SES_TUR_KAYIT_BITIS"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setenv("SES_TUR_KAYIT_KLASOR", str(tmp_path / "kayit"))
    assert tur_kayit.main(["durum"]) == 0
    cikti = capsys.readouterr().out
    assert "tur: 3" in cikti and str(tmp_path / "kayit") in cikti
    assert "MB" in cikti and "bitis" in cikti
    assert tur_kayit.main(["sil"]) == 0
    assert "9 dosya silindi" in capsys.readouterr().out
    assert list((tmp_path / "kayit").iterdir()) == []


def test_komut_klasor_secenegi_ve_bos_klasor(tmp_path, capsys):
    assert tur_kayit.main(["durum", "--klasor", str(tmp_path / "yok")]) == 0
    assert "tur: 0" in capsys.readouterr().out
    assert tur_kayit.main(["sil", "--klasor", str(tmp_path / "yok")]) == 0
    assert "0 dosya silindi" in capsys.readouterr().out


def test_komut_bilinmeyen_kullanim_hatasi(capsys):
    assert tur_kayit.main([]) == 2
    assert tur_kayit.main(["kaydet"]) == 2


def test_json_numpy_sayilarini_da_yazar(tmp_path):
    kayit, _ = _kayit(tmp_path)
    kayit.uyandi()
    kayit.tur_basladi("uyanma")
    kayit.tur_kapandi(_ozet(tepe=np.float32(0.25),
                            seviyeler=[np.float32(0.1)]))
    j = json.loads(next((tmp_path / "kayit").glob("*.json")).read_text())
    assert j["dinleyici"]["tepe"] == pytest.approx(0.25)
