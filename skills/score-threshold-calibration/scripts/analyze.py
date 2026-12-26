"""Fit a per-species score threshold for a target probability that a detection is correct."""

import decimal
import json
import math
import sys
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

MAX_ITERATIONS, MAX_HALVINGS = 100, 30
LARGEST = 10**12  # The size of a score. A float holds every whole number below it.
DEPTH = 8  # The levels of objects and lists in model.settings, itself the first.
# The fit is worked out in decimal arithmetic of 100 digits. Each result is
# rounded correctly, exp and ln too, so it is the same on every machine and
# in every version of Python, and it does not depend on the order of the rows.
FIT = decimal.Context(prec=100)
# The fit ends on a Newton step that moves neither coefficient by more than this.
STEP = Decimal("1e-30")
# No decision is made on a fitted number that lies this close to its limit:
# the fit is right to far more digits than these, and not to all of them.
CLOSE = Fraction(1, 10**20)
# The decimals of the fitted numbers in the output, and half a unit of the last.
DECIMALS = 9
HALF = Fraction(1, 2 * 10**DECIMALS)
SEPARATED = "every {} detection scores at or below every {} one"
NO_USE = "the score does not predict correctness"
NOT_REACHED = "not reached within the validated range"
NO_FIT = "the fit did not converge, so no threshold can be given"
TOO_LARGE = "a fitted coefficient is beyond the largest float, so no fit is reported"
CLOSE_SLOPE = (
    "the fitted slope is too close to 0.0000000005 to tell whether it is 0 "
    "at the nine decimals reported"
)
CLOSE_SCORE = (
    "the fitted probability at the validated score {} is too close to "
    "target_probability less 0.0000000005 to tell whether that score reaches the target"
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, name):
    # Blank text holds no character that is printed, other than a space.
    shown = isinstance(value, str) and any(c.isprintable() and c != " " for c in value)
    check(shown, f"{name} must be non-empty text")
    return value


def number(value, name):
    """Return a score as a float; a boolean is not a number."""
    ok = type(value) in (float, int) and abs(value) <= LARGEST
    check(ok, f"{name} must be a number from -{LARGEST} to {LARGEST}")
    return float(value) + 0.0  # Never -0.0, which a row order could bring first.


