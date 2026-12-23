# Who can reach the panel, and what that protects

Read this before telling the human anything about security. The panel has
no password and no TLS by design. Protection comes from three things: where
the server listens, which device is asking, and the home Wi-Fi password.

## Contents

- [Where the server listens](#where-the-server-listens)
- [Access levels](#access-levels)
- [What a guest can do](#what-a-guest-can-do)
- [Private devices](#private-devices)
- [Lock mode](#lock-mode)
- [Managing the allow list](#managing-the-allow-list)
- [Access from outside the home](#access-from-outside-the-home)
- [Other gates](#other-gates)
- [Other listeners of the voice add-on](#other-listeners-of-the-voice-add-on)
- [What this does not protect against](#what-this-does-not-protect-against)
- [Checks](#checks)

## Where the server listens

`EV_HOST` is the bind address, `EV_PORT` the port (default 8757).

| How the server was started | `EV_HOST` | Reachable from |
|---|---|---|
| `python -m ev.sunucu` | `127.0.0.1` | this machine only |
| Linux service (`haaland-ev.service`) | `0.0.0.0` | every device on the home network, and any VPN interface of the box |
| `docker compose up -d ev` (host networking) | `0.0.0.0` | same |
| `./haaland baslat ev` | `0.0.0.0` | same |
| `./haaland demo` | always `127.0.0.1` | this machine only |

To keep the Linux service local to the box, put `EV_HOST=127.0.0.1` in
`/etc/haaland/ortam` and restart. When the server listens on the network,
its start-up log says so: `DIKKAT: sifre yok` (attention: no password).

## Access levels

The level comes from the two ends of the TCP connection, never from a
header, cookie or login.

| Level | Who | Sees and does |
|---|---|---|
| `yonetici` (admin) | A request from the machine the server runs on (loopback, or the machine's own address) | Everything, and manages the allow list |
| `izinli` (allowed) | A device whose MAC address is on the allow list, or a Tailscale address on the list | Everything including private devices; cannot manage the list |
| `ev_halki` (household) | On the allow list with the household flag | The guest's view (no private devices); may use voice chat from the app; passes lock mode |
| `misafir` (guest) | Every other device on the network, also when its MAC cannot be found | Everything that is not private |

Consequences that surprise people:

- On a headless box nobody is admin in a browser. The admin screen of the
  panel (allow list, recent visitors) only appears on the box itself.
  Manage the list from the command line, or reach the box's loopback through
  an SSH tunnel: `ssh -L 8757:127.0.0.1:8757 USER@BOX`, then open
  `http://127.0.0.1:8757` on the laptop. Through the tunnel you are admin.
- Therefore everyone who can log in to the box, and every program on it, is
  admin.
- Headers can only lower a level. A request from the box that carries a
  proxy header (`X-Forwarded-*`, `Forwarded`, `X-Real-IP`, `Via`,
  `Tailscale-*`) is treated as guest. A forwarder on the box that adds none
  of them (a TCP stream proxy, socat, nginx with a bare `proxy_pass`) passes
  every outside request on as admin, lock mode or not, whenever the `Host`
  it forwards is an IP address, a name without dots, a `.local` name or the
  box's host name.
- In Docker with a bridge network and a published port, no request arrives
  from the server's own machine: the Docker host itself is a guest, and lock
  mode refuses it too. Path B therefore uses host networking
  ([docker.md](docker.md)).

## What a guest can do

With lock mode off, any device on the home network can, without being on
any list: open the panel; see and control every device that is not private
(lights, TV, air conditioner, vacuum, coffee machine); run, create, change
and delete routines that touch no private device, including timed routines
that keep firing after the guest has left; send text commands; ask whether
a sentence would match a command without anything running (`POST
/komut/dene`: only "matched" or 404, in the guest's own view, so nothing
`POST /komut` would not tell them); start a "check devices" round, and
another as soon as one ends.

A guest cannot: see or control private devices directly, see camera video,
see the vacuum map, use voice chat, or manage the allow list. Those answer
exactly like a path that does not exist. But a guest's routine with
`mod_bitir` or `mod_baslat` ends the active mode, and the mode's end steps
then run on whatever its owner put in them, private devices included.

Say this to the human in plain words: "Anyone on your Wi-Fi can switch your
lights and TV from their browser unless we turn on the lock."

## Private devices

A device record in `ev/cihazlar.json` with `"ozel": true` (private) does not
exist for guests and household members: it is missing from every list, room,
floor plan, health report and routine. Only a missing key, `null` or `false`
means "not private". Any other value, including the text `"false"` or `0`,
hides the device.

Mark every camera private. The sample file does. If the first camera record
is not private, the server prints a warning at start, and every guest and
household member finds the camera in the device list (the panel draws no
tile for it), reads its settings and can call
every action of its driver: sleep and wake, night vision, the status light,
motion detection. They still cannot view it.

## Lock mode

`EV_ERISIM_KILIT=1` (also `evet`, `acik`, `true`, `on`): a guest gets HTTP
403 on every path, and a short "this device has no permission" page at `/`.
Admin, allowed and household devices are unaffected. A refused device is
still recorded as a recent visitor, so it can be approved afterwards.

Lock mode covers the server's HTTP port only. It does not stop the voice
node (anyone who speaks to it acts as admin), the listener's clip server, a
device that copies an allowed MAC address, or a forwarder on the box that
adds no proxy header. Routines a guest saved before the lock stay, and timed
ones keep firing.

Set it in `/etc/haaland/ortam` (path A), `compose.override.yaml` (path B) or
the environment of the command (path C), then restart.

With lock mode every household phone, tablet and the app's devices must be
put on the allow list one by one.

## Managing the allow list

The list is `ev/erisim.json` next to the device file. The tool is
`ev.arac.erisim` (access). It sends nothing to the network and the running
server sees a change on the next request, without a restart.

Path A (run as the service user through the wrapper):

```
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim liste
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim ekle a4:83:e7:11:22:33 "Deniz phone"
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim ekle 3c:22:fb:44:55:66 "Ada tablet" --ev-halki
sudo /opt/haaland/app/kurulum/arac.sh ev.arac.erisim kaldir a4:83:e7:11:22:33
```

Path B: `docker compose run --rm ev python -m ev.arac.erisim liste`.
Path C: `yazilim/.venv/bin/python -m ev.arac.erisim liste`.

- `liste` (list) prints `İzinli cihazlar` (allowed devices) and
  `Son görülen, izinsiz cihazlar` (recently seen, not allowed): MAC, a
  device-type hint, last address, last and first time seen. The server
  writes that file at most once a minute and keeps 7 days.
- `ekle` (add) takes a MAC in any spelling and a name of 1 to 40 characters:
  letters, digits, spaces and `- _ . ' ( ) +`. Adding a device that is
  already listed renames it.
- `--ev-halki` makes the device household level. Adding again without the
  flag makes it fully allowed.
- `kaldir` (remove) exits 1 if the device was not listed.

Adding a phone without typing a MAC:

1. The human opens the panel address on the phone, on the home Wi-Fi. With
   lock mode a refusal page appears; that is enough.
2. Wait up to a minute, run `liste`, find the new line by time and type
   hint.
3. Confirm with the human that the line is their phone. Do not allow a
   visitor whose address is the router's own address (often `192.168.1.1`):
   that line stands for everyone behind the router or a Wi-Fi extender.
4. `ekle` with a name the human chooses. The phone reloads the page.

The type hint is what the browser claims and can be faked. The MAC is what
counts.

Phones use a private Wi-Fi address per network. Tell the human to set it to
"Fixed" for the home network (iPhone: Wi-Fi, the network's info button,
Private Wi-Fi Address). With "Rotating", or after "forget this network", the
MAC changes and the phone is a guest again.

## Access from outside the home

Never forward a router port to the server. Never publish it through a public
reverse proxy or tunnel (`tailscale funnel`, Cloudflare Tunnel, ngrok): the
panel has no password.

The supported way is a private VPN the human already uses. Tailscale is
handled explicitly:

- The service listens on all interfaces, so the box's Tailscale address
  answers on the same port.
- A Tailscale device has no MAC. Put its Tailscale address on the list:
  `... ev.arac.erisim ekle 100.64.0.22 "Deniz laptop"`. The device's
  Tailscale app or `tailscale status` shows the address.
- A Tailscale device that is not on the list is a guest: without lock mode
  it controls every non-private device. Everyone in the tailnet, including
  people a node was shared with, has that access. With remote access in use,
  recommend lock mode.
- Open the panel by Tailscale IP address. MagicDNS names such as
  `box.tailnet-name.ts.net` are refused (`bu adla erisim kapali`).

Installing and logging in to Tailscale is the human's own step (an account
login they type themselves). This path was not run during the writing of
this skill; the rules above come from the code and its tests.

## Other gates

- **Host name check.** The server accepts requests addressed to an IP
  address, a name without dots, `name.local`, or the machine's own host
  name. Other names get 403 `bu adla erisim kapali; IP adresiyle gir`. This
  blocks DNS rebinding.
- **Away from home.** The server remembers its home network by the router's
  MAC address once it has verified its devices. If the machine is later on a
  different network (a laptop carried elsewhere), every client except the
  machine itself gets 403 `Ev ağında değilim; erişim kapalı`, and local
  devices get no traffic.
- **Coffee only from home.** Starting a drink on a coffee machine is
  accepted only from the home network range, whatever the access level.
  The range is the server's own /24 unless `EV_LANI` says otherwise (see
  [settings.md](settings.md)).

## Other listeners of the voice add-on

Only with the voice add-on (`setting-up-voice`), the listener process opens
more than the panel port. This comes from the code; it was not run here.

- `127.0.0.1:8759` (talk from the app) and `127.0.0.1:8758` (music mode
  control): loopback only.
- A clip server on the machine's home network address, on a port the system
  picks: the voice node fetches each spoken reply from it. It holds at most
  8 clips in memory under random, unguessable names and has no access check
  of its own.
- In music mode, one listening socket per Yeelight lamp on the home network
  address, also on a system-picked port: the lamp connects back to it.

A firewall on the box that only allows port 8757 blocks the last two.
Allow the voice node's and the lamps' addresses to reach the box instead of
opening the box to every address.

## What this does not protect against

Tell the human the ones that apply.

- A MAC address can be copied. Someone on the Wi-Fi who learns an allowed
  phone's MAC can pose as that phone. The Wi-Fi password is the real gate.
- Traffic is plain HTTP. Another device on the network can read it,
  including camera pictures.
- A device behind a Wi-Fi extender or second router may appear with the
  extender's MAC. Allowing it allows everything behind it.
- Everyone who can speak to the voice node is fully trusted: "open the
  camera" works for a visitor in the room.
- A guest can create, change and delete routines that involve no private
  device, including timed ones that keep firing after the guest has left,
  and can end the active mode, which runs its end steps on private devices
  too. Household members can end a mode even with lock mode on.
- The neighbour table is cached for 30 seconds: an address handed to another
  device within that time keeps the old level briefly.

## Checks

On the server machine (`SKILL_DIR` is the skill's directory):

```
python3 SKILL_DIR/scripts/check_server.py              # as admin: all devices, lock state
python3 SKILL_DIR/scripts/check_server.py --as-guest   # as a device that is not on the list
```

On path B, when the host has no Python: `docker compose exec -T ev python - --as-guest < SKILL_DIR/scripts/check_server.py`.

Expected with lock mode on: the guest run prints one refusal line and exits
2. Expected with lock mode off: the guest run lists every device except the
private ones.

To show the human the guest's view before deciding, the demo can pretend:
`EV_DEMO_DUZEY=misafir ./haaland demo` opens the fake house as a guest, and
`EV_DEMO_DUZEY=misafir EV_DEMO_KILIT=1 ./haaland demo` shows the refusal
page.

From another device on the network that has a copy of the script:
`python3 check_server.py --url http://192.168.1.50:8757` reports the level
that device has.
