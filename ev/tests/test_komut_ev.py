import pytest

from ev import komut_ev

CIHAZLAR = {
    "salon_isik": {"ad": "Salon ışığı", "takma_adlar": ["avize"],
                   "oda": "salon", "tur": "isik", "surucu": "wiz"},
    "gece_lambasi": {"ad": "Gece lambası", "takma_adlar": [],
                     "oda": "yatak", "tur": "isik", "surucu": "yeelight"},
    "klima": {"ad": "Klima", "takma_adlar": [], "oda": "salon",
              "tur": "klima", "surucu": "smartthings"},
    "soundbar": {"ad": "Soundbar", "takma_adlar": ["hoparlör"],
                 "oda": "salon", "tur": "soundbar", "surucu": "smartthings"},
    "supurge": {"ad": "Süpürge", "takma_adlar": [], "oda": "salon",
                "tur": "supurge", "surucu": "dreame"},
    "tv": {"ad": "Televizyon", "takma_adlar": ["tv"], "oda": "salon",
           "tur": "tv", "surucu": "smartthings"},
}
RUTINLER = [("iyi_geceler", ["iyi geceler", "good night"])]


def _esle(metin):
    return komut_ev.eslestir(metin, CIHAZLAR, RUTINLER)


def test_cihaz_adiyla_kapat():
    assert _esle("salon ışığını kapat") == {
        "tur": "eylem", "cihazlar": ["salon_isik"],
        "eylem": "kapat", "deger": None}


def test_takma_adla_ac():
    assert _esle("avizeyi aç")["cihazlar"] == ["salon_isik"]


def test_oda_ve_tur_ile_coklu():
    s = _esle("salondaki ışıkları kapat")
    assert s["cihazlar"] == ["salon_isik"]


def test_yalniz_tur_tum_isiklar():
    s = _esle("ışıkları kapat")
    assert sorted(s["cihazlar"]) == ["gece_lambasi", "salon_isik"]


def test_yumusamis_tur_tum_isiklar():
    s = _esle("ışığı kapat")
    assert sorted(s["cihazlar"]) == ["gece_lambasi", "salon_isik"]
    assert s["eylem"] == "kapat"


def test_yumusamis_tur_oda_ile_daralir():
    s = _esle("yataktaki ışığı aç")
    assert s["cihazlar"] == ["gece_lambasi"]
    assert s["eylem"] == "ac"


def test_sesi_kis_soundbara_gider():
    s = _esle("sesi kıs")
    assert s == {"tur": "eylem", "cihazlar": ["soundbar"],
                 "eylem": "ses_kis", "deger": None}


def test_klimayi_degere_ayarla():
    s = _esle("klimayı 24 yap")
    assert s == {"tur": "eylem", "cihazlar": ["klima"],
                 "eylem": "sicaklik_ayarla", "deger": 24}


def test_supur_supurgeye_gider():
    assert _esle("odayı süpür")["cihazlar"] == ["supurge"]


def test_rutin_tetigi():
    assert _esle("iyi geceler") == {"tur": "rutin", "ad": "iyi_geceler"}
    assert _esle("good night")["ad"] == "iyi_geceler"


def test_olumsuzlama_eslesmez():
    assert _esle("ışığı açma") is None
    assert _esle("klimayı kapatma") is None


def test_uzun_cumle_eslesmez():
    assert _esle(
        "dün akşam salondaki ışıkları kapatmayı tamamen unutmuşum") is None


def test_tv_adiyla_kapat():
    assert _esle("televizyonu kapat")["cihazlar"] == ["tv"]


def test_tek_harfli_kelime_cihaz_tutmaz():
    # STT parcasi "t" -> "tv" takma adini tutmamali (fiziksel yan etki riski).
    assert _esle("t aç") is None
    assert _esle("s kapat") is None


def test_alakasiz_metin_none():
    assert _esle("bugün hava çok güzel") is None
    assert _esle("") is None
    assert komut_ev.eslestir(None, CIHAZLAR, RUTINLER) is None


def test_hava_temizleyici_tur_koku():
    cihazlar = dict(CIHAZLAR)
    cihazlar["temizleyici"] = {"ad": "Hava temizleyici", "takma_adlar": [],
                               "oda": "salon", "tur": "temizleyici",
                               "surucu": "miio"}
    s = komut_ev.eslestir("temizleyiciyi aç", cihazlar, RUTINLER)
    assert s["cihazlar"] == ["temizleyici"]


def test_kahve_yap_ve_pisir():
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    for cumle in ("kahve yap", "kahve pişir"):
        s = komut_ev.eslestir(cumle, cihazlar, RUTINLER)
        assert s["eylem"] == "kahve_yap", cumle
        assert s["cihazlar"] == ["kahve"]


def test_bare_kahve_eslesmez():
    # "kahve" tek basina bir eylem tetiklememeli — sadece "kahve yap"/
    # "kahve pisir" gibi acik komut kaliplariyla eslesmeli. Bu cumleler
    # gunluk konusmada kahveden bahseder ama komut degildir.
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    for cumle in ("kahve içtim", "kahve bitmiş", "kahve makinesi bozuk",
                  "kahve ister misin", "kahve çok güzeldi",
                  "kahve sever misin", "kahve içmek istiyorum",
                  "sabah kahve içtim", "kahve kalmamış", "bir kahve alayım",
                  "kahve nerede", "kahve molası", "kahve içelim mi"):
        assert komut_ev.eslestir(cumle, cihazlar, RUTINLER) is None, cumle


