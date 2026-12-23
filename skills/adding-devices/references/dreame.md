# Dreame robot vacuum

Driver `dreame`, `tur: "supurge"`. Two paths. Which one applies is decided
by the phone app the vacuum is registered in, not by preference.

## Contents

- [Which path](#which-path)
- [Ask first](#ask-first)
- [Cloud path: log in to Dreamehome](#cloud-path-log-in-to-dreamehome)
- [Regions](#regions)
- [The record](#the-record)
- [Room cleaning (one model)](#room-cleaning-one-model)
- [Local path: Xiaomi Home](#local-path-xiaomi-home)
- [Verify](#verify)
- [When it fails](#when-it-fails)
- [Limits](#limits)

## Which path

| The vacuum is in | Path | Needs |
|---|---|---|
| the **Dreamehome** app | cloud (`"baglanti": "dreamehome"`) | a Dreame login; the internet, always |
| the **Xiaomi Home** app | local (miIO, UDP 54321) | a Xiaomi login once, see [xiaomi.md](xiaomi.md) |

A vacuum registered in Dreamehome has its local port closed. Moving it to
Xiaomi Home means a factory reset that erases its maps and settings, is
not possible for every model, and may not open the local port. Do not
suggest it. The rule "prefer local" does not apply here: use the path the
vacuum is already on.

The exact model name (`dreame.vacuum.r…`) decides everything. It is on
the device information screen of the Dreamehome app. The model must be in
the driver's table (27 models):

```
yazilim/.venv/bin/python -c "from ev.suruculer import dreame; print(*sorted(dreame.MODELLER), sep='\n')"
```

Not in the table: no driver for this vacuum. Hand over to
`writing-device-drivers`; a model is never added by guessing.

## Ask first

- "Which app do you use for the vacuum: Dreamehome or Xiaomi Home?"
- "What is the model name on the device information screen of that app,
  and in which room does the dock stand?" The record's `oda` is the dock's
  room; the vacuum cleans other rooms from there.
- "May I have you log in to your Dreame account once, in a terminal on
  the server machine? I will not see the password. The phone app may ask
  you to sign in again afterwards." The terminal is the Terminal program
  on a laptop, or an SSH session into a box without a screen; a phone
  alone is not enough.
- "Do you know the account's password?" An account created with Google or
  Apple sign-in may have none; it is set in the app under account and
  security settings.
- "Is anyone at home who would be surprised by the vacuum starting?" You
  will not start it, but say what you will and will not do.

## Cloud path: log in to Dreamehome

The tool refuses to start without a real terminal (exit code 2). The
human runs it:

```
yazilim/.venv/bin/python -m ev.arac.dreame_giris
```

| Prompt or line | Meaning |
|---|---|
| `Dreame hesabının e-postası:` | account e-mail |
| `Şifre (yazarken ekranda görünmez; …):` | password, hidden |
| a device list: name, model, online or not | |
| a question for the room of the vacuum | one word |
| a JSON block | the record to paste |

It writes `dreame_oturum` (the session: access and refresh token, expiry,
region) to `ev/gizli.json`, mode 600. The e-mail and password are not
stored. A diagnostics file without secrets goes to
`~/.local/state/haaland/dreame_tani.json`.

Options:

- `--bolge NAME`: the regional server to log in to. Choices `eu`
  (default), `us`, `cn`, `ru`, `sg`, `kr`, `by`.
- `--ulke CC`: the account's two-letter country code. The default is
  `TR`; pass the human's own country.
- `--yeniden`: ignore the stored session and log in again (another
  account).
- `--kod`: log in with a code sent by e-mail instead of the password. The
  tool's header calls this path single-sourced (it was accepted once with
  a real account, on `eu`, with an empty list); the code may land in a
  different identity of the account where no devices show. Last resort.

**If the password is rejected, stop.** The tool does not retry, and
neither do you. Dreame locks the account for a while after repeated wrong
passwords. Ask the human to check the password in the app first.

## Regions

The account is shared between regional servers; the devices are not. A
login can succeed on `eu` and show an empty list because the vacuum is
registered on another server. This happened with the one real account
the repository records: `eu` accepted the login and listed nothing; a
login on `sg` listed the vacuum.

The tool asks the login server for the list first, then the other servers
with the same session, and prints each answer separately: no devices,
"did not recognise this login", or unreachable. When another server does
not recognise the login, a separate login to it is needed:
`--bolge sg`. One login per run; the tool does not walk servers with the
password by itself.

The session is stored even when no device was found, so the next look
needs no password.

## The record

```json
"supurge": {
  "ad": "Süpürge", "takma_adlar": [], "oda": "mutfak",
  "tur": "supurge", "surucu": "dreame",
  "baglanti": "dreamehome", "model": "dreame.vacuum.r2253b"
}
```

No `adres`. When the account holds more than one vacuum of the same
model, add `"cihaz_adi": "<name in the app>"` to each record to pick one.

If the model is not in the table the tool shows the model name and prints
no record. The session is still stored.

## Room cleaning (one model)

Settings, station functions and room cleaning are offered only for
`dreame.vacuum.r2394a`. For that model, after the record works:

```
yazilim/.venv/bin/python -m ev.arac.dreame_odalar
```

Read-only. It reads the stored map, prints room names with their numbers
and a ready `"odalar": {"Mutfak": 3, …}` block to add to the vacuum's
record. It never writes the map itself anywhere. Run it again when rooms
are split or merged in the app: the numbers change.

The voice grammar takes room names from this block. Without it a room
name in a spoken sentence is not recognised, and the README warns that
"mutfağı süpür" (vacuum the kitchen) then starts a **full** cleaning.

## Local path: Xiaomi Home

Run `ev.arac.xiaomi_token` ([xiaomi.md](xiaomi.md)). A vacuum with a
known model is offered for selection and gets a record with the id
`supurge`, `adres`, `model` and `token_adi`. A vacuum that does not appear
in the Xiaomi device list is not registered in Xiaomi Home.

## Verify

`/durum/supurge` returns `acik` (running or not), `durum` (text such as
charging), `pil` (battery percent) and `hata` (error text). Compare the
battery with the app.

There is no `ac` or `kapat` action. For a "switch everything off"
routine the choices are `sarja_gonder` (return to dock) and `durdur`
(stop where it stands); ask the human which
([routines.md](routines.md#everything-off)).

Do not start the vacuum as a test. If the human wants a test, they choose
it and they are at home: `supur` (start), then `sarja_gonder` (return to
dock). A command that times out on the cloud path is **not** sent again
by the server, because it may have worked; look at the vacuum before
pressing again.

State is asked from the cloud once a minute. A change made in the app
shows up in the panel with that delay.

## When it fails

- Empty device list: wrong region. Read the per-server lines, then
  `--bolge`.
- Server start says `dreame (dreamehome): kayitta model gerekli` (the
  record needs a model): add `model`, or paste the tool's record.
- Local path: a state read answers `süpürgeye ulaşılamadı — açık ve
  Wi-Fi'a bağlı mı?` (could not reach the vacuum; is it on and on the
  Wi-Fi?): wrong address, or the vacuum is off the network.
- The vacuum card says the Dreame session dropped (`Dreame oturumu
  düşmüş`): the refresh was rejected. The human runs the login tool
  again. No server restart is needed.
- The phone app keeps logging out: the two logins collide. The upstream
  advice is a second Dreame account with the vacuum shared to it, used
  with `--yeniden`.
- No internet: the vacuum cannot be controlled on the cloud path.

## Limits

- Real hardware, per the repository's notes: one account and one L20
  Ultra (`r2394a`). On `eu` the login (password and `--kod`) was accepted
  and the list came back empty; on `sg` the login, the device list, a
  state read and a read-only dump worked. Treat as not tried: the record
  the login tool prints from a filled list, and renewing the session with
  the refresh token. No start, stop, dock or setting write was run
  against a real vacuum. The local path was not run against real
  hardware.
- The first real `supur` in a home is therefore a test. Say so.
- `supur`, `oda_temizle` and the settings cannot be undone by the server;
  `durdur` (stop) and `sarja_gonder` (return to dock) exist.
- A cloud record cannot be tried in a rehearsal copy. The local record
  shape stands in for it there ([rehearsal.md](rehearsal.md)); the real
  record still comes from the login tool.
