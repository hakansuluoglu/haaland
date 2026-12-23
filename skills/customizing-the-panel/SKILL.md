---
name: customizing-the-panel
description: Adapts the Haaland web panel (ev/panel.html, the single-file home screen that the server serves and the iPhone and Mac app embeds) to a household's wishes without breaking it. Covers theme colours and density, renaming and reordering rooms, devices and sections, a tile or detail control for a new device type or state field, translating the interface, and a small custom view, with a map of the file, a preview on fake devices, exact-size screenshots and the panel tests. Use when someone says "change the panel colours", "make the tiles bigger", "rename the rooms", "reorder the tiles", "translate the panel to English", "add a tile for my device", "show this on the home screen", "the panel looks wrong on my phone" or "does this need an app update", and before any edit to ev/panel.html. Not for installing the server, adding devices, writing drivers, drawing floor plans or voice, which have sibling skills.
license: MIT
compatibility: Needs a shell, git, Python 3.13 or newer and a Haaland checkout. Screenshots need Chrome, Chromium, Edge or Brave on the same machine; without one the human has to look and send screenshots.
metadata:
  repository: https://github.com/hakansuluoglu/haaland
---

# Customizing the Haaland panel

The panel is `ev/panel.html`: one self-contained file with all markup, CSS
and script, served by the home server (`python -m ev.sunucu`) and embedded
by the iPhone and Mac app. It draws everything from what the server tells
it, so many wishes need no panel edit at all. This skill finds the cheapest
place for a change, makes it, and proves by screenshots and tests that the
page still works.

The code, its comments and its texts are Turkish. The glossary at the end
translates what you will meet. Answer the human in their own language.

`SKILL_DIR` below is the directory of this file: `skills/customizing-the-panel`
in a checkout, another place when the skill came as a plugin or a copied
directory. Every command runs from the root of the Haaland checkout, which
stage 1 finds. A copy of the repository that sits around a plugin's
`SKILL_DIR` is not the checkout: never edit it. The two scripts need only
the standard library of Python 3.8 or newer and take the file or the
address they work on as an argument. `WORK` is a directory of your own
outside the checkout for pictures, worklists and copies; stage 1 makes it.

References, read when the stage says so:

| File | Holds |
|---|---|
| [references/panel-map.md](references/panel-map.md) | where everything is in the file, by function name and section comment |
| [references/jobs.md](references/jobs.md) | step-by-step for colours, density, rename and reorder, a new device type or state field, a custom view |
| [references/translating.md](references/translating.md) | translating the texts in whole or in part; what must stay Turkish |
| [references/guardrails-and-tests.md](references/guardrails-and-tests.md) | design rules, technical limits, what the tests pin, the app, keeping a change across updates |

## Rules that hold in every stage

- **Preview on fake devices.** Develop and judge every change on the demo
  (`python -m ev.panel_demo`), which binds to `127.0.0.1` and touches no
  real device. Never try out a change by switching the household's devices.
  On the real home, reading is allowed; ask before anything that makes a
  device act, and before opening a camera view (it goes through the vendor
  cloud).
- **Not done until looked at.** After the last edit: screenshots at 390x844
  and 1280x860, opened and inspected, and the panel tests run. A test run
  or a screenshot from before the last edit does not count, and neither
  does a picture that was taken and not opened.
- **Cheapest layer first.** Data file, then server hint, then a table in
  the panel, then new panel code. Stage 3 has the ladder.
- **User data never enters git or the chat.** `ev/cihazlar.json` (devices),
  `ev/odalar.json` (rooms), `ev/rutinler.json` (routines) and
  `ev/gizli.json` (secrets) are git-ignored. Never `git add -f` them, never
  `git add -A`. Do not paste their contents, addresses or tokens into a
  message.
- **Nothing private goes into `ev/panel.html`.** No room name, device id,
  address or token: the file must work for any home, and a test searches
  for some of these. Secrets live only in `ev/gizli.json` or the
  environment file.
- **No external resource in the page.** No CDN, web font, remote image or
  script. The home must work offline and the page is served with a policy
  that blocks them.
- **The server decides who sees what.** Never hide something from guests
  in page script as a security measure.
- **Never expose a server to the internet,** and do not start a preview
  bound to anything but `127.0.0.1`.
- **Code stays Turkish.** Do not rename functions, classes, ids, keys or
  action names, even when translating.
- **Never weaken a test to get to green.**

