"""Score a linear probe on frozen embeddings against the majority baseline on grouped folds."""

import json
import sys
import unicodedata
from fractions import Fraction
from functools import partial
from pathlib import Path

LONGEST = 1000
LISTED = 20  # Group reasons that are written out. One line counts the rest.
MOST = 100000  # Rows. One pass, so the work stays within a fixed multiple of this.
WHOLE_HIGH = 10**15
# Every score is a ratio of two counts of at most MOST rows, or the difference
# of two such ratios, so it lies between -1 and 1 and its float is finite.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
show = partial(json.dumps, ensure_ascii=False)  # A name as it is written in JSON.
SCORES = (
    "balanced_accuracy",
    "baseline_balanced_accuracy",
    "balanced_accuracy_gain",
    "macro_f1",
    "baseline_macro_f1",
    "macro_f1_gain",
)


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


def apart(names, what):
    """Refuse two names of one kind that differ only in joiners or in spaces."""
    looks = {}
    for b in sorted(names):
        look = " ".join(b.translate(JOINERS).split())
        a = looks.setdefault(unicodedata.normalize("NFC", look), b)
        if a != b:
            raise ValueError(f"{what} {a!r} and {b!r} differ only in spaces or joiners")


def fields_of(obj, what):
    """Return the object with its keys in NFC, refusing a key that is not a name."""
    check(isinstance(obj, dict), f"{what} must be a JSON object")
    found = {}
    for key, value in obj.items():
        name = form(key, f"{what}: a key")
        check(name not in found, f"{what} holds the key {name!r} twice")
        found[name] = value
    return found


def shown(value):
    """A name as JSON writes it, or a whole number as digits without quotes."""
    return show(value) if isinstance(value, str) else str(value)


def rank(value):
    """Whole numbers before names, then by value or by the formed text."""
    return (isinstance(value, str), value)


def decimals(value):
    """Six decimals of the float nearest to an exact value, for a reason line."""
    return f"{float(value):.6f}"


def finite(value):
    """Say whether a comparison can see value. A huge int must not overflow."""
    try:
        return value % 1 == 0 or value == value
    except OverflowError:
        return False


def token(value, what):
    """Return a name, or a whole number from 0 to 1e15. 1.0 is 1. true is neither."""
    if isinstance(value, str):
        return form(value, what)
    ok = type(value) in (int, float) and finite(value)
    check(
        ok and value % 1 == 0 and 0 <= value <= WHOLE_HIGH,
        f"{what} must be a name or a whole number from 0 to 1e15",
    )
    return int(value)


def limit_of(found, key):
    """Return a declared minimum as the decimal that was written, or None."""
    value = found.get(key)
    if value is None:
        return None
    ok = type(value) in (int, float) and finite(value) and -1 <= value <= 1
    check(ok, f"{key} must be a number from -1 to 1")
    return Fraction(str(value))


def read(d):
    found = fields_of(d, "the input")
    if "predictions" not in found:
        raise KeyError("predictions")
    rows = found["predictions"]
    # The bound is checked before any row is read.
    check(
        isinstance(rows, list) and 1 <= len(rows) <= MOST,
        f"predictions must be a list of 1 to {MOST} objects",
    )
    limits = tuple(
        limit_of(found, key)
        for key in ("min_balanced_accuracy_gain", "min_macro_f1_gain")
    )
    parsed, folds, groups, labels = [], set(), set(), set()
    for number, row in enumerate(rows, 1):
        cells = fields_of(row, f"prediction {number}")
        item = []
        for key in ("fold", "group", "label", "predicted"):
            if key not in cells:
                raise KeyError(key)
            item.append(token(cells[key], f"prediction {number}: {key}"))
        parsed.append(tuple(item))
        for value, pool in zip(item, (folds, groups, labels, labels)):
            if isinstance(value, str):
                pool.add(value)
    apart(folds, "fold")
    apart(groups, "group")
    apart(labels, "label")
    return parsed, limits


def f1(positive, predicted, support):
    """Equation (1). Precision, recall and F1 are 0 when a denominator is 0."""
    precision = Fraction(positive, predicted) if predicted else Fraction(0)
    recall = Fraction(positive, support) if support else Fraction(0)
    if precision + recall == 0:
        return Fraction(0)
    return 2 * precision * recall / (precision + recall)


