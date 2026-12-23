---
name: adding-devices
description: Adds a home's real smart-home devices to a running Haaland server and verifies them, for a home owner who answers questions and does the physical steps. Supported brands are WiZ, Yeelight, Philips Hue, Google Cast, LG webOS TV, Samsung air conditioner, SmartThings, Xiaomi purifier and camera, Dreame vacuum and Home Connect coffee machine. Use when someone says "add my lights", "add a device", "pair the Hue bridge", "connect my TV", "get the Xiaomi token", "add the robot vacuum", "import from Home Assistant", "create a routine", "which of my devices are supported" or "I don't know my devices' IP addresses", or when a device shows as disconnected, the server exits with "Ev servisi acilamadi" after a device was added, or timed routines never fire. Also for trying device records before the devices can be reached (a rehearsal). Not for installing the server, writing a new driver, floor plans or voice, which have sibling skills.
license: MIT
compatibility: Needs a shell, Python 3.13 or newer and a Haaland checkout with a server set up by the setting-up-haaland skill. Pairing needs the human next to the device and the server machine on the same home network as the devices.
metadata:
  repository: https://github.com/hakansuluoglu/haaland
---

# Adding devices to Haaland

Haaland is a home server (`python -m ev.sunucu`) that talks to smart-home
devices directly. A device exists for it once it is paired (a secret is
stored, where the brand needs one), has a record in `ev/cihazlar.json`
(devices), and the server was restarted. This skill takes a home from an
empty server to working, verified devices and a first routine.

The code, its messages and its file names are Turkish. The glossary at the
end translates what you will meet. Answer the human in their own language.

`SKILL_DIR` below is the directory of this file: `skills/adding-devices` in
a checkout, another place when the skill came as a plugin or a copied
directory. Its scripts work on the Haaland checkout they find from the
current directory, so run them from the checkout root (stage 1) or pass
`--repo DIR`. Their first output lines name the checkout they used.

## Rules that hold in every stage

- **User data never enters git or the chat.** `ev/cihazlar.json`,
  `ev/odalar.json` (rooms), `ev/rutinler.json` (routines), `ev/gizli.json`
  (secrets), `ev/ogrenilen.json` (learned addresses) and
  `ev/kahve_profil.zip` (coffee machine key) are git-ignored: never
  `git add -f` them. Never paste their contents, a token, a key or a MAC
  address into a message; name devices by their id.
- **Secrets live in `ev/gizli.json` only** (mode 600). Pairing tools write
  them, keep the mode and never print them. Never `cat` that file;
  `check_home.py` (stage 7) prints the key names. Never put a password on
  a command line and never ask the human to type one into the chat.
- **Never invent a value to get past a check.** An address, `hue_id`,
  `kopru_kimligi`, `parmak_izi`, `st_id`, `did` or a secret comes from the
  device, a pairing tool or the human. Made-up values belong only in a
  rehearsal copy (below), never in the live `ev/`.
- **Discovery is read-only but not silent.** It sends broadcast packets to
  the whole home network. Ask before the first scan. Never sweep
  addresses with your own tools (ping loops, nmap).
