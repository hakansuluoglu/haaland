"""xiaomi_kamera surucusu — sahte bulut + sahte yerel selam; gercek ag,
gercek hesap, gercek gizli.json YOK.

Ayarlar Xiaomi bulutundan (sahte bulut istegi gercek imza/sifreleme
parcalariyla cozer: siid/piid ve deger tel uzerindeki haliyle sinanir),
saglik yerel miIO selamindan.
"""
import pytest

from ev import panel_bilgi, surucu, xiaomi_bulut as bulut
from ev.arac import xiaomi_token
from ev.suruculer import miio, xiaomi_kamera
from ev.tests.xiaomi_bulut_sahte import (DID, GIRIS, SIRLAR, SahteBulut)

ADRES = "192.0.2.60"
MODEL = "chuangmi.camera.061a03"
KIMLIK = bytes.fromhex("0a0b0c0d")

CIHAZ = {"ad": "Kamera", "oda": "salon", "tur": "kamera",
         "surucu": "xiaomi_kamera", "adres": ADRES, "model": MODEL,
         "did": DID, "bolge": "sg", "ozel": True, "takma_adlar": []}


class SahteSelam:
    """miio.udp_alisveris yerine: yalniz selama cevap verir."""

    def __init__(self):
        self.cevrimdisi = False
        self.merhabalar = 0
        self.diger = []

    def __call__(self, adres, paket, zamanasimi):
        assert adres == ADRES and zamanasimi > 0
        if self.cevrimdisi:
            raise TimeoutError("timed out")
        if paket != miio.MERHABA:
            self.diger.append(paket)
            raise TimeoutError("bu model yerel komuta cevap vermiyor")
        self.merhabalar += 1
        return (bytes.fromhex("21310020" + "00" * 4) + KIMLIK
                + (1700000000).to_bytes(4, "big") + b"\xff" * 16)


class Dunya:
    def __init__(self, monkeypatch):
        self.bulut = SahteBulut()
        self.selam = SahteSelam()
        self.giris = GIRIS
        self.okumalar = 0

        def oturum_oku():
            self.okumalar += 1
            return self.giris
        monkeypatch.setattr(xiaomi_kamera, "oturum_oku", oturum_oku)
        monkeypatch.setattr(xiaomi_token, "Oturum", lambda z: self.bulut)
        monkeypatch.setattr(miio, "udp_alisveris", self.selam)


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek kaynaga dokunmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr(xiaomi_token, "oturum_oku", patla)   # gizli.json
    monkeypatch.setattr(xiaomi_token, "Oturum", patla)
    monkeypatch.setattr(miio, "udp_alisveris", patla)


@pytest.fixture
def d(monkeypatch):
    return Dunya(monkeypatch)


def _surucu(**degisen):
    return xiaomi_kamera.XiaomiKamera(dict(CIHAZ, **degisen), {})


def sir_yok(hata):
    for sir in SIRLAR + (ADRES,):
        assert sir not in str(hata)


# --- kayit ---

def test_surucu_kayitli():
    surucu._suruculer_yukle()
    assert surucu.SURUCULER["xiaomi_kamera"] is xiaomi_kamera.XiaomiKamera


def test_kurulurken_hicbir_yere_gidilmez():
    """Otomatik yasak devrede: kurulus aga cikmaz, oturum okumaz."""
    nesneler = surucu.olustur({"kamera": dict(CIHAZ)}, {})
    assert isinstance(nesneler["kamera"], xiaomi_kamera.XiaomiKamera)


def test_adres_zorunlu():
    with pytest.raises(ValueError, match="adres"):
        _surucu(adres="")


def test_model_zorunlu():
    with pytest.raises(ValueError, match="model"):
        _surucu(model=None)


def test_bilinmeyen_model_kurulmaz():
    with pytest.raises(ValueError, match="tabloda yok"):
        _surucu(model="chuangmi.camera.yok")


@pytest.mark.parametrize("eksik", ["did", "bolge"])
def test_did_ya_da_bolge_yokken_servis_durmaz(d, eksik):
    """Kayit eksik olabilir: surucu yine kurulur, ayar eylemleri Turkce
    nedenle reddedilir, buluta gidilmez."""
    k = _surucu(**{eksik: None})
    with pytest.raises(bulut.BulutHatasi, match="did ve bolge"):
        k.durum()
    with pytest.raises(bulut.BulutHatasi, match="did ve bolge"):
        k.ac()
    assert d.bulut.hamlar == [] and d.okumalar == 0


# --- eylemler: resmi tanimdaki kimlikler, buluttan ---

