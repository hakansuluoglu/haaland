"""Gercek lamba gondericileri + isik sefi, uctan uca (sahte cihazlarla).

Sef yazilim/ses/muzik_sef.py'de yasar; dinleyici de onu `ev` paketiyle ayni
surecte kullanir. Burada bes lambalik ev kurulur, gosteri kosulur ve her
cihazin SON durumu ile cihaza giden komut hizi denetlenir.

ses/muzik_analiz.py numpy ister (ses eklentisi, requirements-ses.txt).
Yalniz requirements.txt + requirements-test.txt kurulu ortamda bu dosya
atlanir; numpy varken ice aktarma hatasi testi atlatmaz, dusurur."""
import copy
import socket
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy", reason="ses eklentisi (requirements-ses.txt) "
                                    "kurulu degil")

sys.path.append(str(Path(__file__).resolve().parents[2] / "yazilim"))
from ses import muzik_analiz, muzik_sef  # noqa: E402

from ev import muzik_lamba  # noqa: E402
from ev.muzik_lamba import (HueMuzikLamba, WizMuzikLamba,  # noqa: E402
                            YeelightMuzikLamba)
from ev.tests.muzik_sahte import (ANAHTAR, KOPRU, SahteKopru,  # noqa: E402
                                  SahteWiz, SahteYeelight)


@pytest.fixture(autouse=True)
def agsiz(monkeypatch):
    def yasak(*a, **k):
        raise AssertionError("test aga cikmaya calisti")

    monkeypatch.setattr(socket.socket, "connect", yasak)
    monkeypatch.setattr(socket.socket, "sendto", yasak)
    monkeypatch.setattr(socket, "create_connection", yasak)


class Saat:
    def __init__(self):
        self.an = 500.0

    def __call__(self):
        return self.an


class Ev:
    """Bes lambalik sahte ev (kayit sirasiyla)."""

    def __init__(self, saat, muzik_baglanir=True):
        self.saat = saat
        self.tv_sol = SahteWiz({"state": True, "sceneId": 0, "temp": 2700,
                                "dimming": 45})
        self.tv_sag = SahteWiz({"state": True, "sceneId": 0, "r": 255,
                                "g": 60, "b": 0, "c": 0, "w": 0,
                                "dimming": 80})
        self.ayna = SahteYeelight(muzik_baglanir=muzik_baglanir)
        self.kopru = SahteKopru()
        self.sari = SahteYeelight({"power": "on", "bright": "30",
                                     "color_mode": "1", "ct": "4000",
                                     "rgb": "16776960", "hue": "60",
                                     "sat": "100"},
                                    muzik_baglanir=muzik_baglanir)

    def lambalar(self):
        uyumaz = lambda sure: None  # noqa: E731

        def yee(kimlik, ampul):
            return YeelightMuzikLamba(
                kimlik, "192.0.2.20", baglanti_kur=ampul.baglanti_kur,
                dinleyici_kur=ampul.dinleyici_kur,
                yerel_adres=ampul.yerel_adres, saat=self.saat, uyku=uyumaz)

        return [
            WizMuzikLamba("tv_sol", "192.0.2.10",
                          soket_kur=lambda: self.tv_sol),
            WizMuzikLamba("tv_sag", "192.0.2.11",
                          soket_kur=lambda: self.tv_sag),
            yee("ayna", self.ayna),
            HueMuzikLamba("hue_iris", "192.0.2.30", ANAHTAR, "abc",
                          kopru_kimligi=KOPRU,
                          baglanti_kur=self.kopru.baglanti_kur,
                          saat=self.saat, uyku=uyumaz),
            yee("sari", self.sari),
        ]

    @staticmethod
    def _gorunen(durum):
        """Yeelight'in GORUNEN durumu: acik mi, parlaklik, isik kipi ve o
        kipin degeri (ct kipindeyken eski "rgb" alani isigi etkilemez)."""
        alanlar = {"1": ("rgb",), "2": ("ct",), "3": ("hue", "sat")}[
            durum["color_mode"]]
        return {k: durum[k] for k in ("power", "bright", "color_mode")
                + alanlar}

    def durum(self):
        return copy.deepcopy({
            "tv_sol": self.tv_sol.durum, "tv_sag": self.tv_sag.durum,
            "ayna": self._gorunen(self.ayna.durum), "hue_iris": {
                k: self.kopru.kaynak[k] for k in (
                    "on", "dimming", "color_temperature", "effects")},
            "hue_xy": self.kopru.kaynak["color"]["xy"],
            "sari": self._gorunen(self.sari.durum)})


def _analiz(stil="enerjik"):
    return muzik_analiz.Analiz(sessiz=False, sessiz_sn=0.0, stil=stil,
                               tempo_bpm=128.0, seviye=0.8, rms=0.01)


def _kos(sef, saat, sure_sn, stil="enerjik", bpm=128.0):
    bas = saat.an
    while saat.an - bas < sure_sn:
        assert sef.adim(saat.an, _analiz(stil), (bas, 60.0 / bpm))
        saat.an += 0.025


def test_hiz_tablosu_kuru_prova_araciyla_ayni():
    prova = pytest.importorskip("arac.muzik_prova")
    assert prova.AILELER == muzik_lamba.AILELER