- **A restart makes the server contact the devices by itself.** Once it
  has recognised the home network (stage 9) it probes every recorded
  address about once a minute, with the stored secret, and searches the
  network for a device that stopped answering. It switches nothing by
  itself except routines and timers the human set. Say this before the
  first restart with real records. What is sent when:
  [references/address-repair.md](references/address-repair.md#what-the-server-sends-by-itself).
- **Ask before anything that makes a device act in a way that could
  surprise someone:** a light at night or in a room where someone sleeps, a
  vacuum start, a coffee machine, TV power or volume, an air conditioner.
  Reading state is always allowed.
- **Ask before any vendor-cloud login** (Xiaomi, Dreame, SmartThings, Home
  Connect). Say what is sent where. Prefer the local driver when a device
  has both a local and a cloud path.
- **Never expose the server to the internet.** No port forward, no public
  tunnel. Access rules are `setting-up-haaland`'s subject.
- **Pair first, write the record second, restart third,** once for a
  batch of changes. One record whose secret is missing stops the whole
  server at start (exit code 2). On the Linux service a sixth start
  within five minutes is refused.

## Real run or rehearsal

The stages below need the server machine on the home network, the devices
switched on, and the human at them. When one of those is missing today
(you work on another machine, the human is away, you may not touch the
network), do not improvise with made-up records in the checkout's `ev/`:
that is the live home. Make a rehearsal copy outside the checkout: a
second server on `127.0.0.1` with documentation addresses (`192.0.2.x`)
that contacts no device. It proves the records, room names and routines;
it proves nothing about a device.

A rehearsal needs stage 1 (checkout and Python; no running server),
questions 2 to 4 of stage 2, and stage 4. Then
[references/rehearsal.md](references/rehearsal.md) replaces stages 6, 7
and 10. Stages 3, 5, 8 and 9 cannot be rehearsed.

## Stage 1: find the checkout and the install layout

Ask: "Where is Haaland downloaded on this machine, and how does it run: as
a Linux service, in Docker, or started by hand?" Do not assume a path. A
checkout is a directory that holds the `haaland` launcher and
`ev/sunucu.py`:

```
cd ~/haaland && test -f haaland && test -f ev/sunucu.py && echo "checkout ok"
```

No checkout: `git clone https://github.com/hakansuluoglu/haaland.git ~/haaland`.
No server installed or running yet: do `setting-up-haaland` first.

The layout decides how every later command is written:

| | A. Linux service | B. Docker | C. Checkout, by hand |
|---|---|---|---|
| Run a tool | `sudo /opt/haaland/app/kurulum/arac.sh ev.arac.NAME` | `docker compose run --rm ev python -m ev.arac.NAME` | `yazilim/.venv/bin/python -m ev.arac.NAME` |
| Python for this skill's scripts | `/opt/haaland/app/yazilim/.venv/bin/python` | `yazilim/.venv/bin/python` | `yazilim/.venv/bin/python` |
| Data files | `/opt/haaland/app/ev/`, owner `haaland`, mode 600 | `ev/` in the checkout | `ev/` in the checkout |
| Restart | `sudo systemctl restart haaland-ev.service` | `docker compose restart ev` | the way it was started: Ctrl+C and run it again |
| Log | `sudo journalctl -u haaland-ev -n 50 --no-pager` | `docker compose logs --tail 50 ev` | the terminal, or `./haaland kayit ev` |

Commands in this skill are written in form C and **run from the checkout
root**. Anywhere else they fail with `No module named 'ev'`. Translate
the prefix for A and B.

- The scripts of this skill need a Python that has the repository's
  packages: `yazilim/.venv` in the checkout. If it is missing, create it
  (Python 3.13 or newer):
  `python3 -m venv yazilim/.venv && yazilim/.venv/bin/python -m pip install -r requirements.txt`.
  Check: `yazilim/.venv/bin/python -c 'import ev.sunucu; print("ok")'`.
- On layout A you cannot edit the data files as yourself: pull a copy,
  edit, push it back. Commands and the "always pull first" rule:
  [references/registry-fields.md](references/registry-fields.md#editing-on-a-linux-service-install).
- Layout C: `./haaland yeniden ev` restarts only a server started with
  `./haaland baslat ev`, and that launcher opens the server to the whole
  home network. Do not use it for a server that listened on `127.0.0.1`.

Verify: the server answers. `curl -s http://127.0.0.1:8757/cihazlar` prints
`{}` for an empty home or a JSON object keyed by device id. Use the real
port if `EV_PORT` was changed. No answer: go to `setting-up-haaland`.

## Stage 2: interview the human

Ask before touching the network. One question at a time is fine. The
first question decides the plan.

1. "Is the machine that runs Haaland at home right now, on the same
   router as the devices, with no VPN? May I search that network for
   devices, and may the server check them about once a minute?" No to
   the first part: rehearsal only. No to the scan: stage 3 without it,
   `EV_ONARIM=0` (setting-up-haaland, settings) so that the server does not
   search either, and in stage 9 only `--ev-agi-ogren --zorla`.
2. "Which rooms do you want in the panel, and what do you call them?"
3. For each room: "Which devices are there that you control from a phone
   or a remote? Brand, and model if you know it." Ask for a photo of the
   label or the name shown in the vendor app when they do not know. A
   robot vacuum belongs to the room where its dock stands.
4. For each device: "Which app do you use for it, and does that app need an
   account?" The app decides the path (Dreamehome or Xiaomi Home for a
   vacuum, SmartThings for a Samsung device). For a vacuum also ask for
   the model name on the app's device information screen.
5. "Do you know the devices' network addresses?" Most people do not.
   Then: "Can you open your router's list of connected devices?"
6. "Do you run Home Assistant, or have a backup of it?" See stage 3.
7. "Is there a device I must not switch during certain hours, or at all?"
   Write the answer down and obey it in stage 8.
8. Book the human's time. Pairing cannot be done for them:

| Device | What only the human can do | Where |
|---|---|---|
| Philips Hue | press the bridge button within 30 seconds of the tool's start | at the bridge |
| LG TV | TV on; accept a prompt with the remote within 2 minutes | at the TV |
| Samsung air conditioner | switch the unit off, then on with its remote, within 60 seconds | at the unit |
| Xiaomi, Dreame | type the account's e-mail and password, and usually a code sent by e-mail or SMS, into a terminal | a keyboard on the server machine, or an SSH session into it |
| Home Connect coffee machine | sign in to Home Connect in a downloader program and hand over a file | their own computer |
| Yeelight | switch on "LAN Control" for each lamp | the Yeelight app |
| SmartThings | create a token on Samsung's site and type it into a file | a browser, an editor |

   Ask: "When can you be at these devices, and can you get a terminal on
   the server machine?" For a box without a screen that means SSH from a
   computer, or a keyboard and screen plugged in; a phone is not enough.

Write the inventory as a table: room, device, brand and model, app,
account yes or no, address known or not. Keep it out of the repository.

Verify: every device the human named has a row. Read the table back.

## Stage 3: discover, read-only

Ask once more right before: "May I search your home network now? It asks
devices who they are and changes nothing." Run it on the server machine.

```
yazilim/.venv/bin/python -m ev.arac.kesfet
```

It writes nothing and prints one line per find: `wiz IP mac=…`,
`yeelight IP model=…` (only lamps with "LAN Control" on),
`hue IP kimlik=…` (`kimlik` is the bridge id) and `cast IP ad=…`. Keep
the addresses, the MACs and the bridge id in your notes.

The scan does not find LG TVs, Samsung air conditioners, Xiaomi and Dreame
devices, coffee machines or cameras. When the human knows no addresses,
get them in this order, cheapest first:

1. the scan above (WiZ, Yeelight, Hue bridge, Cast);
2. the Xiaomi login tool: it lists every Xiaomi device with its address;
3. the TV's own network settings screen; the Hue app's bridge settings;
4. the router's device list, read out by the human, for the rest (air
   conditioner, coffee machine) and for MAC addresses.

