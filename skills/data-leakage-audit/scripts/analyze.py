"""Find recording, caller, session or content identifiers shared across evaluation splits."""

import json
import sys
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


def tokens(x):
    return [token(v) for v in seq(x)]


def compute(d):
    keys = tokens(d["fields"])
    check("split" not in keys and len(keys) == len(set(keys)))
    groups = {}
    splits = set()
    for row in seq(d["rows"]):
        s = token(row["split"])
        splits.add(s)
        for k in keys:
            groups.setdefault((k, token(row[k])), set()).add(s)
    check(len(splits) >= 2)
    bad = [[k, v, sorted(s)] for (k, v), s in groups.items() if len(s) > 1]
    return dict(collisions=len(bad), shared=bad)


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
