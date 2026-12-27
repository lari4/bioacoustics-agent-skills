"""Convert Raven, Audacity or BirdNET annotation tables to one event format and flag rows that cannot be right."""

import json
import re
import sys
import unicodedata
from collections import defaultdict, namedtuple
from fractions import Fraction
from pathlib import Path

BEGIN, END, OFFSET = "Begin Time (s)", "End Time (s)", "File Offset (s)"
LOW, HIGH, FILES = "Low Freq (Hz)", "High Freq (Hz)", ("Begin File", "Begin Path")
SELECTION, CHANNEL = "Selection", "Channel"
RAVEN = (OFFSET, LOW, HIGH, SELECTION, CHANNEL, *FILES)  # Read when present.
BIRDNET = ("Start (s)", "End (s)", "Confidence", "File", "Scientific name")
KEYS = "recording start_s end_s low_hz high_hz label channel score source_row".split()
NUMBERS = ("start_s", "end_s", "low_hz", "high_hz", "score")  # Floats in the output.
FORMATS = ("raven", "audacity", "birdnet")
READ = 3  # An Audacity label line is read by position: start, end and label.
LONGEST = 1000  # The characters of a number, a name, a label or a header cell.
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
LISTED = 20  # The reasons of one kind that are listed. The rest are counted.
# The kinds of reasons that can outgrow the table, as the count of the rest names
# them: three of a table, then those of a row in the order row_findings finds them.
ALIKE, LONG, DISAGREE, *OF_ROW = (
    "columns named like one that is read",
    "rows with a cell after the last column",
    "selections whose rows disagree",
    "rows that start before the recording",
    "rows whose start is not before the end",
    "rows that end past the duration",
    "rows with a frequency below zero",
    "rows with the low frequency above the high one",
    "rows with a frequency above half the sample rate",
)
# The largest size of a time in seconds, a frequency in hertz, a score and a
# whole number, each as a power of ten, and the smallest size of a number
# that is not zero, 1e-300: the float of an event is then never 0 for it.
SECONDS, HERTZ, SCORE, COUNT, SMALLEST = 10, 9, 12, 15, 300
# A number in the digits 0 to 9. float() also reads 1_000 as 1000, the digits
# of every script, and inf and nan.
NUMBER = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
# What a reader returns: why the table cannot be converted, then its events, the
# columns that were not carried, the number of rows collapsed and the findings.
# A table that is not converted has the first of these only.
FIELDS = "reasons events not_carried collapsed findings"
Table = namedtuple("Table", FIELDS, defaults=(None, None, None, ()))
# A csv field and what ends it (RFC 4180). A field is in quotes from its first
# character to its last, with a quote inside it written twice, or has no quote.
# The *+ gives nothing back: a long field would cost 150 bytes a character.
FIELD = re.compile(r'(?:"((?:[^"]|"")*+)"|([^",\r\n]*))(,|\r\n|\r|\n|\Z)')
BAD_QUOTE = "a quote is not closed, or stands in a field that is not in quotes"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def form(cell, what):
    """Return a name or a label in its one form, or None for a blank one.

    The form is compared, counted and written to the events: the text without
    the white space at its ends, in NFC. Every character of it shows, or is a
    space or a joiner inside it: nothing else is a name.
    """
    text = unicodedata.normalize("NFC", cell.strip())
    check(len(text) <= LONGEST, f"{what} must be at most {LONGEST} characters")
    plain = text.isprintable() and text == text.strip() and UNSEEN.isdisjoint(text)
    for at, c in enumerate("" if plain else text, 1):
        inside = ord(c) in SPACES or ord(c) in JOINERS
        ok = 1 < at < len(text) if inside else c.isprintable() and c not in UNSEEN
        where = f"{what}: character {at} of {len(text)}, U+{ord(c):04X},"
        check(ok, f"{where} is no part of a name" + " at an end of it" * inside)
    return text or None


def apart(names, what):
    """Refuse two names of one kind that differ only in joiners or in spaces."""
    looks = {}
    for b in sorted(names):
        look = " ".join(b.translate(JOINERS).split())
        a = looks.setdefault(unicodedata.normalize("NFC", look), b)
        if a != b:
            raise ValueError(f"{what} {a!r} and {b!r} differ only in spaces or joiners")


