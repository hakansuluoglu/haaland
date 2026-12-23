"""Oda listesi: harita cozme (dreame_harita), dosya indirme kapisi
(dreamehome.dosya_*), salt-okuma arac (ev.arac.dreame_odalar) — sahte
bulut ve sahte harita dosyasi; gercek ag YOK, gercek harita YOK."""
import base64
import io
import json
import stat
import time
import urllib.error
import zlib

import pytest

from ev import kayit
from ev.arac import dreame_odalar
from ev.suruculer import dreame, dreame_harita, dreamehome
from ev.tests import dreame_sahte as sahte
from ev.tests.dreame_sahte import (CIHAZ_NO, ERISIM, HARITA_ANAHTARI,
                                   HARITA_DOSYASI, HARITA_IV, HARITA_SIRLARI,
                                   IMZA, MODEL, MODEL_L20, YENILEME)

CIHAZ = {"ad": "Süpürge", "oda": "mutfak", "tur": "supurge",
         "surucu": "dreame", "baglanti": "dreamehome", "model": MODEL_L20,
         "takma_adlar": []}
BEKLENEN = [
    {"no": 1, "ad": "Salon", "ad_kaynagi": "tur", "tur": 1},
    {"no": 2, "ad": "Çalışma", "ad_kaynagi": "kullanici", "tur": None},
    {"no": 3, "ad": "Mutfak", "ad_kaynagi": "kullanici", "tur": 4},
    {"no": 4, "ad": "Oda 4", "ad_kaynagi": "numara", "tur": None},
]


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
    b = sahte.haritali_bulut(sahte.SahteBulut())
    monkeypatch.setattr(dreamehome, "http_istek", b)
    monkeypatch.setattr(dreamehome, "_ham_indir", b.indir)
    return b


def _oturum():
    return {"erisim": ERISIM, "yenileme": YENILEME,
            "bitis": int(time.time() + 7200), "kullanici_no": "U1",
            "bolge": "eu", "ulke": "TR", "dil": "tr", "kiraci": "000000",
            "an": 1}


@pytest.fixture
def ev(tmp_path):
    """Gecici cihazlar.json + gizli.json -> calistir() argumanlari."""
    cihaz_dosya = tmp_path / "cihazlar.json"
    cihaz_dosya.write_text(json.dumps({"supurge": CIHAZ}), encoding="utf-8")
    kayit.GIZLI_DOSYA.write_text(
        json.dumps({"dreame_oturum": _oturum()}), encoding="utf-8")
    return {"cihaz_dosya": cihaz_dosya, "gizli_dosya": kayit.GIZLI_DOSYA,
            "cikti": tmp_path / "durum" / "dreame_odalar.json"}


def _calistir(ev, **ek):
    satirlar = []
    kod = dreame_odalar.calistir(yaz=satirlar.append, **dict(ev, **ek))
    return kod, "\n".join(satirlar)


def _sizinti_yok(metin):
    for sir in HARITA_SIRLARI + sahte.SIRLAR + sahte.KIMLIKLER + ("U1",):
        assert sir not in metin, sir
    for iz in ("nei_id", "roomID", "material", "robot", "object_name",
               "md5", "Signature", "aliyuncs.com/", "mapstr"):
        assert iz not in metin, iz


# --- harita cozme ---

def test_yuk_bilgisi_duz_ve_dolgusuz():
    for dolgusuz in (False, True):
        yuk = sahte.harita_yuku(sahte.EV_ODALARI, dolgusuz=dolgusuz)
        bilgi = dreame_harita.yuk_bilgisi(yuk)
        assert dreame_harita.odalar(bilgi) == BEKLENEN


def test_yuk_bilgisi_sifreli():
    yuk = sahte.harita_yuku(sahte.EV_ODALARI, anahtar=HARITA_ANAHTARI)
    assert "," in yuk
    bilgi = dreame_harita.yuk_bilgisi(yuk, HARITA_IV)
    assert dreame_harita.odalar(bilgi) == BEKLENEN
    # anahtar dosya adiyla geldiyse (yukun kendi ",anahtar"i yok)
    govde = yuk.split(",")[0]
    assert dreame_harita.odalar(dreame_harita.yuk_bilgisi(
        govde, HARITA_IV, HARITA_ANAHTARI)) == BEKLENEN


