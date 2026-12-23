"""Sesle hava durumu: komut_ev'in hava sorusu yolu + sunucunun GET /hava ucu
ve /komut cevabi. Gercek ag YOK: sunucuya sahte Hava verilir."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from ev import hava, komut_ev, rutin, saglik, sunucu
from ev.tests.test_hava import Saat, yanit

CIHAZLAR = {
    "temizleyici": {"ad": "Hava temizleyici", "takma_adlar": ["temizleyici"],
                    "oda": "salon", "tur": "temizleyici", "surucu": "miio"},
    "klima": {"ad": "Klima", "takma_adlar": [], "oda": "salon",
              "tur": "klima", "surucu": "smartthings"},
    "tv": {"ad": "Televizyon", "takma_adlar": ["tv"], "oda": "salon",
           "tur": "tv", "surucu": "webos"},
    "salon_isik": {"ad": "Salon ışığı", "takma_adlar": [], "oda": "salon",
                   "tur": "isik", "surucu": "wiz"},
    "supurge": {"ad": "Süpürge", "takma_adlar": [], "oda": "mutfak",
                "tur": "supurge", "surucu": "dreame",
                "odalar": {"Mutfak": 3, "Salon": 1}},
}


def _esle(metin, cihazlar=CIHAZLAR, rutinler=()):
    return komut_ev.eslestir(metin, cihazlar, rutinler)


# --- eslesen sorular ---

@pytest.mark.parametrize("cumle,gun", [
    ("hava nasıl", "bugun"),
    ("Hava nasıl?", "bugun"),
    ("bugün hava nasıl", "bugun"),
    ("bugün hava nasıl olacak", "bugun"),
    ("yarın hava nasıl", "yarin"),
    ("Yarın hava nasıl olacak?", "yarin"),
    ("hava nasıl olacak yarın", "yarin"),
    ("yarın sabah hava nasıl", "yarin"),
    ("hava durumu", "bugun"),
    ("hava durumu nasıl", "bugun"),
    ("hava durumu nedir", "bugun"),
    ("hava durumunu söyler misin", "bugun"),
    ("yarının hava durumu", "yarin"),
    ("yarınki hava tahmini", "yarin"),
    ("yağmur yağacak mı", "bugun"),
    ("Yağmur yağacak mı?", "bugun"),
    ("yarın yağmur yağacak mı", "yarin"),
    ("bugün yağmur var mı", "bugun"),
    ("bu akşam yağmur yağacak mı", "bugun"),
    ("kar yağacak mı", "bugun"),
    ("dışarısı kaç derece", "bugun"),
    ("dışarıda kaç derece var", "bugun"),
    ("dışarıda hava kaç derece", "bugun"),
    ("hava kaç derece", "bugun"),
    ("hava soğuk mu", "bugun"),
    ("yarın hava sıcak mı", "yarin"),
    ("şu an hava nasıl", "bugun"),
    ("dışarıda sıcaklık kaç", "bugun"),
    ("dışarısı nasıl", "bugun"),
    ("dışarısı soğuk mu", "bugun"),
])
def test_hava_sorusu_eslesir(cumle, gun):
    assert _esle(cumle) == {"tur": "hava", "gun": gun}


def test_cihazsiz_evde_de_eslesir():
    assert _esle("hava nasıl", {}) == {"tur": "hava", "gun": "bugun"}


# --- eslesmemesi gerekenler (sohbete duser) ---

@pytest.mark.parametrize("cumle", [
    "hava", "yağmur", "bugün", "kaç derece", "nasıl",
    "havayı temizle",
    "hava temizleyici nasıl",
    "hava temizleyici ne durumda",
    "klima kaç derece",
    "bugün hava çok güzel",          # soru degil
    "yarın hava güzel",
    "salonun havası nasıl",           # ic mekan
    "evin havası nasıl",
    "istanbulda hava nasıl",          # baska sehir: arac + sohbet bilir
    "hafta sonu hava nasıl",          # yalniz bugun / yarin
    "bugün ve yarın hava nasıl",      # iki gun: sohbet araci ikisini verir
    "bugün mont giyeyim mi",          # serbest sohbet (arac)
    "şemsiye alayım mı",
    "yağmur yağmasın",
    "hava nasıl biliyor musun acaba yarın da",   # 7 kelime
    "dışarıda ne var",                # "dışarı" tek basina hava degil
    "dışarıda mı",
    "bu akşam dışarıda mı",
    "dışarısı ne",
])
def test_hava_sorusu_olmayan_eslesmez(cumle):
    s = _esle(cumle)
    assert s is None or s["tur"] != "hava"


@pytest.mark.parametrize("cumle,beklenen", [
    # komut_ev'in bu isten onceki cevaplari — DEGISMEMELI
    ("havayı temizle", None),
    ("hava temizleyici nasıl", None),
    ("hava temizleyici ne durumda", None),
    ("klima kaç derece", None),
    ("hava temizleyiciyi aç", (["temizleyici"], "ac", None)),
    ("hava temizleyiciyi kapat", (["temizleyici"], "kapat", None)),
    ("havayı aç", (["temizleyici"], "ac", None)),
    ("havayı kapat", (["temizleyici"], "kapat", None)),
    ("hava temizleyiciyi uyku moduna al", (["temizleyici"], "mod", "uyku")),
    ("hava temizleyiciyi otomatiğe al",
     (["temizleyici"], "mod", "otomatik")),
    ("temizleyicinin fan hızını 2 yap", (["temizleyici"], "fan_hizi", 2)),
    ("klimayı 24 yap", (["klima"], "sicaklik_ayarla", 24)),
    ("salon ışığını kapat", (["salon_isik"], "kapat", None)),
])
def test_hava_temizleyici_ve_diger_komutlar_bozulmaz(cumle, beklenen):
    s = _esle(cumle)
    if beklenen is None:
        assert s is None
    else:
        assert s["tur"] == "eylem"
        assert (s["cihazlar"], s["eylem"], s["deger"]) == beklenen


def test_ayni_sozlu_rutin_once_gelir():
    """Rutin tetigi tam cumle eslesmesidir ve her seyden once bakilir (yeni
    tetik olarak artik kabul edilmez — asagidaki sunucu testi)."""
    assert _esle("hava nasıl", rutinler=[("r", ["hava nasıl"])]) == {
        "tur": "rutin", "ad": "r"}


# --- sunucu: GET /hava, /komut, /soz, rutin tetigi ---

class SahteHava:
    """ev.hava.Hava yerine: hazir cumleler ya da HavaYok."""

    def __init__(self, calisir=True):
        self.calisir = calisir
        self.sorular = []

    def cumle(self, gun="bugun"):
        self.sorular.append(gun)
        if not self.calisir:
            return hava.ULASILAMIYOR
        return {"bugun": "Şu an 9 derece, hava açık.",
                "yarin": "Yarın hava kapalı."}.get(gun,
                                                    "Şu an 9 derece, hava açık.")

    def ozet(self):
        self.sorular.append("ozet")
        if not self.calisir:
            raise hava.HavaYok("ag yok")
        return {"bugun": "Şu an 9 derece, hava açık.",
                "yarin": "Yarın hava kapalı."}


def _servis(hava_kaynagi, rutinler=None):
    cihazlar = {"temizleyici": CIHAZLAR["temizleyici"]}

    class Temizleyici:
        def __init__(self):
            self.cagrilar = []

        def eylem(self, ad, deger=None):
            self.cagrilar.append((ad, deger))

        def saglik(self):
            pass

    suruculer = {"temizleyici": Temizleyici()}
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    # `...` = kur()'a hava hic verilmez (varsayilan davranis sinanir)
    ek = {} if hava_kaynagi is ... else {"hava": hava_kaynagi}
    sunucu.kur(cihazlar, {}, suruculer, rutinler or {}, takip, **ek)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    return s, "http://127.0.0.1:%d" % s.server_address[1], suruculer


@pytest.fixture()
def servis(request):
    s, taban, suruculer = _servis(getattr(request, "param", SahteHava()))
    yield taban, suruculer
    s.shutdown()
    s.server_close()


def _iste(taban, yol, govde=None, basliklar=None):
    istek = urllib.request.Request(
        taban + yol, data=None if govde is None else govde.encode("utf-8"),
        method="GET" if govde is None else "POST",
        headers=basliklar or {})
    try:
        with urllib.request.urlopen(istek, timeout=5) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


def test_get_hava_bugun_ve_yarin(servis):
    taban, _ = servis
    assert _iste(taban, "/hava") == (200, {
        "bugun": "Şu an 9 derece, hava açık.", "yarin": "Yarın hava kapalı.",
        "kaynak": "Open-Meteo.com"})


@pytest.mark.parametrize("servis", [SahteHava(calisir=False)],
                         indirect=True)
def test_get_hava_ulasilamazsa_503_tek_cumle(servis):
    taban, _ = servis
    assert _iste(taban, "/hava") == (503, {"hata": hava.ULASILAMIYOR})


@pytest.mark.parametrize("servis", [...], indirect=True)
def test_hava_kaynagi_verilmezse_aga_cikmaz_ulasilamiyor_der(servis):
    """kur()'a hava verilmezse (testler, onizleme) gercek servise gidilmez."""
    taban, _ = servis
    assert _iste(taban, "/hava") == (503, {"hata": hava.ULASILAMIYOR})
    assert _iste(taban, "/komut", "hava nasıl") == (
        200, {"cevap": hava.ULASILAMIYOR})


