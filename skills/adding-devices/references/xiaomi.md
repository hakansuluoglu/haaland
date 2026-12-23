# Xiaomi: air purifier, camera, and vacuums registered in Xiaomi Home

Drivers `miio` (air purifiers), `xiaomi_kamera` (one camera model) and
the local path of `dreame` (vacuums registered in the Xiaomi Home app).
All three need one login to the human's Xiaomi account with
`ev.arac.xiaomi_token`.

## Contents

- [Why a login is needed](#why-a-login-is-needed)
- [Ask first](#ask-first)
- [Run the token tool](#run-the-token-tool)
- [What the tool writes](#what-the-tool-writes)
- [Air purifier record](#air-purifier-record)
- [Camera](#camera)
- [Verify](#verify)
- [When it fails](#when-it-fails)
- [Limits](#limits)

## Why a login is needed

A Xiaomi device accepts local commands only when they are encrypted with
a 32-character token that belongs to that device. The Xiaomi Home app
does not show it. The only way to get it is to log in to the account once
and read the device list from Xiaomi's servers.

What that means for the human, say it plainly:

- Their Xiaomi e-mail and password are typed into the tool, in their own
  terminal. The password goes to Xiaomi's login server only. It is not
  stored, not printed and cannot be passed on the command line.
- The tool keeps the login session in `ev/gizli.json` (`xiaomi_oturum`)
  so the next run asks for no password. The camera driver uses that
  session all the time. Purifiers work without it afterwards.
- After this one login, purifiers are controlled on the local network
  with no cloud.

If a Home Assistant backup with the Xiaomi Miio integration exists, the
tokens are already in it and no login is needed for purifiers: see
[discovery.md](discovery.md#home-assistant-backup).

## Ask first

- "May I have you log in to your Xiaomi account once, in a terminal on
  the server machine? I will not see the password."
- "How do you get a terminal on the server machine?" The tool must run
  where Haaland runs, typed by the human. On a laptop that is the
  Terminal program. On a box without a screen it is an SSH session from
  another computer (`ssh USER@BOX`), or a keyboard and screen plugged in.
  A phone alone is not enough. Book a time when they sit at that
  keyboard and can read their e-mail or SMS.
- "Did you create the account with Google or Apple sign-in?" Then there
  may be no password: use the link login below.
- "Can you receive e-mail or SMS for that account right now?" Xiaomi
  usually asks for a code.

## Run the token tool

The tool refuses to start without a real terminal (exit code 2,
`Bu aracı kendi terminal pencerende çalıştırmalısın`). You cannot run it
for the human. Give them the exact command for their layout and wait:

```
yazilim/.venv/bin/python -m ev.arac.xiaomi_token
```

Layout A: `sudo /opt/haaland/app/kurulum/arac.sh ev.arac.xiaomi_token`.
Layout B: `docker compose run --rm ev python -m ev.arac.xiaomi_token`.
Neither form was tried with this interactive tool by the authors of
this skill.

What the human sees and does:

| Prompt | Meaning | Action |
|---|---|---|
| `Xiaomi hesabının e-postası (ya da telefon / hesap numarası):` | account e-mail, phone or account number | types it |
| `Şifre (yazarken ekranda görünmez; yaz ve Enter'a bas):` | password, hidden while typing | types it, Enter |
| a picture opens, the tool asks for the text in it | captcha | types the letters |
| `Xiaomi ek doğrulama istiyor: …` | Xiaomi wants a code sent by e-mail or SMS | types the code |
| a numbered device list: name, model, address | | checks it |
| `Hangi cihazların token'ı kaydedilsin? [Enter = …]` | which devices' tokens to store | Enter takes every model that has a driver; or numbers like `1,2` |
| `'NAME' hangi odada? [Enter = …]` | which room is it in | one word, or Enter for the suggestion |
| `Tamam. N cihazın token'ı ev/gizli.json dosyasına kaydedildi` | done, N tokens stored | |

Then the tool prints the records to paste (`Şimdi aşağıdaki kaydı
ev/cihazlar.json dosyasına ekle`). Ask the human to send you that last
block. It contains no secret: names, models, addresses and key names.

Variants:

- `--baglanti` (link): no password is asked. The tool prints a link, and
  where Xiaomi offers one the address of a QR code. The human opens the
  link in a browser on any computer and signs in on Xiaomi's own page, or
  scans the code with the Xiaomi Home app. Use it when the password login
  fails or the account has no password.
- **Over SSH** (a box without a screen) the captcha picture cannot be
  shown: the tool saves it to a temporary file and tries to open it. Use
  `--baglanti` there from the start.
- `--bolge de` (region): look at one regional server only. Choices: `de`,
  `sg`, `ru`, `us`, `tw`, `i2`, `in`, `cn`. Without it all are tried.

**Do not run it again and again.** Xiaomi sends only a few verification
codes a day. When a run fails, read the message, change one thing, and
tell the human how many tries are left before you ask for another.

## What the tool writes

- `miio_token_<id>` per chosen device, and `xiaomi_oturum`, in
  `ev/gizli.json` (mode 600). The previous version of the file is kept
  under `ev/gizli-yedek/` (git-ignored; secrets, do not print).
- A diagnostics file without secrets:
  `~/.local/state/haaland/xiaomi_cihazlar.json` (layout A:
  `/var/lib/haaland/.local/state/haaland/xiaomi_cihazlar.json`). Per
  device: name, model, address, MAC, `did`, `bolge`, room, online or not.
  It is the source for the camera's `did` and `bolge`.
- Nothing in `cihazlar.json`.

## Air purifier record

As printed by the tool; the id is `temizleyici_<room>`:

```json
"temizleyici_salon": {
  "ad": "Hava temizleyici", "takma_adlar": [], "oda": "salon",
  "tur": "temizleyici", "surucu": "miio",
  "adres": "192.168.1.80", "model": "zhimi.airp.meb1",
  "token_adi": "miio_token_temizleyici_salon"
}
```

Order matters: the token must be in `gizli.json` before the record goes
into `cihazlar.json`, or the server stops at start with
`ev/gizli.json'da miio_token_… gerekli` (required).

A model outside the driver's table is listed but gets no record. The
server would refuse it (`modeli tabloda yok`, model not in the table).
That is a job for `writing-device-drivers`: a new model is one table row.

A vacuum that appears in this list is registered in Xiaomi Home; the tool
prints a `supurge` record for it when its model is known. See
[dreame.md](dreame.md).

## Camera

Only `chuangmi.camera.061a03` is in the driver's table. The tool does not
print a camera record. Write it by hand; take `adres`, `did` and `bolge`
from the diagnostics file:

```json
"kamera_salon": {
  "ad": "Salon kamerası", "takma_adlar": ["kamera"],
  "oda": "salon", "tur": "kamera",
  "surucu": "xiaomi_kamera", "ozel": true,
  "adres": "192.168.1.81", "model": "chuangmi.camera.061a03",
  "did": "<device number>", "bolge": "de"
}
```

- `"ozel": true` is not optional in practice. Without it every guest on
  the home network finds the camera in the device list, reads its settings and can call
  every camera action: sleep, night vision, status light, motion
  detection. The server warns at start.
- Without `did` and `bolge` the server still starts; settings then answer
  `kameranın kaydında did ve bolge yok` (the camera's record has no did
  and bolge).
- Settings (on, off, night vision, indicator light, motion detection) go
  through the Xiaomi cloud: the camera needs the internet and the stored
  session.
- Video needs two programs the installer does not install: `go2rtc`
  (looked for under `~/.local/opt/go2rtc/`, or the path in `EV_GO2RTC`)
  and `ffmpeg` (on `PATH`, or `EV_FFMPEG`). Without them only video is
  missing: `GET /kamera` answers `durum: "kurulmamis"` (not set up) with
  the reason. Installing them is outside this skill; `ev/README.md`
  ("Kamera") has the details.
- One camera per home.

Ask before any camera action. Switching a camera on or off, or its
indicator light, is visible to the people in the room.

## Verify

Purifier: `/durum/ID` returns `acik`, `hava_kalitesi` (PM2.5), `mod`,
filter life, temperature and humidity where the model measures them.
Compare PM2.5 with the device's display. Mild write: `ekran` (display)
or `uyari_sesi` (beep) set to the value it already has; `ac` starts the
fan, which is audible but harmless: ask.

Camera: `/durum/ID` reads from the cloud. Do not test by switching it.

## When it fails

- `Xiaomi e-posta ya da şifreyi kabul etmedi` (Xiaomi did not accept the
  e-mail or password): typing error, or an account created with Google or
  Apple. Use `--baglanti`.
- The code never arrives: the daily limit is reached. Wait until the next
  day; do not retry.
- The device list is empty: the devices are on another regional server,
  or in another account (a family member's). Ask whose phone has the
  device in Xiaomi Home.
- The device is listed without an address: it is offline. Plug it in.
- The panel shows "token may be wrong" for a purifier: the device was
  removed and added again in Xiaomi Home, which changes the token. Run
  the tool again; with the stored session no password is asked.
- `Kayıtlı giriş artık geçmiyor; yeniden giriş gerekiyor.` (the stored
  login no longer works): the session expired. The human logs in again.

## Limits

- The tool's own header says it was not run against a real account. The
  login flow follows two open-source projects. Expect surprises and read
  the tool's messages; they are written for the human.
- Purifier driver: run against a real `zhimi.airp.meb1` only.
- The tool talks only to `https` addresses under `xiaomi.com` and
  `mi.com`.
