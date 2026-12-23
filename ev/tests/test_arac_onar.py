"""`python -m ev.arac.onar` — yalniz sahtelerle: sahte ag, sahte marka,
sahte surucu, sahte kalici kayit. main() gercek aga, gercek kayda, gercek
dosyaya hic dokunmadan kosturulur."""
import pytest

from ev import ag as ag_, evagi, onarim
from ev.arac import onar
from ev.tests.test_onarim import (Dunya, SahteKalici, SahteStrateji,
                                  SahteSurucu)

ESKI, YENI = "192.168.1.7", "192.168.1.23"
PARMAK = "ab" * 32
GECIT, GECIT_MAC = "192.168.1.1", "aabbccddee01"


@pytest.fixture(autouse=True)
def gercek_ag_yasak(monkeypatch):
    """Emniyet: bu dosyadaki hicbir test gercek `route` / `arp` calistiramaz,
    gercek paket gonderemez — bir dikis sahtelenmeden kalirsa test patlar."""
    def yasak(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")

    for ad in ("varsayilan_gecit", "komsu_tablosu", "durt", "supur",
               "kapi_acik", "yerel_adres", "_calistir"):
        monkeypatch.setattr(ag_, ad, yasak)


kurulanlar = []     # son _ortam()'in surucusu kurulmak istenen cihazlar


def _ortam(dunya, cihazlar, kurulamayan=None, benim="192.168.1.50",
           evde=True):
    """main()'e verilecek dikisler + yazilan satirlar + kalici kayit.
    evde=True: ev agi taninmis ve su an evdeyiz (ag gecidi tutuyor)."""
    del kurulanlar[:]
    ag = dunya.ag(benim)
    ev_agi = evagi.EvAgi(ag, saat=lambda: 0.0)
    if evde:
        if GECIT not in dunya.cihazlar:
            dunya.koy(GECIT, tur="modem", mac=GECIT_MAC)
        dunya.gecit = GECIT
        if benim:
            assert ev_agi.ogren() == (True, "ev ağı tanındı")
    satirlar, kalici, kuruldu = [], SahteKalici(), []
    for c in cihazlar.values():
        c.setdefault("surucu", "sahte")

    def kur(cihazlar_, gizli):
        kurulanlar.extend(cihazlar_)
        suruculer = {k: SahteSurucu(c, dunya) for k, c in cihazlar_.items()
                     if k not in (kurulamayan or {})}
        return suruculer, dict(kurulamayan or {})

    def kalici_olustur():
        kuruldu.append(1)
        return kalici

    secenekler = dict(
        yaz=satirlar.append, yukle=lambda: (cihazlar, {"token": "SIR"}),
        kur=kur, ag=ag, ev_agi=ev_agi,
        stratejiler={"sahte": SahteStrateji(dunya)},
        kalici_olustur=kalici_olustur)
    return secenekler, satirlar, kalici, kuruldu


def _blok(satirlar, kimlik):
    """Bir cihazin rapor satirlari (baslik dahil, bos satira kadar)."""
    bas = next(i for i, s in enumerate(satirlar)
               if s.startswith(kimlik + " — "))
    son = satirlar.index("", bas)
    return satirlar[bas:son]


def test_kuru_kosu_her_sey_yerinde():
    dunya = Dunya()
    dunya.koy(ESKI, kimlik="aaa")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"}}
    secenekler, satirlar, kalici, kuruldu = _ortam(dunya, cihazlar)
    assert onar.main([], **secenekler) == 0
    assert satirlar[0] == ("Bu bilgisayar: 192.168.1.50 — arama "
                           "192.168.1.0/24 ile sınırlı")
    assert satirlar[1:4] == [
        "Ev ağı: EVDE — ev ağında",
        "        (ağ geçidi 192.168.1.1, MAC adresi tanınan MAC)",
        "Kip: KURU — hiçbir şey değişmez (yazmak için --uygula)"]
    assert _blok(satirlar, "sol") == [
        "sol — TV solu (sahte, 192.168.1.7)",
        "  kimlik    : sahte kimlik aaa",
        "  cevap     : evet",
        "  sonuç     : tamam — cevap veriyor, kimliği doğrulandı",
        "  değişiklik: yok"]
    assert "1 cihaz: 1 yerinde" in satirlar
    assert kuruldu == [] and kalici.yazilan == []     # kuru: kalici yok


def test_kuru_kosu_yeni_adresi_soyler_ama_yazmaz():
    dunya = Dunya()
    dunya.koy(YENI, kimlik="aaa")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"}}
    secenekler, satirlar, kalici, kuruldu = _ortam(dunya, cihazlar)
    assert onar.main([], **secenekler) == 0
    blok = _blok(satirlar, "sol")
    assert blok[0] == "sol — TV solu (sahte, 192.168.1.7)"
    assert blok[2] == ("  cevap     : kayıtlı adreste HAYIR — yeni adreste "
                       "evet")
    assert blok[3] == ("  sonuç     : BULUNDU — yeni adreste bulundu "
                       "(uygulanmadı)")
    assert blok[4] == ("  değişiklik: adres 192.168.1.7 → 192.168.1.23 "
                       "(yazılmadı; --uygula ile yazılır)")
    assert "1 cihaz: 1 yeni adreste bulundu" in satirlar
    assert "Yazmak için aynı komutu --uygula ile koş." in satirlar
    assert cihazlar["sol"]["adres"] == ESKI
    assert kuruldu == [] and kalici.yazilan == []


def test_uygula_adresi_yazar():
    dunya = Dunya()
    dunya.koy(YENI, kimlik="aaa")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"}}
    secenekler, satirlar, kalici, kuruldu = _ortam(dunya, cihazlar)
    assert onar.main(["--uygula"], **secenekler) == 0
    assert satirlar[3].startswith("Kip: UYGULA")
    blok = _blok(satirlar, "sol")
    # baslikta kayitli (eski) adres durur; kayit yenisine cevrildi
    assert blok[0] == "sol — TV solu (sahte, 192.168.1.7)"
    assert cihazlar["sol"]["adres"] == YENI
    assert blok[3].startswith("  sonuç     : ONARILDI — ")
    assert blok[4] == ("  değişiklik: adres 192.168.1.7 → 192.168.1.23 "
                       "(ev/ogrenilen.json'a yazıldı)")
    assert kalici.yazilan == [("adres", "sol", YENI)]
    assert "1 cihaz: 1 onarıldı" in satirlar
    assert any("ev/ogrenilen.json'dan okur" in s for s in satirlar)


def test_uygula_yazilamazsa_soyler(capsys):
    dunya = Dunya()
    dunya.koy(YENI, kimlik="aaa")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"}}
    secenekler, satirlar, kalici, _ = _ortam(dunya, cihazlar)
    kalici.patlar = True
    onar.main(["--uygula"], **secenekler)
    assert "DOSYAYA YAZILAMADI" in _blok(satirlar, "sol")[4]
    assert "disk dolu" in capsys.readouterr().err


def test_kimligi_olmayan_cihaz_saglikliyken_ogrenilir():
    dunya = Dunya()
    dunya.koy(ESKI, kimlik="aaa", mac="00005e005391")
    cihazlar = {"bar": {"ad": "Soundbar", "adres": ESKI}}
    secenekler, satirlar, kalici, _ = _ortam(dunya, cihazlar)
    assert onar.main([], **secenekler) == 0
    blok = _blok(satirlar, "bar")
    assert blok[1] == ("  kimlik    : YOK — kayıtta kimlik yok "
                       "(beklenen: sahte kimlik)")
    assert blok[4] == ("  değişiklik: kimlik öğrenilecek (--uygula ile): "
                       "ag_mac, kimlik")
    assert kalici.yazilan == [] and "kimlik" not in cihazlar["bar"]

    secenekler, satirlar, kalici, _ = _ortam(dunya, cihazlar)
    assert onar.main(["--uygula"], **secenekler) == 0
    assert _blok(satirlar, "bar")[4] == (
        "  değişiklik: kimlik öğrenildi: ag_mac, kimlik")
    assert ("alan", "bar", "kimlik", "aaa") in kalici.yazilan


def test_kimligi_olmayan_cihaz_kopukken_aranamaz_ve_tahmin_edilmez():
    dunya = Dunya()
    dunya.koy(YENI, kimlik="aaa")           # ayni turden bir cihaz var ama…
    cihazlar = {"bar": {"ad": "Soundbar", "adres": ESKI}}
    secenekler, satirlar, kalici, _ = _ortam(dunya, cihazlar)
    assert onar.main(["--uygula"], **secenekler) == 1
    blok = _blok(satirlar, "bar")
    assert blok[2] == "  cevap     : HAYIR (ulasilamadi)"
    assert blok[3].startswith("  sonuç     : KOPUK (kimlik yok) — ")
    assert blok[4] == "  değişiklik: yok"
    assert cihazlar["bar"]["adres"] == ESKI and kalici.yazilan == []
    assert "1 cihaz: 1 SORUNLU" in satirlar


def test_bulunamayan_cihaz_kopuk_cikis_kodu_1():
    dunya = Dunya()
    dunya.koy("192.168.1.9", kimlik="bbb")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"},
                "sag": {"ad": "TV sağı", "adres": "192.168.1.9",
                        "kimlik": "bbb"}}
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)
    assert onar.main([], **secenekler) == 1
    assert _blok(satirlar, "sol")[3].startswith("  sonuç     : KOPUK — ")
    assert _blok(satirlar, "sag")[3].startswith("  sonuç     : tamam — ")
    assert "2 cihaz: 1 yerinde, 1 SORUNLU" in satirlar


