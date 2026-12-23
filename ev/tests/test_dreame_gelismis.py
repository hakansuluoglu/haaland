"""Dreame surucusunun gelismis yuzu (L20 Ultra r2394a): zengin durum,
ayarlar, istasyon isleri, oda temizligi, panel karti — sahte bulut, gercek
ag YOK. Sahte cihazin degerleri gercek dokumden (dreame_sahte.l20_*)."""
import json
import time

import pytest

from ev import kayit, panel_bilgi, surucu
from ev.suruculer import dreame, dreame_ozellik, dreamehome, miio
from ev.tests import dreame_sahte as sahte
from ev.tests.dreame_sahte import ERISIM, MODEL, MODEL_L20, YENILEME

CIHAZ = {"ad": "Süpürge", "oda": "mutfak", "tur": "supurge",
         "surucu": "dreame", "baglanti": "dreamehome", "model": MODEL_L20,
         "takma_adlar": []}
ODALAR = {"Mutfak": 3, "Salon": 1, "Yatak odası": 2}


@pytest.fixture(autouse=True)
def yalitim(monkeypatch, tmp_path):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr(dreamehome, "_acici", patla)
    gercek = kayit.GIZLI_DOSYA
    gercek_hali = (gercek.stat().st_mtime_ns if gercek.exists() else None)
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", tmp_path / "gizli.json")
    yield
    assert (gercek.stat().st_mtime_ns if gercek.exists() else None) \
        == gercek_hali, "test gercek ev/gizli.json'a dokundu"


@pytest.fixture
def bulut(monkeypatch):
    b = sahte.l20_bulutu(sahte.SahteBulut())
    monkeypatch.setattr(dreamehome, "http_istek", b)
    return b


@pytest.fixture
def gizli():
    icerik = {"dreame_oturum": {
        "erisim": ERISIM, "yenileme": YENILEME,
        "bitis": int(time.time() + 7200), "kullanici_no": "U1",
        "bolge": "eu", "ulke": "TR", "dil": "tr", "kiraci": "000000",
        "an": 1}}
    kayit.GIZLI_DOSYA.write_text(json.dumps(icerik), encoding="utf-8")
    return icerik


def _surucu(gizli, **ek):
    return dreame.DreameSupurge(dict(CIHAZ, **ek), gizli)


def _okunanlar(bulut):
    """Her get_properties isteginde sorulan (siid, piid) listeleri."""
    return [[(p["siid"], p["piid"]) for p in k["params"]]
            for k in bulut.komutlar() if k["method"] == "get_properties"]


def _yazma_ve_eylem_yok(bulut):
    return not bulut.yazilanlar and not bulut.eylemler()


# --- tablo: surucu yalniz dokumde VAR olan kimliklere dokunur ---

def test_gelismis_yalniz_dokumu_olan_modelde():
    assert dreame.GELISMIS_MODELLER == ("dreame.vacuum.r2394a",)
    # ayni urun ailesinin diger modelleri Tasshack satirindan CIKARIM:
    # dokumleri yok, gelismis eylem sunulmaz
    assert "dreame.vacuum.r2394j" in dreame.MODELLER
    assert "dreame.vacuum.r2394j" not in dreame.GELISMIS_MODELLER


def test_kullanilan_her_ozellik_dokumde_var():
    for model in dreame.GELISMIS_MODELLER:
        dokum = dreame_ozellik.DOKUMDE_VAR[model]
        for ad in dreame.KULLANILAN_OZELLIKLER:
            assert dreame._KIMLIK[ad] in dokum["ozellikler"], ad
        for anahtar in dreame.KULLANILAN_AYARLAR:
            assert anahtar in dokum["ayarlar"], anahtar


def test_dokum_tablosu_tutarli():
    dokum = dreame_ozellik.DOKUMDE_VAR["dreame.vacuum.r2394a"]
    assert len(dokum["ozellikler"]) == 114
    # dokumde "yok" cikanlar surucude hic gecmez (2.4, 4.8, 28.5 ...)
    for yok in ((2, 4), (3, 4), (4, 8), (28, 5), (28, 8), (17, 1)):
        assert yok not in dokum["ozellikler"]
    assert not any(siid in dreame_ozellik.YASAK_SERVISLER
                   for siid, _ in dokum["ozellikler"])


def test_diger_modelde_gelismis_eylem_hic_sunulmaz(bulut, gizli):
    bulut.kayitlar = {"eu": [dict(sahte.SUPURGE)]}
    bulut.ozellikler = {(2, 1): 6, (2, 2): 0, (3, 1): 87}
    s = _surucu(gizli, model=MODEL, odalar=ODALAR)
    adlar = [e["ad"] for e in surucu.eylem_listesi(s)]
    assert adlar == ["devam", "duraklat", "durdur", "durum", "ozet",
                     "sarja_gonder", "supur"]
    for ad in dreame._GELISMIS_EYLEMLER:
        with pytest.raises(KeyError):
            s.eylem(ad, 1)
    assert bulut.istekler == []
    # `devam` her modelde var ("devam ettir" sozu bosa dusmesin): dokumu
    # olmayan modelde hal OKUNMAZ, `supur` ile ayni eylem (2.1) yollanir
    s.eylem("devam")
    assert bulut.eylemler() == [((2, 1), [])] and not bulut.yazilanlar
    assert _okunanlar(bulut) == []
    bulut.istekler.clear()
    # temel durum degismedi; ozet onunla da calisir
    assert s.durum() == {"acik": False, "durum": "şarj oluyor", "pil": 87,
                         "hata": None}
    assert s.ozet() == "şarj oluyor, pil yüzde 87"
    assert _okunanlar(bulut) == [[(2, 1), (2, 2), (3, 1)]] * 2