def few(reasons):
    """Return the first LISTED reasons of each kind, then a count of the rest of each.

    A reason is its kind, as the count names it, and its text.
    """
    seen, listed = {}, []
    for kind, text in reasons:
        seen[kind] = seen.get(kind, 0) + 1
        if seen[kind] <= LISTED:
            listed.append(text)
    rest = ((n - LISTED, kind) for kind, n in seen.items() if n > LISTED)
    return listed + [f"{n} more {kind} are not listed" for n, kind in rest]


def loose(name):
    """Return the letters and digits of a column name, without case or width."""
    return "".join(filter(str.isalnum, unicodedata.normalize("NFKC", name).casefold()))


def number(text, row, name, power, blank=False):
    """Return a cell as the fraction that it writes, or None for an allowed blank.

    Every check is made on these fractions. A float is made of each for the
    output only: two cells that differ in their last digits may share a float.
    """
    cell = text.strip()
    if blank and not cell:
        return None
    where = f"row {row}: {name}"
    check(len(cell) <= LONGEST, f"{where} has more than {LONGEST} characters")
    written = NUMBER.fullmatch(cell)
    check(written, f"{where} is not a number: {cell!r}")
    if not re.search("[1-9]", written[1]):
        return Fraction(0)
    # The float says how large the cell is before a fraction is made of it:
    # the fraction of 1e999999999 would have a billion digits.
    exact = Fraction(cell) if 1e-301 < abs(float(cell)) < 1e16 else Fraction(0)
    size, unit = abs(exact.numerator), exact.denominator  # Whole numbers: fast.
    inside = unit <= size * 10**SMALLEST and size <= unit * 10**power
    limits = f"0 or from 1e-{SMALLEST} to 1e{power} in size"
    check(inside, f"{where} must be {limits}: {cell!r}")
    return exact


def csv_records(table):
    """Return the records of a csv text, each with the line that it starts on.

    A field in quotes may hold commas, quotes and line ends, so a record may
    run over several lines. A line end enters a field in no other way. A line
    is no record when it is blank: no comma, no quote, and white space at most.
    """
    records, cells = [], []
    first = line = 1  # The line that the record starts on, and the current one.
    at = 0
    while True:
        match = FIELD.match(table, at)
        check(match, f"row {first}: {BAD_QUOTE}")
        quoted, plain, end = match.groups()
        cells.append(plain if quoted is None else quoted.replace('""', '"'))
        field = match.group()  # Its line ends: \r\n is one, \r and \n one each.
        line += field.count("\r") + field.count("\n") - field.count("\r\n")
        at = match.end()
        if end != ",":
            if len(cells) > 1 or quoted is not None or plain.strip():
                records.append((first, cells))
            cells, first = [], line
            if at == len(table):
                return records


def event(row, recording, start, end, **more):
    """Return an event in the shared format; a key that is not given is None."""
    given = {"recording": recording, "start_s": start, "end_s": end, **more}
    return {**dict.fromkeys(KEYS), **given, "source_row": row}


def table_rows(records, needed, optional=()):
    """Return the header, the data rows by header name and two lists of faults.

    records holds the cells of each row after the number of its line. The
    first list says what is wrong with the header. The second names each row
    that has a cell after the last column of the header.
    """
    # The name of a column is a name like any other. A blank cell names none.
    line, first = records[0]
    header = [form(cell, f"row {line}: a header cell") or "" for cell in first]
    while header and not header[-1]:  # A separator at the end names no column.
        header.pop()
    cells = records[1:]
    # A short row is not filled up: that takes the memory of rows times columns.
    rows = [(n, defaultdict(str, zip(header, row))) for n, row in cells]
    # A separator inside a cell moves every cell after it one column on.
    long = [n for n, row in cells if any(c.strip() for c in row[len(header) :])]
    after = "a cell stands after the last column of the header"
    long = [(LONG, f"row {n}: {after}") for n in long]
    # label_column may name a column that is read anyway: each name once.
    read = dict.fromkeys((*needed, *optional))
    wrong = [f"missing column {c!r}" for c in dict.fromkeys(needed) if c not in header]
    # Of two columns with one name only the last would be read.
    twice = [c for c in read if header.count(c) > 1]
    wrong += [f"column {c!r} is in the header more than once" for c in twice]
    # A column that is one of those read but for its case or its punctuation
    # would be left out without a word, and its check with it.
    near = {loose(c): c for c in read if loose(c)}
    alike = [c for c in header if c not in read and loose(c) in near]
    alike = [f"column {c!r} is not read: it is not {near[loose(c)]!r}" for c in alike]
    return header, rows, wrong + few([(ALIKE, text) for text in alike]), long


