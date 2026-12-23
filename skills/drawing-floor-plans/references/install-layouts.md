# Plans on a Linux service install and in Docker

SKILL.md is written for a server started by hand from the checkout (layout
C). This file has what differs on the other two layouts. Commands run from
the checkout root; `<oda>` is the room id.

## Contents

- [Layout A: Linux service](#layout-a-linux-service)
- [Push a plan](#push-a-plan)
- [The registry on layout A](#the-registry-on-layout-a)
- [Layout B: Docker](#layout-b-docker)
- [What was run](#what-was-run)

## Layout A: Linux service

Installed with `kurulum/kur.sh`. The service runs as the user `haaland`
from `/opt/haaland/app` and reads plans from `/opt/haaland/app/ev/<oda>/`.
The checkout is only a workbench: you draw there, then push.

- Python: the checkout has no virtual environment of its own. In the
  SKILL.md preamble use
  `PY=/opt/haaland/app/yazilim/.venv/bin/python`. Run from the checkout
  root, it draws with the checkout's code.
- Room ids: `curl -s http://127.0.0.1:8757/odalar`. The registry is not in
  the checkout, so `--yeni` prints its `kayıt yok` line; compare the id with
  the `curl` output yourself.
- Changed port: `EV_PORT` in `/etc/haaland/ortam` (readable with `sudo`).

## Push a plan

```
sudo install -d -o haaland -g haaland -m 0755 /opt/haaland/app/ev/<oda>
sudo install -o haaland -g haaland -m 0600 ev/<oda>/<oda>-plan.svg ev/<oda>/<oda>-cihazlar.json /opt/haaland/app/ev/<oda>/
```

- Repeat the second command after every redraw. No restart: the server
  reads the two files again on every request.
- An install or update run from the checkout (`kurulum/kur.sh`,
  `kurulum/guncelle.sh`) places a plan that is not on the box yet and never
  overwrites one that is. After the first time, only the push changes it.
- Verify: `curl -s http://127.0.0.1:8757/odalar` shows `"kroki": true` for
  the room. Still `false`: list the folder with
  `sudo ls -l /opt/haaland/app/ev/<oda>/`; both files must be there, owned
  by `haaland`, and their names must start with the folder name.
- Remove a plan:
  `sudo rm /opt/haaland/app/ev/<oda>/<oda>-plan.svg /opt/haaland/app/ev/<oda>/<oda>-cihazlar.json`.

## The registry on layout A

The registry is `/opt/haaland/app/ev/cihazlar.json`, owner `haaland`, mode
600. For the binding report of stage 7 the tool needs a copy it can read:

```
(umask 077; sudo cat /opt/haaland/app/ev/cihazlar.json > ev/cihazlar.json)
"$PY" -m ev.arac.kroki_ciz ev/<oda>/<oda>-kroki-cihazlar.json --onizleme
```

The copy in the checkout is git-ignored. To add the `"kroki"` fields, edit
that copy, push it back and restart the service. The exact commands and the
rule "always pull right before you edit" are in the `adding-devices` skill,
`references/registry-fields.md`, "Editing on a Linux service install".
Pushing a stale copy destroys what a pairing tool wrote in between.

## Layout B: Docker

Started with `docker compose up -d ev`. The container mounts the checkout's
`ev/` folder, so a plan drawn in the checkout is in place at once. Nothing
to push, no restart for a plan. A registry change needs
`docker compose restart ev` (ask first, as in stage 7).

The host has no Python 3.13 or newer: run the tool in the container, where
`ev/` is the same folder.

```
docker compose run --rm ev python -m ev.arac.kroki_ciz ev/<oda>/<oda>-kroki-cihazlar.json --onizleme
```

- The image has no browser. The tool writes the preview `<oda>-ustten.svg`
  and prints `PNG çizilmedi` (no PNG was drawn). Open the SVG with a browser
  on the host.
- The container must be able to write into `ev/`. If the folder's owner is
  not user id 1000, put `HAALAND_UID=$(id -u) HAALAND_GID=$(id -g)` in front
  of the command, as for `docker compose up`.
- The two scripts of this skill need a Python and a browser on the host.
  Without them, ask the human to open the panel and send a screenshot.

## What was run

- The Docker line: once, on macOS, with the `HAALAND_UID` prefix; it wrote
  the three files and printed `PNG çizilmedi`.
- The Linux service commands were written from `kurulum/ortak.sh` (it
  places user data with the same owner and modes) and were not run on a real
  install.
