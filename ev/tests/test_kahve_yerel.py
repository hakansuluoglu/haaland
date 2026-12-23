"""ev/suruculer/kahve_yerel.py + ev/homeconnect_yerel/kahve.py — kahve
makinesi surucusu, sahte kahve makinesiyle (127.0.0.1). Evdeki makineye
baglanilmaz.
"""
import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

from ev import onarim, saglik, sunucu, surucu
from ev.homeconnect_yerel import kahve as kahve_
from ev.homeconnect_yerel import oturum as ot
from ev.homeconnect_yerel import profil
from ev.suruculer import kahve_yerel
from ev.tests import hc_sahte
from ev.tests.hc_sahte import (AMERICANO, CAPPUCCINO, ESPRESSO, bekle_kosul)

SERT, ML, COKLU, ORAN, AROMA = 5121, 5122, 5125, 5123, 5136
HIZLI = dict(baglanti_sn=1.0, istek_sn=1.0, ping_araligi=30.0,
             pong_bekleme=30.0, ilk_gecikme=0.05, azami_gecikme=0.2,
             azami_oturum_sn=0, izin_bekleme=0.1, gunluk=lambda s: None)


@pytest.fixture(scope="module")
def zip_yolu(tmp_path_factory):
    return hc_sahte.profil_zip(tmp_path_factory.mktemp("p") / "kahve.zip")


@pytest.fixture(scope="module")
def aciklama(zip_yolu):
    return profil.oku(str(zip_yolu)).aciklama


@pytest.fixture
def kur(zip_yolu, monkeypatch):
    monkeypatch.setattr(kahve_yerel.KahveYerelSurucu, "oturum_ayarlari",
                        HIZLI)
    acik = []

    def kur_(evde=True, makine=None, **makine_ayari):
        makine = makine or hc_sahte.SahteKahveMakinesi(**makine_ayari)
        cihaz = {"ad": "Kahve makinesi", "oda": "mutfak", "tur": "kahve",
                 "surucu": "homeconnect_yerel", "adres": "127.0.0.1",
                 "port": makine.port, "mac": "aa:bb:cc:00:11:22",
                 "profil": str(zip_yolu)}
        s = kahve_yerel.KahveYerelSurucu(cihaz, {})
        if evde is not None:
            s._ev_agi_bagla(lambda: evde)
        acik.append((makine, s))
        return makine, s
    yield kur_
    for makine, s in acik:
        if s._oturum is not None:
            s._oturum.durdur(2)
        makine.kapat()


def _hazir_bekle(s):
    return bekle_kosul(lambda: s.durum()["hazir"], sure=5)


# --- kurulum ---

def test_kurulum_dosya_okumaz_aga_cikmaz(tmp_path):
    s = kahve_yerel.KahveYerelSurucu(
        {"surucu": "homeconnect_yerel", "profil": str(tmp_path / "yok.zip")},
        {})
    assert s._oturum is None and s._profil is None
    with pytest.raises(ot.KahveHatasi, match="adresi kayıtlı değil"):
        s.durum()
    s.cihaz["adres"] = "127.0.0.1"
    with pytest.raises(kahve_yerel.KahveYapilandirmaHatasi,
                       match="profil dosyası okunamadı") as hata:
        s.saglik()
    assert "yok.zip" in str(hata.value) and hata.value.soylenir


def test_kayitli_surucu_ve_eylem_listesi():
    surucu._suruculer_yukle()
    assert surucu.SURUCULER["homeconnect_yerel"] is \
        kahve_yerel.KahveYerelSurucu
    s = kahve_yerel.KahveYerelSurucu({"surucu": "homeconnect_yerel"}, {})
    adlar = {e["ad"] for e in surucu.eylem_listesi(s)}
    assert {"ac", "kapat", "durum", "icecek", "favori",
            "kahve_yap"} <= adlar
    # menu bir eylem degil (GET /menu/<kimlik> okur)
    assert "menu" not in adlar
    assert not any(a.startswith("_") for a in adlar)
    for ad in ("menu", "_ev_agi_bagla", "_baslat", "_oturum_al"):
        with pytest.raises(KeyError):
            s.eylem(ad)
    assert s.YALNIZ_EV_AGINDAN == ("icecek", "favori")


