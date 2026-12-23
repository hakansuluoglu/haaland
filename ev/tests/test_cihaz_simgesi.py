"""Cihaz simgesi: sunucu sayfaya yalniz simgenin ADINI yollar.

Sira: kayittaki "simge" -> (surucu, model) tablosu -> yoksa hic (sayfa
cihazin turunden secer). Model sayfaya hic gitmez. Sayfadaki tek yardimci
(`cihazSimgesi`) her yerde ayni simgeyi cizer.
"""
import json
import re
import shutil
import subprocess

import pytest

from ev import panel_bilgi, sunucu
from ev.arac import hue_esle
from ev.tests import erisim_dunyasi
from ev.tests.erisim_dunyasi import TELEFON, Ev

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")


def _ik_anahtarlari():
    """panel.html'deki IK tablosunun (ve Object.assign(IK, ...) eklerinin)
    anahtarlari."""
    bloklar = re.findall(r"const IK = \{(.*?)\n\};", SAYFA, re.S)
    bloklar += re.findall(r"Object\.assign\(IK, \{(.*?)\n\}\);", SAYFA, re.S)
    return {ad for blok in bloklar
            for ad in re.findall(r"^\s+([a-z_]+):\s*\"M", blok, re.M)}


# --- sira ---

def test_kayittaki_simge_once_gelir():
    c = {"tur": "isik", "surucu": "hue", "simge": "iris"}
    assert panel_bilgi.simge(c) == "iris"
    # modeli tabloda olan cihazda da kayit kazanir
    c = {"tur": "temizleyici", "surucu": "miio", "model": "zhimi.airp.mb5",
         "simge": "temizleyici_kompakt"}
    assert panel_bilgi.simge(c) == "temizleyici_kompakt"


def test_kayit_yoksa_model_sonra_surucu():
    assert panel_bilgi.simge({"tur": "temizleyici", "surucu": "miio",
                              "model": "zhimi.airp.mb5"}) == "temizleyici_kule"
    assert panel_bilgi.simge({"tur": "temizleyici", "surucu": "miio",
                              "model": "zhimi.airp.rmb1"}) == \
        "temizleyici_kompakt"
    # kameranin modeli tabloda: surucununkini ezer (ayni deger de olsa)
    assert panel_bilgi.simge({"tur": "kamera", "surucu": "xiaomi_kamera",
                              "model": "chuangmi.camera.061a03"}) == "kamera_ic"
    # model tanimsiz: surucu tablosu
    assert panel_bilgi.simge({"tur": "supurge", "surucu": "dreame",
                              "model": "dreame.vacuum.r2253b"}) == "supurge"
    assert panel_bilgi.simge({"tur": "tv", "surucu": "webos"}) == "tv"
    assert panel_bilgi.simge({"tur": "diger", "surucu": "cast"}) == "soundbar"
    assert panel_bilgi.simge({"tur": "kahve",
                              "surucu": "homeconnect_yerel"}) == \
        "kahve_makinesi"


def test_hicbiri_yoksa_bos_sayfa_turden_secer():
    assert panel_bilgi.simge({"tur": "isik", "surucu": "wiz"}) is None
    assert panel_bilgi.simge({}) is None


@pytest.mark.parametrize("deger", ["bilinmeyen", "", "  ", 5, None,
                                   ["iris"], {"ad": "iris"}, "IRIS",
                                   "iris\"><script>"])
def test_tanimsiz_kayit_simgesi_yok_sayilir(deger):
    # tanimsiz ad atlanir: sira bir sonraki adimdan devam eder
    c = {"tur": "temizleyici", "surucu": "miio", "model": "zhimi.airp.mb5",
         "simge": deger}
    assert panel_bilgi.simge(c) == "temizleyici_kule"
    assert panel_bilgi.simge({"tur": "isik", "surucu": "wiz",
                              "simge": deger}) is None


def test_kayit_simgesinin_bosluklari_atilir():
    assert panel_bilgi.simge({"surucu": "wiz", "simge": " lambader "}) == \
        "lambader"


def test_sunucunun_yollayabilecegi_her_ad_sayfada_cizilir():
    ik = _ik_anahtarlari()
    assert "abajur" in ik and "kapat" in ik          # ayristirma calisiyor
    gonderilebilen = (set(panel_bilgi.SIMGELER)
                      | set(panel_bilgi.SIMGE_MODEL.values())
                      | set(panel_bilgi.SIMGE_SURUCU.values())
                      | set(hue_esle.HUE_ARKETIP_SIMGE.values()))
    assert gonderilebilen <= ik, gonderilebilen - ik
    assert set(panel_bilgi.SIMGE_MODEL.values()) <= panel_bilgi.SIMGELER
    assert set(panel_bilgi.SIMGE_SURUCU.values()) <= panel_bilgi.SIMGELER
    assert set(hue_esle.HUE_ARKETIP_SIMGE.values()) <= panel_bilgi.SIMGELER


def test_onerilen_kayit_degerleri_tanimli():
    for ad in ("iris", "lambader", "abajur", "masalamba", "priz"):
        assert panel_bilgi.simge({"surucu": "wiz", "simge": ad}) == ad


# --- sunucu yaniti ---

@pytest.fixture()
def ev(tmp_path, monkeypatch):
    gercek = erisim_dunyasi.cihazlar

    def simgeli(ozelli):
        kayit = gercek(ozelli)
        kayit["lamba"]["simge"] = "iris"
        kayit["tv"]["surucu"] = "webos"
        kayit["tv"]["model"] = "OLED65C1-GIZLI-MODEL"
        return kayit
    monkeypatch.setattr(erisim_dunyasi, "cihazlar", simgeli)
    kurulu = Ev(tmp_path, monkeypatch)
    yield kurulu
    kurulu.kapat()


