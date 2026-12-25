"""Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt."""

import cmath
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


def integer(x):
    check(type(x) is int)
    return x


def seq(x):
    check(isinstance(x, list) and x)
    return x


def vec(x):
    return [num(v) for v in seq(x)]


def analyze(d):
    x, rate = vec(d["samples"]), pos(d["rate"])
    n, h = integer(d["window"]), integer(d["hop"])
    check(4 <= n <= min(len(x), 1024) and 1 <= h <= n)
    check(len(x) * n * n / h <= 4000000)
    rows = []
    for i in range(0, len(x) - n + 1, h):
        frame = x[i : i + n]
        dc = mean(frame)
        y = [
            (v - dc) * (0.5 - 0.5 * math.cos(math.tau * j / (n - 1)))
            for j, v in enumerate(frame)
        ]
        rows.append(
            [
                abs(
                    sum(
                        v * cmath.exp(-1j * math.tau * k * j / n)
                        for j, v in enumerate(y)
                    )
                )
                ** 2
                for k in range(n // 2 + 1)
            ]
        )
    return dict(frames=len(rows), bin_hz=rate / n, hop_s=h / rate, power=rows)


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
