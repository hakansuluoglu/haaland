"""Metin -> ev eylemi eslestirme. Kurali, LLM'siz.

Dinleyicideki sira: muzik modu komutu -> asistanin kendi ses / ses duzeyi
komutu (yazilim/ses/ses_komut.py) -> EV (bu modul; dinleyici ev/sunucu.py
POST /komut ile sorar) -> sohbet.
Eslesmeyen her sey None doner ve sohbete duser; yanlis pozitiften kacin.

eslestir() icindeki sira: rutin tetigi (_rutin_bul: once tam tetik, bosluk
duyarsiz; sonra Ingilizce sarmalayici "start movie mode") -> hava sorusu
(_hava_sorusu; sonuc {"tur": "hava", "gun": "bugun"|"yarin"}, cihaz yok) ->
gunluk fiil bicimlerinin taban fiile indirilmesi (_fiilleri_indir:
"kapatsana", "kısar mısın" -> "kapat", "kıs") -> Ingilizce cihaz kalibinin
Turkce karsiligina cevrilmesi (_ingilizce_cevir: "turn on yellow" ->
"yellow aç", "volume up" -> "sesi yükselt", "dim yellow" -> "yellow kıs";
asagidaki yollar Turkcesini cozer) -> iki kelimelik kalip (FRAZLAR) -> ses
duzeyi ("sesi 15 yap") -> isik parlaklik/renk, yak/söndür (_isik_komutu) ->
robot supurge (_supurge_komutu) -> hava temizleyici modu / fan hizi
(_temizleyici_komutu) -> TV duraklat / oynat (_tv_komutu) -> genel eylem
kelimeleri (EYLEMLER: aç/kapat/kıs...).
Isik ac/kapat genel yoldadir; "ışıkları kapat" gibi tur cumlesi o turun
butun cihazlarina gider ("yak"/"söndür" ise yalniz isik yolundadir).

Sonuc: {"tur": "eylem", "cihazlar": [...], "eylem": ad, "deger": D} — D sayi
(parlaklik, ses, fan hizi), metin ("#rrggbb" renk, "uyku" gibi mod adi) ya
da None. Surucu.eylem(ad, D) ikisini de oldugu gibi alir.

yazilim/ses/komut.py'deki Turkce indirme ve kelime bolme yardimcilari
buraya bilerek KOPYALANDI: ev/ ve yazilim/ birbirine import bagimliligi
almaz, iki paket ayri ayri tasinabilir kalir (mimari karar).
"""

_TR_INDIR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")
MAKS_KELIME = 6

# --- gunluk konusma bicimleri -> taban fiil (bkz. _fiilleri_indir) ---
# "kapatsana", "açar mısın", "kapatılsın" ayni emrin gunluk bicimleridir;
# indirildikten sonra modulun BUTUN yollari (genel EYLEMLER, "sesi kapat",
# "biraz aç", temizleyici modu, supurge ve TV fiilleri) taban fiili gorur.
# KAPALI beyaz liste, TAM kelime: kok / on-ek eslesmesi YOK. "açma",
# "açmışsın", "açtın mı", "açık mı", "açıldı", "kapandı" listede olmadigi
# icin inmez ve eskisi gibi eslesmez (olumsuzlama, gecmis, soru bedava
# korunur). Baskasina verilen emir ("Ali ışığı kapatsın") bilerek yok;
# edilgen "-ılsın" ve "kapansın" var. "açalım" yok: "ışıkları açalım mı"
# bir sorudur ve iki harfli "mı" genel yolda serbesttir.
GUNLUK_BICIMLER = {
    "aç": ("açsana", "açıver", "açıversene", "açın", "açınız", "açılsın"),
    "kapat": ("kapatsana", "kapatıver", "kapatıversene", "kapatın",
              "kapatınız", "kapatılsın", "kapansın"),
    # "kısın" yok: STT'nin "kışın"i olabilir
    "kıs": ("kıssana", "kısıver", "kısıversene", "kısılsın"),
    "yükselt": ("yükseltsene", "yükseltiver", "yükseltin", "yükseltilsin"),
    # "yakın" yok ("yakın" = near)
    "yak": ("yaksana", "yakıver", "yakıversene", "yakılsın", "yansın"),
    "söndür": ("söndürsene", "söndürüver", "söndürün", "söndürülsün",
               "sönsün"),
    "durdur": ("durdursana", "durduruver", "durdurun", "durdurulsun"),
    "duraklat": ("duraklatsana", "duraklatın", "duraklatılsın"),
    "başlat": ("başlatsana", "başlatıver", "başlatın", "başlatılsın"),
    "oynat": ("oynatsana", "oynatın"),
    "ettir": ("ettirsene", "ettirin"),      # yalniz "devam ettir" ciftinde
}
# Soruyla rica: "kısar mısın", "açabilir misin". Bu bicimler YALNIZ hemen
# ardindan 2. kisi soru eki gelirse taban fiile iner (ikisi tek kelime
# olur); eksiz "kapatır" ve "kapatır mı" bildirim / sorudur ("ışık kendini
# kapatır mı"). "yap" bilerek yok: kahve, klima, renk ve ses ona bagli.
RICA_BICIMLERI = {
    "aç": ("açar", "açabilir"),
    "kapat": ("kapatır", "kapatabilir"),
    "kıs": ("kısar", "kısabilir"),
    "yükselt": ("yükseltir", "yükseltebilir"),
    "yak": ("yakar", "yakabilir"),
    "söndür": ("söndürür", "söndürebilir"),
    "durdur": ("durdurur", "durdurabilir"),
    "duraklat": ("duraklatır", "duraklatabilir"),
    "başlat": ("başlatır", "başlatabilir"),
    "oynat": ("oynatır", "oynatabilir"),
    "ettir": ("ettirir", "ettirebilir"),
}
SORU_EKLERI = ("mısın", "misin", "musun", "müsün",
               "mısınız", "misiniz", "musunuz", "müsünüz")
# Bicimin ardindan 3. kisi soru eki gelirse cumle sorudur ("ışıklar
# kapansın mı", "televizyon açılsın mı"): bicim indirilmez, eslesmez.
SORU_PARCACIKLARI = ("mı", "mi", "mu", "mü")
_RICA_TABANI = {bicim: taban for taban, bicimler in RICA_BICIMLERI.items()
                for bicim in bicimler}
_BICIM_TABANI = {bicim: taban for taban, bicimler in GUNLUK_BICIMLER.items()
                 for bicim in bicimler}
# bitisik yazilan rica ("açarmısın") da ayni
_BICIM_TABANI.update({bicim + ek: taban
                      for bicim, taban in _RICA_TABANI.items()
                      for ek in SORU_EKLERI})

# eylem kelimesi -> ADAY listesi; her aday (surucu eylem adi, deger ister
# mi, tek-tur kisiti). Adaylar sirayla denenir: "deger ister" olan aday
# icin sayi yoksa o aday atlanir (fatal degil, sirdaki adaya gecilir).
# Sema hep liste — tekli eylemler de tek elemanli liste olarak yazilir,
# sekil ayrimi (isinstance vb.) yok.
# Not: coklu-aday burada YALNIZ ayni eylem kelimesinin farkli "deger
# ister" yorumlari icin guvenlidir ("klimayı 24 yap" vs "sesi kıs" gibi
# sayi sartina gore dallanma). Farkli EYLEM adlarini aday olarak eklemek
# (orn. "yap" -> hem sicaklik_ayarla hem kahve_yap) GUVENSIZ: _hedef_bul
# hangi eylemin denendigini bilmiyor, sadece cumlede hangi cihazin
# gectigine bakiyor — baska bir cihaz adi/turu gecen cumleler yanlis
# eyleme baglanir ("klimayı yap" -> kahve_yap, klima hedefiyle).
# Tek-tur kisiti: hedef cihaz bulunamazsa eylem bu turun tum cihazlarina
# gider ("sesi kis" -> soundbar). None ise hedefsiz eslesme olmaz.
#
# "kahve" bilerek EYLEMLER'de TEK BASINA bir anahtar DEGIL: kelimenin
# kendisi ayni zamanda TUR_KOKLERI["kahve"] uzerinden kendi hedefini de
# cozdugu icin, tek basina anahtar olsaydi _hedef_bul HER ZAMAN basarili
# olur ve "kahve" gecen her cumle (sohbet dahil: "kahve ictim", "kahve
# makinesi bozuk") kahve makinesini calistirirdi — bkz. asagidaki
# FRAZLAR mekanizmasi, bu riski almadan "kahve yap"/"kahve pisir" gibi
# acik komut kaliplarini karsilar.
EYLEMLER = {
    "kapat": [("kapat", False, None)],
    "aç": [("ac", False, None)],
    "kıs": [("ses_kis", False, ("soundbar", "tv"))],
    "yükselt": [("ses_yukselt", False, ("soundbar", "tv"))],
    "yap": [("sicaklik_ayarla", True, "klima")],
    "pişir": [("kahve_yap", False, "kahve")],
    "süpür": [("supur", False, "supurge")],
}

