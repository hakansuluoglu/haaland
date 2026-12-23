#!/usr/bin/env python3
"""Worklist, apply step and safety check for translating ev/panel.html.

The panel mixes about 850 Turkish display strings with thousands of Turkish
IDENTIFIERS (action names, state keys, CSS classes, routes). Translating an
identifier breaks the panel silently. This script separates the two.

    python3 panel_strings.py sections ev/panel.html         # rows per area
    python3 panel_strings.py list ev/panel.html > work.tsv  # the worklist
    python3 panel_strings.py list ev/panel.html --lines 3062-3376
    python3 panel_strings.py apply work.tsv ev/panel.html   # write them in
    python3 panel_strings.py compare OLD.html ev/panel.html # after editing

`list` prints one tab-separated row per literal:
    line, kind, section, function, text
  text   display text: translate it
  check  lowercase plain-ASCII words in a display position: read the line,
         translate only if a human sees it ("kapat" in an aria-label is
         text; "cevap vermedi" compared with a server sentence is not)
  regex  a pattern that matches Turkish text (a server sentence, or words
         in room/routine names): never applied; extend or keep it by hand
  css    text in a CSS `content:` rule        html  text in the static body
`section` is the `// --- name ---` comment the row sits under, `function`
the top-level function or table it sits in.

`apply` reads worklist rows that carry a SIXTH column, the translation, and
writes each into the file in place of the text, inside the same quotes. It
keeps the original's leading and trailing spaces. Rows without a sixth
column are skipped. A row whose line is `*` is a dictionary entry: it goes
into every `text`, `html` and `css` row with exactly that text. The
translation is source text: write a double quote as \\" in a script row.
Exit code: 0 all written, 1 some rows were not found (listed; the rest was
written), 2 a translation was refused or a file could not be read (nothing
written).

`compare` reads the file before and after and reports:
  - every literal in an IDENTIFIER position that changed or vanished, with
    its line in the old file (each one is a broken identifier);
  - regex literals that changed (review each);
  - how many display rows are still unchanged (not translated yet);
  - locale tags ("tr", "tr-TR") still in the script.
Exit code of `compare`: 0 when no identifier changed, 1 otherwise.

The classification is a heuristic over this one file's coding style
(double-quoted strings, the helpers el/dugme/ikon). It is a worklist, not
a proof: read each `check` row in context. Standard library only.
"""
import argparse
import collections
import difflib
import re
import sys

# Code that makes the NEXT string literal an identifier, not display text.
STRUCTURAL_TAIL = re.compile(
    r"(?:\b(?:el|dugme|ikon|kutuKur|iste|dokunus|yaprakAc|izleyicileriBirak"
    r"|svgEkle|svgYol|matchMedia|typeof)\s*\(?"
    r"|\$\("
    r"|\.(?:setAttribute|getAttribute|removeAttribute|hasAttribute|add|remove"
    r"|toggle|contains|closest|querySelector|querySelectorAll|matches"
    r"|addEventListener|removeEventListener|setProperty|getPropertyValue"
    r"|removeProperty|getItem|setItem|removeItem|indexOf|createElement"
    r"|createElementNS|test|exec|split|join|replace|startsWith|endsWith"
    r"|toLocaleUpperCase|toLocaleLowerCase|toLocaleDateString|localeCompare"
    r"|getElementById)\("
    r"|(?:===|!==|==|!=)"
    r"|\bcase"
    r"|\b(?:className|type|method|cache|mode|inputMode|autocomplete|role"
    r"|sinif|tur|tip|grup|durum|hal|ikon|simge)\s*[:=]"
    r"|\bin)\s*$")
# el("div", "class list", ...) and dugme("class list", ...): 2nd / 1st arg.
CLASS_ARG_TAIL = re.compile(r'\b(?:el|svgEkle)\("[^"]*",\s*$')
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
TYPOGRAPHIC = set("…—–·“”’‘°")
DISPLAY_KINDS = ("text", "check", "css", "html")