def recordings(rows, columns, given):
    """Return the recording of each row, and why the rows cannot be attributed.

    Each file column of the header has a name in every row. Where there are
    two, Begin File and Begin Path, each name stands with one path and each
    path with one name. The recording of a row is then its cell in the first
    column, and without a file column the name that the caller gave, or None.
    """
    if not columns:
        return [given] * len(rows), []
    cells = [[form(row[c], f"row {n}: {c}") for c in columns] for n, row in rows]
    for a, c in enumerate(columns):  # Before the names of a column are counted.
        apart({found[a] for found in cells} - {None}, c)
    wrong = []
    for a, c in enumerate(columns):
        blank = [n for (n, _), found in zip(rows, cells) if found[a] is None]
        if blank:
            more = f"and in {len(blank) - 1} more rows"
            wrong.append(f"{c} is blank in row {blank[0]} {more}")
    for a, c in enumerate(columns) if not wrong else ():
        first = {}  # For each cell of the column, its first row and the cell beside it.
        for (n, _), found in zip(rows, cells):
            row, beside = first.setdefault(found[a], (n, found[a - 1]))
            if beside != found[a - 1]:
                two = f"one cell of {c} stands with two of {columns[a - 1]}"
                wrong.append(f"rows {row} and {n}: {two}")
                break
    return [found[0] for found in cells], wrong


def read_raven(lines, files, label, given):
    """Read a selection table by header and collapse the views of one selection."""
    needed = [BEGIN, END] + ([label] if label else [])
    records = [(n, line.split("\t")) for n, line in lines]
    header, rows, wrong, found = table_rows(records, needed, RAVEN)
    named = [c for c in FILES if c in header]
    has_offset = OFFSET in header  # The header is searched once, not for each row.
    # Without a file offset the times count from the start of the first file.
    if files > 1 and not (named and has_offset):
        wrong.append(f"source_files is above 1 without {FILES[0]} and {OFFSET}")
    files_of, unnamed = ([], []) if wrong else recordings(rows, named, given)
    many = len(set(files_of))
    if many > 1 and not has_offset and not unnamed:
        unnamed = [f"the rows are of {many} recordings and there is no {OFFSET}"]
    if wrong or unnamed:
        return Table(wrong + unnamed)
    used = (BEGIN, END, OFFSET, LOW, HIGH, SELECTION, CHANNEL, label, *named[:1])
    events = []
    seen = {}  # The row and the values of the first view of each selection.
    labels = set()  # Of every row: a view that is left out has one as well.
    collapsed = 0
    for (n, row), recording in zip(rows, files_of):
        begin, end = (number(row[c], n, c, SECONDS) for c in (BEGIN, END))
        offset = number(row[OFFSET], n, OFFSET, SECONDS) if has_offset else None
        low, high = (number(row[c], n, c, HERTZ, True) for c in (LOW, HIGH))
        channel = number(row[CHANNEL], n, CHANNEL, COUNT, True)
        ok = channel is None or channel.denominator == 1 and channel >= 0
        check(ok, f"row {n}: Channel must be a whole number from 0 to 1e{COUNT}")
        channel = None if channel is None else int(channel)
        text = form(row[label], f"row {n}: {label}") if label else None
        labels.add(text)
        values = (begin, end, offset, low, high, text)
        key = (form(row[SELECTION], f"row {n}: {SELECTION}"), channel, recording)
        if key[0] and key in seen:
            collapsed += 1
            if seen[key][1] != values:
                both = f"rows {seen[key][0]} and {n} of one selection disagree"
                found.append((DISAGREE, both))
            continue
        seen[key] = (n, values)
        start, stop = begin, end
        if offset is not None:
            # A file offset counts from the start of the file; a begin time
            # may not. In floats 59.7 + (3660.0 - 3659.7) is a little above 60.
            # No cell is above 1e10 in size, so the sum is far inside a float.
            start, stop = offset, offset + end - begin
        more = {"low_hz": low, "high_hz": high, "label": text, "channel": channel}
        events.append(event(n, recording, start, stop, **more))
    apart({key[0] for key in seen} - {None}, SELECTION)
    apart(labels - {None}, "label")
    not_carried = [c for c in header if c not in used]
    return Table([], events, not_carried, collapsed, found)


