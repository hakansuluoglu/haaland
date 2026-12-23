"""Asistanin KENDI sesiyle ilgili komutlar: konusma sesini degistirme ve
dugum hoparlorunun ses duzeyi. Anahtar kelime tabanli, LLM'siz, yerel
(ev/komut_ev.py uslubu): eslesirse aninda uygulanir, eslesmezse None doner ve
cumle bugunku akista kalir (ev katmani -> sohbet).

Cumleler:
    "sesini değiştir" / "başka bir sesle konuş"     siradaki ses
    "kadın sesiyle konuş" / "erkek sesiyle konuş"   o cinsiyetten siradaki
    "Füsun sesiyle konuş" / "sesini Adil yap"       adla (ses/sesler.json)
    "eski sesine dön" / "ilk sesine dön"            varsayilan ses
    "önceki sesine dön"                             bir onceki ses
    "hangi sesler var"                              listeyi soyler
    "sesini kıs" / "sesini aç"                      ses duzeyi bir adim
    "sesini yüzde 40 yap"                           ses duzeyi

CAKISMA KURALI (televizyon / soundbar ses komutlariyla):
    1. Cumle ancak "ses"in ikinci tekil kisi bicimini ("sesini", "sesinle",
       "sesine") ya da "... sesiyle / sesle konuş" kalibini tasiyorsa
       bizimdir. Ciplak "sesi kıs", "sesi aç", "sesi 15 yap" bizim DEGIL:
       bugun oldugu gibi ev katmanina (TV / soundbar) gider.
    2. Cumlede baska bir ses sahibi varsa bizim DEGIL: cihaz turu/adi
       (televizyon, tv, soundbar, hoparlör, müzik, film, klima...), ev
       sunucusunda kayitli bir cihaz adi, ya da "onun / bunun / şunun".
       "Televizyonun sesini kıs" ev komutu olarak kalir; oznesiz "sesini
       kıs" asistanin kendi sesidir.
       "X'in sesini ..." kalibi da (X bizim seslerimizden biri degilse)
       baskasinin sesidir: "Iris'in sesini kıs", "çocuğun sesini kıs".
    3. Ses duzeyi sayisi "yüzde" (ya da "%") ister: "sesini yüzde 40 yap"
       bizimdir; "sesini 15 yap" / "sesini 20'ye getir" bugun oldugu gibi
       TV / soundbar ses duzeyidir.
    4. "sesini kapat" bilincli olarak ele alinmaz (bugun TV'yi sessize
       alir). Komut fiili cumlenin SONUNDA ve emir/rica kipinde olmalidir:
       "sesini kısma", "sesin neden değişti", "sesini mi kıstın", "erkek
       sesi olan biri kim" eslesmez. MAKS_KELIME'den uzun cumleler de.

Dikkat: bu modulun cevap cumleleri hoparlorden calinip mikrofona geri
girebilir; hicbiri kendi kurallariyla eslesmemeli (testi var). Cevaplarda
"sesini/sesiyle/sesle" gibi bicimler bu yuzden kullanilmaz ("sesim", "sesimi").
"""
from ses import komut

MAKS_KELIME = 8
ADIM = 0.15       # "sesini kıs / aç" bir adimi (0-1 olceginde)
EN_KISIK = 0.05   # tam sessize alinmaz: onay cumlesi duyulabilmeli
BILINMEYEN_DUZEY = 0.5

# "ses"in komut sayilan bicimleri. Birinci tekil ("sesim", "sesimi") bilerek
# yok: kendi cevaplarimiz komut gibi okunmasin.
_SES_BICIMLERI = {
    "ses", "sesi", "sesini", "sesin", "sesine", "sesinle", "sesiyle",
    "sesle", "sese", "sesler", "seslerin", "seslerini", "seslerle",
}

