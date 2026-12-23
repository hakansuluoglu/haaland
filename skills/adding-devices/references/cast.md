# Google Cast speakers and soundbars

Driver `cast`. Local, TLS on port 8009. No account, no pairing, no
secret. It controls **volume only**: it cannot switch the device on or
off, and it never starts playback.

Use it for a soundbar or speaker with "Chromecast built-in". For a TV
use its own driver.

## Find

The full scan prints `cast  IP  ad=…  model=…  uretici=…`. For a draft
record, probe the address:

```
yazilim/.venv/bin/python -m ev.arac.kesfet --cast-adres 192.168.1.54
```

Under `cihazlar.json taslagi:` (draft) it prints a record with the id
`soundbar`, `"oda": "DOLDUR"` and `tur` `soundbar` (a device without a
screen) or `diger`. Rename the id if you like, set `oda`.

## The record

```json
"soundbar": {
  "ad": "Soundbar", "takma_adlar": ["hoparlör", "ses sistemi"],
  "oda": "salon", "tur": "soundbar", "surucu": "cast",
  "adres": "192.168.1.54", "ses_tavani": 40
}
```

- `ses_tavani` (volume ceiling, 1-100) is optional and worth asking
  about: `ses` and `ses_yukselt` never go above it, and the panel slider
  ends there. It protects against a misheard "volume 100". Set it a
  little above the normal listening volume, after the first state read.
- The identity `cast_kimligi` is learned by the server. Do not write it.
- Optional `port`.

## Verify

State, with the device switched on: `/durum/ID` returns `acik`, `ses`
(volume 0-100), `sessiz` (muted) and, when something is cast, `uygulama`
(app). A state of `{"acik": false, "ulasiliyor": false}` means "no
answer": the driver says the same for a device that left the network in
standby and for a wrong address, and `/saglik` shows `kapali` (off) for
both. A device that is on and reads `"ulasiliyor": false` has a wrong
`adres`.

Mild action, with consent: `sessiz` (mute) followed by `sesi_ac`
(unmute). Do not test with `ses` or `ses_yukselt` (volume up).
`ses_kis` (down, 5 points) is safe. An action sent while nothing answers
fails with HTTP 502 `soundbar'a ulasilamadi (kapali ya da agda degil)`
(could not reach it; off or not on the network).

There is no `ac` or `kapat`: Cast cannot power a device. In a "switch
everything off" routine use `sessiz` or `durdur` (stop what is being
cast) after asking the human which: [routines.md](routines.md#everything-off).

## When it fails

- The volume changes in the state but not in the room: the Cast volume
  may not be the device's main volume while it plays TV sound over HDMI.
  The driver header lists this as the first thing to check on a real
  device.
- The device reports a fixed volume: it cannot be set over Cast.
- No answer in standby: the device leaves the network when idle. Nothing
  to fix.

## Limits

- Not run against a real device. The first try in a home is a test.
- The connection is encrypted but the device's identity is not verified.
  No secret travels on it; a hostile device on the home network could at
  most show a wrong state or swallow a command.
