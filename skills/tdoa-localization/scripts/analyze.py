"""Locate a sound source from arrival times at several sensors and check that the time differences are physically possible."""

import json
import math
import sys
import unicodedata
from collections import namedtuple
from fractions import Fraction
from itertools import combinations
from pathlib import Path

# The linear system is ill-conditioned when a pivot of its normal equations is
# at or below this share of the diagonal entry it started from: the squared sine
# of the angle between one column of the system and the columns before it.
PIVOT_TOLERANCE = Fraction(1, 10**12)
ILL_CONDITIONED = "the linear system is ill-conditioned"
SETTINGS = ("sound_speed_m_s", "sound_speed_uncertainty_m_s", "timing_uncertainty_s")
# The range of each number: what an error says of it, its lowest and highest
# value, and its smallest size when it is not 0. Inside these ranges nothing
# is beyond a float. A float is written with at most 17 significant digits,
# so a coordinate is a whole multiple of 1e-22 m, and a pivot is above
# PIVOT_TOLERANCE of its diagonal entry. A solved coordinate is then below
# 1e24 times the length of the right-hand side over that of the shortest
# column, 1e24 * 2e32 / 1e-22, which is about 1e78 m.
RANGES = {
    "a coordinate of": ("0, or from 1e-6 to 1e8 in size", -1e8, 1e8, 1e-6),
    "the arrival at": ("0, or from 1e-12 to 1e10 in size", -1e10, 1e10, 1e-12),
    "sound_speed_m_s": ("from 1 to 100000", 1, 1e5, 0),
    "sound_speed_uncertainty_m_s": ("0, or from 1e-6 to 100000", 0, 1e5, 1e-6),
    "timing_uncertainty_s": ("0, or from 1e-12 to 1e10", 0, 1e10, 1e-12),
    "max_residual_s": ("0, or from 1e-12 to 1e10", 0, 1e10, 1e-12),
    "max_position_shift_m": ("0, or from 1e-6 to 1e8", 0, 1e8, 1e-6),
}
MOST = 100  # Sensors: the pairs and the solves grow with the square of their number.
LONGEST = 1000  # The characters of the name of a sensor.
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
LISTED = 20  # The impossible pairs that the reasons name. The rest are counted.
# Each limit, then the key of the output it judges, which gives a reason its
# name and unit, and the decimals of both in a reason: nine for seconds, so that
# a residual of less than a microsecond is still told apart from its limit.
LIMITS = (
    ("max_residual_s", "worst_residual_s", 9),
    ("max_position_shift_m", "largest_position_shift_m", 6),
)
RESIDUAL, SHIFT = (key for key, *_ in LIMITS)
# Decimals of a residual and of a shift in the output: three more than in a reason.
RESIDUAL_PLACES, SHIFT_PLACES = 12, 9
# The decimals of a square root. Every number that is reported is rounded
# from a fraction that is right to these decimals, never from a difference of
# floats, so a difference of two long distances is right to them as well.
ROOT_PLACES = 40
# The validated input, in fractions: the sensors in the order of their
# arrivals, the reference first, a point and an arrival time for each, the
# three settings, and each limit by its key, None when it is not declared.
Input = namedtuple("Input", "names points times speed speed_error time_error limits")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def exact(x, key, sensor=None):
    """Return a number as the decimal that was written, which str() gives, so that
    0.6 and 0.8 s differ by exactly 0.2 s. A boolean is not a number."""
    words, low, high, least = RANGES[key]
    name = key if sensor is None else f"{key} {sensor}"
    inside = type(x) in (float, int) and low <= x <= high
    check(inside and (x == 0 or abs(x) >= least), f"{name} must be a number, {words}")
    return Fraction(str(x))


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


def square(a, b):
    """Return the squared distance between two points, as a fraction."""
    return sum((p - q) ** 2 for p, q in zip(a, b))


def root(value):
    """Return the square root of a fraction as a fraction, right to ROOT_PLACES.

    It is never above the root and less than 1e-40 below it, whatever its
    size, and it is exact for the square of a fraction.
    """
    whole = value.numerator * value.denominator  # Its root over the denominator.
    scale = 10**ROOT_PLACES
    return Fraction(math.isqrt(whole * scale * scale), value.denominator * scale)


def fixed(value, places):
    """Return a fraction that is not negative as text with that many decimals.

    A tie goes to the even digit. The text of a larger number is never that
    of a smaller one, so a value above its limit is not printed below it.
    """
    whole, rest = divmod(round(value * 10**places), 10**places)
    return f"{whole}.{rest:0{places}d}"


