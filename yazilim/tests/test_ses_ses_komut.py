import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import ses_komut, ses_secimi


class SahteHoparlor:
    def __init__(self, duzey=0.5, bagli=True):
        self.ses_duzeyi = duzey
        self.bagli = bagli
        self.ayarlar = []

    def ses_duzeyi_ayarla(self, oran):
        if not self.bagli:
            return False
        self.ayarlar.append(round(oran, 2))
        self.ses_duzeyi = oran
        return True


def _kur(tmp_path, hoparlor="varsayilan", cihaz_adlari=()):
    secim = ses_secimi.SesSecimi(
        durum_dosyasi=tmp_path / "ses_secimi.json", ortam={})
    if hoparlor == "varsayilan":
        hoparlor = SahteHoparlor()
    return ses_komut.SesKomut(secim, hoparlor=hoparlor,
                              cihaz_adlari=cihaz_adlari), secim, hoparlor


def _niyet(metin, cihaz_adlari=()):
    return ses_komut.eslestir(metin, ses_secimi.SesSecimi(ortam={}),
                              cihaz_adlari)


# --- eslestirme: ses degistirme ---------------------------------------------

@pytest.mark.parametrize("cumle", [
    "sesini değiştir",
    "Sesini değiştir.",
    "Sesini değiştirir misin?",
    "başka bir sesle konuş",
    "farklı bir ses dene",
    "sıradaki sese geç",
])
def test_siradaki_sese_gec(cumle):
    assert _niyet(cumle) == ("siradaki",)


@pytest.mark.parametrize("cumle,cinsiyet", [
    ("kadın sesiyle konuş", "kadin"),
    ("Kadın sesiyle konuşur musun?", "kadin"),
    ("bir kız sesi olsun", "kadin"),
    ("erkek sesiyle konuş", "erkek"),
    ("Erkek sesine geç.", "erkek"),
    ("adam sesiyle konuş", "erkek"),
])
def test_cinsiyete_gore_ses(cumle, cinsiyet):
    assert _niyet(cumle) == ("cinsiyet", cinsiyet)


@pytest.mark.parametrize("cumle,ad", [
    ("Füsun sesiyle konuş", "Füsun"),
    ("Füsun'un sesiyle konuş.", "Füsun"),
    ("FÜSUN SESİYLE KONUŞ", "Füsun"),
    ("sesini Adil yap", "Adil"),
    ("George sesine geç", "Corc"),
    ("Ümit'in sesini kullan", "Ümit"),
    ("Akif sesiyle konuşur musun", "Akif"),
])
def test_adla_ses(cumle, ad):
    niyet = _niyet(cumle)
    assert niyet[0] == "ad" and niyet[1].takma_ad == ad


@pytest.mark.parametrize("cumle", [
    "eski sesine dön",
    "İlk sesine dön.",
    "varsayılan sese geç",
    "normal sesinle konuş",
    "kendi sesine dön",
])
def test_ilk_sese_don(cumle):
    assert _niyet(cumle) == ("varsayilan",)


def test_onceki_sese_don():
    assert _niyet("önceki sesine dön") == ("onceki",)


@pytest.mark.parametrize("cumle", [
    "hangi sesler var",
    "Hangi seslerin var?",
    "seslerini say",
    "seslerini sayar mısın",
    "kaç sesin var",
    "başka hangi seslerle konuşabilirsin",
])
def test_sesleri_say(cumle):
    assert _niyet(cumle) == ("liste",)


# --- eslestirme: ses duzeyi -------------------------------------------------

@pytest.mark.parametrize("cumle", [
    "sesini kıs", "Sesini kıs.", "sesini biraz kısar mısın", "sesini azalt",
    "sesini düşür", "daha alçak sesle konuş", "kısık sesle konuş",
])
def test_sesini_kis(cumle):
    assert _niyet(cumle) == ("kis",)


@pytest.mark.parametrize("cumle", [
    "sesini aç", "Sesini aç.", "sesini yükselt", "sesini biraz açar mısın",
    "sesini artır", "daha yüksek sesle konuş",
])
def test_sesini_ac(cumle):
    assert _niyet(cumle) == ("ac",)


