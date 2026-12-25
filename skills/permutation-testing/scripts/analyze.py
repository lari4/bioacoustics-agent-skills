"""Compute an exact two-sided sign-flip p-value for a small paired study."""

import itertools
import json
import math
import sys
from pathlib import Path
from statistics import mean


def check(ok):
    if not ok:
        raise ValueError("Invalid input: check the constraints in SKILL.md")


def num(x):
    check(type(x) in (float, int) and math.isfinite(x))
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def vec(x):
    return [num(v) for v in seq(x)]


def analyze(d):
    x = vec(d["differences"])
    check(len(x) <= 18)
    obs = abs(math.fsum(x))
    hits = 0
    for signs in itertools.product((-1, 1), repeat=len(x)):
        v = abs(math.fsum(a * b for a, b in zip(signs, x)))
        hits += v >= obs or math.isclose(v, obs, rel_tol=1e-12)
    return dict(
        effect=mean(x),
        pairs=len(x),
        hits=hits,
        assignments=2 ** len(x),
        p_two_sided=hits / 2 ** len(x),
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
