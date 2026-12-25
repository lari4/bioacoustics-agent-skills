"""Classify evaluation recordings by whether a pretrained model may have seen them."""

import json
import re
import sys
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
NOT_LISTED = "the archive is not in training_sources and sources_complete is not true"
OPEN = "a cutoff of the archive is null and none is on or after the upload date"
# Why an item is not cleared, in the order the reasons are listed: the finding first.
CAUSES = (
    (SEEN, "uploaded on or before a cutoff of the archive"),
    (UNKNOWN, NOT_LISTED),
    (UNKNOWN, "uploaded is null, so there is no date to compare"),
    (UNKNOWN, OPEN),
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, name):
    check(isinstance(value, str) and value.strip(), f"{name} must be non-empty text")
    return value


def fold(value, name):
    """Return an archive name in lower case, without spaces and punctuation."""
    folded = "".join(ch for ch in text(value, name).casefold() if ch.isalnum())
    check(folded, f"{name} must hold a letter or a digit")
    return folded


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
    """Return the class of one item and the index of its cause, None when cleared."""
    if cutoffs is None:  # No training source names the archive.
        return (UNDECLARED, None) if complete else (UNKNOWN, 1)
    if uploaded and any(cutoff and cutoff >= uploaded for cutoff in cutoffs):
        return SEEN, 0
    if uploaded is None:
        return UNKNOWN, 2
    return (UNKNOWN, 3) if None in cutoffs else (AFTER, None)


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model = d["model"]
    check(isinstance(model, dict), "model must be an object")
    name, version = text(model["name"], "model.name"), model.get("version")
    check(version is None or text(version, "model.version"), "")
    complete = d.get("sources_complete")
    ok = complete is None or isinstance(complete, bool)
    check(ok, "sources_complete must be true, false or null")
    cutoffs = {}  # The cutoffs of every training source, by folded archive name.
    for number, row in enumerate(rows(d, "training_sources"), 1):
        where = f"training_sources {number}"
        archive = fold(row["archive"], f"{where}: archive")
        cutoffs.setdefault(archive, []).append(day(row["cutoff"], f"{where}: cutoff"))
    evaluation = rows(d, "evaluation")
    items, named = [], [{} for _ in CAUSES]
    tally = [0] * len(CAUSES)  # The number of items each cause accounts for.
    for number, row in enumerate(evaluation, 1):
        where = f"evaluation {number}"
        archive = fold(row["archive"], f"{where}: archive")
        catalog_id = row["catalog_id"]
        if type(catalog_id) is not int:
            text(catalog_id, f"{where}: catalog_id")
        uploaded = day(row["uploaded"], f"{where}: uploaded")
        found, cause = classify(uploaded, cutoffs.get(archive), complete)
        if cause is not None:
            tally[cause] += 1
            named[cause].setdefault(archive, show(row["archive"]))  # As first written.
        given = {key: row[key] for key in ("archive", "catalog_id", "uploaded")}
        items.append({**given, "class": found})
    reasons = []
    for (found, why), count, spelled in zip(CAUSES, tally, named):
        if count:
            share = f"{count} of {len(evaluation)} items"
            reasons.append(f"{found}, {share}: {why}: {', '.join(spelled.values())}")
    counts = {key: sum(item["class"] == key for item in items) for key in CLASSES}
    return {
        "outcome": "finding" if tally[0] else "undetermined" if reasons else "pass",
        "reasons": reasons,
        "model": {"name": name, "version": version},
        "counts": counts,
        "items": items,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(analyze(payload), indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, LookupError, AttributeError) as error:
        sys.exit(f"Input error: {error}")
