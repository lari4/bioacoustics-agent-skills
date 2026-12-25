"""Audit recording quality before comparing animal calls or selecting field recordings."""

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


def pos(x):
    check(num(x) > 0)
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def vec(x):
    return [num(v) for v in seq(x)]


def analyze(d):
    x = vec(d["samples"])
    check(max(map(abs, x)) <= 1)
    return dict(
        duration_s=len(x) / pos(d["rate"]),
        peak=max(map(abs, x)),
        dc=mean(x),
        rms=math.sqrt(mean(v * v for v in x)),
        near_clip_fraction=mean(abs(v) >= 0.999 for v in x),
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
