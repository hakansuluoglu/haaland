"""ev/homeconnect_yerel/oturum.py — el sikisma, salt-okuma kapisi,
istek/yanit, NOTIFY, ping/pong, kopus ve yeniden baglanma.

Hepsi 127.0.0.1'deki sahte cihazla (hc_sahte.SahteMakine: gercek TLS-PSK +
websocket); evdeki makineye baglanilmaz. Sureler kucultulmustur.
"""
import json
import threading
import time

import pytest

from ev.homeconnect_yerel import oturum as ot
from ev.tests import hc_sahte
from ev.tests.hc_sahte import bekle_kosul

HIZLI = dict(baglanti_sn=1.0, istek_sn=1.0, ping_araligi=30.0,
             pong_bekleme=30.0, ilk_gecikme=0.05, azami_gecikme=0.2,
             azami_oturum_sn=0)

# Faz 1'de cihaza gidebilecek (eylem, kaynak) ciftlerinin TAMAMI.
IZINLI_CIFTLER = {("RESPONSE", "/ei/initialValues"),
                  ("NOTIFY", "/ei/deviceReady"),
                  ("GET", "/ci/authentication")} | {
                      ("GET", k) for k in ot.OKUMA_IZINLI}


@pytest.fixture
def kur():
    acik = []

    def kur_(makine=None, anahtar=hc_sahte.ANAHTAR, **ayar):
        makine = makine or hc_sahte.SahteMakine()
        secenek = dict(HIZLI)
        secenek.update(ayar)
        gunluk = []
        oturum = ot.Oturum("127.0.0.1", anahtar, port=makine.port,
                           gunluk=gunluk.append, **secenek)
        oturum.gunluk_satirlari = gunluk
        acik.append((makine, oturum))
        oturum.baslat()
        return makine, oturum
    yield kur_
    for makine, oturum in acik:
        oturum.durdur(2)
        makine.kapat()


def _ciftler(makine, no=None):
    return [(m["action"], m["resource"]) for m in makine.mesajlar(no)]


# --- el sikisma ---

def test_el_sikisma_sirasi_surumler_ve_kimlik(kur):
    makine, oturum = kur()
    assert oturum.hazir_bekle(3)
    assert bekle_kosul(lambda: 0 in makine.bitenler)
    gelen = makine.mesajlar(0)
    assert [(m["action"], m["resource"]) for m in gelen] == [
        ("RESPONSE", "/ei/initialValues"), ("GET", "/ci/services"),
        ("GET", "/iz/info"), ("NOTIFY", "/ei/deviceReady"),
        ("GET", "/ro/allMandatoryValues"),
        ("GET", "/ro/allDescriptionChanges")]
    cevap = gelen[0]
    # initialValues'a cevap: cihazin sID / msgID / version'u, surum 2 ->
    # "Application", sabit istemci adi
    assert cevap["sID"] == hc_sahte.ILK_SID
    assert cevap["msgID"] == hc_sahte.ILK_CIHAZ_MSG_ID
    assert cevap["version"] == 2
    assert cevap["data"] == [{"deviceType": "Application",
                              "deviceName": ot.CIHAZ_ADI,
                              "deviceID": ot.CIHAZ_KIMLIGI}]
    # bizim msgID'ler edMsgID'den baslar ve birer artar
    assert [m["msgID"] for m in gelen[1:]] == [
        hc_sahte.ILK_ED_MSG_ID + i for i in range(5)]
    assert all(m["sID"] == hc_sahte.ILK_SID for m in gelen)
    # /ci/services surum 1; sonrakiler servis surumuyle; deviceReady verisiz
    assert gelen[1]["version"] == 1
    assert gelen[3]["version"] == 2 and "data" not in gelen[3]
    assert gelen[4]["version"] == 1 and "data" not in gelen[4]
    # yukseltme: /homeconnect, Origin YOK; PSK kimligi None
    satir, basliklar = makine.istek_basliklari[0]
    assert satir == "GET /homeconnect HTTP/1.1"
    assert "origin" not in basliklar
    assert makine.psk_kimlikleri == [None]
    assert oturum.durum == "bagli"
    assert oturum.servisler() == {"ci": 3, "ei": 2, "iz": 1, "ni": 1,
                                  "ro": 1}
    assert oturum.bilgi()["vib"] == "ORNEK01"


