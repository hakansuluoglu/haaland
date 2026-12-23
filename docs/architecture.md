# Architecture

How Haaland is built, for someone who will read or change the code. The code
is Turkish; each Turkish identifier is translated the first time it appears,
and [glossary.md](glossary.md) lists them all.

The authoritative text is always the code. Every Python module starts with a
long docstring that states its contract. `ev/README.md` and
`yazilim/README.md` are the long references, in Turkish.

## Contents

- [The pieces](#the-pieces)
- [One action, from tap to packet](#one-action-from-tap-to-packet)
- [HTTP API](#http-api)
- [Driver contract](#driver-contract)
- [User data files](#user-data-files)
- [Configuration](#configuration)
- [State and logs](#state-and-logs)

## The pieces

```
 phone / browser ──HTTP──┐                       ┌── UDP/TCP/TLS ──> devices on the LAN
 iPhone / Mac app ──HTTP─┤   ev.sunucu (8757)    │
                         ├──> gates > view > ────┤── HTTPS ────────> vendor clouds
 voice listener ──HTTP───┘    route > driver     │                   (cloud drivers only)
 (127.0.0.1)                                     └── subprocess ───> go2rtc (camera video)
```

Two Python packages and one app. `ev/` (home) never imports `yazilim/`
(software; the voice add-on). The voice listener is a second process that
talks to the home server over HTTP on the loopback interface, with one
exception: in music mode it imports `ev/muzik_lamba.py`, reads the device
registry and the Hue key itself and sends to the lights directly, because
that path is too fast for HTTP. The listener also holds its own connection
to the voice satellite (ESPHome API, TCP 6053) and serves the reply audio
to it from a small clip server on the home network.

| Piece | Code | What it does |
|---|---|---|
| Server | `ev/sunucu.py` (`sunucu` = server) | One process. `ThreadingHTTPServer` from the standard library, no web framework. Serves the panel and the HTTP API, owns every driver object, and starts the background loops below. |
| Panel | `ev/panel.html` | One HTML file with inline CSS and JavaScript, served at `/`. It polls the API and draws every device from what `GET /cihazlar` (`cihazlar` = devices) says. `GET /surum` (`surum` = version) returns a fingerprint of the file; an open panel reloads itself when it changes. |
| Demo | `ev/panel_demo.py` | The same server and panel with fake devices. Binds 127.0.0.1 only, reads no user file. |
| Drivers | `ev/suruculer/` (`surucu` = driver), contract in `ev/surucu.py` | One class per brand or protocol. Eleven are registered; see [supported-devices.md](supported-devices.md). |
| Registry | `ev/kayit.py` (`kayit` = registry) | Loads `ev/cihazlar.json` and `ev/gizli.json` (`gizli` = secret), then lays `ev/ogrenilen.json` (`ogrenilen` = learned) over the device records. |
| Routines | `ev/rutin.py` | Named lists of steps. Validates what the panel sends, writes `ev/rutinler.json` atomically, runs a routine and builds its one-sentence summary. |
| Scheduler | `ev/zamanlayici.py` (`zamanlayici` = timer), `ev/gunes.py` (`gunes` = sun) | One thread that fires routines with a `zaman` (time) block at a clock time, sunrise or sunset. Sun times are computed locally. |
| Modes and sleep timers | `ev/mod.py`, `ev/kapanma.py` (`kapanma` = switching off) | A routine can start a mode ("film mode") that holds until another routine ends it. `POST /kapanma/<id>` switches a device off after N minutes. |
| Health | `ev/saglik.py` (`saglik` = health) | One thread calls each driver's `saglik()`: every 60 s by default, 120 s for `samsung_klima`, 300 s for `smartthings`. After a failure it retries every 20 s; three failures in a row mark the device `kopuk` (disconnected). A TV or soundbar that does not answer is `kapali` (off) instead and counts no failure. Optional push through ntfy.sh. |
| Address repair | `ev/onarim.py` (`onarim` = repair), `ev/ag.py` (`ag` = network) | When a device stops answering, finds it again on the server's /24 by identity (MAC, bridge id, certificate fingerprint, ...) and writes the new address to `ev/ogrenilen.json`. Never guesses by type or name. |
| Home-network check | `ev/evagi.py` (`ev agi` = home network) | Recognises the home by the gateway's MAC address. When the machine is certainly on another network, local devices get no traffic and other clients get 403. |
| Access levels | `ev/erisim.py` (`erisim` = access) | Decides who is asking from the TCP peer address, never from a header. See [security.md](security.md). |
| Floor plans | `ev/kroki.py` (`kroki` = sketch), `ev/arac/kroki_ciz.py` | A room may have a top-down plan: two files in `ev/<room>/`. The server passes the SVG through an allow-list and serves it as JSON at `GET /kroki/<oda>` (`oda` = room). |
| Text commands | `ev/komut_ev.py` (`komut` = command) | A rule-based Turkish grammar, no language model; everyday verb forms ("kapatsana", "açar mısın") are reduced to the plain verb, and a fixed set of English patterns ("turn off the lights", "volume up", "Pause TV") is rewritten to Turkish first. `POST /komut` and `POST /soz` (`soz` = utterance) match a sentence to a routine or a device action; `POST /komut/dene` only says whether it would match. |
| Weather | `ev/hava.py` (`hava` = weather) | Fetches a forecast from Open-Meteo and turns it into a spoken Turkish sentence. |
| Camera gateway | `ev/kamera.py` | Starts `go2rtc` on demand as a child process behind a Unix socket and relays only fixed requests. Stops it 45 s after the last viewer. |
| Vacuum map | `ev/supurge_harita.py` (`supurge` = vacuum, `harita` = map) | Serves the robot vacuum's own map. Only for a cloud-connected vacuum whose model has the driver's advanced support (today one model). |
| Tools | `ev/arac/` (`arac` = tool) | Command-line programs run as `python -m ev.arac.<name>`: discovery, pairing, repair, access list, floor-plan drawing. |
| Voice listener | `yazilim/ses/dinleyici.py` (`ses` = voice, `dinleyici` = listener) | Optional second process. Takes audio from a voice satellite, this machine's microphone or push-to-talk; transcribes it; routes the sentence; speaks the answer. Music mode (`ses/muzik_modu.py`) makes lights follow music it analyses locally. |
| Chat | `yazilim/sohbet/` (`sohbet` = chat) | Claude with the persona in `sohbet/karakter.md`, a memory file and five tools: `ev_kontrol` (home control), `hava_durumu` (weather), `hafizaya_not` (note to memory), `bana_degil` (not meant for me), `oturumu_kapat` (close the session). |
| Launcher | `haaland`, `yazilim/arac/servis.py` | `./haaland demo`, `./haaland baslat|durdur|durum|yeniden|kayit [ev|dinleyici]` (start, stop, status, restart, log). Runs with `yazilim/.venv`; without it, with a `python3` of 3.13 or newer on `PATH`. On Linux with the units installed it hands over to systemd. |
| Install | `kurulum/` (`kurulum` = installation) | `kur.sh` (install), `guncelle.sh` (update), `kaldir.sh` (uninstall), `arac.sh` (run a tool as the service user with the service's `EV_*` settings), `anahtar-gir.sh` (enter an API key), two systemd units, `docker/`. |
| Apps | `ios/` | An iPhone and Mac app. It embeds the panel (`/?gomulu=1`, `gomulu` = embedded), records push-to-talk audio for `POST /konus` (`konus` = talk) and has a native coffee sheet. All logic stays on the server. |

How a spoken sentence is routed in the listener, in order: a music-mode
command; the assistant's own voice or volume command (`ses/ses_komut.py`); a
home command (`POST /komut` on the server); then chat. The first three need
no language model. If the home server is down, the sentence falls through to
chat. With the early attempt on (`SES_ERKEN_DENEME=1`, off by default), a
satellite sentence that goes on past 3 seconds is also transcribed in parts
while it is still being spoken; a part that ends in a pause and that `POST
/komut/dene` says would match ends the turn with that text, which is then
routed like any sentence. A part that does not match is dropped, so an
attempt never sends anything to chat by itself; if the real `POST /komut`
then fails, the matched text falls through to chat.

## One action, from tap to packet

Example: someone drags the brightness slider of a WiZ bulb with the device id
`lambader` to 60 in the panel.

1. **Panel.** `cihazaGonder` in `ev/panel.html` updates the tile
   optimistically and calls `iste` (request), which runs
   `fetch("/eylem/lambader/parlaklik", {method: "POST", body: '{"deger": 60}'})`
   (`eylem` = action, `parlaklik` = brightness, `deger` = value) with a
   20 s timeout.
2. **Gates.** `Istek._isle` in `ev/sunucu.py` runs four checks in a fixed
   order before any route code:
   1. `_ev_kapisi` (home gate): if this machine is certainly not on the home
      network, every client except the machine itself gets 403.
   2. `_kapi` (gate): the `Host` header must be an IP address, a single-label
      name, a `.local` name or the machine's host name; a POST with an
      `Origin` header must match `Host`. Otherwise 403.
   3. `_duzey` (level): the access level is derived from the socket's two
      ends. In lock mode a guest stops here with 403.
   4. `_gorunum` (view): the request gets a view of the registry. For a
      guest or household member, devices marked `"ozel": true` (private) are
      not in it.
3. **Route.** `_post` sends `/eylem/...` to `_eylem`. It looks the id up in
   the view (unknown and private both give the same 404), parses the body,
   refuses actions the driver lists in `YALNIZ_EV_AGINDAN` (only from the
   home network) unless the peer is another device on the home LAN, and
   answers 503 if the device is local and the machine is away from home.
4. **Driver.** `Surucu.eylem("parlaklik", 60)` in `ev/surucu.py` turns the
   name into a method call. `WizSurucu.parlaklik` in `ev/suruculer/wiz.py`
   clamps the value to 10..100 and calls `_ayarla` (set), which calls
   `_gonder` (send).
5. **Packet.** `_gonder` sends one UDP datagram to port 38899 of the address
   in the record: `{"method": "setPilot", "params": {"state": true,
   "dimming": 60}}`, and waits up to 2 s for the bulb's reply.
6. **Answer.** `_eylem` drops the cached state of the device and answers
   `{"tamam": true}` (`tamam` = ok). A driver exception becomes HTTP 502 with
   `{"hata": "..."}` (`hata` = error) after secrets and addresses are removed
   from the text. An action that needs a value and got none is 400.
7. **Refresh.** The panel polls `GET /durum/lambader` (`durum` = state),
   which calls the driver's `durum()` and caches the answer for half the
   poll interval (the panel polls every 8 s by default).

Routines, text commands, the scheduler and the chat tool all end in the same
`Surucu.eylem(ad, deger)` call. Tests replace step 5: they monkeypatch
`_gonder` or point the driver at a fake device module.

## HTTP API

Only `GET` and `POST` exist. Bodies and answers are JSON unless noted. The
table is taken from `Istek._get` and `Istek._post` in `ev/sunucu.py` and
`Kamera._dagit` in `ev/kamera.py`.

"Who" uses the four access levels: `yonetici` (admin: the server machine
itself), `izinli` (allowed), `ev_halki` (household), `misafir` (guest). They
are defined in [security.md](security.md#access-levels). Three rules apply to
every row:

- **All** means every level. In lock mode (`EV_ERISIM_KILIT=1`) a guest gets
  403 on every path.
- A device with `"ozel": true` exists only for admin and allowed. For the
  others every path answers as if the id were unknown.
- A path a caller may not use answers with the same 404 as a path that does
  not exist.

### Pages and static

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/`, `/yeni` | The panel page. `/yeni` (new) is an old address kept for bookmarks. | All |
| GET | `/surum` | `{"panel": "<12 hex>"}`: fingerprint of the page. | All |
| GET | `/manifest.webmanifest`, `/simge/180.png`, `/simge/192.png`, `/simge/512.png` | Home-screen manifest and icons (`simge` = icon). | All |

### Devices

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/cihazlar` | Every device in the caller's view: `ad`, `oda`, `tur`, `surucu`, `takma_adlar`, `simge`, `ozel` (only when true), the action list `eylemler` and drawing hints `panel`. Never addresses, MACs, models or secrets. | All |
| GET | `/odalar` | Rooms: id, name, order, whether a plan exists, device ids. | All |
| GET | `/durum/<kimlik>` | State of one device (`kimlik` = id), from the driver's `durum()`, cached briefly. A TV or Cast device that does not answer gives 200 with `{"acik": false, "ulasiliyor": false}` (`ulasiliyor` = reachable). | All |
| POST | `/eylem/<kimlik>/<ad>` | One action (`ad` = name). Optional body `{"deger": N}`, a string, number or null. The answer carries `"sonuc"` (result) when the action returns a value. | All; actions in the driver's `YALNIZ_EV_AGINDAN` only from another device on the home LAN |
| GET | `/menu/<kimlik>` | The driver's fixed list of choices (coffee drinks, TV apps and inputs). 404 for a device without one. | All |
| POST | `/isaretci/<kimlik>` | TV touchpad (`isaretci` = pointer): `{"o": [...]}`, an ordered batch of moves, clicks, scrolls, keys and text. | All |
| GET | `/logo/<kimlik>/<uygulama>` | A TV app's logo from the server's disk cache (`uygulama` = app). | All |
| POST | `/kapanma/<kimlik>` | `{"dakika": 1-720}` switches the device off after that many minutes (`dakika` = minute); `{"dakika": 0}` cancels. | All |
| GET | `/kroki/<oda>` | Floor plan of a room as JSON. 404 when the room has none. | All |
| GET | `/harita/<kimlik>`, `/harita/<kimlik>/canli` | Robot vacuum map, static part (with ETag) and live part (`canli` = live). | Admin, allowed, household |
| GET | `/harita/<kimlik>/teshis` | Map diagnostics (`teshis` = diagnosis). | Admin |
| GET | `/hava` | Weather sentences for today and tomorrow (`bugun`, `yarin`) and the source credit. 503 when the service cannot be reached. | All |

### Routines and commands

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/rutinler` | Routines in the caller's view, with steps; timed ones carry `zaman` and `sonraki` (next firing, epoch seconds). | All |
| POST | `/rutin/<ad>` | Runs a routine. 200 even when steps fail; the per-step results are in `adimlar` (steps). 404 for an unknown routine. | All |
| POST | `/rutinler` | Creates a routine. Body `baslik` (title), `tetik` (trigger phrases), `adimlar`. 201. | All; steps on private devices only from a view that has them |
| POST | `/rutinler/<ad>` | Replaces a routine. Same body. | Same |
| POST | `/rutinler/<ad>/sil` | Deletes a routine (`sil` = delete). | Same |
| POST | `/komut` | A sentence as plain text. 200 with `{"cevap": "..."}` (`cevap` = answer) when the grammar matches, 404 when it does not. The sentence says what happened: `tamam` (done), `tamam — ama X cevap vermedi` (done, but X did not answer), or only `X cevap vermedi` when no target succeeded. A device that answers but cannot do it (no such action, or its driver refuses it: colour on a white-only bulb) gets `X bunu yapamıyor` (X cannot do this) instead. | All |
| POST | `/komut/dene` | Dry run of `/komut` (`dene` = try) for the listener's early attempt: the same body, gates and view, but nothing runs (no device, routine or weather call). 200 `{"eslesti": true}` when the grammar matches, 404 when it does not; the answer does not say what matched. | All |
| POST | `/soz` | The same job for push-to-talk clients: `{"metin": "..."}` (`metin` = text) or plain text; always 200 with `{"eslesti", "cevap"}` (`eslesti` = matched). | All |
| POST | `/konus` | Push-to-talk audio: a 16 kHz mono 16-bit WAV, 0.1 to 30 s. The server checks it and forwards it to the listener on `127.0.0.1:8759`. Answer: transcript, reply text, reply audio (base64 MP3). | Admin, allowed, household |

### Health and repair

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/saglik` | Per device: `durum` (`tamam` ok, `sallantida` failing, `kopuk` disconnected, `kapali` off or not answering, `yanlis_cihaz` another device at that address, `ag_yok` not polled because the machine is away, `bekliyor` not polled yet), `ulasiliyor` (reachable), last error, last answer time. | All |
| GET | `/onar` | State and last result of the "check and repair now" round, and the home-network state `ev_agi`. | All |
| POST | `/onar` | Starts such a round in the background (`onar` = repair). 202. The body is ignored. | All |

### Access

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/erisim` | The caller's own level; for non-guests also the registered name. | All |
| GET | `/erisim/cihazlar` | The allow list and recent visitors, with MAC and address. | Admin |
| POST | `/erisim/izin` | `{"mac", "ad"}` plus optional `"duzey"` (level): add or rename an entry (`izin` = permission). | Admin |
| POST | `/erisim/kaldir` | `{"mac"}`: remove an entry (`kaldir` = remove). | Admin |

### Camera

Present only when the registry has a device with `"tur": "kamera"`. Requests
that the browser marks as coming from another site (`Sec-Fetch-Site`,
`Referer`) are refused; a plain-HTTP page that sends neither header is not
recognised (see [security.md](security.md#other-gates)).

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/kamera` | Camera summary: whether the gateway is set up, settings, sub-paths. | Admin, allowed |
| GET | `/kamera/kare.jpg` | One frame (`kare` = frame). | Admin, allowed |
| GET | `/kamera/canli.m3u8`, `/kamera/hls/...` | Live HLS playlist and segments. | Admin, allowed |
| POST | `/kamera/eylem/<ad>` | A camera setting (night vision, indicator light, ...). | Admin, allowed |
| POST | `/kamera/anons` | `{"metin": "..."}`: speak a text through the camera's speaker (`anons` = announcement). | Admin, allowed |
| POST | `/kamera/yayin/kapat` | Stop the stream and the gateway (`yayin` = stream, `kapat` = close). | Admin, allowed |

The demo adds one route of its own, `POST /demo`, which switches the fake
house between states. The real server does not have it.

Answers and errors: success is `{"tamam": true, ...}`; an error is
`{"hata": "<Turkish sentence>"}` with 400 (bad body, or an action that needs
a value was called without one), 403 (a gate), 404 (unknown path, device or
action), 413 (body over 16 KiB), 415 (wrong content type), 502 (the driver
failed, including a bug inside the driver), 503 (away from home, or the TV
is off).

`POST /rutin/<ad>`, `POST /komut` and `POST /soz` answer 200 whenever the
request matched, even if no device answered; what happened is in the body.
This is deliberate: the listener, the app and the panel treat every other
status as "the request was not handled".

## Driver contract

A driver is a class in `ev/suruculer/` that subclasses `Surucu` and registers
itself with `@kaydet("name")` (`kaydet` = register). The name is the `surucu`
value in the device record. Every module in the package is imported at
start-up, so there is no other registration step.

| Member | Contract |
|---|---|
| `__init__(self, cihaz, gizli)` | `cihaz` is the device's record, `gizli` the whole secrets file. No network here. Raise `ValueError` with a one-line instruction when the record or a secret is unusable: the server prints it and exits with code 2. |
| `ac()`, `kapat()` | Switch on, switch off. A device without power control sets both to `None` in the class body. |
| `durum()` | Read the device and return a dict with at least `{"acik": bool}` (`acik` = on). |
| `saglik()` | Really contact the device. Return nothing when it answers, raise when it does not. Must not change its state. A driver for a device that is normally unreachable when switched off (`webos`, `cast`) returns `surucu.KAPALI` instead of raising: the device then shows as `kapali`, counts no failure and sends no alert, and its `durum()` returns `{"acik": false, "ulasiliyor": false}`. A device that is off and a wrong address look the same there. |
| any other public method | An action. `eylem(ad, deger)` dispatches to every callable attribute that does not start with `_`, so helpers must start with `_`. The first docstring line is what the chat assistant reads. A `KeyError` that escapes an action is reported as a driver bug (502), not as an unknown action. |
| `menu()`, `isaretci(liste)`, `logo(uygulama)` | Optional, not actions: served by `GET /menu`, `POST /isaretci`, `GET /logo`. |
| `EYLEM_BILGI`, `YALNIZ_EV_AGINDAN`, `DURUM_ONBELLEK_SN` | Optional class attributes: how the panel draws each action; actions accepted only from the home LAN; a shorter state cache. |

A driver reads `self.cihaz["adres"]` (`adres` = address) on every request and
never copies it, because address repair rewrites it in place while the server
runs. Lights follow the shared light contract in `ev/isik.py` (`isik` =
light). Every socket has a timeout: the health loop is a single thread.

The full contract, with value rules, error mapping and a worked example, is
in the skill reference
[contract.md](../skills/writing-device-drivers/references/contract.md).

## User data files

All four live in `ev/` next to the code (on a Linux service install:
`/opt/haaland/app/ev/`). All are git-ignored; the tracked `*.ornek.json`
(`ornek` = example) files show the shape. The server has no setting for
another data directory.

### `ev/cihazlar.json` (devices)

One object: device id to record. The id is lower-case ASCII letters, digits
and underscores; it appears in URLs, routines and secret names. Read once at
start. If the file is missing the server starts with an empty home; a broken
file stops it with exit code 2.

Keys every record may carry:

| Key | Required | Meaning |
|---|---|---|
| `ad` | yes | Display name. Also matched in spoken commands. |
| `oda` | yes | Room id, one lower-case word. Devices with the same value form a room. |
| `tur` | yes | Type: `isik` (light), `klima` (air conditioner), `tv`, `soundbar`, `supurge` (robot vacuum), `temizleyici` (air purifier), `kahve` (coffee machine), `kamera` (camera). Decides the panel card and which spoken sentences reach the device. Any other value, such as `diger` (other) or `priz` (plug), gets the generic card; `priz` has its own icon. |
| `surucu` | yes | Driver name. An unknown name stops the server. |
| `takma_adlar` | no | Aliases: other names people say. Default `[]`. |
| `adres` | local drivers | IPv4 address of the device (for `hue`: of the bridge). A record with `adres` counts as a local device; a cloud record has none. |
| `mac` | advised | MAC address; for `webos` a list. Used to find the device after an address change, and for Wake-on-LAN. |
| `model` | some drivers | Vendor model string. |
| `port` | no | Port override (`cast`, `samsung_klima`, `homeconnect_yerel`). |
| `ozel` | no | `true` hides the device from guests and household members. Only missing, `null` or `false` mean "not private"; any other value hides it. |
| `kroki` | no | Id of this device's marker on the room's floor plan. |
| `simge` | no | Icon name from `SIMGELER` in `ev/panel_bilgi.py`, overriding the default for the type. |
| `muzik` | no | `false` keeps a light out of music mode. |

Driver-specific keys:

| Key | Driver | Meaning |
|---|---|---|
| `hue_id`, `hue_tur` | `hue` | Resource id on the bridge; `light` (default) or `grouped_light`. |
| `kopru_kimligi` | `hue` | Bridge id, compared with the bridge's certificate. The pairing tool prints it; if the record lacks it, the server learns it. |
| `anahtar_adi` | `hue` | Name of the secret to use instead of `hue_anahtar` (second bridge). |
| `tls_dogrulama` | `hue` | `false` switches certificate verification off. |
| `ses_tavani` | `cast` | Volume ceiling, 1-100. |
| `acilis_uygulamasi`, `acilis_ses_cikisi` | `webos` | App to open and sound output to select after power-on. |
| `sabit_uygulamalar` | `webos` | App names pinned first in the panel. |
| `token_adi` | `miio`, local `dreame`, `samsung_klima` | Name of the device's token in `gizli.json`. |
| `parmak_izi` | `samsung_klima` | SHA-256 of the unit's certificate; the token is sent only to a unit that presents it. The pairing tool prints it; if the record lacks it, the server learns it. |
| `sertifika` | `samsung_klima` | Path of the client certificate file. |
| `cihaz_no` | `samsung_klima` | Indoor unit number, default `"0"`. |
| `acilis_modu` | `samsung_klima` | Mode applied when switched on. |
| `baglanti` | `dreame` | `"dreamehome"` selects the cloud path; absent means local. |
| `cihaz_adi`, `oturum_adi` | cloud `dreame` | Which device of the account; name of the session secret. |
| `odalar` | `dreame` | Room name to map room number, for room cleaning. |
| `sarf_esigi` | `dreame` | Percent below which a consumable is reported, default 20. |
| `did`, `bolge` | `xiaomi_kamera` | Xiaomi device number and server region. |
| `profil` | `homeconnect_yerel` | Path of the profile zip, relative to `ev/`; default `kahve_profil.zip`. |
| `baslatma` | `homeconnect_yerel` | How a drink is started: `birlikte` (default) or `once_yaz`. |
| `st_id` | `smartthings` | Device id in SmartThings. |

Never written by hand: `yeelight_id`, `cast_kimligi`, `miio_kimligi`,
`ag_mac`. The server learns these identities while a device is healthy and
keeps them in `ev/ogrenilen.json`, where they survive a restart. It learns
`mac`, `kopru_kimligi` and `parmak_izi` the same way when the record does
not have them. A learned value never replaces one written in the record,
with one exception: the placeholder `DOLDUR` ("fill in") from the example
file counts as missing in these identity fields. Unknown keys are ignored.

### `ev/odalar.json` (rooms)

Optional. One object: room id to entry. It names and orders rooms; it does
not create them. Read on every request.

| Key | Meaning |
|---|---|
| (the object key) | Room id: lower-case `a-z`, `0-9`, `_`, at most 30 characters. Must equal the folded `oda` value of the devices. |
| `ad` | Name shown, cut at 40 characters. |
| `sira` | Order, an integer 0-999, smallest first. Rooms without it come last. |
| `simge` | Icon name from the panel's icon table, at most 16 characters. |

### `ev/rutinler.json` (routines)

Optional. One object: routine id to routine. The panel writes it through
`POST /rutinler`; the previous version stays in `rutinler.json.yedek`
(`yedek` = backup). The request body uses the same keys except that the step
list is called `adimlar`, not `eylemler`. Limits for routines written through
the API: 30 routines, 20 steps, 8 trigger phrases.

| Key | Meaning |
|---|---|
| `baslik` | Title, at most 40 characters. |
| `tetik` | List of spoken phrases that start it. |
| `eylemler` | Steps, run in order: `{"cihaz": id, "eylem": action, "deger": value}`; `deger` only for actions that take one. One failing step does not stop the others. |
| `zaman` | Makes it a timed routine: `{"tur", "kayma_dk", "saat", "gunler", "gec_kalma_dk"}`. `tur` is `gun_batimi` (sunset), `gun_dogumu` (sunrise) or `saat` (clock). `kayma_dk` is an offset of -180..180 minutes for sun events. `saat` is `"HH:MM"`. `gunler` (days) is a list of `pzt sal car per cum cmt paz` (Monday to Sunday), default every day. `gec_kalma_dk` is how late a missed moment may still fire, 0..720 minutes, default 240. |
| `kosul` | Condition: `{device id: "aciksa" | "kapaliysa"}` (if on, if off). The device's steps run only if it is in that state when the routine starts. |
| `mod_baslat` | Name of the mode this routine starts (`[a-z0-9_]`). |
| `mod_en_cok_saat` | Longest life of the mode in hours, up to 48, default 6. |
| `mod_bitis` | `{"eylemler": [...], "kosul": {...}}`: steps that run when the mode ends, however it ends. |
| `surekli` | Rules that run while the mode is active: `[{"cihaz", "tur": "sinirli_otomatik", "ust_kademe", "kirli", "temiz"}]` (an air purifier is moved between sleep mode and a capped fan step by its PM2.5 reading: at or above `kirli`, dirty, fan step `ust_kademe`; at or below `temiz`, clean, sleep mode). |
| `mod_bitir` | `true`: running this routine ends the active mode. |
| `modda_da_kos` | `true`: a timed routine fires even while a mode is active. |

### `ev/gizli.json` (secrets)

One flat object, mode 600. Read once at start. Pairing tools write most of
it. Never copy `ev/gizli.ornek.json` unchanged: its values are explanatory
sentences. A key that starts with `_` is read by nothing.

| Key | Written by | Used by |
|---|---|---|
| `hue_anahtar` | `ev.arac.hue_esle` | `hue` |
| `webos_anahtar` | `ev.arac.webos_esle` | `webos` |
| `samsung_klima_token_<address>` | `ev.arac.klima_esle` | `samsung_klima`; the dots of the address become underscores |
| `miio_token_<id>` | `ev.arac.xiaomi_token` | `miio`, local `dreame`; the record's `token_adi` names the key |
| `xiaomi_oturum` | `ev.arac.xiaomi_token` | `xiaomi_kamera` (`oturum` = session) |
| `dreame_oturum` | `ev.arac.dreame_giris`; the driver refreshes it | cloud `dreame` |
| `smartthings_token` | by hand | `smartthings`; a value that contains a space (the example file's sentence) is refused before any request |
| `ntfy_konu` | by hand | Health notifications: an ntfy.sh topic name (`konu` = topic). Empty or missing: no notifications. |

### Other files the server keeps in `ev/`

| File | Holds | Written by |
|---|---|---|
| `ev/ogrenilen.json` | Addresses found by repair, learned identities, the recognised home gateways (`_ev_agi`). Deleting it is harmless. | the server |
| `ev/erisim.json` | The allow list: MAC or Tailscale address to name and level. | admin requests, `ev.arac.erisim` |
| `ev/erisim-gorulen.json` | Devices that recently opened the panel (`gorulen` = seen). | the server, at most once a minute |
| `ev/kahve_profil.zip`, `ev/*.pem` | Coffee machine profile (contains its key), certificates. | you |
| `ev/<room>/<room>-cihazlar.json`, `ev/<room>/<room>-plan.svg` | Floor plan of a room. | `python -m ev.arac.kroki_ciz` |

The voice add-on keeps its own: `yazilim/ses-dugumu/cihaz.json` (the
satellite's `adres`, `port` and `anahtar`, the API key), the memory
`yazilim/sohbet/hafiza.md` and the transcripts `yazilim/sohbet/arsiv/`.

Field-by-field guidance for people filling these in is in the skill
reference
[registry-fields.md](../skills/adding-devices/references/registry-fields.md).

## Configuration

All configuration is environment variables. Where to put them depends on how
the server runs: `/etc/haaland/ortam` (`ortam` = environment) for the Linux
service, `compose.override.yaml` for Docker, the command line otherwise. See
[settings.md](../skills/setting-up-haaland/references/settings.md).

### Home server (`python -m ev.sunucu`)

The server takes no command-line options. `python -m ev.sunucu --help`
prints the main variables and exits 0 before any file, device or port is
touched; any other argument exits 2.

| Name | Default | Meaning |
|---|---|---|
| `EV_HOST` | `127.0.0.1` | Bind address. The systemd unit, `compose.yaml` and `./haaland baslat` set `0.0.0.0`. |
| `EV_PORT` | `8757` | Port. |
| `EV_ERISIM_KILIT` | off | `1`, `evet`, `acik`, `true` or `on`: lock mode, guests get 403 everywhere. |
| `EV_LANI` | unset | Networks that count as home for home-only actions: comma-separated private IPv4 CIDRs. Unset: the /24 of this machine's main interface, derived on every request. An invalid value stops the server with exit code 2. |
| `EV_ONARIM` | on | `0`, `hayir`, `kapali`, `false` or `off`: no address repair; health polling only. |
| `EV_ZAMANLAYICI` | on | Same off values: timed routines never fire on their own. |
| `EV_KONUM` | `41.01,28.98` | `latitude,longitude` for sunrise, sunset and weather. A bad value gives a warning and the default. |
| `EV_SAAT_DILIMI` | `Europe/Istanbul` | IANA time zone of the scheduler. A bad value gives a warning and the default. |
| `SES_KONUS_PORT` | `8759` | Loopback port of the listener that `POST /konus` forwards to. `0` or `kapali`: voice chat off. |
| `HAALAND_DURUM_DIZINI` | `$XDG_STATE_HOME/haaland`, else `~/.local/state/haaland` | State directory. |
| `EV_KLIMA_SERTIFIKA` | `~/.config/ev/ac14k_m.pem` | Samsung air conditioner client certificate. The record's `sertifika` key wins. |
| `EV_GO2RTC` | `~/.local/opt/go2rtc/go2rtc_<os>_<arch>` | `go2rtc` binary for camera video. |
| `EV_FFMPEG` | found on `PATH`, then usual locations | `ffmpeg` binary for camera audio. |
| `EV_KAMERA_DIZIN` | `$XDG_CONFIG_HOME/ev-kamera`, else `~/.config/ev-kamera` | Camera gateway's config directory and socket. |
| `EV_KAMERA_TTS` | macOS `say`, else `espeak-ng -v tr` | Command that turns announcement text (on stdin) into an audio file (`{cikti}`). |
| `EV_KAMERA_TTS_SES` | `Yelda` | Voice for macOS `say`. |

### Demo (`python -m ev.panel_demo`)

| Name | Default | Meaning |
|---|---|---|
| `EV_DEMO_PORT` | `8780` | Port. The demo always binds 127.0.0.1. |
| `EV_DEMO_DUZEY` | `yonetici` | Level the visitor is treated as: `yonetici`, `izinli` or `misafir`. |
| `EV_DEMO_KILIT` | off | `1`: lock mode. |
| `EV_DEMO_ONAR` | `sahte` | `sahte` (fake repair) or `yok` (as a server without `/onar`). |
| `EV_DEMO_EV_AGI` | `evde` | Home-network state shown: `evde`, `baska_ag`, `ag_yok`, `okunamadi`, `ogrenilmedi` or `yok`. |
| `EV_DEMO_KAHVE` | `uyku` | Coffee machine state at start. |

### Tools, launcher, Docker

| Name | Default | Meaning |
|---|---|---|
| `KROKI_TARAYICI` | Chrome or Chromium found on the machine | Browser binary used by `ev.arac.kroki_ciz` to render a PNG preview. |
| `HAALAND_SYSTEMD` | automatic | `1` or `0`: force or forbid the systemd route of `./haaland`. |
| `HAALAND_UID`, `HAALAND_GID` | `1000` | Docker only (`.env`): user the container runs as. |
| `HAALAND_SAAT_DILIMI` | `Europe/Istanbul` | Docker only: sets `TZ` and `EV_SAAT_DILIMI` in the container. |
| `COMPOSE_PROJECT_NAME` | the directory's name | Docker only (`.env`), read by Compose itself: the prefix of the container and volume names. |

### Voice listener (`python -m ses.dinleyici`)

Keys and chat:

| Name | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` | none | Claude login for chat. |
| `ELEVENLABS_API_KEY` | none | Cloud speech-to-text and text-to-speech. |
| `SOHBET_MODEL` | `claude-haiku-5-5` | Chat model id. |
| `SOHBET_GUNLUK_SINIR` | `300` | Daily limit of speech-to-text plus chat calls. Resets at restart. |
| `SOHBET_ZAMANASIMI_SN` | `10` | Seconds after which an idle chat session closes. The launcher and the unit set 90. |

Engines and listening:

| Name | Default | Meaning |
|---|---|---|
| `SES_STT` | `yerel` | Speech-to-text: `yerel` (local, faster-whisper) or `bulut` (cloud, ElevenLabs). The launcher and the unit set `bulut`. |
| `SES_STT_MODEL` | `small` | faster-whisper model. |
| `SES_STT_BULUT_MODEL` | `scribe_v3` | Cloud speech-to-text model. |
| `SES_STT_KONUSMACI` | off | `1`: keep only the loudest speaker of a transcript. The unit sets `1`. |
| `SES_TTS` | `yerel` | Text-to-speech: `yerel` (`say` or `espeak-ng`) or `bulut` (cloud, ElevenLabs). The launcher and the unit set `bulut`. |
| `SES_TTS_SES` | the default of `ses/sesler.json` | ElevenLabs voice id. |
| `SES_TTS_MODEL`, `SES_TTS_SOHBET_MODEL` | `eleven_v4_turbo` | Text-to-speech model for confirmations and for chat replies. |
| `SES_UYANDIRMA` | `cihaz` | Wake: `cihaz` (the satellite's own wake word) or `metin` (stream always, look for "Haaland" in the text). |
| `SES_SOZ_KESME` | off | `1`: barge-in. |
| `SES_MIKROFON_YEDEGI` | on | `0`: never switch to this machine's microphone. When on, the listener switches only after a satellite it reached in this run drops; a satellite it never reached does not open the microphone. |
| `SES_EFENDIM` | on | `0`: stay silent when it woke and heard nothing meant for it. The unit sets `0`. |
| `SES_ERKEN_DENEME` | off | `1`: early attempt. In a satellite turn, the speech so far is transcribed at 3, 4.5 and 6 seconds; a home command found in a part that ends in a pause runs without waiting for the end of the sentence. Needs the satellite's own wake word, cloud speech-to-text and `--ev`; each attempt is one more speech-to-text request and counts toward the daily limit. The unit leaves it off. |
| `SES_UYARLAMALI_ESIK` | off | `1`: raise the speech threshold with the room's background level. The unit sets `1`. |
| `SES_DOKUM_SUZGECI` | on | `0`: do not drop non-speech transcripts. |
| `SES_UYANINCA_KIS` | off | `1`: on wake, turn the TV and soundbar down, then back. |
| `SES_KISMA_ORANI`, `SES_KISMA_BEKLEME_SN` | `0.35`, `6` | How far down, and seconds before turning back up. |
| `SES_TV_SUSTUR` | off | `1`: on wake, mute the TV until the session closes. |
| `SES_KONUS_PORT` | `8759` | Loopback port for push-to-talk. `0`: off. |
| `EV_PORT` | `8757` | Port of the home server on 127.0.0.1. |

Recording and diagnostics (all off by default; they store what was said):

| Name | Meaning |
|---|---|
| `SES_AYIKLA` | `1`: verbose trace in the log. |
| `SES_AYIKLA_KAYIT` | A folder: every utterance is saved as a WAV file. The launcher and the units never pass it on. |
| `SES_TUR_KAYIT`, `SES_TUR_KAYIT_BITIS` | `1` plus an ISO end time: record each turn until then. |
| `SES_TUR_KAYIT_EN_COK`, `SES_TUR_KAYIT_EN_COK_MB`, `SES_TUR_KAYIT_KLASOR` | Limits (200 turns, 300 MB) and folder of those recordings. |

Music mode (lights follow music; read by the listener):

| Name | Default | Meaning |
|---|---|---|
| `MUZIK_MODU` | on | `0`: do not set music mode up. |
| `MUZIK_PORT` | `8758` | Loopback remote control port. `0`: none. |
| `MUZIK_LAMBALAR` | every eligible light | Comma-separated device ids to use. |
| `MUZIK_TABAN`, `MUZIK_TAVAN` | `15`, `100` | Brightness floor and ceiling. |
| `MUZIK_KANAL` | `0` | Which microphone channel of the satellite, 0 or 1. |
| `MUZIK_SESSIZ_ESIK` | `0.0012` | RMS below which the room counts as silent. |
| `MUZIK_KAYIT` | none | A folder: the analysed raw audio is saved there. |
| `MUZIK_YEELIGHT_KOMUT` | `cf` | `ayri`: send colour and brightness to Yeelight as two commands. |
| `MUZIK_YEELIGHT_MUZIK` | on | `0`: do not open Yeelight's music-mode connection. |

## State and logs

| What | Linux service | Docker | Foreground or `./haaland baslat` |
|---|---|---|---|
| Code that runs | `/opt/haaland/app` | the image | the checkout |
| User data and secrets | `/opt/haaland/app/ev/` | `./ev/` of the checkout, bind-mounted | `ev/` of the checkout |
| Settings and API keys | `/etc/haaland/ortam`, root, mode 600 | `.env`, `compose.override.yaml` | the shell environment |
| State directory | `/var/lib/haaland/.local/state/haaland` | the volume `haaland-durum` (`haaland_haaland-durum` when `COMPOSE_PROJECT_NAME=haaland`) | `~/.local/state/haaland` |
| Logs | the journal: `journalctl -u haaland-ev`, `-u haaland-dinleyici` | `docker compose logs ev` | the terminal; `ev.log` and `dinleyici.log` in the state directory with `./haaland baslat` |
| Automatic backups | `/var/lib/haaland/yedek/`, last five | none | none |

The state directory holds what must survive a restart but is not
configuration: `zamanlayici.json` (which timed routines fired on which day),
`mod.json` (the active mode), `kapanma.json` (pending sleep timers),
`tv-simge/` (TV app logos), the vacuum map cache, `ses_secimi.json` (the
voice chosen by speech), and the dumps the read-only tools write. The dump
and login tools use `$XDG_STATE_HOME/haaland` and ignore
`HAALAND_DURUM_DIZINI`.

The server does not log requests. Its log has the start-up lines, scheduler
lines that start with `zamanlayici:`, repair lines that start with `onarim:`
and tracebacks of unexpected errors. Device health is not logged; read it
from `GET /saglik`. The listener's log contains transcripts (`duydum: ...`,
"I heard").
