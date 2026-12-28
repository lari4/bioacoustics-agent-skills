"""Test generalization to unseen call combinations using paired predictions from competing models."""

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


def token(x):
    check(isinstance(x, str) and x.strip())
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def compute(d):
    # Each row must be an array: an object or a text of two parts would unpack
    # too, into its keys or its characters.
    seen = {(token(a), token(b)) for a, b in map(seq, seq(d["train"]))}
    left, right = map(set, zip(*seen))
    gains = []
    for a, b, y, p, q in map(seq, seq(d["test"])):
        check(a in left and b in right and (a, b) not in seen)
        gains.append(abs(num(y) - num(q)) - abs(y - num(p)))
    return dict(mae_gain=mean(gains), n=len(gains))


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
