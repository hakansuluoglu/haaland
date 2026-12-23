# Home network check and address repair

Two mechanisms that work together. The **home network check** decides
whether the server is at home right now. **Address repair** finds a
device again after the router gave it a new address. Neither sends a
command that changes a device's state.

## Contents

- [What the server sends by itself](#what-the-server-sends-by-itself)
- [The home network check](#the-home-network-check)
- [Teaching the home network](#teaching-the-home-network)
- [What address repair does](#what-address-repair-does)
- [How a device is recognised](#how-a-device-is-recognised)
- [Check and repair now](#check-and-repair-now)
- [The command-line tool](#the-command-line-tool)
- [What cannot be repaired](#what-cannot-be-repaired)
- [Fixed addresses](#fixed-addresses)

## What the server sends by itself

Starting the server with device records in place starts network traffic
that nobody asked for by hand. Tell the human before the first restart.

| Setting and state | Sent without anyone asking |
|---|---|
| repair on (default), home not learned yet | secret-free identity probes to the recorded addresses, at growing intervals (1, 5, 15, 30 minutes); one small packet to the router when its MAC is not known yet |
| repair on, home verified (`evde`) | a health probe to every recorded address about once a minute, with the stored secret; for a device that stopped answering, its brand's discovery broadcast and, at most every ten minutes, one small UDP packet to each address of the server's /24 |
| repair on, definitely not at home | nothing to local devices |
| repair off (`EV_ONARIM=0`) | a health probe to every recorded address about once a minute, with the stored secret, unless the server knows it is not at home; never a broadcast or sweep |
| any | cloud records (no `adres`) are probed through the vendor's cloud: SmartThings every five minutes, a Dreamehome vacuum about once a minute |

Timed routines and "switch off in N minutes" timers send commands only
while the home is verified. `EV_ZAMANLAYICI=0` stops timed routines
altogether. Both settings belong to `setting-up-haaland` (settings).

A wrong address in a record means the stored secret is offered to
whatever sits at that address. That is why records are not written with
guessed addresses, and why a trial without devices is done in a
rehearsal copy ([rehearsal.md](rehearsal.md)), not in the live `ev/`.

This table is written from the source (`ev/saglik.py`, `ev/onarim.py`,
`ev/evagi.py`). Only the repair-off row was observed by the authors.

## The home network check

The server recognises home by the MAC address of the router (the default
gateway), learned once and stored in `ev/ogrenilen.json`. An address
range alone proves nothing: `192.168.1.x` exists everywhere.

```
curl -s http://127.0.0.1:8757/onar
```

Read `ev_agi` (home network) in the answer: `evde` is `true`, `false` or
`null` (not sure), `durum` names the state, `mesaj` is a ready Turkish
sentence. No gateway address or MAC is in any answer.

| `ev_agi.durum` | `evde` | Meaning | What the server does by itself |
|---|---|---|---|
| `evde` | `true` | the gateway is a recognised one | everything: probes, repair, timed routines |
| `ogrenilmedi` | `null` | home was never learned | only identity probes without secrets, to registered addresses |
| `okunamadi` | `null` | home is known but the gateway cannot be read now (a VPN that carries all traffic, several default routes) | nothing |
| `baska_ag` | `false` | a gateway is there but not a recognised one: another network, or the router was replaced | nothing; commands to local devices get HTTP 503; other clients get HTTP 403 |
| `ag_yok` | `false` | the server machine has no network | as above |
| `bekliyor` | `null` | just started, not checked yet | |

Consequences while `evde` is not `true`:

- Local devices show `ag_yok` in `/saglik` (with repair on, the default).
  They are not being probed.
- Timed routines, "switch off in N minutes" timers and the end of film
  mode do not fire.
- No address repair, and nothing is learned.
- Commands the human gives (panel, `/eylem`, voice) still work while the
  state is `ogrenilmedi` or `okunamadi`. Only a definite "not at home"
  (`evde: false`) blocks them.
- Cloud devices (records without `adres`) are unaffected.
- The coffee machine driver does not connect until home is verified.

## Teaching the home network

**By itself.** With repair on (the default), the server learns home when
a clear majority, more than half and at least two, of the local devices
that carry an identity in their record are verified at their registered
addresses. On a server first started at home this happens in the first
probe round. When it fails it retries after 1, 5, 15, then every 30
minutes; `POST /onar` retries at once.

Which records count: those with an identity **in `cihazlar.json`**: `mac`
(any local driver), `kopru_kimligi` (Hue), `parmak_izi` (Samsung air
conditioner). Identities the server learns later do not exist yet on a
fresh server. A field that still says `DOLDUR` (the "fill in" marker of
the example file) is no identity. So:

- Two WiZ bulbs with `mac`, or one bulb and a Hue light, are enough.
- A home with only Yeelight lamps, a Cast speaker or Xiaomi devices and no
  `mac` in any record cannot learn by itself. Add `mac` to the records
  (from the router's device list), or teach it by hand.
- A TV that is off does not count either way.

**By hand.** Ask the human first: "Is the server at home right now, on
your own network, with no VPN active?" The tool sends identity probes to
the registered addresses and, if the majority fails, one discovery
broadcast and one sweep of the /24.

```
yazilim/.venv/bin/python -m ev.arac.onar --ev-agi-ogren
```

It writes the current gateway into `ogrenilen.json` by itself (no
`--uygula` needed) and replaces earlier ones. The running server reads
the file again within about ten seconds; no restart. Layout A:
`sudo /opt/haaland/app/kurulum/arac.sh ev.arac.onar --ev-agi-ogren`.

| Situation | Command |
|---|---|
| Fewer than two identified devices, or most are switched off, and the human is sure the server is at home | `--ev-agi-ogren --zorla` (writes without counting; no network search) |
| The router was replaced | `--ev-agi-ogren` (the server never re-learns by itself once a home is known) |
| Mesh or range extender: same home, the gateway shows another MAC from another access point | `--ev-agi-ekle` (adds, keeps the earlier ones, at most 4) |

Exit codes of the tool: 0 home recognised or everything in place, 1 a
device has a problem or home could not be recognised, 2 registry
unreadable or wrong option, 3 home not verified and nothing was sent.

Verify: `curl -s http://127.0.0.1:8757/onar` shows `"evde": true` within
half a minute, and `/saglik` moves from `ag_yok` to `tamam`.

When the gateway cannot be read at all (`okunamadi`): a VPN that carries
all traffic is active on the server machine. Neither command sends
anything in that state. The human switches the VPN off or excludes the
home network from it.

Never teach a network that is not home. On a foreign network the server
would then probe and command whatever answers at the registered
addresses.

## What address repair does

1. **Notices.** Every device is probed regularly; one that stops
   answering is seen within one to two minutes.
2. **Searches.** After the second failure the device is looked for on the
   network **by its identity**: its brand's discovery broadcast, the
   neighbour (ARP) table, and at most every ten minutes a sweep of the
   server's /24 with one small UDP packet per address. A round started
   with `POST /onar` (any guest can send it) may sweep again after 20
   seconds.
3. **Switches.** If exactly one candidate matches the identity and the
   driver's health check passes there, the running driver is pointed at
   the new address at once and the address is stored in
   `ev/ogrenilen.json`. `cihazlar.json` is never rewritten.
4. **Tells.** `/saglik` and `/onar` carry what happened per device.

The rule: a record is moved only to a device whose identity matches
exactly. Never by type, name, model or "same brand". When unsure, nothing
changes and the reason is given.

A healthy device's identity is also re-checked every five minutes. Two
bulbs that swapped addresses are caught this way; without it both would
"answer" while commands go to the wrong lamp.

## How a device is recognised

| Driver | Identity | You write it? | Repairable |
|---|---|---|---|
| `wiz` | `mac` | yes | yes |
| `yeelight` | `yeelight_id` (learned while healthy), or `mac` | `mac` optional | after the first healthy probe, or with `mac` |
| `hue` | `kopru_kimligi` (bridge id) | printed by the pairing tool; learned when the record has none | yes |
| `cast` | `cast_kimligi` (learned) and learned MAC | no | after the first healthy probe while the device is on |
| `webos` | `mac` only | written by the pairing tool | only while the TV is on |
| `samsung_klima` | `parmak_izi` (certificate fingerprint) | printed by the pairing tool; learned when the record has none | yes, with the certificate file in place |
| `miio`, local `dreame` | `miio_kimligi` (learned) | no | after the first healthy probe |
| `homeconnect_yerel` | `mac` only | yes | yes |
| `smartthings`, cloud `dreame`, any record without `adres` | none | | not searched; no address |

In addition, for every local device: `mac` from the record, and `ag_mac`,
the MAC seen in the neighbour table while the device was healthy.
Learned identities are kept in `ev/ogrenilen.json` and survive a
restart. A learned one never replaces a value written in the record,
except the placeholder `DOLDUR`.

Learning rests on one assumption: the device at the registered address at
that moment is the right one. So verify every device once while the
addresses are right (stage 8 of the skill). After that an address change
is harmless.

## Check and repair now

The panel's "check" button, or:

```
curl -s -X POST http://127.0.0.1:8757/onar
```

HTTP 202; the round runs in the background (seconds when all is well, up
to a minute when a device is searched). Poll `GET /onar` until
`calisiyor` (running) is `false`, then read `son` (last round):
`son.ozet` counts, `son.cihazlar` per device.

| Per-device `durum` | Meaning | Next step |
|---|---|---|
| `tamam` | at its address, answers | |
| `onarildi` | found at another address, record switched | if `kalici` is `false` the new address could not be saved |
| `kapali` | TV or Cast device not answering: off, or a wrong address | try again when it is on |
| `kopuk` | no answer and not found on the network | power, Wi-Fi |
| `kimlik_yok` | no answer and no identity on record: could not be searched | correct `adres` in `cihazlar.json` by hand |
| `belirsiz` | more than one device matched: nothing touched | correct by hand |
| `ariza` | on the network, identity matches, but the driver fails (token, pairing, LAN Control) | not an address problem; fix the pairing |
| `yanlis_cihaz` | another device answers at the registered address, ours was not found | commands could reach the wrong device: correct `adres`, restart |
| `ag_yok` | not probed: home not verified | teach the home network |

`eski_adres` and `yeni_adres` (old and new address) appear only when an
address changed. The button cannot override the home network check.

## The command-line tool

`ev.arac.onar` does the same as the running server, from a terminal. Use
it to teach the home network (above), or when the server is stopped.

```
yazilim/.venv/bin/python -m ev.arac.onar              # dry run: says what it would do
yazilim/.venv/bin/python -m ev.arac.onar --uygula     # writes new addresses to ogrenilen.json
yazilim/.venv/bin/python -m ev.arac.onar --cihaz ID   # one device only
```

- Even the dry run sends probes, discovery broadcasts and one /24 sweep.
  Ask first, as for discovery.
- It first prints the home network verdict. If home is not verified it
  sends nothing and exits with code 3.
- `--evde-say` skips the check for this one run and stores nothing.
  Only when the human confirms the server is at home.
- It never writes `cihazlar.json` or `gizli.json`.
- Cloud devices and records without `adres` are skipped.

None of these modes was run by the authors of this skill, and neither
was a server with repair switched on: both reach real devices. This whole
file is written from the source and its README. On a server with
`EV_ONARIM=0`, `GET /onar` shows `"onarim": false`, and a round started
with `POST /onar` only probes health: its per-device entries carry
`"kimlik_var": false` and `"onarilabilir": false`, and a TV or Cast
device that does not answer is `kapali` (observed at addresses where
nothing answers).

## What cannot be repaired

- A device with no identity on record that changed address before its
  identity was learned (`kimlik_yok`). Correct `adres` by hand.
- A TV that is off, a device that is unplugged.
- A device that moved to another network or VLAN: search stays inside the
  server's /24.
- A Hue light whose bridge was replaced: the bridge id changed; pair
  again.
- A Xiaomi device that was removed and re-added in its app: its token
  changed. That is `ariza`, not an address problem.

To correct an address by hand: change `adres` in `cihazlar.json` and
restart. A hand-written address wins over a learned one.

Deleting `ev/ogrenilen.json` while at home is harmless: records fall back
to `cihazlar.json`, identities and the home network are learned again.

## Fixed addresses

Repair is the safety net; a fixed address is the fix. Ask the human to
open the router's page and reserve an address for each local device
("DHCP reservation", "static lease", "fixed IP"), by the device's MAC.
Do this for the server machine too. Most important: the Hue bridge, the
TV, the air conditioner, the coffee machine and Xiaomi devices.
