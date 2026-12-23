"""Aktif mod ("film modu") ve sinirli otomatik dongusu (ev/mod.py).

Hepsi sahte saat + sahte cihazlarla kosar; durum dosyasi tmp_path'te.

Sorular: (1) bayrak kuruluyor / siliniyor / suresi dolunca kendiliginden
bitiyor mu, yeniden baslatmadan sag cikiyor mu; (2) mod HANGI yolla biterse
bitsin ayni bitis adimlari kosuyor, mod aktif DEGILKEN o cihaza hic
dokunulmuyor mu; (3) zamanlayici mod aktifken zamanli rutinleri atliyor,
`modda_da_kos` olani kosturuyor, mod bitince telafi ediyor mu; (4) sinirli
otomatik: temiz -> uyku, kirli -> ust kademe, arada kal; hicbir yolda ust
kademenin USTUNE yazmiyor, elle mudahalede / hatada cihazi birakiyor mu.
"""
import json
import os
import random
import stat

import pytest

from ev import mod, rutin, zamanlayici
from ev.tests.test_zamanlayici import ISTANBUL, TR, Saat

SA = 3600
T = "temizleyici"

FILM = {"baslik": "Film modu", "tetik": [], "mod_baslat": "film",
        "mod_bitis": {"eylemler": [{"cihaz": T, "eylem": "mod",
                                    "deger": "otomatik"}],
                      "kosul": {T: "aciksa"}},
        "surekli": [{"cihaz": T, "tur": "sinirli_otomatik"}],
        "kosul": {T: "aciksa"},
        "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 5},
                     {"cihaz": T, "eylem": "fan_hizi", "deger": 1}]}
BITTI = {"baslik": "Film bitti", "tetik": [], "mod_bitir": True,
         "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 60}]}
GECELER = {"baslik": "İyi geceler", "tetik": [], "mod_bitir": True,
           "eylemler": [{"cihaz": "iris", "eylem": "kapat"}]}
OYUN = {"baslik": "Oyun modu", "tetik": [], "mod_baslat": "oyun",
        "mod_en_cok_saat": 2,
        "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 30}]}
AKSAM = {"baslik": "Akşam ışığı", "tetik": [],
         "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
         "eylemler": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 60}]}
RUTINLER = {"film_modu": FILM, "film_bitti": BITTI, "iyi_geceler": GECELER,
            "oyun_modu": OYUN}


class Temizleyici:
    """miio surucusunun bu ise bakan yuzu: mod / fan_hizi (elle moda alir) /
    durum. Her okuma ve yazma sayilir."""

    def __init__(self):
        self.acik, self.mod, self.hiz, self.pm = True, "otomatik", 2, 20
        self.yazilanlar, self.okumalar = [], 0
        self.okuma_hatasi, self.yazma_hatasi = None, 0
        self.okurken = None             # okuma sirasinda cagrilir (yaris)

    def eylem(self, ad, deger=None):
        if ad == "durum":
            self.okumalar += 1
            if self.okuma_hatasi:
                raise self.okuma_hatasi
            sonuc = {"acik": self.acik, "mod": self.mod,
                     "fan_hizi": self.hiz, "hava_kalitesi": self.pm}
            if self.okurken:            # cevap yoldayken araya giren is
                self.okurken()
            return sonuc
        if self.yazma_hatasi:
            self.yazma_hatasi -= 1
            raise OSError("temizleyiciye ulasilamadi")
        self.yazilanlar.append((ad, deger))
        if ad == "mod":
            self.mod = deger
        elif ad == "fan_hizi":
            self.mod, self.hiz = "elle", deger
        else:
            raise KeyError(ad)


class Isik:
    def __init__(self):
        self.cagrilar = []

    def eylem(self, ad, deger=None):
        if ad == "durum":
            return {"acik": True}
        self.cagrilar.append((ad, deger))


