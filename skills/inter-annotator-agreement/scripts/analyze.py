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


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read_items(labels):
    """Return one tuple of ratings for each item, in the order of the raters."""
    check(isinstance(labels, dict), "labels must be an object of rater to ratings")
    check(len(labels) >= 2, "labels must hold two or more raters")
    columns = []
    for rater, ratings in labels.items():
        check(isinstance(ratings, list), f"labels of {rater} must be a list")
        wrong = f"labels of {rater}: a rating must be non-empty text or null"
        for rating in ratings:
            text = rating if isinstance(rating, str) else ""
            # Blank text holds no printable character other than a space.
            seen = any(c.isprintable() and c != " " for c in text)
            check(rating is None or seen, wrong)
        # In NFC, where the two Unicode spellings of an accented letter, one
        # code point or a letter and a mark, are one label.
        columns.append([r and unicodedata.normalize("NFC", r) for r in ratings])
    lengths = {len(ratings) for ratings in columns}
    check(len(lengths) == 1, "the lists in labels differ in length")
    check(lengths != {0}, "labels must hold one or more items")
    items = list(zip(*columns))
    for number, item in enumerate(items, 1):
        few = len(set(item) - {None}) <= MOST_LABELS
        check(few, f"item {number} has more than {MOST_LABELS} different labels")
    return items


def read_minimum(minimum):
    if minimum is not None:
        check(type(minimum) in (float, int), "minimum_alpha must be a number")
        # The range also fails a value that is not a number or not finite, and
        # a whole number of any size.
        check(0 < minimum <= 1, "minimum_alpha must be above 0 and at most 1")
    return minimum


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
    minimum = read_minimum(d.get("minimum_alpha"))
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
