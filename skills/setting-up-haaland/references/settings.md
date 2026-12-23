# Settings and file locations

## Contents

- [Where a setting goes](#where-a-setting-goes)
- [Home server settings](#home-server-settings)
- [File locations by path](#file-locations-by-path)
- [User data files](#user-data-files)
- [Room names file](#room-names-file)

## Where a setting goes

| Path | Put settings in | Apply with |
|---|---|---|
| A. Linux service | `/etc/haaland/ortam`, one `NAME=value` per line (no quotes, no `export`, no trailing comment) | `sudo systemctl restart haaland-ev.service` |
| B. Docker | `compose.override.yaml` under `services: ev: environment:`; time zone and user ids in `.env` | `docker compose up -d ev` |
| C. Foreground on a Mac | in front of the command: `EV_KONUM=52.52,13.40 yazilim/.venv/bin/python -m ev.sunucu` | restart the command |

`./haaland baslat ev` passes the shell's environment on, but always sets
`EV_HOST=0.0.0.0` and `EV_PORT=8757` itself.

The server has no command-line options. `python -m ev.sunucu --help`
prints the main `EV_*` names and exits without starting anything; any other
argument stops it with exit code 2 (`unrecognized arguments`).

## Home server settings

| Name | Default | Meaning |
|---|---|---|
| `EV_HOST` | `127.0.0.1` in the code; `0.0.0.0` in the Linux unit, compose and `./haaland baslat` | Bind address. `0.0.0.0` opens the panel to the home network. |
| `EV_PORT` | `8757` | Port. The installer's preflight tests 8757. On path A, `haaland durum` reads the real port only with sudo; without sudo it assumes 8757. Change it only for a reason. |
| `EV_ERISIM_KILIT` | off | `1` = lock mode: devices not on the allow list get 403. |
| `EV_KONUM` | `41.01,28.98` (Istanbul) | `latitude,longitude` for sunrise and sunset routines and weather. Two decimals are enough. A malformed value gives a warning and the default. Set this for every home outside Istanbul. |
| `EV_SAAT_DILIMI` | `Europe/Istanbul` | IANA time zone used by timed routines. Path A: the installer writes the machine's zone. Path B: comes from `HAALAND_SAAT_DILIMI` in `.env`. Path C: set it yourself. A bad value gives a warning and the default. |
| `TZ` | system | Time zone of the process (log times, tools). Path A sets it with `EV_SAAT_DILIMI`. |
| `EV_LANI` | unset: the /24 of this machine's main network interface | Networks that count as "home" for actions allowed only from home (starting a coffee drink). Comma-separated private IPv4 networks, for example `192.168.0.0/22,10.0.0.0/24`. Needed when the home network is wider than /24 or phones are on another subnet. An invalid value stops the server with exit code 2. |
| `EV_ONARIM` | on | `0` = no address repair: the server only polls device health and sends no discovery or sweep packets. |
| `EV_ZAMANLAYICI` | on | `0` = timed routines never fire on their own. |
| `HAALAND_DURUM_DIZINI` | `$XDG_STATE_HOME/haaland`, else `~/.local/state/haaland` | State directory: pending timers, active mode, vacuum map, and the launcher's logs on path C. |

Docker only, in `.env`:

| Name | Default | Meaning |
|---|---|---|
| `HAALAND_UID`, `HAALAND_GID` | `1000` | User the container runs as; must own `./ev`. |
| `HAALAND_SAAT_DILIMI` | `Europe/Istanbul` | Sets both `TZ` and `EV_SAAT_DILIMI` in the container. |
| `COMPOSE_PROJECT_NAME` | the directory's name | Read by Compose itself: the name of the container and of the state volume. Set it to `haaland` so that a renamed or re-downloaded checkout keeps its state volume. |

Demo only (`./haaland demo`):

| Name | Default | Meaning |
|---|---|---|
| `EV_DEMO_PORT` | `8780` | Port; the demo always binds `127.0.0.1`. |
| `EV_DEMO_DUZEY` | `yonetici` | Level the visitor is treated as: `yonetici`, `izinli` or `misafir`. |
| `EV_DEMO_KILIT` | off | `1` = lock mode in the demo. |

Voice, camera and music settings belong to `setting-up-voice` and
`adding-devices`.

Confirm location and time zone as the service sees them (read-only, prints a
sunrise and sunset table headed by `Konum:` (location) and `Saat dilimi:`
(time zone)):

- Path A: `sudo /opt/haaland/app/kurulum/arac.sh ev.arac.gunes`.
- Path B: `docker compose run --rm ev python -m ev.arac.gunes`.
- Path C: `EV_KONUM=52.52,13.40 EV_SAAT_DILIMI=Europe/Berlin yazilim/.venv/bin/python -m ev.arac.gunes`.

## File locations by path

| What | A. Linux service | B. Docker | C. Foreground |
|---|---|---|---|
| Code that runs | `/opt/haaland/app` | image `haaland:yerel` | the checkout |
| User data | `/opt/haaland/app/ev/` | `./ev/` in the checkout | `ev/` in the checkout |
| Secrets | `/opt/haaland/app/ev/gizli.json`; API keys in `/etc/haaland/ortam` | `./ev/gizli.json` | `ev/gizli.json` |
| Settings | `/etc/haaland/ortam` | `.env`, `compose.override.yaml` | the command line |
| State | `/var/lib/haaland/.local/state/haaland` | volume `haaland_haaland-durum` | `~/.local/state/haaland` |
| Logs | journal: `journalctl -u haaland-ev` | `docker compose logs ev` | terminal; `~/.local/state/haaland/ev.log` when started with `./haaland baslat ev` |
| Automatic backups | `/var/lib/haaland/yedek/` | none | none |

## User data files

All are git-ignored. `scripts/data_files.py check` lists the ones that
exist, and `backup` copies them, together with the two Docker settings
files `.env` and `compose.override.yaml`.

| File | Holds | Written by |
|---|---|---|
| `ev/cihazlar.json` | device registry | you; `ev.arac.webos_esle` adds the TV record |
| `ev/gizli.json` | tokens, keys, sessions; mode 600 | pairing tools; two keys by hand (`smartthings_token`, `ntfy_konu`) |
| `ev/odalar.json` | room display names and order (format below) | you |
| `ev/rutinler.json` | routines | the panel, or you |
| `ev/ogrenilen.json` | addresses and identities the server learned, the home network | the server |
| `ev/erisim.json`, `ev/erisim-gorulen.json` | allow list, recent visitors | `ev.arac.erisim`, the server |
| `ev/kahve_profil.zip`, `ev/*.pem` | coffee machine profile, certificates | you (see `adding-devices`) |
| `ev/<room>/<room>-cihazlar.json`, `ev/<room>/<room>-plan.svg` | floor plan of a room | `drawing-floor-plans` |

The example files `ev/cihazlar.ornek.json`, `ev/gizli.ornek.json`,
`ev/odalar.ornek.json` and `ev/rutinler.ornek.json` are tracked and show the
format. Read them; do not copy `cihazlar.ornek.json` unchanged.

## Room names file

`ev/odalar.json` is one JSON object, room id to entry:

```json
{
  "salon": {"ad": "Living room", "sira": 1},
  "mutfak": {"ad": "Kitchen", "sira": 2}
}
```

- The key is the room id: lower-case `a-z`, `0-9` and `_`, 30 characters at
  most. It must equal what the devices carry in their `"oda"` field. The
  server folds a device's `"oda"` value to that form before comparing
  (`Living Room` becomes `living_room`), but it does not fold the keys of
  this file: a key such as `Living Room` never matches.
- `ad` (name): the text shown in the panel, cut at 40 characters. Without
  it the room shows the `"oda"` value of its first device.
- `sira` (order): an integer from 0 to 999. Rooms with a `sira` come first,
  smallest first; the others follow, sorted by id.
- `simge` (icon), optional: the name of one of the panel's built-in icons
  (the `IK` table in `ev/panel.html`). Without it, or with a name the panel
  does not know, the panel picks an icon from the room's name.
- The file names and orders rooms; it does not create them. A room is
  listed (`GET /odalar`, the panel's room tabs) only when at least one
  device visible to the asking client is in it, or when it has a floor plan
  (`drawing-floor-plans`). A named room without a device is not an error;
  it appears when its first device is added.
- An entry that is not an object, or has no usable `ad`, `sira` or `simge`,
  is skipped without a message. A file that is missing or not valid
  JSON is treated as empty. `scripts/data_files.py check` reports unusable
  keys and entries and counts how many named rooms hold a device.
- Read on every request: no restart after a change. It is not a secret;
  mode 644 is fine (on path A the installer places it as `haaland`, 600).
