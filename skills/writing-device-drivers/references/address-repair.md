# Address repair: surviving an IP change

Routers hand out new addresses after a restart. `ev/onarim.py` finds a moved
device on the network **by its identity** and points the record at the new
address. It never guesses from the type, the name or the brand. A driver takes
part by registering a strategy. Without one the device still works and is
health-checked, but after an IP change it stays `kopuk` (disconnected) until
somebody edits `ev/cihazlar.json`.

Skip this file for a cloud driver (a record without `adres`).

## Contents

- [What the engine needs from a brand](#what-the-engine-needs-from-a-brand)
- [How a moved device is found](#how-a-moved-device-is-found)
- [Pick the identity](#pick-the-identity)
- [Step 1: the probe](#step-1-the-probe)
- [Step 2: the strategy](#step-2-the-strategy)
- [Placeholders and the example record](#placeholders-and-the-example-record)
- [Tests](#tests)
- [Rehearsal: the strategy inside the real engine](#rehearsal-the-strategy-inside-the-real-engine)
- [Limits](#limits)

## What the engine needs from a brand

A subclass of `onarim.Strateji`, registered in `onarim.STRATEJILER` under the
driver name.

| Member | Meaning |
|---|---|
| `yokla(cihaz, adres, ag)` | "Does a device of this brand answer at `adres`, and who is it?" Returns `(answers: bool, identity or None)`. Read-only. Must not send a token or key. |
| `ALAN` | The registry field that stores the protocol identity, or `None` when the only identity is the MAC address. |
| `sade(deger)` / `yaz(kimlik)` | Normalise an identity for comparison / format it for the record. The base `sade` strips and lower-cases a non-empty string and returns `None` for anything else, also for the placeholder `DOLDUR`; the base `yaz` writes that form unchanged. |
| `kayitli(cihaz)` | Inherited: `sade` of the record's `ALAN` field. The identity the engine expects. |
| `ETIKET` | Human-readable Turkish name of the identity (shown by `python -m ev.arac.onar`). |
| `SESSIZ = True` | For a driver whose `saglik()` returns `surucu.KAPALI` instead of raising when the device does not answer (a TV that is switched off; see contract.md). Then the address is probed on every round and "no answer" is reported as `kapali` (off), not as a fault. |
| `tara()` | Optional cheap brand discovery (one broadcast) returning `[(adres, identity or None)]`. |
| `kapi(cihaz)` | Optional TCP port to look for across the subnet when there is no other discovery. |

How a candidate address is accepted: the device must answer there in its own
protocol, and either the protocol identity equals the recorded one, or (when
no protocol identity is known) the MAC in the operating system's neighbour
table equals a MAC in the record (`mac`, or `ag_mac` learned earlier). Exactly
one candidate must match. After the switch the driver's `saglik()` must pass
at the new address, otherwise the address is put back.

## How a moved device is found

The engine only calls `yokla` on candidate addresses. It gets candidates
from three sources. The first two are always tried; the third only when
they confirmed nothing:

1. `tara()`, the brand's own discovery, if the strategy has it.
2. Addresses that carry one of the record's MAC addresses in the operating
   system's neighbour table (`arp` / `ip neigh`). The MAC is `mac` from the
   record or `ag_mac`. The engine learns `ag_mac` by itself, together with
   the protocol identity, the first time it sees the device healthy.
3. If that found nothing and there is something to look for (a known MAC,
   or a port from `kapi()`): one gentle sweep of the server's /24 (one
   small UDP datagram per address, so that devices show up in the
   neighbour table), then source 2 again; then, if `kapi()` names a TCP
   port and a protocol identity is recorded, every address with that port
   open.

What follows for a strategy that has only `yokla` (the variants below):

- The device is found through its MAC in the neighbour table. Nothing more
  is needed on a normal install. Run in an engine test: learned at its
  address, moved, found after the sweep.
- Where the neighbour table cannot be read (no `arp` or `ip` command and no
  `/proc/net/arp`), or the MAC was never learned, a moved device is not
  found: the result is `kopuk` with "ağda da bulunamadı" (not found on the
  network either). Also run in an engine test.
- To not depend on the table: give a TCP device `kapi()` (returns its
  port), and give a device whose protocol has a broadcast discovery a
  `tara()`. `kapi()` cannot help a UDP-only device. `WizStrateji.tara` with
  `kesfet.wiz_tara` is the UDP model, `SamsungKlimaStrateji.kapi` the TCP
  one.

## Pick the identity

| The device, asked without credentials | Variant | `ALAN` |
|---|---|---|
| reports its own MAC address | 1 | `"mac"` |
| reports another stable id (serial number, device id, UUID) | 2 | a new field, `"<driver>_kimligi"` |
| reports nothing usable, but has an open TCP port | 3 | `None` |

In variants 1 and 2 the human types nothing: the engine learns the identity
once, while the device is healthy at its recorded address and the home
network is recognised, and saves it in `ev/ogrenilen.json` (learned values,
git-ignored). In variant 3 the identity is the MAC in the operating system's
neighbour table; the human may put it in the record (`"mac": "..."`), or the
engine learns it as `ag_mac` the same way.

Ask the human for the MAC only if the vendor app or the router shows it. Do
not sweep the network to find it.

## Step 1: the probe

Variants 1 and 2 need a probe: a function in `ev/arac/kesfet.py`, next to
the other brands' probes, that asks one address "are you this brand, and who
are you". Its network function is injectable (`sor`), so tests need no
socket. It returns the identity, `""` when the device answers but reports
none, and `None` when nothing answers or it is another kind of device.
Variant 3 has no probe.

The probe asks the brand's default port. It does not read the record's
`port` field; most existing probes do the same.

**HTTP.** For the template plug (`GET /info` answers
`{"type": "ornek-priz", "mac": "..."}` without a token):

```python
def ornek_priz_yokla(adres, sor=None):
    """Adresteki cihaz ornek priz mi? Evetse bildirdigi MAC (bildirmediyse
    ""), yanit yoksa / priz degilse None. Yalniz okur, token gondermez."""
    sor = sor or _ornek_priz_http
    try:
        yanit = sor(adres, "/info")
    except (OSError, ValueError):
        return None
    if not isinstance(yanit, dict) or yanit.get("type") != "ornek-priz":
        return None
    mac = yanit.get("mac")
    return mac if isinstance(mac, str) else ""


def _ornek_priz_http(adres, yol):
    import urllib.request
    with urllib.request.urlopen("http://%s%s" % (adres, yol),
                                timeout=TEKIL_BEKLEME_SN) as yanit:
        return json.loads(yanit.read().decode("utf-8"))
```

**UDP.** `kesfet.py` already has the network function:
`_udp_tekil(adres, kapi, veri)` sends one datagram to one address and
returns the answer's bytes, or `None` when none comes within
`TEKIL_BEKLEME_SN` (2 s). It accepts an answer from that address only. So
the injected function of a UDP probe takes `(adres, kapi, veri)`, not
`(adres, yol)`. For the template bulb (`{"cmd": "info"}` answers
`{"type": "ornek-ampul", "id": "..."}`, port 30977); `wiz_yokla` and
`miio_yokla` are the real models:

```python
def ornek_ampul_yokla(adres, sor=None):
    """Adresteki cihaz ornek ampul mu? Evetse bildirdigi kimlik
    (bildirmediyse ""), yanit yoksa / ampul degilse None. Yalniz okur."""
    sor = sor or _udp_tekil
    ham = sor(adres, 30977, json.dumps({"cmd": "info"}).encode("utf-8"))
    if not ham:
        return None
    try:
        yanit = json.loads(ham.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(yanit, dict) or yanit.get("type") != "ornek-ampul":
        return None
    kimlik = yanit.get("id")
    return kimlik if isinstance(kimlik, str) else ""
```

A device that reports its id in the ordinary status answer needs no extra
message: probe with the status request (`wiz_yokla` sends `getPilot`).

## Step 2: the strategy

The strategy class goes into `ev/onarim.py`, before the `STRATEJILER`
table, and gets one line in that table:

```python
STRATEJILER = {
    ...
    "ornek_priz": OrnekPrizStrateji(),
}
```

### Variant 1: the device reports its MAC

```python
class OrnekPrizStrateji(Strateji):
    ALAN = "mac"

    def sade(self, deger):
        return ag_.mac_sade(deger)

    def yaz(self, kimlik):
        return ag_.mac_yaz(kimlik)

    def yokla(self, cihaz, adres, ag):
        mac = kesfet.ornek_priz_yokla(adres)
        return mac is not None, self.sade(mac)
```

### Variant 2: the device reports another id

Use this when the identity is a serial number, a device id or any other
string that is not a MAC. `YeelightStrateji` and `MiioStrateji` are the real
models. Two edits.

1. The strategy names a new registry field. Call it `<driver>_kimligi`
   (`kimlik` = identity). The inherited `sade` and `yaz` are enough for an
   opaque string:

   ```python
   class OrnekAmpulStrateji(Strateji):
       ALAN = "ornek_ampul_kimligi"    # registry field that stores the id
       ETIKET = "ampul kimliği"        # shown by python -m ev.arac.onar

       def yokla(self, cihaz, adres, ag):
           kimlik = kesfet.ornek_ampul_yokla(adres)
           return kimlik is not None, self.sade(kimlik)
   ```

   Override `sade` only when two spellings of one id differ in more than
   case and surrounding spaces (`HueStrateji` also removes colons). An
   override must still return `None` for the placeholder: start it with
   `if kayit.yer_tutucu_mu(deger): return None`.

2. The field name is appended to the allow-list `OGRENILEN_ALANLAR` in
   `ev/kayit.py`:

   ```python
   OGRENILEN_ALANLAR = ("mac", "ag_mac", ..., "ornek_ampul_kimligi")
   ```

   Only fields in this tuple may be written to `ev/ogrenilen.json` and
   applied from it at the next start. Without the entry the pinned test
   `test_ogrenilen_her_kimlik_alani_yeniden_baslatmada_kalir[<driver>]`
   fails; on a running server the id would be learned in memory only, with
   `onarim: <id> icin ogrenilen yazilamadi (ValueError: ogrenilemeyen alan:
   ornek_ampul_kimligi)` on its error output, and be gone after a restart.

### Variant 3: MAC only

```python
class OrnekPrizStrateji(Strateji):
    """Protocol identity cannot be read without the token: MAC only."""

    def yokla(self, cihaz, adres, ag):
        try:
            kapi = int(cihaz.get("port", ornek_priz.PORT))
        except (TypeError, ValueError):
            kapi = ornek_priz.PORT
        return ag.kapi_acik(adres, kapi), None
```

`ag.kapi_acik` opens and closes one TCP connection and sends no data, so
this variant is for TCP devices. `ev/onarim.py` imports `kesfet`,
`samsung_klima` and `yeelight`; add the import of your driver module
(`from ev.suruculer import ornek_priz`) if the strategy uses its constants.

## Placeholders and the example record

- An identity field the server learns (the new field of variant 2) is left
  out of the record in `ev/cihazlar.ornek.json` and of the human's record.
  The Yeelight records in the example file show this: `adres` only.
- The placeholder `DOLDUR` (fill in) is never read as an identity: every
  strategy's `sade` returns `None` for it, and a learned value replaces it.
  So `"mac": "DOLDUR"` in the example record of a variant 1 or 3 driver is
  right (the human may fill it in), and a `DOLDUR` left in any identity
  field does no harm.
- A pairing tool that already talks to the device may print the real id
  into its draft record. Then the field is filled from the first start.

## Tests

Probe and strategy are tested with injected fakes, like
`ev/tests/test_kesfet_kimlik.py` and `ev/tests/test_onarim_stratejiler.py`.
Append them to `ev/tests/test_<driver>.py`.

HTTP probe and the variant 1 strategy (the template plug):

```python
def test_yokla_mac_dondurur_token_gondermez():
    from ev.arac import kesfet
    cagrilar = []

    def sor(adres, yol):
        cagrilar.append((adres, yol))
        return {"type": "ornek-priz", "mac": "00:00:5E:00:53:0A"}

    assert kesfet.ornek_priz_yokla("192.0.2.10", sor) == "00:00:5E:00:53:0A"
    assert cagrilar == [("192.0.2.10", "/info")]


@pytest.mark.parametrize("yanit", [None, [], {"type": "router"}, "x"])
def test_yokla_baska_cihaz_none(yanit):
    from ev.arac import kesfet
    assert kesfet.ornek_priz_yokla("192.0.2.10", lambda a, y: yanit) is None


def test_strateji_kimlik_mac(monkeypatch):
    from ev import onarim
    from ev.arac import kesfet
    s = onarim.STRATEJILER["ornek_priz"]
    assert s.kayitli({"mac": "00:00:5E:00:53:0A"}) == "00005e00530a"
    assert s.kayitli({"mac": "DOLDUR"}) is None
    monkeypatch.setattr(kesfet, "ornek_priz_yokla",
                        lambda adres: "00:00:5e:00:53:0a")
    assert s.yokla({}, "192.0.2.10", None) == (True, "00005e00530a")
    monkeypatch.setattr(kesfet, "ornek_priz_yokla", lambda adres: None)
    assert s.yokla({}, "192.0.2.10", None) == (False, None)
```

UDP probe and the variant 2 strategy (the template bulb; the test file
already imports `json` and `pytest`):

```python
def test_yokla_kimlik_dondurur_yalniz_bilgi_sorar():
    from ev.arac import kesfet
    cagrilar = []

    def sor(adres, kapi, veri):
        cagrilar.append((adres, kapi, json.loads(veri.decode("utf-8"))))
        return b'{"type": "ornek-ampul", "id": "AB12CD"}'

    assert kesfet.ornek_ampul_yokla("192.0.2.20", sor) == "AB12CD"
    assert cagrilar == [("192.0.2.20", 30977, {"cmd": "info"})]


@pytest.mark.parametrize("ham, beklenen", [
    (None, None), (b"", None), (b"\xff", None), (b"[]", None),
    (b'{"type": "router"}', None), (b'{"type": "ornek-ampul"}', "")])
def test_yokla_baska_cihaz_none_kimliksiz_bos(ham, beklenen):
    from ev.arac import kesfet
    assert kesfet.ornek_ampul_yokla(
        "192.0.2.20", lambda a, k, v: ham) == beklenen


def test_strateji_kimlik_ogrenilen_alan(monkeypatch):
    from ev import kayit, onarim
    from ev.arac import kesfet
    s = onarim.STRATEJILER["ornek_ampul"]
    assert s.ALAN == "ornek_ampul_kimligi"
    assert s.ALAN in kayit.OGRENILEN_ALANLAR    # else it is never saved
    assert s.kayitli({"ornek_ampul_kimligi": " AB12CD "}) == "ab12cd"
    assert s.kayitli({"ornek_ampul_kimligi": "DOLDUR"}) is None
    assert s.kayitli({}) is None
    monkeypatch.setattr(kesfet, "ornek_ampul_yokla", lambda adres: "AB12CD")
    assert s.yokla({}, "192.0.2.20", None) == (True, "ab12cd")
    monkeypatch.setattr(kesfet, "ornek_ampul_yokla", lambda adres: "")
    assert s.yokla({}, "192.0.2.20", None) == (True, None)
    monkeypatch.setattr(kesfet, "ornek_ampul_yokla", lambda adres: None)
    assert s.yokla({}, "192.0.2.20", None) == (False, None)
```

Variant 3 has no probe; test `yokla` with an object that has `kapi_acik`
(`SahteAg` in `ev/tests/test_onarim_stratejiler.py`).

Three existing tests in `ev/tests/test_onarim_stratejiler.py` pin every
driver:

| Test | Fails when | Fix |
|---|---|---|
| `test_kayitli_her_surucunun_stratejisi_var_ya_da_bilerek_yok` | a new module appears in `ev/suruculer` | Add the module name to the set `yerel` there when you registered a strategy, or to the second set (modules without one: cloud drivers and helper modules) when you did not. |
| `test_ogrenilen_her_kimlik_alani_yeniden_baslatmada_kalir[<driver>]` | the strategy's `ALAN` is not in `OGRENILEN_ALANLAR` | Variant 2, edit 2. |
| `test_ornek_kayittaki_yer_tutucu_hicbir_markada_kimlik_degil[<driver>-...]` | an overridden `sade` accepts `DOLDUR` | Return `None` for `kayit.yer_tutucu_mu(deger)`. |

## Rehearsal: the strategy inside the real engine

Address repair cannot be rehearsed against a loopback fake. The engine
probes only addresses inside the server's /24, so a record with
`"adres": "127.0.0.1"` is never probed and nothing is learned for it, and a
trial server runs with `EV_ONARIM=0` anyway. What runs without hardware is
the real engine (`onarim.Onarici`) with the brand's real strategy on a fake
network. The engine's own behaviour (search order, learning, rollback) is
covered by `ev/tests/test_onarim.py` with a fake brand; this one test shows
that your strategy fits into it. Append it to `ev/tests/test_<driver>.py`
(here for the template bulb; `CIHAZ` is the record of that test file):

```python
def test_onarim_tasinan_cihazi_kimliginden_bulur(monkeypatch):
    """The real engine with this brand's real strategy, on a fake network:
    the device is learned at its address, moves, and the record follows."""
    from ev import ag as ag_, onarim
    from ev.arac import kesfet
    BENIM, ESKI, YENI = "192.0.2.50", "192.0.2.20", "192.0.2.77"
    MAC = "00005e005320"
    agda = {ESKI: "AB12CD"}             # address -> id of the device there
    tablo = {ESKI: MAC}                 # the OS neighbour table
    monkeypatch.setattr(kesfet, "ornek_ampul_yokla",
                        lambda adres: agda.get(adres))

    class Surucu:                       # stands in for the driver
        def __init__(self, cihaz):
            self.cihaz = cihaz

        def saglik(self):
            if self.cihaz["adres"] not in agda:
                raise TimeoutError("timed out")

    cihaz = dict(CIHAZ, adres=ESKI)
    ag = ag_.Ag(benim_bul=lambda: BENIM, tablo_oku=lambda: dict(tablo),
                supurucu=lambda benim: tablo.update({YENI: MAC}),
                kapi_dene=lambda adres, kapi: False, saat=lambda: 0.0,
                gecit_bul=lambda: None, durtucu=lambda adres: None)
    onarici = onarim.Onarici({"cihaz": cihaz}, {"cihaz": Surucu(cihaz)},
                             ag=ag, saat=lambda: 0.0)

    sonuc = onarici.kos(zorla=True)["cihaz"]
    assert sonuc["durum"] == "tamam"
    assert sorted(sonuc["ogrenilen"]) == ["ag_mac", "ornek_ampul_kimligi"]
    assert cihaz["ornek_ampul_kimligi"] == "ab12cd"

    agda[YENI] = agda.pop(ESKI)         # the router hands out a new address
    del tablo[ESKI]
    sonuc = onarici.kos(zorla=True)["cihaz"]
    assert (sonuc["durum"], sonuc["yeni_adres"]) == ("onarildi", YENI)
    assert cihaz["adres"] == YENI
```

Every network seam of `ag_.Ag` is replaced, so the test sends nothing. For
variant 1 the probe returns a MAC and the learned list is `["mac"]`. For
variant 3 there is no probe to replace: make `kapi_dene` true for the
device's address and port and put `"mac"` into the record; the learned
list is then empty. All three forms were run.

## Limits

- Search and repair cover only the /24 network of the server machine.
- Nothing is repaired while the server is not certain it is on the home
  network.
- A real run needs the real device and a real address change. Without that,
  the strategy is unit-tested and rehearsed in the engine test only. Say so
  in the driver's docstring.
- Dry run against the real home, with the human's consent, on the machine
  that holds the registry: `python -m ev.arac.onar --cihaz <id>`. It runs the
  driver's `saglik()` and the identity probe for that device and prints what
  it knows. If the device does not answer, it also sends the brand's
  discovery broadcast and one small packet to every address of the /24. It
  writes nothing without `--uygula`, and it refuses to touch devices (exit
  code 3) while the home network is not yet recognised; the adding-devices
  skill covers that ("teach the home network").
