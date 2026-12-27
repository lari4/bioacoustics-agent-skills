"""Hostile input for the 27 helpers written before template 2.

docs/skill-contract.md, "Malformed input": nothing but ValueError or KeyError
may leave analyze, whatever the JSON holds. For each hostile input below, the
command prints "Input error: ..." and exits non-zero, with no traceback.

The inputs are: JSON nested deeper than the recursion limit, a wrong type in
every field of the worked example in turn (number, text, list, object, null,
boolean), numbers that overflow a float, NaN and Infinity, an empty object
and an empty list. analyze also gets a wrong type in every element of every
array of the worked example, and in place of a row an object and a text that
hold as many keys or characters as the row has values.
"""

import copy
import json
import random
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"

# The skills written before template 2. The set is fixed: a new skill does not
# belong here, and one that moves to template 2 stays, because the rule holds
# for both templates.
OLDER = (
    "bioacoustic-analysis",
    "bird-vocalization-segmentation",
    "spectrogram-analysis",
    "acoustic-feature-extraction",
    "birdnet-analysis",
    "perch-embeddings",
    "soundscape-analysis",
    "acoustic-noise-control",
    "animal-communication-analysis",
    "vocal-repertoire-discovery",
    "unsupervised-unit-discovery",
    "sequence-grammar-analysis",
    "turn-taking-analysis",
    "information-theory-analysis",
    "context-signal-association",
    "individual-identity-control",
    "cross-species-comparison",
    "compositionality-testing",
    "hypothesis-falsification",
    "null-model-design",
    "permutation-testing",
    "data-leakage-audit",
    "confounder-detection",
    "multiple-testing-control",
    "independent-replication",
    "negative-result-reporting",
    "scientific-claim-audit",
)

# Deeper than json.loads walks on both versions in CI: about 1000 levels on
# 3.11 and about 10000 on 3.13. The same depth is used in test_input_checks.py.
DEPTH = 100000
MARK = "___HOSTILE_VALUE___"

# One stand-in for each JSON kind. A boolean is not a number: type(True) is
# bool, so it is a different kind from int and float.
KINDS = {
    "number": 1,
    "text": "x",
    "list": [1],
    "object": {"k": 1},
    "null": None,
    "boolean": True,
}


def nest(depth, wrap, inner):
    for _ in range(depth):
        inner = wrap(inner)
    return inner


# Built once. analyze() must not mutate them: a hostile value fails its type
# check before any helper writes into the input.
DEEP_LIST = nest(DEPTH - 1, lambda inner: [inner], [])
DEEP_OBJECT = nest(DEPTH, lambda inner: {"a": inner}, None)
DEEP_LIST_TEXT = "[" * DEPTH + "]" * DEPTH
DEEP_OBJECT_TEXT = '{"a":' * DEPTH + "null" + "}" * DEPTH
HUGE = 10**400
HUGE_TEXT = "1" + "0" * 400


