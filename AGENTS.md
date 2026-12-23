# Haaland: instructions for coding agents

Haaland is a self-hosted smart-home server. It talks to lights, TVs, air
conditioners, vacuums and other devices directly, without Home Assistant or a
vendor hub app, and serves a web panel; an iPhone and Mac app and an optional
Turkish voice assistant sit on top. Every home has different devices and
rooms, so the set-up work is done by a coding agent that follows the skills
in `skills/` while the home owner answers questions.

Two kinds of work happen here. Pick yours first:

- **Setting Haaland up or changing it for a home** (install, devices, floor
  plan, panel, voice): load the matching skill from the table under
  [Skills](#skills) and follow it. Do not improvise from this file.
- **Changing Haaland's code**: the rest of this file applies.

## Directory map

| Path | What it is |
|---|---|
| `ev/` | The home server. `sunucu.py` is the HTTP server (standard library `http.server`, no web framework), `panel.html` the single-file web panel, `panel_demo.py` the fake-device demo, `surucu.py` the driver contract, `kayit.py` the device registry loader. |
| `ev/suruculer/` | One driver per brand or protocol (`wiz.py`, `hue.py`, `webos.py`, ...). |
| `ev/arac/` | Command-line tools run as `python -m ev.arac.<name>`: discovery, pairing, repair, floor-plan drawing. |
| `ev/tests/` | Home-server tests. Fake devices are the `*_sahte.py` modules; fixtures are in `veri/`. |
| `yazilim/` | The voice add-on: `ses/` (listener, speech in and out), `sohbet/` (LLM chat and persona), `arac/` (service launcher code), `ses-dugumu/` (ESPHome config for the voice satellite), `tests/` (voice and install-script tests). |
| `ios/` | `HaalandCore` (Swift package with the logic and its tests) and `Haaland` (the Xcode project for the iPhone and Mac app). |
| `kurulum/` | Linux install: `kur.sh` (install; `kur.sh --kontrol` is a preflight that changes nothing and needs no sudo), `guncelle.sh` (update), `kaldir.sh` (uninstall), `arac.sh` (run a tool as the service user), `anahtar-gir.sh` (enter an API key), systemd units, `docker/`. |
| `haaland` | Launcher script: `./haaland demo`, `./haaland baslat\|durdur\|durum\|yeniden\|kayit [ev\|dinleyici]`. It runs with `yazilim/.venv`. Without that environment it falls back to a `python3` of 3.13 or newer on `PATH`; that is enough for the demo, not for the voice listener. |
| `skills/` | The six agent skills. `.claude/skills` and `.agents/skills` are symlinks to it; `.claude-plugin/` packages it as a Claude Code plugin. `.claude/CLAUDE.md` only imports this file. |
| `Dockerfile`, `compose.yaml` | Container image; `demo` and `ev` services. |
| `requirements.txt`, `requirements-ses.txt`, `requirements-test.txt` | Pinned dependencies: home server, voice add-on, tests. |

## Commands

Run from the repository root. Python 3.13 is the minimum (the coffee-machine
driver needs TLS-PSK from 3.13).

```
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt -r requirements-ses.txt -r requirements-test.txt

./haaland demo                                      # fake devices, http://127.0.0.1:8780
yazilim/.venv/bin/python -m pytest ev/tests -q      # home-server tests
(cd yazilim && .venv/bin/python -m pytest tests -q) # voice and install-script tests
(cd ios/HaalandCore && swift test)                  # app logic; needs Xcode
```

- With `uv`: `uv venv --python 3.14 yazilim/.venv`, then
  `uv pip install --python yazilim/.venv/bin/python -r ...` (a uv environment
  has no `pip` module).
- Each Python suite takes a few minutes. Run the one for the area you
  changed while working and both before you finish.
- The demo binds to 127.0.0.1 only, reads no user file and touches no real
  device. `EV_DEMO_PORT=8781 ./haaland demo` picks another port.
- The real server is `yazilim/.venv/bin/python -m ev.sunucu`: port 8757
  (`EV_PORT`), bound to 127.0.0.1 unless `EV_HOST` says otherwise. It contacts
  whatever `ev/cihazlar.json` lists. Do not start it on a machine that holds a
  home's real registry unless the owner asked; use the demo.

## Rules

1. **User data and secrets never enter git, logs or chat.** These paths are
   git-ignored and must stay so. Never `git add -f` them, never paste their
   contents:
   - `ev/cihazlar.json`, `ev/odalar.json`, `ev/rutinler.json`,
     `ev/gizli.json`, `ev/gizli-yedek/`, `ev/ogrenilen.json`,
     `ev/erisim.json`, `ev/erisim-gorulen.json`, `ev/kahve_profil.zip`,
     `ev/*.pem`
   - room plans: `ev/<room>/<room>-cihazlar.json` and the drawn `*.svg`
   - `yazilim/ses-dugumu/cihaz.json`, `yazilim/ses-dugumu/secrets.yaml`,
     `yazilim/sohbet/hafiza.md`, `yazilim/sohbet/arsiv/`
   - `ios/Haaland/Config/Yerel.xcconfig`, `.env`, `compose.override.yaml`,
     `.claude/settings.local.json`

   Only the `*.ornek.*` example files are tracked. A new user data file must
   be added to `.gitignore`, `.dockerignore` and the lists in
   `kurulum/ortak.sh` together; `yazilim/tests/test_kurulum.py` checks that
   the three agree.
2. **No real names, addresses, MACs, serials or tokens in code, tests or
   docs.** Example LAN addresses are `192.168.1.x`, remote (Tailscale) ones
   `100.64.0.x`, test addresses `192.0.2.x`. Example people: "deniz", "ada".
3. **Tests never use the network or a real device.** Replace the driver's
   transport at the seam: monkeypatch the one send function (for example
   `_gonder` in `ev/tests/test_wiz.py`) or use a fake device module
   (`ev/tests/*_sahte.py`). Nothing blocks sockets for you; this is a rule
   you keep. Never run discovery (`python -m ev.arac.kesfet`) or any network
   scan to "see what happens": on a home network it reaches real devices.
4. **New behaviour gets a failing test first**, then the code.
5. **The code is Turkish and stays consistent with its surroundings.**
   Identifiers, comments, HTTP routes and JSON keys are Turkish written in
   ASCII (`surucu`, not `sürücü`); text shown to people uses full Turkish
   letters. Do not rename or translate existing code, and do not mix English
   identifiers into a Turkish module. Prose for newcomers (README, `docs/`,
   skills, this file) is English.
6. **Adapted code keeps its notice.** When code, tables or test data come
   from another project, put a `Lisans notu` (licence note) in the file
   header and an entry in `THIRD-PARTY-NOTICES.md`. The repository is MIT:
   do not copy from projects under a copyleft licence or with no licence;
   read them for protocol knowledge only. Details are in
   `skills/writing-device-drivers/references/research-and-licensing.md`.
7. **Keep the security model.** The panel has no password and no TLS by
   design. Access levels come from the TCP peer, never from request headers.
   `GET /cihazlar` must not return addresses or tokens. Do not add a way to
   expose the server to the internet.
8. **Dependencies are pinned.** Do not edit versions by hand; the header of
   each requirements file says how it was generated. Code under `ev/` must
   run with `requirements.txt` alone.
9. **Keep the docs true.** `README.md`, `README.tr.md`, `docs/`, the
   skills, `ev/README.md` and `yazilim/README.md` state commands, routes,
   JSON keys, messages and test counts. When you change one of those,
   change the text that names it in the same commit. A new driver gets its
   rows in `README.md`, `README.tr.md` and `docs/supported-devices.md`.
10. **A command-line entry point parses its options before it does
    anything.** Use `argparse`: `--help` prints the usage and exits 0, an
    unknown option exits 2, and no file, device, microphone or paid service
    is touched before that. `yazilim/tests/test_komut_satiri.py` checks
    every voice entry point and `ev/tests/test_giris_noktalari.py` every
    `python -m ev...` entry point (a new one must be added to its list).

## Glossary

Turkish identifiers a contributor meets most. Words with two meanings are
marked.

| Turkish | English | Where you meet it |
|---|---|---|
| `ev` | home | the `ev/` package, `EV_*` settings |
| `sunucu` | server | `ev/sunucu.py` |
| `surucu`, `suruculer` | driver, drivers | `ev/surucu.py`, `ev/suruculer/`, registry key `surucu` |
| `cihaz`, `cihazlar` | device, devices | `ev/cihazlar.json`, `GET /cihazlar` |
| `oda`, `odalar` | room, rooms | key `oda`, `ev/odalar.json`, `GET /odalar` |
| `rutin`, `rutinler` | routine, routines | `ev/rutinler.json`, `GET /rutinler`, `POST /rutin/<name>` |
| `gizli` | secret | `ev/gizli.json` (tokens and keys) |
| `ornek` | example | `*.ornek.json` templates |
| `DOLDUR` | "fill in" | placeholder value in the example files |
| `kayit` | registry; also log, record | `ev/kayit.py` loads the registry; `./haaland kayit` shows logs |
| `kimlik` | id | `/durum/<kimlik>`, `ev/kimlik.py` |
| `ad`, `takma_adlar` | name, aliases | registry keys |
| `tur` | type | registry key: `isik` (light), `kamera` (camera), ... |
| `adres` | address | registry key |
| `simge` | icon | registry key, `ev/simge/` |
| `eylem`, `eylemler` | action, actions | `POST /eylem/<kimlik>/<ad>`, routine steps |
| `deger` | value | request body `{"deger": N}` |
| `durum` | state; also status | `GET /durum/<kimlik>`, driver `durum()`, `./haaland durum` |
| `acik` | on, open | state key `{"acik": true}` |
| `ac`, `kapat` | turn on, turn off | driver methods and action names |
| `parlaklik`, `renk` | brightness, colour | light actions |
| `ses` | voice, sound, volume | `yazilim/ses/`, action `ses_kis` (volume down) |
| `saglik` | health | `GET /saglik`, driver `saglik()` |
| `onar`, `onarim` | repair | `POST /onar`, `ev/onarim.py`, `EV_ONARIM` |
| `kopuk`, `kapali` | disconnected; off or not answering (TV, soundbar: not a fault) | health states in `GET /saglik` |
| `ogrenilen` | learned | `ev/ogrenilen.json` (addresses found by repair) |
| `erisim` | access | `GET /erisim`, `ev/erisim.json` (allow list) |
| `yonetici`, `izinli`, `ev_halki`, `misafir` | admin, allowed, household, guest | access levels |
| `ozel` | private | registry key: hidden from guests |
| `kroki` | floor plan | `GET /kroki/<oda>`, `ev/kroki.py` |
| `tetik`, `kosul`, `zaman` | trigger, condition, time | routine keys |
| `baslik`, `sira` | title, order | routine and room keys |
| `komut` | command | `POST /komut` (a sentence as plain text) |
| `dene` | try | `POST /komut/dene` (would the sentence match? runs nothing) |
| `konus`, `soz` | talk, speech | `POST /konus` (push-to-talk audio), `POST /soz` (the same as text) |
| `hava` | weather | `GET /hava` |
| `surum` | version | `GET /surum` |
| `tamam`, `hata`, `sonuc` | ok, error, result | response keys |
| `kaydet`, `yukle`, `olustur` | register, load, build | `@kaydet("wiz")`, `kayit.yukle`, `surucu.olustur` |
| `kesfet`, `esle` | discover, pair | `ev.arac.kesfet`, `ev.arac.hue_esle` |
| `arac` | tool | `ev/arac/` (device tools), `yazilim/arac/` (service code) |
| `sahte` | fake | `ev/tests/*_sahte.py` |
| `dinleyici` | listener | `ses/dinleyici.py`, `haaland-dinleyici.service` |
| `sohbet`, `karakter` | chat, persona | `yazilim/sohbet/`, `sohbet/karakter.md` |
| `kurulum`, `kur`, `guncelle`, `kaldir` | install (noun), install, update, uninstall | `kurulum/*.sh` |
| `ortam` | environment | `/etc/haaland/ortam`, `kurulum/ortam.ornek` |
| `baslat`, `durdur`, `yeniden` | start, stop, restart | `./haaland` verbs |

## Skills

Each skill is a directory under `skills/` with a `SKILL.md`. Read
`skills/README.md` for what each one asks of the human.

| Skill | Use it when |
|---|---|
| `setting-up-haaland` | Nothing is installed yet, or the task is the demo, the install (Linux service, Docker, a Mac to try), who may open the panel, update, backup, rollback or uninstall. |
| `adding-devices` | The server runs and the home's devices must be found, paired, written to `ev/cihazlar.json` and verified; also routines and a device that shows as disconnected. |
| `writing-device-drivers` | No existing driver can control a device, or a driver needs a new action or a pairing tool. |
| `drawing-floor-plans` | A room should appear as a top-down plan with its devices on it. |
| `customizing-the-panel` | Any edit to `ev/panel.html`: colours, names, order, a new tile, translation. |
| `setting-up-voice` | The optional Turkish voice assistant: satellite, push-to-talk, keys, persona. |

Editing the skills: `skills/` is the only copy. Every command, path, route
and JSON key in a skill must exist in the code. After a change, run
`claude plugin validate .` if the `claude` CLI is installed, and raise
`version` in `.claude-plugin/plugin.json` so that installed copies of the
plugin can tell the skills changed.

## Where to read more

- `README.md` and `docs/`: the English overview and guides.
- `ev/README.md`: the technical reference of the home server, in Turkish
  (HTTP API, access levels, routines, health and repair, each driver).
- `yazilim/README.md`: the technical reference of the voice add-on, in
  Turkish (sentence flow, settings, satellite).
- `ios/README.md`: the app.
- Module headers: every Python module starts with a long docstring that is
  the authoritative description of its contract. `ev/sunucu.py` lists every
  route; `ev/surucu.py` is the driver contract.
- `THIRD-PARTY-NOTICES.md`, `LICENSE`: licences and credits (the Apache-2.0
  text is at the end of `THIRD-PARTY-NOTICES.md`).