@pytest.mark.parametrize("cumle,yuzde", [
    ("sesini yüzde 40 yap", 40),
    ("Sesini yüzde 40 yap.", 40),
    ("sesini %40 yap", 40),
    ("sesini yüzde 40'a getir", 40),
    ("sesini yüzde 40 yapar mısın", 40),
    ("sesini yüzde 40 yap lütfen", 40),
    ("sesini yüzde kırk yap", 40),
    ("sesini yüzde yetmiş beş yap", 75),
    ("sesini yüzde on yap", 10),
    ("sesini yüzde yüz yap", 100),
    ("sesini yüzde 250 yap", 100),
    ("sesini yüzde 40", 40),
])
def test_sesini_yuzdeye_ayarla(cumle, yuzde):
    assert _niyet(cumle) == ("duzey", yuzde)


# --- CAKISMA KURALI ---------------------------------------------------------
# Asistanin kendi sesi = ikinci tekil kisi ("sesini / sesinle / ... sesiyle
# konuş") VE cumlede baska bir ses sahibi YOK. Cihaz adi ya da turu gecen
# cumle (televizyon, tv, soundbar, hoparlor, muzik, film...), "onun/bunun/
# şunun" ya da ev sunucusundaki bir cihaz adi varsa cumle bizim degildir:
# None doner ve bugunku akis (ev katmani -> sohbet) aynen surer. Ciplak
# "sesi kıs / sesi aç / sesi 15 yap" da bizim degildir (TV/soundbar).

@pytest.mark.parametrize("cumle", [
    "televizyonun sesini kıs",
    "Televizyonun sesini aç.",
    "televizyonun sesini yüzde 40 yap",
    "tv'nin sesini kıs",
    "TV sesini 15 yap",
    "soundbar'ın sesini kıs",
    "hoparlörün sesini aç",
    "müziğin sesini kıs",
    "filmin sesini aç",
    "onun sesini kıs",
    "şunun sesini biraz kıs",
    "televizyonda sesini değiştir",
])
def test_cihaz_gecen_cumle_bizim_degil(cumle):
    assert _niyet(cumle) is None


@pytest.mark.parametrize("cumle", [
    "sesi kıs", "sesi aç", "sesi 15 yap", "sesi kapat", "ses 20 olsun",
    "sesi biraz kıs", "sesi yükselt",
])
def test_ciplak_sesi_kis_tv_soundbar_komutu_olarak_kalir(cumle):
    assert _niyet(cumle) is None


@pytest.mark.parametrize("cumle", [
    # ev katmaninin bugun TV/soundbar ses duzeyi saydigi kaliplar
    # (ev/komut_ev.py: "sesi 15 yap" / "sesini 20'ye getir"): "yüzde" yoksa
    # sayili cumle bizim DEGIL.
    "sesini 15 yap", "sesini 20'ye getir", "sesini 40 yap", "sesini kırk yap",
    "sesini 15'e ayarla",
])
def test_yuzdesiz_sayili_cumle_tv_soundbar_komutu_olarak_kalir(cumle):
    assert _niyet(cumle) is None


def test_ev_katmani_testlerindeki_ses_cumlelerinin_hicbiri_yakalanmaz():
    """ev/tests/test_komut_ev.py'de gecen ses cumleleri (ev sunucusu cihaz
    adlarini veremese bile, cihaz_adlari=()) asistanin ses komutu SAYILMAZ."""
    for cumle in ("Iris'in sesini 15 yap", "Televizyonun sesini 15 yap.",
                  "ses 20 olsun", "sesi 15 yap", "sesi 15'e getir", "sesi aç",
                  "sesi kapat", "sesi kıs", "sesi yükselt",
                  "televizyonu sessize al", "televizyonun sesini 15 yap",
                  "televizyonun sesini 15'e ayarla",
                  "televizyonun sesini kapat", "temizleyiciyi sessize al",
                  "ışıkların sesini kıs"):
        assert _niyet(cumle) is None, cumle


@pytest.mark.parametrize("cumle", [
    # baskasinin sesi: "X'in sesini ..." (X bizim seslerimizden biri degil)
    "Iris'in sesini kıs", "Sony'nin sesini aç", "çocuğun sesini kıs",
    "komşunun sesini kıs", "Ali'nin sesiyle konuş",
])
def test_baskasinin_sesi_cihaz_adi_bilinmese_de_bizim_degil(cumle):
    assert _niyet(cumle) is None


