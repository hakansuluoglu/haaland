"""dreame_giris araci — sahte bulut, gercek ag / hesap YOK. Her testte
cikti (ekrana yazilan her satir) sir icin taranir."""
import json
import os
import stat

import pytest

from ev import kayit
from ev.arac import dreame_giris as g
from ev.suruculer import dreame, dreamehome
from ev.tests import dreame_sahte as sahte
from ev.tests.dreame_sahte import (CIHAZ_NO, EPOSTA, ERISIM, KOD, MODEL,
                                   PAROLA, SIRLAR, YENILEME)


@pytest.fixture(autouse=True)
def yalitim(monkeypatch, tmp_path):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr(dreamehome, "_acici", patla)
    # Varsayilan yollar da gecici klasore: arac yanlislikla gercek
    # ev/gizli.json'a yazamasin.
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", tmp_path / "varsayilan.json")
    monkeypatch.setattr(kayit, "CIHAZ_DOSYA", tmp_path / "varsayilan-c.json")


class Ortam:
    def __init__(self, tmp_path, monkeypatch):
        self.bulut = sahte.SahteBulut()
        monkeypatch.setattr(dreamehome, "http_istek", self.bulut)
        self.gizli = tmp_path / "gizli.json"
        self.cihaz = tmp_path / "cihazlar.json"
        self.tani = tmp_path / "tani" / "dreame_cihazlar.json"
        self.sorun = tmp_path / "tani" / "dreame_tani.json"
        self.satirlar, self.sorular, self.gizli_sorular = [], [], []

    def calistir(self, cevaplar=(), parola=PAROLA, **ek):
        cevaplar = list(cevaplar)

        def sor(soru):
            self.sorular.append(soru)
            if not cevaplar:
                raise AssertionError("beklenmeyen soru: %s" % soru)
            return cevaplar.pop(0)

        def gizli_sor(soru):
            self.gizli_sorular.append(soru)
            return parola

        kod = g.calistir(gizli_dosya=self.gizli, cihaz_dosya=self.cihaz,
                         sor=sor, gizli_sor=gizli_sor,
                         yaz=self.satirlar.append, tani_dosya=self.tani, **ek)
        assert cevaplar == [], "sorulmayan cevap kaldi"
        self.sir_taramasi()
        return kod

    def cikti(self):
        return "\n".join(self.satirlar + self.sorular + self.gizli_sorular)

    def sir_taramasi(self):
        """Ekrana, sorulara ve tani dosyasina hicbir sir / cihaz numarasi
        girmemis olmali; belirtecler yalniz gizli.json'da."""
        metin = self.cikti()
        for dosya in (self.tani, self.sorun):
            if dosya.exists():
                metin += dosya.read_text()
        for sir in SIRLAR + sahte.KIMLIKLER:
            assert sir not in metin, sir

    def sorun_tanisi(self):
        return json.loads(self.sorun.read_text())

    def oturum(self):
        return json.loads(self.gizli.read_text()).get("dreame_oturum")


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    return Ortam(tmp_path, monkeypatch)


def _basilan_kayit(ortam):
    metin = ortam.cikti()
    bas = metin.index("{\n")
    son = metin.index("\n}", bas) + 2
    return json.loads(metin[bas:son])


# --- sifreyle giris ---

def test_sifreyle_giris_oturum_kaydi_ve_hazir_kayit(ortam):
    ortam.gizli.write_text(json.dumps({"hue_anahtar": "baska-sir"}))
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    # sifre yalniz gizli girdiyle, e-posta acik girdiyle soruldu
    assert len(ortam.gizli_sorular) == 1
    assert "e-posta" in ortam.sorular[0]
    # oturum: yalniz sunucunun verdikleri; e-posta ve sifre YOK
    oturum = ortam.oturum()
    assert set(oturum) == {"erisim", "yenileme", "bitis", "kullanici_no",
                           "bolge", "hesap_bolgesi", "ulke", "dil", "kiraci",
                           "an", "giris_ozeti"}
    assert oturum["erisim"] == ERISIM + "-1"
    assert oturum["yenileme"] == YENILEME + "-1"
    assert oturum["bolge"] == "eu"
    dosya = ortam.gizli.read_text()
    assert EPOSTA not in dosya and PAROLA not in dosya
    assert sahte.PAROLA_OZETI not in dosya
    assert json.loads(dosya)["hue_anahtar"] == "baska-sir"
    assert stat.S_IMODE(os.stat(ortam.gizli).st_mode) == 0o600
    # liste: ad / model / cevrimici
    cikti = ortam.cikti()
    assert "1. Toz — dreame.vacuum.r2253b — çevrimiçi" in cikti
    assert "bağlanabilir (L20 Ultra)" in cikti
    # hazir kayit: surucu onu kabul eder; oda varsayilani mutfak
    taslak = _basilan_kayit(ortam)
    assert taslak == {"supurge": {
        "ad": "Süpürge", "takma_adlar": [], "oda": "mutfak",
        "tur": "supurge", "surucu": "dreame", "baglanti": "dreamehome",
        "model": MODEL}}
    s = dreame.DreameSupurge(taslak["supurge"],
                             json.loads(ortam.gizli.read_text()))
    assert isinstance(s, dreame.DreamehomeSupurge)
    assert "./haaland yeniden ev" in cikti
    # tani dosyasi sirsiz
    assert json.loads(ortam.tani.read_text()) == [
        {"ad": "Toz", "model": MODEL, "cevrimici": True, "bolge": "eu",
         "tabloda": True}]
    # tek sifre denemesi
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_oda_sorulur_ve_duzlestirilir(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA, "Koridor Dolabı"]) == 0
    assert _basilan_kayit(ortam)["supurge"]["oda"] == "koridor"
    assert "[Enter = mutfak]" in ortam.sorular[-1]


