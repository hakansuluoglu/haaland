# Third-party notices

Haaland is released under the MIT licence (see `LICENSE`). Some files
contain code, tables or test data adapted from other projects. Those parts
keep their original copyright and licence. This file lists them.

The MIT licence in `LICENSE` covers the repository except for these parts:

- The DM Sans font files in `ios/Haaland/Haaland/Fonts/` are under the SIL
  Open Font License 1.1. The licence text is next to them in `OFL.txt`.
- Two adapted parts are under the Apache License 2.0: the colour
  conversion helpers in `ev/suruculer/hue.py` (from home-assistant/core),
  and the login and session constants in `ev/arac/xiaomi_token.py` and
  `ev/xiaomi_bulut.py` (from al-one/hass-xiaomi-miot). The licence text is
  at the end of this file.
- The other adapted parts in section 1 are under the MIT licence of their
  projects, with the copyright lines listed below.

Section 1 lists the projects we adapted code, tables or test vectors from.
Their copyright notices must be kept when you copy those files.
Section 2 lists projects we only read to learn how a device or service
talks. No code was copied from them; they are listed as credit.
Section 3 covers things this repository uses but does not contain.
Section 4 explains the vendor app identifiers in the code.
Section 5 describes the Home Connect test profile.

Each of our files that section 1 lists as adapted carries a licence note in
its header comment: a short "Lisans notu", or, in
`ev/suruculer/dreame_harita.py`, the full MIT notices under "kaynak ve
lisans". Files named there only as read for protocol knowledge, and the
files in section 2, copy nothing and need no such note.

## 1. Adapted code, tables and test data

### Tasshack/dreame-vacuum

- URL: https://github.com/Tasshack/dreame-vacuum
- Licence: MIT
- Copyright: `Copyright (c) 2022 Tasshack`
- Our files:
  - `ev/suruculer/dreame_harita.py`: map decoding steps adapted (the file
    carries the full MIT notice itself).
  - `ev/suruculer/dreame.py`, `ev/suruculer/dreame_ozellik.py`: property and
    action id tables, value lists, and state and error names (translated to
    Turkish).
  - `ev/arac/dreame_dokum.py`: batch sizes for property reads.
  - `ev/tests/dreame_sahte.py`: shape of the fake saved-map file.
- Also read for protocol knowledge only: `ev/suruculer/dreamehome.py`.

### Brandawg93/dreame-vacuum-client

- URL: https://github.com/Brandawg93/dreame-vacuum-client
- Licence: MIT
- Copyright: `Copyright (c) 2026 Brandon McFarlin`
- Our files:
  - `ev/suruculer/dreamehome.py`: `birlestir()`, `imza()`, `sifre_ozeti()`
    and `rlc_basligi()` are translations of `_splice`, `sign_params`,
    `password_hash` and `region_header`.
  - `ev/tests/test_dreamehome.py`: three test vectors in
    `test_birlestir_kaynaktaki_ornekler`, copied from its
    `test_dreame_vacuum.py`.
  - `ev/suruculer/dreame_harita.py`: map payload decoding and room list
    adapted (full MIT notice in the file).
  - `ev/suruculer/dreame.py`, `ev/suruculer/dreame_ozellik.py`: one request
    literal and property details.

### pgrootkop-cmyk/com.dreame.vacuum.cloud (Homey app)

- URL: https://github.com/pgrootkop-cmyk/com.dreame.vacuum.cloud
- Licence: MIT
- Copyright: `Copyright (c) 2025 p.grootkop`
- Our files:
  - `ev/suruculer/dreamehome.py`: `_giris_reddi()` follows
    `classifyLoginFailure()` in `lib/DreameApi.js` condition by condition.
  - `ev/arac/dreame_giris.py`: the region search approach (from
    `drivers/vacuum/driver.js`); it uses the function above.

### PiotrMachowski/Xiaomi-cloud-tokens-extractor

- URL: https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor
- Licence: MIT
- Copyright: `Copyright (c) 2020 Piotr Machowski`
- Our files: `ev/arac/xiaomi_token.py`, `ev/xiaomi_bulut.py`. The login flow
  and the signed, RC4-encrypted request flow (header and cookie sets, user
  agent format, nonce and signature order) were adapted and rewritten.

### ismaelrivas/samsungrac

- URL: https://github.com/ismaelrivas/samsungrac
- Licence: MIT, as stated in the repository's README. The repository has no
  LICENSE file and publishes no copyright line.
