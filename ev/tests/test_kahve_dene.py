"""ev/arac/kahve_dene.py — elle deneme araci, sahte kahve makinesiyle
(127.0.0.1). Evdeki makineye baglanilmaz."""
import base64

import pytest

from ev.arac import kahve_dene
from ev.tests import hc_sahte
from ev.tests.hc_sahte import AMERICANO, ESPRESSO

SERT, ML, COKLU, AROMA = 5121, 5122, 5125, 5136
HIZLI = dict(baglanti_sn=1.0, istek_sn=1.0, ping_araligi=30.0,
             pong_bekleme=30.0, ilk_gecikme=0.05, azami_gecikme=0.2,
             azami_oturum_sn=0)
SIRLAR = [hc_sahte.ANAHTAR_B64, hc_sahte.ANAHTAR.hex(),
          base64.b64encode(hc_sahte.ANAHTAR).decode(), hc_sahte.PROFIL_SERI,
          hc_sahte.PROFIL_MAC, hc_sahte.PROFIL_HA_ID, hc_sahte.SERI,
          hc_sahte.MAC]


@pytest.fixture(scope="module")
def zip_yolu(tmp_path_factory):
    return hc_sahte.profil_zip(tmp_path_factory.mktemp("p") / "kahve.zip")


@pytest.fixture
def kos(zip_yolu):
    acik = []

    def kos_(argv, cevap="e", makine=None, **makine_ayari):
        makine = makine or hc_sahte.SahteKahveMakinesi(**makine_ayari)
        acik.append(makine)
        satirlar, sorular = [], []

        def sor(soru):
            sorular.append(soru)
            if cevap is None:
                raise AssertionError("soru sorulmamaliydi")
            return cevap
        kod = kahve_dene.main(
            argv + ["--adres", "127.0.0.1", "--port", str(makine.port),
                    "--profil", str(zip_yolu)],
            yaz=satirlar.append, sor=sor, oturum_ayarlari=dict(HIZLI),
            hazir_bekleme=3)
        metin = "\n".join(satirlar)
        for sir in SIRLAR:
            assert sir not in metin
        return kod, metin, sorular, makine
    yield kos_
    for makine in acik:
        makine.kapat()


def _postlar(makine):
    return [(m["resource"], m["data"]) for m in makine.mesajlar()
            if m["action"] == "POST"]


# --- --evet yok: baglanmaz ---

@pytest.mark.parametrize("argv, gidecek", [
    (["ac"], 'POST /ro/values [{"uid": 539, "value": 2}]'),
    (["kapat"], 'POST /ro/values [{"uid": 539, "value": 3}]'),
    (["icecek", "espresso", "--sertlik", "güçlü", "--ml", "40"],
     'POST /ro/activeProgram {"program": 8209, "options": [{"uid": 5121, '
     '"value": 60}, {"uid": 5122, "value": 40}, {"uid": 5125, "value": '
     'false}, {"uid": 5136, "value": 20}]}'),
    (["icecek", "espresso", "--ml", "45", "--yontem", "once_yaz"],
     'POST /ro/values [{"uid": 5122, "value": 45}]\n'
     '  POST /ro/activeProgram {"program": 8209, "options": []}'),
    (["favori", "1"], "Favori 1: içeceği ve ayarları makineden okunur"),
])
def test_evet_olmadan_yalniz_plan_baglanmaz(kos, argv, gidecek):
    kod, metin, sorular, makine = kos(argv, cevap=None)
    assert kod == 0
    assert gidecek in metin
    assert "hiçbir şey gönderilmedi" in metin and "--evet" in metin
    assert makine.tcp_sayisi == 0 and sorular == []


