"""Find records that both chose an analysis setting and tested the result of that choice."""

import json
import sys
import unicodedata
from fractions import Fraction
from functools import partial
from pathlib import Path

LONGEST = 1000
LISTED = 20  # Reasons of one kind that are written out. One line counts the rest.
MOST = 100000  # Records in all steps. Counted before a set is built.
STEPS = 50
WHOLE_HIGH = 10**15
# Both counts are at most MOST, so a share is in 0 to 1 and its float is finite.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
show = partial(json.dumps, ensure_ascii=False)
PAIR_KEYS = ("test", "selection", "shared_count", "test_record_count", "shared_share")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def form(value, what):
    text = unicodedata.normalize("NFC", value) if isinstance(value, str) else ""
    check(0 < len(text) <= LONGEST, f"{what} must be text of 1 to {LONGEST} characters")
    plain = text.isprintable() and text == text.strip() and UNSEEN.isdisjoint(text)
    for at, c in enumerate("" if plain else text, 1):
        inside = ord(c) in SPACES or ord(c) in JOINERS
        ok = 1 < at < len(text) if inside else c.isprintable() and c not in UNSEEN
        where = f"{what}: character {at} of {len(text)}, U+{ord(c):04X},"
        check(ok, f"{where} is no part of a name" + " at an end of it" * inside)
    return text


def apart(names, what):
    looks = {}
    for b in sorted(names):
        look = " ".join(b.translate(JOINERS).split())
        a = looks.setdefault(unicodedata.normalize("NFC", look), b)
        if a != b:
            raise ValueError(f"{what} {a!r} and {b!r} differ only in spaces or joiners")


def fields_of(obj, what):
    check(isinstance(obj, dict), f"{what} must be a JSON object")
    found = {}
    for key, value in obj.items():
        name = form(key, f"{what}: a key")
        check(name not in found, f"{what} holds the key {name!r} twice")
        found[name] = value
    return found


def shown(value):
    return show(value) if isinstance(value, str) else str(value)


def finite(value):
    try:  # A whole number a float cannot hold is ValueError, not OverflowError.
        return value % 1 == 0 or value == value
    except OverflowError:
        return False


def token(value, what):
    if isinstance(value, str):
        return form(value, what)
    ok = type(value) in (int, float) and finite(value)
    check(ok and value % 1 == 0 and 0 <= value <= WHOLE_HIGH, f"{what} must be a name or a whole number from 0 to 1e15")
    return int(value)


def limit_of(found):
    value = found.get("max_shared_share")
    if value is None:
        return None
    ok = type(value) in (int, float) and finite(value) and 0 <= value <= 1
    check(ok, "max_shared_share must be a number from 0 to 1")
    return Fraction(str(value))


def decimals(value):
    return f"{float(value):.6f}"


def cap(lines, kind):
    extra = len(lines) - LISTED
    return lines if extra <= 0 else lines[:LISTED] + [f"{extra} more {kind} are not listed"]


def lengths(steps):
    # Record lengths only. The bound is checked before a record is read or a set built.
    counted, total = [], 0
    for number, step in enumerate(steps, 1):
        cells = fields_of(step, f"step {number}")
        if "records" not in cells:
            raise KeyError("records")
        records = cells["records"]
        if records is None:
            counted.append((cells, None))
            continue
        check(isinstance(records, list), f"step {number}: records must be a list or null")
        check(len(records) > 0, f"step {number}: records must not be an empty list")
        total += len(records)
        check(total <= MOST, f"records must be at most {MOST} in all steps")
        counted.append((cells, records))
    return counted


def once(items, number, kind):
    seen = set()
    for item in items:
        check(item not in seen, f"step {number}: {kind} {shown(item)} is listed twice")
        seen.add(item)


def parse(counted):
    parsed, record_names = [], []
    for number, (cells, records) in enumerate(counted, 1):
        if "name" not in cells:
            raise KeyError("name")
        if "role" not in cells:
            raise KeyError("role")
        name = form(cells["name"], f"step {number}: name")
        role = form(cells["role"], f"step {number}: role")
        check(role in ("selection", "test"), f"step {number}: role must be selection or test")
        if role == "selection":
            check("depends_on" not in cells, f"step {number}: a selection step must not have depends_on")
            deps = []
        else:
            if "depends_on" not in cells:
                raise KeyError("depends_on")
            raw = cells["depends_on"]
            check(isinstance(raw, list), f"step {number}: depends_on must be a list")
            deps = [form(item, f"step {number}: depends_on") for item in raw]
            once(deps, number, "depends_on")
        held = None
        if records is not None:
            held = [token(item, f"step {number}: record {at}") for at, item in enumerate(records, 1)]
            once(held, number, "record")
            record_names.extend(item for item in held if isinstance(item, str))
        parsed.append({"name": name, "role": role, "depends": deps, "records": held})
    return parsed, record_names