class Dunya:
    """Bir ModTakibi + sunucu._rutin_calistir'in yaptigini yapan `calistir`
    (once mod kancasi, sonra adimlar, sonra sonuclarin birlesmesi)."""

    def __init__(self, tmp_path, saat, rutinler=None, **secenekler):
        self.saat = saat
        self.rutinler = dict(RUTINLER if rutinler is None else rutinler)
        self.t, self.iris = Temizleyici(), Isik()
        self.suruculer = {T: self.t, "iris": self.iris}
        self.kosular, self.satirlar = [], []
        self.dongu_yazdi = []           # yalniz dongunun yazma denemeleri
        self.dosya = tmp_path / "durum" / "mod.json"
        self.secenekler = secenekler
        self.m = self.yeni()

    def yeni(self):
        """Ayni dosyayla yeni bir takip (servis yeniden basladi)."""
        return mod.ModTakibi(
            lambda: self.rutinler, self.calistir, self.cihaz_eylem,
            durum_dosyasi=self.dosya, saat=lambda: self.saat.duvar,
            sayac=lambda: self.saat.tek, gunluk=self.satirlar.append,
            **self.secenekler)

    def cihaz_eylem(self, kimlik, ad, deger=None):
        if ad != "durum":
            self.dongu_yazdi.append((ad, deger))
        return self.suruculer[kimlik].eylem(ad, deger)

    def calistir(self, ad, r=None):
        r = self.rutinler[ad] if r is None else r
        on = self.m.rutin_kosuyor(ad, r)
        sonuclar = rutin.calistir(r, self.suruculer)
        self.kosular.append((ad, self.saat.yerel(),
                             [e["cihaz"] for e in r["eylemler"]]))
        adimlar = [{"cihaz": k, "ad": k.title(), "eylem": e["eylem"],
                    "deger": e.get("deger"), "tamam": iyi, "hata": hata}
                   for e, (k, iyi, hata) in zip(r["eylemler"], sonuclar)]
        return mod.birlestir(on, {
            "ozet": rutin.ozet(ad, sonuclar, {}, r.get("baslik")),
            "adimlar": adimlar})

    def tik(self, kez=1, ara=60):
        for sira in range(kez):
            if sira:
                self.saat.ilerle(ara)
            self.m.tik(self.rutinler)

    def film(self):
        """Film modu baslar; temizleyici acik -> elle / kademe 1."""
        sonuc = self.calistir("film_modu")
        self.t.yazilanlar.clear()
        return sonuc

    def kayit(self):
        return json.loads(self.dosya.read_text(encoding="utf-8"))

    def gunluk(self):
        return "\n".join(self.satirlar)


@pytest.fixture()
def d(tmp_path):
    return Dunya(tmp_path, Saat("2026-12-21 21:00"))


# --- bayrak: kur / sil / zaman asimi / yeniden baslatma ---

def test_baslangicta_mod_yok_diske_dokunulmaz(d):
    assert d.m.aktif() is None
    d.calistir("iyi_geceler")           # mod_bitir: aktif mod yokken
    assert not d.dosya.parent.exists()
    assert (d.t.okumalar, d.t.yazilanlar) == (0, [])   # temizleyiciye hic
    assert d.iris.cagrilar == [("kapat", None)]


def test_mod_baslatan_rutin_bayragi_kurar_ve_dosyaya_yazar(d):
    sonuc = d.calistir("film_modu")
    assert sonuc["ozet"] == "film modu — tamam"
    assert d.m.aktif() == "film"
    assert d.t.yazilanlar == [("fan_hizi", 1)]          # rutinin kendi adimi
    kayit = d.kayit()
    assert kayit["surum"] == 1
    assert kayit["mod"]["ad"] == "film" and kayit["mod"]["rutin"] == "film_modu"
    assert kayit["mod"]["basladi"] == d.saat.duvar
    assert kayit["mod"]["bitis"] == d.saat.duvar + 6 * SA
    assert stat.S_IMODE(os.stat(d.dosya).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(d.dosya.parent).st_mode) == 0o700
    assert d.m.ozet()["ad"] == "film"
    assert "film" in d.gunluk()


@pytest.mark.parametrize("bitiren", ["film_bitti", "iyi_geceler"])
def test_mod_bitiren_rutin_bayragi_siler_bitis_adimlarini_kosturur(d, bitiren):
    d.film()
    sonuc = d.calistir(bitiren)
    assert d.m.aktif() is None and not d.dosya.exists()
    assert d.t.yazilanlar == [("mod", "otomatik")]
    assert sonuc["ozet"].endswith("— tamam")
    # bitis adimi sonucta, rutinin kendi adimlarindan SONRA ve isaretli
    assert [(a["cihaz"], a.get("mod_bitis")) for a in sonuc["adimlar"]] == [
        ("iris", None), (T, True)]
    # ikinci kez: mod yok -> temizleyiciye dokunulmaz
    d.t.yazilanlar.clear()
    okuma = d.t.okumalar
    d.calistir(bitiren)
    assert d.t.yazilanlar == [] and d.t.okumalar == okuma


def test_bitis_adimi_kapali_temizleyiciye_yazmaz(d):
    d.film()
    d.t.acik = False
    sonuc = d.calistir("iyi_geceler")
    assert d.t.yazilanlar == [] and d.m.aktif() is None
    assert sonuc["ozet"] == "iyi geceler — tamam"
    assert sonuc["adimlar"][-1]["hata"] == rutin.ATLANDI_KAPALI


def test_bitis_adimi_olmazsa_ozet_soyler(d):
    d.film()
    d.t.okuma_hatasi = OSError("ulasilamadi")
    sonuc = d.calistir("iyi_geceler")
    assert d.t.yazilanlar == [] and d.m.aktif() is None
    assert sonuc["ozet"] == ("iyi geceler — tamam. Film modu kapanırken "
                             "Temizleyici'a ulaşamadım")
    assert sonuc["adimlar"][-1]["tamam"] is False


def test_sure_dolunca_kendiliginden_biter_ve_bitis_adimlari_kosar(d):
    d.film()
    d.t.pm = 25                          # dongu yazmasin
    d.saat.ilerle(6 * SA - 60)
    d.tik()
    assert d.m.aktif() == "film" and d.t.yazilanlar == []
    d.saat.ilerle(60)
    d.tik()
    assert d.m.aktif() is None and not d.dosya.exists()
    assert d.t.yazilanlar == [("mod", "otomatik")]
    assert "sure doldu" in d.gunluk()
    d.tik(3)
    assert d.t.yazilanlar == [("mod", "otomatik")]      # bir kez


