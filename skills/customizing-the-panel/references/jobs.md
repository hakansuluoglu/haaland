# Procedures for the common jobs

Each job lists the edit, the trap, and the check. Run the preview and the
screenshot loop from SKILL.md stage 5 after every job. Names of functions,
tables and tokens are explained in [panel-map.md](panel-map.md).

## Contents

- [Job 1: theme colours](#job-1-theme-colours)
  - [What colours what](#what-colours-what)
  - [Lamp colours](#lamp-colours)
- [Job 2: density and type size](#job-2-density-and-type-size)
- [Job 3: rename and reorder](#job-3-rename-and-reorder)
- [Job 4: a new device type or a new state field](#job-4-a-new-device-type-or-a-new-state-field)
- [Job 5: a small custom view](#job-5-a-small-custom-view)
- [Previewing a device the demo does not have](#previewing-a-device-the-demo-does-not-have)

## Job 1: theme colours

### What colours what

Read this before you promise a result. Most of the colour on the screen is
not the theme.

| What the human sees | Where it comes from | Change it with |
|---|---|---|
| Page, tiles, sheets: warm dark grey | surface tokens | steps 1 to 3 below |
| Text | ink tokens | step 4 |
| Selected room tab, pressed pill, primary button, fill of a flat slider, focus and highlight rings; in the TV sheet the play button, the "Ekranda" (on screen) label and the ring of the running app | `--vurgu` (accent) with `--vurgu-ustu` | step 5 |
| Green circle of a device that is on, switches, "good" readings | `--acik` (on) with `--acik-ustu` | step 5 |
| Orange or peach of lit light tiles, the dots beside the room title, the floor-plan glow, the light sheet | the lamp's own colour, computed in script. Warm white is drawn peach | not a token: [Lamp colours](#lamp-colours) |
| Salmon: ring and icon of an unreachable device, the dot on a room tab, the counter pill in the top bar, the error toast | `--ulasilamaz` (unreachable) | a signal, step 6 |
| Amber text | `--uyari` (warning) | a signal, step 6 |
| Orange, blue, teal on the air-conditioner tile and sheet | `--isitma` (heating), `--sogutma` (cooling), `--nem` (drying), `--notr` (neutral), in a second `:root{` block under the CSS section `klima` | colour carries the mode. Leave it |
| Browns of the coffee sheet, the map of the vacuum sheet | `--krema...`, `--sp-...` and neighbours | used by that one sheet |

In the dark theme `--vurgu` has the same value as `--murekkep` (text), paper
white: the stock panel has no coloured accent. A new accent colour shows only
in the places of the third row. On the first screen of the demo that is one
thing, the selected room tab. Every lit lamp tile stays as it was.

So when the wish is "blue instead of orange" or "less orange":

1. Ask the human to point at what should change, or show the "before"
   picture and name the parts: page, selected tab and buttons, lit lamps,
   the red-orange warnings.
2. Say what each choice changes and what it leaves. Do not promise a blue
   screen from an accent change.
3. Offer two or three finished variants as screenshots, for example
   "accent only", "accent and cooler page", "lamps drawn in one colour".
   Never ask for hex values and never add a colour picker to the page.

Also ask which theme they use: dark, light, or both.

### The tokens

Edit the token block at the top of `<style>` (`:root{...}` for dark, the
`:root:not(.gomulu)` block for light). Change a family together:

1. Surfaces: `--zemin`, `--yuzey`, `--yuzey-2`, `--oluk`, `--yuzey-dolgu`.
   Keep the order of lightness: in dark, `--oluk` < `--zemin` < `--yuzey` <
   `--yuzey-2`.
2. The alpha copies. `--kutu-ortu-1`, `--kutu-ortu-2`, `--kutu-ortu-tum`,
   `--tutamak-golge` and `--ortu` hold the RGB of `--yuzey`
   (`rgba(35,32,29,...)` in dark). `--bildirim-dugme` holds the RGB of
   `--zemin`. Write the new RGB into each and keep the alpha.
3. Floor plan: `--k1` to `--k5`, `--k-yuz`, `--k-kenar`. They are warm
   browns that step from floor to ink. Shift them with the surfaces.
4. Ink: `--murekkep`, `--murekkep-2`, `--cizgi`. Check contrast of
   `--murekkep-2` on `--yuzey`; it carries every second line of a tile.
5. Accent and on state: `--vurgu` with `--vurgu-ustu`, `--acik` with
   `--acik-ustu`. Each pair is a fill and the text on it. Tried on the
   demo: `--vurgu:#8fb4e6;--vurgu-ustu:#0f1b2e` in the dark block gives a
   blue selected tab and a blue play button in the TV sheet (`--open tv`),
   and nothing else on the first screen.
6. Signals: `--ulasilamaz` and `--uyari`. They may be shifted, but must
   stay clearly apart from `--acik`, from `--isitma` and from the lamp
   colours of the home. `--ulasilamaz-zemin` and `--ulasilamaz-cizgi` hold
   the RGB of `--ulasilamaz` with an alpha.
7. Copies outside the tokens. Some rules hold a token's colour as a literal
   with an alpha. After changing a token, search for its old value in both
   spellings, hex and `r,g,b`:

   ```
   grep -n -o '[^;{]*f5f0ea[^;}]*' ev/panel.html
   grep -n -o '[^;{]*245,240,234[^;}]*' ev/panel.html
   ```

   Each hit outside the block you edited is a copy; decide whether it
   follows. In the stock file: the RGB of `--murekkep` (`245,240,234` dark,
   `29,26,23` light) is in `--buhar`, `--notr-isilti`, `--notr-iz`, the TV
   sheet's `--tv-iz...` and the vacuum sheet's `.sp-y` rule; the RGB of
   `--ulasilamaz` (`239,143,115`) is in one more rule, `.kh-tut.sakin`.
   `--notr` (the neutral air-conditioner mode) has the same value as the
   stock accent; it is its own token and does not follow a new accent.

The trap, seen when only step 1 is done: lit tiles and the floor plan keep
the old warm brown on a page that turned cool. A lit light tile is a
gradient of the lamp's own colour under `--kutu-ortu-*`; look at one in the
screenshot.

### Lamp colours

The colour a lit lamp is drawn in (tile, dots, floor plan, light sheet)
comes from one function, `isikRengi(durum)`, in the script section `renk`:

| The lamp's state has | Screen colour |
|---|---|
| `renk`, a `#rrggbb` value (a colour lamp in colour mode) | `ekranRengi`: the same hue, lightened until dark text is readable on it |
| `renk_sicakligi`, Kelvin (a white tone) | `kelvinRengi`: 2700 K is peach `#ffbd81`, 4000 K is cream `#ffdabc`, 6500 K is pale blue `#e3eaff` |
| neither | `kelvinRengi(ILIK_K)`, 2800 K. No lit demo lamp is of this kind, so the demo cannot show a change of `ILIK_K` |

A home lit with warm white therefore has an orange screen. That is the
panel showing what the lamps do, and it is the default to keep. Choices to
offer when the human does not want it:

| Choice | Edit | What it costs |
|---|---|---|
| Leave it | none | nothing. Setting a lamp to a cooler white turns its tile cooler |
| Draw every white lamp in one fixed colour | the `isikRengi` edit below | the screen no longer shows whether a lamp is warm or cool. The light sheet still names the tone ("Sıcak beyaz", warm white) and its tone swatches keep their real colours. A colour lamp in colour mode keeps its colour |

```js
function isikRengi(durum) {
  if (durum && HEX.test(String(durum.renk))) return ekranRengi(durum.renk);
  return "#a9c8f0";
}
```

The text and icons on a lit lamp are `--isik-ustu`, a dark brown. Pick a
light colour that carries dark text, and look at a lit tile, the "all
lights" tile, the floor plan and the light sheet (`--open sol_lambader` in
the demo). This is a script edit, not a token: it is the same in the dark
and the light theme.

### Page colour outside the file

If the page colour `--zemin` changes, change the same value in:

| Place | Why |
|---|---|
| `<meta name="theme-color">` in `<head>` (dark and light) | browser and home-screen app chrome |
| `MANIFEST` in `ev/sunucu.py` (`background_color`, `theme_color`) | splash and title bar of the installed web app; needs a server restart |
| `Grafit.zemin` in `ios/Haaland/Haaland/Grafit.swift` | the app paints this under the embedded page; a mismatch shows as a seam. Needs an app build |
| `ev/tests/test_panel_gomulu.py`, `test_gomuluyken_tema_hep_koyu` | pins the literals `--zemin:#151311` and `--zemin:#ebe8e3`; update the two literals to the new values in the same change |

Check: screenshots in dark and in light (`--scheme light`), with a lit
light tile, an unreachable tile (demo: "Sarı lamba"), the floor plan, and
one open sheet. For an accent change also the TV sheet (`--open tv`). Then
the panel tests.

## Job 2: density and type size

Ask: "more on one screen" or "bigger and easier to hit"? On which device?

| Want | Edit |
|---|---|
| Tighter or looser everywhere | spacing tokens `--b2` to `--b6` |
| Larger or smaller text | type tokens `--t-xs` to `--t-xxl`; keep `--t-xs` at 12px or more |
| Rounder or squarer | `--r1` to `--r4` |
| Tile height | `min-height` of `.kutu` (96px) and of `.kutu.tum` (104px, the "all lights" tile, whose icon circle is 60px) |
| Space between tiles | `gap` of `.izgara` (`--b3`, 12px) |
| Tile columns on a phone | `grid-template-columns` of `.izgara` (two columns) |
| Width of the phone column | `max-width` of `.uyg` (560px) |

"A bit more compact" is allowed. The 96 px tile height is the stock value,
not a limit; the limit is the 44 px touch target inside the tile. A tile
needs its padding, the 44 px icon circle and the name: 82 px with a
one-line name, 97 px when the name has a second line. A `min-height` below
82 px changes nothing, and a tile with a second line does not shrink at
all. Tried on the demo at 390 px: `.kutu` 88px, `.kutu.tum` 92px with its
icon circle (`.kutu.tum .k-ikon`) at 52px, and the `.izgara` gap `--b2`.
The last tile of the living room moved up by 44 px over six rows. The
first screen gains little, because the floor plan fills most of it. Offer
that, or the gap alone, as pictures next to "before", and say which
numbers you changed. For more than that the human has to give up
something else: smaller type, or the floor plan on the room screen.

Limits that hold whatever the human asks:

- No touch target under 44 px. Many rules write `min-height:44px` or a fixed
  44 px size directly; the spacing tokens do not shrink them, and they must
  not be shrunk by hand. The tile's icon circle (`.k-ikon`, 44 px) is one of
  them.
- Three tile columns at 390 px leaves about 110 px per tile: names wrap and
  the tile slider gesture becomes hard to use. Show the screenshot before
  agreeing.
- The wide layout (`@media (min-width:1000px)`) and the embedded middle
  layout have their own column rules. Look at 1280x860 too.

Check: both sizes, a room with many tiles, one sheet with sliders. The
screenshot helper prints `PROBLEM: page overflows sideways` when a change
pushed something past the right edge.

## Job 3: rename and reorder

Most of this is data, not panel code. Editing data files on a Linux service
install has its own procedure; see the `adding-devices` skill.

| Want | Where | Takes effect |
|---|---|---|
| Room display name | `ev/odalar.json` (rooms): `{"salon": {"ad": "Living room"}}` | next page load; no restart |
| Room order in the tab bar | `sira` (order, 0 to 999) in `ev/odalar.json`; smaller first, rooms without it come after | next page load |
| Room icon | `simge` (icon) in `ev/odalar.json`: any name in the panel's `IK` table, for example `koltuk` (sofa), `yatak` (bed), `mutfak` (kitchen), `damla` (drop), `masalamba` (desk lamp), `ev` (home) | next page load |
| Device name | `ad` in the device's record in `ev/cihazlar.json` (devices) | server restart |
| Device icon | `simge` in the record: one of `SIMGELER` in `ev/panel_bilgi.py`; an unknown name is ignored | server restart |
| Order of tiles inside a section | order of the records in `ev/cihazlar.json` | server restart |
| Move a device to another room | `oda` (room) in the record | server restart; read the warning below |
| Routine title | the panel's routine editor, or `baslik` in `ev/rutinler.json` | at once from the editor |
| Section titles ("Işıklar", ...) | second element of each pair in `BOLUMLER` in `ev/panel.html` | page reload |
| Order of sections | order of the pairs in `BOLUMLER` | page reload |
| Label of a control in a sheet | `etiket` in the driver's `EYLEM_BILGI`, or the default table in `ev/panel_bilgi.py`; see the `writing-device-drivers` skill | server restart |

The key of a room in `ev/odalar.json` is the room id: the `oda` value of the
device records, lower-cased, without Turkish diacritics, spaces as
underscores (`"çalışma odası"` becomes `calisma_odasi`). `GET /odalar` shows
the ids. The file only names and orders rooms that exist; it cannot add one.

What a rename changes beyond the screen:

- A device's `ad` is what the voice grammar matches. After a rename the old
  name stops working unless it is kept in `takma_adlar` (aliases). Ask
  whether anyone in the home says the old name.
- A device's `oda` is also used by voice ("salon ışıkları") and moves the
  device on the panel. A floor plan belongs to a room id.
- The display name in `ev/odalar.json` is for the panel only. Voice does not
  read it.
- The device id (the record's key) is used by routines and by floor plans.
  Do not rename ids to tidy up.

Room and routine icons are guessed from Turkish words in the name
(`ODA_IKONU`, `RUTIN_IKONU`): "Yatak odası" gets a bed, "Bedroom" gets the
default. For rooms set `simge`. For routines add a pattern to `RUTIN_IKONU`.

An open panel reloads the device list only when the page loads or the tab
becomes visible again. After a server-side rename, reload the page before
judging.

Check: `curl -s http://127.0.0.1:PORT/odalar` shows the new `ad` and order;
the screenshot shows the tab bar without clipped names at 390 px.

## Job 4: a new device type or a new state field

Climb this ladder and stop at the first rung that is enough. Each rung up
costs more to keep working across updates.

| Rung | Change | Where |
|---|---|---|
| 0 | Nothing. Look at what the generic tile and sheet already do | the demo's `demlik` (tea maker) in room `mutfak`; or the real device |
| 1 | Name, icon, room | the device record (job 3) |
| 2 | Label, control type, unit, order, suggestions of a control | the driver's `EYLEM_BILGI` (`writing-device-drivers` skill). No panel edit |
| 3 | Label and format of a read-only state field in the detail sheet | `OLCUM` in `ev/panel.html` |
| 3 | Hide a state field from the sheet | `OLCUM_DISI` |
| 3 | Default icon for a type | a path in `IK` and an entry in `TUR_IKONU` |
| 3 | Icon for a mode value | `SECENEK_IKONU` |
| 3 | Section a type lands in | `bolumBul` |
| 4 | One more value or line of text on the generic tile | one branch in `cihazKutusu` |
| 5 | A tile of its own | a predicate, a tile function, one line in `bolumlerCiz` |
| 6 | A sheet of its own | a sheet function and one line in `cihazAc` |

To try any rung on a device kind the demo lacks (a plug, a meter), add a
fake first:
[Previewing a device the demo does not have](#previewing-a-device-the-demo-does-not-have).

The panel already knows a smart plug: type `priz` has an icon, and the
state fields `guc_w` and `watts` (power) are shown as "43 W" under the name
of a plug that is on and as "Güç" (power) in its sheet. Look before you
add.

Rung 3 examples, as they were tried on the demo's tea maker and on a fake
plug that also reports `bugun_kwh` (energy today):

```js
// in IK: 24-unit grid, stroke only, one path string
demlik: "M7 9h9v7a3 3 0 0 1-3 3h-3a3 3 0 0 1-3-3zM16 11h1.5a2 2 0 0 1 0 4H16M7 12L4 10.5M9.5 9V7.5h4V9M11.5 4.5v1.5"

// in TUR_IKONU
demlik: "demlik"

// in OLCUM: state field -> [label, formatter]. Ready formatters: yuzde
// ("%60"), derece ("22,5°"), watt ("43 W"). Any other unit: a function
// of the number.
su_seviyesi: ["Su", yuzde],
bugun_kwh: ["Bugün", function (v) { return String(v).replace(".", ",") + " kWh"; }]
```

`OLCUM` is one object literal that ends with `};`. Put a comma after its
last entry before adding yours.

`OLCUM` changes the detail sheet only. The tile is rung 4.

A new icon name used only through `TUR_IKONU` needs nothing on the server.
To let a device record choose it with `simge`, also add the name to
`SIMGELER` in `ev/panel_bilgi.py`.

Rung 4, a value or a line on the generic tile. `cihazKutusu` (the tile of
every device without a special one) has two slots that it fills from the
state on every change, both inside its inner function `ciz`:

| Slot | Where on the tile | Filled by |
|---|---|---|
| second line, under the name | small text | the `if / else if` chain that starts at `let alt = "";` and ends at `ad.alt.textContent = alt;` |
| value, top right | text, optionally with an icon or a dot | the chain that starts at `let yuva = null;`: an object `{metin: "..."}`, optional `ikon` (a name in `IK`) |

Add one branch at the end of a chain. Tried on the demo: the last brew
time of the tea maker as its second line, and its water level and a plug's
energy today in the value slot.

```js
    // end of the alt chain, directly above  ad.alt.textContent = alt;
    else if (typeof d.son_demleme === "string") alt = "Son demleme " + d.son_demleme;
```

```js
    // end of the yuva chain: replaces the lone  }  directly above
    // const yeni = JSON.stringify(yuva);
    } else if (!yok && sayiMi(d.su_seviyesi)) {
      yuva = {metin: yuzde(d.su_seviyesi)};
    } else if (!yok && sayiMi(d.bugun_kwh)) {
      yuva = {metin: String(d.bugun_kwh).replace(".", ",") + " kWh"};
    }
```

What holds for such a branch:

- Other tile functions have an `alt` of their own. Edit the chain inside
  `cihazKutusu`.
- Keep it below the first branch of the chain. That branch writes the
  "unreachable" text, which must win.
- In scope: `d` (state), `acik` (on and reachable), `yok` (unreachable),
  `e` (the actions), `kart`. Test the field's type (`sayiMi(...)`,
  `typeof ... === "string"`): the same function draws every generic device,
  and most have no such field.
- The branch applies to every device whose state has that field. To limit
  it to one type add `kart.cihaz.tur === "priz" &&`.
- One short phrase: the tile is about 170 px wide on a phone.
- The value slot is not drawn for a tile that is a volume slider or has
  volume steps (they return earlier), and a target temperature or an air
  quality reading comes first in its chain.
- A tile with a second line carries its name higher, directly under the
  icon circle, like the built-in "Televizyon" tile in room `salon` (lit)
  and "Kahve makinesi" in `mutfak` (not lit). That is the layout, not a
  fault.

Rung 5, a custom tile, when the generic tile's shape is not enough: another
primary control than power, another layout, states of its own. Copy the
shape of `cihazKutusu`, not its length. The tile below shows the water
level as the large value and the last brew time as the second line; the
icon is the power switch.

```js
// Predicate: the type AND the actions the tile needs.
function demlikMi(kart) {
  const e = eylemleri(kart);
  return kart.cihaz.tur === "demlik" && !!(e.demle && e.ac && e.kapat);
}

function demlikKutusu(kart) {
  const adi = kart.cihaz.ad;
  const k = kutuKur("cihaz", function () { vurgula(kart.kimlik); cihazAc(kart); });
  vurguBagla(k, kart.kimlik);
  const ikD = dugme("k-ikon");
  const ikAd = cihazSimgesi(kart.cihaz), ikS = ikon(ikAd);
  ikD.appendChild(ikS);
  const deger = el("span", "k-deger buyuk-deger");
  const ad = kutuAdi(adi);
  ekle(k, ikD, deger, ad.kok);
  k.setAttribute("aria-label", adi + ": ayrıntı");
  izle(kart, function (d) {
    const b = baglanti(kart), kirmizi = b.yok && b.tur === "kopuk";
    k.classList.toggle("kopuk", kirmizi);
    k.classList.toggle("soluk", b.yok && !kirmizi);
    k.classList.toggle("acik", !b.yok && d.acik === true);
    k.classList.toggle("tahmini", !!kart.tahmini);
    k.classList.toggle("bekliyor", bekliyorMu(kart));
    ikonDegistir(ikS, kirmizi ? "kopuk" : ikAd);
    ikD.disabled = b.yok || !kart.sonDurum || !!kart.tahmini;
    ikD.setAttribute("aria-pressed", d.acik === true ? "true" : "false");
    ikD.setAttribute("aria-label", adi + ": " + (d.acik === true ? "kapat" : "aç"));
    deger.hidden = b.yok || !sayiMi(d.su_seviyesi);
    deger.textContent = sayiMi(d.su_seviyesi) ? yuzde(d.su_seviyesi) : "";
    ad.alt.textContent = b.yok ? b.kisa : d.son_demleme ? "Son demleme " + d.son_demleme : "";
    ad.alt.className = kirmizi ? "sorun" : "";
  }, "oda");
  ikD.onclick = function () {
    vurgula(kart.kimlik);
    eylemGonder(kart, durumu(kart).acik === true ? "kapat" : "ac");
  };
  return k;
}
```

Hook it into the chain in `bolumlerCiz`, before the generic tile:

```js
        : kahveMi(kart) ? kahveKutusu(kart)
        : demlikMi(kart) ? demlikKutusu(kart) : cihazKutusu(kart);
```

What the tile must do, which the generic tile does for free:

- Every state a device can be in: on, off, unreachable (`kopuk`, red),
  waiting for the home network (`soluk`), showing a cached value
  (`tahmini`), action in flight (`bekliyor`). Miss one and the tile lies.
- All drawing happens in the `izle` watcher, class `"oda"`. Nothing is
  rebuilt on a state change.
- An error inside the watcher does not stop the page: the tile stays
  empty or stops changing, and the error goes to the browser console. The
  screenshot helper prints it as a `PROBLEM: console.error: ...` line with
  the function name and line.
- One primary control per tile: the icon. More controls belong in the sheet.
- Server text goes in with `textContent` (the `el` helper does this).
- Declare functions at the top level in the same `function name(...) {`
  form as the rest of the file.

Rung 6 follows the same pattern with `yaprakAc("cihaz", ...)`; read
`cihazYapragi` and reuse its blocks (`olcumBlogu`, `denetimleriKur`) rather
than drawing controls by hand.

If the new state field or action does not exist on the server yet, that is
driver work: the `writing-device-drivers` skill.

Check: the tile in the screenshot at 390 px next to its neighbours (same
height, same icon size, name not clipped; a second line judged against a
built-in tile that has one), the same device when it is off, the sheet
opened with `--open ID`, and the unreachable state: the tile must show the
red "unreachable" text, not your value.

## Job 5: a small custom view

Ask what question the view answers at a glance ("what is still on?", "is
the front door locked?"). A view that answers nothing is clutter.

Where it can go, from least to most intrusive:

| Place | How |
|---|---|
| A tile in an extra section at the end of the room screen | append a section in `bolumlerCiz` |
| A sheet opened from that tile | `yaprakAc` |
| A row in an existing sheet | add a block to that sheet's function |

Do not add a button to the top bar (`#odalar`). It holds the room tabs, the
all-rooms button, the admin lock and the connection counter. A further round
button was tried: at 390 px only one room tab stayed visible.

Use data the page already has (the cards in `kartlar`). A view that needs a
new server route is a server change with its own access rules: new routes
must go through the request's view (`self.g`) and add a probe to
`ev/tests/test_sunucu_erisim_yollar.py`. That is beyond this skill; say so.

Worked example, tried on the demo: a wide tile "Açık olanlar" (what is on)
that counts devices that are on across the home, and a sheet that lists
them by room with a "Kapat" (switch off) per row.

```js
// --- acik olanlar: evin butununde su an acik cihazlar ---
function acikKartlar() {
  return Object.keys(kartlar).map(function (k) { return kartlar[k]; }).filter(function (k) {
    return !k.kamera && !baglanti(k).yok && durumu(k).acik === true;
  });
}

function acikOzetKutusu() {
  const k = kutuKur("cihaz genis", acikYapragi);
  const yuva = el("span", "k-ikon");
  yuva.appendChild(ikon("guc"));
  const deger = el("span", "k-deger buyuk-deger");
  const ad = kutuAdi("Açık olanlar");
  ekle(k, yuva, deger, ad.kok);
  const ciz = function () {
    const n = acikKartlar().length;
    k.classList.toggle("acik", n > 0);
    deger.textContent = n ? String(n) : "";
    ad.alt.textContent = n ? "" : "Her şey kapalı";
    k.setAttribute("aria-label", "Açık olanlar: " + (n ? n + " cihaz" : "her şey kapalı"));
  };
  Object.keys(kartlar).forEach(function (kimlik) { izle(kartlar[kimlik], ciz, "oda"); });
  return k;
}

function acikYapragi() {
  yaprakAc("acik", function (y, kayit) {
    const bas = yaprakBasi({baslik: "Açık olanlar"});
    const liste = el("div", "bag-liste");
    ekle(y, bas.kok, uyariSatiri(kayit), liste);
    let imza = null;
    const ciz = function () {
      const acik = acikKartlar();
      bas.alt.textContent = acik.length ? acik.length + " cihaz" : "Her şey kapalı";
      const yeni = acik.map(function (k) { return k.kimlik; }).join("|");
      if (yeni === imza) return;          // same list: leave the rows alone
      imza = yeni;
      bosalt(liste);
      odaListesi.forEach(function (oda) {
        const odadakiler = acik.filter(function (k) { return k.oda === oda.kimlik; });
        if (!odadakiler.length) return;
        liste.appendChild(el("div", "et", odaAdi(oda)));
        odadakiler.forEach(function (kart) {
          const satir = dugme("bag bagli");
          const rozet = el("i");
          rozet.appendChild(ikon(cihazSimgesi(kart.cihaz, eylemleri(kart))));
          ekle(satir, rozet, el("span", "", kart.cihaz.ad), el("em", "", gucVar(kart) ? "Kapat" : ""));
          satir.disabled = !gucVar(kart);
          satir.onclick = function () { eylemGonder(kart, "kapat", null, satir); };
          liste.appendChild(satir);
        });
      });
    };
    Object.keys(kartlar).forEach(function (kimlik) { izle(kartlar[kimlik], ciz, "yaprak"); });
    herkeseSor();      // other rooms are not polled continuously: ask once on open
  });
}
```

The section, appended in `bolumlerCiz` after the `BOLUMLER.forEach(...)`
loop and before the `if (!adet)` block:

```js
  if (adet) {
    const ev = el("section", "bolum");
    const evBas = el("div", "bolum-bas");
    evBas.appendChild(el("h2", "", "Ev"));
    const evIzgara = el("div", "izgara");
    evIzgara.appendChild(acikOzetKutusu());
    ekle(ev, evBas, evIzgara);
    kok.appendChild(ev);
  }
```

And the sheet kind added to the list in the first line of `modelKur`, so the
sheet closes when the cards it shows are rebuilt:

```js
["cihaz", "bagsiz", "odalar", "baglanti", "kamera", "acik"]
```

What this example shows that is easy to get wrong:

- Watchers in the tile use class `"oda"`, watchers in the sheet `"yaprak"`.
- Only the selected room is polled continuously. A whole-home view must
  call `herkeseSor()` when it opens, or it shows stale states for other
  rooms.
- The watcher runs on every poll. Rebuild rows only when the list changed
  (`imza`), or a row is replaced under the finger.
- Existing classes (`kutu cihaz genis`, `bag-liste`, `bag bagli`, `et`) made
  it match the page with no new CSS.
- A guest's page has no private devices in `kartlar`, so the view cannot
  leak them. It needs no access check of its own.

Check: the tile and the open sheet at both sizes. In the demo:
`--js "acikYapragi()"` opens the sheet for the screenshot.

## Previewing a device the demo does not have

The demo's fake home is in `ev/panel_demo.py`. Three things to know:

- `TANIMLAR` near the end of the file is the device table: one entry per
  device, `"id": (record, FakeClass)`.
- `_cihaz(ad, oda, tur, surucu_adi, kroki=None, **ek)` builds the record:
  name, room id, type, driver name, then any extra record field as a
  keyword. Rooms of the demo: `salon`, `mutfak`, `yatak`, `calisma`.
- The demo creates the class from the table itself. The driver name
  (`"sahte"`, fake) is only a label here, and the type may be any word:
  neither needs a change on the server. The real server also accepts any
  type, but there the driver name must be a registered driver (the
  `writing-device-drivers` skill), and the check script of the
  `adding-devices` skill prints a warning for a type it does not know.

Add a fake class anywhere above the line `def _cihaz(`, for example
directly under the class `SahteDemlik` (the tea maker):

```python
class SahtePriz(Surucu):
    """Temporary preview device: a smart plug that reports power."""

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._hal = {"acik": True, "guc_w": 42.5, "bugun_kwh": 3.2}
        self._hal.update(cihaz.get("_sahte_hal") or {})

    def ac(self):
        self._hal["acik"] = True

    def kapat(self):
        self._hal["acik"] = False

    def durum(self):
        return dict(self._hal)

    def saglik(self):
        pass
```

Every public method becomes an action of the device (`saglik`, the health
probe, is not listed); `durum()` returns the state the page reads. Name the state fields exactly as the real driver
does, or the panel code you write against the fake will not match the real
device.

Then add entries inside `TANIMLAR`, for example above the `"demlik"` entry.
The second one shows the same kind in another state: `_sahte_hal` (fake
state) is an extra record field that this class reads in its `__init__`. It
is a convention of the demo's fakes, not something the server applies.

```python
    "priz": (_cihaz("Ütü prizi", "mutfak", "priz", "sahte"), SahtePriz),
    "priz_2": (_cihaz("Kettle prizi", "mutfak", "priz", "sahte",
                      _sahte_hal={"acik": False, "guc_w": 0}), SahtePriz),
```

Restart the demo (Python code is not reloaded; only `panel.html` is). Check
and look, with the demo's port, `SKILL_DIR` and `WORK` as in SKILL.md:

```
curl -s http://127.0.0.1:8780/durum/priz
python3 SKILL_DIR/scripts/panel_shots.py --url http://127.0.0.1:8780/ --out WORK/shots --name plug --room mutfak --open priz
```

The first answers `{"tamam": true, "durum": {"acik": true, "guc_w": 42.5,
"bugun_kwh": 3.2}}`. Untouched, the panel gives the plug its plug icon as
the power switch, "43 W" under the name while it is on, and a sheet that
shows "43 W Güç" and "3.2 Bugun kwh": it knows `guc_w`, and shows a field
it does not know with the raw key and the raw number. Rungs 3 and 4 of job
4 turn the second into "3,2 kWh Bugün" in the sheet and "3,2 kWh" on the
tile.

To see a tile of the same type when the device is unreachable, add one
more entry with the demo's class `SahteKopuk` (every call fails):

```python
    "priz_3": (_cihaz("Bozuk priz", "mutfak", "priz", "sahte"), SahteKopuk),
```

Its tile must show the red ring and "Bağlantı yok" (no connection), never
your value, and the counter in the top bar goes up by one.

The fake is a preview aid. Take it out of `ev/panel_demo.py` before the
tests and before any commit (SKILL.md stage 6 has the check).
