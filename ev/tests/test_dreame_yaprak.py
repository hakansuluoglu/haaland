"""Dreame surucusunun panel yapragi icin eklenenleri: hal, iptal, cocuk
kilidi / hali emisi, oda tekrari, ayrinti hazneleri, harita kancalari.
Sahte bulut; gercek ag YOK."""
import json

import pytest

from ev import surucu
from ev.suruculer import dreame, dreamehome
from ev.tests import dreame_sahte as sahte
from ev.tests.test_dreame_gelismis import (  # noqa: F401 (fikstur)
    ODALAR, _surucu, bulut, gizli, yalitim)

BITIR, SARJA_DON, ISTASYON_ISI, HARITA_ISTE = (4, 2), (3, 1), (4, 4), (6, 1)


@pytest.fixture(autouse=True)
def beklemesiz(monkeypatch):
    monkeypatch.setattr(dreame, "IPTAL_BEKLEME_SN", 0)


# --- hal ---

@pytest.mark.parametrize("ozellik, hal", [
    ({}, "rihtim"),
    ({(2, 1): 1, (3, 2): 2, (4, 7): 1}, "calisiyor"),
    ({(2, 1): 3, (3, 2): 2, (4, 7): 6, (4, 17): 1}, "duraklatildi"),
    ({(2, 1): 5, (3, 2): 5, (4, 7): 1}, "donuyor"),
    ({(2, 1): 21, (4, 25): 4, (4, 7): 32}, "yarim"),
    ({(2, 1): 8, (4, 25): 2}, "istasyon"),
    ({(2, 1): 32}, "mesgul"),
    ({(2, 1): 4, (2, 2): 12, (3, 2): 2, (4, 7): 6}, "hata"),
    ({(2, 1): 2, (3, 2): 2}, "bosta"),
])
def test_hal(bulut, gizli, ozellik, hal):
    bulut.ozellikler.update(ozellik)
    assert _surucu(gizli).durum()["hal"] == hal


def test_hal_beri_hal_degisince_yenilenir(bulut, gizli, monkeypatch):
    an = [1000.0]
    monkeypatch.setattr(dreame.time, "time", lambda: an[0])
    s = _surucu(gizli)
    assert s.durum()["hal_beri"] == 1000
    an[0] = 2000.0
    assert s.durum()["hal_beri"] == 1000         # ayni hal: ilk goruldugu an
    bulut.ozellikler.update({(2, 1): 21, (4, 25): 4, (4, 7): 32})
    assert s.durum()["hal_beri"] == 2000


# --- iptal ---

def test_iptal_yarim_yikama_bitir_sonra_bitti(bulut, gizli):
    bulut.ozellikler.update({(2, 1): 21, (4, 25): 4, (4, 7): 32,
                             (4, 17): 0, (3, 2): 1})
    bulut.eylem_etkisi[BITIR] = {(2, 1): 13, (4, 25): 0, (4, 7): 0}
    assert _surucu(gizli).iptal() == "bitti, robot istasyonda"
    assert [e for e, _ in bulut.eylemler()] == [BITIR]
    assert not bulut.yazilanlar


def test_iptal_yarim_kalirsa_eve_don_bir_kez_ve_durust_cumle(bulut, gizli):
    bulut.ozellikler.update({(2, 1): 21, (4, 25): 4, (4, 7): 32,
                             (3, 2): 1})
    sonuc = _surucu(gizli).iptal()
    assert [e for e, _ in bulut.eylemler()] == [BITIR, SARJA_DON]
    assert sonuc.startswith("hâlâ paspas yıkama duraklatıldı")
    assert "ev düğmesine" in sonuc


def test_iptal_kurutmayi_durdurur(bulut, gizli):
    bulut.ozellikler.update({(2, 1): 8, (4, 25): 2, (4, 7): 0, (3, 2): 1})
    bulut.eylem_etkisi[ISTASYON_ISI] = {(2, 1): 13, (4, 25): 0}
    assert _surucu(gizli).iptal() == "bitti, robot istasyonda"
    assert bulut.eylemler() == [(ISTASYON_ISI, [{"piid": 10,
                                                 "value": "3,0"}])]


