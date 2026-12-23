# Sentences and how they are routed

Every transcript goes through the same four layers, whether it came from
the satellite or from push-to-talk. The first layer that matches takes it.
`scripts/route_sentence.py` calls the same three rule matchers with a text
and shows the result without executing anything; use it for every sentence
below with the real home's device names.

```
PY SKILL_DIR/scripts/route_sentence.py "salon ışığını kapat" "saat kaç"
```

`PY` and `SKILL_DIR` are the placeholders of SKILL.md, stage 1. The first
output line names the device source and the Haaland copy whose rules were
used.

| Where the devices come from | Add |
|---|---|
| the home server on port 8757 (default) | nothing |
| a home server on another port, or the demo (8780) | `--server http://127.0.0.1:PORT` |
| no running server | `--devices ev/cihazlar.json`, and `--routines ev/rutinler.json` for routine triggers |

Only `--devices` carries a vacuum's room map, so room-cleaning sentences
are evaluated only in that form. On a Linux service install the files are
under `/opt/haaland/app/ev/` and the command runs as the service user.

## Contents

- [The order](#the-order)
- [Sentences that were dry-run for this skill](#sentences-that-were-dry-run-for-this-skill)
- [Rules worth knowing](#rules-worth-knowing)
- [Reading a turn in the log](#reading-a-turn-in-the-log)

## The order

| # | Layer | Code | Word limit | Needs | Cloud |
|---|---|---|---|---|---|
| 0 | not speech: dropped | `yazilim/ses/dokum_suzgeci.py` | whole sentence is noise | listener on the satellite | none |
| 1 | music mode | `yazilim/ses/muzik_modu.py` `komut_coz` | 7 | `--ev` | none |
| 2 | the assistant's own voice and volume | `yazilim/ses/ses_komut.py` `eslestir` | 8 | | text-to-speech for the confirmation |
| 3 | home command | `ev/komut_ev.py` `eslestir`, asked through the home server's `POST /komut` | 6 | `--ev` and a running home server | text-to-speech for the confirmation |
| 4 | chat | `yazilim/sohbet/beyin.py` | none | `--sohbet` | Claude, then text-to-speech |

A sentence longer than the limit never matches that layer. Without
`--sohbet` a sentence that no rule takes is transcribed, logged and
dropped. If the home server is down, layer 3 is skipped silently and the
sentence falls to chat.

Early attempt (`SES_ERKEN_DENEME=1`, off by default and in the Linux unit;
satellite turns with the satellite's own wake word only, cloud
speech-to-text and `--ev`): while a sentence goes on past 3, 4.5 and 6
seconds, the speech so far is transcribed in the background. If the text
is not empty, passes the transcript filter (layer 0) and its last word ends
at least 0.6 seconds before the audio does (the speaker paused), it is sent
to the home server's `POST /komut/dene`, which only says whether layer 3
would match and runs nothing. On a match the turn ends with that text,
which is then routed as usual. A part that fails any of these checks
changes nothing and the turn goes on, so an attempt never sends anything
to chat by itself. But if the real `POST /komut` for a matched part then
fails (timeout, server error), that text falls through to chat like any
unmatched sentence.

Layer 0 drops a transcript only when the whole of it is a known
hallucination ("Nothing."), a filler sound ("hmm", "ııı") or the wake word
repeated ("Okay Nabu. Okay Nabu."). One-word commands ("Kapat.") pass.

## Sentences that were dry-run for this skill

Run with `route_sentence.py` against the demo home's fake devices. The
device names are the demo's; a real home has its own.

| Sentence | Meaning | Result |
|---|---|---|
| "gece lambasını aç" | turn on the night lamp | home: `ac` on that lamp |
| "salon ışığını kapat" | turn off the living-room light | home: `kapat` on every light in that room |
| "bütün ışıkları kapat" | turn off all lights | home: `kapat` on every light |
| "ışığı aç" | turn the light on | home: `ac` on **every** light |
| "salonun ışığını yüzde 30 yap" | living-room light to 30 % | home: `parlaklik` 30 |
| "klimayı 22 derece yap" | air conditioner to 22 degrees | home: `sicaklik_ayarla` 22 |
| "süpürgeyi başlat" | start the vacuum | home: `supur` |
| "kahve yap" | make coffee | home: `kahve_yap` (prepares the machine; the drink is started from the panel) |
| "televizyonun sesini kıs" | turn the TV down | home: `ses_kis` on the TV |
| "sesi kıs" | turn the sound down | home: `ses_kis` on the TV |
| "sesini 15 yap" | set its volume to 15 | home: `ses` 15 on the TV |
| "iyi geceler" | good night | home: the routine with that trigger phrase |
| "yarın hava nasıl" | how is the weather tomorrow | home: weather answer |
| "sesini kıs" | turn yourself down | own voice: one step down |
| "sesini yüzde 40 yap" | set your volume to 40 % | own voice: level 40 |
| "sesini değiştir" | change your voice | own voice: next voice |
| "Füsun sesiyle konuş" | speak with Füsun's voice | own voice: by name |
| "hangi sesler var" | which voices are there | own voice: lists them |
| "müzik modunu aç" / "müzik modunu kapat" | music mode on / off | music mode |
| "ışıkları kapatsana" | turn the lights off, will you | home: `kapat` on every light (everyday form of "kapat") |
| "salon ışığını kapatır mısın" | would you turn off the living-room light | home: `kapat` on every light in that room |
| "ışıkları yak" | light the lights | home: `ac` on every light ("yak" / "söndür" work for lights only) |
| "filmi durdur" | stop the film | home: `duraklat` (pause) on the TV |
| "televizyonu devam ettir" | let the TV carry on | home: `oynat` (play) on the TV |
| "turn off the lights" | (English) | home: `kapat` on every light |
| "volume up" / "set volume to 20" | (English) | home: `ses_yukselt` / `ses` 20 on the TV |
| "dim the lights" | (English) | home: `parlaklik_kis` on every light |
| "Pause TV" | (English) | home: `duraklat` on the TV |
| "can you turn on the tv" | (English, outside the fixed patterns) | chat |
| "televizyonu durdurma" | do not stop the TV | chat (negations do not match) |
| "klima açık mı" | is the air conditioner on | chat (Claude asks its home tool) |
| "saat kaç" | what time is it | chat |
| "bana bir fıkra anlat" | tell me a joke | chat |
| "görüşürüz" | goodbye | chat; closes the session |
| "lütfen salondaki bütün ışıkları şimdi hemen kapat" | seven words | chat (over the six-word limit; Claude may still do it through its tool) |

## Rules worth knowing

**Home commands.** The matcher looks for, in this order: a routine's trigger
phrase (`tetik` in the routine; spaces are ignored, so "Goodnight" matches
"good night"), a weather question, a few fixed two-word patterns, volume
with a number, light brightness and colour, vacuum commands, air-purifier
mode and fan speed, TV pause and play, then the general verbs: "aç" (on),
"kapat" (off), "kıs" (lower), "yükselt" (raise), "yap" (set, with a
number: air-conditioner temperature), "pişir" (brew), "süpür" (vacuum). A
device is found by its name (`ad`), an alias (`takma_adlar`), or its kind
together with a room. A sentence that names only a kind goes to every
device of that kind.

**Everyday forms.** Before matching, a closed list of everyday verb forms
is reduced to the plain verb: "kapatsana", "kapatıver", "kapatılsın",
"kapansın" and the polite question "kapatır mısın" / "açabilir misin" all
count as "kapat" / "aç", and the same for "kıs", "yükselt", "durdur",
"başlat" and a few more. Only whole words on the list count; negations
("açma"), past forms ("açtın mı"), questions about state ("açık mı") and
"kapansın mı" do not match. "yak" (light) and "söndür" (put out) work for
lights only: "ışıkları yak" turns them on, "mumu yak" goes to chat.

**TV pause and play.** "televizyonu durdur", "filmi durdur", "videoyu
durdur" pause the TV (`duraklat`, not stop); "televizyonu devam ettir",
"filme devam et", "filmi başlat" play it (`oynat`). The TV, or a film,
series or video, must be named: "durdur" alone or "müziği durdur" goes to
chat. The TV's driver needs these two actions (today `webos`).

**English patterns.** A fixed set of whole sentences is understood, each
rewritten to its Turkish sentence first: "turn|switch on|off X" and
"turn|switch X on|off" (X is "tv", "television", "lights", "all lights" or
one device's whole name or alias), volume ("volume up", "turn down the
volume", "louder", "quieter", "mute", "unmute", "mute the tv", "set volume
to 20", "volume 20"), brightness ("dim the lights", "brighten the lights",
"set X to 30 percent"), exactly "Pause TV", "Play TV" or "Resume TV", and
wrappers around a routine trigger ("start movie mode", "turn on movie mode"
for a routine whose trigger is "movie mode"; "turn off movie mode" and
"stop movie mode" only for a trigger "movie mode off"). "the", "please" and
"my" are skipped; any other extra word ("can you", "it", "and", "now")
sends the sentence to chat. Numbers only as digits. A pattern counts only
when its Turkish sentence ends in the kind of action the pattern names in
this home; otherwise it goes to chat. In the sample registry
(`ev/cihazlar.ornek.json`) "televizyonun sesini kapat" switches the TV off,
so "mute" and "mute the tv" go to chat there, while "volume up" turns the
soundbar up. Speech-to-text runs in Turkish, so whether a spoken English
sentence arrives in English depends on it.

Give devices names that are easy to say and that speech-to-text spells
consistently; add the spellings it produces as aliases (`adding-devices`
covers the device file). The listener passes device names and aliases to
cloud speech-to-text as spelling hints, read once at start.

**Whose volume?** "sesi**ni** kıs", "sesi**ni** aç", "sesi**ni** yüzde 40
yap" with no other noun mean the assistant's own speaker. As soon as the
sentence names a device or a kind (TV, soundbar, music, film, a device
name), uses "onun / bunun / şunun" (its), or has the form "X'in sesini", it
is a home command. Bare "sesi kıs / sesi aç / sesi 15 yap" and a number
without "yüzde" (percent) go to the TV or soundbar. "sesini kapat" is left
to the home layer on purpose (it mutes the TV). The command verb must end
the sentence: "sesini kısar mısın" works, "sesini mi kıstın" is chat. The
assistant's own volume works only with the satellite's speaker; asked
from the app without a satellite it answers that it cannot set the level.

**Music mode.** The sentence must contain "müzik" (or "disko") together
with "mod" or "ışık" (light). Style words: "enerjik", "tekno", "parti"
(energetic); "sakin", "romantik" (calm); "nötr"; "otomatik". Negations
("açma") and questions ("açık mı") do not match. While the mode is on,
speech-to-text and chat are off; it ends by the wake word, the device's
centre button, `python -m arac.muzik_kumanda kapat` from `yazilim/`, or
five minutes of silence. The README marks music mode as not yet tried with
real lamps and a real satellite.

**Chat.** Claude gets five tools: `ev_kontrol` (any device action or
state), `hava_durumu` (weather), `hafizaya_not` (remember a note),
`oturumu_kapat` (close the session), `bana_degil` (this was not meant for
me: stay silent). The first two exist only with `--ev`. A session keeps
about twenty turns and closes after `SOHBET_ZAMANASIMI_SN` seconds of
silence or on a goodbye.

## Reading a turn in the log

| Log line | Meaning |
|---|---|
| `uyandim` | the satellite detected the wake word |
| `duyuyorum...` | speech started |
| `duydum: <text>` | the transcript (`telefondan duydum:` for push-to-talk) |
| `zaman: stt 0.62 sn \| yol ev \| ev 0.41 sn \| soz 0.95 sn` | timing of the sentence, one line each: `stt` transcription; `yol` (route) the layer that took it (`muzik`, `ses`, `ev`, `sohbet`; `-` not routed: empty or filtered, `yok` no match, `hata` error); `ev` / `ev-yok` the home server call (matched / not matched; a device action finishes inside it); `soz` speaking the reply; `yonlendirme` (routing) the total of other routes; `claude arkada` the chat reply is still running in the background. A push-to-talk turn adds `claude` and ends with `\| telefon` |
| `erken deneme: +3.0 sn'de yakalandi (...)` / `erken deneme: +3.0 sn, olmadi (<reason>...)` | early attempt: caught at that second / did not catch (reasons: `bos` empty, `suzgec` filtered, `zaman yok` no word timing, `soz suruyor` still speaking, `eslesmedi` no match, `hata` error); `bayat, yok sayildi` the sentence had already ended. Each line stands for one paid speech-to-text request |
| `soz degil (<reason>), yok sayildi` | layer 0 dropped it; reasons `uydurma` (hallucination), `dolgu` (filler), `noktalama` (punctuation only), `uyandirma` (wake word) |
| `bana soylenmedi (TV?)` | Claude called `bana_degil` |
| `seviyeler: ...`, `arka plan: taban ...` | loudness of the turn and the measured background, written when a turn closes |
| `konusmaci secimi: N konusmaci, secilen ...` | speaker selection picked one of N speakers |
| `sozum kesildi` | a reply was interrupted (barge-in) |

To find out why a spoken sentence did something unexpected: copy the text
after `duydum:` into `route_sentence.py`. If the text is wrong, the problem
is hearing or transcription. If the text is right and the layer is not what
the human expected, the sentence needs rephrasing, the device needs an
alias, or the routine needs a trigger phrase.
