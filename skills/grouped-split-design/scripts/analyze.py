"""Build a stratified split in which each individual, site, recorder and date stays inside one test fold."""

import json
import random
import sys
import unicodedata
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

LONGEST = 1000
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
# 2 * 2 * 1 * 20000, so the largest record list still fits two folds and one label.
MAX_WORK = 80000
PRECISION = 50
SCORE_STEP = Decimal(1).scaleb(-40)
LISTED = 20  # The missing labels that the reasons name. The rest are counted.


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


def need_text(value, what):
    check(isinstance(value, str), f"{what} must be text of 1 to {LONGEST} characters")
    return form(value, what)


def fields_of(obj, what):
    """Return the object with its keys in NFC, refusing a key that is not a name."""
    check(isinstance(obj, dict), f"{what} must be a JSON object")
    found = {}
    for key, value in obj.items():
        name = need_text(key, f"{what}: a key")
        check(name not in found, f"{what} holds the key {name!r} twice")
        found[name] = value
    return found


def whole(value, what, low, high):
    ok = type(value) in (int, float) and math_finite(value)
    check(ok and value % 1 == 0 and low <= value <= high, f"{what} must be a whole number from {low} to {high}")
    return int(value)


def math_finite(value):
    return value == value and value not in (float("inf"), float("-inf"))


