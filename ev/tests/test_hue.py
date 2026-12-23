"""Hue surucusu — sahte tasimayla (hue.http_istek), gercek ag YOK."""
import ssl

import pytest

from ev import isik, surucu
from ev.suruculer import hue

ANAHTAR = "GIZLI-uygulama-anahtari-0123456789"
ISIK_ID = "3f2a1b0c-1111-2222-3333-444455556666"
KOPRU = "001788fffe123456"
CIHAZ = {"ad": "Koltuk lambası", "oda": "salon", "tur": "isik",
         "surucu": "hue", "adres": "192.0.2.10", "hue_id": ISIK_ID,
         "kopru_kimligi": KOPRU, "takma_adlar": []}
GIZLI = {"hue_anahtar": ANAHTAR}
YOL = "/clip/v2/resource/light/" + ISIK_ID


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    """Sahtelenmemis bir yol gercek aga cikmasin: baglanti denemesi patlar."""
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("http.client.HTTPSConnection.connect", patla)
    monkeypatch.setattr("socket.create_connection", patla)


def _kur(monkeypatch, yanitlar=None, cihaz=None):
    """yanitlar: sirayla donecek (kod, govde) listesi; biterse sonuncusu."""
    yanitlar = list(yanitlar or [(200, {"errors": [], "data": []})])
    gidenler = []

    def sahte_http(adres, yontem, yol, govde=None, anahtar=None,
                   kopru_kimligi=None, dogrula=True):
        gidenler.append({"adres": adres, "yontem": yontem, "yol": yol,
                         "govde": govde, "anahtar": anahtar,
                         "kopru_kimligi": kopru_kimligi, "dogrula": dogrula})
        return yanitlar.pop(0) if len(yanitlar) > 1 else yanitlar[0]

    monkeypatch.setattr(hue, "http_istek", sahte_http)
    monkeypatch.setattr(hue.time, "sleep", lambda sn: None)
    return hue.HueSurucu(cihaz or CIHAZ, GIZLI), gidenler


def _isik(acik=True, parlaklik=80.0):
    kaynak = {"id": ISIK_ID, "type": "light", "on": {"on": acik},
              "metadata": {"name": "Koltuk lambası"}}
    if parlaklik is not None:
        kaynak["dimming"] = {"brightness": parlaklik, "min_dim_level": 2.0}
    return (200, {"errors": [], "data": [kaynak]})


# --- eylemler -> CLIP v2 istekleri ---

