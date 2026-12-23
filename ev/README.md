# ev/ — Ev Kontrol Katmanı

Evdeki akıllı cihazları Home Assistant'sız ve Alexa'sız yöneten servis:
her marka için küçük bir sürücü, tek bir HTTP sunucusu (`ev/sunucu.py`,
yalnız standart kütüphane + birkaç sürücü paketi), telefondan açılan tek
dosyalık bir panel (`ev/panel.html`).

## Önce dene: sahte evle önizleme

Hiçbir dosya hazırlamadan, gerçek cihaza dokunmadan (depo kökünden):

    python3 -m venv yazilim/.venv          # Python 3.13+; ./haaland bu yeri kullanır
    . yazilim/.venv/bin/activate
    pip install -r requirements.txt         # yalnız ev sunucusu
    python -m ev.panel_demo                 # http://127.0.0.1:8780

Bu belgedeki komutlar depo kökünden, sanal ortam etkinken yazılmıştır
(`python` = ortamın Python'u). Ortamı başka yere kurduysan ya da
etkinleştirmek istemiyorsan `python` yerine o ortamın `bin/python`'unu yaz.

Önizleme uydurma, dört odalı bir evi (ışıklar, TV, soundbar, klima, hava
temizleyiciler, robot süpürge, kamera, kahve makinesi) sahte sürücülerle
gösterir; kullanıcı dosyası okumaz, yalnız `127.0.0.1`'i dinler. Ayrıntı
`ev/panel_demo.py`'nin başında.

## Kurulum

Evin bilgileri depoda değil, `ev/` altında senin oluşturacağın dosyalarda
durur (hepsi git dışında kalır):

| Dosya | Ne tutar | Nasıl oluşur |
|---|---|---|
| `ev/cihazlar.json` | Cihaz kaydı: kimlik → ad, oda, tür, sürücü, adres, MAC, model | Boş (`{}`) başla, cihazları tek tek ekle; her sürücünün kayıt biçimi `ev/cihazlar.ornek.json`'da |
| `ev/gizli.json` | Sırlar: anahtarlar, token'lar, oturumlar (kip 600) | Çoğunu eşleştirme araçları yazar; şablon `ev/gizli.ornek.json` |
| `ev/rutinler.json` | Rutinler (sesli / zamanlı, film modu) | İsteğe bağlı; `ev/rutinler.ornek.json`'dan kopyala ya da panelden yaz |
| `ev/odalar.json` | Oda görünen adları ve sırası | İsteğe bağlı; `ev/odalar.ornek.json` |
| `ev/ogrenilen.json` | Onarımın öğrendiği yeni adresler / kimlikler | Sunucu yazar |
| `ev/erisim.json`, `ev/erisim-gorulen.json` | İzinli cihazlar, paneli açan izinsiz cihazlar | Sunucu ve `ev.arac.erisim` yazar |
| `ev/kahve_profil.zip` | Kahve makinesinin yerel bağlantı profili | Kahve bölümüne bak |
| `ev/<oda>/<oda>-cihazlar.json` + `-plan.svg` | Oda krokisi | `ev/salon/README.md` |

Adımlar:

1. `echo '{}' > ev/cihazlar.json` — boş evle başla, cihazları birer birer
   ekle (her biri eklenince dene). `ev/cihazlar.ornek.json` her sürücünün
   kayıt biçimini gösterir: sende olan cihazın kaydını oradan kopyala,
   `DOLDUR` yazan yerleri (adres, MAC, kimlik) doldur. Dosyanın tamamını
   kopyalama: sende olmayan cihazların eşleştirmesi eksik kalır, servis
   açılmaz (kod 2). Kimlik alanlarında (`mac`, `kopru_kimligi`,
   `yeelight_id` …) kalan `DOLDUR` kimlik sayılmaz (adres onarımı onu
   karşılaştırmaz, gerçek kimlik yerine öğrenilir); `adres`, `st_id`,
   `hue_id` gibi alanlarda kalırsa cihaz bulunamaz. Adresleri bulmak için
   `python -m ev.arac.kesfet` (aşağıda "Araçlar").
2. `echo '{}' > ev/gizli.json && chmod 600 ev/gizli.json` — elle yalnız
   `smartthings_token` (SmartThings kullanıyorsan) ve `ntfy_konu` yazılır;
   gerisini eşleştirme araçları doldurur (600 kipini korurlar). Alan adları
   `ev/gizli.ornek.json`'da; oradaki açıklama metinleri yer tutucudur,
   hiçbir sürücü onları sır sayıp cihaza ya da buluta göndermez.
3. Her cihaz için kendi bölümündeki eşleştirme aracını çalıştır (Hue:
   `ev.arac.hue_esle`, LG TV: `ev.arac.webos_esle`, Samsung klima:
   `ev.arac.klima_esle`, Xiaomi: `ev.arac.xiaomi_token`, Dreame:
   `ev.arac.dreame_giris`). WiZ, Yeelight ve Cast eşleştirme istemez.
4. Sunucuyu başlat (aşağıda). `ev/cihazlar.json` yoksa servis çökmez,
   cihazsız (boş ev) açılır ve ne oluşturman gerektiğini yazar. Dosya
   bozuksa ya da örnek dosya hiç düzenlenmeden kopyalandıysa hangi dosyada
   ne eksik olduğunu yazıp çıkar (kod 2).

Modemde sabit IP, Yeelight "LAN Control", SmartThings token'ı, ntfy
bildirimi gibi cihaz tarafı hazırlıklar aşağıda "Kurulum ayrıntıları"nda;
her markanın kendine özgü adımları kendi bölümünde.

### Sürücüler

| Sürücü (`"surucu"`) | Marka / cihaz | Yol | Eşleştirme |
|---|---|---|---|
| `wiz` | WiZ ampuller | yerel, UDP 38899 | yok |
| `yeelight` | Yeelight lambalar | yerel, TCP 55443 (uygulamada "LAN Control" açık) | yok |
| `hue` | Philips Hue köprüsü | yerel, HTTPS (API v2) | `ev.arac.hue_esle` |
| `cast` | Google Cast hoparlör / soundbar (ses düzeyi) | yerel, TLS 8009 | yok |
| `samsung_klima` | Samsung klima (2016–2019, 8888 kapısı) | yerel, HTTPS | `ev.arac.klima_esle` (+ sertifika dosyası) |
| `webos` | LG webOS TV | yerel, şifreli websocket (wss) | `ev.arac.webos_esle` |
| `smartthings` | Samsung SmartThings cihazları | bulut | elle token (`smartthings_token`) |
| `miio` | Xiaomi hava temizleyiciler | yerel, UDP 54321 (miIO/MIoT) | `ev.arac.xiaomi_token` |
| `dreame` | Dreame robot süpürge | bulut (Dreamehome) ya da yerel miIO | `ev.arac.dreame_giris` (bulut) / `ev.arac.xiaomi_token` (yerel) |
| `xiaomi_kamera` | Xiaomi kamera (C500 Pro) | bulut ayarları + go2rtc görüntü | `ev.arac.xiaomi_token` |
| `homeconnect_yerel` | Home Connect kahve makinesi (Siemens EQ.700 ile denendi) | yerel, TLS-PSK websocket | profil zip'i ([homeconnect-profile-downloader](https://github.com/bruestel/homeconnect-profile-downloader)) |

Yeni marka: `ev/suruculer/` altına `surucu.Surucu`'dan türeyen ve
`@kaydet("ad")` ile kaydolan bir sınıf; sözleşme `ev/surucu.py`'de.

### Araçlar

Hepsi depo kökünden `python -m ev.arac.<ad>` ile koşar (sanal ortam
etkin; bkz. "Önce dene"). Araçlar bir sonraki adımı yazarken o an
çalışan Python'un yolunu kullanır.
Sırları ekrana yazmaz; `cihazlar.json`'a yalnız `webos_esle` kendisi yazar,
öbürleri yapıştırılacak kaydı basar.

| Araç | Ne yapar | Ne yazar |
|---|---|---|
| `kesfet` | Ağda WiZ / Yeelight / Hue / Cast arar; `--smartthings` SmartThings cihaz listesi, `--ha-yedek DOSYA` Home Assistant yedeğinden (`core.config_entries`) Xiaomi cihazlarını içe aktarma | taslak basar; `--ha-yedek` yalnız token'ları `gizli.json`'a yazar (`miio_token_<ad>`; aynı adlı var olan token ezilmez; ekrana yalnız adları). Sürücü modelden: temizleyici tablosundaki model `miio`, Dreame tablosundaki süpürge `dreame` (yerel); iki tabloda da olmayan model taslağa girmez ("atlandi: …" satırı) |
| `hue_esle` | Hue köprüsüyle eşleşir (köprü düğmesine basılır) | `gizli.json` → `hue_anahtar` |
| `webos_esle` | LG TV ile eşleşir (TV'de "izin ver") | `gizli.json` → `webos_anahtar`; `cihazlar.json` → `tv` kaydı |
| `klima_esle` | Samsung klimadan token alır (kumandayla açılış anında) | `gizli.json` → `samsung_klima_token_<adres>` |
| `xiaomi_token` | Xiaomi Home hesabına girip cihaz token'larını alır | `gizli.json` → `miio_token_<ad>`, `xiaomi_oturum` |
| `dreame_giris` | Dreamehome hesabına girer (bulut süpürge) | `gizli.json` → `dreame_oturum` |
| `dreame_odalar` | Süpürgenin haritasından oda adları + numaraları (salt okuma) | durum dizinine özet; basılan `"odalar"` satırı elle eklenir |
| `dreame_dokum` | Süpürgenin bütün özelliklerini okur; `--tablo` yalnız tablo | durum dizinine döküm |
| `kahve_dokum` | Kahve makinesinin yerel, salt-okuma dökümü | durum dizinine döküm |
| `kahve_dene` | Kahve makinesini elle deneme (yazan her adım `--evet` + onay) | hiçbir şey |
| `onar` | Cihazları yoklar, adresi değişeni kimliğinden bulur; ev ağını tanıtır | `--uygula` / `--ev-agi-…` ile `ogrenilen.json` |
| `erisim` | Panele izinli cihazlar: `liste` / `ekle` / `kaldir` | `erisim.json` |
| `gunes` | Gün doğumu/batımı + zamanlı rutinlerin sonraki ateşlemesi (salt okuma) | hiçbir şey |
| `kroki_ciz` | Oda krokisi: tariften (`ev/<oda>/<oda>-kroki-cihazlar.json`) sunucunun okuduğu iki dosyayı çizer; `--yeni` boş tarif açar | `ev/<oda>/<oda>-plan.svg` + `<oda>-cihazlar.json` |

## Başlatma

    python -m ev.sunucu

Kısa yol: `./haaland baslat ev` sunucuyu arka planda, ev ağına açık
(`EV_HOST=0.0.0.0`) başlatır; ses eklentisi de kuruluysa `./haaland baslat`
ikisini birden başlatır. `./haaland demo` önizlemeyi açar. Bkz.
[yazilim/README.md](../yazilim/README.md); Linux'ta systemd servisi olarak
kurulum: `kurulum/kur.sh`.

Panel: http://127.0.0.1:8757 — sesli komutla birlikte kullanmak için
dinleyiciyi `--ev` bayrağıyla başlat (yazilim/README.md).

### Panel (telefondan ev yönetimi)

Varsayılan olarak panel yalnız bu makineden açılır. Evdeki telefon ve
bilgisayarlardan da açılsın istersen sunucuyu şöyle başlat:

    EV_HOST=0.0.0.0 python -m ev.sunucu

Açılışta yazdığı `http://192.168.1.x:8757` adresini telefonun
tarayıcısına yaz (telefon ev Wi-Fi'ında olmalı; istersen "Ana ekrana
ekle"). macOS ilk seferde "gelen bağlantılara izin ver?" diye sorarsa
izin ver. **Şifre yok:** ev ağına bağlı herkes cihazları yönetebilir;
misafir ağına ya da internete açma. İstisnası `"ozel": true` işaretli
cihazlardır (kamera): onları yalnız bu bilgisayar ve izin verilen cihazlar
görür — aşağıda "Erişim: cihaza göre koruma".

**Sayfa.** Panel tek dosyadır: `panel.html`, `GET /` (eski adresi `GET
/yeni` de aynı sayfayı verir). Yol sabittir (istekten dosya adı türetilmez,
başka statik dosya yok), dosya her istekte diskten okunur, erişim / ev ağı
kapıları aynen uygulanır. Sayfanın bütün istekleri kökten başlar
(`/durum/…`).

Panelde ne var (açık/koyu tema telefonun ayarını izler; derleme adımı ve
dış kaynak yok):

- **Oda ekranı:** üstte oda sekmeleri (sorunlu odada kırmızı nokta, "Bütün
  odalar" düğmesi, sağda bağlantı sayacı), altında odanın adı ve özeti (her
  ışık bir nokta, sıcaklık, hava). Yalnız seçili odanın cihazları yoklanır;
  seçilen oda tarayıcıda hatırlanır. Odalar `GET /odalar`'dan gelir, sayfaya
  oda adı gömülü değildir.
- **Kroki üstte ve canlı:** odanın çizimi (varsa) başlığın hemen altında
  durur; her ışık kendi renginde parlar. Krokide **ışığa dokunmak açar /
  kapatır**, uzun basmak ayrıntısını açar; başka bir cihaza dokunmak
  ayrıntısını açar. Dokunulan cihaz hem krokide hem kutucuğunda aynı halkayla
  işaretlenir. Aşağı kaydırınca kroki üstte sabit duran ince bir şeride
  küçülür (küçük canlı kroki, oda adı, ışık noktaları, sıcaklık, "tüm
  ışıklar" düğmesi); şeride dokununca başa döner. Geniş ekranda kroki sağ
  sütundadır. Krokisi olmayan oda yalnız kutucuklarla görünür. İşaretler üst
  üste binmesin diye sayfa onları ekranda en az 40 px aralar (kesik çizgi
  gerçek yeri gösterir).
- **Kutucuklar:** her cihaz bir kutucuk, türüne göre bölümlerde (Işıklar /
  Ses ve görüntü / Hava / Diğer). Aç-kapat çifti yoktur: **ikon tek
  anahtardır**. Işık kutucuğunu yana sürüklemek parlaklığı ayarlar (komut
  yalnız bırakınca gider); kutucuğa dokunmak ayrıntıyı açar. Odada birden
  çok ışık (`"tur": "isik"`) varsa başta daha ağır bir **"Tüm ışıklar"**
  kutucuğu çıkar; komut her ışığa ayrı ayrı gider (sunucuda ayrı uç yok),
  ulaşılamadığı zaten bilinen ışık sessizce atlanır, beklenmedik hata adıyla
  yazılır ("Iris: … Diğer 3 cihaz tamam.").
- **Simgeler:** her cihaz kutucukta, yaprak başında, krokide, Bağlantı
  listesinde ve rutin düzenleyicide aynı simgeyle çizilir (sayfada tek
  yardımcı: `cihazSimgesi`). Sıra: kayıttaki isteğe bağlı `"simge"` alanı →
  modelin / sürücünün tablosu (`panel_bilgi.py` `SIMGE_MODEL`,
  `SIMGE_SURUCU`) → türün varsayılanı. Lambanın biçimi sürücüden okunamaz
  (ampul bir lambaderin içinde olabilir), o yüzden lambalarda asıl yol kayıt
  alanı: `"simge": "iris" | "lambader" | "abajur" | "masalamba" | "ampul"`
  (tüm adlar: `panel_bilgi.SIMGELER`; tanınmayan ad yok sayılır). Sunucu
  sayfaya yalnız simgenin adını yollar, `model` hiç gitmez.
- **Cihaz ayrıntısı (alttan açılan sayfa):** kroki sayfanın üstünde canlı
  kalır — krokide başka bir ışığa dokunmak sayfayı ona geçirir, zemine
  dokunmak kapatır. Sayfa sürücünün eylem bilgisinden çizilir (`tip`:
  `dugme` / `aralik` / `renk` / `secenek` / `metin` / `durum`; `grup`,
  `sira`, `durum_alani`), bu yüzden yeni cihaz ya da yeni eylem sayfaya
  dokunmadan görünür; tanınmayan türde cihaz da aynı kurallarla genel bir
  sayfa alır. Seçili seçenek durumdan işaretlenir; `ac`/`kapat` değerli
  seçenek tek anahtar olur; sürgüler yalnız bırakınca komut yollar.
- **Televizyon (webOS) kendi sayfasını alır:** ortada dokunmatik yüzey (tek
  parmak imleç, dokun = tıkla, iki parmak ya da sağdaki şerit = kaydır;
  Mac'te sürükle + tekerlek) ya da oklar; sağda ses sütunu; üstte
  "Ekranda" kartı (önündeki uygulama, geri sar / oynat-duraklat / ileri
  sar); altında sabit uygulamalar (TV'nin kendi logolarıyla) + "Tümü";
  altta Geri / Ana ekran / Yaz / Hızlı ayar ve giriş, ses çıkışı, "Yalnız
  ses" jetonları. Güç: dokun = aç, basılı tut (~0,7 sn) = kapat.
  Uygulamaya dokunmak kapalı TV'yi de açar. "Yaz" TV'deki arama kutusuna
  canlı yazar. Mac'te sayfa açıkken oklar/Return kumanda, ⌫ geri, harf
  yazmaya başlar, Esc kapatır. Sabit uygulamalar cihaz kaydındaki
  `sabit_uygulamalar` (uygulama **adları**, sırayla; yoksa Plex, Smart IPTV,
  YouTube, Netflix) — kimlik yazılmaz, TV'nin listesinden adla bulunur.
  - `POST /isaretci/<kimlik>` — yüzeyin toplu paketi
    (`{"o": [["m",dx,dy], ["c"], ["s",dx,dy], ["b","HOME"], ["t","yazı"],
    ["d",n], ["e"]]}`, en çok 64 işlem). Sayfa ~33 ms'de bir, aynı anda tek
    istek yollar. `/eylem` ile aynı erişim kapısı; eylem **değildir**
    (rutin, ses ve genel sayfa görmez, durum önbelleğini bozmaz). TV kapalı
    → 503 `{"kapali": true}`. Sürücü TV'ye tek bağlantıyı açık tutar, ~2 dk
    boşta kalınca kapatır.
  - `GET /logo/<kimlik>/<uygulama>` — uygulama logosu. Yalnız TV'nin
    kendisinden indirilir (en çok 256 KB, PNG/JPEG imzası şart), diskte
    durum dizininde saklanır: `$HAALAND_DURUM_DIZINI` ya da
    `$XDG_STATE_HOME` (yoksa `~/.local/state`) altında
    `haaland/tv-simge/` — `kurulum/kur.sh` kurulumunda `/var/lib/haaland/.local/state/haaland/tv-simge/`
    (depo dışı, güncelleme silmez). Logo gelene dek baş harfli kutu çizilir.
- **Renk:** önce hazır tonlar (eylem bilgisindeki `oneriler`; beyazlar,
  sonra renkler) — tek dokunuş uygular, etkin ton işaretlidir. Serbest renk
  ve Kelvin şeritleri "Başka renk"in arkasındadır, onlar da bırakınca
  yollar. Her ton / parlaklık / aç-kapat değişikliği **"Geri al"** ile
  dönülür (sayfadaki hap ya da alttaki bildirim); önceki ton ışık başına
  saklanır, grupta her ışık kendi tonuna döner.
- **Rutinler:** oda ekranındaki şeritte her rutin bir düğme; başarısız adım
  varsa adım adım ne oldu yazar. "Düzenle" ile rutin **eklenir, düzenlenir,
  silinir**: ad, sesli tetikler, sıralı adımlar (cihaz → eylem → değer;
  değer denetimi eylem bilgisinden). Geçerlilik sunucudadır (`POST
  /rutinler…`); sunucunun mesajı ("2. adım: …") aynen gösterilir. Silme iki
  dokunuştur.
- **Bağlantı:** ulaşılamayan cihaz kutucuğunda, krokide ve üstteki sayaçta
  görünür ("Bağlantı yok · 21.40'tan beri"). `GET /saglik`'in ayrıntılı hâli
  varsa kullanılır: `kapali` gri "Kapalı görünüyor" (sayaca girmez),
  `sallantida` "Cevap vermiyor", `yanlis_cihaz` cevap veren cihazda uyarı.
  Ana görünümde ham hata metni ve IP adresi yoktur. **"Cihazları kontrol
  et"** `POST /onar` ile turu başlatır, `GET /onar`'ı bitene dek yoklar ve
  sonucu düz Türkçe yazar ("Adresi değişmişti, düzeltildi · eski → yeni",
  "Bulunamadı · Fişini ve Wi-Fi'ını kontrol et"). `/onar` 404 dönen eski
  sunucuda düğme gizlenir, sayfa yalnız `kopuk`/`hata` ile çalışır.
- **Evde değilken:** `GET /onar`'daki `ev_agi.evde` kesin `false` ise üstte
  sakin bir şerit çıkar ("Ev ağında değilim" + sunucunun `mesaj`ındaki
  neden), evdeki cihazların kutucukları "Beklemede" diye kilitlenir ve
  `/durum` yoklaması durur (her biri 503 dönecekti); bulut cihazı (süpürge)
  çalışmaya devam eder. Sayfa `/onar`'ı 20 sn'de bir yoklar, eve dönünce
  kendiliğinden açılır. `ogrenilmedi` / `okunamadi` / `null` bugünkü gibi
  davranır. Kontrol sonucundaki `ag_yok` sayısı "Kontrol edilemedi" diye
  yazılır. Bir `GET`, `403` + `{"hata": …}` dönerse (ev dışında yabancı
  cihaz, kilit kipinde misafir, Host/Origin reddi) sayfa yerine sade bir
  bilgi ekranı gelir; 10 sn'de bir yalnız `GET /erisim` denenir.
- **Erişim:** düzey `GET /erisim`'den. Misafire ek bir şey çizilmez
  (`ozel` cihaz zaten hiçbir yanıtta yoktur); izinli cihaz altta adını
  görür, `ozel` kutucuk kilit rozeti taşır. Yalnız `yonetici` düzeyinde
  (bu bilgisayar) oda sekmelerinin yanında **"Cihaz izinleri"** düğmesi
  çıkar: "son görülenler"den bir cihaza önerilen adlardan biriyle **tek
  dokunuşta** izin verilir (başka ad ve elle adres ikincil), izin iki
  dokunuşla kaldırılır, ikisi de "Geri al"lıdır. MAC kısaltılarak
  (`…53:41`), adresle birlikte gösterilir; adres modeminkine benziyorsa
  (`….1`) uyarı çıkar ve izin iki dokunuş ister. Liste sayfa açıkken 5 sn'de
  bir tazelenir.
- **Kamera:** genel kart olarak çizilmez (`/durum/<kamera>` hiç
  yoklanmaz). `GET /kamera` özeti gelirse "Kamera" bölümünde tek kutucuk:
  durum yazısı + "yalnız izinli cihazlar görür" notu, **görüntü yok**. Özet
  404 ise (misafir, kamera yolları takılı değil) kutucuk da yoktur. Özet,
  kameranın odası ekrandayken 60 sn'de, kamera sayfası açıkken 30 sn'de bir
  (`panel.yoklama_sn`) okunur. Görüntü **yalnız dokununca** başlar: MSE olan
  tarayıcıda `canli.m3u8` parçaları (README "Kamera"daki başvuru
  oynatıcının mantığı), iPhone'da `<video>`'nun yerleşik HLS'i, HEVC
  çözemeyen tarayıcıda ya da canlı başlamazsa nedeniyle birlikte tek kare
  (`kare.jpg`; yalnız "Yenile"ye dokununca yenilenir, kendiliğinden hiç).
  Ses kapalı başlar, tek düğmeyle açılır. Sayfa kapanınca / arka plana
  geçince görüntü bırakılır ve geri gelince kendiliğinden başlamaz;
  `POST /kamera/yayin/kapat` sayfadan hiç çağrılmaz (yayını herkes için
  kapatır; izleyici kalmayınca geçit 45 sn'de kendisi kapatır). Baştaki
  anahtar kamerayı açar/kapatır (kapalıyken görüntü alanı boş); ayarlar
  özetin `panel.eylemler`inden çizilir, `desteklenmiyor` işaretli eylem
  (bugün `don`) hiç görünmez; "Anons" hazır cümleler + serbest metinle
  `POST /kamera/anons`'a gider.
- **Süpürge** (`"tur": "supurge"`, `supur` + `duraklat` eylemleri varsa;
  bölümü "Diğer cihazlar"): kutucuk pil + sürücünün durum yazısını
  gösterir, dokunmak yalnız sayfayı açar. Sayfanın ortasında robotun
  **kendi haritası** (`GET /harita/<kimlik>`; yoksa oda karoları, süpürgeye
  ulaşılamazsa son harita soluk ve yaşıyla). Odaya dokunmak seçer (sırayla
  numara alır), "Bütün ev" seçimi siler. Altında tek ana kart, sürücünün
  `hal`ine göre: istasyonda ayar jetonları (kip, emiş, nem; CleanGenius
  açıkken tek jeton; tekrar yalnız oda seçiliyken) + "Bütün evi / Seçili
  odaları temizle"; çalışırken yüzde, "Duraklat", "Eve dön", "Görevi
  bitir"; duraklatılmış, yarım (istasyon işi yarıda) ve hata hâlleri kendi
  düğmeleriyle. Robotu dışarı yollayan her şey ve "Görevi bitir" (`iptal`)
  **basılı tutulur** (1,2 sn); duraklat, eve dön, istasyon işleri tek
  dokunuş. Altında istasyon (hazneler + yıka / kurut / tozu boşalt /
  yerini söylet), bakım (sarf ömürleri, eşiğin altı amber) ve kapalı
  "Ayarlar" (rahatsız etmeyin, CleanGenius, halıda emiş, çocuk kilidi,
  robot sesi). Yaprak açıkken robot çalışıyorsa `/harita/<kimlik>/canli`
  ~5 sn'de bir sorulur; yaprak kapanınca durur.
- **Zamanlı rutinler** şeritte saat etiketiyle ("bugün 17.23") ayrışır,
  listede "Kendiliğinden çalışır" başlığı altındadır; elle de koşturulur.
  Düzenleyici `zaman` / `kosul` / mod alanlarını **değiştiremez**: salt
  okunur gösterir ve kaydederken bu anahtarları hiç göndermez (sunucu
  gönderilmeyeni korur). Atlanan adım ("atlandı: …") hata sayılmaz;
  `mod_bitis` satırları sonuçta "Mod kapanırken" başlığıyla gelir. "Mod
  açık" göstergesi yoktur (API yayınlamıyor).
- Oda sekmelerindeki adlar `GET /odalar`'ın `ad` alanındandır
  (`odalar.json`; varsa `simge`); kimlik (`oda`) değişmez. Sekmelerin
  sırası aynı dosyadaki `sira` sayısındandır (küçükten büyüğe; vermeyen oda
  sonda kalır).
- Durum birkaç saniyede bir yenilenir (sayfa arka plandayken durur).
- **Açılış:** her cihazın son gerçek durumu tarayıcıda saklanır
  (`localStorage` `ev.durumlar`; yalnız yoklama cevabı, iyimser tahmin
  değil) ve sayfa açılınca önce o çizilir — denetimleri kilitli, gerçek
  durum gelince hemen yerine geçer, 12 sn içinde gelmezse silinir. Durumu
  hiç bilinmeyen kutucuk "kapalı" değil "bekliyor" görünür (soluk, simge
  yuvasında ince dönen halka). Kayıt bakanın düzeyi + adıyla tutulur:
  başka biri (ör. misafir) aynı tarayıcıdan bakınca silinir; yalnız
  sunucunun o bakana yolladığı cihazlar çizilir; `ozel` cihaz ve kamera hiç
  yazılmaz; 403'te silinir.
- **Dil:** hata cümle olarak yazılır ("Not yazılamadı — ekran meşgul."),
  cihazın adı kendi yaprağında yinelenmez; beyaz ton Kelvin değil hazır
  tonun adıyla ("Sıcak beyaz", "Sıcak – doğal arası"); bildirimde ham veri
  yok. Ev dışı şeridi sunucunun `ev_agi.mesaj` cümlesini (`ev/evagi.py`)
  yazar, buluttan çalışan cihazları adıyla söyler ("Süpürge yine çalışır").
- **Yalnız bir modda geçerli ayar:** eylem bilgisinde `yalniz_mod`
  (temizleyicinin fan hızı → `elle`, favori hız → `favori`); yaprak onu
  yalnız o moddayken gösterir. Cast'le yayın yapan cihazda "Çalan: …" satırı
  ve "Yayını durdur" yalnız bir şey çalarken çıkar. Oda ekranında o odanın
  cihazlarına dokunan rutinler başa gelir.
- **Dokunuş hissi (uygulama içinde):** sayfa `window.webkit.messageHandlers.
  dokunus`'a `hafif` (aç/kapat, seçim, kaydırıcıda her %10), `tut` / `ates`
  (basılı tutma başladı / tamamlandı: kahve, süpürge, TV gücü), `basari`,
  `hata` yollar; yalnız kullanıcının dokunuşundan. iPhone uygulaması
  (`PanelGorunumu.swift` `DokunusDinleyici`) yalnız panelin kendi ana
  çerçevesinden ve yüklenen sunucunun kökünden gelen bu değerleri titreşime
  çevirir; Mac'te ve tarayıcıda hiçbir şey olmaz.
- Bir eylemin nasıl çizileceği (sürgü mü, aralığı ne, etiketi ne)
  `panel_bilgi.py`'deki tabloda. Sürücü tabloda olmayan bir eylemini
  tanıtmak isterse sınıfına `EYLEM_BILGI = {"eylem_adi": {...}}` koyar.
- Eski iPhone Safari'de olmayan CSS kullanılmaz (`color-mix`, karışım
  kipleri, kaydırma zaman çizelgesi, SVG süzgeci…); sayfa testleri
  (`tests/test_panel.py`) bunu ve güvenlik kurallarını (dış kaynak yok,
  `innerHTML` yok) sabitler.

Gerçek cihazlara dokunmadan paneli görmek için — sürücülerin kendisi
çalışır, yalnız ağ ucu sahtedir (TV, lambalar, soundbar, klima, hava
temizleyiciler, robot süpürge — L20 Ultra'nın gelişmiş yüzüyle —, kahve
makinesi, `ozel` bir kamera, tanınmayan türde bir cihaz; dört oda;
ulaşılamayan lambalar):

    python -m ev.panel_demo                       # http://127.0.0.1:8780/
    python -m ev.panel_demo --salon ev/misafir_odasi   # kendi kroki çizimini dene

Salonun krokisi depodaki örnek tariftir (`ev/salon/salon-kroki-cihazlar.ornek.json`,
açılışta `ev.arac.kroki_ciz` ile geçici klasöre çizilir; README'deki ekran
görüntülerinin odası). `--salon KLASOR`, çizicinin yazdığı
`<oda>-cihazlar.json` + `<oda>-plan.svg` klasörünü kendi odasının adıyla
gösterir (salon o zaman krokisiz kalır); önizlemenin sahte cihazları senin
kimliklerini bilmediği için işaretler "henüz bağlı değil" görünür.
"Yatak odası" (`yatak_odasi`) gibi, önizlemenin bir odasıyla aynı adlı ama
başka kimlikli oda iki aynı adlı sekme olarak görünür.

Kamera gerçek kamera koduyla (`kamera.py`) ama sahte geçit ve sahte bulutla
çalışır: canlı yayın yoktur, durağan bir örnek kare döner. `EV_DEMO_DUZEY`
(`yonetici` / `izinli` / `misafir`), `EV_DEMO_KILIT=1`, `EV_DEMO_EV_AGI`
başlangıç hâlini seçer; çalışırken `POST /demo` ile değişir (yalnız
önizlemede var): `{"duzey": "misafir", "ev_agi": "baska_ag", "kilit": true,
"kamera": "kapali", "supurge": {"hata": 12}}`. Süpürge ayrıca `yarim`,
`inat`, `harita: 0` (harita yok: diskteki son harita da silinir),
`baglanti: 0` alır (bkz. `panel_demo.py` başı); haritası testlerin sentetik
evidir.

Önizlemede `/onar` da sahtedir: ilk "Cihazları kontrol et" ulaşılamayan
lambayı "başka adreste bulur" ve düzeltir. `EV_DEMO_ONAR=yok` eski sunucuyu
taklit eder (`/onar` 404, `/saglik` yalnız `kopuk`/`hata`); `gercek`
sunucunun kendi uçlarını kullanır.

#### Uygulama içinde: `?gomulu=1`

Haaland uygulaması (iPhone'da "Ev" sekmesi, Mac'te pencere) paneli bir web
görünümüne `/?gomulu=1` ile gömer. Sunucuda ayrı bir yol yok; sayfa
parametreye bakar ve yalnız o zaman:

- tema hep koyu (sistemin açık teması izlenmez);
- güvenli alan boşlukları (`env(safe-area-inset-*)`) 0 olur, o şeridi
  uygulama boyar;
- `--gomulu-alt` CSS değişkeni (varsayılan `0px`) `.uyg`'nin alt
  boşluğuna ve bildirimin yerine eklenir — panelin altına binen bir konsol
  ya da yüzen düğme için uygulama
  `document.documentElement.style.setProperty("--gomulu-alt", "100px")`
  der;
- 860–999 px arası **orta düzen**: kutucuklar solda, kroki sağda 340 px'lik
  kart, rutinler üstte şerit (Mac penceresinde panel 880 px'tir; telefon
  düzeni orada ortada 560 px'lik tek sütun kalırdı);
- `window.panelVurgula(kimlik)` tanımlıdır: o cihazın (ya da kimlik
  listesindeki cihazların, en çok 32) kutucuğunu ve kroki düğmesini var olan
  vurgu halkasıyla birkaç saniye işaretler (biri o an ekrandaysa `true`
  döner). Uygulama `/konus` cevabının `degisen` listesiyle çağırır (rutinde
  rutinin `cihazlar`ı).

Parametresiz panel bugünkü gibidir (`tests/test_panel_gomulu.py`).
Önizlemede: `http://127.0.0.1:8780/?gomulu=1`.

#### Oda krokisi nereden gelir

Her odanın krokisi `ev/<oda>/` klasöründe iki dosyadır:

    ev/<oda>/<oda>-cihazlar.json   oda, bölgeler, cihazlar (id / ad / tur / x / y)
    ev/<oda>/<oda>-plan.svg        üstten çizim; her cihaz <g id="cihaz-<id>">

`<oda>`, `cihazlar.json`'daki `"oda"` adının sade hâlidir (küçük harf,
Türkçe harfler ASCII, boşluk `_`: `salon`, `yatak`, `calisma_odasi`).
İki dosyayı çizici üretir: odayı bir tarifte (`ev/<oda>/<oda>-kroki-cihazlar.json`)
anlatırsın, `python -m ev.arac.kroki_ciz TARIF` yazar (örnek tarif
`ev/salon/salon-kroki-cihazlar.ornek.json`; ayrıntı `ev/salon/README.md`).
**Bir odanın krokisi bu iki dosyayı koymakla eklenir, kod değişmez.**
Klasör yoksa ya da dosya bozuksa o oda yalnız liste olarak görünür.

- Krokideki cihaz kimlikleri kayıttakilerle aynı değildir: eşleşme
  `cihazlar.json`'daki `"kroki"` alanıdır (`"sol_lambader"` → `"kroki":
  "tv_sol_lamba"`). Kayıtta karşılığı olmayan kroki cihazı "henüz bağlı
  değil" görünür; krokide olmayan kayıt cihazı listede kalır.
- Çizim her istekte diskten yeniden okunur (önbellek yok): `kroki_ciz`
  yeniden çalışınca sayfayı yenilemek yeter. Koordinat, bölge ya da oda
  adı koda/sayfaya gömülü değildir.
- Çizimin renkleri panele gelmez: sunucu her dolgu/çizgiyi 0–5 arası bir
  tona çevirir, sayfa kendi temasına (açık/koyu) göre boyar. Renkli
  şekiller için tonun yanında kaba bir ipucu da gider (`dolgu_renk` /
  `cizgi_renk`: `[açı/10, 1 soluk | 2 canlı]`); sayfa bunu temasına uygun
  soluk bir renge çevirir. `sistem` gibi
  not alanları ve SVG'deki betik/stil/bağlantı hiçbir zaman geçmez
  (`kroki.py`, testi `tests/test_kroki.py`).

#### API (panel, Haaland uygulaması ve başka istemciler için)

Yanıtlar JSON; hata her zaman `{"hata": "…"}` + HTTP kodu. Gövde en çok
16 KB. Kimlik/oda adları istekte yalnız sözlük anahtarıdır, dosya yolu
olmaz. Erişim kuralları (`sunucu.py` `_kapi`):

- `Host` başlığı her istekte (GET dahil) IP, tek parçalı ad (`localhost`,
  `evpi`), `.local` ad ya da bu makinenin adı olmalı; yoksa 403. `Host`
  yollamayan istemci geçer.
- `POST`'ta `Origin` başlığı varsa `Host` ile aynı olmalı (başka siteden
  gelen tarayıcı isteği 403). `Origin` yollamayan istemci (ses servisi,
  Haaland uygulaması) geçer. Şifre/oturum yok.
- Her istek cihazına göre bir düzey alır (`yonetici` / `izinli` /
  `ev_halki` / `misafir`); `"ozel": true` cihazlar misafirin (ve ev
  halkının) hiçbir yanıtında yer almaz.
  Aşağıdaki tablo izinli/yöneticinin gördüğüdür; `/erisim…` uçları ve
  ayrıntı: "Erişim: cihaza göre koruma".
- `Content-Type: application/json` yalnız `/rutinler…` yazma uçlarında
  zorunlu (yoksa 415). `/eylem` gövdesi de JSON'dur ama başlık aranmaz;
  `/komut` düz metin alır.
- Bu bilgisayar **kesin ev ağında değilken** (`sunucu.py` `_ev_kapisi`,
  bunlardan önce bakılır): bu makinenin kendisi dışındaki her istemci her
  yolda 403 `{"hata": "Ev ağında değilim; erişim kapalı"}` alır; yerel
  cihazlara `/eylem` ve `/durum` 503 `{"hata": "Ev ağında değilim;
  cihazlara ulaşamam"}` döner. Ayrıntı: "Evde değilken sunucu".

Uç | Ne döner / ne alır
---|---
`GET /cihazlar` | `{kimlik: {ad, oda, tur, surucu, eylemler: [{ad, deger: bool, not}], panel: {yoklama_sn, eylemler: {ad: {etiket, tip, grup, sira, [en_az, en_cok, adim, birim, durum_alani, oneriler: [{etiket, deger}]]}}}}}` — `tip`: `dugme` / `aralik` / `renk` / `secenek` / `metin` / `durum`
`GET /durum/<kimlik>` | `{tamam: true, durum: {acik, parlaklik, renk, renk_sicakligi, …}}`; cihaza ulaşılamazsa 502. İstisna TV (`webos`) ve soundbar (`cast`): kapalıyken de cevap vermezler, kapalı TV ile yanlış adres ayırt edilemez → 200 `{acik: false, ulasiliyor: false}` (bekleme modunda cevap veren TV yalnız `{acik: false}`)
`POST /eylem/<kimlik>/<eylem>` | gövde yok ya da `{"deger": sayı|metin}` → `{tamam: true[, sonuc]}`; 404 bilinmeyen, 502 cihaz hatası. `X-Ev-Degisen: 1` başlığıyla (yalnız dinleyicinin bas-konuş turu) eylem bir şey değiştirdiyse yanıtta `degisen` de olur (bkz. `/komut`)
`POST /kapanma/<kimlik>` | `{"dakika": 1–720}` → N dakika sonra `kapat`; `{"dakika": 0}` iptal → `{tamam: true, kapanma: {sure_dk, kalan_sn} | null}`; `kapat`'ı olmayan cihaz 400, ulaşılamayan 503 (bkz. "Samsung klima")
`GET /odalar` | `[{kimlik, ad, kroki: bool, cihazlar: [kimlik…]}]`
`GET /kroki/<oda>` | `{oda: {kimlik, ad}, gorunum: [x, y, en, boy], plan: ağaç, bolgeler: [{id, ad, cihazlar: [kroki id…]}], cihazlar: [{id, ad, tur, no, x, y, kimlik: kayıt kimliği | null}]}` (sayılar çizimin kendi biriminde); krokisi yoksa 404. `plan` düğümü: `{etiket, oz: {…}, dolgu, cizgi, dolgu_renk, cizgi_renk, metin, cocuklar}`
`GET /harita/<kimlik>` | süpürgenin kendi haritası: `{durum: tamam\|eski\|yok, mesaj, an, etag, cizim: {en, boy, hucre, odalar: [{no, ad, d, yer, m2}], zemin, duvar, kenar, ayrim, istasyon}}`; `ETag` + `If-None-Match` → 304. Buluta yalnız biri bakarken ve seyrek gider (10 dk); son iyi harita durum dizinine 0600 yazılır (`ev/supurge_harita.py`). Yalnız yönetici / izinli / ev halkı; misafire bilinmeyen yolla aynı 404. Haritası olmayan cihaz 404
`GET /harita/<kimlik>/canli` | `{durum: tamam\|bosta\|eski\|yok, canli: {robot: [x, y, açı], oda, iz, gorevde, temiz_m2, rihtimda}}`; robot çalışmıyorsa buluta gitmez (`bosta`)
`GET /harita/<kimlik>/teshis[?canli=1]` | yalnız yönetici: çözülemeyen haritanın başlık alanları, boyut, piksel histogramı, JSON anahtar adları — ham harita asla
`GET /rutinler` | `{kimlik: {baslik, tetik: […], adimlar: [{cihaz, ad, eylem, deger}]}}`; zamanlı rutinde ek olarak `zaman: {…}` + `sonraki: epoch sn \| null`, koşullu rutinde `kosul: {cihaz: "aciksa" \| "kapaliysa"}` — eki olmayan rutinde bu alanlar hiç yoktur (bkz. "Zamanlı rutinler"). Mod ekleri (`mod_baslat`, `mod_bitis`, `surekli`, `mod_bitir`, `modda_da_kos`…) de aynı kuralla görünür (bkz. "Aktif mod")
`POST /rutin/<kimlik>` | çalıştırır → `{ozet, adimlar: [{cihaz, ad, eylem, deger, tamam, hata}]}`; koşul gereği atlanan adım `tamam: true` + `hata: "atlandı: zaten açık"` / `"atlandı: kapalı"` (hata değil, not); hâli okunamadığı için atlanan adım `tamam: false`. Hiçbir adım olmasa da **200** (`ozet`: "… — ama X'a ulaşamadım"); sonucu adımlar söyler — neden: `sunucu.py` başı "Yanıt kodları"
`POST /rutinler` | yeni rutin: `{baslik, tetik: […], adimlar: [{cihaz, eylem[, deger]}][, zaman: {…} \| null][, kosul: {…} \| null][, mod ekleri]}` (`Content-Type: application/json`) → 201 `{tamam, kimlik, rutin}`; geçersizse 400 + neden ("2. adım: …")
`POST /rutinler/<kimlik>` | aynı gövdeyle günceller (kimlik değişmez) → 200. Gövdede `zaman` / `kosul` / mod ekleri **yoksa eskisi korunur**, `null` ise kaldırılır
`POST /rutinler/<kimlik>/sil` | siler → `{tamam: true}`
`POST /komut` | gövde düz metin ("salon ışığını kapat", rutin tetiği) → `{cevap}`; eşleşme yoksa 404. Eşleşen komut cihazlar cevap vermese de 200: hepsi yaptıysa `"tamam"`, bir kısmı yapamadıysa `"tamam — ama X cevap vermedi"`, hiçbiri yapamadıysa yalnız `"X cevap vermedi"` (ses köprüsü her HTTP hatasını "eşleşme yok" sayıp sohbete düşerdi). Cevap veren ama bu işi yapamayan cihaz (eylemi yok ya da sürücüsü "desteklenmiyor" der: yalnız beyaz ampulde renk) `"X bunu yapamıyor"` alır, "cevap vermedi" değil. `X-Ev-Degisen: 1` başlığıyla (yalnız dinleyicinin bas-konuş turu) → `{cevap, degisen: [{kimlik, ad, tur, ozet}]}`: gerçekten değişen cihazlar, isteğin görünümünden, kısa değerleriyle (`"%80"`, `"Kapalı"`, `"22°"`; rutin tek kayıt: `{tur: "rutin", ozet: "6 cihaz", cihazlar}`). Değer komut kesinse komuttan, değilse yazmadan sonra okunan durumdan (en çok 2 sn; `ev/degisen.py`). Başlıksız yanıt ve cihaz trafiği eskisi gibi
`POST /komut/dene` | `/komut`'un kuru koşusu (dinleyicinin erken denemesi, `SES_ERKEN_DENEME`): aynı gövde, aynı görünüm ve kapılar; yalnız eşleştirir, hiçbir cihaz / rutin / hava çağrısı yapmaz → 200 `{eslesti: true}` ya da 404. Başlık değil ayrı yol: bu yolu bilmeyen eski sunucu 404 döner, komutu çalıştırmaz
`POST /soz` | metin gönderen bas-konuş istemcileri (Haaland uygulaması, curl) için `/komut`'un aynı işi, başka biçimle: gövde `{"metin": "…"}` (`Content-Type: application/json`) ya da düz metin → **her zaman 200** `{eslesti: bool, cevap}` — eşleşirse `/komut`'un cevap metni, eşleşmezse `eslesti: false` + `"Bunu anlayamadım."` (404 yok; `cevap` her durumda seslendirilebilir). Metin boş ya da 500 karakterden uzunsa, JSON bozuksa / `metin` alanı metin değilse 400; `multipart/…` gövde 415. Görünüm, kapılar (`Host` / `Origin`, kilit, ev kapısı) ve "Ev ağında değilim…" cevabı `/komut` ile aynıdır; bulut / LLM çağrısı yok (`ev/soz.py`, testi `tests/test_soz.py`)
`POST /konus` | **sesli** bas-konuş (telefon / Mac uygulaması; "Okay Nabu"nun telefondaki hâli): gövde `Content-Type: audio/wav`, 16 kHz mono 16 bit PCM, 0,1–30 sn → `{durum, duyulan, cevap, ses (base64 MP3 ya da null), devam, yol[, degisen]}`. `degisen` (isteğe bağlı, yalnız bir şey değiştiyse): bu turda hızlı komutun ya da Claude'un `ev_kontrol` aracının değiştirdiği cihazlar `[{kimlik, ad, tur, ozet}]` — uygulama adada `"%80"` gösterir, panelde kutucuğu işaretler; telefona gitmeden isteğin görünümüyle yeniden süzülür (ev halkına kamera adıyla bile gitmez). Sunucu sesi denetleyip bu makinedeki dinleyiciye (`127.0.0.1:8759`, `SES_KONUS_PORT`; 8758 müzik kumandasınındır) iletir; söz ses düğümündeki cümleyle **aynı** sıradan geçer (ses komutu → ev → Claude + ev araçları, aynı oturum/hafıza), cevap telefona döner, düğümden ses çıkmaz. Yalnız yönetici / izinli / ev halkı; misafire bilinmeyen yolla aynı 404. 400 WAV değil/biçim yanlış/kısa, 413 büyük ya da 30 sn'den uzun, 415 tür yanlış, 409 `{mesgul: true}` (düğümde ya da başka telefonda tur sürüyor), 503 dinleyici kapalı, 504 zaman aşımı (tur başlamış olabilir: komut uygulanmış olabilir), 502 beklenmeyen yanıt. İstemci zaman aşımı ≥ 100 sn. Sözleşmenin tamamı `ev/konus.py` başında
`GET /saglik` | `{kimlik: {kopuk: bool, hata, durum, ulasiliyor, hata_ozeti, son_basari, son_kontrol, kopuk_baslangic, kopuk_sure_sn, ardisik_hata, onarim}}` — arka plan sağlık yoklamasının son sonucu; alanlar aşağıda "Sağlık takibi ve adres onarımı"
`GET /onar` | `{calisiyor, baslangic, onarim: bool, son: null \| {baslangic, bitis, sure_sn, hata, ozet, cihazlar: {kimlik: {…}}}}` — "şimdi kontrol et ve onar" turunun durumu + son sonucu
`POST /onar` | gövde yok (varsa okunup atılır) → **202** + `GET /onar` ile aynı gövde + `basladi: bool`; tur arka planda koşar, sonuç `GET /onar`'dan okunur

Rutin yazma: `rutinler.json` geçici dosya + yeniden adlandırma ile yazılır,
bir önceki hâli `rutinler.json.yedek` olarak durur; çalışan sunucu ve sesli
tetikler yeniden başlatmadan yeni hâli kullanır. Adımlar yalnız kayıtlı
cihaz + o cihazın gerçek eylemi olabilir, değer eylem bilgisindeki tür ve
aralığa göre denetlenir (`rutin.dogrula`). "Odanın bütün ışıkları" için ayrı
uç yok: istemci her ışığa `/eylem` yollar (ışık = `"tur": "isik"`).

Ayar | Varsayılan | Ne
---|---|---
`EV_PORT` | `8757` | Sunucu portu
`EV_HOST` | `127.0.0.1` | Dinlenen adres; `0.0.0.0` = ev ağına açık
`EV_ZAMANLAYICI` | `1` | `0` = zamanlı rutinler kendi kendine ateşlemez (elle/sesle çalışır)
`EV_KONUM` | `41.01,28.98` | Gün doğumu/batımı hesabının yeri: `enlem,boylam` (İstanbul şehir merkezi; örnek varsayılan)
`EV_SAAT_DILIMI` | `Europe/Istanbul` | Zamanlı rutinlerin yerel saati (IANA adı)
`EV_DEMO_PORT` | `8780` | `ev.panel_demo` portu (yalnız `127.0.0.1`)
`EV_ONARIM` | `1` | `0` = adres onarımı kapalı: yalnız sağlık yoklaması, ağa keşif paketi çıkmaz, `ogrenilen.json` yazılmaz (ev ağı da öğrenilmez; daha önce tanınmışsa "kesin evde değil" durumunda yoklama yine susar)
`EV_ERISIM_KILIT` | kapalı | `1` = izin verilmeyen cihaz (misafir) panelden hiçbir şey alamaz (403); bu bilgisayar ve izinli cihazlar etkilenmez
`EV_LANI` | bu makinenin /24'ü (her istekte) | "Yalnız ev ağından" eylemlerin (kahve başlatmak) kabul edildiği ağlar: virgülle ayrılmış özel IPv4 CIDR (`192.168.1.0/24,192.168.50.0/24`); geçersizse servis açılmaz (bkz. "Kahve makinesi")
`SES_KONUS_PORT` | `8759` | `POST /konus`'un sesi ilettiği, bu makinedeki dinleyicinin kapısı (`127.0.0.1`); `0` = sesli sohbet kapalı
`HAALAND_DURUM_DIZINI` | `$XDG_STATE_HOME/haaland` ya da `~/.local/state/haaland` | Zamanlayıcı, mod, kapanma, TV logoları ve süpürge haritası gibi durum dosyalarının klasörü
`EV_KLIMA_SERTIFIKA` | `~/.config/ev/ac14k_m.pem` | Samsung klima istemci sertifikası (kayıttaki `sertifika` alanı önce gelir)
`EV_GO2RTC`, `EV_FFMPEG`, `EV_KAMERA_DIZIN`, `EV_KAMERA_TTS`, `EV_KAMERA_TTS_SES` | bkz. "Kamera" | Kamera geçidinin araç yolları, ayar klasörü ve anons ses motoru
`MUZIK_LAMBALAR`, `MUZIK_YEELIGHT_KOMUT`, `MUZIK_YEELIGHT_MUZIK` | hepsi / `cf` / `1` | Müzik modunun hızlı lamba yolu (`ev/muzik_lamba.py`): katılacak ışık kimlikleri (virgülle), Yeelight komut biçimi (`ayri` = set_rgb + set_bright), `0` = Yeelight müzik bağlantısı yerine kota modu

Saat dilimi ve konum: `EV_SAAT_DILIMI` zamanlı rutinlerin (saat ve gün
doğumu/batımı) yerel saatidir — zamanlayıcı sunucunun işletim sistemi saat
dilimine bakmaz. Panel saatleri telefonun / tarayıcının saat dilimiyle
yazar, komut satırı araçları (ör. `ev.arac.erisim liste`) işletim
sisteminkiyle; `ev.panel_demo` her zaman varsayılan dilimi kullanır. "N
dakika sonra kapat" ve film modu süreleri saatten bağımsızdır.
`EV_KONUM` gün doğumu/batımı ve hava durumu içindir (Open-Meteo saatleri
konumun kendi saat dilimiyle verir). Varsayılanlar yalnız
**varsayılandır** (İstanbul); başka bir şehirde ikisini de yaz. Bozuk değer
servisi durdurmaz: uyarı yazılır, varsayılan kullanılır.

## Erişim: cihaza göre koruma

Panelde şifre yok; yerine **isteği yollayan cihaz** tanınır (`erisim.py`).
Amaç: kamera gibi özel cihazları yalnız ev sahibinin cihazları görsün,
geri kalan her şey bugünkü gibi açık kalsın.

Düzey | Kim | Ne yapabilir
---|---|---
`yonetici` | Sunucunun koştuğu bilgisayar | Her şey + izin listesini yönetir
`izinli` | MAC adresi izin listesinde olan cihaz (telefon vb.) | Her şey (özel cihazlar dahil); listeyi yönetemez
`ev_halki` | İzin listesinde `"duzey": "ev_halki"` ile (ör. ev arkadaşı: kamerayı görmez, konuşabilir) | Özel cihazlar **yok** (misafirle aynı görünüm, aynı kod yolu); sesli sohbet (`POST /konus`) açık; kilit kipinde girer; listeyi yönetemez
`misafir` | Ev ağındaki diğer her cihaz; MAC'i bulunamayan da | Özel cihazlar **yok**; gerisi bugünkü gibi

**Özel cihaz:** `cihazlar.json`'da `"ozel": true` taşıyan kayıt (ilk örnek
kamera). Misafir için o cihaz **hiç yoktur**: `/cihazlar`, `/odalar`,
`/kroki/<oda>`, `/saglik`, `/onar` yanıtlarında bulunmaz; `/durum/<kimlik>`
ve `/eylem/<kimlik>/…` hiç var olmamış bir kimlikle **aynı** 404'ü verir;
`/komut` ve `/komut/dene` onu eşlemez; ona dokunan bir adımı olan rutin de
misafir için yoktur (listede görünmez, çalışmaz, değiştirilemez, silinemez —
hepsi "bilinmeyen rutin"). Yalnız yok / `null` / `false` "özel değil"
demektir; yazım hatası (`"false"` metni, `0`) cihazı gizler, açmaz.

Krokide: kayıttaki özel cihazın işareti (`"kroki"` alanındaki ya da kayıt
kimliğiyle aynı kroki kimliği) ve kroki dosyasında kendisi `"ozel": true`
taşıyan kayıt misafirin krokisinden, bölgelerinden tümüyle çıkar; bütün
üyeleri özel olan bölge ("Kamera köşesi") de adıyla birlikte çıkar. Krokiyi
çizene üç kural: (1) **taban çizim süzülmez** — özel cihaz çizimde yalnız
`<g id="cihaz-…">` işareti olarak durmalı, çizime adı yazılmamalı ("kamera"
yazısı herkese görünür); (2) özel cihazın `no`'su en sonda olsun (aradan
çıkan numara 1, 2, 4… diye boşluk bırakır); (3) kayıttaki cihaza `"kroki":
"<kroki kimliği>"` yazılmalı ya da kroki kaydına `"ozel": true` konmalı —
ikisi de yoksa işaret "henüz bağlı değil" diye adıyla görünür.

### Düzey nasıl belirlenir

Yalnız TCP bağlantısının iki ucundan; hiçbir HTTP başlığı (`X-Forwarded-For`
vb.) düzeyi **yükseltemez**.

- **yonetici:** karşı uç loopback (`127.0.0.1`) ya da karşı uç ile
  bağlantının bizdeki ucu **aynı adres** (bu makinedeki tarayıcı
  `http://192.168.1.x:8757` yazınca çekirdek iki ucu da o adres yapar).
  macOS ve Linux'ta aynı; arayüz listesi okunmaz. Ses dinleyicisi ve komut
  satırı araçları sunucuya `127.0.0.1`'den gelir → her kipte çalışır.
- **izinli:** karşı ucun IPv4 adresi işletim sisteminin komşu (ARP)
  tablosunda aranır (`ag.py`: macOS `arp -an`; Linux `ip -4 neigh show`,
  yoksa `/proc/net/arp`), bulunan MAC izin listesindeyse. Tablo 30 sn
  önbellekte durur; önbellekte olmayan adres tabloyu yeniden okutur ama en
  sık 2 sn'de bir. Aynı anda tek okuma; bekleyen istek en çok 2 sn bekler,
  sonra misafir sayılır.
  Ya da istek **Tailscale'den** (`100.64.0.0/10`) geliyor ve o Tailscale
  adresi `erisim.json`'un `"tailscale"` bölümünde (`python -m
  ev.arac.erisim ekle 100.x.y.z Ad`). MAC'e bakılmaz; adres taklit
  edilemez: yanıt tailnet üzerinden gerçek cihaza gider, sahte gönderen
  TCP bağlantısını kuramaz.
- **ev_halki:** izinli gibi bulunur (MAC ya da Tailscale adresi listede),
  ama girişte `"duzey": "ev_halki"` vardır. Görünümü misafirinkidir
  (`sunucu._gorunum` her şeyi yalnız yönetici ve izinliye gösterir).
- **misafir:** geri kalan her durum — MAC bulunamadı, tablo okunamadı,
  adres IPv6 ya da listede olmayan Tailscale adresi, içeride bir hata oldu.
- Tek başlık kuralı **düşürücüdür:** bu makineden gelen istek vekil
  başlığı (`X-Forwarded-*`, `Forwarded`, `X-Real-IP`, `Via`, `Tailscale-*`)
  taşıyorsa misafir sayılır. Başlık ekleyen bir ters vekil uzaktaki
  kişinin isteğini `127.0.0.1`'den getirir; o kişi yönetici olmasın diye.
  `tailscale serve`'ün başlık ekleyip eklemediği denenmedi.
  Başlık eklemeyen bir yönlendiricinin istekleri ise yönetici olur (bkz.
  "Sınırlar — bu neyi korumaz").
- İkinci düşürücü `X-Ev-Duzey`: **yalnız bu makineden** gelen (yönetici)
  istekte okunur ve düzeyi o değere indirir (`izinli` / `ev_halki`;
  tanınmayan değer misafir). Ses dinleyicisi, ev halkının telefon turunda
  ev sunucusuna (komut, Claude'un ev aracı, hava) bununla döner — kamera o
  turda Claude'a da kapalıdır. Ağdan gelen istekte başlık yok sayılır.

### Evde değilken (ev ağı denetimiyle birlikte)

Her istekte kapıların sırası (`Istek._isle`):

1. **Ev kapısı** (`_ev_kapisi`, bkz. "Evde değilken sunucu"): bu bilgisayar
   *kesin* ev ağında değilse bu makinenin kendisi dışındaki **her** istemci
   — izinli cihaz da, kilit kipinde de — aynı 403 `{"hata": "Ev ağında
   değilim; erişim kapalı"}` yanıtını alır. Düzeye hiç bakılmaz: komşu
   tablosu okunmaz, ziyaret "son görülenler"e yazılmaz, yanıtta `duzey` yok.
2. **Host / Origin denetimi** (`_kapi`): ucuz ve durumsuz denetim önce.
   Tutmayan istek (DNS rebinding, başka bir sitenin tarayıcı isteği) hiçbir
   durum okumaz / yazmaz: kimse tanınmaz (komşu tablosuna bakılmaz), ziyaret
   "son görülenler"e yazılmaz, kilit yanıtı da verilmez — her düzeyde aynı
   Host / Origin reddi.
3. **Erişim düzeyi + kilit kipi** (bu bölüm).
4. Görünüm (`self.g`) ve yol.

- "Bu makine" kuralının **tek** tanımı vardır: `erisim.yerel_mi`
  (`sunucu.bu_makine` ona bakar). Karşı ucun adresi de tek yerden okunur:
  `Istek._istemci()` → `Istek._uclar()`; ev kapısı ve düzey ikisi de
  bunlardan geçer.
- Tek fark vekil başlığındadır: vekil başlığı taşıyan yerel istek ev
  kapısından **geçer** (o kapı başlık okumaz) ama yönetici olmaz, misafirdir.
  Ev dışında misafirin sunucuya ulaşabildiği tek yol budur.
- Özel cihaz o misafire ev dışında da **yoktur**: `/durum/<özel>` ve
  `/eylem/<özel>/…` "Ev ağında değilim" (503) değil, bilinmeyen kimlikle aynı
  404'ü verir (503 "var ama ulaşılamıyor" demek olurdu); atlanan cihazların
  sayıldığı cümlede ("… Lamba atlandı") özel cihazın adı yalnız onu
  görebilene söylenir. Yeni bir "evde değilim" denetimi ekleyen: **önce
  görünüm (404), sonra `_ulasilamayanlar` (503)**.
- Bu bilgisayar ev dışında da yöneticidir: izin listesi yönetilir, özel
  cihazlar görünür (yerel olanlara komut gitmez, 503).
- Ev ağı *belirsizken* (VPN açık, ağ henüz tanınmadı) ev kapısı engellemez;
  o durumda düzeyler evdeki gibi çalışır.

Testi: `tests/test_sunucu_erisim_evde.py`.

### Kilit kipi

    EV_ERISIM_KILIT=1 EV_HOST=0.0.0.0 python -m ev.sunucu

Varsayılan kapalı. Açıkken misafir panelden **hiçbir şey** alamaz: her yol
403 `{"hata": "bu cihazın panele erişim izni yok", "duzey": "misafir"}`,
`GET /` kısa bir "bu cihazın izni yok" sayfası (403). Reddedilen cihaz yine
"son görülenler"e düşer ki bu bilgisayardan onaylanabilsin. Bu bilgisayar,
izinli ve ev halkı cihazlar etkilenmez.

Kilit kipi yalnız sunucunun HTTP kapısını korur. Ses düğümüne konuşan
(yönetici gibi davranır), dinleyicinin düğüme cevap seslerini verdiği
sunucu, izinli bir cihazın MAC'ini kopyalayan cihaz ve bu makinede vekil
başlığı eklemeyen bir yönlendirici (istekleri yönetici olarak gelir) buna
takılmaz. Misafirin kilitten önce kaydettiği rutinler kalır, zamanlı
olanlar koşmaya devam eder.

### API

Uç | Kim | Ne döner / ne alır
---|---|---
`GET /erisim` | herkes | misafir: `{"duzey": "misafir"}` (başka hiçbir alan). izinli: `{"duzey": "izinli", "ad": "Deniz telefon"}`. ev halkı: `{"duzey": "ev_halki", "ad": "…"}`. yönetici: `{"duzey": "yonetici", "ad": null, "kilit": bool}`
`GET /erisim/cihazlar` | yalnız yönetici | `{"izinli": [{mac, ad, duzey, eklendi, son_gorulme, son_adres, ipucu}], "tailscale": [{adres, ad, duzey, eklendi}], "gorulen": [{mac, ipucu, ilk, son, son_adres}]}` — `izinli` ada göre; `gorulen` = paneli son 7 günde açan **izinsiz** cihazlar, en yeni üstte, en çok 50. Zamanlar epoch saniye; hiç görülmemiş izinli cihazda `son_gorulme`/`son_adres`/`ipucu` `null`. `mac` hep `a4:83:e7:11:22:33` biçiminde. `ipucu`: `iPhone` / `iPad` / `Android` / `Mac` / `Windows` / `Linux` / `null`
`POST /erisim/izin` | yalnız yönetici | `{"mac": "…", "ad": "…"}` (`Content-Type: application/json`, en çok 512 bayt, **tam bu iki alan** + isteğe bağlı `"duzey": "izinli" | "ev_halki"` — panelin "Geri al"ı kaldırılan girişi düzeyiyle geri yazar) → 200 `{"tamam": true, "cihaz": {mac, ad, eklendi, duzey}}`. Cihaz listedeyse adı değişir, **düzeyi korunur** (ev halkı panelden izinliye yükselmez; yeni cihaz izinli). MAC yazımı serbest (`A4-83-…`, `a483e7…`). Ad: 1–40 karakter; harf, rakam, boşluk ve `- _ . ' ( ) +`. Geçersiz → 400 + neden; liste dolu (50) → 400; JSON değil → 415; büyük → 413; dosya yazılamadı → 500
`POST /erisim/kaldir` | yalnız yönetici | `{"mac": "…"}` → 200 `{"tamam": true}`; listede yoksa 404 `{"hata": "bu cihaz izin listesinde yok"}`

Yönetici olmayan (izinli dahil) için üç yönetim ucu **hiç var olmayan bir
yolla aynı** yanıtı verir: 404 `{"hata": "boyle bir yol yok"}`. `POST`'lar
diğer yazma uçlarıyla aynı `Origin` / `Host` kurallarına tabidir (bu
bilgisayardaki tarayıcıda açık başka bir site komut yollayamaz).

`GET /cihazlar`'da özel cihazın kaydı `"ozel": true` taşır (yalnız onu
görebilenin yanıtında; diğer cihazlarda alan yoktur).

### Panel için (ekranları yapana)

Sayfa açılınca `GET /erisim` oku; gerisini düzeye göre çiz:

- **misafir:** hiçbir ek şey gösterme. Özel cihazlar zaten hiçbir yanıtta
  gelmez — "kilitli kamera" kartı, "izin iste" düğmesi, MAC gösterimi
  **yok** (özel bir cihazın varlığı belli olmamalı). İstenirse ayarlar
  köşesinde tek satır: "Bu cihaz izinli değil."
- **izinli:** adını göster ("Deniz telefon olarak bağlısın"); özel
  cihazların kartında küçük bir kilit rozeti (`ozel: true`). Yönetim ekranı
  yok.
- **yonetici:** "Cihazlar / Erişim" ekranı (`GET /erisim/cihazlar`):
  izinliler (ad, tür ipucu, son görülme, kaldır) ve **son görülenler**
  (tür ipucu, MAC, adres, ilk/son görülme, "izin ver"). `kilit: true` ise
  "izinsiz cihazlar paneli hiç açamıyor" notu.

"Telefonumu ekle" akışı (MAC yazmadan):

1. Telefonda ev Wi-Fi'ına bağlıyken panel adresini aç (kilit kipinde "izni
   yok" sayfası çıkar — sorun değil, cihaz yine kaydedilir).
2. Bu bilgisayarda paneli aç → Erişim ekranı → "son görülenler"de telefon
   belirir (`ipucu: iPhone`, az önce). Listeyi birkaç saniyede bir ya da
   "yenile" ile tazele.
3. "İzin ver" → ad sor ("Deniz telefon") → `POST /erisim/izin`.
4. Telefonda sayfayı yenile: `GET /erisim` artık `izinli`.

Ekran kuralları:

- `ad` kullanıcı girdisidir, `ipucu` kapalı bir listeden gelir; ikisini de
  metin olarak bas (`textContent`), HTML'e gömme.
- Son görülenlerde MAC ve adresi **göster** — `ipucu` yalnız tarayıcının
  kendini nasıl tanıttığıdır, taklit edilebilir. Aynı anda iki "iPhone"
  varsa ev sahibi adresten / saatten ayırır.
- Adresi **modemin adresi** olan (`192.168.1.1`) bir ziyaretçiye "izin
  ver" dedirtme ya da uyar: o satır modemin arkasından gelen herkestir.
- "Elle MAC ekle" ikincil bir yol olsun (telefonun Wi-Fi ayarındaki "Wi-Fi
  adresi").
- Yönetim ekranını yalnız `duzey == "yonetici"` iken çiz; uçlar zaten
  başkasına 404 verir.

### Komut satırından: `python -m ev.arac.erisim`

    python -m ev.arac.erisim liste
    python -m ev.arac.erisim ekle a4:83:e7:11:22:33 Deniz telefon
    python -m ev.arac.erisim kaldir a4:83:e7:11:22:33
    python -m ev.arac.erisim ekle 3c:22:fb:44:55:66 Ada --ev-halki
    python -m ev.arac.erisim ekle 100.64.0.30 Ada Mac --ev-halki

`--ev-halki`: cihaz "ev halkı" olur (kamerayı görmez, konuşabilir). Ev
halkı düzeyi **yalnız buradan** verilir (panelde düğmesi yok; panel adı
değiştirince düzey korunur). Bayraksız `ekle` — listede olan cihazda da —
düzeyi **izinli** yapar. `liste` her girişin düzeyini gösterir.

Sunucuyla aynı dosyayı kullanır; çalışan sunucu değişikliği bir sonraki
istekte görür (yeniden başlatma gerekmez). `liste` salt okunurdur: izinliler
+ sunucunun dosyaya yazdığı son izinsiz ziyaretçiler (sunucu o dosyayı en
sık dakikada bir yazar; en taze hâli panelde).

### Dosyalar: `ev/erisim.json`, `ev/erisim-gorulen.json`

İkisi de `cihazlar.json`'un yanında, **git'e girmez** (MAC adresi kişisel
veridir), kip 600, geçici dosya + `fsync` + yeniden adlandırma ile yazılır.

    {"izinli": {"a4:83:e7:11:22:33": {"ad": "Deniz telefon", "eklendi": 1766300000},
                "3c:22:fb:44:55:66": {"ad": "Ada", "eklendi": 1766300000, "duzey": "ev_halki"}}}

`duzey` isteğe bağlıdır: yoksa `izinli` (eski dosyalar aynen çalışır);
yalnız `izinli` / `ev_halki` kabul edilir, başka değer taşıyan giriş
uyarıyla **atlanır** (o cihaz misafir olur, asla yükselmez). Geri alma
notu: `duzey`'i tanımayan eski kod bu girişleri izinli sayar.

- `erisim.json` — izin listesi. **Yalnız yönetici işlemi yazar** (panel
  ucu ya da komut satırı); ağdaki bir cihazın isteği bu dosyaya hiçbir
  koşulda dokunmaz. Elle de düzenlenebilir. Bozuksa uyarıyla **boş liste**
  sayılır (herkes misafir); üstüne yazılırken bozuk hâli
  `erisim.json.bozuk` olarak saklanır. İçindeki geçersiz giriş atlanır
  (o cihaz izinli sayılmaz).
- `erisim-gorulen.json` — paneli açan cihazlar (MAC, son adres, ilk/son
  görülme, tür ipucu), izinlilerin "son görülme"si dahil. Ayrı dosyada,
  çünkü bunu ağdaki herkesin isteği besler: izin listesinden ayrı durunca
  misafir trafiği izin listesinin dosyasını hiç yazdıramaz. İstek başına
  değil, en sık **dakikada bir** yazılır; en çok 50 izinsiz cihaz, 7 gün.
  Ham `User-Agent` yazılmaz. Silmek zararsızdır (yalnız geçmiş kaybolur).

### Sınırlar — bu neyi korumaz

Bu bir şifre değil; ev ağındaki cihazları ayırmanın kolay yoludur.

- **Ev halkının sesli sohbeti tam yalıtılmış değil.** Kamera ona ne
  panelde ne sesle (komut, Claude'un ev aracı) açılır; ama Claude'un araç
  tanımı açılışta bir kez kurulur ve özel cihazın **adını** içerir,
  sohbet oturumu ve hafıza da ses düğümüyle ortaktır — Haaland cevabında
  kameradan söz edebilir (göremez, yönetemez). Ses düğümüne
  ("Okay Nabu") konuşan herkes ise tam yetkilidir.
- **MAC adresi taklit edilebilir.** Ev Wi-Fi'ına girmiş, izinli bir
  cihazın MAC'ini bilen (aynı ağda görmek kolay) ve kendi cihazına yazan
  biri izinli görünür. Wi-Fi şifresi asıl kapıdır.
- **Trafik şifresiz (HTTP).** Aynı ağdaki biri izinli bir telefonun
  panelle konuşmasını dinleyebilir; kamera görüntüsü de buna dahildir.
- **Telefonlar "özel Wi-Fi adresi" kullanır.** MAC ağa özeldir ve
  genelde sabittir; ama "dönüşümlü" ayarında ya da ağ unutulup yeniden
  bağlanınca değişir → telefon misafire düşer, yeniden onaylamak gerekir.
  (iPhone: Wi-Fi → ağın ⓘ'si → Özel Wi-Fi Adresi "Sabit".)
- **Menzil genişletici / ikinci modem arkasındaki cihaz** bu bilgisayara
  genişleticinin MAC'iyle görünebilir: onu onaylamak, arkasındaki
  **herkesi** onaylamaktır. Modemin kendi adresinden gelen ziyaretçi için
  de aynısı geçerli.
- **Tailscale / ev dışı:** bu istemcilerin MAC'i yoktur; yalnız Tailscale
  adresi listede olan cihaz izinli, gerisi misafir. Tailscale adresi cihaza
  bağlıdır: cihaz tailnet'ten çıkarılıp yeniden eklenirse adresi değişir,
  listeyi güncelle. Tailnet'e sonradan katılan biri (paylaşılan düğüm)
  kendi adresiyle gelir, listede değilse misafirdir.
- **Bu bilgisayardaki her program yöneticidir** (her kullanıcı hesabı,
  her betik) — ve ses dinleyicisi sunucuya bu bilgisayardan konuştuğu için
  **sesle komut veren herkes** de: "kamerayı aç" diyen misafir kamerayı
  açar. Bu bilgisayara SSH tüneli / port yönlendirmesi açan da yönetici
  olur (vekil başlığı taşımayan ham TCP ayırt edilemez).
- **Komşu tablosu 30 sn önbelleklidir:** izinli cihaz ağdan çıkıp adresi
  hemen başkasına verilirse o cihaz en çok 30 sn izinli görünebilir.
- **Rutinlerde küçük bir iz kalır:** misafir, göremediği bir rutinle
  **aynı başlıkta** yeni rutin yazarsa kimliği `_2` ekiyle gelir —
  "bu başlıkta göremediğim bir rutin var" bilgisini verir (cihazın
  kendisini, adını, durumunu değil). Kimlik başlıktan üretildiği ve gizli
  rutinin üstüne yazılamayacağı için kapatılmadı; testi bunu sabitler.
- **Misafir rutin yazabilir** (bugünkü gibi): özel cihaza adım koyamaz,
  özel cihaz komutlarını ve özel rutinleri gölgeleyemez (her şeyi gören
  için özel olan önce eşleşir) — ama görünen rutinleri değiştirip
  silebilir. Zamanlı rutin de kurabilir: o rutin misafir ağdan çıktıktan
  sonra da servisin kendisi olarak koşar.
- **Mod özel cihaz sınırını aşar:** misafirin ya da ev halkının
  `mod_bitir` / `mod_baslat`'lı rutini açık modu bitirir, modun bitiş
  adımları da özel cihazlar dahil koşar (bkz. "Aktif mod" → "Erişim
  düzeyleri"). Kilit kipi burada misafiri durdurur, ev halkını durdurmaz.
- **`POST /onar`'ı misafir de başlatabilir;** tur özel cihazı da yoklar
  (yalnız "cevap veriyor mu"), sonucu misafire gösterilmez. Elle başlatılan
  tur beklemeleri atlar; /24 süpürmesi en sık 20 sn'de bir tekrarlanabilir.
- **"Son görülenler" doldurulabilir:** ağdaki biri sahte MAC'lerle 50
  satırı doldurup gerçek telefonu listeden itebilir. Zararı: o an elle MAC
  eklemek gerekir.
- **Sunucu başka makineye taşınırsa** yönetici o makine olur; eski
  bilgisayar sıradan bir cihaz kalır ve listeyi tarayıcıdan yönetemez
  (SSH + `ev.arac.erisim` gerekir). O gün "yönetici cihaz" kavramı eklenmeli.

### Yeni yol ekleyene

Her istek yönlendirilmeden önce tek yerde tanınır (`Istek._isle`) ve kendi
görünümüyle (`self.g`, `sunucu.Gorunum`) çalışır: misafirin görünümünde
özel cihaz, sürücüsü ve ona dokunan rutinler hiç yoktur. Kayda
`_CIHAZLAR` / `_SURUCULER` / `_RUTINLER` üzerinden değil **`self.g`
üzerinden** bak; düzey gerekiyorsa `self._duzey()` (`"yonetici"` /
`"izinli"` / `"misafir"`). Görünüm almayı unutan yardımcı misafir
görünümüyle çalışır. `tests/test_sunucu_erisim_yollar.py` yönlendirme
kodundaki bütün yolları sayar ve her biri için misafire "özel cihazlı ev =
özel cihazsız ev" karşılaştırması ister: yeni yolun sondasını eklemezsen o
test düşer.

## Zamanlı rutinler (gün batımı, saat)

Bir rutine `zaman` eklenirse ev servisi onu vakti gelince **kendisi**
koşturur — evde kimse olmasa da. Örnek dosyada (`rutinler.ornek.json`)
üç tane var:

| Rutin | Ne zaman | Ne yapar |
|---|---|---|
| `aksam_isigi` "Akşam ışığı" | gün batımından 15 dk önce, en geç 4 saat sonra | Lambader + renkli lamba sıcak beyaz (2700 K) %60 — **yalnız kapalıysa**: yanan lambanın rengi/parlaklığı değişmez |
| `gece_kisma` "Gece kısma" | 01:00, en geç 04:00 | Lambader **yalnız açıksa** %15'e kısılır (kapalıysa yanmaz), avize yalnız açıksa kapanır |
| `gunaydin` "Günaydın" | hafta içi 07:30 (ayrıca "günaydın" deyince) | Gece lambası %40, salon ışıkları açık |

İlk ikisinin sesli tetik sözü yok; panelden elle de çalıştırılabilirler —
aynı koşullarla.

**İnternet gerekmez.** Gün doğumu/batımı saati bir servisten sorulmaz,
`gunes.py` hesaplar (NOAA formülleri; USNO almanağıyla ±1 dk tutuyor,
testler ±2 dk ister). Hesap güneşin ufka değdiği andır: rakım, karşıdaki
bina/tepe ve bulut hesaba katılmaz — o yüzden `kayma_dk` var.

Ne zaman ateşleyeceğini görmek için (yalnız hesaplar; cihaza, ağa,
şifrelere dokunmaz):

    python -m ev.arac.gunes          # bugün + 7 gün
    python -m ev.arac.gunes --gun 30

### Şema (`rutinler.json`, `POST /rutinler`)

İki alan da isteğe bağlı; olmayan rutin eskisi gibi davranır. Denetim
sıkıdır (`rutin.dogrula`): bilinmeyen alan, yanlış tür, aralık dışı → 400.

```json
"aksam_isigi": {
  "baslik": "Akşam ışığı",
  "tetik": [],
  "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
  "kosul": {"lambader": "kapaliysa", "renkli_lamba": "kapaliysa"},
  "eylemler": [{"cihaz": "lambader", "eylem": "parlaklik", "deger": 60}]
}
```

`zaman` alanı | Değer | Ne
---|---|---
`tur` | `gun_batimi` \| `gun_dogumu` \| `saat` | zorunlu
`kayma_dk` | tam sayı, −180…180 | yalnız güneş olaylarında; eksi = önce. Yoksa 0
`saat` | `"HH:MM"` (24 saat, başta sıfır) | yalnız `tur: "saat"` iken, zorunlu
`gunler` | `["pzt","sal","car","per","cum","cmt","paz"]`'dan en az biri | yoksa her gün. Gün, planlanan anın takvim günüdür
`gec_kalma_dk` | tam sayı, 0…720 | kaçan an en geç kaç dakika sonra telafi edilir. Yoksa 240; `0` = yalnız zamanında (en çok 2 dk gecikme)

`kosul`: `{cihaz kimliği: "aciksa" | "kapaliysa"}` — o cihazın **bu
rutindeki bütün adımları** yalnız cihaz o hâldeyse koşar. Cihaz, rutinin
adımlarında geçmeli.

- Rutin başlarken koşullu her cihazın `durum`'u **bir kez** okunur (adımlardan
  önce: ilk adım lambayı yaktı diye ikincisi atlanmaz).
- Koşul tutmuyorsa cihaza **hiç komut gitmez** — ışık sürücülerinde
  `parlaklik`/`renk` kapalı lambayı açtığı için bu önemli: "yalnız açıksa
  kıs" kapalı lambayı yakmaz. Adım sonuçta `tamam: true`,
  `hata: "atlandı: kapalı"` (ya da `"atlandı: zaten açık"`) görünür.
- **Hâli okunamayan cihaza da komut gitmez** (ulaşılamadı, `durum`
  desteklemiyor, `acik` bildirmedi): adım `tamam: false`,
  `hata: "durumu okunamadı, adım atlandı: …"` — bilmeden lamba yakmak ya da
  ayarını bozmak yerine görünür bir hata. Zamanlayıcı bu adımı yeniden
  dener (aşağıda).
- Dosyaya elle yazılmış bozuk koşul (bilinmeyen değer, sözlük olmayan
  `kosul`) koşulsuz sayılmaz: o adımlar koşmaz.
- Neden adım başına değil cihaz başına: karar zaten cihazın rutin öncesi
  hâline bakar; ayrıca üst düzey alan, onu bilmeyen bir istemci rutini
  yeniden kaydedince kaybolmaz (adım listesi her kayıtta baştan yazılır).

`GET /rutinler`'deki `sonraki`: bir sonraki ateşlemenin epoch saniyesi
(panel "bugün 17:24'te" diye gösterir). `null` = bu sunucuda zamanlayıcı
koşmuyor (`EV_ZAMANLAYICI=0`, `panel_demo`) ya da önümüzdeki 8 günde
ateşleme yok. Vakti geçmiş ama telafi penceresinde bekleyen an **geçmiş**
bir değer olarak döner ("birazdan"). Gövdede geri yollanırsa yok sayılır.

### Ne zaman ateşler, ne zaman ateşlemez (`zamanlayici.py`)

- **Günde bir.** Her rutin, planlanan anın ait olduğu yerel gün başına en
  çok bir kez ateşler. Ateşlenen günler rutin koşmadan **önce** durum
  dosyasına yazılır (`~/.local/state/haaland/zamanlayici.json`; başlatıcıyla
  aynı klasör kuralı, atomik yazma): servis yeniden başlasa ya da rutinin
  ortasında ölse de aynı günü yeniden ateşlemez. Rutinin saati aynı gün
  içinde değiştirilse de o gün ikinci kez ateşlemez.
- **Telafi.** Sunucu makinesi o an uyuyorsa ya da servis kapalıysa, uyanınca
  / açılınca geç de olsa ateşler — yalnız `gec_kalma_dk` içinde. Pencere
  kapandıysa o gün atlanır ve kayda "kacirildi" diye yazılır (sabah 09'da
  uyanan makine gece 01:30 kısmasını yapmaz). Servis en geç 30 sn'de bir
  bakar; kararı `sleep` süresinden değil duvar saatinden verir (uyku
  boşluğu duvar saati − tekdüze saat farkından anlaşılır ve kayda yazılır).
- **Gece yarısı.** 01:30 rutini ateşlediği takvim gününe aittir; 23:30
  rutini 00:40'ta telafi edilirse dünün gününe yazılır, bugünün 23:30'u
  ayrıca ateşler.
- **Saat oynarsa.** Saat geri alınırsa ateşlenmiş gün yeniden ateşlenmez
  (son 10 gün saklanır; en eski kayıttan önceki günler de ateşlenmez). Saat
  günlerce ileri atlarsa aradaki günler için değil, yalnız varılan gün için
  en çok bir kez ateşler; saat düzeltilince o "varılan gün" ateşlenmiş
  sayılmaya devam eder (gerçekten o gün gelince ateşlemez — bilerek: çift
  ateşleme yerine bir gün atlama). Bilgisayarın kendi saat dilimi
  önemsizdir.
- **Yeni / değişen rutin.** Servis çalışırken eklenen ya da zamanı
  değiştirilen rutin o andan **önceki** anları telafi etmez (09:30'da
  eklenen "08:00" rutini hemen koşmaz). Servis açılırken dosyada bulduğu
  rutinler için telafi geçerlidir: akşam 19:00'da ilk kez başlatılan servis
  "Akşam ışığı"nı hemen ateşler.
- **Olmayan cihaz.** Tek cihazın hatası rutini durdurmaz, rutin hatası
  zamanlayıcıyı öldürmez. Adımı olmayan cihazlar (uyanır uyanmaz Wi-Fi hazır
  olmayabilir) 1 dk sonra, yine olmazsa 5 dk sonra **yalnız kendi
  adımlarıyla** yeniden denenir; sonra o gün için vazgeçilir. Koşul her
  denemede yeniden sorulur ("yalnız açıksa kıs" o arada kapatılan lambayı
  yakmaz); tek istisna, `kapaliysa` koşulu sağlanıp komutu yarım kalan
  lamba: ilk komut onu yakmış olabileceği için koşulsuz yeniden denenir.
- **Kayıt.** Her ateşleme, atlanan/olmayan adım, kaçan an ve uyku boşluğu
  `zamanlayici: …` satırlarıyla servisin kaydına (`ev.log`) düşer.

### Sınırlar

- **Sunucu makinesi uyurken, kapalıyken ya da ev ağının dışındayken hiçbir
  şey ateşlemez.** Servis bir dizüstünde koşuyorsa kapak kapalıyken gün
  batımında ışık yanmaz; uyanınca telafi edilir, ama yalnız pencere içinde.
  Kalıcı çözüm ev servisini hep açık bir makinede (ör. bir Raspberry Pi)
  koşturmak — kod Linux'ta da çalışır, macOS'a özgü bir şey yok.
- **Ev ağında olduğu doğrulanmadan ateşlemez.** Zamanlayıcı, vakti gelen
  her rutinden önce ev ağı denetimine sorar (aşağıda "Ev ağı denetimi");
  yalnız cevap kesin "evde" ise ateşler. Başka ağda, ağsızken, tüm trafiği
  taşıyan VPN açıkken (ağ geçidi okunamaz) ve **ev ağı henüz hiç
  tanınmamışken** bekler: günü yazmaz, 30 sn'de bir yeniden sorar; telafi
  penceresi içinde "evde" cevabı gelirse ateşler, gelmezse o gün
  "kacirildi" olur. Kayıtta `vakti geldi ama izin verilmedi` satırı
  görünür. Elle / sesle koşturulan rutin bu kurala bağlı değildir (o
  yalnız **kesin** evde değilken yerel cihazları atlar): zamanlı rutinde
  karşısında kimse olmadığı için emin olunamayan hâl de "ateşleme"dir. Ev
  ağı tanınmamışsa (`EV_ONARIM=0` ile hiç tanınmaz) bir kez tanıtılır:
  `python -m ev.arac.onar --ev-agi-ogren`.
- **Geç telafi yatma saatine taşabilir.** "Akşam ışığı"nın penceresi 4
  saat: kışın akşam erken kapanır, ama yazın gün batımı geç olduğundan gece
  yarısına kadar açık kalabilir — ışıklar kapatılıp yatıldıktan sonra kapağı
  açılan dizüstü lambaları yakabilir. İstenmiyorsa rutine daha kısa bir
  `gec_kalma_dk` verilir.
- Koşul tek bir okumaya bakar: lamba "açık" bildiriyor ama elektriği
  duvardan kesikse açık sayılır. Bazı sürücüler cihaz boş cevap verince
  "kapalı" bildirir (okunamadı yerine).
- Durum dosyası silinir ya da bozulursa o gün (pencere içindeyse) bir kez
  daha ateşleyebilir.
- Gün doğumu/batımı hesabı kutup bölgelerinde olay olmayan günlerde
  ateşlemez (`sonraki: null`).
- Panelde `zaman` / `kosul` düzenleme arayüzü yok; API hazır.

## Aktif mod (film modu)

"Film modu" bir rutinden fazlasıdır: başladıktan sonra **sürer**. Sürdüğü
sürece (1) zamanlı rutinler araya girmez — "Akşam ışığı" filmin ortasında
lamba yakmaz, "Gece kısma" ışıkları kısmaz; (2) hava temizleyici **sınırlı
otomatik** çalışır: hava temizken uyku modunda (en sessiz), kirlenince en
çok 1. kademede — hiçbir zaman daha yükseğe çıkmaz; (3) mod hangi yolla
biterse bitsin temizleyici otomatiğe döner.

| Rutin | Mod |
|---|---|
| `film_modu` | modu **başlatır** (`mod_baslat: "film"`); bitiş adımları ve sınırlı otomatik kuralı onun içinde tanımlı |
| `film_bitti`, `iyi_geceler` | modu **bitirir** (`mod_bitir: true`). Kendi adımlarında temizleyici **yok**: temizleyiciye yalnız film modu aktifken (bitiş adımı olarak) dokunulur. Film modu aktif değilken "iyi geceler" gece elle seçilmiş uyku modunu ezmez |
| `aksam_isigi`, `gece_kisma` | film modu sürerken **bekler**; mod bitince telafi penceresi içindeyse koşar |

Temizleyici **kapalıysa** hiçbir aşamada ona yazılmaz: `film_modu`'nun
kendi adımı da, bitiş adımı da `kosul: aciksa` taşır; döngü kapalı cihaza
dokunmaz. (Mod yazımının kapalı cihazı açıp açmadığı gerçek cihazda
denenmedi.)

### Şema

Hepsi isteğe bağlı, rutinin üst düzey alanları (`rutinler.json`,
`POST /rutinler`; yoksa korunur, `null` kaldırır):

Alan | Değer | Ne
---|---|---
`mod_baslat` | `"film"` (`[a-z0-9_]`, en çok 32) | rutin koşunca aktif mod bu olur
`mod_en_cok_saat` | sayı, 0 < x ≤ 48 | mod en çok bu kadar sürer, sonra kendiliğinden biter. Yoksa **6**
`mod_bitis` | dosyada `{"eylemler": [...], "kosul": {...}}`, API'de `{"adimlar": [...], "kosul": {...}}` | mod **hangi yolla biterse bitsin** koşan adımlar (koşul kuralları rutindekiyle aynı)
`surekli` | `[{"cihaz", "tur": "sinirli_otomatik", "ust_kademe": 1, "kirli": 35, "temiz": 15}]` | mod sürerken işleyen kurallar (aşağıda). `ust_kademe` 1…3 (yoksa 1); `kirli` / `temiz` PM2.5 eşikleri, µg/m³ (yoksa 35 / 15; `temiz` < `kirli`). Cihazın `mod` ve `fan_hizi` eylemleri olmalı
`mod_bitir` | `true` | rutin koşunca aktif mod (hangisiyse) biter
`modda_da_kos` | `true` | zamanlı rutin, bir mod aktifken de ateşler

`film_modu`'ndaki hâli:

    "mod_baslat": "film",
    "kosul": {"temizleyici_salon": "aciksa"},
    "mod_bitis": {
      "eylemler": [{"cihaz": "temizleyici_salon", "eylem": "mod", "deger": "otomatik"}],
      "kosul": {"temizleyici_salon": "aciksa"}
    },
    "surekli": [{"cihaz": "temizleyici_salon", "tur": "sinirli_otomatik",
                 "ust_kademe": 1, "kirli": 35, "temiz": 15}]

Dosyaya elle yazılmış bozuk ek **güvenli tarafa** düşer ve kayda yazılır:
bozuk mod adı → mod hiç başlamaz; bozuk süre → 6 saat; bozuk `surekli` →
döngü hiç çalışmaz; bozuk `mod_bitis` → bitiş adımı koşmaz. Bir rutin modu
hem başlatıp hem bitiremez (API reddeder; dosyada `mod_baslat` kazanır).

### Nasıl işler (`mod.py`)

- **Bayrak.** Aktif mod bellekte ve küçük bir durum dosyasında tutulur
  (`~/.local/state/haaland/mod.json`; zamanlayıcınınkiyle aynı klasör
  kuralı, depo dışında). Servis yeniden başlasa da mod sürer. Dosyada
  yalnız ad, başlatan rutin, başlangıç/bitiş anı ve döngünün hâli durur;
  adımlar ve eşikler her seferinde `rutinler.json`'dan okunur (modu
  başlatan rutin o arada silinirse mod adımsız biter, kayda yazılır).
- **Bitiş — üç yol, aynı adımlar.** `mod_bitir`'li bir rutin koşar; süresi
  dolar; ya da **başka** bir mod başlar. Üçünde de modu başlatan rutinin
  `mod_bitis` adımları koşar. Aynı mod yeniden başlatılırsa ("film modu"
  ikinci kez) süre ve döngü sıfırlanır, bitiş adımı koşmaz.
- **Rutinle biterse** bitiş adımları rutinin kendi adımlarından **önce**
  koşar (rutinin kendi adımı aynı cihaza bir şey söylüyorsa son söz
  onundur) ve cevapta rutinin adımlarından sonra, `"mod_bitis": true`
  işaretiyle yer alır; biri olmazsa sesli özet söyler: "iyi geceler —
  tamam. Film modu kapanırken Temizleyici'a ulaşamadım".
- **Süre dolarsa** (kimse "film bitti" demedi) bitiş adımları kendiliğinden
  koşar; olmayan cihaz 1 dk sonra, yine olmazsa 5 dk sonra bir kez daha
  denenir (o arada yeni bir mod başlarsa denenmez). Makine uyuyorsa
  uyanınca; saat geri alınırsa mod gözlenen süreden uzun sürmez.
- **Zamanlı rutinler.** Mod aktifken vakti gelen zamanlı rutin ateşlemez ve
  **günü yazılmaz**: mod bittiğinde telafi penceresi (`gec_kalma_dk`) hâlâ
  açıksa en geç 30 sn içinde koşar, kapandıysa o gün "kacirildi" olur.
  (Film 02:00'de biterse "Gece kısma" 02:00'de koşar; "Akşam ışığı" film
  bitince lambalar zaten yanıyorsa `kapaliysa` koşulu yüzünden bir şey
  yapmaz.) Bekleyen yeniden denemeler de mod bitene dek bekler.
  `modda_da_kos: true` olan rutin beklemez. Elle / sesle koşturulan
  rutinler modda da her zamanki gibi koşar.
- **Sınırlı otomatik.** Mod başladıktan 1 dk sonra, sonra dakikada bir,
  cihazın `durum`'u okunur (`hava_kalitesi` = PM2.5):

      PM2.5 ≥ kirli (35)  →  fan_hizi <ust_kademe>   (elle mod, 1. kademe)
      PM2.5 ≤ temiz (15)  →  mod uyku
      arada               →  olduğu gibi kalır (histerezis: gidip gelmez)

  Döngünün cihaza yazdığı **başka hiçbir şey yoktur** — üst kademenin
  üstüne hiçbir yolda çıkılmaz. Yalnız hâl değişince yazar. Dokunmadığı
  durumlar:
  - cihaz kapalı, durumu ya da PM2.5'i okunamadı → o tur atlanır;
  - ilk okumada cihaz sınırın dışında (uyku ya da elle + kademe ≤ üst
    kademe değil — `film_modu`'nun kendi `fan_hizi 1` adımı olmadıysa ya
    da biri ilk dakikada değiştirdiyse) → cihaz **bırakılır**;
  - okunan mod / kademe döngünün son yazdığı değil (**elle müdahale**:
    uygulamadan, panelden, cihazın düğmesinden) → cihaz **bırakılır**;
  - üst üste 3 yazma hatası → cihaz **bırakılır**.

  Bırakılan cihaza mod bitene dek döngü dokunmaz (bitiş adımı yine koşar);
  "film modu" yeniden söylenirse döngü baştan alır. Yazması yarım kalan
  (`fan_hizi` iki özelliği birden yazar) cihazda yazma bir sonraki turda
  yeniden denenir.
- **Ev ağı.** Süre dolması, döngü ve yeniden denemeler zamanlı rutinlerle
  aynı kurala bağlıdır: ev ağında olduğu doğrulanmadıkça beklerler (mod
  aktif kalır), cihaza okuma da yazma da gitmez.
- **Erişim düzeyleri.** Zamanlayıcı ve mod (süre dolması, döngü, bitiş
  adımları) bir istek adına değil **servisin kendisi** olarak, tam
  görünümle koşar: zamanlı rutin ve bitiş adımı özel cihaza da dokunabilir.
  Misafirin koşturduğu `mod_bitir`'li rutin modu bitirir ve bitiş adımları
  eksiksiz koşar (evi eski hâline getirmek modun işidir), ama özel cihazın
  adımı ve hatası misafirin cevabında **yer almaz**. Başlattığı modun bitiş
  adımı ya da `surekli` kuralı özel bir cihaza dokunan rutin, adımı dokunan
  rutin gibi misafir için yoktur.
- **Kayıt.** Modun başlaması/bitmesi, bitiş adımları ve döngünün her
  yazması / bırakması `mod: …` satırlarıyla servisin kaydına düşer.
  `python -m ev.arac.gunes` aktif modu ve en geç ne zaman biteceğini
  gösterir.

### Sınırlar

- **Süre ve döngü zamanlayıcının tikiyle işler.** `EV_ZAMANLAYICI=0` iken
  bayrak kurulur/silinir ve rutinle bitişte bitiş adımları koşar, ama mod
  kendiliğinden bitmez, sınırlı otomatik çalışmaz. Sunucu makinesi uyurken
  de döngü durur: temizleyici son yazılan hâlde (uyku ya da 1. kademe)
  kalır — her iki hâl de sınırın içindedir.
- **Gerçek temizleyicide denenmedi.** `fan_hizi`'nin modla birlikte tek
  istekte yazılması ve ardından `durum`'un `mod: "elle"`, `fan_hizi: 1`
  okuması sürücü başlığında "henüz denenmedi" listesinde. Cihaz yazdığımızı
  farklı okutursa döngü bunu elle müdahale sayar ve cihazı **bırakır**
  (kayıtta `elle degistirilmis (mod …, kademe …)`): güvenli taraf, ama
  sınırlı otomatik o film boyunca çalışmaz.
- Elle müdahale iki okuma arasında yapılıp geri alınırsa fark edilmez.
- Rutinle (elle/sesle) bitişte olmayan bitiş adımı yeniden denenmez: özet
  söyler, kullanıcı bilir (arkadan yeniden deneme, o arada elle seçilen
  ayarı ezebilirdi).
- "Film modu" kesin evde değilken söylenirse yerel adımlar atlanır ama
  bayrak yine kurulur; süre dolana ya da bir `mod_bitir` rutinine dek
  zamanlı rutinler bekler (onlar da evde olmadan zaten ateşlemez).
- Aktif mod API'de ayrıca yayınlanmıyor (panelde "film modu açık"
  göstergesi yok); panelde mod eklerini düzenleme arayüzü de yok.

## Sağlık takibi ve adres onarımı

Modem sıfırlanınca, elektrik gidip gelince ya da Wi-Fi düşünce iki şey
olur: cihazlar bir süre cevap vermez, ve modem bazılarına **başka IP**
verebilir (adresler modemde sabit değil). Servis ikisini de kendisi
toparlamaya çalışır:

1. **Fark eder** — her cihazı düzenli yoklar, kopanı 1–2 dakikada görür.
2. **Bulur** — cevap vermeyen cihazı ağda *kimliğinden* arar; başka
   adresteyse çalışan sürücüyü oraya çevirir ve yeni adresi kalıcı yazar.
3. **Söyler** — `GET /saglik` ve `GET /onar` panele her cihaz için ne
   olduğunu verir; ntfy bildirimi kopuşta ve dönüşte birer kez gider.

**Değişmez kural:** bir kayıt yalnız kimliği *birebir* tutan cihaza
çevrilir. Türe, ada, modele ya da "aynı marka" olmasına bakarak tahmin
yok. Emin olunamıyorsa hiçbir şey değişmez ve nedeni söylenir. Arama bu
bilgisayarın kendi /24 ağıyla sınırlıdır.

**İkinci değişmez kural:** bunların hepsi yalnız bu bilgisayar **ev
ağındayken** yapılır. Başka bir Wi-Fi'da ya da emin olunamayan durumda
sağlık takibi ve onarım yerel cihazlara tek paket göndermez (aşağıda "Ev
ağı denetimi"). *Kesin* evde değilken sunucu kullanıcı komutlarını da
yerel cihazlara yollamaz ve başka istemcilere cevap vermez ("Evde
değilken sunucu").

Kod: `saglik.py` (takip), `onarim.py` (kimlik + arama), `evagi.py` (ev ağı
denetimi), `ag.py` (/24, komşu tablosu, ağ geçidi), `kayit.py`
(`ogrenilen.json`), `arac/onar.py` (komut satırı).

### Ne kadar hızlı, ne kadar gürültülü

| | |
|---|---|
| Yoklama aralığı | yerel cihaz 60 sn; klima 120 sn; bulut sürücüleri (SmartThings) 300 sn (istek kotası) |
| Hata verince | eşiğe dek 20 sn'de bir yeniden yoklanır |
| "Kopuk" sayılma | üst üste 3 hata → yerel cihazda kesintiden sonra ~2 dk içinde (eskiden 15 dk); ilk hata `sallantida` olarak en geç ~1 dk'da görünür |
| Bildirim (ntfy) | kopuşta 1, dönüşte 1; aynı turda düşen/dönen cihazlar **tek** mesajda ("⚠️ 5 cihaz ulaşılamıyor: …"); adres onarılınca 1 ("🔧 … yeni adreste bulundu") |
| Ağda arama | cevap vermeyen cihaz 2. hatadan sonra aranır; bulunamazsa 2 dk, 5 dk, 15 dk, sonra 30 dk'da bir yeniden |
| /24 süpürmesi | arka planda en sık 10 dk'da bir; elle başlatılan turda (`POST /onar`, misafir de başlatabilir) en sık 20 sn'de bir; adres başına tek küçük UDP paketi (komşu tablosunu doldurmak için), bir tur en çok 60 sn arar |
| Bu bilgisayar ev ağında değilse | yerel cihazlar hiç yoklanmaz; vuruş yazılmaz, alarm çalmaz (sorun bizde); `durum: "ag_yok"`. Ev ağına dönünce en geç ~20 sn'de yoklama kaldığı yerden sürer |

Kapalı TV / soundbar arıza değildir: `kapali` görünür (`ulasiliyor:
false`), bildirim gitmez. Adres onarımı kapalıyken (`EV_ONARIM=0`) de
böyledir: bu sürücülerin `saglik()`'i cevap alamayınca hata yerine
`surucu.KAPALI` döner, cihaz `tamam` görünmez. Kapalı TV ile yanlış adres
buradan ayırt edilemez (ikisi de cevap vermez); adresi doğrulamak için TV
açıkken bakılır.
Onarım cihaza durum değiştiren hiçbir komut yollamaz; token/anahtar yalnız
sürücünün kendi `saglik()`'i içinde, kimliği tutan adrese gider.

### Ev ağı denetimi — evde değilken yoklama ve arama durur

Servis bir dizüstünde koşuyorsa dizüstü başka Wi-Fi'lara ve VPN'e
bağlanabilir. Oradaki `192.168.1.50` başkasının cihazıdır: ona keşif
yayını, süpürme, hele token'lı sağlık isteği gitmemeli. Alt ağın tutması
yetmez (`192.168.1.x` her yerde var). Evi tanıtan şey **modemin (varsayılan
ağ geçidinin) MAC adresidir**:

- işletim sisteminin varsayılan ağ geçidi bu bilgisayarın /24'ünde olmalı,
- komşu (ARP) tablosundaki MAC'i, ev ağında **bir kez** öğrenilip
  `ogrenilen.json`'a yazılmış MAC'lerden biri olmalı.

Denetim her yoklama turunun başında, **ilk paketten önce** yapılır (sonuç
10 sn yeniden kullanılır). Kendisi ağa en çok tek tür paket çıkarır: ağ
geçidinin MAC'i komşu tablosunda yoksa kendi ağ geçidimize tek baytlık bir
UDP datagramı (en sık 30 sn'de bir) — bütün trafiğimizin zaten gittiği
yere. Gerisi yalnız okumadır (`route -n get default` / `ip -4 route show
default` / `/proc/net/route`, `arp -an` / `ip neigh`).

Durum (`ev_agi.durum`) | `evde` | Ne zaman | Sağlık + onarım yerel cihazlara ne gönderir
---|---|---|---
`evde` | `true` | ağ geçidinin MAC'i tanınan MAC | her şey (yoklama, kimlik sınaması, gerekirse arama)
`baska_ag` | `false` | ağ geçidi okunuyor ama MAC'i tanınmıyor: başka bir ağ — ya da modem değişti. Ağ geçidi bu bilgisayarın /24'ünde olmasa da (geniş ağ: otel, kampüs) komşu tablosunda MAC'i görünüyor ve tanınmıyorsa yine bu | **hiçbir şey**
`ag_yok` | `false` | bu bilgisayar hiçbir ağa bağlı değil | **hiçbir şey**
`okunamadi` | `null` | ev ağı biliniyor ama şu an ağ geçidi / MAC'i okunamıyor (tüm trafiği taşıyan VPN — tünel ağ geçidinin MAC'i olmaz —, birden çok varsayılan yol) | **hiçbir şey** (emin değilsek kapalı tarafta kalınır)
`ogrenilmedi` | `null` | ev ağı henüz hiç tanınmadı | yalnız **kayıtlı adreslere, sırsız kimlik yoklaması** (aşağıda); `saglik()` / token gitmez
`bekliyor` | `null` | servis yeni açıldı, henüz denetlenmedi | —

`evde` `true` olmadıkça: keşif yayını yok, /24 süpürmesi yok, kayıtlı
olmayan adrese yoklama yok, sürücünün `saglik()`'i (token) yok, vuruş yok,
bildirim yok, `ogrenilen.json`'a cihaz yazımı yok. Yerel cihazlar
`ag_yok` görünür (son bilinen `kopuk` / `hata` / `son_basari` değerleri
olduğu gibi kalır). **Bulut cihazları** (kaydında `adres` olmayanlar:
SmartThings, Dreame bulut yolu) her durumda yoklanır — onlar ev ağına bağlı
değil. "Yerel" = kaydında bir `adres` olan her cihaz (IPv4 olmasa da).
Yasak en alt katmanda da durur: `ag.py` izin vermedikçe süpürme ve
kapı taraması çalışmaz, hiçbir adres "kendi ağımızda" sayılmaz.

#### Evde değilken sunucu: komutlar ve istemciler

Yukarıdaki tablo *kendiliğinden* çıkan trafiği (sağlık yoklaması, kimlik
sınaması, arama) anlatır. Kullanıcının isteğiyle çıkan trafik ve sunucuya
kimin bağlanabildiği için ölçü daha dardır — yalnız **kesin evde değil**
(`evde: false` → `baska_ag` / `ag_yok`) durumunda devreye girer:

Ne | Kesin evde değilken
---|---
`POST /eylem/<yerel cihaz>/…` | cihaza hiçbir şey gitmez → **503** `{"hata": "Ev ağında değilim; cihazlara ulaşamam"}` (`eylem` `durum` olsa da)
`GET /durum/<yerel cihaz>` | aynı 503; önbellekteki evdeki son durum da **sunulmaz**, ret önbelleğe yazılmaz (eve dönünce ilk soru cihaza gider)
`POST /komut` (ses) | eşleşen cihazların hepsi yerelse **200** `{"cevap": "Ev ağında değilim; cihazlara ulaşamam"}` (hata kodu değil: ses köprüsü yalnız 200'ün `cevap`'ını söyler, yoksa cümle sohbete düşerdi). Karışıksa bulut cihazları çalışır: `"tamam. Ev ağında değilim; Abajur ve Lamba atlandı"` (3'ten çok cihazda adlar yerine "5 cihaz atlandı")
`POST /rutin/<kimlik>` | **200**; bulut adımları koşar, yerel adımlar atlanır: adımda `tamam: false`, `hata: "Ev ağında değilim; cihazlara ulaşamam"` ve yalnız atlanan adımda bulunan `atlandi: true`. `ozet`: `"iyi geceler — tamam. Ev ağında değilim; Lamba ve Abajur atlandı"`; bütün adımlar yerelse yalnız `"Ev ağında değilim; cihazlara ulaşamam"`
bulut cihazları (kaydında `adres` yok) | her şey eskisi gibi çalışır
bu makinenin kendisi dışındaki istemci | **her yolda, her yöntemde** aynı yanıt: **403** `{"hata": "Ev ağında değilim; erişim kapalı"}` — sayfa da, cihaz listesi de, `GET /onar` da; cihaz verisi yok, "böyle bir cihaz var mı" cevaplanmaz, gövde okunup atılır, tur/rutin başlamaz

- **Neden istemci kapısı:** panelin şifresi yok; ev dışındayken bu
  bilgisayar başkasının ağındadır ve `EV_HOST=0.0.0.0` ile o ağdaki
  herkese açık olurdu. "Bu makinenin kendisi" = bağlantı loopback'ten
  (`127.x`, `::1`) geliyor ya da soketin iki ucu aynı adres (sayfa bu
  bilgisayarda kendi ağ adresiyle açılmış). İstemci **soketten** okunur;
  `X-Forwarded-For` gibi başlıklar sayılmaz.
- **Emin olunamayan durumlarda engel yok.** `okunamadi` (evde tüm trafiği
  taşıyan VPN açık), `ogrenilmedi` (ev ağı henüz tanınmadı), denetimin hiç
  olmaması ya da hata vermesi: komutlar da istemciler de **eskisi gibi**
  çalışır. (O durumlarda duran yalnız kendiliğinden yoklama/aramadır.)
  Bedeli: ev ağı hiç tanınmamışken ya da başka bir ağda VPN açıkken komut
  kayıtlı adrese gider.
- **Tazelik:** her istek denetime sorar; sonuç 10 sn yeniden kullanılır
  (sağlık turlarıyla aynı denetim, aynı önbellek — tur kilidini beklemez).
  Ağ değişiminden sonraki ilk ~10 sn eski karar geçerli olabilir.
- **Evde yanlış "evde değil" çıkarsa** (modem değişti; tanıtılmamış bir
  mesh/genişletici noktasına geçildi): ses komutları "Ev ağında değilim"
  der, telefondaki panel 403 alır — bu bilgisayarın başında bir kez
  `python -m ev.arac.onar --ev-agi-ogren` (yeni modem) ya da
  `--ev-agi-ekle` (ek erişim noktası); servis ~10 sn içinde görür.
- **Panel:** bu makinede açık panel `GET /onar` → `ev_agi.evde === false`
  görünce yerel kartları kilitleyip `/durum` yoklamasını kesmeli (yoksa
  her yoklama 503 alır); başka cihazdaki panel 403'ün `hata` metnini
  göstermeli.
- Kod: `sunucu.py` — istemci kapısı `Istek._ev_kapisi()` (`_isle`'nin ilk
  satırı; ardından `_kapi`, sonra erişim düzeyi — bkz. "Erişim → Evde
  değilken"); komut kapısı `_ulasilamayanlar()` (dört çağrı
  yeri: `_eylem`, `/durum`, `_komut_calistir`, `_rutin_calistir`); soru
  `SaglikTakibi.evde_degil()`.

**Ev ağı nasıl öğrenilir (ilk kez).** Kendiliğinden: kimliği kayıtlı yerel
cihazların **açık çoğunluğu** (yarıdan fazlası, en az 2; ör. 7
cihazdan 4'ü) kayıtlı adreslerinde kimlikleriyle **birebir** doğrulanınca
o anki ağ geçidi "ev" diye yazılır ve tur normal sürer. Yabancı bir ağda
aynı adreste başkasının ampulü cevap verebilir ama kimliği tutmaz:
"cevap verdi" sayılmaz, kimliği sınanamayan sayılmaz — yalnız kendi
protokolünde cevap verip kimliği (protokol kimliği, yoksa o adresin MAC'i)
kayıttakiyle birebir tutan sayılır. Sayım için yalnız kayıtlı
adreslere, cihazın kendi protokolünde **sırsız** kimlik yoklaması gider
(WiZ `getPilot`, Yeelight/webOS tek adrese SSDP, Hue anahtarsız `config`,
klima TLS el sıkışması, miIO selamı) — yayın, süpürme, token yok. Tutmazsa
1 dk, 5 dk, 15 dk, sonra 30 dk'da bir yeniden denenir (panelin "kontrol
et" düğmesi hemen dener). Servis evde ilk açıldığında bu kendiliğinden,
ilk turda olur.

**Modem değişince (yeniden tanıtma).** Tanınan bir ağ varken servis
kendiliğinden yeniden **öğrenmez** ve panel düğmesi de öğretemez: bunun
için "evde değil" sayılan ağda cihazları yoklamak gerekirdi — tam da
yapılmaması gereken şey (bir kafede düğmeye basmak o ağı taramamalı).
Bilerek, bu bilgisayarın başında:

    python -m ev.arac.onar --ev-agi-ogren

Kimlikleri önce kayıtlı adreslerde, çoğunluk tutmazsa (yeni modem
adresleri de dağıtmış olabilir) ağda **bir kez** arayarak sayar; çoğunluk
tutarsa yeni ağ geçidini yazar, eskisini siler. Çalışan servis dosyayı
10 sn'de bir yeniden okur: yeniden başlatmak gerekmez, bir sonraki
yoklamada (≤ ~30 sn) kendiliğinden "evde"ye döner. Kimliği kayıtlı
cihaz çok azsa ya da çoğu kapalıysa: `--ev-agi-ogren --zorla` (saymadan
yazar — yalnız evde olduğundan eminken). Ağ geçidi ya da MAC'i
okunamıyorsa (VPN tüneli) ikisi de hiçbir şey göndermeden durur.

**Ek erişim noktası (mesh / genişletici).** Ev aynı ama bilgisayar başka
bir erişim noktasına bağlanınca ağ geçidi başka MAC'le görünüyorsa, orada
bir kez:

    python -m ev.arac.onar --ev-agi-ekle

Aynı çoğunluk kuralıyla o anki ağ geçidini tanınanlara **ekler**,
öncekileri silmez (en çok 4; doluysa eklemez ve söyler — en eskisi, yani
belki asıl modem, sessizce düşmesin). `--ev-agi-ogren`'den farkı: yalnız
kayıtlı adreslerde sayar (genişletici adres dağıtmaz; ağda arama yok),
`--zorla` almaz, ağ geçidi zaten tanınıyorsa hiçbir şey göndermeden çıkar.

**Onarım kapalıyken** (`EV_ONARIM=0`) denetim yalnız okur ve hiçbir şey
öğrenmez: ev ağı daha önce tanınmışsa ve durum kesin "evde değil"
(`baska_ag` / `ag_yok`) ise yerel cihazlar yoklanmaz (`ag_yok`); tanınmamış
ya da okunamıyorsa sağlık yoklaması eskisi gibi sürer.

**Panel.** `GET /onar` → `ev_agi` (aşağıda). `ev_agi.evde !== true` ve
`durum` `bekliyor` değilse cihaz listesinin üstünde tek genel şerit:
`baska_ag` / `ag_yok` → "Ev ağında değilim"; `okunamadi` → "Ev ağı
doğrulanamadı (VPN açık olabilir)"; `ogrenilmedi` → "Ev ağı henüz
tanınmadı". Ayrıntı için `ev_agi.mesaj` olduğu gibi gösterilebilir. Bu
durumda yerel cihazlar tek tek "kopuk" diye değil, soluk "bilinmiyor" diye
gösterilmeli (`/saglik` `durum: "ag_yok"`).

### `GET /saglik` — her cihazın son hâli

Eski iki alan (`kopuk`, `hata`) aynı anlamla duruyor; gerisi eklendi.
Zamanlar epoch saniyesidir (`Date(x * 1000)`). Yanıtta adres ve kimlik
**yoktur**.

Alan | Ne
---|---
`kopuk` | üst üste 3 kez hata verdi mi (bildirim de buna göre gider)
`hata` | son hatanın ham metni \| `null`
`durum` | `bekliyor` · `tamam` · `sallantida` · `kopuk` · `kapali` · `yanlis_cihaz` · `ag_yok` (aşağıdaki tablo)
`ulasiliyor` | son yoklamada sürücü cihazla konuşabildi mi; `null` = henüz yoklanmadı ya da şu an yoklanamıyor (`ag_yok`)
`hata_ozeti` | hatanın kısa Türkçesi ("cevap vermiyor (zaman aşımı)", "ağda bulunamadı", "bağlantıyı reddetti" ya da sürücünün kendi mesajının ilk satırı) \| `null`
`son_basari` | en son cevap verdiği an \| `null` (servis açıldığından beri hiç)
`son_kontrol` | en son yoklandığı an \| `null`
`kopuk_baslangic` | cevap vermediği ilk yoklamanın anı \| `null` (cevap veriyor)
`kopuk_sure_sn` | o andan bu yana geçen saniye \| `null`
`ardisik_hata` | üst üste hata sayısı
`onarim` | `null` \| `{durum, mesaj, zaman}` — son adres onarımı ya da uyarısı (`onarildi`, `kimlik_yok`, `belirsiz`, `yanlis_cihaz`). `onarildi` kaydı servis kapanana dek durur; uyarılar sorun geçince silinir

Panelde gösterim (`durum`'a göre):

`durum` | Anlamı | Panel ne göstermeli
---|---|---
`bekliyor` | servis yeni açıldı, henüz yoklanmadı | nötr / yükleniyor
`tamam` | cevap veriyor | normal; `onarim.durum == "onarildi"` ise küçük not: "adresi güncellendi" + `onarim.zaman`
`sallantida` | hata verdi ama henüz 3 olmadı (20 sn'de bir yeniden deneniyor) | hafif uyarı: "cevap vermiyor, yeniden deneniyor" — alarm değil
`kopuk` | 3 kez üst üste hata | kırmızı: `hata_ozeti` + "`kopuk_baslangic`'ten beri" + "en son `son_basari`'da çalışıyordu"; `onarim` doluysa `onarim.mesaj` (neden onarılamadığı)
`kapali` | TV/soundbar cevap vermiyor; arıza sayılmaz | gri "kapalı"
`yanlis_cihaz` | kayıtlı adreste **başka** bir cihaz cevap veriyor, bizimki ağda bulunamadı | turuncu uyarı: "bu adreste başka bir cihaz var — komutlar yanlış cihaza gidebilir"
`ag_yok` | bu bilgisayar ev ağında değil (ya da emin değil): cihaz **yoklanmadı**. `kopuk`, `hata`, `son_basari`, `ardisik_hata` evden çıkmadan önceki değerlerinde durur | soluk "bilinmiyor"; cihaz başına uyarı değil, üstte tek şerit (`GET /onar` → `ev_agi`)

Yanıtın üst düzeyi yalnız cihaz kimlikleridir (ev ağı durumu buraya
eklenmedi — cihaz diye okunmasın; `GET /onar`'da).

### `POST /onar`, `GET /onar` — "şimdi kontrol et ve onar"

Panelin "kontrol et" düğmesi içindir. `POST /onar` bütün cihazları
beklemeden yoklar, her birinin kimliğini sınar, cevap vermeyeni hemen ağda
arar, bulduğunu çevirir. İstek turu **beklemez**: 202 döner, tur arka
planda koşar (her şey yerindeyse birkaç saniye; aranan cihaz varsa bir
dakikayı bulabilir).

- Aynı anda tek tur koşar. Tur sürerken gelen ikinci `POST` yenisini
  başlatmaz: `basladi: false`, `calisiyor: true` döner (hata değil —
  düğmeyi aynı "çalışıyor" hâlinde göster).
- İstemci: `POST /onar` → `calisiyor` `false` olana dek ~1 sn'de bir
  `GET /onar`. Kendi başlattığı turun bittiğini `son.baslangic ==`
  (POST yanıtındaki) `baslangic` ile anlar.
- Erişim kuralları diğer `POST`'larla aynı (`Host`, `Origin`); gövde en çok
  16 KB ve **kullanılmaz** — istekten adres, dosya yolu, cihaz adı alınmaz.
- `EV_ONARIM=0` ile (ve `ev.panel_demo`'da) `onarim: false`: uç yine
  çalışır ama yalnız yoklar, hiçbir şeyi aramaz/çevirmez.
- Bu bilgisayar ev ağında değilse tur yine koşar ama yerel cihazlara
  hiçbir şey göndermez (hepsi `ag_yok`); düğme denetimi **aşamaz**.

Yanıt (`GET /onar`; `POST` buna `basladi` ekler):

    {"calisiyor": false,          // şu an tur koşuyor mu
     "baslangic": 1767268800,     // son başlatılan turun anı | null
     "onarim": true,              // adres onarımı açık mı
     "ev_agi": {"evde": true,     // true | false | null (emin değil)
                "durum": "evde",  // evde | baska_ag | ag_yok | okunamadi |
                                  // ogrenilmedi | bekliyor
                "mesaj": "ev ağında",
                "zaman": 1767268800},   // son denetimin anı | null
     "son": {                     // biten son tur | null (hiç koşmadı)
       "baslangic": 1767268800, "bitis": 1767268806, "sure_sn": 6.2,
       "hata": null,              // tur tamamlanamadıysa kısa metin
       "ozet": {"toplam": 8, "tamam": 6, "onarildi": 1, "kapali": 1,
                "ag_yok": 0, "sorunlu": 0},
       "cihazlar": {
         "sol_lambader": {"ad": "Sol lambader", "durum": "onarildi",
                    "mesaj": "yeni adreste bulundu, adres güncellendi",
                    "hata": null,
                    "eski_adres": "192.168.1.50", "yeni_adres": "192.168.1.51",
                    "onarilabilir": true, "kimlik_var": true,
                    "kimlik_turu": "MAC adresi",
                    "ogrenildi": false, "kalici": true}}}}

`ev_agi` son ev ağı denetimidir ("Ev ağı denetimi" bölümü); denetimin
kurulmadığı yerde (`ev.panel_demo`) `null`. `mesaj` sabit bir Türkçe
cümledir; ağ geçidinin adresi ya da MAC'i hiçbir yanıtta yoktur. `GET
/onar` denetimi kendisi koşturmaz, **son denetimin** sonucunu verir:
denetim her sağlık turunda (en geç ~1 dk'da bir) ve yerel bir cihaza giden
her komut / `/durum` isteğinde yenilenir (10 sn'de en çok bir kez);
`POST /onar` taze okutur.

Cihaz alanları: `mesaj` hazır Türkçe açıklamadır (adres/kimlik içermez,
olduğu gibi gösterilebilir); `hata` sürücü hatasının kısa hâli;
`onarilabilir` bu sürücü ağda aranabiliyor mu (bulut cihazları: `false`);
`kimlik_var` kayıtta bu cihazı tanıtan bir kimlik var mı; `kimlik_turu`
kimliğin adı ("MAC adresi", "sertifika parmak izi" …, değeri değil);
`ogrenildi` bu turda kimliği öğrenildi mi; `kalici` yeni adres
`ogrenilen.json`'a yazılabildi mi (`null`: yazılacak bir şey yoktu).
`eski_adres` / `yeni_adres` yalnız adres değiştiyse doludur — API'de cihaz
adresinin göründüğü **tek** yer burasıdır (panel "192.168.1.50 →
192.168.1.51" diyebilsin diye, bilerek). Kimlik değerleri (MAC, parmak
izi) hiçbir yanıtta yoktur.

`durum` | Anlamı | Panel ne göstermeli
---|---|---
`tamam` | adresinde, cevap veriyor | yeşil "çalışıyor" (`mesaj`: kimliği doğrulandı mı)
`onarildi` | başka adreste bulundu, kayıt oraya çevrildi | yeşil + "adres güncellendi: `eski_adres` → `yeni_adres`"; `kalici == false` ise uyarı: "yeni adres kaydedilemedi, servis yeniden başlarsa eskiye döner"
`kapali` | TV/soundbar cevap vermiyor | gri "kapalı ya da uykuda — açıkken yeniden dene"
`kopuk` | cevap vermiyor, ağda da bulunamadı | kırmızı + `hata`; öneri: fişi/Wi-Fi'ı kontrol et, cihaz ağa dönünce yeniden dene
`kimlik_yok` | cevap vermiyor ve kayıtta kimliği yok → aranamadı | kırmızı + `mesaj`; öneri: adresi `cihazlar.json`'da elle düzelt (kimlik, cihaz çalışırken öğrenilir)
`belirsiz` | kimliğe birden çok cihaz uydu → dokunulmadı | kırmızı + `mesaj`; elle düzeltme gerekir
`ariza` | ağda ve kimliği tutuyor ama sürücü hata veriyor (token, eşleştirme, LAN Control kapalı …) | turuncu + `hata` — adres sorunu **değil**, onarım bunu çözemez
`yanlis_cihaz` | kayıtlı adreste başka bir cihaz cevap veriyor, bizimki bulunamadı | turuncu: "bu adreste başka bir cihaz var; komutlar yanlış cihaza gidebilir"
`ag_yok` | bu bilgisayar ev ağında değil (ya da emin değil): cihaz yoklanmadı | cihaz başına değil, tek genel uyarı: `ev_agi.mesaj` ("Ev ağında değilim")

(`bulundu` yalnız komut satırı aracının kuru koşusunda görülür.)
`son.ozet.ag_yok` = yoklanmayan cihaz sayısı. `son.ozet.sorunlu` = `tamam`
/ `onarildi` / `kapali` / `ag_yok` dışındaki her şey (`ag_yok` cihazın
arızası değildir; eskiden `sorunlu`'ya sayılıyordu).

### Cihaz nasıl tanınır

Bir adaya "bu o cihaz" denmesi için: (1) o adreste **kendi protokolünde**
cevap vermeli, (2) protokol kimliği biliniyor ve görülüyorsa birebir aynı
olmalı — yoksa işletim sisteminin komşu (ARP) tablosundaki MAC'i kayıttaki
MAC'lerden biri olmalı, (3) **tek** aday tutmalı, (4) kayıt çevrildikten
sonra sürücünün `saglik()`'i orada geçmeli; geçmezse adres geri alınır.
Komşu tablosu yalnız ipucudur (bayat olabilir): tek başına karar verdirmez.

Sürücü | Kimlik (`cihazlar.json` alanı) | Nereden okunur | Nasıl aranır
---|---|---|---
`wiz` | MAC (`mac`) | ampulün `getPilot` yanıtı | WiZ yayını (UDP 38899)
`yeelight` | Yeelight kimliği (`yeelight_id`, öğrenilir) + `mac` | SSDP yanıtındaki `id` | Yeelight SSDP yayını
`hue` | köprü kimliği (`kopru_kimligi`) | anahtarsız `/api/0/config` | mDNS + komşu tablosu (kimlikten türeyen MAC)
`cast` | Cast kimliği (`cast_kimligi`, öğrenilir) + öğrenilen MAC | `eureka_info` (`ssdp_udn` / `mac_address`) | mDNS
`samsung_klima` | sertifika parmak izi (`parmak_izi`) | TLS el sıkışması (istek/token gitmez) | 8888 kapısı açık adresler
`miio`, `dreame` | miIO cihaz kimliği (`miio_kimligi`, öğrenilir) | selam (hello) yanıtı | miIO yayını (UDP 54321)
`webos` | yalnız MAC (`mac`) | komşu tablosu | webOS SSDP + komşu tablosu
`homeconnect_yerel` (kahve makinesi) | yalnız MAC (`mac`) — protokol kimliği anahtarsız okunamaz | komşu tablosu; aday yalnız 443 kapısı açık mı diye yoklanır (anahtarlı el sıkışma yok) | komşu tablosu + /24 süpürmesi
`smartthings`, adresi olmayan her kayıt | — | bulut: adresi yok | aranmaz (yalnız sağlık)

Her yerel cihaz için ayrıca MAC kullanılır: kayıttaki `mac` (metin ya da
liste) ve cihaz sağlıklıyken komşu tablosundan öğrenilen `ag_mac`.

**Kimlik öğrenme.** Kaydında kimliği olmayan cihazın kimliği, cihaz
kayıtlı adresinde *sağlıklıyken* bir kez öğrenilir (`ogrenilen.json`'a
yazılır) ve bir daha kendiliğinden değiştirilmez. Bu ilk öğrenme "o an o
adreste duran cihaz kayıtlı cihazdır" varsayımına dayanır; o yüzden
adresler doğruyken bir kez koşulmalı (servis açıkken kendiliğinden olur;
elle: `python -m ev.arac.onar --uygula`).

**Adres değiş tokuşu.** İki aynı tür ampul adres değiştirirse ikisi de
"cevap veriyor" görünür ama komutlar yanlış lambaya gider. Sağlıklı
cihazın kimliği bu yüzden 5 dakikada bir (ve her elle turda) yeniden
sınanır; tutmuyorsa cihaz aranır, bulunursa kayıt çevrilir.

Örnek kayıttaki (`cihazlar.ornek.json`) cihazlar için durum:

Cihaz | Onarılır mı
---|---
`salon_avize`, `lambader` (wiz) | evet — MAC kayıtta (`mac` doldurulduysa)
`gece_lambasi`, `masa_lambasi` (yeelight) | MAC kayda yazıldıysa evet; yoksa Yeelight kimliği çalışırken bir kez öğrenilince evet
`renkli_lamba`, `salon_isiklari` (hue) | evet — köprü kimliği kayıtta (`kopru_kimligi`; `hue_esle` yazar). `DOLDUR` kalırsa kimlik sayılmaz, sürücü de bağlanmaz ve alanın doldurulmadığını söyler
`klima` (samsung_klima) | evet — parmak izi kayıtta ya da çalışırken bir kez öğrenilince (`ogrenilen.json`; sertifika dosyası yerindeyse); token adı eski adrese sabitlenir
`tv` (webos) | yalnız TV **açıkken** ve yalnız MAC'ten (protokol kimliği yok); kapalıyken `kapali` görünür
`soundbar` (cast) | önce kimliği öğrenilmeli (o zamana dek cevap vermezse yalnız `kapali` görünür): kayıtlı adresinde açıkken bir kez yoklanınca kimliği öğrenilir, ondan sonra evet
`temizleyici_salon`, `temizleyici_yatak` (miio) | önce kimliği öğrenilmeli: kayıtlı adreslerinde çalışırken bir kez yoklanınca miIO kimlikleri öğrenilir, ondan sonra evet
`kahve` (homeconnect_yerel) | evet — MAC kayıtta
`yatak_tv` (smartthings), `supurge` (Dreamehome bulutu) | aranmaz — bulut cihazı, adresi yok

Ev ağının tanınmasında yalnız kimliği **kayıtta** olan yerel cihazlar
sayılır (ör. kimliği kayıtlı 7 cihaz varsa en az 4'ü doğrulanmalı; TV
kapalıysa kalan 6'dan 4).

### Öğrenilenler dosyası: `ev/ogrenilen.json`

Bulunan yeni adres `cihazlar.json`'a **yazılmaz**: o dosya elle
düzenlenir; servis yazsaydı her adres değişiminde yeniden biçimlenmiş bir
dosya kalırdı, elle düzenlemeyle de çakışırdı. Yerine servis, yanındaki `ogrenilen.json`
dosyasını yazar (git'e girmez) ve `kayit.yukle()` onu `cihazlar.json`'un
**üstüne** uygular:

    {"_not": "Bu dosyayi ev servisi yazar …",
     "_ev_agi": {"gecitler": [{"adres": "192.168.1.1",
                               "mac": "aa:bb:cc:dd:ee:01",
                               "zaman": "2026-01-01T12:00:00"}]},
     "sol_lambader": {"adres": "192.168.1.51", "kayitli_adres": "192.168.1.50",
                "zaman": "2026-01-01T12:00:00",
                "alanlar": {"ag_mac": "00:00:5e:00:53:00"}}}

- `adres` yalnız `cihazlar.json`'daki adres hâlâ `kayitli_adres` ise
  uygulanır. Adresi `cihazlar.json`'da elle düzeltirsen **elle yazılan
  kazanır**, öğrenilen adres yok sayılır.
- `alanlar` yalnız kimlik alanlarıdır (`kayit.OGRENILEN_ALANLAR`: `mac`,
  `ag_mac`, `yeelight_id`, `cast_kimligi`, `miio_kimligi`, `kopru_kimligi`,
  `parmak_izi`; klima için ayrıca `token_adi`) ve yalnız kayıtta o alan
  **yoksa** (ya da yalnız `DOLDUR` yazıyorsa) eklenir; ad, sürücü, token
  gibi başka hiçbir alan bu dosyadan gelemez. Hue köprü kimliği ve klima
  parmak izi sürücünün kendisi de denetler: öğrenilince anahtar / token
  yeniden başlatmadan sonra da yalnız o cihaza gider.
- Yazma atomiktir (geçici dosya + yeniden adlandırma); yarıda kesilirse
  eski dosya olduğu gibi kalır. Bozuk dosya uyarıyla yok sayılır, servis
  yine açılır.
- `_ev_agi` cihaz değildir: tanınan ev ağının ağ geçidi(leri) — en yeni
  başta, en çok 4, aynı MAC bir kez. Cihaz girişleri yazılırken korunur.
  Yalnız bu girişi silmek = "ev ağını unut" (evde, ilk turda yeniden
  tanınır).
- **Silmek evdeyken zararsızdır:** kayıt `cihazlar.json`'daki hâline döner,
  kimlikler ve ev ağı yeniden öğrenilir (o sırada adresi değişmiş bir
  cihaz varsa yeniden bulunur — kimliği `cihazlar.json`'da ya da ağda
  ise). Ev **dışındayken** silme: servis ev ağını unutur ve bulunduğu ağda
  kayıtlı adreslere kimlik yoklaması yollamaya başlar (yabancı ağ "ev"
  diye tanınmaz — kimlikler tutmaz — ama o birkaç yoklama gider).
- Kalıcı yapmak istersen yeni adresi/kimliği `cihazlar.json`'a kendin
  taşıyabilirsin; öğrenilen giriş o zaman kendiliğinden etkisizleşir.
- Servis açılırken hangi cihazın öğrenilen adresle çalıştığını yazar
  ("ogrenilen adres — sol_lambader: … (cihazlar.json'da …)").
- Çalışan serviste geçiş anında etkilidir: sürücüler adresi her istekte
  kayıttan okur; o cihazın `/durum` önbelleği de atılır.

### Komut satırından: `python -m ev.arac.onar`

    python -m ev.arac.onar              # kuru: yalnız söyler
    python -m ev.arac.onar --uygula     # bulduğunu yazar
    python -m ev.arac.onar --cihaz sol_lambader
    python -m ev.arac.onar --ev-agi-ogren   # ev ağını tanıt
    python -m ev.arac.onar --ev-agi-ekle    # ek erişim noktası

Araç önce **ev ağı denetimini** yapar ve sonucu nedeniyle yazar ("Ev ağı:
EVDE — …", altında görülen ağ geçidi). Ev ağı doğrulanmadıysa — başka ağ,
VPN, ya da ev ağı henüz hiç tanınmamış — cihazlara **hiçbir şey
gönderilmez**, sürücüler kurulmaz, çıkış kodu 3. Bunu yalnız açık bir
istek aşar:

Seçenek | Ne yapar
---|---
`--ev-agi-ogren` | "Şu an evdeyim; bu ağı ev ağı olarak tanı." Kimliği kayıtlı cihazları önce kayıtlı adreslerinde, çoğunluk tutmazsa ağda bir kez arayarak (keşif yayını + süpürme) sayar; tutarsa ağ geçidini `ogrenilen.json`'a yazar (öncekileri siler). Kendisi yazar, `--uygula` istemez; cihaz kayıtlarına dokunmaz. Modem değişince ve servis hiç koşmadan aracı ilk kez kullanırken
`--ev-agi-ogren --zorla` | çoğunluk tutmasa da yazar, ağda arama yapmaz — yalnız evde olduğundan eminsen (ör. kimliği kayıtlı tek cihaz var)
`--ev-agi-ekle` | "Evdeyim ama ağ geçidi başka MAC'le görünüyor" (mesh / genişletici). O anki ağ geçidini tanınanlara **ekler**, öncekileri silmez (en çok 4). Aynı çoğunluk kuralı; yalnız kayıtlı adreslerde sayar (ağda arama yok), `--zorla` almaz; tek başına kullanılır
`--evde-say` | denetimi yalnız **bu koşu** için atlar, hiçbir şey kaydetmez; ilk kez görülen kimlikler bu kipte öğrenilmez

Varsayılan **kuru koşudur**: her cihaz için bildiği kimliği, cevap verip
vermediğini ve `--uygula` ile neyin değişeceğini yazar; hiçbir dosyaya
dokunmaz (ağa yoklama/keşif paketleri ve bir /24 süpürmesi yine çıkar;
sürücünün `saglik()`'i de koşar). `--uygula` yeni adresi ve öğrendiği
kimlikleri `ogrenilen.json`'a yazar. Çıkış kodu: 0 her şey yerinde (ya
da ev ağı tanındı), 1 sorunlu cihaz var / ev ağı tanınamadı, 2 kayıt
okunamadı ya da hatalı seçenek, 3 ev ağı doğrulanamadı — hiçbir şey
gönderilmedi. Servis çalışırken de koşulabilir
(servis dosyayı yalnız açılışta okur; aynı cihazı kendi döngüsünde ayrıca
bulur). Bulut cihazları (SmartThings) ve adresi olmayan kayıtlar
**atlanır**: onarılacak adresleri yok, ve bulut sürücüsünün `saglik()`'i
token yenileyip `gizli.json`'u yazabildiği için çalışan servisin oturumunu
bozmasın. Kahve makinesi araçta anahtarlı oturum açmaz (ikinci bir yerel
istemci olmasın diye): `saglik()`'i yalnız profil zip'i okunuyor mu ve
443 kapısı açık mı diye bakar.

### Sınırlar — ne onarılamaz, neden

- **Kimliği bilinmeyen cihaz aranamaz.** Kayıtta kimliği yoksa ve cihaz
  hiç sağlıklıyken görülmediyse (ör. kimliği henüz öğrenilmemiş bir
  soundbar), adresi değiştiğinde
  onu tanımanın yolu yoktur → `kimlik_yok`; kapalıyken susan cihazlarda
  (TV, soundbar) `kapali` — kapalı mı, taşındı mı ayırt edilemez. Tahmin
  edilmez.
- **Kapalı / fişi çekik cihaz bulunamaz.** Ağda olmayan cihaz aranamaz.
  Aynı adrese dönerse bir sonraki yoklamada (≤ 1 dk) düzelir; başka adrese
  dönerse bir sonraki aramada bulunur (aramalar seyrelir: en geç 30 dk;
  düğmeyle hemen).
- **TV yalnız açıkken** bulunur (kapalıyken ağdan düşüyor) ve yalnız
  MAC'inden; kablodan Wi-Fi'a geçerse MAC'i değişir — ikisini de kayda
  yaz (`"mac": ["…", "…"]`).
- **Yalnız aynı /24.** Cihaz misafir ağına ya da başka bir alt ağa
  düştüyse aranmaz. Bu bilgisayarın hiç ağ bağlantısı yoksa hiçbir şey
  aranmaz (`ag_yok`).
- **Ev ağı denetiminin sınırları** ("Ev ağı denetimi" bölümü):
  - *Tüm trafiği taşıyan VPN evde açıkken* (ör. Tailscale çıkış düğümü)
    ağ geçidi okunamaz → `okunamadi`: yerel cihazlar yoklanmaz, kopan
    cihaz fark edilmez. VPN kapanınca kendiliğinden düzelir. Yalnız kendi
    adreslerini taşıyan VPN (çıkış düğümsüz Tailscale) varsayılan yolu
    değiştirmez, etkilemez.
  - *Modem değişince* (ya da tanıtılmamış bir mesh/genişletici noktasına
    geçince) servis kendini "evde değil" sayar: sağlık susar, **sesli
    komutlar "Ev ağında değilim" der, telefondaki panel 403 alır** — evde
    olduğun hâlde. Bu bilgisayarın başında bir kez
    `python -m ev.arac.onar --ev-agi-ogren` (ya da `--ev-agi-ekle`)
    gerekir. Bildirim gitmez.
  - *Emin olunamayan durumlarda komutlar engellenmez* (`okunamadi`,
    `ogrenilmedi`): başka bir ağda VPN açıkken ya da ev ağı hiç
    tanınmamışken verilen komut kayıtlı adrese gider.
  - *Karar en çok 10 sn bayat olabilir:* ağ değiştikten sonraki ilk
    saniyelerde gelen komut eski karara göre işlenir.
  - *"Kesin evde değil" ağ geçidinin MAC'ini görmeye bağlıdır.* Yabancı
    ağda ağ geçidi henüz komşu tablosunda değilse (bağlanır bağlanmaz,
    hiç trafik yokken; /24 dışındaki ağ geçidine dürtme paketi de
    gönderilmez) durum `okunamadi` kalır ve sunucunun kapıları o süre
    açıktır. Tersine, MAC taşıyan (köprü / "tap" türü) bir VPN evde tüm
    trafiği taşıyorsa `baska_ag` sayılır ve komutlar engellenir.
  - *Ev ağı /24'ten geniş olamaz:* ağ geçidi bu bilgisayarla aynı /24'te
    değilse ev ağı tanıtılamaz.
  - *Sunucunun dışındaki göndericiler denetlenmez:* müzik modunun hızlı
    lamba yolu (`muzik_lamba.py`, ayrı süreç) ve elle koşulan araçlar
    (`arac/` altındaki eşleştirme, token, `kesfet`) ev ağı denetimine
    bakmaz.
  - *Ev ağı hiç tanınmamışken* (ilk kurulum, `ogrenilen.json` silindi)
    servis bulunduğu ağda kayıtlı adreslere sırsız kimlik yoklaması yollar
    (1 dk, 5 dk, 15 dk, sonra 30 dk'da bir; ağ geçidi okunamıyorsa hiç).
    O sırada yerel cihazların **sağlığı izlenmez, bildirim gitmez** —
    evde ilk açılışta `GET /onar` → `ev_agi.durum == "evde"` olduğuna bak;
    değilse `--ev-agi-ogren` (gerekirse `--zorla`). Yabancı ağda bu birkaç paket
    gider; keşif yayını, süpürme, token gitmez ve o ağ "ev" diye
    tanınmaz. İlk açılışı evde yap.
  - *Kimliği kayıtlı cihaz 2'den azsa* ya da çoğu kapalıysa ev ağı
    kendiliğinden tanınamaz: `--ev-agi-ogren --zorla`.
  - *Ağ geçidini başka MAC'le gösteren genişletici / mesh*: bilgisayar
    evin başka bir erişim noktasına geçince ağ geçidinin MAC'i farklı
    görünüyorsa orada "evde değil" sayılır, ta ki o noktada bir kez
    `python -m ev.arac.onar --ev-agi-ekle` koşulana dek (en çok 4 ağ
    geçidi; `--ev-agi-ogren` hepsini silip baştan başlar).
  - *Ağ geçidinin MAC'ini bilen biri* onu taklit eden bir ağ kurarsa
    denetim aşılır. Bu, gizli bir anahtar değil "yanlışlıkla yabancı ağı
    tarama"ya karşı emniyettir.
  - `EV_ONARIM=0` iken ev ağı öğrenilmez; daha önce de tanınmamışsa
    sağlık yoklaması her ağda kayıtlı adreslere gider (eski davranış).
- **Araya giren Wi-Fi genişletici / mesh** bazı cihazların MAC'ini komşu
  tablosunda kendi MAC'iyle gösterebilir. Yalnız MAC'ten tanınan cihazda
  (TV; kimliği henüz öğrenilmemiş Yeelight) bu, cihaz yerindeyken
  **yanlış** `yanlis_cihaz` uyarısı verir (kayıt değişmez, bildirim
  gitmez). Çözüm: görünen MAC'i de kayda ekle (`"mac": ["…", "…"]`).
- **Değiştirilen cihaz** (bozulan ampulün yerine yenisi, aynı adrese):
  kimliği eskisiyle tutmadığı için kalıcı `yanlis_cihaz` görünür.
  `cihazlar.json`'daki kimliği (`mac` vb.) yenisiyle değiştir ve
  `ogrenilen.json`'daki o cihazın girişini sil.
- **Bulut cihazları** (SmartThings) adres taşımaz: yalnız
  "bulut cevap veriyor mu" yoklanır.
- **Adres dışındaki arızalar** (süresi dolmuş token, bozulan eşleştirme,
  kapatılmış LAN Control, klima sertifika dosyasının yokluğu) onarılmaz:
  `ariza` olarak gösterilir.
- **Aynı kimliği sunan iki cihaz** (ör. aynı sertifikayı sunan iki klima)
  ayırt edilemez → `belirsiz`, dokunulmaz.
- **MAC'i rastgeleleştiren cihaz** (bazı telefon/tabletler; ev cihazlarında
  beklenmez) MAC ile tanınamaz.
- **`yanlis_cihaz` uyarısı sürerken** (adreste başka cihaz var, bizimki
  bulunamadı) komutlar o yabancı cihaza gitmeye devam eder; servis bunu
  engellemez, yalnız uyarır.
- **`rutinler.json` ve `cihazlar.json` değişmez:** öğrenilen adres yalnız
  `ogrenilen.json`'dadır; `cihazlar.json`'ı okuyan başka araçlar
  (`kayit.yukle()` kullanmayan) eski adresi görür.
- ⚠️ **Gerçek ağda denenmedi.** Motor, ev ağı denetimi ve bütün kimlik
  yoklamaları sahte ağ/cihazlarla sınandı. Gerçek cihazların kimlik
  uçlarına (WiZ `mac`, Yeelight `id`, Cast `eureka_info`, klima
  sertifikası, miIO selamı) ve bu makinenin yol / komşu tablosu çıktısına
  karşı ilk doğrulama evde, sırayla: `python -m ev.arac.onar` (hiçbir şey
  göndermez; "Ev ağı:" satırında ağ geçidini okuyabildiğini gösterir) →
  `python -m ev.arac.onar --ev-agi-ogren` (kaç cihazın kimliği tuttu) →
  yeniden `python -m ev.arac.onar` (kuru koşu, cihaz cihaz).
- **En sağlam çözüm hâlâ modemde sabit IP vermek** ("Kurulum ayrıntıları"
  1. adım):
  onarım bunun yerine geçmez, o yapılana dek ve yapılamayan cihazlar için
  emniyet ağıdır.

## Kurulum ayrıntıları (bir kez)

Baştaki "Kurulum" bölümünün cihaz tarafı:

1. Modemden ışıklara/temizleyicilere sabit IP ver (modemin "DHCP
   rezervasyonu" / "sabit IP" ayarı, cihazın MAC adresiyle).
2. Yeelight uygulaması → ampul ayarları → **LAN Control**'ü aç.
3. https://account.smartthings.com/tokens → token üret →
   `ev/gizli.json`'a yaz (`ev/gizli.ornek.json`'u kopyala).
4. SmartThings cihaz kimlikleri:
   `python -m ev.arac.kesfet --smartthings`
5. Işıkları bul: `python -m ev.arac.kesfet`
6. (İsteğe bağlı) Home Assistant'tan içe aktarma: HA'nın
   `/config/.storage/core.config_entries` dosyasını kopyala,
   `--ha-yedek DOSYA` ile çalıştır, çıktıyı gözden geçirip yapıştır.
7. Bildirim için: telefona ntfy uygulaması, benzersiz bir konu adı seç,
   `ev/gizli.json`'a `ntfy_konu` yaz, telefonda aynı konuya abone ol.
8. Xiaomi token'ları: `python -m ev.arac.xiaomi_token`
   (aşağıda "Xiaomi hava temizleyici"). HA yedeği varsa `--ha-yedek`
   (adım 6) de token'ları çıkarır.
9. Siemens kahve makinesi: yerel, bulutsuz — aşağıda "Kahve makinesi"
   (profil zip'i bir kez indirilir, `ev/kahve_profil.zip`).

## Philips Hue

Hue ışıkları köprü (bridge) üzerinden, yerel ağdan yönetilir — bulut ve
HA yok. Sürücü `suruculer/hue.py` (Hue API v2, HTTPS), eylemler diğer
ışıklarla (WiZ, Yeelight) aynı — ortak ışık sözleşmesi `isik.py` başlığında:

| Eylem | Değer | Not |
|---|---|---|
| `ac` / `kapat` | — | |
| `parlaklik` | 1–100 (WiZ: 10–100) | kapalı ışığı açar |
| `renk` | `"#rrggbb"` | yalnız ton; parlaklık ayrı kalır. Kapalı ışığı açar. Renk yapamayan (yalnız beyaz) ışık hata verir |
| `renk_sicakligi` | Kelvin — WiZ 2200–6500, Yeelight 1700–6500, Hue 2000–6500 | aralığa sıkıştırılır; kapalı ışığı açar |
| `parlaklik_kis` / `parlaklik_yukselt` | — | 20 puanlık adım; kısma kapalı ışığa dokunmaz, yükseltme kapalı ışığı yalnız açar |
| `durum` | — | `acik`, `parlaklik`, `renk`, `renk_sicakligi` (o an geçerli olmayan `null`) |

Sesle (LLM'siz hızlı yol, `komut_ev.py`): "sol ışığı yüzde 30 yap",
"lambaderi kıs", "ışıkları biraz aç", "renkli lambayı mavi yap", "ışıkları
sıcak beyaz yap". "Işıkları …" bütün lambalara gider; adı geçen lamba yalnız
kendisine. Tanınmayan kelime içeren cümle eşleşmez, sohbete (LLM) düşer.

Kurulum (bir kez, köprünün yanındayken):

    python -m ev.arac.hue_esle

Araç köprüyü ağda arar (bulamazsa `--adres 192.168.1.X` ile ver), "düğmeye
bas" deyince köprünün üstündeki büyük yuvarlak düğmeye bir kez bas (30
saniye bekler). Anahtar `ev/gizli.json`'a (`hue_anahtar`) yazılır, ekrana
yazılmaz. Ardından ışıklar ve odalar `cihazlar.json`'a eklenecek taslak
olarak basılır; `ad` / `takma_adlar` / `oda` alanlarını düzeltip ekle.
Hue uygulamasında biçimi "Iris" olan ışığın taslağı `"simge": "iris"` taşır
(başka biçimler henüz eşlenmiyor; gerekirse elle yaz).
Bir kayıt = bir ışık (`"hue_tur": "light"`) ya da bir odanın tüm ışıkları
(`"hue_tur": "grouped_light"`); `adres` köprünün IP'sidir (modemden sabit
IP ver). Yeniden çalıştırmak zararsız: yalnız yeni ışıkları listeler.
Yalnız köprüyü bulmak için: `python -m ev.arac.kesfet --hue-adres IP`.

Güvenlik: köprünün sertifikası Signify'ın kök sertifikalarına sabitlenir
ve `kopru_kimligi` ile karşılaştırılır. Doğrulama tutmazsa araç durur;
bilerek kapatmanın tek yolu `--tls-dogrulamasiz` (kayıtta
`"tls_dogrulama": false`) — ayrıntı `suruculer/hue.py` başlığında.

⚠️ Renk, renk sıcaklığı ve parlaklık adımı üç ışık sürücüsünde de gerçek
cihazla denenmedi (testler sahte cihazla); nereye bakılacağı her sürücü
dosyasının başlığında.

## Soundbar (Samsung HW-Q800C)

Soundbar'ın **sesi** yerel ağdan, bulutsuz yönetilir: Google Cast alıcı
denetimi (soundbar'daki "Chromecast built-in", TLS 8009). Sürücü
`suruculer/cast.py`, yalnız standart kütüphane. Eşleştirme, hesap, token
yok. Eylem adları TV ile aynı:

| Eylem | Ne yapar |
|---|---|
| `durum` | `acik`, `ses` (0-100), `sessiz`, varsa `uygulama` (Cast ile çalan) |
| `ses` (değer 0-100) | Ses düzeyi (Cast'te 0.0-1.0; yüzdeye çevrilir) |
| `ses_kis` / `ses_yukselt` | 5 adım; önce şimdiki ses okunur, okunamazsa komut yollanmaz |
| `sessiz` / `sesi_ac` | Sessize al / sessizi kaldır |
| `durdur` | Soundbar'a Cast ile yayın yapan uygulamayı durdurur (TV sesini değil) |

`ac` / `kapat` **yok**: Cast alıcıyı açıp kapatamaz; soundbar TV ile
birlikte (HDMI) açılıp kapanır. Sürücü hiçbir zaman uygulama başlatmaz,
yani kendiliğinden ses çıkarmaz.

Kayıt (`cihazlar.json`; hazır örnek `cihazlar.ornek.json`'da):

    "soundbar": {"ad": "Soundbar", "takma_adlar": ["hoparlör", "saundbar", "ses sistemi"],
                 "oda": "salon", "tur": "soundbar", "surucu": "cast",
                 "adres": "192.168.1.X", "kroki": "soundbar"}

İsteğe bağlı emniyet sınırı: kayda `"ses_tavani": N` (1-100) eklenirse
`ses` ve `ses_yukselt` bunun üstüne çıkmaz, panel sürgüsü de orada biter
(yanlış duyulan "sesi 100 yap" için). N'yi ilk gerçek okumadan sonra,
normal dinleme sesinin biraz üstüne koy; tavanda "sesi yükselt" bir şey
yapmaz ama yine "tamam" der. Kumandayla tavanın üstüne çıkılmışsa sürücü
sesi kendiliğinden kısmaz. Ağda aramak için: `python -m ev.arac.kesfet` (ya da
`--cast-adres IP`) — yalnız okur.

Güvenlik: bağlantı şifreli ama soundbar'ın kimliği **doğrulanmaz**. Cast
alıcısı kendinden imzalı, birkaç günde bir yenilenen sertifika sunar; gerçek
kimlik doğrulaması (Cast "device auth") RSA/X.509 doğrulaması ister ve
standart kütüphanede yoktur. Bu kanaldan hiçbir sır gitmez; ev ağındaki kötü
niyetli bir cihaz en fazla sahte durum gösterebilir ya da komutu yutabilir.
Ayrıntı `suruculer/cast.py` başlığında.

⚠️ Gerçek soundbar'la denenmedi (testler sahte alıcıyla; kodlama baytları
resmi protobuf çıktısıyla birebir sınanıyor). İlk denemede bakılacaklar:
Cast sesi soundbar'ın ana sesi mi (TV/HDMI dinlerken de etkiliyor mu);
alıcı sesi `fixed` (ayarlanamaz) bildiriyor mu; soundbar beklemedeyken ağda
kalıyor mu. Alıcının ham bildirdiği (teşhis): sürücünün `_ham_durum()`'u.

### Bu modelde ne yerel, ne değil (araştırma)

| Ne | Yol | Durum |
|---|---|---|
| Ses düzeyi, sessiz, durum, Cast uygulamasını durdurma | Google Cast, TLS 8009 | **Yerel.** Protokol birincil kaynaktan doğrulandı (openscreen `cast_channel.proto`, `message_framer.cc`, `message_util.h`; alıcı mesajları pychromecast kaynağı). Bu soundbar'da çalıştığı ve Cast sesinin ana ses olduğu **cihazda doğrulanmadı.** |
| Ad / model / üretici okuma | Düz HTTP 8008 `/setup/eureka_info` | Yerel, yalnız okuma. Uç Google'ca belgelenmemiş; alan adları pychromecast `dial.py`'den. |
| Ses modu, woofer, giriş seçimi, açma/kapama | Samsung "IP control" (HTTPS 1516, JSON-RPC) | **Bu modelde büyük olasılıkla yok — doğrulanmadı.** Samsung'un resmi belgesi bulunamadı; bilinen her şey topluluk kodu ve kendi içinde çelişkili: bir entegrasyon yalnız 2024 (D serisi) modelleri sayıp "2023 ve öncesi çalışmaz" diyor, öteki yalnız Q990D'de denenmiş ama "IP control ayarı olan modeller" (depo açıklamasında "2022+") diyor; forumda Q990C/Q930C (2023) kullanıcıları bağlanamadığını yazıyor. Destekleyen modellerde SmartThings uygulamasında cihaz → ⋮ → Ayarlar → **IP control** anahtarı açılmadan kapı kapalıdır. Denenen soundbar'da 1516 kapalıydı: bu tek başına "yok" ile "kapalı"yı ayırmaz — ayıran, uygulamada o anahtarın görünüp görünmediğidir (uygulamada bir dakikalık bakış). Varsa ses modu / woofer / giriş / açma-kapama için yerel sürücü yazılabilir. |
| Gece modu, ses yükseltici (voice), bas güçlendirme | — | 1516 API'sinde bile **yok** (o entegrasyonların kendi beyanı). Yalnız bulut. |
| Ses modu, woofer, gece modu, giriş (bulut) | SmartThings bulut API'si, `execute` yeteneği (`/sec/networkaudio/soundmode`, `/sec/networkaudio/advancedaudio` …) | **Kurulmadı.** 2022 (Q800B) ve 2024 (Q930D) modellerinde çalıştığı bildirilmiş; Q800C için **doğrulanmadı**. Samsung "özel yetenek, desteklemiyoruz" diyor; Aralık 2024'te bazı soundbar'larda (Q990C dahil) giriş seçimi bozuldu. |
| 15500 kapısı | — | **Bilinmiyor.** Belgesi bulunamadı (yalnız Samsung TV'lerde de açık göründüğüne dair forum notları). Sürücü dokunmaz. |
| AirPlay, Spotify Connect, Tidal Connect | — | Soundbar duyuruyor; bu katmanda sürücüsü yok. |

**Bulut yolu (SmartThings) neden kurulmadı:** kişisel erişim anahtarı (PAT)
artık yalnız **24 saat** geçerli (30 Aralık 2024'ten beri; SmartThings
belgesi). Kalıcı erişim için OAuth'lu bir "Service Integration" gerekir;
uzun ömürlü PAT ücretli geliştirici planına geliyor (Aralık 2026 duyurusu,
henüz yok). Bu yüzden "Kurulum ayrıntıları" 3. adımı ve
`suruculer/smartthings.py` bugünkü hâliyle günlük kullanımda çalışmaz.
İstenirse ayrı bir iş olarak, Samsung hesabıyla ve internet bağımlılığıyla
yapılır.

**TV ile ilişki:** soundbar TV'ye HDMI ile bağlı, yani TV'nin sesi
soundbar'dan çıkar. TV sürücüsünün (`webos.py`) ses eylemleri TV'nin kendi
ses API'sine gider; bunun soundbar'ı sürüp sürmediği TV'nin HDMI ses
eşlemesine bağlıdır (webOS bazı çıkışlarda yalnız adım adım ses verir, bazı
çıkışlarda hiç vermez — Home Assistant'ın webostv kaynağı; **bu TV'de
doğrulanmadı**). Hangisinin
"ses"in sahibi olacağı ilk gerçek denemede belli olur: TV'nin ve
soundbar'ın `durum`'undaki `ses` aynı sayıyı gösteriyorsa ikisi de aynı
sesi yönetiyor demektir.

**Sesli komut:** kayıt `"tur": "soundbar"` ile girilince "sesi kıs / sesi
15 yap" soundbar'a gider. ⚠️ Aynı anda `komut_ev.py`'de "sesi kapat" →
soundbar `kapat` (yok → "bunu yapamıyor") ve "televizyonun sesini kapat" →
**TV'yi kapatır** olur. Sıra şu: önce `komut_ev.py`'deki `_ses_komutu_mu`
soundbar varken de "sessiz / sesi_ac"a çevirmeli, sonra kayıt
`"tur": "soundbar"` ile girer. O değişiklikten önce kayıt `"tur": "diger"`
ile girilirse sesli komutlar bugünkü gibi TV'de kalır, soundbar yalnız
panelde (ve sohbetteki araçta) görünür. Rutinlere soundbar için `kapat`
yazma (yok; rutin "ulaşamadım" der) — `sessiz` kullan.

Kaynaklar: [cast_channel.proto](https://chromium.googlesource.com/openscreen/+/refs/heads/main/cast/common/channel/proto/cast_channel.proto) ·
[message_framer.cc](https://chromium.googlesource.com/openscreen/+/refs/heads/main/cast/common/channel/message_framer.cc) ·
[message_util.h](https://chromium.googlesource.com/openscreen/+/refs/heads/main/cast/common/channel/message_util.h) ·
[cast_auth_util.cc](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/components/media_router/common/providers/cast/channel/cast_auth_util.cc) ·
[pychromecast](https://github.com/home-assistant-libs/pychromecast) ·
[SmartThings PAT belgesi](https://developer.smartthings.com/docs/getting-started/authorization-and-permissions) ·
[PAT duyurusu](https://community.smartthings.com/t/update-on-long-lived-personal-access-tokens-pats-expiration-delayed-new-features-coming/314618) ·
1516 (topluluk): [ZtF](https://github.com/ZtF/hass-samsung-soundbar-local),
[kjanko](https://github.com/kjanko/samsung-homeassistant-soundbar),
[forum](https://community.home-assistant.io/t/samsung-soundbar-local/884397) ·
bulut ayarları (topluluk): [Q990B başlığı](https://community.smartthings.com/t/hw-q990b-q995b-the-app-can-control-the-sound-mode-but-i-cannot-find-it-in-smart-things-capabilities/247058),
[giriş seçimi bozulması](https://community.smartthings.com/t/mediainputsource-capability-has-disappeared-for-some-samsung-soundbars/292356),
[Q930D betiği](https://gist.github.com/c-kick/e15c233262e0050dd3f56a6070525862)

## Samsung klima

Samsung oda kliması yerel ağdan, doğrudan yönetilir — SmartThings bulutu
ve HA yok. Sürücü `suruculer/samsung_klima.py`; klimanın 8888 numaralı
kapısındaki HTTPS arayüzüyle konuşur (ağda kendini `SHP/1.0
Air_Conditioner` diye tanıtan 2016–2019 modelleri). Protokolün resmi
belgesi yok; uçlar ve akış açık kaynak entegrasyonların kodundan alındı
(kaynak listesi sürücünün ve aracın başlığında).

Eylemler:

| Eylem | Değer |
|---|---|
| `ac` | — ; panel `{"deger": "<mod>"}` da yollayabilir: açar ve o moda geçer (kayıttaki `acilis_modu`nu ezer). Değersiz `ac` eskisi gibi `acilis_modu`yla açar |
| `kapat` | — |
| `sicaklik_ayarla` | °C, 16–30 (aralık dışı değer sınıra çekilir) |
| `mod` | `sogutma`, `isitma`, `nem_alma`, `fan`, `otomatik` |
| `fan_hizi` | `otomatik`, `dusuk`, `orta`, `yuksek`, `cok_yuksek` (ya da 0–4; eski `turbo` = `cok_yuksek`) |
| `salinim` | `kapali`, `dikey`, `yatay`, `hepsi` |
| `ozel_mod` | `kapali`, `sessiz`, `uyku`, `hizli`, `konfor` (eski `turbo` = `hizli`) |
| `bip`, `oto_kurutma`, `hava_temizleme` | `ac` / `kapat` (komut bipi, kapanınca iç kurutma, Spi hava temizleme) |
| `durum` | `acik`, `sicaklik` (oda), `hedef_sicaklik`, `mod`, `fan_hizi`, `fan_basamak`, `salinim`, `ozel_mod`, `dis_sicaklik` (yaklaşık; yoksa alan yok), `filtre_uyarisi`, `bip`, `oto_kurutma`, `hava_temizleme`, `model` |

`mod` ve `sicaklik_ayarla` klimayı kendiliğinden açmaz; açmak için `ac`.
Sesli komutta bugün çalışanlar: "klimayı aç / kapat", "klimayı 24 yap".
`desteklenen_modlar` kaldırıldı: klimanın `supportedModes` listesi ısıtırken
bile Heat içermiyor, güvenilmez. Gerçek cihazda görülenler ve
seçeneklerin önekle okunması sürücünün başında.

### Panel yaprağı ve kapanma zamanlayıcısı

Panelde klimanın kendi yaprağı var (`panel.html`, `klima…` blokları):
mod rengiyle parlayan güç düğmesi, iç ünite + hava akışı çizimi, 270°
kadran (sürükleme / halkaya dokunma bırakınca **tek** istek; −/+ ve ok
tuşları ~700 ms toplanıp tek istek), mod sırası (kapalıyken moda dokunmak
`ac` + mod), fan Oto + 4 basamak, kanat, özel mod çipleri (etkin olana
dokunmak kapatır), "Kapanma" çipleri ve katlı "Daha fazla" (filtre notu,
kapanınca kurut, bip, hava temizleme). Yazmadan sonra değer hemen görünür,
"Ayarlanıyor…" yazar; klima ~15 sn içinde yeni hâli bildirmezse eski
değere döner ve kırmızı not çıkar. Kapalıyken ve fan modunda büyük sayı
oda sıcaklığıdır, kadran kilitlidir. Ekran hareketi yaprak kapanınca ve
`prefers-reduced-motion`'da durur.

Kapanma zamanlayıcısı (`kapanma.py`) sunucudadır, cihazdan bağımsızdır
(klimanın kendi `Sleep_1`'i tutmadı). `POST /kapanma/<kimlik>`
`{"dakika": 1–720}` kurar, `{"dakika": 0}` iptal eder; `GET /durum/<kimlik>`
yanıtında `durum.kapanma: {sure_dk, kalan_sn} | null`. Kapatılamayan
cihaza (`kapat` yok) 400. Cihaz panelden, sesle, rutinle ya da kumandayla
kapatılırsa kayıt kendiliğinden silinir. Kayıtlar `kapanma.json`'da
(`zamanlayici.json`'un yanı; `kurulum/kur.sh` kurulumunda `/var/lib/haaland/.local/state/haaland/`)
— kod klasörü dışında, `guncelle.sh` dokunmaz, servis yeniden başlayınca
sürer (30 dk'dan fazla gecikmiş kayıt atılır).

### 1. Sertifika dosyası (bir kez)

Klima, belirli bir istemci sertifikası göstermeyen isteği reddeder (HTTP
400). Bütün topluluk entegrasyonlarının kullandığı dosya `ac14k_m.pem`:
konusu `CN=AC14K_M, O=Samsung Electronics`, içinde özel anahtar var.
Kökeni hiçbir kaynakta belgelenmemiş (Samsung'un kendi yazılımından
çıkarıldığı söylenir — teyitsiz). **Bu dosya depoya konmaz** — üçüncü
tarafa ait anahtar malzemesi ve dağıtan depolarda onu kapsayan bir lisans
beyanı yok. Sunucunun koştuğu makinede elle yerine konur (`kurulum/kur.sh`
kurulumunda servis kullanıcısının evi: `/var/lib/haaland/.config/ev/ac14k_m.pem`):

    mkdir -p ~/.config/ev
    curl -fsSL -o ~/.config/ev/ac14k_m.pem \
      https://raw.githubusercontent.com/SebuZet/samsungrac/master/custom_components/climate_ip/ac14k_m.pem
    chmod 600 ~/.config/ev/ac14k_m.pem
    shasum -a 256 ~/.config/ev/ac14k_m.pem

Son komutun çıktısı
`ed76180c12e41ead941ce23ded274cebd51f1147cc85933adedb89e3dc020da3` ile
başlamalı (indirilen dosya; aynı dosya
`cicciovo/homebridge-samsung-airconditioner` deposunda da var). Başka bir
kopya kullanılırsa araç, içindeki `AC14K_M` sertifikasını parmak izinden
tanır; tanımazsa uyarır.

Dosya başka yerde duracaksa: kayıtta `"sertifika": "/tam/yol.pem"`, ya da
`EV_KLIMA_SERTIFIKA` ortam değişkeni, ya da araçta `--sertifika`.

### 2. Eşleştirme (bir kez, klimanın yanında, kumanda elde)

Klima fişte ama **kapalı** olmalı.

    python -m ev.arac.klima_esle --adres 192.168.1.X

Araç önce "kapalı mı?" diye sorar (Enter), sonra "ŞİMDİ kumandadan klimayı
AÇ" deyince klimayı aç (60 saniye bekler; `--sure 120` ile uzar). macOS
"gelen bağlantılara izin ver?" diye sorarsa izin ver: klima token'ı bu
bilgisayarın 8889 numaralı kapısına yollar.
Token `ev/gizli.json`'a (`samsung_klima_token_<adres>`) yazılır, ekrana
yazılmaz. Ardından `cihazlar.json`'a eklenecek kayıt basılır:

    "klima": {
      "ad": "Klima", "takma_adlar": [], "oda": "salon", "tur": "klima",
      "surucu": "samsung_klima", "adres": "192.168.1.X",
      "token_adi": "samsung_klima_token_192_168_1_X",
      "parmak_izi": "<aracın bastığı değer>"
    }

Yeniden çalıştırmak zararsız: token geçerliyse klimaya dokunmaz. İkinci
bir klima için aynı komut onun adresiyle (`--kimlik yatak_klima`) koşulur.

Süre dolarsa araç en sık nedenleri sırayla söyler (klima başta kapalı
değildi → bilgisayar gelen bağlantıyı engelledi → kumanda yerine iç
ünitenin düğmesi).

### Güvenlik ve sınırlar

- Klima çok eski bir şifreleme (TLS 1.0, SHA-1 sertifika) konuşuyor.
  Gereken gevşek ayarlar **yalnız bu sürücünün bağlantısına** uygulanır
  (`samsung_klima.tls_baglami`); makinenin geri kalanı etkilenmez. Ek paket
  yok: geliştirme makinesinde (macOS, Python 3.14, OpenSSL 3.5) Python'un kendi `ssl` modülü bu
  ayarlarla TLS 1.0 + AES-CBC-SHA konuşabiliyor (sahte klimayla, kendi
  içinde denendi). Klimanın gerçekte hangi sürümü/şifreyi istediği hiçbir
  kaynakta yazmıyor; gerçek klimayla el sıkışmanın hangi işletim
  sisteminde (hangi OpenSSL ile) yapıldığı kayıtlı değil.
- Klimanın kendi sertifikası doğrulanamıyor (hangi köke bağlı olduğu
  belgelenmemiş; hiçbir entegrasyon doğrulamıyor). Yerine kayıttaki
  `parmak_izi`: eşleştirmede görülen sertifikaya sabitler, tutmazsa token
  gönderilmez.
- Klima aynı anda tek bağlantı kaldırıyor: sürücü istekleri sıraya sokar.
  Durumu çok sık sormak cihazı yorar (panelde yoklama aralığı
  `panel_bilgi.YAVAS_SURUCULER` ile seyreltilebilir).
- Kaynaklara göre klima kumandayla kapalıyken (bekleme) de ağdadır ve
  `ac` çalışır; fişten çekilirse ağdan düşer (sağlıkta "kopuk" görünür).

⚠️ Gerçek cihazda yalnız bir klima (TP6X_RAC_17K): durum okuma,
açma / kapama, sıcaklık ayarı ve sürücünün başında sayılan seçenekler
denendi; soğutma modu denenmedi. O denemenin hangi işletim sisteminden
yapıldığı ve token'ın eşleştirme aracıyla (`klima_esle`) alınıp alınmadığı
kayıtlı değil: eşleştirme aracını denenmemiş say. Başka modeller denenmedi.
Testler sahte soketle, ayrıca TLS 1.0'a kilitli sahte bir klimayla uçtan
uca. Başka bir klimada en olası sorunlar: (1) klima token'ı hiç yollamaz —
bazı yeni yazılımlarda yerel eşleştirmenin çalışmadığı bildirildi; (2)
şifreleme el sıkışması tutmaz — klima yalnız 3DES/RC4 istiyorsa bugünkü
OpenSSL'de yok; (3) model bazı modları/alanları farklı adlandırır
(`durum` bilinmeyen değeri olduğu gibi gösterir).

## Xiaomi hava temizleyici

Sürücü `suruculer/miio.py`: cihazla yerel ağdan konuşur (miIO/MIoT, UDP
54321) — bulut, HA ve `python-miio` yok. Eylemler: `ac`, `kapat`,
`mod` (otomatik / uyku / favori / elle), `fan_hizi` (1-3, elle mod),
`favori_hiz` (0-14), `ekran` (kapali / kisik / parlak), `cocuk_kilidi`,
`uyari_sesi`, `durum` (açık mı, PM2.5 = `hava_kalitesi`, mod, filtre ömrü
%, sıcaklık, nem).

Yerel kontrol için cihaza özel bir **token** gerekir; Xiaomi Home
uygulaması bunu göstermez. Bir kez, **kendi terminalinde** çalıştır:

    python -m ev.arac.xiaomi_token

1. Xiaomi Home hesabının e-postasını ve şifresini sorar (şifre yazarken
   görünmez; yalnız Xiaomi'ye gider, hiçbir yere kaydedilmez).
2. Xiaomi ek doğrulama isterse: güvenlik resmi açılır (içindeki yazıyı
   yaz) ya da e-posta/SMS ile kod gelir (kodu yaz). Xiaomi günde 3-5 kod
   gönderir — komutu üst üste çalıştırma.
3. Cihazlar ad / model / adres olarak listelenir; Enter'a basınca
   sürücüsü olan cihazlar (tablodaki temizleyiciler, tablodaki robot
   süpürge) seçilir, odaları sorulur.
4. Token `ev/gizli.json`'a (`miio_token_<kimlik>`) yazılır, ekrana
   yazılmaz; dosyanın önceki hali `ev/gizli-yedek/` altında durur
   (git'e girmez). Sonda basılan kaydı `cihazlar.json`'a ekle, sonra
   `./haaland yeniden ev`. Sıra önemli: kayıt, token'ı olmadan
   `cihazlar.json`'a girerse ev servisi açılışta durur.

Şifreyle giriş olmazsa (hesap Google/Apple ile açılmış, doğrulama
tutmuyor): `... -m ev.arac.xiaomi_token --baglanti` — şifre sormaz,
bastığı bağlantı tarayıcıda açılır, girişi Xiaomi'nin kendi sayfasında
yaparsın. Yalnız bir bölge sunucusuna bakmak için `--bolge de`.

Panelde "token yanlış olabilir" görürsen (cihaz Xiaomi Home'dan silinip
yeniden eklenince token değişir) aynı komutu yeniden çalıştır. Cihazın
adresi değişmesin diye modemden sabit IP ver.

Yeni model: `suruculer/miio.py`'deki `MODELLER` tablosuna bir satır
(özellik kimlikleri https://miot-spec.org/miot-spec-v2/instances listesinden
bulunan resmi tanımdan). Tabloda olmayan modele sürücü hiçbir şey yazmaz.
Bugün tabloda: Smart Air Purifier Elite (`zhimi.airp.meb1`,
`xiaomi.airp.meb1`, `xiaomi.airp.meb2`, `zhimi.airp.meb2`), Air Purifier 4
(`zhimi.airp.mb5`), 4 Pro (`zhimi.airp.vb4`), 4 Lite (`zhimi.airp.rmb1`),
4 Compact (`xiaomi.airp.cpa4`). 4 Lite ve 4 Compact'ta fan kademesi ve
elle mod yok (`fan_hizi` "bu modelde yok" der); 4 Compact sıcaklık ve nem
de ölçmüyor.

Sesle (LLM'siz hızlı yol, `komut_ev.py`): "temizleyiciyi aç / kapat",
"temizleyiciyi uyku moduna al", "temizleyiciyi otomatiğe al",
"temizleyicinin fan hızını 2 yap". Temizleyici cümlede anılmalı; birden
çok temizleyici varsa oda ("yataktaki temizleyiciyi …") ya da ad daraltır.

Bağımlılık: şifreleme için `cryptography` paketi (venv'de zaten var).
`python-miio` artık gerekmiyor.

Gerçek cihaz: Elite (`zhimi.airp.meb1`) ile denendi — durum
okundu, aynı değeri yazma kabul edildi. ⚠️ 4 Pro ve 4 Compact satırları
yalnız resmi tanımdan; gerçek cihazda denenmedi.

## Dreame robot süpürge

Sürücü `suruculer/dreame.py` (`"surucu": "dreame"`, `"tur": "supurge"`),
iki bağlantı yolu:

- **Dreamehome bulutu** (`"baglanti": "dreamehome"`) — Dreamehome
  uygulamasına kayıtlı süpürgeler (ör. L20 Ultra) böyle bağlanır; internet
  ister. Kurulum aşağıda.
- **Yerel** (varsayılan; temizleyiciyle aynı miIO/MIoT, UDP 54321, token) —
  yalnız Xiaomi Home'a kayıtlı süpürgelerde.

Temel eylemler ikisinde de aynı: `supur` (başlat / kaldığı yerden devam),
`duraklat`, `devam`, `durdur`, `sarja_gonder`, `durum` (`acik` = çalışıyor mu,
`durum` = "süpürüyor", "şarj oluyor" … , `pil` %, `hata` metni), `ozet`
(durumu tek cümleyle söyler). `ac` / `kapat` yok. L20 Ultra'da ayrıca
ayarlar, istasyon işleri ve oda temizliği var (aşağıda "Ayarlar, istasyon,
oda temizliği"). Panel yaprağı için ayrıca: `durum()`'da `hal` (rihtim,
bosta, istasyon, calisiyor, donuyor, duraklatildi, yarim, hata, mesgul) +
`hal_beri`; `iptal` (her hâlden işi bitirir: kurutmayı durdurur, açık
görevi kapatır, gerekirse eve yollar, yeniden okuyup tek cümleyle söyler;
istasyon kendi işindeyken reddeder); `cocuk_kilidi`, `halida_emis_artir`;
`oda_temizle` "3, 5; 2 kez" (harita numarası + tekrar 1-3). Bu üç yeni
eylem `"rutin": false` taşır: rutin adımı olmaz, sesli komutta da yok.
Harita: `suruculer/dreame_harita.py` (Tasshack'ten, MIT) robotun haritasını
çözer ve çizer; servis `ev/supurge_harita.py`, uçlar yukarıdaki
`/harita/…`. Dreame girişi bu yoldan asla başlatılmaz (kayıtlı oturum).

Sesle (`komut_ev.py`, testi `tests/test_komut_ev_supurge_ek.py`):
"süpürgeyi başlat / çalıştır", "evi süpür", "her yeri süpür" (tam
temizlik), "süpürgeyi duraklat", "süpürgeyi durdur", "süpürgeyi şarja
gönder / istasyona gönder", "süpürge ne durumda" (`ozet` cümlesi),
"süpürgeyi sessize al" / "süpürgenin emişini turbo yap" (`emis`),
"süpürgenin sesini 40 yap", "süpürge paspası yıkasın", "süpürgenin
paspasını kurut", "süpürgenin tozunu boşalt", "süpürge nerede" (`bul`),
"süpürgeyi devam ettir". Süpürge cümlede anılmalı ("müziği durdur"
süpürgeye gitmez). Tek istisna oda temizliği: kayıtta `"odalar"` varsa
(aşağıda `dreame_odalar`) "mutfağı süpür", "salonu ve mutfağı temizle"
yalnız o odaları temizler; listede olmayan oda ("balkonu süpür")
eşleşmez, tam temizlik başlatmaz. `"odalar"` yoksa "mutfağı süpür" tam
temizliktir.

### Dreamehome bulutuyla bağlama

🧑 Kendi terminalinde, depo kökünden:

```
python -m ev.arac.dreame_giris          # e-posta + şifre
python -m ev.arac.dreame_giris --kod    # e-postaya gelen kodla
```

Araç Dreame hesabının e-postasını ve şifresini sorar (şifre yazarken
görünmez; komut satırından verilemez, hiçbir yere yazılmaz). `ev/gizli.json`
dosyasına yalnız Dreame'in verdiği oturum (`dreame_oturum`: erişim +
yenileme belirteci, bitiş anı, bölge) yazılır. Sonra hesaptaki cihazları
ad / model / çevrimiçi diye listeler ve `cihazlar.json`'a yapıştırılacak
kaydı basar:

```json
"supurge": {"ad": "Süpürge", "takma_adlar": [], "oda": "mutfak",
            "tur": "supurge", "surucu": "dreame",
            "baglanti": "dreamehome", "model": "dreame.vacuum.r2253b"}
```

Bilinmesi gerekenler:

- **Şifre reddedilirse araç yeniden denemez; sen de hemen deneme.** Dreame
  üst üste yanlış denemede hesabı kilitleyebiliyor. Şifre unutulduysa:
  uygulamada çıkış → "Şifremi unuttum". Hesap Google / Apple ile açıldıysa
  şifresi olmayabilir: uygulamada Ayarlar > Hesap ve Güvenlik > Şifre.
- **`--kod` denenmemiş, tek kaynaklı bir yol** (genericJE/dreame-mocker).
  Kaynağın uyarısı: kodla giriş hesabın ayrı bir kimliğine düşebilir ve
  cihazlar görünmeyebilir. Kod hakkı sınırlı; araç kendiliğinden yeniden
  kod istemez.
- **Bölge — hesap ortak, cihazlar sunucuya bağlı.** Giriş birkaç bölge
  sunucusunda da kabul edilir ama cihaz listesi yalnız cihazların kayıtlı
  olduğu sunucuda doludur (Homey istemcisi: "EU/US/SG accounts are shared,
  devices are not"; Tasshack belgesi: "mismatched regions will result in
  login failed or device not found"). **Gerçek bir girişte görüldü
  (Türkiye'de açılmış bir hesap): `eu` girişi kabul etti,
  listesi boş döndü; cihazlar `sg`'deydi.**
  Türkiye'nin hangi sunucuda olduğunu veren kaynak yok (bilinenler:
  Avustralya / Yeni Zelanda / İsrail `sg`, ABD / Kanada `us`). Araç listeyi
  önce giriş yapılan sunucuya, boşsa aynı oturumla öbür sunuculara sorar ve
  her birinin cevabını ayrı yazar ("cihaz yok" / "bu girişi tanımadı" /
  "ulaşılamadı"). Öbür sunucular girişi tanımıyorsa oraya **ayrı giriş**
  gerekir: `--bolge sg` (seçenekler: eu, us, cn, ru, sg, kr, by) — her
  çalıştırmada tek giriş, araç şifreyle sunucuları kendiliğinden dolaşmaz.
  E-posta bir sunucuda hiç kayıtlı değilse Dreame HTTP 400 `invalid_user`
  döner; kaynağa göre bu yanlış şifre denemesi sayılmaz (yanlış şifre:
  401, beş denemede hesap ~15 dk kilitlenir).
- **Cihaz çıkmasa da oturum saklanır:** sonraki bakış şifre istemez. Başka
  sunucu için `--bolge`, başka hesap için `--yeniden`.
- **Tanı dosyası:** her çalıştırma `~/.local/state/haaland/dreame_tani.json`
  dosyasına sırsız bir özet yazar — giriş yanıtının `region` / `domain` /
  `country` / `lang` değerleri ve alan adları, kiracı numarası varsayılan
  mı, her sunucunun HTTP kodu / `code` / kayıt sayısı / yollanan
  `Dreame-Rlc` üçlüsü. Belirteç, kullanıcı numarası, cihaz numarası,
  e-posta yazılmaz.
- **Model tabloda yoksa** araç model adını gösterir, kayıt basmaz; oturum
  yine kaydedilir. `suruculer/dreame.py` `_TASSHACK_KAYNAKLI`'ya bir satır
  eklenince araç yeniden çalıştırılır, şifre sorulmaz.
- **Telefondaki uygulama** bu girişten sonra yeniden giriş isteyebilir
  (Brandawg93 README: "automation logins can invalidate the Dreamehome app
  session"). Sürekli çakışırsa oradaki çözüm ikinci bir Dreame hesabı açıp
  süpürgeyi ona paylaştırmak; araç o hesapla `--yeniden` ile çalıştırılır.
- **Oturum:** erişim belirteci süresi dolmadan sürücü tarafından yenilenir
  ve `gizli.json`'a geri yazılır. Yenileme reddedilirse süpürge kartı
  "Dreame oturumu düşmüş" der: araç yeniden çalıştırılır, servis yeniden
  başlatılmadan düzelir.
- **İnternet yoksa süpürge yönetilemez.** Durum 60 sn'de bir sorulur
  (`panel_bilgi.YAVAS_SURUCULER`); canlı itme (MQTT) yok. Hareket komutu
  zaman aşımına uğrarsa **yeniden yollanmaz** (çalışmış olabilir): karta
  bakıp gerekirse yeniden basılır.

### Ayarlar, istasyon, oda temizliği (L20 Ultra)

Bu eylemler **yalnız gerçek cihaz dökümü alınmış modelde** sunulur
(`dreame_ozellik.DOKUMDE_VAR`; bugün `dreame.vacuum.r2394a`). Başka modelde
kartta ve eylem listesinde hiç görünmezler.

| Eylem | Değer | Ne yapar |
|---|---|---|
| `devam` | — | Duraklatılan işi sürdürür. Duraklatılmamışsa **hata verir**, yeni temizlik başlatmaz (dökümü olmayan modellerde `supur` ile aynıdır) |
| `emis` | sessiz / standart / güçlü / turbo | Emiş gücü |
| `nem` | 1–32 ya da az / orta / çok | Paspas nemi |
| `kip` | süpür ve sil / yalnız süpür / yalnız sil / önce süpür sonra sil | Temizlik kipi (görev sürerken değişmez) |
| `cleangenius` | kapalı / günlük / derin | Robotun ayarları kendi seçtiği kip |
| `oda_temizle` | oda adı; birden çok: "mutfak, salon" | Yalnız o odaları temizler |
| `paspas_yika`, `kurut`, `kurutmayi_durdur`, `toz_bosalt` | — | İstasyon işleri |
| `ses` | 0–100 | Robotun konuşma sesi (deneme sesi çalmaz) |
| `rahatsiz_etme` | aç / kapat / "22:00-08:00" | Rahatsız etmeyin |
| `bul` | — | Robot sesle yerini bildirir |
| `ayrinti` | — | Bütün okunabilenler: sarf ömürleri, hazneler, ayarlar, toplamlar (kartta düğmesi yok) |

- Tanınmayan değer: Türkçe hata + seçenek listesi, süpürgeye hiçbir şey
  gitmez. Robot o işe uygun halde değilse (ör. çalışırken `kurut`) eylem
  robotun o anki halini söyleyerek reddeder.
- **CleanGenius açıkken** tam temizlikte (`supur`) robot emişi, kipi ve
  nemi kendi seçer; bu üç ayar o zaman yalnız oda temizliğinde geçerlidir.
  Eylemin sonucu bunu not olarak söyler.
- `durum` bu modelde ek alanlar verir: `kip`, `emis`, `nem`, `ses`,
  `cleangenius`, `istasyon`, görev sürerken `alan_m2` / `sure_dk` /
  `ilerleme`, ve `uyari` — hazne uyarıları ("temiz su az") ile kalan ömrü
  eşiğin altına inen sarf malzemesi ("ana fırça %14 — yakında değişmeli").
  Eşik varsayılan %20 (%5 ve altı "değiştir"); kayıtta `"sarf_esigi": 35`
  gibi değiştirilir.

**Oda listesi.** Oda adları ve numaraları süpürgenin kayıtlı haritasından
bir kez okunur ve kayda yazılır:

```
python -m ev.arac.dreame_odalar
```

Araç yalnız okur: süpürgeden harita dosyasının adını (6.8) okur, Dreame
bulutundan dosyanın indirme adresini ister, dosyayı indirip **bellekte**
çözer. Ekrana ve `~/.local/state/haaland/dreame_odalar.json` dosyasına
yalnız oda adı + numarası yazılır; harita, koordinatlar, dosya adı ve
indirme adresi hiçbir yere yazılmaz (ev planı özel veridir). Bastığı
`"odalar": {"Mutfak": 3, …}` satırı `cihazlar.json`'daki süpürge kaydına
eklenir (adlar serbestçe değiştirilebilir; numaralar önemli) ve servis
yeniden başlatılır. `oda_temizle` ancak o zaman sunulur. Uygulamada oda
bölünür / birleştirilirse ya da harita yeniden çıkarılırsa numaralar
değişir: araç yeniden çalıştırılır. Birden fazla kayıtlı harita (kat)
varsa ve hangisinin güncel olduğu anlaşılamıyorsa araç liste vermez.

⚠️ Bu bölümdeki **hiçbir yazma / eylem ve oda aracı gerçek süpürgeyle
denenmedi**; biçimler Tasshack ve Brandawg93 kodundan. Deneme
sırası, riske göre:

1. **Yalnız okuma** (süpürge yerinden oynamaz, hiçbir ayar değişmez):
   `durum`, `ozet`, `ayrinti`; `python -m ev.arac.dreame_odalar`.
2. **Geri alınabilir ayarlar** — eski değeri not et → yaz → `durum` /
   `ayrinti` ile geri oku → eski değere dön. Sırayla: `ses` (ör. mevcut → 5 aşağı →
   mevcut; ses çıkmamalı), `nem` (mevcut → bir adım → mevcut), `emis` (mevcut → bir kademe →
   mevcut), `rahatsiz_etme` (kapat → aç; saatler aynı kalmalı), `cleangenius`
   (mevcut → diğer kip → mevcut), en son `kip` (süpür ve sil → yalnız süpür →
   süpür ve sil; uygulamadaki kiple karşılaştır).
3. **Hareket / su / ses** — ev sahibi uyanık ve süpürgenin yanındayken:
   `bul` (yalnız ses) → `kurut` → `kurutmayi_durdur` → `toz_bosalt`
   (gürültülü) → `paspas_yika` (su) → `oda_temizle` küçük bir odayla
   (doğru oda mı?) → çalışırken `duraklat` → `devam` → `sarja_gonder` → en
   son `supur` + `durdur`.

### Özellik dökümü (salt okuma)

L20 Ultra'nın bütün ayar ve özelliklerinin tablosu
`suruculer/dreame_ozellik.py`'de: her özelliğin kimliği (siid.piid), okunur
/ yazılır oluşu, değer listesi, kaynağı, "bu modelde var mı" kanıtı ve risk
sınıfı ((a) okuma, (b) geri alınabilir ayar, (c) hareket / su / ses). Tabloyu
okumak için (buluta gitmez):

```
python -m ev.arac.dreame_dokum --tablo
```

Tablo kaynaklardan çıkarıldı; hangi özelliğin bu süpürgede gerçekten
olduğunu ve şu anki değerini cihazın kendisi söyler:

```
python -m ev.arac.dreame_dokum
```

Kayıtlı oturumla ~190 özelliği **yalnız okur** (`get_properties`, en çok
15'erli 17 istek), `~/.local/state/haaland/dreame_dokum.json` yazar. Hiçbir ayarı
değiştirmez, hiçbir eylem çağırmaz, süpürgeyi oynatmaz, ses çıkarmaz;
harita verisi, kamera ve fabrika servislerine dokunmaz. Dosyada belirteç,
kullanıcı / cihaz numarası yoktur; seri numarası, harita dosya yolu, saat
dilimi, zamanlamalar ve kısayol adları için yalnız "var mı + tür +
uzunluk" yazılır. Şifre sormaz: oturum düşmüşse önce `dreame_giris`.

Protokol Dreame'in belgelemediği, uygulamasından çıkarılmış bir protokol:
istek biçimi dört açık kaynak istemciden alındı (Tasshack/dreame-vacuum
v2.0.0b25 ve v2.0.5, Brandawg93/dreame-vacuum-client, genericJE/dreame-mocker)
— kaynaklar, ayrıştıkları yerler ve gömülü uygulama sabitleri
`suruculer/dreamehome.py` başlığında. Her istek tek bir kaynakla bire bir
tutuldu: şifreyle giriş, yenileme, cihaz listesi ve komut Brandawg93
istemcisiyle (aynı taşıma: stdlib `urllib`), kod isteği ve kodla giriş
dreame-mocker'la; bilerek bırakılan üç fark başlıkta yazılı. Giriş hakkı
sınırlı olduğundan giriş reddedilirse biçim **denemeyle aranmaz**. Tasshack'in elle yazdığı TLS istemcisi
ve özel kök sertifikası **alınmadı**: öbür üç istemci standart TLS ile
çalışıyor (biri 2026-12-14'te gerçek cihazla doğrulanmış), sunucu
sertifikası genel bir kökten, özel kök yalnız MQTT'de kullanılıyor. Dreame
uygulama sürümü ya da TLS parmak izi denetimi getirirse bu yol bozulur; ilk
bakılacak yer `dreamehome.py`'deki `AJAN` / `META`.

L20 Ultra / L20 Ultra Complete satırlarının kimlikleri **yalnız Tasshack
kaynaklı** (Xiaomi'de resmi tanımı yok).

⚠️ Gerçek süpürgeyle (L20 Ultra, `dreame.vacuum.r2394a`, `sg` sunucusu)
giriş, cihaz listesi, durum okuma ve özellik dökümü denendi
("şarjı doldu", pil 100; 194 özellik soruldu, 114'ü cihazda var, yazılım
4.3.9_1639). **Hiçbir komut / ayar yazması gerçek süpürgeyle denenmedi.**
Deneme sırası yukarıda ("Ayarlar, istasyon, oda temizliği").

### Yerel yol ve Xiaomi Home

**Yerel yol yalnız Xiaomi Home'a kayıtlı süpürgede çalışır.** Dreamehome
uygulamasına kayıtlı süpürge Xiaomi hesabının cihaz listesinde çıkmaz. O
durumda:

- Dreamehome'a bağlı süpürgenin yerel kapısı kapalıdır (Tasshack
  belgeleri: "once a device is linked to the Dreamehome cloud … its
  firmware disables the local API entirely"); token'ı Xiaomi'den alınamaz.
- **Her şeyi tam model adı belirler.** L20 Ultra / L20 Ultra Complete /
  L10s Pro Ultra (Heat) / L20s Pro model adları Xiaomi'nin cihaz
  listesinde yok (doğrulandı: miot-spec.org listesi tarandı). Çıkarım
  (güçlü ama doğrudan kaynağı yok): bu ürünler Xiaomi Home'a eklenemez,
  yerel yol onlarla çalışmaz; kalan tek yol Dreamehome bulutu (yukarıda).
- Model Xiaomi'nin listesindeyse (L10s Ultra `r2228o`, L10s Pro `r2216o`,
  L10 Ultra `r2257o`, L10 Prime, L10s Prime, L10 Pro/Plus …) Xiaomi Home'a
  taşımak **denenebilir**, ama bedeli var ve sonucu belli değil: Tasshack
  geliştiricisine göre yerel kapı ancak süpürge **fabrika ayarına
  döndürülüp** Xiaomi Home'a kurulursa açılır ve "bütün ayarlar, haritalar
  ve temizlik istatistikleri" silinir (Tasshack Discussion #323, 2023).
  Bunun bu modelde ve bugünkü yazılımda hâlâ işlediği **bilinmiyor**
  (Tasshack belgeleri: "local access is not available on every device").
  Tutarsa `xiaomi_token` süpürgeyi listeler, Enter'la seçilir, `supurge`
  kaydı basılır.

Tam model adını (`dreame.vacuum.r…`) öğrenmek için: Dreamehome
uygulamasındaki cihaz bilgisi ekranı; bazen modemin cihaz listesindeki
addan ya da seri numarasının ilk 5 hanesinden de çıkar (Tasshack SSS).

Ara yol (yazılmadı): süpürge Xiaomi Home'a kurulur ama yerel kapı açılmazsa,
aynı komutlar Xiaomi bulutu üzerinden yollanabilir
(`<bölge>.api.io.mi.com/app/v2/home/rpc/<did>`; `xiaomi_token`'daki giriş ve
imzalama aynen kullanılır). İnternet ister.

Model tablosu (`dreame.py` `MODELLER`) bilerek kısa. Yeni model = resmi
tanımına bakıp bir satır (resmi tanımı olmayan, yalnız Dreamehome'da
çalışan model için `_TASSHACK_KAYNAKLI`); **tahminle eklenmez**:
Xiaomi'deki 107 `dreame.vacuum.*` tanımının 7'sinde kimlikler farklı,
1C/2C (`*1808`) ailesinde "şarja gönder" ile "başlat" yer değiştiriyor.
Kaynaklar ve doğrulananlar/varsayımlar sürücü dosyasının başlığında.

⚠️ Yerel yol (miIO, bu bölüm) gerçek süpürgeyle denenmedi; bulut yolunda
gerçek süpürgeyle yalnız giriş, cihaz listesi, durum okuma ve özellik
dökümü denendi (yukarıdaki ⚠️ notu, "Özellik dökümü"nün sonunda). Testler sahte
cihaz / sahte bulutla.

## Kamera

Xiaomi Smart Camera C500 Pro (`chuangmi.camera.061a03`). Üç parça:

| Parça | Dosya | Ne yapar | Neye ihtiyacı var |
|---|---|---|---|
| Görüntü geçidi | `kamera.py` | Tek kare, canlı yayın (ses dahil), anons. Arkada go2rtc. | go2rtc + ffmpeg, kayıtlı Xiaomi oturumu, **internet** (kamera her bağlantıda anahtarını Xiaomi'den alır) |
| Ayar sürücüsü | `suruculer/xiaomi_kamera.py` + `xiaomi_bulut.py` | Aç/kapat (uyut), gece görüşü, gösterge ışığı, hareket algılama | Kayıtlı Xiaomi oturumu, **internet** (bu model yerel MIoT komutlarına cevap vermiyor) |
| Yollar | `sunucu.py` → `/kamera/...` | Yetki denetimi + aktarım | — |

"Kamera ağda mı" sorusu internetsiz cevaplanır (yerel miIO selamı).

⚠️ **Gerçek kamerada denenen:** tek kare (go2rtc'nin kendi kapısıyla),
buluttan ayar **okuma**, yerel selam. **Denenmeyen:** bu geçitle gerçek
kamera, canlı yayın, ses, anons, ayar **yazma**, gerçek iPhone / Safari.
Geri kalan her şey gerçek go2rtc'ye verilen yapay bir kaynakla (ffmpeg
deneme deseni, HEVC + Opus) uçtan uca denendi. Ayrıntı: aşağıda "Ne
denendi".

### Kayıt (`cihazlar.json`)

Örnek `cihazlar.ornek.json`'da (`kamera_salon`):

    "kamera_salon": {
      "ad": "Salon kamerası", "takma_adlar": ["kamera"],
      "oda": "salon", "tur": "kamera",
      "surucu": "xiaomi_kamera", "ozel": true,
      "adres": "<kameranın IP'si>", "model": "chuangmi.camera.061a03",
      "did": "<Xiaomi cihaz numarası>", "bolge": "sg",
      "token_adi": "miio_token_kamera_salon",
      "kroki": "<krokideki işaretin kimliği>"
    }

| Alan | Ne | Zorunlu mu |
|---|---|---|
| `tur: "kamera"` | `/kamera` yollarını bu kayıt için kurar (kayıttaki **ilk** kamera; aynı anda tek kamera) | evet |
| `surucu: "xiaomi_kamera"` | Ayar sürücüsü | evet |
| `ozel: true` | Kamerayı misafirden gizler (bkz. "Erişim"). Yoksa servis açılışta **uyarır**: misafir (ve ev halkı) kamera kartını görür, ayarlarını okur ve sürücünün her eylemini çağırabilir (uyutma / uyandırma, gece görüşü, gösterge ışığı, hareket algılama) | evet (fiilen) |
| `adres` | Kameranın ev ağındaki IPv4'ü (görüntü + "ağda mı" selamı) | evet |
| `model` | `chuangmi.camera.061a03` (tablodaki tek model) | evet |
| `did` | Xiaomi cihaz numarası — `python -m ev.arac.xiaomi_token` listesinde | ayar ve görüntü için |
| `bolge` | Xiaomi sunucu bölgesi (`sg`, `de`, `cn`…) — aynı listede | ayar ve görüntü için |
| `oda` | Oda kimliği (kart ve kroki bu odada) | evet |
| `kroki` | Krokideki işaretin kimliği (`<oda>-cihazlar.json`'daki `id`). İşareti kayda yalnız bu alan bağlar: yazılmazsa, kimlikler aynı olsa da işaret bağsız kalır ("henüz bağlı değil"). Misafirden gizlemede ise kayıt kimliğiyle aynı kimlikli işaret de çıkar; çizim kuralları "Erişim" bölümünde | isteğe bağlı |
| `token_adi` | `gizli.json`'daki yerel miIO token'ının adı. **Şu an kullanılmıyor** (bu model yerel MIoT'a cevap vermiyor, ayarlar buluttan); eski yerel komutlar denenirse (PTZ, aşağıda) gerekecek | hayır |

- **Tek model:** kamera genel kayıtta **kalır**; kimin göreceğine sunucunun
  görünümü karar verir (`ozel`). Sürücü tektir: `/kamera` yolları ile cihaz
  kartı / rutin / sesli komut aynı sürücü nesnesini kullanır.
- `did` ve `bolge` yokken servis durmaz; ayarlar "kayıtta did ve bolge
  yok" der. `adres` / `model` yanlışsa servis **açılmaz** (her sürücüde
  olduğu gibi: `surucu.olustur` hata verir).

Ön koşullar — biri eksikse `GET /kamera` `durum: "kurulmamis"` ve Türkçe
nedeni söyler; evin geri kalanı etkilenmez:

- go2rtc: `~/.local/opt/go2rtc/go2rtc_<os>_<mimari>` ya da `EV_GO2RTC`.
- ffmpeg: PATH'te ya da `EV_FFMPEG` (tek kare ve ses çevirimi için).
- Kayıtlı Xiaomi oturumu (`gizli.json` → `xiaomi_oturum`, içinde
  `pass_token`): `python -m ev.arac.xiaomi_token` yazar.
- Anons için ses motoru: macOS `say`, Linux `espeak-ng`, ya da
  `EV_KAMERA_TTS` (metni stdin'den okuyan, `{cikti}` yerine verilen dosyaya
  ses yazan herhangi bir komut; örn. `piper ... -f {cikti}`).
- Ayar klasörü `~/.config/ev-kamera` (ya da `EV_KAMERA_DIZIN`; Unix soket
  yolu ~100 karakteri geçemez).

### Kim görebilir

Karar erişim katmanından gelir (`Istek._duzey()` → `self.g` görünümü;
bkz. "Erişim: cihaza göre koruma"). `/kamera` yolları **yalnız her şeyi
gören görünüme** (yönetici, izinli) ve kamera o görünümün kaydındaysa
açılır; kameranın kendi adres/kimlik denetimi yoktur.

| İstek | `/kamera…` yolları | Kamera kartı (`/cihazlar`, `/durum`, `/eylem`, rutin, `/komut`) |
|---|---|---|
| `yonetici` (bu bilgisayar) | açık | görür, kullanır |
| `izinli` (izin listesindeki cihaz) | açık | görür, kullanır |
| `misafir`, `ev_halki` | **olmayan bir yolla aynı** 404 (aynı gövde `{"hata": "boyle bir yol yok"}`, aynı başlıklar) | kamera `ozel` ise yok ("bilinmeyen cihaz"); değilse görür, ayarlarını okur ve sürücünün her eylemini çağırabilir |
| bu bilgisayardan ama vekil başlığıyla (başlık ekleyen ters vekil) | misafir → 404 | yok |
| kilit kipinde misafir | 403 kilit yanıtı (her yol gibi) | 403 |
| **kesin evde değilken**, bu bilgisayar | 503 `{"hata": "Ev ağında değilim; cihazlara ulaşamam"}` — go2rtc **başlatılmaz**, çalışıyorsa durdurulur | 503 |
| kesin evde değilken, başka cihaz | 403 (ev kapısı; kimse tanınmaz) | 403 |

Sıra: ev kapısı → Host/Origin → düzey + kilit → görünüm (göremeyene 404)
→ ev ağı (görene 503) → kamera. Göremeyene hiçbir durumda "var ama
ulaşılamıyor" denmez.

- Başka bir sitenin sayfasına gömülü `<img>`/`<video>` için **kısmi**
  engel: tarayıcının `Sec-Fetch-Site` / `Referer` başlığı başka bir siteyi
  gösteriyorsa cevap yine "yol yok". Başlık **hiç yoksa** istek geçer
  (geçmek zorunda: Apple'ın yerleşik HLS oynatıcısı ikisini de yollamıyor —
  denendi). Yani eski bir tarayıcı ya da `referrerpolicy="no-referrer"`
  kullanan düz HTTP sayfa bu engeli aşar. Aşınca görüntüyü **okuyamaz**
  (tarayıcının kaynak kuralı), yalnız go2rtc'yi başlatıp kameraya bağlantı
  açtırabilir. Asıl koruma erişim düzeyidir.
- **Kamera aynı zamanda sıradan bir cihazdır** (yönetici / izinli için; kamera `ozel` değilse misafir ve ev halkı için de):
  `/cihazlar`'da kartı, `/durum/<kimlik>`, `/eylem/<kimlik>/kapat`, rutin
  adımı ve "kamerayı kapat" sesli komutu çalışır; sağlık takibindedir.
  Kamera **hangi yoldan** kapatılırsa kapatılsın açık yayın da kapanır
  (sürücü her başarılı yazıdan sonra görüntü geçidine haber verir). Panel
  kamerayı sıradan kart yerine `/kamera` ile çizecekse `tur == "kamera"`
  kayıtları kart listesinde atlayabilir.
- Sunucuya bağlanış: `sunucu.kur()` imzası değişmedi; kamera
  `Istek.kamera` sınıf özelliğidir, `calistir()` onu sürücüler kurulduktan
  sonra `kamera.acilista_kur(cihazlar, gizli, suruculer)` ile kurar (kamera
  yoksa `None`). Kayıt değiştirilmez.

### API

Hata cevapları hep `{"hata": "<Türkçe cümle>", "durum": "<anahtar>"}`.
Cümle kullanıcıya gösterilebilir; içinde adres/kimlik/anahtar olmaz.

| Yol | Ne | Başarı | Hatalar (`durum`) |
|---|---|---|---|
| `GET /kamera` | Özet (aşağıda). go2rtc'yi **başlatmaz**. | 200 JSON | — |
| `GET /kamera/kare.jpg` | Tek kare | 200 `image/jpeg` | 409 `kapali`; 502/504 `uykuda`, `giris_dusmus`, `internet_yok`, `bilinmiyor`; 503 `kurulmamis` |
| `GET /kamera/canli.m3u8` | Yeni izleyici: HLS ana listesi | 200 `application/vnd.apple.mpegurl` | yukarıdakiler + 429 `mesgul` (aynı anda en çok 3 izleyici) |
| `GET /kamera/hls/playlist.m3u8?id=…` | Parça listesi (ana listedeki göreli adres) | 200 | 404 `bitti` (yayın kapandı → `canli.m3u8`'i yeniden iste) |
| `GET /kamera/hls/init.mp4?id=…`, `…/segment.m4s?id=…&n=…` | fMP4 parçaları | 200 `video/mp4`, `video/iso.segment` | 404 `bitti` |
| `POST /kamera/eylem/<ad>` `{"deger": …}` | Ayar eylemi | 200 `{"tamam": true}` | 400 `gecersiz`; 501 `desteklenmiyor`; 502 `giris_dusmus`, `internet_yok`, `kontrol` |
| `POST /kamera/anons` `{"metin": "…"}` | Yazıyı kameranın hoparlöründen söyletir (1–200 karakter) | 200 `{"tamam": true}` | 400 `gecersiz`; 409 `kapali`; 429 `mesgul` (önceki bitmedi, ~3 sn); 502 `ses` + görüntü hataları; 503 `kurulmamis` |
| `POST /kamera/yayin/kapat` | go2rtc'yi hemen kapatır (herkes için) | 200 `{"tamam": true}` | — |

Her `/kamera` yolu ayrıca şunları verebilir (kameradan önceki kapılar;
bu yanıtlarda `durum` alanı **yoktur**): 404 `{"hata": "boyle bir yol
yok"}` (izin yok / kamera yok), 503 `{"hata": "Ev ağında değilim;
cihazlara ulaşamam"}` (bilgisayar kesin başka ağda), 403 (kilit kipi, ev
kapısı, yabancı Host/Origin).

Sorgudan yalnız `id` ve `n` okunur; başka her parametre yok sayılır.
İlk kare/yayın soğuk başlangıçta birkaç saniye sürer (go2rtc açılır,
Xiaomi'den anahtar alır, kameraya bağlanır; gerçek denemede ~5 sn). Geçit
ilk kare ve ilk yayın listesi için 25 sn'ye kadar bekler; ilk görüntü
parçası gecikirse (kamera anahtar kareyi seyrek yolluyorsa) izleyiciyi
düşürmez, birkaç kez yeniden dener.

⚠️ **Panel arka planda kare yenilemesin.** go2rtc 45 sn boşta kalınca
kapanır; her yeniden açılış Xiaomi'ye bir giriş demektir. 45 sn'den seyrek
aralıkla (örn. dakikada bir) kare isteyen bir panel her seferinde yeniden
giriş yaptırır (yavaş + Xiaomi'nin hız sınırına takılabilir). Kare ve yayın
yalnız kullanıcı kamera bölümünü **açıkken** istenmeli; kapalıyken yalnız
`GET /kamera` (go2rtc'yi başlatmaz).

`GET /kamera` özeti:

    {"kamera": {"ad": "Salon kamerası", "oda": "salon", "tur": "kamera"},
     "durum": "hazir", "neden": null, "izlenebilir": true,
     "ayarlar": {"acik": true, "gece_gorusu": "otomatik",
                 "gosterge": true, "hareket_algilama": false},
     "kontrol": {"var": true, "tur": "tamam", "neden": null},
     "yayin": {"kurulu": true, "neden": null, "calisiyor": false,
               "izleyici": 0, "izleyici_siniri": 3, "ses": true,
               "bosta_kapanma_sn": 45},
     "anons": {"var": true, "neden": null, "en_cok": 200},
     "eylemler": [{"ad": "ac", "deger": false, "not": "…"}, …],
     "panel": {"yoklama_sn": 30, "eylemler": {"gece_gorusu": {…}, …}},
     "yollar": {…}}

`eylemler` ve `panel.eylemler` diğer cihazlardaki `/cihazlar` biçimiyle
aynıdır (etiket, `tip: "secenek"`, `oneriler`, `durum_alani`); `don`
eyleminde `"desteklenmiyor": true` vardır. Özet Xiaomi bulutuna en çok 30
saniyede bir sorar (`panel.yoklama_sn`); panel daha sık yoklamamalı. Bir
eylemden sonraki ilk özet tazedir. Kamera **kapalı** görünüyorsa bu süre 5
saniyedir: Xiaomi Home'dan ya da elle açılan kamera yarım dakika "kapalı"
görünüp görüntüyü engellemesin diye.

### Panel hangi durumda ne göstermeli

`durum` tek başına yeter; `neden` kullanıcıya gösterilecek cümledir.
`izlenebilir: false` ise kare/yayın istemeye gerek yok.

| `durum` | Anlamı | Panel |
|---|---|---|
| `hazir` | Kamera açık, her şey yerinde | Kare / canlı yayın, ayarlar, anons |
| `kapali` | Kamera uykuda (mercek kapalı). **Bozuk değil.** | "Kamera kapalı" + **Aç** düğmesi (`eylem/ac`); görüntü isteme |
| `internet_yok` | Xiaomi sunucusuna ulaşılamıyor, kamera evde | "İnternet yok — kamera internetsiz görüntü vermiyor"; ayarlar da çalışmaz |
| `giris_dusmus` | Kayıtlı Xiaomi oturumu yok/düşmüş | `neden`'i göster (aracı yeniden çalıştır). Ayarlar çalışmaz; görüntü ayrı anahtarla çalışabilir → denenebilir |
| `ulasilamiyor` | Kamera ağda değil (fişi çekik / Wi-Fi yok / IP değişmiş) | `neden`'i göster; görüntü isteme |
| `kurulmamis` | go2rtc / ffmpeg / oturum / kayıt eksik | `neden`'i göster. `kontrol.var` true ise ayarlar yine çalışır |
| `bilinmiyor` | Ayar okunamadı ama kamera ağda | `neden`'i küçük göster; görüntü denenebilir |
| (cevap 404 "boyle bir yol yok") | **İzin yok** ya da kamera kayıtlı değil | Kamera bölümünü **hiç çizme** (hata da gösterme) |
| (cevap 503, `durum` alanı yok) | Bilgisayar kesin ev ağında değil | Evin geri kalanıyla aynı "ev ağında değilim" hâli; görüntü isteme |

Kare/yayın isterken gelen hatalar: `uykuda` ("kamera görüntü vermedi —
kapalı ya da ağda değil"), `kapali`, `giris_dusmus`, `internet_yok`,
`mesgul` (3 izleyici dolu), `bitti` (yayın kapandı; yeniden başlat),
`bilinmiyor`. Hepsinde `hata` cümlesi gösterilebilir.

### Canlı yayın: neden HLS, hangi tarayıcıda nasıl

Kamera HEVC (H.265) görüntü + Opus ses veriyor. Seçilen yol: **HLS
(fMP4), görüntü olduğu gibi (çevrim yok), ses AAC'ye çevrilerek** (go2rtc
içinde ikinci kaynak `ffmpeg:kamera#audio=aac`; görüntüye dokunmadığı için
işlemci yükü küçük).

Neden bu:

- iPhone Safari'nin kendiliğinden oynattığı tek canlı biçim HLS; HEVC + AAC
  fMP4 Apple'ın kendi birleşimi. Opus ses HLS'te iPhone'da çalmaz → AAC.
- Her parça kısa, sonlu bir GET: her biri ayrı ayrı yetki denetiminden
  geçer, uzun ömürlü bağlantı / WebSocket tüneli yok, sunucu stdlib ile
  kalır.
- WebRTC: en düşük gecikme, ama go2rtc'nin UDP kapısını ev ağına açmak
  gerekir (yalıtımı bozar) ve HEVC WebRTC tarayıcılarda yaygın değil.
  MSE-over-WebSocket: iPhone'da (iOS 17.1 öncesi) yok, stdlib'de WebSocket
  yok. H.264'e çevirmek: her tarayıcıda oynar ama sürekli video çevrimi
  ister (küçük bir sunucuda ağır) — gerekirse sonra.

go2rtc'nin HLS'i "durumlu"dur (parça numarasına bakmaz, biriken veriyi
verir). Geçit çekilen parçaları izleyici başına numarasıyla saklar ve
listeyi kendisi yazar: aynı istek hep aynı baytları verir.

| Tarayıcı | Yol | Durum |
|---|---|---|
| iPhone / iPad Safari | Yerleşik HLS: `<video src="/kamera/canli.m3u8" playsinline muted autoplay>` | ⚠️ **Gerçek iPhone'da denenmedi.** Aynı oynatma motoru (Apple'ın AVPlayer'ı, macOS 26) yapay kaynakla ✅: görüntü **çözüldü** (çıkıştan 20+ farklı kare alındı, 640×360) + ses izi, 23 sn, 0 duraklama; anahtar kare aralığı 4 sn iken ve yayının ortasında katılırken de. Safari'nin kendisi (otomatik oynatma kuralları, `playsinline`) denenmedi. Bilinen risk: parçalardaki kodek etiketi `hev1`, listede `hvc1` yazıyor — macOS 26 oynattı; iPhone'da **ses var, görüntü siyah** olursa ilk bakılacak yer burası |
| macOS Safari | MSE (aşağıdaki oynatıcı) ya da yerleşik HLS | ⚠️ Safari'de denenmedi (motoru yukarıdaki AVPlayer) |
| Chrome / Edge (masaüstü, HEVC donanım desteğiyle) | **MSE** (aşağıdaki oynatıcı) | ✅ Chrome 159'da yapay kaynakla (B-karesiz, kameralar gibi) 44 sn kesintisiz, 15 kare/sn, **0 düşen kare**, eski tampon atıldı. ⚠️ B-kareli kaynakta go2rtc kare zamanlarını bozuyor (ffprobe'da görüldü) ve Chrome karelerin ~%75'ini düşürüyor; kameralar B-kare yollamaz ama gerçek yayında bir kez `ffprobe … pict_type` ile bakılmalı |
| Chrome'un yerleşik HLS'i | — | ❌ `DEMUXER_ERROR_COULD_NOT_PARSE`. **Nedeni bulunamadı** (aynı listeyi Apple'ın oynatıcısı ve ffprobe sorunsuz okuyor); o yüzden Chrome'da MSE |
| Firefox / HEVC'siz tarayıcı | Canlı yok → kamera bölümü açıkken `kare.jpg`'yi 1–2 sn'de bir yenile | Sessiz yedek |

Örnek oynatıcı (MSE dalı Chrome'da denendi; yerleşik HLS dalı tarayıcıda
**denenmedi**; panel bunu kullanabilir):

    const KAMERA_TURU = 'video/mp4; codecs="hvc1.1.6.L153.B0,mp4a.40.2"';

    async function kameraOynat(video, hataGoster) {
      const mse = window.MediaSource && MediaSource.isTypeSupported(KAMERA_TURU);
      if (!mse) {                      // iPhone Safari: yerlesik HLS
        // HEVC cozemeyen Chrome da "HLS oynarim" der ama oynatamaz: ikisini de sor
        if (!video.canPlayType("application/vnd.apple.mpegurl") ||
            !video.canPlayType('video/mp4; codecs="hvc1.1.6.L153.B0"')) return null;
        // yerlesik oynatici sunucunun hata govdesini sayfaya vermez
        video.addEventListener("error", () => hataGoster(
          {hata: "Canlı yayın oynatılamadı", durum: "oynatilamadi"}), {once: true});
        video.src = "/kamera/canli.m3u8";
        video.play().catch(() => {});
        return () => { video.removeAttribute("src"); video.load(); };
      }
      const ana = await fetch("/kamera/canli.m3u8");
      if (!ana.ok) { hataGoster(await ana.json()); return null; }
      const metin = await ana.text();
      const liste = "/kamera/" + metin.trim().split("\n").pop();
      const kaynak = new MediaSource();
      video.src = URL.createObjectURL(kaynak);
      await new Promise(r => kaynak.addEventListener("sourceopen", r, {once: true}));
      const tampon = kaynak.addSourceBuffer(
        'video/mp4; codecs="' + metin.match(/CODECS="([^"]+)"/)[1] + '"');
      const ekle = veri => new Promise((tamam, olmadi) => {
        tampon.addEventListener("updateend", tamam, {once: true});
        tampon.addEventListener("error", olmadi, {once: true});
        tampon.appendBuffer(veri);
      });
      let suruyor = true, initVar = false;
      const gorulen = new Set();
      (async () => {
        while (suruyor) {
          const y = await fetch(liste);
          if (!y.ok) { hataGoster(await y.json()); break; }
          for (const satir of (await y.text()).split("\n")) {
            const ad = satir.startsWith("#EXT-X-MAP") ? satir.split('"')[1]
                     : satir.startsWith("segment.m4s") ? satir : null;
            if (!ad || gorulen.has(ad) || (ad.startsWith("init") && initVar)) continue;
            const p = await fetch("/kamera/hls/" + ad);
            if (!p.ok) continue;
            await ekle(await p.arrayBuffer());
            if (ad.startsWith("init")) initVar = true; else gorulen.add(ad);
          }
          const b = tampon.buffered;
          if (b.length) {
            const son = b.end(b.length - 1);
            if (son - video.currentTime > 3) video.currentTime = son - 0.5;  // canliya yetis
            if (video.currentTime - b.start(0) > 30)                         // eskiyi at
              await new Promise(r => { tampon.addEventListener("updateend", r, {once: true});
                                       tampon.remove(b.start(0), video.currentTime - 10); });
          }
          await new Promise(r => setTimeout(r, 250));
        }
      })().catch(e => hataGoster({hata: String(e)}));
      video.play().catch(() => {});
      return () => { suruyor = false; video.removeAttribute("src"); video.load(); };
    }

- `kameraOynat` yayını durduran bir işlev döndürür (`null` = bu tarayıcıda
  canlı yok → kare moduna geç). Sayfa gizlenince / bölüm kapanınca onu
  çağır: istek kesilince go2rtc 45 sn sonra kendiliğinden kapanır.
- Yerleşik HLS dalında sunucunun hata cümlesi (kapalı, meşgul…) sayfaya
  ulaşmaz; oynatmadan önce `GET /kamera`'ya bak (`izlenebilir`), hata
  olursa yine ona bakıp `neden`'i göster.
- Tarayıcılar sesli videoyu kendiliğinden başlatmaz: `muted` başlat, sesi
  kullanıcının dokunduğu bir düğmeyle aç (`video.muted = false`).
- Panelin CSP'si aynı kaynaktan resim ve videoya izin verir
  (`img-src 'self' data:; media-src 'self' blob:`).
- Gecikme: yapay kaynakta ~0,5–1 sn; gerçek kamerada ölçülmedi.
- Oynatıcının denenmeyen dalları: yerleşik HLS dalı (tarayıcıda) ve
  "canlıya yetiş" atlaması (denemelerde tampon hiç 3 sn'yi aşmadı).

### Gizlilik davranışı

- go2rtc **istek gelince** başlar; 45 sn kimse kare/parça istemezse
  kapatılır. Kimse izlemiyorken kameraya bağlantı yoktur. `eylem/kapat`
  (uyut) ve `yayin/kapat` go2rtc'yi hemen kapatır. `GET /kamera` başlatmaz.
- go2rtc **ağ kapısı açmaz**: arayüzü yalnız `~/.config/ev-kamera/go2rtc.sock`
  Unix soketinde (klasör kipi 700). Ev ağındaki cihazlar ve bu makinedeki
  tarayıcılar ona ulaşamaz. (127.0.0.1 kapısı bilerek kullanılmadı: bu
  makinede açık herhangi bir web sayfası yerel kapıya istek atabilir ve
  go2rtc'nin API'si kaynak eklemeye, yayını başka yere göndermeye yarar.)
- go2rtc'de yalnız gereken modüller (`api, hls, mjpeg, ffmpeg, exec,
  xiaomi`) ve yalnız 5 yol kayıtlıdır; ayar, kapatma, yeniden başlatma, web
  arayüzü, WebSocket, RTSP, WebRTC, `/api/xiaomi` go2rtc'de **yoktur**.
  `exec` yalnız ffmpeg dosyasını çalıştırabilir.
- Geçit go2rtc'ye yalnız sabit istekler yollar; yayın adı kodda yazılı.
  go2rtc'nin metin cevapları (kaynak adresleri, anahtarlar içerir) hiçbir
  zaman aktarılmaz.
- Xiaomi oturumu (`pass_token`) yalnız go2rtc çalışırken
  `~/.config/ev-kamera/go2rtc.yaml`'da durur (kip 600; go2rtc kapanınca
  silinir, her başlatmada `gizli.json`'dan yeniden yazılır). Günlüğe, hata
  metnine, tarayıcıya gitmez. go2rtc'ye ev servisinin ortam değişkenleri
  aktarılmaz.
- Ev servisi çökerse (SIGKILL) go2rtc açık kalabilir; izleyen olmadığı için
  kameraya bağlanmaz ve bir sonraki başlatmada (komut satırı doğrulanarak)
  kapatılır.

### Ayarlar (sürücü)

Xiaomi bulutu üzerinden (`<bölge>.api.io.mi.com/app/miotspec/prop/get|set`,
kayıtlı oturumla, imzalı + RC4). Kimlikler resmi tanımdan
(`urn:miot-spec-v2:device:camera:0000A01C:chuangmi-061a03:1`):

| Eylem | Kimlik | Değer | Okuma | Yazma |
|---|---|---|---|---|
| `ac` / `kapat` (uyut) | 2.1 `on` | bool | [D] | [V] |
| `gece_gorusu` | 2.3 `night-shot` | `otomatik`=2, `acik`=0, `kapali`=1 | [D] | [V] |
| `gosterge` | 3.1 `indicator-light.on` | `ac` / `kapat` | [D] | [V] |
| `hareket_algilama` | 5.1 `motion-detection` | `ac` / `kapat` | [D] | [V] |
| `don` | — | `sol/sag/yukari/asagi` | — | **henüz desteklenmiyor** (501) |

[D] = gerçek kamerada doğrulandı (buluttan okundu, kod 0).
[V] = yalnız resmi tanımdan; gerçek kamerada **denenmedi**.

- Yerel yol neden yok: [D] kamera token'la `miIO.info`'ya cevap veriyor ama
  `get_properties`'e hiç cevap vermiyor.
- `saglik()` = yerel miIO selamı [D]: token, internet, oturum istemez;
  kamera uykudayken de cevap verir.
- Oturum düşerse: "Xiaomi girişi düşmüş — aracı yeniden çalıştır". Sürücü
  giriş yenilemez, **aynı oturumla buluta bir daha gitmez**; araç yeni
  oturum yazınca (servisi yeniden başlatmadan) kendiliğinden düzelir.
  [V] "düşmüş" tanısı: HTTP 401, kod 2/3, "auth err" (kaynak:
  hass-xiaomi-miot).
- Tanımda olup yazılmayanlar: görüntü çevirme (2.2), kayıt modu (2.7),
  insan takibi (2.11), hoparlör sesi (6.1), devriye (11.x).

### Yön değiştirme (PTZ) — neden henüz yok

Resmi tanımda (bu model ve kardeşleri 061a01, 060a02, 066a01) **motor
servisi/eylemi yok**; Xiaomi Home yönü görüntü kanalının (P2P/cs2) içinden
değiştiriyor. Seçenekler:

1. **go2rtc'nin eklemesini beklemek** (önerilen): cs2 komutu
   `0x112 {"operation": N}` go2rtc'de tanımlı ama kullanılmıyor; PR #2531
   açık, v1.11.0'da (en son sürüm) yok. Birleşirse geçide bir yol eklemek
   ~1 saatlik iş. Yamalı ikili kullanmak / kendi cs2 istemcimizi yazmak:
   yapılmadı (bakımı yüklü, kırılgan).
2. **Eski miIO komutu** `set_motor {"operation": 1..4}` (1 sol, 2 sağ,
   3 yukarı, 4 aşağı) — python-miio'da başka chuangmi modelleri
   (ipc009/013/019/038a2) için var; bu modelde **bilinmiyor**. Tahminle
   yollanmadı. Önce zararsız okuma denenir: yerel `get_prop ["power"]`
   cevap veriyorsa eski komut seti yaşıyor demektir.
3. **Kayıtlı konumlar**: tanımda `cruise-position` (11.7) ve
   `active-fav-area` (10.2) var; yazmak kamerayı kayıtlı bir konuma
   götürebilir. Biçimi bilinmiyor; önce buluttan okunup bakılmalı.

### Ses verme

- **(b) Anons — yazıldı:** `POST /kamera/anons {"metin": …}` → yerel ses
  motoru yazıyı ses dosyasına çevirir (`say -o` dosyaya yazar, bu makinenin
  hoparlöründen çalmaz) → go2rtc dosyayı kameranın hoparlörüne yollar
  (Opus 48 kHz stereo, sona 1 sn sessizlik). Metin komut satırına değil
  stdin'e verilir. Yapay hoparlörde sesin tamamı ulaştı; ⚠️ gerçek kamerada
  denenmedi. (go2rtc bu modelde hoparlör kanalını — `audio, sendonly,
  OPUS/48000/2` — bildiriyor: go2rtc #1982'deki kullanıcı raporu. Sesin
  gerçekten çıktığı doğrulanmadı.)
- **(a) Bas-konuş, sunucu bilgisayarının tarayıcısından — yazılmadı:** tarayıcılar
  mikrofonu yalnız güvenli bağlamda verir; `http://localhost:8757` güvenli
  sayılır, yani yalnız o bilgisayarda çalışır. Gereken: tarayıcıdan gelen sesi
  go2rtc'ye taşıyan bir yol (go2rtc'nin WebRTC / WebSocket kapısı kapalı
  olduğu için: kısa kayıt → `POST` → anonsla aynı yol; "telsiz" gibi,
  canlı değil). ~yarım günlük iş.
- **(c) Telefonun mikrofonu — yazılmadı, bugünkü erişim katmanıyla
  yapılamaz:** tarayıcı mikrofonu yalnız HTTPS'te verir; HTTPS de bir
  vekil demektir (Tailscale `serve` ya da ev içi sertifikalı ters vekil).
  Erişim katmanı vekil başlıklı her isteği **misafir** sayar → kamera 404.
  Bunun için önce erişim katmanında "vekil arkasındaki izinli cihazı
  tanıma" (örn. Tailscale kimlik başlığına güvenme) kararı gerekir; ya da
  ev sunucusunun kendisi TLS konuşur (stdlib `ssl` + ev içi sertifika;
  telefona kök sertifika kurulur) — o zaman vekil yoktur, MAC tanıma
  bugünkü gibi çalışır.

### Sınırlar

- İnternet yoksa görüntü de ayar da yok (kamera Xiaomi bulutuna bağımlı).
- Aynı anda en çok 3 izleyici; parça 4 MB, kare 8 MB, anons 200 karakter.
- Canlı yayın HEVC ister: HEVC çözemeyen tarayıcıda yalnız kare.
- Kayıt / geri sarma / hareket bildirimi yok (Xiaomi Home'da).
- Kamera sağlık takibindedir ("ağda mı" = yerel selam; internet / oturum
  gerekmez). Adres onarımı için stratejisi **henüz yok**: `ev/onarim.py`
  `STRATEJILER`'e `"xiaomi_kamera": _MIIO` eklenince (süpürgedeki gibi:
  aynı miIO selam kimliği) IP'si değişen kamera kendiliğinden bulunur; o
  zamana dek IP değişirse `cihazlar.json` elle düzeltilir.
- Kamera kaydı bozuksa (`adres` / `model`) ev servisi açılmaz.
- go2rtc sürümüne bağlı: v1.11.0 ile denendi (HLS parça adresleri ve
  `api.allow_paths` / `unix_listen` ayarları).

### Ne denendi

| Ne | Nasıl |
|---|---|
| Tek kare, gerçek kamera | ✅ go2rtc'nin kendi 127.0.0.1 kapısıyla (bu geçitle değil), 1920×1080, ~5 sn |
| Ayar okuma, gerçek kamera | ✅ buluttan 2.1, 2.3, 2.7, 3.1, 5.1 |
| Yerel selam, gerçek kamera | ✅ |
| Geçit + gerçek go2rtc + yapay kaynak | ✅ kare, HLS (ffprobe: hevc + aac 48 kHz), Chrome'da MSE oynatma (B-karesiz kaynak: 0 düşen kare), anons (yapay hoparlöre tam ulaştı), boşta kapanma, go2rtc'de ağ dinleyicisi yok, yasak yollar 404 |
| Apple'ın HLS motoru (AVPlayer, macOS 26) + yapay kaynak | ✅ sessize alınmış; görüntü çözüldü (20+ farklı kare) + ses izi, 0 duraklama; anahtar kare aralığı 4 sn, soğuk başlangıç ve yayın ortasında katılma. İstekleri: `Range` yok, `Referer` yok, `Sec-Fetch-Site` yok, `canli.m3u8` bir kez |
| Erişim katmanıyla birlikte | ✅ yalnız sahtelerle (düzey tablosu, kilit, ev dışı, vekil başlığı); gerçek ARP / gerçek telefonla ⚠️ denenmedi |
| Canlı yayın / ses / anons, gerçek kamera | ⚠️ denenmedi |
| Gerçek iPhone / Safari (otomatik oynatma, `playsinline`, ses düğmesi) | ⚠️ denenmedi |
| Gecikmiş ilk parçaya dayanıklılık (yeniden deneme) | ⚠️ yalnız sahte go2rtc ile birim testte; gerçek go2rtc denemelerinde bu durum hiç oluşmadı |
| Sesin gerçekten duyulması | ⚠️ hiçbir denemede ses dinlenmedi (hep sessizde); ses izinin varlığı ve biçimi doğrulandı |
| Ayar yazma, gerçek kamera | ⚠️ denenmedi |
| Oturum düşmesi tanısı | ⚠️ yalnız açık kaynaktan |

## Kahve makinesi — yerel bağlantı

Siemens EQ.700 integral (TQ703R07) ev ağında Home Connect'in yerel
protokolünü konuşuyor: 443'te TLS-PSK, üstünde websocket (`/homeconnect`).
Bulutsuz, internetsiz. Sürücü `suruculer/kahve_yerel.py` (`"surucu":
"homeconnect_yerel"`), protokol `homeconnect_yerel/`. Eski bulut sürücüsü
(`homeconnect`, OAuth) kaldırıldı.

**Güvenlik: tek kapı, izin listesi.** Giden her mesaj tek kapıdan
(`homeconnect_yerel/oturum.py` → `_yaz`) geçer. Okumalar (faz 1) dışında
yalnız şunlar gider (`homeconnect_yerel/yazma.py`, profilden türetilir):

| Gider | Gitmez (tek bayt yazılmadan `YazmaYasak`) |
|---|---|
| Güç: açık (On) / bekleme (Standby) | Temizlik, kireç çözme, filtre programları (CleaningModes) |
| İçecek başlatma: `Program.Beverage.*` ve `Program.CoffeeWorld.*` | Çocuk kilidi ve bütün diğer ayarlar, favori düzenleme |
| O içeceğin yazılabilir seçenekleri (sertlik, ml, fincan, süt oranı, sıcaklık, aroma, boy) — profildeki min/max/adım/değer listesine göre | Komutlar (iptal, yazılım güncelleme, WiFi kapatma, olay onayı …), `/ro/selectedProgram`, `/ci`, `/ni`, `/iz` |

Dökümü alan araç (`kahve_dokum`) yazma izni almaz: kesin salt okumadır.
Başlatmadan önce, makineye bir şey göndermeden yerel ön denetim: makine
açık, "hazır", uzaktan başlatma izni var, makine elle kullanılmıyor — hepsi
**bu bağlantıda** okunmuş değerlerle. Makinenin reddi Türkçe ve sesle
söylenebilir hataya çevrilir (537/538 uzaktan kapalı, 539 elle
kullanılıyor, 540/541 hazır değil, 400/527/531… seçenek kabul edilmedi).
Başlatmaya cevap gelmezse "başlamış olabilir, makineye bak" denir ve
**kendiliğinden yeniden denenmez**.

**Kayıt** (`cihazlar.json`):

```json
"kahve": {"ad": "Kahve makinesi", "takma_adlar": [], "oda": "mutfak",
          "tur": "kahve", "surucu": "homeconnect_yerel",
          "adres": "192.168.1.x", "mac": "xx:xx:xx:xx:xx:xx"}
```

İsteğe bağlı: `profil` (zip yolu, `ev/`'e göre; varsayılan
`kahve_profil.zip`), `baslatma` (`birlikte` varsayılan | `once_yaz`).
Adres değişirse onarım MAC'ten bulur (protokol kimliği anahtarsız
okunamaz); sürücü kayıttaki adresi her çağrıda okur.

**Profil zip'i (anahtar)** bir kez: Home Connect hesabından
[homeconnect-profile-downloader](https://github.com/bruestel/homeconnect-profile-downloader)
(1.0.2, hedef "openHAB") ile indirilir. Zip'te `<haId>.json` (anahtar
`key`) ve iki XML (cihaz tarifi, UID → ad) var. Zip **sırdır**: depoya
girmez (`.gitignore`), `ev/kahve_profil.zip` adıyla konur; `kurulum/kur.sh`
kurulumunda `/opt/haaland/app/ev/kahve_profil.zip`, sahip `haaland`, kip 600
(kullanıcı verisidir: güncelleme üzerine yazmaz, öncesinde yedekler).

**Bağlantı:** makine başına tek kalıcı oturum; ilk `durum`/`saglik`/eylemde
açılır (servis açılırken dosya okunmaz). Her bağlanmadan önce ev ağı
sorulur (`evagi.py`); doğrulanmadıkça bağlanılmaz. `durum` ve `saglik`
önbellekten okur (cihaza istek gitmez); değerler makinenin bildirimleriyle
güncel kalır.

| Eylem | Değer | Not |
|---|---|---|
| `durum` | — | güç, çalışma, aşama, ilerleme, içecek, seçili program, uyarılar (su tankı boş …), sayaçlar, bakıma kalan, favoriler, bağlantı/tazelik |
| `ac` | — | Bekleme modundan açılan makine önce **durular** (çıkıştan biraz sıcak su akar; süre ölçülmedi), "hazır" olunca içecek yapılır |
| `kapat` | — | bekleme modu; içecek hazırlanırken reddeder |
| `icecek` | ad ya da JSON | `"kapuçino"` ya da `{"program": "Cappuccino", "sertlik": "güçlü", "ml": 180, "fincan": 2}`; anahtarlar `sertlik`, `ml`, `fincan`, `sut_orani`, `sicaklik`, `aroma`, `boy`. Aralık dışı değer makineye gitmeden Türkçe söylenir. Verilmeyen ayarlar profildeki içecek varsayılanıyla tamamlanır (başlatma tam takım taşır; profilde `fullOptionSet="true"`); içecek makinede seçiliyse orada şu an değiştirilemeyenler hariç |
| `favori` | 1–15 | makinedeki favorinin kayıtlı içeceği + ayarlarıyla (favori programı yerel API'de doğrudan başlamıyor) |
| `kahve_yap` | — | sesli "kahve yap / kahve pişir": **yalnız uyandırır**, içecek başlatmaz (fincanı göremeyiz); cevap olduğu gibi söylenir: "Makineyi hazırlıyorum. Fincanı koyunca panelden başlat." |

**Yalnız ev ağından:** `icecek` ve `favori` yalnız ev ağındaki başka bir
cihazdan başlar (`erisim.ev_lani_mi`). Ev ağı `EV_LANI` ortam
değişkenidir (virgülle ayrılmış IPv4 CIDR, örn. `192.168.1.0/24` ya da
`192.168.1.0/24,192.168.50.0/24`; yalnız özel adres aralıkları, Tailscale
ve loopback olamaz — geçersizse servis açılmaz, kod 2). Yoksa sunucu
**her istekte** bu makinenin ana arayüzünün (varsayılan yolun çıktığı
arayüz) /24'ünü kullanır; adres bulunamazsa hiçbir istek "evden" sayılmaz.
Ağın /24'ten genişse (ör. `10.0.0.0/16`) ya da telefonlar ayrı bir
Wi-Fi alt ağındaysa `EV_LANI`'yi yaz. Sunucu bütün trafiği taşıyan bir
VPN'e (Tailscale dışı, ör. WireGuard `10.x`) bağlıysa ana arayüz VPN'inkidir:
o /24 "ev" sayılır, evdeki telefonlar sayılmaz — bu durumda da `EV_LANI`'yi
yaz. Başlangıçta seçilen ağ yazılır (`ev agi (yalniz evden eylemler): …`,
yalnız `EV_HOST` ağa açıkken). Kapı erişim düzeyine bakmaz: ev ağındaki
misafir de (kahve makinesi `"ozel"` değilse) içecek başlatabilir.

Tailscale'den,
vekil başlığıyla ya da bu makinenin kendisinden (ses asistanının aracı, ssh
tüneli) gelen istek 403 alır: `{"hata": "Kahve yalnız evdeyken başlatılır.
Makineyi buradan hazırlayabilirsin."}` (bu makineden: "Kahve sesle
başlatılmaz …"). Karar yalnız soketten; başlık "evdeyim" diyemez. `ac`
(hazırla) her yerden olur. İkisi rutin adımı da olamaz (yazarken
reddedilir, kayıtta kalmışsa adım çalışmaz).

**Panel / uygulama sözleşmesi:** `GET /durum/kahve` yukarıdaki alanlara ek
olarak sunucuda hesaplanan tek durum adını taşır — panel ve iPhone aynı şeyi
söylesin:

- `hal`: `uyku | isiniyor | hazir | hazirlaniyor | elle | uzaktan_kapali |
  uyari | baglanti_yok`. Öncelik (ilk tutan): bağlantı yok/bayat →
  içecek sürüyor (aynı anda makinede elle kullanım varsa `elle`) → elle →
  engelleyen uyarı (su, çekirdek, tepsi, telve, kapak, arıza; yazılım
  güncellemesi ya da "20 fincan sonra kireç" engellemez) → bekleme modu →
  hazır (uzaktan başlatma kapalıysa `uzaktan_kapali`) → ısınıyor
  (açılış durulaması). Tanım: `kahve.hal_coz`.
- `hal_metni`: kutucuğun alt satırı ("Uykuda", "Sabah kahvesi · %40", "Su bitti").
- `baslatma_engeli`: `null` ya da neden şimdi başlamadığını söyleyen cümle.
  Ev ağı kuralı burada YOK (yanıt herkese aynı, önbellekli); istemci 403'ten
  öğrenir.
- `hazirlanan`: hazırlanan içeceğin ekrandaki adı (favoriyse favorinin adı).
- `favoriler[]`: `no`, `ad`, `icecek` (ekranda), `program` (menü
  anahtarı), `ayarlar` (içecek isteğinin anahtarları; olduğu gibi geri
  yollanabilir: `{"sertlik": "Strong", "ml": 160, "fincan": 1}`).

`GET /menu/kahve` (sabit, profilden; makineye gitmez): `{"icecekler": [{
"anahtar", "ad", "grup": sade|sutlu|su_sut|dunya, "aciklama", "secenekler":
{"sertlik": [{"deger", "ad"}] | null, "ml": {"en_az", "en_cok", "adim",
"varsayilan", "hazirlar": [{"ad", "ml"}]} | null, "sut_orani": {"en_az",
"en_cok", "adim", "varsayilan"} | null, "fincan2", "boy": [{"deger", "ad"}]
| null}}]}` — 13 temel içecek + 22 "dünyadan". `anahtar` içecek isteğinin
`program`ıdır. Menüsü olmayan cihaz 404.

13 temel içeceğin Türkçe adları (`homeconnect_yerel/kahve.py`): espresso,
ristretto, duble espresso, espresso macchiato, kahve, XL kahve, caffè
grande, kapuçino, latte macchiato, caffè latte (latte), süt köpüğü, sıcak
süt, sıcak su. "Dünyadan kahveler" (Americano, Cortado, Dead Eye …)
İngilizce kısa adıyla; ad birebir eşleşmeli ("Doppio" ≠ "EspressoDoppio").
"Dünyadan kahveler" ekranda Türkçe yazımıyla (`DUNYA_TR`: "Dead eye",
"Galão").

**Elle deneme** (`arac/kahve_dene.py`): `durum`, `ac`, `kapat`, `icecek`,
`favori`. Yazan her alt komut `--evet` ister, gidecek mesajı basar ve y/N
sorar; sonra makinenin bildirimlerini düz Türkçe izler (`--izle`, vars. 90
sn).

```
python -m ev.arac.kahve_dene durum --adres 192.168.1.X
python -m ev.arac.kahve_dene ac --adres 192.168.1.X --evet
python -m ev.arac.kahve_dene icecek espresso --sertlik güçlü --ml 40 --adres 192.168.1.X --evet
```

Makine içeceği tam takımla reddederse önce `--yalniz-verilen` (yalnız
yazdığın ayarlar gider), o da olmazsa makinede içeceği seçip
`--yontem once_yaz`.

Ev servisi makineye bağlıyken araç ikinci bir istemci olur; makinenin iki yerel
istemciyi aynı anda kaldırıp kaldırmadığı bilinmiyor (aşağıda).

**Döküm** (cihaza bağlanır, yalnız okur, dinler, dosya yazar):

```
python -m ev.arac.kahve_dokum \
    --profil ~/Downloads/<profil>.zip --adres 192.168.1.X --sure 30
```

Servisleri, cihaz bilgisini, bütün değerleri adlarıyla basar; `--sure`
saniye boyunca makinenin kendiliğinden yolladığı bildirimleri (makinede
düğmeye basınca değişenler) canlı gösterir; `~/.local/state/haaland/kahve_dokum.json`
yazar (`--cikti` ile başka yer). Anahtar ekrana / dosyaya yazılmaz; seri no,
MAC, cihaz kimliği için yalnız "var mı + tür + uzunluk".

Protokol notları ve kaynaklar `homeconnect_yerel/__init__.py` ve
`oturum.py` başlığında (hcpy, homeconnect_websocket; kod kopyalanmadı).
Bilinen cihaz huyları: `Origin` başlıklı websocket isteğini sessizce düşürür
(gönderilmez); bazen eksik `]`'li JSON yollar (yalnız o kusur onarılır);
~36–48 saatte sessizce takılabildiği için oturum 20 sn'de bir ping atar, 10
sn'de pong gelmezse ve 24 saatte bir planlı olarak yeniden bağlanır.

| Ne | Durum |
|---|---|
| TLS-PSK el sıkışma, okuma, bekleme modunda döküm | ✅ gerçek makinede (`kahve_dokum`) |
| Açma, içecek, favori, kapatma | ⚠️ yalnız sahte makineyle (testler); ilk gerçek deneme `kahve_dene` |
| Seçeneklerin başlatmayla birlikte, tam takım gitmesi (`birlikte`; hcpy ve homeconnect_websocket böyle yapar) | ⚠️ gerçek makinede denenmedi. Duble espressonun profil varsayılan sertliği (100) izinli değerlerde yok, o yüzden yollanmaz. Reddederse `once_yaz`: önce `/ro/values`, sonra başlatma — `/ro/values` makinenin o an **seçili** programına yazıldığı için yalnız makinede o içecek seçiliyken izin verilir |
| Açılınca seçeneklerin yazılabilir olması, durulama süresi, içecek sonrası durum sırası | ⚠️ varsayım (sahte makine böyle davranıyor) |
| İki yerel istemci aynı anda (servis + `kahve_dene`) | ⚠️ bilinmiyor |

## Hava durumu (sesle sorma)

"Okay Nabu, hava nasıl?" — ev servisi hava durumunu internetten
([Open-Meteo](https://open-meteo.com/), anahtarsız, ücretsiz) alır ve kısa
bir Türkçe cümleyle söyler (`hava.py`). Örnekler:

- "Şu an 9 derece, hava parçalı bulutlu. Öğleden sonra yağmur bekleniyor, en yüksek 12."
- "Yarın hava kapalı, sıcaklık 5 ile 11 derece arasında. Sabah kar bekleniyor."
- İnternet yoksa: "Hava durumuna şu an ulaşamıyorum"

İki yoldan cevaplanır:

- **Kalıpla, Claude'a gitmeden:** `komut_ev.py` hava sorusunu tanır ("hava
  nasıl", "yarın hava nasıl olacak", "yağmur yağacak mı", "dışarısı kaç
  derece", "hava durumu"); `POST /komut` ve `POST /soz` cümleyi döner.
- **Serbest sohbet:** kalıba uymayan cümle ("mont giyeyim mi", "şemsiye
  alayım mı", "bugün ve yarın hava nasıl") Claude'a gider; Claude
  `hava_durumu` aracıyla (`yazilim/ses/ev_koprusu.py` `HavaArac`, dinleyici
  `--ev` ile açılır) `GET /hava`'yı okur.

Kalıp sıkıdır: cümlede bir dış hava sözü (hava, dışarısı, yağmur, kar…),
bir soru sözü (nasıl, mı, kaç, durumu…) olmalı ve **her kelime** hava
sözlüğünden olmalı (tam kelime; ön-ek değil). Bu yüzden "havayı aç", "hava
temizleyiciyi kapat" eskisi gibi hava temizleyiciye gider; "salonun havası
nasıl", "hafta sonu hava nasıl" sohbete düşer. Bir hava sorusu rutin tetik
sözü olarak kaydedilemez.

`GET /hava` → 200 `{"bugun": "…", "yarin": "…", "kaynak": "Open-Meteo.com"}`;
servise ulaşılamazsa 503 `{"hata": "Hava durumuna şu an ulaşamıyorum"}`.
Yanıtta cihaz bilgisi yok, her düzey (misafir dahil) aynısını alır; ev ağı
kapısı ve kilit kipi öbür uçlardaki gibi geçerli. Kesin evde değilken bu
makine yine sorabilir (veri internetten gelir, ev cihazlarına bir şey
gitmez).

Kurallar:

- **Gizlilik:** servise yalnız şehir düzeyinde koordinat gider (iki ondalık,
  ~1 km); ad, adres, cihaz bilgisi yok, isteğe biz başlık eklemeyiz (giden
  tek kimlik urllib'in genel `Python-urllib` imzası). Konum `EV_KONUM`
  (`gunes.py` `konum_oku`), yoksa İstanbul; bozuksa İstanbul + uyarı satırı.
- **İnternet yoksa:** istek 3 sn zaman aşımıyla yapılır (DNS'te takılsa bile
  cevap en geç ~3,5 sn'de); başarısızsa tek cümle, başka hiçbir şey bozulmaz.
  Nedeni (ağ mı, sertifika mı) ev sunucusunun günlüğüne tek satır düşer:
  `hava: servise ulasilamadi (URLError/SSLCertVerificationError)`. Gün
  batımı hesabı yerel kalır, bu işe bağlı değil.
- **Önbellek:** başarılı cevap 10 dakika yeniden kullanılır. Başarısızlık
  önbelleğe girmez; süresi geçmiş veri "şu an" diye söylenmez.
- **TLS:** doğrulama hep açık. python.org'un macOS Python'unda boş gelen
  sertifika dosyası yerine sistemin kökleri kullanılır
  (`arac/xiaomi_token.py` `tls_baglami`, Dreame bulut yoluyla aynı); Linux'ta
  Python'un varsayılanı.
- Yalnız bugün ve yarın. Saat saat değil gün dilimiyle söylenir (sabaha
  karşı / sabah / öğleden sonra / akşam / gece); saatlik yağış olasılığı
  yüzde 50 ve üstüyse "bekleniyor". Bugün saat 16'dan önce "en yüksek",
  sonra (belirgin düşüş varsa) "gece … dereceye düşecek" denir.
- Testler ağa çıkmaz: `kur()`'a hava verilmezse (testler, önizleme) ağa çıkılmaz,
  her hava sorusu "ulaşamıyorum" der; gerçek kaynağı yalnız `calistir()` kurar.

**Servis koşulları** (open-meteo.com/en/terms, /en/pricing ve
/en/licence'tan doğrulandı; sayfada tarih yok, koşullar değişebilir): ücretsiz
API ticari olmayan kullanım içindir, örnekleri arasında "Personal home
automation purposes" var. Sınır: günde 10.000, saatte 5.000, dakikada 600
istek — 10 dakikalık önbellekle en çok ~150/gün. Anahtar yok, çalışma
garantisi yok. Servis kendi günlüklerinde koordinatları 90 gün tutar.

**Atıf (CC BY 4.0):** Weather data by [Open-Meteo.com](https://open-meteo.com/)
— lisans: <https://creativecommons.org/licenses/by/4.0/>. Veri yalnız cümleye
çevrilir. Panelde hava gösterilirse bu satır yanına konmalı.

**Sınır:** dinleyici ev cevaplarını "onay" ses önbelleğinden çalar
(`yazilim/ses/tts.py` `OnbellekliTts`, mp3 diske): her farklı hava cümlesi
`yazilim/ses/onay_onbellek/`'te bir dosya bırakır (süpürge özeti de bugün
böyle); temizliği yok, yavaş birikir.

**Denenmedi:** gerçek sesle (ses düğümü + dinleyici + Claude aracı) hiç
denenmedi. Gerçek servise modül üzerinden bir istek atıldı; cevap beklenen
biçimde döndü (ör. "Şu an 13 derece, hava kapalı. Yağış beklenmiyor, en yüksek 15.").

## Sesli komut: günlük biçimler, TV oynatma, İngilizce kalıplar

`komut_ev.py`'nin LLM'siz hızlı yolu aşağıdaki biçimleri de tanır (testleri
`tests/test_komut_ev_bicimler.py`, `tests/test_komut_ev_ingilizce.py`,
`tests/test_komut_ev_rutin_ingilizce.py`). Cümle sınırı değişmedi: en çok 6
kelime, indirmeden önceki ham sayıyla ("kısar mısın" iki kelime, "the" /
"please" de sayılır).

- **Günlük biçimler** taban fiil gibi çalışır, bütün yollarda (genel
  eylemler, ses, ışık adımı, temizleyici modu, süpürge, TV): "sarı ışığı
  kapatsana / kapatır mısın / kapatabilir misin", "sarı şerit kapatılsın",
  "ışıklar kapansın", "klimayı açsana", "sesi kısar mısın", "süpürgeyi
  durdursana". Taban fiiller: `aç`, `kapat`, `kıs`, `yükselt`, `yak`,
  `söndür`, `durdur`, `duraklat`, `başlat`, `oynat` ve "devam ettir".
  Kapalı liste, tam kelime (`GUNLUK_BICIMLER`, `RICA_BICIMLERI`): rica
  biçimi ("açar", "kapatabilir") yalnız hemen ardından "mısın / misiniz…"
  gelince iner (bitişik "açarmısın" da); ardından "mı / mi" gelen biçim
  sorudur ("ışıklar kapansın mı" eşleşmez). "açma", "açtın mı", "açık mı",
  "kapandı", "kapatır mı", "televizyonu açsın" eskisi gibi eşleşmez. "yap"
  biçimleri ("kahve yapar mısın") bilerek yok.
- **Işıkta "yak" / "söndür"** = aç / kapat, yalnız ışık yolunda: lamba adı
  ya da "ışık" sözü anılmalı ("sarı ışığı yak", "ışıkları söndür"). "mumu
  yak", "televizyonu yak", "koridor ışığını yak" (tanınmayan lamba) sohbete
  düşer, bütün lambalara gitmez.
- **TV oynatma** (`_tv_komutu`): "televizyonu durdur / duraklat / beklet",
  "filmi / diziyi / videoyu durdur" → `duraklat` (geri alınabilir
  duraklatma, webOS `stop` değil); "televizyonu devam ettir / oynat /
  başlat", "filme devam et" → `oynat`. İngilizce yalnız bütün cümle olarak:
  "Pause TV", "Play TV", "Resume TV". TV adıyla ya da "televizyon" / "tv"
  sözüyle anılmalı, ya da film / dizi / video söylenmeli (o zaman kayıtlı
  TV'lere gider); TV kayıtlı değilse eşleşmez. Hedefsiz "durdur", "müziği
  durdur", "şarkıyı duraklat" sohbete düşer; "süpürgeyi durdur" eskisi gibi
  süpürgenin `durdur`udur.
- **İngilizce cihaz komutları** (`_ingilizce_cevir`), yalnız bütün cümle
  kalıbı; "the", "please", "my" dolgudur:
  - aç / kapat: "turn on yellow", "turn the tv off", "switch off the tv",
    "turn all the lights off" (`turn|switch on|off <hedef>`,
    `turn|switch <hedef> on|off`);
  - ses: "volume up", "volume down", "turn up the volume", "louder",
    "quieter", "mute", "unmute", "volume 20", "set volume to 20"; hedef
    isteğe bağlı: "TV volume up", "volume down on the tv", "mute the tv"
    (TV'yi asla kapatmaz: sessize alır ya da, aşağıdaki gibi, sohbete
    düşer);
  - ışık parlaklığı: "dim yellow", "brighten the lights", "set yellow to 30
    percent", "Yellow to 30%" (yüzde 1–100).

  Hedef tek bir cihazın adı ya da takma adı (bütün kelimeleriyle: "turn on
  yel", "turn on the air" eşleşmez), "tv" / "television" ya da "lights" /
  "all lights" (bütün lambalar). Cümle Türkçe karşılığına çevrilip ("yellow
  aç", "sesi yükselt", "yellow yüzde 30 yap") aynı yoldan çözülür; sonuç
  Türkçesiyle aynıdır. Ama yalnız kalıbın ailesinden bir eylem kabul edilir:
  TV'siz evde "volume 15" klimayı 15 dereceye ayarlamaz; `"tur": "soundbar"`
  olan bir cihaz kayıtlıyken "mute", "unmute" ve "mute the tv" hiçbir şeyi
  kapatmaz (orada "sesi kapat" soundbar'ı, "televizyonun sesini kapat"
  TV'yi kapatır; örnek kayıt `cihazlar.ornek.json` da böyle); lambasız evde
  "dim the lights" TV sesini kısmaz — bunlar sohbete düşer. Sayı yalnız
  rakamla ("fifteen" yok). "turn it on", "can you turn on yellow", "don't
  turn on yellow", tekil "light", renk ("set yellow to blue"), "stop" /
  "start" sohbete düşer.
- **Rutin tetikleri** (`_rutin_bul`): tetik boşluk duyarsız eşleşir
  ("Goodnight" = "good night"; harf toleransı yok, "goodnite" eşleşmez) ve
  indirilmemiş ham kelimelerle karşılaştırılır (tetik "ışıkları kapatsana"
  ise o rutin çalışır, kapat komutu değil). Tam tetik tutmazsa İngilizce
  sarmalayıcı denenir: "turn on / switch on / start / activate / run / set /
  enable X", "turn X on", "switch X on", "X on" → tetiği X olan rutin
  ("start movie mode" → "movie mode"); "turn off / switch off / stop / end /
  exit / disable / deactivate X", "turn X off", "switch X off" → yalnız
  tetiği "X off" olan rutin. Böyle bir tetik yoksa hiçbir rutin çalışmaz
  (açan rutin asla), cümle cihaz yoluna geçer ("turn off yellow" lambayı
  kapatır). Tetik sözleri panelden yazılır: kapatma için rutine "movie mode
  off" gibi bir söz ekle.

Dinleyicinin erken denemesi (`SES_ERKEN_DENEME=1`, ayrıntı
`yazilim/README.md`) cümle sürerken metni `POST /komut/dene` ile sorar. Bu
yol `/komut`'la aynı kapılardan ve aynı görünümle geçer, yalnız eşleştirir:
hiçbir sürücü, rutin ya da hava çağrısı yapmaz, yanıtta neyin eşleştiği de
yoktur (200 `{eslesti: true}` ya da 404).

## Dosyalar

| Dosya | Ne |
|---|---|
| `cihazlar.json` | Cihaz kaydı: ad, oda, tür, sürücü, adres (commit edilmez; örnek `cihazlar.ornek.json`) |
| `gizli.json` | Token'lar, anahtarlar, oturumlar (commit edilmez; şablon `gizli.ornek.json`) |
| `rutinler.json` | "iyi geceler" gibi isimli eylem listeleri (commit edilmez; örnek `rutinler.ornek.json`) |
| `odalar.json` | Oda görünen adları ve sırası (commit edilmez; örnek `odalar.ornek.json`) |
| `salon/` | Örnek oda tarifi (`salon-kroki-cihazlar.ornek.json`; çizici `arac/kroki_ciz.py`; bkz. `salon/README.md`) |
| `arac/kroki_ciz.py` | Oda krokisi çizici: tariften `<oda>-plan.svg` + `<oda>-cihazlar.json` (yalnız standart kütüphane) |
| `kayit.py` | Kaydı okur ve doğrular (`cihazlar.json`, `gizli.json`), `ogrenilen.json`'u üstüne uygular ve yazar |
| `surucu.py` | Sürücü sözleşmesi (evin `hal`'ı) |
| `isik.py` | Işık sürücülerinin (wiz, yeelight, hue) ortak değer biçimleri ve yardımcıları |
| `suruculer/` | Marka sürücüleri: wiz, yeelight, hue, cast, samsung_klima, webos, smartthings, miio, dreame, kahve_yerel (homeconnect_yerel), xiaomi_kamera |
| `arac/hue_esle.py`, `arac/webos_esle.py`, `arac/klima_esle.py`, `arac/xiaomi_token.py` | Bir kerelik eşleştirme araçları (Hue anahtarı, TV anahtarı, klima token'ı, Xiaomi token'ları); sırları `gizli.json`'a 600 kipinde yazar |
| `arac/dreame_giris.py` | Dreamehome hesabına giriş (bir kez): robot süpürge oturumu + hazır kayıt |
| `arac/dreame_dokum.py` | Robot süpürgenin salt-okuma özellik dökümü (`--tablo`: özellik / eylem tablosu) |
| `homeconnect_yerel/` | Kahve makinesi yerel protokolü: `websoket.py` TLS-PSK + websocket, `oturum.py` el sıkışma / bildirim / yeniden bağlanma / tek yazma kapısı / yazma API'si, `yazma.py` yazma izin listesi, `kahve.py` içecek adları / ayarlar / favoriler / durum özeti, `profil.py` profil zip'i ve XML ayrıştırma |
| `arac/kahve_dokum.py` | Kahve makinesinin yerel, salt-okuma dökümü (profil zip'i + IP) |
| `arac/kahve_dene.py` | Kahve makinesini elle deneme (durum / aç / kapat / içecek / favori; yazan her adım `--evet` + onay) |
| `suruculer/dreame_ozellik.py` | Dreame özellik / eylem tablosu (kimlikler, değerler, risk, kanıt) + gerçek dökümde var çıkanlar — yalnız veri |
| `arac/dreame_odalar.py` | Robot süpürgenin oda listesi (salt okuma): yalnız oda adı + numarası, kayda eklenecek `"odalar"` satırı |
| `suruculer/dreame_harita.py` | Kayıtlı harita dosyasından oda listesi çözme (çizim yok; Tasshack + Brandawg93'ten uyarlandı, MIT) |
| `komut_ev.py` | "salon ışığını kapat" → eylem |
| `soz.py` | `POST /soz`: bas-konuş istemcileri için `/komut`'un "hep 200" hâli |
| `konus.py` | `POST /konus` sözleşmesi: telefondan / Mac'ten sesli bas-konuş, dinleyiciye iletim |
| `degisen.py` | Bas-konuş turunda değişen cihazların kısa özeti (`"%80"`, `"Kapalı"`) |
| `kapanma.py` | "N dakika sonra kapat" zamanlayıcısı (`POST /kapanma`) |
| `supurge_harita.py` | Robot süpürgenin kendi haritası: panelin çizdiği küçük biçim, önbellek (`GET /harita`) |
| `muzik_lamba.py` | Müzik modu için hızlı lamba göndericileri (dinleyicinin ışık şefi kullanır) |
| `rutin.py` | Rutin motoru + rutin doğrulama/yazma (panelden düzenleme); `zaman` ve `kosul` ekleri |
| `gunes.py` | Gün doğumu/batımı hesabı (internetsiz, NOAA formülleri) |
| `hava.py` | Hava durumu: Open-Meteo'dan çeker, 10 dk önbellekler, söylenebilir cümle kurar (`GET /hava`, sesli hava sorusu) |
| `zamanlayici.py` | Zamanlı rutinleri koşturan arka plan döngüsü: günde bir, telafi penceresi, yeniden deneme |
| `arac/gunes.py` | Komut satırından güneş çizelgesi + zamanlı rutinlerin sonraki ateşlemesi + aktif mod (yalnız okur) |
| `mod.py` | Aktif mod ("film modu") bayrağı, bitiş adımları, süre sınırı ve sınırlı otomatik döngüsü |
| `kroki.py` | Oda krokisi: `ev/<oda>/` çizimini süzüp JSON'a çevirir |
| `kimlik.py` | Ad → sade kimlik (oda ve rutin kimlikleri) |
| `panel.html`, `panel_bilgi.py`, `panel_demo.py` | Panel sayfası, eylem çizim bilgisi, sahte cihazlı önizleme |
| `simge/` | Ana ekran simgeleri (`/simge/*.png`, `/manifest.webmanifest`) |
| `saglik.py` | Cihaz başına sağlık takibi (60 sn'de bir yoklama, 3 vuruşta ntfy bildirimi), elle "kontrol et" turu |
| `onarim.py` | Adres onarımı: adresi değişen cihazı ağda kimliğinden bulur, kaydı çevirir |
| `ag.py` | Yerel ağ yardımcıları: /24 sınırı, komşu (ARP) tablosu, varsayılan ağ geçidi (macOS + Linux), nazik süpürme, ağ izni |
| `evagi.py` | Ev ağı denetimi: "bu bilgisayar ev ağında mı" (ağ geçidinin MAC'i); değilse yerel cihazlara hiçbir şey gitmez |
| `ogrenilen.json` | Servisin yazdığı ek kayıt: bulunan yeni adresler + öğrenilen kimlikler + tanınan ev ağı (commit edilmez) |
| `arac/onar.py` | Komut satırından kontrol + adres onarımı (varsayılan kuru koşu) |
| `erisim.py` | Cihaza göre erişim: düzey tespiti (bu makine / izinli / ev halkı / misafir), izin listesi, son görülenler |
| `erisim.json`, `erisim-gorulen.json` | İzin listesi (MAC → ad) ve paneli son açan cihazlar (commit edilmez) |
| `arac/erisim.py` | Komut satırından izin listesi: `liste` / `ekle` / `kaldir` |
| `sunucu.py` | HTTP API (8757) + panel |
| `kamera.py` | Kamera geçidi: go2rtc'yi kapalı kutuda çalıştırır; tek kare, canlı yayın, anons; `/kamera` yolları |
| `xiaomi_bulut.py` | Xiaomi bulutundan MIoT özellik okuma/yazma (kayıtlı oturumla; kamera ayarları) |
| `arac/kesfet.py` | Ağ keşfi + HA'dan içe aktarma |

Harici bağımlılıklar depo kökündeki `requirements.txt`'te, sürümleri sabit
(miio sürücüsü yalnız `cryptography` ister; `python-miio` kullanılmaz).
Python 3.13 ya da daha yenisi gerekir (kahve sürücüsünün TLS-PSK'si):

    pip install -r requirements.txt

## Test

    pip install -r requirements.txt -r requirements-test.txt
    python -m pytest ev/tests -q

Ses katmanını (`yazilim/ses`) da kullanan iki test dosyası
(`test_konus_dikis.py`, `test_muzik_lamba_sef.py`) numpy ister; ses eklentisi
(`requirements-ses.txt`) kurulu değilse atlanır.

## Bilinen sınırlar

- TV kapalıyken açılamaz (ağdan düşüyor) — TV ayarlarından "Instant On"
  denenebilir; sağlıkta kapalı TV `kapali` görünür (arıza sayılmaz,
  bildirim gitmez). Adres onarımı kapalıyken (`EV_ONARIM=0`) kapalı TV
  ayırt edilemez, `tamam` görünür.
- Kahve makinesi uzaktan içecek başlatır ama fiziksel hazırlık (su,
  çekirdek, fincan) kullanıcıdadır; temizlik/kireç programları uzaktan
  hiç başlatılmaz (izin listesi).
- `kahve yap` / `kahve pişir` sesli kalıbı `kahve_yap` eylemine eşlenir;
  bu eylem makineyi **yalnız uyandırır** (fincan görülemez), cevap
  "Makineyi hazırlıyorum. Fincanı koyunca panelden başlat." İçecek yalnız
  ev ağındaki panel/uygulamadan basılı tutarak başlar. "Kahve yapar
  mısın" gibi kibar/soru biçimleri bilerek desteklenmez — sohbete düşer.
- Kahve makinesi **aynı deviceID ile gelen ikinci bağlantıyı keser**
  ("1000 Duplicate connection to this deviceID detected", gerçek makinede).
  Farklı kimlikli bağlantılar birlikte yaşar: sunucudaki servis
  (`CIHAZ_KIMLIGI`) bağlıyken başka bir makineden `kahve_dene`/`kahve_dokum`
  (`ARAC_CIHAZ_KIMLIGI`) 40 sn boyunca birlikte bağlı kaldı. Bu yüzden
  araçlar ayrı kimlik kullanır; yeni bir istemci eklenirse ona da ayrı
  kimlik ver. Home Connect telefon uygulaması kendi kimliğini kullanır,
  çekişmemeli (denenmedi).
- **İlk yazma henüz gerçek makinede denenmedi**: okuma,
  durum, menü ve favoriler gerçek makinede çalışıyor; "Makineyi hazırla" ve
  ilk içecek denenmedi. Başlatma reddedilirse sıradaki
  denemeler: `kahve_dene … --yalniz-verilen`, sonra makinede içeceği seçip
  `--yontem once_yaz`.
- **Gerçek cihazla deneme durumu sürücüden sürücüye değişir** — her
  bölümün ⚠️ notuna bak. Testler sahte cihazlarla koşar; ⚠️ işaretli yerde
  "sürücü hazır" = "kod hazır", "gerçek cihazda çalışıyor" değil.
- **Dreame robot süpürge:** Dreamehome'a kayıtlı süpürge Dreamehome bulut
  yoluyla bağlanır (giriş, durum okuma ve özellik dökümü gerçek bir L20
  Ultra ile denendi). **Hiçbir komut / ayar yazması ve oda
  listesi aracı gerçek süpürgeyle denenmedi.** İnternet ister;
  belgelenmemiş protokol, Dreame değiştirirse bozulur. Ayrıntı yukarıda
  "Dreame robot süpürge".
- **Xiaomi kamera** (C500 Pro, `MJSXJ16CM` / `chuangmi.camera.061a03`):
  resmi RTSP/ONVIF yolu yok; görüntü `go2rtc` köprüsüyle gelir
  (firmware'e dokunmaz) ve kayıtlı bir Xiaomi oturumu ile internet ister.
  Ayrıntı yukarıda "Kamera".
