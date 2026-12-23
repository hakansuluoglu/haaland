# Voice troubleshooting

Start every case the same way: status, then the last log lines, then the
readiness check. Quote log lines sparingly; they contain what people said.

```
./haaland durum
./haaland kayit dinleyici -n 60
yazilim/.venv/bin/python SKILL_DIR/scripts/check_voice.py
```

`SKILL_DIR` is the skill's directory (SKILL.md, stage 1). On a Linux
service install: `/opt/haaland/app/haaland durum`,
`sudo journalctl -u haaland-dinleyici -n 60 --no-pager`, and the check as
`sudo -u haaland /opt/haaland/app/yazilim/.venv/bin/python /opt/haaland/app/skills/setting-up-voice/scripts/check_voice.py`.
There `haaland kayit dinleyici` without `sudo` prints `-- No entries --`
and then `Kayit bos gorunuyor; bu kullanici servisin kaydini goremiyor
olabilir. Sudo ile calistir: sudo ./haaland kayit dinleyici` (the log
looks empty; this user may not be able to see it): an ordinary user may
not read the journal. When the home server is not on port 8757, add
`--server http://127.0.0.1:PORT` to the check.

Do not start the listener by hand to "see what it says". `--help` prints
its options; any other invocation starts it for real
([settings.md](settings.md), "Entry points").

## Contents

