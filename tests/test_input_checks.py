"""Scaffold and cross-skill tests for the skills in the data-readiness category.

Each skill has its own module, tests/test_<skill>.py, which imports what it
needs from here: load(), run(), command(), the worked example, InputCheckTests
and the keys of the shared event format. The modules find this one when the
tests are discovered in tests/, as python3 -m unittest discover -s tests does
from the root of the repository. Add -p "test_<skill>.py" to run one module.
"""

import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import build_catalog, read_utf8  # noqa: E402
from checks import check_outcome  # noqa: E402

# The shared event format, in the order docs/skill-contract.md lists the keys.
EVENT_KEYS = (
    "recording",
    "start_s",
    "end_s",
    "low_hz",
    "high_hz",
    "label",
    "channel",
    "score",
    "source_row",
)
# The keys a helper that reads events requires. The others are optional.
REQUIRED_EVENT_KEYS = ("recording", "start_s", "end_s", "label")


def load(name):
    """Return the analyze function of the helper of a skill."""
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))["analyze"]


def run(name, **data):
    """Return what the helper of a skill gives for the keyword arguments as input."""
    return load(name)(data)


def command(name, *arguments):
    """Run the helper of a skill as a command, from the skill directory."""
    return subprocess.run(
        [sys.executable, "-I", "scripts/analyze.py", *arguments],
        cwd=SKILLS / name,
        capture_output=True,
        encoding="utf-8",
    )


def example_input(name):
    """Return the input of the worked example of a skill."""
    return json.loads(read_utf8(SKILLS / name / "examples/input.json"))


def example_output(name):
    """Return the committed output of the worked example of a skill."""
    return json.loads(read_utf8(SKILLS / name / "examples/output.json"))


def write_input(folder, data):
    """Write an input as input.json in a folder and return the path as text."""
    file = Path(folder) / "input.json"
    file.write_text(json.dumps(data), encoding="utf-8")
    return str(file)


class InputCheckTests(unittest.TestCase):
    NAME = None  # The skill a class tests.
    OUTPUT_KEYS = None  # The keys of its output, in order, for every outcome.

    def assert_command_rejects(self, data, *texts):
        """Check that the command of the skill reports an input as unusable.

        It exits non-zero and prints no result. Its message starts with
        "Input error: " and holds each of the texts given.
        """
        with tempfile.TemporaryDirectory() as folder:
            result = command(self.NAME, write_input(folder, data))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Input error: "), result.stderr)
        for text in texts:
            self.assertIn(text, result.stderr)

    def assert_requires(self, *keys):
        """Check that the helper needs each of the keys and needs an input.

        The worked example without one of the keys raises KeyError, and so
        does an input without any key.
        """
        for key in keys:
            with self.subTest(lacks=key):
                data = example_input(self.NAME)
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def assert_form(self, output):
        """Check the outcome and the reasons, and that the keys are the same
        for every outcome, as docs/skill-contract.md asks."""
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)

    def assert_outcome(self, output, outcome, *reasons):
        """Check the form of the output, its outcome and its reasons.

        Each text given in reasons must be part of at least one reason.
        """
        self.assert_form(output)
        self.assertEqual(output["outcome"], outcome, output["reasons"])
        for text in reasons:
            self.assertTrue(
                any(text in reason for reason in output["reasons"]),
                f"no reason contains {text!r}: {output['reasons']}",
            )


class ScaffoldTests(InputCheckTests):
    """The outcome assertion does what the skill tests rely on."""

    OUTPUT_KEYS = ["outcome", "reasons"]

    def test_outcome_assertion_accepts(self):
        self.assert_outcome({"outcome": "pass", "reasons": []}, "pass")
        self.assert_outcome(
            {"outcome": "finding", "reasons": ["gap 2 is long", "no limit"]},
            "finding",
            "no limit",
            "gap 2",
        )

    def test_outcome_assertion_rejects(self):
        finding = {"outcome": "finding", "reasons": ["gap 2 is long", "no limit"]}
        for label, output, outcome, reasons in [
            ("another outcome", finding, "undetermined", []),
            ("a reason that is absent", finding, "finding", ["gap 3"]),
            # The two texts are in different reasons, so neither holds this one.
            ("a text across two reasons", finding, "finding", ["long no limit"]),
            ("no reason", {"outcome": "finding", "reasons": []}, "finding", []),
            ("no reasons key", {"outcome": "pass"}, "pass", []),
            ("an unknown outcome", {"outcome": "ok", "reasons": ["a"]}, "ok", []),
            ("not an object", ["pass"], "pass", []),
            ("one key more", {"outcome": "pass", "reasons": [], "x": 1}, "pass", []),
            ("another order", {"reasons": [], "outcome": "pass"}, "pass", []),
        ]:
            with self.subTest(label):
                with self.assertRaises(AssertionError):
                    self.assert_outcome(output, outcome, *reasons)


