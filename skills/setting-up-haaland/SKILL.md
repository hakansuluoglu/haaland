---
name: setting-up-haaland
description: Installs and runs the Haaland self-hosted smart-home server from nothing, for a home owner who answers questions and does the physical steps. Covers trying the fake-device demo, choosing where the server runs (an always-on Linux box or Raspberry Pi with systemd, Docker on a Linux box or NAS, or a Mac just to try), the real install, the user data files, who on the home network may open the panel, and update, backup, restore, rollback and uninstall. Use when someone says "set up Haaland", "install Haaland on my Raspberry Pi", "try the demo", "run it in Docker", "put it on my NAS", "open the panel on my phone", "who can control my devices", "lock the panel", "update Haaland", "back up", "restore", "roll back" or "uninstall", or when the server will not start, the panel cannot be reached or the service shows failed. Not for adding devices, voice, floor plans or panel changes, which have sibling skills.
license: MIT
compatibility: Needs a shell and a copy of the Haaland repository (a git clone; a ZIP download works with limits). The demo and a trial run need Python 3.13 or newer. The permanent install needs 64-bit Linux with systemd and sudo, or Docker on Linux. The helper scripts run on any Python 3.8 or newer, or inside the Docker image.
metadata:
  repository: https://github.com/hakansuluoglu/haaland
---

# Setting up Haaland

Haaland is a home server (`python -m ev.sunucu`) with a web panel. It talks
to smart-home devices directly, without Home Assistant or a vendor hub app.
This skill takes a home from nothing to a running, empty server. Devices come
next, in the `adding-devices` skill.

The code, its messages and its file names are Turkish. The glossary at the
end translates what you will meet. Answer the human in their own language.

In the commands, `SKILL_DIR` is the directory of this file (its scripts are
run, not read) and `~/haaland` is the checkout: the copy of the repository
this home runs from, found or made in stage 1. Use the real paths. They are
different places when the skill was installed as a plugin or copied into an
agent's skills directory. A plugin's directory even holds a whole copy of
the repository around `SKILL_DIR`: that copy is never the checkout. Install
nothing from it and write no home data into it.

## Rules that hold in every stage

- **User data never enters git or the chat.** `ev/cihazlar.json` (devices),
  `ev/odalar.json` (rooms), `ev/rutinler.json` (routines), `ev/gizli.json`
  (secrets), `ev/erisim.json` (allow list) are git-ignored. Never `git add -f`
  them, never paste their contents, MAC addresses or tokens into a message.
- **Secrets live in two places only:** `ev/gizli.json` (device tokens, written
  mostly by pairing tools) and, on a Linux install, `/etc/haaland/ortam`
  (environment file, root, mode 600). Never `cat` either. To look at settings
  use `sudo grep -E '^(EV_|TZ=)' /etc/haaland/ortam`.
- **The panel has no password and no TLS.** Never forward a router port to
  it, never put it behind a public reverse proxy or tunnel. Remote access is
  a private VPN only (see [references/access-and-exposure.md](references/access-and-exposure.md)).
- **Ask before the server listens on the home network**, before anything
  that makes a physical device act, and before anything that deletes data
  (`kaldir.sh --hepsi`, `docker compose down -v`). This skill itself makes
  no device act.
- **Do not scan the network here.** Discovery belongs to `adding-devices` and
  needs the human's go-ahead.
- Run the commands exactly as written. Where a step says "ask", stop and ask.

## Stage 1: find the checkout and a Python

Ask: "Is Haaland already downloaded on this machine, and where?" Do not
assume a path. A checkout is a directory that holds the `haaland` launcher
and `ev/sunucu.py`. If there is none, clone it (install git first if it is
missing; on Debian `sudo apt-get install -y git`):

```
git clone https://github.com/hakansuluoglu/haaland.git ~/haaland
cd ~/haaland
test -f haaland && test -f ev/sunucu.py && echo "checkout ok"
test -d .git && git rev-parse --short HEAD || echo "not a git clone"
```

`not a git clone` means a ZIP download or a plain copy. Everything runs
from it. Only the git-based update (`guncelle.sh --cek`, `git pull`) and
rollback (`git checkout`) do not: updating then means downloading again
(stage 9). Prefer a clone where git can be installed.

Every later command runs from the checkout root unless it says otherwise.
The checkout must be on the machine that will run the server; if that is
not this machine, ask how you can reach it (SSH) and work there.

