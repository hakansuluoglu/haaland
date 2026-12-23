"""Kapanma zamanlayicisi ("N dakika sonra kapat") — cihazdan bagimsiz.

Saat sahte (duvar saati elle ilerler), cihaz sahte: kapat / durum_oku
cagrilari kaydedilir. Dosya gecici klasorde."""
import json

import pytest

from ev import kapanma


class Saat:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Cihaz:
    """kapat(kimlik) ve durum_oku(kimlik) yerine gecer."""

    def __init__(self, acik=True):
        self.acik = {"klima": acik, "tv": acik}
        self.kapatilan, self.okunan = [], []
        self.kapat_hatasi = None
        self.okuma_hatasi = False

    def kapat(self, kimlik):
        if self.kapat_hatasi:
            raise self.kapat_hatasi
        self.kapatilan.append(kimlik)
        self.acik[kimlik] = False

    def durum_oku(self, kimlik):
        self.okunan.append(kimlik)
        if self.okuma_hatasi:
            return None
        return {"acik": self.acik[kimlik]}


def _kur(tmp_path=None, saat=None):
    dosya = tmp_path / "kapanma.json" if tmp_path is not None else None
    return kapanma.Kapanma(dosya=dosya, saat=saat or Saat(),
                           gunluk=lambda satir: None)


def _tik(k, cihaz, izin=None):
    k.tik(cihaz.kapat, cihaz.durum_oku, izin=izin)


# --- kurma / iptal / ozet ---

def test_kur_ozet_kalan_sure():
    saat = Saat()
    k = _kur(saat=saat)
    ozet = k.kur("klima", 30)
    assert ozet == {"sure_dk": 30, "kalan_sn": 1800}
    saat.t += 600
    assert k.ozet("klima")["kalan_sn"] == 1200
    assert k.ozet("tv") is None


def test_kur_yaniti_saatin_ilerlemesine_bagli_degil():
    """kur()'un yaniti kurulan sureyi verir: istek ile yanit arasinda saat
    ilerlese de (yuk altinda) 1799 degil 1800. Iki sunucunun yanitini
    karsilastiran erisim testi (test_sunucu_erisim_yollar) bu yuzden
    yuk altinda arada bir duserdi."""
    class Ilerleyen:
        t = 1000.0

        def __call__(self):
            self.t += 0.7          # her okumada 0,7 sn: yogun makine
            return self.t
    k = _kur(saat=Ilerleyen())
    assert k.kur("klima", 30) == {"sure_dk": 30, "kalan_sn": 1800}


@pytest.mark.parametrize("bozuk", [0, -5, 721, 2.5, "30", None, True, [30]])
def test_anlamsiz_sure_reddedilir(bozuk):
    k = _kur()
    with pytest.raises(ValueError):
        k.kur("klima", bozuk)
    assert k.ozet("klima") is None


def test_yeniden_kurmak_eskisini_degistirir():
    saat = Saat()
    k = _kur(saat=saat)
    k.kur("klima", 240)
    k.kur("klima", 60)
    assert k.ozet("klima") == {"sure_dk": 60, "kalan_sn": 3600}


def test_iptal():
    k = _kur()
    k.kur("klima", 30)
    assert k.iptal("klima") is True
    assert k.ozet("klima") is None
    assert k.iptal("klima") is False


# --- dosya: servis yeniden baslasa da surer ---

def test_yeniden_baslatmada_surer(tmp_path):
    saat = Saat()
    _kur(tmp_path, saat).kur("klima", 120)
    yeni = _kur(tmp_path, saat)
    assert yeni.ozet("klima")["sure_dk"] == 120
    yeni.iptal("klima")
    assert _kur(tmp_path, saat).ozet("klima") is None


