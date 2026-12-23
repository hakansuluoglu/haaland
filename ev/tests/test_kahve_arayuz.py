"""Kahve makinesinin panel / uygulama sozlesmesi: tek durum adi (hal),
GET /menu, favorilerin istek bicimi, "yalniz ev agindan" baslatma kapisi,
rutin yasagi ve sesli "kahve yap" (yalniz uyandirir). Evdeki makineye
baglanilmaz: profil fiksturu + 127.0.0.1'deki sahte makine.
"""
import ipaddress
import json
import threading
import urllib.error
import urllib.request

import pytest

from ev import erisim, rutin, saglik, sunucu, surucu
from ev.homeconnect_yerel import kahve as kahve_
from ev.homeconnect_yerel import profil
from ev.homeconnect_yerel.yazma import YazmaIzni
from ev.suruculer import kahve_yerel
from ev.tests import hc_sahte
from ev.tests.hc_sahte import bekle_kosul

HIZLI = dict(baglanti_sn=1.0, istek_sn=1.0, ping_araligi=30.0,
             pong_bekleme=30.0, ilk_gecikme=0.05, azami_gecikme=0.2,
             azami_oturum_sn=0, izin_bekleme=0.1, gunluk=lambda s: None)
LAN, TAILSCALE, BEN = "192.168.1.25", "100.64.0.79", "192.168.1.51"


@pytest.fixture(scope="module")
def zip_yolu(tmp_path_factory):
    return hc_sahte.profil_zip(tmp_path_factory.mktemp("p") / "kahve.zip")


@pytest.fixture(scope="module")
def aciklama(zip_yolu):
    return profil.oku(str(zip_yolu)).aciklama


@pytest.fixture(scope="module")
def menu(aciklama):
    return kahve_.menu(aciklama, YazmaIzni(aciklama))


# --- hal: tek durum adi ---

@pytest.mark.parametrize("girdi, beklenen", [
    # (guc, calisma, aktif, elle, uzaktan, engeller, bagli)
    (("Standby", "Inactive", None, False, True, [], True), "uyku"),
    (("On", "Run", None, False, True, [], True), "isiniyor"),     # durulama
    (("On", "Inactive", None, False, True, [], True), "isiniyor"),
    (("On", "Ready", None, False, True, [], True), "hazir"),
    (("On", "Ready", None, False, False, [], True), "uzaktan_kapali"),
    (("On", "Ready", None, False, None, [], True), "uzaktan_kapali"),
    (("On", "Run", 8209, False, True, [], True), "hazirlaniyor"),
    (("On", "Pause", 8209, False, True, [], True), "hazirlaniyor"),
    (("On", "Finished", None, False, True, [], True), "hazirlaniyor"),
    (("On", "Finished", 8209, False, True, [], True), "hazirlaniyor"),
    (("On", "Run", 8209, True, True, [], True), "elle"),
    (("On", "Ready", None, True, True, [], True), "elle"),
    (("On", "Ready", None, False, True, [("Su bitti", "Su haznesi boş")],
      True), "uyari"),
    (("Standby", "Inactive", None, False, True,
      [("Su bitti", "Su haznesi boş")], True), "uyari"),
    (("On", "Error", None, False, True, [], True), "uyari"),
    (("On", "ActionRequired", None, False, True, [], True), "uyari"),
    (("On", "Ready", None, False, True, [], False), "baglanti_yok"),
    (("On", "Run", 8209, False, True, [], False), "baglanti_yok"),
])
def test_hal_onceligi(girdi, beklenen):
    hal, metin, engel = kahve_.hal_coz(*girdi)
    assert hal == beklenen and hal in kahve_.HALLER
    assert isinstance(metin, str) and metin
    assert (engel is None) == (hal == "hazir")


def test_hal_metinleri():
    assert kahve_.hal_coz("Standby", "Inactive", None, False, True, []) == (
        "uyku", "Uykuda", "Önce makineyi hazırla")
    assert kahve_.hal_coz("On", "Run", 8209, False, True, [],
                          hazirlanan="Sabah", ilerleme=40)[1] == \
        "Sabah · %40"
    assert kahve_.hal_coz("On", "Ready", None, False, False, [])[2] == (
        "Uzaktan başlatma makinede kapalı — makinenin Home Connect "
        "menüsünden aç")
    assert kahve_.hal_coz("On", "Ready", None, True, True, [])[1:] == (
        "Makinede kullanılıyor", "Makine şu an elle kullanılıyor")
    assert kahve_.hal_coz("On", "Ready", None, False, True, [], False)[1] \
        == "Ulaşılamıyor"


