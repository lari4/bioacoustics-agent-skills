"""Score a detector against reference annotations, event by event."""

import json
import math
import sys
from bisect import bisect_left, bisect_right
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from statistics import NormalDist

COUNTS = ["true_positives", "false_positives", "false_negatives"]
KEYS = COUNTS + "precision recall f1".split()
KEYS += "precision_interval recall_interval average_precision".split()
UNIT = ("above 0 and at most 1", lambda x: 0 < x <= 1)
INSIDE = ("above 0 and below 1", lambda x: 0 < x < 1)
NOT_NEGATIVE = ("0 or more", lambda x: x >= 0)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, name, rule="finite", ok=lambda x: True):
    """Return a JSON number as the decimal fraction it was written as."""
    is_number = type(value) in (float, int) and -math.inf < value < math.inf
    check(is_number and ok(value), f"{name} must be a number, {rule}")
    return Fraction(str(value))


def read_events(events, name, scored):
    """Yield (recording, label, start, end, score) for each event of a list."""
    check(isinstance(events, list), f"{name} must be a list of events")
    for n, item in enumerate(events, 1):
        check(isinstance(item, dict), f"{name} {n} must be an object")
        for key in ("recording", "label"):
            ok = isinstance(item[key], str) and item[key].strip() != ""
            check(ok, f"{name} {n}: {key} must be non-empty text")
        start, end = (number(item[k], f"{name} {n}: {k}") for k in ("start_s", "end_s"))
        check(start < end, f"{name} {n}: start_s must be below end_s")
        score = number(item["score"], f"{name} {n}: score") if scored else None
        yield item["recording"], item["label"], start, end, score


def iou(a, b):
    """Return the time two events share, divided by the time either covers."""
    shared = min(a[3], b[3]) - max(a[2], b[2])
    return max(shared, 0) / (max(a[3], b[3]) - min(a[2], b[2]))


def read_match(match):
    """Return the test for a match in time, and the onset tolerance if it has one."""
    check(isinstance(match, dict), "match must be an object")
    if match["method"] == "iou":
        least = number(match["threshold"], "match.threshold", *UNIT)
        return (lambda d, r: iou(d, r) >= least), None
    check(match["method"] == "onset_offset", "match.method must be iou or onset_offset")
    keys = ("onset_tolerance_s", "offset_tolerance_s")
    onset, offset = (number(match[k], f"match.{k}", *NOT_NEGATIVE) for k in keys)

    def within(d, r):
        return abs(d[2] - r[2]) <= onset and abs(d[3] - r[3]) <= offset

    return within, onset


def match_events(reference, detections, matches, onset):
    """Return (score, hit) for each detection: a hit took a reference event."""
    # Only an event of the same recording and label can be taken. Each such
    # group lists its events as (start, index) in order of start, so that the
    # few events near a detection are found without trying every pair.
    groups, longest = {}, {}
    for j, r in enumerate(reference):
        groups.setdefault(r[:2], []).append((r[2], j))
        longest[r[:2]] = max(longest.get(r[:2], 0), r[3] - r[2])
    for group in groups.values():
        group.sort()
    taken, hits = set(), [False] * len(detections)
    # Highest score first; sorted() keeps the input order of equal scores.
    for i in sorted(range(len(detections)), key=lambda i: -detections[i][4]):
        d = detections[i]
        group = groups.get(d[:2], [])
        # How much earlier and later than the detection a matching event can
        # start: by the onset tolerance, where there is one. Under the IoU rule
        # the two share time, so each starts before the other ends: no earlier
        # than the longest event of the group allows, and before the detection
        # ends.
        early = late = onset
        if onset is None:
            early, late = longest.get(d[:2], 0), d[3] - d[2]
        first = bisect_left(group, (d[2] - early,))
        last = bisect_right(group, (d[2] + late, len(reference)))
        # The free events in reach that match, in input order.
        free = sorted(j for _, j in group[first:last] if j not in taken)
        free = [j for j in free if matches(d, reference[j])]
        if free:
            # Of those the one with the largest overlap; of equal ones the first.
            taken.add(max(free, key=lambda j: iou(d, reference[j])))
            hits[i] = True
    return [(d[4], hit) for d, hit in zip(detections, hits)]