def test_dosya_yoksa_ya_da_bozuksa_bos_baslar(tmp_path):
    assert _kur(tmp_path).ozet("klima") is None
    (tmp_path / "kapanma.json").write_text("{bozuk", encoding="utf-8")
    assert _kur(tmp_path).ozet("klima") is None
    (tmp_path / "kapanma.json").write_text(json.dumps({"kapanmalar": {
        "klima": {"bitis": "yarin"}, "tv": {"bitis": 1_800_000_600.0,
                                           "sure_dk": 10,
                                           "kuruldu": 1_800_000_000.0}}}),
        encoding="utf-8")
    k = _kur(tmp_path)
    assert k.ozet("klima") is None and k.ozet("tv")["sure_dk"] == 10


def test_kayit_yokken_diske_dokunmaz(tmp_path):
    k = _kur(tmp_path)
    k.iptal("klima")
    assert not (tmp_path / "kapanma.json").exists()


def test_klasor_yoksa_kurar(tmp_path):
    k = kapanma.Kapanma(dosya=tmp_path / "yok" / "kapanma.json",
                        saat=Saat(), gunluk=lambda s: None)
    k.kur("klima", 30)
    assert (tmp_path / "yok" / "kapanma.json").exists()


def test_dosya_yazilamazsa_bellekte_calisir(tmp_path):
    engel = tmp_path / "dosya"
    engel.write_text("klasor degil")
    k = kapanma.Kapanma(dosya=engel / "kapanma.json", saat=Saat(),
                        gunluk=lambda s: None)
    assert k.kur("klima", 30)["sure_dk"] == 30
    assert k.ozet("klima") is not None


# --- vakit gelince ---

def test_vakti_gelmeden_kapatmaz_gelince_kapatir():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 30)
    saat.t += 1799
    _tik(k, cihaz)
    assert cihaz.kapatilan == []
    saat.t += 1
    _tik(k, cihaz)
    assert cihaz.kapatilan == ["klima"]
    assert k.ozet("klima") is None
    _tik(k, cihaz)
    assert cihaz.kapatilan == ["klima"]          # bir kez


def test_vakit_gelince_zaten_kapaliysa_komut_gitmez():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 30)
    cihaz.acik["klima"] = False
    saat.t += 1800
    _tik(k, cihaz)
    assert cihaz.kapatilan == [] and k.ozet("klima") is None


def test_durum_okunamazsa_yine_kapatir():
    saat, cihaz = Saat(), Cihaz()
    cihaz.okuma_hatasi = True
    k = _kur(saat=saat)
    k.kur("klima", 30)
    saat.t += 1800
    _tik(k, cihaz)
    assert cihaz.kapatilan == ["klima"]


def test_kapatma_hatasi_sonra_yeniden_dener():
    saat, cihaz = Saat(), Cihaz()
    cihaz.kapat_hatasi = OSError("cevap yok")
    k = _kur(saat=saat)
    k.kur("klima", 30)
    saat.t += 1800
    _tik(k, cihaz)
    assert k.ozet("klima") is not None           # kaybolmadi
    cihaz.kapat_hatasi = None
    _tik(k, cihaz)                               # hemen degil
    assert cihaz.kapatilan == []
    saat.t += kapanma.YENIDEN_DENEME_SN
    _tik(k, cihaz)
    assert cihaz.kapatilan == ["klima"]


def test_ev_aginda_degilken_bekler():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 30)
    saat.t += 1800
    _tik(k, cihaz, izin=lambda kimlik: False)
    assert cihaz.kapatilan == [] and cihaz.okunan == []
    _tik(k, cihaz, izin=lambda kimlik: True)
    assert cihaz.kapatilan == ["klima"]


def test_cok_gec_kalan_kapanma_atilir(tmp_path):
    # Servis saatlerce kapali kaldi: sabah klimayi kapatmak surpriz olur.
    saat, cihaz = Saat(), Cihaz()
    _kur(tmp_path, saat).kur("klima", 30)
    saat.t += 1800 + kapanma.GEC_KALMA_SN + 1
    k = _kur(tmp_path, saat)
    _tik(k, cihaz)
    assert cihaz.kapatilan == [] and k.ozet("klima") is None


