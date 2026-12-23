# The user data files, field by field

All of these live next to each other (in `ev/` of the checkout, or in
`/opt/haaland/app/ev/` on a Linux service install) and are git-ignored.

## Contents

- [cihazlar.json: devices](#cihazlarjson-devices)
- [Naming for the panel and for voice](#naming-for-the-panel-and-for-voice)
- [odalar.json: rooms](#odalarjson-rooms)
- [gizli.json: secrets](#gizlijson-secrets)
- [What each pairing leaves behind](#what-each-pairing-leaves-behind)
- [ogrenilen.json: what the server learned](#ogrenilenjson-what-the-server-learned)
- [What needs a restart](#what-needs-a-restart)
- [Editing on a Linux service install](#editing-on-a-linux-service-install)

## cihazlar.json: devices

One JSON object. Each key is a device id, each value a record.

```json
{
  "salon_lamba": {
    "ad": "Salon lambası",
    "takma_adlar": ["lamba"],
    "oda": "salon",
    "tur": "isik",
    "surucu": "wiz",
    "adres": "192.168.1.50",
    "mac": "aa:bb:cc:dd:ee:ff",
    "simge": "lambader"
  }
}
```

The **device id** (`kimlik` in the code) is the key. Use lower-case ASCII
letters, digits and underscores. It appears in URLs (`/durum/salon_lamba`),
in routines and in secret key names (`miio_token_<id>`), so choose it once.

Fields every record may carry:

| Field | Required | Meaning |
|---|---|---|
| `ad` | yes | Display name. Shown in the panel, matched in voice commands. |
| `oda` | yes | Room id. One lower-case word. Devices with the same `oda` form a room. |
| `tur` | yes | Type. Decides the panel card and which voice sentences reach the device. See the list below. |
| `surucu` | yes | Driver name. An unknown name stops the server: `bilinmeyen surucu` (unknown driver). |
| `takma_adlar` | no | List of other names people say. Defaults to `[]`. |
| `adres` | local drivers | IPv4 address of the device (for `hue`: of the bridge). Cloud records have none. Write the IP address, not a host name. |
| `mac` | advised | MAC address (`aa:bb:cc:dd:ee:ff`; without separators also works). For `webos` a list. Used to find the device again when its address changes. |
| `model` | some drivers | Vendor model string, for example `zhimi.airp.meb1`. Also picks the panel icon for known models. |
| `ozel` | no | `true` hides the device from guests: it does not exist for a client that is not on the allow list. Must be a JSON boolean. Use it for cameras. |
| `kroki` | no | Id of this device's marker on the room's floor plan. Only meaningful once a plan exists; that is the `drawing-floor-plans` skill. |
| `simge` | no | Icon name, overriding the default for the type. See the list below. |
| `muzik` | no | `false` keeps a light out of the voice add-on's music mode (lights that follow the music). Lights only. |

Driver-specific fields (`hue_id`, `token_adi`, `st_id`, `baglanti`,
`ses_tavani` and so on) are listed per driver in [drivers.md](drivers.md).
Unknown extra fields are ignored, so a typo in an optional field name
fails silently: copy names from the tool's draft or from drivers.md.

`tur` values: `isik` (light), `klima` (air conditioner), `tv`, `soundbar`,
`supurge` (robot vacuum), `temizleyici` (air purifier), `kahve` (coffee
machine), `kamera` (camera), `priz` (smart plug), `diger` (other). The
server accepts any other word too; such a device gets the generic card,
and voice sentences by type do not reach it. The voice grammar has type
words for the first seven only.

`simge` values: `abajur`, `lambader`, `masalamba`, `iris`, `ampul` (light
shapes), `tv`, `soundbar`, `oyun` (game console), `klima`, `temizleyici`,
`temizleyici_kule`, `temizleyici_kompakt`, `supurge`, `kahve_makinesi`,
`kamera_ic`, `priz` (plug), `cihaz` (generic). An unknown value is
ignored.

What leaves the server: `GET /cihazlar` returns only `ad`, `oda`, `tur`,
`surucu`, `takma_adlar`, `simge`, `ozel` (only when true), the action
list `eylemler` and `panel` (how the panel draws the card). Addresses,
MACs, models and token names stay on the server.

Fields you never write by hand: `yeelight_id`, `cast_kimligi`,
`miio_kimligi`, `ag_mac`. The server learns them and keeps them in
`ogrenilen.json`.

`ev/cihazlar.ornek.json` shows one sample record per driver, with `DOLDUR`
("fill in") where a real value belongs. Read it for shape. Do not copy it
whole: the server refuses to start on it.

## Naming for the panel and for voice

- The built-in voice grammar (`ev/komut_ev.py`) is Turkish. It matches the
  device by `ad` or an alias, the room by the `oda` word, and Turkish verbs
  (`aç` on, `kapat` off, `kıs` dim), also in everyday forms ("kapatsana",
  "açar mısın"). English works only in a fixed set of whole-sentence
  patterns: with `lamp` as an alias, "turn off the lamp" and "lamp kapat"
  match, "turn off the lamp in the hall" does not. In those patterns the
  name must be a device's whole `ad` or alias.
- A room is matched when a spoken word starts with the `oda` value. This
  is why `oda` must be a single word: `yatak` matches "yataktaki" (in the
  bedroom); `yatak odasi` can never match.
- Two devices in one room should not share a name or alias; the offline
  checker warns about duplicates.
- Hue's pairing tool sets `oda` to the first word of the Hue room name in
  lower case. Correct it to your room ids.
- For a home that does not speak Turkish: keep `oda` a short ASCII word
  (`living`, `bedroom`, `kitchen`) and put the display name in
  `odalar.json`. The panel's own labels stay Turkish; changing them is the
  `customizing-the-panel` skill.

## odalar.json: rooms

Optional. Display name, order and icon per room. Rooms exist without it
(the panel then shows the raw `oda` value).

```json
{
  "salon": {"ad": "Living room", "sira": 1},
  "yatak": {"ad": "Bedroom", "sira": 2, "simge": "yatak"}
}
```

- The key is the room id: the `oda` value, lower-cased, with Turkish
  letters mapped to ASCII and every other character replaced by `_`. For a
  one-word ASCII `oda` the key equals the `oda` value. A key that matches
  no room is ignored.
- `ad`: name shown, up to 40 characters. `sira`: order, a whole number
  0-999, lowest first; rooms without it come last.
- `simge`: optional icon name from the panel's icon table. Without it the
  panel guesses from Turkish words in the room name, so set it for rooms
  named in another language: `yatak` (bed), `mutfak` (kitchen), `ev`
  (home, for a hall), `damla` (drop, for a bathroom), `masalamba` (desk
  lamp, for a study). An unknown name falls back to the generic icon.
- The file is read on every request. No restart.

Verify: `curl -s http://127.0.0.1:8757/odalar` shows each room with its
`ad` and the device ids in it.

## gizli.json: secrets

One flat JSON object, mode 600. Pairing tools create and update it. Create
it empty when none has run yet:

```
(umask 077; printf '{}\n' > ev/gizli.json)
```

| Key | Written by | Used by |
|---|---|---|
| `hue_anahtar` | `ev.arac.hue_esle` | `hue` |
| `webos_anahtar` | `ev.arac.webos_esle` | `webos` |
| `samsung_klima_token_<address>` | `ev.arac.klima_esle` | `samsung_klima`; dots of the address become underscores |
| `miio_token_<id>` | `ev.arac.xiaomi_token`, or `import_ha_backup.py --write-secrets` | `miio`, local `dreame`; the record's `token_adi` names the key |
| `xiaomi_oturum` | `ev.arac.xiaomi_token` | `xiaomi_kamera` |
| `dreame_oturum` | `ev.arac.dreame_giris`; the driver refreshes it | cloud `dreame` |
| `smartthings_token` | you, by hand | `smartthings` |
| `ntfy_konu` | you, by hand | optional phone notifications (an ntfy.sh topic name) |

Rules:

- Never copy `ev/gizli.ornek.json` over as it is. Its values are
  explanatory sentences. Several drivers accept any non-empty text as a
  secret, start normally and then fail at the device, or send that text to
  a vendor cloud.
- Never print the file. `check_home.py` prints key names only.
- Never type a made-up value to get the server to start. `check_home.py`
  marks such values as `REHEARSAL`; they belong in a rehearsal copy
  ([rehearsal.md](rehearsal.md)).
- A key that starts with `_` (such as `_not`, a note) is read by nothing.
- Every pairing tool writes the file with mode 600. `check_home.py` warns
  when the mode is wider (a hand edit, a copy): `chmod 600 ev/gizli.json`.
- `ev.arac.xiaomi_token` keeps the previous version under
  `ev/gizli-yedek/` (backup). That directory holds secrets too.
- Typing a secret by hand: edit the file in an editor. Do not pass the
  value through a shell command, where it would land in the shell history.

## What each pairing leaves behind

One row per brand: what the human does, and every secret or file that
exists afterwards. Stage 5 of the skill sends you here.

| Brand (`surucu`) | Who runs what | Secret in `ev/gizli.json` | Other files |
|---|---|---|---|
| WiZ, Yeelight, Cast | nobody; no pairing | none | none |
| Philips Hue (`hue`) | you run `ev.arac.hue_esle`, the human presses the bridge button | `hue_anahtar` | none |
| LG TV (`webos`) | you run `ev.arac.webos_esle IP`, the human accepts on the TV | `webos_anahtar` | none (the tool also writes the record `tv` into `ev/cihazlar.json`) |
| Samsung air conditioner (`samsung_klima`) | the human runs `ev.arac.klima_esle` and uses the remote | `samsung_klima_token_<address with underscores>` | the client certificate `ev/ac14k_m.pem`, downloaded before pairing (git-ignored) |
| Xiaomi purifier (`miio`), vacuum in Xiaomi Home (local `dreame`) | the human runs `ev.arac.xiaomi_token` and logs in | `miio_token_<id>` per device, `xiaomi_oturum` | `ev/gizli-yedek/` (previous versions of the secrets file); diagnostics without secrets in `~/.local/state/haaland/xiaomi_cihazlar.json` |
| Xiaomi camera (`xiaomi_kamera`) | the same login | `xiaomi_oturum` | the same diagnostics file, source of `did` and `bolge` |
| Dreame vacuum in Dreamehome (cloud `dreame`) | the human runs `ev.arac.dreame_giris` and logs in | `dreame_oturum` | diagnostics without secrets in `~/.local/state/haaland/dreame_tani.json` |
| Home Connect coffee machine (`homeconnect_yerel`) | the human downloads the profile on their own computer | none | `ev/kahve_profil.zip`: the key is inside, the file is the secret (git-ignored) |
| SmartThings (`smartthings`) | the human creates a token and types it into the file | `smartthings_token` | none |

The certificate, the profile zip and `ev/gizli-yedek/` are secrets like
`ev/gizli.json`: mode 600, never printed, never in git. The two
diagnostics files hold names, models and addresses, no secret; keep them
out of the chat all the same. The record fields that point at a secret
(`token_adi`, `sertifika`, `profil`) hold a name or a path, never the
value.

## ogrenilen.json: what the server learned

The server writes it; you do not. Per device: a new address found by
address repair and identities learned while the device was healthy
(`mac`, `ag_mac`, `yeelight_id`, `cast_kimligi`, `miio_kimligi`, and
`kopru_kimligi` or `parmak_izi` when the record has none or still says
`DOLDUR`). One extra entry, `_ev_agi`, holds the recognised home
gateways.

- It is laid over `cihazlar.json` at start. If you change `adres` in
  `cihazlar.json` by hand, the hand-written address wins and the learned
  one is dropped.
- Deleting the file is harmless: records fall back to `cihazlar.json`, and
  the home network must be learned again.
- Detail: [address-repair.md](address-repair.md).

## What needs a restart

| Change | Restart |
|---|---|
| `cihazlar.json` | yes |
| `gizli.json` | yes; except a refreshed `dreame_oturum` after re-running the login tool |
| `odalar.json` | no |
| `rutinler.json` edited by hand | yes; while the server runs, use `POST /rutinler` instead, a hand edit is overwritten by the next routine saved from the panel |
| `ogrenilen.json` | written by the running server |

## Editing on a Linux service install

The service reads `/opt/haaland/app/ev/*.json`. Those files belong to the
user `haaland` with mode 600. The checkout is only a workbench.

```
(umask 077; sudo cat /opt/haaland/app/ev/cihazlar.json > ev/cihazlar.json)   # pull
# edit ev/cihazlar.json in the checkout, then check it:
/opt/haaland/app/yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py
sudo install -o haaland -g haaland -m 0600 ev/cihazlar.json /opt/haaland/app/ev/cihazlar.json   # push
sudo systemctl restart haaland-ev.service
```

- **Always pull before editing.** `ev.arac.webos_esle` rewrites the box
  copy of `cihazlar.json`; pairing tools write `gizli.json`. Pushing a
  stale copy destroys that.
- Do not pull `gizli.json` unless you must type a secret by hand or
  import tokens from a Home Assistant backup. The pull and push commands
  are the same with `gizli.json` in place of `cihazlar.json`. Push it
  back right away and delete the checkout copy.
- `check_home.py` on the checkout checks the pulled device
  file against whatever `gizli.json` sits in the checkout. When that is
  not the box copy, "not paired" errors are false. For a true check run it
  as root against the box:
  `sudo /opt/haaland/app/yazilim/.venv/bin/python SKILL_DIR/scripts/check_home.py --repo /opt/haaland/app`.
  This form was not run on a real install by the authors of this skill.
- The first time a file does not exist on the box, create it in the
  checkout and run `sudo kurulum/kur.sh`; it places the file once. After
  that the box copy wins. `setting-up-haaland` describes this.
- Tools run as the service user: `sudo /opt/haaland/app/kurulum/arac.sh
  ev.arac.NAME`. Never run a tool with plain `sudo python`: files it
  writes would belong to root and the service could not read them.
