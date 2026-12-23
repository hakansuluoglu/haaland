"""ev/homeconnect_yerel/oturum.py yazma API'si — sahte kahve makinesiyle
(hc_sahte.SahteKahveMakinesi, 127.0.0.1): acma (durulama), icecek
(ilerleme 0->100), cihaz retleri, yerel on denetimler, icecek ortasinda
kopus, cevapsiz baslatma. Evdeki makineye baglanilmaz.

Testler yalniz "ne gonderildi"ye degil, sahte makinenin "aslinda hangi
icecegi hangi ayarla yaptigina" (makine.icecekler) da bakar.
"""
import threading
import time

import pytest

from ev.homeconnect_yerel import oturum as ot
from ev.homeconnect_yerel import profil
from ev.homeconnect_yerel.yazma import YazmaIzni, YazmaYasak
from ev.tests import hc_sahte
from ev.tests.hc_sahte import (AMERICANO, CAPPUCCINO, DEADEYE, ESPRESSO,
                               bekle_kosul)

SERT, ML, COKLU, AROMA = 5121, 5122, 5125, 5136
GUC, CALISMA, ILERLEME, AKTIF = 539, 552, 542, 256
HIZLI = dict(baglanti_sn=1.0, istek_sn=1.0, ping_araligi=30.0,
             pong_bekleme=30.0, ilk_gecikme=0.05, azami_gecikme=0.2,
             azami_oturum_sn=0)


@pytest.fixture(scope="module")
def aciklama(tmp_path_factory):
    yol = hc_sahte.profil_zip(tmp_path_factory.mktemp("p") / "p.zip")
    return profil.oku(str(yol)).aciklama


@pytest.fixture
def kur(aciklama):
    acik = []

    def kur_(**makine_ayari):
        makine = hc_sahte.SahteKahveMakinesi(**makine_ayari)
        bildirimler = []
        oturum = ot.Oturum("127.0.0.1", hc_sahte.ANAHTAR, port=makine.port,
                           gunluk=lambda satir: None,
                           dinleyici=bildirimler.append,
                           yazma_izni=YazmaIzni(aciklama), **HIZLI)
        oturum.bildirimler = bildirimler
        acik.append((makine, oturum))
        oturum.baslat()
        assert oturum.hazir_bekle(3)
        assert bekle_kosul(oturum.taze_mi)
        return makine, oturum
    yield kur_
    for makine, oturum in acik:
        oturum.durdur(2)
        makine.kapat()


def _deger(*ciftler):
    return [{"uid": u, "value": v} for u, v in ciftler]


def _postlar(makine):
    return [(m["resource"], m["data"]) for m in makine.mesajlar()
            if m["action"] == "POST"]


def _oku(oturum, aciklama, ad):
    return ot._oku(aciklama, oturum.degerler(), ad)


def _hazir(oturum, aciklama):
    return bekle_kosul(lambda: _oku(
        oturum, aciklama, "BSH.Common.Status.OperationState") == "Ready")


# --- acma / kapatma ---

def test_bekleme_modundan_acma_durulama_sonra_hazir(kur, aciklama):
    makine, oturum = kur()
    assert _oku(oturum, aciklama, "BSH.Common.Setting.PowerState") == \
        "Standby"
    oturum.guc_yaz(True)
    assert _postlar(makine) == [("/ro/values", _deger((GUC, 2)))]
    # durulama: once Run + RinsePhase, sonra Ready
    assert bekle_kosul(lambda: _oku(
        oturum, aciklama,
        "ConsumerProducts.CoffeeMaker.Status.ProcessPhase") == "RinsePhase")
    assert _hazir(oturum, aciklama)
    assert _oku(oturum, aciklama, "BSH.Common.Setting.PowerState") == "On"
    # acilinca secenekler secili programin sinirlariyla yazilabilir (sahte
    # makinenin VARSAYIMI); onbellege descriptionChange'ten islenir
    assert bekle_kosul(lambda: oturum.aciklama_degisiklikleri()
                       .get(ML, {}).get("access") == "READWRITE")
    assert oturum.aciklama_degisiklikleri()[ML]["min"] == 100   # Americano


def test_kapatma_bekleme_modu(kur, aciklama):
    makine, oturum = kur(acik=True)
    oturum.guc_yaz(False)
    assert _postlar(makine) == [("/ro/values", _deger((GUC, 3)))]
    assert bekle_kosul(lambda: _oku(
        oturum, aciklama, "BSH.Common.Status.OperationState") == "Inactive")