No scan allowed: steps 2 to 4 only, then confirm a Hue bridge or Cast
device with a single-address probe. No address by any route: that device
waits. Do not guess. Details and what to do when nothing is found:
[references/discovery.md](references/discovery.md).

Home Assistant backup: copy its `.storage/core.config_entries` file to the
server machine and run
`yazilim/.venv/bin/python SKILL_DIR/scripts/import_ha_backup.py FILE`.
It writes nothing, prints draft records for Xiaomi devices that have a
local token, lists the other integrations and never prints a token.
`--write-secrets` then stores the tokens in `ev/gizli.json`. Everything
else in a backup (Hue, the TV, a Dreame vacuum added through its own
integration) is an inventory line only and is paired again.

Verify: every inventory row has an address, or is marked "cloud" or "not
found". Failure: the last section of discovery.md.

## Stage 4: map each device to a driver

| Device | `surucu` (driver) | Path | Pairing | The record comes from |
|---|---|---|---|---|
| WiZ bulb | `wiz` | local | none: [wiz.md](references/wiz.md) | you: address and MAC from the scan |
| Yeelight lamp | `yeelight` | local | switch in its app: [yeelight.md](references/yeelight.md) | you: address from the scan |
| Philips Hue | `hue` | local | bridge button: [hue.md](references/hue.md) | drafts printed by `ev.arac.hue_esle` |
| Google Cast speaker or soundbar | `cast` | local | none: [cast.md](references/cast.md) | draft printed by `ev.arac.kesfet --cast-adres IP` |
| LG webOS TV | `webos` | local | prompt on the TV: [lg-webos.md](references/lg-webos.md) | `ev.arac.webos_esle` **writes** the record `tv` itself |
| Samsung air conditioner, 2016-2019 | `samsung_klima` | local | at the unit: [samsung-ac.md](references/samsung-ac.md) | draft printed by `ev.arac.klima_esle` |
| Xiaomi air purifier | `miio` | local | account login once: [xiaomi.md](references/xiaomi.md) | draft printed by `ev.arac.xiaomi_token` |
| Xiaomi camera | `xiaomi_kamera` | cloud | same login: [xiaomi.md](references/xiaomi.md) | you, from that tool's diagnostics file |
| Dreame robot vacuum | `dreame` | cloud or local | account login: [dreame.md](references/dreame.md) | draft printed by `ev.arac.dreame_giris` or `ev.arac.xiaomi_token` |
| Home Connect coffee machine | `homeconnect_yerel` | local | profile download: [home-connect.md](references/home-connect.md) | you: address and MAC from the router |
| Other Samsung SmartThings device | `smartthings` | cloud | personal token: [smartthings.md](references/smartthings.md) | you: `st_id` from `ev.arac.kesfet --smartthings` |

