"""Dinleyici.telefon_turu: telefondan gelen soz dugumdeki cumleyle AYNI
yoldan islenir (ses komutu -> ev -> Claude, ayni oturum), ama cevap
telefona gider: ses dugumunden HICBIR sey calmaz.

Her sey sahte: STT, TTS, Claude (SahteBeyin), ev."""
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import dinleyici, ses_komut, telefon
from sohbet import sesler, yurutucu

SESSIZ = np.zeros(4000, dtype=np.float32)
SES = np.full(16000, 0.1, dtype=np.float32)


class SahteKaynak:
    def __init__(self, n=50):
        self.n = n

    def oku(self):
        if self.n <= 0:
            return None
        self.n -= 1
        return SESSIZ


class SahteStt:
    def __init__(self, metin):
        self.metin = metin
        self.cagri = 0

    def cozumle(self, ses, ornek_hizi):
        self.cagri += 1
        return self.metin


class KayitTts:
    """Ses dugumunun TTS'i: telefon turunda HIC cagrilmamali."""

    def __init__(self):
        self.soylenenler = []

    def soyle(self, metin):
        self.soylenenler.append(metin)


class KayitCalici:
    """Dugumun sohbet calicisi: telefon turunda HIC cagrilmamali."""

    def __init__(self):
        self.soylenenler = []
        self.kuyruk = []

    def tur_baslat(self):
        self.soylenenler = []

    def soyle(self, cumle):
        self.kuyruk.append(cumle)
        self.soylenenler.append(cumle)

    def kes(self):
        pass

    def mesgul(self):
        return False

    def bekle(self):
        pass


class SahteBeyin:
    def __init__(self, cumleler=("İyiyim.", "Sen nasılsın?"), kapat=False,
                 patla=False, yoksay=False, engel=None):
        self.cumleler = list(cumleler)
        self.kapat, self.patla, self.yoksay = kapat, patla, yoksay
        self.engel = engel
        self.gelenler = []
        self.ozet = 0

    def konus(self, mesajlar, cumle_ver, iptal=None):
        self.gelenler.append(list(mesajlar))
        if self.patla:
            raise RuntimeError("internet yok")
        if self.yoksay:
            return {"metin": "", "kapat": False, "iptal": False, "ara": [],
                    "yoksay": True}
        for c in self.cumleler:
            cumle_ver(c)
        if self.engel is not None:
            self.engel.wait(5)
        return {"metin": " ".join(self.cumleler), "kapat": self.kapat,
                "iptal": False, "ara": []}

    def ozetle(self, mesajlar):
        self.ozet += 1


class SahteSayac:
    def __init__(self, asildi=False):
        self.sayi = 0
        self.asildi = asildi

    def artir(self):
        self.sayi += 1

    def asildi_mi(self):
        return self.asildi


def seslendir(metin):
    return ("MP3:" + metin).encode("utf-8")


class Kurulum:
    def __init__(self, metin="nasılsın", beyin=None, ev=None, sayac=None,
                 telefon_sesi=seslendir, ses_komut_=None, sohbetli=True,
                 dokum_suzgeci=None, kuyruk=None):
        self.stt = SahteStt(metin)
        self.tts = KayitTts()
        self.calici = KayitCalici()
        self.hazir = []
        self.beyin = beyin or SahteBeyin()
        self.sohbet = None
        if sohbetli:
            self.sohbet = yurutucu.SohbetYurutucu(
                self.beyin, self.calici, arsivle=lambda k: None,
                selam_ver=lambda: self.hazir.append("selam"),
                hata_ver=lambda: self.hazir.append("yorgun"))
        self.ev = ev
        self.d = dinleyici.Dinleyici(
            SahteKaynak(), self.stt,
            tts=self.tts, sohbet=self.sohbet, sayac=sayac,
            sinir_bildir=lambda: self.hazir.append("sinir"),
            ev_komut=ev, ses_komut=ses_komut_,
            dokum_suzgeci=dokum_suzgeci, telefon=kuyruk,
            telefon_sesi=telefon_sesi)

    def dugum_sessiz(self):
        assert self.tts.soylenenler == []
        assert self.calici.kuyruk == []
        assert self.hazir == []


def test_sohbet_cumlesi_claudea_gider_cevap_telefona():
    k = Kurulum("nasılsın", ev=lambda m: None)
    s = k.d.telefon_turu(SES)
    assert s == {"durum": "tamam", "duyulan": "nasılsın",
                 "cevap": "İyiyim. Sen nasılsın?",
                 "mp3": seslendir("İyiyim. Sen nasılsın?"), "devam": True,
                 "yol": "sohbet"}
    k.dugum_sessiz()
    # ayni oturum: dugumun sohbetiyle ortak, gecmise yazildi
    assert k.d.durum == "SOHBET"
    assert [m["content"] for m in k.sohbet.oturum.mesajlar()] == [
        "nasılsın", "İyiyim. Sen nasılsın?"]


