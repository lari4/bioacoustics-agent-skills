"""Convert Raven, Audacity or BirdNET annotation tables to one event format and flag rows that cannot be right."""

import json
import math
import re
import sys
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
# What a reader returns: why the table cannot be converted, then its events, the
# columns that were not carried, the number of rows collapsed and the findings.
Table = namedtuple("Table", "reasons events not_carried collapsed findings")
# A csv field and what ends it (RFC 4180). A field is in quotes from its first
# character to its last, with a quote inside it written twice, or has no quote.
# The *+ gives nothing back: a long field would cost 150 bytes a character.
FIELD = re.compile(r'(?:"((?:[^"]|"")*+)"|([^",\r\n]*))(,|\r\n|\r|\n|\Z)')
LINE_END = re.compile(r"\r\n|\r|\n")
BAD_QUOTE = "a quote is not closed, or stands in a field that is not in quotes"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(text, row, name, blank=False):
    """Return a cell as the fraction that it writes, or None for an allowed blank.

    Every check is made on these fractions. A float is made of each for the
    output only: two cells that differ in their last digits may share a float.
    """
    if blank and not text.strip():
        return None
    long = f"row {row}: {name} has more than {LONGEST} characters"
    check(len(text.strip()) <= LONGEST, long)
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    # float() also reads 1_000 as 1000, and the digits of every script.
    ok = math.isfinite(value) and "_" not in text and text.strip().isascii()
    # A float holds a cell such as 1e-400 as zero, and the cell is not zero.
    ok = ok and (value != 0 or not re.search("[1-9]", re.split("[eE]", text)[0]))
    check(ok, f"row {row}: {name} is not a number: {text!r}")
    return Fraction(text) if value else Fraction(0)


def refused(reasons):
    """Return what a reader gives for a table that it cannot convert."""
    return Table(reasons, None, None, None, [])


def csv_records(table):
    """Return the records of a csv text, each with the line that it starts on.

    A field in quotes may hold commas, quotes and line ends, so a record may
    run over several lines. A line end enters a field in no other way. A line
    is no record when it is blank: no comma, no quote, and spaces at most.
    """
    text = table.removeprefix("\ufeff")
    records, cells = [], []
    first = line = 1  # The line that the record starts on, and the current one.
    at = 0
    while True:
        match = FIELD.match(text, at)
        check(match, f"row {first}: {BAD_QUOTE}")
        quoted, plain, end = match.groups()
        cells.append(plain if quoted is None else quoted.replace('""', '"'))
        line += len(LINE_END.findall(match.group()))
        at = match.end()
        if end != ",":
            if len(cells) > 1 or quoted is not None or plain.strip():
                records.append((first, cells))
            cells, first = [], line
            if at == len(text):
                return records


def event(row, recording, start, end, **more):
    """Return an event in the shared format; a key that is not given is None."""
    given = {"recording": recording, "start_s": start, "end_s": end, **more}
    return {**dict.fromkeys(KEYS), **given, "source_row": row}


def table_rows(records, needed, optional=()):
    """Return the header, the data rows by header name and two lists of faults.

    records holds the cells of each row after the number of its line. The
    first list says what the header lacks. The second names each row that has
    a cell after the last column of the header.
    """
    header = [cell.strip("\ufeff \t") for cell in records[0][1]] if records else []
    while header and not header[-1]:  # A separator at the end names no column.
        header.pop()
    cells = records[1:]
    # A short row is not filled up: that takes the memory of rows times columns.
    rows = [(n, defaultdict(str, zip(header, row))) for n, row in cells]
    # A separator inside a cell moves every cell after it one column on.
    long = [n for n, row in cells if any(c.strip() for c in row[len(header) :])]
    long = [f"row {n}: a cell stands after the last column of the header" for n in long]
    # label_column may name a column that is read anyway: each name once.
    needed = list(dict.fromkeys(needed))
    wrong = [f"missing column {c!r}" for c in needed if c not in header]
    # Of two columns with one name only the last would be read.
    twice = [c for c in dict.fromkeys((*needed, *optional)) if header.count(c) > 1]
    wrong += [f"column {c!r} is in the header more than once" for c in twice]
    return header, rows, wrong, long


