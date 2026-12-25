"""Tests for the skills in the data-readiness category.

Each skill has its own class below. Every expected number carries a comment that
names its route: by hand, a published example, or an independent calculation.
"""

import re
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import read_utf8  # noqa: E402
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


def run(name, **data):
    """Return what the helper of a skill gives for the keyword arguments as input."""
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))["analyze"](data)


class InputCheckTests(unittest.TestCase):
    def assert_outcome(self, output, outcome, *reasons):
        """Check the form of the output, its outcome and its reasons.

        Each text given in reasons must be part of at least one reason.
        """
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(output["outcome"], outcome, output["reasons"])
        for text in reasons:
            self.assertTrue(
                any(text in reason for reason in output["reasons"]),
                f"no reason contains {text!r}: {output['reasons']}",
            )


class ScaffoldTests(InputCheckTests):
    """The loader and the outcome assertion do what the skill tests rely on."""

    def test_loader_passes_the_input_to_analyze(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "demo/scripts/analyze.py"
            script.parent.mkdir(parents=True)
            script.write_text(
                "def analyze(d):\n"
                "    return {'keys': sorted(d), 'limit': d['limit']}\n",
                encoding="utf-8",
            )
            with mock.patch(f"{__name__}.SKILLS", Path(folder)):
                self.assertEqual(
                    run("demo", pairs=[], limit=None),
                    {"keys": ["limit", "pairs"], "limit": None},
                )
                with self.assertRaises(KeyError):
                    run("demo")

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
        ]:
            with self.subTest(label):
                with self.assertRaises(AssertionError):
                    self.assert_outcome(output, outcome, *reasons)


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