def test_profil_yolu_varsayilan_ve_goreli(tmp_path):
    assert kahve_yerel.profil_yolu({}) == \
        kahve_yerel.EV_KOK / "kahve_profil.zip"
    assert kahve_yerel.profil_yolu({"profil": "x/p.zip"}) == \
        kahve_yerel.EV_KOK / "x" / "p.zip"
    assert kahve_yerel.profil_yolu({"profil": str(tmp_path / "p.zip")}) == \
        tmp_path / "p.zip"


# --- ev agi kapisi ---

@pytest.mark.parametrize("evde", [None, False])
def test_ev_agi_dogrulanmadan_baglanmaz(kur, evde):
    makine, s = kur(evde=evde)
    if evde is None:
        # ev agi verilmedi (ev.arac.onar): saglik yalniz kapiyi yoklar,
        # anahtarli oturum acmaz — onarim ARIZA demesin
        s.saglik()
    else:
        with pytest.raises(ot.KahveHatasi, match="Ev ağı doğrulanmadı"):
            s.saglik()
    with pytest.raises(ot.KahveHatasi, match="Ev ağı doğrulanmadı"):
        s.ac()
    assert s.durum()["baglanti"] == "izin_yok"
    time.sleep(0.3)
    assert makine.tls_sayisi == 0
    assert makine.tcp_sayisi == (1 if evde is None else 0)


def test_ev_agisiz_saglik_kapi_kapaliysa_hata(kur):
    makine, s = kur(evde=None)
    s.cihaz["port"] = 1        # kimse dinlemiyor
    with pytest.raises(OSError):
        s.saglik()
    assert makine.tcp_sayisi == 0


def test_ev_agi_sonradan_dogrulaninca_beklemeden_baglanir(kur,
                                                         monkeypatch):
    evde = [False]
    makine, s = kur(evde=None)
    # oturum izni 30 sn'de bir sorar; eylem/saglik beklemeyi kisar
    monkeypatch.setattr(kahve_yerel.KahveYerelSurucu, "oturum_ayarlari",
                        dict(HIZLI, izin_bekleme=30.0))
    s._ev_agi_bagla(lambda: evde[0])
    with pytest.raises(ot.KahveHatasi):
        s.saglik()
    assert makine.tcp_sayisi == 0
    evde[0] = True
    basla = time.monotonic()
    s.saglik()
    assert time.monotonic() - basla < 3
    assert makine.tcp_sayisi == 1


# --- durum / saglik ---

def test_saglik_ve_durum_onbellekten(kur):
    makine, s = kur(ek_degerler={4611: 1, 540: 0, 4612: 0})
    s.saglik()
    gelen = len(makine.mesajlar())
    d = s.durum()
    assert len(makine.mesajlar()) == gelen          # cihaza istek yok
    assert d["acik"] is False and d["guc"] == "bekleme modu"
    assert d["calisma"] == "bekleme modunda" and d["hazir"] is False
    assert d["uyarilar"] == ["Su tankı boş"]
    assert d["sayaclar"]["kahve"] == 1200
    assert d["bakima_kalan"]["kirec_cozme"] == 500
    assert d["secili"] == "Favori 1 (Sabah)"
    assert d["uzaktan_baslatma"] is True and d["elle_kullaniliyor"] is False
    assert [f["no"] for f in d["favoriler"]] == [1, 2, 3]
    # ayarlar icecek isteginin dilinde: oldugu gibi geri yollanabilir
    assert d["favoriler"][0] == {
        "no": 1, "ad": "Sabah", "icecek": "Americano",
        "program": "Americano",
        "ayarlar": {"sertlik": "Strong", "ml": 160, "fincan": 1}}
    assert d["favoriler"][1]["program"] == "Cappuccino"
    assert d["favoriler"][1]["ayarlar"]["sut_orani"] == 70
    assert d["favoriler"][2]["icecek"] == "Dead eye"
    # su tanki bos: tek durum adi uyari (bekleme modu olsa da)
    assert (d["hal"], d["hal_metni"], d["baslatma_engeli"]) == (
        "uyari", "Su bitti", "Su haznesi boş")
    assert d["baglanti"] == "bagli" and d["guncel"] is True
    assert d["tazelik_sn"] is not None
    # durum sozlugu JSON'a cevrilebilir (sunucu yaniti)
    json.dumps(d)


