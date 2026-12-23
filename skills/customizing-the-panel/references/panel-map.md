# Map of `ev/panel.html`

The panel is one self-contained file of about eleven thousand lines: no build
step, no framework, no external resource. `ev/sunucu.py` (the server) reads it
from disk on every request for `/`. This map names things by their section
comment or function name, never by line number, because line numbers move.

## Contents

- [Finding things](#finding-things)
- [File layout](#file-layout)
- [Static page skeleton](#static-page-skeleton)
- [Design tokens](#design-tokens)
- [Component classes](#component-classes)
- [Script sections](#script-sections)
- [Load, poll, redraw](#load-poll-redraw)
- [Cards and watchers](#cards-and-watchers)
- [Requests and actions](#requests-and-actions)
- [Room screen: sections and tile choice](#room-screen-sections-and-tile-choice)
- [Detail sheets](#detail-sheets)
- [Unknown device type: generic tile and generic sheet](#unknown-device-type-generic-tile-and-generic-sheet)
- [Icons](#icons)
- [Rooms and the floor plan](#rooms-and-the-floor-plan)
- [Routines strip and editor](#routines-strip-and-editor)
- [Access levels and closed screens](#access-levels-and-closed-screens)
- [Embedded mode and the app bridge](#embedded-mode-and-the-app-bridge)
- [Server-side pieces that shape the page](#server-side-pieces-that-shape-the-page)

## Finding things

```
grep -n '^/\* ---\|^// ---' ev/panel.html          # every CSS and JS section
grep -n '^function cihazKutusu' ev/panel.html      # one function
grep -n '^const BOLUMLER' ev/panel.html            # one table
```

Functions are declared at the top level as `function name(...) {` and end
with a `}` in column 0. Keep that shape: several tests cut a function body
out of the file with a regular expression that depends on it.

## File layout

| Part | Holds |
|---|---|
| `<head>` | viewport, two `theme-color` metas (dark, light), manifest and icon links, title `Ev` (home), and a five-line script that adds class `gomulu` (embedded) to `<html>` before first paint when the URL has `?gomulu=1` |
| `<style>` | all CSS. Starts with the token block `:root{...}`, then sections marked `/* ---------- name ---------- */` |
| `<body>` | a fixed skeleton of empty containers (below) |
| `<script>` | all behaviour, `"use strict"`, sections marked `// --- name ---`. Everything is a top-level function, `const` or `let`, so it can be called from the browser's developer tools |

## Static page skeleton

Every container is filled by script. Ids the script and the app rely on:

| Id | Role | Filled by |
|---|---|---|
| `ev-serit` | banner when the server is away from the home network | `evAgiCiz` |
| `uyg` | the page column | static |
| `odalar` | room tabs, "all rooms" button, admin slot, connection counter | `odalarCiz` |
| `bas` | room title and room summary | `basCiz` |
| `sahne`, `sahne-ic` | floor plan of the selected room | `sahneCiz`, `krokiKur` |
| `rutinler` | routine strip | `rutinleriCiz` |
| `uyari` | load warning line | `uyariCiz` |
| `bolumler` | the sections of tiles | `bolumlerCiz` |
| `alt-not` | footer note (name of an allowed device) | `erisimOku` |
| `serit` | sticky strip that appears on scroll | `seritGuncelle` |
| `perde`, `yaprak` | backdrop and bottom sheet (detail view) | `yaprakAc` |
| `bildirim` | toast with optional undo | `bildir` |
| `kapali` | full-page "closed" screen | `kapaliGoster` |

The app decides that the page is ready by reading `#odalar` (has children)
and `#kapali` (not hidden). Do not rename or remove those two ids.

## Design tokens

All colours, type sizes, spacing and radii are CSS custom properties in the
first `:root{...}` block (dark, the main theme). The light theme overrides the
colour tokens in `@media (prefers-color-scheme:light){ :root:not(.gomulu){...} }`.
Embedded mode is always dark.

| Family | Tokens | Notes |
|---|---|---|
| Surfaces | `--zemin` (page), `--yuzey` (tile, sheet), `--yuzey-2` (raised control), `--oluk` (groove) | |
| Ink | `--murekkep` (text), `--murekkep-2` (secondary text), `--cizgi` (hairline) | |
| Accent | `--vurgu`, `--vurgu-ustu` (text on accent) | paper white in dark (the same value as `--murekkep`), near black in light. Used by the selected room tab, pressed pills, primary buttons, flat slider fill, focus and highlight rings |
| On state | `--acik`, `--acik-ustu` | green: the icon circle of a device that is on, switches |
| Problem | `--ulasilamaz`, `--ulasilamaz-zemin`, `--ulasilamaz-cizgi`, `--uyari` | unreachable (salmon), warning (amber) |
| Air-conditioner modes | `--isitma`, `--sogutma`, `--nem`, `--notr`, each with `-ustu`, `-isilti`, `-iz` | not in the first block: a second `:root{` under the CSS section `klima` |
| Derived copies of `--yuzey` | `--kutu-ortu-1`, `--kutu-ortu-2`, `--kutu-ortu-tum`, `--tutamak-golge`, `--ortu` | the same RGB as `--yuzey` with an alpha. Change them with `--yuzey` |
| Derived copy of `--zemin` | `--bildirim-dugme` | same RGB as `--zemin` with an alpha |
| Other fills | `--yuzey-dolgu`, `--perde`, `--perde-genis`, `--isik-ustu`, `--hale-guc` | |
| Floor plan | `--k1` to `--k5` (tones from floor to ink), `--l1` to `--l5`, `--ks1`, `--ks2`, `--k-yuz`, `--k-kenar`, `--tv-isigi` | the server sends tone numbers, these give them colour |
| Coffee machine only | `--krema...`, `--seramik...`, `--tabak...`, `--cam...`, `--dolum`, `--cikis...`, `--buhar` and neighbours | used only by the coffee sheet |
| Fonts | `--yazi` (body), `--yazi-baslik` (headings, rounded) | system fonts only |
| Type scale | `--t-xs` 12px, `--t-s` 13px, `--t-m` 15px, `--t-l` 17px, `--t-xl` 22px, `--t-xxl` 34px | |
| Spacing | `--b1` 4px, `--b2` 8px, `--b3` 12px, `--b4` 16px, `--b5` 24px, `--b6` 32px | |
| Radii | `--r1` 10px, `--r2` 16px, `--r3` 22px, `--r4` 30px, `--r-tam` (pill) | |
| Safe areas | `--sg-ust`, `--sg-sag`, `--sg-alt`, `--sg-sol` | the only `env()` uses; zero when embedded |
| App overlay | `--gomulu-alt` | height of what the app floats over the page bottom; the app sets it |

The same page colour also lives outside the token block: the two
`theme-color` metas in `<head>`, `MANIFEST` in `ev/sunucu.py`
(`background_color`, `theme_color`), and `Grafit.zemin` in
`ios/Haaland/Haaland/Grafit.swift` (painted under the embedded page).

Lamp colours are not tokens. Script computes them from the lamp's state
(section `// --- renk ---`), because CSS colour mixing is avoided for old
iOS Safari. `isikRengi(durum)` is the one place that decides the colour: a
`renk` hex goes through `ekranRengi`, a `renk_sicakligi` in Kelvin through
`kelvinRengi`, a lamp with neither gets `ILIK_K`. `isikRenkleriYaz` writes
the result to an element as `--lr` and its alpha copies. The orange of a
screen full of lit tiles is this, not a token.
[jobs.md, job 1](jobs.md#what-colours-what) lists what colours what.

## Component classes

Reuse these before writing new CSS.

| Class | What it is |
|---|---|
| `.uyg` | page column; `max-width:560px` on a phone |
| `.bolum`, `.bolum-bas`, `.izgara` | a section, its heading row, its two-column tile grid |
| `.kutu` | a tile: `min-height:96px`, grid areas icon, value, name. Modifiers: `isik` (light), `cihaz` (device), `genis` (two columns wide), `tum` (the "all lights" tile), `acik` (on), `kopuk` (disconnected), `soluk` (dimmed), `bekliyor` (waiting), `tahmini` (showing a cached value), `bagsiz` (not controllable) |
| `.k-ikon`, `.k-deger`, `.buyuk-deger`, `.k-ad` | tile icon slot (a `button` when it is the switch), value slot, large value, name with a second line |
| `.yuv-dugme` | round icon button |
| `.hap`, `.haplar` | pill button, pill row |
| `.ikili` | segmented control |
| `.buyuk-eylem` (`.ana`, `.tehlike`) | full-width action button: primary, destructive |
| `.anahtar` | on/off switch |
| `.kay` | slider (built from `div`s; there is no `input type="range"`) |
| `.ton` | colour tone swatches |
| `.perde`, `.yaprak` | backdrop, sheet |
| `.y-bas`, `.y-guc`, `.y-uyari`, `.y-not` | sheet header, its power button, warning row, small note |
| `.grup`, `.et` | a block inside a sheet, its small label |
| `.olcumler` | read-only measurements row |
| `.bag-liste`, `.bag` | list of rows with an icon badge, a name and a trailing word |
| `.giris` | text input |
| `.bildirim` | toast |

Touch targets are at least 44 px. Breakpoints: `@media (min-width:1000px)` is
the wide layout (routines left, tiles middle, floor plan right). When
embedded, a middle layout applies from 860 px, and every rule of it is under
`:root.gomulu`. Script mirrors this in the constant `GENIS`.

## Script sections

In file order. `grep -n '^// ---' ev/panel.html` prints the current list.

| Section comment starts with | Holds |
|---|---|
| (top) | constants, globals `kartlar`, `odaListesi`, `rutinBilgisi`, `seciliOda`; helpers `$`, `el`, `dugme`, `ekle`, `bosalt`, `buyukBas`, `sayiMi`, `sinirla`, `yuzde`, `derece`, `watt` |
| `ikonlar` | icon table `IK`, `ikon`, `ikonDegistir`, `TUR_IKONU`, `SECENEK_IKONU`, `cihazSimgesi` |
| `ev agi, erisim duzeyi, kapali ekran` | home-network banner, `kapaliGoster`, `erisimOku` |
| `tasima` | `iste` (the request helper), `okunurHata`, `hataMetni`, `uyariCiz` |
| `renk`, `ton eylemleri` | colour maths for lamps |
| `cihaz modeli` | `kartKur`, `eylemleri`, `gucVar`, `durumu`, `durumUygula`, `izle`, `yokla` |
| `son bilinen durumlar` | local cache of last states |
| `saglik` | `/saglik` polling, `baglanti(kart)` |
| `zaman yazilari` | "2 minutes ago" texts, `saatYaz` |
| `"Cihazlari kontrol et"` | the repair round (`/onar`) |
| `eylem gonderme` | `cihazaGonder`, `cokluGonder`, `eylemGonder` |
| `dokunus hissi` | `dokunus` (haptics through the app) |
| `bildirim` | `bildir`, `hataGoster` |
| `isiklar`, `kaydirici`, `hedef`, `grup` | light summary, slider gesture, single device or group target |
| `kutucuklar` | `kutuKur`, `kutuAdi`, `isikKutusu`, `cihazKutusu`, `BOLUMLER`, `bolumBul` |
| `yaprak`, `yapragi asagi cekip kapatma` | `yaprakAc`, `yaprakBasi`, `uyariSatiri`, `yaprakKapat`, `cihazAc`, pull-down-to-close |
| `isik yapragi` | light sheet |
| `genel denetimler` | `denetimKur`, `denetimleriKur`: controls drawn from the server's hints |
| `ozel yerlesimler`, `televizyon yapragi` | remote-control blocks, TV sheet |
| `genel cihaz yapragi` | `cihazYapragi`, `OLCUM`, `olcumBlogu` |
| `klima`, `supurge`, `kahve makinesi`, `kamera` | air conditioner, robot vacuum, coffee machine, camera: tile and sheet each. The sections that follow one of them with a general name (`yaprak`, `kutucuk`, `oda kutucugu`, `secim`, `bakim ve sayaclar`, ...) belong to that device |
| `cihaz izinleri` | allow-list sheet, admin only |
| `bagli olmayan`, `baglanti yapragi` | unreachable-device sheet, connection sheet |
| `rutin listesi ve duzenleyici` | `rutinlerYapragi`, `rutinDuzenle` |
| `kroki` | floor-plan drawing |
| `odalar`, `odayi yana kaydirip degistirme` | room tabs, swipe between rooms |
| `sahne` | floor plan as part of the room screen, sticky strip |
| `oda ekrani` | `bolumlerCiz`, `odaCiz` |
| `odalar yapragi`, `rutinler` | all-rooms sheet, routine strip and run result |
| `sayfa` | `modelKur`, `yukle`, visibility and resize listeners, the first `yukle()` |

## Load, poll, redraw

`yukle()` runs at page start, when the tab becomes visible again, and after a
routine is saved. It does not run on a timer. A change in `ev/cihazlar.json`
therefore shows in an open panel only after a reload or after leaving and
returning to the tab.

1. In parallel: `GET /cihazlar`, `/rutinler`, `/odalar`, `/surum`, `/erisim`.
2. For each room whose `/odalar` entry says `kroki: true`: `GET /kroki/<room>`.
3. `degistiMi` compares the answer with the last one. Only if the device or
   room list changed, `modelKur` rebuilds the cards and `odaCiz` redraws the
   room (`odalarCiz`, `basCiz`, `sahneCiz`, `bolumlerCiz`, `rutinleriCiz`).
4. `onbellekUygula` shows last known states from `localStorage` key
   `ev.durumlar` as "estimated" until fresh ones arrive.
5. `/onar` and `/saglik` are read, then every device is asked once
   (`herkeseSor`), then continuous polling starts (`hepsiniYokla`).

Polling: only devices of the selected room are polled continuously, each at
its own interval (`panel.yoklama_sn` from the server, default 8 seconds,
minimum 3). Other rooms were asked once at load. `/saglik` is read every 30
seconds. Polling stops while the tab is hidden.

Self-update: `/surum` returns a fingerprint of `panel.html`. When it differs
from the one seen at load, the page reloads itself (at the next visibility
change or load with no sheet open). Edits therefore reach open panels without
anyone clearing a cache.

Other `localStorage` keys: `ev.oda` (last selected room), `ev.ipucu` (the
swipe hint was dismissed).

## Cards and watchers

`kartlar[id]` is one card per device, built by `kartKur`. Useful fields:
`kimlik` (id), `cihaz` (the `/cihazlar` entry: `ad`, `oda`, `tur`,
`eylemler`, `panel`, optional `simge`, `ozel`), `oda` (room id), `sonDurum`
(last state), `tahmini` (state is from cache), `kamera`.

| Helper | Use |
|---|---|
| `eylemleri(kart)` | object keyed by action name with the server's drawing hint; `eylemleri(kart).ses` is truthy when the device has a `ses` action |
| `gucVar(kart)` | has both `ac` (on) and `kapat` (off) |
| `durumu(kart)` | current state object (never null) |
| `baglanti(kart)` | `{yok, tur, kisa, ...}`: whether the device is unreachable and a short text for it |
| `izle(kart, fn, sinif)` | register a watcher; `fn(state, problem, kart)` runs now and on every change |
| `eylemGonder(kart, ad, deger, dugme)` | send an action with optimistic update, toast on error, refresh after |

The page never rebuilds on a state change. Tiles, the open sheet, the floor
plan and the header are watchers that update in place. The third argument of
`izle` decides the watcher's lifetime: `"oda"` watchers are dropped when the
room is redrawn, `"yaprak"` watchers when the sheet closes. A watcher
registered with the wrong class leaks or dies early.

An exception thrown inside a watcher is caught, so that one broken part
cannot take the page down: the tile stays empty or stops changing, and the
error is written to the browser console. The same holds for a tile
function that throws inside `bolumlerCiz` (a plain fallback tile is drawn
instead). The screenshot helper prints both as
`PROBLEM: console.error: ...` with the function name and line.

## Requests and actions

`iste(yol, {post, govde, zamanAsimiMs})` is the only request helper. It
resolves to `{tamam, kod, veri}` and never throws; `kod` 0 means the network
failed. A `GET` answered with 403 and a `hata` text switches the whole page
to the closed screen. Paths are literal strings starting with `/`.

| Call | Request |
|---|---|
| `cihazaGonder(kart, ad, deger)` | `POST /eylem/<id>/<action>` with body `{"deger": value}` when a value is given |
| `eylemGonder(hedef, ad, deger, dugme)` | the same for one device or a group, plus optimistic state, error toast, re-poll after 450 ms and 3 s |
| `rutinCalistir` | `POST /rutin/<id>` |
| `rutinDuzenle` | `POST /rutinler`, `/rutinler/<id>`, `/rutinler/<id>/sil` |
| `yokla(kart)` | `GET /durum/<id>` |

Feedback helpers: `bildir(metin, {hata, geri})` shows a toast (with an undo
callback when `geri` is given), `hataGoster` formats a failed answer,
`dokunus("hafif" | "tut" | "ates" | "basari" | "hata")` asks the app for a
haptic tap and does nothing in a browser.

Server texts the page recognises by pattern (do not translate one side
only): `EVDE_DEGIL` (must match the server's `EVDE_DEGIL` sentence),
the patterns in `okunurHata`, and the vacuum and coffee state patterns in
their own sections.

## Room screen: sections and tile choice

`bolumlerCiz(oda)` draws the tiles of one room.

Sections come from `BOLUMLER`, a list of `[key, title]` pairs: `isik`
(lights), `sesgor` (sound and picture), `hava` (air), `kamera`, `diger`
(other). `bolumBul(tur, e)` puts a device in a section from its `tur` (type)
and its actions. Empty sections are not drawn. Inside a section, tiles follow
the room's device order from `/odalar`, which is the order of the records in
`ev/cihazlar.json`.

Which tile a device gets, in this order:

| Condition | Tile function |
|---|---|
| `tur` is `kamera` | `kameraKutusu`, only when the camera summary is available |
| `tur` is `isik` | `isikKutusu` (also used for the "Tüm ışıklar", all lights, group when a room has more than one light) |
| `supurgeMi(kart)`: `tur` `supurge` and actions `supur`, `duraklat` | `supurgeKutusu` |
| `klimaMi(kart)`: `tur` `klima`, a degree slider, `mod`, `fan_hizi`, `ac`, `kapat` | `klimaKutusu` |
| `kahveMi(kart)`: `tur` `kahve` and actions `icecek`, `favori` | `kahveKutusu` |
| anything else | `cihazKutusu`, the generic tile |

A special tile needs both the type and the actions. A device of type `klima`
whose driver lacks `fan_hizi` gets the generic tile. If a tile function
throws, the device gets a plain tile that says "Bu kutucuk çizilemedi" (this
tile could not be drawn) and the rest of the page still works. A device with
`ozel: true` (private) gets a small lock badge.

Devices that appear on the floor plan but not in the registry get
`bagsizKutusu`: visible, not controllable.

## Detail sheets

A tap on a tile (outside its switch) calls `cihazAc(hedef)`, which picks the
sheet in this order: group of lights `isikYapragi`; camera `kameraYapragi`;
`supurgeMi` `supurgeYapragi`; `klimaMi` `klimaYapragi`; unreachable device
`kopukYapragi`; `tvMi` (type `tv` with `ses_arti`, `ses_eksi`, `uygulama`)
`tvYapragi`; type `isik` `isikYapragi`; `kahveMi` `kahveYapragi`; otherwise
`cihazYapragi`, the generic sheet.

Every sheet is built the same way:

```js
yaprakAc("cihaz", function (y, kayit) {
  const bas = yaprakBasi({baslik: "Title"});      // also: alt, guc, geri, sag
  ekle(y, bas.kok, uyariSatiri(kayit), /* blocks */);
  // watchers registered here use class "yaprak"
});
```

The first argument is the sheet's kind. `modelKur` closes an open sheet whose
kind is in its list (`cihaz`, `bagsiz`, `odalar`, `baglanti`, `kamera`) when
the device list changes, because the cards it shows are about to be rebuilt.
A new sheet that shows cards must add its kind to that list.

## Unknown device type: generic tile and generic sheet

A type the panel has never heard of needs no panel change. The demo has one:
device `demlik` (a tea maker) in room `mutfak` (kitchen), with every control
type. Look at it before writing any tile code.

Generic tile `cihazKutusu`, decided by what the device can do:

| The device has | The tile shows |
|---|---|
| `ac` and `kapat` | the icon is the on/off switch |
| a `ses` (volume) range, power, and step actions `ses_kis`, `ses_yukselt` | a wide tile with minus and plus |
| a `ses` range without power | a tile that is a slider |
| a degree range (unit contains `°`) | the target temperature as the value |
| `hava_kalitesi` (air quality) in its state | a coloured dot as the value, a phrase as the second line |
| `uygulama` (app) in its state, while on | the app name as the second line |
| `guc_w` or `watts` (power) in its state, while on | the power as the second line: "43 W" |
| anything else in its state | nothing on the tile; it appears in the sheet |

The tile draws in its inner function `ciz`, registered as a watcher. Two
chains in it are the places to extend: the second line is the `if / else
if` chain between `let alt = "";` and `ad.alt.textContent = alt;` (its first
branch is the "unreachable" text), and the value slot is the chain after
`let yuva = null;`. [jobs.md, job
4](jobs.md#job-4-a-new-device-type-or-a-new-state-field) rung 4 shows a
branch for each.

Generic sheet `cihazYapragi`: header with power, then blocks `calanBlogu`
(now playing), `havaBlogu`, `olcumBlogu`, `dereceBlogu`, `sesBlogu`, then one
control per action from `denetimleriKur`. `denetimKur` chooses the control
from the hint's `tip`:

| `tip` | Control |
|---|---|
| `dugme` | pill button |
| `aralik` | five steps or fewer: segmented control; more: horizontal slider; with `oneriler` (suggestions): pills plus an "Özel" (custom) slider |
| `secenek` | values exactly `ac` and `kapat`: a switch; known mode values: icon buttons; otherwise a segmented control if it fits, else pills |
| `metin` | pills from `oneriler` plus a "Başka…" (other) text box, or only a text box |
| `renk` | tone swatches (`tonDenetimi`) |
| `durum` | not drawn |

`olcumBlogu` shows state fields that no control consumed, as read-only
values. Their labels and formats come from the table `OLCUM` (for example
`sicaklik` is shown as "Sıcaklık" with one decimal and a degree sign, `guc_w`
and `watts` as "Güç" in watts). A field
not in `OLCUM` is shown with its key as the label (`su_seviyesi` becomes
"Su seviyesi") and its raw value; a boolean is shown as "Açık" (on) or
"Kapalı" (off). Lists and objects are skipped. Fields in `OLCUM_DISI` are
never shown there.

The hints themselves (`etiket` label, `tip`, `oneriler`, `birim` unit,
`durum_alani`, `grup`, `sira`, `yalniz_mod`) come from the server:
`ev/panel_bilgi.py` and the driver's `EYLEM_BILGI`. The key table is in the
`writing-device-drivers` skill.

## Icons

`IK` maps an icon name to an SVG path string on a 24-unit grid, drawn with a
1.75 stroke, round caps, no fill. Later sections extend it with
`Object.assign(IK, {...})`. `ikon(name)` returns the element.

Device icon, `cihazSimgesi(c, e)`: the server's `simge` field if present
(record field, model or driver default from `ev/panel_bilgi.py`), else
`TUR_IKONU[tur]`, else a soundbar if the device has a `ses` action, else the
generic `cihaz` icon. Every name the server may send (`SIMGELER` in
`ev/panel_bilgi.py`) must exist in `IK`; a test checks it.

Other hint tables: `SECENEK_IKONU` (mode value to icon), `ODA_IKONU` and
`RUTIN_IKONU` (patterns on room and routine names).

## Rooms and the floor plan

Rooms come from `GET /odalar`: `kimlik` (id), `ad` (display name), `simge`
(icon name, optional), `sira` (order), `kroki` (has a floor plan), `cihazlar`
(device ids). The server builds the list from the `oda` field of the device
records and takes names, icons and order from `ev/odalar.json`.

`odaAdi(oda)` gives the display name, `odaIkonu` the icon (the `simge` field,
else a guess from the name through `ODA_IKONU`). `odaSec(id)` switches rooms.
`odalarCiz` draws the tab bar; `odalarYapragi` is the all-rooms sheet.

The floor plan is display plus direct control. There is no floor-plan editor
in the panel: plans are files, made with the `drawing-floor-plans` skill.
`GET /kroki/<room>` returns a sanitised drawing as a tree of allowed SVG tags
with tone numbers instead of colours, plus device positions. `krokiKur`
rebuilds it through a second allow list (`SVG_ETIKETLERI`,
`SVG_OZELLIKLERI`), and lays HTML buttons over it (`krokiDugmesi`): a tap on
a lamp toggles it, a tap on another device opens its sheet. `sahneCiz` puts
the plan into the room screen and `seritGuncelle` handles the sticky strip.

## Routines strip and editor

`rutinleriCiz` draws the strip (`#rutinler`); `rutinSirasi` puts routines
that touch the selected room first. A tap runs `rutinCalistir`, which posts
and then opens `rutinSonucYapragi` with the per-step result. The last button
opens `rutinlerYapragi` (the list), from which `rutinDuzenle` opens the
editor for a new or existing routine. The editor offers, per step, the
devices and the actions whose hint does not say `rutin: false`, and draws the
value picker (`degerSecici`) from the same hints as the device sheet. What a
routine may contain is defined by the server (`ev/rutin.py`); see the
`adding-devices` skill.

## Access levels and closed screens

The server decides the level from the connection, never from a header the
page sends. `GET /erisim` tells the page: `{duzey, ad, kilit}`.

| Level | Who | What the page gets |
|---|---|---|
| `yonetici` (admin) | the server machine itself | everything, plus the lock button in the tab bar that opens `erisimYapragi` (allow list) |
| `izinli` (allowed) | a device on the allow list | everything except the allow-list sheet; footer shows its registered name |
| `ev_halki` (household) | an allow-list entry marked as household | like a guest for private devices; may use voice chat; passes the lock |
| `misafir` (guest) | everyone else | devices marked `ozel: true` do not exist for them: absent from `/cihazlar`, their routes answer 404, routines that touch them are hidden |

The page does not hide things from guests itself. The server filters, and the
page draws what it receives. Never add a client-side "if guest, hide" as a
security measure.

Closed states:

- Lock mode (`EV_ERISIM_KILIT=1`): a guest who requests `/` gets the server's
  own small static page (`KILIT_SAYFASI` in `ev/sunucu.py`), not the panel.
  It is unstyled, white, Turkish.
- The server is away from the home network and the client is not the server
  machine: API calls answer 403 and `kapaliGoster` covers the page (`#kapali`).
- The server machine itself in that state sees the panel with the banner
  `#ev-serit`.

Who is on the allow list, lock mode and exposure are the subject of the
`setting-up-haaland` skill.

## Embedded mode and the app bridge

The iPhone and Mac app loads `/?gomulu=1` in a web view. The contract:

| Piece | Where |
|---|---|
| Class `gomulu` on `<html>`, set before first paint | script in `<head>`; `GOMULU` in the main script |
| Always dark, safe-area tokens zero | `:root.gomulu`, `:root:not(.gomulu)` on the light block |
| `--gomulu-alt` | the app sets it to the height of its floating controls; the page column adds it as bottom padding |
| Middle layout from 860 px | CSS section `gomulu orta duzen`, constant `GENIS` |
| `window.panelVurgula(id or list)` | defined only when embedded; the app calls it to highlight devices a voice command changed |
| `window.webkit.messageHandlers.dokunus` | `dokunus(kind)` posts to it; the app maps each kind to a haptic |
| Ready check | the app reads `#odalar` child count and `#kapali` |

App side: `ios/Haaland/Haaland/PanelGorunumu.swift`. The loading and
unreachable screens are the app's own; the panel does not draw them when
embedded.

## Server-side pieces that shape the page

| File | What it decides |
|---|---|
| `ev/sunucu.py` | routes, `SAYFA_CSP` (the Content-Security-Policy sent with the page: no external source, inline style and script only, images from the server or `data:`), `MANIFEST`, `KILIT_SAYFASI`, `_oda_adlari` (reads `ev/odalar.json` on every request) |
| `ev/panel_bilgi.py` | default label and control type for each standard action name, poll interval, icon names (`SIMGELER`, `SIMGE_MODEL`, `SIMGE_SURUCU`) |
| `ev/suruculer/*.py` | a driver's `EYLEM_BILGI` overrides the defaults for its own actions |
| `ev/panel_demo.py` | the preview server with fake devices: the table `TANIMLAR`, the record builder `_cihaz`, one `Sahte...` (fake) class per device kind |
| `ev/kroki.py` | floor-plan sanitising |
