# Glossary: Turkish in the code

Haaland's identifiers, comments, HTTP routes and JSON keys are Turkish,
written in ASCII (`surucu`, not `sürücü`; `isik`, not `ışık`). Text shown to
people uses the full Turkish letters. This page translates the words a
reader of the code meets most, grouped by where they appear. It is not a
dictionary of everything.

Three habits of the code help when a word is not listed:

- Turkish adds suffixes. `cihaz` is device, `cihazlar` devices (`-lar`,
  `-ler` = plural), `cihazin` the device's, `cihaza` to the device,
  `cihazda` on the device. Look up the stem.
- A noun pair puts the owner first: `oda_adi` is "room name", `ev_agi` is
  "home network", `durum_dosyasi` is "state file".
- Many names are verb stems used as commands: `oku` (read), `yaz` (write),
  `gonder` (send).

Words with two meanings are marked.

## Contents

- [Directories and packages](#directories-and-packages)
- [Home server modules](#home-server-modules)
- [Command-line tools](#command-line-tools)
- [Voice add-on modules](#voice-add-on-modules)
- [Install scripts and launcher](#install-scripts-and-launcher)
- [HTTP routes](#http-routes)
- [Keys of the user data files](#keys-of-the-user-data-files)
- [Device types](#device-types)
- [Action names](#action-names)
- [Routine keys](#routine-keys)
- [State and answer keys](#state-and-answer-keys)
- [Health and home-network states](#health-and-home-network-states)
- [Access levels](#access-levels)
- [Common verbs in function names](#common-verbs-in-function-names)
- [Common nouns and adjectives in names](#common-nouns-and-adjectives-in-names)
- [Messages you will see](#messages-you-will-see)

## Directories and packages

| Turkish | English | Where |
|---|---|---|
| `ev` | home, house | the `ev/` package; `EV_*` settings |
| `yazilim` | software | `yazilim/`: the voice add-on and the service launcher code |
| `kurulum` | installation | `kurulum/`: install scripts and systemd units |
| `suruculer` | drivers | `ev/suruculer/` |
| `arac` | tool; also vehicle, means | `ev/arac/` (device tools), `yazilim/arac/` (service code) |
| `ses` | voice, sound; also volume | `yazilim/ses/`; action `ses` in `ev/suruculer/cast.py` |
| `sohbet` | chat, conversation | `yazilim/sohbet/` |
| `ses-dugumu` | voice node (the satellite) | `yazilim/ses-dugumu/` |
| `sahte` | fake | `ev/tests/hc_sahte.py`, `ev/tests/dreame_sahte.py` |
| `ornek` | example | `ev/cihazlar.ornek.json` and the other `*.ornek.*` files |

## Home server modules

| Turkish | English | Where |
|---|---|---|
| `sunucu` | server | `ev/sunucu.py` |
| `surucu` | driver | `ev/surucu.py`; record key `surucu` in `ev/kayit.py` |
| `kayit` | registry; also record, log | `ev/kayit.py` loads the registry; `./haaland kayit` shows logs (`yazilim/arac/servis.py`) |
| `rutin` | routine | `ev/rutin.py` |
| `zamanlayici` | scheduler, timer | `ev/zamanlayici.py` |
| `saglik` | health | `ev/saglik.py`; driver method `saglik()` in `ev/surucu.py` |
| `onarim`, `onar` | repair (noun), repair (verb) | `ev/onarim.py`, `ev/arac/onar.py` |
| `ag` | network | `ev/ag.py` |
| `evagi`, `ev_agi` | home network | `ev/evagi.py` |
| `erisim` | access | `ev/erisim.py` |
| `kroki` | sketch: a room's floor plan | `ev/kroki.py` |
| `komut` | command | `ev/komut_ev.py`: the text-command grammar |
| `hava` | weather; also air | `ev/hava.py` |
| `kamera` | camera | `ev/kamera.py` |
| `kimlik` | id, identity | `ev/kimlik.py`; `/durum/<kimlik>` in `ev/sunucu.py` |
| `konus`, `soz` | talk, speech (an utterance) | `ev/konus.py` (push-to-talk audio), `ev/soz.py` (push-to-talk text) |
| `gunes`, `kapanma` | sun (sunrise and sunset), switching off (the sleep timer) | `ev/gunes.py`, `ev/kapanma.py` |
| `yerel`, `bulut` | local, cloud | `ev/suruculer/kahve_yerel.py`, `ev/xiaomi_bulut.py`; values of `SES_STT` |

## Command-line tools

Run as `python -m ev.arac.<name>`.

| Turkish | English | Where |
|---|---|---|
| `kesfet` | discover | `ev/arac/kesfet.py`: scans the LAN for devices |
| `esle`, `giris`, `dokum` | pair, log in, dump | `ev/arac/hue_esle.py`, `ev/arac/dreame_giris.py`, `ev/arac/dreame_dokum.py` |
| `kroki_ciz` | draw floor plan (`ciz` = draw) | `ev/arac/kroki_ciz.py` |
| `liste`, `ekle`, `kaldir` | list, add, remove | subcommands of `ev/arac/erisim.py` |
| `--ev-agi-ogren` | learn the home network | option of `ev/arac/onar.py` |

## Voice add-on modules

| Turkish | English | Where |
|---|---|---|
| `dinleyici` | listener | `yazilim/ses/dinleyici.py`, `kurulum/haaland-dinleyici.service` |
| `ev_koprusu` | home bridge (`kopru` = bridge) | `yazilim/ses/ev_koprusu.py`: the listener's client of the home server |
| `ses_komut` | voice command (about the assistant's own voice) | `yazilim/ses/ses_komut.py` |
| `muzik_modu` | music mode | `yazilim/ses/muzik_modu.py` |
| `kaynak` | source; also TV input | `--kaynak ag` in `yazilim/ses/dinleyici.py`; action `kaynak` in `ev/suruculer/webos.py` |
| `beyin` | brain (the Claude client) | `yazilim/sohbet/beyin.py` |
| `karakter` | character (the persona) | `yazilim/sohbet/karakter.md` |
| `oturum` | session | `yazilim/sohbet/oturum.py`; secret `dreame_oturum` in `ev/suruculer/dreame.py` |
| `uyandirma` | waking (wake word) | `SES_UYANDIRMA` in `yazilim/ses/dinleyici.py` |

## Install scripts and launcher

| Turkish | English | Where |
|---|---|---|
| `kur`, `guncelle`, `kaldir` | install (set up), update, uninstall (remove) | `kurulum/kur.sh`, `kurulum/guncelle.sh`, `kurulum/kaldir.sh` |
| `ortam` | environment | `kurulum/ortam.ornek`, installed as `/etc/haaland/ortam` |
| `--kontrol` | check (preflight) | option of `kurulum/kur.sh` |
| `--cek` | pull | option of `kurulum/guncelle.sh` |
| `yedek` | backup | `kurulum/ortak.sh`; `rutinler.json.yedek` in `ev/rutin.py` |
| `baslat`, `durdur`, `yeniden` | start, stop, again (restart) | `./haaland` verbs in `yazilim/arac/servis.py` |
| `durum` | status; also state | `./haaland durum` in `yazilim/arac/servis.py`; see [State and answer keys](#state-and-answer-keys) |

## HTTP routes

All are in `ev/sunucu.py` unless noted. The full table with methods is in
[architecture.md](architecture.md#http-api).

| Turkish | English | Where |
|---|---|---|
| `/cihazlar` | devices | `ev/sunucu.py` |
| `/durum/<kimlik>` | state of one device | `ev/sunucu.py` |
| `/eylem/<kimlik>/<ad>` | action on a device | `ev/sunucu.py` |
| `/odalar` | rooms | `ev/sunucu.py` |
| `/rutinler`, `/rutin/<ad>`, `/sil` | routines, run one routine, delete | `ev/sunucu.py` |
| `/kroki/<oda>`, `/harita/<kimlik>` | floor plan of a room, map of the vacuum | `ev/sunucu.py` |
| `/saglik`, `/onar` | health, repair | `ev/sunucu.py` |
| `/erisim`, `/erisim/izin`, `/erisim/kaldir` | access, permit, remove | `ev/sunucu.py` |
| `/hava` | weather | `ev/sunucu.py` |
| `/surum` | version | `ev/sunucu.py` |
| `/isaretci/<kimlik>`, `/kapanma/<kimlik>` | pointer (TV touchpad), switch off after N minutes | `ev/sunucu.py` |
| `/komut`, `/soz`, `/konus` | command (a sentence as text), utterance (the same for apps), talk (audio) | `ev/sunucu.py` |
| `/komut/dene` | try a command (dry run: would it match?) | `ev/sunucu.py`, `yazilim/ses/ev_koprusu.py` |
| `/kamera/kare.jpg`, `/kamera/anons`, `/kamera/yayin/kapat` | frame (one picture), announcement, close the stream | `ev/kamera.py` |
| `?gomulu=1` | embedded (the panel inside the app) | `ev/panel.html` |

## Keys of the user data files

Mostly keys of a device record in `ev/cihazlar.json`; the last two belong to
`ev/odalar.json` and `ev/gizli.json`. Every key is explained in
[architecture.md](architecture.md#user-data-files).

| Turkish | English | Where |
|---|---|---|
| `ad` | name | `ev/kayit.py` |
| `takma_adlar` | aliases (`takma ad` = nickname) | `ev/kayit.py` |
| `oda` | room | `ev/kayit.py` |
| `tur` | type, kind | `ev/kayit.py` |
| `adres` | address | `ev/kayit.py` |
| `simge` | icon | `ev/panel_bilgi.py`; also `ev/simge/` and `/simge/192.png` |
| `ozel` | private; also special | `ev/sunucu.py`; action `ozel_mod` (special mode) in `ev/suruculer/samsung_klima.py` |
| `token_adi` | token name | `ev/suruculer/miio.py` |
| `parmak_izi` | fingerprint | `ev/suruculer/samsung_klima.py` |
| `sertifika` | certificate | `ev/suruculer/samsung_klima.py` |
| `kopru_kimligi` | bridge id | `ev/suruculer/hue.py` |
| `anahtar_adi` | key name (`anahtar` = key) | `ev/suruculer/hue.py` |
| `ses_tavani` | volume ceiling | `ev/suruculer/cast.py` |
| `baglanti` | connection | `ev/suruculer/dreame.py` |
| `sira` | order, turn | `ev/sunucu.py`: key of `ev/odalar.json` |
| `ntfy_konu` | ntfy topic (`konu` = topic) | `ev/sunucu.py`: key of `ev/gizli.json` |

## Device types

Values of the record key `tur`.

| Turkish | English | Where |
|---|---|---|
| `isik` | light | `ev/komut_ev.py`; `ev/isik.py` is the shared light contract |
| `klima` | air conditioner | `ev/komut_ev.py` |
| `supurge` | vacuum cleaner | `ev/komut_ev.py` |
| `temizleyici` | purifier (air purifier) | `ev/komut_ev.py` |
| `kahve` | coffee (coffee machine) | `ev/komut_ev.py` |
| `kamera` | camera | `ev/kamera.py` |
| `diger` | other | `ev/sunucu.py` |
| `priz` | plug (socket) | `ev/panel.html` |

`tv` and `soundbar` are used as they are. Any value outside this table gets
the panel's generic card.

## Action names

Method names of drivers; also the last part of `POST /eylem/<kimlik>/<ad>`
and the `eylem` value of a routine step.

| Turkish | English | Where |
|---|---|---|
| `ac`, `kapat` | turn on (open), turn off (close) | `ev/surucu.py` |
| `parlaklik` | brightness | `ev/isik.py` |
| `renk` | colour | `ev/isik.py` |
| `renk_sicakligi` | colour temperature (white tone) | `ev/isik.py` |
| `parlaklik_kis`, `parlaklik_yukselt` | dim one step, brighten one step | `ev/isik.py` |
| `ses_kis`, `ses_yukselt` | volume down, volume up | `ev/suruculer/cast.py` |
| `sessiz`, `sesi_ac` | mute, unmute | `ev/suruculer/cast.py` |
| `sicaklik_ayarla` | set temperature | `ev/suruculer/samsung_klima.py` |
| `uygulama` | app | `ev/suruculer/webos.py` |
| `oynat`, `duraklat`, `durdur` | play, pause, stop | `ev/suruculer/webos.py` |
| `supur` | vacuum (start cleaning) | `ev/suruculer/dreame.py` |
| `sarja_gonder` | send to charge (return to dock) | `ev/suruculer/dreame.py` |
| `icecek` | drink | `ev/suruculer/kahve_yerel.py` |
| `kahve_yap`, `favori` | make coffee (wakes the machine only), favourite | `ev/suruculer/kahve_yerel.py` |

## Routine keys

Keys of `ev/rutinler.json` and of the `POST /rutinler` body.

| Turkish | English | Where |
|---|---|---|
| `baslik` | title; also HTTP header | `ev/rutin.py`; `DEGISEN_BASLIGI` in `ev/sunucu.py` |
| `tetik` | trigger (spoken phrases) | `ev/rutin.py` |
| `eylemler` | actions: the steps, in the file | `ev/rutin.py` |
| `adimlar` | steps: the same list, in the API | `ev/sunucu.py` |
| `cihaz`, `eylem`, `deger` | device, action, value: one step | `ev/rutin.py` |
| `zaman` | time: the block that makes a routine timed | `ev/rutin.py` |
| `gun_batimi`, `gun_dogumu`, `saat` | sunset, sunrise, clock time | `ev/rutin.py` |
| `kosul` | condition | `ev/rutin.py` |
| `aciksa`, `kapaliysa` | if on, if off | `ev/rutin.py` |
| `mod_baslat`, `mod_bitir` | start a mode, end the mode (`mod` = mode; film mode in `ev/mod.py`) | `ev/rutin.py` |

## State and answer keys

| Turkish | English | Where |
|---|---|---|
| `durum` | state: what a driver's `durum()` returns | `ev/surucu.py` |
| `acik` | on, open | `ev/surucu.py` |
| `tamam` | ok, done | `ev/sunucu.py` |
| `hata` | error | `ev/sunucu.py` |
| `sonuc` | result (an action's return value) | `ev/sunucu.py` |
| `cevap` | answer (the sentence to speak) | `ev/sunucu.py` |
| `ozet` | summary | `ev/rutin.py` |
| `eslesti` | matched | `ev/soz.py` |
| `metin` | text | `ev/soz.py` |
| `sicaklik`, `nem`, `pil` | temperature, humidity, battery | `ev/suruculer/miio.py`, `ev/suruculer/dreame.py` |

## Health and home-network states

| Turkish | English | Where |
|---|---|---|
| `kopuk` | disconnected | `ev/saglik.py` |
| `sallantida` | shaky: failed, not yet counted as disconnected | `ev/saglik.py` |
| `kapali` | off, closed: a TV or soundbar that is off or does not answer; not a fault | `ev/saglik.py` |
| `ulasiliyor` | reachable (`true` or `false`) | `ev/saglik.py` |
| `bekliyor` | waiting: not polled yet | `ev/saglik.py` |
| `yanlis_cihaz` | wrong device: another device answers at that address | `ev/saglik.py` |
| `ag_yok` | no network: the machine is not at home, the device was not polled | `ev/saglik.py` |
| `evde` | at home | `ev/evagi.py` |
| `baska_ag` | another network | `ev/evagi.py` |
| `okunamadi` | could not be read | `ev/evagi.py` |
| `ogrenilmedi` | not learned yet | `ev/evagi.py` |
| `ogrenilen` | learned | `ev/kayit.py`: `ev/ogrenilen.json` |

## Access levels

| Turkish | English | Where |
|---|---|---|
| `duzey` | level | `ev/erisim.py` |
| `yonetici` | admin: the server machine itself | `ev/erisim.py` |
| `izinli` | allowed: a device on the allow list | `ev/erisim.py` |
| `ev_halki` | household | `ev/erisim.py` |
| `misafir` | guest: everyone else | `ev/erisim.py` |
| `kilit` | lock | `EV_ERISIM_KILIT` in `ev/erisim.py` |
| `gorulen` | seen (recent visitors) | `ev/erisim.py`: `ev/erisim-gorulen.json` |
| `gorunum` | view: the part of the registry a request may see | `ev/sunucu.py` |

## Common verbs in function names

| Turkish | English | Where |
|---|---|---|
| `oku`, `yaz` | read, write | `konum_oku` in `ev/gunes.py`; `ev/kayit.py` |
| `yukle` | load | `kayit.yukle` in `ev/kayit.py` |
| `kaydet` | register, save | `@kaydet("wiz")` in `ev/surucu.py`; `rutin.kaydet` in `ev/rutin.py` |
| `olustur` | build, create | `surucu.olustur` in `ev/surucu.py` |
| `calistir` | run | `sunucu.calistir` in `ev/sunucu.py` |
| `gonder` | send | `_gonder` in `ev/suruculer/wiz.py` |
| `dogrula` | validate, verify | `rutin.dogrula` in `ev/rutin.py` |
| `coz` | parse, decode, solve | `renk_coz` in `ev/isik.py` |
| `eslestir` | match | `eslestir` in `ev/komut_ev.py` |
| `sinirla` | clamp, limit | `isik.sinirla` in `ev/isik.py` |
| `yokla` | poll, probe | `yokla` in `ev/panel.html` |

## Common nouns and adjectives in names

| Turkish | English | Where |
|---|---|---|
| `gizli` | secret, hidden | `ev/kayit.py`: `ev/gizli.json` |
| `anahtar` | key | `ev/suruculer/hue.py` |
| `istek`, `yanit` | request, response | `class Istek` in `ev/sunucu.py`; `ev/kamera.py` |
| `govde` | body (of a request) | `ev/sunucu.py` |
| `yol` | path, way | `ev/sunucu.py` |
| `dosya`, `dizin`, `klasor`, `satir` | file, directory, folder, line | `ev/kayit.py`, `ev/zamanlayici.py`, `ev/kroki.py`, `ev/sunucu.py` |
| `sinir`, `siniri` | limit | `GOVDE_SINIRI` in `ev/sunucu.py` |
| `zamanasimi` | timeout (`zaman asimi`) | `ZAMANASIMI_SN` in `ev/suruculer/wiz.py` |
| `varsayilan` | default | `VARSAYILAN_HOST` in `ev/sunucu.py` |
| `gecersiz` | invalid | `class Gecersiz` in `ev/erisim.py` |
| `bilinmeyen` | unknown | `ev/sunucu.py`, `ev/surucu.py` |
| `yeni`, `eski` | new, old | `yeni_adres`, `eski_adres` in `ev/sunucu.py` |
| `bas-konus` | push-to-talk ("press and talk") | comments in `ev/konus.py` |

## Messages you will see

Start-up and error texts that documentation and issues quote.

| Turkish | English | Where |
|---|---|---|
| `DOLDUR` | "fill in": placeholder in the example files | `ev/cihazlar.ornek.json` |
| `Ev sunucusu  (Ctrl+C ile durdur)` | home server (stop with Ctrl+C): the ready line | `ev/sunucu.py` |
| `ev/cihazlar.json yok: servis cihazsiz (bos ev) aciliyor` | no device file: the service starts without devices (an empty home) | `ev/sunucu.py` |
| `DIKKAT: sifre yok` | attention: no password | `ev/sunucu.py` |
| `Ev servisi acilamadi` | the home service could not start (exit code 2) | `ev/sunucu.py` |
| `bilinmeyen surucu` | unknown driver | `ev/surucu.py` |
| `bilinmeyen cihaz` | unknown device (also the answer for a private device) | `ev/sunucu.py` |
| `bilinmeyen eylem` | unknown action | `ev/sunucu.py` |
| `bir değer ister` | needs a value: the action was called without one (400) | `ev/surucu.py` |
| `sürücü iç hatası` | internal driver error: a bug in the driver (502) | `ev/surucu.py` |
| `cevap vermedi` | did not answer: a command or routine step reached no device | `ev/sunucu.py` |
| `bunu yapamıyor` | cannot do this: the device answered, but has no such action or its driver refuses it | `ev/sunucu.py` |
| `boyle bir yol yok` | no such path | `ev/sunucu.py` |
| `bu adla erisim kapali; IP adresiyle gir` | access by this name is closed; use the IP address | `ev/sunucu.py` |
| `Ev ağında değilim; cihazlara ulaşamam` | I am not on the home network; I cannot reach the devices | `ev/sunucu.py` |
| `yazilim/.venv yok` | the virtual environment is missing (the launcher then says how to create it) | `haaland` |
| `UYARI: systemd ... CALISMIYOR` | warning: systemd is not running, so the installer cannot start a service | `kurulum/kur.sh` |
| `baslatma siniri doldu` | start limit reached: the unit restarted too often; `./haaland durum` prints the reset command | `yazilim/arac/servis_systemd.py` |
| `Sunucu cevapsız` | the server does not answer (the app's connection status) | `ios/HaalandCore/Sources/HaalandCore/Konus.swift` |
