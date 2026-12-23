# Supported devices

One section per driver registered in `ev/suruculer/` (`suruculer` =
drivers). A device is supported when one of these drivers can talk to it;
the driver name is the `surucu` value of the device's record in
`ev/cihazlar.json` (devices).

How to read "Tested": every driver has automated tests that run it against a
fake device. "Tested on hardware" below repeats what the note in the driver's
own file says was run against a real device, by the author, on one unit.
Nothing else is claimed. Where two notes in the repository disagree, both are
given. If you run a driver on a model that is not listed, a report is
welcome (see [roadmap.md](roadmap.md)).

Every record also needs the four common keys `ad` (name), `oda` (room),
`tur` (type) and `surucu`. The tables below list what each driver needs on
top of those. All keys are explained in
[architecture.md](architecture.md#user-data-files). The step-by-step pairing
guides are the references of the
[adding-devices skill](../skills/adding-devices/SKILL.md).

## Overview

| Driver | Controls | Path | Pairing |
|---|---|---|---|
| [`wiz`](#wiz) | WiZ bulbs | local, UDP 38899 | none |
| [`yeelight`](#yeelight) | Yeelight lamps | local, TCP 55443 | none; "LAN Control" on in the Yeelight app |
| [`hue`](#hue) | Philips Hue lights and rooms, through the bridge | local, HTTPS | press the bridge button |
| [`cast`](#cast) | Volume of a Google Cast speaker or soundbar | local, TLS 8009 | none |
| [`webos`](#webos) | LG webOS TV | local, websocket | accept a prompt on the TV |
| [`samsung_klima`](#samsung_klima) | Samsung air conditioner with the port-8888 API | local, HTTPS | token at power-on, plus a certificate file |
| [`miio`](#miio) | Xiaomi air purifiers | local, UDP 54321 | Xiaomi account login to fetch a token |
| [`dreame`](#dreame) | Dreame robot vacuum | cloud (Dreamehome) or local (miIO) | Dreame or Xiaomi account login |
| [`xiaomi_kamera`](#xiaomi_kamera) | Xiaomi camera, one model | cloud for settings, relay for video | Xiaomi account login |
| [`homeconnect_yerel`](#homeconnect_yerel) | Home Connect coffee machine | local, TLS-PSK websocket | a profile file downloaded once |
| [`smartthings`](#smartthings) | Samsung SmartThings devices | cloud | a token typed by hand |

There is no driver for Tuya or Smart Life, TP-Link Kasa or Tapo, IKEA,
Shelly, Sonos, Matter, HomeKit-only devices, Roborock, or Zigbee and Z-Wave
devices that are not behind a Hue bridge. Adding one is the
[writing-device-drivers skill](../skills/writing-device-drivers/SKILL.md).

## `wiz`

- **Controls:** WiZ bulbs: on, off, brightness (10-100), colour, white tone
  (2200-6500 K).
- **Path:** local. One UDP datagram per request to port 38899. No cloud, no
  account.
- **Pairing:** none.
  [Guide](../skills/adding-devices/references/wiz.md).
- **Record:** `adres` (address). `mac` is advised so the bulb can be found
  after its address changes.
- **Secrets:** none.
- **Tested on hardware:** on, off and reading state, on one bulb. Colour,
  white tone and brightness (`setPilot`) were not.
- **Known limits:** newer WiZ firmware may reject unsigned `setPilot`
  commands with `-32602 Invalid params`; the driver does not sign. The white
  range is assumed, not read from the bulb. Only the RGB channels are sent,
  so pale colours may look bluish.

## `yeelight`

- **Controls:** Yeelight lamps: on, off, brightness (1-100), colour, white
  tone (1700-6500 K).
- **Path:** local. JSON lines over TCP port 55443.
- **Pairing:** none, but "LAN Control" must be switched on for the lamp in
  the Yeelight app.
  [Guide](../skills/adding-devices/references/yeelight.md).
- **Record:** `adres`.
- **Secrets:** none.
- **Tested on hardware:** on, off and a two-property state read, on one
  lamp. Colour, white tone, brightness and two commands on one connection
  were not.
- **Known limits:** the lamp accepts 60 commands per minute per connection.
  A model with a narrower white range rejects values outside it.

## `hue`

- **Controls:** Philips Hue lights, and all lights of a Hue room as one
  device (`grouped_light`). Zigbee bulbs of other brands paired to the
  bridge count as Hue lights.
- **Path:** local, to the bridge, over HTTPS (Hue API v2). The bridge's
  certificate is checked against Signify's root certificates and the bridge
  id.
- **Pairing:** `python -m ev.arac.hue_esle` (`esle` = pair), then press the
  button on the bridge. The tool writes the key and prints the records.
  [Guide](../skills/adding-devices/references/hue.md).
- **Record:** `adres` (of the bridge), `hue_id`, `hue_tur` (`light` or
  `grouped_light`). Advised: `kopru_kimligi` (bridge id), which the pairing
  tool prints; without it any genuine Hue bridge is accepted until the
  server has learned the id, which it then keeps in `ev/ogrenilen.json`
  (learned values) across restarts. Optional: `anahtar_adi` for a second
  bridge, `tls_dogrulama: false` to switch certificate checking off.
- **Secrets:** `hue_anahtar` in `ev/gizli.json` (secrets).
- **Tested on hardware:** the driver file says state read and on/off were
  run against a real bridge, including the certificate check. The pairing
  tool's file says the tool itself was not run against a real bridge. Colour
  and white tone were not.
- **Known limits:** a white-only light answers a colour request with an
  error. A room group does not report its colour range, so values are sent
  unclamped. A record that still carries the example's placeholder
  (`"kopru_kimligi": "DOLDUR"`) is refused with `kopru_kimligi
  doldurulmamış` (not filled in): write the real value or delete the key.

## `cast`

- **Controls:** the volume of a Google Cast receiver (a soundbar or speaker
  with "Chromecast built-in"): set, step up and down, mute, unmute, stop the
  casting app.
- **Path:** local, TLS on port 8009. The receiver's identity is not
  verified (its certificate is self-signed and short-lived); no secret
  travels on this channel.
- **Pairing:** none.
  [Guide](../skills/adding-devices/references/cast.md).
- **Record:** `adres`. Optional: `ses_tavani` (volume ceiling, 1-100),
  `port`.
- **Secrets:** none.
- **Tested on hardware:** not run against a real device.
- **Known limits:** no power control: Cast cannot switch a device on or
  off. The driver does not start apps or play media. Whether the Cast volume
  is the soundbar's main volume while it plays HDMI audio is unknown. A
  receiver that does not answer shows as `kapali` (off) in the health view,
  not as a fault, and `GET /durum` gives `{"acik": false, "ulasiliyor":
  false}` (`ulasiliyor` = reachable). A wrong address in the record looks the
  same as a device that is switched off. Check a new record while the device
  is on.

## `webos`

- **Controls:** an LG webOS TV: power, volume, mute, sound output, apps,
  inputs, playback, remote keys, a touchpad, screen off, on-screen
  messages.
- **Path:** local, websocket, through the `aiowebostv` package. Switching
  on uses Wake-on-LAN.
- **Pairing:** `python -m ev.arac.webos_esle <ip>`, then accept the prompt
  on the TV. The tool writes the key and the device record (under the id
  `tv`) itself.
  [Guide](../skills/adding-devices/references/lg-webos.md).
- **Record:** `adres`, `mac` (a list). Optional: `acilis_uygulamasi`,
  `acilis_ses_cikisi`, `sabit_uygulamalar`.
- **Secrets:** `webos_anahtar`.
- **Tested on hardware:** the driver file carries no note either way. Treat
  it as untested on your model.
- **Known limits:** one LG TV per home (there is one key name). Switching
  on gets no reply; if "Wake on LAN" is off in the TV's settings nothing
  happens and the driver cannot tell. A TV that does not answer shows as
  `kapali` (off) in the health view, not as a fault, and `GET /durum` gives
  `{"acik": false, "ulasiliyor": false}`; a TV in standby that still answers
  gives `{"acik": false}`. A wrong address in the record looks the same as a
  TV that is switched off. Check a new record while the TV is on.

## `samsung_klima`

- **Controls:** a Samsung room air conditioner (`klima`): power, target
  temperature (16-30 °C), mode, fan speed, swing, special modes, beep,
  auto-dry, air purification.
- **Path:** local, HTTPS on port 8888, with old TLS settings applied to this
  driver only. For units that announce themselves as `SHP/1.0
  Air_Conditioner` (roughly 2016-2019). Not for the older port-2878 protocol
  and not for newer cloud-only units.
- **Pairing:** `python -m ev.arac.klima_esle --adres <ip>`, then switch the
  unit on with its remote. The tool writes the token and prints the record.
  [Guide](../skills/adding-devices/references/samsung-ac.md).
- **Record:** `adres`. Optional: `token_adi`, `parmak_izi` (certificate
  fingerprint, printed by the tool; learned and kept by the server when the
  record lacks it), `sertifika`, `cihaz_no`, `acilis_modu`, `port`.
- **Secrets:** `samsung_klima_token_<address>` in `ev/gizli.json`, and a
  client certificate file `ac14k_m.pem` that is **not in this repository**.
  It contains a private key that belongs to a third party. The driver looks
  for it in the record's `sertifika`, then `EV_KLIMA_SERTIFIKA`, then
  `~/.config/ev/ac14k_m.pem`.
- **Tested on hardware:** one unit (model string `TP6X_RAC_17K`): state
  read, on and off, setting the temperature, and the option values listed in
  the driver file. Cooling mode was not tried. Not on record: the operating
  system (and OpenSSL) of that test, and whether the pairing tool fetched
  the unit's token. The pairing tool's own file says to treat it as not
  tried on a real unit.
- **Known limits:** the unit's certificate is not verified until
  `parmak_izi` is set or learned. The option list in the panel comes from
  that one model. Setting a mode or a temperature does not switch the unit
  on.

## `miio`

- **Controls:** Xiaomi air purifiers: power, mode, fan step, favourite
  speed, display, child lock, beep; reads PM2.5, temperature, humidity,
  filter life.
- **Path:** local, encrypted UDP on port 54321 (miIO / MIoT).
- **Pairing:** `python -m ev.arac.xiaomi_token`: you log in to your Xiaomi
  account and the tool stores each device's token.
  [Guide](../skills/adding-devices/references/xiaomi.md).
- **Record:** `adres`, `token_adi`. `model` is advised; without it the
  driver asks the device once.
- **Secrets:** `miio_token_<id>`.
- **Models in the driver's table:** `zhimi.airp.meb1`, `zhimi.airp.meb2`,
  `xiaomi.airp.meb1`, `xiaomi.airp.meb2`, `zhimi.airp.mb5`,
  `zhimi.airp.vb4`, `zhimi.airp.rmb1`, `xiaomi.airp.cpa4`.
- **Tested on hardware:** `zhimi.airp.meb1` only (every state field read; a
  write was accepted). The other rows come from the vendor's published
  definitions.
- **Known limits:** nothing is ever written to a model outside the table,
  and such a record stops the server at start. A new model is one table row
  in `ev/suruculer/miio.py`.

## `dreame`

- **Controls:** a Dreame robot vacuum (`supurge`): start, pause, resume,
  stop, return to dock, state. For one model also settings, the station and
  room cleaning, and the map in the panel.
- **Path:** two, chosen by which phone app the vacuum is registered in.
  Cloud: the Dreamehome account (`"baglanti": "dreamehome"`); needs the
  internet. Local: miIO on UDP 54321, only for vacuums registered in Xiaomi
  Home.
- **Pairing:** cloud: `python -m ev.arac.dreame_giris` (`giris` = login).
  Local: `python -m ev.arac.xiaomi_token`.
  [Guide](../skills/adding-devices/references/dreame.md).
- **Record:** cloud: `baglanti`, `model`. Local: `adres`, `token_adi`,
  `model`. Optional: `odalar` (room name to map number), `cihaz_adi`,
  `oturum_adi`, `sarf_esigi`.
- **Secrets:** `dreame_oturum` (cloud; the driver refreshes it) or
  `miio_token_<id>` (local).
- **Models:** the model must be in `MODELLER` in `ev/suruculer/dreame.py`.
  The advanced actions exist only for `dreame.vacuum.r2394a` (L20 Ultra).
- **Tested on hardware:** one account and one L20 Ultra through the cloud.
  On the `eu` server, login with a code and with a password were accepted
  and the device list came back empty; on the `sg` server, login, the device
  list, state read and a read-only property dump worked. Never run against
  a real vacuum: a command, a setting write, the room tool. Treat as not
  tried: the record draft that `ev.arac.dreame_giris` prints from a
  filled device list, and refreshing the session with the refresh token.
  The local path was not run against a real vacuum. The map decoder was
  never given a real map file: it was written from the two upstream
  projects' code and tested on synthetic files only.
- **Known limits:** no on/off (a vacuum has no "off" state). In the cloud
  path a command that times out is not retried. The cloud path uses
  identifiers of the vendor's mobile app; see `THIRD-PARTY-NOTICES.md`.

## `xiaomi_kamera`

- **Controls:** settings of a Xiaomi camera: on and off (sleep), night
  vision, indicator light, motion detection. Video, sound and announcements
  come from the camera gateway in `ev/kamera.py`, not from this driver.
- **Path:** settings through the Xiaomi cloud (this model does not answer
  local commands); the health check is a local hello. Video is relayed by
  `go2rtc`, which fetches a key from the Xiaomi cloud on every connection.
  The camera needs the internet.
- **Pairing:** `python -m ev.arac.xiaomi_token`.
  [Guide](../skills/adding-devices/references/xiaomi.md#camera).
- **Record:** `adres`, `model`, `did`, `bolge`, and `"ozel": true`
  (private). Use `"tur": "kamera"`.
- **Secrets:** `xiaomi_oturum` (the stored Xiaomi session).
- **Models:** `chuangmi.camera.061a03` (C500 Pro) is the only row.
- **Tested on hardware:** one still frame (through `go2rtc` directly, not
  through this gateway), reading the four settings from the cloud, and the
  local hello. Live video, sound, announcements and writing settings were
  not run against a real camera. Playback in Safari or on an iPhone was not
  tried.
- **Known limits:** one camera per home (the first record with `"tur":
  "kamera"`). Video needs `go2rtc` and `ffmpeg` on the server machine;
  neither the installer nor the Docker image installs them. No pan or tilt.

## `homeconnect_yerel`

- **Controls:** a Home Connect coffee machine (`kahve`): wake, standby,
  start a drink with options, start a stored favourite; reads state,
  progress, counters and warnings.
- **Path:** local, a TLS-PSK websocket on port 443. No cloud at run time.
  This driver is the reason the minimum Python is 3.13.
- **Pairing:** a profile zip downloaded once with the third-party tool
  homeconnect-profile-downloader and saved as `ev/kahve_profil.zip`. The
  zip contains the machine's key.
  [Guide](../skills/adding-devices/references/home-connect.md).
- **Record:** `adres`, `mac`. Optional: `profil`, `baslatma`, `port`.
- **Secrets:** none in `ev/gizli.json`; the profile zip is the secret.
- **Tested on hardware:** one Siemens EQ.700 (TQ703R07): the full TLS-PSK
  and websocket handshake, reading all values, a read-only dump in standby
  (`ev.arac.kahve_dokum`), and the driver reading state and favourites.
  Run only against a fake machine: every write (power on, a drink, a
  favourite, power off, drink options) and the notifications that arrive
  while a drink is being made.
- **Known limits:** starting a drink or a favourite is accepted only from
  another device on the home network, never from a Tailscale address,
  through a proxy, from the server machine, by voice or in a routine,
  because nobody can see whether a cup is in place. A VPN that gives a
  remote device a home address counts as home. The driver refuses to send
  anything outside a short allow-list: power, drink options and drink start. Cleaning, descaling, child lock and
  firmware are never sent.

## `smartthings`

- **Controls:** Samsung devices registered in SmartThings (air conditioner,
  TV, soundbar): on, off, volume, cooling setpoint (16-30 °C). The state
  read returns on or off only.
- **Path:** cloud, the official SmartThings API.
- **Pairing:** none; a personal access token is typed into `ev/gizli.json`
  by hand.
  [Guide](../skills/adding-devices/references/smartthings.md).
- **Record:** `st_id` (the device id in SmartThings). No `adres`.
- **Secrets:** `smartthings_token`. A value that contains a space (the
  sentence in the example file) is refused before any request is sent.
- **Tested on hardware:** the driver file carries no note either way.
- **Known limits:** the Turkish reference (`ev/README.md`) states that
  personal access tokens created after 30 December 2024 are valid for 24
  hours only, which makes this driver impractical for daily use. A TV that
  is off drops from the network, so switching it on may not work.