@pytest.mark.parametrize("cumle,beklenen", [
    ("bugün sesini kıs", ("kis",)),          # "bugün" sahip degil, zarf
    ("senin sesini kıs", ("kis",)),
    ("kendi sesini değiştir", ("siradaki",)),
    ("lütfen sesini kıs", ("kis",)),
    ("sesini kıs lütfen", ("kis",)),
    ("konuşma sesini değiştir", ("siradaki",)),   # "konuşma" fiil degil, ad
])
def test_sahip_olmayan_kelimeler_komutu_bozmaz(cumle, beklenen):
    assert _niyet(cumle) == beklenen


def test_adin_iyelik_ekli_yazimi_da_taninir():
    for cumle in ("Füsun'un sesiyle konuş", "Füsunun sesiyle konuş",
                  "Adil'in sesine geç", "Adilin sesine geç"):
        niyet = _niyet(cumle)
        assert niyet and niyet[0] == "ad", cumle


@pytest.mark.parametrize("cumle", [
    # komut fiili cumlenin SONUNDA olmali: fiil koku baska yerde gecen
    # sohbet cumleleri ses degistirmez
    "erkek sesi olan biri kim", "kadın sesi olan şarkıcı kim",
    "Füsun sesiyle konuşan kim", "sesini açan kimdi", "o sesler var ya",
    "eski sesine dönen oldu mu", "sesini kıs dedim sana",
    "Füsun'un sesi yapay mı",
])
def test_fiil_sonda_degilse_komut_degil(cumle):
    assert _niyet(cumle) is None


def test_ev_sunucusundaki_cihaz_adi_gecerse_bizim_degil():
    adlar = ("Iris", "sol ışık", "Yellow")
    assert _niyet("Iris'in sesini kıs", adlar) is None
    assert _niyet("Yellow sesini değiştir", adlar) is None
    assert _niyet("sesini kıs", adlar) == ("kis",)


def test_sesini_kapat_bugunku_akista_kalir():
    # Bilincli kapsam disi: "sesini kapat" bugun TV'yi sessize alir (ev).
    assert _niyet("sesini kapat") is None


@pytest.mark.parametrize("cumle", [
    "sesini kısma", "sesini açma", "sesini değiştirme",
    "Füsun sesiyle konuşma", "kadın sesiyle konuşma",
])
def test_olumsuz_cumle_komut_degil(cumle):
    assert _niyet(cumle) is None


@pytest.mark.parametrize("cumle", [
    "senin sesin neden değişti", "sesini değiştirdin mi", "sesini mi kıstın",
    "sesini kıstım", "Füsun sesiyle konuşuyorsun", "sesini açmışsın",
])
def test_gecmis_ya_da_simdiki_zaman_soru_komut_degil(cumle):
    assert _niyet(cumle) is None


@pytest.mark.parametrize("cumle", [
    "", None, "merhaba", "hava çok güzel", "perdeyi kapat", "ışıkları kapat",
    "sesin çok güzel", "Füsun kim", "kadın gördüm",
    "dün Füsun diye biriyle konuştum sesi çok güzeldi ama sonra gitti",
    "komşunun sesi çok çıkıyor sesini kıs desem mi acaba ona bugün",
])
def test_ilgisiz_ya_da_uzun_cumle_eslesmez(cumle):
    assert _niyet(cumle) is None


# --- yurutme: ses degistirme ------------------------------------------------

def test_sesini_degistir_siradaki_sese_gecer_ve_kaydeder(tmp_path):
    k, secim, _ = _kur(tmp_path)
    sonuc = k("sesini değiştir")
    assert secim.aktif().takma_ad == "Füsun"
    assert sonuc.cevap == "Tamam, artık böyle konuşuyorum. Bu, Füsun."
    yeni = ses_secimi.SesSecimi(durum_dosyasi=tmp_path / "ses_secimi.json",
                                ortam={})
    assert yeni.aktif().takma_ad == "Füsun"


def test_kadin_erkek_sesiyle_konus(tmp_path):
    k, secim, _ = _kur(tmp_path)
    k("kadın sesiyle konuş")
    assert secim.aktif().cinsiyet == "kadin"
    ilk = secim.aktif().kimlik
    k("kadın sesiyle konuş")  # bir daha: baska bir kadin sesi
    assert secim.aktif().cinsiyet == "kadin" and secim.aktif().kimlik != ilk
    k("erkek sesiyle konuş")
    assert secim.aktif().cinsiyet == "erkek"


