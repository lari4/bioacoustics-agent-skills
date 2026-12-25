"""Score a detector against reference annotations, event by event."""

import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

KEYS = "true_positives false_positives false_negatives precision recall f1".split()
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
    """Return the test that says whether two events match in time."""
    check(isinstance(match, dict), "match must be an object")
    if match["method"] == "iou":
        least = number(match["threshold"], "match.threshold", *UNIT)
        return lambda d, r: iou(d, r) >= least
    check(match["method"] == "onset_offset", "match.method must be iou or onset_offset")
    keys = ("onset_tolerance_s", "offset_tolerance_s")
    onset, offset = (number(match[k], f"match.{k}", *NOT_NEGATIVE) for k in keys)
    return lambda d, r: abs(d[2] - r[2]) <= onset and abs(d[3] - r[3]) <= offset


def match_events(reference, detections, matches):
    """Return (score, hit) for each detection: a hit took a reference event."""
    taken, hits = set(), [False] * len(detections)
    # Highest score first; sorted() keeps the input order of equal scores.
    for i in sorted(range(len(detections)), key=lambda i: -detections[i][4]):
        d = detections[i]
        # Only a free event of the same recording and label can be taken.
        same = [j for j, r in enumerate(reference) if r[:2] == d[:2] and j not in taken]
        free = [j for j in same if matches(d, reference[j])]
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


def metrics(scored, total, threshold, z):
    """Return the results for (score, hit) pairs and a number of reference events."""
    kept = [hit for score, hit in scored if score >= threshold]
    tp, fp, fn = sum(kept), len(kept) - sum(kept), total - sum(kept)
    precision = tp / (tp + fp) if kept else None
    average, before = Fraction(0), 0
    # One step for each distinct score, from the highest down; recall gains
    # the share of the reference events that the step adds.
    for step in sorted({score for score, _ in scored} if total else (), reverse=True):
        top = [hit for score, hit in scored if score >= step]
        average += Fraction(sum(top) - before, total) * sum(top) / len(top)
        before = sum(top)
    recall, average = (tp / total, float(average)) if total else (None, None)
    f1 = None if None in (precision, recall) else 2 * tp / (2 * tp + fp + fn)
    spans = [wilson(tp, n, z) if n else None for n in (tp + fp, total)]
    return dict(zip(KEYS, (tp, fp, fn, precision, recall, f1, *spans, average)))


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    reference = list(read_events(d["reference"], "reference", False))
    detections = list(read_events(d["detections"], "detections", True))
    scored = match_events(reference, detections, read_match(d["match"]))
    threshold = number(d["score_threshold"], "score_threshold")
    level = number(d["confidence_level"], "confidence_level", *INSIDE)
    z = NormalDist().inv_cdf((1 + float(level)) / 2)

    def group(index, name):
        """Return the results for one recording (index 0) or one label (index 1)."""
        own = [s for s, event in zip(scored, detections) if event[index] == name]
        return metrics(own, sum(e[index] == name for e in reference), threshold, z)

    names = [sorted({e[index] for e in reference + detections}) for index in (0, 1)]
    labels = {name: group(1, name) for name in names[1]}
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
        "recordings": {n: dict(list(group(0, n).items())[:3]) for n in names[0]},
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(analyze(payload), indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, LookupError, AttributeError) as error:
        sys.exit(f"Input error: {error}")
