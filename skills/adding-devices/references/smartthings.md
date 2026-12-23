# Samsung SmartThings (cloud)

Driver `smartthings`. Commands go through Samsung's cloud with a personal
access token. Use it only when no local driver fits: for an LG TV use
`webos`, for a 2016-2019 Samsung air conditioner try `samsung_klima`
first, for a soundbar's volume use `cast`.

## The limit that decides

The repository's README states that SmartThings personal access tokens
now expire after 24 hours. A token typed today stops working tomorrow,
and the driver has no way to renew it. Tell the human before they spend
time on it: this driver is good for a trial, not for daily use.

## Ask first

- "May I use your SmartThings account through a token you create? Every
  command will go through Samsung's servers, and the token gives control
  of all your SmartThings devices."

## Set up

1. The human creates a token at `https://account.smartthings.com/tokens`.
   The README names the page and no scopes; the driver lists, reads and
   controls devices, so the token must allow that.
2. They put it into `ev/gizli.json` themselves, in an editor, as the
   value of `smartthings_token`. Not through the chat, not on a command
   line. The file keeps mode 600.
3. List the devices (this is a cloud call with that token):

```
yazilim/.venv/bin/python -m ev.arac.kesfet --smartthings
```

   It prints `st_id  name` per device.

A value with a space in it, such as the explanatory sentence from
`gizli.ornek.json`, is refused before anything is sent: the tool and the
driver answer `ev/gizli.json'daki smartthings_token gecerli bicimde
degil` (the token is not in a valid form), and `check_home.py` reports
it as an error.

## The record

```json
"klima": {
  "ad": "Klima", "takma_adlar": [], "oda": "salon",
  "tur": "klima", "surucu": "smartthings",
  "st_id": "<id from the list>"
}
```

No `adres`. Actions: `ac`, `kapat`, `ses`, `ses_kis`, `ses_yukselt`,
`sicaklik_ayarla`, `durum`. Which of them a given device honours depends
on the device.

## Verify

`/durum/ID`, then one mild action with consent. The server asks a cloud
device's health every 300 seconds.

## When it fails

- Server start says `ev/gizli.json'da smartthings_token gerekli`
  (required): a `smartthings` record exists without the token.
- `smartthings_token gecerli bicimde degil` on a state read or action:
  the value has a space or is not plain text. The human types the real
  token.
- An HTTP error code in the error text (401 or 403) most likely means
  the token expired or lacks a permission. Not observed by the authors.
- A TV that is off drops off the network; `ac` may not work.
- Address repair does not apply: there is no address.