class SessizMakine:
    """TCP baglantisini kabul eder (cekirdek kuyrugunda), hic cevap vermez:
    el sikisma hic bitmez."""

    def __init__(self):
        self._sok = socket.socket()
        self._sok.bind(("127.0.0.1", 0))
        self._sok.listen(8)
        self.port = self._sok.getsockname()[1]

    def kapat(self):
        self._sok.close()


def test_durum_ilk_cagrida_beklemez(kur, monkeypatch):
    """Ilk durum() oturumu baslatir ama makineyi BEKLEMEZ. Makine hic cevap
    vermez ve butun bekleme sureleri 60 sn: bekleyen bir durum() 20 sn'lik
    sinira takilir. Duvar saatine (yuke) bagli kisa sinir yok; el sikisma
    hic bitmedigi icin "guncel degil" de kesin."""
    monkeypatch.setattr(kahve_yerel.KahveYerelSurucu, "oturum_ayarlari",
                        dict(HIZLI, baglanti_sn=60.0, istek_sn=60.0))
    monkeypatch.setattr(kahve_yerel, "HAZIR_BEKLE_SN", 60.0)
    monkeypatch.setattr(kahve_yerel, "EYLEM_BEKLE_SN", 60.0)
    makine = SessizMakine()
    _, s = kur(makine=makine)
    sonuc = {}
    is_ = threading.Thread(target=lambda: sonuc.update(d=s.durum()),
                           daemon=True)
    is_.start()
    is_.join(20)
    try:
        assert not is_.is_alive(), "durum() makineyi bekledi"
        d = sonuc["d"]
        assert d["acik"] is False and d["guncel"] is False
        assert d["baglanti"] in ("kapali", "baglaniyor", "el_sikisma")
    finally:
        makine.kapat()      # bekleyen el sikisma sifirlansin, oturum dursun


def test_adres_degisince_yeni_adrese_baglanir(kur):
    # onarim.py kaydin adresini yerinde degistirip saglik() cagirir
    makine, s = kur()
    s.saglik()
    ilk = s._oturum
    s.cihaz["adres"] = "localhost"
    s.saglik()
    assert s._oturum is not ilk and s._oturum_adresi == "localhost"
    assert bekle_kosul(lambda: ilk.durum == "durdu")
    assert makine.tcp_sayisi >= 2


# --- eylemler ---

def test_ac_durulama_sonra_icecek(kur):
    makine, s = kur(durulama_sn=0.5, tam_takim=True)
    assert s.ac() == "açılıyor"
    # durulama surerken icecek baslamaz (yerel on denetim)
    assert bekle_kosul(lambda: s.durum()["asama"] == "durulama")
    with pytest.raises(ot.MakineHazirDegil, match="çalışıyor"):
        s.icecek("espresso")
    assert _hazir_bekle(s)
    sonuc = s.icecek({"program": "Espresso", "sertlik": "Strong",
                      "ml": 40})
    assert sonuc == "Espresso hazırlanıyor"
    assert makine.icecekler == [(ESPRESSO, {SERT: 60, ML: 40, COKLU: False,
                                            AROMA: 20})]
    assert bekle_kosul(lambda: s.durum()["icecek"] == "Espresso")
    assert bekle_kosul(lambda: s.durum()["hazir"], sure=5)


