"""Check replication sample separation and agreement within a declared numeric tolerance."""

import json
import math
import sys
from pathlib import Path


def check(ok):
    if not ok:
        raise ValueError("Invalid input: check the constraints in SKILL.md")


def num(x):
    check(type(x) in (float, int) and math.isfinite(x))
    return x


def token(x):
    check(isinstance(x, str) and x.strip())
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def tokens(x):
    return [token(v) for v in seq(x)]


def analyze(d):
    a, b = d["original"], d["replication"]
    overlap = set(tokens(a["ids"])) & set(tokens(b["ids"]))
    delta = num(b["effect"]) - num(a["effect"])
    t = num(d["tolerance"])
    check(t >= 0)
    return dict(
        disjoint=not overlap,
        shared=sorted(overlap),
        delta=delta,
        within_tolerance=abs(delta) <= t,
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
