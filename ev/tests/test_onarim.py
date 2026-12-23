"""Adres onarimi motoru — tamami sahte dunyada: sahte ag (komsu tablosu,
supurme, kapi), sahte marka stratejisi, sahte surucu. Gercek aga cikilmaz,
gercek `arp` calismaz, gercek dosyaya yazilmaz."""
import pytest

from ev import ag as ag_, onarim, surucu

BENIM = "192.168.1.50"
MAC_A, MAC_B, MAC_C = "00005e005391", "00005e005333", "00005e0053d4"


class Dunya:
    """Agdaki cihazlar: adres -> {"tur", "kimlik", "mac", "kapilar",
    "saglikli"}. Sahte ag, strateji ve surucu hep buraya bakar."""

    def __init__(self, **cihazlar):
        self.cihazlar = {adres.replace("_", "."): dict(c)
                         for adres, c in cihazlar.items()}
        self.tablo_ek = {}          # komsu tablosuna elle eklenen (bayat) kayit
        self.supurmeler = 0
        self.kesif_acik = True
        self.yoklananlar = []
        self.kesifler = 0
        self.supurunce = None       # supurmede tabloya dusecek cihazlar

    def koy(self, adres, tur="lamba", kimlik=None, mac=None, kapilar=(),
            saglikli=True, tabloda=True):
        self.cihazlar[adres] = {"tur": tur, "kimlik": kimlik, "mac": mac,
                                "kapilar": tuple(kapilar),
                                "saglikli": saglikli, "tabloda": tabloda}

    def tasi(self, eski, yeni, tabloda=True):
        self.cihazlar[yeni] = dict(self.cihazlar.pop(eski), tabloda=tabloda)

    def tablo(self):
        tablo = {a: c["mac"] for a, c in self.cihazlar.items()
                 if c.get("mac") and c.get("tabloda", True)}
        tablo.update(self.tablo_ek)
        return tablo

    def supur(self, benim):
        self.supurmeler += 1
        for c in self.cihazlar.values():
            c["tabloda"] = True

    def kapi_dene(self, adres, kapi):
        return kapi in self.cihazlar.get(adres, {}).get("kapilar", ())

    def ag(self, benim=BENIM, saat=None):
        # Butun dikisler sahte: bu ag nesnesiyle kurulan hicbir sey gercek
        # `route` / `arp` calistiramaz, gercek paket gonderemez.
        nesne = ag_.Ag(benim_bul=lambda: benim, tablo_oku=self.tablo,
                       supurucu=self.supur, kapi_dene=self.kapi_dene,
                       saat=saat or (lambda: 0.0),
                       gecit_bul=lambda: self.gecit, durtucu=self.durt)
        return nesne

    gecit = None            # varsayilan ag gecidi (yok: ev agi okunamaz)

    def durt(self, adres):
        self.durtmeler = getattr(self, "durtmeler", []) + [adres]
        if adres in self.cihazlar:
            self.cihazlar[adres]["tabloda"] = True


class SahteStrateji(onarim.Strateji):
    """Protokol kimligi "kimlik" alaninda duran uydurma marka."""
    ALAN = "kimlik"
    ETIKET = "sahte kimlik"

    def __init__(self, dunya, tur="lamba", sessiz=False, alan="kimlik",
                 kapi=None):
        self.dunya, self.tur = dunya, tur
        self.SESSIZ, self.ALAN, self._kapi = sessiz, alan, kapi

    def yokla(self, cihaz, adres, ag):
        self.dunya.yoklananlar.append(adres)
        c = self.dunya.cihazlar.get(adres)
        if c is None or c["tur"] != self.tur:
            return False, None
        return True, c.get("kimlik")

    def tara(self):
        self.dunya.kesifler += 1
        if not self.dunya.kesif_acik:
            return []
        return [(a, c.get("kimlik")) for a, c in self.dunya.cihazlar.items()
                if c["tur"] == self.tur]

    def kapi(self, cihaz):
        return self._kapi

    def ek_alanlar(self, cihaz, eski_adres):
        return ({"token_adi": "tok_" + eski_adres}
                if cihaz.get("ek_ister") else {})


class SahteSurucu:
    """saglik(): kayitli adreste ayni turden, saglikli bir cihaz varsa
    gecer. sessiz=True: ulasilamayan cihaz hata sayilmaz (TV gibi)."""

    def __init__(self, cihaz, dunya, tur="lamba", sessiz=False):
        self.cihaz, self.dunya, self.tur, self.sessiz = (cihaz, dunya, tur,
                                                        sessiz)
        self.saglik_adresleri = []

    def saglik(self):
        self.saglik_adresleri.append(self.cihaz.get("adres"))
        c = self.dunya.cihazlar.get(self.cihaz.get("adres"))
        if c is None or c["tur"] != self.tur:
            if self.sessiz:
                return surucu.KAPALI    # webos / cast gibi: hata degil
            raise OSError("ulasilamadi")
        if not c.get("saglikli", True):
            raise RuntimeError("token reddedildi")


