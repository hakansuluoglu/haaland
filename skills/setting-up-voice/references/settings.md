# Voice settings: run forms, environment, persona, voices

## Contents

- [Where a setting goes](#where-a-setting-goes)
- [Run forms](#run-forms)
- [Entry points](#entry-points)
- [What the service form fixes](#what-the-service-form-fixes)
- [Environment variables](#environment-variables)
- [Persona](#persona)
- [Voices](#voices)
- [Daily limit](#daily-limit)
- [Chat model](#chat-model)
- [Memory and transcripts](#memory-and-transcripts)
- [Changing tracked files on a Linux service install](#changing-tracked-files-on-a-linux-service-install)

`PY` and `SKILL_DIR` are the placeholders of SKILL.md, stage 1.

## Where a setting goes

All voice settings are environment variables of the listener process.

| Path | Put settings in | Apply with |
|---|---|---|
| A. Linux service | `/etc/haaland/ortam`, one `NAME=value` per line, no quotes, no `export`, no comment on the same line | `sudo systemctl restart haaland-dinleyici.service` |
| C. `./haaland` launcher | in front of the command: `SOHBET_GUNLUK_SINIR=100 ./haaland baslat dinleyici` | `./haaland yeniden dinleyici` with the same variables |
| C. foreground by hand | in front of `python -m ses.dinleyici` | restart the command |

On path A append, never open the file in chat (it holds the API keys):

```
printf 'SOHBET_GUNLUK_SINIR=100\n' | sudo tee -a /etc/haaland/ortam >/dev/null
sudo grep -E '^(SES_|SOHBET_|MUZIK_)' /etc/haaland/ortam
sudo systemctl restart haaland-dinleyici.service
```

The `grep` pattern lists voice settings and cannot match a key line. When a
name appears twice the later line wins. A value in the file overrides the
default of the same name in the unit. API keys are never written this way:
they go through `kurulum/anahtar-gir.sh` (SKILL.md, stage 6).

## Run forms

The listener is `python -m ses.dinleyici`, run from `yazilim/`. Three
switches decide what it is (`--help` prints them and exits; an unknown
option or value exits with code 2):

| Switch | Meaning | Without it |
|---|---|---|
| `--kaynak ag` | take audio from the satellite named in `ses-dugumu/cihaz.json` | `--kaynak mikrofon`, the default: this machine's microphone (needs `sounddevice`) |
| `--sohbet` | chat layer: Claude, memory, the Silero VAD, the daily limit | only the rule layers act; other sentences are transcribed and logged |
| `--ev` | connect to the home server on `127.0.0.1:$EV_PORT`: home commands, Claude's home tools, music mode, push-to-talk | no home control at all |

Forms that make sense (the human starts them in their own terminal, where
the keys are exported):

```
cd yazilim
SES_STT=bulut SES_TTS=bulut .venv/bin/python -m ses.dinleyici --kaynak ag --sohbet --ev
.venv/bin/python -m ses.dinleyici --sohbet --ev
```

The first is what the service runs. The second is the microphone trial on a
Mac: local speech-to-text (`faster-whisper`), local speech (`say -v Yelda`,
the Yelda voice must be downloaded in macOS's Spoken Content settings; on
Linux `espeak-ng -v tr`), chat through Claude. With the microphone every
sentence starts with the word "Haaland". macOS asks for microphone
permission for the terminal on first run. The microphone form was never
run for this skill.

Leaving `--sohbet` out of the first form gives a listener without Claude:
only the three rule layers act, and no Anthropic account is needed. No
launcher or unit starts that form; it is a foreground command and was not
run with cloud engines.

`.venv/bin/python -m arac.prova` runs read-only checks (one line each with a
one-line fix, in Turkish) and then starts the first form in the foreground.
It was not run for this skill because it starts the listener.

Exit codes: `0` stopped (Ctrl+C or SIGTERM); `78` a setting or key is
missing, with one line `baslayamadim, ayar eksik (cikis kodu 78): <reason>`;
`1` an unexpected error with a traceback. A missing Claude key is not
checked at start: the listener runs and every chat turn fails.

## Entry points

Every entry point below answers `--help` (or `-h`) with its usage, with
Turkish descriptions (argparse's own headings stay English), and exits 0 without touching a microphone, the satellite, a cloud
or a file. An unknown option or a wrong value exits with code 2. That was
run for each of them. **Any other invocation runs for real**, and none has
a dry run:

| Command (from `yazilim/`) | What a run without `--help` does |
|---|---|
| `python -m ses.dinleyici ...` | starts the listener: opens the microphone or the satellite, and with keys in the environment makes paid requests |
| `python -m arac.prova` | runs its checks, then starts the listener in the foreground |
| `python -m sohbet.sesler` | generates the five fixed phrases with ElevenLabs (paid) |
| `python -m ses.uret TEXT FILE` | turns one sentence into an MP3 with ElevenLabs (paid) |
| `python -m ses.onbellek_isit PHRASE...` | writes each phrase's confirmation MP3 into `ses/onay_onbellek/` with the listener's voice, plays nothing; paid for each phrase not cached yet. Without `ELEVENLABS_API_KEY` it exits 78 before any request |
| `python arac/anahtar_ekle.py` | asks for an ElevenLabs key, checks it online, rewrites `~/.zshrc` |
| `python ses-dugumu/baglanti_dene.py` | connects to the satellite named in `cihaz.json` |
| `python -m ses.tur_kayit durum` / `sil` | shows / deletes turn recordings |
| `python -m arac.muzik_kumanda ...` | remote control of music mode in a running listener |

`./haaland --help`, `kurulum/kur.sh --help`, `kurulum/guncelle.sh --help`,
`kurulum/anahtar-gir.sh --help` and `kurulum/arac.sh --help` print Turkish
help too. The three scripts of this skill print English help.

## What the service form fixes

`./haaland baslat dinleyici` and `haaland-dinleyici.service` both run
`--kaynak ag --sohbet --ev`. They differ in defaults:

| Setting | Code default | `./haaland` launcher | Linux unit |
|---|---|---|---|
| `SES_STT`, `SES_TTS` | `yerel` (local) | `bulut` (cloud), forced | `bulut` |
| `SOHBET_ZAMANASIMI_SN` | 10 | 90, forced | 90 |
| `EV_PORT` | 8757 | 8757, forced | 8757 |
| `SES_UYARLAMALI_ESIK` (adaptive threshold) | off | off | on |
| `SES_STT_KONUSMACI` (speaker selection) | off | off | on |
| `SES_EFENDIM` (spoken "Efendim?") | on | on | off |
| `SES_ERKEN_DENEME` (early attempt) | off | off | off |
| `SES_AYIKLA` (verbose trace) | off | only with `--ayikla` | off unless set in `ortam` |
| `SES_AYIKLA_KAYIT` (save every utterance) | off | always removed | always removed |

"Forced" means the launcher sets it after reading the shell's environment,
so a value given in front of the command is ignored. The launcher's
preflight requires a readable `cihaz.json`, an ElevenLabs key (environment,
or the last `export ELEVENLABS_API_KEY=` line in `~/.zshrc`, `~/.zshenv`,
`~/.zprofile`, `~/.bashrc`, `~/.bash_profile` or `~/.profile`) and a Claude
login (`ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in the environment, or
a profile in `~/.config/anthropic/credentials/`). For each missing item it
prints one line (`cihaz.json okunamadi ...`, `ElevenLabs anahtari
bulunamadi ...`, `Claude girisi yok ...`) and starts nothing. `./haaland
yeniden dinleyici` runs the same preflight first and leaves a running
listener untouched when it fails.

The Linux unit runs without access to local audio devices
(`PrivateDevices=yes`): on path A the microphone fallback cannot open
anything; there is only the satellite and push-to-talk. For a server with
no satellite see "Without a satellite" in [push-to-talk.md](push-to-talk.md).

When the fallback can happen at all (path C, `sounddevice` and a
microphone), it depends on the wake mode, as read in
`yazilim/ses/ag_kaynak.py` (not tried with a device). With
`SES_UYANDIRMA=metin`, a satellite that was connected and then sends no
audio for about eight seconds counts as lost. With the default `cihaz`, a
dropped connection is only retried; the satellite counts as lost only if
the connection thread itself ends. Either way the listener then logs `ses
dugumu koptu — bu makinenin mikrofonuna geciyorum`, says "Kulaklığım
koptu, kendi kulaklarıma geçtim.", stays on the microphone until it is
restarted, and sends the first seconds of every sound burst to
speech-to-text to look for "Haaland". `SES_MIKROFON_YEDEGI=0` prevents it.

## Environment variables

Accounts and chat:

| Name | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` | none | Claude login. Path A: `anahtar-gir.sh` only. |
| `ELEVENLABS_API_KEY` | none | cloud speech-to-text and text-to-speech. Path A: `anahtar-gir.sh` only. |
| `SOHBET_MODEL` | `claude-haiku-5-5` | chat model id |
| `SOHBET_GUNLUK_SINIR` | `300` | daily limit of speech-to-text plus chat calls |
| `SOHBET_ZAMANASIMI_SN` | `10` | seconds of silence after which the chat session closes |

Engines:

| Name | Default | Meaning |
|---|---|---|
| `SES_STT` | `yerel` | `bulut` = ElevenLabs Scribe; `yerel` = faster-whisper on this machine |
| `SES_STT_MODEL` | `small` | faster-whisper model for `yerel` |
| `SES_STT_BULUT_MODEL` | set in code | another Scribe model id |
| `SES_STT_KONUSMACI` | off | `1` = when several speakers are transcribed, keep the loudest one (same single request) |
| `SES_TTS` | `yerel` | `bulut` = ElevenLabs; `yerel` = `say` / `espeak-ng` |
| `SES_TTS_SES` | the list's default voice | ElevenLabs voice id; at start it overrides the voice chosen by speech |
| `SES_TTS_MODEL` / `SES_TTS_SOHBET_MODEL` | `eleven_v4_turbo` | text-to-speech model for confirmations / for chat replies |

Listening behaviour:

| Name | Default | Meaning |
|---|---|---|
| `SES_UYANDIRMA` | `cihaz` | `cihaz` = the device's wake word; `metin` = stream always, find "Haaland" in the text |
| `SES_SOZ_KESME` | off | `1` = barge-in (satellite, VAD and cloud speech only) |
| `SES_EFENDIM` | on | `0` = stay silent instead of saying "Efendim?" (yes?) when it woke and heard nothing meant for it |
| `SES_ERKEN_DENEME` | off | `1` = early attempt: in a satellite turn, the speech so far is transcribed at 3, 4.5 and 6 seconds, and a home command found in a part that ends in a pause runs without waiting for the end of the sentence (`sentences.md`). Needs the satellite's own wake word, cloud speech-to-text and `--ev`; each attempt is one more paid speech-to-text request and counts toward the daily limit. On path A set it in `/etc/haaland/ortam` |
| `SES_UYARLAMALI_ESIK` | off | `1` = raise the speech threshold with the room's background level |
| `SES_DOKUM_SUZGECI` | on | `0` = do not drop non-speech transcripts ("Nothing.", "ııı", a repeated wake word) |
| `SES_UYANINCA_KIS` | off | `1` = on wake, turn the TV and soundbar down, then back |
| `SES_KISMA_ORANI` / `SES_KISMA_BEKLEME_SN` | `0.35` / `6` | how far down / seconds before turning back up |
| `SES_TV_SUSTUR` | off | `1` = on wake, mute the TV; unmute when the session closes |
| `SES_KONUS_PORT` | `8759` | loopback port for push-to-talk; `0` = off |
| `SES_MIKROFON_YEDEGI` | on | `0` = never switch to this machine's microphone. When on, the switch happens only after a satellite reached in this run counts as lost, and needs `sounddevice` and a microphone. Read only with `--kaynak ag --sohbet` |

Diagnostics and recordings (all off by default; they store audio or text of
what was said, so ask first and turn them off afterwards):

| Name | Meaning |
|---|---|
| `SES_AYIKLA=1` | verbose trace in the log |
| `SES_AYIKLA_KAYIT` | saves every utterance as a WAV file; the launcher and the unit never pass it on |
| `SES_TUR_KAYIT=1` with `SES_TUR_KAYIT_BITIS=<ISO time>` | records wake-to-end-of-turn audio until the end time (at most 31 days ahead); limits `SES_TUR_KAYIT_EN_COK` (turns, 200), `SES_TUR_KAYIT_EN_COK_MB` (300); folder `SES_TUR_KAYIT_KLASOR`. Inspect and delete: `python -m ses.tur_kayit durum` / `sil` from `yazilim/`; path A: `sudo /opt/haaland/app/kurulum/arac.sh ses.tur_kayit durum` |
| `MUZIK_KAYIT=<folder>` | music mode writes the raw audio it analyses |

Music mode (lights follow music; needs `--ev`; the README says it was not
yet tried with real lamps and a real satellite):

| Name | Default | Meaning |
|---|---|---|
| `MUZIK_MODU` | on | `0` = do not set music mode up |
| `MUZIK_PORT` | `8758` | loopback remote control (`python -m arac.muzik_kumanda kapat` turns it off) |
| `MUZIK_LAMBALAR` | the home's WiZ, Yeelight and Hue lights | comma-separated device ids to use instead; start with one lamp |
| `MUZIK_TABAN` / `MUZIK_TAVAN` | | brightness floor / ceiling, 15 to 100 |

Other:

| Name | Default | Meaning |
|---|---|---|
| `EV_PORT` | `8757` | the home server's port on `127.0.0.1` |
| `HAALAND_DURUM_DIZINI` | `$XDG_STATE_HOME/haaland`, else `~/.local/state/haaland` | state directory: launcher logs, chosen voice, turn recordings. Path A: `/var/lib/haaland/.local/state/haaland` |
| `HAALAND_SYSTEMD` | automatic | `1` / `0` = force / forbid the systemd route of `./haaland` |

## Persona

`yazilim/sohbet/karakter.md` is the system prompt, written in Turkish. The
listener reads it again on every turn, so an edit takes effect without a
restart. The code appends two sections on its own: the memory
(`Hafızan`) and the current date and time (`Şu an`).

What can change: the name it calls itself, the tone, the length of answers,
house rules. What must stay:

- the tool names `ev_kontrol`, `hava_durumu`, `hafizaya_not`,
  `oturumu_kapat`, `bana_degil`, spelled exactly;
- the rule to call `ev_kontrol` before claiming that a device did something;
- short answers: every character of a reply is sent to text-to-speech and
  paid for.

The reply language is whatever the persona says ("Türkçe konuşursun" = you
speak Turkish). Changing that line changes the replies only. The
speech-to-text language stays Turkish, so people must still speak Turkish,
and the voices in the list are picked for Turkish.

**A new name.** The file's title and its first sentence ("Sen
Haaland'sın: bu evin sesli asistanısın", you are Haaland, this home's
voice assistant) carry the name. Changing them changes what the assistant
calls itself and answers to in conversation. It does not change:

| Where "Haaland" stays | Effect |
|---|---|
| the satellite's wake word | still "Okay Nabu"; it lives in the firmware |
| the wake word of the microphone form and of `SES_UYANDIRMA=metin` | still "Haaland", matched against a fixed list of spellings (`WAKE_VARYANTLARI` in `yazilim/ses/dinleyici.py`); another word is a code change |
| the spelling hints sent to speech-to-text | "Haaland" is always among them |
| the transcript archive | the assistant's lines are stored as `"kim": "haaland"` |
| the app, the launcher, the service names | named Haaland |

With push-to-talk there is no wake word, so there the new name is all
the human meets. Say this before they expect to call it by the new name.

Ask the human what they want changed, show the edited passage, and let them
approve. Verify by a spoken question; nothing else shows the effect. On
path A the edit goes through the checkout
([below](#changing-tracked-files-on-a-linux-service-install)).

## Voices

`yazilim/ses/sesler.json` lists thirteen ElevenLabs voices under `sesler`,
in the order "sesini değiştir" (next voice) walks through them. Voice ids
are not secrets.

| Nickname | Gender | Speaks Turkish | The file's remark, and the library name |
|---|---|---|---|
| Ahmet (default) | male | natively | calm, deep; "Steady, Confident and Deep" |
| Füsun | female | natively | lively, an advertising voice |
| Adem | male | natively | deep, serious |
| Adil | male | natively | clear, a news reader |
| Erim | male | natively | documentary narrator |
| Ümit | male | natively | cinema narrator |
| Akif | male | natively | clear, professional |
| Ogün | male | natively | documentary, deep |
| Sara | female | with an accent | "Mature, Reassuring, Confident" |
| Alis | female | with an accent | "Clear, Engaging Educator" |
| Cesika | female | with an accent | "Playful, Bright, Warm" |
| Corc | male | with an accent | "Warm, Captivating Storyteller" |
| Brayn | male | with an accent | "Deep, Resonant and Comforting" |

So a wish such as "a calm woman" has no exact match in the list: Füsun is
the only native Turkish female voice and is lively; Sara is the calmest
female voice by its description but has an accent. Say that, let the
human hear both, and offer the third way: any other voice of their own
ElevenLabs account. They pick one in the voice library on the ElevenLabs
site (it filters by language and gender) and copy its voice ID. None of
the voices was heard for this skill.

A comment in `yazilim/ses/tts.py` says the eight native voices are library
voices, which ElevenLabs may refuse over the API on its free plan; the
five accented ones are stock voices. If replies fail with a library voice
(`tts uretilemedi: ...`), try a stock voice before anything else.

Keys of one entry:

| Key | Meaning |
|---|---|
| `takma_ad` | nickname the assistant uses and people say |
| `kimlik` | ElevenLabs voice id |
| `cinsiyet` | `kadin` (female) or `erkek` (male); used by "kadın sesiyle konuş" |
| `dil` | `tr` or `en`: native language of the voice |
| `varsayilan` | `true` on the default voice |
| `soylenis` | spellings speech-to-text may produce for the nickname, lower case |
| `kaynak_ad`, `not` | the voice's name in the library, a remark |

Which voice speaks is decided at each start, first match wins:

1. `SES_TTS_SES=<voice id>` in the listener's environment. Any voice id of
   the account works, also one that is not in the list. Path A: a line in
   `/etc/haaland/ortam`; path C: in front of `./haaland baslat dinleyici`.
2. The voice last chosen by speech, stored in `ses_secimi.json` in the
   state directory (path C `~/.local/state/haaland/`, path A
   `/var/lib/haaland/.local/state/haaland/`). It survives restarts.
3. The first entry with `"varsayilan": true`; with none, the first entry.

So a changed default in the file does nothing while a stored choice
exists (tried: the stored voice stayed until the file was deleted). Clear
it by deleting `ses_secimi.json` and restarting; saying "eski sesine dön"
(back to the default) after the restart does the same.

Choosing by speech, after the wake word or from the app: "sesini değiştir"
(next voice), "kadın sesiyle konuş" / "erkek sesiyle konuş" (next female /
male voice), "Füsun sesiyle konuş" (by nickname), "hangi sesler var" (list
them), "eski sesine dön". Each answer is a paid text-to-speech request.

Changing the default in the file: edit by hand. Remove `"varsayilan":
true, ` from Ahmet's entry and add it to the other entry; these are two
one-line edits. Do not load and re-dump the file with a JSON library:
that rewrites every line, and the file is tracked code that later updates
must merge. Adding a voice is one new entry with the keys above. Check
the result from the checkout root (it prints the default's nickname;
path A: `/opt/haaland/app/yazilim/.venv/bin/python` runs it too):

```
yazilim/.venv/bin/python -c "import sys; sys.path.insert(0, 'yazilim'); from ses import ses_secimi; print(ses_secimi.SesSecimi(durum_dosyasi=None, ortam={}).varsayilan().takma_ad)"
```

The proof in a running listener is the start line `konusma sesi: <name>`.
If the new voice cannot be produced, a choice made by speech is rolled
back and the old voice says so. `python -m sohbet.sesler` (from `yazilim/`,
needs the ElevenLabs key) pre-generates the five fixed phrases into
`yazilim/ses/onay_onbellek/`; without it each phrase is generated the first
time it is spoken. It was not run for this skill (paid request).
`python -m ses.onbellek_isit "Okey"` (from `yazilim/`) does the same,
silently, for the phrases you give it, with the voice and model the
listener uses, so the "Okey" that starts a home-command answer plays
without a wait the first time too. A phrase whose file exists costs
nothing. It must run with the listener's environment (key, `SES_TTS_SES`,
state folder), otherwise it writes a file for another voice that is never
played. Path C: in the shell that has the key. Path A: `kurulum/arac.sh`
does not pass the cloud keys; `yazilim/README.md` ("Önbellek ısıtma")
gives a `systemd-run` command that it marks as not yet tried. Not run for
this skill either.

## Daily limit

`SOHBET_GUNLUK_SINIR` counts speech-to-text calls plus chat calls in one
number; a call that fails still counts. At the limit the assistant says "Bugün çok konuştuk, biraz
dinleneyim. Yarın devam edelim mi?" (we talked a lot today) and makes no
further cloud call that day; push-to-talk answers `durum: "sinir"` as text.
The counter lives in the process: it starts from zero at every listener
start and at the change of date. It is a brake against a runaway loop or a
TV left on, not a budget: it does not know prices, and a restart resets it.
For a real cap the human sets a spending limit in each provider's account.

Rule sentences (music mode, own voice, home commands) are not counted as
chat calls, but the speech-to-text call that transcribed them is. With the
early attempt on, each attempt counts as one more speech-to-text call; at
the limit no attempt is made.

## Chat model

`SOHBET_MODEL` takes a model id of the human's Anthropic account. The
default is the small, fast model the code names. Before changing it, look
up the current model list and prices with the human; do not guess an id. A
wrong id makes every chat turn fail: the assistant says "Of, beynim şu an
çok yorgun" and the log shows `beyin cevap veremedi: ...` (the brain could
not answer). A larger model raises the cost of every chat turn and the
wait before the reply starts.

## Memory and transcripts

| File | What | Remove |
|---|---|---|
| `yazilim/sohbet/hafiza.md` | working memory, at most 4000 characters, sent with every chat turn. Filled by "unutma, ..." (remember that ...) and by a summary when a session closes | edit or delete the file |
| `yazilim/sohbet/arsiv/YYYY-MM-DD.jsonl` | full transcript of every chat turn | delete the files |
| the listener log | `duydum: ...` lines with what was heard | path C: `~/.local/state/haaland/dinleyici.log`; path A: the system journal |
| `yazilim/ses/onay_onbellek/*.mp3` | cached fixed phrases | safe to delete |

On path A these live under `/opt/haaland/app/` and belong to the service
user; use `sudo -u haaland` to list or delete them. `hafiza.md` and `arsiv/`
are in the installer's backups (`/var/lib/haaland/yedek/`, last five).

## Changing tracked files on a Linux service install

`karakter.md` and `sesler.json` are tracked code. The installer copies them
from the checkout to `/opt/haaland/app` on every install and update, so:

- an edit made directly under `/opt/haaland/app` is lost at the next update;
- `sudo kurulum/guncelle.sh --cek` refuses to run while the checkout has
  uncommitted changes (`kaydedilmemis degisiklik var`).

The working routine, in the checkout:

```
git add yazilim/sohbet/karakter.md yazilim/ses/sesler.json
git commit -m "Our persona and voices"
sudo kurulum/guncelle.sh
```

When the requirements files and the selection (`--ses`, tests) are the
same as at the last successful package sync, `guncelle.sh` skips the
package step and prints `bagimlilik dosyalari son esitlemeden beri
degismedi — paket adimi atlandi (internet gerekmedi)` (unchanged, step
skipped, no internet needed), so a persona edit can be placed offline.
When a requirements file or the selection changed, or no sync is on
record (a rebuilt environment), it needs the internet
and without it stops with a `pypi.org` error; run it again when the box
is online. Its second line names the stamp file to delete to force a
sync. It restarts the services that were running, which also loads a
changed voice list.

Later updates, once the local commit exists: `git pull --rebase`, then
`sudo kurulum/guncelle.sh` (without `--cek`, which only fast-forwards and
fails once upstream has moved). A conflict in `karakter.md` during the
rebase is the human's to resolve: show both versions and ask. The commit
stays on this machine; do not push it anywhere.