def test_rutine_ozel_sure(d):
    d.calistir("oyun_modu")
    assert d.kayit()["mod"]["bitis"] == d.saat.duvar + 2 * SA
    d.saat.ilerle(2 * SA)
    d.tik()
    assert d.m.aktif() is None


def test_yeniden_baslatmadan_sag_cikar(d):
    d.film()
    bitis = d.kayit()["mod"]["bitis"]
    d.saat.ilerle(SA)
    d.m = d.yeni()
    assert d.m.aktif() is None           # henuz okunmadi
    d.t.pm = 25
    d.tik()
    assert d.m.aktif() == "film" and d.kayit()["mod"]["bitis"] == bitis
    d.calistir("film_bitti")
    assert d.m.aktif() is None and d.t.yazilanlar == [("mod", "otomatik")]


def test_kapaliyken_suresi_dolan_mod_acilista_biter(d):
    d.film()
    d.saat.uyut(9 * SA)                  # gece boyu kapak kapali
    d.m = d.yeni()
    d.tik()
    assert d.m.aktif() is None and not d.dosya.exists()
    assert d.t.yazilanlar == [("mod", "otomatik")]


def test_yeniden_baslayan_serviste_mod_bitiren_rutin_dosyadaki_modu_bitirir(d):
    d.film()
    d.m = d.yeni()
    d.calistir("iyi_geceler")            # tik beklenmeden
    assert d.m.aktif() is None and not d.dosya.exists()
    assert d.t.yazilanlar == [("mod", "otomatik")]


def test_saat_geri_alinirsa_mod_uzamaz(d):
    d.film()
    d.t.pm = 25
    d.saat.kur("2026-12-21 15:00")       # saat 6 saat geri alindi
    d.tik()
    assert d.m.aktif() == "film"
    d.saat.ilerle(6 * SA)                # gozlenen 6 saat sonra
    d.tik()
    assert d.m.aktif() is None


def test_ayni_mod_yeniden_baslarsa_sure_sifirlanir_bitis_adimi_kosmaz(d):
    d.film()
    d.saat.ilerle(5 * SA)
    d.calistir("film_modu")
    assert d.t.yazilanlar == [("fan_hizi", 1)]          # otomatige alinmadi
    assert d.kayit()["mod"]["bitis"] == d.saat.duvar + 6 * SA


def test_baska_mod_baslarsa_oncekinin_bitis_adimlari_kosar(d):
    d.film()
    sonuc = d.calistir("oyun_modu")
    assert d.m.aktif() == "oyun"
    assert d.t.yazilanlar == [("mod", "otomatik")]
    assert sonuc["adimlar"][-1].get("mod_bitis") is True


def test_mod_kabiliyetli_rutin_yokken_dosya_okunmaz_silinmez(d):
    d.film()
    icerik = d.dosya.read_bytes()
    d.saat.ilerle(9 * SA)                # suresi coktan doldu
    d.rutinler = {"aksam_isigi": AKSAM}  # (ornegin testteki bos servis)
    d.m = d.yeni()
    d.tik(3)
    d.calistir("aksam_isigi")
    assert d.m.aktif() is None
    assert d.dosya.read_bytes() == icerik and d.t.yazilanlar == []


@pytest.mark.parametrize("icerik", [
    "{bozuk", "[]", '{"surum": 1}', '{"surum": 1, "mod": "film"}',
    '{"surum": 1, "mod": {"ad": "Film Modu", "rutin": "film_modu", '
    '"basladi": 1, "bitis": 2}}',
    '{"surum": 1, "mod": {"ad": "film", "rutin": 5, "basladi": 1, "bitis": 2}}',
    '{"surum": 1, "mod": {"ad": "film", "rutin": "film_modu", '
    '"basladi": "dun", "bitis": null}}'])
def test_bozuk_durum_dosyasi_mod_yok_sayilir(d, icerik):
    d.dosya.parent.mkdir(parents=True)
    d.dosya.write_text(icerik, encoding="utf-8")
    d.tik()
    assert d.m.aktif() is None and d.t.yazilanlar == []
    d.film()
    assert d.m.aktif() == "film"


def test_rutin_silinirse_mod_adimsiz_biter(d):
    d.film()
    del d.rutinler["film_modu"]
    d.calistir("iyi_geceler")
    assert d.m.aktif() is None and d.t.yazilanlar == []
    assert "bitis adimlari bulunamadi" in d.gunluk()


def test_izin_yokken_sure_dolsa_da_bitmez_cihaza_dokunulmaz(tmp_path):
    evde = {"mi": False}
    d = Dunya(tmp_path, Saat("2026-12-21 21:00"), izin=lambda: evde["mi"])
    d.film()
    okuma = d.t.okumalar
    d.t.pm = 5
    d.saat.ilerle(7 * SA)
    d.tik(3)
    assert d.m.aktif() == "film"
    assert (d.t.okumalar, d.t.yazilanlar) == (okuma, [])
    evde["mi"] = True
    d.tik()
    assert d.m.aktif() is None and d.t.yazilanlar == [("mod", "otomatik")]


