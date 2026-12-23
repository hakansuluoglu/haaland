# Yeelight lamps

Driver `yeelight`. Local TCP on port 55443. No account for Haaland and no
secret, but one switch in the vendor's app must be on.

## Ask first

- "Can you open the Yeelight app, go to each lamp's settings and switch
  on 'LAN Control'?" Without it the lamp does not appear in the scan and
  refuses every command. The human does this once per lamp.

## Find

The full scan ([discovery.md](discovery.md)) prints
`yeelight  192.168.1.51  model=…` for each lamp with LAN Control on. The
scan output carries no MAC.

## The record

```json
"masa_lambasi": {
  "ad": "Masa lambası", "takma_adlar": [], "oda": "salon",
  "tur": "isik", "surucu": "yeelight", "adres": "192.168.1.51"
}
```

- The lamp's identity (`yeelight_id`) is learned by the server while the
  lamp is healthy and stored in `ev/ogrenilen.json`. Do not write it by
  hand. Until it is learned the lamp cannot be found again after an
  address change, so verify the lamp once while the address is right.
- The server does not check the address at start.

## Verify

State: `/durum/ID`, same fields as other lights. Mild actions: `ac` and
`kapat`. Those and a two-property state read are what was run against a
real lamp.

White tone is 1700-6500 Kelvin, brightness 1-100. The lamp accepts
brightness, colour and white tone only while on, so the driver switches
it on first.

## When it fails

- Connection refused, or missing from the scan: LAN Control is off.
  Ask the human to look at the switch again.
- `yeelight hata: …` (error) with a range complaint: the model's white
  tone range is narrower than the general one.
- The lamp limits commands to 60 a minute per connection. Do not test in
  a fast loop.
