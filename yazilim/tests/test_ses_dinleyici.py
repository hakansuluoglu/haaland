import inspect
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import dinleyici


class SahteKaynak:
    def __init__(self, parcalar):
        self._parcalar = list(parcalar)

    def oku(self):
        return self._parcalar.pop(0) if self._parcalar else None


class SahteStt:
    def __init__(self, metin):
        self.metin = metin
        self.cagri = 0

    def cozumle(self, ses, ornek_hizi):
        self.cagri += 1
        return self.metin


class SahteTts:
    def __init__(self):
        self.soylenenler = []

    def soyle(self, metin):
        self.soylenenler.append(metin)


SESSIZ = np.zeros(4000, dtype=np.float32)
KONUSMA = np.full(4000, 0.2, dtype=np.float32)


def _kostur(d):
    while d.adim():
        pass


def test_sessizlikte_hicbir_sey_olmaz():
    stt = SahteStt("bos")
    d = dinleyici.Dinleyici(
        SahteKaynak([SESSIZ] * 5), stt,
    )
    _kostur(d)
    assert stt.cagri == 0


def test_sohbetsiz_ve_evsiz_cumle_yaziya_dokulur_cevap_yok():
    stt = SahteStt("hava çok güzel")
    tts = SahteTts()
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        stt, tts=tts, sessiz_parca=3,
    )
    _kostur(d)
    assert stt.cagri == 1
    assert tts.soylenenler == []


# --- parca suresi tek sabitten geliyor ---------------------------------------

def test_parca_sn_sabiti_mikrofon_varsayilaniyla_ayni():
    varsayilan = inspect.signature(dinleyici.MikrofonKaynagi.__init__).parameters["parca_sn"].default
    assert varsayilan == dinleyici.PARCA_SN


# --- akustik geri besleme ----------------------------------------------------

class SahteKaynakBosaltmali(SahteKaynak):
    def __init__(self, parcalar):
        super().__init__(parcalar)
        self.bosalt_cagrildi = 0

    def bosalt(self):
        self.bosalt_cagrildi += 1


def test_onaydan_sonra_biriken_temizlenir_ve_kaynak_bosaltilir():
    kaynak = SahteKaynakBosaltmali([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ])
    tts = SahteTts()
    d = dinleyici.Dinleyici(
        kaynak, SahteStt("ışığı kapat"),
        tts=tts, sessiz_parca=3, ev_komut=lambda m: "Tamam.",
    )
    _kostur(d)
    assert tts.soylenenler == ["Okey."]   # sunucunun "Tamam."i "Okey." denir
    assert d._biriken == []
    assert d._sessiz_sayaci == 0
    assert kaynak.bosalt_cagrildi == 1


def test_onaydan_sonra_bosalt_metodu_olmayan_kaynakta_hata_olmaz():
    # SahteKaynak'ta bosalt() yok — Dinleyici bunu opsiyonel bir kanca
    # olarak ele almali, hata firlatmamali.
    tts = SahteTts()
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        SahteStt("ışığı kapat"),
        tts=tts, sessiz_parca=3, ev_komut=lambda m: "Tamam.",
    )
    _kostur(d)  # patlamamali
    assert tts.soylenenler == ["Okey."]


# --- final inceleme madde 2: dongude tek istisna oldurmemeli -------------

class _PatlayanDinleyici:
    def __init__(self, olaylar):
        self._olaylar = list(olaylar)

    def adim(self):
        olay = self._olaylar.pop(0)
        if olay == "patla":
            raise RuntimeError("stt patladi")
        if olay == "dur":
            raise KeyboardInterrupt
        return olay


def test_dongu_istisnada_durmaz_devam_eder(capsys):
    d = _PatlayanDinleyici(["patla", True, False])
    dinleyici._dinle_dongusu(d)
    cikti = capsys.readouterr().out
    assert "sorun" in cikti


def test_dongu_keyboardinterrupt_disari_firlar():
    d = _PatlayanDinleyici(["dur"])
    with pytest.raises(KeyboardInterrupt):
        dinleyici._dinle_dongusu(d)


# --- final inceleme madde 3: konusma tamponunun ust siniri ---------------

def test_uzun_surekli_ses_maks_sureyi_asinca_zorla_bitirilir():
    # Hic sessizlik yok (sessiz_parca'ya hicbir zaman ulasilmiyor) — dogal
    # yoldan _konusmayi_bitir hic cagrilmaz. MAKS_KONUSMA_SN=10sn, parca
    # basina 4000/16000=0.25sn -> tam 40 parcada (10sn) zorla bitmeli.
    # Kaynagi tam 40 parcayla sinirlandirip son parcadan sonra baska
    # birikme kalmadigindan emin oluyoruz (aksi halde akis-sonu da ayrica
    # bir kalinti flush'i tetikleyip cagri sayisini degistirebilir).
    stt = SahteStt("bos")
    parcalar = [KONUSMA] * 40
    d = dinleyici.Dinleyici(
        SahteKaynak(parcalar), stt, sessiz_parca=3,
    )
    _kostur(d)
    assert stt.cagri == 1


def test_konusma_baslarken_bilgi_basilir(capsys):
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        SahteStt("bos"), sessiz_parca=3,
    )
    _kostur(d)
    assert "duyuyorum" in capsys.readouterr().out


# --- final inceleme madde 4: mikrofon acilisi korumali --------------------

def test_mikrofon_ac_basarisizsa_none_ve_turkce_yonlendirme_basar(capsys, monkeypatch):
    def patlar(*_args, **_kwargs):
        raise OSError("cihaz yok")

    monkeypatch.setattr(dinleyici.sys, "platform", "darwin")
    monkeypatch.setattr(dinleyici, "MikrofonKaynagi", patlar)
    sonuc = dinleyici._mikrofon_ac()
    assert sonuc is None
    cikti = capsys.readouterr().out
    assert "mikrofon" in cikti.lower()
    assert "Gizlilik" in cikti


def test_mikrofon_ac_basariliysa_kaynagi_doner(monkeypatch):
    nesne = object()
    monkeypatch.setattr(dinleyici, "MikrofonKaynagi", lambda: nesne)
    assert dinleyici._mikrofon_ac() is nesne


# --- Sohbet katmani: durum makinesi -----------------------------------------

class SahteSohbet:
    def __init__(self):
        self.olaylar = []
        self.acik = False
        self._kapat = False
        self._zamanasimi = False
        self._mesgul = False

    def acik_mi(self):
        return self.acik

    def baslat(self):
        self.acik = True
        self.olaylar.append("baslat")

    def cevapla(self, metin):
        self.olaylar.append(("cevapla", metin))

    def kes(self):
        self.olaylar.append("kes")

    def mesgul(self):
        return self._mesgul

    def kapat_istendi(self):
        return self._kapat

    def zamanasimi_mi(self):
        return self._zamanasimi

    def bitir(self):
        self.acik = False
        self.olaylar.append("bitir")


class SiraliStt:
    """Her cagrida sirayla verilen metinleri dondurur."""

    def __init__(self, metinler):
        self.metinler = list(metinler)
        self.cagri = 0

    def cozumle(self, ses, ornek_hizi):
        self.cagri += 1
        return self.metinler.pop(0)


def sohbetli_dinleyici(parcalar, stt, sohbet, **kw):
    return dinleyici.Dinleyici(
        SahteKaynak(parcalar), stt, sessiz_parca=3,
        sohbet=sohbet, wake_kontrol=dinleyici.wake_mi, **kw)


KONUSMA_CUMLESI = [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]
# Asistan kendi sesinden ("Efendim?", onay) sonra SAGIR_SN boyunca dinlemez;
# gercekte kullanici o cumle bitene kadar zaten bekler.
SAGIR_BOSLUK = [SESSIZ] * int(dinleyici.SAGIR_SN / dinleyici.PARCA_SN)


def test_wake_mi_varyantlari_tanir():
    assert dinleyici.wake_mi("Haaland")
    assert dinleyici.wake_mi("haland gel buraya")
    assert dinleyici.wake_mi("Holland")          # STT'nin sik yazimi
    assert not dinleyici.wake_mi("bugün hava güzel")
    assert not dinleyici.wake_mi("")
    assert not dinleyici.wake_mi(None)


def test_beklemede_komut_yok_sayilir():
    sohbet = SahteSohbet()
    ev = []
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["ışığı kapat"]), sohbet,
                           ev_komut=lambda m: ev.append(m) or "Tamam.")
    _kostur(d)
    assert ev == []
    assert d.durum == "BEKLEME"


def test_wake_sohbeti_acar():
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["haaland"]), sohbet)
    _kostur(d)
    assert d.durum == "SOHBET"
    assert sohbet.olaylar == ["baslat"]


def test_sohbette_ev_komutu_aninda_islenir_claudea_gitmez():
    sohbet = SahteSohbet()
    ev = []
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI + SAGIR_BOSLUK + KONUSMA_CUMLESI,
        SiraliStt(["haaland", "ışığı kapat"]), sohbet,
        ev_komut=lambda m: ev.append(m) or "Tamam.")
    _kostur(d)
    assert ev == ["ışığı kapat"]
    assert not any(isinstance(o, tuple) and o[0] == "cevapla"
                   for o in sohbet.olaylar)  # komut Claude'a GITMEZ


def test_sohbette_eslesmeyen_cumle_beyne_gider():
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI + SAGIR_BOSLUK + KONUSMA_CUMLESI,
        SiraliStt(["haaland", "dün parkta ilginç bir şey gördüm"]), sohbet)
    _kostur(d)
    assert ("cevapla", "dün parkta ilginç bir şey gördüm") in sohbet.olaylar


def test_veda_beklemeye_dondurur():
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici(KONUSMA_CUMLESI + [SESSIZ],
                           SiraliStt(["haaland"]), sohbet)
    _kostur(d)
    assert d.durum == "SOHBET"
    sohbet._kapat = True     # beyin oturumu_kapat cagirdi
    d2 = sohbetli_dinleyici([SESSIZ], SiraliStt([]), sohbet)
    d2.durum = "SOHBET"
    _kostur(d2)
    assert d2.durum == "BEKLEME"
    assert "bitir" in sohbet.olaylar


def test_zamanasimi_beklemeye_dondurur():
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._zamanasimi = True
    d = sohbetli_dinleyici([SESSIZ, SESSIZ], SiraliStt([]), sohbet)
    d.durum = "SOHBET"
    _kostur(d)
    assert d.durum == "BEKLEME"
    assert "bitir" in sohbet.olaylar


# --- Sohbet katmani: 2 sn'lik wake on-kontrolu (TV freni) --------------------

def test_beklemede_uzun_konusma_ilk_2_saniyeyle_kontrol_edilir():
    # 12 parca konusma (3 sn) + sessizlik. 2 sn dolunca (8. parca) ilk 2 sn
    # STT'ye gider; wake degilse cumlenin KALANI STT'siz atilir -> STT tam
    # 1 kez cagrilir.
    stt = SiraliStt(["televizyonda haberler açık"])
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici([KONUSMA] * 12 + [SESSIZ] * 3, stt, sohbet)
    _kostur(d)
    assert stt.cagri == 1
    assert d.durum == "BEKLEME"


def test_beklemede_2sn_on_kontrol_wake_yakalarsa_sohbet_acilir():
    stt = SiraliStt(["haaland nasılsın"])
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici([KONUSMA] * 12 + [SESSIZ] * 3, stt, sohbet)
    _kostur(d)
    assert d.durum == "SOHBET"
    assert stt.cagri == 1


# --- Sohbet katmani: gunluk sayac -------------------------------------------

class SahteSayac:
    def __init__(self, asildi=False):
        self.sayi = 0
        self.asildi = asildi

    def artir(self):
        self.sayi += 1

    def asildi_mi(self):
        return self.asildi


def test_sayac_stt_cagrilarini_sayar():
    sayac = SahteSayac()
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["haaland"]), sohbet,
                           sayac=sayac)
    _kostur(d)
    assert sayac.sayi == 1


def test_sayac_claude_cagrisini_da_sayar():
    # Spec: sayac yalniz STT'yi degil Claude cagrilarini da sayar.
    # Sohbette beyne giden cumle: 1 STT + 1 Claude = 2 artis.
    sayac = SahteSayac()
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["bugün ne yaptın"]),
                           sohbet, sayac=sayac)
    d.durum = "SOHBET"
    _kostur(d)
    assert ("cevapla", "bugün ne yaptın") in sohbet.olaylar
    assert sayac.sayi == 2


def test_sayac_asilinca_stt_calismaz_bir_kez_bildirilir():
    bildirimler = []
    stt = SiraliStt(["hic cagrilmamali"])
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI + KONUSMA_CUMLESI, stt, sohbet,
        sayac=SahteSayac(asildi=True),
        sinir_bildir=lambda: bildirimler.append("çok konuştuk"))
    _kostur(d)
    assert stt.cagri == 0
    assert bildirimler == ["çok konuştuk"]   # yalniz BIR kez


def test_wake_sonrasi_kuyruk_yoksa_ilk_cumle_yutulmaz():
    # Regresyon: wake 2 sn kapisinda yakalandi ve kullanici hemen sustu
    # (kuyruk parcasi YOK). _yoksay bayragi bir sonraki cumleye sizip
    # oturumun ILK gercek cumlesini STT'siz yutmamali.
    stt = SiraliStt(["haaland", "bugün ne yaptın"])
    sohbet = SahteSohbet()
    d = sohbetli_dinleyici(
        [KONUSMA] * 8 + [SESSIZ] * 3 + KONUSMA_CUMLESI, stt, sohbet)
    _kostur(d)
    assert d.durum == "SOHBET"
    assert stt.cagri == 2    # wake on-kontrolu + oturumun ilk cumlesi
    assert ("cevapla", "bugün ne yaptın") in sohbet.olaylar


# --- Sohbet katmani: soz kesme (barge-in) -----------------------------------

class SahteVad:
    """parca ortalamasi > 0 ise 'konusma' der (KONUSMA=0.2, SESSIZ=0)."""

    def konusma_var_mi(self, parca):
        return float(np.abs(parca).mean()) > 0.01


def test_tts_calarken_yarim_saniye_konusma_sozu_keser():
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._mesgul = True
    # KESME_SN=0.5 sn = 2 parca (0.25'lik). 2 konusma parcasinda kes() gelmeli.
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        SiraliStt(["yeni soru"]),
        sessiz_parca=3, sohbet=sohbet, wake_kontrol=dinleyici.wake_mi,
        vad=SahteVad(), kesme_acik=True)
    d.durum = "SOHBET"
    _kostur(d)
    assert "kes" in sohbet.olaylar
    # kesen konusma normal akisa girdi (komut degil -> beyne)
    assert ("cevapla", "yeni soru") in sohbet.olaylar


def test_kisa_gurultu_sozu_kesmez():
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._mesgul = True
    # tek parca (0.25 sn) konusma — 0.5 sn esigin altinda, kesilmemeli
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        SiraliStt(["öksürük"]),
        sessiz_parca=3, sohbet=sohbet, wake_kontrol=dinleyici.wake_mi,
        vad=SahteVad(), kesme_acik=True)
    d.durum = "SOHBET"
    _kostur(d)
    assert "kes" not in sohbet.olaylar


def test_mac_mikrofonunda_kesme_kapali_mesgulken_ses_yok_sayilir():
    # kesme_acik=False: yanki iptali yok, TTS calarken duyulan ses buyuk
    # olasilikla asistanin kendi sesi — biriktirilmez, STT'ye gitmez.
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._mesgul = True
    stt = SiraliStt(["asla cagrilmamali"])
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        stt,
        sessiz_parca=3, sohbet=sohbet, wake_kontrol=dinleyici.wake_mi,
        kesme_acik=False)
    d.durum = "SOHBET"
    _kostur(d)
    assert "kes" not in sohbet.olaylar
    assert stt.cagri == 0


def test_mesguliyet_bitince_kaynak_bosaltilir():
    # TTS'in kendi sesi tamponda kalmasin (akustik geri besleme onlemi).
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._mesgul = True
    kaynak = SahteKaynakBosaltmali([KONUSMA, SESSIZ, SESSIZ])
    d = dinleyici.Dinleyici(
        kaynak, SiraliStt([]),
        sessiz_parca=3, sohbet=sohbet, wake_kontrol=dinleyici.wake_mi,
        kesme_acik=False)
    d.durum = "SOHBET"
    d.adim()                      # mesgulken 1 adim
    sohbet._mesgul = False
    d.adim()                      # mesguliyet bitti -> bosalt
    assert kaynak.bosalt_cagrildi >= 1


def test_yanlis_tetikte_kesme_sonrasi_toparlama_istenir():
    # Spec (soz kesme, madde 5): kesme oldu ama ardindan anlamli bir sey
    # gelmediyse (oksuruk/kapi — STT bos metin dondurur) Haaland kalan
    # cevabi kisaca toparlar.
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._mesgul = True
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        SiraliStt([""]),
        sessiz_parca=3, sohbet=sohbet, wake_kontrol=dinleyici.wake_mi,
        vad=SahteVad(), kesme_acik=True)
    d.durum = "SOHBET"
    _kostur(d)
    assert "kes" in sohbet.olaylar
    assert ("cevapla", dinleyici.TOPARLA_MESAJI) in sohbet.olaylar


def test_bos_stt_metni_kesme_yokken_beyne_gitmez():
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt([""]), sohbet)
    d.durum = "SOHBET"
    _kostur(d)
    assert not any(isinstance(o, tuple) and o[0] == "cevapla"
                   for o in sohbet.olaylar)


