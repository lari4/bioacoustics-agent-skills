"""Fit a per-species score threshold for a target probability that a detection is correct."""

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

MAX_ITERATIONS, MAX_HALVINGS, TOLERANCE = 100, 30, 1e-10
# The decimals of the fitted numbers in the output. The slope is judged as it
# is reported, and the target is compared with a fitted probability at the
# same number of decimals.
DECIMALS = 9
SEPARATED = "every {} detection scores at or below every {} one"
NO_USE = "the score does not predict correctness"
NOT_REACHED = "not reached within the validated range"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, name):
    check(isinstance(value, str) and value.strip(), f"{name} must be non-empty text")
    return value


def number(value, name):
    """Return a JSON number as a float; a boolean is not a number."""
    ok = type(value) in (float, int) and abs(value) <= sys.float_info.max
    check(ok, f"{name} must be a finite number")
    return float(value)


def read_model(model):
    check(isinstance(model, dict), "model must be an object")
    name, version = (text(model[key], f"model.{key}") for key in ("name", "version"))
    settings = model["settings"]
    check(isinstance(settings, dict), "model.settings must be an object")
    # The settings are echoed, so they have to be values that JSON can hold.
    # json.loads accepts NaN and Infinity, which are not.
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


def sigmoid(t):
    """Return 1 / (1 + exp(-t)) without overflow."""
    return 1 / (1 + math.exp(-t)) if t >= 0 else math.exp(t) / (1 + math.exp(t))


def log_likelihood(a, b, points):
    """Return the sum of y * t - log(1 + exp(t)), where t = a + b * x."""
    ts = [(a + b * x, y) for x, y in points]
    return math.fsum(y * t - max(t, 0) - math.log1p(math.exp(-abs(t))) for t, y in ts)


def small(step, coefficients):
    """Say whether a step changes each coefficient c by 1e-10 * (1 + |c|) at most."""
    pairs = zip(step, coefficients)
    return all(abs(change) <= TOLERANCE * (1 + abs(c)) for change, c in pairs)


def newton(points):
    """Return intercept, slope and its standard error for (x, y) points, or None.

    Every sum is math.fsum, which rounds the exact sum once, so the result
    does not depend on the order of the detections or on how the Python
    version adds floats. None means that the steps did not converge.
    """
    a, b = 0.0, 0.0
    done = False
    for _ in range(MAX_ITERATIONS):
        # Each row: x, residual y - p and weight p * (1 - p).
        ps = [(x, y, sigmoid(a + b * x)) for x, y in points]
        rows = [(x, y - p, p * (1 - p)) for x, y, p in ps]
        g0 = math.fsum(r for x, r, w in rows)
        g1 = math.fsum(x * r for x, r, w in rows)
        h00 = math.fsum(w for x, r, w in rows)
        h01 = math.fsum(w * x for x, r, w in rows)
        h11 = math.fsum(w * x * x for x, r, w in rows)
        det = h00 * h11 - h01 * h01
        # After a step that was small enough, these sums are those of the fit.
        if done or not det > 0:
            break
        full = da, db = (h11 * g0 - h01 * g1) / det, (h00 * g1 - h01 * g0) / det
        before = log_likelihood(a, b, points)
        for _ in range(MAX_HALVINGS):  # Halve a step that lowers the likelihood.
            if log_likelihood(a + da, b + db, points) >= before:
                break
            da, db = da / 2, db / 2
        if small((da, db), (a, b)):
            # Close to the maximum the log-likelihood no longer tells two steps
            # apart, and halving leaves nothing of the step. Take it in full.
            da, db = full
        a, b = a + da, b + db
        done = small((da, db), (a, b))
    return (a, b, math.sqrt(h00 / det)) if done and det > 0 else None


