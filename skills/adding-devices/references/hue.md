# Philips Hue

Driver `hue`. Lights are controlled through the Hue bridge, on the local
network, over HTTPS. No Hue account is used. Pairing needs one press of
the button on the bridge.

## Contents

- [Ask first](#ask-first)
- [Pair](#pair)
- [Use the drafts](#use-the-drafts)
- [Verify](#verify)
- [When it fails](#when-it-fails)
- [Limits](#limits)

## Ask first

- "Are you next to the Hue bridge, and can you press the large round
  button on top of it when I say so?"
- "Do you know the bridge's address?" It is in the Hue app under the
  bridge settings, or in the scan output (`hue IP …`).

## Pair

```
yazilim/.venv/bin/python -m ev.arac.hue_esle --adres 192.168.1.52
```

Give `--adres`. Without it the tool searches the network with a multicast
question, which needs the human's go-ahead like any scan.

The tool prints, in Turkish:

| Line | Meaning | What the human does |
|---|---|---|
| `Köprü bulundu: IP (model).` | bridge found | nothing |
| `Şimdi köprünün üstündeki büyük yuvarlak düğmeye bir kez bas.` | press the large round button on the bridge once, now | presses the button |
| `30 saniye bekliyorum...` | waiting 30 seconds | |
| `Tamam, eşleşti. Anahtar ev/gizli.json dosyasına kaydedildi` | paired, key stored | nothing |
| `Süre doldu: düğmeye basıldığını görmedim.` | time ran out, no press seen | run it again |

The tool reads nothing from the keyboard. The 30 seconds start as soon as
the "press" line appears, so agree on the timing before you start it, or
let the human run the command themselves.

What it writes: the key `hue_anahtar` in `ev/gizli.json`, mode 600. The
key is never printed. In the Hue app the pairing shows up in the list of
connected apps as `ev_kontrol#haaland`.

## Use the drafts

After pairing the tool prints `N ışık ve M oda/grup bulundu.` (N lights
and M rooms or groups found) and a JSON block of draft records. It does
not write `cihazlar.json`.

A `hue` record cannot be written by hand: `hue_id` and `kopru_kimligi`
exist only in this output. Pair first, then paste. A made-up `hue_id`
passes the offline check and the server start, and fails at the first
state read.

```json
"hue_okuma_lambasi": {
  "ad": "Okuma lambası", "takma_adlar": [], "oda": "salon",
  "tur": "isik", "surucu": "hue", "adres": "192.168.1.52",
  "kopru_kimligi": "…", "hue_tur": "light", "hue_id": "…"
}
```

- One draft per light (`"hue_tur": "light"`, id `hue_<name>`) and one per
  Hue room (`"hue_tur": "grouped_light"`, id `hue_<room>_isiklari`, "the
  lights of"). A group record switches every light of that Hue room with
  one command.
- `oda` is the first word of the Hue room name, lower-cased. Change it to
  your room ids. Fix `ad` and `takma_adlar`.
- You do not need all of them. Paste the lights the human wants to control
  one by one, and a group where they want "all lights of the room".
- Keep `adres`, `kopru_kimligi`, `hue_tur` and `hue_id` exactly as
  printed. `adres` is the bridge's address in every record.
- A light whose shape in the Hue app is "Iris" gets `"simge": "iris"`.

Running the tool again is harmless: with a valid key it asks for no button
press and lists only lights that are not in `cihazlar.json` yet. Use that
after the human adds a bulb in the Hue app.

## Verify

Stage 7 and 8 of the skill. A mild test action is `parlaklik` (brightness)
to the value the state read just returned, or `ac` on a light the human is
looking at.

## When it fails

- `Köprüyü kendim bulamadım.` (could not find the bridge myself): give
  `--adres`.
- `Köprüye ulaşamadım (IP). Köprü fişte ve ağa bağlı mı? Adres doğru mu?`
  (could not reach the bridge; is it plugged in and on the network, is
  the address right), exit code 1: nothing listens at that address.
- `IP adresinde Hue köprüsü yok.` (no Hue bridge at that address):
  something answers there, but it is not a bridge.
- `Köprüyü buldum ama güvenli bağlantıyı doğrulayamadım` (found the bridge
  but could not verify the secure connection): the tool stops on purpose.
  The bridge's certificate did not chain to the vendor's root
  certificates, or did not match the bridge id. Check the address first: is
  it really the bridge? A possible harmless cause is old bridge firmware;
  updating the bridge in the Hue app may fix it (not confirmed in this
  repository). Only with the
  human's agreement, re-run with `--tls-dogrulamasiz` (no TLS
  verification). The drafts then carry `"tls_dogrulama": false`, and the
  connection to the bridge is encrypted but not authenticated.
- Server start says `Hue eslestirilmemis (gizli.json'da hue_anahtar yok)`
  (Hue not paired): a `hue` record exists but the key does not. Pair, or
  remove the records.
- `Kayıtlı anahtar artık geçerli değil` (the stored key is no longer
  valid): the pairing was removed in the Hue app, or the bridge was reset.
  The tool asks for the button again.
- A state read answers `kayıtta kopru_kimligi doldurulmamış (DOLDUR
  yazıyor)` (the record's bridge id was not filled in): the record was
  copied from the example file. Paste the tool's draft instead.
- The bridge changed address: address repair finds it by `kopru_kimligi`.
  Give the bridge a fixed address in the router.

## Limits

- Second bridge: the tool stores one key name. A second bridge needs its
  key under another name and `"anahtar_adi": "<that name>"` in its
  records; the tool has no option for it. Treat as unsupported.
- The driver file says state read and on/off were run against a real
  bridge. The pairing tool's file says the tool itself was not. Colour and
  white tone were run only against a fake.
- The bridge's scenes, motion sensors and switches are not exposed.
