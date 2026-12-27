"""Adjust a complete family of p-values with Holm or Benjamini-Hochberg corrections."""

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


def prob(x):
    check(0 <= num(x) <= 1)
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def compute(d):
    p = [prob(x) for x in seq(d["p"])]
    m, a = d["method"], prob(d["alpha"])
    check(m in ("holm", "bh") and 0 < a < 1)
    n = len(p)
    order = sorted(range(n), key=p.__getitem__)
    out = [1.0] * n
    v = 0 if m == "holm" else 1
    for i in range(n) if m == "holm" else reversed(range(n)):
        j = order[i]
        v = max(v, (n - i) * p[j]) if m == "holm" else min(v, n * p[j] / (i + 1))
        out[j] = min(1, v)
    return dict(adjusted=out, reject=[x <= a for x in out])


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
