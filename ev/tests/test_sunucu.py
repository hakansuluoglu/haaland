import json
import threading
import urllib.error
import urllib.request

import pytest

from ev import isik, saglik, sunucu, surucu


class SahteSurucu:
    def __init__(self):
        self.cagrilar = []

    def eylem(self, ad, deger=None):
        if ad == "patla":
            raise OSError("cihaz kizgin")
        if ad not in ("ac", "kapat", "parlaklik"):
            raise KeyError(ad)
        self.cagrilar.append((ad, deger))

    def saglik(self):
        pass


CIHAZLAR = {"salon_isik": {"ad": "Salon ışığı", "oda": "salon", "tur": "isik",
                           "surucu": "wiz", "adres": "1.2.3.4",
                           "takma_adlar": []}}
RUTINLER = {"iyi_geceler": {"tetik": ["iyi geceler"],
                            "eylemler": [{"cihaz": "salon_isik",
                                          "eylem": "kapat"}]}}


@pytest.fixture()
def servis():
    suruculer = {"salon_isik": SahteSurucu()}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, RUTINLER, takip)
    s = sunucu.sunucu_olustur(port=0)  # 0 = bos port sec
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], suruculer
    s.shutdown()


def _get(taban, yol):
    with urllib.request.urlopen(taban + yol) as y:
        return y.status, json.loads(y.read().decode("utf-8"))


def _post(taban, yol, govde=b""):
    istek = urllib.request.Request(taban + yol, data=govde, method="POST")
    try:
        with urllib.request.urlopen(istek) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


def test_cihazlar_listesi_sir_sizdirmaz(servis):
    taban, _ = servis
    kod, govde = _get(taban, "/cihazlar")
    assert kod == 200
    assert govde["salon_isik"]["ad"] == "Salon ışığı"
    assert "adres" not in govde["salon_isik"]
    # Soylenisler dinleyiciye gider (yaziya dokucuye ogretilir); sir degil.
    assert govde["salon_isik"]["takma_adlar"] == []


def test_eylem_calisir(servis):
    taban, suruculer = servis
    kod, govde = _post(taban, "/eylem/salon_isik/parlaklik",
                       json.dumps({"deger": 30}).encode())
    assert (kod, govde) == (200, {"tamam": True})
    assert suruculer["salon_isik"].cagrilar == [("parlaklik", 30)]


def test_eylem_bozuk_json_400(servis):
    taban, suruculer = servis
    kod, govde = _post(taban, "/eylem/salon_isik/parlaklik", b"{bozuk")
    assert kod == 400
    assert "hata" in govde
    assert suruculer["salon_isik"].cagrilar == []


def test_eylem_sozluk_olmayan_govde_400(servis):
    taban, suruculer = servis
    kod, govde = _post(taban, "/eylem/salon_isik/parlaklik", b"[1]")
    assert kod == 400
    assert "hata" in govde
    assert suruculer["salon_isik"].cagrilar == []


def test_eylem_bilinmeyen_404(servis):
    taban, _ = servis
    assert _post(taban, "/eylem/yok/ac")[0] == 404
    assert _post(taban, "/eylem/salon_isik/ucus")[0] == 404


def test_eylem_surucu_hatasi_502(servis):
    taban, _ = servis
    kod, govde = _post(taban, "/eylem/salon_isik/patla")
    assert kod == 502
    assert "kizgin" in govde["hata"]


def test_rutin_calisir(servis):
    taban, suruculer = servis
    kod, govde = _post(taban, "/rutin/iyi_geceler")
    assert kod == 200
    assert govde["ozet"] == "iyi geceler — tamam"
    assert ("kapat", None) in suruculer["salon_isik"].cagrilar


def test_komut_eslesirse_calistirir(servis):
    taban, suruculer = servis
    kod, govde = _post(taban, "/komut", "salon ışığını kapat".encode())
    assert kod == 200
    assert "cevap" in govde
    assert ("kapat", None) in suruculer["salon_isik"].cagrilar


def test_komut_rutin_tetigi(servis):
    taban, _ = servis
    kod, govde = _post(taban, "/komut", "iyi geceler".encode())
    assert kod == 200
    assert govde["cevap"] == "iyi geceler — tamam"