def test_yanlis_sifre_yeniden_denenmez_ve_yol_gosterilir(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA], parola="yanlis-parola") == 1
    cikti = ortam.cikti()
    assert "kabul etmedi" in cikti and "user password not match" in cikti
    assert "kalan deneme hakkı: 4" in cikti
    assert "Şifremi unuttum" in cikti
    assert "ev.arac.dreame_giris --kod" in cikti        # kodla giris onerisi
    assert "Google / Apple" in cikti and "--bolge" in cikti
    assert "yanlis-parola" not in cikti
    assert len(ortam.bulut.gecen("oauth/token")) == 1   # TEK deneme
    assert not ortam.gizli.exists()
    tani = ortam.sorun_tanisi()
    assert tani["sonuc"] == "giris_reddedildi"
    assert tani["giris"] == {
        "sunucu": "eu", "yol": "sifre", "reddedildi": True, "http": 401,
        "tur": "yanlis_sifre", "kalan": 4, "soz": "user password not match"}


def test_eposta_bu_sunucuda_kayitli_degilse_bolge_onerilir(ortam):
    # Homey istemcisi: 400 invalid_user = e-posta bu bolge sunucusunda yok;
    # yanlis sifre degil. Arac TEK deneme yapar, siradaki sunucuyu soyler.
    ortam.bulut.bilinmeyen_bolgeler = {"eu"}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "`eu` sunucusunda tanımadı" in cikti
    assert "şifre hatası değil" in cikti
    assert "ev.arac.dreame_giris --bolge sg" in cikti
    assert "Şifremi unuttum" not in cikti
    assert len(ortam.bulut.gecen("oauth/token")) == 1
    assert ortam.sorun_tanisi()["giris"]["tur"] == "bilinmeyen_hesap"


def test_bilinmeyen_hesapta_denenmis_sunucu_yeniden_onerilmez(ortam):
    # eu'da giris oldu (liste bos, oturum sakli); sg e-postayi tanimiyor:
    # siradaki oneri us — eu yeniden onerilmez, eu oturumu da silinmez.
    _oturum_yaz(ortam)
    ortam.bulut.bilinmeyen_bolgeler = {"sg"}
    assert ortam.calistir(cevaplar=[EPOSTA], bolge="sg") == 1
    assert "ev.arac.dreame_giris --bolge us" in ortam.cikti()
    assert ortam.oturum()["bolge"] == "eu"


def test_hesap_kilitliyse_bekle_denir(ortam):
    ortam.bulut.kalan_deneme = 0
    assert ortam.calistir(cevaplar=[EPOSTA], parola="yanlis-parola") == 1
    cikti = ortam.cikti()
    assert "kilitlemiş" in cikti and "yarım saat bekle" in cikti
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_bos_eposta_ya_da_sifre(ortam):
    assert ortam.calistir(cevaplar=[""]) == 1
    assert ortam.calistir(cevaplar=[EPOSTA], parola="") == 1
    assert ortam.bulut.istekler == []


def test_internet_yok(ortam):
    ortam.bulut.ag_yok = True
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    assert "ulaşamadım" in ortam.cikti()
    assert "İnternet bağlantını" in ortam.cikti()


def test_sertifika_dogrulanamazsa_baglanmaz(ortam, monkeypatch):
    def sertifika(*a, **k):
        raise dreamehome.Ulasilamadi(
            "Dreame sunucusunun sertifikası doğrulanamadı; güvenlik için "
            "bağlanmadım")
    monkeypatch.setattr(dreamehome, "http_istek", sertifika)
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    assert "sertifikası doğrulanamadı" in ortam.cikti()


@pytest.mark.parametrize("durum,parca", [(429, "çok sık"),
                                         (500, "HTTP 500")])
