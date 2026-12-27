"""Report the conditions that Creative Commons licences of recordings place on a derived dataset."""

import json
import re
import sys
import unicodedata
from collections import Counter, namedtuple
from fractions import Fraction
from functools import partial
from pathlib import Path

# The versions of the six licences: a later one is the greater text. CC0 has 1.0.
VERSIONS = ("2.0", "2.5", "3.0", "4.0")
# The adapter's licence chart. A row is the licence of a record and a column the
# outbound licence of a modified copy: g allowed, y permitted and not recommended,
# x not allowed. A share-alike row holds for the same or a later version only.
COLUMNS = ("by", "by-nc", "by-nc-nd", "by-nc-sa", "by-nd", "by-sa", "cc0")
ADAPTER = {
    "cc0": "ggggggg",
    "by": "ggggggy",
    "by-nc": "ygggyyy",
    "by-nc-nd": "xxxxxxx",
    "by-nc-sa": "xxxgxxx",
    "by-nd": "xxxxxxx",
    "by-sa": "xxxxxgx",
}
CELLS = {"x": "outbound-not-allowed", "y": "outbound-not-recommended"}
# The collection table: a collection under one of these permits commercial use, and
# material with NC may not go into it. A collection under CC0 is not in the table.
COMMERCIAL = ("by", "by-sa", "by-nd")
# Each condition in the output, with the part of a licence code that sets it.
CONDITIONS = {
    "attribution": "by",
    "non_commercial": "nc",
    "no_derivatives": "nd",
    "share_alike": "sa",
}
# A recognized licence: its name as reported, such as CC BY-NC 4.0, the code of
# its row in the chart and its version.
License = namedtuple("License", "name code version")
PARTS = r"(?:-[a-z]+)*"  # Of a licence code or of a language, after the first.
SITE = r"(?:https?:)?//(?:www\.)?creativecommons\.org/"
PAGE = rf"(?:/(?P<version>[0-9.]+))?(?:/(?:deed|legalcode)(?:\.[a-z]+{PARTS})?)?/?"
URL = re.compile(SITE + r"(?:licenses/(?P<code>[a-z-]+)|publicdomain/zero)" + PAGE)
NAME = re.compile(rf"cc(?:0|[ -](?P<code>by{PARTS}))(?:[ -](?P<version>[0-9.]+))?")
show = partial(json.dumps, ensure_ascii=False)  # A value as it is written in JSON.
WHY = {  # What a conflict says; {} is the share of the records it holds for.
    "commercial-use": "non-commercial: {} may not be used for a commercial purpose",
    "modified-sharing": "no-derivatives: {} may not be shared in modified form",
    "modification": "no-derivatives: {} may not be modified, shared or not",
    "outbound-not-allowed": "outbound licence: {out} may not be used for {}",
    "outbound-not-recommended": "outbound licence: {out} is not recommended for {}",
    "commercial-collection": "non-commercial: {} may not go into a {out} collection",
    "mixed-share-alike": "share-alike: {} and the records under the other share-alike "
    "licence fit no single outbound licence",
    "missing-recordist": "attribution: {} have no recordist to credit",
}
ID_RANGE = "id as a whole number must be from 0 to 1e15"  # Exact in a float.
LONGEST = 1000  # The characters of a name: an id, a recordist, a licence.
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
UNCHECKED = (
    "outbound licence: not declared, so {} of {} records were not checked against one"
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def form(value, what):
    """Return a name in the one form that is compared, counted and written: NFC."""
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
    """Refuse two names of one kind that differ only in joiners or in spaces."""
    looks = {}
    for b in sorted(names):
        look = " ".join(b.translate(JOINERS).split())
        a = looks.setdefault(unicodedata.normalize("NFC", look), b)
        if a != b:
            raise ValueError(f"{what} {a!r} and {b!r} differ only in spaces or joiners")


def optional(value, what):
    return None if value is None else form(value, what)


def read(value):
    """Return a License and None, or None and what is wrong with the value."""
    if value is None:
        return None, "missing"
    # ASCII only: lower case turns a long s into s and a Kelvin sign into k.
    # Read as it looks: without joiners, and each run of spaces as one space.
    folded = " ".join(value.translate(JOINERS).split())
    folded = folded.lower() if folded.isascii() else ""
    found = URL.fullmatch(folded) or NAME.fullmatch(folded)
    code, version = (found["code"] or "cc0", found["version"]) if found else ("", "")
    if code in ADAPTER and version in (("1.0",) if code == "cc0" else VERSIONS):
        name = f"CC {code.upper()} {version}".replace("CC CC0", "CC0")
        return License(name, code, version), None
    if code in ADAPTER and not version:
        return None, "without a version"
    return None, "not recognized"


def read_use(use):
    """Return the three flags of the intended use and its outbound licence."""
    check(isinstance(use, dict), "intended_use must be an object")
    flags = [use[key] for key in ("commercial", "modify", "redistribute")]
    ok = all(type(flag) is bool for flag in flags)
    check(ok, "commercial, modify and redistribute must each be true or false")
    return (*flags, optional(use.get("outbound_license"), "outbound_license"))


def read_records(records):
    """Return three counts of the records.

    The first two are by licence: the records that hold it, and those of them
    that need a name to credit and have no recordist. The third is by what is
    wrong with a licence, and then by that licence, null when there is none.
    """
    check(isinstance(records, list) and records, "records must be a non-empty list")
    seen = set()
    held, nameless, odd = Counter(), Counter(), {}
    for number, row in enumerate(records, 1):
        where = f"records {number}"
        check(isinstance(row, dict), f"{where} must be an object")
        ident, recordist = row["id"], optional(row["recordist"], f"{where}: recordist")
        if type(ident) in (float, int):  # 7.0 is the whole number 7.
            check(ident % 1 == 0 <= ident <= 10**15, f"{where}: {ID_RANGE}")
            ident = int(ident)
        else:
            ident = form(ident, f"{where}: id")
        check(ident not in seen, f"{where}: id {show(ident)} is listed twice")
        seen.add(ident)
        licence = optional(row["license"], f"{where}: license")
        found, problem = read(licence)
        if problem:
            odd.setdefault(problem, Counter())[licence] += 1
            continue
        held[found] += 1
        if recordist is None and found.code != "cc0":
            nameless[found] += 1
    apart((ident for ident in seen if isinstance(ident, str)), "id")
    return held, nameless, odd


def conflicts(held, nameless, commercial, modify, share, out):
    """Return the conflicts with a use, and how many records went unchecked.

    A conflict is a rule, the name of a licence and the number of its records.
    A record is unchecked when a check of it needs an outbound licence and out,
    the recognized outbound licence, is None.
    """
    alike = {licence.code for licence in held if licence.code.endswith("sa")}
    rows = []
    unchecked = 0
    for licence in sorted(held):
        name, code, version = licence
        parts = code.split("-")
        count = held[licence]
        if commercial and "nc" in parts:
            rows.append(("commercial-use", name, count))
        if modify and "nd" in parts and (share or version < "4.0"):
            rows.append(("modified-sharing" if share else "modification", name, count))
        elif modify and share and out:
            cell = ADAPTER[code][COLUMNS.index(out.code)]
            if "sa" in parts and out.code == code:
                cell = "g" if out.version >= version else "x"
            if cell != "g":
                rows.append((CELLS[cell], name, count))
        elif modify and share and "sa" in parts and len(alike) == 2:
            rows.append(("mixed-share-alike", name, count))
        elif modify and share and code != "cc0":
            unchecked += count  # Every row of the chart but that of CC0 limits it.
        if share and not modify and "nc" in parts:
            if out and out.code in COMMERCIAL:
                rows.append(("commercial-collection", name, count))
            elif not out:
                unchecked += count
        if share and nameless[licence]:
            rows.append(("missing-recordist", name, nameless[licence]))
    return rows, unchecked


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    use, records = d["intended_use"], d["records"]
    commercial, modify, share, declared = read_use(use)
    out, out_problem = read(declared)  # The outbound licence, if it is recognized.
    held, nameless, odd = read_records(records)
    total = len(records)
    rows, unchecked = conflicts(held, nameless, commercial, modify, share, out)
    reasons = [
        WHY[rule].format(f"{n} of {total} records under {name}", out=out and out.name)
        for rule, name, n in rows
    ]
    # What is wrong, then each licence, by code points before it is put in quotes.
    for kind, strings in sorted(odd.items()):
        share_of = f"{sum(strings.values())} of {total} records"
        written = ", ".join(map(show, sorted(strings, key=str)))
        reasons.append(f"licence {kind}: {share_of}: {written}")
    if declared is None and unchecked:
        reasons.append(UNCHECKED.format(unchecked, total))
    elif share and declared is not None and out_problem:
        reasons.append(f"outbound licence: {show(declared)} is {out_problem}")
    elif share and not modify and out and out.code == "cc0":
        reasons.append("outbound licence: a collection under CC0 1.0 is in no table")
    tags = {part for licence in held for part in licence.code.split("-")}
    return dict(
        outcome="finding" if rows else "undetermined" if reasons else "pass",
        reasons=reasons,
        license_counts={licence.name: held[licence] for licence in sorted(held)},
        unrecognized_records=total - sum(held.values()),
        conditions={key: tag in tags for key, tag in CONDITIONS.items()},
        conflicts=[dict(zip(("rule", "license", "records"), row)) for row in rows],
    )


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
