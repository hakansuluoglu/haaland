"""miio surucusu — sahte cihaz, gercek ag YOK.

Paket/kripto beklentileri kodun DISINDA uretildi (openssl komutu + NIST
SP 800-38A), boylece anahtar/IV turetimi ters yazilsa bile "sifrele-coz"
turu testlerin gectigi yanilgi olusmaz.
"""
import hashlib
import json

import pytest

from ev import panel_bilgi, surucu
from ev.suruculer import miio

TOKEN_HEX = "00112233445566778899aabbccddeeff"
TOKEN = bytes.fromhex(TOKEN_HEX)
KIMLIK = bytes.fromhex("0a0b0c0d")
ADRES = "192.0.2.43"

# Bagimsiz uretilmis sabitler (openssl enc -aes-128-cbc / openssl md5):
ANAHTAR_HEX = "6e8311168ee16d6aa1aa48c64145003c"      # md5(token)
IV_HEX = "6f434fa9acd75da73e5fb999f641cda2"           # md5(anahtar + token)
ISTEK_GOVDE = {"id": 7, "method": "get_properties",
               "params": [{"did": "guc", "siid": 2, "piid": 1}]}
ISTEK_PAKET = bytes.fromhex(
    "21310080000000000a0b0c0d6553f10186ca7007a65b89047b64e0dee70b7313"
    "8201a5867fa00965f07b92be3ef26c5a7eeccb559786c8794455e2af4929a998"
    "0f0dcd4368666c21e80f039f5cb752ab0e5dc63f8a4a00f7803a3c1bd2f97d80"
    "ecbfd3d19550c42230d77efc0332c8730c4e4a9f92151c666bf3ca96142571e7")
YANIT_PAKET = bytes.fromhex(
    "21310070000000000a0b0c0d6553f1028a822271e9248c561175305ad60e5938"
    "55234c3c888e75634a8ae280e9fc469fdda916323e562e474bfa614980434330"
    "b46a3e92cc505e99985b58c6ea4cb9bfc70396887674bba876f7cc01794fe2ff"
    "1f0a22da3c69feca35e4a96a0260a815")
DAMGA = 1700000000

CIHAZ = {"ad": "Hava temizleyici", "oda": "salon", "tur": "temizleyici",
         "surucu": "miio", "adres": ADRES, "model": "zhimi.airp.meb1",
         "token_adi": "miio_token_salon", "takma_adlar": []}
GIZLI = {"miio_token_salon": TOKEN_HEX}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr(miio.random, "randint", lambda a, b: 100)


# --- kripto ---

def test_anahtar_ve_iv_tokendan_turetilir():
    anahtar, iv = miio.anahtar_iv(TOKEN)
    assert anahtar.hex() == ANAHTAR_HEX
    assert iv.hex() == IV_HEX
    # belgelenen tanim: anahtar = md5(token), iv = md5(anahtar + token)
    assert anahtar == hashlib.md5(TOKEN).digest()
    assert iv == hashlib.md5(anahtar + TOKEN).digest()


def test_aes_cbc_nist_bilinen_cevap():
    # NIST SP 800-38A F.2.1 / F.2.2 (CBC-AES128), ilk iki blok
    anahtar = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
    iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    duz = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a"
                        "ae2d8a571e03ac9c9eb76fac45af8e51")
    sifreli = bytes.fromhex("7649abac8119b246cee98e9b12e9197d"
                            "5086cb9b507219ee95db113a917678b2")
    assert miio._aes_cbc(anahtar, iv, duz, sifrele=True) == sifreli
    assert miio._aes_cbc(anahtar, iv, sifreli, sifrele=False) == duz


def test_sifrele_coz_dolgu():
    for duz in (b"", b"a", b"x" * 15, b"y" * 16, b"z" * 33):
        sifreli = miio.sifrele(duz, TOKEN)
        assert len(sifreli) % 16 == 0 and len(sifreli) > len(duz)
        assert miio.coz(sifreli, TOKEN) == duz


def test_cryptography_yoksa_turkce_hata(monkeypatch):
    import builtins
    gercek = builtins.__import__

    def yok(ad, *a, **k):
        if ad.startswith("cryptography"):
            raise ImportError("No module named 'cryptography'")
        return gercek(ad, *a, **k)

    monkeypatch.setattr(builtins, "__import__", yok)
    with pytest.raises(miio.MiioHatasi, match="cryptography"):
        miio.sifrele(b"x", TOKEN)


# --- paket ---

