# Rehearsal: trying records without the devices

A rehearsal is a second copy of the home server with made-up devices at
addresses where nothing can answer. Use it when the real stages cannot
run today:

- you work on a machine that is not on the home network;
- the human is not at the devices, or cannot log in to a vendor account
  now;
- you may not send anything onto the network;
- the human wants to see their rooms, names and routines in the panel
  before pairing anything.

Never rehearse inside the live `ev/` directory, and that includes the
`ev/` of the checkout: on a Docker or by-hand install it is the live
home. A made-up record there either stops the real server or makes it
probe a wrong address. Every file of a rehearsal is written into the
copy made below.

## Contents

- [What it proves and what it does not](#what-it-proves-and-what-it-does-not)
- [What to ask the human](#what-to-ask-the-human)
- [Make the copy](#make-the-copy)
- [Write made-up records](#write-made-up-records)
- [Check and start](#check-and-start)
- [What you will see](#what-you-will-see)
- [What the rehearsal server sends](#what-the-rehearsal-server-sends)
- [From rehearsal to the real home](#from-rehearsal-to-the-real-home)
- [Clean up](#clean-up)

## What it proves and what it does not

| Proves | Does not prove |
|---|---|
| the JSON is valid and every record has the fields its driver needs | that an address is right |
| the server starts with these records | that a secret is accepted |
| room ids, display names and order (`GET /odalar`, the panel) | that a `hue_id`, `st_id` or `did` exists |
| device names and aliases match the sentences people will say (`check_home.py --say`) | that a device does what an action says |
| a routine's steps are accepted (`POST /rutinler`) | that a timed routine fires |

Stage 3 (discovery), stage 5 (pairing), stage 8 (verifying a device) and
stage 9 (home network) of the skill cannot be rehearsed.

## What to ask the human

A rehearsal needs only the plan, not the home. From stage 2 of the skill
ask questions 2 to 4: the rooms and their names, the devices in each room
with brand and model, and the app each one is used with. For a robot
vacuum also ask the model name shown in its app and the room its dock
stands in. Then stage 4: tell the human which devices have a driver.

Leave the other questions (network, addresses, Home Assistant, booking
time at the devices) and each brand's "Ask first" list for the real run.
Collect them for later if the human is at hand; nothing in a rehearsal
uses the answers.

## Make the copy

From the checkout root, with the checkout's Python:

```
yazilim/.venv/bin/python SKILL_DIR/scripts/rehearsal_home.py /tmp/haaland-rehearsal
```

- The directory must be new and outside the checkout.
- It gets a copy of the `ev` package **without** any user data file: no
  devices, rooms, routines, secrets, learned addresses, access lists,
  certificates, coffee machine profile or floor plans.
- It gets an empty `ev/cihazlar.json`, an empty `ev/gizli.json` (mode
  600), a `state/` directory and a marker file `.haaland-rehearsal`.
- The script prints `code: copied from …`: the checkout it found from the
  current directory. `--repo DIR` names another one.

From here on "the copy" is `/tmp/haaland-rehearsal`, and its files are
`/tmp/haaland-rehearsal/ev/cihazlar.json` and so on. Nothing is written
into the checkout.

## Write made-up records

Edit `/tmp/haaland-rehearsal/ev/cihazlar.json`. Use the real ids, names,
aliases, rooms and types you plan for the home: those are what the
rehearsal tests. Make up only what a device or pairing tool would supply.

Addresses: `192.0.2.1` to `192.0.2.254`. That range is reserved for
documentation; no device has such an address.

| Driver | Made-up record fields | Made-up key in the copy's `ev/gizli.json` |
|---|---|---|
| `wiz`, `yeelight`, `cast` | `adres` | none |
| `hue` | `adres`, `"hue_tur": "light"`, `"hue_id": "00000000-0000-0000-0000-000000000000"`, `"kopru_kimligi": "0000000000000000"` | `"hue_anahtar": "placeholder"` |
| `webos` | `adres`, `"mac": []` | `"webos_anahtar": "placeholder"` |
| `miio` | `adres`, `model` from the driver's table, `"token_adi": "miio_token_<id>"` | `"miio_token_<id>": "00000000000000000000000000000000"` (32 zeros) |
| `samsung_klima` | `adres`, `"token_adi": "samsung_klima_token_192_0_2_70"`, `"parmak_izi": "0000000000000000"` | `"samsung_klima_token_192_0_2_70": "placeholder"` |
| `homeconnect_yerel` | `adres`, `"mac": "00:00:00:00:00:00"` | none |
| `dreame`, any vacuum | `adres`, `model` from the driver's table, `"token_adi": "miio_token_<id>"` (the local record shape) | `"miio_token_<id>": "00000000000000000000000000000000"` (32 zeros) |
| `xiaomi_kamera`, `smartthings` | leave these devices out | |

- Cloud drivers cannot be rehearsed. A record without `adres` is a cloud
  record; the server would send whatever sits in `gizli.json` to the
  vendor. The start script refuses such a record.
- **A vacuum registered in the Dreamehome app** has a cloud record in
  the real home (`"baglanti": "dreamehome"`, no `adres`). Rehearse it
  with the local record shape from the table. That proves its id, name,
  room and its routine steps, because a model has the same actions on
  both paths. It proves nothing about the record itself: the real one
  comes from `ev.arac.dreame_giris` ([dreame.md](dreame.md)). Tell the
  human.
- A camera or a SmartThings device has no stand-in. Say that it is
  missing from the rehearsal, and why.
- Do not put a real secret into the copy. Nothing in a rehearsal needs
  one.
- `odalar.json` (rooms) is written exactly as for the real home:
  `{"salon": {"ad": "Living room", "sira": 1}}`.

## Check and start

```
yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py --repo /tmp/haaland-rehearsal
yazilim/.venv/bin/python SKILL_DIR/scripts/rehearsal_home.py /tmp/haaland-rehearsal --run
```

The first command is the offline check of stage 7. In a rehearsal every
made-up value shows as a `REHEARSAL` line; that is expected. So is a
`REHEARSAL` line for a coffee machine (`no profile zip`) and, on a
machine that has no certificate file at the driver's default place, for
a Samsung air conditioner (`no client certificate`): neither file exists
before the real pairing, and neither stops the server. Fix every `ERROR`
line until the summary says `0 error(s)` and the exit code is 0.

The second command checks the copy and then starts its server in the
foreground. It refuses, with exit code 1 and one line per reason, when

- an `adres` is not a documentation or loopback address,
- a record has no `adres`,
- `gizli.json` holds a key of a cloud driver or `ntfy_konu` (phone
  notifications),
- the directory was not made by this script.

`--check` runs only that test. `--port N` picks another port; the default
is 8790, never the live server's 8757. The script prints
`Rehearsal server: http://127.0.0.1:8790` and then the server's own two
start lines. Run it in a second terminal or in the background, and stop
it with Ctrl+C or by its process id.

Then, against port 8790:

```
curl -s http://127.0.0.1:8790/cihazlar
curl -s http://127.0.0.1:8790/odalar
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"baslik": "Good night", "tetik": ["good night"], "adimlar": [{"cihaz": "salon_lamba", "eylem": "kapat"}]}' \
  http://127.0.0.1:8790/rutinler
yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py --repo /tmp/haaland-rehearsal --say 'salondaki lambayı kapat' --say 'good night'
```

`--say` prints which devices or routine each sentence would reach and
sends nothing. The human can open `http://127.0.0.1:8790/` in a browser
on the same machine to see rooms and cards.

Routines are created through this running server exactly as in stage 10
of the skill, with the rehearsal port. Take every step from the device's
`eylemler` in `GET /cihazlar`; the server answers
`{"hata": "1. adım: bu cihazda böyle bir eylem yok"}` (step 1: this
device has no such action) for a step the device cannot do, for example
`kapat` on a vacuum or a Cast speaker. See
[routines.md](routines.md#everything-off).

`POST /rutin/ID` and `POST /soz` **run** the routine. In the copy that
only produces the failures listed below. The same request against the
live server switches every device in the steps: there it needs the
human's yes.

## What you will see

Nothing answers at the made-up addresses, so:

| Request | Answer in a rehearsal |
|---|---|
| `GET /durum/ID` for a light | HTTP 502 `{"hata": "timed out"}` after about two seconds |
| `GET /durum/ID` for a vacuum or an air purifier | HTTP 502, `hata` starts `süpürgeye ulaşılamadı` (could not reach the vacuum) or `temizleyiciye ulaşılamadı` (the purifier) |
| `GET /durum/ID` for a coffee machine | HTTP 502, `hata` says the profile file could not be read (`profil dosyası okunamadı`) |
| `GET /durum/ID` for an air conditioner | HTTP 502: `Samsung klima sertifika dosyasi yok: …` (no certificate file), or `timed out` after 8 s or more on a machine that has the certificate file |
| `GET /durum/ID` for a TV or Cast device | HTTP 200 `{"tamam": true, "durum": {"acik": false, "ulasiliyor": false}}`: no answer is not an error for these two drivers |
| `GET /saglik` after one to two minutes | `sallantida` (failing), then `kopuk` (disconnected), with `hata_ozeti` `cevap vermiyor (zaman aşımı)` (no answer, timed out); `kapali` (off) for a TV or Cast device |
| `POST /rutin/ID`, `POST /soz` with a trigger phrase | HTTP 200 with `"tamam": false` and a `hata` text in every step, and an `ozet` (summary) that says `ama … ulaşamadım` (but could not reach …) |
| `POST /komut` with a sentence | HTTP 200 `{"cevap": "NAME cevap vermedi"}` (NAME did not answer) |
| `GET /onar` | `"onarim": false`, `ev_agi.durum` `ogrenilmedi` (home network not learned) |

These failures are the rehearsal working as intended.

## What the rehearsal server sends

The start script sets these for the server; do not start a rehearsal
copy any other way.

| Setting | Effect |
|---|---|
| `EV_HOST=127.0.0.1` | only this machine can open it |
| `EV_PORT` | the rehearsal port |
| `EV_ONARIM=0` | address repair off: no discovery broadcast, no sweep of the network, nothing learned |
| `EV_ZAMANLAYICI=0` | timed routines never fire by themselves |
| `SES_KONUS_PORT=0` | nothing is forwarded to the voice add-on |
| `HAALAND_DURUM_DIZINI=<copy>/state` | timers and scheduler state stay out of the live server's state directory |

What still leaves the process: a health probe to each made-up address
about once a minute, and one request per state read or action you send.
They are addressed to the documentation range; no device on the home
network is addressed, apart from at most one small packet to the router
(the home-network check, when the router's MAC is not in the neighbour
table). The panel does not ask for the weather; only a weather question or
`GET /hava` makes the server ask the public weather service Open-Meteo,
for the configured location (Istanbul by default).

## From rehearsal to the real home

| From the copy | Into the live home |
|---|---|
| `ev/odalar.json` | copy as it is |
| ids, `ad`, `takma_adlar`, `oda`, `tur`, `simge` of each record | keep; they are the plan |
| every `adres`, `mac`, `hue_id`, `kopru_kimligi`, `parmak_izi`, `token_adi` | replace from the real source: stage 3 for addresses, stage 5 and the stage 4 table for the rest |
| a Dreamehome vacuum's stand-in record | replace the whole record with the one `ev.arac.dreame_giris` prints; keep the id, `ad`, `takma_adlar` and `oda` |
| `ev/gizli.json` | never; pairing tools write the real one |
| routines | create them again through the live server (`POST /rutinler`) with the same bodies |

Then run stage 7 on the live home. `check_home.py` must print no
`REHEARSAL` line there.

## Clean up

Stop the rehearsal server, then delete the copy:

```
rm -rf /tmp/haaland-rehearsal
```

Check that nothing listens any more:
`curl -s -m 2 http://127.0.0.1:8790/cihazlar` prints nothing.