@pytest.mark.parametrize("eylem,deger,beklenen", [
    ("ac", None, (2, 1, True)),
    ("kapat", None, (2, 1, False)),
    ("gece_gorusu", "otomatik", (2, 3, 2)),
    ("gece_gorusu", "acik", (2, 3, 0)),
    ("gece_gorusu", "kapali", (2, 3, 1)),
    ("gece_gorusu", "Kapalı", (2, 3, 1)),
    ("gosterge", "ac", (3, 1, True)),
    ("gosterge", "kapat", (3, 1, False)),
    ("hareket_algilama", "ac", (5, 1, True)),
    ("hareket_algilama", "kapat", (5, 1, False)),
])
def test_eylem_kimlikleri(d, eylem, deger, beklenen):
    _surucu().eylem(eylem, deger)
    assert d.bulut.yazilanlar() == [beklenen]
    assert d.bulut.yollar() == ["/miotspec/prop/set"]   # baska bir sey yok
    [(bolge, _, veri)] = d.bulut.istekler
    assert bolge == "sg" and veri["params"][0]["did"] == DID
    assert d.selam.merhabalar == 0 and d.selam.diger == []  # yerel komut yok


def test_gecersiz_deger_buluta_gitmez(d):
    with pytest.raises(ValueError, match="otomatik"):
        _surucu().gece_gorusu("mor")
    with pytest.raises(ValueError):
        _surucu().gosterge("belki")
    assert d.bulut.hamlar == []


def test_cihaz_ayari_kabul_etmezse(d):
    d.bulut.yazma_kodu = -704220043
    with pytest.raises(bulut.BulutHatasi, match="kabul etmedi") as hata:
        _surucu().kapat()
    sir_yok(hata.value)


# --- durum ---

def test_durum(d):
    assert _surucu().durum() == {
        "acik": True, "gece_gorusu": "otomatik", "gosterge": True,
        "hareket_algilama": False}
    assert d.bulut.istekler == [("sg", "/miotspec/prop/get", {"params": [
        {"did": DID, "siid": 2, "piid": 1},
        {"did": DID, "siid": 2, "piid": 3},
        {"did": DID, "siid": 3, "piid": 1},
        {"did": DID, "siid": 5, "piid": 1}]})]
    assert d.selam.merhabalar == 0


def test_durum_gercek_kameradaki_degerlerle(d):
    """Gercek kameradan okunanlar: 2.1 True, 2.3 = 1,
    3.1 True, 5.1 True."""
    d.bulut.ozellikler.update({(2, 3): 1, (5, 1): True})
    assert _surucu().durum() == {
        "acik": True, "gece_gorusu": "kapali", "gosterge": True,
        "hareket_algilama": True}


def test_durum_uykudayken(d):
    d.bulut.ozellikler[(2, 1)] = False
    assert _surucu().durum()["acik"] is False


def test_durum_okunamayan_alan_none(d):
    d.bulut.kodlar[(5, 1)] = -704042011
    assert _surucu().durum()["hareket_algilama"] is None


def test_durum_guc_okunamazsa_hata(d):
    d.bulut.kodlar[(2, 1)] = -704042011
    with pytest.raises(bulut.BulutHatasi, match="durumunu bildirmedi"):
        _surucu().durum()


# --- oturum ---

def test_oturum_her_cagrida_taze_okunur(d):
    k = _surucu()
    k.durum()
    k.durum()
    assert d.okumalar == 2


def test_oturum_yoksa_net_neden(d):
    d.giris = None
    with pytest.raises(bulut.GirisDusmus, match="kayıtlı Xiaomi oturumu yok"):
        _surucu().durum()
    assert d.bulut.hamlar == []


def test_dusmus_oturumda_net_mesaj_ve_tekrar_yok(d):
    """Oturum reddedildi: net Turkce mesaj; ayni oturumla buluta bir daha
    GIDILMEZ (yoklama dongusu Xiaomi'yi reddedilen isteklerle dovmesin)."""
    d.bulut.servis_token = "sunucudaki-yenisi"
    k = _surucu()
    for _ in range(5):
        with pytest.raises(bulut.GirisDusmus) as hata:
            k.durum()
        assert "Xiaomi girişi düşmüş" in str(hata.value)
        assert "ev.arac.xiaomi_token" in str(hata.value)
        sir_yok(hata.value)
    with pytest.raises(bulut.GirisDusmus):
        k.ac()
    assert len(d.bulut.hamlar) == 1


def test_arac_yeniden_calisinca_kendiliginden_duzelir(d):
    d.bulut.servis_token = "sunucudaki-yenisi"
    k = _surucu()
    with pytest.raises(bulut.GirisDusmus):
        k.durum()
    d.giris = GIRIS._replace(servis_token="sunucudaki-yenisi")   # arac yazdi
    assert k.durum()["acik"] is True


def test_internet_yoksa_ulasilamadi_ve_oturum_dusmus_sayilmaz(d):
    d.bulut.hata = OSError("bağlantı kurulamadı (gaierror)")
    k = _surucu()
    with pytest.raises(bulut.Ulasilamadi, match="internet var mı"):
        k.durum()
    d.bulut.hata = None
    assert k.durum()["acik"] is True        # sonraki cagri yine dener