**The server's Python.** 3.13 is the minimum; 3.14 is what the tests and the
Linux installer use. Path C needs the packages in a virtual environment at
`yazilim/.venv`: the launcher uses that one, and without it falls back to a
plain `python3` of 3.13+ that lacks them. Path A builds its own, path B uses
the image, and the demo also runs on a plain `python3` of 3.13 or newer: on
a box that only gets path A or B, skip this block.

```
python3 --version
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt
```

If `python3` is missing or older than 3.13 and `uv` is installed, this
downloads a Python instead (a uv environment has no `pip`; use `uv pip`):

```
uv venv --python 3.14 yazilim/.venv
uv pip install --python yazilim/.venv/bin/python -r requirements.txt
```

Verify: `yazilim/.venv/bin/python -c 'import ev.sunucu; print("ok")'`.
If `pip` tries to compile `cryptography`, the machine is unsupported (Intel
Mac, 32-bit OS); stop and say so.

**The helper scripts' Python.** The two scripts in `SKILL_DIR/scripts` need
only the standard library of any Python 3.8+. The commands write `python3`.
Without it use `yazilim/.venv/bin/python`, after a path A install
`/opt/haaland/app/yazilim/.venv/bin/python`, on path B the image
([references/docker.md](references/docker.md)).

## Stage 2: show the demo first

The demo needs no hardware and no account. It serves the real panel with
17 fake devices in 4 rooms, reads none of the user's files and listens on
`127.0.0.1` only.

```
./haaland demo
```

It runs in the foreground and prints
`Panel onizleme (SAHTE cihazlar): http://127.0.0.1:8780/`. Stop it with
Ctrl+C. `EV_DEMO_PORT=8790 ./haaland demo` picks another port.

- If you start it in the background with output sent to a file, the file
  stays empty (buffered). Test with the command below, not the log.
- If the human's browser is on another computer, the demo is not reachable
  there. Run the demo on their computer, or have them open an SSH tunnel:
  `ssh -L 8780:127.0.0.1:8780 USER@BOX`, then `http://127.0.0.1:8780`.
- With Docker instead of Python: `docker compose --profile demo up --build demo`,
  then `http://127.0.0.1:8780` ([references/docker.md](references/docker.md), "Demo").

Verify: `python3 SKILL_DIR/scripts/check_server.py --url http://127.0.0.1:8780`
lists 17 devices and exits 0. Two or three fake devices are offline on
purpose.

Then tell the human what they are getting (next section) and ask which of
their devices matter to them. Write the answer down for `adding-devices`.

## What the human is getting

Say this plainly before installing anything.

- Works with no account at all: the server, the panel, routines, timers,
  sunrise and sunset times, WiZ lights, Google Cast volume, LG webOS TVs,
  Philips Hue (press the bridge button once).
- Needs the vendor's app or account once, then runs locally: Yeelight
  (switch on "LAN Control" in its app), Xiaomi air purifiers (token fetched
  once by logging in), a Home Connect coffee machine (profile downloaded
  once), a Samsung air conditioner of the 2016-2019 local-API generation
  (certificate file plus a pairing done at the unit).
- Stays cloud-dependent: SmartThings devices (personal token), Dreame robot
  vacuum (Dreamehome account; its local path was never tried on a real
  vacuum), Xiaomi camera (Xiaomi cloud, plus go2rtc and ffmpeg which the
  installer does not install).
- Optional and separate: weather answers use Open-Meteo (no key; only city
  coordinates are sent); phone notifications use an ntfy.sh topic; the voice
  assistant needs a voice satellite device and paid API keys and works in
  Turkish, plus fixed English home-command patterns (`setting-up-voice`); the
  iPhone and Mac app is built from source with Xcode (`ios/README.md`).
- Limits to say out loud: the panel text and voice commands are Turkish (plus
  fixed English patterns). Each driver was tried on at most one unit of its
  brand, some only in part or with no real test on record
  (`docs/supported-devices.md`, "Tested on hardware"); another model may need
  work (`writing-device-drivers`). A brand not listed has no driver yet. No
  password: protection is the home Wi-Fi plus an allow list.

## Stage 3: choose where it runs

Ask: "Which computer in your home is always on and connected to the same
network as your devices? Do you have an administrator password on it?"

