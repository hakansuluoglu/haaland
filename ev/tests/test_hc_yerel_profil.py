"""ev/homeconnect_yerel/profil.py — profil zip'i, anahtar, XML ayristirma.

Fikstur: elle yazilmis SENTETIK DeviceDescription / FeatureMapping XML'leri
(ev/tests/veri/homeconnect/ORNEK01_*, uydurma model; uretici dosyasi degil).
Zip'teki JSON ve anahtar da SAHTE (hc_sahte.profil_zip).
"""
import base64
import json

import pytest

from ev.homeconnect_yerel import profil as pr
from ev.tests import hc_sahte


@pytest.fixture(scope="module")
def profil(tmp_path_factory):
    yol = tmp_path_factory.mktemp("profil") / "p.zip"
    return pr.oku(hc_sahte.profil_zip(yol))


@pytest.fixture(scope="module")
def ac(profil):
    return profil.aciklama


# --- zip + anahtar ---

def test_profil_alanlari_ve_dolgusuz_anahtar(profil):
    assert len(hc_sahte.ANAHTAR_B64) == 43              # gercekteki gibi
    assert profil.anahtar == hc_sahte.ANAHTAR
    assert profil.iv is None
    assert profil.baglanti == "TLS"
    assert (profil.marka, profil.tur, profil.vib) == ("ORNEK",
                                                       "CoffeeMaker",
                                                       "ORNEK01")
    assert profil.ha_id == hc_sahte.PROFIL_HA_ID


def test_anahtar_repr_ve_strde_gorunmez(profil):
    for metin in (repr(profil), str(profil)):
        for bicim in (hc_sahte.ANAHTAR_B64, hc_sahte.ANAHTAR.hex(),
                      base64.b64encode(hc_sahte.ANAHTAR).decode()):
            assert bicim not in metin
        assert "32 bayt" in metin


def test_gizlenecekler_anahtarin_her_bicimi_ve_kimlikler(profil):
    g = profil.gizlenecekler
    for bicim in (hc_sahte.ANAHTAR_B64, hc_sahte.ANAHTAR.hex(),
                  base64.b64encode(hc_sahte.ANAHTAR).decode(),
                  hc_sahte.PROFIL_HA_ID, hc_sahte.PROFIL_MAC):
        assert bicim in g


@pytest.mark.parametrize("metin", ["", "   ", None, "!!!***"])
def test_bozuk_anahtar_metni_anahtarsiz_hata(metin):
    with pytest.raises(pr.ProfilHatasi) as bilgi:
        pr.anahtar_coz(metin)
    if metin:
        assert metin not in str(bilgi.value)


def test_anahtar_dolgulu_da_cozulur():
    dolgulu = base64.urlsafe_b64encode(hc_sahte.ANAHTAR).decode()
    assert pr.anahtar_coz(dolgulu) == hc_sahte.ANAHTAR


def test_aes_profili_iv_ile(tmp_path):
    iv = bytes(range(16))
    bilgi = hc_sahte.profil_bilgisi(
        connectionType="AES",
        iv=base64.urlsafe_b64encode(iv).decode().rstrip("="))
    profil = pr.oku(hc_sahte.profil_zip(tmp_path / "a.zip", bilgi))
    assert profil.baglanti == "AES" and profil.iv == iv
    assert iv.hex() in profil.gizlenecekler


def test_aes_profili_ivsiz_hata(tmp_path):
    bilgi = hc_sahte.profil_bilgisi(connectionType="AES")
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(hc_sahte.profil_zip(tmp_path / "a.zip", bilgi))


def test_dosya_adi_alanlari_yoksa_sonekle_bulunur(tmp_path):
    bilgi = hc_sahte.profil_bilgisi(featureMappingFileName=None,
                                    deviceDescriptionFileName="yok.xml")
    profil = pr.oku(hc_sahte.profil_zip(tmp_path / "a.zip", bilgi))
    assert profil.aciklama.bilgi["model"] == "ORNEK01"


