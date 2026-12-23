"""Saglik takibinin yeni yuzu: cihaz basina zengin durum, hizli fark etme,
toplu bildirim, onariciyla isbirligi, elle baslatilan tur. Saatler sahte;
hicbir test beklemez, aga cikmaz."""
import errno
import socket
import threading

import pytest

from ev import saglik


class SahteSurucu:
    def __init__(self):
        self.patlar = False
        self.cagri = 0

    def saglik(self):
        self.cagri += 1
        if self.patlar:
            raise self.patlar if isinstance(self.patlar, BaseException) \
                else OSError("ulasilamiyor")


class Saat:
    """Duvar saati ve tekduze saat birlikte ilerler."""

    def __init__(self, simdi=1_000_000.0):
        self.simdi = simdi

    def __call__(self):
        return self.simdi

    def ilerle(self, sn):
        self.simdi += sn


CIHAZLAR = {"klima": {"ad": "Klima", "surucu": "samsung_klima"},
            "sol": {"ad": "TV solu", "surucu": "wiz"},
            "sag": {"ad": "TV sağı", "surucu": "wiz"},
            "kahve": {"ad": "Kahve", "surucu": "smartthings"}}


def _kur(kimlikler=("sol",), esik=3, onarici=None, arkada=None):
    saat = Saat()
    suruculer = {k: SahteSurucu() for k in kimlikler}
    mesajlar = []
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR, esik=esik,
                                bildir=mesajlar.append, onarici=onarici,
                                saat=saat, sayac=saat, arkada=arkada)
    return suruculer, takip, mesajlar, saat


# --- cihaz basina durum ---

def test_yoklanmadan_once_bekliyor():
    _, takip, _, _ = _kur()
    assert takip.durum()["sol"] == {
        "kopuk": False, "hata": None, "durum": "bekliyor",
        "ulasiliyor": None, "hata_ozeti": None, "son_basari": None,
        "son_kontrol": None, "kopuk_baslangic": None, "kopuk_sure_sn": None,
        "ardisik_hata": 0, "onarim": None}


def test_basarili_yoklama_son_basariyi_yazar():
    _, takip, _, saat = _kur()
    takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["durum"] == "tamam" and d["ulasiliyor"] is True
    assert d["son_basari"] == d["son_kontrol"] == int(saat.simdi)
    assert d["kopuk_baslangic"] is None and d["kopuk_sure_sn"] is None


def test_kesinti_ilk_hatadan_baslar_son_basari_durur():
    s, takip, _, saat = _kur()
    takip.kontrol_turu()
    son_iyi = int(saat.simdi)
    saat.ilerle(60)
    s["sol"].patlar = True
    takip.kontrol_turu()
    ilk_hata = int(saat.simdi)
    d = takip.durum()["sol"]
    assert d["durum"] == "sallantida" and d["kopuk"] is False
    assert d["ulasiliyor"] is False and d["ardisik_hata"] == 1
    assert d["kopuk_baslangic"] == ilk_hata and d["son_basari"] == son_iyi
    assert d["hata"] == "ulasilamiyor" and d["hata_ozeti"] == "ulasilamiyor"
    saat.ilerle(20)
    takip.kontrol_turu()
    saat.ilerle(20)
    takip.kontrol_turu()
    saat.ilerle(100)
    d = takip.durum()["sol"]
    assert d["durum"] == "kopuk" and d["kopuk"] is True
    assert d["kopuk_baslangic"] == ilk_hata       # esik asilinca kaymaz
    assert d["kopuk_sure_sn"] == 140 and d["ardisik_hata"] == 3
    assert d["son_basari"] == son_iyi


def test_duzelince_kesinti_bilgisi_silinir():
    s, takip, _, saat = _kur(esik=1)
    s["sol"].patlar = True
    takip.kontrol_turu()
    s["sol"].patlar = False
    saat.ilerle(60)
    takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["durum"] == "tamam" and d["kopuk"] is False
    assert d["hata"] is None and d["hata_ozeti"] is None
    assert d["kopuk_baslangic"] is None and d["ardisik_hata"] == 0
    assert d["son_basari"] == int(saat.simdi)