def test_merhaba_paketi():
    assert miio.MERHABA == bytes.fromhex("21310020" + "ff" * 28)


def test_paket_kur_bilinen_cevap():
    assert miio.paket_kur(TOKEN, KIMLIK, DAMGA + 1, ISTEK_GOVDE) == ISTEK_PAKET


def test_paket_coz_bilinen_cevap():
    p = miio.paket_coz(YANIT_PAKET, TOKEN)
    assert p["cihaz_kimligi"] == KIMLIK
    assert p["damga"] == DAMGA + 2
    assert p["govde"] == {"id": 7, "result": [
        {"did": "guc", "siid": 2, "piid": 1, "code": 0, "value": True}]}


def _merhaba_yaniti(kimlik=KIMLIK, damga=DAMGA):
    return (bytes.fromhex("21310020") + bytes(4) + kimlik
            + damga.to_bytes(4, "big") + b"\xff" * 16)


def test_merhaba_yaniti_cozulur():
    p = miio.paket_coz(_merhaba_yaniti())
    assert p == {"cihaz_kimligi": KIMLIK, "damga": DAMGA, "govde": None}


def test_yanlis_tokenla_saglama_tutmaz():
    baska = bytes.fromhex("ff" * 16)
    with pytest.raises(miio.MiioTokenHatasi) as hata:
        miio.paket_coz(YANIT_PAKET, baska)
    assert "ff" * 16 not in str(hata.value)


@pytest.mark.parametrize("veri", [
    b"", b"\x21\x31", b"XX" + YANIT_PAKET[2:],        # kisa / sihirli sayi
    YANIT_PAKET[:-1],                                 # boy tutmaz
    YANIT_PAKET[:2] + b"\x00\x10" + YANIT_PAKET[4:],  # baslikta yanlis boy
])
def test_bozuk_paket(veri):
    with pytest.raises(miio.MiioHatasi):
        miio.paket_coz(veri, TOKEN)


def test_saglamasi_tutan_ama_json_olmayan_govde():
    sifreli = miio.sifrele(b"json degil", TOKEN)
    bas = (bytes.fromhex("2131") + (32 + len(sifreli)).to_bytes(2, "big")
           + bytes(4) + KIMLIK + DAMGA.to_bytes(4, "big"))
    paket = bas + hashlib.md5(bas + TOKEN + sifreli).digest() + sifreli
    with pytest.raises(miio.MiioHatasi, match="anlaşılmayan"):
        miio.paket_coz(paket, TOKEN)


# --- sahte cihaz: gercek cihaz gibi selam verir, komutu cozer, yanitlar ---

OZELLIKLER = {  # (siid, piid) -> deger; zhimi.airp.meb1 kimlikleri
    (2, 1): True, (2, 4): 0, (2, 5): 1, (3, 1): 41, (3, 4): 12.0,
    (3, 7): 23.4, (4, 1): 87, (6, 1): False, (8, 1): False, (13, 2): 2,
    (14, 1): 5,
}