# --- Ev koprusu: sira ses komutu -> EV -> sohbet -----------------------------

def test_ev_komutu_ses_komutu_eslesmeyince_denenir():
    # "ışığı kapat" asistanin kendi sesiyle ilgili DEGIL ->
    # ev_komut cagrilmali, cevabi TTS'e gitmeli, sohbete DUSMEMELI.
    cagrilar = []
    sohbet = SahteSohbet()
    sohbet.acik = True
    tts = SahteTts()

    def sahte_ev(metin):
        cagrilar.append(metin)
        return "tamam"

    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["ışığı kapat"]),
                           sohbet, tts=tts, ev_komut=sahte_ev)
    d.durum = "SOHBET"
    _kostur(d)
    assert cagrilar == ["ışığı kapat"]
    assert tts.soylenenler[-1] == "Okey"   # sunucunun "tamam"i "Okey" denir
    assert not any(isinstance(o, tuple) and o[0] == "cevapla"
                   for o in sohbet.olaylar)


def test_ev_de_eslesmezse_sohbete_duser():
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["bugün nasılsın"]),
                           sohbet, ev_komut=lambda m: None)
    d.durum = "SOHBET"
    _kostur(d)
    assert ("cevapla", "bugün nasılsın") in sohbet.olaylar


def test_ev_komut_verilmemisse_eski_davranis():
    # ev_komut=None (varsayilan): bugunku davranis birebir korunur.
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["bugün nasılsın"]),
                           sohbet)
    d.durum = "SOHBET"
    _kostur(d)
    assert ("cevapla", "bugün nasılsın") in sohbet.olaylar


def test_sohbetsiz_yolda_da_ev_koprusu_denenir():
    # sohbet=None: wake beklenmez, durum makinesi devrede degil; cumle
    # dogrudan yerel katmanlara gider, ev eslesirse cevap TTS'e gider.
    cagrilar = []
    tts = SahteTts()
    d = dinleyici.Dinleyici(
        SahteKaynak(KONUSMA_CUMLESI), SahteStt("ışığı kapat"), tts=tts, sessiz_parca=3,
        ev_komut=lambda m: cagrilar.append(m) or "tamam")
    _kostur(d)
    assert d.durum == "BEKLEME"
    assert cagrilar == ["ışığı kapat"]
    assert tts.soylenenler == ["Okey"]


def test_vad_verilince_konusma_tespiti_vaddan_gelir():
    # Enerjisi esik ustu ama VAD'in "konusma degil" dedigi ses birikmez
    # (klima/fan gurultusu STT'ye gitmesin).
    class HepHayirVad:
        def konusma_var_mi(self, parca):
            return False

    stt = SiraliStt(["cagrilmamali"])
    sohbet = SahteSohbet()
    d = dinleyici.Dinleyici(
        SahteKaynak([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]),
        stt,
        sessiz_parca=3, sohbet=sohbet, wake_kontrol=dinleyici.wake_mi,
        vad=HepHayirVad())
    _kostur(d)
    assert stt.cagri == 0


# --- Kendi sesini duymama kapisi (canli testte "Efendim?" ve "Tamam."
# kullanici sozu sanilip Claude'a gitmisti) ---------------------------------

def _kapi_dinleyicisi(parcalar, stt, sohbet, **kw):
    kaynak = SahteKaynakBosaltmali(parcalar)
    d = dinleyici.Dinleyici(kaynak, stt,
                            sessiz_parca=3, sohbet=sohbet,
                            wake_kontrol=dinleyici.wake_mi, **kw)
    return d, kaynak


def test_ev_onayindan_sonra_kendi_sesi_yaziya_dokulmez():
    sohbet = SahteSohbet()
    sohbet.acik = True
    stt = SiraliStt(["sesi kıs", "Tamam."])
    parcalar = ([KONUSMA] * 4 + [SESSIZ] * 3      # kullanici: "sesi kis"
                + [KONUSMA] * 2 + [SESSIZ] * 3)   # mikrofona donen "Tamam."
    d, kaynak = _kapi_dinleyicisi(parcalar, stt, sohbet, tts=SahteTts(),
                                  ev_komut=lambda metin: "Tamam.")
    d.durum = "SOHBET"
    _kostur(d)
    assert stt.cagri == 1
    assert kaynak.bosalt_cagrildi >= 1
    assert not any(isinstance(o, tuple) and o[0] == "cevapla"
                   for o in sohbet.olaylar)


def test_selamdan_sonra_kendi_efendimi_yaziya_dokulmez():
    sohbet = SahteSohbet()
    stt = SiraliStt(["Haaland", "Efendim?"])
    parcalar = ([KONUSMA] * 2 + [SESSIZ] * 3      # "Haaland"
                + [KONUSMA] * 2 + [SESSIZ] * 3)   # mikrofona donen "Efendim?"
    d, kaynak = _kapi_dinleyicisi(parcalar, stt, sohbet)
    _kostur(d)
    assert sohbet.olaylar == ["baslat"]
    assert stt.cagri == 1
    assert kaynak.bosalt_cagrildi >= 1


def test_sagir_sure_bitince_gercek_konusma_islenir():
    sohbet = SahteSohbet()
    sohbet.acik = True
    stt = SiraliStt(["sesi kıs", "nasılsın"])
    sagir_parca = int(dinleyici.SAGIR_SN / dinleyici.PARCA_SN) + 1
    parcalar = ([KONUSMA] * 4 + [SESSIZ] * 3
                + [SESSIZ] * sagir_parca
                + [KONUSMA] * 4 + [SESSIZ] * 3)
    d, _ = _kapi_dinleyicisi(parcalar, stt, sohbet, tts=SahteTts(),
                             ev_komut=lambda m: "Tamam." if "kıs" in m else None)
    d.durum = "SOHBET"
    _kostur(d)
    assert ("cevapla", "nasılsın") in sohbet.olaylar


def test_sohbet_cevabi_bitince_de_sagir_sure_uygulanir():
    sohbet = SahteSohbet()
    sohbet.acik = True
    sohbet._mesgul = True
    stt = SiraliStt(["yanki"])
    d, _ = _kapi_dinleyicisi([SESSIZ, SESSIZ] + [KONUSMA] * 2 + [SESSIZ] * 3,
                             stt, sohbet)
    d.durum = "SOHBET"
    d.adim()                 # mesgul: sirali akis
    sohbet._mesgul = False   # TTS bitti
    _kostur(d)
    assert stt.cagri == 0    # cevabin kuyrugu sagir surede yutuldu


# --- Isik: uyaninca yanar, beklemeye donunce soner ---------------------------

class IsikliKaynak(SahteKaynak):
    def __init__(self, parcalar):
        super().__init__(parcalar)
        self.isik_olaylari = []

    def isik(self, acik):
        self.isik_olaylari.append(acik)


def test_uyaninca_isik_yanar_beklemeye_donunce_soner():
    sohbet = SahteSohbet()
    kaynak = IsikliKaynak(KONUSMA_CUMLESI + [SESSIZ] * 4)
    d = dinleyici.Dinleyici(kaynak, SiraliStt(["haaland"]), sessiz_parca=3, sohbet=sohbet,
                            wake_kontrol=dinleyici.wake_mi)
    for _ in range(len(KONUSMA_CUMLESI)):
        d.adim()
    assert kaynak.isik_olaylari == [True]
    sohbet._zamanasimi = True
    _kostur(d)
    assert kaynak.isik_olaylari == [True, False]
    assert d.durum == "BEKLEME"


def test_isik_patlarsa_dinleyici_olmez():
    class PatlakIsik(SahteKaynak):
        def isik(self, acik):
            raise RuntimeError("baglanti yok")

    sohbet = SahteSohbet()
    d = dinleyici.Dinleyici(PatlakIsik(KONUSMA_CUMLESI), SiraliStt(["haaland"]), sessiz_parca=3,
                            sohbet=sohbet, wake_kontrol=dinleyici.wake_mi)
    _kostur(d)
    assert d.durum == "SOHBET"


# --- Oturum acilis/kapanis geri cagirilari (TV'yi susturma icin) -------------

def test_oturum_acilinca_ve_kapaninca_geri_cagirilar_calisir():
    olaylar = []
    sohbet = SahteSohbet()
    d = dinleyici.Dinleyici(
        SahteKaynak(KONUSMA_CUMLESI + [SESSIZ] * 4), SiraliStt(["haaland"]), sessiz_parca=3, sohbet=sohbet,
        wake_kontrol=dinleyici.wake_mi,
        oturum_acilinca=lambda: olaylar.append("acildi"),
        oturum_kapaninca=lambda: olaylar.append("kapandi"))
    for _ in range(len(KONUSMA_CUMLESI)):
        d.adim()
    assert olaylar == ["acildi"]
    assert sohbet.olaylar == ["baslat"]
    sohbet._zamanasimi = True
    _kostur(d)
    assert olaylar == ["acildi", "kapandi"]


def test_oturum_geri_cagirisi_patlarsa_oturum_yine_acilir():
    def patla():
        raise RuntimeError("ev sunucusu yok")

    sohbet = SahteSohbet()
    d = dinleyici.Dinleyici(
        SahteKaynak(KONUSMA_CUMLESI), SiraliStt(["haaland"]), sessiz_parca=3, sohbet=sohbet,
        wake_kontrol=dinleyici.wake_mi, oturum_acilinca=patla)
    _kostur(d)
    assert d.durum == "SOHBET"


# --- cihaz uyandirmasi ("Okay Nabu"): dugum uyaninca ses akar ---

class CihazKaynagi(SahteKaynak):
    """uyanmalar: hangi oku() sirasinda (0'dan) dugumun uyandigi."""

    def __init__(self, parcalar, uyanmalar=(0,), durdurmalar=()):
        super().__init__(parcalar)
        self._uyanmalar = set(uyanmalar)
        self._durdurmalar = set(durdurmalar)
        self._okunan = -1
        self.olaylar = []

    def oku(self):
        self._okunan += 1
        return super().oku()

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
        pass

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


class SelamliSohbet(SahteSohbet):
    def baslat(self, selam=True):
        self.acik = True
        self.olaylar.append("baslat" if selam else "baslat-selamsiz")

    def selam_ver(self):
        self.olaylar.append("selam")


def _cihaz_dinleyicisi(kaynak, stt, sohbet, **kw):
    return dinleyici.Dinleyici(kaynak, stt,
                               sessiz_parca=3, sohbet=sohbet, **kw)


def test_cihaz_uyaninca_tek_nefeste_komut_efendimsiz_islenir():
    # Uyanma ile ayni anda gelen ILK parca konusma: yutulmamali.
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    stt = SiraliStt(["bugün hava nasıl"])
    d = _cihaz_dinleyicisi(kaynak, stt, sohbet)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "bugün hava nasıl")]
    assert d.durum == "SOHBET"
    # komut alindi -> dugume bildirildi; cevap beklenmiyor -> tur kapandi
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "bitti"]


def test_cihaz_uyandi_ama_susulursa_once_efendim_sonra_tur_kapanir():
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    bekleme = int(dinleyici.CIHAZ_BEKLEME_SN / 0.25)
    # Efendim'den sonra SAGIR_SN (2 parca) yok sayilir, sonra bekleme sayilir.
    kaynak = CihazKaynagi([SESSIZ] * (efendim + bekleme + 4))
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt([]), sohbet)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", "selam"]
    assert kaynak.olaylar == ["bitti"]


def test_cihaz_efendimden_sonra_gelen_komut_islenir():
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    kaynak = CihazKaynagi([SESSIZ] * (efendim + 3)
                          + [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["nasılsın"]), sohbet)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", "selam", ("cevapla", "nasılsın")]
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "bitti"]


def test_cihaz_turu_claude_konusurken_acik_kalir_bitince_kapanir():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()

    def cevapla(metin):
        sohbet.olaylar.append(("cevapla", metin))
        sohbet._mesgul = True  # Claude konusmaya basladi
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["bir fıkra anlat"]), sohbet)
    for _ in range(5):
        d.adim()
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti"]  # tur hala acik
    sohbet._mesgul = False
    d.adim()
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "bitti"]


def test_cihaz_komutu_ust_sinirda_kesilir_tv_konusurken():
    # Hic sessizlik gelmiyor (TV konusuyor): CIHAZ_MAKS_SN'de komut islenir.
    adet = int(dinleyici.CIHAZ_MAKS_SN / 0.25)
    kaynak = CihazKaynagi([KONUSMA] * (adet + 2))
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["sesi kıs", "artik"]), sohbet)
    for _ in range(adet):
        d.adim()
    assert ("cevapla", "sesi kıs") in sohbet.olaylar
    assert kaynak.olaylar[:3] == ["konusma", "dusunuyor", "dinleme_bitti"]


def test_cihaz_cevap_sirasinda_durdurursa_soz_kesilir():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ], durdurmalar=(5,))
    sohbet = SelamliSohbet()

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["uzun anlat"]), sohbet)
    for _ in range(6):
        d.adim()
    assert "kes" in sohbet.olaylar
    assert kaynak.olaylar[-1] == "dinlemeyi_ac"  # ikinci uyandirma gerekmesin


def test_cihaz_yeniden_uyaninca_ayni_oturum_surer():
    kaynak = CihazKaynagi(
        [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ,
         KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ], uyanmalar=(0, 6))
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["plex aç", "onu kapat"]), sohbet)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "plex aç"),
                              ("cevapla", "onu kapat")]


def test_cihaz_bos_cumlede_tur_kapanmaz_dinlemeye_doner():
    # Ilk "cumle" soz degil (STT bos): tur acik kalir, sonraki komut islenir.
    kaynak = CihazKaynagi([KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["", "sesi kıs"]), sohbet)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "sesi kıs")]
    assert kaynak.olaylar == ["konusma", "dusunuyor", "konusma", "konusma",
                              "dusunuyor", "dinleme_bitti", "bitti"]


def test_cihaz_uzaktaki_ses_kullanici_susunca_cumleyi_uzatmaz():
    # Kullanici yakin (0.2), ardindan TV (0.03): TV "konusma" sayilmaz,
    # cumle kullanici susunca biter (ust siniri beklemez).
    tv = np.full(4000, 0.03, dtype=np.float32)
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, tv, tv, tv, tv, tv])
    sohbet = SelamliSohbet()
    stt = SiraliStt(["sesi kıs"])
    d = _cihaz_dinleyicisi(kaynak, stt, sohbet, vad=SahteVad())
    for _ in range(5):
        d.adim()
    assert ("cevapla", "sesi kıs") in sohbet.olaylar


def test_cihaz_cumle_ici_kisik_heceler_yaziya_gider():
    # Yakin konusma arasindaki kisik parca (0.03) atilmaz: STT'ye giden ses
    # kesintisizdir (onceki parca + cumle + kuyruk).
    kisik = np.full(4000, 0.03, dtype=np.float32)
    kaynak = CihazKaynagi([SESSIZ, KONUSMA, kisik, KONUSMA, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    gelen = []

    class KayitStt:
        def cozumle(self, ses, hiz):
            gelen.append(len(ses))
            return "sesi on beş yap"
    d = _cihaz_dinleyicisi(kaynak, KayitStt(), sohbet, vad=SahteVad())
    _kostur(d)
    # onceki sessiz + 3 parca cumle + 3 kuyruk parcasi = 7 parca
    assert gelen == [7 * 4000]


def test_cihaz_haaland_soru_sorarsa_uyandirmasiz_dinler():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: True

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["ışığı kapat"]), sohbet)
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False          # "Hangi ışığı?" bitti
    d.adim()
    assert kaynak.olaylar[-2:] == ["bitti", "dinlemeyi_ac"]


def test_cihaz_soru_yoksa_tur_kapanir_dinleme_acilmaz():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: False

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["sesi kıs"]), sohbet)
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False
    d.adim()
    assert kaynak.olaylar[-1] == "bitti"


def test_cihaz_devam_turunda_cevap_gelmezse_efendim_denmez():
    bekleme = int(dinleyici.CIHAZ_BEKLEME_SN / 0.25)
    kaynak = CihazKaynagi([SESSIZ] * (bekleme + 3))
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt([]), sohbet)
    d._devam_turu = True
    _kostur(d)
    assert "selam" not in sohbet.olaylar
    assert kaynak.olaylar == ["bitti"]


def test_cihaz_devam_turu_ust_uste_sinirlidir():
    # Her cevap soruyla bitse bile uyandirmasiz tur en cok DEVAM_TURU_SINIRI kez.
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: True
    d = _cihaz_dinleyicisi(CihazKaynagi([], uyanmalar=()), SiraliStt([]), sohbet)
    acilan = []
    d._kaynak_cagir = acilan.append
    d._cihaz_uyandi()                      # gercek uyanma
    for _ in range(dinleyici.DEVAM_TURU_SINIRI + 2):
        d._soru_sorulduysa_dinle()
        if d._devam_turu:
            d._cihaz_uyandi()              # dugum devam turunu acti
    assert acilan.count("dinlemeyi_ac") == dinleyici.DEVAM_TURU_SINIRI


def test_cihaz_devam_turunda_tv_duzeyi_cevap_sayilmaz():
    tv = np.full(4000, 0.03, dtype=np.float32)
    sohbet = SelamliSohbet()
    kaynak = CihazKaynagi([tv] * 8, uyanmalar=())
    d = _cihaz_dinleyicisi(kaynak, SiraliStt([]), sohbet, vad=SahteVad())
    d._cihaz_uyandi()
    d._cihaz_tepe = 0.2                    # kullanici bu duzeyde konusmustu
    d._devam_turu = True
    d._cihaz_uyandi()                      # devam turu: tepe korunur
    for _ in range(8):
        d.adim()
    assert not any(isinstance(o, tuple) for o in sohbet.olaylar)  # cevapla yok


