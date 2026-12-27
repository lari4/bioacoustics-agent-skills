"""Segment bird vocalizations from frame scores with hysteresis and minimum duration."""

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


def prob(x):
    check(0 <= num(x) <= 1)
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def compute(d):
    hop = pos(d["hop"])
    on, off = prob(d["on"]), prob(d["off"])
    check(off < on)
    minimum = pos(d["minimum"])
    scores = [prob(x) for x in seq(d["scores"])]
    start, events = None, []
    for i, v in enumerate(scores + [-1]):
        if start is None and v >= on:
            start = i
        elif start is not None and v < off:
            if (i - start) * hop >= minimum:
                events.append([start * hop, i * hop])
            start = None
    return dict(count=len(events), intervals_s=events)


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
