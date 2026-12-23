"""Dinleyicide muzik modu kancalari + SIGTERM. Sahte kaynak/STT/sohbet
(test_ses_dinleyici.py'dekilerin esi), sahte lambalar; ag yok.

Ana garanti: mod ACIKKEN STT cagrilmaz, sohbet/ev koprusu calismaz, gunluk sayac artmaz; mod bitince dinleyici eski haline doner."""
import os
import signal
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import muzik_sentetik as sentetik
from ses import dinleyici, muzik_modu
from ses.muzik_modu import MuzikModu

SESSIZ = np.zeros(4000, dtype=np.float32)
KONUSMA = np.full(4000, 0.2, dtype=np.float32)


class Saat:
    def __init__(self):
        self.an = 900.0

    def __call__(self):
        return self.an


class SahteLamba:
    aile, aralik_sn, gecikme_sn = "wiz", 0.2, 0.0

    def __init__(self, kimlik):
        self.kimlik = kimlik
        self.durum = {"acik": True, "parlaklik": 60, "renk": "#ffaa00"}
        self.komutlar, self.olaylar = [], []

    def goruntu_al(self):
        self.olaylar.append("goruntu")
        return dict(self.durum)

    def baslat(self):
        self.olaylar.append("baslat")

    def gonder(self, *komut):
        self.komutlar.append(komut)

    def geri_yukle(self, goruntu):
        self.olaylar.append("geri_yukle")

    def kapat(self):
        self.olaylar.append("kapat")


class DugumKaynagi:
    """Cihaz uyandirmali kaynak: uyanmalar/durdurmalar hangi oku() sirasinda
    (0'dan) gelir. Her oku() sahte saati 0.25 sn ilerletir."""
    cihaz_uyandirma = True

    def __init__(self, parcalar, saat, uyanmalar=(0,), durdurmalar=()):
        self._parcalar = list(parcalar)
        self._saat = saat
        self._uyanmalar, self._durdurmalar = set(uyanmalar), set(durdurmalar)
        self._okunan = -1
        self.olaylar = []
        self.kopuk = False
        self.bir_kez_baglandi = True   # dugume bu calismada baglanildi

    def oku(self):
        self._okunan += 1
        self._saat.an += 0.25
        return self._parcalar.pop(0) if self._parcalar else None

    def uyanma_al(self):
        if self._okunan in self._uyanmalar:
            self._uyanmalar.discard(self._okunan)
            return "Okay Nabu"
        return None

    def durdurma_al(self):
        if self._okunan in self._durdurmalar:
            self._durdurmalar.discard(self._okunan)
            return True
        return None

    def bosalt(self):
        self.olaylar.append("bosalt")

    def konusma_basladi(self):
        self.olaylar.append("konusma")

    def dusunuyor(self):
        self.olaylar.append("dusunuyor")

    def dinleme_bitti(self):
        self.olaylar.append("dinleme_bitti")

    def oturum_bitti(self):
        self.olaylar.append("bitti")

    def dinlemeyi_ac(self):
        self.olaylar.append("dinlemeyi_ac")

    def dinlemeyi_kapat(self):
        self.olaylar.append("dinlemeyi_kapat")


class SahteStt:
    def __init__(self, metinler):
        self._metinler = list(metinler)
        self.cagri = 0

    def cozumle(self, ses, ornek_hizi):
        self.cagri += 1
        return self._metinler.pop(0) if self._metinler else ""


class SahteTts:
    def __init__(self):
        self.soylenenler = []

    def soyle(self, metin):
        self.soylenenler.append(metin)


class SahteSohbet:
    def __init__(self):
        self.olaylar = []
        self._mesgul = False

    def baslat(self, selam=True):
        self.olaylar.append("baslat")

    def selam_ver(self):
        self.olaylar.append("selam")

    def cevapla(self, metin):
        self.olaylar.append(("cevapla", metin))

    def kes(self):
        self.olaylar.append("kes")

    def mesgul(self):
        return self._mesgul

    def kapat_istendi(self):
        return False

    def zamanasimi_mi(self):
        return False

    def bitir(self):
        self.olaylar.append("bitir")