def test_ac_dogru_istek(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.ac()
    assert gidenler == [{"adres": "192.0.2.10", "yontem": "PUT", "yol": YOL,
                         "govde": {"on": {"on": True}}, "anahtar": ANAHTAR,
                         "kopru_kimligi": KOPRU, "dogrula": True}]


def test_kapat_dogru_istek(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    s.kapat()
    assert gidenler[0]["yontem"] == "PUT" and gidenler[0]["yol"] == YOL
    assert gidenler[0]["govde"] == {"on": {"on": False}}


def test_parlaklik_yuzdeyi_gonderir_ve_isigi_acar(monkeypatch):
    # Kapali isikta yalniz "dimming" gorunur bir sey yapmaz; "yuzde 30 yap"
    # diyen kullanici isigin yanmasini bekler (WiZ de boyle davranir).
    s, gidenler = _kur(monkeypatch)
    s.parlaklik(30)
    assert gidenler[0]["govde"] == {"on": {"on": True},
                                    "dimming": {"brightness": 30}}


def test_parlaklik_sinirlanir(monkeypatch):
    # Hue'da 0 "en dusuk" demek, kapatmaz; 1-100'e sikistiriyoruz.
    s, gidenler = _kur(monkeypatch)
    s.parlaklik(0)
    s.parlaklik(250)
    s.parlaklik("40")  # sesli komut/HTTP metin de gonderebilir
    assert [g["govde"]["dimming"]["brightness"] for g in gidenler] == [
        1, 100, 40]


def test_durum_isik(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_isik(acik=True, parlaklik=79.6)])
    assert s.durum() == {"acik": True, "parlaklik": 80,
                         "renk": None, "renk_sicakligi": None}
    assert gidenler[0]["yontem"] == "GET" and gidenler[0]["yol"] == YOL
    assert gidenler[0]["govde"] is None


def test_durum_kapali_ve_cok_kisik(monkeypatch):
    # 0.4 gibi kesirler 0'a yuvarlanmasin: diger isik suruculeri 1-100 verir.
    s, _ = _kur(monkeypatch, [_isik(acik=False, parlaklik=0.4)])
    assert s.durum() == {"acik": False, "parlaklik": 1,
                         "renk": None, "renk_sicakligi": None}


def test_durum_kisilamayan_isik(monkeypatch):
    s, _ = _kur(monkeypatch, [_isik(acik=True, parlaklik=None)])
    assert s.durum() == {"acik": True, "parlaklik": None,
                         "renk": None, "renk_sicakligi": None}


def test_oda_grubu_grouped_light_yolunu_kullanir(monkeypatch):
    cihaz = dict(CIHAZ, hue_tur="grouped_light")
    s, gidenler = _kur(monkeypatch, cihaz=cihaz)
    s.kapat()
    assert gidenler[0]["yol"] == "/clip/v2/resource/grouped_light/" + ISIK_ID


def test_kimlik_yola_guvenle_girer(monkeypatch):
    # Elle yazilan hue_id yolu bozamasin (bosluk, /, ? ...).
    s, gidenler = _kur(monkeypatch, cihaz=dict(CIHAZ, hue_id="a/b?c d"))
    s.ac()
    assert gidenler[0]["yol"] == "/clip/v2/resource/light/a%2Fb%3Fc%20d"


def test_anahtar_adi_ve_kopru_kimligi_secenekli(monkeypatch):
    cihaz = {k: v for k, v in CIHAZ.items() if k != "kopru_kimligi"}
    cihaz["anahtar_adi"] = "hue_anahtar_ust_kat"
    gidenler = []
    monkeypatch.setattr(
        hue, "http_istek",
        lambda *a, **k: gidenler.append(k) or (200, {"errors": [],
                                                      "data": []}))
    hue.HueSurucu(cihaz, {"hue_anahtar_ust_kat": "IKINCI"}).ac()
    assert gidenler[0]["anahtar"] == "IKINCI"
    assert gidenler[0]["kopru_kimligi"] is None


def test_tls_dogrulama_yalniz_acikca_kapatilir(monkeypatch):
    s, gidenler = _kur(monkeypatch, cihaz=dict(CIHAZ, tls_dogrulama=False))
    s.ac()
    assert gidenler[0]["dogrula"] is False
    # yanlis yazilmis/bos deger dogrulamayi KAPATMAZ
    for deger in (None, 0, "", "hayir"):
        s, gidenler = _kur(monkeypatch,
                           cihaz=dict(CIHAZ, tls_dogrulama=deger))
        s.ac()
        assert gidenler[0]["dogrula"] is True


# --- sozlesme ---

def test_eylem_listesi_diger_isiklarla_ayni():
    from ev.suruculer import wiz, yeelight
    adlar = lambda s: [e["ad"] for e in surucu.eylem_listesi(s)]
    h = hue.HueSurucu(CIHAZ, GIZLI)
    w = wiz.WizSurucu(dict(CIHAZ, surucu="wiz"), {})
    y = yeelight.YeelightSurucu(dict(CIHAZ, surucu="yeelight"), {})
    assert adlar(h) == adlar(w) == adlar(y) == [
        "ac", "durum", "kapat", "parlaklik", "parlaklik_kis",
        "parlaklik_yukselt", "renk", "renk_sicakligi"]
    assert {e["ad"]: e["deger"] for e in surucu.eylem_listesi(h)} == {
        "ac": False, "durum": False, "kapat": False, "parlaklik": True,
        "parlaklik_kis": False, "parlaklik_yukselt": False, "renk": True,
        "renk_sicakligi": True}


def test_surucu_kayitli_ve_eylem_cevirisi(monkeypatch):
    s, gidenler = _kur(monkeypatch)
    nesneler = surucu.olustur({"x": CIHAZ}, GIZLI)
    assert isinstance(nesneler["x"], hue.HueSurucu)
    s.eylem("parlaklik", 55)
    assert gidenler[0]["govde"]["dimming"] == {"brightness": 55}


@pytest.mark.parametrize("eksik", ["adres", "hue_id"])
def test_eksik_alan_kurulusta_soylenir(eksik):
    cihaz = {k: v for k, v in CIHAZ.items() if k != eksik}
    with pytest.raises(ValueError) as bilgi:
        hue.HueSurucu(cihaz, GIZLI)
    assert eksik in str(bilgi.value)


def test_bilinmeyen_hue_tur_reddedilir():
    with pytest.raises(ValueError):
        hue.HueSurucu(dict(CIHAZ, hue_tur="room"), GIZLI)


def test_anahtar_yoksa_eslestirme_araci_soylenir():
    with pytest.raises(ValueError) as bilgi:
        hue.HueSurucu(CIHAZ, {})
    assert "ev.arac.hue_esle" in str(bilgi.value)


# --- hata yanitlari ---

def test_403_yetki_hatasi_ve_anahtar_sizmaz(monkeypatch):
    s, _ = _kur(monkeypatch, [(403, None)])
    with pytest.raises(hue.HueYetkiHatasi) as bilgi:
        s.ac()
    assert "ev.arac.hue_esle" in str(bilgi.value)
    assert ANAHTAR not in str(bilgi.value)


def test_404_isik_bulunamadi(monkeypatch):
    s, _ = _kur(monkeypatch, [(404, {"errors": [
        {"description": "resource not found"}], "data": []})])
    with pytest.raises(hue.HueHatasi) as bilgi:
        s.durum()
    assert "hue_id" in str(bilgi.value)


def test_hata_dizisi_exception_olur(monkeypatch):
    # 207: istek kismen islendi ama kopru hata bildirdi (orn. fisi cekik
    # ampul) — sessizce yutulursa "actim" yalani cikar.
    s, _ = _kur(monkeypatch, [(207, {"errors": [{"description":
        "device (light) has communication issues, command (.on) may not "
        "have effect"}], "data": [{"rid": ISIK_ID, "rtype": "light"}]})])
    with pytest.raises(hue.HueHatasi) as bilgi:
        s.ac()
    assert "communication issues" in str(bilgi.value)


def test_hata_metnindeki_anahtar_maskelenir(monkeypatch):
    # Hata metni ntfy.sh'ye ve panele gider (saglik.py): kopru anahtari
    # geri yansitsa bile disari cikmamali.
    s, _ = _kur(monkeypatch, [(400, {"errors": [
        {"description": "bad key %s here" % ANAHTAR}]})])
    with pytest.raises(hue.HueHatasi) as bilgi:
        s.ac()
    assert ANAHTAR not in str(bilgi.value)
    assert "bad key" in str(bilgi.value)


def test_json_olmayan_hata_govdesi(monkeypatch):
    s, _ = _kur(monkeypatch, [(500, None)])
    with pytest.raises(hue.HueHatasi) as bilgi:
        s.ac()
    assert "500" in str(bilgi.value)


def test_bos_veri_durumda_hata(monkeypatch):
    s, _ = _kur(monkeypatch, [(200, {"errors": [], "data": []})])
    with pytest.raises(hue.HueHatasi):
        s.durum()


@pytest.mark.parametrize("kod", [429, 503])
def test_kopru_mesgulse_yeniden_dener(monkeypatch, kod):
    s, gidenler = _kur(monkeypatch, [(kod, None), (kod, None), _isik()])
    assert s.durum()["acik"] is True
    assert len(gidenler) == 3


def test_kopru_hep_mesgulse_birakir(monkeypatch):
    s, gidenler = _kur(monkeypatch, [(429, None)])
    with pytest.raises(hue.HueHatasi):
        s.ac()
    assert len(gidenler) == 1 + len(hue.YENIDEN_DENEME_SN)


def test_saglik_ulasamayinca_exception(monkeypatch):
    s = hue.HueSurucu(CIHAZ, GIZLI)

    def patlat(*a, **k):
        raise OSError("timed out")

    monkeypatch.setattr(hue, "http_istek", patlat)
    with pytest.raises(OSError):
        s.saglik()


@pytest.mark.parametrize("bozuk", [
    "Hue kopru anahtari; elle yazma",          # ornek dosyadaki aciklama
    "anahtar — tireli", "satir\nsonu", "", 123])
def test_bicimsiz_anahtar_baglanmadan_yetki_hatasi(bozuk):
    # Sahtelenmemis http_istek: baglanmaya kalksa ag_yasak patlatirdi.
    with pytest.raises(hue.HueYetkiHatasi) as bilgi:
        hue.http_istek("192.0.2.10", "GET", "/x", anahtar=bozuk)
    assert "ev.arac.hue_esle" in str(bilgi.value)
    assert str(bozuk) not in str(bilgi.value) or bozuk == ""


def test_ornek_gizli_dosyasindaki_yer_tutucu_anahtar_sayilmaz():
    import json
    from pathlib import Path
    ornek = json.loads((Path(hue.__file__).resolve().parents[1]
                        / "gizli.ornek.json").read_text(encoding="utf-8"))
    assert not hue._anahtar_gecerli_bicimde(ornek["hue_anahtar"])
    assert hue._anahtar_gecerli_bicimde("Ab3-xYz_0123456789abcdefABCDEF")


def test_saglik_basarili(monkeypatch):
    s, _ = _kur(monkeypatch, [_isik()])
    assert s.saglik() is None


# --- TLS politikasi (tek yer: hue.tls_baglami) ---

def test_tls_baglami_signify_koklerine_sabitli():
    baglam = hue.tls_baglami()
    assert baglam.verify_mode == ssl.CERT_REQUIRED
    assert not baglam.check_hostname  # IP'ye baglaniyoruz; CN'yi biz bakariz
    adlar = sorted(dict(parca[0] for parca in s["subject"])["commonName"]
                   for s in baglam.get_ca_certs())
    assert adlar == ["Hue Root CA 01", "root-bridge"]


def test_gomulu_kokler_belgelenen_parmak_izleriyle_ayni():
    import hashlib
    bulunan = set()
    son = "-----END CERTIFICATE-----"
    for parca in hue.SIGNIFY_KOK_SERTIFIKALARI.split(son):
        if "BEGIN CERTIFICATE" not in parca:
            continue
        der = ssl.PEM_cert_to_DER_cert(parca.strip() + "\n" + son + "\n")
        bulunan.add(hashlib.sha256(der).hexdigest())
    assert bulunan == set(hue.KOK_PARMAK_IZLERI_SHA256.values())


def test_tls_dogrulamasiz_yalniz_istenirse():
    assert hue.tls_baglami(dogrula=False).verify_mode == ssl.CERT_NONE


def _sertifika(cn):
    return {"subject": ((("countryName", "NL"),),
                        (("organizationName", "Philips Hue"),),
                        (("commonName", cn),))}


def test_kopru_kontrol_cn_eslesir():
    hue.kopru_kontrol(_sertifika("001788fffe123456"), "001788FFFE123456")
    hue.kopru_kontrol(_sertifika("001788fffe123456"), None)  # yalniz zincir


def test_kopru_kontrol_yer_tutucuyu_acikca_reddeder():
    """Ornek kayittan kalan "DOLDUR": "baska kopru" diye yaniltmaz; alanin
    doldurulmadigini soyler. Anahtar yine gitmez."""
    with pytest.raises(hue.HueSertifikaHatasi) as bilgi:
        hue.kopru_kontrol(_sertifika("001788fffe123456"), "DOLDUR")
    assert "doldurulmamış" in str(bilgi.value)
    assert "hue_esle" in str(bilgi.value)


def test_kopru_kontrol_baska_kopruyu_reddeder():
    with pytest.raises(hue.HueSertifikaHatasi):
        hue.kopru_kontrol(_sertifika("001788fffeaaaaaa"), KOPRU)
    with pytest.raises(hue.HueSertifikaHatasi):
        hue.kopru_kontrol({}, KOPRU)


# --- renk, renk sicakligi, parlaklik adimi ---

# Hue "gamut C" (renkli ampullerin cogu) ve "gamut A" (eski yalniz-renkli
# urunler); gercek isik bunu color.gamut'ta kendisi bildirir.
UCGEN_C = ((0.6915, 0.3083), (0.17, 0.7), (0.1532, 0.0475))
UCGEN_A = ((0.704, 0.296), (0.2151, 0.7106), (0.138, 0.08))


def _renkli(acik=True, parlaklik=80.0, xy=(0.3227, 0.329), mirek=None,
            ucgen=UCGEN_C, sema=(153, 500), renk=True, sicaklik=True):
    kaynak = {"id": ISIK_ID, "type": "light", "on": {"on": acik},
              "dimming": {"brightness": parlaklik, "min_dim_level": 2.0}}
    if renk:
        kaynak["color"] = {"xy": {"x": xy[0], "y": xy[1]},
                           "gamut_type": "C"}
        if ucgen:
            kaynak["color"]["gamut"] = {
                ad: {"x": n[0], "y": n[1]}
                for ad, n in zip(("red", "green", "blue"), ucgen)}
    if sicaklik:
        kaynak["color_temperature"] = {
            "mirek": mirek, "mirek_valid": mirek is not None,
            "mirek_schema": {"mirek_minimum": sema[0],
                             "mirek_maximum": sema[1]}}
    return (200, {"errors": [], "data": [kaynak]})


TAMAM = (200, {"errors": [], "data": [{"rid": ISIK_ID, "rtype": "light"}]})


def _putlar(gidenler):
    return [g["govde"] for g in gidenler if g["yontem"] == "PUT"]


# renk hesabi

@pytest.mark.parametrize("rgb,xy", [
    ((255, 255, 255), (0.3227, 0.329)),     # D65 beyazi
    ((255, 0, 0), (0.7006, 0.2993)),
    ((0, 255, 0), (0.1724, 0.7468)),
    ((0, 0, 255), (0.1355, 0.0399)),
    ((255, 136, 0), (0.601, 0.3837)),
])
def test_rgb_xy_ucgensiz(rgb, xy):
    assert hue.rgb_xy(*rgb) == xy


@pytest.mark.parametrize("rgb", [
    (255, 255, 255), (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 136, 0),
    (255, 51, 153), (0, 255, 204), (128, 0, 255), (255, 200, 150)])
def test_rgb_xy_gidis_donus(rgb):
    # Ucgene cekilmeyen nokta geri cevrilince ayni ton cikar (+-1 yuvarlama).
    geri = hue.xy_rgb(*hue.rgb_xy(*rgb))
    assert all(abs(a - b) <= 1 for a, b in zip(geri, rgb)), geri


def test_ucgenin_icindeki_nokta_degismez():
    assert hue.ucgene_cek((0.3227, 0.329), UCGEN_C) == (0.3227, 0.329)
    assert hue.ucgene_cek((0.5, 0.4), None) == (0.5, 0.4)
    bozuk = ((0.1, 0.1), (0.2, 0.2), (0.3, 0.3))     # ucu de ayni dogruda
    assert hue.ucgene_cek((0.9, 0.1), bozuk) == (0.9, 0.1)


def test_ucgenin_disindaki_nokta_en_yakin_kenara_cekilir():
    # Saf kirmizi gamut C'nin kirmizi kosesinin otesinde: koseye oturur.
    assert hue.rgb_xy(255, 0, 0, UCGEN_C) == (0.6915, 0.3083)
    assert hue.rgb_xy(0, 0, 255, UCGEN_C) == (0.1532, 0.0475)
    # Saf yesil gamut A'nin yesil kosesine.
    assert hue.rgb_xy(0, 255, 0, UCGEN_A) == (0.2151, 0.7106)
    # Kose degil kenar: nokta kenarin ortasina dik iner.
    ucgen = ((1.0, 0.0), (0.0, 1.0), (0.0, 0.0))
    x, y = hue.ucgene_cek((0.8, 0.8), ucgen)
    assert (round(x, 6), round(y, 6)) == (0.5, 0.5)
    x, y = hue.ucgene_cek((0.4, -0.3), ucgen)
    assert (round(x, 6), round(y, 6)) == (0.4, 0.0)
    # Cekilen nokta ucgenin icinde/kenarinda kalir ve renk tonu korunur.
    geri = hue.xy_rgb(*hue.rgb_xy(255, 0, 0, UCGEN_C))
    assert geri[0] == 255 and geri[1] < 60 and geri[2] < 10


def test_xy_rgb_tuhaf_degerler():
    with pytest.raises(ValueError):
        hue.rgb_xy(0, 0, 0)
    assert len(hue.xy_rgb(0.3, 0.0)) == 3            # y=0 bolme hatasi yok


# renk eylemi

def test_renk_xy_olarak_gider_ve_isigi_acar(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
    s.renk("#ff8800")
    x, y = hue.rgb_xy(255, 136, 0, UCGEN_C)
    assert (x, y) == (0.5975, 0.3789)                # ucgene cekilmis
    assert _putlar(gidenler) == [{"on": {"on": True},
                                  "color": {"xy": {"x": x, "y": y}}}]
    assert gidenler[0]["yontem"] == "GET"            # yetenek okumasi


def test_yetenek_bir_kez_okunur(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
    s.renk("#ff0000")
    s.renk("#0000ff")
    s.renk_sicakligi(3000)
    assert [g["yontem"] for g in gidenler] == ["GET", "PUT", "PUT", "PUT"]


def test_durum_okunduysa_ek_okuma_yapilmaz(monkeypatch):
    # Panel zaten birkac saniyede bir durum soruyor: renk tek istek olur.
    s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
    s.durum()
    s.renk("#00ff00")
    assert [g["yontem"] for g in gidenler] == ["GET", "PUT"]
    assert _putlar(gidenler)[0]["color"]["xy"] == {"x": 0.17, "y": 0.7}


def test_renk_isigin_kendi_ucgenine_cekilir(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(ucgen=UCGEN_A), TAMAM])
    s.renk("#00ff00")
    assert _putlar(gidenler)[0]["color"]["xy"] == {"x": 0.2151, "y": 0.7106}


def test_ucgen_bildirmeyen_isikta_renk_sikistirilmadan_gider(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(ucgen=None), TAMAM])
    s.renk("#ff0000")
    assert _putlar(gidenler)[0]["color"]["xy"] == {"x": 0.7006, "y": 0.2993}


def test_renk_yalniz_ton_ve_bozuk_deger(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
    s.renk("#400000")
    assert _putlar(gidenler)[0]["color"]["xy"] == {"x": 0.6915, "y": 0.3083}
    onceki = len(gidenler)
    for bozuk in ("#000000", "mavi", 255):
        with pytest.raises(ValueError):
            s.renk(bozuk)
    assert len(gidenler) == onceki


def test_beyaz_isikta_renk_acik_hata_verir(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(renk=False, mirek=366), TAMAM])
    with pytest.raises(isik.DesteklenmiyorHatasi) as bilgi:
        s.renk("#ff0000")
    assert "renk desteklemiyor" in str(bilgi.value)
    assert _putlar(gidenler) == []                   # isik acilmadi
    s.renk_sicakligi(2700)                           # beyaz tonu calisir
    assert _putlar(gidenler) == [{"on": {"on": True},
                                  "color_temperature": {"mirek": 370}}]


def test_yalniz_kisilabilir_isikta_ikisi_de_hata(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_isik(), TAMAM])
    with pytest.raises(isik.DesteklenmiyorHatasi):
        s.renk("#ff0000")
    with pytest.raises(isik.DesteklenmiyorHatasi) as bilgi:
        s.renk_sicakligi(3000)
    assert "renk sicakligi desteklemiyor" in str(bilgi.value)
    assert _putlar(gidenler) == []


