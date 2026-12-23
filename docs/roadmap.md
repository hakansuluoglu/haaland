# Roadmap: what is missing, and what would be welcome

This is not a plan with dates. Haaland is a hobby project; nothing here is
promised. The page lists what is deliberately missing or was never tried
today, so that nobody is surprised and so that someone who wants to help
knows where help counts. Each item states the fact in the code or in the
test history that it follows from.

Before you start on any of them, read
[CONTRIBUTING.md](../CONTRIBUTING.md). For the larger ones, open an issue
first.

## Contents

- [A language switch for the interface](#a-language-switch-for-the-interface)
- [Voice commands in other languages](#voice-commands-in-other-languages)
- [A data directory outside the code tree](#a-data-directory-outside-the-code-tree)
- [More drivers, and reports from real hardware](#more-drivers-and-reports-from-real-hardware)
- [Install reports from more platforms](#install-reports-from-more-platforms)
- [An Android app](#an-android-app)
- [Smaller known gaps](#smaller-known-gaps)
- [Not planned](#not-planned)

## A language switch for the interface

**Today.** The web panel and the iPhone and Mac app are Turkish only. The
panel's strings are literals inside `ev/panel.html` (the page declares
`lang="tr"`); the app is not localised. Room and device names are yours and
can be in any language, but the panel picks room icons by matching Turkish
words in the room name. Error sentences that the server and the drivers
return are Turkish too.

**What exists.** A household can translate its own copy of the panel by
editing the file; the customizing-the-panel skill has a
[translation guide](../skills/customizing-the-panel/references/translating.md)
and a script that lists the strings. That is a fork of one file, not a
switch.

**Welcome.** A string table in the panel with a language setting, English as
the first second language, and the same for the app. The server's error
texts would need a decision: translate at the source, or send codes.

## Voice commands in other languages

**Today.** The rule-based command grammar (`ev/komut_ev.py`) is Turkish: it
matches Turkish verbs (`aç`, `kapat`, `kıs`) and Turkish word stems for
device types. On top of it sits a fixed set of whole-sentence English
patterns, each rewritten to its Turkish sentence before matching:
"turn|switch on|off X" and "turn|switch X on|off" (X is one device's whole
name or alias, "tv" or "lights"), volume ("volume up", "set volume to
20"), brightness ("dim the lights"), "Pause TV" and "Play TV", and
wrappers around a routine trigger ("start movie mode" for a routine whose
trigger is "movie mode"). Numbers only as digits. A pattern whose Turkish
sentence would do a different kind of action in that home (a "mute" that
would switch a device off) does not match, nor does any other English
sentence, so `POST /komut` understands Turkish sentences and these English
forms only. Routine trigger phrases can be in any
language, because they are matched as written (spaces ignored:
"Goodnight" matches "good night"). In the voice add-on, speech-to-text is
called with the language code `tr`, the transcript filter and the
assistant's own voice commands (`yazilim/ses/ses_komut.py`) are Turkish
patterns, and the persona file is written in Turkish. The chat layer can answer in another language if the
persona says so, but people must still speak Turkish to be transcribed
well.

**Welcome.** A second grammar (English first) selected by a setting, with
its own tests, and a language setting for speech-to-text. The grammar is a
pure function from a sentence to an action, so it can be developed and
tested without any device.

## A data directory outside the code tree

**Today.** The server has no data-directory setting. User data is always
read from the `ev/` directory of the code that runs: `ev/cihazlar.json`,
`ev/gizli.json` and the others sit next to the modules, and the voice
add-on's memory sits under `yazilim/sohbet/`. Consequences:

- the Linux installer has to keep a list of user files and protect them on
  every update;
- the Docker service bind-mounts the whole `./ev` directory instead of a
  data volume;
- trying a second set of devices needs a copy of the `ev` package.

**Welcome.** One setting (for example a data directory variable) that moves
all user data and secrets out of the tree, with the installer, the Docker
files and the tools following it, and a migration for existing installs. A
host setting for the demo would also remove the small relay that the Docker
demo needs today (`kurulum/docker/aktar.py`).

## More drivers, and reports from real hardware

**Today.** Eleven drivers exist; [supported-devices.md](supported-devices.md)
lists them and, for each, what was run against real hardware. Much was not:

- lights (`wiz`, `yeelight`, `hue`): colour, white tone and brightness were
  run only against fakes;
- `cast`: never run against a real device;
- `samsung_klima`: one unit; cooling mode was not tried, and the pairing
  tool counts as untested because it is not on record whether it fetched
  that unit's token;
- `dreame`: no command was run against a real vacuum, and the local path
  not at all; the map was decoded only from synthetic files; session
  refresh and the login tool's record draft count as not tried, because no
  real-account run of them is on record;
- `xiaomi_kamera`: live video, sound and writing settings were not run
  against a real camera; Safari and iPhone playback were not tried;
- `homeconnect_yerel`: reading worked on the real machine, but nothing
  was written to it (power, drinks, favourites and options were run only
  against a fake), and the notifications during a drink were not seen on
  it;
- `miio`: one model of eight was tried;
- music mode was not tried with real lamps and a real satellite;
- address repair and the home-network check were tested with fake networks
  only.

There is no driver for Tuya or Smart Life, TP-Link Kasa or Tapo, IKEA,
Shelly, Sonos, Matter, Roborock and many others.

**Welcome.**

- A report after you ran a driver on your device: what worked, what did
  not, on which model. Use the device request issue template. A line in the
  driver's docstring is the usual result.
- New drivers. The
  [writing-device-drivers skill](../skills/writing-device-drivers/SKILL.md)
  is the guide. Plugs and switches are the most obvious gap: the skill
  ships a plug template and a bulb template, and the panel already has a
  plug icon and shows a plug's power reading.
- More rows in the model tables of `miio` and `dreame`.
- Another way for `smartthings` to authenticate: the Turkish reference
  (`ev/README.md`) notes that personal access tokens now expire after 24
  hours, which makes the driver impractical as it is.

## Install reports from more platforms

**Today.** What was actually run:

- the installer (`kurulum/kur.sh`) in Debian 12 and Debian 13 containers on
  arm64. In a Debian 13 container with systemd booted: install, start,
  update, rollback and uninstall. The service ran there with an empty home,
  never with real devices under the hardened unit. The voice add-on
  (`kur.sh --ses`) was installed in a Debian 12 container without systemd
  running, so its unit was never started;
- both test suites on Python 3.13 and 3.14 in Linux containers, and on
  macOS on Apple Silicon;
- Docker on Linux (arm64): the demo, and the `ev` service with host
  networking and an empty home, bound to 127.0.0.1. Device discovery and
  MAC-based access levels from inside a container were not run.

Expected to work but never run: x86_64 Linux, Raspberry Pi OS on a real
Raspberry Pi 4 or 5 (the Pi 5's 16K page size is flagged by the preflight),
Ubuntu, systems without `apt`, Docker Desktop on macOS or Windows (demo
only; its host network is the VM's). Not supported: 32-bit systems, Intel Macs, and voice on macOS
older than 14. The camera programs (`go2rtc`, `ffmpeg`) are not installed by
the installer or the image.

**Welcome.** A report of an install on real hardware, good or bad: the
machine, the OS, the output of `kurulum/kur.sh --kontrol`, and whether
the service started and stayed up. Fixes for whatever breaks. An install
path for the camera programs.

## An Android app

**Today.** The only app is the iPhone and Mac app in `ios/`. On Android, and
on any other device, the web panel works in the browser and can be added to
the home screen (the server serves a web manifest). What the panel does not
have is push-to-talk: recording a sentence and sending it to `POST /konus`
exists only in the iPhone and Mac app. The app is also the only place with
a lock-screen control and a Live Activity.

**Welcome.** An Android app that does what the iPhone app does: embed the
panel (`/?gomulu=1`), record 16 kHz mono WAV for `POST /konus`, play the
reply, and pick between a home address and a remote address. The server
contract is described in `ev/konus.py`. Push-to-talk in the web panel itself
would serve every platform, but browsers allow the microphone only on HTTPS
or localhost, and the panel is plain HTTP by design.

## Smaller known gaps

Each of these is a limit stated in the code or its documentation.

- **One camera per home.** The gateway uses the first record with `"tur":
  "kamera"`; a second camera is not shown.
- **One LG TV per home.** There is a single secret name, `webos_anahtar`.
- **Home networks wider than /24.** Discovery, sweeps and address repair
  cover only the server's /24, and the home network is recognised only if
  the gateway is inside that /24. Where the gateway is outside it, the home
  is never learned, and timed routines then never fire on their own.
- **Notifications go to ntfy.sh only.** The host is fixed in the code; a
  self-hosted ntfy server cannot be configured.
- **Locale constants.** The default time zone and location are Istanbul; the
  Dreame login defaults to country `TR`; the local text-to-speech voices are
  Turkish.
- **The daily voice limit is a brake, not a budget.** It resets when the
  listener restarts and knows no prices.
- **Guests can edit routines.** Without lock mode, any device on the network
  can create, change or delete routines that touch no private device,
  including timed ones that keep firing after it has left, and can end the
  active mode, whose end steps may touch private devices.
- **The Mac app** was compiled but its screens were not exercised at run
  time when this was written; signed builds for a real device were not
  tried either.
- **No release process.** There are no tags, release branches or release
  automation; an install tracks `main`.

## Not planned

These are design decisions, not gaps. Discuss the decision in an issue
before sending a pull request that changes one of them.

- A password, user accounts or TLS for the panel. See
  [security.md](security.md) for the model and its limits.
- Any way to expose the server to the internet.
- A dependency on Home Assistant or on a vendor's hub app. Haaland talks to
  devices itself.