@pytest.mark.parametrize("iv,anahtar,parca", [
    (None, None, "IV bilinmiyor"), ("kisa", None, "IV bilinmiyor"),
    ("X" * 16, None, ("çözülemedi", "açılamadı")),
    (HARITA_IV, "yanlis-anahtar", ("çözülemedi", "açılamadı")),
])
def test_sifre_cozulemezse_anlasilir_hata(iv, anahtar, parca):
    yuk = sahte.harita_yuku(sahte.EV_ODALARI, anahtar=HARITA_ANAHTARI)
    if anahtar:
        yuk = yuk.split(",")[0] + "," + anahtar
    with pytest.raises(dreame_harita.HaritaHatasi) as hata:
        dreame_harita.yuk_bilgisi(yuk, iv)
    parcalar = (parca,) if isinstance(parca, str) else parca
    assert any(p in str(hata.value) for p in parcalar)
    assert HARITA_ANAHTARI not in str(hata.value)


def _yuk(ham):
    return base64.b64encode(zlib.compress(ham)).decode()


@pytest.mark.parametrize("yuk,parca", [
    ("", "boş"), (None, "boş"), ("ab", "boş"),
    ("!!!gecersiz!!!", "base64"),
    (base64.b64encode(b"zlib degil").decode(), "açılamadı"),
    (_yuk(b"\x00" * 10), "başlık eksik"),
    (_yuk(b"\x00" * 27), "oda bilgisi bölümü yok"),
    (_yuk(b"\x00" * 27 + b"json degil"), "okunamadı"),
    (_yuk(b"\x00" * 27 + b"[1, 2]"), "okunamadı"),
    (_yuk(b"\x00" * 19 + b"\xff\xff\xff\xff" + b"\x00" * 4 + b"{}"),
     "oda bilgisi bölümü yok"),
])
def test_bozuk_yuk_anlasilir_hata_icerik_sizmaz(yuk, parca):
    with pytest.raises(dreame_harita.HaritaHatasi) as hata:
        dreame_harita.yuk_bilgisi(yuk)
    assert parca in str(hata.value)
    assert "gecersiz" not in str(hata.value)


def test_zlib_acma_sinirli(monkeypatch):
    monkeypatch.setattr(dreame_harita, "ACIK_SINIRI", 1000)
    bomba = _yuk(b"\x00" * 27 + b" " * 100000 + b"{}")
    with pytest.raises(dreame_harita.HaritaHatasi, match="büyük"):
        dreame_harita.yuk_bilgisi(bomba)


def test_oda_adlari_kurali():
    o = sahte.oda
    odalar = dreame_harita.odalar({"seg_inf": {
        "1": o("Salon", 1),                 # kullanici adi turden once
        "2": o(tur=6), "3": o(tur=6, sira=1),   # Banyo, Banyo 2 (index)
        "4": o(tur=6),                      # ayni ad: numaralanir -> Banyo 3
        "5": o(tur=99), "6": o(tur=0),      # bilinmeyen / 0 tur: adsiz
        "7": o("  Çocuk\todası\n "),        # bosluklar toplanir
        "8": o("x" * 100),                  # uzun ad kirpilir
        "9": o("salon"),                    # buyuk/kucuk farki: yine tekil
    }})
    assert [(x["no"], x["ad"]) for x in odalar] == [
        (1, "Salon"), (2, "Banyo"), (3, "Banyo 2"), (4, "Banyo 3"),
        (5, "Oda 5"), (6, "Oda 6"), (7, "Çocuk odası"), (8, "x" * 40),
        (9, "salon 2")]
    assert len({x["ad"].casefold() for x in odalar}) == len(odalar)
    # yalniz dort alan: koordinat / komsuluk / zemin disari cikmaz
    assert all(set(x) == {"no", "ad", "ad_kaynagi", "tur"} for x in odalar)


def test_oda_listesi_bozuk_kayitlari_atlar():
    o = sahte.oda
    assert dreame_harita.odalar({}) == []
    assert dreame_harita.odalar({"seg_inf": [1, 2]}) == []
    odalar = dreame_harita.odalar({"seg_inf": {
        "0": o("sifir"), "64": o("buyuk"), "x": o("harf"), "2": "metin",
        "3": {"name": "%%% base64 degil"}, "4": {"name": 5, "type": "4"},
        "5": {"name": base64.b64encode(b"\xff\xfe").decode(), "type": True},
    }})
    assert [(x["no"], x["ad"]) for x in odalar] == [
        (3, "Oda 3"), (4, "Oda 4"), (5, "Oda 5")]


