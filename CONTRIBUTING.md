# Contributing to Haaland

Haaland is a hobby project maintained in spare time. Contributions are
welcome, in particular drivers for more devices, reports from hardware
and platforms that were never tried, and fixes. [docs/roadmap.md](docs/roadmap.md)
lists what is known to be missing.

Two things are unusual about this repository. Read them before you start:

- **The code is Turkish.** Identifiers, comments, HTTP routes and JSON keys
  are Turkish written in ASCII. Documentation is English.
  [docs/glossary.md](docs/glossary.md) translates the words you will meet,
  and [docs/architecture.md](docs/architecture.md) explains the structure.
- **It runs in real homes.** A pull request must not bring a home's data
  into the repository. See [No personal data](#no-personal-data).

If you work with a coding agent, `AGENTS.md` holds the same rules in the form
agents read, and `skills/` holds step-by-step skills for the common jobs.

## Set up

You need Python 3.13 or newer. For the app, Xcode 26 on a Mac.

```
git clone https://github.com/hakansuluoglu/haaland.git
cd haaland
python3 -m venv yazilim/.venv
yazilim/.venv/bin/python -m pip install -r requirements.txt -r requirements-ses.txt -r requirements-test.txt
```

Put the virtual environment at `yazilim/.venv`: the launcher `./haaland`
looks there first (without it, it falls back to a `python3` of 3.13 or
newer), and every command in the documentation uses that path. `requirements.txt` is
the home server, `requirements-ses.txt` the voice add-on,
`requirements-test.txt` pytest.

Try it without any hardware:

```
./haaland demo        # fake devices, http://127.0.0.1:8780
```

The demo binds to 127.0.0.1, reads no user file and contacts no device. Use
it for every change to the panel or the HTTP API. `EV_DEMO_PORT=8781
./haaland demo` picks another port.

## Run the tests

From the repository root:

```
yazilim/.venv/bin/python -m pytest ev/tests -q        # home server
(cd yazilim && .venv/bin/python -m pytest tests -q)   # voice add-on and install scripts
(cd ios/HaalandCore && swift test)                    # app logic; needs Xcode
```

Each Python suite takes a few minutes. Run the one for the area you
changed while you work and both before you open a pull request. A few
panel tests run the page's JavaScript with `node` and are skipped when
`node` is not installed. The same three commands are set up to run in CI
(`.github/workflows/test.yml`) on Python 3.13 and 3.14, plus a job that
runs the home-server suite without the voice requirements. The workflow
had not yet run on GitHub when this was written.

## Rules

### Test first

New behaviour gets a failing test first, then the code. A bug fix starts
with a test that reproduces the bug. A pull request that changes behaviour
without changing a test will be asked for one.

### Fakes at the network seam

Tests never use the network and never touch a real device.

- Replace the driver's transport at the one function that sends: for example
  `_gonder` (send) in `ev/tests/test_wiz.py`.
- Or point the driver at a fake device module: the `*_sahte.py` (fake) files
  in `ev/tests/`.
- Nothing blocks sockets for you. Keeping tests offline is your job.
- Never run discovery (`python -m ev.arac.kesfet`) or any network scan to
  see what happens. On a home network it reaches real devices.
- Do not start the real server (`python -m ev.sunucu`) on a machine that
  holds a home's real `ev/cihazlar.json` just to try a change. Use the demo,
  or a scratch copy of the tree whose device file holds only `127.0.0.1` or
  `192.0.2.x` addresses.

### No personal data

Nothing from a real home may enter the repository: not in code, tests,
fixtures, documentation, screenshots or commit messages. Before you open a
pull request, read your whole diff and look for these:

- **Addresses.** Real LAN or public IP addresses, host names, Wi-Fi network
  names, Tailscale addresses. Use `192.168.1.x` for example LAN addresses,
  `100.64.0.x` for remote ones and `192.0.2.x` in tests.
- **Hardware identities.** MAC addresses, serial numbers, device ids, bridge
  ids, certificate fingerprints. Use obviously made-up values such as
  `aa:bb:cc:dd:ee:ff`.
- **Secrets.** Tokens, keys, passwords, cloud sessions, API keys, the
  contents of `ev/gizli.json` (secrets) or `/etc/haaland/ortam`. Also
  shortened or "expired" ones.
- **People and places.** Names of people, e-mail addresses, account names,
  street addresses, coordinates (`EV_KONUM`), and room or device names that
  identify a household. Example people are "deniz" and "ada".
- **Captures.** Device dumps, packet captures, cloud responses, profile
  files, map data and logs copied from a real device. They contain
  identities and sometimes keys. Write a small fixture by hand instead and
  say in the test what it stands for.
- **Screenshots and recordings.** A screenshot of your own panel shows your
  rooms and device names. Take screenshots from the demo. Never attach
  audio.
- **Paths.** Absolute paths with a user name (`/Users/...`, `/home/...`),
  and files a run left behind (`__pycache__`, `.DS_Store`, logs).
- **User data files.** `git status` must not list `ev/cihazlar.json`,
  `ev/odalar.json`, `ev/rutinler.json`, `ev/gizli.json` or any other path
  from the list in `AGENTS.md`. They are git-ignored; never `git add -f`
  them. Only the `*.ornek.*` (example) files are tracked.

If you add a new kind of user data file, add it to `.gitignore`,
`.dockerignore` and the lists in `kurulum/ortak.sh` together.
`yazilim/tests/test_kurulum.py` checks that the three agree.

The same applies to issues: describe your device by brand and model, not by
its address or token.

### Licence notices for adapted code

The repository is MIT. When code, tables or test data come from another
project:

- put a `Lisans notu` (licence note) in the file's header comment that names
  the source, its licence and what was taken;
- add an entry to `THIRD-PARTY-NOTICES.md`;
- if the licence is not MIT and its full text is not yet in
  `THIRD-PARTY-NOTICES.md`, add the text there.

Do not copy from projects under a copyleft licence (GPL, LGPL, AGPL) or with
no licence at all. You may read them to learn how a protocol works; then
write your own code and list the project as a protocol reference in
`THIRD-PARTY-NOTICES.md`. Do not add a vendor's private key or client
certificate. The details are in
[research-and-licensing.md](skills/writing-device-drivers/references/research-and-licensing.md).

### Turkish code, consistently

- Identifiers, comments, routes and JSON keys are Turkish in ASCII:
  `surucu`, not `sürücü`. Text shown to people uses the full Turkish
  letters.
- Follow the file you are in. Do not rename or translate existing code, and
  do not mix English identifiers into a Turkish module. If you do not write
  Turkish, say so in the pull request: a maintainer will help with names,
  and [docs/glossary.md](docs/glossary.md) covers most of what you need.
- Action names (`ac`, `kapat`, `parlaklik`) are part of the interface:
  routines store them and people say them. Reuse the standard names; do not
  rename an action.
- A new module starts with a docstring that states its contract and what
  was and was not tried on real hardware (two older drivers, `webos` and
  `smartthings`, still lack the hardware note). Keep it true when you
  change the module.
- There is no formatter or linter configuration. Match the surrounding code
  (lines of about 79 characters) and do not reformat lines you are not
  changing.

### Smaller rules

- **Command-line entry points parse first.** A new `python -m ...` entry
  point reads its options with `argparse` before it touches a file, a
  device, a microphone or a paid service: `--help` exits 0 and an unknown
  option exits 2. `yazilim/tests/test_komut_satiri.py` holds the voice
  entry points to this, and `ev/tests/test_giris_noktalari.py` every
  `python -m ev...` entry point; a new one must join its list.
- **Dependencies are pinned.** Do not edit versions by hand; the header of
  each requirements file says how it was generated. Code under `ev/` must run
  with `requirements.txt` alone, and most of it uses only the standard
  library. Discuss a new dependency in an issue first.
- **Keep the security model.** The panel has no password by design; access
  levels come from the TCP peer, never from a header; `GET /cihazlar` returns
  no address or token; nothing may expose the server to the internet. A new
  route reads the registry only through the request's view and adds its
  probe to `ev/tests/test_sunucu_erisim_yollar.py`. See
  [docs/security.md](docs/security.md).
- **Keep the documentation true.** `docs/`, the skills, `ev/README.md` and
  `yazilim/README.md` state commands, routes, JSON keys and settings. When
  you change one of those, change the text that names it in the same pull
  request.
- **Say what you tested on.** If a change was run against a real device,
  write the model and what was run in the module's docstring and in the pull
  request. If it was run only against a fake, say that.

## Adding a driver

Do not start from a blank file. The
[writing-device-drivers skill](skills/writing-device-drivers/SKILL.md) is the
guide, for people as well as for agents. It covers deciding whether a new
driver is needed, researching the protocol within licence limits, the
contract (`ev/surucu.py`), two template sets to start from (an HTTP plug
and a UDP bulb, each with its tests and a fake device), address repair with
a test that runs your strategy inside the real repair engine, and a check
script:

```
yazilim/.venv/bin/python skills/writing-device-drivers/scripts/check_driver.py NAME
```

A driver pull request contains: the driver in `ev/suruculer/`, its tests
with a fake at the network seam, a sample record in
`ev/cihazlar.ornek.json`, a section in
[docs/supported-devices.md](docs/supported-devices.md), a row in the
"Supported devices" table of `README.md` and `README.tr.md` and in the
driver tables of the adding-devices skill, and licence notices if anything
was adapted. Stage 9 of the skill lists every file.

## A good pull request

- Does one thing. A driver, a fix or a refactoring, not all three.
- Has tests that fail without the change.
- Passes both Python suites (and `swift test` if it touches `ios/`).
- Says what was tested on real hardware and what only against fakes.
- Updates the documentation that names what it changed.
- Contains no personal data; the checklist in the pull request template is
  filled in honestly.
- Has a description that states the problem, the change and how to check it.
  English, please.

Small pull requests are reviewed sooner. For anything large, or anything
that changes the security model, the driver contract or a user data format,
open an issue first.

## Reporting bugs and asking for devices

Use the issue templates. For a security problem do not open an issue; follow
[SECURITY.md](SECURITY.md).
