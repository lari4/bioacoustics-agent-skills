"""Compute the minimum detectable effect of a planned two-group study with clips nested in individuals."""

import json
import math
import sys
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

# DE is at most the clip count and there are at least two individuals, so
# 2 * DE / m is at most 1. The square root in the solved form stays finite.
INDIVIDUALS = "individuals_per_group must be a whole number from 2 to 1000000"
CLIPS = "clips_per_individual must be a whole number from 1 to 1000000"
ALPHA = "alpha must be a number from 1e-12 to 0.5"
POWER = "power must be above alpha and at most 1 - 1e-12"
ICC_LIST = "icc_values must hold 1 to 20 numbers"
INTEREST = "smallest_effect_of_interest must be a number from 1e-6 to 1000"
UNDECLARED = (
    "smallest_effect_of_interest is not declared, so the minimum detectable "
    "effect was not judged"
)
POWER_TOP = Fraction(1) - Fraction("1e-12")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, low, high, message):
    # Every range lies in 0 to 1000. Fraction reads neither NaN nor infinity.
    check(type(value) in (int, float) and 0 <= value <= 1000, message)
    exact = Fraction(str(value))  # The written decimal, so both ends compare exactly.
    check(low <= exact <= high, message)
    return exact


def whole(value, low, high, message):
    ok = type(value) in (int, float)
    check(ok and value % 1 == 0 and low <= value <= high, message)
    return int(value)


def three(value):
    """The float of this value rounded half up to three decimal places."""
    held = Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return float(held)


def separation(alpha, power):
    """Z at 1 - alpha/2 plus Z at 1 - beta, both from the lower tail.

    inv_cdf refuses 0 and 1. The probability passed here is the small one:
    alpha/2, and 1 - power. Both are fractions of the decimals that were
    written, so 1 - 0.999999999999 is 1e-12 and not the float difference.
    """
    dist = NormalDist()
    tails = (alpha / 2, 1 - power)
    return math.fsum(-dist.inv_cdf(float(tail)) for tail in tails)


def rows(clips, observations, iccs, zone):
    found = []
    for icc in sorted(iccs):
        design = 1 + (clips - 1) * icc
        factor = math.sqrt(float((2 * design) / observations))
        effect = three(zone * factor)
        found.append(
            {
                "icc": float(icc),
                "design_effect": float(design),
                "effective_n": float(Fraction(observations) / design),
                "minimum_detectable_effect": effect,
            }
        )
    return found


def judge(found, limit):
    if limit is None:
        return "undetermined", [UNDECLARED]
    reasons = []
    for row in found:
        effect = row["minimum_detectable_effect"]
        if Fraction(str(effect)) > limit:
            reasons.append(
                f"minimum_detectable_effect {effect:.3f} at icc {row['icc']:.6f} "
                f"exceeds smallest_effect_of_interest {float(limit):.6f}"
            )
    if reasons:
        return "finding", reasons
    return "pass", []


def read(data):
    check(isinstance(data, dict), "the input must be a JSON object")
    individuals = whole(data["individuals_per_group"], 2, 1000000, INDIVIDUALS)
    clips = whole(data["clips_per_individual"], 1, 1000000, CLIPS)
    alpha = number(data["alpha"], Fraction("1e-12"), Fraction("0.5"), ALPHA)
    power = number(data["power"], Fraction(0), POWER_TOP, POWER)
    check(power > alpha, POWER)
    values = data["icc_values"]
    check(isinstance(values, list) and 1 <= len(values) <= 20, ICC_LIST)
    iccs = []
    for index, value in enumerate(values, 1):
        message = f"icc {index} must be a number from 0 to 1"
        iccs.append(number(value, Fraction(0), Fraction(1), message))
    limit = data.get("smallest_effect_of_interest")
    if limit is not None:
        limit = number(limit, Fraction("1e-6"), Fraction(1000), INTEREST)
    return individuals, clips, alpha, power, iccs, limit


def analyze(data):
    """Return the minimum detectable effect at each listed correlation."""
    individuals, clips, alpha, power, iccs, limit = read(data)
    observations = individuals * clips
    found = rows(clips, observations, iccs, separation(alpha, power))
    outcome, reasons = judge(found, limit)
    return {
        "outcome": outcome,
        "reasons": reasons,
        "individuals_per_group": individuals,
        "clips_per_individual": clips,
        "alpha": data["alpha"],
        "power": data["power"],
        "observations_per_group": observations,
        "smallest_effect_of_interest": data.get("smallest_effect_of_interest"),
        "effects": found,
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
