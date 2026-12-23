"""Alexa tarzi Ingilizce "turn on / turn off" — LLM'siz hizli yol.

"Turn on yellow." gibi bir cumle kalip olmadan sohbete (LLM, ~5 sn) gider.
Yalniz BUTUN cumle kalibi; sonuc ayni hedefin Turkce "… aç / … kapat"
cumlesiyle AYNI sozluk (cumle Turkce karsiligina cevrilip ayni yoldan
cozulur). Cihaz kaydi: test_komut_ev_bicimler'deki ornek ev.
"""
import pytest

from ev import komut_ev
from ev.tests.test_komut_ev_bicimler import EV, LAMBALAR, YALNIZ_TV

TVSIZ = {k: v for k, v in EV.items() if k != "tv"}


def _esle(metin, cihazlar=EV):
    return komut_ev.eslestir(metin, cihazlar)


def _kisa(metin, cihazlar=EV):
    s = _esle(metin, cihazlar)
    return None if s is None else (s["eylem"], s["cihazlar"], s["deger"])


# --- olumlular: Turkce karsiligiyla ayni sozluk ---

@pytest.mark.parametrize("cumle,turkcesi,beklenen", [
    # a) kayitli ad / takma ad
    ("Turn on yellow.", "Yellow'u aç", ("ac", ["yellow"], None)),
    ("turn off the yellow", "Yellow'u kapat", ("kapat", ["yellow"], None)),
    ("turn yellow off", "Yellow'u kapat", ("kapat", ["yellow"], None)),
    ("Turn Yellow on.", "Yellow'u aç", ("ac", ["yellow"], None)),
    ("turn the yellow off", "Yellow'u kapat", ("kapat", ["yellow"], None)),
    ("please turn on yellow", "Yellow'u aç", ("ac", ["yellow"], None)),
    ("turn on yellow please", "Yellow'u aç", ("ac", ["yellow"], None)),
    ("Please turn off the yellow, please.", "Yellow'u kapat",
     ("kapat", ["yellow"], None)),
    ("turn on sarı ışık", "sarı ışığı aç", ("ac", ["yellow"], None)),
    ("turn off sarı şerit", "sarı şeridi kapat", ("kapat", ["yellow"], None)),
    ("Turn on Iris.", "Iris'i aç", ("ac", ["hue_iris"], None)),
    ("turn off mirror", "Mirror'ı kapat", ("kapat", ["ayna"], None)),
    ("turn on ayna ışığı", "ayna ışığını aç", ("ac", ["ayna"], None)),
    ("turn off tv solu ışığı", "TV solu ışığını kapat",
     ("kapat", ["tv_sol"], None)),
    ("turn on sol ışık", "sol ışığı aç", ("ac", ["tv_sol"], None)),
    ("turn on klima", "klimayı aç", ("ac", ["klima"], None)),
    ("turn off the klima", "klimayı kapat", ("kapat", ["klima"], None)),
    ("turn on hava temizleyici", "hava temizleyiciyi aç",
     ("ac", ["temizleyici_salon"], None)),
    ("turn off soundbar", "soundbarı kapat", ("kapat", ["soundbar"], None)),
    # b) tv / television
    ("turn off the tv", "televizyonu kapat", ("kapat", ["tv"], None)),
    ("Turn on the TV.", "televizyonu aç", ("ac", ["tv"], None)),
    ("turn the tv off", "televizyonu kapat", ("kapat", ["tv"], None)),
    ("turn off television", "televizyonu kapat", ("kapat", ["tv"], None)),
    ("turn the television on", "televizyonu aç", ("ac", ["tv"], None)),
    # c) lights / all lights -> butun lambalar ("ışıkları kapat" gibi)
    ("turn off the lights", "ışıkları kapat", ("kapat", LAMBALAR, None)),
    ("Turn on lights.", "ışıkları aç", ("ac", LAMBALAR, None)),
    ("turn on all lights", "bütün ışıkları aç", ("ac", LAMBALAR, None)),
    ("turn all the lights off", "ışıkları kapat", ("kapat", LAMBALAR, None)),
    ("please turn off all the lights", "ışıkları kapat",
     ("kapat", LAMBALAR, None)),
])
def test_ingilizce_turkcesiyle_ayni(cumle, turkcesi, beklenen):
    assert _kisa(cumle) == beklenen, cumle
    # None == None bos gecmesin: beklenen yukarida acikca dolu
    assert _esle(cumle) == _esle(turkcesi), (cumle, turkcesi)


