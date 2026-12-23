"""dreame (robot supurge) surucusu — sahte cihaz, gercek ag YOK.

Sahte cihaz miio.udp_alisveris'in yerine gecer ve gercek paketleri cozer:
istek bicimi (action params sozluk, kimlikler) tel uzerindeki haliyle sinanir.
"""
import json
from pathlib import Path

import pytest

from ev import panel_bilgi, surucu
from ev.suruculer import dreame, miio

TOKEN_HEX = "00112233445566778899aabbccddeeff"
TOKEN = bytes.fromhex(TOKEN_HEX)
KIMLIK = bytes.fromhex("0a0b0c0d")
ADRES = "192.0.2.50"
DAMGA = 1700000000
MODEL = "dreame.vacuum.r2228o"          # L10s Ultra — 4.2'si olan bicim
SADE_MODEL = "dreame.vacuum.r2257o"     # L10 Ultra — resmi tanimda 4.2 yok

CIHAZ = {"ad": "Süpürge", "oda": "koridor", "tur": "supurge",
         "surucu": "dreame", "adres": ADRES, "model": MODEL,
         "token_adi": "miio_token_supurge", "takma_adlar": []}
GIZLI = {"miio_token_supurge": TOKEN_HEX}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr("socket.socket.send", patla)
    monkeypatch.setattr(miio.random, "randint", lambda a, b: 100)


class SahteSupurge:
    """miio.udp_alisveris yerine gecer; yanlis token'li paketi sessizce
    dusurur (gercek cihaz gibi)."""

    def __init__(self, token=TOKEN, model=MODEL):
        self.token, self.model = token, model
        self.ozellikler = {(2, 1): 6, (2, 2): 0, (3, 1): 87}
        self.kodlar = {}            # (siid, piid) -> okuma kodu
        self.eylem_kodu = 0
        self.hata = None            # komuta "error" yaniti
        self.cevrimdisi = False
        self.merhabalar = 0
        self.istekler = []

    def __call__(self, adres, paket, zamanasimi):
        assert adres == ADRES and zamanasimi > 0
        if self.cevrimdisi:
            raise TimeoutError("timed out")
        if paket == miio.MERHABA:
            self.merhabalar += 1
            return (bytes.fromhex("21310020" + "00" * 4) + KIMLIK
                    + DAMGA.to_bytes(4, "big") + b"\xff" * 16)
        try:
            govde = miio.paket_coz(paket, self.token)["govde"]
        except miio.MiioHatasi:
            raise TimeoutError("timed out")
        self.istekler.append(govde)
        yanit = {"id": govde["id"]}
        p = govde["params"]
        if self.hata:
            yanit["error"] = self.hata
        elif govde["method"] == "miIO.info":
            yanit["result"] = {"model": self.model}
        elif govde["method"] == "get_properties":
            yanit["result"] = [self._oku(o) for o in p]
        elif govde["method"] == "action":
            yanit["result"] = {"did": p["did"], "siid": p["siid"],
                               "aiid": p["aiid"], "code": self.eylem_kodu,
                               "out": []}
        else:
            raise AssertionError("beklenmeyen komut: %r" % govde["method"])
        return miio.paket_kur(self.token, KIMLIK, DAMGA + 1, yanit)

    def _oku(self, o):
        anahtar = (o["siid"], o["piid"])
        kod = self.kodlar.get(anahtar, 0)
        sonuc = {"did": o["did"], "siid": o["siid"], "piid": o["piid"],
                 "code": kod}
        if kod == 0:
            sonuc["value"] = self.ozellikler[anahtar]
        return sonuc

    def eylemler(self):
        """action ile gelen (siid, aiid, girdiler) listesi."""
        return [(i["params"]["siid"], i["params"]["aiid"], i["params"]["in"])
                for i in self.istekler if i["method"] == "action"]

    def metotlar(self):
        return [i["method"] for i in self.istekler]


@pytest.fixture
def cihaz(monkeypatch):
    sahte = SahteSupurge()
    monkeypatch.setattr(miio, "udp_alisveris", sahte)
    return sahte


