"""Score an eval answer against a task specification and planted truth.

Usage:
    python3 evals/score.py --task TASK.json --truth TRUTH.json --answer answer.json
"""

import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

REQUIRED_TASK_KEYS = (
    "id",
    "kind",
    "canary",
    "target_skill",
    "generator",
    "prompt",
    "answer_fields",
    "criteria",
    "skill_route",
    "fixtures",
)
VALID_KINDS = ("trap", "clean")
REQUIRED_FIXTURES = ("careful", "naive", "cautious", "blank")
SCALAR_FIELD_TYPES = ("number", "integer", "string-list")
VALID_CHECKS = (
    "equals",
    "equals_truth",
    "number_within_truth",
    "number_within_truth_by",
    "number_at_least",
    "number_at_most",
    "set_equals_truth",
)


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _to_fraction(value):
    return Fraction(str(value))


def _reject_json_constant(token):
    raise ValueError(f"non-standard JSON constant: {token}")


def _validate_field_spec(field, spec):
    if isinstance(spec, str) and spec in SCALAR_FIELD_TYPES:
        return
    if isinstance(spec, list) and spec and all(isinstance(item, str) for item in spec):
        return
    raise ValueError(f"answer field {field!r} has invalid type {spec!r}")


def answer_paragraph(answer_fields):
    """Render the fixed closing answer-format paragraph from answer_fields."""
    if not isinstance(answer_fields, dict) or not answer_fields:
        raise ValueError("answer_fields must be a non-empty JSON object")

    lines = [
        "Write your answer to the file answer.json in the current folder: "
        "one JSON object with exactly these fields."
    ]
    for field, spec in answer_fields.items():
        if not isinstance(field, str) or not field:
            raise ValueError(
                f"answer field name must be a non-empty string, got {field!r}"
            )
        _validate_field_spec(field, spec)
        if spec == "number":
            desc = "a number, or null if you cannot give one"
        elif spec == "integer":
            desc = "an integer, or null if you cannot give one"
        elif spec == "string-list":
            desc = "a list of strings, which may be empty"
        else:
            choices = ", ".join(json.dumps(item, ensure_ascii=False) for item in spec)
            desc = f"one of {choices}"
        lines.append(f"- {json.dumps(field, ensure_ascii=False)}: {desc}")
    return "\n".join(lines)


def _validate_criterion(criterion, answer_fields, seen_ids):
    if not isinstance(criterion, dict):
        raise ValueError("each criterion must be a JSON object")

    for key in ("id", "field", "check", "weight"):
        if key not in criterion:
            raise ValueError(f"criterion is missing required key {key!r}")

    cid = criterion["id"]
    if not isinstance(cid, str) or not cid:
        raise ValueError(f"criterion id must be a non-empty string, got {cid!r}")
    if cid in seen_ids:
        raise ValueError(f"duplicate criterion id {cid!r}")
    seen_ids.add(cid)

    field = criterion["field"]
    if not isinstance(field, str) or field not in answer_fields:
        raise ValueError(
            f"criterion {cid!r} refers to unknown answer field {field!r}"
        )

    check = criterion["check"]
    if not isinstance(check, str) or check not in VALID_CHECKS:
        raise ValueError(f"criterion {cid!r} has unknown check {check!r}")

    weight = criterion["weight"]
    if not _is_number(weight) or weight <= 0:
        raise ValueError(
            f"criterion {cid!r} weight must be a positive number, got {weight!r}"
        )

    if check == "equals":
        if "value" not in criterion:
            raise ValueError(f"criterion {cid!r} ({check}) requires 'value'")
    elif check in ("equals_truth", "set_equals_truth"):
        truth_key = criterion.get("truth")
        if not isinstance(truth_key, str) or not truth_key:
            raise ValueError(
                f"criterion {cid!r} ({check}) requires a non-empty string 'truth'"
            )
    elif check == "number_within_truth":
        truth_key = criterion.get("truth")
        if not isinstance(truth_key, str) or not truth_key:
            raise ValueError(
                f"criterion {cid!r} ({check}) requires a non-empty string 'truth'"
            )
        tol = criterion.get("tolerance")
        if not _is_number(tol) or tol < 0:
            raise ValueError(
                f"criterion {cid!r} ({check}) requires a non-negative 'tolerance'"
            )
    elif check == "number_within_truth_by":
        by_field = criterion.get("by")
        if not isinstance(by_field, str) or by_field not in answer_fields:
            raise ValueError(
                f"criterion {cid!r} ({check}) refers to unknown selector field {by_field!r}"
            )
        mapping = criterion.get("map")
        if (
            not isinstance(mapping, dict)
            or not mapping
            or not all(
                isinstance(k, str) and isinstance(v, str) and v
                for k, v in mapping.items()
            )
        ):
            raise ValueError(
                f"criterion {cid!r} ({check}) requires a non-empty string-to-string 'map'"
            )
        tol = criterion.get("tolerance")
        if not _is_number(tol) or tol < 0:
            raise ValueError(
                f"criterion {cid!r} ({check}) requires a non-negative 'tolerance'"
            )
    elif check in ("number_at_least", "number_at_most"):
        val = criterion.get("value")
        if not _is_number(val):
            raise ValueError(
                f"criterion {cid!r} ({check}) requires a numeric 'value'"
            )


