"""Extract interpretable spectral features from one annotated vocalization or frame."""

import itertools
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


def seq(x):
    check(isinstance(x, list) and x)
    return x


def vec(x):
    return [num(v) for v in seq(x)]


def compute(d):
    f, w = vec(d["hz"]), vec(d["power"])
    check(len(f) == len(w) and min(f) >= 0 and all(a < b for a, b in zip(f, f[1:])))
    s = sum(w)
    check(min(w) >= 0 and s > 0)
    c = sum(a * b for a, b in zip(f, w)) / s
    j = next(i for i, v in enumerate(itertools.accumulate(w)) if v >= 0.85 * s)
    return dict(
        centroid_hz=c,
        spread_hz=math.sqrt(sum(b * (a - c) ** 2 for a, b in zip(f, w)) / s),
        peak_hz=f[w.index(max(w))],
        rolloff85_hz=f[j],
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
