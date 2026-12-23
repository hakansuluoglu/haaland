"""ev/homeconnect_yerel/yazma.py — yazma izin listesi (faz 2) ve TEK kapi.

Kapi birim testleri sentetik profil fiksturunden turetilen YazmaIzni
ile; kapinin gercekten tek yol oldugu ise sahte cihazla (hc_sahte,
127.0.0.1) gosterilir: yasak mesaj kuyruga dogrudan konsa bile cihaza tek
bayt gitmez. Evdeki makineye baglanilmaz.
"""
import time

import pytest

from ev.homeconnect_yerel import oturum as ot
from ev.homeconnect_yerel import profil
from ev.homeconnect_yerel import yazma
from ev.homeconnect_yerel.yazma import YazmaIzni, YazmaYasak
from ev.tests import hc_sahte
from ev.tests.hc_sahte import bekle_kosul

ESPRESSO, CAPPUCCINO, AMERICANO = 8209, 8212, 20511
DOPPIO, RISTRETTO, MACCHIATO = 8219, 8208, 8210
GUC, FAVORI_001 = 539, 32828
SERT, ML, COKLU, ORAN, ISIM, AROMA = 5121, 5122, 5125, 5123, 5131, 5136
HIZLI = dict(baglanti_sn=1.0, istek_sn=1.0, ping_araligi=30.0,
             pong_bekleme=30.0, ilk_gecikme=0.05, azami_gecikme=0.2,
             azami_oturum_sn=0)
CEKIRDEK_ICECEKLER = {"CaffeGrande", "CaffeLatte", "Cappuccino", "Coffee",
                      "Espresso", "EspressoDoppio", "EspressoMacchiato",
                      "HotWater", "LatteMacchiato", "MilkFroth", "Ristretto",
                      "WarmMilk", "XLCoffee"}


@pytest.fixture(scope="module")
def aciklama(tmp_path_factory):
    yol = hc_sahte.profil_zip(tmp_path_factory.mktemp("p") / "p.zip")
    return profil.oku(str(yol)).aciklama


@pytest.fixture(scope="module")
def izin(aciklama):
    return YazmaIzni(aciklama)


def _post(kaynak, veri):
    return {"action": "POST", "resource": kaynak, "data": veri}


def _deger(*ciftler):
    return [{"uid": u, "value": v} for u, v in ciftler]


def _baslat(program, *ciftler):
    return [{"program": program, "options": _deger(*ciftler)}]


# --- izin listesinin icerigi ---

def test_izinli_programlar_yalniz_icecekler(izin, aciklama):
    adlar = {aciklama.ad(u) for u in izin.programlar}
    assert all(a.startswith(("ConsumerProducts.CoffeeMaker.Program.Beverage.",
                             "ConsumerProducts.CoffeeMaker.Program."
                             "CoffeeWorld.")) for a in adlar)
    kisa = {a.rsplit(".", 1)[-1] for a in adlar
            if ".Program.Beverage." in a}
    assert kisa == CEKIRDEK_ICECEKLER
    assert AMERICANO in izin.programlar
    # temizlik, favoriler izinli degil
    assert not any("CleaningModes" in a or "Favorite" in a for a in adlar)
    assert FAVORI_001 not in izin.programlar
    assert izin.guc_uid == GUC
    assert izin.guc_degerleri == {2: "On", 3: "Standby"}


def test_yalniz_yazilabilir_icecek_secenekleri(izin, aciklama):
    adlar = {aciklama.ad(u).rsplit(".", 1)[-1]
             for secenekler in izin.programlar.values() for u in secenekler}
    assert adlar <= {"BeanAmount", "FillQuantity", "MultipleBeverages",
                     "CoffeeMilkRatio", "HotWaterTemperature", "AromaSelect",
                     "BeverageSize"}
    assert ISIM not in izin.programlar[ESPRESSO]        # DisplayName
    assert set(izin.programlar[ESPRESSO]) == {SERT, ML, COKLU, AROMA}