def test_plan_tamamlama_notu_ve_yalniz_verilen(kos):
    kod, metin, _, makine = kos(["icecek", "espresso", "--ml", "45"],
                                cevap=None)
    assert kod == 0 and "varsayılanıyla tamamlandı" in metin
    kod, metin, _, makine = kos(["icecek", "espresso", "--ml", "45",
                                 "--yalniz-verilen"], cevap=None)
    assert kod == 0 and "tamamlandı" not in metin
    assert ('POST /ro/activeProgram {"program": 8209, "options": '
            '[{"uid": 5122, "value": 45}]}' in metin)
    assert makine.tcp_sayisi == 0


def test_bagliyken_yazilamaz_secenek_tamamlanmaz(kos):
    """Makine canli tarifte AromaSelect'i salt-okunur, MultipleBeverages'i
    kullanilamaz gosterirse varsayilanla doldurulmaz (homeconnect_websocket
    gibi); kullanicinin yazdigi aynen gider. Ekranda basilan = giden."""
    makine = hc_sahte.SahteKahveMakinesi(acik=True, secili=ESPRESSO)
    makine._secenek_tarifi = _kisitli(makine._secenek_tarifi)
    kod, metin, _, makine = kos(["icecek", "espresso", "--ml", "45",
                                 "--evet", "--sor-ma", "--izle", "0"],
                                cevap=None, makine=makine)
    assert kod == 0, metin
    beklenen = ('POST /ro/activeProgram {"program": 8209, "options": '
                '[{"uid": 5121, "value": 60}, {"uid": 5122, "value": 45}]}')
    assert beklenen in metin
    assert _postlar(makine) == [("/ro/activeProgram", [
        {"program": ESPRESSO, "options": [{"uid": SERT, "value": 60},
                                          {"uid": ML, "value": 45}]}])]


def _kisitli(asil):
    def tarif():
        sonuc = asil()
        for oge in sonuc:
            if oge["uid"] == AROMA:
                oge["access"] = "READ"
            elif oge["uid"] == COKLU:
                oge["available"] = False
        return sonuc
    return tarif


def test_sor_ma_yalniz_evetle(kos):
    kod, metin, _, makine = kos(["ac", "--sor-ma"], cevap=None)
    assert kod == 2 and makine.tcp_sayisi == 0


def test_aralik_disi_baglanmadan(kos):
    kod, metin, _, makine = kos(["icecek", "espresso", "--ml", "30",
                                 "--evet"], cevap=None)
    assert kod == 2 and "Espresso için miktar 35–50" in metin
    assert makine.tcp_sayisi == 0


# --- --evet ---

def test_icecek_sorar_gonderir_izler(kos):
    kod, metin, sorular, makine = kos(
        ["icecek", "espresso", "--sertlik", "güçlü", "--ml", "40", "--evet",
         "--izle", "5"], acik=True, tam_takim=True)
    assert kod == 0, metin
    assert sorular == ["Gönderilsin mi? [e/H]: "]
    assert "Fincan çıkışın altında mı?" in metin
    assert "Makine: açık; hazır" in metin
    assert ('POST /ro/activeProgram {"program": 8209, "options": '
            '[{"uid": 5121, "value": 60}, {"uid": 5122, "value": 40}, '
            '{"uid": 5125, "value": false}, {"uid": 5136, "value": 20}]}'
            in metin)
    assert "Gönderildi: makine kabul etti." in metin
    assert "İlerleme: %50" in metin and "Bitti: makine hazır." in metin
    assert makine.icecekler == [(ESPRESSO, {SERT: 60, ML: 40, COKLU: False,
                                            AROMA: 20})]
    # sira: plan, fincan sorusu, gonderildi
    assert metin.index("Gönderilecek") < metin.index("Fincan") < \
        metin.index("Gönderildi")


def test_hayir_derse_gonderilmez(kos):
    kod, metin, _, makine = kos(["ac", "--evet"], cevap="h")
    assert kod == 0 and "Vazgeçildi" in metin
    assert _postlar(makine) == []


