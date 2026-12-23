# Translating the panel

The panel has no translation layer. Its Turkish texts are string literals
spread through `ev/panel.html`, mixed with several thousand Turkish
identifiers (JSON keys, action names, class names) that must not change.
A translation is a set of edits to that file, kept as a local change.
`scripts/panel_strings.py` lists the texts, writes translations in, and
checks that no identifier was touched.

## Contents

- [Say this to the human first](#say-this-to-the-human-first)
- [Where the texts are](#where-the-texts-are)
- [Areas of the file](#areas-of-the-file)
- [What must stay Turkish](#what-must-stay-turkish)
- [Procedure](#procedure)
- [Sentences built in code](#sentences-built-in-code)
- [Numbers, dates and letter case](#numbers-dates-and-letter-case)
- [Reading the output of compare](#reading-the-output-of-compare)
- [Tests that pin Turkish text](#tests-that-pin-turkish-text)
- [Pictures to take](#pictures-to-take)
- [Server-side texts](#server-side-texts)
- [What was tried](#what-was-tried)

## Say this to the human first

- A full translation changes about 770 texts in a file that every Haaland
  update also changes. Each update can conflict with it. It is a small fork
  to maintain, not a setting.
- It can be done in parts. The room screen and the texts every device
  shares are about 160 texts; each device family (TV, air conditioner,
  vacuum, coffee machine, camera) is 50 to 120 more. A family that is left
  out stays Turkish, its tile's second line included.
- Room, device and routine names are the household's own data, not panel
  text. They are renamed in the data files or in the routine editor
  ([jobs.md, job 3](jobs.md#job-3-rename-and-reorder)), and a rename
  changes what voice understands. The preview pictures come from a fake
  home whose names stay Turkish ("Salon", "Sol lambader", "İyi geceler"):
  say that before showing them, or the translation looks unfinished.
- Labels of the controls inside a sheet ("Parlaklık", "Kapat" in a routine
  step) and error sentences come from the server and the drivers. After a
  panel-only translation they are still Turkish
  ([Server-side texts](#server-side-texts)).
- Translating the panel does not translate voice. The voice grammar
  (`ev/komut_ev.py`) understands Turkish commands and a fixed set of
  English patterns ("turn off the lights", "volume up"), not free English,
  and the server's spoken and written answers stay Turkish.

Ask: which language; the whole panel or which areas; whether Turkish
control labels and error details are acceptable.

## Where the texts are

| Place | Rows | Examples |
|---|---|---|
| Static body and head | 6 `html` | `<title>Ev</title>`, `aria-label="Odalar"`, `<h2>Kroki</h2>`; also `<html lang="tr">`, which is not a row |
| CSS | 1 `css` | `content:"Rutinler"` in the wide-layout section |
| Script: display text | about 760 `text` | section titles in `BOLUMLER`, tile sublines, sheet texts, toasts, `aria-label`s |
| Script: lower-case fragments | about 80 `check` | `" dk "`, `"kapat"` in an `aria-label`, `" kapanacak"` after a clock time |
| Script: patterns | about 50 `regex` | `EVDE_DEGIL`, the patterns in `okunurHata`, `ODA_IKONU` |
| Server, per request | not in the file | control labels (`etiket`), choice labels (`oneriler`), error sentences (`hata`), routine results |
| The household's data | not in the file | device names (`ad`), room names, routine titles |

## Areas of the file

```
python3 SKILL_DIR/scripts/panel_strings.py sections ev/panel.html
```

It prints one line per script section, in file order: `lines`, `text`
rows, `check` rows, section name. A section is what follows a
`// --- name ---` comment. Line numbers move with every edit that adds a
line; take them from this output, never from this page.

| Area | Sections, in file order | Rows (text + check) |
|---|---|---|
| Static page | the `html` and `css` rows: every line before the script | 7 |
| Room screen and shared texts | from `ev agi, erisim duzeyi, kapali ekran` to `kutucuklar`; and from `vurgu` to the end (`kroki`, `sahne`, `oda ekrani`, `odalar yapragi`, `rutinler`, `sayfa`) | about 185 |
| Sheet frame, light sheet, generic controls | from the first `yaprak` to `ozel yerlesimler`; `genel cihaz yapragi` | about 30 |
| TV | `televizyon yapragi` | about 75 |
| Air conditioner | from `klima` to the `yaprak` that follows it | about 115 |
| Vacuum | `supurge` | about 135 |
| Coffee machine | from `kahve makinesi` to `bakim ve sayaclar` | about 120 |
| Allow list, admin only | `cihaz izinleri` | about 60 |
| Camera | `kamera` | about 55 |
| Unreachable device, connection sheet | `bagli olmayan / ulasilamayan`, `baglanti yapragi` | about 25 |
| Routine list and editor | `rutin listesi ve duzenleyici` | about 45 |

The section names `yaprak` (sheet) and `kutucuk` (tile) occur more than
once; each belongs to the device section above it. A device family holds
its own tile. Leave the family out and its tile keeps Turkish text on the
room screen: in the demo "Uykuda" on the coffee tile and "Şarjı doldu" on
the vacuum tile.

Take the rows of an area by its line ranges, or one section by name. The
first command is the static page plus the room screen (from line 1 to the
end of `kutucuklar`, and from `vurgu` to the end):

```
python3 SKILL_DIR/scripts/panel_strings.py list ev/panel.html --lines 1-3376,9745-11064
python3 SKILL_DIR/scripts/panel_strings.py list ev/panel.html --section kutucuklar
```

## What must stay Turkish

Changing any of these breaks the page or its contract with the server,
usually without an error message:

- Keys and values the server sends or expects: `kimlik`, `ad`, `oda`, `tur`,
  `eylemler`, `durum`, `deger`, `hata`, `tamam`, action names (`ac`, `kapat`,
  `parlaklik`, `ses`, `mod`, ...), state values (`kopuk`, `kapali`,
  `sogutma`, ...), access levels (`yonetici`, `izinli`, `misafir`).
- Request paths (`/cihazlar`, `/eylem/`, `/odalar`, ...).
- CSS class names and element ids, in CSS and in script alike.
- Icon names (keys of `IK`), section keys (first element of each pair in
  `BOLUMLER`), `localStorage` keys (`ev.durumlar`, `ev.oda`, `ev.ipucu`).
- Function and variable names. Tests look functions up by name.
- Patterns that match server text: `EVDE_DEGIL`, the patterns in
  `okunurHata`, the vacuum and coffee state patterns. They must keep
  matching what the server sends.
- Haptic kinds passed to `dokunus`: `hafif`, `tut`, `ates`, `basari`, `hata`.
- Brand and product words in `text` rows: `Samsung`, `Soundbar`,
  `CleanGenius`, `iPhone`, `Android`.

The helper lists none of the identifiers and never writes into a `regex`
row. `compare` reports any identifier that changed anyway.

## Procedure

`SKILL_DIR` and `WORK` are as in SKILL.md. Run from the checkout root.

1. Keep the untouched file to compare against.

   ```
   git show HEAD:ev/panel.html > WORK/panel.before.html
   ```

   Without a repository (`fatal: not a git repository`), copy the file
   before the first edit instead:

   ```
   cp ev/panel.html WORK/panel.before.html
   ```

2. Print the worklist of the areas the human chose (leave `--lines` out for
   the whole file):

   ```
   python3 SKILL_DIR/scripts/panel_strings.py list ev/panel.html --lines 1-3376,9745-11064 > WORK/panel-strings.tsv
   ```

   Each row has five tab-separated columns: line, kind, section, function,
   text. A summary of the whole file goes to stderr, for example
   `check: 83, css: 1, html: 6, regex: 47, text: 762; 3885 identifier-like
   literals left alone`.

   | Kind | Meaning | Do |
   |---|---|---|
   | `html`, `css` | static texts | translate |
   | `text` | display text in script | translate, except brand words |
   | `check` | lower-case ASCII words in a display position | open the line. A fragment of a sentence: translate. A value: leave |
   | `regex` | a pattern that matches Turkish text | never a row to translate; see step 5 |

3. Write each translation as a sixth column of its row, after one more
   tab. Rows you leave without a sixth column are skipped. Rules:

   - The text column is source text. Do not change the first five columns.
   - Outer spaces are kept for you: for the row ` Yana sürükle: parlaklık`
     write `Swipe sideways: brightness`.
   - A double quote inside a script row is written `\"`.
   - The same Turkish word can need two translations ("Kapalı" is "off"
     for a lamp and "closed" for a valve). That is why rows are per place.
     Where one translation fits every place, a dictionary row does them
     all: `*`, `text`, two empty columns, the Turkish text, the
     translation. It applies to `text`, `html` and `css` rows only, and
     to the whole file, the areas you left out included.
   - A row that starts with a space or an apostrophe is the tail of a
     sentence that code puts together. Read
     [Sentences built in code](#sentences-built-in-code) before filling it.

4. Write them into the file, then check:

   ```
   python3 SKILL_DIR/scripts/panel_strings.py apply WORK/panel-strings.tsv ev/panel.html
   python3 SKILL_DIR/scripts/panel_strings.py compare WORK/panel.before.html ev/panel.html
   ```

   `apply` prints `wrote N literal(s) to ev/panel.html; ...`. It can be run
   again after you fill more rows: rows written earlier are counted as
   `already written`. Exit code 1 lists rows it did not find (`NOT FOUND`):
   the line was edited by hand meanwhile; make a fresh list. Exit code 2
   (`REFUSED`) means a translation would break the script, and nothing was
   written. `--dry-run` writes nothing.

   `compare` must end with `identifier-position literals changed: 0` and
   exit code 0. [Reading the output of compare](#reading-the-output-of-compare)
   explains the rest.

5. Do the edits that are not rows, by hand:

   - sentences built in code (next section);
   - numbers, dates and letter case (the section after it);
   - `<html lang="tr">` at the top of the file, and `"lang": "tr"` in
     `MANIFEST` in `ev/sunucu.py` (a Python change: the whole test suite
     runs in stage 6). Leave `KILIT_SAYFASI` in the same file alone unless
     the server texts are translated too;
   - `ODA_IKONU` and `RUTIN_IKONU` guess an icon from Turkish words in a
     room or routine name. Add the new language's words to the patterns
     (`/yatak|bedroom/`), keep the Turkish ones. Every other pattern
     tests text that comes from the server: leave it.

   Run `compare` again after these.

6. Run the panel tests (SKILL.md stage 6), update the pinned texts
   ([below](#tests-that-pin-turkish-text)), and take the pictures
   ([below](#pictures-to-take)).

## Sentences built in code

Turkish puts suffixes after a value; the code glues them on. Such a
sentence cannot be translated by filling rows: the words need another
order, which is an edit of the code line. List the tails:

```
awk -F'\t' '$2 != "regex" && $5 ~ /^[ \x27]/' WORK/panel-strings.tsv | cut -f1,4,5
```

About 90 rows in the whole file. Many work as they are (`" dk önce"` can
become `" min ago"`). The ones that need a code edit are built by these
functions:

| Function (section) | Builds | In another language |
|---|---|---|
| `beriYazisi` (`zaman yazilari`), `supurgeBeri` (`supurge`) | "21.40'tan beri", "dünden beri", "3 gündür": a clock time, an apostrophe and a suffix from `ABLATIF` and `sonSoz` | rewrite the `return` lines: `return "since " + saatYaz(t);`, `"for " + gun + " days"` |
| `klimaSaatte` and the line `klimaSaatte(t) + " kapanacak"` in `klimaYapragi` | "02.30'da kapanacak" | return the bare time; move the words in front: `"Turns off at " + klimaSaatte(t)` |
| `zamanYazisi` (`zaman yazilari`) | "Gün batımından 15 dk önce", "Her gece 01.30", "Hafta içi · gün batımında": `"nda"` and `"ndan "` are glued to the noun | rewrite the line that builds `yazi` and the `"Her " + dilim` line |
| `supurgeBulunma` (`supurge`) | "Mutfak'ta": a locative suffix on a room name, followed by `" bekliyor"`, `" durdu"` in `supurgeYapragi` | make it return `"in " + ad`, or rewrite its three callers |
| `yonelme` (`kahve makinesi`) | "Sabah'a dön": a dative suffix on a favourite's name, in `kahveYapragi` | rewrite the caller: `"Back to " + ilkFav.ad` |
| `kelvinAdi` (`ton eylemleri`) | "Sıcak – doğal arası": a range between two tone names | reword the `return`; a test pins its output |

Rules for such an edit:

- Keep every identifier that was on the lines. `compare` reports one that
  went missing.
- Keep the function's name, arguments and the kind of value it returns.
- A helper that only served the suffix (`ABLATIF`, `sonSoz`) may stay
  unused. Do not delete it: a later update may touch it and conflict.

## Numbers, dates and letter case

| Code | What it does | For another language |
|---|---|---|
| `yuzde` | "%60", percent sign first | change the helper, not its callers |
| `derece`, `watt` | decimal comma: "22,5°", "0,4 W" | change the helper; a test pins the output of `watt` |
| `saatYaz` | "21.40", a dot between hours and minutes | change the helper |
| `binlik`, `toLocaleDateString("tr-TR", ...)` | Turkish number grouping and month names | replace the locale tag |
| `GUN_ADI` | short day names | they are `text` rows: translate the values, keep the keys |
| `buyukBas`, and the tags `"tr"` in `toLocaleLowerCase("tr")` and `toLocaleUpperCase("tr")` | Turkish letter case: with `"tr"`, "i" capitalises to "İ" and "I" lower-cases to "ı" | replace the tag where the text is in the new language. Keep `"tr"` where the line lower-cases a household or server name to test it against a Turkish pattern (`ipucuIkonu`, `supurgeBulunma`, `kahveSuMu`) |

`compare` prints how many `"tr"` and `"tr-TR"` tags remain; the stock file
has 36.

## Reading the output of compare

```
identifier-position literals changed: 2
  ident	old line 3236	'ses_kis' -> 'volume_down'
  ident	old line 3249	'soluk' -> gone (the lines around it were rewritten)
regex literals changed: 1
  regex	old line 1486	/^ev a[gğ][iı]nda de[gğ]ilim/ -> /x^ev .../
html rows: 6 before, 0 unchanged
css rows: 1 before, 0 unchanged
text rows: 762 before, 344 unchanged
check rows: 83 before, 63 unchanged (many stay on purpose)
  same	old line 2243	text	dünden beri
  ... 343 more (raise --show)
locale tags "tr" / "tr-TR" still in the script: 36
```

- `ident` lines: a literal that was NOT display text in the old file
  changed or vanished. The line number is in the file from step 1. Open
  that line there and in the edited file, and put the identifier back.
  Exit code 1 as long as one is listed. A display word that also exists
  as an identifier (`"kapat"` in an `aria-label`) is not listed when you
  translate it: the check goes by position, not by word.
- `regex` lines: a pattern changed. Fine when you added words to
  `ODA_IKONU` or `RUTIN_IKONU`; a mistake anywhere else. They do not
  change the exit code.
- `unchanged` counts say how much is left. `--show 50` lists more of the
  rows. Rows of areas the human left out stay in the count.

`compare` does not know whether a translation is right or fits the
screen. The pictures do.

## Tests that pin Turkish text

Some panel tests assert that a particular Turkish text or code line is
there, because each one fixed a wording problem. With every `text` row
changed, eleven tests of the quick set failed and nothing else in
`ev/tests`:

| Test | Pins |
|---|---|
| `test_panel.py::test_sayfa_ham_hatayi_ana_gorunume_koymaz` | "Teknik ayrıntı" |
| `...::test_sayfa_zamanli_rutini_ayirir_ve_atlanan_adimi_hata_saymaz` | "Kendiliğinden çalışır" |
| `...::test_sayfa_kamerayi_genel_kart_olarak_cizmez` | "Yalnız izinli cihazlar görür" |
| `...::test_sayfa_supurge_yapragi_robotun_haritasini_ve_tek_ana_karti_cizer` | code lines with "Seçili odaları temizle", "Bütün evi temizle", "Görevi bitir", "Yarım işi bitir", "Hata kodu " |
| `...::test_sayfa_cihaz_izinlerini_yalniz_yoneticiye_acar` | `acilir("Adresini yazarak ekle"` |
| `...::test_sayfa_kahveyi_yalniz_basili_tutunca_baslatir` | "Fincan yerinde mi?", "İki fincan da yerinde mi?" |
| `test_panel_metinler.py::test_kelvin_yerine_hazir_tonun_adi` | the output of `kelvinAdi`, run in Node: "Sıcak – doğal arası", "Doğal – soğuk arası" |
| `...::test_ev_disi_seridi_sunucuyu_ozne_yapar` | "yine çalışır", "Ev ağında değilim" |
| `...::test_soundbar_caliyorsa_calan_ve_durdur` | "Çalan: ", "Yayını durdur" |
| `...::test_temizleyici_kutucugu_insan_diliyle` | the code `"Hava " + havaDurumu(` |
| `...::test_guc_olcumu_okunur_birimle` | `guc_w: ["Güç", watt]`, `watts: ["Güç", watt]`; the output of `watt` ("0,4 W") |

A test stops at its first failing line; after you fix one literal the same
test can fail at its next one. When a translation makes such a test fail:

1. Read the test and its docstring. Find what it protects: a text exists,
   a text is absent from the main view, a function contains a call, a
   function returns a name instead of a number.
2. A pinned text: change the expected literal to your translation.
3. A pinned code line (`"Hava " + havaDurumu(`): change the literal to the
   line as it now reads. If you reordered the sentence, the pin still has
   to name the same call.
4. A pinned output (`kelvinAdi`, `watt`): the test runs the function. Put
   the values the translated function returns for the same inputs. Keep
   the list of inputs and the number of cases. If the new output would no
   longer show what the test protects (a tone name, not a Kelvin number),
   the translation is wrong, not the test.
5. An assertion that a text is NOT there (`assert "Ev ağında değilim" not
   in ciz`) keeps passing after a translation and then protects nothing.
   Search the two test files for `not in` with a Turkish text and move
   those literals to your translation as well.
6. Never delete the test, skip it, or loosen an assertion. Make these
   changes in the same commit as the translation, and name every changed
   literal in the summary to the human.

`ev/tests/test_panel.py` also checks that `EVDE_DEGIL` in the page still
matches the server's sentence. That one fails only if the pattern or the
server text was touched; restore the pattern.

## Pictures to take

Text length is the risk: a tile name or a pill that fitted in Turkish may
clip at 390 px. For each area that was translated, take and open (ids are
the demo's; the `--js` calls open views that have no device id):

| Area | Helper options |
|---|---|
| Room screen | no option, both sizes; `--full --sizes 390x844`; `--room mutfak` |
| Light sheet, generic sheet | `--open sol_lambader`; `--room mutfak --open demlik` |
| TV, air conditioner | `--open tv`; `--open klima` |
| Vacuum, coffee machine | `--room mutfak --open supurge`; `--room mutfak --open kahve` |
| Camera | `--open kamera_salon` |
| Unreachable device | `--open sari_lamba` |
| All rooms, connections | `--js "odalarYapragi()"`; `--js "baglantiYapragi()"` |
| Allow list | `--js "erisimYapragi()"` |
| Routine list, editor | `--js "rutinlerYapragi()"`; `--js "rutinDuzenle(Object.keys(rutinBilgisi)[0])"` |
| Away banner | demo state `{"ev_agi":"baska_ag"}` (SKILL.md stage 4), then no option |

Plus the guest and embedded pictures of SKILL.md stage 7. Sheets are
enough at 390x844. The closed screens (`kapaliGoster`) and toasts cannot
be photographed with the helper; read those rows twice instead.

## Server-side texts

These reach the page in Turkish after a panel-only translation:

| Text | Source | Note |
|---|---|---|
| Labels of sheet controls, choice names, the action line of a routine step | `_TABLO` in `ev/panel_bilgi.py`; each driver's `EYLEM_BILGI` | also used by `ev/degisen.py` for the "what changed" line after a voice command, and pinned by `ev/tests/test_panel_bilgi.py` |
| Error sentences | drivers and `ev/sunucu.py` | the page shows them under "Teknik ayrıntı" (technical detail) or in a toast |
| The lock page | `KILIT_SAYFASI` in `ev/sunucu.py` | a guest in lock mode sees only this |
| Routine run results, weather sentence | server | spoken by voice as well |

Translating these is a change to server code with its own tests. It was
not tried while writing this skill. Do it only if the human asks, one file
at a time, with the full test suite (SKILL.md stage 6).

## What was tried

In scratch copies, on the demo:

- Every `text`, `html` and `css` row (769 literals) replaced with a marked
  copy of itself through `apply`. `compare` reported no identifier change;
  the room screen and the TV, air-conditioner, light, vacuum, coffee and
  generic sheets drew without a `PROBLEM:` line; the eleven tests above
  failed and the rest of `ev/tests` passed. This proves the mechanics, not
  a translation.
- An English translation of about 450 rows (everything except the vacuum,
  coffee, allow-list and camera areas) through `apply`, with the
  `beriYazisi`, `klimaSaatte` and "kapanacak" code edits. `compare`
  reported no identifier change; six of the eleven tests failed. In a
  second copy without a repository, the room-screen area alone: three
  tests failed, and after the `kelvinAdi` edit and five moved test
  literals the quick set passed again. The room
  screen, the routine list and the routine editor were looked at: English
  texts were shorter than the Turkish ones and nothing clipped. The
  routine list showed "Sunsetndan 15 dk önce": the row "Gün batımı" was
  filled and `zamanYazisi` was not rewritten. That is what a sentence built
  in code looks like when only its rows are translated.
- A deliberately renamed action name and class name: `compare` listed both
  with their lines and exited 1.

Not tried: a complete translation that a household then used; any language
with longer words than English; a right-to-left language.