def test_cihaz_secimi_yalniz_secileni_yoklar():
    dunya = Dunya()
    dunya.koy(ESKI, kimlik="aaa")
    dunya.koy("192.168.1.9", kimlik="bbb")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"},
                "sag": {"ad": "TV sağı", "adres": "192.168.1.9",
                        "kimlik": "bbb"}}
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)
    assert onar.main(["--cihaz", "sag"], **secenekler) == 0
    assert not any(s.startswith("sol — ") for s in satirlar)
    assert dunya.yoklananlar == ["192.168.1.9"]
    assert kurulanlar == ["sag"]        # secilmeyenin surucusu kurulmaz bile
    assert "1 cihaz: 1 yerinde" in satirlar


def test_bilinmeyen_cihaz_cikis_2_aga_cikmadan():
    dunya = Dunya()
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"}}
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)
    assert onar.main(["--cihaz", "yok"], **secenekler) == 2
    assert satirlar == ["Bilinmeyen cihaz: yok", "Kayıtlı olanlar: sol"]
    assert dunya.yoklananlar == [] and dunya.supurmeler == 0


def test_kayit_okunamazsa_cikis_2():
    satirlar = []

    def patla():
        raise ValueError("cihaz 'x' icin zorunlu alan eksik: surucu")

    assert onar.main([], yaz=satirlar.append, yukle=patla) == 2
    assert satirlar == ["Kayıt okunamadı: cihaz 'x' icin zorunlu alan "
                        "eksik: surucu"]