def test_iptal_temizlikte_bitirir_ve_eve_yollar(bulut, gizli):
    bulut.ozellikler.update({(2, 1): 1, (4, 7): 1, (3, 2): 2})
    bulut.eylem_etkisi[BITIR] = {(2, 1): 2, (4, 7): 0}
    bulut.eylem_etkisi[SARJA_DON] = {(2, 1): 5, (3, 2): 5}
    assert _surucu(gizli).iptal() == "görev bitti, robot istasyona dönüyor"
    assert [e for e, _ in bulut.eylemler()] == [BITIR, SARJA_DON]


def test_iptal_is_yokken_hicbir_sey_yollamaz(bulut, gizli):
    assert _surucu(gizli).iptal() == "zaten iş yok; robot istasyonda"
    assert not bulut.eylemler() and not bulut.yazilanlar


@pytest.mark.parametrize("durum", [16, 32, 33])
def test_iptal_istasyon_kendi_isindeyken_reddeder(bulut, gizli, durum):
    bulut.ozellikler[(2, 1)] = durum
    with pytest.raises(dreame.SupurgeUygunDegil, match="birkaç dakika"):
        _surucu(gizli).iptal()
    assert not bulut.eylemler()


def test_iptal_durum_okunamazsa_gondermez(bulut, gizli):
    bulut.okuma_kodlari[(2, 1)] = -1
    with pytest.raises(dreamehome.BulutHatasi, match="gönderilmedi"):
        _surucu(gizli).iptal()
    assert not bulut.eylemler()


def test_durdur_eskisi_gibi(bulut, gizli):
    _surucu(gizli).durdur()
    assert [e for e, _ in bulut.eylemler()] == [BITIR]


# --- ac / kapa ayarlar ---

def test_cocuk_kilidi_ve_hali_emisi(bulut, gizli):
    s = _surucu(gizli)
    assert s.cocuk_kilidi("kapat") == "çocuk kilidi: kapalı"
    assert s.halida_emis_artir("aç") == "halıda emiş artırma: açık"
    assert bulut.yazilanlar == [((4, 27), 0), ((4, 12), 1)]
    with pytest.raises(ValueError, match="aç, kapat"):
        s.cocuk_kilidi("belki")
    with pytest.raises(ValueError, match="değer gerekli"):
        s.halida_emis_artir()


# --- oda temizligi: tekrar + harita numarasi ---

def _secimler(bulut):
    girdi = bulut.eylemler()[-1][1]
    return json.loads(girdi[1]["value"])["selects"]


def test_oda_tekrar(bulut, gizli):
    s = _surucu(gizli, odalar=ODALAR)
    assert s.oda_temizle("Mutfak, Salon; 2 kez") == \
        "oda temizliği: Mutfak, Salon; 2 kez"
    assert [x[:2] for x in _secimler(bulut)] == [[3, 2], [1, 2]]
    s.oda_temizle("Mutfak")
    assert _secimler(bulut)[0][1] == 1
    for kotu in ("Mutfak; 4 kez", "Mutfak; 0 kez"):
        with pytest.raises(ValueError, match="1-3"):
            s.oda_temizle(kotu)


def test_oda_numarasi_haritadan(bulut, gizli):
    s = _surucu(gizli, odalar=ODALAR)
    with pytest.raises(ValueError, match="tanınmadı"):
        s.oda_temizle("5")
    s._harita_odalari = [("İkinci yatak odası", 5), ("Mutfak", 3)]
    assert s.oda_temizle("3, 5") == \
        "oda temizliği: Mutfak, İkinci yatak odası"
    assert [x[0] for x in _secimler(bulut)] == [3, 5]
    # sesli komut ad ister: haritadaki ad kayitta yoksa tanimaz
    with pytest.raises(ValueError):
        s.oda_temizle("ikinci yatak odası")


# --- ayrinti: yaprak alanlari ---

