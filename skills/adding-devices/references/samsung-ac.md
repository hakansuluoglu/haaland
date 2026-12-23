# Samsung air conditioner (local, port 8888)

Driver `samsung_klima`. Local HTTPS to the unit, no SmartThings. Only for
the 2016-2019 generation that listens on TCP port 8888. Pairing needs a
client certificate file that is not in the repository, and the human at
the unit with its remote.

This is the least proven pairing in the repository. Say so before you
start: it may not work on the human's unit, and nothing is lost when it
does not.

## Contents

- [Ask first](#ask-first)
- [Step 1: the certificate file](#step-1-the-certificate-file)
- [Step 2: pair at the unit](#step-2-pair-at-the-unit)
- [The record](#the-record)
- [Verify](#verify)
- [When it fails](#when-it-fails)
- [Limits](#limits)

## Ask first

- "Is the unit a Samsung room air conditioner from about 2016 to 2019?"
  Newer units have no local port 8888. If unsure, try; the tool reports
  that it cannot reach the unit.
- "What is its address?" From the router's device list. The scan does not
  find it.
- "Can you stand next to it with the remote, and is it plugged in but
  switched off right now?"
- "May I download a certificate file from a community repository? Every
  open-source integration for these units uses the same file. It contains
  a private key whose origin is not documented. It stays on this machine."
  Without a yes, stop here; `smartthings` is the alternative.

## Step 1: the certificate file

The unit refuses any client that does not present one specific
certificate, `ac14k_m.pem` (subject `CN=AC14K_M, O=Samsung Electronics`).
The repository does not ship it. `ev/README.md` ("Samsung klima", step 1)
names the source and the checksum. Put it in `ev/`, where `*.pem` is
git-ignored and kept across updates:

```
curl -fsSL -o ev/ac14k_m.pem https://raw.githubusercontent.com/SebuZet/samsungrac/master/custom_components/climate_ip/ac14k_m.pem
chmod 600 ev/ac14k_m.pem
shasum -a 256 ev/ac14k_m.pem
```

The last line must start with
`ed76180c12e41ead941ce23ded274cebd51f1147cc85933adedb89e3dc020da3`. On
Linux without `shasum` use `sha256sum`. A different checksum: do not use
the file; tell the human.

The authors of this skill did not download the file or compare the
checksum.

The driver's default location is `~/.config/ev/ac14k_m.pem` of the user
the server runs as. Keeping the file in `ev/` and naming it in the record
(`"sertifika": "ac14k_m.pem"`, relative to `ev/`) works the same on every
layout. On a Linux service install place it on the box:

```
sudo install -o haaland -g haaland -m 0600 ev/ac14k_m.pem /opt/haaland/app/ev/ac14k_m.pem
```

## Step 2: pair at the unit

The unit must be plugged in and **off**. The tool listens on TCP port
8889 of the server machine; the unit connects back to it. A firewall on
the server machine must let that in (macOS asks once: allow; with `ufw`:
`sudo ufw allow from 192.168.1.0/24 to any port 8889 proto tcp`, and
remove the rule afterwards).

```
yazilim/.venv/bin/python -m ev.arac.klima_esle --adres 192.168.1.70 --sertifika ev/ac14k_m.pem
```

Options: `--kimlik NAME` (id of the printed record, default `klima`; use
it for a second unit), `--sure SECONDS` (how long to wait, default 60),
`--token-adi NAME`.

This tool reads the keyboard once, so the human runs it in their own
terminal, or you agree on the timing.

| Line | Meaning | What the human does |
|---|---|---|
| `Klima fişte ama KAPALI olmalı. Açıksa şimdi kumandadan kapat ve 10 saniye bekle. … Hazırsan Enter'a bas:` | the unit must be plugged in but off; switch it off now if it is on and wait 10 seconds; (on macOS: allow incoming connections if asked); press Enter when ready | switches it off, presses Enter |
| `Klimaya eşleştirme isteği gönderiyorum (IP)...` | sending the pairing request | nothing |
| `ŞİMDİ kumandadan klimayı AÇ (açma/kapama tuşuna bir kez bas).` | NOW switch the unit on with the remote, one press of the power button | presses power on the remote |
| `60 saniye bekliyorum...` | waiting 60 seconds | |
| `Tamam, eşleşti. Token ev/gizli.json dosyasına kaydedildi` | paired, token stored | nothing |
| `İstersen klimayı şimdi kumandadan kapatabilirsin.` | you may switch the unit off again now | optional |

It writes `samsung_klima_token_<address with underscores>` to
`ev/gizli.json` (mode 600) and prints a draft record. The token is never
printed.

## The record

```json
"klima": {
  "ad": "Klima", "takma_adlar": [], "oda": "salon", "tur": "klima",
  "surucu": "samsung_klima", "adres": "192.168.1.70",
  "token_adi": "samsung_klima_token_192_168_1_70",
  "parmak_izi": "<value printed by the tool>",
  "sertifika": "ac14k_m.pem"
}
```

- Keep `token_adi` and `parmak_izi` exactly as printed. `parmak_izi` pins
  the unit's own certificate; the token is not sent to anything else.
- Add `sertifika` by hand when the file is not in the default location.
- Optional `acilis_modu`: the mode applied on `ac`, one of `sogutma`
  (cool), `isitma` (heat), `nem_alma` (dry), `fan`, `otomatik` (auto).

Running the tool again is harmless: with a valid token it does not touch
the unit and only prints the record.

## Verify

`/durum/klima` returns `acik`, `sicaklik` (room temperature),
`hedef_sicaklik` (target) and more. Compare the room temperature with the
unit's display. The mildest write is `sicaklik_ayarla` (set target) with
the target it already has; `mod` and `sicaklik_ayarla` do not switch the
unit on. `ac` starts the compressor: ask first.

The unit handles one connection at a time and dislikes frequent
questions; the server asks its health every 120 seconds. Do not poll it
in a loop.

## When it fails

The tool's own time-out text lists the causes in order (`En sık
nedenler`):

1. The unit was not off at the start. Switch it off, wait 10 seconds, run
   again.
2. The server machine blocked the incoming connection on port 8889.
3. The remote was not enough: run again and switch the unit on with the
   power button on the indoor unit itself.

If all three fail, this unit's firmware may not support local pairing.

Other messages:

- `Klimaya ulaşamadım` (could not reach the unit): wrong address, the
  unit is unplugged, or it has no port 8888.
- `Klima sertifikayı kabul etmedi` (the unit did not accept the
  certificate): wrong file. Check the checksum.
- A TLS handshake error on a newer operating system: the unit speaks TLS
  1.0. The driver relaxes the rules for its own connection only. Python's
  own `ssl` accepted those settings on one development machine (macOS,
  OpenSSL 3.5) against a fake unit; which operating system and OpenSSL
  the one real unit was reached from is not recorded.
- Server start says `Samsung klima eslestirilmemis (gizli.json'da
  samsung_klima_token_… yok)` (not paired): the record exists without its
  token. Pair, or remove the record.

## Limits

- Real hardware: state read, on and off, the temperature setting and
  option values on one unit, per the driver's header; cooling mode was
  not tried. The pairing tool itself is not recorded as run against a
  real unit: treat pairing as untested. See
  [drivers.md](drivers.md#samsung_klima).
- The unit's certificate cannot be verified against an authority; the
  pinned fingerprint replaces that.
- When the unit's address changes, repair finds it by `parmak_izi`. Give
  it a fixed address.