Row = collections.namedtuple("Row", "line kind value start end section function")
Token = collections.namedtuple("Token", "line kind value start end before after")


def split_page(page):
    """Offsets of the three parts of the single-file panel."""
    style_start = page.index("<style>")
    style_end = page.index("</style>")
    script_start = page.index("<script>", style_end) + len("<script>")
    script_end = page.rindex("</script>")
    return {"css": (style_start, style_end),
            "html": (style_end, script_start - len("<script>")),
            "js": (script_start, script_end)}


def js_tokens(page, first, last):
    """Yield a Token for every string and regex literal of page[first:last],
    skipping comments. kind: "str" | "regex". start and end are offsets in
    the page of the text between the delimiters; before and after are the
    rest of the literal's own line."""
    code = page
    i, n, line = first, last, page.count("\n", 0, first) + 1
    line_start = page.rfind("\n", 0, first) + 1
    last_significant = ""
    while i < n:
        ch = code[i]
        if ch == "\n":
            line += 1
            line_start = i + 1
            i += 1
        elif code.startswith("//", i):
            end = code.find("\n", i, n)
            i = n if end < 0 else end
        elif code.startswith("/*", i):
            end = code.find("*/", i + 2, n)
            end = n if end < 0 else end + 2
            line += code.count("\n", i, end)
            if "\n" in code[i:end]:
                line_start = code.rfind("\n", i, end) + 1
            i = end
        elif ch in "\"'`":
            start, j, first_line = i, i + 1, line
            while j < n and code[j] != ch:
                if code[j] == "\\":
                    j += 1
                if j < n and code[j] == "\n":
                    line += 1
                j += 1
            yield Token(first_line, "str", code[start + 1:j], start + 1, j,
                        code[line_start:start], rest_of_line(code, j + 1, n))
            last_significant = ch
            i = j + 1
        elif ch == "/" and last_significant in "(,=:[!&|?{};\n":
            start, j, in_class = i, i + 1, False
            while j < n and code[j] != "\n":
                if code[j] == "\\":
                    j += 2
                    continue
                if code[j] == "[":
                    in_class = True
                elif code[j] == "]":
                    in_class = False
                elif code[j] == "/" and not in_class:
                    break
                j += 1
            yield Token(line, "regex", code[start + 1:j], start + 1, j,
                        code[line_start:start], rest_of_line(code, j + 1, n))
            last_significant = "/"
            i = j + 1
        else:
            if not ch.isspace():
                last_significant = ch
            i += 1


def rest_of_line(code, position, limit):
    end = code.find("\n", position, limit)
    return code[position:limit if end < 0 else end]


def has_letters(text):
    return bool(WORD.search(text))


def looks_like_text(text):
    """Certainly display text: non-ASCII letters, typographic marks, or a
    capitalised word."""
    if any(ord(c) > 127 and (c.isalpha() or c in TYPOGRAPHIC) for c in text):
        return True
    return bool(re.match(r"^[\s\W]*[A-Z][a-z]", text))


CSS_VALUE = re.compile(r"\b(translate|scale|rotate|calc|cubic-bezier|ease"
                       r"|opacity|transform|use strict)\b")
JOINED = re.compile(r"(?:[?:+]|\|\||&&)\s*$")
PATH_DATA = re.compile(r"^[Mm]\s*-?[\d.]")


