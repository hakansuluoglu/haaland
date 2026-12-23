---
name: drawing-floor-plans
description: Draws the floor plan ("kroki") of a room for the Haaland smart-home panel, so the room's devices appear as tappable buttons on a top-down sketch. Turns the home owner's measurements, hand sketch or photos into a room description file, generates the two files the server reads, previews them in the fake-device demo or the real panel with screenshots, and binds the plan's markers to registered devices. Use when someone says "draw my living room", "add a floor plan", "make a room map", "show my lamps where they are in the room", "put the devices on a plan", "update the plan, we moved the sofa", "add the new lamp to the plan", or when a room shows only a list and no plan, the plan is wrong or empty, or a marker is dashed and says "henüz bağlı değil" (not connected yet). Not for installing the server, adding devices or changing the panel's look, which have sibling skills.
license: MIT
compatibility: Needs a shell, Python 3.13 or newer and a clone of the Haaland repository. Screenshots need Chrome or Chromium on the same machine (optional).
metadata:
  repository: https://github.com/hakansuluoglu/haaland
---

# Drawing floor plans for Haaland

The Haaland panel can show a room as a top-down plan (`kroki`) with one
button per device at the place where the device stands. A room without a
plan is only a list. You do not draw anything by hand: you describe the room
as data, a tool in the repository draws it.

```
ev/<oda>/<oda>-kroki-cihazlar.json    room description: you write this
        |  python -m ev.arac.kroki_ciz
        v
ev/<oda>/<oda>-plan.svg               drawing        } the server reads
ev/<oda>/<oda>-cihazlar.json          marker list    } these two; never edit them
```

`<oda>` is the room id. The code, file names and tool messages are Turkish;
the glossary at the end translates them. Answer the human in their language.

`SKILL_DIR` below is the directory of this file. Every command runs from the
root of the Haaland checkout, which stage 1 finds. If this skill was
installed as a plugin or copied somewhere, `SKILL_DIR` is outside the
checkout, and a copy of the repository that sits around it there is not the
checkout: never draw in it.

## Rules that hold in every stage

- **A floor plan is private user data.** It shows the layout of a home and
  where the cameras are. Every file this skill creates under `ev/<oda>/` is
  git-ignored; stage 8 checks that. Never `git add -f` them, never upload a
  plan, a preview picture or the human's room photos to any outside service,
  and keep photos the human sends out of the checkout.
- **Looking never switches anything; tapping does.** In the panel a tap on a
  lamp's button turns the lamp on or off at once. Use screenshots to look.
  If you drive a browser yourself, click only in the demo, never in the real
  panel unless the human asked for that action.
- **Never start the real server (`python -m ev.sunucu`) to look at a plan.**
  Started by hand it contacts every device in the registry. Look at a server
  that already runs, or at the demo (stage 6).
- **This skill writes no device records.** In `ev/cihazlar.json` (the device
  registry) it adds one field, `"kroki"`, to records that exist. Finding,
  pairing and registering devices is the `adding-devices` skill. No network
  scan, no pairing here.
- **Do not edit `ev/kroki.py`, `ev/panel.html` or the two generated files.**
  Change the description and draw again.
- **Never expose the server** to take a screenshot from elsewhere. Work on
  the machine that runs it, on `127.0.0.1`.

## Stage 1: find the checkout, the layout and a Python

Ask: "Where is Haaland downloaded on this machine, and how does it run: as a
Linux service, in Docker, or started by hand?" Do not assume a path. A
checkout holds the `haaland` launcher and `ev/sunucu.py`. None on this
machine: `git clone https://github.com/hakansuluoglu/haaland.git ~/haaland`.

No server installed yet: you can still draw a room and preview it in the
demo (stages 2 to 6). Showing it in the real panel and binding (stage 7)
need `setting-up-haaland` and `adding-devices` first.

```
cd ~/haaland                      # the real path
PY=yazilim/.venv/bin/python; [ -x "$PY" ] || PY=python3
test -f ev/arac/kroki_ciz.py && test -f ev/kroki.py && echo "checkout ok"
"$PY" -c 'import sys; assert sys.version_info >= (3, 13), sys.version; print("python ok")'
"$PY" -c 'import ev.panel_demo; print("demo ok")'
```

