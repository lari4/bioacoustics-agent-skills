"""Fit the probability that a detection is correct from its score."""

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

MAX_ITERATIONS, MAX_HALVINGS, TOLERANCE = 100, 30, 1e-10
SPLIT = "every {} detection scores at or below every {} one"
NO_USE = "the score does not predict correctness"
GAP = "not reached within the validated range"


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
    check(isinstance(model["settings"], dict), "model.settings must be an object")
    return {"name": name, "version": version, "settings": model["settings"]}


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
    return sum(y * t - max(t, 0) - math.log1p(math.exp(-abs(t))) for t, y in ts)


def fit(right, wrong):
    """Return intercept, slope and its standard error by Newton steps, or Nones."""
    mean = (sum(right) + sum(wrong)) / (len(right) + len(wrong))
    points = [(x - mean, 1) for x in right] + [(x - mean, 0) for x in wrong]
    a, b, done = 0.0, 0.0, False
    for _ in range(MAX_ITERATIONS):
        # Each row: score less the mean, residual y - p and weight p * (1 - p).
        ps = [(x, y, sigmoid(a + b * x)) for x, y in points]
        rows = [(x, y - p, p * (1 - p)) for x, y, p in ps]
        g0, g1 = sum(r for x, r, w in rows), sum(x * r for x, r, w in rows)
        h00, h01, h11 = (sum(w * x**k for x, r, w in rows) for k in (0, 1, 2))
        det = h00 * h11 - h01 * h01
        # After a step that was small enough, these sums are those of the fit.
        if done or not det > 0:
            break
        da, db = (h11 * g0 - h01 * g1) / det, (h00 * g1 - h01 * g0) / det
        before = log_likelihood(a, b, points)
        for _ in range(MAX_HALVINGS):  # Halve a step that lowers the likelihood.
            if log_likelihood(a + da, b + db, points) >= before:
                break
            da, db = da / 2, db / 2
        a, b = a + da, b + db
        done = max(abs(da) / (1 + abs(a)), abs(db) / (1 + abs(b))) <= TOLERANCE
    ok = done and det > 0
    return (a - b * mean, b, math.sqrt(h00 / det)) if ok else (None,) * 3


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model, species = read_model(d["model"]), text(d["species"], "species")
    check(d["scale"] in ("logit", "confidence"), "scale must be logit or confidence")
    target = number(d["target_probability"], "target_probability")
    check(0 < target < 1, "target_probability must be above 0 and below 1")
    right, wrong = read_validated(d["validated"], d["scale"])
    low, high = min(right + wrong), max(right + wrong)
    findings, unknown, result, threshold, at_lowest = [], [], (None,) * 3, None, None
    if not right or not wrong:
        only = "correct" if right else "incorrect"
        unknown.append(f"every validated detection is {only}: no fit with one outcome")
    if low == high:
        unknown.append(f"every validated score is {low:.6f}: no fit with one score")
    if not unknown and max(wrong) <= min(right):
        unknown.append(f"{SPLIT.format('incorrect', 'correct')}: no finite fit exists")
    elif not unknown and max(right) <= min(wrong):
        findings.append(f"{SPLIT.format('correct', 'incorrect')}: {NO_USE}")
    elif not unknown:
        intercept, slope, error = result = fit(right, wrong)
        # The sign of mean(right) - mean(wrong), from the scores as written.
        sums = [sum(Fraction(str(x)) for x in group) for group in (right, wrong)]
        gap = sums[0] * len(wrong) - sums[1] * len(right)
        if slope is None:
            unknown.append("the fit did not converge, so no threshold can be given")
        elif gap <= 0 or round(slope, 9) <= 0:
            # With equal mean scores of the two outcomes the slope is exactly zero.
            result = (intercept, slope if gap else 0.0, error)
            findings.append(f"slope {result[1]:.6f} is at or below zero: {NO_USE}")
        elif (wanted := (math.log(target / (1 - target)) - intercept) / slope) > high:
            top = f"fitted probability {sigmoid(intercept + slope * high):.6f}"
            top = f"{top} at the highest validated score {high:.6f}: {GAP}"
            findings.append(f"target_probability {target:.6f} is above the {top}")
        else:
            threshold, at_lowest = max(wanted, low), wanted < low
    # Nine decimals; adding 0.0 turns a rounded -0.0 into 0.0.
    fitted = [v if v is None else round(v, 9) + 0.0 for v in (*result, threshold)]
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "model": model,
        "species": species,
        "scale": d["scale"],
        "target_probability": target,
        "counts": {"correct": len(right), "incorrect": len(wrong)},
        "score_range": [low, high],
        **dict(zip(("intercept", "slope", "slope_standard_error"), fitted)),
        "threshold_score": fitted[3],
        "target_met_at_lowest_score": at_lowest,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(analyze(payload), indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, LookupError, AttributeError) as error:
        sys.exit(f"Input error: {error}")