class SahteKalici:
    def __init__(self, patlar=False):
        self.yazilan, self.patlar = [], patlar

    def adres_yaz(self, kimlik, yeni):
        if self.patlar:
            raise OSError("disk dolu")
        self.yazilan.append(("adres", kimlik, yeni))

    def alan_yaz(self, kimlik, alan, deger):
        if self.patlar:
            raise OSError("disk dolu")
        self.yazilan.append(("alan", kimlik, alan, deger))


def kur(dunya, cihazlar, sessiz=(), strateji=None, kalici=None, saat=None,
        benim=BENIM, **strateji_secenekleri):
    for c in cihazlar.values():
        c.setdefault("surucu", "sahte")
    suruculer = {k: SahteSurucu(c, dunya, sessiz=k in sessiz)
                 for k, c in cihazlar.items()}
    stratejiler = {"sahte": strateji or SahteStrateji(
        dunya, sessiz=bool(sessiz), **strateji_secenekleri)}
    degisen = []
    saat = saat or (lambda: 0.0)
    o = onarim.Onarici(cihazlar, suruculer, ag=dunya.ag(benim, saat),
                       kalici=kalici, stratejiler=stratejiler,
                       degisince=degisen.append, saat=saat)
    return o, suruculer, degisen


# --- yerinde olan cihaz ---

def test_saglikli_cihaz_kimligi_tutuyorsa_tamam_ve_ag_taranmaz():
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="aaa", mac=MAC_A)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa",
                        "mac": "00:00:5e:00:53:91"}}
    kalici = SahteKalici()
    o, _, degisen = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos()["sol"]
    assert sonuc["durum"] == onarim.TAMAM and sonuc["cevap"] is True
    assert "doğrulandı" in sonuc["mesaj"]
    assert sonuc["kimlik_var"] is True and sonuc["onarilabilir"] is True
    assert sonuc["kimlik_turu"] == "sahte kimlik"
    assert dunya.kesifler == 0 and dunya.supurmeler == 0
    assert degisen == [] and kalici.yazilan == []


def test_saglikli_cihazin_kimligi_her_turda_yeniden_sinanmaz():
    simdi = [0.0]
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="aaa")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar, saat=lambda: simdi[0])
    o.kos()
    assert dunya.yoklananlar == ["192.168.1.65"]
    simdi[0] += 60
    assert o.kos()["sol"]["durum"] == onarim.TAMAM
    assert dunya.yoklananlar == ["192.168.1.65"]          # fazladan trafik yok
    simdi[0] += onarim.DOGRULAMA_ARALIGI_SN
    o.kos()
    assert len(dunya.yoklananlar) == 2                   # suresi gelince
    o.kos(zorla=True)
    assert len(dunya.yoklananlar) == 3                   # elle: hemen


def test_agda_ama_surucu_hata_veriyorsa_ariza_ve_adres_degismez():
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="aaa", saglikli=False)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, degisen = kur(dunya, cihazlar)
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.ARIZA and sonuc["cevap"] is True
    assert "token reddedildi" in sonuc["hata"]
    assert cihazlar["sol"]["adres"] == "192.168.1.65" and degisen == []
    assert dunya.kesifler == 0


def test_surucu_calisiyor_ama_kimlik_yoklamasi_cevapsizsa_tamam():
    """Kimlik yoklama ucu bu cihazda calismiyor olabilir (gercek cihazla
    denenmedi): surucu saglikliysa cihaz yerindedir, ag TARANMAZ."""
    dunya = Dunya()
    dunya.koy("192.168.1.65", tur="baska_protokol", kimlik="aaa")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, suruculer, _ = kur(dunya, cihazlar)
    suruculer["sol"].tur = "baska_protokol"     # surucu kendi yolundan ulasir
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.TAMAM
    assert "doğrulanamadı" in sonuc["mesaj"]
    assert dunya.kesifler == 0


# --- tasinan cihaz ---