def read_raven(lines, files, label, name):
    """Read a selection table by header and collapse the views of one selection."""
    needed = [BEGIN, END] + ([label] if label else [])
    records = [(n, line.split("\t")) for n, line in lines]
    header, rows, wrong, found = table_rows(records, needed, RAVEN)
    file = next((c for c in FILES if c in header), None)
    named = {row[file].strip() for _, row in rows} - {""} if file else set()
    # Without a file offset the times count from the start of the first file.
    if files > 1 and (file is None or OFFSET not in header):
        wrong.append(f"source_files is above 1 without {FILES[0]} and {OFFSET}")
    elif len(named) > 1 and OFFSET not in header:
        wrong.append(f"{file} names {len(named)} files and the table has no {OFFSET}")
    if wrong:
        return refused(wrong)
    used = (BEGIN, END, OFFSET, LOW, HIGH, SELECTION, CHANNEL, label, file)
    events = []
    seen = {}  # The row and the values of the first view of each selection.
    both = {}  # The first row of each pair of a Begin File cell and a path.
    collapsed = 0
    for n, row in rows:
        begin, end = (number(row[c], n, c) for c in (BEGIN, END))
        offset = number(row[OFFSET], n, OFFSET) if OFFSET in header else None
        low, high = (number(row.get(c, ""), n, c, True) for c in (LOW, HIGH))
        channel = number(row.get(CHANNEL, ""), n, CHANNEL, True)
        if channel is not None:
            whole = channel.denominator == 1
            check(whole, f"row {n}: Channel is not a whole number: {row[CHANNEL]!r}")
            channel = int(channel)
        recording = (row[file].strip() or None) if file else name
        text = (row[label].strip() or None) if label else None
        path = row.get(FILES[1], "").strip() if file == FILES[0] else ""
        if path:
            both.setdefault((row[file].strip(), path), n)
        values = (begin, end, offset, low, high, text)
        key = (row.get(SELECTION, "").strip(), channel, recording)
        if key[0] and key in seen:
            collapsed += 1
            if seen[key][1] != values:
                found.append(f"rows {seen[key][0]} and {n} of one selection disagree")
            continue
        seen[key] = (n, values)
        start, stop = begin, end
        if offset is not None:
            # A file offset counts from the start of the file; a begin time
            # may not. In floats 59.7 + (3660.0 - 3659.7) is a little above 60.
            start, stop = offset, offset + end - begin
            # A float holds each cell, and may not hold their sum.
            fits = abs(stop) <= sys.float_info.max
            check(fits, f"row {n}: the end is too large to report")
        more = {"low_hz": low, "high_hz": high, "label": text, "channel": channel}
        events.append(event(n, recording, start, stop, **more))
    # A name with two paths would make one recording of two files, and a path
    # with two names two recordings of one file. A blank name counts as a name.
    for a, b, many in ((0, 1, "paths"), (1, 0, "names")):
        shared = {}  # For each cell of one column, the rows of its pairs.
        for pair, n in both.items():
            shared.setdefault(pair[a], []).append(n)
        for cell, (first, *more) in shared.items():
            if more:
                names = f"{FILES[a]} {cell!r} has {len(more) + 1} {many} in {FILES[b]}"
                found.append(f"rows {first} and {more[0]}: {names}")
    return Table([], events, [c for c in header if c not in used], collapsed, found)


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
        frequencies = cells[0].strip() == "\\"
        if frequencies:
            check(after_label, f"row {n}: frequencies without a label line before them")
            pair = [number(cell, n, "a frequency") for cell in cells[1:3]]
            low, high = (None if f == -1 else f for f in pair)  # -1: undefined.
            events[-1].update(low_hz=low, high_hz=high)
        else:
            start, end = (number(cell, n, "a time") for cell in cells[:2])
            events.append(event(n, name, start, end, label=cells[2].strip() or None))
        extra = max(extra, spare)
        after_label = not frequencies
    # The cells that no line names, by their place in the line.
    return Table([], events, [f"column {READ + 1 + i}" for i in range(extra)], 0, [])


def read_birdnet(table):
    """Read a BirdNET-Analyzer csv result by header."""
    header, rows, wrong, found = table_rows(csv_records(table), BIRDNET)
    if wrong:
        return refused(wrong)
    events = []
    for n, row in rows:
        start, end, score = (number(row[c], n, c) for c in BIRDNET[:3])
        file, label = (row[c].strip() or None for c in BIRDNET[3:])
        events.append(event(n, file, start, end, label=label, score=score))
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
    check(isinstance(fmt, str) and fmt in FORMATS, f"unknown format: {fmt!r}")
    check(isinstance(table, str) and table.strip(), "table must be a string, not blank")
    check(type(files) is int and files > 0, "source_files must be a positive integer")
    label = d.get("label_column")
    about = {} if d.get("recording") is None else d["recording"]
    check(isinstance(about, dict), "recording must be an object")
    name, duration, rate = map(about.get, ("name", "duration_s", "sample_rate_hz"))
    for key, text in (("label_column", label), ("recording.name", name)):
        ok = text is None or isinstance(text, str) and text.strip()
        check(ok, f"{key} must be a string, not blank")
    for x in (duration, rate):
        ok = x is None or type(x) in (float, int) and 0 < x <= sys.float_info.max
        check(ok, "recording.duration_s and recording.sample_rate_hz must be positive")
    # The two limits as the decimals that were written, like the cells.
    duration, rate = (x if x is None else Fraction(str(x)) for x in (duration, rate))
    # Line ends only: str.splitlines() also splits at a form feed inside a label.
    split = enumerate(re.split(r"\r\n|\r|\n", table), 1)
    # A line of tabs only is a row of blank cells, and not a blank line.
    lines = [(n, line) for n, line in split if "\t" in line or line.strip()]
    if fmt == "raven":
        read = read_raven(lines, files, label, name)
    elif fmt == "audacity":
        read = read_audacity(lines, files, name)
    else:
        read = read_birdnet(table)
    reasons, events, findings = read.reasons, read.events, read.findings
    for e in events or []:
        findings += row_findings(e, duration, rate)
        e.update((k, float(e[k])) for k in NUMBERS if e[k] is not None)
    named = {e["recording"] for e in events or []} - {None}
    if len(named) > files:
        count = f"the table names {len(named)} recordings"
        findings.append(f"{count}, more than source_files, which is {files}")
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
