"""Ogrenilenler dosyasi (ev/ogrenilen.json): yukle() ustune uygular, Ogrenilen
yazar. Hepsi tmp_path'te; depodaki gercek dosyalara dokunulmaz."""
import datetime
import json

import pytest

from ev import kayit
from ev.tests import ornekler

CIHAZLAR = {
    "tv_sol": {"ad": "TV solu", "oda": "salon", "tur": "isik",
               "surucu": "wiz", "adres": "192.168.1.65",
               "mac": "00:00:5e:00:53:91"},
    "soundbar": {"ad": "Soundbar", "oda": "salon", "tur": "diger",
                 "surucu": "cast", "adres": "192.168.1.72"},
    "klima": {"ad": "Klima", "oda": "salon", "tur": "klima",
              "surucu": "samsung_klima", "adres": "192.168.1.64"},
    "kahve": {"ad": "Kahve", "oda": "mutfak", "tur": "diger",
              "surucu": "smartthings"},
}


def _kur(tmp_path, ogrenilen=None, cihazlar=None):
    c = tmp_path / "cihazlar.json"
    c.write_text(json.dumps(cihazlar or CIHAZLAR), encoding="utf-8")
    if ogrenilen is not None:
        (tmp_path / "ogrenilen.json").write_text(
            ogrenilen if isinstance(ogrenilen, str)
            else json.dumps(ogrenilen), encoding="utf-8")
    return c


def _yukle(tmp_path, **k):
    cihazlar, _ = kayit.yukle(tmp_path / "cihazlar.json",
                              tmp_path / "yok.json", **k)
    return cihazlar


# --- yukle: ustune uygulama ---

def test_dosya_yoksa_kayit_oldugu_gibi(tmp_path):
    _kur(tmp_path)
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.65"


def test_ogrenilen_adres_ve_kimlik_uygulanir(tmp_path):
    _kur(tmp_path, {
        "_not": "aciklama",
        "tv_sol": {"adres": "192.168.1.75", "kayitli_adres": "192.168.1.65"},
        "soundbar": {"alanlar": {"cast_kimligi": "ssdp_udn:abc",
                                 "ag_mac": "a4:b5:c6:d7:e8:f9"}}})
    cihazlar = _yukle(tmp_path)
    assert cihazlar["tv_sol"]["adres"] == "192.168.1.75"
    assert cihazlar["soundbar"]["cast_kimligi"] == "ssdp_udn:abc"
    assert cihazlar["soundbar"]["ag_mac"] == "a4:b5:c6:d7:e8:f9"
    assert cihazlar["soundbar"]["adres"] == "192.168.1.72"
    assert "_not" not in cihazlar


def test_elle_duzeltilen_adres_ogrenileni_ezer(tmp_path):
    """cihazlar.json'daki adres ogrenildigi andaki adres degilse (kullanici
    sonradan modemden sabitleyip elle yazmis) ogrenilen adres yok sayilir."""
    _kur(tmp_path, {"tv_sol": {"adres": "192.168.1.75",
                               "kayitli_adres": "192.168.1.99"}})
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.65"


@pytest.mark.parametrize("giris", [
    {"adres": "192.168.1.75"},                                  # taban yok
    {"adres": "evil.example.com", "kayitli_adres": "192.168.1.65"},
    {"adres": "::1", "kayitli_adres": "192.168.1.65"},
    {"adres": 7, "kayitli_adres": "192.168.1.65"},
    {"adres": None, "kayitli_adres": "192.168.1.65"},
    "metin", ["liste"], None])
def test_gecersiz_adres_girisi_yok_sayilir(tmp_path, giris):
    _kur(tmp_path, {"tv_sol": giris})
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.65"


def test_kayitta_olan_alan_degistirilmez_ve_izinsiz_alan_eklenmez(tmp_path):
    _kur(tmp_path, {"tv_sol": {"alanlar": {
        "mac": "aa:bb:cc:dd:ee:ff",          # kayitta var: dokunulmaz
        "surucu": "miio", "ad": "Baska", "token_adi": "x",   # izinsiz
        "yeelight_id": "", "miio_kimligi": 5,                # gecersiz deger
        "ag_mac": "00:00:5e:00:53:91"}}})
    cihaz = _yukle(tmp_path)["tv_sol"]
    assert cihaz["mac"] == "00:00:5e:00:53:91"
    assert cihaz["surucu"] == "wiz" and cihaz["ad"] == "TV solu"
    assert "token_adi" not in cihaz and "yeelight_id" not in cihaz
    assert "miio_kimligi" not in cihaz
    assert cihaz["ag_mac"] == "00:00:5e:00:53:91"