def test_sunucu_reddi(ortam, durum, parca):
    ortam.bulut.giris_durumu = durum
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    assert parca in ortam.cikti() and "yardımcına göster" in ortam.cikti()
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_bolge_secenegi_ve_yanittaki_bolge(ortam):
    # --bolge sg ile girilir: liste once sg'ye sorulur (bos), sonra
    # sunucunun bildirdigi eu'ya; cihazlarin bulundugu sunucu kaydedilir.
    assert ortam.calistir(cevaplar=[EPOSTA, ""], bolge="sg") == 0
    assert ortam.bulut.istekler[0]["bolge"] == "sg"
    assert [i["bolge"] for i in ortam.bulut.gecen("listV2")] == ["sg", "eu"]
    assert ortam.oturum()["bolge"] == "eu"
    assert ortam.oturum()["hesap_bolgesi"] == "eu"


def test_bildirilen_bolge_listeyi_vermezse_giris_sunucusu_kullanilir(ortam):
    # Sunucu "sg" bildiriyor ama sg belirteci tanimiyor (401); cihazlar
    # giris yapilan eu'da. Liste once eu'ya sorulur: sifre yeniden sorulmaz.
    ortam.bulut.yanit_bolgesi = "sg"
    ortam.bulut.yetkisiz_bolgeler = {"sg"}
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert [i["bolge"] for i in ortam.bulut.gecen("listV2")] == ["eu"]
    assert ortam.oturum()["bolge"] == "eu"
    assert ortam.oturum()["hesap_bolgesi"] == "sg"
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_giris_sunucusu_hata_verirse_diger_sunuculara_bakilir(ortam):
    # Giris eu'da oldu ama eu cihaz listesinde hata veriyor; cihazlar sg'de.
    ortam.bulut.kayitlar = {"sg": [dict(sahte.SUPURGE)]}
    ortam.bulut.liste_hatali_bolgeler = {"eu"}
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert ortam.oturum()["bolge"] == "sg"
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_hicbir_sunucu_liste_vermezse_neden_gosterilir_oturum_kalir(ortam):
    ortam.bulut.liste_hatali_bolgeler = set(dreamehome.BOLGELER)
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "HTTP 500" in cikti and "yardımcına göster" in cikti
    assert ortam.oturum()["bolge"] == "eu"      # yeniden giris gerekmesin
    # ikinci calistirma sifre sormaz
    ortam.bulut.liste_hatali_bolgeler = set()
    assert ortam.calistir(cevaplar=[""]) == 0
    assert len(ortam.gizli_sorular) == 1


def test_bulunan_sunucu_yenilemeden_sonra_da_kalir(ortam):
    # Cihazlar sg'de bulundu; sonraki calistirmada belirtec yenilenir ve
    # sunucu yine "eu" bildirir: istekler sg'de kalir, tarama yinelenmez.
    ortam.bulut.kayitlar = {"sg": [dict(sahte.SUPURGE)]}
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert ortam.oturum()["bolge"] == "sg"
    oturum = ortam.oturum()
    oturum["bitis"] = 0                         # suresi doldu
    ortam.gizli.write_text(json.dumps({"dreame_oturum": oturum}))
    onceki = len(ortam.bulut.istekler)
    assert ortam.calistir(cevaplar=[""]) == 0
    yeni = ortam.bulut.istekler[onceki:]
    assert [(i["yol"].rsplit("/", 1)[1], i["bolge"]) for i in yeni] == [
        ("token", "sg"), ("listV2", "sg")]
    assert ortam.oturum()["bolge"] == "sg"
    assert ortam.oturum()["erisim"] == ERISIM + "-2"


def test_liste_bossa_diger_bolgelere_ayni_oturumla_sorulur(ortam):
    ortam.bulut.kayitlar = {"sg": [dict(sahte.SUPURGE)]}
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert len(ortam.bulut.gecen("oauth/token")) == 1   # sifre bir kez gitti
    bolgeler = [i["bolge"] for i in ortam.bulut.gecen("listV2")]
    assert bolgeler[0] == "eu" and bolgeler[-1] == "sg"
    assert ortam.oturum()["bolge"] == "sg"              # bolge kaydedildi
    assert "`sg` bölge sunucusunda bulundu" in ortam.cikti()


