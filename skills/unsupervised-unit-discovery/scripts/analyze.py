"""Discover candidate vocal units by deterministic clustering of small embedding sets."""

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


def integer(x):
    check(type(x) is int)
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def vec(x):
    return [num(v) for v in seq(x)]


def compute(d):
    x = [vec(v) for v in seq(d["vectors"])]
    k = integer(d["k"])
    check(1 <= k <= len(set(map(tuple, x))) and len(set(map(len, x))) == 1)
    centers = [x[0]]
    while len(centers) < k:
        centers.append(max(x, key=lambda v: min(math.dist(v, c) for c in centers)))
    old = None
    for step in range(100):
        ids = [min(range(k), key=lambda j: math.dist(v, centers[j])) for v in x]
        check(len(set(ids)) == k)
        if ids == old:
            return dict(assignments=ids, centers=centers, iterations=step + 1)
        old = ids
        centers = [
            list(map(mean, zip(*(v for v, i in zip(x, ids) if i == j))))
            for j in range(k)
        ]
    raise ValueError("No convergence after 100 iterations")


def analyze(d):
    # Malformed input raises ValueError or KeyError and nothing else.
    try:
        if not isinstance(d, dict):
            raise ValueError("Invalid input: check the constraints in SKILL.md")
        return compute(d)
    except (ValueError, KeyError):
        raise
    except Exception:
        raise ValueError("Invalid input: check the constraints in SKILL.md") from None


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
        RecursionError,
    ) as error:
        sys.exit(f"Input error: {error}")