def test_surucusu_kurulamayan_cihaz_digerlerini_durdurmaz():
    dunya = Dunya()
    dunya.koy(ESKI, kimlik="aaa")
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"},
                "klima": {"ad": "Klima", "adres": "192.168.1.6"}}
    secenekler, satirlar, _, _ = _ortam(
        dunya, cihazlar, kurulamayan={"klima": "token yok"})
    assert onar.main([], **secenekler) == 1
    assert _blok(satirlar, "klima") == ["klima — Klima (sahte, 192.168.1.6)",
                                       "  sürücü kurulamadı: token yok"]
    assert _blok(satirlar, "sol")[3].startswith("  sonuç     : tamam")
    assert "1 cihaz: 1 yerinde, 1 sürücü kurulamadı" in satirlar


def test_bulut_cihazi_atlanir_surucusu_kurulmaz_sagligi_cagrilmaz():
    """Bulut surucusunun saglik()'i token yenileyip gizli.json'u yazabilir:
    arac agda aranamayan cihaza hic dokunmaz."""
    dunya = Dunya()
    dunya.koy(ESKI, kimlik="aaa")
    cihazlar = {
        "sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"},
        "kahve": {"ad": "Kahve", "surucu": "smartthings", "st_id": "X"},
        "adressiz": {"ad": "Adressiz", "surucu": "sahte", "adres": "DOLDUR"}}
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)
    assert onar.main(["--uygula"], **secenekler) == 0     # atlanan sorun degil
    assert kurulanlar == ["sol"]
    assert _blok(satirlar, "kahve") == [
        "kahve — Kahve (smartthings)",
        "  atlandı: ağda aranamaz (bulut cihazı ya da adresi yok) — "
        "durumu için servisin GET /saglik'i"]
    assert _blok(satirlar, "adressiz")[1].startswith("  atlandı: ")
    assert "1 cihaz: 1 yerinde, 2 atlandı" in satirlar
    # adiyla secilse de kurulmaz
    del dunya.yoklananlar[:]
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)
    assert onar.main(["--cihaz", "kahve"], **secenekler) == 0
    assert kurulanlar == [] and dunya.yoklananlar == []


