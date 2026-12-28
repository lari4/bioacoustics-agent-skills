"""Score a clustering by its silhouette and by its agreement with a second partition of the same items."""

import json
import sys
import unicodedata
from fractions import Fraction
from pathlib import Path

LONGEST = 1000
ITEMS = 500
WHOLE = 10**15
# Distances are 0 or at most 1e6 and a row has at most 499 others, so a sum is
# at most 499e6 and every ratio stays in -1 to 1. Pair counts are at most
# 500 * 499 / 2, so the adjusted Rand ratio is finite. float() of each is too.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}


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


def finite(value):
    try:  # A whole number a float cannot hold is ValueError, not OverflowError.
        return value == value and value * 0 == 0
    except OverflowError:
        return False


def limit_of(value, what):
    ok = type(value) in (int, float) and finite(value) and -1 <= value <= 1
    check(ok, f"{what} must be a number from -1 to 1")
    return Fraction(str(value))


def label_of(value, what):
    if isinstance(value, str):
        return form(value, what)
    ok = type(value) in (int, float) and finite(value)
    check(ok and value % 1 == 0 and -WHOLE <= value <= WHOLE, f"{what} must be a name or a whole number from -1e15 to 1e15")
    return int(value)


def decimals(value):
    return f"{float(value):.6f}"


def items_of(found):
    if "items" not in found:
        raise KeyError("items")
    items = found["items"]
    check(isinstance(items, list) and 2 <= len(items) <= ITEMS, f"items must be a list of 2 to {ITEMS} names")
    # The length was checked before a name or the matrix is read.
    names = [form(item, f"item {n}") for n, item in enumerate(items, 1)]
    check(len(set(names)) == len(names), "an item name is repeated")
    apart(names, "item")
    return names


def distance_of(value, what):
    message = f"{what} must be 0 or from 1e-6 to 1e6"
    check(type(value) in (int, float) and finite(value), message)
    exact = Fraction(str(value))  # The written decimal, so 1e-6 and 1e6 compare exactly.
    check(exact == 0 or Fraction("1e-6") <= exact <= Fraction("1e6"), message)
    return exact


def matrix_of(raw, n):
    check(isinstance(raw, list) and len(raw) == n, "distances must be a square matrix, one row per item")
    rows = []
    for i, row in enumerate(raw, 1):
        check(isinstance(row, list) and len(row) == n, f"distances row {i} must hold {n} numbers")
        rows.append([distance_of(cell, f"distances row {i} column {j}") for j, cell in enumerate(row, 1)])
    for i in range(n):
        check(rows[i][i] == 0, f"distances row {i + 1} column {i + 1} must be 0")
        for j in range(i):
            check(rows[i][j] == rows[j][i], f"distances row {i + 1} column {j + 1} differs from its transpose")
    return rows


def labels_of(raw, n, what):
    check(isinstance(raw, list) and len(raw) == n, f"{what} must be a list of {n} labels")
    labels = [label_of(item, f"{what} {i}") for i, item in enumerate(raw, 1)]
    apart([item for item in labels if isinstance(item, str)], what)
    return labels


def silhouettes(matrix, labels):
    # Rousseeuw (1987), section 2. One walk of each row. Sums are fractions.
    codes, sizes = {}, []
    for label in labels:
        if label not in codes:
            codes[label] = len(sizes)
            sizes.append(0)
        sizes[codes[label]] += 1
    k = len(sizes)
    if k == 1 or k == len(labels):
        return None
    own = [codes[label] for label in labels]
    scores = []
    for i, code in enumerate(own):
        if sizes[code] == 1:
            scores.append(Fraction(0))  # A singleton beside another cluster.
            continue
        sums = [Fraction(0)] * k
        for j, other in enumerate(own):
            if i != j:
                sums[other] += matrix[i][j]
        a = sums[code] / (sizes[code] - 1)
        b = min(sums[c] / sizes[c] for c in range(k) if c != code)
        scores.append(Fraction(0) if a == b else (b - a) / max(a, b))  # a == b covers 0 == 0.
    return scores


