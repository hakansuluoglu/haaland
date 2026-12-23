"""Rutin semasinin iki eki (ev/rutin.py), ikisi de istege bagli:

  "zaman"  rutini saate / gun dogumuna / gun batimina baglar
  "kosul"  cihaz basina "aciksa" | "kapaliysa": o cihazin adimlari yalniz
           cihaz o haldeyse kosar

Sorular: (1) eki olmayan rutin eskisi gibi mi, (2) denetim siki mi
(bilinmeyen alan, yanlis tur, aralik disi -> ret), (3) kosul tutmayan ya da
okunamayan cihaza HIC komut gitmiyor mu (kisma adimi kapali lambayi
yakmasin), (4) sonuc bunu soyluyor mu.
"""
import json

import pytest

from ev import rutin
from ev.surucu import Surucu


# --- zaman denetimi ---

GECERLI_ZAMANLAR = [
    ({"tur": "gun_batimi"}, {"tur": "gun_batimi"}),
    ({"tur": "gun_batimi", "kayma_dk": -15},
     {"tur": "gun_batimi", "kayma_dk": -15}),
    ({"tur": "gun_dogumu", "kayma_dk": 180, "gec_kalma_dk": 0},
     {"tur": "gun_dogumu", "kayma_dk": 180, "gec_kalma_dk": 0}),
    ({"tur": "saat", "saat": "01:30", "gec_kalma_dk": 180},
     {"tur": "saat", "saat": "01:30", "gec_kalma_dk": 180}),
    ({"tur": "saat", "saat": "23:59", "gunler": ["paz", "pzt", "cum"]},
     {"tur": "saat", "saat": "23:59", "gunler": ["pzt", "cum", "paz"]}),
    ({"tur": "gun_batimi", "gec_kalma_dk": 720,
      "gunler": ["pzt", "sal", "car", "per", "cum", "cmt", "paz"]},
     {"tur": "gun_batimi",
      "gunler": ["pzt", "sal", "car", "per", "cum", "cmt", "paz"],
      "gec_kalma_dk": 720}),
]


@pytest.mark.parametrize("giris,beklenen", GECERLI_ZAMANLAR)
def test_gecerli_zaman(giris, beklenen):
    assert rutin.zaman_dogrula(giris) == beklenen
    assert list(rutin.zaman_dogrula(giris)) == list(beklenen)   # alan sirasi sabit


KOTU_ZAMANLAR = [
    ("sozluk degil", "gun_batimi"),
    ("liste", ["gun_batimi"]),
    ("tur yok", {"kayma_dk": 5}),
    ("tur bilinmiyor", {"tur": "ogle"}),
    ("tur sayi", {"tur": 1}),
    ("bilinmeyen alan", {"tur": "gun_batimi", "komut": "rm"}),
    ("kayma metin", {"tur": "gun_batimi", "kayma_dk": "15"}),
    ("kayma kesirli", {"tur": "gun_batimi", "kayma_dk": 1.5}),
    ("kayma tam ama float", {"tur": "gun_batimi", "kayma_dk": 15.0}),
    ("kayma bool", {"tur": "gun_batimi", "kayma_dk": True}),
    ("kayma cok erken", {"tur": "gun_batimi", "kayma_dk": -181}),
    ("kayma cok gec", {"tur": "gun_dogumu", "kayma_dk": 181}),
    ("gunes olayinda saat", {"tur": "gun_batimi", "saat": "18:00"}),
    ("saatte kayma", {"tur": "saat", "saat": "18:00", "kayma_dk": 5}),
    ("saat yok", {"tur": "saat"}),
    ("saat sayi", {"tur": "saat", "saat": 1830}),
    ("saat 24", {"tur": "saat", "saat": "24:00"}),
    ("saat tek hane", {"tur": "saat", "saat": "7:05"}),
    ("saat dakika 60", {"tur": "saat", "saat": "07:60"}),
    ("saat saniyeli", {"tur": "saat", "saat": "07:05:00"}),
    ("saat bosluklu", {"tur": "saat", "saat": " 07:05"}),
    ("saat satir sonu", {"tur": "saat", "saat": "07:05\n"}),
    ("gunler metin", {"tur": "gun_batimi", "gunler": "pzt"}),
    ("gunler bos", {"tur": "gun_batimi", "gunler": []}),
    ("gun bilinmiyor", {"tur": "gun_batimi", "gunler": ["monday"]}),
    ("gun sayi", {"tur": "gun_batimi", "gunler": [0]}),
    ("gun tekrar", {"tur": "gun_batimi", "gunler": ["pzt", "pzt"]}),
    ("gec kalma eksi", {"tur": "gun_batimi", "gec_kalma_dk": -1}),
    ("gec kalma cok", {"tur": "gun_batimi", "gec_kalma_dk": 721}),
    ("gec kalma bool", {"tur": "gun_batimi", "gec_kalma_dk": False}),
    ("gec kalma metin", {"tur": "gun_batimi", "gec_kalma_dk": "240"}),
]


