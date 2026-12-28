"""Trace manuscript claims to evidence and flag unsupported causal or semantic language."""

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
    available = set(tokens(d["evidence_ids"]))
    rules = {
        "descriptive": set(),
        "association": {"confounders"},
        "causal": {"confounders", "identification"},
        "semantic": {"receiver", "alternatives"},
    }
    issues, seen = {}, set()
    for row in seq(d["claims"]):
        key = token(row["id"])
        check(key not in seen)
        seen.add(key)
        token(row["text"])
        refs, tags = row["evidence"], row["checks"]
        check(isinstance(refs, list) and isinstance(tags, list))
        missing = (rules[row["kind"]] | {"uncertainty"}) - set(map(token, tags))
        unknown = set(map(token, refs)) - available
        if missing or unknown or not refs:
            issues[key] = dict(
                missing_checks=sorted(missing),
                unknown=sorted(unknown),
                no_evidence=not refs,
            )
    return dict(flagged=len(issues), issues=issues)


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