@pytest.mark.parametrize("deger, beklenen", [
    ('{"program": "Cappuccino", "sertlik": "güçlü", "ml": 180, '
     '"fincan": 2, "sut_orani": 70}',
     (CAPPUCCINO, {SERT: 60, ML: 180, COKLU: True, ORAN: 70})),
    ("kapuçino", (CAPPUCCINO, {SERT: 60, ML: 180, COKLU: False, ORAN: 70})),
    ({"program": "americano", "sertlik": "hafif", "ml": "120 ml"},
     (AMERICANO, {SERT: 20, ML: 120, COKLU: False})),
])
def test_icecek_girdi_bicimleri(kur, deger, beklenen):
    # tam_takim: makine eksik secenekli baslatmayi 400 ile reddeder;
    # surucu verilmeyenleri profil varsayilaniyla tamamlar
    makine, s = kur(acik=True, tam_takim=True)
    s.icecek(deger)
    assert makine.icecekler == [beklenen]
    giden = [m["data"][0] for m in makine.mesajlar()
             if m["action"] == "POST" and m["resource"] == "/ro/activeProgram"]
    assert [{o["uid"]: o["value"] for o in g["options"]} for g in giden] \
        == [beklenen[1]]


@pytest.mark.parametrize("secili", [ESPRESSO, 32828])     # 32828: Favori 1
def test_canli_yazilamaz_secenek_tamamlanmaz(kur, secili):
    """Canli tarif AromaSelect'i salt-okunur, MultipleBeverages'i
    kullanilamaz gosteriyorsa: hedef seciliyse varsayilanla doldurulmaz;
    baska icecek seciliyse (tarif onu anlatir) yok sayilir. Kullanicinin
    verdigi aynen gider (baslatmada canli tarif kapida denetlenmez)."""
    makine = hc_sahte.SahteKahveMakinesi(acik=True, secili=secili)
    asil = makine._secenek_tarifi

    def kisitli():
        sonuc = asil()
        for oge in sonuc:
            if oge["uid"] == AROMA:
                oge["access"] = "READ"
            elif oge["uid"] == COKLU:
                oge["available"] = False
        return sonuc
    makine._secenek_tarifi = kisitli
    makine, s = kur(makine=makine)
    s.icecek("espresso")
    if secili == ESPRESSO:      # canli tarif hedefi anlatiyor: uyulur
        tam = {SERT: 60, ML: 40}
    else:                       # baska icecegi anlatiyor: yok sayilir
        tam = {SERT: 60, ML: 40, COKLU: False, AROMA: 20}
    assert _baslatmalar(makine) == [tam]
    assert bekle_kosul(lambda: s.durum()["icecek"] == "Espresso")
    assert bekle_kosul(lambda: s.durum()["hazir"], sure=5)
    # sahte makine baslatilan icecegi secili yapar: artik canli tarif
    # Espresso'yu anlatiyor -> salt-okunur AromaSelect doldurulmaz; elle
    # verilen MultipleBeverages ("kullanilamaz" olsa da) aynen gider
    assert s.durum()["secili"] == "Espresso"
    s.icecek({"program": "espresso", "fincan": 2})
    assert _baslatmalar(makine)[-1] == {SERT: 60, ML: 40, COKLU: True}


def _baslatmalar(makine):
    return [{o["uid"]: o["value"] for o in m["data"][0]["options"]}
            for m in makine.mesajlar()
            if m["action"] == "POST" and m["resource"] == "/ro/activeProgram"]


def test_once_yaz_kaydinda_tamamlanmaz(kur):
    makine, s = kur(acik=True, secili=ESPRESSO)
    s.cihaz["baslatma"] = "once_yaz"
    s.icecek({"program": "espresso", "ml": 45})
    postlar = [(m["resource"], m["data"]) for m in makine.mesajlar()
               if m["action"] == "POST"]
    assert postlar == [("/ro/values", [{"uid": ML, "value": 45}]),
                       ("/ro/activeProgram",
                        [{"program": ESPRESSO, "options": []}])]


