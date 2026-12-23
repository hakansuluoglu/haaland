# How a driver surfaces in the API, the panel, routines and voice

Nothing outside the driver needs to change for a new device to be usable.
The server derives the device's API and its panel view from the driver object
and the registry record. This file says how, and where the fixed parts are.

## Contents

- [HTTP API](#http-api)
- [Device types (`tur`)](#device-types-tur)
- [How actions become controls (`EYLEM_BILGI`)](#how-actions-become-controls-eylem_bilgi)
- [Icons](#icons)
- [Routines](#routines)
- [Voice](#voice)
- [Phone and Mac app](#phone-and-mac-app)

## HTTP API

`<id>` is the device's key in `ev/cihazlar.json`.

| Request | Answer |
|---|---|
| `GET /cihazlar` | Every device: `ad`, `oda`, `tur`, `surucu`, `takma_adlar`, `eylemler` (the action list) and `panel` (drawing hints and poll interval). Addresses, tokens and other record fields are never included. |
| `GET /durum/<id>` | `{"tamam": true, "durum": {...}}`, the driver's `durum()`. Cached for half the poll interval. 502 with `{"hata": "..."}` when the driver raises. |
| `POST /eylem/<id>/<action>` | Runs one action. Body is optional: `{"deger": 40}`. Answer `{"tamam": true}`, plus `"sonuc"` when the method returned a value. Clears the status cache for the device. |
| `GET /saglik` | Per device: `durum` (`bekliyor`, `tamam`, `sallantida`, `kopuk`, `kapali`, `yanlis_cihaz`, `ag_yok`), `ulasiliyor` (reachable), `hata_ozeti` (short reason), last success time. `kapali` (off) appears only for a quiet driver; see contract.md. |
| `GET /menu/<id>` | The driver's `menu()`; 404 when it has none. |

Status codes for an action: 200 done; 400 bad body, or the action needs a
value and none was sent; 403 action limited to the home LAN; 404 unknown
device or action; 502 the driver raised; 503 the server is not on the home
network and the device is local.

Example with the template driver (`assets/ornek_priz.py`), server on port 8790:

```bash
curl -s http://127.0.0.1:8790/durum/utu_prizi
# {"tamam": true, "durum": {"acik": false, "guc_w": 0.0, "led": 40}}
curl -s -X POST http://127.0.0.1:8790/eylem/utu_prizi/ac
# {"tamam": true}
curl -s -X POST -H 'Content-Type: application/json' -d '{"deger": 70}' \
  http://127.0.0.1:8790/eylem/utu_prizi/led
# {"tamam": true}
curl -s -X POST -d '{"deger": "abc"}' http://127.0.0.1:8790/eylem/utu_prizi/led
# {"hata": "led sayi olmali (gelen: 'abc')"}        HTTP 502
curl -s -X POST http://127.0.0.1:8790/eylem/utu_prizi/led
# {"hata": "'led' bir değer ister"}                 HTTP 400
```

`GET /cihazlar` for that device contains:

```json
"eylemler": [
  {"ad": "ac", "deger": false, "not": ""},
  {"ad": "durum", "deger": false, "not": ""},
  {"ad": "kapat", "deger": false, "not": ""},
  {"ad": "led", "deger": true, "not": "Gösterge ışığının parlaklığı: 0-100."}
],
"panel": {"yoklama_sn": 8, "eylemler": {
  "ac":    {"etiket": "Aç", "tip": "dugme", "grup": "guc", "sira": 10},
  "kapat": {"etiket": "Kapat", "tip": "dugme", "grup": "guc", "sira": 20},
  "durum": {"etiket": "Durum", "tip": "durum", "grup": "ana", "sira": 30},
  "led":   {"etiket": "LED parlaklığı", "tip": "aralik", "grup": "diger",
            "sira": 500, "en_az": 0, "en_cok": 100, "birim": "%"}}}
```

## Device types (`tur`)

`tur` is free text in the registry record. The panel (`ev/panel.html`) has a
special view for a few values, and only when the driver also offers the
actions that view needs. Everything else gets the generic view.

| `tur` | Special view needs | Otherwise |
|---|---|---|
| `isik` (light) | nothing more; the view draws a brightness slider, white-tone presets and a colour palette for whichever of `parlaklik`, `renk_sicakligi` and `renk` the driver has | always the light view |
| `tv` | actions `ses_arti`, `ses_eksi`, `uygulama` (the webOS driver's touchpad view) | generic view |
| `klima` (air conditioner) | `ac`, `kapat`, `mod`, `fan_hizi` and one degree slider (an action with `tip: "aralik"` and a `birim` containing `°`) | generic view |
| `supurge` (robot vacuum) | `supur`, `duraklat` | generic view |
| `kahve` (coffee machine) | `icecek`, `favori` | generic view |
| `kamera` | not drawn from the registry at all. One camera per home, served by the camera gateway in `ev/kamera.py`, which is built around the `xiaomi_kamera` driver. A second camera driver is out of scope for this skill. | no tile |
| anything else (`priz`, `sensor`, `diger`, ...) | | generic view |

The generic view is built only from the action list and the status:

- Tile: the icon is an on/off switch when the driver has both `ac` and
  `kapat`. A `ses` slider turns the tile into a volume tile. A degree slider
  shows the target temperature. `hava_kalitesi` in the status shows air
  quality.
- Detail sheet: power button, then one control per action, then the remaining
  status fields as labelled values.

Looked at in a rehearsal (screenshots of a trial server with a fake
device):

- The plug template with `"tur": "priz"`: a tile under "Diğer cihazlar" with
  the plug icon and "13 W" under the name while on (`guc_w` 12.5, rounded);
  the sheet shows the power button, "13 W" labelled "Güç" and a slider
  "LED parlaklığı 40 %".
- The bulb template with `"tur": "isik"`: a tile under "Işıklar" with a
  brightness slider in it; the sheet shows the brightness slider, three
  "Beyaz tonu" (white tone) presets, eight "Renk" (colour) presets and
  "Başka renk" (another colour). With `renk` deleted from the driver the
  colour presets are gone and the button reads "Başka ton".

The demo carries one device of an unknown type with every control type, a tea
maker (`demlik`, class `SahteDemlik` in `ev/panel_demo.py`). Start the demo
and open it to see what the generic view does with each control.

Which section of a room a tile lands in:

| Section | Rule |
|---|---|
| Işıklar (lights) | `tur` is `isik` |
| Ses ve görüntü (sound and picture) | `tur` is `tv`, `ses` or `oyun`, or the driver has a `ses` action (not for `supurge`) |
| Hava (air) | `tur` is `klima` or `temizleyici`, or the driver has a degree slider |
| Diğer cihazlar (other devices) | everything else, and `supurge` |

## How actions become controls (`EYLEM_BILGI`)

`ev/panel_bilgi.py` turns each action into a drawing hint. Order of
precedence: a generic default, then the table entry for a standard action
name, then the driver's own `EYLEM_BILGI` entry (field by field).

Generic default for a name the table does not know: a button when the method
takes no value, a free-text box when it does, labelled with the action name
(`fan_hizi` becomes "Fan hizi").

```python
class NameSurucu(Surucu):
    EYLEM_BILGI = {
        "led": {"etiket": "LED parlaklığı", "tip": "aralik",
                "en_az": 0, "en_cok": 100, "birim": "%"},
        "mod": {"tip": "secenek", "oneriler": [("Otomatik", "otomatik"),
                                               ("Uyku", "uyku")]},
    }
```

| Key | Meaning |
|---|---|
| `etiket` | Label on the control. Turkish, like the rest of the panel. |
| `tip` | `dugme` button without value; `aralik` slider (`en_az`, `en_cok`, optional `adim`, `birim`); `renk` colour picker, value `"#rrggbb"`; `metin` text box (plus quick buttons if `oneriler` is given); `secenek` only the `oneriler` buttons; `durum` not a control (the status reader). |
| `oneriler` | Choices: `["Netflix"]`, or pairs `("label", value)`. A `secenek` whose two values are exactly `ac` and `kapat` is drawn as one switch. |
| `durum_alani` | Which status field the control shows. Default: the action's own name. |
| `grup` | `guc` (power row), `ana` (default), `diger` (sorted after the main controls). |
| `sira` | Order inside the sheet, smaller first. Unknown actions get 500. |
| `rutin` | `False`: only on the device sheet; not offered as a routine step and hidden from the voice chat tool. |
| `yalniz_mod` | The setting applies only in this mode (value of the `mod` status field); the sheet shows it only then. |

Match the control type to the method: a method without a parameter is a
`dugme`; a method with a parameter is anything else. `scripts/check_driver.py`
prints the resulting table and flags mismatches.

## Icons

The tile icon is chosen in this order: the record's `simge` field, the model
(`SIMGE_MODEL`), the driver (`SIMGE_SURUCU`), the type, a speaker for a
driver with a `ses` action, then a generic device icon (`cihaz`).
Icon names the panel can draw (`panel_bilgi.SIMGELER`): `abajur`, `ampul`,
`cihaz`, `iris`, `kahve_makinesi`, `kamera_ic`, `klima`, `lambader`,
`masalamba`, `oyun`, `priz`, `soundbar`, `supurge`, `temizleyici`,
`temizleyici_kompakt`, `temizleyici_kule`, `tv`.

Types with a default icon: `isik`, `tv`, `ses`, `soundbar`, `oyun`, `klima`,
`temizleyici`, `supurge`, `kahve`, `kamera`, `priz`. To give every device of a new
driver one of the existing icons, add `"name": "icon"` to `SIMGE_SURUCU` in
`ev/panel_bilgi.py`. Drawing a new icon is panel work: see the
customizing-the-panel skill.

## Routines

Every listed action can be a routine step (`ev/rutinler.json`, or the panel's
routine editor) unless its hint says `"rutin": False` or the driver lists it
in `YALNIZ_EV_AGINDAN`. The server also accepts a "switch off in N minutes"
timer for any device whose driver implements `kapat`
(`POST /kapanma/<id>` with `{"dakika": N}`); the panel offers that timer only
on the air-conditioner sheet.

## Voice

Two paths, both optional (the voice add-on must be installed):

- The rule-based Turkish grammar (`ev/komut_ev.py`) is fixed. For any device,
  whatever its type, it understands "aç" (on) and "kapat" (off) with the
  device's `ad` or one of its `takma_adlar`, also in everyday forms
  ("kapatsana", "kapatır mısın") and in the English pattern "turn|switch
  on|off <whole name>". Type words ("ışıkları", "klimayı", "televizyonu",
  ...) and richer commands (brightness, colour, volume, temperature, vacuum,
  purifier mode, TV pause and play) exist only for the types `isik`,
  `klima`, `soundbar`, `tv`, `supurge`, `temizleyici`, `kahve` and only for
  the standard action names. A new type gets no type word. Checked
  with a device of type `priz` named "Ütü prizi": "ütü prizini kapat",
  "ütü prizini kapatsana" and "switch on ütü prizi" match, "prizi kapat"
  does not. Spoken pause and play on a TV ("televizyonu durdur", "filmi
  devam ettir", "Pause TV") call the actions `duraklat` (pause) and `oynat`
  (play). Today only the `webos` driver has both; a `tv` device whose
  driver lacks them answers "X bunu yapamıyor" (X cannot do this).
- The chat assistant gets, for every device, the action list with each
  action's first docstring line, and can call any of them. This is how a
  non-standard action becomes speakable. It needs the voice add-on and its
  language-model account; see the setting-up-voice skill.

Extending the Turkish grammar for a new type is a change to `ev/komut_ev.py`
with its own large test file; it is not part of writing a driver.

## Phone and Mac app

The app embeds the server's web panel, so a new device appears there with no
app change. The only device-specific native screen is the coffee sheet.