def test_hesapta_cihaz_yok_butun_sunucular_bos(ortam):
    # Butun sunucular eu girisini kabul edip bos donuyor. Bu, baska
    # sunucuda cihaz olmadigini KANITLAMAZ (Homey istemcisi her sunucuya
    # ayri giris yapar): yine tek bir sonraki adim soylenir.
    ortam.bulut.kayitlar = {}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "süpürge görünmedi" in cikti
    for bolge in dreamehome.BOLGELER:
        assert "  %s: giriş kabul edildi, cihaz yok" % bolge in cikti
    assert "doğru cevap verdiği kesin değil" in cikti
    assert "ev.arac.dreame_giris --bolge sg" in cikti
    assert "bütün bölge sunucularına bakıldı" not in cikti
    assert str(ortam.sorun) in cikti
    # Oturum SAKLANIR: sonraki bakis sifre istemez (cihaz sonradan
    # paylasilmis / eklenmis olabilir).
    assert ortam.oturum()["erisim"] == ERISIM + "-1"
    ortam.bulut.kayitlar = {"eu": [dict(sahte.SUPURGE)]}
    assert ortam.calistir(cevaplar=[""]) == 0
    assert len(ortam.gizli_sorular) == 1
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_gercek_giristeki_durum_eu_bos_digerleri_tanimiyor(ortam):
    """Gercek giris: `eu` girisi kabul etti, listesi bos; oteki
    sunucularin cevabi yutulmustu ("butun sunuculara bakildi"). Simdi her
    sunucunun cevabi ayri yazilir ve tek bir sonraki adim soylenir."""
    ortam.bulut.kayitlar = {"sg": [dict(sahte.SUPURGE)]}
    ortam.bulut.yetkisiz_bolgeler = set(dreamehome.BOLGELER) - {"eu"}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "  eu: giriş kabul edildi, cihaz yok" in cikti
    assert "  sg: bu girişi tanımadı (HTTP 401" in cikti
    assert "hesap sunucular arasında ortak, cihazlar değil" in cikti
    assert "ev.arac.dreame_giris --bolge sg" in cikti
    assert "TEK sunucu dene" in cikti
    assert len(ortam.bulut.gecen("oauth/token")) == 1   # sifre BIR kez gitti
    tani = ortam.sorun_tanisi()
    assert tani["sonuc"] == "cihaz_yok"
    assert tani["giris"]["sunucu"] == "eu" and tani["giris"]["region"] == "eu"
    assert tani["giris"]["domain"] == "eu.iot.dreame.tech"
    assert tani["giris"]["kiraci_varsayilan"] is True
    assert tani["oturum"] == {"sunucu": "eu", "hesap_bolgesi": "eu",
                              "ulke": "TR", "dil": "tr", "kiraci_var": True,
                              "kiraci_varsayilan": True}
    ozet = [(d["bolge"], d["bicim"], d["sonuc"], d["http"], d["rlc"])
            for d in tani["denemeler"]]
    assert ozet[0] == ("eu", "olagan", "bos", 200, "eu|tr|TR")
    assert ozet[1] == ("sg", "olagan", "belirtec_reddedildi", 401,
                       "sg|tr|TR")
    # son deneme: giris sunucusuna Homey istemcisinin bicimiyle
    assert ozet[-1] == ("eu", "homey", "bos", 200, None)
    assert len(ozet) == len(dreamehome.BOLGELER) + 1
    # ONERILEN ADIM: --bolge sg; kayitli eu oturumu orada ise yaramaz,
    # arac sg'ye yeniden giris yapar (tek giris) ve cihazi bulur.
    ortam.bulut.yetkisiz_bolgeler = set()
    assert ortam.calistir(cevaplar=[EPOSTA, ""], bolge="sg") == 0
    assert "`sg` sunucusu için yeniden giriş gerekiyor" in ortam.cikti()
    assert ortam.bulut.gecen("oauth/token")[-1]["bolge"] == "sg"
    assert len(ortam.bulut.gecen("oauth/token")) == 2
    assert ortam.oturum()["bolge"] == "sg"
    assert ortam.oturum()["giris_ozeti"]["sunucu"] == "sg"
    assert ortam.sorun_tanisi()["sonuc"] == "cihaz_bulundu"


def test_her_bos_sonuc_tek_bir_sonraki_sunucuyu_soyler(ortam):
    # Giris gecmisi tani dosyasinda tasinir: denenmis sunucu yeniden
    # onerilmez; hepsi denenince durulur.
    ortam.bulut.kayitlar = {}
    sira = []
    bolge = None
    for _ in dreamehome.BOLGELER:
        ortam.satirlar.clear()
        # oteki sunucular bu sunucunun girisini HTTP 500 ile geri cevirir
        # (401 degil: reddin bicimi bilinmiyor, oneri ona bagli olmamali)
        ortam.bulut.liste_hatali_bolgeler = set(dreamehome.BOLGELER) - {
            bolge or "eu"}
        assert ortam.calistir(cevaplar=[EPOSTA], bolge=bolge) == 1
        cikti = ortam.cikti()
        oneri = [s.split("--bolge ")[1] for s in ortam.satirlar
                 if s.startswith("  ") and "--bolge " in s]
        if not oneri:
            break
        assert len(oneri) == 1                  # TEK sonraki adim
        assert "birkaç dakika sonra" not in cikti.lower()
        bolge = oneri[0]
        sira.append(bolge)
    assert sira == ["sg", "us", "ru", "kr", "cn", "by"]
    assert "Bütün sunuculara ayrı ayrı giriş denendi" in ortam.cikti()
    assert [g["sunucu"] for g in ortam.sorun_tanisi()["girisler"]] == [
        "eu"] + sira
    assert {g["sonuc"] for g in ortam.sorun_tanisi()["girisler"]} == {"kabul"}
    assert len(ortam.bulut.gecen("oauth/token")) == 7   # calistirma basina 1


