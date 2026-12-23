"""ev/arac/kahve_dokum.py — sahte cihaza karsi uctan uca: dokum icerigi,
anahtarin / kimliklerin hicbir ciktiya sizmamasi, salt okuma.

Sahte cihaz 127.0.0.1'de (hc_sahte); evdeki makineye baglanilmaz.
"""
import base64
import json

import pytest

from ev.arac import kahve_dokum
from ev.homeconnect_yerel import oturum as ot
from ev.tests import hc_sahte

SIRLAR = (hc_sahte.ANAHTAR_B64, hc_sahte.ANAHTAR.hex(),
          hc_sahte.ANAHTAR.hex().upper(),
          base64.b64encode(hc_sahte.ANAHTAR).decode(),
          hc_sahte.PROFIL_HA_ID, hc_sahte.PROFIL_MAC,
          # cihazin /iz/info'su
          hc_sahte.SERI, hc_sahte.MAC, hc_sahte.SHIP_SKI)


def _kos(tmp_path, makine, *ek):
    profil = hc_sahte.profil_zip(tmp_path / "profil.zip")
    cikti = tmp_path / "dokum.json"
    kod = kahve_dokum.main(["--profil", str(profil), "--adres", "127.0.0.1",
                            "--port", str(makine.port), "--cikti",
                            str(cikti)] + list(ek))
    return kod, cikti


def test_dokum_uctan_uca_sirsiz_ve_salt_okuma(tmp_path, capsys):
    makine = hc_sahte.SahteMakine(senaryolar={0: [
        ("bekle", 0.3),
        ("bildir", "/ro/values", [{"uid": 4096, "value": 2}]),
        ("bildir", "/ro/descriptionChange", [{"uid": 539,
                                              "available": False}])]})
    with makine:
        kod, cikti = _kos(tmp_path, makine, "--sure", "1.2")
    ekran = capsys.readouterr().out
    assert kod == 0, ekran
    dokum = json.loads(cikti.read_text(encoding="utf-8"))
    metin = cikti.read_text(encoding="utf-8")
    for sir in SIRLAR:
        assert sir not in ekran, sir
        assert sir not in metin, sir

    assert dokum["tamam"] is True
    assert dokum["profil"]["model"] == "ORNEK01"
    assert dokum["servisler"]["ro"] == 1
    assert dokum["bilgi"]["swVersion"] == "3.11.7.1"
    assert dokum["bilgi"]["serialNumber"] == {"var": True, "tur": "str",
                                              "uzunluk": 18}
    degerler = {d["ad"]: d for d in dokum["degerler"] if d["ad"]}
    assert degerler["BSH.Common.Status.OperationState"]["deger"] == "Ready"
    assert degerler["BSH.Common.Setting.PowerState"]["deger"] == "On"
    assert degerler["BSH.Common.Setting.PowerState"]["erisim"] == "readwrite"
    assert degerler["ConsumerProducts.CoffeeMaker.Status.ProcessPhase"][
        "deger"] == "Grinding"                       # bildirimle gelen
    assert dokum["bilinmeyen_uidler"] == [60000]
    kaynaklar = [b["kaynak"] for b in dokum["bildirimler"]]
    assert kaynaklar == ["/ro/values", "/ro/descriptionChange"]
    assert dokum["aciklama_degisiklikleri"][0]["ad"]
    assert len(dokum["profil_ozeti"]["programlar"]) == 44  # sentetik profil
    assert "OperationState" in ekran and "Ready" in ekran
    assert "Grinding" in ekran

    ciftler = {(m["action"], m["resource"]) for m in makine.mesajlar()}
    assert not any(eylem == "POST" for eylem, _ in ciftler)
    assert all(eylem != "GET" or kaynak in ot.OKUMA_IZINLI
               for eylem, kaynak in ciftler)


def test_yanlis_anahtar_kod_1_ve_anlasilir_mesaj(tmp_path, capsys):
    with hc_sahte.SahteMakine(anahtar=hc_sahte.YANLIS_ANAHTAR) as makine:
        kod, cikti = _kos(tmp_path, makine, "--sure", "0")
    ekran = capsys.readouterr().out
    assert kod == 1
    assert "REDDETT" in ekran
    dokum = json.loads(cikti.read_text(encoding="utf-8"))
    assert dokum["tamam"] is False and dokum["durum"] == "anahtar_hatasi"
    for sir in SIRLAR:
        assert sir not in ekran and sir not in cikti.read_text()


