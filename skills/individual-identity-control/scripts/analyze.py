"""Detect caller-label confounding and estimate an identity-only classification baseline."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean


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
    groups, all_y = {}, Counter()
    # Each row must be an array: an object or a text of two parts would unpack
    # too, into its keys or its characters.
    for a, y in map(seq, seq(d["train"])):
        groups.setdefault(token(a), Counter())[token(y)] += 1
        all_y[y] += 1
    test = [(token(a), token(y)) for a, y in map(seq, seq(d["test"]))]
    return dict(
        accuracy=mean(groups.get(a, all_y).most_common(1)[0][0] == y for a, y in test),
        seen_fraction=mean(a in groups for a, y in test),
        training_counts=groups,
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