def test_kahve_olumsuzlama_eslesmez():
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    for cumle in ("kahve yapma", "kahve pişirme"):
        assert komut_ev.eslestir(cumle, cihazlar, RUTINLER) is None, cumle


def test_kahve_cekimli_formlar_eslesmez():
    # FRAZLAR ("kahve", "yap") tam esitlik arar, on-ek degil — Turkce
    # coker her cekimli fiil formunu "yap" kokune ekler (yaptim, yapmak,
    # yapan, yaparken, yapmayi...). Bu testler o tam-esitlik kuralinin
    # yuk tasiyan ozelligini kilitler: on-ek eslesmesine gevsetilirse
    # (orn. .startswith("yap")) bu cumlelerin hepsi yanlislikla kahve
    # makinesini tetikler.
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    for cumle in ("kahve yaptım", "kahve yapmak istiyorum", "kahve yapan kim",
                  "kahve yaparken", "kahve yapmayı sevmem"):
        assert komut_ev.eslestir(cumle, cihazlar, RUTINLER) is None, cumle


def test_bare_yap_kahve_makinesini_tetiklemez():
    # "yap" fiili kahve baglaminda gecmiyorsa kahve makinesi calismamali
    # (yanlis pozitif: fiziksel cihaz calistirma riski).
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    for cumle in ("yemek yap", "spor yap", "plan yap", "toplantı yap",
                  "alışveriş yap", "temizlik yap", "ödevini yap",
                  "yürüyüş yap", "yap"):
        assert komut_ev.eslestir(cumle, cihazlar, RUTINLER) is None, cumle


def test_klimayi_yap_karisik_aday_eslesmez():
    # Bir adaydan hedef (klima), baska adaydan eylem (kahve_yap) alinip
    # birlestirilmemeli — surucu katmaninda KeyError'a yol acar.
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    assert komut_ev.eslestir("klimayı yap", cihazlar, RUTINLER) is None


def test_kahve_frazi_baska_cihaz_adiyla_karismaz():
    # FRAZLAR ("kahve", "yap") tek_tur="kahve" tasiyor — cumlede baska bir
    # cihaz adi/turu gecse bile hedef HER ZAMAN kahve makinesi olmali.
    # _hedef_bul'un genel adim/tur taramasina dusmemeli (bkz. dosya basindaki
    # not, satir 19-25): aksi halde "tv kapat kahve yap" hedefi "tv" olur ve
    # surucu katmaninda KeyError'a yol acar (tv'nin kahve_yap'i yok).
    cihazlar = dict(CIHAZLAR)
    cihazlar["kahve"] = {"ad": "Kahve makinesi", "takma_adlar": [],
                         "oda": "mutfak", "tur": "kahve",
                         "surucu": "homeconnect_yerel"}
    s = komut_ev.eslestir("tv kapat kahve yap", cihazlar, RUTINLER)
    assert s["eylem"] == "kahve_yap"
    assert s["cihazlar"] == ["kahve"]

    s2 = komut_ev.eslestir("kahve yap ve ışıkları kapat", cihazlar, RUTINLER)
    assert s2["eylem"] == "kahve_yap"
    assert s2["cihazlar"] == ["kahve"]


# --- Soundbar'siz ev: ses TV'nindir ---

YALNIZ_TV = {"tv": {"ad": "Televizyon", "takma_adlar": ["tv", "televizyonu"],
                    "oda": "salon", "tur": "tv", "surucu": "webos"}}


def _tv_esle(metin):
    return komut_ev.eslestir(metin, YALNIZ_TV, RUTINLER)


def test_soundbar_yoksa_sesi_kis_tvye_gider():
    assert _tv_esle("sesi kıs") == {"tur": "eylem", "cihazlar": ["tv"],
                                    "eylem": "ses_kis", "deger": None}
    assert _tv_esle("sesi yükselt")["eylem"] == "ses_yukselt"


def test_sesi_kapat_tvyi_KAPATMAZ_sessize_alir():
    # "kapat" kelimesi TV'yi kapatirdi — gercek ve sinir bozucu yan etki.
    for cumle in ("sesi kapat", "televizyonun sesini kapat"):
        assert _tv_esle(cumle) == {"tur": "eylem", "cihazlar": ["tv"],
                                   "eylem": "sessiz", "deger": None}, cumle


def test_sesi_ac_tvyi_uyandirmaz_sesi_acar():
    assert _tv_esle("sesi aç") == {"tur": "eylem", "cihazlar": ["tv"],
                                   "eylem": "sesi_ac", "deger": None}


def test_tv_ac_kapat_degismedi():
    assert _tv_esle("televizyonu kapat")["eylem"] == "kapat"
    assert _tv_esle("televizyonu aç")["eylem"] == "ac"


def test_soundbar_varken_ses_davranisi_eskisi_gibi():
    # Soundbar kayitliyken "sesi kapat" yine soundbar'i kapatir (eski tasarim).
    assert _esle("sesi kapat") == {"tur": "eylem", "cihazlar": ["soundbar"],
                                   "eylem": "kapat", "deger": None}


