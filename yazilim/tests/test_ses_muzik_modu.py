"""Muzik modu yapistiricisi: komut cozumu, akis bekcisi, zaman koprusu,
arka plan gonderici, HTTP kumanda. Sahte dugum, sahte lamba, sahte saat;
soket yalniz bu makinede (127.0.0.1, rastgele port)."""
import http.client
import json
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import muzik_sentetik as sentetik
from ses import muzik_modu, muzik_sef
from ses.muzik_modu import ArkaPlanLamba, KontrolSunucu, MuzikModu, komut_coz

FS = 16000


class Saat:
    def __init__(self):
        self.an = 500.0

    def __call__(self):
        return self.an


class SahteLamba:
    aile = "wiz"
    aralik_sn = 0.2
    gecikme_sn = 0.0

    def __init__(self, kimlik, acik=True):
        self.kimlik = kimlik
        self.durum = {"acik": acik, "parlaklik": 60, "renk": "#ffaa00"}
        self.komutlar = []
        self.olaylar = []

    def goruntu_al(self):
        self.olaylar.append("goruntu")
        return dict(self.durum)

    def baslat(self):
        self.olaylar.append("baslat")

    def gonder(self, rgb, parlaklik, gecis_ms):
        self.komutlar.append((rgb, parlaklik, gecis_ms))

    def geri_yukle(self, goruntu):
        self.olaylar.append(("geri_yukle", dict(goruntu)))

    def kapat(self):
        self.olaylar.append("kapat")


class SahteDugum:
    """Cihaz uyandirmali AgKaynagi'nin muzik modunun kullandigi yuzu."""
    cihaz_uyandirma = True

    def __init__(self):
        self.cagrilar = []
        self.ham_alici = None

    def dinlemeyi_ac(self):
        self.cagrilar.append("ac")

    def dinlemeyi_kapat(self):
        self.cagrilar.append("kapat")


def _mod(saat=None, lambalar=None, **kw):
    saat = saat or Saat()
    lambalar = lambalar if lambalar is not None else [SahteLamba("a"),
                                                      SahteLamba("b")]
    mod = MuzikModu(lambda: lambalar, saat=saat, arka_planda=False, **kw)
    return mod, saat, lambalar


def _ac(mod, kaynak=None, stil=None):
    mod.ac_iste(stil)
    mod.baslat(kaynak)
    return mod


# --- komut cozumu ---

@pytest.mark.parametrize("metin,beklenen", [
    ("müzik modunu aç", ("ac", None)),
    ("Müzik modunu açar mısın", ("ac", None)),
    ("MÜZİK MODU", ("ac", None)),
    ("müzik modunu başlat", ("ac", None)),
    ("ışıklar müziğe uysun", ("ac", None)),
    ("ışıkları müziğe göre yap", ("ac", None)),
    ("disko modunu aç", ("ac", "enerjik")),
    ("müzik modu romantik olsun", ("ac", "sakin")),
    ("müzik modunu tekno yap", ("ac", "enerjik")),
    ("müzik modunu otomatik yap", ("ac", "otomatik")),
    ("müzik modunu kapat", ("kapat", None)),
    ("Müzik modunu kapatır mısın?", ("kapat", None)),
    ("müzik ışıklarını söndür", ("kapat", None)),
    ("müzik modundan çık", ("kapat", None)),
    ("müzik modunu durdur", ("kapat", None)),
])
def test_komut_cozulur(metin, beklenen):
    assert komut_coz(metin) == beklenen


@pytest.mark.parametrize("metin", [
    "", None, "ışıkları kapat", "ışıkları aç", "müzik aç", "müziği kapat",
    "salon ışığını kırmızı yap", "modunu aç", "müzik modu açık mı",
    "müzik modunu açma", "müzik modu nedir biliyor musun",
    "dün akşam müzik modundaki ışıklar çok güzeldi bence de öyle",
    "perdeyi kapat", "bugün hava nasıl",
])
def test_muzik_komutu_olmayan_cumleler_dokunulmaz(metin):
    assert komut_coz(metin) is None


def test_komut_sesli_cevap_dondurur_ve_durumu_degistirir():
    mod, _, _ = _mod()
    assert mod.komut("bugün hava nasıl") is None
    assert mod.durum == "kapali"
    assert mod.komut("müzik modunu kapat") == "Müzik modu zaten kapalı."
    assert mod.komut("müzik modunu aç") == "Müzik modu açılıyor."
    assert mod.bekliyor and not mod.acik
    assert mod.komut("müzik modunu kapat") == "Müzik modunu kapattım."
    assert mod.durum == "kapali"