class SahteCihaz:
    """miio.udp_alisveris yerine gecer. Kendi token'ini bilir; baska
    token'la sifrelenmis paketi gercek cihaz gibi SESSIZCE dusurur."""

    def __init__(self, token=TOKEN, model="zhimi.airp.meb1"):
        self.token, self.model = token, model
        self.ozellikler = dict(OZELLIKLER)
        self.damga = DAMGA
        self.cevrimdisi = False
        self.yut = 0              # ilk N komut cevapsiz kalir
        self.hata = None          # komuta "error" yaniti
        self.kodlar = {}          # (siid, piid) -> sonuc kodu
        self.eylem_kodu = 0       # MIoT action sonuc kodu
        self.eylem_yaniti = None  # action "result"u yerine (bozuk yanit)
        self.merhabalar = 0
        self.istekler = []        # cozulmus komut govdeleri
        self.basliklar = []       # (cihaz_kimligi, damga)
        self.adresler = []

    def __call__(self, adres, paket, zamanasimi):
        self.adresler.append(adres)
        assert zamanasimi > 0
        if self.cevrimdisi:
            raise TimeoutError("timed out")
        if paket == miio.MERHABA:
            self.merhabalar += 1
            self.damga += 10
            return _merhaba_yaniti(damga=self.damga)
        try:
            gelen = miio.paket_coz(paket, self.token)
        except miio.MiioHatasi:
            raise TimeoutError("timed out")  # saglama tutmadi: sessizlik
        self.basliklar.append((gelen["cihaz_kimligi"], gelen["damga"]))
        govde = gelen["govde"]
        self.istekler.append(govde)
        if self.yut:
            self.yut -= 1
            raise TimeoutError("timed out")
        yanit = {"id": govde["id"]}
        if self.hata:
            yanit["error"] = self.hata
        elif govde["method"] == "miIO.info":
            yanit["result"] = {"model": self.model, "fw_ver": "2.0.9"}
        elif govde["method"] == "get_properties":
            yanit["result"] = [self._oku(p) for p in govde["params"]]
        elif govde["method"] == "set_properties":
            yanit["result"] = [self._yaz(p) for p in govde["params"]]
        elif govde["method"] == "action":
            p = govde["params"]
            yanit["result"] = self.eylem_yaniti or {
                "did": p["did"], "siid": p["siid"], "aiid": p["aiid"],
                "code": self.eylem_kodu, "out": []}
        return miio.paket_kur(self.token, KIMLIK, self.damga + 1, yanit)

    def _oku(self, p):
        anahtar = (p["siid"], p["piid"])
        kod = self.kodlar.get(anahtar, 0)
        sonuc = {"did": p["did"], "siid": p["siid"], "piid": p["piid"],
                 "code": kod}
        if kod == 0:
            sonuc["value"] = self.ozellikler[anahtar]
        return sonuc

    def _yaz(self, p):
        anahtar = (p["siid"], p["piid"])
        kod = self.kodlar.get(anahtar, 0)
        if kod in (0, 1):
            self.ozellikler[anahtar] = p["value"]
        return {"did": p["did"], "siid": p["siid"], "piid": p["piid"],
                "code": kod}

    def yazilanlar(self):
        """set_properties ile gelen (siid, piid, deger) listeleri."""
        return [[(p["siid"], p["piid"], p["value"]) for p in i["params"]]
                for i in self.istekler if i["method"] == "set_properties"]


@pytest.fixture
def cihaz(monkeypatch):
    sahte = SahteCihaz()
    monkeypatch.setattr(miio, "udp_alisveris", sahte)
    return sahte


def _surucu(**degisen):
    return miio.MiioSurucu(dict(CIHAZ, **degisen), GIZLI)


# --- eylemler ---

def test_ac_kapat(cihaz):
    s = _surucu()
    s.kapat()
    s.ac()
    assert cihaz.yazilanlar() == [[(2, 1, False)], [(2, 1, True)]]
    assert cihaz.adresler[0] == ADRES


def test_istek_bicimi(cihaz):
    _surucu().ac()
    assert cihaz.istekler == [{
        "id": 101, "method": "set_properties",
        "params": [{"did": "guc", "siid": 2, "piid": 1, "value": True}]}]


@pytest.mark.parametrize("deger,beklenen", [
    ("otomatik", 0), ("uyku", 1), ("favori", 2), ("elle", 3),
    ("Otomatik", 0), ("UYKU", 1), ("sessiz", 1), ("gece", 1), ("auto", 0),
    ("sleep", 1), ("favorite", 2), ("manual", 3), ("manuel", 3),
])
def test_mod(cihaz, deger, beklenen):
    _surucu().mod(deger)
    assert cihaz.yazilanlar() == [[(2, 4, beklenen)]]


def test_bilinmeyen_mod_secenekleri_soyler(cihaz):
    with pytest.raises(ValueError) as hata:
        _surucu().mod("turbo")
    for ad in ("otomatik", "uyku", "favori", "elle"):
        assert ad in str(hata.value)
    assert cihaz.istekler == []  # cihaza hicbir sey yazilmadi


@pytest.mark.parametrize("deger,beklenen", [
    (2, 2), ("3", 3), (9, 3), (0, 1), (-4, 1), (2.6, 3), ("1.0", 1)])
def test_fan_hizi_sinirlanir_ve_elle_moda_alir(cihaz, deger, beklenen):
    _surucu().fan_hizi(deger)
    assert cihaz.yazilanlar() == [[(2, 4, 3), (2, 5, beklenen)]]


@pytest.mark.parametrize("deger,beklenen", [
    (5, 5), ("14", 14), (99, 14), (-1, 0), (0, 0)])
def test_favori_hiz_sinirlanir_ve_favori_moda_alir(cihaz, deger, beklenen):
    _surucu().favori_hiz(deger)
    assert cihaz.yazilanlar() == [[(2, 4, 2), (14, 1, beklenen)]]