def test_komut_hava_sorusunu_soyler(servis):
    taban, suruculer = servis
    assert _iste(taban, "/komut", "yarın hava nasıl") == (
        200, {"cevap": "Yarın hava kapalı."})
    assert _iste(taban, "/komut", "hava nasıl") == (
        200, {"cevap": "Şu an 9 derece, hava açık."})
    assert suruculer["temizleyici"].cagrilar == []   # cihaza bir sey gitmedi


@pytest.mark.parametrize("servis", [SahteHava(calisir=False)],
                         indirect=True)
def test_komut_internet_yoksa_tek_cumle(servis):
    taban, _ = servis
    assert _iste(taban, "/komut", "yağmur yağacak mı") == (
        200, {"cevap": "Hava durumuna şu an ulaşamıyorum"})


def test_komut_hava_temizleyici_yine_temizleyiciye_gider(servis):
    taban, suruculer = servis
    assert _iste(taban, "/komut", "hava temizleyiciyi aç") == (
        200, {"cevap": "tamam"})
    assert suruculer["temizleyici"].cagrilar == [("ac", None)]


def test_soz_ucundan_da_hava_sorulur(servis):
    taban, _ = servis
    kod, govde = _iste(taban, "/soz", json.dumps({"metin": "hava nasıl"}),
                       {"Content-Type": "application/json"})
    assert kod == 200
    assert govde["cevap"] == "Şu an 9 derece, hava açık."


def test_hava_sorusu_rutin_tetigi_olamaz():
    sunucu.kur({}, {}, {}, {}, None)
    with pytest.raises(rutin.Gecersiz) as hata:
        sunucu._tetikleri_denetle(["hava nasıl"], {})
    assert "hava" in str(hata.value)
    # siradan bir soz yine kabul edilir
    assert sunucu._tetikleri_denetle(["günaydın"], {}) == ["günaydın"]


def test_gercek_hava_nesnesiyle_uctan_uca(monkeypatch):
    """Sunucu + gercek ev.hava.Hava (sahte servis yaniti): cumle kurulur."""
    h = hava.Hava(konum=(41.01, 28.98), getir=lambda adres, sure: yanit(),
                  saat=Saat())
    s, taban, _ = _servis(h)
    try:
        kod, govde = _iste(taban, "/hava")
        assert kod == 200
        assert govde["bugun"].startswith("Şu an 9 derece, hava parçalı")
        assert govde["yarin"].startswith("Yarın hava kapalı")
    finally:
        s.shutdown()
        s.server_close()