@pytest.mark.parametrize("calistirma, izinli", [
    (None, True),               # nitelik yok: icecekler boyle (hcws:
    ("selectandstart", True),   # varsayilan selectandstart)
    ("startonly", True),
    ("none", False),            # profilde yalniz 3 temizlik programi
    ("selectonly", False),
    ("SelectOnly", False),
])
def test_calistirma_niteligi_baslatilamazi_eler(aciklama, calistirma,
                                                izinli):
    kayit = dict(aciklama.programlar[ESPRESSO])
    assert yazma.izinli_program_mi(kayit)
    kayit["calistirma"] = calistirma
    assert yazma.izinli_program_mi(kayit) is izinli


def test_profilde_calistirmasi_none_olanlar_izinli_degil(izin, aciklama):
    yasak = [u for u, p in aciklama.programlar.items()
             if (p.get("calistirma") or "").lower() == "none"]
    assert yasak and not set(yasak) & set(izin.programlar)


# --- izinliler ---

@pytest.mark.parametrize("mesaj, program", [
    (_post("/ro/values", _deger((GUC, 2))), None),
    (_post("/ro/values", _deger((GUC, 3))), None),
    (_post("/ro/values", _deger((SERT, 60), (ML, 40))), ESPRESSO),
    (_post("/ro/values", _deger((COKLU, True))), ESPRESSO),
    (_post("/ro/values", _deger((ORAN, 70))), CAPPUCCINO),
    (_post("/ro/activeProgram", _baslat(ESPRESSO)), None),
    (_post("/ro/activeProgram", _baslat(ESPRESSO, (SERT, 60), (ML, 40))),
     ESPRESSO),
    (_post("/ro/activeProgram", _baslat(RISTRETTO)), None),
    (_post("/ro/activeProgram", _baslat(MACCHIATO)), None),
    (_post("/ro/activeProgram", _baslat(AMERICANO, (SERT, 60), (ML, 160),
                                        (COKLU, False))), None),
    (_post("/ro/activeProgram", _baslat(DOPPIO, (SERT, 80))), None),
])
def test_kapi_izinliler(izin, mesaj, program):
    ot.giden_denetimi(mesaj, yazma_izni=izin, program=program)


# --- yasaklar: her sinif ---