def test_acikken_tekrar_ac_ve_stil_degistir():
    mod, saat, _ = _mod()
    _ac(mod)
    assert mod.komut("müzik modunu aç") == "Müzik modu zaten açık."
    assert mod.komut("müzik modu romantik olsun") == \
        "Işıklar sakin stile geçti."
    assert mod.ozet()["isik"]["stil_secimi"] == "sakin"
    assert mod.komut("müzik modunu otomatik yap") == \
        "Işıklar otomatik stile geçti."
    assert mod.ozet()["isik"]["stil_secimi"] == "otomatik"


def test_yeni_kapanan_mod_icin_kapat_denince_kapattim_der():
    """ "Okay Nabu" modu zaten bitirdi; ardindan gelen "müzik modunu kapat"
    'zaten kapalı' diye terslemesin."""
    mod, saat, _ = _mod()
    _ac(mod)
    mod.kapat("düğümden durduruldu")
    saat.an += 10
    assert mod.komut("müzik modunu kapat") == "Müzik modunu kapattım."
    saat.an += 60
    assert mod.komut("müzik modunu kapat") == "Müzik modu zaten kapalı."


# --- acma / kapama ve lambalar ---

def test_acilinca_goruntu_alinir_kapaninca_geri_yuklenir(tmp_path):
    depo = muzik_sef.GoruntuDeposu(tmp_path / "g.json")
    mod, saat, lambalar = _mod(depo=depo)
    _ac(mod)
    assert mod.acik
    assert depo.yol.exists()
    for l in lambalar:
        assert l.olaylar == ["goruntu", "baslat"]
    mod.kapat("istek")
    assert not mod.acik and mod.son_neden == "istek"
    for l in lambalar:
        assert ("geri_yukle", l.durum) in l.olaylar
        assert l.olaylar[-1] == "kapat"
    assert not depo.yol.exists()
    mod.kapat("istek")  # ikinci kez: zararsiz
    assert sum(1 for o in lambalar[0].olaylar if o[0] == "geri_yukle") == 1


def test_acik_lamba_yoksa_mod_acilmaz():
    mod, _, lambalar = _mod(lambalar=[SahteLamba("a", acik=False)])
    _ac(mod)
    assert not mod.acik
    assert mod.son_neden == "açık lamba yok"
    assert lambalar[0].olaylar == ["goruntu", "kapat"]


def test_lambalar_kurulamazsa_mod_acilmaz():
    def patla():
        raise ImportError("ev paketi yok")
    mod = MuzikModu(patla, saat=Saat(), arka_planda=False)
    _ac(mod)
    assert not mod.acik
    assert "ImportError" in mod.son_neden


def test_sef_patlarsa_lambalar_yine_geri_yuklenir():
    mod, saat, lambalar = _mod()
    _ac(mod)
    mod._sef.adim = lambda *a, **k: 1 / 0
    assert mod.adim() is False
    assert "ZeroDivisionError" in mod.son_neden
    assert ("geri_yukle", lambalar[0].durum) in lambalar[0].olaylar


def test_bekleyen_istek_kapat_ile_iptal_olur():
    mod, _, lambalar = _mod()
    mod.ac_iste()
    mod.kapat("vazgecildi")
    mod.baslat(None)
    assert not mod.acik and lambalar[0].olaylar == []


def test_istenen_stil_acilista_uygulanir():
    mod, _, _ = _mod()
    _ac(mod, stil="sakin")
    assert mod.ozet()["isik"]["stil_secimi"] == "sakin"
    assert mod.ac_iste("olmayan") == "Böyle bir ışık stili bilmiyorum."


# --- dugum akisi bekcisi ---

def test_acilinca_dugumde_uyandirmasiz_dinleme_acilir():
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    assert dugum.cagrilar == ["ac"]
    assert dugum.ham_alici is not None        # musluk baglandi
    assert mod.ozet()["akis"] == "bekleniyor"
    mod.akis_basladi()
    assert mod.ozet()["akis"] == "akiyor"


def test_akis_baslamazsa_anahtar_kapatilip_yeniden_acilir_sonra_vazgecilir():
    """Dugum mesgulken gelen 'dinle' istegi sessizce dusebilir."""
    mod, saat, lambalar = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    saat.an += muzik_modu.AKIS_BEKLEME_SN - 0.1
    assert mod.adim() is True
    assert dugum.cagrilar == ["ac"]
    saat.an += 0.2
    assert mod.adim() is True
    assert dugum.cagrilar == ["ac", "kapat", "ac"]
    saat.an += muzik_modu.AKIS_BEKLEME_SN
    assert mod.adim() is True
    assert dugum.cagrilar == ["ac", "kapat", "ac", "kapat", "ac"]
    saat.an += muzik_modu.AKIS_BEKLEME_SN
    assert mod.adim() is False
    assert mod.son_neden == "ses akışı başlamadı"
    assert ("geri_yukle", lambalar[0].durum) in lambalar[0].olaylar