def test_engelleyen_olaylar_ve_zararsiz_uyarilar(aciklama):
    degerler = hc_sahte.kahve_degerleri(acik=True)
    # ProgramFinished, yazilim guncellemesi: uyarilarda gorunur, engel degil
    degerler.update({540: 1, 21: 1})
    d = kahve_.durum_ozeti(aciklama, degerler)
    assert "İçecek hazır" in d["uyarilar"]
    assert d["hal"] == "hazir" and d["baslatma_engeli"] is None
    degerler[4611] = 1                                  # su tanki bos
    d = kahve_.durum_ozeti(aciklama, degerler)
    assert (d["hal"], d["hal_metni"]) == ("uyari", "Su bitti")


def test_sayaclar_ve_bakim_uygulamanin_fiksturuyle_ayni(aciklama):
    """Sahte makinenin (bekleme modu) sayac ve bakim degerleri sunucudan
    uygulamanin gercek-veri fiksturundeki gibi cikar (ios/HaalandCore
    KahveGercekVeriTestleri.gercekKahveDurumu): iki taraf ayni govdeyi
    sinar. Sicak su fincani 0x1015 = 4117, sut 0x1014 = 4116 (profilin
    FeatureMapping'i)."""
    d = kahve_.durum_ozeti(aciklama, hc_sahte.kahve_degerleri())
    assert d["sayaclar"] == {"kahve": 1200, "sutlu_kahve": 300,
                             "sicak_su_ml": 500, "sicak_su": 20, "sut": 10}
    assert d["bakima_kalan"] == {"kirec_cozme": 500, "temizlik": 150,
                                 "kirec_ve_temizlik": 450, "su_filtresi": 0}
    swift = (sunucu.KOK.parent / "ios" / "HaalandCore" / "Tests"
             / "HaalandCoreTests" / "KahveGercekVeriTestleri.swift")
    if not swift.exists():          # ios/ olmayan kopya (Docker imaji)
        pytest.skip("uygulama kaynagi yok")
    metin = swift.read_text(encoding="utf-8")
    govde = metin.split('gercekKahveDurumu = #"""', 1)[1].split('"""#')[0]
    ios = json.loads(govde)["durum"]
    assert d["sayaclar"] == ios["sayaclar"]
    assert d["bakima_kalan"] == ios["bakima_kalan"]


def test_durum_bagli_degilse_baglanti_yok(aciklama):
    d = kahve_.durum_ozeti(aciklama, hc_sahte.kahve_degerleri(acik=True),
                           bagli=False)
    assert d["hal"] == "baglanti_yok"
    assert d["baslatma_engeli"] == "Makineye şu an ulaşılamıyor"


def test_hazirlanan_favorinin_adi(aciklama):
    degerler = hc_sahte.kahve_degerleri(acik=True)
    degerler.update({256: hc_sahte.AMERICANO, 552: 3, 542: 40})
    d = kahve_.durum_ozeti(aciklama, degerler,
                           son={"program": hc_sahte.AMERICANO,
                                "ad": "Sabah"})
    assert (d["hal"], d["hal_metni"]) == ("hazirlaniyor", "Sabah · %40")
    assert d["hazirlanan"] == "Sabah" and d["ilerleme"] == 40
    # baska bir sey baslatildiysa icecegin kendi adi
    d = kahve_.durum_ozeti(aciklama, degerler,
                           son={"program": 8209, "ad": "Espresso"})
    assert d["hal_metni"] == "Americano · %40"


def _temizlik_calisiyor(aciklama, kisa, ilerleme=70):
    degerler = hc_sahte.kahve_degerleri(acik=True)
    uid = aciklama.uid("ConsumerProducts.CoffeeMaker.Program.CleaningModes."
                       + kisa)
    degerler.update({256: uid, 552: 3, 542: ilerleme})
    return kahve_.durum_ozeti(aciklama, degerler)