# "sesi kapat" / "sesi aç": soundbar'siz evde ses TV'nindir ve bu cumleler
# TV'yi KAPATMAMALI / agdan UYANDIRMAMALI — sessize alir / sesi geri acar.
# Soundbar kayitliyken eski davranis korunur ("ses" soundbar'in kokudur).
SES_KOKU = "ses"
SES_EYLEMLERI = {"aç": "sesi_ac", "kapat": "sessiz"}
# "sesi 15 yap" / "sesini 20'ye getir": ses kelimesi + sayi + ayar fiili ->
# ses duzeyi. ("yap" tek basina klima sicakligidir; ses gecen cumlede degil.)
SES_AYAR_FIILLERI = ("yap", "getir", "ayarla", "olsun", "çıkar", "indir", "düşür")
SES_TURLERI = ("soundbar", "tv")

# --- isik: parlaklik / renk / renk sicakligi (bkz. _isik_komutu) ---
# Isik eylemleri EYLEMLER tablosuna bilerek GIRMEZ: oradaki aday mekanizmasi
# hedef bulunamayinca turun butun cihazlarina duser ("sesi kıs" isiksiz TV'siz
# evde butun lambalari kisardi). Isik yolu hedefi ACIKCA ister ve cumledeki
# her kelimeyi aciklayabilmelidir; aciklayamadigi cumle sohbete (LLM) duser.
ISIK_TURU = "isik"
PARLAKLIK_KOKU = "parlakl"   # parlaklık, parlaklığı, parlaklığını
YUZDE = "yüzde"              # "%30" zaten "30" olarak gelir
# Yalniz Turkce adlar (Ingilizce renk adi bir lambanin adi olabilir: "yellow"). Deger surucu
# `renk` eyleminin bicimi; surucu yalniz tonu kullanir (bkz. ev/isik.py).
RENKLER = {
    "kırmızı": "#ff0000", "yeşil": "#00ff00", "mavi": "#0000ff",
    "sarı": "#ffff00", "turuncu": "#ff8000", "mor": "#8000ff",
    "pembe": "#ff3399", "turkuaz": "#00ffcc",
}
# ad + yonelme hali ("maviye çevir"); TAM kelime eslesir.
_RENK_BICIMLERI = dict(RENKLER, **{
    "kırmızıya": RENKLER["kırmızı"], "yeşile": RENKLER["yeşil"],
    "maviye": RENKLER["mavi"], "sarıya": RENKLER["sarı"],
    "turuncuya": RENKLER["turuncu"], "mora": RENKLER["mor"],
    "pembeye": RENKLER["pembe"], "turkuaza": RENKLER["turkuaz"]})
# "beyaz" renk degil renk sicakligidir (Kelvin): sicak / notr / soguk.
BEYAZ = ("beyaz", "beyaza")
BEYAZ_KELVIN = {"sıcak": 2700, "soğuk": 6500}
NOTR_BEYAZ_KELVIN = 4000
RENK_FIILLERI = ("yap", "olsun", "çevir", "getir", "ayarla")
ISIK_KIS_FIILLERI = ("kıs", "azalt", "düşür")
ISIK_YUKSELT_FIILLERI = ("parlat", "artır", "arttır", "yükselt")
# "yak" / "söndür" yalniz ISIGIN ac/kapat'idir. EYLEMLER'e (tek-tur "isik")
# bilerek girmez: orada hedef bulunamayinca turun butun cihazlarina duserdi
# ("mumu yak" butun lambalari yakardi). Isik yolunda hedef acik, her kelime
# aciklanabilir olmali; "televizyonu yak", "sobayı yak" eslesmez.
ISIK_ANAHTAR_FIILLERI = {"yak": "ac", "söndür": "kapat"}
# "biraz aç" acmak degil bir adim parlatmaktir (kapali lamba yine acilir);
# "biraz kapat" kapatmak degil bir adim kismaktir.
ISIK_ADIM_KALIPLARI = {("biraz", "aç"): "parlaklik_yukselt",
                       ("biraz", "kapat"): "parlaklik_kis"}
# Anlam tasimayan, isik komutunda gecebilecek kelimeler. Iki harfe kadar
# olan kelimeler (ek parcalari: "Iris'in" -> "in", "30'a" -> "a") ayrica
# serbesttir.
ISIK_DOLGU = ("biraz", "birazcık", "azıcık", "lütfen", "bütün", "tüm",
              "hepsini", "hepsi", "şimdi", "daha", "çok", "nin", "nın",
              "nun", "nün", "renk", "rengi", "rengini")

# --- robot supurge + hava temizleyici (bkz. _supurge_komutu,
# _temizleyici_komutu) ---
# Bu fiiller EYLEMLER'e bilerek GIRMEZ: "başlat" / "durdur" / "gönder" her
# seyin fiilidir ("müziği durdur", "şarkıyı başlat"); tek-tur kisitiyla
# yazilsalar hedefsiz cumle supurgeye duserdi. Isik yolu gibi: hedef ACIKCA
# anilmali ve cumledeki her kelime aciklanabilmeli; yoksa sohbete duser.
SUPURGE_TURU = "supurge"
SUPURGE_FIILLERI = {
    "başlat": "supur", "başlasın": "supur", "çalıştır": "supur",
    "çalışsın": "supur", "süpürsün": "supur",
    "duraklat": "duraklat", "beklet": "duraklat", "beklesin": "duraklat",
    "durdur": "durdur", "dursun": "durdur",
}
# ardisik iki kelime
SUPURGE_CIFTLERI = {
    # `devam` yalniz duraklatilmis isi surdurur (duraklatilmamissa surucu
    # reddeder); `supur` o halde tam temizlik baslatirdi.
    ("devam", "ettir"): "devam", ("devam", "etsin"): "devam",
    ("devam", "et"): "devam",
    ("şarj", "et"): "sarja_gonder",
}
# "şarja gönder", "istasyonuna dönsün", "yerine yolla", "geri çağır":
# yer kelimesi + HEMEN ardindan donus fiili.
SUPURGE_DONUS_YERLERI = ("şarja", "istasyona", "istasyonuna", "yerine",
                         "yuvasına", "geri")
SUPURGE_DONUS_FIILLERI = ("gönder", "yolla", "götür", "döndür", "dönsün",
                          "gitsin", "çağır")
SUPURGE_DOLGU = ("lütfen", "şimdi", "hemen", "artık", "tekrar", "yeniden",
                 "robot", "robotu", "temizliğe", "temizliği", "şarj",
                 "odasındaki", "odasında", "odası")

# --- robot supurge: durum sorusu, oda temizligi, emis, ses, istasyon
# (bkz. _supurge_ek_komutu) ---
# Oda adlari kayittaki supurgenin "odalar" alanindan ({"Mutfak": 3, ...};
# `python -m ev.arac.dreame_odalar` basar). Oda temizliginde supurgenin
# anilmasi GEREKMEZ ("mutfağı süpür"); diger hepsinde gerekir.
SUPURGE_ODA_FIILLERI = ("süpür", "süpürsün", "temizle", "temizlesin")
# "süpür" + bunlar = eskisi gibi TAM temizlik ("odayı süpür", "evi süpür")
SUPURGE_HER_YER = ("odayı", "oda", "odaları", "evi", "ev", "her", "yeri",
                   "yerleri", "heryeri", "ortalığı", "bütün", "tüm",
                   "burayı")
SUPURGE_ODA_DOLGU = SUPURGE_DOLGU + ("ve", "ile", "bir", "sonra", "önce")
SUPURGE_DURUM_CIFTLERI = (("ne", "durumda"), ("ne", "yapıyor"),
                          ("ne", "alemde"), ("durumu", "ne"),
                          ("durumu", "nedir"), ("durumunu", "söyle"))
# kelime -> surucunun `emis` degeri
SUPURGE_EMIS = {
    "sessiz": "sessiz", "sessize": "sessiz",
    "standart": "standart", "standarda": "standart",
    "normal": "standart", "normale": "standart",
    "güçlü": "güçlü", "güçlüye": "güçlü",
    "turbo": "turbo", "turboya": "turbo",
}
SUPURGE_EMIS_SOZLERI = ("emiş", "emişi", "emişini", "gücü", "gücünü",
                        "çekiş", "çekişi", "çekişini")