def test_eski_surum_ci2_ei1_kimlik_dogrulama_ve_bilgi_hatasi_tolere(kur):
    makine = hc_sahte.SahteMakine(
        ei_surum=1,
        servisler=[{"service": "ci", "version": 2},
                   {"service": "ei", "version": 1},
                   {"service": "ro", "version": 1}],
        hata_kodlari={"/ci/info": 400})
    makine, oturum = kur(makine)
    assert oturum.hazir_bekle(3)
    gelen = makine.mesajlar(0)
    assert [(m["action"], m["resource"]) for m in gelen] == [
        ("RESPONSE", "/ei/initialValues"), ("GET", "/ci/services"),
        ("GET", "/ci/authentication"), ("GET", "/ci/info"),
        ("GET", "/ro/allMandatoryValues"),
        ("GET", "/ro/allDescriptionChanges")]
    assert gelen[0]["data"][0]["deviceType"] == 2         # surum 1
    nonce = gelen[2]["data"][0]["nonce"]
    assert gelen[2]["version"] == 2 and len(nonce) == 43 and "=" not in nonce
    assert oturum.el_sikisma_hatalari()[0]["kaynak"] == "/ci/info"
    assert oturum.el_sikisma_hatalari()[0]["kod"] == 400
    assert oturum.durum == "bagli"


def test_degerler_bildirimler_ve_tarif_degisiklikleri(kur):
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("bildir", "/ro/values", [{"uid": 4096, "value": 2},
                                  {"uid": 552, "value": 3}]),
        ("bildir", "/ro/descriptionChange", [{"uid": 539,
                                              "available": False}])]})
    gelenler = []
    makine, oturum = kur(makine, dinleyici=gelenler.append)
    assert oturum.hazir_bekle(3)
    assert bekle_kosul(lambda: len(gelenler) == 2)
    assert oturum.degerler()[4096] == 2
    assert oturum.degerler()[552] == 3
    assert oturum.degerler()[4099] == 1234            # allMandatoryValues
    assert oturum.aciklama_degisiklikleri()[539] == {
        "parentUID": 258, "available": False, "access": "READWRITE"}
    assert [m["resource"] for m in gelenler] == ["/ro/values",
                                                 "/ro/descriptionChange"]
    assert oturum.son_guncelleme is not None


def test_dinleyici_hatasi_oturumu_dusurmez(kur):
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("bildir", "/ro/values", [{"uid": 552, "value": 3}]),
        ("bildir", "/ro/values", [{"uid": 552, "value": 4}])]})

    def bozuk(_mesaj):
        raise RuntimeError("dinleyici patladi")
    makine, oturum = kur(makine, dinleyici=bozuk)
    assert bekle_kosul(lambda: oturum.degerler().get(552) == 4)
    assert oturum.durum == "bagli"
    assert any("dinleyici" in s for s in oturum.gunluk_satirlari)


# --- istek / yanit ---

def test_istek_msgid_ile_eslesir_arada_bildirim_islenir(kur):
    makine = hc_sahte.SahteMakine(cevap_oncesi={
        "/iz/info": [("/ro/values", [{"uid": 552, "value": 5}])]})
    gelenler = []
    makine, oturum = kur(makine, dinleyici=gelenler.append)
    assert oturum.hazir_bekle(3)
    yanit = oturum.istek("/iz/info")
    giden = makine.mesajlar(0)[-1]
    assert giden["resource"] == "/iz/info"
    assert yanit["msgID"] == giden["msgID"]
    assert yanit["data"][0]["swVersion"] == "3.11.7.1"
    assert oturum.degerler()[552] == 5