class EveryInputCheckTests(unittest.TestCase):
    """What holds for the helper of every skill in the data-readiness category."""

    @classmethod
    def setUpClass(cls):
        # Not in the class body: a catalog that cannot be built would then stop
        # the import of this module and of every module that imports it.
        cls.NAMES = sorted(
            skill["name"]
            for skill in build_catalog(ROOT)
            if skill["category"] == "data-readiness"
        )

    def test_there_are_input_checks(self):
        # The loops below must not pass because they ran over nothing.
        self.assertGreaterEqual(len(self.NAMES), 10)

    def test_input_that_is_not_an_object(self):
        for name in self.NAMES:
            analyze = load(name)
            for value in ([], None, "text", 1, 1.5, True):
                with self.subTest(skill=name, value=value):
                    with self.assertRaises(ValueError):
                        analyze(value)

    def test_value_nested_deeper_than_python_reads(self):
        # docs/skill-contract.md, "Cost": whichever key holds it, a value that
        # is nested deeper than Python reads is malformed input. Each place of
        # each worked example takes an array in an array and an object in an
        # object, 100000 deep. Python prints, compares and copies a value by
        # recursion and stops with RecursionError at about 1000 levels, so a
        # helper may do none of these before it has checked the type. Where
        # the helper returns a result, the result has to print as well: it
        # then holds no value of the caller that is nested as deep.
        def nested(inner, wrap):
            for _ in range(100000):
                inner = wrap(inner)
            return inner

        def places(node, path=()):
            yield path
            if isinstance(node, (dict, list)):
                pairs = node.items() if isinstance(node, dict) else enumerate(node)
                for key, value in pairs:
                    yield from places(value, (*path, key))

        deep = {
            "arrays": nested([], lambda inner: [inner]),
            "objects": nested({}, lambda inner: {"a": inner}),
        }
        with self.assertRaises(RecursionError):
            repr(deep["arrays"])
        for name in self.NAMES:
            analyze = load(name)
            data = example_input(name)
            if name == "model-input-contract-check":
                # The example brings its own registry. Each cell of it gets
                # one more key, as a caller may add a remark to a licence, so
                # that such a key is a place as well.
                for model in data["registry"]["models"]:
                    for group in ("licenses", "contract"):
                        for cell in model[group].values():
                            cell["remark"] = "added by the test"
            text = json.dumps(data)
            tried = 0
            for path in places(data):
                for kind, value in deep.items():
                    changed = json.loads(text)
                    parent = changed
                    for key in path[:-1]:
                        parent = parent[key]
                    if path:
                        parent[path[-1]] = value
                    else:
                        changed = value
                    tried += 1
                    with self.subTest(skill=name, place=path, of=kind):
                        try:
                            result = analyze(changed)
                        except (ValueError, KeyError):
                            continue
                        json.dumps(result, indent=2, allow_nan=False)
            # The loop must not pass because it ran over nothing.
            self.assertGreaterEqual(tried, 10, name)

    def test_command_without_a_readable_input(self):
        # The branches of the command block that analyze() is not part of: the
        # number of arguments, a file that cannot be read, a file that is not
        # JSON and JSON that Python does not read. None may print a result or
        # end in a traceback. By construction: Python reads nested arrays to
        # a depth of about 1000 on version 3.11 and about 10000 on 3.13, and
        # raises RecursionError beyond it; 100000 is beyond both.
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            not_text = Path(folder) / "not-text.json"
            not_text.write_bytes(b"\xff\xfe\xff")
            missing = str(Path(folder) / "missing.json")
            deep = Path(folder) / "deep.json"
            deep.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
            with self.assertRaises(RecursionError):
                json.loads(read_utf8(deep))
            # A whole number of more than 4300 digits is not read either.
            long = Path(folder) / "long.json"
            long.write_text("1" * 5000, encoding="utf-8")
            cases = [
                ("no argument", [], "Usage: "),
                ("two arguments", [str(broken), str(broken)], "Usage: "),
                ("a missing file", [missing], "Input error: "),
                ("a file that is not JSON", [str(broken)], "Input error: "),
                ("a file that is not UTF-8", [str(not_text)], "Input error: "),
                ("JSON nested too deeply", [str(deep)], "Input error: "),
                ("a whole number too long", [str(long)], "Input error: "),
            ]
            for name in self.NAMES:
                for label, arguments, start in cases:
                    with self.subTest(skill=name, case=label):
                        result = command(name, *arguments)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, "")
                        self.assertTrue(result.stderr.startswith(start), result.stderr)
                        self.assertNotIn("Traceback", result.stderr)


class EventFormatTests(unittest.TestCase):
    """The shared event format in docs/skill-contract.md agrees with this module."""

    def test_event_keys(self):
        text = read_utf8(ROOT / "docs/skill-contract.md")
        section = text.split("\n## Shared event format\n")[1].split("\n## ")[0]
        rows = re.findall(r"^\| `(\w+)` \| (\w+) \| ", section, re.MULTILINE)
        self.assertEqual([key for key, _ in rows], list(EVENT_KEYS))
        self.assertEqual({needed for _, needed in rows}, {"yes", "no"})
        required = [key for key, needed in rows if needed == "yes"]
        self.assertEqual(required, list(REQUIRED_EVENT_KEYS))
