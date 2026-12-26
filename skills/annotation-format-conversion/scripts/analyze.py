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
LONGEST = 1000  # The characters of a number. A longer cell is not read.
# The largest size of a time in seconds, a frequency in hertz, a score and a
# whole number, each as a power of ten, and the smallest size of a number
# that is not zero, 1e-300: the float of an event is then never 0 for it.
SECONDS, HERTZ, SCORE, COUNT, SMALLEST = 10, 9, 12, 15, 300
# A number in the digits 0 to 9. float() also reads 1_000 as 1000, the digits
# of every script, and inf and nan.
NUMBER = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
# What a reader returns: why the table cannot be converted, then its events, the
# columns that were not carried, the number of rows collapsed and the findings.
Table = namedtuple("Table", "reasons events not_carried collapsed findings")
# A csv field and what ends it (RFC 4180). A field is in quotes from its first
# character to its last, with a quote inside it written twice, or has no quote.
# The *+ gives nothing back: a long field would cost 150 bytes a character.
FIELD = re.compile(r'(?:"((?:[^"]|"")*+)"|([^",\r\n]*))(,|\r\n|\r|\n|\Z)')
BAD_QUOTE = "a quote is not closed, or stands in a field that is not in quotes"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def shown(text):
    """Return a text from its first character that shows to its last, or None.

    White space of every kind, control characters and format characters, such
    as a zero-width space, do not show. A text in which nothing shows is blank.
    """
    text = text.strip()
    if text.isprintable():  # Then both of its ends show, if it has any.
        return text or None
    # From each end to the first character that shows: no list of them all.
    ends = []
    for places in (range(len(text)), reversed(range(len(text)))):
        shows = (at for at in places if text[at].isprintable() and text[at] != " ")
        ends.append(next(shows, None))
    return None if ends[0] is None else text[ends[0] : ends[1] + 1]


def same(text):
    """Return a name as it is compared: its ends as shown and in NFC; None for none."""
    text = shown(text or "")
    return text and unicodedata.normalize("NFC", text)


def column(cell):
    """Return a header cell as it is compared with the name of a column.

    What does not show is left out, a run of white space is one space, the
    ends have none, and the text is in NFC. Case is kept.
    """
    kept = "".join(c for c in cell if c.isspace() or c.isprintable())
    return " ".join(unicodedata.normalize("NFC", kept).split())


def loose(name):
    """Return the letters and digits of a column name, without case or width."""
    return "".join(filter(str.isalnum, unicodedata.normalize("NFKC", name).casefold()))


def number(text, row, name, power, blank=False):
    """Return a cell as the fraction that it writes, or None for an allowed blank.

    Every check is made on these fractions. A float is made of each for the
    output only: two cells that differ in their last digits may share a float.
    """
    cell = shown(text) or ""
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


def refused(reasons):
    """Return what a reader gives for a table that it cannot convert."""
    return Table(reasons, None, None, None, [])


