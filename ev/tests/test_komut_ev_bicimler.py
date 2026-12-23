"""Gunluk konusma bicimleri ("kapatsana", "açar mısın", "kapatılsın"), isikta
yak / söndür ve TV duraklat / oynat — LLM'siz hizli yol.

Bu bicimler taninmazsa cumle yalniz bicimi yuzunden sohbete (LLM, +3-5 sn)
duser. Cihaz kaydi ornek bir ev; adlar eslesme tuzaklarini yakalar ("sarı
şerit" Yellow'un takma adi, soundbar'in turu "diger").
"""
import pytest

from ev import komut_ev
from ev.surucu import Surucu
from ev.suruculer.webos import WebosSurucu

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
                                               "sarı lamba", "sarı ışık",
                                               "sarı şerit"],
               "oda": "salon", "tur": "isik"},
    "soundbar": {"ad": "Soundbar", "takma_adlar": ["hoparlör", "saundbar",
                                                   "ses sistemi"],
                 "oda": "salon", "tur": "diger"},
    "klima": {"ad": "Klima", "takma_adlar": ["klimayı", "klima"],
              "oda": "salon", "tur": "klima"},
    "temizleyici_salon": {"ad": "Salon hava temizleyici",
                          "takma_adlar": ["hava temizleyici", "temizleyici"],
                          "oda": "salon", "tur": "temizleyici"},
    "temizleyici_yatak": {"ad": "Yatak odası hava temizleyici",
                          "takma_adlar": ["yatak odası temizleyici"],
                          "oda": "yatak", "tur": "temizleyici"},
    "supurge": {"ad": "Süpürge", "takma_adlar": ["robot süpürge"],
                "oda": "mutfak", "tur": "supurge",
                "odalar": {"Mutfak": 3, "Salon": 1, "Banyo": 5}},
    "kamera_salon": {"ad": "Salon kamerası", "takma_adlar": ["kamera"],
                     "oda": "salon", "tur": "kamera"},
    "kahve": {"ad": "Kahve makinesi", "takma_adlar": [], "oda": "mutfak",
              "tur": "kahve"},
}
LAMBALAR = ["ayna", "hue_iris", "tv_sag", "tv_sol", "yellow"]
YALNIZ_TV = {"tv": EV["tv"]}


def _esle(metin, cihazlar=EV):
    return komut_ev.eslestir(metin, cihazlar)


def _kisa(metin, cihazlar=EV):
    s = _esle(metin, cihazlar)
    return None if s is None else (s["eylem"], s["cihazlar"], s["deger"])


# --- gunluk rica / emir cumleleri ---

@pytest.mark.parametrize("cumle,beklenen", [
    ("Sarı ışığı kapatsana.", ("kapat", ["yellow"], None)),
    ("Sarı ışığı açsana.", ("ac", ["yellow"], None)),
    ("Sarı şerit kapatılsın.", ("kapat", ["yellow"], None)),
    ("Televizyonun sesini biraz kısar mısın?", ("ses_kis", ["tv"], None)),
    ("Sarı ışığı açar mısın?", ("ac", ["yellow"], None)),
    ("Sarı ışığı kapatır mısın?", ("kapat", ["yellow"], None)),
    ("Işıkları kapatsana", ("kapat", LAMBALAR, None)),
    ("Televizyonu kapatır mısın", ("kapat", ["tv"], None)),
    ("sesi kısar mısın", ("ses_kis", ["tv"], None)),
    ("Sarı ışığı kapatabilir misin", ("kapat", ["yellow"], None)),
    ("klimayı açsana", ("ac", ["klima"], None)),
    ("Sarı ışık açılsın", ("ac", ["yellow"], None)),
    # benzerleri
    ("Sarı ışığı açabilir misin lütfen", ("ac", ["yellow"], None)),
    ("Sarı ışığı açarmısın", ("ac", ["yellow"], None)),      # bitisik yazim
    ("ışıkları kapatır mısınız", ("kapat", LAMBALAR, None)),
    ("ışıklar kapansın", ("kapat", LAMBALAR, None)),
    ("Sarı ışığı kapatıver", ("kapat", ["yellow"], None)),
    ("ışıkları kapatın", ("kapat", LAMBALAR, None)),
    ("televizyonu açsana", ("ac", ["tv"], None)),
    ("sesi yükseltir misin", ("ses_yukselt", ["tv"], None)),
    ("sesi yükseltsene", ("ses_yukselt", ["tv"], None)),
    ("sesi kıssana", ("ses_kis", ["tv"], None)),
    ("televizyonun sesini kısabilir misin", ("ses_kis", ["tv"], None)),
    # eskiden de calisanlar ayni
    ("Sarı ışığı kapat.", ("kapat", ["yellow"], None)),
    ("Sarı ışığı aç şimdi.", ("ac", ["yellow"], None)),
    ("ışıkları kapat", ("kapat", LAMBALAR, None)),
    ("sesi biraz kıs", ("ses_kis", ["tv"], None)),
    ("Sarı ışığı kapat lütfen", ("kapat", ["yellow"], None)),
])
def test_gunluk_bicimler_taban_fiil_gibi(cumle, beklenen):
    assert _kisa(cumle) == beklenen, cumle


