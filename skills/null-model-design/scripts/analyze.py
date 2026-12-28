"""Generate a seeded null sequence preserving label counts and length within each bout."""

import json
import random
import sys
from collections import Counter
from pathlib import Path


def check(ok):
    if not ok:
        raise ValueError("Invalid input: check the constraints in SKILL.md")


def integer(x):
    # random.Random drops the sign, so -17 would repeat the shuffle of 17.
    check(type(x) is int and x >= 0)
    # It takes an int of any size. The upper limit is a rule of this helper,
    # stated in SKILL.md: a seed beyond the range of a float is refused, as
    # the other helpers refuse any number beyond it.
    try:
        float(x)
    except OverflowError:
        check(False)
    return x


def token(x):
    check(isinstance(x, str) and x.strip())
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def tokens(x):
    return [token(v) for v in seq(x)]


def compute(d):
    rng = random.Random(integer(d["seed"]))
    bouts = [tokens(row) for row in seq(d["bouts"])]
    out = [rng.sample(r, len(r)) for r in bouts]
    check(all(Counter(a) == Counter(b) for a, b in zip(bouts, out)))
    return dict(shuffled=out, variable_bouts=sum(len(set(r)) > 1 for r in bouts))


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
