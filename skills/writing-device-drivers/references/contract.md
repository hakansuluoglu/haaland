# The driver contract

Source of truth: `ev/surucu.py` (contract and dispatch), `ev/isik.py` (lights),
`ev/sunucu.py` (how the HTTP layer calls a driver), `ev/saglik.py` (health
polling). This file states what those modules do today. When it disagrees
with the code, the code wins.

## Contents

- [Shape of a driver](#shape-of-a-driver)
- [Transports and the network seam](#transports-and-the-network-seam)
- [Constructor](#constructor)
- [Required methods](#required-methods)
- [Actions and dispatch](#actions-and-dispatch)
- [Values](#values)
- [Standard action names](#standard-action-names)
- [The light contract](#the-light-contract)
- [State fields](#state-fields)
- [Errors](#errors)
- [Time, threads and polling](#time-threads-and-polling)
- [Secrets](#secrets)
- [Optional hooks](#optional-hooks)

## Shape of a driver

The smallest complete driver, for a plug with an HTTP JSON API:

```python
"""Acme plug: local HTTP JSON API on port 80. (The fact sheet goes here.)"""
import json
import urllib.request

from ev.surucu import Surucu, kaydet

ZAMANASIMI_SN = 3.0                    # timeout, seconds


@kaydet("acme_priz")                   # "surucu": "acme_priz" in the registry
class AcmePrizSurucu(Surucu):
    def __init__(self, cihaz, gizli):  # record, all secrets; no network here
        super().__init__(cihaz, gizli)
        if not cihaz.get("adres"):
            raise ValueError("acme_priz kaydinda adres yok")

    def _istek(self, yol, govde=None):     # the seam: tests replace this
        veri = None if govde is None else json.dumps(govde).encode("utf-8")
        istek = urllib.request.Request(
            "http://%s:%d%s" % (self.cihaz["adres"],
                                int(self.cihaz.get("port", 80)), yol),
            data=veri, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=ZAMANASIMI_SN) as yanit:
            return json.loads(yanit.read().decode("utf-8"))

    def ac(self):
        self._istek("/relay", {"on": True})

    def kapat(self):
        self._istek("/relay", {"on": False})

    def durum(self):                   # -> dict with at least {"acik": bool}
        return {"acik": self._istek("/status").get("relay") is True}

    def saglik(self):                  # raises when the plug does not answer
        self.durum()
```

- The file lives in `ev/suruculer/`. Every module in that package is imported
  at start-up (`surucu._suruculer_yukle`), so `@kaydet` runs without any
  other registration step.
- One driver object is built per registry record. Two plugs of the same brand
  are two objects of the same class with different `self.cihaz`.
- Complete templates with tests: `assets/ornek_priz.py` (HTTP plug) and
  `assets/ornek_ampul.py` (UDP light) in this skill. The smallest real
  driver: `ev/suruculer/wiz.py`.

## Transports and the network seam

Every driver has one seam: a single method (or one module-level function)
that performs one exchange with the device and returns the decoded answer.
Tests replace the seam; everything above it runs for real. The seam's
signature follows the transport, so the tests of an HTTP driver do not fit
a UDP one. Start from the nearest model:

| The device speaks | Model | Seam | A test replaces |
|---|---|---|---|
| HTTP, JSON | `assets/ornek_priz.py` (template) | `_istek(yontem, yol, govde)` | the method; one test runs it with `urllib.request.urlopen` replaced |
| UDP, one datagram each way | `assets/ornek_ampul.py` (template), `ev/suruculer/wiz.py` | `_gonder(mesaj)` | the method; one test runs it with a fake socket class |
| UDP with encryption | `ev/suruculer/miio.py` | `udp_alisveris(adres, paket, zamanasimi)`, a module function | the function |
| TCP, line by line | `ev/suruculer/yeelight.py` | `_gonder(metot, params)`, one connection per call | the method |
| HTTPS with a pinned certificate | `ev/suruculer/hue.py`, `ev/suruculer/samsung_klima.py` | a module function that makes the request (hue) or opens the connection (`_baglan`) | the function |
| A session that stays open (websocket, TLS stream) | `ev/suruculer/webos.py`, `ev/suruculer/cast.py` (`akis_ac`), `ev/suruculer/kahve_yerel.py` | what opens the stream | that; these are the hardest drivers in the tree |
| A vendor cloud over HTTPS | `ev/suruculer/smartthings.py` | `_http(yontem, yol, govde)` | the method |

UDP specifics, as the template shows them:

- `socket.socket(AF_INET, SOCK_DGRAM)`, `settimeout`, then `connect` to the
  device's address and port, `send`, `recv`, and `close` in a `finally`.
  `connect` on a UDP socket sends nothing; it makes the socket take answers
  from that address only.
- A device that is unplugged never answers. The call ends with
  `TimeoutError` after the timeout, which the server reports as HTTP 502
  and the health view as a fault. A fake on `127.0.0.1` that was stopped
  gives `Connection refused` at once instead.
- One datagram per action. To set a value and switch on, put both into one
  message when the protocol allows it.

## Constructor

`__init__(self, cihaz, gizli)`; call `super().__init__(cihaz, gizli)` first.

| Argument | What it is |
|---|---|
| `cihaz` | The device's record from `ev/cihazlar.json`, as a dict. The same dict object the server holds. Required keys: `ad`, `oda`, `tur`, `surucu`. Everything else is driver-specific (`adres`, `port`, `model`, `token_adi`, ...). |
| `gizli` | The whole content of `ev/gizli.json` as a dict, shared by all drivers. |

Rules:

- No network in the constructor. The server builds every driver at start-up;
  a switched-off device must not stop the server.
- Validate what is on disk. Raise `ValueError` with a one-line message that
  says what the human must do. The server then prints
  `Ev servisi acilamadi — ev/cihazlar.json ya da ev/gizli.json: <message>`
  and exits with code 2. Any other exception type gives a traceback instead.
- Do not copy `cihaz["adres"]` into an attribute. Address repair rewrites
  `self.cihaz["adres"]` in place while the server runs; read it on every
  request.

## Required methods

| Method | Contract |
|---|---|
| `ac()` | Switch on. No value. |
| `kapat()` | Switch off. No value. |
| `durum()` | Read the device now and return a JSON-serialisable dict. `acik` must be a real `bool`. |
| `saglik()` | Really contact the device. Return nothing when it answers; raise when it does not. Must not change device state. One exception, below. |

A quiet driver: for a device that is unreachable whenever it is switched
off (a TV, a soundbar in deep standby), "no answer" is not a fault. Its
`saglik()` returns `surucu.KAPALI` instead of raising, and its `durum()`
returns `{"acik": False, "ulasiliyor": False}` then. The health view shows
such a device as `kapali` (off), counts no failure and sends no alert. Only
`webos` and `cast` do this, a pinned test lists them
(`test_sessiz_olanlar_yalniz_tv_ve_soundbar`), and the strategy for address
repair must say `SESSIZ = True`. A lamp or a plug is not quiet: when it
does not answer, something is wrong.

A device with no power control (a volume-only speaker, a robot vacuum) writes
`ac = None` and `kapat = None` in the class body. The inherited methods would
otherwise be listed as actions, the panel would draw an on/off button, and
pressing it would return `bu cihaz bunu desteklemiyor` (this device does not
support that). `ev/suruculer/cast.py` does this.

## Actions and dispatch

Every layer above the driver (HTTP, routines, voice, timers) calls
`driver.eylem(ad, deger=None)`:

```python
metot(deger) if deger is not None else metot()
```

- **Every public method is an action.** `eylem()` dispatches to any attribute
  that is callable and does not start with an underscore. On a server opened
  to the home network, any device on that network can call it with
  `POST /eylem/<id>/<name>`. Helpers must start with `_`.
- Refused names: anything starting with `_`, and `eylem`, `cihaz`, `gizli`,
  `menu`, `isaretci`, `logo`.
- `surucu.eylem_listesi(driver)` builds the public list from the object:
  bound methods without a leading underscore, except `eylem`, `saglik`,
  `menu`, `isaretci`, `logo`. Each entry is
  `{"ad": name, "deger": takes a value, "not": first docstring line}`.
  `deger` is true when the method has any parameter, also an optional one.
- The first docstring line (`not`) is what the voice chat assistant reads to
  learn what an action does and which value it takes. Write it for every
  action that takes a value.
- An action that needs a value but is called without one is refused before
  the method runs: `surucu.DegerGerekli`, HTTP 400 `'<name>' bir değer ister`
  (wants a value). A value sent to a method without a parameter raises
  Python's `TypeError`, which the client sees as HTTP 502.
- A `KeyError` that escapes from inside an action is turned into a
  `RuntimeError` (`<name>: sürücü iç hatası (anahtar ...)`, internal driver
  error), HTTP 502.
- A return value other than `None` is sent back as `"sonuc"` in the HTTP
  answer. It must be JSON-serialisable.

## Values

- Over HTTP a value is a JSON string, number or `null`. Lists and objects are
  rejected with 400 before the driver is called. Encode a composite value as
  a string (a colour is `"#rrggbb"`) or split it into several actions.
- The same action gets `40`, `40.0` or `"40"` depending on the caller (panel,
  routine file, voice). Convert and clamp in the driver:
  `isik.sinirla(deger, en_az, en_cok, "name")` returns a clamped `int` and
  raises a `ValueError` with a Turkish message for a non-number.
- Reject a bad value before anything is sent to the device.

## Standard action names

Use these names when the device can do the same thing. The panel, the Turkish
voice grammar and existing routines already know them
(`ev/panel_bilgi.py` `_TABLO`).

| Action | Value | Meaning |
|---|---|---|
| `ac`, `kapat` | none | power |
| `parlaklik` | 1..100 | brightness (lights) |
| `renk` | `"#rrggbb"` | colour, hue only (lights) |
| `renk_sicakligi` | Kelvin | white tone (lights) |
| `parlaklik_kis`, `parlaklik_yukselt` | none | one brightness step down / up |
| `ses` | 0..100 | volume |
| `ses_kis`, `ses_yukselt` | none | one volume step down / up |
| `sessiz`, `sesi_ac` | none | mute / unmute |
| `sicaklik_ayarla` | °C, default range 16..30 | target temperature |
| `mod` | text | operating mode; give the choices in `EYLEM_BILGI` `oneriler` |
| `uygulama` | text | open an app (TV) |
| `kaynak` | text, e.g. `"HDMI 1"` | input source |
| `tus` | `yukari`, `asagi`, `sol`, `sag`, `tamam`, `geri`, `anaekran` | remote key |
| `bildirim` | text | show a message on the device's screen |
| `oynat`, `duraklat`, `durdur` | none | play / pause / stop. On a `tv` device the voice grammar sends `duraklat` for "televizyonu durdur" / "Pause TV" and `oynat` for "devam ettir" / "Play TV", never `durdur` |
| `supur`, `sarja_gonder` | none | start cleaning / return to dock (vacuum) |
| `kahve_yap` | none | prepare the coffee machine |

Any other name works. It is drawn as a generic button or text box until the
driver describes it in `EYLEM_BILGI` (see [panel-and-api.md](panel-and-api.md)).
Names are part of the interface: routines store them and users say them, so
do not rename an action after release.

## The light contract

A driver for a light (`"tur": "isik"`) follows `ev/isik.py`. The panel's
light view, music mode and the voice grammar rely on it.

| Action | Rule |
|---|---|
| `parlaklik(deger)` | 1..100. If the device's floor is higher, clamp to it and report it in `EYLEM_BILGI`. Switches a light that is off on. |
| `renk(deger)` | `"#rrggbb"`, hue and saturation only: `"#400000"` equals `"#ff0000"`. Brightness stays with `parlaklik`. Black is an error. Parse with `isik.renk_coz(deger)`. Switches the light on. |
| `renk_sicakligi(deger)` | Kelvin, clamped to the device's range. Switches the light on. |
| `parlaklik_kis()` | One step (`isik.PARLAKLIK_ADIMI`, 20 points) down. Does nothing to a light that is off. Body: `isik.adim_at(self, -1, floor)`. |
| `parlaklik_yukselt()` | One step up. A light that is off is only switched on. Body: `isik.adim_at(self, +1, floor)`. |
| `durum()` | `{"acik", "parlaklik", "renk", "renk_sicakligi"}`. Of `renk` and `renk_sicakligi`, the one not in effect is `None`. |

A light that cannot do everything:

| Case | Do | Result |
|---|---|---|
| No device of this driver has colour (or white tone) | Do not define `renk` (or `renk_sicakligi`) at all. | The panel draws no control for it. `POST /eylem/<id>/renk` answers 404. A spoken colour command is answered "`<name>` bunu yapamıyor" (cannot do that). |
| It depends on the model, or is only known by asking the device | Define the method and raise `isik.DesteklenmiyorHatasi("...")` for a device that cannot (`ev/suruculer/wiz.py`). | The panel still draws the control; using it shows the message (HTTP 502). By voice the answer is "`<name>` bunu yapamıyor", as in the row above. |

Both rows were run against a fake bulb. A method that always raises is the
wrong choice: it offers a control that can never work.

Report the real ranges:

```python
EYLEM_BILGI = {
    "parlaklik": {"en_az": 10},
    "renk_sicakligi": {"en_az": 2200, "en_cok": 6500},
}
```

Complete examples: `assets/ornek_ampul.py` (template, UDP),
`ev/suruculer/wiz.py` (UDP) and `ev/suruculer/yeelight.py` (TCP, two
commands on one connection). `isik.adim_at(self, yon, floor)` reads
`durum()`, and calls `self.ac()` or `self.parlaklik(new)`; it needs nothing
else from the driver.

## State fields

`durum()` returns a flat dict. Fields the panel understands:

| Field | Type | Used for |
|---|---|---|
| `acik` | bool | tile on/off state, power button |
| `parlaklik`, `renk`, `renk_sicakligi` | number, `"#rrggbb"`, Kelvin | light controls |
| `ses`, `sessiz` | number, bool | volume controls |
| `uygulama` | text | subtitle "what is playing" while on |
| `mod` | text | subtitle; label taken from the `mod` action's `oneriler` |
| `sicaklik`, `nem`, `filtre_omru` | number | rows labelled Sıcaklık (°), Nem (%), Filtre (%) |
| `guc_w` or `watts` | number | row labelled Güç, rounded, with W; also the tile's second line while the device is on |
| `ulasiliyor` | bool | never shown; set to `False` by a quiet driver |
| `hava_kalitesi` | number (PM2.5) | air-quality block and tile text |
| `model` | text | never shown |

Any other field whose value is a number, string or bool is printed as a row.
The label is the key with underscores turned into spaces and the first letter
capitalised (`su_seviyesi` becomes "Su seviyesi"); a bool prints as Açık /
Kapalı. `None`,
lists and dicts are skipped. A field named like an action (or like that
action's `durum_alani`) is shown by that action's control and not repeated.
Leave out a field the model does not have; do not invent a value.

## Errors

| The driver raises | HTTP client sees |
|---|---|
| nothing | 200 `{"tamam": true}` (+ `"sonuc"` if the method returned a value) |
| `KeyError` from inside an action | 502 `<action>: sürücü iç hatası (anahtar ...)` (internal driver error). It names a dict key, not a cause: use `.get()`, or catch it and raise a `RuntimeError` that says what the device answered. |
| nothing, because the action needs a value and got none | 400 `'<action>' bir değer ister` |
| nothing, because no such public method exists | 404 `bilinmeyen eylem: <action>` (unknown action) |
| `NotImplementedError()` with no text | 502 "bu cihaz bunu desteklemiyor" |
| any other exception | 502 `{"hata": "<message>"}` |

- The message is shown to the user in the panel. It is cut at 500 characters
  over HTTP; the health view shows only its first line, at most 120
  characters. User-facing text in this code base is Turkish; keep new
  messages short and Turkish where possible.
- A device-side error answer must become an exception. If it is swallowed, a
  broken device looks like one that is off and `saglik()` never fails.
- Before a message leaves the server, every value in `gizli.json` and every
  registry field other than `ad`, `oda`, `tur`, `surucu`, `takma_adlar`,
  `kroki`, `ozel`, `sabit_uygulamalar`, `simge` is replaced with `***` (when
  it is a string of 4 or more characters). So an address, a token or a model
  name inside an error text does not leak, but it also makes a message that
  depends on such a value unreadable.
- OS network errors (`socket.timeout`, `ConnectionRefusedError`, "no route to
  host") are translated to Turkish by `ev/saglik.py` `hata_ozeti`. Let them
  propagate; do not wrap them.

## Time, threads and polling

- The HTTP server is threaded. A status poll and an action can run on the
  same driver object at the same moment. Keep per-connection state local to
  the call, or guard shared state with a lock
  (`ev/suruculer/yeelight.py` uses `threading.local`).
- `GET /durum/<id>` holds a per-device lock while `durum()` runs and caches
  the answer for half the poll interval. An open panel polls every 8 s by
  default (`panel_bilgi.YOKLAMA_SN`).
- The health loop is one thread that calls `saglik()` for each due device in
  turn: every 60 s per local device, every 20 s after a failure until the
  third consecutive failure marks it `kopuk` (disconnected) and, if
  notifications are configured, sends one. A long timeout in one driver delays the health check of
  every other device.
- Therefore: every socket gets a timeout. 2 to 3 s for a local device, about
  10 s for a cloud API. No unbounded retry loops; at most one quick retry.
  No `time.sleep` longer than a fraction of a second.
- A rate-limited or slow device is polled less often by adding the driver
  name to two tables outside the driver: `YAVAS_SURUCULER` in
  `ev/panel_bilgi.py` (panel poll, seconds) and `ARALIKLAR_SN` in
  `ev/saglik.py` (health poll, seconds).
- A record with a non-empty `adres` is a local device. When the server is
  certain it is not on the home network, local devices get no traffic at all
  (actions answer 503). A cloud driver's record has no `adres`.

## Secrets

- A secret lives only in `ev/gizli.json` (git-ignored, mode 600). The driver
  reads it from `self.gizli` at the moment of use.
- Per-device secret: the record carries `token_adi`, the name of the key in
  `gizli.json` (`ev/suruculer/miio.py`). Account-wide secret: a fixed key
  name (`smartthings_token`).
- The server reads `gizli.json` once at start-up. After a pairing tool writes
  a new secret, restart the server.
- Never put a secret in a log line, an exception message, a test, a fixture
  or the registry.
- Do not embed a vendor's private key or client certificate in the code. If
  the device needs one, document where the user gets it and read it from a
  path outside the repository (`ev/suruculer/samsung_klima.py` ships only the
  fingerprint).

## Optional hooks

Class attributes and methods the server looks for. Most drivers need none.

| Name | Effect |
|---|---|
| `EYLEM_BILGI = {action: {...}}` | How the panel draws each action. See [panel-and-api.md](panel-and-api.md). |
| `DURUM_ONBELLEK_SN = n` | Shorter status cache for a driver whose `durum()` only reads memory (a device that pushes its state over a kept-open session). |
| `YALNIZ_EV_AGINDAN = ("action", ...)` | These actions are accepted only from another device on the home LAN (by peer address only, so a VPN that hands a remote device a home address passes): not from a Tailscale address or through a proxy, not from the server machine itself, never as a routine step. Use it for an action that needs a person in the room (the coffee machine starting a drink). `EV_AGI_MESAJI` and `BU_MAKINE_MESAJI` override the two refusal texts. |
| `menu()` | A fixed description of the device's choices, served by `GET /menu/<id>`. Not an action. |
| `isaretci(liste)`, `logo(uygulama)` | TV touchpad and app logos (`ev/suruculer/webos.py`). Not actions. |
| `_ev_agi_bagla(sor)` | For a driver that keeps a persistent local session: the server hands it a function that says whether the machine is on the home network, to be asked before every connection attempt (`ev/suruculer/kahve_yerel.py`). |
