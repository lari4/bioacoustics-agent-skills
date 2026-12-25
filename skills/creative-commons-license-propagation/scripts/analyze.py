"""Report the conditions of Creative Commons licences and their conflicts with a use."""

import json
import re
import sys
from collections import Counter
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
CONDITIONS = ("attribution", "non_commercial", "no_derivatives", "share_alike")
SITE = r"(?:https?:)?//(?:www\.)?creativecommons\.org/"
PAGE = r"(?:/(?P<version>[0-9.]+))?(?:/(?:deed|legalcode)(?:\.[a-z-]+)?)?/?"
URL = re.compile(SITE + r"(?:licenses/(?P<code>[a-z-]+)|publicdomain/zero)" + PAGE)
NAME = re.compile(r"cc(?:0|[ -](?P<code>by(?:-[a-z]+)*))(?:[ -](?P<version>[0-9.]+))?")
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
OPEN = (
    "outbound licence: not declared, so {} of {} records were not checked against one"
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, name):
    ok = value is None or (isinstance(value, str) and value.strip())
    check(ok, f"{name} must be non-empty text, or null")
    return value


def read(value):
    """Return a licence as (name, code, version) and None, or None and what is wrong."""
    if value is None:
        return None, "missing"
    folded = " ".join(value.split()).casefold()
    found = URL.fullmatch(folded) or NAME.fullmatch(folded)
    code, version = (found["code"] or "cc0", found["version"]) if found else ("", "")
    if code in ADAPTER and version in (("1.0",) if code == "cc0" else VERSIONS):
        name = f"CC {code.upper()} {version}".replace("CC CC0", "CC0")
        return (name, code, version), None
    if code in ADAPTER and not version:
        return None, "without a version"
    return None, "not recognized"


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    use, records = d["intended_use"], d["records"]
    check(isinstance(use, dict), "intended_use must be an object")
    flags = [use[key] for key in ("commercial", "modify", "redistribute")]
    ok = all(type(flag) is bool for flag in flags)
    check(ok, "commercial, modify and redistribute must each be true or false")
    commercial, modify, share = flags
    declared = text(use.get("outbound_license"), "outbound_license")
    out, out_problem = read(declared)  # The outbound licence, if it is recognized.
    check(isinstance(records, list) and records, "records must be a non-empty list")
    total, seen, held, nameless, odd = len(records), set(), Counter(), Counter(), {}
    for number, row in enumerate(records, 1):
        where = f"records {number}"
        check(isinstance(row, dict), f"{where} must be an object")
        ident, licence, recordist = row["id"], row["license"], row["recordist"]
        ok = type(ident) is int or (isinstance(ident, str) and ident.strip())
        check(ok, f"{where}: id must be non-empty text or a whole number")
        check(ident not in seen, f"{where}: id {show(ident)} is listed twice")
        seen.add(ident)
        text(recordist, f"{where}: recordist")
        found, problem = read(text(licence, f"{where}: license"))
        if problem:
            odd.setdefault(problem, Counter())[show(licence)] += 1
        else:
            held[found] += 1
            nameless[found] += recordist is None and found[1] != "cc0"
    alike = {code for _, code, _ in held if code.endswith("sa")}  # Share-alike.
    rows = []  # A conflict: the rule, the licence and the number of records.
    unchecked = 0  # Records with a check that needs an outbound licence, and has none.
    for key in sorted(held):
        (name, code, version), parts, count = key, key[1].split("-"), held[key]
        if commercial and "nc" in parts:
            rows.append(("commercial-use", name, count))
        if modify and "nd" in parts and (share or version < "4.0"):
            rows.append(("modified-sharing" if share else "modification", name, count))
        elif modify and share and out:
            cell = ADAPTER[code][COLUMNS.index(out[1])]
            if "sa" in parts and out[1] == code:
                cell = "g" if out[2] >= version else "x"
            if cell != "g":
                rows.append((CELLS[cell], name, count))
        elif modify and share and "sa" in parts and len(alike) == 2:
            rows.append(("mixed-share-alike", name, count))
        elif modify and share and code != "cc0":
            unchecked += count  # Every row of the chart but that of CC0 limits it.
        if share and not modify and "nc" in parts:
            if out and out[1] in COMMERCIAL:
                rows.append(("commercial-collection", name, count))
            elif not out:
                unchecked += count
        if share and nameless[key]:
            rows.append(("missing-recordist", name, nameless[key]))
    reasons = [
        WHY[rule].format(f"{n} of {total} records under {name}", out=out and out[0])
        for rule, name, n in rows
    ]
    for kind in ("missing", "not recognized", "without a version"):
        if strings := odd.get(kind):
            share_of = f"{sum(strings.values())} of {total} records"
            reasons.append(f"licence {kind}: {share_of}: {', '.join(strings)}")
    if declared is None and unchecked:
        reasons.append(OPEN.format(unchecked, total))
    elif share and declared is not None and out_problem:
        reasons.append(f"outbound licence: {show(declared)} is {out_problem}")
    elif share and not modify and out and out[1] == "cc0":
        reasons.append("outbound licence: a collection under CC0 1.0 is in no table")
    tags = {part for _, code, _ in held for part in code.split("-")}
    return {
        "outcome": "finding" if rows else "undetermined" if reasons else "pass",
        "reasons": reasons,
        "license_counts": {key[0]: held[key] for key in sorted(held)},
        "unrecognized_records": total - sum(held.values()),
        "conditions": {c: t in tags for c, t in zip(CONDITIONS, "by nc nd sa".split())},
        "conflicts": [dict(zip(("rule", "license", "records"), row)) for row in rows],
    }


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
