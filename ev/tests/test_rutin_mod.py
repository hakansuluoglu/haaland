"""Rutin semasinin "aktif mod" ekleri (ev/rutin.py), hepsi istege bagli:

  "mod_baslat"       rutin kosunca aktif modu kurar ("film")
  "mod_en_cok_saat"  mod en cok kac saat surer (yoksa 6)
  "mod_bitis"        mod HANGI yolla biterse bitsin kosan adimlar (+ kosul)
  "surekli"          mod surerken isleyen kurallar (sinirli_otomatik)
  "mod_bitir"        rutin kosunca aktif modu bitirir
  "modda_da_kos"     zamanli rutin mod aktifken de atesler

Sorular: (1) eki olmayan rutin eskisi gibi mi, (2) denetim siki mi,
(3) dosyaya elle yazilmis bozuk ek GUVENLI tarafa mi dusuyor (dongu yok,
bitis adimi yok — sinirsiz yazma yok), (4) GET bicimi geri yollanabiliyor mu.
"""
import pytest

from ev import rutin

BILGILER = {
    "iris": {"parlaklik": {"tip": "aralik", "en_az": 1, "en_cok": 100,
                           "deger_ister": True},
             "kapat": {"deger_ister": False}},
    "temizleyici": {
        "mod": {"tip": "secenek", "deger_ister": True, "oneriler": [
            {"deger": "otomatik"}, {"deger": "uyku"}, {"deger": "elle"}]},
        "fan_hizi": {"tip": "aralik", "en_az": 1, "en_cok": 3,
                     "deger_ister": True}},
}
GOVDE = {"baslik": "Film modu", "tetik": ["film modu"],
         "adimlar": [{"cihaz": "iris", "eylem": "parlaklik", "deger": 5},
                     {"cihaz": "temizleyici", "eylem": "fan_hizi",
                      "deger": 1}]}
BITIS = {"adimlar": [{"cihaz": "temizleyici", "eylem": "mod",
                      "deger": "otomatik"}],
         "kosul": {"temizleyici": "aciksa"}}
BITIS_DOSYA = {"eylemler": [{"cihaz": "temizleyici", "eylem": "mod",
                             "deger": "otomatik"}],
               "kosul": {"temizleyici": "aciksa"}}
KURAL = {"cihaz": "temizleyici", "tur": "sinirli_otomatik"}
TAM_KURAL = dict(KURAL, ust_kademe=1, kirli=35, temiz=15)


def govde(**ek):
    return dict(GOVDE, **ek)


# --- dogrula (POST govdesi) ---

def test_eki_olmayan_rutin_eskisi_gibi():
    kayit = rutin.dogrula(GOVDE, BILGILER)
    assert set(kayit) == {"baslik", "tetik", "eylemler"}
    r = {"baslik": "x", "eylemler": []}
    assert rutin.mod_al(r) == (None, [])
    assert rutin.mod_bitir_al(r) is False and rutin.modda_da_kos(r) is False
    assert rutin.mod_ekleri(r) == {}


def test_gecerli_mod_ekleri_sade_yazilir():
    kayit = rutin.dogrula(govde(
        mod_baslat="film", mod_en_cok_saat=4.5, mod_bitis=BITIS,
        surekli=[dict(KURAL, kirli=40, ust_kademe=2)], modda_da_kos=True),
        BILGILER)
    assert kayit["mod_baslat"] == "film" and kayit["mod_en_cok_saat"] == 4.5
    assert kayit["mod_bitis"] == BITIS_DOSYA
    assert kayit["surekli"] == [{"cihaz": "temizleyici",
                                 "tur": "sinirli_otomatik",
                                 "ust_kademe": 2, "kirli": 40}]
    assert kayit["modda_da_kos"] is True
    assert "mod_bitir" not in kayit


def test_null_ve_false_kaldir_demek():
    kayit = rutin.dogrula(govde(
        mod_baslat=None, mod_en_cok_saat=None, mod_bitis=None, surekli=None,
        mod_bitir=False, modda_da_kos=None), BILGILER)
    for alan in rutin.MOD_ANAHTARLARI:
        assert alan in kayit and kayit[alan] is None
    assert rutin.dogrula(govde(mod_bitir=True), BILGILER)["mod_bitir"] is True