def test_acilis_durulamasi_icecek_degil_isinma(aciklama):
    """Gercek makine: uyandirinca ActiveProgram =
    CleaningModes.ApplianceOnRinsing, OperationState Run, %0-100. Bu
    icecek degil: 'Kahven hazir' yanlis cikmasin, engel 'isiniyor' olsun."""
    d = _temizlik_calisiyor(aciklama, "ApplianceOnRinsing")
    assert (d["hal"], d["hal_metni"]) == ("isiniyor", "Isınıyor")
    assert d["baslatma_engeli"] == "Makine ısınıyor; bitince başlatabilirsin"
    assert d["icecek"] is None and d["hazirlanan"] is None
    assert d["ilerleme"] is None


def test_kapanis_durulamasi_ve_bakim_programi(aciklama):
    d = _temizlik_calisiyor(aciklama, "ApplianceOffRinsing")
    assert (d["hal"], d["hal_metni"]) == ("uyku", "Kapanıyor")
    assert d["baslatma_engeli"] == "Makine kapanıyor"
    d = _temizlik_calisiyor(aciklama, "Descale")
    assert (d["hal"], d["hal_metni"]) == ("elle", "Bakım programı")
    assert d["icecek"] is None


def test_temizlik_bitip_hazir_olunca_normal(aciklama):
    degerler = hc_sahte.kahve_degerleri(acik=True)
    degerler[256] = aciklama.uid(
        "ConsumerProducts.CoffeeMaker.Program.CleaningModes."
        "ApplianceOnRinsing")
    d = kahve_.durum_ozeti(aciklama, degerler)      # OperationState Ready
    assert d["hal"] == "hazir" and d["baslatma_engeli"] is None


# --- menu ---

def test_menu_35_icecek_ve_gruplar(menu):
    icecekler = menu["icecekler"]
    assert len(icecekler) == 35
    sayim = {}
    for i in icecekler:
        sayim[i["grup"]] = sayim.get(i["grup"], 0) + 1
        assert set(i) >= {"anahtar", "ad", "grup", "secenekler"}
        assert set(i["secenekler"]) >= {"sertlik", "ml", "sut_orani",
                                        "fincan2"}
    assert sayim == {"sade": 6, "sutlu": 4, "su_sut": 3, "dunya": 22}
    # Ristretto / EspressoMacchiato profilde CoffeeWorld grubunda ama temel
    grup = {i["anahtar"]: i["grup"] for i in icecekler}
    assert grup["Ristretto"] == "sade"
    assert grup["EspressoMacchiato"] == "sutlu"
    assert grup["Americano"] == "dunya" and grup["Doppio"] == "dunya"
    assert [i["anahtar"] for i in icecekler][:3] == [
        "Espresso", "Ristretto", "EspressoDoppio"]
    json.dumps(menu)


def test_menu_anahtarlari_kendi_icecegine_cozulur(aciklama, menu):
    for i in menu["icecekler"]:
        uid = kahve_.icecek_coz(aciklama, i["anahtar"])
        assert aciklama.ad(uid).rsplit(".", 1)[-1] == i["anahtar"]


def test_menu_secenekleri_profilden(menu, aciklama):
    m = {i["anahtar"]: i for i in menu["icecekler"]}
    s = m["Americano"]["secenekler"]
    assert [x["deger"] for x in s["sertlik"]] == [
        "Mild", "Normal", "Strong", "VeryStrong"]
    assert [x["ad"] for x in s["sertlik"]] == [
        "Hafif", "Normal", "Güçlü", "Çok güçlü"]
    assert s["ml"] == {"en_az": 100, "en_cok": 160, "adim": 20,
                       "varsayilan": 140, "hazirlar": [
                           {"ad": "Küçük", "ml": 100},
                           {"ad": "Orta", "ml": 140},
                           {"ad": "Büyük", "ml": 160}]}
    assert s["sut_orani"] is None and s["fincan2"] is True
    assert m["Cappuccino"]["secenekler"]["sut_orani"] == {
        "en_az": 60, "en_cok": 80, "adim": 5, "varsayilan": 70}
    assert m["CaffeLatte"]["secenekler"]["sut_orani"]["adim"] == 10
    assert m["XLCoffee"]["secenekler"]["fincan2"] is False
    for anahtar in ("MilkFroth", "WarmMilk", "HotWater"):
        assert m[anahtar]["secenekler"]["sertlik"] is None
    for anahtar in ("ColdBrew", "ColdBrewMacchiato", "SlowBrew"):
        assert m[anahtar]["secenekler"]["ml"] is None
        assert m[anahtar]["secenekler"]["boy"]
    assert m["Cappuccino"]["ad"] == "Cappuccino"
    assert m["Galao"]["ad"] == "Galão"
    assert m["Americano"]["aciklama"] == "Espresso ve sıcak su"
    # her hazir boy ve sertlik gercekten bir istek olarak gecer
    izin = YazmaIzni(aciklama)
    for i in menu["icecekler"]:
        program = kahve_.icecek_coz(aciklama, i["anahtar"])
        s = i["secenekler"]
        for h in (s["ml"] or {}).get("hazirlar", []):
            kahve_.secenekleri_coz(aciklama, izin, program,
                                   {"program": i["anahtar"], "ml": h["ml"]})
        for x in s["sertlik"] or []:
            kahve_.secenekleri_coz(aciklama, izin, program,
                                   {"sertlik": x["deger"]})
        if s["sut_orani"]:
            o = s["sut_orani"]
            for deger in range(o["en_az"], o["en_cok"] + 1, o["adim"]):
                kahve_.secenekleri_coz(aciklama, izin, program,
                                       {"sut_orani": deger})


