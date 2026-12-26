"""Compare the declared inputs of an audio model with a registry entry for its exact version."""

import json
import sys
import unicodedata
from functools import partial
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / "references/model-registry.json"
RATE, COUNTS = "model_input_sample_rate_hz", ("channels", "embedding_size")
# The largest value of each contract field that holds a number: Hz, s, two counts.
LARGEST = {RATE: 10**9, "window_s": 10**10, COUNTS[0]: 10**15, COUNTS[1]: 10**15}
FIELDS = (*LARGEST, "label_scheme")
LICENSES = ("code", "weights", "training_data")
CELL = ("value", "source", "checked", "note")  # The keys of a field that are read.
NO_VALUE = ("not stated", "variable")  # Registry values that cannot be compared.
HIDDEN = ("Cc", "Cf")  # The Unicode categories of control and format characters.
VERSIONS_ERROR = "checkpoint_versions must be a non-empty list"
RESAMPLE_NOTE = "resample before the model, and check whether a wrapper already does"
show = partial(json.dumps, ensure_ascii=False)  # A value as it is written in JSON.


def check(ok, message):
    if not ok:
        raise ValueError(message)


def obj(value, name):
    check(isinstance(value, dict), f"{name} must be an object")
    return value


def text(value, name):
    # Blank text holds no character that is printed, other than a space.
    shown = isinstance(value, str) and any(c.isprintable() and c != " " for c in value)
    check(shown, f"{name} must be non-empty text")
    return value


def fold(value):
    """Return text as it is compared; a number as it is.

    Text is compared without case, with single spaces, without control and
    format characters (categories Cc and Cf, such as a zero-width space) and
    in one Unicode form: an accented letter is one code point, or a letter
    and a combining mark. It is decomposed before anything is dropped or
    folded, so that fold(fold(x)) is fold(x).
    """
    if not isinstance(value, str):
        return value
    nfd, kind = partial(unicodedata.normalize, "NFD"), unicodedata.category
    kept = (c for c in nfd(value) if c.isspace() or kind(c) not in HIDDEN)
    return nfd(nfd(" ".join("".join(kept).split())).casefold())


def positive(value, name, most, whole=False):
    """Check a number above 0 and not above most, or such a whole number."""
    kind = "integer" if whole else "number"
    ok = type(value) is int or (not whole and type(value) is float)
    check(ok and 0 < value <= most, f"{name} must be a positive {kind}, at most {most}")
    return value


def stated_value(value, field, name):
    """Check a value by its field: a number for one in LARGEST, text for any other."""
    if field in LARGEST:
        return positive(value, name, LARGEST[field], whole=field in COUNTS)
    return text(value, name)


def cell(group, field, name):
    """Return one field of a registry entry: a value, its source, a date and a note."""
    found = obj(group[field], f"{name}.{field}")
    for key in ("source", "checked"):
        text(found[key], f"{name}.{field}.{key}")
    note = found.get("note")
    check(note is None or isinstance(note, str), f"{name}.{field}.note must be text")
    if fold(found["value"]) not in NO_VALUE:  # A licence is text, like those words.
        stated_value(found["value"], field, f"{name}.{field}.value")
    return {key: found[key] for key in CELL if key in found}


def read_registry(registry):
    """Check every entry, and return each by its name and version as compared."""
    models = obj(registry, "registry")["models"]
    check(isinstance(models, list), "registry.models must be a list")
    entries = {}
    for n, entry in enumerate(models, 1):
        at = f"registry model {n}"
        both = [text(obj(entry, at)[k], f"{at}: {k}") for k in ("name", "version")]
        key = tuple(map(fold, both))
        check(key not in entries, f"the registry holds {' '.join(both)} more than once")
        parts = {}  # The fields of the contract and of the licences, as read.
        for part, fields in (("contract", FIELDS), ("licenses", LICENSES)):
            group = obj(entry[part], f"{at} {part}")
            parts[part] = {f: cell(group, f, f"{at} {part}") for f in fields}
        entries[key] = {**entry, **parts}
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
    name, version = text(model["name"], "model.name"), model.get("version")
    if version is not None:
        text(version, "model.version")
    given = {f: declared[f] for f in FIELDS if declared.get(f) is not None}
    for field, value in given.items():
        stated_value(value, field, f"declared.{field}")
    rate = d.get("recording_sample_rate_hz")
    if rate is not None:
        positive(rate, "recording_sample_rate_hz", LARGEST[RATE])
    versions = d.get("checkpoint_versions")
    ok = versions is None or isinstance(versions, list) and versions
    check(ok, VERSIONS_ERROR)
    distinct = {}  # Each checkpoint version once, as it was first written.
    for item in versions or []:
        distinct.setdefault(fold(text(item, "a checkpoint version")), item)
    registry = d.get("registry")
    if registry is None:
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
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
        listed = ", ".join(map(show, distinct.values()))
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