# (isim koku, fiiller) -> eylem; ikisi de cumlede gecmeli
SUPURGE_ISTASYON = (
    ("paspas", ("yıka", "yıkasın"), "paspas_yika"),
    ("paspas", ("kurut", "kurutsun"), "kurut"),
    ("toz", ("boşalt", "boşaltsın"), "toz_bosalt"),
)
SUPURGE_BUL = ("bul", "nerede", "nerde")

TEMIZLEYICI_TURU = "temizleyici"
# cumledeki kelime -> surucunun mod adi (ev/suruculer/miio.py `mod`).
TEMIZLEYICI_MODLARI = {
    # "sessiz" bilerek yok: "ses" koku soundbar/TV'yi de cagirir.
    "uyku": "uyku", "uykuya": "uyku", "gece": "uyku", "geceye": "uyku",
    "otomatik": "otomatik", "otomatiğe": "otomatik", "oto": "otomatik",
    "favori": "favori", "favoriye": "favori",
    "elle": "elle", "manuel": "elle", "manuele": "elle",
}
MOD_SOZLERI = ("mod", "modu", "moda", "moduna", "modunu", "modunda")
MOD_FIILLERI = ("al", "geç", "geçir", "geçsin", "getir", "yap", "olsun",
                "ayarla", "çalıştır", "çalışsın")
FAN_KOKU = "fan"             # fan, fanı, fanını
HIZ_KOKU = "hız"             # hızı, hızını, hızına
TEMIZLEYICI_DOLGU = ("lütfen", "şimdi", "hemen", "artık", "tekrar",
                     "yeniden", "odasındaki", "odasında", "odası")
# Hedefi belli ama burada yapilamayan komut ("uyku modunu kapat"): genel
# yola da dusmesin (orada "kapat" temizleyiciyi kapatirdi) — sohbete gider.
ESLESMEZ = object()

# --- TV oynatma: duraklat / oynat (bkz. _tv_komutu) ---
# Supurge fiilleri gibi EYLEMLER'e bilerek GIRMEZ ("durdur" her seyin
# fiilidir): TV ACIKCA anilmali (adi, "televizyon", "tv") ya da oynatilan
# sey (film / dizi / video) soylenmeli ve cumledeki her kelime
# aciklanabilmeli. "durdur" TV'de webOS `stop` DEGIL `duraklat`tir:
# kullanicinin kasti geri alinabilir duraklatma (stop uygulamadan
# cikarabilir). Degerler ev/suruculer/webos.py'deki yontem adlaridir.
TV_TURU = "tv"
TV_FIILLERI = {"durdur": "duraklat", "duraklat": "duraklat",
               "beklet": "duraklat", "oynat": "oynat", "başlat": "oynat"}
TV_CIFTLERI = {("devam", "ettir"): "oynat", ("devam", "etsin"): "oynat",
               ("devam", "et"): "oynat"}
# Alexa tarzi kisa Ingilizce komut (STT "Pause TV." yazar): yalniz BUTUN
# cumle.
TV_INGILIZCE = {("pause", "tv"): "duraklat", ("play", "tv"): "oynat",
                ("resume", "tv"): "oynat"}
# Oynatilan sey TV'yi anlatir (hedef: kayitli TV'ler). "müzik" / "şarkı"
# bilerek YOK: muzik modunun kendi yolu var, TV'ye gitmemeli.
TV_OYNATILANLAR = ("film", "filmi", "filme", "dizi", "diziyi", "diziye",
                   "video", "videoyu", "videoya")
# "bir" yok: "bir film başlat" yeni bir film secmek ister (sohbet).
TV_DOLGU = ("lütfen", "şimdi", "hemen", "biraz", "artık")

# --- Ingilizce cihaz komutlari (bkz. _ingilizce_cevir) ---
# Alexa tarzi Ingilizce komut (STT "Turn on yellow." yazar). Yalniz BUTUN
# cumle kalibi; dolgu disinda baska kelime kalirsa ("it", "and", "can
# you", "don't") sohbete duser. Cumle Turkce karsiligina cevrilir ("turn
# on yellow" -> "yellow aç") ve asagidaki yollar onu Turkce cumle gibi
# cozer: sonuc ayni isin Turkce cumlesinin sonucuyla AYNI. Ama yalniz
# kalibin eylem ailesinden bir sonuc kabul edilir (kalip -> izinli eylem
# adlari): Turkce yolun geri dusmeleri ("sesi 15 yap" TV'siz evde klima
# SICAKLIGI, "ışıkları kıs" lambasiz evde TV sesi, soundbar'li evde "sesi
# kapat" soundbar'i kapatir) Ingilizceye gecmez — o cumle sohbete duser.
# Sayi yalniz rakamla ("volume 20"); "fifteen" gibi sayi sozcukleri yok.
INGILIZCE_DOLGU = ("the", "please", "my")
# <hedef>: TEK bir ad / takma ad (butun kelimeleri, sirayla, ILERI
# on-ekle: "air" Iris'in "airis"ini tutmaz) ya da bu tur sozleri. Tekil
# "light" bilerek yok: hangi lamba belli degil (Turkce "ışığı kapat" butun
# lambalara gider; burada sohbet sorsun).
INGILIZCE_TURLER = {("tv",): "tv", ("television",): "televizyon",
                    ("lights",): "ışıkları", ("all", "lights"): "ışıkları"}
# "turn|switch on|off <hedef>" / "turn|switch <hedef> on|off"
INGILIZCE_ANAHTAR_FIILLERI = ("turn", "switch")
INGILIZCE_YONLER = {"on": "aç", "off": "kapat"}
INGILIZCE_YON_EYLEMLERI = {"aç": ("ac",), "kapat": ("kapat",)}
# Ses: kalip -> Turkce fiil ("sesi <fiil>"); "N" yerine rakam gelir. Hedef
# istege bagli: bastaki "tv" ("tv volume up") ya da sondaki "on the tv";
# o zaman Turkcesi "televizyonun sesini …" olur.
INGILIZCE_SES = {
    ("volume", "up"): "yükselt", ("turn", "up", "volume"): "yükselt",
    ("turn", "volume", "up"): "yükselt", ("louder",): "yükselt",
    ("volume", "down"): "kıs", ("turn", "down", "volume"): "kıs",
    ("turn", "volume", "down"): "kıs", ("quieter",): "kıs",
    ("mute",): "kapat", ("unmute",): "aç",
    ("set", "volume", "to", "N"): "yap", ("volume", "N"): "yap",
    ("volume", "to", "N"): "yap",
}
# "mute the tv" -> "televizyonun sesini kapat" (TV'yi KAPATMAZ, sessize alir)
INGILIZCE_SES_HEDEFLI = ("mute", "unmute")
INGILIZCE_TV_SOZLERI = ("tv", "television")
INGILIZCE_SES_EYLEMLERI = {"yükselt": ("ses_yukselt",), "kıs": ("ses_kis",),
                           "kapat": ("sessiz",), "aç": ("sesi_ac",),
                           "yap": ("ses",)}
# Isik parlakligi: "dim / brighten <hedef>", "[set] <hedef> to N [percent]"
# ("%"i kelime bolme atar: STT'nin "30%"u "30" gelir). Turkcesi "<hedef>
# kıs / parlat / yüzde N yap"; yalniz parlaklik eylemi kabul edilir.
INGILIZCE_PARLAKLIK = {"dim": "kıs", "brighten": "parlat"}
INGILIZCE_PARLAKLIK_EYLEMLERI = {"kıs": ("parlaklik_kis",),
                                 "parlat": ("parlaklik_yukselt",),
                                 "yap": ("parlaklik",)}

# --- rutin tetigi: Ingilizce sarmalayicilar (bkz. _rutin_bul) ---
# Tetik once TAM eslesir (bosluk duyarsiz: STT'nin "Goodnight"i = "good
# night"; harf toleransi YOK). Tutmazsa cumle bir sarmalayiciyla bir
# tetige iniyorsa o rutin: "start movie mode" -> "movie mode". Kapama
# sarmalayicisi ("turn off X", "stop X") YALNIZ "X off" tetigini arar ve
# acma sarmalayicisi "… off" tetigini hic calistirmaz: "turn off evening
# lights" ("evening lights off" tetigi yoksa) lambalari ACAN rutine asla
# gitmez, cihaz yoluna duser. Tetik sozleri veride (panelden duzenlenir).
RUTIN_DOLGU = INGILIZCE_DOLGU
RUTIN_ACMA_ONLERI = (("turn", "on"), ("switch", "on"), ("start",),
                     ("activate",), ("run",), ("set",), ("enable",))
RUTIN_KAPAMA_ONLERI = (("turn", "off"), ("switch", "off"), ("stop",),
                       ("end",), ("exit",), ("disable",), ("deactivate",))
