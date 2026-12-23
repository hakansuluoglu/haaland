import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import ev_koprusu


class SahteEvSunucu(BaseHTTPRequestHandler):
    def do_POST(self):
        boy = int(self.headers.get("Content-Length", 0))
        metin = self.rfile.read(boy).decode("utf-8")
        if "ışığı" in metin:
            govde = json.dumps({"cevap": "tamam"}).encode()
            self.send_response(200)
        else:
            govde = json.dumps({"hata": "eslesme yok"}).encode()
            self.send_response(404)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def log_message(self, *args):
        pass


@pytest.fixture()
def sahte_ev():
    s = HTTPServer(("127.0.0.1", 0), SahteEvSunucu)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_eslesince_cevap_metni(sahte_ev):
    k = ev_koprusu.EvKomut(taban=sahte_ev)
    assert k("ışığı kapat") == "tamam"


def test_eslesmeyince_none(sahte_ev):
    k = ev_koprusu.EvKomut(taban=sahte_ev)
    assert k("bugün hava güzel") is None


def test_sunucu_kapaliyken_none():
    k = ev_koprusu.EvKomut(taban="http://127.0.0.1:1")  # kimse dinlemiyor
    assert k("ışığı kapat") is None


def test_bos_metin_none(sahte_ev):
    k = ev_koprusu.EvKomut(taban=sahte_ev)
    assert k("") is None
    assert k(None) is None


# --- EvArac: Claude'un ev_kontrol araci ------------------------------------

CIHAZLAR_YANITI = {
    "tv": {"ad": "Televizyon", "oda": "salon", "tur": "tv", "surucu": "webos",
           "eylemler": [
               {"ad": "kapat", "deger": False, "not": ""},
               {"ad": "ses", "deger": True, "not": "Ses seviyesi, 0-100."},
               {"ad": "durum", "deger": False, "not": "Acik mi, ses."},
           ]},
}


