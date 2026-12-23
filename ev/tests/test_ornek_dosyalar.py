"""Depodaki ornek dosyalar (ev/*.ornek.json) kendi iclerinde tutarli mi ve
gercek kodla kullanilabilir mi?

Kullanici kurulumda bunlari kopyalayip (cihazlar.json, rutinler.json,
odalar.json, gizli.json) kendi evine gore duzenler; o dosyalar depoda yoktur
ve hicbir test onlara dayanmaz. Rutinlerin sunucu yolundan gecisi
test_sunucu_zaman.py / test_sunucu_mod.py / test_rutin_duzenle.py'de, oda
dosyasi test_sunucu_sayfalar.py'de.
"""
import json
import re

import pytest

from ev import kayit, surucu
from ev.suruculer import dreame, miio, samsung_klima, xiaomi_kamera
from ev.tests import ornekler

MODEL_TABLOLARI = {"miio": miio.MODELLER, "dreame": dreame.MODELLER,
                   "xiaomi_kamera": xiaomi_kamera.MODELLER}


def _kayit():
    cihazlar, _ = kayit.yukle(ornekler.CIHAZLAR, ornekler.KOK / "yok.json",
                              ogrenilen_dosya=False)
    return cihazlar


def test_ornek_kayit_zorunlu_alanlarla_yuklenir_suruculer_var():
    cihazlar = _kayit()
    surucu._suruculer_yukle()
    assert len(cihazlar) >= 10
    for kimlik, c in cihazlar.items():
        assert c["surucu"] in surucu.SURUCULER, kimlik
        assert re.fullmatch(r"[a-z0-9_]{1,32}", kimlik), kimlik
        tablo = MODEL_TABLOLARI.get(c["surucu"])
        if tablo is not None:
            assert c["model"] in tablo, kimlik


def test_ornek_kayit_her_surucuyu_ve_turu_gosterir():
    """Ornek ev panelin her kart turunu ve her surucuyu en az bir kez
    gosterir (ozel isaretli kamera dahil)."""
    cihazlar = _kayit()
    surucu._suruculer_yukle()
    gercekler = {ad for ad, sinif in surucu.SURUCULER.items()
                 if sinif.__module__.startswith("ev.suruculer.")}
    assert {c["surucu"] for c in cihazlar.values()} == gercekler
    assert {c["tur"] for c in cihazlar.values()} >= {
        "isik", "klima", "soundbar", "tv", "temizleyici", "supurge",
        "kamera", "kahve"}
    assert [k for k, c in cihazlar.items() if c.get("ozel") is True] == [
        "kamera_salon"]


def test_ornek_kayitta_gercek_adres_ya_da_kimlik_yok():
    """Adres, MAC, kimlik alanlari yer tutucudur (DOLDUR); ornekte hicbir
    IP / MAC / uzun onaltilik deger yazmaz."""
    metin = ornekler.CIHAZLAR.read_text(encoding="utf-8")
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", metin)
    assert not re.search(r"\b[0-9a-fA-F]{2}([:-][0-9a-fA-F]{2}){5}\b", metin)
    assert not re.search(r"\b[0-9a-fA-F]{12,}\b", metin)
    for kimlik, c in _kayit().items():
        for alan in ("adres", "mac", "hue_id", "kopru_kimligi", "st_id",
                     "did", "bolge"):
            if isinstance(c.get(alan), str):
                assert c[alan] == "DOLDUR", (kimlik, alan)


def _arac_sirlari(cihazlar):
    """Eslestirme araclarinin yazacagi sirlarin SAHTE degerleri: kayit
    alanlariyla birlikte suruculerin kurulmasina yetmeli."""
    gizli = {"smartthings_token": "sahte", "webos_anahtar": "sahte",
             "hue_anahtar": "sahte", "dreame_oturum": {}}
    for c in cihazlar.values():
        if c["surucu"] == "samsung_klima":
            gizli[c.get("token_adi") or samsung_klima.token_adi(
                c["adres"])] = "sahte"
        elif c.get("token_adi"):
            gizli[c["token_adi"]] = "0" * 32
    return gizli


def test_ornek_kayit_eslestirildikten_sonra_her_surucu_kurulur():
    """Kayittaki alanlar yeterli: araclarin yazacagi sirlar eklenince her
    surucu kurulur (kurulurken aga cikilmaz)."""
    cihazlar = _kayit()
    nesneler = surucu.olustur(cihazlar, _arac_sirlari(cihazlar))
    assert set(nesneler) == set(cihazlar)


def test_ornek_gizli_dosya_sir_tasimaz_araclari_anlatir():
    """gizli.ornek.json yalniz yer tutucu tasir: bos ya da aciklama metni
    (bosluklu: hicbir surucu onu gecerli sir saymaz). Bildirim kapali."""
    from ev.suruculer import hue
    gizli = json.loads(ornekler.GIZLI.read_text(encoding="utf-8"))
    assert gizli["ntfy_konu"] == ""
    for ad, deger in gizli.items():
        assert isinstance(deger, str), ad
        assert deger == "" or not hue._anahtar_gecerli_bicimde(deger), ad
    for arac in ("hue_esle", "webos_esle", "klima_esle", "xiaomi_token",
                 "dreame_giris"):
        assert "ev.arac." + arac in gizli["_not"]
    # kayittaki her token_adi notta anlatilan bir onekle baslar
    for c in _kayit().values():
        if c.get("token_adi"):
            assert c["token_adi"].startswith("miio_token_")
    assert "miio_token_" in gizli["_not"]


@pytest.mark.parametrize("dosya", [ornekler.CIHAZLAR, ornekler.RUTINLER,
                                   ornekler.ODALAR, ornekler.GIZLI])
def test_ornek_dosyalar_gecerli_json_ve_sozluk(dosya):
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    assert isinstance(veri, dict) and veri
