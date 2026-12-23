# Haaland skills

Haaland cannot be set up by "clone and run": every home has different
devices, rooms and wishes. These six skills carry the knowledge a coding
agent needs to do that work in your home. You answer questions and do the
physical steps (press a button on a bridge, accept a prompt on the TV, type
a password yourself); the agent does the rest.

A skill is a directory with a `SKILL.md` (the instructions), `references/`
(details the agent reads when it needs them) and `scripts/` (checks it runs).
The format is the open Agent Skills format, so the same files should work in
other agents that read it; discovery was checked in Claude Code, Gemini CLI
and opencode.

The skills are written in English. The code, its messages and the panel text
are Turkish; each skill has a glossary, and the agent answers you in your own
language.

## The six skills

Use them in this order: first `setting-up-haaland`, then `adding-devices`.
The other four are independent and come after those two.

### setting-up-haaland

Takes a home from nothing to a running, empty server: the fake-device demo,
the choice of where the server runs, the install, who may open the panel,
and later update, backup, restore, rollback and uninstall.

- You will be asked: whether Haaland is already downloaded and where; which
  computer in your home is always on (a Raspberry Pi, a small Linux box, or a
  Mac just to try); who else uses your Wi-Fi; to give that computer a fixed
  address in the router; to open the panel on your phone.
- Needed: a shell and a copy of the repository (a git clone; a ZIP download
  works with limits). The demo and a trial run need Python 3.13 or newer.
  The permanent install needs 64-bit Linux with systemd and sudo, or Docker
  on Linux.

### adding-devices

Finds your devices, pairs them, writes them to the device registry
(`ev/cihazlar.json`) and checks each one. Also creates routines, repairs
devices that show as disconnected, reads device entries out of a Home
Assistant backup, and can rehearse the records in a copy before the devices
are reachable. Supported brands: WiZ, Yeelight, Philips Hue, Google Cast, LG
webOS TV, Samsung air conditioner, SmartThings, Xiaomi purifier and camera,
Dreame vacuum, Home Connect coffee machine.

- You will be asked: which rooms you want and what you call them; which
  devices are in each room, their brand and the app you use for them;
  whether the agent may search your home network; which devices must not be
  switched at certain hours. Pairing needs you at the device: the Hue bridge
  button, a prompt on the TV, the air conditioner's remote, and for Xiaomi,
  Dreame and Home Connect your own account login, typed by you in a terminal
  and never into the chat.
- Needed: a shell, Python 3.13 or newer and a server set up by
  `setting-up-haaland`, on the same home network as the devices.
- Limits: each driver was tested on one model, some only against a fake
  device. A first real action may fail.

### writing-device-drivers

For a device no existing driver can control. Decides whether a driver is
possible at all, researches how the device is controlled, then writes, tests
and registers a driver, starting from a template (a plug or a bulb) that
comes with tests and a fake device.

- You will be asked: brand and exact model number, which app controls the
  device today, what you want it to do; the device's address (the agent does
  not scan for it); permission before every contact with the real device and
  before any vendor-cloud login.
- Needed: a shell, git, Python 3.13 or newer, the requirement files
  installed. Trying the driver needs you next to the device.
- Limits: devices without a network path (Bluetooth only, infrared, 433 MHz)
  cannot be supported.

### drawing-floor-plans

Draws a room as a top-down plan in the panel, with each device as a button
where it stands in the room.

- You will be asked: the room's shape and size (rough numbers or a photo of a
  hand sketch are enough), which wall goes at the top, where the doors,
  windows and big furniture are, where each device is, and whether a device
  must stay hidden from guests.
- Needed: a shell, Python 3.13 or newer and a clone of the repository.
  Chrome or Chromium lets the agent take screenshots itself; without it you
  look and report.

### customizing-the-panel

Changes the web panel (`ev/panel.html`) without breaking it: colours and
density, names and order of rooms and devices, a tile for a new device type,
a translation of the interface, a small custom view.