def test_yerel_supurgede_gelismis_eylem_yok():
    s = dreame.DreameSupurge(
        {"ad": "S", "tur": "supurge", "surucu": "dreame", "adres": "10.0.0.9",
         "token_adi": "t", "model": "dreame.vacuum.r2228o"},
        {"t": "00" * 16})
    assert "emis" not in [e["ad"] for e in surucu.eylem_listesi(s)]


def test_eylem_listesi_l20(bulut, gizli):
    adlar = [e["ad"] for e in surucu.eylem_listesi(_surucu(gizli))]
    assert adlar == sorted([
        "duraklat", "durdur", "durum", "ozet", "sarja_gonder", "supur",
        "ayrinti", "bul", "cleangenius", "devam", "emis", "kip", "kurut",
        "kurutmayi_durdur", "nem", "paspas_yika", "rahatsiz_etme", "ses",
        "toz_bosalt", "iptal", "cocuk_kilidi", "halida_emis_artir"])
    # oda listesi kayitta yoksa oda_temizle hic sunulmaz
    with pytest.raises(KeyError):
        _surucu(gizli).eylem("oda_temizle", "Mutfak")
    liste = surucu.eylem_listesi(_surucu(gizli, odalar=ODALAR))
    assert "oda_temizle" in [e["ad"] for e in liste]
    deger_isteyen = {e["ad"] for e in liste if e["deger"]}
    assert deger_isteyen == {"emis", "nem", "kip", "cleangenius", "ses",
                             "rahatsiz_etme", "oda_temizle", "cocuk_kilidi",
                             "halida_emis_artir"}
    assert all(e["not"] for e in liste if e["ad"] != "durum")
    assert bulut.istekler == []


# --- durum ---

def test_durum_gercek_dokum_degerleriyle(bulut, gizli):
    s = _surucu(gizli)
    once = int(time.time())
    d = s.durum()
    assert once <= d.pop("hal_beri") <= time.time()
    assert d == {
        "acik": False, "durum": "şarjı doldu", "pil": 100, "hata": None,
        "kip": "süpür ve sil", "emis": "güçlü", "nem": 29, "ses": 90,
        "cleangenius": "derin temizlik", "istasyon": None,
        "alan_m2": None, "sure_dk": None, "ilerleme": None,
        "uyari": "temiz su az; ana fırça %15 — yakında değişmeli",
        "hal": "rihtim", "rihtimda": True}
    okunan = _okunanlar(bulut)
    assert [len(parti) for parti in okunan] == [15, 15, 2]
    assert okunan[2] == [(4, 50), (5, 4)]
    assert _yazma_ve_eylem_yok(bulut)


def test_durum_yavas_alanlari_onbellekten(bulut, gizli):
    s = _surucu(gizli)
    s.durum()
    s.durum()
    assert [len(p) for p in _okunanlar(bulut)] == [15, 15, 2, 15]
    # bir ayar yazilinca onbellek atilir: yeni deger hemen gorunur
    s.cleangenius("günlük")
    assert s.durum()["cleangenius"] == "günlük temizlik"


def test_durum_onbellegi_suresi_dolunca_yenilenir(bulut, gizli, monkeypatch):
    an = [1000.0]
    monkeypatch.setattr(dreame.time, "monotonic", lambda: an[0])
    s = _surucu(gizli)
    s.durum()
    bulut.ozellikler[(27, 1)] = 0
    an[0] += dreame.YAVAS_OMUR_SN - 1
    assert "temiz su az" in s.durum()["uyari"]
    an[0] += 2
    assert s.durum()["uyari"] == "ana fırça %15 — yakında değişmeli"


def test_yavas_okuma_basarisizsa_durum_yine_doner(bulut, gizli, monkeypatch):
    s = _surucu(gizli)
    gercek = s._ozellikleri_oku

    def yalniz_hizli(istek):
        if (2, 1) not in [(siid, piid) for _, siid, piid in istek]:
            raise dreamehome.SunucuReddi("Dreame bulutu komutu geri çevirdi")
        return gercek(istek)
    monkeypatch.setattr(s, "_ozellikleri_oku", yalniz_hizli)
    d = s.durum()
    assert d["durum"] == "şarjı doldu" and d["emis"] == "güçlü"
    assert d["uyari"] is None and d["cleangenius"] is None
    s.saglik()                      # saglik yavas okumaya bagli degil
    # kisa sure sonra yeniden denenir (kalici "bos" onbellek yok)
    assert s._yavas[1] == dreame.YAVAS_HATA_SN


def test_hizli_okuma_basarisizsa_durum_hata_verir(bulut, gizli):
    bulut.okuma_kodlari[(2, 1)] = -1
    with pytest.raises(dreamehome.BulutHatasi, match="durumunu bildirmedi"):
        _surucu(gizli).durum()


