"""Ev HTTP sunucusu: panel (panel.html) + ev cihazlarinin HTTP API'si.

GET  /cihazlar             kayit ozeti + her cihazin eylem listesi + `panel`
                           (kartin cizim bilgisi, bkz. panel_bilgi.py);
                           adres/token gibi sirlar SIZMAZ
GET  /durum/<kimlik>       cihazin durum()'u, kisa sureli onbellekli
                           (birkac telefon acikken cihaz katlanarak yoklanmaz)
GET  /rutinler             rutin adlari + adimlari; zamanli rutinde `zaman`
                           + `sonraki` (bir sonraki atesleme, epoch sn),
                           kosullu rutinde `kosul` (bkz. rutin.py basligi)
GET  /odalar               odalar: kimlik, ad, krokisi var mi, cihazlari
GET  /kroki/<oda>          odanin krokisi: gorunum, temizlenmis cizim,
                           bolgeler, cihaz yerleri + kayit kimligi eslesmesi
                           (bkz. kroki.py); krokisi yoksa 404
GET  /harita/<kimlik>[/canli|/teshis]  robot supurgenin kendi haritasi
                           (bkz. supurge_harita.py); misafire 404, tani
                           yalniz yonetici; duragan kisim ETag'li
GET  /saglik               SaglikTakibi.durum(): cihaz basina kopuk mu, son
                           hata, en son ne zaman cevap verdi, ne zamandir yok
GET  /onar                 "simdi kontrol et ve onar" turunun durumu + son
                           sonucu (cihaz basina: tamam / kopuk / onarildi ...)
GET  /erisim               bu istegin duzeyi: yonetici | izinli | ev_halki |
                           misafir (+ misafir disindakilere cihazin kayitli
                           adi, yoneticiye ayrica "kilit")
GET  /erisim/cihazlar      YALNIZ bu makineden: izin listesi + paneli son
                           acan (izinsiz) cihazlar. Baskasina 404.
GET  /hava                 hava durumu (ev/hava.py, Open-Meteo): {"bugun",
                           "yarin", "kaynak"} — soylenebilir cumleler; servise
                           ulasilamazsa 503 + tek cumle. Cihaz bilgisi yok,
                           her duzey ayni gorur (ev kapisi ve kilit gecerli)
GET  /                     panel sayfasi (panel.html)
GET  /yeni                 ayni sayfa (eski adres; acik kalmis yer imleri icin)
GET  /manifest.webmanifest ana ekran uygulamasi tarifi (MANIFEST, sabit)
GET  /simge/180.png | /simge/192.png | /simge/512.png
                           ana ekran simgesi (ev/simge/, sabit sozluk
                           SIMGELER; baska ad 404)
GET  /surum                {"panel": "<12 hane>"} — "/"nin verdigi sayfanin
                           parmak izi; acik kalmis panel (ana ekran uygulamasi
                           arka planda eski kodla yasar) degisince kendini
                           yeniler
GET  /menu/<kimlik>        surucunun menu()'su (kahve: icecek listesi +
                           secenek sinirlari); menusu olmayan cihaz 404
GET  /logo/<kimlik>/<uyg>   TV uygulamasinin diskteki logosu (PNG / JPEG;
                           surucunun logo()'su, cihaza gitmez); yoksa 404
POST /isaretci/<kimlik>    TV dokunmatik yuzeyi: {"o": [["m",dx,dy], ["c"],
                           ["s",dx,dy], ["b",TUS], ["t",metin], ["d",n],
                           ["e"]]} sirali paket (surucunun isaretci()'si;
                           eylem degil: rutin / ses goremez, durum onbellegi
                           silinmez). TV kapali: 503 + "kapali": true
POST /eylem/<kimlik>/<ad>  tek cihaz eylemi (govde ops. {"deger": N});
                           eylem deger dondururse yanitta "sonuc".
                           X-Ev-Degisen: 1 ile (yalniz bas-konus turu)
                           yanitta "degisen" de olur (bkz. /komut)
                           Surucunun YALNIZ_EV_AGINDAN eylemleri (kahve
                           icecek/favori) yalniz ev agindaki baska bir
                           cihazdan: Tailscale, vekil, bu makine -> 403
                           (_ev_lanindan; rutin adimi da olamazlar). Ev
                           agi: EV_LANI (virgulle CIDR), yoksa bu makinenin
                           /24'u (erisim.ev_lani_oku / ev_lani_turet)
POST /kapanma/<kimlik>     "N dakika sonra kapat" (ev/kapanma.py): {"dakika":
                           1-720} kurar, {"dakika": 0} iptal eder ->
                           {"tamam", "kapanma": {"sure_dk", "kalan_sn"} |
                           null}. Yalniz `kapat` eylemi olan cihazda; kurmak
                           ev kapisina (503) bagli, iptal degil. Kuruluysa
                           GET /durum yanitinin "durum"unda "kapanma" olur
POST /rutin/<ad>           rutini kosturur: sesli "ozet" + adim adim "adimlar"
                           (her adimda "tamam", "hata"); adimlar olmasa da
                           200 (bkz. "Yanit kodlari")
POST /rutinler             yeni rutin (JSON: baslik, tetik, adimlar) -> 201
POST /rutinler/<ad>        rutini degistirir (ayni govde)
POST /rutinler/<ad>/sil    rutini siler
POST /komut                duz metin -> komut_ev; 404 = sohbete dus.
                           Eslesen komut her zaman 200 + {"cevap"}: hepsi
                           yaptiysa "tamam", bir kismi yapamadiysa "tamam —
                           ama X cevap vermedi", hicbiri yapamadiysa yalniz
                           "X cevap vermedi" (bkz. "Yanit kodlari"). Eylemi
                           olmayan ya da DesteklenmiyorHatasi veren (beyaz
                           ampulde renk) cihaz: "X bunu yapamıyor"
                           (kesin evde degilken yerel cihaz komutu: 200 +
                           "Ev ağında değilim; cihazlara ulaşamam"). Hava
                           sorusu ("yarın hava nasıl") hava cumlesini doner.
                           X-Ev-Degisen: 1 basligiyla (yalniz dinleyicinin
                           bas-konus turu) yanit {"cevap", "degisen": [{
                           "kimlik", "ad", "tur", "ozet"}]} olur: gercekten
                           degisen cihazlar, istegin gorunumunden, yazmadan
                           sonraki kisa degerleriyle ("%80"; ev/degisen.py).
                           Basliksiz yanit ve cihaz trafigi aynen eskisi
POST /komut/dene           /komut'un kuru kosusu (dinleyicinin erken
                           denemesi): ayni govde, ayni kapilar ve gorunum;
                           yalniz eslestirir, HICBIR sey calismaz -> 200
                           {"eslesti": true} ya da 404. Ayri yol: bu yolu
                           bilmeyen eski sunucu 404 doner, calistirmaz.
POST /soz                  bas-konus (uygulama, metin): {"metin": "…"} ya
                           da duz metin -> /komut'un isi, HEP 200 +
                           {"eslesti", "cevap"} (bkz. ev/soz.py)
POST /konus                bas-konus SESLI sohbet (telefon / Mac uygulamasi):
                           govde 16 kHz mono 16 bit WAV, en cok 30 sn ->
                           bu makinedeki dinleyiciye (127.0.0.1:8759) aynen
                           iletilir; yanit {"duyulan", "cevap", "ses" (base64
                           MP3), "degisen" (ops.), ...}. "degisen" telefona
                           gitmeden istegin gorunumuyle yeniden suzulur
                           (_degisen_suz). Yonetici, izinli, ev halki;
                           misafire bilinmeyen yolla ayni 404.
                           Sozlesme: ev/konus.py
POST /onar                 tum cihazlari simdi yoklar, adresi degiseni agda
                           kimliginden bulup kaydi cevirir (ev/onarim.py).
                           Arka planda kosar, hemen 202 doner; sonuc GET
                           /onar'dan okunur. Suren tur varken yenisi baslamaz.
POST /erisim/izin          YALNIZ bu makineden: {"mac", "ad"} -> cihaz izin
                           listesine girer (varsa adi degisir)
POST /erisim/kaldir        YALNIZ bu makineden: {"mac"} -> listeden cikar

Kamera (yalniz kayitta bir kamera varsa; cevap ev/kamera.py'den, sunucuda
tek blok: Istek._kamera). Goren: yalniz her seyi goren gorunum (yonetici,
izinli) ve yalniz panelin kendi sayfasindan gelen istek (kamera.ayni_kaynak);
gorunmeyene bilinmeyen yolla AYNI 404. Kesin evde degilken 503.
GET  /kamera               ozet: durum, ayarlar (kamera.ozet)
GET  /kamera/kare.jpg      tek kare (JPEG)
GET  /kamera/canli.m3u8    canli yayin listesi (HLS; go2rtc'yi baslatir)
GET  /kamera/hls/<parca>   yayin parcasi (?id=<izleyici>&n=<no>)
POST /kamera/anons         {"metin"} -> kameranin hoparlorunden okur
POST /kamera/yayin/kapat   yayini durdurur
POST /kamera/eylem/<ad>    kamera surucusunun eylemi ({"deger"} ops.)

Yanit kodlari (POST /rutin, /komut, /soz): eslesen istek, cihazlarin hepsi
cevap vermese de 200 doner; ne oldugu govdededir (rutinde adim adim
"tamam" / "hata", komutta cumle). Bilerek: istemciler 200 disini "istek
hic islenmedi" sayar — ses koprusu (yazilim/ses/ev_koprusu.py EvKomut) her
HTTP hatasini "eslesme yok" sayip sohbete duser (yarim calismis komutu bir
de sohbete sorardi), uygulama (ios HaalandCore Ev.iste) ve panel
(rutinCalistir) yalniz 200'de "ozet" / "adimlar"i okur, gerisinde adim
sonucu kaybolurdu. Cihaz sonucunu okumak isteyen govdeye bakar.

Port 8757; EV_PORT ortam degiskeniyle degistirilebilir. Ayni makinedeki
komsu portlar: 8758 dinleyicinin muzik kumandasi, 8759 telefon ucu (ikisi de
yalniz 127.0.0.1), 8780 onizleme (ev.panel_demo).

Erisim: varsayilan yalniz bu makine (127.0.0.1). EV_HOST=0.0.0.0 ile ev
agindaki herkese acilir — sifre YOK, ev agina giren herkes cihazlari
yonetir. Istisnasi cihaza gore erisimdir (ev/erisim.py):
  - Her istek yonlendirmeden ONCE, tek yerde (_isle) taninir. Duzey yalniz
    TCP baglantisinin uclarindan cikar (Istek._uclar; karsi uc tek yerden,
    Istek._istemci'den okunur); hicbir baslik duzeyi yukseltmez.
    yonetici = bu makine; izinli = MAC'i izin listesinde; ev_halki = izin
    listesinde "ev_halki" duzeyiyle (`ozel` cihazlar icin misafir gibi,
    sesli sohbet acik, kilitte girer); misafir = geri kalan (MAC'i
    bulunamayan da). Bu makinenin istegi X-Ev-Duzey ile INDIRILEBILIR
    (yalniz indirir; ev/erisim.py DUSURME_BASLIGI).
  - Kapilarin sirasi (_isle): (1) ev kapisi — kesin evde degilken bu
    makine disindaki herkes, izinli de olsa, 403 alir ve hic taninmaz;
    (2) Host / Origin — tutmayan istek de taninmaz, ziyareti yazilmaz;
    (3) erisim duzeyi + kilit kipi; (4) gorunum ve yol.
    "Bu makine" kuralinin tek tanimi erisim.yerel_mi'dir (sunucu.bu_makine
    ona bakar). Vekil basligi tasiyan yerel istek ev kapisindan gecer ama
    yonetici olmaz: misafirdir.
  - cihazlar.json'da "ozel": true tasiyan cihaz misafir icin YOKTUR. Suzme
    tek yerdedir: her istek kendi Gorunum'uyle calisir (_gorunum) ve
    misafirin gorunumunde o cihaz, surucusu, ona dokunan rutinler hic
    bulunmaz — "gizli" ile "boyle bir cihaz yok" ayni kod yolundan, ayni
    yanitla gecer. Gorunum almayi unutan yardimci misafir gorunumuyle
    calisir (_g). Yeni yol ekleyen: kayda yalniz self.g uzerinden bak ve
    tests/test_sunucu_erisim_yollar.py'ye sondasini ekle (eklemezsen o
    test duser).
  - Izin listesi yalniz bu makineden yonetilir; yonetim uclari baskasina
    bilinmeyen yolla ayni 404'u verir. MAC ve adres yalniz GET
    /erisim/cihazlar yanitinda (yoneticiye) gorunur. Yazilan dosyalar
    (yollari sabit, git'e girmez): ev/erisim.json — yalniz yonetici
    istegiyle, icerigi denetlenmis MAC + ad; ev/erisim-gorulen.json —
    paneli acan cihazlar, en sik dakikada bir, istekten yalniz kapali
    listeden bir cihaz turu adi girer (ham User-Agent yazilmaz).
  - EV_ERISIM_KILIT=1: misafire her yol icin tek yanit (403); bu makine,
    izinli ve ev halki cihazlar etkilenmez.
Geri kalan her sey misafire bugunku gibi aciktir. O yuzden:
  - Istek yolundan dosya adi TURETILMEZ. Diskten okunanlar: panel.html
    (sabit yollar: /, /yeni), ana ekran simgeleri (ev/simge/, sabit
    sozluk), oda adlari (odalar.json, sabit), oda krokileri
    (ev/<oda>/<oda>-cihazlar.json + -plan.svg) ve TV logolari (surucunun
    kendi deposundan, uygulama kimligi once listede aranir).
    /kroki/<oda>'daki ad dosya yoluna KONMAZ: sunucunun kendi buldugu
    oda -> klasor sozlugunde aranir, yoksa 404. Kroki dosyalari oldugu gibi
    verilmez (kroki.py izin listesinden gecirir). Statik dosya servisi
    eklenmez.
  - Govdeler GOVDE_SINIRI ile sinirli, soketler zaman asimli.
  - Hata yanitlari yigin izi vermez; surucu mesajlarindan gizli.json
    degerleri ve cihaz adresleri ayiklanir (_temiz).
  - Baska bir sitenin tarayici uzerinden komut gondermesi (Origin) ve
    DNS rebinding (Host) reddedilir (_kapi).
  - Diske YAZILAN tek dosya rutinler.json'dur (panelden rutin duzenleme;
    yolu sabit, istekten turetilmez). Yalniz JSON govde kabul edilir; rutin
    yazilmadan once denetlenir (rutin.dogrula: yalniz bilinen cihaz + eylem,
    deger eylemin cizim bilgisine uygun, boylar sinirli), tetik sozleri
    cihaz komutlarini ve baska rutinleri golgeleyemez (_tetikleri_denetle).
    Rutin kimligi sunucuda basliktan uretilir. Yazma atomiktir, onceki
    surum rutinler.json.yedek'te kalir (rutin.kaydet). kur()'a dosya
    verilmediyse (testler) duzenleme kapalidir.
  - Ev agi denetimi (ev/evagi.py): bu bilgisayar ev aginda oldugu
    dogrulanmadikca (ag gecidinin MAC'i) saglik/onarim yerel cihazlara
    hicbir sey yollamaz; POST /onar da bunu ASAMAZ (istekle "evdeyim"
    denemez; ev agi yeniden yalniz komut satirindan tanitilir). Durum GET
    /onar `ev_agi` alaninda; ag gecidinin adresi/MAC'i hicbir yanitta yok.
  - Bu bilgisayar KESIN ev aginda degilken (denetim: baska_ag / ag_yok —
    baskasinin agindayiz, panelin sifresi yok):
      * istemci kapisi (Istek._ev_kapisi, her istegin ILK denetimi):
        yalniz bu makinenin kendisi cevap alir; baska her istemci her yolda
        ayni 403'u alir (cihaz verisi yok, tur baslamaz, govde atilir).
        Istemci SOKETTEN okunur, basliktan degil.
      * komut kapisi (_evde_degil + _yerel): POST /eylem, POST /komut,
        POST /rutin ve GET /durum yerel cihazlara (kaydinda `adres` olan)
        hicbir sey yollamaz — "Ev ağında değilim; cihazlara ulaşamam".
        Bulut cihazlari calisir; karisik rutinde yerel adimlar atlanir.
    Emin olunamayan durumlarda (okunamadi: evde VPN acik; ogrenilmedi)
    ikisi de ENGELLEMEZ. Denetim en cok 10 sn bayat olabilir.
  - Adres onarimi (POST /onar ve arka plan saglik dongusu) ev/ogrenilen.json
    dosyasini yazar: yolu sabit, icerigi istekten GELMEZ (istek govdesi
    okunup atilir) — yalniz agda kimligi dogrulanmis cihazin adresi ve
    ogrenilen kimlikler. Cihaz adresleri API'de yalniz BURADA gorunur:
    GET /onar sonucundaki `eski_adres` / `yeni_adres` (panel "192.168.1.50 →
    192.168.1.51" diyebilsin diye, bilerek). Kimlikler (MAC, parmak izi,
    cihaz kimligi) hicbir yanitta yer almaz; diger tum yanitlarda adresler
    ayiklanmaya devam eder.
"""
import hashlib
import ipaddress
import json
import os
import socket
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from ev import (ag as ag_, erisim as erisim_, evagi, kayit, kimlik as kimlik_,
                komut_ev, kroki, onarim, panel_bilgi, rutin, saglik, surucu)

