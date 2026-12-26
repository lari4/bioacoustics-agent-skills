"""Classify evaluation recordings by whether a pretrained model may have seen them in training."""

import json
import re
import sys
import unicodedata
from datetime import date
from fractions import Fraction
from functools import partial
from pathlib import Path

SEEN, UNKNOWN, AFTER, UNDECLARED = CLASSES = (
    "likely-seen",
    "unknown",
    "after-cutoff",
    "not-in-declared-sources",
)
DATE = re.compile("[0-9]{4}-[0-9]{2}-[0-9]{2}")
ID_RANGE = "catalog_id as a whole number must be from 0 to 1e15"  # Exact in a float.
LONGEST = 1000  # The characters of a name: a model, a version, an archive, an id.
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
show = partial(json.dumps, ensure_ascii=False)  # A name as it is written in JSON.
BEFORE = "uploaded on or before a cutoff of the archive"
NOT_LISTED = "the archive is not in training_sources and sources_complete is not true"
NO_DATE = "uploaded is null, so there is no date to compare"
NO_CUTOFF = "a cutoff of the archive is null and none is on or after the upload date"
# Why an item is not cleared, with the class it then has. The reasons are listed
# in this order: the finding first.
CAUSES = {BEFORE: SEEN, NOT_LISTED: UNKNOWN, NO_DATE: UNKNOWN, NO_CUTOFF: UNKNOWN}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def form(value, what):
    """Return a name in the one form that is compared, counted and written: NFC."""
    text = unicodedata.normalize("NFC", value) if isinstance(value, str) else ""
    check(0 < len(text) <= LONGEST, f"{what} must be text of 1 to {LONGEST} characters")
    plain = text.isprintable() and text == text.strip() and UNSEEN.isdisjoint(text)
    for at, c in enumerate("" if plain else text, 1):
        inside = ord(c) in SPACES or ord(c) in JOINERS
        ok = 1 < at < len(text) if inside else c.isprintable() and c not in UNSEEN
        where = f"{what}: character {at} of {len(text)}, U+{ord(c):04X},"
        check(ok, f"{where} is no part of a name" + " at an end of it" * inside)
    return text


def archive_key(archive, name):
    """Return the name of an archive as it is matched: its letters, marks and digits.

    The name is decomposed (NFD) and loses every other character. What is left is
    matched without case as the Unicode Standard does it: NFD, case folding, NFD.
    Folding comes last because it turns the mark U+0345 into a letter: the marks
    that a dropped character kept apart take their canonical order first.
    """
    nfd = partial(unicodedata.normalize, "NFD")
    # General categories: L is a letter, M a mark and N a number.
    kept = [c for c in nfd(archive) if unicodedata.category(c)[0] in "LMN"]
    check(any(c.isalnum() for c in kept), f"{name}: archive holds no letter or digit")
    return nfd(nfd("".join(kept)).casefold())


def day(value, name):
    """Return a date written as YYYY-MM-DD, or None for null."""
    if value is None:
        return None
    ok = isinstance(value, str) and DATE.fullmatch(value)
    check(ok, f"{name} must be a date as YYYY-MM-DD, or null")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{name}: {value} is not a day of the calendar") from None


def rows(d, key):
    """Return a required list of objects, which may not be empty."""
    found = d[key]
    check(isinstance(found, list) and found, f"{key} must be a non-empty list")
    for number, row in enumerate(found, 1):
        check(isinstance(row, dict), f"{key} {number} must be an object")
    return found


def classify(uploaded, cutoffs, complete):
    """Return the class of one item and why it is not cleared, None when it is."""
    if cutoffs is None:  # No training source names the archive.
        return (UNDECLARED, None) if complete else (UNKNOWN, NOT_LISTED)
    latest, undated = cutoffs  # Its latest cutoff, and whether one is null.
    if uploaded and latest and latest >= uploaded:
        return SEEN, BEFORE
    if uploaded is None:
        return UNKNOWN, NO_DATE
    return (UNKNOWN, NO_CUTOFF) if undated else (AFTER, None)


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model = d["model"]
    check(isinstance(model, dict), "model must be an object")
    name, version = form(model["name"], "model.name"), model.get("version")
    version = None if version is None else form(version, "model.version")
    complete = d.get("sources_complete")
    ok = complete is None or isinstance(complete, bool)
    check(ok, "sources_complete must be true, false or null")
    # For each archive key, its latest cutoff and whether one is null: an item
    # is classified without a look at every source of its archive.
    cutoffs = {}
    for number, row in enumerate(rows(d, "training_sources"), 1):
        where = f"training_sources {number}"
        archive = archive_key(form(row["archive"], f"{where}: archive"), where)
        cutoff = day(row["cutoff"], f"{where}: cutoff")
        latest, undated = cutoffs.get(archive, (None, False))
        latest = max(filter(None, (latest, cutoff)), default=None)
        cutoffs[archive] = (latest, undated or cutoff is None)
    items = []
    # For each cause and archive key, the name on each of its items: a reason counts
    # them and lists the one first by its code points, before it is put in quotes.
    named = {why: {} for why in CAUSES}
    for number, row in enumerate(rows(d, "evaluation"), 1):
        where = f"evaluation {number}"
        written = form(row["archive"], f"{where}: archive")
        archive = archive_key(written, where)
        catalog_id = row["catalog_id"]
        if type(catalog_id) in (float, int):  # 7.0 is the whole number 7.
            check(catalog_id % 1 == 0 <= catalog_id <= 10**15, f"{where}: {ID_RANGE}")
            catalog_id = int(catalog_id)
        else:
            catalog_id = form(catalog_id, f"{where}: catalog_id")
        uploaded = day(row["uploaded"], f"{where}: uploaded")
        found, why = classify(uploaded, cutoffs.get(archive), complete)
        if why is not None:
            named[why].setdefault(archive, []).append(written)
        given = {"archive": written, "catalog_id": catalog_id}
        items.append({**given, "uploaded": row["uploaded"], "class": found})
    reasons = []
    for why, names in named.items():
        if names:
            share = f"{sum(map(len, names.values()))} of {len(items)} items"
            archives = ", ".join(map(show, sorted(map(min, names.values()))))
            reasons.append(f"{CAUSES[why]}, {share}: {why}: {archives}")
    counts = {key: sum(item["class"] == key for item in items) for key in CLASSES}
    return dict(
        outcome="finding" if counts[SEEN] else "undetermined" if reasons else "pass",
        reasons=reasons,
        model={"name": name, "version": version},
        counts=counts,
        items=items,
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