- Our files: `ev/arac/klima_esle.py`. The two canned HTTP replies (`_TAMAM`,
  `_OLMADI`) and the token pattern (`_TOKEN_DESENI`) are adapted from its
  `auth_flows/samsungrac_auth.yaml`. `ev/suruculer/samsung_klima.py` uses it
  for protocol knowledge only.

### home-assistant/core

- URL: https://github.com/home-assistant/core
- Licence: Apache License 2.0. Full text: at the end of this file. The
  project ships no NOTICE file.
- Copyright: the Home Assistant authors (the upstream file has no copyright
  header).
- Our files: `ev/suruculer/hue.py`. The colour helpers `_ucgenin_icinde`,
  `_kenara_en_yakin`, `ucgene_cek` and the RGB/xy matrix coefficients in
  `rgb_xy` and `xy_rgb` are adapted from `homeassistant/util/color.py`
  (`check_point_in_lamps_reach`, `get_closest_point_to_line`,
  `get_closest_point_to_point`, `color_RGB_to_xy_brightness`,
  `color_xy_brightness_to_RGB`). We rewrote and shortened them; the file
  header says so. These parts are under the Apache License 2.0; the rest of
  `hue.py` is MIT.

### benknight/hue-python-rgb-converter

- URL: https://github.com/benknight/hue-python-rgb-converter
- Licence: MIT
- Copyright: `Copyright (c) 2014 Benjamin Knight`
- Our files: `ev/suruculer/hue.py`, indirectly. Home Assistant states that
  its triangle helpers (the source of ours, see above) are adapted from
  this project. The matrix coefficients come from Philips' public note
  "RGB to xy Color conversion" (Philips Hue SDK).

### al-one/hass-xiaomi-miot

- URL: https://github.com/al-one/hass-xiaomi-miot
- Licence: Apache License 2.0 (text at the end of this file). No NOTICE
  file.
- Our files: `ev/arac/xiaomi_token.py`, `ev/xiaomi_bulut.py`. Only constants:
  login error codes, the SMS channel flag, and the codes and messages that
  mean an expired session.

## 2. Protocol references (no code copied)

These projects were read to learn a device's or service's protocol: message
names, field names, order of steps, numeric limits. Our code is written
from scratch.