def test_izin_sorulurken_hata_izin_yok_sayilir(tmp_path):
    def izin():
        raise RuntimeError("arp calismadi")
    d = Dunya(tmp_path, Saat("2026-12-21 21:00"), izin=izin)
    d.film()
    d.t.pm = 5
    d.saat.ilerle(7 * SA)
    d.tik(2)
    assert d.m.aktif() == "film" and d.t.yazilanlar == []


def test_zaman_asiminda_olmayan_bitis_adimi_yeniden_denenir(d):
    d.film()
    d.t.pm = 25
    d.saat.ilerle(6 * SA)
    d.t.okuma_hatasi = OSError("uyanir uyanmaz ag yok")
    d.tik()
    assert d.m.aktif() is None and d.t.yazilanlar == []
    d.t.okuma_hatasi = None
    d.saat.ilerle(30)
    d.tik()
    assert d.t.yazilanlar == []                         # 60 sn dolmadi
    d.saat.ilerle(30)
    d.tik()
    assert d.t.yazilanlar == [("mod", "otomatik")]
    d.tik(10)
    assert d.t.yazilanlar == [("mod", "otomatik")]


def test_zaman_asimi_yeniden_denemesi_iki_kez_sonra_vazgecer(d):
    d.film()
    d.saat.ilerle(6 * SA)
    d.t.okuma_hatasi = OSError("yok")
    d.tik()
    okuma = d.t.okumalar
    d.tik(30)                            # 30 dk
    assert d.t.okumalar == okuma + 2     # +60 sn, +300 sn
    assert "vazgecildi" in d.gunluk()


def test_yeni_mod_baslarsa_bekleyen_bitis_denemesi_birakilir(d):
    d.film()
    d.saat.ilerle(6 * SA)
    d.t.okuma_hatasi = OSError("yok")
    d.tik()
    d.t.okuma_hatasi = None
    d.film()                             # yeni film: otomatige ALINMAMALI
    d.t.pm = 25
    d.tik(10)
    assert ("mod", "otomatik") not in d.t.yazilanlar


def test_kanca_ve_tik_hata_firlatmaz(d):
    d.m._calistir = lambda ad, r: 1 / 0
    d.film()
    assert d.m.rutin_kosuyor("iyi_geceler", GECELER) is None
    assert d.m.aktif() is None
    assert d.m.rutin_kosuyor("x", "rutin degil") is None
    assert d.m.rutin_kosuyor("x", {"mod_baslat": 5, "eylemler": []}) is None
    assert "ZeroDivisionError" in d.gunluk()


def test_birlestir():
    sonuc = {"ozet": "x — tamam", "adimlar": [{"cihaz": "a", "tamam": True}]}
    assert mod.birlestir(None, sonuc) is sonuc
    on = {"baslik": "Film modu", "ozet": "…", "adimlar": [
        {"cihaz": "t", "ad": "Temizleyici", "tamam": False, "hata": "yok"},
        {"cihaz": "t", "ad": "Temizleyici", "tamam": False, "hata": "yok"},
        {"cihaz": "u", "ad": "Uzak", "tamam": False, "atlandi": True},
        {"cihaz": "v", "ad": "Vantilatör", "tamam": True, "hata": None}]}
    b = mod.birlestir(on, sonuc)
    assert b["ozet"] == ("x — tamam. Film modu kapanırken Temizleyici'a "
                         "ulaşamadım")
    assert [a["cihaz"] for a in b["adimlar"]] == ["a", "t", "t", "u", "v"]
    assert all(a.get("mod_bitis") for a in b["adimlar"][1:])
    assert sonuc["adimlar"] == [{"cihaz": "a", "tamam": True}]


# --- sinirli otomatik dongusu ---

def test_dongu_ilk_dakikadan_once_bakmaz(d):
    d.film()
    okuma = d.t.okumalar
    d.t.pm = 5
    d.tik()
    d.saat.ilerle(59)
    d.tik()
    assert (d.t.okumalar, d.t.yazilanlar) == (okuma, [])
    d.saat.ilerle(1)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]


def test_dongu_dakikada_bir_okur(d):
    d.film()
    d.t.pm = 25
    okuma = d.t.okumalar
    d.saat.ilerle(60)
    d.tik(21, ara=30)                    # 10 dk boyunca 30 sn'de bir tik
    assert d.t.okumalar == okuma + 11


def test_histerezis_temizde_uyku_kirlide_ust_kademe_arada_kalir(d):
    d.film()
    for pm, beklenen in [(10, [("mod", "uyku")]), (20, []), (34, []),
                         (35, [("fan_hizi", 1)]), (60, []), (20, []),
                         (16, []), (15, [("mod", "uyku")]), (0, []),
                         (34.9, []), (500, [("fan_hizi", 1)])]:
        d.t.pm = pm
        d.t.yazilanlar.clear()
        d.saat.ilerle(60)
        d.tik()
        assert d.t.yazilanlar == beklenen, pm
    assert d.kayit()["mod"]["dongu"][T]["hal"] == "elle"


