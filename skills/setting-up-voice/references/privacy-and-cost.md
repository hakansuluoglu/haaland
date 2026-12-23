# Privacy, access and cost

Read this before stage 3 and say it to the human in plain words. All of it
is taken from the code. None of it was observed on the wire for this skill:
no real request to either provider was made.

## Contents

- [What leaves the house](#what-leaves-the-house)
- [When audio is sent](#when-audio-is-sent)
- [What stays on the server](#what-stays-on-the-server)
- [What the listener opens on the home network](#what-the-listener-opens-on-the-home-network)
- [Who can do what by voice](#who-can-do-what-by-voice)
- [What drives the cost](#what-drives-the-cost)
- [Ways to send and spend less](#ways-to-send-and-spend-less)
- [Questions to ask the human](#questions-to-ask-the-human)

## What leaves the house

| To | When | What |
|---|---|---|
| ElevenLabs (speech-to-text) | `SES_STT=bulut`: every utterance; with `SES_ERKEN_DENEME=1` also up to three earlier parts of a satellite utterance longer than 3 seconds | the audio of the utterance (or of the part); a list of spelling hints: "Haaland", the command words, and the **names and aliases of the home's devices**; the language code |
| ElevenLabs (text-to-speech) | `SES_TTS=bulut`: every spoken reply | the text of the reply or confirmation, and the voice id |
| Anthropic (Claude) | `--sohbet`: every sentence no rule layer took | the transcript; the recent turns of the session (about twenty); the persona file; the memory file `hafiza.md`; the date and time; with `--ev` the tool definitions, which carry **device ids, names, rooms and available actions**; the results of tool calls (device states, weather text) |
| Anthropic (Claude) | when a chat session closes | the session's conversation again, to be summarised into the memory file |
| Open-Meteo | a weather question | the home's coordinates (`EV_KONUM`), sent by the home server; no account |
| GitHub | once, at install | download of the Silero VAD model; during the firmware build, downloads of the firmware's components, sounds and wake-word models |
| Hugging Face | once, only with local speech-to-text | download of the faster-whisper model |

Not sent by the voice add-on: device tokens and other secrets from
`ev/gizli.json`, camera images, the allow list. No Home Assistant account is
involved. How the two providers store or use what they receive is set by
their own terms and the account's settings; the human reads those. Do not
state retention or training policies from memory.

A sentence handled by a rule layer (music mode, own voice, home command)
never reaches Claude. With cloud speech-to-text its audio still went to
ElevenLabs, and its spoken confirmation still goes to text-to-speech.

## When audio is sent

| Input | What is captured |
|---|---|
| Satellite, default (`SES_UYANDIRMA=cihaz`) | nothing until the device itself detects "Okay Nabu"; then audio until the end of the turn. A reply ending in a question opens one follow-up turn without the wake word (at most two in a row) |
| Satellite with `SES_UYANDIRMA=metin` | the device streams continuously; every speech burst in the room is transcribed to look for "Haaland" |
| Push-to-talk | only the recording the person made by holding the button (0.1 to 30 seconds) |
| This machine's microphone with `--sohbet` | about the first two seconds of every speech burst are transcribed to look for "Haaland"; the rest only if it was found |
| Music mode | the satellite streams while the mode is on; the audio is analysed on the server and not transcribed |

A TV or a visitor saying something close to the wake word starts a turn
like anyone else. The chat layer has a tool, `bana_degil` (not meant for
me), by which Claude can decide a sentence came from the TV and stay
silent; by then the sentence has already been transcribed and sent.

## What stays on the server

| Where | What | Kept until |
|---|---|---|
| `yazilim/sohbet/arsiv/YYYY-MM-DD.jsonl` | full transcript of every chat turn | someone deletes it |
| `yazilim/sohbet/hafiza.md` | what the assistant "remembers" about the household, at most 4000 characters | edited or deleted |
| the listener log | `duydum: ...` (heard) and `telefondan duydum: ...` (heard from the phone) lines with transcripts | launcher: a log over 1 MB is set aside as `.1` at the next start; path A: the system journal's own limits |
| `yazilim/ses/onay_onbellek/` | MP3s of fixed phrases | deleted |
| optional recordings (`SES_AYIKLA_KAYIT`, `SES_TUR_KAYIT`, `MUZIK_KAYIT`) | raw audio from the room | off by default; see [settings.md](settings.md) |

All of these are git-ignored. On a Linux service install they belong to the
service user and are mode 600. The memory and the archive are included in
the installer's backups under `/var/lib/haaland/yedek/`.

To forget everything: stop the listener, delete `hafiza.md`, the files in
`arsiv/`, and the log; then start it again. Deleting data held by the
providers is done in their dashboards, if they offer it.

## What the listener opens on the home network

The home server's panel port is covered by `setting-up-haaland`. The
listener adds these, all read from the code:

| What | Where | Who can reach it |
|---|---|---|
| push-to-talk port (`SES_KONUS_PORT`, 8759) and music-mode remote (`MUZIK_PORT`, 8758) | `127.0.0.1` only | programs on the server itself |
| clip server: each spoken reply is offered to the satellite as an MP3 under a random, unguessable name, at most 8 clips held in memory | the server's home-network address (the one that faces the satellite), a port the system picks | any device on the home network that knows the full address of a clip. There is no access check. With the app-only placeholder file it binds to `127.0.0.1` |
| music mode, while it is on | one listening TCP socket per Yeelight lamp, on the home-network address | the lamp connects back to it |

Music mode talks to the lamps directly, not through the home server: it
reads `ev/cihazlar.json` and `ev/gizli.json` (for the Hue key) itself. The
listener process therefore can read the home's device secrets, although
it sends none of them to a cloud. Never forward any of these ports.

## Who can do what by voice

- The listener talks to the home server from `127.0.0.1`, which the server
  treats as the administrator (`yonetici`). So **anyone whose voice reaches
  the satellite acts as an administrator**: every device, every routine,
  private (`ozel`) devices such as cameras included. There is no voice
  recognition of persons and no PIN.
- Claude's `ev_kontrol` tool lists every device with its actions. Only a
  few actions that drivers reserve for a device's own panel page are left
  out (for example the vacuum's "finish the job").
- There is no per-device switch that keeps a device out of voice control.
  A device that must not be reachable by voice should not be in Haaland on
  a server that has a satellite.
- One built-in exception: brewing a coffee drink is accepted only from
  another device on the home network. By voice the machine is prepared and
  the assistant says to start the drink from the panel.
- Push-to-talk from the app is different: the phone must be on the allow
  list; a guest gets 404. A phone at the household level (`ev_halki`) talks
  with that level's reduced rights. An app-only setup (no satellite) has
  no open microphone in the house at all.
- A voice from outside a window, a TV or a video call can speak commands.
  Place the satellite with that in mind, and think about which devices the
  home has (door locks, garage doors and the like deserve a second thought).

## What drives the cost

This skill gives no prices. Both providers bill by use and change their
prices; send the human to the two current pricing pages. The price comments
in the source code are a snapshot and must not be quoted.

| Meter | Grows with | Notes |
|---|---|---|
| ElevenLabs speech-to-text | seconds of audio transcribed | one request per utterance; with `SES_UYANDIRMA=metin` or the local microphone, far more audio; with the early attempt (`SES_ERKEN_DENEME=1`) up to three more requests for a satellite utterance longer than 3 seconds, each sending the speech so far |
| ElevenLabs text-to-speech | characters spoken | every reply and confirmation; fixed phrases are cached after first use |
| Anthropic | tokens in and out per chat turn | each turn re-sends the persona, memory, tool definitions and recent turns, so a home with many devices costs more per turn; a tool call adds a second round; a larger `SOHBET_MODEL` costs more; closing a session adds one summary call |

Free: the rule layers, the VAD, wake-word detection on the satellite, music
mode, weather.

The setups ranked by what they send to the paid services, least first.
No amounts: only the human can put the providers' current prices on it.

| Setup | Speech-to-text hears | Text-to-speech speaks | Claude gets |
|---|---|---|---|
| App only (push-to-talk) | only recordings made while the button is held | every reply | sentences no rule took |
| Satellite, wake word on the device (default) | every turn after "Okay Nabu", false wakes from a TV or guests included | every reply | the same, plus TV sentences that woke it |
| `SES_UYANDIRMA=metin`, or this machine's microphone | part of every sound in the room | as above | as above |

Within each setup the bill is lowest with: home commands phrased for the
rule layers (no Claude), the default small chat model, the persona's
short answers (fewer characters spoken), a low daily limit, and a
spending limit in both provider accounts. Local engines (`SES_STT=yerel`,
`SES_TTS=yerel`) cost nothing at ElevenLabs but are no service form, the
local speech-to-text model was weak in this skill's test, and the app
then gets no reply audio. A listener without `--sohbet` needs no
Anthropic account and answers only what the rule layers understand; no
launcher or unit starts that form (see "Run forms" in
[settings.md](settings.md)).

## Ways to send and spend less

- Phrase home commands the way the rule layer understands them (six words
  or fewer; test with `scripts/route_sentence.py`): they skip Claude.
- Give routines a trigger phrase (`tetik`), so one short sentence does a
  whole scene without Claude.
- Keep `SES_UYANDIRMA=cihaz`.
- Lower `SOHBET_GUNLUK_SINIR` for the first weeks and watch both dashboards.
  It counts calls, failed ones included, not money.
- Prefer the app's button to a satellite in a room with a TV.
- Keep the persona's "short answers" rule.
- Set a spending limit in each provider's account. The daily limit in
  Haaland is a brake, not a budget.
- Local engines (`SES_STT=yerel`, `SES_TTS=yerel`) keep audio and reply text
  at home, but only in a foreground run, and the local speech-to-text model
  was weak on short Turkish commands in this skill's test.

## Questions to ask the human

1. "Is it acceptable that what is said after the wake word goes to
   ElevenLabs as audio and to Anthropic as text, together with the names of
   your devices and rooms?"
2. "Who else is in earshot of the satellite: children, guests, a flatmate, a
   TV? All of them can control every device."
3. "Is there a device nobody should be able to switch by voice?" If yes,
   say that Haaland cannot exclude a single device from voice, and decide
   together: no satellite in an open room, or that device stays out.
4. "Do you want conversations kept on the server? They are, by default."
5. "What daily limit do you want to start with?"