def test_cihazlar_yaniti_yalniz_simge_adini_tasir(ev):
    kod, metin, _ = ev.ham("GET", "/cihazlar", es=TELEFON)
    assert kod == 200
    veri = json.loads(metin)
    assert veri["lamba"]["simge"] == "iris"
    assert veri["tv"]["simge"] == "tv"
    assert "OLED65C1" not in metin
    assert all("model" not in c for c in veri.values())


def test_kayittaki_simge_sir_sayilmaz(ev):
    # kayittaki her metin alani "sir" diye yanitlardan ayiklanir; simge adi
    # sir degil: ne kendisi ne icinde gectigi kimlik ("hue_iris") bozulur
    assert "simge" in sunucu.SIR_OLMAYANLAR
    assert "iris" not in sunucu._sirlar()


def test_simgesiz_cihazda_alan_yok(ev):
    kod, veri = ev.json("GET", "/cihazlar", es=TELEFON)
    assert kod == 200
    # kamera surucusu tabloda degil (sahte "xiaomi_kamera" degil)
    assert all(isinstance(c.get("simge", ""), str) for c in veri.values())
    assert "simge" not in veri["kasa"]


# --- hue eslestirme ---

def test_hue_taslagi_iris_arketipinden_simge_yazar():
    env = {"isiklar": [
        {"hue_id": "a", "ad": "Iris", "oda": "Salon", "arketip": "hue_iris"},
        {"hue_id": "b", "ad": "Tavan", "oda": "Salon",
         "arketip": "classic_bulb"},
        {"hue_id": "c", "ad": "Eski", "oda": "Salon"}], "gruplar": []}
    taslak = hue_esle.taslaklar("192.0.2.10", "kopru", env)
    assert taslak["hue_iris"]["simge"] == "iris"
    # dogrulanmamis arketipler yazilmaz: sayfa turden secer
    assert "simge" not in taslak["hue_tavan"]
    assert "simge" not in taslak["hue_eski"]


def test_hue_envanteri_arketipi_okur(monkeypatch):
    kaynaklar = {
        "light": [{"id": "a", "metadata": {"name": "Iris",
                                           "archetype": "hue_iris"},
                   "owner": {"rid": "c1"}},
                  {"id": "b", "metadata": {"name": "Tavan"},
                   "owner": {"rid": "c2"}}],
        "room": [], "zone": []}
    monkeypatch.setattr(hue_esle.hue, "kaynak_yolu", lambda tur: tur)
    monkeypatch.setattr(hue_esle.hue, "clip_istek",
                        lambda adres, anahtar, yontem, yol, **k: kaynaklar[yol])
    env = hue_esle.envanter("192.0.2.10", "anahtar")
    assert env["isiklar"][0]["arketip"] == "hue_iris"
    assert env["isiklar"][1]["arketip"] is None


# --- sayfa ---

def _islev(ad):
    es = re.search(r"\n(?:async )?function %s\(.*?\n}\n" % re.escape(ad),
                   SAYFA, re.S)
    assert es, ad
    return es.group(0)


def test_sayfada_cihaz_simgesi_tek_yardimcidan():
    # eski tur->ikon yardimcisi kalmadi; sabit "abajur" cizimi yok
    assert "function cihazIkonu(" not in SAYFA
    assert "cihazIkonu(" not in SAYFA
    assert 'ikon("abajur")' not in SAYFA and ': "abajur")' not in SAYFA
    for islev in ("cihazKutusu", "isikKutusu", "bagsizKutusu", "supurgeKutusu",
                  "kahveKutusu", "kameraKutusu", "bagsizYapragi",
                  "kopukYapragi", "baglantiYapragi", "krokiDugmesi",
                  "supurgeYapragi", "kahveYapragi"):
        assert "cihazSimgesi(" in _islev(islev), islev
    # klima kutucugu: acikken MOD simgesi (bilerek), kapaliyken cihazinki
    klima = _islev("klimaKutusu")
    assert "cihazSimgesi(" in klima and "m[2]" in klima


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node yok")
def test_sayfa_yardimcisi_sirayi_izler():
    betik = "\n".join([
        re.search(r"const IK = \{.*?\n\};", SAYFA, re.S).group(0),
        re.search(r"const TUR_IKONU = \{.*?\};", SAYFA, re.S).group(0),
        _islev("cihazSimgesi"),
        "const s = [",
        "  cihazSimgesi({tur: 'isik', simge: 'iris'}),",
        "  cihazSimgesi({tur: 'isik', simge: 'yok_boyle'}),",
        "  cihazSimgesi({tur: 'isik', simge: 'constructor'}),",
        "  cihazSimgesi({tur: 'isik'}),",
        "  cihazSimgesi({tur: 'temizleyici'}),",
        "  cihazSimgesi({tur: 'diger'}, {ses: {}}),",
        "  cihazSimgesi({tur: 'diger'}),",
        "  cihazSimgesi({tur: 'kahve'}),",
        "  cihazSimgesi(null),",
        "  cihazSimgesi({tur: 'priz'}),",
        "];",
        "console.log(JSON.stringify(s));"])
    betik = betik.replace("$(\"svg-ornek\").namespaceURI", "''")
    cikti = subprocess.run([NODE, "-e", betik], capture_output=True,
                           text=True, timeout=20)
    assert cikti.returncode == 0, cikti.stderr
    assert json.loads(cikti.stdout) == [
        "iris", "abajur", "abajur", "abajur", "temizleyici_kule",
        "soundbar", "cihaz", "kahve_makinesi", "cihaz", "priz"]
