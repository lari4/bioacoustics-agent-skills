"""Measure first-order transition probabilities within annotated vocal bouts."""

import json
import sys
from collections import Counter
from pathlib import Path


def check(ok):
    if not ok:
        raise ValueError("Invalid input: check the constraints in SKILL.md")


def token(x):
    check(isinstance(x, str) and x.strip())
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def tokens(x):
    return [token(v) for v in seq(x)]


def analyze(d):
    c = {}
    for row in seq(d["bouts"]):
        x = tokens(row)
        for a, b in zip(x, x[1:]):
            c.setdefault(a, Counter())[b] += 1
    return dict(
        transitions=sum(sum(r.values()) for r in c.values()),
        counts=c,
        probabilities={
            a: {b: n / sum(r.values()) for b, n in r.items()} for a, r in c.items()
        },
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