def test_tam_secenekler_profil_varsayilani(zip_yolu):
    from ev.homeconnect_yerel.yazma import YazmaIzni
    izin = YazmaIzni(profil.oku(str(zip_yolu)).aciklama)
    verilen = [{"uid": ML, "value": 45}]
    assert kahve_.tam_secenekler(izin, ESPRESSO, verilen) == [
        {"uid": SERT, "value": 60}, {"uid": ML, "value": 45},
        {"uid": COKLU, "value": False}, {"uid": AROMA, "value": 20}]
    # EspressoDoppio: profil varsayilani BeanAmount 100 sayimda yok ->
    # yollanmaz (makineye gecersiz deger gitmez)
    doppio = kahve_.tam_secenekler(izin, 8219, [])
    assert SERT not in {o["uid"] for o in doppio}
    assert {o["uid"] for o in doppio} == {ML, COKLU, AROMA}
    # bilinmeyen program: hic secenek
    assert kahve_.tam_secenekler(izin, 1, verilen) == []
    # canli tarif yalniz hedef seciliyken sayilir
    canli = {AROMA: {"access": "READ"}, COKLU: {"available": False},
             SERT: {"access": "READWRITE"}}
    uidler = lambda **k: [o["uid"] for o in kahve_.tam_secenekler(  # noqa
        izin, ESPRESSO, verilen, canli, **k)]
    assert uidler(secili=ESPRESSO) == [SERT, ML]
    assert uidler(secili=32828) == [SERT, ML, COKLU, AROMA]
    assert uidler() == [SERT, ML, COKLU, AROMA]
    # kullanicinin verdigi canli tarif ne derse desin kalir
    assert [o["uid"] for o in kahve_.tam_secenekler(
        izin, ESPRESSO, [{"uid": AROMA, "value": 30}], canli,
        ESPRESSO)] == [SERT, ML, AROMA]


@pytest.mark.parametrize("deger, metin", [
    ({"program": "espresso", "ml": 30}, "Espresso için miktar 35–50"),
    ({"program": "espresso", "ml": 42}, "5'er artar"),
    ({"program": "espresso", "sertlik": "orta-sert"},
     "Sertlik şunlardan biri"),
    ({"program": "espresso", "sut_orani": 70}, "süt oranı ayarlanamıyor"),
    ({"program": "kapuçino", "sut_orani": 30}, "%60, %65, %70, %75, %80"),
    ({"program": "espresso", "fincan": 3}, "1 ya da 2"),
    ({"program": "çay"}, "bilmiyorum"),
    ({"program": "Espresso", "seker": 2}, "Bilinmeyen ayar"),
    ("{bozuk", "okunamadı"),
    ({"program": "Favorite.001"}, "bilmiyorum"),
    ({"program": "CleaningModes.Clean"}, "bilmiyorum"),
])
def test_icecek_gecersiz_girdi_baglanmadan_turkce(kur, deger, metin):
    makine, s = kur(acik=True)
    with pytest.raises(ot.KahveHatasi, match=metin) as hata:
        s.icecek(deger)
    assert hata.value.soylenir
    assert makine.tcp_sayisi == 0


def test_favori_temel_program_ve_ayarlariyla(kur):
    makine, s = kur(acik=True)
    assert s.favori(1) == "Americano hazırlanıyor"
    assert makine.icecekler[0] == (AMERICANO, {SERT: 60, ML: 160,
                                               COKLU: False})
    gelen = [m["data"] for m in makine.mesajlar()
             if m["action"] == "POST"]
    # favori programi (32828) hic gonderilmez; temel program gider
    assert gelen[0] == [{"program": AMERICANO, "options": [
        {"uid": SERT, "value": 60}, {"uid": ML, "value": 160},
        {"uid": COKLU, "value": False}]}]


@pytest.mark.parametrize("no, metin", [
    (4, "4 numaralı favori boş"), (16, "1 ile 15"), ("x", "1 ile 15")])