def test_gosteri_sonunda_bes_lamba_da_eski_haline_doner(tmp_path):
    saat = Saat()
    ev = Ev(saat)
    once = ev.durum()
    depo = muzik_sef.GoruntuDeposu(tmp_path / "g.json")
    sef = muzik_sef.IsikSefi(ev.lambalar(), depo=depo)
    assert sef.baslat() == ["tv_sol", "tv_sag", "ayna", "hue_iris", "sari"]
    assert depo.yol.exists()
    _kos(sef, saat, 20.0)
    assert ev.durum() != once                       # gosteri gercekten oynadi
    assert sef.bitir() == {}
    assert ev.durum() == once
    assert not depo.yol.exists()
    # baglantilar birakildi
    assert ev.tv_sol.kapali and ev.tv_sag.kapali
    assert ev.ayna.muzik_soketi_kapali and ev.ayna.kontrol_kapanan == 1
    assert ev.kopru.kapanan == 1


def test_cihazlara_giden_hiz_aile_sinirinda(tmp_path):
    saat = Saat()
    ev = Ev(saat)
    sef = muzik_sef.IsikSefi(ev.lambalar())
    sef.baslat()
    sure = 30.0
    _kos(sef, saat, sure)
    wiz = len(ev.tv_sol.komutlar("setPilot")) - 1   # 1'i baslangic sinamasi
    assert 30 <= wiz <= sure / 0.2 + 1              # en cok 5/sn
    muzik = len(ev.ayna.muzik_komutlari)
    assert 30 <= muzik <= sure / 0.25 + 1           # en cok 4/sn, kotasiz yol
    # kontrol baglantisinda yalniz kurulum: durum okuma + set_music
    assert [m for m, _ in ev.ayna.kontrol_komutlari] == ["get_prop",
                                                         "set_music"]
    hue_put = [i for i in ev.kopru.istekler if i[0] == "PUT"]
    assert 20 <= len(hue_put) <= sure / 0.34 + 1    # en cok ~3/sn
    assert ev.kopru.baglanti_sayisi == 1
    assert all("on" not in govde for _, _, govde in hue_put)
    sef.bitir()


def test_muzik_baglantisi_kurulamazsa_yeelight_kotanin_altinda_kalir():
    saat = Saat()
    ev = Ev(saat, muzik_baglanir=False)
    once = ev.durum()
    sef = muzik_sef.IsikSefi(ev.lambalar())
    sef.baslat()
    _kos(sef, saat, 90.0)
    komutlar = ev.ayna.kontrol_komutlari
    assert len(komutlar) <= 3 + 90.0 / 1.5 + 1      # 40/dk + kurulum
    assert len(komutlar) >= 30                      # yine de oynuyor
    assert ev.ayna.muzik_komutlari == []
    assert sef.ozet()["tani"]["ayna"]["mod"] == "kota"
    sef.bitir()
    assert ev.durum() == once


def test_kapali_lambaya_hic_komut_gitmez_ve_baglantisi_birakilir():
    saat = Saat()
    ev = Ev(saat)
    ev.tv_sag.durum["state"] = False
    ev.sari.durum["power"] = "off"
    ev.kopru.kaynak["on"] = {"on": False}
    once = ev.durum()
    sef = muzik_sef.IsikSefi(ev.lambalar())
    assert sef.baslat() == ["tv_sol", "ayna"]
    _kos(sef, saat, 10.0)
    sef.bitir()
    assert ev.tv_sag.komutlar("setPilot") == []
    assert ev.tv_sag.komutlar("setState") == []
    assert [m for m, _ in ev.sari.kontrol_komutlari] == ["get_prop"]
    assert ev.sari.muzik_komutlari == []
    assert [i[0] for i in ev.kopru.istekler] == ["GET"]
    assert ev.durum() == once
    # katilmayanlarin da soketleri birakildi
    assert ev.tv_sag.kapali
    assert ev.sari.kontrol_kapanan == 1
    assert ev.kopru.kapanan == 1


def test_kapalilar_da_denirse_acilir_sonunda_yine_kapanir():
    saat = Saat()
    ev = Ev(saat)
    ev.tv_sag.durum["state"] = False
    ev.sari.durum["power"] = "off"
    ev.kopru.kaynak["on"] = {"on": False}
    once = ev.durum()
    sef = muzik_sef.IsikSefi(ev.lambalar(), kapalilari_da=True)
    assert len(sef.baslat()) == 5
    _kos(sef, saat, 10.0)
    assert ev.tv_sag.durum["state"] is True
    assert ev.sari.durum["power"] == "on"
    assert ev.kopru.kaynak["on"] == {"on": True}
    sef.bitir()
    assert ev.durum() == once


def test_cokme_sonrasi_yeni_surec_diskteki_goruntuden_geri_yukler(tmp_path):
    saat = Saat()
    ev = Ev(saat)
    once = ev.durum()
    depo = muzik_sef.GoruntuDeposu(tmp_path / "g.json")
    sef = muzik_sef.IsikSefi(ev.lambalar(), depo=depo)
    sef.baslat()
    _kos(sef, saat, 8.0)
    # surec oldu: bitir() yok. Yeni surec, yeni lamba nesneleri:
    yeni = ev.lambalar()
    donen = muzik_sef.yarim_kalani_geri_yukle(yeni, depo)
    assert donen == ["ayna", "hue_iris", "sari", "tv_sag", "tv_sol"]
    assert ev.durum() == once
    assert not depo.yol.exists()


def test_wiz_setpilotu_reddederse_o_lamba_katilmaz_digerleri_oynar():
    saat = Saat()
    ev = Ev(saat)
    ev.tv_sol.setpilot_hatasi = {"code": -32602, "message": "Invalid params"}
    sef = muzik_sef.IsikSefi(ev.lambalar())
    assert sef.baslat() == ["tv_sag", "ayna", "hue_iris", "sari"]
    assert "-32602" in sef.atlananlar["tv_sol"]
    _kos(sef, saat, 5.0)
    sef.bitir()
