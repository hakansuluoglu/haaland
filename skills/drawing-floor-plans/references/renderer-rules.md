# What the server and the panel do with a plan

Read this when a plan looks different in the panel than in the preview
picture, or when the SVG is written by another route than
`python -m ev.arac.kroki_ciz`. The contract lives in `ev/kroki.py` (server)
and in the `kroki` part of `ev/panel.html` (panel); `ev/tests/test_kroki.py`
and `ev/tests/test_arac_kroki_ciz.py` pin it.

## Contents

- [The two files](#the-two-files)
- [What the server passes on](#what-the-server-passes-on)
- [What the panel does](#what-the-panel-does)
- [Guests and private devices](#guests-and-private-devices)
- [Binding](#binding)
- [Writing the SVG by another route](#writing-the-svg-by-another-route)

## The two files

For a room id `<oda>` the server looks for exactly these, in the `ev/`
folder next to its code:

```
ev/<oda>/<oda>-plan.svg
ev/<oda>/<oda>-cihazlar.json
```

- A folder counts as a plan folder when it holds `<oda>-cihazlar.json` and
  its name matches `a-z 0-9 _`, 1 to 30 characters.
- Both files are read again on every request. There is no cache and no
  restart.
- `GET /odalar` lists the rooms with `"kroki": true` or `false`.
  `GET /kroki/<oda>` returns the plan as JSON, or 404.
- A missing, oversized or broken file does not produce an error page: the
  room silently becomes a plain list. The server prints one line to its log,
  `kroki okunamadi: <file>` (plan could not be read).

## What the server passes on

From `<oda>-cihazlar.json` only these fields: `oda.ad`; per zone `id`, `ad`,
`cihazlar`; per device `id`, `ad`, `tur`, `no`, `x`, `y` (and `ozel`, which
is used and then dropped). Everything else in the file stays on disk.

From the SVG it builds a filtered tree:

- Allowed elements: `g rect circle ellipse line polyline polygon path text
  tspan`. Everything else is dropped with its children: `script`, `style`,
  `image`, `use`, `a`, `foreignObject`, `defs`, gradients, filters.
- Allowed attributes: geometry (`x y x1 y1 x2 y2 cx cy r rx ry width height
  points d transform`), `opacity`, `fill-opacity`, `stroke-opacity`,
  `stroke-width`, `stroke-dasharray`, `stroke-linecap`, `stroke-linejoin`,
  and the text attributes. `style`, `class`, `id`, event handlers and links
  are dropped.
- `fill` and `stroke` are not passed as colours. Each becomes a **tone**
  from 0 (paper white) to 5 (ink), by brightness, plus a rough hue hint for
  clearly coloured shapes. Only `#rgb` and `#rrggbb` (and `white`, `black`,
  `none`, `transparent`) are understood; any other notation becomes the middle tone.
- A `<g id="cihaz-<marker id>">` is a device marker. It is removed from the
  drawing. The centre of the box around its `rect`, `circle`, `ellipse` and
  `line` children becomes the device's position and overrides `x`, `y` from
  the JSON. If the group, one of its children or any ancestor carries a
  `transform`, or the box cannot be computed, the JSON `x`, `y` are used.
- The root element must be `<svg xmlns="http://www.w3.org/2000/svg">` with a
  `viewBox`. A `<!DOCTYPE` or entity declaration rejects the file.

Limits: SVG 512 KB, 3000 elements, 12 nesting levels, 4000 characters per
attribute (a longer attribute is dropped, the shape stays without it); JSON
256 KB, 80 devices, 24 zones, 80 characters per text.

## What the panel does

- **Tones, not colours.** The panel paints each tone with its theme: on the
  dark theme tone 1 is the darkest surface and tone 5 the lightest line; on
  the light theme the other way round. Choose tones by role: floor 1,
  furniture 2 to 4, walls 5.
- **Tone 0 is not painted.** A white shape disappears. The floor must be
  tone 1 or darker.
- **A shape without a `fill` attribute is filled with the darkest tone.**
  Arcs, lines and outlines need `fill="none"`.
- **Text is hidden** (`display: none`), but the server still sends it to
  every client. Do not put names in the drawing, least of all the name of a
  private device.
- **The view is cropped** to the painted shapes plus the device positions.
  Margins in the `viewBox` have no effect. One stray shape or device far
  away makes the whole plan small.
- **Units are centimetres.** The light pool of a lamp that is on has a
  radius of 70 to 170 drawing units, a TV's glow 150.
- **Buttons are HTML on top of the drawing**, 44 px wide. Two buttons closer
  than 40 px on screen are pushed apart and tied to their real place with a
  dotted line.
- A bound marker takes name, icon and state from the registered device. An
  unbound marker is a dashed button and also a grey tile "henüz bağlı
  değil" (not connected yet) in the room's list.
- Zones (`bolgeler`) and marker numbers (`no`) are not drawn.
- The iPhone and Mac app embed the same web panel.

## Guests and private devices

A client that is not this machine and not on the allow list is a guest. For
a guest the server removes, as if they were never written:

- every marker with `"ozel": true` in `<oda>-cihazlar.json`;
- every marker whose id equals the id or the `"kroki"` value of a registered
  device that has `"ozel": true`;
- every zone whose members were all removed.

The drawing itself is not filtered. That is why a private device must be
only a marker group, with nothing written or drawn for it in the base
drawing. The tool guarantees this for its own output.

## Binding

`ev/cihazlar.json`, per device: `"kroki": "<marker id>"`.

- No `"kroki"` field, no binding, even when the ids are equal.
- The device's `oda` must give the plan's room id.
- Two devices with the same `"kroki"` value: the first in the file wins.
- The registry is read at server start: restart after changing it. A
  registry the server cannot load stops it at start (exit code 2, one line
  in the log), so check that it came back.

## Writing the SVG by another route

It works if the file follows everything above. Minimal valid plan:

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -20 440 340">
  <rect x="0" y="0" width="400" height="300" fill="#F6F1E8" stroke="#2F2F2F" stroke-width="12"/>
  <rect x="150" y="200" width="180" height="80" rx="8" fill="#B9B0A2"/>
  <g id="cihaz-lamba"><circle cx="60" cy="40" r="10" fill="#E39A1B"/></g>
</svg>
```

with `ev/<oda>/<oda>-cihazlar.json`:

```json
{"oda": {"ad": "Salon"}, "cihazlar": [{"id": "lamba", "ad": "Lamba", "tur": "isik", "x": 60, "y": 40}]}
```

Check a hand-written pair with the server's own reader before trusting it
(from the checkout root, with the room id in `ODA`; prints the device list,
or `None` when the server would show no plan):

```
ODA=salon
"$PY" -c "from ev import kroki; v = kroki.yukle('ev/$ODA', '$ODA', {}); print(v and [(c['id'], c['x'], c['y']) for c in v['cihazlar']])"
```

A hand-written plan has no description file, so `python -m ev.arac.kroki_ciz`
cannot redraw it, and running the tool for that room overwrites it.