def link(parsed, record_names):
    by_name = {}
    for step in parsed:
        check(step["name"] not in by_name, f"step {shown(step['name'])} is used twice")
        by_name[step["name"]] = step
        records = step["records"]
        step["held"] = None if records is None else set(records)
    check(any(step["role"] == "test" for step in parsed), "steps must include a test")
    names = [step["name"] for step in parsed]
    deps = [dep for step in parsed for dep in step["depends"]]
    apart(names + deps, "step")
    apart(record_names, "record")
    for step in parsed:
        if step["role"] != "test":
            continue
        who = shown(step["name"])
        for dep in step["depends"]:
            other = by_name.get(dep)
            check(other is not None, f"step {who}: depends_on names {shown(dep)}, which is not a step")
            check(other["role"] == "selection", f"step {who}: depends_on names {shown(dep)}, which is a test")
    return by_name


def pairs_of(parsed, by_name):
    rows = []
    for step in parsed:
        if step["role"] != "test":
            continue
        test_held = step["held"]
        n = None if test_held is None else len(test_held)
        for dep in step["depends"]:
            other = by_name[dep]["held"]
            if test_held is None or other is None:
                shared, share = None, None
            else:
                shared = len(test_held & other)  # Walks the smaller set, not every pair of records.
                share = Fraction(shared, n)
            rows.append({
                "test": step["name"], "selection": dep, "shared_count": shared,
                "test_record_count": n, "shared_share": share,
            })
    rows.sort(key=lambda row: (row["test"], row["selection"]))
    return rows


def judge(rows, lone, limit):
    findings, unknown = [], []
    for row in rows:
        test, selection = shown(row["test"]), shown(row["selection"])
        share = row["shared_share"]
        if share is None:
            unknown.append(
                f"records of test {test} are not known, so the share with selection {selection} was not computed"
                if row["test_record_count"] is None else
                f"records of selection {selection} are not known, so the share with test {test} was not computed"
            )
        elif limit is not None and share > limit:
            count, total = row["shared_count"], row["test_record_count"]
            findings.append(
                f"test {test} shares {count} of {total} records with selection {selection}, "
                f"share {decimals(share)}, above max_shared_share {decimals(limit)}"
            )
    missing = [f"test {shown(name)} depends on no selection step" for name in lone]
    reasons = cap(findings, "pairs") + cap(unknown, "unknown pairs") + cap(missing, "tests")
    if limit is None:
        reasons.append("max_shared_share is not declared, so the shared share was not judged")
    outcome = "finding" if findings else "undetermined" if reasons else "pass"
    return outcome, reasons


def analyze(d):
    found = fields_of(d, "the input")
    if "steps" not in found:
        raise KeyError("steps")
    steps = found["steps"]
    check(isinstance(steps, list) and 2 <= len(steps) <= STEPS, f"steps must be a list of 2 to {STEPS} objects")
    limit = limit_of(found)
    parsed, record_names = parse(lengths(steps))
    by_name = link(parsed, record_names)
    rows = pairs_of(parsed, by_name)
    lone = sorted(step["name"] for step in parsed if step["role"] == "test" and not step["depends"])
    outcome, reasons = judge(rows, lone, limit)
    for row in rows:
        row["shared_share"] = None if row["shared_share"] is None else float(row["shared_share"])
    record_count = sum(len(step["records"]) for step in parsed if step["records"] is not None)
    return {
        "outcome": outcome, "reasons": reasons, "step_count": len(parsed),
        "test_count": sum(step["role"] == "test" for step in parsed),
        "record_count": record_count,
        "pairs": [{key: row[key] for key in PAIR_KEYS} for row in rows],
    }


def load(text):
    """Return the input from JSON text, with two things refused that json.loads lets by:
    a key that one object holds twice, and a number that a float does not hold, such
    as 1e-400, which it reads as 0, 1e400 as infinity and 0.10000000000000001 as 0.1."""

    def one(pairs):
        check(len(dict(pairs)) == len(pairs), "an object holds one key twice")
        return dict(pairs)

    def num(number):
        x, digits = float(number), number.lower().partition("e")[0].strip("-0.")
        ok = not digits or x * 0 == 0 != x and Fraction(number) == Fraction(str(x))
        check(ok, f"a float does not hold the number {number[:25]}: 15 digits at most")
        return x

    return json.loads(text, object_pairs_hook=one, parse_float=num, parse_constant=num)


# What a file, its JSON or the input can raise: each ends in one line of text.
ERRORS = (OSError, ValueError, TypeError, LookupError, AttributeError, ArithmeticError)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        result = analyze(load(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (*ERRORS, RecursionError) as error:  # JSON nested deeper than Python reads.
        sys.exit(f"Input error: {error}")
