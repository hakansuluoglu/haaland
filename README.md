<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.png">
    <img src="docs/img/logo-light.png" alt="Haaland" width="340">
  </picture>
</p>

<p align="center">
  <b>A smart-home server you run yourself. It talks to your lights, TV, air conditioner, vacuum and<br>
  coffee machine directly and puts them on one web panel.</b><br>
  For people who want to own the software that runs their home and who work with a coding agent.
</p>

<p align="center">English · <a href="README.tr.md">Türkçe</a></p>

![The Haaland panel: a living room with its floor plan, lights, TV and routines](docs/img/panel-salon-desktop.png)

<p align="center"><sub>The built-in demo after its device check: fake devices in an invented home. Every screenshot on this page comes from it.</sub></p>

## The idea

Haaland is one Python server on a box in your home. There is no Home Assistant underneath and no
vendor hub app in between. Each brand is one driver file in `ev/suruculer/` (drivers) that speaks
the device's own protocol, on the local network wherever the device allows it. The server gives
every device the same HTTP API, a web panel, routines, schedules and health checks. An iPhone and
Mac app and an optional Turkish voice assistant sit on top.

No two homes have the same devices, rooms and wishes, so "clone and run" cannot finish the job.
The repository therefore carries six agent skills. Your coding agent reads them and does the set-up
in your home: it installs the server, finds and pairs your devices, draws your rooms, and writes a
driver for a device nobody has supported yet. You answer questions and press the buttons that only
a person can press.

## Why "Haaland"

<p align="center">
  <img src="docs/img/messi-ronaldo.svg" alt="Two ginger tabby cats: Ronaldo asleep on the left, Messi keeping watch on the right" width="560"><br>
  <sub>Ronaldo (asleep) and Messi (on watch).</sub>
</p>

Two cats live in the home this was built for: Messi and Ronaldo. The home wanted a third friend, a
digital one that switches the lights and answers when spoken to, so it got the next name on the
team sheet: Haaland. A 3D-printed robot dog is planned, so that Haaland gets legs one day.

## See it in two minutes

The demo serves the real panel with 17 fake devices in 4 rooms. It reads none of your files,
listens on `127.0.0.1` only and sends nothing to your network. You need git and Python 3.13 or newer.

```sh
git clone https://github.com/hakansuluoglu/haaland.git
cd haaland
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt
yazilim/.venv/bin/python -m ev.panel_demo
```

