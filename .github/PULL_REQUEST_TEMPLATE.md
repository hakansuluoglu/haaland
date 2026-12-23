## What and why

<!-- The problem, the change, and how a reviewer can check it. One topic per pull request. -->

## How it was tested

<!-- Which suites you ran. What was run against real hardware (model, which actions) and what only against fakes. -->

- [ ] `python -m pytest ev/tests -q` passes
- [ ] `cd yazilim && python -m pytest tests -q` passes
- [ ] `cd ios/HaalandCore && swift test` passes (only if `ios/` changed)
- [ ] New behaviour has a test that fails without this change
- [ ] Tests use no network and no real device (a fake at the send function, or a `*_sahte.py` module)

## Privacy checklist

I read the whole diff, including fixtures, screenshots and commit messages. Each box I tick means "none of this, from a real home, is in it":

- [ ] No IP addresses, host names or Wi-Fi names (examples use `192.168.1.x`, `100.64.0.x`, `192.0.2.x`)
- [ ] No MAC addresses, serial numbers, device ids, bridge ids or certificate fingerprints
- [ ] No tokens, keys, passwords, sessions or API keys, also no expired or shortened ones
- [ ] No names of people, e-mail addresses, account names, coordinates, or household-specific room or device names
- [ ] No dumps, captures, cloud responses, profile files, maps or logs copied from a real device
- [ ] No screenshots of a real panel (screenshots come from `./haaland demo`)
- [ ] No absolute paths with a user name, no `__pycache__`, no logs
- [ ] No user data files (`ev/cihazlar.json`, `ev/gizli.json`, ...); nothing was added with `git add -f`

## Other checks

- [ ] Adapted code, tables or test data carry a `Lisans notu` and an entry in `THIRD-PARTY-NOTICES.md`; nothing was copied from a copyleft or unlicensed project
- [ ] Code stays Turkish and consistent with the file it is in; action names were not renamed
- [ ] Documentation that names a changed command, route, JSON key or setting is updated (`README.md`, `README.tr.md`, `docs/`, `skills/`, `ev/README.md`, `yazilim/README.md`)
- [ ] The security model is unchanged, or the change was discussed in an issue first

<!-- Do not report a vulnerability in a pull request. See SECURITY.md. -->
