<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.png">
    <img src="docs/img/logo-light.png" alt="Haaland" width="340">
  </picture>
</p>

<p align="center">
  <b>Kendi çalıştırdığın akıllı ev sunucusu. Lambalarınla, televizyonunla, klimanla, süpürgenle ve<br>
  kahve makinenle doğrudan konuşur, hepsini tek bir web panelinde toplar.</b><br>
  Evini yöneten yazılımın sahibi olmak isteyen ve bir kodlama ajanıyla çalışanlar için.
</p>

<p align="center"><a href="README.md">English</a> · Türkçe</p>

![Haaland paneli: krokisi, ışıkları, televizyonu ve rutinleriyle bir salon](docs/img/panel-salon-desktop.png)

<p align="center"><sub>Depodaki önizleme, cihaz kontrolünden sonra: uydurma bir evde sahte cihazlar. Bu sayfadaki bütün ekran görüntüleri oradan alındı.</sub></p>

## Fikir

Haaland, evindeki bir kutuda çalışan tek bir Python sunucusu. Altında Home Assistant yok, araya
giren bir üretici uygulaması da yok. Her marka `ev/suruculer/` altında tek bir sürücü dosyası;
sürücü cihazla kendi protokolünden, cihaz izin veriyorsa yerel ağdan konuşur. Sunucu bütün
cihazları aynı HTTP API'sinin arkasında toplar; web paneli, rutinler, zamanlama ve sağlık takibi de
ondadır. Üstünde bir iPhone ve Mac uygulaması, istersen bir de Türkçe sesli asistan var.

İki evin cihazları, odaları ve istekleri birbirine benzemez; o yüzden "indir, çalıştır" yetmiyor.
Depoda bu iş için altı ajan becerisi (skill) var. Kodlama ajanın bunları okur ve kurulumu senin
evinde yapar: sunucuyu kurar, cihazlarını bulup eşleştirir, odalarını çizer, kimsenin
desteklemediği bir cihaza sürücü yazar. Sana soruları yanıtlamak ve yalnız bir insanın
basabileceği düğmelere basmak kalır.

## Neden "Haaland"

<p align="center">
  <img src="docs/img/messi-ronaldo.svg" alt="İki sarman kedi: solda uyuyan Ronaldo, sağda nöbet tutan Messi" width="560"><br>
  <sub>Ronaldo (uyuyan) ve Messi (nöbette).</sub>
</p>

Bu yazılımın yapıldığı evde iki kedi yaşıyor: Messi ve Ronaldo. Eve bir de dijital bir arkadaş
istendi; ışıkları yakan, seslenince cevap veren biri. Adı da kadrodaki sıradaki isim oldu: Haaland.
İleride 3D yazıcıdan çıkma bir robot köpek de planlanıyor; Haaland'ın bir gün ayakları olsun diye.

## İki dakikada gör

Önizleme gerçek paneli 4 odalı bir evde 17 sahte cihazla açar. Hiçbir dosyanı okumaz, yalnız
`127.0.0.1`'i dinler, ağına tek paket göndermez. Gereken: git ve Python 3.13 ya da daha yenisi.

```sh
git clone https://github.com/hakansuluoglu/haaland.git
cd haaland
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt
yazilim/.venv/bin/python -m ev.panel_demo
```

