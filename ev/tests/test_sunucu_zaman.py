"""Zamanli rutinlerin sunucudaki yuzu (ev/sunucu.py) ve ornek dosyadaki
zamanli rutinler (ev/rutinler.ornek.json: aksam_isigi, gece_kisma, gunaydin).

Sorular: (1) GET /rutinler eki olan rutinde `zaman` + `sonraki` (+ `kosul`)
veriyor, olmayanda eski bicim mi; (2) POST /rutinler bunlari denetleyip
yaziyor, eki bilmeyen istemcinin yeniden kaydi onlari SILMIYOR mu;
(3) zamanlayici rutini POST /rutin/<ad> ile ayni yoldan mi kosturuyor;
(4) calistir() zamanlayiciyi baslatip kapanirken durduruyor, onizleme
(panel_demo) hic baslatmiyor mu; (5) ornek rutinler sahte lambalarla
istenen seyi yapiyor mu. Gercek cihaz, ag, gercek durum klasoru yok.
"""
import datetime as dt
import http.client
import json
import threading
import types
from zoneinfo import ZoneInfo

import pytest

from ev import kayit, komut_ev, panel_demo, rutin, saglik, sunucu, zamanlayici
from ev.surucu import Surucu
from ev.tests import ornekler

TR = ZoneInfo("Europe/Istanbul")


def an(metin):
    return dt.datetime.fromisoformat(metin).replace(tzinfo=TR).timestamp()


class SahteIsik(Surucu):
    """Gercek Surucu alt sinifi (eylem listesi + cizim bilgisi gercek
    yoldan); gercek isik suruculeri gibi parlaklik/renk kapali isigi ACAR."""

    def __init__(self, cihaz=None, gizli=None, acik=False):
        super().__init__(cihaz or {}, gizli or {})
        self.acik, self.cagrilar, self.patlar = acik, [], None

    def ac(self):
        self.cagrilar.append(("ac", None))
        self.acik = True

    def kapat(self):
        self.cagrilar.append(("kapat", None))
        self.acik = False

    def parlaklik(self, deger):
        self.cagrilar.append(("parlaklik", deger))
        self.acik = True

    def renk_sicakligi(self, deger):
        self.cagrilar.append(("renk_sicakligi", deger))
        self.acik = True

    def durum(self):
        if self.patlar:
            raise self.patlar
        return {"acik": self.acik}

    def saglik(self):
        pass


def _cihaz(ad):
    return {"ad": ad, "oda": "salon", "tur": "isik", "surucu": "wiz",
            "adres": "10.11.12.13", "takma_adlar": []}


CIHAZLAR = {"sari": _cihaz("Sarı"), "iris": _cihaz("Iris")}
ILK = {
    "iyi_geceler": {"baslik": "İyi geceler", "tetik": ["iyi geceler"],
                    "eylemler": [{"cihaz": "sari", "eylem": "kapat"}]},
    "aksam": {"baslik": "Akşam", "tetik": [],
              "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
              "kosul": {"sari": "kapaliysa", "iris": "kapaliysa"},
              "eylemler": [
                  {"cihaz": "sari", "eylem": "parlaklik", "deger": 60},
                  {"cihaz": "iris", "eylem": "parlaklik", "deger": 60}]},
}


