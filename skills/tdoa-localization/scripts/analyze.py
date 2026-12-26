"""Locate a sound source from arrival times at several sensors and check that the time differences are physically possible."""

import json
import math
import sys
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
# Each limit, then the key, name and unit of the output it judges, and the
# decimals of both in a reason: nine for seconds, so that a residual of less
# than a microsecond is still told apart from its limit.
LIMITS = (
    ("max_residual_s", "worst_residual_s", "worst residual", "s", 9),
    (
        "max_position_shift_m",
        "largest_position_shift_m",
        "largest position shift",
        "m",
        6,
    ),
)
RESIDUAL, SHIFT = (key for key, *_ in LIMITS)
# The decimals of a residual and of a shift in the output, three more than in
# a reason.
RESIDUAL_PLACES, SHIFT_PLACES = 12, 9
# The significant digits of a square root. Every number that is reported is
# rounded from a fraction that is right to these digits, never from a
# difference of floats.
ROOT_DIGITS = 50
TOO_LARGE = "the numbers are too large to report"
# The validated input, in fractions: the sensors in the order given, a point
# and an arrival time for each, the three settings, and each limit by its key,
# None when it is not declared.
Input = namedtuple("Input", "names points times speed speed_error time_error limits")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def exact(x, name):
    """Return a JSON number as the decimal fraction it was written as.

    A boolean is not a number. Fraction(0.6) would be the binary value of the
    float, a little below 0.6, and arrivals written as 0.6 and 0.8 s would then
    differ by more than 0.2 s. str() gives the shortest decimal that reads back
    as the same float.
    """
    # The largest float is the bound, so an integer beyond a float fails too.
    ok = type(x) in (float, int) and abs(x) <= sys.float_info.max
    check(ok, f"{name} must be a finite number")
    return Fraction(str(x))


def square(a, b):
    """Return the squared distance between two points, as a fraction."""
    return sum((p - q) ** 2 for p, q in zip(a, b))


def root(value):
    """Return the square root of a fraction as a fraction, right to ROOT_DIGITS.

    It is never above the root, and it is exact for the square of a fraction.
    """
    whole = value.numerator * value.denominator  # Its root over the denominator.
    shift = max(0, ROOT_DIGITS - whole.bit_length() * 3 // 20)  # Decimal digits.
    return Fraction(math.isqrt(whole * 100**shift), value.denominator * 10**shift)


def fixed(value, places):
    """Return a fraction as text with that many decimals, a tie to the even digit.

    The text of a larger number is never that of a smaller one, so a value
    above its limit is not printed below it.
    """
    check(abs(value) <= sys.float_info.max, TOO_LARGE)
    scaled = round(value * 10**places)
    whole, rest = divmod(abs(scaled), 10**places)
    return f"{'-' if scaled < 0 else ''}{whole}.{rest:0{places}d}"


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
    # With the first sensor at the origin, a sensor at p that is e metres farther
    # from the source s gives p . s + e * R = (|p|^2 - e^2) / 2, where R is the
    # distance from s to the first sensor. The unknowns are s and R.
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
    check(isinstance(sensors, dict) and sensors, "sensors must be an object, not empty")
    same = isinstance(arrivals, dict) and set(arrivals) == set(sensors)
    check(same, "arrivals_s must be an object that names every sensor and no other")
    names, points = list(sensors), list(sensors.values())
    alike = all(isinstance(p, list) and len(p) == len(points[0]) for p in points)
    check(alike and len(points[0]) in (2, 3), "sensors must be all 2-D or all 3-D")
    points = [[exact(v, f"a coordinate of {n}") for v in sensors[n]] for n in names]
    times = [exact(arrivals[n], f"the arrival at {n}") for n in names]
    speed, speed_error, time_error = (exact(d[key], key) for key in SETTINGS)
    check(speed > speed_error >= 0, f"{SETTINGS[0]} must be above {SETTINGS[1]} >= 0")
    check(time_error >= 0, "timing_uncertainty_s must not be negative")
    limits = {}
    for key, *_ in LIMITS:
        limits[key] = None if d.get(key) is None else exact(d[key], key)
        check(limits[key] is None or limits[key] >= 0, f"{key} must not be negative")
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

    A residual is the arrival-time difference to the first sensor, less the
    difference of the two distances to the solved position over the sound
    speed. The numbers are fractions, right to about ROOT_DIGITS. The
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
    """Return the square of the largest move of the position, as a fraction.

    The sound speed, then each arrival time, is moved up and down by its
    uncertainty, one at a time, and the position is solved again. The result
    is None if one of these systems is singular.
    """
    trials = [
        solve(v.points, v.times, v.speed + sign * v.speed_error) for sign in (1, -1)
    ]
    for k in range(len(v.times)):
        for step in (v.time_error, -v.time_error):
            moved = v.times[:k] + [v.times[k] + step] + v.times[k + 1 :]
            trials.append(solve(v.points, moved, v.speed))
    if None in trials:
        return None
    return max(square(solved, trial) for trial in trials)


def locate(d):
    v = read_input(d)
    size, count = len(v.points[0]), len(v.names)
    impossible, reasons = impossible_pairs(v)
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
        shift = largest_shift(v, solved)
        if shift is None:
            moved = "when an input is moved by its uncertainty"
            reasons.append(f"{ILL_CONDITIONED} {moved}")
        else:
            judged[SHIFT] = root(shift)
            out["largest_position_shift_m"] = float(round(root(shift), SHIFT_PLACES))
            # Squares in place of roots: a shift equal to its limit passes.
            limit = v.limits[SHIFT]
            over[SHIFT] = limit is not None and shift > limit**2
    finding = bool(impossible)
    for key, name, label, unit, places in LIMITS:
        if v.limits[key] is None:
            reasons.append(f"{key} is not declared, so the {label} was not judged")
        elif over[key]:
            finding = True
            # The value is above its limit, and its root is right to
            # ROOT_DIGITS only, so it is shown at the limit or above.
            both = (max(judged[key], v.limits[key]), v.limits[key])
            value, limit = (fixed(x, places) for x in both)
            reasons.append(f"{label} {value} {unit} exceeds {key} {limit}")
    outcome = "finding" if finding else "undetermined" if reasons else "pass"
    head = dict(outcome=outcome, reasons=reasons, reference_sensor=v.names[0])
    return dict(head, impossible_pairs=impossible, **out)


def analyze(d):
    try:
        return locate(d)
    except OverflowError:  # A position, a residual or a shift beyond a float.
        raise ValueError(TOO_LARGE) from None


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