def test_yalniz_tv_evi():
    assert _kisa("turn off the tv", YALNIZ_TV) == ("kapat", ["tv"], None)
    assert _kisa("turn on television", YALNIZ_TV) == ("ac", ["tv"], None)
    for cumle in ("turn off the lights", "turn on yellow"):
        assert _esle(cumle, YALNIZ_TV) is None, cumle


def test_tvsiz_ev():
    assert _esle("turn off the tv", TVSIZ) is None
    assert _esle("turn on television", TVSIZ) is None
    assert _kisa("turn on yellow", TVSIZ) == ("ac", ["yellow"], None)
    assert _kisa("turn off the lights", TVSIZ) == ("kapat", LAMBALAR, None)


def test_turkce_yolun_kurallari_aynen_gecerli():
    # Cumle Turkce karsiligina cevrilip ayni yoldan cozulur: Turkcede
    # eslesmeyen hedef Ingilizcede de eslesmez. Bu evde soundbar'in turu
    # "diger" ve "ses" koku sesi TV'ye yonlendirir: "ses sistemini kapat"
    # Turkcede de None.
    assert _esle("ses sistemini kapat") is None
    assert _esle("turn off ses sistemi") is None


def test_rutin_tetigi_once_gelir():
    rutin = [("gece", ["turn off the lights"])]
    assert komut_ev.eslestir("Turn off the lights.", EV, rutin) == {
        "tur": "rutin", "ad": "gece"}


def test_maks_kelime_ham_kelime_sayisidir():
    assert _esle("please turn off all the lights") is not None   # 6
    assert _esle("please turn off all the lights please") is None  # 7


# --- olumsuz kilitler: komut DEGIL, sohbete (LLM) duser ---

@pytest.mark.parametrize("cumle", [
    # hedefsiz / belirsiz hedef
    "turn on", "turn off", "turn it on", "turn that off", "turn on it",
    "turn on the music", "turn on something",
    # yalniz tam kalip: soru / uzun cumle sohbete
    "can you turn on yellow", "could you turn off the tv",
    "I will turn on yellow", "I turned on yellow",
    # olumsuz
    "don't turn on yellow", "do not turn off the tv",
    # iki hedef / aciklanamayan kelime
    "turn on yellow and blue", "turn on yellow and mirror",
    "turn on yellow or iris", "turn on yellow mirror",
    "turn off all yellow", "turn on all", "turn off yellow now",
    # baska fiil / yon yok / iki yon
    "turn down yellow", "turn up the tv", "turn yellow", "yellow on",
    "turn on yellow off", "turn on off", "turn off on",
    # tekil "light": hangi lamba belli degil
    "turn on the light", "turn off the light", "turn light off",
    # ters on-ek YOK: "air" Iris'in "airis"ini, "sound" "soundbar"i tutmaz;
    # yarim ad da tutmaz
    "turn on the air", "turn off the sound", "turn on yel",
    # oda / tur sozu tek basina ad degil
    "turn on salon", "turn off the robot", "turn on lamba",
    # STT'nin yanlis dokumleri
    "Yellow watch.", "Light TV.",
])
def test_olumsuz_kilitler(cumle):
    assert _esle(cumle) is None, cumle


# === genisletme: switch, ses, isik parlakligi ===

SOUNDBARLI = dict(EV, soundbar=dict(EV["soundbar"], tur="soundbar"))