def test_cihaz_hata_kodu_cihaz_hatasi(kur):
    makine = hc_sahte.SahteMakine(
        hata_kodlari={"/ro/allDescriptionChanges": 537})
    makine, oturum = kur(makine)
    assert oturum.hazir_bekle(3)
    assert oturum.el_sikisma_hatalari()[0]["kod"] == 537
    with pytest.raises(ot.CihazHatasi) as bilgi:
        oturum.istek("/ro/allDescriptionChanges")
    assert bilgi.value.kod == 537
    assert "uzaktan kontrol izni kapali" in str(bilgi.value)
    assert ot.CihazHatasi(999, "/x").ad == "bilinmeyen kod"


def test_yanitsiz_istek_zaman_asimi(kur):
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("istek_bekle", "/iz/info"), ("bekle", 3)]})
    makine, oturum = kur(makine, istek_sn=0.3)
    assert oturum.hazir_bekle(3)
    with pytest.raises(TimeoutError):
        oturum.istek("/iz/info", zaman_asimi=2)
    assert oturum.durum == "bagli"


# --- salt-okuma kapisi ---

@pytest.mark.parametrize("eylem, kaynak, veri", [
    ("POST", "/ro/values", [{"uid": 539, "value": 3}]),
    ("POST", "/ro/activeProgram", [{"program": 8211, "options": []}]),
    ("POST", "/ro/selectedProgram", [{"program": 8211}]),
    ("POST", "/ci/wifiSetting", None),
    ("POST", "/ci/registeredDevices", None),
    ("POST", "/ni/config", [{"interfaceID": 0}]),
    ("POST", "/ei/deviceReady", None),
    ("POST", "/ei/initialValues", None),
    ("GET", "/ni/info", None),
    ("GET", "/ni/config", None),
    ("GET", "/ci/wifiNetworks", None),
    ("GET", "/ci/registeredDevices", None),
    ("GET", "/ro/values", None),
    ("GET", "/ro/activeProgram", None),
    ("GET", "/ro/allMandatoryValues", [{"uid": 1}]),   # veri tasiyan GET
    ("NOTIFY", "/ro/values", [{"uid": 539, "value": 3}]),
    ("NOTIFY", "/ei/deviceReady", None),                # el sikisma disi
    ("RESPONSE", "/ci/services", [{}]),
    ("RESPONSE", "/ei/initialValues",                   # el sikisma disi
     [{"deviceType": "Application", "deviceName": "x", "deviceID": "y"}]),
    ("GET", "/ci/authentication", [{"nonce": "abc"}]),  # el sikisma disi
    ("PUT", "/ro/values", None),
    (None, None, None),
])
def test_salt_okuma_kapisi_reddeder(eylem, kaynak, veri):
    mesaj = {"sID": 1, "msgID": 2, "resource": kaynak, "version": 1,
             "action": eylem}
    if veri is not None:
        mesaj["data"] = veri
    with pytest.raises(ot.YazmaYasak):
        ot.salt_okuma_denetimi(mesaj)


def test_salt_okuma_kapisi_el_sikismada_bile_yazma_reddeder():
    ilk = {"sID": 7, "msgID": 9, "resource": "/ei/initialValues",
           "version": 2, "action": "POST"}
    for mesaj in (
            {"sID": 7, "msgID": 10, "resource": "/ro/values", "version": 1,
             "action": "POST", "data": [{"uid": 539, "value": 3}]},
            # initialValues cevabi baska msgID ile / fazladan alanla
            {"sID": 7, "msgID": 8, "resource": "/ei/initialValues",
             "version": 2, "action": "RESPONSE",
             "data": [{"deviceType": "Application", "deviceName": "a",
                       "deviceID": "b"}]},
            {"sID": 7, "msgID": 9, "resource": "/ei/initialValues",
             "version": 2, "action": "RESPONSE",
             "data": [{"deviceType": "Application", "deviceName": "a",
                       "deviceID": "b", "value": 1}]},
            {"sID": 7, "msgID": 11, "resource": "/ei/deviceReady",
             "version": 2, "action": "NOTIFY", "data": [{"x": 1}]},
            {"sID": 7, "msgID": 12, "resource": "/ci/authentication",
             "version": 3, "action": "GET", "data": [{"nonce": "a",
                                                       "x": 1}]}):
        with pytest.raises(ot.YazmaYasak):
            ot.salt_okuma_denetimi(mesaj, el_sikismada=True, ilk_mesaj=ilk)