def _tv_cumlesi_dinleyicisi(efendim_dendi, **kw):
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: False
    bayrak = [False]

    def yok_sayildi():
        yok, bayrak[0] = bayrak[0], False
        return yok
    sohbet.yok_sayildi = yok_sayildi

    def cevapla(metin):
        sohbet._mesgul = True
        bayrak[0] = True                # Claude bu cumleyi yok sayacak
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["Rusya'da daha ünlü gibi"]),
                           sohbet, **kw)
    d._devam_turu = efendim_dendi
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False          # Claude "bana degil" dedi, ses cikmadi
    d.adim()
    return kaynak, sohbet


def test_cihaz_tv_cumlesi_yok_sayilinca_efendim_denir_ve_dinlenir():
    kaynak, sohbet = _tv_cumlesi_dinleyicisi(efendim_dendi=False)
    assert sohbet.olaylar[-1] == "selam"
    assert kaynak.olaylar[-2:] == ["bitti", "dinlemeyi_ac"]


def test_cihaz_tv_cumlesi_ikinci_kez_yok_sayilinca_sessizce_kapanir():
    kaynak, sohbet = _tv_cumlesi_dinleyicisi(efendim_dendi=True)
    assert "selam" not in sohbet.olaylar
    assert kaynak.olaylar[-1] == "bitti"


# --- Sessiz kip (efendim_sesli=False; systemd birimi: SES_EFENDIM=0) ------
# "Efendim?" SOYLENMEZ: reddedilen cumleden / susmadan sonra dinleme sessizce
# surer. Neden: arka planda yayin varken her redde "Efendim?" geliyordu ve
# dugum kendi sesinden sonra mikrofon kazancini dusurup sonraki sozu kisiyor.

def test_sessiz_kipte_tv_cumlesi_yok_sayilinca_efendim_denmez_ama_dinlenir():
    kaynak, sohbet = _tv_cumlesi_dinleyicisi(efendim_dendi=False,
                                             efendim_sesli=False)
    assert "selam" not in sohbet.olaylar
    assert kaynak.olaylar[-2:] == ["bitti", "dinlemeyi_ac"]


def test_sessiz_kipte_ikinci_red_turu_kapatir_dongu_yok():
    """Arka planda kesintisiz yayin: uyanma -> red -> BIR kez daha dinle ->
    red -> kapanir. Ucuncu dinleme yok."""
    tur = [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ, SESSIZ]
    # ikinci "uyanma" = dugumun uyandirmasiz yeniden actigi dinleme (okuma 7)
    kaynak = CihazKaynagi(tur + tur, uyanmalar=(0, 7))
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: False
    bayrak = [False]

    def yok_sayildi():
        yok, bayrak[0] = bayrak[0], False
        return yok
    sohbet.yok_sayildi = yok_sayildi

    def cevapla(metin):
        sohbet._mesgul = True
        bayrak[0] = True
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["yayin bir", "yayin iki"]),
                           sohbet, efendim_sesli=False)
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False
    d.adim()                                  # 1. red -> sessizce yeniden dinle
    assert kaynak.olaylar.count("dinlemeyi_ac") == 1
    d.adim()                                  # okuma 6: arada bos parca
    for _ in range(5):                        # okuma 7-11: ikinci dinleme
        d.adim()
    sohbet._mesgul = False
    d.adim()                                  # 2. red -> kapanir
    assert kaynak.olaylar.count("dinlemeyi_ac") == 1
    assert kaynak.olaylar[-1] == "bitti"
    assert "selam" not in sohbet.olaylar


def test_sessiz_kipte_susulursa_efendim_denmez_tur_ayni_surede_kapanir():
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    bekleme = int(dinleyici.CIHAZ_BEKLEME_SN / 0.25)
    kaynak = CihazKaynagi([SESSIZ] * (efendim + bekleme + 2))
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt([]), sohbet, efendim_sesli=False)
    for _ in range(efendim + bekleme - 1):
        d.adim()
    assert kaynak.olaylar == []               # hala dinliyor
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz"]
    assert kaynak.olaylar == ["bitti"]


def test_sessiz_kipte_gec_gelen_komut_sagirlik_olmadan_islenir():
    """Sesli kipte "Efendim?"den sonra SAGIR_SN yok sayilir; sessiz kipte
    kendi sesimiz yok -> bekleme sinirindaki ilk hece de yutulmaz."""
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    kaynak = CihazKaynagi([SESSIZ] * efendim
                          + [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["nasılsın"]), sohbet,
                           efendim_sesli=False)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "nasılsın")]


def test_cihaz_eski_yok_sayildi_bayragi_sonraki_tura_sarkmaz():
    # Onceki turda TV cumlesi yok sayildi; bu turda cevap normal bitiyor:
    # "Efendim?" denmemeli, dinleme yeniden acilmamali.
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: False
    bayrak = [True]                       # onceki turdan kalmis

    def yok_sayildi():
        yok, bayrak[0] = bayrak[0], False
        return yok
    sohbet.yok_sayildi = yok_sayildi

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["sesi kıs"]), sohbet)
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False
    d.adim()
    assert "selam" not in sohbet.olaylar
    assert kaynak.olaylar[-1] == "bitti"


# --- Ses komutlari (ses/ses_komut.py): sira SES -> ev -> sohbet --------------

class _SesSonucu:
    def __init__(self, cevap, geri_al=None, hata_cevabi=None):
        self.cevap = cevap
        self.geri_al = geri_al
        self.hata_cevabi = hata_cevabi


def test_ses_komutu_ev_katmanindan_once_denenir_ve_sohbete_dusmez():
    ev_cagrilari = []
    sohbet = SahteSohbet()
    sohbet.acik = True
    tts = SahteTts()
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI, SiraliStt(["sesini kıs"]), sohbet, tts=tts,
        ses_komut=lambda m: _SesSonucu("Tamam, sesimi kıstım."),
        ev_komut=lambda m: ev_cagrilari.append(m) or "soundbar kısıldı")
    d.durum = "SOHBET"
    _kostur(d)
    assert tts.soylenenler == ["Tamam, sesimi kıstım."]
    assert ev_cagrilari == []  # ev "sesini kıs"i soundbar'a cevirirdi
    assert not any(isinstance(o, tuple) and o[0] == "cevapla"
                   for o in sohbet.olaylar)


def test_ses_komutu_eslesmezse_bugunku_akis_aynen():
    ev_cagrilari = []
    sohbet = SahteSohbet()
    sohbet.acik = True
    tts = SahteTts()
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI, SiraliStt(["televizyonun sesini kıs"]), sohbet,
        tts=tts, ses_komut=lambda m: None,
        ev_komut=lambda m: ev_cagrilari.append(m) or "tamam")
    d.durum = "SOHBET"
    _kostur(d)
    assert ev_cagrilari == ["televizyonun sesini kıs"]
    assert tts.soylenenler == ["Okey"]


def test_ses_komutu_gercek_eslestiriciyle_cakisma_kurali_uctan_uca(tmp_path):
    """Gercek SesKomut + sahte ev: oznesiz cumle asistana, cihazli cumle eve."""
    from ses import ses_komut, ses_secimi

    class Hoparlor:
        ses_duzeyi = 0.5

        def __init__(self):
            self.ayarlar = []

        def ses_duzeyi_ayarla(self, oran):
            self.ayarlar.append(round(oran, 2))
            return True

    hoparlor = Hoparlor()
    secim = ses_secimi.SesSecimi(durum_dosyasi=tmp_path / "s.json", ortam={})
    ev_cagrilari = []
    sohbet = SahteSohbet()
    sohbet.acik = True
    tts = SahteTts()
    cumleler = ["sesini kıs", "televizyonun sesini kıs", "sesi kıs",
                "Füsun sesiyle konuş"]
    d = sohbetli_dinleyici(
        # her cevaptan sonra SAGIR_SN (2 parca) yok sayilir: araya bosluk
        ([SESSIZ, SESSIZ] + KONUSMA_CUMLESI) * len(cumleler),
        SiraliStt(cumleler), sohbet, tts=tts,
        ses_komut=ses_komut.SesKomut(secim, hoparlor=hoparlor),
        ev_komut=lambda m: ev_cagrilari.append(m) or "ev tamam")
    d.durum = "SOHBET"
    _kostur(d)
    assert hoparlor.ayarlar == [0.35]
    assert ev_cagrilari == ["televizyonun sesini kıs", "sesi kıs"]
    assert secim.aktif().takma_ad == "Füsun"
    assert tts.soylenenler == [
        "Tamam, sesimi kıstım.", "ev tamam", "ev tamam",
        "Tamam, artık böyle konuşuyorum. Bu, Füsun."]


def test_yeni_sesle_onay_soylenemezse_secim_geri_alinir():
    """Yeni ses bulutta uretilemedi (kutuphane sesi, kota): eski sese
    donulur ve bunu eski sesle soyler; dinleyici dongusu patlamaz."""
    olaylar = []

    class TekrarPatlayanTts:
        def __init__(self):
            self.soylenenler = []

        def soyle(self, metin):
            if not olaylar:  # geri alinana kadar "yeni ses" calismiyor
                raise RuntimeError("ses uretilemedi")
            self.soylenenler.append(metin)

    tts = TekrarPatlayanTts()
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI, SiraliStt(["sesini değiştir"]), sohbet, tts=tts,
        ses_komut=lambda m: _SesSonucu(
            "Tamam, artık böyle konuşuyorum.",
            geri_al=lambda: olaylar.append("geri"),
            hata_cevabi="Bu sesi kullanamıyorum."))
    d.durum = "SOHBET"
    _kostur(d)
    assert olaylar == ["geri"]
    assert tts.soylenenler == ["Bu sesi kullanamıyorum."]


def test_ses_komutu_onayindan_sonra_kendi_sesi_yok_sayilir():
    # Onay hoparlorden calindi: ardindan gelen SAGIR_SN'lik ses islenmez.
    sohbet = SahteSohbet()
    sohbet.acik = True
    stt = SiraliStt(["sesini kıs"])
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI + [KONUSMA, KONUSMA], stt, sohbet, tts=SahteTts(),
        ses_komut=lambda m: _SesSonucu("Tamam, sesimi kıstım."))
    d.durum = "SOHBET"
    _kostur(d)
    assert stt.cagri == 1


def test_sohbetsiz_yolda_da_ses_komutu_denenir():
    tts = SahteTts()
    ev_cagrilari = []
    d = dinleyici.Dinleyici(
        SahteKaynak(KONUSMA_CUMLESI), SahteStt("sesini kıs"), tts=tts, sessiz_parca=3,
        ses_komut=lambda m: _SesSonucu("Tamam, sesimi kıstım."),
        ev_komut=lambda m: ev_cagrilari.append(m) or "tamam")
    _kostur(d)
    assert tts.soylenenler == ["Tamam, sesimi kıstım."]
    assert ev_cagrilari == []


def test_cihaz_turunda_ses_komutu_turu_kapatir():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    tts = SahteTts()
    d = _cihaz_dinleyicisi(
        kaynak, SiraliStt(["Füsun sesiyle konuş"]), sohbet, tts=tts,
        ses_komut=lambda m: _SesSonucu("Tamam, artık böyle konuşuyorum."))
    _kostur(d)
    assert tts.soylenenler == ["Tamam, artık böyle konuşuyorum."]
    assert sohbet.olaylar == ["baslat-selamsiz"]  # Claude'a gitmedi
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "bitti"]


def test_ses_komutu_kurulumu_durum_klasorunu_ortamdan_alir(tmp_path, capsys):
    """main()'in kurdugu SesKomut: secim HAALAND_DURUM_DIZINI altina yazilir
    (gercek ~/.local/state/haaland'a dokunulmaz), SES_TTS_SES acilista kazanir."""
    ortam = {"HAALAND_DURUM_DIZINI": str(tmp_path), "ELEVENLABS_API_KEY": "a"}
    secim, k = dinleyici._ses_komutu_kur(None, ("Iris",), ortam)
    assert "Ahmet" in capsys.readouterr().out
    assert k("Iris'in sesini kıs") is None          # cihaz adi: bizim degil
    assert "Füsun" in k("Füsun sesiyle konuş").cevap
    assert (tmp_path / "ses_secimi.json").exists()
    secim2, _ = dinleyici._ses_komutu_kur(None, (), ortam)
    assert secim2.aktif().takma_ad == "Füsun"
    secim3, _ = dinleyici._ses_komutu_kur(
        None, (), dict(ortam, SES_TTS_SES="ORTAMSESI"))
    assert secim3.kimlik() == "ORTAMSESI"


def test_ses_komutu_kurulumu_bulut_anahtari_yoksa_ses_degistirmez(tmp_path):
    ortam = {"HAALAND_DURUM_DIZINI": str(tmp_path)}
    secim, k = dinleyici._ses_komutu_kur(None, (), ortam)
    assert k("sesini değiştir").geri_al is None
    assert secim.aktif().takma_ad == "Ahmet"


def test_main_ses_secimini_uc_tts_motoruna_ve_dinleyiciye_baglar():
    """main() gercek cihaz ister, kosturulamaz; baglantinin yerinde oldugu
    kaynaktan dogrulanir: sohbet sesi, hazir cumleler ve onaylar ayni canli
    ses secimini okur, ses komutlari Dinleyici'ye verilir."""
    kod = inspect.getsource(dinleyici.main)
    assert "_ses_komutu_kur(" in kod
    assert "tts.sohbet_tts(anahtar, ses=ses_kimligi)" in kod
    assert kod.count("ses=ses_kimligi") == 3
    assert "ses_komut=ses_komut_nesnesi" in kod


# --- Arka plana uyarlanan esik (ses/gurultu.py), cihaz uyandirmasi turu ------

def _seviye(deger):
    return np.full(4000, deger, dtype=np.float32)


class SeviyeVad:
    """Seviyesi `esik` ve ustu olan parcaya 'konusma' der (sahte)."""

    def __init__(self, esik):
        self._esik = esik

    def konusma_var_mi(self, parca):
        return float(np.sqrt((parca ** 2).mean())) >= self._esik


class UzunlukStt:
    def __init__(self, metin="bugün hava nasıl"):
        self.metin = metin
        self.uzunluklar = []

    def cozumle(self, ses, ornek_hizi):
        self.uzunluklar.append(len(ses) // 4000)
        return self.metin


# Canli kayittaki durum: konusmadan once ~0.03 arka plan (VAD: konusma degil),
# 1 sn konusma (tepe 0.2), sonra 0.05-0.06 arka plan (VAD hala 'konusma').
GURULTULU_TUR = ([_seviye(0.030), _seviye(0.016), _seviye(0.036)]
                 + [_seviye(0.20), _seviye(0.10), _seviye(0.10), _seviye(0.115)]
                 + [_seviye(0.06), _seviye(0.058), _seviye(0.062),
                    _seviye(0.05), _seviye(0.055), _seviye(0.06)] * 2)


def test_uyarlamali_esik_gurultulu_odada_cumleyi_zamaninda_bitirir():
    from ses import gurultu
    kaynak = CihazKaynagi(list(GURULTULU_TUR))
    stt = UzunlukStt()
    d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(), vad=SeviyeVad(0.045),
                           gurultu=gurultu.UyarlamaliEsik())
    for _ in range(3 + 4 + 3):   # on gurultu + konusma + uc "sessiz" parca
        d.adim()
    # 1 on pay + 4 konusma + 3 kapanis parcasi
    assert stt.uzunluklar == [8]
    assert kaynak.olaylar[:3] == ["konusma", "dusunuyor", "dinleme_bitti"]


# Gercek kayit (muzik + TV acik): arka plandaki konusmaya VAD da
# "konusma" diyor -> konusma-oncesi olcum yok. Soz parca 5-8, tur 10 sn surdu.
KONUSMALI_TUR = [_seviye(s) for s in (
    0.020, 0.039, 0.046, 0.074, 0.031, 0.151, 0.129, 0.193, 0.167,
    0.042, 0.017, 0.068, 0.078, 0.052, 0.078, 0.070, 0.076, 0.037, 0.051,
    0.101, 0.074, 0.021, 0.086, 0.023, 0.081, 0.078, 0.036, 0.061, 0.097)]


def test_uyarlamali_esik_arka_planda_konusma_varken_cumleyi_bitirir():
    from ses import gurultu
    kaynak = CihazKaynagi(list(KONUSMALI_TUR))
    stt = UzunlukStt()
    d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(), vad=SeviyeVad(0.02),
                           gurultu=gurultu.UyarlamaliEsik())
    for _ in range(12):          # soz parca 8'de bitti; 3 kapanis parcasi
        d.adim()
    assert stt.uzunluklar == [12]
    assert kaynak.olaylar[:3] == ["konusma", "dusunuyor", "dinleme_bitti"]


def test_uyarlamali_esik_sakin_odada_kisik_heceli_uzun_cumleyi_kesmez():
    """Uyaninca hemen baslayan cumle (konusma-oncesi parca yok): kisik
    heceler arka plan sanilip cumle ortasindan kesilmemeli."""
    from ses import gurultu
    tur = ([_seviye(s) for s in (0.25, 0.06, 0.05, 0.27, 0.07, 0.06, 0.08,
                                 0.07, 0.20, 0.06)] + [_seviye(0.005)] * 5)
    sonuclar = []
    for esik in (None, gurultu.UyarlamaliEsik()):
        kaynak = CihazKaynagi(list(tur))
        stt = UzunlukStt()
        d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(),
                               vad=SeviyeVad(0.02), gurultu=esik)
        _kostur(d)
        sonuclar.append(stt.uzunluklar)
    assert sonuclar[0] == sonuclar[1] == [10 + 3]