def test_bolge_ile_baslanirsa_varsayilan_sunucu_yeniden_onerilmez(ortam):
    # Ilk calistirma dogrudan --bolge sg: sg bos, eu sg girisini tanimiyor.
    # Oneri eu DEGIL (arac secenek verilmezse once onu dener: denenmis
    # sayilir), us.
    ortam.bulut.kayitlar = {}
    ortam.bulut.yetkisiz_bolgeler = set(dreamehome.BOLGELER) - {"sg"}
    assert ortam.calistir(cevaplar=[EPOSTA], bolge="sg") == 1
    cikti = ortam.cikti()
    assert "Şu sunucular `sg` girişini tanımadı: eu, us" in cikti
    assert "ev.arac.dreame_giris --bolge us" in cikti
    assert "--bolge eu" not in cikti


def test_giris_sunucusu_hata_verirse_sonra_dene_denir(ortam):
    ortam.bulut.kayitlar = {}
    ortam.bulut.liste_hatali_bolgeler = {"eu"}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "`eu` sunucusu şu an hata verdi" in cikti
    assert "--bolge" not in cikti
    assert ortam.oturum() is not None


def test_bozuk_tani_dosyasi_gecmisi_yok_sayilir(ortam):
    ortam.sorun.parent.mkdir(parents=True)
    ortam.sorun.write_text('{"girisler": [{"sunucu": "mars"}, 7, '
                           '{"sunucu": "sg", "sonuc": "kabul"}]}')
    assert g.onceki_girisler(ortam.sorun) == [
        {"sunucu": "sg", "yol": "", "sonuc": "kabul", "an": ""}]
    ortam.sorun.write_text("bozuk")
    assert g.onceki_girisler(ortam.sorun) == []
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0


def test_bolge_secenegi_kayitli_oturumun_sunucusuysa_giris_yinelenmez(ortam):
    _oturum_yaz(ortam)
    assert ortam.calistir(cevaplar=[""], bolge="eu") == 0
    assert ortam.bulut.gecen("oauth/token") == []


def test_liste_yalniz_eski_istek_bicimiyle_doluysa_kayit_onerilmez(ortam):
    ortam.bulut.yalniz_homey_bicimi = {"eu"}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "yalnız eski istek biçimiyle doldu" in cikti
    assert "Toz — dreame.vacuum.r2253b" in cikti
    assert '"supurge"' not in cikti
    assert ortam.sorun_tanisi()["yalniz_eski_bicim"] is True


def test_tani_dosyasi_kayitli_oturumla_da_ilk_girisi_tasir(ortam):
    ortam.bulut.kayitlar = {}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    ilk = ortam.sorun_tanisi()["giris"]
    assert ilk["kayitli_oturumla"] is False and ilk["yol"] == "sifre"
    assert ortam.calistir() == 1                # sifre sorulmaz
    sonraki = ortam.sorun_tanisi()["giris"]
    assert sonraki == dict(ilk, kayitli_oturumla=True)
    assert len(ortam.bulut.gecen("oauth/token")) == 1


def test_tani_dosyasinda_sir_ve_kimlik_yok(ortam):
    # Son savunma: sunucu sozu kimlik tasirsa da dosyaya girmez.
    g.sorun_tanisi_yaz({"hata": "x %s y %s z %s" % (
        ERISIM, EPOSTA, sahte.KULLANICI_NO)}, ortam.sorun,
        [ERISIM, EPOSTA, sahte.KULLANICI_NO, None, "kisa"])
    assert ortam.sorun_tanisi() == {"hata": "x *** y *** z ***"}


def test_basilan_kayit_servis_yolundan_kurulur(ortam):
    # Servisin yolu: kayit.yukle (zorunlu alanlar) -> surucu.olustur
    from ev import surucu
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    ortam.cihaz.write_text(json.dumps(_basilan_kayit(ortam)))
    cihazlar, gizli = kayit.yukle(ortam.cihaz, ortam.gizli)
    nesneler = surucu.olustur(cihazlar, gizli)
    kayit.GIZLI_DOSYA.write_text(ortam.gizli.read_text())
    assert isinstance(nesneler["supurge"], dreame.DreamehomeSupurge)
    assert nesneler["supurge"].durum() == {
        "acik": False, "durum": "şarj oluyor", "pil": 87, "hata": None}
    assert nesneler["supurge"].eylem("sarja_gonder") is None
    assert ortam.bulut.komutlar()[-1]["params"]["aiid"] == 1