# --- olumsuz kilitler: komut DEGIL, sohbete (LLM) duser ---

@pytest.mark.parametrize("cumle", [
    "Sarı ışığı açmışsın.", "Sarı ışığı açma", "Sarı ışığı kapatma",
    "Sarı ışık açık mı", "Sarı ışık kapalı mı", "Sarı ışığı açtın mı",
    "Sarı ışığı kapattım", "ışığı açmak istiyorum", "ışıklar kapandı",
    "televizyon açıldı", "Sarı şerit.", "durdur", "devam et",
    "müziği durdur",
    # soru eki YALNIZ beyaz listedeki rica biciminin ardindan dolgu olur
    "sarı ışığı kapatır", "sarı ışığı kapatır mı", "Sarı ışık açar",
    "ışık kendini kapatır mı", "televizyon açar mı",
    "sarı ışık açık mısın", "ışıkları açalım mı",
    # bicim + 3. kisi soru eki: soru, komut degil
    "ışıklar kapansın mı", "televizyon açılsın mı", "sarı ışık yansın mı",
    "televizyon durdurulsun mu",
    # baskasina verilen emir (3. kisi) taban fiile inmez
    "Ali ışığı kapatsın", "televizyonu açsın",
    # olumsuz rica / gecmis
    "ışıkları kapatmaz mısın", "sarı ışığı kapattın mı",
    "televizyonu kapattırma",
    # hedefsiz
    "kapatsana", "açar mısın", "kapıyı açar mısın", "şunu kapatsana",
])
def test_olumsuz_kilitler(cumle):
    assert _esle(cumle) is None, cumle


def test_kahve_sozleri_degismedi():
    # "misin" yalniz rica biciminin ardinda dusurulur; "ister" listede yok.
    for cumle in ("kahve ister misin", "kahve sever misin"):
        assert _esle(cumle) is None, cumle


# --- bicimler butun yollarda tutarli: ses / isik adimi / temizleyici /
# supurge ayni taban fiili gorur ---

def test_sesi_kapat_bicimleri_tvyi_kapatmaz_sessize_alir():
    for cumle in ("sesi kapatsana", "televizyonun sesini kapatır mısın",
                  "sesi kapatabilir misin"):
        assert _kisa(cumle, YALNIZ_TV) == ("sessiz", ["tv"], None), cumle
    assert _kisa("sesi açar mısın", YALNIZ_TV) == ("sesi_ac", ["tv"], None)


@pytest.mark.parametrize("cumle,eylem,hedef", [
    ("ışıkları biraz açar mısın", "parlaklik_yukselt", LAMBALAR),
    ("ışıkları biraz kapatsana", "parlaklik_kis", LAMBALAR),
    ("ışıkları kısar mısın", "parlaklik_kis", LAMBALAR),
    ("Mirror'ı kıssana", "parlaklik_kis", ["ayna"]),
    ("Yellow'u yükseltir misin", "parlaklik_yukselt", ["yellow"]),
])
def test_isik_adimi_bicimleri(cumle, eylem, hedef):
    assert _kisa(cumle) == (eylem, hedef, None), cumle


