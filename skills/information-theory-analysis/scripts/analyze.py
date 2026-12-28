"""Compute empirical entropy and mutual information in bits for paired categorical observations."""

import json
import math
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


def compute(d):
    # Each row must be an array: an object or a text of two parts would unpack
    # too, into its keys or its characters.
    p = [(token(a), token(b)) for a, b in map(seq, seq(d["pairs"]))]

    def entropy(v):
        return -sum(n / len(p) * math.log2(n / len(p)) for n in Counter(v).values())

    x, y = zip(*p)
    a, b, c = entropy(x), entropy(y), entropy(p)
    return dict(
        hx_bits=a,
        hy_bits=b,
        joint_bits=c,
        mi_bits=a + b - c,
        n=len(p),
        cells=len(set(p)),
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
