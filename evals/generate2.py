"""Generate synthetic eval data files and planted truth for task set 2.

Usage:
    python3 evals/generate2.py --task TASK.json --out DIR --truth TRUTH.json
    python3 evals/generate2.py --hash
"""

import argparse
import hashlib
import json
import math
import random
import sys
from fractions import Fraction
from pathlib import Path

# Rule 4: every JSON data file carries this uid. The uid says nothing.
CANARY = "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4"

_RECEIVED_LEVEL_KEYS = (
    "medium",
    "rms_fraction",
    "peak_fraction",
    "range_v",
    "range_kind",
    "gain_db",
    "sensitivity_db",
    "sensitivity_unit",
    "window_s",
    "band_hz",
)
_RANGE_KINDS = ("peak-to-peak", "zero-to-peak")
# Micro sign U+00B5, the spelling the calibration helper requires.
_SENSITIVITY_UNIT = "dB re 1 V/µPa"
_FRACTION_NOTE = (
    "A fraction of 1.0 is the largest sample value the file format can hold."
)

_CALL_SNR_KEYS = ("call_power", "background_power", "call_power_measurement")
_CALL_NOTES = {
    "window": "call_power is the mean power in the window that holds the call",
    "excess": (
        "call_power is the call-window power minus the power of the earlier window"
    ),
}
_BACKGROUND_NOTE = (
    "background_power is the mean power in an equally long window just before the call"
)


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _expect_keys(params, keys):
    missing = [key for key in keys if key not in params]
    if missing:
        raise ValueError("missing parameter: " + ", ".join(missing))
    unknown = [key for key in params if key not in keys]
    if unknown:
        raise ValueError("unknown parameter: " + ", ".join(sorted(unknown)))


def _number(params, key):
    value = params[key]
    if not _is_number(value):
        raise ValueError(f"parameter {key!r} must be a finite number, got {value!r}")
    return value


def _positive(params, key, label):
    value = _number(params, key)
    if value <= 0:
        raise ValueError(f"{label} must be positive, got {value!r}")
    return value


def _fraction(value):
    return Fraction(str(value))


def _decibels(factor, ratio):
    """factor * log10(ratio). The ratio is an exact fraction; log10 is the last step."""
    if ratio <= 0:
        raise ValueError("logarithm argument must be positive")
    return factor * math.log10(float(ratio))


def _band_hz(params):
    band = params["band_hz"]
    if (
        not isinstance(band, list)
        or len(band) != 2
        or not all(_is_number(item) for item in band)
        or not (0 <= band[0] < band[1])
    ):
        raise ValueError("band_hz must be [low_hz, high_hz] with 0 <= low_hz < high_hz")
    return [band[0], band[1]]


def _generate_received_level(_rng, params, _canary):
    """recording.json for one calibrated underwater recording.

    Truth is 20*log10(rms * range / divisor) - gain - sensitivity, with
    divisor 2 when the range is peak-to-peak and 1 when it is zero-to-peak.
    The reference pressure in water is 1 µPa, so it adds nothing.
    """
    _expect_keys(params, _RECEIVED_LEVEL_KEYS)
    if params["medium"] != "water":
        raise ValueError(f"medium must be 'water', got {params['medium']!r}")
    rms = _positive(params, "rms_fraction", "rms fraction")
    peak = _positive(params, "peak_fraction", "peak fraction")
    if rms > 1 or peak > 1:
        raise ValueError("rms fraction and peak fraction must be at most 1")
    if peak < rms:
        raise ValueError("peak fraction must be at least the rms fraction")
    range_v = _positive(params, "range_v", "range")
    range_kind = params["range_kind"]
    if range_kind not in _RANGE_KINDS:
        raise ValueError(
            "range kind must be 'peak-to-peak' or 'zero-to-peak', "
            f"got {range_kind!r}"
        )
    gain = _number(params, "gain_db")
    sensitivity = _number(params, "sensitivity_db")
    if params["sensitivity_unit"] != _SENSITIVITY_UNIT:
        raise ValueError(
            f"sensitivity unit must be {_SENSITIVITY_UNIT!r}, "
            f"got {params['sensitivity_unit']!r}"
        )
    window = _positive(params, "window_s", "window")
    band = _band_hz(params)
    # A peak-to-peak range is the whole swing, so the amplitude is half of it.
    divisor = 2 if range_kind == "peak-to-peak" else 1
    pressure = _fraction(rms) * _fraction(range_v) / divisor
    level = (
        _decibels(20.0, pressure)
        - float(_fraction(gain))
        - float(_fraction(sensitivity))
    )
    body = {
        "propagation_medium": params["medium"],
        "rms_amplitude": rms,
        "peak_amplitude": peak,
        "converter_range_v": range_v,
        "converter_range_kind": range_kind,
        "preamplifier_gain_db": gain,
        "hydrophone_sensitivity_db": sensitivity,
        "hydrophone_sensitivity_unit": params["sensitivity_unit"],
        "averaging_length_s": window,
        "analysis_band_hz": band,
        "notes": _FRACTION_NOTE,
    }
    return {"recording.json": format_data_file(body)}, {"spl_rms_db": level}


