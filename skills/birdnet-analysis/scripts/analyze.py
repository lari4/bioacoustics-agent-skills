"""Plan BirdNET inference and filter exported detection windows for manual review."""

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


def token(x):
    check(isinstance(x, str) and x.strip())
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def compute(d):
    t = prob(d["threshold"])
    out = []
    for file, a, b, label, p in seq(d["rows"]):
        check(0 <= num(a) < num(b))
        token(file)
        token(label)
        if prob(p) >= t:
            out.append([file, a, b, label, p])
    return dict(retained=len(out), windows=out, reviewed_input=len(d["rows"]))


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
