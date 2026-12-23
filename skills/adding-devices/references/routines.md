# Routines

A routine is a named list of steps (device, action, optional value). It
runs when someone says one of its trigger phrases, presses it in the
panel, or, with a `zaman` (time) block, by itself at a clock time or
relative to sunrise or sunset.

## Contents

- [Create through the server](#create-through-the-server)
- [Fields](#fields)
- [Everything off](#everything-off)
- [Timed routines](#timed-routines)
- [Conditions](#conditions)
- [When a timed routine does not fire](#when-a-timed-routine-does-not-fire)
- [Run, change, delete](#run-change-delete)
- [The file format](#the-file-format)
- [Limits](#limits)

## Create through the server

While the server runs, use the API. The server holds routines in memory
and rewrites `ev/rutinler.json` on every save; a hand edit made meanwhile
is lost. The API also validates against the real devices. "The server"
is the live one, or the server of a rehearsal copy on its own port
([rehearsal.md](rehearsal.md)); there is no way to create a routine
without one of the two running.

```
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"baslik": "Good night", "tetik": ["good night", "iyi geceler"], "adimlar": [{"cihaz": "salon_lamba", "eylem": "kapat"}, {"cihaz": "tv", "eylem": "kapat"}]}' \
  http://127.0.0.1:8757/rutinler
```

- The header `Content-Type: application/json` is required. Without it:
  HTTP 415, `{"hata": "govde application/json olmali"}` (the body must be
  application/json).
- Success: HTTP 201 and `{"tamam": true, "kimlik": "good_night",
  "rutin": {…}}`. The id (`kimlik`) is made from the title: lower case,
  Turkish letters to ASCII, everything else `_`.
- Failure: HTTP 400 with `{"hata": "…"}`, naming the step:
  `1. adım: bilinmeyen cihaz` (step 1: unknown device),
  `1. adım: bu cihazda böyle bir eylem yok` (this device has no such
  action). Unknown fields, wrong types and values out of range are
  rejected. Nothing is saved when one step is rejected.
- The panel has an editor for the same thing. A human who prefers it can
  build routines there.

## Fields

| Field | Required | Meaning |
|---|---|---|
| `baslik` | yes | title shown in the panel |
| `tetik` | no, default `[]` | spoken phrases that start it; any language |
| `adimlar` | yes | steps, run in order: `{"cihaz": ID, "eylem": ACTION, "deger": VALUE}`; `deger` only for actions that take one |
| `zaman` | no | makes it a timed routine |
| `kosul` | no | per-device condition |

Which actions a device has, and which take a value: the `eylemler` list
of the device in `GET /cihazlar`. Not allowed as steps: the coffee
machine's `icecek` and `favori`, and actions the driver marks as not for
routines (for example the vacuum's room cleaning). They are answered with
the same `bu cihazda böyle bir eylem yok`.

Film-mode fields (`mod_baslat`, `mod_bitir`, `mod_bitis`,
`mod_en_cok_saat`, `surekli`, `modda_da_kos`) exist for routines that
hold a state until another routine ends it. They are described in
`ev/README.md` under "Aktif mod"; `ev/rutinler.ornek.json` has a working
pair (`film_modu`, `film_bitti`).

## Everything off

"Switch everything off" is the most common first wish, and no single
action does it. Two drivers have no `kapat` (switch off) at all, and for
some devices "off" is not what the human means. Go through the devices
one by one, read the plan back, and let the human decide each line.

| Device (`surucu`) | Step for "off" | Ask the human |
|---|---|---|
| light (`wiz`, `yeelight`, `hue`) | `kapat` | which lights stay on (hall, child's room) |
| LG TV (`webos`) | `kapat` | nothing |
| air conditioner (`samsung_klima`), SmartThings device | `kapat` | whether it should run through the night instead |
| air purifier (`miio`) | `kapat`, or `mod` with `uyku` (sleep mode) | off, or quiet through the night |
| coffee machine (`homeconnect_yerel`) | `kapat` (standby; refused while a drink is made) | whether it is in the routine at all |
| Cast speaker or soundbar (`cast`) | no `kapat`. `sessiz` (mute) or `durdur` (stop what is being cast) | which of the two. After `sessiz` somebody has to unmute: `sesi_ac` in a morning routine, or by hand |
| Dreame vacuum (`dreame`) | no `kapat`. `sarja_gonder` (return to dock) or `durdur` (stop where it stands) | which of the two. `sarja_gonder` sends a cleaning vacuum home; `durdur` leaves it standing in the room |
| camera (`xiaomi_kamera`) | `kapat` exists, through the vendor cloud | whether the camera should be off at night at all: when in doubt, leave it out |

- A device left out of the routine is not touched. Say which ones are.
- One failing step does not stop the others. A Cast device that does not
  answer (many leave the network in standby) fails `sessiz` and `durdur`
  with `soundbar'a ulasilamadi (kapali ya da agda degil)` (could not
  reach it; off or not on the network), and the routine's summary then
  names it. Tell the human that this is what a soundbar in standby looks
  like in a night routine.
- The table was built from each driver's action list. The steps of the
  local drivers were accepted by `POST /rutinler` on a rehearsal copy;
  the camera and SmartThings rows come from the action list only. What a
  real device does with a step (a docked vacuum with `sarja_gonder`, a
  soundbar in standby) was not tried on hardware.

## Timed routines

```json
{"baslik": "Evening light", "tetik": [],
 "adimlar": [{"cihaz": "salon_lamba", "eylem": "parlaklik", "deger": 60}],
 "zaman": {"tur": "gun_batimi", "kayma_dk": -20},
 "kosul": {"salon_lamba": "kapaliysa"}}
```

| `zaman` field | Value | Meaning |
|---|---|---|
| `tur` | `gun_batimi` (sunset), `gun_dogumu` (sunrise), `saat` (clock) | required |
| `kayma_dk` | whole number, -180 to 180 | offset in minutes for sun events; negative is before. Default 0 |
| `saat` | `"HH:MM"`, 24-hour, leading zero | required with `tur: "saat"` |
| `gunler` | any of `pzt` `sal` `car` `per` `cum` `cmt` `paz` (Monday to Sunday) | default every day |
| `gec_kalma_dk` | whole number, 0 to 720 | how many minutes late a missed moment may still fire. Default 240; `0` means on time only |

Sunrise and sunset are computed on the server from `EV_KONUM` (latitude
and longitude); no internet is needed. The default location is Istanbul:
if the human lives elsewhere and the setting was not changed, sunset
routines fire at the wrong time. Check, read-only:

```
yazilim/.venv/bin/python -m ev.arac.gunes
yazilim/.venv/bin/python -m ev.arac.gunes --gun 30
```

The first line prints `Konum:` (location) and `Saat dilimi:` (time zone),
then a table of `Doğuş` (sunrise) and `Batış` (sunset) per day, then
`Zamanlı rutinler:` (timed routines) with the next firing and its latest
catch-up time. Wrong location or time zone: `setting-up-haaland`,
settings. On layout A run it through `arac.sh` so it uses the service's
settings.

`GET /rutinler` shows `sonraki` for a timed routine: the next firing in
epoch seconds, or `null` when the scheduler is off or nothing fires in
the next eight days.

## Conditions

`"kosul": {"ID": "aciksa"}` (if on) or `"kapaliysa"` (if off): all steps
of that device in this routine run only if the device is in that state
when the routine starts. The device must appear in the steps.

Why it matters for lights: `parlaklik`, `renk` and `renk_sicakligi`
switch a light on when it is off. "Dim at 1 am" without a condition
lights every lamp at 1 am. With `"aciksa"` a lamp that is off stays off.

A device whose state cannot be read gets no command; the step reports
`durumu okunamadı, adım atlandı` (state unreadable, step skipped).

## When a timed routine does not fire

In order of likelihood:

1. **The home network is not verified.** A timed routine fires only when
   `GET /onar` shows `ev_agi.evde: true`. Not learned yet, another
   network, a VPN that carries all traffic: it waits and, after
   `gec_kalma_dk`, gives up for that day. See
   [address-repair.md](address-repair.md). A routine started by hand or
   by voice is not bound by this.
2. The server machine was asleep or off beyond the catch-up window.
3. It already fired today. Each timed routine fires at most once per day,
   even if its time is changed that day.
4. It was created after today's moment. A routine added at 09:30 with
   time 08:00 first fires tomorrow.
5. The condition was not met: that is a normal, silent skip.
6. `EV_ZAMANLAYICI=0` is set: the scheduler is off.

The server's log has a line starting `zamanlayici:` for every firing,
skipped step and missed moment.

Warn the human about late catch-up: a sunset routine with the default
240 minutes may fire late in the evening on a machine that sleeps. On a
laptop, give it a shorter `gec_kalma_dk`. On an always-on box this does
not arise.

## Run, change, delete

```
curl -s http://127.0.0.1:8757/rutinler                         # list
curl -s -X POST http://127.0.0.1:8757/rutin/good_night         # run now
curl -s -X POST -H 'Content-Type: application/json' -d '{…}' http://127.0.0.1:8757/rutinler/good_night   # replace
curl -s -X POST http://127.0.0.1:8757/rutinler/good_night/sil  # delete
```

- Running answers `{"ozet": "good night — tamam", "adimlar": […]}` with
  `tamam` and `hata` per step. One failing device does not stop the
  others.
- **The answer is HTTP 200 even when every step failed.** Do not test the
  status code. A step that failed has `"tamam": false` and a `"hata"`
  text, and `ozet` (summary) changes to `good night — ama Salon lambası'a
  ulaşamadım` (but could not reach Salon lambası). Success is: every
  entry of `adimlar` has `"tamam": true`.
- Running a routine switches every device in its steps. Ask first, and
  say which.
- Replace takes the same body as create.
- Say it: `curl -s -X POST -H 'Content-Type: application/json' -d
  '{"metin": "good night"}' http://127.0.0.1:8757/soz` matches trigger
  phrases the way the voice path does, and **runs the routine**: the
  same consent as for `POST /rutin/ID`. It answers
  `{"eslesti": true, "cevap": "good night — tamam"}` (`eslesti`:
  matched), and like the run request HTTP 200 with an `ama … ulaşamadım`
  text when steps failed. To see what a phrase would start without
  starting it: `check_home.py --say 'good night'`.

## The file format

`ev/rutinler.json` is an object keyed by routine id. It differs from the
API body in one name: the steps are called `eylemler`, not `adimlar`.

```json
{
  "good_night": {
    "baslik": "Good night",
    "tetik": ["good night"],
    "eylemler": [{"cihaz": "salon_lamba", "eylem": "kapat"}]
  }
}
```

Edit the file by hand only while the server is stopped, then check it
with `check_home.py` (it validates routines with the server's own rules)
and start the server. The server keeps the previous version as
`rutinler.json.yedek` (backup) when it saves.

`ev/rutinler.ornek.json` holds six examples. Its device ids are the ones
from `cihazlar.ornek.json`; copying it unchanged gives "unknown device"
for every id the home does not have.

## Limits

- Nothing fires while the server machine is off, asleep or away from
  home.
- A condition looks at one state read. A lamp that reports "on" while its
  wall switch is off counts as on.
- Sun times are for a flat horizon: hills, buildings and clouds are not
  in the calculation. That is what `kayma_dk` is for.
- Trigger phrases are matched as written, without tolerance for other
  spellings; only spaces, punctuation and letter case are ignored
  ("Goodnight." matches "good night"). Case follows Turkish rules: a
  capital I becomes ı, so an all-capitals "GOOD NIGHT" does not match.
  Give two or three variants people really say.
- An English wrapper around a trigger also starts the routine: with the
  trigger "movie mode", "start movie mode", "turn on movie mode" and
  "switch movie mode on" do. "turn off movie mode" and "stop movie mode"
  start only a routine whose trigger is "movie mode off", never the one
  that switches things on; without such a trigger the sentence goes on to
  the device commands.