def test_uyarlamali_esik_yokken_konusmali_arka_plan_turu_acik_tutar():
    kaynak = CihazKaynagi(list(KONUSMALI_TUR))
    stt = UzunlukStt()
    d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(), vad=SeviyeVad(0.02))
    for _ in range(12):
        d.adim()
    assert stt.uzunluklar == []


def test_uyarlamali_esik_yokken_ayni_tur_gurultu_boyunca_surer():
    """Eski sabit kural (gurultu=None, varsayilan): arka plan tepenin
    %20'sinin ustunde oldugu icin cumle kapanmaz."""
    kaynak = CihazKaynagi(list(GURULTULU_TUR))
    stt = UzunlukStt()
    d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(), vad=SeviyeVad(0.045))
    for _ in range(3 + 4 + 3):
        d.adim()
    assert stt.uzunluklar == []          # hala "dinliyor"
    _kostur(d)
    assert stt.uzunluklar[0] > 12        # gurultu de STT'ye gitti


def test_uyarlamali_esik_sakin_odada_davranisi_degistirmez():
    from ses import gurultu
    tur = ([_seviye(0.004), _seviye(0.006), _seviye(0.003)]
           + [_seviye(0.25), _seviye(0.058), _seviye(0.05), _seviye(0.27),
              _seviye(0.006), _seviye(0.2)]            # kisik heceler + durak
           + [_seviye(0.005)] * 5)
    sonuclar = []
    for esik in (None, gurultu.UyarlamaliEsik()):
        kaynak = CihazKaynagi(list(tur))
        stt = UzunlukStt()
        d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(),
                               vad=SeviyeVad(0.02), gurultu=esik)
        _kostur(d)
        sonuclar.append((stt.uzunluklar, kaynak.olaylar))
    assert sonuclar[0] == sonuclar[1]
    assert sonuclar[0][0] == [1 + 6 + 3]


def test_uyarlamali_esik_kisik_sesli_kullaniciyi_kacirmaz():
    from ses import gurultu
    tur = ([_seviye(0.005)] * 6 + [_seviye(0.037), _seviye(0.046)]
           + [_seviye(0.006)] * 4)
    kaynak = CihazKaynagi(list(tur))
    stt = UzunlukStt()
    d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(), vad=SeviyeVad(0.02),
                           gurultu=gurultu.UyarlamaliEsik())
    _kostur(d)
    assert stt.uzunluklar == [1 + 2 + 3]


def test_uyarlamali_esik_her_uyanmada_sifirlanir_devam_turunda_korunur():
    class Casus:
        def __init__(self):
            self.sifirlama = 0
            self.olcumler = []

        def sifirla(self):
            self.sifirlama += 1

        def arka_plan(self, enerji):
            self.olcumler.append(round(enerji, 3))

        def baslangic(self):
            return dinleyici.CIHAZ_ESIK

        def devam(self, tepe):
            return dinleyici.CIHAZ_ORAN * tepe

    casus = Casus()
    kaynak = CihazKaynagi(
        [_seviye(0.03), _seviye(0.03), KONUSMA, KONUSMA, _seviye(0.03),
         SESSIZ, SESSIZ, SESSIZ],
        uyanmalar=(0, 7))
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["nasılsın"]), SelamliSohbet(),
                           vad=SeviyeVad(0.1), gurultu=casus)
    for _ in range(7):
        d.adim()
    assert casus.sifirlama == 1
    # yalniz konusma BASLAMADAN onceki parcalar olculur (cumle ici / kapanis degil)
    assert casus.olcumler == [0.03, 0.03]
    d.adim()                     # ikinci uyanma: yeni tur
    assert casus.sifirlama == 2
    d._devam_turu = True         # Haaland soru sordu: ayni ortam, olcum korunur
    d._cihaz_uyandi()
    assert casus.sifirlama == 2


def test_main_uyarlamali_esigi_cihaz_modunda_baglar():
    kod = inspect.getsource(dinleyici.main)
    assert "gurultu_modulu.ortamdan_kur() if cihaz_modu else None" in kod
    assert "gurultu=gurultu_esigi" in kod


def test_uyarlama_kapaliyken_tur_eski_gibi_surer_ama_olcum_kayda_yazilir(capsys):
    """Varsayilan (SES_UYARLAMALI_ESIK verilmemis): esikler eski, cumle
    gurultu boyunca surer; kayitta 'acik olsaydi' degerleri gorunur."""
    from ses import gurultu
    kaynak = CihazKaynagi(list(GURULTULU_TUR))
    stt = UzunlukStt()
    d = _cihaz_dinleyicisi(kaynak, stt, SelamliSohbet(), vad=SeviyeVad(0.045),
                           gurultu=gurultu.ortamdan_kur({}))
    for _ in range(3 + 4 + 3):
        d.adim()
    assert stt.uzunluklar == []          # eski kural: hala "dinliyor"
    _kostur(d)
    assert stt.uzunluklar[0] > 12
    assert ("arka plan: taban 0.030 (uyarlama kapali; acik olsaydi "
            "baslangic 0.045, devam 0.075)") in capsys.readouterr().out


# --- Soz olmayan dokum (ses/dokum_suzgeci.py): Claude'a gitmez --------------

def _atan_suzgec(metin):
    return "uydurma" if metin == "Nothing." else None


def test_cihaz_turunda_uydurma_dokum_bos_gibi_islenir_tur_dinlemeye_doner():
    # Tikirti -> STT "Nothing." dedi: Claude'a gitmez, tur kapanmaz; ardindan
    # gelen gercek komut ayni turda islenir.
    kaynak = CihazKaynagi([KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["Nothing.", "ışığı aç"]), sohbet,
                           dokum_suzgeci=_atan_suzgec)
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "ışığı aç")]
    assert kaynak.olaylar == ["konusma", "dusunuyor", "konusma",   # atildi
                              "konusma", "dusunuyor", "dinleme_bitti", "bitti"]


def test_cihaz_turunda_uydurma_dokumden_sonra_soz_gelmezse_sessizce_kapanir():
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    bekleme = int(dinleyici.CIHAZ_BEKLEME_SN / 0.25)
    kaynak = CihazKaynagi([KONUSMA, SESSIZ, SESSIZ, SESSIZ]
                          + [SESSIZ] * (efendim + bekleme + 4))
    sohbet = SelamliSohbet()
    tts = SahteTts()
    ev = []
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["Nothing."]), sohbet, tts=tts,
                           dokum_suzgeci=_atan_suzgec,
                           ev_komut=lambda m: ev.append(m))
    _kostur(d)
    assert not any(isinstance(o, tuple) for o in sohbet.olaylar)  # Claude yok
    assert ev == []                       # ev katmanina da gitmedi
    assert kaynak.olaylar[-1] == "bitti"


def test_suzgec_verilmezse_bugunku_davranis():
    kaynak = CihazKaynagi([KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["Nothing."]), sohbet)
    _kostur(d)
    assert ("cevapla", "Nothing.") in sohbet.olaylar


def test_suzgec_gercek_sozu_gecirir_ve_sohbet_modunda_da_calisir():
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI + [SESSIZ, SESSIZ] + KONUSMA_CUMLESI,
        SiraliStt(["Nothing.", "bugün nasılsın"]), sohbet,
        dokum_suzgeci=_atan_suzgec)
    d.durum = "SOHBET"
    _kostur(d)
    assert [o for o in sohbet.olaylar if isinstance(o, tuple)] == [
        ("cevapla", "bugün nasılsın")]


def test_main_dokum_suzgecini_baglar():
    kod = inspect.getsource(dinleyici.main)
    assert "dokum_suzgeci=" in kod and "SES_DOKUM_SUZGECI" in kod


def test_tur_kapaninca_olculen_arka_plan_kayda_yazilir(capsys):
    from ses import gurultu
    kaynak = CihazKaynagi(list(GURULTULU_TUR[:10]) + [SESSIZ] * 3)
    d = _cihaz_dinleyicisi(kaynak, UzunlukStt(), SelamliSohbet(),
                           vad=SeviyeVad(0.045),
                           gurultu=gurultu.UyarlamaliEsik())
    _kostur(d)
    cikti = capsys.readouterr().out
    assert "arka plan: taban 0.030, baslangic esigi 0.045, devam esigi 0.075" in cikti


def test_sakin_turda_da_arka_plan_satiri_yazilir_esikler_bugunku(capsys):
    from ses import gurultu
    kaynak = CihazKaynagi([_seviye(0.004)] * 3 + [KONUSMA, KONUSMA]
                          + [_seviye(0.004)] * 4)
    d = _cihaz_dinleyicisi(kaynak, UzunlukStt(), SelamliSohbet(),
                           vad=SeviyeVad(0.02),
                           gurultu=gurultu.UyarlamaliEsik())
    _kostur(d)
    assert ("arka plan: taban 0.004, baslangic esigi 0.020, devam esigi 0.040"
            in capsys.readouterr().out)


# --- Sunucu hazirligi: mikrofon mesaji platformdan bagimsiz, yeniden deneme seyrek

def _mikrofon_yok(monkeypatch):
    def patlar(*_args, **_kwargs):
        raise OSError("cihaz yok")
    monkeypatch.setattr(dinleyici, "MikrofonKaynagi", patlar)


def test_mikrofon_ac_linuxta_macos_ayarlarindan_soz_etmez(capsys, monkeypatch):
    monkeypatch.setattr(dinleyici.sys, "platform", "linux")
    _mikrofon_yok(monkeypatch)
    assert dinleyici._mikrofon_ac() is None
    cikti = capsys.readouterr().out
    assert "mikrofona erisilemedi" in cikti and "cihaz yok" in cikti
    assert "Sistem Ayarlari" not in cikti and "Terminal" not in cikti
    assert "Mac" not in cikti


def test_mikrofon_ac_sessizken_hic_yazmaz(capsys, monkeypatch):
    _mikrofon_yok(monkeypatch)
    assert dinleyici._mikrofon_ac(sessiz=True) is None
    assert capsys.readouterr().out == ""


def test_yedek_mikrofon_yonlendirmeyi_yalniz_ilk_denemede_basar(capsys, monkeypatch):
    _mikrofon_yok(monkeypatch)
    kur = dinleyici._yedek_mikrofon()
    assert kur() is None
    assert "mikrofona erisilemedi" in capsys.readouterr().out
    assert kur() is None and kur() is None
    assert capsys.readouterr().out == ""


class KopukKaynak:
    """Ses dugumu bu calismada baglanmisti, sonra koptu: bayrak kalkik, ses
    yerine sessizlik akar."""
    kopuk = True
    bir_kez_baglandi = True

    def oku(self):
        return SESSIZ


class HicBaglanmamisKaynak(KopukKaynak):
    """Ses dugumune bu calismada HIC baglanilamadi (adres yanlis, dugum
    kapali, yer tutucu cihaz.json)."""
    bir_kez_baglandi = False


def test_dugume_hic_baglanilmadiysa_mikrofona_dusulmez_tek_satir_yazilir(capsys):
    denemeler = []
    bildirim = []
    d = dinleyici.Dinleyici(
        HicBaglanmamisKaynak(), SahteStt(""),
        yedek_kaynak_kur=lambda: denemeler.append(1) or SahteKaynak([SESSIZ]),
        dusme_bildir=lambda: bildirim.append(1))
    saat = [1000.0]
    d._saat = lambda: saat[0]
    for _ in range(50):
        d.adim()
        saat[0] += dinleyici.YEDEK_EN_UZUN_BEKLEME_SN
    assert denemeler == [] and bildirim == []      # mikrofon hic acilmadi
    assert isinstance(d._kaynak, HicBaglanmamisKaynak)
    cikti = capsys.readouterr().out
    assert cikti.count("hic baglanilamadi") == 1  # 50 adimda tek satir
    assert "ses dugumu koptu" not in cikti


@pytest.mark.parametrize("cihaz_uyandirma", [True, False])
def test_hic_baglanmamis_gercek_ag_kaynagi_iki_kipte_de_mikrofona_dusmez(
        cihaz_uyandirma, capsys):
    from ses import ag_kaynak
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4000, zaman_asimi_sn=0.001,
                                 cihaz_uyandirma=cihaz_uyandirma)
    assert kaynak.bir_kez_baglandi is False
    if cihaz_uyandirma:
        kaynak.baglanti_koptu()          # _surdur: ilk baglanti kurulamadi
    denemeler = []
    d = dinleyici.Dinleyici(kaynak, SahteStt(""),
                            yedek_kaynak_kur=lambda: denemeler.append(1))
    for _ in range(ag_kaynak.KOPUK_ESIK + 4):   # metin kipi: bos okumalar
        d.adim()
    assert kaynak.kopuk is True          # bayrak kalkti ...
    assert denemeler == []               # ... ama mikrofon denenmedi
    assert "hic baglanilamadi" in capsys.readouterr().out


@pytest.mark.parametrize("cihaz_uyandirma", [True, False])
def test_bir_kez_baglanan_gercek_ag_kaynagi_koparsa_bugunku_gibi_mikrofona_duser(
        cihaz_uyandirma):
    from ses import ag_kaynak
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4000, zaman_asimi_sn=0.001,
                                 cihaz_uyandirma=cihaz_uyandirma)
    kaynak.baglanti_geldi()              # _surdur: baglandi
    assert kaynak.bir_kez_baglandi is True and kaynak.kopuk is False
    if cihaz_uyandirma:
        kaynak.baglanti_koptu()          # baglanti is parcacigi bitti
    yedek = SahteKaynak([SESSIZ] * 3)
    d = dinleyici.Dinleyici(kaynak, SahteStt(""),
                            yedek_kaynak_kur=lambda: yedek)
    for _ in range(ag_kaynak.KOPUK_ESIK + 1):
        d.adim()
        if d._kaynak is yedek:
            break
    assert d._kaynak is yedek and kaynak.birakildi is True


def test_mikrofon_yedegi_ortam_degiskeniyle_tamamen_kapanir(capsys):
    assert dinleyici._mikrofon_yedegi_kur({"SES_MIKROFON_YEDEGI": "0"}) is None
    assert ("mikrofon yedegi: kapali (SES_MIKROFON_YEDEGI=0)"
            in capsys.readouterr().out)
    for ortam in ({}, {"SES_MIKROFON_YEDEGI": "1"}):
        assert callable(dinleyici._mikrofon_yedegi_kur(ortam))
        assert capsys.readouterr().out == ""


def test_main_mikrofon_yedegini_yalniz_ses_dugumunde_ve_anahtarla_kurar():
    kod = inspect.getsource(dinleyici.main)
    assert "yedek_kur = _mikrofon_yedegi_kur(os.environ)" in kod
    assert "_yedek_mikrofon()" not in kod
    onceki = [s.strip() for s in kod.split(
        "yedek_kur = _mikrofon_yedegi_kur", 1)[0].splitlines() if s.strip()]
    assert onceki[-1] == "if ag_kaynagi_mi:"


def _kopuk_dinleyici(yedek_kur, dusme=None):
    d = dinleyici.Dinleyici(
        KopukKaynak(), SahteStt(""),
        yedek_kaynak_kur=yedek_kur, dusme_bildir=dusme)
    saat = [1000.0]
    d._saat = lambda: saat[0]
    return d, saat


def test_dugum_kopukken_yedek_mikrofon_her_adimda_denenmez(capsys):
    denemeler = []
    d, saat = _kopuk_dinleyici(lambda: denemeler.append(saat[0]))
    for _ in range(200):                 # ayni an: 200 adim, TEK deneme
        d.adim()
    assert denemeler == [1000.0]
    cikti = capsys.readouterr().out
    assert cikti.count("ses dugumu koptu") == 1
    assert "Mac" not in cikti            # mesaj platformdan bagimsiz
    assert len(cikti.splitlines()) == 2  # "koptu" + "N sn sonra yeniden"

    # Bekleme ustel buyur: 5, 10, 20 ... sn; aradaki adimlar denemez.
    beklenen = [1000.0]
    for bekleme in (5, 10, 20, 40):
        saat[0] += bekleme - 0.5
        d.adim()
        assert denemeler == beklenen     # sure dolmadi
        saat[0] += 0.5
        d.adim()
        d.adim()
        beklenen.append(saat[0])
        assert denemeler == beklenen
    cikti = capsys.readouterr().out
    assert "ses dugumu koptu" not in cikti          # yalniz ilk seferde
    assert len(cikti.splitlines()) == 4             # deneme basina tek satir


def test_yedek_mikrofon_denemeleri_arasi_bekleme_tavani_asilmaz():
    denemeler = []
    d, saat = _kopuk_dinleyici(lambda: denemeler.append(saat[0]))
    d.adim()
    for _ in range(40):
        saat[0] += dinleyici.YEDEK_EN_UZUN_BEKLEME_SN
        d.adim()
    assert len(denemeler) == 41          # tavan dolunca her seferinde dener
    saat[0] += dinleyici.YEDEK_EN_UZUN_BEKLEME_SN - 1
    d.adim()
    assert len(denemeler) == 41