@pytest.mark.parametrize("eylem", ["fan_hizi", "favori_hiz"])
def test_sayi_olmayan_hiz(cihaz, eylem):
    with pytest.raises(ValueError, match="sayı"):
        _surucu().eylem(eylem, "hizli")
    assert cihaz.istekler == []


@pytest.mark.parametrize("deger,beklenen", [
    ("kapali", 0), ("kisik", 1), ("parlak", 2), ("Kapalı", 0), ("kısık", 1),
    ("kapat", 0), ("ac", 2), (0, 0), ("1", 1), (2, 2)])
def test_ekran(cihaz, deger, beklenen):
    _surucu().ekran(deger)
    assert cihaz.yazilanlar() == [[(13, 2, beklenen)]]


@pytest.mark.parametrize("deger,beklenen", [
    ("ac", True), ("kapat", False), (True, True), (False, False),
    ("açık", True), ("kapalı", False), (1, True), (0, False),
    ("true", True), ("false", False)])
def test_cocuk_kilidi_ve_uyari_sesi(cihaz, deger, beklenen):
    s = _surucu()
    s.eylem("cocuk_kilidi", deger)
    s.eylem("uyari_sesi", deger)
    assert cihaz.yazilanlar() == [[(8, 1, beklenen)], [(6, 1, beklenen)]]


def test_acma_kapama_degeri_anlasilmazsa(cihaz):
    with pytest.raises(ValueError):
        _surucu().cocuk_kilidi("belki")
    assert cihaz.istekler == []


def test_cihaz_ayari_reddederse(cihaz):
    cihaz.kodlar[(2, 4)] = -4005
    with pytest.raises(miio.MiioHatasi, match="mod"):
        _surucu().mod("uyku")


def test_yazma_kodu_1_kabul_sayilir(cihaz):
    # MIoT: 1 = "istek alindi, islem suruyor"
    cihaz.kodlar[(2, 1)] = 1
    _surucu().ac()


# --- durum ---

def test_durum(cihaz):
    assert _surucu().durum() == {
        "acik": True, "hava_kalitesi": 12, "mod": "otomatik",
        "filtre_omru": 87, "sicaklik": 23.4, "nem": 41, "fan_hizi": 1,
        "favori_hiz": 5, "ekran": "parlak", "cocuk_kilidi": False,
        "uyari_sesi": False}
    istek = cihaz.istekler[0]
    assert istek["method"] == "get_properties"
    assert {"did": "pm25", "siid": 3, "piid": 4} in istek["params"]
    assert all(set(p) == {"did", "siid", "piid"} for p in istek["params"])


def test_durum_okunamayan_alan_bos_kalir(cihaz):
    cihaz.kodlar[(3, 7)] = -4001   # sicaklik okunamadi
    cihaz.ozellikler[(2, 4)] = 9   # tabloda olmayan mod numarasi
    cihaz.ozellikler[(2, 1)] = False
    d = _surucu().durum()
    assert d["acik"] is False
    assert d["sicaklik"] is None
    assert d["mod"] == 9
    assert d["hava_kalitesi"] == 12


def test_durum_guc_okunamazsa_hata(cihaz):
    cihaz.kodlar[(2, 1)] = -4001
    with pytest.raises(miio.MiioHatasi):
        _surucu().durum()


def test_saglik_hata_yukari(cihaz):
    _surucu().saglik()
    cihaz.cevrimdisi = True
    with pytest.raises(miio.MiioUlasilamadi):
        _surucu().saglik()


# --- MIoT action (tasima; supurge surucusu kullanir) ---

def test_eylem_cagir_istek_bicimi(cihaz):
    # params SOZLUK (liste degil): python-miio call_action_by, Tasshack action
    assert _surucu()._eylem_cagir(2, 1) == []
    assert cihaz.istekler == [{"id": 101, "method": "action", "params": {
        "did": "eylem-2-1", "siid": 2, "aiid": 1, "in": []}}]


def test_eylem_cagir_girdileri_tasir(cihaz):
    _surucu()._eylem_cagir(4, 1, [{"piid": 1, "value": 18}])
    assert cihaz.istekler[0]["params"]["in"] == [{"piid": 1, "value": 18}]


def test_eylem_cagir_kod_1_kabul_sayilir(cihaz):
    cihaz.eylem_kodu = 1
    _surucu()._eylem_cagir(2, 1)