@pytest.mark.parametrize("hata, beklenen", [
    (socket.timeout("timed out"), "cevap vermiyor (zaman aşımı)"),
    (TimeoutError(), "cevap vermiyor (zaman aşımı)"),
    (ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused"),
     "bağlantıyı reddetti"),
    (OSError(errno.EHOSTUNREACH, "No route to host"), "ağda bulunamadı"),
    (OSError(errno.EHOSTDOWN, "Host is down"), "ağda bulunamadı"),
    (ConnectionResetError(errno.ECONNRESET, "reset"), "bağlantı koptu"),
    (RuntimeError("wiz hata: timed out waiting"),
     "cevap vermiyor (zaman aşımı)"),
    (RuntimeError("klima token'i tanimiyor (HTTP 401)\nikinci satir"),
     "klima token'i tanimiyor (HTTP 401)"),
    (ValueError(), "ValueError"),
    ("temizleyiciye ulaşılamadı", "temizleyiciye ulaşılamadı"),
    (None, None),
])
def test_hata_ozeti(hata, beklenen):
    assert saglik.hata_ozeti(hata) == beklenen


def test_hata_ozeti_uzun_metni_kisaltir():
    ozet = saglik.hata_ozeti(RuntimeError("x" * 500))
    assert len(ozet) == saglik.OZET_SINIRI and ozet.endswith("…")


def test_durumda_isletim_sistemi_hatasi_turkce_ozetlenir():
    s, takip, _, _ = _kur()
    s["sol"].patlar = socket.timeout("timed out")
    takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["hata"] == "timed out"                    # ham metin durur
    assert d["hata_ozeti"] == "cevap vermiyor (zaman aşımı)"


# --- bildirim ---

def test_ayni_turda_dusen_cihazlar_tek_bildirim():
    s, takip, mesajlar, _ = _kur(("sol", "sag", "klima"), esik=2)
    for surucu in s.values():
        surucu.patlar = True
    takip.kontrol_turu()
    assert mesajlar == []
    takip.kontrol_turu()
    assert len(mesajlar) == 1
    assert mesajlar[0].startswith("⚠️ 3 cihaz ulaşılamıyor: ")
    for ad in ("TV solu", "TV sağı", "Klima"):
        assert ad in mesajlar[0]
    takip.kontrol_turu()
    assert len(mesajlar) == 1                  # tekrar tekrar bildirilmez
    for surucu in s.values():
        surucu.patlar = False
    takip.kontrol_turu()
    takip.kontrol_turu()
    assert len(mesajlar) == 2
    assert mesajlar[1].startswith("✅ 3 cihaz yeniden bağlandı: ")


def test_tek_cihazin_bildirimi_eski_bicimde():
    s, takip, mesajlar, _ = _kur(("sol", "sag"), esik=1)
    s["sol"].patlar = True
    takip.kontrol_turu()
    s["sol"].patlar = False
    takip.kontrol_turu()
    assert mesajlar == ["⚠️ TV solu ulaşılamıyor: ulasilamiyor",
                        "✅ TV solu yeniden bağlandı"]


def test_bildirim_patlarsa_tur_bozulmaz(capsys):
    saat = Saat()
    surucu = SahteSurucu()
    surucu.patlar = True

    def patla(mesaj):
        raise RuntimeError("ntfy coktu")

    takip = saglik.SaglikTakibi({"sol": surucu}, CIHAZLAR, esik=1,
                                bildir=patla, saat=saat, sayac=saat)
    takip.kontrol_turu()
    assert takip.durum()["sol"]["kopuk"] is True
    assert "ntfy coktu" in capsys.readouterr().err


# --- zamanlama ---

def test_tik_yalniz_vakti_geleni_yoklar():
    s, takip, _, saat = _kur(("sol", "klima", "kahve"))
    assert sorted(takip.tik()) == ["kahve", "klima", "sol"]   # acilista hepsi
    assert takip.tik() == []
    saat.ilerle(59)
    assert takip.tik() == []
    saat.ilerle(1)
    assert takip.tik() == ["sol"]                  # yerel cihaz: 60 sn
    saat.ilerle(60)
    assert sorted(takip.tik()) == ["klima", "sol"]   # klima: 120 sn
    saat.ilerle(180)
    assert sorted(takip.tik()) == ["kahve", "klima", "sol"]  # bulut: 300 sn
    assert (s["sol"].cagri, s["klima"].cagri, s["kahve"].cagri) == (4, 3, 2)