def classify(value, before, after, classes, line_has_text, keys=()):
    """"text" | "check" | None (identifier, path, class list, noise)."""
    if not has_letters(value):
        return None
    if after.startswith(".indexOf("):                     # a letter table
        return None
    if value in keys:                  # names a row of a table in the script
        return None
    if CSS_VALUE.search(value) and not looks_like_text(value):
        return None
    if PATH_DATA.match(value):                            # SVG path data
        return None
    if value.startswith("/") or value.startswith("--") or value.startswith("#"):
        return None
    if re.fullmatch(r"[A-Z][a-z]+(?:-[A-Z][a-z]+)+", value):  # HTTP header name
        return None
    tail = before.rstrip()
    structural = bool(STRUCTURAL_TAIL.search(tail + " ")) \
        or bool(CLASS_ARG_TAIL.search(before))
    words = value.split()
    if words and all(re.fullmatch(r"[a-z][\w-]*", w) and w in classes
                     for w in words) and not looks_like_text(value):
        if structural or len(words) > 1 or not line_has_text:
            return None
    if structural and not looks_like_text(value):
        return None
    if looks_like_text(value):
        return None if structural and re.fullmatch(r"[A-Za-z-]+", value) else "text"
    if re.fullmatch(r"[a-z0-9_]+", value) and "_" in value:
        return None                                       # snake_case id
    if " " in value.strip() and re.search(r"[a-z]{2}", value):
        return "check"
    glued = after.lstrip().startswith("+")
    # a lone lowercase word counts when it is glued to display text: a
    # ternary branch or a "+" operand ((x ? "kapat" : "aç"), "ev " + ad) ...
    if line_has_text and re.fullmatch(r"\W*[a-z]{2,}\W*", value) and \
            (JOINED.search(tail) or glued):
        return "check"
    # ... or when it carries its own space and is added to something
    # (saat + " kapanacak"): a sentence fragment, whatever else is on the line
    if value != value.strip() and re.fullmatch(r"\s*[a-z]{2,}\s*", value) and \
            (tail.endswith("+") or glued):
        return "check"
    return None


def owners(page, first, last):
    """Per line of the script: (section, function). Section is the name in
    the last `// --- name ---` comment, function the top-level function or
    table the line belongs to."""
    result = {}
    section, function = "(top)", "-"
    line = page.count("\n", 0, first) + 1
    for text in page[first:last].split("\n"):
        mark = re.match(r"// --- ?(.*?)(?: ---.*)?$", text)
        if mark:
            section = re.split(r"[:(]", mark.group(1))[0].strip() or section
            function = "-"
        else:
            start = re.match(r"(?:async\s+)?function\s+([\w$]+)"
                             r"|(?:const|let|var)\s+([\w$]+)", text)
            if start:
                function = start.group(1) or start.group(2)
        result[line] = (section, function)
        if text.startswith("}"):
            function = "-"
        line += 1
    return result


class Scan:
    """Everything the commands need to know about one panel file."""

    def __init__(self, page):
        self.page = page
        parts = split_page(page)
        css_start, css_end = parts["css"]
        css = page[css_start:css_end]
        classes = set(re.findall(r"\.([a-zA-Z][\w-]*)", css))
        line_of = lambda position: page.count("\n", 0, position) + 1
        rows = []
        for match in re.finditer(r'content:"((?:[^"\\]|\\.)*)"', css):
            if has_letters(match.group(1)):
                start = css_start + match.start(1)
                rows.append(Row(line_of(start), "css", match.group(1), start,
                                css_start + match.end(1), "css", "-"))
        html_start, html_end = parts["html"]
        html = page[html_start:html_end]
        found = [(html_start, m) for m in re.finditer(
            r'>([^<>]+)<|(?:aria-label|title|placeholder)="([^"]*)"', html)]
        title = re.search(r"<title>([^<]*)</title>", page)
        if title:
            found.append((0, title))
        for offset, match in found:
            group = 1 if match.group(1) is not None else 2
            raw = match.group(group)
            value = raw.strip()
            if has_letters(value):
                start = offset + match.start(group) + raw.index(value)
                rows.append(Row(line_of(start), "html", value, start,
                                start + len(value), "html", "-"))
        js_start, js_end = parts["js"]
        self.js = page[js_start:js_end]
        self.js_first_line = line_of(js_start)
        self.tokens = list(js_tokens(page, js_start, js_end))
        owner = owners(page, js_start, js_end)
        # capitalised keys of object tables ("  Cappuccino: {...}"): a literal
        # equal to one is a lookup key, not a text
        keys = set(re.findall(r"^\s+([A-Z][A-Za-z]+):\s*\{", self.js, re.M))
        text_lines = {t.line for t in self.tokens if t.kind == "str"
                      and looks_like_text(t.value)
                      and not PATH_DATA.match(t.value)}
        # kind of every token: "text" | "check" | "regex" | "ident" | None
        self.kinds = []
        for token in self.tokens:
            section, function = owner.get(token.line, ("(top)", "-"))
            if token.kind == "regex":
                self.kinds.append("regex")
                if any(ord(c) > 127 for c in token.value) \
                        or re.search(r"[a-z]{4}", token.value):
                    rows.append(Row(token.line, "regex", token.value,
                                    token.start, token.end, section, function))
                continue
            kind = classify(token.value, token.before, token.after, classes,
                            token.line in text_lines, keys)
            if kind:
                rows.append(Row(token.line, kind, token.value, token.start,
                                token.end, section, function))
            elif has_letters(token.value) and not PATH_DATA.match(token.value):
                kind = "ident"
            self.kinds.append(kind)
        rows.sort(key=lambda row: (row.line, row.start))
        self.rows = rows


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def in_ranges(line, ranges):
    return not ranges or any(low <= line <= high for low, high in ranges)


