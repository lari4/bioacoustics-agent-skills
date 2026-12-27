"""Convert digital full-scale levels to calibrated sound levels with explicit references, or name the missing calibration constant."""

import decimal
import json
import math
import sys
from collections import namedtuple
from fractions import Fraction
from pathlib import Path

# For each medium: the reference pressure in micropascals, then the reference
# of the two pressure levels and of the sound exposure level.
MEDIA = {
    "water": (1, "dB re 1 µPa", "dB re 1 µPa² s"),
    "air": (20, "dB re 20 µPa", "dB re (20 µPa)² s"),
}
UNITS = ("dB re 1 V/µPa", "dB re 1 V/Pa", "mV/Pa")
# By how much the declared full-scale voltage exceeds the zero-to-peak one.
CONVENTIONS = {"zero-to-peak": 1, "peak-to-peak": 2}
# Without any one of these no level can be stated.
NEEDED = (
    "adc_full_scale_v",
    "full_scale_convention",
    "gain_db",
    "sensitivity",
    "averaging_window_s",
    "band_hz",
)
UNCERTAINTY = ("uncertainties_db", "max_uncertainty_db")
# The range of a number: what the error says, and the test. Inside these
# ranges a level is at most a few thousand decibels in size and the squares
# of a list of uncertainties add up to far less than the largest float.
SHARE = ("from 1e-12 to 1", lambda x: 1e-12 <= x <= 1)
VOLTS = ("from 1e-6 to 1e6", lambda x: 1e-6 <= x <= 1e6)
MILLIVOLTS = ("from 1e-9 to 1e9", lambda x: 1e-9 <= x <= 1e9)
SECONDS = ("from 1e-12 to 1e10", lambda x: 1e-12 <= x <= 1e10)
HERTZ = ("from 0 to 1e9", lambda x: 0 <= x <= 1e9)
DECIBELS = ("at most 1000 in size", lambda x: abs(x) <= 1000)
SPREAD = ("from 0 to 1000", lambda x: 0 <= x <= 1000)
# The validated input. A value that is not available is None. sensitivity is
# the value and its unit, wrong_sign is the same as text when the sign is
# implausible, combined is the root sum of squares of uncertainties_db, and
# over says whether it exceeds limit.
Input = namedtuple(
    "Input",
    "medium rms peak volts convention gain sensitivity wrong_sign window band "
    "clipped combined limit over",
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(x, name, rule, holds):
    """Return a JSON number inside its range as a float; a boolean is not a number."""
    check(type(x) in (float, int) and holds(x), f"{name} must be a number {rule}")
    return float(x) + 0.0  # Adding 0.0 turns -0.0, which is zero, into 0.0.


def optional(d, key, rule):
    return None if d.get(key) is None else number(d[key], key, *rule)


def exact(x):  # A float as the decimal that was written.
    return Fraction(str(x))


def combine(parts):
    """Return the sum of the squares as a fraction, and its root to six decimals.

    The parts are read as the decimals that were written. The float nearest to
    0.35 is not the root of the float sum of 0.21 and 0.28 squared, so floats
    would put that sum above a limit of 0.35.
    """
    squares = sum(exact(part) ** 2 for part in parts)
    # The whole number nearest to the root, in millionths; a tie goes up.
    return squares, (math.isqrt(int(4 * squares * 10**12)) + 1) // 2 / 10**6


def read_sensitivity(s):
    """Return the value and the unit of a sensitivity, and a text if its sign is wrong.

    The sign is that of a value in decibels. A value in mV/Pa has none and is
    not screened, whatever its size.
    """
    ok = isinstance(s, dict) and "value" in s and isinstance(s.get("unit"), str)
    check(ok, "sensitivity must be an object with a value and a unit")
    unit = s["unit"].replace("\u03bc", "\u00b5")  # Greek mu to the micro sign.
    check(unit in UNITS, f"the sensitivity unit must be one of: {', '.join(UNITS)}")
    if unit == "mV/Pa":
        return (number(s["value"], "a sensitivity in mV/Pa", *MILLIVOLTS), unit), None
    value = number(s["value"], "a sensitivity in decibels", *DECIBELS)
    return (value, unit), (f"{value:.6f} {unit}" if value > 0 else None)


def read_input(d):
    """Check every key of the input and return its values as an Input."""
    check(isinstance(d, dict), "the input must be a JSON object")
    medium = d["medium"]
    check(isinstance(medium, str) and medium in MEDIA, "medium must be air or water")
    rms = number(d["rms_fraction_fs"], "rms_fraction_fs", *SHARE)
    peak = number(d["peak_fraction_fs"], "peak_fraction_fs", *SHARE)
    check(rms <= peak, "rms_fraction_fs must not be above peak_fraction_fs")

    volts = optional(d, "adc_full_scale_v", VOLTS)
    convention = d.get("full_scale_convention")
    ok = convention is None or isinstance(convention, str) and convention in CONVENTIONS
    check(ok, f"full_scale_convention must be one of: {', '.join(CONVENTIONS)}")
    gain = optional(d, "gain_db", DECIBELS)
    sensitivity = wrong_sign = None
    if d.get("sensitivity") is not None:
        sensitivity, wrong_sign = read_sensitivity(d["sensitivity"])
    window = optional(d, "averaging_window_s", SECONDS)
    band = d.get("band_hz")
    if band is not None:
        ok = isinstance(band, list) and len(band) == 2
        check(ok, "band_hz must be [low_hz, high_hz]")
        band = [number(f, "each frequency of band_hz", *HERTZ) for f in band]
        check(band[0] < band[1], "band_hz must have its low frequency below its high")
    x = d.get("clipped_samples")
    ok = x is None or type(x) in (float, int) and x % 1 == 0 <= x <= 10**15
    check(ok, "clipped_samples must be a whole number from 0 to 1e15")
    clipped = None if x is None else int(x)  # 3.0 is the whole number 3.
    parts, squares, combined = d.get("uncertainties_db"), None, None
    if parts is not None:
        ok = isinstance(parts, list) and parts
        check(ok, "uncertainties_db must be a list that is not empty")
        name = "each value of uncertainties_db"
        squares, combined = combine([number(u, name, *SPREAD) for u in parts])
    limit = optional(d, "max_uncertainty_db", SPREAD)
    # Squares in place of roots: a sum that equals the limit does not exceed it.
    over = None not in (squares, limit) and squares > exact(limit) ** 2
    chain = (medium, rms, peak, volts, convention, gain, sensitivity, wrong_sign)
    return Input(*chain, window, band, clipped, combined, limit, over)


def sound_levels(v):
    """Return the RMS, zero-to-peak and exposure levels, each to six decimals.

    A level is 10 * log10 of an exact fraction of the numbers as they were
    written, less the gain and a sensitivity in decibels. The logarithm has
    100 digits, and the level is rounded once, a tie to the even digit.
    """
    value, unit = v.sensitivity
    # Zero-to-peak volts at full scale for each µPa of the reference pressure.
    volts = exact(v.volts) / (CONVENTIONS[v.convention] * MEDIA[v.medium][0])
    less = exact(v.gain)
    if unit == "mV/Pa":  # m mV/Pa is m / 10^9 volts for each µPa.
        volts *= 10**9 / exact(value)
    else:  # 1 Pa is 10^6 µPa: a value re 1 V/Pa is 120 dB lower re 1 V/µPa.
        less += exact(value) - 120 * (unit == "dB re 1 V/Pa")
    rms, peak = ((exact(x) * volts) ** 2 for x in (v.rms, v.peak))
    levels = []
    with decimal.localcontext(prec=100):
        for ratio in (rms, peak, rms * exact(v.window)):
            log = (decimal.Decimal(ratio.numerator) / ratio.denominator).log10()
            levels.append(float(round(10 * Fraction(log) - less, 6)))
    return levels


def analyze(d):
    v = read_input(d)
    _, pressure_reference, exposure_reference = MEDIA[v.medium]
    missing = [key for key in NEEDED if d.get(key) is None]
    levels = [None, None, None]
    if not missing and not v.wrong_sign:
        levels = sound_levels(v)

    findings = []
    if v.wrong_sign:
        text = "is positive, which is implausible for this unit: no level computed"
        findings.append(f"sensitivity {v.wrong_sign} {text}")
    if v.clipped:
        findings.append(f"clipped_samples is {v.clipped}: clipping distorts the signal")
    if v.over:
        text = f"combined uncertainty {v.combined:.6f} dB exceeds max_uncertainty_db"
        findings.append(f"{text} {v.limit:.6f} dB")
    reasons = findings + [
        f"{key} is not available, so no level was computed" for key in missing
    ]
    if v.clipped is None:
        reasons.append("clipped_samples is not available, so clipping was not checked")
    undeclared = " and ".join(key for key in UNCERTAINTY if d.get(key) is None)
    if undeclared:
        reasons.append(f"{undeclared} not declared, so the uncertainty was not judged")
    return dict(
        outcome="finding" if findings else "undetermined" if reasons else "pass",
        reasons=reasons,
        spl_rms_db=levels[0],
        spl_rms_reference=pressure_reference,
        spl_zero_to_peak_db=levels[1],
        spl_zero_to_peak_reference=pressure_reference,
        sel_db=levels[2],
        sel_reference=exposure_reference,
        averaging_window_s=v.window,
        band_hz=v.band,
        combined_uncertainty_db=v.combined,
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
        sys.stdout.reconfigure(encoding="utf-8")  # The references hold µ and ².
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (*ERRORS, RecursionError) as error:  # JSON nested deeper than Python reads.
        sys.exit(f"Input error: {error}")