The first two lines are the **preamble**. Every command below runs from the
checkout root and uses `$PY`. If your shell tool starts a new shell for each
command, put the preamble at the start of every command. No other variable
is carried from one block to the next.

- The drawing tool, the demo and this skill's two scripts use only the
  standard library. A plain `python3` of version 3.13 or newer is enough;
  the server's packages are not needed, because this skill never starts the
  server.
- `python ok` is missing (an `AssertionError` shows the version): that
  Python is too old. With `uv` installed, create the checkout's environment
  and run the block again:
  `uv venv --python 3.14 yazilim/.venv && uv pip install --python yazilim/.venv/bin/python -r requirements.txt`.
  Without `uv`: a Python 3.13 or newer has to be installed first (the
  system's package manager, or ask the human), then `setting-up-haaland`,
  stage 1, "The server's Python".
- `demo ok` is missing: `No module named 'ev'` means you are not in the
  checkout root. Any other `ModuleNotFoundError`: install the packages with
  the `uv` command above.

Where the server reads plans from depends on the layout:

| Layout | The server reads | After drawing |
|---|---|---|
| A. Linux service (`kurulum/kur.sh`) | `/opt/haaland/app/ev/<oda>/`, owner `haaland` | push the two files |
| B. Docker (`docker compose up ev`) | `ev/<oda>/` in the checkout (bind mount) | nothing |
| C. Started by hand from the checkout | `ev/<oda>/` in the checkout | nothing |

In every layout you draw in the checkout. The checkout must be on the
machine that runs the server, or you copy the two files there yourself.
Layout A, or layout B without a Python 3.13 on the host: read
[references/install-layouts.md](references/install-layouts.md) now. It has
the Python to use, the push commands and how to read the registry there.

## Stage 2: choose the room and learn its id

The folder name must be the server's id for the room, or the plan shows up
as a second, empty room. The id is the `oda` (room) value of the room's
devices in `ev/cihazlar.json`, lower-cased, Turkish letters made ASCII,
everything else `_`, cut at 30 characters. `"Çalışma odası"` gives
`calisma_odasi`, `"Living room"` gives `living_room`. The display names in
`ev/odalar.json` (rooms) do **not** count.

Learn which ids exist. Take the first row that applies:

| Situation | Do | You get |
|---|---|---|
| A server answers on this machine | `curl -s http://127.0.0.1:8757/odalar` | per room `"kimlik"` (the id) and `"kroki"` (plan exists or not) |
| No server, `ev/cihazlar.json` exists | the registry command below | the list of ids |
| Neither: a fresh checkout, no device registered | nothing to look up | no ids exist; you name the room now |

```
if [ -f ev/cihazlar.json ]; then "$PY" -c "import json; from ev import kimlik; print(sorted({kimlik.sade(c.get('oda'), 30) or 'diger' for c in json.load(open('ev/cihazlar.json')).values()}))"; else echo "no registry here"; fi
```

`curl` prints nothing and ends with exit code 7 when no server listens. The
port is 8757 unless `EV_PORT` was changed.

Then create the folder and an empty description. Pass the id from the list.
When no ids exist, pass the room's name in the human's words, in quotes; the
tool derives the id. `--olcu` is the room's inner size in centimetres, width
x depth. For a room that is not a rectangle, pass the size of the box
around it; stage 4 replaces it with the corner list.

```
"$PY" -m ev.arac.kroki_ciz --yeni calisma_odasi --olcu 420x310
```

It prints the path it wrote (the folder name is the id), then one of three
lines:

| Second line starts with | Meaning | Do |
|---|---|---|
| `oda kimliği "..." kayıtta var (N cihaz)` | The registry has N devices in this room. | Go on. |
| `UYARI: kayıtta "..." odasında cihaz yok; kayıttaki odalar: a, b` | The registry has no device in a room with this id; `a, b` are the ids it has. | Wrong name: undo with the two commands below the table, then run again with one of the listed ids. Right name, devices not registered yet: go on. |
| `kayıt yok (ev/cihazlar.json ...)` | No registry in this checkout, so the id was not checked. | Fresh checkout: go on. Tell the human that the room's devices must later be registered with this id as their `oda` value (`adding-devices`). Linux service install: compare with the `curl` output yourself. |

Undo a `--yeni` with a wrong name (here `mutfak`). Remove only the file it
printed, never the folder with `rm -r`: `ev/salon/` also holds shipped files.

```
rm ev/mutfak/mutfak-kroki-cihazlar.json
rmdir ev/mutfak 2>/dev/null || true      # stays when it holds other files
```

The name the panel shows for a room is not the id. It is the first of these
that exists: `ad` in `ev/odalar.json`; the registry's `oda` text when it is
not already the id; the `"ad"` you write in the description. A good `"ad"`
is therefore enough to name a room. `ev/odalar.json` (name, order, icon) is
`customizing-the-panel`'s subject.

One room per plan; do the rooms one at a time.

## Stage 3: ask the human

Only the human knows the room. Ask in one message, accept rough answers:

1. **Shape and size.** "Is the room a rectangle? How wide and how deep is
   it, wall to wall?" Not a rectangle: "Walk around the room clockwise from
   one corner and tell me the length of each wall and which way it turns",
   or "send a photo of a hand sketch with the lengths written on it".
2. **Which way is up.** "Which wall should be at the top of the picture?"
   Suggest the wall they face when they walk in, and the same direction for
   every room of the home.
3. **Doors and windows.** For each: which wall, how far from which corner,
   how wide. For a door also: which side the hinge is on, and does it open
   into this room. A balcony or glass sliding door counts as a door.
4. **Big furniture.** Sofa, bed, table, wardrobe, TV unit, rug: against
   which wall, roughly where, roughly how big.
5. **Devices.** Read them the room's devices (stage 2 output, or
   `curl -s http://127.0.0.1:8757/cihazlar`) and ask where each one is: "on
   the TV unit", "ceiling, middle of the room", "left of the sofa".
