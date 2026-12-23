"""`GET /onar`, `POST /onar` ve zenginlesen `GET /saglik`.

Her sey sahte: sahte ag, sahte marka stratejisi, sahte surucu (test_onarim'in
sahte dunyasi). Elle tur, testin elindeki kuyruga dusen islevle kosturulur —
is parcacigi yarisi yok, gercek aga/dosyaya dokunulmaz."""
import http.client
import json
import threading

import pytest

from ev import onarim, saglik, sunucu
from ev.tests.test_onarim import (Dunya, SahteKalici, SahteStrateji,
                                  SahteSurucu)

SIR = "COK-GIZLI-ANAHTAR-123"
ESKI, YENI = "192.168.1.7", "192.168.1.23"
KIMLIK = "00005e005391"


class DurumluSurucu(SahteSurucu):
    """Sunucunun bekledigi eylem() ile; durum okurken hangi adrese gittigini
    yazar."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.durum_adresleri = []

    def eylem(self, ad, deger=None):
        if ad != "durum":
            raise KeyError(ad)
        self.durum_adresleri.append(self.cihaz["adres"])
        self.saglik()
        return {"acik": True}


class SirSacanSurucu(DurumluSurucu):
    def saglik(self):
        raise OSError("ulasilamadi: %s anahtar %s kimlik %s"
                      % (self.cihaz["adres"], SIR, KIMLIK))


def _ham(port, yontem, yol, govde=None, basliklar=None):
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        baglanti.request(yontem, yol, body=govde, headers=basliklar or {})
        yanit = baglanti.getresponse()
        return yanit.status, yanit.read().decode("utf-8", "replace")
    finally:
        baglanti.close()


def _json(port, yontem, yol, govde=None, basliklar=None):
    kod, metin = _ham(port, yontem, yol, govde, basliklar)
    return kod, json.loads(metin)


class Ortam:
    """Calisan sunucu + sahte dunya + bekleyen elle turlar."""

    def __init__(self, onarimli=True, surucu_sinifi=DurumluSurucu):
        self.dunya = Dunya()
        self.dunya.koy(ESKI, kimlik=KIMLIK)
        self.dunya.koy("192.168.1.9", kimlik="bbb")
        self.cihazlar = {
            "sol": {"ad": "TV solu", "oda": "salon", "tur": "isik",
                    "surucu": "sahte", "adres": ESKI, "kimlik": KIMLIK,
                    "takma_adlar": []},
            "sag": {"ad": "TV sağı", "oda": "salon", "tur": "isik",
                    "surucu": "sahte", "adres": "192.168.1.9",
                    "kimlik": "bbb", "takma_adlar": []}}
        self.suruculer = {
            "sol": surucu_sinifi(self.cihazlar["sol"], self.dunya),
            "sag": DurumluSurucu(self.cihazlar["sag"], self.dunya)}
        self.kalici = SahteKalici()
        self.bekleyen = []
        onarici = None
        if onarimli:
            onarici = onarim.Onarici(
                self.cihazlar, self.suruculer, ag=self.dunya.ag(),
                kalici=self.kalici,
                stratejiler={"sahte": SahteStrateji(self.dunya)},
                degisince=lambda kimlik: sunucu._durum_unut([kimlik]),
                saat=lambda: 0.0)
        self.takip = saglik.SaglikTakibi(
            self.suruculer, self.cihazlar, esik=1, onarici=onarici,
            arkada=self.bekleyen.append)
        sunucu.kur(self.cihazlar, {"bir_token": SIR}, self.suruculer, {},
                   self.takip)
        self.sunucu = sunucu.sunucu_olustur(port=0)
        threading.Thread(target=self.sunucu.serve_forever, daemon=True,
                         kwargs={"poll_interval": 0.02}).start()
        self.port = self.sunucu.server_address[1]

    def kostur(self):
        """Kuyruktaki elle turu simdi kosturur (arka plan is parcacigi)."""
        self.bekleyen.pop(0)()

    def kapat(self):
        self.sunucu.shutdown()
        self.sunucu.server_close()


@pytest.fixture()
def ortam():
    o = Ortam()
    yield o
    o.kapat()


@pytest.fixture()
def onarimsiz():
    o = Ortam(onarimli=False)
    yield o
    o.kapat()


# --- GET /onar ---

def test_hic_tur_kosmadan_get_onar(ortam):
    # ev_agi: bu ortamda ev agi denetimi yok (None); denetimli hali
    # test_evagi_sunucu.py'de
    assert _json(ortam.port, "GET", "/onar") == (200, {
        "calisiyor": False, "baslangic": None, "onarim": True,
        "ev_agi": None, "son": None})


def test_post_onar_hemen_202_doner_tur_arkada_kosar(ortam):
    kod, govde = _json(ortam.port, "POST", "/onar", govde=b"")
    assert kod == 202
    assert govde["basladi"] is True and govde["calisiyor"] is True
    assert isinstance(govde["baslangic"], int) and govde["son"] is None
    assert len(ortam.bekleyen) == 1                  # istek turu beklemedi
    assert ortam.suruculer["sol"].saglik_adresleri == []
    ortam.kostur()
    kod, govde = _json(ortam.port, "GET", "/onar")
    assert kod == 200 and govde["calisiyor"] is False
    son = govde["son"]
    assert son["hata"] is None and son["bitis"] >= son["baslangic"]
    assert son["ozet"] == {"toplam": 2, "tamam": 2, "onarildi": 0,
                           "kapali": 0, "ag_yok": 0, "sorunlu": 0}
    assert son["cihazlar"]["sol"] == {
        "ad": "TV solu", "durum": "tamam",
        "mesaj": son["cihazlar"]["sol"]["mesaj"], "hata": None,
        "eski_adres": None, "yeni_adres": None, "onarilabilir": True,
        "kimlik_var": True, "kimlik_turu": "sahte kimlik",
        "ogrenildi": False, "kalici": None}
    assert son["cihazlar"]["sol"]["mesaj"]


def test_adresi_degisen_cihaz_onarilir_ve_eski_yeni_adres_gorunur(ortam):
    port = ortam.port
    assert _json(port, "GET", "/durum/sol")[0] == 200       # onbellege girdi
    ortam.dunya.tasi(ESKI, YENI)
    assert _json(port, "GET", "/durum/sol")[0] == 200       # bayat onbellek
    assert ortam.suruculer["sol"].durum_adresleri == [ESKI]

    assert _json(port, "POST", "/onar", govde=b"")[0] == 202
    ortam.kostur()
    son = _json(port, "GET", "/onar")[1]["son"]
    c = son["cihazlar"]["sol"]
    assert c["durum"] == "onarildi" and c["kalici"] is True
    assert (c["eski_adres"], c["yeni_adres"]) == (ESKI, YENI)
    assert c["hata"] is None or ESKI not in c["hata"]
    assert son["cihazlar"]["sag"]["durum"] == "tamam"
    assert son["ozet"] == {"toplam": 2, "tamam": 1, "onarildi": 1,
                           "kapali": 0, "ag_yok": 0, "sorunlu": 0}
    # calisan surucu yeni adreste, kalici kayit yazildi
    assert ortam.cihazlar["sol"]["adres"] == YENI
    assert ("adres", "sol", YENI) in ortam.kalici.yazilan
    # durum onbellegi atildi: sonraki soru yeni adrese gider
    assert _json(port, "GET", "/durum/sol")[0] == 200
    assert ortam.suruculer["sol"].durum_adresleri == [ESKI, YENI]
    # kimlik degeri hicbir yanitta yok; adres yalniz /onar'da
    assert KIMLIK not in json.dumps(_json(port, "GET", "/onar")[1])
    for yol in ("/saglik", "/cihazlar"):
        metin = _ham(port, "GET", yol)[1]
        assert "192.168" not in metin and KIMLIK not in metin, yol
    saglik_sol = _json(port, "GET", "/saglik")[1]["sol"]
    assert saglik_sol["kopuk"] is False and saglik_sol["durum"] == "tamam"
    assert saglik_sol["onarim"]["durum"] == "onarildi"


def test_bulunamayan_cihaz_kopuk_ve_sorunlu_sayilir(ortam):
    del ortam.dunya.cihazlar[ESKI]
    _json(ortam.port, "POST", "/onar", govde=b"")
    ortam.kostur()
    son = _json(ortam.port, "GET", "/onar")[1]["son"]
    c = son["cihazlar"]["sol"]
    assert c["durum"] == "kopuk" and c["hata"] == "ulasilamadi"
    assert c["eski_adres"] is None and c["yeni_adres"] is None
    assert son["ozet"]["sorunlu"] == 1 and son["ozet"]["tamam"] == 1
    assert ortam.cihazlar["sol"]["adres"] == ESKI           # dokunulmadi
    d = _json(ortam.port, "GET", "/saglik")[1]["sol"]
    assert d["kopuk"] is True and d["durum"] == "kopuk"
    assert d["ulasiliyor"] is False and d["hata_ozeti"] == "ulasilamadi"
    assert isinstance(d["kopuk_baslangic"], int)


def test_baska_cihaz_cevap_veriyorsa_kayit_cevrilmez(ortam):
    # ayni adreste artik BASKA bir lamba var; bizimki agda yok
    ortam.dunya.cihazlar[ESKI]["kimlik"] = "yabanci"
    _json(ortam.port, "POST", "/onar", govde=b"")
    ortam.kostur()
    c = _json(ortam.port, "GET", "/onar")[1]["son"]["cihazlar"]["sol"]
    assert c["durum"] == "yanlis_cihaz"
    assert c["eski_adres"] is None and c["yeni_adres"] is None
    assert ortam.cihazlar["sol"]["adres"] == ESKI
    assert ortam.kalici.yazilan == []


def test_suren_tur_varken_ikinci_istek_yenisini_baslatmaz(ortam):
    ilk = _json(ortam.port, "POST", "/onar", govde=b"")[1]
    kod, ikinci = _json(ortam.port, "POST", "/onar", govde=b"")
    assert kod == 202
    assert ikinci["basladi"] is False and ikinci["calisiyor"] is True
    assert ikinci["baslangic"] == ilk["baslangic"]
    assert _json(ortam.port, "GET", "/onar")[1]["calisiyor"] is True
    assert len(ortam.bekleyen) == 1
    ortam.kostur()
    ucuncu = _json(ortam.port, "POST", "/onar", govde=b"")[1]
    assert ucuncu["basladi"] is True
    assert ucuncu["son"] is not None        # onceki turun sonucu hala okunur
    assert len(ortam.bekleyen) == 1


def test_onarim_kapaliyken_post_onar_duz_yoklama_yapar(onarimsiz):
    o = onarimsiz
    del o.dunya.cihazlar[ESKI]
    kod, govde = _json(o.port, "POST", "/onar", govde=b"")
    assert kod == 202 and govde["onarim"] is False
    o.kostur()
    govde = _json(o.port, "GET", "/onar")[1]
    assert govde["onarim"] is False
    c = govde["son"]["cihazlar"]
    assert c["sol"]["durum"] == "kopuk" and c["sag"]["durum"] == "tamam"
    assert c["sol"]["onarilabilir"] is False
    assert c["sol"]["kimlik_var"] is False
    assert c["sol"]["eski_adres"] is None and c["sol"]["yeni_adres"] is None
    assert o.cihazlar["sol"]["adres"] == ESKI


# --- guvenlik ---

def test_onar_sonucu_sir_ve_kimlik_sizdirmaz():
    o = Ortam(surucu_sinifi=SirSacanSurucu)
    try:
        _json(o.port, "POST", "/onar", govde=b"")
        o.kostur()
        for yol in ("/onar", "/saglik"):
            metin = _ham(o.port, "GET", yol)[1]
            assert SIR not in metin and KIMLIK not in metin, yol
            assert ESKI not in metin, yol
        c = _json(o.port, "GET", "/onar")[1]["son"]["cihazlar"]["sol"]
        assert "***" in c["hata"]
    finally:
        o.kapat()


def test_onarimdan_sonra_eski_adres_hata_metinlerinden_ayiklanir(ortam):
    ortam.dunya.tasi(ESKI, YENI)
    _json(ortam.port, "POST", "/onar", govde=b"")
    ortam.kostur()
    assert ortam.takip.eski_adresler() == {ESKI}
    # kayitta artik yeni adres var; eski adres gecen bir hata metni yine de
    # ayiklanir
    assert sunucu._temiz("baglanti %s reddetti, %s denendi"
                         % (ESKI, YENI)) == "baglanti *** reddetti, *** denendi"


def test_baska_siteden_post_onar_reddedilir(ortam):
    for origin in ("http://kotu.example", "null"):
        kod, _ = _ham(ortam.port, "POST", "/onar", govde=b"",
                      basliklar={"Origin": origin})
        assert kod == 403, origin
    kod, _ = _ham(ortam.port, "POST", "/onar", govde=b"",
                  basliklar={"Host": "kotu.example"})
    assert kod == 403
    kod, _ = _ham(ortam.port, "GET", "/onar",
                  basliklar={"Host": "kotu.example"})
    assert kod == 403
    assert ortam.bekleyen == []                      # hicbiri tur baslatmadi


def test_ayni_siteden_post_onar_gecer(ortam):
    kod, _ = _ham(ortam.port, "POST", "/onar", govde=b"",
                  basliklar={"Origin": "http://127.0.0.1:%d" % ortam.port})
    assert kod == 202 and len(ortam.bekleyen) == 1


def test_post_onar_govdesi_okunur_ama_kullanilmaz(ortam):
    """Istekten hicbir sey alinmaz: adres/dosya yolu iceren govde etkisiz."""
    govde = json.dumps({"adres": "10.0.0.1", "dosya": "/etc/passwd",
                        "kimlik": "sol"}).encode()
    kod, yanit = _json(ortam.port, "POST", "/onar", govde=govde,
                       basliklar={"Content-Type": "application/json"})
    assert kod == 202 and yanit["basladi"] is True
    ortam.kostur()
    assert ortam.cihazlar["sol"]["adres"] == ESKI
    assert ortam.kalici.yazilan == []
    # bozuk govde de sorun degil
    kod, _ = _json(ortam.port, "POST", "/onar", govde=b"{bozuk")
    assert kod == 202


def test_post_onar_buyuk_govde_413_tur_baslamaz(ortam):
    buyuk = b"x" * (sunucu.GOVDE_SINIRI + 1)
    kod, yanit = _json(ortam.port, "POST", "/onar", govde=buyuk)
    assert kod == 413 and "hata" in yanit
    assert ortam.bekleyen == []


def test_onar_alt_yollari_yok(ortam):
    for yontem, yol in (("GET", "/onar/sol"), ("POST", "/onar/sol"),
                        ("POST", "/onar/../gizli.json")):
        kod, _ = _ham(ortam.port, yontem, yol, govde=b"")
        assert kod == 404, (yontem, yol)
    assert ortam.bekleyen == []


# --- GET /saglik: eski alanlar durur, yenileri eklenir ---

def test_saglik_geriye_uyumlu_ve_zengin(ortam):
    kod, govde = _json(ortam.port, "GET", "/saglik")
    assert kod == 200
    assert govde["sol"]["kopuk"] is False and govde["sol"]["hata"] is None
    assert govde["sol"]["durum"] == "bekliyor"
    ortam.takip.kontrol_turu()
    govde = _json(ortam.port, "GET", "/saglik")[1]
    assert set(govde) == {"sol", "sag"}
    assert set(govde["sol"]) == {
        "kopuk", "hata", "durum", "ulasiliyor", "hata_ozeti", "son_basari",
        "son_kontrol", "kopuk_baslangic", "kopuk_sure_sn", "ardisik_hata",
        "onarim"}
    assert govde["sol"]["durum"] == "tamam"
    assert isinstance(govde["sol"]["son_basari"], int)


# --- calistir(): baglanti semasi ---

@pytest.mark.parametrize("deger, beklenen", [
    (None, True), ("", True), ("1", True), ("evet", True),
    ("0", False), ("hayir", False), ("kapali", False), (" OFF ", False),
    ("false", False),
])
def test_onarim_acik(deger, beklenen):
    ortam = {} if deger is None else {"EV_ONARIM": deger}
    assert sunucu.onarim_acik(ortam) is beklenen


def test_ogrenilen_satirlari_yalniz_gecerli_adresi_soyler():
    cihazlar = {"sol": {"adres": YENI}, "sag": {"adres": "192.168.1.9"}}
    ogrenilen = {
        "sol": {"adres": YENI, "kayitli_adres": ESKI},
        # cihazlar.json elle degismis: kaplama uygulanmadi, soylenmez
        "sag": {"adres": "192.168.1.40", "kayitli_adres": "192.168.1.8"},
        "yok": {"adres": "192.168.1.57", "kayitli_adres": "192.168.1.3"},
        "alanli": {"alanlar": {"ag_mac": "x"}}}
    assert sunucu._ogrenilen_satirlari(cihazlar, ogrenilen) == [
        "sol: %s (cihazlar.json'da %s)" % (YENI, ESKI)]


def _calistir(monkeypatch, cihazlar):
    """calistir()'i gercek kayda, aga, dosyaya dokunmadan kosturur ->
    (onarici kurulus argumanlari | None, saglik takibi)."""
    kurulan = {}

    class SahteSunucu:
        def serve_forever(self):
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    class SahteOgrenilen:
        def oku(self):
            return {"sol": {"adres": YENI, "kayitli_adres": ESKI}}

        def ev_agi_oku(self):
            return kurulan.get("gecitler", [])

    class SahteOnarici:
        def __init__(self, cihazlar, suruculer, **secenekler):
            kurulan["onarici"] = dict(secenekler, cihazlar=cihazlar,
                                      suruculer=suruculer)

        def eski_adresler(self):
            return set()

    suruculer = {"sol": object()}
    monkeypatch.setattr(sunucu.kayit, "yukle", lambda: (cihazlar, {}))
    monkeypatch.setattr(sunucu.kayit, "Ogrenilen", SahteOgrenilen)
    monkeypatch.setattr(sunucu.onarim, "Onarici", SahteOnarici)
    monkeypatch.setattr(sunucu.surucu, "olustur", lambda c, g: suruculer)
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: {})
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat",
                        lambda takip: kurulan.setdefault("takip", takip))
    monkeypatch.setattr(sunucu, "sunucu_olustur",
                        lambda port, host: SahteSunucu())
    sunucu.calistir(port=8757)
    return kurulan.get("onarici"), kurulan["takip"], suruculer


def test_calistir_onariciyi_ayni_sozluklerle_kurar(monkeypatch, capsys):
    monkeypatch.delenv("EV_ONARIM", raising=False)
    monkeypatch.delenv("EV_HOST", raising=False)
    cihazlar = {"sol": {"ad": "TV solu", "surucu": "wiz", "adres": YENI}}
    onarici, takip, suruculer = _calistir(monkeypatch, cihazlar)
    assert onarici["cihazlar"] is cihazlar       # yerinde degisecek sozluk
    assert onarici["suruculer"] is suruculer
    assert onarici["kalici"].oku()               # kalici kayit bagli
    # ev agi denetimi bagli, onariciyla AYNI ag nesnesini kullaniyor
    assert isinstance(onarici["ev_agi"], sunucu.evagi.EvAgi)
    assert onarici["ev_agi"]._ag is onarici["ag"]
    assert onarici["ev_agi"]._kalici is onarici["kalici"]
    assert takip._ev_agi is None                 # denetimi onarici yapar
    assert takip.onarim_var() is True
    assert sunucu._TAKIP is takip
    # adres degisince o cihazin durum onbellegi atilir
    sunucu._DURUM["sol"] = (0.0, 200, {"tamam": True})
    onarici["degisince"]("sol")
    assert "sol" not in sunucu._DURUM and sunucu._DURUM_NESLI["sol"] == 1
    cikti = capsys.readouterr().out
    assert "ogrenilen adres — sol: %s (cihazlar.json'da %s)" % (YENI,
                                                              ESKI) in cikti


def test_calistir_ev_onarim_0_ile_onaricisiz(monkeypatch, capsys):
    monkeypatch.setenv("EV_ONARIM", "0")
    monkeypatch.delenv("EV_HOST", raising=False)
    onarici, takip, _ = _calistir(
        monkeypatch, {"sol": {"ad": "TV solu", "surucu": "wiz",
                              "adres": YENI}})
    assert onarici is None and takip.onarim_var() is False
    # onarim kapali: ev agi denetimi yalniz okuyan haliyle saglik takibinde
    assert isinstance(takip._ev_agi, sunucu.evagi.EvAgi)
    assert "ogrenilen adres" not in capsys.readouterr().out


# --- ev agi denetimi: GET /onar `ev_agi`, evde degilken hicbir sey gitmez ---

@pytest.fixture(autouse=True)
def gercek_ag_yasak(monkeypatch):
    """Emniyet: bu dosyadaki hicbir test gercek `route` / `arp` calistiramaz,
    gercek paket gonderemez."""
    from ev import ag as ag_

    def yasak(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")

    for ad in ("varsayilan_gecit", "komsu_tablosu", "durt", "supur",
               "kapi_acik", "yerel_adres", "_calistir"):
        monkeypatch.setattr(ag_, ad, yasak)


class EvOrtami:
    """Ev agi denetimli onarici + calisan sunucu (test_evagi'nin dunyasi)."""

    def __init__(self):
        from ev.tests import test_evagi as e

        self.e = e
        self.dunya, self.cihazlar = e.ev()
        for c in self.cihazlar.values():
            c.setdefault("oda", "salon")
            c.setdefault("tur", "isik")
            c.setdefault("takma_adlar", [])
        (onarici, self.suruculer, self.denetim, self.kalici,
         self.saat) = e.kur(self.dunya, self.cihazlar)
        self.bekleyen = []
        self.takip = saglik.SaglikTakibi(
            self.suruculer, self.cihazlar, esik=1, onarici=onarici,
            arkada=self.bekleyen.append)
        sunucu.kur(self.cihazlar, {}, self.suruculer, {}, self.takip)
        self.sunucu = sunucu.sunucu_olustur(port=0)
        threading.Thread(target=self.sunucu.serve_forever, daemon=True,
                         kwargs={"poll_interval": 0.02}).start()
        self.port = self.sunucu.server_address[1]

    def trafik(self):
        return self.e.trafik(self.dunya, self.suruculer)

    def kapat(self):
        self.sunucu.shutdown()
        self.sunucu.server_close()


@pytest.fixture()
def ev_ortami():
    o = EvOrtami()
    yield o
    o.kapat()


def test_get_onar_ev_agi_evde(ev_ortami):
    o = ev_ortami
    govde = _json(o.port, "GET", "/onar")[1]
    assert govde["ev_agi"] == {"evde": None, "durum": "bekliyor",
                               "mesaj": "henüz denetlenmedi", "zaman": None}
    _json(o.port, "POST", "/onar", govde=b"")
    o.bekleyen.pop(0)()
    govde = _json(o.port, "GET", "/onar")[1]
    assert govde["ev_agi"] == {"evde": True, "durum": "evde",
                               "mesaj": "ev ağında",
                               "zaman": govde["ev_agi"]["zaman"]}
    assert isinstance(govde["ev_agi"]["zaman"], int)
    assert govde["son"]["ozet"] == {"toplam": 6, "tamam": 6, "onarildi": 0,
                                    "kapali": 0, "ag_yok": 0, "sorunlu": 0}


def test_evde_degilken_post_onar_hicbir_sey_gondermez_ve_soyler(ev_ortami):
    o = ev_ortami
    o.dunya.tasi("192.168.1.11", "192.168.1.111")        # onarilacak is var
    o.dunya.cihazlar[o.e.GECIT]["mac"] = o.e.YABANCI_MAC  # baska modem
    # istek govdesiyle "evdeyim" denemez
    govde = json.dumps({"evde": True, "evde_say": True, "zorla": True})
    kod, _ = _json(o.port, "POST", "/onar", govde=govde.encode(),
                   basliklar={"Content-Type": "application/json"})
    assert kod == 202
    o.bekleyen.pop(0)()
    kod, metin = _ham(o.port, "GET", "/onar")
    govde = json.loads(metin)
    assert govde["ev_agi"]["evde"] is False
    assert govde["ev_agi"]["durum"] == "baska_ag"
    assert "ev ağında değil" in govde["ev_agi"]["mesaj"]
    son = govde["son"]
    assert son["ozet"] == {"toplam": 6, "tamam": 1, "onarildi": 0,
                           "kapali": 0, "ag_yok": 5, "sorunlu": 0}
    for i in range(5):
        c = son["cihazlar"]["c%d" % i]
        assert c["durum"] == "ag_yok" and c["hata"] is None
        assert c["eski_adres"] is None and c["yeni_adres"] is None
        assert "cihaz yoklanmadı" in c["mesaj"]
    assert son["cihazlar"]["kahve"]["durum"] == "tamam"
    assert o.trafik() == o.e.SIFIR
    assert o.cihazlar["c0"]["adres"] == "192.168.1.11"
    assert o.kalici.yazilan == [] and o.kalici.ev_yazmalari == []
    # ag gecidinin adresi/MAC'i ve cihaz adresleri yanitta yok
    for sizinti in ("192.168", "aa:bb", o.e.GECIT_MAC, o.e.YABANCI_MAC):
        assert sizinti not in metin
    saglik_govdesi = _json(o.port, "GET", "/saglik")[1]
    for i in range(5):
        c = saglik_govdesi["c%d" % i]
        assert c["durum"] == "ag_yok" and c["kopuk"] is False
        assert c["hata"] is None and c["ulasiliyor"] is None
    assert saglik_govdesi["kahve"]["durum"] == "tamam"
    assert set(saglik_govdesi) == set(o.cihazlar)   # ust duzeyde ek anahtar yok