def test_salt_okuma_kapisi_izinliler():
    ilk = {"sID": 7, "msgID": 9}
    ot.salt_okuma_denetimi(
        {"sID": 7, "msgID": 9, "resource": "/ei/initialValues", "version": 2,
         "action": "RESPONSE", "data": [{"deviceType": "Application",
                                         "deviceName": "a",
                                         "deviceID": "b"}]},
        el_sikismada=True, ilk_mesaj=ilk)
    ot.salt_okuma_denetimi({"resource": "/ei/deviceReady",
                            "action": "NOTIFY"}, el_sikismada=True)
    ot.salt_okuma_denetimi({"resource": "/ci/authentication",
                            "action": "GET", "data": [{"nonce": "n"}]},
                           el_sikismada=True)
    for kaynak in ot.OKUMA_IZINLI:
        ot.salt_okuma_denetimi({"resource": kaynak, "action": "GET"})


def test_yasak_istek_cihaza_hic_gitmez(kur):
    makine, oturum = kur()
    assert oturum.hazir_bekle(3)
    assert bekle_kosul(lambda: 0 in makine.bitenler)
    once = len(makine.mesajlar())
    for kaynak in ("/ro/values", "/ro/activeProgram", "/ro/selectedProgram",
                   "/ni/info", "/ci/wifiNetworks", "/ci/registeredDevices"):
        with pytest.raises(ot.YazmaYasak):
            oturum.istek(kaynak)
    # en alt kapi da (G/C'nin tek yazma yolu) dogrudan cagrilsa reddeder
    with pytest.raises(ot.YazmaYasak):
        oturum._yaz({"sID": hc_sahte.ILK_SID, "msgID": 1,
                     "resource": "/ro/values", "version": 1,
                     "action": "POST", "data": [{"uid": 539, "value": 3}]})
    oturum.istek("/iz/info")            # izinli okuma hala calisir
    time.sleep(0.1)
    sonra = makine.mesajlar()[once:]
    assert [(m["action"], m["resource"]) for m in sonra] == [
        ("GET", "/iz/info")]


def test_butun_oturumda_cihaza_hic_post_gitmez(kur):
    makine = hc_sahte.SahteMakine(
        servisler=[{"service": "ci", "version": 2},
                   {"service": "ei", "version": 2},
                   {"service": "iz", "version": 1},
                   {"service": "ni", "version": 1},
                   {"service": "ro", "version": 1}],
        senaryolar={0: [("bildir", "/ro/values", [{"uid": 552, "value": 3}]),
                        ("ham", json.dumps({
                            "sID": hc_sahte.ILK_SID, "msgID": 77,
                            "resource": "/ci/registeredDevices",
                            "version": 1, "action": "GET"})),
                        ("ping", b"p"), ("kopar",)]})
    makine, oturum = kur(makine)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi >= 2)
    oturum.istek("/ro/allMandatoryValues")
    ciftler = set(_ciftler(makine))
    assert ciftler <= IZINLI_CIFTLER
    assert not any(eylem == "POST" for eylem, _ in ciftler)
    # cihazdan gelen GET'e cevap verilmedi
    assert ("RESPONSE", "/ci/registeredDevices") not in ciftler


# --- JSON kusurlari ---

def _yanit_metni(istek, govde):
    return ('{"sID":%d,"msgID":%d,"resource":"%s","version":%d,'
            '"action":"RESPONSE","data":%s'
            % (istek["sID"], istek["msgID"], istek["resource"],
               istek["version"], govde))


