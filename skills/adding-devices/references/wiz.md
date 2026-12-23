# WiZ bulbs

Driver `wiz`. Local UDP on port 38899. No account, no pairing, no secret.

## Ask first

- "Are the bulbs set up in the WiZ app and on the same Wi-Fi as the
  server?"
- "Which bulb is in which room?" The scan gives addresses and MAC
  addresses, not names.

## Find

The full scan ([discovery.md](discovery.md)) prints one line per bulb:
`wiz  192.168.1.50  mac=aabbccddeeff`. To tell the bulbs apart, read
each one's state while the human switches one off at the wall, or, with
consent, switch one on and ask which lit up.

## The record

```json
"salon_lamba": {
  "ad": "Salon lambası", "takma_adlar": ["lamba"], "oda": "salon",
  "tur": "isik", "surucu": "wiz",
  "adres": "192.168.1.50", "mac": "aa:bb:cc:dd:ee:ff"
}
```

- Always write `mac`. It is the bulb's identity for address repair and
  for learning the home network. Both spellings of the MAC are accepted.
- Optional `simge` (icon): `abajur` (shade lamp), `lambader` (floor
  lamp), `masalamba` (desk lamp), `ampul` (bulb).
- The server does not check the address at start: a record with a wrong
  or placeholder address starts fine and then shows as disconnected.

## Verify

State: `/durum/ID` returns `acik` (on), `parlaklik` (brightness), `renk`
(colour), `renk_sicakligi` (white tone); a value that does not apply
right now is `null`.

Mild actions: `ac` and `kapat` on a bulb the human is looking at. These
two and the state read are the only functions run against a real bulb.

Brightness is 10-100; the bulb rejects less than 10. `parlaklik`, `renk`
and `renk_sicakligi` switch a bulb on when it is off.

## When it fails

- No answer: the bulb is switched off at the wall. A WiZ bulb without
  power is off the network; in `/saglik` it becomes `kopuk`
  (disconnected) after three failed probes.
- `ac` and `kapat` work but brightness or colour returns an error that
  mentions `-32602` or `Invalid params`: newer bulb firmware rejects
  unsigned commands of that kind. The driver does not sign. This needs a
  driver change: `writing-device-drivers`.
- A white-only or dimmable-only bulb answers `renk` with "not supported".
  That is correct.
- Pale colours look bluish: known, the driver sends red, green and blue
  only.
