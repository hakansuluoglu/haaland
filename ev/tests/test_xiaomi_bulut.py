"""ev/xiaomi_bulut.py — sahte bulutla; gercek ag / hesap YOK."""
import base64
import json

import pytest

from ev import xiaomi_bulut as bulut
from ev.arac import xiaomi_token as x
from ev.tests.xiaomi_bulut_sahte import (BOLGE, DID, GIRIS, SIRLAR,
                                         SahteBulut)


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr(x, "Oturum", patla)


@pytest.fixture()
def sahte():
    return SahteBulut()


def sir_yok(hata):
    for sir in SIRLAR:
        assert sir not in str(hata)


def test_oku_liste_yanitini_dondurur(sahte):
    """api_cagir bu yaniti ({} diye) yutuyordu: result bir LISTE."""
    degerler = bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1), (2, 3), (5, 1)],
                                 oturum=sahte)
    assert degerler == {(2, 1): True, (2, 3): 2, (5, 1): False}
    assert sahte.istekler == [("sg", "/miotspec/prop/get", {"params": [
        {"did": DID, "siid": 2, "piid": 1},
        {"did": DID, "siid": 2, "piid": 3},
        {"did": DID, "siid": 5, "piid": 1}]})]
    assert sahte.hamlar[0]["url"] == (
        "https://sg.api.io.mi.com/app/miotspec/prop/get")


def test_okunamayan_ozellik_none(sahte):
    sahte.kodlar[(2, 3)] = -704042011
    assert bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1), (2, 3)],
                             oturum=sahte) == {(2, 1): True, (2, 3): None}


def test_yaz(sahte):
    assert bulut.ozellik_yaz(GIRIS, BOLGE, DID, 2, 1, False,
                             oturum=sahte) is None
    assert sahte.istekler == [("sg", "/miotspec/prop/set", {"params": [
        {"did": DID, "siid": 2, "piid": 1, "value": False}]})]
    assert sahte.ozellikler[(2, 1)] is False


def test_yaz_islem_suruyor_kodu_da_tamam(sahte):
    sahte.yazma_kodu = 1
    bulut.ozellik_yaz(GIRIS, BOLGE, DID, 3, 1, False, oturum=sahte)


def test_yaz_cihaz_kabul_etmezse(sahte):
    sahte.yazma_kodu = -704220043
    with pytest.raises(bulut.BulutHatasi, match="kabul etmedi") as hata:
        bulut.ozellik_yaz(GIRIS, BOLGE, DID, 2, 1, False, oturum=sahte)
    assert not isinstance(hata.value, bulut.GirisDusmus)
    sir_yok(hata.value)


def test_istek_api_cagir_ile_ayni_baslik_ve_cerezlerle(sahte, monkeypatch):
    """Baslik/cerezler xiaomi_token.api_cagir'dan kopya; orasi degisirse
    bu test duser (iki yer birlikte guncellenir)."""
    bulut.cagir(GIRIS, BOLGE, bulut.OKU, {"params": []}, oturum=sahte)
    bizim = sahte.hamlar[0]
    kayit = {}

    class Yakala:
        def istek(self, yontem, url, **k):
            kayit.update(k, yontem=yontem)
            raise OSError("yeter")
    with pytest.raises(OSError):
        x.api_cagir(Yakala(), GIRIS, BOLGE, bulut.OKU, {"params": []})
    assert kayit["basliklar"] == bizim["basliklar"]
    assert kayit["cerezler"] == bizim["cerezler"]
    assert kayit["yontem"] == bizim["yontem"] == "POST"
    assert sorted(kayit["form"]) == sorted(bizim["form"])


def test_tek_deneme(sahte):
    sahte.hata = TimeoutError("zaman aşımı")
    with pytest.raises(bulut.Ulasilamadi, match="internet var mı"):
        bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)], oturum=sahte)
    assert len(sahte.hamlar) == 1


@pytest.mark.parametrize("hata", [
    OSError("bağlantı kurulamadı (gaierror)"), TimeoutError("x"),
    ConnectionRefusedError("x")])
def test_ag_hatasi_ulasilamadi(sahte, hata):
    sahte.hata = hata
    with pytest.raises(bulut.Ulasilamadi) as yakalanan:
        bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)], oturum=sahte)
    assert str(yakalanan.value) == bulut.ULASILAMADI


@pytest.mark.parametrize("hata", [
    401,
    {"_acik": True, "code": 3, "message": "auth err"},
    {"_acik": True, "code": 2, "message": "x"},
    {"code": 3, "message": "auth err", "result": None},
    {"code": -1, "message": "auth err: token"},
    {"code": -1, "message": "invalid signature"},
    {"code": -1, "message": "SERVICETOKEN_EXPIRED"},
])
def test_dusmus_oturum(sahte, hata):
    sahte.hata = hata
    with pytest.raises(bulut.GirisDusmus) as yakalanan:
        bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)], oturum=sahte)
    assert "Xiaomi girişi düşmüş" in str(yakalanan.value)
    assert "ev.arac.xiaomi_token" in str(yakalanan.value)
    assert len(sahte.hamlar) == 1           # yeniden denemez, giris yapmaz
    sir_yok(yakalanan.value)