@pytest.mark.parametrize("ne,ek", [
    ("ad sayi", {"mod_baslat": 1}),
    ("ad bos", {"mod_baslat": ""}),
    ("ad buyuk harf", {"mod_baslat": "Film"}),
    ("ad bosluklu", {"mod_baslat": "film modu"}),
    ("ad uzun", {"mod_baslat": "f" * 33}),
    ("ad satir sonu", {"mod_baslat": "film\n"}),
    ("saat sifir", {"mod_baslat": "film", "mod_en_cok_saat": 0}),
    ("saat eksi", {"mod_baslat": "film", "mod_en_cok_saat": -1}),
    ("saat cok", {"mod_baslat": "film", "mod_en_cok_saat": 49}),
    ("saat metin", {"mod_baslat": "film", "mod_en_cok_saat": "6"}),
    ("saat bool", {"mod_baslat": "film", "mod_en_cok_saat": True}),
    ("saat sonsuz", {"mod_baslat": "film", "mod_en_cok_saat": float("inf")}),
    ("bitir metin", {"mod_bitir": "evet"}),
    ("bitir sayi", {"mod_bitir": 1}),
    ("modda metin", {"modda_da_kos": "true"}),
    ("baslat + bitir", {"mod_baslat": "film", "mod_bitir": True}),
    ("bitis liste", {"mod_bitis": [BITIS]}),
    ("bitis adimsiz", {"mod_bitis": {"adimlar": []}}),
    ("bitis bilinmeyen alan", {"mod_bitis": dict(BITIS, komut="rm")}),
    ("bitis bilinmeyen cihaz", {"mod_bitis": {"adimlar": [
        {"cihaz": "yok", "eylem": "kapat"}]}}),
    ("bitis bilinmeyen eylem", {"mod_bitis": {"adimlar": [
        {"cihaz": "iris", "eylem": "patla"}]}}),
    ("bitis deger aralik disi", {"mod_bitis": {"adimlar": [
        {"cihaz": "temizleyici", "eylem": "fan_hizi", "deger": 9}]}}),
    ("bitis kosulu adimsiz cihaz", {"mod_bitis": dict(
        BITIS, kosul={"iris": "aciksa"})}),
    ("bitis kosulu bilinmiyor", {"mod_bitis": dict(
        BITIS, kosul={"temizleyici": "belki"})}),
    ("surekli sozluk", {"surekli": KURAL}),
    ("surekli bos", {"surekli": []}),
    ("surekli cok", {"surekli": [KURAL] * 5}),
    ("kural tursuz", {"surekli": [{"cihaz": "temizleyici"}]}),
    ("kural tur bilinmiyor", {"surekli": [dict(KURAL, tur="tam_gaz")]}),
    ("kural bilinmeyen alan", {"surekli": [dict(KURAL, hiz=3)]}),
    ("kural bilinmeyen cihaz", {"surekli": [dict(KURAL, cihaz="yok")]}),
    ("kural fansiz cihaz", {"surekli": [dict(KURAL, cihaz="iris")]}),
    ("kural cihaz tekrar", {"surekli": [KURAL, KURAL]}),
    ("kademe 0", {"surekli": [dict(KURAL, ust_kademe=0)]}),
    ("kademe 4", {"surekli": [dict(KURAL, ust_kademe=4)]}),
    ("kademe kesirli", {"surekli": [dict(KURAL, ust_kademe=1.5)]}),
    ("kademe bool", {"surekli": [dict(KURAL, ust_kademe=True)]}),
    ("kirli metin", {"surekli": [dict(KURAL, kirli="35")]}),
    ("temiz eksi", {"surekli": [dict(KURAL, temiz=-1)]}),
    ("kirli cok", {"surekli": [dict(KURAL, kirli=1001)]}),
    ("temiz >= kirli", {"surekli": [dict(KURAL, kirli=20, temiz=20)]}),
    ("temiz >= varsayilan kirli", {"surekli": [dict(KURAL, temiz=35)]}),
    ("kirli <= varsayilan temiz", {"surekli": [dict(KURAL, kirli=15)]}),
])
def test_bozuk_ek_reddedilir(ne, ek):
    with pytest.raises(rutin.Gecersiz):
        rutin.dogrula(govde(**ek), BILGILER)


# --- dosyadaki rutin (elle de duzenlenir) ---

def dosya(**ek):
    return dict({"baslik": "Film modu", "tetik": [], "eylemler": []}, **ek)


def test_mod_al_varsayilanlari_doldurur():
    cfg, nedenler = rutin.mod_al(dosya(mod_baslat="film"))
    assert nedenler == []
    assert cfg == {"ad": "film", "en_cok_saat": 6, "bitis": None,
                   "surekli": []}
    cfg, nedenler = rutin.mod_al(dosya(
        mod_baslat="film", mod_en_cok_saat=3, mod_bitis=BITIS_DOSYA,
        surekli=[KURAL]))
    assert nedenler == []
    assert cfg == {"ad": "film", "en_cok_saat": 3, "bitis": BITIS_DOSYA,
                   "surekli": [TAM_KURAL]}
    assert rutin.MOD_EN_COK_SAAT == 6
    assert (rutin.SUREKLI_VARSAYILAN ==
            {"ust_kademe": 1, "kirli": 35, "temiz": 15})