# renk sicakligi

@pytest.mark.parametrize("kelvin,mirek", [
    (2700, 370), (6500, 154), (2000, 500), (4000, 250), ("3000", 333),
    (1000, 500), (9000, 153), (20, 500), (99999, 153)])
def test_renk_sicakligi_kelvinden_mireke_ve_sinirlar(monkeypatch, kelvin,
                                                     mirek):
    s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
    s.renk_sicakligi(kelvin)
    assert _putlar(gidenler) == [{"on": {"on": True},
                                  "color_temperature": {"mirek": mirek}}]


def test_renk_sicakligi_isigin_kendi_araligina_sikisir(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(sema=(200, 454)), TAMAM])
    s.renk_sicakligi(6500)
    s.renk_sicakligi(2000)
    assert [p["color_temperature"]["mirek"] for p in _putlar(gidenler)] == [
        200, 454]


@pytest.mark.parametrize("sema", [(0, 65535), (None, None), ("a", "b"),
                                  (500, 153)])
def test_anlamsiz_mirek_semasi_varsayilana_doner(monkeypatch, sema):
    s, gidenler = _kur(monkeypatch, [_renkli(sema=sema), TAMAM])
    s.renk_sicakligi(9000)
    s.renk_sicakligi(1000)
    mirekler = [p["color_temperature"]["mirek"] for p in _putlar(gidenler)]
    assert mirekler[0] in (153, 500) and mirekler[1] == 500
    assert all(153 <= m <= 500 for m in mirekler)