def test_ayrinti_yaprak_alanlari(bulut, gizli):
    a = _surucu(gizli).ayrinti()
    assert a["hazneler"] == [
        {"ad": "Temiz su", "durum": "Az", "uyari": True},
        {"ad": "Kirli su", "durum": "Tamam", "uyari": False},
        {"ad": "Toz torbası", "durum": "Tamam", "uyari": False},
        {"ad": "Deterjan", "durum": "Tamam", "uyari": False}]
    assert a["sarf_esigi"] == dreame.SARF_ESIGI
    assert a["acik_kapali"] == {"cocuk_kilidi": True,
                                "halida_emis_artir": True}
    assert a["toz_bosaltilabilir"] is True
    json.dumps(a)


# --- harita kancalari ---

def test_harita_kancalari_eylem_degil(bulut, gizli):
    s = _surucu(gizli)
    adlar = {e["ad"] for e in surucu.eylem_listesi(s)}
    assert not any("harita" in ad for ad in adlar)
    for ad in ("_harita_cercevesi_iste", "_dosya_metni", "harita"):
        with pytest.raises(KeyError):
            s.eylem(ad)


def test_harita_cercevesi_istegi(bulut, gizli):
    bulut.eylem_ciktisi[HARITA_ISTE] = [{"piid": 1, "value": "YUK"}]
    s = _surucu(gizli)
    s.durum()
    assert s._yavas is not None
    assert s._harita_cercevesi_iste() == [{"piid": 1, "value": "YUK"}]
    (eylem, girdi), = bulut.eylemler()
    assert eylem == HARITA_ISTE
    assert girdi == [{"piid": 2, "value":
                      '{"req_type":1,"frame_type":"I","force_type":1}'}]
    assert s._yavas is not None             # durum onbellegi atilmadi
    bulut.eylem_kodu = -1
    with pytest.raises(dreamehome.BulutHatasi, match="harita isteğini"):
        s._harita_cercevesi_iste()


def test_harita_kaydi_ve_dosya(bulut, gizli, monkeypatch):
    sahte.haritali_bulut(bulut)
    monkeypatch.setattr(dreamehome, "_ham_indir", bulut.indir)
    s = _surucu(gizli)
    ad, anahtar, md5 = s._harita_kaydi()
    assert (ad, anahtar, md5) == (sahte.HARITA_DOSYASI, None,
                                  sahte.HARITA_OZETI)
    assert json.loads(s._dosya_metni(ad))["curr_id"] == 11
    assert not bulut.eylemler() and not bulut.yazilanlar


def test_yerel_surucude_harita_yok():
    s = dreame.DreameSupurge(
        {"ad": "S", "tur": "supurge", "surucu": "dreame", "adres": "10.0.0.9",
         "token_adi": "t", "model": "dreame.vacuum.r2228o"},
        {"t": "00" * 16})
    assert s._HARITA_VAR is False
    with pytest.raises(NotImplementedError):
        s._harita_cercevesi_iste()


# --- yalniz yaprakta: rutin adimi da sesli komut da olmaz ---

def test_yaprak_eylemleri_rutine_ve_sese_girmez(bulut, gizli):
    from ev import komut_ev, panel_bilgi, rutin

    nesne = _surucu(gizli)
    bilgi = panel_bilgi.eylem_bilgisi(nesne, surucu.eylem_listesi(nesne))
    yalniz_yaprak = {"iptal", "cocuk_kilidi", "halida_emis_artir"}
    assert {ad for ad, b in bilgi.items() if b.get("rutin") is False} \
        == yalniz_yaprak
    for ad in sorted(yalniz_yaprak):
        with pytest.raises(rutin.Gecersiz):
            rutin._adim({"cihaz": "supurge", "eylem": ad,
                         "deger": "aç" if ad != "iptal" else None},
                        {"supurge": bilgi})
    # eskiden beri rutinde olanlar yine olur
    assert rutin._adim({"cihaz": "supurge", "eylem": "supur"},
                       {"supurge": bilgi}) == {"cihaz": "supurge",
                                               "eylem": "supur"}
    # sesli komut tablolari (komut_ev) bu eylemleri hic anmaz
    with open(komut_ev.__file__, encoding="utf-8") as f:
        kaynak = f.read()
    for ad in yalniz_yaprak:
        assert '"%s"' % ad not in kaynak, ad
