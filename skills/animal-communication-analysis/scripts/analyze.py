"""Compare responses after a focal signal against matched control opportunities."""

import json
import sys
from collections import Counter
from pathlib import Path


def check(ok):
    if not ok:
        raise ValueError("Invalid input: check the constraints in SKILL.md")


def integer(x):
    check(type(x) is int)
    return x


def binary(x):
    check(integer(x) in (0, 1))
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def compute(d):
    c = Counter((binary(a), binary(b)) for a, b in seq(d["pairs"]))
    return dict(
        difference=(c[1, 0] - c[0, 1]) / len(d["pairs"]),
        signal_only=c[1, 0],
        control_only=c[0, 1],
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