def test_temizleyici_mod_bicimleri():
    # "temizleyici" salondakinin takma adi: taban fiildeki gibi yalniz o
    salon = ["temizleyici_salon"]
    assert _kisa("temizleyicinin uyku modunu açar mısın") == (
        "mod", salon, "uyku")
    # "uyku modunu kapat" cozulmez ve genel yolda cihazi da KAPATMAZ
    assert _esle("temizleyicinin uyku modunu kapatır mısın") is None
    assert _esle("temizleyicinin uyku modunu kapatsana") is None
    assert _kisa("temizleyiciyi kapatsana") == ("kapat", salon, None)


@pytest.mark.parametrize("cumle,eylem", [
    ("süpürgeyi durdursana", "durdur"),
    ("süpürgeyi durdurur musun", "durdur"),
    ("süpürgeyi başlatır mısın", "supur"),
    ("süpürgeyi duraklatabilir misin", "duraklat"),
    ("süpürgeyi devam ettirir misin", "devam"),
    ("süpürgeyi durdur", "durdur"),           # eskisi gibi
    ("süpürgeyi duraklat", "duraklat"),
])
def test_supurge_bicimleri(cumle, eylem):
    assert _kisa(cumle) == (eylem, ["supurge"], None), cumle


def test_maks_kelime_ham_kelime_sayisidir():
    # "kısar mısın" iki kelime sayilir: sinir eskisi gibi
    assert _esle("salondaki sarı ışığı biraz kısar mısın") is not None
    assert _esle("salondaki sarı ışığı biraz daha kısar mısın") is None


# --- yak / söndür: yalniz ISIK hedefiyle ---

@pytest.mark.parametrize("cumle,eylem,hedef", [
    ("sarı ışığı yak", "ac", ["yellow"]),
    ("Sarı ışığı yaksana", "ac", ["yellow"]),
    ("Sarı ışığı yakar mısın", "ac", ["yellow"]),
    ("ışıkları yak", "ac", LAMBALAR),
    ("ışıklar yansın", "ac", LAMBALAR),
    ("sarı ışığı söndür", "kapat", ["yellow"]),
    ("ışıkları söndürür müsün", "kapat", LAMBALAR),
    ("ışıkları söndürsene lütfen", "kapat", LAMBALAR),
    ("Mirror'ı söndür", "kapat", ["ayna"]),
    ("salondaki ışıkları söndür", "kapat", LAMBALAR),
])
def test_yak_sondur_isikta_ac_kapat(cumle, eylem, hedef):
    assert _kisa(cumle) == (eylem, hedef, None), cumle


@pytest.mark.parametrize("cumle", [
    "yak", "söndür", "mumu yak", "sigarayı yak", "ateşi söndür",
    "televizyonu yak", "klimayı söndür", "sobayı yakar mısın",
    "ışığı yakma", "ışıkları söndürme", "ışığı yaktın mı",
    "koridor ışığını yak",          # taninmayan lamba: butun lambalara GITMEZ
    "ışıkları yak ve kıs",          # celisen
    "ışıkları kırmızı yak",
])
def test_yak_sondur_eslesmeyenler(cumle):
    assert _esle(cumle) is None, cumle


# --- TV: duraklat / oynat ---

@pytest.mark.parametrize("cumle,eylem", [
    ("Televizyonu durdur.", "duraklat"),
    ("TV'yi durdur", "duraklat"),
    ("televizyonu duraklat", "duraklat"),
    ("televizyonu durdursana", "duraklat"),
    ("televizyonu durdurur musun", "duraklat"),
    ("televizyonu beklet", "duraklat"),
    ("televizyonu biraz durdur", "duraklat"),
    ("Televizyonu devam ettir", "oynat"),
    ("televizyonu oynat", "oynat"),
    ("televizyonu başlat", "oynat"),
    ("televizyon devam etsin", "oynat"),
    ("Pause TV.", "duraklat"),
    ("pause tv", "duraklat"),
    ("Play TV.", "oynat"),
    ("Resume TV", "oynat"),
    ("filmi durdur", "duraklat"),
    ("diziyi durdur", "duraklat"),
    ("videoyu durdur", "duraklat"),
    ("filmi duraklatır mısın", "duraklat"),
    ("filmi devam ettir", "oynat"),
    ("filme devam et", "oynat"),
    ("filmi başlat", "oynat"),
    ("televizyondaki filmi durdur", "duraklat"),
    ("salondaki televizyonu durdur lütfen", "duraklat"),
])
def test_tv_oynatma(cumle, eylem):
    assert _kisa(cumle) == (eylem, ["tv"], None), cumle
    assert _kisa(cumle, YALNIZ_TV) == (eylem, ["tv"], None), cumle