def test_gercek_strateji_tablosunda_bulut_suruculeri_aranamaz():
    assert not onar.aranabilir_mi({"surucu": "smartthings",
                                   "adres": "192.168.1.5"},
                                  onarim.STRATEJILER)
    # kahve makinesi yerel: adres + MAC ile aranir
    assert onar.aranabilir_mi({"surucu": "homeconnect_yerel",
                               "adres": "192.168.1.5"}, onarim.STRATEJILER)
    assert onar.aranabilir_mi({"surucu": "wiz", "adres": "192.168.1.5"},
                              onarim.STRATEJILER)
    assert not onar.aranabilir_mi({"surucu": "wiz", "adres": "DOLDUR"},
                                  onarim.STRATEJILER)
    assert not onar.aranabilir_mi({"surucu": "wiz"}, onarim.STRATEJILER)


def test_ag_yoksa_soyler_ve_hicbir_sey_degismez():
    dunya = Dunya()
    cihazlar = {"sol": {"ad": "TV solu", "adres": ESKI, "kimlik": "aaa"}}
    secenekler, satirlar, kalici, _ = _ortam(dunya, cihazlar, benim=None)
    assert onar.main(["--uygula"], **secenekler) == 3
    assert satirlar[0] == "Ev ağı: AĞ YOK — ev sunucusu hiçbir ağa bağlı değil"
    assert "Ev ağı doğrulanmadı: cihazlara HİÇBİR ŞEY gönderilmedi." \
        in satirlar
    assert not any(s.startswith("sol — ") for s in satirlar)
    assert dunya.yoklananlar == [] and dunya.supurmeler == 0
    assert kurulanlar == []
    assert kalici.yazilan == [] and cihazlar["sol"]["adres"] == ESKI


def test_uzun_kimlik_kisaltilir_gizli_deger_yazilmaz():
    dunya = Dunya()
    dunya.koy(ESKI, kimlik=PARMAK)
    cihazlar = {"klima": {"ad": "Klima", "adres": ESKI, "kimlik": PARMAK}}
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)
    assert onar.main([], **secenekler) == 0
    metin = "\n".join(satirlar)
    assert PARMAK not in metin and PARMAK[:20] + "…" in metin
    assert "SIR" not in metin


# --- yardimcilar ---

def test_suruculeri_kur_tek_tek_ve_ayni_kayit_sozluguyle(monkeypatch):
    class Iyi:
        def __init__(self, cihaz, gizli):
            self.cihaz = cihaz

    class Kotu:
        def __init__(self, cihaz, gizli):
            raise ValueError("gizli.json'da token yok")

    monkeypatch.setitem(onar.surucu.SURUCULER, "deneme_iyi", Iyi)
    monkeypatch.setitem(onar.surucu.SURUCULER, "deneme_kotu", Kotu)
    cihazlar = {"a": {"surucu": "deneme_iyi"}, "b": {"surucu": "deneme_kotu"},
                "c": {"surucu": "boyle_surucu_yok"}}
    suruculer, hatalar = onar.suruculeri_kur(cihazlar, {})
    assert list(suruculer) == ["a"]
    # ayni sozluk: onarim adresi yerinde degistirince surucu de gorur
    assert suruculer["a"].cihaz is cihazlar["a"]
    assert hatalar["b"] == "gizli.json'da token yok"
    assert "bilinmeyen surucu" in hatalar["c"]


def test_bulut_cihazi_aranamaz_diye_yazilir():
    sonuc = {"onarilabilir": False, "kimlik_turu": None}
    assert onar.kimlik_satiri([], sonuc).startswith("— (bu cihaz ağda")


@pytest.mark.parametrize("durum", [
    onarim.TAMAM, onarim.ONARILDI, onarim.BULUNDU, onarim.KOPUK,
    onarim.KAPALI, onarim.KIMLIK_YOK, onarim.BELIRSIZ, onarim.ARIZA,
    onarim.YANLIS_CIHAZ, onarim.AG_YOK])
def test_her_durumun_ekran_adi_var(durum):
    assert onar._DURUM_ADI[durum]


def test_bilinmeyen_secenek_cikis_2_hicbir_sey_kosmadan():
    with pytest.raises(SystemExit) as cikis:
        onar.main(["--yardim-degil-boyle-bir-sey"])
    assert cikis.value.code == 2


# --- ev agi denetimi: dogrulanmadiysa hicbir sey gonderilmez ---

def _uc_lamba():
    dunya = Dunya()
    cihazlar = {}
    for i, kimlik in enumerate(("sol", "sag", "orta")):
        adres = "192.168.1.%d" % (7 + i)
        dunya.koy(adres, kimlik="k%d" % i)
        cihazlar[kimlik] = {"ad": kimlik.title(), "adres": adres,
                            "kimlik": "k%d" % i}
    return dunya, cihazlar