def test_tabloda_olmayan_dreame_supurge(ortam):
    ortam.bulut.kayitlar["eu"][0]["model"] = "dreame.vacuum.r9309a"
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    cikti = ortam.cikti()
    assert "dreame.vacuum.r9309a" in cikti      # model adi gosterilir
    assert "sürücü tablosunda yok" in cikti and "dreame.py" in cikti
    assert "şifre yeniden sorulmaz" in cikti
    assert '"surucu"' not in cikti              # kayit onerilmez
    assert ortam.oturum()["erisim"]             # oturum kayitli
    assert json.loads(ortam.tani.read_text())[0] == {
        "ad": "Toz", "model": "dreame.vacuum.r9309a", "cevrimici": True,
        "bolge": "eu", "tabloda": False}


def test_supurge_olmayan_cihaz_ve_cevrimdisi(ortam):
    ortam.bulut.kayitlar["eu"][0]["online"] = False
    ortam.bulut.kayitlar["eu"].append(
        {"did": "77", "model": "dreame.humidifier.p2012",
         "deviceInfo": {"displayName": "Nemlendirici"}})
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    cikti = ortam.cikti()
    assert "1. Toz — dreame.vacuum.r2253b — çevrimdışı" in cikti
    assert "2. Nemlendirici — dreame.humidifier.p2012 — çevrimiçi mi " \
           "bilinmiyor  (robot süpürge değil)" in cikti
    assert list(_basilan_kayit(ortam)) == ["supurge"]


def test_ayni_modelden_iki_supurge_cihaz_adiyla_ayrilir(ortam):
    ortam.bulut.kayitlar["eu"].append(dict(sahte.SUPURGE, did="555",
                                           customName="Üst kat"))
    assert ortam.calistir(cevaplar=[EPOSTA, "", "yatak"]) == 0
    taslak = _basilan_kayit(ortam)
    assert set(taslak) == {"supurge", "supurge_2"}
    assert taslak["supurge"]["cihaz_adi"] == "Toz"
    assert taslak["supurge_2"]["cihaz_adi"] == "Üst kat"
    assert taslak["supurge_2"]["oda"] == "yatak"
    assert "555" not in ortam.cikti()


def test_kimlik_cakismasi_ve_zaten_kayitli(ortam):
    ortam.cihaz.write_text(json.dumps({"supurge": {"surucu": "wiz"}}))
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert list(_basilan_kayit(ortam)) == ["supurge_2"]


def test_zaten_kayitli_supurge_yeniden_onerilmez(ortam):
    ortam.cihaz.write_text(json.dumps({"robot": {
        "surucu": "dreame", "baglanti": "dreamehome", "model": MODEL,
        "oda": "mutfak"}}))
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    cikti = ortam.cikti()
    assert "zaten kayıtlı (robot)" in cikti and '"surucu"' not in cikti


def test_yerel_dreame_kaydi_bulut_kaydiyla_degistirilir(ortam):
    ortam.cihaz.write_text(json.dumps({"supurge": {
        "ad": "Toz", "takma_adlar": ["robot"], "surucu": "dreame",
        "adres": "192.0.2.9", "token_adi": "miio_token_supurge"}}))
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    taslak = _basilan_kayit(ortam)
    assert taslak["supurge"]["baglanti"] == "dreamehome"
    assert taslak["supurge"]["ad"] == "Toz"
    assert taslak["supurge"]["takma_adlar"] == ["robot"]
    assert "adres" not in taslak["supurge"]
    assert "değiştir" in ortam.cikti()


# --- kayitli oturum ---

def _oturum_yaz(ortam, bitis_sn=7200, **ek):
    import time
    ortam.gizli.write_text(json.dumps({"dreame_oturum": dict({
        "erisim": ERISIM, "yenileme": YENILEME,
        "bitis": int(time.time() + bitis_sn), "kullanici_no": "U1",
        "bolge": "eu", "ulke": "TR", "dil": "tr", "kiraci": "000000",
        "an": 1}, **ek)}))


def test_kayitli_oturumla_sifre_sorulmaz(ortam):
    _oturum_yaz(ortam)
    assert ortam.calistir(cevaplar=[""]) == 0       # yalniz oda sorusu
    assert ortam.gizli_sorular == []
    assert ortam.bulut.gecen("oauth/token") == []
    assert "şifre sormadan" in ortam.cikti()
    assert _basilan_kayit(ortam)["supurge"]["model"] == MODEL


@pytest.mark.parametrize("yer_tutucu", [
    "Dreamehome oturumu (robot supurge); elle yazma", None, 7, [],
    {"erisim": "yarim"}])
