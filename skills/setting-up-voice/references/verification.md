# What was run for this skill, and what was not

No Voice PE device, no phone, no microphone and no paid account were used
while writing this skill. Everything below "Run" was executed in scratch
copies with fake devices, and either placeholder keys with no route to
either cloud provider or no keys at all. Everything below "Not run" is what the code, its README,
the pinned firmware source or ESPHome's source say. When the human's test
disagrees with this skill, the human's test wins: tell them so, and
collect the log lines named in [troubleshooting.md](troubleshooting.md).

## Run

| Stage | What | Where |
|---|---|---|
| 1 | the three detection commands, `checkout ok`, the launcher's message for a missing environment, `durum` with servers running from other copies | macOS; Debian 13 container |
| 4 | uv and pip installs of `requirements-ses.txt` (Python 3.13 and 3.14), the VAD download and checksum | macOS, Debian |
| 4 | `kurulum/kur.sh --kontrol --ses` with and without `sudo`, `sudo kurulum/kur.sh --ses` on an existing install | Debian 13 container with systemd running |
| 5a | ESPHome install with Python 3.13; the too-old ESPHome that Python 3.9 gets; clone of tag `26.6.0`; `satellite_files.py` in every branch; `esphome config`; the five error messages of step 3; `esphome compile` to `Successfully compiled program.`; the serial-port listing with no device connected | macOS |
| 5a | `sudo kurulum/guncelle.sh` placing `cihaz.json`; the pairing check in both forms up to the connection attempt against a closed port; the address change on the installed file | Debian container |
| 5b | the placeholder file; the listener with it as `haaland-dinleyici.service` and through `./haaland baslat dinleyici`; `check_voice.py`'s placeholder line; the later hand-over of the key to a new `secrets.yaml` | Debian container; macOS for the script lines |
| 5b | the listener started by hand with the placeholder file (`--kaynak ag --sohbet`, local engines with stand-in commands, no keys, no `--ev`): the once-per-run `hic baglanilamadi` line, no microphone attempt; with `SES_MIKROFON_YEDEGI=0` the `mikrofon yedegi: kapali` line | macOS |
| 6 | `anahtar-gir.sh --durum`, its `--stdin` form with placeholder values, its refusal of a too-short value | Debian container |
| 7 | systemd: enable and start, status, journal, restart, stop, an exit-78 setting error and the recovery from it. Launcher: refusals without keys, start, status, log, restart with and without keys, stop. The start-up log lines; the exit-78 reasons; retries against an unreachable satellite | Debian container with systemd, placeholder keys, network removed |
| 8 | `route_sentence.py` on every sentence of [sentences.md](sentences.md) against the demo's fake devices, with `--server`, with `EV_PORT`, with `--devices`, and in the path A form | macOS; Debian container |
| 9 | `check_voice.py --talk-test` through the home server to the listener in its service form: the turn fails at speech-to-text (`durum hata`) because no cloud is reachable, and answers `sinir` at a daily limit of 1; the 503 explanation without a listener; `POST /komut` and `POST /soz` on the demo, including the `bunu yapamıyor` and `cevap vermedi` answers | Debian container; macOS |
| 9 | `round trip works` against a hand-started listener with local speech-to-text; the home server's 415 for a wrong content type and 404 for a guest | macOS, an earlier pass |
| 10 | appending a setting to `/etc/haaland/ortam` and the settings `grep`; moving the default voice by hand and seeing `konusma sesi: Sara` at the next start; the order environment, stored choice, file default; the update routine for an edited persona and voice list | Debian container; macOS |
| all | `--help` of every entry point in "Entry points" of [settings.md](settings.md), and the refusal of an unknown option | macOS |

The firmware steps (5a, first row) and the local speech-to-text round trip
were run in an earlier pass and not repeated after later changes to the
launcher and installer; `haaland-voice.yaml` did not change in between.
The service-form and launcher runs (the first 5b row, 7 and 9) were made
before the microphone fallback was limited to a satellite reached in the
same run. On the current listener code only the hand-started form of the
second 5b row ran, without `--ev` and with push-to-talk off.

## Not run

- **The satellite**: the upload over USB, the serial port names, the port
  prompt, bootloader mode (the steps come from a summary of the vendor's
  guide, which was not read itself), the Wi-Fi log lines on a device, the
  2.4 GHz limit, finding the device by its `.local` name, the entity
  list, a wrong-key handshake, reconnect after a real drop, the reply
  audio fetch and the firewall symptom, the mute switch, the centre button
  and the dial, restoring the original firmware.
- **Hearing**: the wake word, end-of-speech detection on real speech,
  barge-in, the adaptive threshold, speaker selection, TV turn-down and
  mute, music mode with lamps, the microphone run form and the microphone
  fallback after a lost satellite (a microphone was never opened; the
  fallback's rules come from the code and its tests).
- **Installer and launcher**: the offline skip of the package step in
  `guncelle.sh` and the `Kayit bos gorunuyor` hint of `haaland kayit`
  were not run for this skill; their wording is from the code and its
  tests.
- **The cloud**: ElevenLabs speech-to-text and voices, every Claude reply
  and tool call, the spoken error phrases, `python -m sohbet.sesler`,
  `yazilim/arac/anahtar_ekle.py`. No voice was heard.
- **The app**: building it, the talk button on a phone or Mac, the address
  fields, the allow list from a real phone, reply audio, status codes 409,
  413, 502 and 504. The app's texts are quoted from `ios/README.md`.
- **systemd**: the start limit for the listener unit, the one-minute wait
  for the home server, a reboot.
- **Other platforms**: x86_64 Linux, Raspberry Pi hardware, a build on a
  Raspberry Pi, Docker with the listener on the host (path B).

## Measurements quoted in this skill

| Number | How it was obtained |
|---|---|
| 11 minutes, 2 GB + 0.8 GB for the first firmware build; 12 seconds for a rebuild | one run on an Apple Silicon Mac with ESPHome 2026.12.2 |
| local speech-to-text got 3 of 9 short sentences right | synthetic speech from the macOS Turkish voice, `faster-whisper` model `small`; not a human voice |
| one retry line a minute with the placeholder file | the code's 60-second upper bound, and the first minutes of a run |
| noise, TV and soundbar behaviour | the project's own notes in `yazilim/README.md`, measured with real hardware by its authors; not reproduced |