# --- ses duzeyi: "sesi 15 yap" klima sicakligi sanilmasin ---

_TV_EVI = {"tv": {"ad": "Televizyon", "takma_adlar": ["tv", "televizyonu"],
                  "oda": "salon", "tur": "tv"}}


def test_sesi_sayiya_ayarla_tv_ses_eylemi_olur():
    for cumle in ("Televizyonun sesini 15 yap.", "sesi 15'e getir",
                  "ses 20 olsun", "televizyonun sesini 15'e ayarla"):
        sonuc = komut_ev.eslestir(cumle, _TV_EVI)
        assert sonuc is not None, cumle
        assert sonuc["eylem"] == "ses" and sonuc["cihazlar"] == ["tv"], cumle
    assert komut_ev.eslestir("sesi 15 yap", _TV_EVI)["deger"] == 15


def test_sayili_yap_baska_ture_sicaklik_gondermez():
    # ses kelimesi yok, hedef TV: klima sicakligi TV'ye gitmemeli.
    assert komut_ev.eslestir("televizyonu 15 yap", _TV_EVI) is None


# --- cok lambali ev: ad eslesmesi tutmazsa komut BUTUN isiklara gider ---

_ISIKLI_EV = {
    "tv": {"ad": "Televizyon", "takma_adlar": ["tv"], "oda": "salon", "tur": "tv"},
    "tv_sol": {"ad": "TV solu ışığı", "takma_adlar": ["sol ışık", "sol lamba"],
               "oda": "salon", "tur": "isik"},
    "tv_sag": {"ad": "TV sağı ışığı", "takma_adlar": ["sağ ışık", "sağ lamba"],
               "oda": "salon", "tur": "isik"},
    "iris": {"ad": "Iris", "takma_adlar": ["iris"], "oda": "salon", "tur": "isik"},
}


def test_takma_ad_unsuz_yumusamasiyla_da_eslesir():
    for cumle, hedef in (("Sol ışığı kapat.", ["tv_sol"]),
                         ("sağ ışığı aç", ["tv_sag"]),
                         ("sol lambayı kapat", ["tv_sol"]),
                         ("İris'i kapat", ["iris"])):
        sonuc = komut_ev.eslestir(cumle, _ISIKLI_EV)
        assert sonuc and sonuc["cihazlar"] == hedef, (cumle, sonuc)
    hepsi = komut_ev.eslestir("ışıkları kapat", _ISIKLI_EV)
    assert hepsi["cihazlar"] == ["iris", "tv_sag", "tv_sol"]


def test_isiklari_kis_ses_kisma_sanilmaz():
    # Eskiden None'di (LLM'e dusuyordu); artik isigin kendi adim eylemi.
    # Degismeyen kural: asla ses_kis olmaz, asla TV'ye gitmez.
    sonuc = komut_ev.eslestir("ışıkları kıs", _ISIKLI_EV)
    assert sonuc == {"tur": "eylem", "cihazlar": ["iris", "tv_sag", "tv_sol"],
                     "eylem": "parlaklik_kis", "deger": None}
    assert komut_ev.eslestir("sesi kıs", _ISIKLI_EV) == {
        "tur": "eylem", "cihazlar": ["tv"], "eylem": "ses_kis", "deger": None}


# --- isik: parlaklik / renk / renk sicakligi ---
# Bu adlar eslesme hatalarini yakalar ("TV solu ışığı" icinde "tv" var,
# "Yellow"un takma adi "sarı lamba" ve "sarı" ayni zamanda bir renk).

EV = {
    "tv": {"ad": "Televizyon", "takma_adlar": ["tv", "televizyonu"],
           "oda": "salon", "tur": "tv"},
    "tv_sol": {"ad": "TV solu ışığı", "takma_adlar": ["sol ışık", "sol lamba"],
               "oda": "salon", "tur": "isik"},
    "tv_sag": {"ad": "TV sağı ışığı", "takma_adlar": ["sağ ışık", "sağ lamba"],
               "oda": "salon", "tur": "isik"},
    "ayna": {"ad": "Mirror", "takma_adlar": ["mirror", "miror", "ayna",
                                             "ayna ışığı", "ayna lambası"],
             "oda": "salon", "tur": "isik"},
    "hue_iris": {"ad": "Iris", "takma_adlar": ["iris", "ayris", "ayrıs",
                                               "ayrış", "airis", "ayriz"],
                 "oda": "salon", "tur": "isik"},
    "yellow": {"ad": "Yellow", "takma_adlar": ["yellow", "yelov", "yelo",
                                               "sarı lamba"],
               "oda": "salon", "tur": "isik"},
}
LAMBALAR = ["ayna", "hue_iris", "tv_sag", "tv_sol", "yellow"]


def _ev(metin, cihazlar=EV):
    return komut_ev.eslestir(metin, cihazlar, RUTINLER)


def _beklenen(cihazlar, eylem, deger=None):
    return {"tur": "eylem", "cihazlar": cihazlar, "eylem": eylem,
            "deger": deger}