def read(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    found = fields_of(d, "the input")
    for key in ("factors", "label", "n_splits", "seed", "records"):
        if key not in found:
            raise KeyError(key)
    raw_factors = found["factors"]
    check(
        isinstance(raw_factors, list) and 1 <= len(raw_factors) <= 8,
        "factors must be a list of 1 to 8 names",
    )
    factors = [need_text(item, f"factor {at}") for at, item in enumerate(raw_factors, 1)]
    check(len(set(factors)) == len(factors), "a factor name is repeated")
    apart(factors, "factor")
    label_field = need_text(found["label"], "label")
    check(label_field not in factors, "label uses a factor name")
    n_splits = whole(found["n_splits"], "n_splits", 2, 20)
    seed = whole(found["seed"], "seed", 0, 2**32 - 1)
    rows = found["records"]
    check(
        isinstance(rows, list) and 2 <= len(rows) <= 20000,
        "records must be a list of 2 to 20000 objects",
    )
    records = []
    for number, row in enumerate(rows, 1):
        cells = fields_of(row, f"record {number}")
        for factor in factors:
            check(factor in cells, f"record {number} lacks {factor}")
        check(label_field in cells, f"record {number} lacks {label_field}")
        values = {
            factor: need_text(cells[factor], f"record {number}: {factor}") for factor in factors
        }
        label = need_text(cells[label_field], f"record {number}: {label_field}")
        records.append((values, label))
    for factor in factors:
        apart([values[factor] for values, _label in records], factor)
    labels = [label for _values, label in records]
    apart(labels, "label")
    return factors, label_field, n_splits, seed, records


def find(parent, index):
    root = index
    while parent[root] != root:
        root = parent[root]
    while parent[index] != root:
        parent[index], index = root, parent[index]
    return root


def unite(parent, left, right):
    left, right = find(parent, left), find(parent, right)
    if left == right:
        return
    if left > right:
        left, right = right, left
    parent[right] = left


def components(factors, records):
    """Group records that share a value of any one factor, through a chain.

    A value is compared only with the same factor. The same spelling on two
    factors does not link the records.
    """
    parent = list(range(len(records)))
    for factor in factors:
        buckets = {}
        for index, (values, _label) in enumerate(records):
            buckets.setdefault(values[factor], []).append(index)
        for indexes in buckets.values():
            head = indexes[0]
            for other in indexes[1:]:
                unite(parent, head, other)
    members = {}
    for index in range(len(records)):
        members.setdefault(find(parent, index), []).append(index)
    return list(members.values())


def spread(counts):
    """Return the sum of squared deviations of one group's class counts.

    np.std divides by the same width for every group, and the square root
    keeps order on non-negative numbers, so this sum ranks groups as that
    standard deviation does.
    """
    width = len(counts)
    mean = Fraction(sum(counts), width)
    return sum(((Fraction(count) - mean) ** 2 for count in counts), Fraction(0))


def mean_std(fold_counts, totals):
    """Return the mean over classes of the population std across folds.

    The caller sets decimal precision to 50. The std is the square root of
    the mean squared deviation, which is np.std with its default ddof of 0.
    The mean is rounded to 40 decimals: equal scores can differ in the last
    digits of the roots, and that noise must not decide a tie.
    """
    folds = len(fold_counts)
    score = Decimal(0)
    for label, total in enumerate(totals):
        props = [Fraction(row[label], total) for row in fold_counts]
        mean = sum(props, Fraction(0)) / folds
        var = sum(((prop - mean) ** 2 for prop in props), Fraction(0)) / folds
        if var:
            score += (Decimal(var.numerator) / Decimal(var.denominator)).sqrt()
    return (score / len(totals)).quantize(SCORE_STEP)


def permute(rng, order):
    """Fisher-Yates from the end, using only random()."""
    items = list(order)
    for i in range(len(items) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        items[i], items[j] = items[j], items[i]
    return items


def analyze(d):
    factors, _label_field, n_splits, seed, records = read(d)
    grouped = components(factors, records)
    label_names = sorted({label for _values, label in records})
    label_at = {label: index for index, label in enumerate(label_names)}
    totals = [0] * len(label_names)
    for _values, label in records:
        totals[label_at[label]] += 1
    # Before the loop below, which costs groups times labels.
    if n_splits > len(grouped):
        raise ValueError(f"n_splits {n_splits} is greater than the {len(grouped)} groups")
    if all(n_splits > count for count in totals):
        raise ValueError(
            f"n_splits {n_splits} is greater than the number of records of every label"
        )
    check(
        n_splits * n_splits * len(label_names) * len(grouped) <= MAX_WORK,
        "n_splits squared times the number of labels times the number of groups "
        "must be at most 80000",
    )
    groups = []
    ordered_factors = sorted(factors)
    for indexes in grouped:
        counts = [0] * len(label_names)
        for index in indexes:
            counts[label_at[records[index][1]]] += 1
        factor_values = []
        key = []
        for factor in ordered_factors:
            values = sorted({records[index][0][factor] for index in indexes})
            factor_values.append({"factor": factor, "values": values})
            key.extend((factor, value) for value in values)
        present = [
            {"label": label, "records": counts[label_at[label]]}
            for label in label_names
            if counts[label_at[label]]
        ]
        groups.append(
            {
                "records": len(indexes),
                "counts": counts,
                "spread": spread(counts),
                "factors": factor_values,
                "labels": present,
                "key": tuple(key),
            }
        )
    groups.sort(key=lambda group: group["key"])
    order = permute(random.Random(seed), range(len(groups)))
    order.sort(key=lambda index: groups[index]["spread"], reverse=True)
    fold_counts = [[0] * len(label_names) for _ in range(n_splits)]
    fold_of = [0] * len(groups)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for index in order:
            vector = groups[index]["counts"]
            best = None
            best_key = None
            for fold in range(n_splits):
                for label, count in enumerate(vector):
                    fold_counts[fold][label] += count
                score = mean_std(fold_counts, totals)
                for label, count in enumerate(vector):
                    fold_counts[fold][label] -= count
                key = (score, sum(fold_counts[fold]), fold)
                if best_key is None or key < best_key:
                    best_key = key
                    best = fold
            for label, count in enumerate(vector):
                fold_counts[best][label] += count
            fold_of[index] = best
    limit = len(records) // n_splits + (1 if len(records) % n_splits else 0)
    reasons = []
    for index, group in enumerate(groups):
        if group["records"] > limit:
            reasons.append(
                f"group {index} has {group['records']} records, above the {limit} "
                "a test fold of an equal split can hold"
            )
    emitted = []
    for index, group in enumerate(groups):
        emitted.append(
            {
                "group": index,
                "fold": fold_of[index],
                "records": group["records"],
                "factors": group["factors"],
                "labels": group["labels"],
            }
        )
    folds = []
    missing = []
    for fold in range(n_splits):
        rows = []
        for label, total in zip(label_names, totals):
            test = fold_counts[fold][label_at[label]]
            rows.append(
                {"label": label, "test_records": test, "train_records": total - test}
            )
            if test == 0:
                missing.append(f"test fold {fold} is missing {label}")
            if total - test == 0:
                missing.append(f"train side of fold {fold} is missing {label}")
        folds.append(
            {
                "fold": fold,
                "group_count": sum(item == fold for item in fold_of),
                "record_count": sum(fold_counts[fold]),
                "labels": rows,
            }
        )
    if len(missing) > LISTED:
        rest = f"{len(missing) - LISTED} more missing labels are not listed here"
        missing = missing[:LISTED] + [rest]
    reasons += missing
    return {
        "outcome": "finding" if reasons else "pass",
        "reasons": reasons,
        "record_count": len(records),
        "group_count": len(groups),
        "label_count": len(label_names),
        "n_splits": n_splits,
        "seed": seed,
        "fold_record_limit": limit,
        "labels": [
            {"label": label, "records": count}
            for label, count in zip(label_names, totals)
        ],
        "groups": emitted,
        "folds": folds,
    }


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