def test_biraz_gec_kalan_kapanma_calisir(tmp_path):
    saat, cihaz = Saat(), Cihaz()
    _kur(tmp_path, saat).kur("klima", 30)
    saat.t += 1800 + 120                         # servis 2 dk kapaliydi
    k = _kur(tmp_path, saat)
    _tik(k, cihaz)
    assert cihaz.kapatilan == ["klima"]


# --- baska yoldan kapatilinca kendiliginden iptal ---

def test_kapali_gozlemi_iptal_eder():
    saat = Saat()
    k = _kur(saat=saat)
    k.kur("klima", 60)
    saat.t += kapanma.GOZLEM_ESIGI_SN
    k.gozlem("klima", {"acik": False})
    assert k.ozet("klima") is None


def test_kurulur_kurulmaz_gelen_eski_kapali_okumasi_iptal_etmez():
    # "Bu modda ac" + hemen zamanlayici: cihaz birkac saniye eski (kapali)
    # durumu bildirir; zamanlayici kendini silmemeli.
    saat = Saat()
    k = _kur(saat=saat)
    k.kur("klima", 60)
    saat.t += 3
    k.gozlem("klima", {"acik": False})
    assert k.ozet("klima") is not None


@pytest.mark.parametrize("durum", [{"acik": True}, {}, None, {"acik": None}])
def test_acik_ya_da_belirsiz_gozlem_dokunmaz(durum):
    saat = Saat()
    k = _kur(saat=saat)
    k.kur("klima", 60)
    saat.t += 600
    k.gozlem("klima", durum)
    assert k.ozet("klima") is not None


def test_tik_arada_durumu_yoklar_kumandayla_kapatilani_bulur():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 240)
    _tik(k, cihaz)
    assert cihaz.okunan == []                    # yeni kuruldu: sormaz
    saat.t += kapanma.YOKLAMA_SN
    cihaz.acik["klima"] = False                  # kumandayla kapatildi
    _tik(k, cihaz)
    assert cihaz.okunan == ["klima"] and k.ozet("klima") is None
    assert cihaz.kapatilan == []


def test_tik_yoklamasi_seyrek():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 240)
    for _ in range(10):
        saat.t += 5
        _tik(k, cihaz)
    assert len(cihaz.okunan) == 0
    saat.t += kapanma.YOKLAMA_SN
    _tik(k, cihaz)
    _tik(k, cihaz)
    assert len(cihaz.okunan) == 1


def test_her_cihaz_kendi_zamanlayicisi():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 30)
    k.kur("tv", 60)
    saat.t += 1800
    _tik(k, cihaz)
    assert cihaz.kapatilan == ["klima"] and k.ozet("tv") is not None


def test_patlayan_okuma_donguyu_oldurmez():
    saat = Saat()
    k = _kur(saat=saat)
    k.kur("klima", 30)
    k.kur("tv", 30)
    saat.t += 1800
    kapatilan = []

    def oku(kimlik):
        raise RuntimeError("bozuk")

    def kapat(kimlik):
        if kimlik == "klima":
            raise RuntimeError("bozuk")
        kapatilan.append(kimlik)

    k.tik(kapat, oku)
    assert kapatilan == ["tv"]


def test_durum_dosyasi_zamanlayici_ile_ayni_klasor(tmp_path):
    yol = kapanma.durum_dosyasi({"HAALAND_DURUM_DIZINI": str(tmp_path)})
    assert yol == tmp_path / "kapanma.json"
    yol = kapanma.durum_dosyasi({"XDG_STATE_HOME": str(tmp_path)})
    assert yol == tmp_path / "haaland" / "kapanma.json"


def test_dongu_baslar_ve_durur():
    saat, cihaz = Saat(), Cihaz()
    k = _kur(saat=saat)
    k.kur("klima", 1)
    saat.t += 60
    dongu = kapanma.baslat(k, cihaz.kapat, cihaz.durum_oku, tik_sn=0.01)
    try:
        import time
        bitis = time.monotonic() + 2
        while not cihaz.kapatilan and time.monotonic() < bitis:
            time.sleep(0.01)
    finally:
        dongu.durdur()
    assert cihaz.kapatilan == ["klima"]