# Baska bir ses sahibi: cihaz turu kokleri (on-ek) ve isaret zamirleri.
_CIHAZ_KOKLERI = (
    "televizyon", "tv", "soundbar", "hoparlör", "müzi", "şarkı", "film",
    "dizi", "video", "klima", "temizleyici", "ışık", "ışığ", "lamba",
    "süpürge", "radyo", "bilgisayar", "telefon", "kumanda",
)
_BASKASI = {"onun", "bunun", "şunun", "onların", "bunların"}

_KADIN = {"kadın", "kız", "bayan", "hanım"}
_ERKEK = {"erkek", "adam", "bay"}
_ILK = {"ilk", "eski", "varsayılan", "normal", "asıl", "orijinal", "kendi"}
_ONCEKI = {"önceki", "deminki"}
_BASKA = {"başka", "farklı", "yeni", "sıradaki", "sonraki", "diğer", "değişik"}
_LISTE = {"hangi", "neler", "kaç", "listele"}
_YUKSEK = {"yüksek", "gür"}
_ALCAK = {"alçak", "kısık", "düşük", "hafif"}
# Komutlarda "ses"ten once gelen niteleyiciler: iyelik eki gibi biten
# ("kadın") olsa da ses sahibi degildir.
_NITELEYEN = _KADIN | _ERKEK | _ILK | _ONCEKI | _BASKA | _YUKSEK | _ALCAK

# Fiil KOKLERI. Bir kelime ancak kok + emir/rica eki ise komut fiilidir
# (bkz. _fiil): "kıs", "kısar (mısın)", "kıssana", "kısabilir (misin)",
# "olsun". "kısma", "kıstın", "konuşuyorsun", "olan", "yapay" fiil sayilmaz.
_DON_FIILLERI = ("konuş", "geç", "yap", "ol", "kullan", "dön")
_GEC_FIILLERI = _DON_FIILLERI + ("değiştir", "değiş", "dene")
_KIS_FIILLERI = ("kıs", "azalt", "düşür", "alçalt", "indir")
_AC_FIILLERI = ("aç", "yükselt", "artır", "arttır")
_AYAR_FIILLERI = (("yap", "getir", "ayarla", "ol", "çıkar")
                  + _KIS_FIILLERI + _AC_FIILLERI)
_EMIR_EKLERI = {
    "",                                     # kıs
    "r", "ar", "er", "ır", "ir", "ur", "ür",  # kısar / değiştirir (mısın)
    "sana", "sene",                         # kıssana
    "abilir", "ebilir",                     # kısabilir (misin)
    "ın", "in", "un", "ün",                 # kısın
    "sın", "sin", "sun", "sün",             # olsun
    "alım", "elim",                         # konuşalım
}

_ONLUKLAR = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50,
             "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90,
             "yüz": 100}
_BIRLIKLER = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6,
              "yedi": 7, "sekiz": 8, "dokuz": 9}

# Komut fiili cumlenin SONUNDA aranir; arkasindan yalniz bunlar gelebilir:
# soru eki ("kısar mısın") ve rica/dolgu ("sesini kıs lütfen").
_SORU_EKLERI = ("mısın", "misin", "musun", "müsün")
_SONDA_ATLANAN = {"mi", "mı", "mu", "mü", "lütfen", "ya", "bakalım", "artık"}
# Iyelik (-in/-ın/-un/-ün, -nin...) : "X'in sesini" = baskasinin sesi.
_IYELIK_EKLERI = ("nın", "nin", "nun", "nün", "ın", "in", "un", "ün")
_SAHIP_DEGIL = {"senin", "kendin", "kendinin", "bugün", "yarın", "dün",
                "için", "bütün", "tüm", "şimdilik", "lütfen", "yakın",
                "kalın", "derin", "son"}


def _indir(metin):
    return metin.translate(komut._TR_INDIR).lower()


def _kelimeler(metin):
    """komut._kelimelere_ayir'dan farki: rakamlari da tutar ("yüzde 40")
    ve "%40"i "yüzde 40" yapar."""
    kelimeler, gecici = [], []
    for harf in _indir(metin).replace("%", " yüzde "):
        if harf.isalpha() or harf.isdigit():
            gecici.append(harf)
        elif gecici:
            kelimeler.append("".join(gecici))
            gecici = []
    if gecici:
        kelimeler.append("".join(gecici))
    return kelimeler