def _ev_ortami(dunya, cihazlar, taninan_mac=None, gecit_mac=GECIT_MAC):
    """Ev agi taninmamis (ya da baska bir MAC taninmis) ortam."""
    secenekler, satirlar, kalici, kuruldu = _ortam(dunya, cihazlar,
                                                   evde=False)
    if gecit_mac:
        dunya.koy(GECIT, tur="modem", mac=gecit_mac)
        dunya.gecit = GECIT
    if taninan_mac:
        secenekler["ev_agi"]._bellek = [{"adres": GECIT, "mac": taninan_mac}]
    return secenekler, satirlar, kalici, kuruldu


def _sessiz(dunya):
    return (dunya.yoklananlar == [] and dunya.kesifler == 0
            and dunya.supurmeler == 0 and kurulanlar == [])


def test_ev_agi_taninmamissa_hicbir_sey_gonderilmez_cikis_3():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, kalici, kuruldu = _ev_ortami(dunya, cihazlar)
    for secim in ([], ["--uygula"], ["--cihaz", "sol"]):
        del satirlar[:]
        assert onar.main(secim, **secenekler) == 3
        assert _sessiz(dunya)
    assert satirlar[1].startswith("Ev ağı: HENÜZ TANINMADI — ")
    assert satirlar[2] == ("        (ağ geçidi 192.168.1.1; tanınan bir ev "
                           "ağı yok)")
    assert "Ev ağı doğrulanmadı: cihazlara HİÇBİR ŞEY gönderilmedi." \
        in satirlar
    assert ("Evdeysen ev ağını tanıt: python -m ev.arac.onar "
            "--ev-agi-ogren") in satirlar
    assert not any(s.startswith("sol — ") for s in satirlar)
    assert kuruldu == [] and kalici.yazilan == []


def test_baska_agda_hicbir_sey_gonderilmez_nedeni_yazilir():
    dunya, cihazlar = _uc_lamba()
    dunya.tasi("192.168.1.7", "192.168.1.70")        # onarilacak is var
    secenekler, satirlar, kalici, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    assert onar.main(["--uygula"], **secenekler) == 3
    assert _sessiz(dunya)
    assert satirlar[1].startswith("Ev ağı: EVDE DEĞİL — ev ağında değil")
    assert satirlar[2] == ("        (ağ geçidi 192.168.1.1, MAC adresi "
                           "tanınan 1 MAC'ten biri değil)")
    assert any("modem değiştiyse yeniden tanıt" in s for s in satirlar)
    assert cihazlar["sol"]["adres"] == "192.168.1.7"
    assert kalici.yazilan == []
    assert GECIT_MAC not in "\n".join(satirlar)       # MAC yazilmaz
    assert "aa:bb:cc:dd:ee" not in "\n".join(satirlar)


def test_vpn_aciksa_dogrulanamadi():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:01")
    dunya.gecit = "10.8.0.1"
    assert onar.main([], **secenekler) == 3
    assert satirlar[1].startswith("Ev ağı: DOĞRULANAMADI — ")
    assert satirlar[2] == "        (ağ geçidi okunamadı)"
    assert "VPN açıksa kapatıp yeniden dene." in satirlar
    assert _sessiz(dunya)


def test_evde_say_denetimi_yalniz_bu_kosu_icin_atlar():
    dunya, cihazlar = _uc_lamba()
    dunya.tasi("192.168.1.7", "192.168.1.70")
    secenekler, satirlar, kalici, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    assert onar.main(["--evde-say", "--uygula"], **secenekler) == 0
    assert ("UYARI: --evde-say — ev ağı DOĞRULANMADAN devam ediliyor."
            in satirlar)
    assert _blok(satirlar, "sol")[3].startswith("  sonuç     : ONARILDI")
    assert cihazlar["sol"]["adres"] == "192.168.1.70"
    # ev agi kaydi degismedi: hala eski MAC taniniyor, bu ag "ev" olmadi
    assert secenekler["ev_agi"].bilinen() == [
        {"adres": GECIT, "mac": "aa:bb:cc:dd:ee:99"}]
    del satirlar[:]
    assert onar.main([], **secenekler) == 3          # bir sonraki kosu yine