def test_tasinan_cihaz_kesifle_bulunur_ve_kayit_cevrilir():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa", mac=MAC_A)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa",
                        "ad": "TV solu"}}
    kalici = SahteKalici()
    o, suruculer, degisen = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.ONARILDI
    assert (sonuc["eski_adres"], sonuc["yeni_adres"]) == (
        "192.168.1.65", "192.168.1.75")
    assert sonuc["cevap"] is True and sonuc["hata"] is None
    assert sonuc["kalici"] is True
    # calisan surucu yeni adresi goruyor (ayni sozluk), yeni adreste sinandi
    assert cihazlar["sol"]["adres"] == "192.168.1.75"
    assert suruculer["sol"].saglik_adresleri[-1] == "192.168.1.75"
    assert kalici.yazilan == [("adres", "sol", "192.168.1.75")]
    assert degisen == ["sol"]
    assert o.eski_adresler() == {"192.168.1.65"}
    assert dunya.supurmeler == 0          # ucuz yol yetti
    # mesajda adres/kimlik yok (panele gider)
    assert "192.168" not in sonuc["mesaj"] and "aaa" not in sonuc["mesaj"]


def test_tek_hickirikta_ag_taranmaz_ikincide_taranir():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar)
    ilk = o.kos()["sol"]
    assert ilk["durum"] == onarim.KOPUK and "birazdan" in ilk["mesaj"]
    assert dunya.kesifler == 0 and cihazlar["sol"]["adres"] == "192.168.1.65"
    assert o.kos()["sol"]["durum"] == onarim.ONARILDI
    assert dunya.kesifler == 1


def test_bulunamayan_cihaz_seyrelen_araliklarla_aranir():
    simdi = [0.0]
    dunya = Dunya()
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar, saat=lambda: simdi[0])
    o.kos()
    o.kos()                                   # 2. vurus: ilk arama
    assert dunya.kesifler == 1
    aralar = []
    for _ in range(4):
        onceki = dunya.kesifler
        gecen = 0
        while dunya.kesifler == onceki:
            simdi[0] += 30
            gecen += 30
            o.kos()
        aralar.append(gecen)
    assert aralar == list(onarim.ARAMA_ARALIKLARI_SN)


def test_bulunamayan_cihaz_kopuk_der_ve_adrese_dokunmaz():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="bbb", mac=MAC_B)    # baska bir lamba
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa",
                        "mac": MAC_A}}
    kalici = SahteKalici()
    o, _, degisen = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.KOPUK and sonuc["cevap"] is False
    assert "bulunamadı" in sonuc["mesaj"] and "ulasilamadi" in sonuc["hata"]
    assert cihazlar["sol"]["adres"] == "192.168.1.65"
    assert kalici.yazilan == [] and degisen == []


def test_ayni_turden_baska_cihaza_asla_cevrilmez():
    """Tur/ad/model benzerligi yetmez: kimlik birebir tutmali."""
    dunya = Dunya()
    for son, kimlik in ((20, "aab"), (21, "AAA "), (22, "aa"), (23, None)):
        dunya.koy("192.168.1.%d" % son, kimlik=kimlik)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar)
    assert o.kos(zorla=True)["sol"]["durum"] == onarim.KOPUK
    assert cihazlar["sol"]["adres"] == "192.168.1.65"


def test_adres_degis_tokusu_iki_kayit_da_duzelir():
    """Iki lamba adres degistirmis: ikisi de cevap veriyor (saglik yesil)
    ama komutlar yanlis lambaya gidiyor."""
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="bbb", mac=MAC_B)
    dunya.koy("192.168.1.67", kimlik="aaa", mac=MAC_A)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"},
                "sag": {"adres": "192.168.1.67", "kimlik": "bbb"}}
    o, _, degisen = kur(dunya, cihazlar)
    sonuc = o.kos(zorla=True)
    assert sonuc["sol"]["durum"] == sonuc["sag"]["durum"] == onarim.ONARILDI
    assert cihazlar["sol"]["adres"] == "192.168.1.67"
    assert cihazlar["sag"]["adres"] == "192.168.1.65"
    assert degisen == ["sol", "sag"]
    assert dunya.kesifler == 1            # iki kayit icin tek yayin


def test_adreste_baska_cihaz_var_kendisi_yoksa_yanlis_cihaz_der():
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="bbb")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar)
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.YANLIS_CIHAZ
    assert "başka bir cihaz" in sonuc["mesaj"]
    assert cihazlar["sol"]["adres"] == "192.168.1.65"


# --- MAC / komsu tablosu ---

def test_mac_ile_bulunur_kesif_cevap_vermese_de():
    dunya = Dunya()
    dunya.kesif_acik = False
    dunya.koy("192.168.1.51", kimlik=None, mac=MAC_A)
    cihazlar = {"tv": {"adres": "192.168.1.56",
                       "mac": ["00:00:5e:00:53:91", "00:00:5e:00:53:e3"]}}
    o, _, _ = kur(dunya, cihazlar, alan=None)
    sonuc = o.kos(zorla=True)["tv"]
    assert sonuc["durum"] == onarim.ONARILDI
    assert cihazlar["tv"]["adres"] == "192.168.1.51"
    assert dunya.supurmeler == 0          # tabloda zaten gorunuyordu