class SahteSayac:
    def __init__(self):
        self.sayi = 0

    def artir(self):
        self.sayi += 1

    def asildi_mi(self):
        return False


class Duzen:
    """Dinleyici + gercek MuzikModu (es zamanli, sahte saat ve lambalar)."""

    def __init__(self, parcalar, metinler, uyanmalar=(0,), durdurmalar=(),
                 sohbet=True, **mod_kw):
        self.saat = Saat()
        self.lambalar = [SahteLamba("a"), SahteLamba("b")]
        self.mod = MuzikModu(lambda: self.lambalar, saat=self.saat,
                             arka_planda=False, **mod_kw)
        self.kaynak = DugumKaynagi(parcalar, self.saat, uyanmalar,
                                   durdurmalar)
        self.stt = SahteStt(metinler)
        self.tts = SahteTts()
        self.sohbet = SahteSohbet() if sohbet else None
        self.sayac = SahteSayac()
        self.ev = []
        self.d = dinleyici.Dinleyici(
            self.kaynak, self.stt,
            tts=self.tts, sessiz_parca=3, sohbet=self.sohbet,
            sayac=self.sayac, ev_komut=lambda m: self.ev.append(m) or None,
            muzik=self.mod)

    def adimla(self, adet):
        for _ in range(adet):
            if not self.d.adim():
                return False
        return True


AC_TURU = [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]   # "müzik modunu aç"


def test_sesli_komutla_mod_acilir_tur_kapandiktan_sonra_baslar():
    z = Duzen(AC_TURU + [SESSIZ] * 6, ["müzik modunu aç"])
    z.adimla(5)   # cumle bitti, islendi
    assert z.stt.cagri == 1
    assert z.tts.soylenenler == ["Müzik modu açılıyor."]
    assert z.sohbet.olaylar == ["baslat"]      # Claude'a gitmedi
    assert z.ev == []                          # ev katmanina gitmedi
    # tur dugumde kapandi, SONRA uyandirmasiz dinleme acildi (sira onemli:
    # dugum mesgulken gelen "dinle" istegi dusuyor)
    z.adimla(4)
    olaylar = z.kaynak.olaylar
    assert "bitti" in olaylar and "dinlemeyi_ac" in olaylar
    assert olaylar.index("bitti") < olaylar.index("dinlemeyi_ac")
    assert z.mod.acik
    assert z.lambalar[0].olaylar == ["goruntu", "baslat"]


def test_mod_acikken_ses_yaziya_dokulmez_sayac_artmaz_sohbet_calismaz():
    z = Duzen(AC_TURU + [SESSIZ] * 3 + [KONUSMA] * 60,
              ["müzik modunu aç", "BU CAGRILMAMALI"], uyanmalar=(0, 9))
    z.adimla(10)
    assert z.mod.acik
    stt, sayac = z.stt.cagri, z.sayac.sayi
    sohbet = list(z.sohbet.olaylar)
    z.adimla(55)                                # 14 sn "konusma" duzeyinde ses
    assert z.mod.acik
    assert z.stt.cagri == stt                   # STT yok
    assert z.sayac.sayi == sayac                # gunluk sayac ayni
    assert z.sohbet.olaylar == sohbet           # sohbet yok
    assert z.ev == []
    assert z.d._biriken == []                   # konusma biriktirilmiyor


def test_mod_acikken_dugumun_akis_baslangici_konusma_turu_acmaz():
    """Surekli akis baslarken dugum 'uyandi' der; bu bir komut turu DEGIL."""
    z = Duzen(AC_TURU + [SESSIZ] * 3 + [KONUSMA] * 20, ["müzik modunu aç"],
              uyanmalar=(0, 9))
    z.adimla(20)
    assert z.mod.acik
    assert z.mod.ozet()["akis"] == "akiyor"
    assert z.d._cihaz_tur is None
    assert z.stt.cagri == 1
    assert "selam" not in z.sohbet.olaylar       # "Efendim?" denmedi