def test_ev_agi_ogren_cogunluk_tutunca_kaydeder():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, kalici, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")   # eski modem
    onceki = {k: dict(c) for k, c in cihazlar.items()}
    assert onar.main(["--ev-agi-ogren"], **secenekler) == 0
    assert "  %-22s kimliği kayıtlı adresinde doğrulandı" % "sol" in satirlar
    assert "3 / 3 cihaz kimliğiyle doğrulandı (gereken: en az 2)" in satirlar
    assert any(s.startswith("Ev ağı tanındı: ağ geçidi 192.168.1.1 ")
               for s in satirlar)
    # yeni modem kaydedildi, eskisi silindi
    assert secenekler["ev_agi"].bilinen() == [
        {"adres": GECIT, "mac": "aa:bb:cc:dd:ee:01"}]
    # yalniz sirsiz kimlik yoklamasi: surucu kurulmadi, kesif/supurme yok
    assert kurulanlar == [] and dunya.kesifler == 0
    assert dunya.supurmeler == 0 and len(dunya.yoklananlar) == 3
    assert cihazlar == onceki and kalici.yazilan == []
    del satirlar[:]
    assert onar.main([], **secenekler) == 0          # artik evde
    assert satirlar[1] == "Ev ağı: EVDE — ev ağında"


def test_ev_agi_ogren_adresler_de_degismisse_agda_bir_kez_arar():
    dunya, cihazlar = _uc_lamba()
    for i in range(3):
        dunya.tasi("192.168.1.%d" % (7 + i), "192.168.1.%d" % (70 + i))
    secenekler, satirlar, kalici, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    onceki = {k: dict(c) for k, c in cihazlar.items()}
    assert onar.main(["--ev-agi-ogren"], **secenekler) == 0
    assert ("  %-22s kimliğiyle ağda BAŞKA adreste bulundu" % "sol"
            in satirlar)
    assert "3 / 3 cihaz kimliğiyle doğrulandı (gereken: en az 2)" in satirlar
    assert dunya.kesifler == 1
    assert secenekler["ev_agi"].denetle(taze=True).kod == "evde"
    # cihaz kayitlari bu komutla DEGISMEZ; nasil cevrilecegi soylenir
    assert cihazlar == onceki and kalici.yazilan == []
    assert ("Adresi değişen cihazları çevirmek için: python -m ev.arac.onar "
            "--uygula") in satirlar


def test_ev_agi_ogren_cogunluk_tutmazsa_kaydetmez():
    dunya, cihazlar = _uc_lamba()
    for i in range(3):                               # baskalarinin lambalari
        dunya.cihazlar["192.168.1.%d" % (7 + i)]["kimlik"] = "komsu%d" % i
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    assert onar.main(["--ev-agi-ogren"], **secenekler) == 1
    assert "0 / 3 cihaz kimliğiyle doğrulandı (gereken: en az 2)" in satirlar
    assert "Çoğunluk tutmadı: bu ağ ev ağı olarak KAYDEDİLMEDİ." in satirlar
    assert secenekler["ev_agi"].bilinen() == []
    assert kurulanlar == []                          # saglik() hic gitmedi


def test_ev_agi_ogren_zorla_cogunluksuz_kaydeder_agda_aramaz():
    dunya, cihazlar = _uc_lamba()
    for i in range(3):
        dunya.cihazlar["192.168.1.%d" % (7 + i)]["kimlik"] = "komsu%d" % i
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    assert onar.main(["--ev-agi-ogren", "--zorla"], **secenekler) == 0
    assert ("UYARI: çoğunluk tutmadı; --zorla ile yine de kaydediliyor."
            in satirlar)
    assert dunya.kesifler == 0 and dunya.supurmeler == 0
    assert secenekler["ev_agi"].denetle(taze=True).kod == "evde"


def test_ev_agi_ogren_gecit_okunamazsa_kaydedemez():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar, gecit_mac=None)
    assert onar.main(["--ev-agi-ogren"], **secenekler) == 1
    assert any(s.startswith("Ev ağı tanıtılamaz: ağ geçidi okunamadı")
               for s in satirlar)
    assert secenekler["ev_agi"].bilinen() == []
    assert _sessiz(dunya)           # sayim da arama da yapilmadi


@pytest.mark.parametrize("secim", [["--ev-agi-ogren"],
                                   ["--ev-agi-ogren", "--zorla"]])
def test_ev_agi_ogren_vpn_tunelinde_hicbir_sey_gondermez(secim):
    """Tum trafigi tasiyan VPN: varsayilan yol tunel. Cihazlar adreslerinde
    dursa, hatta tasinmis olsa da ne sayim ne kesif/supurme cikar."""
    dunya, cihazlar = _uc_lamba()
    dunya.tasi("192.168.1.7", "192.168.1.70")
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    dunya.gecit = "10.8.0.1"
    assert onar.main(secim, **secenekler) == 1
    assert _sessiz(dunya)
    assert any("Cihazlara hiçbir şey gönderilmedi." in s for s in satirlar)
    assert secenekler["ev_agi"].bilinen() == []


