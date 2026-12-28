"""Distinguish imprecise negative findings from intervals confined to a negligible effect region."""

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


def pos(x):
    check(num(x) > 0)
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def vec(x):
    return [num(v) for v in seq(x)]


def compute(d):
    a, b = vec(d["interval"])
    m = pos(d["bound"])
    check(a <= num(d["estimate"]) <= b)
    return dict(
        inside_region=-m < a and b < m,
        negative_possible=a <= -m,
        positive_possible=b >= m,
        includes_zero=a <= 0 <= b,
    )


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
