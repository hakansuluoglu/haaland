"""Rutin tetikleri: bosluk duyarsiz eslesme ("Goodnight." = "good night")
ve Ingilizce sarmalayicilar ("start movie mode", "turn off movie mode").

Tetik sozleri veride durur, panelden duzenlenir; burada yalniz eslestirme.
RUTINLER ornek bir ev/rutinler.json'un tetik listesi.
"""
import pytest

from ev import komut_ev
from ev.tests.test_komut_ev_bicimler import EV

RUTINLER = [
    ("iyi_geceler", ["iyi geceler", "good night"]),
    ("evening_lights", ["evening lights", "ivnin layts", "akşam ışıkları",
                        "akşam ışığı"]),
    ("film_modu", ["film modu", "film modunu aç", "film modunu başlat",
                   "film moduna geç", "film izleyelim", "film izleyeceğim",
                   "sinema modu", "movie mode"]),
    ("film_bitti", ["film bitti", "film modu bitti", "film modunu kapat",
                    "film modu kapat", "film modundan çık",
                    "movie mode off"]),
]


def _esle(metin, rutinler=RUTINLER, cihazlar=EV):
    return komut_ev.eslestir(metin, cihazlar, rutinler)


def _rutin(metin, rutinler=RUTINLER):
    s = _esle(metin, rutinler)
    return s["ad"] if s is not None and s["tur"] == "rutin" else None


@pytest.mark.parametrize("cumle,rutin", [
    # tam tetik, bosluk duyarsiz
    ("Good night.", "iyi_geceler"),
    ("Goodnight.", "iyi_geceler"),
    ("Movie mode.", "film_modu"),
    ("Moviemode", "film_modu"),
    ("Movie mode off.", "film_bitti"),
    ("İyi geceler", "iyi_geceler"),
    # acma sarmalayicilari -> cekirdek bir tetik
    ("turn on movie mode", "film_modu"),
    ("Turn movie mode on.", "film_modu"),
    ("switch on movie mode", "film_modu"),
    ("switch movie mode on", "film_modu"),
    ("Start movie mode.", "film_modu"),
    ("activate evening lights", "evening_lights"),
    ("run movie mode", "film_modu"),
    ("movie mode on", "film_modu"),
    ("set movie mode", "film_modu"),
    ("enable movie mode", "film_modu"),
    ("please start the movie mode", "film_modu"),
    ("Start my movie mode, please.", "film_modu"),
    ("start moviemode", "film_modu"),
    ("turn on evening lights", "evening_lights"),
    ("start film modu", "film_modu"),        # Turkce tetige de zararsiz
    # kapama sarmalayicilari -> "X off" tetigi
    ("turn off movie mode", "film_bitti"),
    ("Turn movie mode off.", "film_bitti"),
    ("switch off movie mode", "film_bitti"),
    ("switch movie mode off", "film_bitti"),
    ("Stop movie mode.", "film_bitti"),
    ("end movie mode", "film_bitti"),
    ("exit the movie mode", "film_bitti"),
    ("disable movie mode", "film_bitti"),
    ("deactivate movie mode", "film_bitti"),
    ("turn off moviemode", "film_bitti"),
])
def test_rutin_sarmalayicilari(cumle, rutin):
    assert _esle(cumle) == {"tur": "rutin", "ad": rutin}, cumle


@pytest.mark.parametrize("cumle", [
    # cekirdeksiz / taninmayan cekirdek
    "turn on", "start", "activate", "stop", "start something",
    "start the vacuum", "stop the vacuum",
    # soru / bildirim / olumsuz / iki istek
    "movie mode is on", "is movie mode on", "don't start movie mode",
    "start movie mode and good night", "movie mode please now",
    # kapama sarmalayicisi yalniz "X off" tetigini arar
    "turn off good night", "turn off evening lights", "stop evening lights",
    "evening lights off", "good night off",
    # acma sarmalayicisi kapama tetigini calistirmaz
    "turn on movie mode off", "start movie mode off",
    # harf toleransi yok
    "start movie mod", "goodnite",
])
def test_rutin_sarmalayici_olumsuz(cumle):
    assert _esle(cumle) is None, cumle