def csv_records(table):
    """Return the records of a csv text, each with the line that it starts on.

    A field in quotes may hold commas, quotes and line ends, so a record may
    run over several lines. A line end enters a field in no other way. A line
    is no record when it is blank: no comma, no quote, and nothing that shows.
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
            if len(cells) > 1 or quoted is not None or shown(plain):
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
    header = [column(name) for name in records[0][1]] if records else []
    while header and not header[-1]:  # A separator at the end names no column.
        header.pop()
    cells = records[1:]
    # A short row is not filled up: that takes the memory of rows times columns.
    rows = [(n, defaultdict(str, zip(header, row))) for n, row in cells]
    # A separator inside a cell moves every cell after it one column on.
    long = [n for n, row in cells if any(shown(c) for c in row[len(header) :])]
    long = [f"row {n}: a cell stands after the last column of the header" for n in long]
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
    wrong += [f"column {c!r} is not read: it is not {near[loose(c)]!r}" for c in alike]
    return header, rows, wrong, long


def raven_files(rows, name):
    """Return the recording of each row, and what is wrong between names and paths.

    A row is of its Begin File cell; without one, of the Begin File cell that
    another row has beside the same Begin Path; without that, of its Begin
    Path cell; and a row that names no file is of the name that the caller
    gave, or None. A name with two paths would make one recording of two
    files, and a path with two names two of one file: each is a finding.
    """
    written = [[shown(row[c]) for c in FILES] for _, row in rows]
    both = {}  # The first row of each name beside a path, both as compared.
    name_of = {}  # For each path as compared, the name beside it: of two, the lower.
    for (n, _), (file, path) in zip(rows, written):
        if file and path:
            both.setdefault((same(file), same(path)), (n, file, path))
            name_of[same(path)] = min(file, name_of.get(same(path), file))
    found = []
    for a, b, many in ((0, 1, "paths"), (1, 0, "names")):
        shared = {}  # For each cell of one column, the rows of its pairs.
        for pair, (n, *texts) in both.items():
            shared.setdefault(pair[a], []).append((n, texts[a]))
        for (first, text), *more in shared.values():
            if more:
                names = f"{FILES[a]} {text!r} has {len(more) + 1} {many} in {FILES[b]}"
                found.append(f"rows {first} and {more[0][0]}: {names}")
    return [f or (p and name_of.get(same(p), p)) or name for f, p in written], found


def read_raven(lines, files, label, name):
    """Read a selection table by header and collapse the views of one selection."""
    needed = [BEGIN, END] + ([label] if label else [])
    records = [(n, line.split("\t")) for n, line in lines]
    header, rows, wrong, found = table_rows(records, needed, RAVEN)
    file = next((c for c in FILES if c in header), None)
    recordings, unpaired = raven_files(rows, name)
    # The header is searched once, and not for each row.
    count, has_offset = len(set(map(same, recordings))), OFFSET in header
    # Without a file offset the times count from the start of the first file.
    if files > 1 and (file is None or not has_offset):
        wrong.append(f"source_files is above 1 without {FILES[0]} and {OFFSET}")
    elif count > 1 and not has_offset:
        wrong.append(f"the rows are of {count} recordings and there is no {OFFSET}")
    if wrong:
        return refused(wrong)
    used = (BEGIN, END, OFFSET, LOW, HIGH, SELECTION, CHANNEL, label, file)
    events = []
    seen = {}  # The row and the values of the first view of each selection.
    collapsed = 0
    for (n, row), recording in zip(rows, recordings):
        begin, end = (number(row[c], n, c, SECONDS) for c in (BEGIN, END))
        offset = number(row[OFFSET], n, OFFSET, SECONDS) if has_offset else None
        low, high = (number(row[c], n, c, HERTZ, True) for c in (LOW, HIGH))
        channel = number(row[CHANNEL], n, CHANNEL, COUNT, True)
        ok = channel is None or channel.denominator == 1 and channel >= 0
        check(ok, f"row {n}: Channel must be a whole number from 0 to 1e{COUNT}")
        channel = None if channel is None else int(channel)
        text = shown(row[label]) if label else None
        values = (begin, end, offset, low, high, same(text))
        key = (same(row[SELECTION]), channel, same(recording))
        if key[0] and key in seen:
            collapsed += 1
            if seen[key][1] != values:
                found.append(f"rows {seen[key][0]} and {n} of one selection disagree")
            continue
        seen[key] = (n, values)
        start, stop = begin, end
        if offset is not None:
            # A file offset counts from the start of the file; a begin time
            # may not. In floats 59.7 + (3660.0 - 3659.7) is a little above
            # 60. No cell is above 1e10 in size, so no end is above 3e10:
            # the sum is far inside a float, and is not tested against one.
            start, stop = offset, offset + end - begin
        more = {"low_hz": low, "high_hz": high, "label": text, "channel": channel}
        events.append(event(n, recording, start, stop, **more))
    not_carried = [c for c in header if c not in used]
    return Table([], events, not_carried, collapsed, found + unpaired)


def read_audacity(lines, files, name):
    """Read a label file by position; a backslash line holds a label's frequencies."""
    if files > 1:
        return refused(["source_files is above 1 and labels name no file"])
    events = []
    extra = 0  # The most cells that a line has after the three that are read.
    after_label = False
    for n, line in lines:
        cells = line.split("\t")
        spare = len(cells) - READ  # The cells after those that are read.
        cells += ["", ""]  # A label may be left out.
        frequencies = shown(cells[0]) == "\\"
        if frequencies:
            check(after_label, f"row {n}: frequencies without a label line before them")
            pair = [number(text, n, "a frequency", HERTZ) for text in cells[1:3]]
            low, high = (None if f == -1 else f for f in pair)  # -1: undefined.
            events[-1].update(low_hz=low, high_hz=high)
        else:
            start, end = (number(text, n, "a time", SECONDS) for text in cells[:2])
            events.append(event(n, name, start, end, label=shown(cells[2])))
        extra = max(extra, spare)
        after_label = not frequencies
    # The cells that no line names, by their place in the line.
    return Table([], events, [f"column {READ + 1 + i}" for i in range(extra)], 0, [])


