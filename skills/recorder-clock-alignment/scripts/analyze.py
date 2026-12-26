"""Estimate the offset and drift between two recorder clocks from shared sync events."""

import json
import math
import sys
from fractions import Fraction
from pathlib import Path


# A time is 0 or from 1e-12 s to 1e10 s in size, and so is the limit. A float
# is written with at most 17 significant digits, so every time is a whole
# multiple of 1e-28 s. For n pairs the slope is then at most 2e38 * n in
# size, and a residual that is not 0 is at least 2.5e-105 / n**3 s. Up to
# 1e14 pairs no number of the output is beyond a float, and the variance of
# the residuals is 0 or a float with all its digits.
RANGE = "0, or from 1e-12 to 1e10 in size"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def exact(x, name):
    """Return a JSON number as the decimal fraction it was written as.

    A boolean is not a number. Fraction(0.2) would be the binary value of the
    float, a little above 0.2, and a residual of 0.2 s would then exceed a limit
    written as 0.2. str() gives the shortest decimal that reads back as the same
    float.
    """
    ok = type(x) in (float, int) and (x == 0 or 1e-12 <= abs(x) <= 1e10)
    check(ok, f"{name} must be a number that is {RANGE}")
    return Fraction(str(x))


def fit(xs, ys):
    """Return intercept, slope and residuals of the least-squares line of ys on xs."""
    n = len(xs)
    mean_x, mean_y = sum(xs) / n, sum(ys) / n
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sum(
        (x - mean_x) ** 2 for x in xs
    )
    intercept = mean_y - slope * mean_x
    return intercept, slope, [y - intercept - slope * x for x, y in zip(xs, ys)]


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    pairs = d["pairs"]
    check(isinstance(pairs, list) and pairs, "pairs must be a list that is not empty")
    for number, pair in enumerate(pairs, 1):
        check(
            isinstance(pair, list) and len(pair) == 2,
            f"pair {number} must be [t_reference_s, t_other_s]",
        )
    limit = d.get("max_residual_s")
    if limit is not None:
        limit = exact(limit, "max_residual_s")
        check(limit >= 0, "max_residual_s must not be negative")

    # Exact decimal fractions, counted from the first reference time: a float
    # cannot hold the products of epoch timestamps without losing the drift.
    times = [
        [exact(t, f"pair {number}: each time") for t in pair]
        for number, pair in enumerate(pairs, 1)
    ]
    first = min(x for x, _ in times)
    xs = [x - first for x, _ in times]
    ys = [y - first for _, y in times]
    span = max(xs)

    findings, unknown = [], []
    offset = drift = deviation = worst = each = None
    if span == 0:
        unknown.append("no line can be fitted: the pairs span 0 s of reference time")
    else:
        # xs is 0 at the first event, so the intercept is the offset there.
        intercept, slope, residuals = fit(xs, ys)
        offset = float(intercept)
        # Rounded as a fraction: the drift that is judged is the one reported.
        ppm = round((slope - 1) * 10**6, 6)
        drift = float(ppm)
        if ppm <= -(10**6):
            # The rate, 1 + drift_ppm / 1e6, is the divisor of a conversion.
            still = "the other clock does not advance, so no time can be converted"
            findings.append(f"drift_ppm {drift:.6f} is at or below -1000000: {still}")
        if len(pairs) == 2:
            unknown.append("2 pairs fix the line and leave no residual to check")
        else:
            each = [float(r) for r in residuals]
            worst_exact = max(abs(r) for r in residuals)
            worst = float(worst_exact)
            # The divisor is the number of pairs less the two fitted parameters.
            variance = sum(r * r for r in residuals) / (len(pairs) - 2)
            deviation = math.sqrt(variance)  # Of the float nearest to it.
    if worst is not None and limit is not None and worst_exact > limit:
        # Nine decimals: a residual of less than a microsecond is still told
        # apart from its limit.
        findings.append(
            f"worst residual {worst:.9f} s exceeds max_residual_s {float(limit):.9f}"
        )
    if limit is None:
        unknown.append("max_residual_s is not declared, so no residual was judged")
    return dict(
        outcome="finding" if findings else "undetermined" if unknown else "pass",
        reasons=findings + unknown,
        span_s=float(span),
        offset_at_first_event_s=offset,
        drift_ppm=drift,
        residuals_s=each,
        residual_sd_s=deviation,
        worst_residual_s=worst,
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