@pytest.mark.parametrize("cumle,cihazlar,deger", [
    ("sol ışığı yüzde 30 yap", ["tv_sol"], 30),
    ("Sol ışığı %30 yap.", ["tv_sol"], 30),
    ("sol ışığı 30 yap", ["tv_sol"], 30),
    ("sağ lambayı yüzde 80'e getir", ["tv_sag"], 80),
    ("Iris'in parlaklığını 50 yap", ["hue_iris"], 50),
    ("İris'in parlaklığını yüzde 50 yap", ["hue_iris"], 50),
    ("Yellow'nun parlaklığını 40'a düşür", ["yellow"], 40),
    ("Mirror'ı yüzde 1 yap", ["ayna"], 1),
    ("ayna ışığı yüzde 100 olsun", ["ayna"], 100),
    ("TV solu ışığını yüzde 30 yap", ["tv_sol"], 30),
    ("ışıkları yüzde 50 yap", LAMBALAR, 50),
    ("bütün ışıkları yüzde 50 yap", LAMBALAR, 50),
    ("tüm lambaları 20'ye indir", LAMBALAR, 20),
    ("salondaki ışıkları yüzde 60 yap", LAMBALAR, 60),
    ("ışıkların parlaklığını 70 yap", LAMBALAR, 70),
])
def test_parlaklik_sayiyla(cumle, cihazlar, deger):
    assert _ev(cumle) == _beklenen(cihazlar, "parlaklik", deger), cumle


@pytest.mark.parametrize("cumle,cihazlar,eylem", [
    ("Mirror'ı kıs", ["ayna"], "parlaklik_kis"),
    ("Miror'u biraz kıs", ["ayna"], "parlaklik_kis"),
    ("Miro'yu kıs", ["ayna"], "parlaklik_kis"),     # yarim duyulan ad
    ("ayna lambasını kıs", ["ayna"], "parlaklik_kis"),
    ("Iris'in parlaklığını azalt", ["hue_iris"], "parlaklik_kis"),
    ("sarı lambayı kıs", ["yellow"], "parlaklik_kis"),
    ("TV solu ışığını kıs", ["tv_sol"], "parlaklik_kis"),
    ("ışıkları kıs", LAMBALAR, "parlaklik_kis"),
    ("ışıkları biraz kıs", LAMBALAR, "parlaklik_kis"),
    ("lütfen bütün ışıkları kıs", LAMBALAR, "parlaklik_kis"),
    ("ışıkları biraz kapat", LAMBALAR, "parlaklik_kis"),
    ("ışıkları biraz aç", LAMBALAR, "parlaklik_yukselt"),
    ("ışıkları parlat", LAMBALAR, "parlaklik_yukselt"),
    ("Iris'i biraz aç", ["hue_iris"], "parlaklik_yukselt"),
    ("sol ışığın parlaklığını artır", ["tv_sol"], "parlaklik_yukselt"),
    ("Yellow'u yükselt", ["yellow"], "parlaklik_yukselt"),
])
def test_parlaklik_adimi(cumle, cihazlar, eylem):
    assert _ev(cumle) == _beklenen(cihazlar, eylem), cumle


@pytest.mark.parametrize("cumle,cihazlar,renk", [
    ("Yellow'u kırmızı yap", ["yellow"], "#ff0000"),
    ("Iris'i mavi yap", ["hue_iris"], "#0000ff"),
    ("İris'in rengini maviye çevir", ["hue_iris"], "#0000ff"),
    ("Mirror yeşil olsun", ["ayna"], "#00ff00"),
    ("sol ışığı mor yap", ["tv_sol"], "#8000ff"),
    ("ışıkları kırmızı yap", LAMBALAR, "#ff0000"),
    ("tüm lambaları turuncu yap", LAMBALAR, "#ff8000"),
    ("bütün ışıkları pembe yap", LAMBALAR, "#ff3399"),
    # "sarı" hem renk hem "sarı lamba" takma adinin kelimesi:
    ("sarı lambayı kırmızı yap", ["yellow"], "#ff0000"),
    ("sarı lambayı sarı yap", ["yellow"], "#ffff00"),
    ("lambaları sarı yap", LAMBALAR, "#ffff00"),
    ("Iris'i sarı yap", ["hue_iris"], "#ffff00"),
])
def test_renk(cumle, cihazlar, renk):
    assert _ev(cumle) == _beklenen(cihazlar, "renk", renk), cumle


def test_renk_tablosu_surucunun_kabul_ettigi_bicimde():
    from ev import isik
    for ad, deger in komut_ev.RENKLER.items():
        assert isik.renk_coz(deger) == isik.hex_coz(deger), ad  # tam ton
        assert ad == komut_ev._indir(ad) and ad.isalpha(), ad
    assert set(komut_ev._RENK_BICIMLERI.values()) == set(
        komut_ev.RENKLER.values())
    # Ingilizce renk adi yok: "yellow" bir lambanin adi.
    assert not {"yellow", "red", "blue", "green"} & set(
        komut_ev._RENK_BICIMLERI)


