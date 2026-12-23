# yazilim/ — ses + sohbet katmanı

Haaland'ın kulağı ve ağzı. **Dinleyici** (`ses/dinleyici.py`) mikrofonu
dinler, uyanma sözcüğünden sonra söyleneni yazıya döker, cümleyi sırayla
müzik moduna, kendi ses komutlarına, ev sunucusuna (`../ev/`) ve en son
Claude'a sorar; cevabı sesli söyler. Ev cihazlarını bu katman sürmez: ev
komutlarını `ev/sunucu.py`'ye (port 8757) iletir.

Bu belge teknik başvuru kaynağıdır (Türkçe). Kodun kendisi de Türkçedir:
modül başlıkları ayrıntının asıl yeridir.

## İçindekiler

- [Ne gerekir](#ne-gerekir)
- [Kurulum (bir kere)](#kurulum-bir-kere)
- [Çalıştırma](#çalıştırma)
- [Bir cümlenin yolu](#bir-cümlenin-yolu)
- [Ses düğümü](#ses-düğümü)
- [Servisleri başlatma/durdurma (`./haaland`)](#servisleri-başlatmadurdurma-haaland)
- [Sohbet katmanı (`sohbet/`)](#sohbet-katmanı-sohbet)
- [Ortam değişkenleri](#ortam-değişkenleri)
- [Sesini değiştirme ve ses düzeyi](#sesini-değiştirme-ve-ses-düzeyi-sesle)
- [Telefondan bas-konuş](#telefondan-bas-konuş)
- [Müzik modu](#müzik-modu-ışıklar-müziğe-uyar)
- [Tur süresi, "Okey", önbellek ısıtma](#tur-süresi-zaman-okey-önbellek-ısıtma)
- [Gürültüye dayanıklılık](#gürültüye-dayanıklılık-cihaz-uyandırması-turu)
- [Uyanınca TV / soundbar kısma](#uyanınca-tv--soundbar-kısma)
- [Süreli tur kaydı](#süreli-tur-kaydı-ses-ayırma-ölçümü-için)
- [Türkçeye özgü olanlar](#türkçeye-özgü-olanlar)
- [Dosyalar](#dosyalar)
- [Testler](#testler)

## Ne gerekir

| Parça | Zorunlu mu | Ne için |
|---|---|---|
| Python 3.13+ (Apple Silicon macOS 14+ ya da 64-bit Linux, Raspberry Pi 4/5 dahil) | evet | dinleyici |
| Anthropic hesabı (`ANTHROPIC_API_KEY` ya da `ant auth login`) | sohbet için | Claude cevapları |
| ElevenLabs hesabı (`ELEVENLABS_API_KEY`) | hayır | doğal Türkçe ses, bulut yazıya dökme, söz kesme |
| Home Assistant Voice PE (ses düğümü) | hayır | uzak-alan mikrofon + hoparlör, "Okay Nabu" |
| Mikrofon (`sounddevice`) | ses düğümü yoksa | bu makinenin mikrofonu |
| Ev sunucusu (`python -m ev.sunucu`) | hayır | ev komutları, `ev_kontrol` aracı, müzik modu, bas-konuş |

Home Assistant **gerekmez**: ses düğümüne ESPHome yerel API'siyle doğrudan
bağlanılır. En küçük kurulum: bu makinenin mikrofonu + yerel yazıya dökme +
yerel ses + Claude.

## Kurulum (bir kere)

Depo kökünden:

```
python3 -m venv yazilim/.venv                                 # Python 3.13+
yazilim/.venv/bin/pip install -r requirements-ses.txt         # ses + ev sunucusu
yazilim/.venv/bin/pip install -r requirements-test.txt        # testler için
```

`requirements-ses.txt` ev sunucusunun `requirements.txt`'ini de içerir
(dinleyici `--ev` ile `ev` paketini içe aktarır); ikisi de sürüm sabitlidir.
Yalnız ev sunucusu isteyen `requirements.txt` ile yetinir (`ev/README.md`).

Seçmeli paketler (`requirements-ses.txt`'te yok, elle kurulur):
`sounddevice` (bu makinenin mikrofonu), `faster-whisper` (yerel yazıya
dökme; `SES_STT=yerel`, varsayılan — ~600 MB RAM). ElevenLabs anahtarın
varsa `SES_STT=bulut` yeterlidir, `faster-whisper` gerekmez.

**VAD modeli (Silero, ~2 MB, MIT).** Depoda yoktur; bir kez indirilir
(`yazilim/` içinden):

```
curl -L -o ses/silero_vad.onnx \
  https://github.com/snakers4/silero-vad/raw/v6.2/src/silero_vad/data/silero_vad.onnx
shasum -a 256 ses/silero_vad.onnx
# beklenen: 1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3
```

Model yoksa dinleyici yine çalışır: açılışta indirme komutunu yazar,
"VAD'siz devam: enerji eşiği kullanılacak, söz kesme kapalı" der.

**Anahtarlar** yalnız ortamdan okunur; depoya hiçbir anahtar yazılmaz:

```
export ANTHROPIC_API_KEY=...      # ya da: ant auth login
export ELEVENLABS_API_KEY=...     # seçmeli
```

`python arac/anahtar_ekle.py` ElevenLabs anahtarını ekrana basmadan sorar,
doğrular ve `~/.zshrc`'ye `export` satırı olarak yazar (önce yedek alır).

**Yerel ses (TTS):** macOS'ta `say -v Yelda` (Sistem Ayarları → Erişilebilirlik
→ Sözlü İçerik → "Yelda"yı indir); Linux'ta kuruluysa `espeak-ng -v tr`.
Yalnız seçenektir: yoksa yedek cümle atlanır. mp3 çalma macOS'ta `afplay`,
Linux'ta `mpg123 -q` ister (ses düğümünün hoparlörü kullanılıyorsa gerekmez).

## Çalıştırma

`yazilim/` içinden:

```
.venv/bin/python -m ses.dinleyici --sohbet                      # bu makinenin mikrofonu + Claude
.venv/bin/python -m ses.dinleyici --kaynak ag --sohbet          # ses düğümüyle
.venv/bin/python -m ses.dinleyici --kaynak ag --sohbet --ev     # + ev komutları, müzik modu, bas-konuş
.venv/bin/python -m arac.prova                                  # ön-kontroller + dinleyici ön planda
.venv/bin/python -m sohbet.sesler                               # hazır cümleleri önbelleğe bas (ElevenLabs)
```

- `--kaynak ag`: mikrofon = ses düğümü (`ses-dugumu/cihaz.json`). Verilmezse
  bu makinenin mikrofonu.
- `--sohbet`: Claude katmanı. Verilmezse dinleyici yalnız komutları işler,
  kalan cümleler yazıya dökülüp kayda düşer.
- `--ev`: ev sunucusuna bağlanır (`EV_PORT`, varsayılan 8757). Sunucu
  kapalıysa cümle sessizce sohbete düşer.
- `arac.prova`: salt-okunur ön-kontroller (her satır ✅/⚠️/❌ + tek satır
  çözüm), sonra dinleyiciyi `--kaynak ag --sohbet --ev` ile ön planda başlatır.
  Hiçbir cihaza komut göndermez.
- Her giriş noktası (`ses.dinleyici`, `arac.prova`, `sohbet.sesler`,
  `ses.uret`, `ses.tur_kayit`, `ses.olcum`, `ses.onbellek_isit`,
  `arac/anahtar_ekle.py`, `ses-dugumu/baglanti_dene.py`) `--help` ile
  yalnız kullanımı yazar ve 0 ile çıkar: mikrofona, ses düğümüne, buluta,
  dosyalara dokunmaz. Bilinmeyen seçenek ya da yanlış değer (`--kaynak dugum`) 2 ile reddedilir; eskiden
  olduğu gibi sessizce bu makinenin mikrofonuna düşülmez.

**Mikrofon izni (macOS):** ilk çalıştırmada erişim istenir. Reddedildiyse
Sistem Ayarları → Gizlilik ve Güvenlik → Mikrofon'dan Terminal'e izin ver.

**Çıkış kodları (`python -m ses.dinleyici`):** `0` = kapatıldı (Ctrl+C /
SIGTERM) ya da kaynak bitti; `78` (EX_CONFIG) = ayar/anahtar eksik olduğu
için hiç başlayamadı (`cihaz.json` yok/bozuk, mikrofon yok, `SES_STT`/
`SES_TTS=bulut` ama `ELEVENLABS_API_KEY` yok, geçersiz motor adı, yerel STT
paketi kurulu değil) — kayıtta tek satır `baslayamadim, ayar eksik (cikis kodu
78): …`; `1` = beklenmeyen hata (traceback). Motor seçimi ve ElevenLabs anahtarı ses
düğümüne bağlanmadan ÖNCE denetlenir (düğüm tek dinleyicilidir).
`ANTHROPIC_API_KEY` denetlenmez: eksikse dinleyici başlar, her sohbet turu
hata verir. Geçici arızalar (ağ vb.) 78 değildir; systemd biriminde
`RestartPreventExitStatus=78` olmalıdır.

## Bir cümlenin yolu

```
ses düğümü ("Okay Nabu")  ya da  bu makinenin mikrofonu  ya da  telefon (bas-konuş)
        │
        ▼
konuşma sınırı: enerji eşiği + Silero VAD (+ arka plana uyarlanan eşik)
        │
        ▼
yazıya dökme: ElevenLabs Scribe (SES_STT=bulut) | faster-whisper (yerel)
        │  söz olmayan döküm süzgeci ("Nothing.", "ııı", "Okay Nabu" tekrarı)
        ▼
1. müzik modu komutu      "müzik modunu aç"              (--ev)
2. kendi ses komutu       "sesini değiştir", "sesini kıs" (ses/ses_komut.py)
3. ev komutu              "salonun ışığını kapat"        (--ev → ev/sunucu.py)
4. sohbet                 Claude + araçlar               (--sohbet)
        │                  ev_kontrol, hava_durumu, hafizaya_not,
        │                  bana_degil, oturumu_kapat
        ▼
ses: ElevenLabs (SES_TTS=bulut) | say / espeak-ng → ses düğümünün hoparlörü
```

- 1–3 LLM'siz, yerel ve anındadır; bulut sayacına girmez.
- Uyanma: varsayılan **cihaz** — düğüm kendi sözcüğünü ("Okay Nabu") duyunca
  ses akıtır, boştayken buluta hiçbir şey gitmez. `SES_UYANDIRMA=metin`:
  düğüm sürekli dinler, uyanma yazıdan ("Haaland") aranır (her ses yazıya
  döküldüğü için bulut maliyeti yüksektir). Bu makinenin mikrofonunda
  (`--sohbet` ile) uyanma da yazıdandır: cümleye "Haaland" ile başla — ilk
  ~2 sn'ye bakılır, uyanma değilse cümlenin kalanı yazıya dökülmeden atılır.
- Cevap soru işaretiyle biterse uyandırmasız bir devam turu açılır (üst üste
  en çok 2).
- Oturum (son ~20 tur) `SOHBET_ZAMANASIMI_SN` sessizlikten sonra kapanır;
  "görüşürüz" deyince `oturumu_kapat` hemen kapatır.

## Ses düğümü

Home Assistant Voice PE (ESP32-S3 + XMOS ses işlemcisi). Resmi yazılımın
üstüne `ses-dugumu/haaland-voice.yaml` ile ince bir katman eklenir: cihaz
adı, API şifrelemesi, Wi-Fi ve **"Sürekli Dinleme"** anahtarı. Bu anahtar
olmadan cihaz yalnız "Okay Nabu" ile çalışır; söz kesmeden ya da soruyla
biten cevaptan sonra uyandırmasız devam, müzik modu ve `SES_UYANDIRMA=metin`
çalışmaz.

1. ESPHome'u ayrı bir ortama kur (`pip install esphome`). Bu ortamın Python'u
   en az 3.12 olmalı: daha eskisinde pip hatasız eski bir ESPHome kurar ve
   derleme sonra "Your ESPHome version is too old" ile durur.
2. Resmi depoyu indir ve dosyaları yanına koy:

   ```
   git clone --branch 26.6.0 https://github.com/esphome/home-assistant-voice-pe.git
   cp yazilim/ses-dugumu/haaland-voice.yaml home-assistant-voice-pe/
   ```

3. Aynı klasöre `secrets.yaml` yaz (depoya girmez):

   ```yaml
   api_anahtari: "BURAYA_32_BAYT_BASE64"   # üret: python3 -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"
   wifi_ssid: "EvAgi"
   wifi_sifre: "wifi-sifresi"
   ```

4. Derle ve yükle: `cd home-assistant-voice-pe && esphome run haaland-voice.yaml`
   (ilk yükleme USB-C kablosuyla, sonrakiler Wi-Fi üzerinden). Cihazsız
   deneme: `esphome compile haaland-voice.yaml` yalnız derler. Resmi deponun
   `.gitignore`'u `secrets.yaml`'ı kapsamaz: o klasörde commit atma.
5. `yazilim/ses-dugumu/cihaz.json` yaz (depoya girmez):

   ```json
   {"adres": "192.168.1.50", "port": 6053, "anahtar": "secrets.yaml'daki api_anahtari"}
   ```

   Adres, cihazın evdeki IP'sidir (modemin cihaz listesinden; `.local` adı
   her ağda çözülmez, IP daha güvenlidir).
6. Dene: `.venv/bin/python ses-dugumu/baglanti_dene.py` — cihaz adını, ESPHome
   sürümünü ve varlıkları yazar; listede `surekli_dinleme` görünmelidir.

Notlar:
- Düğüm **tek dinleyicilidir**: aynı anda iki dinleyici bağlanırsa kavga
  ederler. `./haaland` ikinci kopya açmaz.
- Düğüm koparsa (`KOPUK_ESIK` üst üste boş okuma) bu makinenin mikrofonuna
  düşülür, söz kesme kapanır ve "kulaklığım koptu" denir — tek yönlü düşüş.
  Yalnız düğüme bu çalışmada en az bir kez bağlanıldıysa: hiç ulaşılamayan
  düğümde (yanlış adres, kapalı düğüm, yer tutucu `cihaz.json`) mikrofon
  açılmaz, kayda tek satır düşer (`ses dugumune bu calismada hic
  baglanilamadi — …`). `SES_MIKROFON_YEDEGI=0` düşüşü tamamen kapatır.
  Bu makinenin mikrofonu isteniyorsa açıkça `--kaynak mikrofon`.
  Mikrofon yoksa (mikrofonsuz sunucu) yeniden deneme üstel aralıklarla yapılır (5, 10, 20 …
  sn, en çok 10 dk).
- **Yeniden bağlanma** (`ses/ag_kaynak.py`, `_surdur`): canlı bağlantı
  koparsa (cihaz yeniden başladı, Wi-Fi düştü) kütüphanenin açık bildirimiyle
  (`APIClient.connect(on_stop=…)`) algılanır; 2, 4, 8 … en çok 60 sn aralıkla
  yeniden bağlanılır, her bağlantı yeni bir istemciyle baştan kurulur.
  Kayıtta `ses dugumu: yeniden baglandi`.
- **Söz kesme (barge-in)** yalnız `--kaynak ag` + VAD + bulut TTS +
  `SES_SOZ_KESME=1` ile açılır (varsayılan kapalı: canlı denemede düğüm
  kendi hoparlöründen çıkan sesi tam ayıklayamadı). Düğümün yankı iptali
  olmadan asistan kendi sesini kesme sanır; bu yüzden bilgisayar mikrofonunda
  hiç açılmaz.
- Cevaplar düğümün **kendi hoparlöründen** çalar (`ses/dugum_hoparlor.py`):
  düğüm mp3'ü dinleyicinin açtığı kısa ömürlü bir adresten çeker. Mikrofon
  düğümdeyken ses başka hoparlörden çıkarsa yankı iptali onu ayıklayamaz.

## Servisleri başlatma/durdurma (`./haaland`)

İki servisi (ev sunucusu + dinleyici) tek kısa komutla yönetir. Depo
kökünden yazılır:

```
./haaland baslat     # ikisini de başlatır; çalışan varsa dokunmaz, ikinci kopya açmaz
./haaland durdur     # ikisini de durdurur (önce dinleyici)
./haaland durum      # hangisi çalışıyor, ne zamandan beri, panelin adresi
./haaland yeniden    # durdurup yeniden başlatır (kod değişince, takılınca)
./haaland kayit      # servislerin son kayıt (log) satırları
./haaland demo       # sahte cihazlı panel önizlemesi, ön planda (http://127.0.0.1:8780)
```

Yalnız bir servis için sonuna adını yaz: `ev`, `dinleyici` (örnek:
`./haaland yeniden dinleyici`, `./haaland kayit dinleyici -n 80`). Yalnız ev
sunucusu kuruluysa `./haaland baslat ev` yaz: ad verilmeyen `baslat`
dinleyiciyi de dener ve ses düğümü ayarı yoksa onu başlatmadığını söyler.

- Ev sunucusu `EV_HOST=0.0.0.0` ile, yani **ev ağına açık ve parolasız**
  başlar (erişim düzeyleri: `ev/README.md`). Yalnız bu makineden açmak için
  `./haaland` yerine `python -m ev.sunucu` (varsayılan `127.0.0.1`).
- `durum`, ses düğümü ayarı (`ses-dugumu/cihaz.json`) olmayan ve çalışmayan
  dinleyiciyi arıza (❌) değil "kurulu değil" (ℹ️, isteğe bağlı ses
  eklentisi) diye gösterir.
- Dinleyici şu komutla başlar: `python -m ses.dinleyici --kaynak ag --sohbet
  --ev`, `SES_STT=bulut SES_TTS=bulut SOHBET_ZAMANASIMI_SN=90`. Yani bu yol
  ses düğümü ve ElevenLabs anahtarı ister; ikisi yoksa dinleyiciyi elle
  başlat (yukarıda).
- **Çift kopya olmaz.** Başlatmadan önce çalışan programlar taranır; elle
  başlatılmış bir servis de bulunur ve ikincisi başlatılmaz. `durum` iki
  kopya görürse yazar; `./haaland yeniden dinleyici` ikisini de kapatıp tek
  kopya açar.
- **Tarama bütün makineyi kapsar.** Kodun başka bir kopyasından (ikinci
  clone, worktree) çalışan servis de bulunur: `durum` onu bu kopya için
  "çalışıyor" saymaz, hangi klasörden çalıştığını yazar (⚠️).
  `durdur` ve `yeniden` o kopyanın servisini de durdurur (aynı port, aynı
  ses düğümü: ikisi birlikte çalışamaz).
- **Panel adresi** çalışan sunucunun gerçekten dinlediği porttan yazılır
  (elle `EV_PORT=8791` ile başlatılmışsa 8791); sunucu yalnız `127.0.0.1`'i
  dinliyorsa ev ağı adresi verilmez. Systemd kurulumunda port
  `/etc/haaland/ortam`'dan okunur; o dosya yalnız root'a açık olduğundan
  yetkisiz `durum` 8757'yi varsayar (`sudo ./haaland durum` doğrusunu yazar).
- **`yazilim/.venv` yoksa** `./haaland` bunu ve ortamın nasıl kurulacağını
  söyler. Sistemdeki `python3` 3.13+ ise onunla çalışır ama bunu bildirir:
  servis aracı yalnız standart kütüphane ister, ev sunucusu ve dinleyici
  paketleri ister.
- **Pencereyi kapatabilirsin.** Servisler terminalden bağımsız çalışır;
  bilgisayar yeniden başlayınca kendiliğinden açılmaz, ölen servis de
  kendiliğinden yeniden başlatılmaz (`durum` söyler).
- **Ön-kontrol:** dinleyicinin `ELEVENLABS_API_KEY`'i ortamdan, yoksa kabuk
  dosyalarındaki (`~/.zshrc`, `~/.bashrc` …) son `export
  ELEVENLABS_API_KEY=...` satırından okunur; ekrana ve kayda yazılmaz.
  Dinleyici için Claude girişi ve `cihaz.json`, ev sunucusu için evin cihaz
  kaydı (`ev/cihazlar.json`; yoksa `./haaland demo` önerilir) da başlatmadan
  önce kontrol edilir; eksik varsa tek cümleyle söylenir, servis
  başlatılmaz. `ev/gizli.json` şart değildir. `yeniden` bu kontrolü çalışan
  servisi kapatmadan **önce** yapar.
- **Hangi klasörden?** `./haaland` içinde durduğu klasördeki kodu çalıştırır.
  `cihaz.json`, `ev/cihazlar.json` ve `ev/gizli.json` git'e girmediği için
  yalnız kuruldukları kopyada vardır.
- **Kayıtlar ve durum dosyaları** depo dışında, yalnız sana açık bir
  klasörde: `HAALAND_DURUM_DIZINI` → `$XDG_STATE_HOME/haaland` →
  `~/.local/state/haaland/` (`ev.log`, `dinleyici.log`). Bir kayıt 1 MB'ı
  geçince bir sonraki başlatmada `.1` uzantısıyla kenara alınır.
- **Ayıklama kapalı başlar.** `SES_AYIKLA` yalnız `./haaland baslat
  --ayikla` ile açılır; `SES_AYIKLA_KAYIT` (duyulan her cümleyi wav olarak
  kaydeder) başlatıcıdan hiç açılmaz.
- **Linux'ta systemd.** `haaland-*.service` birimleri kuruluysa `./haaland`
  işi `systemctl`/`journalctl`'e devreder (`arac/servis_systemd.py`;
  zorlamak için `HAALAND_SYSTEMD=1`, kapatmak için `=0`; macOS'ta hiç
  seçilmez). Orada servisler açılışta başlar, ölünce yeniden başlar; `durum`
  ve `kayit` yetki istemez, `baslat`/`durdur`/`yeniden` `sudo` ister.
  Birim 5 dakikada 5'ten fazla başlatılırsa systemd onu durdurur
  (`start-limit-hit`); `durum` sıfırlama komutunu yazar (`sudo systemctl
  reset-failed haaland-ev.service`). `kur.sh` kendi yeniden başlatmasından
  önce sayacı sıfırlar. Birimler ve kurulum: `../kurulum/` (`kur.sh`).
- Kod: `arac/servis.py`, testler: `tests/test_arac_servis.py`.

## Sohbet katmanı (`sohbet/`)

Dinleyiciye Claude beyni ekler: komutlar hızlı yoldan (bedava, anında)
işlenir, geri kalanı Claude'a gider ve sesli cevaplanır.

| Dosya | Ne yapar |
|---|---|
| `beyin.py` | Claude çağrısı (anthropic SDK, streaming + araç kullanımı) |
| `oturum.py` | Tek sohbet oturumu: son ~20 tur, zaman aşımı |
| `hafiza.py` | İki katmanlı hafıza: tam arşiv (`arsiv/*.jsonl`) + çalışan hafıza (`hafiza.md`, en çok 4000 karakter) |
| `sayac.py` | Günlük bulut çağrı sayacı (STT + Claude) — maliyet freni |
| `sesler.py` | Hazır cümleler ("Efendim?", "beynim yorgun") — internet yokken de çalışır |
| `yurutucu.py` | Beyin + kesilebilir TTS + oturum yapıştırıcısı |
| `karakter.md` | Haaland'ın kişiliği (sistem istemi) — elle düzenlenir |

- **Kişiliği değiştirmek:** `karakter.md`'yi düzenle. Her soruda yeniden
  okunur; yeniden başlatma gerekmez. Araç adları koddakiyle aynı kalmalı.
- **Hafıza:** `hafiza.md` ve `arsiv/` kullanıcıya özeldir, depoya girmez.
  "Unutma, …" deyince `hafizaya_not` not düşer; oturum kapanınca konuşma
  özetlenip çalışan hafızaya katılır.
- **Araçlar:** `hafizaya_not`, `bana_degil` (TV'den gelen söz — sessiz kal),
  `oturumu_kapat` her zaman; `ev_kontrol` ve `hava_durumu` yalnız `--ev` ile
  (tanımları ev sunucusundan gelir, `ses/ev_koprusu.py`).
- **Maliyet freni:** `SOHBET_GUNLUK_SINIR` (varsayılan 300) aşılınca Haaland
  "bugün çok konuştuk" der ve bulut çağrısı yapmaz. Sayaç süreç içidir,
  yeniden başlatmada sıfırlanır.

## Ortam değişkenleri

| Değişken | Varsayılan | Ne yapar |
|---|---|---|
| `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` | — | Claude (ya da `ant auth login` profili) |
| `SOHBET_MODEL` | `claude-haiku-5-5` | Claude modeli (daha zeki, pahalı: `claude-opus-5-5`) |
| `SOHBET_GUNLUK_SINIR` | 300 | günlük STT + Claude çağrı sınırı |
| `SOHBET_ZAMANASIMI_SN` | 10 (`./haaland`: 90) | oturumun sessizlikte kapanma süresi (sn) |
| `ELEVENLABS_API_KEY` | — | bulut STT/TTS; yoksa yerel TTS, söz kesme kapalı |
| `SES_STT` | `yerel` | `bulut` = ElevenLabs Scribe, `yerel` = faster-whisper |
| `SES_STT_MODEL` | `small` | yerel faster-whisper modeli |
| `SES_STT_BULUT_MODEL` | (kodda) | başka bir Scribe sürümü |
| `SES_STT_KONUSMACI` | kapalı | `1` = konuşmacı seçimi (aşağıda) |
| `SES_ERKEN_DENEME` | kapalı | `1` = erken deneme (aşağıda; bulut STT + `--ev` ister) |
| `SES_TTS` | `yerel` | `bulut` = ElevenLabs, `yerel` = say / espeak-ng |
| `SES_TTS_SES` | listedeki varsayılan | ElevenLabs ses kimliği; açılışta sesle seçileni ezer |
| `SES_TTS_MODEL` / `SES_TTS_SOHBET_MODEL` | `eleven_v4_turbo` | onay / sohbet cümlelerinin modeli |
| `SES_UYANDIRMA` | `cihaz` | `metin` = düğüm sürekli dinler, "Haaland" yazıdan aranır |
| `SES_SOZ_KESME` | kapalı | `1` = söz kesme (yalnız ses düğümünde) |
| `SES_MIKROFON_YEDEGI` | açık | `0` = ses düğümü koparsa bu makinenin mikrofonuna hiç geçilmez (açıkken de yalnız bu çalışmada bağlanmış düğüm koparsa) |
| `SES_EFENDIM` | açık | `0` = "Efendim?" söylenmez, sessiz dinlemeye devam |
| `SES_UYARLAMALI_ESIK` | kapalı | `1` = arka plana uyarlanan eşik |
| `SES_DOKUM_SUZGECI` | açık | `0` = söz olmayan döküm süzgecini kapatır |
| `SES_UYANINCA_KIS` | kapalı | `1` = uyanınca TV / soundbar kısılır |
| `SES_KISMA_ORANI` / `SES_KISMA_BEKLEME_SN` | 0.35 / 6 | kısmanın oranı / geri gelme beklemesi |
| `SES_TV_SUSTUR` | kapalı | `1` = uyanınca TV sessize, oturum kapanınca aç |
| `SES_KONUS_PORT` | 8759 | bas-konuş loopback ucu; `0` = kapalı |
| `SES_TUR_KAYIT`, `SES_TUR_KAYIT_BITIS`, `SES_TUR_KAYIT_EN_COK`, `SES_TUR_KAYIT_EN_COK_MB`, `SES_TUR_KAYIT_KLASOR` | kapalı | süreli tur kaydı (aşağıda) |
| `SES_AYIKLA` / `SES_AYIKLA_KAYIT` | kapalı | ayrıntılı iz / her cümleyi wav kaydet |
| `MUZIK_MODU` | açık | `0` = müzik modu kurulmaz |
| `MUZIK_PORT` | 8758 | müzik kumandası (yalnız 127.0.0.1) |
| `MUZIK_LAMBALAR`, `MUZIK_TABAN`, `MUZIK_TAVAN`, `MUZIK_SESSIZ_ESIK`, `MUZIK_KANAL`, `MUZIK_KAYIT` | — | müzik modu ayarları (aşağıda) |
| `EV_PORT` | 8757 | ev sunucusunun portu |
| `HAALAND_DURUM_DIZINI` | `~/.local/state/haaland` | kayıt, pidfile, ses seçimi, tur kaydı |
| `HAALAND_SYSTEMD` | otomatik | `1`/`0` = `./haaland` systemd yolunu zorla / kapat |

## Sesini değiştirme ve ses düzeyi (sesle)

Uyandırdıktan sonra söylenir; LLM'siz, yerel ve anında (`ses/ses_komut.py`).

| Cümle | Ne olur |
|---|---|
| "sesini değiştir", "başka bir sesle konuş" | listedeki sıradaki sese geçer |
| "kadın sesiyle konuş" / "erkek sesiyle konuş" | o cinsiyetten sıradaki ses |
| "Füsun sesiyle konuş", "sesini Adil yap" | adıyla seçer |
| "hangi sesler var" | listeyi ve şu anki sesi söyler |
| "eski sesine dön" / "ilk sesine dön" | varsayılan ses (Ahmet) |
| "önceki sesine dön" | bir önceki ses |
| "sesini kıs" / "sesini aç" | ses düğümünün hoparlörü bir adım (%15) |
| "sesini yüzde 40 yap" | ses düğümünün hoparlörü o düzeye |

- **Sesler:** `ses/sesler.json` — ElevenLabs ses kütüphanesinden ana dili
  Türkçe 8 ses (Ahmet, Füsun, Adem, Adil, Erim, Ümit, Akif, Ogün) + Türkçeyi
  aksanlı konuşan 5 hazır ses (Sara, Alis, Cesika, Corc, Brayn). Kimlikler
  sır değildir. Kütüphane sesleri ücretsiz planda API'den çalışmayabilir;
  o durumda listeden bir hazır ses seç ya da `SES_TTS_SES` ver. Liste elle
  düzenlenir (`soylenis`: yazıya dökülen cümlede aranan yazımlar).
- **Kalıcı:** seçim durum klasöründe `ses_secimi.json`'a yazılır; dinleyici
  yeniden başlayınca aynı sesle açılır. `SES_TTS_SES` verilmişse açılışta
  **o kazanır**.
- Değişince yeni sesle "Tamam, artık böyle konuşuyorum. Bu, Füsun." der. Yeni
  ses üretilemezse (kütüphane sesi, kota) seçim geri alınır. Hazır
  cümlelerin önbelleği (`ses/onay_onbellek/`) ses başına ayrıdır.
- **Televizyonla çakışma kuralı:** cümlede bir cihaz adı/türü (televizyon,
  tv, soundbar, hoparlör, müzik, film… ya da ev sunucusundaki bir cihaz adı),
  "onun/bunun/şunun" veya "X'in sesini" kalıbı geçiyorsa cümle asistanın
  değildir: "televizyonun sesini kıs" ev komutu olarak kalır. Çıplak "sesi kıs
  / sesi aç / sesi 15 yap" TV/soundbar'a gider; "yüzde" demeden sayılı cümle
  ("sesini 15 yap") de TV/soundbar'dır. Öznesiz "sesi**ni** kıs / sesi**ni**
  aç / sesi**ni** yüzde 40 yap" asistanın kendi sesidir. "sesini kapat"
  bilerek ele alınmaz (TV'yi sessize alır). Komut fiili cümlenin sonunda
  olmalıdır ("sesini kısar mısın" olur; "sesini mi kıstın" sohbettir).
- Ses düzeyi yalnız ses düğümünün hoparlörüyle çalışır (`--kaynak ag`);
  yoksa "Sesimin düzeyini şu an ayarlayamıyorum" der.

## Telefondan bas-konuş

Ev sunucusunun `POST /konus` ucu (erişim + WAV denetimi, `ev/konus.py`)
sesi dinleyicinin loopback ucuna (`127.0.0.1:SES_KONUS_PORT`, varsayılan
8759) iletir (`ses/telefon.py`). Söz, ses düğümündeki cümleyle **aynı
sıradan** geçer, aynı oturumu paylaşır; cevap düğümden değil telefondan
çalar. Tur dinleyicinin ana döngüsünde koşar: düğümde tur sürerken telefon
"meşgul" (409) alır. `--ev` ister.

## Müzik modu (ışıklar müziğe uyar)

`--ev` ile çalışan dinleyicide hazırdır. "Haaland … **müzik modunu aç**" →
ses düğümü sürekli dinlemeye geçer, ev kaydındaki ışıklar (WiZ, Yeelight,
Hue) müziğe göre renk ve parlaklık değiştirir (tekno → canlı renkler +
vuruş nabzı; romantik → mum ışığı tonları, yavaş akış). Ses yalnız yerelde
çözümlenir (`ses/muzik_analiz.py`, `ses/muzik_sef.py`): mod açıkken
yazıya dökme ve sohbet **çalışmaz**, bulut sayacına dokunulmaz. Kapanınca
lambalar eski hâline döner. ⚠️ Gerçek lamba ve düğümle henüz denenmedi.

Kapatma (konuşma tanımaya bağlı değil): uyandırma sözcüğünü söyle **ya da**
düğümün orta düğmesine bas **ya da**

```
.venv/bin/python -m arac.muzik_kumanda kapat        # aç / stil enerjik|sakin|notr|otomatik / durum
.venv/bin/python -m arac.muzik_kumanda geri-yukle   # dinleyici çöktüyse lambaları eski hâline döndür
```

Oda 15 sn susarsa sakin sabit ışığa geçer, 5 dk susarsa mod kendiliğinden
biter.

**Kuru prova (lambasız, sessiz):** bir ses dosyasında ışıklar ne yapardı?

```
.venv/bin/python -m arac.muzik_prova sarki.wav --html /tmp/muzik.html   # sonra tarayıcıda aç
.venv/bin/python -m arac.muzik_prova sarki.wav --oda --saniye           # odadaki mikrofon gibi + saniye saniye döküm
.venv/bin/python -m arac.muzik_prova --ornek tekno                      # sentetik örnek (tekno, romantik, pop, konusma...)
```

WAV gerekir (mp3 için: `ffmpeg -i sarki.mp3 -ac 1 -ar 16000 sarki.wav`).

Ayarlar: `MUZIK_MODU=0` (kapat); `MUZIK_LAMBALAR=a,b` (yalnız bu cihaz
kimlikleri — ilk denemede tek lamba önerilir; bir lambayı hep dışarıda
tutmak için ev kaydında `"muzik": false`); `MUZIK_TABAN` / `MUZIK_TAVAN`
(parlaklık sınırı, 15–100); `MUZIK_SESSIZ_ESIK` (gerçek düğümde
ayarlanmalı); `MUZIK_KANAL=0|1` (düğümün mikrofon kanalı);
`MUZIK_KAYIT=<klasör>` (ham sesi WAV yazar; provayla incelenir);
`MUZIK_PORT` (kumanda, varsayılan 8758, yalnız 127.0.0.1);
`MUZIK_YEELIGHT_MUZIK=0` / `MUZIK_YEELIGHT_KOMUT=ayri` (Yeelight sorun
çıkarırsa).

## Tur süresi (`zaman:`), "Okey", önbellek ısıtma

- **`zaman:` satırı:** yazıya dökülen her cümlede `duydum:`dan sonra kayda
  tek satır düşer, örn. `zaman: stt 0.62 sn | yol ev | ev 0.41 sn | soz 0.95
  sn`. Akış değişmez, yalnız süreler yazılır. `stt`: yazıya dökme (erken
  denemeyle biten turda denemenin süresi); `yol`: cümleyi işleyen katman
  (`muzik`, `ses`, `ev`, `sohbet`; `-` = yönlendirilmedi: boş döküm,
  süzgece takıldı ya da uyanma bekleniyor; `yok` = hiçbir katman eşleşmedi;
  `hata` = yönlendirme hata verdi); `ev` / `ev-yok`: ev sunucusu çağrısı
  (eşleşti / eşleşmedi; cihaz eylemi bu çağrının içinde biter); `soz`:
  cevabın söylenmesi (ses düğümünde önbellek ya da TTS + çalma bitene dek,
  telefonda yalnız ses üretimi); `yonlendirme`: sıranın toplam süresi (ev
  yolunda ve telefonun sohbet turunda yazılmaz); `claude arkada`: Claude'un
  cevabı arka planda sürer, süresi satırda yoktur. Telefon turunda Claude
  beklenir: süresi `claude` alanındadır, satır `| telefon` ile biter. Günlük
  sınır dolu olduğu için yazıya dökme yapılmadıysa satır da yazılmaz.
- **"Okey":** ev sunucusunun cevabı "tamam" ile başlıyorsa söylenirken bu
  kelime "Okey" olur (`tamam — ama X cevap vermedi` → `Okey, ama X cevap
  vermedi`). Yalnız baştaki tam kelime değişir: `tamamlandı`, `tamamen` ve
  cümle içindeki "tamam" aynen kalır. Sunucunun metni değişmez (panel onu
  gösterir); bas-konuşta telefonda görünen yazı söylenenle aynıdır
  ("Okey"). Kendi ses komutlarının cevapları ("Tamam, sesimi kıstım.")
  değişmez; sohbet karakterinde (`sohbet/karakter.md`) Claude'a verilen
  onay örneği de "Okey."dir.
- **Önbellek ısıtma** (`ses/onbellek_isit.py`): onay cümlelerinin mp3'ü ilk
  söyleyişte üretilip `ses/onay_onbellek/`e yazılır. Araç bunu önceden,
  hiçbir şey çalmadan yapar; dosya zaten varsa buluta gitmez:

  ```
  .venv/bin/python -m ses.onbellek_isit "Okey" ["başka cümle" ...]
  ```

  Dosya adı dinleyicinin kullandığı anahtardan gelir: ses seçimi
  (`SES_TTS_SES`, yoksa durum klasöründeki `ses_secimi.json`), model
  (`SES_TTS_MODEL`) ve cümle. Bu yüzden araç dinleyiciyle aynı ortamda
  çalışmalıdır; başka bir durum klasörüyle çalışırsa başka sesin dosyası
  üretilir (zararsız, yalnız kullanılmaz). `ELEVENLABS_API_KEY` ister,
  yoksa 78 ile çıkar; `0` = hepsi hazır, `1` = bir cümle üretilemedi, `2` =
  kullanım hatası. `./haaland` ile çalışan dinleyici için komutu `yazilim/`
  klasöründe, anahtarın tanımlı olduğu kabukta çalıştır. Systemd
  kurulumunda `kurulum/arac.sh` bulut anahtarlarını araca vermez; araç
  servisin ortamıyla şöyle çalışır (⚠️ bu komut henüz denenmedi):

  ```
  sudo systemd-run --quiet --wait --pipe --uid=haaland --gid=haaland \
    -p EnvironmentFile=/etc/haaland/ortam \
    -p WorkingDirectory=/opt/haaland/app/yazilim \
    -E HOME=/var/lib/haaland -E XDG_STATE_HOME=/var/lib/haaland/.local/state \
    -E PYTHONDONTWRITEBYTECODE=1 \
    /opt/haaland/app/yazilim/.venv/bin/python -m ses.onbellek_isit "Okey"
  ```

## Gürültüye dayanıklılık (cihaz uyandırması turu)

- **Arka plan ölçümü + uyarlanan eşik** (`ses/gurultu.py`): düğüm uyandıktan
  sonra, sen konuşmaya başlamadan önceki sesin seviyesi o turun arka plan
  tabanıdır; her tur kapanınca kayda yazılır. Uyarlama varsayılan olarak
  **kapalıdır** (yalnız ölçer); `SES_UYARLAMALI_ESIK=1` ile açılır (systemd
  birimi `kurulum/haaland-dinleyici.service` açık getirir). Açıkken
  taban yüksekse (klima, hava temizleyici) "konuşma" sayılacak seviye
  yükselir ve sen susunca cümle daha çabuk kapanır; sakin odada davranış
  birebir aynıdır. TV'deki konuşmayı ya da müziği senin sesinden ayırmaz.
  Risk: gürültülü odada ilk kelimesi yüksek, devamı kısık söylenen cümle
  erken kesilebilir.
- **Tur içi taban:** arka planda konuşma / müzik varken (video, TV)
  algılayıcı ona da "konuşma" dediği için konuşma öncesi ölçüm oluşmaz, cümle
  8 sn üst sınırına kadar açık kalabilir. O durumda taban, turun başındaki
  zayıf parçalardan ölçülür (ilk güçlü parçadan önce gelenler, en az 2
  parça); kayıtta `arka plan (tur ici): taban …` yazar. Ölçüm (gerçek kayıt,
  müzik + TV açık, 4 komut): söz bittikten 0,6–1,0 sn sonra kapattı (eski:
  5,4–6,1 sn), 7 komutun hiçbirinde söz kesmedi. Çözmedikleri: uyanınca hemen
  yüksek sesle başlarsan tur eskisi gibi uzar; arka plan senin sesin kadar
  yüksekse tur uzar, senden yüksekse tur sen bitirmeden kapanabilir.
  `SES_UYARLAMALI_ESIK=0` iki uyarlamayı birlikte kapatır.
- **Konuşmacı seçimi** (`SES_STT_KONUSMACI=1`, `ses/stt.py`; varsayılan
  kapalı, systemd birimi açık getirir): arka planda konuşmalı yayın varken
  döküme yayının sözleri de karışır. Aynı tek Scribe isteğine `diarize=true`
  eklenir; mikrofona en güçlü gelen konuşmacının en güçlü bloğu alınır (ikinci
  istek yok). Tek konuşmacı çıkarsa ya da yanıt eksikse metne dokunulmaz.
  Ölçüm (gerçek kayıtlar): konuşmalı yayında yalnız-komut döküm 12/15 (eski
  0/15); sakin odada bozulma yok. Sınır: yayın senden güçlü gelirse seçim
  yayına gider.
- **Erken deneme** (`SES_ERKEN_DENEME=1`; varsayılan kapalı, systemd birimi
  de açmaz: `/etc/haaland/ortam`'a `SES_ERKEN_DENEME=1`; bulut STT ve `--ev`
  ister): arka plan senin sesin kadar yüksekken (TV, yayın) sessizlik
  gelmez, cümle 8 sn üst sınırına dayanır. Açıkken ses düğümü turunda
  konuşma +3,0 / +4,5 / +6,0 sn'yi geçince o ana kadarki ses arka planda
  yazıya dökülür (ana döngü beklemez). Metnin son sözcüğü parçanın
  sonundan en az 0,6 sn önce bitmişse, söz olmayan döküm süzgecine
  takılmadıysa ve ev sunucusunun kural tabanlı hızlı yolu metni
  eşleştiriyorsa (`POST /komut/dene`: kuru koşu, hiçbir şey çalıştırmaz;
  bu yolu bilmeyen eski ev sunucusu 404 verir, "hayır" sayılır) tur o
  metinle biter, ikinci STT yapılmaz. Eşleşmeyen deneme metni hiçbir yere
  gitmez, sohbete (Claude) erken gidilmez; tur her zamanki gibi sürer.
  Eşleşen metin ise her cümle gibi yönlendirilir: asıl `POST /komut` o an
  başarısız olursa (zaman aşımı, sunucu hatası) eşleşmeyen her cümle gibi
  sohbete düşer.
  Bulut STT gerekir çünkü sözcük zamanlarını yalnız o verir; yerel
  faster-whisper'la kip kapalı kalır (açılışta kayda nedeni yazılır).
  Denemenin STT isteği 5 sn'de vazgeçer (cümle sonu dökümü 30 sn bekler).
  Her denemenin sonucu kayda bir `erken deneme: …` satırı yazar. Bedel: 3
  sn'yi aşan konuşmada an başına en çok bir ek STT çağrısı (günlük sayaca
  girer; sınır doluysa deneme yapılmaz). Risk: uydurma metin, boşluk ve
  eşleşme üçü birden tutarsa yanlış komut çalışabilir; 3 sn'den uzun bir
  komutun ilk kısmı tek başına geçerli bir komutsa boşluk korur, ama
  garanti değil.
- **"Efendim?" sessiz** (`SES_EFENDIM=0`; varsayılan sesli, systemd birimi sessiz
  getirir): düğüm uyandıktan sonra 2,5 sn susarsan ya da duyulan cümle "bana
  söylenmedi" sayılırsa "Efendim?" söylenmez; dinleme aynı sürelerle sessizce
  sürer. Neden: konuşmalı yayın varken her rette "Efendim?" gelir; ayrıca
  düğüm kendi sesinden sonra mikrofon kazancını düşürür, hemen ardından gelen
  söz kısık kalır.
- **Söz olmayan döküm süzgeci** (`ses/dokum_suzgeci.py`): yazıya dökücünün
  tıkırtıdan uydurduğu kelime ("Nothing."), dolgu sesi ("ııı") ya da
  uyandırma sözcüğünün tekrarı ("Okay Nabu. Okay Nabu.") Claude'a gitmez;
  tur dinlemeye devam eder. Tek kelimelik gerçek komutlar ("Kapat.")
  elenmez. Kapatma: `SES_DOKUM_SUZGECI=0`.
- Her tur kapanınca kayda `seviyeler: …` ve `arka plan: taban … (uyarlama
  kapalı; açık olsaydı başlangıç …, devam …)` satırları düşer — uyarlamayı
  açmadan önce etkisini buradan görebilirsin.
- **Ölçüm düzeneği** (cihazsız, sentetik; gerçek `Dinleyici` koşar):

  ```
  .venv/bin/python -m ses.olcum     # 15 senaryo; kipler: eski / yeni / uyarlamali
  ```

  Sütunlar: `bas_hata_sn` (cümle başı hatası), `bit_gecikme_sn` (sen
  sustuktan cümlenin yazıya gönderilmesine kadar; ideal 0,75),
  `kirpilan_sn` (yazıya gitmeyen söz), `fazla_sn` (yazıya giden söz-dışı
  ses), `sinir` (8 sn üst sınırına takılma), `stt_cagri`, `beyne_giden`,
  `efendim`. Silero VAD ve STT burada sahtedir.

## Uyanınca TV / soundbar kısma

"Okay Nabu" duyulunca soundbar'ın ve TV'nin sesi **kısılır** (sessize
alınmaz), iş bitince eski düzeyine döner (`ses/ev_koprusu.py`,
`UyanincaKisici`). Amaç: sen konuşurken TV / müzik sesi mikrofona daha az
karışsın. Varsayılan kapalı; `SES_UYANINCA_KIS=1` ile açılır. `--sohbet
--ev` ister.

⚠️ **Ses soundbar'dan (HDMI ARC) çıkıyorsa TV'yi kısmak duyulan sesi
kısmaz.** Ölçülen (LG webOS TV + Cast soundbar):

| Komut | Soundbar'dan çıkan TV sesine etkisi |
|---|---|
| TV `ses` (webOS `set_volume`, kısmanın kullandığı) | **yok** — yalnız TV'nin sayacı değişir |
| TV `ses_eksi` / `ses_arti` (kumanda tuşu, tek adım) | var — soundbar adım adım iner, ama büyük düşüş için çok basış gerekir, geç kalır |
| TV `sessiz` | var — ses kesilir (~0,5 sn) |
| soundbar `ses` (Cast) | yok — yazılan değer tutmaz |
| soundbar `sessiz` (Cast) | yok — soundbar "sessiz" bildirir ama TV sesi sürer |

Yani böyle bir kurulumda çabuk çalışan tek yol TV'yi sessize almaktır
(`SES_TV_SUSTUR=1`). Kısma yalnız ses TV'nin kendi hoparlöründen çıkıyorsa
işe yarar.

- **Ne kadar:** hedef = şimdiki ses × `SES_KISMA_ORANI` (varsayılan 0.35, en
  az 1): 25 → 9. Cihaz kapalıysa, sessizdeyse, ses okunamıyorsa ya da zaten
  çok kısıksa dokunulmaz.
- **Ne zaman geri gelir** (hangisi önce olursa): asistan cevabını bitirdikten
  (ya da tur cevapsız kapandıktan) `SES_KISMA_BEKLEME_SN` (varsayılan 6)
  saniye sonra, sen o sürede yeniden konuşmaya başlamadıysan; oturum
  kapanınca; dinleyici kapanırken (SIGTERM dahil).
- **Geri almada dokunmadığı durumlar:** ses bizim kıstığımız değerde değilse
  (kumandayla / panelden değiştirdin), cihaz kapandıysa ya da sessizdeyse,
  kısıkken o cihaz için ses / sessiz / kapat dediysen.
- **Sıra:** önce soundbar, sonra TV kısılır; geri alma tersten.
- **Kayıtta:** açılışta `uyaninca kisma: ACIK (…)`; her uyanmada `kisma:
  soundbar 25 -> 9`; geri alınca `kisma geri: soundbar 9 -> 25` ya da `kisma
  geri alinmadi: …`.
- `SES_TV_SUSTUR=1` ile ikisi birden verilirse kısma kazanır (açılışta tek
  satır uyarı).
- Bilinenler: dinleyici elektrik kesintisi / SIGKILL ile ölürse ses kısık
  kalır.

## Süreli tur kaydı (ses ayırma ölçümü için)

Ses ayırma yöntemlerini gerçek sesle ölçebilmek için yalnız **uyanma → o
turun kapanışı** arasındaki sesi iki kanallı kaydeder (`ses/tur_kayit.py`).
Bu, evin içinde bir mikrofon kaydıdır: **kendiliğinden açılmaz, kendiliğinden
biter.** Varsayılan kapalıdır.

- **Açmak:** `SES_TUR_KAYIT=1` ve `SES_TUR_KAYIT_BITIS=<ISO tarih-saat>`
  birlikte (bitiş zorunlu; geçmişte, okunamaz ya da 31 günden uzaksa kayıt
  YOK; saat dilimi yazılmazsa yerel saat). Sınırlar: `SES_TUR_KAYIT_EN_COK`
  (tur, varsayılan 200), `SES_TUR_KAYIT_EN_COK_MB` (toplam, varsayılan 300).
  Bitiş gelince ya da sınır dolunca kayıt durur, kayda tek satır düşer.
- **Ne kaydeder:** düğüm uyandığı andan dinleyici turu kapatana kadar (tur
  başına en çok 20 sn). Bunun dışında hiçbir ses diske yazılmaz. Tur başına
  üç dosya: `…-tur.wav` (16 kHz, stereo: sol = kanal 0, sağ = kanal 1; kanal 1
  gelmezse mono), `…-stt.wav` (STT'ye giden cümle), `….json` (seviyeler,
  eşikler, döküm, sonuç).
- **Nerede:** `SES_TUR_KAYIT_KLASOR`; varsayılan durum klasöründe
  `tur-kayit/` (klasör 0700, dosyalar 0600).
- **Bakmak / silmek:** `.venv/bin/python -m ses.tur_kayit durum` ve `… sil`
  (`--klasor YOL` ile başka klasör).
- Kaydın hiçbir hatası konuşmayı etkilemez. Yalnız ses düğümü kaynağında
  çalışır. ⚠️ Gerçek cihazla doğrulanmadı.

## Türkçeye özgü olanlar

Başka bir dile uyarlarken dokunulacak yerler:

- `ses/komut.py` — `_TR_INDIR` (İ/ı/ş/ğ… → ASCII) ve kelimelere ayırma;
  uyanma, ses komutu, müzik komutu ve süzgeç bunu kullanır.
- `ses/dinleyici.py` — `WAKE_VARYANTLARI` ("Haaland"ın yazıya dökülme
  biçimleri) ve sabit Türkçe cümleler; `ev_cevabi_soylenecek` (`_TAMAM_*`:
  ev cevabının başındaki "tamam" söylenirken "Okey" olur — sunucunun
  cevapları çevrilirse bu eşleşme sessizce tutmaz).
- `ses/ses_komut.py`, `ses/muzik_modu.py` — Türkçe komut kalıpları ("sesini
  kıs", "müzik modunu aç").
- `ses/stt.py` — Scribe'a giden dil ve komut sözcükleri ipucu
  (`komut_terimleriyle`).
- `ses/dokum_suzgeci.py` — dolgu sesleri ("ııı", "hı").
- `ses/sesler.json` — ses listesi ve söylenişleri; `sohbet/sesler.py` —
  hazır cümleler; `sohbet/karakter.md` — kişilik ve kurallar.
- Yerel TTS: `say -v Yelda` / `espeak-ng -v tr`.

## Dosyalar

| Yol | Ne yapar |
|---|---|
| `ses/dinleyici.py` | ana döngü: kaynak → konuşma sınırı → STT → sıra → TTS |
| `ses/ag_kaynak.py` | ses düğümü kaynağı (aioesphomeapi), yeniden bağlanma |
| `ses/dugum_hoparlor.py` | cevabı düğümün kendi hoparlöründen çalar |
| `ses/stt.py`, `ses/tts.py` | yazıya dökme / ses üretme motorları |
| `ses/vad.py` | Silero VAD sarmalayıcı (model ayrıca indirilir) |
| `ses/gurultu.py`, `ses/dokum_suzgeci.py`, `ses/olcum.py` | gürültüye dayanıklılık + ölçüm düzeneği |
| `ses/ses_komut.py`, `ses/ses_secimi.py`, `ses/sesler.json` | kendi sesi ve ses düzeyi |
| `ses/ev_koprusu.py` | ev sunucusuna köprü, `ev_kontrol` / `hava_durumu` araçları, uyanınca kısma |
| `ses/telefon.py` | bas-konuş loopback ucu |
| `ses/muzik_modu.py`, `ses/muzik_analiz.py`, `ses/muzik_sef.py` | müzik modu |
| `ses/tur_kayit.py` | süreli tur kaydı |
| `ses/uret.py` | bir cümleyi ElevenLabs'te mp3'e çevirir (medya aracı) |
| `ses/onbellek_isit.py` | onay cümlelerinin önbelleğini çalmadan ısıtır (yukarıda, "Önbellek ısıtma") |
| `ses/komut.py`, `ses/hatalar.py` | Türkçe metin yardımcıları, ortak hata sınıfları |
| `sohbet/` | Claude katmanı (yukarıda) |
| `arac/servis.py`, `arac/servis_systemd.py` | `./haaland` başlatıcısı |
| `arac/prova.py` | ön-kontroller + dinleyici ön planda |
| `arac/anahtar_ekle.py` | ElevenLabs anahtarını ekrana basmadan kabuk dosyasına yazar |
| `arac/muzik_kumanda.py`, `arac/muzik_prova.py`, `arac/muzik_sentetik.py` | müzik modu araçları |
| `ses-dugumu/haaland-voice.yaml` | ses düğümü ESPHome katmanı |
| `ses-dugumu/baglanti_dene.py` | ses düğümü bağlantı denemesi |

Depoya girmeyen, çalışırken oluşan dosyalar: `ses-dugumu/cihaz.json`,
`ses-dugumu/secrets.yaml`, `ses/silero_vad.onnx`, `ses/onay_onbellek/`,
`sohbet/hafiza.md`, `sohbet/arsiv/` (bkz. `.gitignore`).

## Testler

```
cd yazilim
.venv/bin/python -m pytest tests -q
```

Üç bağımlılık dosyası da kurulu olmalı (`requirements-ses.txt` +
`requirements-test.txt`; yukarıda "Kurulum"). Testler hiçbir cihaza, buluta
ya da ağa çıkmaz: ses düğümü, STT, TTS, Claude ve ev sunucusu sahteleriyle
sınanır. `tests/test_kurulum.py` `../kurulum/`, `Dockerfile`, `compose.yaml`,
CI ve bağımlılık dosyalarının birbiriyle tutarlılığını denetler (bir şey
kurmaz).