| Project | Licence | Our files | What we used |
|---|---|---|---|
| [hcpy2-0/hcpy](https://github.com/hcpy2-0/hcpy) | MIT (Copyright (c) 2022-2025 Trammell Hudson (osresearch), with four "Portions" lines) | `ev/homeconnect_yerel/*` | Home Connect local protocol: TLS-PSK websocket, handshake order, message format |
| [chris-mc1/homeconnect_websocket](https://github.com/chris-mc1/homeconnect_websocket) | none published | `ev/homeconnect_yerel/oturum.py`, `profil.py` | Handshake order and version thresholds; the code numbers of two tables (the appliance's error codes and the content types of its description file). Only the numbers come from there; the labels and descriptions next to them are our own Turkish words |
| [bruestel/homeconnect-profile-downloader](https://github.com/bruestel/homeconnect-profile-downloader) | MIT | `ev/homeconnect_yerel/profil.py` | Format of the profile zip that this external tool writes |
| [rytilahti/python-miio](https://github.com/rytilahti/python-miio) | GPL-3.0-only | `ev/suruculer/miio.py`, `ev/arac/kesfet.py`, `ev/suruculer/dreame.py` | miIO packet format and handshake (checked against it); 15 properties per request, retry on error -30001 / -9999, request id +100 on retry. No code taken |
| [genericJE/dreame-mocker](https://github.com/genericJE/dreame-mocker) | MIT | `ev/suruculer/dreamehome.py`, `ev/arac/dreame_giris.py` | E-mail code login flow and request shape |
| [consolesplayingconsoles/dreamehome-client](https://github.com/consolesplayingconsoles/dreamehome-client) | MIT | `ev/suruculer/dreamehome.py` | Dreamehome cloud protocol (cross-check) |
| [TA2k/ioBroker.dreame](https://github.com/TA2k/ioBroker.dreame) | MIT | `ev/suruculer/dreamehome.py` | Region value of the `Dreame-Rlc` header |
| [home-assistant-libs/aiohue](https://github.com/home-assistant-libs/aiohue) | Apache-2.0 | `ev/suruculer/hue.py`, `ev/arac/hue_esle.py`, `ev/arac/kesfet.py` | Hue API v2 field names, pairing request, error 101 |
| [openhab/openhab-addons](https://github.com/openhab/openhab-addons) | EPL-2.0 | `ev/suruculer/hue.py` | Source of the two Signify (Philips Hue) root CA certificates in `SIGNIFY_KOK_SERTIFIKALARI`. These are Signify's public certificates, not openHAB code |
| [home-assistant-libs/pychromecast](https://github.com/home-assistant-libs/pychromecast) | MIT | `ev/suruculer/cast.py`, `ev/arac/kesfet.py` | Cast receiver messages and DIAL field names |
| [openscreen](https://chromium.googlesource.com/openscreen/) (Chromium) | BSD-3-Clause | `ev/suruculer/cast.py` | Cast channel field numbers and framing |
| [sbidy/pywizlight](https://github.com/sbidy/pywizlight) | MIT | `ev/suruculer/wiz.py`, `ev/muzik_lamba.py` | WiZ method and field names, value ranges |
| [skorokithakis/python-yeelight](https://github.com/skorokithakis/python-yeelight) | BSD-2-Clause style | `ev/arac/kesfet.py` | Asking a bulb for its capabilities directly |
| [SebuZet/samsungrac](https://github.com/SebuZet/samsungrac) | none published | `ev/suruculer/samsung_klima.py` | Samsung AC port 8888 protocol |
| [jorgefspereira/home-assistant-custom-components](https://github.com/jorgefspereira/home-assistant-custom-components) | none published | `ev/suruculer/samsung_klima.py` | TLS settings the Samsung AC needs |
| [cicciovo/homebridge-samsung-airconditioner](https://github.com/cicciovo/homebridge-samsung-airconditioner) | none published | `ev/suruculer/samsung_klima.py`, `ev/arac/klima_esle.py` | Token pairing steps |

"None published" means the repository has no licence. We took no code from
those repositories.

The Samsung AC client certificate (`ac14k_m.pem`) is not in this
repository. The code holds only its SHA-256 fingerprint. `ev/README.md`
explains where users download it.

## 3. Used but not included

- **Python packages** listed in `requirements*.txt` are installed by pip.
  None is copied into this repository; each keeps its own licence.
- **go2rtc** (MIT, https://github.com/AlexxIT/go2rtc), **ffmpeg** and
  **espeak-ng** are optional programs that Haaland starts as separate
  processes. They are not included. Check their licences if you
  redistribute them.
- **Silero VAD model** (`silero_vad.onnx`, MIT, `Copyright (c)
  2020-present Silero Team`, https://github.com/snakers4/silero-vad): the
  voice add-on tells you how to download it. It is not included.
- **ESPHome Home Assistant Voice PE firmware**
  (https://github.com/esphome/home-assistant-voice-pe, ESPHome License):
  `yazilim/ses-dugumu/*.yaml` is a small overlay that includes the upstream
  YAML, which is not in this repository.
- **Open-Meteo** weather data (https://open-meteo.com/) is licensed CC BY
  4.0. Wherever weather is shown, credit "Weather data by Open-Meteo.com".
  The free API is for non-commercial use.
- **DM Sans** fonts in `ios/Haaland/Haaland/Fonts/` are included, under the
  SIL Open Font License 1.1 (`Copyright 2014 The DM Sans Project Authors`).
  The licence text is next to them in `OFL.txt`. The word "Haaland" in the
  logo lockup (`logo/haaland-lockup.svg`, `logo/haaland-lockup-1440.png`,
  `docs/img/logo-dark.*`, `docs/img/logo-light.*`) is DM Sans Bold turned
  into outlines; the SVG files say so in a comment.

## 4. Vendor app identifiers in the code

Some drivers contain constants that look like secrets:

- `ev/suruculer/dreamehome.py`: `UYGULAMA_KIMLIGI`, `SIFRE_TUZU`,
  `ISTEMCI_ANAHTARI`, `AJAN`, `META`.
- `ev/suruculer/dreame_harita.py`: `HARITA_IV`.
- `ev/arac/xiaomi_token.py`: the Mi Home client identification strings.

These are identifiers built into the vendors' public mobile apps. They are
the same for every user and are already published in the open-source
projects listed above. They are not the credentials of any user account,
and this repository contains no account data. Your own tokens and sessions
are written at run time to `ev/gizli.json` (secrets), which git ignores.
Using these identifiers means talking to the vendor's cloud the way its app
does; the vendor's terms of service apply to that.

`ev/suruculer/hue.py` also contains two public root CA certificates
(Signify). They contain no private key.

## 5. Home Connect test profile

The two files in `ev/tests/veri/homeconnect/` (`ORNEK01_DeviceDescription.xml`
and `ORNEK01_FeatureMapping.xml`) describe a made-up coffee machine. They
were written by hand for this project in the layout of a Home Connect
appliance profile, not copied from a manufacturer's files, and are covered
by the MIT licence. The UID numbers and key names in them (for example
`BSH.Common.Setting.PowerState`) are the protocol's feature identifiers;
the value ranges and defaults were chosen for the tests. Details are in
`ev/tests/veri/homeconnect/README.md`. No manufacturer profile is included;
the driver reads the real one from the user's own downloaded profile zip.

## MIT licence text

The entries marked MIT in section 1 are distributed under the following
terms, with the copyright line given in each entry in place of
"[copyright line]":

```
MIT License

[copyright line]

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Copyright lines, in one place:

- `Copyright (c) 2022 Tasshack`
- `Copyright (c) 2026 Brandon McFarlin`
- `Copyright (c) 2025 p.grootkop`
- `Copyright (c) 2020 Piotr Machowski`
- `Copyright (c) 2014 Benjamin Knight`
- ismaelrivas/samsungrac: no copyright line published (see its README)

## Apache License 2.0 text

The entries marked Apache License 2.0 in section 1 are distributed under
the following terms:

```
                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

   1. Definitions.

      "License" shall mean the terms and conditions for use, reproduction,
      and distribution as defined by Sections 1 through 9 of this document.

      "Licensor" shall mean the copyright owner or entity authorized by
      the copyright owner that is granting the License.

      "Legal Entity" shall mean the union of the acting entity and all
      other entities that control, are controlled by, or are under common
      control with that entity. For the purposes of this definition,
      "control" means (i) the power, direct or indirect, to cause the
      direction or management of such entity, whether by contract or
      otherwise, or (ii) ownership of fifty percent (50%) or more of the
      outstanding shares, or (iii) beneficial ownership of such entity.

      "You" (or "Your") shall mean an individual or Legal Entity
      exercising permissions granted by this License.

      "Source" form shall mean the preferred form for making modifications,
      including but not limited to software source code, documentation
      source, and configuration files.

      "Object" form shall mean any form resulting from mechanical
      transformation or translation of a Source form, including but
      not limited to compiled object code, generated documentation,
      and conversions to other media types.

      "Work" shall mean the work of authorship, whether in Source or
      Object form, made available under the License, as indicated by a
      copyright notice that is included in or attached to the work
      (an example is provided in the Appendix below).

      "Derivative Works" shall mean any work, whether in Source or Object
      form, that is based on (or derived from) the Work and for which the
      editorial revisions, annotations, elaborations, or other modifications
      represent, as a whole, an original work of authorship. For the purposes
      of this License, Derivative Works shall not include works that remain
      separable from, or merely link (or bind by name) to the interfaces of,
      the Work and Derivative Works thereof.

      "Contribution" shall mean any work of authorship, including
      the original version of the Work and any modifications or additions
      to that Work or Derivative Works thereof, that is intentionally
      submitted to Licensor for inclusion in the Work by the copyright owner
      or by an individual or Legal Entity authorized to submit on behalf of
      the copyright owner. For the purposes of this definition, "submitted"
      means any form of electronic, verbal, or written communication sent
      to the Licensor or its representatives, including but not limited to
      communication on electronic mailing lists, source code control systems,
      and issue tracking systems that are managed by, or on behalf of, the
      Licensor for the purpose of discussing and improving the Work, but
      excluding communication that is conspicuously marked or otherwise
      designated in writing by the copyright owner as "Not a Contribution."

      "Contributor" shall mean Licensor and any individual or Legal Entity
      on behalf of whom a Contribution has been received by Licensor and
      subsequently incorporated within the Work.

   2. Grant of Copyright License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      copyright license to reproduce, prepare Derivative Works of,
      publicly display, publicly perform, sublicense, and distribute the
      Work and such Derivative Works in Source or Object form.

   3. Grant of Patent License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      (except as stated in this section) patent license to make, have made,
      use, offer to sell, sell, import, and otherwise transfer the Work,
      where such license applies only to those patent claims licensable
      by such Contributor that are necessarily infringed by their
      Contribution(s) alone or by combination of their Contribution(s)
      with the Work to which such Contribution(s) was submitted. If You
      institute patent litigation against any entity (including a
      cross-claim or counterclaim in a lawsuit) alleging that the Work
      or a Contribution incorporated within the Work constitutes direct
      or contributory patent infringement, then any patent licenses
      granted to You under this License for that Work shall terminate
      as of the date such litigation is filed.

   4. Redistribution. You may reproduce and distribute copies of the
      Work or Derivative Works thereof in any medium, with or without
      modifications, and in Source or Object form, provided that You
      meet the following conditions:

      (a) You must give any other recipients of the Work or
          Derivative Works a copy of this License; and

      (b) You must cause any modified files to carry prominent notices
          stating that You changed the files; and

      (c) You must retain, in the Source form of any Derivative Works
          that You distribute, all copyright, patent, trademark, and
          attribution notices from the Source form of the Work,
          excluding those notices that do not pertain to any part of
          the Derivative Works; and

      (d) If the Work includes a "NOTICE" text file as part of its
          distribution, then any Derivative Works that You distribute must
          include a readable copy of the attribution notices contained
          within such NOTICE file, excluding those notices that do not
          pertain to any part of the Derivative Works, in at least one
          of the following places: within a NOTICE text file distributed
          as part of the Derivative Works; within the Source form or
          documentation, if provided along with the Derivative Works; or,
          within a display generated by the Derivative Works, if and
          wherever such third-party notices normally appear. The contents
          of the NOTICE file are for informational purposes only and
          do not modify the License. You may add Your own attribution
          notices within Derivative Works that You distribute, alongside
          or as an addendum to the NOTICE text from the Work, provided
          that such additional attribution notices cannot be construed
          as modifying the License.

      You may add Your own copyright statement to Your modifications and
      may provide additional or different license terms and conditions
      for use, reproduction, or distribution of Your modifications, or
      for any such Derivative Works as a whole, provided Your use,
      reproduction, and distribution of the Work otherwise complies with
      the conditions stated in this License.

   5. Submission of Contributions. Unless You explicitly state otherwise,
      any Contribution intentionally submitted for inclusion in the Work
      by You to the Licensor shall be under the terms and conditions of
      this License, without any additional terms or conditions.
      Notwithstanding the above, nothing herein shall supersede or modify
      the terms of any separate license agreement you may have executed
      with Licensor regarding such Contributions.

   6. Trademarks. This License does not grant permission to use the trade
      names, trademarks, service marks, or product names of the Licensor,
      except as required for reasonable and customary use in describing the
      origin of the Work and reproducing the content of the NOTICE file.

   7. Disclaimer of Warranty. Unless required by applicable law or
      agreed to in writing, Licensor provides the Work (and each
      Contributor provides its Contributions) on an "AS IS" BASIS,
      WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
      implied, including, without limitation, any warranties or conditions
      of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
      PARTICULAR PURPOSE. You are solely responsible for determining the
      appropriateness of using or redistributing the Work and assume any
      risks associated with Your exercise of permissions under this License.

   8. Limitation of Liability. In no event and under no legal theory,
      whether in tort (including negligence), contract, or otherwise,
      unless required by applicable law (such as deliberate and grossly
      negligent acts) or agreed to in writing, shall any Contributor be
      liable to You for damages, including any direct, indirect, special,
      incidental, or consequential damages of any character arising as a
      result of this License or out of the use or inability to use the
      Work (including but not limited to damages for loss of goodwill,
      work stoppage, computer failure or malfunction, or any and all
      other commercial damages or losses), even if such Contributor
      has been advised of the possibility of such damages.

   9. Accepting Warranty or Additional Liability. While redistributing
      the Work or Derivative Works thereof, You may choose to offer,
      and charge a fee for, acceptance of support, warranty, indemnity,
      or other liability obligations and/or rights consistent with this
      License. However, in accepting such obligations, You may act only
      on Your own behalf and on Your sole responsibility, not on behalf
      of any other Contributor, and only if You agree to indemnify,
      defend, and hold each Contributor harmless for any liability
      incurred by, or claims asserted against, such Contributor by reason
      of your accepting any such warranty or additional liability.

   END OF TERMS AND CONDITIONS

   APPENDIX: How to apply the Apache License to your work.

      To apply the Apache License to your work, attach the following
      boilerplate notice, with the fields enclosed by brackets "[]"
      replaced with your own identifying information. (Don't include
      the brackets!)  The text should be enclosed in the appropriate
      comment syntax for the file format. We also recommend that a
      file or class name and description of purpose be included on the
      same "printed page" as the copyright notice for easier
      identification within third-party archives.

   Copyright [yyyy] [name of copyright owner]

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
```