def test_renk_sicakligi_sayi_olmayan_deger(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
    with pytest.raises(ValueError):
        s.renk_sicakligi("sicak")
    assert gidenler == []


# durum

def test_durum_renk_modunda_renk_bildirir(monkeypatch):
    s, _ = _kur(monkeypatch, [_renkli(xy=(0.5307, 0.2363), mirek=None)])
    assert s.durum() == {"acik": True, "parlaklik": 80, "renk": "#ff3399",
                         "renk_sicakligi": None}


def test_durum_beyaz_modunda_kelvin_bildirir(monkeypatch):
    s, _ = _kur(monkeypatch, [_renkli(xy=(0.4573, 0.41), mirek=366)])
    assert s.durum() == {"acik": True, "parlaklik": 80, "renk": None,
                         "renk_sicakligi": 2732}


def test_durum_yalniz_renkli_isik(monkeypatch):
    # Eski yalniz-renkli urunlerde color_temperature alani hic yok.
    s, _ = _kur(monkeypatch, [_renkli(sicaklik=False, xy=(0.6915, 0.3083))])
    d = s.durum()
    assert d["renk_sicakligi"] is None
    assert d["renk"].startswith("#ff") and d["renk"].endswith("00")


def test_renk_gidis_donus_durumdan_okunur(monkeypatch):
    # hex -> PUT xy -> (kopru ayni xy'yi bildirir) -> ayni hex (+-1)
    for hex_renk in ("#ff3399", "#ffc896", "#ffffff"):
        s, gidenler = _kur(monkeypatch, [_renkli(), TAMAM])
        s.renk(hex_renk)
        xy = _putlar(gidenler)[0]["color"]["xy"]
        s2, _ = _kur(monkeypatch, [_renkli(xy=(xy["x"], xy["y"]))])
        geri = isik.hex_coz(s2.durum()["renk"])
        assert all(abs(a - b) <= 1
                   for a, b in zip(geri, isik.hex_coz(hex_renk))), geri


# oda grubu

def test_oda_grubunda_renk_sikistirilmadan_ve_okumasiz_gider(monkeypatch):
    s, gidenler = _kur(monkeypatch, cihaz=dict(CIHAZ, hue_tur="grouped_light"))
    s.renk("#ff0000")
    s.renk_sicakligi(9000)
    assert [g["yontem"] for g in gidenler] == ["PUT", "PUT"]
    assert _putlar(gidenler) == [
        {"on": {"on": True}, "color": {"xy": {"x": 0.7006, "y": 0.2993}}},
        {"on": {"on": True}, "color_temperature": {"mirek": 153}}]


def test_oda_grubu_durumu_bos_renk_nesnesiyle_patlamaz(monkeypatch):
    grup = (200, {"errors": [], "data": [{
        "id": ISIK_ID, "type": "grouped_light", "on": {"on": True},
        "dimming": {"brightness": 50.0}, "color": {},
        "color_temperature": {}}]})
    s, _ = _kur(monkeypatch, [grup], cihaz=dict(CIHAZ,
                                                 hue_tur="grouped_light"))
    assert s.durum() == {"acik": True, "parlaklik": 50, "renk": None,
                         "renk_sicakligi": None}


# parlaklik adimi

def test_parlaklik_kis_ve_yukselt(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_isik(acik=True, parlaklik=80.0), TAMAM,
                                     _isik(acik=True, parlaklik=90.0), TAMAM])
    s.parlaklik_kis()
    s.parlaklik_yukselt()
    assert [p["dimming"]["brightness"] for p in _putlar(gidenler)] == [
        60, 100]


def test_parlaklik_kis_tabanda_durur(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_isik(acik=True, parlaklik=12.0), TAMAM])
    s.parlaklik_kis()
    assert _putlar(gidenler)[0]["dimming"] == {"brightness": 1}
    s, gidenler = _kur(monkeypatch, [_isik(acik=True, parlaklik=1.0)])
    s.parlaklik_kis()
    assert _putlar(gidenler) == []


def test_kisma_kapali_isigi_acmaz_yukseltme_yalniz_acar(monkeypatch):
    s, gidenler = _kur(monkeypatch, [_isik(acik=False, parlaklik=80.0)])
    s.parlaklik_kis()
    assert _putlar(gidenler) == []
    s.parlaklik_yukselt()
    assert _putlar(gidenler) == [{"on": {"on": True}}]


def test_panel_kelvin_araligi():
    from ev import panel_bilgi
    s = hue.HueSurucu(CIHAZ, GIZLI)
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert (bilgi["renk_sicakligi"]["en_az"],
            bilgi["renk_sicakligi"]["en_cok"]) == (2000, 6500)
    assert bilgi["renk"]["tip"] == "renk"