def test_durum_okunamayan_alanlar_none(bulut, gizli):
    for anahtar in ((4, 4), (4, 23), (28, 1), (7, 1), (4, 25), (4, 50)):
        bulut.okuma_kodlari[anahtar] = -1
    d = _surucu(gizli).durum()
    assert (d["emis"], d["kip"], d["nem"], d["ses"], d["cleangenius"],
            d["istasyon"]) == (None,) * 6
    assert d["durum"] == "şarjı doldu"


def test_durum_gorev_surerken(bulut, gizli):
    bulut.ozellikler.update({
        (2, 1): 12, (3, 1): 71, (3, 2): 2, (4, 1): 2, (4, 7): 1,
        (4, 2): 20, (4, 3): 12, (4, 63): 35, (4, 23): 2 | (15 << 8)})
    d = _surucu(gizli).durum()
    assert d["acik"] is True and d["durum"] == "süpürüp paspas yapıyor"
    assert (d["alan_m2"], d["sure_dk"], d["ilerleme"]) == (12, 20, 35)
    assert d["kip"] == "yalnız süpür"       # ust baytlar kipi bozmaz


def test_durum_istasyon_ve_hata(bulut, gizli):
    bulut.ozellikler.update({(4, 25): 5, (2, 2): 107, (2, 1): 4})
    d = _surucu(gizli).durum()
    assert d["istasyon"] == "su ekleyip temizliyor"
    assert d["hata"] == "temiz su haznesi boş (kod 107)"
    # durum metni istasyonu zaten anlatiyorsa ikinci kez yazilmaz
    bulut.ozellikler.update({(4, 25): 2, (2, 2): 0, (2, 1): 8})
    d = _surucu(gizli).durum()
    assert d["durum"] == "paspası kurutuyor" and d["istasyon"] is None


def test_kurutmada_paspas_cikarilmali_hata_sayilmaz(bulut, gizli):
    # Robot kuruturken hep 68 bildirir: bilgi, ariza degil (bilerek).
    # Kurutma bitince ya da baska bir halde ayni kod yine hata.
    bulut.ozellikler.update({(4, 25): 2, (2, 2): 68, (2, 1): 8})
    s = _surucu(gizli)
    assert s.durum()["hata"] is None
    assert "paspas çıkarılmalı" not in s.ozet()
    bulut.ozellikler.update({(4, 25): 0, (2, 2): 68, (2, 1): 13})
    assert _surucu(gizli).durum()["hata"] == "paspas çıkarılmalı (kod 68)"
    # kuruturken baska bir hata gizlenmez
    bulut.ozellikler.update({(4, 25): 2, (2, 2): 107, (2, 1): 8})
    assert _surucu(gizli).durum()["hata"] == "temiz su haznesi boş (kod 107)"


def test_durum_ham_sifir_sarji_doldu_sayilir(bulut, gizli):
    bulut.ozellikler[(2, 1)] = 0
    assert _surucu(gizli).durum()["durum"] == "şarjı doldu"


@pytest.mark.parametrize("degerler,esik,beklenen", [
    ({(9, 2): 14, (11, 1): 32}, None,
     "temiz su az; ana fırça %14 — yakında değişmeli"),
    # esik kayittan yukseltilirse filtre (%30) ve deterjan (%25) da girer
    ({}, 35, "temiz su az; ana fırça %15 — yakında değişmeli; filtre %30 — "
             "yakında değişmeli; deterjan %25 — yakında değişmeli"),
    ({(9, 2): 3, (27, 1): 0}, None, "ana fırça %3 — değiştir"),
    ({(9, 2): 80, (27, 1): 0}, None, None),
    ({(9, 2): 80, (27, 1): 1, (27, 2): 1, (27, 3): 2, (27, 4): 2}, None,
     "temiz su haznesi takılı değil; kirli su haznesi dolu ya da takılı "
     "değil; toz torbasını kontrol et; deterjan az"),
])
def test_uyari_esikleri(bulut, gizli, degerler, esik, beklenen):
    bulut.ozellikler.update(degerler)
    ek = {} if esik is None else {"sarf_esigi": esik}
    assert _surucu(gizli, **ek).durum()["uyari"] == beklenen


def test_sarf_esigi_bozuksa_kurulusta_hata(gizli):
    with pytest.raises(ValueError, match="sarf_esigi"):
        _surucu(gizli, sarf_esigi="az")


def test_ozet_cumlesi(bulut, gizli):
    s = _surucu(gizli)
    assert s.ozet() == ("şarjı doldu, pil yüzde 100, temiz su az; ana fırça "
                        "yüzde 15 — yakında değişmeli")
    bulut.ozellikler.update({(2, 1): 12, (4, 7): 1, (4, 2): 20, (4, 3): 12,
                             (3, 1): 71, (27, 1): 0, (9, 2): 60})
    s = _surucu(gizli)
    assert s.ozet() == ("süpürüp paspas yapıyor, 12 metrekare, 20 dakika, "
                        "pil yüzde 71")
    bulut.ozellikler.update({(2, 1): 4, (2, 2): 12, (4, 7): 0})
    assert _surucu(gizli).ozet() == (
        "hata verdi: ana fırça sıkışmış (kod 12), pil yüzde 71")


