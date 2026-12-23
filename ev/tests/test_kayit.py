import json

import pytest

from ev import kayit


def _yaz(tmp_path, ad, veri):
    dosya = tmp_path / ad
    dosya.write_text(json.dumps(veri), encoding="utf-8")
    return dosya


def test_yukle_cihaz_ve_gizli(tmp_path):
    c = _yaz(tmp_path, "cihazlar.json", {
        "salon_isik": {"ad": "Salon ışığı", "oda": "salon",
                       "tur": "isik", "surucu": "wiz",
                       "adres": "192.168.1.55"}})
    g = _yaz(tmp_path, "gizli.json", {"smartthings_token": "sır"})
    cihazlar, gizli = kayit.yukle(c, g)
    assert cihazlar["salon_isik"]["ad"] == "Salon ışığı"
    assert cihazlar["salon_isik"]["takma_adlar"] == []  # varsayılan
    assert gizli["smartthings_token"] == "sır"


def test_gizli_dosya_yoksa_bos_sozluk(tmp_path):
    c = _yaz(tmp_path, "cihazlar.json", {
        "x": {"ad": "X", "oda": "salon", "tur": "isik",
              "surucu": "wiz", "adres": "1.2.3.4"}})
    _, gizli = kayit.yukle(c, tmp_path / "yok.json")
    assert gizli == {}


def test_zorunlu_alan_eksikse_hata(tmp_path):
    c = _yaz(tmp_path, "cihazlar.json", {"x": {"ad": "X"}})
    with pytest.raises(ValueError, match="oda"):
        kayit.yukle(c, tmp_path / "yok.json")
