"""Classify evaluation recordings by whether a pretrained model may have seen them in training."""

import json
import re
import sys
import unicodedata
from datetime import date
from functools import partial
from pathlib import Path

SEEN, UNKNOWN, AFTER, UNDECLARED = CLASSES = (
    "likely-seen",
    "unknown",
    "after-cutoff",
    "not-in-declared-sources",
)
DATE = re.compile("[0-9]{4}-[0-9]{2}-[0-9]{2}")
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


def text(value, name):
    check(isinstance(value, str) and value.strip(), f"{name} must be non-empty text")
    return value


def archive_key(value, name):
    """Return an archive name as it is compared: its letters, marks and digits.

    Two spellings that differ in case, or in how an accented letter is written
    (one code point, or a letter and a combining mark), give one key. This is
    the caseless match of the Unicode Standard: NFD, case folding, NFD again,
    and NFD once more for marks that only a dropped character kept apart.
    """
    nfd = partial(unicodedata.normalize, "NFD")
    folded = nfd(nfd(text(value, name)).casefold())
    # General categories: L is a letter, M a mark and N a number.
    kept = [ch for ch in folded if unicodedata.category(ch)[0] in "LMN"]
    check(any(ch.isalnum() for ch in kept), f"{name} must hold a letter or a digit")
    return nfd("".join(kept))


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
    if uploaded and any(cutoff and cutoff >= uploaded for cutoff in cutoffs):
        return SEEN, BEFORE
    if uploaded is None:
        return UNKNOWN, NO_DATE
    return (UNKNOWN, NO_CUTOFF) if None in cutoffs else (AFTER, None)


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model = d["model"]
    check(isinstance(model, dict), "model must be an object")
    name, version = text(model["name"], "model.name"), model.get("version")
    if version is not None:
        text(version, "model.version")
    complete = d.get("sources_complete")
    ok = complete is None or isinstance(complete, bool)
    check(ok, "sources_complete must be true, false or null")
    cutoffs = {}  # The cutoffs of every training source, by folded archive name.
    for number, row in enumerate(rows(d, "training_sources"), 1):
        where = f"training_sources {number}"
        archive = archive_key(row["archive"], f"{where}: archive")
        cutoffs.setdefault(archive, []).append(day(row["cutoff"], f"{where}: cutoff"))
    evaluation = rows(d, "evaluation")
    items = []
    # For each cause, its archives as first written and the number of its items.
    named, tally = {why: {} for why in CAUSES}, dict.fromkeys(CAUSES, 0)
    for number, row in enumerate(evaluation, 1):
        where = f"evaluation {number}"
        archive = archive_key(row["archive"], f"{where}: archive")
        catalog_id = row["catalog_id"]
        if type(catalog_id) is not int:
            text(catalog_id, f"{where}: catalog_id")
        uploaded = day(row["uploaded"], f"{where}: uploaded")
        found, why = classify(uploaded, cutoffs.get(archive), complete)
        if why is not None:
            tally[why] += 1
            named[why].setdefault(archive, show(row["archive"]))
        given = {key: row[key] for key in ("archive", "catalog_id", "uploaded")}
        items.append({**given, "class": found})
    reasons = []
    for why, found in CAUSES.items():
        if tally[why]:
            share = f"{tally[why]} of {len(evaluation)} items"
            archives = ", ".join(named[why].values())
            reasons.append(f"{found}, {share}: {why}: {archives}")
    counts = {key: sum(item["class"] == key for item in items) for key in CLASSES}
    return dict(
        outcome="finding" if counts[SEEN] else "undetermined" if reasons else "pass",
        reasons=reasons,
        model={"name": name, "version": version},
        counts=counts,
        items=items,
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