def test_tabloda_yoksa_supurulur_sonra_bulunur():
    dunya = Dunya()
    dunya.kesif_acik = False
    dunya.koy("192.168.1.51", mac=MAC_A, tabloda=False)
    cihazlar = {"tv": {"adres": "192.168.1.56", "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar, alan=None)
    assert o.kos(zorla=True)["tv"]["durum"] == onarim.ONARILDI
    assert dunya.supurmeler == 1


def test_bayat_tablo_kaydi_tek_basina_yetmez():
    """Tablo "bu MAC su adreste" diyor ama orada cihaz cevap vermiyor:
    kayit o adrese CEVRILMEZ."""
    dunya = Dunya()
    dunya.tablo_ek["192.168.1.51"] = MAC_A
    cihazlar = {"tv": {"adres": "192.168.1.56", "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar, alan=None)
    assert o.kos(zorla=True)["tv"]["durum"] == onarim.KOPUK
    assert cihazlar["tv"]["adres"] == "192.168.1.56"
    assert "192.168.1.51" in dunya.yoklananlar     # denendi, tutmadi


def test_kesif_adayinin_maci_tutmuyorsa_cevrilmez():
    """Protokol kimligi olmayan marka (TV): kesif adayi cevap veriyor ama
    MAC'i baska — baska bir TV."""
    dunya = Dunya()
    dunya.koy("192.168.1.51", mac=MAC_B)
    cihazlar = {"tv": {"adres": "192.168.1.56", "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar, alan=None)
    assert o.kos(zorla=True)["tv"]["durum"] == onarim.KOPUK
    assert cihazlar["tv"]["adres"] == "192.168.1.56"


def test_protokol_kimligi_tutmuyorsa_mac_tutsa_da_cevrilmez():
    dunya = Dunya()
    dunya.koy("192.168.1.51", kimlik="bbb", mac=MAC_A)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa",
                        "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar)
    assert o.kos(zorla=True)["sol"]["durum"] == onarim.KOPUK
    assert cihazlar["sol"]["adres"] == "192.168.1.65"


def test_arka_planda_supurme_seyrek():
    simdi = [0.0]
    dunya = Dunya()
    dunya.kesif_acik = False
    cihazlar = {"tv": {"adres": "192.168.1.56", "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar, alan=None, saat=lambda: simdi[0])
    for _ in range(40):                 # 20 dakika, 30 sn'de bir tur
        o.kos()
        simdi[0] += 30
    assert 1 <= dunya.supurmeler <= 3


# --- belirsizlik / kimliksizlik ---

def test_iki_aday_tutarsa_hicbir_sey_degismez():
    dunya = Dunya()
    dunya.koy("192.168.1.74", kimlik="aaa")
    dunya.koy("192.168.1.21", kimlik="aaa")
    cihazlar = {"klima": {"adres": "192.168.1.64", "kimlik": "aaa"}}
    kalici = SahteKalici()
    o, _, degisen = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos(zorla=True)["klima"]
    assert sonuc["durum"] == onarim.BELIRSIZ
    assert cihazlar["klima"]["adres"] == "192.168.1.64"
    assert kalici.yazilan == [] and degisen == []


def test_kimligi_olmayan_cihaz_aranmaz():
    dunya = Dunya()
    dunya.koy("192.168.1.74", kimlik="aaa", mac=MAC_A)
    cihazlar = {"x": {"adres": "192.168.1.64"}}
    o, _, _ = kur(dunya, cihazlar)
    sonuc = o.kos(zorla=True)["x"]
    assert sonuc["durum"] == onarim.KIMLIK_YOK
    assert sonuc["kimlik_var"] is False
    assert "kimliği kayıtlı olmadığı" in sonuc["mesaj"]
    assert dunya.kesifler == 0 and dunya.supurmeler == 0
    assert cihazlar["x"]["adres"] == "192.168.1.64"


# --- kimlik ogrenme ---

def test_saglikli_cihazin_kimligi_bir_kez_ogrenilir():
    dunya = Dunya()
    dunya.koy("192.168.1.72", kimlik="udn-1", mac=MAC_C)
    cihazlar = {"soundbar": {"adres": "192.168.1.72"}}
    kalici = SahteKalici()
    o, _, _ = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos()["soundbar"]
    assert sonuc["durum"] == onarim.TAMAM
    assert sonuc["ogrenilen"] == ["ag_mac", "kimlik"]
    assert sonuc["kimlik_var"] is True
    assert cihazlar["soundbar"]["kimlik"] == "udn-1"
    assert cihazlar["soundbar"]["ag_mac"] == "00:00:5e:00:53:d4"
    assert sorted(kalici.yazilan) == [
        ("alan", "soundbar", "ag_mac", "00:00:5e:00:53:d4"),
        ("alan", "soundbar", "kimlik", "udn-1")]
    kalici.yazilan.clear()
    assert o.kos(zorla=True)["soundbar"]["ogrenilen"] == []
    assert kalici.yazilan == []


def test_yer_tutucu_kimlik_kimlik_sayilmaz_gercegi_ogrenilir():
    """Ornek kayittan kalan "DOLDUR" (cihazlar.ornek.json) kimlik degildir:
    adresteki cihazla karsilastirilmaz ("yanlis cihaz" denmez), gercek
    kimlik onun yerine ogrenilir."""
    dunya = Dunya()
    dunya.koy("192.168.1.72", kimlik="udn-1", mac=MAC_C)
    cihazlar = {"soundbar": {"adres": "192.168.1.72", "kimlik": "DOLDUR"}}
    kalici = SahteKalici()
    o, _, _ = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos()["soundbar"]
    assert sonuc["durum"] == onarim.TAMAM
    assert "kimlik" in sonuc["ogrenilen"]
    assert cihazlar["soundbar"]["kimlik"] == "udn-1"
    assert ("alan", "soundbar", "kimlik", "udn-1") in kalici.yazilan


def test_ogrenilen_kimlik_kendiliginden_degismez():
    """Ogrenildikten sonra adreste baska bir cihaz belirirse kimlik YENIDEN
    ogrenilmez; durum bildirilir."""
    dunya = Dunya()
    dunya.koy("192.168.1.72", kimlik="udn-1", mac=MAC_C)
    cihazlar = {"soundbar": {"adres": "192.168.1.72"}}
    o, _, _ = kur(dunya, cihazlar)
    o.kos()
    dunya.koy("192.168.1.72", kimlik="udn-2", mac=MAC_B)
    sonuc = o.kos(zorla=True)["soundbar"]
    assert sonuc["durum"] == onarim.YANLIS_CIHAZ
    assert cihazlar["soundbar"]["kimlik"] == "udn-1"
    assert cihazlar["soundbar"]["ag_mac"] == "00:00:5e:00:53:d4"


def test_kayitta_mac_varken_eksik_protokol_kimligi_mac_tutunca_ogrenilir():
    dunya = Dunya()
    dunya.koy("192.168.1.69", kimlik="0x53af", mac=MAC_A)
    cihazlar = {"ayna": {"adres": "192.168.1.69",
                         "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar)
    sonuc = o.kos()["ayna"]
    assert sonuc["ogrenilen"] == ["kimlik"]
    assert cihazlar["ayna"]["kimlik"] == "0x53af"
    assert "ag_mac" not in cihazlar["ayna"]       # MAC zaten kayitta


def test_mac_tutmuyorsa_kimlik_ogrenilmez():
    dunya = Dunya()
    dunya.koy("192.168.1.69", kimlik="0x999", mac=MAC_B)
    cihazlar = {"ayna": {"adres": "192.168.1.69",
                         "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar)
    sonuc = o.kos()["ayna"]
    assert sonuc["durum"] == onarim.YANLIS_CIHAZ
    assert "kimlik" not in cihazlar["ayna"]


def test_surucu_hata_verirken_ilk_kimlik_ogrenilmez():
    dunya = Dunya()
    dunya.koy("192.168.1.72", kimlik="udn-1", mac=MAC_C, saglikli=False)
    cihazlar = {"x": {"adres": "192.168.1.72"}}
    o, _, _ = kur(dunya, cihazlar)
    sonuc = o.kos()["x"]
    assert sonuc["durum"] == onarim.ARIZA and sonuc["ogrenilen"] == []
    assert "kimlik" not in cihazlar["x"] and "ag_mac" not in cihazlar["x"]


def test_kuru_calismada_kimlik_ogrenilmez_ama_soylenir():
    dunya = Dunya()
    dunya.koy("192.168.1.72", kimlik="udn-1", mac=MAC_C)
    cihazlar = {"x": {"adres": "192.168.1.72"}}
    kalici = SahteKalici()
    o, _, _ = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos(zorla=True, uygula=False)["x"]
    assert sonuc["ogrenilen"] == ["ag_mac", "kimlik"]
    assert "kimlik" not in cihazlar["x"] and kalici.yazilan == []


# --- sessiz suruculer (TV, soundbar) ---

def test_kapali_tv_ariza_sayilmaz():
    dunya = Dunya()
    cihazlar = {"tv": {"adres": "192.168.1.56", "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar, sessiz=("tv",), alan=None)
    sonuc = o.kos(zorla=True)["tv"]
    assert sonuc["durum"] == onarim.KAPALI and sonuc["hata"] is None
    assert sonuc["cevap"] is False and "kapalı olabilir" in sonuc["mesaj"]
    assert cihazlar["tv"]["adres"] == "192.168.1.56"


def test_baska_adreste_acilan_tv_bulunur():
    dunya = Dunya()
    dunya.koy("192.168.1.40", mac="00005e0053e3")
    cihazlar = {"tv": {"adres": "192.168.1.56",
                       "mac": ["00:00:5e:00:53:0b", "00:00:5e:00:53:e3"]}}
    o, _, _ = kur(dunya, cihazlar, sessiz=("tv",), alan=None)
    o.kos()
    assert cihazlar["tv"]["adres"] == "192.168.1.56"     # ilk tur: bekle
    assert o.kos()["tv"]["durum"] == onarim.ONARILDI
    assert cihazlar["tv"]["adres"] == "192.168.1.40"


def test_sessiz_surucu_her_turda_yoklanir():
    dunya = Dunya()
    dunya.koy("192.168.1.56", mac=MAC_A)
    cihazlar = {"tv": {"adres": "192.168.1.56", "mac": "00:00:5e:00:53:91"}}
    o, _, _ = kur(dunya, cihazlar, sessiz=("tv",), alan=None)
    assert o.kos()["tv"]["durum"] == onarim.TAMAM
    del dunya.cihazlar["192.168.1.56"]
    assert o.kos()["tv"]["durum"] == onarim.KAPALI       # saglik() susar


def test_agda_aranamayan_sessiz_cihaz_tamam_demez_kapali_der():
    """Adresi IPv4 olmayan (ad, "ip:kapi") TV: yalniz saglik() sorulur;
    cevap alamayan sessiz surucu "tamam" degil "kapali" olur."""
    dunya = Dunya()
    cihazlar = {"tv": {"adres": "tv.local"}}
    o, _, _ = kur(dunya, cihazlar, sessiz=("tv",))
    sonuc = o.kos(zorla=True)["tv"]
    assert sonuc["durum"] == onarim.KAPALI and sonuc["cevap"] is False
    assert sonuc["hata"] is None and dunya.yoklananlar == []


def test_motor_hatasinda_sessiz_cihaz_tamam_demez(capsys):
    dunya = Dunya()
    cihazlar = {"tv": {"adres": "192.168.1.56"}}
    o, _, _ = kur(dunya, cihazlar, sessiz=("tv",))

    def patla(*a, **k):
        raise RuntimeError("beklenmeyen")

    o._bilinen = patla
    sonuc = o.kos(zorla=True)["tv"]
    assert sonuc["durum"] == onarim.KAPALI and sonuc["cevap"] is False
    assert "beklenmeyen" in capsys.readouterr().err


def test_kimligi_bilinmeyen_sessiz_cihaz_kapali_der_aranmaz():
    dunya = Dunya()
    cihazlar = {"soundbar": {"adres": "192.168.1.72"}}
    o, _, _ = kur(dunya, cihazlar, sessiz=("soundbar",))
    sonuc = o.kos(zorla=True)["soundbar"]
    assert sonuc["durum"] == onarim.KAPALI
    assert sonuc["kimlik_var"] is False and dunya.kesifler == 0


# --- gecis guvenligi ---

def test_yeni_adreste_surucu_calismazsa_adres_geri_alinir():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa", saglikli=False)
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    kalici = SahteKalici()
    o, suruculer, degisen = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.KOPUK
    assert "adres değiştirilmedi" in sonuc["mesaj"]
    assert sonuc["eski_adres"] is None and sonuc["yeni_adres"] is None
    assert cihazlar["sol"]["adres"] == "192.168.1.65"
    assert "192.168.1.75" in suruculer["sol"].saglik_adresleri  # denendi
    assert kalici.yazilan == [] and degisen == []
    assert o.eski_adresler() == set()


def test_kuru_calisma_bulur_ama_degistirmez():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    kalici = SahteKalici()
    o, _, degisen = kur(dunya, cihazlar, kalici=kalici)
    sonuc = o.kos(zorla=True, uygula=False)["sol"]
    assert sonuc["durum"] == onarim.BULUNDU
    assert (sonuc["eski_adres"], sonuc["yeni_adres"]) == (
        "192.168.1.65", "192.168.1.75")
    assert cihazlar["sol"]["adres"] == "192.168.1.65"
    assert kalici.yazilan == [] and degisen == []


def test_kendi_24u_disindaki_ve_kendi_adresindeki_aday_yok_sayilir():
    dunya = Dunya()
    dunya.koy("192.168.2.23", kimlik="aaa")      # baska ag
    dunya.koy("10.0.0.5", kimlik="aaa")
    dunya.koy(BENIM, kimlik="aaa")               # bu makinenin kendisi
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar)
    assert o.kos(zorla=True)["sol"]["durum"] == onarim.KOPUK
    assert cihazlar["sol"]["adres"] == "192.168.1.65"
    assert set(dunya.yoklananlar) == {"192.168.1.65"}     # disariya paket yok


def test_ag_baglantisi_yoksa_hicbir_sey_yoklanmaz():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar, benim=None)
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.AG_YOK
    assert dunya.yoklananlar == [] and dunya.kesifler == 0
    assert cihazlar["sol"]["adres"] == "192.168.1.65"


def test_kalici_yazilamazsa_da_calisan_surucu_onarilir():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, degisen = kur(dunya, cihazlar, kalici=SahteKalici(patlar=True))
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.ONARILDI and sonuc["kalici"] is False
    assert "kalıcı yazılamadı" in sonuc["mesaj"]
    assert cihazlar["sol"]["adres"] == "192.168.1.75" and degisen == ["sol"]


def test_ek_alanlar_adresten_once_yazilir():
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa")
    cihazlar = {"klima": {"adres": "192.168.1.64", "kimlik": "aaa",
                          "ek_ister": True}}
    kalici = SahteKalici()
    o, _, _ = kur(dunya, cihazlar, kalici=kalici)
    assert o.kos(zorla=True)["klima"]["durum"] == onarim.ONARILDI
    assert kalici.yazilan == [
        ("alan", "klima", "token_adi", "tok_192.168.1.64"),
        ("adres", "klima", "192.168.1.75")]
    assert cihazlar["klima"]["token_adi"] == "tok_192.168.1.64"


def test_kapi_taramasiyla_bulunur_baska_yol_yoksa():
    """Klima gibi: kesfi yok, MAC'i bilinmiyor; supurmeden sonra kapisi acik
    adreslerde kimlik aranir."""
    dunya = Dunya()
    dunya.kesif_acik = False
    dunya.koy("192.168.1.33", kimlik="iz-1", kapilar=(8888,), mac=MAC_A,
              tabloda=False)
    dunya.koy("192.168.1.34", kimlik="iz-2", kapilar=(8888,), mac=MAC_B,
              tabloda=False)
    dunya.koy("192.168.1.76", tur="yazici", kapilar=(8888,), mac=MAC_C,
              tabloda=False)
    cihazlar = {"klima": {"adres": "192.168.1.64", "kimlik": "iz-1"}}
    o, _, _ = kur(dunya, cihazlar, kapi=8888)
    assert o.kos(zorla=True)["klima"]["durum"] == onarim.ONARILDI
    assert cihazlar["klima"]["adres"] == "192.168.1.33"
    assert dunya.supurmeler == 1
    assert "192.168.1.78" not in dunya.yoklananlar   # yalniz kapisi aciklar


def test_arama_suresi_dolunca_aranmaz():
    simdi = [0.0]
    dunya = Dunya()
    dunya.koy("192.168.1.75", kimlik="aaa")
    dunya.koy("192.168.1.24", kimlik="bbb")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"},
                "sag": {"adres": "192.168.1.67", "kimlik": "bbb"}}

    class YavasStrateji(SahteStrateji):
        def tara(self):
            simdi[0] += onarim.SURE_SINIRI_SN + 1    # kesif cok uzun surdu
            return super().tara()

    o, _, _ = kur(dunya, cihazlar, strateji=YavasStrateji(dunya),
                  saat=lambda: simdi[0])
    sonuc = o.kos(zorla=True)
    assert sonuc["sag"]["durum"] == onarim.KOPUK
    assert "süresi doldu" in sonuc["sag"]["mesaj"]
    assert cihazlar["sag"]["adres"] == "192.168.1.67"


# --- saglamlik ---

def test_kesif_patlarsa_bos_sayilir():
    dunya = Dunya()

    class PatlayanStrateji(SahteStrateji):
        def tara(self):
            raise RuntimeError("yayin soketi acilamadi")

    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar, strateji=PatlayanStrateji(dunya))
    assert o.kos(zorla=True)["sol"]["durum"] == onarim.KOPUK


def test_yoklama_patlarsa_cevap_yok_sayilir():
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="aaa")

    class PatlayanStrateji(SahteStrateji):
        def yokla(self, cihaz, adres, ag):
            raise ValueError("bozuk yanit")

    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar, strateji=PatlayanStrateji(dunya))
    assert o.kos(zorla=True)["sol"]["durum"] == onarim.TAMAM  # surucu saglikli


def test_motor_hatasi_saglik_takibini_dusurmez(capsys):
    dunya = Dunya()
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"}}
    o, _, _ = kur(dunya, cihazlar)

    def patla(*a, **k):
        raise RuntimeError("beklenmeyen")

    o._bilinen = patla
    sonuc = o.kos(zorla=True)["sol"]
    assert sonuc["durum"] == onarim.KOPUK and "ulasilamadi" in sonuc["hata"]
    assert "beklenmeyen" in capsys.readouterr().err


def test_bulut_cihazi_yalniz_saglikla_degerlendirilir():
    dunya = Dunya()

    class Bulut:
        patlar = False

        def saglik(self):
            if self.patlar:
                raise OSError("internet yok")

    cihazlar = {"kahve": {"surucu": "smartthings"},
                "adsiz": {"surucu": "sahte", "adres": "DOLDUR"}}
    suruculer = {"kahve": Bulut(), "adsiz": Bulut()}
    o = onarim.Onarici(cihazlar, suruculer, ag=dunya.ag(),
                       stratejiler={"sahte": SahteStrateji(dunya)})
    sonuc = o.kos(zorla=True)
    assert sonuc["kahve"]["durum"] == onarim.TAMAM
    assert sonuc["kahve"]["onarilabilir"] is False
    suruculer["kahve"].patlar = suruculer["adsiz"].patlar = True
    sonuc = o.kos(zorla=True)
    assert sonuc["kahve"]["durum"] == sonuc["adsiz"]["durum"] == onarim.KOPUK
    assert "internet yok" in sonuc["kahve"]["hata"]
    assert dunya.yoklananlar == [] and dunya.kesifler == 0


def test_yalniz_istenen_cihazlar_yoklanir():
    dunya = Dunya()
    dunya.koy("192.168.1.65", kimlik="aaa")
    dunya.koy("192.168.1.67", kimlik="bbb")
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa"},
                "sag": {"adres": "192.168.1.67", "kimlik": "bbb"}}
    o, suruculer, _ = kur(dunya, cihazlar)
    assert set(o.kos(["sag"])) == {"sag"}
    assert suruculer["sol"].saglik_adresleri == []


def test_kimlik_bilgisi_komut_satiri_icin():
    dunya = Dunya()
    cihazlar = {"sol": {"adres": "192.168.1.65", "kimlik": "aaa",
                        "mac": ["00:00:5e:00:53:0b", "00:00:5e:00:53:e3"],
                        "ag_mac": "00:00:5e:00:53:d4"},
                "bos": {"adres": "192.168.1.66"},
                "kahve": {"surucu": "smartthings"}}
    o, _, _ = kur(dunya, cihazlar)
    assert o.kimlik_bilgisi("sol") == [
        ("sahte kimlik", "aaa"),
        ("MAC adresi", "00:00:5e:00:53:0b, 00:00:5e:00:53:e3"),
        ("MAC adresi (öğrenilen)", "00:00:5e:00:53:d4")]
    assert o.kimlik_bilgisi("bos") == [] and o.kimlik_bilgisi("kahve") == []


@pytest.mark.parametrize("bilinen, gozlem, beklenen", [
    (("aaa", {MAC_A}), (False, "aaa", MAC_A), onarim._CEVAP_YOK),
    (("aaa", set()), (True, "aaa", None), onarim._ESLESTI),
    (("aaa", set()), (True, "bbb", None), onarim._CELISKI),
    (("aaa", {MAC_A}), (True, "aaa", MAC_B), onarim._ESLESTI),   # kimlik once
    (("aaa", {MAC_A}), (True, "bbb", MAC_A), onarim._CELISKI),
    (("aaa", {MAC_A}), (True, None, MAC_A), onarim._ESLESTI),
    (("aaa", {MAC_A}), (True, None, MAC_B), onarim._CELISKI),
    ((None, {MAC_A, MAC_B}), (True, "x", MAC_B), onarim._ESLESTI),
    ((None, {MAC_A}), (True, "x", None), onarim._BILINMIYOR),
    (("aaa", set()), (True, None, MAC_A), onarim._BILINMIYOR),
    ((None, set()), (True, "x", MAC_A), onarim._BILINMIYOR),
])
def test_karsilastir(bilinen, gozlem, beklenen):
    assert onarim.karsilastir(onarim.Bilinen(*bilinen),
                              onarim.Gozlem(*gozlem)) == beklenen