def parse_ranges(text):
    ranges = []
    for item in (text or "").split(","):
        if not item.strip():
            continue
        low, _, high = item.partition("-")
        ranges.append((int(low), int(high or low)))
    return ranges


def command_list(options):
    scan = Scan(read(options.file))
    ranges = parse_ranges(options.lines)
    counts = collections.Counter(row.kind for row in scan.rows)
    for row in scan.rows:
        if options.kind and row.kind != options.kind:
            continue
        if not in_ranges(row.line, ranges):
            continue
        if options.section and options.section != row.section:
            continue
        print("%d\t%s\t%s\t%s\t%s" % (row.line, row.kind, row.section,
                                      row.function, row.value))
    print("# %s; %d identifier-like literals left alone"
          % (", ".join("%s: %d" % item for item in sorted(counts.items())),
             sum(1 for kind in scan.kinds if kind == "ident")), file=sys.stderr)
    return 0


def command_sections(options):
    """Rows to translate per script section, in file order."""
    page = read(options.file)
    scan = Scan(page)
    js_start, js_end = split_page(page)["js"]
    owner = owners(page, js_start, js_end)
    lines = page.split("\n")
    spans = []                       # [first line, last line, name]
    for line in sorted(owner):
        name = owner[line][0]
        if spans and spans[-1][2] == name and spans[-1][1] == line - 1 \
                and not lines[line - 1].startswith("// ---"):
            spans[-1][1] = line
        else:
            spans.append([line, line, name])
    print("lines\ttext\tcheck\tsection")
    static = collections.Counter(r.kind for r in scan.rows)
    print("-\t%d\t0\t(static: html and css rows)" % (static["html"] + static["css"]))
    for first, last, name in spans:
        inside = collections.Counter(r.kind for r in scan.rows
                                     if first <= r.line <= last)
        print("%d-%d\t%d\t%d\t%s" % (first, last, inside["text"],
                                     inside["check"], name))
    return 0


def unescaped(text, quote):
    return re.search(r"(?<!\\)(?:\\\\)*" + re.escape(quote), text) is not None


def refuse(row, new, page):
    """Why this translation cannot be written into this row, or None."""
    if row.kind == "regex":
        return "a regex row is never applied; edit the pattern by hand"
    if "\n" in new or "\r" in new:
        return "a translation is one line"
    if row.kind == "html":
        if "<" in new or ">" in new or '"' in new:
            return 'no <, > or " in a static text'
        return None
    quote = '"' if row.kind == "css" else page[row.start - 1]
    if unescaped(new, quote):
        return "write the quote %s as \\%s" % (quote, quote)
    if new.endswith("\\") and not new.endswith("\\\\"):
        return "a translation cannot end with a single backslash"
    return None