def read_audacity(lines, files, given):
    """Read a label file by position; a backslash line holds a label's frequencies."""
    if files > 1:
        return Table(["source_files is above 1 and labels name no file"])
    events = []
    extra = 0  # The most cells that a line has after the three that are read.
    after_label = False
    for n, line in lines:
        cells = line.split("\t")
        spare = len(cells) - READ  # The cells after those that are read.
        cells += ["", ""]  # A label may be left out.
        frequencies = cells[0].strip() == "\\"
        if frequencies:
            check(after_label, f"row {n}: frequencies without a label line before them")
            pair = [number(text, n, "a frequency", HERTZ) for text in cells[1:3]]
            low, high = (None if f == -1 else f for f in pair)  # -1: undefined.
            events[-1].update(low_hz=low, high_hz=high)
        else:
            start, end = (number(text, n, "a time", SECONDS) for text in cells[:2])
            label = form(cells[2], f"row {n}: the label")
            events.append(event(n, given, start, end, label=label))
        extra = max(extra, spare)
        after_label = not frequencies
    # The cells that no line names, by their place in the line.
    return Table([], events, [f"column {READ + 1 + i}" for i in range(extra)], 0, [])


def read_birdnet(table):
    """Read a BirdNET-Analyzer csv result by header."""
    header, rows, wrong, found = table_rows(csv_records(table), BIRDNET)
    files_of, unnamed = ([], []) if wrong else recordings(rows, BIRDNET[3:4], None)
    if wrong or unnamed:
        return Table(wrong + unnamed)
    events = []
    for (n, row), file in zip(rows, files_of):
        start, end = (number(row[c], n, c, SECONDS) for c in BIRDNET[:2])
        score = number(row[BIRDNET[2]], n, BIRDNET[2], SCORE)
        label = form(row[BIRDNET[4]], f"row {n}: {BIRDNET[4]}")
        events.append(event(n, file, start, end, label=label, score=score))
    return Table([], events, [c for c in header if c not in BIRDNET], 0, found)