def test_dugum_akisi_keser_ve_geri_gelmezse_mod_biter():
    """ "Okay Nabu" / orta dugme: firmware surekli akisi durdurur."""
    mod, saat, lambalar = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    mod.akis_basladi()
    saat.an += 30
    dugum.ham_alici(np.zeros(512, dtype=np.float32), None)
    mod.akis_durdu()
    saat.an += muzik_modu.DURMA_BEKLEME_SN - 0.1
    assert mod.adim() is True
    saat.an += 0.2
    assert mod.adim() is False
    assert mod.son_neden == "düğümden durduruldu"
    assert dugum.ham_alici is None            # musluk sokuldu
    assert ("geri_yukle", lambalar[0].durum) in lambalar[0].olaylar


def test_dugum_akisi_kesip_kendisi_yeniden_baslatirsa_mod_surer():
    """Surekli modda hata sonrasi dugum kendiliginden yeniden baslar."""
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    mod.akis_basladi()
    mod.akis_durdu()
    saat.an += 1.0
    mod.akis_basladi()
    saat.an += 2.0
    dugum.ham_alici(np.zeros(512, dtype=np.float32), None)
    assert mod.adim() is True
    assert mod.acik


def test_paket_gelmezse_once_yeniden_denenir_sonra_biter():
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    mod.akis_basladi()
    dugum.ham_alici(np.zeros(512, dtype=np.float32), None)
    saat.an += muzik_modu.PAKET_BEKLEME_SN + 0.1
    assert mod.adim() is True
    assert dugum.cagrilar == ["ac", "kapat", "ac"]
    saat.an += muzik_modu.PAKET_BITIR_SN
    assert mod.adim() is False
    assert mod.son_neden == "ses gelmiyor"


def test_anahtarsiz_kaynakta_bekci_calismaz():
    """Mac mikrofonu / testler: akis zaten surekli."""
    mod, saat, _ = _mod()
    _ac(mod, object())
    saat.an += 60
    mod.parca(np.zeros(4000, dtype=np.float32))
    assert mod.adim() is True


# --- ses yolu ve zaman koprusu ---

def _paketle(mod, saat, ses, alici, paket=512):
    """Sesi dugum gibi 32 ms'lik paketlerle, gercek zaman hizinda verir."""
    for i in range(0, len(ses) - paket + 1, paket):
        saat.an += paket / FS
        alici(ses[i:i + paket])


def test_musluk_varken_parca_yok_sayilir_cift_besleme_olmaz():
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    mod.parca(np.zeros(4000, dtype=np.float32))
    assert mod._beslenen == 0
    dugum.ham_alici(np.zeros(512, dtype=np.float32), None)
    assert mod._beslenen == 512


def test_kanal_secimi_ikinci_mikrofon_kanalini_kullanir():
    mod, saat, _ = _mod(kanal=1)
    dugum = SahteDugum()
    _ac(mod, dugum)
    ton = (np.sin(np.arange(FS) * 2 * np.pi * 440 / FS) * 0.05
           ).astype(np.float32)
    for i in range(0, FS, 512):
        saat.an += 0.032
        dugum.ham_alici(np.zeros(512, dtype=np.float32), ton[i:i + 512])
    assert mod.ozet()["ses"]["rms"] > 0.01     # kanal 1 analiz edildi
    mod2, saat2, _ = _mod(kanal=1)
    dugum2 = SahteDugum()
    _ac(mod2, dugum2)
    dugum2.ham_alici(ton[:512], None)          # ikinci kanal yoksa kanal 0
    assert mod2._beslenen == 512


def test_izgara_duvar_saatine_dogru_cevrilir():
    """120 BPM tik izi, ilk tik akisin 0.25. saniyesinde. Sefe verilen
    vurus anlari gercek tik anlarina (mikrofon gecikmesi dusulmus) denk
    gelmeli."""
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    bas = saat.an
    ses = sentetik.mikrofon_gibi(sentetik.tik_izi(120, 12, bas_sn=0.25))
    _paketle(mod, saat, ses, lambda p: dugum.ham_alici(p, None))
    analiz, izgara = mod._analiz_ve_izgara(saat.an)
    assert analiz.tempo_bpm == pytest.approx(120, rel=0.02)
    vurus, periyot = izgara
    assert periyot == pytest.approx(0.5, rel=0.02)
    # paket varisi = son orneginin ani; tikler bas + 0.25 + k * 0.5'te
    hata = (vurus + muzik_modu.MIK_GECIKME_SN - (bas + 0.25)) % 0.5
    hata = min(hata, 0.5 - hata)
    assert hata < 0.03