def test_gizli_ornekteki_yer_tutucu_oturum_sayilmaz(ortam, yer_tutucu):
    # gizli.ornek.json'daki aciklama metni kopyalanmis olabilir: oturum
    # yok sayilir, olagan giris yapilir, uzerine gercek oturum yazilir.
    ortam.gizli.write_text(json.dumps({"dreame_oturum": yer_tutucu}))
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert "şifre sormadan" not in ortam.cikti()
    assert len(ortam.gizli_sorular) == 1
    assert ortam.oturum()["erisim"] == ERISIM + "-1"


def test_sifreyle_giriste_ulke_secenegi_basliga_girer(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA, ""], ulke="DE") == 0
    giris, = ortam.bulut.gecen("oauth/token")
    assert giris["basliklar"]["Dreame-Rlc"] == \
        dreamehome.rlc_basligi("eu", "en", "DE")


def test_kayitli_oturumun_suresi_dolduysa_yenilenir(ortam):
    _oturum_yaz(ortam, bitis_sn=-100)
    assert ortam.calistir(cevaplar=[""]) == 0
    assert ortam.gizli_sorular == []
    istek, = ortam.bulut.gecen("oauth/token")
    assert istek["form"]["grant_type"] == "refresh_token"
    assert ortam.oturum()["erisim"] == ERISIM + "-1"


def test_kayitli_oturum_gecmiyorsa_yeniden_giris(ortam):
    _oturum_yaz(ortam, bitis_sn=-100, yenileme="OLMUS-belirtec-0123456789")
    assert ortam.calistir(cevaplar=[EPOSTA, ""]) == 0
    assert "artık geçmiyor" in ortam.cikti()
    assert len(ortam.gizli_sorular) == 1
    assert "OLMUS-belirtec-0123456789" not in ortam.cikti()
    assert ortam.oturum()["yenileme"].startswith(YENILEME)


def test_kayitli_oturumda_ag_yoksa_oturum_silinmez(ortam):
    _oturum_yaz(ortam, bitis_sn=-100)
    ortam.bulut.ag_yok = True
    assert ortam.calistir() == 1
    assert ortam.oturum()["yenileme"] == YENILEME
    assert ortam.gizli_sorular == []


# --- kodla giris ---

def test_kodla_giris(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA, " 482 913 ", ""], kod=True) == 0
    assert ortam.gizli_sorular == []                # sifre hic sorulmadi
    cikti = ortam.cikti()
    assert "(kalan kod hakkı: 3)" in cikti
    kod_istegi, = ortam.bulut.gecen("oauth/email")
    assert kod_istegi["json"]["email"] == EPOSTA
    giris, = ortam.bulut.gecen("oauth/token")
    assert giris["sorgu"]["grant_type"] == "email"
    assert giris["sorgu"]["country"] == "TR"
    assert giris["basliklar"]["Sms-Code"] == KOD
    assert ortam.oturum()["erisim"] == ERISIM + "-1"
    assert KOD not in ortam.gizli.read_text()       # kod dosyaya yazilmaz
    assert _basilan_kayit(ortam)["supurge"]["model"] == MODEL


def test_yanlis_kod_yeniden_yazilir_yeni_kod_istenmez(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA, "111111", KOD, ""],
                          kod=True) == 0
    assert len(ortam.bulut.gecen("oauth/email")) == 1   # tek kod istegi
    assert len(ortam.bulut.gecen("oauth/token")) == 2
    assert "111111" not in ortam.cikti()


def test_uc_yanlis_kod_sifreli_yol_onerilir(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA, "111111", "222222", "333333"],
                          kod=True) == 1
    cikti = ortam.cikti()
    assert "doğrulama kodunu kabul etmedi" in cikti
    assert "Şifremi unuttum" in cikti
    assert len(ortam.bulut.gecen("oauth/email")) == 1
    for kod in ("111111", "222222", "333333"):
        assert kod not in cikti
    assert not ortam.gizli.exists()


def test_kod_bos_birakilirsa_cikilir(ortam):
    assert ortam.calistir(cevaplar=[EPOSTA, ""], kod=True) == 1
    assert ortam.bulut.gecen("oauth/token") == []


def test_kod_gonderilemezse(ortam):
    ortam.bulut.kod_govdesi = {"code": 10007, "success": False,
                               "msg": "send too frequently"}
    assert ortam.calistir(cevaplar=[EPOSTA], kod=True) == 1
    assert "send too frequently" in ortam.cikti()


