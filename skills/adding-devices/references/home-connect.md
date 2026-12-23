# Home Connect coffee machine (local)

Driver `homeconnect_yerel`, `tur: "kahve"`. The machine is controlled on
the local network, encrypted with a key that belongs to that machine. No
cloud after setup. The key comes from a "profile" file that the human
downloads once from their Home Connect account with a third-party tool.

Written for and tried with one machine: a Siemens EQ.700 (TQ703R07).
Another Home Connect coffee machine may work; another kind of Home
Connect appliance (oven, dishwasher) will not.

## Contents

- [Ask first](#ask-first)
- [Step 1: the profile file](#step-1-the-profile-file)
- [Step 2: the record](#step-2-the-record)
- [Step 3: read-only check before the server uses it](#step-3-read-only-check-before-the-server-uses-it)
- [Verify](#verify)
- [What the server will and will not send](#what-the-server-will-and-will-not-send)
- [When it fails](#when-it-fails)
- [Limits](#limits)

## Ask first

- "Which brand and model is the coffee machine, and is it set up in the
  Home Connect app?"
- "May I have you download the machine's profile with a third-party
  open-source tool? You sign in to Home Connect in that tool, on your own
  computer. The file it produces is a key to the machine; it stays on the
  server and never goes into git or this chat."
- "What is the machine's address and MAC address?" Both are in the
  router's device list.

## Step 1: the profile file

The tool is `bruestel/homeconnect-profile-downloader` on GitHub; the
repository was written against its version 1.0.2. The human runs it on
their own computer, signs in to Home Connect, and chooses the target
"openHAB - Home Connect Direct Binding" or "Home Assistant - Home Connect
Local". The result is a zip that holds `<id>.json` (with the key) and two
XML files that describe the machine.

Neither you nor the authors of this skill can run that step: it needs the
human's account. Do not ask for the Home Connect password.

The zip is a secret. Place it as `ev/kahve_profil.zip` (git-ignored):

```
install -m 0600 ~/Downloads/PROFILE.zip ev/kahve_profil.zip
```

Layout A, on the box:

```
sudo install -o haaland -g haaland -m 0600 PROFILE.zip /opt/haaland/app/ev/kahve_profil.zip
```

Then delete the downloaded copy. Never unzip it into the checkout and
never print the JSON inside.

## Step 2: the record

```json
"kahve": {
  "ad": "Kahve makinesi", "takma_adlar": [], "oda": "mutfak",
  "tur": "kahve", "surucu": "homeconnect_yerel",
  "adres": "192.168.1.90", "mac": "aa:bb:cc:dd:ee:ff"
}
```

- `mac` is required in practice: it is the only way the machine is found
  again after an address change.
- Optional `profil`: path of the zip relative to `ev/`, when it is not
  `kahve_profil.zip`.
- Optional `baslatma`: `birlikte` (default: options travel with the start
  command) or `once_yaz` (options first, then start). Change it only when
  the machine rejects drinks; see "When it fails".
- The server does not open the profile at start. A missing or wrong zip
  shows up at the first state read, not as a start failure.
  `check_home.py` checks that the file exists.

## Step 3: read-only check before the server uses it

Ask first: this connects to the machine. It only reads.

```
yazilim/.venv/bin/python -m ev.arac.kahve_dokum --profil ev/kahve_profil.zip --adres 192.168.1.90 --sure 30
```

It prints the machine's services, device information and every value by
name, then listens for `--sure` seconds to what the machine reports by
itself (press a button on the machine to see a change). It writes
`~/.local/state/haaland/kahve_dokum.json` (`--cikti FILE` for another
place). The key is not printed or written; serial number and MAC appear
only as "present, type, length".

Success here proves address, profile and key. The repository records
this dump, and the server's driver reading state and favourites, as run
against the real machine; nothing that writes to the machine was.

## Verify

The server connects to the machine only after it has verified that it is
on the home network. On a fresh server that is not yet the case: do stage
9 of the skill first, or the state read fails with a connection message
while everything is configured correctly.

`curl -s http://127.0.0.1:8757/durum/kahve` returns power, operation
state, warnings (water tank empty and so on), counters, favourites, and
`hal` (one summary state: `uyku` asleep, `isiniyor` warming up, `hazir`
ready, `hazirlaniyor` brewing, `elle` in manual use, `uzaktan_kapali`
remote start off, `uyari` warning, `baglanti_yok` no connection).

Actions, mildest first, each with consent:

- `ac`: wakes the machine. It **rinses**: some hot water runs from the
  outlet. Ask the human to check that a cup or the drip tray is in place.
- `kapat`: standby. Refused while a drink is being made.
- `icecek` (drink) and `favori` (favourite 1-15): brew. Only on the
  human's explicit request, with a cup in place, and only from a device on
  the home network. A request from the server machine itself, through a
  VPN or through a proxy gets HTTP 403 with
  `Kahve yalnız evdeyken başlatılır` (coffee is started only at home).
  Use the panel on a phone on the home Wi-Fi.

By hand, without the server (`--evet` is required for every writing
command, and the tool then shows the message and asks y/N):

```
yazilim/.venv/bin/python -m ev.arac.kahve_dene durum --adres 192.168.1.90
yazilim/.venv/bin/python -m ev.arac.kahve_dene ac --adres 192.168.1.90 --evet
```

Whether the machine tolerates two local clients at once (the server and
this tool) is not known. Prefer stopping the server for the first manual
test, or use only the server.

## What the server will and will not send

Every outgoing message passes one gate with an allow list. Sent: power on
and standby, starting a drink, and that drink's own options (strength,
millilitres, cups, milk ratio, temperature, aroma, size) within the
limits of the profile. Never sent: cleaning, descaling and filter
programs, child lock and every other setting, editing favourites, cancel,
firmware update, Wi-Fi off.

`icecek` and `favori` cannot be routine steps. A spoken "kahve yap" (make
coffee) only wakes the machine and answers that the cup must be placed
and the drink started from the panel.

## When it fails

- No connection although the address is right: the home network is not
  learned yet (stage 9), or the profile belongs to another machine.
- The profile is rejected as unreadable (`homeconnect-profile-downloader
  ciktisi mi?`, is it that tool's output?): the wrong target was chosen in
  the downloader, or the zip was repacked.
- The machine rejects a drink with all options: with `kahve_dene`, try
  `--yalniz-verilen` (send only the options given), then select the drink
  on the machine and use `--yontem once_yaz`. If the second works, set
  `"baslatma": "once_yaz"` in the record.
- `uzaktan_kapali`: remote start is switched off on the machine. The
  human enables it on the machine's own menu.
- An action fails with a text that contains `cihaz hatasi` (device
  error), a number and a short Turkish reason from the machine: `537
  makinede uzaktan kontrol izni kapali` (remote control is switched off
  on the machine), `538 uzaktan baslatma izni yok` (remote start is not
  allowed), `539 makine o an elle kullaniliyor` (someone is using the
  machine by hand), `515 cihaz mesgul` (busy). The first two are settings
  in the machine's own menu. From the source; not seen on a machine.
- The address changed: repair finds the machine by `mac` only.

## Limits

- Run against the real machine (one Siemens EQ.700): the full encrypted
  handshake, reading every value, the dump in standby, and the driver
  reading state and favourites. Every write (power on, drinks,
  favourites, standby, options) and the notifications during a drink
  were run only against a fake machine. The first real `ac` is a test;
  say so.
- The server cannot see whether a cup is in place.
- The `EV_LANI` setting defines what counts as the home network for
  starting drinks when the network is wider than a /24;
  `setting-up-haaland` covers settings.
- Needs Python 3.13 or newer for the encryption this protocol uses.