def measures(rows):
    """Pooled counts, the two scores and the groups that sit in two folds."""
    true, predicted, hit = {}, {}, {}
    folds_of, folds = {}, set()
    for fold, group, label, guess in rows:
        true[label] = true.get(label, 0) + 1
        predicted[guess] = predicted.get(guess, 0) + 1
        if label == guess:
            hit[label] = hit.get(label, 0) + 1
        folds.add(fold)
        folds_of.setdefault(group, set()).add(fold)
    classes = set(true) | set(predicted)  # The shared set is a rule of this helper.
    k, n = len(true), len(rows)
    balanced = sum(
        (Fraction(hit.get(label, 0), true[label]) for label in true), Fraction(0)
    ) / k
    macro = sum(
        (
            f1(hit.get(label, 0), predicted.get(label, 0), true.get(label, 0))
            for label in classes
        ),
        Fraction(0),
    ) / len(classes)
    most = max(true.values())
    majority = min((label for label, count in true.items() if count == most), key=rank)
    # Baseline: every clip is the majority true label. Recall is 1 for that
    # label and 0 for every other true label, so balanced accuracy is 1/K.
    baseline_ba = Fraction(1, k)
    baseline_macro = f1(true[majority], n, true[majority]) / len(classes)
    shared = sorted(
        ((group, len(held)) for group, held in folds_of.items() if len(held) > 1),
        key=lambda item: rank(item[0]),
    )
    return {
        "clip_count": n,
        "fold_count": len(folds),
        "true_label_count": k,
        "class_count": len(classes),
        "majority_label": majority,
        "balanced_accuracy": balanced,
        "baseline_balanced_accuracy": baseline_ba,
        "balanced_accuracy_gain": balanced - baseline_ba,
        "macro_f1": macro,
        "baseline_macro_f1": baseline_macro,
        "macro_f1_gain": macro - baseline_macro,
        "shared": shared,
    }


def judge(found, limits):
    """Findings first. One true label does not hide a gain below its minimum."""
    findings, unknown = [], []
    if found["fold_count"] == 1:
        unknown.append("there is 1 fold, so a group in two folds was not checked")
        groups = None
    else:
        lines = [
            f"group {shown(group)} is in {count} folds" for group, count in found["shared"]
        ]
        if len(lines) > LISTED:
            rest = len(lines) - LISTED
            lines = lines[:LISTED] + [f"{rest} more groups are not listed"]
        findings.extend(lines)
        groups = [group for group, _count in found["shared"]]
    if found["true_label_count"] == 1:
        unknown.append("there is 1 true label, so the result cannot be a pass")
    pairs = (
        ("min_balanced_accuracy_gain", "balanced_accuracy_gain"),
        ("min_macro_f1_gain", "macro_f1_gain"),
    )
    for (key, gain_key), limit in zip(pairs, limits):
        if limit is None:
            unknown.append(f"{key} is not declared, so {gain_key} was not judged")
            continue
        gain = found[gain_key]
        if gain < limit:  # Both are fractions. A value equal to its limit does not fail.
            findings.append(
                f"{gain_key} {decimals(gain)} is below {key} {decimals(limit)}"
            )
    outcome = "finding" if findings else "undetermined" if unknown else "pass"
    return outcome, findings + unknown, groups


def analyze(d):
    rows, limits = read(d)
    found = measures(rows)
    outcome, reasons, groups = judge(found, limits)
    result = {
        "outcome": outcome,
        "reasons": reasons,
        "clip_count": found["clip_count"],
        "fold_count": found["fold_count"],
        "true_label_count": found["true_label_count"],
        "class_count": found["class_count"],
        "majority_label": found["majority_label"],
        "groups_in_two_folds": groups,
    }
    for key in SCORES:
        result[key] = float(found[key])
    # The six scores sit between the counts and the group list.
    order = (
        "outcome", "reasons", "clip_count", "fold_count", "true_label_count",
        "class_count", "majority_label", *SCORES, "groups_in_two_folds",
    )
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
