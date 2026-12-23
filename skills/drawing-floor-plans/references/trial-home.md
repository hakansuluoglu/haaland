# A trial home: bound markers before the devices exist

Optional. The demo shows your plan, but its fake devices are never bound to
your markers. Use a trial home when the human wants to see the room as it
will look with its own devices (their names, tiles and solid buttons)
before those devices are paired, or when you want to prove the `"kroki"`
fields before touching the real registry.

A trial home is a second server in a folder of its own, with made-up
records at addresses where nothing can answer. It is the "rehearsal" of the
`adding-devices` skill plus your plan. Do not get the same effect by adding
made-up records to the real `ev/cihazlar.json` or by starting
`python -m ev.sunucu` in the checkout: both make the real server, or a
second one, probe real addresses.

## Contents

- [What you need](#what-you-need)
- [1. Make the copy](#1-make-the-copy)
- [2. Write made-up records](#2-write-made-up-records)
- [3. Draw the plan into the copy](#3-draw-the-plan-into-the-copy)
- [4. Start, look, verify](#4-start-look-verify)
- [What you will see](#what-you-will-see)
- [5. Stop and clean up](#5-stop-and-clean-up)
- [From the trial to the real home](#from-the-trial-to-the-real-home)

## What you need

`SKILL_DIR` is this skill's directory, as in SKILL.md. Commands run from the
checkout root.

- The `adding-devices` skill next to this one: its script
  `SKILL_DIR/../adding-devices/scripts/rehearsal_home.py` makes and starts
  the copy. It is there in a checkout (`skills/adding-devices`) and in a
  plugin install. This skill was copied alone: skip this file; the binding
  report of SKILL.md stage 7 is the check you have.
- The preamble of SKILL.md stage 1 (`$PY`, checkout root).
- A free port. The examples use 8790, the script's default; the live server
  uses 8757 and the demo 8780.

## 1. Make the copy

```
"$PY" SKILL_DIR/../adding-devices/scripts/rehearsal_home.py /tmp/haaland-rehearsal
```

The folder must be new and outside the checkout. It gets the `ev` code
without any user data file (no devices, secrets, rooms file or plans), an
empty `ev/cihazlar.json` and an empty `ev/gizli.json`.

## 2. Write made-up records

Edit `/tmp/haaland-rehearsal/ev/cihazlar.json`. One record per device the
plan should show as bound:

```json
{
  "masa_lambasi": {"ad": "Masa lambası", "oda": "calisma_odasi", "tur": "isik", "surucu": "wiz", "adres": "192.0.2.11", "kroki": "masa_lambasi"},
  "tv": {"ad": "Televizyon", "oda": "calisma_odasi", "tur": "tv", "surucu": "wiz", "adres": "192.0.2.12", "kroki": "tv"}
}
```

- `oda` must give the plan's room id (SKILL.md stage 2). `kroki` is the
  marker id from the description. `ad` and `tur` are the real name and type
  you plan for the device; they decide the tile's text and icon.
- `adres`: `192.0.2.1` to `192.0.2.254`. That range is reserved for
  documentation; no device has such an address. The start command refuses
  a record without `adres` and any address that is not a documentation or
  loopback address.
- `"surucu": "wiz"` needs no other field and no secret, so it can stand in
  for a device of any `tur` when all you want is to look at the plan. The
  device's panel sheet then offers a lamp's actions; ignore it.
- You want the records to be the real ones later (right driver, right
  fields): the per-driver table of made-up fields is in the `adding-devices`
  skill, `references/rehearsal.md`, "Write made-up records". A cloud
  device (no `adres`) cannot keep its cloud record in a trial home: give
  its marker a `wiz` stand-in as above, or leave it unbound.
- Display names and order of rooms, if wanted:
  `/tmp/haaland-rehearsal/ev/odalar.json`, for example
  `{"calisma_odasi": {"ad": "Study", "sira": 1}}`. Without it the room is
  named as SKILL.md stage 2 says.
- Never put a real address or a real secret into the copy.

## 3. Draw the plan into the copy

```
"$PY" -m ev.arac.kroki_ciz ev/calisma_odasi/calisma_odasi-kroki-cihazlar.json --cikti /tmp/haaland-rehearsal/ev/calisma_odasi --kayit /tmp/haaland-rehearsal/ev/cihazlar.json
```

`--cikti` (output folder) must end with the room id. `--kayit` (registry
file) makes the report at the end use the copy's records: each marker must
show `-> <device id>`; `bağlı değil` (not bound) means the record's `kroki`
or `oda` is wrong. Repeat this command after every change of the
description; the server reads plan files again on every request.

## 4. Start, look, verify

```
"$PY" SKILL_DIR/../adding-devices/scripts/rehearsal_home.py /tmp/haaland-rehearsal --run --port 8790 > /tmp/haaland-rehearsal/server.log 2>&1 & echo $! > /tmp/haaland-rehearsal/server.pid
```

The script checks the copy, then becomes the server: bound to `127.0.0.1`,
address repair, timed routines and the voice forwarder off, state files in
the copy. A refusal (exit code 1) is in `server.log`, one line per reason.
The registry is read at start: after you change a record, stop (step 5,
first command) and start again.

```
curl -s http://127.0.0.1:8790/odalar
curl -s http://127.0.0.1:8790/kroki/calisma_odasi | "$PY" -c "import json,sys; [print(c['id'], '->', c['kimlik']) for c in json.load(sys.stdin)['cihazlar']]"
mkdir -p -m 700 /tmp/haaland-plan-shots
"$PY" SKILL_DIR/scripts/panel_screenshot.py http://127.0.0.1:8790/ /tmp/haaland-plan-shots/trial.png --room calisma_odasi --width 1280 --height 900
```

- `/odalar` must list the room with `"kroki": true` and its devices.
- The second command must print a device id, not `None`, for every marker
  you gave a record.
- `curl` ends with exit code 7: the server is not up. Read `server.log`. A
  `ModuleNotFoundError` there means this Python lacks the server's
  packages: create the checkout's environment (SKILL.md stage 1) and start
  again. With `wiz` records only, the server started here on a Python with
  none of the packages installed.

## What you will see

Nothing answers at the made-up addresses, so every bound button carries a
crossed-out signal icon and every tile reads `Cevap vermiyor` (not
answering); a group tile says `Bağlantı yok` (no connection). That is the
trial working as intended. What the picture does prove: which markers are
bound (solid ring, not dashed), the names and icons from the records, the
room's name and tab, and where the buttons sit.

A marker without a record stays dashed with a grey tile `henüz bağlı
değil` (not connected yet). A record without `"kroki"` shows its own tile
and leaves its marker dashed, so the device appears twice in the list.

While it runs, the trial server sends one health probe a minute to each
made-up address; those packets go to the documentation range and reach no
device. Only a weather question (`GET /hava`, or a sentence such as
"yarın hava nasıl" sent to `/komut`) makes it ask the public weather
service Open-Meteo for a forecast. Opening its panel or taking a
screenshot does not, and this skill sends no weather question.

## 5. Stop and clean up

```
kill "$(cat /tmp/haaland-rehearsal/server.pid)"
curl -s -m 2 http://127.0.0.1:8790/odalar; echo "exit $?"      # exit 7: stopped
rm -r /tmp/haaland-rehearsal
```

The pictures in `/tmp/haaland-plan-shots` are deleted in SKILL.md stage 8.

## From the trial to the real home

- The plan needs nothing: the description in the checkout's `ev/<oda>/` is
  the real one, and SKILL.md stage 5 draws it in place.
- The made-up records do not go into the real registry. The real records
  come from `adding-devices` (real addresses and pairing); then SKILL.md
  stage 7 adds the same `"kroki"` values to them.
