import json

from ev.arac import webos_esle


def _oku(dosya):
    return json.loads(dosya.read_text(encoding="utf-8"))


def test_kaydet_bos_dosyalara_yazar(tmp_path):
    cihaz, gizli = tmp_path / "cihazlar.json", tmp_path / "gizli.json"
    webos_esle.kaydet("192.0.2.56", "ANAHTAR", ["aa:bb", "aa:bb", "cc:dd"],
                      cihaz_dosya=cihaz, gizli_dosya=gizli)
    assert _oku(gizli) == {"webos_anahtar": "ANAHTAR"}
    tv = _oku(cihaz)["tv"]
    assert tv["surucu"] == "webos" and tv["adres"] == "192.0.2.56"
    assert tv["mac"] == ["aa:bb", "cc:dd"]
    assert tv["tur"] == "tv" and tv["ad"] and tv["oda"]


def test_kaydet_digerlerine_dokunmaz(tmp_path):
    cihaz, gizli = tmp_path / "cihazlar.json", tmp_path / "gizli.json"
    gizli.write_text(json.dumps({"ntfy_konu": "x", "webos_anahtar": "eski"}))
    cihaz.write_text(json.dumps({
        "lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                  "surucu": "wiz", "adres": "1.2.3.4"},
        "tv": {"ad": "Salon TV", "takma_adlar": ["ekran"], "oda": "salon",
               "tur": "tv", "surucu": "smartthings", "st_id": "DOLDUR"}}))
    webos_esle.kaydet("192.0.2.56", "YENI", ["aa:bb"],
                      cihaz_dosya=cihaz, gizli_dosya=gizli)
    assert _oku(gizli) == {"ntfy_konu": "x", "webos_anahtar": "YENI"}
    cihazlar = _oku(cihaz)
    assert cihazlar["lamba"]["adres"] == "1.2.3.4"
    tv = cihazlar["tv"]
    # kullanicinin verdigi ad/takma ad kalir; surucu webos'a doner
    assert tv["ad"] == "Salon TV" and tv["takma_adlar"] == ["ekran"]
    assert tv["surucu"] == "webos" and "st_id" not in tv


def test_kaydet_sembolik_bagi_ezmez(tmp_path):
    gercek = tmp_path / "ana" / "gizli.json"
    gercek.parent.mkdir()
    gercek.write_text(json.dumps({"baska": 1}))
    bag = tmp_path / "gizli.json"
    bag.symlink_to(gercek)
    webos_esle.kaydet("1.1.1.1", "K", [], cihaz_dosya=tmp_path / "c.json",
                      gizli_dosya=bag)
    assert bag.is_symlink()
    assert _oku(gercek) == {"baska": 1, "webos_anahtar": "K"}


def test_kaydet_gizli_dosyayi_yalniz_sahibine_acik_yazar(tmp_path):
    """Anahtar hicbir an herkese okunur bir dosyada durmaz (hue_esle,
    dreame_giris ile ayni yazici): gizli.json 600 kalir, onceden 644 olsa
    da."""
    cihaz, gizli = tmp_path / "cihazlar.json", tmp_path / "gizli.json"
    gizli.write_text(json.dumps({"ntfy_konu": "x"}))
    gizli.chmod(0o644)
    webos_esle.kaydet("192.0.2.26", "ANAHTAR", [], cihaz_dosya=cihaz,
                      gizli_dosya=gizli)
    assert gizli.stat().st_mode & 0o777 == 0o600
    assert _oku(gizli) == {"ntfy_konu": "x", "webos_anahtar": "ANAHTAR"}
