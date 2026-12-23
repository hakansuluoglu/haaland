"""Robot supurgenin ek sesli komutlari: durum sorusu, oda temizligi, emis,
ses, istasyon isleri, "devam". Oda listesi kayittaki `odalar` alanindan."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from ev import komut_ev, saglik, sunucu

ODALI = {
    "supurge": {"ad": "Süpürge", "takma_adlar": ["robot süpürge"],
                "oda": "mutfak", "tur": "supurge", "surucu": "dreame",
                "odalar": {"Mutfak": 3, "Salon": 1, "Banyo": 5}},
    "salon_isik": {"ad": "Salon ışığı", "takma_adlar": [], "oda": "salon",
                   "tur": "isik", "surucu": "wiz"},
    "tv": {"ad": "Televizyon", "takma_adlar": ["tv"], "oda": "salon",
           "tur": "tv", "surucu": "webos"},
}
ODASIZ = dict(ODALI, supurge={k: v for k, v in ODALI["supurge"].items()
                              if k != "odalar"})


def _esle(metin, cihazlar=ODALI):
    return komut_ev.eslestir(metin, cihazlar, [])


def _eylem(metin, cihazlar=ODALI):
    s = _esle(metin, cihazlar)
    return None if s is None else (s["cihazlar"], s["eylem"], s["deger"])


@pytest.mark.parametrize("cumle", [
    "süpürge ne durumda", "süpürge ne yapıyor", "süpürgenin durumu ne",
    "robot süpürge ne durumda"])
def test_durum_sorusu_ozet_ister(cumle):
    assert _eylem(cumle) == (["supurge"], "ozet", None)


@pytest.mark.parametrize("cumle,odalar", [
    ("mutfağı süpür", "Mutfak"),
    ("banyoyu temizle", "Banyo"),
    ("süpürge salonu süpürsün", "Salon"),
])
def test_oda_temizligi_kayitli_odayla(cumle, odalar):
    assert _eylem(cumle) == (["supurge"], "oda_temizle", odalar)


def test_iki_oda_birlikte():
    cihazlar, eylem, deger = _eylem("salonu ve mutfağı süpür")
    assert (cihazlar, eylem) == (["supurge"], "oda_temizle")
    assert set(deger.split(", ")) == {"Salon", "Mutfak"}


def test_taninmayan_oda_tam_temizlige_dusmez():
    assert _esle("balkonu süpür") is None


@pytest.mark.parametrize("cumle", ["evi süpür", "her yeri süpür",
                                   "süpürgeyi başlat"])
def test_tam_temizlik_ayni_kalir(cumle):
    assert _eylem(cumle) == (["supurge"], "supur", None)


def test_isik_komutu_oda_temizligi_sanilmaz():
    assert _eylem("salon ışığını kapat") == (["salon_isik"], "kapat", None)


@pytest.mark.parametrize("cumle,eylem,deger", [
    ("süpürgeyi sessize al", "emis", "sessiz"),
    ("süpürgenin emişini turbo yap", "emis", "turbo"),
    ("süpürgenin sesini 40 yap", "ses", 40),
    ("süpürge paspası yıkasın", "paspas_yika", None),
    ("süpürgenin paspasını kurut", "kurut", None),
    ("süpürgenin tozunu boşalt", "toz_bosalt", None),
    ("süpürge nerede", "bul", None),
    ("süpürgeyi devam ettir", "devam", None),
    ("süpürge devam etsin", "devam", None),
])
def test_ayar_ve_istasyon_komutlari(cumle, eylem, deger):
    assert _eylem(cumle) == (["supurge"], eylem, deger)


def test_tv_sesi_supurge_sesi_sanilmaz():
    s = _esle("televizyonun sesini 40 yap")
    assert s is None or s["cihazlar"] != ["supurge"]


def test_oda_listesi_yokken_oda_temizligi_onerilmez():
    s = _esle("mutfağı süpür", ODASIZ)
    assert s is None or s["eylem"] != "oda_temizle"


# --- sunucu: `ozet` soylenir, surucunun soylenebilir reddi soylenir ---

class Uygunsuz(Exception):
    soylenir = True


class SahteSupurge:
    def __init__(self):
        self.cagrilar = []

    def eylem(self, ad, deger=None):
        self.cagrilar.append((ad, deger))
        if ad == "ozet":
            return "şarjı doldu, pil yüzde 100"
        if ad == "devam":
            raise Uygunsuz("Süpürge duraklatılmış değil; devam ettirilecek "
                           "iş yok")
        if ad == "bul":
            raise OSError("bulut cevap vermedi")
        return {"tamam": True}

    def saglik(self):
        pass


@pytest.fixture()
def servis():
    cihazlar = {"supurge": dict(ODALI["supurge"], baglanti="dreamehome")}
    suruculer = {"supurge": SahteSupurge()}
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    sunucu.kur(cihazlar, {}, suruculer, {}, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], suruculer
    s.shutdown()


def _komut(taban, metin):
    istek = urllib.request.Request(taban + "/komut", data=metin.encode(),
                                   method="POST")
    try:
        with urllib.request.urlopen(istek) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


def test_durum_sorusunun_cevabi_ozet_cumlesi(servis):
    taban, _ = servis
    assert _komut(taban, "süpürge ne durumda") == (
        200, {"cevap": "Süpürge şarjı doldu, pil yüzde 100"})


def test_soylenebilir_ret_cevap_vermedi_denmez(servis):
    taban, _ = servis
    kod, govde = _komut(taban, "süpürgeyi devam ettir")
    assert kod == 200
    assert govde["cevap"].startswith("Süpürge duraklatılmış değil")
    assert "cevap vermedi" not in govde["cevap"]


def test_gercek_hata_yine_cevap_vermedi(servis):
    taban, _ = servis
    kod, govde = _komut(taban, "süpürge nerede")
    # tek hedef yapamadi: "tamam — ama" denmez
    assert (kod, govde) == (200, {"cevap": "Süpürge cevap vermedi"})


def test_duz_eylem_tamam_der(servis):
    taban, suruculer = servis
    assert _komut(taban, "mutfağı süpür") == (200, {"cevap": "tamam"})
    assert suruculer["supurge"].cagrilar == [("oda_temizle", "Mutfak")]