YASAKLAR = [
    # baska kaynaklar
    ("selectedProgram", _post("/ro/selectedProgram", _baslat(ESPRESSO)),
     None),
    ("ci", _post("/ci/authentication", [{"nonce": "x"}]), None),
    ("ci tz", _post("/ci/tzInfo", [{"tz": "x"}]), None),
    ("ni wifi", _post("/ni/config", [{"interfaceID": 0}]), None),
    ("iz", _post("/iz/services", [{"x": 1}]), None),
    ("ei", _post("/ei/deviceReady", [{"x": 1}]), None),
    ("ro baska", _post("/ro/activeProgram/options", _deger((SERT, 60))),
     ESPRESSO),
    # komutlar ve ayarlar /ro/values ile
    ("AbortProgram", _post("/ro/values", _deger((512, True))), ESPRESSO),
    ("DeactivateWiFi", _post("/ro/values", _deger((1, True))), ESPRESSO),
    ("AllowSoftwareUpdate", _post("/ro/values", _deger((611, True))),
     ESPRESSO),
    ("AllowSoftwareDownload", _post("/ro/values", _deger((594, True))),
     ESPRESSO),
    ("AcknowledgeEvent", _post("/ro/values", _deger((6, True))), ESPRESSO),
    ("DeactivateRemoteControlStart", _post("/ro/values",
                                           _deger((555, True))), ESPRESSO),
    ("ChildLock", _post("/ro/values", _deger((524, True))), ESPRESSO),
    ("Favorite.001.Name", _post("/ro/values", _deger((32825, "x"))),
     ESPRESSO),
    ("Favorite.001.Program", _post("/ro/values", _deger((32826, {}))),
     ESPRESSO),
    ("SelectedProgram uid", _post("/ro/values", _deger((257, ESPRESSO))),
     ESPRESSO),
    ("DisplayName", _post("/ro/values", _deger((ISIM, "x"))), ESPRESSO),
    ("ProgramName (salt okuma)", _post("/ro/values", _deger((32772, "x"))),
     ESPRESSO),
    # temizlik / favori / bilinmeyen programi baslatma
    ("CleaningModes", _post("/ro/activeProgram", _baslat(16400)), None),
    ("CleaningModes 16420", _post("/ro/activeProgram", _baslat(16420)),
     None),
    ("favori programi", _post("/ro/activeProgram", _baslat(FAVORI_001)),
     None),
    ("bilinmeyen program", _post("/ro/activeProgram", _baslat(99999)), None),
    # guc
    ("guc baska deger", _post("/ro/values", _deger((GUC, 1))), None),
    ("guc bool", _post("/ro/values", _deger((GUC, True))), None),
    ("guc + secenek", _post("/ro/values", _deger((GUC, 2), (SERT, 60))),
     ESPRESSO),
    # secenek kurallari
    ("hedefsiz secenek", _post("/ro/values", _deger((SERT, 60))), None),
    ("programda olmayan secenek", _post("/ro/values", _deger((ORAN, 70))),
     ESPRESSO),
    ("hacim alt sinir", _post("/ro/values", _deger((ML, 30))), ESPRESSO),
    ("hacim ust sinir", _post("/ro/values", _deger((ML, 55))), ESPRESSO),
    ("hacim adim", _post("/ro/values", _deger((ML, 42))), ESPRESSO),
    ("hacim bool", _post("/ro/values", _deger((ML, True))), ESPRESSO),
    ("hacim metin", _post("/ro/values", _deger((ML, "40"))), ESPRESSO),
    ("sayim disi", _post("/ro/values", _deger((SERT, 50))), ESPRESSO),
    ("sayim bool", _post("/ro/values", _deger((SERT, True))), ESPRESSO),
    ("varsayilan bile sayim disi", _post("/ro/activeProgram",
                                         _baslat(DOPPIO, (SERT, 100))), None),
    ("program-ici sayim araligi", _post("/ro/values", _deger((ORAN, 30))),
     CAPPUCCINO),
    ("mantiksal sayi", _post("/ro/values", _deger((COKLU, 1))), ESPRESSO),
    ("ayni uid iki kez", _post("/ro/values", _deger((SERT, 60), (SERT, 40))),
     ESPRESSO),
    # bicim
    ("uid ilk degil", _post("/ro/values", [{"value": 60, "uid": SERT}]),
     ESPRESSO),
    ("fazla anahtar", _post("/ro/values", [{"uid": SERT, "value": 60,
                                            "x": 1}]), ESPRESSO),
    ("uid metin", _post("/ro/values", [{"uid": "5121", "value": 60}]),
     ESPRESSO),
    ("bos liste", _post("/ro/values", []), ESPRESSO),
    ("liste degil", _post("/ro/values", {"uid": GUC, "value": 2}), None),
    ("program/options sirasi", _post("/ro/activeProgram", [
        {"options": [], "program": ESPRESSO}]), None),
    ("iki program", _post("/ro/activeProgram",
                          _baslat(ESPRESSO) + _baslat(ESPRESSO)), None),
    ("optionssiz", _post("/ro/activeProgram", [{"program": ESPRESSO}]),
     None),
    ("baska hedef", _post("/ro/activeProgram", _baslat(CAPPUCCINO)),
     ESPRESSO),
    ("baslatmada sinir disi", _post("/ro/activeProgram",
                                    _baslat(ESPRESSO, (ML, 160))), None),
    # eylemler
    ("GET verili", {"action": "GET", "resource": "/ro/values",
                    "data": _deger((GUC, 2))}, None),
    ("NOTIFY", {"action": "NOTIFY", "resource": "/ro/values",
                "data": _deger((GUC, 2))}, None),
    ("RESPONSE", {"action": "RESPONSE", "resource": "/ro/values",
                  "data": _deger((GUC, 2))}, None),
    ("DELETE", {"action": "DELETE", "resource": "/ro/values",
                "data": _deger((GUC, 2))}, None),
    ("ek ust alan", dict(_post("/ro/values", _deger((GUC, 2))), code=0),
     None),
]


@pytest.mark.parametrize("ad, mesaj, program", YASAKLAR,
                         ids=[y[0] for y in YASAKLAR])
def test_kapi_yasaklar(izin, ad, mesaj, program):
    with pytest.raises(YazmaYasak):
        ot.giden_denetimi(mesaj, yazma_izni=izin, program=program)


