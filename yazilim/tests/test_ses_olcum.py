"""Olcum duzeneginin (ses/olcum.py) kendisi + eski/yeni kip sayilari.

Duzenek gercek Dinleyici'yi sentetik seviyelerle kosturur; sayilar canli
kayittaki sorunlari yeniden uretir (eski kip) ve iyilestirmeleri kilitler
(yeni kip). Ag / cihaz / bulut yok.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import olcum

SENARYO = {s.ad: s for s in olcum.SENARYOLAR}
# Kullanicinin gercekten komut soyledigi, sorunsuz islenmesi gereken senaryolar
SAKIN_KOMUTLAR = ["sakin_oda_komut", "tek_nefes_komut", "iki_parcali_cumle",
                  "kisik_heceli_cumle", "kisik_sesli_kullanici",
                  "yuksek_ilk_kelime", "uzun_cumle"]
TOHUMLAR = range(20)


def test_uretilen_parcalarin_seviyesi_hedefte_ve_tekrarlanabilir():
    s = SENARYO["kisik_sesli_kullanici"]
    parcalar, etiketler = s.uret(tohum=3)
    kullanici = [np.sqrt((p ** 2).mean())
                 for p, e in zip(parcalar, etiketler) if e == "kullanici"]
    assert kullanici == pytest.approx([0.037, 0.046], rel=1e-4)
    tekrar, _ = s.uret(tohum=3)
    assert all((a == b).all() for a, b in zip(parcalar, tekrar))
    assert olcum.kostur(s, "eski", 3) == olcum.kostur(s, "eski", 3)


def test_senaryo_adlari_tekil_ve_aciklamali():
    assert len(SENARYO) == len(olcum.SENARYOLAR)
    assert all(s.aciklama for s in olcum.SENARYOLAR)


@pytest.mark.parametrize("ad", SAKIN_KOMUTLAR)
def test_eski_kip_sakin_odada_cumle_tam_ve_zamaninda(ad):
    """Duzenegin saglamasi: sorun olmayan durumda ideal sayilar cikar."""
    for tohum in TOHUMLAR:
        o = olcum.kostur(SENARYO[ad], "eski", tohum)
        assert o["kirpilan_sn"] == 0, (ad, tohum)
        assert o["bit_gecikme_sn"] == 0.75, (ad, tohum)  # uc sessiz parca
        assert o["bas_hata_sn"] in (-0.25, 0.0), (ad, tohum)  # bir parca on pay
        assert o["stt_cagri"] == 1 and o["beyne_giden"] == 1
        assert not o["sinir"]


# --- eski kip: canli kayitta gorulen sorunlar yeniden uretilir --------------

def test_eski_kip_gurultulu_odada_cumle_sonu_saniyelerce_gecikir():
    o = olcum.ortalama(SENARYO["gurultulu_oda_komut"], "eski", TOHUMLAR)
    assert o["kirpilan_sn"] == 0
    assert o["bit_gecikme_sn"] >= 2.5   # ideal 0.75; kayitta ~3 sn goruldu
    assert o["fazla_sn"] >= 2.75        # STT'ye giden gurultu


def test_eski_kip_uydurma_dokum_ve_uyandirma_tekrari_beyne_gider():
    for ad in ("zayif_gurultu_cop_dokum", "uyandirma_sozcugu_tekrari"):
        o = olcum.kostur(SENARYO[ad], "eski")
        assert o["beyne_giden"] == 1, ad


def test_eski_kip_esik_ustu_tv_diyalogu_cumleye_karisir():
    """Bilinen, COZULMEMIS durum: VAD'in 'konusma' dedigi esik ustu TV sesi."""
    o = olcum.ortalama(SENARYO["tv_diyalogu_sonra_kullanici"], "eski", TOHUMLAR)
    assert o["bas_hata_sn"] == -1.0      # TV'nin 1 sn'si cumlenin basinda
    assert o["bit_gecikme_sn"] > 2.0
    yanlis = olcum.kostur(SENARYO["yanlis_uyanma_tv"], "eski")
    assert yanlis["stt_cagri"] == 1 and yanlis["sinir"]


def test_sessiz_yanlis_uyanmada_stt_yok_bir_efendim():
    o = olcum.kostur(SENARYO["yanlis_uyanma_sessiz"], "eski")
    assert (o["stt_cagri"], o["beyne_giden"], o["efendim"]) == (0, 0, 1)


def test_tablo_her_senaryo_ve_kip_icin_satir_basar():
    cikti = olcum.tablo(tohumlar=range(2))
    assert len(cikti.splitlines()) == 1 + len(olcum.SENARYOLAR) * len(olcum.KIPLER)


# --- yeni kip = varsayilan: arka plan yalniz OLCULUR, cumle sinirlari eski --