def test_eski_servis_tokeni_dusmus_sayilir():
    sahte = SahteBulut(servis_token="yenisi")
    with pytest.raises(bulut.GirisDusmus):
        bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)], oturum=sahte)


def test_bozuk_kayitli_oturum_aga_cikmaz(sahte):
    bozuk = GIRIS._replace(ssecurity="base64 degil!!")
    with pytest.raises(bulut.GirisDusmus, match="bozuk") as hata:
        bulut.ozellik_oku(bozuk, BOLGE, DID, [(2, 1)], oturum=sahte)
    assert sahte.hamlar == []
    assert "base64 degil" not in str(hata.value)


@pytest.mark.parametrize("hata,parca", [
    (500, "HTTP 500"), (403, "HTTP 403"), (b"!!sifre degil!!", "anlaşılmayan"),
    (base64.b64encode(b"cozulunce json degil"), "anlaşılmayan"),
    ({"code": -8, "message": "data type not valid"}, "kod -8"),
    ({"_acik": True, "code": "garip", "message": 5}, "kod ?")])
def test_diger_hatalar_bulut_hatasi(sahte, hata, parca):
    sahte.hata = hata
    with pytest.raises(bulut.BulutHatasi, match=parca) as yakalanan:
        bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)], oturum=sahte)
    assert not isinstance(yakalanan.value,
                          (bulut.GirisDusmus, bulut.Ulasilamadi))
    sir_yok(yakalanan.value)


@pytest.mark.parametrize("sonuc", [
    {}, {"a": 1}, "metin", 5, [], [1], [{"siid": 2}, {"siid": 3}]])
def test_beklenmeyen_result_bicimi(sahte, sonuc):
    sahte.sonuc = sonuc
    with pytest.raises(bulut.BulutHatasi, match="anlaşılmayan"):
        bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)], oturum=sahte)


def test_yanitta_baska_ozellik_varsa_yok_sayilir(sahte):
    sahte.sonuc = [{"did": DID, "siid": 9, "piid": 9, "value": 1, "code": 0}]
    assert bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)],
                             oturum=sahte) == {(2, 1): None}


@pytest.mark.parametrize("bolge", ["", None, "xx", "sg.evil.com/x?",
                                   "sg@kotu", "SG"])
def test_bolge_sabit_listeden(sahte, bolge):
    with pytest.raises(bulut.BulutHatasi, match="bolge"):
        bulut.ozellik_oku(GIRIS, bolge, DID, [(2, 1)], oturum=sahte)
    assert sahte.hamlar == []


@pytest.mark.parametrize("did", ["", None, "12 34", "12&x=1", "1/2", "a" * 41,
                                 "12\n"])
def test_did_bicimi(sahte, did):
    with pytest.raises(bulut.BulutHatasi, match="did"):
        bulut.ozellik_oku(GIRIS, BOLGE, did, [(2, 1)], oturum=sahte)
    with pytest.raises(bulut.BulutHatasi, match="did"):
        bulut.ozellik_yaz(GIRIS, BOLGE, did, 2, 1, True, oturum=sahte)
    assert sahte.hamlar == []


@pytest.mark.parametrize("yol", [
    "/miotspec/action", "/v2/home/home_device_list", "/home/rpc/123",
    "/v2/device/miss_get_vendor", "", "/miotspec/prop/get/../x"])
def test_yalniz_iki_yol_acik(sahte, yol):
    with pytest.raises(bulut.BulutHatasi, match="kapalı"):
        bulut.cagir(GIRIS, BOLGE, yol, {"params": []}, oturum=sahte)
    assert sahte.hamlar == []


def test_istek_govdesi_sifreli(sahte):
    bulut.ozellik_yaz(GIRIS, BOLGE, DID, 2, 1, True, oturum=sahte)
    form = sahte.hamlar[0]["form"]
    assert DID not in json.dumps({k: v for k, v in form.items()
                                  if k != "ssecurity"})
    assert DID not in sahte.hamlar[0]["url"]


def test_varsayilan_oturum_kisa_zamanasimli(monkeypatch, sahte):
    acilan = []

    def ac(zamanasimi):
        acilan.append(zamanasimi)
        return sahte
    monkeypatch.setattr(x, "Oturum", ac)
    bulut.ozellik_oku(GIRIS, BOLGE, DID, [(2, 1)])
    assert acilan == [bulut.ZAMANASIMI_SN] and bulut.ZAMANASIMI_SN <= 10