def test_arada_baslayan_dongu_hic_yazmaz(d):
    d.film()
    d.t.pm = 25
    d.saat.ilerle(60)
    d.tik(30)
    assert d.t.yazilanlar == [] and d.t.mod == "elle" and d.t.hiz == 1


def test_esikler_ve_ust_kademe_rutinden(d):
    d.rutinler["film_modu"] = dict(FILM, surekli=[
        {"cihaz": T, "tur": "sinirli_otomatik", "ust_kademe": 2,
         "kirli": 50, "temiz": 5}])
    d.film()                             # kendi adimi: kademe 1 (ust: 2)
    for pm, beklenen in [(40, []), (50, [("fan_hizi", 2)]), (10, []),
                         (5, [("mod", "uyku")]), (49, []),
                         (50, [("fan_hizi", 2)])]:
        d.t.pm = pm
        d.t.yazilanlar.clear()
        d.saat.ilerle(60)
        d.tik()
        assert d.t.yazilanlar == beklenen, pm


def test_elle_mudahalede_cihazi_birakir(d):
    d.film()
    d.t.pm = 10
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]
    d.t.mod = "otomatik"                 # kullanici uygulamadan degistirdi
    d.t.pm = 80
    d.tik(5)
    assert d.t.yazilanlar == [("mod", "uyku")] and d.t.mod == "otomatik"
    assert "birakildi" in d.gunluk()
    assert d.kayit()["mod"]["dongu"][T]["hal"] == "birakildi"
    # mod bitene dek birakilmis kalir; bitis adimi yine kosar
    d.calistir("film_bitti")
    assert d.t.yazilanlar[-1] == ("mod", "otomatik")


def test_elle_kademe_degisikliginde_de_birakir(d):
    d.film()
    d.t.pm = 80
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == []          # zaten elle / 1
    d.t.hiz = 3                          # kullanici kademeyi yukseltti
    d.tik(3)
    d.t.pm = 5
    d.tik(3)
    assert d.t.yazilanlar == [] and d.t.hiz == 3


def test_yeni_film_modu_birakilan_cihazi_yeniden_alir(d):
    d.film()
    d.t.mod = "favori"
    d.saat.ilerle(60)
    d.tik()
    assert d.kayit()["mod"]["dongu"][T]["hal"] == "birakildi"
    d.film()                             # rutinin adimi yine elle / 1 yapar
    d.t.pm = 5
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]


@pytest.mark.parametrize("mod_,hiz", [
    ("otomatik", 1), ("favori", 1), ("elle", 2), ("elle", 3), ("elle", None),
    (3, 1), (None, 1)])
def test_baslangicta_sinirin_disindaysa_hic_dokunmaz(d, mod_, hiz):
    """Film modunun kendi adimi olmadiysa / kullanici ilk dakikada
    degistirdiyse: bilmedigimiz bir halden baslanmaz."""
    d.film()
    d.t.mod, d.t.hiz = mod_, hiz
    for pm in (5, 80, 5):
        d.t.pm = pm
        d.saat.ilerle(60)
        d.tik()
    assert d.t.yazilanlar == []


def test_baslangicta_uykudaysa_devralir(d):
    d.film()
    d.t.mod = "uyku"
    d.t.pm = 80
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("fan_hizi", 1)]


def test_okuma_hatasinda_tik_atlanir_yazilmaz_birakilmaz(d):
    d.film()
    d.t.pm = 5
    d.t.okuma_hatasi = OSError("ulasilamadi")
    d.saat.ilerle(60)
    d.tik(5)
    assert d.t.yazilanlar == []
    assert d.gunluk().count("okunamadi") == 1           # bir kez yazilir
    d.t.okuma_hatasi = None
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]


@pytest.mark.parametrize("pm", [None, "12", True, float("nan")])
def test_pm_okunamazsa_tik_atlanir(d, pm):
    d.film()
    d.t.pm = pm
    d.saat.ilerle(60)
    d.tik(3)
    assert d.t.yazilanlar == []
    d.t.pm = 5
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]


def test_durum_sozluk_degilse_tik_atlanir(d):
    d.film()
    d.suruculer[T] = type("Bos", (), {"eylem": lambda s, ad, deger=None: None})()
    d.saat.ilerle(60)
    d.tik(3)
    assert d.m.aktif() == "film"


@pytest.mark.parametrize("acik", [False, None, "evet"])
def test_kapali_cihaza_dokunulmaz(d, acik):
    d.film()
    d.t.acik, d.t.pm = acik, 5
    d.saat.ilerle(60)
    d.tik(5)
    assert d.t.yazilanlar == []
    d.t.acik = True                      # yeniden acildi, ayni halde
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]


def test_film_baslarken_kapali_olan_temizleyiciye_hic_dokunulmaz(d):
    d.t.acik = False
    sonuc = d.calistir("film_modu")
    assert sonuc["ozet"] == "film modu — tamam"
    d.t.pm = 5
    d.saat.ilerle(60)
    d.tik(5)
    d.calistir("film_bitti")
    assert d.t.yazilanlar == []


