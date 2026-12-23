# Troubleshooting floor plans

## Contents

- [Symptoms in the panel](#symptoms-in-the-panel)
- [Messages of the drawing tool](#messages-of-the-drawing-tool)
- [Messages of --yeni](#messages-of---yeni)
- [Messages of the binding report](#messages-of-the-binding-report)
- [No screenshot](#no-screenshot)

## Symptoms in the panel

Start every diagnosis with these two requests on the server machine (port
8757 unless `EV_PORT` was changed; the demo uses 8780, a trial home 8790):

```
curl -s http://127.0.0.1:8757/odalar
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8757/kroki/<oda>
```

| Symptom | Cause | Fix |
|---|---|---|
| The room shows only a list. `/odalar` says `"kroki": false` for it. | The server finds no `ev/<oda>/<oda>-cihazlar.json`: the files are in another tree (Linux service: `/opt/haaland/app/ev/`), the folder name is not the room id, or the file names do not start with the folder name. | Put the two files in the server's tree under the right id (SKILL.md stage 2; Linux service: [install-layouts.md](install-layouts.md#push-a-plan)). |
| `/odalar` says `"kroki": true` but `/kroki/<oda>` answers 404. | One of the two files is missing, too big or broken. The server log has `kroki okunamadi: <file>`. | Draw again with the tool. Do not edit the generated files. |
| A new, empty room appeared, named like a folder (`yatak_odasi`). | The folder name is not the id of any room with devices. | Find the real id (SKILL.md stage 2), rename the folder and the prefix of the files in it, draw again. |
| A marker is dashed and the list has a grey tile "henüz bağlı değil". | The marker is not bound to a registered device. | Add `"kroki": "<marker id>"` to the device's record, restart the server (SKILL.md stage 7). For something that is not a smart device, remove it from `cihazlar` in the description. |
| The `"kroki"` field is there, still dashed. | The server was not restarted; the device's `oda` gives another room id; typo in the marker id; another device claims the same marker. | Run the tool: its report names each case. |
| A device is in the room's list twice, once as a grey tile "henüz bağlı değil". | The device is registered but its record has no `"kroki"` field: its marker and its record are two separate things for the panel. | Bind it (SKILL.md stage 7). |
| A bound button shows a crossed-out signal icon; the tile reads "Cevap vermiyor". | The plan is fine. The device does not answer the server. | `adding-devices` (a device that shows as disconnected). In a trial home it is expected. |
| The room's tab or title shows another name than the description's `"ad"`. | `ev/odalar.json` has an `ad` for this room, or the registry's `oda` text differs from the id; both come before the plan's name. | Change the name where it comes from (SKILL.md stage 2). |
| In the demo the plan sits in a room full of unrelated devices. | The room id is one of the demo's own (`salon`, `mutfak`, `yatak`, `calisma`). | Nothing; the real server shows your devices. |
| The plan is tiny in one corner. | A device or a piece of furniture has coordinates far outside the room; the panel crops to everything drawn. | Read the tool's `uyarı:` lines (`odanın dışında`, `taşıyor`). |
| A lamp's light pool covers the whole plan, or is a dot. | The description is not in centimetres. | Convert all numbers to centimetres. |
| A button sits beside its place, tied with a dotted line. | Two devices are closer than 40 px on screen. | Nothing; it is how the panel keeps buttons tappable. |
| A guest sees the camera's marker. | The marker is neither `"ozel": true` in the description nor bound to a registered device that is `ozel`. | Set `"ozel": true` on the marker and draw again. |
| Furniture is hard to tell apart on the dark theme. | Neighbouring pieces share a tone. | Give one of them `"ton": "acik"` or `"koyu"`, or a `"renk"`. |
| The plan changed on disk but the panel shows the old one. | The page was not reloaded, or on a Linux service install the files were not pushed. | Reload; push ([install-layouts.md](install-layouts.md#push-a-plan)). |

## Messages of the drawing tool

Errors go to standard error after the line `<file> çizilemedi, dosya
yazılmadı:` (could not be drawn, no file was written). Each line is
`key path: reason`. `esyalar[2].en` is the field `en` of the third entry of
`esyalar` (counting from 0).

| Message contains | Meaning | Fix |
|---|---|---|
| `geçerli JSON değil` | The file is not valid JSON. | Fix the syntax at the line and column given. |
| `oda kimliği dosya adından okunamadı` | The file is not named `<oda>-kroki-cihazlar.json`. | Rename it, or pass `--oda ID`. |
| `bu dosya çizicinin ÜRETTİĞİ çıktı` | You passed the generated `<oda>-cihazlar.json`. | Pass `<oda>-kroki-cihazlar.json`. |
| `bilinmeyen anahtar; geçerli: ...` | Unknown key; the valid keys follow. | Fix the typo. Free notes go under `"not"`. |
| `... bilinmiyor; geçerli: ...` | Unknown value for a choice; the valid values follow. | Use one of them. |
| `ölçüler santimetredir (4 m = 400)` | A room size is outside 50 to 5000. | Write centimetres. |
| `"koseler" ile "en"/"boy" birlikte yazılmaz` | Both a rectangle and corners were given. | Keep one. |
| `en az üç köşe gerekli` | Fewer than three corners. | List every corner. |
| `duvarlar birbirini kesiyor` | Walls cross: the corners are not in order along the wall. | Reorder the corners. |
| `köşeler bir alan çevirmiyor` | The corners lie on one line. | Check the numbers. |
| `iki ucu da aynı duvarın üstünde olmalı (en yakın duvar ...)` | A door or window is not on a wall; the nearest wall and the distance follow. | Move both points onto that wall. |
| `genişliği 10 cm'den az` | The two points of an opening are (almost) the same. | Give two different points. |
| `... ile üst üste biniyor` | Two openings overlap on one wall. | Move one. |
| `sayı olmalı (cm)` | A number is missing or is text. | Write a plain number, no unit. |
| `"yuvarlak" yalnız şu türlerde` | `sekil: yuvarlak` on a kind that cannot be round. | Use `kutu`, `masa` or `hali`. |
| `en az bir cihaz gerekli` | No device in the description. | Add at least one; the server shows no plan without devices. |
| `yalnız A-Z a-z 0-9 _ ve en çok 40 karakter` | A marker id has other characters or is too long. | Rename the id. |
| `... ile aynı` (on an `id`) | Two markers share an id. | Rename one. |
| `cihazlar listesinde olmayan kimlik` | A zone names a marker that does not exist. | Fix the id in the zone. |
| `en çok N ... olabilir` | A list is over its limit. | Remove entries. |
| `çizim: sunucu çizimi kabul etmiyor` | The drawing exceeds a server limit. | Remove furniture; report it if the description is small. |

Warnings start with `uyarı:` on standard output. The files were written.

| Warning contains | Meaning |
|---|---|
| `odanın dışında (x ..., y ...)` | A device is outside the outline by more than the wall thickness. |
| `odanın dışına taşıyor` | A furniture box crosses the outline. |
| `kapı kanadı açılırken esyalar[N] ile çakışıyor` | An inward door leaf sweeps over that furniture. |
| `aynı noktada; panel düğmeleri iterek ayırır` | Two devices are at one point; the panel pushes the buttons apart. |
| `panelin tanıdığı bir tür değil` | Unknown device type; the generic icon is used. |
| `klasörün adı "...", oda kimliği "..."` | The file's room id and its folder differ; the server will not find the plan there. |
| `okunamadı; bağlama raporu yok` | The registry given with `--kayit` could not be read. |

## Messages of --yeni

After the path of the new description, `--yeni` prints one line about the
registry (`ev/cihazlar.json`). The exit code is 0 in all three cases.

| Line contains | Meaning | Do |
|---|---|---|
| `kayıtta var` | The registry has devices in a room with this id; their number follows. | Go on. |
| `odasında cihaz yok` | The registry has no device in a room with this id. The ids it has follow `kayıttaki odalar:`. | Wrong name: remove the description it just wrote (SKILL.md stage 2 has the two commands; never `rm -r` the folder) and run again with a listed id. Devices not registered yet: go on. |
| `kayıt yok` | There is no readable `ev/cihazlar.json` next to the tool: a fresh checkout, or a Linux service install, where the registry is under `/opt/haaland/app/ev/`. The id was not checked. | Fresh checkout: go on. Service install: compare the id with `curl -s http://127.0.0.1:8757/odalar`. |

Errors of `--yeni` (exit code 2): `zaten var; üstüne yazılmadı` (a
description for this room exists; it was not overwritten), `--olcu ENxBOY
biçiminde santimetre olmalı` (the size must look like `420x310`, each side
50 to 5000), `oda adı harf ya da rakam içermeli` (the name needs a letter or
a digit).

## Messages of the binding report

Printed after a successful draw when a registry is found (`ev/cihazlar.json`
or `--kayit FILE`).

| Line | Meaning |
|---|---|
| `marker -> device_id` | Bound. |
| `marker -> bağlı değil (panelde kesik çizgili)` | Not bound; dashed in the panel. |
| `bu odada "kroki" alanı olmayan kayıtlar: a, b` | Devices of this room without a `"kroki"` field. Candidates for binding; a device that is not on the plan stays in the list only. |
| `x: "kroki": "y" — çizimde böyle bir işaret yok ya da başka kayıt aynı işareti almış` | Device `x` points at marker `y`, which does not exist, or another device took it first. |
| `UYARI: kayıtta "..." odasında cihaz yok` | No registered device is in a room with the plan's id; the ids that exist follow `kayıttaki odalar:`. The folder name is probably wrong (SKILL.md stage 2). |

The report compares files. The running server knows a registry change only
after a restart.

## No screenshot

- `--onizleme` prints `PNG çizilmedi`: no Chrome or Chromium was found, or
  it failed. A browser that is installed can fail once on a busy machine:
  run the command again first. Otherwise set `KROKI_TARAYICI` to the
  browser's path, or open `<oda>-ustten.svg` with any viewer. The plan
  itself was written.
- `panel_screenshot.py` exit code 3: same cause, same variable. Exit code 4:
  the browser failed, or nothing answers at the address (the message ends
  with `ERR_CONNECTION_REFUSED`); check the address with `curl`. No
  picture is written then. Exit code 2: the address is not on this machine
  (the script opens only loopback addresses unless `--allow-remote` is
  given) or an argument is wrong.
- The screenshot shows another room: pass `--room <oda>`.
- The PNG is twice as wide and high as `--width` and `--height`: those are
  CSS pixels, the picture is taken at device scale 2.
- The screenshot shows the panel still loading: raise `--wait` (seconds).
- `demo_preview.py` exit code 3: no browser, as above. Exit code 4: the
  demo did not start or did not serve the plan; its last output is printed
  above the message (a `ModuleNotFoundError` there: SKILL.md stage 1). Exit
  code 5: something already listens on the port; pass `--port` with a free
  one. Exit code 2: the drawing tool rejected the description; its messages
  are printed.

### The demo by hand, for your own browser tool

Use this when there is no Chrome or Chromium for the scripts but you have
another way to look at a page. Draw the room first (SKILL.md stage 5): the
demo reads the two generated files straight from `ev/<oda>/`. Every line is
literal, so it works in a shell tool that keeps no state between commands
(add the SKILL.md preamble to the line that uses `$PY`). Replace `<oda>`
with the room id.

```
mkdir -p -m 700 /tmp/haaland-plan-shots
"$PY" -m ev.panel_demo --salon ev/<oda> > /tmp/haaland-plan-shots/demo.log 2>&1 & echo $! > /tmp/haaland-plan-shots/demo.pid
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8780/kroki/<oda>      # 200 when the demo is up
```

`--salon` means "plan folder" here, whatever the room is: the demo shows the
plan under its own room id and name. Open `http://127.0.0.1:8780/`, choose
the room's tab and look; clicking is safe in the demo, never do it in a
real panel. `EV_DEMO_PORT=N` in front of the second line changes the port.
`000` from `curl`: the demo is not up; read `demo.log`. Then stop the demo:

```
kill "$(cat /tmp/haaland-plan-shots/demo.pid)"
```

The folder is deleted in SKILL.md stage 8.