from ev import degisen as degisen_
from ev import hava as hava_
from ev import isik
from ev import kapanma as kapanma_
from ev import konus as konus_
from ev import mod as mod_
from ev import soz as soz_
from ev import zamanlayici

KOK = Path(__file__).resolve().parent
PORT = int(os.environ.get("EV_PORT", "8757"))
VARSAYILAN_HOST = "127.0.0.1"

GOVDE_SINIRI = 16 * 1024      # bayt; en buyuk gercek govde birkac yuz bayt
ERISIM_GOVDE_SINIRI = 512     # bayt; /erisim/izin govdesi: bir MAC + bir ad
ATILAN_SINIRI = 1024 * 1024   # bayt; bundan buyuk govde okunmadan reddedilir
ISTEK_ZAMANASIMI_SN = 15      # yarim kalan istek soketi tutmasin
HATA_SINIRI = 500             # karakter; surucu hata metni bundan uzun olmaz
AD_SINIRI = 60                # karakter; hata mesajinda yankilanan ad
ACIK_ALANLAR = ("ad", "oda", "tur", "surucu")  # /cihazlar'da gorunenler
# Bas-konus turunda dinleyici bu basligi ("1") yollar: /komut ve /eylem
# yaniti `degisen` listesini de tasir (ev/degisen.py). Baslik yoksa yanit
# ve cihaz trafigi bugunku gibi. Ayni ad ses/ev_koprusu.py'de.
DEGISEN_BASLIGI = "X-Ev-Degisen"
# Degisen cihazin yazmadan sonraki durumu en cok bu kadar beklenir; gelmezse
# ozet komuttan. Dinleyicinin /komut beklemesinden (5 sn) epey kisa.
DEGISEN_OKUMA_SN = 2.0
SIR_OLMAYANLAR = ACIK_ALANLAR + ("takma_adlar", "kroki", "ozel",
                                 "sabit_uygulamalar", "simge")

KILIT_MESAJI = "bu cihazın panele erişim izni yok"
KILIT_SAYFASI = (
    '<!doctype html><html lang="tr"><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    "<title>Ev</title>"
    '<body style="font-family:system-ui,sans-serif;margin:3rem 1.5rem;'
    'max-width:28rem"><h1 style="font-size:1.3rem">Bu cihazın izni yok</h1>'
    "<p>Bu ev paneli yalnız izin verilen cihazlardan açılır. Ev sahibi, "
    "paneli çalıştıran bilgisayardan bu cihazı onaylayabilir; sonra sayfayı "
    "yenile.</p></body></html>")

SAYFA_CSP = ("default-src 'none'; style-src 'unsafe-inline'; "
             "script-src 'unsafe-inline'; connect-src 'self'; "
             "img-src 'self' data:; media-src 'self' blob:; "
             "manifest-src 'self'; "
             "base-uri 'none'; form-action 'none'; "
             "frame-ancestors 'none'")

# Ana ekran simgesi (PWA). Yollar SABIT: istekten dosya adi turetilmez.
# Kaynak: iOS uygulamasinin opak simgesi (koseleri iPhone yuvarlar).
SIMGE_DIZINI = Path(__file__).resolve().parent / "simge"
SIMGELER = {"/simge/180.png": "simge-180.png",
            "/simge/192.png": "simge-192.png",
            "/simge/512.png": "simge-512.png"}
MANIFEST = json.dumps({
    "name": "Haaland", "short_name": "Haaland", "lang": "tr",
    "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#151311", "theme_color": "#151311",
    "icons": [{"src": "/simge/192.png", "sizes": "192x192",
               "type": "image/png"},
              {"src": "/simge/512.png", "sizes": "512x512",
               "type": "image/png"}]}, ensure_ascii=False)

# Modul durumu — kur() ile doldurulur; testler sahtelerle kurar.
_CIHAZLAR = {}
_GIZLI = {}
_SURUCULER = {}
_RUTINLER = {}
_TAKIP = None
# Istegin sahibini taniyan nesne (ev/erisim.py). kur() vermezse: dosyasiz,
# komsu tablosu bos — bu makine yonetici, gerisi misafir; hicbir komut kosmaz.
_ERISIM = erisim_.Erisim(tablo_oku=dict)
_KROKILER = None       # {oda kimligi: klasor}; None = KOK altinda aranir
_RUTIN_DOSYASI = None  # panelden duzenlenen dosya; None = duzenleme kapali
_ODA_DOSYASI = None    # oda gorunen adlari (odalar.json); None = kullanilmaz
# Hava kaynagi (ev/hava.py Hava: cumle(gun), ozet()). kur() vermezse None:
# aga cikilmaz, her hava sorusu "ulasamiyorum" der (testler, onizleme).
# Gercek kaynagi yalniz calistir() kurar.
_HAVA = None
# POST /konus'un dinleyiciye ileticisi (ev/konus.py Iletici: govde -> (kod,
# yanit)). kur() vermezse None: hicbir sey iletilmez, /konus 503 der
# (testler, onizleme). Gercek ileticiyi yalniz calistir() kurar.
_KONUS = None
# "Yalniz ev agindan" eylemlerin (kahve baslatmak) ev agi: IPv4Network
# demeti ya da her istekte cagrilan islev (EV_LANI yokken
# erisim.ev_lani_turet). kur() sabit varsayilana (erisim.EV_LANI) dondurur
# (testler, onizleme); ortamdan / makineden okuyani yalniz calistir() kurar.
_EV_LANI = (erisim_.EV_LANI,)
_RUTIN_KILIDI = threading.Lock()   # oku-degistir-yaz tek seferde bir istek
_DURUM = {}            # kimlik -> (okuma ani, http kodu, yanit)
_DURUM_KILITLERI = {}  # kimlik -> Lock (ayni cihaza ust uste yoklama olmasin)
_DURUM_NESLI = {}      # kimlik -> sayac; her eylemde artar (bkz. _durum_oku)
# "N dakika sonra kapat" kayitlari (ev/kapanma.py). kur() bellekte bos
# kurar; dosyaya yazani ve dongusunu yalniz calistir() kurar.
_KAPANMA = kapanma_.Kapanma()


def kur(cihazlar, gizli, suruculer, rutinler, takip, krokiler=None,
        rutin_dosyasi=None, erisim=None, oda_dosyasi=None, hava=None,
        konus=None, ev_lani=None):
    """krokiler: {oda kimligi: klasor} — yalniz onizleme/test icin; verilmezse
    krokiler sunucunun yanindaki ev/<oda>/ klasorlerinde aranir.
    rutin_dosyasi: panelden rutin duzenlemenin yazdigi dosya; verilmezse
    duzenleme uclari 403 doner (hicbir yere yazilmaz).
    erisim: ev.erisim.Erisim — istegin sahibini tanir; verilmezse yalniz bu
    makine yonetici, agdan gelen herkes misafirdir (izin listesi yok).
    oda_dosyasi: odalarin gorunen adlari (bkz. _oda_adlari); verilmezse
    /odalar'daki "ad" kayittaki "oda" degeridir.
    hava: ev.hava.Hava — hava sorulari ve GET /hava; verilmezse internete
    cikilmaz, cevap hep "Hava durumuna şu an ulaşamıyorum".
    konus: POST /konus ileticisi (ev/konus.py Iletici); verilmezse /konus
    503 doner, dinleyiciye hicbir sey gitmez.
    ev_lani: "yalniz ev agindan" eylemlerin ev agi — IPv4Network demeti ya
    da her istekte cagrilan islev (bkz. _ev_aglari); verilmezse sabit
    varsayilan erisim.EV_LANI (makineye ve ortama bakilmaz)."""
    global _CIHAZLAR, _GIZLI, _SURUCULER, _RUTINLER, _TAKIP, _KROKILER
    global _DURUM, _DURUM_KILITLERI, _DURUM_NESLI, _RUTIN_DOSYASI, _ERISIM
    global _ODA_DOSYASI, _HAVA, _KONUS, _KAPANMA, _EV_LANI
    _KAPANMA = kapanma_.Kapanma()
    _EV_LANI = ev_lani if ev_lani is not None else (erisim_.EV_LANI,)
    _HAVA = hava
    _KONUS = konus
    _ODA_DOSYASI = Path(oda_dosyasi) if oda_dosyasi else None
    _CIHAZLAR, _GIZLI = cihazlar, gizli
    _SURUCULER, _RUTINLER, _TAKIP = suruculer, rutinler, takip
    _ERISIM = (erisim if erisim is not None
               else erisim_.Erisim(tablo_oku=dict))
    _KROKILER = krokiler
    _RUTIN_DOSYASI = Path(rutin_dosyasi) if rutin_dosyasi else None
    _DURUM = {}
    _DURUM_KILITLERI = {kimlik: threading.Lock() for kimlik in suruculer}
    _DURUM_NESLI = {}


def host_oku(ortam=os.environ):
    """EV_HOST: bos/yok -> yalniz bu makine; 0.0.0.0 -> ev agina acik."""
    return ortam.get("EV_HOST") or VARSAYILAN_HOST


def ev_lani_ayari(ortam=os.environ, turet=None):
    """calistir()'in kur(ev_lani=)'si: EV_LANI varsa onun aglari, yoksa
    her istekte bu makinenin /24'unu tureten islev (erisim.ev_lani_turet).
    Gecersiz EV_LANI: ValueError (calistir 2 koduyla cikar)."""
    aglar = erisim_.ev_lani_oku(ortam)
    if aglar is not None:
        return aglar
    return turet or erisim_.ev_lani_turet


def _ev_aglari():
    """Su anki ev agi listesi (bkz. kur ev_lani). Islev hata verirse bos:
    hicbir istek "evden" sayilmaz."""
    aglar = _EV_LANI
    if callable(aglar):
        try:
            aglar = aglar()
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return ()
    return aglar


def ev_lani_satiri(ayar):
    """Baslangicta yazilacak "kahve gibi eylemler hangi agdan" satiri."""
    if callable(ayar):
        try:
            simdi = ", ".join(str(a) for a in ayar()) or "bulunamadi"
        except Exception:
            simdi = "bulunamadi"
        return ("ev agi (yalniz evden eylemler): bu makinenin /24'u, su an "
                "%s (EV_LANI ile sabitlenebilir)" % simdi)
    return ("ev agi (yalniz evden eylemler): %s (EV_LANI)"
            % ", ".join(str(a) for a in ayar))


# Ev agi denetimi "kesin evde degil" derken (bkz. modul basligi). Sesli cevap
# da bu metinlerden okunur: kisa, soylenebilir, adres/ad icermez.
EVDE_DEGIL = "Ev ağında değilim; cihazlara ulaşamam"
ISTEMCI_REDDI = "Ev ağında değilim; erişim kapalı"
ATLANAN_AD_SINIRI = 3         # sesli cevapta bundan cok cihaz adi sayilmaz


# Panel sayfasi — SABIT dosya adi (istekten hicbir sey turetilmez).
PANEL_DOSYASI = "panel.html"


def _sayfa():
    """Panel sayfasinin baytlari (her istekte diskten) ya da dosya yoksa
    None."""
    try:
        return (KOK / PANEL_DOSYASI).read_bytes()
    except FileNotFoundError:
        return None


def panel_surumu():
    """"/"nin su an verdigi panel sayfasinin parmak izi (sha1, 12 hane);
    sayfa yoksa None. Her istekte diskten: kurulum dosyayi degistirir."""
    govde = _sayfa()
    return None if govde is None else hashlib.sha1(govde).hexdigest()[:12]


class IstekHatasi(Exception):
    """Istemciye kod + kisa mesajla donen, beklenen hata."""

    def __init__(self, kod, mesaj):
        super().__init__(mesaj)
        self.kod, self.mesaj = kod, mesaj


# --- gorunum: bir istegin gorebildigi ev ---

def _ozel_mu(cihaz):
    """Kayitta "ozel" isaretli mi? Yalniz yok / null / false "degil"dir;
    baska her deger (yazim hatasi dahil: "false" metni, 0) cihazi gizler."""
    deger = cihaz.get("ozel")
    return deger is not None and deger is not False


def _rutin_ozel_mu(r, ozel):
    """Rutinin herhangi bir adimi `ozel` bir cihaza mi gidiyor? Baslattigi
    modun bitis adimlari ve surekli kurallari (ev/mod.py) da sayilir."""
    bitis = r.get("mod_bitis")
    listeler = (r.get("eylemler", []), r.get("surekli"),
                bitis.get("eylemler") if isinstance(bitis, dict) else None)
    return any(isinstance(e, dict) and e.get("cihaz") in ozel
               for liste in listeler if isinstance(liste, list)
               for e in liste)