# "<bas> X on|off": "turn X on", "switch X off", yalniz acmada "X on"
RUTIN_ACMA_BASLARI = (("turn",), ("switch",), ())
RUTIN_KAPAMA_BASLARI = (("turn",), ("switch",))

# --- hava durumu sorusu (bkz. _hava_sorusu) ---
# Cihaz degil, internetten bilgi: sonuc {"tur": "hava", "gun": "bugun" |
# "yarin"}; sunucu cevabi ev/hava.py'den soyler. Yalniz TAM kelime eslesir
# (on-ek yok): "hava" TUR_KOKLERI'nde hava temizleyicinin de kokudur ve
# "havayı aç", "hava temizleyiciyi kapat" temizleyiciye gitmeye devam
# etmeli. Cumlede (1) bir dis hava sozu, (2) bir soru / istek sozu olmali
# ve (3) her kelime asagidaki listelerden biri olmali; olmazsa (ornegin
# "salonun havası nasıl", "hafta sonu hava nasıl", "mont giyeyim mi")
# cumle sohbete duser — orada Claude `hava_durumu` aracini kullanir.
# "dışarı" tek basina hava degildir ("dışarıda ne var", "dışarıda mı"):
# yaninda bir hava kelimesi de (DISARI_HAVA) olmali.
DISARI_SOZLERI = ("dışarısı", "dışarıda", "dışarda")
HAVA_SOZLERI = ("hava", "havalar", "yağmur", "kar", "yağış") + DISARI_SOZLERI
DISARI_HAVA = ("nasıl", "derece", "sıcaklık", "soğuk", "sıcak", "serin",
               "güneşli", "bulutlu", "yağmurlu", "karlı")
HAVA_SORULARI = ("nasıl", "mı", "mi", "mu", "mü", "misin", "kaç", "ne",
                 "nedir", "söyle", "söyler", "durumu", "durumunu",
                 "tahmini")
HAVA_GUNLERI = {"bugün": "bugun", "bugünkü": "bugun", "yarın": "yarin",
                "yarınki": "yarin", "yarının": "yarin"}
HAVA_DOLGU = (
    # zaman (gun icindeki dilim cevapta zaten soylenir)
    "bu", "şu", "an", "şimdi", "sabah", "öğlen", "öğleden", "sonra",
    "akşam", "gece", "için",
    # soru fiilleri ve sifatlar
    "yağacak", "yağar", "yağıyor", "var", "olacak", "olur", "derece",
    "sıcaklık", "soğuk", "sıcak", "serin", "güneşli", "bulutlu",
    "yağmurlu", "karlı",
    # nezaket
    "acaba", "lütfen", "peki", "bakalım")

# iki-kelimelik komut kaliplari: (fiil_koku, isim_koku) -> ADAY listesi
# (EYLEMLER ile ayni sema). Tek basina belirsiz olan bir fiil ("yap"),
# yalniz belirli bir isimle ARDIsIK gectiginde bir eylem anlami
# kazandigi durumlar icin — "kahve" gibi bir isim kokunu EYLEMLER'e tek
# basina eklemek yerine (bkz. yukaridaki not) bu iki-kelime kalibi
# kullanilir. rutin_adlari'nin duz-cumle eslesmesine benzer sekilde,
# eslestir() bunu tek-kelime dongusunden ONCE, ardisik kelime ciftleri
# uzerinde dener; hicbiri tutmazsa normal tek-kelime akisina duser.
# Negasyon korumasi otomatik: "kahve yapma" -> ikinci kelime "yapma",
# "yap" koku ile baslamiyor (kok == kelime esitligi araniyor, on-ek
# degil) bu yuzden kalip tutmaz.
FRAZLAR = {
    ("kahve", "yap"): [("kahve_yap", False, "kahve")],
}

# tur adi -> metinde onu cagristiran kelime kokleri (on-ek eslesmesi:
# "ışıkları" -> "ışık"). Kokler indirme sonrasi kucuk harflidir.
TUR_KOKLERI = {
    "isik": ("ışık", "ışığ", "lamba"),
    "klima": ("klima",),
    "soundbar": ("ses", "soundbar", "hoparlör"),
    "tv": ("televizyon", "tv"),
    "supurge": ("süpürge",),
    "temizleyici": ("temizleyici", "hava"),
    "kahve": ("kahve",),
}


def _kelimelere_ayir(metin):
    kelimeler, gecici = [], []
    for harf in metin:
        if harf.isalpha() or harf.isdigit():
            gecici.append(harf)
        elif gecici:
            kelimeler.append("".join(gecici))
            gecici = []
    if gecici:
        kelimeler.append("".join(gecici))
    return kelimeler


def _indir(metin):
    return metin.translate(_TR_INDIR).lower()


def _fiilleri_indir(kelimeler):
    """Gunluk fiil bicimlerini taban fiile indirir (bkz. GUNLUK_BICIMLER,
    RICA_BICIMLERI): "kapatsana" -> "kapat"; "kısar mısın" -> "kıs" (iki
    kelime olur). Listede olmayan kelime ve ardindan "mı" gelen bicim
    ("kapansın mı") oldugu gibi kalir."""
    sonuc, i = [], 0
    while i < len(kelimeler):
        kelime = kelimeler[i]
        sonraki = kelimeler[i + 1] if i + 1 < len(kelimeler) else None
        if kelime in _RICA_TABANI and sonraki in SORU_EKLERI:
            sonuc.append(_RICA_TABANI[kelime])
            i += 2
            continue
        if sonraki not in SORU_PARCACIKLARI:
            kelime = _BICIM_TABANI.get(kelime, kelime)
        sonuc.append(kelime)
        i += 1
    return sonuc


def _ad_eslesmesi(kelimeler, ad):
    """Cihaz adinin/takma adinin TUM kelimeleri metinde on-ek olarak varsa
    eslesen metin kelimelerinin sira numaralari (kume), yoksa None.

    "salon ışığı" -> ["salon", "ışığı"]; metindeki "salon" ve "ışığını"
    ikisini de on-ek iliskisiyle karsilar ("ışığı" on-eki "ışığın"i tutmaz
    ama "ışığını" kelimesi "ışığı" ile baslar -> tutar).

    Ters yon (ad kelimesi metin kelimesiyle baslar) yalniz 3+ harfli metin
    kelimeleri icin gecerli: STT'nin urettigi "t" gibi tek harfler yoksa
    "t aç" komutu televizyonu acardi (gercek fiziksel yan etki).
    """
    ad_kelimeleri = _kelimelere_ayir(_indir(ad))
    if not ad_kelimeleri:
        return None
    eslesen = set()
    for a in ad_kelimeleri:
        bulunan = {i for i, k in enumerate(kelimeler)
                   if _ad_kelimesi_mi(k, a)}
        if not bulunan:
            return None
        eslesen |= bulunan
    return eslesen


def _ad_kelimesi_mi(kelime, ad_kelimesi):
    return (any(kelime.startswith(v) for v in _yumusamalar(ad_kelimesi))
            or (len(kelime) >= 3 and ad_kelimesi.startswith(kelime)))


def _ad_gecer(kelimeler, ad):
    return _ad_eslesmesi(kelimeler, ad) is not None


_YUMUSAMA = {"k": "ğ", "p": "b", "ç": "c", "t": "d"}


def _yumusamalar(kelime):
    """Kelimenin kendisi + unsuz yumusamali govdesi: "ışık" -> "ışığ"
    ("sol ışık" takma adi "sol ışığı kapat" cumlesini tutsun; tutmazsa
    komut ad yerine TUR uzerinden eslesir ve BUTUN isiklara gider)."""
    if len(kelime) >= 3 and kelime[-1] in _YUMUSAMA:
        return (kelime, kelime[:-1] + _YUMUSAMA[kelime[-1]])
    return (kelime,)


def _turdekiler(cihazlar, tek_tur):
    """tek_tur tek bir tur adi ya da oncelik sirali demet olabilir
    (("soundbar", "tv"): soundbar varsa o, yoksa TV). Ilk dolu tur doner."""
    turler = (tek_tur,) if isinstance(tek_tur, str) else tuple(tek_tur or ())
    for tur in turler:
        bulunan = [kimlik for kimlik, c in cihazlar.items()
                   if c["tur"] == tur]
        if bulunan:
            return bulunan
    return []


def _ses_komutu_mu(kelime, kelimeler, cihazlar):
    return (kelime in SES_EYLEMLERI
            and any(k.startswith(SES_KOKU) for k in kelimeler)
            and not any(c["tur"] == "soundbar" for c in cihazlar.values()))


def _cihaz_adlari(cihaz):
    return [cihaz["ad"]] + list(cihaz["takma_adlar"])