@pytest.mark.parametrize("cumle,turkcesi,beklenen", [
    # switch on / off = turn on / off
    ("switch on yellow", "Yellow'u aç", ("ac", ["yellow"], None)),
    ("Switch yellow off.", "Yellow'u kapat", ("kapat", ["yellow"], None)),
    ("switch off the tv", "televizyonu kapat", ("kapat", ["tv"], None)),
    ("switch the lights on", "ışıkları aç", ("ac", LAMBALAR, None)),
    ("switch on my klima", "klimayı aç", ("ac", ["klima"], None)),
    # ses
    ("volume up", "sesi yükselt", ("ses_yukselt", ["tv"], None)),
    ("Turn up the volume.", "sesi yükselt", ("ses_yukselt", ["tv"], None)),
    ("turn the volume up", "sesi yükselt", ("ses_yukselt", ["tv"], None)),
    ("Louder.", "sesi yükselt", ("ses_yukselt", ["tv"], None)),
    ("volume down", "sesi kıs", ("ses_kis", ["tv"], None)),
    ("turn down the volume", "sesi kıs", ("ses_kis", ["tv"], None)),
    ("turn the volume down please", "sesi kıs", ("ses_kis", ["tv"], None)),
    ("quieter", "sesi kıs", ("ses_kis", ["tv"], None)),
    ("Mute.", "sesi kapat", ("sessiz", ["tv"], None)),
    ("mute the tv", "televizyonun sesini kapat", ("sessiz", ["tv"], None)),
    ("unmute", "sesi aç", ("sesi_ac", ["tv"], None)),
    ("unmute the television", "televizyonun sesini aç",
     ("sesi_ac", ["tv"], None)),
    ("set volume to 20", "sesi 20 yap", ("ses", ["tv"], 20)),
    ("Set the volume to 20.", "sesi 20 yap", ("ses", ["tv"], 20)),
    ("volume 20", "sesi 20 yap", ("ses", ["tv"], 20)),
    ("Volume to 20%.", "sesi 20 yap", ("ses", ["tv"], 20)),
    # istege bagli hedef: bastaki "tv" / sondaki "on the tv"
    ("TV volume up.", "televizyonun sesini yükselt",
     ("ses_yukselt", ["tv"], None)),
    ("volume down on the tv", "televizyonun sesini kıs",
     ("ses_kis", ["tv"], None)),
    ("turn up the volume on tv", "televizyonun sesini yükselt",
     ("ses_yukselt", ["tv"], None)),
    ("tv volume 15", "televizyonun sesini 15 yap", ("ses", ["tv"], 15)),
    ("set volume to 15 on tv", "televizyonun sesini 15 yap",
     ("ses", ["tv"], 15)),
    # isik parlakligi
    ("dim yellow", "Yellow'u kıs", ("parlaklik_kis", ["yellow"], None)),
    ("Dim the Iris.", "Iris'i kıs", ("parlaklik_kis", ["hue_iris"], None)),
    ("brighten yellow", "Yellow'u parlat",
     ("parlaklik_yukselt", ["yellow"], None)),
    ("brighten the mirror", "Mirror'ı parlat",
     ("parlaklik_yukselt", ["ayna"], None)),
    ("dim sarı ışık", "sarı ışığı kıs", ("parlaklik_kis", ["yellow"], None)),
    ("set yellow to 30 percent", "Yellow'u yüzde 30 yap",
     ("parlaklik", ["yellow"], 30)),
    ("set yellow to 30", "Yellow'u yüzde 30 yap",
     ("parlaklik", ["yellow"], 30)),
    ("Set yellow to 30%.", "Yellow'u yüzde 30 yap",
     ("parlaklik", ["yellow"], 30)),
    ("yellow to 30 percent", "Yellow'u yüzde 30 yap",
     ("parlaklik", ["yellow"], 30)),
    # STT "%"i yazar, kelime bolme onu atar: "Yellow to 30%." = "... 30"
    ("Yellow to 30%.", "Yellow'u yüzde 30 yap",
     ("parlaklik", ["yellow"], 30)),
    ("set sarı ışık to 40", "sarı ışığı yüzde 40 yap",
     ("parlaklik", ["yellow"], 40)),
    ("dim the lights", "ışıkları kıs", ("parlaklik_kis", LAMBALAR, None)),
    ("dim all lights", "bütün ışıkları kıs",
     ("parlaklik_kis", LAMBALAR, None)),
    ("brighten the lights", "ışıkları parlat",
     ("parlaklik_yukselt", LAMBALAR, None)),
    ("set the lights to 50 percent", "ışıkları yüzde 50 yap",
     ("parlaklik", LAMBALAR, 50)),
    ("lights to 50%", "ışıkları yüzde 50 yap", ("parlaklik", LAMBALAR, 50)),
])
def test_genisletme_turkcesiyle_ayni(cumle, turkcesi, beklenen):
    assert _kisa(cumle) == beklenen, cumle
    assert _esle(cumle) == _esle(turkcesi), (cumle, turkcesi)