def test_kayittaki_yer_tutucu_ogrenilene_engel_degil(tmp_path):
    """Ornek kayittan kalan "DOLDUR" deger sayilmaz: ogrenilen kimlik onun
    yerine gecer (gercek deger yazilmissa yine dokunulmaz)."""
    cihazlar = dict(CIHAZLAR, soundbar=dict(CIHAZLAR["soundbar"],
                                            cast_kimligi="DOLDUR"))
    _kur(tmp_path, {"soundbar": {"alanlar": {"cast_kimligi": "ssdp_udn:x"}}},
         cihazlar=cihazlar)
    assert _yukle(tmp_path)["soundbar"]["cast_kimligi"] == "ssdp_udn:x"
    assert kayit.yer_tutucu_mu(" doldur ") and not kayit.yer_tutucu_mu("x")


def test_token_adi_yalniz_klimaya_ve_yalniz_yoksa(tmp_path):
    _kur(tmp_path, {
        "klima": {"alanlar": {"token_adi": "samsung_klima_token_192_168_1_64"}},
        "soundbar": {"alanlar": {"token_adi": "baska"}}})
    cihazlar = _yukle(tmp_path)
    assert cihazlar["klima"]["token_adi"] == "samsung_klima_token_192_168_1_64"
    assert "token_adi" not in cihazlar["soundbar"]


def test_adresi_olmayan_cihaza_adres_eklenmez(tmp_path):
    _kur(tmp_path, {"kahve": {"adres": "192.168.1.60",
                              "kayitli_adres": None}})
    assert "adres" not in _yukle(tmp_path)["kahve"]


def test_bilinmeyen_cihaz_girisi_yok_sayilir(tmp_path):
    _kur(tmp_path, {"eski_lamba": {"adres": "192.168.1.67",
                                   "kayitli_adres": "192.168.1.66"}})
    assert set(_yukle(tmp_path)) == set(CIHAZLAR)


@pytest.mark.parametrize("icerik", ["{bozuk json", "[1, 2]", "", "\"metin\""])
def test_bozuk_dosya_uyariyla_yok_sayilir(tmp_path, capsys, icerik):
    _kur(tmp_path, icerik)
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.65"
    assert "ogrenilen.json" in capsys.readouterr().err


def test_ogrenilen_dosya_false_ham_kaydi_verir(tmp_path):
    _kur(tmp_path, {"tv_sol": {"adres": "192.168.1.75",
                               "kayitli_adres": "192.168.1.65"}})
    assert _yukle(tmp_path, ogrenilen_dosya=False)["tv_sol"]["adres"] \
        == "192.168.1.65"


def test_varsayilan_ogrenilen_dosyasi_cihaz_dosyasinin_yaninda(tmp_path):
    """Gecici cihazlar.json ile yukle(), makinenin gercek ev/ogrenilen.json
    dosyasina BAKMAZ."""
    assert kayit.ogrenilen_dosyasi(tmp_path / "cihazlar.json") \
        == tmp_path / "ogrenilen.json"
    assert kayit.ogrenilen_dosyasi() == kayit.KOK / "ogrenilen.json"


# --- Ogrenilen: yazma ---

def _yazar(tmp_path):
    return kayit.Ogrenilen(
        cihaz_dosya=tmp_path / "cihazlar.json",
        saat=lambda: datetime.datetime(2026, 1, 1, 12, 0, 0))


def _dosya(tmp_path):
    return json.loads((tmp_path / "ogrenilen.json").read_text("utf-8"))


def test_adres_yaz_kayitli_adresi_yanina_yazar(tmp_path):
    _kur(tmp_path)
    _yazar(tmp_path).adres_yaz("tv_sol", "192.168.1.75")
    veri = _dosya(tmp_path)
    assert veri["tv_sol"] == {"adres": "192.168.1.75",
                              "kayitli_adres": "192.168.1.65",
                              "zaman": "2026-01-01T12:00:00"}
    assert "ev servisi yazar" in veri["_not"]
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.75"
    # cihazlar.json'a dokunulmadi
    assert json.loads((tmp_path / "cihazlar.json").read_text("utf-8")) \
        == CIHAZLAR
    assert not (tmp_path / "ogrenilen.json.yeni").exists()