def test_ikinci_telefon_turu_ayni_oturumu_surdurur():
    k = Kurulum("nasılsın", ev=lambda m: None)
    k.d.telefon_turu(SES)
    k.stt.metin = "iyiyim"
    k.d.telefon_turu(SES)
    assert [m["content"] for m in k.beyin.gelenler[1]] == [
        "nasılsın", "İyiyim. Sen nasılsın?", "iyiyim"]


def test_ev_komutu_claudea_gitmez():
    k = Kurulum("salonun ışığını aç", ev=lambda m: "Salon ışığı açıldı.")
    s = k.d.telefon_turu(SES)
    assert (s["yol"], s["cevap"], s["mp3"]) == (
        "ev", "Salon ışığı açıldı.", seslendir("Salon ışığı açıldı."))
    assert k.beyin.gelenler == []
    k.dugum_sessiz()


def test_ses_degisimi_yeni_sesle_uretilemezse_geri_alinir():
    geri = []

    def ses_komutu(metin):
        return ses_komut.Sonuc("Tamam, artık böyle konuşuyorum.",
                               lambda: geri.append(1), "Eskisiyle devam.")

    def secici_tts(metin):
        if metin.startswith("Tamam"):
            raise RuntimeError("yeni ses kullanilamiyor")
        return seslendir(metin)

    k = Kurulum("sesini değiştir", ses_komut_=ses_komutu,
                telefon_sesi=secici_tts)
    s = k.d.telefon_turu(SES)
    assert geri == [1]
    assert (s["yol"], s["cevap"], s["mp3"]) == (
        "ses", "Eskisiyle devam.", seslendir("Eskisiyle devam."))
    k.dugum_sessiz()


def test_tts_hic_yoksa_yalniz_yazi():
    k = Kurulum("nasılsın", ev=lambda m: None, telefon_sesi=None)
    s = k.d.telefon_turu(SES)
    assert (s["cevap"], s["mp3"]) == ("İyiyim. Sen nasılsın?", None)


def test_tts_patlarsa_yazi_doner_ses_yok():
    def patla(metin):
        raise RuntimeError("kota")
    k = Kurulum("salonu aç", ev=lambda m: "Salon açıldı.", telefon_sesi=patla)
    s = k.d.telefon_turu(SES)
    assert (s["durum"], s["cevap"], s["mp3"]) == ("tamam", "Salon açıldı.",
                                                  None)
    k2 = Kurulum("nasılsın", ev=lambda m: None, telefon_sesi=patla)
    s2 = k2.d.telefon_turu(SES)
    assert (s2["cevap"], s2["mp3"]) == ("İyiyim. Sen nasılsın?", None)


@pytest.mark.parametrize("metin", ["", "   "])
def test_bos_soz_claudea_gitmez(metin):
    k = Kurulum(metin)
    s = k.d.telefon_turu(SES)
    assert (s["durum"], s["cevap"]) == ("bos", telefon.DUYAMADIM)
    assert k.beyin.gelenler == []
    k.dugum_sessiz()


def test_dokum_suzgeci_telefonda_da_gecerli():
    k = Kurulum("Altyazı M.K.", dokum_suzgeci=lambda m: "uydurma")
    s = k.d.telefon_turu(SES)
    assert s["durum"] == "bos" and k.beyin.gelenler == []


def test_gunluk_sinir_dolduysa_stt_yok_dugum_sessiz():
    sayac = SahteSayac(asildi=True)
    k = Kurulum("nasılsın", sayac=sayac)
    s = k.d.telefon_turu(SES)
    assert (s["durum"], s["cevap"]) == ("sinir", sesler.CUMLELER["sinir"])
    assert s["mp3"] is None         # sinir dolunca TTS'e de para yok
    assert k.stt.cagri == 0 and sayac.sayi == 0
    k.dugum_sessiz()


def test_sayac_stt_ve_claude_sayar():
    sayac = SahteSayac()
    k = Kurulum("nasılsın", ev=lambda m: None, sayac=sayac)
    k.d.telefon_turu(SES)
    assert sayac.sayi == 2