def test_ayrinti(bulut, gizli):
    a = _surucu(gizli, odalar=ODALAR).ayrinti()
    assert a["durum"]["durum"] == "şarjı doldu"
    assert a["gorev"] == {"tur": "görev yok", "calisma": "uyku",
                          "alan_m2": 40, "sure_dk": 80, "ilerleme": 0,
                          "sarj": "şarj oluyor"}
    assert a["sarf"]["ana_firca"] == {"yuzde": 15, "saat": 40,
                                      "ad": "ana fırça"}
    assert a["sarf"]["filtre"] == {"yuzde": 30, "saat": 50, "ad": "filtre"}
    assert a["sarf"]["deterjan_omru"]["yuzde"] == 25
    assert a["istasyon"]["temiz_su"] == "su az"
    assert a["ayarlar"]["rota"] == "derin"
    assert a["ayarlar"]["rahatsiz_etme"] == {
        "acik": True, "baslangic": "22:00", "bitis": "07:00"}
    assert a["ayarlar"]["cocuk_kilidi"] == "açık"
    assert a["toplam"] == {"sure_dk": 15000, "sayi": 300, "alan_m2": 8000}
    assert a["odalar"] == ["Mutfak", "Salon", "Yatak odası"]
    assert _yazma_ve_eylem_yok(bulut)
    json.dumps(a)       # HTTP yanitina girer


# --- yazma tesisati ---

def test_ozellik_yazma_govdesi(bulut, gizli):
    _surucu(gizli).emis("turbo")
    yazma = [k for k in bulut.komutlar() if k["method"] == "set_properties"]
    assert yazma[0]["params"] == [{"did": sahte.CIHAZ_NO, "siid": 4,
                                   "piid": 4, "value": 3}]
    assert bulut.yazilanlar == [((4, 4), 3)]


@pytest.mark.parametrize("yanit", [[], {}, [{"siid": 4, "piid": 4}],
                                   [{"code": -4004}], "ok"])
def test_yazma_onaylanmazsa_hata(bulut, gizli, yanit):
    bulut.yazma_yaniti = yanit
    with pytest.raises(dreamehome.BulutHatasi, match="kabul etmedi"):
        _surucu(gizli).emis("turbo")


def test_yazma_reddi_ve_kod_1(bulut, gizli):
    bulut.yazma_kodu = -4004
    with pytest.raises(dreamehome.BulutHatasi, match="4.4, kod -4004"):
        _surucu(gizli).emis("turbo")
    bulut.yazma_kodu = 1            # "kabul edildi, uygulanacak"
    _surucu(gizli).ses(40)


def test_yazma_zaman_asiminda_yeniden_denenmez(bulut, gizli):
    bulut.komut_hatasi = dreamehome.Ulasilamadi("Dreame sunucusu cevap "
                                                "vermedi (zaman aşımı)")
    with pytest.raises(dreamehome.Ulasilamadi):
        _surucu(gizli).ses(40)
    assert len(bulut.gecen("sendCommand")) == 1


def test_yazma_onay_gelmezse_yapildi_mi_bilinmiyor(bulut, gizli):
    bulut.komut_yaniti = (200, {"code": 0, "success": True, "data": {}})
    with pytest.raises(dreamehome.YanitYok, match="bilinmiyor"):
        _surucu(gizli).ses(40)
    assert len(bulut.gecen("sendCommand")) == 1


# --- ayarlar ---

@pytest.mark.parametrize("deger,yazilan", [
    ("sessiz", 0), ("Standart", 1), ("GÜÇLÜ", 2), ("guclu", 2),
    ("turbo", 3), (0, 0), (3, 3), ("2", 2), (1.0, 1)])
def test_emis(bulut, gizli, deger, yazilan):
    sonuc = _surucu(gizli).eylem("emis", deger)
    assert bulut.yazilanlar == [((4, 4), yazilan)]
    assert sonuc.startswith("emiş: " + dreame_ozellik.DEGERLER["emis"][
        yazilan])
    assert _okunanlar(bulut) == []      # mutlak deger: on okuma yok


@pytest.mark.parametrize("eylem,deger,parca", [
    ("emis", "kasırga", "seçenekler: sessiz, standart, güçlü, turbo"),
    ("emis", 4, "seçenekler: sessiz"),
    ("emis", True, "seçenekler: sessiz"),
    ("emis", None, "emiş için değer gerekli; seçenekler: sessiz"),
    ("kip", "cila", "seçenekler: süpür ve sil, yalnız sil, yalnız süpür, "
                    "önce süpür sonra sil"),
    ("kip", None, "kip için değer gerekli"),
    ("cleangenius", "aç", "seçenekler: kapalı, günlük temizlik, derin "
                          "temizlik"),
    ("nem", 0, "1-32 arası"), ("nem", 33, "1-32 arası"),
    ("nem", "ıslak", "1-32 arası"), ("nem", None, "nem için değer gerekli"),
    ("nem", True, "1-32 arası"),
    ("ses", 101, "0-100 arası"), ("ses", -1, "0-100 arası"),
    ("ses", "çok", "0-100 arası"), ("ses", None, "ses için değer gerekli"),
    ("rahatsiz_etme", "belki", "seçenekler: aç, kapat"),
    ("rahatsiz_etme", "25:00-08:00", "seçenekler: aç, kapat"),
    ("rahatsiz_etme", "22:00-22:00", "seçenekler: aç, kapat"),
    ("rahatsiz_etme", None, "için değer gerekli"),
])
def test_bilinmeyen_deger_turkce_hata_ve_secenekler(bulut, gizli, eylem,
                                                    deger, parca):
    with pytest.raises(ValueError) as hata:
        _surucu(gizli).eylem(eylem, deger)
    assert parca in str(hata.value)
    assert bulut.istekler == []         # hicbir sey yollanmadi