def test_yazma_hatasi_sonraki_tikte_yeniden_denenir(d):
    d.film()
    d.t.pm = 5
    d.t.yazma_hatasi = 2
    d.saat.ilerle(60)
    d.tik(2)
    assert d.t.yazilanlar == []
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]
    assert d.kayit()["mod"]["dongu"][T]["hal"] == "uyku"


def test_yarim_kalan_yazma_pm_araya_dusse_de_tamamlanir(d):
    """`fan_hizi` yazimi yarim kaldiysa cihaz belirsiz haldedir: PM2.5 o
    arada iki esigin arasina dusse de yazma bir kez daha denenir."""
    d.film()
    d.t.pm = 5
    d.saat.ilerle(60)
    d.tik()                              # uyku
    d.t.pm, d.t.yazma_hatasi = 80, 1
    d.saat.ilerle(60)
    d.tik()                              # kademe 1 yazilamadi
    d.t.pm = 25
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku"), ("fan_hizi", 1)]
    d.tik(5)
    assert d.t.yazilanlar == [("mod", "uyku"), ("fan_hizi", 1)]


def test_ust_uste_uc_yazma_hatasinda_birakir(d):
    d.film()
    d.t.pm = 5
    d.t.yazma_hatasi = 3
    d.saat.ilerle(60)
    d.tik(10)
    assert d.t.yazilanlar == [] and d.t.yazma_hatasi == 0
    assert d.kayit()["mod"]["dongu"][T]["hal"] == "birakildi"


def test_dongu_hali_yeniden_baslatmadan_sag_cikar(d):
    d.film()
    d.t.pm = 5
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku")]
    d.m = d.yeni()
    d.t.pm = 20
    d.tik(3)
    assert d.t.yazilanlar == [("mod", "uyku")]          # yeniden yazmadi
    d.t.pm = 40
    d.saat.ilerle(60)
    d.tik()
    assert d.t.yazilanlar == [("mod", "uyku"), ("fan_hizi", 1)]
    d.m = d.yeni()
    d.t.mod = "otomatik"                 # kapaliyken elle degistirilmis
    d.t.pm = 5
    d.tik(3)
    assert d.t.yazilanlar == [("mod", "uyku"), ("fan_hizi", 1)]


def test_bozuk_surekli_kurali_donguyu_hic_calistirmaz(d):
    d.rutinler["film_modu"] = dict(FILM, surekli=[
        {"cihaz": T, "tur": "sinirli_otomatik", "ust_kademe": 9}])
    d.film()
    okuma = d.t.okumalar
    d.t.pm = 80
    d.saat.ilerle(60)
    d.tik(5)
    assert (d.t.okumalar, d.t.yazilanlar) == (okuma, [])
    assert "surekli" in d.gunluk()


def test_okuma_sirasinda_mod_biterse_dongu_yazmaz(d):
    """Yaris: dongu temizleyiciyi okurken "film bitti" gelir. Bitis adimi
    (otomatik) son soz olmali; dongu ustune `uyku` yazmamali."""
    d.film()
    d.t.pm = 5
    d.saat.ilerle(60)

    def bitir():
        d.t.okurken = None
        d.calistir("film_bitti")
    d.t.okurken = bitir
    d.tik()
    assert d.t.yazilanlar == [("mod", "otomatik")] and d.t.mod == "otomatik"


def test_hicbir_yolda_ust_kademenin_ustune_yazilmaz(tmp_path):
    """Rastgele PM2.5, elle mudahale, okuma/yazma hatasi, kapanip acilma,
    yeniden baslatma, mod bitip yeniden baslama: dongunun yazdigi tek sey
    `mod uyku` ve `fan_hizi <ust_kademe>`."""
    rastgele = random.Random(20261221)
    for ust in (1, 2):
        d = Dunya(tmp_path / str(ust), Saat("2026-12-21 21:00"))
        d.rutinler["film_modu"] = dict(FILM, surekli=[
            {"cihaz": T, "tur": "sinirli_otomatik", "ust_kademe": ust}])
        d.film()
        for adim in range(3000):
            zar = rastgele.random()
            d.t.pm = rastgele.choice([0, 5, 15, 16, 25, 34, 35, 36, 80, 999,
                                      None])
            if zar < 0.02:              # kullanici uygulamadan degistirdi
                d.t.mod = rastgele.choice(["otomatik", "favori", "elle",
                                           "uyku"])
                d.t.hiz = rastgele.choice([1, 2, 3])
            elif zar < 0.06:
                d.t.okuma_hatasi = OSError("yok")
            elif zar < 0.09:
                d.t.yazma_hatasi = rastgele.choice([1, 2, 3])
            elif zar < 0.10:
                d.t.acik = False
            elif zar < 0.12:
                d.m = d.yeni()          # servis yeniden basladi
            elif zar < 0.125:
                d.calistir(rastgele.choice(["film_bitti", "iyi_geceler"]))
            elif zar < 0.16:
                d.t.acik = True
                d.calistir("film_modu")
            d.saat.ilerle(rastgele.choice([30, 60, 60, 600]))
            d.m.tik(d.rutinler)
            d.t.okuma_hatasi = None
        # dongu (cihaz_eylem) yalniz bu ikisini dener; rutinlerin kendi
        # adimlari (fan_hizi 1, mod otomatik) ayri yoldan gider
        assert set(d.dongu_yazdi) == {("mod", "uyku"), ("fan_hizi", ust)}
        assert set(d.t.yazilanlar) <= {("mod", "uyku"), ("fan_hizi", ust),
                                       ("fan_hizi", 1), ("mod", "otomatik")}