def test_surucu_giris_yapmaz(d, monkeypatch):
    """Oturum dusse de surucu sifreyle/baglantiyla giris yollarina
    dokunmaz."""
    def patla(*a, **k):
        raise AssertionError("surucu giris yapmaya calisti")
    for ad in ("sifreyle_gir", "baglantiyla_gir", "oturum_kaydet",
               "gizli_guncelle", "calistir"):
        monkeypatch.setattr(xiaomi_token, ad, patla)
    d.bulut.hata = 401
    with pytest.raises(bulut.GirisDusmus):
        _surucu().durum()


# --- saglik ---

def test_saglik_yalniz_yerel_selam(d):
    """saglik() gozetimsiz kosar: token, oturum, internet gerektirmez;
    komut yollamaz; kamera uykudayken de gecer (uykuda != bozuk)."""
    d.giris = None
    d.bulut.hata = OSError("internet yok")
    d.bulut.ozellikler[(2, 1)] = False
    _surucu(did=None, bolge=None).saglik()
    assert d.selam.merhabalar == 1 and d.selam.diger == []
    assert d.bulut.hamlar == [] and d.okumalar == 0


def test_saglik_agda_yoksa(d):
    d.selam.cevrimdisi = True
    with pytest.raises(miio.MiioUlasilamadi, match="kameraya ulaşılamadı"):
        _surucu().saglik()


# --- dondurme ---

def test_don_henuz_desteklenmiyor(d):
    with pytest.raises(xiaomi_kamera.Desteklenmiyor,
                       match="henüz desteklenmiyor"):
        _surucu().eylem("don", "sol")
    assert d.bulut.hamlar == [] and d.selam.merhabalar == 0


# --- panel ---

def test_eylem_listesi_ve_panel_bilgisi(d):
    k = _surucu()
    eylemler = surucu.eylem_listesi(k)
    adlar = [e["ad"] for e in eylemler]
    assert adlar == ["ac", "don", "durum", "gece_gorusu", "gosterge",
                     "hareket_algilama", "kapat"]
    bilgi = panel_bilgi.eylem_bilgisi(k, eylemler)
    assert bilgi["gece_gorusu"]["tip"] == "secenek"
    assert [o["deger"] for o in bilgi["gece_gorusu"]["oneriler"]] == [
        "otomatik", "acik", "kapali"]
    assert bilgi["don"]["desteklenmiyor"] is True
    assert d.bulut.hamlar == []     # panel bilgisi aga cikmaz


def test_bulut_surucusu_seyrek_yoklanir():
    assert panel_bilgi.yoklama_sn(CIHAZ) >= 30


# --- yazinca: goruntu gecidinin dinledigi kanca ---

def test_yazinca_her_basarili_yazidan_sonra_cagrilir(d):
    k, gelen = _surucu(), []
    k._yazinca_bagla(lambda ad, deger: gelen.append((ad, deger)))
    k.eylem("kapat")
    k.eylem("gosterge", "ac")
    k.eylem("durum")                    # okuma: kanca calismaz
    with pytest.raises(xiaomi_kamera.Desteklenmiyor):
        k.eylem("don", "sol")
    assert gelen == [("guc", False), ("gosterge", True)]


def test_yazinca_basarisiz_yazida_cagrilmaz(d):
    k, gelen = _surucu(), []
    k._yazinca_bagla(lambda ad, deger: gelen.append((ad, deger)))
    d.giris = None                      # oturum yok: yazi buluta gitmez
    with pytest.raises(bulut.GirisDusmus):
        k.eylem("kapat")
    with pytest.raises(ValueError):
        k.eylem("gece_gorusu", "mor")
    assert gelen == []


def test_yazinca_hatasi_eylemi_bozmaz(d):
    k = _surucu()

    def patla(ad, deger):
        raise RuntimeError("dinleyici bozuk")
    k._yazinca_bagla(patla)
    assert k.eylem("kapat") is None


def test_yazinca_disaridan_eylem_olarak_cagrilamaz(d):
    k = _surucu()
    k._yazinca_bagla(lambda ad, deger: None)
    adlar = [e["ad"] for e in surucu.eylem_listesi(k)]
    assert not [ad for ad in adlar if "yazinca" in ad]
    for ad in ("_yazinca", "_yazinca_bagla", "yazinca"):
        with pytest.raises(KeyError):
            k.eylem(ad)


# --- ornek kayit ---

def test_ornek_kayit_surucuyle_kurulur_ve_ozel():
    import json
    from pathlib import Path
    ornek = json.loads((Path(xiaomi_kamera.__file__).resolve().parents[1]
                        / "cihazlar.ornek.json").read_text(encoding="utf-8"))
    kayit = ornek["kamera_salon"]
    assert kayit["tur"] == "kamera" and kayit["ozel"] is True
    assert kayit["bolge"] and kayit["did"] and kayit["token_adi"]
    k = xiaomi_kamera.XiaomiKamera(dict(kayit, adres=ADRES), {})
    assert [e["ad"] for e in surucu.eylem_listesi(k)][:2] == ["ac", "don"]
    # kayittaki ILK kamera bu: /kamera yollari onun icin kurulur
    from ev import kamera
    assert kamera.kamera_kaydi(ornek)[0] == "kamera_salon"
