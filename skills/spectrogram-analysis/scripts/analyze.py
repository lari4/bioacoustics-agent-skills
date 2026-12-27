"""Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt."""

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

# A sample is at most 1e10 in size, so it is at most 2e10 with the mean of its
# frame removed. A window has at most 1024 samples, so a bin of the DFT is at
# most 1024 * 2e10 and its squared magnitude is below 1e27, inside the float
# range. The rate is at least 1e-12, so a hop in seconds is at most
# 1024 / 1e-12. No accepted input overflows.
MAX_SAMPLES = 1000000
MAX_WINDOW = 1024
WORK = 4000000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fits(x):
    """Say whether x is a finite JSON number. A boolean is not one."""
    if type(x) not in (int, float):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def exact(x, name, low, high, bounds):
    """Return x as the decimal that was written, or raise if it is not in range."""
    value = Fraction(str(x)) if fits(x) else None
    check(value is not None and low <= value <= high, f"{name} must be a number from {bounds}")
    return value


def whole(x, name, low, high, bounds):
    """Return a whole JSON number in range. 4.0 is whole and true is not."""
    ok = fits(x) and x % 1 == 0 and low <= x <= high
    check(ok, f"{name} must be a whole number from {bounds}")
    return int(x)


def limit_of(d, key, high, bounds):
    """Return a declared limit, or None when the caller left it out."""
    if key not in d or d[key] is None:
        return None
    return exact(d[key], key, Fraction(0), high, bounds)


def read(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    rows = d["samples"]
    check(isinstance(rows, list) and rows, "samples must be a non-empty list")
    check(len(rows) <= MAX_SAMPLES, f"samples must have at most {MAX_SAMPLES} values")
    # The type is checked before any value is shown, so a nested value cannot
    # raise RecursionError while the message is built.
    samples = [
        float(exact(v, f"samples value {i}", Fraction(-10**10), Fraction(10**10), "-1e10 to 1e10"))
        for i, v in enumerate(rows, 1)
    ]
    rate = exact(d["rate"], "rate", Fraction("1e-12"), Fraction("1e9"), "1e-12 to 1e9")
    window = whole(d["window"], "window", 4, MAX_WINDOW, f"4 to {MAX_WINDOW}")
    check(window <= len(samples), "window must be no longer than samples")
    hop = whole(d["hop"], "hop", 1, window, f"1 to {window}")
    steps = len(samples) * window * window
    check(
        steps <= WORK * hop,
        f"samples, window and hop must keep window-squared steps at most {WORK}",
    )
    limits = {
        "max_bin_hz": limit_of(d, "max_bin_hz", Fraction("1e9"), "0 to 1e9"),
        "max_hop_s": limit_of(d, "max_hop_s", Fraction("1e10"), "0 to 1e10"),
    }
    return samples, rate, window, hop, limits


def hann(n):
    """Return the symmetric Hann window of length n, zeros at both ends."""
    return [0.5 - 0.5 * math.cos(math.tau * j / (n - 1)) for j in range(n)]


def spectrum(frame, window):
    """Return the squared magnitude of bins 0 through n/2 of one frame.

    The sums use math.fsum, so Python 3.11 and 3.13 agree. The square root is
    not taken: the result is the squared magnitude, not a periodogram.
    """
    n = len(frame)
    dc = math.fsum(frame) / n
    y = [(v - dc) * w for v, w in zip(frame, window)]
    power = []
    for k in range(n // 2 + 1):
        real, imag = [], []
        for j, v in enumerate(y):
            angle = -math.tau * k * j / n
            real.append(v * math.cos(angle))
            imag.append(v * math.sin(angle))
        # Products, not ** 2: pow() differs in the last digit between systems.
        re, im = math.fsum(real), math.fsum(imag)
        power.append(re * re + im * im)
    return power


def shown(value):
    return f"{float(value):.9f}"


def analyze(d):
    samples, rate, window, hop, limits = read(d)
    weights = hann(window)
    power = [
        spectrum(samples[i : i + window], weights)
        for i in range(0, len(samples) - window + 1, hop)
    ]
    bin_hz = rate / window
    hop_s = Fraction(hop) / rate
    findings, unknown = [], []

    def judge(limit, failed, message, missing):
        # message is a function, so a missing limit is never formatted.
        if limit is None:
            unknown.append(missing)
        elif failed:
            findings.append(message())

    spacing = limits["max_bin_hz"]
    judge(
        spacing,
        spacing is not None and bin_hz > spacing,
        lambda: f"bin_hz {shown(bin_hz)} exceeds max_bin_hz {shown(spacing)}",
        "max_bin_hz is not declared, so the bin spacing was not judged",
    )
    step = limits["max_hop_s"]
    judge(
        step,
        step is not None and hop_s > step,
        lambda: f"hop_s {shown(hop_s)} exceeds max_hop_s {shown(step)}",
        "max_hop_s is not declared, so the hop was not judged",
    )
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "frames": len(power),
        "bin_hz": float(bin_hz),
        "hop_s": float(hop_s),
        "power": power,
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