@pytest.mark.parametrize("yanit", [{"code": -4004}, {"out": []}, ["tamam"]])
def test_eylem_cagir_cihaz_kabul_etmezse(cihaz, yanit):
    cihaz.eylem_yaniti = yanit
    with pytest.raises(miio.MiioHatasi, match="kabul etmedi") as hata:
        _surucu()._eylem_cagir(3, 1)
    assert "3.1" in str(hata.value)


def test_tasima_tabani_surucu_olarak_kayitli_degil():
    surucu._suruculer_yukle()
    assert miio.MiioTasima not in surucu.SURUCULER.values()
    assert issubclass(miio.MiioSurucu, miio.MiioTasima)


def test_okuma_15erli_parcalanir(cihaz, monkeypatch):
    monkeypatch.setattr(miio, "OKUMA_SINIRI", 4)
    d = _surucu().durum()
    okumalar = [i for i in cihaz.istekler if i["method"] == "get_properties"]
    assert [len(i["params"]) for i in okumalar] == [4, 4, 3]
    assert d["favori_hiz"] == 5


# --- tasima: selam, damga, kimlik numarasi, yeniden deneme ---

def test_her_komuttan_once_selam_ve_damga(cihaz):
    s = _surucu()
    s.ac()
    s.kapat()
    assert cihaz.merhabalar == 2
    # baslik: selamdaki cihaz kimligi + cihaz saati + 1
    assert cihaz.basliklar == [(KIMLIK, DAMGA + 11), (KIMLIK, DAMGA + 21)]
    assert [i["id"] for i in cihaz.istekler] == [101, 102]


def test_kimlik_numarasi_9999dan_sonra_basa_doner(cihaz, monkeypatch):
    monkeypatch.setattr(miio.random, "randint", lambda a, b: 9998)
    s = _surucu()
    s.ac()
    s.ac()
    assert [i["id"] for i in cihaz.istekler] == [9999, 1]


def test_cevapsiz_komut_yeni_selamla_yeniden_denenir(cihaz):
    cihaz.yut = 1
    _surucu().ac()
    assert cihaz.merhabalar == 2
    assert [i["id"] for i in cihaz.istekler] == [101, 201]
    assert cihaz.ozellikler[(2, 1)] is True


def test_cihaza_ulasilamazsa(cihaz):
    cihaz.cevrimdisi = True
    with pytest.raises(miio.MiioUlasilamadi, match="ulaşılamadı"):
        _surucu().ac()
    assert len(cihaz.adresler) == miio.MERHABA_DENEME


def test_ag_hatasi_da_ulasilamadi_sayilir(monkeypatch):
    def kapali(adres, paket, zamanasimi):
        raise OSError(65, "No route to host")
    monkeypatch.setattr(miio, "udp_alisveris", kapali)
    with pytest.raises(miio.MiioUlasilamadi, match="ulaşılamadı"):
        _surucu().durum()


def test_selam_var_komuta_cevap_yoksa_token_suphesi(monkeypatch):
    # Gercek cihaz yanlis token'la sifrelenmis paketi sessizce dusurur.
    sahte = SahteCihaz(token=bytes.fromhex("ab" * 16))
    monkeypatch.setattr(miio, "udp_alisveris", sahte)
    with pytest.raises(miio.MiioTokenHatasi) as hata:
        _surucu().ac()
    metin = str(hata.value)
    assert "token yanlış olabilir" in metin
    assert "python -m ev.arac.xiaomi_token" in metin
    assert TOKEN_HEX not in metin and "ab" * 16 not in metin
    assert sahte.merhabalar == 2  # bir kez yeniden denendi


def test_yanit_baska_tokenla_sifreliyse_token_hatasi(cihaz, monkeypatch):
    baska = bytes.fromhex("cd" * 16)

    def karisik(adres, paket, zamanasimi):
        if paket == miio.MERHABA:
            return _merhaba_yaniti()
        return miio.paket_kur(baska, KIMLIK, DAMGA, {"id": 1, "result": []})

    monkeypatch.setattr(miio, "udp_alisveris", karisik)
    with pytest.raises(miio.MiioTokenHatasi, match="token"):
        _surucu().ac()


def test_cihaz_hata_bildirirse(cihaz):
    cihaz.hata = {"code": -5001, "message": "command error"}
    with pytest.raises(miio.MiioHatasi, match="-5001"):
        _surucu().ac()
    assert cihaz.merhabalar == 1  # kalici hata yeniden denenmez


