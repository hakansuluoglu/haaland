# Discovery

`ev.arac.kesfet` (discover) finds devices and prints what it found. It
writes no file and changes no device. Run it from the checkout root, on
the machine the server runs on.

## Contents

- [When the human knows no addresses](#when-the-human-knows-no-addresses)
- [Before the first scan](#before-the-first-scan)
- [The full scan](#the-full-scan)
- [One address only](#one-address-only)
- [SmartThings device list](#smartthings-device-list)
- [Home Assistant backup](#home-assistant-backup)
- [Devices the scan does not find](#devices-the-scan-does-not-find)
- [When nothing is found](#when-nothing-is-found)

## When the human knows no addresses

That is the normal case. Nobody needs to know an address in advance; each
kind of device has a place where its address can be read. Work down this
list and stop as soon as every inventory row has one.

| Step | Gives the address of | Needs from the human |
|---|---|---|
| 1. The full scan (below) | WiZ bulbs, Yeelight lamps with "LAN Control" on, the Hue bridge, Cast devices | a yes to the scan |
| 2. `ev.arac.xiaomi_token` ([xiaomi.md](xiaomi.md)) | every Xiaomi device of the account: purifier, camera, a vacuum in Xiaomi Home | the account login, in their own terminal |
| 3. The device's own screen or app | LG TV: its network settings screen. Hue bridge: the Hue app, bridge settings | to read it out |
| 4. The router's device list | everything else: Samsung air conditioner, coffee machine; and MAC addresses | to open the router's page and read the entries |
| none needed | a Dreame vacuum in the Dreamehome app, SmartThings devices | |

Rules for this search:

- The human reads addresses to you or pastes the list. Do not ask for the
  router's password and do not log in to the router yourself.
- Router lists name devices badly ("ESP_1A2B3C", "android-…"). Match by
  elimination: ask the human to unplug the device, reload the list and
  see which entry went offline.
- When the scan is not allowed or cannot run (the server machine is not
  at home, Docker Desktop on macOS or Windows, the human said no): use
  steps 2 to 4 only. Confirm a Hue bridge or a Cast device afterwards
  with the single-address probes below; they send no broadcast.
- Never find addresses by trying them one after another, with this
  repository's tools or any other (ping loops, port scanners). That
  touches every device on the network without anyone having agreed.
- A device whose address cannot be found today waits. Leave it out of
  `cihazlar.json`; do not write a guessed or made-up address. To go on
  with names, rooms and routines meanwhile, use a rehearsal copy:
  [rehearsal.md](rehearsal.md).

## Before the first scan

Ask the human. What goes onto the network in a full scan:

- one UDP broadcast to port 38899 (WiZ),
- one SSDP multicast to 239.255.255.250:1982 (Yeelight),
- two mDNS multicast questions to 224.0.0.251:5353 (Hue, Cast),
- then one plain HTTP read from each Hue bridge or Cast device that
  answered, to confirm what it is.

Every device on the network sees the broadcasts; only matching devices
answer. Nothing is switched and no key is sent. It takes about fifteen
seconds.

Run it on the home network only. On a guest Wi-Fi, an office network or a
VPN it reaches other people's devices.

## The full scan

```
yazilim/.venv/bin/python -m ev.arac.kesfet
```

Output, with example values:

```
WiZ taraniyor...
  wiz  192.168.1.50  mac=aabbccddeeff
Yeelight taraniyor...
  yeelight  192.168.1.51  model=MODEL
Hue koprusu araniyor...
  hue  192.168.1.52  kimlik=0123456789abcdef  model=MODEL  api=VERSION
Cast alicisi (soundbar/hoparlor) araniyor...
  cast  192.168.1.54  ad=NAME  model=MODEL  uretici=MAKER
```

`taraniyor` and `araniyor` mean "scanning" and "searching". A heading with
no line under it means none found. Keep the output in your notes, not in
the repository.

What to do with each line:

- `wiz`: the record needs `adres` and `mac`. Which bulb is which room is
  not in the output. Ask the human to name them one by one: read each
  bulb's state (`durum`) after they switch one off at the wall, or, with
  consent, switch one on and ask which lit up.
- `yeelight`: `adres`. A lamp that is missing has "LAN Control" off.
- `hue`: run the pairing tool with that address; it lists the lights.
- `cast`: probe the address (next section) to get a draft record.

## One address only

Quieter: no broadcast, one HTTP read from the address you name.

```
yazilim/.venv/bin/python -m ev.arac.kesfet --hue-adres 192.168.1.52
yazilim/.venv/bin/python -m ev.arac.kesfet --cast-adres 192.168.1.54
```

- `--hue-adres` prints the `hue …` line and the pairing command, or
  `192.168.1.52 adresinde Hue koprusu bulunamadi` (no Hue bridge at that
  address).
- `--cast-adres` prints the `cast …` line and a draft record under
  `cihazlar.json taslagi:` (draft). The draft uses the id `soundbar`,
  `tur: "soundbar"` for a device without a screen and `tur: "diger"`
  otherwise. Rename the id and set `oda`. Or
  `… adresinde Cast alicisi bulunamadi` (no Cast receiver).
- Both exit with code 0 whether or not something was found. Read the text.

## SmartThings device list

```
yazilim/.venv/bin/python -m ev.arac.kesfet --smartthings
```

Prints `st_id  name` per device. This is a vendor-cloud call: it sends the
`smartthings_token` from `ev/gizli.json` to SmartThings. Ask first.
Without the key it prints `ev/gizli.json'da smartthings_token yok` and
sends nothing. A value with a space in it (the sentence from
`gizli.ornek.json`) is refused the same way, with
`smartthings_token gecerli bicimde degil`. See
[smartthings.md](smartthings.md).

## Home Assistant backup

Home Assistant keeps integration settings in the file
`.storage/core.config_entries` of its configuration directory. For the
Xiaomi Miio integration that file holds each device's address and local
token in plain text. The human copies the file to the server machine; it
is a secrets file, so keep it out of the repository and delete it after.

```
yazilim/.venv/bin/python SKILL_DIR/scripts/import_ha_backup.py FILE
yazilim/.venv/bin/python SKILL_DIR/scripts/import_ha_backup.py FILE --write-secrets
```

Without `--write-secrets` it only looks. It prints:

- the checkout it works on (`checkout: …`),
- a draft record per Xiaomi device with a usable local token. The driver
  is chosen from the model: a model in the purifier table becomes `miio`,
  a model in the vacuum table becomes `dreame`. `oda` is `DOLDUR`: set it.
- a "skipped" line per Xiaomi device it cannot use (no local token, a
  camera, a model without a driver),
- the other integrations by name and address, each with the reference
  file to read. Their keys are not reusable: Hue, LG and the others must
  be paired again with Haaland's own tools.

With `--write-secrets` it stores each token as `miio_token_<id>` in
`ev/gizli.json` (mode 600, written atomically). An existing key with a
different value is kept unless `--replace` is given. It never prints a
token. Options: `--repo DIR`, `--data-dir DIR`. Exit code 0 when drafts
or an inventory were printed, 1 when the file holds nothing usable or a
write failed, 2 when the file or the checkout is unreadable. It refuses
`--write-secrets` (exit code 2) when the only checkout it finds is the
copy the script itself sits in: run it from the checkout root or name
the checkout with `--repo`.

Layout A: the secrets live on the box, not in the checkout. Pull
`gizli.json`, run the script with `--write-secrets` in the checkout,
push the file back at once and delete the checkout copy; the commands
are in
[registry-fields.md](registry-fields.md#editing-on-a-linux-service-install).
Not run on a real install by the authors of this skill.

Then paste the drafts into `cihazlar.json`, fix `ad`, `oda` and
`takma_adlar`, and continue with stage 7 of the skill.

A token from a backup stops working when the device was removed and added
again in the Xiaomi Home app since the backup. The device then answers
"token may be wrong"; fetch a new one ([xiaomi.md](xiaomi.md)).

**A Dreame vacuum in a backup** shows up in one of two ways. Added
through Home Assistant's Xiaomi Miio integration (an `xiaomi_miio` entry
with a local token), it becomes a draft with the local record shape,
provided its model is in the driver's table. Added through a separate
Dreame integration (the script names the `dreame_vacuum` entry), it is
an inventory line only: nothing is imported, and the vacuum is set up
again from [dreame.md](dreame.md). A vacuum that is in neither list is
not in the backup; ask the human which app it is registered in. This
paragraph was checked with made-up backup files only, never with a real
Home Assistant backup.

The repository's own `python -m ev.arac.kesfet --ha-yedek FILE` reads the
same file and picks the driver from the model the same way. A model in
neither table (a camera among them) is left out with an `atlandi: …`
(skipped) line. It does not print tokens either, but it has no look-only
run: it stores the tokens in `ev/gizli.json` at once. It also does not
list the other integrations, does not notice a device that is already in
`cihazlar.json`, and does not carry the MAC. Use the script.

## Devices the scan does not find

| Device | Where the address comes from |
|---|---|
| LG TV | TV menu: network settings; or the router's device list |
| Samsung air conditioner | the router's device list (look for a Samsung entry that is not the TV) |
| Xiaomi purifier, camera, vacuum | `ev.arac.xiaomi_token` lists name, model and address |
| Dreame vacuum on the Dreamehome cloud | no address needed |
| Home Connect coffee machine | the router's device list (address and MAC) |
| SmartThings device | no address; `--smartthings` gives the `st_id` |

For the router's list, ask the human to open it and read you the entries,
or to tell you name and address for each device. Do not ask for the
router password.

## When nothing is found

Check in this order:

1. Is the server machine on the same network as the devices? Compare the
   first three numbers of its address with a device's address in the
   vendor app. A box on a guest Wi-Fi or another VLAN sees nothing.
2. Wi-Fi "client isolation" or "AP isolation" on the router blocks
   device-to-device traffic. The human must switch it off for the home
   network.
3. A firewall on the server machine may drop the answers. On Linux:
   `sudo ufw status`.
4. Docker (layout B): the compose service uses host networking, which is
   required for broadcasts. Discovery from the container was not tested.
   On Docker Desktop for macOS or Windows it cannot work.
5. The device is asleep or unplugged. Yeelight needs "LAN Control" on.
6. A VPN that carries all traffic is active on the server machine.

When the scan stays empty but the vendor app shows the address, write the
record by hand with that address and go on. Verification in stage 8 shows
whether the device answers.
