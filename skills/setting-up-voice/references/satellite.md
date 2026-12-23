# The satellite: flash, pair, move

The satellite (`ses dugumu`, voice node) is a Home Assistant Voice PE: a
small device with far-field microphones, a speaker and its own wake-word
detection. Haaland does not use Home Assistant with it. The listener
connects to the device directly over the ESPHome native API (TCP port 6053,
encrypted with a shared key).

## Contents

- [What gets flashed](#what-gets-flashed)
- [What the human needs](#what-the-human-needs)
- [Step 1: ESPHome and the firmware source](#step-1-esphome-and-the-firmware-source)
- [Step 2: secrets.yaml](#step-2-secretsyaml)
- [Step 3: validate and compile](#step-3-validate-and-compile)
- [Step 4: flash](#step-4-flash)
- [Step 5: address and cihaz.json](#step-5-address-and-cihazjson)
- [Step 6: get cihaz.json onto a Linux service install](#step-6-get-cihazjson-onto-a-linux-service-install)
- [Step 7: check the pairing](#step-7-check-the-pairing)
- [The device's own controls](#the-devices-own-controls)
- [When the address changes](#when-the-address-changes)
- [Wake word and continuous listening](#wake-word-and-continuous-listening)
- [Behaviour worth knowing](#behaviour-worth-knowing)
- [What was verified](#what-was-verified)

## What gets flashed

`yazilim/ses-dugumu/haaland-voice.yaml` is a thin layer over the official
firmware source (`esphome/home-assistant-voice-pe`). It includes the
official `home-assistant-voice.yaml` and adds four things:

| Addition | Value |
|---|---|
| Device name | `haaland-ses` (no MAC suffix) |
| API encryption key | `!secret api_anahtari` |
| Wi-Fi | `!secret wifi_ssid`, `!secret wifi_sifre` |
| A switch `surekli_dinleme` (continuous listening) | lets the listener make the device stream without the wake word |

Without the switch the basic wake-and-answer turn still works. Follow-up
turns without the wake word, music mode and `SES_UYANDIRMA=metin` do not.

Flashing replaces the firmware the device shipped with. A device that was
part of a Home Assistant setup stops working there. Say so and ask. It can
be undone: the firmware project's README points to a web installer for the
original firmware, <https://esphome.github.io/home-assistant-voice-pe/>
(not tried for this skill). The vendor's own documentation for the device
is at <https://voice-pe.home-assistant.io/>.

## What the human needs

- The device and a USB-C **data** cable (a charge-only cable shows no
  serial port).
- A computer with a USB port, git, Python 3.12 or newer (or `uv`, which
  downloads one) and about 3 GB of free disk. It does not have to be the
  server. If it is another machine, the checkout must be on it too, so that
  `satellite_files.py` can run there.
- The home Wi-Fi name and password, typed by the human into a file. The
  device's radio is 2.4 GHz only: a 5 GHz-only network name will not work.
- About a quarter of an hour for the first build (step 3).

`SKILL_DIR` in the commands below is the skill's directory (SKILL.md,
stage 1). Run `satellite_files.py` from the root of the Haaland checkout
(the examples write `~/haaland`): it writes `cihaz.json` into the copy the
current directory is in, names the file in its output, and stops when run
from anywhere else without `--repo DIR`. On a box without `python3` use
`/opt/haaland/app/yazilim/.venv/bin/python` (path A) or
`yazilim/.venv/bin/python` (path C) instead.

## Step 1: ESPHome and the firmware source

ESPHome goes into its own environment, never into `yazilim/.venv`. Check
the Python first: `python3 --version` must say 3.12 or newer. With an older
one (macOS ships 3.9) `pip install esphome` does not fail; it installs an
ESPHome from 2025 that rejects this firmware in step 3.

```
python3 -m venv ~/esphome-venv
~/esphome-venv/bin/pip install esphome
```

or, when `python3` is too old and `uv` is installed:

```
uv venv --python 3.13 ~/esphome-venv
uv pip install --python ~/esphome-venv/bin/python esphome
```

Then the firmware source and Haaland's layer:

```
git clone --branch 26.6.0 https://github.com/esphome/home-assistant-voice-pe.git ~/home-assistant-voice-pe
cp ~/haaland/yazilim/ses-dugumu/haaland-voice.yaml ~/home-assistant-voice-pe/
```

`26.6.0` is the tag named in `haaland-voice.yaml`. Newer tags exist; they
were not tried with Haaland. The build must run inside the clone because
the official file resolves its includes relative to itself.

Verify: `~/esphome-venv/bin/esphome version` prints `2026.5.0` or newer
(the firmware's stated minimum; `2026.12.2` was used here), and
`ls ~/home-assistant-voice-pe/home-assistant-voice.yaml` finds the file.

## Step 2: secrets.yaml

```
cd ~/haaland
python3 SKILL_DIR/scripts/satellite_files.py --esphome-dir ~/home-assistant-voice-pe
```

It creates `~/home-assistant-voice-pe/secrets.yaml` (mode 600) with a
random key and two placeholders, and never prints the key. This is the only
moment a key is generated; from here on the script only carries it over.
If the checkout already holds a `cihaz.json` (for example the app-only
placeholder of SKILL.md stage 5b), the script prints `key: from
cihaz.json` and puts that key into `secrets.yaml` instead of a new one:

```yaml
api_anahtari: "<generated, 32 random bytes in base64>"
wifi_ssid: "CHANGE_ME"
wifi_sifre: "CHANGE_ME"
```

Ask the human to open the file in their own editor and replace both
`CHANGE_ME` values. Do not ask for the Wi-Fi password in chat and do not
read the file back. The key must be random: ESPHome rejects an all-zero
key.

Verify: run the same command again. It prints `kept:` for the file and no
`todo:` line about Wi-Fi once the placeholders are gone.

## Step 3: validate and compile

Neither command needs the device. Both download from GitHub (sound files,
wake-word models, components), so they need the internet.

```
cd ~/home-assistant-voice-pe
~/esphome-venv/bin/esphome config haaland-voice.yaml > /dev/null && echo "config ok"
```

`esphome config` prints the resolved configuration and ends with
`Configuration is valid!`. The output goes to `/dev/null` here on purpose:
keep it out of the chat. `WARNING` lines about strapping pins and
deprecated options are normal, here and in the build. On an error, read
only the error block:

```
~/esphome-venv/bin/esphome config haaland-voice.yaml 2>&1 | grep -A25 -E '^(ERROR|Failed config)'
```

ESPHome prints the faulty section with the message on a line of its own,
just above the option it complains about. Secrets appear as `!secret name`,
not as values.

| Message | Cause |
|---|---|
| `Your ESPHome version is too old. Please update to at least 2026.5.0.` | ESPHome was installed with an old Python: redo step 1 |
| `Error reading file secrets.yaml` | step 2 was not done in this folder |
| `Secret 'wifi_sifre' not defined` (or another name) | that line is missing in `secrets.yaml` |
| `Encryption key must be base64 and 32 bytes long.` | the `api_anahtari` line was edited by hand; remove the file and redo step 2 before anything is flashed |
| `WPA password must be at least 8 characters long.` | the `wifi_sifre` value is too short to be a Wi-Fi password |

The check passes with the `CHANGE_ME` placeholders still in place, so it
does not prove the Wi-Fi values were filled in: step 2's verification does.

```
~/esphome-venv/bin/esphome compile haaland-voice.yaml
```

This builds the firmware and sends nothing to the device. It must end with
`Successfully compiled program.` The first build downloads a compiler
toolchain. Measured once for this skill, on an Apple Silicon Mac: 11
minutes, 2 GB in the user's cache directory and 0.8 GB in the clone's
`.esphome/` folder. Expect much longer on a Raspberry Pi (not measured).
Start it in the background and tell the human how long it takes. A second
build of the unchanged files took 12 seconds.

## Step 4: flash

This is the one step that changes the device. Ask: "This replaces the
satellite's firmware. Go ahead?" Then, in this order:

1. List the serial ports before the device is connected (no output means
   none, which is normal):

   ```
   ls /dev | grep -E '^(cu\.usbmodem|ttyACM)'
   ```

2. Ask the human to plug the device's USB-C port (the one that powers it)
   **directly** into the computer with the data cable, then run the same
   command again. The new name is the satellite: `cu.usbmodem...` on macOS,
   `ttyACM0` on Linux; put `/dev/` in front of it. No new name: it is a
   charge-only cable, a hub in between, or another USB port is needed. Do
   not go on without a port.
3. Flash, naming that port:

   ```
   cd ~/home-assistant-voice-pe
   ~/esphome-venv/bin/esphome run haaland-voice.yaml --device /dev/cu.usbmodemXXXX
   ```

   Without `--device` ESPHome stops at `Found multiple options, please
   choose one:` and waits for a number; the right choice is the one that
   names the serial port, not the "Over The Air" one. After the upload the
   command shows the device's log and **never ends by itself**: run it in
   the background or in the human's terminal, and stop it (Ctrl+C) after
   the next point. `--no-logs` makes it exit after the upload; the log can
   then be read with
   `~/esphome-venv/bin/esphome logs haaland-voice.yaml --device /dev/cu.usbmodemXXXX`.
4. In the log, wait for the Wi-Fi lines. ESPHome prints `Connected` from
   its `wifi` component, followed by a block with `SSID:`, `IP Address:`
   and `Hostname: 'haaland-ses'`. Note the `IP Address`: step 5 needs it.
   Do not paste the rest of the log.
5. The human can now unplug the device and put it in its place. It only
   needs power. Later uploads can go over Wi-Fi.

When it goes wrong:

| What you see | Do |
|---|---|
| `Permission denied` on `/dev/ttyACM0` (Linux) | the user is not allowed to use serial ports: `sudo usermod -aG dialout USER`, log out and in again |
| ESPHome cannot connect to the port, or the upload fails at once | put the device in bootloader mode. The vendor's guide "Reinstalling the firmware from bootloader mode" (linked from the documentation site above) describes it as: unplug the device, hold the centre button, plug it in while holding, release after a moment; the device shows no light and plays no sound in that mode. This is taken from a summary of that guide; read the guide itself with the human before doing it. Then run step 3 again |
| The log never shows `Connected`, only repeated connection attempts | wrong Wi-Fi name or password in `secrets.yaml`, or a 5 GHz-only network. The human fixes the file; run step 3 again (it rebuilds quickly) |
| The build fails although step 3 passed before | a build made later can differ (see "What was verified"); read the last error lines only |

## Step 5: address and cihaz.json

The listener needs the device's address on the home network. Three ways to
get it, best first:

1. The `IP Address:` line of the flashing log (step 4).
2. The router's device list, where the device appears as `haaland-ses`.
   Routers that show no names show it as a new, unnamed device right after
   it joined.
3. From a computer on the same network, one question for that one name:
   `ping -c 1 haaland-ses.local`. This is not a scan. It works only where
   `.local` names resolve.

Do not scan the network for it. Whichever way it was found, ask the human
to give the device a fixed address in the router (DHCP reservation), and
write the IP address, not the `.local` name, into the file:

```
cd ~/haaland
python3 SKILL_DIR/scripts/satellite_files.py --esphome-dir ~/home-assistant-voice-pe --address 192.168.1.50
```

This writes `yazilim/ses-dugumu/cihaz.json` in the checkout (mode 600) with
the key taken from `secrets.yaml`; when the file exists it replaces only
the address:

```json
{"adres": "192.168.1.50", "port": 6053, "anahtar": "<same key as api_anahtari>"}
```

With `--address` alone and no `cihaz.json` yet, the script stops with
`no key to write`: it will not invent a key that matches no flashed device.

**If the flashing computer is not the server**, the key has to travel once.
Run the command above on the flashing computer (it needs the Haaland
checkout there), then copy the resulting file to the same place in the
server's checkout (not into `/opt/haaland/app`; step 6 does that) over a
channel the human already trusts, without printing it, for example:

```
scp ~/haaland/yazilim/ses-dugumu/cihaz.json USER@SERVER:haaland/yazilim/ses-dugumu/cihaz.json
```

The other way is to copy `secrets.yaml` to the server and run
`python3 SKILL_DIR/scripts/satellite_files.py --secrets /path/to/secrets.yaml --address 192.168.1.50`
there; that file also holds the Wi-Fi password, so delete the copy
afterwards. Never send either file through chat, e-mail or git.

`cihaz.json` is git-ignored. Never commit it and never print it. The
firmware clone's own `.gitignore` does not cover `secrets.yaml`: never
commit in that clone.

## Step 6: get cihaz.json onto a Linux service install

Path A only; on path C the file is already where the listener reads it.

The service reads `/opt/haaland/app/yazilim/ses-dugumu/cihaz.json`, not the
checkout's file. The installer treats it as user data: it copies the
checkout's file into `/opt/haaland/app` only when the installed copy has
none, and never overwrites one that is there.

- The installed copy has none yet (the normal case after stage 4), from
  the checkout:

```
sudo kurulum/guncelle.sh
```

  The output must contain
  `ilk kez yerlestirildi: yazilim/ses-dugumu/cihaz.json` (placed for the
  first time). The update restarts only services that were running.
- The installed copy exists and differs: the update keeps it and prints a
  hint. To replace it deliberately:

```
sudo install -o haaland -g haaland -m 0600 ~/haaland/yazilim/ses-dugumu/cihaz.json /opt/haaland/app/yazilim/ses-dugumu/cihaz.json
sudo systemctl restart haaland-dinleyici.service
```

Every install or update first backs the old file up under
`/var/lib/haaland/yedek/<time>/yazilim/ses-dugumu/`.

## Step 7: check the pairing

The check connects, prints the device's identity and entity list, and
changes nothing on the device. Run it before the listener is started, or
stop the listener first. With `--help` it only prints its usage.

Foreground install, from `yazilim/`:

```
.venv/bin/python ses-dugumu/baglanti_dene.py
```

Linux service install (the file belongs to the service user; the wrapper
`kurulum/arac.sh` cannot run this script because it is not a module):

```
sudo -u haaland /opt/haaland/app/yazilim/.venv/bin/python /opt/haaland/app/yazilim/ses-dugumu/baglanti_dene.py
```

Expected: a first line `cihaz: haaland-ses | esphome: <version>` and one
line per entity. One of them must end in `surekli_dinleme`.

| Result | Meaning | Do |
|---|---|---|
| `surekli_dinleme` missing | the device runs other firmware than `haaland-voice.yaml` | flash again (step 4) |
| A traceback ending in `SocketAPIError: Error connecting to ...` | nothing answers at that address: wrong address, device off, or another network | check the router list, power, Wi-Fi |
| An encryption or handshake error | `anahtar` differs from the flashed `api_anahtari` | `satellite_files.py --esphome-dir DIR --address A` reports a mismatch; follow its message |
| `PermissionError` on `cihaz.json` | wrong user | use the `sudo -u haaland` form |
| `FileNotFoundError` | no `cihaz.json` next to the script | step 5; on path A also step 6 |

## When the address changes

Symptom: the log repeats `ses dugumune baglanilamadi (N. deneme)` (cannot
reach the satellite, attempt N). Ask the human for the new address, then:

Foreground install, in the checkout, then restart the listener:

```
cd ~/haaland
python3 SKILL_DIR/scripts/satellite_files.py --address 192.168.1.51
```

Linux service install: change the installed file itself, as the service
user, then restart. `--repo` names the installed copy, whatever directory
the command is run from:

```
sudo -u haaland /opt/haaland/app/yazilim/.venv/bin/python /opt/haaland/app/skills/setting-up-voice/scripts/satellite_files.py --repo /opt/haaland/app --address 192.168.1.51
sudo systemctl restart haaland-dinleyici.service
```

Only `adres` and `port` change; the key stays. If the checkout holds a
`cihaz.json` too, run the first form there as well, so the two files stay
equal; otherwise every update prints the keep-and-hint lines of step 6
(harmless). Then get the address reserved in the router.

## Wake word and continuous listening

- The wake word is the firmware's own: **"Okay Nabu"**. The device detects
  it itself. Until then it streams nothing, and the listener sends nothing
  to any cloud. Haaland has no setting for another wake word.
- `SES_UYANDIRMA=metin` turns that around: the device streams all the time
  and the listener looks for the word "Haaland" in the transcript. Every
  sound in the room is then sent to speech-to-text. It costs more and is a
  different privacy deal; do not turn it on without asking.
- After a reply that ends with a question mark the listener opens one
  follow-up turn without the wake word (at most two in a row).
- Music mode keeps the device streaming while it is on; that audio is
  analysed on the server only.

## Behaviour worth knowing

- **One listener at a time.** Two listeners on one satellite fight over it.
  `./haaland` never starts a second copy; a manual start can.
- **Replies play on the satellite's speaker.** The device does not receive
  a stream: it fetches each reply as an MP3 from a short-lived HTTP address
  that the listener opens on the server's home-network address, on a port
  the system picks. The address carries a random name and has no other
  access check. A firewall on the server that blocks incoming
  connections from the satellite silences the replies; the log then says
  `ses dugumu calmaya baslamadi, bu makineden caliyorum` (the satellite did
  not start playing, playing on this machine).
- **Reconnect.** When the connection drops the listener retries after 2, 4,
  8 ... at most 60 seconds, and logs `ses dugumu: yeniden baglandi`
  (reconnected). A satellite never reached in this run (wrong address,
  device off) never makes it open this machine's microphone; it logs
  `ses dugumune bu calismada hic baglanilamadi — ...` once. Only a
  satellite reached earlier that then counts as lost can: on a server
  without a microphone that gives `ses dugumu kopuk ve bu makinede
  mikrofon yok` while the satellite retries go on; with `sounddevice` and
  a microphone the listener takes it until it is restarted. When it counts
  as lost depends on the wake mode ("What the service form fixes" in
  [settings.md](settings.md)); `SES_MIKROFON_YEDEGI=0` turns the switch
  off. From the code and its tests; not tried with a device.
- **Barge-in** (interrupting a reply by speaking, `SES_SOZ_KESME=1`) is off
  by default. The code's own note says the device did not fully cancel its
  own speaker in a live trial.
- **Volume** of the satellite's speaker is set by voice: "sesini kıs" (turn
  yourself down), "sesini yüzde 40 yap" (set your volume to 40 %).

## The device's own controls

What the pinned firmware source (`home-assistant-voice.yaml`) says; none of
it was tried on a device for this skill.

- **Mute switch, on the side of the device.** It mutes the microphones.
  While it is on, the light ring shows red lights and the wake word does
  nothing. It is the first thing to check when the device "does not hear",
  and the thing to show a household member who wants privacy for a while.
- **Centre button.** A short press stops what is running (a reply, a
  turn) or starts a turn without the wake word. It also ends music mode.
- **Dial around the button.** The speaker volume.

## What was verified

Run while writing this skill: the tag `26.6.0` exists upstream and clones;
`satellite_files.py` in all its branches, including the refusal to invent a
key, the `--secrets` form and the reuse of a placeholder file's key;
ESPHome 2026.12.2 installed with Python 3.13,
and the 2025 release that Python 3.9 gets, with its `too old` error;
`esphome config haaland-voice.yaml` ended in `Configuration is valid!` and
showed the device name and the `surekli_dinleme` switch;
`esphome compile haaland-voice.yaml` ended in `Successfully compiled
program.`; `baglanti_dene.py` started in both forms and reached the
connection attempt against a closed port; the installer's first-time
placement through `sudo kurulum/guncelle.sh`, its keep-and-hint behaviour
and the `sudo install` replacement in a Debian container.

Not run (no device, no second machine): the upload, the serial port names
and the port prompt, bootloader mode, the `dialout` fix, the Wi-Fi log
lines on a real device (the texts are from ESPHome's source), the 2.4 GHz
limit (a property of the device's ESP32-S3 chip), `ping` of the `.local`
name, the `scp` copy between two machines, the entity list of a real
device, the handshake error text for a wrong key, the firewall symptom,
reconnect on a real drop, barge-in, the device's own controls, restoring
the original firmware. The bootloader sequence comes from a summary of the
vendor's guide; the guide itself was not read. One thing to watch: the official source at tag `26.6.0` takes some
components from the upstream repository's development branch, so a build
made later can differ from one made today.