def read_model(model):
    check(isinstance(model, dict), "model must be an object")
    name, version = (text(model[key], f"model.{key}") for key in ("name", "version"))
    settings = model["settings"]
    check(isinstance(settings, dict), "model.settings must be an object")
    # The settings are echoed, and each level is printed with a wider margin,
    # so the objects and lists in them stand at most DEPTH levels deep.
    layer = [settings]  # The objects and lists of one level.
    for _ in range(DEPTH):
        inner = (x.values() if isinstance(x, dict) else x for x in layer)
        layer = [v for vs in inner for v in vs if isinstance(v, (dict, list, tuple))]
    check(not layer, f"model.settings is nested deeper than {DEPTH} levels")
    # They also have to be values that JSON can hold: json.loads accepts NaN
    # and Infinity, which are not.
    try:
        json.dumps(settings, allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("model.settings must hold JSON values only") from None
    return {"name": name, "version": version, "settings": settings}


def read_validated(rows, scale):
    """Return the scores of the correct and of the incorrect detections."""
    check(isinstance(rows, list) and rows, "validated must be a non-empty list")
    groups = ([], [])
    for n, row in enumerate(rows, 1):
        at = f"validated {n}:"
        check(isinstance(row, list) and len(row) == 2, f"{at} not a pair")
        score = number(row[0], f"{at} score")
        check(scale == "logit" or 0 <= score <= 1, f"{at} confidence beyond 0 to 1")
        check(type(row[1]) is int and row[1] in (0, 1), f"{at} outcome must be 0 or 1")
        groups[row[1]].append(score)
    return groups[1], groups[0]


def log_odds(share):
    """Return ln(share / (1 - share)) of a fraction, as a fraction."""
    with decimal.localcontext(FIT):
        odds = Decimal(share.numerator) / (share.denominator - share.numerator)
        return Fraction(odds.ln())


def evaluate(a, b, groups):
    """Return the log-likelihood at (a, b), the Newton step and the slope error.

    groups holds a score and the numbers of its correct and incorrect
    detections. With t = a + b * x and p = 1 / (1 + exp(-t)), the
    log-likelihood is the sum of y * t - ln(1 + exp(t)). The step is the
    inverse of the matrix of the sums of w, w * x and w * x * x, where
    w = p * (1 - p), times the sums of y - p and of x * (y - p). The standard
    error of the slope is the root of the lower right entry of that inverse.
    """
    value = g0 = g1 = h00 = h01 = h11 = Decimal(0)
    for x, right, wrong in groups:
        t = a + b * x
        tail = (-abs(t)).exp()  # At most 1, so nothing overflows.
        low, high = tail / (1 + tail), 1 / (1 + tail)
        p, q = (high, low) if t >= 0 else (low, high)  # q is 1 - p.
        value += right * t - (right + wrong) * (max(t, 0) + (1 + tail).ln())
        residual, weight = right * q - wrong * p, (right + wrong) * p * q
        g0, g1 = g0 + residual, g1 + x * residual
        h00, h01, h11 = h00 + weight, h01 + weight * x, h11 + weight * x * x
    det = h00 * h11 - h01 * h01
    step = (h11 * g0 - h01 * g1) / det, (h00 * g1 - h01 * g0) / det
    return value, step, (h00 / det).sqrt()


def newton(groups):
    """Return intercept, slope and its standard error, or None without a fit.

    Newton's method from zero. A step that lowers the log-likelihood is
    halved, MAX_HALVINGS times at most. The fit is the point after a full
    step that moves neither coefficient by more than STEP.
    """
    a = b = Decimal(0)
    state = evaluate(a, b, groups)
    for _ in range(MAX_ITERATIONS):
        value, (da, db), error = state
        if max(abs(da), abs(db)) <= STEP:
            return a + da, b + db, error
        for _ in range(MAX_HALVINGS + 1):  # The full step, then each halving.
            state = evaluate(a + da, b + db, groups)
            if state[0] >= value:
                break
            da, db = da / 2, db / 2
        else:
            return None
        a, b = a + da, b + db
    return None


def fit(exact, right, wrong):
    """Return the sign of the slope, the spread of the scores and the fit.

    exact holds each score as the decimal that was written, in rising order.
    The sign is that of the mean correct score less the mean incorrect one,
    which is the sign of the fitted slope, and it is exact. The fit is the
    intercept, the slope and its standard error as fractions in the unit of
    the scores, or None where Newton's method does not arrive.

    The fit is made on standard scores x = (score - mean) / spread, where
    spread is the largest distance of a score from the mean, so x lies from -1
    to 1 whatever the unit and the size of the scores. The fitted slope gets
    the exact sign: it is set to 0 where that sign is 0.
    """
    correct, incorrect = (sum(exact[x] for x in xs) for xs in (right, wrong))
    mean = (correct + incorrect) / (len(right) + len(wrong))
    spread = max(abs(value - mean) for value in exact.values())
    gap = correct * len(wrong) - incorrect * len(right)
    sign = (gap > 0) - (gap < 0)
    hits, misses = Counter(right), Counter(wrong)
    try:
        with decimal.localcontext(FIT):
            groups = []
            for x in exact:  # In one order whatever that of the rows.
                standard = (exact[x] - mean) / spread
                standard = Decimal(standard.numerator) / standard.denominator
                groups.append((standard, hits[x], misses[x]))
            fitted = newton(groups)
    except ArithmeticError:  # No step from here: the sums are zero or too large.
        fitted = None
    if fitted is None:
        return sign, spread, None
    a, b, error = map(Fraction, fitted)
    slope = sign * max(sign * b, 0) / spread
    return sign, spread, (a - slope * mean, slope, error / spread)


def threshold_for(target, line, limit, below, lowest):
    """Return the threshold between two validated scores next to each other.

    lowest is the lowest validated score that reaches the target, and below
    is the validated score under it. The threshold is the first of three
    numbers that lies above below and not above lowest, and at which the
    fitted log odds are above limit by more than CLOSE: the score at which
    the line reaches the target, rounded to nine decimals; that number plus
    0.000000001; and lowest itself. Each is judged as the decimal that the
    returned float prints, so the threshold in the output selects what the
    result says.
    """
    intercept, slope, _ = line
    crossing = (log_odds(target) - intercept) / slope
    near = round(crossing, DECIMALS)
    # A crossing halfway between two numbers of nine decimals goes to the even
    # one. It counts as halfway when the log odds there are within CLOSE of
    # the target, so the digits of the fit beyond those do not choose.
    halfway = (2 * math.floor(crossing / (2 * HALF)) + 1) * HALF
    if abs(slope * (crossing - halfway)) <= CLOSE:
        near = round(halfway, DECIMALS)
    for wanted in (near, near + 2 * HALF):
        if below < wanted <= lowest:
            shown = Fraction(str(float(wanted)))
            reaches = intercept + slope * shown - limit > CLOSE
            if below < shown <= lowest and reaches:
                return float(wanted)
    return float(lowest)


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model, species = read_model(d["model"]), text(d["species"], "species")
    check(d["scale"] in ("logit", "confidence"), "scale must be logit or confidence")
    target = d["target_probability"]
    inside = type(target) is float and 0 < target < 1  # No whole number is.
    check(inside, "target_probability must be a number above 0 and below 1")
    right, wrong = read_validated(d["validated"], d["scale"])
    low, high = min(right + wrong), max(right + wrong)
    findings, unknown = [], []
    result = (None,) * 3  # Intercept, slope and standard error of the slope.
    threshold = at_lowest = None
    if not right or not wrong:
        only = "correct" if right else "incorrect"
        unknown.append(f"every validated detection is {only}: no fit with one outcome")
    if low == high:
        unknown.append(f"every validated score is {low}: no fit with one score")
    if not unknown and max(wrong) <= min(right):
        split = SEPARATED.format("incorrect", "correct")
        unknown.append(f"{split}: no finite fit exists")
    elif not unknown and max(right) <= min(wrong):
        findings.append(f"{SEPARATED.format('correct', 'incorrect')}: {NO_USE}")
    elif not unknown:
        exact = {x: Fraction(str(x)) for x in sorted({*right, *wrong})}
        sign, spread, line = fit(exact, right, wrong)
        if line is None:
            unknown.append(NO_FIT)
        else:
            try:  # Rounded as fractions, so a tie goes to the even digit.
                result = tuple(float(round(v, DECIMALS)) for v in line)
            except OverflowError:
                unknown.append(TOO_LARGE)
    if result[1] is None:
        pass  # No fit to judge.
    elif sign > 0 and abs(line[1] - HALF) * spread <= CLOSE:
        unknown.append(CLOSE_SLOPE)
    elif sign <= 0 or result[1] == 0:  # The slope as it is reported.
        findings.append(f"slope {result[1]} is at or below zero: {NO_USE}")
    else:
        intercept, slope, _ = line
        goal = Fraction(str(target))
        # A validated score reaches the target when the fitted probability
        # there is target - HALF or more, which is every score when that is
        # not above 0. The comparison is made on the log odds.
        limit = log_odds(goal - HALF) if goal > HALF else None
        odds = {x: intercept + slope * value for x, value in exact.items()}
        over = {x: 1 if limit is None else odds[x] - limit for x in exact}
        close = [x for x in exact if abs(over[x]) <= CLOSE]
        reached = [x for x in exact if over[x] > 0]
        if close:
            unknown.append(CLOSE_SCORE.format(close[0]))
        elif not reached:
            # For the reason only. The log odds are cut where exp overflows.
            cut = max(min(odds[high], 700), -700)
            with decimal.localcontext(FIT):
                top = 1 / (1 + (-Decimal(cut.numerator) / cut.denominator).exp())
            top = f"fitted probability {top:.9f} at the highest validated score {high}"
            findings.append(
                f"target_probability {target} is above the {top}: {NOT_REACHED}"
            )
        else:
            at_lowest = reached[0] == low
            threshold = reached[0]
            if not at_lowest:
                lowest = exact[reached[0]]
                below = max(value for value in exact.values() if value < lowest)
                threshold = threshold_for(goal, line, limit, below, lowest)
    intercept, slope, error = result
    return dict(
        outcome="finding" if findings else "undetermined" if unknown else "pass",
        reasons=findings + unknown,
        model=model,
        species=species,
        scale=d["scale"],
        target_probability=target,
        counts={"correct": len(right), "incorrect": len(wrong)},
        score_range=[low, high],
        intercept=intercept,
        slope=slope,
        slope_standard_error=error,
        threshold_score=threshold,
        target_met_at_lowest_score=at_lowest,
    )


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