def _surucu(**degisen):
    return dreame.DreameSupurge(dict(CIHAZ, **degisen), GIZLI)


# --- eylemler ---

@pytest.mark.parametrize("eylem,beklenen", [
    ("supur", (2, 1)), ("duraklat", (2, 2)), ("durdur", (4, 2)),
    ("sarja_gonder", (3, 1)),
    # dokumu olmayan modelde `devam` = `supur` (hal okunmaz)
    ("devam", (2, 1))])
def test_eylem_kimlikleri(cihaz, eylem, beklenen):
    _surucu().eylem(eylem)
    assert cihaz.eylemler() == [beklenen + ([],)]
    assert cihaz.metotlar() == ["action"]   # baska hicbir sey yollanmaz


def test_eylem_istegi_tel_uzerinde(cihaz):
    _surucu().supur()
    assert cihaz.istekler == [{"id": 101, "method": "action", "params": {
        "did": "eylem-2-1", "siid": 2, "aiid": 1, "in": []}}]


@pytest.mark.parametrize("eylem,beklenen", [
    ("supur", (2, 1)), ("duraklat", (2, 2)), ("durdur", (2, 2)),
    ("sarja_gonder", (3, 1))])
def test_resmi_taniminda_4_2_olmayan_modelde_durdur_2_2(cihaz, eylem,
                                                        beklenen):
    _surucu(model=SADE_MODEL).eylem(eylem)
    assert cihaz.eylemler() == [beklenen + ([],)]


def test_cihaz_eylemi_kabul_etmezse(cihaz):
    cihaz.eylem_kodu = -4004
    with pytest.raises(miio.MiioHatasi, match="süpürge komutu kabul etmedi"):
        _surucu().supur()


def test_ac_kapat_yok(cihaz):
    s = _surucu()
    for ad in ("ac", "kapat"):
        with pytest.raises(KeyError):
            s.eylem(ad)
    assert cihaz.istekler == [] and cihaz.merhabalar == 0


def test_eylem_listesi_yalniz_sozlesme():
    adlar = [e["ad"] for e in surucu.eylem_listesi(_surucu())]
    assert adlar == ["devam", "duraklat", "durdur", "durum", "ozet",
                     "sarja_gonder", "supur"]
    assert not any(e["deger"] for e in surucu.eylem_listesi(_surucu()))


# --- durum ---

def test_durum_sarjda(cihaz):
    assert _surucu().durum() == {"acik": False, "durum": "şarj oluyor",
                                 "pil": 87, "hata": None}
    okunan = cihaz.istekler[0]
    assert okunan["method"] == "get_properties"
    assert [(o["siid"], o["piid"]) for o in okunan["params"]] == [
        (2, 1), (2, 2), (3, 1)]


@pytest.mark.parametrize("numara,metin,calisiyor", [
    (1, "süpürüyor", True), (2, "bekliyor", False),
    (3, "duraklatıldı", False), (5, "istasyona dönüyor", True),
    (12, "süpürüp paspas yapıyor", True), (13, "şarjı doldu", False),
    (99, "bilinmeyen durum (99)", False)])
def test_durum_metinleri(cihaz, numara, metin, calisiyor):
    cihaz.ozellikler[(2, 1)] = numara
    d = _surucu().durum()
    assert (d["durum"], d["acik"]) == (metin, calisiyor)


def test_durum_hata_metni_ve_kodu(cihaz):
    cihaz.ozellikler.update({(2, 1): 4, (2, 2): 12})
    d = _surucu().durum()
    assert d["durum"] == "hata verdi" and d["acik"] is False
    assert d["hata"] == "ana fırça sıkışmış (kod 12)"
    cihaz.ozellikler[(2, 2)] = 250
    assert _surucu().durum()["hata"] == "hata kodu 250"


def test_durum_pil_okunamazsa_bos(cihaz):
    cihaz.kodlar[(3, 1)] = -4001
    d = _surucu().durum()
    assert d["pil"] is None and d["durum"] == "şarj oluyor"