def longer(q, near, far):
    """Say whether q + sqrt(near) is above sqrt(far), without taking a root.

    q is a fraction of either sign, and near and far are squared distances.
    """
    if q >= 0:  # Squared once: 2 * q * sqrt(near) is above gap.
        gap = far - near - q * q
        return gap < 0 or 4 * q * q * near > gap * gap
    gap = near - far - q * q  # sqrt(near) is above sqrt(far) - q.
    return gap > 0 and gap * gap > 4 * q * q * far


def solve(points, times, speed):
    """Return the least-squares position, or None if the equations do not fix it."""
    # With the reference, which is first, at the origin, a sensor at p that is e
    # metres farther from the source s gives p . s + e * R = (|p|^2 - e^2) / 2,
    # where R is the distance from s to the reference. The unknowns are s and R.
    rows = []
    for point, time in zip(points[1:], times[1:]):
        offset = [a - b for a, b in zip(point, points[0])]
        extra = speed * (time - times[0])
        rows.append(offset + [extra, (sum(a * a for a in offset) - extra**2) / 2])
    size = len(points[0]) + 1
    # Normal equations: one row per unknown, with the right-hand side last.
    normal = [
        [sum(row[i] * row[j] for row in rows) for j in range(size + 1)]
        for i in range(size)
    ]
    for k in range(size):
        if normal[k][k] <= PIVOT_TOLERANCE * sum(row[k] ** 2 for row in rows):
            return None
        for i in set(range(size)) - {k}:
            factor = normal[i][k] / normal[k][k]
            normal[i] = [a - factor * b for a, b in zip(normal[i], normal[k])]
    # Each row now holds one unknown. The last one, R, is not returned.
    return [row[-1] / row[k] + c for k, (row, c) in enumerate(zip(normal, points[0]))]


def read_input(d):
    """Check every key of the input and return its values as an Input."""
    check(isinstance(d, dict), "the input must be a JSON object")
    sensors, arrivals = d["sensors"], d["arrivals_s"]
    ok = all(isinstance(x, dict) and 0 < len(x) <= MOST for x in (sensors, arrivals))
    check(ok, f"sensors and arrivals_s must each be an object of 1 to {MOST} sensors")
    # By the form of each name: two keys with one form are one sensor twice.
    placed = {form(n, "the name of a sensor"): point for n, point in sensors.items()}
    heard = {form(n, "the name of a sensor"): time for n, time in arrivals.items()}
    same = placed.keys() == heard.keys() and len(sensors) == len(arrivals) == len(heard)
    check(same, "sensors and arrivals_s must name the same sensors, each once")
    apart(placed, "sensor")
    sizes = {len(p) if isinstance(p, list) else 0 for p in placed.values()}
    check(sizes in ({2}, {3}), "sensors must be all 2-D or all 3-D")
    points = {n: [exact(x, "a coordinate of", n) for x in p] for n, p in placed.items()}
    # Sorted by arrival, then by coordinates, then by name, so the order of the
    # input changes nothing. The first sensor, the earliest, is the reference.
    rows = sorted((exact(heard[n], "the arrival at", n), points[n], n) for n in placed)
    times, points, names = map(list, zip(*rows))
    speed, speed_error, time_error = (exact(d[key], key) for key in SETTINGS)
    check(speed > speed_error, f"{SETTINGS[1]} must be below {SETTINGS[0]}")
    limits = {k: None if d.get(k) is None else exact(d[k], k) for k, *_ in LIMITS}
    return Input(names, points, times, speed, speed_error, time_error, limits)


def impossible_pairs(v):
    """Return the pairs of sensors that cannot have heard one sound, and why.

    A pair is impossible when its arrivals differ by more than sound needs
    between the two sensors at the slowest speed, plus both timing errors.
    """
    pairs, reasons = [], []
    slow = v.speed - v.speed_error
    for (a, p, t), (b, q, u) in combinations(zip(v.names, v.points, v.times), 2):
        excess = (abs(t - u) - 2 * v.time_error) * slow
        if excess > 0 and excess**2 > square(p, q):
            largest = root(square(p, q)) / slow + 2 * v.time_error
            pairs.append([a, b])
            reasons.append(
                f"arrivals at {a} and {b} differ by {fixed(abs(t - u), 9)} s, "
                f"above the largest possible {fixed(largest, 9)} s"
            )
    return pairs, reasons