@pytest.mark.parametrize("ad", [s.ad for s in olcum.SENARYOLAR])
def test_yeni_kip_cumle_sinirlarini_degistirmez(ad):
    """Varsayilanda uyarlama kapali: STT'ye giden ses eskiyle birebir ayni
    (fark yalniz dokum suzgecinin Claude'a gitmesini onledigi cumlelerde)."""
    for tohum in range(8):
        eski = olcum.kostur(SENARYO[ad], "eski", tohum)
        yeni = olcum.kostur(SENARYO[ad], "yeni", tohum)
        for alan in ("bas_hata_sn", "bit_gecikme_sn", "kirpilan_sn",
                     "fazla_sn", "sinir", "stt_cagri", "stt_sn"):
            assert yeni[alan] == eski[alan], (ad, tohum, alan)


# --- uyarlamali kip (SES_UYARLAMALI_ESIK=1): ses/gurultu.py -----------------
# Buradaki kazanc, duzenegin VAD varsayimina (vad_kuyruk) baglidir; gercek
# seste dogrulanmadi. Bu yuzden dinleyicide varsayilan olarak kapalidir.

@pytest.mark.parametrize("ad", SAKIN_KOMUTLAR)
def test_uyarlamali_kip_sakin_odada_eskiyle_birebir_ayni(ad):
    for tohum in TOHUMLAR:
        assert (olcum.kostur(SENARYO[ad], "uyarlamali", tohum)
                == olcum.kostur(SENARYO[ad], "eski", tohum)), (ad, tohum)


def test_uyarlamali_kip_gurultulu_odada_cumle_sonu_zamaninda():
    eski = olcum.ortalama(SENARYO["gurultulu_oda_komut"], "eski", TOHUMLAR)
    yeni = olcum.ortalama(SENARYO["gurultulu_oda_komut"], "uyarlamali", TOHUMLAR)
    assert yeni["bit_gecikme_sn"] <= 1.25          # eski ~3.2, ideal 0.75
    assert eski["bit_gecikme_sn"] - yeni["bit_gecikme_sn"] >= 1.75
    assert yeni["fazla_sn"] <= 1.5                 # eski ~3.4
    assert yeni["kirpilan_sn"] == 0


@pytest.mark.parametrize("ad", [s.ad for s in olcum.SENARYOLAR])
def test_uyarlamali_kip_hicbir_senaryoda_kullanici_sozunu_kirpmaz(ad):
    for tohum in TOHUMLAR:
        eski = olcum.kostur(SENARYO[ad], "eski", tohum)
        yeni = olcum.kostur(SENARYO[ad], "uyarlamali", tohum)
        if eski["kirpilan_sn"] is None:
            continue
        assert yeni["kirpilan_sn"] <= eski["kirpilan_sn"], (ad, tohum)
        assert yeni["kirpilan_sn"] == 0, (ad, tohum)


def test_uyarlamali_kip_tur_ici_tabanla_tv_diyalogunu_cozer():
    """Eskiden 'cozulmeyenler' arasindaydi: VAD'in
    'konusma' dedigi esik ustu TV diyalogu, sonra kullanici. Tur ici taban
    (gurultu.tur_tabani: sozden ONCEKI zayif parcalar) cumleyi zamaninda
    bitirir, soz kirpmadan."""
    ad = "tv_diyalogu_sonra_kullanici"
    for tohum in range(5):
        eski = olcum.kostur(SENARYO[ad], "eski", tohum)
        yeni = olcum.kostur(SENARYO[ad], "uyarlamali", tohum)
        assert yeni["bit_gecikme_sn"] <= 1.5, tohum
        assert eski["bit_gecikme_sn"] - yeni["bit_gecikme_sn"] >= 1.5, tohum
        assert yeni["kirpilan_sn"] == 0, tohum


def test_uyarlamali_kip_cozmedikleri_durustce_kilitli():
    """Tek nefes komutta (uyaninca hemen soz: once gelen parca yok) ve
    kullanici hic konusmadiysa (yanlis uyanma, yalniz TV) uyarlama DEVREYE
    GIRMEZ: sayilar eskiyle ayni kalir. Tek nefes bilerek cozulmuyor: sozden
    sonraki zayif parcalar kullanicinin kendi kisik heceleri olabilir. Biri
    bunu iyilestirirse bu test bilerek kirilir."""
    for ad in ("gurultulu_oda_tek_nefes", "yanlis_uyanma_tv"):
        for tohum in range(5):
            assert (olcum.kostur(SENARYO[ad], "uyarlamali", tohum)["stt_sn"]
                    == olcum.kostur(SENARYO[ad], "eski", tohum)["stt_sn"]), ad


# --- yeni kip: soz olmayan dokum suzgeci (ses/dokum_suzgeci.py) -------------

@pytest.mark.parametrize("ad", ["zayif_gurultu_cop_dokum",
                                "uyandirma_sozcugu_tekrari"])
def test_yeni_kip_soz_olmayan_dokum_beyne_gitmez(ad):
    eski = olcum.kostur(SENARYO[ad], "eski")
    yeni = olcum.kostur(SENARYO[ad], "yeni")
    assert (eski["beyne_giden"], yeni["beyne_giden"]) == (1, 0)
    assert yeni["stt_cagri"] == 1   # STT cagrisi yine yapilir (kazanc Claude'da)
    # "Efendim?" kazanci YOK: atilan dokumden sonra kullanici susarsa yine denir
    assert yeni["efendim"] >= eski["efendim"]