@pytest.mark.parametrize("cumle,cihazlar,kelvin", [
    ("ışıkları sıcak beyaz yap", LAMBALAR, 2700),
    ("ışıkları soğuk beyaz yap", LAMBALAR, 6500),
    ("ışıkları beyaz yap", LAMBALAR, 4000),
    ("Iris'i sıcak beyaz yap", ["hue_iris"], 2700),
    ("sarı lambayı soğuk beyaza çevir", ["yellow"], 6500),
    ("Mirror beyaz olsun", ["ayna"], 4000),
])
def test_renk_sicakligi(cumle, cihazlar, kelvin):
    assert _ev(cumle) == _beklenen(cihazlar, "renk_sicakligi", kelvin), cumle


@pytest.mark.parametrize("cumle,eylem", [
    ("ışıkları aç", "ac"), ("ışıkları kapat", "kapat"),
    ("bütün ışıkları kapat", "kapat"), ("tüm lambaları aç", "ac"),
    ("lambaları kapat", "kapat"), ("tüm ışıkları kapat", "kapat"),
])
def test_butun_lambalar_ac_kapat_yalniz_lambalara_gider(cumle, eylem):
    assert _ev(cumle) == _beklenen(LAMBALAR, eylem), cumle


def test_toplu_isik_komutu_asla_baska_ture_gitmez():
    # Klima, soundbar, temizleyici, kahve makinesi de olan evde.
    ev = dict(EV, **{k: v for k, v in CIHAZLAR.items()
                     if k in ("klima", "soundbar", "supurge")})
    for cumle in ("ışıkları aç", "ışıkları kapat", "bütün ışıkları kapat",
                  "tüm lambaları aç", "ışıkları yüzde 50 yap", "ışıkları kıs",
                  "ışıkları biraz aç", "ışıkları kırmızı yap",
                  "ışıkları sıcak beyaz yap"):
        sonuc = komut_ev.eslestir(cumle, ev, RUTINLER)
        assert sonuc and sonuc["cihazlar"] == LAMBALAR, (cumle, sonuc)


def test_adi_gecen_lamba_asla_butun_lambalara_gitmez():
    for cumle, hedef in (
            ("sol ışığı kıs", ["tv_sol"]), ("sağ ışığı kıs", ["tv_sag"]),
            ("sol ışığı kırmızı yap", ["tv_sol"]),
            ("sağ ışığı sıcak beyaz yap", ["tv_sag"]),
            ("ayna ışığını yüzde 20 yap", ["ayna"]),
            ("Iris ışığını kıs", ["hue_iris"]),
            ("ayris'i kıs", ["hue_iris"])):
        assert _ev(cumle)["cihazlar"] == hedef, cumle


@pytest.mark.parametrize("cumle", [
    # taninmayan lamba adi / niteleyici: butun lambalara GITMEZ
    "koridor ışığını kıs", "mutfak ışığını yüzde 30 yap",
    "mutfaktaki ışıkları kıs", "sarı ışıkları kıs", "orta lambayı mavi yap",
    "büyük ışığı kırmızı yap", "üst ışıkları sıcak beyaz yap",
    # olumsuzlama
    "ışıkları kısma", "Mirror'ı kısma", "Iris'i mavi yapma",
    "ışıkları yüzde 30 yapma", "ışıkları kırmızı yapma lütfen",
    "Iris'i değil Mirror'ı kıs", "sakın ışıkları kısma",
    # komut degil / eksik
    "ışıklar kırmızı", "kırmızı yap", "mavi yap bakalım", "yüzde 30 yap",
    "30 yap", "ışıklar çok parlak", "kırmızı ışıkta geçtim",
    "ışık hızı yüzde 30 arttı", "sarı lambayı yap", "ışıkları yap",
    # ("ışıkları kısar mısın" artik parlaklik_kis: rica bicimi, bkz.
    # test_komut_ev_bicimler.py)
    "Iris çok güzel yanıyor", "ışıkları kıstım",
    # sayi araligi / belirsiz sayi
    "ışıkları 500 yap", "ışıkları yüzde 0 yap", "ışığı 3000 kelvin yap",
    "Iris'i 50 kelvin yap", "ışıkları 20 30 yap", "ışıkları yüzde 30 kıs",
    "ışıkları yüzde 20 artır", "ışıkları yüzde 50 kırmızı yap",
    "ışıkları 5 dakika kıs",
    # ses gecen cumle isik komutu olmaz
    "Iris'in sesini 15 yap", "ışıkların sesini kıs",
    # isik olmayan hedef
    "televizyonu kırmızı yap", "televizyonu 15 yap", "tv yüzde 30 yap",
    "televizyonu parlat",
])
def test_isik_yakin_iskalar_eslesmez(cumle):
    assert _ev(cumle) is None, cumle


def test_sesi_sayiya_ayarla_lambaya_ya_da_klimaya_gitmez():
    assert _ev("sesi 15 yap") == _beklenen(["tv"], "ses", 15)
    assert _ev("televizyonun sesini 15 yap") == _beklenen(["tv"], "ses", 15)
    # TV'siz, yalniz lambali evde de lambaya dusmez.
    lambali = {k: v for k, v in EV.items() if k != "tv"}
    for cumle in ("sesi 15 yap", "sesi kıs", "sesi yükselt", "sesi kapat",
                  "kıs", "yükselt", "15 yap", "parlat"):
        assert komut_ev.eslestir(cumle, lambali, RUTINLER) is None, cumle
    # Klimali evde "sesi 15 yap" sicaklik olmaz; "klimayı 24 yap" degismedi.
    assert _esle("sesi 15 yap")["eylem"] == "ses"
    assert _esle("klimayı 24 yap") == _beklenen(["klima"], "sicaklik_ayarla",
                                                24)
    assert _esle("salon ışığını 24 yap") == _beklenen(["salon_isik"],
                                                      "parlaklik", 24)


