---
name: setting-up-voice
description: Adds the optional Turkish voice assistant to a running Haaland home server. Covers the ways to talk to it (a Home Assistant Voice PE satellite; push-to-talk from the iPhone or Mac app, also without a satellite; a Mac's own microphone for trying), the accounts and API keys it needs and what drives the running cost, installing the add-on, pairing the satellite, entering keys without exposing them, starting and checking the listener, testing how a sentence is routed, persona, voices, daily limit and model, what audio and text leave the house, and troubleshooting. Use when someone says "add voice to Haaland", "set up the voice assistant", "flash the Voice PE", "talk to my house", "talk from my phone, no extra hardware", "the listener will not start", "it does not wake up", "it cuts my sentence off", "it reacts to the TV", "change its voice or personality", "what does it send to the cloud" or "push-to-talk does not work". Not for installing the server or adding devices (sibling skills).
license: MIT
compatibility: Needs a running Haaland server (setting-up-haaland), Python 3.13 or newer, and Apple Silicon macOS 14+ or 64-bit Linux. Cloud speech needs ElevenLabs and Anthropic API keys. The satellite needs a Home Assistant Voice PE and ESPHome (its own Python 3.12+). The app needs Xcode 26 and an Apple developer team.
metadata:
  repository: https://github.com/hakansuluoglu/haaland
---

# Setting up voice

The voice add-on is a second process, the listener (`python -m ses.dinleyici`,
code in `yazilim/ses` and `yazilim/sohbet`). It runs on the same machine as
the home server and talks to it over `127.0.0.1`. One sentence travels like
this:

```
satellite woken by "Okay Nabu"  |  push-to-talk from the app  |  this machine's microphone
  -> end of speech (loudness + Silero VAD model, local)
  -> speech-to-text (ElevenLabs Scribe, or local faster-whisper)
  -> 1. music-mode command   2. the assistant's own voice or volume
     3. home command (rule-based, the home server's POST /komut)
     4. chat: Claude with home tools (ev_kontrol, hava_durumu)
  -> text-to-speech (ElevenLabs, or the local say / espeak-ng)
  -> satellite speaker, or the phone for push-to-talk
```

Layers 1 to 3 are rules, run locally and cost nothing. Only layer 4 calls
the language model. **Spoken commands are Turkish today**: speech-to-text
is fixed to Turkish in the code and the rule layers match Turkish words
(and a fixed set of English patterns). Say this before anyone buys hardware.

The code, its log lines and its file names are Turkish; the glossary at the
end translates them. Answer the human in their own language.
`SKILL_DIR` below is the directory of this file. `PY` and `HAALAND` stand
for this install's Python and launcher; stage 1 gives their values.

**How far this was tested.** Without hardware or accounts: the installs,
the firmware compile, every script, and the listener as a systemd service
and under the launcher, with a placeholder satellite and no cloud. Not
run: flashing, the wake word, any real spoken turn, either provider, the
app's talk button. Full list: [references/verification.md](references/verification.md).

## Rules that hold in every stage

- **Keys never pass through you.** The API keys, the Wi-Fi password and the
  satellite key are typed by the human in their own terminal or editor.
  Never ask for them in chat, and never `cat` or print `/etc/haaland/ortam`,
  `yazilim/ses-dugumu/cihaz.json`, `secrets.yaml` or a shell profile.
  `check_voice.py` and `kurulum/anahtar-gir.sh --durum` report presence
  only. The one `grep` allowed on `ortam` is the stage 10 settings pattern.
- **A key found on the machine is not permission to use it.** A started
  listener bills every spoken turn to those accounts. Ask before starting.
- **Look with `--help`, check with `check_voice.py`, start only after a
  yes.** Every entry point prints its options with `--help` and exits; any
  other invocation runs for real. There is no dry run of a start.
- **Nothing private in git or chat.** `cihaz.json`, `yazilim/sohbet/hafiza.md`
  (memory), `yazilim/sohbet/arsiv/` (transcripts) and the logs are user
  data: never `git add -f` them or paste from them. Logs hold what people
  said (`duydum: ...`): quote only the lines you need.
- **Ask before anything that costs money or sends audio out**: accounts,
  an engine set to `bulut` (cloud), `--talk-test`, every spoken test turn.
- **Voice is an admin.** Anyone who can speak to the satellite can run every
  device action, private devices included. There is no speaker check. See
  [references/privacy-and-cost.md](references/privacy-and-cost.md).
- **Ask before a test sentence makes a device act.** Dry-run it first with
  `route_sentence.py`; pick a lamp in daylight, not the vacuum, the coffee
  machine or the TV volume at night. A short sentence such as "ışığı aç"
  (turn the light on) acts on every light in the home.
- **One listener, and stop only what you started.** `HAALAND durum`,
  `durdur` and `yeniden` act on every Haaland process of the machine, also
  one started by hand or from another copy of the code.
- **Local before cloud, nothing on the internet.** Prefer a sentence, alias
  or routine trigger the free rule layers understand over a command sent
  through chat. Never forward a port to the server (8757) or the listener's
  loopback ports (8759, 8758). Do not scan the network.

## What to ask the human, and when

| Stage | Ask |
|---|---|
| 1 | "On which machine does the Haaland server run, and how was it installed: as a Linux service, in Docker, or started by hand? Where is the checkout?" |
| 2 | "How do you want to talk to it: a Voice PE satellite, the phone or Mac app, or only trying on this Mac? Who else is in that room, and is a TV near?" |
| 3 | "Commands are Turkish (plus fixed English patterns). Audio goes to ElevenLabs and text to Anthropic, both billed per use. Do you accept that? Do you have both API keys? Which daily limit to start with?" |
| 5 | Satellite: "Flashing replaces the satellite's firmware; it stops working with Home Assistant. Go ahead?" Then: plug it in, type the Wi-Fi name and password into `secrets.yaml` yourself, reserve its address in the router. |
| 7 | "The listener will use both accounts. From now on each spoken turn is billed. Start it?" |
| 8, 9 | "Which lamp may I switch for a test?" Then the human speaks: after the wake word, or holding the app's talk button. |
| 10 | Approval of each persona change; which voice, after hearing it; a yes before any setting that changes the TV volume on its own or records audio. |

## Stage 1: find the install and its path

Voice needs a working home server with at least one device: do
`setting-up-haaland`, then `adding-devices`, first. A checkout is a
directory that holds the `haaland` launcher and `ev/sunucu.py`; never
assume its path, ask the stage 1 question. No checkout means no server
yet. Then look on the machine that runs the server:

```
uname -s
test -d /opt/haaland/app && echo "Linux service install"
docker ps --format '{{.Image}} {{.Names}}' 2>/dev/null | grep '^haaland'
```

| You find | Path | State of testing |
|---|---|---|
| `Linux service install` | **A**, the listener becomes a second systemd service | run in a Debian 13 container with systemd, no real satellite |
| a container of the `haaland:yerel` image (usually `haaland-ev-1`) | B: the image holds no voice add-on | nothing run. The listener would have to run on the Docker host as path C (host networking puts both on the same `127.0.0.1`). Offer path A instead if they want voice permanently. |
| neither, on macOS or Linux | **C**, started from the checkout by the launcher | run on Apple Silicon macOS and in a Debian container |

Say which path you found and let the human confirm. The placeholders:

| | Path A | Path C |
|---|---|---|
| `PY` | `sudo -u haaland /opt/haaland/app/yazilim/.venv/bin/python` | `yazilim/.venv/bin/python` |
| `SKILL_DIR` | `/opt/haaland/app/skills/setting-up-voice` (the installer's copy: the service user cannot read files in the human's home) | the directory of this file |
| `HAALAND` | `/opt/haaland/app/haaland` | `./haaland` |

Commands run from the checkout root unless they say otherwise. On path A
the checkout is only the installer's source: `kurulum/` commands run from
it, everything else uses the copy under `/opt/haaland/app`; the checkout
has no `yazilim/.venv` there, and the box may have no `python3`. The two
read-only scripts check the Haaland copy whose `yazilim/.venv` runs them
and name it; `satellite_files.py` writes into the copy it is run from.
`--repo DIR` overrides both.

```
cd ~/haaland
test -f haaland && test -f ev/sunucu.py && test -d yazilim/ses && echo "checkout ok"
HAALAND durum
```

Path C only: `yazilim/.venv/bin/python --version` must print 3.13 or newer.
`No such file` (the launcher says `yazilim/.venv yok` and prints how to
create it) means the server was never set up from this checkout: look for
path A or B again, else do the first stage of `setting-up-haaland` here.

Verify: `checkout ok`, and `durum` (status) shows `Ev sunucusu ...
calisiyor` (home server running); if not, fix that in
`setting-up-haaland`. `kodun baska bir kopyasindan calisiyor: DIR` or
`2 KOPYA calisiyor` means a server runs from another copy of the code: ask
which copy is the real one and work there; do not run the `./haaland
yeniden ev` that line suggests. Keep the address under `Ev paneli` (home
panel): the app needs it in stage 9.

## Stage 2: choose how the home will talk to it

Ask the stage 2 question, then choose:

| Way | The human needs | Do stages |
|---|---|---|
| **Satellite**: Home Assistant Voice PE, wake word "Okay Nabu" | the device, a USB-C data cable, 2.4 GHz Wi-Fi, a computer with ESPHome for flashing | 3, 4, 5a, 6, 7, 8, 10, 11 (9 too if they also use the app) |
| **App only**: push-to-talk from the iPhone or Mac app, no satellite | the app, which the human builds from `ios/` with Xcode 26 on a Mac (iOS 26 or macOS 26, an Apple developer team; `ios/README.md`). Nothing to buy | 3, 4, 5b, 6, 7, 9, 10, 11 |
| **This machine's microphone**, to try on a Mac | a microphone, the `sounddevice` package, and `faster-whisper` unless ElevenLabs does the speech-to-text | 3, 4, then "Run forms" in [references/settings.md](references/settings.md); foreground only |

Local speech-to-text (`faster-whisper`, model `small`) got 3 of 9 short
synthetic Turkish sentences right: plan on cloud speech-to-text. Say these
before the human decides:

- The web panel has no talk button. Talking needs the satellite or the app.
- There is one listener, built around the satellite. Its service form
  (`./haaland baslat dinleyici`, `haaland-dinleyici.service`) is fixed to
  satellite + cloud speech-to-text + cloud text-to-speech + chat, and
  refuses to start without `cihaz.json`, an ElevenLabs key and a Claude
  login. The app-only way therefore uses a placeholder `cihaz.json`
  (stage 5b): a workaround, not a mode of its own. It starts and serves
  the app; no real cloud turn was run through it.
- The satellite sends nothing until the wake word; the app sends only what
  is recorded while the button is held; the local microphone with
  `--sohbet` sends the start of every sound burst to speech-to-text.
- A satellite near a loud TV hears the TV: read troubleshooting first.

## Stage 3: accounts, cost, privacy

Read [references/privacy-and-cost.md](references/privacy-and-cost.md) and
tell the human, in plain words, before any account is created:

- **ElevenLabs** receives the audio of each utterance, the names of the
  home's devices as spelling hints, and the text of every reply.
  **Anthropic** receives the transcript of every sentence that reaches
  chat, the persona, the memory file and the list of devices with their
  rooms and actions.
- Cost is per use, on both accounts. This skill quotes no prices and
  cannot compute a monthly figure: the human reads both current pricing
  pages. The bill grows with seconds of audio transcribed, characters
  spoken, chat turns and the chat model (the default is the small one).
- From cheapest to dearest: app only (audio is sent only while the button
  is held); satellite (also every false wake, for example from a TV);
  anything that listens all the time. More levers are in the reference.
- The brake is `SOHBET_GUNLUK_SINIR` (daily limit, default 300
  speech-to-text plus chat calls). It counts calls, not money: for a real
  cap the human sets a spending limit in each provider's account. Offer a
  low number for the first week.

Ask the stage 3 question. Stop if the answer is no. The human creates the
accounts and keys themselves and keeps the keys for stage 6.

## Stage 4: install the add-on

**Path C.** Run `yazilim/.venv/bin/python -m pip --version` first.
It prints a version: `yazilim/.venv/bin/python -m pip install -r requirements-ses.txt`.
It prints `No module named pip` (the environment was made with uv):
`uv pip install --python yazilim/.venv/bin/python -r requirements-ses.txt`.

Installed the same way, only when needed: `faster-whisper` (local
speech-to-text) and `sounddevice` (this machine's microphone). Intel Macs
are not supported.

**Both paths: the speech boundary (VAD) model**, into the checkout:

```
cd yazilim
curl -L -o ses/silero_vad.onnx https://github.com/snakers4/silero-vad/raw/v6.2/src/silero_vad/data/silero_vad.onnx
shasum -a 256 ses/silero_vad.onnx
cd ..
```

On Linux use `sha256sum`. The sum must be
`1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3`
(`MODEL_SHA256` in `yazilim/ses/vad.py`); delete the file if it differs.

**Path A**, after the model is in the checkout:

```
kurulum/kur.sh --kontrol --ses
sudo kurulum/kur.sh --ses
```

The first line changes nothing, needs no `sudo` and must print `On
kontrol temiz.` (preflight clean). The second is safe on an existing install: it adds the
voice packages and the `haaland-dinleyici.service` unit, places the model
(`ilk kez yerlestirildi: yazilim/ses/silero_vad.onnx`, placed for the first
time), keeps all data and restarts services that were running. It neither
starts the listener nor needs `cihaz.json`. `UYARI: systemd ... CALISMIYOR`
means systemd is not running (a container): no unit can start there.

Verify: `PY SKILL_DIR/scripts/check_voice.py`. The `Python and packages`
and `Speech boundary model` blocks must show `ok`. Until stages 5 and 6
the satellite block is `MISSING` and the accounts block is `MISSING`
(path C) or `not visible from here` (path A: only root reads that file).
A missing package means the install went into another environment.

## Stage 5a: flash and pair the satellite

Do this from [references/satellite.md](references/satellite.md): it has
every command, its check and what to do when it fails. The outline:

1. On a computer with a USB port: ESPHome in its own environment (Python
   3.12 or newer) and the official firmware source at tag `26.6.0`.
2. `python3 SKILL_DIR/scripts/satellite_files.py --esphome-dir DIR` writes
   `secrets.yaml` with a fresh key; the human types the Wi-Fi name and
   password into it. `esphome compile haaland-voice.yaml` needs no device
   and must end with `Successfully compiled program.` (11 minutes, 3 GB).
3. Ask the stage 5 question. The human plugs the satellite in;
   `esphome run haaland-voice.yaml --device PORT` flashes it.
4. With the satellite's address (flashing log, or the router's device
   list; the human reserves it there),
   `python3 SKILL_DIR/scripts/satellite_files.py --esphome-dir DIR --address 192.168.1.50`
   writes `yazilim/ses-dugumu/cihaz.json` in the checkout, with the same
   key. **Path A only:** `sudo kurulum/guncelle.sh` copies it into the
   install only when the install has none (`ilk kez yerlestirildi: ...`).
   After stage 5b the update keeps the placeholder (`FARKLI oldugu icin
   korundu`): replace it as in satellite.md, step 6.
5. Check the pairing; it changes nothing on the device. Path C, from
   `yazilim/`: `.venv/bin/python ses-dugumu/baglanti_dene.py`. Path A:
   `PY /opt/haaland/app/yazilim/ses-dugumu/baglanti_dene.py`.

Verify: step 5 lists the device's entities, one of them `surekli_dinleme`
(continuous listening), and `check_voice.py` shows the satellite block
`ok`. Steps 3 and 5 were never run against a real device.

## Stage 5b: app only, a placeholder satellite file

The listener will not start without `cihaz.json`. From the checkout root,
write one that points at this machine, where no satellite answers:

```
python3 SKILL_DIR/scripts/satellite_files.py --new-key --address 127.0.0.1
```

No `python3` on the box: use `/opt/haaland/app/yazilim/.venv/bin/python`
(path A) or `yazilim/.venv/bin/python`. Path A then places the file with
`sudo kurulum/guncelle.sh`, as in stage 5a.

Seen in the test runs: the listener starts, serves push-to-talk and
retries `127.0.0.1:6053` for ever (`ses dugumune baglanilamadi`, one line
a minute at most). It never opens this machine's microphone for a
satellite it has not reached, and says so once: `ses dugumune bu
calismada hic baglanilamadi — bu makinenin mikrofonuna gecilmez ...`.
A satellite bought later: stage 5a reuses this key, and on path A its
step 4 replaces the installed placeholder.

Verify: `check_voice.py` shows the satellite block `ok` with an `info`
line that the address is a placeholder.
More: "Without a satellite" in [references/push-to-talk.md](references/push-to-talk.md).

## Stage 6: keys

The human runs these in their own terminal; you never see the values.
Path A, on the server (each command asks for the value without showing it):

```
sudo /opt/haaland/app/kurulum/anahtar-gir.sh ANTHROPIC_API_KEY
sudo /opt/haaland/app/kurulum/anahtar-gir.sh ELEVENLABS_API_KEY
```

You verify with `sudo /opt/haaland/app/kurulum/anahtar-gir.sh --durum`:
both lines must say `yazili` (written), not `YOK` (absent).

Path C: the launcher finds the ElevenLabs key in the environment or in an
`export ELEVENLABS_API_KEY=...` line of the human's shell profile, and the
Claude login in `ANTHROPIC_API_KEY` in the environment. So the human adds
both `export` lines to their profile, opens a new terminal and starts the
listener from there (stage 7). Your own shell should not have the keys.
For the ElevenLabs line the human can instead run
`yazilim/.venv/bin/python yazilim/arac/anahtar_ekle.py`: it asks for the
key unseen, checks it online and writes `~/.zshrc` (not run here).

Verify: `check_voice.py` shows the `Accounts` block `ok` (path A: the
`--durum` output). Neither proves a key valid; the first spoken turn does.
Keys found before this stage were already there: ask if they may be used.

## Stage 7: start, check, stop

Ask the stage 7 question first, also when the keys were already there.

| | Path A (Linux service) | Path C (launcher) |
|---|---|---|
| Start | `sudo systemctl enable --now haaland-dinleyici.service` | `./haaland baslat dinleyici` (human's terminal) |
| Status | `/opt/haaland/app/haaland durum` | `./haaland durum` |
| Log | `sudo journalctl -u haaland-dinleyici -n 60 --no-pager` | `./haaland kayit dinleyici -n 60` |
| Restart | `sudo systemctl restart haaland-dinleyici.service` | `./haaland yeniden dinleyici` |
| Stop | `sudo systemctl disable --now haaland-dinleyici.service` | `./haaland durdur dinleyici` |

Always name the service: plain `./haaland baslat` also starts the home
server, open to the whole home network. Path C does not survive a reboot,
and its restart needs a terminal with the keys (without them it refuses).

A healthy start logs, among other lines: `konusma sesi: Ahmet` (speaking
voice), `ev araci Claude'a tanitildi: ...` (the home tool was handed to
Claude, with the device ids), `ev katmani acik` (home layer on),
`telefon ucu hazir: 127.0.0.1:8759/konus` (push-to-talk port ready) and
`dinliyorum...` (listening). On failure the launcher prints one line per
missing item and starts nothing. In the log:

- `baslayamadim, ayar eksik (cikis kodu 78): ...` names a missing setting
  or key; `durum` shows `HATA ile kapandi`. systemd does not retry a 78:
  fix, then restart.
- `ses dugumune baglanilamadi` (cannot reach the satellite), repeating:
  expected with the stage 5b placeholder. Otherwise a wrong address in
  `cihaz.json`, or the satellite is unplugged or off the Wi-Fi.

All log lines: [references/troubleshooting.md](references/troubleshooting.md).
**Restart the listener after adding, renaming or removing devices**: it
reads the device list once, at start.

## Stage 8: test with sentences

First a dry run. It executes nothing and costs nothing; it shows which
layer would take each sentence in this home:

```
PY SKILL_DIR/scripts/route_sentence.py "gece lambasını aç" "yarın hava nasıl" "sesini değiştir" "bana bir fıkra anlat"
```

Use a lamp of this home. Expected: home, home (weather), the assistant's
own voice, chat. The devices come from the home server on port 8757; for
another port or the demo (8780) add `--server http://127.0.0.1:PORT`; with
no server, `--devices ev/cihazlar.json`.

Then ask the stage 8 question. One sentence per layer; with the satellite
each comes after "Okay Nabu", from the app while holding the talk button:

| Say | Meaning | Layer | Expect |
|---|---|---|---|
| "*lamp name* aç" | turn on | home, no cloud model | lamp on, spoken "Okey" |
| "yarın hava nasıl" | weather tomorrow | home | one spoken sentence |
| "sesini yüzde 40 yap" | set your volume to 40 % | own voice | quieter replies (satellite only) |
| "saat kaç" | what time is it | chat | the time |
| "görüşürüz" | goodbye | chat | one word; the session closes |

Verify in the log: each turn shows `duydum: <transcript>` (heard;
`telefondan duydum:` from the app). A wrong transcript is a speech-to-text
problem; a right one with the wrong action is a routing problem, and
`route_sentence.py` with the logged text shows which rule took it. More:
[references/sentences.md](references/sentences.md). Only the dry run was
run for this skill.

## Stage 9: talk from the app

The app sends a recording to the home server (`POST /konus`), which
forwards it to the listener's loopback port. The sentence takes the same
route and daily limit; the reply plays in the app. No wake word. In order:

1. The listener runs (stage 7) and its log shows `telefon ucu hazir`.
2. Check the chain without a phone, after asking (with cloud engines one
   paid speech-to-text request, perhaps one text-to-speech request):
   `PY SKILL_DIR/scripts/check_voice.py --talk-test` must say `round trip
   works`. It takes `--server http://127.0.0.1:PORT` like the dry run.
3. The human builds and installs the app (`ios/README.md`), enters the
   server address from stage 1, with `http://` and the port, in the
   **Ayarlar** (settings) tab on the iPhone or the Settings window on the
   Mac, and presses "Kaydet ve bağlan" (save and connect). The badge must
   read "bağlı" (connected). Without an address the talk button is disabled.
4. The phone or Mac must be on the server's allow list; a guest gets 404
   ("Bu cihaz Haaland’la konuşamıyor"). The phone stage of
   `setting-up-haaland` shows `ev.arac.erisim liste` and `ekle`.
5. The human holds the talk button and says the stage 8 sentences.

Verify: the app shows the transcript and plays the reply; the log has
`telefondan duydum: ...`. Failures as the app shows them, status codes and
the reply format: [references/push-to-talk.md](references/push-to-talk.md). Steps 3 to 5 were not run.

## Stage 10: tune

Every setting is in [references/settings.md](references/settings.md).

- **Persona**: `yazilim/sohbet/karakter.md`, the system prompt, in Turkish,
  read again on every turn. Name, tone and house rules may change; keep the
  five tool names and short answers (every character is paid for). A new
  name changes only what it calls itself: the wake word stays "Okay Nabu",
  the app has none. Show the edited passage and get a yes.
- **Voices**: `yazilim/ses/sesler.json`, thirteen ElevenLabs voices. The
  default, Ahmet, is male; the only native Turkish female voice is Füsun
  (lively); Sara, Alis and Cesika are female and speak Turkish with an
  accent. The human hears one by asking ("Sara sesiyle konuş"). To fix
  one, move the single `"varsayilan": true` in the file by hand or set
  `SES_TTS_SES=<voice id>`; a voice chosen by speech wins over the file.
- **Daily limit and model**: `SOHBET_GUNLUK_SINIR` (default 300) and
  `SOHBET_MODEL` (default `claude-haiku-5-5`). A larger model costs more per
  turn and answers later. Path A:
  `printf 'SOHBET_GUNLUK_SINIR=100\n' | sudo tee -a /etc/haaland/ortam >/dev/null`
  then restart the listener.
- **Noise**: the Linux unit already turns on the adaptive threshold and
  speaker selection. TV handling is in troubleshooting.
- **Microphone fallback**: `SES_MIKROFON_YEDEGI=0` stops the listener from
  ever switching to this machine's microphone when a satellite is lost.
  Only path C with `sounddevice` and a microphone can switch at all.
- Path A: edit `karakter.md` and `sesler.json` in the checkout, commit
  there, then `sudo kurulum/guncelle.sh`; an edit under `/opt/haaland/app`
  is lost at the next update.

Verify a setting on path A with
`sudo grep -E '^(SES_|SOHBET_|MUZIK_)' /etc/haaland/ortam` (the pattern
cannot match a key line) and the start lines of the log.

## Stage 11: hand over

Tell the human, in their language:

- how to talk (the wake word, or the app's button), three sentences that
  work in their home, and that commands are Turkish (plus fixed
  English patterns);
- that anyone in earshot of a satellite controls the house, and that the
  switch on its side turns its microphones off (the light ring shows red);
- what goes to ElevenLabs and Anthropic, that transcripts are kept on the
  server in `yazilim/sohbet/arsiv/`, and how to delete them;
- how to stop it (stage 7); the panel and devices keep working without it;
- the daily limit they chose, that it is not a budget, and that both
  provider dashboards show usage and take a spending limit;
- what you could not verify.

## Quick troubleshooting

| Symptom | First thing to check |
|---|---|
| Listener exits at once | exit code 78 line in the log; `check_voice.py` |
| No reaction to the wake word | log shows `dinliyorum...`? satellite reachable? side switch (red ring)? firmware flashed from `haaland-voice.yaml`? |
| Wakes but hears nothing, or cuts the sentence | distance, noise, VAD model present, adaptive threshold |
| Reacts to or mixes in the TV | `SES_STT_KONUSMACI`, `SES_TV_SUSTUR`, opt-in `SES_ERKEN_DENEME`, move the satellite |
| Transcript in the wrong language or garbled | local speech-to-text in use; names not in the device list |
| "Bugün çok konuştuk" | daily limit reached; resets at midnight or on restart |
| "Of, beynim şu an çok yorgun" | the chat call failed: Claude key, model name, network |
| A script cannot reach the server, or checks the wrong folder | `--server http://127.0.0.1:PORT`; `--repo DIR` |
| App talk button disabled or failing | no address in the app; then the table in `references/push-to-talk.md` |

Full table with log lines: [references/troubleshooting.md](references/troubleshooting.md).

## Glossary

| Turkish | Meaning |
|---|---|
| `ses`, `sohbet`, `dinleyici` | voice, chat, listener |
| `ses dugumu`, `cihaz.json` | voice node (the satellite), its connection file |
| `adres`, `anahtar`, `api_anahtari` | address, key, API key (the satellite's encryption key) |
| `--kaynak ag`, `--sohbet`, `--ev` | source: network (the satellite), enable chat, connect to the home server |
| `baslat`, `durdur`, `durum`, `yeniden`, `kayit` | start, stop, status, restart, log |
| `kur`, `guncelle`, `anahtar-gir`, `ortam` | install, update, enter key, environment |
| `yerel`, `bulut`, `uyandirma`, `surekli dinleme` | local, cloud, wake, continuous listening |
| `duydum`, `dinliyorum`, `telefon ucu` | I heard, I am listening, the phone endpoint |
| `karakter`, `hafiza`, `arsiv`, `sesler`, `varsayilan` | persona, memory, archive, voices, default |
| `gunluk sinir`, `konus`, `soz`, `komut` | daily limit, talk (audio), utterance (text), command |
| `eslesme yok`, `mesgul`, `misafir` | no match, busy, guest |
| `yazili`, `YOK`, `calisiyor`, `calismiyor`, `HATA ile kapandi` | written, absent, running, not running, exited with an error |
| `kurulu degil`, `baska bir kopyasindan`, `KOPYA` | not installed, from another copy, copy |
| `ilk kez yerlestirildi`, `On kontrol temiz` | placed for the first time, preflight clean |
| `baglanilamadi`, `mikrofona erisilemedi` | could not connect, cannot reach the microphone |
| `hic`, `gecilmez`, `mikrofon yedegi` | never, will not switch, microphone fallback |
| `muzik modu`, `kis`, `sustur`, `sinir`, `hata` | music mode, turn down, mute, limit, error |