def test_gecici_cihaz_hatasi_yeniden_denenir(cihaz):
    cihaz.hata = {"code": -9999, "message": "user ack timeout"}
    with pytest.raises(miio.MiioHatasi, match="-9999"):
        _surucu().ac()
    assert cihaz.merhabalar == 2


def test_bozuk_selam_yaniti(monkeypatch):
    monkeypatch.setattr(miio, "udp_alisveris", lambda *a: b"\x00" * 32)
    with pytest.raises(miio.MiioHatasi):
        _surucu().ac()


def test_udp_alisveris_tek_soket(monkeypatch):
    olaylar = []

    class SahteSoket:
        def __init__(self, aile, tur):
            olaylar.append(("soket", aile, tur))

        def settimeout(self, sn):
            olaylar.append(("zamanasimi", sn))

        def connect(self, hedef):
            olaylar.append(("baglan", hedef))

        def send(self, veri):
            olaylar.append(("gonder", veri))

        def recv(self, boy):
            return b"yanit"

        def close(self):
            olaylar.append(("kapat",))

    monkeypatch.setattr(miio.socket, "socket", SahteSoket)
    assert miio.udp_alisveris(ADRES, b"paket", 1.5) == b"yanit"
    assert olaylar == [
        ("soket", miio.socket.AF_INET, miio.socket.SOCK_DGRAM),
        ("zamanasimi", 1.5), ("baglan", (ADRES, 54321)),
        ("gonder", b"paket"), ("kapat",)]


# --- kurulus, token, model ---

def test_token_yoksa_kurulusta_hata():
    with pytest.raises(ValueError, match="miio_token_salon"):
        miio.MiioSurucu(CIHAZ, {})


def test_token_adi_yoksa_kurulusta_hata():
    kayit = {k: v for k, v in CIHAZ.items() if k != "token_adi"}
    with pytest.raises(ValueError, match="token_adi"):
        miio.MiioSurucu(kayit, GIZLI)


@pytest.mark.parametrize("bozuk", [
    "Salon Xiaomi hava temizleyici miIO token'i (32 hex karakter) buraya",
    "0011", "zz" * 16, 12345])
def test_bicimsiz_token_gonderilmez_ve_yankilanmaz(cihaz, bozuk):
    s = miio.MiioSurucu(CIHAZ, {"miio_token_salon": bozuk})
    with pytest.raises(miio.MiioTokenHatasi) as hata:
        s.ac()
    assert str(bozuk) not in str(hata.value)
    assert "python -m ev.arac.xiaomi_token" in str(hata.value)
    assert cihaz.adresler == []


def test_token_degisirse_yenisi_kullanilir(cihaz):
    # arac token'i yeniler; sunucu ayni gizli sozlugunu tutuyor olabilir
    gizli = {"miio_token_salon": "ab" * 16}
    s = miio.MiioSurucu(CIHAZ, gizli)
    with pytest.raises(miio.MiioTokenHatasi):
        s.ac()
    gizli["miio_token_salon"] = TOKEN_HEX
    s.ac()


def test_kayitta_bilinmeyen_model_kurulusta_hata():
    with pytest.raises(ValueError, match="zhimi.airp.yok1"):
        _surucu(model="zhimi.airp.yok1")


def test_model_kayitta_yoksa_cihaza_bir_kez_sorulur(cihaz):
    kayit = {k: v for k, v in CIHAZ.items() if k != "model"}
    s = miio.MiioSurucu(kayit, GIZLI)
    s.ac()
    s.kapat()
    assert [i["method"] for i in cihaz.istekler] == [
        "miIO.info", "set_properties", "set_properties"]


def test_cihazin_modeli_tabloda_yoksa_yazilmaz(cihaz):
    cihaz.model = "xiaomi.airp.mb5"  # ayni ada benzer ama mod numaralari baska
    kayit = {k: v for k, v in CIHAZ.items() if k != "model"}
    s = miio.MiioSurucu(kayit, GIZLI)
    with pytest.raises(miio.MiioHatasi, match="xiaomi.airp.mb5"):
        s.mod("uyku")
    assert [i["method"] for i in cihaz.istekler] == ["miIO.info"]


def test_surucu_kayitli():
    nesneler = surucu.olustur({"x": CIHAZ}, GIZLI)  # ValueError firlatmamali
    assert isinstance(nesneler["x"], miio.MiioSurucu)


