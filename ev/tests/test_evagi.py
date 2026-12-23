"""Ev agi denetimi (ev/evagi.py) ve onarim/saglik ile birlikte davranisi.

Asil soru: bu bilgisayar ev aginda oldugu DOGRULANMADIKCA yerel cihazlara
tek paket gidiyor mu? (gitmemeli: kesif yok, supurme yok, kapi yoklamasi
yok, kimlik yoklamasi yok, saglik() yok, yazma yok, vurus yok, bildirim yok)

Her sey sahte dunyada; asagidaki emniyet, sahtelenmemis bir dikis kalirsa
testi patlatir."""
import pytest

from ev import ag as ag_, evagi, onarim, saglik
from ev.tests.test_onarim import (BENIM, Dunya, SahteKalici, SahteStrateji,
                                  SahteSurucu)

GECIT, GECIT_MAC = "192.168.1.1", "aabbccddee01"
YABANCI_MAC = "001122334455"


@pytest.fixture(autouse=True)
def gercek_ag_yasak(monkeypatch):
    def yasak(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")

    for ad in ("varsayilan_gecit", "komsu_tablosu", "durt", "supur",
               "kapi_acik", "yerel_adres", "_calistir"):
        monkeypatch.setattr(ag_, ad, yasak)


class Saat:
    def __init__(self, simdi=1000.0):
        self.simdi = simdi

    def __call__(self):
        return self.simdi

    def ilerle(self, sn):
        self.simdi += sn


class EvDunya(Dunya):
    """Dunya + bu makinenin adresi, ag gecidi, sayilan kapi denemeleri."""

    def __init__(self):
        super().__init__()
        self.benim, self.gecit = BENIM, GECIT
        self.kapi_denemeleri, self.durtmeler = [], []
        self.koy(GECIT, tur="modem", mac=GECIT_MAC)

    def kapi_dene(self, adres, kapi):
        self.kapi_denemeleri.append((adres, kapi))
        return super().kapi_dene(adres, kapi)

    def ag(self, saat):
        return ag_.Ag(benim_bul=lambda: self.benim, tablo_oku=self.tablo,
                      supurucu=self.supur, kapi_dene=self.kapi_dene,
                      saat=saat, gecit_bul=lambda: self.gecit,
                      durtucu=self.durt)


class EvKalici(SahteKalici):
    """kayit.Ogrenilen'in sahtesi: cihaz yazmalari + ev agi gecitleri."""

    def __init__(self):
        super().__init__()
        self.gecitler, self.ev_yazmalari = [], []

    def ev_agi_oku(self):
        return list(self.gecitler)

    def ev_agi_yaz(self, adres, mac, degistir=False):
        self.ev_yazmalari.append((adres, mac, degistir))
        eski = [] if degistir else [g for g in self.gecitler
                                    if g["mac"] != mac]
        self.gecitler = [{"adres": adres, "mac": mac}] + eski


class BulutSurucu:
    def __init__(self):
        self.cagri = 0

    def saglik(self):
        self.cagri += 1


def ev(n=5):
    """Evde n lamba (kimlikleri kayitli) + bir bulut cihazi."""
    dunya, cihazlar = EvDunya(), {}
    for i in range(n):
        adres = "192.168.1.%d" % (11 + i)
        dunya.koy(adres, kimlik="k%d" % i)
        cihazlar["c%d" % i] = {"ad": "Cihaz %d" % i, "surucu": "sahte",
                               "adres": adres, "kimlik": "k%d" % i}
    cihazlar["kahve"] = {"ad": "Kahve", "surucu": "bulut"}
    return dunya, cihazlar


def kur(dunya, cihazlar, taninmis=True, saat=None):
    saat = saat or Saat()
    ag = dunya.ag(saat)
    kalici = EvKalici()
    if taninmis:
        kalici.gecitler = [{"adres": GECIT, "mac": ag_.mac_yaz(GECIT_MAC)}]
    denetim = evagi.EvAgi(ag, kalici=kalici, saat=saat, duvar=saat)
    suruculer = {k: (BulutSurucu() if c["surucu"] == "bulut"
                     else SahteSurucu(c, dunya))
                 for k, c in cihazlar.items()}
    o = onarim.Onarici(cihazlar, suruculer, ag=ag, kalici=kalici,
                       stratejiler={"sahte": SahteStrateji(dunya)},
                       saat=saat, ev_agi=denetim)
    return o, suruculer, denetim, kalici, saat


def trafik(dunya, suruculer):
    """Yerel aga cikan her seyin sayimi."""
    return {"yoklama": len(dunya.yoklananlar), "kesif": dunya.kesifler,
            "supurme": dunya.supurmeler, "kapi": len(dunya.kapi_denemeleri),
            "saglik": sum(len(s.saglik_adresleri) for s in suruculer.values()
                          if isinstance(s, SahteSurucu))}


SIFIR = {"yoklama": 0, "kesif": 0, "supurme": 0, "kapi": 0, "saglik": 0}


# --- EvAgi: durumlar ---

def _denetim(dunya, gecitler=(), saat=None):
    saat = saat or Saat()
    kalici = EvKalici()
    kalici.gecitler = [{"adres": GECIT, "mac": ag_.mac_yaz(m)}
                       for m in gecitler]
    return evagi.EvAgi(dunya.ag(saat), kalici=kalici, saat=saat,
                       duvar=saat), kalici, saat


def test_taninan_ag_gecidi_evde():
    d, _, _ = _denetim(EvDunya(), [GECIT_MAC])
    assert d.denetle() == evagi.Durum("evde", True, "ev ağında")
    assert d.gorulen() == (GECIT, GECIT_MAC)


def test_ayni_alt_ag_baska_modem_evde_degil():
    """192.168.1.x her yerde: alt ag tutsa da ag gecidinin MAC'i baska."""
    dunya = EvDunya()
    dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    d, _, _ = _denetim(dunya, [GECIT_MAC])
    durum = d.denetle()
    assert (durum.kod, durum.evde) == ("baska_ag", False)
    assert "başka bir ağa bağlı" in durum.mesaj


def test_evde_degil_cumleleri_sahibine_konusur():
    """Panel seridi bu cumleleri aynen yazar (on ek "ev ağında değil: "
    atilir): ozne ev sunucusudur, ag gecidi / MAC / "bu bilgisayar" gibi
    teknik ya da yaniltici soz yok (paneli telefondan okuyan "bu bilgisayar"i
    kendi telefonu sanar)."""
    for kod in (evagi.BASKA_AG, evagi.AG_YOK):
        mesaj = evagi.MESAJLAR[kod]
        assert "ev sunucusu" in mesaj, kod
        for soz in ("ağ geçidi", "MAC", "bilgisayar", "tanınmıyor"):
            assert soz not in mesaj, (kod, soz)
    assert evagi.MESAJLAR[evagi.BASKA_AG].startswith("ev ağında değil: ")


def test_hic_taninmamis_ag():
    d, _, _ = _denetim(EvDunya())
    durum = d.denetle()
    assert (durum.kod, durum.evde) == ("ogrenilmedi", None)


@pytest.mark.parametrize("gecit", [None, "10.8.0.1", BENIM])
def test_ag_gecidi_okunamiyorsa_emin_degil(gecit):
    """Tum trafigi tasiyan VPN: varsayilan yol tunel, gecit /24'te degil."""
    dunya = EvDunya()
    dunya.gecit = gecit
    d, _, _ = _denetim(dunya, [GECIT_MAC])
    durum = d.denetle()
    assert (durum.kod, durum.evde) == ("okunamadi", None)
    assert dunya.durtmeler == []          # bilmedigimiz adrese paket yok


def test_ag_yoksa_evde_degil():
    dunya = EvDunya()
    dunya.benim = None
    for gecitler in ([GECIT_MAC], []):
        d, _, _ = _denetim(dunya, gecitler)
        durum = d.denetle()
        assert (durum.kod, durum.evde) == ("ag_yok", False)


def test_gecit_maci_tabloda_yoksa_bir_kez_durtulur():
    dunya = EvDunya()
    dunya.cihazlar[GECIT]["tabloda"] = False
    d, _, saat = _denetim(dunya, [GECIT_MAC])
    assert d.denetle().kod == "evde"
    assert dunya.durtmeler == [GECIT]     # yalniz kendi ag gecidimize


def test_gecit_hic_cevap_vermiyorsa_emin_degil_ve_durtme_seyrek():
    dunya = EvDunya()
    del dunya.cihazlar[GECIT]
    d, _, saat = _denetim(dunya, [GECIT_MAC])
    for _ in range(5):
        assert d.denetle(taze=True).kod == "okunamadi"
        saat.ilerle(5)
    assert dunya.durtmeler == [GECIT]     # 25 sn'de tek paket
    saat.ilerle(ag_.DURTME_ARASI_SN)
    d.denetle(taze=True)
    assert dunya.durtmeler == [GECIT, GECIT]


def test_durt_false_ise_hic_paket_cikmaz():
    dunya = EvDunya()
    dunya.cihazlar[GECIT]["tabloda"] = False
    d, _, _ = _denetim(dunya, [GECIT_MAC])
    assert d.denetle(durt=False).kod == "okunamadi"
    assert dunya.durtmeler == []


def test_sonuc_kisa_sure_yeniden_kullanilir():
    dunya = EvDunya()
    d, _, saat = _denetim(dunya, [GECIT_MAC])
    assert d.denetle().kod == "evde"
    dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    saat.ilerle(evagi.GECERLILIK_SN - 1)
    assert d.denetle().kod == "evde"              # onbellek
    assert d.denetle(taze=True).kod == "baska_ag"
    dunya.cihazlar[GECIT]["mac"] = GECIT_MAC
    saat.ilerle(evagi.GECERLILIK_SN)
    assert d.denetle().kod == "evde"              # suresi doldu


def test_birden_cok_taninan_gecit_herhangi_biri_yeter():
    """Menzil genisletici: ag gecidi iki farkli MAC'le gorunebilir."""
    dunya = EvDunya()
    d, _, _ = _denetim(dunya, ["aabbccddee99", GECIT_MAC])
    assert d.denetle().kod == "evde"


def test_ozet_adres_ve_mac_icermez():
    dunya = EvDunya()
    d, _, saat = _denetim(dunya, [GECIT_MAC])
    assert d.ozet() == {"evde": None, "durum": "bekliyor",
                        "mesaj": "henüz denetlenmedi", "zaman": None}
    d.denetle()
    assert d.ozet() == {"evde": True, "durum": "evde", "mesaj": "ev ağında",
                        "zaman": int(saat.simdi)}
    dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    d.denetle(taze=True)
    ozet = d.ozet()
    assert ozet["evde"] is False and ozet["durum"] == "baska_ag"
    for sizinti in (GECIT, GECIT_MAC, YABANCI_MAC, "aa:bb", "192.168"):
        assert sizinti not in str(ozet)


def test_ogren_gecidi_kaydeder_ve_hemen_gecerli():
    dunya = EvDunya()
    d, kalici, _ = _denetim(dunya)
    assert d.denetle().kod == "ogrenilmedi"
    assert d.ogren() == (True, "ev ağı tanındı")
    assert kalici.ev_yazmalari == [(GECIT, "aa:bb:cc:dd:ee:01", False)]
    assert d.denetle().kod == "evde"      # onbellek beklenmez


def test_ogren_degistir_oncekileri_siler():
    dunya = EvDunya()
    d, kalici, _ = _denetim(dunya, ["aabbccddee99"])
    assert d.ogren(degistir=True)[0] is True
    assert [g["mac"] for g in kalici.gecitler] == ["aa:bb:cc:dd:ee:01"]


@pytest.mark.parametrize("boz, neden", [
    (lambda d: setattr(d, "benim", None), "ağa bağlı değil"),
    (lambda d: setattr(d, "gecit", None), "ağ geçidi okunamadı"),
    (lambda d: setattr(d, "gecit", "10.8.0.1"), "ağ geçidi okunamadı"),
    (lambda d: d.cihazlar.pop(GECIT), "MAC adresi okunamadı"),
])
def test_ogren_gecit_okunamazsa_kaydetmez(boz, neden):
    dunya = EvDunya()
    boz(dunya)
    d, kalici, _ = _denetim(dunya)
    oldu, mesaj = d.ogren()
    assert oldu is False and neden in mesaj
    assert kalici.ev_yazmalari == []


def test_ogren_yazilamazsa_soyler():
    dunya = EvDunya()
    d, kalici, _ = _denetim(dunya)

    def patla(*a, **k):
        raise OSError("disk dolu")

    kalici.ev_agi_yaz = patla
    oldu, mesaj = d.ogren()
    assert oldu is False and "kaydedilemedi" in mesaj
    assert d.denetle().kod == "ogrenilmedi"


def test_kalici_okunamazsa_taninmamis_sayilir():
    dunya = EvDunya()
    d, kalici, _ = _denetim(dunya, [GECIT_MAC])

    def patla():
        raise OSError("okunamadi")

    kalici.ev_agi_oku = patla
    assert d.denetle().kod == "ogrenilmedi"       # "evde" DEGIL


def test_kalicisiz_bellekte_tutar():
    dunya = EvDunya()
    saat = Saat()
    d = evagi.EvAgi(dunya.ag(saat), saat=saat)
    assert d.denetle().kod == "ogrenilmedi"
    assert d.ogren()[0] is True
    assert d.denetle().kod == "evde"
    assert d.bilinen() == [{"adres": GECIT, "mac": "aa:bb:cc:dd:ee:01"}]


# --- onarim: ev agi dogrulanmadikca hicbir sey gitmez ---

def _evden_cik(dunya, nasil):
    if nasil == "baska_modem":
        dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    elif nasil == "gecit_yok":
        dunya.gecit = None
    elif nasil == "vpn":
        dunya.gecit = "10.8.0.1"
    elif nasil == "gecit_cevapsiz":
        del dunya.cihazlar[GECIT]
    elif nasil == "ag_yok":
        dunya.benim = None


@pytest.mark.parametrize("nasil", ["baska_modem", "gecit_yok", "vpn",
                                   "gecit_cevapsiz", "ag_yok"])
@pytest.mark.parametrize("zorla", [False, True])
def test_evde_degilken_yerel_cihazlara_hicbir_sey_gitmez(nasil, zorla):
    dunya, cihazlar = ev()
    # evde olsaydik yapilacak isler var: biri tasinmis, biri yok, biri yabanci
    dunya.tasi("192.168.1.11", "192.168.1.111")
    del dunya.cihazlar["192.168.1.12"]
    dunya.cihazlar["192.168.1.13"]["kimlik"] = "yabanci"
    cihazlar["bar"] = {"ad": "Bar", "surucu": "sahte",
                       "adres": "192.168.1.17"}      # kimligi kayitsiz
    dunya.koy("192.168.1.17", kimlik="kb", mac="00005e005333")
    onceki = {k: dict(c) for k, c in cihazlar.items()}
    o, suruculer, denetim, kalici, saat = kur(dunya, cihazlar)
    _evden_cik(dunya, nasil)

    for _ in range(4):                      # art arda turlar: hep ayni
        sonuclar = o.kos(zorla=zorla)
        saat.ilerle(600)                    # butun beklemeler dolsun
    assert trafik(dunya, suruculer) == SIFIR
    assert kalici.yazilan == [] and kalici.ev_yazmalari == []
    assert cihazlar == onceki               # kayit degismedi, ogrenme yok
    assert o.eski_adresler() == set()
    for kimlik, sonuc in sonuclar.items():
        if kimlik == "kahve":
            assert sonuc["durum"] == onarim.TAMAM   # bulut: her yerde
        else:
            assert sonuc["durum"] == onarim.AG_YOK, kimlik
            assert sonuc["hata"] is None and sonuc["cevap"] is None
            assert "cihaz yoklanmadı" in sonuc["mesaj"]
            assert "192.168" not in sonuc["mesaj"]
    assert suruculer["kahve"].cagri == 4
    assert o.ev_agi_durumu()["evde"] is not True
    # ag gecidine en cok su: MAC'i tabloda yokken seyrek, tek paket
    assert set(dunya.durtmeler) <= {GECIT}
    assert dunya.durtmeler == [] or nasil == "gecit_cevapsiz"


def test_evdeyken_her_sey_calisir_adres_onarilir():
    dunya, cihazlar = ev()
    dunya.tasi("192.168.1.11", "192.168.1.111")
    o, suruculer, _, kalici, _ = kur(dunya, cihazlar)
    sonuclar = o.kos(zorla=True)
    assert sonuclar["c0"]["durum"] == onarim.ONARILDI
    assert cihazlar["c0"]["adres"] == "192.168.1.111"
    assert ("adres", "c0", "192.168.1.111") in kalici.yazilan
    assert all(sonuclar["c%d" % i]["durum"] == onarim.TAMAM
               for i in range(1, 5))
    assert o.ev_agi_durumu()["evde"] is True
    assert kalici.ev_yazmalari == []        # zaten taniniyordu


def test_eve_donunce_bir_sonraki_turda_olagan_calisir():
    dunya, cihazlar = ev()
    o, suruculer, _, _, saat = kur(dunya, cihazlar)
    _evden_cik(dunya, "baska_modem")
    assert o.kos()["c0"]["durum"] == onarim.AG_YOK
    dunya.cihazlar[GECIT]["mac"] = GECIT_MAC        # eve donduk
    saat.ilerle(evagi.GECERLILIK_SN)
    assert o.kos()["c0"]["durum"] == onarim.TAMAM
    assert trafik(dunya, suruculer)["saglik"] == 5


def test_gidis_donus_ayni_nesnelerle_durtme_izin_yokken_de_calisir():
    """ev -> disari -> ev, AYNI Ag / EvAgi / Onarici ile. Disaridaki turdan
    sonra ag izni "yok"ta kalir; donuste ag gecidinin MAC'i tabloda yoksa
    denetimin o tek paketi yine cikabilmeli — yoksa servis "disarida"
    takili kalirdi."""
    dunya, cihazlar = ev()
    o, suruculer, denetim, _, saat = kur(dunya, cihazlar)
    assert o.kos()["c0"]["durum"] == onarim.TAMAM
    _evden_cik(dunya, "baska_modem")
    saat.ilerle(60)
    assert o.kos()["c0"]["durum"] == onarim.AG_YOK
    assert o._ag.izin == ag_.IZIN_YOK
    # eve donus: MAC dogru ama komsu tablosu bos (yeni baglandik)
    dunya.cihazlar[GECIT].update(mac=GECIT_MAC, tabloda=False)
    saat.ilerle(60)
    onceki = trafik(dunya, suruculer)["saglik"]
    assert o.kos()["c0"]["durum"] == onarim.TAMAM
    assert dunya.durtmeler == [GECIT]
    assert o._ag.izin == ag_.IZIN_TAM
    assert trafik(dunya, suruculer)["saglik"] == onceki + 5
    assert o.ev_agi_durumu()["evde"] is True


@pytest.mark.parametrize("adres", ["lamba.local", "192.168.1.19:8080",
                                   "fe80::1"])
def test_adresi_ipv4_olmayan_cihaz_da_disaridayken_yoklanmaz(adres):
    """Kaydinda adres olan her cihaz yereldir (ad da olsa): disaridayken
    saglik()'i cagrilmaz. Evdeyken eskisi gibi yalniz saglik."""
    dunya, cihazlar = ev()
    cihazlar["adli"] = {"ad": "Adlı", "surucu": "bulut", "adres": adres}
    o, suruculer, _, _, saat = kur(dunya, cihazlar)
    assert o.kos()["adli"]["durum"] == onarim.TAMAM
    assert suruculer["adli"].cagri == 1
    _evden_cik(dunya, "baska_modem")
    saat.ilerle(60)
    sonuclar = o.kos(zorla=True)
    assert sonuclar["adli"]["durum"] == onarim.AG_YOK
    assert suruculer["adli"].cagri == 1
    assert sonuclar["kahve"]["durum"] == onarim.TAMAM   # adressiz: bulut
    # onaricisiz saglik takibi de ayni kurali uygular
    takip = saglik.SaglikTakibi(suruculer, cihazlar, saat=saat, sayac=saat,
                                bildir=lambda m: None, ev_agi=o._ev_agi)
    assert takip.kontrol_turu()["adli"]["durum"] == "ag_yok"
    assert suruculer["adli"].cagri == 1


def test_ag_izni_tur_basinda_ayarlanir():
    dunya, cihazlar = ev()
    o, _, _, _, saat = kur(dunya, cihazlar)
    o.kos()
    assert o._ag.izin == ag_.IZIN_TAM
    _evden_cik(dunya, "baska_modem")
    saat.ilerle(evagi.GECERLILIK_SN)
    o.kos()
    assert o._ag.izin == ag_.IZIN_YOK       # baska cagiran da cikamaz
    assert o._ag.supur(zorla=True) is False
    assert o._ag.kapisi_aciklar(8888) == []
    assert dunya.supurmeler == 0 and dunya.kapi_denemeleri == []


def test_tek_cihazin_hatasi_bile_saglik_cagirmaz():
    """Bir cihazin islenmesi patlasa da (yedek yol) disaridayken saglik()
    cagrilmaz."""
    dunya, cihazlar = ev()
    o, suruculer, _, _, _ = kur(dunya, cihazlar)
    _evden_cik(dunya, "baska_modem")

    def patla(kimlik, kosu):
        raise RuntimeError("beklenmeyen")

    o._tek = patla
    sonuclar = o.kos(zorla=True)
    assert sonuclar["c0"]["durum"] == onarim.AG_YOK
    assert trafik(dunya, suruculer) == SIFIR


# --- ev agini tanima (yalniz hic taninmamisken, kendiliginden) ---

@pytest.mark.parametrize("toplam, gereken", [
    (0, 2), (1, 2), (2, 2), (3, 2), (4, 3), (5, 3), (6, 4), (7, 4), (8, 5),
    (10, 6)])
def test_tanima_esigi(toplam, gereken):
    assert onarim.tanima_esigi(toplam) == gereken


def test_ilk_turda_cogunluk_dogrulaninca_ev_agi_taninir(capsys):
    dunya, cihazlar = ev()
    o, suruculer, denetim, kalici, _ = kur(dunya, cihazlar, taninmis=False)
    sonuclar = o.kos()
    assert kalici.ev_yazmalari == [(GECIT, "aa:bb:cc:dd:ee:01", False)]
    assert denetim.denetle().kod == "evde"
    # ayni tur olagan surer: suruculer sagliga bakar
    assert all(sonuclar["c%d" % i]["durum"] == onarim.TAMAM for i in range(5))
    assert trafik(dunya, suruculer)["saglik"] == 5
    assert trafik(dunya, suruculer)["kesif"] == 0
    assert "ev agi tanindi (5/5" in capsys.readouterr().err


def test_cogunluk_tam_esikte_taninir_altinda_taninmaz():
    for tutan, taninir in ((3, True), (2, False)):
        dunya, cihazlar = ev()
        for i in range(tutan, 5):
            dunya.cihazlar["192.168.1.%d" % (11 + i)]["kimlik"] = "baska"
        o, _, _, kalici, _ = kur(dunya, cihazlar, taninmis=False)
        o.kos()
        assert bool(kalici.ev_yazmalari) is taninir, tutan


def test_yabanci_agda_ayni_adreslerde_baskalarinin_cihazlari_evi_tanitmaz():
    """Ayni alt ag, kayitli adreslerde ayni TURDEN ama baskasinin cihazlari:
    hepsi cevap verir, hicbirinin kimligi tutmaz."""
    dunya, cihazlar = ev()
    for i in range(5):
        dunya.cihazlar["192.168.1.%d" % (11 + i)]["kimlik"] = "komsu%d" % i
    o, suruculer, denetim, kalici, saat = kur(dunya, cihazlar,
                                              taninmis=False)
    sonuclar = o.kos()
    assert kalici.ev_yazmalari == [] and kalici.yazilan == []
    assert denetim.denetle().kod == "ogrenilmedi"
    assert all(sonuclar["c%d" % i]["durum"] == onarim.AG_YOK
               for i in range(5))
    t = trafik(dunya, suruculer)
    # yalniz kayitli adreslere sirsiz kimlik yoklamasi; saglik() (token) YOK
    assert t == dict(SIFIR, yoklama=5)
    assert sorted(dunya.yoklananlar) == ["192.168.1.%d" % (11 + i)
                                         for i in range(5)]


def test_taninmamisken_kimlik_sayimi_seyrelir_dugme_beklemez():
    dunya, cihazlar = ev()
    for i in range(5):
        dunya.cihazlar["192.168.1.%d" % (11 + i)]["kimlik"] = "komsu"
    o, suruculer, _, _, saat = kur(dunya, cihazlar, taninmis=False)
    o.kos()
    assert len(dunya.yoklananlar) == 5
    for _ in range(5):                          # 50 sn boyunca: yeniden yok
        saat.ilerle(10)
        o.kos()
    assert len(dunya.yoklananlar) == 5
    saat.ilerle(10)                             # 60. sn: ikinci deneme
    o.kos()
    assert len(dunya.yoklananlar) == 10
    saat.ilerle(60)                             # ucuncusu 300 sn sonra
    o.kos()
    assert len(dunya.yoklananlar) == 10
    saat.ilerle(240)
    o.kos()
    assert len(dunya.yoklananlar) == 15
    o.kos(zorla=True)                           # dugme: hemen
    assert len(dunya.yoklananlar) == 20
    assert trafik(dunya, suruculer) == dict(SIFIR, yoklama=20)


def test_kimligi_kayitli_tek_cihazla_kendiliginden_taninmaz():
    dunya, cihazlar = ev(n=1)
    o, suruculer, _, kalici, _ = kur(dunya, cihazlar, taninmis=False)
    assert o.kos(zorla=True)["c0"]["durum"] == onarim.AG_YOK
    assert kalici.ev_yazmalari == []
    assert trafik(dunya, suruculer)["saglik"] == 0


def test_cogunluk_tutsa_da_gecit_okunamazsa_taninmaz(capsys):
    dunya, cihazlar = ev()
    dunya.gecit = "10.8.0.1"                    # VPN
    o, suruculer, denetim, kalici, saat = kur(dunya, cihazlar,
                                              taninmis=False)
    for zorla in (False, True):
        sonuclar = o.kos(zorla=zorla)
    assert kalici.ev_yazmalari == []
    assert sonuclar["c0"]["durum"] == onarim.AG_YOK
    # kaydedilecek ag gecidi yokken kimlik sayimi icin de paket cikmaz
    assert trafik(dunya, suruculer) == SIFIR
    assert capsys.readouterr().err == ""
    # VPN kapaninca beklemeden (ilk turda) taninir
    dunya.gecit = GECIT
    saat.ilerle(evagi.GECERLILIK_SN)
    assert o.kos()["c0"]["durum"] == onarim.TAMAM
    assert kalici.ev_yazmalari == [(GECIT, "aa:bb:cc:dd:ee:01", False)]


def test_kuru_kosu_ev_agini_ogrenmez_ve_yoklamaz():
    dunya, cihazlar = ev()
    o, suruculer, _, kalici, _ = kur(dunya, cihazlar, taninmis=False)
    sonuclar = o.kos(zorla=True, uygula=False)
    assert kalici.ev_yazmalari == []
    assert trafik(dunya, suruculer) == SIFIR
    assert sonuclar["c0"]["durum"] == onarim.AG_YOK


def test_taninan_ag_varken_kendiliginden_yeniden_ogrenilmez():
    """Modem degisti (ya da baska agdayiz): cihazlarin hepsi kimligiyle
    yerinde olsa bile arka plan da dugme de ag gecidini YENIDEN ogrenmez —
    ogrenmek icin once yoklamak gerekir, o da yapilmaz."""
    dunya, cihazlar = ev()
    o, suruculer, denetim, kalici, saat = kur(dunya, cihazlar)
    dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    for zorla in (False, True, False, True):
        o.kos(zorla=zorla)
        saat.ilerle(3600)
    assert kalici.ev_yazmalari == []
    assert trafik(dunya, suruculer) == SIFIR
    assert denetim.denetle(taze=True).kod == "baska_ag"


# --- ilk kez gorulen kimligin ogrenilmesi: yalniz ev aginda ---

def _kimliksiz_ev():
    dunya, cihazlar = ev()
    cihazlar["bar"] = {"ad": "Bar", "surucu": "sahte",
                       "adres": "192.168.1.17"}
    dunya.koy("192.168.1.17", kimlik="kb", mac="00005e005333")
    return dunya, cihazlar


def test_evdeyken_kimlik_ogrenilir():
    dunya, cihazlar = _kimliksiz_ev()
    o, _, _, kalici, _ = kur(dunya, cihazlar)
    sonuc = o.kos(zorla=True)["bar"]
    assert sonuc["durum"] == onarim.TAMAM
    assert sorted(sonuc["ogrenilen"]) == ["ag_mac", "kimlik"]
    assert cihazlar["bar"]["kimlik"] == "kb"
    assert ("alan", "bar", "kimlik", "kb") in kalici.yazilan


def test_evde_say_ile_onarir_ama_kimlik_ogrenmez_ev_agini_kaydetmez():
    """Komut satirindaki acik istek (--evde-say): denetim atlanir, ama o
    adresteki cihaz "bizimki" diye OGRENILMEZ; ev agi da kaydedilmez."""
    dunya, cihazlar = _kimliksiz_ev()
    dunya.tasi("192.168.1.11", "192.168.1.111")
    o, suruculer, denetim, kalici, _ = kur(dunya, cihazlar, taninmis=False)
    sonuclar = o.kos(zorla=True, evde_say=True)
    assert sonuclar["c0"]["durum"] == onarim.ONARILDI       # onarim calisir
    assert sonuclar["bar"]["durum"] == onarim.TAMAM
    assert sonuclar["bar"]["ogrenilen"] == []
    assert "kimlik" not in cihazlar["bar"] and "ag_mac" not in cihazlar["bar"]
    assert not any(y[0] == "alan" for y in kalici.yazilan)
    assert kalici.ev_yazmalari == []
    assert denetim.denetle(taze=True).kod == "ogrenilmedi"


# --- acik istekle sayim (--ev-agi-ogren) ---

def test_sayim_kayitli_adreslerde_yalniz_sirsiz_yoklama():
    dunya, cihazlar = ev()
    dunya.cihazlar["192.168.1.15"]["kimlik"] = "baska"
    o, suruculer, _, kalici, _ = kur(dunya, cihazlar, taninmis=False)
    sayim = o.ev_agi_sayimi()
    assert sayim == {"toplam": 5, "gereken": 3,
                     "dogrulanan": ["c0", "c1", "c2", "c3"], "bulunan": [],
                     "yeter": True}
    assert trafik(dunya, suruculer) == dict(SIFIR, yoklama=5)
    assert kalici.ev_yazmalari == [] and kalici.yazilan == []


def test_sayim_adresler_degismisse_aramadan_yetmez_arayinca_yeter():
    """Modem degisince adresler de degisir: kayitli adreslerde kimse yok.
    Acik istekle (ara=True) cihazlar agda kimliklerinden BIR KEZ aranir."""
    dunya, cihazlar = ev()
    for i in range(5):
        dunya.tasi("192.168.1.%d" % (11 + i), "192.168.1.%d" % (101 + i))
    onceki = {k: dict(c) for k, c in cihazlar.items()}
    o, suruculer, _, kalici, _ = kur(dunya, cihazlar, taninmis=False)
    onceki_izin = o._ag.izin
    sayim = o.ev_agi_sayimi()
    assert sayim["dogrulanan"] == [] and sayim["yeter"] is False
    assert dunya.kesifler == 0 and dunya.supurmeler == 0

    sayim = o.ev_agi_sayimi(ara=True)
    assert sayim["dogrulanan"] == []
    assert sayim["bulunan"] == ["c0", "c1", "c2", "c3", "c4"]
    assert sayim["yeter"] is True
    assert dunya.kesifler == 1                  # tek kesif, hepsine yeter
    # sayim hicbir seyi degistirmez: kayit ayni, yazma yok, saglik() yok
    assert cihazlar == onceki
    assert kalici.yazilan == [] and kalici.ev_yazmalari == []
    assert trafik(dunya, suruculer)["saglik"] == 0
    assert o._ag.izin == onceki_izin            # izin geri alindi


def test_sayim_kimliksiz_ve_bulut_cihazlarini_saymaz():
    dunya, cihazlar = _kimliksiz_ev()
    o, _, _, _, _ = kur(dunya, cihazlar, taninmis=False)
    sayim = o.ev_agi_sayimi()
    assert sayim["toplam"] == 5                 # bar ve kahve sayilmaz
    assert "bar" not in sayim["dogrulanan"]


# --- saglik takibi: evde degilken vurus yok, bildirim yok ---

def _takip(onarici, suruculer, cihazlar, saat, **ek):
    mesajlar = []
    takip = saglik.SaglikTakibi(suruculer, cihazlar, esik=2,
                                bildir=mesajlar.append, onarici=onarici,
                                saat=saat, sayac=saat, **ek)
    return takip, mesajlar


def test_evde_degilken_vurus_ve_bildirim_yok_donunce_duzelir():
    dunya, cihazlar = ev()
    o, suruculer, _, _, saat = kur(dunya, cihazlar)
    takip, mesajlar = _takip(o, suruculer, cihazlar, saat)
    takip.kontrol_turu()
    assert takip.durum()["c0"]["durum"] == "tamam"
    assert takip.ev_agi()["evde"] is True

    _evden_cik(dunya, "baska_modem")
    for _ in range(10):
        saat.ilerle(60)
        takip.tik()
    d = takip.durum()
    for i in range(5):
        c = d["c%d" % i]
        assert c["durum"] == "ag_yok" and c["ulasiliyor"] is None
        assert c["kopuk"] is False and c["ardisik_hata"] == 0
        assert c["hata"] is None and c["kopuk_baslangic"] is None
    assert d["kahve"]["durum"] == "tamam"       # bulut cihazi yoklanir
    assert mesajlar == []
    assert takip.ev_agi() == {
        "evde": False, "durum": "baska_ag",
        "mesaj": evagi.MESAJLAR["baska_ag"],
        "zaman": takip.ev_agi()["zaman"]}
    assert trafik(dunya, suruculer)["saglik"] == 5      # yalniz evdeki tur

    dunya.cihazlar[GECIT]["mac"] = GECIT_MAC
    saat.ilerle(60)
    takip.tik()
    assert takip.durum()["c0"]["durum"] == "tamam"
    assert mesajlar == []


def test_evde_degilken_elle_tur_da_hicbir_sey_gondermez():
    dunya, cihazlar = ev()
    o, suruculer, _, _, saat = kur(dunya, cihazlar)
    takip, mesajlar = _takip(o, suruculer, cihazlar, saat,
                             arkada=lambda islev: islev())
    _evden_cik(dunya, "baska_modem")
    assert takip.elle_baslat() is True
    son = takip.elle_durum()["son"]
    assert {s["durum"] for k, s in son["cihazlar"].items()
            if k != "kahve"} == {"ag_yok"}
    assert trafik(dunya, suruculer) == SIFIR and mesajlar == []


# --- onaricisiz (EV_ONARIM=0): yalniz okuyan denetim ---

def _onaricisiz(dunya, cihazlar, gecitler):
    saat = Saat()
    denetim, kalici, _ = _denetim(dunya, gecitler, saat)
    suruculer = {k: (BulutSurucu() if c["surucu"] == "bulut"
                     else SahteSurucu(c, dunya))
                 for k, c in cihazlar.items()}
    takip, mesajlar = _takip(None, suruculer, cihazlar, saat,
                             ev_agi=denetim)
    return takip, mesajlar, suruculer, kalici, saat


def test_onaricisiz_kesin_disaridayken_yerel_cihaz_yoklanmaz():
    dunya, cihazlar = ev()
    dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    takip, mesajlar, suruculer, kalici, saat = _onaricisiz(
        dunya, cihazlar, [GECIT_MAC])
    for _ in range(5):
        takip.kontrol_turu()
        saat.ilerle(60)
    assert trafik(dunya, suruculer) == SIFIR
    assert suruculer["kahve"].cagri == 5
    assert takip.durum()["c0"]["durum"] == "ag_yok"
    assert takip.durum()["c0"]["kopuk"] is False and mesajlar == []
    assert takip.ev_agi()["evde"] is False
    assert takip.onarim_var() is False
    assert kalici.ev_yazmalari == [] and dunya.durtmeler == []


@pytest.mark.parametrize("gecitler, boz", [
    ([], None),                                     # hic taninmamis
    ([GECIT_MAC], "vpn"),                           # okunamiyor
    ([GECIT_MAC], "gecit_cevapsiz"),
    ([GECIT_MAC], None),                            # evde
])
def test_onaricisiz_emin_degilken_eskisi_gibi_yoklar(gecitler, boz):
    """EV_ONARIM=0 "hic vurus yok" haline donusmesin: yalniz KESIN
    disaridayken susar; ogrenmez, paket cikarmaz."""
    dunya, cihazlar = ev()
    del dunya.cihazlar["192.168.1.11"]              # c0 gercekten kopuk
    _evden_cik(dunya, boz)
    takip, mesajlar, suruculer, kalici, _ = _onaricisiz(dunya, cihazlar,
                                                        gecitler)
    takip.kontrol_turu()
    takip.kontrol_turu()
    assert takip.durum()["c0"]["kopuk"] is True
    assert takip.durum()["c1"]["durum"] == "tamam"
    assert len(mesajlar) == 1
    assert trafik(dunya, suruculer) == dict(SIFIR, saglik=10)
    assert kalici.ev_yazmalari == [] and dunya.durtmeler == []


def test_onaricisiz_denetim_yoksa_ev_agi_none():
    takip = saglik.SaglikTakibi({}, {})
    assert takip.ev_agi() is None


# --- sunucunun kapilari icin: "kesin evde degil mi?" ---

@pytest.mark.parametrize("nasil, beklenen", [
    (None, False), ("baska_modem", True), ("ag_yok", True),
    ("vpn", False), ("gecit_yok", False), ("gecit_cevapsiz", False)])
def test_evde_degil_yalniz_kesin_durumlarda(nasil, beklenen):
    dunya, cihazlar = ev()
    o, suruculer, _, _, saat = kur(dunya, cihazlar)
    takip, _ = _takip(o, suruculer, cihazlar, saat)
    _evden_cik(dunya, nasil)
    assert takip.evde_degil() is beklenen
    assert trafik(dunya, suruculer) == SIFIR     # sormak cihaza dokunmaz


def test_evde_degil_taninmamis_agda_ve_denetimsiz_false():
    dunya, cihazlar = ev()
    dunya.cihazlar[GECIT]["mac"] = YABANCI_MAC
    o, suruculer, _, _, saat = kur(dunya, cihazlar, taninmis=False)
    assert _takip(o, suruculer, cihazlar, saat)[0].evde_degil() is False
    assert o.ev_agi_denetle().kod == "ogrenilmedi"
    denetimsiz = onarim.Onarici(cihazlar, suruculer, ag=dunya.ag(saat),
                                stratejiler={}, saat=saat)
    assert denetimsiz.ev_agi_denetle() is None
    assert _takip(denetimsiz, suruculer, cihazlar,
                  saat)[0].evde_degil() is False
    assert saglik.SaglikTakibi(suruculer, cihazlar).evde_degil() is False


# --- genis yabanci ag: ag gecidi bu makinenin /24'unde degil ---

GENIS_BENIM, GENIS_GECIT = "10.20.37.5", "10.20.0.1"


def _genis_ag(dunya, mac=YABANCI_MAC, tabloda=True):
    """Otel / kampus agi (/16): ag gecidi baska bir /24'te, ayni baglantida."""
    dunya.benim, dunya.gecit = GENIS_BENIM, GENIS_GECIT
    dunya.koy(GENIS_GECIT, tur="modem", mac=mac, tabloda=tabloda)


def test_genis_yabanci_agda_gecit_24_disinda_olsa_da_evde_degil():
    """Ag gecidi /24'umuzde degil diye "emin degilim" denirse sunucunun
    kapilari acik kalirdi; MAC'i gorunuyor ve taninmiyorsa: baska ag."""
    dunya = EvDunya()
    _genis_ag(dunya)
    d, _, _ = _denetim(dunya, [GECIT_MAC])
    durum = d.denetle()
    assert (durum.kod, durum.evde) == ("baska_ag", False)
    assert dunya.durtmeler == []            # /24 disina paket yok
    assert d.gorulen() == (None, None)      # ogrenilecek bir ag gecidi degil
    assert d.ogren()[0] is False


def test_genis_agda_gecit_maci_gorunmuyorsa_emin_degil_ve_durtulmez():
    dunya = EvDunya()
    _genis_ag(dunya, tabloda=False)
    d, _, saat = _denetim(dunya, [GECIT_MAC])
    for _ in range(3):
        assert d.denetle(taze=True).kod == "okunamadi"
        saat.ilerle(60)
    assert dunya.durtmeler == []


def test_24_disindaki_gecit_taninan_maci_tasisa_da_evde_sayilmaz():
    dunya = EvDunya()
    _genis_ag(dunya, mac=GECIT_MAC)
    d, _, _ = _denetim(dunya, [GECIT_MAC])
    assert d.denetle().kod == "okunamadi"


def test_genis_ag_hic_taninmamisken_ogrenilmedi_ve_kimlik_sayimi_yok():
    dunya, cihazlar = ev()
    _genis_ag(dunya)
    o, suruculer, _, kalici, saat = kur(dunya, cihazlar, taninmis=False)
    for zorla in (False, True):
        assert o.kos(zorla=zorla)["c0"]["durum"] == onarim.AG_YOK
    assert o.ev_agi_durumu()["durum"] == "ogrenilmedi"
    assert trafik(dunya, suruculer) == SIFIR and kalici.ev_yazmalari == []


def test_genis_yabanci_agda_onarim_ve_saglik_hicbir_sey_gondermez():
    dunya, cihazlar = ev()
    o, suruculer, _, kalici, saat = kur(dunya, cihazlar)
    takip, mesajlar = _takip(o, suruculer, cihazlar, saat)
    _genis_ag(dunya)
    for _ in range(4):
        saat.ilerle(600)
        takip.tik()
    assert takip.kontrol_turu(zorla=True)["c0"]["durum"] == onarim.AG_YOK
    assert trafik(dunya, suruculer) == SIFIR
    assert takip.evde_degil() is True
    assert takip.ev_agi()["durum"] == "baska_ag" and mesajlar == []