def test_isik_gecen_kis_cumlesi_asla_ses_komutu_olmaz():
    # Isik yolu aciklayamadigi kelime yuzunden eslesmese bile cumle genel
    # "kıs" kuralina dusup TV sesini kismamali: lamba adi/isik kelimesi
    # gecen cumlede hedef lambadir, ses eylemi ona uymaz -> None (LLM).
    for cumle in ("Mirror'ı iyice kıs", "ışıkları iyice kıs",
                  "koridor ışığını kıs", "sarı ışıkları kıs",
                  "ışıkları yüzde 30 kıs", "Iris'i hemen yükselt"):
        assert _ev(cumle) is None, cumle


def test_ses_ve_tv_komutlari_isik_yolundan_etkilenmedi():
    assert _ev("sesi kıs") == _beklenen(["tv"], "ses_kis")
    assert _ev("sesi yükselt") == _beklenen(["tv"], "ses_yukselt")
    assert _ev("televizyonu kıs") == _beklenen(["tv"], "ses_kis")
    assert _ev("kıs") == _beklenen(["tv"], "ses_kis")
    assert _ev("televizyonu kapat") == _beklenen(["tv"], "kapat")
    assert _ev("sesi kapat") == _beklenen(["tv"], "sessiz")


def test_daha_ozel_ad_kazanir_tv_solu_isigi_tvyi_tutmaz():
    # "TV solu ışığı" adinda "tv" var: eskiden televizyon da hedef oluyordu
    # ("TV solu ışığını kapat" TV'yi de kapatirdi).
    for cumle, eylem in (("TV solu ışığını kapat", "kapat"),
                         ("tv sağı ışığını aç", "ac")):
        sonuc = _ev(cumle)
        assert sonuc["eylem"] == eylem
        assert sonuc["cihazlar"] in (["tv_sol"], ["tv_sag"]), cumle
        assert "tv" not in sonuc["cihazlar"], cumle
    # Ayri ayri adi gecen iki cihaz yine ikisi de hedef.
    assert _ev("televizyonu ve sol ışığı kapat")["cihazlar"] == ["tv",
                                                                 "tv_sol"]
    assert _ev("sol ışığı ve sağ ışığı kapat")["cihazlar"] == ["tv_sag",
                                                               "tv_sol"]


def test_bos_takma_ad_her_seyi_tutmaz():
    ev = dict(EV, yellow=dict(EV["yellow"], takma_adlar=["", "  "]))
    assert _ev("Mirror'ı kıs", ev)["cihazlar"] == ["ayna"]
    assert _ev("Mirror'ı kapat", ev)["cihazlar"] == ["ayna"]


# --- robot supurge: baslat / duraklat / durdur / sarja gonder ---

@pytest.mark.parametrize("cumle,eylem", [
    ("süpürgeyi başlat", "supur"),
    ("süpürgeyi çalıştır", "supur"),
    ("süpürge çalışsın", "supur"),
    ("robot süpürgeyi başlat", "supur"),
    ("Süpürgeyi lütfen başlat.", "supur"),
    ("süpürgeyi devam ettir", "devam"),
    ("süpürgeyi duraklat", "duraklat"),
    ("süpürgeyi beklet", "duraklat"),
    ("süpürgeyi durdur", "durdur"),
    ("süpürge dursun", "durdur"),
    ("süpürgeyi şarja gönder", "sarja_gonder"),
    ("süpürgeyi istasyona gönder", "sarja_gonder"),
    ("süpürgeyi şarj istasyonuna gönder", "sarja_gonder"),
    ("süpürgeyi yerine yolla", "sarja_gonder"),
    ("süpürge istasyonuna dönsün", "sarja_gonder"),
    ("süpürgeyi geri çağır", "sarja_gonder"),
    ("süpürgeyi şarj et", "sarja_gonder"),
])
def test_supurge_komutlari(cumle, eylem):
    assert _esle(cumle) == {"tur": "eylem", "cihazlar": ["supurge"],
                            "eylem": eylem, "deger": None}


def test_supurge_eski_supur_fiili_degismedi():
    assert _esle("odayı süpür") == {"tur": "eylem", "cihazlar": ["supurge"],
                                    "eylem": "supur", "deger": None}
    assert _esle("süpürgeyi kapat")["eylem"] == "kapat"   # genel yol, eskisi


@pytest.mark.parametrize("cumle", [
    # supurge anilmadan bu fiiller HICBIR SEYE eslesmez (TV / film
    # cumleleri TV'nin oynatma yoluna gider: test_supurge_fiili_tvde_...)
    "başlat", "durdur", "duraklat", "şarja gönder", "müziği durdur",
    "şarkıyı duraklat", "geri gönder", "soundbarı durdur",
    "klimayı çalıştır", "ışıkları başlat",
    # olumsuz bicimler
    "süpürgeyi başlatma", "süpürgeyi durdurma", "süpürgeyi şarja gönderme",
    # celisen / aciklanamayan
    "süpürgeyi başlat sonra durdur", "süpürgeyi yarın başlat",
    "süpürgeyi mutfakta başlat", "süpürgeyi 5 dakika beklet",
    "süpürgeyi gönder", "süpürgeyi şarja",
    "süpürge ne zaman dursun",
])
def test_supurge_komutu_eslesmeyenler(cumle):
    assert _esle(cumle) is None


