"""Dreame ozellik tablosu (dreame_ozellik.py) + salt-okuma dokum araci
(dreame_dokum.py). Gercek bulut / cihaz yok: dreame_sahte.SahteBulut."""
import json
import time

import pytest

from ev import kayit
from ev.arac import dreame_dokum
from ev.suruculer import dreame, dreame_ozellik, dreamehome
from ev.tests import dreame_sahte as sahte

MODEL = "dreame.vacuum.r2394a"      # L20 Ultra (denenen model)
SERI = "SERI-NO-GIZLI-R2394A-0001"
SAAT_DILIMI = "Europe/Istanbul"
SEHIR = "Gizlisehir"
HARITA_ANAHTARI = "HaritaAnahtari-GIZLI-77"
HARITA_YOLU = "ali_dreame/%s/%s/0/harita-listesi,%s" % (
    sahte.KULLANICI_NO, sahte.CIHAZ_NO, HARITA_ANAHTARI)
ZAMANLAMA = "1-1-09:30-0111110-1-0-1-2-0"
# kip paketi: nem 2, yikama araligi 15, kip 0 (supur ve sil)
KIP_PAKETI = (2 << 16) | (15 << 8) | 0
OTOMATIK = json.dumps([{"k": "SmartHost", "v": 1}, {"k": "CleanRoute", "v": 2},
                       {"k": "MopScalable", "v": 7}, {"k": "Bilinmeyen", "v": 5}],
                      separators=(",", ":"))
OZELLIKLER = {
    (2, 1): 13, (2, 2): 0, (3, 1): 100, (3, 2): 3, (4, 1): 14, (4, 2): 37,
    (4, 3): 42, (4, 4): 2, (4, 7): 0, (4, 14): SERI, (4, 23): KIP_PAKETI,
    (4, 25): 0, (4, 27): 0, (4, 48): json.dumps([{"name": "T3pl"}]),
    (4, 50): OTOMATIK,
    (5, 4): json.dumps([{"id": 1, "en": True, "st": "22:00", "et": "08:00",
                         "wk": 127, "ss": 0}]),
    (6, 8): json.dumps({"object_name": HARITA_YOLU, "md5": "abc"}),
    (7, 1): 55, (7, 7): SEHIR, (8, 1): SAAT_DILIMI,
    (8, 2): ZAMANLAMA, (9, 2): 81, (11, 1): 64,
    (18, 1): 12, (28, 1): 16, (28, 43): 1, (27, 56): 6400,
    (12, 5): 123456789,
}


@pytest.fixture(autouse=True)
def yalitim(monkeypatch, tmp_path):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr(dreamehome, "_acici", patla)
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", tmp_path / "gizli.json")
    monkeypatch.setattr(kayit, "CIHAZ_DOSYA", tmp_path / "cihazlar.json")


@pytest.fixture
def bulut(monkeypatch):
    b = sahte.SahteBulut()
    b.kayitlar["eu"][0]["model"] = MODEL
    b.ozellikler = dict(OZELLIKLER)
    b.eksik_kodu = -1
    monkeypatch.setattr(dreamehome, "http_istek", b)
    return b


def _oturum(bitis_sn=7200):
    return {"erisim": sahte.ERISIM, "yenileme": sahte.YENILEME,
            "bitis": int(time.time() + bitis_sn),
            "kullanici_no": sahte.KULLANICI_NO, "bolge": "eu", "ulke": "TR",
            "dil": "tr", "kiraci": "000000", "an": 1}