def test_beyin_patlarsa_ozur_telefona_yorgun_sesi_dugumde_calmaz():
    k = Kurulum("nasılsın", beyin=SahteBeyin(patla=True))
    s = k.d.telefon_turu(SES)
    assert (s["durum"], s["cevap"]) == ("hata", sesler.CUMLELER["yorgun"])
    assert s["mp3"] == seslendir(sesler.CUMLELER["yorgun"])
    k.dugum_sessiz()


def test_bana_degil_derse_anlasilmadi():
    k = Kurulum("dizideki replik", beyin=SahteBeyin(yoksay=True))
    s = k.d.telefon_turu(SES)
    assert s["cevap"] == telefon.ANLASILMADI
    assert k.sohbet.yok_sayildi() is False   # bayrak dugume sarkmadi


def test_sohbetsiz_dinleyicide_eslesmeyen_anlasilmadi():
    k = Kurulum("nasılsın", sohbetli=False, ev=lambda m: None)
    s = k.d.telefon_turu(SES)
    assert (s["yol"], s["cevap"]) == (None, telefon.ANLASILMADI)


def test_dugumde_tur_suruyorsa_mesgul_stt_yok():
    k = Kurulum("nasılsın")
    k.d._cihaz_tur = "dinliyor"
    assert k.d.telefon_mesgul_mu() is True
    assert k.d.telefon_turu(SES) == {"mesgul": True}
    assert k.stt.cagri == 0


def test_claude_konusurken_mesgul():
    engel = threading.Event()
    k = Kurulum("nasılsın", ev=lambda m: None,
                beyin=SahteBeyin(engel=engel))
    k.d.durum = "SOHBET"
    k.sohbet.baslat(selam=False)
    k.sohbet.cevapla("dugumden gelen")
    try:
        assert k.d.telefon_mesgul_mu() is True
    finally:
        engel.set()
        k.sohbet.bekle(5)
    assert k.d.telefon_mesgul_mu() is False


def test_veda_edilince_oturum_dongude_kapanir_hafiza_ozetlenir():
    k = Kurulum("görüşürüz", ev=lambda m: None,
                beyin=SahteBeyin(cumleler=("Görüşürüz.",), kapat=True))
    s = k.d.telefon_turu(SES)
    assert s["devam"] is False
    k.d.adim()
    assert k.d.durum == "BEKLEME" and k.beyin.ozet == 1


# --- kuyruk uzerinden: is ana dongude (adim) islenir ---

def _gonder_arkada(kuyruk, ses):
    sonuc = []
    t = threading.Thread(target=lambda: sonuc.append(kuyruk.gonder(ses)),
                         daemon=True)
    t.start()
    for _ in range(200):
        if kuyruk._is is not None:
            break
        time.sleep(0.005)
    return t, sonuc


def test_is_ana_dongude_islenir_yanit_json_bicimli():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    k = Kurulum("salonu aç", ev=lambda m: "Salon açıldı.", kuyruk=kuyruk)
    t, sonuc = _gonder_arkada(kuyruk, SES)
    k.d.adim()
    t.join(5)
    kod, govde = sonuc[0]
    assert kod == 200
    assert govde["cevap"] == "Salon açıldı." and govde["yol"] == "ev"
    assert isinstance(govde["ses"], str)    # base64
    k.dugum_sessiz()


def test_turda_beklenmeyen_hata_isi_yine_bitirir():
    def patlayan_ev(metin):
        raise RuntimeError("beklenmedik")
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    k = Kurulum("salonu aç", ev=patlayan_ev, kuyruk=kuyruk)
    t, sonuc = _gonder_arkada(kuyruk, SES)
    k.d.adim()
    t.join(5)
    kod, govde = sonuc[0]
    assert (kod, govde["durum"], govde["cevap"]) == (200, "hata",
                                                     telefon.SORUN)
    assert kuyruk._is is None


def test_dugum_mesgulken_alinan_is_409():
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    k = Kurulum("nasılsın", kuyruk=kuyruk)
    t, sonuc = _gonder_arkada(kuyruk, SES)
    k.d._cihaz_tur = "cevap"
    k.d._telefon_bak()
    t.join(5)
    assert sonuc[0][0] == 409 and k.stt.cagri == 0


# --- main() kurulumu ---

def _secim(tmp_path):
    from ses import ses_secimi
    return ses_secimi.SesSecimi(durum_dosyasi=tmp_path / "secim.json",
                                ortam={})


def test_telefon_kurulumu_port_kapaliysa_hic_kurulmaz(tmp_path):
    assert dinleyici._telefon_kur(_secim(tmp_path), (), {"SES_KONUS_PORT": "0"}) == (
        None, None, None, None)