def test_hata_veren_cihaz_hizli_yoklanir_kopus_iki_dakikadan_once():
    s, takip, mesajlar, saat = _kur()
    takip.tik()
    saat.ilerle(60)
    s["sol"].patlar = True
    baslangic = saat.simdi
    gecen = 0
    while not takip.durum()["sol"]["kopuk"]:
        takip.tik()
        saat.ilerle(saglik.TIK_SN)
        gecen = saat.simdi - baslangic
        assert gecen < 600
    assert gecen <= 2 * saglik.HIZLI_ARALIK_SN + 2 * saglik.TIK_SN
    assert len(mesajlar) == 1
    # kopuk olduktan sonra olagan araliga doner (cihazi/agi yormaz)
    onceki = s["sol"].cagri
    saat.ilerle(saglik.HIZLI_ARALIK_SN)
    takip.tik()
    assert s["sol"].cagri == onceki
    saat.ilerle(saglik.VARSAYILAN_ARALIK_SN)
    takip.tik()
    assert s["sol"].cagri == onceki + 1


def test_aralik_sn_surucuye_gore():
    assert saglik.aralik_sn({"surucu": "wiz"}) == 60
    assert saglik.aralik_sn({"surucu": "samsung_klima"}) == 120
    assert saglik.aralik_sn({"surucu": "smartthings"}) == 300
    # kahve makinesi saglik()'i onbellekten: olagan aralik
    assert saglik.aralik_sn({"surucu": "homeconnect_yerel"}) == 60
    assert saglik.aralik_sn(None) == 60


def test_baska_tur_surerken_tik_atlanir():
    s, takip, _, _ = _kur()
    iceride, birak = threading.Event(), threading.Event()

    def yavas_saglik():
        iceride.set()
        birak.wait(5)

    s["sol"].saglik = yavas_saglik
    is_parcasi = threading.Thread(target=takip.kontrol_turu, daemon=True)
    is_parcasi.start()
    assert iceride.wait(5)
    assert takip.tik() == []            # beklemez, yigilmaz
    assert takip.durum()["sol"]["durum"] == "bekliyor"   # durum() kilitlenmez
    birak.set()
    is_parcasi.join(5)
    assert takip.durum()["sol"]["durum"] == "tamam"


def test_dongu_hatadan_sonra_devam_eder(capsys):
    cagrilar = []
    yeter = threading.Event()

    class Takip:
        def tik(self):
            cagrilar.append(1)
            if len(cagrilar) == 1:
                raise RuntimeError("tur patladi")
            if len(cagrilar) >= 3:
                yeter.set()

    saglik.dongu_baslat(Takip(), tik_sn=0.001)
    assert yeter.wait(5)
    assert "tur patladi" in capsys.readouterr().err


# --- onariciyla ---

class SahteOnarici:
    def __init__(self):
        self.sonuclar, self.cagrilar = {}, []
        self.eski = set()

    def kos(self, kimlikler, zorla=False):
        self.cagrilar.append((list(kimlikler), zorla))
        return {k: dict({"hata": None, "istisna": None, "mesaj": "m"},
                        **self.sonuclar.get(k, {"durum": "tamam"}))
                for k in kimlikler}

    def eski_adresler(self):
        return set(self.eski)


def test_onarici_varsa_yoklamayi_o_yapar_zorla_iletilir():
    o = SahteOnarici()
    s, takip, _, _ = _kur(("sol", "sag"), onarici=o)
    takip.kontrol_turu()
    takip.kontrol_turu(["sag"], zorla=True)
    assert o.cagrilar == [(["sol", "sag"], False), (["sag"], True)]
    assert s["sol"].cagri == 0          # surucuye onarici gider, takip degil
    assert takip.onarim_var() is True
    assert takip.durum()["sol"]["durum"] == "tamam"


def test_kapali_tv_ariza_sayilmaz_bildirilmez():
    o = SahteOnarici()
    o.sonuclar["sol"] = {"durum": "kapali"}
    _, takip, mesajlar, saat = _kur(onarici=o, esik=1)
    takip.kontrol_turu()
    ilk = int(saat.simdi)
    saat.ilerle(3600)
    for _ in range(5):
        takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["kopuk"] is False and d["hata"] is None and mesajlar == []
    assert d["durum"] == "kapali" and d["ulasiliyor"] is False
    assert d["kopuk_baslangic"] == ilk and d["kopuk_sure_sn"] == 3600
    assert d["son_basari"] is None and d["ardisik_hata"] == 0
    o.sonuclar["sol"] = {"durum": "tamam"}
    takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["durum"] == "tamam" and d["kopuk_baslangic"] is None
    assert mesajlar == []


