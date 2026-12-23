# The room description file

`ev/<oda>/<oda>-kroki-cihazlar.json` describes one room. `python -m
ev.arac.kroki_ciz` reads it and writes the drawing. A complete example of an
L-shaped living room ships in the repository:
`ev/salon/salon-kroki-cihazlar.ornek.json`. The same list of fields, in
Turkish, is at the top of `ev/arac/kroki_ciz.py`.

## Contents

- [Coordinates](#coordinates)
- [A small complete example](#a-small-complete-example)
- [oda: the room](#oda-the-room)
- [kapilar and pencereler: doors and windows](#kapilar-and-pencereler-doors-and-windows)
- [esyalar: furniture](#esyalar-furniture)
- [cihazlar: devices](#cihazlar-devices)
- [bolgeler: zones](#bolgeler-zones)
- [Notes and unknown keys](#notes-and-unknown-keys)
- [From the human's words to coordinates](#from-the-humans-words-to-coordinates)
- [When the human gives no answer](#when-the-human-gives-no-answer)
- [Typical sizes](#typical-sizes)
- [Hard limits](#hard-limits)

## Coordinates

- The picture is the room seen from above.
- Units are centimetres. A value like `4.2` is rejected as a room size: the
  tool assumes metres were typed.
- `[0, 0]` is the top left corner of the picture. `x` grows to the right,
  `y` grows **down**.
- Sizes are inner sizes, wall face to wall face. The wall is drawn outside
  the outline, so furniture at `x: 0` touches the left wall.
- Decide with the human which wall is the top of the picture and keep that
  for the whole description.

## A small complete example

A 380 x 320 cm bedroom. The door is in the right wall near the bottom
corner, hinged at its lower end (the end at the corner), opening into the
room. The window is in the top wall.

```json
{
  "oda": {"ad": "Yatak odası", "en": 380, "boy": 320},
  "kapilar": [
    {"bas": [380, 220], "son": [380, 300], "mentese": "son"}
  ],
  "pencereler": [
    {"bas": [100, 0], "son": [260, 0]}
  ],
  "esyalar": [
    {"tur": "hali", "sekil": "yuvarlak", "x": 215, "y": 95, "en": 130, "boy": 130},
    {"tur": "yatak", "x": 2, "y": 80, "en": 200, "boy": 160, "sirt": "sol", "ad": "bed"},
    {"tur": "kutu", "x": 2, "y": 30, "en": 45, "boy": 45, "renk": "ahsap", "ad": "nightstand"},
    {"tur": "dolap", "x": 20, "y": 262, "en": 180, "boy": 56, "ad": "wardrobe"},
    {"tur": "bitki", "x": 335, "y": 8, "en": 36, "boy": 36}
  ],
  "bolgeler": [],
  "cihazlar": [
    {"id": "gece_lambasi", "ad": "Gece lambası", "tur": "isik", "x": 24, "y": 52},
    {"id": "temizleyici_yatak", "ad": "Hava temizleyici", "tur": "temizleyici", "x": 300, "y": 180},
    {"id": "kamera_yatak", "ad": "Kamera", "tur": "kamera", "x": 372, "y": 310, "ozel": true}
  ]
}
```

## oda: the room

| Key | Meaning |
|---|---|
| `ad` | Required. The room's name, 1 to 80 characters. Printed on the preview. |
| `en`, `boy` | Rectangle: size along x and along y, 50 to 5000. |
| `koseler` | Any other shape: the corners in order along the wall, `[[x, y], ...]`, 3 to 200 points, either direction. Use instead of `en`/`boy`, never together. The outline closes by itself; do not repeat the first point. |
| `duvar` | Wall thickness, 4 to 40. Default 12. |

An L-shaped room 560 wide and 500 deep whose lower right part (180 x 200)
belongs to another room:

```json
"oda": {"ad": "Salon", "koseler": [[0, 0], [560, 0], [560, 300], [380, 300], [380, 500], [0, 500]]}
```

`--yeni` always writes a rectangle (`en`, `boy`). For another shape delete
those two keys and write `koseler`. Every L-shape is a box W wide and H deep
with one corner piece missing, a wide and b deep:

| Missing corner | `koseler` |
|---|---|
| top right | `[[0, 0], [W-a, 0], [W-a, b], [W, b], [W, H], [0, H]]` |
| bottom right | `[[0, 0], [W, 0], [W, H-b], [W-a, H-b], [W-a, H], [0, H]]` |
| bottom left | `[[0, 0], [W, 0], [W, H], [a, H], [a, H-b], [0, H-b]]` |
| top left | `[[a, 0], [W, 0], [W, H], [0, H], [0, b], [a, b]]` |

"A room 560 x 380 with a nook 240 wide and 200 deep added below its right
end" is a box 560 x 580 whose bottom left piece (320 x 200) is missing.
Write the numbers, not the formulas: JSON has no arithmetic.

Walls may be diagonal. Walls must not cross each other. A column or a
chimney breast is a notch in the outline (four more corners) or a `kutu`
furniture piece with `"ton": "koyu"`.

## kapilar and pencereler: doors and windows

Each entry has two points, `bas` (start) and `son` (end). Both must lie on
the **same wall** of the outline, at most 3 cm off it (they are snapped
on). The distance between them is the width; at least 10. Openings on one
wall must not overlap.

| Key (doors only) | Values | Meaning |
|---|---|---|
| `tur` | `kapi` (default) | hinged door: leaf and swing arc |
| | `surgulu` | sliding or glass door, for example to a balcony: two panes |
| | `aciklik` | open passage without a door |
| `mentese` | `bas` (default), `son` | which of the two points carries the hinge |
| `acilis` | `ic` (default), `dis` | the leaf opens into this room, or out of it |

A window has only `bas` and `son`.

The tool warns when the leaf of an inward door sweeps over furniture (rugs
do not count). Then one of these is wrong: the hinge end, the direction, or
the furniture position. Ask the human.

## esyalar: furniture

Every piece is a box: `x`, `y` are its top left corner, `en` its size along
x, `boy` its size along y, before any rotation.

| `tur` | Draws | Uses `sirt` |
|---|---|---|
| `kutu` (box) | plain box or circle: TV unit, sideboard, desk, counter, shelf | no |
| `kanepe` (sofa) | seat, back, two arms, cushion lines | yes: the back |
| `koltuk` (armchair) | seat, back, two arms | yes: the back |
| `yatak` (bed) | mattress, headboard, pillows (two from 130 wide), blanket | yes: the headboard |
| `masa` (table) | table top, slightly rounded, or round | no |
| `sandalye` (chair) | seat and backrest | yes: the backrest |
| `dolap` (cabinet) | box with a cross: wardrobe, tall cupboard, bookcase | no |
| `hali` (rug) | light area with an inner border; always drawn under the other furniture | no |
| `bitki` (plant) | green circle | no |

| Optional key | Values | Meaning |
|---|---|---|
| `sirt` | `ust`, `alt`, `sol`, `sag` | which edge of the box is the back: top, bottom, left, right of the picture. Usually the edge at the wall. Default `ust`. |
| `sekil` | `yuvarlak` | round or oval instead of a box. Only for `kutu`, `masa`, `hali`. |
| `aci` | degrees | turns the piece around its centre, clockwise on screen. The "outside the room" check is skipped for turned pieces: look at the picture. |
| `ton` | `acik`, `orta`, `koyu` | light, medium, dark. Default `orta`; `acik` for `hali` and `yatak`. |
| `renk` | `ahsap`, `sari`, `yesil`, `mavi`, `kirmizi` | a colour hint: wood, yellow, green, blue, red. Default none (grey); `yesil` for `bitki`. The panel keeps only a faint tint. |
| `ad` | text | label on the preview picture only. Never reaches the panel. |

Draw only what helps someone recognise the room: the big pieces. A screen on
the wall can be a thin dark `kutu` (6 deep). Chairs are separate pieces
around a `masa`. Furniture may overlap (a lamp table on a rug); nothing
checks that.

## cihazlar: devices

At least one device is required: the server does not show a plan without
devices. At most 80.

| Key | Meaning |
|---|---|
| `id` | Marker id: letters, digits, `_`, at most 40, unique in the room. The registry's `"kroki"` field points at it. |
| `ad` | Name, 1 to 80 characters. Shown only while the marker is not bound; a bound marker shows the registry name. |
| `tur` | Type. Picks the icon while the marker is not bound: `isik` (light), `tv`, `ses` or `soundbar` (speaker), `oyun` (game console), `klima` (air conditioner), `temizleyici` (air purifier), `supurge` (vacuum), `kahve` (coffee machine), `kamera` (camera), `priz` (plug), `diger` (other). Another value draws the generic icon and prints a warning. |
| `x`, `y` | Where the device is, as seen from above. A ceiling lamp: the point under it. A wall device: on the wall line (`x: 0`, `y: 0`, ...) or a few centimetres inside. |
| `ozel` | `true`: the marker does not exist for guests (clients that are not on the allow list). Use it for cameras. Must be `true` or `false`. |

Markers are numbered in file order on the preview; `ozel` markers are moved
to the end so a guest sees no gap. Two devices at the same point (closer
than 5) give a warning; the panel pushes their buttons apart.

A device registered as `ozel` in `ev/cihazlar.json` is hidden from guests
on the plan too, once it is bound. Setting `ozel` here as well hides the
marker even before it is bound.

## bolgeler: zones

Optional: `{"id": ..., "ad": ..., "cihazlar": [marker ids]}`, at most 24.
Every listed id must exist under `cihazlar`. The server passes zones to its
clients; the panel does not draw them today. Leave the list empty unless the
human asks for groups.

## Notes and unknown keys

- `"not": "..."` is allowed in every entry and `"_anything"` at the top
  level. They are free notes and never reach the generated files.
- Any other unknown key is an error, so a typo cannot silently drop a field.
- Do not put addresses, tokens or names of people in notes.

## From the human's words to coordinates

For a rectangle `en` = W wide and `boy` = H deep:

| The human says | Points |
|---|---|
| "in the top wall, d from the left corner, w wide" | `[d, 0]` and `[d + w, 0]` |
| "in the bottom wall, d from the left corner" | `[d, H]` and `[d + w, H]` |
| "in the left wall, d from the top corner" | `[0, d]` and `[0, d + w]` |
| "in the right wall, d from the top corner" | `[W, d]` and `[W, d + w]` |
| "d from the right corner" (top or bottom wall) | start at `W - d - w` |
| "d from the bottom corner" (left or right wall) | start at `H - d - w` |

Furniture against a wall: against the left wall `x` is 0; against the right
wall `x` is `W - en`; against the top wall `y` is 0; against the bottom wall
`y` is `H - boy`. A sofa 220 long standing along the left wall is
`"en": 95, "boy": 220, "sirt": "sol"`: its length runs along y.

A room that is not a rectangle: put the first corner at `[0, 0]`, walk
clockwise, and add each wall length to x or y. "Right 560, down 300, left
180, down 200, left 380, up 500" gives the L-shape above. If the last wall
does not bring you back to the start, a length is wrong: ask, do not guess.
The preview prints the length of every wall, so the human can check them.

Hinge: `mentese` names the point (`bas` or `son`) that carries the hinge.
For a door in the left wall written top to bottom, `"mentese": "bas"` is a
hinge at the upper end.

Compass words, with north at the top: the north wall is `y = 0`, the south
wall `y = H`, the west wall `x = 0`, the east wall `x = W`.

Furniture that faces something: `sirt` (back) is the edge **away** from what
the piece faces.

| The piece faces | `sirt` |
|---|---|
| the top of the picture (north) | `alt` |
| the right (east) | `sol` |
| the bottom (south) | `ust` |
| the left (west) | `sag` |

A sofa that faces east has its long side along y:
`"en": 95, "boy": 220, "sirt": "sol"`. It need not touch a wall.

"Left of the sofa" is left for someone sitting on it. "Left of the TV" is
left for someone looking at it. For a sofa that faces east, with north up,
its left is the north side. Say which reading you used.

## When the human gives no answer

Use these defaults when the human does not know, or when you work from a
written request and cannot ask. Write down each one you use and give the
list to the human with the preview picture, or in your final report.

| Unknown | Assume |
|---|---|
| Which wall is up | The human used compass words: north is up, west is left. Otherwise: the wall with the entrance door is the bottom of the picture, so "left" and "right" are what someone sees who stands in the door. |
| Door width, window width | 85, 120 |
| Which way a door opens | Into this room: `"acilis": "ic"`. |
| Hinge end | The end of the door that is nearer to a corner of the room, so the open leaf lies along the adjoining wall. Door in the middle of a wall: the end whose swing crosses no furniture. |
| Size of a piece of furniture | The table below. |
| Where along its wall a piece stands | Centred on that wall, moved aside if it would cover a door, a window or a door's swing. |
| Two statements contradict ("the sofa is on the south wall ... the sofa faces east, towards the TV") | The later statement wins; a correction replaces the earlier sentence, it is not averaged with it. List it as an assumption. |
| On which wall a door is | Ask. Cannot ask: the wall opposite the window; no window either: the bottom wall. |
| Where a door is along its wall | 15 from a corner of that wall. Take the corner where the open leaf, hinged at the corner end, lies along a wall without furniture. |
| A sofa or armchair that "faces the TV" with no place given | Opposite the screen, centred on it, the seat's front 250 to 300 from the screen. It may stand free in the room. Keep it out of every door's swing and leave 60 free behind it when a door is on that side. |
| A rug with no place given | Between the sofa and what it faces. |
| Chairs at a dining table | One per 60 of each long side, 45 x 45, outside the table and touching its edge, `sirt` on the side away from the table. A chair that overlaps the table is drawn on top of it. |
| A TV on a TV unit | The unit: `kutu` 160 x 45 against the wall. The screen: a `kutu` 120 long and 6 deep with `"ton": "koyu"` on the wall line behind it. The TV's marker on the screen; a soundbar's marker on the unit, 50 or more from the TV's. Closer markers still work: the panel pushes their buttons apart. |
| Where a device is | "On the desk": the centre of that piece, or the end the human named. Ceiling lamp: the centre of the room. Standing on the floor with no place given: 20 from the nearest free wall. |

After drawing, the warning `kapı kanadı açılırken esyalar[N] ile çakışıyor`
(the door leaf sweeps over furniture) means a default was wrong. Try the
other hinge end first, then move the furniture.

## Typical sizes

Use these when the human gives no size, and say that you assumed them.

| Thing | Size in cm |
|---|---|
| interior door | 80 to 90 wide |
| window | 100 to 160 wide |
| balcony sliding door | 140 to 240 wide |
| single bed, double bed | 90 x 200, 160 x 200 |
| sofa, two seats / three seats | 160 x 90, 220 x 95 |
| armchair | 80 x 85 |
| dining table, four / six seats | 120 x 80, 180 x 90 |
| chair | 45 x 45 |
| coffee table | 100 x 60, or 80 round |
| TV unit | 160 x 45 |
| wardrobe, bookcase (depth) | 60, 30 to 40 |
| desk | 140 x 70 |

## Hard limits

| What | Limit |
|---|---|
| corners | 200 |
| doors, windows | 40 each |
| furniture | 150 |
| devices, zones | 80, 24 |
| any text | 80 characters |
| marker and zone ids | 40 characters |
| room id (folder name) | 30 characters, `a-z 0-9 _` |
