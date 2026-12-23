---
name: writing-device-drivers
description: Adds support to Haaland (a self-hosted smart-home server) for a device that no existing driver can control. Decides whether a new driver is needed at all, researches the device's local or cloud control path with the owner's consent and within licence limits, then writes, tests and registers a driver in ev/suruculer against the Surucu contract, so the device appears in the web panel, the HTTP API, routines and voice chat. Use when the user says a device is "not supported", "has no driver" or "does not show up in Haaland", asks to "add support for" a brand or model (smart plug, bulb, TV, air conditioner, vacuum, sensor), wants to "write a driver" or an "integration" for Haaland, port a protocol from another open-source project, add a new action to an existing driver, add a pairing tool or address repair for a device, or contribute a driver upstream. Not for devices an existing driver already covers; the adding-devices skill handles those.
license: MIT
compatibility: Needs a shell, git, Python 3.13 or newer and a clone of the Haaland repository with its requirement files installed. Trying the driver on the real device needs the human next to it and a machine on the same home network.
metadata:
  repository: https://github.com/hakansuluoglu/haaland
---

# Writing a device driver for Haaland

Haaland is a home server (`python -m ev.sunucu`) that talks to smart-home
devices directly. A driver is one Python class in `ev/suruculer/` (drivers).
It turns a small fixed contract (on, off, read state, health check, plus any
extra actions) into one brand's protocol. The HTTP API, the web panel,
routines and the voice chat tool are all derived from the driver object, so a
new device needs no change above the driver.

This skill takes a device that no driver controls to a driver that is tested
without hardware, tried on the real device, and ready to contribute.

The code, its messages and its file names are Turkish. The glossary at the
end translates what you will meet. Do not rename or translate identifiers.
Answer the human in their own language.

`SKILL_DIR` below is the directory of this file: `skills/writing-device-drivers`
inside a checkout, another place when the skill is installed as a plugin.
Templates are copied from it and its script is run from it; both work on
the Haaland checkout that is the current directory (stage 1).

## Rules that hold in every stage

- **User data never enters git, a test, a fixture or the chat.** That means
  addresses, MAC addresses, serial numbers, device and account ids, tokens,
  Wi-Fi and room names. `ev/cihazlar.json` (devices), `ev/gizli.json`
  (secrets), `ev/odalar.json`, `ev/rutinler.json` and `ev/ogrenilen.json` are
  git-ignored; never `git add -f` them. Tests use `192.0.2.x` addresses and
  `00:00:5e:00:53:xx` MAC addresses.
- **A device secret lives in `ev/gizli.json` only** (mode 600), written by a
  pairing tool. Never print one, never put one in an error message, never
  ask the human to type a vendor password into the chat.
- **Do not scan the network.** Ask the human for the device's address (their
  router's client list or the vendor app shows it). Discovery belongs to the
  `adding-devices` skill.
- **Ask before every contact with the real device**, also a read-only one,
  and say what will physically happen before any request that changes it.
  Ask before any vendor-cloud login.
- **Prefer a local control path over a cloud one.**
- **Never copy, port or translate code from a GPL, LGPL, AGPL or unlicensed
  project.** Haaland is MIT. Learn the protocol facts, write them down, and
  implement from your notes.
- **Tests never open a socket.** The real device is changed only in stage
  10; before that it gets at most a read-only request the human agreed to.
- **Work in a development checkout, not in the running install**, and never
  start a trial server on the home's real registry.
- **Stop only the servers you started**, by Ctrl+C or by PID, never by name
  (`pkill`): the home's real server runs under the same command name.
- Never expose a server to the internet.

## Stage 1: workspace

Ask: "Is a Haaland server already running in this home, and where is its
checkout? Do you want the driver only for your home, or also offered to the
project?" Do not assume a path.

A checkout is a directory that holds the `haaland` launcher and
`ev/sunucu.py`. Use a separate clone for development, so that an unfinished
driver cannot stop the running server. If the human wants to contribute,
they fork the repository in their own account first and you clone the fork.

```
git clone https://github.com/hakansuluoglu/haaland.git ~/haaland-dev
cd ~/haaland-dev
test -f haaland && test -f ev/sunucu.py && echo "checkout ok"
git switch -c driver-NAME
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt -r requirements-test.txt
```