- [The listener does not start](#the-listener-does-not-start)
- [It does not wake](#it-does-not-wake)
- [It wakes but does not act](#it-wakes-but-does-not-act)
- [Sentences are cut off or close late](#sentences-are-cut-off-or-close-late)
- [TV, music and other voices](#tv-music-and-other-voices)
- [Wrong language, wrong words](#wrong-language-wrong-words)
- [No sound, or sound from the wrong place](#no-sound-or-sound-from-the-wrong-place)
- [Chat problems](#chat-problems)
- [What the assistant says and what it means](#what-the-assistant-says-and-what-it-means)
- [Start-up log lines](#start-up-log-lines)
- [How far these were verified](#how-far-these-were-verified)

## The listener does not start

| What you see | Cause | Do |
|---|---|---|
| `yazilim/.venv/bin/python: No such file`; `./haaland` says `yazilim/.venv yok` | no environment in this checkout: a Linux service install keeps its own under `/opt/haaland/app`, or the server was never set up here | SKILL.md stage 1: find the path first |
| `pip install` answers `No module named pip` | the environment was made with uv | `uv pip install --python yazilim/.venv/bin/python -r requirements-ses.txt` |
| `./haaland durum` shows `bu kopyadan degil, kodun baska bir kopyasindan calisiyor: DIR (PID n)`, or `2 KOPYA calisiyor` with one folder per PID | a process of another copy of the code at `DIR` is running | ask the human which copy is the real one and work there. Do not run the `./haaland yeniden ...` the line suggests: it stops the other copy. Never start a second server or listener |
| `./haaland baslat dinleyici` prints `cihaz.json okunamadi ...` | no readable satellite file in this copy | SKILL.md stage 5a or 5b (path A: step 6 of [satellite.md](satellite.md) places the file) |
| ... prints `ElevenLabs anahtari bulunamadi ...` | no key in the environment or in a shell profile `export` line | stage 6; the human starts it from a terminal that has the key |
| ... prints `Claude girisi yok ...` | no `ANTHROPIC_API_KEY` in the environment and no login profile | stage 6 |
| `anahtar-gir.sh` prints `HATA: deger cok kisa ... hicbir sey yazilmadi` | the pasted value is too short to be a key; nothing was written | the human pastes the whole key again |
| `./haaland durum` shows `kurulu degil` (not installed) for the listener | `cihaz.json` is missing; the launcher treats voice as not set up | stage 5a or 5b |
| a script prints `no Haaland copy found`, `the current directory is not inside a Haaland copy`, or checks another folder than you meant | the read-only scripts look at the copy whose `yazilim/.venv` runs them, then at the current directory; `satellite_files.py` only at the current directory | `cd` to the checkout root, or pass `--repo DIR` |
| `baslayamadim, ayar eksik (cikis kodu 78): cihaz.json yok ...` | `--kaynak ag` without the file | stage 5a or 5b |
| `... cihaz.json okunamadi (gecerli JSON degil)` / `cihaz.json'da eksik alan: ...` | broken file / missing field | a missing address: `satellite_files.py --address A`. A broken file: remove it, then `satellite_files.py --esphome-dir DIR --address A` (or `--secrets FILE`) recreates it with the flashed key |
| `... bulut STT icin ELEVENLABS_API_KEY gerekli` (or `bulut TTS`) | engine set to `bulut` without a key | path A: `anahtar-gir.sh`; path C: the key in the environment |
| `... SES_STT 'yerel' ya da 'bulut' olmali: <x>` | a misspelt engine name | fix the setting |
| `... yerel STT icin 'faster-whisper' kurulu degil` | local speech-to-text chosen (the default outside the service form) and the package is absent | install `faster-whisper`, or set `SES_STT=bulut` |
| `... mikrofon acilamadi` | no `--kaynak ag` and no usable microphone or permission | add `--kaynak ag`, or install `sounddevice` and allow the microphone |
| `durum` shows `HATA ile kapandi (exit-code, cikis kodu 78)` | one of the above; systemd does not retry 78 | fix, then `sudo systemctl restart haaland-dinleyici.service` |
| `durum` shows `baslatma siniri doldu` (systemd: `start-limit-hit`) | more than five starts within five minutes | fix the cause, then `sudo systemctl reset-failed haaland-dinleyici.service && sudo systemctl start haaland-dinleyici.service` |
| `ses dugumune baglanilamadi (N. deneme)` every minute, once `ses dugumune bu calismada hic baglanilamadi — bu makinenin mikrofonuna gecilmez ...`, and `cihaz.json` is the app-only placeholder | expected: no satellite exists. A satellite never reached in this run never makes the listener open this machine's microphone | nothing. See "Without a satellite" in [push-to-talk.md](push-to-talk.md) |
| `ses dugumu koptu — bu makinenin mikrofonuna geciyorum` and no `mikrofona erisilemedi` after it | a satellite reached earlier in this run counts as lost, and the listener took this machine's microphone (`sounddevice` and a microphone present; path C only) | stop the listener. To rule it out: `SES_MIKROFON_YEDEGI=0` ([settings.md](settings.md)), or uninstall `sounddevice` |
| Starts, then `telefon ucu acilamadi (127.0.0.1:8759 ...)` | the push-to-talk port is taken, usually by a second listener | `./haaland durum`; stop the extra copy |
| The service takes up to a minute to start | the unit waits up to 60 s for the home server's port, then starts anyway, without the home tool if the server is still down | start or fix `haaland-ev.service`, then restart the listener |

## It does not wake

| Check | How |
|---|---|
| Is the listener running and connected? | log has `ses dugumu: baglandi` (connected) and `ses dugumu: uyandirma sozcugu bekleniyor (Okay Nabu)` (waiting for the wake word) |
| Log repeats `ses dugumune baglanilamadi (N. deneme)` | address changed, device off, or not on the Wi-Fi: [satellite.md](satellite.md), "When the address changes". Normal with the app-only placeholder file |
| Device reacts to the wake word (light, sound) but the log shows no `uyandim` (woke) | the listener is not connected (rows above), or another listener holds the device |
| Device shows no reaction at all, or its light ring shows red | the mute switch on the side of the device is on: slide it back. Otherwise power; say "Okay Nabu" (not "Haaland") from a few metres, facing it |
| Using this machine's microphone | there the sentence must begin with "Haaland"; the wake word "Okay Nabu" belongs to the satellite |
| A second listener somewhere | only one may hold the satellite; check other machines and old manual starts |

## It wakes but does not act

| Log | Meaning | Do |
|---|---|---|
| `uyandim`, then no `duydum:` | no speech detected after the wake word | speak right after the device reacts; check distance and noise |
| `duydum:` with the wrong text | transcription | next two sections |
| `duydum:` right, wrong or no action | routing or device | `route_sentence.py "<that text>"` (add `--server http://127.0.0.1:PORT` when the server is not on 8757); then test the device in the panel |
| `soz degil (...), yok sayildi` | the transcript was judged noise and dropped | repeat the sentence; if real one-word commands are dropped, `SES_DOKUM_SUZGECI=0` |
| `bana soylenmedi (TV?)` | Claude decided the sentence was not meant for it | rephrase as a clear request; check the persona if it happens often |
| Home command answered "*device* cevap vermedi", or "Okey, ama *device* cevap vermedi" | matched, but the device (or one of several) did not answer | a device problem: `adding-devices` |
| Home command answered "*device* bunu yapamıyor" | matched, but the device cannot do that action (colour on a white-only bulb); the device is fine | name a device that can, or another action |
| Answer "Ev ağında değilim; cihazlara ulaşamam" | the home server has no home-network address | the server's network, not voice |
| `telefon turunda sorun: ...` | a push-to-talk turn failed; the reason follows (speech-to-text key, network, provider) | fix the reason; the app got `durum: "hata"` |
| New device not known to chat | the device list is read at start | restart the listener; look for the id in `ev araci Claude'a tanitildi: ...` |
| Log shows `ev sunucusu kapali ya da cihaz yok` at start | the home server was down or empty when the listener started | start the server, restart the listener |

## Sentences are cut off or close late

How the end of speech is found: loudness plus the Silero VAD model, with an
upper limit of 8 seconds per sentence. Every closed turn logs
`seviyeler: ...` (levels) and `arka plan: taban ...` (background floor);
with the adaptive threshold off, the line also says what the thresholds
would have been with it on.

| Symptom | Likely cause | Do |
|---|---|---|
| Log has `VAD'siz devam: enerji esigi kullanilacak` | the VAD model is missing | download it (SKILL.md stage 4), restart |
| Turn stays open for seconds after the sentence, steady noise in the room (fan, purifier) | background counted as speech | `SES_UYARLAMALI_ESIK=1` (already on in the Linux unit) |
| Turn stays open to the 8-second limit with TV or music on | speech-like background | next section |
| First word loud, rest quiet, and the sentence is cut | adaptive threshold in a noisy room | speak evenly; or `SES_UYARLAMALI_ESIK=0` and compare |
| Long pause in the middle of a sentence ends it | by design, a pause closes the sentence | say it in one go; long requests go better through push-to-talk |
| The first word is missing | spoke before the device was ready | wait for the device's reaction after the wake word |

Change one setting at a time and compare the `seviyeler` and `arka plan`
lines of a few turns before and after.

## TV, music and other voices

The satellite cancels the echo of its own speaker only. Sound from a TV or
another speaker reaches the microphones like any voice.

| Tool | Setting | What it does | Limit |
|---|---|---|---|
| Speaker selection | `SES_STT_KONUSMACI=1` (on in the Linux unit) | the same transcription request also separates speakers; the loudest one is kept | if the TV is louder at the device than the person, the TV wins |
| Silent "Efendim?" | `SES_EFENDIM=0` (set in the Linux unit) | no spoken "Efendim?" each time a TV sentence is rejected | none |
| Turn the TV down on wake | `SES_UYANINCA_KIS=1` | lowers TV and soundbar volume to `SES_KISMA_ORANI` of the current value, restores it `SES_KISMA_BEKLEME_SN` seconds after the reply | per the README's measurement, when the sound comes from a soundbar over HDMI ARC, changing the TV's volume does not change what is heard |
| Mute the TV on wake | `SES_TV_SUSTUR=1` | mutes the TV on wake, unmutes when the session closes | the picture goes silent for the whole exchange |
| Early attempt | `SES_ERKEN_DENEME=1` (off, also in the Linux unit) | meant for when the TV keeps the sentence from ending, but runs on any satellite sentence longer than 3 seconds: the speech so far is transcribed at 3, 4.5 and 6 seconds; a home command found in a part that ends in a pause runs without waiting for the 8-second limit | a part is only checked against the home commands and never goes to chat by itself, but a matched part falls through to chat if the real home command call then fails; up to three more speech-to-text requests per long sentence, each counted in the daily limit; a misheard part that happens to match can switch the wrong device. Needs the satellite's own wake word, cloud speech-to-text and `--ev` |
| Not-for-me tool | built in | Claude may answer a TV sentence with silence | costs a transcription and a chat call each time |
| Placement | | move the satellite away from the TV's speakers and closer to where people sit | |

The two TV volume settings (turn down, mute) need `--sohbet --ev` and a TV
that is a device in Haaland.
If both are set, turning down wins. Ask before enabling either: they change
the TV's volume on their own. If the listener is killed while the volume
is lowered, it stays lowered.

False wakes from the TV cannot be tuned in Haaland: the wake word is
detected inside the device.

## Wrong language, wrong words

| Symptom | Cause | Do |
|---|---|---|
| People speak English or another language and the transcript is nonsense | speech-to-text is fixed to Turkish (`language_code: "tr"` in `yazilim/ses/stt.py`, `language="tr"` for the local model). There is no setting | speak Turkish. Supporting another language is a code change in the places listed under "Türkçeye özgü olanlar" in `yazilim/README.md` |
| Turkish commands transcribed badly | local speech-to-text (`SES_STT=yerel`, model `small`) | `SES_STT=bulut`; a larger `SES_STT_MODEL` may help but was not tried and answers later |
| A device name is always misspelt | the name is unusual for the transcriber | add the misspelling as an alias (`takma_adlar`) of the device, or rename the device; restart the listener so the hints are reloaded |
| The reply is in the wrong language | the persona decides the reply language | `yazilim/sohbet/karakter.md` |
| The reply is right but pronounced oddly | an accented stock voice, or a voice not made for the language | choose another voice ([settings.md](settings.md), "Voices") |
| Its own name is not recognised (microphone mode) | "Haaland" is matched against a fixed list of spellings (`WAKE_VARYANTLARI` in `yazilim/ses/dinleyici.py`) | use the satellite, or extend the list in code |

## No sound, or sound from the wrong place

| Log | Meaning | Do |
|---|---|---|
| `ses dugumu: cevaplar dugumun hoparlorunden calinacak` at start | normal: replies go to the satellite's speaker | |
| `ses dugumu calmaya baslamadi, bu makineden caliyorum` | the satellite did not fetch the reply audio | the satellite must be able to open an HTTP connection **to the server** on a system-chosen port: check the server's firewall and that both are on the same network |
| `ses dugumunde calinamadi, bu makineden caliyorum: ...` | the play command failed | reconnect problem; see the reason after the colon |
| `tts uretilemedi: ...` | ElevenLabs refused or failed | key, plan, voice; a library voice may be refused on a free plan: pick a stock voice |
| `UYARI: ust uste N cumle calinamadi — cevaplar DUYULMUYOR` | several replies in a row could not be played anywhere | on a server without a speaker the fallback has no output; fix the cause above |
| `ELEVENLABS_API_KEY yok — yerel TTS'e dusuluyor` | no cloud voice: local `say` / `espeak-ng` | add the key, or accept the local voice |
| `yeni sesle konusamadim, eski sese donuyorum` | the newly chosen voice failed; rolled back | choose another voice |
| Too loud or too quiet | | say "sesini kıs" / "sesini aç", or "sesini yüzde 40 yap" |

## Chat problems

| Symptom | Cause | Do |
|---|---|---|
| "Of, beynim şu an çok yorgun" and `beyin cevap veremedi: <reason>` | the Claude call failed | read the reason: authentication (key), model not found (`SOHBET_MODEL`), network, provider outage |
| Works for home commands, fails for questions | only chat needs Claude | same as above |
| "Bugün çok konuştuk ..." | daily limit | wait for midnight, restart the listener, or raise `SOHBET_GUNLUK_SINIR`; find out what used it up (TV?) |
| Claims an action it did not do | persona rule about calling `ev_kontrol` first was edited out | restore the rule in `karakter.md` |
| Forgets things, or remembers wrong things | `yazilim/sohbet/hafiza.md` | read it with the human, edit it |
| `hafiza guncellenemedi: ...` | the summary at session close failed | usually the same cause as a failed chat call |
| Answers are long and slow | persona or model | keep the "short answers" rule; a larger model is slower |

## What the assistant says and what it means

| Spoken or shown | Meaning | Cause |
|---|---|---|
| "Efendim?" | yes? | it woke and heard nothing meant for it |
| "Okey" | done | a home command ran. The server's text is "tamam"; the listener says "Okey" instead when the answer starts with it, and the app's push-to-talk shows "Okey" too (`POST /komut` and `POST /soz` still answer "tamam") |
| "Okey, ama *X* cevap vermedi" | done, but X did not answer | one device of the command failed (server text "tamam — ama *X* cevap vermedi") |
| "*X* cevap vermedi" | X did not answer | no device of the command answered |
| "*X* bunu yapamıyor" | X cannot do that | X has no such action or does not support it (colour on a white-only bulb). When other devices acted and *Y* did not answer: "tamam — ama *X* bunu yapamıyor, *Y* cevap vermedi" (seen on the demo; spoken "Okey, ama …"). With no device that failed to answer it comes alone, with no "tamam", even when other devices acted (from the code) |
| "Of, beynim şu an çok yorgun. Birazdan tekrar sor." | my brain is tired, ask again soon | the chat call failed |
| "Bugün çok konuştuk, biraz dinleneyim. Yarın devam edelim mi?" | we talked a lot today | daily limit reached |
| "Kulaklığım koptu, kendi kulaklarıma geçtim." | my headset dropped, I switched to my own ears | a satellite reached earlier in this run was lost and this machine's microphone took over |
| "Sesimin düzeyini şu an ayarlayamıyorum" | I cannot set my volume now | no satellite speaker in this run |
| "Şu an başka bir tınım yok." | I have no other voice right now | voice change asked without a cloud voice |
| "Seni duyamadım, tekrar söyler misin?" | I did not hear you | push-to-talk: empty transcript |
| "Bunu anlayamadım." | I did not understand that | push-to-talk or `/soz`: no rule matched and there is no chat layer |
| "Bir sorun oldu, birazdan tekrar dene." | something went wrong | push-to-talk turn failed; see the log |
| "Şu an başka bir konuşma sürüyor." | another conversation is running | push-to-talk while a turn is open (409) |
| "Sesli sohbet şu an kapalı (dinleyici çalışmıyor)." | voice chat is off | push-to-talk with no listener (503) |

## Start-up log lines

A start of the service form prints these, among others. They are the
quickest way to see what is on.

| Line | Meaning |
|---|---|
| `konusma sesi: Ahmet` | the speaking voice |
| `uyaninca kisma: kapali` / `ACIK (...)` | TV turn-down on wake: off / on |
| `ev araci Claude'a tanitildi: a, b, c` | Claude got the home tool with these device ids |
| `ev sunucusu kapali ya da cihaz yok` | no home tool: server down or empty |
| `ev katmani acik (http://127.0.0.1:8757)` | home command layer on |
| `muzik modu hazir` | music mode available |
| `arka plana uyarlanan esik: ...` | adaptive threshold on or measuring only |
| `telefon ucu hazir: 127.0.0.1:8759/konus` / `telefon ucu kapali` | push-to-talk port ready / off |
| `tur kaydi: kapali` | turn recording off |
| `mikrofon yedegi: kapali (SES_MIKROFON_YEDEGI=0) — ...` | the microphone fallback is switched off |
| `"Efendim?": sesli` / `sessiz (SES_EFENDIM=0)` | spoken / silent |
| `konusmaci secimi (STT): ...` | speaker selection on or off |
| `erken deneme: kapali (...)` / `erken deneme: ACIK (anlar 3.0/4.5/6.0 sn, bosluk 0.6 sn)` | early attempt off (the reason follows: not switched on, local speech-to-text, no `--ev`) / on (from the code); no line at all: not a satellite with its own wake word (that needs `--kaynak ag` and `SES_UYANDIRMA` left at `cihaz`), so no early attempt |
| `ses dugumu: baglandi (N. denemede)` | connected to the satellite |
| `ses dugumu: uyandirma sozcugu bekleniyor (Okay Nabu)` | waiting for the device's wake word |
| `dinliyorum... (Ctrl+C ile cik)` | listening |
| `gorusuruz` | stopped cleanly |

## How far these were verified

Seen while writing this skill: in the first table the launcher refusals,
`kurulu degil`, the other-copy lines, the short-key refusal, every exit-78
reason, the systemd exit-78 row under a running systemd, the placeholder
row and the taken push-to-talk port; not the start-limit row for the
listener and not the one-minute wait. Also seen: the `VAD'siz devam` line;
the start-up lines except the two that begin `ses dugumu:`; the retry
lines for an unreachable satellite; `telefon turunda sorun`. The
once-per-run `hic baglanilamadi` line and the `mikrofon yedegi: kapali`
line were seen in a listener started by hand on macOS with the placeholder
file. The `bunu yapamıyor` and `cevap vermedi` answers were seen from the
demo's `POST /komut`. The `Kayit bos gorunuyor` hint is known from the
launcher's code and tests, not from a systemd install. A satellite was
never reached and a real microphone
never opened, so the rows about a taken microphone are from the code and
its tests.

Everything about hearing, noise, TV, playback and chat failures comes from
the code and its README, which report measurements made by the project
with real hardware. None of it could be reproduced here. When a remedy
does not help, say so and collect: the start-up lines, the `seviyeler` and
`arka plan` lines of two or three turns, and what the human said versus
the `duydum:` text.
