# Linux service (path A)

The install scripts live in `kurulum/` (installation). They print Turkish.
All of them are run from the checkout (for example `~/haaland`), with `sudo`.
`--help` on any of them prints its header. `SKILL_DIR` is the skill's
directory, as in SKILL.md; the installer also copies the skills to
`/opt/haaland/app/skills/`.

## Contents

- [What the preflight checks](#what-the-preflight-checks)
- [What kur.sh does and does not do](#what-kursh-does-and-does-not-do)
- [Where things are](#where-things-are)
- [Starting, stopping, status](#starting-stopping-status)
- [Changing settings](#changing-settings)
- [Editing user data on the box](#editing-user-data-on-the-box)
- [Running tools](#running-tools)
- [Update](#update)
- [Backups and restore](#backups-and-restore)
- [Roll back](#roll-back)
- [Uninstall, reinstall, move to another box](#uninstall-reinstall-move-to-another-box)
- [What was tested](#what-was-tested)

## What the preflight checks

`kurulum/kur.sh --kontrol` changes nothing and needs no sudo. It checks: Linux; `aarch64`
or `x86_64`; 64-bit userland; glibc 2.28 or newer (musl systems such as
Alpine are refused); `systemctl` present; about 600 MB free under `/opt`
(1500 MB with the voice add-on); port 8757 free; `curl`, `rsync`, `runuser`,
`useradd`, `install` available; the time zone readable.

Lines starting `tamam:` are fine. Lines starting `SORUN:` must be fixed. The
last line is `On kontrol temiz.` (clean) or `N sorun var` (N problems).

Not a `SORUN`: systemd that is installed but not running. In a container
or chroot the preflight prints
`UYARI: systemd su an CALISMIYOR (kapsayici / chroot?): kurulum birimleri
yerlestirir ama servis bu ortamda baslatilamaz` (warning: systemd is not
running; the install places the units but the service cannot be started
here) and still ends `On kontrol temiz.` The install then ends with the
same warning in place of the start command. Test it yourself first with
`test -d /run/systemd/system` (the installer's own test). If that fails,
path A is not possible on this machine; do not install.

On a system without `apt` (Fedora, Arch) the script installs no packages:
install `curl`, `rsync`, `procps` and `tzdata` with the system's package
manager first. This route is untested.

## What kur.sh does and does not do

`sudo kurulum/kur.sh` runs seven steps and can be run again at any time;
running it again is how an update is installed.

1. The preflight above.
2. `apt-get install` of `ca-certificates curl procps rsync tzdata`.
3. Creates the system user `haaland` (no shell, no privileges) and the
   directories.
4. Backs up existing user data, then copies the code to `/opt/haaland/app`
   (directories 755, files 644, whatever the checkout's modes are) and
   writes `SURUM`. User data on the box is never overwritten.
5. Downloads `uv` (pinned version, from astral.sh) and through it CPython
   3.14 into `/opt/haaland/python`, creates `/opt/haaland/app/yazilim/.venv`
   and installs the pinned packages from `requirements.txt`. Nothing is
   compiled. The system Python is not touched. When the selected
   requirements files are the same as at the last successful sync, the
   package sync is skipped and it prints
   `bagimlilik dosyalari son esitlemeden beri degismedi — paket adimi atlandi (internet gerekmedi)`
   (unchanged since the last sync; package step skipped, no internet
   needed). To force a sync, run
   `sudo rm /opt/haaland/app/yazilim/.venv/.haaland-bagimliliklar` and then
   the script again.
6. Creates `/etc/haaland/ortam` from `kurulum/ortam.ornek` if it does not
   exist, with `TZ` and `EV_SAAT_DILIMI` set to the machine's time zone.
7. Places `/etc/systemd/system/haaland-ev.service`. Restarts Haaland units
   that are already running, after clearing their start counter.

It does not:

- start or enable the service on first install (you do, see below);
- open a firewall port;
- set `EV_KONUM`, lock mode or any other choice;
- create device, room or routine files;
- install the camera tools (go2rtc, ffmpeg) or the voice add-on (that is
  `--ses`, see the `setting-up-voice` skill);
- touch Docker or any other service on the box.

Options: `--kontrol` (preflight only), `--baslatma` (do not restart running
units), `--ses` (voice add-on), `--testlerle` (also install pytest).

## Where things are

| Path | Holds | Owner, mode |
|---|---|---|
| `~/haaland` (the checkout) | source of code; where you run the scripts | you |
| `/opt/haaland/app` | installed code, virtual environment, **user data** under `ev/` | `haaland`; data files 600 |
| `/opt/haaland/app/SURUM` | what is installed: the short git commit, or `bilinmiyor (...)` (unknown, with the reason) when the source was not a git clone | root, 644 |
| `/opt/haaland/python`, `/opt/haaland/bin/uv` | the private Python and uv | |
| `/etc/haaland/ortam` | settings and, with voice, API keys | root, 600 |
| `/var/lib/haaland` | service home, state (timers, vacuum map), `yedek/` backups | `haaland`, 750 |
| `/etc/systemd/system/haaland-ev.service` | the unit | root |

The unit is hardened (`ProtectSystem=strict`, no capabilities). The service
can write only to `/opt/haaland/app/ev` and `/var/lib/haaland`.

## Starting, stopping, status

```
sudo systemctl enable --now haaland-ev.service     # start now and at boot
/opt/haaland/app/haaland durum                     # status, no sudo needed
sudo systemctl restart haaland-ev.service
sudo systemctl stop haaland-ev.service
sudo journalctl -u haaland-ev -n 50 --no-pager     # last 50 log lines
sudo journalctl -u haaland-ev -f                   # follow
```

`haaland durum` lines:

- `✅ Ev sunucusu ...: calisiyor` running. `acilista kendiliginden baslar`
  means enabled at boot.
- `❌ ... calismiyor (inactive; acilista BASLAMAZ ...)` installed, not
  started, not enabled.
- `❌ ... HATA ile kapandi (...)` exited with an error; read the log.
- `❌ ... baslatma siniri doldu (5 dakikada 5'ten fazla baslatildi)` the
  start limit below; the line carries the reset command.
- `ℹ️ Dinleyici ...: systemd birimi kurulu degil` the voice add-on is not
  installed. This is not a fault.
- `⚠️ 8757 numarali port henuz cevap vermiyor` the port does not answer.
  Without sudo `durum` cannot read `/etc/haaland/ortam` and assumes port
  8757; the next line then says so. If `EV_PORT` was changed, run
  `sudo /opt/haaland/app/haaland durum`: it reads the real port and prints
  the right address.

`durum` exits 0 even when the service has failed. Read its text, or use
`systemctl is-active haaland-ev.service`.

The service restarts itself after a crash (5 s later). It does not restart
after exit code 2, which means a configuration problem: the log line starts
`Ev servisi acilamadi`.

**Start limit.** The unit allows 5 starts in 5 minutes. A sixth start is
refused and the unit goes to `failed (Result: start-limit-hit)`. Every
`systemctl restart` counts. The restarts done by `kur.sh` and `guncelle.sh`
do not: they clear the counter first. An agent that edits, restarts and
checks in a loop reaches the limit quickly.

```
sudo systemctl reset-failed haaland-ev.service
sudo systemctl start haaland-ev.service
```

Batch your changes and restart once.

## Changing settings

Settings are lines in `/etc/haaland/ortam`. A value there overrides the
default in the unit. Format: `NAME=value`, nothing else on the line: no
quotes, no `export`, no trailing comment (systemd would take the comment as
part of the value).

```
sudo grep -E '^(EV_|TZ=)' /etc/haaland/ortam                     # show (no secrets)
printf 'EV_ERISIM_KILIT=1\n' | sudo tee -a /etc/haaland/ortam >/dev/null   # add
sudo sed -i 's/^EV_ERISIM_KILIT=.*/EV_ERISIM_KILIT=0/' /etc/haaland/ortam  # change
sudo systemctl restart haaland-ev.service
```

If a name appears twice, the last line wins. Do not `cat` the file: with the
voice add-on it holds API keys. The settings are listed in
[settings.md](settings.md).

## Editing user data on the box

The service reads `/opt/haaland/app/ev/*.json`. Those files belong to
`haaland` with mode 600, so your own user cannot read or edit them directly,
and a file written there by root or by you becomes unreadable for the
service.

First time (the file does not exist on the box yet): create it in the
checkout, then run `sudo kurulum/kur.sh`. It prints
`ilk kez yerlestirildi: ev/cihazlar.json` (placed for the first time). The
same holds for `ev/odalar.json` (room names) and every other data file.

Afterwards the box copy is the truth. If the checkout copy differs,
`kur.sh` keeps the box copy and prints
`kurulu kopyada FARKLI oldugu icin korundu` (kept because it differs)
followed by the exact command to push your copy. To edit:

```
(umask 077; sudo cat /opt/haaland/app/ev/cihazlar.json > ev/cihazlar.json)   # pull
# edit ev/cihazlar.json in the checkout (it is git-ignored)
sudo install -o haaland -g haaland -m 0600 ev/cihazlar.json /opt/haaland/app/ev/cihazlar.json   # push
sudo systemctl restart haaland-ev.service
```

Rules:

- Always pull before editing. The server and its tools write to the box
  copies: pairing tools write `gizli.json`, the panel writes `rutinler.json`,
  the server writes `ogrenilen.json` and the allow list. Pushing a stale
  checkout copy destroys those changes.
- Do not push `gizli.json` unless you pulled it a moment ago.
- `odalar.json` (room names) is read on every request: no restart needed.
- After pushing `cihazlar.json` or `gizli.json`, restart once.

## Running tools

Tools under `ev/arac/` (tools) read and write the user data. Run them as the
service user through the wrapper, never with plain `sudo python` or as
yourself:

```
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim liste
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.gunes
```

The wrapper runs the module as `haaland`, in `/opt/haaland/app`, with the
service's time zone, state directory and every `EV_*` setting of
`/etc/haaland/ortam`, and without any API key in the environment. `ev.arac.gunes` (sun) is read-only and prints the sunrise and
sunset table with the location and time zone the service uses: a quick way
to confirm `EV_KONUM` and the time zone. Which tool pairs which device is
the `adding-devices` skill's subject. Do not run `ev.arac.kesfet`
(discovery) here: it sends packets to the whole network.

## Update

```
sudo kurulum/guncelle.sh --cek
```

`--cek` (pull) runs `git pull --ff-only` as the owner of the checkout, then
`kur.sh`. It refuses when the checkout is not a git clone
(`bir git kopyasi degil; --cek kullanilamaz`), when it has uncommitted
changes to tracked files (`kaydedilmemis degisiklik var`), and when run
from `/opt/haaland/app`. Without `--cek` it installs whatever the checkout
holds now (use this after a manual `git pull` or `git checkout`).

A copy without `.git` (ZIP download): unpack the new download into a new
directory and run `sudo kurulum/kur.sh` from there. The data is on the box,
not in the checkout, so nothing has to be carried over. Keep the old
directory: running `sudo kurulum/kur.sh` from it is the rollback.

A panel the human customised (tracked files edited on purpose) is not
updated with `--cek`: see the `customizing-the-panel` skill,
`references/guardrails-and-tests.md`, "Keeping a customisation across
updates".

Every run backs up user data first, keeps the box's data, removes `.py`
files that no longer exist in the checkout, syncs the packages when a
requirements file changed (step 5 above) and restarts the Haaland units
that were running. A stopped unit stays stopped.

Verify: `cat /opt/haaland/app/SURUM` equals `git rev-parse --short HEAD`
(for a copy without `.git` it reads `bilinmiyor (...)`), and
`/opt/haaland/app/haaland durum` shows the service running.

## Backups and restore

Each `kur.sh` or `guncelle.sh` run copies the user data to
`/var/lib/haaland/yedek/<UTC date-time>/` before touching anything. The
newest 5 are kept. To take one now, run `sudo kurulum/kur.sh --baslatma`
(it also reinstalls the current code, without a restart).

```
sudo ls /var/lib/haaland/yedek/
sudo install -o haaland -g haaland -m 0600 \
    /var/lib/haaland/yedek/20270102-081500/ev/cihazlar.json /opt/haaland/app/ev/cihazlar.json
sudo systemctl restart haaland-ev.service
```

In the backup: devices, rooms, routines, secrets, learned addresses, allow
list, coffee profile, `ev/*.pem`, room plans, and the voice add-on's node
address and memory.

Not in the backup, and not in `--disa-aktar` exports either:
`/etc/haaland/ortam` (settings, API keys), the state under
`/var/lib/haaland` (pending timers, active mode, cached vacuum map), and
anything placed under `/var/lib/haaland/.config/ev/` by hand. Write the
`EV_*` lines down with the export
(`sudo grep -E '^(EV_|TZ=)' /etc/haaland/ortam`). The backups sit on the
same disk as the data: for protection against a dead SD card, export to
another machine (below).

## Roll back

Code: `git log --oneline` in the checkout, `git checkout <commit>`,
`sudo kurulum/kur.sh`, then check `SURUM`. Return to the newest code with
`git checkout -` (or the branch name) and `sudo kurulum/guncelle.sh`.

Data: restore single files from `yedek/` as shown above.

## Uninstall, reinstall, move to another box

| Command | Effect |
|---|---|
| `sudo kurulum/kaldir.sh` | Stops and disables the units and deletes the unit files. Code, data, settings and the user stay. |
| `sudo kurulum/kaldir.sh --disa-aktar ~/haaland-veri` | Same, and copies the user data to that new directory (owned by you, directories 700, files 600). |
| `sudo kurulum/kaldir.sh --hepsi --disa-aktar ~/haaland-veri` | Exports, then deletes `/opt/haaland`, `/etc/haaland`, `/var/lib/haaland` and the `haaland` user. |
| `sudo kurulum/kaldir.sh --hepsi --yedeksiz` | Deletes everything without an export. Cannot be undone. Only on the human's explicit request. |

`--hepsi` alone is refused. The export directory must not exist yet. Ask the
human before any `--hepsi`.

Reinstall after a plain `kaldir.sh`: `sudo kurulum/kur.sh`, then
`sudo systemctl enable --now haaland-ev.service` (removal disabled it).

Restore an export, on the same or a new box: copy the exported files into
the same relative paths of the checkout, then install. Files missing on the
box are placed from the checkout.

```
cp -R ~/haaland-veri/. ~/haaland/
sudo kurulum/kur.sh
sudo systemctl enable --now haaland-ev.service
```

Settings in `/etc/haaland/ortam` must be entered again after `--hepsi` or on
a new box. After moving to another box, the allow list still works (it is
keyed on the phones' MAC addresses), but bookmarks point at the old address.

## What was tested

Run in a Debian 13 arm64 container with systemd booted as init (PID 1), as
a normal user with sudo, from a git clone made under `umask 077` and from a
copy without `.git`, with an empty house: preflight without sudo, install,
enable and start, status with and without sudo and with a changed `EV_PORT`,
logs, settings through `/etc/haaland/ortam`, first placement of data, the
differing-file rule, push of a data file, the tool wrapper, update without
`--cek`, the `--cek` refusals, rollback by `git checkout`, install from a
second directory, restore from `yedek/`, the start limit and its reset,
`kaldir.sh` plain and with `--hepsi --disa-aktar`, restore from an export.

Run in a Debian 13 arm64 container where systemd was installed but not
running: preflight, install, the refused start. The service cannot start
there.

Not run: real Raspberry Pi hardware, Ubuntu, x86_64, Debian 12 in this
pass, systems without `apt`, a successful `guncelle.sh --cek` against the
public repository, a reboot, `kaldir.sh --hepsi --yedeksiz`, and the service
with real devices under the hardened unit.