def test_adres_yaz_ikinci_degisimde_taban_hep_cihazlar_json(tmp_path):
    _kur(tmp_path)
    yazar = _yazar(tmp_path)
    yazar.adres_yaz("tv_sol", "192.168.1.75")
    yazar.adres_yaz("tv_sol", "192.168.1.51")
    assert _dosya(tmp_path)["tv_sol"]["adres"] == "192.168.1.51"
    assert _dosya(tmp_path)["tv_sol"]["kayitli_adres"] == "192.168.1.65"
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.51"


def test_adres_yaz_kayitli_adrese_donunce_ogrenilen_silinir(tmp_path):
    _kur(tmp_path)
    yazar = _yazar(tmp_path)
    yazar.alan_yaz("tv_sol", "ag_mac", "00:00:5e:00:53:91")
    yazar.adres_yaz("tv_sol", "192.168.1.75")
    yazar.adres_yaz("tv_sol", "192.168.1.65")
    giris = _dosya(tmp_path)["tv_sol"]
    assert "adres" not in giris and "kayitli_adres" not in giris
    assert giris["alanlar"] == {"ag_mac": "00:00:5e:00:53:91"}


def test_adres_yaz_son_bilgi_de_gidince_giris_silinir(tmp_path):
    _kur(tmp_path)
    yazar = _yazar(tmp_path)
    yazar.adres_yaz("tv_sol", "192.168.1.75")
    yazar.adres_yaz("tv_sol", "192.168.1.65")
    assert "tv_sol" not in _dosya(tmp_path)


def test_adres_yaz_diger_girisleri_korur(tmp_path):
    _kur(tmp_path, {"soundbar": {"alanlar": {"cast_kimligi": "ssdp_udn:abc"}}})
    _yazar(tmp_path).adres_yaz("tv_sol", "192.168.1.75")
    veri = _dosya(tmp_path)
    assert veri["soundbar"] == {"alanlar": {"cast_kimligi": "ssdp_udn:abc"}}
    assert veri["tv_sol"]["adres"] == "192.168.1.75"


@pytest.mark.parametrize("kimlik", ["yok_boyle", "kahve"])
def test_adres_yaz_kayitli_adres_okunamazsa_yazmaz(tmp_path, kimlik):
    _kur(tmp_path)
    with pytest.raises(OSError):
        _yazar(tmp_path).adres_yaz(kimlik, "192.168.1.75")
    assert not (tmp_path / "ogrenilen.json").exists()


@pytest.mark.parametrize("adres", ["robot.local", "", None, "::1", "1.2.3"])
def test_adres_yaz_gecersiz_adresi_reddeder(tmp_path, adres):
    _kur(tmp_path)
    with pytest.raises(ValueError):
        _yazar(tmp_path).adres_yaz("tv_sol", adres)


def test_alan_yaz_bir_kez_ogrenir_degistirmez(tmp_path):
    _kur(tmp_path)
    yazar = _yazar(tmp_path)
    assert yazar.alan_yaz("soundbar", "cast_kimligi", "ssdp_udn:abc") is True
    assert yazar.alan_yaz("soundbar", "cast_kimligi", "ssdp_udn:BASKA") is False
    assert _dosya(tmp_path)["soundbar"]["alanlar"] == {
        "cast_kimligi": "ssdp_udn:abc"}
    assert _yukle(tmp_path)["soundbar"]["cast_kimligi"] == "ssdp_udn:abc"


def test_alan_yaz_izinsiz_alani_ve_gecersiz_degeri_reddeder(tmp_path):
    _kur(tmp_path)
    yazar = _yazar(tmp_path)
    for alan in ("adres", "surucu", "ad", "webos_anahtar"):
        with pytest.raises(ValueError):
            yazar.alan_yaz("tv_sol", alan, "x")
    for deger in ("", None, 5, "x" * 500, []):
        with pytest.raises(ValueError):
            yazar.alan_yaz("tv_sol", "ag_mac", deger)
    assert not (tmp_path / "ogrenilen.json").exists()


def test_yazma_bozuk_dosyanin_ustune_temiz_baslar(tmp_path, capsys):
    _kur(tmp_path, "{bozuk")
    _yazar(tmp_path).adres_yaz("tv_sol", "192.168.1.75")
    assert _dosya(tmp_path)["tv_sol"]["adres"] == "192.168.1.75"


