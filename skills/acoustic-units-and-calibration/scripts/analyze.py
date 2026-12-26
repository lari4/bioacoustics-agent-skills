"""Convert digital full-scale levels to calibrated sound levels with explicit references, or name the missing calibration constant."""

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
# A range for a number: what the error says, and the test.
POSITIVE = ("must be above zero", lambda x: x > 0)
NOT_NEGATIVE = ("must not be negative", lambda x: x >= 0)
# The validated input. A value that is not available is None. wrong_sign is
# the sensitivity as text when its sign is implausible, combined is the root
# sum of squares of uncertainties_db, and over says whether it exceeds limit.
Input = namedtuple(
    "Input",
    "medium rms peak volts convention gain sensitivity wrong_sign window band "
    "clipped combined limit over",
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(x, name, rule=None):
    """Return a JSON number as a float; a boolean is not a number."""
    # The largest float is the bound, so an integer beyond a float fails too.
    ok = type(x) in (float, int) and abs(x) <= sys.float_info.max
    check(ok, f"{name} must be a finite number")
    if rule is not None:
        text, holds = rule
        check(holds(x), f"{name} {text}")
    return float(x)


def optional(d, key, rule=None):
    return None if d.get(key) is None else number(d[key], key, rule)


def combine(parts):
    """Return the sum of the squares as a fraction, and its root to six decimals.

    The parts are read as the decimals that were written. The float nearest to
    0.35 is not the root of the float sum of 0.21 and 0.28 squared, so floats
    would put that sum above a limit of 0.35.
    """
    squares = sum(Fraction(str(part)) ** 2 for part in parts)
    # The whole number nearest to the root, in millionths; a tie goes up.
    millionths = (math.isqrt(int(4 * squares * 10**12)) + 1) // 2
    try:
        return squares, millionths / 10**6
    except OverflowError:
        raise ValueError("uncertainties_db is too large to combine") from None


def read_sensitivity(s):
    """Return the sensitivity in dB re 1 V/µPa, and a text if its sign is wrong.

    The sign is that of a value in decibels. A value in mV/Pa has none and is
    not screened, whatever its size.
    """
    ok = isinstance(s, dict) and "value" in s and isinstance(s.get("unit"), str)
    check(ok, "sensitivity must be an object with a value and a unit")
    unit = s["unit"].replace("\u03bc", "\u00b5")  # Greek mu to the micro sign.
    check(unit in UNITS, f"the sensitivity unit must be one of: {', '.join(UNITS)}")
    if unit == "mV/Pa":
        value = number(s["value"], "a sensitivity in mV/Pa", POSITIVE)
        return 20 * (math.log10(value) - 3) - 120, None
    value = number(s["value"], "the sensitivity value")
    # 1 Pa is 10^6 µPa, so the same sensitivity is 120 dB lower re 1 V/µPa.
    in_db = value - (120 if unit == "dB re 1 V/Pa" else 0)
    return in_db, (f"{value:.6f} {unit}" if value > 0 else None)


def read_input(d):
    """Check every key of the input and return its values as an Input."""
    check(isinstance(d, dict), "the input must be a JSON object")
    medium = d["medium"]
    check(isinstance(medium, str) and medium in MEDIA, "medium must be air or water")
    rms = number(d["rms_fraction_fs"], "rms_fraction_fs", POSITIVE)
    peak = number(d["peak_fraction_fs"], "peak_fraction_fs", POSITIVE)
    check(rms <= peak, "rms_fraction_fs must not be above peak_fraction_fs")
    check(peak <= 1, "peak_fraction_fs must not be above 1, which is full scale")

    volts = optional(d, "adc_full_scale_v", POSITIVE)
    convention = d.get("full_scale_convention")
    ok = convention is None or isinstance(convention, str) and convention in CONVENTIONS
    check(ok, f"full_scale_convention must be one of: {', '.join(CONVENTIONS)}")
    gain = optional(d, "gain_db")
    sensitivity = wrong_sign = None
    if d.get("sensitivity") is not None:
        sensitivity, wrong_sign = read_sensitivity(d["sensitivity"])
    window = optional(d, "averaging_window_s", POSITIVE)
    band = d.get("band_hz")
    if band is not None:
        ok = isinstance(band, list) and len(band) == 2
        check(ok, "band_hz must be [low_hz, high_hz]")
        band = [number(f, "each frequency of band_hz", NOT_NEGATIVE) for f in band]
        check(band[0] < band[1], "band_hz must have its low frequency below its high")
    clipped = d.get("clipped_samples")
    ok = clipped is None or type(clipped) is int and clipped >= 0
    check(ok, "clipped_samples must be a whole number, 0 or more")
    parts, squares, combined = d.get("uncertainties_db"), None, None
    if parts is not None:
        ok = isinstance(parts, list) and parts
        check(ok, "uncertainties_db must be a list that is not empty")
        name = "each value of uncertainties_db"
        squares, combined = combine([number(u, name, NOT_NEGATIVE) for u in parts])
    limit = optional(d, "max_uncertainty_db", NOT_NEGATIVE)
    # Squares in place of roots: a sum that equals the limit does not exceed it.
    over = None not in (squares, limit) and squares > Fraction(str(limit)) ** 2
    return Input(
        medium,
        rms,
        peak,
        volts,
        convention,
        gain,
        sensitivity,
        wrong_sign,
        window,
        band,
        clipped,
        combined,
        limit,
        over,
    )


def sound_levels(v):
    """Return the RMS, zero-to-peak and exposure levels, to six decimals."""
    # Zero-to-peak volts at full scale over the reference pressure in µPa,
    # in decibels, less the sensitivity and the gain.
    divisor = CONVENTIONS[v.convention] * MEDIA[v.medium][0]
    scale = 20 * (math.log10(v.volts) - math.log10(divisor)) - v.sensitivity - v.gain
    levels = [20 * math.log10(x) + scale for x in (v.rms, v.peak)]
    levels.append(levels[0] + 10 * math.log10(v.window))
    check(all(map(math.isfinite, levels)), "the levels are too large to report")
    return [round(level, 6) for level in levels]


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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        sys.stdout.reconfigure(encoding="utf-8")  # The references hold µ and ².
        result = analyze(payload)
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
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
