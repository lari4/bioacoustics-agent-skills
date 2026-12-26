"""Report the conditions that Creative Commons licences of recordings place on a derived dataset."""

import json
import re
import sys
import unicodedata
from collections import Counter, namedtuple
from functools import partial
from pathlib import Path

VERSIONS = ("2.0", "2.5", "3.0", "4.0")  # Of the six licences; CC0 has 1.0 only.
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
# The parts of a licence code or of a language after the first. The *+ gives
# nothing back: a long text that is no licence would cost up to 100 bytes a
# character while the group is tried again with one part less each time.
PARTS = r"(?:-[a-z]+)*+"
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
ID_ERROR = "id must be non-empty text or a whole number from 0 to 1e15"
UNCHECKED = (
    "outbound licence: not declared, so {} of {} records were not checked against one"
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def visible(value):
    """Say whether a value is text with a printable character other than a space."""
    return isinstance(value, str) and any(c.isprintable() and c != " " for c in value)


def optional_text(value, name):
    check(value is None or visible(value), f"{name} must be non-empty text, or null")
    return value


def read(value):
    """Return a License and None, or None and what is wrong with the value."""
    if value is None:
        return None, "missing"
    # Each run of white space is one space. The letters of a licence are
    # ASCII: a long s or a Kelvin sign that lower case turns into s or k is not.
    spaced = " ".join(value.split())
    folded = spaced.lower() if spaced.isascii() else ""
    found = URL.fullmatch(folded) or NAME.fullmatch(folded)
    code, version = (found["code"] or "cc0", found["version"]) if found else ("", "")
    if code in ADAPTER and version in (("1.0",) if code == "cc0" else VERSIONS):
        name = f"CC {code.upper()} {version}".replace("CC CC0", "CC0")
        return License(name, code, version), None
    if code in ADAPTER and not version:
        return None, "without a version"
    return None, "not recognized"


def later(version, than):
    """Say whether a version of the six licences is the other one or a later one."""
    return VERSIONS.index(version) >= VERSIONS.index(than)


def read_use(use):
    """Return the three flags of the intended use and its outbound licence."""
    check(isinstance(use, dict), "intended_use must be an object")
    flags = [use[key] for key in ("commercial", "modify", "redistribute")]
    ok = all(type(flag) is bool for flag in flags)
    check(ok, "commercial, modify and redistribute must each be true or false")
    return (*flags, optional_text(use.get("outbound_license"), "outbound_license"))


def read_records(records):
    """Return three counts of the records.

    The first two are by licence: the records that hold it, and those of them
    that need a name to credit and have no recordist. The third is by what is
    wrong with a licence, and then by the licence as it was written.
    """
    check(isinstance(records, list) and records, "records must be a non-empty list")
    seen = set()
    held, nameless, odd = Counter(), Counter(), {}
    for number, row in enumerate(records, 1):
        where = f"records {number}"
        check(isinstance(row, dict), f"{where} must be an object")
        ident, licence, recordist = row["id"], row["license"], row["recordist"]
        whole = type(ident) is int and 0 <= ident <= 10**15  # Exact in a float.
        check(whole or visible(ident), f"{where}: {ID_ERROR}")
        # Two spellings that Unicode defines as the same text are one id.
        same = ident if whole else unicodedata.normalize("NFC", ident)
        check(same not in seen, f"{where}: id {show(ident)} is listed twice")
        seen.add(same)
        optional_text(recordist, f"{where}: recordist")
        found, problem = read(optional_text(licence, f"{where}: license"))
        if problem:
            odd.setdefault(problem, Counter())[show(licence)] += 1
            continue
        held[found] += 1
        if recordist is None and found.code != "cc0":
            nameless[found] += 1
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
        if modify and "nd" in parts and (share or not later(version, "4.0")):
            rows.append(("modified-sharing" if share else "modification", name, count))
        elif modify and share and out:
            cell = ADAPTER[code][COLUMNS.index(out.code)]
            if "sa" in parts and out.code == code:
                cell = "g" if later(out.version, version) else "x"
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
    for kind in ("missing", "not recognized", "without a version"):
        if strings := odd.get(kind):
            share_of = f"{sum(strings.values())} of {total} records"
            reasons.append(f"licence {kind}: {share_of}: {', '.join(sorted(strings))}")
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
        RecursionError,  # JSON nested deeper than Python reads.
    ) as error:
        sys.exit(f"Input error: {error}")