def test_yazma_yarida_kalirsa_eski_dosya_durur(tmp_path, monkeypatch):
    _kur(tmp_path, {"tv_sol": {"adres": "192.168.1.75",
                               "kayitli_adres": "192.168.1.65"}})
    onceki = (tmp_path / "ogrenilen.json").read_text("utf-8")

    def patla(kaynak, hedef):
        raise OSError("disk dolu")

    monkeypatch.setattr(kayit.os, "replace", patla)
    with pytest.raises(OSError):
        _yazar(tmp_path).adres_yaz("tv_sol", "192.168.1.51")
    assert (tmp_path / "ogrenilen.json").read_text("utf-8") == onceki
    assert not (tmp_path / "ogrenilen.json.yeni").exists()


def test_ornek_cihazlar_json_ogrenilenle_de_yuklenir(tmp_path):
    """Ornek kayit (yalniz okunur) + gecici ogrenilenler: adres uygulanir,
    diger alanlar oldugu gibi kalir."""
    ham = json.loads(ornekler.CIHAZLAR.read_text(encoding="utf-8"))
    ogrenilen = tmp_path / "ogrenilen.json"
    ogrenilen.write_text(json.dumps({"lambader": {
        "adres": "192.168.1.123",
        "kayitli_adres": ham["lambader"]["adres"]}}), encoding="utf-8")
    cihazlar, _ = kayit.yukle(ornekler.CIHAZLAR, tmp_path / "yok.json",
                              ogrenilen_dosya=ogrenilen)
    assert cihazlar["lambader"]["adres"] == "192.168.1.123"
    assert cihazlar["lambader"]["mac"] == ham["lambader"]["mac"]
    assert cihazlar["salon_avize"]["adres"] == ham["salon_avize"]["adres"]


# --- ev agi girisi ("_ev_agi"): cihaz degil, cihaz yazmalarinda kaybolmaz ---

GECIT = {"adres": "192.168.1.1", "mac": "aa:bb:cc:dd:ee:01",
         "zaman": "2026-01-01T12:00:00"}


def test_ev_agi_yaz_ve_oku(tmp_path):
    _kur(tmp_path)
    y = _yazar(tmp_path)
    assert y.ev_agi_oku() == []
    y.ev_agi_yaz("192.168.1.1", "AA-BB-CC-DD-EE-01")       # yazim sadelesir
    assert y.ev_agi_oku() == [GECIT]
    assert _dosya(tmp_path)["_ev_agi"] == {"gecitler": [GECIT]}
    assert "_not" in _dosya(tmp_path)


def test_ev_agi_cihaz_sayilmaz_kayda_uygulanmaz(tmp_path):
    _kur(tmp_path, {"_ev_agi": {"gecitler": [GECIT]}})
    assert kayit.ogrenilen_oku(tmp_path / "ogrenilen.json") == {}
    assert set(_yukle(tmp_path)) == set(CIHAZLAR)
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.65"


def test_cihaz_yazmasi_ev_agini_silmez(tmp_path):
    """Sira 1: once ev agi, sonra cihaz adresi/kimligi."""
    _kur(tmp_path)
    y = _yazar(tmp_path)
    y.ev_agi_yaz("192.168.1.1", "aa:bb:cc:dd:ee:01")
    y.adres_yaz("tv_sol", "192.168.1.75")
    y.alan_yaz("soundbar", "cast_kimligi", "ssdp_udn:abc")
    assert y.ev_agi_oku() == [GECIT]
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.75"
    y.adres_yaz("tv_sol", "192.168.1.65")      # giris silinir; ev agi kalir
    assert y.ev_agi_oku() == [GECIT]


def test_ev_agi_yazmasi_cihaz_girislerini_silmez(tmp_path):
    """Sira 2: once cihazlar, sonra ev agi."""
    _kur(tmp_path)
    y = _yazar(tmp_path)
    y.adres_yaz("tv_sol", "192.168.1.75")
    y.alan_yaz("soundbar", "cast_kimligi", "ssdp_udn:abc")
    y.ev_agi_yaz("192.168.1.1", "aa:bb:cc:dd:ee:01")
    cihazlar = _yukle(tmp_path)
    assert cihazlar["tv_sol"]["adres"] == "192.168.1.75"
    assert cihazlar["soundbar"]["cast_kimligi"] == "ssdp_udn:abc"
    assert y.ev_agi_oku() == [GECIT]


