# When something goes wrong

Symptoms met while writing a driver, by the stage where they show up.
Messages in backticks are the code's own (Turkish) texts.

## Workspace and tests

| Symptom | Cause and fix |
|---|---|
| `fatal: not a git repository` at `git switch` | The checkout is a plain copy, not a clone. Skip the branch; the `git status` and `git diff` checks of stage 11 cannot run there. A contribution needs a clone. |
| `yazilim/.venv/bin/python: No such file or directory` | The checkout has no environment of its own. Create it (stage 1), or use the interpreter the human provided in place of `yazilim/.venv/bin/python` in every command. |
| `cannot find a Haaland checkout (no ev/surucu.py)` from `check_driver.py` | The script was started outside the checkout. `cd` to the checkout root, or pass `--repo PATH`. |
| The baseline suite fails in a tree you have not changed | It ran while files were being added (some tests list the tree's files), or packages are missing. Run it again in the foreground, with no edit until its last line. A single failure on a busy machine can also be timing: run the failed file alone before you suspect the tree. |
| `ImportError: cannot import name 'NAME' from 'ev.suruculer'` in stage 5 | Expected: the driver module does not exist yet. |
| `test_kayitli_her_surucunun_stratejisi_var_ya_da_bilerek_yok` fails | Stage 8: no decision recorded for the new module in `ev/tests/test_onarim_stratejiler.py`. |
| `test_ogrenilen_her_kimlik_alani_yeniden_baslatmada_kalir[NAME]` fails | Stage 8, variant 2: the strategy's `ALAN` is not in `OGRENILEN_ALANLAR` in `ev/kayit.py`. |
| A test copied from the plug template fails with `AttributeError: ... has no attribute '_istek'` | The driver's seam has another name or signature (a UDP driver has `_gonder(mesaj)`). Start from the template of the same transport; see "Transports and the network seam" in contract.md. |
| `test_listede_eksik_giris_yok` fails after a pairing tool was added | The new `python -m ev.arac.NAME_esle` is not in `GIRISLER` in `ev/tests/test_giris_noktalari.py` (stage 9). Once it is, `test_help_kullanim_yazip_sifirla_cikar[ev.arac.NAME_esle]` runs the tool with `--help` in an empty directory: it must exit 0, print `usage:` and write no file. Parse the options with `argparse` before any other step, as the template does. |
| `test_ornek_kayit_her_surucuyu_ve_turu_gosterir` fails | No record for the driver in `ev/cihazlar.ornek.json`. |
| `test_ornek_gizli_dosya_sir_tasimaz_araclari_anlatir` fails | The example record's `token_adi` prefix is not accepted yet (stage 9). |
| `test_ornek_kayitta_gercek_adres_ya_da_kimlik_yok` fails | The example record holds something that looks like an address, a MAC or a long hex id. Use `DOLDUR`, or leave a learned identity field out. |
| `test_disariya_acik_eylemler_tam_bu_kadar` fails in your own test file | The driver has a public method the test does not list: a helper without an underscore, or an action you added. Rename the helper, or add the action to the list. |

## Trial server

| Symptom | Cause and fix |
|---|---|
| `OSError: ... Address already in use` at start | Another server has the port. Choose another `EV_PORT`; do not stop the other server. |
| The log of a background server is empty | Output is buffered when it is not a terminal. Add `PYTHONUNBUFFERED=1`. |
| Server exits with code 2: `bilinmeyen surucu: X` | The record's `surucu` value does not match any `@kaydet` name. |
| Server exits with code 2: `... gizli.json'da ... yok` | The secret is missing. Pair first, then start. |
| An action answers 404 `bilinmeyen eylem` though the method exists | The name starts with `_`, or the attribute is not callable. |
| 502 `<action>: sürücü iç hatası (anahtar ...)` | A `KeyError` escaped from inside the action: a dict lookup on an answer that lacks the key. Use `.get()` or raise a readable error. |
| 400 `'<action>' bir değer ister` | The caller sent no value to an action that needs one. |
| 502 `... takes 1 positional argument but 2 were given` | The caller sent a value to an action that takes none. |
| 502 `... Connection refused` in a rehearsal | The fake is not running, or the record's `port` is not the one it printed, or the driver ignores the record's `port`. |
| 502 `timed out` | Nothing answered within the driver's timeout: a UDP device that is off or at another address, a fake that does not answer this message, or a firewall. |
| `GET /durum` still shows the old state right after the device was unplugged | The status is cached for half the poll interval (4 s). Ask again, or send an action first: an action clears the cache. |
| The light sheet shows a colour palette for a bulb without colour | The driver defines `renk`. Delete the method when no device of the driver has colour; see "The light contract" in contract.md. |
| 503 on every action of a local device | The server decided it is not on the home network. On a trial server: the machine has no network connection at all, or an `ev/ogrenilen.json` from another network sits next to the trial registry. In the running install: see `adding-devices` (teach the home network). |
| The panel draws a text box where a slider was meant | No `EYLEM_BILGI` entry for the action. |

## Address repair

| Symptom | Cause and fix |
|---|---|
| `/saglik` shows `yanlis_cihaz` (wrong device) for a device that works | The record's identity field holds a wrong value (another device's id or MAC). Remove the field; the server learns the real one. The placeholder `DOLDUR` does not cause this. |
| `onarim: <id> icin ogrenilen yazilamadi (ValueError: ogrenilemeyen alan: ...)` on the server's error output | The strategy's `ALAN` is not in `OGRENILEN_ALANLAR` in `ev/kayit.py`. |
| The device stays `kopuk` after its address changed | No strategy for the driver; or the identity was never learned (the home network was not recognised while the device was healthy); or the device moved outside the server's /24 network; or the strategy has neither `tara()` nor `kapi()` and the operating system's neighbour table has no entry with the device's MAC. See "How a moved device is found" in address-repair.md. |
| Address repair does nothing in a rehearsal | Expected: a loopback record is never probed, and a trial server runs with `EV_ONARIM=0`. Use the engine test in address-repair.md. |