Python must be 3.13 or newer. With an older `python3` and `uv` installed:
`uv venv --python 3.13 yazilim/.venv`, then
`uv pip install --python yazilim/.venv/bin/python -r requirements.txt -r requirements-test.txt`.

**Every later command runs from the checkout root** and writes
`yazilim/.venv/bin/python`. Elsewhere it fails with `No module named 'ev'`.

If the human hands you a checkout to work in instead:

- Not a git clone (`git rev-parse --is-inside-work-tree` fails): skip
  `git switch` and tell them that the git checks of stage 11 cannot run
  there and a contribution needs a clone.
- No `yazilim/.venv`, but an interpreter with the packages is named: use
  that interpreter wherever a command writes `yazilim/.venv/bin/python`.
  Check it once: `PYTHON -c 'import pytest, ev.sunucu; print("ok")'`.

Verify: the home-server test suite passes before you change anything.

```
yazilim/.venv/bin/python -m pytest ev/tests -q
```

Run it in the foreground and create or edit no file until its last line:
some tests list the tree's files, so a run that overlaps an edit fails
without a fault. It takes a few minutes and ends with `N passed` and no
failure; a few `skipped` are normal without the voice add-on's packages.

## Stage 2: is a new driver the right answer?

Ask: brand, exact model number (the label on the device), which app controls
it today, whether it is on Wi-Fi or Ethernet, and what the human wants it to
do in Haaland (on/off only, read a value, something special).

| Situation | Answer |
|---|---|
| The brand is in the Overview table of `docs/supported-devices.md` | No new driver. Use `adding-devices`. |
| A rebranded device that speaks an existing driver's protocol (many bulbs are WiZ or Yeelight inside; any Cast speaker; any device in a SmartThings account) | Try the existing driver first, through `adding-devices`. |
| A Xiaomi purifier model the `miio` driver refuses | One row in `MODELLER` in `ev/suruculer/miio.py`, with tests. Not a new driver. |
| The device hangs behind a hub that has a driver (Zigbee lamp on a Hue bridge) | Add it through the hub's driver. |
| An existing driver controls the device but lacks one action | Add a method to that driver. Stages 4 to 6 and the checks apply; skip the rest. |
| No IP path: Bluetooth only, infrared remote, 433 MHz, Zigbee without a bridge | No driver is possible. Haaland speaks to devices over the home network only. Say so. |
| Cloud only, no public API, no known protocol description | Usually not worth it. Say what it would cost (reverse engineering, breakage when the vendor changes) and let the human decide. |
| A second camera | Out of scope: the camera path is built around one driver (`ev/kamera.py`). |
| A reachable device with a documented or known protocol, no driver | Write one. Continue. |

Verify: one sentence the human agrees to, for example "Acme plug P1,
controlled today by the Acme app, gets a new driver `acme_priz` that can
switch it and read its power", or "no driver, because ...".

## Stage 3: research the control path

Read [references/research-and-licensing.md](references/research-and-licensing.md)
first. It holds the consent rules, the order of sources, and what each
licence allows. In short:

1. Look for the vendor's own local API documentation, then open standards,
   then open-source implementations, then (with consent) the human's own
   device.
2. Note the licence of every source before reading its code. MIT, BSD, ISC
   and Apache code may be adapted with a notice. GPL-family and unlicensed
   code is a source of protocol facts only.
3. Write a fact sheet in your own words: transport, port, authentication,
   one request and answer per action, status fields with units and ranges,
   error answers, limits, and the source of each fact. It becomes the
   docstring at the top of the driver file.
4. Ask the human to choose when there is both a local and a cloud path, and
   tell them what the cloud path means (internet needed, vendor sees every
   command, can break).