def test_eksik_koseli_tarif_yaniti_onarilir(kur):
    # issue #108: data dizisi kapanmadan "}}" ile biten yanit
    makine = hc_sahte.SahteMakine(ham_cevaplar={
        "/ro/allDescriptionChanges": lambda istek: _yanit_metni(
            istek, '[{"uid":539,"parentUID":258,"available":true,'
                   '"access":"READ"},{"uid":524,"available":true,'
                   '"access":"NONE"}}')})
    makine, oturum = kur(makine)
    assert oturum.hazir_bekle(3)
    assert oturum.el_sikisma_hatalari() == []
    assert oturum.aciklama_degisiklikleri()[524]["access"] == "NONE"


def test_cozulemeyen_yanit_beklemeden_duser_degerler_yine_okunur(kur):
    makine = hc_sahte.SahteMakine(
        hata_kodlari={"/ro/allMandatoryValues": 400},
        ham_cevaplar={"/ro/allDescriptionChanges": lambda istek: _yanit_metni(
            istek, '[{"uid":1,,,]]')})
    makine, oturum = kur(makine, istek_sn=5.0)
    basla = time.monotonic()
    assert oturum.hazir_bekle(6)
    assert time.monotonic() - basla < 2.5        # 5 sn zaman asimi beklenmedi
    kaynaklar = [h["kaynak"] for h in oturum.el_sikisma_hatalari()]
    # biri bozuk diye oteki atlanmadi: ikisi de istendi, ikisi de kayitli
    assert kaynaklar == ["/ro/allMandatoryValues",
                         "/ro/allDescriptionChanges"]
    assert ("GET", "/ro/allDescriptionChanges") in _ciftler(makine)
    assert oturum.durum == "bagli"


def test_mesaj_coz_kusurlar():
    onarilan = ot.mesaj_coz(
        '{"sID":1,"msgID":2,"resource":"/ro/allDescriptionChanges",'
        '"version":1,"action":"RESPONSE","data":[{"uid":5,"access":"NONE"}}')
    assert onarilan["data"] == [{"uid": 5, "access": "NONE"}]
    with pytest.raises(ot.MesajBozuk) as bilgi:
        ot.mesaj_coz('{"sID":1,"msgID":42,"resource":"/x","data":[,,')
    assert bilgi.value.msg_id == 42
    with pytest.raises(ot.MesajBozuk) as bilgi:
        ot.mesaj_coz("[1,2]")
    assert bilgi.value.msg_id is None
    with pytest.raises(ot.MesajBozuk):
        ot.mesaj_coz('{"sID":1,"msgID":2,"resource":"/x","version":1,'
                     '"action":"DELETE"}')
    tek = ot.mesaj_coz('{"sID":"1","msgID":2,"resource":"/x","version":1,'
                       '"action":"NOTIFY","data":{"uid":1}}')
    assert tek["sID"] == 1 and tek["data"] == [{"uid": 1}]


# --- ping / pong, parcali, buyuk cerceve ---

def test_cihazin_pingine_pong_ve_parcali_mesaj(kur):
    parcali = json.dumps({"sID": hc_sahte.ILK_SID, "msgID": 900,
                          "resource": "/ro/values", "version": 1,
                          "action": "NOTIFY",
                          "data": [{"uid": 4096, "value": 4}]})
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("ping", b"hc-ping"), ("parcali", parcali)]})
    makine, oturum = kur(makine)
    assert bekle_kosul(lambda: oturum.degerler().get(4096) == 4)
    assert bekle_kosul(lambda: b"arada" in makine.pong_verileri)
    assert b"hc-ping" in makine.pong_verileri


def test_16_ve_64_bit_boylu_bildirimler(kur):
    cok = [{"uid": 10000 + i, "value": i} for i in range(400)]     # ~10 KB
    buyuk = [{"uid": 4099, "value": "x" * 70000}]                  # > 64 KiB
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("bildir", "/ro/values", cok), ("bildir", "/ro/values", buyuk)]})
    makine, oturum = kur(makine)
    assert bekle_kosul(lambda: oturum.degerler().get(4099) == "x" * 70000)
    assert oturum.degerler()[10399] == 399