def fit(right, wrong):
    """Return the sign of the slope, then intercept, slope and standard error.

    Each score is read as the decimal that was written. The sign is that of
    the mean correct score less the mean incorrect one, which is the sign of
    the fitted slope, and it is exact. The three numbers are fractions in the
    unit of the scores, or None when there is no fit.

    The fit is made on standard scores x = (score - mean) / spread, where
    spread is the largest distance of a score from the mean, so x lies from -1
    to 1 whatever the unit and the size of the scores. The fitted slope gets
    the exact sign: it is set to 0 where that sign is 0, and where the
    rounding of the sums has put it on the other side of zero.
    """
    exact = {x: Fraction(str(x)) for x in {*right, *wrong}}
    correct, incorrect = (sum(exact[x] for x in xs) for xs in (right, wrong))
    mean = (correct + incorrect) / (len(right) + len(wrong))
    spread = max(abs(value - mean) for value in exact.values())
    gap = correct * len(wrong) - incorrect * len(right)
    sign = (gap > 0) - (gap < 0)
    x = {score: float((value - mean) / spread) for score, value in exact.items()}
    try:
        fitted = newton([(x[s], 1) for s in right] + [(x[s], 0) for s in wrong])
    except (ArithmeticError, ValueError):  # Coefficients beyond a float.
        fitted = None
    if not fitted or not all(map(math.isfinite, fitted)):
        return sign, None
    a, b, error = map(Fraction, fitted)
    slope = sign * max(sign * b, 0) / spread
    return sign, (a - slope * mean, slope, error / spread)


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model, species = read_model(d["model"]), text(d["species"], "species")
    check(d["scale"] in ("logit", "confidence"), "scale must be logit or confidence")
    target = number(d["target_probability"], "target_probability")
    check(0 < target < 1, "target_probability must be above 0 and below 1")
    right, wrong = read_validated(d["validated"], d["scale"])
    low, high = min(right + wrong), max(right + wrong)
    findings, unknown = [], []
    result = (None,) * 3  # Intercept, slope and standard error of the slope.
    threshold = at_lowest = None
    if not right or not wrong:
        only = "correct" if right else "incorrect"
        unknown.append(f"every validated detection is {only}: no fit with one outcome")
    if low == high:
        unknown.append(f"every validated score is {low:.6f}: no fit with one score")
    if not unknown and max(wrong) <= min(right):
        split = SEPARATED.format("incorrect", "correct")
        unknown.append(f"{split}: no finite fit exists")
    elif not unknown and max(right) <= min(wrong):
        findings.append(f"{SEPARATED.format('correct', 'incorrect')}: {NO_USE}")
    elif not unknown:
        sign, line = fit(right, wrong)
        try:  # Rounded as fractions, so a tie goes to the even digit.
            result = tuple(float(round(v, DECIMALS)) for v in line or ())
        except OverflowError:  # A coefficient beyond a float.
            result = ()
        if not result:
            result = (None,) * 3
            unknown.append("the fit did not converge, so no threshold can be given")
        elif sign <= 0 or result[1] == 0:  # The slope as it is reported.
            findings.append(f"slope {result[1]:.6f} is at or below zero: {NO_USE}")
        else:
            # A validated score reaches the target when the fitted probability
            # there is not below it at the decimals reported.
            intercept, slope, _ = line
            exact = {x: Fraction(str(x)) for x in sorted({*right, *wrong})}
            fitted = {x: sigmoid(float(intercept + slope * exact[x])) for x in exact}
            reached = [x for x in exact if round(target - fitted[x], DECIMALS) <= 0]
            if not reached:
                top = f"fitted probability {fitted[high]:.6f}"
                top = f"{top} at the highest validated score {high:.6f}: {NOT_REACHED}"
                findings.append(f"target_probability {target:.6f} is above the {top}")
            else:
                at_lowest = reached[0] == low
                # The score at which the line reaches the target, rounded. It
                # is the threshold while it lies above every validated score
                # that does not reach the target and not above the lowest one
                # that does, so the rounding does not change which validated
                # detections the threshold selects. Otherwise the threshold
                # is that lowest score, as it was written.
                logit = Fraction(math.log(target / (1 - target)))
                wanted = round((logit - intercept) / slope, DECIMALS)
                under = (exact[x] for x in exact if x < reached[0])
                inside = max(under, default=wanted) < wanted <= exact[reached[0]]
                threshold = float(wanted) if inside else reached[0]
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
    ) as error:
        sys.exit(f"Input error: {error}")