def test_telefon_kurulumu_anahtarli(tmp_path):
    kuyruk, sesi, ses_k, port = dinleyici._telefon_kur(
        _secim(tmp_path), ("Iris",), {"ELEVENLABS_API_KEY": "x"})
    assert isinstance(kuyruk, telefon.TelefonKuyrugu) and port == 8759
    assert callable(sesi)
    # ses duzeyi dugumun hoparlorune dokunmaz, telefona yonlendirir
    assert ses_k("sesini kıs").cevap == telefon.SES_DUZEYI


def test_telefon_kurulumu_anahtarsiz_yalniz_yazi(tmp_path):
    kuyruk, sesi, ses_k, port = dinleyici._telefon_kur(
        _secim(tmp_path), (), {"SES_KONUS_PORT": "9100"})
    assert port == 9100 and sesi is None
    assert ses_k("sesini değiştir").cevap == ses_komut.SesKomut.BASKA_YOK


# --- ev halki: ev sunucusuna giden her istek indirilmis duzeyle ---

def test_ev_halki_turunda_ev_ve_claude_araclari_kisitli():
    from ses import ev_koprusu
    gorulen = {}

    def ev(metin):
        gorulen["ev"] = ev_koprusu.DUZEY.get()
        return None

    class Bakan(SahteBeyin):
        def konus(self, mesajlar, cumle_ver, iptal=None):
            gorulen["claude"] = ev_koprusu.DUZEY.get()
            return super().konus(mesajlar, cumle_ver, iptal)

    k = Kurulum("kamerayı aç", ev=ev, beyin=Bakan())
    k.d.telefon_turu(SES, duzey="ev_halki")
    assert gorulen == {"ev": "ev_halki", "claude": "ev_halki"}
    assert ev_koprusu.DUZEY.get() is None       # tur bitti, kisit kalkti


@pytest.mark.parametrize("duzey", [None, "", "yonetici"])
def test_bu_makine_turu_kisitsiz(duzey):
    from ses import ev_koprusu
    gorulen = []
    k = Kurulum("salonu aç",
                ev=lambda m: gorulen.append(ev_koprusu.DUZEY.get()) or "Tamam.")
    k.d.telefon_turu(SES, duzey=duzey)
    assert gorulen == [None]


def test_kuyruktan_gelen_isin_duzeyi_tura_gecer():
    from ses import ev_koprusu
    gorulen = []
    kuyruk = telefon.TelefonKuyrugu(bekleme_sn=5)
    k = Kurulum("salonu aç", kuyruk=kuyruk,
                ev=lambda m: gorulen.append(ev_koprusu.DUZEY.get()) or "Tamam.")
    sonuc = []
    t = threading.Thread(target=lambda: sonuc.append(
        kuyruk.gonder(SES, duzey="ev_halki")), daemon=True)
    t.start()
    for _ in range(200):
        if kuyruk._is is not None:
            break
        time.sleep(0.005)
    k.d.adim()
    t.join(5)
    assert gorulen == ["ev_halki"] and sonuc[0][0] == 200


# --- degisen: turda degisen cihazlar yanita girer ---

def _sunucu_dedi(*kayitlar):
    """Gercek EvKomut / EvArac'in yaptigi gibi: sunucunun yanitindaki
    `degisen` o anki toplayiciya yazilir."""
    from ses import ev_koprusu
    ev_koprusu._degisen_ekle({"degisen": list(kayitlar)})


LAMBA = {"kimlik": "salon", "ad": "Salon ışığı", "tur": "isik", "ozet": "%80"}
KLIMA = {"kimlik": "klima", "ad": "Klima", "tur": "klima", "ozet": "22°"}


def test_ev_komutunun_degisenleri_telefon_yanitinda():
    k = Kurulum("salonu yüzde seksen yap",
                ev=lambda m: _sunucu_dedi(LAMBA) or "Tamam.")
    s = k.d.telefon_turu(SES)
    assert s["yol"] == "ev" and s["degisen"] == [LAMBA]
    assert telefon.yanit_govdesi(s)["degisen"] == [LAMBA]


def test_claude_aracinin_degisenleri_telefon_yanitinda():
    class Aracli(SahteBeyin):
        def konus(self, mesajlar, cumle_ver, iptal=None):
            _sunucu_dedi(KLIMA)       # ev_kontrol araci (Claude is parcacigi)
            _sunucu_dedi(LAMBA)
            return super().konus(mesajlar, cumle_ver, iptal)

    k = Kurulum("serinlet ve ışığı aç", ev=lambda m: None, beyin=Aracli())
    s = k.d.telefon_turu(SES)
    assert s["yol"] == "sohbet" and s["degisen"] == [KLIMA, LAMBA]