def test_ayar_notu_cleangenius_acikken(bulut, gizli):
    s = _surucu(gizli)
    assert s.emis("turbo") == "emiş: turbo"     # bilgi bellekte yok: not yok
    s.durum()
    assert s.emis("turbo") == ("emiş: turbo; not: CleanGenius açık — tam "
                               "temizlikte robot emişi kendi seçer")
    bulut.ozellikler[(4, 50)] = json.dumps([{"k": "SmartHost", "v": 0}])
    s.durum()
    assert s.emis("sessiz") == "emiş: sessiz"


@pytest.mark.parametrize("deger,yazilan", [
    (1, 1), (26, 26), ("16", 16), ("az", 5), ("Orta", 16), (20.0, 20)])
def test_nem(bulut, gizli, deger, yazilan):
    assert _surucu(gizli).eylem("nem", deger) == "nem: %d" % yazilan
    assert bulut.yazilanlar == [((28, 1), yazilan)]
    assert _okunanlar(bulut) == []


def test_nem_yuksekken_yikama_araligi_denetlenir(bulut, gizli):
    s = _surucu(gizli)
    assert s.nem("çok") == "nem: 27"            # aralik 0: sorun yok
    assert _okunanlar(bulut) == [[(4, 23)]]
    bulut.ozellikler[(4, 23)] = 25 << 8
    with pytest.raises(dreame.SupurgeUygunDegil, match="şu an 25"):
        s.nem(30)
    assert bulut.yazilanlar == [((28, 1), 27)]
    s.nem(26)                                   # 26'ya kadar denetim yok
    bulut.okuma_kodlari[(4, 23)] = -1
    with pytest.raises(dreamehome.BulutHatasi, match="nem yazılmadı"):
        s.nem(30)


@pytest.mark.parametrize("deger,eski,yeni", [
    ("yalnız süpür", 0, 2), ("süpür ve sil", 2, 0), ("sil", 0, 1),
    ("önce süpür sonra sil", 0, 3),
    # ust baytlar (paspas yikama araligi 15, eski nem 2) korunur
    ("yalnız sil", 2 | (15 << 8) | (2 << 16), 1 | (15 << 8) | (2 << 16)),
    ("supur", 3 | (20 << 8), 2 | (20 << 8)),
])
def test_kip_yalniz_alt_iki_biti_degistirir(bulut, gizli, deger, eski, yeni):
    bulut.ozellikler[(4, 23)] = eski
    _surucu(gizli).kip(deger)
    assert bulut.yazilanlar == [((4, 23), yeni)]


def test_kip_gorev_surerken_ya_da_okunamazsa_yazilmaz(bulut, gizli):
    s = _surucu(gizli)
    bulut.ozellikler.update({(2, 1): 12, (4, 7): 1})
    with pytest.raises(dreame.SupurgeUygunDegil, match="süpürüp paspas"):
        s.kip("sil")
    bulut.ozellikler.update({(2, 1): 3, (4, 7): 6})     # duraklatilmis
    with pytest.raises(dreame.SupurgeUygunDegil):
        s.kip("sil")
    bulut.ozellikler.update({(2, 1): 13, (4, 7): 0})
    bulut.okuma_kodlari[(4, 23)] = -1
    with pytest.raises(dreamehome.BulutHatasi, match="yazılmadı"):
        s.kip("sil")
    bulut.okuma_kodlari = {(4, 7): -1}      # hal belirsiz: yazma yok
    with pytest.raises(dreame.SupurgeUygunDegil):
        s.kip("sil")
    assert bulut.yazilanlar == []


@pytest.mark.parametrize("deger,no", [("kapalı", 0), ("kapat", 0),
                                      ("günlük", 1), ("Derin Temizlik", 2),
                                      (1, 1)])
def test_cleangenius_tek_anahtar_yazar(bulut, gizli, deger, no):
    assert _surucu(gizli).cleangenius(deger).startswith("CleanGenius: ")
    assert bulut.yazilanlar == [((4, 50), '{"k":"SmartHost","v":%d}' % no)]
    # cihazdaki diger anahtarlar yerinde
    kalan = {k["k"]: k["v"] for k in json.loads(bulut.ozellikler[(4, 50)])}
    assert kalan["SmartHost"] == no and kalan["CleanRoute"] == 3


@pytest.mark.parametrize("ham", [None, "bozuk", "[]", '{"k": 1}',
                                 '[{"k":"CleanRoute","v":3}]'])
def test_cleangenius_anahtari_gorunmuyorsa_yazilmaz(bulut, gizli, ham):
    if ham is None:
        bulut.okuma_kodlari[(4, 50)] = -1
    else:
        bulut.ozellikler[(4, 50)] = ham
    with pytest.raises(dreamehome.BulutHatasi, match="yazılmadı"):
        _surucu(gizli).cleangenius("kapalı")
    assert bulut.yazilanlar == []


def test_ses_deneme_sesi_calmaz(bulut, gizli):
    s = _surucu(gizli)
    assert s.ses(0) == "ses: 0"
    s.eylem("ses", "55")
    assert bulut.yazilanlar == [((7, 1), 0), ((7, 1), 55)]
    assert bulut.eylemler() == []       # 7.2 (deneme sesi) cagrilmaz


