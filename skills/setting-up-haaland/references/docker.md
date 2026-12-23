# Docker (path B)

`Dockerfile` and `compose.yaml` are at the root of the checkout. All commands
run from there. This page is the whole of path B: do SKILL.md stages 1 to 5,
then this page from "Home server" on in place of stages 6 to 9, then stage 10.
`SKILL_DIR` is the skill's directory, as in SKILL.md.

## Contents

- [What Docker can and cannot do here](#what-docker-can-and-cannot-do-here)
- [Demo](#demo)
- [Home server](#home-server)
- [Helper scripts through the container](#helper-scripts-through-the-container)
- [First run and failures](#first-run-and-failures)
- [Phones, allow list, tools](#phones-allow-list-tools)
- [Data, state, backup, restore](#data-state-backup-restore)
- [Update, roll back, stop, remove](#update-roll-back-stop-remove)
- [Bridge network: when host networking is impossible](#bridge-network-when-host-networking-is-impossible)
- [What was tested](#what-was-tested)

## What Docker can and cannot do here

- The home server needs `network_mode: host` on a **Linux** host, and
  `compose.yaml` sets it. The server finds devices by broadcast on the home
  network and derives a phone's access level from its MAC address in the
  host's neighbour table. Neither works through a bridge network with
  published ports.
- Docker inside a virtual machine (Docker Desktop on macOS or Windows,
  colima, some NAS container apps) gives "host" the meaning "that virtual
  machine", not the home network. Step 4 below tests which one this box has.
  If it is the virtual machine, use the box for the demo only, or accept the
  limits of the bridge section at the end.
- A NAS (Synology, QNAP, Unraid) is a Linux box with Docker: path B applies
  when step 4 passes. No NAS was tested.
- The image holds the home server only: no voice add-on, no camera tools
  (go2rtc, ffmpeg), no `skills/` directory and no `git`.
- The image holds no user data and no secrets (`.dockerignore` keeps them
  out). Data stays in the checkout's `ev/` directory, which is mounted into
  the container.
- `compose.yaml` tags the image `haaland:yerel` (`yerel` = local). A second
  checkout on the same machine builds to the same tag.

## Demo

```
docker compose --profile demo up --build demo
```

Open `http://127.0.0.1:8780`. Stop with Ctrl+C, or from another terminal
`docker compose --profile demo rm -sf demo` (plain `down` would also stop a
running `ev` service). The port is published on the host's `127.0.0.1` only;
`HAALAND_DEMO_PORT=8781` in front of the command publishes another host port
(inside the container the demo stays on 8780). The container log prints an
internal address on port 18780; ignore it.

If the page does not open although the log shows `aktar: 0.0.0.0:8780 -> ...`
(forwarding), ask the demo inside the container:

```
docker compose --profile demo exec -T demo python - --url http://127.0.0.1:8780 < SKILL_DIR/scripts/check_server.py
```

17 devices there and no answer on the host means the virtual machine of the
Docker runtime does not forward the port. That is a fault of the runtime,
not of Haaland (colima writes `failed to set up forwarding tcp port` to
`~/.colima/_lima/colima/ha.stderr.log`). Use `./haaland demo` instead.

## Home server

1. Decide exposure first (SKILL.md stage 4). The compose service listens on
   the whole home network on port 8757, with no password.

2. Identity, time zone and project name go into `.env` at the checkout root
   (git-ignored). The container must be able to write to `./ev`, so it runs
   as the owner of the checkout. The time zone default is
   `Europe/Istanbul`; set the home's.

```
printf 'HAALAND_UID=%s\nHAALAND_GID=%s\nHAALAND_SAAT_DILIMI=%s\nCOMPOSE_PROJECT_NAME=haaland\n' \
    "$(id -u)" "$(id -g)" "Europe/Berlin" > .env
```

   `COMPOSE_PROJECT_NAME` fixes the name Compose gives the container and
   the state volume (`haaland_haaland-durum`). Without it the name is the
   directory's name, and a renamed or re-downloaded checkout would start
   with a new, empty state volume. On an install that already runs without
   it, use the name `docker compose ls` shows.

3. Other settings go into `compose.override.yaml` next to `compose.yaml`
   (git-ignored; it holds the home's location). Compose merges it
   automatically. Do not edit `compose.yaml` itself: a later `git pull`
   would conflict.

```
services:
  ev:
    environment:
      EV_KONUM: "52.52,13.40"
      EV_ERISIM_KILIT: "1"
```

   Check the merged result: `docker compose config` shows the `ev` service
   with these values and `network_mode: host`.

4. Build, then test what "host" means on this box, before anything listens:

```
docker compose build ev
docker compose run --rm ev ip -4 -o addr show scope global
```

   The second command starts no server. It lists the network addresses the
   container sees, one per line. The box's own home address (the one the
   human uses to reach this box, for example `192.168.1.74`) must be among
   them. If the list holds only other ranges (`192.168.5.x`, `192.168.65.x`,
   `172.x`), Docker runs in a virtual machine here: stop and tell the human.
   The choices are another box, path A on this one, or the bridge section.

5. Create the base data files (SKILL.md stage 5), then start. On a host
   without `python3`, run the first line through the image instead (next
   section):

```
python3 SKILL_DIR/scripts/data_files.py --repo . init
docker compose up -d --build ev
```

6. Verify, on the host:

```
docker compose ps
docker compose logs --tail 20 ev
python3 SKILL_DIR/scripts/check_server.py
```

   `ps` shows `Up`. The log shows `Ev sunucusu` (home server), the address
   for phones (`ev agindaki telefon/bilgisayar`) and a line
   `ev agi ...: bu makinenin /24'u, su an 192.168.1.0/24` (home network:
   this machine's /24). That range must be the home's. `check_server.py`
   exits 0 and reports `this client is: yonetici` (admin).

   If the script gets no answer although `ps` shows `Up`, or reports
   `misafir` (guest) for a request to `127.0.0.1`, run it inside the
   container (next section) and read the bridge section.

## Helper scripts through the container

The image has Python but not the skill's scripts. Feed a script on standard
input (`python -` reads the program from there; arguments follow the dash).

`check_server.py`, against the running service. Inside the container the
request is `yonetici`:

```
docker compose exec -T ev python - < SKILL_DIR/scripts/check_server.py
docker compose exec -T ev python - --as-guest < SKILL_DIR/scripts/check_server.py
```

`data_files.py`, when the host has no Python 3.8 or newer. `init` and
`check` see the mounted `ev/` directory:

```
docker compose run --rm -T ev python - --repo /opt/haaland/app init < SKILL_DIR/scripts/data_files.py
```

`backup` must also see `.env`, `compose.override.yaml` and the target
directory, so mount the home directory (checkout and target must be under
it):

```
docker run --rm -i --user "$(id -u):$(id -g)" -v "$HOME:$HOME" -w "$PWD" --entrypoint python haaland:yerel \
    - --repo "$PWD" backup "$HOME/haaland-backup-1" < SKILL_DIR/scripts/data_files.py
```

Inside the container there is no `git`: the script says
`the git checks were skipped`. That is expected there.

## First run and failures

- No `ev/cihazlar.json`: the server starts with an empty house.
- Broken data file, unpaired device or invalid `EV_LANI`: the server exits
  with code 2. Compose (`restart: unless-stopped`) starts it again and
  again, with growing pauses. `docker compose ps` shows `Restarting`; the
  reason is the log line starting `Ev servisi acilamadi`. Fix the file, then
  `docker compose up -d ev`.
- `Permission denied` on files under `ev/`: `HAALAND_UID` and `HAALAND_GID`
  in `.env` do not match the owner of the checkout.
- After changing `.env` or `compose.override.yaml`: `docker compose up -d ev`
  recreates the container with the new values.

## Phones, allow list, tools

The panel address is `http://BOX-ADDRESS:8757`; the log's first lines print
it. Opening it from a phone, the firewall rule and the private Wi-Fi address
advice are SKILL.md stage 7. The allow list tool, here:

```
docker compose run --rm ev python -m ev.arac.erisim liste
docker compose run --rm ev python -m ev.arac.erisim ekle a4:83:e7:11:22:33 "Deniz phone"
docker compose run --rm ev python -m ev.arac.gunes
```

`run` starts a second, short-lived container with the same mounts, settings
and network. `ev.arac.gunes` (sun) prints the location and time zone in use
and a sunrise and sunset table: a check of `EV_KONUM` and the time zone.
Which tool pairs which device is the `adding-devices` skill's subject.
`ev.arac.kesfet` (discovery) sends packets to the whole home network: only
with the human's go-ahead.

## Data, state, backup, restore

| What | Where | In `data_files.py backup` |
|---|---|---|
| User data (devices, secrets, routines, allow list, room plans) | `./ev/` in the checkout, git-ignored | yes |
| Settings | `.env` and `compose.override.yaml` | yes |
| State (pending switch-off timers, active mode, cached vacuum map and TV app icons) | named volume `haaland_haaland-durum`, mounted at `/var/lib/haaland` | no |
| Code | the checkout; image `haaland:yerel` | no: download it again |

There is no automatic backup on this path. Back up to a new directory:

```
python3 SKILL_DIR/scripts/data_files.py --repo . backup ~/haaland-backup-1
```

The target must not exist yet. It holds secrets (directories 700, files
600). It sits on the same disk as the data: ask the human where a copy can
go (another machine, a USB disk) and copy it there. The state volume is not
in it: pending timers and the active mode are lost with the disk, the rest
of the volume is cache.

Restore into the same checkout (a data file was damaged or deleted):

```
docker compose down
cp -R ~/haaland-backup-1/. .
docker compose up -d ev
```

Restore after a dead disk, or on a new box:

1. Install Docker, get the code again (SKILL.md stage 1), `cd` into it.
2. `cp -R /path/to/haaland-backup-1/. .` puts the data and both settings
   files back.
3. Check `HAALAND_UID` and `HAALAND_GID` in `.env` against `id -u` and
   `id -g` on the new box. Run step 4 of "Home server" again.
4. `docker compose up -d --build ev`, then the verify step.
5. Phones stay on the allow list (it is keyed on their MAC addresses).
   Bookmarks break if the box has a new address.

## Update, roll back, stop, remove

Take a backup before each update.

A git clone:

```
git pull && docker compose up -d --build ev                        # update
git checkout <older-commit> && docker compose up -d --build ev    # roll back
```

A copy without `.git` (ZIP download, file share) cannot `git pull`. Update
it by replacing the code and carrying the data over:

1. `data_files.py backup` as above, then `docker compose down`.
2. Unpack the new download into a new directory and `cd` into it. Keep the
   old directory until the new one runs; it is also the rollback.
3. `cp -R ~/haaland-backup-N/. .`, then `docker compose up -d --build ev`.
   `COMPOSE_PROJECT_NAME` in the restored `.env` makes Compose reuse the
   same state volume.

Verify after either: `docker compose ps` shows `Up`, and `check_server.py`
exits 0.

```
docker compose down                  # stop; data stays in ./ev
docker compose down -v               # also delete the state volume
docker image rm haaland:yerel        # delete the image
```

Before the last line, `docker ps -a --filter ancestor=haaland:yerel` must
list nothing: another Haaland checkout on this machine would use the same
image. Ask before `down -v` and before deleting `./ev`.

## Bridge network: when host networking is impossible

Use this only when step 4 shows that this box cannot give the container the
home network, and no other box is available. The panel and devices with a
known, fixed address are expected to work.

Seen in the run:

- A request through the published port does not arrive from the server's
  own machine. The Docker host itself is `misafir` (guest); only a command
  run inside the container is `yonetici`.
- With lock mode the Docker host gets 403. The visitor list shows it as the
  bridge gateway (a `172.x` address), not as itself.
- The log shows the container's addresses. It prints
  `http://172.x.0.2:8757` as the address for phones; phones use the box's
  own address. Without `EV_LANI` the server takes the Docker bridge for its
  home network (`ev agi ...: su an 172.x.0.0/24`).

From the code, not run:

- A phone's MAC address is not visible to the container, so a phone cannot
  be put on the allow list and stays a guest. Lock mode would refuse every
  phone, and private devices (`"ozel": true`, cameras) show in no browser.
  Do not set `EV_ERISIM_KILIT` here.
- Device discovery finds nothing (broadcast does not cross the bridge), and
  address repair cannot follow a device whose address changed. Write device
  records by hand with addresses reserved in the router.
- "Only from home" actions need `EV_LANI` set to the home's range.

`compose.override.yaml` for it, with the box's own home address in place of
`192.168.1.74` (publishing without an address would open the port on every
interface of the box):

```
services:
  ev:
    network_mode: !reset null
    ports:
      - "192.168.1.74:8757:8757"
    environment:
      EV_ONARIM: "0"
      EV_LANI: "192.168.1.0/24"
      EV_KONUM: "52.52,13.40"
```

`!reset` removes the `network_mode: host` of `compose.yaml`. It was run on
Compose 5.3.1 only. Check with `docker compose config`: no `network_mode`
line, and the port under `ports`. If that command fails on the `!reset`
line, this Compose does not know the tag; older versions were not tried.

Tell the human plainly what this mode means: anyone on the home network can
use the panel, locking it by device is not expected to work, and devices
must keep fixed addresses. Verify with the two `docker compose exec`
commands of "Helper scripts through the container".

## What was tested

Run on Linux arm64 inside a virtual machine (colima on macOS), Compose
5.3.1, with an empty house: the build; the step 4 address test (it showed
the virtual machine's range, as it should there); the `ev` service with host
networking bound to `127.0.0.1`, writing to the mounted `./ev` as the host
user; both helper scripts through the container; the tools through
`docker compose run`; the merge of `.env` and `compose.override.yaml`;
backup; restore into a freshly downloaded copy under another directory name,
which reused the same state volume; rebuild; the demo, checked inside its
container; the bridge override, with the Docker host as guest, the 403 under
lock mode and the visitor list.

Not run: any NAS; the `ev` service open to a real home network; a phone
reaching the panel in host or bridge mode; device discovery and MAC-based
access levels from inside the container; Docker Desktop; x86_64; an older
Compose; `git pull` against the public repository. On the test machine no
published port reached the host (the runtime's forwarding failed), so every
check of a published port was made from inside the virtual machine.
