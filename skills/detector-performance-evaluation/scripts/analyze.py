"""Score a detector against reference annotations with event-level precision, recall, F1 and average precision."""

import json
import math
import sys
import unicodedata
from collections import namedtuple
from fractions import Fraction
from functools import partial
from itertools import groupby
from pathlib import Path
from statistics import NormalDist

# An event as the helper reads it. The recording and the label are names in
# their one form, the times and the score are fractions, and a reference event
# has no score.
Event = namedtuple("Event", "recording label start end score")
# A range for a number: what the error says, and the test. The helper only
# compares times, scores and frequencies, so a range has no smallest size.
SECONDS = ("at most 1e10 in size", lambda x: abs(x) <= 1e10)
TOLERANCE = ("from 0 to 1e10", lambda x: 0 <= x <= 1e10)
SCORE = ("at most 1e12 in size", lambda x: abs(x) <= 1e12)
HERTZ = ("at most 1e9 in size", lambda x: abs(x) <= 1e9)
UNIT = ("above 0 and at most 1", lambda x: 0 < x <= 1)
INSIDE = ("above 0 and below 1", lambda x: 0 < x < 1)
WHOLE = 10**15  # The largest channel and the largest source row.
# The most pairs of a detection and a reference event within reach of each
# other: each is compared, so events piled on the same seconds cost their product.
MOST = 10**6
show = partial(json.dumps, ensure_ascii=False)  # A name as it is written in JSON.
LONGEST = 1000  # The characters of the name of a recording or of a label.
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, name, rule, ok):
    """Return a JSON number inside its range as the decimal fraction written."""
    check(type(value) in (float, int) and ok(value), f"{name} must be a number, {rule}")
    return Fraction(str(value))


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


def read_events(events, kind, scored):
    """Yield an Event for each event of a list."""
    check(isinstance(events, list), f"{kind} must be a list of events")
    for n, item in enumerate(events, 1):
        check(isinstance(item, dict), f"{kind} {n} must be an object")
        names = [form(item[k], f"{kind} {n}: {k}") for k in ("recording", "label")]
        start, end = (
            number(item[key], f"{kind} {n}: {key}", *SECONDS)
            for key in ("start_s", "end_s")
        )
        check(start < end, f"{kind} {n}: start_s must be below end_s")
        score = number(item["score"], f"{kind} {n}: score", *SCORE) if scored else None
        # The other keys of the shared event format take no part in the
        # matching. One that is present and not null is checked all the same.
        for key, rule in (("low_hz", HERTZ), ("high_hz", HERTZ), ("score", SCORE)):
            if item.get(key) is not None:
                number(item[key], f"{kind} {n}: {key}", *rule)
        for key in ("channel", "source_row"):
            x = item.get(key)  # 1.0 is a whole number as well as 1.
            ok = x is None or type(x) in (float, int) and x % 1 == 0 <= x <= WHOLE
            check(ok, f"{kind} {n}: {key} must be a whole number from 0 to 1e15")
        yield Event(*names, start, end, score)


def iou(a, b):
    """Return the time two events share, divided by the time either covers."""
    shared = min(a.end, b.end) - max(a.start, b.start)
    return max(shared, 0) / (max(a.end, b.end) - min(a.start, b.start))


def read_match(match):
    """Return the overlap of a pair under the match rule, and the onset tolerance.

    The overlap is the IoU of a pair that matches and None for any other, and
    the IoU rule has no tolerance.
    """
    check(isinstance(match, dict), "match must be an object")
    if match["method"] == "iou":
        least = number(match["threshold"], "match.threshold", *UNIT)
        return (lambda d, r: x if (x := iou(d, r)) >= least else None), None
    check(match["method"] == "onset_offset", "match.method must be iou or onset_offset")
    keys = ("onset_tolerance_s", "offset_tolerance_s")
    onset, offset = (number(match[k], f"match.{k}", *TOLERANCE) for k in keys)

    def within(d, r):
        near = abs(d.start - r.start) <= onset and abs(d.end - r.end) <= offset
        return iou(d, r) if near else None

    return within, onset