def _son_fiil(kelimeler):
    """Cumlenin son kelimesi (soru eki / rica sozcukleri atlanarak)."""
    i = len(kelimeler) - 1
    while i >= 0 and (kelimeler[i] in _SONDA_ATLANAN
                      or kelimeler[i].startswith(_SORU_EKLERI)):
        i -= 1
    return kelimeler[i] if i >= 0 else ""


def _fiil(kelime, kokler):
    """Kelime, koklerden birinin emir/rica cekimi mi? Olumsuz ("kısma"),
    gecmis ("kıstın"), simdiki zaman ("konuşuyorsun"), ortac ("olan") ve
    benzer kelimeler ("yapay", "kısık") fiil sayilmaz: onlar sohbettir."""
    return any(kelime.startswith(kok) and kelime[len(kok):] in _EMIR_EKLERI
               for kok in kokler)


def _yuzde(kelimeler):
    """ "yüzde 40", "yüzde kırk", "yüzde yetmiş beş" -> sayi; yoksa None.
    "yüzde" sarttir: "sesini 15 yap" / "sesini 20'ye getir" bugun TV /
    soundbar ses duzeyidir (ev katmani) ve oyle kalir."""
    if "yüzde" not in kelimeler:
        return None
    kalan = kelimeler[kelimeler.index("yüzde") + 1:]
    if not kalan:
        return None
    if kalan[0].isdigit():
        return int(kalan[0])
    if kalan[0] in _ONLUKLAR:
        sayi = _ONLUKLAR[kalan[0]]
        if sayi < 100 and len(kalan) > 1 and kalan[1] in _BIRLIKLER:
            sayi += _BIRLIKLER[kalan[1]]
        return sayi
    return _BIRLIKLER.get(kalan[0])


def _ses_adayi(kelime, secim):
    """Kelime bir ses adi mi ("füsun"; iyelik ekiyle "füsunun")?"""
    ses = secim.bul(kelime)
    if ses is None:
        for ek in _IYELIK_EKLERI:
            if kelime.endswith(ek) and len(kelime) > len(ek) + 2:
                ses = secim.bul(kelime[:-len(ek)])
                if ses is not None:
                    break
    return ses


def _baskasinin_sesi(kelimeler, secim):
    """ "X'in sesini ...": ses kelimesinden hemen once iyelik ekli bir sahip
    var ve bu, bizim seslerimizden biri degil ("Iris'in sesini kıs",
    "çocuğun sesini kıs"). "Füsun'un sesiyle konuş" bizimdir."""
    for i, k in enumerate(kelimeler):
        if k not in _SES_BICIMLERI or i == 0:
            continue
        onceki = kelimeler[i - 1]
        if onceki in _IYELIK_EKLERI and i >= 2:   # "Iris'in" -> iris + in
            sahip = kelimeler[i - 2]
        elif (onceki.endswith(_IYELIK_EKLERI) and len(onceki) >= 4
              and onceki not in _SAHIP_DEGIL and onceki not in _NITELEYEN):
            sahip = onceki
        else:
            continue
        if _ses_adayi(sahip, secim) is None:
            return True
    return False


def _cihaz_gecer(kelimeler, cihaz_adlari):
    for k in kelimeler:
        if k in _BASKASI or any(k.startswith(kok) for kok in _CIHAZ_KOKLERI):
            return True
    for ad in cihaz_adlari or ():
        parcalar = _kelimeler(ad)
        if not parcalar or all(p in _SES_BICIMLERI for p in parcalar):
            continue  # "Ses" adli cihaz butun ses komutlarini yutmasin
        if all(any(k == p or (len(p) >= 3 and k.startswith(p))
                   for k in kelimeler) for p in parcalar):
            return True
    return False