def test_favori_ayarlari_istek_olarak_geri_yollanabilir(aciklama):
    degerler = hc_sahte.kahve_degerleri(acik=True)
    izin = YazmaIzni(aciklama)
    for f in kahve_.durum_ozeti(aciklama, degerler)["favoriler"]:
        istek = dict(f["ayarlar"], program=f["program"])
        program = kahve_.icecek_coz(aciklama, istek["program"])
        kahve_.secenekleri_coz(aciklama, izin, program,
                               kahve_.istek_coz(json.dumps(istek)))


# --- ev agi kapisi (erisim.ev_lani_mi) ---

@pytest.mark.parametrize("es, yerel, vekil, beklenen", [
    (LAN, BEN, False, True),
    ("::ffff:192.168.1.25", BEN, False, True),
    (LAN, BEN, True, False),                  # vekil basligi: hayir
    (TAILSCALE, "100.64.0.2", False, False),
    ("127.0.0.1", "127.0.0.1", False, False),  # bu makine (ses araci)
    (BEN, BEN, False, False),                  # bu makine, kendi adresi
    ("10.0.0.5", BEN, False, False),
    ("192.168.2.5", BEN, False, False),
    ("fe80::1", BEN, False, False),
    ("bozuk", BEN, False, False),
    (None, BEN, False, False),
])
def test_ev_lani_mi(es, yerel, vekil, beklenen):
    assert erisim.ev_lani_mi(es, yerel, vekil) is beklenen


# --- sunucu: /menu, kapi, rutin, ses ---

def _istek(taban, yontem, yol, govde=None, basliklar=None):
    veri = None if govde is None else (
        govde if isinstance(govde, bytes) else json.dumps(govde).encode())
    istek = urllib.request.Request(taban + yol, data=veri, method=yontem,
                                   headers=dict(basliklar or {}))
    if veri is not None:
        istek.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(istek) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


class _Lamba(surucu.Surucu):
    def ac(self):
        pass

    def kapat(self):
        pass

    def durum(self):
        return {"acik": True}


@pytest.fixture
def servis(zip_yolu, monkeypatch):
    """Ev sunucusu: kahve makinesi (sahte makine, 127.0.0.1) + lamba.
    Istegin "kimden geldigi" X-Sahte-Es basligiyla (yalniz testte;
    erisim_dunyasi ile ayni dikis: Istek._uclar)."""
    monkeypatch.setattr(kahve_yerel.KahveYerelSurucu, "oturum_ayarlari",
                        HIZLI)
    makine = hc_sahte.SahteKahveMakinesi(acik=True)
    cihazlar = {
        "kahve": {"ad": "Kahve makinesi", "takma_adlar": [], "oda": "mutfak",
                  "tur": "kahve", "surucu": "homeconnect_yerel",
                  "adres": "127.0.0.1", "port": makine.port,
                  "profil": str(zip_yolu)},
        "lamba": {"ad": "Lamba", "oda": "mutfak", "tur": "isik",
                  "surucu": "x"}}
    kahve = kahve_yerel.KahveYerelSurucu(cihazlar["kahve"], {})
    kahve._ev_agi_bagla(lambda: True)
    suruculer = {"kahve": kahve, "lamba": _Lamba(cihazlar["lamba"], {})}
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    sunucu.kur(cihazlar, {}, suruculer, {
        "eski": {"baslik": "Eski", "tetik": [], "eylemler": [
            {"cihaz": "kahve", "eylem": "icecek", "deger": "Espresso"},
            {"cihaz": "lamba", "eylem": "ac"}]}}, takip)
    monkeypatch.setattr(sunucu.Istek, "_uclar", lambda self: (
        self.headers.get("X-Sahte-Es", "127.0.0.1"),
        "127.0.0.1" if self.headers.get("X-Sahte-Es") is None else BEN))
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], kahve, makine
    s.shutdown()
    if kahve._oturum is not None:
        kahve._oturum.durdur(2)
    makine.kapat()