class Gorunum:
    """Bir istegin gorebildigi cihazlar, suruculer ve rutinler.

    `ozel` cihazlarin suzuldugu TEK yer burasidir (_gorunum): yollar ve
    yardimcilar kayda _CIHAZLAR / _SURUCULER / _RUTINLER uzerinden degil
    bu nesne uzerinden bakar. Misafirin gorunumunde `ozel` cihaz, surucusu
    ve ona dokunan rutinler HIC YOKTUR — boylece "gizli cihaz" ile "boyle
    bir cihaz yok" ayni kod yolundan, ayni yanitla gecer.

    hepsi      True: izinli / yonetici (her sey gorunur)
    cihazlar   {kimlik: kayit}        suruculer  {kimlik: surucu}
    rutinler   {kimlik: rutin}        ozel       {kimlik: kayit} — kayittaki
               `ozel` cihazlar (her gorunumde dolu: misafirde krokiden
               ayiklamak, digerlerinde komut onceligi icin)
    """
    __slots__ = ("hepsi", "cihazlar", "suruculer", "rutinler", "ozel")

    def gorur(self, kimlik):
        return self.hepsi or kimlik not in self.ozel

    def rutin_gorur(self, r):
        return self.hepsi or not _rutin_ozel_mu(r, self.ozel)


def _gorunum(duzey):
    """Duzeyin gorunumu. Taninmayan her duzey misafir gibi suzulur."""
    g = Gorunum()
    g.ozel = {kimlik: c for kimlik, c in _CIHAZLAR.items() if _ozel_mu(c)}
    g.hepsi = duzey in (erisim_.YONETICI, erisim_.IZINLI)
    if g.hepsi or not g.ozel:
        g.cihazlar, g.suruculer, g.rutinler = _CIHAZLAR, _SURUCULER, _RUTINLER
    else:
        g.cihazlar = {kimlik: c for kimlik, c in _CIHAZLAR.items()
                      if kimlik not in g.ozel}
        g.suruculer = {kimlik: nesne for kimlik, nesne in _SURUCULER.items()
                       if kimlik not in g.ozel}
        g.rutinler = {ad: r for ad, r in _RUTINLER.items()
                      if not _rutin_ozel_mu(r, g.ozel)}
    return g


def _g(g):
    """Gorunum verilmediyse MISAFIR gorunumu: gorunumu vermeyi unutan bir
    yol `ozel` cihazi sizdirmaz (emin degilsen kapat)."""
    return g if g is not None else _gorunum(erisim_.MISAFIR)


# --- ev agi: kesin evde degilken ---

def _evde_degil():
    """Bu bilgisayar su an KESIN ev aginda degil mi? (saglik takibindeki ev
    agi denetimi: baska_ag / ag_yok.) Denetim yoksa (testler, panel_demo),
    emin olunamiyorsa (VPN, henuz taninmadi) ya da denetim hata verirse
    False: engel yok. Sonuc denetimde 10 sn yeniden kullanilir."""
    sor = getattr(_TAKIP, "evde_degil", None)
    if sor is None:
        return False
    try:
        return bool(sor())
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return False


def _yerel(kimlik):
    """Cihaz ev agindaki bir adrese mi konusuyor (bulut cihazi degil)?
    Yalniz cagiranin ZATEN gorebildigi kimlikler icin sorulur (bkz.
    _ulasilamayanlar); yanita cihaz bilgisi koymaz."""
    return ag_.yerel_cihaz(_CIHAZLAR.get(kimlik))


def _ulasilamayanlar(kimlikler):
    """Verilen cihazlardan su an dokunulmamasi gerekenler: kesin evde
    degiliz ve cihaz yerel. Denetim yalniz yerel cihaz varsa sorulur.

    Cagiran, kimlikleri once istegin GORUNUMUNDEN (self.g) suzmus olmali:
    gorunumde olmayan (`ozel`) cihaz icin "evde degilim" (503) denmez —
    o, cihazin varligini ele verirdi; bilinmeyen cihazla ayni 404 kalir."""
    yerel = [k for k in kimlikler if _yerel(k)]
    return yerel if yerel and _evde_degil() else []


def _atlandi_cumlesi(kimlikler, g=None):
    """Sesli cevabin eki: hangi cihazlar atlandi (ad ekleri cekimlenmez)."""
    adlar = []
    for kimlik in kimlikler:
        ad = _cihaz_adi(kimlik, g)
        if ad not in adlar:
            adlar.append(ad)
    if len(adlar) > ATLANAN_AD_SINIRI:
        ne = "%d cihaz" % len(adlar)
    elif len(adlar) > 1:
        ne = "%s ve %s" % (", ".join(adlar[:-1]), adlar[-1])
    else:
        ne = adlar[0]
    return "Ev ağında değilim; %s atlandı" % ne


class _AtlananSurucu:
    """Rutin kosarken yerel cihazin surucusu yerine konur: cihaza hicbir
    sey gitmez, adim "atlandi" diye raporlanir (rutin.calistir hatayi
    adimin sonucuna yazar; rutin.py'ye dokunulmaz)."""

    def eylem(self, ad, deger=None):
        raise RuntimeError(EVDE_DEGIL)


_ATLANAN = _AtlananSurucu()


class _RutindeYasak:
    """Rutin kosarken YALNIZ_EV_AGINDAN eylemi olan surucunun yerine
    konur: o eylemler (kahve baslatmak) rutinden HIC calismaz — kayitli
    eski bir rutinde kalmis olsa da (yazarken rutin.dogrula zaten reddeder).
    Diger eylemler surucuye gider."""

    def __init__(self, nesne):
        self._nesne = nesne

    def eylem(self, ad, deger=None):
        if ad in _yalniz_ev_agindan(self._nesne):
            raise PermissionError(
                getattr(self._nesne, "BU_MAKINE_MESAJI", None)
                or "bu eylem rutinden yapılmaz")
        return self._nesne.eylem(ad, deger)


def bu_makine(istemci, yerel=None):
    """Istek bu makinenin kendisinden mi geliyor? istemci: soketin karsi
    ucu; yerel: ayni soketin bizdeki ucu. Loopback (127.x, ::1) ya da iki
    ucun adresi ayni (bu makinede kendi ag adresiyle acilmis sayfa).

    Kuralin TEK tanimi ev/erisim.py'dedir (yerel_mi): hem ev kapisi
    (_ev_kapisi) hem erisim duzeyi ("yonetici") ayni isleve bakar. Fark
    duzeydedir: vekil basligi tasiyan yerel istek ev kapisindan gecer ama
    "yonetici" OLMAZ, misafir sayilir (erisim.Erisim.tani)."""
    return erisim_.yerel_mi(istemci, yerel)


# --- sir ayiklama ---

def _sirlar():
    """Yanitlara sizmamasi gereken metinler: gizli.json'daki tum degerler ve
    cihaz kaydinin panele acilmayan alanlari (adres, st_id, mac ...).
    Her seferinde yeniden toplanir: bazi suruculer token yeniler.
    Gorunume BAKMAZ: `ozel` cihazlarin adresleri de herkes icin ayiklanir."""
    bulunan = set()

    def topla(deger):
        if isinstance(deger, dict):
            for alt in deger.values():
                topla(alt)
        elif isinstance(deger, (list, tuple)):
            for alt in deger:
                topla(alt)
        elif isinstance(deger, str) and len(deger) >= 4:
            bulunan.add(deger)

    topla(_GIZLI)
    for cihaz in _CIHAZLAR.values():
        topla({alan: deger for alan, deger in cihaz.items()
               if alan not in SIR_OLMAYANLAR})
    # Adres onarimi kaydi yeni adrese cevirince eski adres kayittan cikar;
    # eski hata metinlerinde kalmis olabilir.
    eski_adresler = getattr(_TAKIP, "eski_adresler", None)
    if eski_adresler is not None:
        topla(sorted(eski_adresler()))
    return sorted(bulunan, key=len, reverse=True)


def _temiz(hata):
    """Surucu hatasini istemciye gosterilebilir metne cevirir."""
    if isinstance(hata, NotImplementedError) and not str(hata):
        return "bu cihaz bunu desteklemiyor"
    metin = str(hata) or type(hata).__name__
    for sir in _sirlar():
        metin = metin.replace(sir, "***")
    return metin[:HATA_SINIRI]


# --- ozetler ---

def _cihaz_adi(kimlik, g=None):
    return _g(g).cihazlar.get(kimlik, {}).get("ad", kimlik)


def _cihaz_ozeti(g=None):
    g = _g(g)
    ozet = {}
    for kimlik, c in g.cihazlar.items():
        ozet[kimlik] = {alan: c[alan] for alan in ACIK_ALANLAR}
        # Dinleyici bunlari yaziya dokucuye ogretir (ses/ev_koprusu.py
        # cihaz_adlari): "sarı ışık" gibi soylenisler dogru yazilsin.
        ozet[kimlik]["takma_adlar"] = list(c.get("takma_adlar") or [])
        if _ozel_mu(c):
            ozet[kimlik]["ozel"] = True     # yalniz gorebilene: "kilitli" rozeti
        simge = panel_bilgi.simge(c)        # yalniz ad; model gitmez
        if simge:
            ozet[kimlik]["simge"] = simge
        if kimlik in g.suruculer:
            eylemler = surucu.eylem_listesi(g.suruculer[kimlik])
            ozet[kimlik]["eylemler"] = eylemler
            ozet[kimlik]["panel"] = panel_bilgi.cihaz_paneli(
                c, g.suruculer[kimlik], eylemler)
    return ozet


# Zamanli rutinleri kosturan ev.zamanlayici.Zamanlayici; calistir() kurar.
# None (testler, panel_demo, EV_ZAMANLAYICI=0): hicbir sey kendi kendine
# ateslemez, `sonraki` null doner.
_ZAMANLAYICI = None
# Aktif mod ("film modu") takibi: ev.mod.ModTakibi; calistir() kurar. None
# (testler, panel_demo): mod ekli rutinler duz rutin gibi kosar.
_MOD = None


def _zaman_ekleri(ad, r):
    """Rutinin GET /rutinler'e eklenen istege bagli alanlari: `zaman` +
    `sonraki` (zamanliysa), `kosul` (kosulluysa), mod ekleri (rutin.py
    basligi). Eki olmayan — ya da eki dosyada bozuk olan — rutinde bos:
    eski bicim degismez."""
    ek = rutin.mod_ekleri(r)
    zaman, _ = rutin.zaman_al(r)
    if zaman is not None:
        ek["zaman"] = zaman
        ek["sonraki"] = (_ZAMANLAYICI.sonraki(ad, r)
                         if _ZAMANLAYICI is not None else None)
    kosullar = r.get("kosul")
    adimli = {e.get("cihaz") for e in r.get("eylemler", [])}
    kosul = {cihaz: k for cihaz, k in kosullar.items()
             if cihaz in adimli and k in rutin.KOSULLAR} if isinstance(
                 kosullar, dict) else {}
    if kosul:
        ek["kosul"] = kosul
    return ek


def _rutin_kaydi(ad, r, g=None):
    g = _g(g)
    return dict({"baslik": r.get("baslik") or ad.replace("_", " "),
                 "tetik": list(r.get("tetik", [])),
                 "adimlar": [{"cihaz": e.get("cihaz"),
                              "ad": _cihaz_adi(e.get("cihaz"), g),
                              "eylem": e.get("eylem"), "deger": e.get("deger")}
                             for e in r.get("eylemler", [])]},
                **_zaman_ekleri(ad, r))


def _rutin_ozeti(g=None):
    g = _g(g)
    return {ad: _rutin_kaydi(ad, r, g) for ad, r in g.rutinler.items()}


def _kroki_klasorleri():
    """{oda kimligi: klasor}. Her cagrida yeniden bakilir: kroki klasoru
    sunucu calisirken eklenebilir/degisebilir."""
    return dict(_KROKILER) if _KROKILER is not None else kroki.klasorler(KOK)


ODA_AD_SINIRI = 40
ODA_SIMGE_SINIRI = 16
ODA_SIRA_SINIRI = 999