def test_ev_agi_ogren_gecit_maci_okunamazsa_hicbir_sey_gondermez():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    del dunya.cihazlar[GECIT]                  # ag gecidi cevap vermiyor
    assert onar.main(["--ev-agi-ogren"], **secenekler) == 1
    assert _sessiz(dunya)
    assert any(s.startswith("Ev ağı tanıtılamaz: ağ geçidinin MAC adresi "
                            "okunamadı") for s in satirlar)


def test_ev_agi_ogren_ag_yoksa():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar, benim=None,
                                        evde=False)
    assert onar.main(["--ev-agi-ogren"], **secenekler) == 1
    assert "Bu bilgisayar bir ağa bağlı değil; ev ağı tanıtılamaz." \
        in satirlar
    assert _sessiz(dunya)


@pytest.mark.parametrize("secim", [
    ["--zorla"], ["--zorla", "--uygula"], ["--ev-agi-ogren", "--uygula"],
    ["--ev-agi-ogren", "--cihaz", "sol"], ["--ev-agi-ogren", "--evde-say"]])
def test_hatali_secenek_birlesimi_cikis_2_hicbir_sey_kosmadan(secim):
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    with pytest.raises(SystemExit) as cikis:
        onar.main(secim, **secenekler)
    assert cikis.value.code == 2
    assert satirlar == [] and _sessiz(dunya)


def test_denetim_verilmezse_ogrenilen_dosyasindaki_ev_agiyla_kurulur():
    """Gercek kullanim: main() ev agi denetimini kayit.Ogrenilen'den okur."""
    from ev.tests.test_evagi import EvKalici

    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    kalici = EvKalici()
    secenekler.update(ev_agi=None, kalici_olustur=lambda: kalici)
    assert onar.main([], **secenekler) == 3          # dosyada ev agi yok
    assert _sessiz(dunya)
    kalici.gecitler = [{"adres": GECIT, "mac": "aa:bb:cc:dd:ee:01"}]
    del satirlar[:]
    assert onar.main([], **secenekler) == 0
    assert satirlar[1] == "Ev ağı: EVDE — ev ağında"
    assert kalici.yazilan == [] and kalici.ev_yazmalari == []


# --- --ev-agi-ekle: ayni ev, baska MAC'le gorunen ag gecidi (mesh) ---

ESKI_GECIT = {"adres": GECIT, "mac": "aa:bb:cc:dd:ee:99"}


def test_ev_agi_ekle_cogunluk_tutunca_oncekileri_silmeden_ekler():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, kalici, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    onceki = {k: dict(c) for k, c in cihazlar.items()}
    assert onar.main(["--ev-agi-ekle"], **secenekler) == 0
    assert "3 / 3 cihaz kimliğiyle doğrulandı (gereken: en az 2)" in satirlar
    assert ("Ev ağına eklendi: ağ geçidi 192.168.1.1 (ev/ogrenilen.json'a "
            "yazıldı; önceki ağ geçitleri duruyor — tanınan: 2).") in satirlar
    assert secenekler["ev_agi"].bilinen() == [
        {"adres": GECIT, "mac": "aa:bb:cc:dd:ee:01"}, ESKI_GECIT]
    # yalniz kayitli adreslere sirsiz kimlik yoklamasi
    assert kurulanlar == [] and dunya.kesifler == 0
    assert dunya.supurmeler == 0 and len(dunya.yoklananlar) == 3
    assert cihazlar == onceki and kalici.yazilan == []
    del satirlar[:]
    assert onar.main([], **secenekler) == 0
    assert satirlar[1] == "Ev ağı: EVDE — ev ağında"
    assert GECIT_MAC not in "\n".join(satirlar)


def test_ev_agi_ekle_zaten_taniniyorsa_hicbir_sey_gondermez():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)        # evde
    assert onar.main(["--ev-agi-ekle"], **secenekler) == 0
    assert "Bu ağ geçidi zaten tanınıyor; eklenecek bir şey yok." in satirlar
    assert _sessiz(dunya)
    assert len(secenekler["ev_agi"].bilinen()) == 1


