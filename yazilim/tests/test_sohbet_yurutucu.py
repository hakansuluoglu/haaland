import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sohbet import yurutucu


class SahteCalici:
    def __init__(self):
        self.soylenenler = []
        self.kuyruk = []
        self.kesildi = False

    def tur_baslat(self):
        self.soylenenler = []
        self.kesildi = False

    def soyle(self, cumle):
        self.kuyruk.append(cumle)
        if not self.kesildi:
            self.soylenenler.append(cumle)

    def kes(self):
        self.kesildi = True

    def mesgul(self):
        return False

    def bekle(self):
        pass


class SahteBeyin:
    """konus() cumleleri hemen verir; engel verilirse iptale kadar bekler."""

    def __init__(self, cumleler=("Hav hav!",), kapat=False, engel=None,
                 patla=False):
        self.cumleler = list(cumleler)
        self.kapat = kapat
        self.engel = engel
        self.patla = patla
        self.gelen_mesajlar = None
        self.ozet_cagri = 0

    def konus(self, mesajlar, cumle_ver, iptal=None):
        if self.patla:
            raise RuntimeError("internet yok")
        self.gelen_mesajlar = list(mesajlar)
        for c in self.cumleler:
            cumle_ver(c)
        if self.engel is not None:
            self.engel.wait(timeout=5)
        kesildi = iptal is not None and iptal.is_set()
        return {"metin": " ".join(self.cumleler), "kapat": self.kapat,
                "iptal": kesildi}

    def ozetle(self, mesajlar):
        self.ozet_cagri += 1
        return "özet"


def bekle_bitsin(y):
    for _ in range(200):
        if not y.mesgul():
            return
        time.sleep(0.01)
    raise AssertionError("yurutucu bitmedi")


def kur(beyin, arsiv=None, selam=None, hata=None):
    return yurutucu.SohbetYurutucu(
        beyin, SahteCalici(),
        arsivle=(arsiv.append if arsiv is not None else lambda k: None),
        selam_ver=selam, hata_ver=hata)


class GecCalanCalici(SahteCalici):
    """Gercek calici gibi: soyle() cumleyi KUYRUGA atar, cumle ancak
    bekle() donunce gercekten calinmis sayilir (soylenenler'e gecer)."""

    def soyle(self, cumle):
        self.kuyruk.append(cumle)

    def bekle(self):
        if not self.kesildi:
            self.soylenenler.extend(self.kuyruk)
        self.kuyruk = []


def test_gecmis_calma_bitmeden_yazilmaz():
    # _konus() soylenenler'i calici.bekle() DONDUKTEN sonra okumali; bekle()
    # cagrisi silinir ya da once okunursa cumleler henuz kuyrukta olur ve
    # gecmis/arsiv bos kalir.
    arsiv = []
    y = yurutucu.SohbetYurutucu(
        SahteBeyin(cumleler=("Hav!", "Nasılsın?")), GecCalanCalici(),
        arsivle=arsiv.append)
    y.baslat()
    y.cevapla("selam haaland")
    bekle_bitsin(y)
    assert y.oturum.mesajlar()[-1]["content"] == "Hav! Nasılsın?"
    assert [k["kim"] for k in arsiv if k["kim"] != "sistem"] == [
        "kullanici", "haaland"]


def test_baslat_oturum_acar_ve_selam_verir():
    selamlar = []
    y = kur(SahteBeyin(), selam=lambda: selamlar.append("efendim"))
    assert not y.acik_mi()
    y.baslat()
    assert y.acik_mi()
    assert selamlar == ["efendim"]


def test_cevapla_gecmise_ve_arsive_yazar():
    arsiv = []
    b = SahteBeyin(cumleler=("Hav!", "Nasılsın?"))
    y = kur(b, arsiv=arsiv)
    y.baslat()
    y.cevapla("selam haaland")
    bekle_bitsin(y)
    roller = [m["role"] for m in y.oturum.mesajlar()]
    assert roller == ["user", "assistant"]
    assert y.oturum.mesajlar()[1]["content"] == "Hav! Nasılsın?"
    assert b.gelen_mesajlar == [{"role": "user", "content": "selam haaland"}]
    # arsiv tam dokumdur: oturum acilisi da "sistem" kaydi olarak dusulur,
    # konusma siralamasi icin sistem kayitlarini eleyip bakariz.
    kimler = [k["kim"] for k in arsiv if k["kim"] != "sistem"]
    assert kimler == ["kullanici", "haaland"]
    assert arsiv[0] == {"kim": "sistem", "olay": "oturum acildi"}