def test_sor_ma_ile_sormadan(kos):
    kod, metin, sorular, makine = kos(["ac", "--evet", "--sor-ma",
                                       "--izle", "5"], cevap=None)
    assert kod == 0, metin
    assert sorular == []
    assert "durular" in metin
    assert "Durum: çalışıyor" in metin and "Aşama: durulama" in metin
    assert "Bitti: makine hazır." in metin
    assert _postlar(makine) == [("/ro/values", [{"uid": 539, "value": 2}])]


def test_favori(kos):
    kod, metin, _, makine = kos(["favori", "1", "--evet", "--izle", "0"],
                                acik=True)
    assert kod == 0, metin
    assert "Favori 1: Americano" in metin
    assert makine.icecekler == [(AMERICANO, {SERT: 60, ML: 160,
                                             COKLU: False})]


def test_on_denetim_reddi_hicbir_sey_gitmez(kos):
    kod, metin, sorular, makine = kos(["icecek", "espresso", "--evet"])
    assert kod == 1
    assert ("Yapılamaz (hiçbir şey gönderilmedi): Makine bekleme modunda; "
            "önce aç.") in metin
    assert sorular == [] and _postlar(makine) == []


def test_once_yaz_secili_farkliysa_reddeder(kos):
    kod, metin, _, makine = kos(["icecek", "espresso", "--ml", "40",
                                 "--yontem", "once_yaz", "--evet"],
                                acik=True)
    assert kod == 1 and "seçili içecek farklı (Favori 1)" in metin
    assert _postlar(makine) == []


def test_makine_reddi_kodla(kos):
    kod, metin, _, makine = kos(["icecek", "kapuçino", "--evet"], acik=True,
                                hata_kodlari={"/ro/activeProgram": 538})
    assert kod == 1
    assert "Makine kabul etmedi: Uzaktan başlatma makinede kapalı. " \
        "(kod 538)" in metin


def test_durum_yalniz_okur(kos):
    kod, metin, sorular, makine = kos(["durum"], cevap=None,
                                      ek_degerler={4611: 1})
    assert kod == 0, metin
    assert "yalnız okuma" in metin
    assert "bekleme modu; bekleme modunda" in metin
    assert "uyarı: Su tankı boş" in metin
    assert "favori 1: Sabah — Americano" in metin
    assert _postlar(makine) == [] and sorular == []


def test_arac_servisten_ayri_kimlikle_tanitir(kos):
    """Makine ayni deviceID'li ikinci baglantiyi keser (gercek makine:
    "Duplicate connection to this deviceID detected"). Arac
    sunucudaki servisle ayni kimligi kullanirsa servis geri baglanirken araci
    yarida dusurur — arac ayri kimlik yollamali."""
    from ev.homeconnect_yerel import oturum as ot
    kod, metin, _, makine = kos(["durum"], cevap=None)
    assert kod == 0, metin
    cevaplar = [m for m in makine.mesajlar()
                if m.get("resource") == "/ei/initialValues"
                and m.get("action") == "RESPONSE"]
    assert cevaplar, makine.mesajlar()
    kimlik = cevaplar[0]["data"][0]
    assert kimlik["deviceID"] == ot.ARAC_CIHAZ_KIMLIGI
    assert kimlik["deviceName"] == ot.ARAC_CIHAZ_ADI
    assert ot.ARAC_CIHAZ_KIMLIGI != ot.CIHAZ_KIMLIGI


def test_baglanamazsa_1(zip_yolu):
    satirlar = []
    kod = kahve_dene.main(["durum", "--adres", "127.0.0.1", "--port", "1",
                           "--profil", str(zip_yolu)], yaz=satirlar.append,
                          oturum_ayarlari=dict(HIZLI), hazir_bekleme=1)
    assert kod == 1 and "Bağlanılamadı" in "\n".join(satirlar)


def test_profil_yoksa_2(tmp_path):
    satirlar = []
    kod = kahve_dene.main(["durum", "--adres", "127.0.0.1", "--profil",
                           str(tmp_path / "yok.zip")], yaz=satirlar.append)
    assert kod == 2 and "Profil okunamadı" in satirlar[0]