def _adla_bul(kelimeler, cihazlar):
    """Adi/takma adi cumlede gecen cihazlar.

    Daha OZEL ad kazanir: bir cihazin eslesen kelimeleri baska bir
    cihazinkilerin gercek alt kumesiyse o cihaz dusurulur. "TV solu ışığını
    kapat" hem lambayi hem ("tv" takma adiyla) televizyonu tutuyordu ve
    ikisini birden kapatiyordu; lambanin adi "tv"yi de kapsadigi icin artik
    yalniz lamba kalir.
    """
    eslesen = {}
    for kimlik, c in cihazlar.items():
        kumeler = [k for k in (_ad_eslesmesi(kelimeler, ad)
                               for ad in _cihaz_adlari(c)) if k]
        if kumeler:
            eslesen[kimlik] = set().union(*kumeler)
    return [kimlik for kimlik, kume in eslesen.items()
            if not any(kume < diger for diger in eslesen.values())]


def _turle_bul(kelimeler, cihazlar):
    """Tur kelimesi ("ışıkları") cumlede gecen cihazlar (+ oda daraltmasi)."""
    turdan = []
    for kimlik, c in cihazlar.items():
        kokler = TUR_KOKLERI.get(c["tur"], ())
        if any(k.startswith(kok) for k in kelimeler for kok in kokler):
            turdan.append(kimlik)
    if not turdan:
        return []
    odali = [kimlik for kimlik in turdan
             if any(k.startswith(_indir(cihazlar[kimlik]["oda"]))
                    for k in kelimeler)]
    odada_gecen_var = any(
        any(k.startswith(_indir(c["oda"])) for k in kelimeler)
        for c in cihazlar.values())
    return odali if (odali and odada_gecen_var) else turdan


def _hedef_bul(kelimeler, cihazlar, tek_tur):
    # 1) cihaz adi / takma adi  2) tur kelimesi (+ varsa oda daraltmasi)
    # 3) eylemin tek-tur kisiti ("sesi kis" gibi hedefsiz cumleler)
    return (_adla_bul(kelimeler, cihazlar)
            or _turle_bul(kelimeler, cihazlar)
            or _turdekiler(cihazlar, tek_tur))


def _isik_eylemi(kelimeler):
    """Cumledeki isik eylemi: (eylem, deger, eyleme ait kelime siralari,
    renk degeri kelimesinin sirasi | None) ya da None.

    Hedefe bakmaz; yalniz "ne isteniyor". Renk kelimesi fiilin HEMEN
    onunde olmali ("mavi yap"): "sarı lambayı yap" renk komutu degildir.
    """
    for i in range(len(kelimeler) - 1):
        kelime, sonraki = kelimeler[i], kelimeler[i + 1]
        if sonraki not in RENK_FIILLERI:
            continue
        if kelime in BEYAZ:
            ait, kelvin = {i, i + 1}, NOTR_BEYAZ_KELVIN
            if i > 0 and kelimeler[i - 1] in BEYAZ_KELVIN:
                ait.add(i - 1)
                kelvin = BEYAZ_KELVIN[kelimeler[i - 1]]
            return "renk_sicakligi", kelvin, ait, None
        if kelime in _RENK_BICIMLERI:
            return "renk", _RENK_BICIMLERI[kelime], {i, i + 1}, i
    parlaklik_sozu = {i for i, k in enumerate(kelimeler)
                      if k.startswith(PARLAKLIK_KOKU)}
    sayilar = [i for i, k in enumerate(kelimeler) if k.isdigit()]
    if sayilar:
        # "yüzde 30 yap" / "parlaklığını 50'ye getir": tek sayi + ayar fiili.
        # "yüzde 30 kıs" (30'a mi, 30 kadar mi?) belirsiz -> eslesmez.
        fiiller = {i for i, k in enumerate(kelimeler)
                   if k in SES_AYAR_FIILLERI}
        deger = int(kelimeler[sayilar[0]])
        if len(sayilar) != 1 or not fiiller or not 1 <= deger <= 100:
            return None
        yuzde = {i for i, k in enumerate(kelimeler) if k == YUZDE}
        return ("parlaklik", deger,
                {sayilar[0]} | fiiller | yuzde | parlaklik_sozu, None)
    adimlar, ait = set(), set(parlaklik_sozu)
    for i in range(len(kelimeler) - 1):
        cift = (kelimeler[i], kelimeler[i + 1])
        if cift in ISIK_ADIM_KALIPLARI:
            adimlar.add(ISIK_ADIM_KALIPLARI[cift])
            ait |= {i, i + 1}
    for i, kelime in enumerate(kelimeler):
        if kelime in ISIK_KIS_FIILLERI:
            adimlar.add("parlaklik_kis")
            ait.add(i)
        elif kelime in ISIK_YUKSELT_FIILLERI:
            adimlar.add("parlaklik_yukselt")
            ait.add(i)
        elif kelime in ISIK_ANAHTAR_FIILLERI:
            adimlar.add(ISIK_ANAHTAR_FIILLERI[kelime])
            ait.add(i)
    if len(adimlar) != 1:
        return None  # fiil yok, ya da celisen iki istek (kis + yukselt / yak)
    return adimlar.pop(), None, ait, None


def _isik_komutu(kelimeler, cihazlar):
    """Isik parlaklik/renk komutu; emin degilse None (cumle LLM'e duser).

    Uc sart birden: (1) taninan bir isik eylemi, (2) ACIK hedef — adi gecen
    lamba(lar) ya da "ışık/lamba" kelimesi (o zaman butun lambalar) — ve
    hedeflerin hepsi isik, (3) cumlede aciklanamayan kelime yok. (3) sayesinde
    "koridor ışığını kıs" (taninmayan lamba adi) butun lambalara gitmez,
    "Iris'i değil Mirror'ı kıs" eslesmez. "ses" gecen cumle hic isik komutu
    olmaz ("sesi 15 yap" TV sesidir).
    """
    if any(k.startswith(SES_KOKU) for k in kelimeler):
        return None
    bulunan = _isik_eylemi(kelimeler)
    if bulunan is None:
        return None
    eylem, deger, ait, renk_sirasi = bulunan
    # Renk DEGERI olan kelime ad aramasina girmez: "lambaları sarı yap"
    # "sarı lamba" takma adli tek lambaya degil butun lambalara gider.
    ad_kelimeleri = [k for i, k in enumerate(kelimeler) if i != renk_sirasi]
    hedefler = _adla_bul(ad_kelimeleri, cihazlar)
    adla = bool(hedefler)
    if not adla:
        hedefler = _turle_bul(ad_kelimeleri, cihazlar)
    if not hedefler or any(cihazlar[h]["tur"] != ISIK_TURU for h in hedefler):
        return None
    odalar = [_indir(cihazlar[h]["oda"]) for h in hedefler]
    adlar = [a for h in hedefler if adla
             for ad in _cihaz_adlari(cihazlar[h])
             for a in _kelimelere_ayir(_indir(ad))]
    for i, kelime in enumerate(kelimeler):
        if i in ait or kelime in ISIK_DOLGU:
            continue
        if kelime.isdigit():
            return None
        if (len(kelime) <= 2
                or any(kelime.startswith(k) for k in TUR_KOKLERI[ISIK_TURU])
                or any(oda and kelime.startswith(oda) for oda in odalar)
                or any(_ad_kelimesi_mi(kelime, a) for a in adlar)):
            continue
        return None
    return {"tur": "eylem", "cihazlar": sorted(hedefler),
            "eylem": eylem, "deger": deger}


def _acik_hedefler(kelimeler, cihazlar, tur, ait, dolgu, varsayilan=()):
    """`tur` turunden, cumlede ACIKCA anilan cihazlar (adi gecen ya da tur
    kelimesiyle hepsi); kosullar tutmuyorsa None.

    Isik yolundaki uc sartin ikisi: hedef acik ve hepsi `tur` turunden;
    eyleme ait olmayan (`ait`) her kelime dolgu, kisa ek, tur kelimesi, oda
    ya da cihaz adi olmali. Aciklanamayan kelime ya da sayi varsa None.
    `varsayilan`: ad / tur gecmiyorsa hedef sayilacak cihazlar — yalniz
    hedefi baska bir kelimeyle zaten belli cumle icin ("filmi durdur" -> TV).
    """
    hedefler = _adla_bul(kelimeler, cihazlar)
    adla = bool(hedefler)
    if not adla:
        hedefler = _turle_bul(kelimeler, cihazlar) or list(varsayilan)
    if not hedefler or any(cihazlar[h]["tur"] != tur for h in hedefler):
        return None
    odalar = [_indir(cihazlar[h]["oda"]) for h in hedefler]
    adlar = [a for h in hedefler if adla
             for ad in _cihaz_adlari(cihazlar[h])
             for a in _kelimelere_ayir(_indir(ad))]
    for i, kelime in enumerate(kelimeler):
        if i in ait or kelime in dolgu:
            continue
        if kelime.isdigit():
            return None
        if (len(kelime) <= 2
                or any(kelime.startswith(k) for k in TUR_KOKLERI[tur])
                or any(oda and kelime.startswith(oda) for oda in odalar)
                or any(_ad_kelimesi_mi(kelime, a) for a in adlar)):
            continue
        return None
    return sorted(hedefler)