def test_kodla_giris_sonrasi_cihaz_yoksa_ayri_kimlik_uyarisi(ortam):
    ortam.bulut.kayitlar = {}
    assert ortam.calistir(cevaplar=[EPOSTA, KOD], kod=True) == 1
    cikti = ortam.cikti()
    assert "ayrı bir kimliğine düşer" in cikti
    assert "ev.arac.dreame_giris --yeniden" in cikti
    assert "--bolge" not in cikti
    assert ortam.oturum()["giris_ozeti"]["yol"] == "kod"    # oturum kalir
    # Tuzak: oturum kaldigi icin duz komut yine kod kimligini kullanir ve
    # ayni oneriyi yineler; --yeniden sifreyle girip cihazi bulur.
    ortam.satirlar.clear()
    assert ortam.calistir() == 1
    assert "ev.arac.dreame_giris --yeniden" in ortam.cikti()
    ortam.bulut.kayitlar = {"eu": [dict(sahte.SUPURGE)]}
    assert ortam.calistir(cevaplar=[EPOSTA, ""], yeniden=True) == 0
    assert len(ortam.gizli_sorular) == 1
    assert ortam.oturum()["giris_ozeti"]["yol"] == "sifre"


def test_yeniden_secenegi_kayitli_oturumu_yok_sayar(ortam):
    _oturum_yaz(ortam)
    assert ortam.calistir(cevaplar=[EPOSTA, ""], yeniden=True) == 0
    assert len(ortam.gizli_sorular) == 1
    assert "şifre sormadan" not in ortam.cikti()
    assert ortam.oturum()["erisim"] == ERISIM + "-1"


# --- dosya sorunlari, ucbirim ---

def test_bozuk_gizli_dosyasi_giristen_once_yakalanir(ortam):
    ortam.gizli.write_text("{bozuk")
    assert ortam.calistir() == 1
    assert "bozuk görünüyor" in ortam.cikti()
    assert ortam.bulut.istekler == []


def test_oturum_yazilamazsa_soylenir(ortam, monkeypatch):
    def yazamaz(*a, **k):
        raise PermissionError("yazilamadi " + ERISIM + "-1")
    monkeypatch.setattr(g.hue_esle, "gizli_yaz", yazamaz)
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    assert "yazamadım" in ortam.cikti()     # sir_taramasi belirteci arar


def test_beklenmeyen_hata_maskelenir(ortam, monkeypatch):
    def patla(oturum, bolge=None, bicim="olagan"):
        raise RuntimeError("ic hata: " + oturum["erisim"])
    monkeypatch.setattr(dreamehome, "liste_dene", patla)
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    assert "Beklenmeyen bir hata" in ortam.cikti() and "***" in ortam.cikti()


def test_yarida_kesilirse(ortam):
    def kes(soru):
        raise KeyboardInterrupt
    assert g.calistir(gizli_dosya=ortam.gizli, cihaz_dosya=ortam.cihaz,
                      sor=kes, yaz=ortam.satirlar.append) == 1
    assert "Yarıda kesildi" in ortam.cikti()


def test_ucbirim_yoksa_calismaz(monkeypatch, capsys):
    class Boru:
        def isatty(self):
            return False
    monkeypatch.setattr(g.sys, "stdin", Boru())
    monkeypatch.setattr(g, "calistir",
                        lambda **k: pytest.fail("calistirildi"))
    assert g.main([]) == 2
    assert "kendi terminal" in capsys.readouterr().out


def test_sifre_komut_satirindan_verilemez():
    with pytest.raises(SystemExit):
        g.main(["--sifre", "x"])
    with pytest.raises(SystemExit):
        g.main(["--bolge", "tr"])


def test_main_secenekleri_calistira_gecer(monkeypatch):
    class Ucbirim:
        def isatty(self):
            return True
    gelen = {}
    monkeypatch.setattr(g.sys, "stdin", Ucbirim())
    monkeypatch.setattr(g, "calistir", lambda **k: gelen.update(k) or 0)
    assert g.main(["--kod", "--bolge", "sg", "--ulke", "de",
                   "--yeniden"]) == 0
    assert gelen["kod"] is True and gelen["bolge"] == "sg"
    assert gelen["yeniden"] is True
    assert gelen["ulke"] == "DE"
    assert gelen["tani_dosya"].name == "dreame_cihazlar.json"


def test_ulasilamayan_yan_bolge_aramayi_durdurmaz(ortam, monkeypatch):
    """Gercek ilk giriste gorulen: `by` adi ev modeminde modemin kendisine
    cozuldu (ConnectionRefused) ve butun arama "internet yok" diye bitti.
    Oturumun kendi sunucusu cevap verdiyse baska bir bolgeye ulasilamamasi
    internet yok demek degildir; o bolge atlanir."""
    def sarili(yontem, url, *a, **k):
        if "//by." in url:
            raise dreamehome.Ulasilamadi("Dreame sunucusuna ulaşılamadı")
        return ortam.bulut(yontem, url, *a, **k)
    monkeypatch.setattr(dreamehome, "http_istek", sarili)
    ortam.bulut.kayitlar = {}
    assert ortam.calistir(cevaplar=[EPOSTA]) == 1
    assert "süpürge görünmedi" in ortam.cikti()
    assert "  by: ulaşılamadı" in ortam.cikti()
    assert "ulaşamadım" not in ortam.cikti()