def test_komut_isigi_kis_ses_kisma_sanilmaz(servis):
    # "ışığı kıs" eskiden ses_kis'e esleniyordu, sonra hic eslesmiyordu
    # (404). Artik isigin kendi eylemine (parlaklik_kis) eslesir; ses
    # eylemi olarak asla gitmez. Buradaki sahte surucu parlaklik_kis'i
    # bilmedigi icin hicbir sey calismaz ama komut eslesmis sayilir (200).
    taban, suruculer = servis
    kod, govde = _post(taban, "/komut", "salon ışığını kıs".encode())
    assert kod == 200
    assert suruculer["salon_isik"].cagrilar == []


def test_komut_eslesmezse_404(servis):
    taban, _ = servis
    assert _post(taban, "/komut", "bugün hava güzel".encode())[0] == 404


# --- hicbir cihaz yapamadiysa: 200 kalir, metin "tamam" demez ---
# (durum kodu bilerek 200: ses koprusu her HTTP hatasini "eslesme yok"
# sayip sohbete duser, uygulama ve panel yalniz 200'de adim adim sonucu
# okur — bkz. ev/sunucu.py basligi "Yanit kodlari")

class PatlayanSurucu(SahteSurucu):
    def eylem(self, ad, deger=None):
        raise OSError("zaman asimi")


IKI_ISIK = dict(CIHAZLAR, lambader={
    "ad": "Lambader", "oda": "salon", "tur": "isik", "surucu": "wiz",
    "adres": "1.2.3.5", "takma_adlar": []})
BOZUK_RUTIN = {"bozuk": {"tetik": ["bozuk rutin"], "eylemler": [
    {"cihaz": "lambader", "eylem": "kapat"}]}}


@pytest.fixture()
def yarim_servis():
    suruculer = {"salon_isik": SahteSurucu(), "lambader": PatlayanSurucu()}
    takip = saglik.SaglikTakibi(suruculer, IKI_ISIK)
    sunucu.kur(IKI_ISIK, {}, suruculer, BOZUK_RUTIN, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], suruculer
    s.shutdown()


def test_komut_hicbir_cihaz_yapamadiysa_tamam_demez(yarim_servis):
    taban, _ = yarim_servis
    assert _post(taban, "/komut", "lambaderi kapat".encode()) == (
        200, {"cevap": "Lambader cevap vermedi"})


def test_komut_bir_kismi_yapamadiysa_tamam_ama_der(yarim_servis):
    taban, suruculer = yarim_servis
    assert _post(taban, "/komut", "salondaki ışıkları kapat".encode()) == (
        200, {"cevap": "tamam — ama Lambader cevap vermedi"})
    assert ("kapat", None) in suruculer["salon_isik"].cagrilar


class BeyazAmpul(SahteSurucu):
    """Saglikli ama renk yapamayan ampul (wiz / yeelight / hue boyle der)."""
    def eylem(self, ad, deger=None):
        if ad == "renk":
            raise isik.DesteklenmiyorHatasi(
                "bu ampul renk desteklemiyor (yalniz beyaz)")
        return super().eylem(ad, deger)