If your `python3` is older than 3.13 (Debian 12 and Raspberry Pi OS bookworm ship 3.11), the
install fails. Make the environment with [uv](https://docs.astral.sh/uv/) instead of the two middle
lines: `uv venv --python 3.14 yazilim/.venv`, then
`uv pip install --python yazilim/.venv/bin/python -r requirements.txt`.

Open <http://127.0.0.1:8780>. Stop it with Ctrl+C. Things to try: drag a lamp's brightness and
open the TV remote. One lamp in the living room starts as "Bağlantı yok" (no connection) because
it "moved" to another address: run the device check from the connection button at the top right,
and it finds the lamp again.

- `EV_DEMO_PORT=8781` in front of the last command picks another port. `./haaland demo` is the
  short form once the environment exists.
- With Docker instead of Python: `docker compose --profile demo up --build demo`, same address
  (`HAALAND_DEMO_PORT=8781` in front picks another port). It was checked from inside the container
  only. If the page does not open on the host (seen with colima on a Mac), the notes at the top of
  `compose.yaml` show how to check.
- The floor plan of the living room is drawn from the example room description,
  `ev/salon/salon-kroki-cihazlar.ornek.json` (`salon` = living room, `kroki` = floor plan,
  `ornek` = example).

## Set it up with your agent

The real set-up is a conversation with your coding agent. Start the agent in the clone and type,
for example:

> Set up Haaland in my home. Show me the demo first, then install it on my Raspberry Pi and add my lights and my TV.

The agent picks the matching skill. The first two come in this order; the other four are independent.

| Skill | What it does | What you will be asked |
|---|---|---|
| [`setting-up-haaland`](skills/setting-up-haaland/SKILL.md) | The demo, the choice of machine, the install (Linux service, Docker, or a Mac to try), who may open the panel; later update, backup, rollback and uninstall | Which computer at home is always on, who else uses your Wi-Fi, to give that computer a fixed address in the router |
| [`adding-devices`](skills/adding-devices/SKILL.md) | Finds and pairs your devices, writes them to `ev/cihazlar.json` (the device registry) and checks each one; routines; devices that show as disconnected | Your rooms and devices, whether it may search your network, to press the Hue bridge button, accept the prompt on the TV and type vendor logins yourself in a terminal |
| [`writing-device-drivers`](skills/writing-device-drivers/SKILL.md) | For a device no driver covers: researches how it is controlled, then writes, tests and registers a driver | Brand, exact model and the app you use today; permission before each contact with the device or a vendor cloud |
| [`drawing-floor-plans`](skills/drawing-floor-plans/SKILL.md) | Draws a room as a top-down plan with each device as a button where it stands | Rough measurements or a photo of a hand sketch; where doors, windows, furniture and devices are |
| [`customizing-the-panel`](skills/customizing-the-panel/SKILL.md) | Colours, density, names and order, a tile for a new device type, a translation of the interface | What bothers you, in words or a screenshot; to pick between variants shown as pictures |
| [`setting-up-voice`](skills/setting-up-voice/SKILL.md) | The optional Turkish voice assistant: satellite, push-to-talk, API keys, persona | How you want to talk to it, whether you accept its cloud services and their cost, to type the keys yourself |

No skill searches your network, makes a device do something you would notice, logs in to a vendor
cloud or opens the server to your home network without asking you first. The installed server does
search on its own when a device stops answering; see "Health and repair" below. Your device list,
tokens and keys stay in git-ignored files on your machine.

Three ways to load the skills:

1. **Open the clone in your agent.** The repository exposes them at `.claude/skills` and
   `.agents/skills`. Skill discovery was checked with Claude Code 2.1.353, Gemini CLI 0.54.4 and
   opencode 1.18.31; other agents were not tried.
2. **Install the Claude Code plugin**, which makes them available in every directory:
   `/plugin marketplace add hakansuluoglu/haaland`, then `/plugin install haaland@haaland`.
3. **Copy** the skill directories into the place your agent reads skills from, for example
   `cp -R skills/setting-up-haaland skills/adding-devices ~/.claude/skills/`.

[skills/README.md](skills/README.md) has the details. An agent that changes Haaland's code reads
[AGENTS.md](AGENTS.md).

## What it can do today

- **Rooms and floor plans.** Every room is a page of tiles. A room with a drawn plan also shows
  its devices where they stand, and a tap on the plan switches them.
- **Lights.** On and off, brightness, colour and white tone, plus one tile for all lights of a room.
- **TV and sound.** An LG webOS TV: apps, inputs, volume, a touchpad and arrow remote, text entry.
  The volume of a Google Cast soundbar.
- **Climate.** A Samsung air conditioner: temperature, mode, fan, swing, off timer. Xiaomi air
  purifiers: mode, fan speed and the air-quality reading.
- **Vacuum.** A Dreame robot: start, pause, return to dock and its map with rooms; room cleaning
  and the station on one model.
- **Coffee.** A Home Connect machine: its favourites and drink menu. The panel starts a drink only
  on press-and-hold. The server accepts the request from any other device on the home network,
  guests included, and never from a routine, voice, a Tailscale address, a proxy or the server
  machine itself (a VPN that gives a remote device a home address counts as home).
- **Camera.** A still frame, live view, settings and announcements. Video and the camera tile are
  shown only to admin and allowed devices. Mark the camera private (`"ozel": true`): otherwise every
  guest can still put the camera to sleep or turn off its motion detection through the HTTP API.
- **Routines and schedules.** A routine is a list of steps started by a tap, a phrase, a clock time
  or sunrise and sunset with an offset. Sun times are calculated on the server, without the internet.
- **Health and repair.** Every device is polled. One that stops answering is searched for by its
  identity, and if it turns up at a new IP address the server corrects the record by itself
  (tested with fake networks only). The search sends discovery broadcasts and sweeps the server's
  /24, only while the server is on the home network. `EV_ONARIM=0` turns repair off.
- **iPhone and Mac app.** Built from source with Xcode. It embeds the panel and adds push-to-talk.
  A full push-to-talk turn against a running voice listener was not tried with this source tree.
- **Voice, optional.** A voice satellite or push-to-talk, in Turkish. Home commands are matched by
  rules without a language model, everyday forms included ("ışıkları kapatsana", "filmi durdur"),
  and so is a fixed set of English patterns ("turn off the lights", "volume up", "Pause TV"), not
  free English. Speech goes to ElevenLabs and the chat to Anthropic, both paid per use.

<table>
  <tr>
    <td align="center"><img src="docs/img/panel-light-phone.png" width="210" alt="Lamp sheet with brightness, white tone and colour"><br><sub>Lights</sub></td>
    <td align="center"><img src="docs/img/panel-tv-phone.png" width="210" alt="TV remote with apps, touchpad and volume"><br><sub>TV remote</sub></td>
    <td align="center"><img src="docs/img/panel-climate-phone.png" width="210" alt="Air conditioner dial over the floor plan"><br><sub>Climate</sub></td>
    <td align="center"><img src="docs/img/panel-vacuum-phone.png" width="210" alt="Robot vacuum map with rooms"><br><sub>Vacuum map</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/panel-coffee-phone.png" width="210" alt="Coffee machine favourites and drinks"><br><sub>Coffee</sub></td>
    <td align="center"><img src="docs/img/panel-camera-phone.png" width="210" alt="Camera sheet with a still frame and settings"><br><sub>Camera</sub></td>
    <td align="center"><img src="docs/img/panel-routines-phone.png" width="210" alt="Routine list with timed routines"><br><sub>Routines</sub></td>
    <td align="center"><img src="docs/img/app-home.png" width="210" alt="The iPhone app with the talk button"><br><sub>iPhone app</sub></td>
  </tr>
</table>

<p align="center"><img src="docs/img/panel-repair-desktop.png" width="760" alt="Device check: 16 connected, one address corrected, one with a problem"></p>
<p align="center"><sub>The device check after a lamp changed its address.</sub></p>

## Supported devices

One row per driver. The tests run every driver against a fake device. The last column repeats what
the notes in each driver file say was tried on real hardware, on at most one unit each.

| Driver | Devices | Path | Tried on real hardware |
|---|---|---|---|
| `wiz` | WiZ bulbs | local, UDP | On, off and state read on one bulb. Colour, white tone and brightness only against a fake. |
| `yeelight` | Yeelight lamps | local, TCP; "LAN Control" switched on once in the vendor app | On, off and state read on one lamp. The rest only against a fake. |
| `hue` | Philips Hue lights and rooms, through the bridge | local, HTTPS | State read and on/off on one bridge. Colour and white tone only against a fake. The pairing tool's own note says it was not run on a real bridge. |
| `webos` | LG webOS TV | local, websocket | The driver file has no note. |
| `cast` | Google Cast speaker or soundbar, volume only | local, TLS | Not run on a real device. |
| `samsung_klima` | Samsung air conditioners with the port-8888 local API (2016 to 2019) | local, HTTPS | One unit: state read, on and off, temperature and the option values listed in the driver file. Cooling mode was not tried. Whether the pairing tool fetched that unit's token is not on record, so treat pairing as untested. |
| `miio` | Xiaomi air purifiers, 8 models | local, UDP; token fetched once from the Xiaomi account | `zhimi.airp.meb1`: state read, and writing a value back. The other models come from the vendor's published definitions. |
| `dreame` | Dreame robot vacuums, 27 models; settings, station and room cleaning for the L20 Ultra only | cloud (Dreamehome account); local for a vacuum registered in Xiaomi Home | One L20 Ultra through the cloud: login, device list, state read and a read-only dump. No command or setting was sent to a real vacuum. The local path was not run. The map was decoded only from synthetic files. |
| `xiaomi_kamera` | Xiaomi camera C500 Pro | settings through the Xiaomi cloud; video through go2rtc and ffmpeg, which you install yourself | A still frame, reading settings and the local hello. Live video, sound and writing settings were not run on a real camera. |
| `homeconnect_yerel` | Home Connect coffee machine | local, TLS-PSK; profile downloaded once with a third-party tool | One Siemens EQ.700: the encrypted handshake, reading all values, a read-only dump in standby, and the driver reading state and favourites. Nothing was written to it: power, drinks, favourites and options only against a fake. |
| `smartthings` | Samsung SmartThings devices | cloud | The driver file has no note. Personal access tokens now expire after 24 hours, so it is not usable day to day. |

There is no driver yet for Tuya or Smart Life, TP-Link Kasa or Tapo, IKEA, Shelly, Sonos, Roborock,
Matter, HomeKit-only devices, or Zigbee and Z-Wave devices without a Hue bridge. Details per driver:
[docs/supported-devices.md](docs/supported-devices.md).

## How it is built

```mermaid
flowchart LR
  B["Browser"] --> S
  A["iPhone and Mac app"] --> S
  V["Voice satellite"] --> L["Voice listener, optional"]
  L <--> S
  S["Home server: HTTP API, panel, routines, health and repair"] --> D["One driver per brand"]
  D --> N["Devices on the home network"]
  D -.-> C["Vendor cloud, where a device has no local path"]
```

- Every driver implements one contract, `ev/surucu.py`: named actions, `durum()` (state) and
  `saglik()` (health). The panel, the API, routines and voice see only that contract, so a new
  brand is one file and its tests.
- The server is Python's standard `http.server` with no web framework. The panel is one HTML file
  with no build step, and the app is a thin client that embeds it.
- Each driver touches the network in one place. Tests replace that place with a fake device, and
  the demo does the same with the real driver classes.
- That is why about 6,500 Python tests and 147 Swift tests run without hardware or a network.
- Local control is preferred. A driver uses a vendor cloud only when the device offers nothing else.

The API, the driver contract and the data files are described in [docs/architecture.md](docs/architecture.md).

## Security model

The panel has no password and no TLS. This is a design decision. Protection comes from where the
server listens, which device is asking, and your Wi-Fi password.

- `python -m ev.sunucu` listens on `127.0.0.1` only. The Linux service, Docker Compose and
  `./haaland baslat ev` listen on the whole home network.
- The access level comes from the TCP connection, never from a header or a login. The server
  machine is `yonetici` (admin), a device whose MAC address is on the allow list is `izinli`
  (allowed), and everything else on the network is `misafir` (guest). A fourth level, `ev_halki`
  (household), is an allow-list entry that sees what a guest sees plus the vacuum map, may also
  talk to the assistant from the app, and passes lock mode.
- A guest can open the panel, control every device that is not private, and run, edit and
  schedule routines; a timed routine a guest creates keeps running after they leave. In plain
  words: anyone on your Wi-Fi can switch your lights and TV, unless you turn on lock mode
  (`EV_ERISIM_KILIT=1`), which answers every guest with 403.
- A device marked `"ozel": true` (private, meant for cameras) does not exist for a guest or a
  household device in the panel and the API. Still, a guest's or household device's routine that
  ends or replaces the active mode runs that mode's end steps, which may switch it, and the voice
  chat may name it to a household member; see [docs/security.md](docs/security.md).
- With the voice add-on, anyone whose voice reaches the satellite acts as admin, private devices
  included.
- Never forward a router port to the server and never publish it through a public tunnel or
  reverse proxy. A forwarder on the server machine that adds no proxy header even turns outside
  requests into admin requests. For access from outside, use a private overlay network such as
  Tailscale, put the remote device's address on the allow list and turn on lock mode; without lock
  mode every tailnet device that is not on the list is a guest and can control every device that
  is not private. This was not tried on a real tailnet.
- Not protected: a MAC address can be copied, and traffic inside your network is plain HTTP.

The full description is in [docs/security.md](docs/security.md). To report a vulnerability, see
[SECURITY.md](SECURITY.md).

## Language

The code is Turkish: identifiers, comments, HTTP routes, JSON keys, the panel's text and the voice
commands. The README, `docs/`, the skills and `AGENTS.md` are English, and
[docs/glossary.md](docs/glossary.md) translates the words you will meet (`cihaz` = device, `oda` =
room, `surucu` = driver). A contribution follows the language of the file it touches and does not
rename existing code. You do not need to speak Turkish to write a driver: the contract uses a few
dozen words and the driver templates are commented in English. Translating the panel is a job the
`customizing-the-panel` skill covers. The app and the voice commands have no translation path yet.
The technical references of the server and the voice add-on, `ev/README.md` and
`yazilim/README.md`, are in Turkish.

## Status and limits

- Haaland was built for one home and runs there. That is all the field use it has had.
- Each driver was developed against one model. Expect the first real action on another model to
  need a fix; the `writing-device-drivers` skill is for that.
- One camera and one LG TV per home. The server finds and repairs devices only inside its own /24
  network, so a box on a guest Wi-Fi or another VLAN will not work.
- **Linux box, recommended.** An always-on 64-bit Linux machine with systemd, installed with
  `kurulum/kur.sh`. The installer was run in Debian 12 and 13 containers on arm64; start, update,
  rollback and uninstall in a Debian 13 container with systemd running. The voice add-on
  (`kur.sh --ses`) was installed in a Debian 12 container without systemd running, so its unit was
  never started. Raspberry Pi hardware, Ubuntu and x86_64 are expected to work and untested.
- **Docker.** On Linux with host networking. The image and the service were run with an empty
  home and reached from the same machine only; device discovery and access levels from a container
  are untested. Docker Desktop on macOS or Windows is expected to run the demo only, because its
  host network is a virtual machine; this was not tried.
- **Mac.** An Apple Silicon Mac is fine for trying, not as the permanent home server. Intel Macs,
  32-bit systems and Windows without Linux are not supported.
- **App.** Xcode 26, iOS 26 and macOS 26, built from source; there is no App Store build. The
  iPhone app was run in the Simulator against the demo. The Mac target was built, not launched.
- **Voice.** The satellite firmware configuration compiles with ESPHome; the flashing step was not
  run while the instructions were written.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) says how to set up, test and send a change. The contribution
that helps most is a driver for a device you own, or a correction to an existing driver from your
model. The `writing-device-drivers` skill takes your agent through it, including the fake device
that lets the tests run without your hardware.

## Licence

MIT, see [LICENSE](LICENSE). Code and data adapted from other projects keep their notices in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Two small adapted parts are under the Apache
License 2.0; that file names them and holds the licence text.

Haaland is the name of this software only. The project is not affiliated with or endorsed by any
person or organisation of the same name, nor by the makers of the devices it talks to.
