"""Compare the declared inputs of an audio model with its registry entry."""

import json
import math
from functools import partial
import sys
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / "references/model-registry.json"
RATE, COUNTS = "model_input_sample_rate_hz", ("channels", "embedding_size")
FIELDS = (RATE, "window_s", *COUNTS, "label_scheme")
LICENSES = ("code", "weights", "training_data")
NO_VALUE = ("not stated", "variable")  # Registry values that cannot be compared.
VERSIONS = "checkpoint_versions must be a non-empty list"
NOTE = "resample before the model, and check whether a wrapper already does"
show = partial(json.dumps, ensure_ascii=False)  # A value as it is written in JSON.


def check(ok, message):
    if not ok:
        raise ValueError(message)


def obj(value, name):
    check(isinstance(value, dict), f"{name} must be an object")
    return value


def text(value, name):
    check(isinstance(value, str) and value.strip(), f"{name} must be non-empty text")
    return value


def fold(value):
    """Return text without case and with single spaces; a number as it is."""
    return " ".join(value.split()).casefold() if isinstance(value, str) else value


def unstated(value):
    """Say whether a registry value is one of the words that cannot be compared."""
    return fold(value) in NO_VALUE


def contract_value(value, field, name):
    """Check a positive number, a positive whole number or, for other fields, text."""
    if field not in FIELDS[:-1]:
        return text(value, name)
    kind = "integer" if field in COUNTS else "number"
    ok = type(value) is int or (kind == "number" and type(value) is float)
    check(ok and 0 < value < math.inf, f"{name} must be a positive {kind}")
    return value


def cell(group, field, name):
    """Return one field of a registry entry: a value, its source and a date."""
    found = obj(group[field], f"registry {name}.{field}")
    for key in ("source", "checked"):
        text(found[key], f"registry {name}.{field}.{key}")
    if name == "licenses" or not unstated(found["value"]):
        contract_value(found["value"], field, f"registry {name}.{field}.value")
    return found


def look_up(registry, name, version):
    """Return the entry of a model version, or None and why there is none."""
    models = obj(registry, "registry")["models"]
    check(isinstance(models, list), "registry.models must be a list")
    seen = set()  # The name and version of every entry, without case and spacing.
    for n, entry in enumerate(models, 1):
        for key in ("name", "version"):
            text(obj(entry, f"registry model {n}")[key], f"registry model {n}: {key}")
        both = (entry["name"], entry["version"])
        twice = f"the registry holds {' '.join(both)} more than once"
        check(tuple(map(fold, both)) not in seen, twice)
        seen.add(tuple(map(fold, both)))
    held = ", ".join(f"{e['name']} {e['version']}" for e in models) or "no model"
    family = [entry for entry in models if fold(entry["name"]) == fold(name)]
    if not family:
        return None, f"model {show(name)} is not in the registry, which holds: {held}"
    if version is None:
        versions = ", ".join(show(entry["version"]) for entry in family)
        why = f"model.version is not given: {show(name)} names a family"
        return None, f"{why}, and the registry holds its versions {versions}"
    found = [entry for entry in family if fold(entry["version"]) == fold(version)]
    if not found:
        why = f"version {show(version)} of model {show(name)} is not in the registry"
        return None, f"{why}, which holds: {held}"
    return found[0], None


def analyze(d):
    check(isinstance(d, dict), "the input must be a JSON object")
    model, declared = obj(d["model"], "model"), obj(d["declared"], "declared")
    name, version = text(model["name"], "model.name"), model.get("version")
    if version is not None:
        text(version, "model.version")
    given = {f: declared[f] for f in FIELDS if declared.get(f) is not None}
    for field, value in given.items():
        contract_value(value, field, f"declared.{field}")
    rate, versions = d.get("recording_sample_rate_hz"), d.get("checkpoint_versions")
    if rate is not None:
        contract_value(rate, RATE, "recording_sample_rate_hz")
    check(versions is None or isinstance(versions, list) and versions, VERSIONS)
    distinct = {}  # Each checkpoint version once, as it was first written.
    for item in versions or []:
        distinct.setdefault(fold(text(item, "a checkpoint version")), item)
    registry = d.get("registry")
    if registry is None:
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    entry, why = look_up(registry, name, version)
    findings, unknown, mismatches, skipped = [], [], [], []
    licenses, known, note = None, given.get(RATE), None
    if entry is None:
        unknown, skipped = [why], list(FIELDS)
    else:
        terms = obj(entry["licenses"], "registry licenses")
        licenses = {key: cell(terms, key, "licenses") for key in LICENSES}
        contract = obj(entry["contract"], "registry contract")
        for field in FIELDS:
            found = cell(contract, field, "contract")
            stated = found["value"]
            if field == RATE and not unstated(stated):
                known = stated  # The rate the model takes, for the note below.
            if field not in given or unstated(stated):
                why = f"{field} is '{stated}' in the registry entry"
                why = why if field in given else f"declared.{field} is not given"
                unknown.append(f"{why}: not compared")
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
        note = f"{note} rate {show(known)}: {NOTE}"
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "model": {"name": name, "version": version},
        "mismatches": mismatches,
        "skipped": skipped,
        "licenses": licenses,
        "mixed_checkpoints": None if versions is None else len(distinct) > 1,
        "resampling_note": note,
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