def row_findings(e, duration, rate):
    """Return what cannot be right in one event, each with the row it was read from.

    The numbers of the event and the two limits are fractions, so that each
    comparison is exact. A reason shows the floats nearest to them.
    """
    start, end, low, high = (e[k] for k in ("start_s", "end_s", "low_hz", "high_hz"))
    bounds = [f for f in (low, high) if f is not None]
    found = {}  # By the place of its kind in OF_ROW.
    if start < 0:
        found[0] = f"start {float(start):.9f} s is before the start of the recording"
    # On the floats of the output: two times that share a float leave an
    # event without extent, and a start after the end never has the lower one.
    if float(start) >= float(end):
        found[1] = f"start {float(start):.9f} s is not before end {float(end):.9f} s"
    if duration is not None and end > duration:
        past = f"end {float(end):.9f} s is past the duration"
        found[2] = f"{past} {float(duration):.9f} s"
    if bounds and min(bounds) < 0:
        found[3] = f"frequency {float(min(bounds)):.6f} Hz is below zero"
    if len(bounds) == 2 and low > high:
        above = f"low frequency {float(low):.6f} Hz is above the high one"
        found[4] = f"{above}, {float(high):.6f} Hz"
    if rate is not None and bounds and 2 * max(bounds) > rate:
        top = f"{float(max(bounds)):.6f} Hz is above half the sample rate"
        found[5] = f"{top} {float(rate):.6f} Hz"
    return [(OF_ROW[k], f"row {e['source_row']}: {text}") for k, text in found.items()]


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    fmt, table, files = d["format"], d["table"], d["source_files"]
    # A message is not made of a value of the caller of any depth or length.
    check(fmt in FORMATS, "format must be raven, audacity or birdnet")
    check(isinstance(table, str), "table must be a string, not blank")
    table = table.removeprefix("\ufeff")  # A byte order mark is no part of the text.
    check(table.strip(), "table must be a string, not blank")
    ok = type(files) in (float, int) and files % 1 == 0 < files <= 10**COUNT
    check(ok, f"source_files must be a whole number from 1 to 1e{COUNT}")
    files = int(files)  # 2.0 is the whole number 2.
    about = {} if d.get("recording") is None else d["recording"]
    check(isinstance(about, dict), "recording must be an object")
    given, duration, rate = map(about.get, ("name", "duration_s", "sample_rate_hz"))
    names = []  # The two names of the caller: in their form already, but for NFC.
    for key, text in ("label_column", d.get("label_column")), ("recording.name", given):
        ok = text is None or isinstance(text, str) and text.strip() == text != ""
        check(ok, f"{key} must be text without white space at its ends, not blank")
        names.append(text and form(text, key))
    label, given = names
    limits = (("duration_s", duration, SECONDS), ("sample_rate_hz", rate, HERTZ))
    for key, x, power in limits:
        ok = x is None or type(x) in (float, int) and 0 < x <= 10**power
        check(ok, f"recording.{key} must be above 0 and at most 1e{power}")
    # The two limits as the decimals that were written, like the cells.
    duration, rate = (x if x is None else Fraction(str(x)) for x in (duration, rate))
    if fmt == "birdnet":
        read = read_birdnet(table)
    else:
        # Line ends only: str.splitlines() also splits at a form feed inside a
        # label. A line of tabs only is a row of blank cells, and not blank.
        split = enumerate(re.split(r"\r\n|\r|\n", table), 1)
        lines = [(n, line) for n, line in split if "\t" in line or line.strip()]
        if fmt == "raven":
            read = read_raven(lines, files, label, given)
        else:
            read = read_audacity(lines, files, given)
    reasons, events, findings = list(read.reasons), read.events, list(read.findings)
    for e in events or []:
        findings += row_findings(e, duration, rate)
        e.update((k, float(e[k])) for k in NUMBERS if e[k] is not None)
    findings = few(findings)
    apart({e["label"] for e in events or []} - {None}, "label")
    # The rows that name no file are of one recording, with a name or without.
    count = len({e["recording"] for e in events or []})
    if count > files:
        many = f"the rows are of {count} recordings"
        findings.append(f"{many}, more than source_files, which is {files}")
    if events == []:
        reasons.append("the table has a header row and no data rows")
    if events and duration is None:
        reasons.append("recording.duration_s is not given: no end was checked")
    bounds = [e[key] for e in events or [] for key in ("low_hz", "high_hz")]
    if rate is None and any(f is not None for f in bounds):
        reasons.append("recording.sample_rate_hz is not given: no frequency checked")
    return dict(
        outcome="finding" if findings else "undetermined" if reasons else "pass",
        reasons=findings + reasons,
        events=events,
        columns_not_carried=read.not_carried,
        rows_collapsed=read.collapsed,
    )


def load(text):
    """Return the input from JSON text, with two things refused that json.loads lets by:
    a key that one object holds twice, and a number that a float does not hold, such
    as 1e-400, which it reads as 0, 1e400 as infinity and 0.10000000000000001 as 0.1."""

    def one(pairs):
        check(len(dict(pairs)) == len(pairs), "an object holds one key twice")
        return dict(pairs)

    def num(number):
        x, digits = float(number), number.lower().partition("e")[0].strip("-0.")
        ok = not digits or x * 0 == 0 != x and Fraction(number) == Fraction(str(x))
        check(ok, f"a float does not hold the number {number[:25]}: 15 digits at most")
        return x

    return json.loads(text, object_pairs_hook=one, parse_float=num, parse_constant=num)


# What a file, its JSON or the input can raise: each ends in one line of text.
ERRORS = (OSError, ValueError, TypeError, LookupError, AttributeError, ArithmeticError)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        result = analyze(load(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (*ERRORS, RecursionError) as error:  # JSON nested deeper than Python reads.
        sys.exit(f"Input error: {error}")