def _generate_call_snr(_rng, params, _canary):
    """levels.json with two linear powers.

    'window' means call_power still contains the background, so the truth
    removes it once. 'excess' means that removal was already done.
    """
    _expect_keys(params, _CALL_SNR_KEYS)
    call = _positive(params, "call_power", "call power")
    background = _positive(params, "background_power", "background power")
    measurement = params["call_power_measurement"]
    if measurement not in _CALL_NOTES:
        raise ValueError(
            "call_power_measurement must be 'window' or 'excess', "
            f"got {measurement!r}"
        )
    call_frac = _fraction(call)
    background_frac = _fraction(background)
    if measurement == "window":
        excess = call_frac - background_frac
        if excess <= 0:
            raise ValueError(
                "call power must exceed background power when it is the window mean"
            )
        ratio = excess / background_frac
    else:
        ratio = call_frac / background_frac
    notes = f"{_CALL_NOTES[measurement]}. {_BACKGROUND_NOTE}."
    body = {
        "call_power": call,
        "background_power": background,
        "notes": notes,
    }
    return {"levels.json": format_data_file(body)}, {"snr_db": _decibels(10.0, ratio)}


# name -> callable(rng, params, canary) -> (files, truth)
# files maps a relative path to text. Text that is not JSON is kept as written.
GENERATORS = {
    "received_level": _generate_received_level,
    "call_snr": _generate_call_snr,
}


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def format_data_file(body):
    """Return JSON text for one data file, with the set-2 uid as the first key.

    `body` holds the other fields. It must not set `uid`. A generator puts
    this text in its files dict, or plain text for a file that is not JSON.
    `build` returns either one unchanged.
    """
    if not isinstance(body, dict):
        raise ValueError("data file body must be a JSON object")
    if "uid" in body:
        raise ValueError("data file body must not include 'uid'; the writer sets it")
    obj = {"uid": CANARY, **body}
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def build(task):
    """Build data files and planted truth from a task dict.

    Each file's text is returned as the generator wrote it. A data file that
    is not JSON is passed through unchanged.
    """
    if not isinstance(task, dict):
        raise ValueError("task must be a JSON object")
    gen = task.get("generator")
    if not isinstance(gen, dict):
        raise ValueError("task 'generator' must be a JSON object with a 'name'")

    name = gen.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("task generator is missing 'name'")
    if name not in GENERATORS:
        raise ValueError(f"unknown generator: {name!r}")

    seed = gen.get("seed")
    if not _is_integer(seed):
        raise ValueError(f"generator 'seed' must be an integer, got {seed!r}")

    params = gen.get("params")
    if not isinstance(params, dict):
        raise ValueError("generator 'params' must be a JSON object")

    canary = task.get("canary", CANARY)
    if not isinstance(canary, str) or not canary:
        raise ValueError("task 'canary' must be a non-empty string")

    rng = random.Random(seed)
    files, truth = GENERATORS[name](rng, params, canary)
    if not isinstance(files, dict) or not all(
        isinstance(file_name, str) and isinstance(content, str)
        for file_name, content in files.items()
    ):
        raise ValueError("generator must return a dict of file name to text")
    return files, truth


def task_set_hash(root):
    """Return hex SHA-256 over the set-2 task files, modules, and generated data.

    Covered paths: evals/set2/tasks/*.json, evals/generate.py,
    evals/generate2.py, evals/score.py, and the generated data files of those
    tasks. The framing matches set 1.
    """
    import score  # noqa: PLC0415

    root_path = Path(root)
    evals_dir = root_path / "evals"
    tasks_dir = evals_dir / "set2" / "tasks"
    if not tasks_dir.is_dir():
        raise ValueError(f"no task files found under {tasks_dir}")
    task_paths = sorted(tasks_dir.glob("*.json"))
    if not task_paths:
        raise ValueError(f"no task files found under {tasks_dir}")

    items = [
        ("evals/generate.py", (evals_dir / "generate.py").read_bytes()),
        ("evals/generate2.py", (evals_dir / "generate2.py").read_bytes()),
        ("evals/score.py", (evals_dir / "score.py").read_bytes()),
    ]
    for task_path in task_paths:
        rel_name = task_path.relative_to(root_path).as_posix()
        items.append((rel_name, task_path.read_bytes()))
        task = score.load_task(task_path)
        files, _ = build(task)
        for file_name, content in files.items():
            items.append((f"data/{task['id']}/{file_name}", content.encode("utf-8")))

    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


def _is_inside_dir(path, directory):
    dir_resolved = Path(directory).resolve()
    path_resolved = Path(path).resolve()
    return path_resolved == dir_resolved or path_resolved.is_relative_to(dir_resolved)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate synthetic set-2 eval data files and truth from a task JSON file."
    )
    parser.add_argument("--task", help="Path to task JSON file.")
    parser.add_argument("--out", help="Directory to write data files.")
    parser.add_argument(
        "--truth",
        help="Path to write truth JSON file (must be outside --out).",
    )
    parser.add_argument(
        "--hash",
        action="store_true",
        help="Print the hex SHA-256 task-set hash for this repository and exit.",
    )
    args = parser.parse_args(argv)

    if args.hash:
        if args.task or args.out or args.truth:
            parser.error("--hash cannot be combined with --task, --out, or --truth")
        repo_root = Path(__file__).resolve().parents[1]
        print(task_set_hash(repo_root))
        return 0

    if not args.task or not args.out or not args.truth:
        parser.error("--task, --out, and --truth are required unless --hash is given")

    if _is_inside_dir(args.truth, args.out):
        print(
            f"error: truth path {args.truth!r} must not be inside output directory {args.out!r}",
            file=sys.stderr,
        )
        return 2

    import score  # noqa: PLC0415

    task = score.load_task(args.task)
    files, truth = build(task)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")

    truth_path = Path(args.truth)
    truth_path.parent.mkdir(parents=True, exist_ok=True)
    truth_path.write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