def test_hicbir_sey_degismediyse_alan_yok():
    k = Kurulum("nasılsın", ev=lambda m: None)
    assert "degisen" not in k.d.telefon_turu(SES)


def test_toplayici_yalniz_telefon_turunda_dugum_yolu_toplamaz():
    """Ses dugumu cumlesi (ayni _yonlendir) toplayicisiz gecer: ev
    sunucusuna isaret gitmez, onceki telefon turu sizmaz."""
    from ses import ev_koprusu
    gorulen = []

    def ev(metin):
        gorulen.append(ev_koprusu.DEGISEN.get())
        _sunucu_dedi(LAMBA)
        return "Tamam."

    k = Kurulum("salonu aç", ev=ev)
    k.d.telefon_turu(SES)
    k.d._yonlendir("salonu aç", soyle=lambda c: None)
    assert gorulen[0] == [LAMBA] and gorulen[1] is None
    assert ev_koprusu.DEGISEN.get() is None


# --- "tamam" -> "Okey" ve "zaman:" satiri telefon turunda da -----------------

def test_ev_cevabindaki_tamam_telefonda_okey_yazi_ve_ses_ayni():
    """Soylenen ve uygulamada gorunen metin AYRISMAZ: ikisi de "Okey"."""
    k = Kurulum("ışıkları kapat",
                ev=lambda m: "tamam — ama Lamba cevap vermedi")
    s = k.d.telefon_turu(SES)
    assert (s["yol"], s["cevap"], s["mp3"]) == (
        "ev", "Okey, ama Lamba cevap vermedi",
        seslendir("Okey, ama Lamba cevap vermedi"))
    k.dugum_sessiz()


class SahteSaat:
    def __init__(self):
        self.an = 50.0

    def __call__(self):
        return self.an

    def ilerlet(self, sn):
        self.an += sn


def _zamanli_kurulum(saat, metin, stt_sn=0.5, ses_sn=0.88, **kw):
    def sureli_seslendir(cumle):
        saat.ilerlet(ses_sn)
        return seslendir(cumle)
    k = Kurulum(metin, telefon_sesi=sureli_seslendir, **kw)
    stt = k.stt

    class SureliStt:
        cagri = 0

        def cozumle(self, ses, ornek_hizi):
            saat.ilerlet(stt_sn)
            return stt.cozumle(ses, ornek_hizi)
    k.d._stt = SureliStt()
    k.d._saat = saat
    return k


def _zaman_satirlari(cikti):
    return [s for s in cikti.splitlines() if s.startswith("zaman:")]


def test_telefon_ev_turunda_zaman_satiri(capsys):
    saat = SahteSaat()

    def ev(metin):
        saat.ilerlet(0.41)
        return "tamam"
    k = _zamanli_kurulum(saat, "salonu kapat", ev=ev)
    assert k.d.telefon_turu(SES)["cevap"] == "Okey"
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.50 sn | yol ev | ev 0.41 sn | soz 0.88 sn | telefon"]


def test_telefon_sohbet_turunda_claude_ve_soz_ayri(capsys):
    # Telefonda Claude senkron beklenir: suresi ayri alan ("claude"); sonra
    # cevap seslendirilir ("soz").
    saat = SahteSaat()

    class SureliBeyin(SahteBeyin):
        def konus(self, mesajlar, cumle_ver, iptal=None):
            saat.ilerlet(2.1)
            return super().konus(mesajlar, cumle_ver, iptal)

    def ev(metin):
        saat.ilerlet(0.03)
        return None
    k = _zamanli_kurulum(saat, "nasılsın", ses_sn=0.9, ev=ev,
                         beyin=SureliBeyin())
    assert k.d.telefon_turu(SES)["yol"] == "sohbet"
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.50 sn | yol sohbet | ev-yok 0.03 sn | claude 2.10 sn"
        " | soz 0.90 sn | telefon"]


def test_telefon_bos_sozde_zaman_satiri_sinirda_yok(capsys):
    saat = SahteSaat()
    k = _zamanli_kurulum(saat, "")
    k.d.telefon_turu(SES)
    assert _zaman_satirlari(capsys.readouterr().out) == [
        "zaman: stt 0.50 sn | yol - | telefon"]
    k2 = _zamanli_kurulum(saat, "nasılsın", sayac=SahteSayac(asildi=True))
    k2.d.telefon_turu(SES)
    assert _zaman_satirlari(capsys.readouterr().out) == []   # STT yok
