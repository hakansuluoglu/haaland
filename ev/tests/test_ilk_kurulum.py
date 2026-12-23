"""Ilk kurulum: depodan yeni cekilmis kopyada kullanici dosyalari yok.

ev/cihazlar.json bos ({}) baslar, cihazlar ornekteki kayit bicimiyle birer
birer eklenir; rutinler ve oda adlari ornekten kopyalanabilir. Sorular: (1) cihazlar.json yokken servis cokmeden,
bos evle aciliyor ve ne yapilacagini soyluyor mu; (2) kayit bozuksa ya da
bir cihaz eslestirilmemisse yigin izi yerine tek satir + cikis kodu 2 mi;
(3) ilk calistirilan kesif araci cihazlar.json'suz calisiyor mu. Gercek
kayda, aga, porta dokunulmaz: dosyalar tmp_path'te.
"""
import functools
import json
import types

import pytest

from ev import kayit, sunucu
from ev.arac import kesfet
from ev.tests import ornekler


def _yollar(monkeypatch, tmp_path, gizli=None):
    """sunucu.kayit.yukle'yi (calistir'in cagirdigi gibi argumansiz) tmp'deki
    dosyalara yoneltir; gizli verilirse tmp'de gizli.json yazilir."""
    cihaz, gizli_dosya = tmp_path / "cihazlar.json", tmp_path / "gizli.json"
    if gizli is not None:
        gizli_dosya.write_text(json.dumps(gizli), encoding="utf-8")
    monkeypatch.setattr(sunucu.kayit, "yukle", functools.partial(
        kayit.yukle, cihaz, gizli_dosya, ogrenilen_dosya=False))
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", gizli_dosya)
    return cihaz


def test_cihazlar_json_yoksa_bos_ev_ve_yol_gosteren_uyari(
        monkeypatch, tmp_path, capsys):
    _yollar(monkeypatch, tmp_path)
    assert sunucu.kayit_ac() == ({}, {}, {})
    hata = capsys.readouterr().err
    assert "cihazlar.ornek.json" in hata and "cihazlar.json" in hata
    # ornegin tamami degil: bos basla, cihazlari birer birer ekle
    assert "{}" in hata and "birer birer" in hata
    assert "Traceback" not in hata


def test_cihazlar_json_yokken_gizli_json_yine_okunur(monkeypatch, tmp_path):
    """ntfy bildirimi gibi cihazsiz ayarlar ilk kurulumda da gecerli."""
    _yollar(monkeypatch, tmp_path, gizli={"ntfy_konu": "deneme-konu"})
    assert sunucu.kayit_ac() == ({}, {"ntfy_konu": "deneme-konu"}, {})