def test_istemci_ping_atar_pong_gelince_baglanti_surer(kur):
    makine, oturum = kur(ping_araligi=0.1, pong_bekleme=0.3)
    assert oturum.hazir_bekle(3)
    assert bekle_kosul(lambda: makine.istemci_pingleri >= 3)
    assert oturum.durum == "bagli" and oturum.baglanti_sayisi == 1


def test_pong_gelmezse_yeniden_baglanir(kur):
    makine = hc_sahte.SahteMakine(pong_verme=True)
    makine, oturum = kur(makine, ping_araligi=0.1, pong_bekleme=0.2)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi >= 2, sure=5)
    assert makine.tcp_sayisi >= 2
    assert any("pong" in s for s in oturum.gunluk_satirlari)


# --- kopus / yeniden baglanma ---

def test_kopusta_bekleyen_duser_yeni_sid_ve_msgid_kullanilir(kur):
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("istek_bekle", "/iz/info"), ("kopar",)]})
    makine, oturum = kur(makine)
    assert oturum.hazir_bekle(3)
    with pytest.raises(ot.Kopuk):
        oturum.istek("/iz/info", zaman_asimi=3)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi == 2)
    ikinci = makine.mesajlar(1)
    assert ikinci[0]["action"] == "RESPONSE"
    assert ikinci[0]["sID"] == hc_sahte.ILK_SID + 1000
    assert ikinci[0]["msgID"] == hc_sahte.ILK_CIHAZ_MSG_ID + 1000
    assert ikinci[1]["msgID"] == hc_sahte.ILK_ED_MSG_ID + 1000
    assert all(m["sID"] == hc_sahte.ILK_SID + 1000 for m in ikinci)
    oturum.istek("/iz/info")            # yeni oturumda istek calisir
    assert makine.mesajlar(1)[-1]["sID"] == hc_sahte.ILK_SID + 1000


def test_kapatma_cercevesinde_yeniden_baglanir(kur):
    makine = hc_sahte.SahteMakine(senaryolar={0: [("kapat", 1001)]})
    makine, oturum = kur(makine)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi >= 2)


def test_cihaz_oturumu_yeniden_baslatirsa_yeniden_baglanir(kur):
    yeni_ilk = json.dumps({"sID": 5, "msgID": 6,
                           "resource": "/ei/initialValues", "version": 2,
                           "action": "POST", "data": [{"edMsgID": 9}]})
    makine = hc_sahte.SahteMakine(senaryolar={0: [("ham", yeni_ilk)]})
    makine, oturum = kur(makine)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi >= 2)
    # ikinci initialValues'a ESKI baglantida cevap verilmedi
    assert _ciftler(makine, 0).count(("RESPONSE", "/ei/initialValues")) == 1


def test_planli_yenileme(kur):
    makine, oturum = kur(azami_oturum_sn=0.3)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi >= 2, sure=5)


def test_yanlis_anahtar_kalici_hata_yeniden_denemez(kur):
    makine, oturum = kur(anahtar=hc_sahte.YANLIS_ANAHTAR)
    assert not oturum.hazir_bekle(3)
    assert oturum.durum == "anahtar_hatasi"
    time.sleep(0.4)                     # ilk_gecikme 0.05: denese gorulurdu
    assert makine.tcp_sayisi == 1
    assert oturum.deneme_sayisi == 1
    assert hc_sahte.YANLIS_ANAHTAR.hex() not in (oturum.son_hata or "")
    assert "YANLIS" not in repr(oturum)


def test_101_gelmezse_zaman_asimi_ve_durur(kur):
    makine = hc_sahte.SahteMakine(yukseltme_yok=True)
    makine, oturum = kur(makine, baglanti_sn=0.3, yeniden_baglan=False)
    assert not oturum.hazir_bekle(3)
    assert oturum.durum == "durdu"
    assert "Timeout" in oturum.son_hata