def _supurge_komutu(kelimeler, cihazlar):
    """ "süpürgeyi başlat / duraklat / durdur / şarja gönder"; emin degilse
    None. Supurge cumlede anilmadan hicbir sey eslesmez ("müziği durdur")."""
    eylemler, ait = set(), set()
    for i, kelime in enumerate(kelimeler):
        if kelime in SUPURGE_FIILLERI:
            eylemler.add(SUPURGE_FIILLERI[kelime])
            ait.add(i)
    for i in range(len(kelimeler) - 1):
        cift = (kelimeler[i], kelimeler[i + 1])
        if cift in SUPURGE_CIFTLERI:
            eylemler.add(SUPURGE_CIFTLERI[cift])
            ait |= {i, i + 1}
        elif (cift[0] in SUPURGE_DONUS_YERLERI
              and cift[1] in SUPURGE_DONUS_FIILLERI):
            eylemler.add("sarja_gonder")
            ait |= {i, i + 1}
    if len(eylemler) != 1:
        return None  # fiil yok, ya da celisen iki istek ("başlat ... durdur")
    hedefler = _acik_hedefler(kelimeler, cihazlar, SUPURGE_TURU, ait,
                              SUPURGE_DOLGU)
    if not hedefler:
        return None
    return {"tur": "eylem", "cihazlar": hedefler,
            "eylem": eylemler.pop(), "deger": None}


def _supurge_odalari(cihazlar):
    """Oda listesi kayitli TEK supurge -> (kimlik, [oda adi]); yoksa (None,
    [])."""
    odali = [(kimlik, list(c["odalar"])) for kimlik, c in cihazlar.items()
             if c["tur"] == SUPURGE_TURU and isinstance(c.get("odalar"), dict)
             and c["odalar"]]
    return odali[0] if len(odali) == 1 else (None, [])


def _supurge_sozu(kelime, cihaz):
    """Kelime supurgenin kendisini mi aniyor (tur koku ya da adi)."""
    return (any(kelime.startswith(k) for k in TUR_KOKLERI[SUPURGE_TURU])
            or any(_ad_kelimesi_mi(kelime, a)
                   for ad in _cihaz_adlari(cihaz)
                   for a in _kelimelere_ayir(_indir(ad))))


def _oda_temizligi(kelimeler, cihazlar):
    """ "mutfağı süpür", "salonu ve mutfağı temizle", "süpürge banyoyu
    süpürsün" -> oda_temizle. Oda adi TANINMAYAN "süpür" cumlesi ("balkonu
    süpür") ESLESMEZ doner: genel yolda tam temizlik baslatmasin."""
    fiiller = {i for i, k in enumerate(kelimeler)
               if k in SUPURGE_ODA_FIILLERI}
    kimlik, odalar = _supurge_odalari(cihazlar)
    if len(fiiller) != 1 or kimlik is None:
        return None
    bulunan, ait = [], set(fiiller)
    for oda in odalar:
        eslesen = _ad_eslesmesi(kelimeler, oda)
        if eslesen and not eslesen & ait:
            bulunan.append((min(eslesen), oda))
            ait |= eslesen
    kalan = [k for i, k in enumerate(kelimeler)
             if i not in ait and k not in SUPURGE_ODA_DOLGU
             and len(k) > 2 and not _supurge_sozu(k, cihazlar[kimlik])]
    supur = kelimeler[min(fiiller)] in ("süpür", "süpürsün")
    if bulunan and not kalan:
        return {"tur": "eylem", "cihazlar": [kimlik], "eylem": "oda_temizle",
                "deger": ", ".join(oda for _, oda in sorted(bulunan))}
    if supur and (bulunan or any(k not in SUPURGE_HER_YER for k in kalan)):
        return ESLESMEZ     # taninmayan oda / fazladan soz: tam temizlik YOK
    return None


def _supurge_ek_komutu(kelimeler, cihazlar):
    """Supurgenin durum sorusu, oda temizligi, emis gucu, sesi ve istasyon
    isleri. _supurge_komutu'ndan ve genel "süpür" yolundan ONCE denenir."""
    sonuc = _oda_temizligi(kelimeler, cihazlar)
    if sonuc is not None:
        return sonuc
    eylem, deger, ait = None, None, set()
    sayilar = [i for i, k in enumerate(kelimeler) if k.isdigit()]
    fiiller = {i for i, k in enumerate(kelimeler) if k in MOD_FIILLERI}
    emisler = {i: SUPURGE_EMIS[k] for i, k in enumerate(kelimeler)
               if k in SUPURGE_EMIS}
    for i in range(len(kelimeler) - 1):
        if (kelimeler[i], kelimeler[i + 1]) in SUPURGE_DURUM_CIFTLERI:
            eylem, ait = "ozet", {i, i + 1}
    if eylem is None and len(sayilar) == 1 and any(
            k.startswith(SES_KOKU) for k in kelimeler):
        # "süpürgenin sesini 40 yap"
        ayar = {i for i, k in enumerate(kelimeler) if k in SES_AYAR_FIILLERI}
        if ayar:
            eylem, deger = "ses", int(kelimeler[sayilar[0]])
            ait = ayar | set(sayilar) | {
                i for i, k in enumerate(kelimeler) if k.startswith(SES_KOKU)}
    if eylem is None and len(set(emisler.values())) == 1 and fiiller:
        # "süpürgeyi sessize al", "süpürgenin emişini turbo yap"
        eylem, deger = "emis", emisler[min(emisler)]
        ait = set(emisler) | fiiller | {
            i for i, k in enumerate(kelimeler)
            if k in MOD_SOZLERI or k in SUPURGE_EMIS_SOZLERI}
    if eylem is None:
        for kok, fiil_listesi, ad in SUPURGE_ISTASYON:
            isim = {i for i, k in enumerate(kelimeler) if k.startswith(kok)}
            fiil = {i for i, k in enumerate(kelimeler) if k in fiil_listesi}
            if isim and fiil:
                eylem, ait = ad, isim | fiil
    if eylem is None:
        bul = {i for i, k in enumerate(kelimeler) if k in SUPURGE_BUL}
        if len(bul) == 1:
            eylem, ait = "bul", bul
    if eylem is None or (sayilar and eylem != "ses"):
        return None
    hedefler = _acik_hedefler(kelimeler, cihazlar, SUPURGE_TURU, ait,
                              SUPURGE_DOLGU)
    if not hedefler:
        return None
    return {"tur": "eylem", "cihazlar": hedefler, "eylem": eylem,
            "deger": deger}


def _temizleyici_komutu(kelimeler, cihazlar):
    """Hava temizleyici modu ("uyku moduna al", "otomatiğe al") ve fan hizi
    ("fan hızını 2 yap"). Emin degilse None. ESLESMEZ = cumle genel yola
    da dusmesin: karsiligi olmayan mod cumlesi ("uyku modunu kapat") ve
    yerlestirilemeyen fan/hiz + sayi cumlesi (klima sicakligi sanilmasin)."""
    modlar = {i: TEMIZLEYICI_MODLARI[k] for i, k in enumerate(kelimeler)
              if k in TEMIZLEYICI_MODLARI}
    mod_sozu = {i for i, k in enumerate(kelimeler) if k in MOD_SOZLERI}
    hiz_sozu = {i for i, k in enumerate(kelimeler)
                if k.startswith(FAN_KOKU) or k.startswith(HIZ_KOKU)}
    sayilar = [i for i, k in enumerate(kelimeler) if k.isdigit()]
    if sayilar:
        if not hiz_sozu:
            return None
        # "fan hızını 2 yap": hiz sozu + TEK sayi + ayar fiili + acik
        # temizleyici. Tutmuyorsa ("fan hızını 2 yap" hedefsiz, "klimanın
        # fan hızını 2 yap", "favori hızını 5 yap") ESLESMEZ: genel yolda
        # "yap" + sayi klima SICAKLIGI olurdu (2 -> 16 °C).
        fiiller = {i for i, k in enumerate(kelimeler)
                   if k in SES_AYAR_FIILLERI}
        if modlar or len(sayilar) != 1 or not fiiller:
            return ESLESMEZ
        hedefler = _acik_hedefler(
            kelimeler, cihazlar, TEMIZLEYICI_TURU,
            set(sayilar) | hiz_sozu | fiiller, TEMIZLEYICI_DOLGU)
        if not hedefler:
            return ESLESMEZ
        return {"tur": "eylem", "cihazlar": hedefler, "eylem": "fan_hizi",
                "deger": int(kelimeler[sayilar[0]])}
    if len(set(modlar.values())) != 1:
        return None  # mod kelimesi yok, ya da iki ayri mod
    fiiller = {i for i, k in enumerate(kelimeler) if k in MOD_FIILLERI}
    ac = {i for i, k in enumerate(kelimeler) if k == "aç"}
    kapat = {i for i, k in enumerate(kelimeler) if k == "kapat"}
    ait = set(modlar) | mod_sozu | fiiller | ac | kapat
    if kapat or (ac and not mod_sozu) or not (fiiller or ac):
        # "uyku modunu kapat" (hangi moda donulecek?) burada cozulmez. Mod
        # ACIKCA temizleyiciye soyleniyorsa genel "kapat" yoluna da dusmez.
        if kapat and mod_sozu and _acik_hedefler(
                kelimeler, cihazlar, TEMIZLEYICI_TURU, ait,
                TEMIZLEYICI_DOLGU):
            return ESLESMEZ
        return None
    hedefler = _acik_hedefler(kelimeler, cihazlar, TEMIZLEYICI_TURU, ait,
                              TEMIZLEYICI_DOLGU)
    if not hedefler:
        return None
    return {"tur": "eylem", "cihazlar": hedefler, "eylem": "mod",
            "deger": modlar[min(modlar)]}