def eslestir(metin, secim, cihaz_adlari=()):
    """Cumlenin niyeti ya da None:
    ("siradaki",) ("cinsiyet", "kadin"|"erkek") ("ad", Ses) ("varsayilan",)
    ("onceki",) ("liste",) ("kis",) ("ac",) ("duzey", 0-100)."""
    if not metin:
        return None
    kelimeler = _kelimeler(metin)
    if not kelimeler or len(kelimeler) > MAKS_KELIME:
        return None
    kume = set(kelimeler)
    if not (kume & _SES_BICIMLERI):
        return None
    if (_cihaz_gecer(kelimeler, cihaz_adlari)
            or _baskasinin_sesi(kelimeler, secim)):
        return None
    fiil = _son_fiil(kelimeler)

    # "hangi sesler var", "kaç sesin var", "seslerini say"
    if ((any(k.startswith("sesler") for k in kelimeler)
         and (kume & _LISTE or _fiil(fiil, ("say",))))
            or ("sesin" in kume and kume & {"hangi", "kaç"})):
        return ("liste",)
    # "sesini yüzde 40 yap" (fiilsiz "sesini yüzde 40" da olur)
    if "sesini" in kume:
        sayi = _yuzde(kelimeler)
        if sayi is not None and (_fiil(fiil, _AYAR_FIILLERI) or fiil.isdigit()
                                 or fiil in _ONLUKLAR or fiil in _BIRLIKLER):
            return ("duzey", min(100, sayi))
    # Bundan sonraki her kural: komut fiili cumlenin sonunda.
    gec = _fiil(fiil, _GEC_FIILLERI)
    # "daha yüksek / alçak sesle konuş"
    if "sesle" in kume and (kume & _YUKSEK or kume & _ALCAK):
        if (not _fiil(fiil, ("konuş",))
                or (kume & _YUKSEK and kume & _ALCAK)):
            return None
        return ("ac",) if kume & _YUKSEK else ("kis",)
    # "Füsun sesiyle konuş", "sesini Adil yap"
    adaylar = [s for s in (_ses_adayi(k, secim) for k in kelimeler)
               if s is not None]
    if adaylar and gec:
        return ("ad", adaylar[0])
    # "kadın sesiyle konuş"
    kadin, erkek = bool(kume & _KADIN), bool(kume & _ERKEK)
    if (kadin or erkek) and gec:
        return None if kadin and erkek else (
            "cinsiyet", "kadin" if kadin else "erkek")
    # "önceki sesine dön", "eski / ilk sesine dön"
    if kume & _ONCEKI and gec:
        return ("onceki",)
    if kume & _ILK and _fiil(fiil, _DON_FIILLERI):
        return ("varsayilan",)
    # "sesini değiştir", "başka bir sesle konuş"
    if (("sesini" in kume and _fiil(fiil, ("değiştir",)))
            or (kume & _BASKA and gec)):
        return ("siradaki",)
    # "sesini kıs", "sesini aç"
    if "sesini" in kume:
        kis, ac = _fiil(fiil, _KIS_FIILLERI), _fiil(fiil, _AC_FIILLERI)
        if kis != ac:
            return ("kis",) if kis else ("ac",)
    return None


class Sonuc:
    """cevap: sesli soylenecek cumle. geri_al: cevap yeni sesle
    soylenemezse cagrilir (secim eski haline doner); o zaman hata_cevabi
    eski sesle soylenir."""

    def __init__(self, cevap, geri_al=None, hata_cevabi=None):
        self.cevap = cevap
        self.geri_al = geri_al
        self.hata_cevabi = hata_cevabi


