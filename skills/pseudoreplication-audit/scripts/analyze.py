"""Name the independent unit and the effective sample size of nested observations."""

import json
import math
import sys
import unicodedata
from fractions import Fraction
from pathlib import Path

LONGEST = 1000
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}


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


def response_value(value, what):
    # 0, or at least 1e-6 and at most 1e6 in size. N <= 1e5 such responses keep
    # every sum of squares at most 4e17, so the quotients below fit in a float.
    ok = type(value) in (int, float) and math.isfinite(value)
    ok = ok and (value == 0 or 1e-6 <= abs(value) <= 1e6)
    check(ok, f"{what} must be 0 or from 1e-6 to 1e6 in size")
    return Fraction(str(value))


def bounded(value, what, low, high):
    ok = type(value) in (int, float) and math.isfinite(value) and low <= value <= high
    check(ok, f"{what} must be a number from {low} to {high}")
    return Fraction(str(value))


def whole(value, what, low, high):
    ok = type(value) in (int, float) and math.isfinite(value)
    check(ok and value % 1 == 0 and low <= value <= high, f"{what} must be a whole number from {low} to {high}")
    return int(value)


def shown(value):
    """Six decimals of the float nearest to an exact value, for a reason line."""
    return f"{float(value):.6f}"


def optional(found, key):
    if key not in found or found[key] is None:
        return None
    return found[key]


def read(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    found = fields_of(d, "the input")
    for key in ("levels", "unit", "response", "observations"):
        if key not in found:
            raise KeyError(key)
    levels = found["levels"]
    check(
        isinstance(levels, list) and 1 <= len(levels) <= 8,
        "levels must be a list of 1 to 8 names",
    )
    names = [need_text(level, f"level {number}") for number, level in enumerate(levels, 1)]
    check(len(set(names)) == len(names), "a level name is repeated")
    apart(names, "level")
    unit = need_text(found["unit"], "unit")
    check(unit in names, "unit must be one of the levels")
    response = need_text(found["response"], "response")
    check(response not in names, "response must not be the name of a level")
    test_n = optional(found, "test_n")
    if test_n is not None:
        test_n = whole(test_n, "test_n", 1, 10**15)
    top_limit = optional(found, "max_top_share")
    if top_limit is not None:
        top_limit = bounded(top_limit, "max_top_share", 1e-6, 1)
    effect_limit = optional(found, "min_effective_n")
    if effect_limit is not None:
        effect_limit = bounded(effect_limit, "min_effective_n", 1e-6, 1e15)
    rows = found["observations"]
    check(
        isinstance(rows, list) and 1 <= len(rows) <= 100000,
        "observations must be a list of 1 to 100000 objects",
    )
    seen = [set() for _ in names]
    paths = []
    for number, row in enumerate(rows, 1):
        cells = fields_of(row, f"observation {number}")
        path = []
        for level in names:
            check(level in cells, f"observation {number} lacks {level}")
            path.append(need_text(cells[level], f"observation {number}: {level}"))
        check(response in cells, f"observation {number} lacks {response}")
        value = response_value(cells[response], f"observation {number}: {response}")
        for level, label in enumerate(path):
            seen[level].add(label)
        paths.append((tuple(path), value))
    for level, labels in zip(names, seen):
        apart(labels, level)
    return names, names.index(unit), response, paths, test_n, top_limit, effect_limit


def anova(groups):
    """Return n0, the ANOVA repeatability, and why the design effect cannot use it.

    Nakagawa and Schielzeth (2010), equations 4 and 5. Mean squares are the
    between-unit and within-unit sums of squares divided by k - 1 and N - k.
    """
    k = len(groups)
    if k < 2:
        return None, None, "fewer than 2 units, so the icc is not defined"
    sizes = [len(values) for values in groups.values()]
    total = sum(sizes)
    squares = sum(size * size for size in sizes)
    n0 = (Fraction(total) - Fraction(squares, total)) / (k - 1)
    if total == k:
        return n0, None, "every unit has one observation, so the icc is not defined"
    totals = [sum(values, Fraction(0)) for values in groups.values()]
    grand = sum(totals, Fraction(0)) / total
    means = [part / size for part, size in zip(totals, sizes)]
    between = sum(size * (mean - grand) ** 2 for size, mean in zip(sizes, means))
    within = sum(
        (value - mean) ** 2
        for values, mean in zip(groups.values(), means)
        for value in values
    )
    denominator = between / (k - 1) + (n0 - 1) * within / (total - k)
    if denominator == 0:
        return n0, None, "the response does not vary, so the icc is not defined"
    icc = (between / (k - 1) - within / (total - k)) / denominator
    if icc < 0:
        text = (
            f"icc {shown(icc)} is below 0, and the design effect is stated "
            "for an icc from 0 to 1, so effective_n was not computed"
        )
        return n0, icc, text
    return n0, icc, None


def analyze(d):
    names, unit_at, _response, paths, test_n, top_limit, effect_limit = read(d)
    unit = names[unit_at]
    n = len(paths)
    level_counts = [
        {"level": level, "count": len({path[: index + 1] for path, _ in paths})}
        for index, level in enumerate(names)
    ]
    groups = {}
    for path, value in paths:
        groups.setdefault(path[: unit_at + 1], []).append(value)
    unit_count = level_counts[unit_at]["count"]
    # Largest count, then the path that is first by code point. Not input order.
    winner = min(groups, key=lambda path: (-len(groups[path]), path))
    top_count = len(groups[winner])
    top_share = Fraction(top_count, n)
    n0, icc, icc_reason = anova(groups)
    mean_size = Fraction(n, unit_count)
    if icc_reason is None:
        # Pagel et al. (2011): 1 + (average cluster size - 1) * ICC, ICC in 0 to 1.
        # The average used here is N / k. At an icc of 1 this is k, as Killip states.
        effect = 1 + (mean_size - 1) * icc
        effective = Fraction(n) / effect
    else:
        effect = effective = None

    findings, unknown = [], []
    if test_n is None:
        unknown.append(
            "test_n is not declared, so the reported sample size was not "
            "compared with the number of units"
        )
    elif test_n > unit_count:
        findings.append(
            f"test_n {test_n} is larger than the {unit_count} units at level {unit}"
        )
    if top_limit is None:
        unknown.append("max_top_share is not declared, so top_share was not judged")
    elif top_share > top_limit:
        findings.append(
            f"top_share {shown(top_share)} exceeds max_top_share {shown(top_limit)}"
        )
    if effect_limit is None:
        unknown.append("min_effective_n is not declared, so effective_n was not judged")
    elif effective is not None and effective < effect_limit:
        findings.append(
            f"effective_n {shown(effective)} is below min_effective_n {shown(effect_limit)}"
        )
    if icc_reason is not None:
        unknown.append(icc_reason)
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "unit": unit,
        "level_counts": level_counts,
        "observation_count": n,
        "unit_count": unit_count,
        "cluster_size_mean": float(mean_size),
        "group_size_n0": None if n0 is None else float(n0),
        "icc": None if icc is None else float(icc),
        "design_effect": None if effect is None else float(effect),
        "effective_n": None if effective is None else float(effective),
        "top_unit": list(winner),
        "top_count": top_count,
        "top_share": float(top_share),
        "test_n": test_n,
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