def command_apply(options):
    page = read(options.file)
    scan = Scan(page)
    wanted, skipped = [], 0
    for number, raw in enumerate(read(options.map).split("\n"), 1):
        if not raw.strip() or raw.startswith("#"):
            continue
        cells = raw.split("\t")
        if len(cells) < 6 or not cells[5].strip():
            skipped += 1
            continue
        if cells[0] != "*" and not cells[0].isdigit():
            print("map line %d: the first column must be a line number or *"
                  % number, file=sys.stderr)
            return 2
        wanted.append((number, cells[0], cells[1], cells[3], cells[4],
                       cells[5].strip()))

    def padded(row, new):
        lead = row.value[:len(row.value) - len(row.value.lstrip())]
        trail = row.value[len(row.value.rstrip()):]
        return lead + new + trail

    free = {index: row for index, row in enumerate(scan.rows)}
    edits, missing, refused, done_before = [], [], [], 0

    def take(index, new, number):
        row = free.pop(index)
        why = refuse(row, new, page)
        if why:
            refused.append("map line %d (panel line %d): %s" % (number, row.line, why))
        else:
            edits.append((row.start, row.end, padded(row, new)))

    later = []
    for item in wanted:                       # 1: rows found on their line
        number, line, kind, function, text, new = item
        if line == "*":
            later.append(item)
            continue
        hit = [i for i, r in free.items() if r.line == int(line)
               and r.kind == kind and r.value == text]
        if hit:
            take(hit[0], new, number)
        else:
            later.append(item)
    for number, line, kind, function, text, new in later:
        if line == "*":                       # 3: dictionary entries
            hit = [i for i, r in free.items() if r.value == text
                   and r.kind in ("text", "html", "css")]
            for index in hit:
                take(index, new, number)
            if hit:
                continue
            if any(t.value.strip() == new for t in scan.tokens + scan.rows):
                done_before += 1
            else:
                missing.append((number, line, text))
            continue
        # 2: the file moved since the list was made: same function, same text
        hit = [i for i, r in free.items() if r.kind == kind
               and r.function == function and r.value == text]
        if hit:
            take(min(hit, key=lambda i: abs(free[i].line - int(line))), new, number)
        elif any(t.line == int(line) and t.value.strip() == new
                 for t in scan.tokens + scan.rows):
            done_before += 1                  # written by an earlier run
        else:
            missing.append((number, line, text))

    if refused:
        for line in refused:
            print("REFUSED " + line, file=sys.stderr)
        print("nothing written", file=sys.stderr)
        return 2
    for start, end, new in sorted(edits, reverse=True):
        page = page[:start] + new + page[end:]
    target = options.out or options.file
    if edits and not options.dry_run:
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(page)
    print("%s %d literal(s)%s; %d already written by an earlier run; "
          "%d row(s) without a translation skipped; %d not found"
          % ("would write" if options.dry_run else "wrote", len(edits),
             "" if options.dry_run else " to " + target, done_before, skipped,
             len(missing)))
    for number, line, text in missing:
        print("  NOT FOUND map line %d: line %s\t%s" % (number, line, text))
    return 1 if missing else 0