def test_ilk_mesaj_gelmezse_el_sikisma_hatasi(kur):
    makine = hc_sahte.SahteMakine(ilk_mesaj_yok=True)
    makine, oturum = kur(makine, baglanti_sn=0.3, yeniden_baglan=False)
    assert not oturum.hazir_bekle(3)
    assert "initialValues" in oturum.son_hata


def test_kapali_kapida_artan_beklemeyle_dener(kur):
    makine = hc_sahte.SahteMakine()
    makine.kapat()
    _, oturum = kur(makine, ilk_gecikme=0.05, azami_gecikme=0.1)
    assert bekle_kosul(lambda: oturum.deneme_sayisi >= 3, sure=3)
    assert oturum.durum in ("bekliyor", "baglaniyor")


def test_durdur_is_parcacigini_bitirir_istek_kopuk(kur):
    makine, oturum = kur()
    assert oturum.hazir_bekle(3)
    oturum.durdur(2)
    assert oturum.durum == "durdu"
    assert not oturum._is.is_alive()
    with pytest.raises(ot.Kopuk):
        oturum.istek("/iz/info")


def test_gecikme_dizisi():
    assert [ot.gecikme(i) for i in range(8)] == [5, 10, 20, 40, 80, 160,
                                                 300, 300]
    assert ot.gecikme(1000) == 300


def test_anahtar_oturum_reprinde_yok():
    oturum = ot.Oturum("127.0.0.1", hc_sahte.ANAHTAR)
    assert hc_sahte.ANAHTAR.hex() not in repr(oturum)
    with pytest.raises(ValueError):
        ot.Oturum("127.0.0.1", b"")


# --- el sikisma ayrintilari (gercek cihaz oncesi saglamlastirma) ---

def test_tum_degerler_zaman_asiminda_tarif_yine_istenir_gec_yanit_islenir(kur):
    # allMandatoryValues cevapsiz kalir; msgID'si ED+3 (services, iz/info,
    # deviceReady'den sonra). Gec gelen yanit yine onbellege girer.
    gec = json.dumps({"sID": hc_sahte.ILK_SID,
                      "msgID": hc_sahte.ILK_ED_MSG_ID + 3,
                      "resource": "/ro/allMandatoryValues", "version": 1,
                      "action": "RESPONSE",
                      "data": [{"uid": 552, "value": 6}]})
    makine = hc_sahte.SahteMakine(cevapsiz={"/ro/allMandatoryValues"},
                                  senaryolar={0: [("ham", gec)]})
    makine, oturum = kur(makine, istek_sn=0.3)
    assert oturum.hazir_bekle(3)
    hatalar = oturum.el_sikisma_hatalari()
    assert hatalar[0]["kaynak"] == "/ro/allMandatoryValues"
    assert "Timeout" in hatalar[0]["hata"]
    assert ("GET", "/ro/allDescriptionChanges") in _ciftler(makine, 0)
    assert oturum.durum == "bagli"
    assert bekle_kosul(lambda: oturum.degerler().get(552) == 6)


@pytest.mark.parametrize("ei_surum, yollanir", [(2, True), (1, False)])
def test_ei_servis_listesinde_yoksa_initialvalues_surumu(kur, ei_surum,
                                                         yollanir):
    makine = hc_sahte.SahteMakine(
        ei_surum=ei_surum,
        servisler=[{"service": "ci", "version": 3},
                   {"service": "iz", "version": 1},
                   {"service": "ro", "version": 1}])
    makine, oturum = kur(makine)
    assert oturum.hazir_bekle(3)
    hazir = [m for m in makine.mesajlar(0)
             if m["resource"] == "/ei/deviceReady"]
    assert bool(hazir) is yollanir
    if yollanir:
        assert hazir[0]["version"] == 2 and hazir[0]["action"] == "NOTIFY"


def test_gonderilenler_cihaza_gidenle_ayni(kur):
    makine, oturum = kur()
    assert oturum.hazir_bekle(3)
    oturum.istek("/iz/info")
    assert bekle_kosul(lambda: len(makine.mesajlar(0)) == 7)
    assert oturum.gonderilenler() == _ciftler(makine, 0)