def test_eksik_xml_hata(tmp_path):
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(hc_sahte.profil_zip(tmp_path / "a.zip", dd=False))


def test_profil_jsonu_yoksa_ya_da_ikiyse_hata(tmp_path):
    import zipfile
    yol = tmp_path / "bos.zip"
    with zipfile.ZipFile(yol, "w") as arsiv:
        arsiv.writestr("x_FeatureMapping.xml", "<a/>")
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(yol)
    iki = hc_sahte.profil_zip(tmp_path / "iki.zip", ek={
        "baska.json": json.dumps(hc_sahte.profil_bilgisi(haId="2"))})
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(iki)


def test_anahtarsiz_json_gormezden_gelinir(tmp_path):
    yol = hc_sahte.profil_zip(tmp_path / "a.zip",
                              ek={"notlar.json": json.dumps({"a": 1})})
    assert pr.oku(yol).anahtar == hc_sahte.ANAHTAR


def test_zip_degilse_hata(tmp_path):
    yol = tmp_path / "x.zip"
    yol.write_bytes(b"bu bir zip degil")
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(yol)
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(tmp_path / "olmayan.zip")


def test_buyuk_uye_reddedilir(tmp_path, monkeypatch):
    monkeypatch.setattr(pr, "AZAMI_UYE", 1000)
    with pytest.raises(pr.ProfilHatasi):
        pr.oku(hc_sahte.profil_zip(tmp_path / "a.zip"))


def test_dosyalar_karisirsa_hata():
    dd = hc_sahte.PROFIL_DD.read_bytes()
    fm = hc_sahte.PROFIL_FM.read_bytes()
    with pytest.raises(pr.ProfilHatasi):
        pr.aciklama_oku(fm, dd)
    with pytest.raises(pr.ProfilHatasi):
        pr.aciklama_oku(b"<device", fm)


# --- FeatureMapping / DeviceDescription ---

def test_bilgi_ve_sayilar(ac):
    assert ac.bilgi == {"tur": "CoffeeMaker", "marka": "ORNEK",
                        "model": "ORNEK01", "surum": "1", "revizyon": "0"}
    # sentetik fiksturun kendi boyutu (4 favori, 35 icecek, 5 temizlik)
    assert (len(ac.durumlar), len(ac.ayarlar), len(ac.olaylar),
            len(ac.komutlar), len(ac.secenekler), len(ac.programlar)) == (
        14, 14, 8, 6, 10, 44)
    assert all(k["ad"] for k in ac.ogeler.values())     # her UID'nin adi var


def test_uid_onaltilik_teldeki_ondalik(ac):
    assert ac.uid("BSH.Common.Status.OperationState") == 0x0228 == 552
    assert ac.ad(552) == "BSH.Common.Status.OperationState"
    assert ac.ad("552") == "BSH.Common.Status.OperationState"
    assert ac.uid("BSH.Common.Setting.PowerState") == 539
    assert ac.ad(999999) is None


def test_hata_adlari_xinclude_fallbackindeki_error_karismaz(ac):
    assert all(isinstance(k, int) for k in ac.hatalar)
    assert ac.hatalar[537] == "BSH.Common.Error.RemoteControlNotActive"
    assert not any("xinclude" in ad for ad in ac.hatalar.values())


def test_programlar_gruplar(ac):
    gruplar = {}
    for p in ac.programlar.values():
        gruplar.setdefault(p["grup"].rsplit(".", 1)[-1], []).append(p["ad"])
    assert {k: len(v) for k, v in gruplar.items()} == {
        "Favorites": 4, "Beverages": 11, "CoffeeWorld": 24,
        "CleaningModes": 5}
    kahve = ac.programlar[ac.uid(
        "ConsumerProducts.CoffeeMaker.Program.Beverage.Coffee")]
    assert kahve["grup"] == "ConsumerProducts.CoffeeMaker.ProgramGroup." \
                           "Beverages"
    adlar = [s["ad"].rsplit(".", 1)[-1] for s in kahve["secenekler"]]
    assert "BeanAmount" in adlar and "FillQuantity" in adlar
    ust = ac.gruplar[kahve["grup_uid"]]["ust"]
    assert ac.gruplar[ust]["ad"] == "BSH.Common.Root.ProgramGroup"