@pytest.mark.parametrize("deger", [None, "6", True])
def test_durum_okunamazsa_hata(cihaz, deger):
    cihaz.ozellikler[(2, 1)] = deger
    if deger is None:
        cihaz.kodlar[(2, 1)] = -4001
    with pytest.raises(miio.MiioHatasi, match="durumunu bildirmedi"):
        _surucu().durum()


def test_durum_tablolari_tutarli():
    for numara, (metin, calisiyor) in dreame.DURUMLAR.items():
        assert isinstance(numara, int) and metin and isinstance(calisiyor,
                                                                bool)
    assert set(range(1, 19)) <= set(dreame.DURUMLAR)   # resmi deger listesi
    assert 0 not in dreame.HATALAR
    assert dreame.hata_metni(0) is None and dreame.hata_metni(None) is None


def test_saglik_durumu_okur(cihaz):
    _surucu().saglik()
    assert cihaz.metotlar() == ["get_properties"]


# --- hata siniflari: ulasilamadi / token / reddetti ---

def test_supurgeye_ulasilamazsa(cihaz):
    cihaz.cevrimdisi = True
    with pytest.raises(miio.MiioUlasilamadi, match="süpürgeye ulaşılamadı"):
        _surucu().saglik()


def test_yanlis_token(monkeypatch):
    sahte = SahteSupurge(token=bytes.fromhex("ab" * 16))
    monkeypatch.setattr(miio, "udp_alisveris", sahte)
    with pytest.raises(miio.MiioTokenHatasi) as hata:
        _surucu().supur()
    metin = str(hata.value)
    assert "süpürge ağda ama komuta cevap vermedi" in metin
    assert "python -m ev.arac.xiaomi_token" in metin
    assert TOKEN_HEX not in metin and "ab" * 16 not in metin


def test_cihaz_hata_bildirirse(cihaz):
    cihaz.hata = {"code": -5001, "message": "command error"}
    with pytest.raises(miio.MiioHatasi, match="süpürge komutu reddetti"):
        _surucu().sarja_gonder()


def test_token_yoksa_kurulusta_hata():
    with pytest.raises(ValueError, match="xiaomi_token"):
        dreame.DreameSupurge(CIHAZ, {})


# --- model ---

def test_model_kayitta_yoksa_cihaza_bir_kez_sorulur(cihaz):
    s = _surucu(model=None)
    s.supur()
    s.durdur()
    assert cihaz.metotlar() == ["miIO.info", "action", "action"]
    assert cihaz.eylemler() == [(2, 1, []), (4, 2, [])]


@pytest.mark.parametrize("model", [
    "dreame.vacuum.r9309a",     # L10s Pro Ultra: tabloda yok
    "dreame.vacuum.mc1808",     # kimlikleri TERS (2.1 = sarja don)
    "dreame.vacuum.zz9999",
    "roborock.vacuum.s5",       # Dreame degil
    "zhimi.airp.meb1"])
def test_tabloda_olmayan_modele_hicbir_sey_gonderilmez(cihaz, model):
    cihaz.model = model
    s = _surucu(model=None)
    for eylem in ("supur", "duraklat", "durdur", "sarja_gonder", "durum",
                  "saglik"):
        with pytest.raises(miio.MiioHatasi, match="dreame:"):
            s.eylem(eylem) if eylem != "saglik" else s.saglik()
    assert cihaz.metotlar() == ["miIO.info"]    # yalniz model sorusu


@pytest.mark.parametrize("model", ["dreame.vacuum.r9309a",
                                   "dreame.vacuum.mc1808"])
def test_kayitta_bilinmeyen_model_kurulusta_hata(model):
    with pytest.raises(ValueError, match="tabloda yok"):
        _surucu(model=model)


def test_dreame_olmayan_model_mesaji():
    with pytest.raises(ValueError, match="Dreame süpürge modeli değil"):
        _surucu(model="zhimi.airp.meb1")