## Stage 1: find the checkout and a Python

Ask: "Where is Haaland on this machine, and how does the server run: as a
Linux service, in Docker, or started by hand?" Do not assume a path. A
checkout holds the `haaland` launcher and `ev/sunucu.py`; from its root

```
test -f haaland && test -f ev/sunucu.py && test -f ev/panel.html && echo "checkout ok"
```

prints `checkout ok`. If there is none:

```
git clone https://github.com/hakansuluoglu/haaland.git ~/haaland
cd ~/haaland
```

Edits are made in the checkout, never under `/opt/haaland/app` (the
installed copy of a Linux service). Make the work directory, anywhere
outside the checkout that you may write to, and use its path wherever a
command says `WORK`:

```
mkdir -p ~/haaland-panel-work
```

Python must be 3.13 or newer. The virtual environment is `yazilim/.venv`.
Create it if missing, and add the test packages:

```
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt -r requirements-test.txt
```

With `uv` instead (a uv environment has no `pip`):

```
uv venv --python 3.13 yazilim/.venv
uv pip install --python yazilim/.venv/bin/python -r requirements.txt -r requirements-test.txt
```

Look at the state of the tree before touching it:

```
git rev-parse --is-inside-work-tree && git status --short && git rev-parse --abbrev-ref HEAD
```

It prints `true`, the files that are already modified, and the branch. If
`ev/panel.html` is among them, ask what those changes are before adding
yours.

`fatal: not a git repository` means the tree is a ZIP download or a plain
copy. A customisation made there cannot be kept as a commit, and Haaland
cannot be updated in place. Say so and offer to replace the tree with a
clone first (the `setting-up-haaland` skill, stage 1). If the human wants
to go on as it is, copy each file out of the tree before its first edit
(test files too, if you come to change one):

```
mkdir -p WORK/orig && cp ev/panel.html ev/panel_demo.py WORK/orig/
```

Where a later step says `git diff FILE` or `git show HEAD:FILE`, compare
with that copy instead (`diff -u WORK/orig/panel.html ev/panel.html`).

Verify: `yazilim/.venv/bin/python -m pytest --version` prints a version,
and you know which files were already modified before you started, or you
hold a copy of the originals.

## Stage 2: ask what they want

Ask before reading code. One question at a time is fine.

1. "What bothers you, or what do you wish the panel did? Tell me in your
   own words, or send a screenshot and point."
2. "On which screen do you use it most: phone, tablet on the wall,
   computer, the app?" This decides which size matters most.
3. "Dark, light, or whatever the phone is set to?"
4. For a change of names or language: "Does anyone in the home use voice
   commands?" Names are what voice matches.