@pytest.mark.parametrize("cumle", [
    # hedefsiz / TV'siz: "durdur" her seyin fiilidir
    "durdur", "duraklat", "başlat", "oynat", "devam et", "devam ettir",
    "müziği durdur", "şarkıyı duraklat", "müziğe devam et",
    "soundbarı durdur", "hoparlörü durdur", "kamerayı durdur",
    "ışıkları durdur", "klimayı başlat",
    # olumsuz / gecmis / bildirim
    "televizyonu durdurma", "filmi durdurma", "televizyonu durdurdum",
    "televizyon durdu", "televizyon dursun", "film bitti",
    # soru
    "televizyon devam etsin mi", "film devam etsin mi",
    "televizyonu durdurayım mı",
    # celisen / aciklanamayan
    "televizyonu durdur sonra başlat", "televizyonu yarın durdur",
    "televizyonun sesini durdur", "televizyonu 5 dakika durdur",
    # Ingilizce yalniz butun cumle
    "Light TV.", "pause", "play", "TV", "please pause tv now",
    "play the tv", "pause music",
])
def test_tv_oynatma_eslesmeyenler(cumle):
    assert _esle(cumle) is None, cumle


def test_tv_yoksa_film_cumlesi_eslesmez():
    lambali = {k: v for k, v in EV.items() if k != "tv"}
    for cumle in ("filmi durdur", "Pause TV", "videoyu devam ettir"):
        assert _esle(cumle, lambali) is None, cumle


def test_tv_eylem_adlari_webos_surucusunde_var():
    # Eslestiricinin urettigi ad surucude yoksa kullanici "Televizyon bunu
    # yapamıyor" duyar (Surucu.eylem -> KeyError).
    adlar = (set(komut_ev.TV_FIILLERI.values())
             | set(komut_ev.TV_CIFTLERI.values())
             | set(komut_ev.TV_INGILIZCE.values()))
    assert adlar == {"duraklat", "oynat"}
    for ad in adlar:
        assert callable(getattr(WebosSurucu, ad, None)), ad
    # Surucu.eylem'in reddettigi adlardan biri degil: gercekten cagrilir.
    cagrilan = []
    sahte = WebosSurucu.__new__(WebosSurucu)
    for ad in adlar:
        setattr(sahte, ad, lambda ad=ad: cagrilan.append(ad))
        Surucu.eylem(sahte, ad, None)
    assert sorted(cagrilan) == sorted(adlar)


def test_tv_durdur_supurgeyi_etkilemez():
    # Ayni fiil: TV'de duraklat, supurgede durdur (eskisi gibi).
    assert _kisa("süpürgeyi durdur") == ("durdur", ["supurge"], None)
    assert _kisa("televizyonu durdur") == ("duraklat", ["tv"], None)
    assert _esle("süpürgeyi ve televizyonu durdur") is None


# --- regresyon derlemi: TV yayinina benzeyen uzun / kesik dokumler (uydurma)

@pytest.mark.parametrize("cumle", [
    "Peki, bu konuda başka bir görüş var mı? Az sonra kısa bir mola "
    "veriyoruz.",
    "Sevgili izleyiciler, programımıza hoş geldiniz. Mesajlarınızı "
    "bekliyoruz. Bir sonraki bölümde konuklarımız var...",
    "Bu akşam stüdyoda üç konuğumuz var. Sorularınızı lütfen gönderin. "
    "İlk soru şöyle, en eski-",
    "Önce elde kalan parça- Sarı şerit.",
    "Light TV.",
    "Az sonra yeni bölümle geliyoruz- Sarı şerit.",
])
def test_tv_yayini_dokumleri_eslesmez(cumle):
    assert _esle(cumle) is None, cumle


def test_rutin_tetigi_ham_kelimeyle_eslesir():
    # Rutin tetigi indirmeden ONCE, ham kelimelerle karsilastirilir: tetik
    # "kapatsana" diye yazildiysa o rutin calisir, kapat komutu degil.
    rutin = [("gece", ["ışıkları kapatsana"])]
    assert komut_ev.eslestir("Işıkları kapatsana.", EV, rutin) == {
        "tur": "rutin", "ad": "gece"}