@pytest.mark.parametrize("icerik,parca", [
    ("{bozuk", "Expecting"),
    (json.dumps({"lamba": {"ad": "Lamba", "oda": "salon"}}),
     "zorunlu alan eksik"),
    (json.dumps({"lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                           "surucu": "boyle_surucu_yok"}}),
     "bilinmeyen surucu")])
def test_bozuk_kayit_tek_satir_ve_cikis_kodu_2(monkeypatch, tmp_path, capsys,
                                               icerik, parca):
    _yollar(monkeypatch, tmp_path).write_text(icerik, encoding="utf-8")
    with pytest.raises(SystemExit) as cikis:
        sunucu.kayit_ac()
    assert cikis.value.code == 2
    hata = capsys.readouterr().err
    assert parca in hata and "Traceback" not in hata


def test_ornegi_oldugu_gibi_kopyalamak_eslestirme_aracini_soyler(
        monkeypatch, tmp_path, capsys):
    """Ornekler aynen kopyalanirsa: eslestirme isteyen ilk cihaz (klima)
    hangi aracin calistirilacagini soyler; servis yigin izi basmaz."""
    cihaz = _yollar(monkeypatch, tmp_path, gizli=json.loads(
        ornekler.GIZLI.read_text(encoding="utf-8")))
    cihaz.write_bytes(ornekler.CIHAZLAR.read_bytes())
    with pytest.raises(SystemExit) as cikis:
        sunucu.kayit_ac()
    assert cikis.value.code == 2
    assert "python -m ev.arac." in capsys.readouterr().err


def test_calistir_cihazlar_json_yokken_acilir(monkeypatch, tmp_path, capsys):
    """Butun acilis (erisim, kamera, saglik, zamanlayici, kapanma) bos evle
    calisir; servis dinlemeye gecer."""
    _yollar(monkeypatch, tmp_path)
    gorulen = {}

    class SahteSunucu:
        def serve_forever(self):
            gorulen["cihazlar"] = dict(sunucu._CIHAZLAR)
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    class SahteEvAgi:
        def __init__(self, ag, kalici=None):
            pass

        def denetle(self, taze=False, durt=True):
            return types.SimpleNamespace(evde=None)

        def bilinen(self):
            return False

    monkeypatch.setenv("EV_ONARIM", "0")
    monkeypatch.setenv("EV_ZAMANLAYICI", "0")
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    monkeypatch.delenv("EV_HOST", raising=False)
    monkeypatch.delenv("EV_LANI", raising=False)
    # calistir() ev agi ayarini modul durumuna yazar; sonraki testlere kalmasin
    monkeypatch.setattr(sunucu, "_EV_LANI", sunucu._EV_LANI)
    monkeypatch.setattr(sunucu.ag_, "Ag", lambda: None)
    monkeypatch.setattr(sunucu.evagi, "EvAgi", SahteEvAgi)
    monkeypatch.setattr(sunucu.kayit, "Ogrenilen", lambda: None)
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: {})
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat", lambda takip: None)
    monkeypatch.setattr(sunucu, "sunucu_olustur",
                        lambda port, host: SahteSunucu())
    sunucu.calistir(port=8757)
    assert gorulen["cihazlar"] == {}
    assert "cihazlar.ornek.json" in capsys.readouterr().err
    # EV_LANI yokken ev agi her istekte bu makinenin adresinden turetilir
    assert sunucu._EV_LANI is sunucu.erisim_.ev_lani_turet


def test_calistir_bozuk_ev_lani_ile_acilmaz(monkeypatch, tmp_path, capsys):
    """Gecersiz EV_LANI kapiyi sessizce genisletmez: servis neden yazip 2
    koduyla cikar, kayda / aga dokunmadan."""
    _yollar(monkeypatch, tmp_path)
    monkeypatch.setenv("EV_LANI", "0.0.0.0/0")
    monkeypatch.setattr(sunucu, "kayit_ac", lambda: pytest.fail(
        "kayit okunmamaliydi"))
    with pytest.raises(SystemExit) as cikis:
        sunucu.calistir(port=8757)
    assert cikis.value.code == 2
    assert "EV_LANI" in capsys.readouterr().err


def test_kesfet_smartthings_cihazlar_json_olmadan_calisir(
        monkeypatch, tmp_path, capsys):
    """`--smartthings` yalniz gizli.json'daki belirteci ister; cihazlar.json
    henuz yokken de calisir, belirtec yoksa ne yapilacagini soyler."""
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", tmp_path / "gizli.json")
    monkeypatch.setattr(kayit, "CIHAZ_DOSYA", tmp_path / "cihazlar.json")
    monkeypatch.setattr("sys.argv", ["kesfet", "--smartthings"])
    kesfet.main()
    assert "smartthings_token yok" in capsys.readouterr().out

    (tmp_path / "gizli.json").write_text(
        json.dumps({"smartthings_token": "TKN"}), encoding="utf-8")
    gorulen = []
    monkeypatch.setattr(kesfet, "smartthings_listele", lambda token: (
        gorulen.append(token) or [{"st_id": "abc", "ad": "TV"}]))
    kesfet.main()
    assert gorulen == ["TKN"] and "abc  TV" in capsys.readouterr().out