def kind_of(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "text"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    raise AssertionError(type(value))


def show(path):
    text = ""
    for key in path:
        text += f"[{key}]" if isinstance(key, int) else f".{key}"
    return text or "<root>"


def fields(value, path=()):
    """Yield (path, value) for every object field, including nested ones."""
    if isinstance(value, dict):
        for key, child in value.items():
            yield path + (key,), child
            yield from fields(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from fields(child, path + (index,))


def elements(value, path=()):
    """Yield (path, value) for every array element, including nested ones."""
    if isinstance(value, dict):
        for key, child in value.items():
            yield from elements(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield path + (index,), child
            yield from elements(child, path + (index,))


def stand_ins(value):
    """Yield (label, wrong value) for one array element.

    Python unpacks an object into its keys and a text into its characters, so
    a row gets one of each with as many parts as it has values: a helper that
    unpacks a row without a check reads those parts as labels.
    """
    for name, replacement in KINDS.items():
        if name != kind_of(value):
            yield name, replacement
    if isinstance(value, list):
        letters = "abcdefghij"[: len(value)]
        yield "an object of the same length", {letter: 1 for letter in letters}
        yield "a text of the same length", letters
    yield "a deep list", DEEP_LIST
    yield "a deep object", DEEP_OBJECT


def numbers(value, path=()):
    """Yield the path of every number that is not a boolean."""
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        yield path
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from numbers(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from numbers(child, path + (index,))


def assign(root, path, value):
    node = root
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return root


def replaced(example, path, value):
    return assign(copy.deepcopy(example), path, value)


def splice(example, path, literal):
    """Return the worked example as JSON text with one field set to literal.

    literal is raw JSON, so a token such as 1e400 or NaN can stand where
    json.dumps would write a different token.
    """
    text = json.dumps(replaced(example, path, MARK))
    quoted = json.dumps(MARK)
    if text.count(quoted) != 1:
        raise AssertionError(f"marker count for {path}: {text.count(quoted)}")
    return text.replace(quoted, literal, 1)


def hostile_cases(example):
    """Yield (label, python value, JSON text) for one worked example."""
    whole = [
        ("empty object", {}, "{}"),
        ("empty list", [], "[]"),
        ("NaN", float("nan"), "NaN"),
        ("Infinity", float("inf"), "Infinity"),
        ("-Infinity", float("-inf"), "-Infinity"),
        # json.loads reads 1e400 as infinity. analyze is given that value.
        ("number 1e400", float("inf"), "1e400"),
        ("number -1e400", float("-inf"), "-1e400"),
        ("integer above the float range", HUGE, HUGE_TEXT),
        ("JSON nested deeper than the recursion limit, as a list", DEEP_LIST, DEEP_LIST_TEXT),
        (
            "JSON nested deeper than the recursion limit, as an object",
            DEEP_OBJECT,
            DEEP_OBJECT_TEXT,
        ),
    ]
    yield from whole
    for path, value in fields(example):
        where = show(path)
        for name, replacement in KINDS.items():
            if name == kind_of(value):
                continue
            changed = replaced(example, path, replacement)
            yield f"field {where} as {name}", changed, json.dumps(changed)
        yield (
            f"JSON nested deeper than the recursion limit at {where}, as a list",
            replaced(example, path, DEEP_LIST),
            splice(example, path, DEEP_LIST_TEXT),
        )
        yield (
            f"JSON nested deeper than the recursion limit at {where}, as an object",
            replaced(example, path, DEEP_OBJECT),
            splice(example, path, DEEP_OBJECT_TEXT),
        )
    for path in numbers(example):
        where = show(path)
        for label, literal, value in (
            ("number 1e400", "1e400", float("inf")),
            ("number -1e400", "-1e400", float("-inf")),
            ("integer above the float range", HUGE_TEXT, HUGE),
            ("NaN", "NaN", float("nan")),
            ("Infinity", "Infinity", float("inf")),
            ("-Infinity", "-Infinity", float("-inf")),
        ):
            yield f"{label} at {where}", replaced(example, path, value), splice(
                example, path, literal
            )


def load_analyze(name):
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))["analyze"]


def analyze_problem(analyze, value):
    """Return '' when analyze raises ValueError or KeyError, else what happened."""
    try:
        analyze(value)
    except (ValueError, KeyError):
        return ""
    except Exception as error:
        return type(error).__name__
    return "returned a result"


def command_problem(name, text, folder):
    """Return '' when the command rejects text with 'Input error: ' and no traceback."""
    path = folder / "input.json"
    path.write_text(text, encoding="utf-8")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "scripts/analyze.py", str(path)],
            cwd=SKILLS / name,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return "timed out"
    if result.returncode == 0:
        return "exited 0"
    if result.stdout:
        return "wrote a result: " + result.stdout[:200]
    if "Traceback" in result.stderr:
        return "traceback: " + result.stderr[-400:]
    if not result.stderr.startswith("Input error: "):
        return "stderr: " + result.stderr[:300]
    return ""


class OlderHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyze = {name: load_analyze(name) for name in OLDER}

    def test_nesting_fixture_exceeds_the_parser(self):
        # The command cases below are hostile only if the parser cannot read them.
        for text in (DEEP_LIST_TEXT, DEEP_OBJECT_TEXT):
            with self.assertRaises(RecursionError):
                json.loads(text)

    def test_hostile_inputs(self):
        tried = 0
        for name in OLDER:
            example = json.loads(
                (SKILLS / name / "examples/input.json").read_text(encoding="utf-8")
            )
            analyze = self.analyze[name]
            with tempfile.TemporaryDirectory() as folder:
                directory = Path(folder)
                for label, value, text in hostile_cases(example):
                    tried += 1
                    with self.subTest(skill=name, case=label, where="analyze"):
                        self.assertEqual(analyze_problem(analyze, value), "")
                    with self.subTest(skill=name, case=label, where="command"):
                        self.assertEqual(command_problem(name, text, directory), "")
        # The loops must not pass because a worked example had no fields.
        self.assertGreaterEqual(tried, len(OLDER) * 10)

    def test_wrong_type_in_an_array(self):
        # In process only: the command turns the same ValueError into its one
        # line, as test_hostile_inputs shows for every helper.
        rows = 0
        for name in OLDER:
            example = json.loads(
                (SKILLS / name / "examples/input.json").read_text(encoding="utf-8")
            )
            for path, value in elements(example):
                rows += isinstance(value, list)
                for label, wrong in stand_ins(value):
                    with self.subTest(skill=name, element=show(path), wrong=label):
                        changed = replaced(example, path, wrong)
                        self.assertEqual(analyze_problem(self.analyze[name], changed), "")
        # The examples hold rows, so the stand-ins of a row were tried.
        self.assertGreater(rows, 20)

    def test_seed_of_the_null_model(self):
        # random.Random drops the sign of an integer, so -17 would repeat the
        # shuffle of 17 under another seed. Zero is the smallest seed.
        self.assertEqual(random.Random(-17).random(), random.Random(17).random())
        analyze = self.analyze["null-model-design"]
        bouts = [["a", "b", "c"], ["a"]]
        for seed in (0, 17):
            shuffled = analyze({"bouts": bouts, "seed": seed})["shuffled"]
            self.assertEqual([sorted(row) for row in shuffled], bouts)
        for seed in (-1, -17):
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                analyze({"bouts": bouts, "seed": seed})