@pytest.fixture()
def servis(tmp_path, monkeypatch):
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    dosya = tmp_path / "rutinler.json"
    dosya.write_text(json.dumps(ILK, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    suruculer = {"sari": SahteIsik(), "iris": SahteIsik()}
    takip = saglik.SaglikTakibi(suruculer, CIHAZLAR)
    sunucu.kur(CIHAZLAR, {}, suruculer, rutin.yukle(dosya), takip,
               rutin_dosyasi=dosya)
    s = sunucu.sunucu_olustur(port=0)
    threading.Thread(target=s.serve_forever, daemon=True,
                     kwargs={"poll_interval": 0.02}).start()
    yield s.server_address[1], dosya, suruculer
    s.shutdown()
    s.server_close()


def _istek(port, yontem, yol, veri=None):
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        govde = None if veri is None else json.dumps(veri).encode("utf-8")
        baglanti.request(yontem, yol, body=govde,
                         headers={"Content-Type": "application/json"})
        yanit = baglanti.getresponse()
        return yanit.status, json.loads(yanit.read().decode("utf-8"))
    finally:
        baglanti.close()


def _dosya(dosya):
    return json.loads(dosya.read_text(encoding="utf-8"))


class SahteSaat:
    def __init__(self, metin):
        self.duvar, self.tek = an(metin), 100.0

    def git(self, metin):
        self.git_sn(an(metin) - self.duvar)

    def git_sn(self, sn):
        self.duvar += sn
        self.tek += sn


def _zamanlayici(tmp_path, saat, **secenekler):
    """Sunucuya, calistir()'in bagladigi gibi baglanmis zamanlayici (is
    parcacigi YOK: testler tik()'i elle cagirir)."""
    return zamanlayici.Zamanlayici(
        lambda: sunucu._RUTINLER, sunucu._rutin_ev,
        durum_dosyasi=tmp_path / "durum" / "zamanlayici.json",
        konum=(41.01, 28.98), dilim=TR, saat=lambda: saat.duvar,
        sayac=lambda: saat.tek, gunluk=lambda satir: None, **secenekler)


# --- GET /rutinler ---

def test_zamansiz_rutin_eski_bicimde(servis):
    port, _, _ = servis
    kod, liste = _istek(port, "GET", "/rutinler")
    assert kod == 200
    assert set(liste["iyi_geceler"]) == {"baslik", "tetik", "adimlar"}


def test_zamanli_rutin_zaman_kosul_ve_sonraki_verir(servis, tmp_path,
                                                    monkeypatch):
    port, _, _ = servis
    kayit_ = _istek(port, "GET", "/rutinler")[1]["aksam"]
    assert kayit_["zaman"] == {"tur": "gun_batimi", "kayma_dk": -15}
    assert kayit_["kosul"] == {"sari": "kapaliysa", "iris": "kapaliysa"}
    assert kayit_["sonraki"] is None            # zamanlayici kosmuyor
    saat = SahteSaat("2026-12-21 12:00")
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", _zamanlayici(tmp_path, saat))
    sonraki = _istek(port, "GET", "/rutinler")[1]["aksam"]["sonraki"]
    assert abs(sonraki - an("2026-12-21 17:23:47")) < 60


def test_dosyadaki_bozuk_ekler_listeyi_bozmaz(servis):
    port, _, _ = servis
    sunucu._RUTINLER = dict(sunucu._RUTINLER, bozuk={
        "tetik": [], "zaman": {"tur": "saat", "saat": "99:99"},
        "kosul": "aciksa",
        "eylemler": [{"cihaz": "sari", "eylem": "kapat"}]}, garip={
        "tetik": [], "zaman": None, "kosul": {"yok": "aciksa",
                                              "sari": "yaniyorsa"},
        "eylemler": [{"cihaz": "sari", "eylem": "kapat"}]})
    kod, liste = _istek(port, "GET", "/rutinler")
    assert kod == 200
    for ad in ("bozuk", "garip"):
        assert set(liste[ad]) == {"baslik", "tetik", "adimlar"}
    # bozuk kosul kosulsuz sayilmaz: rutin kosmaz
    kod, sonuc = _istek(port, "POST", "/rutin/bozuk")
    assert kod == 200 and sonuc["adimlar"][0]["tamam"] is False


# --- POST /rutinler ---

GOVDE = {"baslik": "Gece kısma", "tetik": [],
         "zaman": {"tur": "saat", "saat": "01:30", "gec_kalma_dk": 180},
         "kosul": {"sari": "aciksa"},
         "adimlar": [{"cihaz": "sari", "eylem": "parlaklik", "deger": 15},
                     {"cihaz": "iris", "eylem": "kapat"}]}


def test_zamanli_rutin_eklenir_ve_dosyaya_yazilir(servis):
    port, dosya, _ = servis
    kod, yanit = _istek(port, "POST", "/rutinler", GOVDE)
    assert kod == 201 and yanit["kimlik"] == "gece_kisma"
    assert yanit["rutin"]["zaman"] == GOVDE["zaman"]
    assert yanit["rutin"]["kosul"] == GOVDE["kosul"]
    kayit_ = _dosya(dosya)["gece_kisma"]
    assert kayit_["zaman"] == GOVDE["zaman"] and kayit_["tetik"] == []
    assert kayit_["kosul"] == {"sari": "aciksa"}


def test_eki_bilmeyen_istemcinin_yeniden_kaydi_ekleri_silmez(servis):
    """Eski panel yalniz baslik/tetik/adimlar yollar: zaman ve kosul durur."""
    port, dosya, _ = servis
    kod, _ = _istek(port, "POST", "/rutinler/aksam", {
        "baslik": "Akşam ışığı", "tetik": [],
        "adimlar": [{"cihaz": "sari", "eylem": "parlaklik", "deger": 50},
                    {"cihaz": "iris", "eylem": "parlaklik", "deger": 50}]})
    assert kod == 200
    kayit_ = _dosya(dosya)["aksam"]
    assert kayit_["baslik"] == "Akşam ışığı"
    assert kayit_["zaman"] == ILK["aksam"]["zaman"]
    assert kayit_["kosul"] == ILK["aksam"]["kosul"]


def test_get_bicimi_oldugu_gibi_geri_yollanabilir(servis):
    port, dosya, _ = servis
    ozet = _istek(port, "GET", "/rutinler")[1]["aksam"]
    kod, _ = _istek(port, "POST", "/rutinler/aksam", ozet)   # sonraki dahil
    assert kod == 200
    assert _dosya(dosya)["aksam"] == ILK["aksam"]


def test_null_ekleri_kaldirir(servis):
    port, dosya, _ = servis
    kod, yanit = _istek(port, "POST", "/rutinler/aksam", {
        "baslik": "Akşam", "tetik": [], "zaman": None, "kosul": None,
        "adimlar": [{"cihaz": "sari", "eylem": "parlaklik", "deger": 60}]})
    assert kod == 200
    assert set(yanit["rutin"]) == {"baslik", "tetik", "adimlar"}
    assert set(_dosya(dosya)["aksam"]) == {"baslik", "tetik", "eylemler"}
    liste = _istek(port, "GET", "/rutinler")[1]
    assert set(liste["aksam"]) == {"baslik", "tetik", "adimlar"}
    # bellekteki rutin de kosulsuz kosar
    kod, sonuc = _istek(port, "POST", "/rutin/aksam")
    assert sonuc["adimlar"][0]["tamam"] is True


@pytest.mark.parametrize("ek", [
    {"zaman": {"tur": "saat", "saat": "25:00"}},
    {"zaman": {"tur": "gun_batimi", "saat": "18:00"}},
    {"zaman": {"tur": "gun_batimi", "kayma_dk": 181}},
    {"zaman": {"tur": "gun_batimi", "bilinmeyen": 1}},
    {"kosul": {"yok": "aciksa"}},
    {"kosul": {"sari": "belki"}},
    {"yalniz_kapaliysa": True},
])
def test_bozuk_ek_400_hicbir_sey_yazilmaz(servis, ek):
    port, dosya, _ = servis
    once = dosya.read_bytes()
    for yol in ("/rutinler", "/rutinler/aksam"):
        kod, yanit = _istek(port, "POST", yol, dict(GOVDE, **ek))
        assert kod == 400 and yanit["hata"]
    assert dosya.read_bytes() == once


# --- zamanlayici, sunucunun kendi yolundan ---

def test_zamanlayici_post_rutin_ile_ayni_yoldan_kosturur(servis, tmp_path):
    port, _, suruculer = servis
    suruculer["sari"].acik = True               # biri evde, sari zaten yaniyor
    saat = SahteSaat("2026-12-21 17:00")
    z = _zamanlayici(tmp_path, saat)
    z.tik()
    assert suruculer["iris"].cagrilar == []
    # durum onbellegi dolu: atesleme onu atmali (panel eski hali gostermesin)
    assert _istek(port, "GET", "/durum/iris")[1]["durum"]["acik"] is False
    saat.git("2026-12-21 17:24")
    z.tik()
    assert suruculer["iris"].cagrilar == [("parlaklik", 60)]
    assert suruculer["sari"].cagrilar == []     # kosul: yanan lambaya dokunma
    assert _istek(port, "GET", "/durum/iris")[1]["durum"]["acik"] is True
    # elle (panelden) kosturmak ayni sonucu verir: ikisi de artik acik
    kod, sonuc = _istek(port, "POST", "/rutin/aksam")
    assert kod == 200 and sonuc["ozet"] == "akşam — tamam"
    assert [(a["tamam"], a["hata"]) for a in sonuc["adimlar"]] == [
        (True, rutin.ATLANDI_ACIK), (True, rutin.ATLANDI_ACIK)]
    assert suruculer["iris"].cagrilar == [("parlaklik", 60)]


def test_durumu_okunamayan_lamba_sonucta_gorunur_ve_yeniden_denenir(
        servis, tmp_path):
    port, _, suruculer = servis
    suruculer["iris"].patlar = OSError("10.11.12.13 zaman asimi")
    kod, sonuc = _istek(port, "POST", "/rutin/aksam")
    iris = sonuc["adimlar"][1]
    assert iris["tamam"] is False and "atlandı" in iris["hata"]
    assert "10.11.12.13" not in iris["hata"]    # adres ayiklanir
    assert sonuc["ozet"] == "akşam — ama Iris'a ulaşamadım"
    assert suruculer["iris"].cagrilar == []

    for lamba in suruculer.values():
        lamba.cagrilar, lamba.acik = [], False
    saat = SahteSaat("2026-12-21 17:24")
    z = _zamanlayici(tmp_path, saat)
    z.tik()                                     # iris okunamadi
    assert suruculer["sari"].cagrilar == [("parlaklik", 60)]
    assert suruculer["iris"].cagrilar == []
    suruculer["iris"].patlar = None             # ag geldi
    saat.git("2026-12-21 17:25:00")
    z.tik()
    assert suruculer["iris"].cagrilar == [("parlaklik", 60)]
    assert suruculer["sari"].cagrilar == [("parlaklik", 60)]   # bir kez


class YarimIsik(SahteIsik):
    """Komut lambaya ulasir (yanar) ama cevabi kaybolur: ilk `kalan`
    parlaklik cagrisi lambayi ACTIKTAN sonra hata verir."""

    def __init__(self, kalan=1, **secenekler):
        super().__init__(**secenekler)
        self.kalan = kalan

    def parlaklik(self, deger):
        super().parlaklik(deger)
        if self.kalan > 0:
            self.kalan -= 1
            raise OSError("cevap gelmedi")


def test_yarim_kalan_kapaliysa_adimi_yeniden_denemede_atlanmaz(servis,
                                                               tmp_path):
    """Lamba kapaliydi, ilk komut onu yakti ama hata verdi. Yeniden denemede
    "zaten acik" diye atlanirsa lamba yanlis ayarda kalir: kosul ilk
    denemede saglanmisti, yeniden sorulmaz."""
    _, _, suruculer = servis
    suruculer["sari"] = sunucu._SURUCULER["sari"] = YarimIsik()
    saat = SahteSaat("2026-12-21 17:24")
    z = _zamanlayici(tmp_path, saat)
    z.tik()
    assert suruculer["sari"].cagrilar == [("parlaklik", 60)]
    assert suruculer["sari"].acik is True       # yandi ama "olmadi" sayildi
    saat.git("2026-12-21 17:25:00")
    z.tik()
    assert suruculer["sari"].cagrilar == [("parlaklik", 60),
                                          ("parlaklik", 60)]
    assert suruculer["iris"].cagrilar == [("parlaklik", 60)]   # bir kez
    saat.git("2026-12-21 17:40")
    z.tik()
    assert len(suruculer["sari"].cagrilar) == 2  # oldu; baska deneme yok


def test_okunamayan_kapaliysa_lambasi_yeniden_denemede_yine_sorulur(
        servis, tmp_path):
    """Ilk denemede hali OKUNAMAYAN lamba icin kosul hic saglanmadi: yeniden
    denemede okunur, yaniyorsa dokunulmaz."""
    _, _, suruculer = servis
    suruculer["sari"].acik = True               # evdeyim, sari yaniyor
    suruculer["sari"].patlar = OSError("zaman asimi")
    saat = SahteSaat("2026-12-21 17:24")
    z = _zamanlayici(tmp_path, saat)
    z.tik()
    suruculer["sari"].patlar = None
    saat.git("2026-12-21 17:25:00")
    z.tik()
    assert suruculer["sari"].cagrilar == []     # yanan lambaya dokunulmadi


def test_yarim_kalan_aciksa_adimi_yeniden_denemede_yine_sorulur(servis,
                                                                tmp_path):
    """ "Yalniz aciksa kis": kisma komutu olmadi, o arada lamba kapatildi
    ("iyi geceler") -> yeniden deneme onu YAKMAZ."""
    port, _, suruculer = servis
    assert _istek(port, "POST", "/rutinler", GOVDE)[0] == 201
    suruculer["sari"] = sunucu._SURUCULER["sari"] = YarimIsik(acik=True)
    saat = SahteSaat("2026-12-22 01:30")
    z = _zamanlayici(tmp_path, saat)
    z.tik()
    assert suruculer["sari"].cagrilar == [("parlaklik", 15)]
    suruculer["sari"].acik = False              # kullanici kapatti
    saat.git("2026-12-22 01:31:00")
    z.tik()
    assert suruculer["sari"].cagrilar == [("parlaklik", 15)]
    assert suruculer["sari"].acik is False


def test_calisirken_panelden_eklenen_zamanli_rutin_izlenir(servis, tmp_path):
    port, _, suruculer = servis
    suruculer["sari"].acik = True
    saat = SahteSaat("2026-12-21 23:00")
    z = _zamanlayici(tmp_path, saat)
    z.tik()
    assert _istek(port, "POST", "/rutinler", GOVDE)[0] == 201
    z.tik()                                     # 30 sn icinde gorur
    saat.git("2026-12-22 01:30")
    z.tik()
    assert suruculer["sari"].cagrilar == [("parlaklik", 15)]
    assert suruculer["iris"].cagrilar == [("kapat", None)]


# --- baslatma / durdurma ---

def _calistir(monkeypatch, rutinler, evde=True, gorulen=None):
    """sunucu.calistir()'i gercek kayda, aga, porta dokunmadan kosturur ->
    serve_forever sirasinda gorulen _ZAMANLAYICI. evde: sahte ev agi
    denetiminin cevabi (True / False / None / firlatilacak istisna)."""
    gorulen = {} if gorulen is None else gorulen

    class SahteSunucu:
        def serve_forever(self):
            gorulen["z"] = sunucu._ZAMANLAYICI
            gorulen["mod"] = sunucu._MOD
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    class SahteEvAgi:
        """Gercek ag gecidi / komsu tablosu okunmaz, paket cikmaz."""

        def __init__(self, ag, kalici=None):
            pass

        def denetle(self, taze=False, durt=True):
            gorulen["denetim"] = gorulen.get("denetim", 0) + 1
            if isinstance(evde, Exception):
                raise evde
            return types.SimpleNamespace(evde=evde)

        def ozet(self):
            return {"evde": None}

    monkeypatch.setenv("EV_ONARIM", "0")
    monkeypatch.delenv("EV_HOST", raising=False)
    monkeypatch.setattr(sunucu.ag_, "Ag", lambda: None)
    monkeypatch.setattr(sunucu.evagi, "EvAgi", SahteEvAgi)
    monkeypatch.setattr(sunucu.kayit, "Ogrenilen", lambda: None)
    monkeypatch.setattr(sunucu.kayit, "yukle", lambda: ({}, {}))
    monkeypatch.setattr(sunucu.surucu, "olustur", lambda c, g: {})
    monkeypatch.setattr(sunucu.rutin, "yukle", lambda: rutinler)
    monkeypatch.setattr(sunucu.saglik, "dongu_baslat", lambda takip: None)
    monkeypatch.setattr(sunucu, "sunucu_olustur",
                        lambda port, host: SahteSunucu())
    sunucu.calistir(port=8757)
    return gorulen["z"]


def _zamanlayici_parcaciklari():
    return [p for p in threading.enumerate() if p.name == "ev-zamanlayici"]


def test_calistir_zamanlayiciyi_baslatir_ve_kapanirken_durdurur(
        monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("EV_ZAMANLAYICI", raising=False)
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    z = _calistir(monkeypatch, {})
    assert isinstance(z, zamanlayici.Zamanlayici)
    assert z._rutinler_al() is sunucu._RUTINLER         # canli sozluk
    assert z._calistir is sunucu._rutin_ev        # POST /rutin yolu
    assert sunucu._ZAMANLAYICI is None                  # kapandi
    assert _zamanlayici_parcaciklari() == []
    assert not (tmp_path / "durum").exists()            # zamanli rutin yok


@pytest.mark.parametrize("evde,izin", [
    (True, True), (False, False), (None, False),
    (RuntimeError("arp calismadi"), False)])
def test_calistir_zamanlayiciyi_ev_agi_denetimine_baglar(
        monkeypatch, tmp_path, evde, izin):
    """Ev aginda oldugu DOGRULANMADAN (evde is True) zamanli rutin
    ateslemez: baska ag (False), VPN / henuz taninmamis ag (None), denetim
    hatasi -> bekler; gun de yazilmaz, pencere icinde yeniden bakilir."""
    monkeypatch.delenv("EV_ZAMANLAYICI", raising=False)
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    gorulen = {}
    z = _calistir(monkeypatch, {}, evde=evde, gorulen=gorulen)
    assert "denetim" not in gorulen     # acilista / zamanli rutin yokken yok
    assert z._izin_var("aksam", ILK["aksam"]) is izin
    assert gorulen["denetim"] == 1


def test_evde_degilken_vakti_gelen_rutin_bekler_evde_olunca_atesler(
        servis, tmp_path):
    _, _, suruculer = servis
    saat = SahteSaat("2026-12-21 17:30")
    evde = {"mi": None}
    z = _zamanlayici(tmp_path, saat, ates_edilsin_mi=lambda ad, r: evde["mi"]
                     is True)
    z.tik()
    assert suruculer["sari"].cagrilar == []
    assert not (tmp_path / "durum" / "zamanlayici.json").exists()
    saat.git("2026-12-21 19:00")
    evde["mi"] = True
    z.tik()
    assert suruculer["sari"].cagrilar == [("parlaklik", 60)]


def test_calistir_ev_zamanlayici_0_ile_baslatmaz(monkeypatch, tmp_path):
    monkeypatch.setenv("EV_ZAMANLAYICI", "0")
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path / "durum"))
    assert _calistir(monkeypatch, ILK) is None
    assert _zamanlayici_parcaciklari() == []
    assert not (tmp_path / "durum").exists()


def test_onizleme_zamanlayici_baslatmaz(monkeypatch):
    """panel_demo kendi kur()'unu cagirir, calistir()'i degil: sahte
    cihazli onizlemede hicbir sey kendi kendine atesleyemez."""
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    panel_demo.kur()
    assert sunucu._ZAMANLAYICI is None
    assert _zamanlayici_parcaciklari() == []
    kaynak = open(panel_demo.__file__, encoding="utf-8").read()
    assert "zamanlayici" not in kaynak and "sunucu.calistir" not in kaynak


# --- ornek dosyadaki zamanli rutinler (ev/rutinler.ornek.json) ---

@pytest.fixture()
def ornek(tmp_path, monkeypatch):
    """ev/cihazlar.ornek.json + ev/rutinler.ornek.json (yalniz okunur;
    duzenleme tmp'deki kopyaya), sahte lambalar."""
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    cihazlar, _ = kayit.yukle(ornekler.CIHAZLAR, tmp_path / "yok.json",
                              ogrenilen_dosya=False)
    kopya = tmp_path / "rutinler.json"
    kopya.write_bytes(ornekler.RUTINLER.read_bytes())
    suruculer = {k: SahteIsik(c, {}) for k, c in cihazlar.items()}
    sunucu.kur(cihazlar, {}, suruculer, rutin.yukle(kopya),
               saglik.SaglikTakibi(suruculer, cihazlar), rutin_dosyasi=kopya)
    return cihazlar, suruculer, kopya


def test_ornek_aksam_isigi(ornek):
    _, suruculer, _ = ornek
    r = sunucu._RUTINLER["aksam_isigi"]
    assert r["baslik"] == "Akşam ışığı" and r["tetik"] == []
    assert rutin.zaman_al(r) == ({"tur": "gun_batimi", "kayma_dk": -15}, None)
    assert r["kosul"] == {"lambader": "kapaliysa",
                          "renkli_lamba": "kapaliysa"}

    suruculer["lambader"].acik = True           # evdeyim, lambader yaniyor
    sonuc = sunucu._rutin_calistir("aksam_isigi")
    assert sonuc["ozet"] == "akşam ışığı — tamam"
    assert suruculer["lambader"].cagrilar == []
    assert suruculer["renkli_lamba"].cagrilar == [("renk_sicakligi", 2700),
                                                  ("parlaklik", 60)]
    dokunulan = {k for k, s in suruculer.items() if s.cagrilar}
    assert dokunulan == {"renkli_lamba"}


def test_ornek_gece_kisma(ornek):
    _, suruculer, _ = ornek
    r = sunucu._RUTINLER["gece_kisma"]
    assert r["baslik"] == "Gece kısma" and r["tetik"] == []
    assert rutin.zaman_al(r) == ({"tur": "saat", "saat": "01:00",
                                  "gec_kalma_dk": 180}, None)
    assert r["kosul"] == {"lambader": "aciksa", "salon_avize": "aciksa"}
    assert "tv" not in {e["cihaz"] for e in r["eylemler"]}

    # lambader ve TV acik, avize "iyi geceler" ile kapatilmis
    for kimlik in ("lambader", "tv"):
        suruculer[kimlik].acik = True
    sonuc = sunucu._rutin_calistir("gece_kisma")
    assert sonuc["ozet"] == "gece kısma — tamam"
    assert suruculer["lambader"].cagrilar == [("parlaklik", 15)]
    assert suruculer["salon_avize"].cagrilar == []      # kapali kalir
    assert suruculer["salon_avize"].acik is False
    assert suruculer["tv"].cagrilar == [] and suruculer["tv"].acik is True
    dokunulan = {k for k, s in suruculer.items() if s.cagrilar}
    assert dokunulan == {"lambader"}


def test_ornek_zamanli_rutinler_sesli_komutlari_golgelemez(ornek):
    cihazlar, _, _ = ornek
    tetikler = rutin.tetik_listesi(sunucu._RUTINLER)
    assert komut_ev.eslestir("iyi geceler", cihazlar, tetikler) == {
        "tur": "rutin", "ad": "iyi_geceler"}
    assert komut_ev.eslestir("günaydın", cihazlar, tetikler) == {
        "tur": "rutin", "ad": "gunaydin"}
    for soz in ("gece kısma", "gece kisma", "akşam ışığı"):
        sonuc = komut_ev.eslestir(soz, cihazlar, tetikler)
        assert sonuc is None or sonuc.get("ad") not in ("gece_kisma",
                                                        "aksam_isigi")


def test_ornek_zamanli_rutinler_denetimden_gecer(ornek):
    """Panelin yollayacagi bicimde yeniden kaydedilebilir, dosya degismez;
    ne ornek dosya ne kullanicinin ev/rutinler.json'u degisir."""
    _, _, kopya = ornek
    once = json.loads(kopya.read_text(encoding="utf-8"))
    ornek_once = ornekler.hal(ornekler.RUTINLER)
    kullanici_once = ornekler.hal(rutin.RUTIN_DOSYA)
    for ad in ("aksam_isigi", "gece_kisma", "gunaydin"):
        ozet = sunucu._rutin_ozeti()[ad]
        assert ozet["zaman"] and ozet["sonraki"] is None
        sunucu._rutin_guncelle(ad, ozet)
    assert sunucu._rutin_ozeti()["gece_kisma"]["kosul"]
    assert json.loads(kopya.read_text(encoding="utf-8")) == once
    assert ornekler.hal(ornekler.RUTINLER) == ornek_once
    assert ornekler.hal(rutin.RUTIN_DOSYA) == kullanici_once


def test_ornek_zamanli_rutinler_ne_zaman(ornek, tmp_path):
    """Pazartesi oglen: aksam isigi bugun gun batimindan 15 dk once, gece
    kisma gece 01:00'de, gunaydin (hafta ici) ertesi sabah; cuma oglen
    gunaydin hafta sonunu atlar."""
    saat = SahteSaat("2026-12-21 12:00")         # pazartesi
    z = _zamanlayici(tmp_path, saat)
    aksam = z.sonraki("aksam_isigi", sunucu._RUTINLER["aksam_isigi"])
    gece = z.sonraki("gece_kisma", sunucu._RUTINLER["gece_kisma"])
    sabah = z.sonraki("gunaydin", sunucu._RUTINLER["gunaydin"])
    assert abs(aksam - an("2026-12-21 17:23:47")) < 60
    assert gece == an("2026-12-22 01:00")
    assert sabah == an("2026-12-22 07:30")
    cuma = _zamanlayici(tmp_path, SahteSaat("2026-12-25 12:00"))
    assert cuma.sonraki("gunaydin", sunucu._RUTINLER["gunaydin"]) == \
        an("2026-12-28 07:30")