def test_favori_bos_ya_da_gecersiz(kur, no, metin):
    makine, s = kur(acik=True)
    with pytest.raises(ot.KahveHatasi, match=metin):
        s.favori(no)
    assert not [m for m in makine.mesajlar() if m["action"] == "POST"]


def test_kapat_icecek_surerken_reddeder_sonra_kapatir(kur):
    makine, s = kur(acik=True, adim_sn=0.3)
    s.icecek("espresso")
    assert bekle_kosul(lambda: s.durum()["calisma"] == "çalışıyor")
    with pytest.raises(ot.MakineHazirDegil, match="bitince kapat"):
        s.kapat()
    assert bekle_kosul(lambda: s.durum()["hazir"], sure=5)
    assert s.kapat() == "bekleme moduna geçti"
    assert bekle_kosul(lambda: s.durum()["acik"] is False)


def test_makine_reddederse_turkce_ve_soylenir(kur):
    makine, s = kur(acik=True, hata_kodlari={"/ro/activeProgram": 538})
    with pytest.raises(ot.UzaktanKapali) as hata:
        s.icecek("espresso")
    assert hata.value.soylenir and "Uzaktan" in str(hata.value)


def test_kayittaki_baslatma_yontemi(kur):
    makine, s = kur(acik=True, secili=ESPRESSO)
    s.cihaz["baslatma"] = "once_yaz"
    s.icecek({"program": "espresso", "ml": 45})
    assert [m["resource"] for m in makine.mesajlar()
            if m["action"] == "POST"] == ["/ro/values", "/ro/activeProgram"]
    s.cihaz["baslatma"] = "uydurma"
    assert bekle_kosul(lambda: s.durum()["hazir"], sure=5)
    with pytest.raises(kahve_yerel.KahveYapilandirmaHatasi):
        s.icecek("espresso")


# --- ad cozme ---

@pytest.mark.parametrize("metin, kisa", [
    ("kapuçino", "Cappuccino"), ("KAPUÇİNO", "Cappuccino"),
    ("Cappuccino", "Cappuccino"), ("kahve", "Coffee"), ("Coffee", "Coffee"),
    ("XL kahve", "XLCoffee"), ("xlcoffee", "XLCoffee"),
    ("duble espresso", "EspressoDoppio"), ("EspressoDoppio",
                                           "EspressoDoppio"),
    ("Doppio", "Doppio"), ("Cortado", "Cortado"),
    ("cafe cortado", "CafeCortado"), ("Dead Eye", "DeadEye"),
    ("sıcak su", "HotWater"), ("latte", "CaffeLatte"),
    ("latte macchiato", "LatteMacchiato"), ("ristretto", "Ristretto"),
    ("espresso macchiato", "EspressoMacchiato"),
    ("ConsumerProducts.CoffeeMaker.Program.Beverage.Espresso", "Espresso"),
])
def test_icecek_adi_birebir(aciklama, metin, kisa):
    uid = kahve_.icecek_coz(aciklama, metin)
    assert aciklama.ad(uid).rsplit(".", 1)[-1] == kisa


@pytest.mark.parametrize("metin", ["dop", "esp", "corta", "", "Clean",
                                   "Favorite.001", "Descaling"])
def test_icecek_adi_parca_eslesmez(aciklama, metin):
    with pytest.raises(ot.KahveHatasi):
        kahve_.icecek_coz(aciklama, metin)


def test_13_temel_icecegin_turkce_adlari_cozulur(aciklama):
    for kisa, adlar in kahve_.TAKMA_ADLAR.items():
        for ad in adlar + (kahve_.ICECEK_TR[kisa],):
            uid = kahve_.icecek_coz(aciklama, ad)
            assert aciklama.ad(uid).endswith(".Beverage." + kisa), ad
    assert len(kahve_.TAKMA_ADLAR) == 13