Short path: when the human already holds the complete protocol (the
vendor's API document, or their own written description), that is the
source. Skip the search, write the fact sheet from it and name it as the
source: "vendor document TITLE", or "description supplied by the owner; no
other project's code read". Such a source needs no entry in
`THIRD-PARTY-NOTICES.md`. The consent rules for touching the device still
apply.

A read-only request to the real device needs the human's yes, a timeout and
one target, for example `curl -s --max-time 3 http://ADDRESS/status`.

Verify: the fact sheet exists, every fact has a source and a licence, and the
human has agreed to the control path. If a fact needed for an action is
missing, drop the action; do not guess wire formats.

## Stage 4: design the surface

Decide these before writing code and show them to the human.

| Decision | Rule |
|---|---|
| Driver name | Lower-case ASCII, digits, underscore; the brand or protocol, not one model (`wiz`, `samsung_klima`). It is the module name, the `@kaydet("name")` string and the `surucu` value in the registry. |
| `tur` (device type) in the record | `isik` (light), `tv`, `klima` (air conditioner), `soundbar`, `temizleyici` (air purifier), `supurge` (vacuum) and `kahve` get panel and voice treatment when the driver offers the matching actions. Anything else (`priz`, `sensor`) gets the generic view: a tile, a power button, one control per action, remaining state as text rows. See [references/panel-and-api.md](references/panel-and-api.md#device-types-tur). |
| Actions | Public methods. Use the standard names when the meaning matches (`ac`, `kapat`, `parlaklik`, `ses`, `sicaklik_ayarla`, `mod`, ...): the panel, routines and the Turkish voice grammar know them. Table in [references/contract.md](references/contract.md#standard-action-names). |
| A light | Follows [the light contract](references/contract.md#the-light-contract): fixed action names, value ranges and state fields. A bulb without colour gets no `renk` method at all; one that always raises would still be drawn as a colour control. |
| Values | One string or number per action. `"#rrggbb"` for a colour, 1..100 for brightness, 0..100 for volume, Kelvin, °C. |
| State fields | `acik` (on) as a real bool, then the standard field names, then your own flat fields. |
| Record fields and secret | `adres` for a local device (a cloud device has none); optional `port` (read it in the driver: a rehearsal points it at a fake device), `model`; `token_adi` naming the key in `ev/gizli.json` for a per-device secret. |
| Risky actions | An action that needs a person in the room goes into `YALNIZ_EV_AGINDAN`. Leave out actions that can do damage unattended. |

A new action name cannot be renamed later without breaking saved routines.

Verify: every wish from stage 2 is an action or a state field in the list,
or the human was told why not.

## Stage 5: tests first

Tests replace the network at one seam: a single method of the driver (or one
module-level function) that performs one request and returns the decoded
answer. Everything above the seam runs for real. The seam's signature
follows the transport, so pick the template set by what the device speaks:

| The device speaks | `T` / `TC` | Driver, test, fake (in `SKILL_DIR/assets/`) | Seam |
|---|---|---|---|
| HTTP with JSON | `ornek_priz` / `OrnekPriz` | `ornek_priz.py`, `test_ornek_priz.py`, `sahte_priz.py`: a plug with a token and one value action | `_istek(yontem, yol, govde)` |
| UDP, one datagram each way (most Wi-Fi bulbs) | `ornek_ampul` / `OrnekAmpul` | `ornek_ampul.py`, `test_ornek_ampul.py`, `sahte_ampul.py`: a colour bulb, the whole light contract | `_gonder(mesaj)` |
| Anything else (TCP lines, TLS, websocket, cloud) | none | the nearest real driver and its test file: [references/contract.md](references/contract.md#transports-and-the-network-seam) | its own |

A light over HTTP takes the HTTP set for the transport, and the light
actions and their tests from the UDP set. Copy the template test and rename
it (here to `acme_priz` / `AcmePriz`). Later commands reuse the four
variables; repeat the first line if your shell does not keep them.

```
NAME=acme_priz; CLASS=AcmePriz; T=ornek_priz; TC=OrnekPriz
sed -e "s/$T/$NAME/g" -e "s/$TC/$CLASS/g" \
  SKILL_DIR/assets/test_$T.py > ev/tests/test_$NAME.py
```

Then rewrite its requests, answers and action names from your fact sheet.
Keep these kinds of test, they are what the repository's driver tests have:

- each action sends exactly the request the fact sheet says;
- `durum()` maps a recorded or hand-written answer to the state fields, and
  `acik` is a bool;
- a device-side error answer raises, and `saglik()` raises with it;
- values are converted and clamped (`40`, `40.0` and `"40"` all work), and a
  bad value raises before anything is sent;
- the driver is registered, `eylem()` dispatches to it, and the list of
  public actions is exactly the intended one;
- a broken record (no `adres`, missing secret) raises `ValueError` with a
  message that says what to do;
- address and port are read from the record on every call (this test runs
  the real seam against a fake `urlopen` or a fake socket class);
- an `autouse` fixture that makes any real socket fail the test.

Where fakes live: a small fake stays in the test file. A fake device shared
by several test files is a module next to the tests
(`ev/tests/webos_sahte.py`). Captured answers go under `ev/tests/veri/` only
after every address, id and name in them was replaced by hand.

Verify: the test fails for the right reason, because the module does not
exist yet.

```
yazilim/.venv/bin/python -m pytest ev/tests/test_$NAME.py -q
```

## Stage 6: implement

Start from the template of the same set:

```
sed -e "s/$T/$NAME/g" -e "s/$TC/$CLASS/g" \
  SKILL_DIR/assets/$T.py > ev/suruculer/$NAME.py
```

Both templates speak an invented protocol: replace the seam, the message
shapes and the docstring from your fact sheet. The smallest complete driver
is in [references/contract.md](references/contract.md#shape-of-a-driver).

The rules that matter most (all of them, with reasons, in
[references/contract.md](references/contract.md)):

- No network in the constructor. Bad record or missing secret: `ValueError`
  with a one-line instruction. The server then refuses to start (exit code
  2) and prints that line.
- Every public method is callable from the home network through
  `POST /eylem/<id>/<name>`. Helpers start with `_`.
- A device without power control writes `ac = None` and `kapat = None`.
- Every socket has a timeout: 2 to 3 s local, about 10 s for a cloud API. No
  retry loops, no long sleeps. One health thread polls all devices in turn.
- Read `self.cihaz["adres"]` and the optional `port` on every request;
  address repair changes the address while the server runs.
- A device-side error becomes an exception with a readable message. A
  `KeyError` that escapes an action is reported as HTTP 502 "sürücü iç
  hatası" (internal driver error), which tells the user nothing.
- Give every action that takes a value a one-line docstring; the voice chat
  tool reads it. Describe non-standard actions in `EYLEM_BILGI` so the panel
  draws a slider or choice buttons instead of a text box.
- Standard library first. A new package needs a reason and a maintainer's
  agreement.

Verify: the driver's tests pass, and the contract check has no `FIX` line
other than the missing example record, which stage 9 adds. If the
constructor needs record fields beyond `adres`, add that record now: the
check builds the driver from it.

```
yazilim/.venv/bin/python -m pytest ev/tests/test_$NAME.py -q
yazilim/.venv/bin/python SKILL_DIR/scripts/check_driver.py $NAME
```

`check_driver.py` sends nothing to the network and calls no action. It
checks the checkout in the current directory (`--repo PATH` names another).
It prints every action the server will expose and the control the panel
will draw; a helper that lost its underscore shows up in that table. `FIX`
lines must be fixed (a constructor that opens a socket, a control type that
does not fit the method, a missing test file, an identity field the server
cannot save). `note` lines are yours to judge (an action without a
description, a light without the step actions, an address that is not a
documentation value).

## Stage 7: secret and pairing tool

Skip this stage when the device needs no secret.

The human gets the secret into `ev/gizli.json` with a tool they run
themselves, `python -m ev.arac.NAME_esle` (`esle` = pair). Template and its
tests:

```
sed -e "s/ornek_priz/$NAME/g" -e "s/OrnekPriz/$CLASS/g" \
  SKILL_DIR/assets/ornek_priz_esle.py > ev/arac/${NAME}_esle.py
sed -e "s/ornek_priz/$NAME/g" -e "s/OrnekPriz/$CLASS/g" \
  SKILL_DIR/assets/test_ornek_priz_esle.py > ev/tests/test_${NAME}_esle.py
```

The pairing template belongs to the HTTP plug (it reuses that driver's
`http_istek`). For another transport keep its structure and tests, and
replace the one request.

What a pairing tool does, as the existing ones do: it parses its options
with `argparse` before anything else; checks that `ev/gizli.json` is
readable before it asks the human to press anything; tells the human the
physical step, then waits with a bound (30 s); writes the secret with
`ev.arac.hue_esle.gizli_yaz` (atomic, mode 600) and never prints it; prints
the record to paste into `ev/cihazlar.json` and does not edit that file;
takes a password only through a hidden prompt, never as an argument.

A secret typed by hand (a personal access token from a vendor's developer
page) needs no tool: document the key name and where the token comes from.

Verify: `yazilim/.venv/bin/python -m pytest ev/tests/test_${NAME}_esle.py -q`
passes and `yazilim/.venv/bin/python -m ev.arac.${NAME}_esle --help` prints
its usage.

## Stage 8: address repair

A local device may get a new IP address from the router. Haaland can find it
again when the brand has a repair strategy in `ev/onarim.py`. Decide one:

| The device | Do |
|---|---|
| reports its MAC address to an unauthenticated read | Add an identity probe and a strategy (variant 1). |
| reports another stable id (serial number, device id) that way | Variant 2: probe, strategy, a new record field for the id, and that field's name in `OGRENILEN_ALANLAR` in `ev/kayit.py`. |
| reports nothing, but has a fixed MAC and an open TCP port | Add the MAC-only strategy (variant 3); the record may carry a `mac` field, otherwise the server learns the MAC. |
| is reached through a cloud (no `adres`) | No strategy. Record that decision. |

Code and tests for each variant, and the limits, are in
[references/address-repair.md](references/address-repair.md): the probe
over HTTP and over UDP (the existing helper `_udp_tekil` in
`ev/arac/kesfet.py`), how a moved device is found, and a test that runs
your strategy inside the real repair engine on a fake network. That test is
the only rehearsal: the engine never probes a fake on `127.0.0.1`.

The decision is pinned: a new module in `ev/suruculer/` fails
`ev/tests/test_onarim_stratejiler.py` until its name is added there, to the
set `yerel` (has a strategy) or to the set of modules that have none.

Verify: `yazilim/.venv/bin/python -m pytest ev/tests/test_onarim_stratejiler.py -q`
passes.

## Stage 9: register the driver in the pinned places

The driver registers itself by being in `ev/suruculer/`. These files still
need an edit; the full suite fails until the first four are done.

| File | Edit |
|---|---|
| `ev/cihazlar.ornek.json` (example registry) | One record for the new driver, laid out like its neighbours (one key per line). Edit it as text; do not load and re-dump it, the layout is hand-made. Use the placeholder `DOLDUR` (fill in) for `adres`, `mac` and ids the human must type; no real address or MAC. Leave out an identity field the server learns by itself (stage 8, variant 2). Device id `[a-z0-9_]`, at most 32 characters. |
| `ev/tests/test_onarim_stratejiler.py` | The decision of stage 8. |
| `ev/tests/test_ornek_dosyalar.py` and `ev/gizli.ornek.json` | Only with a secret. A fixed key: add a fake value in `_arac_sirlari`. A `token_adi` key: the test accepts only the prefix `miio_token_`; widen that assertion to your prefix. Name the key and its tool in the `_not` text of `ev/gizli.ornek.json`. |
| `ev/tests/test_giris_noktalari.py` | Only with a pairing tool (stage 7): add `"ev.arac.NAME_esle"` to the list `GIRISLER`. The test runs every `python -m ev...` tool with `--help` and expects exit code 0, a `usage:` text and no file written. |
| `ev/README.md` | One row in the table under `### Sürücüler` (drivers), and one under `### Araçlar` (tools) for a pairing tool. The file is Turkish; keep the row short and factual. |
| `docs/supported-devices.md`, `README.md`, `README.tr.md` | So people find the driver. In `docs/supported-devices.md`: a row in Overview and a `` ## `NAME` `` section with the same seven bullets as its neighbours (Controls, Path, Pairing, Record, Secrets, Tested on hardware, Known limits). In `README.md` under `## Supported devices` and in its Turkish twin `README.tr.md`: one table row (driver, devices, path, tried on real hardware). Write "not run on a real device" when that is the case. |
| `skills/adding-devices/references/drivers.md` and the table in stage 4 of `skills/adding-devices/SKILL.md` | So the next agent finds the driver. In `drivers.md`: a row in Overview, a `## NAME` section like its neighbours and its line in Contents. In `SKILL.md`: one row with all five cells (device, `surucu`, path, pairing, where the record comes from); that file must stay under 500 lines. |
| `ev/panel_bilgi.py`, optional | `SIMGE_SURUCU` for one of the existing icons; `YAVAS_SURUCULER` (and `ARALIKLAR_SN` in `ev/saglik.py`) for a rate-limited cloud device. |
| `ev/panel_demo.py`, optional | A fake of the device in the demo: a subclass of your driver whose seam method answers from memory, and one entry in `TANIMLAR`. `SahteWiz` in that file is a model. |

Verify: the whole suite passes and the check has no `FIX` line.

```
yazilim/.venv/bin/python -m pytest ev/tests -q
yazilim/.venv/bin/python SKILL_DIR/scripts/check_driver.py $NAME
```

If you added the device to the demo, look at it:
`yazilim/.venv/bin/python -m ev.panel_demo`, then `http://127.0.0.1:8780/`;
Ctrl+C stops it. `EV_DEMO_PORT=N` in front picks another port. The demo
contacts no device.

## Stage 10: try it through a trial server

The unit tests replace the network seam. A trial server runs the driver's
real socket code, the HTTP API and the panel. Follow
[references/trial-run.md](references/trial-run.md): it has the server
command, the requests, both runs step by step and sample answers.

1. **Rehearsal: no hardware, no human.** The driver talks to a fake device
   on `127.0.0.1` (the fake of your template set, `sahte_priz.py` or
   `sahte_ampul.py`, rewritten from your fact sheet). Do it first. When the
   device is not at hand it is the only run; then say plainly that the
   driver is untried on hardware.
2. **Real run.** Until now nothing has changed the device. Ask: "May I
   switch the device on and off now? Is anything plugged into it, or anyone
   near it, that this would disturb?" Ask again before each action other
   than on, off and reading.

Both runs use a one-device `ev/cihazlar.json` in the development checkout
and a server on a spare port of this machine, with address repair, timed
routines and the voice link switched off. They exercise `GET /durum/<id>`,
`POST /eylem/<id>/<action>`, `GET /saglik` and the panel.

Verify, with the human looking at the device (in a rehearsal: against the
fake's output). Skip a line that has no counterpart in your driver, such as
the wrong-value line for a driver without a value action.

- [ ] `durum` matches what they see, before and after each action.
- [ ] Each action does what its label says, once, without a long wait.
- [ ] A wrong value gives a readable error (HTTP 502) and changes nothing;
      a missing value gives HTTP 400.
- [ ] The device's tile and sheet in the panel show the controls you
      designed in stage 4, and no control the device cannot serve.
- [ ] With the device unplugged, `durum` fails within the timeout and
      `/saglik` shows `sallantida`, then `kopuk`, within about two minutes;
      plugged in again, it is `tamam` about as fast, without a restart.
- [ ] No token, address or id appears in any error text.
- [ ] Every server and fake you started is stopped, and the trial
      `ev/cihazlar.json` and `ev/gizli.json` are deleted or kept out of
      every message and commit.

Fix what differs from the fact sheet in the tests first, then in the code.

To use the driver in the home: commit it on the branch, update the running
install from this checkout (`setting-up-haaland`, update), then add the
device like any supported one (`adding-devices`: pair, record, restart). Do
not copy a single file into an installed tree by hand.

## Stage 11: hand over or contribute

- [ ] `yazilim/.venv/bin/python -m pytest ev/tests -q` passes.
- [ ] `check_driver.py NAME` exits 0, and its `note` lines were read.
- [ ] No template text is left. This prints nothing:
      `grep -n -i -E "rnek.?(priz|ampul)|TEMPLATE|invented" FILES`, with the new
      driver, tool and test files, `ev/arac/kesfet.py` and `ev/onarim.py`
      as `FILES`.
- [ ] With all three requirement files installed
      (`requirements.txt`, `requirements-ses.txt`, `requirements-test.txt`),
      `cd yazilim && .venv/bin/python -m pytest tests -q` passes too. This
      is what the project's CI runs, on Python 3.13 and 3.14.
- [ ] `git status` shows no user data file, and `git diff` shows no real
      address, MAC, serial number, token, account or person's name. (Needs
      a git clone; in a plain copy, read every file you touched instead.)
- [ ] The driver file starts with the fact sheet and its sources. Every
      other project used has its entry in `THIRD-PARTY-NOTICES.md`, and
      adapted code carries a licence note (see the licensing reference).
- [ ] No new package, or the pull request states it and why.
- [ ] The example record, the rows and sections in the documents and, if
      any, the pairing tool row exist (stage 9).
- [ ] The pull request says which model and firmware were tried, by whom,
      what was not tried, and whether the path is local or cloud.

Ask the human before pushing or opening a pull request; it is their account.

## When something goes wrong

A failing pinned test, a server that exits with code 2, a 400, 404, 502 or
503 answer, a port that is taken, a colour control on a white bulb, a device
that stays `kopuk` after its address changed: symptoms and fixes are in
[references/troubleshooting.md](references/troubleshooting.md).

## Limits to say out loud

- Both template drivers speak invented protocols. They were run against
  their fakes on the loopback address only, never on hardware. A rehearsal
  against a fake proves the plumbing, not the device.
- There is no template for TCP, TLS, websocket or cloud drivers; the
  existing drivers are the models.
- The panel and the voice grammar are Turkish. A device of a new type gets
  the generic panel view, and by voice only "aç" (on) and "kapat" (off) with
  its name; richer speech goes through the optional chat assistant.
- A driver tried on one model and firmware is known to work for that one.
- Address repair searches only the server's own /24 network. Without the
  real device and a real address change it is tested only with fakes: unit
  tests and the engine test.
- The licence rules here are engineering practice, not legal advice.

## Glossary

| Turkish | Meaning |
|---|---|
| `ev`, `sunucu`, `panel` | home, server, panel |
| `surucu`, `suruculer`, `Surucu`, `kaydet` | driver, drivers, the base class, register |
| `cihaz`, `cihazlar`, `kimlik` | device, devices, id |
| `gizli`, `token_adi` | secret, name of the token key |
| `eylem`, `deger`, `durum`, `saglik` | action, value, state, health |
| `ac`, `kapat`, `acik` | switch on, switch off, is on |
| `ad`, `oda`, `tur`, `adres`, `takma_adlar` | name, room, type, address, aliases |
| `isik`, `parlaklik`, `renk`, `renk_sicakligi` | light, brightness, colour, colour temperature |
| `ses`, `sessiz`, `sicaklik`, `mod` | volume, muted, temperature, mode |
| `klima`, `supurge`, `temizleyici`, `kahve`, `priz`, `ampul` | air conditioner, vacuum, air purifier, coffee, plug, bulb |
| `EYLEM_BILGI`, `etiket`, `tip`, `oneriler` | action info, label, control type, choices |
| `dugme`, `aralik`, `metin`, `secenek` | control types: button, slider, text box, choice |
| `istek`, `gonder`, `yanit`, `zamanasimi`, `hata` | request, send, answer, timeout, error |
| `arac`, `esle`, `kesfet`, `onarim`, `yokla` | tool, pair, discover, repair, probe |
| `strateji`, `ALAN`, `kimligi`, `ogrenilen`, `yanlis_cihaz` | strategy, field, identity of, learned, wrong device |
| `ornek`, `DOLDUR`, `sahte`, `deneme` | example, fill in, fake, trial |
| `tamam`, `sallantida`, `kopuk`, `kapali`, `bilinmeyen` | ok, shaky, disconnected, off, unknown |
| `yerel`, `bulut`, `ev agi` | local, cloud, home network |
| `Ev servisi acilamadi`; `bu cihaz bunu desteklemiyor`; `bir değer ister` | the home service could not start; this device does not support that; wants a value |
