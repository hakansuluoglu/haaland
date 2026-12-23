# Haaland for iPhone and Mac

A thin client for the Haaland home server in `ev/`. The server holds all the
logic (devices, routines, speech-to-text, the language model, text-to-speech).
The app records your voice, shows the server's own web panel, and plays back
the spoken reply. It controls nothing by itself: without a reachable server it
can only show the settings screen.

<p>
  <img src="../docs/img/app-home.png" width="220" alt="Ev tab: the server's panel inside the app">
  <img src="../docs/img/app-history.png" width="220" alt="Geçmiş tab: connection pill, coffee pill, empty history">
  <img src="../docs/img/app-settings.png" width="220" alt="Ayarlar tab: the two server address fields">
</p>

The three pictures were taken in the iOS 26.5 Simulator against the demo
server (see [Trying it with the demo](#trying-it-with-the-demo)), which shows
the example floor plan by default. The settings picture shows port 8778 only
because the demo ran on that port for the capture; the demo's default port is
8780. There is no picture of the app while it listens or answers.

## What it does

iPhone (one window, bottom tab bar):

- **Ev** (home): the server's panel (`/?gomulu=1`) embedded in a web view.
  Links to other hosts open in the browser.
- **Geçmiş** (history): the conversation history, the connection state (home
  network, Tailscale or none) and, if the server has a device with the id
  `kahve` (coffee), a coffee machine pill that opens a coffee sheet.
- **Talk button** (centre): hold to talk, release to send. A short tap locks
  recording, and a second tap sends it. While the request is running, a Live
  Activity shows the state in the Dynamic Island and on the lock screen.
- **Ayarlar** (settings): the server addresses (see below).
- A Control, "Haaland’la konuş" (talk to Haaland), for the Action Button,
  Control Center or the lock screen. It listens without opening the app.
- The URL scheme `haaland://konus` opens the app with the talk button
  highlighted.

Mac:

- A main window with the embedded panel on the left and a voice column on the
  right.
- A menu bar window with the same talk button and an "Ev paneli" (home panel)
  button that opens the panel in the browser.
- A global hold-to-talk shortcut, ⌥Space. If another app already owns it, the
  hint is hidden.
- A Settings window with the same address fields as the iPhone.

## Requirements

- Xcode 26. It was last built with Xcode 26.6 and Swift 6.3.3.
- iOS 26.0 or later, macOS 26.0 or later.
  - The app's deployment target is 26.0 on both platforms.
  - The `HaalandCore` package on its own builds for iOS 18 / macOS 15.
- A running Haaland server (`ev/`) that the device can reach:
  - on the home network, or
  - over Tailscale as a second, optional address.
- For talking, also the voice listener (`yazilim/`) running next to the
  server, and the phone or Mac on the server's allow list (see
  [Talking](#talking)).
- To install on your own iPhone or Mac, an Apple Developer account (its
  Team ID).

## Bundle id and team

The project reads both values from `Haaland/Config/Haaland.xcconfig`:

- `HAALAND_BUNDLE_ID = com.example.haaland`
- `DEVELOPMENT_TEAM` is empty.

Do not edit that file. Put your own values in a local file instead:

```sh
cd ios/Haaland/Config
cp Yerel.ornek.xcconfig Yerel.xcconfig
# edit Yerel.xcconfig: HAALAND_BUNDLE_ID and DEVELOPMENT_TEAM
```

`Yerel.xcconfig` (`yerel` means local) is git-ignored. The Live Activity
extension always gets `<HAALAND_BUNDLE_ID>.CanliEtkinlik`, so changing one
value is enough. The `Info.plist` URL type follows the bundle id
automatically.

## Building

```sh
cd ios/Haaland
open Haaland.xcodeproj
```

Pick the `Haaland` scheme and a destination (your iPhone, an iPhone
simulator, or "My Mac"), then Run. From the command line, a check that needs
no signing:

```sh
xcodebuild -project Haaland.xcodeproj -scheme Haaland \
  -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
xcodebuild -project Haaland.xcodeproj -scheme Haaland \
  -destination 'platform=macOS' CODE_SIGNING_ALLOWED=NO build
```

The other schemes are `HaalandCanliEtkinlik` (the Live Activity and Control
extension) and `HaalandCore` (the logic package).

For a real device, set `DEVELOPMENT_TEAM` first (see above). Both targets use
automatic signing. If you pick a team in Xcode's Signing & Capabilities tab,
Xcode writes it into `project.pbxproj`, so prefer `Yerel.xcconfig` to keep the
project file clean.

Logic tests (they do not use the network, because a fake `URLProtocol`
answers every request):

```sh
cd ios/HaalandCore
swift test
```

## Pointing it at your server

The addresses are entered in the app, nowhere else:

- iPhone: the **Ayarlar** tab.
- Mac: the Settings window (Haaland menu, Settings…, or ⌘,).

On first launch, no address is set:

- The iPhone opens on **Ayarlar**.
- The Mac opens its Settings window.
- The talk button stays disabled and the panel says "Sunucu adresi yok"
  (no server address).

Fill in:

- **Ev ağı** (home network): the server's address on your home network, for
  example `http://192.168.1.50:8757`. Include `http://` and the port.
- **Tailscale** (optional): the server's Tailscale address, for example
  `http://100.64.0.2:8757`.

Then press "Kaydet ve bağlan" (save and connect). Each field shows a badge:
"bağlı" (connected), "cevap yok" (no answer) or "geçersiz" (not a valid
address).

On a real iPhone, iOS asks once for local network access ("Evdeki Haaland
sunucusuna bağlanmak için.", to connect to the Haaland server at home). If
you decline, the home-network address never answers; turn it back on under
Settings, Privacy & Security, Local Network.

At startup and whenever the app comes to the foreground, it asks the
addresses in order (home network first) with `GET /erisim` and uses the first
one that answers. It remembers that choice until a request fails.

The server decides what each device may do. A phone that is not on its allow
list is a guest (`misafir`): it sees the guest view of the panel and cannot
talk. If the server refuses the device outright (HTTP 403 from `/erisim`),
its access settings decide what is allowed. See `docs/security.md` and the
access section of `ev/README.md`.

The app talks plain HTTP to these addresses. `NSAllowsArbitraryLoads` is on
for that reason.

Server endpoints the app uses:

| Request | Purpose |
|---|---|
| `GET /erisim` | reachability and access level |
| `POST /konus` | 16 kHz mono 16-bit WAV in, JSON with the transcript, the reply text and the reply audio out |
| `GET /?gomulu=1` | the embedded panel |
| `GET /durum/kahve`, `GET /menu/kahve`, `POST /eylem/kahve/<action>` | the coffee sheet; a 404 hides the pill |

## Trying it with the demo

The demo server runs on your Mac with fake devices and listens on
`127.0.0.1` only. From the repository root:

```sh
./haaland demo        # http://127.0.0.1:8780
```

The iOS Simulator shares the Mac's loopback address, so in the Simulator (or
in the Mac app) enter `http://127.0.0.1:8780` as **Ev ağı**. A real iPhone
cannot reach the demo, because it binds `127.0.0.1`.

You can also pass the address as a launch argument and skip the settings
screen:

```sh
xcrun simctl launch <UDID> com.example.haaland -evAdresi http://127.0.0.1:8780
```

The panel and the coffee pill work against the demo. Talking does not: the
demo has no voice listener, so `POST /konus` answers 503 and the app shows
"Haaland şu an dinlemiyor" (Haaland is not listening right now). That last
point is read from the code, not run.

## Talking

The app sends the recording to `POST /konus` on the home server. The server
forwards it to the voice listener on the same machine, which does
speech-to-text, the command or chat, and text-to-speech. Setting that up is
the `setting-up-voice` skill;
`skills/setting-up-voice/references/push-to-talk.md` describes this path.
A home without a voice satellite can still talk through the app; the skill
covers that case too.

What the app shows when a turn fails:

| Server answer | Title in the app | Meaning |
|---|---|---|
| no connection | "Eve ulaşamıyorum" (I cannot reach home); short status "Sunucu cevapsız" (server not answering) | the address does not answer |
| 404 | "Bu cihaz Haaland’la konuşamıyor" (this device cannot talk to Haaland) | the device is a guest |
| 403 | "Şu an konuşamıyorum" (I cannot talk right now) | lock mode, or away from home without access |
| 409 | "Şu an başka biri konuşuyor" (someone else is talking) | another turn is running |
| 503 | "Haaland şu an dinlemiyor" (Haaland is not listening right now) | the voice listener is not running |

A recording may be at most 30 seconds; the server refuses longer ones.

## Turkish only

The interface text is Turkish and the app is not localised. That includes
the Live Activity, the Control and the permission prompts. Code identifiers
and comments are also Turkish. Some examples:

- `Ayarlar` (settings)
- `Ev` (home)
- `Konuş` (talk)
- `Geçmiş` (history)
- `KonusDenetcisi` (the talk controller)
- `EvAdresSecici` (the address picker)

The spoken replies come from the server, in whatever language it is set up
for.

## What is tested

- `swift test` in `ios/HaalandCore`: 147 tests of the logic (address choice,
  the `/konus` client, the talk state machine, the Live Activity states, the
  coffee format, WAV encoding). No network.
- Both command-line builds above (iOS Simulator and macOS, unsigned).
- The iPhone app in the iOS 26.5 Simulator: first run (opens on Ayarlar),
  the three tabs against the demo, the "no address" and "unreachable"
  screens, and the connection-problem card on the Geçmiş tab with and
  without a Tailscale address. The "thinking" card was seen on an iPhone
  with and without a Dynamic Island through a debug-only preview switch
  (`HAALAND_KONUS_ONIZLEME`).

Not tried with this source tree:

- Installing on a real iPhone, and a signed Mac build.
- A full talk turn against a server with a running voice listener. The client
  side is covered by the tests above.
- The Mac app at run time (it was built, not launched): the first-run
  Settings window, the menu bar window, the ⌥Space shortcut.
- The Live Activity and the Control on a device.
- The coffee pill hiding when the server has no `kahve` device.

## Limits and known issues

- The coffee sheet is iPhone-only. It only works with a server device whose
  id is `kahve`, in the format the `ev/` coffee driver produces.
- There is no other device-specific UI in the app. Everything else lives in
  the server's panel.
- No on-device speech recognition: every utterance goes to the server.
- Only two addresses: one home-network address and one remote address.
- Once, in the Simulator with the demo running, a blurred light band
  appeared around the Dynamic Island about 12 seconds after a cold launch and
  was gone 8 seconds later. A second cold launch on a fresh Simulator,
  captured every few seconds up to 20 seconds but without a server, showed no
  band. The cause is unknown. The app's own island layer is plain black and
  the app uses no blur or material.