def test_ev_agi_yenisi_basa_ayni_mac_yinelenmez_en_cok_dort(tmp_path):
    _kur(tmp_path)
    y = _yazar(tmp_path)
    for i in range(1, 7):
        y.ev_agi_yaz("192.168.1.1", "aa:bb:cc:dd:ee:%02d" % i)
    maclar = [g["mac"] for g in y.ev_agi_oku()]
    assert maclar == ["aa:bb:cc:dd:ee:06", "aa:bb:cc:dd:ee:05",
                      "aa:bb:cc:dd:ee:04", "aa:bb:cc:dd:ee:03"]
    y.ev_agi_yaz("192.168.1.254", "aa:bb:cc:dd:ee:04")     # ayni MAC: basa
    assert [g["mac"] for g in y.ev_agi_oku()] == [
        "aa:bb:cc:dd:ee:04", "aa:bb:cc:dd:ee:06", "aa:bb:cc:dd:ee:05",
        "aa:bb:cc:dd:ee:03"]
    assert y.ev_agi_oku()[0]["adres"] == "192.168.1.254"


def test_ev_agi_degistir_oncekileri_siler_unut_hepsini(tmp_path):
    _kur(tmp_path)
    y = _yazar(tmp_path)
    y.adres_yaz("tv_sol", "192.168.1.75")
    y.ev_agi_yaz("192.168.1.1", "aa:bb:cc:dd:ee:01")
    y.ev_agi_yaz("192.168.1.1", "aa:bb:cc:dd:ee:02", degistir=True)
    assert [g["mac"] for g in y.ev_agi_oku()] == ["aa:bb:cc:dd:ee:02"]
    y.ev_agi_unut()
    assert y.ev_agi_oku() == [] and "_ev_agi" not in _dosya(tmp_path)
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.75"


@pytest.mark.parametrize("adres, mac", [
    ("modem.local", "aa:bb:cc:dd:ee:01"), ("192.168.1.1", "bozuk"),
    ("192.168.1.1", "ff:ff:ff:ff:ff:ff"), (None, None)])
def test_ev_agi_yaz_gecersizi_reddeder(tmp_path, adres, mac):
    _kur(tmp_path)
    with pytest.raises(ValueError):
        _yazar(tmp_path).ev_agi_yaz(adres, mac)
    assert not (tmp_path / "ogrenilen.json").exists()


@pytest.mark.parametrize("giris", [
    "metin", [], {"gecitler": "metin"}, {"gecitler": [7, None, "x"]},
    {"gecitler": [{"adres": "modem", "mac": "aa:bb:cc:dd:ee:01"}]},
    {"gecitler": [{"adres": "192.168.1.1", "mac": "bozuk"}]},
    {"gecitler": [{"adres": "192.168.1.1"}]}])
def test_bozuk_ev_agi_girisi_taninmadi_sayilir(tmp_path, giris):
    """Elle bozulmus giris ev agini "taniniyor" yapamaz (kapali taraf)."""
    _kur(tmp_path, {"_ev_agi": giris,
                    "tv_sol": {"adres": "192.168.1.75",
                               "kayitli_adres": "192.168.1.65"}})
    assert _yazar(tmp_path).ev_agi_oku() == []
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.75"


def test_iki_surec_ayni_dosya_birbirinin_yazdigini_ezmez(tmp_path):
    """Calisan servis (A) ile `python -m ev.arac.onar --ev-agi-ogren` (B)
    ayni dosyaya yazar. Her yazma dosyayi yeniden okur: A'nin sonraki cihaz
    yazmasi B'nin yazdigi ev agini, B'nin yazmasi A'nin cihaz girisini
    silmez (bayat kopya geri yazilmaz)."""
    _kur(tmp_path)
    a, b = _yazar(tmp_path), _yazar(tmp_path)
    a.ev_agi_yaz("192.168.1.1", "aa:bb:cc:dd:ee:01")        # eski modem
    a.adres_yaz("tv_sol", "192.168.1.75")
    assert a.ev_agi_oku() == [GECIT]
    b.ev_agi_yaz("192.168.1.254", "aa:bb:cc:dd:ee:02", degistir=True)
    yeni = [{"adres": "192.168.1.254", "mac": "aa:bb:cc:dd:ee:02",
             "zaman": "2026-01-01T12:00:00"}]
    assert _yukle(tmp_path)["tv_sol"]["adres"] == "192.168.1.75"
    a.alan_yaz("soundbar", "cast_kimligi", "ssdp_udn:abc")  # A yine yazar
    a.adres_yaz("klima", "192.168.1.60")
    assert a.ev_agi_oku() == yeni and b.ev_agi_oku() == yeni
    cihazlar = _yukle(tmp_path)
    assert cihazlar["tv_sol"]["adres"] == "192.168.1.75"
    assert cihazlar["klima"]["adres"] == "192.168.1.60"
    assert cihazlar["soundbar"]["cast_kimligi"] == "ssdp_udn:abc"