def test_yazma_izni_yoksa_guc_bile_yasak():
    with pytest.raises(YazmaYasak):
        ot.giden_denetimi(_post("/ro/values", _deger((GUC, 2))))


def test_el_sikismada_yazma_izni_gecmez(izin):
    with pytest.raises(YazmaYasak):
        ot.giden_denetimi(_post("/ro/values", _deger((GUC, 2))),
                          el_sikismada=True, yazma_izni=izin)


# --- canli tarif (allDescriptionChanges / descriptionChange) ---

@pytest.mark.parametrize("canli", [
    {SERT: {"access": "READ"}},
    {SERT: {"access": "read"}},
    {SERT: {"access": "NONE"}},
    {SERT: {"available": False, "access": "READWRITE"}},
])
def test_canli_erisim_yazilamaz(izin, canli):
    with pytest.raises(YazmaYasak):
        ot.giden_denetimi(_post("/ro/values", _deger((SERT, 60))),
                          yazma_izni=izin, program=ESPRESSO, canli=canli)


def test_canli_sinirlar_secili_programa_gore(izin):
    # gercek dokum: secili favori bir Americano iken FillQuantity 100-160
    canli = {ML: {"access": "READWRITE", "min": 100, "max": 160,
                  "stepSize": 20},
             SERT: {"access": "READWRITE", "max": 40}}
    with pytest.raises(YazmaYasak, match="secili icecek"):
        ot.giden_denetimi(_post("/ro/values", _deger((ML, 40))),
                          yazma_izni=izin, program=ESPRESSO, canli=canli)
    with pytest.raises(YazmaYasak, match="secili icecek"):
        ot.giden_denetimi(_post("/ro/values", _deger((SERT, 60))),
                          yazma_izni=izin, program=AMERICANO, canli=canli)
    ot.giden_denetimi(_post("/ro/values", _deger((ML, 120), (SERT, 40))),
                      yazma_izni=izin, program=AMERICANO, canli=canli)
    # baslatmadaki secenekler hedef programa ait: canli tarif uygulanmaz
    ot.giden_denetimi(_post("/ro/activeProgram",
                            _baslat(ESPRESSO, (ML, 40))),
                      yazma_izni=izin, canli=canli)


def test_canli_guc_erisimi(izin):
    with pytest.raises(YazmaYasak):
        ot.giden_denetimi(_post("/ro/values", _deger((GUC, 2))),
                          yazma_izni=izin, canli={GUC: {"access": "READ"}})


# --- TEK kapi: sahte cihazla, kuyruga dogrudan konan yasak mesaj ---

@pytest.fixture
def kur(aciklama):
    acik = []

    def kur_(makine=None, yazma_izni=True, **ayar):
        makine = makine or hc_sahte.SahteKahveMakinesi(acik=True,
                                                       secili=ESPRESSO)
        secenek = dict(HIZLI)
        secenek.update(ayar)
        oturum = ot.Oturum(
            "127.0.0.1", hc_sahte.ANAHTAR, port=makine.port,
            gunluk=lambda satir: None,
            yazma_izni=YazmaIzni(aciklama) if yazma_izni else None,
            **secenek)
        acik.append((makine, oturum))
        oturum.baslat()
        assert oturum.hazir_bekle(3)
        assert bekle_kosul(oturum.taze_mi)
        return makine, oturum
    yield kur_
    for makine, oturum in acik:
        oturum.durdur(2)
        makine.kapat()


def _postlar(makine):
    return [m for m in makine.mesajlar() if m["action"] == "POST"]


@pytest.mark.parametrize("ad, mesaj, program", [
    y for y in YASAKLAR if y[1]["action"] in ("GET", "POST")
    and "data" in y[1] and y[0] != "ek ust alan"],
    ids=[y[0] for y in YASAKLAR if y[1]["action"] in ("GET", "POST")
         and "data" in y[1] and y[0] != "ek ust alan"])
