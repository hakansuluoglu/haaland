# Verifying devices, and reading failures

## Contents

- [Start-up refusals](#start-up-refusals)
- [Health values](#health-values)
- [State and actions over HTTP](#state-and-actions-over-http)
- [A mild test action per device type](#a-mild-test-action-per-device-type)
- [Action errors](#action-errors)
- [Voice sentences](#voice-sentences)

## Start-up refusals

When `cihazlar.json` or `gizli.json` cannot be used, the server prints
one line and exits with code 2:

```
Ev servisi acilamadi — ev/cihazlar.json ya da ev/gizli.json: <cause>
```

("The home service could not start", then the cause.) Where to read it:
layout A `sudo journalctl -u haaland-ev -n 50 --no-pager`, layout B
`docker compose logs --tail 50 ev`, layout C the terminal. systemd does
not retry after exit code 2. On layout A a sixth start within five
minutes is refused (`start-limit-hit`; `./haaland durum` then says
`baslatma siniri doldu`, the start limit is used up, and prints the
command that clears it:
`sudo systemctl reset-failed haaland-ev.service && ./haaland baslat ev`).
Layout A was not run by the authors of this skill.

The server stops at the **first** problem. `check_home.py` reports all of
them at once, offline; use it instead of restarting in a loop.

| Cause text | Meaning | Fix |
|---|---|---|
| `Expecting value: line N column M` or another JSON message | the file is not valid JSON | a missing comma, a trailing comma, a quote |
| `cihaz 'ID' icin zorunlu alan eksik: tur` | required field missing in record ID | add `ad`, `oda`, `tur`, `surucu` |
| `bilinmeyen surucu: NAME (cihaz: ID)` | unknown driver name | spelling; see drivers.md; no driver means remove the record |
| `Hue eslestirilmemis (gizli.json'da hue_anahtar yok)` | Hue not paired | [hue.md](hue.md) |
| `hue cihazi icin hue_id gerekli` | `hue` record without `hue_id` or `adres` | paste the tool's draft unchanged |
| `TV eslestirilmemis: once python -m ev.arac.webos_esle <ip> calistir` | TV not paired | [lg-webos.md](lg-webos.md) |
| `Samsung klima eslestirilmemis (gizli.json'da samsung_klima_token_… yok)` | air conditioner not paired, or `token_adi` does not match the stored key | [samsung-ac.md](samsung-ac.md) |
| `ev/gizli.json'da miio_token_… gerekli` | Xiaomi token missing, or `token_adi` names a key that does not exist | [xiaomi.md](xiaomi.md) |
| `miio cihazi icin token_adi gerekli` | `miio` record without `token_adi` or `adres` | paste the tool's draft |
| `… modeli tabloda yok` | the model is not in the driver's table | no driver for this model: `writing-device-drivers` |
| `ev/gizli.json'da smartthings_token gerekli` | SmartThings token missing | [smartthings.md](smartthings.md) |
| `cast cihazi icin adres (IP) gerekli`, `webos cihazi icin adres (IP) gerekli` | a `cast` or `webos` record without `adres` | add the address |
| `dreame (dreamehome): kayitta model gerekli` | cloud vacuum record without `model` | [dreame.md](dreame.md) |
| `kamera icin adres gerekli`, `kamera icin model gerekli` | camera record incomplete | [xiaomi.md](xiaomi.md#camera) |

Not refused at start, so they surface later as a disconnected device:
a missing `adres` on a `wiz` or `yeelight` record, a placeholder address,
a missing coffee machine profile, a missing air conditioner certificate,
a `smartthings_token` that still holds a sentence. `check_home.py`
catches these. A wrong `hue_id`, a wrong address and a secret the device
rejects pass both the checker and the start; only a state read finds
them.

A missing `cihazlar.json` is not an error: the server starts with an
empty home.

## Health values

`GET /saglik` returns one object per device id. It contains no address
and no identity.

| `durum` | Meaning | What to do |
|---|---|---|
| `bekliyor` | not probed yet since start | wait ten seconds |
| `tamam` | answers | nothing |
| `sallantida` | failed once or twice; retried every 20 seconds | wait a minute |
| `kopuk` | three failures in a row | read `hata_ozeti` (short reason); see below |
| `kapali` | a TV or Cast device that does not answer: switched off, **or at a wrong address**. `ulasiliyor` (reachable) is `false`; no alarm is raised | nothing if it is off; see below |
| `yanlis_cihaz` | another device answers at the registered address | the address moved: [address-repair.md](address-repair.md) |
| `ag_yok` | the device was **not probed**, because the server has not verified that it is on the home network | read `GET /onar` → `ev_agi`; address-repair.md |

On a fresh server with address repair on (the default), every local
device shows `ag_yok` until the home network is learned. That is not a
device problem. State reads and actions still work in that phase, so
verify with those and come back to health after stage 9 of the skill.
With repair off (`EV_ONARIM=0`) devices are probed regardless.

**TVs and Cast devices: `kapali` is not a verdict.** The `webos` and
`cast` drivers do not treat "no answer" as a fault, so that a TV in
standby raises no alarm. What you see instead:

- `/saglik` shows `kapali` when nothing answers, whether the device is
  off or the address is wrong, with address repair on or off (observed
  with repair off at an address where nothing exists);
- `GET /durum/ID` then answers HTTP 200
  `{"tamam": true, "durum": {"acik": false, "ulasiliyor": false}}`
  (observed);
- `tamam` in `/saglik` means the device answered at that address. For
  the TV that includes the stored key. From the source, not seen on a
  device.

The proof of the address is a state read while the human has the device
switched on: the state then carries `"acik": true` and `ses` (volume).
A device that is on and still reads `"ulasiliyor": false` has a wrong
address. A TV that answers but is in standby reads `{"acik": false}`
without `ulasiliyor` (from the source).

Other fields: `kopuk` (true after three failures), `hata` (raw last
error), `hata_ozeti` (short Turkish reason: `cevap vermiyor (zaman
aşımı)` no answer, timed out; `ağda bulunamadı` not found on the network;
`bağlantıyı reddetti` connection refused), `son_basari` (last success,
epoch seconds), `ardisik_hata` (failures in a row), `onarim` (last
address repair or warning for this device).

Probe intervals: local devices every 60 seconds, the Samsung air
conditioner every 120, SmartThings every 300. A device is `kopuk` about
two minutes after it stops answering.

`kopuk` right after adding a device usually means: wrong address, the
device is switched off at the wall, Yeelight "LAN Control" off, or the
server machine is on another network than the device.

## State and actions over HTTP

Run these on the server machine. From another computer the same paths
work with the server's address, subject to the access rules in
`setting-up-haaland`.

```
curl -s http://127.0.0.1:8757/cihazlar           # devices, their actions
curl -s http://127.0.0.1:8757/durum/ID           # read state
curl -s -X POST http://127.0.0.1:8757/eylem/ID/ACTION
curl -s -X POST -H 'Content-Type: application/json' -d '{"deger": VALUE}' http://127.0.0.1:8757/eylem/ID/ACTION
```

- `GET /cihazlar` is an object keyed by device id. Each device has
  `eylemler` (actions): a list of `{"ad": name, "deger": true|false,
  "not": hint}`. `deger: true` means the action takes a value.
- `GET /durum/ID` answers `{"tamam": true, "durum": {…}}`. For lights the
  state has `acik`, `parlaklik`, `renk`, `renk_sicakligi`. For a TV or
  Cast device that does not answer it is `{"acik": false, "ulasiliyor":
  false}` and still `"tamam": true`.
- `POST /eylem/ID/ACTION` answers `{"tamam": true}`. A value goes in the
  body as `{"deger": …}`.
- When the driver fails, both answer HTTP 502 with `{"hata": "…"}`, for
  example `{"hata": "timed out"}`.
- HTTP 404: `bilinmeyen cihaz` (unknown device; `GET /durum`),
  `bilinmeyen cihaz: ID` (`POST /eylem`) or `bilinmeyen eylem: ACTION`
  (unknown action). HTTP 400: `'ACTION' bir değer ister` (the
  action wants a value): send `{"deger": …}`.
- To pretty-print a long answer: append `| python3 -m json.tool`.

`{"tamam": true}` means the driver sent the command and the device did
not object. It does not prove the device did it. Ask the human, and read
the state again.

## A mild test action per device type

Always state first. Then at most one action, announced, with a yes from
the human, and put things back.

| Type | Mild test | Never as a test |
|---|---|---|
| light (`wiz`, `yeelight`, `hue`) | `ac` then `kapat` on a light the human looks at, in the daytime | any light in a room where someone sleeps |
| Cast speaker, soundbar | `sessiz` then `sesi_ac` (mute, unmute) | `ses`, `ses_yukselt` |
| LG TV | `bildirim` with a short text (shows a message on screen), TV already on | `ac`, `kapat`, `ses`, `uygulama` |
| air conditioner | `sicaklik_ayarla` with the target it already has | `ac`, `mod` |
| air purifier | `ekran` or `uyari_sesi` with the value it already has | `mod`, `favori_hiz` at night |
| robot vacuum | none; state read only | `supur`, `oda_temizle` |
| coffee machine | none without the human at the machine; then `ac` (it rinses) | `icecek`, `favori` |
| camera | none; state read only | `ac`, `kapat`, `gosterge` |
| SmartThings device | depends on the device; ask | |

When the human wants a real test of a "never" action, they ask for it,
they are in the room, and you repeat what will happen before sending it.

## Action errors

`hata` carries the driver's own message: Turkish where the driver wrote
it, the operating system's English text otherwise. `/saglik` shows the
same failure translated in `hata_ozeti`. The first five rows were
observed against addresses where nothing answers; the others are from
the source.

| Text contains | Meaning |
|---|---|
| `timed out` (`cevap vermiyor (zaman aşımı)` in health) | no answer: device off, wrong address |
| `süpürgeye ulaşılamadı`, `temizleyiciye ulaşılamadı` | the vacuum (local path) or the air purifier did not answer: off, off the Wi-Fi, or its address changed |
| `profil dosyası okunamadı`, `sertifika dosyasi yok` | the coffee machine's profile zip or the air conditioner's certificate file is not where the record says |
| `televizyona ulasilamadi (kapali olabilir)`, `soundbar'a ulasilamadi (kapali ya da agda degil)` | an action was sent to a TV or Cast device that does not answer: off, or a wrong address |
| `bir değer ister` (HTTP 400) | the action takes a value and none was sent: add `{"deger": …}` |
| `sürücü iç hatası` (HTTP 502) | driver internal error: a defect in the driver, not in the record. Report it with the action name |
| `Connection refused` (`bağlantıyı reddetti` in health) | the port is closed: Yeelight LAN Control off, wrong device at that address |
| `token yanlış` | Xiaomi token no longer valid: the device was re-added in the app |
| `desteklemiyor` | the device cannot do this (colour on a white-only bulb); not a fault |
| `Ev ağında değilim; cihazlara ulaşamam` (HTTP 503) | the server is sure it is **not** on the home network: [address-repair.md](address-repair.md) |
| `Kahve yalnız evdeyken başlatılır` (HTTP 403) | drinks start only from a device on the home network |
| `TV'nin MAC adresi kayitli degil` | run the TV pairing tool again with the TV on |

For anything else: translate the message for the human, then read the
header comment of `ev/suruculer/<driver>.py`. Each header ends with a
list of what was not tried on real hardware and where to look first.

## Voice sentences

First look, without switching anything. `check_home.py --say` runs a
sentence through the server's own grammar and prints what it would
reach:

```
yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py --say 'salondaki lambayı kapat' --say 'ışıkları kapat'
```

```
What each sentence would reach (nothing is sent):
  'salondaki lambayı kapat' -> action kapat on 3 device(s): hue_salon_serit, salon_lamba_1, salon_lamba_2
  'ışıkları kapat' -> action kapat on 4 device(s): hue_salon_serit, salon_lamba_1, salon_lamba_2, yatak_lamba
```

How the grammar picks its targets:

- A sentence that carries a device's `ad` or one of its `takma_adlar`
  reaches that device only: `lambayı aç` (switch the lamp on) reaches
  the one device with the alias `lamba`.
- A sentence with only a type word reaches **every device of that
  type**: `ışık` and `lamba` (light, lamp) mean all records with
  `tur: "isik"`. A room word narrows it to that room: `salondaki lambayı
  kapat` (the lamp in the living room, off) switches off every light in
  `salon` when no device there is called `lamba`.
- The grammar is Turkish. An English sentence prints `no match` unless
  it is one of the fixed whole-sentence patterns ("turn off the lights";
  `registry-fields.md`, "Naming for the panel and for voice").

Give each device a name or alias people really say, run `--say` again,
and read the target list back to the human.

The live path is `POST /komut`. It **acts on devices**, on every target
at once, so the consent rule applies to the whole target list:

```
curl -s -X POST --data-binary 'salondaki lambayı kapat' http://127.0.0.1:8757/komut
```

It answers HTTP 200 with `{"cevap": "tamam"}`, or HTTP 404 with
`{"hata": "eslesme yok"}` (no match). When targets fail the answer is
still HTTP 200. Some failed: `{"cevap": "tamam — ama Salon şeridi cevap
vermedi"}` (ok, but Salon şeridi did not answer). All failed:
`{"cevap": "Salon şeridi cevap vermedi"}`, without `tamam`. A device
that has no such action, or whose driver says it cannot do it (colour on
a white-only bulb), is named with `bunu yapamıyor` (cannot do this), for
example `{"cevap": "Soundbar bunu yapamıyor"}` for `soundbarı kapat`.
Read the text, not the status code.

The voice add-on itself is the `setting-up-voice` skill; it has its own
dry run for the layers in front of this grammar (music, voice, chat).