def test_icecek_hazirlanirken_kapatilmaz(kur, aciklama):
    makine, oturum = kur(acik=True, adim_sn=0.5)
    oturum.program_baslat(ESPRESSO)
    assert bekle_kosul(lambda: oturum.degerler().get(CALISMA) == 3)
    with pytest.raises(ot.MakineHazirDegil, match="bitince kapat"):
        oturum.guc_yaz(False)
    assert [k for k, _ in _postlar(makine)] == ["/ro/activeProgram"]


# --- icecek ---

def test_icecek_birlikte_secenekler_hedefe_gider(kur, aciklama):
    # secili program bir Americano favorisi — gercek dokumdeki gibi
    makine, oturum = kur(acik=True)
    adimlar = oturum.program_baslat(
        ESPRESSO, _deger((SERT, 60), (ML, 40)))
    assert adimlar == [("/ro/activeProgram", [
        {"program": ESPRESSO, "options": _deger((SERT, 60), (ML, 40))}])]
    assert _postlar(makine) == adimlar
    # makine Espresso'yu bu ayarlarla yapti (secili programinkiyle degil)
    assert makine.icecekler == [(ESPRESSO, {SERT: 60, ML: 40, COKLU: False,
                                            AROMA: 20})]
    # ilerleme 0 -> 100, bitti, sonra hazir; NOTIFY'lar dinleyiciye
    assert bekle_kosul(lambda: oturum.degerler().get(ILERLEME) == 100)
    assert bekle_kosul(lambda: oturum.degerler().get(AKTIF) == 0
                       and oturum.degerler().get(CALISMA) == 1)
    ilerlemeler = [o["value"] for m in oturum.bildirimler
                   for o in m.get("data", []) if o.get("uid") == ILERLEME]
    assert [i for i in ilerlemeler if i] == [25, 50, 75, 100]
    calismalar = [o["value"] for m in oturum.bildirimler
                  for o in m.get("data", []) if o.get("uid") == CALISMA]
    assert calismalar == [3, 6, 1]          # Run, Finished, Ready
    assert oturum.degerler()[4099] == 1201  # sayac


def test_seceneksiz_iki_yontem_ayni(kur):
    makine, oturum = kur(acik=True)
    assert oturum.baslatma_adimlari(ESPRESSO, (), "once_yaz") == \
        oturum.baslatma_adimlari(ESPRESSO, (), "birlikte") == [
            ("/ro/activeProgram", [{"program": ESPRESSO, "options": []}])]
    with pytest.raises(ValueError):
        oturum.baslatma_adimlari(ESPRESSO, (), "secip_baslat")


def test_once_yaz_secili_hedefse_secenek_sonra_baslatma(kur):
    makine, oturum = kur(acik=True, secili=ESPRESSO)
    oturum.program_baslat(ESPRESSO, _deger((SERT, 80), (ML, 45)),
                          yontem="once_yaz")
    assert _postlar(makine) == [
        ("/ro/values", _deger((SERT, 80), (ML, 45))),
        ("/ro/activeProgram", [{"program": ESPRESSO, "options": []}])]
    assert makine.icecekler == [(ESPRESSO, {SERT: 80, ML: 45, COKLU: False,
                                            AROMA: 20})]


@pytest.mark.parametrize("hedef, secenekler", [
    # canli sinirlar (Americano 100-160) zaten reddederdi
    (ESPRESSO, _deger((SERT, 60), (ML, 40))),
    # canli sinirlar GECIRIR (160 Americano'da da gecerli) ama 160 Americano'ya
    # yazilir, DeadEye baska ayarla akardi: secili program denetimi reddeder
    (DEADEYE, _deger((ML, 160))),
])
def test_once_yaz_secili_program_farkliysa_gondermez(kur, hedef, secenekler):
    makine, oturum = kur(acik=True)        # secili Favorite.001
    with pytest.raises(ot.SecenekReddedildi, match="seçili içecek farklı"):
        oturum.program_baslat(hedef, secenekler, yontem="once_yaz")
    time.sleep(0.1)
    assert _postlar(makine) == [] and makine.icecekler == []


