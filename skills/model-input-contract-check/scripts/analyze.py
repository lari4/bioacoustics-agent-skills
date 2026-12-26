"""Compare the declared inputs of an audio model with a registry entry for its exact version."""

import json
import sys
import unicodedata
from fractions import Fraction
from functools import partial
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / "references/model-registry.json"
RATE, COUNTS = "model_input_sample_rate_hz", ("channels", "embedding_size")
# The largest value of each contract field that holds a number: Hz, s, two counts.
LARGEST = {RATE: 10**9, "window_s": 10**10, COUNTS[0]: 10**15, COUNTS[1]: 10**15}
FIELDS = (*LARGEST, "label_scheme")
LICENSES = ("code", "weights", "training_data")
NO_VALUE = ("not stated", "variable")  # Registry values that cannot be compared.
LONGEST = 1000  # The characters of a name, a version, a label scheme or a source.
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
RESAMPLE_NOTE = "resample before the model, and check whether a wrapper already does"
show = partial(json.dumps, ensure_ascii=False)  # A value as it is written in JSON.


def check(ok, message):
    if not ok:
        raise ValueError(message)


def obj(value, name):
    check(isinstance(value, dict), f"{name} must be an object")
    return value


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


def fold(value):
    """Return a name as it is matched, which is without case; a number as it is.

    NFD, case folding and NFD again, as the Unicode Standard matches without
    case: fold(fold(x)) is fold(x).
    """
    if not isinstance(value, str):
        return value
    nfd = partial(unicodedata.normalize, "NFD")
    return nfd(nfd(" ".join(value.translate(JOINERS).split())).casefold())


def positive(value, name, most, whole=False):
    """Check a number above 0 and not above most, or such a whole number."""
    kind = "integer" if whole else "number"
    ok = type(value) in (float, int) and not (whole and value % 1)  # 1.0 is whole.
    check(ok and 0 < value <= most, f"{name} must be a positive {kind}, at most {most}")
    return int(value) if whole else value


def stated_value(value, field, name, words=()):
    """Return a value by its field: a number or a name, or a word of a registry."""
    if field in LARGEST and fold(value) not in words:
        return positive(value, name, LARGEST[field], whole=field in COUNTS)
    return form(value, name)


def cell(group, field, name):
    """Return one field of a registry entry: a value, its source, a date and a note."""
    found, at = obj(group[field], f"{name}.{field}"), f"{name}.{field}"
    # The four keys that are read, as they are echoed.
    read = {"value": stated_value(found["value"], field, f"{at}.value", NO_VALUE)}
    for key in ("source", "checked"):
        read[key] = form(found[key], f"{at}.{key}")
    if "note" in found:
        ok = found["note"] is None or isinstance(found["note"], str)
        check(ok, f"{at}.note must be text")
        read["note"] = found["note"]
    return read


def read_registry(registry):
    """Check every entry, and return each by its name and version as compared."""
    models = obj(registry, "registry")["models"]
    check(isinstance(models, list), "registry.models must be a list")
    entries = {}
    for n, entry in enumerate(models, 1):
        at = f"registry model {n}"
        both = [form(obj(entry, at)[k], f"{at}: {k}") for k in ("name", "version")]
        key = tuple(map(fold, both))
        check(key not in entries, f"the registry holds {' '.join(both)} more than once")
        parts = dict(zip(("name", "version"), both))  # The entry as it is read.
        for part, fields in (("contract", FIELDS), ("licenses", LICENSES)):
            group = obj(entry[part], f"{at} {part}")
            parts[part] = {f: cell(group, f, f"{at} {part}") for f in fields}
        entries[key] = parts
    return entries


def look_up(entries, name, version):
    """Return the entry of a model version, or None and why there is none."""
    held = [f"{entry['name']} {entry['version']}" for entry in entries.values()]
    held = ", ".join(held) or "no model"
    wanted = fold(name)
    family = [entry for (model, _), entry in entries.items() if model == wanted]
    if not family:
        return None, f"model {show(name)} is not in the registry, which holds: {held}"
    if version is None:
        versions = ", ".join(show(entry["version"]) for entry in family)
        why = f"model.version is not given: {show(name)} names a family"
        return None, f"{why}, and the registry holds its versions {versions}"
    if (wanted, fold(version)) not in entries:
        why = f"version {show(version)} of model {show(name)} is not in the registry"
        return None, f"{why}, which holds: {held}"
    return entries[wanted, fold(version)], None


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model, declared = obj(d["model"], "model"), obj(d["declared"], "declared")
    name, version = form(model["name"], "model.name"), model.get("version")
    if version is not None:
        version = form(version, "model.version")
    given = {f: declared[f] for f in FIELDS if declared.get(f) is not None}
    for field, value in given.items():
        given[field] = stated_value(value, field, f"declared.{field}")
    rate = d.get("recording_sample_rate_hz")
    if rate is not None:
        positive(rate, "recording_sample_rate_hz", LARGEST[RATE])
    versions = d.get("checkpoint_versions")
    ok = versions is None or isinstance(versions, list) and versions
    check(ok, "checkpoint_versions must be a non-empty list")
    # Each checkpoint version once, in its first spelling by code point.
    forms = [form(item, "a checkpoint version") for item in versions or []]
    distinct = sorted({fold(v): v for v in sorted(forms, reverse=True)}.values())
    registry = d.get("registry")
    if registry is None:
        registry = load(REGISTRY.read_text(encoding="utf-8"))
    entry, not_found = look_up(read_registry(registry), name, version)
    findings, unknown = [], []
    mismatches, skipped = [], []
    licenses = note = None
    known = given.get(RATE)  # The rate the model takes, as far as it is known.
    if entry is None:
        unknown, skipped = [not_found], list(FIELDS)
    else:
        licenses = entry["licenses"]
        for field in FIELDS:
            found = entry["contract"][field]
            stated = found["value"]
            if field == RATE and fold(stated) not in NO_VALUE:
                known = stated  # The registry is the better source for the note.
            if field not in given:
                unknown.append(f"declared.{field} is not given: not compared")
                skipped.append(field)
            elif fold(stated) in NO_VALUE:
                gap = f"{field} is '{stated}' in the registry entry"
                unknown.append(f"{gap}: not compared")
                skipped.append(field)
            elif fold(given[field]) != fold(stated):
                row = {"field": field, "declared": given[field], "registry": stated}
                mismatches.append({**row, "source": found["source"]})
                both = f"declared {show(given[field])}, the registry has {show(stated)}"
                findings.append(f"{field}: {both}")
    if len(distinct) > 1:
        listed = ", ".join(map(show, distinct))
        findings.append(f"checkpoint_versions lists {len(distinct)} versions: {listed}")
    if rate is not None and known is not None and rate != known:
        note = f"recording_sample_rate_hz {show(rate)} differs from the model input"
        note = f"{note} rate {show(known)}: {RESAMPLE_NOTE}"
    return dict(
        outcome="finding" if findings else "undetermined" if unknown else "pass",
        reasons=findings + unknown,
        model={"name": name, "version": version},
        mismatches=mismatches,
        skipped=skipped,
        licenses=licenses,
        mixed_checkpoints=None if versions is None else len(distinct) > 1,
        resampling_note=note,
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