def test_ornek_kayitlar_surucuyle_kurulur():
    from pathlib import Path
    ornek = json.loads((Path(miio.__file__).resolve().parents[1]
                        / "cihazlar.ornek.json").read_text(encoding="utf-8"))
    miiolar = {k: c for k, c in ornek.items() if c["surucu"] == "miio"}
    assert "temizleyici_salon" in miiolar
    for kimlik, kayit in miiolar.items():
        assert kayit["model"] in miio.MODELLER
        assert kayit["token_adi"] == "miio_token_" + kimlik
    assert miiolar["temizleyici_salon"]["kroki"] == "temizleyici_salon"
    for kimlik, kayit in miiolar.items():
        miio.MiioSurucu(kayit, {kayit["token_adi"]: TOKEN_HEX})


# --- model tablosu ---

def test_elite_modelleri_ayni_satir():
    for model in ("zhimi.airp.meb1", "xiaomi.airp.meb1", "xiaomi.airp.meb2",
                  "zhimi.airp.meb2"):
        assert miio.MODELLER[model] is miio.MODELLER["zhimi.airp.meb1"]
    satir = miio.MODELLER["zhimi.airp.meb1"]
    # miot-spec.org, urn:miot-spec-v2:device:air-purifier:0000A007:zhimi-meb1:1
    assert satir["ozellikler"] == {
        "guc": (2, 1), "mod": (2, 4), "fan_hizi": (2, 5), "nem": (3, 1),
        "pm25": (3, 4), "sicaklik": (3, 7), "filtre_omru": (4, 1),
        "uyari_sesi": (6, 1), "cocuk_kilidi": (8, 1), "ekran": (13, 2),
        "favori_hiz": (14, 1)}
    assert satir["modlar"] == {"otomatik": 0, "uyku": 1, "favori": 2,
                               "elle": 3}
    assert satir["araliklar"] == {"fan_hizi": (1, 3), "favori_hiz": (0, 14)}


def test_tablo_satirlari_tutarli():
    for model, satir in miio.MODELLER.items():
        ozellikler = satir["ozellikler"]
        assert {"guc", "mod", "pm25", "filtre_omru"} <= set(ozellikler), model
        for ad, (siid, piid) in ozellikler.items():
            assert isinstance(siid, int) and isinstance(piid, int), (model, ad)
        assert len(set(ozellikler.values())) == len(ozellikler), model
        for ad, (en_az, en_cok) in satir["araliklar"].items():
            assert ad in ozellikler and en_az < en_cok, (model, ad)
        assert set(satir["modlar"]) <= set(miio.MOD_ETIKETLERI), model


def test_ikinci_model_yalniz_tablo_satiri(cihaz):
    # Air Purifier 4 Lite: fan hizi ve elle mod yok, favori hiz baska yerde
    cihaz.model = "zhimi.airp.rmb1"
    cihaz.ozellikler[(9, 11)] = 3
    cihaz.ozellikler[(4, 1)] = 55
    s = _surucu(model="zhimi.airp.rmb1")
    s.favori_hiz(20)
    assert cihaz.yazilanlar() == [[(2, 4, 2), (9, 11, 14)]]
    with pytest.raises(miio.MiioHatasi, match="bu modelde"):
        s.fan_hizi(2)
    with pytest.raises(ValueError):
        s.mod("elle")
    d = s.durum()
    assert d["filtre_omru"] == 55 and d["favori_hiz"] == 14
    assert "fan_hizi" not in d


def test_air_purifier_4_favori_araligi(cihaz):
    cihaz.ozellikler[(9, 5)] = 0
    s = _surucu(model="zhimi.airp.mb5")
    s.favori_hiz(14)
    assert cihaz.yazilanlar() == [[(2, 4, 2), (9, 5, 11)]]


# --- panel / eylem listesi ---

def test_air_purifier_4_pro_satiri(cihaz):
    # miot-spec.org ...:zhimi-vb4:1 ve :2 — kimlikler 4 (mb5) ile ayni
    satir = miio.MODELLER["zhimi.airp.vb4"]
    assert satir["ad"] == "Xiaomi Smart Air Purifier 4 Pro"
    dort = miio.MODELLER["zhimi.airp.mb5"]
    assert dort["ad"] == "Xiaomi Smart Air Purifier 4"
    for alan in ("ozellikler", "modlar", "araliklar", "ekran"):
        assert satir[alan] == dort[alan]
    cihaz.ozellikler[(9, 5)] = 4
    s = _surucu(model="zhimi.airp.vb4")
    s.favori_hiz(99)
    assert cihaz.yazilanlar() == [[(2, 4, 2), (9, 5, 11)]]
    s.fan_hizi(2)
    assert cihaz.yazilanlar()[-1] == [(2, 4, 3), (2, 5, 2)]