def test_menu_yolu(servis):
    taban, kahve, makine = servis
    kod, govde = _istek(taban, "GET", "/menu/kahve")
    assert kod == 200 and len(govde["icecekler"]) == 35
    assert makine.tcp_sayisi == 0                  # profilden, makineye gitmez
    assert _istek(taban, "GET", "/menu/lamba") == (
        404, {"hata": "bu cihazın menüsü yok"})
    assert _istek(taban, "GET", "/menu/yok")[0] == 404
    # menu bir eylem degil
    assert _istek(taban, "POST", "/eylem/kahve/menu")[0] == 404


def _icecek(taban, es=None, ek=None, eylem="icecek", deger=None):
    basliklar = dict(ek or {})
    if es:
        basliklar["X-Sahte-Es"] = es
    if deger is None:
        deger = json.dumps({"program": "Espresso", "sertlik": "Strong",
                            "ml": 40, "fincan": 1})
    return _istek(taban, "POST", "/eylem/kahve/" + eylem,
                  {"deger": deger}, basliklar)


def test_icecek_yalniz_ev_agindan(servis):
    taban, kahve, makine = servis
    assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazir", sure=5)
    uzak = (403, {"hata": "Kahve yalnız evdeyken başlatılır. Makineyi "
                          "buradan hazırlayabilirsin."})
    assert _icecek(taban, TAILSCALE) == uzak
    assert _icecek(taban, TAILSCALE, eylem="favori", deger=1) == uzak
    # Tailscale'den gelip "ben evdeyim" diyen baslik ise yaramaz
    assert _icecek(taban, TAILSCALE,
                   {"X-Forwarded-For": "192.168.1.63"}) == uzak
    # evdeki adres ama vekil basligiyla: guvenilmez
    assert _icecek(taban, LAN, {"X-Real-IP": LAN}) == uzak
    # bu makinenin kendisi (ses asistaninin araci): sesle baslamaz
    kod, govde = _icecek(taban)
    assert kod == 403 and "sesle başlatılmaz" in govde["hata"]
    assert makine.icecekler == []
    # evdeki telefon: baslar
    assert _icecek(taban, LAN) == (200, {"tamam": True,
                                         "sonuc": "Espresso hazırlanıyor"})
    assert bekle_kosul(lambda: len(makine.icecekler) == 1)
    assert makine.icecekler[0][0] == hc_sahte.ESPRESSO


def test_icecek_ev_agi_ayardan(servis, monkeypatch):
    """Ev agi sabit degil: kur(ev_lani=) / calistir()'in EV_LANI ya da
    makineden turettigi ag. 10.0.0.0/24 evinde 192.168.1.x evden sayilmaz."""
    taban, kahve, makine = servis
    assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazir", sure=5)
    uzak = (403, {"hata": "Kahve yalnız evdeyken başlatılır. Makineyi "
                          "buradan hazırlayabilirsin."})
    on_ag = (ipaddress.ip_network("10.0.0.0/24"),)
    monkeypatch.setattr(sunucu, "_EV_LANI", on_ag)
    assert _icecek(taban, LAN) == uzak
    # makineden turetilen (her istekte cagrilan) ag da ayni kapidan gecer
    monkeypatch.setattr(sunucu, "_EV_LANI", lambda: on_ag)
    assert _icecek(taban, LAN) == uzak
    # ag bulunamadi (bos): kimse evden sayilmaz
    monkeypatch.setattr(sunucu, "_EV_LANI", lambda: ())
    assert _icecek(taban, "10.0.0.25") == uzak
    assert makine.icecekler == []
    monkeypatch.setattr(sunucu, "_EV_LANI", lambda: on_ag)
    assert _icecek(taban, "10.0.0.25") == (
        200, {"tamam": True, "sonuc": "Espresso hazırlanıyor"})
    assert bekle_kosul(lambda: len(makine.icecekler) == 1)