def test_favori_temel_program_ve_kayitli_seceneklerle(kur):
    makine, oturum = kur(acik=True)
    oturum.program_baslat(AMERICANO, _deger((SERT, 60), (ML, 160),
                                            (COKLU, False)))
    assert makine.icecekler == [(AMERICANO, {SERT: 60, ML: 160,
                                             COKLU: False})]


# --- cihaz retleri ---

@pytest.mark.parametrize("kod, tur, metin", [
    (537, ot.UzaktanKapali, "uzaktan kontrol kapalı"),
    (538, ot.UzaktanKapali, "Uzaktan başlatma"),
    (539, ot.ElleKullaniliyor, "elle kullanılıyor"),
    (540, ot.MakineHazirDegil, "hazır değil"),
    (527, ot.SecenekReddedildi, "kabul etmedi"),
    (400, ot.SecenekReddedildi, "kabul etmedi"),
])
def test_cihaz_retleri_turkce_ve_yeniden_denenmez(kur, kod, tur, metin):
    makine, oturum = kur(acik=True,
                         hata_kodlari={"/ro/activeProgram": kod})
    with pytest.raises(tur, match=metin) as hata:
        oturum.program_baslat(CAPPUCCINO)
    assert hata.value.kod == kod and hata.value.soylenir
    time.sleep(0.2)
    assert [k for k, _ in _postlar(makine)] == ["/ro/activeProgram"]
    assert makine.icecekler == []


def test_secenekler_baslatmayla_birlikte_400_ise_icecek_yok(kur):
    makine, oturum = kur(acik=True, birlikte_400=True)
    with pytest.raises(ot.SecenekReddedildi) as hata:
        oturum.program_baslat(ESPRESSO, _deger((SERT, 60), (ML, 40)))
    assert hata.value.kod == 400
    assert len(_postlar(makine)) == 1 and makine.icecekler == []


def test_tam_takim_isteyen_makine_eksik_secenegi_400_reddeder(kur):
    """Sahte anahtar bos degil: eksik takim (BeanAmount+FillQuantity)
    reddedilir — suruculerin tam takim yolladigini kanitlayan testlere
    dayanak."""
    makine, oturum = kur(acik=True, tam_takim=True)
    with pytest.raises(ot.SecenekReddedildi) as hata:
        oturum.program_baslat(ESPRESSO, _deger((SERT, 60), (ML, 40)))
    assert hata.value.kod == 400 and makine.icecekler == []
    oturum.program_baslat(ESPRESSO, _deger((SERT, 60), (ML, 40),
                                           (COKLU, False), (AROMA, 20)))
    assert makine.icecekler == [(ESPRESSO, {SERT: 60, ML: 40, COKLU: False,
                                            AROMA: 20})]


def test_once_yaz_secenek_reddedilirse_baslatma_gitmez(kur):
    makine, oturum = kur(acik=True, secili=ESPRESSO,
                         hata_kodlari={"/ro/values": 531})
    with pytest.raises(ot.SecenekReddedildi, match="bu ayarı"):
        oturum.program_baslat(ESPRESSO, _deger((ML, 45)), yontem="once_yaz")
    assert [k for k, _ in _postlar(makine)] == ["/ro/values"]
    assert makine.icecekler == []


def test_guc_reddi_turkce(kur):
    makine, oturum = kur(hata_kodlari={"/ro/values": 537})
    with pytest.raises(ot.UzaktanKapali):
        oturum.guc_yaz(True)


# --- yerel on denetimler: hicbir sey gonderilmez ---

@pytest.mark.parametrize("makine_ayari, tur, metin", [
    (dict(), ot.MakineHazirDegil, "önce aç"),
    (dict(acik=True, elle=True), ot.ElleKullaniliyor, "elle"),
    (dict(acik=True, uzaktan=False), ot.UzaktanKapali, "Uzaktan başlatma"),
    (dict(acik=True, ek_degerler={CALISMA: 3}), ot.MakineHazirDegil,
     "çalışıyor"),
])
def test_on_denetim_gondermeden_reddeder(kur, makine_ayari, tur, metin):
    makine, oturum = kur(**makine_ayari)
    # bekleme modunda secenekler READ: yine de once "once ac" soylenir
    with pytest.raises(tur, match=metin) as hata:
        oturum.program_baslat(ESPRESSO, _deger((SERT, 60), (ML, 40)))
    assert hata.value.soylenir
    time.sleep(0.1)
    assert _postlar(makine) == []