def read_birdnet(table, name):
    """Read a BirdNET-Analyzer csv result by header."""
    header, rows, wrong, found = table_rows(csv_records(table), BIRDNET)
    if wrong:
        return refused(wrong)
    events = []
    for n, row in rows:
        start, end = (number(row[c], n, c, SECONDS) for c in BIRDNET[:2])
        score = number(row[BIRDNET[2]], n, BIRDNET[2], SCORE)
        file, label = (shown(row[c]) for c in BIRDNET[3:])
        events.append(event(n, file or name, start, end, label=label, score=score))
    return Table([], events, [c for c in header if c not in BIRDNET], 0, found)


def row_findings(e, duration, rate):
    """Return what cannot be right in one event, each with the row it was read from.

    The numbers of the event and the two limits are fractions, so that each
    comparison is exact. A reason shows the floats nearest to them.
    """
    start, end, low, high = (e[k] for k in ("start_s", "end_s", "low_hz", "high_hz"))
    bounds = [f for f in (low, high) if f is not None]
    found = []
    if start < 0:
        found.append(f"start {float(start):.9f} s is before the start of the recording")
    # On the floats of the output: two times that share a float leave an
    # event without extent, and a start after the end never has the lower one.
    if float(start) >= float(end):
        found.append(f"start {float(start):.9f} s is not before end {float(end):.9f} s")
    if duration is not None and end > duration:
        past = f"end {float(end):.9f} s is past the duration"
        found.append(f"{past} {float(duration):.9f} s")
    if bounds and min(bounds) < 0:
        found.append(f"frequency {float(min(bounds)):.6f} Hz is below zero")
    if len(bounds) == 2 and low > high:
        above = f"low frequency {float(low):.6f} Hz is above the high one"
        found.append(f"{above}, {float(high):.6f} Hz")
    if rate is not None and bounds and 2 * max(bounds) > rate:
        top = f"{float(max(bounds)):.6f} Hz is above half the sample rate"
        found.append(f"{top} {float(rate):.6f} Hz")
    return [f"row {e['source_row']}: {text}" for text in found]


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    fmt, table, files = d["format"], d["table"], d["source_files"]
    # The type first: a message is not made of a value of any depth.
    check(isinstance(fmt, str), "format must be raven, audacity or birdnet")
    check(fmt in FORMATS, f"unknown format: {fmt!r}")
    check(isinstance(table, str) and shown(table), "table must be a string, not blank")
    table = table.removeprefix("\ufeff")  # A byte order mark is no part of the text.
    ok = type(files) is int and 0 < files <= 10**COUNT
    check(ok, f"source_files must be a whole number from 1 to 1e{COUNT}")
    label = d.get("label_column")
    about = {} if d.get("recording") is None else d["recording"]
    check(isinstance(about, dict), "recording must be an object")
    name, duration, rate = map(about.get, ("name", "duration_s", "sample_rate_hz"))
    for key, text in (("label_column", label), ("recording.name", name)):
        ok = text is None or isinstance(text, str) and shown(text)
        check(ok, f"{key} must be a string, not blank")
    limits = (("duration_s", duration, SECONDS), ("sample_rate_hz", rate, HERTZ))
    for key, x, power in limits:
        ok = x is None or type(x) in (float, int) and 0 < x <= 10**power
        check(ok, f"recording.{key} must be above 0 and at most 1e{power}")
    # The two limits as the decimals that were written, like the cells.
    duration, rate = (x if x is None else Fraction(str(x)) for x in (duration, rate))
    if fmt == "birdnet":
        read = read_birdnet(table, name)
    else:
        # Line ends only: str.splitlines() also splits at a form feed inside a
        # label. A line of tabs only is a row of blank cells, and not blank.
        split = enumerate(re.split(r"\r\n|\r|\n", table), 1)
        lines = [(n, line) for n, line in split if "\t" in line or shown(line)]
        if fmt == "raven":
            read = read_raven(lines, files, label and column(label), name)
        else:
            read = read_audacity(lines, files, name)
    reasons, events, findings = read.reasons, read.events, read.findings
    for e in events or []:
        findings += row_findings(e, duration, rate)
        e.update((k, float(e[k])) for k in NUMBERS if e[k] is not None)
    # The rows that name no file are of one recording, with a name or without.
    count = len({same(e["recording"]) for e in events or []})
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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(analyze(payload), indent=2, allow_nan=False))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        ArithmeticError,
        IndexError,
        RecursionError,  # JSON nested deeper than Python reads.
    ) as error:
        sys.exit(f"Input error: {error}")