Required fields, secrets, actions, tested models and limits per driver:
[references/drivers.md](references/drivers.md). Read the row before you
promise the human anything; most drivers were tested on one model. No row
fits: say so plainly. Do not point a similar-looking driver at the device.
Offer the `writing-device-drivers` skill, and leave the device out of
`cihazlar.json` until a driver exists.

Verify: each inventory row carries a driver name or "no driver". Tell the
human which devices will work, which need an account, and which will not.

## Stage 5: pair

WiZ, Yeelight and Cast need no secret; skip to stage 6 for those. For
every other brand follow its reference file, at the time booked in
stage 2. Three facts hold for all of them:

- **The human must be at the device** for Hue, the LG TV and the Samsung
  air conditioner. The tools wait a fixed time and your output may not
  reach the human live: agree on a signal first, or let them run the
  command in their own terminal.
- **Login tools refuse to run without a real terminal.** Started by you,
  `ev.arac.xiaomi_token` and `ev.arac.dreame_giris` exit with code 2 and
  `Bu aracı kendi terminal pencerende çalıştırmalısın` (run this in your
  own terminal window). The human runs them on the server machine and
  types the password there. You never see it.
- **Do not repeat a failed login.** Xiaomi sends a few verification codes a
  day; Dreame locks the account after repeated wrong passwords.