class SahteEylemSunucu(BaseHTTPRequestHandler):
    istekler = []

    def _yanit(self, kod, veri):
        govde = json.dumps(veri, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        self._yanit(200, CIHAZLAR_YANITI)

    def do_POST(self):
        boy = int(self.headers.get("Content-Length", 0))
        govde = self.rfile.read(boy).decode("utf-8")
        type(self).istekler.append((self.path, json.loads(govde or "{}")))
        if self.path == "/eylem/tv/durum":
            self._yanit(200, {"tamam": True,
                              "sonuc": {"acik": True, "ses": 12}})
        elif self.path == "/eylem/tv/uygulama":
            self._yanit(502, {"hata": "'Zort' adinda uygulama yok"})
        else:
            self._yanit(200, {"tamam": True})

    def log_message(self, *args):
        pass


@pytest.fixture()
def sahte_eylem():
    SahteEylemSunucu.istekler = []
    s = HTTPServer(("127.0.0.1", 0), SahteEylemSunucu)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_arac_tanimi_cihaz_ve_eylemleri_anlatir(sahte_eylem):
    tanim = ev_koprusu.EvArac(taban=sahte_eylem).tanim()
    assert tanim["name"] == "ev_kontrol"
    sema = tanim["input_schema"]
    assert sema["properties"]["cihaz"]["enum"] == ["tv"]
    assert sema["required"] == ["cihaz", "eylem"]
    aciklama = tanim["description"]
    assert "Televizyon" in aciklama and "salon" in aciklama
    assert "ses(deger)" in aciklama and "0-100" in aciklama
    assert "kapat" in aciklama


def test_arac_yalniz_yaprak_eylemlerini_tanitmaz(sahte_eylem, monkeypatch):
    """Panel bilgisinde "rutin": false olan eylem (supurgenin "isi bitir"i,
    cocuk kilidi) yalniz cihaz yapragina ait: Claude'un aracinda yok."""
    yanit = dict(CIHAZLAR_YANITI)
    yanit["supurge"] = {
        "ad": "Süpürge", "oda": "mutfak", "tur": "supurge", "surucu": "dreame",
        "eylemler": [{"ad": "supur", "deger": False, "not": ""},
                     {"ad": "iptal", "deger": False, "not": "isi bitirir"},
                     {"ad": "cocuk_kilidi", "deger": True, "not": ""}],
        "panel": {"eylemler": {"iptal": {"rutin": False},
                               "cocuk_kilidi": {"rutin": False},
                               "supur": {"etiket": "Başlat"}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "_cihazlar", lambda self: yanit)
    aciklama = ev_koprusu.EvArac(taban=sahte_eylem).tanim()["description"]
    satir = [s for s in aciklama.splitlines() if s.startswith("- supurge")][0]
    assert "supur" in satir
    assert "iptal" not in satir and "cocuk_kilidi" not in satir


def test_arac_sunucu_kapaliyken_tanitilmaz():
    # Dinleyici ev katmani olmadan da yasamali: arac hic tanitilmaz.
    assert ev_koprusu.EvArac(taban="http://127.0.0.1:9").tanim() is None


def test_arac_degerli_eylemi_iletir(sahte_eylem):
    arac = ev_koprusu.EvArac(taban=sahte_eylem)
    assert arac({"cihaz": "tv", "eylem": "ses", "deger": 15}) == "tamam"
    assert SahteEylemSunucu.istekler == [("/eylem/tv/ses", {"deger": 15})]


def test_arac_degersiz_eylemde_govde_bos(sahte_eylem):
    arac = ev_koprusu.EvArac(taban=sahte_eylem)
    assert arac({"cihaz": "tv", "eylem": "kapat"}) == "tamam"
    assert SahteEylemSunucu.istekler == [("/eylem/tv/kapat", {})]


def test_arac_sonucu_claudea_okunur_doner(sahte_eylem):
    cikti = ev_koprusu.EvArac(taban=sahte_eylem)(
        {"cihaz": "tv", "eylem": "durum"})
    assert json.loads(cikti) == {"acik": True, "ses": 12}


def test_arac_hatayi_metin_olarak_doner(sahte_eylem):
    # Exception firlatmaz: Claude hatayi okuyup kullaniciya soyleyebilmeli.
    cikti = ev_koprusu.EvArac(taban=sahte_eylem)(
        {"cihaz": "tv", "eylem": "uygulama", "deger": "Zort"})
    assert cikti.startswith("hata:") and "Zort" in cikti


def test_arac_eksik_girdi_hata_metni(sahte_eylem):
    cikti = ev_koprusu.EvArac(taban=sahte_eylem)({"eylem": "kapat"})
    assert cikti.startswith("hata:")
    assert SahteEylemSunucu.istekler == []


def test_arac_sunucu_coktuyse_hata_metni():
    cikti = ev_koprusu.EvArac(taban="http://127.0.0.1:9")(
        {"cihaz": "tv", "eylem": "kapat"})
    assert cikti.startswith("hata:")


# --- TvSusturucu: uyandirmada TV sessize, oturum kapaninca geri -------------

class _SahteTvAraci:
    def __init__(self, acik=True, sessiz=False):
        self.acik, self.sessiz = acik, sessiz
        self.cagrilar = []

    def __call__(self, girdi):
        eylem = girdi["eylem"]
        self.cagrilar.append(eylem)
        if not self.acik:
            return json.dumps({"acik": False}) if eylem == "durum" else "hata: tv kapali"
        if eylem == "durum":
            return json.dumps({"acik": True, "ses": 10, "sessiz": self.sessiz})
        if eylem == "sessiz":
            self.sessiz = True
        if eylem == "sesi_ac":
            self.sessiz = False
        return "tamam"


def _susturucu(arac):
    return ev_koprusu.TvSusturucu(arac, arka_planda=False)


def test_susturucu_uyaninca_susturur_kapaninca_geri_acar():
    arac = _SahteTvAraci()
    s = _susturucu(arac)
    s.sustur()
    assert arac.sessiz is True
    s.geri_ac()
    assert arac.sessiz is False
    assert arac.cagrilar == ["durum", "sessiz", "sesi_ac"]


def test_susturucu_zaten_sessiz_tvye_dokunmaz_ve_geri_acmaz():
    arac = _SahteTvAraci(sessiz=True)
    s = _susturucu(arac)
    s.sustur()
    s.geri_ac()
    assert arac.cagrilar == ["durum"]
    assert arac.sessiz is True  # kullanicinin sessizi korunur


def test_susturucu_tv_kapaliyken_bir_sey_yapmaz():
    arac = _SahteTvAraci(acik=False)
    s = _susturucu(arac)
    s.sustur()
    s.geri_ac()
    assert arac.cagrilar == ["durum"]


def test_susturucu_kullanici_sessiz_istediyse_geri_acmaz():
    arac = _SahteTvAraci()
    s = _susturucu(arac)
    s.sustur()
    sarili = s.araci_sar(arac)
    assert sarili({"cihaz": "tv", "eylem": "sessiz"}) == "tamam"
    s.geri_ac()
    assert arac.sessiz is True
    assert "sesi_ac" not in arac.cagrilar


def test_susturucu_kullanici_tvyi_kapattiysa_geri_acmaz():
    arac = _SahteTvAraci()
    s = _susturucu(arac)
    s.sustur()
    s.araci_sar(arac)({"cihaz": "tv", "eylem": "kapat"})
    s.geri_ac()
    assert "sesi_ac" not in arac.cagrilar


def test_susturucu_ses_ayari_komutundan_sonra_yine_geri_acar():
    # "sesi kis" = daha kisik ama DUYULUR ses istegi; sessizde birakmak yanlis.
    arac = _SahteTvAraci()
    s = _susturucu(arac)
    s.sustur()
    s.araci_sar(arac)({"cihaz": "tv", "eylem": "ses_kis"})
    s.geri_ac()
    assert arac.sessiz is False


def test_susturucu_hizli_yol_cumlesinde_sessiz_ya_da_kapat_gecerse_geri_acmaz():
    for cumle in ("televizyonu sessize al", "sesi kapat", "televizyonu kapat",
                  "Televizyonun sesini kapat."):
        arac = _SahteTvAraci()
        s = _susturucu(arac)
        s.sustur()
        sarili = s.komutu_sar(lambda metin: "tamam")
        assert sarili(cumle) == "tamam"
        s.geri_ac()
        assert "sesi_ac" not in arac.cagrilar, cumle


def test_susturucu_hizli_yol_eslesmezse_ya_da_baska_komutsa_geri_acar():
    arac = _SahteTvAraci()
    s = _susturucu(arac)
    s.sustur()
    assert s.komutu_sar(lambda metin: None)("televizyonu kapat gibi bir sey") is None
    assert s.komutu_sar(lambda metin: "tamam")("sesi kıs") == "tamam"
    s.geri_ac()
    assert arac.sessiz is False


def test_susturucu_arac_patlarsa_sessizce_gecer():
    def patlak(girdi):
        raise RuntimeError("sunucu yok")

    s = _susturucu(patlak)
    s.sustur()
    s.geri_ac()  # exception yok


def test_susturucu_ikinci_oturumda_yeniden_calisir():
    arac = _SahteTvAraci()
    s = _susturucu(arac)
    for _ in range(2):
        s.sustur()
        assert arac.sessiz is True
        s.geri_ac()
        assert arac.sessiz is False


def test_cihaz_adlari_ad_ve_takma_adlari_toplar():
    import io
    import json as json_modulu
    from ses import ev_koprusu

    class Yanit(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    govde = json_modulu.dumps({
        "hue_iris": {"ad": "Iris", "takma_adlar": ["iris"]},
        "tv_sol": {"ad": "TV solu ışığı", "takma_adlar": ["sol ışık"]}}).encode()
    adlar = ev_koprusu.cihaz_adlari("http://x", ac=lambda url, timeout: Yanit(govde))
    assert adlar == ["Iris", "iris", "TV solu ışığı", "sol ışık"]

    def patlar(url, timeout):
        raise OSError("sunucu yok")
    assert ev_koprusu.cihaz_adlari("http://x", ac=patlar) == []


# --- HavaArac: Claude'un hava_durumu araci (ev sunucusunun GET /hava'si) ----

class SahteHavaSunucu(BaseHTTPRequestHandler):
    kod, govde, istekler = 200, {}, []

    def do_GET(self):
        type(self).istekler.append((self.command, self.path))
        veri = json.dumps(type(self).govde, ensure_ascii=False).encode()
        self.send_response(type(self).kod)
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, *args):
        pass


@pytest.fixture()
def sahte_hava():
    SahteHavaSunucu.kod = 200
    SahteHavaSunucu.govde = {
        "bugun": "Şu an 9 derece, hava açık. Yağış beklenmiyor, en yüksek 12.",
        "yarin": "Yarın hava kapalı, sıcaklık 5 ile 11 derece arasında.",
        "kaynak": "Open-Meteo.com"}
    SahteHavaSunucu.istekler = []
    s = HTTPServer(("127.0.0.1", 0), SahteHavaSunucu)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_hava_araci_tanimi_sabit_ve_aga_cikmaz():
    # Tanim sunucuya sormadan kurulur (oturum boyunca sabit arac listesi)
    tanim = ev_koprusu.HavaArac(taban="http://127.0.0.1:9").tanim()
    assert tanim["name"] == "hava_durumu"
    assert tanim["input_schema"] == {"type": "object", "properties": {}}
    aciklama = tanim["description"]
    assert "hava" in aciklama.lower() and "uydurma" in aciklama


def test_hava_araci_bugun_ve_yarini_claudea_verir(sahte_hava):
    cikti = ev_koprusu.HavaArac(taban=sahte_hava)({})
    assert cikti == ("Bugün: Şu an 9 derece, hava açık. Yağış beklenmiyor, "
                     "en yüksek 12.\nYarın hava kapalı, sıcaklık 5 ile 11 "
                     "derece arasında.")
    assert SahteHavaSunucu.istekler == [("GET", "/hava")]


def test_hava_araci_ulasilamazsa_hata_metni(sahte_hava):
    SahteHavaSunucu.kod = 503
    SahteHavaSunucu.govde = {"hata": "Hava durumuna şu an ulaşamıyorum"}
    cikti = ev_koprusu.HavaArac(taban=sahte_hava)({})
    assert cikti == "hata: Hava durumuna şu an ulaşamıyorum"


def test_hava_araci_bozuk_yanitta_hata_metni(sahte_hava):
    SahteHavaSunucu.govde = {"baska": 1}
    assert ev_koprusu.HavaArac(taban=sahte_hava)({}).startswith("hata:")


def test_hava_araci_ev_sunucusu_kapaliyken_hata_metni():
    cikti = ev_koprusu.HavaArac(taban="http://127.0.0.1:9")(None)
    assert cikti.startswith("hata:")


# --- ev halki turu: istekler indirilmis duzeyle (X-Ev-Duzey) gider ---------

class BaslikKaydeden(BaseHTTPRequestHandler):
    basliklar = []

    def _yanit(self):
        type(self).basliklar.append(self.headers.get("X-Ev-Duzey"))
        boy = int(self.headers.get("Content-Length", 0) or 0)
        self.rfile.read(boy)
        govde = json.dumps({"cevap": "tamam", "tamam": True,
                            "bugun": "b", "yarin": "y"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    do_GET = do_POST = _yanit

    def log_message(self, *args):
        pass


@pytest.fixture()
def kaydeden():
    BaslikKaydeden.basliklar = []
    s = HTTPServer(("127.0.0.1", 0), BaslikKaydeden)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_duzey_baglaminda_isaret_gider_disinda_gitmez(kaydeden):
    komut = ev_koprusu.EvKomut(taban=kaydeden)
    arac = ev_koprusu.EvArac(taban=kaydeden)
    hava = ev_koprusu.HavaArac(taban=kaydeden)
    komut("ışığı aç")
    with ev_koprusu.duzeyle("ev_halki"):
        komut("ışığı aç")
        arac({"cihaz": "lamba", "eylem": "ac"})
        hava({})
    with ev_koprusu.duzeyle(None):
        arac({"cihaz": "lamba", "eylem": "ac"})
    arac({"cihaz": "lamba", "eylem": "ac"})
    assert BaslikKaydeden.basliklar == [
        None, "ev_halki", "ev_halki", "ev_halki", None, None]


def test_duzey_baglami_is_parcacigina_kendiliginden_gecmez():
    """contextvars: yeni Thread bos baglamla baslar; sohbet yurutucusu
    baglami bilerek kopyalar (test_sohbet_yurutucu)."""
    gorulen = []
    with ev_koprusu.duzeyle("ev_halki"):
        t = threading.Thread(target=lambda: gorulen.append(
            ev_koprusu.DUZEY.get()))
        t.start()
        t.join()
    assert gorulen == [None]


# --- erken deneme: "bu metin eslesir mi?" (POST /komut/dene, kuru kosu) ----

class DeneSunucu(BaseHTTPRequestHandler):
    """Gercek sunucu gibi: /komut/dene yalniz eslestirir ("ışığı" gecen metin
    eslesir), /komut CALISTIRIR (cevap doner), baska yol 404. tanir=False:
    /komut/dene'yi bilmeyen ESKI sunucu (yol 404; /komut yine calistirir).
    Gelen her istegi (yol, govde, duzey) yazar."""
    gelenler = []
    tanir = True

    def do_POST(self):
        boy = int(self.headers.get("Content-Length", 0) or 0)
        metin = self.rfile.read(boy).decode("utf-8")
        type(self).gelenler.append({
            "yol": self.path, "metin": metin,
            "duzey": self.headers.get("X-Ev-Duzey")})
        if self.path == "/komut/dene" and type(self).tanir:
            if "ışığı" in metin:
                govde, kod = {"eslesti": True}, 200
            elif "bozuk" in metin:
                govde, kod = {"cevap": "tamam"}, 200   # eslesti alani yok
            else:
                govde, kod = {"hata": "eslesme yok"}, 404
        elif self.path == "/komut" and "ışığı" in metin:
            govde, kod = {"cevap": "tamam"}, 200        # calistirdi
        else:
            govde, kod = {"hata": "boyle bir yol yok"}, 404
        veri = json.dumps(govde).encode()
        self.send_response(kod)
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, *args):
        pass


@pytest.fixture()
def dene_sunucu():
    DeneSunucu.gelenler, DeneSunucu.tanir = [], True
    s = HTTPServer(("127.0.0.1", 0), DeneSunucu)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_eslesir_yalniz_kuru_kosu_yoluna_sorar_200_true_404_false(dene_sunucu):
    eslesir = ev_koprusu.EvEslesir(taban=dene_sunucu)
    assert eslesir("salon ışığını kapat") is True
    assert eslesir("bugün hava güzel") is False
    assert [(g["yol"], g["metin"]) for g in DeneSunucu.gelenler] == [
        ("/komut/dene", "salon ışığını kapat"),
        ("/komut/dene", "bugün hava güzel")]   # /komut'a HIC gitmedi


def test_eslesir_yolu_bilmeyen_eski_sunucuda_false_ve_komut_calismaz(
        dene_sunucu):
    # Eski ev sunucusu /komut/dene'ye 404 ("boyle bir yol yok") verir:
    # hayir sayilir; eslesecek metin bile /komut'a gitmez (calismaz).
    DeneSunucu.tanir = False
    assert ev_koprusu.EvEslesir(taban=dene_sunucu)(
        "salon ışığını kapat") is False
    assert [g["yol"] for g in DeneSunucu.gelenler] == ["/komut/dene"]


def test_eslesir_eslesti_alani_olmayan_200_false(dene_sunucu):
    # Yalniz acik {"eslesti": true} "evet"tir, baska her 200 hayir.
    assert ev_koprusu.EvEslesir(taban=dene_sunucu)("bozuk istek") is False


def test_eslesir_baglanti_hatasinda_ve_bos_metinde_false(dene_sunucu):
    assert ev_koprusu.EvEslesir(taban="http://127.0.0.1:1")(
        "salon ışığını kapat") is False
    eslesir = ev_koprusu.EvEslesir(taban=dene_sunucu)
    assert eslesir("") is False and eslesir(None) is False and eslesir(" ") is False
    assert DeneSunucu.gelenler == []          # bos metin aga cikmaz


def test_eslesir_kisa_zaman_asimiyla_sorar():
    assert ev_koprusu.EvEslesir().zaman_asimi <= 2.0


def test_eslesir_duzey_basligini_tasir(dene_sunucu):
    eslesir = ev_koprusu.EvEslesir(taban=dene_sunucu)
    eslesir("salon ışığını kapat")
    with ev_koprusu.duzeyle("ev_halki"):
        eslesir("salon ışığını kapat")
    assert [g["duzey"] for g in DeneSunucu.gelenler] == [None, "ev_halki"]


# --- telefon turu: degisen cihazlar (X-Ev-Degisen) --------------------------

class DegisenSunucu(BaseHTTPRequestHandler):
    """/komut ve /eylem: isaret gelirse `degisen` dondurur (gercek sunucu
    gibi); gelen isaretleri yazar."""
    isaretler = []

    def do_POST(self):
        isaret = self.headers.get("X-Ev-Degisen")
        type(self).isaretler.append(isaret)
        boy = int(self.headers.get("Content-Length", 0) or 0)
        self.rfile.read(boy)
        govde = {"cevap": "Salon ışığı açıldı.", "tamam": True}
        if isaret == "1":
            ozet = "%80" if self.path.startswith("/komut") else "%30"
            govde["degisen"] = [{"kimlik": "salon", "ad": "Salon ışığı",
                                 "tur": "isik", "ozet": ozet}]
            if "/eylem/tv/" in self.path:
                govde["degisen"] = [{"kimlik": "tv", "ad": "Televizyon",
                                     "tur": "tv", "ozet": "Açık"}]
        veri = json.dumps(govde).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, *args):
        pass


@pytest.fixture()
def degisen_sunucu():
    DegisenSunucu.isaretler = []
    s = HTTPServer(("127.0.0.1", 0), DegisenSunucu)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


def test_toplayici_yokken_isaret_gitmez_yanit_ayni(degisen_sunucu):
    """Ses dugumu yolu: istek ve donen deger bugunku gibi."""
    komut = ev_koprusu.EvKomut(taban=degisen_sunucu)
    arac = ev_koprusu.EvArac(taban=degisen_sunucu)
    assert komut("salonu aç") == "Salon ışığı açıldı."
    assert arac({"cihaz": "salon", "eylem": "ac"}) == "tamam"
    with ev_koprusu.duzeyle("ev_halki"):
        komut("salonu aç")
    assert DegisenSunucu.isaretler == [None, None, None]
    assert ev_koprusu.DEGISEN.get() is None


def test_toplayici_komut_ve_aractan_degisenleri_biriktirir(degisen_sunucu):
    komut = ev_koprusu.EvKomut(taban=degisen_sunucu)
    arac = ev_koprusu.EvArac(taban=degisen_sunucu)
    with ev_koprusu.degisenleri_topla() as liste:
        assert komut("salonu aç") == "Salon ışığı açıldı."
        # Claude'a giden metin degismez
        assert arac({"cihaz": "tv", "eylem": "ac"}) == "tamam"
        # ayni cihaz yeniden: son deger, ilk yerinde
        assert arac({"cihaz": "salon", "eylem": "parlaklik",
                     "deger": 30}) == "tamam"
    assert DegisenSunucu.isaretler == ["1", "1", "1"]
    assert liste == [
        {"kimlik": "salon", "ad": "Salon ışığı", "tur": "isik",
         "ozet": "%30"},
        {"kimlik": "tv", "ad": "Televizyon", "tur": "tv", "ozet": "Açık"}]
    assert ev_koprusu.DEGISEN.get() is None


def test_toplayici_claudeun_kopyalanan_baglaminda_ayni_liste(degisen_sunucu):
    """Sohbet yurutucusu baglami kopyalar (copy_context): Claude'un is
    parcacigindaki arac cagrisi ayni listeye yazar."""
    import contextvars
    arac = ev_koprusu.EvArac(taban=degisen_sunucu)
    with ev_koprusu.degisenleri_topla() as liste:
        baglam = contextvars.copy_context()
        t = threading.Thread(target=baglam.run, args=(
            arac, {"cihaz": "tv", "eylem": "ac"}))
        t.start()
        t.join(5)
    assert [k["kimlik"] for k in liste] == ["tv"]


def test_toplayici_sinirli_ve_bozuk_kaydi_almaz():
    with ev_koprusu.degisenleri_topla() as liste:
        ev_koprusu._degisen_ekle({"degisen": ["bozuk", None] + [
            {"kimlik": "c%d" % i, "tur": "isik", "ozet": "Açık", "ad": "c"}
            for i in range(20)]})
        ev_koprusu._degisen_ekle({"degisen": [
            {"kimlik": "c0", "tur": "rutin", "ad": "Film", "ozet": "6 cihaz"}]})
    assert len(liste) == ev_koprusu.DEGISEN_SINIRI
    assert all(isinstance(k, dict) for k in liste)
    # ayni kimlikli rutin cihazin yerini almaz
    assert liste[0]["tur"] == "isik"


# --- UyanincaKisici: uyaninca TV/soundbar kisilir, is bitince geri ----------

class _SahteSesAraci:
    """EvArac yerine: cihaz -> durum sozlugu; her cagri kayda girer.
    adim: cihaz yazilan sesi kendi adimina yuvarlar (Cast seviye adimi)."""

    def __init__(self, **cihazlar):
        self.cihazlar = {ad: dict(d) for ad, d in cihazlar.items()}
        self.cagrilar = []
        self.adim = {}

    def __call__(self, girdi):
        cihaz, eylem = girdi["cihaz"], girdi["eylem"]
        self.cagrilar.append((cihaz, eylem, girdi.get("deger")))
        d = self.cihazlar.get(cihaz)
        if d is None:
            return "hata: bilinmeyen cihaz"
        if eylem == "durum":
            return json.dumps(d if d.get("acik") else {"acik": False})
        if not d.get("acik"):
            return "hata: kapali"
        if eylem == "ses":
            adim = self.adim.get(cihaz, 1)
            d["ses"] = int(round(int(girdi["deger"]) / adim) * adim)
        elif eylem == "sessiz":
            d["sessiz"] = True
        elif eylem == "kapat":
            d["acik"] = False
        elif eylem == "ses_kis":
            d["ses"] = max(0, d["ses"] - 5)
        return "tamam"

    def sesler(self):
        return [(c, deger) for c, e, deger in self.cagrilar if e == "ses"]


class _Saat:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _kisici(arac, saat=None, **kw):
    return ev_koprusu.UyanincaKisici(arac, arka_planda=False,
                                     saat=saat or _Saat(), **kw)


def _ev(soundbar=25, tv=20):
    return _SahteSesAraci(
        soundbar={"acik": True, "ses": soundbar, "sessiz": False},
        tv={"acik": True, "ses": tv, "sessiz": False, "ses_cikisi": "tv"})


def test_kisici_uyaninca_ikisini_de_kisar_geri_alinca_eski_duzeye_doner(capsys):
    arac = _ev()
    k = _kisici(arac)
    k.kis()
    assert arac.cihazlar["soundbar"]["ses"] == 9      # round(25 * 0.35)
    assert arac.cihazlar["tv"]["ses"] == 7
    assert arac.cihazlar["soundbar"]["sessiz"] is False   # SESSIZE ALINMAZ
    k.geri_al()
    assert arac.cihazlar["soundbar"]["ses"] == 25
    assert arac.cihazlar["tv"]["ses"] == 20
    # geri alma kisma sirasinin TERSI: once tv, sonra soundbar
    assert arac.sesler() == [("soundbar", 9), ("tv", 7), ("tv", 20),
                             ("soundbar", 25)]
    cikti = capsys.readouterr().out
    assert "kisma: soundbar 25 -> 9" in cikti
    assert "kisma: tv 20 -> 7" in cikti
    assert "kisma geri: tv 7 -> 20" in cikti
    assert "kisma geri: soundbar 9 -> 25" in cikti


def test_kisici_kapali_sessiz_sessiz_ve_dusuk_cihaza_dokunmaz(capsys):
    for ek in ({"acik": False}, {"sessiz": True}, {"ses": None}, {"ses": 1}):
        arac = _ev()
        arac.cihazlar["soundbar"].update(ek)
        k = _kisici(arac, cihazlar=("soundbar",))
        k.kis()
        k.geri_al()
        assert arac.sesler() == [], ek
    assert "dokunulmadi" in capsys.readouterr().out


def test_kisici_durum_okunamazsa_ya_da_arac_patlarsa_sessizce_gecer():
    def patlak(girdi):
        raise RuntimeError("ev sunucusu yok")
    k = _kisici(patlak)
    k.kis()
    k.geri_al()                       # exception yok
    k2 = _kisici(lambda girdi: "hata: ev sunucusuna ulasilamadi")
    k2.kis()
    k2.geri_al()


def test_kisici_ses_kumandayla_degistiyse_geri_almaz_ve_kayda_yazar(capsys):
    arac = _ev()
    k = _kisici(arac, cihazlar=("soundbar",))
    k.kis()
    arac.cihazlar["soundbar"]["ses"] = 14          # kumandayla / panelden
    k.geri_al()
    assert arac.cihazlar["soundbar"]["ses"] == 14
    assert ("kisma geri alinmadi: soundbar (ses 14; biz 9 yapmistik)"
            in capsys.readouterr().out)


def test_kisici_geri_alirken_kapali_ya_da_sessizse_dokunmaz():
    for degisim in ({"acik": False}, {"sessiz": True}):
        arac = _ev()
        k = _kisici(arac, cihazlar=("tv",))
        k.kis()
        arac.cihazlar["tv"].update(degisim)
        k.geri_al()
        assert arac.sesler() == [("tv", 7)], degisim


def test_kisici_cihaz_sesi_adima_yuvarlasa_da_geri_alir():
    # Cast seviyesi adimli: 9 yazilir, cihaz 10 der. Geri alma yine olur.
    arac = _ev()
    arac.adim["soundbar"] = 5
    k = _kisici(arac, cihazlar=("soundbar",))
    k.kis()
    assert arac.cihazlar["soundbar"]["ses"] == 10
    k.geri_al()
    assert arac.cihazlar["soundbar"]["ses"] == 25


def test_kisici_zaten_kisikken_yeniden_kismaz_eski_duzeyi_unutmaz():
    arac = _ev()
    k = _kisici(arac)
    k.kis()
    k.kis()                           # ikinci uyanma
    k.tur_basladi("uyanma")
    assert arac.sesler() == [("soundbar", 9), ("tv", 7)]
    k.geri_al()
    assert arac.cihazlar["soundbar"]["ses"] == 25


def test_kisici_claude_araciyla_ses_komutu_o_cihazin_geri_almasini_iptal_eder(capsys):
    arac = _ev()
    k = _kisici(arac)
    sarili = k.araci_sar(arac)
    k.kis()
    assert sarili({"cihaz": "tv", "eylem": "ses", "deger": 7}) == "tamam"
    k.geri_al()
    # ses ayni degerde (7) olsa da tv'ye dokunulmaz; soundbar geri doner
    assert arac.cihazlar["tv"]["ses"] == 7
    assert arac.cihazlar["soundbar"]["ses"] == 25
    assert "tv geri alinmayacak" in capsys.readouterr().out


def test_kisici_sessize_alma_ve_kapatma_da_iptal_eder_baska_eylem_etmez():
    for eylem, iptal in (("sessiz", True), ("kapat", True), ("ses_kis", True),
                         ("ses_yukselt", True), ("sesi_ac", True),
                         ("uygulama", False), ("durum", False)):
        arac = _ev()
        k = _kisici(arac, cihazlar=("tv",))
        k.kis()
        k.araci_sar(lambda girdi: "tamam")({"cihaz": "tv", "eylem": eylem})
        k.geri_al()
        assert (("tv", 20) not in arac.sesler()) is iptal, eylem


def test_kisici_kisma_yokken_verilen_ses_komutu_sonraki_kismayi_engellemez():
    arac = _ev()
    k = _kisici(arac)
    k.araci_sar(arac)({"cihaz": "tv", "eylem": "ses", "deger": 20})
    k.kis()
    assert ("tv", 7) in arac.sesler()


def test_kisici_hizli_yol_cihaz_adi_gecen_ses_komutu_iptal_eder():
    for cumle, iptal in (("televizyonun sesini 20 yap", {"tv"}),
                         ("TV'yi sessize al", {"tv"}),
                         ("televizyonu kapat", {"tv"}),
                         ("soundbarın sesini kıs", {"soundbar"}),
                         ("ses sistemini kapat", {"soundbar"}),
                         ("ışığı kapat", set()),
                         ("Netflix'i aç", set())):
        arac = _ev()
        k = _kisici(arac)
        k.kis()
        assert k.komutu_sar(lambda metin: "tamam")(cumle) == "tamam"
        k.geri_al()
        geri = {c for c, deger in arac.sesler() if deger in (20, 25)}
        assert geri == {"soundbar", "tv"} - iptal, cumle


def test_kisici_hizli_yol_eslesmeyen_cumle_iptal_etmez():
    arac = _ev()
    k = _kisici(arac)
    k.kis()
    assert k.komutu_sar(lambda metin: None)("televizyonun sesini kıs") is None
    k.geri_al()
    assert arac.cihazlar["tv"]["ses"] == 20


def test_kisici_oznesiz_ses_komutu_durumdan_anlasilir():
    # "sesi kıs" hangi cihaza gitti bilinmez: metinden iptal yok; ses
    # degistigi icin geri alma durum denetiminde zaten durur.
    arac = _ev()
    k = _kisici(arac)
    k.kis()
    k.komutu_sar(lambda metin: "tamam")("sesi kıs")
    arac.cihazlar["soundbar"]["ses"] = 4          # sunucu soundbar'i kisti
    k.geri_al()
    assert arac.cihazlar["soundbar"]["ses"] == 4
    assert arac.cihazlar["tv"]["ses"] == 20


def test_kisici_tur_bitince_bekleme_suresi_sonra_geri_alir():
    arac, saat = _ev(), _Saat()
    k = _kisici(arac, saat=saat, bekleme_sn=6)
    k.tur_basladi("uyanma")
    assert arac.cihazlar["soundbar"]["ses"] == 9
    k.tur_kapandi({})
    saat.t += 5.9
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 9
    saat.t += 0.2
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 25
    k.tik()                            # ikinci kez geri alinmaz
    assert arac.sesler().count(("soundbar", 25)) == 1


def test_kisici_bekleme_icinde_konusma_baslarsa_geri_almaz():
    arac, saat = _ev(), _Saat()
    k = _kisici(arac, saat=saat, bekleme_sn=6)
    k.tur_basladi("uyanma")
    k.tur_kapandi({})
    k.tur_basladi("devam")             # Haaland soru sordu, dugum dinliyor
    saat.t += 3
    k.tik()
    k.konusma_basladi(4)               # kullanici cevap veriyor
    saat.t += 10
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 9   # hala kisik
    k.tur_kapandi({})
    saat.t += 6
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 25


def test_kisici_devam_turu_zamanlayiciyi_durdurmaz():
    arac, saat = _ev(), _Saat()
    k = _kisici(arac, saat=saat, bekleme_sn=6)
    k.tur_basladi("uyanma")
    k.tur_kapandi({})
    k.tur_basladi("devam")             # cevap gelmedi
    saat.t += 6
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 25


def test_kisici_yeni_uyanma_zamanlayiciyi_iptal_eder():
    arac, saat = _ev(), _Saat()
    k = _kisici(arac, saat=saat, bekleme_sn=6)
    k.tur_basladi("uyanma")
    k.tur_kapandi({})
    saat.t += 4
    k.tur_basladi("uyanma")
    saat.t += 4
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 9


def test_kisici_geri_alindiktan_sonra_konusulursa_yeniden_kisar():
    arac, saat = _ev(), _Saat()
    k = _kisici(arac, saat=saat, bekleme_sn=6)
    k.tur_basladi("uyanma")
    k.tur_kapandi({})
    saat.t += 6
    k.tik()
    assert arac.cihazlar["soundbar"]["ses"] == 25
    k.konusma_basladi(2)               # oturum acik, uyandirmasiz konustu
    assert arac.cihazlar["soundbar"]["ses"] == 9
    k.geri_al()                        # oturum kapandi
    assert arac.cihazlar["soundbar"]["ses"] == 25


def test_kisici_durumu_tur_kaydina_yazilabilir():
    arac = _ev()
    k = _kisici(arac)
    assert k.durum()["cihazlar"] == []
    k.kis()
    durum = k.durum()
    assert durum["acik"] is True and durum["etkin"] is True
    assert durum["cihazlar"] == [{"cihaz": "soundbar", "once": 25, "sonra": 9},
                                 {"cihaz": "tv", "once": 20, "sonra": 7}]
    json.dumps(durum)                  # JSON'a yazilabilir


def test_kisici_arka_planda_cagirani_bekletmez():
    import time
    baslat = threading.Event()

    def yavas(girdi):
        baslat.wait(2)
        return json.dumps({"acik": False})
    k = ev_koprusu.UyanincaKisici(yavas, cihazlar=("tv",))
    once = time.monotonic()
    k.kis()
    k.geri_al()
    assert time.monotonic() - once < 0.5
    baslat.set()
    k.bekle(5)


def test_kisici_geri_alma_kismadan_once_istenirse_hic_kismaz():
    # Kapanis kisma isi baslamadan geldiyse (SIGTERM uyanmanin hemen
    # ardindan) ses hic kisilmaz.
    engel = threading.Event()
    arac = _ev()

    def ilk_bekletir(girdi):
        engel.wait(2)
        return arac(girdi)
    k = ev_koprusu.UyanincaKisici(ilk_bekletir, cihazlar=("soundbar",))
    k.geri_al()                        # etkin degil: bir sey yapmaz
    k.kis()
    k.geri_al()
    engel.set()
    k.bekle(5)
    assert arac.cihazlar["soundbar"]["ses"] == 25
    assert arac.sesler() == []


def test_kisma_ayari_ortamdan():
    oku = ev_koprusu.kisma_ayari_oku
    assert oku({}) is None
    assert oku({"SES_UYANINCA_KIS": "0"}) is None
    assert oku({"SES_UYANINCA_KIS": "1"}) == {"oran": 0.35, "bekleme_sn": 6.0}
    assert oku({"SES_UYANINCA_KIS": "1", "SES_KISMA_ORANI": "0.5",
                "SES_KISMA_BEKLEME_SN": "3"}) == {"oran": 0.5,
                                                  "bekleme_sn": 3.0}
    for bozuk in ({"SES_KISMA_ORANI": "yarim"}, {"SES_KISMA_ORANI": "1.5"},
                  {"SES_KISMA_ORANI": "0"}, {"SES_KISMA_BEKLEME_SN": "-1"},
                  {"SES_KISMA_BEKLEME_SN": "x"}):
        ortam = dict(bozuk, SES_UYANINCA_KIS="1")
        assert oku(ortam) == {"oran": 0.35, "bekleme_sn": 6.0}, bozuk


def test_kisici_tv_sesi_soundbara_bagliysa_da_ikisi_eski_duzeye_doner():
    # TV ses cikisi soundbar (ARC): TV'nin sesi soundbar'in sesidir. TV'yi
    # kismak soundbar'i da kisar; geri alma ters sirada ikisini de dondurur.
    class BagliEv(_SahteSesAraci):
        def __call__(self, girdi):
            if girdi["cihaz"] == "tv" and girdi["eylem"] in ("durum", "ses"):
                girdi = dict(girdi, cihaz="soundbar")
                sonuc = super().__call__(girdi)
                if girdi["eylem"] == "durum":
                    d = json.loads(sonuc)
                    d["ses_cikisi"] = "soundbar"
                    return json.dumps(d)
                return sonuc
            return super().__call__(girdi)
    arac = BagliEv(soundbar={"acik": True, "ses": 25, "sessiz": False},
                   tv={"acik": True})
    k = _kisici(arac)
    k.kis()
    assert arac.cihazlar["soundbar"]["ses"] == 3     # 25 -> 9 -> 3
    k.geri_al()
    assert arac.cihazlar["soundbar"]["ses"] == 25