def test_icerik_turleri_kendi_adlarimizla():
    """refCID -> icerik turu tablosu bizim Turkce adlarimizla (cihazin
    sayisal kodlari protokol bilgisidir; adlar baska bir projeden alinmaz).
    Yazma kapisi (yazma.py) ve kahve.py bu adlarla karar verir."""
    assert pr.ICERIK_TURLERI[0x01] == "mantiksal"
    assert pr.ICERIK_TURLERI[0x03] == "sayim"
    assert pr.ICERIK_TURLERI[0x14] == "hacim"
    for ad in pr.ICERIK_TURLERI.values():
        assert ad.isascii() and ad == ad.lower(), ad


def test_program_secenegi_genel_tarifle_birlesir_alt_sayim(ac):
    oran = ac.uid("ConsumerProducts.CoffeeMaker.Option.CoffeeMilkRatio")
    genel = ac.secenekler[oran]
    ozel = [s for p in ac.programlar.values() for s in p["secenekler"]
            if s["uid"] == oran and s.get("sayim") == 0x1017]
    assert ozel, "alt sayimli (subsetOf) program secenegi fiksturde olmali"
    s = ozel[0]
    assert s["icerik"] == "sayim"                  # genelden geldi
    assert s["erisim"] == "readwrite"
    assert (s["min"], s["max"]) != (genel["min"], genel["max"])
    # 0x1017 FeatureMapping'de yok: adlar subsetOf=0x1007'den
    assert 0x1017 in ac.sayimlar and ac.sayimlar[0x1017]["alt_kume"] == 0x1007
    assert set(s["degerler"]) < set(genel["degerler"])
    assert all(ad.endswith("Percent") for ad in s["degerler"].values())


def test_erisim_bayraklari(ac):
    assert all(k.get("erisim") == "writeonly" for k in ac.komutlar.values())
    assert ac.aktif_program["erisim"] == "read"
    assert ac.secili_program["erisim"] == "readwrite"
    guc = ac.ayarlar[539]
    assert guc["erisim"] == "readwrite" and guc["degerler"] == {
        2: "On", 3: "Standby"}
    assert ac.durumlar[552]["erisim"] == "read"
    secenek = ac.secenekler[ac.uid(
        "ConsumerProducts.CoffeeMaker.Option.FillQuantity")]
    assert {"min", "max", "adim"} <= set(secenek)


def test_deger_coz(ac):
    assert ac.deger_coz(552, 3) == "Run"
    assert ac.deger_coz(552, "3") == "Run"
    assert ac.deger_coz(552, 99) == 99                    # bilinmeyen uye
    cocuk = ac.uid("BSH.Common.Setting.ChildLock")
    assert ac.deger_coz(cocuk, "true") is True
    assert ac.deger_coz(cocuk, 0) is False
    son = ac.uid("ConsumerProducts.CoffeeMaker.Status.LastSelectedBeverage")
    kahve = ac.uid("ConsumerProducts.CoffeeMaker.Program.Beverage.Coffee")
    assert ac.deger_coz(son, kahve) == ac.ad(kahve)
    assert ac.deger_coz(257, kahve) == ac.ad(kahve)       # secili program
    assert ac.deger_coz(257, 0) is None
    assert ac.deger_coz(60000, 7) == 7                    # profilde yok
    assert ac.deger_coz(552, None) is None


def test_nesne_coz_bilinen_tirnak_kusuru():
    assert pr.nesne_coz('[{"a":1}]"') == [{"a": 1}]
    assert pr.nesne_coz('{"a":[1,2]"}') == {"a": [1, 2]}
    assert pr.nesne_coz("[bozuk") == "[bozuk"
    assert pr.nesne_coz("duz metin") == "duz metin"
    assert pr.nesne_coz(5) == 5