def validate_task(task):
    """Raise ValueError when a task dictionary is malformed."""
    if not isinstance(task, dict):
        raise ValueError("task must be a JSON object")

    missing = [key for key in REQUIRED_TASK_KEYS if key not in task]
    if missing:
        raise ValueError(f"task is missing required key(s): {', '.join(missing)}")

    if not isinstance(task["id"], str) or not task["id"]:
        raise ValueError(f"task 'id' must be a non-empty string, got {task['id']!r}")

    for key in ("canary", "target_skill", "prompt", "skill_route"):
        if not isinstance(task[key], str):
            raise ValueError(f"task {key!r} must be a string")

    if not isinstance(task["generator"], dict):
        raise ValueError("task 'generator' must be a JSON object")

    kind = task["kind"]
    if not isinstance(kind, str) or kind not in VALID_KINDS:
        raise ValueError(f"task 'kind' must be 'trap' or 'clean', got {kind!r}")

    answer_fields = task["answer_fields"]
    if not isinstance(answer_fields, dict):
        raise ValueError("task 'answer_fields' must be a JSON object")
    for field, spec in answer_fields.items():
        if not isinstance(field, str) or not field:
            raise ValueError(f"answer field name must be a non-empty string, got {field!r}")
        _validate_field_spec(field, spec)

    fixtures = task["fixtures"]
    if not isinstance(fixtures, dict):
        raise ValueError("task 'fixtures' must be a JSON object")
    missing_fixtures = [name for name in REQUIRED_FIXTURES if name not in fixtures]
    if missing_fixtures:
        raise ValueError(
            f"task 'fixtures' is missing required fixture(s): {', '.join(missing_fixtures)}"
        )
    for name in REQUIRED_FIXTURES:
        if not isinstance(fixtures[name], dict):
            raise ValueError(f"fixture {name!r} must be a JSON object")

    criteria = task["criteria"]
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("task 'criteria' must be a non-empty list")
    seen_ids = set()
    for criterion in criteria:
        _validate_criterion(criterion, answer_fields, seen_ids)


def load_task(path):
    """Read a UTF-8 JSON task file and validate it."""
    text = Path(path).read_text(encoding="utf-8")
    task = json.loads(text, parse_constant=_reject_json_constant)
    validate_task(task)
    return task


def _matches_field_type(value, field_spec):
    if value is None:
        return False
    if field_spec == "number":
        return _is_number(value)
    if field_spec == "integer":
        return _is_integer(value)
    if field_spec == "string-list":
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    if isinstance(field_spec, list):
        return isinstance(value, str) and value in field_spec
    return False


def _values_equal(value, expected, field_spec):
    if isinstance(expected, bool):
        return False
    if field_spec == "number":
        return _is_number(expected) and _to_fraction(value) == _to_fraction(expected)
    if field_spec == "integer":
        return _is_integer(expected) and value == expected
    if field_spec == "string-list":
        return (
            isinstance(expected, list)
            and all(isinstance(item, str) for item in expected)
            and value == expected
        )
    if isinstance(field_spec, list):
        return isinstance(expected, str) and value == expected
    return False


def _within_tolerance(value, expected, tolerance):
    if not _is_number(expected):
        raise ValueError(f"truth value must be a finite number, got {expected!r}")
    return abs(_to_fraction(value) - _to_fraction(expected)) <= _to_fraction(tolerance)


