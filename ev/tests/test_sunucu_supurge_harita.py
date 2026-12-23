"""GET /harita/<kimlik>: kim gorur (yonetici / izinli / ev halki; misafir
bilinmeyen yolla ayni 404), tani yalniz yonetici, ETag / 304, canli kisim
istasyondayken buluta gitmez, harita /eylem'den alinamaz. Sentetik
harita, sunucu 127.0.0.1'de; ag YOK."""
import json

import pytest

from ev import supurge_harita
from ev.tests import dreame_sahte as sahte
from ev.tests import erisim_dunyasi as dunya
from ev.tests.erisim_dunyasi import HALK, TELEFON, YABANCI, Ev


class HaritaliSupurge(dunya.SahteCihaz):
    _HARITA_VAR = True
    _gelismis = True

    def __init__(self, cihaz, bozuk=False):
        super().__init__(cihaz, bozuk)
        self.hal = "rihtim"
        self.harita_cagrilari = []
        self._kayitli = sahte.harita_dosyasi(
            [(11, sahte.yuk_paketle(sahte.sentetik_cerceve()))], 11).decode()

    def durum(self):
        return {"acik": False, "durum": "x", "hal": self.hal}

    def _harita_kaydi(self):
        self.harita_cagrilari.append("6.8")
        return "ad", None, "md5"

    def _dosya_metni(self, ad):
        self.harita_cagrilari.append("indir")
        return self._kayitli

    def _harita_iv(self):
        return None

    def _harita_cercevesi_iste(self):
        self.harita_cagrilari.append("6.1")
        return [{"piid": 1, "value": sahte.yuk_paketle(
            sahte.sentetik_cerceve(ilerleme=0.5))}]


@pytest.fixture
def ev(tmp_path, monkeypatch):
    gercek = dunya.cihazlar

    def cihazlar(ozelli):
        kayit = gercek(ozelli)
        kayit["supurge"] = dunya._cihaz("Süpürge", "Salon", "supurge",
                                        "10.0.0.9")
        return kayit
    monkeypatch.setattr(dunya, "cihazlar", cihazlar)
    sinif = dunya.SahteCihaz
    monkeypatch.setattr(dunya, "SahteCihaz", lambda c, bozuk=False: (
        HaritaliSupurge(c) if c["tur"] == "supurge" else sinif(c, bozuk)))
    monkeypatch.setattr(supurge_harita, "DURUM_DIZINI", tmp_path / "durum")
    supurge_harita.unut()
    e = Ev(tmp_path / "ev", monkeypatch, ev_halkli=True)
    yield e
    e.kapat()
    supurge_harita.unut()


YOK = (404, {"hata": "boyle bir yol yok"})


@pytest.mark.parametrize("es", [None, TELEFON, HALK])
def test_yonetici_izinli_ev_halki_gorur(ev, es):
    kod, y = ev.json("GET", "/harita/supurge", es=es)
    assert kod == 200 and y["durum"] == "tamam"
    assert [o["ad"] for o in y["cizim"]["odalar"]][:2] == ["Salon", "Mutfak"]


@pytest.mark.parametrize("yol", [
    "/harita/supurge", "/harita/supurge/canli", "/harita/supurge/teshis",
    "/harita/supurge/teshis?canli=1", "/harita/lamba", "/harita/hic_yok",
    "/harita/supurge/baska"])
def test_misafir_bilinmeyen_yolla_ayni(ev, yol):
    assert ev.json("GET", yol, es=YABANCI) == ev.json(
        "GET", "/hic_boyle_yol_yok", es=YABANCI) == YOK
    assert ev.suruculer["supurge"].harita_cagrilari == []


@pytest.mark.parametrize("es", [TELEFON, HALK])
def test_teshis_yalniz_yonetici(ev, es):
    assert ev.json("GET", "/harita/supurge/teshis", es=es) == YOK
    kod, t = ev.json("GET", "/harita/supurge/teshis")
    assert kod == 200 and t["harita_var"] and "histogram" in t["kayitli"]
    assert "Salon" not in json.dumps(t, ensure_ascii=False)


def test_haritasi_olmayan_cihaz(ev):
    assert ev.json("GET", "/harita/lamba", es=TELEFON) == (
        404, {"hata": "bu cihazin haritasi yok"})


def test_etag_ve_304(ev):
    kod, metin, yanit = ev.ham("GET", "/harita/supurge", es=TELEFON)
    etag = yanit.getheader("ETag")
    assert kod == 200 and etag == '"%s"' % json.loads(metin)["etag"]
    assert yanit.getheader("Cache-Control") == "no-store"
    kod, metin, _ = ev.ham("GET", "/harita/supurge", es=TELEFON,
                           basliklar={"If-None-Match": etag})
    assert (kod, metin) == (304, "")
    kod, _, _ = ev.ham("GET", "/harita/supurge", es=TELEFON,
                       basliklar={"If-None-Match": '"eski"'})
    assert kod == 200
    # 10 dk icinde 6.8'e bir kez bakildi, dosya bir kez indi
    assert ev.suruculer["supurge"].harita_cagrilari == ["6.8", "indir"]


def test_canli_yalniz_calisirken(ev):
    s = ev.suruculer["supurge"]
    ev.json("GET", "/harita/supurge", es=TELEFON)
    kod, y = ev.json("GET", "/harita/supurge/canli", es=TELEFON)
    assert kod == 200 and y["durum"] == "bosta" and y["canli"] is None
    assert "6.1" not in s.harita_cagrilari
    s.hal = "calisiyor"
    ev.json("POST", "/eylem/supurge/ac", es=TELEFON)     # durum onbellegi
    kod, y = ev.json("GET", "/harita/supurge/canli", es=TELEFON)
    assert y["durum"] == "tamam" and y["canli"]["robot"]
    assert s.harita_cagrilari.count("6.1") == 1


@pytest.mark.parametrize("eylem", ["harita", "_harita_kaydi",
                                   "_harita_cercevesi_iste", "_dosya_metni"])
def test_harita_eylemden_alinamaz(ev, eylem):
    kod, y = ev.json("POST", "/eylem/supurge/" + eylem, es=TELEFON)
    assert kod == 404
    assert ev.suruculer["supurge"].harita_cagrilari == []