def test_adla_secim_ve_zaten_o_sesteyken(tmp_path):
    k, secim, _ = _kur(tmp_path)
    assert "Adil" in k("Adil sesiyle konuş").cevap
    assert secim.aktif().takma_ad == "Adil"
    sonuc = k("Adil sesiyle konuş")
    assert sonuc.cevap == "Zaten böyle konuşuyorum."
    assert sonuc.geri_al is None


def test_ilk_sese_don_ve_onceki(tmp_path):
    k, secim, _ = _kur(tmp_path)
    assert k("eski sesine dön").cevap == "Zaten ilk halimle konuşuyorum."
    k("Füsun sesiyle konuş")
    k("Adil sesiyle konuş")
    k("önceki sesine dön")
    assert secim.aktif().takma_ad == "Füsun"
    assert k("ilk sesine dön").cevap == "Tamam, ilk halime döndüm."
    assert secim.aktif().takma_ad == "Ahmet"


def test_onceki_yokken(tmp_path):
    k, secim, _ = _kur(tmp_path)
    sonuc = k("önceki sesine dön")
    assert sonuc.cevap == "Öncesinde de hep böyle konuşuyordum."
    assert secim.aktif().takma_ad == "Ahmet"


def test_hangi_sesler_var_turkceler_once_ve_su_anki(tmp_path):
    k, secim, _ = _kur(tmp_path)
    cevap = k("hangi sesler var").cevap
    adlar = [s.takma_ad for s in secim.sesler()]
    konumlar = [cevap.index(ad) for ad in adlar]
    assert konumlar == sorted(konumlar)  # liste sirasi: Turkce olanlar once
    assert cevap.rstrip().endswith("Şu an Ahmet.")


def test_ses_degisince_geri_alma_islevi_ve_hata_cevabi_gelir(tmp_path):
    """Yeni ses bulutta uretilemezse dinleyici geri_al()'i cagirir."""
    k, secim, _ = _kur(tmp_path)
    sonuc = k("Füsun sesiyle konuş")
    assert secim.aktif().takma_ad == "Füsun"
    sonuc.geri_al()
    assert secim.aktif().takma_ad == "Ahmet"
    assert sonuc.hata_cevabi
    yeni = ses_secimi.SesSecimi(durum_dosyasi=tmp_path / "ses_secimi.json",
                                ortam={})
    assert yeni.aktif().takma_ad == "Ahmet"


# --- yurutme: ses duzeyi ----------------------------------------------------

def test_sesini_kis_ac_adim_adim(tmp_path):
    k, _, h = _kur(tmp_path, SahteHoparlor(0.5))
    assert k("sesini kıs").cevap == "Tamam, sesimi kıstım."
    assert k("sesini aç").cevap == "Tamam, sesimi açtım."
    assert k("sesini aç").cevap == "Tamam, sesimi açtım."
    assert h.ayarlar == [0.35, 0.5, 0.65]


def test_sesini_yuzdeye_ayarlar(tmp_path):
    k, _, h = _kur(tmp_path)
    assert k("sesini yüzde 40 yap").cevap == "Tamam, sesim yüzde 40."
    assert h.ayarlar == [0.4]


def test_ses_duzeyi_sinirlari(tmp_path):
    k, _, h = _kur(tmp_path, SahteHoparlor(0.1))
    k("sesini kıs")
    assert h.ayarlar == [ses_komut.EN_KISIK]
    assert k("sesini kıs").cevap == "Sesim zaten en kısıkta."
    assert k("sesini yüzde 0 yap").cevap == "Sesim zaten en kısıkta."
    assert h.ayarlar == [ses_komut.EN_KISIK]  # tam sessize alinmaz
    h.ses_duzeyi = 0.95
    k("sesini aç")
    assert h.ayarlar[-1] == 1.0
    assert k("sesini aç").cevap == "Sesim zaten sonuna kadar açık."


def test_ses_duzeyi_bilinmiyorsa_ortadan_baslar(tmp_path):
    k, _, h = _kur(tmp_path, SahteHoparlor(None))
    k("sesini kıs")
    assert h.ayarlar == [0.35]