def _kur(cihazlar=None, oturum=True):
    if cihazlar is None:
        cihazlar = {"supurge": {
            "ad": "Süpürge", "oda": "mutfak", "tur": "supurge",
            "surucu": "dreame", "baglanti": "dreamehome", "model": MODEL},
            "lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                      "surucu": "wiz", "adres": "192.0.2.9"}}
    kayit.CIHAZ_DOSYA.write_text(json.dumps(cihazlar), encoding="utf-8")
    kayit.GIZLI_DOSYA.write_text(json.dumps(
        {"dreame_oturum": _oturum()} if oturum else {}), encoding="utf-8")


def _calistir(tmp_path, **ek):
    satirlar = []
    cikti = tmp_path / "durum" / "dreame_dokum.json"
    kod = dreame_dokum.calistir(cikti=cikti, yaz=satirlar.append,
                                bekle=lambda sn: None, **ek)
    dokum = json.loads(cikti.read_text()) if cikti.exists() else None
    return kod, dokum, "\n".join(satirlar), cikti


def _satir(dokum, kimlik):
    return next(s for s in dokum["ozellikler"] if s["kimlik"] == kimlik)


# --- tablo ---

def test_tabloda_her_kimlik_bir_kez_ve_sozluk_tutarli():
    hepsi = dreame_ozellik.dokum_listesi()
    kimlikler = [(o["siid"], o["piid"]) for o in hepsi]
    assert len(kimlikler) == len(set(kimlikler))
    anahtarlar = [o["anahtar"] for o in dreame_ozellik.OZELLIKLER]
    assert len(anahtarlar) == len(set(anahtarlar))
    for o in dreame_ozellik.OZELLIKLER:
        assert o["erisim"] in ("o", "oy") and o["dokum"] in ("deger", "tur")
        assert o["risk"] in (None, "b", "c")
        # yazilabilen her ozelligin riski yazili; salt-okunurun riski yok
        assert (o["risk"] is not None) == (o["erisim"] == "oy"), o
        assert o["etiket"] and o["kanit"]
        if o["degerler"]:
            assert o["degerler"] in dreame_ozellik.DEGERLER
    for e in dreame_ozellik.EYLEMLER:
        assert e["risk"] in ("a", "b", "c") and e["etiket"] and e["kanit"]
    eylemler = [(e["siid"], e["aiid"]) for e in dreame_ozellik.EYLEMLER]
    assert len(eylemler) == len(set(eylemler))
    assert len(dreame_ozellik.DIGER_ADLAR.split()) % 2 == 0


def test_tablo_surucunun_cekirdek_kimlikleriyle_ayni():
    """Surucunun bugun kullandigi (gercek cihazda okunan) kimlikler tabloda
    ayni numarayla durur."""
    tablo = {o["anahtar"]: (o["siid"], o["piid"])
             for o in dreame_ozellik.OZELLIKLER}
    for ad, kimlik in dreame._OZELLIKLER.items():
        assert tablo[ad] == kimlik
    eylem = {e["anahtar"]: (e["siid"], e["aiid"])
             for e in dreame_ozellik.EYLEMLER}
    assert eylem["baslat"] == dreame._EYLEMLER_UZANTILI["supur"]
    assert eylem["duraklat"] == dreame._EYLEMLER_UZANTILI["duraklat"]
    assert eylem["bitir"] == dreame._EYLEMLER_UZANTILI["durdur"]
    assert eylem["sarja_don"] == dreame._EYLEMLER_UZANTILI["sarja_gonder"]


def test_hareket_ve_sifirlama_eylemleri_c_sinifinda():
    risk = {e["anahtar"]: e["risk"] for e in dreame_ozellik.EYLEMLER}
    for ad in ("baslat", "ozel_baslat", "istasyon_isi", "toz_bosalt",
               "yerini_bildir", "ses_dene", "filtre_sifirla",
               "zamanlama_sil", "harita_duzenle", "kamera"):
        assert risk[ad] == "c", ad
    assert risk["harita_iste"] == "a"


def test_okunacaklarda_yasak_servis_ve_harita_verisi_yok():
    liste = dreame_dokum.okunacaklar()
    servisler = {o["siid"] for o in liste}
    assert not servisler & {13, 14, 99, 10001}
    assert {(o["siid"], o["piid"]) for o in liste if o["siid"] == 6} == {
        (6, 7), (6, 8)}
    assert len(liste) > 150


def test_kimlik_tasiyabilecek_ozelliklerin_degeri_yazilmaz():
    tablo = {(o["siid"], o["piid"]): o for o in dreame_ozellik.dokum_listesi()}
    for kimlik in ((4, 14), (6, 8), (8, 1), (8, 2), (4, 48), (7, 2), (7, 7),
                   (4, 9), (4, 8), (2, 4)):
        assert tablo[kimlik]["dokum"] == "tur", kimlik


def test_partiler_sinirlari_asmaz_ve_her_ozellik_bir_kez():
    liste = dreame_dokum.okunacaklar()
    partiler = dreame_dokum.partiler(liste)
    gorulen = []
    for parti in partiler:
        buyuk = [o for o in parti
                 if (o["siid"], o["piid"]) in dreame_ozellik.BUYUK]
        assert len(buyuk) <= 1
        assert len(parti) <= (dreame_dokum.BUYUK_PARTI if buyuk
                              else dreame_dokum.PARTI)
        gorulen += [(o["siid"], o["piid"]) for o in parti]
    assert sorted(gorulen) == sorted((o["siid"], o["piid"]) for o in liste)


def test_kip_ve_surum_cozumu():
    assert dreame_dokum.kip_cozumu(KIP_PAKETI) == {
        "kip": 0, "anlam": "süpür ve sil", "yikama_araligi": 15, "nem": 2}
    assert dreame_dokum.kip_cozumu(2)["anlam"] == "yalnız süpür"
    assert dreame_dokum.kip_cozumu(None) is None
    assert dreame_dokum.kip_cozumu(True) is None
    assert dreame_dokum.surum_no("4.3.9_1252") == 1252
    assert dreame_dokum.surum_no("4.3.9") is None
    assert dreame_dokum.surum_no(None) is None
    b = dreame_dokum.bayraklar("4.3.9_1252")
    assert b["CLEANGENIUS"] is True and b["WETNESS_LEVEL"] is True
    assert b["MOP_PAD_SWING_PLUS"] is False     # >= 1600 ister
    assert dreame_dokum.bayraklar(None)["WETNESS_LEVEL"] is None
    assert dreame_dokum.bayraklar(None)["CLEANGENIUS"] is True


# --- arac ---

def test_dokum_yalniz_okur_ve_dosyayi_yazar(bulut, tmp_path):
    _kur()
    kod, dokum, ekran, cikti = _calistir(tmp_path)
    assert kod == 0 and dokum["tamam"] is True
    # YALNIZ get_properties: yazma / eylem yok
    komutlar = bulut.komutlar()
    assert komutlar and {k["method"] for k in komutlar} == {"get_properties"}
    istenen = [(p["siid"], p["piid"]) for k in komutlar for p in k["params"]]
    beklenen = [(o["siid"], o["piid"]) for o in dreame_dokum.okunacaklar()]
    assert sorted(istenen) == sorted(beklenen)
    assert all(len(k["params"]) <= dreame_dokum.PARTI for k in komutlar)
    # icerik
    assert dokum["model"] == MODEL and dokum["urun"] == "L20 Ultra"
    assert dokum["yazilim"] == "4.3.9_1252" and dokum["yazilim_no"] == 1252
    assert dokum["bayraklar"]["WETNESS_LEVEL"] is True
    assert _satir(dokum, "2.1") == {
        "kimlik": "2.1", "anahtar": "durum", "etiket": "Durum",
        "kanit": "R, T; gerçek cihazda okundu", "kod": 0, "tur": "int",
        "deger": 13}
    assert _satir(dokum, "4.4")["anlam"] == "güçlü"
    assert _satir(dokum, "4.1")["anlam"] == "uyku"
    assert dokum["kip"] == {"kip": 0, "anlam": "süpür ve sil",
                            "yikama_araligi": 15, "nem": 2}
    ayarlar = {a["anahtar"]: a for a in dokum["otomatik_ayarlar"]}
    assert ayarlar["SmartHost"]["anlam"] == "günlük temizlik"
    assert ayarlar["CleanRoute"]["anlam"] == "yoğun"
    assert ayarlar["MopScalable"]["anlam"] == "haftada bir"
    assert ayarlar["Bilinmeyen"] == {"anahtar": "Bilinmeyen", "deger": 5}
    # JSON ozellik cozulmus halde
    assert _satir(dokum, "5.4")["deger"][0]["st"] == "22:00"
    # cihazda olmayan ozellik: kod -1, deger yok
    yok = _satir(dokum, "28.8")
    assert yok["kod"] == -1 and "deger" not in yok and "tur" not in yok
    ozet = dokum["ozet"]
    assert ozet["istenen"] == ozet["soruldu"] == len(beklenen)
    assert ozet["var"] == len(OZELLIKLER) and ozet["yok"] == (
        len(beklenen) - len(OZELLIKLER))
    assert "yalnız okuma" in ekran and str(cikti) in ekran
    assert "şarjı doldu" in ekran and "süpür ve sil" in ekran
    assert "Yazılım sürümü: 4.3.9_1252" in ekran


def test_kimlik_tasiyan_degerler_dosyaya_da_ekrana_da_girmez(bulut,
                                                             tmp_path):
    _kur()
    kod, dokum, ekran, cikti = _calistir(tmp_path)
    ham = cikti.read_text()
    for gizli in (SERI, SAAT_DILIMI, SEHIR, "ali_dreame", HARITA_ANAHTARI,
                  ZAMANLAMA, "T3pl",
                  sahte.CIHAZ_NO, sahte.KULLANICI_NO, sahte.ERISIM,
                  sahte.YENILEME):
        assert gizli not in ham, gizli
        assert gizli not in ekran, gizli
    # ... ama "var, turu su, uzunlugu su" bilgisi durur
    assert _satir(dokum, "4.14") == {
        "kimlik": "4.14", "anahtar": "seri_no", "etiket": "Seri numarası",
        "kanit": "R, T", "kod": 0, "tur": "str", "uzunluk": len(SERI)}
    harita = _satir(dokum, "6.8")
    assert harita["uzunluk"] > 20 and "deger" not in harita
    assert harita["alanlar"] == ["md5", "object_name"]
    assert harita["dosya_var"] is True and harita["sifreli"] is True
    # adsiz ozellik: kucuk sayi yazilir, buyuk sayi ve metin yazilmaz
    assert _satir(dokum, "28.43")["deger"] == 1
    assert _satir(dokum, "27.56")["deger"] == 6400
    assert "deger" not in _satir(dokum, "12.5")
    assert "deger" not in _satir(dokum, "7.7")


def test_degerin_icinde_cihaz_numarasi_gecerse_yildizlanir(bulut, tmp_path):
    bulut.ozellikler[(4, 18)] = "ariza-%s" % sahte.CIHAZ_NO
    _kur()
    kod, dokum, ekran, cikti = _calistir(tmp_path)
    assert sahte.CIHAZ_NO not in cikti.read_text()
    assert _satir(dokum, "4.18")["deger"] == "ariza-***"


def test_cevrimdisi_supurgede_yarim_dokum_ve_hata_kodu(bulut, tmp_path):
    bulut.komut_yaniti = (200, {"code": 80001, "msg": "device offline"})
    _kur()
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 1 and dokum["tamam"] is False
    assert dokum["ozellikler"] == []
    assert dokum["hatalar"][0]["hata"] == "CihazCevrimdisi"
    assert "yarıda kaldı" in ekran and "YARIM" in ekran
    assert len(bulut.komutlar()) == 1       # israr etmez


def test_bir_parti_bozulursa_digerleri_yine_okunur(bulut, tmp_path,
                                                   monkeypatch):
    gercek = dreame.DreamehomeSupurge._ozellikleri_oku
    sayac = {"n": 0}

    def oku(self, istek):
        sayac["n"] += 1
        if sayac["n"] == 2:
            raise dreamehome.SunucuReddi("Dreame bulutu komutu geri çevirdi")
        return gercek(self, istek)
    monkeypatch.setattr(dreame.DreamehomeSupurge, "_ozellikleri_oku", oku)
    _kur()
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 1 and dokum["tamam"] is False
    hata, = dokum["hatalar"]
    assert hata["parti"] == 1 and hata["hata"] == "SunucuReddi"
    assert dokum["ozet"]["soruldu"] == dokum["ozet"]["istenen"] - len(
        hata["ozellikler"])
    assert _satir(dokum, "2.1")["deger"] == 13


def test_ust_uste_bozulan_isteklerde_birakir(bulut, tmp_path, monkeypatch):
    def oku(self, istek):
        raise dreamehome.YanitYok("onay gelmedi")
    cagri = []
    monkeypatch.setattr(dreame.DreamehomeSupurge, "_ozellikleri_oku",
                        lambda self, istek: (cagri.append(1), oku(self,
                                                                  istek)))
    _kur()
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 1 and dokum["tamam"] is False
    assert len(cagri) == dreame_dokum.UST_USTE_HATA
    assert len(dokum["hatalar"]) == dreame_dokum.UST_USTE_HATA
    assert "yarıda kaldı" in ekran


def test_oturum_yoksa_giris_komutunu_soyler_ve_buluta_gitmez(bulut,
                                                             tmp_path):
    _kur(oturum=False)
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 1 and "ev.arac.dreame_giris" in ekran
    assert bulut.istekler == []
    assert dokum["hatalar"] == [{"parti": 0, "hata": "oturum_dustu"}]


def test_supurge_secimi(bulut, tmp_path):
    _kur(cihazlar={"lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                             "surucu": "wiz", "adres": "192.0.2.9"}})
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 2 and dokum is None and "Dreamehome süpürgesi yok" in ekran
    supurge = {"ad": "Süpürge", "oda": "mutfak", "tur": "supurge",
               "surucu": "dreame", "baglanti": "dreamehome", "model": MODEL}
    _kur(cihazlar={"alt_kat": dict(supurge), "ust_kat": dict(supurge)})
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 2 and "--cihaz alt_kat | ust_kat" in ekran
    kod, dokum, ekran, _ = _calistir(tmp_path, cihaz="olmayan")
    assert kod == 2 and "kayıtlı bir Dreamehome süpürgesi değil" in ekran
    assert bulut.istekler == []
    kod, dokum, ekran, _ = _calistir(tmp_path, cihaz="ust_kat")
    assert kod == 0 and dokum["cihaz"] == "ust_kat"


def test_yerel_supurge_dokumde_secilmez(bulut, tmp_path):
    _kur(cihazlar={"supurge": {
        "ad": "Süpürge", "oda": "mutfak", "tur": "supurge",
        "surucu": "dreame", "adres": "192.0.2.7", "token_adi": "t",
        "model": "dreame.vacuum.r2228o"}})
    kod, dokum, ekran, _ = _calistir(tmp_path)
    assert kod == 2 and bulut.istekler == []


def test_tablo_buluta_gitmeden_basilir(bulut, capsys):
    assert dreame_dokum.main(["--tablo"]) == 0
    cikti = capsys.readouterr().out
    assert bulut.istekler == []
    assert "4.4     oku/yaz (b) ayar" in cikti and "Emiş gücü" in cikti
    assert "0=sessiz, 1=standart, 2=güçlü, 3=turbo" in cikti
    assert "SmartHost" in cikti and "CleanGenius" in cikti
    assert "4.4      (c) hareket/su/ses  İstasyon işi" in cikti
    assert "bu projede YAPILMAZ" in cikti


def test_gecersiz_cihaz_adi_reddedilir(bulut, capsys):
    assert dreame_dokum.main(["--cihaz", "../x"]) == 2
    assert bulut.istekler == []