def test_rahatsiz_etme_kaydi_korunarak_degisir(bulut, gizli):
    s = _surucu(gizli)
    assert s.rahatsiz_etme("kapat") == "rahatsız etmeyin: kapalı (22:00-07:00)"
    (anahtar, yazilan), = bulut.yazilanlar
    assert anahtar == (5, 4) and " " not in yazilan
    # kimlik 0 (Tasshack varsayilani 1 degil) ve diger alanlar aynen
    assert json.loads(yazilan) == [{"id": 0, "en": False, "st": "22:00",
                                    "et": "07:00", "wk": 127, "ss": 0}]
    assert s.rahatsiz_etme("23:30 - 07:15") == (
        "rahatsız etmeyin: açık (23:30-07:15)")
    assert json.loads(bulut.yazilanlar[-1][1]) == [
        {"id": 0, "en": True, "st": "23:30", "et": "07:15", "wk": 127,
         "ss": 0}]


def test_rahatsiz_etme_bilinmeyen_alan_korunur_bos_liste_varsayilan(bulut,
                                                                    gizli):
    bulut.ozellikler[(5, 4)] = '[{"id":7,"en":false,"st":"21:00",' \
                               '"et":"06:00","wk":31,"ss":1,"yeni":"x"}]'
    _surucu(gizli).rahatsiz_etme("aç")
    assert json.loads(bulut.yazilanlar[-1][1]) == [
        {"id": 7, "en": True, "st": "21:00", "et": "06:00", "wk": 31,
         "ss": 1, "yeni": "x"}]
    bulut.ozellikler[(5, 4)] = "[]"
    _surucu(gizli).rahatsiz_etme("aç")
    assert json.loads(bulut.yazilanlar[-1][1]) == [
        {"id": 1, "en": True, "st": "22:00", "et": "08:00", "wk": 127,
         "ss": 0}]


def test_rahatsiz_etme_belirsizse_yazilmaz(bulut, gizli):
    s = _surucu(gizli)
    bulut.ozellikler[(5, 4)] = json.dumps(sahte.L20_RE * 2)
    with pytest.raises(dreame.SupurgeUygunDegil, match="2 ayrı"):
        s.rahatsiz_etme("kapat")
    for ham in ("bozuk", '{"id": 0}', "[1]"):
        bulut.ozellikler[(5, 4)] = ham
        with pytest.raises(dreamehome.BulutHatasi, match="yazılmadı"):
            s.rahatsiz_etme("kapat")
    bulut.okuma_kodlari[(5, 4)] = -1
    with pytest.raises(dreamehome.BulutHatasi, match="yazılmadı"):
        s.rahatsiz_etme("kapat")
    assert bulut.yazilanlar == []


def test_bul_yerini_bildirir(bulut, gizli):
    assert _surucu(gizli).bul() is None
    assert bulut.eylemler() == [((7, 1), [])]


# --- devam ---

@pytest.mark.parametrize("hal,beklenen", [
    ({(2, 1): 3, (4, 7): 6}, ((2, 1), [])),                 # temizlik
    ({(2, 1): 2, (4, 7): 0, (4, 17): 1}, ((2, 1), [])),     # 4.17 bayragi
    ({(2, 1): 3, (4, 7): 8}, ((2, 1), [])),                 # oda temizligi
    ({(2, 1): 3, (4, 7): 11}, ((3, 1), [])),                # donus
    ({(2, 1): 3, (4, 7): 16}, ((3, 1), [])),
    ({(2, 1): 21, (4, 25): 4}, ((4, 4), [{"piid": 10, "value": "1,1"}])),
    ({(2, 1): 13, (4, 25): 4}, ((4, 4), [{"piid": 10, "value": "1,1"}])),
])
def test_devam_duraklatilan_isi_surdurur(bulut, gizli, hal, beklenen):
    bulut.ozellikler.update(hal)
    _surucu(gizli).devam()
    assert bulut.eylemler() == [beklenen]


@pytest.mark.parametrize("hal,soz", [
    ({}, "şarjı doldu"), ({(2, 1): 12, (4, 7): 1}, "süpürüp paspas"),
    ({(2, 1): 5, (4, 7): 0}, "istasyona dönüyor")])
def test_devam_duraklatilmamissa_yeni_temizlik_baslatmaz(bulut, gizli, hal,
                                                        soz):
    bulut.ozellikler.update(hal)
    with pytest.raises(dreame.SupurgeUygunDegil) as hata:
        _surucu(gizli).devam()
    assert soz in str(hata.value) and "için başlat" in str(hata.value)
    assert hata.value.soylenir is True
    assert bulut.eylemler() == []


def test_devam_hal_okunamazsa_baslatmaz(bulut, gizli):
    for anahtar in ((2, 1), (4, 7), (4, 17), (4, 25)):
        bulut.okuma_kodlari[anahtar] = -1
    with pytest.raises(dreame.SupurgeUygunDegil):
        _surucu(gizli).devam()
    assert bulut.eylemler() == []


# --- istasyon ---

def test_paspas_yika(bulut, gizli):
    _surucu(gizli).paspas_yika()
    assert bulut.eylemler() == [((4, 4), [{"piid": 10, "value": "2,1"}])]