@pytest.mark.parametrize("hoparlor", [None, SahteHoparlor(bagli=False)])
def test_dugum_hoparloru_yoksa_durust_cevap(tmp_path, hoparlor):
    k, _, _ = _kur(tmp_path, hoparlor)
    for cumle in ("sesini kıs", "sesini aç", "sesini yüzde 40 yap"):
        sonuc = k(cumle)
        assert sonuc.cevap == "Sesimin düzeyini şu an ayarlayamıyorum."
    # ses DEGISTIRME hoparlor olmadan da calisir
    assert "Füsun" in k("Füsun sesiyle konuş").cevap


def test_eslesmeyen_cumle_none(tmp_path):
    k, secim, h = _kur(tmp_path)
    for cumle in ("televizyonun sesini kıs", "sesi kıs", "merhaba", "", None):
        assert k(cumle) is None
    assert secim.aktif().takma_ad == "Ahmet" and h.ayarlar == []


# --- akustik geri besleme: kendi cevabimiz komut gibi okunmamali -------------

def test_cevap_cumleleri_ses_komutuyla_eslesmez(tmp_path):
    k, secim, h = _kur(tmp_path)
    cevaplar = set()
    for cumle in ("hangi sesler var", "önceki sesine dön", "eski sesine dön",
                  "sesini kıs", "sesini aç", "sesini yüzde 40 yap",
                  "sesini yüzde 0 yap", "sesini yüzde 100 yap", "sesini aç"):
        cevaplar.add(k(cumle).cevap)
    for ses in secim.sesler():
        sonuc = k("%s sesiyle konuş" % ses.takma_ad)
        cevaplar.add(sonuc.cevap)
        if sonuc.hata_cevabi:
            cevaplar.add(sonuc.hata_cevabi)
    cevaplar.add(k("ilk sesine dön").cevap)
    cevaplar.add(k("önceki sesine dön").cevap)
    hoparlorsuz, _, _ = _kur(tmp_path, None)
    cevaplar.add(hoparlorsuz("sesini kıs").cevap)
    assert len(cevaplar) >= 12
    for cevap in cevaplar:
        assert ses_komut.eslestir(cevap, secim) is None, cevap
        # cumle cumle de (STT kuyrugu tek cumleyi geri getirebilir)
        for parca in cevap.split("."):
            assert ses_komut.eslestir(parca, secim) is None, parca


def test_bulut_sesi_yokken_ses_degismez_durustce_soyler(tmp_path):
    secim = ses_secimi.SesSecimi(durum_dosyasi=tmp_path / "s.json", ortam={})
    k = ses_komut.SesKomut(secim, hoparlor=SahteHoparlor(),
                           degistirilebilir=False)
    for cumle in ("sesini değiştir", "kadın sesiyle konuş",
                  "Füsun sesiyle konuş", "eski sesine dön"):
        sonuc = k(cumle)
        assert sonuc.cevap == "Şu an başka bir tınım yok."
        assert sonuc.geri_al is None
    assert secim.aktif().takma_ad == "Ahmet"
    assert not (tmp_path / "s.json").exists()
    # ses duzeyi yine calisir
    assert k("sesini kıs").cevap == "Tamam, sesimi kıstım."
    assert ses_komut.eslestir(k("sesini değiştir").cevap, secim) is None


def test_hoparlorsuz_ses_duzeyi_cevabi_ozellestirilebilir(tmp_path):
    """Telefon turu: ses duzeyi komutu dugumun hoparlorune dokunmaz,
    kendi cumlesini soyler; ses degistirme yine calisir."""
    secim = ses_secimi.SesSecimi(
        durum_dosyasi=tmp_path / "ses_secimi.json", ortam={})
    k = ses_komut.SesKomut(secim, hoparlor=None,
                           ayarlanamiyor="Telefonun ses tuşlarını kullan.")
    assert k("sesini kıs").cevap == "Telefonun ses tuşlarını kullan."
    assert k("sesini yüzde 40 yap").cevap == "Telefonun ses tuşlarını kullan."
    assert k("sesini değiştir").geri_al is not None
    varsayilan = ses_komut.SesKomut(secim, hoparlor=None)
    assert varsayilan("sesini kıs").cevap == ses_komut.SesKomut.AYARLANAMIYOR