# --- zamanlayici ile ---

class Z:
    """Dunya + ona bagli Zamanlayici (calistir()'in bagladigi gibi)."""

    def __init__(self, tmp_path, saat, rutinler, **secenekler):
        self.d = Dunya(tmp_path, saat, rutinler)
        self.satirlar = []
        self.z = zamanlayici.Zamanlayici(
            lambda: self.d.rutinler, self.calistir,
            durum_dosyasi=tmp_path / "durum" / "zamanlayici.json",
            konum=ISTANBUL, dilim=TR, saat=lambda: saat.duvar,
            sayac=lambda: saat.tek, gunluk=self.satirlar.append,
            mod=self.d.m, **secenekler)
        self.saat = saat

    def calistir(self, ad, r):
        return self.d.calistir(ad, r)

    def tik(self, kez=1, ara=30):
        for sira in range(kez):
            if sira:
                self.saat.ilerle(ara)
            self.z.tik()

    def anlar(self, ad):
        return [k[1] for k in self.d.kosular if k[0] == ad]

    def gunluk(self):
        return "\n".join(self.satirlar)


ZAMANLI = dict(RUTINLER, aksam_isigi=AKSAM)


def test_mod_aktifken_zamanli_rutin_atlanir_mod_bitince_telafi_edilir(
        tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 17:00"), ZAMANLI)
    o.d.film()
    o.saat.git("2026-12-21 17:30")       # aksam_isigi 17:23'te planli
    o.tik(4)
    assert o.anlar("aksam_isigi") == []
    assert not (tmp_path / "durum" / "zamanlayici.json").exists()   # gun yazilmadi
    assert o.gunluk().count("film modu aktif") == 1
    o.saat.git("2026-12-21 19:00")
    o.d.calistir("film_bitti")
    o.tik()
    assert o.anlar("aksam_isigi") == ["12-21 19:00"]    # pencere 21:23'e dek
    o.tik(4)
    assert o.anlar("aksam_isigi") == ["12-21 19:00"]


def test_mod_pencereden_sonra_biterse_o_gun_kacar(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 17:00"), ZAMANLI)
    o.d.film()
    o.saat.git("2026-12-21 17:30")
    o.tik()
    o.saat.git("2026-12-21 21:30")
    o.d.calistir("film_bitti")
    o.tik(3)
    assert o.anlar("aksam_isigi") == []
    assert "kacirildi" in o.gunluk()


def test_modda_da_kos_olan_zamanli_rutin_mod_aktifken_atesler(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 17:00"),
          dict(RUTINLER, aksam_isigi=dict(AKSAM, modda_da_kos=True)))
    o.d.film()
    o.saat.git("2026-12-21 17:30")
    o.tik()
    assert o.anlar("aksam_isigi") == ["12-21 17:30"]
    assert o.d.m.aktif() == "film"


def test_zamanlayici_tiki_modun_suresini_ve_dongusunu_isletir(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 12:00"), ZAMANLI)
    o.d.film()                           # 18:00'de dolar
    o.d.t.pm = 5
    o.tik(3)                             # 60 sn
    assert o.d.t.yazilanlar == [("mod", "uyku")]
    o.d.t.pm = 20
    o.saat.git("2026-12-21 18:00:10")
    o.tik()
    # sure doldu: bitis adimlari + AYNI tikte bekleyen aksam_isigi
    assert o.d.m.aktif() is None
    assert o.d.t.yazilanlar == [("mod", "uyku"), ("mod", "otomatik")]
    assert o.anlar("aksam_isigi") == ["12-21 18:00"]


def test_zamanlayici_dongu_vaktine_gore_uyanir(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 12:00"), RUTINLER)
    o.tik()
    assert o.z._bekleme() == zamanlayici.TIK_SN
    o.d.film()
    o.saat.ilerle(50)
    o.tik()
    assert 10 <= o.z._bekleme() <= 10.1


def test_mod_aktifken_bekleyen_yeniden_deneme_de_bekler(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 17:30"), ZAMANLI)
    o.d.suruculer["iris"] = type("Bozuk", (), {
        "eylem": lambda s, ad, deger=None: 1 / 0})()
    o.tik()                              # atesler, iris olmaz -> 60 sn sonra
    assert o.anlar("aksam_isigi") == ["12-21 17:30"]
    o.d.suruculer["iris"] = o.d.iris
    o.d.film()
    o.d.iris.cagrilar.clear()
    o.tik(4)                             # 90 sn: yeniden deneme vakti gecti
    assert o.d.iris.cagrilar == []
    o.d.calistir("film_bitti")
    o.d.iris.cagrilar.clear()
    o.tik(2)
    assert o.d.iris.cagrilar == [("parlaklik", 60)]


def test_yeniden_deneme_modu_yeniden_baslatmaz(tmp_path):
    """Zamanli + mod baslatan rutin: olmayan cihazin yeniden denemesi modun
    suresini sifirlamaz, bitis adimi kosturmaz."""
    sabah = dict(OYUN, zaman={"tur": "saat", "saat": "10:00"},
                 modda_da_kos=True)
    o = Z(tmp_path, Saat("2026-12-21 10:00"), dict(RUTINLER, oyun_modu=sabah))
    o.d.suruculer["iris"] = type("Bozuk", (), {
        "eylem": lambda s, ad, deger=None: 1 / 0})()
    o.tik()
    assert o.d.m.aktif() == "oyun"
    bitis = o.d.kayit()["mod"]["bitis"]
    o.d.suruculer["iris"] = o.d.iris
    o.tik(4)
    assert o.d.iris.cagrilar == [("parlaklik", 30)]     # yeniden denendi
    assert o.d.kayit()["mod"]["bitis"] == bitis


def test_mod_tiki_patlarsa_zamanlayici_surer(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 17:30"), ZAMANLI)
    o.d.m.tik = lambda rutinler: 1 / 0
    o.tik()
    assert o.anlar("aksam_isigi") == ["12-21 17:30"]
    assert "ZeroDivisionError" in o.gunluk()


def test_baslangic_satirlari_aktif_modu_soyler(tmp_path):
    o = Z(tmp_path, Saat("2026-12-21 17:00"), ZAMANLI)
    assert not any("aktif mod" in s for s in o.z.baslangic_satirlari())
    o.d.film()
    satirlar = [s for s in o.z.baslangic_satirlari() if "aktif mod" in s]
    assert len(satirlar) == 1 and "film" in satirlar[0]
    assert "23:00" in satirlar[0]


def test_dosyadan_oku(d):
    assert mod.oku(d.dosya) is None
    d.film()
    kayit = mod.oku(d.dosya)
    assert kayit["ad"] == "film" and kayit["rutin"] == "film_modu"
    assert kayit["bitis"] == d.saat.duvar + 6 * SA
    d.dosya.write_text("{bozuk", encoding="utf-8")
    assert mod.oku(d.dosya) is None


def test_durum_dosyasi_zamanlayiciyla_ayni_klasorde(tmp_path):
    assert mod.durum_dosyasi({"HAALAND_DURUM_DIZINI": str(tmp_path)}) == (
        tmp_path / "mod.json")
    assert mod.durum_dosyasi({"XDG_STATE_HOME": str(tmp_path)}) == (
        tmp_path / "haaland" / "mod.json")


# --- gercek miio surucusu (sahte tasima) ile ---

def test_dongu_gercek_miio_surucusunun_durum_bicimiyle_calisir(
        tmp_path, monkeypatch):
    """Dongunun bekledigi alanlar (mod adi "elle" / "uyku", tam sayi
    fan_hizi, sayisal hava_kalitesi) gercek surucunun zhimi.airp.meb1
    satirindan geliyor mu — yalniz bu dosyadaki sahteye gore degil. Tasima
    sahte (test_miio.SahteCihaz): aga cikilmaz."""
    from ev.suruculer import miio
    from ev.tests import test_miio
    sahte = test_miio.SahteCihaz()
    monkeypatch.setattr(miio, "udp_alisveris", sahte)
    GUC, MOD, HIZ, PM = (2, 1), (2, 4), (2, 5), (3, 4)
    sahte.ozellikler.update({GUC: True, MOD: 0, HIZ: 3, PM: 20.0})

    d = Dunya(tmp_path, Saat("2026-12-21 21:00"))
    d.suruculer[T] = test_miio._surucu()
    assert d.calistir("film_modu")["ozet"] == "film modu — tamam"
    durum = d.suruculer[T].eylem("durum")
    assert (durum["acik"], durum["mod"], durum["fan_hizi"]) == (
        True, "elle", 1)
    assert durum["hava_kalitesi"] == 20

    for pm, mod_no in [(8.0, 1), (25.0, 1), (60.0, 3), (20.0, 3), (12.0, 1)]:
        sahte.ozellikler[PM] = pm
        d.saat.ilerle(60)
        d.tik()
        assert sahte.ozellikler[MOD] == mod_no, pm
        assert sahte.ozellikler[HIZ] == 1
    assert d.kayit()["mod"]["dongu"][T]["hal"] == "uyku"    # birakilmadi
    d.calistir("film_bitti")
    uyku, kademe1, otomatik = [(2, 4, 1)], [(2, 4, 3), (2, 5, 1)], [(2, 4, 0)]
    assert sahte.yazilanlar() == [kademe1, uyku, kademe1, uyku, otomatik]

    # kapali temizleyici: film de, dongu de, bitis de hicbir sey yazmaz
    sahte.istekler.clear()
    sahte.ozellikler[GUC] = False
    d.calistir("film_modu")
    sahte.ozellikler[PM] = 5.0
    d.saat.ilerle(60)
    d.tik(3)
    d.calistir("iyi_geceler")
    assert sahte.yazilanlar() == []