@pytest.mark.parametrize("neden,giris", KOTU_ZAMANLAR,
                         ids=[k[0] for k in KOTU_ZAMANLAR])
def test_gecersiz_zaman_reddedilir(neden, giris):
    with pytest.raises(rutin.Gecersiz):
        rutin.zaman_dogrula(giris)


def test_zaman_al_dosyadaki_bozuk_zamani_yutar():
    """rutinler.json elle de duzenlenir: bozuk `zaman` rutini 'zamansiz'
    yapar, nedeni ayrica doner (cokme yok)."""
    assert rutin.zaman_al({"eylemler": []}) == (None, None)
    assert rutin.zaman_al({"zaman": None}) == (None, None)
    assert rutin.zaman_al({"zaman": {"tur": "saat", "saat": "07:00"}}) == (
        {"tur": "saat", "saat": "07:00"}, None)
    zaman, neden = rutin.zaman_al({"zaman": {"tur": "saat", "saat": "7"}})
    assert zaman is None and "HH:MM" in neden
    assert rutin.zaman_al({"zaman": "aksam"})[0] is None
    assert rutin.gec_kalma_dk({"tur": "gun_batimi"}) == 240
    assert rutin.gec_kalma_dk({"tur": "gun_batimi", "gec_kalma_dk": 0}) == 0


# --- dogrula: govdede zaman + kosul ---

class SahteIsik(Surucu):
    def __init__(self, acik=False, patlar=None):
        super().__init__({}, {})
        self.acik, self.patlar, self.cagrilar = acik, patlar, []

    def ac(self):
        self.cagrilar.append(("ac", None))
        self.acik = True

    def kapat(self):
        self.cagrilar.append(("kapat", None))
        self.acik = False

    def parlaklik(self, deger):
        self.cagrilar.append(("parlaklik", deger))
        self.acik = True        # gercek suruculer gibi: kapali isigi ACAR

    def renk_sicakligi(self, deger):
        self.cagrilar.append(("renk_sicakligi", deger))
        self.acik = True

    def durum(self):
        self.cagrilar.append(("durum", None))
        if self.patlar:
            raise self.patlar
        return {"acik": self.acik}

    def saglik(self):
        pass


def _bilgiler(*kimlikler):
    aralik = {"etiket": "Parlaklık", "tip": "aralik", "en_az": 1,
              "en_cok": 100, "deger_ister": True}
    dugme = {"etiket": "Aç", "tip": "dugme", "deger_ister": False}
    return {k: {"ac": dugme, "kapat": dugme, "parlaklik": aralik}
            for k in kimlikler}


GOVDE = {"baslik": "Gece kısma", "tetik": [],
         "adimlar": [{"cihaz": "sol", "eylem": "kapat"},
                     {"cihaz": "sari", "eylem": "parlaklik", "deger": 15}]}
BILGI = _bilgiler("sol", "sari", "ayna")


def test_eki_olmayan_govde_eskisi_gibi():
    kayit = rutin.dogrula(GOVDE, BILGI)
    assert set(kayit) == {"baslik", "tetik", "eylemler"}


def test_govdede_zaman_ve_kosul():
    kayit = rutin.dogrula(dict(
        GOVDE, zaman={"tur": "saat", "saat": "01:30", "gec_kalma_dk": 180},
        kosul={"sari": "aciksa"}), BILGI)
    assert kayit["zaman"] == {"tur": "saat", "saat": "01:30",
                              "gec_kalma_dk": 180}
    assert kayit["kosul"] == {"sari": "aciksa"}
    assert kayit["tetik"] == []           # zamanli rutine tetik sozu sart degil


def test_govdede_null_ekleri_temizler_sonraki_yok_sayilir():
    """null = "bu eki kaldir" (alan hic yoksa eski deger korunur — o karar
    kaydi birlestiren sunucuda). `sonraki` GET'in hesapladigi alandir;
    geri yollanirsa yok sayilir."""
    kayit = rutin.dogrula(dict(GOVDE, zaman=None, kosul=None, sonraki=123.0),
                          BILGI)
    assert kayit["zaman"] is None and kayit["kosul"] is None
    assert "sonraki" not in kayit
    assert rutin.dogrula(dict(GOVDE, kosul={}), BILGI)["kosul"] is None