| Situation | Path | State of testing |
|---|---|---|
| Always-on 64-bit Linux box or Raspberry Pi (Debian, Raspberry Pi OS, Ubuntu) booted with systemd, and sudo | **A. Linux service** (recommended) | Install, start, update, rollback and uninstall run on Debian 13, arm64, in a container with systemd booted as init. Raspberry Pi hardware, Ubuntu and x86_64 are expected to work and untested. |
| Linux box where they insist on Docker; a NAS whose only way to run software is Docker | **B. Docker** with host networking | Image and compose service were run with an empty house. Device discovery from a container and every NAS are untested. |
| A Mac, to try with real devices before buying a box | **C. Foreground run** | Apple Silicon only. Not a permanent server: it stops when the Mac sleeps. |
| Docker Desktop on macOS or Windows, colima | Demo only | Its "host" network is a virtual machine, not the home network. |
| A container, chroot or other Linux where systemd is not the running init (`test -d /run/systemd/system` fails) | Not path A | The installer finishes there with a warning, but the service can never start. Use the machine that hosts the container (path A or B), or a real box. |
| Windows without Linux | Not supported | |

**Path B is described in one place.** After stages 4 and 5 here, follow
[references/docker.md](references/docker.md) from "Home server" on. It
replaces stages 6 to 9 and has the test that tells whether this box's
Docker reaches the home network at all. Come back for stage 10.

The server finds and repairs devices only inside its own /24 network (for
example 192.168.1.x). A box on a guest Wi-Fi or another VLAN will not work.

