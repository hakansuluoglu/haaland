"""Sunucu, bu bilgisayar KESIN ev aginda degilken (ev agi denetimi: baska_ag
/ ag_yok):
  - yerel cihazlara komut / durum sorgusu GONDERMEZ (POST /eylem, /komut,
    /rutin; GET /durum) — sabit Turkce cevap; bulut cihazlari calisir;
  - bu makinenin kendisi disindaki istemcilere hicbir sey vermez.
Emin olunamayan durumlarda (okunamadi, ogrenilmedi) ikisi de engellemez.

Her sey sahte (test_evagi'nin dunyasi); asagidaki emniyet, sahtelenmemis bir
dikis kalirsa testi patlatir. Baska istemci, Istek._istemci degistirilerek
canlandirilir (sunucu yalniz 127.0.0.1'i dinler)."""
import http.client
import json
import threading

import pytest

from ev import ag as ag_, evagi, onarim, saglik, sunucu
from ev.tests.test_evagi import (GECIT, GECIT_MAC, EvDunya, EvKalici, Saat,
                                 _evden_cik)
from ev.tests.test_onarim import BENIM, SahteStrateji, SahteSurucu

EVDE_DEGIL = "Ev ağında değilim; cihazlara ulaşamam"
REDDI = {"hata": "Ev ağında değilim; erişim kapalı"}
YABANCI = "192.168.1.77"