def test_kapama_asla_acma_rutinini_calistirmaz():
    # "evening lights off" tetigi yok: kapama sarmalayicisi evening_lights'i
    # (lambalari ACAN rutini) hicbir bicimde calistirmamali.
    for fiil in ("turn off", "switch off", "stop", "end", "exit", "disable",
                 "deactivate"):
        cumle = "%s evening lights" % fiil
        assert _rutin(cumle) is None, cumle
    for cumle in ("turn evening lights off", "switch the evening lights off"):
        assert _rutin(cumle) is None, cumle


def test_tetik_ile_cihaz_adi_ayniysa_rutin_kazanir():
    rutinler = RUTINLER + [("sari", ["yellow"])]
    assert _rutin("turn on yellow", rutinler) == "sari"
    assert _rutin("Yellow.", rutinler) == "sari"
    # "yellow off" tetigi yok: kapama cihaz yoluna duser
    assert _esle("turn off yellow", rutinler) == {
        "tur": "eylem", "cihazlar": ["yellow"], "eylem": "kapat",
        "deger": None}


def test_rutin_degilse_cihaz_yoluna_duser():
    assert _esle("turn on yellow") == {
        "tur": "eylem", "cihazlar": ["yellow"], "eylem": "ac", "deger": None}
    assert _esle("turn off the tv")["eylem"] == "kapat"
    assert _esle("volume up")["eylem"] == "ses_yukselt"


def test_tam_tetik_sarmalayicidan_once():
    # "start movie mode" baska bir rutinin TAM tetigiyse o kazanir
    rutinler = [("film_modu", ["movie mode"]),
                ("ozel", ["start movie mode"])]
    assert _rutin("start movie mode", rutinler) == "ozel"
    assert _rutin("turn on movie mode", rutinler) == "film_modu"


def test_rutin_sirasi_korunur():
    # sunucu `ozel` rutinleri basa siralar; ilk eslesen kazanir
    rutinler = [("a", ["movie mode"]), ("b", ["movie mode"])]
    assert _rutin("start movie mode", rutinler) == "a"
    assert _rutin("start movie mode", rutinler[::-1]) == "b"


def test_dolgulu_tetik():
    rutinler = [("sarkim", ["my song"]), ("son", ["the end"])]
    assert _rutin("my song", rutinler) == "sarkim"
    assert _rutin("start my song", rutinler) == "sarkim"
    assert _rutin("play", rutinler) is None
    assert _rutin("the end", rutinler) == "son"
    # yalniz dolgudan olusan cekirdek bir sey eslestirmez
    assert _rutin("start the", [("x", ["the"])]) is None


def test_maks_kelime_ham_kelime_sayisidir():
    assert _rutin("please start the movie mode please") == "film_modu"  # 6
    assert _esle("please please start the movie mode please") is None  # 7


@pytest.mark.parametrize("cumle", [
    "Peki, bu konuda başka bir görüş var mı? Az sonra kısa bir mola "
    "veriyoruz.",
    "Önce elde kalan parça- Sarı şerit.",
    "Light TV.",
    "Az sonra yeni bölümle geliyoruz- Sarı şerit.",
    "Yellow watch.",
    "Pause TV.",
])
def test_tv_dokumleri_rutin_calistirmaz(cumle):
    s = _esle(cumle)
    assert s is None or s["tur"] != "rutin", cumle


# --- panel: sunucu._tetikleri_denetle eslestir()'i kullanir ---

def test_ornek_tetikler_tutarli():
    """Her tetik kendi rutinine gider, cihaz komutu degildir (panel kaydi
    "zaten bir cihaz komutu" diye reddederdi), baska bir rutinin listesi
    onu sahiplenmez ("başka bir rutinin tetiği") ve ayni listedeki onceki
    bir tetigin tekrari sayilip kayitta sessizce atilmaz."""
    for kimlik, tetikler in RUTINLER:
        digerleri = [(k, t) for k, t in RUTINLER if k != kimlik]
        for i, tetik in enumerate(tetikler):
            assert _rutin(tetik) == kimlik, tetik
            assert komut_ev.eslestir(tetik, EV) is None, tetik
            assert _esle(tetik, digerleri) is None, tetik
            assert _esle(tetik, [("bu", tetikler[:i])]) is None, tetik
