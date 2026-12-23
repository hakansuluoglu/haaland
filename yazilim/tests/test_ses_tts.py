import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import tts


def test_say_tts_dogru_komutu_kurar(monkeypatch):
    monkeypatch.setattr(tts.sys, "platform", "darwin")
    cagrilar = []
    motor = tts.SayTts(calistirici=lambda komut: cagrilar.append(komut))
    motor.soyle("Işığı açıyorum!")
    assert cagrilar == [["say", "-v", "Yelda", "Işığı açıyorum!"]]


def test_elevenlabs_tts_istek_kurar_ve_calar():
    yakalanan, calinan = {}, []

    def sahte_gonderici(url, headers, json):
        yakalanan.update(url=url, headers=headers, json=json)
        return b"MP3VERISI"

    motor = tts.ElevenLabsTts(
        "test-anahtar", gonderici=sahte_gonderici,
        calici=lambda veri: calinan.append(veri),
    )
    motor.soyle("Geliyorum!")

    assert "/v1/text-to-speech/" in yakalanan["url"]
    assert yakalanan["headers"]["xi-api-key"] == "test-anahtar"
    assert yakalanan["json"]["text"] == "Geliyorum!"
    assert yakalanan["json"]["model_id"] == tts.ONAY_MODEL_ID
    assert calinan == [b"MP3VERISI"]


def test_tts_kur_varsayilan_yerel(monkeypatch):
    monkeypatch.delenv("SES_TTS", raising=False)
    assert isinstance(tts.tts_kur(), tts.SayTts)


