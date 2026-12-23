# Trial run: the driver behind a server

The unit tests replace the driver's network seam. They never run its real
socket code, the server's dispatch or the panel. A trial server does. Two
kinds of run use the same server:

| Run | The device is | Needs | Proves |
|---|---|---|---|
| Rehearsal | a fake on `127.0.0.1` | nothing: no hardware, no human | The driver's real network code, the registry record, the HTTP API and the panel fit together. |
| Real run | the human's device | the human next to it and a machine on the home network | The fact sheet is right. |

A rehearsal does not replace the real run: the fake is written from the same
fact sheet as the driver, so a wrong fact passes. A driver that only had a
rehearsal is untried on hardware. Say so in its docstring and to the human.

## Contents

- [Rules for both runs](#rules-for-both-runs)
- [The trial server](#the-trial-server)
- [The requests](#the-requests)
- [Rehearsal against a loopback fake](#rehearsal-against-a-loopback-fake)
- [Real run](#real-run)
- [What the answers look like](#what-the-answers-look-like)
- [Which checks apply](#which-checks-apply)

## Rules for both runs

- Work in the development checkout, never in the running install. The trial
  `ev/cihazlar.json` holds only the trial device. It is git-ignored.
- Use a port nothing listens on. `8790` in the commands is an example.
  Taken by default: `8757` (the home's server), `8780` (the demo), `8758`
  and `8759` (the voice listener). A start on a taken port fails at once
  with `OSError: ... Address already in use` and harms nothing; choose
  another port. Where `lsof` is installed, `lsof -i tcp:8790` prints
  nothing when the port is free.
- Stop only what you started: Ctrl+C in its terminal, or `kill` with its
  PID. Never `pkill` or `killall` by name: the home's real server and other
  sessions' servers run under the same command name.
- The commands write `yazilim/.venv/bin/python`, the checkout's own
  environment (stage 1). In a checkout that came with another interpreter,
  use that one.
- Keep the fake, the logs and the PID files in a scratch directory outside
  the checkout. The commands below call it `TRIAL_DIR`:

  ```
  TRIAL_DIR="$(mktemp -d)"; echo "$TRIAL_DIR"
  ```

  If your shell does not keep variables from one command to the next, use
  the printed path in place of `$TRIAL_DIR`.

## The trial server

From the checkout root, in a terminal of its own:

```
EV_PORT=8790 EV_ONARIM=0 EV_ZAMANLAYICI=0 SES_KONUS_PORT=0 \
  HAALAND_DURUM_DIZINI="$(mktemp -d)" \
  yazilim/.venv/bin/python -m ev.sunucu
```

It listens on this machine only (`127.0.0.1`). `EV_ONARIM=0` switches
address repair off, so the trial server never probes or sweeps the network.
`EV_ZAMANLAYICI=0` switches timed routines off. `SES_KONUS_PORT=0` cuts the
link to the voice listener. `HAALAND_DURUM_DIZINI` keeps its state files out
of the home's state directory. Ctrl+C stops it. The server takes no
command-line options: `python -m ev.sunucu --help` lists the `EV_*`
variables, and any argument (such as `--port 8790`) exits with code 2.

An agent's shell often cannot keep a terminal open. Then start it in the
background, keep its PID in a file, and stop it by that PID:

```
EV_PORT=8790 EV_ONARIM=0 EV_ZAMANLAYICI=0 SES_KONUS_PORT=0 \
  HAALAND_DURUM_DIZINI="$TRIAL_DIR" PYTHONUNBUFFERED=1 \
  yazilim/.venv/bin/python -m ev.sunucu > "$TRIAL_DIR/sunucu.log" 2>&1 &
echo $! > "$TRIAL_DIR/sunucu.pid"

kill "$(cat "$TRIAL_DIR/sunucu.pid")"
```

- `PYTHONUNBUFFERED=1` makes the log appear at once. Without it the log of
  a background server stays empty; that is not a fault.
- The server is ready when the log shows `Ev sunucusu  (Ctrl+C ile durdur)`
  or when `curl -s http://127.0.0.1:8790/surum` answers.
- The PID file is the way to stop it. If the PID was lost, find the
  process by the port you chose, not by name: where `lsof` is installed,
  `lsof -ti tcp:8790 -sTCP:LISTEN` prints the PID of the listener.
- Afterwards `curl -s --max-time 2 http://127.0.0.1:8790/surum` must print
  nothing.

## The requests

`deneme` (trial) is the device id in the trial registry. `ACTION` is one of
the driver's actions that takes a value; leave that request out when there
is none.

```
curl -s http://127.0.0.1:8790/durum/deneme
curl -s -X POST http://127.0.0.1:8790/eylem/deneme/ac
curl -s -X POST http://127.0.0.1:8790/eylem/deneme/kapat
curl -s -X POST -H 'Content-Type: application/json' -d '{"deger": 40}' \
  http://127.0.0.1:8790/eylem/deneme/ACTION
curl -s -X POST -H 'Content-Type: application/json' -d '{"deger": "abc"}' \
  http://127.0.0.1:8790/eylem/deneme/ACTION
curl -s http://127.0.0.1:8790/saglik
curl -s http://127.0.0.1:8790/cihazlar
```

Read `durum` again after every action. `GET /cihazlar` shows the action list
and the control the panel draws for each.

The spoken-command path can be tried without the voice add-on: `POST /komut`
takes the Turkish sentence as plain text. "Deneme" is the trial record's
`ad`; `denemeyi kapat` means "switch Deneme off".

```
curl -s -X POST --data-binary 'denemeyi kapat' http://127.0.0.1:8790/komut
# {"cevap": "tamam"}
```

The panel itself is `http://127.0.0.1:8790/` in a browser on that machine.
An agent without a browser window can take a picture and look at it: the
sibling skill `customizing-the-panel`, in the directory next to this one,
has a script for that (needs Chrome, Chromium, Edge or Brave):

```
python3 SKILL_DIR/../customizing-the-panel/scripts/panel_shots.py \
  --url http://127.0.0.1:8790/ --out "$TRIAL_DIR/shots" --open deneme
```

It writes one PNG per size with the device's sheet open and prints the
file names. If that directory is missing (this skill was copied without its
siblings), skip the picture. Without any browser,
`curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8790/` printing
`200` is the minimum.

## Rehearsal against a loopback fake

1. Copy the fake device of your transport out of the skill, to a directory
   **outside** the checkout, and rewrite its messages from your fact sheet.
   Each speaks its template driver's invented protocol.

   | Transport | Fake | Prints per request |
   |---|---|---|
   | HTTP | `assets/sahte_priz.py` | `GET  /status`, `POST /relay {'on': True}` |
   | UDP | `assets/sahte_ampul.py` | `UDP  {"cmd": "set", "on": true}` |

   ```
   cp SKILL_DIR/assets/sahte_priz.py "$TRIAL_DIR/sahte.py"
   ```

   For another transport (TCP lines, TLS) write the fake yourself on the
   same pattern: bind to `127.0.0.1`, take `--port`, print the address
   line and one line per request.

2. Start it, in its own terminal or in the background like the server. It
   binds to `127.0.0.1` only, picks a free port and prints it. Keep the
   binding: a fake that listens on the home network is a device anybody
   there can talk to.

   ```
   python3 "$TRIAL_DIR/sahte.py"
   # sahte priz: 127.0.0.1:56325  ("adres": "127.0.0.1", "port": 56325)
   ```

3. Write the trial `ev/cihazlar.json` with that address and port, and the
   `tur` you chose in stage 4 (`"isik"` for a light):

   ```json
   {"deneme": {"ad": "Deneme", "oda": "salon", "tur": "priz",
               "surucu": "acme_priz", "adres": "127.0.0.1", "port": 56325}}
   ```

   The driver must read `port` from the record for this to work. Both
   templates do (`self.cihaz.get("port", PORT)`), and so does the minimal
   driver in contract.md. The server treats a record with a loopback address
   like any other local device. A development checkout has no learned home
   network (`ev/ogrenilen.json` is absent), so the server does not answer
   503 there, unless the machine has no network connection at all.

4. Start the trial server and send the requests.
5. Read the fake's output. Each action must show exactly the request the
   fact sheet says, once. A rejected value must show no request at all.
6. Stop the fake (Ctrl+C or its PID) while the server runs. `GET /durum`
   now answers 502 (it may repeat the last state for up to 4 s: the status
   is cached for half the poll interval, and an action clears the cache).
   `GET /saglik` shows `sallantida` (shaky) within about a minute and
   `kopuk` (disconnected) within about two. Start the fake again on the
   same port (`--port 56325`): `durum` works at once and `/saglik` is back
   to `tamam` within about a minute, with no server restart.
7. Stop the server and the fake. Delete the trial `ev/cihazlar.json`.
8. Address repair is not part of this run: a loopback record is never
   probed. Its rehearsal is the engine test in
   [address-repair.md](address-repair.md#rehearsal-the-strategy-inside-the-real-engine).

Measured with both templates against their fakes: `sallantida` within
50 s, `kopuk` within 90 s, `tamam` again 20 to 62 s after the fake came
back. An error answer of `GET /durum` is cached for a few seconds like a
good one. A stopped fake answers "connection refused" at once, also over UDP
on the loopback address. A real device that is unplugged gives a timeout
instead, after the driver's own timeout.

## Real run

The human is next to the device and has agreed (the question is in stage 10
of SKILL.md). The machine is on the home network.

1. Pair if the device needs a secret: the human runs the tool from stage 7.
   It writes `ev/gizli.json` in the development checkout.
2. Write the trial `ev/cihazlar.json` with only the new device and the
   fields the driver needs:

   ```json
   {"deneme": {"ad": "Deneme", "oda": "salon", "tur": "priz",
               "surucu": "acme_priz", "adres": "ADDRESS"}}
   ```

3. Start the trial server.
4. Send the requests one at a time. Before each one that changes the
   device, say what will happen; after it, ask what the human saw.
5. Let the human use the device's tile and sheet in the panel.
6. Ask the human to unplug the device, watch `/saglik` as in step 6 of the
   rehearsal, then plug it in again.
7. Stop the server. Delete the trial `ev/cihazlar.json` and `ev/gizli.json`,
   or keep them out of every message and commit.

## What the answers look like

From a rehearsal of the plug template (`led` is its value action):

```
GET  /durum/deneme                  200 {"tamam": true, "durum": {"acik": false, "guc_w": 0.0, "led": 40}}
POST /eylem/deneme/ac               200 {"tamam": true}
POST /eylem/deneme/led {"deger": 40}     200 {"tamam": true}
POST /eylem/deneme/led {"deger": "abc"}  502 {"hata": "led sayi olmali (gelen: 'abc')"}
POST /eylem/deneme/led  (no body)        400 {"hata": "'led' bir değer ister"}
POST /eylem/deneme/ac  {"deger": 5}      502 {"hata": "AcmePrizSurucu.ac() takes 1 positional argument but 2 were given"}
POST /eylem/deneme/yok              404 {"hata": "bilinmeyen eylem: yok"}
GET  /durum/deneme, device gone     502 {"hata": "<urlopen error [Errno 61] Connection refused>"}
```

From a rehearsal of the bulb template (UDP):

```
GET  /durum/deneme                  200 {"tamam": true, "durum": {"acik": false, "parlaklik": 40, "renk": null, "renk_sicakligi": 4000}}
POST /eylem/deneme/parlaklik {"deger": 70}       200 {"tamam": true}       fake: UDP  {"cmd": "set", "on": true, "bri": 70}
POST /eylem/deneme/renk {"deger": "#400000"}     200 {"tamam": true}       fake: UDP  {"cmd": "set", "on": true, "rgb": [255, 0, 0]}
GET  /durum/deneme                  200 {"tamam": true, "durum": {"acik": true, "parlaklik": 70, "renk": "#ff0000", "renk_sicakligi": null}}
POST /komut  denemeyi mavi yap      200 {"cevap": "tamam"}                 fake: UDP  {"cmd": "set", "on": true, "rgb": [0, 0, 255]}
GET  /durum/deneme, fake stopped    502 {"hata": "[Errno 61] Connection refused"}
POST /eylem/deneme/ac, a socket on that port that never answers   502 {"hata": "timed out"}  (after the driver's 2 s)
```

The number in `[Errno 61]` differs between operating systems; the words
`Connection refused` do not.

`GET /saglik` answers one object per device. The fields to read are `durum`
(`tamam`, `sallantida`, `kopuk`), `ulasiliyor` (reachable, a bool) and
`hata_ozeti` (a short Turkish reason such as `bağlantıyı reddetti`,
connection refused; it carries no address).

## Which checks apply

The checklist of stage 10 is written for a driver with on, off, a status and
at least one action that takes a value. Skip a line that has no counterpart:

| The driver | Skip |
|---|---|
| has no action that takes a value | the "wrong value gives 502" line and the `{"deger": ...}` request |
| has `ac = None` and `kapat = None` | the on/off requests; try its own actions instead |
| is a cloud driver (no `adres`) | the rehearsal (the fake stands in for a device on the network, not for a vendor's cloud) and the unplug line when the device cannot be taken offline |
| is a quiet driver (`saglik()` returns `surucu.KAPALI`) | `sallantida` and `kopuk` in the unplug line: `/saglik` shows `kapali` instead |
| was only rehearsed | "the human looking at the device": compare `durum` with the fake's output instead |