Verify: `yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py` prints
the stored key names, never the values, on its line
`secrets (key names only): …`. One table of what each brand's pairing
leaves where:
[references/registry-fields.md](references/registry-fields.md#what-each-pairing-leaves-behind).
Each brand's reference file has a "When it fails" section.

## Stage 6: write the records

Take each record from the source in the last column of the stage 4 table,
not from memory. Paste a draft as printed, then correct only `ad`,
`takma_adlar` and `oda`: `hue_id`, `kopru_kimligi`, `parmak_izi`,
`token_adi`, `did`, `bolge`, `st_id` and the TV's `mac` exist only there.

If `ev/gizli.json` does not exist yet, create it empty with mode 600:
`(umask 077; printf '{}\n' > ev/gizli.json)`. Do not copy
`ev/cihazlar.ornek.json` or `ev/gizli.ornek.json` over as they are: the
placeholders stop the server or are taken for a real secret.

`ev/cihazlar.json` is one JSON object, device id to record:

```json
{
  "salon_lamba": {
    "ad": "Salon lambası", "takma_adlar": ["lamba", "living room lamp"],
    "oda": "salon", "tur": "isik", "surucu": "wiz",
    "adres": "192.168.1.50", "mac": "aa:bb:cc:dd:ee:ff"
  }
}
```

- The id is lower-case letters, digits and underscores. It appears in URLs
  and routines; do not rename it later.
- `ad` (name), `oda` (room), `tur` (type) and `surucu` (driver) are
  required. `tur` is one of `isik` (light), `klima` (air conditioner), `tv`,
  `soundbar`, `supurge` (vacuum), `temizleyici` (air purifier), `kahve`
  (coffee), `kamera` (camera), `priz` (plug), `diger` (other).
- `oda` is **one lower-case word** (`salon`, `mutfak`, `bedroom`). The
  display name goes in `ev/odalar.json`:
  `{"salon": {"ad": "Living room", "sira": 1}}`.
- `takma_adlar` (aliases) may be in any language; the voice grammar's
  verbs stay Turkish (`living room lamp kapat`).
- Write `mac` whenever you know it: it is how a device is found again
  after its address changes. Mark every camera `"ozel": true` (private).

Every field, the per-driver extras, room and secret file formats:
[references/registry-fields.md](references/registry-fields.md).

## Stage 7: check offline, then restart once

```
yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py
```

The script builds every driver the way the server does at start, with the
network blocked. It changes nothing and prints no secret. Options:
`--repo DIR`, `--data-dir DIR`, `--json`. Layout A: run it on the pulled
copy, or as root against the box (registry-fields.md has the command).
Its `checkout:` line must name the home you are working on.

Loop: fix every `ERROR` line, run again, until the summary says
`0 error(s)`. A `REHEARSAL` line means a made-up value (a documentation
address, an all-zero id, a "placeholder" secret): a live home must have
none. Read each `warning` and decide with the human.

A clean result proves the files are well formed, not that an address
answers, a secret is accepted or a `hue_id` exists on the bridge: stage 8
does that. Then restart the server once (stage 1 table).

Verify: `curl -s http://127.0.0.1:8757/cihazlar` lists the new ids.
Failure: the server did not come back. Read the log; the line starts
`Ev servisi acilamadi` (service could not start) and names the cause. The
messages and their fixes are in
[references/verifying.md](references/verifying.md#start-up-refusals).

## Stage 8: verify each device

Per device, in this order. Stop at the first failure and fix it.

1. State, no side effect: `curl -s http://127.0.0.1:8757/durum/ID` returns
   `{"tamam": true, "durum": {...}}`. Compare with what the human sees:
   "Is the lamp off right now?"
   **TV and Cast devices** answer `"durum": {"acik": false, "ulasiliyor":
   false}` when nothing answers at the address: the device is off, or
   the address is wrong. Ask the human to switch the device on and read
   again: a state that carries `ses` (volume) proves the address.
2. One harmless action, **with consent**. List what the device can do:
   the `eylemler` (actions) array of that id in `GET /cihazlar`. Pick the
   mildest one from the table in
   [references/verifying.md](references/verifying.md#a-mild-test-action-per-device-type),
   tell the human what will happen, wait for a yes, then:

```
curl -s -X POST http://127.0.0.1:8757/eylem/ID/ac
curl -s -X POST -H 'Content-Type: application/json' -d '{"deger": 40}' http://127.0.0.1:8757/eylem/ID/parlaklik
```

   `{"tamam": true}` means the driver sent the command, not that the
   device obeyed. Ask the human what happened, read the state again, and
   put the device back the way it was.
3. Health, no side effect: `curl -s http://127.0.0.1:8757/saglik`. The
   device's `durum` should be `tamam` (ok). `bekliyor`: not probed yet,
   wait a minute. `ag_yok`: the server has not verified its home network
   yet and probes nothing; that is stage 9, not a device fault. `kapali`
   (off; TV and Cast only): no answer, so off or a wrong address; step 1
   with the device on tells which. Other values:
   [references/verifying.md](references/verifying.md#health-values).

Never use as a test: `supur` (vacuum start), `icecek` or `favori` (brew),
TV or soundbar volume up, an air conditioner mode change. If the human
wants one of them tested, they say so and they are in the room.

Failure: HTTP 502 with `{"hata": "…"}`, the driver's own message;
`timed out` means the device did not answer. HTTP 400 `'ACTION' bir değer
ister`: the action needs `{"deger": …}`. The common ones:
[references/verifying.md](references/verifying.md#action-errors).

## Stage 9: teach the home network and fix addresses

The server acts on its own (health probes, address repair, timed
routines, "switch off in N minutes") only when it has verified that it is
on the home network. A fresh server has not: `/saglik` shows local
devices as `ag_yok` and the coffee machine driver does not connect.

```
curl -s http://127.0.0.1:8757/onar
```

Read `ev_agi.durum` (home network state): `evde` (at home) is the goal.
`ogrenilmedi` (not learned) is normal at first. The server learns by itself
when more than half, and at least two, of the local devices whose record
carries an identity (`mac`, Hue `kopru_kimligi`, air conditioner
`parmak_izi`) answer with that identity. To make it try now:
`curl -s -X POST http://127.0.0.1:8757/onar`, wait ten seconds, read
`GET /onar` again. Fewer than two such devices, or still `ogrenilmedi`:
ask the human to confirm that the server is at home with no VPN active,
then teach it by hand:
[references/address-repair.md](references/address-repair.md#teaching-the-home-network).

Ask the human to give every local device a fixed address in the router
("DHCP reservation"). When an address changes anyway, the server finds the
device again by identity; the same reference says which devices it cannot.

Verify: `ev_agi.evde` is `true`, and every local device that is switched
on shows `tamam` in `/saglik`.

## Stage 10: a first routine

Ask what they would use daily: "everything off at night", "lights on at
sunset". Create it through the running server, not by editing the file:
the server keeps routines in memory and overwrites hand edits.

Build the steps from each device's `eylemler` in `GET /cihazlar`, not
from the wording of the wish. "Everything off" has no single action: a
Cast speaker and a Dreame vacuum have no `kapat` (switch off). The
nearest steps are `sessiz` (mute) or `durdur` (stop) for the speaker,
`sarja_gonder` (return to dock) or `durdur` for the vacuum. Read the plan
back device by device; the human chooses, also which devices stay out.
Table: [references/routines.md](references/routines.md#everything-off).

```
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"baslik": "Good night", "tetik": ["good night"], "adimlar": [{"cihaz": "salon_lamba", "eylem": "kapat"}]}' \
  http://127.0.0.1:8757/rutinler
```

It answers `{"tamam": true, "kimlik": "good_night", …}`. `baslik` is the
title, `tetik` the spoken phrases, `adimlar` the steps (device id, action,
optional `deger`). An error names the step: `1. adım: bilinmeyen cihaz`
(step 1: unknown device), `1. adım: bu cihazda böyle bir eylem yok` (this
device has no such action). Timed routines, conditions, the file format
and the limits: [references/routines.md](references/routines.md).

Verify, with consent because it switches every device in its steps
(saying a trigger phrase to `POST /soz` does the same):
`curl -s -X POST http://127.0.0.1:8757/rutin/good_night`. The answer is
HTTP 200 **even when every step failed**. Read the body: each entry of
`adimlar` must have `"tamam": true`, and `ozet` (summary) must end in
`tamam`. An `ozet` with `ama … ulaşamadım` (but could not reach …) names
the devices that failed. For a timed routine, the read-only
`yazilim/.venv/bin/python -m ev.arac.gunes` prints the next firing time.

To see which devices a spoken sentence would switch, without switching:
`yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py --say 'salondaki lambayı kapat'`.
A sentence with a type word and no device name reaches every device of
that type in the room.

## Hand-over checklist

- [ ] Every device from the inventory is working, or the human was told
      why not (no driver, cloud only, untested model).
- [ ] `check_home.py` ends with `0 error(s)` and no `REHEARSAL` line;
      warnings were discussed.
- [ ] Every device answered a state read or a test action that the human
      confirmed by looking at it. TVs and Cast devices: while switched on.
- [ ] `/saglik` shows no `kopuk`, `yanlis_cihaz` or `ag_yok`, and
      `ev_agi.evde` in `GET /onar` is `true`.
- [ ] Cameras carry `"ozel": true`. `ev/gizli.json` has mode 600. Fixed
      addresses are set in the router, or the human knows why to.
- [ ] `git status --short` shows none of the user data files. A rehearsal
      copy, if one was made, is stopped and deleted.
- [ ] The human opened the panel and switched one device themselves, and
      heard device by device what each routine does and does not do.
- [ ] They know what comes next: `drawing-floor-plans` for room plans,
      `setting-up-voice` for voice, `customizing-the-panel` for the panel.

## Limits to say out loud

- Each driver was tested on one model, some only against a fake device.
  drivers.md says which. A first real action may fail; that is expected
  and reportable, not the human's mistake.
- Voice commands and the panel text are Turkish (voice commands also take
  a fixed set of English patterns); routine trigger phrases can be in any
  language. One LG TV and one camera per home.
  SmartThings personal tokens expire after 24 hours: not for daily use.
- Dreame through the Dreamehome cloud and the Xiaomi camera need the
  internet and a stored vendor session. Discovery and repair work only
  inside the server's own /24 network.
- The authors of this skill ran stages 1, 6, 7, 8 and 10, the rehearsal
  and the scripts on layout C with address repair and the scheduler off,
  against a fake WiZ bulb and addresses where nothing answers. Pairing,
  the full scan, home-network learning, address repair, timed firing and
  layouts A and B are written from the source. When a step behaves
  differently, trust the tool's own output and the driver's file header.

## Glossary

| Turkish | Meaning |
|---|---|
| `ev`, `cihaz`, `oda`, `rutin` | home (the server package), device, room, routine |
| `cihazlar.json`, `odalar.json`, `rutinler.json`, `gizli.json` | devices, rooms, routines, secrets file |
| `ogrenilen.json`, `ornek`, `DOLDUR` | what the server learned; example (`cihazlar.ornek.json`); its "fill in" placeholder |
| `kimlik`, `ad`, `takma_adlar`, `tur`, `surucu`, `adres` | id or identity, name, aliases, type, driver, address |
| `ozel`, `kroki`, `simge` | private (hidden from guests), floor-plan marker, icon |
| `arac`, `kesfet`, `esle`, `onar` | tool, discover, pair, repair |
| `eylem`, `eylemler`, `deger` | action, actions, value |
| `durum`, `saglik`, `acik`, `ulasiliyor` | state, health, is on, reachable |
| `ac`, `kapat`, `sessiz`, `durdur`, `sarja_gonder` | switch on, switch off, mute, stop, return to dock |
| `tamam`, `hata`, `bekliyor`, `kopuk`, `kapali`, `sallantida` | ok, error, waiting, disconnected, switched off, failing but not given up |
| `yanlis_cihaz`, `eslestirilmemis` | wrong device at that address, not paired |
| `ev_agi`, `evde`, `ag_yok` | home network, at home, home network not verified |
| `baslik`, `tetik`, `adimlar`, `ozet` | title, trigger phrases, steps, summary |