- You will be asked: what bothers you or what you wish for, in your own
  words or with a screenshot; which screen you use most; dark or light; to
  pick from two or three variants shown as pictures.
- Needed: a shell, git, Python 3.13 or newer and a clone of the repository.
  Chrome, Chromium, Edge or Brave for screenshots; without one you take
  them.

### setting-up-voice

Adds the optional voice assistant: a Home Assistant Voice PE satellite,
push-to-talk from the iPhone or Mac app (also without a satellite), or a
Mac's own microphone to try.

- You will be asked: how you want to talk to it; whether you accept that
  audio goes to ElevenLabs and text to Anthropic, both billed per use; a
  daily limit; permission before the satellite is flashed (it then stops
  working with Home Assistant); to type the API keys and the Wi-Fi password
  yourself; to say test sentences.
- Needed: a running server, Python 3.13 or newer, Apple Silicon macOS 14 or
  newer or 64-bit Linux, an ElevenLabs and an Anthropic API key; for the
  satellite, the device and ESPHome (which needs its own Python 3.12 or
  newer); for the app, Xcode 26 and an Apple developer team.
- Limits: voice commands are Turkish; home commands also take a fixed set
  of English patterns ("turn off the lights"), not free English.

## What no skill does without asking you

- Search your home network for devices.
- Make a device do something you would notice: lights at night, the vacuum,
  the coffee machine, the TV volume.
- Log in to a vendor cloud, or start anything that costs money.
- Open the server to your home network. No skill ever exposes it to the
  internet.

Your device list, room names, tokens and keys stay in git-ignored files on
your own machine. The skills tell the agent not to paste them into the chat.

## Three ways to use them

### 1. Open the clone in your agent

```
git clone https://github.com/hakansuluoglu/haaland.git
cd haaland
```

Start your coding agent in that directory and say, for example, "Set up
Haaland in my home" or "Add my lights". The repository exposes the skills at
`.claude/skills` and `.agents/skills`, two symlinks to this directory.

Tested: Claude Code 2.1.353 lists the six skills through `.claude/skills`,
Gemini CLI 0.54.4 lists them through `.agents/skills`, and opencode 1.18.31
reads both paths and lists each skill once. Other agents were not tested.
If your agent shows no Haaland skills, check that the two symlinks survived
the download (git on Windows can turn them into plain files), or use
way 3.

### 2. Install as a Claude Code plugin

In Claude Code:

```
/plugin marketplace add hakansuluoglu/haaland
/plugin install haaland@haaland
```

The same from a terminal: `claude plugin marketplace add hakansuluoglu/haaland`,
then `claude plugin install haaland@haaland`. The skills then exist in every
directory, named `haaland:setting-up-haaland`, `haaland:adding-devices` and so
on. You do not need a clone first: `setting-up-haaland` makes one.

- Add the marketplace from GitHub as shown, not from a folder on your disk
  where Haaland already runs. Claude Code copies the whole folder into its
  plugin cache, including git-ignored files such as `ev/gizli.json`
  (secrets).
- The plugin's copy of the repository in that cache is not your checkout.
  Nothing is installed from it and no home data belongs in it; an update
  replaces it.
- With the plugin installed, opening the clone in Claude Code lists each
  skill twice, once plain and once with the `haaland:` prefix. They are the
  same files. Use either.
- Update, from a terminal: `claude plugin marketplace update haaland`, then
  `claude plugin update haaland@haaland`.

### 3. Copy the skills into another agent

Each skill directory is self-contained, apart from optional pointers to
sibling skills (two references call a sibling's script and say what to do
when it is missing). Copy the ones you want into the
directory your agent reads skills from (see its documentation; for Claude
Code as personal skills that is `~/.claude/skills/`):

```
cp -R skills/setting-up-haaland skills/adding-devices ~/.claude/skills/
```

A copy does not follow the repository. Copy again after you update Haaland,
because the skills name commands and files of the version they came with.

## For people who change the skills

`skills/` is the only copy; `.claude/skills` and `.agents/skills` point at
it. The rules for editing are in `AGENTS.md` at the repository root.