def test_uyandirmak_her_yerden(servis):
    taban, kahve, makine = servis
    for es in (TAILSCALE, LAN, None):
        kod, _ = _istek(taban, "POST", "/eylem/kahve/ac", {},
                        {"X-Sahte-Es": es} if es else {})
        assert kod == 200


def test_favori_evden_baslar_ve_kutucuk_adini_soyler(servis):
    taban, kahve, makine = servis
    assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazir", sure=5)
    kod, govde = _icecek(taban, LAN, eylem="favori", deger=1)
    assert kod == 200, govde
    assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazirlaniyor"
                       or len(makine.icecekler) == 1)
    assert makine.icecekler[0][0] == hc_sahte.AMERICANO
    assert kahve._son == {"program": hc_sahte.AMERICANO, "ad": "Sabah"}


def test_surucu_hatasi_turkce_json(servis):
    taban, kahve, makine = servis
    assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazir", sure=5)
    kod, govde = _icecek(taban, LAN, deger=json.dumps(
        {"program": "Espresso", "ml": 30}))
    assert kod == 502 and "35–50" in govde["hata"]


def test_rutin_kahve_baslatamaz(servis):
    taban, kahve, makine = servis
    # yazarken: icecek / favori rutin adimi olamaz
    bilgiler = sunucu._eylem_bilgileri(sunucu._gorunum("yonetici"))
    assert "icecek" not in bilgiler["kahve"]
    assert "favori" not in bilgiler["kahve"]
    assert {"ac", "kahve_yap"} <= set(bilgiler["kahve"])
    with pytest.raises(rutin.Gecersiz):
        rutin.dogrula({"baslik": "Sabah", "tetik": [], "adimlar": [
            {"cihaz": "kahve", "eylem": "icecek", "deger": "Espresso"}]},
            bilgiler)
    # kayitta kalmis eski bir rutin: adim calismaz, digerleri calisir
    assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazir", sure=5)
    sonuc = sunucu._rutin_calistir("eski", g=sunucu._gorunum("yonetici"))
    kahve_adimi, lamba_adimi = sonuc["adimlar"]
    assert kahve_adimi["tamam"] is False
    assert "sesle başlatılmaz" in kahve_adimi["hata"]
    assert lamba_adimi["tamam"] is True
    assert makine.icecekler == []


def test_sesli_kahve_yap_yalniz_uyandirir(zip_yolu, monkeypatch):
    monkeypatch.setattr(kahve_yerel.KahveYerelSurucu, "oturum_ayarlari",
                        HIZLI)
    makine = hc_sahte.SahteKahveMakinesi(acik=False, durulama_sn=0.3)
    cihazlar = {"kahve": {"ad": "Kahve makinesi", "takma_adlar": [],
                          "oda": "mutfak", "tur": "kahve",
                          "surucu": "homeconnect_yerel",
                          "adres": "127.0.0.1", "port": makine.port,
                          "profil": str(zip_yolu)}}
    kahve = kahve_yerel.KahveYerelSurucu(cihazlar["kahve"], {})
    kahve._ev_agi_bagla(lambda: True)
    sunucu.kur(cihazlar, {}, {"kahve": kahve}, {},
               saglik.SaglikTakibi({"kahve": kahve}, cihazlar))
    g = sunucu._gorunum("yonetici")
    try:
        assert sunucu._komut_calistir("kahve yap", g) == (
            "Makineyi hazırlıyorum. Fincanı koyunca panelden başlat")
        assert bekle_kosul(lambda: kahve.durum()["acik"] is True)
        # durulama surerken / bittikten sonra: icecek yine baslamaz
        assert bekle_kosul(lambda: kahve.durum()["hal"] == "hazir", sure=5)
        assert sunucu._komut_calistir("kahve pişir", g) == (
            "Makine hazır. Fincanı koyup panelden başlat")
        assert makine.icecekler == []
        assert not [m for m in makine.mesajlar()
                    if m.get("resource") == "/ro/activeProgram"]
    finally:
        if kahve._oturum is not None:
            kahve._oturum.durdur(2)
        makine.kapat()