def test_yedek_mikrofon_sonradan_gelirse_gecilir_ve_bildirilir(capsys):
    yedek = SahteKaynak([SESSIZ, SESSIZ])
    sonuclar = [None, yedek]
    bildirim = []
    d, saat = _kopuk_dinleyici(lambda: sonuclar.pop(0),
                               dusme=lambda: bildirim.append(1))
    d.adim()
    assert d._kaynak is not yedek and bildirim == []
    saat[0] += dinleyici.YEDEK_ILK_BEKLEME_SN
    d.adim()
    assert d._kaynak is yedek and bildirim == [1]
    assert d._yedek_kaynak_kur is None   # tek yonlu dusus


# --- Sunucu hazirligi: ayar eksikse sifirdan farkli sabit cikis kodu --------

def _main_ortami(monkeypatch, tmp_path, argv):
    """main()'i gercek cihaz/ses olmadan kosturur: dongu ve sinyal sahte."""
    monkeypatch.setattr(sys, "argv", ["dinleyici"] + argv)
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path))
    for ad in ("ELEVENLABS_API_KEY", "SES_TTS_SES", "SES_STT", "SES_TTS"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setattr(dinleyici, "_sigterm_kur", lambda: None)

    def donmemeli(d):
        raise AssertionError("dinleme dongusune girilmemeliydi")
    monkeypatch.setattr(dinleyici, "_dinle_dongusu", donmemeli)


def _tek_satir_ayar_mesaji(capsys):
    satirlar = [s for s in capsys.readouterr().out.splitlines()
                if "baslayamadim" in s]
    assert len(satirlar) == 1
    return satirlar[0]


def test_cikis_kodu_sabiti_ex_config():
    assert dinleyici.CIKIS_AYAR_EKSIK == 78


def test_main_cihaz_json_yoksa_78_ve_tek_satir(monkeypatch, tmp_path, capsys):
    from ses import ag_kaynak
    _main_ortami(monkeypatch, tmp_path, ["--kaynak", "ag", "--sohbet", "--ev"])

    def yok():
        raise FileNotFoundError("cihaz.json")
    monkeypatch.setattr(ag_kaynak, "ayar_yukle", yok)
    assert dinleyici.main() == 78
    assert "cihaz.json yok" in _tek_satir_ayar_mesaji(capsys)


def test_main_cihaz_json_bozuk_ya_da_eksik_alanliysa_78(monkeypatch, tmp_path, capsys):
    from ses import ag_kaynak
    _main_ortami(monkeypatch, tmp_path, ["--kaynak", "ag"])
    kuruldu = []
    monkeypatch.setattr(ag_kaynak, "ag_kaynak_kur",
                        lambda *a, **k: kuruldu.append(1))
    monkeypatch.setattr(dinleyici, "_dugum_hoparloru_kur",
                        lambda adres: kuruldu.append(2))

    monkeypatch.setattr(ag_kaynak, "ayar_yukle",
                        lambda: {"adres": "10.0.0.9", "anahtar": "GIZLI-DEGER"})
    assert dinleyici.main() == 78
    mesaj = _tek_satir_ayar_mesaji(capsys)
    assert "port" in mesaj and "GIZLI-DEGER" not in mesaj

    def bozuk():
        import json
        return json.loads("{bozuk")
    monkeypatch.setattr(ag_kaynak, "ayar_yukle", bozuk)
    assert dinleyici.main() == 78
    assert "cihaz.json" in _tek_satir_ayar_mesaji(capsys)
    assert kuruldu == []                 # dugume hic baglanilmadi


def test_main_mikrofon_yoksa_78(monkeypatch, tmp_path, capsys):
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: None)
    assert dinleyici.main() == 78
    assert "mikrofon" in _tek_satir_ayar_mesaji(capsys)


def test_main_stt_anahtari_yoksa_78(monkeypatch, tmp_path, capsys):
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))
    monkeypatch.setenv("SES_STT", "bulut")
    assert dinleyici.main() == 78
    assert "ELEVENLABS_API_KEY" in _tek_satir_ayar_mesaji(capsys)


def test_main_tts_anahtari_yoksa_78(monkeypatch, tmp_path, capsys):
    from ses import stt
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))
    monkeypatch.setattr(stt, "stt_kur", lambda *a, **k: SahteStt(""))
    monkeypatch.setenv("SES_TTS", "bulut")
    assert dinleyici.main() == 78
    assert "ELEVENLABS_API_KEY" in _tek_satir_ayar_mesaji(capsys)


def test_main_gecersiz_motor_secimi_de_78(monkeypatch, tmp_path, capsys):
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))
    monkeypatch.setenv("SES_STT", "yanlis")
    assert dinleyici.main() == 78
    assert "SES_STT" in _tek_satir_ayar_mesaji(capsys)


def test_main_servis_komutuyla_anahtar_eksikse_dugume_ve_eve_dokunmadan_78(
        monkeypatch, tmp_path, capsys):
    """Servisin gercek komutu (--kaynak ag --sohbet --ev): anahtar eksigi
    ses dugumune baglanmadan ve ev sunucusuna sormadan ONCE yakalanir. Yoksa
    anahtarsiz bir makine her yeniden denemede tek dinleyicili dugumu kapar."""
    from ses import ag_kaynak, ev_koprusu
    _main_ortami(monkeypatch, tmp_path, ["--kaynak", "ag", "--sohbet", "--ev"])
    dokunulan = []
    monkeypatch.setattr(ag_kaynak, "ayar_yukle",
                        lambda: dokunulan.append("cihaz.json") or {})
    monkeypatch.setattr(ag_kaynak, "ag_kaynak_kur",
                        lambda *a, **k: dokunulan.append("dugum"))
    monkeypatch.setattr(dinleyici, "_dugum_hoparloru_kur",
                        lambda adres: dokunulan.append("hoparlor"))
    for ad in ("cihaz_adlari", "EvArac", "EvKomut", "HavaArac"):
        monkeypatch.setattr(ev_koprusu, ad,
                            lambda *a, **k: dokunulan.append("ev"))
    monkeypatch.setenv("SES_STT", "bulut")
    monkeypatch.setenv("SES_TTS", "bulut")
    assert dinleyici.main() == 78
    assert dokunulan == []
    assert "ELEVENLABS_API_KEY" in _tek_satir_ayar_mesaji(capsys)

    monkeypatch.setenv("ELEVENLABS_API_KEY", "sahte-anahtar")
    monkeypatch.setenv("SES_TTS", "yanlis")
    assert dinleyici.main() == 78
    assert dokunulan == []
    mesaj = _tek_satir_ayar_mesaji(capsys)
    assert "SES_TTS" in mesaj and "sahte-anahtar" not in mesaj


def test_main_cihaz_json_okunamiyorsa_78(monkeypatch, tmp_path, capsys):
    # Kurulu sunucuda olasi durum: dosya var ama servis kullanicisi okuyamiyor.
    from ses import ag_kaynak
    _main_ortami(monkeypatch, tmp_path, ["--kaynak", "ag"])

    def izin_yok():
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(ag_kaynak, "ayar_yukle", izin_yok)
    assert dinleyici.main() == 78
    mesaj = _tek_satir_ayar_mesaji(capsys)
    assert "cihaz.json okunamadi" in mesaj and "Permission denied" in mesaj


def test_main_motor_kurulurken_cikan_ayar_eksigi_de_78(monkeypatch, tmp_path, capsys):
    # On denetimin goremedigi eksik (yerel STT paketi kurulu degil).
    from ses import hatalar, stt
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))

    def paket_yok(*a, **k):
        raise hatalar.AyarEksik("yerel STT icin 'faster-whisper' kurulu degil.")
    monkeypatch.setattr(stt, "stt_kur", paket_yok)
    assert dinleyici.main() == 78
    assert "faster-whisper" in _tek_satir_ayar_mesaji(capsys)


def test_motor_secimi_denetimi_motoru_kurmadan_karar_verir():
    from ses import hatalar, stt, tts
    for modul, ad in ((stt, "SES_STT"), (tts, "SES_TTS")):
        assert modul.secimi_denetle(ortam={}) == "yerel"
        assert modul.secimi_denetle(
            ortam={ad: "bulut", "ELEVENLABS_API_KEY": "x"}) == "bulut"
        assert modul.secimi_denetle("yerel", ortam={ad: "bulut"}) == "yerel"
        with pytest.raises(hatalar.AyarEksik) as eksik:
            modul.secimi_denetle(ortam={ad: "bulut"})
        assert "ELEVENLABS_API_KEY" in str(eksik.value)
        with pytest.raises(hatalar.GecersizAyar):
            modul.secimi_denetle(ortam={ad: "yanlis"})


def test_main_gecici_ariza_ayar_eksigi_sayilmaz(monkeypatch, tmp_path):
    # Ag / model indirme gibi gecici bir ariza 78 ile cikmaz: hata oldugu
    # gibi yukselir (kod 1), denetleyici yeniden baslatabilir.
    from ses import stt
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))

    def gecici(*a, **k):
        raise RuntimeError("model indirilemedi: ag yok")
    monkeypatch.setattr(stt, "stt_kur", gecici)
    with pytest.raises(RuntimeError):
        dinleyici.main()


def test_ayar_hatalari_eski_hata_turleriyle_uyumlu():
    from ses import hatalar
    assert issubclass(hatalar.AyarEksik, RuntimeError)
    assert issubclass(hatalar.GecersizAyar, ValueError)
    assert issubclass(hatalar.GecersizAyar, hatalar.AyarEksik)


def test_dugum_geri_gelince_bekleme_sifirlanir(capsys):
    denemeler = []
    d, saat = _kopuk_dinleyici(lambda: denemeler.append(saat[0]))
    d.adim()
    saat[0] += dinleyici.YEDEK_ILK_BEKLEME_SN
    d.adim()
    assert len(denemeler) == 2
    d._kaynak.kopuk = False              # ornek ozelligi: dugum dondu
    d.adim()
    assert "ses dugumu geri geldi" in capsys.readouterr().out
    d._kaynak.kopuk = True
    d.adim()                             # yeni kopus: hemen denenir
    assert len(denemeler) == 3
    assert "ses dugumu koptu" in capsys.readouterr().out


def test_main_ctrl_c_ve_sigterm_kapanisi_sifir_kalir(monkeypatch, tmp_path, capsys):
    from ses import stt
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))
    monkeypatch.setattr(stt, "stt_kur", lambda *a, **k: SahteStt(""))

    def kullanici_durdurdu(d):           # SIGTERM de KeyboardInterrupt olur
        raise KeyboardInterrupt
    monkeypatch.setattr(dinleyici, "_dinle_dongusu", kullanici_durdurdu)
    assert dinleyici.main() == 0
    cikti = capsys.readouterr().out
    assert "gorusuruz" in cikti and "baslayamadim" not in cikti


def test_main_kaynak_bitince_de_sifir(monkeypatch, tmp_path):
    from ses import stt
    _main_ortami(monkeypatch, tmp_path, [])
    monkeypatch.setattr(dinleyici, "_mikrofon_ac", lambda: SahteKaynak([]))
    monkeypatch.setattr(stt, "stt_kur", lambda *a, **k: SahteStt(""))
    monkeypatch.setattr(dinleyici, "_dinle_dongusu", lambda d: None)
    assert dinleyici.main() == 0


def test_modul_olarak_kosunca_main_kodu_surecin_cikis_kodu_olur(monkeypatch):
    """`python -m ses.dinleyici`: main()'in dondurdugu kod sys.exit'e gider
    (systemd bunu gorur). Bulut STT secili ama anahtar yok = 78; on denetim
    hicbir cihaza / aga dokunmadan karar verir."""
    import runpy
    import warnings
    monkeypatch.setattr(sys, "argv", ["dinleyici"])
    monkeypatch.setenv("SES_STT", "bulut")
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as cikis:
            runpy.run_module("ses.dinleyici", run_name="__main__")
    assert cikis.value.code == dinleyici.CIKIS_AYAR_EKSIK


def test_yedek_mikrofona_gecince_eski_kaynak_birakilir():
    # Ses dugumu kaynagi arka planda yeniden baglanmayi surdurmesin.
    class BirakilabilirKopukKaynak(KopukKaynak):
        birakildi = False

        def birak(self):
            self.birakildi = True

    eski = BirakilabilirKopukKaynak()
    yedek = SahteKaynak([SESSIZ])
    d = dinleyici.Dinleyici(eski, SahteStt(""), yedek_kaynak_kur=lambda: yedek)
    d.adim()
    assert d._kaynak is yedek and eski.birakildi is True


def test_yedek_mikrofon_yoksa_kaynak_birakilmaz(capsys):
    class BirakilabilirKopukKaynak(KopukKaynak):
        birakildi = False

        def birak(self):
            self.birakildi = True

    eski = BirakilabilirKopukKaynak()
    d = dinleyici.Dinleyici(eski, SahteStt(""), yedek_kaynak_kur=lambda: None)
    d.adim()
    assert d._kaynak is eski and eski.birakildi is False
    assert "yeniden baglanma ayrica suruyor" in capsys.readouterr().out


# --- Ses dugumu baglantisi tur ortasinda duserse (gercek AgKaynagi) ----------

def _pcm16(parca):
    return (parca * 32767).astype(np.int16).tobytes()


def test_dinleme_sirasinda_baglanti_duserse_tur_temiz_kapanir_sonra_yeni_tur_calisir():
    from ses import ag_kaynak
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4000, zaman_asimi_sn=0.005,
                                 cihaz_uyandirma=True)
    gidenler = []
    kaynak._olay_gonder = gidenler.append
    stt = SiraliStt(["ışığı aç"])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, stt, sohbet)

    kaynak.uyandi("okay nabu")
    for _ in range(2):                   # kullanici konusuyor, cumle yarim
        kaynak.ekle(_pcm16(KONUSMA))
        d.adim()
    assert d._cihaz_tur is not None and d._biriken
    uyaninca = list(sohbet.olaylar)      # uyanmanin kendi olayi (selamsiz)
    assert uyaninca == ["baslat-selamsiz"]

    gidenler.clear()
    kaynak.baglanti_dustu()              # baglanti koptu (ag is parcacigi)
    for _ in range(30):
        d.adim()
    assert d._cihaz_tur is None and d._biriken == []   # asili durum yok
    assert stt.cagri == 0                # yarim cumle STT'ye gitmedi
    assert sohbet.olaylar == uyaninca    # Claude'a gitmedi, selam/ses yok
    assert gidenler == []                # olu baglantiya olay gitmedi
    assert kaynak.kopuk is False         # mikrofon yedegine dusulmedi

    # Yeniden baglandi (kancalar yeniden bagli): yeni uyanma normal isler.
    kaynak._olay_gonder = gidenler.append
    kaynak.uyandi("okay nabu")
    for parca in (KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ):
        kaynak.ekle(_pcm16(parca))
        d.adim()
    assert stt.cagri == 1
    assert sohbet.olaylar[-1] == ("cevapla", "ışığı aç")
    assert "selam" not in sohbet.olaylar
    assert "dinleme_bitti" in gidenler


# --- --ev: Claude'un ev araclari (ev_kontrol + hava_durumu) ---

def test_ev_araclari_hava_araci_ev_sunucusu_kapaliyken_de_tanitilir(
        monkeypatch):
    """Hava araci sabit tanimli: ev sunucusu ya da cihaz yokken de listede
    (cagrilinca "hata: ..." doner, Claude ulasamadigini soyler)."""
    from ses import ev_koprusu
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: None)
    yurut = {"hafizaya_not": object()}
    ek, tv = dinleyici._ev_araclari_kur(yurut)
    assert [a["name"] for a in ek] == ["hava_durumu"]
    assert isinstance(yurut["hava_durumu"], ev_koprusu.HavaArac)
    assert "ev_kontrol" not in yurut and tv is None


