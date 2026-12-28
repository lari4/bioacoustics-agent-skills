"""Measure how much of a classification score recorder or site alone could explain."""

import json
import sys
import unicodedata
from fractions import Fraction
from functools import partial
from pathlib import Path

LONGEST = 1000
MOST = 100000  # Rows. One pass, so the work stays within a fixed multiple of this.
WHOLE_HIGH = 10**15
# A ratio of two counts of at most MOST, or a difference of two, lies in -1 to 1.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
show = partial(json.dumps, ensure_ascii=False)
RESERVED = ("label", "predicted_pooled", "predicted_held_out")
PREDICTED = ("predicted_pooled", "predicted_held_out")
SCORES = (
    "majority_accuracy", "lookup_accuracy", "lookup_gain",
    "pooled_accuracy", "held_out_accuracy", "held_out_drop",
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def form(value, what):
    text = unicodedata.normalize("NFC", value) if isinstance(value, str) else ""
    check(0 < len(text) <= LONGEST, f"{what} must be text of 1 to {LONGEST} characters")
    plain = text.isprintable() and text == text.strip() and UNSEEN.isdisjoint(text)
    for at, c in enumerate("" if plain else text, 1):
        inside = ord(c) in SPACES or ord(c) in JOINERS
        ok = 1 < at < len(text) if inside else c.isprintable() and c not in UNSEEN
        where = f"{what}: character {at} of {len(text)}, U+{ord(c):04X},"
        check(ok, f"{where} is no part of a name" + " at an end of it" * inside)
    return text


def apart(names, what):
    looks = {}
    for b in sorted(names):
        look = " ".join(b.translate(JOINERS).split())
        a = looks.setdefault(unicodedata.normalize("NFC", look), b)
        if a != b:
            raise ValueError(f"{what} {a!r} and {b!r} differ only in spaces or joiners")


def fields_of(obj, what):
    check(isinstance(obj, dict), f"{what} must be a JSON object")
    found = {}
    for key, value in obj.items():
        name = form(key, f"{what}: a key")
        check(name not in found, f"{what} holds the key {name!r} twice")
        found[name] = value
    return found


def shown(value):
    return show(value) if isinstance(value, str) else str(value)


def rank(value):
    return (isinstance(value, str), value)


def decimals(value):
    return f"{float(value):.6f}"


def finite(value):
    try:
        return value % 1 == 0 or value == value
    except OverflowError:
        return False


def token(value, what):
    if isinstance(value, str):
        return form(value, what)
    ok = type(value) in (int, float) and finite(value)
    check(
        ok and value % 1 == 0 and 0 <= value <= WHOLE_HIGH,
        f"{what} must be a name or a whole number from 0 to 1e15",
    )
    return int(value)


def limit_of(found, key):
    value = found.get(key)
    if value is None:
        return None
    ok = type(value) in (int, float) and finite(value) and 0 <= value <= 1
    check(ok, f"{key} must be a number from 0 to 1")
    return Fraction(str(value))


def read(d):
    found = fields_of(d, "the input")
    if "factor" not in found:
        raise KeyError("factor")
    if "rows" not in found:
        raise KeyError("rows")
    factor = form(found["factor"], "factor")
    check(factor not in RESERVED, f"factor must not be {factor}")
    rows = found["rows"]
    # The bound is checked before any row is read.
    check(
        isinstance(rows, list) and 1 <= len(rows) <= MOST,
        f"rows must be a list of 1 to {MOST} objects",
    )
    limits = tuple(limit_of(found, key) for key in ("max_lookup_gain", "max_held_out_drop"))
    parsed, labels, values, seen = [], set(), set(), {key: 0 for key in PREDICTED}
    for number, row in enumerate(rows, 1):
        cells = fields_of(row, f"row {number}")
        if "label" not in cells:
            raise KeyError("label")
        if factor not in cells:
            raise KeyError(factor)
        label = token(cells["label"], f"row {number}: label")
        value = token(cells[factor], f"row {number}: {factor}")
        guesses = []
        for key in PREDICTED:
            if key not in cells:
                guesses.append(None)
                continue
            seen[key] += 1
            guesses.append(token(cells[key], f"row {number}: {key}"))
        parsed.append((value, label, *guesses))
        for piece in (label, *guesses):
            if isinstance(piece, str):
                labels.add(piece)
        if isinstance(value, str):
            values.add(value)
    n = len(rows)
    for key in PREDICTED:
        check(seen[key] in (0, n), f"{key} is present in some rows only")
    apart(labels, "label")
    apart(values, "factor value")
    return parsed, limits, factor, tuple(seen[key] == n for key in PREDICTED)


def chosen(counts):
    top = max(counts.values())
    label = min((label for label, count in counts.items() if count == top), key=rank)
    return label, top


def measures(rows, present):
    true, by_value, hits = {}, {}, [0, 0]
    for value, label, pooled, held in rows:
        true[label] = true.get(label, 0) + 1
        bucket = by_value.setdefault(value, {})
        bucket[label] = bucket.get(label, 0) + 1
        for index, guess in enumerate((pooled, held)):
            if present[index] and guess == label:
                hits[index] += 1
    majority, majority_count = chosen(true)
    lookups, lookup_count = [], 0
    for value, counts in by_value.items():
        label, count = chosen(counts)
        lookups.append((value, label))
        lookup_count += count
    lookups.sort(key=lambda item: rank(item[0]))
    n = len(rows)
    majority_accuracy = Fraction(majority_count, n)
    lookup_accuracy = Fraction(lookup_count, n)
    pooled = Fraction(hits[0], n) if present[0] else None
    held = Fraction(hits[1], n) if present[1] else None
    drop = pooled - held if present == (True, True) else None
    return {
        "row_count": n, "factor_value_count": len(by_value),
        "majority_label": majority, "majority_accuracy": majority_accuracy,
        "lookup_accuracy": lookup_accuracy,
        "lookup_gain": lookup_accuracy - majority_accuracy,
        "lookups": lookups, "pooled_accuracy": pooled,
        "held_out_accuracy": held, "held_out_drop": drop, "present": present,
    }


def judge(found, limits, factor):
    findings, unknown = [], []
    gain_limit, drop_limit = limits
    if found["factor_value_count"] == 1:
        unknown.append(f"factor {shown(factor)} has 1 value, so the lookup was not judged")
    if gain_limit is None:
        unknown.append("max_lookup_gain is not declared, so lookup_gain was not judged")
    elif found["factor_value_count"] > 1 and found["lookup_gain"] > gain_limit:
        findings.append(
            f"lookup_gain {decimals(found['lookup_gain'])} is above max_lookup_gain {decimals(gain_limit)}"
        )
    missing = [key for key, there in zip(PREDICTED, found["present"]) if not there]
    if missing:
        word = "are" if len(missing) == 2 else "is"
        unknown.append(f"{' and '.join(missing)} {word} absent, so the held-out drop was not computed")
    if drop_limit is None:
        unknown.append("max_held_out_drop is not declared, so held_out_drop was not judged")
    elif found["held_out_drop"] is not None and found["held_out_drop"] > drop_limit:
        findings.append(
            f"held_out_drop {decimals(found['held_out_drop'])} is above max_held_out_drop {decimals(drop_limit)}"
        )
    outcome = "finding" if findings else "undetermined" if unknown else "pass"
    return outcome, findings + unknown


def analyze(d):
    rows, limits, factor, present = read(d)
    found = measures(rows, present)
    outcome, reasons = judge(found, limits, factor)
    result = {
        "outcome": outcome,
        "reasons": reasons,
        "factor": factor,
        "row_count": found["row_count"],
        "factor_value_count": found["factor_value_count"],
        "majority_label": found["majority_label"],
        "lookups": [[value, label] for value, label in found["lookups"]],
    }
    for key in SCORES:
        value = found[key]
        result[key] = None if value is None else float(value)
    order = ("outcome", "reasons", "factor", "row_count", "factor_value_count",
             "majority_label", *SCORES[:3], "lookups", *SCORES[3:])
    return {key: result[key] for key in order}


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