def test_onarilan_cihaz_bildirilir_ve_kaydi_durur():
    o = SahteOnarici()
    o.sonuclar["sol"] = {"durum": "kopuk", "hata": "ulasilamadi"}
    _, takip, mesajlar, saat = _kur(onarici=o, esik=2)
    takip.kontrol_turu()
    o.sonuclar["sol"] = {
        "durum": "onarildi", "eski_adres": "192.168.1.65",
        "yeni_adres": "192.168.1.75",
        "mesaj": "yeni adreste bulundu, adres güncellendi"}
    takip.kontrol_turu()
    an = int(saat.simdi)
    d = takip.durum()["sol"]
    assert d["durum"] == "tamam" and d["kopuk"] is False
    assert d["ulasiliyor"] is True and d["ardisik_hata"] == 0
    assert d["onarim"] == {"durum": "onarildi", "zaman": an,
                           "mesaj": "yeni adreste bulundu, adres güncellendi"}
    # esige ulasmadan onarildi: "ulasilamiyor" alarmi hic calmadi
    assert mesajlar == ["🔧 TV solu yeni adreste bulundu, adres güncellendi"]
    assert "192.168" not in str(takip.durum())      # /saglik'ta adres yok
    o.sonuclar["sol"] = {"durum": "tamam"}
    saat.ilerle(60)
    takip.kontrol_turu()
    assert takip.durum()["sol"]["onarim"]["durum"] == "onarildi"  # gecmis


def test_kopukken_onarilan_cihaz_icin_dondu_bildirimi_de_gider():
    o = SahteOnarici()
    o.sonuclar["sol"] = {"durum": "kopuk", "hata": "ulasilamadi"}
    _, takip, mesajlar, _ = _kur(onarici=o, esik=1)
    takip.kontrol_turu()
    o.sonuclar["sol"] = {"durum": "onarildi"}
    takip.kontrol_turu()
    assert [m[0] for m in mesajlar] == ["⚠", "✅", "🔧"]


def test_yanlis_cihaz_vurus_sayilmaz_uyari_olarak_durur_gecince_silinir():
    o = SahteOnarici()
    o.sonuclar["sol"] = {"durum": "yanlis_cihaz",
                         "mesaj": "bu adreste başka bir cihaz cevap veriyor"}
    _, takip, mesajlar, _ = _kur(onarici=o, esik=1)
    takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["kopuk"] is False and mesajlar == []
    assert d["durum"] == "yanlis_cihaz" and d["ulasiliyor"] is True
    assert d["onarim"]["durum"] == "yanlis_cihaz"
    o.sonuclar["sol"] = {"durum": "tamam"}
    takip.kontrol_turu()
    assert takip.durum()["sol"]["onarim"] is None


@pytest.mark.parametrize("durum", ["kimlik_yok", "belirsiz", "ariza"])
def test_onarilamayan_durumlar_hata_sayilir(durum):
    o = SahteOnarici()
    o.sonuclar["sol"] = {"durum": durum, "hata": "ulasilamadi",
                         "mesaj": "aciklama"}
    _, takip, mesajlar, _ = _kur(onarici=o, esik=2)
    takip.kontrol_turu()
    takip.kontrol_turu()
    d = takip.durum()["sol"]
    assert d["kopuk"] is True and d["hata"] == "ulasilamadi"
    assert len(mesajlar) == 1
    if durum == "ariza":
        assert d["onarim"] is None
    else:
        assert d["onarim"]["durum"] == durum
        assert d["onarim"]["mesaj"] == "aciklama"


def test_bu_makine_agda_degilken_cihaz_durumu_degismez():
    o = SahteOnarici()
    _, takip, mesajlar, saat = _kur(onarici=o, esik=1)
    takip.kontrol_turu()
    onceki = takip.durum()["sol"]
    o.sonuclar["sol"] = {"durum": "ag_yok", "hata": "ulasilamadi"}
    saat.ilerle(60)
    for _ in range(5):
        takip.kontrol_turu()
    simdiki = takip.durum()["sol"]
    # vurus yok, alarm yok; yalniz etiket degisir ("calisiyor" gorunmesin)
    assert simdiki == dict(onceki, durum="ag_yok", ulasiliyor=None)
    assert simdiki["kopuk"] is False and simdiki["ardisik_hata"] == 0
    assert mesajlar == []
    # ag gelince hemen yeniden yoklansin diye kisa aralik
    saat.ilerle(saglik.HIZLI_ARALIK_SN)
    assert takip.tik() == ["sol"]