Ask the human to give the box a fixed address in the router ("DHCP
reservation"). The panel is opened by IP address; a changing address breaks
every bookmark.

## Stage 4: decide who may reach the panel

Decide this before starting a server that listens on the network. Explain
the facts, then ask.

- Default of `python -m ev.sunucu`: listens on `127.0.0.1`, only this
  machine. The Linux service, Docker compose and `./haaland baslat ev` all
  set `EV_HOST=0.0.0.0`: every device on the home network can open the panel
  and control every device, with no password.
- The server recognises the machine it runs on as `yonetici` (admin), devices
  on the allow list as `izinli` (allowed), and everything else on the network
  as `misafir` (guest).
- A device record with `"ozel": true` (private; meant for cameras) does not
  exist for guests.
- `EV_ERISIM_KILIT=1` (lock mode) makes guests get HTTP 403 on every path.

Ask: "Who else uses your Wi-Fi: guests, flatmates, children, a shared
building network? Do you have cameras?" Then choose:

| Answer | Setting |
|---|---|
| Only trusted household, they want every phone to just work | Open: nothing to set. Mark cameras `"ozel": true`. |
| Guests or flatmates on the same Wi-Fi, or any doubt | Lock: `EV_ERISIM_KILIT=1`, then allow each household phone (stage 7). |
| They only want to try it on this machine | Local: `EV_HOST=127.0.0.1`. |

What the allow list does not protect against (MAC spoofing, plain HTTP,
everyone who can talk to the voice node) is in
[references/access-and-exposure.md](references/access-and-exposure.md). Read it
before promising the human anything about security.

Also ask for the home's city. Two defaults are Istanbul and must be changed
elsewhere: `EV_KONUM` (latitude,longitude with two decimals, used for sunrise
and sunset routines and weather) on every path, and the time zone on paths B
and C. [references/settings.md](references/settings.md) lists every setting
and where it goes for each path.

## Stage 5: user data files and first-run behaviour

| File | Holds | Format example (tracked) | Created by |
|---|---|---|---|
| `ev/cihazlar.json` | devices | `ev/cihazlar.ornek.json` | you, in `adding-devices` |
| `ev/gizli.json` | secrets, tokens | `ev/gizli.ornek.json` | pairing tools; must be mode 600 |
| `ev/odalar.json` | room display names and order | `ev/odalar.ornek.json` | optional; you, below |
| `ev/rutinler.json` | routines | `ev/rutinler.ornek.json` | optional; the panel writes it |

How the server behaves:

- `ev/cihazlar.json` missing: it starts with an empty house and logs
  `ev/cihazlar.json yok: servis cihazsiz (bos ev) aciliyor`. That is a
  normal first run.
- The file is broken, a device lacks its pairing, or `EV_LANI` is invalid:
  it prints one line starting `Ev servisi acilamadi` (could not start) and
  exits with code 2. systemd does not retry code 2.
- **Do not copy `ev/cihazlar.ornek.json` over as it is.** It lists 15 sample
  devices full of `DOLDUR` ("fill in") placeholders; the server exits 2 on
  it. Start empty and add real devices one by one. Do not copy
  `ev/gizli.ornek.json` either: its values are explanatory sentences that
  would sit where tokens belong.

Create the two base files, empty, in the checkout, and check ignore rules
and modes:

```
python3 SKILL_DIR/scripts/data_files.py --repo ~/haaland init
```

Verify: it ends with `0 problem(s).` Always pass `--repo` (without it the
script takes the checkout around the current directory). Run it with
`check` in place of `init` whenever data files changed. It prints names,
modes and counts, never contents.

**Rooms.** There is no list of rooms to create. A room exists once a device
record names it in its `"oda"` field (or it has a floor plan), so an empty
house has no rooms: the panel shows none and `check_server.py` prints
`rooms: none`, whatever `ev/odalar.json` says. That file only gives rooms a
display name and an order:

```json
{"salon": {"ad": "Living room", "sira": 1}, "mutfak": {"ad": "Kitchen", "sira": 2}}
```

The key is the room id (lower-case `a-z`, `0-9`, `_`), the same word the
devices will carry in `"oda"`; `ad` is the name shown, `sira` the position.
Limits are in [references/settings.md](references/settings.md). Ask the
human now: "Which rooms do you have, and what should each be called on
screen?" Agree on an id per room, write the file, keep the list for
`adding-devices`. `data_files.py check` then reports how many room names
there are, any entry the server would skip, and `0 of them hold a device so
far`. Tell the
human the names appear in the panel with each room's first device.

No Python on the box yet (a minimal Debian, path A): do stage 6 A up to and
including `sudo kurulum/kur.sh`, come back and do this stage with
`/opt/haaland/app/yazilim/.venv/bin/python`, then run `sudo kurulum/kur.sh`
once more. It prints `ilk kez yerlestirildi` for each file you created.

Where the data lives afterwards:

- Path A: in `/opt/haaland/app/ev/`, owned by `haaland`, mode 600. The
  checkout is only the source: the installer copies a data file from the
  checkout to the box once, when the box does not have it yet. After that
  the box copy wins. How to edit it there, and why tools must run through
  `sudo /opt/haaland/app/kurulum/arac.sh ev.arac.<tool>`, is in
  [references/linux-service.md](references/linux-service.md).
- Paths B and C: in the checkout's own `ev/` directory.

The server reads `cihazlar.json` and `gizli.json` at start: restart it after
changing them. `odalar.json` and the allow list are read on every request.

## Stage 6: install and start

### A. Linux service

Run on the box, as a user with sudo, from the checkout. First the gate the
preflight does not enforce:

```
test -d /run/systemd/system && echo "systemd is running"
```

If it prints nothing, **stop**: this is a container, a chroot or a system
whose init is not systemd. The installer would still finish there, with
`UYARI: systemd bu makinede CALISMIYOR` (warning: systemd is not running on
this machine), and the service could never start. Tell the human this
machine cannot host the service and return to stage 3.

```
kurulum/kur.sh --kontrol
```

Read-only preflight, no sudo needed. It must end with `On kontrol temiz.`
(preflight clean). Each `SORUN:` line is a problem to fix first.

```
sudo kurulum/kur.sh
```

Ends with `Kurulum bitti.` (install finished). It took about half a minute
in container testing; allow longer on a Raspberry Pi. It creates the
`haaland` system user, copies the code to `/opt/haaland/app`, downloads its
own Python 3.14, writes `/etc/haaland/ortam`, places the systemd unit and,
the first time, the stage 5 files (`ilk kez yerlestirildi: ev/cihazlar.json`).
It does **not** start or enable the service, open a firewall port or add
devices. Details: [references/linux-service.md](references/linux-service.md).

Apply the stage 4 decision before the first start, for example:

```
printf 'EV_ERISIM_KILIT=1\nEV_KONUM=52.52,13.40\n' | sudo tee -a /etc/haaland/ortam >/dev/null
sudo grep -E '^(EV_|TZ=)' /etc/haaland/ortam
```

One `NAME=value` per line, no quotes, no `export`, no comment after the
value. Then start it now and at every boot:

```
sudo systemctl enable --now haaland-ev.service
/opt/haaland/app/haaland durum
```

Verify: `durum` (status) shows `✅ Ev sunucusu ... calisiyor` (running) and
the address for phones. Then `python3 SKILL_DIR/scripts/check_server.py`
exits 0 and reports `this client is: yonetici`.

**Start limit.** systemd refuses a sixth start within five minutes. Every
`systemctl restart` counts: batch your changes and restart once. When
`durum` shows `baslatma siniri doldu` (start limit reached), it also prints
the `sudo systemctl reset-failed haaland-ev.service` command that clears it.

### B. Docker

[references/docker.md](references/docker.md), "Home server". Short form,
after the settings and the host-network test there:
`docker compose up -d --build ev`, panel at `http://BOX-IP:8757`.

### C. A Mac, to try

```
yazilim/.venv/bin/python -m ev.sunucu
```

Foreground, `http://127.0.0.1:8757`, this machine only, Ctrl+C stops it. To
let phones in, after the stage 4 question:
`EV_HOST=0.0.0.0 EV_SAAT_DILIMI=Europe/Berlin yazilim/.venv/bin/python -m ev.sunucu`.
macOS asks once whether to allow incoming connections; the human must allow.

`./haaland baslat ev` starts the same server in the background, open to the
network; it refuses when `ev/cihazlar.json` is missing. Always name the
service: plain `./haaland baslat` also starts the voice listener. Do not use
`./haaland durdur` or `./haaland yeniden` on a machine that runs another
Haaland copy: they stop every `ev.sunucu` process they find.

## Stage 7: open the panel from a phone

1. Get the address: `/opt/haaland/app/haaland durum` (path A) or
   `./haaland durum` (path C) prints the line
   `evdeki telefon/bilgisayardan: http://192.168.1.x:8757` (from a phone or
   computer at home). On path B the server's first log lines carry the same
   address. If the port was changed with `EV_PORT` on path A, run `durum`
   with `sudo`: only then can it read the port.
2. Ask the human to join the home Wi-Fi on the phone, open that address in
   the browser and add it to the home screen. Use the IP address: a DNS
   name with dots in it, other than `name.local`, is refused with
   `bu adla erisim kapali; IP adresiyle gir` (use the IP address).
3. If a firewall runs on the box (`sudo ufw status`), allow the port from the
   home network only, with the home's own range in place of the example:
   `sudo ufw allow from 192.168.1.0/24 to any port 8757 proto tcp`.
4. With lock mode on, or to let a phone see private devices, put it on the
   allow list. The phone must have opened the address once (a 403 page is
   fine). Wait a minute, then on the box:

```
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim liste
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim ekle a4:83:e7:11:22:33 "Deniz phone"
```

   `liste` shows allowed devices and, under `Son görülen, izinsiz cihazlar`
   (recently seen, not allowed), the MAC, device type, address and time of
   each visitor. Confirm with the human which line is their phone before
   `ekle` (add). `kaldir MAC` removes. No restart is needed. On paths B and C
   the same tool runs as `docker compose run --rm ev python -m ev.arac.erisim liste`
   or `yazilim/.venv/bin/python -m ev.arac.erisim liste`.
5. Tell the human to set the phone's private Wi-Fi address for this network
   to "Fixed". A rotating address drops the phone back to guest.

Verify from the box: `python3 SKILL_DIR/scripts/check_server.py --as-guest`
shows what a device that is not on the allow list gets: no private devices,
or with lock mode a single refusal line (exit 2, which is the wanted result
there). Then have the human confirm the panel opens on the phone.

## Stage 8: health checks and logs

| Question | Path A | Path B | Path C |
|---|---|---|---|
| Is it running | `/opt/haaland/app/haaland durum` | `docker compose ps` | `./haaland durum` |
| Logs | `sudo journalctl -u haaland-ev -n 50 --no-pager` | `docker compose logs --tail 50 ev` | the terminal, or `./haaland kayit ev` |
| Installed version | `cat /opt/haaland/app/SURUM` (`bilinmiyor (...)`, unknown, when the source was not a git clone) | `git log -1 --oneline` | `git log -1 --oneline` |

On every path, `python3 SKILL_DIR/scripts/check_server.py` on the server
machine reports what the server answers: the level of the asking client,
lock mode, devices, rooms, device health and the home network check. Add
`--url http://127.0.0.1:PORT` when the port is not 8757. It only sends GET
requests.

Without sudo, `haaland kayit ev` on path A prints `-- No entries --` and
the hint `Kayit bos gorunuyor; ...` (the log looks empty; run with sudo): a
permission matter, not an empty log. Use the journal command of the table.

A fresh server reports the home network check as `not checked yet (bekliyor)`
or `home network not learned yet (ogrenilmedi)`. Timed routines and
switch-off timers wait until the server has verified a few devices and
learned its home network. That is expected with an empty house;
`adding-devices` covers it.

Symptoms and fixes: [references/troubleshooting.md](references/troubleshooting.md).

## Stage 9: update, back up, roll back, uninstall

All commands run from the checkout, never from `/opt/haaland/app`.

| Task | A. Linux service | B. Docker |
|---|---|---|
| Update, git clone | `sudo kurulum/guncelle.sh --cek` | back up, then `git pull && docker compose up -d --build ev` |
| Update, copy without `.git` | unpack the new download, run `sudo kurulum/kur.sh` from it | back up, new download, copy the backup in, rebuild: docker.md |
| Back up | automatic: every install and update copies user data to `/var/lib/haaland/yedek/<UTC time>/` (newest 5 kept) | `python3 SKILL_DIR/scripts/data_files.py --repo ~/haaland backup ~/haaland-backup-1` (never automatic) |
| Roll back the code | `git checkout <older-commit>` then `sudo kurulum/kur.sh` | `git checkout <older-commit> && docker compose up -d --build ev` |
| Stop and remove, keep the data | `sudo kurulum/kaldir.sh` | `docker compose down` |
| Remove everything | `sudo kurulum/kaldir.sh --hepsi --disa-aktar ~/haaland-veri` (keeps a copy of the data there) | back up, then `docker compose down -v` |

Ask before the last row and never use `--hepsi --yedeksiz` (no export,
cannot be undone) unless the human asks for exactly that. A backup on the
same disk does not survive that disk: ask where a second copy can go. What a
backup leaves out, how to restore one after a dead disk, and how to move to
another box are in [references/linux-service.md](references/linux-service.md)
and [references/docker.md](references/docker.md). On path C the
`data_files.py backup` command of path B applies.

## Stage 10: hand over

Setup is done when all of these hold:

- [ ] `check_server.py` exits 0 on the server machine.
- [ ] The service survives a reboot (path A: `systemctl is-enabled haaland-ev.service` prints `enabled`; path B: `docker compose ps` shows the service and Docker itself starts at boot).
- [ ] The human opened the panel on their phone and knows the address.
- [ ] The exposure decision of stage 4 is applied and `check_server.py --as-guest` shows what was intended.
- [ ] `data_files.py check` ends with `0 problem(s).`
- [ ] The human knows where the data lives, that it is not in git, and where its backup is.

Then continue with the `adding-devices` skill. Later: `drawing-floor-plans`,
`customizing-the-panel`, `setting-up-voice`, `writing-device-drivers`.

## Glossary

| Turkish | Meaning |
|---|---|
| `ev`, `sunucu`, `panel` | home, server, panel |
| `cihaz`, `cihazlar` | device, devices |
| `oda`, `odalar`, `ad`, `sira` | room, rooms, name, order |
| `rutin`, `rutinler`, `gizli` | routine, routines, secret |
| `erisim` | access; `ev.arac.erisim liste / ekle / kaldir` = list / add / remove |
| `yonetici`, `izinli`, `ev_halki`, `misafir`, `ozel`, `kilit` | admin, allowed, household, guest, private, lock |
| `kurulum`, `kur`, `guncelle`, `kaldir` | installation, install, update, remove |
| `arac`, `ortam`, `ornek`, `yerel` | tool, environment, example, local |
| `durum`, `kayit` | status, log (`kayit` also means registry) |
| `baslat`, `durdur`, `yeniden` | start, stop, restart |
| `calisiyor`, `calismiyor`, `KAPALI` | running, not running, off |
| `baslatma siniri`, `ev agi`, `saglik`, `onar` | start limit, home network, health, repair |
| `sorulamadi`, `yerlestirildi`, `korundu` | could not be asked, placed, kept |
| `yedek`, `SURUM`, `bilinmiyor` | backup, version, unknown |
| `surucu`, `dinleyici`, `ses` | driver, listener (voice add-on), voice |
| `tamam`, `SORUN`, `HATA`, `UYARI`, `hata` | ok, problem, error, warning, error (JSON key) |
| `DOLDUR` | fill in (placeholder in example files) |
| `--kontrol`, `--cek`, `--baslatma` | check only, pull first, do not restart |
| `--hepsi`, `--disa-aktar`, `--yedeksiz` | everything, export, without backup |