def test_ev_araclari_ev_kontrol_ve_hava_birlikte(monkeypatch):
    from ses import ev_koprusu
    tanim = {"name": "ev_kontrol", "description": "x", "input_schema": {
        "type": "object", "properties": {"cihaz": {"enum": ["lamba"]}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: tanim)
    monkeypatch.delenv("SES_TV_SUSTUR", raising=False)
    yurut = {}
    ek, tv = dinleyici._ev_araclari_kur(yurut)
    assert [a["name"] for a in ek] == ["ev_kontrol", "hava_durumu"]
    assert set(yurut) == {"ev_kontrol", "hava_durumu"}
    assert tv is None


def test_ev_araclari_tv_susturucu_eskisi_gibi_yalniz_istenince(monkeypatch):
    from ses import ev_koprusu
    tanim = {"name": "ev_kontrol", "description": "x", "input_schema": {
        "type": "object", "properties": {"cihaz": {"enum": ["tv"]}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: tanim)
    monkeypatch.setenv("SES_TV_SUSTUR", "1")
    monkeypatch.delenv("SES_UYANINCA_KIS", raising=False)
    yurut = {}
    ek, tv = dinleyici._ev_araclari_kur(yurut)
    assert isinstance(tv, ev_koprusu.TvSusturucu)
    assert [a["name"] for a in ek] == ["ev_kontrol", "hava_durumu"]


# --- Tur izleyicileri (uyaninca kisma, tur kaydi): dinleyicinin kancalari ----

class _Izleyici:
    """Dinleyicinin tur olaylarini sirasiyla kaydeder (tik haric)."""

    def __init__(self):
        self.olaylar = []
        self.tik_sayisi = 0

    def tur_basladi(self, tur):
        self.olaylar.append(("basladi", tur))

    def konusma_basladi(self, indeks):
        self.olaylar.append(("konusma", indeks))

    def konusma_bitti(self, indeks):
        self.olaylar.append(("konusma_bitti", indeks))

    def stt(self, ses, metin, neden):
        self.olaylar.append(("stt", len(ses), metin, neden))

    def tur_kapandi(self, ozet):
        self.olaylar.append(("kapandi", ozet))

    def tik(self):
        self.tik_sayisi += 1

    def kapanis(self):
        return [o[1] for o in self.olaylar if o[0] == "kapandi"]


def test_izleyici_tur_olaylarini_sirasiyla_alir():
    kaynak = CihazKaynagi([SESSIZ, KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ])
    iz = _Izleyici()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["ışığı aç"]), SelamliSohbet(),
                           tur_izleyicileri=[iz])
    _kostur(d)
    adlar = [o[0] for o in iz.olaylar]
    assert adlar == ["basladi", "konusma", "konusma_bitti", "stt", "kapandi"]
    assert iz.olaylar[0] == ("basladi", "uyanma")
    assert iz.olaylar[1] == ("konusma", 1)          # 2. parca: ilk soz
    assert iz.olaylar[2] == ("konusma_bitti", 5)
    # STT'ye giden ses: onceki parca + 2 soz + 3 kuyruk parcasi
    assert iz.olaylar[3] == ("stt", 6 * 4000, "ışığı aç", None)
    ozet = iz.kapanis()[0]
    assert ozet["sonuc"] == "beyne gitti" and ozet["yol"] == "sohbet"
    assert len(ozet["seviyeler"]) == 6 and ozet["seviyeler"][1] > 0.1
    assert ozet["kesildi"] is False
    assert iz.tik_sayisi >= 7                       # her adimda


def test_izleyici_sessiz_tur_soz_yok_diye_kapanir():
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    bekleme = int(dinleyici.CIHAZ_BEKLEME_SN / 0.25)
    kaynak = CihazKaynagi([SESSIZ] * (efendim + bekleme + 4))
    iz = _Izleyici()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt([]), SelamliSohbet(),
                           tur_izleyicileri=[iz])
    _kostur(d)
    assert [o[0] for o in iz.olaylar] == ["basladi", "kapandi"]
    assert iz.kapanis()[0]["sonuc"] == "soz yok"


def test_izleyici_suzgece_takilan_tur():
    efendim = int(dinleyici.EFENDIM_SN / 0.25)
    bekleme = int(dinleyici.CIHAZ_BEKLEME_SN / 0.25)
    kaynak = CihazKaynagi([KONUSMA, SESSIZ, SESSIZ, SESSIZ]
                          + [SESSIZ] * (efendim + bekleme + 4))
    iz = _Izleyici()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["Nothing."]), SelamliSohbet(),
                           dokum_suzgeci=_atan_suzgec, tur_izleyicileri=[iz])
    _kostur(d)
    stt = [o for o in iz.olaylar if o[0] == "stt"]
    assert stt[0][2:] == ("Nothing.", "uydurma")
    assert iz.kapanis()[0]["sonuc"] == "suzgece takildi"


def test_izleyici_bana_soylenmedi_sonucu_ve_efendim_yine_denir():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: False
    bayrak = [False]

    def yok_sayildi():
        yok, bayrak[0] = bayrak[0], False
        return yok
    sohbet.yok_sayildi = yok_sayildi

    def cevapla(metin):
        sohbet._mesgul = True
        bayrak[0] = True
    sohbet.cevapla = cevapla
    iz = _Izleyici()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["Rusya'da daha ünlü"]), sohbet,
                           tur_izleyicileri=[iz])
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False
    d.adim()
    assert iz.kapanis()[0]["sonuc"] == "bana soylenmedi"
    assert sohbet.olaylar[-1] == "selam"                    # davranis ayni
    assert kaynak.olaylar[-2:] == ["bitti", "dinlemeyi_ac"]


def test_izleyici_dugum_turu_kesince_de_tur_kapanir():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ,
                           SESSIZ, SESSIZ], durdurmalar=(5,))
    sohbet = SelamliSohbet()

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    iz = _Izleyici()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["uzun anlat"]), sohbet,
                           tur_izleyicileri=[iz])
    for _ in range(6):
        d.adim()
    ozetler = iz.kapanis()
    assert len(ozetler) == 1 and ozetler[0]["kesildi"] is True
    assert ozetler[0]["sonuc"] == "beyne gitti"


def test_izleyici_devam_turu_devam_diye_baslar():
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ]
                          + [KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ],
                          uyanmalar=(0, 7))
    sohbet = SelamliSohbet()
    sohbet.soru_soruldu = lambda: True

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    iz = _Izleyici()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["ışığı kapat", "salon"]),
                           sohbet, tur_izleyicileri=[iz])
    for _ in range(5):
        d.adim()
    sohbet._mesgul = False             # "Hangi ışığı?" bitti -> dinlemeyi_ac
    d.adim()
    assert kaynak.olaylar[-1] == "dinlemeyi_ac"
    _kostur(d)                          # dugum yeniden uyandi (devam turu)
    basladi = [o[1] for o in iz.olaylar if o[0] == "basladi"]
    assert basladi == ["uyanma", "devam"]
    assert len(iz.kapanis()) == 1       # ikinci tur cevapta, henuz acik


def test_izleyici_patlarsa_konusma_yolu_bozulmaz(capsys):
    class Patlak:
        def __getattr__(self, ad):
            def patla(*a):
                raise RuntimeError("bozuk izleyici")
            return patla
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ])
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["ışığı aç"]), sohbet,
                           tur_izleyicileri=[Patlak()])
    _kostur(d)
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "ışığı aç")]
    assert kaynak.olaylar[-1] == "bitti"


def test_izleyici_tik_muzik_modu_acikken_de_calisir():
    class AcikMuzik:
        bekliyor, acik = False, True

        def parca(self, p):
            pass

        def adim(self):
            return True
    iz = _Izleyici()
    d = dinleyici.Dinleyici(SahteKaynak([SESSIZ] * 3), SahteStt(""),
                            muzik=AcikMuzik(), tur_izleyicileri=[iz])
    for _ in range(3):
        d.adim()
    assert iz.tik_sayisi == 3


def test_uyaninca_kisma_dinleyiciyle_cevap_bitince_bekleme_sonra_geri_gelir():
    from ses import ev_koprusu
    import json as json_modulu

    class Ev:
        def __init__(self):
            self.ses = 25

        def __call__(self, girdi):
            if girdi["eylem"] == "durum":
                return json_modulu.dumps({"acik": True, "ses": self.ses,
                                          "sessiz": False})
            self.ses = int(girdi["deger"])
            return "tamam"
    ev, saat = Ev(), [0.0]
    kisici = ev_koprusu.UyanincaKisici(ev, cihazlar=("soundbar",),
                                       arka_planda=False,
                                       saat=lambda: saat[0], bekleme_sn=6)
    kaynak = CihazKaynagi([KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ]
                          + [SESSIZ] * 40)
    sohbet = SelamliSohbet()

    def cevapla(metin):
        sohbet._mesgul = True
    sohbet.cevapla = cevapla
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["bir fıkra anlat"]), sohbet,
                           tur_izleyicileri=[kisici])
    d.adim()
    assert ev.ses == 9                       # uyaninca kisildi
    for _ in range(4):
        d.adim()
        saat[0] += 0.25
    assert ev.ses == 9                       # Claude konusuyor: kisik
    saat[0] += 60
    d.adim()
    assert ev.ses == 9                       # cevap uzun da surse kisik
    sohbet._mesgul = False                   # cevap bitti -> tur kapanir
    d.adim()
    saat[0] += 5.75
    d.adim()
    assert ev.ses == 9
    saat[0] += 0.5
    d.adim()
    assert ev.ses == 25