@pytest.mark.parametrize("hal", [
    {(2, 2): 107}, {(4, 25): 1}, {(4, 25): 4}, {(2, 1): 5}, {(2, 1): 3},
    {(4, 17): 1}, {(2, 1): 22}, {(2, 1): 30}, {(4, 7): 11}])
def test_paspas_yika_uygun_degilse(bulut, gizli, hal):
    bulut.ozellikler.update(hal)
    with pytest.raises(dreame.SupurgeUygunDegil, match="yıkanamaz"):
        _surucu(gizli).paspas_yika()
    assert bulut.eylemler() == []


def test_kurut_ve_durdur(bulut, gizli):
    s = _surucu(gizli)
    s.kurut()
    assert bulut.eylemler() == [((4, 4), [{"piid": 10, "value": "3,1"}])]
    bulut.ozellikler[(4, 25)] = 2
    with pytest.raises(dreame.SupurgeUygunDegil, match="zaten"):
        s.kurut()
    s.kurutmayi_durdur()
    assert bulut.eylemler()[-1] == ((4, 4), [{"piid": 10, "value": "3,0"}])
    bulut.ozellikler[(4, 25)] = 0
    with pytest.raises(dreame.SupurgeUygunDegil, match="kurutma yok"):
        s.kurutmayi_durdur()
    assert len(bulut.eylemler()) == 2


@pytest.mark.parametrize("hal", [
    {(3, 2): 2}, {(2, 1): 12, (4, 7): 1}, {(4, 25): 1}, {(4, 7): 6},
    {(2, 1): 30}])
def test_kurut_yalniz_istasyonda_bostayken(bulut, gizli, hal):
    bulut.ozellikler.update(hal)
    with pytest.raises(dreame.SupurgeUygunDegil, match="boştayken"):
        _surucu(gizli).kurut()
    assert bulut.eylemler() == []


def test_toz_bosalt(bulut, gizli):
    _surucu(gizli).toz_bosalt()
    assert bulut.eylemler() == [((15, 1), [])]


@pytest.mark.parametrize("hal", [
    {(15, 3): 0}, {(15, 5): 1}, {(4, 25): 1}, {(2, 1): 22}, {(2, 1): 32}])
def test_toz_bosalt_uygun_degilse(bulut, gizli, hal):
    bulut.ozellikler.update(hal)
    with pytest.raises(dreame.SupurgeUygunDegil, match="boşaltılamaz"):
        _surucu(gizli).toz_bosalt()
    assert bulut.eylemler() == []


def test_eylem_reddi_gelismis(bulut, gizli):
    bulut.eylem_kodu = -1
    with pytest.raises(dreamehome.BulutHatasi, match="eylem 4.4, kod -1"):
        _surucu(gizli).paspas_yika()


# --- oda temizligi ---

def _secimler(bulut):
    (kimlik, girdi), = bulut.eylemler()
    assert kimlik == (4, 1)
    assert girdi[0] == {"piid": 1, "value": 18} and girdi[1]["piid"] == 10
    assert " " not in girdi[1]["value"]
    return json.loads(girdi[1]["value"])["selects"]


@pytest.mark.parametrize("deger,odalar", [
    ("Mutfak", [3]), ("mutfağı", [3]), ("SALON", [1]), ("salonu", [1]),
    ("yatak odasını", [2]), ("3", [3]), (3, [3]),
    ("mutfak, salon", [3, 1]), ("mutfak ve salon", [3, 1]),
    ("salonu ve mutfağı", [1, 3]), ("mutfak, mutfak", [3]),
])
def test_oda_temizle(bulut, gizli, deger, odalar):
    sonuc = _surucu(gizli, odalar=ODALAR).eylem("oda_temizle", deger)
    # [oda, tekrar, emis (4.4 = 2), su (nem 29 -> 3), sira 1]
    assert _secimler(bulut) == [[no, 1, 2, 3, 1] for no in odalar]
    assert sonuc.startswith("oda temizliği: ")


@pytest.mark.parametrize("nem,kip,su", [
    (29, 0, 3), (27, 0, 3), (26, 0, 2), (6, 0, 2), (5, 0, 1), (1, 0, 1),
    (29, 1 << 16, 1), (5, 3 << 16, 3)])     # 4.23'un 3. bayti doluysa o
def test_oda_temizle_su_duzeyi(bulut, gizli, nem, kip, su):
    bulut.ozellikler.update({(28, 1): nem, (4, 23): kip})
    _surucu(gizli, odalar=ODALAR).oda_temizle("salon")
    assert _secimler(bulut) == [[1, 1, 2, su, 1]]


@pytest.mark.parametrize("deger", [None, "", "balkon", "mutfak, balkon",
                                   "9", 0, True, " , "])
def test_oda_temizle_taninmayan_oda_hicbir_sey_baslatmaz(bulut, gizli, deger):
    with pytest.raises(ValueError) as hata:
        _surucu(gizli, odalar=ODALAR).eylem("oda_temizle", deger)
    assert "odalar: Mutfak, Salon, Yatak odası" in str(hata.value)
    assert bulut.istekler == []     # tam temizlige DUSMEZ, hic istek yok


@pytest.mark.parametrize("hal", [
    {(2, 1): 12, (4, 7): 1}, {(2, 1): 3, (4, 7): 6}, {(2, 1): 5},
    {(4, 17): 1}])
