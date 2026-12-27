"""Measure how far annotators agree on the labels of the same items with Krippendorff's alpha and Cohen's kappa."""

import json
import sys
import unicodedata
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path

# The most different labels on one item. Each two of them are a pair in the
# output, so without a limit the output grows with the square of the input.
MOST_LABELS = 50
LONGEST = 1000  # The characters of the name of a rater or of a label.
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


def read_items(labels):
    """Return one tuple of ratings for each item, in the order of the raters."""
    check(isinstance(labels, dict), "labels must be an object of rater to ratings")
    # Counted in their form: one rater under two spellings is not two raters.
    raters = {form(rater, "the name of a rater") for rater in labels}
    ok = len(raters) == len(labels) >= 2
    check(ok, "labels must hold two or more raters, each under one name")
    apart(raters, "rater")
    columns = []
    for number, ratings in enumerate(labels.values(), 1):
        check(isinstance(ratings, list), f"labels of rater {number} must be a list")
        what = f"labels of rater {number}: a rating that is not null"
        columns.append([r if r is None else form(r, what) for r in ratings])
    apart({r for ratings in columns for r in ratings if r is not None}, "label")
    lengths = {len(ratings) for ratings in columns}
    check(len(lengths) == 1, "the lists in labels differ in length")
    check(lengths != {0}, "labels must hold one or more items")
    items = list(zip(*columns))
    for number, item in enumerate(items, 1):
        few = len(set(item) - {None}) <= MOST_LABELS
        check(few, f"item {number} has more than {MOST_LABELS} different labels")
    return items


def same_label_pairs(counts):
    """Count the ordered pairs of ratings that carry the same label."""
    return sum(count * (count - 1) for count in counts.values())


def cohen_kappa(items):
    """Return kappa and, when there is none, the reason."""
    raters = len(items[0])
    if raters != 2:
        return None, f"{raters} raters: Cohen's kappa is defined for two"
    if any(None in item for item in items):
        return None, "a rating is missing: Cohen's kappa needs both on every item"
    first, second = (Counter(ratings) for ratings in zip(*items))
    observed = Fraction(sum(a == b for a, b in items), len(items))
    # Chance agreement from the label shares of each rater taken separately.
    chance = Fraction(sum(first[k] * second[k] for k in first), len(items) ** 2)
    if chance == 1:
        return None, "both raters used one label: chance agreement is 1"
    return float((observed - chance) / (1 - chance)), None


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    items = read_items(d["labels"])
    minimum = d.get("minimum_alpha")
    # The range also fails a value that is not finite and a whole number of any size.
    ok = minimum is None or type(minimum) in (float, int) and 0 < minimum <= 1
    check(ok, "minimum_alpha must be a number above 0 and at most 1")
    kappa, kappa_reason = cohen_kappa(items)

    # An item with fewer than two ratings offers nothing to compare.
    used = [Counter(x for x in item if x is not None) for item in items]
    used = [counts for counts in used if sum(counts.values()) >= 2]
    totals, pairs = Counter(), Counter()
    for counts in used:
        totals.update(counts)  # In place: a sum of counters copies them each time.
        for a, b in combinations(sorted(counts), 2):
            pairs[a, b] += counts[a] * counts[b]
    n = sum(totals.values())

    reasons = []
    alpha = agreement = None
    if not used:
        reasons.append("no item has two or more ratings, so nothing can be compared")
    else:
        # Each item weighs its pairs by 1 / (its ratings less one).
        agreement = sum(
            Fraction(same_label_pairs(counts), sum(counts.values()) - 1)
            for counts in used
        ) / Fraction(n)
        chance = Fraction(same_label_pairs(totals), n * (n - 1))
        if chance == 1:
            reasons.append(
                "the ratings that can be compared hold one label, "
                "so agreement beyond chance is undefined"
            )
        else:
            alpha = float((agreement - chance) / (1 - chance))
        agreement = float(agreement)

    finding = alpha is not None and minimum is not None and alpha < minimum
    if finding:
        reasons.append(f"alpha {alpha:.6f} is below minimum_alpha {minimum:.6f}")
    if minimum is None:
        reasons.append("minimum_alpha is not declared, so alpha has no limit to meet")
    return dict(
        outcome="finding" if finding else "undetermined" if reasons else "pass",
        reasons=reasons,
        alpha=alpha,
        cohen_kappa=kappa,
        cohen_kappa_reason=kappa_reason,
        observed_agreement=agreement,
        disagreeing_pairs=[
            [a, b, count]
            for (a, b), count in sorted(pairs.items(), key=lambda x: (-x[1], x[0]))
        ],
        items_used=len(used),
        items_dropped=len(items) - len(used),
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