def _oda_adlari():
    """{oda kimligi: {"ad": ..., "simge": ..., "sira": ...}} — odalarin panelde
    GORUNEN adlari ve sirasi (ev/odalar.json: {"ada": {"ad": "Ada'nın
    odası", "sira": 3}}). `sira` kucukten buyuge dizer; vermeyen oda
    verenlerden sonra gelir. Yalniz gosterim icindir: odanin kimligi (kayittaki "oda" degeri) ve
    sesli komut eslesmesi bu dosyaya BAKMAZ. Her cagrida yeniden okunur;
    dosya yok / bozuk / giris bicimsizse o oda bugunku adiyla kalir."""
    if _ODA_DOSYASI is None:
        return {}
    try:
        veri = json.loads(_ODA_DOSYASI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    adlar = {}
    for oda, giris in (veri.items() if isinstance(veri, dict) else ()):
        if not isinstance(giris, dict):
            continue
        bilgi = {}
        for alan, sinir in (("ad", ODA_AD_SINIRI),
                            ("simge", ODA_SIMGE_SINIRI)):
            deger = giris.get(alan)
            if isinstance(deger, str) and deger.strip():
                bilgi[alan] = deger.strip()[:sinir]
        sira = giris.get("sira")
        if (isinstance(sira, int) and not isinstance(sira, bool)
                and 0 <= sira <= ODA_SIRA_SINIRI):
            bilgi["sira"] = sira
        if bilgi:
            adlar[oda] = bilgi
    return adlar


def _oda_ozeti(g=None):
    """Odalar: kayittaki "oda" adlari + krokisi olan klasorler. Gorunen ad,
    (varsa) simge ve sira odalar.json'dan; "kimlik" hic degismez. Sirasi
    olan odalar once (kucukten buyuge), kalanlar kimlige gore."""
    klasorler = _kroki_klasorleri()
    odalar = {}
    for kimlik, c in _g(g).cihazlar.items():
        oda = kimlik_.sade(c.get("oda"), 30) or "diger"
        odalar.setdefault(oda, {"kimlik": oda, "ad": c.get("oda") or oda,
                                "kroki": False, "cihazlar": []})
        odalar[oda]["cihazlar"].append(kimlik)
    for oda in klasorler:
        odalar.setdefault(oda, {"kimlik": oda, "ad": oda, "kroki": False,
                                "cihazlar": []})
        odalar[oda]["kroki"] = True
    for oda, bilgi in _oda_adlari().items():
        if oda in odalar:           # dosya oda EKLEMEZ, yalniz adlandirir
            odalar[oda].update(bilgi)
    return [odalar[oda] for oda in sorted(
        odalar, key=lambda o: (odalar[o].get("sira", ODA_SIRA_SINIRI + 1), o))]


def _kroki_ozeti(oda, g=None):
    """Odanin krokisi ya da None. `oda` yalniz sozluk anahtari olarak
    kullanilir; klasor sunucunun kendi listesinden gelir.

    Kroki dosyasi cihazlari kayittan BAGIMSIZ listeler; misafir icin `ozel`
    cihazlarin isaretleri ayrica ayiklanir (kayittaki kimligi ve "kroki"
    alaniyla eslesenler + kroki dosyasinda "ozel" isaretli olanlar) — yoksa
    kamera "henuz bagli degil" diye adiyla gorunurdu."""
    g = _g(g)
    klasor = _kroki_klasorleri().get(oda)
    if klasor is None:
        return None
    gizle = None
    if not g.hepsi:
        gizle = set(g.ozel) | {c.get("kroki") for c in g.ozel.values()
                               if isinstance(c.get("kroki"), str)}
    return kroki.yukle(klasor, oda, g.cihazlar, bagli=g.suruculer,
                       gizle=gizle)


def _saglik_ozeti(g=None):
    g = _g(g)
    ozet = {}
    for kimlik, s in _TAKIP.durum().items():
        if not g.gorur(kimlik):
            continue
        s = dict(s)
        for alan in ("hata", "hata_ozeti"):     # surucu metni: sir ayiklanir
            if s.get(alan):
                s[alan] = _temiz(s[alan])
        ozet[kimlik] = s
    return ozet


# /onar sonucunda cihaz basina "sorun var" SAYILMAYAN durumlar (ozet
# sayaci). ag_yok: cihaz yoklanmadi (bu bilgisayar ev aginda degil) — cihazin
# sorunu degil, ayri sayilir.
_ONAR_SORUNSUZ = (onarim.TAMAM, onarim.ONARILDI, onarim.BULUNDU,
                  onarim.KAPALI, onarim.AG_YOK)


def _onar_cihazi(kimlik, sonuc, g=None):
    """Bir cihazin kontrol/onarim sonucu, panele gosterilebilir haliyle.
    Adres yalniz `eski_adres` / `yeni_adres` alanlarinda (bilerek); surucu
    hata metni sirlardan ayiklanir; kimlik DEGERLERI hic yer almaz."""
    hata = sonuc.get("istisna")
    if hata is None:
        hata = sonuc.get("hata")
    return {"ad": _cihaz_adi(kimlik, g),
            "durum": sonuc.get("durum"),
            "mesaj": sonuc.get("mesaj"),
            "hata": _temiz(saglik.hata_ozeti(hata)) if hata else None,
            "eski_adres": sonuc.get("eski_adres"),
            "yeni_adres": sonuc.get("yeni_adres"),
            "onarilabilir": bool(sonuc.get("onarilabilir")),
            "kimlik_var": bool(sonuc.get("kimlik_var")),
            "kimlik_turu": sonuc.get("kimlik_turu"),
            "ogrenildi": bool(sonuc.get("ogrenilen")),
            "kalici": sonuc.get("kalici")}


def _onar_ozeti(g=None):
    """GET /onar: suren tur var mi + son elle turun sonucu. Sayaclar
    gorunen cihazlardan hesaplanir (gizlenen cihaz toplama da girmez)."""
    g = _g(g)
    d = _TAKIP.elle_durum()
    son = d["son"]
    if son is not None:
        cihazlar = {kimlik: _onar_cihazi(kimlik, sonuc, g)
                    for kimlik, sonuc in (son.get("cihazlar") or {}).items()
                    if g.gorur(kimlik)}
        durumlar = [c["durum"] for c in cihazlar.values()]
        son = {"baslangic": son["baslangic"], "bitis": son["bitis"],
               "sure_sn": son["sure_sn"], "hata": son.get("hata"),
               "ozet": {"toplam": len(durumlar),
                        "tamam": durumlar.count(onarim.TAMAM),
                        "onarildi": durumlar.count(onarim.ONARILDI),
                        "kapali": durumlar.count(onarim.KAPALI),
                        "ag_yok": durumlar.count(onarim.AG_YOK),
                        "sorunlu": sum(1 for durum in durumlar
                                       if durum not in _ONAR_SORUNSUZ)},
               "cihazlar": cihazlar}
    ev_agi = getattr(_TAKIP, "ev_agi", None)
    return {"calisiyor": d["calisiyor"], "baslangic": d["baslangic"],
            "onarim": _TAKIP.onarim_var(),
            # bu bilgisayar ev aginda mi: {"evde", "durum", "mesaj", "zaman"}
            # | None (denetim yok: panel_demo). Adres/MAC icermez.
            "ev_agi": ev_agi() if ev_agi is not None else None,
            "son": son}


def _durum_oku(kimlik, g=None):
    """(http kodu, yanit). Sonuc — hata da — yoklama araliginin yarisi kadar
    onbellekte durur; boylece acik sayfa sayisi cihaz trafigini katlamaz.
    Gorunumde olmayan cihaz (hic yok ya da `ozel`) ayni 404'u alir."""
    g = _g(g)
    if kimlik not in g.suruculer:
        return 404, {"hata": "bilinmeyen cihaz"}
    with _DURUM_KILITLERI[kimlik]:
        omur = panel_bilgi.yoklama_sn(g.cihazlar.get(kimlik, {})) / 2
        # durum()'u yalniz bellekten okuyan surucu (kahve: makine kendisi
        # bildirir) daha kisa onbellek ister: acik sayfa ilerlemeyi izler
        ozel = getattr(g.suruculer[kimlik], "DURUM_ONBELLEK_SN", None)
        if isinstance(ozel, (int, float)) and not isinstance(ozel, bool):
            omur = min(omur, max(0.0, float(ozel)))
        eski = _DURUM.get(kimlik)
        if eski and time.monotonic() - eski[0] < omur:
            return eski[1], eski[2]
        nesil = _DURUM_NESLI.get(kimlik, 0)
        try:
            sonuc = (200, {"tamam": True,
                           "durum": g.suruculer[kimlik].eylem("durum")})
        except KeyError:
            sonuc = (404, {"hata": "bu cihaz durum bildirmiyor"})
        except Exception as hata:
            sonuc = (502, {"hata": _temiz(hata)})
        # Okuma surerken bir eylem geldiyse bu sonuc eylem ONCESI olabilir:
        # saklanmaz, bir sonraki soru cihaza yeniden gider.
        if _DURUM_NESLI.get(kimlik, 0) == nesil:
            _DURUM[kimlik] = (time.monotonic(),) + sonuc
            if sonuc[0] == 200:     # baska yoldan kapandiysa zamanlayici duser
                _KAPANMA.gozlem(kimlik, sonuc[1].get("durum"))
        return sonuc


def _durum_unut(kimlikler=None):
    """Eylemden sonra: eski durum gosterilmesin, bir sonraki soru taze olsun."""
    for kimlik in list(_SURUCULER) if kimlikler is None else kimlikler:
        _DURUM_NESLI[kimlik] = _DURUM_NESLI.get(kimlik, 0) + 1
        _DURUM.pop(kimlik, None)


def _menu_oku(kimlik, g=None):
    """(http kodu, yanit): surucunun menu()'su (sabit tarif, cihaza
    gitmez). Gorunumde olmayan cihaz ve menusu olmayan cihaz 404."""
    g = _g(g)
    if kimlik not in g.suruculer:
        return 404, {"hata": "bilinmeyen cihaz"}
    menu = getattr(g.suruculer[kimlik], "menu", None)
    if not callable(menu):
        return 404, {"hata": "bu cihazın menüsü yok"}
    try:
        return 200, menu()
    except Exception as hata:
        return 502, {"hata": _temiz(hata)}


def _cihaz_eylem(kimlik, ad, deger=None):
    """Mod dongusunun (ev/mod.py) cihaza tek yolu. Yazmadan sonra sakli
    durum unutulur (panel eski hali gostermesin)."""
    sonuc = _SURUCULER[kimlik].eylem(ad, deger)
    if ad != "durum":
        _durum_unut([kimlik])
    return sonuc


def _kapanma_kapat(kimlik):
    """Kapanma dongusunun vakti gelen cihaza tek komutu."""
    _cihaz_eylem(kimlik, "kapat")


def _kapanma_durum(kimlik):
    """Kapanma dongusunun durum sorusu (onbellekli, tam gorunum) ->
    durum dict | None."""
    kod, yanit = _durum_oku(kimlik, _gorunum(erisim_.YONETICI))
    return yanit.get("durum") if kod == 200 else None


def _kapanma_ekli(kimlik, kod, yanit):
    """GET /durum yaniti + kurulu zamanlayici. Onbellekteki nesneye
    dokunulmaz: kalan sure her soruda sunucunun saatiyle yeniden yazilir."""
    ozet = _KAPANMA.ozet(kimlik)
    if kod != 200 or ozet is None or not isinstance(yanit.get("durum"), dict):
        return kod, yanit
    return kod, dict(yanit, durum=dict(yanit["durum"], kapanma=ozet))


def _kapanma_kur(kimlik, govde, g):
    """POST /kapanma/<kimlik> govdesi -> yanit. Cihaz gorunumde olmali."""
    dakika = govde.get("dakika") if isinstance(govde, dict) else None
    if dakika == 0 and not isinstance(dakika, bool):
        _KAPANMA.iptal(kimlik)
        return {"tamam": True, "kapanma": None}
    try:
        dakika = kapanma_.dakika_denetle(dakika)
    except ValueError as hata:
        raise IstekHatasi(400, str(hata))
    # `kapat = None` (Cast) ve temel siniftaki NotImplementedError sayilmaz
    nesne = g.suruculer[kimlik]
    if (not callable(getattr(nesne, "kapat", None))
            or getattr(type(nesne), "kapat", None) is surucu.Surucu.kapat):
        raise IstekHatasi(400, "bu cihaz zamanlayıcıyla kapatılamaz")
    if _ulasilamayanlar([kimlik]):
        raise IstekHatasi(503, EVDE_DEGIL)
    return {"tamam": True, "kapanma": _KAPANMA.kur(kimlik, dakika)}


def _rutin_ev(ad, r=None):
    """Rutini SERVISIN KENDISI kosturur (zamanlayici, mod bitis adimlari):
    karsisinda istek yok, gorunum tam (yonetici) — zamanli rutin `ozel`
    cihaza da dokunabilir."""
    return _rutin_calistir(ad, r, _gorunum(erisim_.YONETICI))


def _mod_kancasi(ad, r, g):
    """Rutin modu baslatir / bitirir (ev/mod.py); biten modun bitis
    adimlari burada, rutinin adimlarindan ONCE ve tam gorunumle kosar (evi
    eski haline getirmek modun isidir) -> sonuclari | None. Istegin
    gormedigi (`ozel`) cihazlarin adimlari sonuca KONMAZ."""
    if _MOD is None:
        return None
    on = _MOD.rutin_kosuyor(ad, r)
    if on and not g.hepsi:
        on = dict(on, adimlar=[a for a in on.get("adimlar") or []
                               if g.gorur(a.get("cihaz"))])
    return on


def _rutin_calistir(ad, r=None, g=None):
    g = _g(g)
    r = r if r is not None else g.rutinler[ad]
    mod_bitisi = _mod_kancasi(ad, r, g)
    # Kesin evde degilken yerel cihazlarin adimlari atlanir (cihaza hicbir
    # sey gitmez); bulut cihazlarinin adimlari kosar. Yalniz GORUNUMDEKI
    # cihazlar sorulur: gorunumde olmayan adim zaten "cihaz tanimli degil".
    suruculer = g.suruculer
    atlanan = _ulasilamayanlar([e.get("cihaz") for e in r.get("eylemler", [])
                                if e.get("cihaz") in g.suruculer])
    if atlanan:
        suruculer = dict(g.suruculer, **{k: _ATLANAN for k in atlanan})
    suruculer = {k: (_RutindeYasak(n) if _yalniz_ev_agindan(n) else n)
                 for k, n in suruculer.items()}
    sonuclar = rutin.calistir(r, suruculer)
    adimlar = []
    for e, (kimlik, iyi, hata) in zip(r.get("eylemler", []), sonuclar):
        adim = {"cihaz": kimlik, "ad": _cihaz_adi(kimlik, g),
                "eylem": e.get("eylem"), "deger": e.get("deger"),
                "tamam": iyi,
                "hata": _temiz(hata) if hata else None}
        if kimlik in atlanan:
            adim["atlandi"] = True      # yalniz atlanan adimda bulunur
        adimlar.append(adim)
    _durum_unut([a["cihaz"] for a in adimlar])
    for a in adimlar:       # rutin kapattiysa kapanma zamanlayicisi biter
        if a["eylem"] == "kapat" and a["tamam"]:
            _KAPANMA.iptal(a["cihaz"])
    kosan = [s for s in sonuclar if s[0] not in atlanan]
    if not atlanan:
        ozet = rutin.ozet(ad, sonuclar, g.cihazlar, r.get("baslik"))
    elif not kosan:
        ozet = EVDE_DEGIL
    else:
        ozet = "%s. %s" % (rutin.ozet(ad, kosan, g.cihazlar, r.get("baslik")),
                           _atlandi_cumlesi(atlanan, g))
    return mod_.birlestir(mod_bitisi, {"ozet": ozet, "adimlar": adimlar})


# --- rutin duzenleme ---

def _eylem_bilgileri(g=None):
    """{cihaz: {eylem: cizim bilgisi + "deger_ister"}} — bir rutin adiminin
    neyi, hangi degerle cagirabilecegi. Kartlari cizen bilgiyle ayni kaynak
    (surucu.eylem_listesi + panel_bilgi): panelde secilebilen = kabul edilen."""
    bilgiler = {}
    for kimlik, nesne in _g(g).suruculer.items():
        eylemler = surucu.eylem_listesi(nesne)
        cizim = panel_bilgi.eylem_bilgisi(nesne, eylemler)
        # yalniz ev agindaki panelden baslayan eylem (kahve) rutin adimi
        # olamaz: zamanlayici / uzaktan kosulan rutin fincani goremez
        elle = _yalniz_ev_agindan(nesne)
        bilgiler[kimlik] = {
            e["ad"]: dict(cizim[e["ad"]], deger_ister=bool(e.get("deger")))
            for e in eylemler if e["ad"] not in elle}
    return bilgiler


def _yalniz_ev_agindan(nesne):
    """Surucunun yalniz ev agindaki baska bir cihazdan cagrilabilen
    eylemleri (YALNIZ_EV_AGINDAN; yoksa bos)."""
    adlar = getattr(nesne, "YALNIZ_EV_AGINDAN", ())
    return tuple(adlar) if isinstance(adlar, (tuple, list)) else ()


def _tetikleri_denetle(tetikler, digerleri, g=None):
    """Tetik sozleri sesle soylenebilir olmali ve var olan hicbir komutu
    golgelememeli (komut_ev rutin tetiklerine cihaz komutlarindan ONCE
    bakar: "televizyonu kapat" diye bir tetik TV komutunu ele gecirirdi).
    Ayni anlama gelen tekrarlar atilir; kalan liste doner.

    Denetim istegin GORUNUMUYLE yapilir: misafirin yazdigi tetik, goremedigi
    (`ozel`) cihazin komutuyla cakissa da reddedilmez — ret, o cihazin
    varligini ele verirdi. Golgeleme yine olmaz: `ozel` cihaz komutlari ve
    `ozel` rutinler eslestirmede once gelir (_komut_calistir)."""
    g = _g(g)

    def rutin_mu(liste):
        sonuc = komut_ev.eslestir(soz, g.cihazlar, liste)
        return sonuc is not None and sonuc["tur"] == "rutin"

    kalan = []
    for soz in tetikler:
        if not rutin_mu([("bu", [soz])]):
            raise rutin.Gecersiz(
                "“%s” sesle söylenemez: harf içermeli, en çok %d kelime"
                % (soz, komut_ev.MAKS_KELIME))
        if rutin_mu([("bu", kalan)]):
            continue    # ayni soz (buyuk/kucuk harf, noktalama farkiyla)
        if rutin_mu(rutin.tetik_listesi(digerleri)):
            raise rutin.Gecersiz("“%s” sözü başka bir rutinin tetiği" % soz)
        komut = komut_ev.eslestir(soz, g.cihazlar)
        if komut is not None and komut["tur"] == "hava":
            raise rutin.Gecersiz(
                "“%s” zaten hava durumu sorusu; başka bir söz seç" % soz)
        if komut is not None:
            raise rutin.Gecersiz(
                "“%s” zaten bir cihaz komutu; başka bir söz seç" % soz)
        kalan.append(soz)
    return kalan


def _rutin_yaz(degistir):
    """Rutin dosyasini kilit altinda oku-degistir-yaz; basariliysa calisan
    sunucunun rutinlerini yenisiyle degistirir.

    degistir(rutinler) -> sonuc: verilen sozlugu yerinde degistirir.
    Yeniden yukleme: _RUTINLER yeni sozluge cevrilir (eski sozluk yerinde
    DEGISTIRILMEZ — o sirada kosan rutin/istek eskisini guvenle okur).
    /rutin/<ad> ve /komut her istekte _RUTINLER'e baktigi icin yeni rutin
    ve yeni tetik sozleri yeniden baslatmadan gecerlidir."""
    global _RUTINLER
    if _RUTIN_DOSYASI is None:
        raise IstekHatasi(403, "rutin düzenleme bu sunucuda kapalı")
    with _RUTIN_KILIDI:
        try:
            # Dosya her seferinde yeniden okunur: elle yapilmis degisiklik
            # ezilmez. Dosya hic yoksa bellektekinden baslanir.
            guncel = (rutin.yukle(_RUTIN_DOSYASI) if _RUTIN_DOSYASI.exists()
                      else dict(_RUTINLER))
        except (OSError, ValueError):
            guncel = None
        if not isinstance(guncel, dict):
            raise IstekHatasi(500, "rutin dosyası okunamadı; elle "
                                   "düzeltilmeden değiştirilemez")
        sonuc = degistir(guncel)
        try:
            rutin.kaydet(guncel, _RUTIN_DOSYASI)
        except OSError as hata:
            print("rutin dosyasi yazilamadi: %s" % hata, file=sys.stderr)
            raise IstekHatasi(500, "rutin dosyası yazılamadı")
        _RUTINLER = guncel
    return sonuc


def _rutin_hazirla(govde, rutinler, kimlik, g=None):
    """Govdeyi denetler; temiz kaydi dondurur. kimlik: duzenlenen rutin
    (kendi tetikleri cakisma sayilmaz) ya da None (yeni). Adimlar yalniz
    gorunumdeki cihazlara gidebilir; tetikler yalniz gorunen rutinlerle
    karsilastirilir."""
    g = _g(g)
    try:
        kayit = rutin.dogrula(govde, _eylem_bilgileri(g))
        kayit["tetik"] = _tetikleri_denetle(
            kayit["tetik"],
            {ad: r for ad, r in rutinler.items()
             if ad != kimlik and g.rutin_gorur(r)}, g)
    except rutin.Gecersiz as hata:
        raise IstekHatasi(400, str(hata))
    return kayit


def _rutin_ekle(govde, g=None):
    g = _g(g)

    def ekle(rutinler):
        # Sinir gorunen rutinlerle sayilir: misafir, goremedigi rutinlerin
        # sayisini "dolu" yanitindan cikaramasin.
        gorunen = sum(1 for r in rutinler.values() if g.rutin_gorur(r))
        if gorunen >= rutin.RUTIN_SAYISI:
            raise IstekHatasi(400, "en çok %d rutin olabilir; önce birini sil"
                              % rutin.RUTIN_SAYISI)
        kayit = _rutin_hazirla(govde, rutinler, None, g)
        # Kimlik TUM rutinlere gore uretilir (gizli bir rutinin ustune
        # yazilmasin). Bilinen artik: gizli rutinle ayni baslik "_2" eki alir.
        kimlik = rutin.kimlik_uret(kayit["baslik"], rutinler)
        rutinler[kimlik] = kayit
        return kimlik, _rutin_kaydi(kimlik, kayit, g)
    return _rutin_yaz(ekle)


def _rutin_guncelle(kimlik, govde, g=None):
    g = _g(g)

    def guncelle(rutinler):
        if kimlik not in rutinler or not g.rutin_gorur(rutinler[kimlik]):
            raise IstekHatasi(404, "bilinmeyen rutin")
        kayit = _rutin_hazirla(govde, rutinler, kimlik, g)
        # Var olan kayit yerinde guncellenir: tanimadigimiz alanlar durur.
        rutinler[kimlik] = dict(rutinler[kimlik], **kayit)
        return kimlik, _rutin_kaydi(kimlik, rutinler[kimlik], g)
    return _rutin_yaz(guncelle)


def _rutin_sil(kimlik, g=None):
    g = _g(g)

    def sil(rutinler):
        if kimlik not in rutinler or not g.rutin_gorur(rutinler[kimlik]):
            raise IstekHatasi(404, "bilinmeyen rutin")
        del rutinler[kimlik]
    _rutin_yaz(sil)


def _komut_eslestir(metin, g):
    """Metni istegin gorunumunde cozer.

    Her seyi goren (izinli / yonetici / ses dinleyicisi) icin `ozel` olan
    once gelir: `ozel` bir cihaza giden komut ve `ozel` adimli rutinin
    tetigi, ayni sozu tasiyan baska bir rutinden ONCE eslesir. Misafir
    rutin yazabildigi icin (ve tetik denetimi onun gorunumuyle yapildigi
    icin) boyle bir cakismayi o uretebilir; ev sahibinin "kamerayı kapat"i
    yine kamerayi kapatmali."""
    tetikler = rutin.tetik_listesi(g.rutinler)
    if g.hepsi and g.ozel:
        dogrudan = komut_ev.eslestir(metin, g.cihazlar)
        if (dogrudan is not None and dogrudan["tur"] == "eylem"
                and any(kimlik in g.ozel for kimlik in dogrudan["cihazlar"])):
            return dogrudan
        tetikler = sorted(     # kararli siralama: ozel rutinler basa
            tetikler,
            key=lambda t: not _rutin_ozel_mu(g.rutinler[t[0]], g.ozel))
    return komut_ev.eslestir(metin, g.cihazlar, tetikler)


def _hava_cumlesi(gun):
    """Hava sorusunun sesli cevabi; HIC istisna firlatmaz."""
    if _HAVA is None:
        return hava_.ULASILAMIYOR
    return _HAVA.cumle(gun)


def _hava_ozeti():
    """GET /hava govdesi; servise ulasilamazsa 503 + tek cumle. Yanitta
    cihaz/kayit bilgisi yok: her duzeyde (misafir dahil) ayni."""
    try:
        if _HAVA is None:
            raise hava_.HavaYok("hava kaynagi kurulmadi")
        ozet = _HAVA.ozet()
    except hava_.HavaYok:
        raise IstekHatasi(503, hava_.ULASILAMIYOR)
    return dict(ozet, kaynak=hava_.KAYNAK)


# Sonucu sesli cevap olarak soylenecek eylemler (surucu Turkce cumle doner)
SOZLU_EYLEMLER = ("ozet",)
# ... cihaz adi eklenmeden, oldugu gibi soylenenler ("Makineyi
# hazırlıyorum. Fincanı koyunca panelden başlat.")
TAM_SOZLU_EYLEMLER = ("kahve_yap",)


def _komut_calistir(metin, g=None, olanlar=None):
    """/komut govdesi: eslesirse sesli cevap metni, eslesmezse None.
    Yalniz gorunumdeki cihazlar ve rutinler eslesir / calisir.

    olanlar: verilirse (liste) BASARILI isler eklenir — ("cihaz", kimlik,
    eylem, deger) ya da ("rutin", ad, sonuc); `degisen` bundan kurulur
    (_degisen_kur). Donen metin ayni kalir."""
    g = _g(g)
    sonuc = _komut_eslestir(metin, g)
    if sonuc is None:
        return None
    if sonuc["tur"] == "rutin":
        r_sonuc = _rutin_calistir(sonuc["ad"], g=g)
        if olanlar is not None:
            olanlar.append(("rutin", sonuc["ad"], r_sonuc))
        return r_sonuc["ozet"]
    if sonuc["tur"] == "hava":
        # internetten bilgi: cihaz yok, ev agi kapisi (_ulasilamayanlar)
        # burada aranmaz — evde degilken de bu makine hava sorabilir
        return _hava_cumlesi(sonuc["gun"])
    # (eslesen cihazlar zaten gorunumden: gizli cihaz buraya hic gelmez)
    atlanan = _ulasilamayanlar(sonuc["cihazlar"])
    if atlanan and len(atlanan) == len(sonuc["cihazlar"]):
        return EVDE_DEGIL       # hicbir cihaza hicbir sey gitmedi
    kotu, yapamayan, sozler, reddedilen = [], [], [], []
    yapan = 0
    for kimlik in sonuc["cihazlar"]:
        if kimlik in atlanan:
            continue
        try:
            donen = g.suruculer[kimlik].eylem(sonuc["eylem"], sonuc["deger"])
            yapan += 1
            if sonuc["eylem"] == "kapat":
                _KAPANMA.iptal(kimlik)      # sesle kapatildi
            if olanlar is not None:
                olanlar.append(("cihaz", kimlik, sonuc["eylem"],
                                sonuc["deger"]))
            # `ozet` gibi SOZ donduren eylem: "tamam" yerine o soylenir
            if sonuc["eylem"] in SOZLU_EYLEMLER and isinstance(donen, str):
                sozler.append("%s %s" % (g.cihazlar[kimlik]["ad"], donen))
            elif (sonuc["eylem"] in TAM_SOZLU_EYLEMLER
                  and isinstance(donen, str)):
                sozler.append(donen.rstrip("."))
        except (KeyError, isik.DesteklenmiyorHatasi):
            # Surucu bu eylemi bilmiyor ya da bu cihaz onu yapamiyor (beyaz
            # ampulde renk) — cihaz saglikli, komut ona uymuyor.
            yapamayan.append(g.cihazlar[kimlik]["ad"])
        except Exception as hata:
            if getattr(hata, "soylenir", False):
                # Surucu istegi anladi ama cihaz o an uygun degil ("süpürge
                # duraklatılmış değil"): mesaj soylenebilir bir cumle;
                # "cevap vermedi" demek yaniltirdi (bkz. dreame.py
                # SupurgeUygunDegil).
                reddedilen.append(_temiz(hata))
                continue
            print("komut hatasi (%s/%s): %s" % (kimlik, sonuc["eylem"], hata),
                  file=sys.stderr)
            kotu.append(g.cihazlar[kimlik]["ad"])
    _durum_unut(sonuc["cihazlar"])
    parcalar = list(reddedilen)
    if yapamayan:
        parcalar.append("%s bunu yapamıyor" % " ve ".join(yapamayan))
    if kotu:
        parcalar.append("%s cevap vermedi" % " ve ".join(kotu))
    if reddedilen and not kotu and not yapamayan:
        cevap = ". ".join(reddedilen)
    elif not parcalar:
        cevap = ". ".join(sozler) or "tamam"
    elif yapamayan and not kotu:
        cevap = " ve ".join(parcalar)
    elif not yapan:
        # hicbir cihaz yapmadi: "tamam" denmez ("Lambader cevap vermedi")
        cevap = ", ".join(parcalar)
    else:
        cevap = "tamam — ama %s" % ", ".join(parcalar)
    if atlanan:
        cevap = "%s. %s" % (cevap, _atlandi_cumlesi(atlanan, g))
    return cevap


# --- degisen: bas-konus turunda hangi cihaz neye dondu (ev/degisen.py) ---

def _durumlari_oku(kimlikler, g, sure=None):
    """{kimlik: durum} — yazmadan sonra, ayni anda, en cok `sure` sn (vars.
    DEGISEN_OKUMA_SN). Gec kalan / hata veren cihaz sonuca girmez (ozet
    komuttan); okuma arkada biterse yalniz onbellege yazar (_durum_oku)."""
    sure = DEGISEN_OKUMA_SN if sure is None else sure
    sonuc = {}

    def oku(kimlik):
        try:
            kod, yanit = _durum_oku(kimlik, g)
        except Exception:
            return
        if kod == 200 and isinstance(yanit.get("durum"), dict):
            sonuc[kimlik] = yanit["durum"]

    isler = [threading.Thread(target=oku, args=(k,), daemon=True)
             for k in kimlikler]
    for is_ in isler:
        is_.start()
    son = time.monotonic() + sure
    for is_ in isler:
        is_.join(max(0.0, son - time.monotonic()))
    return dict(sonuc)


def _degisen_cihazlar(isler, g):
    """isler: [(kimlik, eylem, deger)] BASARILI eylemler -> degisen
    kayitlari [{"kimlik", "ad", "tur", "ozet"}]. Yalniz istegin gorunumu."""
    adaylar = []
    for kimlik, eylem, deger in isler:
        if kimlik not in g.suruculer or not g.gorur(kimlik):
            continue
        nesne = g.suruculer[kimlik]
        bilgiler = panel_bilgi.eylem_bilgisi(nesne,
                                             surucu.eylem_listesi(nesne))
        if not degisen_.degistirir_mi(eylem, bilgiler.get(eylem)):
            continue
        adaylar.append((kimlik, eylem, deger, bilgiler))
    okunacak = list(dict.fromkeys(
        kimlik for kimlik, eylem, deger, bilgiler in adaylar
        if "durum" in bilgiler
        and degisen_.durum_gerekir_mi(eylem, deger, bilgiler.get(eylem))))
    durumlar = _durumlari_oku(okunacak, g) if okunacak else {}
    kayitlar = []
    for kimlik, eylem, deger, bilgiler in adaylar:
        c = g.cihazlar.get(kimlik, {})
        degisen_.birlestir(kayitlar, [{
            "kimlik": kimlik,
            "ad": degisen_.kisalt(c.get("ad") or kimlik, degisen_.AD_SINIRI),
            "tur": str(c.get("tur") or "diger"),
            "ozet": degisen_.ozet(eylem, deger, durumlar.get(kimlik),
                                  bilgiler)}])
    return kayitlar


def _degisen_rutin(ad, sonuc, g):
    """Kosan rutin: TEK kayit {"tur": "rutin", "ozet": "6 cihaz",
    "cihazlar": [...]}. Sayi, gercekten calisan adimlarin cihazlarindan
    (atlanan / hata veren yok); adimlar zaten istegin gorunumuyle suzulu."""
    cihazlar = []
    for a in sonuc.get("adimlar") or []:
        kimlik = a.get("cihaz")
        if (a.get("tamam") and not a.get("atlandi")
                and kimlik in g.cihazlar and g.gorur(kimlik)
                and degisen_.degistirir_mi(a.get("eylem"))
                and kimlik not in cihazlar):
            cihazlar.append(kimlik)
    if not cihazlar:
        return []
    r = g.rutinler.get(ad) or {}
    return [{"kimlik": ad, "tur": "rutin",
             "ad": degisen_.kisalt(r.get("baslik") or ad, degisen_.AD_SINIRI),
             "ozet": degisen_.rutin_ozeti(len(cihazlar)),
             "cihazlar": cihazlar[:degisen_.LISTE_SINIRI * 4]}]


def _degisen_kur(olanlar, g):
    """_komut_calistir'in `olanlar`i -> degisen listesi."""
    kayitlar = []
    cihaz_isleri = [o[1:] for o in olanlar if o[0] == "cihaz"]
    if cihaz_isleri:
        degisen_.birlestir(kayitlar, _degisen_cihazlar(cihaz_isleri, g))
    for o in olanlar:
        if o[0] == "rutin":
            degisen_.birlestir(kayitlar, _degisen_rutin(o[1], o[2], g))
    return kayitlar


def _degisen_suz(liste, g):
    """/konus yanitindaki `degisen`, telefona gitmeden SON KAPI: istegin
    gorunumunde olmayan cihaz / rutin, beklenmeyen alan ve tur dusulur.
    Dinleyici ayni duzeyle sordugu icin normalde hicbir sey dusmez."""
    temiz = []
    if not isinstance(liste, list):
        return temiz
    for k in liste[:degisen_.LISTE_SINIRI]:
        if not isinstance(k, dict):
            continue
        kimlik, ad, tur, ozet = (k.get("kimlik"), k.get("ad"), k.get("tur"),
                                 k.get("ozet"))
        if not all(isinstance(x, str) and x for x in (kimlik, ad, tur, ozet)):
            continue
        kayit = {"kimlik": kimlik, "ad": degisen_.kisalt(ad, degisen_.AD_SINIRI),
                 "tur": tur[:20], "ozet": degisen_.kisalt(ozet)}
        if tur == "rutin":
            if kimlik not in g.rutinler:
                continue
            kayit["cihazlar"] = [c for c in k.get("cihazlar") or []
                                 if isinstance(c, str) and c in g.cihazlar
                                 and g.gorur(c)]
        elif kimlik not in g.cihazlar or not g.gorur(kimlik):
            continue
        temiz.append(kayit)
    return temiz


# --- istek kapisi ---

def _host_gecerli(host):
    """Host basligi IP, tek parcali ad (localhost, evpi) ya da .local ad
    olmali. Disaridaki bir alan adi bu makinenin IP'sine cevrilip tarayiciya
    "ayni site" dedirtilemesin (DNS rebinding) diye."""
    if not host:
        return True  # tarayici degil (HTTP/1.0 istemcisi)
    ad = host.strip().lower()
    if ad.startswith("["):                # [::1]:8757
        ad = ad[1:].split("]")[0]
    elif ad.count(":") == 1:              # ad:port
        ad = ad.rsplit(":", 1)[0]
    try:
        ipaddress.ip_address(ad)
        return True
    except ValueError:
        pass
    return ("." not in ad or ad.endswith(".local")
            or ad == socket.gethostname().lower())


def _origin_gecerli(origin, host):
    """Tarayici POST'ta sayfanin geldigi yeri Origin'de soyler. Baska bir
    siteden geliyorsa (Host'la uyusmuyorsa) reddedilir; Origin'siz istek
    tarayici disi istemcidir (ses servisi) ve gecer."""
    if origin is None:
        return True
    return bool(host) and urlparse(origin).netloc.lower() == host.lower()


class Istek(BaseHTTPRequestHandler):
    timeout = ISTEK_ZAMANASIMI_SN
    server_version = "ev"
    sys_version = ""
    _kim = None     # bu istegin sahibi (erisim.Kimlik); _isle sifirlar
    g = None        # bu istegin gorunumu (Gorunum); _isle kurar
    _govde_okundu = False   # _govde cagrildi mi; _isle sifirlar

    # --- erisim ---

    def _istemci(self):
        """Istegi gonderenin adresi — YALNIZ soketten (basliklara guvenilmez:
        X-Forwarded-For gibi bir baslik "ben bu makineyim" diyemez).
        Karsi ucun TEK okundugu yer: ev kapisi da erisim duzeyi de buradan
        gecer (bkz. _uclar)."""
        return self.client_address[0]

    def _uclar(self):
        """(karsi ucun adresi, baglantinin bizdeki ucu) — YALNIZ soketten.
        Hem "bu makine mi" (ev kapisi) hem duzey bunlardan cikar; hicbir
        baslik (X-Forwarded-For vb.) adres yerine gecmez. Bizdeki uc
        okunamazsa None: o zaman yalniz loopback "bu makine" sayilir."""
        try:
            yerel = self.connection.getsockname()[0]
        except OSError:
            yerel = None
        return self._istemci(), yerel

    def _bu_makineden(self):
        return bu_makine(*self._uclar())

    def _ev_lanindan(self):
        """Istek ev agindaki BASKA bir cihazdan mi (kahve baslatmak gibi
        yalniz evden eylemler)? Yalniz soketten (_uclar); vekil basligi
        varsa hayir (bkz. erisim.ev_lani_mi)."""
        try:
            es, yerel = self._uclar()
            return erisim_.ev_lani_mi(
                es, yerel, vekil=erisim_.vekil_basligi_var(
                    self.headers.keys()), ag=_ev_aglari())
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return False

    def _kimlik(self):
        """Istegin sahibi; istek basina bir kez taninir (ziyaret de o an
        not edilir). Her hata / beklenmeyen deger misafirdir."""
        if self._kim is None:
            kim = None
            try:
                es, yerel = self._uclar()
                kim = _ERISIM.tani(
                    es, yerel, ua=self.headers.get("User-Agent"),
                    vekil=erisim_.vekil_basligi_var(self.headers.keys()),
                    # yalniz bu makinenin istegini INDIRIR (dinleyicinin
                    # ev halki turu); baska istekte yok sayilir
                    dusur=self.headers.get(erisim_.DUSURME_BASLIGI))
            except Exception:
                traceback.print_exc(file=sys.stderr)
            if (not isinstance(kim, erisim_.Kimlik)
                    or kim.duzey not in erisim_.DUZEYLER):
                kim = erisim_.Kimlik(erisim_.MISAFIR, None, None)
            self._kim = kim
        return self._kim

    def _duzey(self):
        """"yonetici" | "izinli" | "misafir" (bkz. ev/erisim.py)."""
        return self._kimlik().duzey

    def _yonetici_olmali(self):
        """Yalniz bu makineden gelen istek gecer; baskasi bilinmeyen yolla
        AYNI yaniti alir (yolun varligi bile belli olmaz)."""
        if self._duzey() != erisim_.YONETICI:
            raise IstekHatasi(404, "boyle bir yol yok")

    def _erisim_ozeti(self):
        """GET /erisim. Misafire yalniz duzeyi: MAC, adres, kilit yok."""
        kim = self._kimlik()
        if kim.duzey == erisim_.MISAFIR:
            return {"duzey": erisim_.MISAFIR}
        ozet = {"duzey": kim.duzey, "ad": kim.ad}
        if kim.duzey == erisim_.YONETICI:
            ozet["kilit"] = bool(_ERISIM.kilit)
        return ozet

    def _erisim_govdesi(self, alanlar, istege_bagli=()):
        """Yonetim ucunun govdesi: kucuk JSON nesnesi, TAM bu alanlarla
        (istege_bagli olanlar bulunabilir de)."""
        govde = self._json_govde(ERISIM_GOVDE_SINIRI)
        if (not isinstance(govde, dict)
                or not set(alanlar) <= set(govde)
                or not set(govde) <= set(alanlar) | set(istege_bagli)):
            raise IstekHatasi(400, "gövde yalnız şu alanları taşımalı: "
                              + ", ".join(alanlar))
        return govde

    def _erisim_degistir(self, yol):
        """POST /erisim/izin {"mac", "ad"} | /erisim/kaldir {"mac"}."""
        self._yonetici_olmali()     # govde okunmadan: bilinmeyen yol gibi
        try:
            if yol == "/erisim/izin":
                # duzey (istege bagli): yoksa var olan giriste korunur, yeni
                # giris izinli; panelin "Geri al"i kaldirilani duzeyiyle
                # geri yazar (ev halki izinliye yukselmesin)
                govde = self._erisim_govdesi(("mac", "ad"), ("duzey",))
                if "duzey" in govde:
                    erisim_.duzey_dogrula(govde["duzey"])
                cihaz = _ERISIM.izin_ver(govde["mac"], govde["ad"],
                                         govde.get("duzey"))
                self._gonder(200, {"tamam": True, "cihaz": cihaz})
            else:
                govde = self._erisim_govdesi(("mac",))
                if not _ERISIM.kaldir(govde["mac"]):
                    raise IstekHatasi(404, "bu cihaz izin listesinde yok")
                self._gonder(200, {"tamam": True})
        except erisim_.Gecersiz as hata:
            raise IstekHatasi(400, str(hata))
        except OSError as hata:
            print("erisim dosyasi yazilamadi: %s" % hata, file=sys.stderr)
            raise IstekHatasi(500, "erişim dosyası yazılamadı")

    def _kilitli(self, yol, post):
        """Kilit kipinde misafire verilen tek yanit."""
        if post:
            self.close_connection = True    # govde okunmadi
        if not post and yol in ("/", "/yeni"):
            self._gonder(403, KILIT_SAYFASI, "text/html")
        else:
            self._gonder(403, {"hata": KILIT_MESAJI,
                               "duzey": erisim_.MISAFIR})

    # --- govde / yanit ---

    def _govde(self, sinir=GOVDE_SINIRI):
        """Istek govdesi (bayt). Boy basligi bozuksa 400, sinirdan buyukse
        govde hic okunmadan 413."""
        ham = self.headers.get("Content-Length")
        if ham is None:
            return b""
        self._govde_okundu = True       # (_govde_at ikinci kez okumasin)
        if not ham.strip().isdigit():
            raise IstekHatasi(400, "gecersiz Content-Length")
        boy = int(ham)
        if boy > sinir:
            self.close_connection = True
            # Makul boydaki fazlalik okunup atilir ki istemci 413'u temiz
            # alsin (okunmamis veriyle kapanan soket yaniti dusurebilir);
            # daha buyugu hic okunmaz.
            kalan = boy if boy <= ATILAN_SINIRI else 0
            while kalan > 0:
                parca = self.rfile.read(min(kalan, 65536))
                if not parca:
                    break
                kalan -= len(parca)
            raise IstekHatasi(413, "govde cok buyuk")
        return self.rfile.read(boy)

    def _gonder(self, kod, govde, tip="application/json"):
        if not isinstance(govde, (str, bytes)):
            govde = json.dumps(govde, ensure_ascii=False)
        if isinstance(govde, str):
            govde = govde.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tip if tip.startswith("image/")
                         else tip + "; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if tip == "text/html":
            self.send_header("Content-Security-Policy", SAYFA_CSP)
        self.end_headers()
        self.wfile.write(govde)

    def _ev_kapisi(self):
        """Bu bilgisayar KESIN ev aginda degilken (baskasinin agindayiz,
        panelin sifresi yok) yalniz bu makinenin kendisine cevap verilir.
        Her yol, her yontem ayni sabit yaniti alir: cihaz verisi yok,
        "boyle bir cihaz var mi" sorusu cevaplanmaz, govde kullanilmaz,
        hicbir sey baslamaz. Emin olunamayan durumlarda (evde VPN) engel yoktur.

        Kim-ne-gorebilir denetimi (self._duzey(), ev/erisim.py) _isle'de
        bu kapidan ve Host / Origin denetiminden (_kapi) SONRA gelir; bu
        kapi ikisinden de once kalir: evde degilken izinli cihaz da
        reddedilir, kimse taninmaz (komsu tablosu okunmaz, ziyaret
        yazilmaz)."""
        if not self._bu_makineden() and _evde_degil():
            try:
                self._govde()   # okunup ATILIR: yanit istemciye temiz ulassin
            except IstekHatasi:
                pass
            raise IstekHatasi(403, ISTEMCI_REDDI)

    def _kapi(self, post):
        host = self.headers.get("Host")
        if not _host_gecerli(host):
            raise IstekHatasi(403, "bu adla erisim kapali; IP adresiyle gir")
        if post and not _origin_gecerli(self.headers.get("Origin"), host):
            raise IstekHatasi(403, "baska siteden gelen istek reddedildi")

    def _isle(self, yonlendir, post):
        self._kim = self.g = None   # ayni baglantidaki onceki istekten kalmasin
        self._govde_okundu = False
        try:
            # Kapilarin sirasi (degistiren: tests/test_sunucu_erisim_evde.py
            # ve test_sunucu_erisim.py'deki kilit / Host sirasi testi):
            # 1) ev kapisi: kesin evde degilken yabanciya hicbir sey —
            #    duzeye bakilmaz, kimse taninmaz, ziyaret yazilmaz.
            self._ev_kapisi()
            # 2) Host / Origin: ucuz ve durumsuz denetim ONCE. Tutmayan
            #    istek (DNS rebinding, baska sitenin tarayici istegi) hicbir
            #    durum okumaz / yazmaz: komsu tablosuna bakilmaz, ziyaret
            #    yazilmaz, kilit yaniti da verilmez. Her duzeyde gecerli.
            self._kapi(post)
            # Yol oldugu gibi karsilastirilir; "?"/"#" sonrasi atilir.
            # Hicbir dal yoldan dosya adi turetmez.
            yol = self.path.split("?", 1)[0].split("#", 1)[0]
            # 3) erisim, HER yoldan once, tek yerde: istegin sahibi taninir
            #    (ziyaret not edilir), kilit kipinde misafir burada durur.
            duzey = self._duzey()
            if duzey == erisim_.MISAFIR and _ERISIM.kilit:
                self._kilitli(yol, post)
                return
            # 4) geri kalan her sey yalniz istegin kendi gorunumuyle calisir.
            self.g = _gorunum(duzey)
            yonlendir(yol)
        except IstekHatasi as hata:
            self._gonder(hata.kod, {"hata": hata.mesaj})
        except (TimeoutError, ConnectionError):
            self.close_connection = True  # istemci yarida birakti
        except Exception:
            # Ayrinti yalniz sunucunun terminaline; istemciye sabit mesaj.
            traceback.print_exc(file=sys.stderr)
            self._gonder(500, {"hata": "sunucu hatasi"})

    # --- kamera (butun kamera baglantisi bu blokta; ayrinti ev/kamera.py) ---

    kamera = None   # ev.kamera.Kamera | None; calistir() kurar

    def _kamera(self, yontem, yol):
        """/kamera yollari -> islendi mi. False donerse istek siradan
        yonlendirmeye duser ve "boyle bir yol yok" alir: kamerayi goremeyen
        icin kamera, hic olmayan bir yolla AYNI gorunur (ayni kod, ayni govde).

        Kim gorur: yalniz her seyi goren gorunum (yonetici / izinli) ve
        kamera o gorunumun kaydindaysa — karar YALNIZ self.g'den (burada
        adres okunmaz). Sonra ev agi: kesin evde degilken 503; go2rtc
        baslatilmaz, calisiyorsa durdurulur. Istemcinin sorgusundan yalniz
        `id` ve `n` alinir (sorgu_coz)."""
        from ev import kamera as kamera_
        kam, g = Istek.kamera, _g(self.g)
        if kam is None or not (yol == "/kamera"
                               or yol.startswith("/kamera/")):
            return False
        if (not g.hepsi or kam.kimlik not in g.cihazlar
                or not kamera_.ayni_kaynak(self.headers)):
            return False
        govde = self._govde() if yontem == "POST" else b""
        if _ulasilamayanlar([kam.kimlik]):
            kam.kapat()
            raise IstekHatasi(503, EVDE_DEGIL)
        try:
            yanit = kam.istek_isle(yontem, yol,
                                   kamera_.sorgu_coz(self.path), govde)
        finally:
            if yontem == "POST":    # kamera karti da eski durumu gostermesin
                _durum_unut([kam.kimlik])
        if yanit.durum == 404 and yanit.govde == kamera_.YOK.govde:
            return False
        if not isinstance(yanit.govde, bytes):
            self._gonder(yanit.durum, yanit.govde)
            return True
        self.send_response(yanit.durum)      # ikili: tur oldugu gibi
        self.send_header("Content-Type", yanit.tip)
        self.send_header("Content-Length", str(len(yanit.govde)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(yanit.govde)
        return True

    def do_GET(self):
        self._isle(self._get, post=False)

    def do_POST(self):
        self._isle(self._post, post=True)

    def _get(self, yol):
        if self._kamera("GET", yol):
            return
        if yol == "/" or yol == "/yeni":     # /yeni: eski adres, ayni sayfa
            self._gonder(200, (KOK / PANEL_DOSYASI).read_bytes(),
                         "text/html")
        elif yol.startswith("/simge/"):
            dosya = SIMGELER.get(yol)
            if dosya is None:
                raise IstekHatasi(404, "boyle bir simge yok")
            self._gonder(200, (SIMGE_DIZINI / dosya).read_bytes(),
                         "image/png")
        elif yol.startswith("/logo/"):
            self._logo(yol[len("/logo/"):])
        elif yol == "/manifest.webmanifest":
            self._gonder(200, MANIFEST, "application/manifest+json")
        elif yol == "/surum":
            self._gonder(200, {"panel": panel_surumu()})
        elif yol == "/cihazlar":
            self._gonder(200, _cihaz_ozeti(self.g))
        elif yol == "/rutinler":
            self._gonder(200, _rutin_ozeti(self.g))
        elif yol == "/odalar":
            self._gonder(200, _oda_ozeti(self.g))
        elif yol.startswith("/kroki/"):
            ozet = _kroki_ozeti(unquote(yol[len("/kroki/"):]), self.g)
            if ozet is None:
                raise IstekHatasi(404, "bu odanin krokisi yok")
            self._gonder(200, ozet)
        elif yol.startswith("/harita/"):
            self._harita(yol[len("/harita/"):])
        elif yol == "/saglik":
            self._gonder(200, _saglik_ozeti(self.g))
        elif yol == "/onar":
            self._gonder(200, _onar_ozeti(self.g))
        elif yol.startswith("/durum/"):
            kimlik = unquote(yol[len("/durum/"):])
            # Once gorunum: `ozel` cihaz misafirde hic yok (404), 503 ile
            # "var ama ulasilamiyor" denmez.
            if kimlik not in self.g.suruculer:
                raise IstekHatasi(404, "bilinmeyen cihaz")
            if _ulasilamayanlar([kimlik]):
                # onbellege de bakilmaz/yazilmaz: evdeki son durum "simdiki"
                # gibi sunulmasin, eve donunce ilk soru cihaza gitsin
                raise IstekHatasi(503, EVDE_DEGIL)
            self._gonder(*_kapanma_ekli(kimlik,
                                        *_durum_oku(kimlik, self.g)))
        elif yol.startswith("/menu/"):
            self._gonder(*_menu_oku(unquote(yol[len("/menu/"):]), self.g))
        elif yol == "/erisim":
            self._gonder(200, self._erisim_ozeti())
        elif yol == "/erisim/cihazlar":
            self._yonetici_olmali()
            self._gonder(200, _ERISIM.liste())
        elif yol == "/hava":
            self._gonder(200, _hava_ozeti())
        else:
            raise IstekHatasi(404, "boyle bir yol yok")

    # --- supurge haritasi (bkz. ev/supurge_harita.py) ---

    def _harita(self, kalan):
        """GET /harita/<kimlik> (duragan, ETag), /harita/<kimlik>/canli,
        /harita/<kimlik>/teshis (yalniz yonetici; ?canli=1 bir canli kare
        ister). Misafir bilinmeyen yolla AYNI 404'u alir: ev plani ozel
        (gorenler: yonetici / izinli / ev halki)."""
        from ev import supurge_harita
        if self._duzey() == erisim_.MISAFIR:
            raise IstekHatasi(404, "boyle bir yol yok")
        parcalar = [unquote(p) for p in kalan.split("/")]
        if len(parcalar) > 2 or (len(parcalar) == 2 and parcalar[1] not in (
                "canli", "teshis")):
            raise IstekHatasi(404, "boyle bir yol yok")
        kimlik = parcalar[0]
        nesne = self.g.suruculer.get(kimlik)
        if nesne is None or not supurge_harita.destekler(nesne):
            raise IstekHatasi(404, "bu cihazin haritasi yok")
        servis = supurge_harita.servis(kimlik, nesne)
        evde = not _ulasilamayanlar([kimlik])
        if len(parcalar) == 1:
            yanit = servis.statik(bulut=evde)
            istenen = (self.headers.get("If-None-Match") or "").strip('" ')
            if yanit["etag"] and yanit["durum"] == "tamam" \
                    and istenen == yanit["etag"]:
                self.send_response(304)
                self.send_header("ETag", '"%s"' % yanit["etag"])
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            govde = json.dumps(yanit, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type",
                             "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(govde)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if yanit["etag"]:
                self.send_header("ETag", '"%s"' % yanit["etag"])
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(govde)
        elif parcalar[1] == "canli":
            hal = None
            if evde:
                kod, durum = _durum_oku(kimlik, self.g)
                if kod == 200 and isinstance(durum.get("durum"), dict):
                    hal = durum["durum"].get("hal")
            self._gonder(200, servis.canli(hal))
        else:
            self._yonetici_olmali()
            canli_iste = "canli=1" in (self.path.split("?", 1) + [""])[1]
            self._gonder(200, servis.teshis(canli_iste=canli_iste and evde,
                                                bulut=evde))

    def _json_govde(self, sinir=GOVDE_SINIRI):
        """Yalniz JSON: baska icerik turu 415, cozulemeyen govde 400."""
        tur = (self.headers.get("Content-Type") or "").split(";")[0]
        if tur.strip().lower() != "application/json":
            self._govde(sinir)
            raise IstekHatasi(415, "govde application/json olmali")
        try:
            return json.loads(self._govde(sinir).decode("utf-8"))
        except ValueError:  # UnicodeDecodeError da ValueError'dur
            raise IstekHatasi(400, "gecersiz JSON")

    def _rutin_duzenle(self, kalan):
        """POST /rutinler[/<kimlik>[/sil]]. Kimlik yalniz rutin sozlugunde
        aranir; once "/" ile bolunur, sonra cozulur ("%2f" parca acamaz)."""
        if kalan is None:
            kimlik, kayit = _rutin_ekle(self._json_govde(), self.g)
            self._gonder(201, {"tamam": True, "kimlik": kimlik,
                               "rutin": kayit})
            return
        parcalar = [unquote(p) for p in kalan.split("/")]
        if parcalar[0] not in self.g.rutinler:
            raise IstekHatasi(404, "bilinmeyen rutin")
        if len(parcalar) == 1:
            kimlik, kayit = _rutin_guncelle(parcalar[0], self._json_govde(),
                                            self.g)
            self._gonder(200, {"tamam": True, "kimlik": kimlik,
                               "rutin": kayit})
        elif len(parcalar) == 2 and parcalar[1] == "sil":
            self._govde()
            _rutin_sil(parcalar[0], self.g)
            self._gonder(200, {"tamam": True})
        else:
            raise IstekHatasi(404, "boyle bir yol yok")

    def _post(self, yol):
        if self._kamera("POST", yol):
            return
        if yol.startswith("/eylem/"):
            self._eylem(yol[len("/eylem/"):])
        elif yol.startswith("/kapanma/"):
            # Once "/" ile bol, sonra coz; `ozel` cihaz misafirde hic yok
            parcalar = [unquote(p) for p in yol[len("/kapanma/"):].split("/")]
            if len(parcalar) != 1 or parcalar[0] not in self.g.suruculer:
                raise IstekHatasi(404, "bilinmeyen cihaz")
            self._gonder(200, _kapanma_kur(parcalar[0], self._json_govde(),
                                           self.g))
        elif yol.startswith("/isaretci/"):
            self._isaretci(yol[len("/isaretci/"):])
        elif yol.startswith("/rutin/"):
            ad = unquote(yol[len("/rutin/"):])
            r = self.g.rutinler.get(ad)
            if r is None:
                raise IstekHatasi(404, "bilinmeyen rutin: " + ad[:AD_SINIRI])
            self._govde()
            self._gonder(200, _rutin_calistir(ad, r, self.g))
        elif yol == "/rutinler":
            self._rutin_duzenle(None)
        elif yol.startswith("/rutinler/"):
            self._rutin_duzenle(yol[len("/rutinler/"):])
        elif yol == "/onar":
            self._govde()   # govde okunup atilir: istekten hicbir sey alinmaz
            basladi = _TAKIP.elle_baslat()
            self._gonder(202, dict(_onar_ozeti(self.g), basladi=basladi))
        elif yol == "/komut":
            metin = self._komut_metni()
            olanlar = [] if self._degisen_istendi() else None
            cevap = _komut_calistir(metin, self.g, olanlar)
            if cevap is None:
                raise IstekHatasi(404, "eslesme yok")
            yanit = {"cevap": cevap}
            if olanlar:
                degisen = _degisen_kur(olanlar, self.g)
                if degisen:
                    yanit["degisen"] = degisen
            self._gonder(200, yanit)
        elif yol == "/komut/dene":
            # Kuru kosu (dinleyicinin erken denemesi): ayni gorunumle (self.g)
            # yalniz eslestirir; hicbir surucu / rutin / hava cagrisi yok.
            # Yanitta ne eslestigi de yok: yalniz evet (200) ya da 404. Ayri
            # yol: bu yolu bilmeyen eski sunucu 404 doner, komutu CALISTIRMAZ.
            if _komut_eslestir(self._komut_metni(), self.g) is None:
                raise IstekHatasi(404, "eslesme yok")
            self._gonder(200, {"eslesti": True})
        elif yol == "/soz":
            self._soz()
        elif yol == "/konus":
            self._konus()
        elif yol == "/erisim/izin":
            self._erisim_degistir(yol)
        elif yol == "/erisim/kaldir":
            self._erisim_degistir(yol)
        else:
            self._govde_at()
            raise IstekHatasi(404, "boyle bir yol yok")

    def _govde_at(self):
        """Kullanilmayan govdeyi okuyup atar (en cok ATILAN_SINIRI; daha
        buyugu okunmaz, baglanti kapanir). Okunmamis veriyle kapanan soket,
        hala gonderen istemciye yanit yerine baglanti sifirlamasi dusurur.
        Govde zaten okunduysa (kamera yolu okuyup geri cevirdiyse) bir sey
        yapmaz."""
        if self._govde_okundu:
            return
        try:
            self._govde(konus_.GOVDE_SINIRI)
        except IstekHatasi:
            pass

    def _soz(self):
        """POST /soz: /komut'un isi, bas-konus istemcilerinin bicimiyle —
        govde JSON ya da duz metin, yanit hep 200 (bkz. ev/soz.py). Kapilar
        ve gorunum /komut ile ayni yerden gecer (_isle, self.g)."""
        try:
            metin = soz_.metin_coz(self._govde(),
                                   self.headers.get("Content-Type"))
        except soz_.Gecersiz as hata:
            raise IstekHatasi(hata.kod, str(hata))
        cevap = _komut_calistir(metin, self.g)
        if cevap is None:
            print(soz_.anlasilmadi_satiri(metin), file=sys.stderr, flush=True)
        self._gonder(200, soz_.yanit(cevap))

    def _konus(self):
        """POST /konus: sesi denetleyip dinleyiciye iletir (sozlesme:
        ev/konus.py). Misafir bilinmeyen yolla AYNI 404'u alir: govdesi
        bilinmeyen yoldaki gibi okunup atilir, icine bakilmaz. Iletim
        surerken hicbir ev kilidi tutulmaz: dinleyici tur icinde /komut ve
        /eylem'e geri doner."""
        if not self._konusabilir():
            self._govde_at()
            raise IstekHatasi(404, "boyle bir yol yok")
        if not konus_.tur_gecerli(self.headers.get("Content-Type")):
            self._govde(konus_.GOVDE_SINIRI)
            raise IstekHatasi(415, "gövde audio/wav olmalı")
        govde = self._govde(konus_.GOVDE_SINIRI)
        try:
            konus_.wav_denetle(govde)
        except konus_.Gecersiz as hata:
            raise IstekHatasi(hata.kod, str(hata))
        if _KONUS is None:
            raise IstekHatasi(503, konus_.KAPALI)
        # Duzey dinleyiciye gider: ev halkinin turunda dinleyici bize
        # isaretle doner, Claude da `ozel` cihaza dokunamaz.
        kod, yanit = _KONUS(govde, self._duzey())
        if kod == 200 and isinstance(yanit, dict) and "degisen" in yanit:
            # son kapi: telefona yalniz bu istegin gorebildigi gider
            degisen = _degisen_suz(yanit.get("degisen"), self.g)
            yanit = {a: d for a, d in yanit.items() if a != "degisen"}
            if degisen:
                yanit["degisen"] = degisen
        self._gonder(kod, yanit)

    def _degisen_istendi(self):
        """Bas-konus turu mu soruyor (DEGISEN_BASLIGI: "1")?"""
        return (self.headers.get(DEGISEN_BASLIGI) or "").strip() == "1"

    def _komut_metni(self):
        """POST /komut ve /komut/dene govdesi: duz metin (utf-8 degilse 400,
        sinirdan buyukse 413 — ikisinde de ayni)."""
        try:
            return self._govde().decode("utf-8")
        except UnicodeDecodeError:
            raise IstekHatasi(400, "govde utf-8 degil")

    def _konusabilir(self):
        """Sesli sohbet (Claude / ElevenLabs parasi) kimde: misafir disi."""
        return self._duzey() != erisim_.MISAFIR

    # --- TV yapragi: dokunmatik yuzey + uygulama logolari (eylem degil) ---

    def _isaretci(self, kalan):
        """POST /isaretci/<kimlik>: sirali imlec / tus / yazi paketi. Kapilar
        /eylem'inkiyle ayni; durum onbellegi SILINMEZ (her parmak hareketinde
        /durum yeniden TV'ye gitmesin)."""
        kimlik = unquote(kalan) if "/" not in kalan else None
        nesne = self.g.suruculer.get(kimlik)  # `ozel` cihaz misafirde hic yok
        if nesne is None:
            self._govde()
            raise IstekHatasi(404, "bilinmeyen cihaz")
        if not callable(getattr(nesne, "isaretci", None)):
            self._govde()
            raise IstekHatasi(404, "bu cihazda dokunmatik yüzey yok")
        govde = self._json_govde()
        if not isinstance(govde, dict) or not isinstance(govde.get("o"),
                                                          list):
            raise IstekHatasi(400, "govde {\"o\": [...]} olmali")
        if _ulasilamayanlar([kimlik]):
            raise IstekHatasi(503, EVDE_DEGIL)
        try:
            nesne.isaretci(govde["o"])
        except ValueError as hata:
            raise IstekHatasi(400, _temiz(hata))
        except Exception as hata:
            if getattr(hata, "cihaz_kapali", False):
                self._gonder(503, {"hata": "Televizyon kapalı",
                                   "kapali": True})
                return
            raise IstekHatasi(502, _temiz(hata))
        self._gonder(200, {"tamam": True})

    def _logo(self, kalan):
        """GET /logo/<kimlik>/<uygulama>: surucunun diskte tuttugu logo.
        Cihaza gitmez (TV kapaliyken / evde degilken de gorunur). Once "/"
        ile bolunur, sonra cozulur; yoldan dosya adi turetilmez (depo
        kimligi ozetler)."""
        parcalar = [unquote(p) for p in kalan.split("/")]
        if len(parcalar) != 2 or not parcalar[1]:
            raise IstekHatasi(404, "boyle bir yol yok")
        nesne = self.g.suruculer.get(parcalar[0])
        if nesne is None:
            raise IstekHatasi(404, "bilinmeyen cihaz")
        logo = getattr(nesne, "logo", None)
        bulunan = logo(parcalar[1]) if callable(logo) else None
        if not bulunan:
            raise IstekHatasi(404, "logo yok")
        veri, tur = bulunan
        if tur not in ("image/png", "image/jpeg"):
            raise IstekHatasi(404, "logo yok")
        self.send_response(200)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(veri)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "private, max-age=3600")
        self.end_headers()
        self.wfile.write(veri)

    def _eylem(self, kalan):
        # Once "/" ile bol, sonra coz: "%2f" yeni bir yol parcasi acamasin.
        parcalar = [unquote(p) for p in kalan.split("/")]
        if len(parcalar) != 2:
            raise IstekHatasi(404, "yol bicimi")
        kimlik, eylem = parcalar
        suruculer = self.g.suruculer    # `ozel` cihaz misafirde hic yok
        if kimlik not in suruculer:
            raise IstekHatasi(404, "bilinmeyen cihaz: " + kimlik[:AD_SINIRI])
        govde = self._govde()
        deger = None
        if govde:
            try:
                cozulen = json.loads(govde.decode("utf-8"))
            except ValueError:  # UnicodeDecodeError da ValueError'dur
                cozulen = None
            if not isinstance(cozulen, dict):
                raise IstekHatasi(400, "gecersiz govde")
            deger = cozulen.get("deger")
            if not isinstance(deger, (str, int, float, type(None))):
                raise IstekHatasi(400, "deger sayi ya da metin olmali")
        nesne = suruculer[kimlik]
        if eylem in _yalniz_ev_agindan(nesne) and not self._ev_lanindan():
            # fincani goremeyiz: yalniz evdeki panel / uygulama baslatir
            mesaj = (getattr(nesne, "EV_AGI_MESAJI", None)
                     or "bu eylem yalnız ev ağından yapılır")
            if self._bu_makineden() and not erisim_.vekil_basligi_var(
                    self.headers.keys()):
                mesaj = getattr(nesne, "BU_MAKINE_MESAJI", None) or mesaj
            raise IstekHatasi(403, mesaj)
        if _ulasilamayanlar([kimlik]):
            raise IstekHatasi(503, EVDE_DEGIL)
        try:
            sonuc = suruculer[kimlik].eylem(eylem, deger)
        except KeyError:
            raise IstekHatasi(404, "bilinmeyen eylem: " + eylem[:AD_SINIRI])
        except surucu.DegerGerekli as hata:
            raise IstekHatasi(400, str(hata))
        except Exception as hata:
            raise IstekHatasi(502, _temiz(hata))
        finally:
            if eylem != "durum":
                _durum_unut([kimlik])
        if eylem == "kapat":
            _KAPANMA.iptal(kimlik)      # elle kapatildi: zamanlayici biter
        yanit = {"tamam": True}
        if sonuc is not None:
            yanit["sonuc"] = sonuc  # orn. durum() -> Claude okur
        if self._degisen_istendi():
            degisen = _degisen_cihazlar([(kimlik, eylem, deger)], self.g)
            if degisen:
                yanit["degisen"] = degisen
        self._gonder(200, yanit)

    def log_message(self, *args):
        pass


# --- baslatma ---

def lan_adresi():
    """Bu makinenin ev agindaki IP'si; bulunamazsa None.

    UDP soketinde connect() paket GONDERMEZ, yalniz "bu hedefe hangi
    arayuzden cikardim" sorusunu cekirdege sordurur; hedef (192.0.2.1,
    belgeleme icin ayrilmis adres) hic aranmaz. macOS ve Linux'ta ayni.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        adres = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if adres.startswith(("127.", "0.")) else adres


def adres_satirlari(host, port, lan=None):
    """Baslangicta yazilacak "nereden acilir" satirlari."""
    lan = lan or lan_adresi
    if host not in ("0.0.0.0", ""):
        not_ = "  (yalniz bu makine)" if host.startswith("127.") else ""
        return ["http://%s:%d%s" % (host, port, not_)]
    satirlar = ["http://127.0.0.1:%d  (bu makine)" % port]
    adres = lan()
    if adres:
        satirlar.append("http://%s:%d  (ev agindaki telefon/bilgisayar)"
                        % (adres, port))
    else:
        satirlar.append("ev agi adresi bulunamadi — bu makinenin IP'sini "
                        "ag ayarlarindan bak, sonuna :%d ekle" % port)
    return satirlar


def onarim_acik(ortam=os.environ):
    """EV_ONARIM=0: adres onarimi kapali (yalniz saglik yoklamasi; aga
    kesif/supurme paketi cikmaz, ogrenilen.json yazilmaz)."""
    return (ortam.get("EV_ONARIM") or "1").strip().lower() not in (
        "0", "hayir", "kapali", "false", "off")


def _ogrenilen_satirlari(cihazlar, ogrenilen):
    """Baslangicta: hangi cihaz cihazlar.json'daki adresten baska bir
    adresle (ogrenilen.json'dan) calisiyor."""
    satirlar = []
    for kimlik, giris in sorted(ogrenilen.items()):
        adres = giris.get("adres")
        if adres and cihazlar.get(kimlik, {}).get("adres") == adres:
            satirlar.append("%s: %s (cihazlar.json'da %s)"
                            % (kimlik, adres, giris.get("kayitli_adres")))
    return satirlar


def sunucu_olustur(port=PORT, host=None):
    return ThreadingHTTPServer((host or host_oku(), port), Istek)


def ev_agi_bagla(suruculer, ev_agi):
    """Kalici yerel oturum tutan suruculer (kahve makinesi) her baglanma
    girisiminden once ev agini sorar (`_ev_agi_bagla`); verilmezse hic
    baglanmazlar."""
    for nesne in suruculer.values():
        bagla = getattr(nesne, "_ev_agi_bagla", None)
        if bagla is not None:
            bagla(lambda: ev_agi.denetle().evde)


ILK_KURULUM_UYARISI = (
    "ev/cihazlar.json yok: servis cihazsiz (bos ev) aciliyor. Evini "
    "tanitmak icin ev/cihazlar.json'u bos ({}) olustur ve cihazlari birer "
    "birer ekle: her surucunun kayit bicimi ev/cihazlar.ornek.json'da "
    "(sende olan cihazin kaydini kopyala, DOLDUR yazan yerleri doldur, "
    "cihazin eslestirme aracini calistir; ev/README.md \"Kurulum\"). "
    "Rutinler ve oda adlari icin: ev/rutinler.ornek.json, "
    "ev/odalar.ornek.json.")


def kayit_ac():
    """calistir()'in kaydi -> (cihazlar, gizli, suruculer).

    cihazlar.json yoksa (ilk kurulum) servis BOS evle acilir ve ne
    yapilacagini yazar. Kayit okunamazsa / bicimsizse ya da bir cihazin
    surucusu kurulamazsa (orn. eslestirilmemis TV ya da klima: mesaj
    hangi araci calistiracagini soyler) yigin izi yerine tek satirlik
    neden yazilir ve servis 2 koduyla cikar."""
    try:
        try:
            cihazlar, gizli = kayit.yukle()
        except FileNotFoundError:
            print("  " + ILK_KURULUM_UYARISI, file=sys.stderr)
            cihazlar, gizli = {}, kayit.gizli_oku()
        return cihazlar, gizli, surucu.olustur(cihazlar, gizli)
    except (OSError, ValueError) as hata:
        print("Ev servisi acilamadi — ev/cihazlar.json ya da ev/gizli.json: "
              "%s" % hata, file=sys.stderr)
        raise SystemExit(2)


def calistir(port=PORT, host=None):
    global _ZAMANLAYICI, _MOD, _KAPANMA
    host = host or host_oku()
    try:
        ev_lani = ev_lani_ayari()
    except ValueError as hata:
        print("Ev servisi acilamadi — %s" % hata, file=sys.stderr)
        raise SystemExit(2)
    cihazlar, gizli, suruculer = kayit_ac()
    # Kamera kayitta KALIR ("ozel": gizlemeyi Gorunum yapar); goruntu gecidi
    # kayittaki surucuyu paylasir (ayrinti ev/kamera.py).
    from ev import kamera as kamera_
    Istek.kamera = kamera_.acilista_kur(cihazlar, gizli, suruculer)
    rutinler = rutin.yukle()
    konu = gizli.get("ntfy_konu")
    bildir = (lambda mesaj: saglik.ntfy_gonder(konu, mesaj)) if konu else None
    # Ev agi denetimi (ev/evagi.py): bu bilgisayar ev aginda oldugu
    # dogrulanmadikca yerel cihazlara hicbir sey gitmez. Onarim kapaliyken
    # (EV_ONARIM=0) yalniz okuyan haliyle saglik takibine verilir.
    ogrenilen = kayit.Ogrenilen()
    ag = ag_.Ag()
    ev_agi = evagi.EvAgi(ag, kalici=ogrenilen)
    ev_agi_bagla(suruculer, ev_agi)
    onarici = None
    if onarim_acik():
        onarici = onarim.Onarici(
            cihazlar, suruculer, ag=ag, kalici=ogrenilen, ev_agi=ev_agi,
            degisince=lambda kimlik: _durum_unut([kimlik]))
    takip = saglik.SaglikTakibi(
        suruculer, cihazlar, bildir=bildir, onarici=onarici,
        ev_agi=None if onarici is not None else ev_agi)
    # Kurulurken dosya okunmaz, komut kosmaz: ilk is agdan gelen ilk istekte.
    erisim = erisim_.Erisim(dosya=erisim_.dosya_yolu(KOK / "cihazlar.json"),
                            kilit=erisim_.kilit_acik())
    kur(cihazlar, gizli, suruculer, rutinler, takip,
        rutin_dosyasi=rutin.RUTIN_DOSYA, erisim=erisim,
        oda_dosyasi=KOK / "odalar.json", ev_lani=ev_lani,
        # kurulurken aga cikilmaz; ilk istek ilk hava sorusunda
        hava=hava_.ortamdan(),
        # yalniz 127.0.0.1'deki dinleyiciye; SES_KONUS_PORT=0 ise kapali
        konus=(konus_.Iletici(konus_.port_oku())
               if konus_.port_oku() else None))
    saglik.dongu_baslat(takip)
    s = sunucu_olustur(port, host)
    # Zamanli rutinler: port alindiktan SONRA baslar (ikinci bir kopya port
    # hatasiyla cikar, rutin atesleyemez), POST /rutin/<ad> ile ayni islevi
    # cagirir. Ev aginda oldugu DOGRULANMADAN (evde is True) hicbiri
    # ateslemez: baska ag, VPN, henuz taninmamis ag -> bekler; telafi
    # penceresi icinde evde olundugu gorulurse atesler. Aktif mod (film
    # modu) takibi ayni kurala bagli; suresi ve dongusu zamanlayicinin
    # tikiyle isler (EV_ZAMANLAYICI=0: bayrak + bitis adimlari yine calisir).
    evde = lambda *_: ev_agi.denetle().evde is True     # noqa: E731
    _MOD = mod_.ModTakibi(lambda: _RUTINLER, _rutin_ev, _cihaz_eylem,
                          izin=evde)
    _ZAMANLAYICI = zamanlayici.baslat(
        lambda: _RUTINLER, _rutin_ev, ates_edilsin_mi=evde, mod=_MOD)
    # "N dakika sonra kapat": kayitlar yeniden baslamada kalir (durum
    # klasoru, kod klasoru degil); ayni ev agi kuralina bagli.
    _KAPANMA = kapanma_.Kapanma(kapanma_.durum_dosyasi())
    kapanma_dongusu = kapanma_.baslat(_KAPANMA, _kapanma_kapat,
                                      _kapanma_durum, izin=evde)
    print("Ev sunucusu  (Ctrl+C ile durdur)")
    for satir in adres_satirlari(host, port):
        print("  " + satir)
    if onarici is not None:
        for satir in _ogrenilen_satirlari(cihazlar, ogrenilen.oku()):
            print("  ogrenilen adres — " + satir)
        # (burada denetim KOSTURULMAZ: yalniz kayda bakilir)
        print("  ev agi — " + (
            "ag gecidi kayitli; baska agda cihazlara dokunulmaz"
            if ev_agi.bilinen() else
            "henuz taninmadi; cihazlarin cogu kimligiyle dogrulaninca "
            "taninir (o ana dek saglik/onarim bekler)"))
    if not host.startswith("127."):
        print("  DIKKAT: sifre yok — ev agina bagli herkes cihazlari "
              "yonetebilir.")
        print("  erisim: \"ozel\" isaretli cihazlari yalniz bu makine ve "
              "izin verilen cihazlar gorur")
        print("          (izin: bu makineden panel, ya da "
              "python -m ev.arac.erisim liste)")
        if erisim.kilit:
            print("  erisim KILIDI acik (EV_ERISIM_KILIT): izin verilmeyen "
                  "cihaz paneli hic acamaz.")
        print("  " + ev_lani_satiri(ev_lani))
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        s.shutdown()
    finally:
        if _ZAMANLAYICI is not None:
            _ZAMANLAYICI.durdur()
            _ZAMANLAYICI = None
        kapanma_dongusu.durdur()
        _MOD = None


ORTAM_YARDIMI = """\
Secenek yok; ayarlar ortam degiskenlerinden okunur:
  EV_PORT=8757          sunucu portu
  EV_HOST=127.0.0.1     dinlenen adres; 0.0.0.0 = ev agina acik (sifre yok)
  EV_ONARIM=1           0 = adres onarimi kapali (aga kesif paketi cikmaz)
  EV_ZAMANLAYICI=1      0 = zamanli rutinler kendi kendine ateslemez
  EV_ERISIM_KILIT       1 = izin verilmeyen cihaz paneli hic acamaz
  EV_LANI               "yalniz ev agindan" eylemlerin aglari (CIDR, virgulle)
  EV_KONUM, EV_SAAT_DILIMI, SES_KONUS_PORT, HAALAND_DURUM_DIZINI ...
Tam liste: ev/README.md ("Ayar | Varsayilan" tablosu). Kayit: ev/cihazlar.json
+ ev/gizli.json; ev/cihazlar.json yoksa sunucu cihazsiz (bos ev) acilir."""


def secenekleri_oku(argv):
    """Komut satiri. --help kullanimi yazip 0, bilinmeyen secenek 2 ile
    cikar (SystemExit) — ikisi de kayda, cihazlara, aga ve porta DOKUNMADAN,
    her seyden once."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m ev.sunucu",
        description="Ev sunucusu: panel (panel.html) + ev cihazlarinin HTTP "
                    "API'si.\nAcilista ev/cihazlar.json'daki cihazlara "
                    "baglanir, saglik yoklamasini,\nadres onarimini ve "
                    "zamanli rutinleri baslatir.",
        epilog=ORTAM_YARDIMI,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    return ayirici.parse_args(argv)


def main(argv=None):
    """Sunucuyu kosturur. argv verilmezse sys.argv[1:]; --help 0, kullanim
    hatasi 2 dondurur (sunucu acilmadan)."""
    try:
        secenekleri_oku(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    calistir()
    return 0


if __name__ == "__main__":
    sys.exit(main())