def test_aes_profili_baglanmadan_reddedilir(tmp_path, capsys):
    bilgi = hc_sahte.profil_bilgisi(connectionType="AES", iv="AAAAAAAAAAA")
    profil = hc_sahte.profil_zip(tmp_path / "a.zip", bilgi)
    with hc_sahte.SahteMakine() as makine:
        kod = kahve_dokum.main(["--profil", str(profil), "--adres",
                                "127.0.0.1", "--port", str(makine.port),
                                "--cikti", str(tmp_path / "d.json")])
        assert makine.tcp_sayisi == 0
    assert kod == 2
    assert "yalnız TLS-PSK" in capsys.readouterr().out


def test_bozuk_profil_ve_adres(tmp_path, capsys):
    yol = tmp_path / "x.zip"
    yol.write_bytes(b"x")
    assert kahve_dokum.main(["--profil", str(yol), "--adres",
                             "127.0.0.1"]) == 2
    assert kahve_dokum.main(["--profil", str(yol), "--adres",
                             "1.2.3.4; rm -rf"]) == 2
    assert "Profil okunamadı" in capsys.readouterr().out


def test_dinlerken_kopus_bildirilir(tmp_path, capsys):
    makine = hc_sahte.SahteMakine(senaryolar={0: [("bekle", 0.2),
                                                  ("kopar",)]})
    with makine:
        kod, cikti = _kos(tmp_path, makine, "--sure", "3")
    assert kod == 0
    assert "koptu" in capsys.readouterr().out
    assert json.loads(cikti.read_text())["durum"] != "bagli"


@pytest.mark.parametrize("metin", ["abc 900000000000000009 x"])
def test_maskele(metin):
    assert kahve_dokum.maskele(metin, [hc_sahte.PROFIL_HA_ID]) == "abc *** x"
    assert kahve_dokum.maskele("kisa ab", ["ab"]) == "kisa ab"   # <6 karakter


def test_bilgi_sirsiz():
    cikti = kahve_dokum.bilgi_sirsiz(hc_sahte.BILGI)
    assert cikti["vib"] == "ORNEK01"
    for alan in ("deviceID", "serialNumber", "mac", "shipSki", "fdString"):
        assert cikti[alan]["var"] is True
    assert hc_sahte.SERI not in json.dumps(cikti)


def test_el_sikisma_yarida_kalirsa_dokum_nerede_kaldigini_soyler(tmp_path,
                                                                  capsys):
    makine = hc_sahte.SahteMakine(
        servisler=[{"service": "ci", "version": 2},
                   {"service": "ei", "version": 2},
                   {"service": "ro", "version": 1}],
        hata_kodlari={"/ci/authentication": 403})
    with makine:
        kod, cikti = _kos(tmp_path, makine, "--sure", "0")
    ekran = capsys.readouterr().out
    assert kod == 1
    dokum = json.loads(cikti.read_text(encoding="utf-8"))
    assert dokum["tamam"] is False
    assert dokum["servisler"] == {"ci": 2, "ei": 2, "ro": 1}
    assert dokum["gonderilenler"][-1] == ["GET", "/ci/authentication"]
    assert "403" in dokum["hata"]
    assert "Cihaza giden" in ekran and "Servisler: ci v2" in ekran


def test_basarili_dokum_gonderilenleri_yazar(tmp_path, capsys):
    with hc_sahte.SahteMakine() as makine:
        kod, cikti = _kos(tmp_path, makine, "--sure", "0")
    assert kod == 0
    dokum = json.loads(cikti.read_text(encoding="utf-8"))
    assert [tuple(c) for c in dokum["gonderilenler"]] == [
        ("RESPONSE", "/ei/initialValues"), ("GET", "/ci/services"),
        ("GET", "/iz/info"), ("NOTIFY", "/ei/deviceReady"),
        ("GET", "/ro/allMandatoryValues"),
        ("GET", "/ro/allDescriptionChanges")]