def test_bildirim_satirlari(aciklama):
    satirlar = kahve_.bildirim_satirlari(aciklama, {
        "resource": "/ro/values", "data": [
            {"uid": 539, "value": 2}, {"uid": 552, "value": 3},
            {"uid": 4096, "value": 11}, {"uid": 542, "value": 50},
            {"uid": 256, "value": ESPRESSO}, {"uid": 4611, "value": 1},
            {"uid": 4611, "value": 0}, {"uid": 99999, "value": 1}]})
    assert satirlar == ["Güç: açık", "Durum: çalışıyor", "Aşama: durulama",
                        "İlerleme: %50", "İçecek: Espresso",
                        "Uyarı: Su tankı boş"]


# --- sunucu / komut ---

def _post(taban, yol, govde=b""):
    istek = urllib.request.Request(taban + yol, data=govde, method="POST")
    try:
        with urllib.request.urlopen(istek) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as h:
        return h.code, json.loads(h.read().decode("utf-8"))


@pytest.fixture
def servis(zip_yolu):
    cihazlar = {"kahve": {"ad": "Kahve makinesi", "takma_adlar": [],
                          "oda": "mutfak", "tur": "kahve",
                          "surucu": "homeconnect_yerel", "adres": "127.0.0.1",
                          "port": 1, "profil": str(zip_yolu)}}
    suruculer = surucu.olustur(cihazlar, {})
    takip = saglik.SaglikTakibi(suruculer, cihazlar)
    sunucu.kur(cihazlar, {}, suruculer, {}, takip)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield "http://127.0.0.1:%d" % s.server_address[1], suruculer
    s.shutdown()
    oturum = suruculer["kahve"]._oturum
    if oturum is not None:
        oturum.durdur(1)


def test_eylem_icecek_json_metni_kabul_edilir(servis, monkeypatch):
    taban, suruculer = servis
    # ev agindaki bir telefondan (yalniz-evden kapisi gecilsin)
    monkeypatch.setattr(sunucu.Istek, "_uclar",
                        lambda self: ("192.168.1.25", "192.168.1.74"))
    # sozluk deger 400 (sunucu yalniz metin/sayi tasir); JSON metni gecer
    kod, _ = _post(taban, "/eylem/kahve/icecek",
                   json.dumps({"deger": {"program": "x"}}).encode())
    assert kod == 400
    kod, govde = _post(taban, "/eylem/kahve/icecek", json.dumps(
        {"deger": json.dumps({"program": "espresso", "ml": 30})}).encode())
    assert kod == 502 and "35–50" in govde["hata"]


# --- adres onarimi ---

class _Ag:
    def __init__(self, acik):
        self.acik = acik

    def kapi_acik(self, adres, kapi):
        return (adres, kapi) in self.acik


def test_onarim_stratejisi_yalniz_mac_ve_443():
    strateji = onarim.STRATEJILER["homeconnect_yerel"]
    assert strateji.ALAN is None            # kimlik: yalniz MAC
    cihaz = {"adres": "192.168.1.54", "mac": "aa:bb:cc:dd:ee:ff"}
    assert strateji.yokla(cihaz, "192.168.1.74",
                          _Ag({("192.168.1.74", 443)})) == (True, None)
    assert strateji.yokla(cihaz, "192.168.1.21",
                          _Ag({("192.168.1.74", 443)})) == (False, None)
    assert strateji.yokla(dict(cihaz, port=8443), "192.168.1.74",
                          _Ag({("192.168.1.74", 8443)})) == (True, None)


def test_sunucu_ev_agini_surucuye_baglar():
    from ev import evagi

    class EvAgi:
        evde = True

        def denetle(self):
            return evagi.Durum("evde", self.evde, "")
    ev_agi = EvAgi()
    s = kahve_yerel.KahveYerelSurucu({"surucu": "homeconnect_yerel"}, {})
    baska = object()                    # kancasi olmayan surucu: dokunulmaz
    sunucu.ev_agi_bagla({"kahve": s, "lamba": baska}, ev_agi)
    assert s._baglanma_izni() is True
    ev_agi.evde = None                  # emin degil: baglanilmaz
    assert s._baglanma_izni() is False