def test_ev_araclari_uyaninca_kisma_acikken_kisici_doner(monkeypatch, capsys):
    from ses import ev_koprusu
    tanim = {"name": "ev_kontrol", "description": "x", "input_schema": {
        "type": "object",
        "properties": {"cihaz": {"enum": ["lamba", "soundbar", "tv"]}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: tanim)
    monkeypatch.delenv("SES_TV_SUSTUR", raising=False)
    monkeypatch.setenv("SES_UYANINCA_KIS", "1")
    monkeypatch.delenv("SES_KISMA_ORANI", raising=False)
    monkeypatch.delenv("SES_KISMA_BEKLEME_SN", raising=False)
    yurut = {}
    ek, kisici = dinleyici._ev_araclari_kur(yurut)
    assert isinstance(kisici, ev_koprusu.UyanincaKisici)
    assert kisici.cihazlar == ("soundbar", "tv")
    assert [a["name"] for a in ek] == ["ev_kontrol", "hava_durumu"]
    assert not isinstance(yurut["ev_kontrol"], ev_koprusu.EvArac)  # sarili
    assert ("uyaninca kisma: ACIK (oran 0.35, bekleme 6 sn; cihazlar: "
            "soundbar, tv)") in capsys.readouterr().out


def test_ev_araclari_kisma_yalniz_listedeki_cihazlar(monkeypatch, capsys):
    from ses import ev_koprusu
    tanim = {"name": "ev_kontrol", "description": "x", "input_schema": {
        "type": "object", "properties": {"cihaz": {"enum": ["tv"]}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: tanim)
    monkeypatch.setenv("SES_UYANINCA_KIS", "1")
    monkeypatch.setenv("SES_TV_SUSTUR", "1")
    _, kisici = dinleyici._ev_araclari_kur({})
    assert isinstance(kisici, ev_koprusu.UyanincaKisici)   # kisma kazanir
    assert kisici.cihazlar == ("tv",)
    cikti = capsys.readouterr().out
    assert "cihazlar: tv)" in cikti
    assert len([s for s in cikti.splitlines() if "SES_TV_SUSTUR" in s]) == 1


def test_ev_araclari_kisma_kapaliyken_satir_yazar(monkeypatch, capsys):
    from ses import ev_koprusu
    tanim = {"name": "ev_kontrol", "description": "x", "input_schema": {
        "type": "object", "properties": {"cihaz": {"enum": ["soundbar"]}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: tanim)
    monkeypatch.delenv("SES_UYANINCA_KIS", raising=False)
    monkeypatch.delenv("SES_TV_SUSTUR", raising=False)
    _, kisici = dinleyici._ev_araclari_kur({})
    assert kisici is None
    assert "uyaninca kisma: kapali" in capsys.readouterr().out


def test_ev_araclari_kisma_cihaz_yoksa_kapali(monkeypatch, capsys):
    from ses import ev_koprusu
    tanim = {"name": "ev_kontrol", "description": "x", "input_schema": {
        "type": "object", "properties": {"cihaz": {"enum": ["lamba"]}}}}
    monkeypatch.setattr(ev_koprusu.EvArac, "tanim", lambda self: tanim)
    monkeypatch.setenv("SES_UYANINCA_KIS", "1")
    _, kisici = dinleyici._ev_araclari_kur({})
    assert kisici is None
    assert "uyaninca kisma: kapali" in capsys.readouterr().out


# --- Kapanis: SIGTERM'de (guncelle.sh) kisilan ses geri alinir --------------

@pytest.fixture
def sigterm_geri_koy():
    import signal
    eski = signal.getsignal(signal.SIGTERM)
    yield
    signal.signal(signal.SIGTERM, eski)


def _kisma_main_ortami(monkeypatch, tmp_path, dongu):
    """main()'i --sohbet --ev ile, gercek SIGTERM isleyicisiyle kosturur;
    ag / Claude / ses dugumu yerine sahteler. Kisici: gercek sinif, sahte
    ev araci."""
    import json as json_modulu
    from ses import ev_koprusu, stt, vad
    from sohbet import beyin
    monkeypatch.setattr(sys, "argv", ["dinleyici", "--sohbet", "--ev"])
    monkeypatch.setenv("HAALAND_DURUM_DIZINI", str(tmp_path))
    monkeypatch.setenv("MUZIK_MODU", "0")
    monkeypatch.setenv("SES_KONUS_PORT", "0")
    for ad in ("ELEVENLABS_API_KEY", "SES_TTS_SES", "SES_STT", "SES_TTS",
               "SES_TUR_KAYIT"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setattr(dinleyici, "_mikrofon_ac",
                        lambda sessiz=False: SahteKaynak([]))
    monkeypatch.setattr(stt, "stt_kur", lambda *a, **k: SahteStt(""))
    monkeypatch.setattr(ev_koprusu, "cihaz_adlari", lambda *a, **k: [])
    monkeypatch.setattr(beyin, "Beyin", lambda **k: object())

    def vadsiz():
        raise RuntimeError("vad yok (test)")
    monkeypatch.setattr(vad, "vad_kur", vadsiz)
    ev = {"ses": 25, "yazilan": []}

    def arac(girdi):
        if girdi["eylem"] == "durum":
            return json_modulu.dumps({"acik": True, "ses": ev["ses"],
                                      "sessiz": False})
        ev["ses"] = int(girdi["deger"])
        ev["yazilan"].append(ev["ses"])
        return "tamam"
    kisici = ev_koprusu.UyanincaKisici(arac, cihazlar=("soundbar",))

    def ev_araclari(yurut):
        return [], kisici
    monkeypatch.setattr(dinleyici, "_ev_araclari_kur", ev_araclari)
    monkeypatch.setattr(dinleyici, "_dinle_dongusu", dongu)
    return kisici, ev


def test_main_sigtermde_kisilan_sesi_geri_alir(monkeypatch, tmp_path, capsys,
                                               sigterm_geri_koy):
    import os
    import signal

    def dongu(d):
        d._tur_olayi("tur_basladi", "uyanma")    # uyandi: ses kisilir
        kisici.bekle(5)
        assert ev["ses"] == 9
        os.kill(os.getpid(), signal.SIGTERM)    # guncelle.sh / systemctl
        for _ in range(10 ** 6):
            pass
        raise AssertionError("SIGTERM dongu kirmadi")
    kisici, ev = _kisma_main_ortami(monkeypatch, tmp_path, dongu)
    assert dinleyici.main() == 0
    assert ev["ses"] == 25 and ev["yazilan"] == [9, 25]
    cikti = capsys.readouterr().out
    assert "gorusuruz" in cikti and "kisma geri: soundbar 9 -> 25" in cikti
    assert "tur kaydi: kapali" in cikti            # varsayilan: kayit yok


def test_main_kapanista_bir_adim_patlasa_da_ses_geri_alinir(
        monkeypatch, tmp_path, capsys, sigterm_geri_koy):
    from ses import telefon

    class PatlakUc:
        def kapat(self):
            raise RuntimeError("uc kapanmadi")

    def dongu(d):
        d._tur_olayi("tur_basladi", "uyanma")
        kisici.bekle(5)
        raise KeyboardInterrupt
    kisici, ev = _kisma_main_ortami(monkeypatch, tmp_path, dongu)
    monkeypatch.setenv("SES_KONUS_PORT", "8799")
    monkeypatch.setattr(telefon, "sunucu_baslat", lambda *a, **k: PatlakUc())
    assert dinleyici.main() == 0
    assert ev["ses"] == 25


def test_sigterm_bloklayan_okumada_da_temizlik_calisir(tmp_path):
    """Gercek surec + gercek sinyal: ana is parcacigi ses dugumu kaynaginin
    okumasinda (kuyruk beklemesi) beklerken SIGTERM gelir; main()'deki
    akisin aynisi temizligi calistirip 0 ile cikar."""
    import subprocess
    import textwrap
    isaret = tmp_path / "temizlendi"
    betik = textwrap.dedent("""
        import sys
        sys.path.insert(0, %r)
        from ses import ag_kaynak, dinleyici

        class Bekleyen:
            def __init__(self):
                self.kaynak = ag_kaynak.AgKaynagi(cihaz_uyandirma=True,
                                                  zaman_asimi_sn=0.25)
                self.ilk = True

            def adim(self):
                if self.ilk:
                    self.ilk = False
                    print("okuyor", flush=True)
                self.kaynak.oku()
                return True

        dinleyici._sigterm_kur()
        try:
            dinleyici._dinle_dongusu(Bekleyen())
        except KeyboardInterrupt:
            print("gorusuruz", flush=True)
        finally:
            open(%r, "w").write("tamam")
        sys.exit(0)
    """) % (str(Path(dinleyici.__file__).resolve().parent.parent),
            str(isaret))
    surec = subprocess.Popen([sys.executable, "-c", betik],
                             stdout=subprocess.PIPE, text=True)
    try:
        assert surec.stdout.readline().strip() == "okuyor"
        import time
        time.sleep(0.4)                    # kuyruk beklemesinin icinde
        surec.terminate()                  # SIGTERM
        cikis = surec.wait(timeout=10)
    finally:
        if surec.poll() is None:
            surec.kill()
    assert cikis == 0
    assert isaret.read_text() == "tamam"
    assert "gorusuruz" in surec.stdout.read()


# --- Sureli tur kaydi (ses/tur_kayit.py): gercek AgKaynagi + Dinleyici -------

def test_tur_kaydi_dinleyiciyle_uyanmadan_tur_kapanisina_kadar_kaydeder(
        tmp_path):
    import datetime
    import json as json_modulu
    import wave
    from ses import ag_kaynak, tur_kayit
    simdi = datetime.datetime.now(datetime.timezone.utc)
    ortam = {"SES_TUR_KAYIT": "1",
             "SES_TUR_KAYIT_BITIS": (simdi + datetime.timedelta(hours=1))
             .isoformat(), "SES_TUR_KAYIT_KLASOR": str(tmp_path / "k")}
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4000, zaman_asimi_sn=0.005,
                                 cihaz_uyandirma=True)
    kaynak._olay_gonder = lambda ad: None
    kayit = tur_kayit.kur(kaynak, ortam)
    kayit._arka_planda = False
    sohbet = SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, SiraliStt(["ışığı aç"]), sohbet,
                           tur_izleyicileri=[kayit])
    ikinci = (np.full(4000, 0.05, dtype=np.float32) * 32767).astype(
        np.int16).tobytes()
    kaynak.ekle(_pcm16(KONUSMA), ikinci)  # uyanma oncesi: yazilmaz
    kaynak.uyandi("okay nabu")
    for parca in (KONUSMA, KONUSMA, SESSIZ, SESSIZ, SESSIZ, SESSIZ):
        kaynak.ekle(_pcm16(parca), ikinci)
        d.adim()
    assert sohbet.olaylar[-1] == ("cevapla", "ışığı aç")
    kaynak.ekle(_pcm16(KONUSMA), ikinci)  # tur kapandiktan sonra: yazilmaz
    d.adim()
    klasor = tmp_path / "k"
    with wave.open(str(next(klasor.glob("*-tur.wav")))) as w:
        # tur 5. parcada kapandi (3 sessiz parca = cumle sonu)
        assert w.getnchannels() == 2 and w.getnframes() == 5 * 4000
    assert len(list(klasor.glob("*-stt.wav"))) == 1
    j = json_modulu.loads(next(klasor.glob("*.json")).read_text())
    assert j["tur"] == "uyanma" and j["sonuc"] == "beyne gitti"
    assert j["dokum"] == "ışığı aç" and j["ses"]["kanal1"] is True
    assert j["dinleyici"]["konusma"] == [{"bas": 0, "son": 4}]
    assert j["kisma"] == {"acik": False}


def test_main_tur_kaydi_mikrofon_kaynaginda_acilmaz(monkeypatch, tmp_path,
                                                   capsys, sigterm_geri_koy):
    import datetime

    def dongu(d):
        assert not any(type(i).__name__ == "TurKaydi"
                       for i in d._tur_izleyicileri)
        raise KeyboardInterrupt
    _kisma_main_ortami(monkeypatch, tmp_path, dongu)
    monkeypatch.setenv("SES_TUR_KAYIT", "1")
    monkeypatch.setenv("SES_TUR_KAYIT_BITIS", (
        datetime.datetime.now(datetime.timezone.utc)
        + datetime.timedelta(hours=1)).isoformat())
    monkeypatch.setenv("SES_TUR_KAYIT_KLASOR", str(tmp_path / "k"))
    assert dinleyici.main() == 0
    assert ("tur kaydi: kapali (yalniz ses dugumu kaynaginda)"
            in capsys.readouterr().out)
    assert not (tmp_path / "k").exists()


# --- Tur zamani: "zaman: ..." satiri (yalniz gunluk; davranis degismez) ------
# Kayitta cihaz eyleminin ne zaman bittigi gorunmuyordu. Her islenen
# cumleye "duydum:"dan sonra TEK satir duser.

class SahteSaat:
    """Elle ilerleyen saat: sahte STT / ev / TTS harcadiklari sureyi
    ilerletir; satirdaki her alan dogru adima ait olmali."""

    def __init__(self):
        self.an = 100.0

    def __call__(self):
        return self.an

    def ilerlet(self, sn):
        self.an += sn


class SureliStt(SiraliStt):
    def __init__(self, saat, metinler, sure):
        super().__init__(metinler)
        self._saat, self._sure = saat, sure

    def cozumle(self, ses, ornek_hizi):
        self._saat.ilerlet(self._sure)
        return super().cozumle(ses, ornek_hizi)


class SureliTts(SahteTts):
    def __init__(self, saat, sure, patla=False):
        super().__init__()
        self._saat, self._sure, self._patla = saat, sure, patla

    def soyle(self, metin):
        self._saat.ilerlet(self._sure)
        if self._patla:
            raise RuntimeError("hoparlor yok")
        super().soyle(metin)


def _zaman_satirlari(cikti):
    return [s for s in cikti.splitlines() if s.startswith("zaman:")]


def _sureli_ev(saat, sure, cevap):
    def ev(metin):
        saat.ilerlet(sure)
        return cevap
    return ev


def _zamanli_sohbet_dinleyicisi(saat, metin, stt_sn, **kw):
    sohbet = kw.pop("sohbet", None) or SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SureliStt(saat, [metin], stt_sn),
                           sohbet, **kw)
    d._saat = saat
    d.durum = "SOHBET"
    return d


def test_zaman_satiri_ev_yolunda_ev_ve_soz_suresini_ayri_yazar(capsys):
    saat = SahteSaat()
    d = _zamanli_sohbet_dinleyicisi(
        saat, "ışığı kapat", 0.62, tts=SureliTts(saat, 0.95),
        ev_komut=_sureli_ev(saat, 0.41, "tamam"))
    _kostur(d)
    cikti = capsys.readouterr().out
    assert _zaman_satirlari(cikti) == [
        "zaman: stt 0.62 sn | yol ev | ev 0.41 sn | soz 0.95 sn"]
    assert cikti.index("duydum: ışığı kapat") < cikti.index("zaman:")


def test_zaman_satiri_sohbette_ev_yok_suresi_ve_cevabin_arkada_surdugu(capsys):
    # Claude cevabi arka planda surer: satirdaki sure yalniz yonlendirmedir
    # (ev denemesi + Claude turunu baslatma), cevabin kendisi DEGIL.
    saat = SahteSaat()
    sohbet = SahteSohbet()
    sohbet.cevapla = lambda m: (saat.ilerlet(0.02),
                                sohbet.olaylar.append(("cevapla", m)))
    d = _zamanli_sohbet_dinleyicisi(
        saat, "bugün nasılsın", 0.71, sohbet=sohbet,
        ev_komut=_sureli_ev(saat, 0.03, None))
    _kostur(d)
    assert ("cevapla", "bugün nasılsın") in sohbet.olaylar
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.71 sn | yol sohbet | ev-yok 0.03 sn"
        " | yonlendirme 0.05 sn | claude arkada"]


def test_zaman_satiri_ses_yolunda_yonlendirme_suresi(capsys):
    # Ev'den once eslesen kural katmani: ev alani yok, sure yonlendirmede.
    saat = SahteSaat()
    d = _zamanli_sohbet_dinleyicisi(
        saat, "sesini kıs", 0.80, tts=SureliTts(saat, 0.10),
        ses_komut=lambda m: (saat.ilerlet(0.05)
                             or _SesSonucu("Tamam, sesimi kıstım.")))
    _kostur(d)
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.80 sn | yol ses | yonlendirme 0.15 sn"]


@pytest.mark.parametrize("metin, suzgec", [
    ("", None),                                   # STT bos dondu
    ("Altyazı M.K.", lambda m: "uydurma"),        # suzgece takildi
])
def test_zaman_satiri_bos_ya_da_suzulen_dokumde_de_yazilir(capsys, metin,
                                                           suzgec):
    saat = SahteSaat()
    ev_cagrilari = []
    d = _zamanli_sohbet_dinleyicisi(
        saat, metin, 0.40, dokum_suzgeci=suzgec,
        ev_komut=lambda m: ev_cagrilari.append(m))
    _kostur(d)
    assert ev_cagrilari == []
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.40 sn | yol -"]


def test_zaman_satiri_sohbetsiz_yolda_eslesme_yoksa_yol_yok(capsys):
    saat = SahteSaat()
    d = dinleyici.Dinleyici(
        SahteKaynak(KONUSMA_CUMLESI), SureliStt(saat, ["hava çok güzel"], 0.5),
        sessiz_parca=3, ev_komut=_sureli_ev(saat, 0.03, None))
    d._saat = saat
    _kostur(d)
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.50 sn | yol yok | ev-yok 0.03 sn | yonlendirme 0.03 sn"]


def test_zaman_satiri_her_cumlede_bir_kez(capsys):
    saat = SahteSaat()
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI + SAGIR_BOSLUK + KONUSMA_CUMLESI,
        SureliStt(saat, ["ışığı kapat", "ışığı aç"], 0.5), sohbet,
        tts=SureliTts(saat, 0.25), ev_komut=_sureli_ev(saat, 0.25, "tamam"))
    d._saat = saat
    d.durum = "SOHBET"
    _kostur(d)
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.50 sn | yol ev | ev 0.25 sn | soz 0.25 sn"] * 2


def test_zaman_satiri_hata_davranisini_degistirmez(capsys):
    # Cevap soylenirken hata: istisna eskisi gibi yukari cikar (dongu
    # yakalar), satir yine yazilir.
    saat = SahteSaat()
    d = _zamanli_sohbet_dinleyicisi(
        saat, "ışığı kapat", 0.62, tts=SureliTts(saat, 0.95, patla=True),
        ev_komut=_sureli_ev(saat, 0.41, "tamam"))
    with pytest.raises(RuntimeError, match="hoparlor yok"):
        _kostur(d)
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.62 sn | yol hata | ev 0.41 sn | soz 0.95 sn"
        " | yonlendirme 1.36 sn"]


# --- Ev cevabi: "tamam" -> "Okey" (yalniz SOYLENEN metin) --------------------
# Ev sunucusunun metni degismez (panel, uygulama, testler ona bagli);
# ceviri konusma noktasinda, _ev_dene'de.

@pytest.mark.parametrize("cevap, soylenen", [
    ("tamam", "Okey"),
    ("Tamam.", "Okey."),
    ("tamam — ama Salon ışığı cevap vermedi",
     "Okey, ama Salon ışığı cevap vermedi"),
    ("tamam — ama Lamba cevap vermedi. Ev ağında değilim; Lamba atlandı",
     "Okey, ama Lamba cevap vermedi. Ev ağında değilim; Lamba atlandı"),
    ("tamam. Ev ağında değilim; Lamba atlandı",
     "Okey. Ev ağında değilim; Lamba atlandı"),
    ("tamam, kapaniyor", "Okey, kapaniyor"),
    # dokunulmayanlar: tamam ile baslamayan, kelime siniri olmayan
    ("Salon ışığı açıldı.", "Salon ışığı açıldı."),
    ("evden çıkış — tamam. Lamba atlandı", "evden çıkış — tamam. Lamba atlandı"),
    ("tamamlandı", "tamamlandı"),
    ("tamamen kapalı", "tamamen kapalı"),
    ("Tamamı kapandı", "Tamamı kapandı"),
])
def test_ev_cevabi_soylenirken_bastaki_tamam_okey_olur(cevap, soylenen):
    assert dinleyici.ev_cevabi_soylenecek(cevap) == soylenen


def test_ev_cevabi_tamamla_baslamiyorsa_aynen_soylenir():
    tts = SahteTts()
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(KONUSMA_CUMLESI, SiraliStt(["ışığı kapat"]), sohbet,
                           tts=tts, ev_komut=lambda m: "tamamlandı")
    d.durum = "SOHBET"
    _kostur(d)
    assert tts.soylenenler == ["tamamlandı"]


def test_ev_cevabi_tireli_tamam_okey_virgul_ama_soylenir():
    tts = SahteTts()
    sohbet = SahteSohbet()
    sohbet.acik = True
    d = sohbetli_dinleyici(
        KONUSMA_CUMLESI, SiraliStt(["ışıkları kapat"]), sohbet, tts=tts,
        ev_komut=lambda m: "tamam — ama Lamba cevap vermedi")
    d.durum = "SOHBET"
    _kostur(d)
    assert tts.soylenenler == ["Okey, ama Lamba cevap vermedi"]


# --- Erken deneme (SES_ERKEN_DENEME): TV acikken cumle sonu ------------------
# TV kullanici kadar yuksekken sessizlik hic gelmez, tur 8 sn ust sinira
# dayanir. Konusma basindan +3,0 / +4,5 / +6,0 sn'de o ana kadarki ses ARKA
# PLANDA STT'ye gider; son sozcuk parcanin bitiminden >= 0,6 sn once bitmis
# VE metin ev katmaninin hizli yolunda eslesiyorsa tur o metinle biter (ikinci
# STT yok). Deneme kendi basina sohbete (Claude) bir sey gondermez; eslesen
# parca her cumle gibi yonlendirilir. Anahtar kapaliyken davranis
# birebir eskisi. Is parcacigi testte deterministik: erken_baslat enjekte.

AN_3 = int(3.0 / 0.25)      # +3,0 sn'ye varan parca sayisi (deneme bunun sonunda)
AN_45 = int(4.5 / 0.25)
AN_6 = int(6.0 / 0.25)
UST = int(dinleyici.CIHAZ_MAKS_SN / 0.25)


class ErkenStt(SiraliStt):
    """cozumle: normal cumle sonu (SiraliStt). cozumle_ayrintili: erken
    deneme; sirayla (metin, son_sozcuk_bitisi) ya da Exception."""

    def __init__(self, normal=(), erken=(), saat=None, sure=0.0):
        super().__init__(normal)
        self.erken = list(erken)
        self.erken_sesler = []
        self.erken_zaman_asimlari = []
        self._saat, self._sure = saat, sure

    def cozumle_ayrintili(self, ses, ornek_hizi, zaman_asimi=None):
        self.erken_sesler.append(len(ses))
        self.erken_zaman_asimlari.append(zaman_asimi)
        if self._saat is not None:
            self._saat.ilerlet(self._sure)
        sonuc = self.erken.pop(0)
        if isinstance(sonuc, Exception):
            raise sonuc
        return sonuc


class ElleBaslatici:
    """erken_baslat yerine: deneme hemen kosmaz, test isteyince kosar
    (yaris testleri; uyku / zamanlama yok)."""

    def __init__(self):
        self.isler = []
        self.toplam = 0

    def __call__(self, is_):
        self.isler.append(is_)
        self.toplam += 1

    def kostur(self):
        self.isler.pop(0)()


def _hemen(is_):
    is_()   # senkron: sonuc bir sonraki adimda toplanir


def _erken_dinleyici(kaynak, stt, ev_eslesir=lambda m: True, **kw):
    """Cihaz turu dinleyicisi, erken deneme acik. Ev komutu kaydedilir ve
    'tamam' doner (kw ile ezilebilir)."""
    ev = []

    def ev_komut(metin):
        ev.append(metin)
        return "tamam"
    kw.setdefault("ev_komut", ev_komut)
    kw.setdefault("erken_baslat", _hemen)
    kw.setdefault("erken_deneme", True)
    sohbet = kw.pop("sohbet", None) or SelamliSohbet()
    d = _cihaz_dinleyicisi(kaynak, stt, sohbet, ev_eslesir=ev_eslesir, **kw)
    return d, ev, sohbet


def _adimla(d, kac):
    for _ in range(kac):
        assert d.adim()


def _erken_satirlari(cikti):
    return [s for s in cikti.splitlines() if s.startswith("erken deneme:")]


def test_erken_anahtar_kapaliyken_deneme_yok_tur_ust_sinirda_biter(capsys):
    for kw in ({"erken_deneme": False},                 # anahtar kapali
               {"ev_eslesir": None},                     # ev katmani yok
               ):
        stt = ErkenStt(normal=["televizyonu durdur"],
                       erken=[("Televizyonu durdur.", 1.0)] * 3)
        kaynak = CihazKaynagi([KONUSMA] * UST + [SESSIZ] * 3)
        d, ev, _ = _erken_dinleyici(kaynak, stt, **kw)
        _kostur(d)
        assert stt.erken_sesler == [] and stt.cagri == 1
        assert ev == ["televizyonu durdur"]
        assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti",
                                  "bitti"]
    assert _erken_satirlari(capsys.readouterr().out) == []


def test_erken_stt_ayrintili_vermiyorsa_sessizce_kapali():
    # Yerel STT (faster-whisper) sozcuk zamani vermez: deneme hic atilmaz.
    stt = SiraliStt(["televizyonu durdur"])
    kaynak = CihazKaynagi([KONUSMA] * UST + [SESSIZ] * 3)
    baslatici = ElleBaslatici()
    d, ev, _ = _erken_dinleyici(kaynak, stt, erken_baslat=baslatici)
    _kostur(d)
    assert baslatici.toplam == 0 and ev == ["televizyonu durdur"]


def test_erken_cihaz_turu_disinda_deneme_yok():
    # Mikrofon kaynagi / metinle uyandirma: cihaz turu yok, deneme de yok.
    stt = ErkenStt(normal=["haaland"], erken=[("x", 0.1)] * 3)
    sohbet = SahteSohbet()
    baslatici = ElleBaslatici()
    d = sohbetli_dinleyici([KONUSMA] * 30 + [SESSIZ] * 3, stt, sohbet,
                           erken_deneme=True, ev_eslesir=lambda m: True,
                           erken_baslat=baslatici)
    _kostur(d)
    assert baslatici.toplam == 0