def test_bozuk_mod_adi_modu_hic_baslatmaz():
    cfg, nedenler = rutin.mod_al(dosya(mod_baslat="Film Modu",
                                       surekli=[KURAL]))
    assert cfg is None and len(nedenler) == 1


def test_bozuk_alt_ekler_guvenli_tarafa_duser():
    """Bozuk sure -> varsayilan (sinirsiz degil); bozuk surekli -> dongu
    yok; bozuk bitis -> bitis adimi yok. Hepsi soylenir."""
    cfg, nedenler = rutin.mod_al(dosya(
        mod_baslat="film", mod_en_cok_saat=1000,
        mod_bitis={"eylemler": "hepsi"},
        surekli=[dict(KURAL, ust_kademe=3), dict(KURAL, ust_kademe=9)]))
    assert cfg == {"ad": "film", "en_cok_saat": 6, "bitis": None,
                   "surekli": []}
    assert len(nedenler) == 3
    for bitis in ({"eylemler": [{"cihaz": "t"}]},
                  {"eylemler": [{"cihaz": "t", "eylem": 5}]},
                  {"eylemler": [{"cihaz": "t", "eylem": "mod"}],
                   "kosul": "aciksa"},
                  {"eylemler": [{"cihaz": "t", "eylem": "mod"}],
                   "kosul": {"t": "belki"}},
                  {"eylemler": [{"cihaz": "t", "eylem": "mod"}], "x": 1},
                  {"eylemler": []}):
        cfg, nedenler = rutin.mod_al(dosya(mod_baslat="film",
                                           mod_bitis=bitis))
        assert cfg["bitis"] is None and len(nedenler) == 1, bitis


def test_mod_bitir_ve_modda_da_kos_yalniz_true_ile():
    assert rutin.mod_bitir_al(dosya(mod_bitir=True)) is True
    assert rutin.modda_da_kos(dosya(modda_da_kos=True)) is True
    for deger in (None, False, 1, "true", "evet", [True]):
        assert rutin.mod_bitir_al(dosya(mod_bitir=deger)) is False
        assert rutin.modda_da_kos(dosya(modda_da_kos=deger)) is False
    # ikisi birden (dosyada): mod_baslat kazanir, rutin modu BITIRMEZ
    assert rutin.mod_bitir_al(dosya(mod_bitir=True,
                                    mod_baslat="film")) is False
    assert rutin.mod_bitir_al("rutin degil") is False


def test_modsuz_mod_anahtarlarini_atar():
    r = dosya(mod_baslat="film", mod_bitis=BITIS_DOSYA, surekli=[KURAL],
              mod_en_cok_saat=3, modda_da_kos=True, kosul={"a": "aciksa"})
    assert rutin.modsuz(r) == dosya(kosul={"a": "aciksa"})
    assert "mod_baslat" in r                    # asil rutin degismez
    assert rutin.modsuz(dosya(mod_bitir=True)) == dosya()


# --- GET bicimi + gidis donus ---

def test_mod_ekleri_get_bicimi_geri_yollanabilir():
    kayit = rutin.dogrula(govde(
        mod_baslat="film", mod_en_cok_saat=4, mod_bitis=BITIS,
        surekli=[KURAL], modda_da_kos=True), BILGILER)
    ekler = rutin.mod_ekleri(kayit)
    assert ekler == {"mod_baslat": "film", "mod_en_cok_saat": 4,
                     "mod_bitis": BITIS, "surekli": [KURAL],
                     "modda_da_kos": True}
    assert rutin.dogrula(govde(**ekler), BILGILER) == kayit
    assert rutin.mod_ekleri(dosya(mod_bitir=True)) == {"mod_bitir": True}


def test_mod_ekleri_bozuk_eki_gostermez():
    assert rutin.mod_ekleri(dosya(mod_baslat="Film Modu", surekli=[KURAL],
                                  mod_bitir="evet")) == {}
    assert rutin.mod_ekleri(dosya(mod_baslat="film", mod_en_cok_saat=-3,
                                  surekli="hepsi")) == {"mod_baslat": "film"}


def test_kaydet_null_mod_eklerini_yazmaz(tmp_path):
    hedef = tmp_path / "rutinler.json"
    rutin.kaydet({"film": dosya(mod_baslat="film", mod_bitis=None,
                                surekli=None, mod_en_cok_saat=None,
                                mod_bitir=None, modda_da_kos=None)}, hedef)
    assert rutin.yukle(hedef) == {"film": dosya(mod_baslat="film")}
