"""Compare focal signal rates across behavioral contexts with unequal observation time."""

import json
import math
import sys
from collections import Counter
from pathlib import Path


def check(ok):
    if not ok:
        raise ValueError("Invalid input: check the constraints in SKILL.md")


def num(x):
    check(type(x) in (float, int) and math.isfinite(x))
    return x


def pos(x):
    check(num(x) > 0)
    return x


def integer(x):
    check(type(x) is int)
    return x


def token(x):
    check(isinstance(x, str) and x.strip())
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def analyze(d):
    c, t = Counter(), Counter()
    for ctx, n, s in seq(d["rows"]):
        check(integer(n) >= 0)
        c[token(ctx)] += n
        t[ctx] += pos(s)
    return dict(per_minute={k: 60 * c[k] / v for k, v in t.items()}, seconds=t)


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