def test_air_purifier_4_compact_satiri(cihaz):
    # miot-spec.org ...:xiaomi-cpa4:1 ve :2 — fan kademesi, elle mod,
    # sicaklik, nem yok; favori hiz 9.11 (0-14)
    satir = miio.MODELLER["xiaomi.airp.cpa4"]
    assert satir["ozellikler"] == {
        "guc": (2, 1), "mod": (2, 4), "pm25": (3, 4), "filtre_omru": (4, 1),
        "uyari_sesi": (6, 1), "cocuk_kilidi": (8, 1), "ekran": (13, 2),
        "favori_hiz": (9, 11)}
    assert satir["modlar"] == {"otomatik": 0, "uyku": 1, "favori": 2}
    assert satir["araliklar"] == {"favori_hiz": (0, 14)}
    cihaz.ozellikler[(9, 11)] = 3
    s = _surucu(model="xiaomi.airp.cpa4")
    d = s.durum()
    assert d == {"acik": True, "hava_kalitesi": 12, "mod": "otomatik",
                 "filtre_omru": 87, "favori_hiz": 3, "ekran": "parlak",
                 "cocuk_kilidi": False, "uyari_sesi": False}
    okunan = {(p["siid"], p["piid"]) for i in cihaz.istekler
              for p in i["params"]}
    assert okunan == set(satir["ozellikler"].values())  # olmayan sorulmaz
    s.favori_hiz(20)
    assert cihaz.yazilanlar() == [[(2, 4, 2), (9, 11, 14)]]
    with pytest.raises(miio.MiioHatasi, match="fan hızı yok"):
        s.fan_hizi(2)
    with pytest.raises(ValueError, match="otomatik, uyku, favori"):
        s.mod("elle")
    assert len(cihaz.yazilanlar()) == 1


def test_panel_bilgisi_compact_modelde(cihaz):
    s = _surucu(model="xiaomi.airp.cpa4")
    b = s.EYLEM_BILGI
    assert [o[1] for o in b["mod"]["oneriler"]] == ["otomatik", "uyku",
                                                    "favori"]
    assert (b["favori_hiz"]["en_az"], b["favori_hiz"]["en_cok"]) == (0, 14)
    assert "tip" not in b["fan_hizi"]


def test_eylem_listesi_yalniz_sozlesme():
    adlar = {e["ad"] for e in surucu.eylem_listesi(_surucu())}
    assert adlar == {"ac", "kapat", "durum", "mod", "fan_hizi", "favori_hiz",
                     "ekran", "cocuk_kilidi", "uyari_sesi"}


def test_panel_bilgisi_modele_gore():
    s = _surucu()
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert bilgi["mod"]["tip"] == "secenek"
    assert [o["deger"] for o in bilgi["mod"]["oneriler"]] == [
        "otomatik", "uyku", "favori", "elle"]
    assert bilgi["mod"]["oneriler"][0]["etiket"] == "Otomatik"
    assert (bilgi["fan_hizi"]["tip"], bilgi["fan_hizi"]["en_az"],
            bilgi["fan_hizi"]["en_cok"]) == ("aralik", 1, 3)
    assert (bilgi["favori_hiz"]["en_az"],
            bilgi["favori_hiz"]["en_cok"]) == (0, 14)
    assert bilgi["favori_hiz"]["durum_alani"] == "favori_hiz"
    assert bilgi["ekran"]["grup"] == "diger"
    assert [o["deger"] for o in bilgi["ekran"]["oneriler"]] == [
        "kapali", "kisik", "parlak"]
    json.dumps(bilgi)  # /cihazlar yanitina girer


def test_panel_bilgisi_lite_modelde_mod_secenekleri():
    s = _surucu(model="zhimi.airp.rmb1")
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert [o["deger"] for o in bilgi["mod"]["oneriler"]] == [
        "otomatik", "uyku", "favori"]
    assert (bilgi["favori_hiz"]["en_az"],
            bilgi["favori_hiz"]["en_cok"]) == (0, 14)


def test_panel_bilgisi_model_bilinmeden_aga_cikmaz(cihaz):
    kayit = {k: v for k, v in CIHAZ.items() if k != "model"}
    s = miio.MiioSurucu(kayit, GIZLI)
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert bilgi["mod"]["etiket"] == "Mod"
    assert cihaz.adresler == []