def test_guncel_kayit_secimi():
    y1, y2 = "YUK-BIR", "YUK-IKI"
    dosya = sahte.harita_dosyasi
    # curr_id sayi / metin karisik olabilir: metin olarak karsilastirilir
    assert dreame_harita.guncel_kayit(dosya([(11, y1), (12, y2)], "12")) \
        == {"map": y2}
    assert dreame_harita.guncel_kayit(dosya([("11", y1), (12, y2)], 11)) \
        == {"map": y1}
    assert dreame_harita.guncel_kayit(dosya([(11, y1)])) == {"map": y1}
    # liste degilse dosyanin kendisi tek yuk
    assert dreame_harita.guncel_kayit("duz-yuk,anahtar") == {
        "map": "duz-yuk,anahtar", "sarmasiz": True}
    # yuk ayri dosyadaysa
    sarma = json.dumps({"server": 1, "curr_id": 5, "mapstr": [
        {"id": 5, "rismobj": "ali_dreame/x/y"}]})
    assert dreame_harita.guncel_kayit(sarma) == {"rismobj": "ali_dreame/x/y"}


@pytest.mark.parametrize("dosya,parca", [
    (sahte.harita_dosyasi([(11, "a"), (12, "b")], 99), "hangisinin güncel"),
    (sahte.harita_dosyasi([(11, "a"), (12, "b")]), "hangisinin güncel"),
    (sahte.harita_dosyasi([(11, "a"), (11, "b")], 11), "hangisinin güncel"),
    (sahte.harita_dosyasi([], 1), "kayıtlı harita yok"),
    (b'{"mapstr": [{"id": 1}], "curr_id": 1}', "kayıtlı harita yok"),
    (b'{"baska": 1}', "beklenen biçimde değil"),
    (b'[1, 2]', "beklenen biçimde değil"),
])
def test_guncel_harita_belirsizse_liste_verilmez(dosya, parca):
    with pytest.raises(dreame_harita.HaritaHatasi, match=parca):
        dreame_harita.guncel_kayit(dosya.decode())


def test_nesne_adi():
    f = dreame_harita.nesne_adi
    assert f('{"object_name": "a/b/c", "md5": "x"}') == ("a/b/c", None)
    assert f({"object_name": "a/b/c,ANAHTAR"}) == ("a/b/c", "ANAHTAR")
    for bos in (None, "", "bozuk", "{}", {"object_name": ""}, [1],
                {"object_name": 5}):
        with pytest.raises(dreame_harita.HaritaHatasi, match="kayıtlı harita"):
            f(bos)


def test_iv_tablosu_yalniz_tasshack_satiri_olan_modeller():
    assert dreame_harita.HARITA_IV[MODEL_L20] == HARITA_IV
    assert set(dreame_harita.HARITA_IV) <= set(dreame.MODELLER)
    assert all(len(iv) == 16 for iv in dreame_harita.HARITA_IV.values())


# --- dosya indirme kapisi ---

@pytest.mark.parametrize("url", [
    "https://dreame-harita.oss-ap-southeast-1.aliyuncs.com/a/b?Signature=x",
    "https://depo.example.org:443/a", "https://A.B.Com./x",
    "https://sg.iot.dreame.tech:13267/dosya"])
def test_dosya_sunucusu_kabul(url):
    ad = dreamehome.dosya_sunucusu(url)
    assert ad == ad.lower() and "/" not in ad and "?" not in ad


@pytest.mark.parametrize("url", [
    "http://a.b.com/x", "ftp://a.b.com/x", "https://10.0.0.1/x",
    "https://192.168.1.50/x", "https://2130706433/x", "https://0x7f.1/x",
    "https://a.b.123/x", "https://[::1]/x", "https://[fe80::1]/x",
    "https://localhost/x", "https://evpi/x", "https://evpi.local/x",
    "https://ev.lan/x", "https://x.internal/x", "https://a.b.com:8443/x",
    "https://a.b.com:13267/x", "https://kul:sif" "@a.b.com/x",
    "https://a..b.com/x", "https://a.b.com:99999/x", "https:///x", "", None,
    "https://a_b.com/x", "//a.b.com/x", "https://a.b.com\\@10.0.0.1/x"])
def test_dosya_sunucusu_ret(url):
    with pytest.raises(dreamehome.BulutHatasi) as hata:
        dreamehome.dosya_sunucusu(url)
    assert "beklenmeyen" in str(hata.value)
    assert str(url) not in str(hata.value) or not url