def test_kuyruga_dogrudan_konan_yasak_cihaza_gitmez(kur, ad, mesaj,
                                                    program):
    makine, oturum = kur()
    once = len(makine.mesajlar())
    bekleyen = ot._Bekleyen(mesaj["resource"], mesaj["action"],
                            mesaj["data"], program)
    bekleyen.baglanti_no = oturum._baglanti_no
    basla = time.monotonic()
    with oturum._kilit:
        oturum._giden.append(bekleyen)
    oturum._uyandir()
    assert bekleyen.olay.wait(2)
    # yasak, zaman asimi olarak degil YazmaYasak olarak doner (hemen)
    assert isinstance(bekleyen.hata, YazmaYasak)
    assert time.monotonic() - basla < 0.9
    # _yaz'in kendisi de reddeder (tek bayt gitmeden)
    tam = dict(mesaj, sID=1, msgID=1, version=1)
    with pytest.raises(YazmaYasak):
        oturum._yaz(tam, program=program)
    time.sleep(0.1)
    assert len(makine.mesajlar()) == once        # cihaza HICBIR sey
    assert _postlar(makine) == []
    assert oturum.durum == "bagli"


def test_salt_okuma_oturumu_guc_yazamaz(kur):
    makine, oturum = kur(yazma_izni=False)
    with pytest.raises(YazmaYasak):
        oturum.yaz("/ro/values", _deger((GUC, 3)))
    with pytest.raises(YazmaYasak):
        oturum.guc_yaz(False)
    with pytest.raises(YazmaYasak):
        oturum.program_baslat(ESPRESSO)
    bekleyen = ot._Bekleyen("/ro/values", "POST", _deger((GUC, 3)))
    bekleyen.baglanti_no = oturum._baglanti_no
    with oturum._kilit:
        oturum._giden.append(bekleyen)
    oturum._uyandir()
    assert bekleyen.olay.wait(2)
    assert isinstance(bekleyen.hata, YazmaYasak)
    time.sleep(0.1)
    assert _postlar(makine) == []


def test_izinli_yazma_kapidan_gecer_ve_gider(kur):
    makine, oturum = kur()
    cevap = oturum.yaz("/ro/values", _deger((SERT, 80)), program=ESPRESSO)
    assert cevap["action"] == "RESPONSE" and "code" not in cevap
    assert [(m["resource"], m["data"]) for m in _postlar(makine)] == [
        ("/ro/values", [{"uid": SERT, "value": 80}])]
    # POST yaniti cihaz durumu sayilmaz; deger NOTIFY'dan gelir
    assert bekle_kosul(lambda: oturum.degerler().get(SERT) == 80)


def test_onceki_baglantida_kuyruga_giren_yeni_baglantida_gitmez(kur):
    makine, oturum = kur()
    bekleyen = ot._Bekleyen("/ro/values", "POST", _deger((GUC, 3)))
    bekleyen.baglanti_no = oturum._baglanti_no - 1      # eski baglanti
    with oturum._kilit:
        oturum._giden.append(bekleyen)
    oturum._uyandir()
    assert bekleyen.olay.wait(2)
    assert isinstance(bekleyen.hata, ot.Kopuk)
    time.sleep(0.1)
    assert _postlar(makine) == []


def test_vazgecilen_istek_gonderilmez(kur):
    makine, oturum = kur()
    bekleyen = ot._Bekleyen("/ro/values", "POST", _deger((GUC, 3)))
    bekleyen.baglanti_no = oturum._baglanti_no
    bekleyen.bitir(hata=TimeoutError("cagiran vazgecti"))
    with oturum._kilit:
        oturum._giden.append(bekleyen)
    oturum._uyandir()
    time.sleep(0.2)
    assert _postlar(makine) == []


def test_gonderim_aninda_kapi_reddederse_bekleyene_yazmayasak(kur,
                                                             monkeypatch):
    makine, oturum = kur()
    asil = oturum._denetle
    sayac = []

    def ikincide_reddet(mesaj, program=None):
        sayac.append(mesaj.get("resource"))
        if len(sayac) == 2:
            raise YazmaYasak("tarif bu arada degisti")
        return asil(mesaj, program)
    monkeypatch.setattr(oturum, "_denetle", ikincide_reddet)
    with pytest.raises(YazmaYasak):
        oturum.yaz("/ro/values", _deger((GUC, 3)))
    assert oturum.durum == "bagli"
    time.sleep(0.1)
    assert _postlar(makine) == []

