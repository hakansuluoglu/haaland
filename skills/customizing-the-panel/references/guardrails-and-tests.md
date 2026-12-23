# Design guardrails, technical limits, tests, and the app

## Contents

- [Design guardrails](#design-guardrails)
- [Technical limits of the file](#technical-limits-of-the-file)
- [The panel tests](#the-panel-tests)
- [When a test fails after your edit](#when-a-test-fails-after-your-edit)
- [The app](#the-app)
- [Keeping a customisation across updates](#keeping-a-customisation-across-updates)

## Design guardrails

The panel is used in a dark room, with a thumb, by people who did not set it
up. These rules come from that.

1. **Dark and calm.** Warm graphite neutrals and one paper-white accent.
   Colour on the page comes from the lamps themselves and from two signals:
   green for on, red-orange for unreachable. Do not add decorative colour,
   gradients, shadows or animation. A household may ask for other neutrals,
   a coloured accent or lamps drawn in one colour ([jobs.md, job
   1](jobs.md#job-1-theme-colours)); the signals stay distinct whatever the
   theme.
2. **Phone first.** Design and judge at 390x844. The wide layout is the
   same parts rearranged, not a second design.
3. **Large touch targets.** 44 px at least. Nothing is operated by hover.
   Stock tiles are 96 px high; that is a default, not a limit. A household
   may ask for tighter tiles ([jobs.md, job
   2](jobs.md#job-2-density-and-type-size) says how far that goes); the
   44 px targets inside them stay.
4. **A card has one primary control.** A tile shows one state and offers
   one action (its icon is the switch, or the tile is the slider).
   Everything else goes in the sheet behind it.
5. **No generic form layouts.** No label-and-input rows, no dropdowns, no
   "Save" button at the bottom of a list of fields. Use the existing
   controls: switch, segmented control, pills, slider, large action button.
   A setting applies when it is touched and can be undone from the toast.
6. **No raw colour pickers, no raw numbers.** A person picks from a few
   named or shown choices (tone swatches, pills with suggestions). Free
   input sits behind "Başka…" (other) or "Özel" (custom), never first.
7. **Plain words.** No device ids, addresses, exception texts or HTTP codes
   on the main screen. Technical detail goes behind "Teknik ayrıntı".
8. **State is never guessed silently.** A cached value is drawn as
   estimated (`tahmini`), an unreachable device as unreachable. A custom
   tile must show both.
9. **Reuse before inventing.** A new view built from existing classes and
   tokens looks like the rest. New CSS is the exception; a new colour is
   close to never.
10. **Show, then ask.** Give the human finished screenshots to choose from.
    Do not ask them to describe a design in the abstract or to pick values.

What to look for in a screenshot is listed in SKILL.md stage 5.

## Technical limits of the file

Each is enforced by a test or by the Content-Security-Policy the server
sends with the page (`SAYFA_CSP` in `ev/sunucu.py`).

| Limit | Reason |
|---|---|
| No external resource: no `http://` or `https://` anywhere in the file (comments included), no `<script src>`, no stylesheet link, no `@import`, no `url(` | the panel must open when the home has no internet; the CSP also blocks it |
| No web fonts, no image files, no icon library | same. Icons are path strings in `IK` |
| No `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(` | device and server text is inserted with `textContent` only |
| No inline event attribute (`onclick="..."` in markup) | CSP. Assign handlers in script |
| No `color-mix(`, `mix-blend-mode`, `animation-timeline`, `clip-path`, `@container`, `:has(`, `inset:`, SVG `<filter` | must render the same on iOS Safari 16.0 |
| No `input type="range"` | sliders are the page's own, they send on release |
| No room name, device id or coordinate in the file. The lower-case words `salon`, `tv_sol`, `hue_iris`, `ayna_lambasi` and `viewbox="` are searched for literally | everything about a home comes from the server, so the file works for any home. This includes comments and example texts |
| Exactly three `fetch(` calls; requests go through `iste` with a path starting with `/` | one transport, relative paths, so the page works behind any address |
| `env(` appears exactly four times (the safe-area tokens) | embedded mode zeroes them in one place |
| Middle-layout rules only under `:root.gomulu` | browser breakpoints stay unchanged |
| Functions at top level, `function name(...) {`, closing `}` in column 0 | tests extract function bodies by that shape |

A consequence for custom views: per-household knowledge (a room id, a
device id, "the hallway lamp") cannot be hard-coded. Select by `tur`, by
action, or by state, as the built-in tiles do.

## The panel tests

They read `ev/panel.html` as text; no browser is involved. A few run small
helpers in Node and skip themselves when `node` is not installed.

| File | Pins |
|---|---|
| `ev/tests/test_panel.py` | the limits above; endpoints the page must use; that special views are chosen by capability; wording rules; the demo behind them |
| `ev/tests/test_panel_metinler.py` | particular Turkish texts and that raw errors stay off the main view; haptic kinds: the set is exactly `hafif`, `tut`, `ates`, `basari`, `hata`, each handled by a `case` in `ios/Haaland/Haaland/PanelGorunumu.swift`; the call counts of `dokunus("tut")` and `dokunus("ates")` |
| `ev/tests/test_panel_gomulu.py` | embedded mode: the flag script, always dark (pins the two `--zemin` literals), safe areas, `--gomulu-alt`, the middle layout, `panelVurgula` |
| `ev/tests/test_panel_bildirim.py` | toast behaviour (swipe away, undo button, durations) |
| `ev/tests/test_panel_oda_kaydir.py`, `test_panel_yaprak_cek.py` | the swipe-between-rooms and pull-down-to-close gestures |
| `ev/tests/test_cihaz_simgesi.py`, `test_sunucu_simge.py` | every icon name the server can send exists in `IK`; icon precedence |
| `ev/tests/test_panel_bilgi.py`, `test_panel_demo_klima.py` | server side: the default hint table, the demo's air conditioner |

Seen while writing this skill, against the unmodified tree: the quick set
(stage 6 of SKILL.md) passes with 156 tests in about half a minute; the
whole `ev/tests` has about five thousand tests and takes two to three
minutes. The numbers grow with the project; what matters is that the last
line names no failure.

Several test files outside the quick set start the demo
(`ev/panel_demo.py`) as their fake home. A preview fake left in that file
changes what they see. Take it out before the tests (SKILL.md stage 6).

What the tests do not see: anything visual. Layout, colour, clipping,
overlap and a broken tap target pass every test. That is what the
screenshots are for.

## When a test fails after your edit

Read the test's docstring first; each says what it protects. Then decide
which of these cases it is:

| Case | Example | Honest fix |
|---|---|---|
| The edit broke a rule the test protects | added a web font; used `innerHTML`; hard-coded a room name | change the edit, not the test |
| The test pins a literal that the human asked to change | page colour `--zemin`; a Turkish text that was translated | update the literal in the test to the new value, in the same change, and keep the assertion |
| The test pins what a function returns, and the wording changed | `kelvinAdi` after a translation | put the values the function now returns for the same inputs; keep the inputs and the number of cases ([translating.md](translating.md#tests-that-pin-turkish-text)) |
| The test counts something the edit legitimately added | a new `dokunus("tut")` call raises the pinned count | make sure the addition is intended, then raise the count in the test and say so in the summary to the human |

Never delete, skip or weaken a test to get to green, and never report
"tests pass" for a run that was made before the last edit. If a failing
test seems unrelated to the edit, run it against the untouched file
(`git stash` is not needed: `git show HEAD:ev/panel.html` gives the
original to compare; without a repository, the copy made in stage 1) and
report what you found.

Name every test literal you changed in the summary to the human, with the
old and the new value.

## The app

The iPhone and Mac app (`ios/`) is a thin client. Its home screen is this
panel in a web view, loaded from the server as `/?gomulu=1`. A panel change
reaches the app the next time it loads the page; no app build is needed.

Native screens, which panel edits do not touch: talk (push to talk),
history, settings, and the coffee sheet on the iPhone. The coffee sheet is
wired to the device id `kahve` and its routes.

A panel change also needs an app change when it touches the contract:

| Panel change | App side |
|---|---|
| Page colour `--zemin` | `Grafit.zemin` in `ios/Haaland/Haaland/Grafit.swift`, or a seam shows around the page |
| A new haptic kind in `dokunus(...)` | a `case` in the `dokunus` handler in `ios/Haaland/Haaland/PanelGorunumu.swift` (a test enforces it) |
| Renaming or removing `#odalar` or `#kapali` | the app's ready check reads them: do not do it |
| Removing `window.panelVurgula` or changing its argument | the app calls it after a voice command |
| Ignoring `--gomulu-alt` in a new bottom-anchored element | the app's floating controls would cover it. Add the token to the element's bottom offset |
| A view that only makes sense natively (microphone, notifications, background work) | not a panel job. The page cannot do it; say so |

Everything else (tiles, sheets, colours other than the page colour, texts)
needs no app change. Check embedded rendering with
`--embedded --sizes 390x844,880x700`: it uses the same URL the app loads.
This shows the page as the app receives it, not the app itself: the app's
own bars, the real safe areas and haptics can only be checked on a device.
Building and installing the app is described in `ios/README.md`.

## Keeping a customisation across updates

A panel edit is a change to a tracked file. Two things follow.

On a Linux service install, the running copy is under `/opt/haaland/app`.
An edit in the checkout reaches it with `sudo kurulum/guncelle.sh`, which
installs what the checkout holds. On a checkout started by hand, and in
Docker (the compose file mounts `./ev` into the container), the server
reads `ev/panel.html` from disk on every request, so the edit is live at
the next page load.

`sudo kurulum/guncelle.sh --cek` (update with pull) refuses to run while
tracked files have uncommitted changes. Keep the customisation as commits on
a local branch:

```
git switch -c my-panel
git add ev/panel.html
git commit -m "Panel: cooler dark theme"
```

Add test files to the same commit when you updated a pinned literal. Stage
files by name. Never `git add -A` here: it is how user data files end up
in history if an ignore rule is ever missing.

To take a new Haaland version later:

```
git fetch origin
git rebase origin/main
```

Resolve conflicts in `ev/panel.html` by keeping upstream's code and
re-applying the customisation on top; then run the tests and the
screenshot loop again, and install with `sudo kurulum/guncelle.sh` (without
`--cek`). The smaller and more token-level the customisation, the fewer
conflicts: a theme is a few lines in one block, a translation is hundreds
of lines across the file.

Without a repository (a ZIP download or a plain copy; SKILL.md stage 1)
there is no commit and no rebase. Keep the change as a patch file outside
the tree, made from the copy of the original (`WORK` is the work
directory of SKILL.md stage 1):

```
diff -u WORK/orig/panel.html ev/panel.html > ~/haaland-panel.patch
```

`diff` exits with 1 when the files differ; that is not an error. After
the tree is replaced by a newer one, apply it again and repeat the tests
and the screenshot loop:

```
patch ev/panel.html < ~/haaland-panel.patch
```

`patch` reports rejected hunks when upstream changed the same lines; those
are re-made by hand. Tell the human that a clone is the better home for a
customised panel (the `setting-up-haaland` skill, stage 1).

Not run while writing this skill: `guncelle.sh` itself (it needs root and
systemd; its refusal was read in the script) and the Docker path.