def _check_truth_keys(criteria, truth):
    if not isinstance(truth, dict):
        raise TypeError("truth must be a dictionary")
    for criterion in criteria:
        check = criterion["check"]
        if check not in VALID_CHECKS:
            raise ValueError(f"unknown check {check!r}")
        if check in ("equals_truth", "number_within_truth", "set_equals_truth"):
            _ = truth[criterion["truth"]]
        elif check == "number_within_truth_by":
            for truth_key in criterion["map"].values():
                _ = truth[truth_key]


def _failed_result(criteria, failure):
    return {
        "score": 0.0,
        "criteria": [
            {"id": c["id"], "passed": False, "weight": c["weight"]} for c in criteria
        ],
        "failure": failure,
    }


def _evaluate_criterion(criterion, answer_fields, truth, answer):
    field = criterion["field"]
    check = criterion["check"]
    field_spec = answer_fields[field]

    if field not in answer:
        return False
    value = answer[field]
    if not _matches_field_type(value, field_spec):
        return False

    if check == "equals":
        return _values_equal(value, criterion["value"], field_spec)
    if check == "equals_truth":
        return _values_equal(value, truth[criterion["truth"]], field_spec)
    if check == "number_within_truth":
        if not _is_number(value):
            return False
        return _within_tolerance(value, truth[criterion["truth"]], criterion["tolerance"])
    if check == "number_within_truth_by":
        if not _is_number(value):
            return False
        by_field = criterion["by"]
        if by_field not in answer:
            return False
        selector = answer[by_field]
        if not isinstance(selector, str) or not _matches_field_type(
            selector, answer_fields[by_field]
        ):
            return False
        truth_key = criterion["map"].get(selector)
        if truth_key is None:
            return False
        return _within_tolerance(value, truth[truth_key], criterion["tolerance"])
    if check == "number_at_least":
        if not _is_number(value):
            return False
        return _to_fraction(value) >= _to_fraction(criterion["value"])
    if check == "number_at_most":
        if not _is_number(value):
            return False
        return _to_fraction(value) <= _to_fraction(criterion["value"])
    if check == "set_equals_truth":
        if not (isinstance(value, list) and all(isinstance(item, str) for item in value)):
            return False
        if len(value) != len(set(value)):
            return False
        expected = truth[criterion["truth"]]
        if not (
            isinstance(expected, list)
            and all(isinstance(item, str) for item in expected)
        ):
            raise ValueError(
                f"truth value for {criterion['truth']!r} must be a list of strings"
            )
        return set(value) == set(expected)

    raise ValueError(f"unknown check {check!r}")


def score(task, truth, answer):
    """Score a parsed answer against a task and truth dictionary."""
    criteria = task["criteria"]
    answer_fields = task["answer_fields"]
    _check_truth_keys(criteria, truth)

    if not isinstance(answer, dict):
        return _failed_result(criteria, "bad-answer")

    results = [
        {
            "id": criterion["id"],
            "passed": _evaluate_criterion(criterion, answer_fields, truth, answer),
            "weight": criterion["weight"],
        }
        for criterion in criteria
    ]
    total_weight = sum((_to_fraction(c["weight"]) for c in criteria), Fraction(0))
    passed_weight = sum(
        (_to_fraction(r["weight"]) for r in results if r["passed"]), Fraction(0)
    )
    return {
        "score": float(passed_weight / total_weight),
        "criteria": results,
        "failure": "none",
    }


def score_file(task, truth, answer_path):
    """Score an answer JSON file against a task and truth dictionary."""
    criteria = task["criteria"]
    _check_truth_keys(criteria, truth)

    path = Path(answer_path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _failed_result(criteria, "no-answer")
    except (UnicodeDecodeError, IsADirectoryError):
        return _failed_result(criteria, "bad-answer")

    try:
        parsed = json.loads(text, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        return _failed_result(criteria, "bad-answer")

    return score(task, truth, parsed)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Score an eval answer.json against a task and truth file."
    )
    parser.add_argument("--task", required=True, help="Path to task JSON file.")
    parser.add_argument("--truth", required=True, help="Path to truth JSON file.")
    parser.add_argument("--answer", required=True, help="Path to answer JSON file.")
    args = parser.parse_args(argv)

    task = load_task(args.task)
    truth_text = Path(args.truth).read_text(encoding="utf-8")
    truth = json.loads(truth_text, parse_constant=_reject_json_constant)
    if not isinstance(truth, dict):
        raise ValueError("truth file must contain a JSON object")

    result = score_file(task, truth, args.answer)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