@pytest.mark.parametrize("ek", [
    {"zaman": {"tur": "saat"}},
    {"zaman": "gun_batimi"},
    {"zaman": {"tur": "gun_batimi", "kayma_dk": 500}},
    {"kosul": "aciksa"},
    {"kosul": ["sari"]},
    {"kosul": {"sari": "yaniyorsa"}},
    {"kosul": {"sari": True}},
    {"kosul": {"ayna": "aciksa"}},        # bu rutinde adimi olmayan cihaz
    {"kosul": {"yok": "aciksa"}},
    {"kosul": {5: "aciksa"}},
    {"yalniz_kapaliysa": True},           # boyle bir alan yok: `kosul`
    {"zamanlama": {"tur": "gun_batimi"}},
])
def test_govdede_bozuk_ek_reddedilir(ek):
    with pytest.raises(rutin.Gecersiz):
        rutin.dogrula(dict(GOVDE, **ek), BILGI)


# --- calistir: kosul ---

def _rutin(kosul=None):
    r = {"baslik": "Gece kısma", "tetik": [], "eylemler": [
        {"cihaz": "sol", "eylem": "kapat"},
        {"cihaz": "sari", "eylem": "parlaklik", "deger": 15},
        {"cihaz": "ayna", "eylem": "ac"},
        {"cihaz": "ayna", "eylem": "parlaklik", "deger": 1}]}
    if kosul is not None:
        r["kosul"] = kosul
    return r


def _suruculer(**ustune):
    s = {"sol": SahteIsik(acik=True), "sari": SahteIsik(acik=True),
         "ayna": SahteIsik(acik=False)}
    s.update(ustune)
    return s


def test_kosulsuz_rutin_durum_okumaz():
    s = _suruculer()
    sonuclar = rutin.calistir(_rutin(), s)
    assert sonuclar == [("sol", True, None), ("sari", True, None),
                        ("ayna", True, None), ("ayna", True, None)]
    assert all(ad != "durum" for surucu in s.values()
               for ad, _ in surucu.cagrilar)


def test_aciksa_acik_lamba_kisilir():
    s = _suruculer()
    sonuclar = rutin.calistir(_rutin({"sari": "aciksa"}), s)
    assert sonuclar[1] == ("sari", True, None)
    assert s["sari"].cagrilar == [("durum", None), ("parlaklik", 15)]
    # kosulu olmayan cihazlar okunmaz, adimlari her zaman kosar
    assert s["sol"].cagrilar == [("kapat", None)]
    assert s["ayna"].cagrilar == [("ac", None), ("parlaklik", 1)]


def test_aciksa_kapali_lambaya_hic_komut_gitmez():
    """ "iyi geceler" denmis, lamba kapali: kisma adimi onu YAKMAZ."""
    s = _suruculer(sari=SahteIsik(acik=False))
    sonuclar = rutin.calistir(_rutin({"sari": "aciksa"}), s)
    assert sonuclar[1] == ("sari", True, rutin.ATLANDI_KAPALI)
    assert s["sari"].cagrilar == [("durum", None)]
    assert s["sari"].acik is False
    assert rutin.ozet("gece_kisma", sonuclar, {}) == "gece kisma — tamam"


def test_kapaliysa_acik_lambaya_dokunulmaz_kapali_olan_yanar():
    r = {"eylemler": [
        {"cihaz": "sari", "eylem": "renk_sicakligi", "deger": 2700},
        {"cihaz": "sari", "eylem": "parlaklik", "deger": 60},
        {"cihaz": "iris", "eylem": "renk_sicakligi", "deger": 2700},
        {"cihaz": "iris", "eylem": "parlaklik", "deger": 60}],
        "kosul": {"sari": "kapaliysa", "iris": "kapaliysa"}}
    s = {"sari": SahteIsik(acik=True), "iris": SahteIsik(acik=False)}
    sonuclar = rutin.calistir(r, s)
    assert sonuclar == [("sari", True, rutin.ATLANDI_ACIK),
                        ("sari", True, rutin.ATLANDI_ACIK),
                        ("iris", True, None), ("iris", True, None)]
    assert s["sari"].cagrilar == [("durum", None)]
    # Durum adimlardan ONCE, cihaz basina BIR kez okunur: ilk adim lambayi
    # yakti diye ikinci adim atlanmaz.
    assert s["iris"].cagrilar == [("durum", None), ("renk_sicakligi", 2700),
                                  ("parlaklik", 60)]