def wilson(hits, n, z):
    """Return the Wilson interval for hits out of n, rounded to six decimals."""
    p, centre, scale = hits / n, hits / n + z * z / (2 * n), 1 + z * z / n
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    # Adding 0.0 turns a rounded -0.0 into 0.0.
    return [round((centre + sign * half) / scale, 6) + 0.0 for sign in (-1, 1)]


def counts(scored, total, threshold):
    """Return the true positives, false positives and false negatives."""
    kept = [hit for score, hit in scored if score >= threshold]
    return sum(kept), len(kept) - sum(kept), total - sum(kept)


def average_precision(scored, total):
    """Return the step sum over the distinct scores, from the highest down."""
    average, hits, ranked = Fraction(0), 0, 0
    ordered = sorted(scored, key=lambda pair: -pair[0])
    for _, step in groupby(ordered, key=lambda pair: pair[0]):
        gained = [hit for _, hit in step]
        hits, ranked = hits + sum(gained), ranked + len(gained)
        # Recall gains the share of the reference events that the step adds,
        # at the precision of everything ranked so far.
        average += Fraction(sum(gained), total) * Fraction(hits, ranked)
    return float(average)


def metrics(scored, total, threshold, z):
    """Return the results for (score, hit) pairs and a number of reference events."""
    tp, fp, fn = counts(scored, total, threshold)
    precision = tp / (tp + fp) if tp + fp else None
    recall, average = None, None
    if total:
        recall, average = tp / total, average_precision(scored, total)
    f1 = None if None in (precision, recall) else 2 * tp / (2 * tp + fp + fn)
    spans = [wilson(tp, n, z) if n else None for n in (tp + fp, total)]
    return dict(zip(KEYS, (tp, fp, fn, precision, recall, f1, *spans, average)))


def by_name(index, reference, detections, scored):
    """Return (name, [pairs, events]) for each recording (index 0) or label (1).

    The pairs are the (score, hit) of its detections, and events is the number
    of its reference events. The names are in sorted order.
    """
    groups = {}
    for event in reference:
        groups.setdefault(event[index], [[], 0])[1] += 1
    for event, pair in zip(detections, scored):
        groups.setdefault(event[index], [[], 0])[0].append(pair)
    return sorted(groups.items())


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    reference = list(read_events(d["reference"], "reference", False))
    detections = list(read_events(d["detections"], "detections", True))
    scored = match_events(reference, detections, *read_match(d["match"]))
    threshold = number(d["score_threshold"], "score_threshold")
    level = number(d["confidence_level"], "confidence_level", *INSIDE)
    z = NormalDist().inv_cdf((1 + float(level)) / 2)
    labels = {
        name: metrics(own, total, threshold, z)
        for name, (own, total) in by_name(1, reference, detections, scored)
    }
    findings, unknown = [], []
    for metric in ("precision", "recall"):
        key, limit = f"minimum_{metric}", d.get(f"minimum_{metric}")
        if limit is None:
            unknown.append(f"{key} is not declared, so {metric} has no limit to meet")
            continue
        number(limit, key, *UNIT)
        for label, result in labels.items():
            value, about = result[metric], f"label {label!r}: {metric}"
            if value is None:
                unknown.append(f"{about} is not defined, so {key} was not checked")
            elif value < limit:
                findings.append(f"{about} {value:.6f} is below {key} {limit:.6f}")
    if not labels:
        unknown.append("reference and detections are both empty: no label to evaluate")
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "labels": labels,
        "pooled": metrics(scored, len(reference), threshold, z),
        "recordings": {
            name: dict(zip(COUNTS, counts(own, total, threshold)))
            for name, (own, total) in by_name(0, reference, detections, scored)
        },
    }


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
    ) as error:
        sys.exit(f"Input error: {error}")