5. For a colour wish: "Which things on the screen should change colour?
   Point at them in a screenshot." Most colour on the screen is not the
   theme. Lit light tiles, the dots and the floor-plan glow show the tone
   each lamp is set to; warm white is drawn orange. The panel's own accent
   is paper white and marks little more than the selected room tab. Read
   [What colours what](references/jobs.md#what-colours-what) before you say
   what will change. "Blue instead of orange" usually means the lamps, and
   an accent change alone leaves the screen orange.
6. For another language: say the five points of
   [translating.md](references/translating.md#say-this-to-the-human-first)
   first (it is a fork to maintain; names of rooms, devices and routines
   are their own data and stay as they are; control labels, errors and
   voice stay Turkish). Then: "Which language? The whole panel, or the room
   screen first and the device sheets later?"
7. "Is it fine if I show you two or three variants as pictures and you
   pick?" Do this instead of asking for colour values or pixel sizes.

Say back what you understood as one sentence per change. If a wish works
against the design rules (a toolbar full of buttons, a settings form, a
colour picker, a touch target under 44 px), say so now and offer the
nearest thing that fits; the rules are in
[references/guardrails-and-tests.md](references/guardrails-and-tests.md#design-guardrails).
"More compact" is not against them; how far tiles can shrink is in
[job 2](references/jobs.md#job-2-density-and-type-size).

**When no human can answer** (the task came in writing, or another agent
handed it over): do not stop, and do not invent an approval. Take the
wishes as written; where they are silent assume phone first and the dark
theme, and take the light-theme pictures too. Work through stage 7 on the
demo and leave stage 8 undone: nothing goes onto the real panel, no data
file of the home is touched. Report every assumption, every wish that met
a rule and what you did instead, and that the result waits for a yes.

Verify: the human confirmed the list, or your report names each assumption.

## Stage 3: choose the layer

| The wish | Layer | Go to |
|---|---|---|
| Room name, room order, room icon | `ev/odalar.json`; no restart, no panel edit | [jobs.md, job 3](references/jobs.md#job-3-rename-and-reorder) |
| Device name, device icon, tile order, moving a device | the record in `ev/cihazlar.json`; server restart | job 3 |
| Routine title or steps | the panel's own routine editor | job 3 |
| Label, unit, order or type of a control in a detail sheet | the driver's `EYLEM_BILGI` hint on the server | the `writing-device-drivers` skill |
| Colours of the page, text, accent, signals | tokens at the top of `<style>` | [job 1](references/jobs.md#job-1-theme-colours) |
| The colour lit lamps are drawn in | not a token: the function `isikRengi` | [job 1, lamp colours](references/jobs.md#lamp-colours) |
| Spacing, text size, tile size, "more compact" | tokens and a few CSS rules | [job 2](references/jobs.md#job-2-density-and-type-size) |
| Section titles, section order | the table `BOLUMLER` | job 3 |
| Label or format of a read-only value in a sheet; icon for a type | the tables `OLCUM`, `TUR_IKONU`, `IK` | [job 4](references/jobs.md#job-4-a-new-device-type-or-a-new-state-field) |
| One more value or line of text on a device's tile ("show the water level") | one branch in the generic tile `cihazKutusu` | job 4, rung 4 |
| A tile or sheet of its own for a device type | new functions hooked into `bolumlerCiz` or `cihazAc` | job 4, rungs 5 and 6 |
| A device kind the demo does not have, to preview a tile | a temporary fake in `ev/panel_demo.py` | [jobs.md](references/jobs.md#previewing-a-device-the-demo-does-not-have) |
| A summary or shortcut that is not one device | a tile plus a sheet | [job 5](references/jobs.md#job-5-a-small-custom-view) |
| Another language, in whole or one area at a time | string literals across the file, written in by a helper; some sentences are code edits | [translating.md](references/translating.md) |
| A device does not appear, or shows as disconnected | not a panel job | the `adding-devices` skill |
| The floor plan is wrong or missing | not a panel job | the `drawing-floor-plans` skill |
| Who may open the panel, lock mode | not a panel job | the `setting-up-haaland` skill |

A device of a type the panel has never seen already gets a working tile
and detail sheet, built from its actions and state. A smart plug (type
`priz`) also gets its own icon and its power in watts. Look at that
generic result before writing any tile code (stage 4 shows how).

If the change is data only, edit the data file as the `adding-devices`
skill describes for the install layout, then take the pictures of stage 4
against the real server instead of the demo: on the server machine the
address is `http://127.0.0.1:8757/` unless `EV_PORT` was changed. The
helper refuses any other host without `--allow-remote`. Against a real home
use only `--room`; do not use `--js`, and ask before `--open` on a camera.
Then go to stage 8. Otherwise read
[references/panel-map.md](references/panel-map.md) now.

Verify: you can name the file, and the table, token or function, that the
change goes into.

## Stage 4: start the preview and take the "before" pictures

Start the demo on a free port (default 8780), in the background:

```
EV_DEMO_PORT=8780 yazilim/.venv/bin/python -m ev.panel_demo
```

In a terminal it prints `Panel onizleme (SAHTE cihazlar):
http://127.0.0.1:8780/`; with its output in a file the line can stay unseen.
`curl -s http://127.0.0.1:8780/surum` answers `{"panel": "..."}` once it
is up.

The demo is a fake home: four rooms, 17 devices of every built-in kind, a
floor plan in the room `salon`, two unreachable lamps, a private camera,
and one device of an unknown type (`demlik`, a tea maker) that shows the
generic tile and every generic control. It reads no user file. It serves
`ev/panel.html` from disk on every request: an edit shows on the next page
load, with no restart. Python files are not reloaded. Its names are
Turkish and stay Turkish; they stand for the household's own names.

| Room id | Device ids |
|---|---|
| `salon` (living room) | `tv`, `sol_lambader`, `sag_lambader`, `renkli_lamba`, `ayna_lambasi` (lamps), `sari_lamba` (unreachable lamp), `soundbar`, `klima`, `temizleyici` (purifier), `kamera_salon` (private) |
| `mutfak` (kitchen) | `demlik`, `kahve`, `supurge` |
| `yatak` (bedroom) | `gece_lambasi`, `temizleyici_yatak` |
| `calisma` (study) | `masa_lambasi`, `tavan_isigi` (every action fails) |

Take the baseline before editing:

```
python3 SKILL_DIR/scripts/panel_shots.py --url http://127.0.0.1:8780/ --out WORK/shots --name before
```

It writes `before-390x844.png` and `before-1280x860.png` and prints one
line per picture, for example
`... innerWidth=390 tiles=12 rooms=4 sheet=no closed=no title='Salon'`.
Exit code 0: nothing wrong found. 1: a `PROBLEM:` line follows (a script
error, sideways overflow, the page never drew). 2: it could not run; the
message says why. Do not replace it with a plain headless
`--screenshot --window-size=390,844`: desktop browsers have a minimum
window width, and the result is a wider layout cropped to 390 px.

Useful variants (all take `--name` to keep sets apart):

| Want to see | Add |
|---|---|
| another room | `--room mutfak` (a room id; a wrong one lists the valid ids) |
| a device's detail sheet | `--room mutfak --open demlik` (a device id; a wrong one lists the valid ids) |
| the light theme | `--scheme light` |
| the page as the app loads it | `--embedded --sizes 390x844,880x700` |
| the whole page height | `--full` |
| the routine list; the editor of the first routine | `--js "rutinlerYapragi()"`; `--js "rutinDuzenle(Object.keys(rutinBilgisi)[0])"` |
| all rooms; all connections; the allow list | `--js "odalarYapragi()"`; `--js "baglantiYapragi()"`; `--js "erisimYapragi()"` |
| a view opened by your own function | `--js "acikYapragi()"` |

Demo states can be switched while it runs, for example a guest:

```
curl -s -X POST -H 'Content-Type: application/json' -d '{"duzey":"misafir"}' http://127.0.0.1:8780/demo
```

| Key | Values |
|---|---|
| `"duzey"` | `yonetici` (admin), `izinli` (allowed), `misafir` (guest) |
| `"kilit"` | `true`: lock mode. A guest then gets the lock page, not the panel |
| `"ev_agi"` | `evde` (at home), `baska_ag` (server on another network: the banner) |
| `"tv"` | `acik` (on), `kapali` (off) |
| `"kahve"` | `uyku` (asleep), `isiniyor` (heating), `hazir` (ready), `hazirlaniyor` (brewing), `uyari` (warning) |
| `"supurge"` | `{"durum": 4, "hata": 12}`: an error state of the vacuum |

Set the first three back when done:
`{"duzey":"yonetici","kilit":false,"ev_agi":"evde"}`. Device states go back
when the demo is restarted. The docstring at the top of `ev/panel_demo.py`
lists every key, in Turkish.

No browser on the machine (exit code 2, "No Chrome, Chromium, Edge or
Brave found"): the demo listens on `127.0.0.1` only, so a phone cannot open
it. Ask the human to open the address on the same machine at phone and
desktop width and send screenshots. Say in your summary that you did not
see the pages yourself.

Verify: both "before" pictures exist, you opened them, and they show the
demo home with tiles. A blank page: read the `PROBLEM:` lines. A busy
port: pick another and use it everywhere below.

## Stage 5: edit, screenshot, look

Work in small steps. For each step:

1. Make one change, following the job in
   [references/jobs.md](references/jobs.md) or
   [references/translating.md](references/translating.md).
2. Take the pictures again with a new `--name`, plus the variant that shows
   the changed thing (the room, the open sheet, the light theme).
3. Open every PNG, the phone size first, and compare it with "before". A
   run without `PROBLEM:` lines says nothing about looks. Look for:
   - text that is clipped, wraps to three lines or touches an edge;
   - a tile whose height, icon size or text position differs from its
     neighbours. Compare like with like: a tile with a second line carries
     its name higher than a tile with one line. Judge a new second line
     against a built-in one (demo: "Televizyon" in room `salon`, "Kahve
     makinesi" in room `mutfak`);
   - a row that scrolls sideways when it did not before; fewer visible
     room tabs;
   - low contrast: the second line of a tile, text on a lit tile;
   - the lit state (a lit lamp, the "all lights" tile, the floor plan) and
     the unhappy states (unreachable: red; waiting: dimmed);
   - the open sheet: header, first control, bottom edge;
   - at 1280x860: routines left, tiles in the middle, the floor plan right
     when the room has one; nothing stretched, nothing overlapping;
   - the light theme (`--scheme light`), if the household uses it.
4. Fix what you see and repeat from 2.

On failure:

| Sign | Likely cause | Do |
|---|---|---|
| `PROBLEM: ... is not defined` or another script error | a typo, or a helper name that does not exist | check the name in panel-map.md; the page stops at the first error in a draw |
| `PROBLEM: the panel never drew its rooms` with `SyntaxError` | a syntax error anywhere in the script stops all of it | `git diff ev/panel.html` (or `diff -u` against your copy), look at the last edit |
| `PROBLEM: this page is not the panel` | the server is not running, or the demo was left in lock mode as a guest | start it; reset the demo state (stage 4) |
| `PROBLEM: console.error: ...`; a tile says "Bu kutucuk çizilemedi" (this tile could not be drawn), or stays empty and never changes | your tile function threw and the page drew a plain tile instead; or its `izle` watcher threw and the page goes on without that part | the line names the error, the function and the line number. Other tiles are not affected, so look at the right one |
| `PROBLEM: page overflows sideways` | an element wider than the screen; at phone size the picture then looks zoomed out | find it at 390 px; usually a row without wrapping or a fixed width |
| The change does not show | the page was not reloaded, or the edit is in the light-theme block while you look at dark | every run of the helper loads the page fresh; check which block you edited |

Verify: for each change, a picture at 390x844 and one at 1280x860 taken
after the last edit, both inspected, no `PROBLEM:` line.

## Stage 6: run the tests

The quick set reads the page as text and takes about half a minute:

```
yazilim/.venv/bin/python -m pytest ev/tests/test_panel*.py ev/tests/test_cihaz_simgesi.py ev/tests/test_sunucu_simge.py -q
```

If you added a fake device to `ev/panel_demo.py`, take it out before the
tests. Delete it from the file now; the running demo keeps it until it is
restarted, so later pictures still show it. Then confirm the file is back:

```
git diff --quiet -- ev/panel_demo.py && echo clean
```

(Without a repository:
`diff -q WORK/orig/panel_demo.py ev/panel_demo.py && echo clean`.)
Run the quick set after that. If a Python file stays changed
(`ev/panel_bilgi.py`, a driver, `ev/sunucu.py`), run the whole server
suite as well (two to three minutes):

```
yazilim/.venv/bin/python -m pytest ev/tests -q
```

Both end with a line like `156 passed in 28.21s`. Any failure: read the
test's docstring, then use the table in
[references/guardrails-and-tests.md](references/guardrails-and-tests.md#when-a-test-fails-after-your-edit)
to decide whether the edit or a pinned literal has to change. A colour
change of the page background fails one pinning test and a translation up
to eleven; the references name them and say how to update them honestly.
The tests see nothing visual: they do not replace stage 5.

Verify: the last line of the run, made after your last edit, shows no
failures. Keep that line for the summary.

## Stage 7: the final pictures, access levels, the app

Take these after the last edit and open every one. If you skip one, say
which and why in the summary.

| Change | Pictures |
|---|---|
| any | room screen at 390x844 and 1280x860; guest at 390x844; embedded at 390x844 and 880x700 |
| colours | also `--scheme light` at both sizes, a lit and an unreachable tile, `--open sol_lambader`; for an accent `--open tv` |
| density, type size | also `--full --sizes 390x844`, `--room mutfak`, `--open sol_lambader` (sliders) |
| a tile, a field, a view | also its room, its open sheet, the same kind unreachable |
| translation | the table in [translating.md](references/translating.md#pictures-to-take) |

1. Guest view: switch the demo to `misafir`, check that your change neither
   breaks nor shows more than before, switch back.
2. Embedded view (`--embedded --sizes 390x844,880x700`): nothing new may
   sit under the bottom edge, where the app floats its controls.
3. Decide whether the app needs a change. It does only when the edit
   touched the page background colour, a haptic kind, the ids `odalar` or
   `kapali`, `window.panelVurgula`, or something anchored to the bottom
   edge. The table is in
   [references/guardrails-and-tests.md](references/guardrails-and-tests.md#the-app).
   Otherwise the app picks up the new page by itself.

Verify: the pictures of the table opened, the guest and both embedded
ones among them; a yes or no on "app change needed", with the reason.

## Stage 8: show the human, install, clean up

1. Show the before and after pictures side by side, phone size first. Say
   what changed, what you checked, and what you could not check. For a
   translation say again that the Turkish names in the pictures are the
   demo's, and which texts stay Turkish. Ask: "Shall I put this on your
   real panel?" With nobody to ask, stop after step 2 and report.
2. Stop the demo you started (stop that process only) and remove the
   picture folder if the human does not want it.
3. On approval, record the change as a commit on a local branch, staging
   files by name, and install it for the layout from stage 1. The commands,
   updates of a customised panel and the tree without a repository are in
   [references/guardrails-and-tests.md](references/guardrails-and-tests.md#keeping-a-customisation-across-updates).
   Installing and restarting is the `setting-up-haaland` skill's subject.
4. A panel that is already open picks up the new page the next time it
   comes to the foreground; nobody has to clear a cache. Ask the human to
   open the real panel on their phone and confirm.

Checklist before saying "done":

- [ ] The quick test set, run after the last edit, with no failures; the
      full suite too if Python changed.
- [ ] Every updated test literal is named in the summary.
- [ ] The pictures of stage 7, taken after the last edit, all opened.
- [ ] `git status --short` shows only the files you meant to change and no
      user data file.
- [ ] No preview fake is left in `ev/panel_demo.py`.
- [ ] The demo is stopped.
- [ ] The human saw the result and agreed, or the report says it waits
      for them.

## Limits to say out loud

- The screenshots come from a desktop Chromium engine at phone size. iPhone
  Safari and the app's web view can differ in fonts, safe areas and touch
  behaviour; haptics, the app's bars and the colour seam around the
  embedded page need the app on a device. The human's own phone is the
  last check.
- The demo's devices are fakes. A custom tile for a real device is proven
  only when the human has seen it with that device.
- Lamps are drawn in their own colour. A theme changes the page around
  them, not the orange of a home lit with warm white, unless the lamp
  colour itself is replaced (job 1).
- The panel has no translation layer and no theme setting. Every
  customisation is an edit to a tracked file that has to be carried across
  updates; a full translation is the costliest. A translated panel still
  shows Turkish control labels and errors from the server, and the
  household's own names.
- The page cannot do what a browser page cannot do: microphone capture in
  the background, notifications, anything while the screen is off.
- A view that needs data the server does not send is a server change, not
  a panel change.

## Glossary

| Turkish | Meaning |
|---|---|
| `ev`, `panel`, `sunucu` | home (the server package), panel, server |
| `cihaz`, `cihazlar.json` | device, devices file |
| `oda`, `odalar.json` | room, rooms file |
| `rutin` | routine |
| `kimlik`, `ad`, `tur`, `simge`, `sira` | id, name, type, icon, order |
| `kutu`, `kutucuk`, `yaprak` | tile, tile, sheet (the detail view that slides up) |
| `bolum`, `izgara`, `kart` | section, grid, card (the page's model of one device) |
| `eylem`, `deger`, `durum` | action, value, state |
| `ac`, `kapat`, `acik`, `kapali` | switch on, switch off, on, off or closed |
| `kopuk`, `bekliyor`, `tahmini` | disconnected, waiting, estimated |
| `isik`, `klima`, `supurge`, `kahve`, `kamera`, `demlik` | light, air conditioner, vacuum, coffee, camera, tea maker |
| `kroki`, `sahne` | floor plan, the floor-plan area of the room screen |
| `gomulu` | embedded (inside the app) |
| `yonetici`, `izinli`, `ev_halki`, `misafir` | admin, allowed, household, guest |
| `ozel` | private (hidden from guests) |
| `zemin`, `yuzey`, `murekkep`, `vurgu`, `cizgi` | ground, surface, ink, accent, line (colour tokens) |
| `iste`, `yukle`, `yokla`, `izle`, `ciz` | request, load, poll, watch, draw |
| `bildirim`, `dokunus` | toast, haptic tap |
| `etiket`, `tip`, `oneriler`, `birim` | label, control type, suggestions, unit |
| `olcum`, `alt`, `yuva` | measurement, the second line of a tile, the value slot of a tile |
| `renk`, `renk_sicakligi`, `ulasilamaz`, `uyari` | colour, colour temperature, unreachable, warning |
| `priz`, `guc_w` | plug, power in watts |
| `hata`, `tamam`, `onizleme`, `sahte` | error, ok, preview, fake |