def residuals(v, solved):
    """Return the residual at each sensor but the first, and whether one is too large.

    A residual is the arrival-time difference to the reference, less the
    difference of the two distances to the solved position over the sound
    speed. The numbers are fractions, right to ROOT_PLACES decimals. The
    comparison with the limit is exact, with each distance left as the root
    of its square.
    """
    limit = v.limits[RESIDUAL]
    first, *squares = (square(solved, point) for point in v.points)
    found, over = {}, False
    for name, time, far in zip(v.names[1:], v.times[1:], squares):
        step = time - v.times[0]
        found[name] = step - (root(far) - root(first)) / v.speed
        if limit is not None:
            late = longer(v.speed * (step - limit), first, far)
            early = longer(-v.speed * (step + limit), far, first)
            over = over or late or early
    return found, over


def largest_shift(v, solved):
    """Return the square of the largest move of the position, and a count.

    The sound speed, then each arrival time, is moved up and down by its
    uncertainty, one at a time, and the position is solved again. The count
    is of the variants whose system is ill-conditioned, which have no
    position. The square is None when no variant has one.
    """
    trials = [
        solve(v.points, v.times, v.speed + sign * v.speed_error) for sign in (1, -1)
    ]
    for k in range(len(v.times)):
        for step in (v.time_error, -v.time_error):
            moved = v.times[:k] + [v.times[k] + step] + v.times[k + 1 :]
            trials.append(solve(v.points, moved, v.speed))
    moves = [square(solved, trial) for trial in trials if trial is not None]
    return max(moves, default=None), len(trials) - len(moves)


def analyze(d):
    v = read_input(d)
    size, count = len(v.points[0]), len(v.names)
    impossible, reasons = impossible_pairs(v)
    if len(reasons) > LISTED:
        rest = f"{len(reasons) - LISTED} more impossible pairs are not listed here"
        reasons = reasons[:LISTED] + [rest]
    out = dict.fromkeys(["position_m", "residuals_s", *(n for _, n, *_ in LIMITS)])
    over = dict.fromkeys(v.limits, False)  # Whether each limit is exceeded.
    judged = {}  # The number that each limit judges, as a fraction.
    if count < size + 2:
        reasons.append(f"too few sensors: {count} given, {size + 2} needed in {size}-D")
    elif impossible:
        reasons.append("no position is solved while an arrival-time pair is impossible")
    elif (solved := solve(v.points, v.times, v.speed)) is None:
        reasons.append(f"{ILL_CONDITIONED}: the position is not fixed")
    else:
        out["position_m"] = [float(x) for x in solved]
        found, over[RESIDUAL] = residuals(v, solved)
        judged[RESIDUAL] = max(map(abs, found.values()))
        # Rounded as fractions, so a tie goes to the even digit.
        shown = {n: float(round(r, RESIDUAL_PLACES)) for n, r in found.items()}
        out["residuals_s"] = shown
        out["worst_residual_s"] = max(map(abs, shown.values()))
        shift, unsolved = largest_shift(v, solved)
        if unsolved:
            share = f"{unsolved} of the {2 * count + 2} variants with an input moved"
            rest = "the largest position shift is that of the other variants"
            reasons.append(f"{ILL_CONDITIONED} in {share} by its uncertainty: {rest}")
        if shift is not None:
            judged[SHIFT] = root(shift)
            out["largest_position_shift_m"] = float(round(root(shift), SHIFT_PLACES))
            # Squares in place of roots: a shift equal to its limit passes.
            limit = v.limits[SHIFT]
            over[SHIFT] = limit is not None and shift > limit**2
    finding = bool(impossible)
    for key, name, places in LIMITS:
        label, unit = name[:-2].replace("_", " "), name[-1]
        if v.limits[key] is None:
            reasons.append(f"{key} is not declared, so the {label} was not judged")
        elif over[key]:
            finding = True
            # The value is above its limit, and its root is right to
            # ROOT_PLACES only, so it is shown at the limit or above.
            both = (max(judged[key], v.limits[key]), v.limits[key])
            value, limit = (fixed(x, places) for x in both)
            reasons.append(f"{label} {value} {unit} exceeds {key} {limit}")
    outcome = "finding" if finding else "undetermined" if reasons else "pass"
    head = dict(outcome=outcome, reasons=reasons, reference_sensor=v.names[0])
    return dict(head, impossible_pairs=impossible, **out)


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