def test_ag_gecikmesi_oynasa_da_izgara_en_erken_varisa_gore_kurulur():
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    bas = saat.an
    ses = sentetik.mikrofon_gibi(sentetik.tik_izi(120, 12, bas_sn=0.25))
    rng = np.random.default_rng(3)
    gercek = saat.an
    for i in range(0, len(ses) - 511, 512):
        gercek += 0.032
        # her 10 paketten biri zamaninda, digerleri 0-60 ms gec
        saat.an = gercek + (0.0 if (i // 512) % 10 == 0
                            else float(rng.uniform(0, 0.06)))
        dugum.ham_alici(ses[i:i + 512], None)
    _, (vurus, _) = mod._analiz_ve_izgara(saat.an)
    hata = (vurus + muzik_modu.MIK_GECIKME_SN - (bas + 0.25)) % 0.5
    assert min(hata, 0.5 - hata) < 0.03


def test_akis_kopup_gelince_analiz_temiz_baslar():
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    ses = sentetik.mikrofon_gibi(sentetik.tekno(128, 8))
    _paketle(mod, saat, ses, lambda p: dugum.ham_alici(p, None))
    assert mod.ozet()["ses"]["tempo_bpm"] is not None
    saat.an += 3.0                              # 3 sn hic paket yok
    assert mod._analiz_ve_izgara(saat.an) == (None, None)
    dugum.ham_alici(ses[:512], None)
    assert mod._beslenen == 512                 # sayac sifirdan
    assert mod.ozet()["ses"]["tempo_bpm"] is None


def test_mod_kapaliyken_gelen_ses_islenmez():
    mod, saat, _ = _mod()
    dugum = SahteDugum()
    _ac(mod, dugum)
    alici = dugum.ham_alici
    mod.kapat()
    alici(np.ones(512, dtype=np.float32), None)  # gecikmis paket
    assert mod._beslenen == 0


def test_muzikle_lambalara_komut_gider_sessizlikte_mod_biter():
    saat = Saat()
    lambalar = [SahteLamba("a"), SahteLamba("b")]
    mod = MuzikModu(lambda: lambalar, saat=saat, arka_planda=False,
                    sef_ayar={"sessiz_dinlen_sn": 3, "sessiz_bitir_sn": 8})
    _ac(mod, None)
    ses = sentetik.mikrofon_gibi(sentetik.tekno(128, 12))
    for i in range(0, len(ses) - 399, 400):     # 25 ms'lik adimlar
        saat.an += 0.025
        mod.parca(ses[i:i + 400])
        assert mod.adim() is True
    assert len(lambalar[0].komutlar) > 20
    ozet = mod.ozet()
    assert ozet["ses"]["tempo_bpm"] == pytest.approx(128, rel=0.03)
    assert ozet["isik"]["stil"] == "enerjik"
    sessiz = np.zeros(400, dtype=np.float32)
    surdu = True
    for _ in range(int(20 / 0.025)):
        saat.an += 0.025
        mod.parca(sessiz)
        surdu = mod.adim()
        if not surdu:
            break
    assert surdu is False
    assert mod.son_neden == "sessizlik"
    assert ("geri_yukle", lambalar[0].durum) in lambalar[0].olaylar


def test_kayit_secenegi_iki_kanali_wav_olarak_saklar(tmp_path):
    mod, saat, _ = _mod(kayit_klasoru=str(tmp_path))
    dugum = SahteDugum()
    _ac(mod, dugum)
    for _ in range(10):
        saat.an += 0.032
        dugum.ham_alici(np.full(512, 0.25, dtype=np.float32),
                        np.full(512, -0.5, dtype=np.float32))
    mod.kapat()
    dosyalar = list(tmp_path.glob("muzik-*.wav"))
    assert len(dosyalar) == 1
    with wave.open(str(dosyalar[0])) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (
            2, FS, 5120)
        veri = np.frombuffer(w.readframes(4), dtype="<i2").reshape(-1, 2)
    assert abs(veri[0, 0] - 8191) <= 1 and abs(veri[0, 1] + 16383) <= 1


# --- arka plan gonderici ---

def test_arka_plan_lamba_yavas_lambada_en_son_komutu_yollar():
    class Yavas(SahteLamba):
        def __init__(self):
            super().__init__("yavas")
            self.devam = threading.Event()
            self.basladi = threading.Event()

        def gonder(self, rgb, parlaklik, gecis_ms):
            self.basladi.set()
            self.devam.wait(2)
            super().gonder(rgb, parlaklik, gecis_ms)

    ham = Yavas()
    lamba = ArkaPlanLamba(ham)
    lamba.baslat()
    bas = time.monotonic()
    lamba.gonder((1, 1, 1), 10, 100)
    assert ham.basladi.wait(2)
    for p in (14, 18, 22):
        lamba.gonder((2, 2, 2), p, 100)      # lamba mesgulken biriken
    assert time.monotonic() - bas < 1.0      # gonder() hic beklemedi
    ham.devam.set()
    for _ in range(100):
        if len(ham.komutlar) == 2:
            break
        time.sleep(0.01)
    assert [p for _, p, _ in ham.komutlar] == [10, 22]  # aradakiler atildi
    assert lamba.atilan == 2
    lamba.kapat()
    assert ham.olaylar[-1] == "kapat"


class _Tikali(SahteLamba):
    """Ilk komutta takilan lamba: sirada bekleyenler birikir."""

    def __init__(self):
        super().__init__("tikali")
        self.devam = threading.Event()
        self.basladi = threading.Event()
        self.anlar = []

    def gonder(self, rgb, parlaklik, gecis_ms):
        self.anlar.append(time.monotonic())
        self.basladi.set()
        self.devam.wait(2)
        super().gonder(rgb, parlaklik, gecis_ms)


def _tikali_kos(parlakliklar):
    """Ilk komut lambada takiliyken kalanlari yollar; lambaya ulasan
    parlakliklari dondurur."""
    ham = _Tikali()
    lamba = ArkaPlanLamba(ham)
    lamba.baslat()
    lamba.gonder((1, 1, 1), parlakliklar[0], 100)
    assert ham.basladi.wait(2)
    for p in parlakliklar[1:]:
        lamba.gonder((2, 2, 2), p, 100)
    ham.devam.set()
    for _ in range(200):
        if len(ham.komutlar) == 2:
            break
        time.sleep(0.01)
    lamba.kapat()
    return [p for _, p, _ in ham.komutlar], ham


def test_atilan_komutlar_birikip_sayilmamis_buyuk_adim_olamaz():
    """Sef 50 -> 65 -> 58 -> 73 yolladi: hicbiri "buyuk adim" (>= 20)
    degil, sayilmadi. Lamba yavas oldugu icin aradakiler atildi; lambaya
    50'den sonra 73 giderse bu SAYILMAMIS 23 puanlik bir sicramadir.
    Gonderici adimi 19'a kirpar."""
    ulasan, _ = _tikali_kos([50, 65, 58, 73])
    assert ulasan == [50, 69]
    ulasan, _ = _tikali_kos([60, 50, 45, 30])
    assert ulasan == [60, 41]


def test_sefin_saydigi_buyuk_adim_kirpilmaz():
    ulasan, _ = _tikali_kos([50, 80])               # sef bunu saydi
    assert ulasan == [50, 80]
    # sayilan buyuk adim atilsa da hakki yerine gecen komuta kalir
    ulasan, _ = _tikali_kos([50, 80, 75])
    assert ulasan == [50, 75]


def test_kirpmadan_sonra_bile_gercek_parlakliga_gore_olculur():
    """Kirpma, lambanin gercek parlakligini sefin sandigindan ayirir;
    sonraki kucuk adim da GERCEK degere gore denetlenir."""
    ham = _Tikali()
    lamba = ArkaPlanLamba(ham)
    lamba.baslat()
    lamba.gonder((1, 1, 1), 50, 100)
    assert ham.basladi.wait(2)
    for p in (65, 58, 73, 88):        # sef: +15, -7, +15, +15 (hepsi kucuk)
        lamba.gonder((2, 2, 2), p, 100)
    ham.devam.set()
    for _ in range(200):
        if len(ham.komutlar) == 2:
            break
        time.sleep(0.01)
    lamba.gonder((2, 2, 2), 99, 100)  # sef: +11 (kucuk); gercek 69 -> 99
    for _ in range(200):
        if len(ham.komutlar) == 3:
            break
        time.sleep(0.01)
    lamba.kapat()
    ulasan = [p for _, p, _ in ham.komutlar]
    assert ulasan == [50, 69, 88]
    assert all(abs(b - a) < muzik_sef.BUYUK_ADIM
               for a, b in zip(ulasan, ulasan[1:]))


def test_yavas_lambada_teldeki_aralik_da_korunur():
    """Takilan komut bitince bekleyen HEMEN, onun ardindan gelen de hemen
    giderse lamba iki komutu ust uste alir. Gonderici, gercek gonderimler
    arasinda da en az aralik birakir."""
    ham = _Tikali()
    lamba = ArkaPlanLamba(ham)
    lamba.baslat()
    lamba.gonder((1, 1, 1), 50, 100)
    assert ham.basladi.wait(2)
    lamba.gonder((2, 2, 2), 52, 100)
    time.sleep(0.25)
    ham.devam.set()                   # ilk komut 0.25 sn surdu
    time.sleep(0.02)
    lamba.gonder((3, 3, 3), 54, 100)  # bekleyen gider gitmez yenisi geldi
    for _ in range(200):
        if len(ham.komutlar) == 3:
            break
        time.sleep(0.01)
    lamba.kapat()
    assert len(ham.anlar) == 3
    assert ham.anlar[2] - ham.anlar[1] >= muzik_sef.EN_AZ_ARALIK_SN - 0.005


def test_yavas_lambayla_sef_gercek_zamanda_guvenlik_sinirinda():
    """Uctan uca, gercek is parcaciklariyla: her komutu 0.3 sn suren bir
    lamba. Guvenlik kurallari sefin YOLLADIGI degil lambanin ALDIGI akista
    denetlenir."""
    class Agir(SahteLamba):
        aralik_sn = 0.2

        def __init__(self):
            super().__init__("agir")
            self.alinan = []

        def gonder(self, rgb, parlaklik, gecis_ms):
            self.alinan.append((time.monotonic(), parlaklik))
            time.sleep(0.3)

    ham = Agir()
    sarili = ArkaPlanLamba(ham)
    sef = muzik_sef.IsikSefi([sarili], stil="enerjik")
    sef.baslat()
    from ses.muzik_analiz import Analiz
    analiz = Analiz(sessiz=False, sessiz_sn=0.0, stil="enerjik",
                    tempo_bpm=128.0, seviye=0.9, rms=0.01)
    bas = time.monotonic()
    while time.monotonic() - bas < 3.0:
        simdi = time.monotonic()
        # seviye oynasin ki taban parlaklik da gezsin
        analiz.seviye = 0.2 if int((simdi - bas) * 2) % 2 else 1.0
        assert sef.adim(simdi, analiz, (bas, 60.0 / 128.0))
        time.sleep(0.025)
    sef.bitir()
    assert len(ham.alinan) >= 5
    assert sarili.atilan > 0                       # gercekten komut atildi
    anlar = [t for t, _ in ham.alinan]
    assert min(b - a for a, b in zip(anlar, anlar[1:])) >= \
        muzik_sef.EN_AZ_ARALIK_SN - 0.005
    buyukler = [t for (t, p), (_, onceki) in zip(ham.alinan[1:], ham.alinan)
                if abs(p - onceki) >= muzik_sef.BUYUK_ADIM]
    for i, t in enumerate(buyukler):
        assert sum(1 for u in buyukler[i:] if u - t < 1.0) <= \
            muzik_sef.BUYUK_ADIM_SINIRI


def test_arka_plan_lamba_hatayi_sefe_bildirir_ve_geri_yuklemede_durur():
    class Bozuk(SahteLamba):
        def gonder(self, rgb, parlaklik, gecis_ms):
            raise OSError("soket kapandi")

    ham = Bozuk("bozuk")
    lamba = ArkaPlanLamba(ham)
    lamba.baslat()
    lamba.gonder((1, 1, 1), 10, 100)
    for _ in range(100):
        if lamba._hata is not None:
            break
        time.sleep(0.01)
    with pytest.raises(OSError):
        lamba.gonder((1, 1, 1), 20, 100)
    lamba.geri_yukle({"acik": True})
    assert ham.olaylar[-1] == ("geri_yukle", {"acik": True})
    assert not lamba._parcacik.is_alive()
    assert (lamba.kimlik, lamba.aile, lamba.aralik_sn, lamba.gecikme_sn) == (
        "bozuk", "wiz", 0.2, 0.0)


def test_arka_planda_mod_uctan_uca_ve_bitince_geri_yukler():
    """Gercek is parcaciklariyla: ac, ses ver, kapat, bekle."""
    lambalar = [SahteLamba("a"), SahteLamba("b")]
    mod = MuzikModu(lambda: lambalar)
    mod.ac_iste("enerjik")
    mod.baslat(None)
    ses = sentetik.mikrofon_gibi(sentetik.tekno(128, 2))
    son = time.monotonic() + 3
    i = 0
    while time.monotonic() < son and not lambalar[0].komutlar:
        mod.parca(ses[i % (len(ses) - 4000):][:4000])
        i += 4000
        time.sleep(0.02)
    assert lambalar[0].komutlar
    mod.kapat("istek")
    mod.bekle(5)
    for l in lambalar:
        assert ("geri_yukle", l.durum) in l.olaylar
        assert l.olaylar[-1] == "kapat"
    assert mod.durum == "kapali"


def test_geri_yukleme_surerken_yeniden_acma_bekler():
    birak = threading.Event()

    class Agir(SahteLamba):
        def geri_yukle(self, goruntu):
            birak.wait(3)
            super().geri_yukle(goruntu)

    lamba = Agir("a")
    mod = MuzikModu(lambda: [lamba])
    mod.ac_iste()
    mod.baslat(None)
    for _ in range(200):
        if "baslat" in lamba.olaylar:
            break
        time.sleep(0.01)
    mod.kapat()
    mod.ac_iste()
    mod.baslat(None)            # eski geri yukleme suruyor
    assert mod.bekliyor         # henuz acilmadi: goruntu karismasin
    birak.set()
    mod.bekle(5)
    mod.baslat(None)
    assert mod.acik
    mod.kapat()
    mod.bekle(5)
    assert lamba.olaylar.count("goruntu") == 2


# --- HTTP kumanda (yalniz 127.0.0.1) ---

@pytest.fixture
def sunucu():
    mod, saat, lambalar = _mod()
    s = KontrolSunucu(mod, port=0)
    yield mod, s, lambalar
    s.kapat()


def _istek(port, yontem, yol, govde=None, basliklar=None):
    b = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        veri = json.dumps(govde).encode() if govde is not None else None
        b.request(yontem, yol, body=veri, headers=basliklar or {})
        y = b.getresponse()
        return y.status, json.loads(y.read().decode("utf-8"))
    finally:
        b.close()


def test_http_durum_ac_stil_kapat(sunucu):
    mod, s, lambalar = sunucu
    kod, govde = _istek(s.port, "GET", "/muzik")
    assert (kod, govde["durum"]) == (200, "kapali")
    kod, govde = _istek(s.port, "POST", "/muzik/ac", {"stil": "sakin"})
    assert kod == 200 and govde["durum"]["durum"] == "istendi"
    assert "açılıyor" in govde["cevap"]
    mod.baslat(None)            # dinleyicinin yapacagi
    kod, govde = _istek(s.port, "POST", "/muzik/stil/enerjik")
    assert kod == 200
    assert _istek(s.port, "GET", "/muzik")[1]["isik"]["stil_secimi"] == \
        "enerjik"
    assert _istek(s.port, "POST", "/muzik/stil/disko")[0] == 400
    kod, govde = _istek(s.port, "POST", "/muzik/kapat")
    assert kod == 200 and govde["durum"]["durum"] == "kapali"
    assert ("geri_yukle", lambalar[0].durum) in lambalar[0].olaylar
    assert _istek(s.port, "GET", "/baska")[0] == 404
    assert _istek(s.port, "POST", "/muzik/baska")[0] == 404


def test_http_baska_siteden_ve_yabanci_hosttan_istek_reddedilir(sunucu):
    mod, s, _ = sunucu
    for basliklar in ({"Origin": "http://kotu.example"},
                      {"Origin": "https://127.0.0.1"},
                      {"Host": "kotu.example"},
                      {"Host": "127.0.0.1.kotu.example:%d" % s.port}):
        assert _istek(s.port, "POST", "/muzik/ac", None, basliklar)[0] == 403
        assert _istek(s.port, "GET", "/muzik", None, basliklar)[0] == 403
    assert mod.durum == "kapali"
    assert _istek(s.port, "POST", "/muzik/ac", None,
                  {"Origin": "http://localhost:8757"})[0] == 200


def test_http_yalniz_bu_makineye_baglanir(sunucu):
    _, s, _ = sunucu
    assert s._sunucu.server_address[0] == "127.0.0.1"


@pytest.mark.parametrize("deger,sema,beklenen", [
    ("127.0.0.1:8758", False, True), ("localhost", False, True),
    ("[::1]:8758", False, True), ("192.168.1.50:8758", False, False),
    ("127.0.0.1:x", False, False), ("", False, False), (None, False, False),
    ("http://127.0.0.1:8757", True, True), ("http://kotu.example", True, False),
    ("null", True, False),
])
def test_yerel_mi(deger, sema, beklenen):
    assert muzik_modu._yerel_mi(deger, sema) is beklenen


# --- kur() ---

def test_kur_ortamdan_ayar_okur_ve_ag_kullanmaz(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    cagri = []
    mod, sunucu = muzik_modu.kur(
        ortam={"MUZIK_PORT": "0", "MUZIK_KANAL": "1", "MUZIK_TABAN": "25",
               "MUZIK_TAVAN": "bozuk", "MUZIK_SESSIZ_ESIK": "0.004"},
        lamba_kur=lambda: cagri.append(1) or [])
    assert sunucu is None                      # port 0: kumanda yok
    assert cagri == []                         # lambalar acilista KURULMAZ
    assert mod._kanal == 1
    assert mod._sef_ayar == {"taban": 25, "tavan": muzik_sef.TAVAN}
    assert mod._analizci_kur()._sessiz_esik == 0.004
    assert mod._depo.yol == tmp_path / "haaland" / "muzik_goruntu.json"


def test_kur_yarim_kalan_goruntuyu_acilista_geri_yukler(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    depo = muzik_sef.GoruntuDeposu()
    depo.yaz({"a": {"acik": True, "parlaklik": 12, "renk": "#00ff00"}})
    lamba = SahteLamba("a")
    muzik_modu.kur(ortam={"MUZIK_PORT": "0"}, lamba_kur=lambda: [lamba])
    for _ in range(200):
        if "kapat" in lamba.olaylar:
            break
        time.sleep(0.01)
    # geri yuklenir, sonra baglantisi birakilir (acik baglanti sizmasin)
    assert lamba.olaylar == [("geri_yukle", {"acik": True, "parlaklik": 12,
                                             "renk": "#00ff00"}), "kapat"]
    for _ in range(200):
        if not depo.yol.exists():
            break
        time.sleep(0.01)
    assert not depo.yol.exists()


def test_kur_port_mesgulse_kumandasiz_devam_eder(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    import socket
    tutan = socket.socket()
    tutan.bind(("127.0.0.1", 0))
    tutan.listen(1)
    try:
        port = tutan.getsockname()[1]
        mod, sunucu = muzik_modu.kur(ortam={"MUZIK_PORT": str(port)},
                                     lamba_kur=lambda: [])
    finally:
        tutan.close()
    assert sunucu is None and mod is not None
    assert "acilamadi" in capsys.readouterr().out


# --- ev katmaniyla baglanti (kayit sahte; aga cikilmaz) ---

def test_ev_lambalari_kayittan_kurulur_ve_sozlesmeye_uyar(monkeypatch):
    import socket

    def yasak(*a, **k):
        raise AssertionError("lamba kurulurken aga cikildi")

    monkeypatch.setattr(socket.socket, "connect", yasak)
    monkeypatch.setattr(socket.socket, "sendto", yasak)
    monkeypatch.setattr(socket, "create_connection", yasak)
    kok = str(Path(__file__).resolve().parents[2])
    if kok not in sys.path:
        monkeypatch.syspath_prepend(kok)
    from ev import kayit
    cihazlar = {
        "tv": {"tur": "tv", "surucu": "webos", "adres": "192.0.2.1"},
        "sol": {"tur": "isik", "surucu": "wiz", "adres": "192.0.2.10"},
        "ayna": {"tur": "isik", "surucu": "yeelight", "adres": "192.0.2.20"},
        "iris": {"tur": "isik", "surucu": "hue", "adres": "192.0.2.30",
                 "hue_id": "abc"},
    }
    monkeypatch.setattr(kayit, "yukle", lambda: (
        cihazlar, {"hue_anahtar": "sahte-anahtar-0123456789"}))
    monkeypatch.delenv("MUZIK_LAMBALAR", raising=False)
    lambalar = muzik_modu._ev_lambalari()
    assert [(l.kimlik, l.aile) for l in lambalar] == [
        ("sol", "wiz"), ("ayna", "yeelight"), ("iris", "hue")]
    for lamba in lambalar:
        sarili = ArkaPlanLamba(lamba)
        assert sarili.aralik_sn >= 0.2 and 0 < sarili.gecikme_sn < 0.5
        for ad in ("goruntu_al", "baslat", "gonder", "geri_yukle", "kapat"):
            assert callable(getattr(lamba, ad))
        assert isinstance(sarili.tani(), dict)
