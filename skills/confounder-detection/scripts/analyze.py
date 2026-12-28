"""Screen for imbalance in a categorical nuisance factor between two groups."""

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


def compute(d):
    g = {}
    # Each row must be an array: an object or a text of two parts would unpack
    # too, into its keys or its characters.
    for group, f in map(seq, seq(d["rows"])):
        g.setdefault(token(group), Counter())[token(f)] += 1
    a, b = g.values()
    tv = (
        sum(
            abs(a[k] / sum(a.values()) - b[k] / sum(b.values()))
            for k in set(a) | set(b)
        )
        / 2
    )
    return dict(total_variation=tv, unsupported=sorted(set(a) ^ set(b)), counts=g)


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