def test_kes_soyleneni_ve_kesildi_notunu_yazar():
    engel = threading.Event()
    b = SahteBeyin(cumleler=("Birinci cümle.",), engel=engel)
    y = kur(b)
    y.baslat()
    y.cevapla("anlat bakalım")
    for _ in range(200):           # ilk cumle verilene kadar bekle
        if y._calici.soylenenler:
            break
        time.sleep(0.01)
    # kes() akan beyni bekler (join); engeli once acip beynin donmesini
    # saglariz, yoksa test kes()'in 5 sn join zamanasimina takilir.
    kesildi = threading.Thread(target=y.kes, daemon=True)
    kesildi.start()
    engel.set()
    kesildi.join(timeout=5)
    assert not kesildi.is_alive()
    bekle_bitsin(y)
    son = y.oturum.mesajlar()[-1]["content"]
    assert son == "Birinci cümle. [sözü kesildi]"


def test_kapat_istendi_beyinden_gelir():
    y = kur(SahteBeyin(kapat=True))
    y.baslat()
    y.cevapla("görüşürüz")
    bekle_bitsin(y)
    assert y.kapat_istendi() is True


def test_beyin_patlarsa_hata_ver_cagirilir_oturum_yasar():
    hatalar = []
    y = kur(SahteBeyin(patla=True), hata=lambda: hatalar.append("yorgun"))
    y.baslat()
    y.cevapla("selam")
    bekle_bitsin(y)
    assert hatalar == ["yorgun"]
    assert y.acik_mi()  # komutlar calismaya devam eder, oturum kapanmaz


def test_bitir_ozetler_ve_oturumu_kapatir():
    b = SahteBeyin()
    y = kur(b)
    y.baslat()
    y.cevapla("bitkilerim var")
    bekle_bitsin(y)
    y.bitir()
    assert b.ozet_cagri == 1
    assert not y.acik_mi()


def test_bitir_ozet_patlasa_da_oturumu_kapatir():
    b = SahteBeyin()
    b.ozetle = lambda m: (_ for _ in ()).throw(RuntimeError("ag yok"))
    y = kur(b)
    y.baslat()
    y.bitir()
    assert not y.acik_mi()


def test_arac_mesajlari_gecmise_soylenen_cumleden_once_yazilir():
    ara = [{"role": "assistant", "content": [{"type": "tool_use", "id": "t1",
                                              "name": "ev_kontrol", "input": {}}]},
           {"role": "user", "content": [{"type": "tool_result",
                                         "tool_use_id": "t1", "content": "tamam"}]}]

    class AracliBeyin(SahteBeyin):
        def konus(self, mesajlar, cumle_ver, iptal=None):
            sonuc = super().konus(mesajlar, cumle_ver, iptal)
            sonuc["ara"] = ara
            return sonuc

    calici = SahteCalici()
    y = yurutucu.SohbetYurutucu(AracliBeyin(cumleler=("Plex açıldı.",)), calici,
                                arsivle=lambda kayit: None)
    y.baslat()
    y.cevapla("plex aç")
    y._is.join(timeout=2)
    assert y.oturum.mesajlar() == [
        {"role": "user", "content": "plex aç"}, ara[0], ara[1],
        {"role": "assistant", "content": "Plex açıldı."}]


