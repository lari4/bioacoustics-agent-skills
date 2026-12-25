"""Convert Raven, Audacity or BirdNET annotation tables to one event format and flag rows that cannot be right."""

import csv
import json
import math
import re
import sys
from collections import namedtuple
from fractions import Fraction
from pathlib import Path

BEGIN, END, OFFSET = "Begin Time (s)", "End Time (s)", "File Offset (s)"
LOW, HIGH, FILES = "Low Freq (Hz)", "High Freq (Hz)", ("Begin File", "Begin Path")
SELECTION, CHANNEL = "Selection", "Channel"
RAVEN = (OFFSET, LOW, HIGH, SELECTION, CHANNEL, *FILES)  # Read when present.
BIRDNET = ("Start (s)", "End (s)", "Confidence", "File", "Scientific name")
KEYS = "recording start_s end_s low_hz high_hz label channel score source_row".split()
FORMATS = ("raven", "audacity", "birdnet")
READ = 3  # An Audacity label line is read by position: start, end and label.
# What a reader returns: why the table cannot be converted, then its events, the
# columns that were not carried, the number of rows collapsed and the findings.
Table = namedtuple("Table", "reasons events not_carried collapsed findings")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(text, row, name, blank=False):
    """Return a cell as a float, or None for a blank cell where blank is allowed."""
    if blank and not text.strip():
        return None
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    # float() also reads 1_000 as 1000, and the digits of every script.
    ok = math.isfinite(value) and "_" not in text and text.strip().isascii()
    check(ok, f"row {row}: {name} is not a number: {text!r}")
    return value


def refused(reasons):
    """Return what a reader gives for a table that it cannot convert."""
    return Table(reasons, None, None, None, [])


def tab_cells(line):
    return line.split("\t")


def csv_cells(line):
    return next(csv.reader([line]))


def event(row, recording, start, end, **more):
    """Return an event in the shared format; a key that is not given is None."""
    given = {"recording": recording, "start_s": start, "end_s": end, **more}
    return {**dict.fromkeys(KEYS), **given, "source_row": row}


def table_rows(lines, needed, optional=(), split=tab_cells):
    """Return the header, the data rows by header name and two lists of faults.

    The first says what the header lacks. The second names each row that has a
    cell after the last column of the header.
    """
    header = [cell.strip("\ufeff \t") for cell in split(lines[0][1])]
    while header and not header[-1]:  # A separator at the end names no column.
        header.pop()
    pad = [""] * len(header)
    cells = [(n, split(line)) for n, line in lines[1:]]
    rows = [(n, dict(zip(header, row + pad))) for n, row in cells]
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
    header, rows, wrong, found = table_rows(lines, needed, RAVEN)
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
    collapsed = 0
    for n, row in rows:
        begin, end = (number(row[c], n, c) for c in (BEGIN, END))
        offset = number(row[OFFSET], n, OFFSET) if OFFSET in row else None
        low, high = (number(row.get(c, ""), n, c, True) for c in (LOW, HIGH))
        channel = number(row.get(CHANNEL, ""), n, CHANNEL, True)
        if channel is not None:
            whole = channel == int(channel)
            check(whole, f"row {n}: Channel is not a whole number: {row[CHANNEL]!r}")
            channel = int(channel)
        recording = (row[file].strip() or None) if file else name
        text = (row[label].strip() or None) if label else None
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
            # A file offset counts from the start of the file; a begin time may
            # not. The end is worked out in the decimal fractions that the cells
            # hold: in floats 59.7 + (3660.0 - 3659.7) is a little above 60.
            exact = [Fraction(repr(value)) for value in (offset, end, begin)]
            try:
                start, stop = offset, float(exact[0] + exact[1] - exact[2])
            except OverflowError:  # Each cell is a float, and their sum is not.
                raise ValueError(f"row {n}: the end is too large to report") from None
        more = {"low_hz": low, "high_hz": high, "label": text, "channel": channel}
        events.append(event(n, recording, start, stop, **more))
    return Table([], events, [c for c in header if c not in used], collapsed, found)


def read_audacity(lines, files, name):
    """Read a label file by position; a backslash line holds a label's frequencies."""
    if files > 1:
        return refused(["source_files is above 1 and labels name no file"])
    events = []
    extra = 0  # The most cells that a label line has after those that are read.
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


def read_birdnet(lines):
    """Read a BirdNET-Analyzer csv result by header."""
    check(max(len(s) for _, s in lines) < csv.field_size_limit(), "a row is too long")
    header, rows, wrong, found = table_rows(lines, BIRDNET, split=csv_cells)
    if wrong:
        return refused(wrong)
    events = []
    for n, row in rows:
        start, end, score = (number(row[c], n, c) for c in BIRDNET[:3])
        file, label = (row[c].strip() or None for c in BIRDNET[3:])
        events.append(event(n, file, start, end, label=label, score=score))
    return Table([], events, [c for c in header if c not in BIRDNET], 0, found)


def row_findings(e, duration, rate):
    """Return what cannot be right in one event, each with the row it was read from."""
    start, end, low, high = (e[k] for k in ("start_s", "end_s", "low_hz", "high_hz"))
    bounds = [f for f in (low, high) if f is not None]
    found = []
    if start < 0:
        found.append(f"start {start:.9f} s is before the start of the recording")
    if start >= end:
        found.append(f"start {start:.9f} s is not before end {end:.9f} s")
    if duration is not None and end > duration:
        found.append(f"end {end:.9f} s is past the duration {duration:.9f} s")
    if bounds and min(bounds) < 0:
        found.append(f"frequency {min(bounds):.6f} Hz is below zero")
    if len(bounds) == 2 and low > high:
        found.append(f"low frequency {low:.6f} Hz is above the high one, {high:.6f} Hz")
    if rate is not None and bounds and 2 * max(bounds) > rate:
        top = f"{max(bounds):.6f} Hz is above half the sample rate"
        found.append(f"{top} {rate:.6f} Hz")
    return [f"row {e['source_row']}: {text}" for text in found]


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    fmt, table, files = d["format"], d["table"], d["source_files"]
    check(isinstance(fmt, str) and fmt in FORMATS, f"unknown format: {fmt!r}")
    check(isinstance(table, str) and table.strip(), "table must be a string, not blank")
    check(type(files) is int and files > 0, "source_files must be a positive integer")
    label = d.get("label_column")
    check(label is None or isinstance(label, str), "label_column must be a string")
    about = {} if d.get("recording") is None else d["recording"]
    check(isinstance(about, dict), "recording must be an object")
    name, duration, rate = map(about.get, ("name", "duration_s", "sample_rate_hz"))
    check(name is None or isinstance(name, str), "recording.name must be a string")
    for x in (duration, rate):
        ok = x is None or type(x) in (float, int) and 0 < x <= sys.float_info.max
        check(ok, "recording.duration_s and recording.sample_rate_hz must be positive")
    # Line ends only: str.splitlines() also splits at a form feed inside a label.
    split = enumerate(re.split(r"\r\n|\r|\n", table), 1)
    lines = [(n, line) for n, line in split if line.strip()]
    if fmt == "raven":
        read = read_raven(lines, files, label or None, name)
    elif fmt == "audacity":
        read = read_audacity(lines, files, name)
    else:
        read = read_birdnet(lines)
    reasons, events, findings = read.reasons, read.events, read.findings
    for e in events or []:
        findings += row_findings(e, duration, rate)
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
    ) as error:
        sys.exit(f"Input error: {error}")