def test_tts_kur_bulut_anahtarsiz_hata(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        tts.tts_kur("bulut")


def test_tts_kur_gecersiz_secim_hata():
    with pytest.raises(ValueError):
        tts.tts_kur("gecersiz")


def test_afplay_calici_basarili_yolda_dosyayi_calar_ve_siler(monkeypatch):
    monkeypatch.setattr(tts.sys, "platform", "darwin")
    yakalanan_komutlar = []
    yakalanan_yollar = []

    def sahte_calistirici(komut):
        yakalanan_komutlar.append(komut)
        yakalanan_yollar.append(komut[-1])
        with open(komut[-1], "rb") as f:
            assert f.read() == b"MP3VERISI"

    tts._afplay_calici(b"MP3VERISI", calistirici=sahte_calistirici)

    assert len(yakalanan_komutlar) == 1
    assert yakalanan_komutlar[0] == ["afplay", yakalanan_yollar[0]]
    assert not os.path.exists(yakalanan_yollar[0])


def test_afplay_calici_linuxta_afplay_degil_mpg123_calistirir(monkeypatch):
    # Tasinabilirlik (Linux): `afplay` yalniz macOS'ta var. Onay cumlelerinin
    # calicisi da kesilebilir calicinin kullandigi komutu (_calma_komutu)
    # kullanmali; yoksa Linux'ta her onay FileNotFoundError ile duser.
    monkeypatch.setattr(tts.sys, "platform", "linux")
    komutlar = []

    tts._afplay_calici(b"MP3VERISI", calistirici=komutlar.append)

    assert len(komutlar) == 1
    assert komutlar[0][:2] == ["mpg123", "-q"]
    assert komutlar[0][-1].endswith(".mp3") and len(komutlar[0]) == 3
    assert "afplay" not in komutlar[0]


def test_afplay_calici_calistirici_patlarsa_dosya_kalmaz():
    yakalanan_yollar = []

    def patlayan_calistirici(komut):
        yakalanan_yollar.append(komut[-1])
        raise RuntimeError("afplay patladi")

    with pytest.raises(RuntimeError):
        tts._afplay_calici(b"MP3VERISI", calistirici=patlayan_calistirici)

    assert not os.path.exists(yakalanan_yollar[0])


def test_onbellekli_tts_ilk_cagri_uretir_kaydeder_calar(tmp_path):
    uretimler, calinan = [], []

    def sahte_uretici(metin):
        uretimler.append(metin)
        return b"MP3VERISI"

    motor = tts.OnbellekliTts(
        sahte_uretici, tmp_path, calici=lambda veri: calinan.append(veri))
    motor.soyle("Hop!")

    assert uretimler == ["Hop!"]
    assert calinan == [b"MP3VERISI"]
    kayitlar = list(tmp_path.glob("*.mp3"))
    assert len(kayitlar) == 1
    assert kayitlar[0].read_bytes() == b"MP3VERISI"


def test_onbellekli_tts_ikinci_cagri_buluta_gitmez(tmp_path):
    uretimler, calinan = [], []

    def sahte_uretici(metin):
        uretimler.append(metin)
        return b"MP3VERISI"

    motor = tts.OnbellekliTts(
        sahte_uretici, tmp_path, calici=lambda veri: calinan.append(veri))
    motor.soyle("Hop!")
    motor.soyle("Hop!")

    assert uretimler == ["Hop!"]  # bulut yalnizca bir kez
    assert calinan == [b"MP3VERISI", b"MP3VERISI"]


def test_onbellekli_tts_farkli_metinler_ayri_dosyalar(tmp_path):
    motor = tts.OnbellekliTts(
        lambda m: m.encode(), tmp_path, calici=lambda veri: None)
    motor.soyle("Hop!")
    motor.soyle("Yola çıktım!")
    assert len(list(tmp_path.glob("*.mp3"))) == 2


def test_tts_kur_bulut_onbellekli_doner(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-anahtar")
    assert isinstance(tts.tts_kur("bulut"), tts.OnbellekliTts)


# --- Sohbet katmani: cumle ayirici ------------------------------------------

def test_cumle_ayirici_akan_metinden_cumleleri_cikarir():
    a = tts.CumleAyirici()
    assert a.besle("Merhaba! Bugün hava") == ["Merhaba!"]
    # ilk parcadan kalan "Bugün hava" tamponda bekler, cumle tamamlaninca cikar
    assert a.besle(" çok güzel. Parka") == ["Bugün hava çok güzel."]
    assert a.bitir() == ["Parka"]


def test_cumle_ayirici_ondalik_sayiyi_bolmez():
    a = tts.CumleAyirici()
    assert a.besle("Pi yaklaşık 3.14 eder. Evet") == ["Pi yaklaşık 3.14 eder."]


def test_cumle_ayirici_bos_kalintida_bos_liste():
    a = tts.CumleAyirici()
    a.besle("Tamam. ")
    assert a.bitir() == []


# --- Sohbet katmani: kesilebilir calici -------------------------------------

import threading


class SahteSurec:
    """Popen benzeri: wait() istenirse bir olaya kadar bloklar."""

    def __init__(self, engel=None):
        self._engel = engel
        self.sonlandirildi = False

    def wait(self):
        if self._engel is not None:
            self._engel.wait(timeout=5)

    def poll(self):
        return None if (self._engel is not None and not self._engel.is_set()) else 0

    def terminate(self):
        self.sonlandirildi = True
        if self._engel is not None:
            self._engel.set()


def test_calici_cumleleri_sirayla_uretir_ve_soylenenlere_yazar():
    uretilenler = []

    def uret(cumle):
        uretilenler.append(cumle)
        return b"mp3"

    c = tts.KesilebilirCalici(uret, baslatici=lambda mp3: SahteSurec())
    c.tur_baslat()
    c.soyle("Birinci cümle.")
    c.soyle("İkinci cümle.")
    c.bekle()
    assert uretilenler == ["Birinci cümle.", "İkinci cümle."]
    assert c.soylenenler == ["Birinci cümle.", "İkinci cümle."]
    assert c.mesgul() is False


def test_kes_calan_sesi_durdurur_kuyrugu_iptal_eder():
    engel = threading.Event()
    surecler = []

    def baslat(mp3):
        s = SahteSurec(engel)
        surecler.append(s)
        return s

    c = tts.KesilebilirCalici(lambda cumle: b"mp3", baslatici=baslat)
    c.tur_baslat()
    c.soyle("Uzun bir cümle.")
    c.soyle("Bu hiç çalınmayacak.")
    # ilk cumle "calarken" (engel setlenmemis) kes
    for _ in range(100):
        if surecler:
            break
        threading.Event().wait(0.01)
    c.kes()
    c.bekle()
    assert surecler[0].sonlandirildi is True
    assert c.soylenenler == []          # yarim cumle "soylendi" sayilmaz
    assert len(surecler) == 1           # ikinci cumle hic baslamadi


def test_tur_baslat_soylenenleri_sifirlar():
    c = tts.KesilebilirCalici(lambda cumle: b"mp3", baslatici=lambda mp3: SahteSurec())
    c.tur_baslat()
    c.soyle("İlk tur.")
    c.bekle()
    assert c.soylenenler == ["İlk tur."]
    c.tur_baslat()
    assert c.soylenenler == []


def test_uretici_hatasi_caliciyi_oldurmez(capsys):
    def patlayan_uret(cumle):
        if "patla" in cumle:
            raise RuntimeError("ag yok")
        return b"mp3"

    c = tts.KesilebilirCalici(patlayan_uret, baslatici=lambda mp3: SahteSurec())
    c.tur_baslat()
    c.soyle("patla")
    c.soyle("Sağlam cümle.")
    c.bekle()
    assert c.soylenenler == ["Sağlam cümle."]


def test_isci_tukenirken_gelen_cumle_kaybolmaz():
    """Isci 'kuyruk bos, cikiyorum' deyip henuz olmemisken gelen soyle().

    Pencere kendiliginden mikrosaniyelik oldugu icin deterministik acilir:
    isci cikis kararindan sonra bir sure canli tutulur. Duzeltmeden onceki
    kodda soyle() 'thread alive' gorup yeni isci acmaz, cumle kuyrukta
    oksuz kalir ve mesgul() kalici olarak True donerdi.
    """
    cikis_karari = threading.Event()
    devam = threading.Event()

    class YavasCikan(tts.KesilebilirCalici):
        def _calistir(self):
            super()._calistir()      # kuyruk bosalinca doner
            cikis_karari.set()       # karar verildi...
            devam.wait(timeout=5)    # ...ama thread hala alive

    c = YavasCikan(lambda cumle: b"mp3", baslatici=lambda mp3: SahteSurec())
    c.tur_baslat()
    c.soyle("Birinci.")
    assert cikis_karari.wait(timeout=5)   # tam pencerenin icindeyiz
    c.soyle("İkinci.")
    devam.set()

    for _ in range(200):                  # ikinci cumle calinmali
        if c.soylenenler == ["Birinci.", "İkinci."]:
            break
        threading.Event().wait(0.01)
    assert c.soylenenler == ["Birinci.", "İkinci."]
    assert c.mesgul() is False


def test_tur_baslat_onceki_turun_sesini_susturur():
    """tur_baslat() kes() cagirmazsa eski cumle yeni turun listesine dusuyordu."""
    engel = threading.Event()
    surecler = []

    def baslat(mp3):
        s = SahteSurec(engel)
        surecler.append(s)
        return s

    c = tts.KesilebilirCalici(lambda cumle: b"mp3", baslatici=baslat)
    c.tur_baslat()
    c.soyle("Eski turun cümlesi.")
    for _ in range(100):          # cumle "calmaya" baslasin
        if surecler:
            break
        threading.Event().wait(0.01)

    c.tur_baslat()                # kes() cagrilmadan yeni tur

    assert surecler[0].sonlandirildi is True   # calan ses susturuldu
    assert c.soylenenler == []                 # eski cumle yeni tura sizmadi
    c.soyle("Yeni turun cümlesi.")
    c.bekle()
    assert c.soylenenler == ["Yeni turun cümlesi."]


def test_elevenlabs_model_id_secilebilir():
    yakalanan = {}

    def gonderici(url, headers, json):
        yakalanan.update(json)
        return b"mp3"

    motor = tts.ElevenLabsTts("anahtar", model_id=tts.SOHBET_MODEL_ID,
                              gonderici=gonderici, calici=lambda mp3: None)
    motor.soyle("selam")
    assert yakalanan["model_id"] == tts.SOHBET_MODEL_ID == "eleven_v4_turbo"


# --- Ses ve model ayari (ortam degiskenleri) + onbellek etiketi -------------

def _yakalayan_gonderici(yakalanan):
    def gonderici(url, headers, json):
        yakalanan.update(url=url, json=json)
        return b"mp3"
    return gonderici


def test_elevenlabs_ses_id_ortamdan_okunur(monkeypatch):
    monkeypatch.setenv("SES_TTS_SES", "ORTAMSESI")
    yakalanan = {}
    tts.ElevenLabsTts("a", gonderici=_yakalayan_gonderici(yakalanan),
                      calici=lambda mp3: None).soyle("selam")
    assert yakalanan["url"].endswith("/v1/text-to-speech/ORTAMSESI")


def test_elevenlabs_acik_ses_id_ortami_ezer(monkeypatch):
    monkeypatch.setenv("SES_TTS_SES", "ORTAMSESI")
    yakalanan = {}
    tts.ElevenLabsTts("a", ses_id="ACIKSES",
                      gonderici=_yakalayan_gonderici(yakalanan),
                      calici=lambda mp3: None).soyle("selam")
    assert yakalanan["url"].endswith("/ACIKSES")


def test_elevenlabs_ortam_yoksa_varsayilan_ses_ve_model(monkeypatch):
    monkeypatch.delenv("SES_TTS_SES", raising=False)
    monkeypatch.delenv("SES_TTS_MODEL", raising=False)
    yakalanan = {}
    tts.ElevenLabsTts("a", gonderici=_yakalayan_gonderici(yakalanan),
                      calici=lambda mp3: None).soyle("selam")
    assert yakalanan["url"].endswith("/" + tts.VARSAYILAN_SES_ID)
    assert yakalanan["json"]["model_id"] == tts.ONAY_MODEL_ID


def test_elevenlabs_onay_modeli_ortamdan_okunur(monkeypatch):
    monkeypatch.setenv("SES_TTS_MODEL", "baska_model")
    yakalanan = {}
    tts.ElevenLabsTts("a", gonderici=_yakalayan_gonderici(yakalanan),
                      calici=lambda mp3: None).soyle("selam")
    assert yakalanan["json"]["model_id"] == "baska_model"


def test_sohbet_tts_sohbet_modelini_kullanir(monkeypatch):
    monkeypatch.delenv("SES_TTS_SOHBET_MODEL", raising=False)
    yakalanan = {}
    tts.sohbet_tts("a", gonderici=_yakalayan_gonderici(yakalanan)).uret("selam")
    assert yakalanan["json"]["model_id"] == tts.SOHBET_MODEL_ID


def test_sohbet_tts_modeli_ortamdan_okunur(monkeypatch):
    monkeypatch.setenv("SES_TTS_SOHBET_MODEL", "hizli_model")
    yakalanan = {}
    tts.sohbet_tts("a", gonderici=_yakalayan_gonderici(yakalanan)).uret("selam")
    assert yakalanan["json"]["model_id"] == "hizli_model"


def test_onbellek_etiketi_degisince_ayni_metin_yeniden_uretilir(tmp_path):
    uretimler = []

    def uret(metin):
        uretimler.append(metin)
        return b"mp3"

    sessiz = lambda veri: None
    tts.OnbellekliTts(uret, tmp_path, calici=sessiz, etiket="ses1|m").soyle("Hop!")
    tts.OnbellekliTts(uret, tmp_path, calici=sessiz, etiket="ses2|m").soyle("Hop!")
    tts.OnbellekliTts(uret, tmp_path, calici=sessiz, etiket="ses1|m").soyle("Hop!")
    assert uretimler == ["Hop!", "Hop!"]  # ucuncusu onbellekten
    assert len(list(tmp_path.glob("*.mp3"))) == 2


def test_onbellekli_bulut_ses_degisince_eski_mp3u_calmaz(tmp_path, monkeypatch):
    istekler = []

    def gonderici(url, headers, json):
        istekler.append(url.rsplit("/", 1)[1])
        return url.encode()

    calinan = []
    for ses in ("SES_A", "SES_B"):
        monkeypatch.setenv("SES_TTS_SES", ses)
        tts.onbellekli_bulut("a", klasor=tmp_path, gonderici=gonderici,
                             calici=calinan.append).soyle("Tamam.")
    assert istekler == ["SES_A", "SES_B"]
    assert calinan[0] != calinan[1]


def test_calici_uretim_patlarsa_yedek_sesle_soyler():
    yedekle_soylenen = []

    def patlayan_uret(cumle):
        raise RuntimeError("kota bitti")

    c = tts.KesilebilirCalici(patlayan_uret, baslatici=lambda mp3: SahteSurec(),
                              yedek=yedekle_soylenen.append)
    c.tur_baslat()
    c.soyle("Televizyonu açtım.")
    c.bekle()
    assert yedekle_soylenen == ["Televizyonu açtım."]
    assert c.soylenenler == ["Televizyonu açtım."]


def test_calici_yedek_de_patlarsa_olmez(capsys):
    def patlayan(cumle):
        raise RuntimeError("yok")

    c = tts.KesilebilirCalici(patlayan, baslatici=lambda mp3: SahteSurec(),
                              yedek=patlayan)
    c.tur_baslat()
    c.soyle("Bir.")
    c.soyle("İki.")
    c.bekle()
    assert c.soylenenler == []
    assert c.mesgul() is False


# --- Canli ses degisimi (ses/ses_secimi.py): motorlar sesi her cumlede okur --

class _DegisenSes:
    def __init__(self, kimlik):
        self.deger = kimlik

    def __call__(self):
        return self.deger


def test_elevenlabs_ses_kaynagi_islevse_her_cumlede_yeniden_okunur(monkeypatch):
    monkeypatch.setenv("SES_TTS_SES", "ORTAMSESI")  # islev verilince bakilmaz
    ses = _DegisenSes("SES_A")
    yakalanan = {}
    motor = tts.ElevenLabsTts("a", ses_id=ses,
                              gonderici=_yakalayan_gonderici(yakalanan))
    motor.uret("selam")
    assert yakalanan["url"].endswith("/SES_A")
    assert motor.etiket.startswith("SES_A|")
    ses.deger = "SES_B"
    motor.uret("selam")
    assert yakalanan["url"].endswith("/SES_B")
    assert motor.etiket.startswith("SES_B|")


def test_sohbet_tts_canli_ses_degisimini_izler(monkeypatch):
    monkeypatch.delenv("SES_TTS_SES", raising=False)
    ses = _DegisenSes("SES_A")
    yakalanan = {}
    motor = tts.sohbet_tts("a", gonderici=_yakalayan_gonderici(yakalanan), ses=ses)
    motor.uret("bir")
    assert yakalanan["url"].endswith("/SES_A")
    ses.deger = "SES_B"
    motor.uret("iki")
    assert yakalanan["url"].endswith("/SES_B")


def test_onbellek_ses_basina_ayrisir_eski_sesin_cumlesi_yeni_seste_calinmaz(
        tmp_path, monkeypatch):
    """AYNI onbellekli motor calisirken ses degisir: ayni cumle yeni sesle
    yeniden uretilir; eski sese donulunce onbellekten (uretimsiz) calinir."""
    monkeypatch.delenv("SES_TTS_SES", raising=False)
    istekler = []

    def gonderici(url, headers, json):
        istekler.append(url.rsplit("/", 1)[1])
        return ("mp3:" + url.rsplit("/", 1)[1]).encode()

    ses = _DegisenSes("SES_A")
    calinan = []
    motor = tts.onbellekli_bulut("a", klasor=tmp_path, gonderici=gonderici,
                                 calici=calinan.append, ses=ses)
    motor.soyle("Efendim?")
    ses.deger = "SES_B"
    motor.soyle("Efendim?")
    ses.deger = "SES_A"
    motor.soyle("Efendim?")
    assert istekler == ["SES_A", "SES_B"]          # ucuncusu onbellekten
    assert calinan == [b"mp3:SES_A", b"mp3:SES_B", b"mp3:SES_A"]
    assert len(list(tmp_path.glob("*.mp3"))) == 2


def test_onbellek_anahtari_ve_uretim_ayni_ses_okumasini_kullanir(tmp_path):
    """Ses bir soyleyiste TEK kez okunur: anahtar hesaplandiktan sonra ses
    degisse bile (baska is parcacigi) mp3 anahtardaki sesle uretilir —
    yanlis ses kalici onbellege girmez."""
    okumalar = []

    def ses():
        okumalar.append(1)
        return "SES_A" if len(okumalar) == 1 else "SES_B"

    istekler = []

    def gonderici(url, headers, json):
        istekler.append(url.rsplit("/", 1)[1])
        return b"mp3"

    tts.onbellekli_bulut("a", klasor=tmp_path, gonderici=gonderici,
                         calici=lambda mp3: None, ses=ses).soyle("Tamam.")
    assert len(okumalar) == 1
    assert istekler == ["SES_A"]


def test_onbellekli_tts_etiket_islev_olabilir(tmp_path):
    uretimler = []
    etiket = _DegisenSes("ses1|m")
    motor = tts.OnbellekliTts(lambda m: uretimler.append(m) or b"mp3", tmp_path,
                              calici=lambda v: None, etiket=etiket)
    motor.soyle("Hop!")
    etiket.deger = "ses2|m"
    motor.soyle("Hop!")
    motor.soyle("Hop!")
    assert uretimler == ["Hop!", "Hop!"]


def test_tts_kur_bulut_ses_kaynagini_gecirir(monkeypatch, tmp_path):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "a")
    monkeypatch.setattr(tts, "ONBELLEK_KLASORU", tmp_path)
    istekler = []
    monkeypatch.setattr(
        tts, "_requests_gonderici",
        lambda url, headers, json: istekler.append(url.rsplit("/", 1)[1]) or b"m")
    ses = _DegisenSes("SES_X")
    tts.tts_kur("bulut", calici=lambda mp3: None, ses=ses).soyle("selam")
    assert istekler == ["SES_X"]


# --- Calma arizasi caliciyi oldurmez (Linux hazirliginda bulundu) -----------
# Baslatici patlarsa (calma komutu kurulu degil, ses dugumu calmayi
# baslatamadi) isci olur, soyle() bir daha isci acmaz: dinleyici yeniden
# baslatilana dek KALICI sessizlik. Hata yakalanir, cumle atlanir.

def test_baslatici_hatasi_caliciyi_oldurmez_sonraki_cumle_calinir(capsys):
    baslatilanlar = []

    def baslat(mp3):
        baslatilanlar.append(mp3)
        if len(baslatilanlar) == 1:
            raise FileNotFoundError(2, "No such file or directory: 'mpg123'")
        return SahteSurec()

    c = tts.KesilebilirCalici(lambda cumle: cumle.encode(), baslatici=baslat)
    c.tur_baslat()
    c.soyle("Birinci.")
    c.soyle("İkinci.")
    c.bekle()
    assert c.soylenenler == ["İkinci."]          # atlanan cumle soylendi sayilmaz
    assert c.mesgul() is False
    c.soyle("Üçüncü.")                            # calici hala ayakta
    c.bekle()
    assert c.soylenenler == ["İkinci.", "Üçüncü."]
    assert len(baslatilanlar) == 3
    cikti = capsys.readouterr().out.splitlines()
    assert len(cikti) == 1                        # kayda TEK satir
    assert "ses calinamadi" in cikti[0] and "mpg123" in cikti[0]


def test_baslatici_hatasinda_yedek_sese_gecilmez(capsys):
    # Yedek ses uretim arizasi icindir; calma arizasinda yedek de ayni
    # hoparlore muhtactir, cumle yalnizca atlanir.
    yedek = []

    def baslat(mp3):
        raise OSError("hoparlor yok")

    c = tts.KesilebilirCalici(lambda cumle: b"mp3", baslatici=baslat,
                              yedek=yedek.append)
    c.tur_baslat()
    c.soyle("Bir.")
    c.bekle()
    assert yedek == [] and c.soylenenler == []


def test_ust_uste_uc_calma_hatasinda_acik_uyari_basarida_sayac_sifirlanir(capsys):
    bozuk = [True]

    def baslat(mp3):
        if bozuk[0]:
            raise FileNotFoundError("mpg123")
        return SahteSurec()

    c = tts.KesilebilirCalici(lambda cumle: b"mp3", baslatici=baslat)
    c.tur_baslat()
    for i in range(4):
        c.soyle("Cümle %d." % i)
    c.bekle()
    cikti = capsys.readouterr().out
    assert cikti.count("ses calinamadi") == 4
    assert cikti.count("UYARI") == 1              # ucuncude, bir kez
    assert "3" in [s for s in cikti.splitlines() if "UYARI" in s][0]

    bozuk[0] = False
    c.soyle("Düzeldi.")
    c.bekle()
    bozuk[0] = True
    c.soyle("Yine bozuk.")
    c.soyle("Yine bozuk iki.")
    c.bekle()
    cikti = capsys.readouterr().out
    assert c.soylenenler == ["Düzeldi."]
    assert cikti.count("ses calinamadi") == 2
    assert "UYARI" not in cikti                   # sayac basarida sifirlandi


def test_calma_beklerken_hata_da_caliciyi_oldurmez(capsys):
    class PatlayanSurec(SahteSurec):
        def wait(self):
            raise RuntimeError("surec kayboldu")

    surecler = [PatlayanSurec(), SahteSurec()]
    c = tts.KesilebilirCalici(lambda cumle: b"mp3",
                              baslatici=lambda mp3: surecler.pop(0))
    c.tur_baslat()
    c.soyle("Bir.")
    c.soyle("İki.")
    c.bekle()
    assert c.soylenenler == ["İki."]
    assert c.mesgul() is False
    assert "ses calinamadi" in capsys.readouterr().out


def test_surec_baslat_komut_yoksa_gecici_dosyayi_birakmaz(monkeypatch):
    yollar = []

    def patlayan_popen(komut):
        yollar.append(komut[-1])
        assert os.path.exists(komut[-1])
        raise FileNotFoundError(2, "No such file or directory", komut[0])

    monkeypatch.setattr(tts.subprocess, "Popen", patlayan_popen)
    with pytest.raises(FileNotFoundError):
        tts._surec_baslat(b"MP3")
    assert len(yollar) == 1 and not os.path.exists(yollar[0])


# --- Yerel ses: macOS `say`, Linux'ta kuruluysa `espeak-ng` -----------------

def test_say_tts_linuxta_espeak_ng_kuruluysa_onu_kullanir(monkeypatch):
    monkeypatch.setattr(tts.sys, "platform", "linux")
    monkeypatch.setattr(tts.shutil, "which",
                        lambda ad: "/usr/bin/espeak-ng" if ad == "espeak-ng" else None)
    cagrilar = []
    tts.SayTts(calistirici=cagrilar.append).soyle("Tamam.")
    assert cagrilar == [["espeak-ng", "-v", "tr", "Tamam."]]


def test_say_tts_linuxta_yerel_ses_komutu_yoksa_acik_hata_verir(monkeypatch):
    # Zorunlu bagimlilik degil: komut yoksa calistirici hic cagrilmaz, hata
    # tek satirlik ve anlasilir ("[Errno 2] ... 'say'" yerine).
    monkeypatch.setattr(tts.sys, "platform", "linux")
    monkeypatch.setattr(tts.shutil, "which", lambda ad: None)
    cagrilar = []
    motor = tts.SayTts(calistirici=cagrilar.append)
    with pytest.raises(tts.YerelSesYok) as hata:
        motor.soyle("Tamam.")
    assert cagrilar == []
    assert "espeak-ng" in str(hata.value)


def test_calici_yedek_ses_komutu_yoksa_cumleyi_atlar_ve_surer(monkeypatch, capsys):
    monkeypatch.setattr(tts.sys, "platform", "linux")
    monkeypatch.setattr(tts.shutil, "which", lambda ad: None)

    def uret(cumle):
        if cumle == "Bir.":
            raise RuntimeError("kota bitti")
        return b"mp3"

    c = tts.KesilebilirCalici(uret, baslatici=lambda mp3: SahteSurec(),
                              yedek=tts.SayTts().soyle)
    c.tur_baslat()
    c.soyle("Bir.")
    c.soyle("İki.")
    c.bekle()
    assert c.soylenenler == ["İki."]
    assert "yedek ses de calinamadi" in capsys.readouterr().out


# --- Onbellegi calmadan isitma (ses/onbellek_isit.py bunu kullanir) ---------

def test_isit_calmadan_yazar_sonra_soyle_buluta_gitmeden_calar(tmp_path):
    uretimler, calinan = [], []

    def uret(metin):
        uretimler.append(metin)
        return b"MP3:" + metin.encode()

    motor = tts.OnbellekliTts(uret, tmp_path, calici=calinan.append,
                              etiket="ses1|m")
    dosya, yeni = motor.isit("Okey")
    assert yeni is True and dosya.read_bytes() == b"MP3:Okey"
    assert calinan == []                          # isitma hic calmaz
    motor.soyle("Okey")
    assert uretimler == ["Okey"]                  # ayni anahtar: uretim yok
    assert calinan == [b"MP3:Okey"]


def test_isit_dosya_varsa_uretmez(tmp_path):
    uretimler = []
    motor = tts.OnbellekliTts(lambda m: uretimler.append(m) or b"mp3",
                              tmp_path, calici=lambda v: None)
    motor.soyle("Okey")
    dosya, yeni = motor.isit("Okey")
    assert yeni is False and dosya.exists()
    assert uretimler == ["Okey"]


def test_isit_bos_mp3_yazmaz_yarim_dosya_birakmaz(tmp_path):
    motor = tts.OnbellekliTts(lambda m: b"", tmp_path, calici=lambda v: None)
    with pytest.raises(ValueError):
        motor.isit("Okey")
    assert list(tmp_path.iterdir()) == []


def test_onbellek_yazimi_uretim_patlarsa_dosya_birakmaz(tmp_path):
    def patla(metin):
        raise RuntimeError("kota")
    motor = tts.OnbellekliTts(patla, tmp_path, calici=lambda v: None)
    with pytest.raises(RuntimeError):
        motor.isit("Okey")
    with pytest.raises(RuntimeError):
        motor.soyle("Okey")
    assert list(tmp_path.glob("*")) == []