def test_durulama_surerken_baslatilmaz(kur):
    makine, oturum = kur(durulama_sn=1.0)
    oturum.guc_yaz(True)
    assert bekle_kosul(lambda: oturum.degerler().get(CALISMA) == 3)
    with pytest.raises(ot.MakineHazirDegil, match="çalışıyor"):
        oturum.program_baslat(ESPRESSO)
    assert [k for k, _ in _postlar(makine)] == ["/ro/values"]


def test_guncel_degerler_okunmadiysa_baslatilmaz(aciklama):
    makine = hc_sahte.SahteKahveMakinesi(
        acik=True, hata_kodlari={"/ro/allMandatoryValues": 500})
    oturum = ot.Oturum("127.0.0.1", hc_sahte.ANAHTAR, port=makine.port,
                       gunluk=lambda satir: None,
                       yazma_izni=YazmaIzni(aciklama), **HIZLI)
    try:
        oturum.baslat()
        assert oturum.hazir_bekle(3)
        assert not oturum.taze_mi()
        with pytest.raises(ot.MakineHazirDegil, match="güncel durumu"):
            oturum.program_baslat(ESPRESSO)
        assert _postlar(makine) == []
    finally:
        oturum.durdur(2)
        makine.kapat()


def test_baglanti_yokken_yazma_kopuk(aciklama):
    oturum = ot.Oturum("127.0.0.1", hc_sahte.ANAHTAR, port=1,
                       gunluk=lambda satir: None,
                       yazma_izni=YazmaIzni(aciklama), **HIZLI)
    with pytest.raises(ot.MakineHazirDegil):
        oturum.program_baslat(ESPRESSO)
    with pytest.raises(ot.KahveHatasi, match="cevap vermedi"):
        oturum.guc_yaz(True)


# --- kopus ve cevapsizlik ---

def test_icecek_ortasinda_kopus_yeniden_baglanir_guncel_durum(kur,
                                                             aciklama):
    makine, oturum = kur(acik=True, kopus_ilerleme=50, adim_sn=0.1)
    oturum.program_baslat(ESPRESSO)
    assert bekle_kosul(lambda: oturum.baglanti_sayisi >= 2, sure=5)
    # icecek makinede surdu; yeni baglantida guncel durum okunur
    assert bekle_kosul(lambda: oturum.taze_mi()
                       and oturum.degerler().get(CALISMA) == 1
                       and oturum.degerler().get(AKTIF) == 0, sure=5)
    assert oturum.degerler()[4099] == 1201
    # baslatma yeniden DENENMEDI
    assert [k for k, _ in _postlar(makine)] == ["/ro/activeProgram"]
    assert len(makine.icecekler) == 1


def test_baslatmaya_cevap_yoksa_sonuc_bilinmiyor_yeniden_denenmez(kur):
    makine, oturum = kur(acik=True, cevapsiz={"/ro/activeProgram"})
    with pytest.raises(ot.SonucBilinmiyor, match="başlamış olabilir") as h:
        oturum.program_baslat(ESPRESSO, zaman_asimi=0.5)
    assert h.value.soylenir
    time.sleep(1.5)
    assert [k for k, _ in _postlar(makine)] == ["/ro/activeProgram"]


def test_yazmalar_paralel_cagrilarda_karismaz(kur):
    makine, oturum = kur(acik=True)
    hatalar = []

    def yaz(deger):
        try:
            oturum.yaz("/ro/values", _deger((SERT, deger)),
                       program=AMERICANO)
        except Exception as hata:      # pragma: no cover - teshis
            hatalar.append(hata)
    isler = [threading.Thread(target=yaz, args=(d,)) for d in (20, 40, 80)]
    for i in isler:
        i.start()
    for i in isler:
        i.join(3)
    assert hatalar == []
    msg = [m["msgID"] for m in makine.mesajlar() if m["action"] == "POST"]
    assert len(set(msg)) == 3


def test_salt_okunur_yazma_gonderilmez(kur):
    makine, oturum = kur()       # bekleme modu: secenekler READ
    with pytest.raises(YazmaYasak, match="yazilamaz"):
        oturum.yaz("/ro/values", _deger((SERT, 60)), program=AMERICANO)
    assert _postlar(makine) == []