@pytest.mark.parametrize("cumle,eylem", [
    # Hedef supurge DEGIL, TV; "durdur" TV'de duraklat'tir (stop degil).
    ("filmi başlat", "oynat"), ("videoyu durdur", "duraklat"),
    ("televizyonu durdur", "duraklat"), ("televizyonu duraklat", "duraklat"),
])
def test_supurge_fiili_tvde_oynatma_komutu_olur(cumle, eylem):
    assert _esle(cumle) == {"tur": "eylem", "cihazlar": ["tv"],
                            "eylem": eylem, "deger": None}


def test_supurge_kayitli_degilse_eslesmez():
    cihazlar = {k: v for k, v in CIHAZLAR.items() if k != "supurge"}
    for cumle in ("süpürgeyi başlat", "süpürgeyi şarja gönder"):
        assert komut_ev.eslestir(cumle, cihazlar, RUTINLER) is None


def test_supurge_takma_adla_ve_odayla():
    cihazlar = dict(CIHAZLAR)
    cihazlar["supurge"] = dict(CIHAZLAR["supurge"], takma_adlar=["dreame"],
                               ad="Koridor süpürgesi", oda="koridor")
    cihazlar["supurge_ust"] = {"ad": "Üst kat süpürgesi", "takma_adlar": [],
                               "oda": "yatak", "tur": "supurge",
                               "surucu": "dreame"}
    def esle(cumle):
        return komut_ev.eslestir(cumle, cihazlar, RUTINLER)
    assert esle("dreame'i başlat")["cihazlar"] == ["supurge"]
    assert esle("süpürgeleri durdur")["cihazlar"] == ["supurge",
                                                      "supurge_ust"]
    assert esle("yataktaki süpürgeyi başlat")["cihazlar"] == ["supurge_ust"]
    assert esle("üst kat süpürgesini şarja gönder") == {
        "tur": "eylem", "cihazlar": ["supurge_ust"],
        "eylem": "sarja_gonder", "deger": None}


def test_supurge_komutu_baska_turleri_etkilemez():
    # TV / soundbar / isik davranisi ayni: bu cumleler eskisi gibi
    assert _esle("sesi kıs")["cihazlar"] == ["soundbar"]
    assert _esle("sesi 15 yap") == {"tur": "eylem", "cihazlar": ["soundbar"],
                                    "eylem": "ses", "deger": 15}
    assert _esle("televizyonu kapat")["cihazlar"] == ["tv"]
    assert sorted(_esle("ışıkları kapat")["cihazlar"]) == [
        "gece_lambasi", "salon_isik"]
    assert _esle("klimayı 24 yap")["eylem"] == "sicaklik_ayarla"


# --- hava temizleyici: mod (metin degerli) + fan hizi ---

TEMIZLEYICILI = dict(CIHAZLAR, **{
    "temizleyici_salon": {"ad": "Salon hava temizleyici", "takma_adlar": [],
                          "oda": "salon", "tur": "temizleyici",
                          "surucu": "miio"},
    "temizleyici_yatak": {"ad": "Yatak odası hava temizleyici",
                          "takma_adlar": [], "oda": "yatak",
                          "tur": "temizleyici", "surucu": "miio"}})
IKISI = ["temizleyici_salon", "temizleyici_yatak"]


def _tesle(metin):
    return komut_ev.eslestir(metin, TEMIZLEYICILI, RUTINLER)


@pytest.mark.parametrize("cumle,mod", [
    ("temizleyiciyi uyku moduna al", "uyku"),
    ("temizleyiciyi otomatiğe al", "otomatik"),
    ("temizleyiciyi otomatik moda al", "otomatik"),
    ("temizleyiciyi gece moduna geçir", "uyku"),
    ("temizleyiciyi sessize al", None),             # "ses": soundbar da
    ("hava temizleyiciyi favori moda getir", "favori"),
    ("temizleyici elle modda çalışsın", None),      # "modda" taninmaz
    ("temizleyiciyi elle moda al", "elle"),
    ("temizleyicinin uyku modunu aç", "uyku"),
    ("Temizleyiciyi lütfen uyku moduna al.", "uyku"),
])
def test_temizleyici_mod(cumle, mod):
    sonuc = _tesle(cumle)
    if mod is None:
        assert sonuc is None
    else:
        assert sonuc == {"tur": "eylem", "cihazlar": IKISI, "eylem": "mod",
                         "deger": mod}


def test_temizleyici_mod_odayla_ve_adla():
    assert _tesle("yataktaki temizleyiciyi uyku moduna al") == {
        "tur": "eylem", "cihazlar": ["temizleyici_yatak"], "eylem": "mod",
        "deger": "uyku"}
    assert _tesle("yatak odasındaki temizleyiciyi uyku moduna al")[
        "cihazlar"] == ["temizleyici_yatak"]
    assert _tesle("salon hava temizleyiciyi otomatiğe al")["cihazlar"] == [
        "temizleyici_salon"]


