"""Audit recording quality before comparing animal calls or selecting field recordings."""

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

# Samples lie in [-1, 1], so their mean, mean square and root mean square do
# too. The rate is at least 1e-12, so the duration N / rate leaves the float
# range only for N above 1e296, which no file holds. No accepted input
# overflows. The number of samples has no limit: the output has a fixed size
# and the work grows in proportion to the input.
# A sample that is not 0 is at least SMALLEST in size, so a mean square that
# is not 0 is at least 1e-200 / N, a normal float with all of its digits.
SMALLEST = Fraction("1e-100")
NEAR = Fraction("999") / Fraction("1000")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def exact(x, name, low, high, bounds):
    """Return x as the decimal that was written, or raise if it is not in range."""
    number = type(x) in (int, float)
    try:
        fits = number and math.isfinite(x)
    except OverflowError:
        fits = False
    value = Fraction(str(x)) if fits else None
    check(
        fits and low <= value <= high,
        f"{name} must be a number from {bounds}",
    )
    return value


def sample(x, name):
    """Return a sample as the decimal that was written: 0, or SMALLEST to 1 in size."""
    bounds = "-1 to 1, and 0 or at least 1e-100 in size"
    value = exact(x, name, Fraction(-1), Fraction(1), bounds)
    check(value == 0 or abs(value) >= SMALLEST, f"{name} must be a number from {bounds}")
    return value


def limit_of(d, key):
    """Return a declared limit, or None when the caller left it out."""
    if key not in d or d[key] is None:
        return None
    return exact(d[key], key, Fraction(0), Fraction(1), "0 to 1")


def read(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    rows = d["samples"]
    check(
        isinstance(rows, list) and rows,
        "samples must be a non-empty list",
    )
    # The type is checked before any value is shown, so a nested value cannot
    # raise RecursionError while the message is built.
    samples = [sample(v, f"samples value {i}") for i, v in enumerate(rows, 1)]
    rate = exact(d["rate"], "rate", Fraction("1e-12"), Fraction("1e9"), "1e-12 to 1e9")
    limits = {
        key: limit_of(d, key)
        for key in (
            "max_peak",
            "max_abs_dc",
            "min_rms",
            "max_near_clip_fraction",
        )
    }
    return samples, rate, limits


def shown(value):
    return f"{float(value):.6f}"


def analyze(d):
    samples, rate, limits = read(d)
    n = len(samples)
    peak = max(abs(v) for v in samples)
    dc = sum(samples, Fraction(0)) / n
    mean_square = sum((v * v for v in samples), Fraction(0)) / n
    near = Fraction(sum(abs(v) >= NEAR for v in samples), n)
    # The root is taken of the float nearest to the exact mean square. That
    # float is at most 1, so the root is at most 1. The comparison uses the
    # square and does not read this root.
    rms = math.sqrt(float(mean_square))
    findings, unknown = [], []

    def judge(limit, failed, message, missing):
        # message is a function, so a missing limit is never formatted.
        if limit is None:
            unknown.append(missing)
        elif failed:
            findings.append(message())

    peak_limit = limits["max_peak"]
    judge(
        peak_limit,
        peak_limit is not None and peak > peak_limit,
        lambda: f"peak {shown(peak)} exceeds max_peak {shown(peak_limit)}",
        "max_peak is not declared, so the peak was not judged",
    )
    dc_limit = limits["max_abs_dc"]
    judge(
        dc_limit,
        dc_limit is not None and abs(dc) > dc_limit,
        lambda: f"absolute dc {shown(abs(dc))} exceeds max_abs_dc {shown(dc_limit)}",
        "max_abs_dc is not declared, so the dc offset was not judged",
    )
    rms_limit = limits["min_rms"]
    judge(
        rms_limit,
        rms_limit is not None and mean_square < rms_limit * rms_limit,
        lambda: f"rms {shown(rms)} is below min_rms {shown(rms_limit)}",
        "min_rms is not declared, so the rms was not judged",
    )
    near_limit = limits["max_near_clip_fraction"]
    judge(
        near_limit,
        near_limit is not None and near > near_limit,
        lambda: (
            f"near_clip_fraction {shown(near)} exceeds "
            f"max_near_clip_fraction {shown(near_limit)}"
        ),
        "max_near_clip_fraction is not declared, so the near-clip fraction was not judged",
    )
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "duration_s": float(Fraction(n) / rate),
        "peak": float(peak),
        "dc": float(dc),
        "rms": rms,
        "near_clip_fraction": float(near),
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