def test_tablo_satirlari_tutarli():
    # Kaynak: miot-spec.org resmi tanimlari (baslikta). Cekirdek kimlikler
    # tablodaki butun modellerde ayni; yalniz `durdur` iki bicimli.
    assert dreame.MODELLER
    for model, satir in dreame.MODELLER.items():
        assert model.startswith("dreame.vacuum."), model
        kod = model.rsplit(".", 1)[1]
        assert kod[0] in "pr" and kod[1:5].isdigit(), model
        assert satir["ozellikler"] == {"durum": (2, 1), "hata": (2, 2),
                                       "pil": (3, 1)}, model
        eylemler = satir["eylemler"]
        assert {a: eylemler[a] for a in ("supur", "duraklat",
                                         "sarja_gonder")} == {
            "supur": (2, 1), "duraklat": (2, 2), "sarja_gonder": (3, 1)}
        assert eylemler["durdur"] in ((4, 2), (2, 2)), model
    assert dreame.MODELLER[MODEL]["eylemler"]["durdur"] == (4, 2)
    assert dreame.MODELLER[SADE_MODEL]["eylemler"]["durdur"] == (2, 2)
    assert dreame.MODELLER[MODEL]["ad"] == "L10s Ultra"
    # kimlikleri farkli / kaynaklari celisen aile tabloya giremez
    assert not [m for m in dreame.MODELLER if m.endswith("1808")]
    # temizleyici tablosuyla karismaz
    assert not set(dreame.MODELLER) & set(miio.MODELLER)


# --- kayit + panel ---

def test_surucu_kayitli():
    nesneler = surucu.olustur({"supurge": CIHAZ}, GIZLI)
    assert isinstance(nesneler["supurge"], dreame.DreameSupurge)


def test_ornek_kayit_surucuyle_kurulur():
    ornek = json.loads((Path(dreame.__file__).resolve().parents[1]
                        / "cihazlar.ornek.json").read_text(encoding="utf-8"))
    # Ornek kayit bulut (Dreamehome) bicimi: Dreamehome uygulamasina
    # kayitli supurge.
    kayit = ornek["supurge"]
    assert kayit["surucu"] == "dreame" and kayit["tur"] == "supurge"
    assert kayit["baglanti"] == "dreamehome"
    assert kayit["model"] in dreame.MODELLER
    assert "adres" not in kayit and "token_adi" not in kayit
    # ornek gizli dosyasindaki yer tutucu oturumla da kurulur (oturum
    # kullanimda aranir; bkz. test_dreamehome.py)
    gizli_ornek = json.loads((Path(dreame.__file__).resolve().parents[1]
                              / "gizli.ornek.json").read_text(encoding="utf-8"))
    assert isinstance(gizli_ornek["dreame_oturum"], str)
    s = dreame.DreameSupurge(kayit, gizli_ornek)
    assert isinstance(s, dreame.DreamehomeSupurge)


def test_panel_karti(cihaz):
    s = _surucu()
    panel = panel_bilgi.cihaz_paneli(CIHAZ, s, surucu.eylem_listesi(s))
    e = panel["eylemler"]
    sirali = sorted((ad for ad in e if e[ad]["tip"] == "dugme"),
                    key=lambda ad: e[ad]["sira"])
    assert sirali == ["supur", "duraklat", "devam", "durdur",
                      "sarja_gonder"]
    assert [e[ad]["etiket"] for ad in sirali] == [
        "Başlat", "Duraklat", "Devam et", "Durdur", "Şarja gönder"]
    assert all(e[ad]["grup"] == "ana" for ad in sirali)
    assert e["durum"]["tip"] == "durum"
    assert "ac" not in e and "kapat" not in e
    assert cihaz.istekler == []     # kart cizimi aga cikmaz


def test_panel_tablosu_supurge_eylemlerini_tanir():
    # Baska bir supurge surucusu de ayni adlari kullanirsa etiket hazir.
    assert panel_bilgi.VARSAYILAN["supur"]["etiket"] == "Başlat"
    assert panel_bilgi.VARSAYILAN["sarja_gonder"]["etiket"] == "Şarja gönder"
    # TV'nin duraklat/durdur'u katlanir bolumde kalir
    assert panel_bilgi.VARSAYILAN["durdur"]["grup"] == "diger"