def test_ev_agi_ekle_cogunluk_tutmazsa_eklemez_agda_aramaz():
    """Kayitli adreslerde baskalarinin cihazlari; bizimkiler agda baska
    adreste olsa bile --ev-agi-ekle ARAMAZ (genisletici adres dagitmaz)."""
    dunya, cihazlar = _uc_lamba()
    for i in range(3):
        dunya.tasi("192.168.1.%d" % (7 + i), "192.168.1.%d" % (70 + i))
        dunya.koy("192.168.1.%d" % (7 + i), kimlik="komsu%d" % i)
    secenekler, satirlar, _, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    assert onar.main(["--ev-agi-ekle"], **secenekler) == 1
    assert "0 / 3 cihaz kimliğiyle doğrulandı (gereken: en az 2)" in satirlar
    assert "Çoğunluk tutmadı: bu ağ ev ağı olarak KAYDEDİLMEDİ." in satirlar
    assert not any("--zorla" in s and "eminsen" in s for s in satirlar)
    assert dunya.kesifler == 0 and dunya.supurmeler == 0
    assert secenekler["ev_agi"].bilinen() == [ESKI_GECIT]


def test_ev_agi_ekle_hic_taninmamisken_ilk_gecidi_ekler():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    assert onar.main(["--ev-agi-ekle"], **secenekler) == 0
    assert secenekler["ev_agi"].bilinen() == [
        {"adres": GECIT, "mac": "aa:bb:cc:dd:ee:01"}]


def test_ev_agi_ekle_sinir_doluysa_eklemez_hicbir_sey_gondermez():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    dolu = [{"adres": GECIT, "mac": "aa:bb:cc:dd:ee:%02d" % (90 + i)}
            for i in range(4)]
    secenekler["ev_agi"]._bellek = list(dolu)
    assert onar.main(["--ev-agi-ekle"], **secenekler) == 1
    assert any(s.startswith("En çok 4 ağ geçidi tanınır ve hepsi dolu")
               for s in satirlar)
    assert _sessiz(dunya)
    assert secenekler["ev_agi"].bilinen() == dolu


def test_ev_agi_ekle_gecit_okunamazsa_hicbir_sey_gondermez():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    dunya.gecit = "10.8.0.1"                           # VPN tuneli
    assert onar.main(["--ev-agi-ekle"], **secenekler) == 1
    assert _sessiz(dunya)
    assert any(s.startswith("Ev ağı tanıtılamaz: ağ geçidi okunamadı")
               for s in satirlar)
    assert secenekler["ev_agi"].bilinen() == [ESKI_GECIT]


@pytest.mark.parametrize("secim", [
    ["--ev-agi-ekle", "--zorla"], ["--ev-agi-ekle", "--ev-agi-ogren"],
    ["--ev-agi-ekle", "--uygula"], ["--ev-agi-ekle", "--cihaz", "sol"],
    ["--ev-agi-ekle", "--evde-say"]])
def test_ev_agi_ekle_baska_secenekle_birlesmez(secim):
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(dunya, cihazlar)
    with pytest.raises(SystemExit) as cikis:
        onar.main(secim, **secenekler)
    assert cikis.value.code == 2
    assert satirlar == [] and _sessiz(dunya)


def test_baska_agda_ekleme_yolu_da_soylenir():
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ev_ortami(
        dunya, cihazlar, taninan_mac="aa:bb:cc:dd:ee:99")
    assert onar.main([], **secenekler) == 3
    assert ("Evin başka bir erişim noktasındaysan (mesh / genişletici) "
            "ekle: python -m ev.arac.onar --ev-agi-ekle") in satirlar
    assert _sessiz(dunya)


def test_genis_yabanci_agda_evde_degil_der_hicbir_sey_gondermez():
    """Ag gecidi bu bilgisayarin /24'unde degil ama MAC'i gorunuyor ve
    taninmiyor (otel / kampus agi): "dogrulanamadi" degil, EVDE DEGIL."""
    dunya, cihazlar = _uc_lamba()
    secenekler, satirlar, _, _ = _ortam(dunya, cihazlar)          # ev taninmis
    dunya.gecit = "10.20.0.1"
    dunya.koy("10.20.0.1", tur="modem", mac="001122334455")
    secenekler["ag"]._benim_bul = lambda: "10.20.37.5"
    for secim, kod in (([], 3), (["--uygula"], 3), (["--ev-agi-ogren"], 1),
                       (["--ev-agi-ekle"], 1)):
        del satirlar[:]
        assert onar.main(secim, **secenekler) == kod, secim
        assert _sessiz(dunya)
        assert satirlar[1].startswith("Ev ağı: EVDE DEĞİL — ")
        assert satirlar[2] == (
            "        (ağ geçidi bu bilgisayarın /24 ağında değil ve MAC "
            "adresi tanınan MAC'lerden biri değil)")
    assert "001122334455" not in "\n".join(satirlar)
    assert len(secenekler["ev_agi"].bilinen()) == 1
