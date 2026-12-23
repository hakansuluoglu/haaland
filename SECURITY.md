# Security policy

## What to expect from Haaland

Haaland is a home server for one household on its own network. **Its web
panel has no password and no TLS, by design.** When the server listens on
the network, any device on that network can open the panel and control the
devices that are not marked private. The Wi-Fi password is the real gate.

Do not expose a Haaland server to the internet.

The full model (access levels, private devices, lock mode, what the server
binds to, where secrets are stored, what leaves the house, known limits and
hardening advice) is in [docs/security.md](docs/security.md). Read it before
you report: several things that look like vulnerabilities are documented
decisions.

## What counts as a vulnerability

Report it when Haaland does less than `docs/security.md` promises. Examples:

- a guest or household-level client can see or control a device marked
  `"ozel": true` (private), or can tell from the panel or the HTTP API
  that it exists;
- any request header, cookie or body raises a client's access level;
- lock mode (`EV_ERISIM_KILIT=1`) can be bypassed;
- a path returns a device address, MAC address, token or other secret that
  the documentation says stays on the server;
- a request can read or write a file that it should not, or run a command;
- a web page on another site can make a visitor's browser control the home
  (cross-site request, DNS rebinding);
- the camera gateway can be reached without the panel's checks;
- a secret is written to a log, an error message or a tracked file;
- a client that is not on the home network can start a home-only action;
- a driver or tool sends a token to a device or host other than the one it
  belongs to.

Not vulnerabilities, because the documentation states them:

- anyone on the home network can control non-private devices without a
  password;
- traffic is plain HTTP;
- a copied MAC address gets the level of the device it was copied from;
- every process on the server machine is an administrator;
- everyone who can speak to the voice satellite can control the home;
- a reply in a household member's push-to-talk turn may name a private
  device, because the chat's tool definitions and session are shared with
  the satellite;
- a proxy or port forwarder on the server machine that adds no proxy header
  makes outside requests admin requests;
- a guest's or household member's routine that ends or replaces the active
  mode runs that mode's end steps, which may touch private devices;
- lock mode does not stop the listener's clip server or the timed routines
  a guest saved before it was turned on;
- another site can send GET requests through a visitor's browser without
  reading the answers, and over plain HTTP a page that sends no `Referer`
  can make an admin's or allowed device's browser start the camera stream
  without seeing the picture;
- the id of a routine a guest creates ends in `_2` when its title produces
  the same id as a hidden routine;
- a guest can ask `POST /komut/dene` whether a sentence would match a
  command in its own view; nothing runs, and the answer tells no more than
  `POST /komut` would.

If you think one of these decisions is wrong for a common case, open a
normal issue and say why.

## How to report

Use GitHub's private vulnerability reporting for this repository:

1. Open <https://github.com/hakansuluoglu/haaland/security/advisories/new>,
   or go to the repository's **Security** tab and choose **Report a
   vulnerability**.
2. Describe what you did, what happened and what you expected. Include the
   commit you tested, how the server was started (service, Docker,
   foreground) and the request that shows the problem.
3. Reproduce it against the demo (`./haaland demo`) or a server with made-up
   devices if you can.

Do not open a public issue for a vulnerability, and do not include real
tokens, addresses or names from your home in a report. There is no e-mail
address for reports.

## What happens next

This is a hobby project maintained in spare time. There is no response-time
guarantee and no bounty. The aim is to fix a confirmed problem on the main
branch and then publish an advisory that credits the reporter, unless the
reporter asks not to be named.

## Supported versions

Only the current `main` branch is supported. There are no release branches.
Update an installed server with `sudo kurulum/guncelle.sh --cek`.
