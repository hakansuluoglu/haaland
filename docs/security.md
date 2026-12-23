# Security model

Haaland is built for one household on its own home network. This page says
what protects it, what does not, and what leaves the house. It is taken from
the code (`ev/sunucu.py`, `ev/erisim.py`, `ev/evagi.py`, the systemd units)
and its tests. Where something was only reasoned from code and never
observed on a real network, it says so.

To report a vulnerability, see [SECURITY.md](../SECURITY.md).

## Contents

- [The short version](#the-short-version)
- [Where the server listens](#where-the-server-listens)
- [Access levels](#access-levels)
- [What a guest can do](#what-a-guest-can-do)
- [Private devices](#private-devices)
- [Lock mode](#lock-mode)
- [Other gates](#other-gates)
- [Where secrets are stored](#where-secrets-are-stored)
- [What leaves the house](#what-leaves-the-house)
- [Voice](#voice)
- [Known limits](#known-limits)
- [Hardening](#hardening)

## The short version

- **The panel has no password and no TLS. This is a design decision.** Once
  the server listens on the network, any device on the home network can open
  the panel over plain HTTP and control every device that is not marked
  private.
- The real gate is the Wi-Fi password. The access levels below separate the
  household's own devices from other devices on the same network; they are
  not authentication.
- Never expose the server to the internet: no router port forward, no public
  reverse proxy, no public tunnel.

## Where the server listens

`EV_HOST` is the bind address and `EV_PORT` the port (8757).

| How the server was started | Binds | Reachable from |
|---|---|---|
| `python -m ev.sunucu` | `127.0.0.1` (the code default) | this machine only |
| the Linux service `haaland-ev.service` | `0.0.0.0` (set in the unit) | every device on the home network, and any VPN interface of the machine |
| `docker compose up -d ev` | `0.0.0.0`, host networking | the same |
| `./haaland baslat ev` | `0.0.0.0` (set by the launcher) | the same |
| the demo, `./haaland demo` | always `127.0.0.1` | this machine only |

When the server listens on the network, its start-up output says `DIKKAT:
sifre yok` (attention: no password). To keep an installed service local to
the machine, set `EV_HOST=127.0.0.1` in `/etc/haaland/ortam`.

The voice listener, when installed, opens:

- two ports on 127.0.0.1 only: 8759 (push-to-talk, reached through the
  server's `POST /konus`) and 8758 (music-mode remote);
- with a voice satellite, a clip server on the machine's home-network
  address and a random port. The satellite fetches each spoken reply from
  it as an MP3 under an unguessable name. It serves nothing else, but it has
  no access check: a device that learns a clip's address can fetch that
  clip while it is held (at most eight clips);
- in music mode, a short-lived listening socket on the home-network address
  for each Yeelight lamp, which connects back to it.

## Access levels

The level comes from the two ends of the TCP connection, never from a
header, cookie or login (`ev/erisim.py`, `erisim` = access).

| Level | Who | Sees and does |
|---|---|---|
| `yonetici` (admin) | A request from the machine the server runs on: loopback, or the machine's own address | Everything; the only level that manages the allow list |
| `izinli` (allowed) | A device whose MAC address is on the allow list, or a Tailscale address on the list | Everything, including private devices and camera video |
| `ev_halki` (household) | On the allow list with the household flag | The guest's view (no private devices), plus voice chat from the app and the vacuum map; passes lock mode |
| `misafir` (guest) | Everyone else, also when the MAC cannot be found or anything fails | Everything that is not private |

- The MAC address is read from the operating system's neighbour (ARP)
  table. The allow list is `ev/erisim.json`; manage it with
  `python -m ev.arac.erisim` or from the panel on the server machine.
- Headers can only lower a level. A request from the machine itself that
  carries a proxy header (`X-Forwarded-*`, `Forwarded`, `X-Real-IP`, `Via`,
  `Tailscale-*`) is a guest. This protects you only when the proxy adds one
  of these headers; the server recognises a proxy by those header names and
  nothing else. A forwarder on the server machine that adds none of them
  turns every request from outside into an admin request whenever the
  `Host` header it passes on is an IP address (the address the visitor
  typed, even a public one, or an upstream address such as
  `127.0.0.1:8757`, which nginx sends by default), a name without dots, a
  `.local` name or the machine's host name. Lock mode does not help,
  because these requests arrive as admin. Examples: a TCP stream proxy,
  socat, an SSH tunnel, or an HTTP proxy left without forwarding headers
  (by its documented defaults, nginx with a bare `proxy_pass` is one). A
  plain TCP forwarder on loopback was run against the server's request
  handling in a one-off check (not part of the test suite) and got admin
  with lock mode on; nginx and socat were not run. `X-Ev-Duzey` from the
  machine itself lowers the request to the named level; the listener uses
  it for a
  household member's push-to-talk turn.
- Consequence: every local process on the server machine, and everyone who
  can open an SSH tunnel to it, is admin.

## What a guest can do

With lock mode off, any device on the network, without being on any list,
can:

- open the panel and see every device that is not private;
- control those devices (lights, TV, air conditioner, vacuum, the TV
  touchpad);
- run routines, and create, change and delete routines that touch no private
  device, including timed routines and modes that the server keeps running
  after the guest has left the network;
- send text commands (`POST /komut`, `POST /soz`);
- ask whether a sentence would match a command, without anything running
  (`POST /komut/dene`, the dry run the listener's early attempt uses). It
  passes the same gates as `POST /komut` and matches in the guest's own
  view; the answer is only "matched" (200) or 404, with no hint of what
  matched. It tells a guest nothing that `POST /komut` would not tell the
  same guest. The difference is that nothing acts, so a guest can try
  sentences without anything visible happening in the home;
- start a "check and repair" round (`POST /onar`);
- read the weather and the floor plans;
- start a drink on a coffee machine that is not marked private. The
  home-only rule for that action looks at where the request comes from, not
  at the level.

A guest cannot see or control private devices directly, see camera video or
the vacuum map, use voice chat, or read or change the allow list. Those paths
answer exactly like a path that does not exist. A routine with `mod_bitir`
or `mod_baslat`, which a guest can create and run, ends the active mode and
so runs that mode's end steps, which may touch private devices; a
guest-started mode can also hold back timed routines for up to 48 hours.

## Private devices

A device record with `"ozel": true` (`ozel` = private) does not exist for
guests and household members. It is missing from every list, room, floor
plan, health report and routine; its state and action paths return the same
404 as an unknown id. Filtering happens in one place: each request works on
its own view of the registry (`_gorunum` in `ev/sunucu.py`), and a helper
that forgets to take a view gets the guest's view. The indirect exceptions:
a mode's end steps and a routine id that ends in `_2` (both under
[Known limits](#known-limits)), ntfy messages, which name private devices
too ([What leaves the house](#what-leaves-the-house)), and voice replies,
which may name them to a household member ([Voice](#voice)).

Only a missing key, `null` or `false` mean "not private". Any other value,
including the text `"false"`, hides the device. Mark every camera private.
If the camera record is not, the server prints a warning at start, and
every guest and household member finds the camera in `GET /cihazlar` (the
panel draws no camera tile for them), reads its settings and can call every
action of its driver through `POST /eylem`: put the
camera to sleep or wake it, and switch night vision, the status light and
motion detection. They still cannot view the picture or use the `/kamera`
paths.

## Lock mode

`EV_ERISIM_KILIT=1` (`kilit` = lock): a guest gets HTTP 403 on every path,
and a short "this device has no permission" page at `/`. Admin, allowed and
household devices are unaffected. A refused visit is still recorded in
`ev/erisim-gorulen.json`, so the owner can approve that device afterwards.

Lock mode covers the server's HTTP port only. It does not stop the voice
satellite (anyone who speaks to it acts as admin), the listener's clip
server, a device that copies an allowed MAC address, or a forwarder on the
server machine that adds no proxy header (its requests arrive as admin).
Routines a guest saved before lock mode was turned on stay, and timed ones
keep firing. Household members pass lock mode and can still end a mode
(see [Known limits](#known-limits)).

With lock mode on, each phone, tablet and computer of the household must be
put on the allow list once.

## Other gates

Checked for every request, in this order, before any route code runs:

1. **Away from home.** The server recognises its home network by the
   gateway's MAC address (`ev/evagi.py`). When the machine is certainly on
   another network, every client except the machine itself gets 403, and
   local devices get no traffic at all: no health checks, no repair scans,
   no commands. When it cannot tell (a full-tunnel VPN at home, a network
   not learned yet), requests are not blocked, but timed routines do not
   fire and, with address repair on (the default), health checks and repair
   wait.
2. **Host and Origin.** The `Host` header must be an IP address, a name
   without dots, a `.local` name or the machine's own host name. A POST with
   an `Origin` header must match `Host`. This blocks DNS rebinding and POST
   requests sent by another website through the visitor's browser. Another
   site can still send GET requests, but it cannot read the answers.
   Tailscale MagicDNS names are refused for the same reason; use the IP
   address.
3. **Level and lock mode**, as above.
4. **The view**, as above.

Further measures in the server:

- Request bodies are limited (16 KiB; the push-to-talk recording has its own
  limit) and sockets time out.
- No file name is ever derived from a request path. There is no static file
  serving.
- Error answers carry no stack trace. Before a driver's error text leaves
  the server, the values of `ev/gizli.json` and the device's addresses are
  replaced.
- `GET /cihazlar` returns no address, MAC, model or token name. Addresses
  appear in one place only: the old and new address in the result of a
  repair round.
- The panel page is served with a Content-Security-Policy that allows no
  external resource.
- **Home-only actions.** Starting a drink on the coffee machine is accepted
  only from another device on the home LAN, whatever its level: not from
  Tailscale, not through a proxy, not from the server machine, and never as
  a routine step. The home LAN is `EV_LANI`, or the server's own /24 when
  that is unset. A VPN that gives a remote device an address inside the
  home LAN counts as home.
- Camera requests that the browser marks as coming from another site (a
  foreign `Referer`, or a foreign `Sec-Fetch-Site`, which browsers send
  only over HTTPS or to localhost) are refused. Over plain HTTP a page that
  sends no `Referer` is not recognised: it can make an admin or allowed
  browser start the stream, though it cannot read the picture. This is
  reasoned from browser specifications; no browser was tried. The camera
  gateway `go2rtc` runs only while someone watches, behind a Unix socket in
  a directory of mode 700, and opens no network port.

## Where secrets are stored

| Secret | Where | Protection |
|---|---|---|
| Device tokens, bridge keys, vendor cloud sessions | `ev/gizli.json` (`gizli` = secret) | git-ignored; mode 600 |
| Home location, lock mode and other settings of a Docker install | `.env`, `compose.override.yaml` | git-ignored; kept out of the image |
| Coffee machine profile (contains its key), client certificates | `ev/kahve_profil.zip`, `ev/*.pem`, `~/.config/ev/ac14k_m.pem` | git-ignored; mode 600 on a service install |
| Allow list (MAC addresses and names) | `ev/erisim.json`, `ev/erisim-gorulen.json` | git-ignored; written with mode 600 |
| API keys of the voice add-on | `/etc/haaland/ortam` on a service install; the shell environment otherwise | root-owned, mode 600; entered with `kurulum/anahtar-gir.sh`, which reads the value hidden and never from the command line |
| Voice satellite key | `yazilim/ses-dugumu/cihaz.json` | git-ignored |
| Conversation memory and transcripts | `yazilim/sohbet/hafiza.md`, `yazilim/sohbet/arsiv/` | git-ignored |

- Secrets are stored in plain text. Anyone who can read those files as the
  service user or as root has them.
- On a Linux service install the server runs as the unprivileged user
  `haaland`, with a hardened systemd unit: no capabilities, read-only system,
  no access to home directories, and write access only to
  `/opt/haaland/app/ev` and its state directory. The API keys in
  `/etc/haaland/ortam` are removed from the home server's environment
  (`UnsetEnvironment`); only the listener receives them. The service was
  started under this unit in a container with systemd booted and an empty
  home. It was never run there with real devices, so whether the hardening
  gets in the way of a driver (discovery broadcasts, reading the neighbour
  table) was not observed.
- The pairing and login tools write `ev/gizli.json` with mode 600. A file
  you create by hand gets your shell's default mode; run
  `chmod 600 ev/gizli.json` once.
- The Docker image contains no user data and no secret; they stay in the
  bind-mounted `./ev` directory.
- The repository contains identifiers of vendors' mobile apps (for the
  Dreame and Xiaomi clouds). They are the same for every user and are not
  account credentials; `THIRD-PARTY-NOTICES.md` explains them.

## What leaves the house

With local drivers only and no voice, the server contacts nothing outside
the home network except the first row.

| To | When | What is sent |
|---|---|---|
| Open-Meteo (`api.open-meteo.com`) | a weather question or `GET /hava` | the coordinates from `EV_KONUM`, rounded to two decimals; no account, no key |
| ntfy.sh | only if `ntfy_konu` is set in `ev/gizli.json`: when a device drops or returns | a short message with the device's name, including private devices, posted to your topic. Anyone who knows the topic name can read it. |
| SmartThings (`api.smartthings.com`) | only with a `smartthings` device | your token and commands |
| Dreame cloud (`*.iot.dreame.tech`) | only with a cloud-connected `dreame` vacuum | the stored session, commands, state and map requests |
| A storage host named by the Dreame cloud | when the vacuum map is shown | a download of the map file from a signed, short-lived address. The host is not fixed in the code; only HTTPS is accepted and no Dreame credential is sent to it. |
| Xiaomi cloud (`account.xiaomi.com`, `*.api.io.mi.com`) | when you run `ev.arac.xiaomi_token`; and at run time only with a `xiaomi_kamera` camera | your login (typed into the tool, not stored; the session is), camera settings; `go2rtc` fetches a stream key for each viewing |
| GitHub, PyPI, astral.sh | at install and update | downloads of code, Python packages and the Python runtime. An update fetches packages only when the selected requirements files differ from the last successful sync (a file changed, or the voice add-on was added). |

Local drivers (`wiz`, `yeelight`, `hue`, `cast`, `webos`, `samsung_klima`,
`miio`, local `dreame`, `homeconnect_yerel`) talk only to the device's own
address. Address repair is the exception inside the home network; see
"Known limits". The app logos of a `webos` TV are downloaded from the TV itself,
not from the internet. Nothing is sent to the authors of Haaland: there is no telemetry
and no update check.

## Voice

The voice add-on is optional and changes the picture. With it:

| To | When | What is sent |
|---|---|---|
| ElevenLabs | cloud speech-to-text: every utterance | the audio; spelling hints that include the **names and aliases of your devices** |
| ElevenLabs | cloud text-to-speech: every spoken reply | the reply text |
| Anthropic | every sentence that no rule layer handled, and once more when a conversation ends (the whole conversation, to rewrite the memory file) | the transcript, recent turns, the persona and memory files, and tool definitions that carry **device ids, names, rooms and actions**; tool results (device states) |
| GitHub, Hugging Face | once | the voice-activity model; the local speech-to-text model if used |

- By default the satellite sends nothing until its own wake word is heard.
  `SES_UYANDIRMA=metin` makes it stream continuously.
- When a satellite that the listener reached in this run drops, the
  listener switches to this machine's microphone, if it has one and the
  `sounddevice` package is installed. For the rest of that run it sends
  speech that microphone picks up to speech-to-text. A satellite that was
  never reached (a wrong address, or an app-only home) does not open the
  microphone. `SES_MIKROFON_YEDEGI=0` turns the switch off.
- With the early attempt switched on (`SES_ERKEN_DENEME=1`; off by default
  and in the Linux unit), a satellite utterance that goes on past 3 seconds
  is sent to speech-to-text up to three more times, in parts (the speech so
  far at 3, 4.5 and 6 seconds). Each part is a paid request. If a partial
  transcript ends in a pause and matches a home command, that command runs
  without waiting for the end of the sentence, so a misheard part that
  happens to match can switch the wrong device. An attempt never sends
  anything to chat by itself: a part that does not match is dropped. A
  part that matched ends the turn and is routed like any sentence, so if
  the real `POST /komut` then fails (timeout, server error), that partial,
  possibly misheard text falls through to chat and reaches Anthropic like
  any unmatched sentence.
- Transcripts of every chat turn are kept on the server in
  `yazilim/sohbet/arsiv/` until someone deletes them, and the listener's log
  contains what was heard.
- In music mode the listener reads `ev/cihazlar.json` and `ev/gizli.json`
  itself and sends to WiZ, Yeelight and Hue lights directly, not through
  the home server.
- **Everyone whose voice reaches the satellite acts as admin.** The listener
  talks to the server from 127.0.0.1. There is no speaker recognition and no
  PIN, and no way to keep a single device out of voice control. A TV, a
  visitor or a voice from outside a window can speak commands.
- Push-to-talk from the app follows the access levels: a guest gets 404, a
  household member's turn cannot reach private devices. The isolation is not
  complete: the chat tool's definition is built once at start and contains
  the names of private devices, and the chat session and memory are shared
  with the satellite, so a reply may mention a private device by name. It
  is not one-way either: a household member's turn can add a note to the
  shared memory or leave turns in the shared session, and the satellite's
  next turn, which runs as admin, reads them.

These rows come from the code. No request to either provider was observed on
the wire while this was written. The details, and the questions to settle
before switching voice on, are in
[privacy-and-cost.md](../skills/setting-up-voice/references/privacy-and-cost.md).

## Known limits

- **A MAC address can be copied.** Someone on the network who learns an
  allowed device's MAC can pose as it.
- **Traffic is plain HTTP.** Another device on the network can read it,
  including camera pictures, and can alter it.
- **Guests are powerful.** Without lock mode a guest controls every
  non-private device and can create, change or delete routines, including
  timed ones that keep firing after the guest has gone.
- **Modes cross the private line.** Ending a mode runs the end steps its
  owner defined, private devices included, and any guest or household
  member can end the active mode or start a new one with a routine. Lock
  mode stops guests here, not household members.
- A guest who creates a routine whose title produces the same id as a
  routine that touches a private device gets an id ending in `_2`, which
  tells them that such a routine exists.
- A device behind a Wi-Fi extender or a second router may appear with that
  box's MAC. Allowing it allows everything behind it.
- The neighbour table is cached for 30 seconds: an address handed to another
  device within that time keeps the old level briefly.
- Phones use a private Wi-Fi address per network. If it rotates, the phone
  becomes a guest again.
- Several drivers do not verify the device's identity: `cast` and
  `samsung_klima` accept any certificate (`samsung_klima` until
  `parmak_izi` is set or learned), and the `wiz` and `yeelight` protocols have no
  authentication at all. A hostile device on the home network can pose as
  one of them. The `hue` driver verifies the bridge unless `tls_dogrulama`
  is `false`.
- **The server searches the home network by itself.** With address repair
  on (`EV_ONARIM`, on by default), a device that stops answering makes the
  server send the brand's discovery broadcast (WiZ, SSDP, mDNS, miIO hello),
  sweep its /24 with one small UDP datagram per address (in the background
  at most every 10 minutes; a round started with `POST /onar`, which any
  guest can send, may sweep again after 20 seconds and checks every
  device's identity without waiting) and probe port 8888 for an air
  conditioner. It does this only while it is on the home network.
  `EV_ONARIM=0` turns repair off; the home-network check may still send one
  small packet to the router.
- A guest can start one repair round after another, each of which may
  sweep the /24 again, and can fill the "recently seen" list with made-up
  MAC addresses so that a real phone drops off it.
- The access levels, the home-network check and address repair are covered
  by tests with fake networks and fake devices. The Turkish reference
  (`ev/README.md`) states that address repair was not tried on a real
  network.
- Tailscale: a tailnet device that is not on the allow list is a guest, so
  everyone in the tailnet has guest access. The Tailscale path was not run
  on a real tailnet.
- The home network is assumed to be a /24. In a wider network, discovery and
  repair cover only the server's /24.

## Hardening

In order of effect:

1. Keep the server off the internet. For access from outside use a private
   VPN you already trust, open the panel by IP address, and turn lock mode
   on.
2. Use a strong Wi-Fi password, and put visitors and untrusted gadgets on a
   guest network that cannot reach the server.
3. Turn on lock mode (`EV_ERISIM_KILIT=1`) and put the household's devices
   on the allow list. Set each phone's private Wi-Fi address to "fixed" for
   the home network.
4. Mark cameras, and anything else guests must not touch, `"ozel": true`.
5. If the panel is only used on the server machine, set
   `EV_HOST=127.0.0.1` (for the service, in `/etc/haaland/ortam`; the
   service, Docker Compose and `./haaland baslat ev` all set `0.0.0.0`).
6. Run the Linux service install rather than a root shell: it runs as an
   unprivileged user with a hardened unit. Limit who can log in to that
   machine; every login is an admin.
7. Keep `ev/gizli.json` at mode 600. Never commit it, paste it into a chat
   or an issue, or pass a secret on a command line.
8. With voice: place the satellite where only the household speaks, set a
   spending limit in each provider's account, and leave the recording
   switches off.
9. Do not add devices whose misuse is dangerous (door locks, garage doors)
   to a server that guests or a voice satellite can reach.
10. Update with `kurulum/guncelle.sh`; it backs user data up first.

The agent-facing version of this page, with the commands for the allow list,
is
[access-and-exposure.md](../skills/setting-up-haaland/references/access-and-exposure.md).