@pytest.mark.parametrize("kosul", ["aciksa", "kapaliysa"])
@pytest.mark.parametrize("ariza", ["hata", "desteklemiyor", "acik yok",
                                   "sozluk degil"])
def test_durum_okunamazsa_adim_atlanir_ve_sonuc_soyler(kosul, ariza):
    """Hali bilinmeyen cihaza komut gitmez; adim 'olmadi' sayilir ve nedeni
    sonucta yazar (sessizce yutulmaz)."""
    class Garip(SahteIsik):
        def durum(self):
            self.cagrilar.append(("durum", None))
            return {"parlaklik": 40} if ariza == "acik yok" else "acik"

    lamba = {"hata": SahteIsik(patlar=OSError("zaman asimi")),
             "desteklemiyor": SahteIsik(patlar=NotImplementedError()),
             "acik yok": Garip(), "sozluk degil": Garip()}[ariza]
    r = {"eylemler": [{"cihaz": "sari", "eylem": "parlaklik", "deger": 15},
                      {"cihaz": "sol", "eylem": "kapat"}],
         "kosul": {"sari": kosul}}
    s = {"sari": lamba, "sol": SahteIsik(acik=True)}
    sonuclar = rutin.calistir(r, s)
    kimlik, iyi, neden = sonuclar[0]
    assert (kimlik, iyi) == ("sari", False)
    assert "atlandı" in neden and "okunamadı" in neden
    if ariza == "hata":
        assert "zaman asimi" in neden
    assert lamba.cagrilar == [("durum", None)]
    assert sonuclar[1] == ("sol", True, None)       # digerleri kosar


def test_dosyadaki_bilinmeyen_kosul_adimi_durdurur():
    """Elle yazilmis bozuk kosul ("acikken") kosulsuz sayilmaz: adim kosmaz."""
    s = _suruculer()
    sonuclar = rutin.calistir(_rutin({"sari": "acikken"}), s)
    assert sonuclar[1][:2] == ("sari", False) and "koşul" in sonuclar[1][2]
    assert s["sari"].cagrilar == []


@pytest.mark.parametrize("kosul", ["aciksa", ["sari"], 5, True])
def test_dosyadaki_sozluk_olmayan_kosul_hicbir_adimi_kosturmaz(kosul):
    s = _suruculer()
    sonuclar = rutin.calistir(_rutin(kosul), s)
    assert [iyi for _, iyi, _ in sonuclar] == [False] * 4
    assert all("koşul" in neden for _, _, neden in sonuclar)
    assert all(surucu.cagrilar == [] for surucu in s.values())


def test_kosullu_cihaz_kayitta_yoksa_eski_hata():
    sonuclar = rutin.calistir(
        {"eylemler": [{"cihaz": "yok", "eylem": "ac"}],
         "kosul": {"yok": "aciksa"}}, {})
    assert sonuclar[0][:2] == ("yok", False)
    assert "tanimli degil" in sonuclar[0][2]


def test_kosul_null_ya_da_bos_kosulsuz_demek():
    for kosul in (None, {}):
        s = _suruculer()
        r = _rutin()
        r["kosul"] = kosul
        assert rutin.calistir(r, s)[1] == ("sari", True, None)
        assert s["sari"].cagrilar == [("parlaklik", 15)]


# --- kaydet: null ekler dosyaya yazilmaz ---

def test_kaydet_null_ekleri_dosyaya_yazmaz(tmp_path):
    dosya = tmp_path / "rutinler.json"
    rutinler = {"a": {"baslik": "A", "tetik": [], "eylemler": [],
                      "zaman": None, "kosul": None, "ozel": None},
                "b": {"baslik": "B", "tetik": [], "eylemler": [],
                      "zaman": {"tur": "gun_batimi"},
                      "kosul": {"x": "aciksa"}}}
    rutin.kaydet(rutinler, dosya)
    yazilan = json.loads(dosya.read_text(encoding="utf-8"))
    assert yazilan["a"] == {"baslik": "A", "tetik": [], "eylemler": [],
                            "ozel": None}
    assert yazilan["b"] == rutinler["b"]
    assert rutinler["a"]["zaman"] is None       # verilen sozluk degismez
