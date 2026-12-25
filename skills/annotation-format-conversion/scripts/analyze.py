"""Convert a Raven, Audacity or BirdNET annotation table to the shared event format."""

import csv
import json
import math
import sys
from pathlib import Path

BEGIN, END, OFFSET = "Begin Time (s)", "End Time (s)", "File Offset (s)"
LOW, HIGH, FILES = "Low Freq (Hz)", "High Freq (Hz)", ("Begin File", "Begin Path")
BIRDNET = ("Start (s)", "End (s)", "Confidence", "File", "Scientific name")
KEYS = "recording start_s end_s low_hz high_hz label channel score source_row".split()
OUTPUT = "outcome reasons events columns_not_carried rows_collapsed".split()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(text, row, name, blank=False):
    """Return a cell as a float, or None for a blank cell where blank is allowed."""
    if blank and not text.strip():
        return None
    try:
        value = float(text)
        check(math.isfinite(value) and "_" not in text, "")
    except ValueError:
        raise ValueError(f"row {row}: {name} is not a number: {text!r}") from None
    return value


def table_rows(lines, needed, split=lambda line: line.split("\t")):
    """Return the header, the data rows by header name and the missing columns."""
    header = [cell.strip("\ufeff \t") for cell in split(lines[0][1])]
    pad = [""] * len(header)
    rows = [(n, dict(zip(header, split(line) + pad))) for n, line in lines[1:]]
    return header, rows, [f"missing column {c!r}" for c in needed if c not in header]


def read_raven(lines, d, name):
    """Read a selection table by header and collapse the views of one selection."""
    label = d.get("label_column")
    check(label is None or isinstance(label, str), "label_column must be a string")
    header, rows, missing = table_rows(lines, [BEGIN, END] + [label] * bool(label))
    file = next((c for c in FILES if c in header), None)
    if d["source_files"] > 1 and (file is None or OFFSET not in header):
        missing.append(f"source_files is above 1 without {FILES[0]} and {OFFSET}")
    if missing:
        return missing, None, None, None, []
    used = (BEGIN, END, OFFSET, LOW, HIGH, "Selection", "Channel", label, file)
    events, seen, collapsed, clashes = [], {}, 0, []
    for n, row in rows:
        values = [number(row[c], n, c) for c in (BEGIN, END)]
        values += [number(row.get(c, ""), n, c, True) for c in (LOW, HIGH, "Channel")]
        key = (row.get("Selection", "").strip(), values[4], row.get(file))
        if key[0] and key in seen:
            collapsed += 1
            if seen[key][1] != values:
                clashes.append(f"rows {seen[key][0]} and {n} of one selection disagree")
            continue
        seen[key] = (n, values)
        begin, end, low, high, channel = values
        # A file offset counts from the start of the file; a begin time may not.
        start = number(row[OFFSET], n, OFFSET) if OFFSET in row else begin
        stop = end if start == begin else start + (end - begin)
        recording = row[file].strip() or None if file else name
        text = row[label].strip() or None if label else None
        channel = None if channel is None else int(channel)
        events.append([recording, start, stop, low, high, text, channel, None, n])
    return [], events, [c for c in header if c not in used], collapsed, clashes


def read_audacity(lines, d, name):
    """Read a label file by position; a backslash line holds a label's frequencies."""
    if d["source_files"] > 1:
        return ["source_files is above 1 and labels name no file"], None, None, None, []
    events, extra, after_label = [], 0, False
    for n, line in lines:
        c = line.split("\t") + ["", ""]  # The cells; a label may be left out.
        if c[0].strip() == "\\":
            check(after_label, f"row {n}: frequencies without a label line before them")
            pair = [number(cell, n, "a frequency") for cell in c[1:3]]
            events[-1][3:5] = [None if f == -1 else f for f in pair]  # -1: undefined.
        else:
            times = [number(cell, n, "a time") for cell in c[:2]]
            events.append([name, *times, *[None] * 5, n])
            events[-1][5] = c[2].strip() or None
            extra = max(extra, len(c) - 5)
        after_label = c[0].strip() != "\\"
    return [], events, [f"column {i + 4}" for i in range(extra)], 0, []


def read_birdnet(lines, d, name):
    """Read a BirdNET-Analyzer csv result by header."""
    check(max(len(s) for _, s in lines) < csv.field_size_limit(), "a row is too long")
    header, rows, missing = table_rows(lines, BIRDNET, lambda s: next(csv.reader([s])))
    if missing:
        return missing, None, None, None, []
    events = []
    for n, row in rows:
        start, end, score = (number(row[c], n, c) for c in BIRDNET[:3])
        file, label = (row[c].strip() or None for c in BIRDNET[3:])
        events.append([file, start, end, None, None, label, None, score, n])
    return [], events, [c for c in header if c not in BIRDNET], 0, []


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    fmt, table, files = d["format"], d["table"], d["source_files"]
    readers = {"raven": read_raven, "audacity": read_audacity, "birdnet": read_birdnet}
    check(isinstance(fmt, str) and fmt in readers, f"unknown format: {fmt!r}")
    check(isinstance(table, str) and table.strip(), "table must be a string, not blank")
    check(type(files) is int and files > 0, "source_files must be a positive integer")
    about = {} if d.get("recording") is None else d["recording"]
    check(isinstance(about, dict), "recording must be an object")
    name, duration, rate = map(about.get, ("name", "duration_s", "sample_rate_hz"))
    check(name is None or isinstance(name, str), "recording.name must be a string")
    for x in (duration, rate):
        ok = x is None or type(x) in (float, int) and 0 < x < math.inf
        check(ok, "recording.duration_s and recording.sample_rate_hz must be positive")
    lines = [(n, s) for n, s in enumerate(table.splitlines(), 1) if s.strip()]
    reasons, events, unused, collapsed, findings = readers[fmt](lines, d, name)
    for e in events or []:
        row, top = f"row {e[8]}", max([f for f in e[3:5] if f is not None], default=0)
        if e[1] >= e[2]:
            findings.append(f"{row}: start {e[1]} s is not before end {e[2]} s")
        if duration is not None and e[2] > duration:
            findings.append(f"{row}: end {e[2]} s is past the duration {duration} s")
        if rate is not None and 2 * top > rate:
            findings.append(f"{row}: {top} Hz is above half the sample rate {rate} Hz")
    if events == []:
        reasons.append("the table has a header row and no data rows")
    if events and duration is None:
        reasons.append("recording.duration_s is not given: no end was checked")
    if rate is None and any(f is not None for e in events or [] for f in e[3:5]):
        reasons.append("recording.sample_rate_hz is not given: no frequency checked")
    outcome = "finding" if findings else "undetermined" if reasons else "pass"
    events = events and [dict(zip(KEYS, e)) for e in events]
    return dict(zip(OUTPUT, (outcome, findings + reasons, events, unused, collapsed)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(analyze(payload), indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, LookupError, AttributeError) as error:
        sys.exit(f"Input error: {error}")