def _tv_komutu(kelimeler, cihazlar):
    """ "televizyonu durdur", "filmi devam ettir", "Pause TV" -> TV'de
    duraklat / oynat; emin degilse None. TV (ya da film/dizi/video)
    anilmadan hicbir sey eslesmez ("müziği durdur", "durdur")."""
    if any(k in SORU_PARCACIKLARI for k in kelimeler):
        return None  # "televizyon devam etsin mi": soru (rica zaten indi)
    ingilizce = TV_INGILIZCE.get(tuple(kelimeler))
    if ingilizce:
        eylemler, ait = {ingilizce}, {0}
    else:
        eylemler, ait = set(), set()
        for i, kelime in enumerate(kelimeler):
            if kelime in TV_FIILLERI:
                eylemler.add(TV_FIILLERI[kelime])
                ait.add(i)
        for i in range(len(kelimeler) - 1):
            cift = (kelimeler[i], kelimeler[i + 1])
            if cift in TV_CIFTLERI:
                eylemler.add(TV_CIFTLERI[cift])
                ait |= {i, i + 1}
    if len(eylemler) != 1:
        return None  # fiil yok, ya da celisen iki istek ("durdur ... başlat")
    oynatilan = {i for i, k in enumerate(kelimeler) if k in TV_OYNATILANLAR}
    hedefler = _acik_hedefler(
        kelimeler, cihazlar, TV_TURU, ait | oynatilan, TV_DOLGU,
        _turdekiler(cihazlar, TV_TURU) if oynatilan else ())
    if not hedefler:
        return None
    return {"tur": "eylem", "cihazlar": hedefler, "eylem": eylemler.pop(),
            "deger": None}


def _tam_ad_mi(hedef, cihazlar):
    """hedef kelimeleri bir cihazin ad / takma adinin BUTUN kelimeleri mi
    (sirayla; her kelime ad kelimesiyle baslar, ek alabilir). Ters on-ek
    yok: "air" -> "airis", "sound" -> "soundbar" tutmaz."""
    for c in cihazlar.values():
        for ad in _cihaz_adlari(c):
            ad_kelimeleri = _kelimelere_ayir(_indir(ad))
            if len(ad_kelimeleri) == len(hedef) and all(
                    any(k.startswith(v) for v in _yumusamalar(a))
                    for k, a in zip(hedef, ad_kelimeleri)):
                return True
    return False


def _ingilizce_hedef(hedef, cihazlar):
    """Ingilizce hedefin Turkce kelimeleri: tur sozu ("lights" ->
    "ışıkları") ya da tek bir cihazin tam adi (oldugu gibi); yoksa None."""
    tur_sozu = INGILIZCE_TURLER.get(tuple(hedef))
    if tur_sozu:
        return [tur_sozu]
    if hedef and _tam_ad_mi(hedef, cihazlar):
        return list(hedef)
    return None


def _ingilizce_ac_kapat(kalan, cihazlar):
    """ "turn off the lights" -> (["ışıkları", "kapat"], ("kapat",))."""
    if len(kalan) < 3 or kalan[0] not in INGILIZCE_ANAHTAR_FIILLERI:
        return None
    bas, son = kalan[1] in INGILIZCE_YONLER, kalan[-1] in INGILIZCE_YONLER
    if bas == son:
        return None     # yon yok ("turn down yellow") ya da iki yon
    yon, hedef = (kalan[1], kalan[2:]) if bas else (kalan[-1], kalan[1:-1])
    turkce = _ingilizce_hedef(hedef, cihazlar)
    if turkce is None:
        return None
    fiil = INGILIZCE_YONLER[yon]
    return turkce + [fiil], INGILIZCE_YON_EYLEMLERI[fiil]


def _ingilizce_ses(kalan, cihazlar):
    """ "volume up on the tv" -> (["televizyonun", "sesini", "yükselt"],
    ("ses_yukselt",)); "volume 20" -> (["sesi", "20", "yap"], ("ses",))."""
    tv = False
    if (len(kalan) >= 3 and kalan[-2] == "on"
            and kalan[-1] in INGILIZCE_TV_SOZLERI):
        kalan, tv = kalan[:-2], True            # "… on the tv"
    elif (len(kalan) >= 2 and kalan[0] in INGILIZCE_TV_SOZLERI
            and kalan[1] == "volume"):
        kalan, tv = kalan[1:], True             # "tv volume …"
    elif (len(kalan) == 2 and kalan[0] in INGILIZCE_SES_HEDEFLI
            and kalan[1] in INGILIZCE_TV_SOZLERI):
        kalan, tv = kalan[:1], True             # "mute the tv"
    sayi = kalan[-1] if kalan and kalan[-1].isdigit() else None
    kalip = tuple(kalan[:-1]) + ("N",) if sayi else tuple(kalan)
    fiil = INGILIZCE_SES.get(kalip)
    if fiil is None:
        return None
    turkce = ((["televizyonun", "sesini"] if tv else ["sesi"])
              + ([sayi] if sayi else []) + [fiil])
    return turkce, INGILIZCE_SES_EYLEMLERI[fiil]


def _ingilizce_parlaklik(kalan, cihazlar):
    """ "dim the lights" -> (["ışıkları", "kıs"], ("parlaklik_kis",));
    "set yellow to 30 percent" -> (["yellow", "yüzde", "30", "yap"], …)."""
    if len(kalan) >= 2 and kalan[0] in INGILIZCE_PARLAKLIK:
        fiil, hedef, sonu = INGILIZCE_PARLAKLIK[kalan[0]], kalan[1:], []
    else:
        cekirdek = kalan[:-1] if kalan and kalan[-1] == "percent" else kalan
        if len(cekirdek) < 3 or not (cekirdek[-1].isdigit()
                                     and cekirdek[-2] == "to"):
            return None
        bas = 1 if cekirdek[0] == "set" else 0
        fiil, hedef = "yap", cekirdek[bas:-2]
        sonu = ["yüzde", cekirdek[-1]]
    turkce = _ingilizce_hedef(hedef, cihazlar)
    if turkce is None:
        return None
    return turkce + sonu + [fiil], INGILIZCE_PARLAKLIK_EYLEMLERI[fiil]


def _ingilizce_cevir(kelimeler, cihazlar):
    """Ingilizce cihaz kalibinin Turkce karsiligi ve kabul edilen eylem
    adlari: "turn off the lights" -> (["ışıkları", "kapat"], ("kapat",));
    kalip degilse None (bkz. INGILIZCE_DOLGU)."""
    kalan = [k for k in kelimeler if k not in INGILIZCE_DOLGU]
    for yol in (_ingilizce_ses, _ingilizce_parlaklik, _ingilizce_ac_kapat):
        sonuc = yol(kalan, cihazlar)
        if sonuc is not None:
            return sonuc
    return None


def _bitisik(kelimeler, dolgu=()):
    """Bosluk duyarsiz karsilastirma anahtari: "good night" = "goodnight"."""
    return "".join(k for k in kelimeler if k not in dolgu)


