# Troubleshooting

Find the symptom, apply the fix, then run the stage's verify step again.
Log commands for each path are in SKILL.md stage 8.

## Before the server runs

| Symptom | Cause | Fix |
|---|---|---|
| `yazilim/.venv yok: Haaland'in sanal ortami bu kopyada kurulmamis` from `./haaland` | No `yazilim/.venv`, and `python3` is missing or older than 3.13 | Create the environment at exactly `yazilim/.venv` with Python 3.13+ (SKILL.md stage 1) |
| `not: yazilim/.venv yok — sistemdeki python3 (...) kullaniliyor` from `./haaland` | No `yazilim/.venv`; the launcher runs on the system `python3` (3.13+) | Fine for `demo` and `durum`. The home server needs the packages: create `yazilim/.venv` (SKILL.md stage 1) |
| `yazilim/.venv eski bir Python ile kurulmus` from `./haaland` | The environment was made with a Python older than 3.13 | `rm -rf yazilim/.venv`, then create it again with 3.13+ |
| Demo: a device shows `offline: No module named 'aiowebostv'` | The demo runs on the system `python3` without the packages | Harmless; with `yazilim/.venv` it goes away |
| `No module named pip` in `yazilim/.venv` | The environment was made by `uv` | `uv pip install --python yazilim/.venv/bin/python -r requirements.txt` |
| pip starts compiling `cryptography` (needs Rust) | No prebuilt package for this machine: Intel Mac, 32-bit OS, musl | Unsupported; use a supported machine or the Docker demo |
| `ModuleNotFoundError: No module named 'ev'` | The command was not run from the checkout root | `cd` to the checkout, then `python -m ev.sunucu` |
| `python -m ev.sunucu: error: unrecognized arguments: ...`, exit code 2 | The server takes no command-line options (for example `--port`) | Set environment variables instead ([settings.md](settings.md)). `python -m ev.sunucu --help` lists the main ones and starts nothing |
| Demo: `OSError: [Errno 48]` or `[Errno 98] Address already in use` | The port is taken | `EV_DEMO_PORT=8790 ./haaland demo` |
| Demo started in the background, its log file is empty | Output is buffered when not on a terminal | Not a fault; test with `check_server.py --url http://127.0.0.1:8780` |
| Docker demo or server: the published port gives "connection refused" on the host although `docker compose ps` shows it | Docker runs in a virtual machine that did not forward the port (seen with colima) | Not a Haaland fault. Check inside the container ([docker.md](docker.md), "Helper scripts through the container"); for the demo use `./haaland demo` |
| `kur.sh --kontrol`: `bu makine Linux degil` | Not Linux | Use path C or another machine |
| `test -d /run/systemd/system` fails; `kur.sh` prints `UYARI: systemd su an CALISMIYOR (kapsayici / chroot?)` and, after `Kurulum bitti.`, `UYARI: systemd bu makinede CALISMIYOR (kapsayici / chroot?).` with no `systemctl enable` hint; `systemctl enable --now` answers `--now cannot be used when systemd is not running ... refusing`; `systemctl start` answers `System has not been booted with systemd as init system (PID 1). Can't operate.`; `haaland durum` shows `systemd'ye sorulamadi (systemctl calismadi)` and `Ev paneli su an KAPALI` | systemd is not the running init: a container, a chroot | Path A cannot work here. Stop, tell the human, choose again in SKILL.md stage 3. If the installer already ran, ask the human, then remove what it placed with `sudo kurulum/kaldir.sh --hepsi --disa-aktar ~/haaland-veri` |
| `kur.sh --kontrol`: `port 8757 baska bir program tarafindan kullaniliyor` | Another program holds the port | `sudo ss -ltnp 'sport = :8757'` to see which; stop it, or set `EV_PORT` after install |
| `kur.sh`: `kurulan paketler bu makinede ice aktarilamadi` | Installed packages fail to import on this CPU or kernel | Keep the full output and report it upstream; running services were not restarted |
| `kur.sh` fails while downloading | No internet access to astral.sh, GitHub or PyPI from the box | Fix connectivity and run it again; it resumes safely. A later run whose requirements files did not change skips the package step ([linux-service.md](linux-service.md#what-kursh-does-and-does-not-do), step 5) |

## The server does not start or stops

| Symptom | Cause | Fix |
|---|---|---|
| Log: `ev/cihazlar.json yok: servis cihazsiz (bos ev) aciliyor` | No device file yet | Normal on first run; the server runs with an empty house |
| Log: `Ev servisi acilamadi — ev/cihazlar.json ya da ev/gizli.json: ...` then exit code 2 | Broken JSON, a required field missing, or a device whose pairing secret is absent (the text names the pairing tool) | Fix the file or remove that device; `data_files.py check` finds broken JSON and leftover `DOLDUR` values. Then restart |
| Log: `Ev servisi acilamadi — EV_LANI ...`, exit code 2 | `EV_LANI` is not a list of private IPv4 networks | Correct or remove the line, restart |
| `haaland durum`: `baslatma siniri doldu (5 dakikada 5'ten fazla baslatildi)` | More than 5 starts within 5 minutes (`systemctl restart` in a loop) | `sudo systemctl reset-failed haaland-ev.service && sudo systemctl start haaland-ev.service`; then find out why it was restarted so often |
| `haaland durum`: `HATA ile kapandi (exit-code, cikis kodu 2)` | Configuration problem; systemd does not retry code 2 | Read the log, fix, `sudo systemctl start haaland-ev.service` |
| Service exits right after a data file was edited on the box | The file was written by root or your own user; the service cannot read it | `sudo chown haaland:haaland FILE && sudo chmod 600 FILE`; next time push with `install -o haaland -g haaland -m 0600` |
| Docker: `docker compose ps` shows `Restarting` | Exit code 2 in a loop | `docker compose logs --tail 20 ev`, fix the cause, `docker compose up -d ev` |
| Docker: `Permission denied` under `ev/` | Container user does not own the checkout | Set `HAALAND_UID` and `HAALAND_GID` in `.env` to `id -u` and `id -g` |
| `./haaland baslat ev`: `ev/cihazlar.json bu klasorde yok` | The launcher refuses to start an empty server in the background | `data_files.py init`, or run `python -m ev.sunucu` in the foreground. Do not follow the message's hint to copy `ev/cihazlar.ornek.json` whole (SKILL.md stage 5) |
| `./haaland baslat ev`: `zaten calisiyor ... ikinci kopya baslatilmadi` | Another `ev.sunucu` process runs on this machine, possibly from another directory | `./haaland durum` shows its PID and directory; stop that one first |
| `./haaland durum`: `bu kopyadan degil, kodun baska bir kopyasindan calisiyor: <dir> (PID n)` | The running server belongs to another copy of the code on this machine | Work in that directory, or stop that server by its PID and start this copy |

## The server runs but cannot be reached

| Symptom | Cause | Fix |
|---|---|---|
| Works on the box, not from a phone | The server listens on `127.0.0.1` | Check `EV_HOST`; the log's first lines list the addresses it serves |
| Works on the box, not from a phone, and `EV_HOST` is `0.0.0.0` | Firewall on the box, or the phone is on a guest Wi-Fi or mobile data | `sudo ufw status`; allow the port from the home network; put the phone on the home Wi-Fi |
| Mac: phone cannot connect | macOS firewall prompt was denied | System Settings, Network, Firewall: allow incoming connections for Python |
| Browser shows `bu adla erisim kapali; IP adresiyle gir` (403) | The URL uses a DNS name with dots | Use the IP address, or a `name.local` name |
| Phone shows a short "no permission" page (403), JSON says `bu cihazın panele erişim izni yok` | Lock mode is on and the phone is not on the allow list | Add it: SKILL.md stage 7 |
| Phone was allowed and is a guest again | The phone's private Wi-Fi address rotated | Set it to "Fixed" for this network; remove the old entry and add the new MAC |
| Every device gets 403 `Ev ağında değilim; erişim kapalı` | The server believes it is on a foreign network (moved machine, replaced router) | Explained in the `adding-devices` skill (home network learning) |
| `haaland durum` warns `8757 numarali port henuz cevap vermiyor` although the server works | `EV_PORT` was changed; without sudo `durum` cannot read `/etc/haaland/ortam` and tests 8757 | `sudo /opt/haaland/app/haaland durum` prints the real port and address |
| `./haaland durum` (path C): `evdeki telefon/bilgisayardan: yok — sunucu yalniz 127.0.0.1'i dinliyor` | The server was started without `EV_HOST=0.0.0.0` | Expected for a local try. For phones, restart it as in SKILL.md stage 6 C, after the stage 4 question |
| Docker: `check_server.py` on the host reports `misafir` for `http://127.0.0.1:...`; with lock mode the box's own browser gets 403 | The container runs in a bridge network with a published port, so no request arrives from the server's own machine | Use host networking, or see [docker.md](docker.md), "Bridge network": do not use lock mode there |
| Docker: the log line `ev agi ...` names a `172.x` range, or the phone address in the log is not the box's | Bridge network, or Docker in a virtual machine | [docker.md](docker.md), "Home server" step 4 |
| The address changed and bookmarks broke | The router gave the box a new address | Ask the human to reserve the address in the router |

## After it runs

| Symptom | Cause | Fix |
|---|---|---|
| `check_server.py` prints `rooms: none`, `/odalar` returns `[]`, although `ev/odalar.json` lists rooms | That file only names rooms; a room is listed once a device is in it | Not a fault with an empty house. Add devices (`adding-devices`) |
| A room shows its id (`salon`) instead of its name, or the order is ignored | The key in `ev/odalar.json` is not the room id the devices use, or the entry is unusable | `data_files.py check` reports both; format in [settings.md](settings.md). No restart needed |
| `cat /opt/haaland/app/SURUM` prints `bilinmiyor (kaynak bir git kopyasi degil, ZIP indirmesi olabilir)` | The install was made from a copy without `.git` (ZIP download) | Harmless for running. Update by unpacking a new download and running `sudo kurulum/kur.sh` from it, or switch to a git clone (SKILL.md stage 1) and run `sudo kurulum/kur.sh` from the clone |
| `guncelle.sh --cek`: `bir git kopyasi degil; --cek kullanilamaz` | Same: the checkout is not a git clone | Same |
| Docker: `git pull` answers `not a git repository` | Same, on path B | [docker.md](docker.md), "Update, roll back, stop, remove": the route for a copy without `.git` |
| Sunset routines fire at the wrong time | `EV_KONUM` is still Istanbul, or the time zone is wrong | Set both ([settings.md](settings.md)) and restart |
| Timed routines never fire; `check_server.py` says `home network not learned yet` | The server has not yet verified enough devices to know its home network | Expected until devices are added; see `adding-devices` |
| `haaland kayit ev` prints `-- No entries --`, then `Kayit bos gorunuyor; bu kullanici servisin kaydini goremiyor olabilir. Sudo ile calistir: sudo ./haaland kayit ev` | Reading the journal needs sudo or the `systemd-journal` group | `sudo journalctl -u haaland-ev -n 50 --no-pager`, or `sudo /opt/haaland/app/haaland kayit ev` (the hint's `./haaland` is the launcher of the directory you are in) |
| `guncelle.sh`: `bu betik /opt/haaland/app icinden calistirildi` | Run from the installed copy | Run it from the checkout: `sudo ~/haaland/kurulum/guncelle.sh --cek` |
| `guncelle.sh --cek`: `kaydedilmemis degisiklik var` | Tracked files in the checkout were edited | `git -C ~/haaland status`. Edited by accident: restore them. Edited on purpose (a customised panel): do not discard them; commit on a local branch and update as the `customizing-the-panel` skill describes (`references/guardrails-and-tests.md`, "Keeping a customisation across updates") |
| After an update: `kurulu kopyada FARKLI oldugu icin korundu` | A data file in the checkout differs from the box copy; the box copy was kept | Usually nothing to do. To use the checkout's version, run the `install` command printed below that line |

## When nothing here fits

Collect, without secrets: the output of `check_server.py`, the last 50 log
lines, `cat /opt/haaland/app/SURUM` or `git log -1 --oneline`, the OS and
CPU (`uname -a`), and on Docker `docker compose version`. Remove MAC addresses and tokens before showing them to
anyone. Never include `ev/gizli.json` or `/etc/haaland/ortam`.