def test_eski_adresler_onaricidan():
    o = SahteOnarici()
    o.eski = {"192.168.1.65"}
    _, takip, _, _ = _kur(onarici=o)
    assert takip.eski_adresler() == {"192.168.1.65"}
    _, onaricisiz, _, _ = _kur()
    assert onaricisiz.eski_adresler() == set()
    assert onaricisiz.onarim_var() is False


# --- elle baslatilan tur ---

def test_elle_tur_tek_seferde_bir_tane():
    bekleyen = []
    o = SahteOnarici()
    o.sonuclar["sol"] = {"durum": "onarildi", "eski_adres": "192.168.1.65",
                         "yeni_adres": "192.168.1.75"}
    _, takip, _, saat = _kur(("sol", "sag"), onarici=o,
                             arkada=bekleyen.append)
    assert takip.elle_durum() == {"calisiyor": False, "baslangic": None,
                                  "son": None}
    assert takip.elle_baslat() is True
    basladi = int(saat.simdi)
    assert takip.elle_baslat() is False          # suruyor: yenisi baslamaz
    assert takip.elle_baslat() is False
    assert len(bekleyen) == 1
    assert takip.elle_durum() == {"calisiyor": True, "baslangic": basladi,
                                  "son": None}
    saat.ilerle(12.34)
    bekleyen.pop()()                             # tur simdi kosuyor
    d = takip.elle_durum()
    assert d["calisiyor"] is False
    assert d["son"]["baslangic"] == basladi     # dugmeye basilan an
    assert d["son"]["bitis"] == basladi + 12
    assert d["son"]["sure_sn"] == 12.3
    assert d["son"]["hata"] is None
    assert set(d["son"]["cihazlar"]) == {"sol", "sag"}
    assert d["son"]["cihazlar"]["sol"]["yeni_adres"] == "192.168.1.75"
    assert o.cagrilar == [(["sol", "sag"], True)]      # zorla
    assert takip.durum()["sol"]["onarim"]["durum"] == "onarildi"
    assert takip.elle_baslat() is True           # bitti: yenisi baslayabilir


def test_elle_tur_onaricisiz_duz_yoklama_yapar():
    s, takip, _, _ = _kur(("sol", "sag"), arkada=lambda islev: islev())
    s["sag"].patlar = True
    assert takip.elle_baslat() is True
    cihazlar = takip.elle_durum()["son"]["cihazlar"]
    assert cihazlar["sol"]["durum"] == "tamam"
    assert cihazlar["sag"]["durum"] == "kopuk"
    assert "ulasilamiyor" in cihazlar["sag"]["hata"]


def test_elle_tur_patlarsa_calisiyor_takilmaz(capsys):
    o = SahteOnarici()

    def patla(kimlikler, zorla=False):
        raise RuntimeError("motor coktu")

    o.kos = patla
    _, takip, _, _ = _kur(onarici=o, arkada=lambda islev: islev())
    assert takip.elle_baslat() is True
    d = takip.elle_durum()
    assert d["calisiyor"] is False
    assert d["son"]["hata"] == "kontrol turu tamamlanamadı"
    assert d["son"]["cihazlar"] == {}
    assert "motor coktu" in capsys.readouterr().err
    assert takip.elle_baslat() is True


def test_elle_tur_baslatilamazsa_calisiyor_takilmaz():
    def baslatamaz(islev):
        raise RuntimeError("is parcacigi acilamadi")

    _, takip, _, _ = _kur(arkada=baslatamaz)
    with pytest.raises(RuntimeError):
        takip.elle_baslat()
    assert takip.elle_durum()["calisiyor"] is False


def test_elle_tur_gercek_is_parcaciginda():
    _, takip, _, _ = _kur()
    takip_varsayilan = saglik.SaglikTakibi({"sol": SahteSurucu()}, CIHAZLAR)
    assert takip_varsayilan.elle_baslat() is True
    for _ in range(500):
        if takip_varsayilan.elle_durum()["son"] is not None:
            break
        threading.Event().wait(0.01)
    assert takip_varsayilan.elle_durum()["son"]["cihazlar"]["sol"]["durum"] \
        == "tamam"