class _SahteYanit(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_ham_indir_depoya_dreame_basligi_yollamaz(monkeypatch):
    istekler = []

    class Acici:
        def open(self, istek, timeout=None):
            istekler.append(istek)
            return _SahteYanit(b"icerik")
    monkeypatch.setattr(dreamehome, "_acici", lambda: Acici())
    url = "https://%s/a/b?Signature=%s" % (sahte.DEPO, IMZA)
    assert dreamehome.dosya_indir(url) == b"icerik"
    (istek,) = istekler
    assert istek.get_method() == "GET" and istek.data is None
    assert istek.full_url == url
    # yalniz User-Agent: belirtec, uygulama kimligi, kiraci, Rlc YOK
    assert [b.lower() for b in dict(istek.header_items())] == ["user-agent"]


def test_gercek_acici_yonlendirme_izlemez():
    # dosya da ayni aciciyla iner (bkz. test_dreamehome: _YonlendirmeYok)
    assert dreamehome._YonlendirmeYok().redirect_request(
        None, None, 302, "Found", {}, "https://baska.example.org/") is None


def test_dosya_indir_boyut_siniri(monkeypatch):
    monkeypatch.setattr(dreamehome, "DOSYA_SINIRI", 10)
    monkeypatch.setattr(dreamehome, "_ham_indir",
                        lambda url, **k: (200, b"x" * 11))
    with pytest.raises(dreamehome.SunucuReddi, match="büyük"):
        dreamehome.dosya_indir("https://a.b.com/x")
    monkeypatch.setattr(dreamehome, "_ham_indir",
                        lambda url, **k: (200, b"x" * 10))
    assert dreamehome.dosya_indir("https://a.b.com/x") == b"x" * 10


@pytest.mark.parametrize("olay,sinif,parca", [
    ((403, b""), dreamehome.SunucuReddi, "HTTP 403"),
    ((404, b""), dreamehome.SunucuReddi, "HTTP 404"),
    ((302, b""), dreamehome.SunucuReddi, "HTTP 302"),
    (urllib.error.URLError(OSError("ag yok")), dreamehome.Ulasilamadi,
     "ulaşılamadı"),
    (TimeoutError(), dreamehome.Ulasilamadi, "ulaşılamadı"),
])
def test_dosya_indir_hatalarinda_adres_sizmaz(monkeypatch, olay, sinif,
                                              parca):
    def indir(url, **k):
        if isinstance(olay, Exception):
            raise olay
        return olay
    monkeypatch.setattr(dreamehome, "_ham_indir", indir)
    url = "https://%s/%s?Signature=%s" % (sahte.DEPO, HARITA_DOSYASI, IMZA)
    with pytest.raises(sinif) as hata:
        dreamehome.dosya_indir(url)
    assert parca in str(hata.value)
    _sizinti_yok(str(hata.value))
    assert sahte.DEPO not in str(hata.value)


def test_dosya_indir_yabanci_adrese_hic_gitmez(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("indirme denenmemeliydi")
    monkeypatch.setattr(dreamehome, "_ham_indir", patla)
    with pytest.raises(dreamehome.BulutHatasi, match="beklenmeyen"):
        dreamehome.dosya_indir("https://192.168.1.51/harita")


def test_dosya_adresi_govde_bicimleri(bulut):
    adres = dreamehome.dosya_adresi(_oturum(), CIHAZ_NO, MODEL_L20,
                                    HARITA_DOSYASI, "T")
    assert adres.startswith("https://" + sahte.DEPO) and IMZA in adres
    govde = bulut.gecen("getDownloadUrl")[0]["json"]
    assert {k: v for k, v in govde.items()
            if k not in ("sign", "timestamp")} == {
        "did": CIHAZ_NO, "model": MODEL_L20, "filename": HARITA_DOSYASI,
        "region": "eu"}
    # B bicimi: uid + country, dosya adinin basindaki "/" atilir
    dreamehome.dosya_adresi(_oturum(), CIHAZ_NO, MODEL_L20,
                            "/" + HARITA_DOSYASI, "B")
    govde = bulut.gecen("getDownloadUrl")[1]["json"]
    assert {k: v for k, v in govde.items()
            if k not in ("sign", "timestamp")} == {
        "did": CIHAZ_NO, "uid": "U1", "model": MODEL_L20,
        "filename": HARITA_DOSYASI, "country": "TR"}
    assert bulut.adres_istekleri == [("T", HARITA_DOSYASI),
                                     ("B", HARITA_DOSYASI)]
    with pytest.raises(ValueError):
        dreamehome.dosya_adresi(_oturum(), CIHAZ_NO, MODEL_L20, "x", "Z")


def test_dosya_adresi_nesne_bicimi_ve_retler(bulut):
    bulut.adres_nesne = True
    assert IMZA in dreamehome.dosya_adresi(_oturum(), CIHAZ_NO, MODEL_L20,
                                           HARITA_DOSYASI)
    for yanit in ({"code": 0, "data": ""}, {"code": 0, "data": None},
                  {"code": 0, "data": {"url": 5}}, {"code": 0, "data": [1]},
                  {"code": 10007, "msg": "param error " + HARITA_DOSYASI},
                  {"code": 1, "data": "https://a.b.com/x"}):
        bulut.adres_yaniti = yanit
        with pytest.raises(dreamehome.SunucuReddi) as hata:
            dreamehome.dosya_adresi(_oturum(), CIHAZ_NO, MODEL_L20,
                                    HARITA_DOSYASI)
        assert "adresini vermedi" in str(hata.value)
        _sizinti_yok(str(hata.value))
    bulut.adres_yaniti = None
    bulut.yetki_reddi = 1
    with pytest.raises(dreamehome.YetkiReddi):
        dreamehome.dosya_adresi(_oturum(), CIHAZ_NO, MODEL_L20,
                                HARITA_DOSYASI)


# --- arac ---

def test_arac_oda_listesini_basar_ve_yalniz_onu_yazar(bulut, ev, tmp_path):
    kod, cikti = _calistir(ev)
    assert kod == 0
    for satir in (" 1  Salon  (hazır tür adı)", " 2  Çalışma", " 3  Mutfak",
                  " 4  Oda 4  (adsız)", "Harita sunucusu: " + sahte.DEPO):
        assert satir in cikti
    dosya = ev["cikti"].read_text(encoding="utf-8")
    yazilan = json.loads(dosya)
    assert yazilan["odalar"] == BEKLENEN and yazilan["tamam"] is True
    assert set(yazilan) == {"surum", "an", "cihaz", "model", "tamam",
                            "adres_bicimi", "harita_sunucusu", "odalar",
                            "hata"}
    assert (yazilan["adres_bicimi"], yazilan["harita_sunucusu"]) == (
        "T", sahte.DEPO)
    _sizinti_yok(dosya)
    _sizinti_yok(cikti)
    assert stat.S_IMODE(ev["cikti"].stat().st_mode) == 0o600
    # diske baska hicbir sey yazilmadi (ham harita yok)
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == [
        "cihazlar.json", "dreame_odalar.json", "gizli.json"]


def test_arac_yalniz_okur(bulut, ev):
    assert _calistir(ev)[0] == 0
    komutlar = bulut.komutlar()
    assert [k["method"] for k in komutlar] == ["get_properties"]
    assert [(p["siid"], p["piid"]) for p in komutlar[0]["params"]] == [(6, 8)]
    assert bulut.yazilanlar == [] and bulut.eylemler() == []
    assert bulut.adres_istekleri == [("T", HARITA_DOSYASI)]
    assert bulut.indirilenler == [HARITA_DOSYASI]


def test_arac_kayit_blogu_surucuye_oldugu_gibi_girer(bulut, ev):
    kod, cikti = _calistir(ev)
    satir = [s for s in cikti.splitlines() if s.strip().startswith(
        '"odalar": ')][0]
    blok = json.loads("{" + satir + "}")
    assert blok == {"odalar": {"Salon": 1, "Çalışma": 2, "Mutfak": 3,
                               "Oda 4": 4}}
    s = dreame.DreameSupurge(dict(CIHAZ, **blok),
                             {"dreame_oturum": _oturum()})
    assert s.oda_temizle("mutfağı") == "oda temizliği: Mutfak"
    assert json.loads(bulut.eylemler()[0][1][1]["value"]) == {
        "selects": [[3, 1, 2, 3, 1]]}


def test_arac_ikinci_govde_bicimine_duser(bulut, ev):
    bulut.dosya_bicimleri = ("B",)
    kod, cikti = _calistir(ev)
    assert kod == 0 and "adres biçimi T olmadı" in cikti
    assert json.loads(ev["cikti"].read_text())["adres_bicimi"] == "B"
    assert [b for b, _ in bulut.adres_istekleri] == ["T", "B"]
    _sizinti_yok(cikti)


def test_arac_indirme_olmazsa_ikinci_bicimi_dener_sonra_birakir(bulut, ev):
    bulut.indirme_durumu[HARITA_DOSYASI] = 403
    kod, cikti = _calistir(ev)
    assert kod == 1 and "Oda listesi alınamadı" in cikti
    assert "HTTP 403" in cikti
    assert [b for b, _ in bulut.adres_istekleri] == ["T", "B"]
    assert len(bulut.indirilenler) == 2         # en cok iki deneme
    yazilan = json.loads(ev["cikti"].read_text())
    assert yazilan["tamam"] is False and yazilan["odalar"] == []
    assert yazilan["hata"] == "SunucuReddi"
    _sizinti_yok(cikti)
    _sizinti_yok(ev["cikti"].read_text())


def test_arac_sifreli_harita(bulut, ev):
    yuk = sahte.harita_yuku(sahte.EV_ODALARI, anahtar=HARITA_ANAHTARI)
    bulut.dosyalar[HARITA_DOSYASI] = sahte.harita_dosyasi([(7, yuk)], 7)
    kod, cikti = _calistir(ev)
    assert kod == 0 and " 3  Mutfak" in cikti
    _sizinti_yok(cikti)


def test_arac_sarmasiz_dosyada_anahtar_dosya_adindan(bulut, ev):
    yuk = sahte.harita_yuku(sahte.EV_ODALARI, anahtar=HARITA_ANAHTARI)
    bulut.dosyalar[HARITA_DOSYASI] = yuk.split(",")[0].encode()
    bulut.ozellikler[(6, 8)] = json.dumps(
        {"object_name": HARITA_DOSYASI + "," + HARITA_ANAHTARI})
    kod, cikti = _calistir(ev)
    assert kod == 0 and " 3  Mutfak" in cikti
    assert bulut.adres_istekleri == [("T", HARITA_DOSYASI)]  # anahtarsiz ad
    _sizinti_yok(cikti)


def test_arac_iv_bilinmeyen_modelde_sifreli_harita(bulut, ev):
    bulut.kayitlar = {"eu": [dict(sahte.SUPURGE)]}
    ev["cihaz_dosya"].write_text(json.dumps(
        {"supurge": dict(CIHAZ, model=MODEL)}), encoding="utf-8")
    yuk = sahte.harita_yuku(sahte.EV_ODALARI, anahtar=HARITA_ANAHTARI)
    bulut.dosyalar[HARITA_DOSYASI] = sahte.harita_dosyasi([(7, yuk)], 7)
    kod, cikti = _calistir(ev)
    assert kod == 1 and "IV bilinmiyor" in cikti
    # sifresiz harita ayni modelde okunur
    bulut.dosyalar[HARITA_DOSYASI] = sahte.harita_dosyasi(
        [(7, sahte.harita_yuku(sahte.EV_ODALARI))], 7)
    assert _calistir(ev)[0] == 0


def test_arac_yuk_ayri_dosyadaysa_onu_da_indirir(bulut, ev):
    ikinci = "ali_dreame/2026/01/01/AB12CD34/%s_rism.bin" % CIHAZ_NO
    bulut.dosyalar[ikinci] = sahte.harita_yuku(sahte.EV_ODALARI).encode()
    bulut.dosyalar[HARITA_DOSYASI] = json.dumps({
        "server": 1, "curr_id": 3,
        "mapstr": [{"id": 3, "rismobj": ikinci}]}).encode()
    kod, cikti = _calistir(ev)
    assert kod == 0 and " 3  Mutfak" in cikti
    assert bulut.indirilenler == [HARITA_DOSYASI, ikinci]
    _sizinti_yok(cikti)
    assert ikinci not in cikti and ikinci not in ev["cikti"].read_text()


def test_arac_baska_katin_odalarini_listelemez(bulut, ev):
    bulut.dosyalar[HARITA_DOSYASI] = sahte.harita_dosyasi(
        [(1, sahte.harita_yuku(sahte.EV_ODALARI)),
         (2, sahte.harita_yuku({"9": sahte.oda("Çatı")}))], 5)
    kod, cikti = _calistir(ev)
    assert kod == 1 and "hangisinin güncel" in cikti
    assert "Mutfak" not in cikti and "Çatı" not in cikti
    assert json.loads(ev["cikti"].read_text())["odalar"] == []


@pytest.mark.parametrize("hazirla,parca", [
    (lambda b: b.ozellikler.pop((6, 8)) and b.__setattr__("eksik_kodu", -1),
     "6.8 okunamadı"),
    (lambda b: b.ozellikler.__setitem__((6, 8), ""), "kayıtlı harita"),
    (lambda b: b.dosyalar.__setitem__(HARITA_DOSYASI, b"\xff\xfe bozuk"),
     "base64"),
    (lambda b: b.dosyalar.__setitem__(
        HARITA_DOSYASI, sahte.harita_dosyasi(
            [(1, sahte.harita_yuku(None))], 1)), "oda bilgisi yok"),
    (lambda b: b.__setattr__("adres_yaniti", {
        "code": 0, "data": "https://192.168.1.51/harita"}), "beklenmeyen"),
    (lambda b: b.__setattr__("ag_yok", True), "ulaşılamadı"),
    (lambda b: b.__setattr__("komut_yaniti", (200, {"code": 80001})),
     "çevrimdışı"),
])
def test_arac_hata_yollari(bulut, ev, hazirla, parca):
    hazirla(bulut)
    kod, cikti = _calistir(ev)
    assert kod == 1 and parca in cikti
    _sizinti_yok(cikti)
    assert bulut.yazilanlar == [] and bulut.eylemler() == []
    if "192.168" in parca or parca == "beklenmeyen":
        assert bulut.indirilenler == []


def test_arac_oturum_yoksa_girisi_soyler(bulut, ev):
    kayit.GIZLI_DOSYA.write_text("{}", encoding="utf-8")
    kod, cikti = _calistir(ev)
    assert kod == 1 and "dreame_giris" in cikti
    assert json.loads(ev["cikti"].read_text())["hata"] == "oturum_dustu"


def test_arac_belirtec_reddedilirse_bir_kez_yeniler(bulut, ev):
    # 6.8 okumasi gecerli; adres isteginde 401 -> yenile, yeniden iste
    gercek = bulut._dosya_adresi
    sayac = []

    def once_ret(istek):
        sayac.append(1)
        if len(sayac) == 1:
            return 401, {"code": 401, "msg": "token expired"}
        return gercek(istek)
    bulut._dosya_adresi = once_ret
    kod, cikti = _calistir(ev)
    assert kod == 0 and len(sayac) == 2
    _sizinti_yok(cikti)
    _sizinti_yok(ev["cikti"].read_text())


def test_arac_supurge_secimi(bulut, ev):
    ev["cihaz_dosya"].write_text(json.dumps({
        "yerel": {"ad": "Y", "tur": "supurge", "surucu": "dreame",
                  "adres": "10.0.0.9", "token_adi": "t",
                  "model": "dreame.vacuum.r2228o", "oda": "x",
                  "takma_adlar": []}}), encoding="utf-8")
    kod, cikti = _calistir(ev)
    assert kod == 2 and "Dreamehome süpürgesi yok" in cikti
    assert bulut.istekler == [] and not ev["cikti"].exists()
    assert dreame_odalar.main(["--cihaz", "../x"]) == 2


def test_tek_harita_curr_id_tutmasa_da_secilir():
    # Gercek L20 Ultra: listede tek harita, curr_id o kaydin id'siyle tutmuyor.
    sarma = json.dumps({"curr_id": 99, "mapstr": [{"id": 1, "map": "yuk"}]})
    assert dreame_harita.guncel_kayit(sarma) == {"map": "yuk"}


def test_iki_haritada_curr_id_tutmazsa_secilmez():
    sarma = json.dumps({"curr_id": 99, "mapstr": [{"id": 1, "map": "a"},
                                                  {"id": 2, "map": "b"}]})
    with pytest.raises(dreame_harita.HaritaHatasi):
        dreame_harita.guncel_kayit(sarma)


def test_tek_yuklu_kayit_ama_listede_baska_kayit_varsa_secilmez():
    # Yuku olmayan ikinci kayit baska bir kat olabilir: tahmin edilmez.
    sarma = json.dumps({"curr_id": 2, "mapstr": [{"id": 1, "map": "a"},
                                                 {"id": 2}]})
    with pytest.raises(dreame_harita.HaritaHatasi):
        dreame_harita.guncel_kayit(sarma)