def _sarmalayici_cekirdekleri(sade):
    """Dolgusuz cumleden (acma cekirdekleri, kapama cekirdekleri). Kapama
    bicimindeki cumle acma cekirdegi uretmez ("turn off X on" gibi)."""
    def onlerden(onler):
        return [sade[len(on):] for on in onler
                if len(sade) > len(on) and tuple(sade[:len(on)]) == on]

    def sonlardan(baslar, son):
        if not sade or sade[-1] != son:
            return []
        return [sade[len(bas):-1] for bas in baslar
                if len(sade) > len(bas) + 1
                and tuple(sade[:len(bas)]) == bas]
    kapama = (onlerden(RUTIN_KAPAMA_ONLERI)
              + sonlardan(RUTIN_KAPAMA_BASLARI, "off"))
    if kapama:
        return [], kapama
    return (onlerden(RUTIN_ACMA_ONLERI)
            + sonlardan(RUTIN_ACMA_BASLARI, "on")), []


def _rutin_bul(kelimeler, rutin_adlari):
    """Cumlenin rutini (kimlik) ya da None: once TAM tetik (bosluk
    duyarsiz), sonra Ingilizce sarmalayici (bkz. RUTIN_ACMA_ONLERI). Iki
    adim da rutinleri verilen sirayla dener (sunucu `ozel`leri basa alir)."""
    tetikler = [(kimlik, _kelimelere_ayir(_indir(tetik)))
                for kimlik, liste in rutin_adlari for tetik in liste]
    duz = _bitisik(kelimeler)
    for kimlik, tetik in tetikler:
        if tetik and _bitisik(tetik) == duz:
            return kimlik
    acma, kapama = _sarmalayici_cekirdekleri(
        [k for k in kelimeler if k not in RUTIN_DOLGU])
    acma = {_bitisik(c) for c in acma} - {""}
    kapama = {_bitisik(c) + "off" for c in kapama if _bitisik(c)}
    for kimlik, tetik in tetikler:
        sade = [k for k in tetik if k not in RUTIN_DOLGU]
        if not sade:
            continue
        anahtar, kapama_tetigi = _bitisik(sade), sade[-1] == "off"
        if (anahtar in kapama if kapama_tetigi else anahtar in acma):
            return kimlik
    return None


def _hava_sorusu(kelimeler):
    """ "yarın hava nasıl", "yağmur yağacak mı", "dışarısı kaç derece" ->
    {"tur": "hava", "gun": ...}; emin degilse None (bkz. HAVA_SOZLERI)."""
    capalar = {k for k in kelimeler if k in HAVA_SOZLERI}
    if not (capalar and any(k in HAVA_SORULARI for k in kelimeler)):
        return None
    if (capalar <= set(DISARI_SOZLERI)
            and not any(k in DISARI_HAVA for k in kelimeler)):
        return None     # "dışarıda ne var": dis mekan, hava sorusu degil
    gunler = {HAVA_GUNLERI[k] for k in kelimeler if k in HAVA_GUNLERI}
    if len(gunler) > 1:
        return None     # "bugün ve yarın": iki gun -> sohbet (arac ikisini verir)
    taninan = (HAVA_SOZLERI + HAVA_SORULARI + HAVA_DOLGU
               + tuple(HAVA_GUNLERI))
    if any(k not in taninan for k in kelimeler):
        return None
    return {"tur": "hava", "gun": gunler.pop() if gunler else "bugun"}


def _cihaz_komutu(kelimeler, cihazlar):
    """Taban fiile indirilmis (Turkce) kelimelerden cihaz eylemi ya da None
    (bkz. dosya basindaki sira)."""
    # iki-kelimelik kaliplar tek-kelime dongusunden once denenir: ardisik
    # kelime ciftleri TAM esitlikle karsilastirilir (on-ek degil), bu
    # yuzden "kahve yapma" gibi olumsuz formlar kalibi tutturamaz.
    for i in range(len(kelimeler) - 1):
        cift = (kelimeler[i], kelimeler[i + 1])
        if cift not in FRAZLAR:
            continue
        for eylem, deger_ister, tek_tur in FRAZLAR[cift]:
            deger = None
            if deger_ister:
                sayilar = [k for k in kelimeler if k.isdigit()]
                if not sayilar:
                    continue
                deger = int(sayilar[0])
            # tek_tur varsa dogrudan o tura sabitlenir: cumlede baska bir
            # cihaz adi/turu gecse bile _hedef_bul'un genel adim/tur
            # taramasina dusulmez (bkz. dosya basindaki not, satir 19-25) —
            # iki-kelimelik fraz zaten kendi hedefini adlandiriyor ("kahve
            # yap"), cumle-geneli tarama sadece capraz eslesme riski katar.
            hedefler = (_turdekiler(cihazlar, tek_tur) if tek_tur
                        else _hedef_bul(kelimeler, cihazlar, tek_tur))
            if not hedefler:
                return None
            return {"tur": "eylem", "cihazlar": sorted(hedefler),
                    "eylem": eylem, "deger": deger}
    sayilar = [k for k in kelimeler if k.isdigit()]
    if (sayilar and any(k.startswith(SES_KOKU) for k in kelimeler)
            and any(k in SES_AYAR_FIILLERI for k in kelimeler)):
        hedefler = [h for h in _hedef_bul(kelimeler, cihazlar, SES_TURLERI)
                    if cihazlar[h]["tur"] in SES_TURLERI]
        if hedefler:
            return {"tur": "eylem", "cihazlar": sorted(hedefler),
                    "eylem": "ses", "deger": int(sayilar[0])}
    isik_komutu = _isik_komutu(kelimeler, cihazlar)
    if isik_komutu:
        return isik_komutu
    for ozel_yol in (_supurge_ek_komutu, _supurge_komutu,
                     _temizleyici_komutu, _tv_komutu):
        sonuc = ozel_yol(kelimeler, cihazlar)
        if sonuc is ESLESMEZ:
            return None
        if sonuc:
            return sonuc
    for kelime in kelimeler:
        if kelime not in EYLEMLER:
            continue  # TAM kelime sarti: "açma" burada takilmaz — olumsuzlama bedava
        adaylar = EYLEMLER[kelime]
        if _ses_komutu_mu(kelime, kelimeler, cihazlar):
            adaylar = [(SES_EYLEMLERI[kelime], False, "tv")]
        for eylem, deger_ister, tek_tur in adaylar:
            deger = None
            if deger_ister:
                sayilar = [k for k in kelimeler if k.isdigit()]
                if not sayilar:
                    continue  # bu aday sayi ister ama yok — sirdaki adaya gec
                deger = int(sayilar[0])
            hedefler = _hedef_bul(kelimeler, cihazlar, tek_tur)
            if tek_tur:
                # Tur kisitli eylem yalniz kendi turune gider ("televizyonu
                # 15 yap" klima sicakligi degildir; isik yolunun
                # aciklayamadigi "ışıkları iyice kıs" ses kisma degildir
                # -> eslesmez, sohbete duser).
                turler = (tek_tur,) if isinstance(tek_tur, str) else tek_tur
                hedefler = [h for h in hedefler if cihazlar[h]["tur"] in turler]
                if not hedefler:
                    continue
            if not hedefler:
                return None
            return {"tur": "eylem", "cihazlar": sorted(hedefler),
                    "eylem": eylem, "deger": deger}
    return None


def eslestir(metin, cihazlar, rutin_adlari=()):
    """Ev komutu cozer; eslesme yoksa None (cumle sohbete duser)."""
    if not metin:
        return None
    kelimeler = _kelimelere_ayir(_indir(metin))
    if not kelimeler or len(kelimeler) > MAKS_KELIME:
        return None
    rutin_kimligi = _rutin_bul(kelimeler, rutin_adlari)
    if rutin_kimligi is not None:
        return {"tur": "rutin", "ad": rutin_kimligi}
    # Hava sorusu cihaz komutlarindan once: cumlenin her kelimesi hava
    # sozlugunden olmak zorunda oldugu icin hicbir cihaz komutunu yutamaz
    # (eylem fiili, cihaz adi gecen cumle burada eslesmez).
    hava = _hava_sorusu(kelimeler)
    if hava is not None:
        return hava
    # Rutin tetigi ve hava sorusu HAM kelimeye bakar (yukarida); MAKS_KELIME
    # de ham kelime sayisidir. Asagidaki her yol taban fiili gorur.
    kelimeler = _fiilleri_indir(kelimeler)
    ingilizce = _ingilizce_cevir(kelimeler, cihazlar)
    if ingilizce is None:
        return _cihaz_komutu(kelimeler, cihazlar)
    # Ingilizce kalip Turkce karsiligi gibi cozulur ("turn on yellow" ->
    # "yellow aç"); kalibin ailesinden olmayan sonuc sohbete duser.
    turkcesi, izinli = ingilizce
    sonuc = _cihaz_komutu(turkcesi, cihazlar)
    return sonuc if sonuc is not None and sonuc["eylem"] in izinli else None
