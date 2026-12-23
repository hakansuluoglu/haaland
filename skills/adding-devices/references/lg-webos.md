# LG webOS TV

Driver `webos`. Local, over an encrypted websocket, with the Python
package `aiowebostv` from `requirements.txt`. No LG account. Pairing needs
the human to accept one prompt on the TV screen.

## Contents

- [Ask first](#ask-first)
- [Before you run the tool](#before-you-run-the-tool)
- [Pair](#pair)
- [Optional fields](#optional-fields)
- [Verify](#verify)
- [When it fails](#when-it-fails)
- [Limits](#limits)

## Ask first

- "Is the TV switched on, and do you have its remote in hand?"
- "What is the TV's address?" TV menu, network settings; or the router's
  device list. The scan does not find TVs.
- "May the TV be switched on over the network later?" If yes, the TV's
  own setting for it must be on: "Wake on LAN" or "Turn on via Wi-Fi"
  (the name differs by model year). Without it `ac` (switch on) does
  nothing, and the server cannot see why.

## Before you run the tool

The tool **writes `cihazlar.json` itself**, under the fixed id `tv`.

- If a record with the id `tv` already exists for something else, rename
  that record first. The tool would turn it into this TV.
- A record `tv` that the human already edited keeps its `ad`, `oda` and
  `takma_adlar`.
- On a Linux service install run the tool through `arac.sh` so it writes
  the box copy, and pull `cihazlar.json` again afterwards before any edit.

## Pair

```
yazilim/.venv/bin/python -m ev.arac.webos_esle 192.168.1.60
```

The address is a plain argument, not an option. With no argument, or with
an extra one, the tool prints a `usage:` line and an `error:` line and
exits with code 2; `--help` prints the usage and exits with code 0. In
both cases it contacts no TV and writes no file.

| Line | Meaning | What the human does |
|---|---|---|
| `TV ekranina bak: bir izin sorusu cikacak — KABUL ET (2 dakika bekliyorum)...` | look at the TV: a permission question appears, accept it (waiting 2 minutes) | accepts with the remote |
| `Tamam — eslesti.` | paired | nothing |
| `model: … \| … \| ses: …` | model, webOS version, current volume | |
| `MAC: …` or `MAC: YOK (agdan acma calismaz)` | MAC addresses; `YOK` means none, switching on over the network will not work | |
| `girisler: …`, `uygulamalar: …` | inputs, installed apps | note them for routines |
| `Eslestirme olmadi: …` then `TV acik mi? Adres dogru mu (IP)? Soruya 'kabul' dendi mi?` | pairing failed: is the TV on, is the address right, was the question accepted | fix and run again |

What it writes:

- `webos_anahtar` in `ev/gizli.json`, mode 600. The key is never printed.
- The record `tv` in `ev/cihazlar.json`:

```json
"tv": {
  "ad": "Televizyon", "takma_adlar": ["tv", "televizyonu"],
  "oda": "salon", "tur": "tv", "surucu": "webos",
  "adres": "192.168.1.60", "mac": ["aa:bb:cc:dd:ee:ff"]
}
```

Then edit `ad`, `oda` and `takma_adlar` to fit the home. Keep the id `tv`.
The whole file is rewritten with two-space indentation.

Running it again is harmless: with a stored key the TV does not ask again.
Run it again when the TV got a new address and repair did not find it, or
to refresh the MAC list.

## Optional fields

- `sabit_uygulamalar`: list of app names pinned in the panel, from the
  `uygulamalar` line, for example `["Netflix", "YouTube"]`.
- `acilis_uygulamasi`: app opened after `ac`.
- `acilis_ses_cikisi`: sound output set after `ac`: `soundbar` or `tv`.

## Verify

State first, **with the TV switched on**:
`curl -s http://127.0.0.1:8757/durum/tv`. A reachable TV answers with
`"acik": true`, `ses` (volume), `uygulama` (the app on screen) and more.

`{"tamam": true, "durum": {"acik": false, "ulasiliyor": false}}` means
"no answer". The driver gives that answer for a TV that is off and for a
wrong address, and `/saglik` shows `kapali` (off) in both cases, never
`kopuk` (disconnected). So a TV that is on and reads `"ulasiliyor":
false` is not verified: check `adres`, then pair again. `{"acik":
false}` without `ulasiliyor` is a TV that answered while in standby.

Mild test actions, with consent and the TV on:

```
curl -s -X POST -H 'Content-Type: application/json' -d '{"deger": "Haaland test"}' http://127.0.0.1:8757/eylem/tv/bildirim
```

`bildirim` shows a short text on the TV screen. Do not test with `ses`
(volume), `kapat` (off) or `uygulama` (open an app) unless the human asks.

## When it fails

- Server start says `TV eslestirilmemis: once python -m ev.arac.webos_esle
  <ip> calistir` (TV not paired): a `webos` record exists without
  `webos_anahtar`. Pair, or remove the record.
- No prompt on the TV: the TV is off or in standby, or the address is
  wrong. Check both, then run the tool again.
- `ac` fails with `TV'nin MAC adresi kayitli degil` (the TV's MAC is not
  on record): the `mac` list is empty. Run the tool again while the TV is
  on.
- `ac` returns ok but the TV stays off: the TV-side network wake setting
  is off. Wake-on-LAN gets no reply, so the server cannot tell.
- Address repair can find the TV only while it is on, and only by MAC.

## Limits

- One LG TV per home: the tool uses one id (`tv`) and one key name
  (`webos_anahtar`). A second TV needs a code change.
- The driver file carries no note that it was run against a real TV. Tell
  the human the first try is a test.
