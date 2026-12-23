# Researching a device and staying inside licence limits

Haaland is MIT-licensed. A driver that enters the repository must be
publishable under MIT, with third-party notices where code was reused. This
file is an engineering rule set, not legal advice. When in doubt, do not copy.

## Contents

- [Consent before any contact](#consent-before-any-contact)
- [Where to look, in order](#where-to-look-in-order)
- [The fact sheet](#the-fact-sheet)
- [What may be read, what may be ported](#what-may-be-read-what-may-be-ported)
- [Notices to add](#notices-to-add)
- [Things that never go into the repository](#things-that-never-go-into-the-repository)
- [Cloud control paths](#cloud-control-paths)
- [Dependencies](#dependencies)

## Consent before any contact

Ask the human before each of these, and say what will happen:

| Action | What to tell the human |
|---|---|
| Any request to the device, even read-only | "I will send one read-only request to the plug at the address you gave me." |
| Any request that changes the device | Exactly what will happen physically (the relay clicks, the TV wakes, the vacuum starts). Ask at a time when that is acceptable. |
| Logging in to a vendor account | Which service, that their password is typed by them into a tool and never into the chat, and that the vendor may send a verification code or a "new login" e-mail. |
| Capturing the vendor app's traffic | That it records their own phone's traffic and may contain their account tokens; the capture stays on their machine and is never committed. |

Never do these: scan or sweep the network to find the device (ask for its
address; the router's client list or the vendor app shows it); contact a
device that is not the one the human named; try default passwords; flash or
modify firmware; talk to a neighbour's or a company's network.

## Where to look, in order

If the human already holds the complete protocol (the vendor's API document,
or a description they wrote themselves), that document is the source: write
the fact sheet from it, name it as the source of every fact ("vendor
document <title>", or "description supplied by the owner; no other project's
code read"), and skip the search below. The consent rules above still apply
to every request sent to the device.

1. **The vendor's own documentation** for a local API (many devices have a
   documented LAN mode that must be switched on in the vendor app). This is
   the cleanest source: facts published by the owner of the protocol.
2. **Open standards** the device implements (for example a documented
   discovery protocol or a public device-description format).
3. **Existing open-source implementations**: integrations of home-automation
   projects, standalone libraries, bridge plugins. Use them to learn the
   protocol. Check each project's licence file first (not the README badge)
   and write it into the fact sheet.
4. **Observation of the human's own device**, with consent: read-only
   requests to the documented endpoints, then the vendor app's traffic as the
   last resort.

Prefer a local control path over a cloud path whenever the device offers
both. Local control keeps working without internet, has no rate limits and
sends nothing about the home to a vendor.

## The fact sheet

Before writing any code, write down in plain words what the driver needs. Put
it at the top of the driver file as its docstring (the repository's drivers
all do this), in your own words:

- transport, port, framing, encryption, authentication;
- for each action: the request and the expected answer;
- for status: which fields exist and their units and ranges;
- error answers;
- limits (rate, one connection at a time, must be switched on first);
- for every fact: where it comes from (document title, or project and file).

Then implement **from the fact sheet**, not from the other project's source
open in another window. This is what keeps a driver an independent
implementation: protocol facts (port numbers, field names, message layouts,
numeric ids, value ranges) are not anybody's code; the way another project
structured its functions, classes and control flow is.

## What may be read, what may be ported

| Source licence | Read it to learn the protocol | Copy, translate or adapt its code | Obligation |
|---|---|---|---|
| MIT, BSD, ISC | yes | yes | Keep the copyright line and licence text: notice entry (below) and a pointer in the file header. |
| Apache-2.0 | yes | yes | Same, plus say the code was modified, and carry over a `NOTICE` file if the project has one. |
| GPL, LGPL, AGPL | yes, for facts | **no** | Never paste, port or translate code from it into this repository. Renaming identifiers or rewriting line by line in another style is still a port. Cite it as "verified against", not "taken from". If a permissive source or an official document gives the same facts, use and cite that instead. |
| MPL, EPL and other file-level copyleft | yes, for facts | no | Same as GPL for this repository. |
| No licence file | yes, for facts | **no** | No licence means all rights reserved. Facts only. Consider asking the author to add a licence. |
| Vendor SDK, decompiled vendor app, leaked document | facts only, and only what is needed | no | Do not copy code, strings or data files. Do not publish anything the vendor distributes under a restrictive agreement. |

A README line that says "MIT" without a licence file is weaker than a licence
file; mention that in the notice.

Tests count as code. Test vectors copied from another project need the same
notice as code copied from it.

## Notices to add

The repository keeps its notices in `THIRD-PARTY-NOTICES.md` at the root.
Read it before you add to it; follow the form of the entries already there.

When code, a table or test data was adapted from a permissive project:

1. In the header docstring of each file that contains adapted material,
   write a "Lisans notu" (licence note): the project, its licence, its
   copyright line, and which functions or tables were adapted.
   `ev/suruculer/hue.py` and `ev/suruculer/dreame_harita.py` show the style.
2. Add an entry under section 1 of `THIRD-PARTY-NOTICES.md` ("Adapted code,
   tables and test data"), or extend the project's existing entry: URL,
   licence, the copyright line exactly as in the project's licence file, and
   our files with what each took.
3. Apache-2.0: say in the note that the code was modified and that this part
   stays under Apache-2.0. The licence text is at the end of
   `THIRD-PARTY-NOTICES.md`.
   Carry over the project's `NOTICE` file content if it has one.
4. A licence whose text is not yet in the repository: add the text once,
   at the end of `THIRD-PARTY-NOTICES.md` (not as a separate file, which
   would make GitHub report the repository's licence as "other"), and say
   so in the pull request.

When a project was only a source of protocol facts:

1. Cite it in the driver docstring ("protocol facts checked against
   <project>, <file>").
2. Add one row to the table in section 2 of `THIRD-PARTY-NOTICES.md`
   ("Protocol references (no code copied)"): project, its licence (or "none
   published"), our files, what was used.

Constants of a vendor's public app (see the next section) are explained in
section 4 of the same file; add the new constant names there.

When the only source is the vendor's own document or the owner's written
description: no entry in `THIRD-PARTY-NOTICES.md` (it lists other projects).
The driver docstring names the source. Docstrings in this code base are
Turkish or English; one line is enough, for example
`Kaynak: cihaz sahibinin yazili protokol tarifi; baska projenin kodu
okunmadi.` (source: the owner's written protocol description; no other
project's code read) or `Kaynak: <vendor> "<document title>".`

## Things that never go into the repository

- The human's addresses, MAC addresses, serial numbers, device ids, account
  ids, tokens, session cookies, e-mail addresses, Wi-Fi names, location, room
  or device names. Tests use `192.0.2.x` addresses and `00:00:5e:00:53:xx`
  MACs; examples use the placeholder `DOLDUR` (fill in).
- A dump captured from the human's device, unless every such value was
  replaced by hand first. Prefer a small synthetic fixture written from the
  fact sheet.
- Vendor files: firmware, app resources, client certificates and private
  keys. If the driver needs one at run time, the user fetches it and the
  driver reads it from a path outside the repository. Two things are
  different and already occur in the repository: a vendor's public root CA
  certificate (no private key) may sit in the code, and a vendor's
  device-description file may be test data when no synthetic fixture can
  replace it. Such a file is not MIT-licensed; it must carry no household
  data and be listed in `THIRD-PARTY-NOTICES.md` (section "Home Connect
  test profile" is the precedent). Ask the maintainers first.
- Account-bound credentials. Application-wide constants of a vendor app
  (client ids, signing salts) are a judgement call: include them only when
  they are already public in open-source projects, are the same for every
  user, and the pull request says where they come from.

## Cloud control paths

Use a cloud path only when the device has no usable local one, and tell the
human what that means: it needs internet, it can break when the vendor
changes the service, and the vendor sees every command.

- Prefer the vendor's documented public API with a token the human creates
  themselves over an undocumented app API.
- An undocumented app API may violate the vendor's terms of service. Say so
  to the human and let them decide.
- Respect rate limits: poll slowly (see "Time, threads and polling" in
  [contract.md](contract.md)).
- The login happens in a pairing tool the human runs themselves. The tool
  stores a session or token, never the password.

## Dependencies

Drivers in this repository use the standard library wherever they can: raw
sockets, `http.client`, `urllib`, `ssl`, `json`. Adding a package is a cost
for every user (install size, Raspberry Pi wheels, licence review).

- First try without a new package.
- If one is unavoidable: its licence must be permissive (no GPL or AGPL), it
  must have ready-built wheels for Linux x86_64, Linux aarch64 and Apple
  Silicon macOS, and the import goes inside the function that needs it, so a
  missing package breaks only this driver (`ev/suruculer/miio.py` does this
  for `cryptography`).
- `requirements.txt` is a generated, fully pinned file (its header says how).
  Do not edit versions by hand; state the new dependency in the pull request
  so a maintainer regenerates the file.
