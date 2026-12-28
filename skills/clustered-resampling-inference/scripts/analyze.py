"""Compare cluster bootstrap intervals and cluster-label permutation p-values with the naive observation-level results."""

import json
import random
import sys
import unicodedata
from fractions import Fraction
from functools import partial
from pathlib import Path

LONGEST = 1000
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
show = partial(json.dumps, ensure_ascii=False)  # A name as it is written in JSON.
DEFAULT_RESAMPLES = 999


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


def response_value(value, what):
    # 0, or at least 1e-6 and at most 1e6 in size. Sums and means are exact
    # fractions. A mean is at most 1e6 in size and a difference of two means at
    # most 2e6, so every number that is reported fits in a float.
    ok = type(value) in (int, float) and (value == 0 or 1e-6 <= abs(value) <= 1e6)
    check(ok, f"{what} must be 0 or from 1e-6 to 1e6 in size")
    return Fraction(str(value))


def bounded(value, what, low, high):
    ok = type(value) in (int, float) and low <= value <= high
    check(ok, f"{what} must be a number from {low} to {high}")
    return Fraction(str(value))


def whole(value, what, low, high):
    ok = type(value) in (int, float)
    check(ok and value % 1 == 0 and low <= value <= high, f"{what} must be a whole number from {low} to {high}")
    return int(value)


def decimals(value):
    """Six decimals of the float nearest to an exact value, for a reason line."""
    return f"{float(value):.6f}"


def read(d):
    found = fields_of(d, "the input")
    for key in ("clusters", "seed", "interval"):
        if key not in found:
            raise KeyError(key)
    seed = whole(found["seed"], "seed", 0, 2**32 - 1)
    level = bounded(found["interval"], "interval", 0.5, 0.99)
    resamples = found.get("resamples")
    resamples = DEFAULT_RESAMPLES if resamples is None else whole(resamples, "resamples", 1, 20000)
    minimum = found.get("min_clusters")
    if minimum is not None:
        minimum = whole(minimum, "min_clusters", 2, 10**15)
    alpha = found.get("alpha")
    if alpha is not None:
        alpha = bounded(alpha, "alpha", 1e-6, 1)
    rows = found["clusters"]
    check(
        isinstance(rows, list) and 2 <= len(rows) <= 2000,
        "clusters must be a list of 2 to 2000 objects",
    )
    clusters = []
    for number, row in enumerate(rows, 1):
        cells = fields_of(row, f"cluster {number}")
        for key in ("name", "label", "values"):
            check(key in cells, f"cluster {number} lacks {key}")
        name = form(cells["name"], f"cluster {number}: name")
        label = form(cells["label"], f"cluster {number}: label")
        values = cells["values"]
        check(
            isinstance(values, list) and 1 <= len(values) <= 10000,
            f"cluster {number}: values must be a list of 1 to 10000 numbers",
        )
        numbers = [
            response_value(value, f"cluster {number}: value {at}")
            for at, value in enumerate(values, 1)
        ]
        clusters.append((name, label, numbers))
    names = [name for name, _label, _values in clusters]
    check(len(set(names)) == len(names), "a cluster name is repeated")
    apart(names, "cluster")
    labels = {label for _name, label, _values in clusters}
    apart(labels, "label")
    check(len(labels) == 2, "clusters must use exactly two labels")
    total = sum(len(values) for _name, _label, values in clusters)
    check(2 <= total <= 20000, "the clusters must hold 2 to 20000 observations")
    check(
        resamples * total <= 200000,
        "resamples times the number of observations must be at most 200000",
    )
    # Name order, then value order, so the draws do not depend on the file order.
    clusters.sort(key=lambda item: item[0])
    clusters = [(name, label, sorted(values)) for name, label, values in clusters]
    return clusters, seed, level, resamples, minimum, alpha


def difference(pairs, labels):
    """Return mean of the later label minus mean of the earlier, or None.

    pairs is a list of (label, value). A label with no observation has no mean.
    """
    pools = {label: [] for label in labels}
    for label, value in pairs:
        pools[label].append(value)
    if any(not pools[label] for label in labels):
        return None
    means = [sum(pools[label], Fraction(0)) / len(pools[label]) for label in labels]
    return means[1] - means[0]


def draw_index(rng, count):
    """Return an index in 0 .. count - 1 from one call to random()."""
    return int(rng.random() * count)


def permute(rng, labels):
    """Return a new order of labels. Fisher-Yates, using only random()."""
    items = list(labels)
    for i in range(len(items) - 1, 0, -1):
        j = draw_index(rng, i + 1)
        items[i], items[j] = items[j], items[i]
    return items


def percentile(stats, level):
    """Return the central rank interval of the replicates that kept both labels.

    Replicates that missed a label are dropped and not redrawn. With k defined
    replicates the lower index is the integer part of ((1 - level) / 2) * k,
    and the upper index is as far from the other end. There is no interpolation.
    """
    defined = sorted(stat for stat in stats if stat is not None)
    if not defined:
        return None
    lower = int(((1 - level) / 2) * len(defined))
    upper = len(defined) - 1 - lower
    return (defined[lower], defined[upper])


def covers_zero(span):
    low, high = span
    return low <= 0 <= high