def test_dugum_akisi_durdurunca_mod_biter_dinleyici_normale_doner():
    """ "Okay Nabu" / dugme: akis kesilir, 2 sn sonra mod biter; sonraki
    uyanmada her zamanki komut turu calisir."""
    parcalar = (AC_TURU + [SESSIZ] * 3 + [KONUSMA] * 30      # 0..37
                + [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    z = Duzen(parcalar, ["müzik modunu aç", "saat kaç"],
              uyanmalar=(0, 9, 38), durdurmalar=(20,))
    z.adimla(20)
    assert z.mod.acik
    z.adimla(12)                                # 20. okumada durdu, +2 sn
    assert not z.mod.acik
    assert z.mod.son_neden == "düğümden durduruldu"
    assert "dinlemeyi_kapat" in z.kaynak.olaylar
    for l in z.lambalar:
        assert l.olaylar[-2:] == ["geri_yukle", "kapat"]
    assert z.stt.cagri == 1                     # arada STT yok
    z.adimla(len(parcalar) - 32)
    assert z.stt.cagri == 2                     # normal tur calisti
    assert ("cevapla", "saat kaç") in z.sohbet.olaylar


def test_ses_dugumu_koparsa_mod_mac_mikrofonuna_dusmeden_once_biter():
    z = Duzen(AC_TURU + [SESSIZ] * 3 + [KONUSMA] * 10, ["müzik modunu aç"],
              uyanmalar=(0, 9))
    yedek = []
    z.d._yedek_kaynak_kur = lambda: yedek.append(1) or None
    z.adimla(12)
    assert z.mod.acik
    z.kaynak.kopuk = True
    z.adimla(1)
    assert not z.mod.acik
    assert z.mod.son_neden == "ses düğümü koptu"
    assert yedek == [1]                         # dusus yolu yine calisti
    assert z.lambalar[0].olaylar[-2:] == ["geri_yukle", "kapat"]
    komut_sayisi = len(z.lambalar[0].komutlar)
    z.adimla(3)
    assert len(z.lambalar[0].komutlar) == komut_sayisi   # baska komut yok


def test_kaynak_biterse_mod_kapanir_lambalar_geri_yuklenir():
    z = Duzen(AC_TURU + [SESSIZ] * 3 + [KONUSMA] * 5, ["müzik modunu aç"],
              uyanmalar=(0, 9))
    assert z.adimla(40) is False
    assert not z.mod.acik
    assert z.lambalar[0].olaylar[-2:] == ["geri_yukle", "kapat"]


def test_mod_icinde_hata_dinleyiciyi_oldurmez_mod_kapanir(capsys):
    z = Duzen(AC_TURU + [SESSIZ] * 3 + [KONUSMA] * 10, ["müzik modunu aç"],
              uyanmalar=(0, 9))
    z.adimla(10)
    z.mod.parca = lambda parca: 1 / 0
    assert z.adimla(1) is True
    assert not z.mod.acik
    assert "muzik modunda sorun" in capsys.readouterr().out
    assert z.lambalar[0].olaylar[-2:] == ["geri_yukle", "kapat"]
    assert "dinlemeyi_kapat" in z.kaynak.olaylar
    assert z.adimla(3) is True                  # dinleyici yasiyor


def test_http_ile_acma_bostayken_hemen_baslar_ve_http_ile_kapanir():
    z = Duzen([SESSIZ] * 12, [], uyanmalar=())
    z.adimla(2)
    z.mod.ac_iste()                             # POST /muzik/ac
    z.adimla(1)
    assert z.mod.acik
    assert z.kaynak.olaylar == ["dinlemeyi_ac"]
    assert z.stt.cagri == 0
    z.adimla(3)
    z.mod.kapat_iste()                          # POST /muzik/kapat
    z.adimla(1)
    assert z.kaynak.olaylar[-2:] == ["dinlemeyi_kapat", "bosalt"]
    assert z.lambalar[0].olaylar[-2:] == ["geri_yukle", "kapat"]
    assert z.d._muzik_acikti is False


def test_http_ile_acma_acik_konusma_turunu_bolmez():
    """Kullanici komut soylerken panelden 'ac' gelirse tur bitene kadar
    beklenir."""
    z = Duzen([KONUSMA, KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]
              + [SESSIZ] * 6, ["bugün hava nasıl"])
    z.adimla(2)
    z.mod.ac_iste()
    z.adimla(2)
    assert not z.mod.acik and z.mod.bekliyor    # tur suruyor
    z.adimla(8)
    assert ("cevapla", "bugün hava nasıl") in z.sohbet.olaylar
    assert z.mod.acik


def test_claude_konusurken_mod_baslamaz():
    z = Duzen([SESSIZ] * 10, [], uyanmalar=())
    z.sohbet._mesgul = True
    z.mod.ac_iste()
    z.adimla(3)
    assert z.mod.bekliyor
    z.sohbet._mesgul = False
    z.adimla(1)
    assert z.mod.acik


def test_mod_kapaliyken_kapat_komutu_sesli_cevaplanir_baska_bir_sey_olmaz():
    z = Duzen(AC_TURU + [SESSIZ] * 3, ["müzik modunu kapat"])
    z.adimla(8)
    assert z.tts.soylenenler == ["Müzik modu zaten kapalı."]
    assert not z.mod.acik and not z.mod.bekliyor
    assert z.sohbet.olaylar == ["baslat"]
    assert z.lambalar[0].olaylar == []


def test_muzik_komutu_olmayan_cumleler_eskisi_gibi_akar():
    z = Duzen(AC_TURU + [SESSIZ] * 3, ["ışıkları kapat"])
    z.adimla(8)
    assert z.ev == ["ışıkları kapat"]           # ev katmanina soruldu
    assert ("cevapla", "ışıkları kapat") in z.sohbet.olaylar
    assert not z.mod.bekliyor


def test_sohbetsiz_eski_yolda_da_muzik_komutu_calisir():
    saat = Saat()
    lamba = SahteLamba("a")
    mod = MuzikModu(lambda: [lamba], saat=saat, arka_planda=False)

    class DuzKaynak:
        def __init__(self, parcalar):
            self._p = list(parcalar)

        def oku(self):
            saat.an += 0.25
            return self._p.pop(0) if self._p else None

    tts = SahteTts()
    d = dinleyici.Dinleyici(
        DuzKaynak([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ] + [KONUSMA] * 8),
        SahteStt(["müzik modunu aç", "OLMAZ"]), tts=tts, sessiz_parca=3, muzik=mod)
    for _ in range(10):
        d.adim()
    assert tts.soylenenler == ["Müzik modu açılıyor."]
    assert mod.acik
    assert d._stt.cagri == 1
    assert mod._beslenen > 0          # musluksuz kaynak: parcalar analizciye


def test_muzik_verilmezse_davranis_degismez():
    """muzik=None (varsayilan): "müzik modunu aç" siradan bir cumledir."""
    saat = Saat()
    kaynak = DugumKaynagi(AC_TURU + [SESSIZ] * 3, saat)
    sohbet = SahteSohbet()
    d = dinleyici.Dinleyici(kaynak, SahteStt(["müzik modunu aç"]), sessiz_parca=3,
                            sohbet=sohbet)
    for _ in range(8):
        d.adim()
    assert ("cevapla", "müzik modunu aç") in sohbet.olaylar


def test_uctan_uca_tekno_calarken_lambalar_oynar_sonra_geri_yuklenir():
    ses = sentetik.mikrofon_gibi(sentetik.tekno(128, 15))
    parcalar = [ses[i:i + 4000] for i in range(0, len(ses) - 3999, 4000)]
    z = Duzen([SESSIZ] * 2 + parcalar + [SESSIZ] * 4, [], uyanmalar=(3,))
    z.adimla(1)
    z.mod.ac_iste()
    z.adimla(1 + len(parcalar))
    assert z.mod.acik
    assert z.stt.cagri == 0 and z.sayac.sayi == 0
    ozet = z.mod.ozet()
    assert ozet["ses"]["tempo_bpm"] == pytest.approx(128, rel=0.03)
    assert ozet["isik"]["stil"] == "enerjik"
    for l in z.lambalar:
        assert len(l.komutlar) >= 5
    z.mod.kapat_iste()
    z.adimla(2)
    for l in z.lambalar:
        assert l.olaylar[-2:] == ["geri_yukle", "kapat"]


# --- SIGTERM: `kill` de Ctrl+C gibi temiz kapatsin ---

@pytest.fixture
def sigterm_korumasi():
    """Test sinyal ayarini kirletmesin: eski isleyici geri konur."""
    eski = signal.getsignal(signal.SIGTERM)
    yield
    signal.signal(signal.SIGTERM, eski)


def test_sigterm_keyboardinterrupt_gibi_yukari_cikar(sigterm_korumasi):
    dinleyici._sigterm_kur()
    with pytest.raises(KeyboardInterrupt):
        os.kill(os.getpid(), signal.SIGTERM)
        for _ in range(1000):   # isleyici bir sonraki bayt kodunda calisir
            pass
    # tek atimlik: ikinci TERM varsayilan davranisa (oldurme) doner
    assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL


def test_sigterm_dinleme_dongusunden_cikar_finally_calisir(sigterm_korumasi):
    """main()'deki akisin esi: dongu SIGTERM'de KeyboardInterrupt ile
    kirilir ve `finally` temizligi calisir."""
    temizlik = []

    class KendiniOlduren:
        def __init__(self):
            self.adim_sayisi = 0

        def adim(self):
            self.adim_sayisi += 1
            if self.adim_sayisi == 3:
                os.kill(os.getpid(), signal.SIGTERM)
            return True

    d = KendiniOlduren()
    dinleyici._sigterm_kur()
    try:
        with pytest.raises(KeyboardInterrupt):
            try:
                dinleyici._dinle_dongusu(d)
            finally:
                temizlik.append("calisti")
    finally:
        pass
    assert temizlik == ["calisti"]
    assert d.adim_sayisi <= 5


def test_sigterm_modul_ice_aktarilinca_kurulmaz():
    """Isleyiciyi yalniz main() kurar (testler / baska programlar sinyal
    ayari degismis bulmasin)."""
    import importlib
    eski = signal.getsignal(signal.SIGTERM)
    importlib.reload(dinleyici)
    assert signal.getsignal(signal.SIGTERM) == eski


def test_sigterm_ana_is_parcacigi_disinda_sessizce_gecer():
    import threading
    hatalar = []

    def kos():
        try:
            dinleyici._sigterm_kur()
        except Exception as hata:
            hatalar.append(hata)
    p = threading.Thread(target=kos)
    p.start()
    p.join()
    assert hatalar == []


def test_main_muzik_modunu_finallyde_kapatir_kaynak_kodu():
    """main() gercek cihaz ister, kosturulamaz; baglantinin yerinde oldugu
    kaynaktan dogrulanir: mod Dinleyici'ye verilir, SIGTERM kurulur,
    finally'de kapat + bekle cagrilir."""
    import inspect
    kod = inspect.getsource(dinleyici.main)
    assert "muzik=muzik_modu_nesnesi" in kod
    son = kod[kod.index("_sigterm_kur()"):]
    assert son.index("finally:") < son.index("muzik_modu_nesnesi.kapat(")
    assert son.index("muzik_modu_nesnesi.kapat(") < son.index(
        "muzik_modu_nesnesi.bekle(")


def test_dugum_akisi_hic_baslatmazsa_mod_vazgecer_ve_normale_doner():
    """Anahtar acildi ama dugum akisi baslatmadi (mesguldu): uc denemeden
    sonra mod kapanir, lambalar geri yuklenir, dinleyici normal calisir."""
    z = Duzen([SESSIZ] * 60, [], uyanmalar=())
    z.mod.ac_iste()
    z.adimla(50)
    assert not z.mod.acik
    assert z.mod.son_neden == "ses akışı başlamadı"
    assert z.kaynak.olaylar.count("dinlemeyi_ac") == muzik_modu.AKIS_DENEME
    assert z.lambalar[0].olaylar[-2:] == ["geri_yukle", "kapat"]
    assert z.stt.cagri == 0