def test_erken_tv_acikken_3_sn_de_yakalanir_tur_o_metinle_biter(capsys):
    saat = SahteSaat()
    stt = ErkenStt(erken=[("Televizyonu durdur.", 2.3)], saat=saat, sure=0.7)
    kaynak = CihazKaynagi([KONUSMA] * (AN_3 + 1) + [SESSIZ] * 4)
    iz = _Izleyici()
    sorulan = []
    sayac = SahteSayac()
    d, ev, sohbet = _erken_dinleyici(
        kaynak, stt, ev_eslesir=lambda m: sorulan.append(m) or True,
        tur_izleyicileri=[iz], sayac=sayac)
    d._saat = saat
    _adimla(d, AN_3)                   # +3,0 sn: deneme atildi, sonuc hazir
    assert stt.erken_sesler == [AN_3 * 4000] and ev == []
    assert stt.erken_zaman_asimlari == [dinleyici.ERKEN_STT_ZAMANASIMI_SN]
    assert d.adim()                    # sonuc toplandi: tur bitti
    assert ev == ["Televizyonu durdur."]
    _kostur(d)
    # ev komutu TAM BIR KEZ; ikinci (normal) STT cagrisi yok
    assert ev == ["Televizyonu durdur."] and stt.cagri == 0
    assert sorulan == ["Televizyonu durdur."]
    assert sayac.sayi == 1             # deneme sayildi, ikinci kez sayilmadi
    assert sohbet.olaylar == ["baslat-selamsiz"]     # Claude'a gitmedi
    # normal cumle sonundaki sirayla: dusunuyor -> dinleme_bitti -> bitti
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "bitti"]
    assert [o[0] for o in iz.olaylar] == [
        "basladi", "konusma", "konusma_bitti", "stt", "kapandi"]
    assert iz.olaylar[3] == ("stt", AN_3 * 4000, "Televizyonu durdur.", None)
    ozet = iz.kapanis()[0]
    assert (ozet["sonuc"], ozet["yol"]) == ("beyne gitti", "ev")
    assert d._cihaz_tur is None and d._biriken == []
    cikti = capsys.readouterr().out
    assert _erken_satirlari(cikti) == [
        "erken deneme: +3.0 sn'de yakalandi (stt 0.70 sn, son sozcukten "
        "beri 0.70 sn): Televizyonu durdur."]
    assert cikti.index("erken deneme:") < cikti.index(
        "duydum: Televizyonu durdur.")
    assert _zaman_satirlari(cikti)[0].startswith("zaman: stt 0.70 sn | yol ev")


def test_erken_soz_suruyorsa_bitirmez_sonraki_anda_yeniden_dener(capsys):
    stt = ErkenStt(erken=[("Televizyonu durdurun.", 2.9),
                          ("Televizyonu durdurun lütfen.", 3.8)])
    kaynak = CihazKaynagi([KONUSMA] * (AN_45 + 1) + [SESSIZ] * 3)
    d, ev, _ = _erken_dinleyici(kaynak, stt)
    _adimla(d, AN_3 + 1)               # ilk deneme toplandi: hayir
    assert ev == [] and d._cihaz_tur == "dinliyor"
    _kostur(d)
    assert stt.erken_sesler == [AN_3 * 4000, AN_45 * 4000]
    assert ev == ["Televizyonu durdurun lütfen."] and stt.cagri == 0
    satirlar = _erken_satirlari(capsys.readouterr().out)
    assert satirlar[0].startswith(
        "erken deneme: +3.0 sn, olmadi (soz suruyor 0.10 sn")
    assert satirlar[0].endswith("): Televizyonu durdurun.")
    assert satirlar[1].startswith("erken deneme: +4.5 sn'de yakalandi")


def test_erken_ev_eslesmezse_uydurma_metin_sohbete_erken_gitmez(capsys):
    stt = ErkenStt(normal=["bugün hava nasıl"],
                   erken=[("Sarı ışığı açacağım.", 1.0)] * 3)
    kaynak = CihazKaynagi([KONUSMA] * UST + [SESSIZ] * 3)
    sorulan = []
    d, ev, sohbet = _erken_dinleyici(
        kaynak, stt, ev_eslesir=lambda m: sorulan.append(m) and False,
        ev_komut=lambda m: None)
    _kostur(d)
    assert stt.erken_sesler == [AN_3 * 4000, AN_45 * 4000, AN_6 * 4000]
    assert sorulan == ["Sarı ışığı açacağım."] * 3
    # tur ust sinirda, NORMAL STT ile bitti; uydurma metin hicbir yere gitmedi
    assert stt.cagri == 1
    assert sohbet.olaylar == ["baslat-selamsiz", ("cevapla", "bugün hava nasıl")]
    assert all("olmadi (eslesmedi" in s
               for s in _erken_satirlari(capsys.readouterr().out))


@pytest.mark.parametrize("sonuc, neden", [
    (("Nothing.", 1.0), "suzgec"),
    (("Televizyonu durdur.", None), "zaman yok"),
    (("  ", 1.0), "bos"),
    (RuntimeError("ag yok"), "hata: ag yok"),
])
def test_erken_hayir_durumlari_turu_bitirmez_eve_sormaz(capsys, sonuc, neden):
    stt = ErkenStt(erken=[sonuc])
    kaynak = CihazKaynagi([KONUSMA] * (AN_3 + 4))
    sorulan = []
    d, ev, _ = _erken_dinleyici(
        kaynak, stt, ev_eslesir=lambda m: sorulan.append(m) or True,
        dokum_suzgeci=lambda m: "uydurma" if m == "Nothing." else None)
    _adimla(d, AN_3 + 4)               # dinleyici dusmez, tur surer
    assert sorulan == [] and ev == []
    assert d._cihaz_tur == "dinliyor" and d._biriken
    satir, = _erken_satirlari(capsys.readouterr().out)
    assert satir.startswith("erken deneme: +3.0 sn, olmadi (%s" % neden)


def test_erken_stt_hata_verirse_sonraki_an_yine_dener():
    stt = ErkenStt(erken=[RuntimeError("ag yok"), ("Televizyonu durdur.", 3.6)])
    kaynak = CihazKaynagi([KONUSMA] * (AN_45 + 1))
    d, ev, _ = _erken_dinleyici(kaynak, stt)
    _adimla(d, AN_45 + 1)
    assert ev == ["Televizyonu durdur."]


def test_erken_ev_sorusu_hata_verirse_hayir():
    def patlar(metin):
        raise OSError("baglanti koptu")
    stt = ErkenStt(erken=[("Televizyonu durdur.", 1.0)])
    d, ev, _ = _erken_dinleyici(CihazKaynagi([KONUSMA] * (AN_3 + 2)), stt,
                                ev_eslesir=patlar)
    _adimla(d, AN_3 + 2)
    assert ev == [] and d._cihaz_tur == "dinliyor"


def test_erken_yaris_deneme_ucustayken_tur_dogal_biterse_sonuc_yok_sayilir(
        capsys):
    stt = ErkenStt(normal=["Televizyonu durdur."],
                   erken=[("Televizyonu durdur.", 2.0)])
    baslatici = ElleBaslatici()
    kaynak = CihazKaynagi([KONUSMA] * AN_3 + [SESSIZ] * 6)
    d, ev, _ = _erken_dinleyici(kaynak, stt, erken_baslat=baslatici)
    _adimla(d, AN_3)                   # deneme ucusta
    assert len(baslatici.isler) == 1
    _adimla(d, 3)                      # 3 sessiz parca: dogal cumle sonu
    assert stt.cagri == 1 and ev == ["Televizyonu durdur."]
    assert d._cihaz_tur is None        # tur kapandi
    baslatici.kostur()                 # gec gelen "evet"
    _kostur(d)
    assert ev == ["Televizyonu durdur."]          # komut IKI KEZ calismadi
    assert kaynak.olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "bitti"]
    # bayat sonuc: tek kisa satir, metin yok
    assert _erken_satirlari(capsys.readouterr().out) == [
        "erken deneme: +3.0 sn, bayat, yok sayildi (cumle bitmisti; "
        "yakalardi)"]


def test_erken_yaris_yeni_turda_eski_sonuc_uygulanmaz():
    stt = ErkenStt(normal=["Televizyonu durdur.", "ışığı aç"],
                   erken=[("Televizyonu durdur.", 2.0)])
    baslatici = ElleBaslatici()
    ilk = [KONUSMA] * AN_3 + [SESSIZ] * 3 + [SESSIZ]
    kaynak = CihazKaynagi(ilk + [KONUSMA] * 2 + [SESSIZ] * 4,
                          uyanmalar=(0, len(ilk)))
    d, ev, _ = _erken_dinleyici(kaynak, stt, erken_baslat=baslatici)
    _adimla(d, len(ilk) + 1)           # ilk tur kapandi, yeni turda soz basladi
    assert d._cihaz_tur == "dinliyor" and d._biriken
    baslatici.kostur()                 # eski turun "evet"i simdi geliyor
    _kostur(d)
    assert ev == ["Televizyonu durdur.", "ışığı aç"]


def test_erken_yaris_bos_dokumden_sonra_ayni_turda_yeni_cumleye_uygulanmaz():
    # Ilk cumle dogal bitti ama STT bos dondu: tur acik kalir, kullanici
    # yeniden konusur. Eski denemenin "evet"i YENI cumleyi bitiremez.
    stt = ErkenStt(normal=["", "ışığı aç"],
                   erken=[("Televizyonu durdur.", 2.0)])
    baslatici = ElleBaslatici()
    kaynak = CihazKaynagi([KONUSMA] * AN_3 + [SESSIZ] * 3
                          + [KONUSMA] * 2 + [SESSIZ] * 4)
    d, ev, _ = _erken_dinleyici(kaynak, stt, erken_baslat=baslatici)
    _adimla(d, AN_3 + 3 + 1)           # bos dokum; yeni cumle basladi
    assert d._cihaz_tur == "dinliyor" and d._biriken
    baslatici.kostur()
    _kostur(d)
    assert ev == ["ışığı aç"]


def test_erken_ucusta_deneme_varken_ikincisi_baslamaz_sessizlikte_de_baslamaz():
    stt = ErkenStt(erken=[("Televizyonu", 2.9), ("Televizyonu durdur.", 3.0)])
    baslatici = ElleBaslatici()
    kaynak = CihazKaynagi([KONUSMA] * AN_45 + [SESSIZ] + [KONUSMA] * 3)
    d, ev, _ = _erken_dinleyici(kaynak, stt, erken_baslat=baslatici)
    _adimla(d, AN_45)                  # +4,5 gecildi ama ilk deneme ucusta
    assert baslatici.toplam == 1
    baslatici.kostur()                 # "hayir" (soz suruyor)
    assert d.adim()                    # sessiz parca: sonuc toplandi ...
    assert d._sessiz_sayaci == 1
    assert baslatici.toplam == 1       # ... ama sessizlik sayilirken atilmaz
    assert d.adim()                    # konusma geri geldi: +4,5 denemesi
    assert baslatici.toplam == 2
    assert stt.erken_sesler == [AN_3 * 4000]
    baslatici.kostur()
    assert stt.erken_sesler[1] == (AN_45 + 2) * 4000
    assert ev == []


def test_erken_gunluk_sinir_doluysa_deneme_atilmaz_bildirim_cumle_sonunda():
    stt = ErkenStt(normal=["hic cagrilmamali"], erken=[("x", 0.1)] * 3)
    bildirimler = []
    kaynak = CihazKaynagi([KONUSMA] * UST + [SESSIZ] * 3)
    d, ev, _ = _erken_dinleyici(kaynak, stt, sayac=SahteSayac(asildi=True),
                                sinir_bildir=lambda: bildirimler.append(1))
    _adimla(d, UST - 1)
    assert stt.erken_sesler == [] and bildirimler == []   # soz ortasinda ses yok
    _kostur(d)
    assert stt.cagri == 0 and bildirimler == [1] and ev == []


def test_erken_ev_o_anda_eslesmezse_bugunku_gibi_sohbete_duser():
    """Nadir: deneme 'eslesir' dedi ama /komut eslesmedi (sunucu durumu
    degisti). Hazir metin _yonlendir'den gecer; bugunku sira gecerli."""
    stt = ErkenStt(erken=[("Televizyonu durdur.", 2.0)])
    d, ev, sohbet = _erken_dinleyici(CihazKaynagi([KONUSMA] * (AN_3 + 1)),
                                     stt, ev_komut=lambda m: None)
    _adimla(d, AN_3 + 1)
    assert sohbet.olaylar[-1] == ("cevapla", "Televizyonu durdur.")
    assert stt.cagri == 0


def test_erken_gercek_is_parcacigi_ana_donguyu_bekletmez_baglami_tasir():
    """Varsayilan baslatici (threading.Thread): STT takiliyken adim()
    beklemez; sonuc gelince toplanir. Duzey baglami is parcacigina gecer."""
    import threading
    from ses import ev_koprusu
    birak, bitti = threading.Event(), threading.Event()
    gorulen = {}

    class TakilanStt(ErkenStt):
        def cozumle_ayrintili(self, ses, ornek_hizi, zaman_asimi=None):
            gorulen["is_parcacigi"] = threading.current_thread()
            assert birak.wait(5)
            return ("Televizyonu durdur.", 1.0)

    def eslesir(metin):
        gorulen["duzey"] = ev_koprusu.DUZEY.get()
        bitti.set()
        return True
    kaynak = CihazKaynagi([KONUSMA] * (AN_3 + 10))
    d, ev, _ = _erken_dinleyici(kaynak, TakilanStt(), ev_eslesir=eslesir,
                                erken_baslat=None)
    with ev_koprusu.duzeyle("ev_halki"):
        _adimla(d, AN_3 + 3)           # deneme takili; dongu ilerliyor
        assert ev == [] and d._cihaz_tur == "dinliyor"
        birak.set()
        assert bitti.wait(5)
        gorulen["is_parcacigi"].join(5)
        assert d.adim()
    assert ev == ["Televizyonu durdur."]
    assert gorulen["is_parcacigi"] is not threading.current_thread()
    assert gorulen["is_parcacigi"].daemon
    assert gorulen["duzey"] == "ev_halki"


def test_main_erken_denemeyi_yalniz_anahtarla_ve_ev_katmaniyla_baglar(
        monkeypatch, tmp_path, capsys, sigterm_geri_koy):
    from ses import ev_koprusu, stt as stt_modulu
    gorulen = {}

    def dongu(d):
        gorulen["acik"] = d._erken_deneme
        gorulen["eslesir"] = d._ev_eslesir
        raise KeyboardInterrupt

    class CihazliKaynak(SahteKaynak):
        cihaz_uyandirma = True

    def kostur(ortam, stt_nesnesi):
        _kisma_main_ortami(monkeypatch, tmp_path, dongu)
        monkeypatch.setattr(dinleyici, "_mikrofon_ac",
                            lambda sessiz=False: CihazliKaynak([]))
        monkeypatch.setattr(stt_modulu, "stt_kur", lambda *a, **k: stt_nesnesi)
        monkeypatch.delenv("SES_ERKEN_DENEME", raising=False)
        for ad, deger in ortam.items():
            monkeypatch.setenv(ad, deger)
        assert dinleyici.main() == 0
        return [s for s in capsys.readouterr().out.splitlines()
                if s.startswith("erken deneme:")]

    assert kostur({}, ErkenStt()) == [
        "erken deneme: kapali (acmak icin SES_ERKEN_DENEME=1)"]
    assert gorulen["acik"] is False and gorulen["eslesir"] is None
    assert kostur({"SES_ERKEN_DENEME": "1"}, ErkenStt()) == [
        "erken deneme: ACIK (anlar 3.0/4.5/6.0 sn, bosluk 0.6 sn)"]
    assert gorulen["acik"] is True
    assert isinstance(gorulen["eslesir"], ev_koprusu.EvEslesir)
    satir, = kostur({"SES_ERKEN_DENEME": "1"}, SahteStt(""))
    assert satir.startswith("erken deneme: kapali (") and "STT" in satir
    assert gorulen["acik"] is False


# --- erken deneme + GERCEK ElevenLabsStt (imza uyumu) -----------------------
# _erken_is her hatayi "hayir" sayar: dinleyici ile ElevenLabsStt arasinda bir
# imza uyusmazligi sahte STT'yle gorulmez, ozellik canlida sessizce kapanirdi.
# Burada gercek sinif, kaydeden bir gondericiyle (ag yok).

def _kaydeden_motor(yanit, cagrilar):
    from ses import stt as stt_

    def gonderici(url, headers, files, data, **kw):
        cagrilar.append(kw)
        return yanit
    return stt_.ElevenLabsStt("a", gonderici=gonderici)


def _sozcuklu(metin, bitis):
    return {"text": metin, "words": [
        {"text": metin, "start": 0.3, "end": bitis, "type": "word"}]}


def test_erken_gercek_stt_kisa_zaman_asimiyla_yakalar():
    cagrilar = []
    motor = _kaydeden_motor(_sozcuklu("Televizyonu durdur.", 1.6), cagrilar)
    kaynak = CihazKaynagi([KONUSMA] * (AN_3 + 1) + [SESSIZ] * 4)
    d, ev, _ = _erken_dinleyici(kaynak, motor)
    _kostur(d)
    assert ev == ["Televizyonu durdur."]
    assert cagrilar == [{"zaman_asimi": dinleyici.ERKEN_STT_ZAMANASIMI_SN}]
    assert dinleyici.ERKEN_STT_ZAMANASIMI_SN == 5.0


def test_erken_gercek_stt_cumle_sonu_dokumu_eski_zaman_asimiyla(capsys):
    # Uc deneme kisa zaman asimiyla, eslesmez; cumle sonu dokumu gondericiye
    # zaman_asimi GECIRMEZ (varsayilan gonderici: 30 sn, stt.ZAMANASIMI_SN).
    cagrilar = []
    motor = _kaydeden_motor(_sozcuklu("Bugün hava çok güzel.", 1.6),
                            cagrilar)
    kaynak = CihazKaynagi([KONUSMA] * UST + [SESSIZ] * 3)
    d, ev, _ = _erken_dinleyici(kaynak, motor, ev_eslesir=lambda m: False)
    _kostur(d)
    assert cagrilar == [{"zaman_asimi": 5.0}] * 3 + [{}]
    satirlar = _erken_satirlari(capsys.readouterr().out)
    assert len(satirlar) == 3 and all("eslesmedi" in s for s in satirlar)