def test_oda_temizle_mesgulken_baslatmaz(bulut, gizli, hal):
    bulut.ozellikler.update(hal)
    with pytest.raises(dreame.SupurgeUygunDegil, match="meşgul"):
        _surucu(gizli, odalar=ODALAR).oda_temizle("mutfak")
    assert bulut.eylemler() == []


@pytest.mark.parametrize("okunamayan", [(4, 4), (4, 23), (28, 1), (2, 1)])
def test_oda_temizle_ayar_okunamazsa_baslatmaz(bulut, gizli, okunamayan):
    bulut.okuma_kodlari[okunamayan] = -1
    with pytest.raises((dreamehome.BulutHatasi, dreame.SupurgeUygunDegil)):
        _surucu(gizli, odalar=ODALAR).oda_temizle("mutfak")
    assert bulut.eylemler() == []


@pytest.mark.parametrize("odalar", [
    ["Mutfak"], {"Mutfak": "3"}, {"Mutfak": 0}, {"Mutfak": 64},
    {"": 3}, {"Mutfak": True}, {"Mutfak": 3, "mutfak": 4}])
def test_oda_kaydi_bozuksa_kurulusta_hata(gizli, odalar):
    with pytest.raises(ValueError, match="odalar"):
        _surucu(gizli, odalar=odalar)


def test_oda_adi_eslesmesi_belirsizse_secmez():
    odalar = dreame._odalari_oku({"Banyo": 4, "Banyo 2": 5, "Oda": 6,
                                  "Oda 2": 7})
    assert dreame._oda_bul(odalar, "banyo") == ("Banyo", 4)
    assert dreame._oda_bul(odalar, "banyo 2") == ("Banyo 2", 5)
    assert dreame._oda_bul(odalar, "banyoyu") == ("Banyo", 4)
    assert dreame._oda_bul(odalar, "odalar") == ("Oda", 6)
    assert dreame._oda_bul(odalar, "ban") is None
    assert dreame._oda_bul(odalar, "banyolarımızdaki") is None


# --- panel karti ---

def test_panel_karti_l20(bulut, gizli):
    s = _surucu(gizli, odalar=ODALAR)
    panel = panel_bilgi.cihaz_paneli(CIHAZ, s, surucu.eylem_listesi(s))
    e = panel["eylemler"]
    ana = sorted((ad for ad in e if e[ad]["grup"] == "ana"
                  and e[ad]["tip"] != "durum"), key=lambda ad: e[ad]["sira"])
    assert ana == ["supur", "duraklat", "devam", "durdur", "sarja_gonder",
                   "iptal", "oda_temizle"]
    assert e["oda_temizle"]["tip"] == "secenek"
    assert e["oda_temizle"]["oneriler"] == [
        {"etiket": ad, "deger": ad} for ad in ODALAR]
    assert e["emis"]["oneriler"] == [
        {"etiket": "Sessiz", "deger": "sessiz"},
        {"etiket": "Standart", "deger": "standart"},
        {"etiket": "Güçlü", "deger": "güçlü"},
        {"etiket": "Turbo", "deger": "turbo"}]
    assert (e["nem"]["tip"], e["nem"]["en_az"], e["nem"]["en_cok"]) == (
        "aralik", 1, 32)
    assert (e["ses"]["tip"], e["ses"]["grup"]) == ("aralik", "diger")
    # deger donduren okuma eylemleri kartta cizilmez
    assert {ad for ad in e if e[ad]["tip"] == "durum"} == {
        "durum", "ozet", "ayrinti"}
    # her onerilen deger eylemin kabul ettigi bir deger
    for ad in ("emis", "kip", "cleangenius", "rahatsiz_etme"):
        for o in e[ad]["oneriler"]:
            s.eylem(ad, o["deger"])
    assert len(bulut.yazilanlar) == 4 + 4 + 3 + 2
    json.dumps(panel)


def test_beklenmeyen_turde_deger_cokertmez(bulut, gizli):
    # buluttan sayi yerine liste / sozluk gelirse: alan None, hata yok
    for anahtar in ((4, 4), (4, 7), (4, 25), (27, 1), (9, 2), (4, 23)):
        bulut.ozellikler[anahtar] = [1]
    bulut.ozellikler[(4, 50)] = json.dumps([{"k": "SmartHost", "v": [2]}])
    s = _surucu(gizli, odalar=ODALAR)
    d = s.durum()
    assert (d["emis"], d["kip"], d["cleangenius"]) == (None, None, None)
    s.ayrinti()
    for eylem in (s.devam, s.paspas_yika, s.toz_bosalt,
                  lambda: s.oda_temizle("mutfak"), lambda: s.kip("sil")):
        with pytest.raises((dreame.SupurgeUygunDegil,
                            dreamehome.BulutHatasi)):
            eylem()
    assert _yazma_ve_eylem_yok(bulut)


def test_panel_bilgisi_ag_istemez_ve_surgu_alanlari_durumda_sayi(bulut,
                                                                 gizli):
    s = _surucu(gizli, odalar=ODALAR)
    panel_bilgi.cihaz_paneli(CIHAZ, s, surucu.eylem_listesi(s))
    assert bulut.istekler == []
    d = s.durum()
    assert isinstance(d["nem"], int) and isinstance(d["ses"], int)
    # panel durum satiri her alani yazar: ic ice sozluk / liste olmamali
    assert all(not isinstance(v, (dict, list)) for v in d.values())