class SesKomut:
    """secim: ses_secimi.SesSecimi. hoparlor: ses_duzeyi + ses_duzeyi_ayarla
    (oran) tasiyan nesne (dugum_hoparlor.DugumHoparlor) ya da None.
    cihaz_adlari: ev sunucusundaki cihaz adlari (cakisma kurali, madde 2)."""

    DEGISTI = "Tamam, artık böyle konuşuyorum. Bu, %s."
    DEGISMEDI = "Bu sesi şu an kullanamıyorum, eskisiyle devam ediyorum."
    AYARLANAMIYOR = "Sesimin düzeyini şu an ayarlayamıyorum."
    BASKA_YOK = "Şu an başka bir tınım yok."

    def __init__(self, secim, hoparlor=None, cihaz_adlari=(),
                 degistirilebilir=True, ayarlanamiyor=None):
        """degistirilebilir=False: bulut sesi (ElevenLabs) kullanilmiyor,
        ses degistirme komutlari durustce "yok" der; ses duzeyi calisir.
        ayarlanamiyor: hoparlor yokken ses duzeyi komutunun cevabi (telefon
        turu: "telefonun ses tuslarini kullan"); verilmezse AYARLANAMIYOR."""
        if ayarlanamiyor is not None:
            self.AYARLANAMIYOR = ayarlanamiyor
        self._secim = secim
        self._hoparlor = hoparlor
        self._cihaz_adlari = tuple(cihaz_adlari or ())
        self._degistirilebilir = degistirilebilir

    def __call__(self, metin):
        niyet = eslestir(metin, self._secim, self._cihaz_adlari)
        if niyet is None:
            return None
        tur = niyet[0]
        if tur == "liste":
            return Sonuc(self._liste())
        if tur in ("kis", "ac", "duzey"):
            return Sonuc(self._duzey(niyet))
        if not self._degistirilebilir:
            return Sonuc(self.BASKA_YOK)
        s = self._secim
        if tur == "ad":
            return self._gec(niyet[1])
        if tur == "cinsiyet":
            return self._gec(s.siradaki(niyet[1]))
        if tur == "siradaki":
            return self._gec(s.siradaki())
        if tur == "onceki":
            if s.onceki() is None:
                return Sonuc("Öncesinde de hep böyle konuşuyordum.")
            return self._gec(s.onceki())
        # varsayilan
        if s.kimlik() == s.varsayilan().kimlik:
            return Sonuc("Zaten ilk halimle konuşuyorum.")
        return Sonuc("Tamam, ilk halime döndüm.", s.sec(s.varsayilan()),
                     self.DEGISMEDI)

    def _gec(self, ses):
        if ses is None or ses.kimlik == self._secim.kimlik():
            return Sonuc("Zaten böyle konuşuyorum.")
        return Sonuc(self.DEGISTI % ses.takma_ad, self._secim.sec(ses),
                     self.DEGISMEDI)

    def _liste(self):
        sesler = self._secim.sesler()
        turkce = [s.takma_ad for s in sesler if s.dil == "tr"]
        diger = [s.takma_ad for s in sesler if s.dil != "tr"]
        cumle = "Türkçe seslerim: %s." % ", ".join(turkce)
        if diger:
            cumle += " Aksanlı konuşanlar: %s." % ", ".join(diger)
        aktif = self._secim.aktif()
        if aktif is not None:
            cumle += " Şu an %s." % aktif.takma_ad
        return cumle

    def _duzey(self, niyet):
        h = self._hoparlor
        if h is None:
            return self.AYARLANAMIYOR
        simdi = h.ses_duzeyi if h.ses_duzeyi is not None else BILINMEYEN_DUZEY
        if niyet[0] == "duzey":
            hedef = max(EN_KISIK, niyet[1] / 100.0)
            if hedef <= EN_KISIK and simdi <= EN_KISIK + 1e-6:
                return "Sesim zaten en kısıkta."
            cevap = "Tamam, sesim yüzde %d." % round(hedef * 100)
        elif niyet[0] == "kis":
            if simdi <= EN_KISIK + 1e-6:
                return "Sesim zaten en kısıkta."
            hedef = max(EN_KISIK, simdi - ADIM)
            cevap = "Tamam, sesimi kıstım."
        else:
            if simdi >= 1.0 - 1e-6:
                return "Sesim zaten sonuna kadar açık."
            hedef = min(1.0, simdi + ADIM)
            cevap = "Tamam, sesimi açtım."
        if not h.ses_duzeyi_ayarla(hedef):
            return self.AYARLANAMIYOR
        return cevap