def command_compare(options):
    old, new = Scan(read(options.old)), Scan(read(options.new))
    old_lines, new_lines = old.js.split("\n"), new.js.split("\n")

    def by_line(scan):
        table = collections.defaultdict(list)
        for token, kind in zip(scan.tokens, scan.kinds):
            table[token.line - scan.js_first_line].append((token, kind))
        return table

    old_at, new_at = by_line(old), by_line(new)
    broken, patterns, unchanged = [], [], set()
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for i in range(i1, i2):
                unchanged.update(t.start for t, _ in old_at.get(i, ()))
            continue
        pairs_ok = (i2 - i1 == j2 - j1) and all(
            len(old_at.get(i1 + k, ())) == len(new_at.get(j1 + k, ()))
            for k in range(i2 - i1))
        if pairs_ok:                 # edited in place: literal by literal
            for k in range(i2 - i1):
                for (was, kind), (now, _) in zip(old_at.get(i1 + k, ()),
                                                 new_at.get(j1 + k, ())):
                    if was.value == now.value:
                        unchanged.add(was.start)
                    elif kind == "ident":
                        broken.append((was.line, was.value, now.value))
                    elif kind == "regex":
                        patterns.append((was.line, was.value, now.value))
            continue
        # rewritten lines: every identifier of the old block must still be
        # somewhere in the new block
        now = collections.Counter(t.value for j in range(j1, j2)
                                  for t, _ in new_at.get(j, ()))
        for i in range(i1, i2):
            for was, kind in old_at.get(i, ()):
                if now[was.value] > 0:
                    now[was.value] -= 1
                    unchanged.add(was.start)
                elif kind == "ident":
                    broken.append((was.line, was.value, None))
                elif kind == "regex":
                    patterns.append((was.line, was.value, None))

    print("identifier-position literals changed: %d" % len(broken))
    for line, was, now in broken:
        print("  ident\told line %d\t%r -> %s" % (
            line, was, repr(now) if now is not None
            else "gone (the lines around it were rewritten)"))
    print("regex literals changed: %d" % len(patterns))
    for line, was, now in patterns:
        print("  regex\told line %d\t/%s/ -> %s" % (
            line, was, "/%s/" % now if now is not None else "gone"))

    new_static = collections.Counter(r.value for r in new.rows
                                     if r.kind in ("css", "html"))
    left = collections.defaultdict(list)
    total = collections.Counter()
    for row in old.rows:
        if row.kind not in DISPLAY_KINDS:
            continue
        total[row.kind] += 1
        same = (row.start in unchanged) if row.kind in ("text", "check") \
            else new_static[row.value] > 0
        if same:
            left[row.kind].append(row)
    for kind in ("html", "css", "text", "check"):
        print("%s rows: %d before, %d unchanged%s" % (
            kind, total[kind], len(left[kind]),
            "" if kind != "check" else " (many stay on purpose)"))
    rest = left["html"] + left["css"] + left["text"]
    for row in rest[:options.show]:
        print("  same\told line %d\t%s\t%s" % (row.line, row.kind, row.value))
    if len(rest) > options.show:
        print("  ... %d more (raise --show)" % (len(rest) - options.show))

    tags = re.findall(r'"tr(?:-TR)?"', new.js)
    print('locale tags "tr" / "tr-TR" still in the script: %d' % len(tags))
    return 1 if broken else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Worklist, apply step and safety check for translating "
                    "ev/panel.html.")
    commands = parser.add_subparsers(dest="command", required=True)
    lister = commands.add_parser("list", help="print the translation worklist")
    lister.add_argument("file")
    lister.add_argument("--kind", choices=("text", "check", "regex", "css", "html"))
    lister.add_argument("--lines", metavar="A-B[,C-D]",
                        help="only rows on these lines of the file")
    lister.add_argument("--section", help="only rows under this section name")
    lister.set_defaults(run=command_list)
    sections = commands.add_parser(
        "sections", help="count the rows of each script section")
    sections.add_argument("file")
    sections.set_defaults(run=command_sections)
    applier = commands.add_parser(
        "apply", help="write the translations of a filled worklist into the file")
    applier.add_argument("map", help="worklist rows with a sixth column")
    applier.add_argument("file")
    applier.add_argument("--out", help="write here instead of over the file")
    applier.add_argument("--dry-run", action="store_true",
                         help="report only, write nothing")
    applier.set_defaults(run=command_apply)
    comparer = commands.add_parser("compare", help="check an edited copy")
    comparer.add_argument("old")
    comparer.add_argument("new")
    comparer.add_argument("--show", type=int, default=15,
                          help="how many untranslated rows to print")
    comparer.set_defaults(run=command_compare)
    options = parser.parse_args(argv)
    try:
        return options.run(options)
    except (OSError, ValueError) as error:
        print("cannot read the file: %s" % error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