@pytest.fixture(autouse=True)
def gercek_ag_yasak(monkeypatch):
    def yasak(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")

    for ad in ("varsayilan_gecit", "komsu_tablosu", "durt", "supur",
               "kapi_acik", "yerel_adres", "_calistir"):
        monkeypatch.setattr(ag_, ad, yasak)


class KomutSurucu(SahteSurucu):
    """Yerel cihaz: aldigi her eylemi yazar."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cagrilar = []

    def eylem(self, ad, deger=None):
        if ad not in ("ac", "kapat", "durum"):
            raise KeyError(ad)
        self.cagrilar.append((ad, deger))
        return {"acik": True} if ad == "durum" else None


class BulutSurucu:
    """Bulut cihazi (kaydinda adres yok): her yerden calisir."""

    def __init__(self):
        self.cagrilar, self.yoklama = [], 0

    def eylem(self, ad, deger=None):
        if ad not in ("ac", "kapat", "durum"):
            raise KeyError(ad)
        self.cagrilar.append((ad, deger))
        return {"acik": False} if ad == "durum" else None

    def saglik(self):
        self.yoklama += 1


def _kayit():
    def yerel(ad, son, kimlik):
        return {"ad": ad, "oda": "salon", "tur": "isik", "surucu": "sahte",
                "adres": "192.168.1.%d" % son, "kimlik": kimlik,
                "takma_adlar": []}

    return {
        "lamba": yerel("Lamba", 11, "k0"),
        "abajur": yerel("Abajur", 12, "k1"),
        "avize": yerel("Avize", 13, "k2"),
        "bulut_lamba": {"ad": "Bulut lamba", "oda": "salon", "tur": "isik",
                        "surucu": "bulut", "takma_adlar": []},
        "kahve": {"ad": "Kahve", "oda": "mutfak", "tur": "diger",
                  "surucu": "bulut", "takma_adlar": ["kahve makinesi"]}}


RUTINLER = {
    "iyi_geceler": {"baslik": "İyi geceler", "tetik": ["iyi geceler"],
                    "eylemler": [{"cihaz": "lamba", "eylem": "kapat"},
                                 {"cihaz": "bulut_lamba", "eylem": "kapat"},
                                 {"cihaz": "abajur", "eylem": "kapat"}]},
    "film": {"baslik": "Film", "tetik": ["film modu"],
             "eylemler": [{"cihaz": "lamba", "eylem": "kapat"},
                          {"cihaz": "avize", "eylem": "kapat"}]},
    "sabah": {"baslik": "Sabah", "tetik": ["günaydın"],
              "eylemler": [{"cihaz": "kahve", "eylem": "ac"}]},
}


class Ortam:
    """Calisan sunucu + ev agi denetimli saglik takibi + sahte dunya."""

    def __init__(self, taninmis=True, onarimli=True):
        self.dunya, self.saat = EvDunya(), Saat()
        self.cihazlar = _kayit()
        for c in self.cihazlar.values():
            if "adres" in c:
                self.dunya.koy(c["adres"], kimlik=c["kimlik"])
        self.suruculer = {
            k: (KomutSurucu(c, self.dunya) if "adres" in c else BulutSurucu())
            for k, c in self.cihazlar.items()}
        self.kalici = EvKalici()
        if taninmis:
            self.kalici.gecitler = [{"adres": GECIT,
                                     "mac": ag_.mac_yaz(GECIT_MAC)}]
        ag = self.dunya.ag(self.saat)
        self.denetim = evagi.EvAgi(ag, kalici=self.kalici, saat=self.saat,
                                   duvar=self.saat)
        self.onarici = None
        if onarimli:
            self.onarici = onarim.Onarici(
                self.cihazlar, self.suruculer, ag=ag, kalici=self.kalici,
                stratejiler={"sahte": SahteStrateji(self.dunya)},
                saat=self.saat, ev_agi=self.denetim)
        self.bekleyen, self.bildirimler = [], []
        self.takip = saglik.SaglikTakibi(
            self.suruculer, self.cihazlar, esik=1, onarici=self.onarici,
            bildir=self.bildirimler.append, saat=self.saat, sayac=self.saat,
            arkada=self.bekleyen.append,
            ev_agi=None if onarimli else self.denetim)
        sunucu.kur(self.cihazlar, {}, self.suruculer,
                   json.loads(json.dumps(RUTINLER)), self.takip)
        self.sunucu = sunucu.sunucu_olustur(port=0)
        threading.Thread(target=self.sunucu.serve_forever, daemon=True,
                         kwargs={"poll_interval": 0.02}).start()
        self.port = self.sunucu.server_address[1]

    def cik(self, nasil="baska_modem"):
        """Evden cikar (ya da ag gecidini okunmaz yapar); denetimin
        onbellegi eskir."""
        _evden_cik(self.dunya, nasil)
        self.saat.ilerle(evagi.GECERLILIK_SN)

    def don(self):
        self.dunya.gecit, self.dunya.benim = GECIT, BENIM
        self.dunya.koy(GECIT, tur="modem", mac=GECIT_MAC)
        self.saat.ilerle(evagi.GECERLILIK_SN)

    def yerele_giden(self):
        """Yerel cihazlara / yerel aga cikan her sey."""
        return {"eylem": sum(len(s.cagrilar) for s in self.suruculer.values()
                             if isinstance(s, KomutSurucu)),
                "saglik": sum(len(s.saglik_adresleri)
                              for s in self.suruculer.values()
                              if isinstance(s, KomutSurucu)),
                "yoklama": len(self.dunya.yoklananlar),
                "kesif": self.dunya.kesifler,
                "supurme": self.dunya.supurmeler,
                "kapi": len(self.dunya.kapi_denemeleri)}

    def buluta_giden(self):
        return sum(len(s.cagrilar) for s in self.suruculer.values()
                   if isinstance(s, BulutSurucu))

    def iste(self, yontem, yol, govde=None, basliklar=None):
        baglanti = http.client.HTTPConnection("127.0.0.1", self.port,
                                              timeout=5)
        try:
            if isinstance(govde, str):
                govde = govde.encode("utf-8")
            baglanti.request(yontem, yol, body=govde,
                             headers=basliklar or {})
            yanit = baglanti.getresponse()
            metin = yanit.read().decode("utf-8", "replace")
        finally:
            baglanti.close()
        try:
            return yanit.status, json.loads(metin)
        except ValueError:
            return yanit.status, metin

    def kapat(self):
        self.sunucu.shutdown()
        self.sunucu.server_close()


SIFIR = {"eylem": 0, "saglik": 0, "yoklama": 0, "kesif": 0, "supurme": 0,
         "kapi": 0}


@pytest.fixture()
def o():
    ortam = Ortam()
    yield ortam
    ortam.kapat()


@pytest.fixture()
def yabanci(monkeypatch):
    """Istekler baska bir makineden geliyormus gibi."""
    monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: YABANCI)


# --- evdeyken: her sey eskisi gibi ---

def test_evdeyken_komutlar_ve_durum_calisir(o):
    assert o.iste("POST", "/eylem/lamba/kapat") == (200, {"tamam": True})
    assert o.iste("GET", "/durum/lamba") == (
        200, {"tamam": True, "durum": {"acik": True}})
    assert o.iste("POST", "/komut", "salon ışığını kapat") == (
        200, {"cevap": "tamam"})
    kod, govde = o.iste("POST", "/rutin/iyi_geceler")
    assert (kod, govde["ozet"]) == (200, "iyi geceler — tamam")
    assert all(a["tamam"] and "atlandi" not in a for a in govde["adimlar"])
    assert o.suruculer["lamba"].cagrilar == [
        ("kapat", None), ("durum", None), ("kapat", None), ("kapat", None)]


def test_evdeyken_baska_istemci_de_cevap_alir(o, yabanci):
    assert o.iste("GET", "/cihazlar")[0] == 200
    assert o.iste("POST", "/eylem/lamba/kapat") == (200, {"tamam": True})


# --- kesin evde degil: yerel cihaza hicbir sey gitmez ---

@pytest.mark.parametrize("nasil", ["baska_modem", "ag_yok"])
def test_evde_degilken_yerel_cihaza_eylem_gitmez(o, nasil):
    o.cik(nasil)
    for yol in ("/eylem/lamba/kapat", "/eylem/lamba/durum",
                "/eylem/abajur/ac", "/eylem/lamba/boyle_eylem_yok"):
        assert o.iste("POST", yol, json.dumps({"deger": 5})) == (
            503, {"hata": EVDE_DEGIL})
    assert o.yerele_giden() == SIFIR
    # bilinmeyen cihaz yine 404 (govde bicimi de eskisi gibi denetlenir)
    assert o.iste("POST", "/eylem/yok/ac")[0] == 404
    assert o.iste("POST", "/eylem/lamba/ac", "{bozuk")[0] == 400


def test_evde_degilken_bulut_cihazi_calisir(o):
    o.cik()
    assert o.iste("POST", "/eylem/kahve/ac") == (200, {"tamam": True})
    assert o.iste("GET", "/durum/kahve") == (
        200, {"tamam": True, "durum": {"acik": False}})
    assert o.suruculer["kahve"].cagrilar == [("ac", None), ("durum", None)]
    assert o.yerele_giden() == SIFIR


def test_evde_degilken_durum_onbellekten_de_sunulmaz_donunce_duzelir(o):
    assert o.iste("GET", "/durum/lamba")[0] == 200       # evde: onbellege
    o.cik()
    for _ in range(3):
        assert o.iste("GET", "/durum/lamba") == (503, {"hata": EVDE_DEGIL})
    assert o.suruculer["lamba"].cagrilar == [("durum", None)]
    o.don()
    assert o.iste("POST", "/eylem/lamba/ac") == (200, {"tamam": True})
    assert o.iste("GET", "/durum/lamba")[0] == 200       # ret saklanmadi
    assert o.suruculer["lamba"].cagrilar[1:] == [("ac", None),
                                                 ("durum", None)]


def test_evde_degilken_komut_sabit_cevap_sohbete_dusmez(o):
    """Ses koprusu (yazilim/ses/ev_koprusu.py) yalniz 200'un `cevap`ini
    soyler; hata kodu cumleyi sohbete dusururdu."""
    o.cik()
    assert o.iste("POST", "/komut", "lambayı kapat") == (
        200, {"cevap": EVDE_DEGIL})
    assert o.iste("POST", "/komut", "film modu") == (
        200, {"cevap": EVDE_DEGIL})                  # hepsi yerel rutin
    assert o.yerele_giden() == SIFIR and o.buluta_giden() == 0
    assert o.iste("POST", "/komut", "bugün hava güzel")[0] == 404


def test_evde_degilken_karisik_komut_bulutu_calistirir_yereli_atlar(o):
    o.cik()
    assert o.iste("POST", "/komut", "salon ışığını kapat") == (
        200, {"cevap": "tamam. Ev ağında değilim; Abajur, Avize ve Lamba "
                       "atlandı"})
    assert o.suruculer["bulut_lamba"].cagrilar == [("kapat", None)]
    assert o.iste("POST", "/komut", "kahve makinesini aç") == (
        200, {"cevap": "tamam"})
    assert o.yerele_giden() == SIFIR


def test_evde_degilken_karisik_rutin_bulut_adimi_kosar_yerel_atlanir(o):
    o.cik()
    kod, govde = o.iste("POST", "/rutin/iyi_geceler")
    assert kod == 200
    assert govde["ozet"] == ("iyi geceler — tamam. Ev ağında değilim; "
                             "Lamba ve Abajur atlandı")
    assert govde["adimlar"] == [
        {"cihaz": "lamba", "ad": "Lamba", "eylem": "kapat", "deger": None,
         "tamam": False, "hata": EVDE_DEGIL, "atlandi": True},
        {"cihaz": "bulut_lamba", "ad": "Bulut lamba", "eylem": "kapat",
         "deger": None, "tamam": True, "hata": None},
        {"cihaz": "abajur", "ad": "Abajur", "eylem": "kapat", "deger": None,
         "tamam": False, "hata": EVDE_DEGIL, "atlandi": True}]
    assert o.suruculer["bulut_lamba"].cagrilar == [("kapat", None)]
    assert o.yerele_giden() == SIFIR
    # sesli tetikle de ayni cumle
    assert o.iste("POST", "/komut", "iyi geceler")[1]["cevap"] == govde["ozet"]


def test_evde_degilken_yerel_rutin_hicbir_sey_yapmaz_bulut_rutini_calisir(o):
    o.cik()
    kod, govde = o.iste("POST", "/rutin/film")
    assert (kod, govde["ozet"]) == (200, EVDE_DEGIL)
    assert [a["atlandi"] for a in govde["adimlar"]] == [True, True]
    kod, govde = o.iste("POST", "/rutin/sabah")
    assert (kod, govde["ozet"]) == (200, "sabah — tamam")
    assert o.suruculer["kahve"].cagrilar == [("ac", None)]
    assert o.yerele_giden() == SIFIR


def test_cok_cihaz_atlaninca_adlar_sayilmaz(o):
    for i in range(2):
        o.cihazlar["ek%d" % i] = dict(o.cihazlar["lamba"], ad="Ek %d" % i)
        o.suruculer["ek%d" % i] = KomutSurucu(o.cihazlar["ek%d" % i], o.dunya)
    o.cik()
    assert o.iste("POST", "/komut", "salon ışığını kapat")[1]["cevap"] == (
        "tamam. Ev ağında değilim; 5 cihaz atlandı")


def test_evde_degilken_bu_makine_paneli_ve_durumu_gorur(o):
    """Panel "Ev ağında değilim" diyebilsin: bu makineye okuma uclari acik."""
    o.cik()
    for yol in ("/cihazlar", "/saglik", "/", "/odalar", "/rutinler", "/onar"):
        assert o.iste("GET", yol)[0] == 200
    assert o.yerele_giden() == SIFIR        # okuma uclari cihaza dokunmaz
    # /onar'daki durum, komut kapisinin son denetimini gosterir (tur beklemez)
    assert o.iste("POST", "/eylem/lamba/ac")[0] == 503
    ev_agi = o.iste("GET", "/onar")[1]["ev_agi"]
    assert (ev_agi["evde"], ev_agi["durum"]) == (False, "baska_ag")


# --- emin olunamayan durumlar: engel yok ---

@pytest.mark.parametrize("nasil", ["vpn", "gecit_yok", "gecit_cevapsiz"])
def test_emin_degilken_komutlar_ve_istemciler_engellenmez(o, nasil,
                                                          monkeypatch):
    """Evde VPN acik: ag gecidi okunamaz (okunamadi). Saglik/onarim bekler
    ama kullanicinin komutu ve telefonu engellenmez."""
    o.cik(nasil)
    assert o.iste("POST", "/eylem/lamba/kapat") == (200, {"tamam": True})
    assert o.iste("GET", "/durum/lamba")[0] == 200
    assert o.iste("POST", "/komut", "salon ışığını kapat")[1] == {
        "cevap": "tamam"}
    assert o.iste("POST", "/rutin/film")[1]["ozet"] == "film — tamam"
    assert o.denetim.denetle().kod == "okunamadi"
    monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: YABANCI)
    assert o.iste("GET", "/cihazlar")[0] == 200
    assert o.iste("POST", "/eylem/abajur/ac") == (200, {"tamam": True})


def test_ev_agi_hic_taninmamisken_engel_yok(monkeypatch):
    ortam = Ortam(taninmis=False)
    try:
        ortam.dunya.cihazlar[GECIT]["mac"] = "001122334455"
        assert ortam.denetim.denetle().kod == "ogrenilmedi"
        assert ortam.iste("POST", "/eylem/lamba/kapat") == (
            200, {"tamam": True})
        monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: YABANCI)
        assert ortam.iste("GET", "/cihazlar")[0] == 200
    finally:
        ortam.kapat()


def test_denetim_patlarsa_engel_yok(o, monkeypatch, capsys):
    o.cik()
    monkeypatch.setattr(o.denetim, "denetle",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    assert o.iste("POST", "/eylem/lamba/kapat") == (200, {"tamam": True})
    monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: YABANCI)
    assert o.iste("GET", "/cihazlar")[0] == 200
    assert "OSError" in capsys.readouterr().err


def test_denetimsiz_takipte_engel_yok():
    """kur()'a ev agi denetimi olmayan (ya da evde_degil'i hic olmayan) bir
    takip verilirse — testler, panel_demo — davranis eskisiyle ayni."""
    class EskiTakip:
        def durum(self):
            return {}

    surucu = BulutSurucu()
    cihazlar = {"x": dict(_kayit()["lamba"])}
    for takip in (EskiTakip(), saglik.SaglikTakibi({"x": surucu}, cihazlar)):
        sunucu.kur(cihazlar, {}, {"x": surucu}, {}, takip)
        assert sunucu._evde_degil() is False
        assert sunucu._ulasilamayanlar(["x"]) == []


# --- kesin evde degil: baska istemciye hicbir sey ---

YOLLAR = [("GET", "/"), ("GET", "/cihazlar"), ("GET", "/rutinler"),
          ("GET", "/odalar"), ("GET", "/kroki/salon"), ("GET", "/saglik"),
          ("GET", "/onar"), ("GET", "/durum/lamba"), ("GET", "/durum/kahve"),
          ("GET", "/durum/yok"), ("GET", "/yok"),
          ("POST", "/eylem/lamba/kapat"), ("POST", "/eylem/kahve/ac"),
          ("POST", "/eylem/yok/ac"), ("POST", "/rutin/iyi_geceler"),
          ("POST", "/rutin/sabah"), ("POST", "/rutin/yok"),
          ("POST", "/rutinler"), ("POST", "/rutinler/iyi_geceler/sil"),
          ("POST", "/onar"), ("POST", "/komut"), ("POST", "/komut/dene"),
          ("POST", "/yok"),
          ("GET", "/hava")]


@pytest.mark.parametrize("nasil", ["baska_modem", "ag_yok"])
def test_evde_degilken_baska_istemci_her_yolda_ayni_reddi_alir(
        o, yabanci, nasil):
    o.takip.kontrol_turu()                     # evdeyken: saglik verisi olussun
    onceki_yerel, onceki_yoklama = o.yerele_giden(), o.suruculer["kahve"].yoklama
    o.cik(nasil)
    for yontem, yol in YOLLAR:
        govde = "kahve makinesini aç" if yontem == "POST" else None
        kod, yanit = o.iste(yontem, yol, govde)
        assert (kod, yanit) == (403, REDDI), (yontem, yol)
    # cihaza (bulut dahil) hicbir sey gitmedi, tur baslamadi, rutin silinmedi
    assert o.yerele_giden() == onceki_yerel and o.buluta_giden() == 0
    assert o.suruculer["kahve"].yoklama == onceki_yoklama
    assert o.bekleyen == [] and o.takip.elle_durum()["calisiyor"] is False
    assert "iyi_geceler" in sunucu._RUTINLER
    # Host / Origin basliklari da sonucu degistirmez (ayni yanit, once bu kapi)
    for basliklar in ({"Host": "kotu.example.com"},
                      {"Origin": "http://kotu.example.com"},
                      {"X-Forwarded-For": "127.0.0.1"},
                      {"Content-Length": "abc"}):
        assert o.iste("POST", "/eylem/lamba/kapat", None, basliklar) == (
            403, REDDI)
    assert o.yerele_giden() == onceki_yerel


def test_evde_degilken_buyuk_govdeli_yabanci_istek_de_ayni_reddi_alir(
        o, yabanci):
    o.cik()
    assert o.iste("POST", "/komut", "x" * (sunucu.GOVDE_SINIRI + 1)) == (
        403, REDDI)


def test_eve_donunce_baska_istemci_yeniden_cevap_alir(o, yabanci):
    o.cik()
    assert o.iste("GET", "/cihazlar") == (403, REDDI)
    o.don()
    assert o.iste("GET", "/cihazlar")[0] == 200
    assert o.iste("POST", "/eylem/lamba/kapat") == (200, {"tamam": True})


@pytest.mark.parametrize("istemci, yerel, beklenen", [
    ("127.0.0.1", "127.0.0.1", True),
    ("127.8.9.1", None, True),
    ("::1", "::1", True),
    ("::ffff:127.0.0.1", None, True),
    ("192.168.1.63", "192.168.1.63", True),     # kendi ag adresiyle acilmis
    ("::ffff:192.168.1.63", "192.168.1.63", True),
    ("192.168.1.50", "192.168.1.63", False),
    ("192.168.1.50", None, False),
    ("192.168.1.50", "127.0.0.1", False),
    ("fe80::1%en0", "fe80::2%en0", False),
    ("", None, False),
    ("bozuk", "bozuk", False),
    (None, None, False),
])
def test_bu_makine(istemci, yerel, beklenen):
    assert sunucu.bu_makine(istemci, yerel) is beklenen


def test_istemci_soketten_okunur(o):
    """Varsayilan _istemci: baglantinin karsi ucu (test: 127.0.0.1) —
    evde degilken bu makine cevap almaya devam eder, baslik bunu bozamaz."""
    o.cik()
    assert o.iste("GET", "/cihazlar", None,
                  {"X-Forwarded-For": YABANCI})[0] == 200


# --- denetimle saglik takibi birbirini bozmaz ---

def test_istek_kapisi_suren_turu_beklemez(o):
    """evde_degil() tur kilitlerini almaz: bir dakika suren bir tur sirasinda
    da komutlar hemen cevaplanir."""
    o.cik()
    sonuc = []
    with o.takip._tur_kilidi, o.onarici._kilit:
        is_ = threading.Thread(target=lambda: sonuc.append(
            o.takip.evde_degil()), daemon=True)
        is_.start()
        is_.join(2)
    assert sonuc == [True]


def test_istekler_ag_gecidini_durtebilir_saglik_takili_kalmaz(o):
    """Ag gecidinin MAC'i komsu tablosunda yokken gelen istek, turlarla AYNI
    denetimi yapar (o tek paket cikar): onbellege "okunamadi" yazip saglik
    turunu yaniltmaz."""
    o.dunya.cihazlar[GECIT]["tabloda"] = False
    assert o.iste("GET", "/durum/lamba")[0] == 200
    assert o.dunya.durtmeler == [GECIT]
    for _ in range(3):
        o.saat.ilerle(60)
        o.iste("GET", "/durum/lamba")
        o.takip.tik()
    assert o.takip.ev_agi()["durum"] == "evde"
    assert o.takip.durum()["lamba"]["durum"] == "tamam"
    assert o.bildirimler == []


# --- onarim kapali (EV_ONARIM=0): denetim yalniz okur ---

def test_onarimsiz_kipte_de_kesin_disaridayken_engellenir(monkeypatch):
    ortam = Ortam(onarimli=False)
    try:
        assert ortam.iste("POST", "/eylem/lamba/kapat") == (
            200, {"tamam": True})
        ortam.cik()
        assert ortam.iste("POST", "/eylem/lamba/kapat") == (
            503, {"hata": EVDE_DEGIL})
        assert ortam.iste("POST", "/eylem/kahve/ac") == (200, {"tamam": True})
        monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: YABANCI)
        assert ortam.iste("GET", "/cihazlar") == (403, REDDI)
    finally:
        ortam.kapat()


def test_onarimsiz_kipte_denetim_paket_cikarmaz_emin_degilse_engellemez():
    ortam = Ortam(onarimli=False)
    try:
        ortam.dunya.cihazlar[GECIT]["tabloda"] = False     # MAC okunamiyor
        assert ortam.iste("POST", "/eylem/lamba/kapat") == (
            200, {"tamam": True})
        assert ortam.dunya.durtmeler == []
    finally:
        ortam.kapat()


# --- genis yabanci ag (otel, kampus): ag gecidi /24'umuzde degil ---

def test_genis_yabanci_agda_da_komutlar_ve_baska_istemciler_engellenir(
        o, monkeypatch):
    o.dunya.benim, o.dunya.gecit = "10.20.37.5", "10.20.0.1"
    o.dunya.koy("10.20.0.1", tur="modem", mac="001122334455")
    o.saat.ilerle(evagi.GECERLILIK_SN)
    assert o.iste("POST", "/eylem/lamba/kapat") == (503, {"hata": EVDE_DEGIL})
    assert o.iste("POST", "/komut", "lambayı kapat")[1] == {
        "cevap": EVDE_DEGIL}
    assert o.iste("POST", "/eylem/kahve/ac") == (200, {"tamam": True})
    monkeypatch.setattr(sunucu.Istek, "_istemci", lambda self: YABANCI)
    assert o.iste("GET", "/cihazlar") == (403, REDDI)
    assert o.yerele_giden() == SIFIR and o.dunya.durtmeler == []


# --- hava: internetten gelir, ev agindaki cihazlardan degil ---

def test_evde_degilken_bu_makine_hava_sorabilir_cihaza_bir_sey_gitmez(
        o, monkeypatch):
    class Hava:
        def cumle(self, gun="bugun"):
            return "Şu an 9 derece, hava açık."

        def ozet(self):
            return {"bugun": "Şu an 9 derece, hava açık.",
                    "yarin": "Yarın hava kapalı."}

    monkeypatch.setattr(sunucu, "_HAVA", Hava())
    o.cik()
    onceki_yerel = o.yerele_giden()
    assert o.iste("POST", "/komut", "hava nasıl") == (
        200, {"cevap": "Şu an 9 derece, hava açık."})
    kod, govde = o.iste("GET", "/hava")
    assert (kod, govde["yarin"]) == (200, "Yarın hava kapalı.")
    assert o.yerele_giden() == onceki_yerel and o.buluta_giden() == 0