def in_reach(group, top, start, reach):
    """Yield the place in the input of each event of a group that a detection can match.

    The group holds its events in order of start, each as its start, its
    reach and its place. They are the leaves of a tree: node k has the
    children 2 * k and 2 * k + 1, and top[k] is the farthest reach below it. A
    node is passed over when its first event starts at or after the reach of
    the detection, or when none of its events reaches past the start of the
    detection. So the work does not grow with the length of any one event.
    """
    nodes = [(1, 0, len(top) // 2)]  # A node, its first leaf and its leaves.
    while nodes:
        k, first, leaves = nodes.pop()
        if first < len(group) and group[first][0] < reach and top[k] > start:
            half = leaves // 2
            if leaves == 1:
                yield group[first][2]
            else:
                nodes += [(2 * k, first, half), (2 * k + 1, first + half, half)]


def match_events(reference, detections, overlap, onset):
    """Return (score, hit) for each detection: a hit took a reference event.

    Every choice is made on the values of the events and none on their place
    in the input, so the result does not depend on the order of either list.
    """
    # The search compares times as whole numbers of one unit, doubled. Two
    # events can match only if each starts before the reach of the other: its
    # end under the IoU rule, and just past its start plus the tolerance
    # under the other rule.
    times = [t for e in reference + detections for t in e[2:4]] + [onset or 0]
    unit = math.lcm(*(Fraction(t).denominator for t in times))

    def at(time):
        return 2 * time.numerator * (unit // time.denominator)

    def reach(event):
        return at(event.end) if onset is None else at(event.start + onset) + 1

    groups = {}  # Only an event of the same recording and label can be taken.
    for j, r in enumerate(reference):
        groups.setdefault(r[:2], []).append((at(r.start), reach(r), j))
    for key, group in groups.items():
        group.sort()
        size = 1 << len(group).bit_length()
        top = [-math.inf] * size + [far for _, far, _ in group] + [-math.inf] * size
        for k in range(size - 1, 0, -1):
            top[k] = max(top[2 * k], top[2 * k + 1])
        groups[key] = (group, top[: 2 * size])
    taken, hits, pairs = set(), [False] * len(detections), 0
    # Highest score first; of equal scores the earlier start, then the earlier end.
    turns = sorted(enumerate(detections), key=lambda x: (-x[1].score, x[1][2:4]))
    for i, d in turns:
        group, top = groups.get(d[:2], ([], [0, 0]))
        free = list(in_reach(group, top, at(d.start), reach(d)))
        pairs += len(free)
        check(pairs <= MOST, f"more than {MOST} pairs of events are within reach")
        fits = [(overlap(d, reference[j]), j) for j in free if j not in taken]
        # Of those that match, the largest overlap is taken; of equal ones the
        # earlier start, then the earlier end.
        fits = [(-x, *reference[j][2:4], j) for x, j in fits if x is not None]
        if fits:
            taken.add(min(fits)[-1])
            hits[i] = True
    return [(d.score, hit) for d, hit in zip(detections, hits)]


def wilson(hits, n, z):
    """Return the Wilson interval for hits out of n, rounded to six decimals."""
    p, centre, scale = hits / n, hits / n + z * z / (2 * n), 1 + z * z / n
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    # Adding 0.0 turns a rounded -0.0 into 0.0.
    return [round((centre + sign * half) / scale, 6) + 0.0 for sign in (-1, 1)]


def counts(scored, total, threshold):
    """Return the counts at a score threshold, by name."""
    kept = [hit for score, hit in scored if score >= threshold]
    return dict(
        true_positives=sum(kept),
        false_positives=len(kept) - sum(kept),
        false_negatives=total - sum(kept),
    )


def average_precision(scored, total):
    """Return the step sum over the distinct scores, from the highest down.

    The exact sum has a denominator that grows with every step, so each step
    is cut off after 256 binary places, about 77 digits, which a float does
    not show, and the time stays in proportion to the detections.
    """
    places, hits, ranked = 0, 0, 0
    ordered = sorted(scored, key=lambda pair: -pair[0])
    for _, step in groupby(ordered, key=lambda pair: pair[0]):
        gained = [hit for _, hit in step]
        hits, ranked = hits + sum(gained), ranked + len(gained)
        # Recall gains the share of the reference events that the step adds,
        # at the precision of everything ranked so far.
        places += (sum(gained) * hits << 256) // ranked
    return places / (total << 256)


def metrics(scored, total, threshold, z):
    """Return the results for (score, hit) pairs and a number of reference events."""
    found = counts(scored, total, threshold)
    tp, fp, fn = found.values()
    precision = tp / (tp + fp) if tp + fp else None
    recall, average = None, None
    if total:
        recall, average = tp / total, average_precision(scored, total)
    f1 = None if None in (precision, recall) else 2 * tp / (2 * tp + fp + fn)
    return dict(
        found,
        precision=precision,
        recall=recall,
        f1=f1,
        precision_interval=wilson(tp, tp + fp, z) if tp + fp else None,
        recall_interval=wilson(tp, total, z) if total else None,
        average_precision=average,
    )


def by_name(field, reference, detections, scored):
    """Return (name, pairs, events) for each value of a field of the events.

    The field is "recording" or "label". The pairs are the (score, hit) of its
    detections, and events is the number of its reference events. The names
    are in sorted order.
    """
    pairs, events = {}, {}
    for event in reference:
        name = getattr(event, field)
        events[name] = events.get(name, 0) + 1
    for event, pair in zip(detections, scored):
        pairs.setdefault(getattr(event, field), []).append(pair)
    names = sorted({*pairs, *events})
    return [(name, pairs.get(name, []), events.get(name, 0)) for name in names]


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    reference = list(read_events(d["reference"], "reference", False))
    detections = list(read_events(d["detections"], "detections", True))
    for kind in ("recording", "label"):
        apart({getattr(event, kind) for event in reference + detections}, kind)
    scored = match_events(reference, detections, *read_match(d["match"]))
    threshold = number(d["score_threshold"], "score_threshold", *SCORE)
    level = number(d["confidence_level"], "confidence_level", *INSIDE)
    # The quantile is taken at the lower tail, (1 - level) / 2, and its sign is
    # turned. The upper tail, (1 + level) / 2, is the float 1.0 for a level of
    # 0.9999999999999999, and has no quantile.
    z = -NormalDist().inv_cdf(float((1 - level) / 2))
    labels = {
        name: metrics(own, total, threshold, z)
        for name, own, total in by_name("label", reference, detections, scored)
    }
    findings, unknown = [], []
    for metric in ("precision", "recall"):
        key, limit = f"minimum_{metric}", d.get(f"minimum_{metric}")
        if limit is None:
            unknown.append(f"{key} is not declared, so {metric} has no limit to meet")
            continue
        number(limit, key, *UNIT)
        for label, result in labels.items():
            value, about = result[metric], f"label {show(label)}: {metric}"
            if value is None:
                unknown.append(f"{about} is not defined, so {key} was not checked")
            elif value < limit:
                findings.append(f"{about} {value:.6f} is below {key} {limit:.6f}")
    if not labels:
        unknown.append("reference and detections are both empty: no label to evaluate")
    recordings = by_name("recording", reference, detections, scored)
    return dict(
        outcome="finding" if findings else "undetermined" if unknown else "pass",
        reasons=findings + unknown,
        labels=labels,
        pooled=metrics(scored, len(reference), threshold, z),
        recordings={
            name: counts(own, total, threshold) for name, own, total in recordings
        },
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