def test_bana_soylenmeyen_cumle_gecmise_girmez_cevap_verilmez():
    from sohbet import oturum as oturum_modulu, yurutucu

    class Beyin:
        def konus(self, mesajlar, cumle_ver, iptal=None):
            return {"metin": "", "kapat": False, "iptal": False, "ara": [],
                    "yoksay": True}

        def ozetle(self, mesajlar):
            return ""

    class Calici:
        def __init__(self):
            self.soylenenler = []

        def tur_baslat(self):
            self.soylenenler = []

        def soyle(self, cumle):
            self.soylenenler.append(cumle)

        def bekle(self):
            pass

        def mesgul(self):
            return False

        def kes(self):
            pass

    arsiv = []
    y = yurutucu.SohbetYurutucu(Beyin(), Calici(), arsivle=arsiv.append,
                                oturum_kur=oturum_modulu.Oturum)
    y.baslat(selam=False)
    y.cevapla("Rusya'da daha ünlü gibi ya.")
    y._is.join(timeout=2)
    assert y.oturum.mesajlar() == []                     # gecmis temiz
    assert not y.soru_soruldu()                          # devam turu acilmaz
    assert arsiv[-1]["olay"].startswith("bana soylenmedi")
    assert y.yok_sayildi() is True                       # bir kez okunur
    assert y.yok_sayildi() is False


# --- tur basina calici (telefon: cumleler toplanir, hicbir sey calmaz) ---

def test_tur_calicisi_verilirse_cumleler_ona_gider_ve_bekle_doner():
    varsayilan = SahteCalici()
    y = yurutucu.SohbetYurutucu(SahteBeyin(cumleler=("Hav!", "Nasılsın?")),
                                varsayilan, arsivle=lambda k: None)
    y.baslat(selam=False)
    toplayan = SahteCalici()
    y.cevapla("selam", calici=toplayan)
    assert y.bekle(5) is True
    assert toplayan.soylenenler == ["Hav!", "Nasılsın?"]
    assert varsayilan.kuyruk == []
    assert y.son_tur == {"metin": "Hav! Nasılsın?", "kapat": False}
    assert y.oturum.mesajlar()[-1]["content"] == "Hav! Nasılsın?"
    assert y.soru_soruldu() is True
    # sonraki tur yine varsayilan caliciyla
    y.cevapla("tekrar")
    bekle_bitsin(y)
    assert varsayilan.soylenenler == ["Hav!", "Nasılsın?"]


def test_tur_calicisinda_beyin_patlarsa_hazir_ses_calinmaz():
    hatalar = []
    y = kur(SahteBeyin(patla=True), hata=lambda: hatalar.append("yorgun"))
    y.baslat(selam=False)
    y.cevapla("selam", calici=SahteCalici())
    assert y.bekle(5) is True
    assert hatalar == []
    assert y.son_tur == {"hata": True}


def test_tur_calicisinda_yok_sayma_son_turda():
    class BanaDegil(SahteBeyin):
        def konus(self, mesajlar, cumle_ver, iptal=None):
            return {"metin": "", "kapat": False, "iptal": False, "ara": [],
                    "yoksay": True}

    y = kur(BanaDegil())
    y.baslat(selam=False)
    y.cevapla("dizideki replik", calici=SahteCalici())
    assert y.bekle(5) is True
    assert y.son_tur == {"yoksay": True}
    assert y.yok_sayildi() is True


def test_bekle_zaman_asiminda_false():
    engel = threading.Event()
    y = kur(SahteBeyin(engel=engel))
    y.baslat(selam=False)
    y.cevapla("uzun anlat", calici=SahteCalici())
    assert y.bekle(0.05) is False
    engel.set()
    assert y.bekle(5) is True


def test_tur_is_parcacigi_cevaplayanin_baglamini_tasir():
    """Ev halkinin telefon turu: kisit (ev_koprusu.DUZEY) Claude'un arac
    cagrilarina da gecer ve cagiran baglami sifirlasa da tur boyunca
    kalir (zaman asiminda gec gelen arac cagrisi da kisitli)."""
    import contextvars
    degisken = contextvars.ContextVar("deneme", default=None)
    gorulen = []
    engel = threading.Event()

    class Bakan(SahteBeyin):
        def konus(self, mesajlar, cumle_ver, iptal=None):
            engel.wait(5)
            gorulen.append(degisken.get())
            return super().konus(mesajlar, cumle_ver, iptal)

    y = kur(Bakan())
    y.baslat(selam=False)
    jeton = degisken.set("ev_halki")
    y.cevapla("kamerayi ac", calici=SahteCalici())
    degisken.reset(jeton)
    engel.set()
    assert y.bekle(5)
    y.cevapla("ikinci tur")
    bekle_bitsin(y)
    assert gorulen == ["ev_halki", None]
