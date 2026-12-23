# Driver table

One row per driver registered in `ev/suruculer/`. "Record fields" are the
keys the driver needs in the device's `ev/cihazlar.json` record, in addition
to the four every record needs (`ad`, `oda`, `tur`, `surucu`). "Secret" is
the key in `ev/gizli.json`. The source of truth is the header comment of
each driver file; read it when a detail here is not enough.

## Contents

- [Overview](#overview)
- [What "tested" means here](#what-tested-means-here)
- [wiz](#wiz)
- [yeelight](#yeelight)
- [hue](#hue)
- [cast](#cast)
- [webos](#webos)
- [samsung_klima](#samsung_klima)
- [miio](#miio)
- [dreame](#dreame)
- [xiaomi_kamera](#xiaomi_kamera)
- [homeconnect_yerel](#homeconnect_yerel)
- [smartthings](#smartthings)
- [Brands without a driver](#brands-without-a-driver)

## Overview

| Driver | Device | Path | Record fields | Secret | Pairing tool and physical step |
|---|---|---|---|---|---|
| `wiz` | WiZ bulbs | local, UDP 38899 | `adres`; `mac` advised | none | none |
| `yeelight` | Yeelight lamps | local, TCP 55443 | `adres` | none | none; "LAN Control" switched on in the Yeelight app |
| `hue` | Philips Hue lights and rooms, through the bridge | local, HTTPS | `adres` (bridge), `hue_id`, `hue_tur`, `kopru_kimligi` | `hue_anahtar` | `ev.arac.hue_esle`; press the bridge button |
| `cast` | Google Cast speaker or soundbar (volume only) | local, TLS 8009 | `adres` | none | none |
| `webos` | LG webOS TV | local, websocket | `adres`, `mac` (list) | `webos_anahtar` | `ev.arac.webos_esle IP`; accept the prompt on the TV |
| `samsung_klima` | Samsung air conditioner with the port-8888 local API (2016-2019) | local, HTTPS | `adres`, `token_adi`, `parmak_izi` | `samsung_klima_token_<address>` plus a certificate file | `ev.arac.klima_esle --adres IP`; switch the unit on with its remote |
| `miio` | Xiaomi air purifiers | local, UDP 54321 | `adres`, `token_adi`; `model` advised | `miio_token_<id>` | `ev.arac.xiaomi_token`; the human logs in to Xiaomi |
| `dreame` (cloud) | Dreame vacuum registered in the Dreamehome app | cloud | `baglanti: "dreamehome"`, `model` | `dreame_oturum` | `ev.arac.dreame_giris`; the human logs in to Dreame |
| `dreame` (local) | Dreame vacuum registered in Xiaomi Home | local, UDP 54321 | `adres`, `token_adi`, `model` | `miio_token_<id>` | `ev.arac.xiaomi_token` |
| `xiaomi_kamera` | Xiaomi camera, one model | cloud settings, local video relay | `adres`, `model`, `did`, `bolge`, `ozel: true` | `xiaomi_oturum` | `ev.arac.xiaomi_token` |
| `homeconnect_yerel` | Home Connect coffee machine | local, TLS-PSK websocket | `adres`, `mac` | none in `gizli.json`; the profile file `ev/kahve_profil.zip` | profile downloaded once with a third-party tool |
| `smartthings` | Samsung SmartThings devices | cloud | `st_id` | `smartthings_token` | none; a token typed by hand |

## What "tested" means here

The repository's tests run every driver against a fake device. "Real" below
means a note in the driver file says the step was run against real
hardware, once, on one model. Nothing here was verified by the authors of
this skill on hardware. Tell the human which case their device is in.

"Actions" lists what `GET /cihazlar` shows as `eylemler` for the device.
Only those can be routine steps. Not every driver has `ac` and `kapat`:
`cast` and `dreame` have neither
([routines.md](routines.md#everything-off)).

## wiz

- Record: `adres`. Add `mac` (from the discovery line) so the bulb can be
  found again after an address change. Optional `simge` (icon).
- Actions: `ac`, `kapat`, `parlaklik` (10-100), `parlaklik_kis`,
  `parlaklik_yukselt`, `renk` (`"#rrggbb"`), `renk_sicakligi` (Kelvin,
  2200-6500), `durum`.
- Real: on, off and state read on one bulb. Colour, white tone and
  brightness were run only against a fake. The driver header warns that
  newer bulb firmware may reject some commands.
- Pairing notes: [wiz.md](wiz.md).

## yeelight

- Record: `adres`. The identity `yeelight_id` is learned by the server; do
  not write it by hand.
- Actions: as `wiz`; white tone 1700-6500, brightness 1-100.
- Real: on, off and a two-property state read on one lamp. The rest only
  against a fake.
- Needs "LAN Control" on. Notes: [yeelight.md](yeelight.md).

## hue

- Record: `adres` (the bridge), `hue_id` (the light's or group's id on the
  bridge), `hue_tur` (`light`, or `grouped_light` for all lights of a
  room), `kopru_kimligi` (bridge id; used to verify the bridge and to find
  it again). The pairing tool prints all four.
- Optional: `anahtar_adi` (another secret key name, for a second bridge),
  `tls_dogrulama: false` (switch certificate checking off; only after the
  human agrees).
- Secret: `hue_anahtar`.
- Actions: as `wiz`; white tone 2000-6500, brightness 1-100. A white-only
  light answers `renk` with an error.
- Real: the driver header says state read and on/off were run against a
  real bridge, including the certificate check. The pairing tool's header
  says the tool was not run against a real bridge. Colour and white tone
  only against a fake.
- Pairing: [hue.md](hue.md).

## cast

- Record: `adres`. Optional `ses_tavani` (volume ceiling, 1-100), `port`.
  The identity `cast_kimligi` is learned by the server.
- Actions: `ses` (0-100), `ses_kis`, `ses_yukselt` (steps of 5), `sessiz`
  (mute), `sesi_ac` (unmute), `durdur` (stop the casting app), `durum`.
  There is no `ac` or `kapat`: Cast cannot power a device. In a routine
  the nearest to "off" is `sessiz` or `durdur`.
- Real: not run against a real device.
- Notes: [cast.md](cast.md).

## webos

- Record: `adres`, `mac` (a JSON list of the TV's MAC addresses; used for
  switching on through Wake-on-LAN and for address repair). The pairing
  tool writes the record itself, under the fixed id `tv`.
- Optional: `acilis_uygulamasi` (app to open after power-on),
  `acilis_ses_cikisi` (sound output after power-on), `sabit_uygulamalar`
  (apps pinned in the panel).
- Secret: `webos_anahtar`. There is one key name, so one LG TV per home.
- Needs the Python package `aiowebostv` (in `requirements.txt`).
- Real: the driver file carries no note either way. Treat as untested on
  your model.
- Pairing: [lg-webos.md](lg-webos.md).

## samsung_klima

- Record: `adres`, `token_adi`, `parmak_izi` (fingerprint of the unit's
  certificate, pinned at pairing). The pairing tool prints them.
- Optional: `acilis_modu` (mode applied when switched on: `sogutma`,
  `isitma`, `nem_alma`, `fan`, `otomatik`), `sertifika` (path of the client
  certificate file), `port`.
- Secret: `samsung_klima_token_<address with underscores>`, and a client
  certificate file that is not in the repository.
- Actions: `ac`, `kapat`, `sicaklik_ayarla` (16-30 °C), `mod`, `fan_hizi`,
  `salinim` (swing), `ozel_mod`, `bip`, `oto_kurutma`, `hava_temizleme`,
  `durum`.
- Only units that answer on TCP port 8888. Newer Samsung units do not;
  use `smartthings` or no driver.
- Real: the driver header says state read, on and off, the temperature
  setting and a list of option values (beep, auto-dry, air purification
  and others) were tried on one real unit (model string `TP6X_RAC_17K`);
  cooling mode was not. Not on record: the operating system of that test,
  and whether that unit's token came from the pairing tool. The pairing
  tool's own header says to treat it as not tried on a real unit. Treat
  pairing as untested, and other models as untried.
- Pairing: [samsung-ac.md](samsung-ac.md).

## miio

- Record: `adres`, `token_adi` (name of the key in `gizli.json`). `model`
  is advised; without it the driver asks the device once.
- Secret: `miio_token_<id>`.
- Models in the driver's table (`MODELLER` in `ev/suruculer/miio.py`):
  `zhimi.airp.meb1`, `zhimi.airp.meb2`, `xiaomi.airp.meb1`,
  `xiaomi.airp.meb2` (Smart Air Purifier Elite), `zhimi.airp.mb5` (Air
  Purifier 4), `zhimi.airp.vb4` (4 Pro), `zhimi.airp.rmb1` (4 Lite),
  `xiaomi.airp.cpa4` (4 Compact). A model outside the table stops the
  server at start: hand over to `writing-device-drivers`.
- Actions: `ac`, `kapat`, `mod` (otomatik, uyku, favori, elle), `fan_hizi`
  (1-3), `favori_hiz` (0-14), `ekran` (display), `cocuk_kilidi` (child
  lock), `uyari_sesi` (beep), `durum`. 4 Lite and 4 Compact have no fan
  steps.
- Real: `zhimi.airp.meb1` only (state read; writing the same value back
  was accepted). The other rows come from the vendor's published
  definitions.
- Pairing: [xiaomi.md](xiaomi.md).

## dreame

Two paths, chosen by which phone app the vacuum is registered in.

- Cloud record: `baglanti: "dreamehome"`, `model`. No `adres`. Secret
  `dreame_oturum`. Needs the internet.
- Local record: `adres`, `token_adi`, `model`. Secret `miio_token_<id>`.
  Only for vacuums registered in Xiaomi Home.
- Optional: `odalar` (room name to map number, printed by
  `ev.arac.dreame_odalar`), `cihaz_adi` (which device of the account, when
  there are several), `oturum_adi`, `sarf_esigi`.
- Use `tur: "supurge"`.
- The model must be in `MODELLER` in `ev/suruculer/dreame.py` (27 entries,
  `dreame.vacuum.r…`). List them:
  `yazilim/.venv/bin/python -c "from ev.suruculer import dreame; print(*sorted(dreame.MODELLER), sep='\n')"`.
- Actions, the same on both paths: `supur` (start), `duraklat` (pause),
  `devam` (resume), `durdur` (stop), `sarja_gonder` (return to dock),
  `durum`, `ozet`. There is no `ac` or `kapat`; in a routine the nearest
  to "off" is `sarja_gonder` or `durdur`. Settings, station and room
  cleaning exist only for `dreame.vacuum.r2394a`.
- Real, per the driver headers, with one account and one L20 Ultra
  (`r2394a`) through the cloud: on the `eu` server the login (password
  and `--kod`) was accepted and the device list came back empty; on the
  `sg` server the login, the device list, a state read and a read-only
  dump worked. Treat as not tried: the record the login tool prints from
  a filled list, and renewing the session with its refresh token. No
  command and no setting write was run against a real vacuum. The local
  path was not run against a real vacuum.
- Pairing: [dreame.md](dreame.md).

## xiaomi_kamera

- Record: `adres`, `model` (`chuangmi.camera.061a03` is the only model in
  the table), `did` and `bolge` (Xiaomi device number and server region),
  `ozel: true`. Use `tur: "kamera"`.
- Secret: `xiaomi_oturum` (the stored Xiaomi session).
- Settings go through the Xiaomi cloud. Video needs `go2rtc` and `ffmpeg`
  on the server machine; the installer does not install them. Without
  them the rest of the home is unaffected and `GET /kamera` reports
  `kurulmamis` (not set up) with the reason.
- One camera per home: the first record with `tur: "kamera"`.
- Real: a single frame, reading settings from the cloud and the local
  hello. Live video, sound and writing settings were not run against a
  real camera.
- Pairing: [xiaomi.md](xiaomi.md#camera).

## homeconnect_yerel

- Record: `adres`, `mac`. Optional `profil` (path of the profile zip,
  relative to `ev/`; default `kahve_profil.zip`), `baslatma`, `port`.
  Use `tur: "kahve"`.
- Secret: none in `gizli.json`. The key is inside the profile zip, which is
  a secret file.
- Actions: `ac` (wake; the machine rinses), `kapat` (standby), `icecek`
  (drink), `favori` (1-15), `kahve_yap` (wake only), `durum`.
  `icecek` and `favori` start only from a client on the home network and
  cannot be routine steps; `ac`, `kapat` and `kahve_yap` can.
- Real: on one Siemens EQ.700 (TQ703R07): the full encrypted handshake,
  reading every value, a read-only dump in standby, and the server's
  driver reading state and favourites. Only against a fake: every write
  (power on, drinks, favourites, standby, options) and the notifications
  that arrive while a drink is being made.
- Pairing: [home-connect.md](home-connect.md).

## smartthings

- Record: `st_id` (the device id in SmartThings). No `adres`.
- Secret: `smartthings_token`, typed into `gizli.json` by hand. A value
  with a space in it (the sentence from the example file) is refused by
  the driver before any request leaves.
- Actions: `ac`, `kapat`, `ses`, `ses_kis`, `ses_yukselt`,
  `sicaklik_ayarla`, `durum`.
- Cloud only. The repository's README says personal access tokens now
  expire after 24 hours, so this driver is not usable day to day.
- Real: the driver file carries no note either way.
- Notes: [smartthings.md](smartthings.md).

## Brands without a driver

There is no driver for Tuya or Smart Life, TP-Link Kasa or Tapo, IKEA,
Shelly, Sonos, Zigbee or Z-Wave devices without a Hue bridge, Matter,
HomeKit-only devices, Roborock, or any brand not in the overview. Say so
and offer the `writing-device-drivers` skill. A Zigbee bulb paired to a
Hue bridge is a `hue` device.