def test_komut_desteklenmeyen_eylem_eylemi_olmayanla_ayni_cumle():
    """DesteklenmiyorHatasi "cevap vermedi" degil: cihaz cevap verdi, bu
    isi yapamiyor. Eylemi hic olmayan cihazla (KeyError) ayni cumle."""
    suruculer = {"salon_isik": SahteSurucu(), "lambader": BeyazAmpul()}
    takip = saglik.SaglikTakibi(suruculer, IKI_ISIK)
    sunucu.kur(IKI_ISIK, {}, suruculer, {}, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    taban = "http://127.0.0.1:%d" % s.server_address[1]
    try:
        assert _post(taban, "/komut", "lambaderi kırmızı yap".encode()) == (
            200, {"cevap": "Lambader bunu yapamıyor"})
        assert _post(taban, "/komut",
                     "salon ışığını kırmızı yap".encode()) == (
            200, {"cevap": "Salon ışığı bunu yapamıyor"})
        assert _post(taban, "/komut", "lambaderi kapat".encode()) == (
            200, {"cevap": "tamam"})
    finally:
        s.shutdown()
        s.server_close()


def test_rutin_hicbir_adimi_olmadiysa_200_ve_adimlar_soyler(yarim_servis):
    taban, _ = yarim_servis
    kod, govde = _post(taban, "/rutin/bozuk")
    assert kod == 200
    assert govde["ozet"] == "bozuk — ama Lambader'a ulaşamadım"
    assert [a["tamam"] for a in govde["adimlar"]] == [False]
    assert "zaman asimi" in govde["adimlar"][0]["hata"]


# --- surucunun ic hatalari: 404 degil 502; degersiz cagri 400 ---

class GercekSahte(surucu.Surucu):
    def ac(self):
        return {}["yok"]

    def kapat(self):
        pass

    def parlaklik(self, deger):
        pass

    def saglik(self):
        pass


def test_surucunun_ic_keyerror_u_502_degersiz_cagri_400():
    cihazlar = {"isik": dict(CIHAZLAR["salon_isik"])}
    suruculer = {"isik": GercekSahte(cihazlar["isik"], {})}
    sunucu.kur(cihazlar, {}, suruculer, {},
               saglik.SaglikTakibi(suruculer, cihazlar))
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    taban = "http://127.0.0.1:%d" % s.server_address[1]
    try:
        assert _post(taban, "/eylem/isik/ucus")[0] == 404
        assert _post(taban, "/eylem/isik/ac")[0] == 502
        kod, govde = _post(taban, "/eylem/isik/parlaklik")
        assert kod == 400 and "değer" in govde["hata"]
        assert "positional" not in govde["hata"]
        assert _post(taban, "/eylem/isik/parlaklik",
                     json.dumps({"deger": 30}).encode()) == (
            200, {"tamam": True})
    finally:
        s.shutdown()


# --- POST /komut/dene — "bu metin eslesir mi?" (dinleyicinin erken denemesi) ---
# /komut ile ayni govde, ayni kapilar ve gorunum; ama HICBIR surucu / rutin /
# hava cagrisi yapilmaz. Eslesirse yalniz {"eslesti": true}, eslesmezse 404.

def _dene(taban, metin):
    try:
        with urllib.request.urlopen(urllib.request.Request(
                taban + "/komut/dene", data=metin.encode(),
                method="POST")) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


def test_komut_dene_eslesince_surucuyu_cagirmaz(servis):
    taban, suruculer = servis
    assert _dene(taban, "salon ışığını kapat") == (200, {"eslesti": True})
    assert suruculer["salon_isik"].cagrilar == []
    # ayni metin /komut'a gelince bugunku gibi calistirir
    kod, govde = _post(taban, "/komut", "salon ışığını kapat".encode())
    assert kod == 200 and "cevap" in govde
    assert suruculer["salon_isik"].cagrilar == [("kapat", None)]


def test_komut_dene_rutini_ve_havayi_calistirmaz(servis, monkeypatch):
    taban, suruculer = servis

    class Hava:
        sorulan = 0

        def cumle(self, gun="bugun"):
            Hava.sorulan += 1
            return "Şu an 9 derece."
    monkeypatch.setattr(sunucu, "_HAVA", Hava())
    calisan_rutin = []
    monkeypatch.setattr(sunucu, "_rutin_calistir",
                        lambda *a, **k: calisan_rutin.append(a))
    assert _dene(taban, "iyi geceler") == (200, {"eslesti": True})
    assert _dene(taban, "hava nasıl") == (200, {"eslesti": True})
    assert calisan_rutin == [] and Hava.sorulan == 0
    assert suruculer["salon_isik"].cagrilar == []


def test_komut_dene_eslesmezse_komutla_ayni_404(servis):
    taban, suruculer = servis
    assert _dene(taban, "bugün hava güzel") == _post(
        taban, "/komut", "bugün hava güzel".encode())
    assert _dene(taban, "bugün hava güzel")[0] == 404
    assert _dene(taban, "")[0] == 404
    assert suruculer["salon_isik"].cagrilar == []


def test_komut_dene_yalniz_tam_yol_ve_post(servis):
    # Yol tam karsilastirilir: alt yol kuru kosu da komut da degildir; GET'te
    # bu yol yok. Hicbiri bir sey calistirmaz.
    taban, suruculer = servis
    assert _post(taban, "/komut/dene/x", "salon ışığını kapat".encode())[0] == 404
    assert _get_hatali(taban, "/komut/dene")[0] == 404
    assert _dene(taban, "salon ışığını kapat") == (200, {"eslesti": True})
    assert suruculer["salon_isik"].cagrilar == []


def test_saglik(servis):
    taban, _ = servis
    kod, govde = _get(taban, "/saglik")
    assert kod == 200
    assert govde["salon_isik"]["kopuk"] is False


class EylemliSurucu:
    """Gercek surucu gibi: eylemler metot olarak durur."""

    def __init__(self):
        self.cihaz, self.gizli = {}, {}

    def eylem(self, ad, deger=None):
        metot = getattr(self, ad)
        return metot(deger) if deger is not None else metot()

    def ac(self):
        pass

    def ses(self, deger):
        """0-100 arasi ses seviyesi."""

    def durum(self):
        return {"acik": True, "ses": 12}

    def saglik(self):
        pass

    def _gizli_yardimci(self):
        pass


@pytest.fixture()
def eylemli_servis():
    cihazlar = {"tv": {"ad": "Televizyon", "oda": "salon", "tur": "tv",
                       "surucu": "webos", "adres": "1.2.3.4",
                       "takma_adlar": []}}
    suruculer = {"tv": EylemliSurucu()}
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    sunucu.kur(cihazlar, {}, suruculer, {}, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_cihazlar_eylem_listesini_verir(eylemli_servis):
    """Claude araci neyi cagirabilecegini buradan ogrenir."""
    _, govde = _get(eylemli_servis, "/cihazlar")
    eylemler = {e["ad"]: e for e in govde["tv"]["eylemler"]}
    assert set(eylemler) == {"ac", "ses", "durum"}  # saglik/eylem/_ozel yok
    assert eylemler["ses"] == {"ad": "ses", "deger": True,
                               "not": "0-100 arasi ses seviyesi."}
    assert eylemler["ac"] == {"ad": "ac", "deger": False, "not": ""}


def test_eylem_sonucu_iletilir(eylemli_servis):
    kod, govde = _post(eylemli_servis, "/eylem/tv/durum")
    assert (kod, govde) == (200, {"tamam": True,
                                  "sonuc": {"acik": True, "ses": 12}})


def test_eylem_sonucsuzsa_sonuc_alani_yok(eylemli_servis):
    kod, govde = _post(eylemli_servis, "/eylem/tv/ac")
    assert (kod, govde) == (200, {"tamam": True})


# --- panel icin ekler: /rutinler, rutin adimlari, /durum, panel bilgisi ---

def test_rutinler_listesi(servis):
    taban, _ = servis
    kod, govde = _get(taban, "/rutinler")
    assert kod == 200
    assert govde == {"iyi_geceler": {
        "baslik": "iyi geceler", "tetik": ["iyi geceler"],
        "adimlar": [{"cihaz": "salon_isik", "ad": "Salon ışığı",
                     "eylem": "kapat", "deger": None}]}}


def test_rutin_adim_adim_sonuc_verir(servis):
    taban, _ = servis
    sunucu._RUTINLER["karisik"] = {"eylemler": [
        {"cihaz": "salon_isik", "eylem": "parlaklik", "deger": 10},
        {"cihaz": "salon_isik", "eylem": "patla"},
        {"cihaz": "yok", "eylem": "ac"}]}
    try:
        kod, govde = _post(taban, "/rutin/karisik")
    finally:
        del sunucu._RUTINLER["karisik"]
    assert kod == 200
    assert "ozet" in govde  # eski alan durur (ses servisi okur)
    adimlar = govde["adimlar"]
    assert adimlar[0] == {"cihaz": "salon_isik", "ad": "Salon ışığı",
                          "eylem": "parlaklik", "deger": 10,
                          "tamam": True, "hata": None}
    assert adimlar[1]["tamam"] is False and "kizgin" in adimlar[1]["hata"]
    assert adimlar[2]["tamam"] is False and adimlar[2]["ad"] == "yok"


def test_cihazlar_panel_bilgisi_verir(eylemli_servis):
    """Kart neyi nasil cizecegini buradan ogrenir; eylem sozlukleri
    (ses servisi okuyor) degismez, bilgi yandaki `panel` anahtarindadir."""
    _, govde = _get(eylemli_servis, "/cihazlar")
    panel = govde["tv"]["panel"]
    assert panel["yoklama_sn"] > 0
    assert set(panel["eylemler"]) == {"ac", "ses", "durum"}
    assert panel["eylemler"]["ses"]["tip"] == "aralik"
    assert panel["eylemler"]["ses"]["en_cok"] == 100
    assert panel["eylemler"]["ac"]["tip"] == "dugme"
    assert panel["eylemler"]["durum"]["tip"] == "durum"
    # Ust duzeyde yalniz cihazlar var (EvArac her anahtari cihaz sayar).
    assert set(govde) == {"tv"}


class SayanSurucu:
    def __init__(self):
        self.durum_sayisi = 0
        self.bozuk = False

    def eylem(self, ad, deger=None):
        if ad == "durum":
            self.durum_sayisi += 1
            if self.bozuk:
                raise OSError("ulasilamiyor")
            return {"acik": True, "parlaklik": 40}
        if ad != "ac":
            raise KeyError(ad)

    def saglik(self):
        pass


@pytest.fixture()
def sayan_servis():
    cihazlar = {"lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                          "surucu": "wiz", "adres": "1.2.3.4",
                          "takma_adlar": []}}
    suruculer = {"lamba": SayanSurucu()}
    rutinler = {"ac": {"eylemler": [{"cihaz": "lamba", "eylem": "ac"}]}}
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    sunucu.kur(cihazlar, {}, suruculer, rutinler, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], suruculer["lamba"]
    s.shutdown()


def _get_hatali(taban, yol):
    try:
        return _get(taban, yol)
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


def test_durum_okunur_ve_onbelleklenir(sayan_servis):
    """Uc telefon ayni anda acikken cihaz uc kat yoklanmasin."""
    taban, lamba = sayan_servis
    for _ in range(3):
        kod, govde = _get(taban, "/durum/lamba")
        assert (kod, govde) == (200, {"tamam": True, "durum": {
            "acik": True, "parlaklik": 40}})
    assert lamba.durum_sayisi == 1


def test_eylemden_sonra_durum_tazelenir(sayan_servis):
    taban, lamba = sayan_servis
    _get(taban, "/durum/lamba")
    _post(taban, "/eylem/lamba/ac")
    _get(taban, "/durum/lamba")
    assert lamba.durum_sayisi == 2
    _post(taban, "/rutin/ac")
    _get(taban, "/durum/lamba")
    assert lamba.durum_sayisi == 3


def test_durum_hatasi_502_ve_o_da_onbelleklenir(sayan_servis):
    taban, lamba = sayan_servis
    lamba.bozuk = True
    for _ in range(2):
        kod, govde = _get_hatali(taban, "/durum/lamba")
        assert kod == 502
        assert "ulasilamiyor" in govde["hata"]
    assert lamba.durum_sayisi == 1


def test_durum_bilinmeyen_cihaz_404(sayan_servis):
    taban, _ = sayan_servis
    assert _get_hatali(taban, "/durum/yok")[0] == 404


def test_durum_bildirmeyen_cihaz_404(servis):
    # SahteSurucu "durum" eylemini bilmiyor (KeyError).
    taban, _ = servis
    assert _get_hatali(taban, "/durum/salon_isik")[0] == 404


def test_okuma_surerken_eylem_gelirse_eski_durum_saklanmaz(sayan_servis):
    """Yoklama cihazdayken 'ac' gelirse, donen (eylem oncesi) durum
    onbellege girmez: bir sonraki soru cihaza yeniden gider."""
    taban, lamba = sayan_servis
    basladi, devam = threading.Event(), threading.Event()
    asil = lamba.eylem

    def yavas(ad, deger=None):
        if ad == "durum" and not devam.is_set():
            basladi.set()
            devam.wait(5)
        return asil(ad, deger)

    lamba.eylem = yavas
    okuyan = threading.Thread(target=_get, args=(taban, "/durum/lamba"))
    okuyan.start()
    assert basladi.wait(5)
    sunucu._durum_unut(["lamba"])   # araya eylem girdi
    devam.set()
    okuyan.join(5)
    assert lamba.durum_sayisi == 1
    _get(taban, "/durum/lamba")
    assert lamba.durum_sayisi == 2  # onbellekten degil, cihazdan
    _get(taban, "/durum/lamba")
    assert lamba.durum_sayisi == 2  # bu kez onbellekten


def test_bilinmeyen_ad_hata_mesajinda_soylenir(servis):
    """Ses araci bu mesaji Claude'a iletir; hangi ad yanlis, belli olsun."""
    taban, _ = servis
    assert _post(taban, "/eylem/yok/ac")[1]["hata"] == "bilinmeyen cihaz: yok"
    assert _post(taban, "/eylem/salon_isik/ucus")[1]["hata"] == \
        "bilinmeyen eylem: ucus"
    uzun = _post(taban, "/eylem/salon_isik/" + "x" * 500)[1]["hata"]
    assert len(uzun) < 100
