# Push-to-talk: from the app to the listener

## Contents

- [The path](#the-path)
- [Requirements](#requirements)
- [Checking the chain](#checking-the-chain)
- [Sentences to try from the app](#sentences-to-try-from-the-app)
- [What the app shows when a turn fails](#what-the-app-shows-when-a-turn-fails)
- [The request and the reply](#the-request-and-the-reply)
- [Status codes](#status-codes)
- [Text instead of audio](#text-instead-of-audio)
- [Without a satellite](#without-a-satellite)
- [What was verified](#what-was-verified)

`PY` and `SKILL_DIR` are the placeholders of SKILL.md, stage 1.

## The path

```
iPhone or Mac app: hold the talk button, speak, release
  -> POST http://<server>:8757/konus      16 kHz mono WAV      ev/konus.py
       the home server checks who is asking and the WAV format, then forwards
  -> POST http://127.0.0.1:8759/konus     loopback only        yazilim/ses/telefon.py
       the listener: speech-to-text -> the same four layers -> text-to-speech
  <- JSON with the transcript, the reply text and the reply audio (MP3)
the app plays the reply; the satellite stays silent
```

The home server runs no speech engine and holds no API key; it only
forwards. The listener's port listens on `127.0.0.1` alone and refuses
requests that carry an `Origin` header or a non-local `Host`, so a web page
or another machine cannot use it directly. `SES_KONUS_PORT` selects the
port on both sides (default 8759; `0` turns push-to-talk off).

A push-to-talk turn runs in the listener's main loop. It shares the chat
session, the memory and the daily limit with the satellite. While a turn
is running on the satellite, the phone gets "busy" (409), and the other
way round. There is no wake word: holding the button is the wake.

The web panel has no talk button: nothing in `ev/panel.html` records audio
or calls `/konus`. Push-to-talk is an app feature. The app is not in a
store: the human builds it from `ios/` with Xcode 26 and their own Apple
developer team, for iOS 26 or macOS 26 and later (`ios/README.md`).

## Requirements

1. A running home server that the phone can reach (`setting-up-haaland`,
   the stages about who may reach the panel and about opening it from a
   phone).
2. A running listener started with `--ev`. The service form has it. No
   satellite: see [Without a satellite](#without-a-satellite).
3. Home server and listener on the same machine, with the same
   `SES_KONUS_PORT` (leave both at the default).
4. The server's address entered in the app: the **Ayarlar** (settings) tab
   on the iPhone, the Settings window on the Mac (Haaland menu, or ⌘,).
   Field "Ev ağı" (home network) takes for example
   `http://192.168.1.50:8757`, with `http://` and the port; then "Kaydet ve
   bağlan" (save and connect). The badge next to the field reads "bağlı"
   (connected), "cevap yok" (no answer) or "geçersiz" (not a valid
   address). With no address the talk button is disabled and the panel
   area says "Sunucu adresi yok". On a real iPhone, iOS asks once for
   local network access; if it was declined the address never answers.
5. The phone on the allow list. A device that is not on it is a guest
   (`misafir`) and gets 404 for `/konus`, as if the path did not exist.
   Add it as the phone stage of `setting-up-haaland` shows. Path A:

```
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim liste
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim ekle a4:83:e7:11:22:33 "Deniz phone"
```

   Path C: `yazilim/.venv/bin/python -m ev.arac.erisim liste`, and `ekle`
   the same way. With `--ev-halki` the phone is at the household level: it
   may talk, but its turns run with that level's rights and never see
   private devices.

## Checking the chain

From the server itself, after asking the human (with cloud engines this
makes one speech-to-text request and may make one text-to-speech request):

```
PY SKILL_DIR/scripts/check_voice.py --talk-test
```

It sends one second of silence to `http://127.0.0.1:8757/konus` and
explains the answer. For a home server on another port add
`--server http://127.0.0.1:PORT` (the environment variable `EV_PORT` does
the same).

| The check says | Meaning |
|---|---|
| `round trip works` | the home server forwarded, the listener took the turn, speech-to-text ran and returned nothing |
| `durum hata`, and the log has `telefon turunda sorun: ...` | the listener took the turn and speech-to-text failed: key, network or provider. The text after the colon says which |
| `the daily limit ... is used up` | `SOHBET_GUNLUK_SINIR` is reached; a failed speech-to-text call counts too |
| `HTTP 503` | the home server found no listener on its loopback port |

`round trip works` does not prove the phone is allowed (the request comes
from the server itself, which is always the administrator) and it does not
test Claude.

From the phone the human then says a real sentence. In the listener log
the turn shows as `telefondan duydum: <text>` (heard from the phone).

## Sentences to try from the app

Hold the button, say one, release. Dry-run each first with
`route_sentence.py`, with a lamp of this home, and ask before the lamp one.

| Say | Meaning | Layer | Expect |
|---|---|---|---|
| "*lamp name* aç" | turn on | home | lamp on, reply "Okey" |
| "yarın hava nasıl" | weather tomorrow | home | one sentence |
| "sesini değiştir" | change your voice | own voice | the next voice answers |
| "saat kaç" | what time is it | chat | the time |
| "görüşürüz" | goodbye | chat | one word |

The layers are from the dry run; none of these was spoken for this skill.
The assistant's own volume ("sesini kıs", "sesini yüzde 40 yap") belongs
to the satellite's speaker. Without one the answer is "Sesimin düzeyini şu
an ayarlayamıyorum" (I cannot set my volume now); the phone's volume
buttons do that job. Music mode needs the satellite's microphones.

## What the app shows when a turn fails

From `ios/README.md`, "Talking":

| Server answer | Title in the app | Meaning | Do |
|---|---|---|---|
| no connection | "Eve ulaşamıyorum" (I cannot reach home); short status "Sunucu cevapsız" | the address does not answer | server running? phone on the home Wi-Fi? address and port right? |
| 404 | "Bu cihaz Haaland’la konuşamıyor" (this device cannot talk to Haaland) | the device is a guest | add it to the allow list |
| 403 | "Şu an konuşamıyorum" (I cannot talk right now) | lock mode, or away from home without access | `setting-up-haaland`, access stage |
| 409 | "Şu an başka biri konuşuyor" (someone else is talking) | another turn is running | wait a few seconds |
| 503 | "Haaland şu an dinlemiyor" (Haaland is not listening right now) | the listener is not running | stage 7 of SKILL.md |

## The request and the reply

Request: `POST /konus`, `Content-Type: audio/wav` (`audio/x-wav` and
`audio/wave` are accepted), a `Content-Length` header (chunked upload is
refused), body RIFF/WAVE, PCM 16 bit, mono, 16000 Hz, 0.1 to 30 seconds.
The client should wait at least 100 seconds for the answer.

Reply 200:

| Key | Values | Meaning |
|---|---|---|
| `durum` (state) | `tamam` | the sentence was handled |
| | `bos` | nothing understood (silence, noise); `cevap` asks to repeat |
| | `sinir` | daily limit reached; speech-to-text was not called; `ses` is null |
| | `hata` | speech-to-text, the chat or a layer failed; `cevap` is an apology |
| `duyulan` (heard) | text | the transcript, empty when nothing was understood |
| `cevap` (answer) | text | the reply; may be empty |
| `ses` (audio) | base64 MP3 or `null` | `null` when no cloud voice could be produced (no ElevenLabs key, or a failure); the app then shows or reads `cevap` itself |
| `devam` (continue) | `true` / `false` | the assistant asked a question; the app may open the next recording at once |
| `yol` (route) | `sohbet`, `ev`, `ses`, `muzik`, `null` | which layer took the sentence: chat, home, own voice, music; `null` = none |
| `degisen` (changed) | list, optional | devices that really changed in this turn (`kimlik` id, `ad` name, `tur` kind, `ozet` short value), at most 8 |

## Status codes

| Code | Meaning | Do |
|---|---|---|
| 200 | see `durum` above | |
| 400 | not a WAV, wrong format, too short, truncated, or no `Content-Length` | fix the client's recording format |
| 403 | the server's general access rules refused the caller (lock mode, or an address it does not accept) | `setting-up-haaland`, access stage |
| 404 | the caller is a guest | add the phone to the allow list |
| 409 | `{"mesgul": true}`: another turn is running (satellite or another phone) | wait a few seconds and try again |
| 413 | body too large or longer than 30 seconds | shorter recording |
| 415 | `Content-Type` is not WAV | fix the client |
| 502 | the listener answered something unexpected | read the listener log |
| 503 | `Sesli sohbet şu an kapalı (dinleyici çalışmıyor).` The listener is not running, was started without `--ev`, or runs with `SES_KONUS_PORT=0` | start it; `check_voice.py` shows whether its port answers |
| 504 | the answer did not arrive in time | **do not resend automatically**: the turn may have started and a command may already have been carried out |

## Text instead of audio

Two endpoints take text and skip speech-to-text. Both **execute** what they
match, on real devices. Use `route_sentence.py` (or the server's own dry
run, `POST /komut/dene`) for a dry run and these only after asking.

| Endpoint | Body | Reply |
|---|---|---|
| `POST /komut` | the raw sentence as the body | 200 `{"cevap": "..."}` when a home rule matched, also when the device then did not answer or cannot do it (the text says so: "*X* cevap vermedi", "*X* bunu yapamıyor"); 404 `{"hata": "eslesme yok"}` (no match) otherwise. This is what the listener's layer 3 calls. |
| `POST /soz` | `{"metin": "<sentence>"}` | always 200: `{"eslesti": true, "cevap": "..."}` or `{"eslesti": false, "cevap": "Bunu anlayamadım."}` (I did not understand that). No chat. |
| `POST /komut/dene` | the raw sentence as the body | runs **nothing**: 200 `{"eslesti": true}` when a home rule would match, 404 otherwise, without saying what matched. Same gates and view as `POST /komut`. The listener's early attempt (`SES_ERKEN_DENEME=1`) calls it. |

```
curl -s -X POST --data-binary 'gece lambasını aç' http://127.0.0.1:8757/komut
```

## Without a satellite

The listener has no mode of its own for "app only". The launcher and the
Linux unit always pass `--kaynak ag` (take audio from the satellite) and
stop when `yazilim/ses-dugumu/cihaz.json` is missing. The way round is a
placeholder file whose address is this machine, where nothing listens on
the satellite's port (6053):

```
python3 SKILL_DIR/scripts/satellite_files.py --new-key --address 127.0.0.1
```

Run it from the checkout root (SKILL.md, stage 5b). The key in it is a
real random key that no device holds yet. From there the normal stages
apply: keys (6), then start (7) with the normal commands.

What was seen with this file, as `haaland-dinleyici.service` under systemd
in a Debian 13 container and through `./haaland baslat dinleyici`, with
placeholder keys and no network:

- The listener starts, prints its usual start lines including
  `telefon ucu hazir: 127.0.0.1:8759/konus`, and stays up.
- It retries the satellite for ever: `ses dugumu baglantisi koptu: ...`
  once, then `ses dugumune baglanilamadi (N. deneme): ... — 60 sn sonra
  yeniden`, with pauses growing to one line a minute. This is expected;
  the journal or log grows by about 1,400 long lines a day.
- `check_voice.py --talk-test` reached the listener; the turn failed at
  speech-to-text because no cloud was reachable (`durum hata`). With the
  limit set to 1 the second request answered `sinir`.
- `./haaland durum` shows the listener as `calisiyor` (running); restart,
  stop and the exit-78 case behave as with a satellite.

The listener does not take this machine's microphone with a placeholder
file. Its microphone fallback, meant for a house whose satellite died,
applies only to a satellite reached earlier in the same run. Instead it
logs once, after `dinliyorum...`:
`ses dugumune bu calismada hic baglanilamadi — bu makinenin mikrofonuna
gecilmez (yedek yalniz bir kez baglanan dugum koparsa devreye girer); ses
dugumune baglanma suruyor` (no satellite reached in this run, not
switching to this machine's microphone; still trying the satellite). That
line was seen in a listener started by hand on macOS from `yazilim/` with
the placeholder file (`--kaynak ag --sohbet`, local engines, no `--ev`, no
keys, no `sounddevice`). The code's tests show that in this case the
listener never even tries to open a microphone.

- `SES_MIKROFON_YEDEGI=0` in the listener's environment turns the
  fallback off for good, for example on a Mac server that will get a
  satellite later. The start then logs `mikrofon yedegi: kapali
  (SES_MIKROFON_YEDEGI=0) — ses dugumu koparsa bu makinenin mikrofonuna
  gecilmez`, and the once-per-run line above is not printed.
- The Linux unit runs with `PrivateDevices=yes`: no audio device is
  visible to it, so path A has no fallback in any case.

Other consequences: replies have no satellite speaker, so they exist only
as the audio returned to the app; the assistant's own volume cannot be
set; music mode cannot hear anything.

Not tested this way: a real spoken turn, both cloud providers, the app
itself, a run over days. Tell the human that before they rely on it.

When a satellite arrives later, do stage 5a as written.
`satellite_files.py --esphome-dir DIR` finds the placeholder file, prints
`key: from cihaz.json` and writes the same key into the new
`secrets.yaml`; the later `--address` call replaces only the address
(tried with a stand-in firmware folder).

Two hand-run forms exist for trying without any cloud account. They are
foreground commands in the human's terminal, not installations, and they
also need the placeholder file. From `yazilim/`:

```
SES_STT=yerel SES_TTS=yerel .venv/bin/python -m ses.dinleyici --kaynak ag --ev
```

That is local speech-to-text (needs `faster-whisper`, weak on short
Turkish commands), no chat, and no reply audio: `ses` is `null` and the
app shows the text. Adding `--sohbet` adds Claude and needs its key. An
earlier pass of this skill ran the form above and got `yol` values `ses`,
`ev` and `null` from synthetic speech files.

## What was verified

Run for this skill, on one machine or in one container, with fake devices:
the home server's checks (503 without a listener, 404 as a guest, 415 for
a wrong content type); a full round trip `curl -> /konus -> listener ->
reply` with local speech-to-text, where synthetic speech files gave `yol`
values `ses`, `ev` and `null` and silence gave `durum: "bos"`; `ses` was
always `null` because no cloud voice was configured; the service form with
a placeholder satellite and unreachable clouds giving `durum: "hata"` and,
at the limit, `"sinir"`; `POST /komut` and `POST /soz` on the demo.

Not run: the app on a phone or Mac (its texts above are quoted from
`ios/README.md`), the allow-list path from a real phone, codes 409, 413,
502 and 504, reply audio, a chat turn through push-to-talk, the household
level's reduced rights.