def test_ses_maks_kelime_ham_kelime_sayisidir():
    # dolgu da sayilir: 7+ ham kelime sohbete duser
    assert _esle("turn up the volume on tv") is not None             # 6
    assert _esle("turn up the volume on my tv") is None              # 7
    assert _esle("set the volume to 15 on the tv") is None           # 8


def test_mute_tvyi_kapatmaz():
    assert _kisa("mute the tv") == ("sessiz", ["tv"], None)
    assert _kisa("turn off the tv") == ("kapat", ["tv"], None)


def test_yalniz_tv_evinde_ses_var_isik_yok():
    assert _kisa("volume up", YALNIZ_TV) == ("ses_yukselt", ["tv"], None)
    assert _kisa("mute", YALNIZ_TV) == ("sessiz", ["tv"], None)
    assert _kisa("volume 12", YALNIZ_TV) == ("ses", ["tv"], 12)
    # Turkce "ışıkları kıs" lambasiz evde TV sesini kisar (eski davranis);
    # Ingilizce "dim" yalniz PARLAKLIK uretirse eslesir.
    assert _kisa("ışıkları kıs", YALNIZ_TV) == ("ses_kis", ["tv"], None)
    for cumle in ("dim the lights", "brighten the lights", "dim yellow",
                  "set the lights to 50"):
        assert _esle(cumle, YALNIZ_TV) is None, cumle


def test_tvsiz_evde_ses_eslesmez():
    # Turkce "sesi 15 yap" TV'siz evde klimayi 15 dereceye ayarlar (eski
    # davranis); Ingilizce "volume" yalniz SES eylemi uretirse eslesir.
    assert _kisa("sesi 15 yap", TVSIZ) == ("sicaklik_ayarla", ["klima"], 15)
    for cumle in ("volume 15", "set volume to 15", "volume up", "mute",
                  "unmute", "louder"):
        assert _esle(cumle, TVSIZ) is None, cumle


def test_soundbarli_evde_mute_soundbari_kapatmaz():
    # Soundbar kayitliyken Turkce "sesi kapat" soundbar'i KAPATIR (eski
    # davranis); Ingilizce "mute" sessize alma degilse eslesmez.
    assert _kisa("sesi kapat", SOUNDBARLI) == ("kapat", ["soundbar"], None)
    assert _esle("mute", SOUNDBARLI) is None
    assert _esle("unmute", SOUNDBARLI) is None
    assert _esle("volume up", SOUNDBARLI) == _esle("sesi yükselt", SOUNDBARLI)
    assert _kisa("volume up", SOUNDBARLI) == (
        "ses_yukselt", ["soundbar"], None)


@pytest.mark.parametrize("cumle", [
    # yalniz kelime / degersiz / hedefsiz
    "volume", "set volume", "set yellow", "dim", "brighten", "turn up",
    "turn down", "switch", "switch it on", "mute me", "unmute me",
    # baska anlam
    "turn up the heat", "turn down the offer", "set a timer for 5 minutes",
    "set an alarm", "pump up the volume", "the volume is up",
    "volume up and down", "don't mute", "turn on the volume",
    # renk / sayi sozcugu Ingilizcesi kapsam disi
    "set yellow to blue", "volume fifteen", "set volume to fifteen",
    "set yellow to thirty percent",
    # parlaklik yalniz isikta, 1-100
    "dim the tv", "brighten the tv", "set klima to 24", "set the tv to 20",
    "set yellow to 150", "set yellow to 0", "dim yellow to 30",
    "dim the light", "dim yellow and mirror",
    # stop / start kapsam disi
    "stop", "start", "stop the vacuum", "start the vacuum",
])
def test_genisletme_olumsuz_kilitler(cumle):
    assert _esle(cumle) is None, cumle