`python3`'ün 3.13'ten eskiyse (Debian 12 ve Raspberry Pi OS bookworm 3.11 ile gelir) kurulum
hata verir. Ortamı ortadaki iki satır yerine [uv](https://docs.astral.sh/uv/) ile kur:
`uv venv --python 3.14 yazilim/.venv`, ardından
`uv pip install --python yazilim/.venv/bin/python -r requirements.txt`.

<http://127.0.0.1:8780> adresini aç. Durdurmak için Ctrl+C. Deneyebileceklerin: bir lambanın
parlaklığını sürükle, televizyon kumandasını aç. Salondaki lambalardan biri "Bağlantı yok" diye
görünür: adresi değişmiş bir cihazı taklit eder. Sağ üstteki bağlantı düğmesinden cihaz kontrolünü
başlat; kontrol lambayı yeni adresinde bulur.

- Son komutun başına `EV_DEMO_PORT=8781` yazarsan başka bir portta açılır. Ortam kurulduktan
  sonra kısa yol `./haaland demo`.
- Python yerine Docker ile: `docker compose --profile demo up --build demo`, adres aynı (başına
  `HAALAND_DEMO_PORT=8781` yazarsan başka bir portta açılır). Yalnız kapsayıcının içinden
  denendi. Kapsayıcı çalıştığı hâlde sayfa ana makinede açılmıyorsa (Mac'te colima ile görüldü),
  `compose.yaml`'ın başındaki notlar nasıl denetleneceğini anlatır.
- Salonun krokisi örnek oda tarifinden çizilir: `ev/salon/salon-kroki-cihazlar.ornek.json`.

## Ajanınla kur

Asıl kurulum, kodlama ajanınla konuşarak yapılır. Ajanı depo klasöründe başlat ve şuna benzer bir
şey yaz:

> Haaland'ı evime kur. Önce önizlemeyi göster, sonra Raspberry Pi'me kur, ışıklarımı ve televizyonumu ekle.

Ajan uygun beceriyi kendisi seçer. İlk ikisi bu sırayla gelir, öbür dördü birbirinden bağımsızdır.
Beceriler İngilizce yazıldı; ajan seninle yine Türkçe konuşur.

| Beceri | Ne yapar | Sana ne sorar |
|---|---|---|
| [`setting-up-haaland`](skills/setting-up-haaland/SKILL.md) | Önizleme, makine seçimi, kurulum (Linux servisi, Docker ya da denemek için Mac), paneli kimin açabileceği; sonrasında güncelleme, yedek, geri alma, kaldırma | Evde hangi bilgisayarın hep açık olduğunu, Wi-Fi'ı başka kimin kullandığını; o bilgisayara modemden sabit adres vermeni ister |
| [`adding-devices`](skills/adding-devices/SKILL.md) | Cihazlarını bulur, eşleştirir, `ev/cihazlar.json`'a (cihaz kaydı) yazar ve tek tek dener; rutinler; kopuk görünen cihazlar | Odalarını ve cihazlarını, ağda arama yapıp yapamayacağını; Hue köprüsünün düğmesine basmanı, televizyondaki onayı vermeni, üretici hesaplarına girişi terminalde kendin yapmanı ister |
| [`writing-device-drivers`](skills/writing-device-drivers/SKILL.md) | Hiçbir sürücünün yönetemediği cihaz için: nasıl kontrol edildiğini araştırır, sürücüyü yazar, test eder, kaydeder | Markayı, tam modeli, bugün kullandığın uygulamayı; cihaza ya da üretici bulutuna her erişimden önce iznini ister |
| [`drawing-floor-plans`](skills/drawing-floor-plans/SKILL.md) | Odayı üstten kroki olarak çizer; her cihaz durduğu yerde bir düğme olur | Kabaca ölçüleri ya da elle çizdiğin bir krokinin fotoğrafını; kapıların, pencerelerin, eşyaların ve cihazların yerini |
| [`customizing-the-panel`](skills/customizing-the-panel/SKILL.md) | Renkler, kutucuk boyutu, adlar ve sıra, yeni bir cihaz türü için kutucuk, arayüzün çevirisi | Neyin seni rahatsız ettiğini (anlatman ya da bir ekran görüntüsü yeter); resim olarak gösterdiği seçeneklerden birini seçmeni ister |
| [`setting-up-voice`](skills/setting-up-voice/SKILL.md) | İsteğe bağlı Türkçe sesli asistan: ses düğümü, bas-konuş, API anahtarları, karakter | Onunla nasıl konuşmak istediğini, bulut servislerini ve ücretini kabul edip etmediğini; anahtarları kendin yazmanı ister |

Hiçbir beceri sana sormadan ağını taramaz, cihazlarına fark edeceğin bir şey yaptırmaz, bir
üretici bulutuna giriş yapmaz, sunucuyu ev ağına açmaz. Kurulan sunucu ise bir cihaz cevap
vermeyince ağda kendisi arama yapar; aşağıda "Sağlık ve onarım"a bak. Cihaz listen, token'ların ve
anahtarların kendi makinende, git'e girmeyen dosyalarda kalır.

Becerileri yüklemenin üç yolu:

1. **Depoyu ajanında aç.** Beceriler `.claude/skills` ve `.agents/skills` altında hazırdır.
   Becerilerin bulunması Claude Code 2.1.353, Gemini CLI 0.54.4 ve opencode 1.18.31 ile denendi;
   başka ajanlar denenmedi.
2. **Claude Code eklentisi olarak kur.** Beceriler o zaman her klasörde kullanılabilir:
   `/plugin marketplace add hakansuluoglu/haaland`, sonra `/plugin install haaland@haaland`.
3. **Kopyala.** Beceri klasörlerini ajanının beceri okuduğu yere kopyala, örneğin
   `cp -R skills/setting-up-haaland skills/adding-devices ~/.claude/skills/`.

Ayrıntısı [skills/README.md](skills/README.md) dosyasında (İngilizce). Haaland'ın kodunu
değiştirecek ajan [AGENTS.md](AGENTS.md) dosyasını okur.

## Bugün neler yapabiliyor

- **Odalar ve kroki.** Her oda, kutucuklardan oluşan bir sayfa. Krokisi çizilmiş odada cihazlar
  durdukları yerde de görünür; krokide cihaza dokununca açılır ya da kapanır.
- **Işıklar.** Aç, kapat, parlaklık, renk, beyaz tonu; bir de odanın bütün ışıkları için tek kutucuk.
- **Televizyon ve ses.** LG webOS televizyon: uygulamalar, girişler, ses, dokunmatik yüzey ve ok
  tuşları, yazı yazma. Google Cast soundbar'ın ses düzeyi.
- **İklim.** Samsung klima: sıcaklık, mod, fan, salınım, kapanma zamanlayıcısı. Xiaomi hava
  temizleyiciler: mod, fan hızı, hava kalitesi ölçümü.
- **Süpürge.** Dreame robot: başlat, duraklat, istasyona gönder, odalı harita; oda temizliği ve
  istasyon tek modelde.
- **Kahve.** Home Connect makinesi: favoriler ve içecek menüsü. Panel içeceği yalnız basılı
  tutunca başlatır. Sunucu isteği ev ağındaki her başka cihazdan (misafir dahil) kabul eder;
  rutinden, sesten, bir Tailscale adresinden, bir vekil sunucu üzerinden ya da sunucu makinesinin
  kendisinden asla (uzaktaki cihaza ev ağından adres veren bir VPN evden sayılır).
- **Kamera.** Tek kare, canlı görüntü, ayarlar, anons. Görüntüyü ve kamera kutucuğunu yalnız
  yönetici ve izinli cihazlar görür. Kamerayı özel işaretle (`"ozel": true`): işaretlemezsen her
  misafir HTTP API'si üzerinden kamerayı yine de uyutabilir ya da hareket algılamasını kapatabilir.
- **Rutinler ve zamanlama.** Rutin bir adım listesidir; dokununca, bir söz söyleyince, belli bir
  saatte ya da gün doğumuna ve batımına göre başlar. Güneş saatleri sunucuda hesaplanır, internet
  gerekmez.
- **Sağlık ve onarım.** Her cihaz düzenli olarak yoklanır. Cevap vermeyen cihaz ağda kimliğiyle
  aranır; yeni bir IP adresinde bulunursa sunucu kaydı kendisi düzeltir (yalnız sahte ağlarla
  denendi). Arama keşif yayınları gönderir ve sunucunun /24 ağını tarar; bunu yalnız sunucu ev
  ağındayken yapar. `EV_ONARIM=0` onarımı kapatır.
- **iPhone ve Mac uygulaması.** Xcode ile kaynaktan derlenir. Paneli içinde gösterir, üstüne
  bas-konuş ekler. Çalışan bir dinleyiciye karşı baştan sona bir bas-konuş turu bu kaynak ağaçla
  denenmedi.
- **Ses, isteğe bağlı.** Ses düğümü ya da bas-konuş; Türkçe. Ev komutlarını dil modeli olmadan
  kurallar çözer, günlük biçimler de dahil ("ışıkları kapatsana", "filmi durdur"); sabit bir
  İngilizce kalıp kümesi de ("turn off the lights", "volume up", "Pause TV") tanınır, serbest
  İngilizce değil. Ses ElevenLabs'e, sohbet Anthropic'e gider; ikisi de kullandıkça ücretlidir.

<table>
  <tr>
    <td align="center"><img src="docs/img/panel-light-phone.png" width="210" alt="Parlaklık, beyaz tonu ve renk seçimli lamba yaprağı"><br><sub>Işıklar</sub></td>
    <td align="center"><img src="docs/img/panel-tv-phone.png" width="210" alt="Uygulamalar, dokunmatik yüzey ve sesle televizyon kumandası"><br><sub>Televizyon kumandası</sub></td>
    <td align="center"><img src="docs/img/panel-climate-phone.png" width="210" alt="Krokinin üstünde klima kadranı"><br><sub>Klima</sub></td>
    <td align="center"><img src="docs/img/panel-vacuum-phone.png" width="210" alt="Odalarıyla robot süpürge haritası"><br><sub>Süpürge haritası</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/panel-coffee-phone.png" width="210" alt="Kahve makinesi favorileri ve içecekler"><br><sub>Kahve</sub></td>
    <td align="center"><img src="docs/img/panel-camera-phone.png" width="210" alt="Tek kare ve ayarlarla kamera yaprağı"><br><sub>Kamera</sub></td>
    <td align="center"><img src="docs/img/panel-routines-phone.png" width="210" alt="Zamanlı rutinleriyle rutin listesi"><br><sub>Rutinler</sub></td>
    <td align="center"><img src="docs/img/app-home.png" width="210" alt="Konuş düğmesiyle iPhone uygulaması"><br><sub>iPhone uygulaması</sub></td>
  </tr>
</table>

<p align="center"><img src="docs/img/panel-repair-desktop.png" width="760" alt="Cihaz kontrolü: 16 bağlı, bir adres düzeltildi, bir cihaz sorunlu"></p>
<p align="center"><sub>Bir lambanın adresi değiştikten sonra cihaz kontrolü.</sub></p>

## Desteklenen cihazlar

Her satır bir sürücü. Testler bütün sürücüleri sahte cihazla çalıştırır. Son sütunda, sürücü
dosyalarındaki notlara göre gerçek cihazda nelerin denendiği yazıyor; her biri en çok tek bir
cihazda.

| Sürücü | Cihazlar | Yol | Gerçek cihazda denenen |
|---|---|---|---|
| `wiz` | WiZ ampuller | yerel, UDP | Tek ampulde açma, kapama, durum okuma. Renk, beyaz tonu ve parlaklık yalnız sahte cihazla. |
| `yeelight` | Yeelight lambalar | yerel, TCP; üretici uygulamasında "LAN Control" bir kez açılır | Tek lambada açma, kapama, durum okuma. Gerisi yalnız sahte cihazla. |
| `hue` | Philips Hue ışıkları ve odaları, köprü üzerinden | yerel, HTTPS | Tek köprüde durum okuma ve açma/kapama. Renk ve beyaz tonu yalnız sahte cihazla. Eşleştirme aracının kendi notuna göre araç gerçek köprüyle denenmedi. |
| `webos` | LG webOS televizyon | yerel, websocket | Sürücü dosyasında not yok. |
| `cast` | Google Cast hoparlör ya da soundbar, yalnız ses düzeyi | yerel, TLS | Gerçek cihazda denenmedi. |
| `samsung_klima` | 8888 numaralı porttan yerel API sunan Samsung klimalar (2016-2019) | yerel, HTTPS | Tek klimada durum okuma, açma ve kapama, sıcaklık ayarı ve sürücü dosyasında sayılan seçenek değerleri. Soğutma modu denenmedi. O klimanın token'ının eşleştirme aracıyla alınıp alınmadığı kayıtlı değil; eşleştirmeyi denenmemiş say. |
| `miio` | Xiaomi hava temizleyiciler, 8 model | yerel, UDP; token Xiaomi hesabından bir kez alınır | `zhimi.airp.meb1`: durum okuma ve bir değeri geri yazma. Öbür modeller üreticinin yayımladığı tanımlardan alındı. |
| `dreame` | Dreame robot süpürgeler, 27 model; ayarlar, istasyon ve oda temizliği yalnız L20 Ultra'da | bulut (Dreamehome hesabı); Xiaomi Home'a kayıtlı süpürgede yerel | Tek L20 Ultra, bulut üzerinden: giriş, cihaz listesi, durum okuma, salt okunur döküm. Gerçek süpürgeye hiç komut ya da ayar gönderilmedi. Yerel yol denenmedi. Harita yalnız sentetik dosyalardan çözüldü. |
| `xiaomi_kamera` | Xiaomi kamera C500 Pro | ayarlar Xiaomi bulutundan; görüntü, kendin kuracağın go2rtc ve ffmpeg ile | Tek kare, ayar okuma, yerel yoklama. Canlı görüntü, ses ve ayar yazma gerçek kamerada denenmedi. |
| `homeconnect_yerel` | Home Connect kahve makinesi | yerel, TLS-PSK; profil üçüncü taraf bir araçla bir kez indirilir | Tek Siemens EQ.700: şifreli el sıkışma, bütün değerlerin okunması, bekleme modunda salt okunur döküm, sürücünün durum ve favorileri okuması. Makineye hiçbir şey yazılmadı: açma, kapama, içecek, favori ve seçenekler yalnız sahte cihazla. |
| `smartthings` | Samsung SmartThings cihazları | bulut | Sürücü dosyasında not yok. Kişisel erişim token'ları artık 24 saatte geçersiz oluyor; günlük kullanıma uygun değil. |

Henüz sürücüsü olmayanlar: Tuya ve Smart Life, TP-Link Kasa ve Tapo, IKEA, Shelly, Sonos, Roborock,
Matter, yalnız HomeKit destekleyen cihazlar, Hue köprüsüne bağlı olmayan Zigbee ve Z-Wave
cihazları. Her sürücünün ayrıntısı (İngilizce):
[docs/supported-devices.md](docs/supported-devices.md).

## Nasıl yapıldı

```mermaid
flowchart LR
  B["Tarayıcı"] --> S
  A["iPhone ve Mac uygulaması"] --> S
  V["Ses düğümü"] --> L["Dinleyici, isteğe bağlı"]
  L <--> S
  S["Ev sunucusu: HTTP API, panel, rutinler, sağlık ve onarım"] --> D["Her markaya bir sürücü"]
  D --> N["Ev ağındaki cihazlar"]
  D -.-> C["Üretici bulutu, yerel yol yoksa"]
```

- Bütün sürücüler aynı sözleşmeye uyar (`ev/surucu.py`): adıyla çağrılan eylemler, `durum()` ve
  `saglik()`. Panel, API, rutinler ve ses yalnız bu sözleşmeyi görür; yeni bir marka eklemek, bir
  dosya ile testlerini yazmak demektir.
- Sunucu Python'un standart `http.server`'ı; web çatısı (framework) kullanmaz. Panel, derleme
  adımı olmayan tek bir HTML dosyası; uygulama da onu içinde gösteren ince bir istemci.
- Her sürücü ağa tek bir yerden çıkar. Testler o noktaya sahte bir cihaz koyar; önizleme aynısını
  gerçek sürücü sınıflarıyla yapar.
- Yaklaşık 6.500 Python testi ve 147 Swift testi bu sayede donanım ve ağ olmadan çalışır.
- Öncelik yerel kontrolde. Sürücü üretici bulutunu yalnız cihaz başka yol bırakmıyorsa kullanır.

API, sürücü sözleşmesi ve veri dosyaları [docs/architecture.md](docs/architecture.md) dosyasında
anlatılıyor (İngilizce).

## Güvenlik modeli

Panelde parola da TLS de yok. Bu bilinçli bir tasarım kararı. Koruma üç şeyden gelir: sunucunun
nereyi dinlediği, isteği hangi cihazın yaptığı ve Wi-Fi parolan.

- `python -m ev.sunucu` yalnız `127.0.0.1`'i dinler. Linux servisi, Docker Compose ve
  `./haaland baslat ev` bütün ev ağını dinler.
- Erişim düzeyi TCP bağlantısına bakılarak belirlenir; bir başlığa ya da oturum açmaya göre
  değil. Sunucunun çalıştığı makine `yonetici`, MAC adresi izin listesinde olan cihaz `izinli`,
  ağdaki geri kalan herkes `misafir` sayılır. Dördüncü düzey `ev_halki`, izin listesindeki bir
  cihaza verilir: misafirin gördüğünü ve süpürge haritasını görür, ayrıca uygulamadan asistanla
  konuşabilir ve kilit kipine takılmaz.
- Misafir paneli açabilir, özel olmayan her cihazı yönetebilir, rutin çalıştırıp düzenleyebilir
  ve zamanlayabilir; misafirin kurduğu zamanlı rutin o gittikten sonra da çalışmaya devam eder.
  Açıkçası: kilit kipini (`EV_ERISIM_KILIT=1`) açmadıkça Wi-Fi'ına bağlanan herkes ışıklarını ve
  televizyonunu yönetebilir. Kilit kipinde misafirin her isteği 403 ile geri çevrilir.
- Kaydında `"ozel": true` yazan cihaz (kameralar için) misafir ve ev halkı açısından panelde ve
  API'de yoktur. Yine de misafirin ya da ev halkının açık olan modu bitiren ya da değiştiren bir
  rutini, o modun özel cihaza da dokunabilen bitiş adımlarını çalıştırır; sesli sohbet de onu ev
  halkından birine adıyla anabilir. Bkz. [docs/security.md](docs/security.md).
- Ses eklentisi kuruluysa sesi ses düğümüne ulaşan herkes yönetici gibi davranır; özel cihazlar
  dahil.
- Modemde sunucuya port yönlendirme yapma; sunucuyu herkese açık bir tünelin ya da ters vekil
  sunucunun (reverse proxy) arkasına koyma. Sunucu makinesinde vekil başlığı eklemeyen bir
  yönlendirici, dışarıdan gelen istekleri yönetici isteğine bile çevirir. Dışarıdan erişmek için
  Tailscale gibi özel bir sanal ağ kullan, uzaktaki cihazın adresini izin listesine ekle ve kilit
  kipini aç; kilit kipi kapalıyken Tailscale ağında listede olmayan her cihaz misafirdir ve özel
  olmayan bütün cihazları yönetebilir. Bu, gerçek bir Tailscale ağında denenmedi.
- Korunmayanlar: MAC adresi kopyalanabilir; ağının içindeki trafik şifresiz HTTP'dir.

Tamamı [docs/security.md](docs/security.md) dosyasında (İngilizce). Güvenlik açığı bildirmek için
[SECURITY.md](SECURITY.md) dosyasına bak.

## Dil

Kod Türkçe: adlar, yorumlar, HTTP yolları, JSON anahtarları, panelin yazıları ve sesli komutlar.
Adlar ASCII harflerle yazılır (`surucu`, `cihaz`, `oda`). README, `docs/`, beceriler ve `AGENTS.md`
İngilizce; [docs/glossary.md](docs/glossary.md) Türkçe adların İngilizce karşılıklarını verir.
Katkılar dokundukları dosyanın dilini izler, var olan kodu yeniden adlandırmaz. Sürücü yazmak için
Türkçe bilmek gerekmez: sözleşme birkaç düzine sözcükten ibaret, sürücü şablonlarının açıklamaları
İngilizce. Paneli başka bir dile çevirmek `customizing-the-panel` becerisinin işi. Uygulama ve
sesli komutlar için henüz bir çeviri yolu yok. Sunucunun ve ses katmanının Türkçe teknik belgeleri
`ev/README.md` ile `yazilim/README.md`.

## Durum ve sınırlar

- Haaland tek bir ev için yazıldı ve orada çalışıyor. Gerçek kullanımı bundan ibaret.
- Her sürücü tek bir modelle geliştirildi. Başka bir modelde ilk gerçek denemenin düzeltme
  gerektirmesi şaşırtmasın; `writing-device-drivers` becerisi bunun için var.
- Ev başına tek kamera ve tek LG televizyon. Sunucu cihazları yalnız kendi /24 ağında bulur ve
  onarır; sunucu misafir Wi-Fi'ında ya da başka bir VLAN'daysa çalışmaz.
- **Linux kutusu (önerilen).** Hep açık, 64 bit, systemd'li bir Linux makinesi; kurulum
  `kurulum/kur.sh` ile yapılır. Kurulum betiği arm64 üzerinde Debian 12 ve 13 kapsayıcılarında;
  başlatma, güncelleme, geri alma ve kaldırma, systemd'nin çalıştığı bir Debian 13 kapsayıcısında
  denendi. Ses eklentisi (`kur.sh --ses`) systemd'nin çalışmadığı bir Debian 12 kapsayıcısına
  kuruldu; birimi hiç başlatılmadı. Raspberry Pi donanımında, Ubuntu'da ve x86_64'te çalışması
  beklenir ama denenmedi.
- **Docker.** Linux'ta, ana makinenin ağıyla (host networking). İmaj ve servis boş bir evle
  çalıştırıldı ve yalnız aynı makineden açıldı; kapsayıcının içinden cihaz keşfi ve erişim
  düzeyleri denenmedi. macOS ve Windows'ta Docker Desktop'ın yalnız önizlemeyi çalıştırması
  beklenir, çünkü oradaki "host" ağı bir sanal makinenin ağıdır; bu denenmedi.
- **Mac.** Apple Silicon bir Mac denemek için yeterli; kalıcı ev sunucusu olarak düşünülmedi.
  Intel Mac, 32 bit sistemler ve Linux'suz Windows desteklenmiyor.
- **Uygulama.** Xcode 26, iOS 26 ve macOS 26; kaynaktan derlenir, App Store sürümü yok. iPhone
  uygulaması Simulator'da önizlemeye bağlanarak denendi. Mac sürümü derlendi ama çalıştırılmadı.
- **Ses.** Ses düğümünün aygıt yazılımı yapılandırması ESPHome ile derleniyor; cihaza yükleme
  adımı, yönergeler yazılırken denenmedi.

## Katkı

[CONTRIBUTING.md](CONTRIBUTING.md) (İngilizce) ortamı kurmayı, test etmeyi ve değişiklik göndermeyi
anlatır. En çok işe yarayan katkı, elindeki bir cihaz için yazacağın sürücü ya da var olan bir
sürücüde kendi modelinle bulduğun bir düzeltmedir. `writing-device-drivers` becerisi ajanına bu işi
baştan sona yaptırır; testlerin senin cihazın olmadan da çalışmasını sağlayan sahte cihaz dahil.

## Lisans

MIT; bkz. [LICENSE](LICENSE). Başka projelerden uyarlanan kod ve verilerin bildirimleri
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) dosyasında duruyor. Uyarlanan iki küçük parça
Apache License 2.0 altında; o dosya ikisini de sayar ve lisans metnini içerir.

Haaland yalnız bu yazılımın adı. Projenin aynı adı taşıyan hiçbir kişi ya da kuruluşla, konuştuğu
cihazların üreticileriyle de bir bağı yok; hiçbirinin onayını taşımıyor.