def adjusted_rand(left, right):
    # Vinh, Epps and Bailey (2010), page 2839, from the contingency table.
    table, row, col = {}, {}, {}
    for one, two in zip(left, right):
        table[one, two] = table.get((one, two), 0) + 1
        row[one] = row.get(one, 0) + 1
        col[two] = col.get(two, 0) + 1
    pairs = lambda counts: sum(count * (count - 1) // 2 for count in counts)
    n11 = pairs(table.values())
    same_u, same_v = pairs(row.values()), pairs(col.values())
    total = len(left) * (len(left) - 1) // 2
    n01, n10 = same_u - n11, same_v - n11
    n00 = total - n11 - n01 - n10
    denom = (n00 + n01) * (n01 + n11) + (n00 + n10) * (n10 + n11)
    if denom == 0:
        return None
    return Fraction(2 * (n00 * n11 - n01 * n10), denom)


def cluster_rows(labels, scores):
    groups = {}
    held = scores if scores is not None else [None] * len(labels)
    for label, score in zip(labels, held):
        groups.setdefault(label, []).append(score)
    rows = []
    for label in sorted(groups, key=lambda lab: (isinstance(lab, str), lab)):
        members = groups[label]
        mean = None if scores is None else sum(members, Fraction(0)) / len(members)
        rows.append({"label": label, "count": len(members), "silhouette": None if mean is None else float(mean)})
    return rows


def judge(overall, index, other_missing, sil_limit, ari_limit, clusters, n):
    findings, unknown = [], []
    if clusters == 1:
        unknown.append("labels has one cluster, so b(i) is undefined and the silhouette was not computed")
    elif clusters == n:
        unknown.append("every item is its own cluster, so the silhouette was not computed")
    elif sil_limit is None:
        unknown.append("min_silhouette is not declared, so the silhouette was not judged")
    elif overall < sil_limit:
        findings.append(f"silhouette {decimals(overall)} is below min_silhouette {decimals(sil_limit)}")
    if other_missing:
        unknown.append("other_labels is not declared, so the adjusted Rand index was not computed")
    elif index is None:
        unknown.append("the adjusted Rand denominator is zero, so the index was not computed")
    elif ari_limit is None:
        unknown.append("min_adjusted_rand is not declared, so the adjusted Rand index was not judged")
    elif index < ari_limit:
        findings.append(f"adjusted Rand index {decimals(index)} is below min_adjusted_rand {decimals(ari_limit)}")
    outcome = "finding" if findings else "undetermined" if unknown else "pass"
    return outcome, findings + unknown


def analyze(d):
    found = fields_of(d, "the input")
    names = items_of(found)
    n = len(names)
    if "distances" not in found:
        raise KeyError("distances")
    if "labels" not in found:
        raise KeyError("labels")
    matrix = matrix_of(found["distances"], n)
    labels = labels_of(found["labels"], n, "labels")
    raw_other = found.get("other_labels")
    other = None if raw_other is None else labels_of(raw_other, n, "other_labels")
    sil_raw, ari_raw = found.get("min_silhouette"), found.get("min_adjusted_rand")
    sil_limit = None if sil_raw is None else limit_of(sil_raw, "min_silhouette")
    ari_limit = None if ari_raw is None else limit_of(ari_raw, "min_adjusted_rand")
    scores = silhouettes(matrix, labels)
    index = None if other is None else adjusted_rand(labels, other)
    overall = None if scores is None else sum(scores, Fraction(0)) / n
    clusters = len(set(labels))
    outcome, reasons = judge(overall, index, other is None, sil_limit, ari_limit, clusters, n)
    blank = [None] * n
    return {
        "outcome": outcome,
        "reasons": reasons,
        "item_count": n,
        "cluster_count": clusters,
        "other_cluster_count": None if other is None else len(set(other)),
        "silhouettes": [
            {"item": name, "label": label, "silhouette": None if score is None else float(score)}
            for name, label, score in zip(names, labels, scores or blank)
        ],
        "clusters": cluster_rows(labels, scores),
        "silhouette": None if overall is None else float(overall),
        "adjusted_rand": None if index is None else float(index),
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