def bootstrap(rng, units, labels, resamples):
    """Return the difference in each resample. A unit is a list of (label, value).

    A resample that misses a label gives None, and it still consumes its draws.
    """
    stats = []
    for _replicate in range(resamples):
        chosen = [units[draw_index(rng, len(units))] for _draw in units]
        stats.append(difference([pair for unit in chosen for pair in unit], labels))
    return stats


def permutation_p(rng, units, labels, resamples):
    """Return (1 + hits) / (1 + resamples): the 1 counts the observed labels.

    The labels move between units, and a unit keeps its values together.
    """
    observed = abs(difference([pair for unit in units for pair in unit], labels))
    unit_labels = [unit[0][0] for unit in units]
    hits = 0
    for _replicate in range(resamples):
        relabelled = zip(permute(rng, unit_labels), units)
        pairs = [(label, value) for label, unit in relabelled for _old, value in unit]
        hits += abs(difference(pairs, labels)) >= observed
    return Fraction(1 + hits, 1 + resamples)


def judge_intervals(cluster_span, naive_span, per_label):
    """Return the findings and what was not decided. per_label is (label, clusters)."""
    findings, unknown = [], []
    for kind, span in (("cluster", cluster_span), ("naive", naive_span)):
        if span is None:
            unknown.append(
                f"no {kind} resample kept both labels, so the {kind} interval was not computed"
            )
    # Every resample of a single cluster is that cluster, so its mean never
    # moves and the cluster interval cannot be compared with the naive one.
    single = [label for label, number in per_label if number == 1]
    for label in single:
        unknown.append(
            f"label {show(label)} has 1 cluster, so the cluster interval holds no variance "
            "between its clusters and was not compared"
        )
    comparable = not single and cluster_span is not None and naive_span is not None
    if comparable and covers_zero(cluster_span) != covers_zero(naive_span):
        findings.append(
            f"cluster interval {decimals(cluster_span[0])} to {decimals(cluster_span[1])} "
            f"and naive interval {decimals(naive_span[0])} to {decimals(naive_span[1])} "
            "disagree on whether 0 is inside"
        )
    return findings, unknown


def judge_p_values(cluster_p, naive_p, alpha, resamples):
    """Return the findings and what was not decided."""
    if alpha is None:
        return [], ["alpha is not declared, so the p-values were not judged"]
    smallest = Fraction(1, 1 + resamples)
    if smallest >= alpha:
        return [], [
            f"the smallest p-value of {resamples} resamples, {decimals(smallest)}, "
            f"is not below alpha {decimals(alpha)}, so the p-values were not judged"
        ]
    if (cluster_p < alpha) == (naive_p < alpha):
        return [], []
    cluster_side = "is below" if cluster_p < alpha else "is not below"
    naive_side = "is below" if naive_p < alpha else "is not below"
    return [
        f"cluster_p {decimals(cluster_p)} {cluster_side} alpha {decimals(alpha)} "
        f"and naive_p {decimals(naive_p)} {naive_side}"
    ], []


def analyze(d):
    clusters, seed, level, resamples, minimum, alpha = read(d)
    labels = tuple(sorted({label for _name, label, _values in clusters}))
    units = [[(label, value) for value in values] for _name, label, values in clusters]
    observations = [pair for unit in units for pair in unit]
    singles = [[pair] for pair in observations]
    # One stream, in this order: cluster bootstrap, naive bootstrap, cluster
    # permutations, observation permutations.
    rng = random.Random(seed)
    cluster_stats = bootstrap(rng, units, labels, resamples)
    naive_stats = bootstrap(rng, singles, labels, resamples)
    cluster_p = permutation_p(rng, units, labels, resamples)
    naive_p = permutation_p(rng, singles, labels, resamples)
    cluster_span = percentile(cluster_stats, level)
    naive_span = percentile(naive_stats, level)

    owners = [label for _name, label, _values in clusters]
    per_label = [(label, owners.count(label)) for label in labels]
    findings, unknown = [], []
    if minimum is None:
        unknown.append(
            "min_clusters is not declared, so the number of clusters was not judged"
        )
    elif len(clusters) < minimum:
        findings.append(f"cluster_count {len(clusters)} is below min_clusters {minimum}")
    for found, undecided in (
        judge_intervals(cluster_span, naive_span, per_label),
        judge_p_values(cluster_p, naive_p, alpha, resamples),
    ):
        findings += found
        unknown += undecided
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "cluster_count": len(clusters),
        "cluster_count_low": per_label[0][1],
        "cluster_count_high": per_label[1][1],
        "observation_count": len(observations),
        "label_low": labels[0],
        "label_high": labels[1],
        "observed_difference": float(difference(observations, labels)),
        "cluster_interval": None if cluster_span is None else [*map(float, cluster_span)],
        "naive_interval": None if naive_span is None else [*map(float, naive_span)],
        "cluster_p": float(cluster_p),
        "naive_p": float(naive_p),
        "defined_cluster_resamples": sum(stat is not None for stat in cluster_stats),
        "defined_naive_resamples": sum(stat is not None for stat in naive_stats),
        "resamples": resamples,
        "seed": seed,
        "interval": float(level),
        "min_clusters": minimum,
        "alpha": None if alpha is None else float(alpha),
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