6. **Guests.** "Is there a device here that visitors must not see, such as a
   camera?" That marker gets `"ozel": true`.

No tape measure: two wall lengths by counting floor tiles or paces are
enough to start; say the result is approximate. From photos alone you can
only estimate proportions; say so, use the typical sizes in
[references/room-description.md](references/room-description.md#typical-sizes),
and ask for at least two real wall lengths. Everything is corrected in
stage 5, so do not interrogate: draw early.

The human does not know something, contradicts an earlier sentence, or you
work from a written request and cannot ask: do not stop and do not guess
freely. Use the defaults in
[references/room-description.md](references/room-description.md#when-the-human-gives-no-answer)
(which wall is up, a later statement against an earlier one, door place and
width, hinge end, furniture that stands free in the room, sizes) and list
every assumption next to the preview picture in stage 5, or in your final
report.

## Stage 4: write the description

Edit `ev/<oda>/<oda>-kroki-cihazlar.json`. The full format, the conversion
from "90 cm from the left corner" to coordinates, furniture kinds and a
worked example are in
[references/room-description.md](references/room-description.md). Read it
before the first plan. The rules that are easy to get wrong:

- Units are **centimetres**, inner size, wall to wall. `[0, 0]` is the top
  left corner of the picture; `x` grows to the right, `y` grows **down**.
- A rectangle is `"oda": {"ad": "...", "en": 420, "boy": 310}`. Any other
  shape: delete `en` and `boy` and write `"koseler"` (corners) instead, the
  corner points in order along the wall. `"ad"` is the room's name; write
  the display name.
- A door or window is two points on the same wall: `"bas"` and `"son"`.
- Furniture is a box: `x`, `y` of its top left corner, `en` (size along x),
  `boy` (size along y). `"sirt"` says which edge is the back or headboard:
  `ust` (top), `alt` (bottom), `sol` (left), `sag` (right).
- A device is `id`, `ad` (name), `tur` (type), `x`, `y`. The `id` is the
  marker id that stage 7 binds. Use the registry id of the device as marker
  id unless you have a reason not to; it keeps stage 7 simple.
- Only smart devices go under `cihazlar`. Every marker also appears in the
  room's list as a grey "not connected yet" tile until it is bound.
- Names of furniture (`"ad"`) appear only in the preview picture. The panel
  shows no text at all: furniture must be recognisable by shape.

## Stage 5: draw, look, fix, show the human

```
"$PY" -m ev.arac.kroki_ciz ev/calisma_odasi/calisma_odasi-kroki-cihazlar.json --onizleme
```

- **Exit code 2**: nothing was written. Each line is `key path: reason`,
  for example `esyalar[2].en: ...` is the third furniture entry, field `en`.
  Fix all of them and run again. Translations:
  [references/troubleshooting.md](references/troubleshooting.md).
- **Exit code 0**: it wrote `<oda>-plan.svg`, `<oda>-cihazlar.json` and the
  preview `<oda>-ustten.svg`, plus `<oda>-ustten.png` when Chrome or Chromium
  is installed. Lines starting with `uyarı:` are warnings: a device outside
  the room, furniture through a wall, a door leaf that hits furniture. Treat
  each as a mistake in the description until you have checked it.

Open `ev/<oda>/<oda>-ustten.png` and look at it yourself (no PNG: open the
`.svg` in any browser or image tool you have). The preview carries what the
panel hides: wall lengths, furniture names, numbered markers and a legend.
The tool moves a furniture name off markers and off other pieces lying on
it, inside the box or just below or above it. In a crowded spot (a screen
under the TV's marker) a name can still be hidden or run into another
name; that is only the label. A piece without `"ad"` gets no name.

Check, in this order:

- [ ] Every wall length printed outside the walls equals what the human said.
- [ ] Doors and windows are on the right walls; each door swings the right way.
- [ ] No furniture crosses a wall or blocks a door.
- [ ] Each numbered marker sits where the human said the device is.
- [ ] The picture is the right way up (stage 3, question 2).

Then send the human the PNG and ask: "Is this your room? What is in the
wrong place?" Add the list of what you assumed (stage 3). Change the
description, draw again, repeat until they agree. Two or three rounds are
normal.

## Stage 6: see it the way the panel paints it

The panel repaints the drawing in its own theme: tones instead of colours,
no text, cropped to the drawn shapes, its own device buttons. Look at that
before you call the plan done. Pictures go into one private folder outside
the checkout, deleted in stage 8:

```
mkdir -p -m 700 /tmp/haaland-plan-shots
```

**A Haaland server already answers on this machine** (layout B or C; layout
A after the push). The server reads the two files again on every request, so
no restart:

```
curl -s http://127.0.0.1:8757/odalar          # the room must show "kroki": true
"$PY" SKILL_DIR/scripts/panel_screenshot.py http://127.0.0.1:8757/ /tmp/haaland-plan-shots/panel.png --room calisma_odasi --width 390 --height 844
```

Check that the printed `page title:` is your room: an unknown `--room` id
silently gives the first room.

**No server answers, or you do not want to touch it: the demo.** Do not
start a server for this. The demo has fake devices, reads no user file and
listens on `127.0.0.1` only. One command does the whole round:

```
"$PY" SKILL_DIR/scripts/demo_preview.py ev/calisma_odasi/calisma_odasi-kroki-cihazlar.json --out /tmp/haaland-plan-shots
```

It draws a temporary copy of the plan, starts the demo with it, writes
`panel-phone.png` (390 wide, dark theme) and `panel-wide.png` (1280 wide,
light theme), prints both paths, stops the demo and deletes the copy. It
leaves nothing running and does not touch `ev/<oda>/`. Options: `--out DIR`
(default: a new temporary folder), `--port N` (the demo's port; default
`EV_DEMO_PORT`, else 8780). Exit codes: 2 the description was rejected, 3 no
Chrome or Chromium, 4 the demo or the browser failed, 5 the port is in use
(pass another `--port`). For 3 and 4 see
[references/troubleshooting.md](references/troubleshooting.md#no-screenshot).

What the demo pictures show, and what is fake in them:

- The room is a tab of its own, the last one, under the name from the
  description's `"ad"`. The other tabs ("Salon", "Mutfak", "Yatak odası",
  "Çalışma odası") and the routines are the demo's fake home, also when one
  of them has the same name as your room.
- Every marker is dashed and has a grey tile "henüz bağlı değil" (not
  connected yet): the fake devices are not bound to your markers. Binding is
  checked in stage 7, not here.
- The demo's own room ids are `salon`, `mutfak`, `yatak` and `calisma`. A
  plan with one of these ids is shown inside that fake room, above its fake
  devices, and in `salon` a marker named like a fake device's marker (`tv`,
  `klima`, `soundbar`) shows that device. The script prints a `note:` line
  when this happens.

The picture to send the human is still the preview PNG of stage 5; if you
show a demo picture, say what is fake in it.

Neither script clicks. `panel_screenshot.py` takes `--width 1280` for the
wide layout (plan in a card on the right) and `--scheme light` or
`--scheme dark` for the theme. Widths are CSS pixels; the PNG has twice as
many. Its exit code 3 means no Chrome or Chromium: use your own browser
tool, or ask the human to open the address and send a screenshot.

Look at the screenshot:

- [ ] The room is recognisable without any text.
- [ ] Walls are the strongest lines; the floor is filled.
- [ ] Buttons do not hide each other. Buttons that would overlap are pushed
      apart by the panel and tied to their real place with a dotted line;
      that is normal for devices closer than about half a metre.
- [ ] Nothing is drawn far outside the room (the plan would look tiny).

Fails: change the description and go back to stage 5. Causes by symptom:
[references/troubleshooting.md](references/troubleshooting.md#symptoms-in-the-panel).

## Stage 7: bind the markers

Layout A: push the two files first
([references/install-layouts.md](references/install-layouts.md#push-a-plan)).

A marker is tied to a registered device by the field `"kroki"` in that
device's record in `ev/cihazlar.json`. The field is required even when
marker id and device id are equal. You add only this field; the record was
written by `adding-devices`:

```json
"masa_lambasi": {"ad": "Masa lambası", "oda": "calisma_odasi", "tur": "isik", "surucu": "wiz", "adres": "192.168.1.50", "kroki": "masa_lambasi"}
```

A device that is not registered yet stays a dashed marker; that is a valid
end state. Do not invent a record for it.

1. Draw again (stage 5 command). When `ev/cihazlar.json` exists the tool
   ends with a report: `marker -> device id` for bound markers,
   `bağlı değil` for unbound ones, and the devices of this room that have
   no `"kroki"` field.
2. Add `"kroki": "<marker id>"` to each device the report names. Change
   nothing else in the record. Draw again: the report must now show a
   device id for each of them. How to edit the registry safely is in the
   `adding-devices` skill.
3. **Ask, then restart the server.** The registry is read only at start. A
   restart makes the server contact the devices again; `adding-devices`
   explains what that means and has the restart command for each layout.
4. Verify:

```
curl -s http://127.0.0.1:8757/kroki/calisma_odasi | "$PY" -c "import json,sys; [print(c['id'], '->', c['kimlik']) for c in json.load(sys.stdin)['cihazlar']]"
```

Every marker the human owns as a device must print a device id, not `None`.
Take a last screenshot (stage 6, first route): bound buttons are solid and
show the device's real state; a bound button takes its name and icon from
the registry, not from the description.

Still `None` after the restart: the device's `oda` is another room, the
`"kroki"` value has a typo, or two devices claim the same marker (the first
wins). A registered device whose marker is not bound appears twice in the
room's list: its own tile and the grey marker tile. No answer at all: the
server did not come back; a registry it cannot load stops it at start, and
its log says why (`adding-devices`). More cases:
[references/troubleshooting.md](references/troubleshooting.md).

The home's devices are not registered yet and the human wants to see bound
buttons and the room's real tiles first:
[references/trial-home.md](references/trial-home.md) makes a second,
harmless server with made-up records. It is optional.

## Stage 8: privacy check and hand-over

```
git rev-parse --is-inside-work-tree 2>/dev/null || echo "not a git clone"
git status --short ev/                 # must print nothing that belongs to the plan
git check-ignore -q ev/calisma_odasi/calisma_odasi-kroki-cihazlar.json && echo "ignored"
```

The first line prints `true` in a clone. `not a git clone` (a ZIP download
or a plain copy): nothing can be committed from here, and the other two
lines only print `fatal: not a git repository`; skip them. If a plan file is
listed by `git status`, stop: do not commit, and add the path to
`.git/info/exclude`.

Delete what this skill left outside `ev/<oda>/`:
`rm -r /tmp/haaland-plan-shots`, any other folder `demo_preview.py`
printed, and any room photos the human sent. Tell the human every
assumption you made (stage 3) that they have not confirmed yet.

Tell the human, in their language:

- [ ] Which rooms now have a plan and how to open it (the room's page in
      the panel; the iPhone and Mac app show the same panel).
- [ ] A tap on a lamp switches it; a long press, or a tap on any other
      device, opens its details.
- [ ] The description file is theirs and is the only thing to change when
      furniture or a device moves: edit, draw again, reload the page.
- [ ] The plan is not in git and not in any backup you made unless they ask.

## Changing or removing a plan later

- Moved furniture or a device: edit the description, run stage 5, reload.
  Layout A: push again.
- New device in the room: add it under `cihazlar` in the description, draw,
  add `"kroki"` to its registry record, restart (stage 7).
- Remove the plan: delete `<oda>-plan.svg` and `<oda>-cihazlar.json` (on
  layout A in `/opt/haaland/app/ev/<oda>/`). The room becomes a list again.

## Limits

- One room per plan, one closed outline. No inner walls, no curved walls
  (approximate with corners, at most 200), no stairs, no second floor.
- Doors and windows sit on the outline only. Nine furniture kinds; anything
  else is a plain box or circle.
- The panel shows no text and does not show zones (`bolgeler`) or marker
  numbers today; the server only passes them on.
- The demo cannot show a bound marker of your own room.
- Tool messages are Turkish only.
- Tested: the drawing tool, the preview, both scripts, the binding steps and
  the trial home, on macOS with Chrome, fake devices and servers on
  `127.0.0.1`. The Docker line in install-layouts.md ran once, on macOS.
  Not run: the Linux service commands (written from the install scripts),
  anything on Linux or with Chromium, and real devices, so the colours of
  real lamps in the light pools are unseen.
- You may write the SVG by another route; the contract is in
  [references/renderer-rules.md](references/renderer-rules.md). The tool is
  the tested route.

## Glossary

| Turkish | Meaning |
|---|---|
| `kroki`, `kroki_ciz` | floor plan, "draw floor plan" (the tool) |
| `oda`, `odalar` | room, rooms |
| `cihaz`, `cihazlar` | device, devices |
| `kayıt` (`ev/cihazlar.json`) | the device registry |
| `ad`, `tur`, `kimlik` | name, type, id |
| `surucu`, `adres`, `sira`, `gizli` | driver, address, order (of rooms), secret (`ev/gizli.json`) |
| `en`, `boy`, `koseler`, `duvar` | width (x), depth (y), corners, wall |
| `kapilar`, `pencereler`, `esyalar`, `bolgeler` | doors, windows, furniture, zones |
| `bas`, `son`, `mentese`, `acilis`, `ic`, `dis` | start, end, hinge, opening direction, inward, outward |
| `sirt`, `ust`, `alt`, `sol`, `sag` | back side, top, bottom, left, right |
| `ozel` | private: hidden from guests |
| `--yeni`, `--olcu`, `--onizleme`, `--cikti`, `--oda`, `--kayit` | new, size, preview, output folder, room id, registry file |
| `uyarı`, `hata`, `çizilemedi`, `dosya yazılmadı` | warning, error, could not be drawn, no file written |
| `bağlı değil`, `henüz bağlı değil` | not bound, not connected yet |
| `Cevap vermiyor`, `Bağlantı yok` | not answering, no connection (a bound device that is unreachable) |
| `kayıtta var`, `kayıt yok`, `odasında cihaz yok` | is in the registry, no registry, no device in that room |
| `ustten` | from above (the preview picture) |
