"""Muzik modu elle kumandasi. Sunucu yalniz 127.0.0.1'de, rastgele portta;
lambalar sahte."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import muzik_kumanda
from ses import muzik_modu, muzik_sef
from ses.muzik_modu import KontrolSunucu, MuzikModu


class Saat:
    def __init__(self):
        self.an = 500.0

    def __call__(self):
        return self.an


class SahteLamba:
    aile = "wiz"
    aralik_sn = 0.2
    gecikme_sn = 0.0

    def __init__(self, kimlik, bozuk=False):
        self.kimlik = kimlik
        self.bozuk = bozuk
        self.olaylar = []

    def goruntu_al(self):
        return {"acik": True, "parlaklik": 60}

    def baslat(self):
        pass

    def gonder(self, rgb, parlaklik, gecis_ms):
        self.olaylar.append("gonder")

    def geri_yukle(self, goruntu):
        if self.bozuk:
            raise OSError("ulasilamadi")
        self.olaylar.append(("geri_yukle", dict(goruntu)))

    def kapat(self):
        self.olaylar.append("kapat")

    def tani(self):
        return {"mod": "kota"}


@pytest.fixture
def kurulum():
    lambalar = [SahteLamba("a")]
    mod = MuzikModu(lambda: lambalar, saat=Saat(), arka_planda=False)
    sunucu = KontrolSunucu(mod, port=0)
    yield mod, sunucu, lambalar
    sunucu.kapat()


def _kos(sunucu, *arg):
    satirlar = []
    kod = muzik_kumanda.main(list(arg) + ["--port", str(sunucu.port)],
                             cikti=satirlar.append)
    return kod, "\n".join(satirlar)


def test_durum_ac_stil_kapat(kurulum):
    mod, sunucu, lambalar = kurulum
    kod, metin = _kos(sunucu, "durum")
    assert kod == 0 and "mod: kapali" in metin
    kod, metin = _kos(sunucu, "ac", "--stil", "sakin")
    assert kod == 0 and "açılıyor" in metin and "mod: istendi" in metin
    mod.baslat(None)                      # dinleyicinin yapacagi
    kod, metin = _kos(sunucu, "stil", "enerjik")
    assert kod == 0 and "stil secimi: enerjik" in metin
    kod, metin = _kos(sunucu, "durum")
    assert "mod: acik" in metin
    assert "lambalar a" in metin
    assert "tani a: {'mod': 'kota'}" in metin
    kod, metin = _kos(sunucu, "kapat")
    assert kod == 0 and "mod: kapali" in metin
    assert any(o != "kapat" and o != "gonder" and o[0] == "geri_yukle"
               for o in lambalar[0].olaylar)


def test_kapalilar_da_secenegi_sunucuya_gider(kurulum):
    mod, sunucu, lambalar = kurulum
    assert _kos(sunucu, "ac", "--kapalilar-da")[0] == 0
    assert mod._kapalilari_da is True


def test_bilinmeyen_stil_ve_eksik_ad(kurulum):
    mod, sunucu, lambalar = kurulum
    kod, metin = _kos(sunucu, "stil", "disko")
    assert kod == 1 and "HTTP 400" in metin
    kod, metin = _kos(sunucu, "stil")
    assert kod == 2


def test_dinleyici_yoksa_ne_yapilacagini_soyler():
    def acan(talep, timeout):
        raise ConnectionRefusedError("baglanti reddedildi")

    satirlar = []
    kod = muzik_kumanda.main(["kapat"], cikti=satirlar.append, acan=acan)
    assert kod == 1
    assert "geri-yukle" in "\n".join(satirlar)


def test_istek_yalniz_bu_makineye_gider():
    gorulen = []

    def acan(talep, timeout):
        gorulen.append(talep.full_url)
        raise OSError("yok")

    muzik_kumanda.main(["durum"], cikti=lambda s: None, acan=acan)
    assert gorulen == ["http://127.0.0.1:8758/muzik"]


def test_geri_yukle_diskteki_goruntuden(tmp_path):
    depo = muzik_sef.GoruntuDeposu(tmp_path / "g.json")
    depo.yaz({"a": {"acik": True, "parlaklik": 33},
              "b": {"acik": True, "parlaklik": 44}})
    a, b = SahteLamba("a"), SahteLamba("b", bozuk=True)
    satirlar = []
    kod = muzik_kumanda.main(["geri-yukle"], cikti=satirlar.append,
                             lamba_kur=lambda: [a, b], depo=depo)
    metin = "\n".join(satirlar)
    assert kod == 1
    assert "Geri yuklendi: a" in metin and "Geri yuklenemedi" in metin
    assert a.olaylar == [("geri_yukle", {"acik": True, "parlaklik": 33}),
                         "kapat"]
    assert b.olaylar == ["kapat"]
    assert list(depo.oku()) == ["b"]


def test_geri_yukle_bekleyen_yoksa_lambalara_dokunmaz(tmp_path):
    def kurma():
        raise AssertionError("lambalar kurulmamaliydi")

    satirlar = []
    kod = muzik_kumanda.main(
        ["geri-yukle"], cikti=satirlar.append, lamba_kur=kurma,
        depo=muzik_sef.GoruntuDeposu(tmp_path / "yok.json"))
    assert kod == 0 and "Bekleyen goruntu yok" in satirlar[0]


def test_port_sabiti_modla_ayni():
    assert muzik_kumanda.VARSAYILAN_PORT == muzik_modu.VARSAYILAN_PORT