def test_temizleyici_mod_degeri_surucunun_kabul_ettigi_ad():
    from ev.suruculer import miio
    kabul = set(miio.MOD_ETIKETLERI)
    assert set(komut_ev.TEMIZLEYICI_MODLARI.values()) <= kabul


@pytest.mark.parametrize("cumle,deger", [
    ("temizleyicinin fan hızını 2 yap", 2),
    ("temizleyicinin hızını 3 yap", 3),
    ("temizleyici fan hızı 1 olsun", 1),
    ("temizleyicinin fanını 2 ye getir", 2),
])
def test_temizleyici_fan_hizi(cumle, deger):
    assert _tesle(cumle) == {"tur": "eylem", "cihazlar": IKISI,
                             "eylem": "fan_hizi", "deger": deger}


@pytest.mark.parametrize("cumle", [
    # hedef temizleyici degil / hedef yok
    "uyku moduna al", "otomatiğe al", "fan hızını yap", "fan hızını 2 yap",
    "klimanın fan hızını 2 yap", "klimayı hızlıca 2 yap",
    "klimayı uyku moduna al", "klimanın fan hızını otomatiğe al",
    "televizyonu sessize al", "ışıkları otomatiğe al",
    # eksik / celisen / aciklanamayan
    "temizleyiciyi uyku", "temizleyici uyku modunda mı",
    "temizleyiciyi uyku ya da otomatik moda al",
    "temizleyiciyi turbo moduna al", "temizleyiciyi yarın uyku moduna al",
    "temizleyicinin fan hızını yükselt", "temizleyiciyi 2 yap",
    "temizleyicinin favori hızını 5 yap",
    "temizleyicinin fan hızını 2 3 yap",
    # olumsuz
    "temizleyiciyi uyku moduna alma",
])
def test_temizleyici_komutu_eslesmeyenler(cumle):
    assert _tesle(cumle) is None


def test_fan_hizi_cumlesi_klima_sicakligi_olmaz():
    # Eskiden "yap" + sayi genel yoldan klimaya SICAKLIK olarak gidiyordu
    # (2 -> 16 °C). Temizleyicisiz evde de eslesmez.
    for cumle in ("fan hızını 2 yap", "klimanın fan hızını 2 yap",
                  "klimanın hızını 3 yap"):
        assert _esle(cumle) is None, cumle
        assert _tesle(cumle) is None, cumle
    # sicaklik cumlesi ayni
    assert _esle("klimayı 24 yap")["eylem"] == "sicaklik_ayarla"
    assert _tesle("klimayı 24 dereceye getir") == _esle(
        "klimayı 24 dereceye getir")


def test_temizleyici_modunu_kapat_cihazi_kapatmaz():
    # Genel yola dusseydi "kapat" temizleyiciyi KAPATIRDI; sohbete gider.
    assert _tesle("temizleyicinin uyku modunu kapat") is None
    # modsuz kapat/ac eskisi gibi
    assert _tesle("temizleyiciyi kapat") == {
        "tur": "eylem", "cihazlar": IKISI, "eylem": "kapat", "deger": None}
    assert _tesle("temizleyiciyi aç")["eylem"] == "ac"


def test_temizleyici_yolu_baska_turleri_etkilemez():
    # "gece" / "sessiz" mod kelimeleri baska cihazlarin cumlelerini bozmaz
    assert _tesle("gece lambasını aç") == {
        "tur": "eylem", "cihazlar": ["gece_lambasi"], "eylem": "ac",
        "deger": None}
    assert _tesle("gece lambasını kapat")["cihazlar"] == ["gece_lambasi"]
    assert _tesle("sesi 15 yap") == {"tur": "eylem", "cihazlar": ["soundbar"],
                                     "eylem": "ses", "deger": 15}
    assert _tesle("klimayı 24 yap") == {
        "tur": "eylem", "cihazlar": ["klima"], "eylem": "sicaklik_ayarla",
        "deger": 24}
    assert _tesle("salon ışığını yüzde 30 yap")["eylem"] == "parlaklik"


def test_sari_isik_soylenisi_tek_lambaya_gider():
    # Kullanici lambaya "sarı ışık" diyebilir; bu soylenis
    # kayitli degil. Renk kelimesi olan "sarı" ad aramasini bozmamali.
    cihazlar = {
        "yellow": {"ad": "Yellow", "tur": "isik", "oda": "salon",
                   "takma_adlar": ["sarı lamba", "sarı ışık", "sarı şerit"]},
        "ayna": {"ad": "Mirror", "tur": "isik", "oda": "salon",
                 "takma_adlar": ["ayna"]},
    }
    for cumle, eylem in (("sarı ışığı aç", "ac"), ("Sarı ışığı kapat.", "kapat"),
                         ("sarı şeridi aç", "ac")):
        sonuc = komut_ev.eslestir(cumle, cihazlar)
        assert sonuc["cihazlar"] == ["yellow"] and sonuc["eylem"] == eylem
    hepsi = komut_ev.eslestir("ışıkları sarı yap", cihazlar)
    assert sorted(hepsi["cihazlar"]) == ["ayna", "yellow"]
