"""Tests for the skills in the data-readiness category.

Each skill has its own class below. Every expected number carries a comment that
names its route: by hand, a published example, or an independent calculation.
"""

import decimal
import json
import math
import random
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from itertools import permutations, product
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


class InputCheckTests(unittest.TestCase):
    NAME = None  # The skill a class tests.

    def assert_command_rejects(self, data, *texts):
        """Check that the command of the skill reports an input as unusable.

        It exits non-zero and prints no result. Its message starts with
        "Input error: " and holds each of the texts given.
        """
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_text(json.dumps(data), encoding="utf-8")
            result = command(self.NAME, str(file))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Input error: "), result.stderr)
        for text in texts:
            self.assertIn(text, result.stderr)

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
    """The outcome assertion does what the skill tests rely on."""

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


class EveryInputCheckTests(unittest.TestCase):
    """What holds for the helper of every skill in the data-readiness category."""

    NAMES = sorted(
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

    def test_command_without_a_readable_input(self):
        # The branches of the command block that analyze() is not part of: the
        # number of arguments, a file that cannot be read and a file that is
        # not JSON. None may print a result or end in a traceback.
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            not_text = Path(folder) / "not-text.json"
            not_text.write_bytes(b"\xff\xfe\xff")
            missing = str(Path(folder) / "missing.json")
            cases = [
                ("no argument", [], "Usage: "),
                ("two arguments", [str(broken), str(broken)], "Usage: "),
                ("a missing file", [missing], "Input error: "),
                ("a file that is not JSON", [str(broken)], "Input error: "),
                ("a file that is not UTF-8", [str(not_text)], "Input error: "),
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


def exact_line(pairs):
    """Fit a least-squares line in exact fractions, without the helper.

    Return the fitted difference between the clocks at the first reference time,
    the slope and the residuals. The normal equations are solved by Cramer's
    rule, which is another form than the centred sums the helper uses.
    """
    first = min(x for x, _ in pairs)
    xs = [Fraction(x) - first for x, _ in pairs]
    ys = [Fraction(y) - first for _, y in pairs]
    n, sx, sy = len(pairs), sum(xs), sum(ys)
    sxx = sum(x * x for x in xs)
    sxy = sum(x * y for x, y in zip(xs, ys))
    determinant = n * sxx - sx * sx
    slope = (n * sxy - sx * sy) / determinant
    intercept = (sy * sxx - sx * sxy) / determinant
    residuals = [y - intercept - slope * x for x, y in zip(xs, ys)]
    return intercept, slope, residuals


class RecorderClockAlignmentTests(InputCheckTests):
    """Offset and drift between two recorder clocks.

    Precedence has no test: a finding needs three pairs, a positive span and a
    declared limit, and with those nothing is left undetermined.
    """

    NAME = "recorder-clock-alignment"
    # An invented deployment start: 2026-01-01 00:00:00 UTC in epoch seconds.
    START = 1767225600

    def displaced(self):
        """Return four pairs on a line, with the last pair moved by 1 s.

        Reference times are 0, 10000, 20000 and 30000 s after START. The other
        clock reads 3 s more, and 4 s more at the last event, as if that event
        were paired with the next pulse of a pulse-per-second signal.

        By hand, with u = 0, 1, 2, 3 in units of 10000 s and the deviation from
        the true line w = 0, 0, 0, 1 s: mean u = 1.5, mean w = 0.25,
        sum (u - 1.5)^2 = 2.25 + 0.25 + 0.25 + 2.25 = 5, and
        sum (u - 1.5)(w - 0.25) = 1.5. So the slope of w is 1.5 / 5 = 0.3 s per
        10000 s, the intercept is 0.25 - 0.3 * 1.5 = -0.2 s, the fitted values
        are -0.2, 0.1, 0.4, 0.7 and the residuals are 0.2, -0.1, -0.4, 0.3 s.
        The moved pair has a residual of 0.3 s, not 1 s, and the worst residual,
        0.4 s, belongs to the pair before it.
        """
        return [
            [self.START + 10000 * k, self.START + 10000 * k + 3 + (k == 3)]
            for k in range(4)
        ]

    def test_worked_example(self):
        # By construction: the other clock is 3 s ahead at the first event and
        # gains 1 s every 20000 s, so the drift is 1 / 20000 = 50 ppm. All four
        # pairs lie on that line, so every residual is 0. The events span
        # 3 * 20000 = 60000 s.
        pairs = [
            [self.START + 20000 * k, self.START + 20000 * k + 3 + k] for k in range(4)
        ]
        example = SKILLS / self.NAME / "examples/input.json"
        data = json.loads(read_utf8(example))
        self.assertEqual(data, {"pairs": pairs, "max_residual_s": 0.005})
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output,
            {
                "outcome": "pass",
                "reasons": [],
                "span_s": 60000.0,
                "offset_at_first_event_s": 3.0,
                "drift_ppm": 50.0,
                "residual_sd_s": 0.0,
                "worst_residual_s": 0.0,
            },
        )

    def test_slow_clock_on_relative_times(self):
        # By construction: the other clock is 2 s behind at the first event and
        # loses 1 s every 40000 s, so the drift is -1 / 40000 = -25 ppm. The
        # three events span 2 * 40000 = 80000 s.
        pairs = [[40000 * k, 40000 * k - 2 - k] for k in range(3)]
        output = run(self.NAME, pairs=pairs, max_residual_s=0.001)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["offset_at_first_event_s"], -2.0)
        self.assertEqual(output["drift_ppm"], -25.0)
        self.assertEqual(output["span_s"], 80000.0)

    def test_pairs_in_any_order(self):
        # The first event is the pair with the earliest reference time, wherever
        # it is in the list. Expected values as in the worked example.
        pairs = [
            [self.START + 20000 * k, self.START + 20000 * k + 3 + k]
            for k in (2, 0, 3, 1)
        ]
        output = run(self.NAME, pairs=pairs, max_residual_s=0.005)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["offset_at_first_event_s"], 3.0)
        self.assertEqual(output["drift_ppm"], 50.0)
        self.assertEqual(output["span_s"], 60000.0)

    def test_finding_above_the_limit(self):
        output = run(self.NAME, pairs=self.displaced(), max_residual_s=0.25)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.400000000 s exceeds max_residual_s 0.250000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        # By hand, from the derivation in displaced(): the fitted difference at
        # the first event is 3 - 0.2 = 2.8 s, and the slope of the difference is
        # 0.3 s per 10000 s = 30 ppm.
        self.assertAlmostEqual(output["offset_at_first_event_s"], 2.8, places=12)
        self.assertAlmostEqual(output["drift_ppm"], 30.0, places=6)
        self.assertAlmostEqual(output["worst_residual_s"], 0.4, places=12)
        # By hand: the squared residuals sum to 0.04 + 0.01 + 0.16 + 0.09 = 0.30,
        # and the divisor is n - 2 = 2, so the square is 0.15.
        self.assertAlmostEqual(output["residual_sd_s"], math.sqrt(0.15), places=12)
        self.assertEqual(output["span_s"], 30000.0)

    def test_pass_within_the_limit(self):
        # By hand, in the derivation of displaced(): the worst residual of these
        # pairs is 0.4 s, which is within 0.5 s, although one pair is off by a
        # whole second.
        output = run(self.NAME, pairs=self.displaced(), max_residual_s=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertAlmostEqual(output["worst_residual_s"], 0.4, places=12)

    def test_three_pairs_and_a_residual_at_the_limit(self):
        # By hand: reference times 0, 10, 20 s, differences 0, 0, 3 s. Mean
        # time 10, mean difference 1, sum of squares 100 + 0 + 100 = 200, sum of
        # products (-10)(-1) + (0)(-1) + (10)(2) = 30, slope 30 / 200 = 0.15 s
        # per s = 150000 ppm, intercept 1 - 0.15 * 10 = -0.5 s.
        # Fitted -0.5, 1, 2.5, residuals 0.5, -1, 0.5: the pair moved by 3 s
        # keeps a residual of 0.5 s, and the worst one is a third of the move.
        pairs = [[0, 0], [10, 10], [20, 23]]
        output = run(self.NAME, pairs=pairs, max_residual_s=1)
        # A residual equal to the limit does not exceed it.
        self.assert_outcome(output, "pass")
        self.assertEqual(output["worst_residual_s"], 1.0)
        self.assertEqual(output["offset_at_first_event_s"], -0.5)
        self.assertEqual(output["drift_ppm"], 150000.0)
        # By hand: (0.25 + 1 + 0.25) / (3 - 2) = 1.5.
        self.assertAlmostEqual(output["residual_sd_s"], math.sqrt(1.5), places=12)
        output = run(self.NAME, pairs=pairs, max_residual_s=0.75)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 1.000000000 s exceeds max_residual_s 0.750000000",
        )

    def test_times_are_read_as_the_decimals_written(self):
        # By hand: reference times 0, 10, 20 s and differences 0, 0.3, 0 s.
        # Mean time 10, mean difference 0.1, and the products with the centred
        # times sum to (-10)(-0.1) + 0 + (10)(-0.1) = 0: slope 0, intercept
        # 0.1 s. The residuals are -0.1, 0.2 and -0.1 s, so the worst one
        # equals the limit and does not exceed it. The float nearest to 10.3
        # is a little below 10.3 and the one nearest to 0.2 a little above
        # 0.2, so the binary values would not give exactly this.
        pairs = [[0, 0], [10, 10.3], [20, 20]]
        output = run(self.NAME, pairs=pairs, max_residual_s=0.2)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["worst_residual_s"], 0.2)
        self.assertEqual(output["offset_at_first_event_s"], 0.1)
        self.assertEqual(output["drift_ppm"], 0.0)
        # By hand: (0.01 + 0.04 + 0.01) / (3 - 2) = 0.06.
        self.assertAlmostEqual(output["residual_sd_s"], math.sqrt(0.06), places=12)
        output = run(self.NAME, pairs=pairs, max_residual_s=0.19)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.200000000 s exceeds max_residual_s 0.190000000",
        )

    def test_decimals_of_epoch_times_lie_on_a_line(self):
        # By construction: at START, 20000 s and 40000 s later the other clock
        # is 2.3, 1.7 and 1.1 s ahead, so it loses 0.6 s every 20000 s, which
        # is -30 ppm, and the three pairs lie on one line. Every residual is
        # exactly 0 and passes a limit of 0. A float holds these times to
        # about 0.0000002 s, so their binary values lie on no line.
        self.assertEqual(self.START, 1767225600)
        pairs = [
            [1767225600, 1767225602.3],
            [1767245600, 1767245601.7],
            [1767265600, 1767265601.1],
        ]
        output = run(self.NAME, pairs=pairs, max_residual_s=0)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertEqual(output["residual_sd_s"], 0.0)
        self.assertEqual(output["offset_at_first_event_s"], 2.3)
        self.assertEqual(output["drift_ppm"], -30.0)

    def test_residuals_below_a_microsecond_are_told_apart_in_the_reason(self):
        # By hand, as in the test above: with three evenly spaced pairs and the
        # last one moved by d, the residuals are d / 6, -d / 3 and d / 6. Here
        # d is 0.75 microseconds, so the worst residual is 0.25 microseconds,
        # above the limit of 0.1 microseconds. The reason gives both to nine
        # decimals, where six would print each as 0.000000.
        pairs = [[0, 0], [10, 10], [20, 20.00000075]]
        output = run(self.NAME, pairs=pairs, max_residual_s=1e-7)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.000000250 s exceeds max_residual_s 0.000000100",
        )
        self.assertAlmostEqual(output["worst_residual_s"], 2.5e-7, places=12)

    def test_a_limit_of_zero_passes_pairs_that_fit_exactly(self):
        # By construction: the three pairs lie on the line of the worked
        # example, so every residual is exactly 0, which does not exceed a
        # limit of 0. Zero is a limit; only a negative one is malformed.
        pairs = [[20000 * k, 20000 * k + 3 + k] for k in range(3)]
        output = run(self.NAME, pairs=pairs, max_residual_s=0)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["worst_residual_s"], 0.0)
        # By hand, from displaced(): a worst residual of 0.4 s exceeds 0.
        output = run(self.NAME, pairs=self.displaced(), max_residual_s=0)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.400000000 s exceeds max_residual_s 0.000000000",
        )

    def test_agrees_with_exact_least_squares(self):
        # Independent calculation: exact_line() solves the normal equations in
        # fractions. The pairs are arbitrary and lie on no line.
        pairs = [
            [self.START + x, self.START + y]
            for x, y in [(0, 2), (700, 705), (1500, 1499), (2900, 2904), (5000, 5001)]
        ]
        intercept, slope, residuals = exact_line(pairs)
        output = run(self.NAME, pairs=pairs)
        self.assertAlmostEqual(
            output["offset_at_first_event_s"], float(intercept), places=12
        )
        self.assertAlmostEqual(
            output["drift_ppm"], float((slope - 1) * 10**6), places=6
        )
        # The source divides the sum of squares by n - p, with p = 2 for a line.
        variance = sum(r * r for r in residuals) / (len(pairs) - 2)
        self.assertAlmostEqual(
            output["residual_sd_s"], math.sqrt(variance), places=12
        )
        self.assertAlmostEqual(
            output["worst_residual_s"], float(max(map(abs, residuals))), places=12
        )
        # By construction: the reference times run from 0 to 5000 s after START.
        self.assertEqual(output["span_s"], 5000.0)
        # Properties of a least-squares line: the residuals, and the residuals
        # times the reference time, each sum to zero.
        self.assertEqual(sum(residuals), 0)
        self.assertEqual(sum(r * x for r, (x, _) in zip(residuals, pairs)), 0)

    def test_drift_is_rounded_to_six_decimals(self):
        # By construction: the other clock gains 1 s every 3 s, so the drift is
        # 1000000 / 3 = 333333.333333... ppm.
        output = run(self.NAME, pairs=[[0, 0], [3, 4], [6, 8]], max_residual_s=1)
        self.assertEqual(output["drift_ppm"], 333333.333333)

    def test_undetermined_for_two_pairs(self):
        # By construction: 3 s ahead, gaining 1 s over 20000 s = 50 ppm. Two
        # points fix the line, so there is no residual to judge.
        pairs = [[self.START, self.START + 3], [self.START + 20000, self.START + 20004]]
        output = run(self.NAME, pairs=pairs, max_residual_s=0.005)
        self.assert_outcome(output, "undetermined", "2 pairs")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["offset_at_first_event_s"], 3.0)
        self.assertEqual(output["drift_ppm"], 50.0)
        self.assertEqual(output["span_s"], 20000.0)
        self.assertIsNone(output["residual_sd_s"])
        self.assertIsNone(output["worst_residual_s"])

    def test_undetermined_for_zero_time_span(self):
        # By construction: every pair has the same reference time, so the span
        # is 0 s and nothing else can be computed.
        for label, pairs in [
            ("one pair", [[self.START, self.START + 3]]),
            ("three pairs at one reference time", [[5, 1], [5, 2], [5, 3]]),
        ]:
            with self.subTest(label):
                output = run(self.NAME, pairs=pairs, max_residual_s=0.005)
                self.assert_outcome(output, "undetermined", "no line can be fitted")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(output["span_s"], 0.0)
                for key in (
                    "offset_at_first_event_s",
                    "drift_ppm",
                    "residual_sd_s",
                    "worst_residual_s",
                ):
                    self.assertIsNone(output[key])

    def test_undetermined_without_a_limit(self):
        for label, limit in [("absent", {}), ("null", {"max_residual_s": None})]:
            with self.subTest(label):
                output = run(self.NAME, pairs=self.displaced(), **limit)
                self.assert_outcome(
                    output, "undetermined", "max_residual_s is not declared"
                )
                self.assertEqual(len(output["reasons"]), 1)
                # The numbers are still returned; values as in the finding test.
                self.assertAlmostEqual(output["worst_residual_s"], 0.4, places=12)
                self.assertAlmostEqual(output["drift_ppm"], 30.0, places=6)

    def test_every_undetermined_check_is_named(self):
        pairs = [[0, 3], [20000, 20004]]
        output = run(self.NAME, pairs=pairs)
        self.assert_outcome(
            output, "undetermined", "2 pairs", "max_residual_s is not declared"
        )
        self.assertEqual(len(output["reasons"]), 2)
        output = run(self.NAME, pairs=pairs[:1], max_residual_s=None)
        self.assert_outcome(
            output,
            "undetermined",
            "no line can be fitted",
            "max_residual_s is not declared",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_malformed_pairs(self):
        good = [0, 3]
        for label, pairs in [
            ("an empty list", []),
            ("null", None),
            ("an object", {"a": [0, 3]}),
            ("a string", "0,3"),
            ("a time as text", [good, ["20000", 20004], [40000, 40005]]),
            ("a null time", [good, [20000, None], [40000, 40005]]),
            ("a boolean time", [good, [True, 20004], [40000, 40005]]),
            ("a time that is not finite", [good, [20000, float("nan")]]),
            ("an infinite time", [good, [float("inf"), 20004]]),
            ("an integer beyond a float", [good, [10**400, 20004]]),
            ("times too large to report", [[0, 0], [1e308, 1e308], [-1e308, 1e308]]),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, pairs=pairs, max_residual_s=0.005)
        # The message names the pair, so the error is the helper's own check
        # and not one that Python raises when it unpacks the pair.
        for label, pair in [
            ("a pair of one", [20000]),
            ("a pair of three", [20000, 20004, 1]),
            ("an empty pair", []),
            ("a pair that is a string", "ab"),
            ("a pair that is an object", {"a": 1, "b": 2}),
            ("a pair that is a number", 20000),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, "^pair 2 must be"):
                    run(self.NAME, pairs=[good, pair], max_residual_s=0.005)
        with self.assertRaises(KeyError):
            run(self.NAME, max_residual_s=0.005)

    def test_malformed_limit(self):
        for label, limit in [
            ("negative", -0.005),
            ("text", "0.005"),
            ("a boolean", True),
            ("not finite", float("nan")),
            ("infinite", float("inf")),
            ("an integer beyond a float", 10**400),
            ("a list", [0.005]),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, "^max_residual_s must"):
                    run(self.NAME, pairs=self.displaced(), max_residual_s=limit)

    def test_command_reports_malformed_input(self):
        self.assert_command_rejects({"pairs": []})


def determinant(matrix):
    """Return a determinant in exact fractions, by expansion along the first row."""
    if not matrix:
        return Fraction(1)
    return sum(
        (-1) ** j
        * matrix[0][j]
        * determinant([row[:j] + row[j + 1 :] for row in matrix[1:]])
        for j in range(len(matrix))
    )


def exact_position(points, times, speed):
    """Solve the linear arrival-time equations in exact fractions, without the helper.

    The equations are written as the OpenSoundscape source gives them, with the
    sensors where they are: (x_0 - x_m) . x - R d_m = (d_m^2 - |x_m|^2 + |x_0|^2) / 2.
    Sensor 0 is the first one, d_m = speed * (t_m - t_0) and R is the distance from
    the source to sensor 0. The helper moves sensor 0 to the origin and eliminates;
    here the normal equations are solved by Cramer's rule. A number is taken as
    the decimal that was written, which is how SKILL.md says the input is read.
    """
    points = [[Fraction(str(v)) for v in point] for point in points]
    times = [Fraction(str(t)) for t in times]
    speed = Fraction(str(speed))
    first = points[0]
    rows, right = [], []
    for point, time in zip(points[1:], times[1:]):
        extra = speed * (time - times[0])
        rows.append([a - b for a, b in zip(first, point)] + [-extra])
        right.append(
            (extra**2 - sum(v * v for v in point) + sum(v * v for v in first)) / 2
        )
    size = len(first) + 1
    gram = [[sum(r[i] * r[j] for r in rows) for j in range(size)] for i in range(size)]
    side = [sum(r[i] * w for r, w in zip(rows, right)) for i in range(size)]
    whole = determinant(gram)
    return [
        determinant([row[:k] + [side[i]] + row[k + 1 :] for i, row in enumerate(gram)])
        / whole
        for k in range(size - 1)
    ]


class TdoaLocalizationTests(InputCheckTests):
    """Source position from arrival-time differences across sensors.

    Positions and residuals of the consistent cases are exact by construction.
    Position shifts, and the positions and residuals of inconsistent cases, are
    recomputed here by exact_position(), never taken from the helper.
    """

    NAME = "tdoa-localization"
    # An invented sound speed for warm sea water. 1536 = 96 * 16, so a distance
    # that is a multiple of 96 m takes a whole number of sixteenths of a second,
    # which a float holds exactly.
    SPEED = 1536
    # Offsets of the sensors from the source, each with its length in metres: 96
    # times the right triangles 3-4-5, 5-12-13, 8-15-17 and 7-24-25.
    PLANE = [
        ((288, 384), 480),
        ((-480, 1152), 1248),
        ((768, -1440), 1632),
        ((-2304, -672), 2400),
    ]
    # 96 times (1, 2, 2), (2, 3, 6), (4, 4, 7), (6, 6, 7) and (3, 4, 12), whose
    # lengths are 3, 7, 9, 11 and 13, with mixed signs.
    SPACE = [
        ((96, 192, 192), 288),
        ((-192, 288, 576), 672),
        ((384, -384, 672), 864),
        ((-576, -576, -672), 1056),
        ((288, 384, -1152), 1248),
    ]
    # 96 times the right triangles 5-12-13, 9-12-15, 16-12-20 and 35-12-37: four
    # sensors on one line, 1152 m from the source at its nearest point.
    LINE = [
        ((480, -1152), 1248),
        ((-864, -1152), 1440),
        ((1536, -1152), 1920),
        ((-3360, -1152), 3552),
    ]
    # The corners of a rectangle, 96 times (5, 12), (5, -12), (-9, 12) and
    # (-9, -12), seen from a source on its axis of symmetry y = 0.
    RECTANGLE = [
        ((480, 1152), 1248),
        ((480, -1152), 1248),
        ((-864, 1152), 1440),
        ((-864, -1152), 1440),
    ]

    def case(self, layout=None, source=(500, 200), emitted=12, **changes):
        """Return the input for a call emitted at source and heard on a layout.

        Each sensor is at the source plus its offset, and hears the call after
        its distance divided by the sound speed. The defaults give the worked
        example.
        """
        layout = self.PLANE if layout is None else layout
        data = {
            "sensors": {
                f"h{k}": [s + o for s, o in zip(source, offset)]
                for k, (offset, _) in enumerate(layout, 1)
            },
            "arrivals_s": {
                f"h{k}": emitted + length / self.SPEED
                for k, (_, length) in enumerate(layout, 1)
            },
            "sound_speed_m_s": self.SPEED,
            "sound_speed_uncertainty_m_s": 8,
            "timing_uncertainty_s": 0.001,
            "max_residual_s": 0.002,
            "max_position_shift_m": 10,
        }
        data.update(changes)
        return data

    def moved(self, name, by, **changes):
        """Return the worked example with one arrival moved by a number of seconds."""
        data = self.case(**changes)
        data["arrivals_s"][name] += by
        return data

    @staticmethod
    def solved(data, times=None, speed=None):
        """Return the position for an input by the independent exact calculation."""
        names = list(data["sensors"])
        if times is None:
            times = [data["arrivals_s"][name] for name in names]
        if speed is None:
            speed = data["sound_speed_m_s"]
        return exact_position([data["sensors"][name] for name in names], times, speed)

    def shift(self, data):
        """Return the largest position shift by the independent exact calculation.

        The sound speed, then each arrival time, is moved up and down by its
        uncertainty, one at a time, and the position is solved again.
        """
        names = list(data["sensors"])
        times = [Fraction(str(data["arrivals_s"][name])) for name in names]
        speed = Fraction(str(data["sound_speed_m_s"]))
        speed_error = Fraction(str(data["sound_speed_uncertainty_m_s"]))
        time_error = Fraction(str(data["timing_uncertainty_s"]))
        others = []
        for sign in (1, -1):
            others.append(self.solved(data, speed=speed + sign * speed_error))
            for k in range(len(times)):
                changed = list(times)
                changed[k] += sign * time_error
                others.append(self.solved(data, times=changed))
        base = self.solved(data)
        return max(
            math.sqrt(sum((a - b) ** 2 for a, b in zip(base, other)))
            for other in others
        )

    @staticmethod
    def residuals(data, position):
        """Return observed minus implied arrival-time differences to sensor 1."""
        names = list(data["sensors"])
        ranges = [math.dist(data["sensors"][name], position) for name in names]
        times = [data["arrivals_s"][name] for name in names]
        return {
            name: (time - times[0]) - (far - ranges[0]) / data["sound_speed_m_s"]
            for name, time, far in list(zip(names, times, ranges))[1:]
        }

    def assert_nothing_solved(self, output):
        for key in (
            "position_m",
            "residuals_s",
            "worst_residual_s",
            "largest_position_shift_m",
        ):
            self.assertIsNone(output[key], key)

    def test_layouts_have_whole_distances(self):
        # In whole numbers, so the arrival times of case() are exact.
        for layout in (self.PLANE, self.SPACE, self.LINE, self.RECTANGLE):
            for offset, length in layout:
                self.assertEqual(sum(v * v for v in offset), length * length)
                self.assertEqual(length % 96, 0)

    def test_worked_example(self):
        # By construction: the source is at (500, 200) m and calls at 12 s. The
        # sensors are 480, 1248, 1632 and 2400 m away, so at 1536 m/s the call
        # arrives 0.3125, 0.8125, 1.0625 and 1.5625 s later. The arrival times
        # fit the source exactly, so every residual is 0, and by the triangle
        # inequality no pair is impossible.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        self.assertEqual(
            data["sensors"],
            {
                "h1": [788, 584],
                "h2": [20, 1352],
                "h3": [1268, -1240],
                "h4": [-1804, -472],
            },
        )
        self.assertEqual(
            data["arrivals_s"],
            {"h1": 12.3125, "h2": 12.8125, "h3": 13.0625, "h4": 13.5625},
        )
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        shift = output.pop("largest_position_shift_m")
        self.assertEqual(
            output,
            {
                "outcome": "pass",
                "reasons": [],
                "reference_sensor": "h1",
                "impossible_pairs": [],
                "position_m": [500.0, 200.0],
                "residuals_s": {"h2": 0.0, "h3": 0.0, "h4": 0.0},
                "worst_residual_s": 0.0,
            },
        )
        # Independent calculation: shift() solves each changed system by Cramer's
        # rule in fractions. The committed number came from that calculation.
        self.assertAlmostEqual(shift, self.shift(data), places=9)
        committed = json.loads(read_utf8(example / "output.json"))
        self.assertAlmostEqual(
            committed["largest_position_shift_m"], self.shift(data), places=9
        )
        # The exact calculation finds the source too, which checks the equations
        # it shares with the helper against the construction.
        self.assertEqual(self.solved(data), [500, 200])

    def test_recovers_a_source_in_three_dimensions(self):
        # By construction: the source is at (100, -200, 300) m and five sensors
        # are 288, 672, 864, 1056 and 1248 m away.
        data = self.case(self.SPACE, source=(100, -200, 300))
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["position_m"], [100.0, -200.0, 300.0])
        self.assertEqual(
            output["residuals_s"], {"h2": 0.0, "h3": 0.0, "h4": 0.0, "h5": 0.0}
        )
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertEqual(output["impossible_pairs"], [])
        self.assertAlmostEqual(
            output["largest_position_shift_m"], self.shift(data), places=9
        )

    def test_recovers_the_source_with_more_sensors_than_needed(self):
        # By construction: a fifth sensor 2400 m from the source, 96 times the
        # triangle 20-15-25. Five consistent arrivals still fit one position.
        layout = self.PLANE + [((1920, 1440), 2400)]
        output = run(self.NAME, **self.case(layout))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["position_m"], [500.0, 200.0])
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertEqual(sorted(output["residuals_s"]), ["h2", "h3", "h4", "h5"])

    def test_any_sensor_can_be_the_reference(self):
        # The first sensor listed is the reference. Property: consistent
        # arrivals give the same position whichever it is, here the source of
        # the worked example at (500, 200) m.
        data = self.case()
        for first in ("h3", "h4"):
            with self.subTest(first):
                names = [first] + [name for name in data["sensors"] if name != first]
                changed = dict(data, sensors={n: data["sensors"][n] for n in names})
                output = run(self.NAME, **changed)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reference_sensor"], first)
                self.assertEqual(output["position_m"], [500.0, 200.0])
                self.assertEqual(sorted(output["residuals_s"]), sorted(names[1:]))

    def test_absolute_timestamps_and_moved_coordinates(self):
        # Property: moving every sensor by the same vector moves the position by
        # it, and adding one number to every arrival time changes nothing. The
        # emission time is epoch seconds for 2026-01-01 00:00:12 UTC.
        data = self.case(source=(400500, -6199800), emitted=1767225612)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["position_m"], [400500.0, -6199800.0])
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertAlmostEqual(
            output["largest_position_shift_m"], self.shift(self.case()), places=9
        )

    def test_zero_uncertainty_gives_zero_shift(self):
        # Property: an input that is not moved cannot move the position. A shift
        # of 0 does not exceed a limit of 0.
        for layout, source in ((self.PLANE, (500, 200)), (self.SPACE, (1, 2, 3))):
            data = self.case(
                layout,
                source,
                sound_speed_uncertainty_m_s=0,
                timing_uncertainty_s=0,
                max_position_shift_m=0,
            )
            output = run(self.NAME, **data)
            self.assert_outcome(output, "pass")
            self.assertEqual(output["largest_position_shift_m"], 0.0)

    def test_shift_is_the_largest_of_the_recomputed_ones(self):
        # Independent calculation: shift() solves every changed system again.
        inconsistent = self.moved("h3", 0.05)
        for label, data in [
            ("sound speed only", self.case(timing_uncertainty_s=0)),
            ("timing only", self.case(sound_speed_uncertainty_m_s=0)),
            ("larger timing error", self.case(timing_uncertainty_s=0.004)),
            ("three dimensions", self.case(self.SPACE, (100, -200, 300))),
            ("inconsistent arrivals", inconsistent),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **data)
                expected = self.shift(data)
                self.assertGreater(expected, 0)
                self.assertAlmostEqual(
                    output["largest_position_shift_m"], expected, places=9
                )

    def test_shift_grows_outside_the_array(self):
        # Property: the same sensors and uncertainties fix a source inside the
        # array far better than one 20 km to the north. The arrival times are
        # consistent to float rounding, so the positions agree to a millimetre.
        sensors = self.case()["sensors"]
        shifts = []
        for source in ([500, 200], [500, 20200]):
            arrivals = {
                name: math.dist(point, source) / self.SPEED
                for name, point in sensors.items()
            }
            data = self.case(arrivals_s=arrivals, max_position_shift_m=None)
            output = run(self.NAME, **data)
            for got, wanted in zip(output["position_m"], source):
                self.assertAlmostEqual(got, wanted, places=3)
            self.assertAlmostEqual(
                output["largest_position_shift_m"], self.shift(data), places=6
            )
            shifts.append(self.shift(data))
        # Independent calculation, quoted in SKILL.md: about 5 m and 3.3 km.
        self.assertAlmostEqual(shifts[0], 4.99, places=2)
        self.assertAlmostEqual(shifts[1], 3293.7, places=1)

    def test_finding_for_an_impossible_pair(self):
        # By hand: h1 and h2 are (768, -768) m apart, which is 1086.116 m. At the
        # slowest sound speed, 1536 - 8 = 1528 m/s, that takes 0.710809 s, and
        # two timing errors of 0.001 s add 0.002 s. With the arrival at h2 moved
        # 0.4 s later, the two arrivals differ by 0.5 + 0.4 = 0.9 s.
        # The other pairs with h2 stay possible: h3 is 2876.8 m away and hears
        # the call 0.15 s earlier, h4 is 2579.5 m away and hears it 0.35 s later.
        data = self.moved("h2", 0.4)
        largest = math.hypot(768, 768) / (1536 - 8) + 2 * 0.001
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            f"arrivals at h1 and h2 differ by 0.900000000 s, "
            f"above the largest possible {largest:.9f} s",
            "no position is solved",
        )
        self.assertEqual(f"{largest:.6f}", "0.712809")
        self.assertEqual(output["impossible_pairs"], [["h1", "h2"]])
        self.assertEqual(len(output["reasons"]), 2)
        self.assertEqual(output["reference_sensor"], "h1")
        self.assert_nothing_solved(output)

    def test_every_impossible_pair_is_named(self):
        # By hand: with the arrival at h1 moved 1 s earlier it leads h2, h3 and
        # h4 by 1.5, 1.75 and 2.25 s. They are 1086.1, 1886.1 and 2798.9 m from
        # h1, which sound covers in at most 0.713, 1.236 and 1.834 s.
        output = run(self.NAME, **self.moved("h1", -1))
        self.assert_outcome(
            output,
            "finding",
            "h1 and h2",
            "h1 and h3",
            "h1 and h4",
            "no position is solved",
        )
        self.assertEqual(
            output["impossible_pairs"], [["h1", "h2"], ["h1", "h3"], ["h1", "h4"]]
        )
        self.assertEqual(len(output["reasons"]), 4)
        self.assert_nothing_solved(output)

    def test_slack_can_make_a_pair_possible(self):
        # By hand: the pair of test_finding_for_an_impossible_pair differs by
        # 0.9 s. With a timing error of 0.1 s per arrival the largest possible
        # difference is 0.710809 + 0.2 = 0.910809 s, so nothing is impossible.
        data = self.moved("h2", 0.4, timing_uncertainty_s=0.1)
        output = run(self.NAME, **data)
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(output["impossible_pairs"], [])
        self.assertIsNotNone(output["position_m"])
        # Without any slack the limit is 768 * sqrt(2) / 1536 = sqrt(2) / 2,
        # which is 0.707106781 s to nine decimals.
        data = self.moved(
            "h2", 0.4, timing_uncertainty_s=0, sound_speed_uncertainty_m_s=0
        )
        output = run(self.NAME, **data)
        self.assert_outcome(
            output, "finding", "above the largest possible 0.707106781 s"
        )

    def test_slack_larger_than_the_difference_flags_nothing(self):
        # By construction: the arrivals of the worked example differ by at most
        # 13.5625 - 12.3125 = 1.25 s, and two timing errors of 2 s allow 4 s
        # before any travel time. No pair is impossible, however short the
        # distance, and the position is still the source at (500, 200) m.
        output = run(self.NAME, **self.case(timing_uncertainty_s=2))
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(output["impossible_pairs"], [])
        self.assertEqual(output["position_m"], [500.0, 200.0])
        self.assertFalse(any("differ by" in reason for reason in output["reasons"]))

    def in_line(self, **changes):
        """Return a source at (3072, 0) m, in line with the sensors a and b.

        By construction: a is at the origin and b at (1536, 0), so the call
        passes b 1 s before it reaches a, which is exactly the time sound needs
        from b to a. The sensors c and d are 960 and 1248 m from the source, 96
        times the triangles 6-8-10 and 5-12-13. The call is emitted at 0 s.
        """
        data = {
            "sensors": {
                "a": [0, 0],
                "b": [1536, 0],
                "c": [3648, 768],
                "d": [3552, -1152],
            },
            "arrivals_s": {"a": 2.0, "b": 1.0, "c": 0.625, "d": 0.8125},
            "sound_speed_m_s": self.SPEED,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.001,
            "max_position_shift_m": 1,
        }
        data.update(changes)
        return data

    def test_source_in_line_with_a_pair_is_not_flagged(self):
        # A difference equal to the largest possible one is not above it, even
        # with no slack at all. The position and the residuals are exact by
        # construction, as in_line() describes. Property: both uncertainties
        # are 0, so no input is moved and the largest shift is 0.
        output = run(self.NAME, **self.in_line())
        self.assert_outcome(output, "pass")
        self.assertEqual(output["impossible_pairs"], [])
        self.assertEqual(output["position_m"], [3072.0, 0.0])
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertEqual(output["largest_position_shift_m"], 0.0)

    def test_one_late_arrival_gives_residuals_of_one_sign(self):
        # Independent calculation: solved() gives the position by Cramer's rule
        # and residuals() the residuals at that position. The arrival at the
        # last sensor is 0.01 s late, and still its own residual is negative,
        # like the other two. The solution spreads one wrong arrival over every
        # sensor, so the sign of a residual does not point to the sensor at
        # fault, which SKILL.md says under Gotchas.
        data = self.moved("h4", 0.01, max_residual_s=1, max_position_shift_m=1000)
        expected = self.residuals(data, [float(v) for v in self.solved(data)])
        self.assertEqual(list(expected), ["h2", "h3", "h4"])
        self.assertTrue(all(value < -0.005 for value in expected.values()), expected)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        for name, value in expected.items():
            self.assertAlmostEqual(output["residuals_s"][name], value, places=9)

    def test_decimal_arrivals_of_a_source_in_line_are_not_flagged(self):
        # By construction: the source is at (-900, 0) m and the sound speed is
        # 1500 m/s. The sensors a, b and d are 900, 1200 and 750 m from it, and
        # c is 1500 m away (300 times the triangle 3-4-5), so a call emitted at
        # 0 s arrives at 0.6, 0.8, 1.0 and 0.5 s. The source is in line with a
        # and b, which are 300 m apart: their arrivals differ by 0.2 s, exactly
        # the time sound needs between them. The floats nearest to 0.6 and 0.8
        # differ by a little more than 0.2, so the binary values would flag the
        # pair. Property: both uncertainties are 0, so the largest shift is 0.
        data = {
            "sensors": {"a": [0, 0], "b": [300, 0], "c": [0, 1200], "d": [-900, 750]},
            "arrivals_s": {"a": 0.6, "b": 0.8, "c": 1.0, "d": 0.5},
            "sound_speed_m_s": 1500,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.001,
            "max_position_shift_m": 1,
        }
        # The same call on a clock that reads epoch seconds: a float holds
        # these times to about 0.0000002 s only.
        epoch = {"a": 1700000000.6, "b": 1700000000.8, "c": 1700000001.0}
        epoch["d"] = 1700000000.5
        for label, arrivals in [("from 0 s", data["arrivals_s"]), ("epoch", epoch)]:
            with self.subTest(label):
                output = run(self.NAME, **dict(data, arrivals_s=arrivals))
                self.assert_outcome(output, "pass")
                self.assertEqual(output["impossible_pairs"], [])
                self.assertEqual(output["position_m"], [-900.0, 0.0])
                self.assertAlmostEqual(output["worst_residual_s"], 0.0, places=12)
                self.assertEqual(output["largest_position_shift_m"], 0.0)
        # By construction: 0.001 s more at b is 0.001 s more than sound allows.
        late = dict(data, arrivals_s=dict(data["arrivals_s"], b=0.801))
        output = run(self.NAME, **late)
        self.assert_outcome(
            output,
            "finding",
            "arrivals at a and b differ by 0.201000000 s, "
            "above the largest possible 0.200000000 s",
        )
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])

    def test_difference_just_above_the_largest_possible(self):
        # By construction: the arrival at a is 1/1024 s later than sound allows.
        # a is 3728.0 m from c and 3734.1 m from d, which sound covers in 2.43 s,
        # and its arrival trails theirs by 1.38 and 1.19 s.
        data = self.in_line()
        data["arrivals_s"]["a"] += 1 / 1024
        output = run(self.NAME, **data)
        # By hand: 1 + 1/1024 = 1.0009765625 s. The reason gives nine decimals,
        # and the first eight are compared, which do not depend on how the
        # last one is rounded.
        self.assert_outcome(
            output,
            "finding",
            "arrivals at a and b differ by 1.00097656",
            "above the largest possible 1.000000000 s",
        )
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])
        # Every pair is checked, not only the pairs with the reference sensor.
        data["sensors"] = {name: data["sensors"][name] for name in "cdab"}
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "arrivals at a and b differ")
        self.assertEqual(output["reference_sensor"], "c")
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])

    def test_timing_slack_is_twice_the_uncertainty_of_one_arrival(self):
        # By construction, from in_line(): sound needs exactly 1 s from b to a.
        # With a timing uncertainty of 0.25 s for each arrival the two arrivals
        # may differ by 1 + 2 * 0.25 = 1.5 s. The arrival at a moved 0.5 s later
        # differs from that at b by exactly 1.5 s, which is not above the
        # largest possible. One 1024th of a second more is above it. All the
        # numbers are exact in a float.
        # The other pairs with a stay possible: a is 3728.0 m from c and
        # 3734.1 m from d, which sound covers in 2.43 s, and its arrival trails
        # theirs by at most 2.501 - 0.625 = 1.876 s.
        data = self.in_line(timing_uncertainty_s=0.25, max_position_shift_m=None)
        data["arrivals_s"]["a"] += 0.5
        output = run(self.NAME, **data)
        self.assertEqual(output["impossible_pairs"], [])
        self.assertIsNotNone(output["position_m"])
        data["arrivals_s"]["a"] += 1 / 1024
        output = run(self.NAME, **data)
        self.assert_outcome(
            output, "finding", "above the largest possible 1.500000000 s"
        )
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])

    def test_finding_above_the_residual_limit(self):
        # Independent calculation: with the arrival at h3 moved 0.05 s later no
        # pair is impossible (h3 then trails h1 by 0.8 s over 1886.1 m), but four
        # arrivals no longer fit one position. solved() gives the position and
        # residuals() the arrival-time differences it leaves unexplained.
        data = self.moved("h3", 0.05, max_residual_s=0.01, max_position_shift_m=100)
        position = [float(v) for v in self.solved(data)]
        residuals = self.residuals(data, position)
        worst = max(abs(r) for r in residuals.values())
        self.assertGreater(worst, 0.04)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            f"worst residual {worst:.9f} s exceeds max_residual_s 0.010000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["impossible_pairs"], [])
        for got, wanted in zip(output["position_m"], position):
            self.assertAlmostEqual(got, wanted, places=9)
        self.assertEqual(sorted(output["residuals_s"]), ["h2", "h3", "h4"])
        for name, wanted in residuals.items():
            self.assertAlmostEqual(output["residuals_s"][name], wanted, places=12)
        self.assertAlmostEqual(output["worst_residual_s"], worst, places=12)
        # The same arrivals pass a limit above the worst residual.
        output = run(self.NAME, **dict(data, max_residual_s=0.05))
        self.assert_outcome(output, "pass")

    def test_worst_residual_is_the_largest_in_size_when_all_are_negative(self):
        # Independent calculation, as in the test above, with the arrival at h3
        # moved 0.05 s earlier instead of later. No pair is impossible: h3 then
        # trails h1 by 0.7 s over 1886.1 m. Every residual is then below zero,
        # so the worst one is the most negative, taken without its sign.
        data = self.moved("h3", -0.05, max_residual_s=0.01, max_position_shift_m=1000)
        position = [float(v) for v in self.solved(data)]
        residuals = self.residuals(data, position)
        self.assertTrue(all(r < -0.001 for r in residuals.values()), residuals)
        worst = -min(residuals.values())
        self.assertGreater(worst, 0.04)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            f"worst residual {worst:.9f} s exceeds max_residual_s 0.010000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["impossible_pairs"], [])
        for name, wanted in residuals.items():
            self.assertAlmostEqual(output["residuals_s"][name], wanted, places=12)
        self.assertAlmostEqual(output["worst_residual_s"], worst, places=12)

    def test_raised_sound_speed_moves_the_position_farther_than_lowered(self):
        # By hand: with the unknown R replaced by speed * R, the left side of
        # every equation is free of the sound speed and the right side is
        # |p|^2 / 2 - speed^2 * dt^2 / 2. The solved position is therefore
        # s0 - speed^2 * v for two fixed vectors s0 and v. Raising the speed c
        # by e moves it by |v| * (2 c e + e^2), and lowering it moves it by
        # |v| * (2 c e - e^2), so the two shifts are in the ratio
        # (2 c + e) / (2 c - e) and the raised speed always gives the larger.
        # No layout can make the lowered speed decide the result, which is why
        # no test has one. Checked here by the independent exact calculation.
        for label, data in [
            ("the worked example", self.case(timing_uncertainty_s=0)),
            ("a wide uncertainty", self.case(sound_speed_uncertainty_m_s=384)),
            ("inconsistent arrivals", self.moved("h3", 0.05)),
            ("three dimensions", self.case(self.SPACE, (100, -200, 300))),
        ]:
            with self.subTest(label):
                data["timing_uncertainty_s"] = 0
                speed = Fraction(data["sound_speed_m_s"])
                error = Fraction(data["sound_speed_uncertainty_m_s"])
                base = self.solved(data)
                up, down = (
                    sum(
                        (a - b) ** 2
                        for a, b in zip(base, self.solved(data, speed=speed + sign))
                    )
                    for sign in (error, -error)
                )
                # The squares of the two shifts, compared exactly in fractions.
                ratio = (2 * speed + error) / (2 * speed - error)
                self.assertGreater(down, 0)
                self.assertEqual(up, down * ratio**2)
                output = run(self.NAME, **data)
                self.assertAlmostEqual(
                    output["largest_position_shift_m"], math.sqrt(up), places=9
                )

    def test_finding_above_the_shift_limit(self):
        # Independent calculation: shift() gives 4.993683 m for the worked
        # example, from the sound speed raised by 8 m/s.
        data = self.case(max_position_shift_m=4)
        self.assertEqual(f"{self.shift(data):.6f}", "4.993683")
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "largest position shift 4.993683 m exceeds "
            "max_position_shift_m 4.000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["position_m"], [500.0, 200.0])
        self.assert_outcome(run(self.NAME, **self.case(max_position_shift_m=5)), "pass")

    def test_both_limits_exceeded(self):
        data = self.moved("h3", 0.05, max_residual_s=0.01, max_position_shift_m=1)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output, "finding", "exceeds max_residual_s", "exceeds max_position_shift_m"
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_undetermined_for_too_few_sensors(self):
        # Three sensors in a plane and four in space fix a position, but the
        # linear solution needs one more: four in 2-D and five in 3-D, the
        # minimum that references/sources.md records. By construction: the
        # layouts are cut to 3, 4 and 1 sensors.
        for label, data, text in [
            ("2-D", self.case(self.PLANE[:3]), "3 given, 4 needed in 2-D"),
            ("3-D", self.case(self.SPACE[:4], (1, 2, 3)), "4 given, 5 needed in 3-D"),
            ("one sensor", self.case(self.PLANE[:1]), "too few sensors: 1 given"),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **data)
                self.assert_outcome(output, "undetermined", text)
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(output["impossible_pairs"], [])
                self.assertEqual(output["reference_sensor"], "h1")
                self.assert_nothing_solved(output)

    def test_undetermined_for_collinear_sensors(self):
        # Four sensors on one line cannot tell the two sides of the line apart.
        output = run(self.NAME, **self.case(self.LINE))
        self.assert_outcome(output, "undetermined", "ill-conditioned")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["impossible_pairs"], [])
        self.assert_nothing_solved(output)

    def test_undetermined_for_sensors_collinear_to_float_rounding(self):
        # Sensors at k * (0.1, 0.3) km are on one line, but k * 0.3 is not three
        # times k * 0.1 in a float, so the system is singular only up to
        # rounding. The stated tolerance still calls it ill-conditioned.
        sensors = {f"h{k}": [k * 0.1 * 1000, k * 0.3 * 1000] for k in range(1, 5)}
        self.assertNotEqual(sensors["h3"][1], 3 * sensors["h3"][0])
        arrivals = {
            name: math.dist(point, [900, -300]) / self.SPEED
            for name, point in sensors.items()
        }
        output = run(self.NAME, **self.case(sensors=sensors, arrivals_s=arrivals))
        self.assert_outcome(output, "undetermined", "ill-conditioned")
        self.assert_nothing_solved(output)

    def test_undetermined_for_a_source_on_a_symmetry_axis(self):
        # By hand, with the sensor at (480, 1152) as the reference and distances
        # in metres: the other three sensors are (0, -2304), (-1344, 0) and
        # (-1344, -2304) away and 0, 192 and 192 m farther from the source. The
        # third row of the system is the sum of the first two, on both sides, so
        # every point of a curve fits the arrival times.
        output = run(self.NAME, **self.case(self.RECTANGLE, source=(0, 0)))
        self.assert_outcome(output, "undetermined", "ill-conditioned")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["impossible_pairs"], [])
        self.assert_nothing_solved(output)

    def test_rectangle_locates_a_source_off_its_axes(self):
        # The same rectangle fixes a source that is on neither axis of symmetry.
        # By construction: the arrival times are the distances to a source at
        # (100, 300) m divided by the sound speed, consistent to float rounding.
        sensors = self.case(self.RECTANGLE, source=(0, 0))["sensors"]
        arrivals = {
            name: math.dist(point, [100, 300]) / self.SPEED
            for name, point in sensors.items()
        }
        data = self.case(sensors=sensors, arrivals_s=arrivals)
        output = run(self.NAME, **dict(data, max_position_shift_m=None))
        self.assertAlmostEqual(output["position_m"][0], 100, places=6)
        self.assertAlmostEqual(output["position_m"][1], 300, places=6)

    def test_undetermined_when_a_moved_input_leaves_no_solution(self):
        # By construction: the rectangle with the source on its axis, but with
        # the arrival at h4 one 64th of a second early. That system has one
        # solution. Moving the arrival at h4 later by its uncertainty of 1/64 s
        # gives back the system of the test above, which has none, so the
        # largest shift cannot be given.
        data = self.case(
            self.RECTANGLE,
            source=(0, 0),
            sound_speed_uncertainty_m_s=0,
            timing_uncertainty_s=1 / 64,
            max_residual_s=1,
            max_position_shift_m=100000,
        )
        data["arrivals_s"]["h4"] -= 1 / 64
        output = run(self.NAME, **data)
        self.assert_outcome(output, "undetermined", "moved by its uncertainty")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertIsNone(output["largest_position_shift_m"])
        self.assertEqual(
            output["position_m"], [float(v) for v in self.solved(data)]
        )
        self.assertIsNotNone(output["worst_residual_s"])

    def test_undetermined_without_a_limit(self):
        for key, judged in [
            ("max_residual_s", "worst residual"),
            ("max_position_shift_m", "largest position shift"),
        ]:
            for label, null in (("absent", False), ("null", True)):
                with self.subTest(key=key, limit=label):
                    data = self.case()
                    del data[key]
                    if null:
                        data[key] = None
                    output = run(self.NAME, **data)
                    self.assert_outcome(
                        output,
                        "undetermined",
                        f"{key} is not declared, so the {judged} was not judged",
                    )
                    self.assertEqual(len(output["reasons"]), 1)
                    # The numbers are still returned, as in the worked example.
                    self.assertEqual(output["position_m"], [500.0, 200.0])
                    self.assertEqual(output["worst_residual_s"], 0.0)
                    self.assertAlmostEqual(
                        output["largest_position_shift_m"],
                        self.shift(data),
                        places=9,
                    )

    def test_every_undetermined_check_is_named(self):
        # By construction: PLANE[:3] has three sensors, and no limit is declared.
        data = self.case(self.PLANE[:3], max_residual_s=None)
        del data["max_position_shift_m"]
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "undetermined",
            "too few sensors: 3 given",
            "max_residual_s is not declared",
            "max_position_shift_m is not declared",
        )
        self.assertEqual(len(output["reasons"]), 3)

    def test_finding_takes_precedence(self):
        # By construction: two sensors 1536 m apart, which sound covers in 1 s,
        # and arrivals 2 s apart. The pair is impossible, and two sensors are too
        # few for a position, which needs four in 2-D.
        data = {
            "sensors": {"a": [0, 0], "b": [1536, 0]},
            "arrivals_s": {"a": 0, "b": 2},
            "sound_speed_m_s": self.SPEED,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.001,
            "max_position_shift_m": 10,
        }
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "arrivals at a and b differ by 2.000000000 s, "
            "above the largest possible 1.000000000 s",
            "too few sensors: 2 given, 4 needed in 2-D",
        )
        self.assertEqual(len(output["reasons"]), 2)
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])
        self.assert_nothing_solved(output)
        # An undeclared limit is named as well.
        output = run(self.NAME, **dict(data, max_residual_s=None))
        self.assert_outcome(
            output,
            "finding",
            "a and b",
            "too few sensors: 2 given",
            "max_residual_s is not declared",
        )
        self.assertEqual(len(output["reasons"]), 3)

    def test_finding_with_an_undeclared_limit(self):
        # The residual finding of test_finding_above_the_residual_limit, with no
        # limit for the shift.
        data = self.moved("h3", 0.05, max_residual_s=0.01, max_position_shift_m=None)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "exceeds max_residual_s 0.010000000",
            "max_position_shift_m is not declared",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_malformed_sensors_and_arrivals(self):
        good = self.case()
        sensors, arrivals = good["sensors"], good["arrivals_s"]
        places = sensors.items()
        for label, changes in [
            ("mixed 2-D and 3-D", {"sensors": dict(sensors, h4=[1, 2, 3])}),
            ("a coordinate too few", {"sensors": dict(sensors, h4=[1])}),
            ("a coordinate too many", {"sensors": dict(sensors, h4=[1, 2, 3, 4])}),
            ("a coordinate as text", {"sensors": dict(sensors, h4=["1", 2])}),
            ("a null coordinate", {"sensors": dict(sensors, h4=[None, 2])}),
            ("a boolean coordinate", {"sensors": dict(sensors, h4=[True, 2])}),
            ("a coordinate not finite", {"sensors": dict(sensors, h4=[math.nan, 2])}),
            ("a coordinate past a float", {"sensors": dict(sensors, h4=[10**400, 2])}),
            ("a sensor that is an object", {"sensors": dict(sensors, h4={"x": 1})}),
            ("a sensor that is a string", {"sensors": dict(sensors, h4="12")}),
            ("a null sensor", {"sensors": dict(sensors, h4=None)}),
            ("every sensor in 1-D", {"sensors": {n: p[:1] for n, p in places}}),
            ("every sensor in 4-D", {"sensors": {n: p + p for n, p in places}}),
            ("no coordinates at all", {"sensors": dict.fromkeys(sensors, [])}),
            ("no sensor", {"sensors": {}, "arrivals_s": {}}),
            ("sensors as a list", {"sensors": list(sensors.values())}),
            ("null sensors", {"sensors": None}),
            ("an arrival for an unknown sensor", {"arrivals_s": dict(arrivals, h9=13)}),
            ("a sensor without an arrival", {"arrivals_s": {"h1": 12.3125}}),
            ("an arrival as text", {"arrivals_s": dict(arrivals, h2="12.8125")}),
            ("a null arrival", {"arrivals_s": dict(arrivals, h2=None)}),
            ("a boolean arrival", {"arrivals_s": dict(arrivals, h2=True)}),
            ("an arrival not finite", {"arrivals_s": dict(arrivals, h2=math.inf)}),
            ("arrivals as a list", {"arrivals_s": list(arrivals.values())}),
            ("null arrivals", {"arrivals_s": None}),
            (
                "arrivals too far apart to report",
                {"arrivals_s": dict(arrivals, h1=-1e308, h2=1e308)},
            ),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **dict(good, **changes))

    def test_malformed_numbers(self):
        for label, changes in [
            ("zero sound speed", {"sound_speed_m_s": 0}),
            ("negative sound speed", {"sound_speed_m_s": -1536}),
            ("sound speed as text", {"sound_speed_m_s": "1536"}),
            ("null sound speed", {"sound_speed_m_s": None}),
            ("boolean sound speed", {"sound_speed_m_s": True}),
            ("negative speed uncertainty", {"sound_speed_uncertainty_m_s": -8}),
            ("uncertainty equal to the speed", {"sound_speed_uncertainty_m_s": 1536}),
            ("null speed uncertainty", {"sound_speed_uncertainty_m_s": None}),
            ("negative timing uncertainty", {"timing_uncertainty_s": -0.001}),
            ("timing uncertainty as text", {"timing_uncertainty_s": "0.001"}),
            ("null timing uncertainty", {"timing_uncertainty_s": None}),
            ("timing uncertainty not finite", {"timing_uncertainty_s": math.nan}),
            ("negative residual limit", {"max_residual_s": -0.002}),
            ("residual limit as text", {"max_residual_s": "0.002"}),
            ("boolean residual limit", {"max_residual_s": False}),
            ("negative shift limit", {"max_position_shift_m": -10}),
            ("shift limit as a list", {"max_position_shift_m": [10]}),
            ("shift limit not finite", {"max_position_shift_m": math.inf}),
            ("residual limit past a float", {"max_residual_s": 10**400}),
            ("sound speed past a float", {"sound_speed_m_s": 10**400}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_numbers_too_extreme_to_report(self):
        # By construction: the numbers are finite, so each passes the check of
        # its own type and range, but a result is not a finite number. The
        # smallest float above zero as the sound speed makes a residual, which
        # is a distance divided by the speed, infinite. Coordinates of 1e200 m
        # have squares beyond a float.
        tiny = self.case(sound_speed_m_s=5e-324, sound_speed_uncertainty_m_s=0)
        far = self.case()
        far["sensors"] = {n: [v * 1e200 for v in p] for n, p in far["sensors"].items()}
        for label, data in [("a sound speed near zero", tiny), ("far sensors", far)]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, "too large to report"):
                    run(self.NAME, **data)

    def test_missing_required_keys(self):
        for key in (
            "sensors",
            "arrivals_s",
            "sound_speed_m_s",
            "sound_speed_uncertainty_m_s",
            "timing_uncertainty_s",
        ):
            with self.subTest(key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)

    def test_command_reports_malformed_input(self):
        data = self.case(sound_speed_m_s=0)
        self.assert_command_rejects(data)


class AcousticUnitsAndCalibrationTests(InputCheckTests):
    """Sound levels from fractions of digital full scale.

    Every level is worked by hand from round numbers: a factor of 10 in voltage
    or pressure is 20 dB, and a factor of 10 in the window is 10 dB of exposure.
    """

    NAME = "acoustic-units-and-calibration"
    LEVELS = ("spl_rms_db", "spl_zero_to_peak_db", "sel_db")
    # What no level can be stated without.
    NEEDED = (
        "adc_full_scale_v",
        "full_scale_convention",
        "gain_db",
        "sensitivity",
        "averaging_window_s",
        "band_hz",
    )
    # An invented microphone recording. The ADC reaches full scale at 1 V zero
    # to peak, so the RMS is 0.002 V and the peak 0.02 V. A sensitivity of
    # -40 dB re 1 V/Pa is 0.01 V/Pa, so the pressures are 0.2 Pa and 2 Pa. Over
    # the reference of 20 µPa that is 10^4 and 10^5: 80 and 100 dB. The window
    # of 100 s adds 10 * log10(100) = 20 dB: an exposure level of 100 dB.
    AIR = {
        "medium": "air",
        "rms_fraction_fs": 0.002,
        "peak_fraction_fs": 0.02,
        "adc_full_scale_v": 1,
        "full_scale_convention": "zero-to-peak",
        "gain_db": 0,
        "sensitivity": {"value": -40, "unit": "dB re 1 V/Pa"},
        "averaging_window_s": 100,
        "band_hz": [20, 20000],
        "clipped_samples": 0,
        "uncertainties_db": [0.3, 0.4],
        "max_uncertainty_db": 1,
    }

    def case(self, **changes):
        """Return the input of the worked example, an invented hydrophone recording."""
        data = {
            "medium": "water",
            "rms_fraction_fs": 0.01,
            "peak_fraction_fs": 0.1,
            "adc_full_scale_v": 2,
            "full_scale_convention": "peak-to-peak",
            "gain_db": 20,
            "sensitivity": {"value": -180, "unit": "dB re 1 V/µPa"},
            "averaging_window_s": 10,
            "band_hz": [100, 10000],
            "clipped_samples": 0,
            "uncertainties_db": [0.3, 0.4],
            "max_uncertainty_db": 1,
        }
        data.update(changes)
        return data

    def without(self, key, null):
        """Return the worked example with a key left out or given as null."""
        data = self.case()
        del data[key]
        if null:
            data[key] = None
        return data

    def levels(self, output):
        return [output[key] for key in self.LEVELS]

    def test_worked_example(self):
        # By hand: 2 V peak to peak is 1 V zero to peak, so the RMS is 0.01 V,
        # which is -40 dB re 1 V, and the peak 0.1 V, which is -20 dB re 1 V.
        # Less the sensitivity of -180 dB re 1 V/µPa and the gain of 20 dB:
        # -40 + 180 - 20 = 120 and -20 + 180 - 20 = 140 dB re 1 µPa. The window
        # of 10 s adds 10 dB: an exposure level of 130 dB re 1 µPa² s. The
        # combined uncertainty is sqrt(0.09 + 0.16) = sqrt(0.25) = 0.5 dB.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        expected = {
            "outcome": "pass",
            "reasons": [],
            "spl_rms_db": 120.0,
            "spl_rms_reference": "dB re 1 µPa",
            "spl_zero_to_peak_db": 140.0,
            "spl_zero_to_peak_reference": "dB re 1 µPa",
            "sel_db": 130.0,
            "sel_reference": "dB re 1 µPa² s",
            "averaging_window_s": 10.0,
            "band_hz": [100.0, 10000.0],
            "combined_uncertainty_db": 0.5,
        }
        self.assertEqual(output, expected)
        # The committed output was written from the same hand calculation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), expected)

    def test_air_with_a_zero_to_peak_full_scale(self):
        # By hand: see AIR.
        output = run(self.NAME, **self.AIR)
        self.assert_outcome(output, "pass")
        self.assertEqual(self.levels(output), [80.0, 100.0, 100.0])
        self.assertEqual(output["spl_rms_reference"], "dB re 20 µPa")
        self.assertEqual(output["spl_zero_to_peak_reference"], "dB re 20 µPa")
        self.assertEqual(output["sel_reference"], "dB re (20 µPa)² s")
        self.assertEqual(output["averaging_window_s"], 100.0)
        self.assertEqual(output["band_hz"], [20.0, 20000.0])

    def test_the_three_sensitivity_units_agree(self):
        # By hand: 0.01 V/Pa is 10 mV/Pa and -40 dB re 1 V/Pa. One pascal is
        # 10^6 µPa, so it is also 10^-8 V/µPa: -160 dB re 1 V/µPa.
        for value, unit in [
            (-40, "dB re 1 V/Pa"),
            (10, "mV/Pa"),
            (-160, "dB re 1 V/µPa"),
        ]:
            with self.subTest(unit):
                data = dict(self.AIR, sensitivity={"value": value, "unit": unit})
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), [80.0, 100.0, 100.0])
        # The same hydrophone in the other two units: -180 dB re 1 V/µPa is
        # -60 dB re 1 V/Pa, which is 0.001 V/Pa or 1 mV/Pa.
        for value, unit in [(-60, "dB re 1 V/Pa"), (1, "mV/Pa")]:
            with self.subTest(unit, medium="water"):
                data = self.case(sensitivity={"value": value, "unit": unit})
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])

    def test_unit_spelled_with_either_micro_character(self):
        # The micro sign U+00B5 and the Greek letter mu U+03BC look the same.
        # The levels are those of the worked example, derived by hand there.
        for label, unit in [
            ("micro sign", "dB re 1 V/\u00b5Pa"),
            ("Greek mu", "dB re 1 V/\u03bcPa"),
        ]:
            with self.subTest(label):
                data = self.case(sensitivity={"value": -180, "unit": unit})
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])

    def test_each_full_scale_convention(self):
        # By hand: 20 V peak to peak is 10 V zero to peak, ten times the 1 V of
        # the worked example, so every level is 20 dB higher.
        for volts, convention in [(20, "peak-to-peak"), (10, "zero-to-peak")]:
            with self.subTest(convention):
                data = self.case(
                    adc_full_scale_v=volts, full_scale_convention=convention
                )
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), [140.0, 160.0, 150.0])
        # The same 2 V read as zero to peak is twice the voltage of the worked
        # example. Independent calculation: 20 * log10(2) = 6.0206 dB more.
        output = run(self.NAME, **self.case(full_scale_convention="zero-to-peak"))
        self.assert_outcome(output, "pass")
        step = 20 * math.log10(2)
        self.assertAlmostEqual(step, 6.0206, places=4)
        for level, example in zip(self.levels(output), (120, 140, 130)):
            self.assertAlmostEqual(level, example + step, places=6)

    def test_gain_and_sensitivity_lower_the_level(self):
        # By hand: the worked example has 120, 140 and 130 dB. A gain of 0 dB in
        # place of 20 dB leaves 20 dB more pressure for the same voltage. So
        # does a hydrophone that is 20 dB less sensitive.
        for label, changes in [
            ("no gain", {"gain_db": 0}),
            (
                "less sensitive",
                {"sensitivity": {"value": -200, "unit": "dB re 1 V/µPa"}},
            ),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **self.case(**changes))
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), [140.0, 160.0, 150.0])
        # A negative gain is an attenuator: 20 dB of it instead of 20 dB of gain
        # is 40 dB more pressure.
        output = run(self.NAME, **self.case(gain_db=-20))
        self.assertEqual(self.levels(output), [160.0, 180.0, 170.0])

    def test_exposure_level_follows_the_window(self):
        # By hand: over 1 s the exposure level equals the RMS level, 120 dB.
        # Over 1000 s it is 30 dB higher, over 0.1 s it is 10 dB lower.
        for window, sel in [(1, 120.0), (1000, 150.0), (0.1, 110.0)]:
            with self.subTest(window=window):
                output = run(self.NAME, **self.case(averaging_window_s=window))
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), [120.0, 140.0, sel])

    def test_rms_equal_to_the_peak_at_full_scale(self):
        # By hand: a square wave that fills the scale has an RMS equal to its
        # peak, 1 V, which is 0 dB re 1 V: 0 + 180 - 20 = 160 dB for both. The
        # window of 10 s adds 10 dB: an exposure level of 170 dB.
        output = run(self.NAME, **self.case(rms_fraction_fs=1, peak_fraction_fs=1))
        self.assert_outcome(output, "pass")
        self.assertEqual(self.levels(output), [160.0, 160.0, 170.0])

    def test_pass_with_the_uncertainty_at_the_limit(self):
        # By hand: sqrt(3^2 + 4^2) = 5 dB, which equals the limit.
        data = self.case(uncertainties_db=[3, 4], max_uncertainty_db=5)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["combined_uncertainty_db"], 5.0)
        # One component is its own combination, and a zero adds nothing.
        for parts in ([5], [0, 5, 0]):
            with self.subTest(parts=parts):
                output = run(self.NAME, **dict(data, uncertainties_db=parts))
                self.assert_outcome(output, "pass")
                self.assertEqual(output["combined_uncertainty_db"], 5.0)

    def test_finding_for_an_implausible_sign(self):
        for unit in ("dB re 1 V/µPa", "dB re 1 V/Pa"):
            with self.subTest(unit):
                data = self.case(sensitivity={"value": 180, "unit": unit})
                output = run(self.NAME, **data)
                self.assert_outcome(
                    output,
                    "finding",
                    f"sensitivity 180.000000 {unit} is positive, "
                    "which is implausible for this unit",
                )
                self.assertEqual(len(output["reasons"]), 1)
                # A level from a sensitivity with the wrong sign would be wrong
                # by twice its size, so none is returned.
                self.assertEqual(self.levels(output), [None, None, None])
                self.assertEqual(output["spl_rms_reference"], "dB re 1 µPa")
                # By hand, as in the worked example: sqrt(0.09 + 0.16) = 0.5 dB.
                self.assertEqual(output["combined_uncertainty_db"], 0.5)

    def test_sign_check_at_and_just_above_zero(self):
        # By hand: with a sensitivity of 0 dB re 1 V/µPa the levels of the
        # worked example are -40 - 0 - 20 = -60 and -20 - 0 - 20 = -40 dB, and
        # the exposure level is -60 + 10 = -50 dB. 0 dB re 1 V/Pa is
        # -120 dB re 1 V/µPa, which makes every level 120 dB higher.
        for unit, levels in [
            ("dB re 1 V/µPa", [-60.0, -40.0, -50.0]),
            ("dB re 1 V/Pa", [60.0, 80.0, 70.0]),
        ]:
            with self.subTest(unit):
                # Zero is not above zero: no finding, and the levels are given.
                data = self.case(sensitivity={"value": 0, "unit": unit})
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(self.levels(output), levels)
                # Half a decibel above zero is a finding, and no level is given.
                data = self.case(sensitivity={"value": 0.5, "unit": unit})
                output = run(self.NAME, **data)
                self.assert_outcome(
                    output, "finding", f"sensitivity 0.500000 {unit} is positive"
                )
                self.assertEqual(self.levels(output), [None, None, None])

    def test_a_value_in_millivolts_per_pascal_is_never_flagged(self):
        # The sign check reads the sign of a decibel value, and mV/Pa has none.
        # By hand: 2000 mV/Pa is 2 V/Pa. Independent calculation:
        # 20 * log10(2) = 6.0206 dB re 1 V/Pa, so every level is that much
        # below the levels for 0 dB re 1 V/Pa, which are 60, 80 and 70 dB.
        step = 20 * math.log10(2)
        self.assertAlmostEqual(step, 6.0206, places=4)
        data = self.case(sensitivity={"value": 2000, "unit": "mV/Pa"})
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        for level, at_zero in zip(self.levels(output), (60, 80, 70)):
            self.assertAlmostEqual(level, at_zero - step, places=6)
        # The same sensitivity in decibels is above zero, which is a finding.
        data = self.case(sensitivity={"value": step, "unit": "dB re 1 V/Pa"})
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "is positive")
        self.assertEqual(self.levels(output), [None, None, None])

    def test_finding_for_clipped_samples(self):
        output = run(self.NAME, **self.case(clipped_samples=3))
        self.assert_outcome(
            output, "finding", "clipped_samples is 3: clipping distorts the signal"
        )
        self.assertEqual(len(output["reasons"]), 1)
        # The levels of the worked example are still returned.
        self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])

    def test_finding_for_uncertainty_above_the_limit(self):
        # By hand, in test_worked_example: the combined uncertainty is 0.5 dB and
        # the levels are 120, 140 and 130 dB.
        output = run(self.NAME, **self.case(max_uncertainty_db=0.4))
        self.assert_outcome(
            output,
            "finding",
            "combined uncertainty 0.500000 dB exceeds max_uncertainty_db 0.400000 dB",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["combined_uncertainty_db"], 0.5)
        self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])
        # By hand: sqrt(3^2 + 4^2) = 5 dB is above a limit of 4.9 dB.
        data = self.case(uncertainties_db=[3, 4], max_uncertainty_db=4.9)
        self.assert_outcome(run(self.NAME, **data), "finding", "5.000000 dB exceeds")

    def test_every_finding_is_named(self):
        data = self.case(
            sensitivity={"value": 40, "unit": "dB re 1 V/Pa"},
            clipped_samples=1,
            max_uncertainty_db=0.25,
        )
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "sensitivity 40.000000 dB re 1 V/Pa is positive",
            "clipped_samples is 1",
            "exceeds max_uncertainty_db 0.250000 dB",
        )
        self.assertEqual(len(output["reasons"]), 3)

    def test_undetermined_without_a_constant_the_window_or_the_band(self):
        for key in self.NEEDED:
            for label, null in (("absent", False), ("null", True)):
                with self.subTest(key=key, value=label):
                    output = run(self.NAME, **self.without(key, null))
                    self.assert_outcome(
                        output,
                        "undetermined",
                        f"{key} is not available, so no level was computed",
                    )
                    self.assertEqual(len(output["reasons"]), 1)
                    # No level is returned, calibrated or not.
                    self.assertEqual(self.levels(output), [None, None, None])
                    # The references depend on the medium alone.
                    self.assertEqual(output["spl_rms_reference"], "dB re 1 µPa")
                    self.assertEqual(
                        output["spl_zero_to_peak_reference"], "dB re 1 µPa"
                    )
                    self.assertEqual(output["sel_reference"], "dB re 1 µPa² s")
                    # By hand, as in the worked example: sqrt(0.09 + 0.16) = 0.5 dB.
                    self.assertEqual(output["combined_uncertainty_db"], 0.5)

    def test_undetermined_with_the_required_keys_alone(self):
        output = run(
            self.NAME, medium="air", rms_fraction_fs=0.002, peak_fraction_fs=0.02
        )
        self.assert_outcome(
            output,
            "undetermined",
            *(f"{key} is not available" for key in self.NEEDED),
            "clipped_samples is not available",
            "uncertainties_db and max_uncertainty_db not declared",
        )
        self.assertEqual(len(output["reasons"]), 8)
        self.assertEqual(
            output,
            {
                "outcome": "undetermined",
                "reasons": output["reasons"],
                "spl_rms_db": None,
                "spl_rms_reference": "dB re 20 µPa",
                "spl_zero_to_peak_db": None,
                "spl_zero_to_peak_reference": "dB re 20 µPa",
                "sel_db": None,
                "sel_reference": "dB re (20 µPa)² s",
                "averaging_window_s": None,
                "band_hz": None,
                "combined_uncertainty_db": None,
            },
        )

    def test_undetermined_without_a_clipping_count(self):
        for label, null in (("absent", False), ("null", True)):
            with self.subTest(label):
                output = run(self.NAME, **self.without("clipped_samples", null))
                self.assert_outcome(
                    output,
                    "undetermined",
                    "clipped_samples is not available, so clipping was not checked",
                )
                self.assertEqual(len(output["reasons"]), 1)
                # The levels of the worked example are still returned.
                self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])

    def test_undetermined_without_a_limit_or_the_uncertainties(self):
        # By hand, in test_worked_example: the levels are 120, 140 and 130 dB,
        # and the combined uncertainty is 0.5 dB where the components are given.
        for key, combined in [("max_uncertainty_db", 0.5), ("uncertainties_db", None)]:
            for label, null in (("absent", False), ("null", True)):
                with self.subTest(key=key, value=label):
                    output = run(self.NAME, **self.without(key, null))
                    self.assert_outcome(
                        output,
                        "undetermined",
                        f"{key} not declared, so the uncertainty was not judged",
                    )
                    self.assertEqual(len(output["reasons"]), 1)
                    self.assertEqual(output["combined_uncertainty_db"], combined)
                    self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])
        data = self.case(uncertainties_db=None, max_uncertainty_db=None)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "undetermined",
            "uncertainties_db and max_uncertainty_db not declared",
        )
        self.assertEqual(len(output["reasons"]), 1)

    def test_every_undetermined_check_is_named(self):
        data = self.case(gain_db=None, clipped_samples=None)
        del data["band_hz"], data["max_uncertainty_db"]
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "undetermined",
            "gain_db is not available",
            "band_hz is not available",
            "clipped_samples is not available",
            "max_uncertainty_db not declared",
        )
        self.assertEqual(len(output["reasons"]), 4)

    def test_clipped_samples_take_precedence_over_a_missing_constant(self):
        for label, null in (("absent", False), ("null", True)):
            with self.subTest(label):
                data = self.without("gain_db", null)
                data["clipped_samples"] = 3
                output = run(self.NAME, **data)
                self.assert_outcome(
                    output,
                    "finding",
                    "clipped_samples is 3",
                    "gain_db is not available, so no level was computed",
                )
                self.assertEqual(len(output["reasons"]), 2)
                self.assertEqual(self.levels(output), [None, None, None])

    def test_finding_with_an_undeclared_limit(self):
        # The sign is judged without the other constants, and an undeclared
        # limit is named next to the finding.
        data = self.case(
            sensitivity={"value": 180, "unit": "dB re 1 V/µPa"},
            adc_full_scale_v=None,
            max_uncertainty_db=None,
        )
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "sensitivity 180.000000 dB re 1 V/µPa is positive",
            "adc_full_scale_v is not available",
            "max_uncertainty_db not declared",
        )
        self.assertEqual(len(output["reasons"]), 3)

    def test_malformed_medium_and_fractions(self):
        for label, changes in [
            ("an unknown medium", {"medium": "seawater"}),
            ("a medium in capitals", {"medium": "Water"}),
            ("a null medium", {"medium": None}),
            ("a medium as a list", {"medium": ["water"]}),
            ("a medium as a number", {"medium": 1}),
            ("RMS above the peak", {"rms_fraction_fs": 0.2}),
            ("a zero RMS", {"rms_fraction_fs": 0}),
            ("a negative RMS", {"rms_fraction_fs": -0.01}),
            ("a null RMS", {"rms_fraction_fs": None}),
            ("an RMS as text", {"rms_fraction_fs": "0.01"}),
            ("a boolean RMS", {"rms_fraction_fs": True, "peak_fraction_fs": 1}),
            ("an RMS not finite", {"rms_fraction_fs": math.nan}),
            ("a peak above full scale", {"peak_fraction_fs": 1.5}),
            ("a zero peak", {"rms_fraction_fs": 0, "peak_fraction_fs": 0}),
            ("a null peak", {"peak_fraction_fs": None}),
            ("a peak as text", {"peak_fraction_fs": "0.1"}),
            ("a peak not finite", {"peak_fraction_fs": math.inf}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_malformed_calibration_constants(self):
        def sensitivity(value, unit):
            return {"sensitivity": {"value": value, "unit": unit}}

        for label, changes in [
            ("a zero voltage", {"adc_full_scale_v": 0}),
            ("a negative voltage", {"adc_full_scale_v": -2}),
            ("a voltage as text", {"adc_full_scale_v": "2"}),
            ("a boolean voltage", {"adc_full_scale_v": True}),
            ("a voltage not finite", {"adc_full_scale_v": math.inf}),
            ("a voltage past a float", {"adc_full_scale_v": 10**400}),
            ("an unknown convention", {"full_scale_convention": "rms"}),
            ("a convention as a number", {"full_scale_convention": 2}),
            ("a convention as a list", {"full_scale_convention": ["peak-to-peak"]}),
            ("a gain as text", {"gain_db": "20"}),
            ("a boolean gain", {"gain_db": False}),
            ("a gain not finite", {"gain_db": math.nan}),
            ("an unknown unit", sensitivity(-180, "dB re 1 V/mPa")),
            ("a unit of another kind", sensitivity(-180, "dB re 1 µPa/V")),
            ("a null unit", sensitivity(-180, None)),
            ("a unit as a list", sensitivity(-180, ["mV/Pa"])),
            ("a negative value in mV/Pa", sensitivity(-10, "mV/Pa")),
            ("a zero value in mV/Pa", sensitivity(0, "mV/Pa")),
            ("a sensitivity value as text", sensitivity("-180", "dB re 1 V/µPa")),
            ("a null sensitivity value", sensitivity(None, "dB re 1 V/µPa")),
            ("a boolean sensitivity value", sensitivity(True, "mV/Pa")),
            ("a sensitivity value not finite", sensitivity(math.nan, "mV/Pa")),
            ("a sensitivity without a unit", {"sensitivity": {"value": -180}}),
            ("a sensitivity without a value", {"sensitivity": {"unit": "mV/Pa"}}),
            ("a sensitivity as a number", {"sensitivity": -180}),
            ("a sensitivity as a list", {"sensitivity": [-180, "dB re 1 V/µPa"]}),
            (
                "levels too large to report",
                dict(sensitivity(-1e308, "dB re 1 V/µPa"), gain_db=-1e308),
            ),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_malformed_window_band_and_clipping_count(self):
        for label, changes in [
            ("a zero window", {"averaging_window_s": 0}),
            ("a negative window", {"averaging_window_s": -10}),
            ("a window as text", {"averaging_window_s": "10"}),
            ("a boolean window", {"averaging_window_s": True}),
            ("a band with low equal to high", {"band_hz": [100, 100]}),
            ("a band with low above high", {"band_hz": [10000, 100]}),
            ("a band with a negative frequency", {"band_hz": [-100, 100]}),
            ("a band with one frequency", {"band_hz": [100]}),
            ("a band with three frequencies", {"band_hz": [100, 1000, 10000]}),
            ("a band as text", {"band_hz": "100-10000"}),
            ("a band as an object", {"band_hz": {"low": 100, "high": 10000}}),
            ("a band with a frequency as text", {"band_hz": ["100", 10000]}),
            ("a band with a null frequency", {"band_hz": [None, 10000]}),
            ("a band with a boolean frequency", {"band_hz": [False, 10000]}),
            ("a band not finite", {"band_hz": [100, math.inf]}),
            ("a negative count", {"clipped_samples": -1}),
            ("a count with a fraction", {"clipped_samples": 1.5}),
            ("a count as a float", {"clipped_samples": 3.0}),
            ("a count as text", {"clipped_samples": "0"}),
            ("a boolean count", {"clipped_samples": False}),
            ("a count as a list", {"clipped_samples": [0]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_malformed_uncertainties(self):
        for label, changes in [
            ("no component", {"uncertainties_db": []}),
            ("a negative component", {"uncertainties_db": [0.3, -0.4]}),
            ("a component as text", {"uncertainties_db": ["0.3", 0.4]}),
            ("a null component", {"uncertainties_db": [0.3, None]}),
            ("a boolean component", {"uncertainties_db": [True]}),
            ("a component not finite", {"uncertainties_db": [math.nan]}),
            ("components as a number", {"uncertainties_db": 0.5}),
            ("components as an object", {"uncertainties_db": {"gain": 0.3}}),
            # sqrt(2) * 1.5e308 is above the largest float, about 1.8e308.
            ("components too large to combine", {"uncertainties_db": [1.5e308] * 2}),
            ("a negative limit", {"max_uncertainty_db": -1}),
            ("a limit as text", {"max_uncertainty_db": "1"}),
            ("a boolean limit", {"max_uncertainty_db": True}),
            ("a limit as a list", {"max_uncertainty_db": [1]}),
            ("a limit not finite", {"max_uncertainty_db": math.inf}),
            ("a limit past a float", {"max_uncertainty_db": 10**400}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_values_that_must_be_above_zero(self):
        # Each message names the rule, so the error is the helper's own check
        # and not the one Python raises for the logarithm of such a number.
        # The gain is left out as well, so that no level is computed at all.
        in_mv = {"unit": "mV/Pa"}
        for label, changes, name in [
            ("a zero RMS", {"rms_fraction_fs": 0}, "rms_fraction_fs"),
            ("a negative RMS", {"rms_fraction_fs": -0.01}, "rms_fraction_fs"),
            ("a zero peak", {"peak_fraction_fs": 0}, "peak_fraction_fs"),
            ("a negative peak", {"peak_fraction_fs": -0.1}, "peak_fraction_fs"),
            ("a zero voltage", {"adc_full_scale_v": 0}, "adc_full_scale_v"),
            ("a negative voltage", {"adc_full_scale_v": -2}, "adc_full_scale_v"),
            ("a zero window", {"averaging_window_s": 0}, "averaging_window_s"),
            ("a negative window", {"averaging_window_s": -10}, "averaging_window_s"),
            (
                "a zero value in mV/Pa",
                {"sensitivity": dict(in_mv, value=0)},
                "a sensitivity in mV/Pa",
            ),
            (
                "a negative value in mV/Pa",
                {"sensitivity": dict(in_mv, value=-10)},
                "a sensitivity in mV/Pa",
            ),
        ]:
            for gain in (20, None):
                with self.subTest(label, gain=gain):
                    data = self.case(gain_db=gain, **changes)
                    with self.assertRaisesRegex(
                        ValueError, f"^{re.escape(name)} must be above zero$"
                    ):
                        run(self.NAME, **data)

    def test_optional_values_are_validated_when_a_constant_is_missing(self):
        # A wrong value is malformed even where no level could be computed.
        for label, changes in [
            ("an unknown unit", {"sensitivity": {"value": -180, "unit": "dBV"}}),
            ("a band with low above high", {"band_hz": [10000, 100]}),
            ("no component", {"uncertainties_db": []}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(gain_db=None, **changes))

    def test_missing_required_keys(self):
        for key in ("medium", "rms_fraction_fs", "peak_fraction_fs"):
            with self.subTest(key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def test_command_prints_the_references(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"spl_rms_reference": "dB re 1 µPa"', result.stdout)
        self.assertIn('"sel_reference": "dB re 1 µPa² s"', result.stdout)

    def test_command_reports_malformed_input(self):
        data = self.case(medium="seawater")
        self.assert_command_rejects(data)


class AnnotationFormatConversionTests(InputCheckTests):
    """Annotation tables of three programs turned into the shared event format.

    Every expected event is read off an invented table by hand. A value is the
    cell it was copied from. Only the end of an event in a table that covers
    several files is computed: the file offset plus the end less the begin.
    The line numbers in reasons and error texts, and the number of rows
    collapsed, are counted by hand on the table of the test. Its lines are
    numbered from 1: a header row is line 1, and a label file has no header.
    """

    NAME = "annotation-format-conversion"
    OUTPUT_KEYS = "outcome reasons events columns_not_carried rows_collapsed".split()
    RECORDING = {"name": "meadow-01.wav", "duration_s": 60, "sample_rate_hz": 48000}
    HEADER = (
        "Selection",
        "View",
        "Channel",
        "Begin Time (s)",
        "End Time (s)",
        "Low Freq (Hz)",
        "High Freq (Hz)",
        "Delta Time (s)",
        "Call type",
    )
    # The worked example: three selections, each listed once for the waveform
    # view and once for the spectrogram view. The table lines are numbered from
    # 1 and the header is line 1, so the selections start on lines 2, 4 and 6.
    SELECTIONS = (
        ("1", "1", "1.25", "1.75", "2000.0", "6000.0", "0.5", "song"),
        ("2", "1", "4.5", "5.0", "1500.0", "4500.0", "0.5", "call"),
        ("3", "1", "8.0", "9.5", "3000.0", "8000.0", "1.5", "song"),
    )
    TIMES = ("Begin Time (s)", "End Time (s)")
    BIRDNET_HEADER = "Start (s),End (s),Scientific name,Common name,Confidence,File"
    # One detection of a csv result, on line 2 under the header.
    DETECTION = "\n0.0,3.0,Parus major,Great Tit,0.5,a.wav\n"

    @staticmethod
    def tsv(*rows):
        """Return rows of cells as tab-separated lines."""
        return "".join("\t".join(row) + "\n" for row in rows)

    def table(self):
        """Return the selection table of the worked example."""
        rows = [self.HEADER]
        for selection, *rest in self.SELECTIONS:
            for view in ("Waveform 1", "Spectrogram 1"):
                rows.append((selection, view, *rest))
        return self.tsv(*rows)

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "format": "raven",
            "table": self.table(),
            "source_files": 1,
            "label_column": "Call type",
            "recording": dict(self.RECORDING),
        }
        data.update(changes)
        return data

    def convert(self, fmt, table, **changes):
        """Convert a table of one recording without a label column."""
        data = {"format": fmt, "table": table, "source_files": 1}
        data["recording"] = dict(self.RECORDING)
        data.update(changes)
        return run(self.NAME, **data)

    @staticmethod
    def event(
        row,
        start,
        end,
        low=None,
        high=None,
        label=None,
        score=None,
        recording="meadow-01.wav",
        channel=None,
    ):
        """Return an event read from a line of a table, with null where unsaid."""
        values = (recording, start, end, low, high, label, channel, score, row)
        return dict(zip(EVENT_KEYS, values))

    def assert_events(self, output, events, not_carried=(), collapsed=0):
        """Check the events, the columns left out and the rows collapsed.

        By hand: a table that lists each selection once has no row to collapse,
        which is the default here.
        """
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertEqual(output["events"], events)
        for event in output["events"]:
            self.assertEqual(list(event), list(EVENT_KEYS))
            # A channel is a whole number, written as 1 and not as 1.0.
            self.assertIn(type(event["channel"]), (int, type(None)))
        self.assertEqual(output["columns_not_carried"], list(not_carried))
        self.assertEqual(output["rows_collapsed"], collapsed)

    def assert_not_read(self, output, *reasons):
        """Check an output for a table that could not be converted."""
        self.assert_outcome(output, "undetermined", *reasons)
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        for key in self.OUTPUT_KEYS[2:]:
            self.assertIsNone(output[key])

    def example_events(self):
        # By hand: the first row of each selection, with its line number. The
        # second row of each, three rows in all, is the same selection in the
        # other view.
        return [
            self.event(2, 1.25, 1.75, 2000.0, 6000.0, "song", channel=1),
            self.event(4, 4.5, 5.0, 1500.0, 4500.0, "call", channel=1),
            self.event(6, 8.0, 9.5, 3000.0, 8000.0, "song", channel=1),
        ]

    def test_worked_example(self):
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        # View is never read. Delta Time is a measurement with no event key.
        self.assert_events(
            output, self.example_events(), ["View", "Delta Time (s)"], collapsed=3
        )
        # The committed output was written from the same reading of the table.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), output)

    def test_raven_columns_in_a_shuffled_order(self):
        # The same table with its columns reversed, so that the label and a
        # measurement stand to the left of the times. The events do not change.
        rows = [line.split("\t") for line in self.table().splitlines()]
        table = self.tsv(*(row[::-1] for row in rows))
        self.assertTrue(table.startswith("Call type\tDelta Time (s)\tHigh Freq (Hz)"))
        output = run(self.NAME, **self.case(table=table))
        self.assert_outcome(output, "pass")
        self.assert_events(
            output, self.example_events(), ["Delta Time (s)", "View"], collapsed=3
        )

    def test_raven_table_without_frequencies(self):
        # The two columns a selection table cannot do without. No event has a
        # frequency, so the sample rate is not needed for a pass.
        table = self.tsv(self.TIMES, ("1.25", "1.75"), ("4.5", "5"))
        expected = [self.event(2, 1.25, 1.75), self.event(3, 4.5, 5.0)]
        for label, recording in [
            ("no sample rate", {"name": "meadow-01.wav", "duration_s": 60}),
            ("a null sample rate", dict(self.RECORDING, sample_rate_hz=None)),
        ]:
            with self.subTest(label):
                output = self.convert("raven", table, recording=recording)
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected)

    def test_raven_label_column_is_optional(self):
        # Without label_column, or with null, the labels are null and the
        # annotation column is among those not carried over.
        for label, data in [
            ("absent", {"table": self.table()}),
            ("null", {"table": self.table(), "label_column": None}),
        ]:
            with self.subTest(label):
                output = self.convert("raven", **data)
                self.assert_outcome(output, "pass")
                self.assertEqual({e["label"] for e in output["events"]}, {None})
                not_carried = ["View", "Delta Time (s)", "Call type"]
                self.assertEqual(output["columns_not_carried"], not_carried)

    def test_raven_blank_cells_and_blank_lines(self):
        # A blank frequency, channel or label cell is null. A blank line is not
        # a row, and it still counts in the line numbers: the second selection
        # is on line 4. Windows line ends change nothing.
        header = ("Selection", "Channel", *self.TIMES)
        header += ("Low Freq (Hz)", "High Freq (Hz)", "Call type")
        first = ("1", "", "1.25", "1.75", "", "6000", "")
        table = self.tsv(header, first, (), ("2", "2", "4.5", "5"))
        expected = [
            self.event(2, 1.25, 1.75, None, 6000.0),
            self.event(4, 4.5, 5.0, channel=2),
        ]
        for label, text in [("unix", table), ("windows", table.replace("\n", "\r\n"))]:
            with self.subTest(label):
                output = self.convert("raven", text, label_column="Call type")
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected)

    def test_byte_order_mark(self):
        # In front of a header row the mark is dropped, so the first column is
        # still found. A label file has no header: its first time is then not
        # a number, and the error names line 1.
        output = run(self.NAME, **self.case(table="\ufeff" + self.table()))
        self.assert_outcome(output, "pass")
        self.assert_events(
            output, self.example_events(), ["View", "Delta Time (s)"], collapsed=3
        )
        table = "\ufeff" + self.BIRDNET_HEADER + self.DETECTION
        self.assert_outcome(self.convert("birdnet", table), "pass")
        with self.assertRaises(ValueError) as caught:
            self.convert("audacity", "\ufeff1\t2\tsong\n")
        self.assertIn("row 1:", str(caught.exception))

    def test_raven_rows_of_another_channel_are_not_collapsed(self):
        # Selection 1 is listed for two views on each of two channels: four
        # rows, two events, two rows collapsed.
        rows = [
            ("1", "Waveform 1", "1", "1.25", "1.75"),
            ("1", "Waveform 1", "2", "1.25", "1.75"),
            ("1", "Spectrogram 1", "1", "1.25", "1.75"),
            ("1", "Spectrogram 1", "2", "1.25", "1.75"),
        ]
        header = ("Selection", "View", "Channel", *self.TIMES)
        output = self.convert("raven", self.tsv(header, *rows))
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 1.25, 1.75, channel=1),
            self.event(3, 1.25, 1.75, channel=2),
        ]
        self.assert_events(output, expected, ["View"], collapsed=2)

    def test_raven_rows_without_a_selection_number_are_not_collapsed(self):
        # Without a Selection column nothing says that two rows are one
        # selection, so each row is an event.
        table = self.tsv(self.TIMES, ("1.25", "1.75"), ("1.25", "1.75"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 1.25, 1.75), self.event(3, 1.25, 1.75)]
        self.assert_events(output, expected)

    def test_raven_table_of_several_files(self):
        # A table over two files of 3600 s each. Begin Time counts from the
        # start of the first file and File Offset from the start of the file
        # that holds the selection. By hand: the first event keeps 10.25 to 11.
        # The second starts at its offset 1.5 and lasts 3603 - 3601.5 = 1.5 s,
        # so it ends at 3.
        header = ("Selection", "View", "Channel", *self.TIMES)
        rows = [
            ("1", "Spectrogram 1", "1", "10.25", "11", "a.wav", "10.25"),
            ("2", "Spectrogram 1", "1", "3601.5", "3603", "b.wav", "1.5"),
        ]
        recording = {"duration_s": 3600, "sample_rate_hz": 48000}
        for column in ("Begin File", "Begin Path"):
            with self.subTest(column):
                table = self.tsv((*header, column, "File Offset (s)"), *rows)
                output = self.convert(
                    "raven", table, source_files=2, recording=recording
                )
                self.assert_outcome(output, "pass")
                expected = [
                    self.event(2, 10.25, 11.0, channel=1, recording="a.wav"),
                    self.event(3, 1.5, 3.0, channel=1, recording="b.wav"),
                ]
                self.assert_events(output, expected, ["View"])

    def test_raven_table_written_by_birdnet(self):
        # The columns of the selection table that BirdNET-Analyzer 3.0.0
        # writes, over two files of 60 s. By hand: the detection in the second
        # file starts at its offset 3 and lasts 66 - 63 = 3 s, so it ends at 6.
        header = ("Selection", *self.TIMES, "Common Name", "Scientific Name")
        header += ("Species Code", "Confidence", "View", "Channel", "File Offset (s)")
        header += ("Low Freq (Hz)", "High Freq (Hz)", "Begin Path")
        name = ("Great Tit", "Parus major", "code-a", "0.9123", "Spectrogram 1", "1")
        table = self.tsv(
            header,
            ("1", "0.0", "3.0", *name, "0.0", "0", "15000", "/data/a.wav"),
            ("2", "63.0", "66.0", *name, "3.0", "0", "15000", "/data/b.wav"),
        )
        output = self.convert(
            "raven", table, source_files=2, label_column="Scientific Name"
        )
        self.assert_outcome(output, "pass")
        tit = "Parus major"
        expected = [
            self.event(2, 0.0, 3.0, 0.0, 15000.0, tit, None, "/data/a.wav", 1),
            self.event(3, 3.0, 6.0, 0.0, 15000.0, tit, None, "/data/b.wav", 1),
        ]
        not_carried = ["Common Name", "Species Code", "Confidence", "View"]
        self.assert_events(output, expected, not_carried)

    def test_raven_selection_numbers_restart_in_each_file(self):
        # Two tables joined into one: selection 1 of a.wav and selection 1 of
        # b.wav are two selections, not two views of one.
        table = self.tsv(
            ("Selection", *self.TIMES, "Begin File", "File Offset (s)"),
            ("1", "10.25", "11", "a.wav", "10.25"),
            ("1", "3601.5", "3603", "b.wav", "1.5"),
        )
        output = self.convert("raven", table, source_files=2)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["rows_collapsed"], 0)
        files = [event["recording"] for event in output["events"]]
        self.assertEqual(files, ["a.wav", "b.wav"])

    def test_birdnet_columns_in_a_shuffled_order(self):
        # A csv result with its columns in another order, one more column, and
        # a quoted common name that holds a comma. The score and the file of
        # each row go into the event; a detection has no frequency, so the
        # null sample rate does not stand in the way of a pass.
        table = (
            "week,File,Confidence,Common name,End (s),Scientific name,Start (s)\n"
            'x,a.wav,0.9123,"Tit, Great",3.0,Parus major,0.0\n'
            "x,b.wav,0.25,Blue Tit,9.0,Cyanistes caeruleus,6.0\n"
        )
        recording = {"duration_s": 60, "sample_rate_hz": None}
        output = self.convert("birdnet", table, source_files=2, recording=recording)
        self.assert_outcome(output, "pass")
        blue = "Cyanistes caeruleus"
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.9123, "a.wav"),
            self.event(3, 6.0, 9.0, None, None, blue, 0.25, "b.wav"),
        ]
        self.assert_events(output, expected, ["week", "Common name"])

    def test_birdnet_columns_in_the_documented_order(self):
        output = self.convert("birdnet", self.BIRDNET_HEADER + self.DETECTION)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])

    def test_audacity_by_position_without_frequency_lines(self):
        # No header: the first line is a label. The third column is the label
        # text and may be left out. No label has a frequency, so the sample
        # rate is not needed for a pass.
        table = "2.15\t3.5\tsong\n3.4\t6.1\n7\t8\tcall one\n"
        expected = [
            self.event(1, 2.15, 3.5, label="song"),
            self.event(2, 3.4, 6.1),
            self.event(3, 7.0, 8.0, label="call one"),
        ]
        for label, recording in [
            ("no sample rate", {"name": "meadow-01.wav", "duration_s": 60}),
            ("a null sample rate", dict(self.RECORDING, sample_rate_hz=None)),
        ]:
            with self.subTest(label):
                output = self.convert("audacity", table, recording=recording)
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected)

    def test_audacity_with_frequency_lines(self):
        # A line that starts with a backslash holds the low and the high
        # frequency of the label above it, and -1 where one is undefined. The
        # label on line 5 has no such line. The events keep the line number of
        # the label line.
        table = (
            "2\t2.5\tsong\n"
            "\\\t1484.669312\t2969.338523\n"
            "3\t3.5\tlow undefined\n"
            "\\\t-1.000000\t6334.588867\n"
            "4\t4.5\tno frequencies\n"
            "5\t5.5\thigh undefined\n"
            "\\\t8908.015625\t-1.000000\n"
        )
        output = self.convert("audacity", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(1, 2.0, 2.5, 1484.669312, 2969.338523, "song"),
            self.event(3, 3.0, 3.5, None, 6334.588867, "low undefined"),
            self.event(5, 4.0, 4.5, label="no frequencies"),
            self.event(6, 5.0, 5.5, 8908.015625, None, "high undefined"),
        ]
        self.assert_events(output, expected)

    def test_audacity_columns_past_the_third_are_not_carried(self):
        # A label file with a fourth and a fifth column, which the label format
        # does not define.
        table = "0.0\t3.0\tParus major\t0.9123\tx\n1\t2\tb\n"
        output = self.convert("audacity", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(1, 0.0, 3.0, label="Parus major"),
            self.event(2, 1.0, 2.0, label="b"),
        ]
        self.assert_events(output, expected, ["column 4", "column 5"])

    def test_recording_name_is_optional(self):
        # Without a name, a table that names no file gives events whose
        # recording is null.
        for label, recording in [
            ("absent", {"duration_s": 60}),
            ("null", {"name": None, "duration_s": 60}),
        ]:
            with self.subTest(label):
                output = self.convert("audacity", "1\t2\tsong\n", recording=recording)
                self.assert_outcome(output, "pass")
                expected = [self.event(1, 1.0, 2.0, label="song", recording=None)]
                self.assertEqual(output["events"], expected)

    def test_events_at_the_limits_pass(self):
        # An event that ends with the recording and reaches half the sample
        # rate is inside both limits.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        table = self.tsv(header, ("58.5", "60", "1000", "24000"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 58.5, 60.0, 1000.0, 24000.0)])

    def test_finding_when_collapsed_rows_disagree(self):
        # The spectrogram row of selection 2, on line 5, is changed. The first
        # row is still the one that is kept.
        for label, column, value in [
            ("in the begin time", 3, "4.25"),
            ("in the end time", 4, "5.5"),
            ("in the low frequency", 5, "1000.0"),
            ("in the high frequency", 6, "5000.0"),
        ]:
            with self.subTest(label):
                rows = [line.split("\t") for line in self.table().splitlines()]
                rows[4][column] = value
                output = run(self.NAME, **self.case(table=self.tsv(*rows)))
                self.assert_outcome(output, "finding", "rows 4 and 5")
                self.assertEqual(len(output["reasons"]), 1)
                self.assert_events(
                    output, self.example_events(), ["View", "Delta Time (s)"], 3
                )

    def test_finding_when_collapsed_rows_disagree_in_the_file_offset(self):
        # By hand: lines 2 and 3 are two views of selection 1 with the same
        # times, and with file offsets of 1 and 7. The start of the event is
        # the offset, so the rows disagree. The first row is kept: it starts
        # at 1 and lasts 11 - 10 = 1 s.
        header = ("Selection", "View", *self.TIMES, "File Offset (s)")
        first = ("1", "Waveform 1", "10", "11", "1")
        second = ("1", "Spectrogram 1", "10", "11")
        output = self.convert("raven", self.tsv(header, first, (*second, "7")))
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], ["rows 2 and 3 of one selection disagree"])
        self.assert_events(output, [self.event(2, 1.0, 2.0)], ["View"], collapsed=1)
        # With the same offset the two rows are one selection and nothing more.
        output = self.convert("raven", self.tsv(header, first, (*second, "1.0")))
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0)], ["View"], collapsed=1)

    def test_finding_when_collapsed_rows_disagree_in_the_label(self):
        # By hand: line 5 is the spectrogram row of selection 2. Its waveform
        # row, on line 4, holds the label "call" in the last column. The first
        # row is the one that is kept, so the events do not change.
        not_carried = ["View", "Delta Time (s)"]
        rows = [line.split("\t") for line in self.table().splitlines()]
        cells = [rows[line - 1][8] for line in (1, 4, 5)]
        self.assertEqual(cells, ["Call type", "call", "call"])
        for label, cell in [("another label", "song"), ("a blank label", "")]:
            with self.subTest(label):
                rows[4][8] = cell
                output = run(self.NAME, **self.case(table=self.tsv(*rows)))
                self.assert_outcome(output, "finding")
                reasons = ["rows 4 and 5 of one selection disagree"]
                self.assertEqual(output["reasons"], reasons)
                self.assert_events(output, self.example_events(), not_carried, 3)
        # Spaces around a label are not part of it.
        rows[4][8] = " call "
        output = run(self.NAME, **self.case(table=self.tsv(*rows)))
        self.assert_outcome(output, "pass")
        self.assert_events(output, self.example_events(), not_carried, 3)
        # Without label_column the column is not read, so it is not compared.
        rows[4][8] = "song"
        output = self.convert("raven", self.tsv(*rows))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["rows_collapsed"], 3)
        self.assertEqual({e["label"] for e in output["events"]}, {None})

    def test_finding_for_a_row_longer_than_the_header(self):
        # By hand: the header on line 1 has two columns, and line 3 has a third
        # cell that stands under no column. Each row still gives an event, read
        # from the cells under the header.
        after = "a cell stands after the last column of the header"
        events = [self.event(2, 1.0, 2.0), self.event(3, 3.0, 4.0)]
        table = self.tsv(self.TIMES, ("1", "2"), ("3", "4", "x"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [f"row 3: {after}"])
        self.assert_events(output, events)
        # Every such row is named, also one that is collapsed: here lines 2 and
        # 3, two views of selection 1 that agree in the columns of the header.
        header = ("Selection", *self.TIMES)
        table = self.tsv(header, ("1", "1", "2", "x"), ("1", "1", "2", "", "y"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [f"row 2: {after}", f"row 3: {after}"])
        self.assert_events(output, [self.event(2, 1.0, 2.0)], collapsed=1)
        # Blank cells after the last column, as a tab at the end of a line
        # leaves them, are not a finding.
        table = self.tsv(self.TIMES, ("1", "2", ""), ("3", "4", " ", ""))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, events)
        # A csv result: the file name on line 3 holds a comma. Without quotes
        # the row has seven cells under a header of six, and the file is read
        # as "b". In quotes the name is one cell.
        for label, file, recording, reasons in [
            ("without quotes", "b,1.wav", "b", [f"row 3: {after}"]),
            ("in quotes", '"b,1.wav"', "b,1.wav", []),
        ]:
            with self.subTest(label):
                late = f"3.0,6.0,Parus major,Great Tit,0.25,{file}\n"
                table = self.BIRDNET_HEADER + self.DETECTION + late
                output = self.convert("birdnet", table, source_files=2)
                self.assert_outcome(output, "finding" if reasons else "pass")
                self.assertEqual(output["reasons"], reasons)
                expected = [
                    self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
                    self.event(3, 3.0, 6.0, None, None, "Parus major", 0.25, recording),
                ]
                self.assert_events(output, expected, ["Common name"])
        # A table that is not converted has no rows to report: none is read,
        # so a cell that is not a number is not an error either.
        for row in ("1\t2", "soon\t2", "\t\tx"):
            with self.subTest(row=row):
                output = self.convert("raven", f"Begin Time (s)\n{row}\n")
                self.assert_not_read(output)
                self.assertEqual(output["reasons"], ["missing column 'End Time (s)'"])
        twice = self.BIRDNET_HEADER + ",File\n"
        output = self.convert("birdnet", twice + "soon,3,Parus major,,0.5,a,b,c\n")
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"], ["column 'File' is in the header more than once"]
        )

    def test_header_that_ends_in_a_separator(self):
        # By hand: the header names three columns and ends in a tab, and so
        # does each row. Nothing stands after the last column, and the column
        # that was not read is Note alone.
        header = (*self.TIMES, "Note", "")
        events = [self.event(2, 1.0, 2.0), self.event(3, 3.0, 4.0)]
        table = self.tsv(header, ("1", "2", "x", ""), ("3", "4", "y", " "))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, events, ["Note"])
        # Two tabs at the end, and blank cells of spaces, name no column either.
        table = self.tsv((*header, " ", ""), ("1", "2", "x"), ("3", "4", "y"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, events, ["Note"])
        # A cell under the separator belongs to no column, like any cell after
        # the last column of the header.
        table = self.tsv(header, ("1", "2", "x", "z"), ("3", "4", "y", ""))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        after = "row 2: a cell stands after the last column of the header"
        self.assertEqual(output["reasons"], [after])
        self.assert_events(output, events, ["Note"])
        # A csv result whose header and row end in a comma.
        table = self.BIRDNET_HEADER + "," + self.DETECTION.rstrip() + ",\n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])
        # A blank cell inside the header is a column without a name. It is
        # listed, since its cells are not carried over.
        table = self.tsv(("Begin Time (s)", "", "End Time (s)"), ("1", "x", "2"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0)], [""])

    def test_finding_for_a_start_at_or_after_the_end(self):
        # By hand: the label file has two lines. The second label is a point or
        # ends before it starts, and both lines still give an event.
        for label, start, end in [("a point", "4.5", "4.5"), ("reversed", "5", "4.5")]:
            with self.subTest(label):
                table = f"1\t2\tsong\n{start}\t{end}\tcall\n"
                output = self.convert("audacity", table)
                self.assert_outcome(output, "finding", "row 2: start")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(len(output["events"]), 2)

    def test_finding_for_an_event_past_the_duration(self):
        # The recording lasts 60 s and the detection on line 3 ends at 60.5 s.
        late = "57.5,60.5,Parus major,Great Tit,0.5,a.wav\n"
        output = self.convert("birdnet", self.BIRDNET_HEADER + self.DETECTION + late)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            ["row 3: end 60.500000000 s is past the duration 60.000000000 s"],
        )

    def test_finding_for_a_frequency_above_half_the_sample_rate(self):
        # Half of 48000 Hz is 24000 Hz. By hand: under the header on line 1 the
        # rows are lines 2 and 3, and the frequency is on line 3. In the label
        # file the frequency line belongs to the label on line 1.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        for label, low, high, named in [
            ("the high frequency", "1000", "24000.5", "24000.500000"),
            ("the low frequency alone", "30000", "", "30000.000000"),
        ]:
            with self.subTest(label):
                rows = [("1", "2", "1000", "2000"), ("3", "4", low, high)]
                output = self.convert("raven", self.tsv(header, *rows))
                self.assert_outcome(output, "finding")
                above = "Hz is above half the sample rate 48000.000000 Hz"
                self.assertEqual(output["reasons"], [f"row 3: {named} {above}"])
        output = self.convert("audacity", "1\t2\tsong\n\\\t1000\t24000.5\n")
        self.assert_outcome(output, "finding", "row 1: 24000.500000 Hz is above half")
        self.assertEqual(len(output["reasons"]), 1)

    def test_raven_file_relative_end_is_exact(self):
        # By hand: the end in its file is the file offset plus the end time
        # less the begin time, 59.7 + 3660.0 - 3659.7 = 60.0 and
        # 1.3 + 61.9 - 61.3 = 1.9. Each event ends with a recording of that
        # length, so it is inside the duration. In binary floating point both
        # sums come out a little above, which would be a finding.
        self.assertGreater(59.7 + (3660.0 - 3659.7), 60.0)
        self.assertGreater(1.3 + (61.9 - 61.3), 1.9)
        header = (*self.TIMES, "Begin File", "File Offset (s)")
        for begin, end, offset, duration, want in [
            ("3659.7", "3660.0", "59.7", 60.0, 60.0),
            ("61.3", "61.9", "1.3", 1.9, 1.9),
        ]:
            with self.subTest(begin=begin):
                table = self.tsv(header, (begin, end, "b.wav", offset))
                output = self.convert(
                    "raven", table, source_files=2, recording={"duration_s": duration}
                )
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                expected = [self.event(2, float(offset), want, recording="b.wav")]
                self.assert_events(output, expected)
        # By hand: 0.1 + 0.3 - 0.2 = 0.2, where the floats give a little less.
        self.assertLess(0.1 + (0.3 - 0.2), 0.2)
        table = self.tsv(header, ("0.2", "0.3", "a.wav", "0.1"))
        output = self.convert("raven", table)
        self.assertEqual(output["events"][0]["end_s"], 0.2)

    def test_finding_for_a_start_before_the_recording(self):
        # By hand: a time counts from the start of the recording, so no event
        # starts before 0. The label on line 2 starts 5 s before it.
        output = self.convert("audacity", "0\t2\tsong\n-5.0\t1\tcall\n")
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            ["row 2: start -5.000000000 s is before the start of the recording"],
        )
        self.assertEqual(len(output["events"]), 2)
        # A Raven row with a negative file offset, and a detection that starts
        # before 0. By hand: the Raven event lasts 4 - 3 = 1 s from -0.5.
        table = self.tsv((*self.TIMES, "File Offset (s)"), ("3", "4", "-0.5"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding", "row 2: start -0.500000000 s is before")
        self.assert_events(output, [self.event(2, -0.5, 0.5)])
        early = self.BIRDNET_HEADER + "\n-1.5,1.5,Parus major,Great Tit,0.5,a.wav\n"
        output = self.convert("birdnet", early)
        self.assert_outcome(output, "finding", "row 2: start -1.500000000 s is before")
        self.assertEqual(len(output["reasons"]), 1)

    def test_finding_for_a_frequency_that_cannot_be(self):
        # By hand: the row on line 3 has a high frequency below zero, which is
        # also below its low frequency. Both are named.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        good = ("1", "2", "0", "2000")
        table = self.tsv(header, good, ("3", "4", "900", "-100"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "row 3: frequency -100.000000 Hz is below zero",
                "row 3: low frequency 900.000000 Hz is above the high one, "
                "-100.000000 Hz",
            ],
        )
        self.assertEqual(len(output["events"]), 2)
        for label, low, high, reasons in [
            ("low above high", "500", "100", ["row 3: low frequency 500.000000 Hz"]),
            ("a low frequency below zero", "-0.5", "100", ["row 3: frequency -0.5"]),
            ("a negative low frequency alone", "-20", "", ["row 3: frequency -20.0"]),
            ("a negative high frequency alone", "", "-20", ["row 3: frequency -20.0"]),
            # A band without width and a band from 0 Hz are possible.
            ("low equal to high", "500", "500", []),
            ("from zero", "0", "0", []),
            ("a low frequency alone", "500", "", []),
        ]:
            with self.subTest(label):
                table = self.tsv(header, good, ("3", "4", low, high))
                output = self.convert("raven", table)
                self.assertEqual(len(output["reasons"]), len(reasons))
                self.assert_outcome(output, "finding" if reasons else "pass", *reasons)
        # In a label file -1 stands for a frequency that is undefined. Any
        # other negative number is a frequency below zero.
        output = self.convert("audacity", "1\t2\tsong\n\\\t-1\t-1.000000\n")
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(1, 1.0, 2.0, label="song")])
        output = self.convert("audacity", "1\t2\tsong\n\\\t-2\t3000\n")
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"], ["row 1: frequency -2.000000 Hz is below zero"]
        )

    def test_source_files_against_the_files_that_the_table_names(self):
        # By hand: each table has one row for a.wav on line 2 and one for b.wav
        # on line 3, so it names two recordings. Declared to cover one, that
        # is a finding. Two or more files may be declared: a file without an
        # annotation is in no row.
        raven = self.tsv(
            (*self.TIMES, "Begin File", "File Offset (s)"),
            ("10.25", "11", "a.wav", "10.25"),
            ("3601.5", "3603", "b.wav", "1.5"),
        )
        birdnet = (
            self.BIRDNET_HEADER
            + self.DETECTION
            + "3.0,6.0,Parus major,Great Tit,0.5,b.wav\n"
        )
        named = "the table names 2 recordings, more than source_files, which is 1"
        long = {"duration_s": 3600}
        for fmt, table in [("raven", raven), ("birdnet", birdnet)]:
            with self.subTest(fmt):
                output = self.convert(fmt, table, recording=long)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["reasons"], [named])
                files = [event["recording"] for event in output["events"]]
                self.assertEqual(files, ["a.wav", "b.wav"])
                for count in (2, 3):
                    output = self.convert(
                        fmt, table, source_files=count, recording=long
                    )
                    self.assert_outcome(output, "pass")
        # One file named in several rows, with and without spaces around the
        # name, is one recording, and a blank file cell names none.
        table = self.BIRDNET_HEADER + self.DETECTION
        table += "3.0,6.0,Parus major,Great Tit,0.5, a.wav \n"
        table += "6.0,9.0,Parus major,Great Tit,0.5,\n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        files = [event["recording"] for event in output["events"]]
        self.assertEqual(files, ["a.wav", "a.wav", None])

    def test_undetermined_for_a_raven_table_of_two_files_without_an_offset(self):
        # By hand: the table names a.wav on line 2 and b.wav on line 3 and has
        # no File Offset. Its times then count from the start of the first
        # file: the selection in b.wav would start at 3700 s of a file that is
        # read as its own. The table is not converted, whatever is declared.
        header = (*self.TIMES, "Begin File")
        first, second = ("10.25", "11"), ("3700", "3701")
        table = self.tsv(header, (*first, "a.wav"), (*second, "b.wav"))
        long = {"duration_s": 7200}
        output = self.convert("raven", table, recording=long)
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"],
            ["Begin File names 2 files and the table has no File Offset (s)"],
        )
        output = self.convert("raven", table, source_files=2)
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"],
            ["source_files is above 1 without Begin File and File Offset (s)"],
        )
        # The same with the file in Begin Path, which is then the column named.
        output = self.convert("raven", table.replace("Begin File", "Begin Path"))
        self.assert_not_read(output, "Begin Path names 2 files")
        # One file named in every row, or blank file cells beside one name, is
        # a table of one file: its times are the times in that file.
        one_file = [("a.wav", "a.wav"), ("a.wav", " a.wav "), ("a.wav", ""), ("", "")]
        for cells in one_file:
            with self.subTest(cells=cells):
                table = self.tsv(header, (*first, cells[0]), (*second, cells[1]))
                output = self.convert("raven", table, recording=long)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["events"][1]["start_s"], 3700.0)

    def test_undetermined_for_a_header_that_names_a_column_twice(self):
        # By hand: of two columns with one name only one could be read, and the
        # table does not say which is meant. A table is not converted when
        # that holds for a column the helper reads.
        row = ("1", "2", "3", "4")
        for named, more in [
            ("Begin Time (s)", {}),
            ("End Time (s)", {}),
            ("Low Freq (Hz)", {}),
            ("High Freq (Hz)", {}),
            ("File Offset (s)", {}),
            ("Selection", {}),
            ("Channel", {}),
            ("Begin File", {}),
            ("Begin Path", {}),
            ("Call", {"label_column": "Call"}),
        ]:
            with self.subTest(named):
                # The two time columns, and the named column until it is there
                # twice.
                header = [*self.TIMES, named, named][-4:]
                output = self.convert("raven", self.tsv(header, row), **more)
                self.assert_not_read(output)
                twice = f"column {named!r} is in the header more than once"
                self.assertEqual(output["reasons"], [twice])
        header = self.BIRDNET_HEADER + ",File"
        output = self.convert("birdnet", header + self.DETECTION.rstrip() + ",b.wav\n")
        self.assert_not_read(output, "column 'File' is in the header more than once")
        # label_column may name a column that the helper reads anyway. The
        # column is then named once, whether it is there twice or not at all.
        for named in ("Begin Time (s)", "End Time (s)", "Channel", "Begin File"):
            with self.subTest(label_column=named):
                header = [*self.TIMES, named, named][-4:]
                table = self.tsv(header, row)
                output = self.convert("raven", table, label_column=named)
                self.assert_not_read(output)
                twice = f"column {named!r} is in the header more than once"
                self.assertEqual(output["reasons"], [twice])
        table = self.tsv(("Begin Time (s)", "Note"), ("1", "x"))
        output = self.convert("raven", table, label_column="End Time (s)")
        self.assert_not_read(output)
        self.assertEqual(output["reasons"], ["missing column 'End Time (s)'"])
        # A column that is not read may be there twice. Both are listed.
        table = self.tsv((*self.TIMES, "Note", "Note"), row)
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0)], ["Note", "Note"])
        # So may an annotation column that label_column does not name.
        table = self.tsv((*self.TIMES, "Call", "Call"), row)
        self.assert_outcome(self.convert("raven", table), "pass")

    def test_raven_file_column_is_begin_file_before_begin_path(self):
        # By hand: with both columns the name is read from Begin File, and
        # Begin Path is a column that is not carried over, in either order.
        cells = {"Begin File": "a.wav", "Begin Path": "/data/a.wav"}
        for header in [("Begin File", "Begin Path"), ("Begin Path", "Begin File")]:
            with self.subTest(header=header):
                row = ("1", "2", *(cells[column] for column in header))
                output = self.convert("raven", self.tsv((*self.TIMES, *header), row))
                self.assert_outcome(output, "pass")
                expected = [self.event(2, 1.0, 2.0, recording="a.wav")]
                self.assert_events(output, expected, ["Begin Path"])

    def test_cells_are_read_without_the_spaces_around_them(self):
        # By hand, a Raven table with spaces around its header cells and its
        # cells. Lines 2 and 3 are two views of selection 1 in a.wav: one
        # event, one row collapsed. Line 4 has a label and a file cell of
        # spaces only, which are null like blank ones, and so is its low
        # frequency.
        header = ("Selection ", " Begin Time (s)", "End Time (s) ", " Begin File ")
        header += (" Low Freq (Hz)", " Call type ")
        table = self.tsv(
            header,
            ("1", "1", "2", "a.wav", "100", "song"),
            (" 1 ", " 1 ", "2 ", " a.wav ", " 100 ", " song "),
            ("2", "3", "4", "   ", "  ", "   "),
        )
        output = self.convert("raven", table, label_column="Call type")
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 1.0, 2.0, 100.0, None, "song", recording="a.wav"),
            self.event(4, 3.0, 4.0, recording=None),
        ]
        self.assert_events(output, expected, collapsed=1)
        # A label file: spaces around the backslash and the label, and a label
        # of spaces only.
        table = "1\t2\t song \n \\ \t1000\t2000\n3\t4\t   \n"
        output = self.convert("audacity", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(1, 1.0, 2.0, 1000.0, 2000.0, "song"),
            self.event(3, 3.0, 4.0),
        ]
        self.assert_events(output, expected)
        # A csv result: spaces and a tab around header cells, a file and a name
        # with spaces around them, and a row where both are spaces only.
        table = (
            "Start (s), End (s) ,\tScientific name,Common name, Confidence , File \n"
            "0.0,3.0, Parus major ,Great Tit,0.5, a.wav \n"
            "3.0,6.0,  ,Great Tit,0.25,   \n"
        )
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
            self.event(3, 3.0, 6.0, None, None, None, 0.25, None),
        ]
        self.assert_events(output, expected, ["Common name"])

    def test_lines_end_at_line_ends_only(self):
        # By hand: a label may hold a character that only some programs treat
        # as a line end, such as a form feed or a line separator. The label
        # file below has two lines, and the label of the first keeps the
        # character.
        for character in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029":
            with self.subTest(character=repr(character)):
                table = f"1\t2\tso{character}ng\n3\t4\tcall\n"
                output = self.convert("audacity", table)
                self.assert_outcome(output, "pass")
                expected = [
                    self.event(1, 1.0, 2.0, label=f"so{character}ng"),
                    self.event(2, 3.0, 4.0, label="call"),
                ]
                self.assert_events(output, expected)
        # The three line ends: a line feed, a carriage return with a line
        # feed, and a carriage return alone. By hand: the labels are on lines
        # 1 and 3, with a blank line between them.
        expected = [
            self.event(1, 1.0, 2.0, label="a"),
            self.event(3, 3.0, 4.0, label="b"),
        ]
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end=repr(end)):
                table = end.join(["1\t2\ta", "", "3\t4\tb", ""])
                output = self.convert("audacity", table)
                self.assert_events(output, expected)

    def test_every_finding_is_named(self):
        # Line 3 disagrees with line 2, line 4 is a point past the duration
        # with a fifth cell under a header of four, and line 2 reaches above
        # half the sample rate.
        first, second = ("1", "1", "2", "30000"), ("1", "1", "3", "30000")
        header = ("Selection", *self.TIMES, "High Freq (Hz)")
        table = self.tsv(header, first, second, ("2", "61", "61", "", "x"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "row 4: a cell stands after the last column of the header",
                "rows 2 and 3 of one selection disagree",
                "row 2: 30000.000000 Hz is above half the sample rate 48000.000000 Hz",
                "row 4: start 61.000000000 s is not before end 61.000000000 s",
                "row 4: end 61.000000000 s is past the duration 60.000000000 s",
            ],
        )

    def test_undetermined_for_a_missing_required_column(self):
        for label, table, named in [
            ("no end time", "Begin Time (s)\n1\n", "End Time (s)"),
            ("no begin time", "End Time (s)\n1\n", "Begin Time (s)"),
            ("no header", "1\t2\n3\t4\n", "Begin Time (s)"),
        ]:
            with self.subTest(label):
                output = self.convert("raven", table)
                self.assert_not_read(output, f"missing column {named!r}")
        # The column that label_column names is required as well.
        table = self.tsv(self.TIMES, ("1", "2"))
        output = self.convert("raven", table, label_column="Call type")
        self.assert_not_read(output, "missing column 'Call type'")
        for named in self.BIRDNET_HEADER.split(","):
            if named != "Common name":
                with self.subTest(named):
                    header = self.BIRDNET_HEADER.replace(named, "Other")
                    output = self.convert("birdnet", header + self.DETECTION)
                    self.assert_not_read(output, f"missing column {named!r}")
                    self.assertEqual(len(output["reasons"]), 1)
        # A selection table is not a csv result.
        output = self.convert("birdnet", self.table())
        self.assert_not_read(output, "missing column 'Start (s)'")

    def test_every_missing_column_is_named(self):
        output = self.convert("raven", "Selection\tView\n1\tWaveform 1\n")
        self.assert_not_read(output, "'Begin Time (s)'", "'End Time (s)'")
        self.assertEqual(len(output["reasons"]), 2)

    def test_undetermined_for_several_files_without_the_file_columns(self):
        # Without the file of each row and its offset in that file, the times
        # of a table over several files cannot be counted from the start of
        # each recording.
        header = ("Selection", *self.TIMES)
        row = ("1", "3601.5", "3603")
        for label, more, cells in [
            ("neither column", (), ()),
            ("the file alone", ("Begin File",), ("b.wav",)),
            ("the offset alone", ("File Offset (s)",), ("1.5",)),
        ]:
            with self.subTest(label):
                table = self.tsv((*header, *more), (*row, *cells))
                output = self.convert("raven", table, source_files=2)
                self.assert_not_read(output, "source_files is above 1")
                self.assertEqual(len(output["reasons"]), 1)
                # The same table is read when it is declared to cover one file.
                output = self.convert("raven", table, recording={"duration_s": 7200})
                self.assert_outcome(output, "pass")
        # A label file has no place for a file name.
        output = self.convert("audacity", "1\t2\tsong\n", source_files=2)
        self.assert_not_read(output, "source_files is above 1")

    def test_undetermined_without_a_duration(self):
        for label, recording in [
            ("absent", {"name": "meadow-01.wav", "sample_rate_hz": 48000}),
            ("null", dict(self.RECORDING, duration_s=None)),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **self.case(recording=recording))
                self.assert_outcome(output, "undetermined", "recording.duration_s")
                self.assertEqual(len(output["reasons"]), 1)
                self.assert_events(
                    output, self.example_events(), ["View", "Delta Time (s)"], 3
                )
        # Without the recording object nothing about the recording is declared.
        data = {"format": "audacity", "table": "1\t2\tsong\n", "source_files": 1}
        for label, more in [("no recording", {}), ("null", {"recording": None})]:
            with self.subTest(recording=label):
                output = run(self.NAME, **data, **more)
                self.assert_outcome(output, "undetermined", "recording.duration_s")
                self.assertEqual(len(output["reasons"]), 1)
                expected = [self.event(1, 1.0, 2.0, label="song", recording=None)]
                self.assert_events(output, expected)

    def test_undetermined_without_a_sample_rate_for_a_frequency(self):
        for label, recording in [
            ("absent", {"name": "meadow-01.wav", "duration_s": 60}),
            ("null", dict(self.RECORDING, sample_rate_hz=None)),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **self.case(recording=recording))
                self.assert_outcome(output, "undetermined", "recording.sample_rate_hz")
                self.assertEqual(len(output["reasons"]), 1)
                self.assert_events(
                    output, self.example_events(), ["View", "Delta Time (s)"], 3
                )

    def test_undetermined_for_a_table_with_only_a_header_row(self):
        # By construction: no data row, so no event and no row to collapse.
        for label, fmt, table in [
            ("raven", "raven", "\t".join(self.HEADER) + "\n"),
            ("raven with blank lines", "raven", "\t".join(self.HEADER) + "\n\n  \n"),
            ("birdnet", "birdnet", self.BIRDNET_HEADER + "\n"),
        ]:
            with self.subTest(label):
                output = self.convert(fmt, table)
                self.assert_outcome(output, "undetermined", "no data rows")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(output["events"], [])
                self.assertEqual(output["rows_collapsed"], 0)

    def test_every_undetermined_check_is_named(self):
        output = run(self.NAME, **self.case(recording=None))
        self.assert_outcome(
            output, "undetermined", "recording.duration_s", "recording.sample_rate_hz"
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_a_check_without_an_event_is_not_named(self):
        # By construction: nothing is declared about the recording. A table
        # without a data row, or one that is not converted, has no end and no
        # frequency that could have been checked, so its one reason is its own.
        no_rows = "the table has a header row and no data rows"
        for label, fmt, table, reason in [
            ("raven, header only", "raven", "\t".join(self.HEADER) + "\n", no_rows),
            ("birdnet, header only", "birdnet", self.BIRDNET_HEADER + "\n", no_rows),
            (
                "raven, a column missing",
                "raven",
                "Begin Time (s)\tLow Freq (Hz)\n1\t100\n",
                "missing column 'End Time (s)'",
            ),
        ]:
            for recording in (None, {}):
                with self.subTest(label, recording=recording):
                    output = self.convert(fmt, table, recording=recording)
                    self.assert_outcome(output, "undetermined")
                    self.assertEqual(output["reasons"], [reason])
        # By hand: the label on line 1 has a low frequency and no high one,
        # and the label on line 3 has neither. One frequency is enough for the
        # sample rate to be needed, whichever of the two it is.
        no_rate = "recording.sample_rate_hz is not given: no frequency checked"
        for label, pair in [("low alone", "1000\t-1"), ("high alone", "-1\t1000")]:
            with self.subTest(label):
                table = f"1\t2\tsong\n\\\t{pair}\n3\t4\tcall\n"
                output = self.convert("audacity", table, recording={"duration_s": 60})
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [no_rate])
                self.assertEqual(len(output["events"]), 2)
        # Without a frequency in any event the sample rate is not needed.
        output = self.convert(
            "audacity", "1\t2\tsong\n3\t4\tcall\n", recording={"duration_s": 60}
        )
        self.assert_outcome(output, "pass")

    def test_finding_takes_precedence_over_a_null_duration(self):
        # The event on line 2 ends before it starts, and no duration is given.
        table = self.tsv(self.TIMES, ("5", "4.5"))
        output = self.convert("raven", table, recording={"duration_s": None})
        self.assert_outcome(output, "finding", "row 2: start", "recording.duration_s")
        self.assertEqual(len(output["reasons"]), 2)
        self.assertIn("row 2", output["reasons"][0])

    def test_malformed_format_and_table(self):
        for label, changes in [
            ("an unknown format", {"format": "kaleidoscope"}),
            ("a format in capitals", {"format": "Raven"}),
            ("a null format", {"format": None}),
            ("a format that is a list", {"format": ["raven"]}),
            ("a null table", {"table": None}),
            ("a table that is a list", {"table": ["Begin Time (s)\tEnd Time (s)"]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))
        for fmt in ("raven", "audacity", "birdnet"):
            for label, table in [("empty", ""), ("blank", " \n\t\n")]:
                with self.subTest(format=fmt, table=label):
                    with self.assertRaises(ValueError):
                        self.convert(fmt, table)

    def test_malformed_numbers_name_the_row(self):
        # By hand: each Raven and BirdNET table has the header on line 1, a good
        # row on line 2 and the bad one on line 3. A label file has no header,
        # and the error names the line with the fault, counted from 1.
        # Each bad row differs from the good one in the cell that the error
        # names, so that nothing else in it can be at fault.
        header = (*self.TIMES, "Low Freq (Hz)", "Channel", "File Offset (s)")
        good = ("1", "2", "100", "1", "1")
        begin, end, low, channel, offset = range(5)
        for label, place, cell in [
            ("a word as a time", begin, "soon"),
            ("a decimal comma", begin, "3,5"),
            ("a blank time", begin, ""),
            ("a begin time of spaces", begin, "  "),
            ("a blank end time", end, ""),
            ("a time that is not finite", end, "inf"),
            ("a time that is minus infinity", begin, "-inf"),
            ("a time that is not a number", begin, "nan"),
            ("a time with an underscore", end, "4_0"),
            ("a time as a fraction", end, "5/2"),
            # float() reads the digits of every script: these are 3, 4.5 and 100.
            ("a time in Arabic-Indic digits", begin, "\u0663"),
            ("a time in Devanagari digits", end, "\u096a.\u096b"),
            ("a frequency in fullwidth digits", low, "\uff11\uff10\uff10"),
            ("a channel in Arabic-Indic digits", channel, "\u0661"),
            ("a word as a frequency", low, "low"),
            ("a decimal comma in a frequency", low, "100,5"),
            ("a frequency that is not finite", low, "inf"),
            ("a word as a channel", channel, "left"),
            ("a word as a file offset", offset, "x"),
            ("a blank file offset", offset, ""),
        ]:
            with self.subTest(label):
                bad = (*good[:place], cell, *good[place + 1 :])
                wrong = f"^row 3: {re.escape(header[place])} is not a number: "
                with self.assertRaisesRegex(ValueError, wrong + re.escape(repr(cell))):
                    self.convert("raven", self.tsv(header, good, bad))
        # A row that ends early has blank cells from there on: here the end.
        with self.assertRaisesRegex(ValueError, "^row 3: End Time .s. is not a number"):
            self.convert("raven", self.tsv(header, good, ("3",)))
        # A channel is a whole number. It may be written as 2.0.
        for cell in ("1.5", "0.9", "-1.5"):
            with self.subTest(channel=cell):
                bad = (*good[:channel], cell, *good[channel + 1 :])
                wrong = f"^row 3: Channel is not a whole number: '{cell}'$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", self.tsv(header, good, bad))
        table = self.tsv(header, (*good[:channel], "2.0", *good[channel + 1 :]))
        output = self.convert("raven", table)
        self.assert_events(output, [self.event(2, 1.0, 2.0, 100.0, channel=2)])
        # The end in the file is the file offset plus the end less the begin.
        # By hand: each cell below is a number that a float holds, and the
        # three ends are 0 + 1e308 + 1e308 = 2e308, 1e308 + 1e308 - 0 = 2e308
        # and -1e308 - 1e308 - 1e308 = -3e308, all beyond the largest float.
        self.assertLess(sys.float_info.max, 2e308)
        for label, times, file_offset in [
            ("an end far after the begin", ("-1e308", "1e308"), "0"),
            ("a large end and a large offset", ("0", "1e308"), "1e308"),
            ("an end and an offset far below zero", ("1e308", "-1e308"), "-1e308"),
        ]:
            with self.subTest(label):
                bad = (*times, "100", "1", file_offset)
                wrong = "^row 3: the end is too large to report$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", self.tsv(header, good, bad))
        # By hand: 0 + 8e307 + 8e307 = 1.6e308, which a float still holds, so
        # the row is converted. It ends long after the recording.
        table = self.tsv(header, ("-8e307", "8e307", "100", "1", "0"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding", "row 2: end ")
        self.assert_events(output, [self.event(2, 0.0, 1.6e308, 100.0, channel=1)])
        for label, table, wrong in [
            ("a header row", "start\tend\tlabel\n1\t2\tsong\n", "row 1: a time is"),
            ("a decimal comma", "1\t2\tsong\n3,4\t5,6\tcall\n", "row 2: a time is"),
            ("a label line with one cell", "1\t2\tsong\n3\n", "row 2: a time is"),
            ("a blank start", "1\t2\tsong\n\t3\tcall\n", "row 2: a time is"),
            ("an end that is not finite", "1\tinf\tsong\n", "row 1: a time is"),
            ("Arabic-Indic digits", "\u0661\t\u0662\tsong\n", "row 1: a time is"),
            (
                "a word as a frequency",
                "1\t2\tsong\n\\\tlow\t2000\n",
                "row 2: a frequency is not a number: 'low'",
            ),
            ("one frequency", "1\t2\tsong\n\\\t1000\n", "row 2: a frequency is"),
            # A blank frequency is not an undefined one, which is written -1.
            (
                "a blank low frequency",
                "1\t2\tsong\n\\\t\t6000.0\n",
                "row 2: a frequency is not a number: ''",
            ),
            (
                "frequencies before any label",
                "\\\t1000\t2000\n1\t2\tsong\n",
                "row 1: frequencies without a label line before them",
            ),
            (
                "two frequency lines",
                "1\t2\tsong\n\\\t1\t2\n\\\t1\t2\n",
                "row 3: frequencies without a label line before them",
            ),
            (
                "two frequency lines with spaces",
                "1\t2\tsong\n \\ \t1\t2\n \\ \t1\t2\n",
                "row 3: frequencies without a label line before them",
            ),
        ]:
            with self.subTest(label, format="audacity"):
                with self.assertRaisesRegex(ValueError, "^" + re.escape(wrong)):
                    self.convert("audacity", table)
        for label, bad, wrong in [
            (
                "a word as a time",
                "3.0,soon,Parus major,Great Tit,0.5,a.wav",
                "row 3: End (s) is not a number: 'soon'",
            ),
            (
                "a blank start",
                ",6.0,Parus major,Great Tit,0.5,a.wav",
                "row 3: Start (s) is not a number: ''",
            ),
            (
                "a word as a score",
                "3.0,6.0,Parus major,Great Tit,high,a.wav",
                "row 3: Confidence is not a number: 'high'",
            ),
            (
                "a blank score",
                "3.0,6.0,Parus major,Great Tit,,a.wav",
                "row 3: Confidence is not a number: ''",
            ),
            (
                "a score that is not a number",
                "3.0,6.0,Parus major,Great Tit,nan,a.wav",
                "row 3: Confidence is not a number: 'nan'",
            ),
            (
                "a score in Arabic-Indic digits",
                "3.0,6.0,Parus major,Great Tit,\u0660.\u0665,a.wav",
                "row 3: Confidence is not a number: '\u0660.\u0665'",
            ),
        ]:
            with self.subTest(label, format="birdnet"):
                table = self.BIRDNET_HEADER + self.DETECTION + bad + "\n"
                with self.assertRaisesRegex(ValueError, "^" + re.escape(wrong) + "$"):
                    self.convert("birdnet", table)

    def test_malformed_declarations(self):
        for label, changes in [
            ("no source file", {"source_files": 0}),
            ("a fraction of a file", {"source_files": 1.5}),
            ("a boolean count", {"source_files": True}),
            ("a count as text", {"source_files": "1"}),
            ("a null count", {"source_files": None}),
            ("a recording that is a list", {"recording": []}),
            ("a recording that is a name", {"recording": "meadow-01.wav"}),
            ("a name that is a number", {"recording": {"name": 1}}),
            ("a zero duration", {"recording": {"duration_s": 0}}),
            ("a negative duration", {"recording": {"duration_s": -60}}),
            ("a duration as text", {"recording": {"duration_s": "60"}}),
            ("a boolean duration", {"recording": {"duration_s": True}}),
            ("an infinite duration", {"recording": {"duration_s": math.inf}}),
            ("a duration past a float", {"recording": {"duration_s": 10**400}}),
            ("a zero sample rate", {"recording": {"sample_rate_hz": 0}}),
            ("a sample rate of nan", {"recording": {"sample_rate_hz": math.nan}}),
            ("a sample rate as text", {"recording": {"sample_rate_hz": "48000"}}),
            ("a sample rate past a float", {"recording": {"sample_rate_hz": 10**400}}),
            ("a label column that is a number", {"label_column": 9}),
            ("a label column that is a list", {"label_column": ["Call type"]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))
        # label_column is read for a Raven table only. Present, it must be a
        # string in every format.
        tables = {"audacity": "1\t2\tsong\n"}
        tables["birdnet"] = self.BIRDNET_HEADER + self.DETECTION
        for fmt, table in tables.items():
            with self.subTest(format=fmt):
                wrong = "^label_column must be a string$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert(fmt, table, label_column=5)
                for value in (None, "Call type"):
                    output = self.convert(fmt, table, label_column=value)
                    self.assert_outcome(output, "pass")

    def test_a_row_too_long_for_the_csv_reader(self):
        table = self.BIRDNET_HEADER + "\n0.0,3.0," + "a" * 200000 + ",b,0.5,a.wav\n"
        with self.assertRaises(ValueError):
            self.convert("birdnet", table)

    def test_missing_required_keys(self):
        for key in ("format", "table", "source_files"):
            with self.subTest(key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def test_command_reports_malformed_input(self):
        # By hand: 4.5 is the begin time of selection 2, whose first row is line
        # 4 of the table, and with a decimal comma it is not a number.
        data = self.case(table=self.table().replace("4.5", "4,5"))
        self.assert_command_rejects(data, "Input error: row 4:")


def exact_alpha(labels):
    """Return Krippendorff's nominal alpha as a fraction, without the helper.

    Return also the observed agreement and the number of items used. Every pair
    of ratings is compared one at a time, as alpha = 1 - Do / De is defined: Do
    counts the pairs within an item that differ, each item divided by its number
    of ratings less one, and De the pairs that differ among all ratings of the
    items used. The helper works from label counts in the agreement form
    instead. Alpha is None where De is 0, and so is the agreement where no item
    has two ratings.
    """
    items = [[x for x in item if x is not None] for item in zip(*labels.values())]
    items = [item for item in items if len(item) >= 2]
    if not items:
        return None, None, 0
    values = [x for item in items for x in item]
    n = len(values)
    observed = sum(
        Fraction(sum(a != b for a, b in permutations(item, 2)), len(item) - 1)
        for item in items
    ) / Fraction(n)
    expected = Fraction(sum(a != b for a, b in permutations(values, 2)), n * (n - 1))
    alpha = 1 - observed / expected if expected else None
    return alpha, 1 - observed, len(items)


class InterAnnotatorAgreementTests(InputCheckTests):
    """Agreement between annotators who labelled the same items.

    Precedence has no test: a finding needs an alpha and a declared minimum, and
    with those nothing is left undetermined.
    """

    NAME = "inter-annotator-agreement"
    OUTPUT_KEYS = (
        "outcome reasons alpha cohen_kappa cohen_kappa_reason observed_agreement "
        "disagreeing_pairs items_used items_dropped"
    ).split()
    # The reliability data of sections A, B and C of Krippendorff (2011),
    # "Computing Krippendorff's Alpha-Reliability": one character for each
    # rating, one string for each observer, and a dot for a missing rating.
    BINARY = {"meg": "0100000010", "owen": "1110010000"}
    NOMINAL = {"ben": "aabbdcccedda", "gerry": "babbbccceddd"}
    MISSING = {
        "a": "123321412...",
        "b": "1233224125.3",
        "c": ".3332342251.",
        "d": "12332441251.",
    }
    # Table 1 of Hayes and Krippendorff (2007), "Answering the Call for a
    # Standard Reliability Measure for Coding Data": 40 units, each written as
    # the judgments of observers 1 to 5, with a dot for a missing judgment.
    FORTY_UNITS = (
        "112.2 1101. 2333. .00.0 000.0 000.0 102.1 1.20. 222.2 2111. "
        ".100. 0000. 1222. 33223 111.1 111.1 212.2 1233. 1101. 000.0 "
        "0011. 00.00 2333. 0000. 12.22 0111. 00010 1212. 1122. 112.2 "
        "110.0 2121. 22.22 3222. 222.2 223.2 222.2 22.12 2222. 111.1"
    ).split()
    # Tables 1 and 4 of Artstein and Poesio (2008), "Inter-Coder Agreement for
    # Computational Linguistics": the number of items for each pair of labels,
    # coder A first and coder B second.
    TABLE_1 = {
        ("stat", "stat"): 20,
        ("ireq", "stat"): 20,
        ("stat", "ireq"): 10,
        ("ireq", "ireq"): 50,
    }
    TABLE_4 = {
        ("stat", "stat"): 46,
        ("ireq", "stat"): 6,
        ("ireq", "ireq"): 32,
        ("ireq", "chck"): 6,
        ("chck", "chck"): 10,
    }
    # Six invented clips and three raters. By hand: clip 5 has two ratings, so
    # n = 5 * 3 + 2 = 17 ratings: 10 a, 5 b and 2 c. Matching pairs, each clip
    # divided by its ratings less one: 6 / 2 = 3 for each of clips 1 to 4,
    # 2 / 1 = 2 for clip 5 and 2 / 2 = 1 for clip 6 (a, b, b): 15, so the
    # observed agreement is 15/17. Chance agreement is
    # (10 * 9 + 5 * 4 + 2 * 1) / (17 * 16) = 112/272 = 7/17, and
    # alpha = (15/17 - 7/17) / (1 - 7/17) = 8/10.
    FOUR_FIFTHS = {
        "r1": ["a", "a", "a", "b", "c", "a"],
        "r2": ["a", "a", "a", "b", "c", "b"],
        "r3": ["a", "a", "a", "b", None, "b"],
    }

    @staticmethod
    def ratings(rows):
        """Return rater lists from strings with one character for each rating."""
        return {
            rater: [None if x == "." else x for x in text]
            for rater, text in rows.items()
        }

    @staticmethod
    def from_table(cells):
        """Return the two rater lists that give a contingency table."""
        first, second = [], []
        for (a, b), count in cells.items():
            first += [a] * count
            second += [b] * count
        return {"coder_a": first, "coder_b": second}

    def case(self, **changes):
        """Return the input of the worked example: nine clips and three raters."""
        data = {
            "labels": {
                "rater_a": [
                    "song",
                    "song",
                    "song",
                    "call",
                    "noise",
                    "song",
                    None,
                    "call",
                    "song",
                ],
                "rater_b": [
                    "song",
                    "song",
                    "song",
                    "call",
                    "noise",
                    "song",
                    "song",
                    "noise",
                    None,
                ],
                "rater_c": [
                    "song",
                    "song",
                    "call",
                    "call",
                    "noise",
                    None,
                    "song",
                    None,
                    None,
                ],
            },
            "minimum_alpha": 0.8,
        }
        data.update(changes)
        return data

    def test_worked_example(self):
        # By hand. Clip 9 has one rating and is dropped. That leaves 8 clips and
        # n = 5 * 3 + 3 * 2 = 21 ratings: 12 song, 5 call and 4 noise.
        # Matching pairs, each clip divided by its ratings less one: 6 / 2 = 3
        # for each of clips 1, 2, 4 and 5, where three raters agree; 2 / 2 = 1
        # for clip 3 (song, song, call); 2 / 1 = 2 for each of clips 6 and 7
        # (song, song); 0 for clip 8 (call, noise). That is 17, so the observed
        # agreement is 17/21.
        # Chance agreement: (12 * 11 + 5 * 4 + 4 * 3) / (21 * 20) = 164/420
        # = 41/105.
        # alpha = (17/21 - 41/105) / (1 - 41/105) = (44/105) / (64/105) = 11/16
        # = 0.6875, below the declared 0.8.
        # Rating pairs that differ: each song of clip 3 with its call, which is
        # 2, and the call of clip 8 with its noise, which is 1.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertEqual(
            output,
            {
                "outcome": "finding",
                "reasons": ["alpha 0.687500 is below minimum_alpha 0.800000"],
                "alpha": 0.6875,
                "cohen_kappa": None,
                "cohen_kappa_reason": "3 raters: Cohen's kappa is defined for two",
                "observed_agreement": 17 / 21,
                "disagreeing_pairs": [["call", "song", 2], ["call", "noise", 1]],
                "items_used": 8,
                "items_dropped": 1,
            },
        )
        # The committed output was written from the same derivation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), output)

    def test_published_alpha_examples(self):
        # Published examples: Krippendorff (2011) prints each alpha to three
        # decimals. The fraction is the expression printed with it, worked by
        # hand.
        for label, rows, exact, published in [
            # Section A: 1 - (20 - 1) * 4 / (14 * 6) = 1 - 76/84 = 2/21.
            ("binary", self.BINARY, Fraction(2, 21), 0.095),
            # Section B: (23 * 18 - 104) / (24 * 23 - 104) = 310/448, where
            # 104 = 4 * 3 + 6 * 5 + 6 * 5 + 6 * 5 + 2 * 1.
            ("two observers", self.NOMINAL, Fraction(155, 224), 0.692),
            # Section C: (39 * 32 - 344) / (40 * 39 - 344) = 904/1216, where
            # 344 = 9 * 8 + 13 * 12 + 10 * 9 + 5 * 4 + 3 * 2.
            ("missing data", self.MISSING, Fraction(113, 152), 0.743),
        ]:
            with self.subTest(label):
                output = run(self.NAME, labels=self.ratings(rows))
                self.assertEqual(round(output["alpha"], 3), published)
                self.assertEqual(output["alpha"], float(exact))

    def test_published_example_with_missing_ratings(self):
        # Section C of Krippendorff (2011): 4 observers, 12 units and 7 of the
        # 48 values missing. Unit 12 holds a lone value and "does not add to
        # this account", which leaves n = 40 pairable values in 11 units. The
        # diagonal of the printed coincidence matrix sums to
        # 7 + 10 + 8 + 4 + 3 = 32, so the observed agreement is 32/40.
        output = run(self.NAME, labels=self.ratings(self.MISSING), minimum_alpha=0.7)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["items_used"], 11)
        self.assertEqual(output["items_dropped"], 1)
        self.assertEqual(output["observed_agreement"], 0.8)
        # By hand from the data: unit 2 (2, 2, 3, 2) has three pairs of 2 with
        # 3, unit 8 (1, 1, 2, 1) three pairs of 1 with 2, and unit 6
        # (1, 2, 3, 4) one pair of each kind. The printed matrix holds the same
        # counts divided by the three other ratings of a unit: 4/3 for 1 with
        # 2 and for 2 with 3, and 1/3 for the other four.
        self.assertEqual(
            output["disagreeing_pairs"],
            [
                ["1", "2", 4],
                ["2", "3", 4],
                ["1", "3", 1],
                ["1", "4", 1],
                ["2", "4", 1],
                ["3", "4", 1],
            ],
        )
        self.assertIsNone(output["cohen_kappa"])
        self.assertIn("4 raters", output["cohen_kappa_reason"])

    def test_published_example_with_five_observers(self):
        # Published example: Hayes and Krippendorff (2007) report 159 judgments
        # in 40 units and, "if the data were treated as nominal data",
        # alpha = 0.4765. The row sums of their Figure 1 are the numbers of
        # judgments 0, 1, 2 and 3: 42, 48, 56 and 13. They guard the copy of
        # the table made here.
        units = self.FORTY_UNITS
        self.assertEqual(Counter(len(unit) for unit in units), {5: 40})
        self.assertEqual(
            Counter("".join(units).replace(".", "")),
            {"0": 42, "1": 48, "2": 56, "3": 13},
        )
        rows = {f"obs{k + 1}": [unit[k] for unit in units] for k in range(5)}
        output = run(self.NAME, labels=self.ratings(rows))
        self.assertEqual(round(output["alpha"], 4), 0.4765)
        self.assertEqual((output["items_used"], output["items_dropped"]), (40, 0))
        # The diagonal of Figure 1, printed to two decimals, sums to
        # 32.33 + 25.33 + 35.83 + 6.17 = 99.66 of the 159 judgments.
        self.assertAlmostEqual(output["observed_agreement"], 99.66 / 159, places=3)
        self.assertIsNone(output["cohen_kappa"])
        self.assertIn("5 raters", output["cohen_kappa_reason"])

    def test_published_examples_with_two_observers(self):
        # Sections A and B of Krippendorff (2011). The observed agreement is
        # the diagonal of the printed coincidence matrix over n: (10 + 2) / 20
        # and (2 + 4 + 6 + 4 + 2) / 24. The pairs are the off-diagonal cells.
        # Kappa is worked by hand with the formula of Artstein and Poesio
        # (2008), section 2.4.3.
        # A: the observers agree on 6 of 10 items. Meg gives 8 zeros and 2
        # ones, Owen 6 and 4, so chance agreement is (8 * 6 + 2 * 4) / 100
        # = 0.56 and kappa = (0.6 - 0.56) / (1 - 0.56) = 4/44 = 1/11.
        output = run(self.NAME, labels=self.ratings(self.BINARY))
        self.assertEqual(output["observed_agreement"], 0.6)
        self.assertEqual(output["disagreeing_pairs"], [["0", "1", 4]])
        self.assertEqual(output["cohen_kappa"], 1 / 11)
        self.assertIsNone(output["cohen_kappa_reason"])
        self.assertEqual((output["items_used"], output["items_dropped"]), (10, 0))
        # B: they agree on 9 of 12 items. Ben gives a, b, c, d, e 3, 2, 3, 3
        # and 1 times, Gerry 1, 4, 3, 3 and 1 times, so chance agreement is
        # (3 + 8 + 9 + 9 + 1) / 144 = 30/144 and kappa
        # = (108/144 - 30/144) / (114/144) = 78/114 = 13/19.
        output = run(self.NAME, labels=self.ratings(self.NOMINAL))
        self.assertEqual(output["observed_agreement"], 0.75)
        self.assertEqual(
            output["disagreeing_pairs"], [["a", "b", 1], ["a", "d", 1], ["b", "d", 1]]
        )
        self.assertEqual(output["cohen_kappa"], 13 / 19)
        self.assertIsNone(output["cohen_kappa_reason"])

    def test_published_kappa_examples(self):
        # Published examples: Artstein and Poesio (2008) print the observed
        # agreement, the chance agreement and kappa for both tables. The
        # fraction is their expression worked by hand.
        for label, table, agreement, exact, published, places in [
            # Ao = 0.7 and Ae = 0.3 * 0.4 + 0.7 * 0.6 = 0.54, so kappa
            # = (0.7 - 0.54) / (1 - 0.54) = 16/46, printed as 0.348.
            ("table 1", self.TABLE_1, 0.7, Fraction(8, 23), 0.348, 3),
            # Ao = 0.88 and Ae = .46 * .52 + .44 * .32 + .1 * .16 = 0.396, so
            # kappa = (0.88 - 0.396) / (1 - 0.396) = 484/604, printed as 0.8013.
            ("table 4", self.TABLE_4, 0.88, Fraction(121, 151), 0.8013, 4),
        ]:
            with self.subTest(label):
                labels = self.from_table(table)
                self.assertEqual(len(labels["coder_a"]), sum(table.values()))
                output = run(self.NAME, labels=labels)
                self.assertEqual(output["observed_agreement"], agreement)
                self.assertEqual(round(output["cohen_kappa"], places), published)
                self.assertEqual(output["cohen_kappa"], float(exact))
                self.assertIsNone(output["cohen_kappa_reason"])

    def test_alpha_equals_a_pair_by_pair_count(self):
        # Independent calculation: exact_alpha compares the ratings pair by
        # pair in fractions. The data are invented: 2 to 5 raters, 1 to 8
        # items, three labels and one rating in five missing.
        rng = random.Random(6)
        defined = []
        for number in range(60):
            raters, items = rng.randint(2, 5), rng.randint(1, 8)
            labels = {
                f"rater_{r}": [
                    rng.choice(["a", "a", "b", "c", None]) for _ in range(items)
                ]
                for r in range(raters)
            }
            alpha, agreement, used = exact_alpha(labels)
            defined.append(alpha is not None)
            with self.subTest(number, labels=labels):
                output = run(self.NAME, labels=labels)
                self.assertEqual(check_outcome(output), [])
                self.assertEqual(list(output), self.OUTPUT_KEYS)
                self.assertEqual(output["items_used"], used)
                self.assertEqual(output["items_dropped"], items - used)
                if alpha is None:
                    self.assertIsNone(output["alpha"])
                else:
                    self.assertEqual(output["alpha"], float(alpha))
                    # Property: alpha is never above 1.
                    self.assertLessEqual(output["alpha"], 1)
                if agreement is None:
                    self.assertIsNone(output["observed_agreement"])
                else:
                    self.assertEqual(output["observed_agreement"], float(agreement))
        # The cases cover both an alpha and its absence.
        self.assertGreater(sum(defined), 30)
        self.assertLess(sum(defined), 60)

    def test_perfect_agreement_gives_one(self):
        # Property: no pair of ratings differs, so Do = 0 and alpha = 1. For
        # two raters the observed agreement is 1, so kappa = 1 as well.
        output = run(
            self.NAME,
            labels={"x": ["a", "b", "a", "c"], "y": ["a", "b", "a", "c"]},
            minimum_alpha=1,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["alpha"], 1.0)
        self.assertEqual(output["cohen_kappa"], 1.0)
        self.assertEqual(output["observed_agreement"], 1.0)
        self.assertEqual(output["disagreeing_pairs"], [])
        output = run(
            self.NAME,
            labels={
                "x": ["a", "b", None, "c"],
                "y": ["a", None, "a", "c"],
                "z": ["a", "b", "a", None],
            },
            minimum_alpha=1,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["alpha"], 1.0)
        # By hand: each of the 4 items keeps two or more ratings, none is dropped.
        self.assertEqual((output["items_used"], output["items_dropped"]), (4, 0))

    def test_alpha_with_a_missing_rating(self):
        # By hand: item 3 has one rating and is dropped. The others are (a, a),
        # (b, b) and (a, b): n = 6 ratings, 3 a and 3 b. Matching pairs:
        # 2 + 2 + 0 = 4, so the observed agreement is 4/6. Chance agreement is
        # (3 * 2 + 3 * 2) / (6 * 5) = 2/5, and alpha
        # = (2/3 - 2/5) / (1 - 2/5) = (4/15) / (9/15) = 4/9.
        output = run(
            self.NAME, labels={"x": ["a", "b", "a", "a"], "y": ["a", "b", None, "b"]}
        )
        self.assertEqual(output["alpha"], 4 / 9)
        self.assertEqual(output["observed_agreement"], 2 / 3)
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 1]])
        self.assertEqual((output["items_used"], output["items_dropped"]), (3, 1))

    def test_systematic_disagreement_gives_a_negative_alpha(self):
        # By hand: one rater says a and the other b on both items. n = 4
        # ratings, 2 a and 2 b, and no pair matches. Chance agreement is
        # (2 * 1 + 2 * 1) / (4 * 3) = 1/3, so alpha = (0 - 1/3) / (2/3) = -1/2.
        # For kappa the raters share no label, so chance agreement is 0 and
        # kappa = (0 - 0) / (1 - 0) = 0.
        output = run(
            self.NAME, labels={"x": ["a", "a"], "y": ["b", "b"]}, minimum_alpha=0.01
        )
        self.assert_outcome(
            output, "finding", "alpha -0.500000 is below minimum_alpha 0.010000"
        )
        self.assertEqual(output["alpha"], -0.5)
        self.assertEqual(output["cohen_kappa"], 0.0)
        self.assertEqual(output["observed_agreement"], 0.0)
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 2]])

    def test_a_dominant_label_lowers_both_coefficients(self):
        # The case quoted under Gotchas, by hand. Of 100 clips both raters
        # call 96 noise, and each calls 2 other clips a call: they agree on
        # 96. Kappa: each rater gives 98 noise and 2 call, so chance agreement
        # is 0.98 * 0.98 + 0.02 * 0.02 = 0.9608 and kappa
        # = (0.96 - 0.9608) / (1 - 0.9608) = -8/392 = -1/49.
        # Alpha: n = 200 ratings, 196 noise and 4 call, so chance agreement is
        # (196 * 195 + 4 * 3) / (200 * 199) = 38232/39800 and alpha
        # = (38208 - 38232) / (39800 - 38232) = -24/1568 = -3/196.
        labels = self.from_table(
            {("noise", "noise"): 96, ("call", "noise"): 2, ("noise", "call"): 2}
        )
        output = run(self.NAME, labels=labels)
        self.assertEqual(output["observed_agreement"], 0.96)
        self.assertEqual(output["cohen_kappa"], float(Fraction(-1, 49)))
        self.assertEqual(output["alpha"], float(Fraction(-3, 196)))
        self.assertEqual(output["disagreeing_pairs"], [["call", "noise", 4]])

    def test_kappa_is_null_with_a_reason(self):
        two = {"x": ["a", "b", "a"], "y": ["a", "b", "b"]}
        for label, labels, reason in [
            ("three raters", dict(two, z=["a", "b", "a"]), "3 raters"),
            ("a missing rating", dict(two, y=["a", "b", None]), "a rating is missing"),
            # Both raters use one label, so chance agreement is 1 and kappa
            # would be 0 / 0.
            ("one label", {"x": ["a", "a"], "y": ["a", "a"]}, "chance agreement is 1"),
        ]:
            with self.subTest(label):
                output = run(self.NAME, labels=labels)
                self.assertEqual(check_outcome(output), [])
                self.assertIsNone(output["cohen_kappa"])
                self.assertIn(reason, output["cohen_kappa_reason"])
        # By hand for the two complete raters: they agree on 2 of 3 items, x
        # gives 2 a and 1 b, y gives 1 a and 2 b, so chance agreement is
        # (2 * 1 + 1 * 2) / 9 = 4/9 and kappa = (6/9 - 4/9) / (5/9) = 2/5.
        output = run(self.NAME, labels=two)
        self.assertEqual(output["cohen_kappa"], 2 / 5)
        self.assertIsNone(output["cohen_kappa_reason"])

    def test_items_with_fewer_than_two_ratings_are_dropped(self):
        # By hand: items 3 and 4 have one rating and item 5 has none, so three
        # items are dropped. The two that are left are (a, b) and (b, b):
        # n = 4 ratings, 1 a and 3 b. Matching pairs: 0 + 2, so the observed
        # agreement is 2/4. Chance agreement is (1 * 0 + 3 * 2) / (4 * 3)
        # = 1/2, and alpha = (1/2 - 1/2) / (1 - 1/2) = 0.
        labels = {
            "x": ["a", "b", "c", None, None],
            "y": ["b", "b", None, "c", None],
            "z": [None, None, None, None, None],
        }
        output = run(self.NAME, labels=labels, minimum_alpha=0.5)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["alpha"], 0.0)
        self.assertEqual(output["observed_agreement"], 0.5)
        self.assertEqual((output["items_used"], output["items_dropped"]), (2, 3))
        # The label c occurs only in dropped items, so it is in no pair.
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 1]])

    def test_pass_at_the_minimum(self):
        # By hand, in the derivation at FOUR_FIFTHS: alpha is 4/5 and the
        # observed agreement 15/17. The a of clip 6 differs from each of its
        # two b, which is 2 rating pairs. The minimum is met when alpha equals
        # it.
        output = run(self.NAME, labels=self.FOUR_FIFTHS, minimum_alpha=0.8)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["alpha"], 0.8)
        self.assertEqual(output["observed_agreement"], 15 / 17)
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 2]])
        # The worked example passes against its own alpha and against less.
        # Its alpha is 11/16 = 0.6875 by hand, in test_worked_example.
        for minimum in (0.6875, 0.6, 0.001):
            with self.subTest(minimum=minimum):
                output = run(self.NAME, **self.case(minimum_alpha=minimum))
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["alpha"], 0.6875)

    def test_finding_below_the_minimum(self):
        # By hand: alpha is 0.8 in the derivation at FOUR_FIFTHS, and 0.6875 for
        # the worked example in the derivation of test_worked_example.
        output = run(self.NAME, labels=self.FOUR_FIFTHS, minimum_alpha=0.81)
        self.assert_outcome(
            output, "finding", "alpha 0.800000 is below minimum_alpha 0.810000"
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["alpha"], 0.8)
        output = run(self.NAME, **self.case(minimum_alpha=1))
        self.assert_outcome(
            output, "finding", "alpha 0.687500 is below minimum_alpha 1.000000"
        )

    def test_undetermined_for_a_single_label(self):
        # By hand: the raters differ only on item 3, which one of them left
        # out, so 2 items are used and 1 is dropped. Among the ratings that can
        # be paired there is one label, so De = 0 and alpha would be 0 / 0. The
        # observed agreement is still 4/4.
        labels = {"x": ["song", "song", "call"], "y": ["song", "song", None]}
        output = run(self.NAME, labels=labels, minimum_alpha=0.8)
        self.assert_outcome(output, "undetermined", "one label")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertIsNone(output["alpha"])
        self.assertEqual(output["observed_agreement"], 1.0)
        self.assertEqual(output["disagreeing_pairs"], [])
        self.assertEqual((output["items_used"], output["items_dropped"]), (2, 1))

    def test_undetermined_when_no_item_remains(self):
        # By hand: no item has two ratings, so none is used and all are
        # dropped: both items of the first case and the one item of the second.
        for label, labels, dropped in [
            ("one rating each", {"x": ["song", None], "y": [None, "call"]}, 2),
            ("no rating", {"x": [None], "y": [None], "z": [None]}, 1),
        ]:
            with self.subTest(label):
                output = run(self.NAME, labels=labels, minimum_alpha=0.8)
                self.assert_outcome(output, "undetermined", "two or more ratings")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(list(output), self.OUTPUT_KEYS)
                self.assertIsNone(output["alpha"])
                self.assertIsNone(output["observed_agreement"])
                self.assertEqual(output["disagreeing_pairs"], [])
                self.assertEqual(output["items_used"], 0)
                self.assertEqual(output["items_dropped"], dropped)

    def test_undetermined_without_a_minimum(self):
        absent = self.case()
        del absent["minimum_alpha"]
        for label, data in [
            ("absent", absent),
            ("null", self.case(minimum_alpha=None)),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **data)
                self.assert_outcome(output, "undetermined", "minimum_alpha")
                self.assertEqual(len(output["reasons"]), 1)
                # The numbers are those of the worked example.
                self.assertEqual(output["alpha"], 0.6875)
                self.assertEqual(output["observed_agreement"], 17 / 21)
                self.assertEqual(output["items_used"], 8)

    def test_every_undetermined_check_is_named(self):
        labels = {"x": ["song", "song"], "y": ["song", "song"]}
        output = run(self.NAME, labels=labels)
        self.assert_outcome(output, "undetermined", "one label", "minimum_alpha")
        self.assertEqual(len(output["reasons"]), 2)

    def test_order_and_names_do_not_matter(self):
        # Property: alpha depends on neither the order of the raters, nor the
        # order of the items, nor the names of the labels.
        labels = self.case()["labels"]
        want = run(self.NAME, labels=labels)
        # By hand, in test_worked_example: alpha is 11/16, and call differs
        # from song in 2 rating pairs and from noise in 1. With the labels
        # renamed below, those are b with c and a with b.
        self.assertEqual(want["alpha"], 0.6875)
        reordered = {rater: labels[rater][::-1] for rater in sorted(labels)[::-1]}
        self.assertEqual(run(self.NAME, labels=reordered), want)
        names = {"song": "c", "call": "b", "noise": "a", None: None}
        renamed = {r: [names[x] for x in row] for r, row in labels.items()}
        output = run(self.NAME, labels=renamed)
        self.assertEqual(output["alpha"], want["alpha"])
        self.assertEqual(output["observed_agreement"], want["observed_agreement"])
        self.assertEqual(output["disagreeing_pairs"], [["b", "c", 2], ["a", "b", 1]])

    def test_labels_are_compared_as_written(self):
        # A capital letter or a space makes another label. By hand: the ratings
        # of items 1 and 3 differ, one pair each, and those of item 2 match:
        # 2 matching ratings of 6, an observed agreement of 1/3.
        labels = {"x": ["song", "call", "call"], "y": ["Song", "call", "call "]}
        output = run(self.NAME, labels=labels)
        self.assertEqual(
            output["disagreeing_pairs"], [["Song", "song", 1], ["call", "call ", 1]]
        )
        self.assertEqual(output["observed_agreement"], 1 / 3)

    def test_malformed_labels(self):
        good = ["song", "call"]
        for label, labels in [
            ("no rater", {}),
            ("one rater", {"x": good}),
            ("null", None),
            ("a list of lists", [good, good]),
            ("lists of unequal length", {"x": good, "y": good + ["song"]}),
            ("no item", {"x": [], "y": []}),
            ("ratings that are null", {"x": good, "y": None}),
            ("ratings as one string", {"x": good, "y": "song call"}),
            ("ratings as an object", {"x": good, "y": {"1": "song", "2": "call"}}),
            ("a number as a label", {"x": good, "y": ["song", 2]}),
            ("a boolean as a label", {"x": good, "y": ["song", True]}),
            ("a list as a label", {"x": good, "y": ["song", ["call"]]}),
            ("an empty label", {"x": good, "y": ["song", ""]}),
            ("a blank label", {"x": good, "y": ["song", "  "]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, labels=labels, minimum_alpha=0.8)

    def test_malformed_minimum(self):
        for label, minimum in [
            ("text", "0.8"),
            ("a boolean", True),
            ("a list", [0.8]),
            ("zero", 0),
            ("a negative number", -0.5),
            ("above one", 1.01),
            ("a percentage", 80),
            ("not a number", math.nan),
            ("infinite", math.inf),
            ("negative and infinite", -math.inf),
            ("an integer beyond a float", 10**400),
            ("a negative integer beyond a float", -(10**400)),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(minimum_alpha=minimum))
        # The command reports it as an input error too, without a traceback.
        # JSON holds a whole number of any length.
        self.assert_command_rejects(
            self.case(minimum_alpha=10**400), "minimum_alpha must be above 0"
        )

    def test_missing_labels(self):
        with self.assertRaises(KeyError):
            run(self.NAME, minimum_alpha=0.8)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def test_command_reports_malformed_input(self):
        data = {"labels": {"x": ["song"], "y": ["song", "call"]}}
        self.assert_command_rejects(data, "differ in length")


def normal_quantile(p):
    """Return the standard normal quantile by bisection on math.erf.

    The helper takes it from statistics.NormalDist, which uses another method.
    """
    low, high = 0.0, 10.0
    for _ in range(200):
        middle = (low + high) / 2
        if (1 + math.erf(middle / math.sqrt(2))) / 2 < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def wilson_limits(hits, n, level):
    """Return the Wilson limits as the roots of a quadratic, without the helper.

    The interval holds every proportion p that the test of NIST section 7.2.4
    does not reject: (hits / n - p)^2 <= z^2 * p * (1 - p) / n. Its limits are
    the roots of (n + z^2) * p^2 - (2 * hits + z^2) * p + hits^2 / n = 0. The
    helper uses the closed form of NIST section 7.2.4.1 instead. Both round
    to six decimals.
    """
    z = normal_quantile((1 + level) / 2)
    a, b, c = n + z * z, -(2 * hits + z * z), hits * hits / n
    root = math.sqrt(b * b - 4 * a * c)
    return [round((-b - root) / (2 * a), 6), round((-b + root) / (2 * a), 6)]


class DetectorPerformanceEvaluationTests(InputCheckTests):
    """Event-level precision and recall of a detector against reference events."""

    NAME = "detector-performance-evaluation"
    OUTPUT_KEYS = "outcome reasons labels pooled recordings".split()
    COUNT_KEYS = "true_positives false_positives false_negatives".split()
    RESULT_KEYS = COUNT_KEYS + (
        "precision recall f1 precision_interval recall_interval average_precision"
    ).split()
    IOU = {"method": "iou", "threshold": 0.5}

    @staticmethod
    def event(start, end, label="song", score=None, recording="a.wav"):
        """Return an event. With a score it is a detection."""
        event = {"recording": recording, "start_s": start, "end_s": end, "label": label}
        if score is not None:
            event["score"] = score
        return event

    def case(self, **changes):
        """Return the input of the worked example: four reference events."""
        event = self.event
        data = {
            "reference": [
                event(1.0, 2.0, "song", recording="pond-01.wav"),
                event(7.0, 8.0, "call", recording="pond-01.wav"),
                event(2.0, 3.0, "song", recording="pond-02.wav"),
                event(6.0, 7.0, "call", recording="pond-02.wav"),
            ],
            "detections": [
                event(1.2, 2.2, "song", 0.9, "pond-01.wav"),
                event(7.1, 8.1, "song", 0.8, "pond-01.wav"),
                event(7.0, 8.0, "call", 0.7, "pond-01.wav"),
                event(1.9, 3.1, "song", 0.6, "pond-02.wav"),
                event(6.2, 7.0, "call", 0.3, "pond-02.wav"),
            ],
            "match": {"method": "iou", "threshold": 0.5},
            "score_threshold": 0.5,
            "confidence_level": 0.95,
            "minimum_precision": 0.6,
            "minimum_recall": 0.6,
        }
        data.update(changes)
        return data

    def evaluate(self, reference, detections, **changes):
        """Run the helper with IoU 0.5, score threshold 0.5 and level 0.95."""
        data = {
            "reference": reference,
            "detections": detections,
            "match": self.IOU,
            "score_threshold": 0.5,
            "confidence_level": 0.95,
        }
        data.update(changes)
        output = run(self.NAME, **data)
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        for result in [output["pooled"], *output["labels"].values()]:
            self.assertEqual(list(result), self.RESULT_KEYS)
        for result in output["recordings"].values():
            self.assertEqual(list(result), self.COUNT_KEYS)
        return output

    def counts(self, result):
        """Return true positives, false positives and false negatives."""
        return [result[key] for key in self.COUNT_KEYS]

    def tally(self, hits, false, missed, **changes):
        """Run the helper on events that give the three counts for one label.

        Each reference event has its own second. A hit is a detection on the
        second of a reference event, and a false detection is far from all.
        """
        reference = [self.event(10 * i, 10 * i + 1) for i in range(hits + missed)]
        detections = [self.event(10 * i, 10 * i + 1, score=0.9) for i in range(hits)]
        detections += [
            self.event(10 * i + 5, 10 * i + 6, score=0.9) for i in range(false)
        ]
        return self.evaluate(reference, detections, **changes)

    def result(self, *values):
        return dict(zip(self.RESULT_KEYS, values))

    def assert_same(self, got, want, path="output"):
        """Compare two outputs in full: the keys in their order and every value.

        Floats are compared to twelve places, the rest exactly.
        """
        if isinstance(want, dict):
            self.assertEqual(list(got), list(want), path)
            for key in want:
                self.assert_same(got[key], want[key], f"{path}.{key}")
        elif isinstance(want, list):
            self.assertEqual(len(got), len(want), path)
            for n, (a, b) in enumerate(zip(got, want)):
                self.assert_same(a, b, f"{path}[{n}]")
        elif isinstance(want, float):
            self.assertIsInstance(got, float, path)
            self.assertAlmostEqual(got, want, places=12, msg=path)
        else:
            self.assertEqual(got, want, path)

    def test_worked_example(self):
        # By hand, with IoU = shared time / time covered by either event.
        # Matching, highest score first, within one recording and label:
        # 0.9 song 1.2-2.2 against song 1.0-2.0: 0.8 / 1.2 = 2/3, a match.
        # 0.8 song 7.1-8.1 in pond-01: the only event there is a call, and the
        #     song 1.0-2.0 shares no time with it: false.
        # 0.7 call 7.0-8.0 against call 7.0-8.0: IoU 1, a match.
        # 0.6 song 1.9-3.1 against song 2.0-3.0: 1.0 / 1.2 = 5/6, a match.
        # 0.3 call 6.2-7.0 against call 6.0-7.0: 0.8 / 1.0, a match, but the
        #     score is below the threshold 0.5.
        # At the threshold:
        # song: 2 true, 1 false, 0 missed: precision 2/3, recall 2/2,
        #     F1 = 2 * 2 / (2 * 2 + 1 + 0) = 4/5.
        # call: 1 true, 0 false, 1 missed: precision 1/1, recall 1/2,
        #     F1 = 2 / (2 + 0 + 1) = 2/3. Recall 0.5 is below the minimum 0.6.
        # pooled: 3 true, 1 false, 1 missed: precision 3/4, recall 3/4,
        #     F1 = 6 / (6 + 1 + 1) = 3/4.
        # pond-01: both events found and one false song. pond-02: the song
        #     found, the call missed.
        # Average precision, a step for each score, recall gain * precision:
        # song, 2 events: 0.9 true 1/2 * 1/1, 0.8 false, 0.6 true 1/2 * 2/3:
        #     1/2 + 1/3 = 5/6.
        # call, 2 events: 0.7 true 1/2 * 1/1, 0.3 true 1/2 * 2/2: 1.
        # pooled, 4 events: 0.9 true 1/4 * 1/1, 0.8 false, 0.7 true 1/4 * 2/3,
        #     0.6 true 1/4 * 3/4, 0.3 true 1/4 * 4/5:
        #     1/4 + 1/6 + 3/16 + 1/5 = (60 + 40 + 45 + 48) / 240 = 193/240.
        # The Wilson limits are an independent calculation: wilson_limits.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")

        def limits(hits, n):
            return wilson_limits(hits, n, 0.95)

        want = {
            "outcome": "finding",
            "reasons": [
                "label 'call': recall 0.500000 is below minimum_recall 0.600000"
            ],
            "labels": {
                "call": self.result(
                    1, 0, 1, 1.0, 0.5, 2 / 3, limits(1, 1), limits(1, 2), 1.0
                ),
                "song": self.result(
                    2, 1, 0, 2 / 3, 1.0, 0.8, limits(2, 3), limits(2, 2), 5 / 6
                ),
            },
            "pooled": self.result(
                3, 1, 1, 0.75, 0.75, 0.75, limits(3, 4), limits(3, 4), 193 / 240
            ),
            "recordings": {
                "pond-01.wav": dict(zip(self.COUNT_KEYS, (2, 1, 0))),
                "pond-02.wav": dict(zip(self.COUNT_KEYS, (1, 0, 1))),
            },
        }
        self.assert_same(output, want)
        # The fractions and the rounded limits are met to the last digit.
        self.assertEqual(output, want)
        # The limits, to check the copy made here: 1 of 1 gives
        # 1 / (1 + z^2) with z = 1.959964, which is 0.206549, to 1.
        self.assertEqual(limits(1, 1), [0.206549, 1.0])
        # The committed output was written from the same derivation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), want)

    def test_wilson_limits_by_hand(self):
        # By hand from the quadratic at wilson_limits. With every one of n
        # found it is (n + z^2) p^2 - (2 n + z^2) p + n = 0, with the roots
        # n / (n + z^2) and 1. With none of n found it is
        # (n + z^2) p^2 - z^2 p = 0, with the roots 0 and z^2 / (n + z^2).
        z = normal_quantile(0.975)
        # Published value: z is -1.645 for a one-sided 95 % limit in NIST
        # section 7.2.4.1, which is the two-sided 90 % quantile.
        self.assertEqual(round(normal_quantile(0.95), 3), 1.645)
        for n in (1, 2, 7, 40):
            with self.subTest(n=n):
                found = self.tally(n, 0, 0)["pooled"]
                missed = self.tally(0, n, n)["pooled"]
                for key in ("precision_interval", "recall_interval"):
                    self.assertEqual(found[key], [round(n / (n + z * z), 6), 1.0])
                    self.assertEqual(
                        missed[key], [0.0, round(z * z / (n + z * z), 6)]
                    )
                    # Rounding a limit just below 0 must not leave -0.0, which
                    # is equal to 0.0 and is printed with its sign.
                    self.assertEqual(math.copysign(1, missed[key][0]), 1)

    def test_published_wilson_example(self):
        # Published example: NIST/SEMATECH e-Handbook, section 7.2.4.1, gives
        # the one-sided 95 % lower limit 0.09577 for a proportion of 0.13 in
        # a sample of 200. A one-sided 95 % limit is the limit of a two-sided
        # 90 % interval. Here 26 of 200 detections are true, so the precision
        # is 0.13.
        output = self.tally(26, 174, 0, confidence_level=0.9)
        self.assertEqual(self.counts(output["pooled"]), [26, 174, 0])
        self.assertEqual(output["pooled"]["precision"], 0.13)
        self.assertEqual(round(output["pooled"]["precision_interval"][0], 5), 0.09577)

    def test_wilson_limits_solve_the_test_equation(self):
        # Independent calculation and property: at each limit p the test
        # statistic of NIST section 7.2.4 equals the quantile, so
        # n * (hits / n - p)^2 = z^2 * p * (1 - p), and the observed
        # proportion lies between the limits.
        rng = random.Random(7)
        for number in range(40):
            hits, false, missed = (rng.randint(0, 12) for _ in range(3))
            level = rng.choice([0.8, 0.9, 0.95, 0.99])
            z = normal_quantile((1 + level) / 2)
            output = self.tally(hits, false, missed, confidence_level=level)
            for key, n in [("precision", hits + false), ("recall", hits + missed)]:
                interval = output["pooled"][f"{key}_interval"]
                with self.subTest(number, key=key, hits=hits, n=n, level=level):
                    if n == 0:
                        self.assertIsNone(interval)
                        self.assertIsNone(output["pooled"][key])
                        continue
                    self.assertEqual(output["pooled"][key], hits / n)
                    self.assertEqual(interval, wilson_limits(hits, n, level))
                    low, high = interval
                    self.assertTrue(0 <= low <= hits / n <= high <= 1, interval)
                    # The limits are rounded to six decimals, and n is at
                    # most 24, so the two sides differ by less than 0.0001.
                    for p in interval:
                        self.assertAlmostEqual(
                            n * (hits / n - p) ** 2, z * z * p * (1 - p), delta=1e-4
                        )

    def test_iou_matching(self):
        event = self.event
        # By hand, in the comment above each group of rows: the IoU of the pair
        # against the threshold. A match is 1 true, anything else 1 false and
        # 1 missed.
        for label, reference, detection, threshold, want in [
            # The events share 1 s of the 2 s they cover, IoU 1/2.
            ("at the threshold", (0.5, 1.5), (0.5, 2.5), 0.5, [1, 0, 0]),
            ("below the threshold", (0.5, 1.5), (0.5, 2.5), 0.51, [0, 1, 1]),
            # They share 1 s of 1.5 s, IoU 2/3.
            ("above the threshold", (0.5, 1.5), (0, 1.5), 0.66, [1, 0, 0]),
            ("below a higher threshold", (0.5, 1.5), (0, 1.5), 0.67, [0, 1, 1]),
            # They share 0.1 s of the 0.2 s they cover. In binary floating
            # point (0.3 - 0.2) / (0.3 - 0.1) is just below 1/2. The helper
            # reads the numbers as the decimal fractions they were written as.
            ("at the threshold in decimals", (0.2, 0.3), (0.1, 0.3), 0.5, [1, 0, 0]),
            # The same bounds give IoU 1.
            ("the same bounds", (0.5, 1.5), (0.5, 1.5), 1, [1, 0, 0]),
            # They share 0.9 s of the 1 s they cover, IoU 9/10.
            ("nearly the same bounds", (0.5, 1.5), (0.5, 1.4), 1, [0, 1, 1]),
            # Events that only touch share no time.
            ("touching", (0.5, 1.5), (1.5, 2.5), 0.01, [0, 1, 1]),
            ("touching, detection first", (1.5, 2.5), (0.5, 1.5), 0.01, [0, 1, 1]),
            # The reference event starts 0.5 s before the detection, and they
            # share 1.5 s of the 2 s they cover, IoU 3/4.
            ("reference starts first", (0.5, 2.5), (1.0, 2.5), 0.75, [1, 0, 0]),
            ("reference starts first, below", (0.5, 2.5), (1.0, 2.5), 0.76, [0, 1, 1]),
            # A long reference event that starts 90 s before a short detection
            # at its end: they share 10 s of 100 s, IoU 1/10.
            ("reference starts long before", (0, 100), (90, 100), 0.1, [1, 0, 0]),
            # A long detection around a short reference event: 1 s of 100 s.
            ("detection starts long before", (99, 100), (0, 100), 0.01, [1, 0, 0]),
        ]:
            with self.subTest(label):
                output = self.evaluate(
                    [event(*reference)],
                    [event(*detection, score=0.9)],
                    match={"method": "iou", "threshold": threshold},
                )
                self.assertEqual(self.counts(output["pooled"]), want)
        self.assertLess((0.3 - 0.2) / (0.3 - 0.1), 0.5)

    def test_onset_offset_matching(self):
        event = self.event

        def rule(onset, offset):
            return {
                "method": "onset_offset",
                "onset_tolerance_s": onset,
                "offset_tolerance_s": offset,
            }

        # By hand, against the reference event 1.0-2.0. Each row says by how
        # much the onset and the offset of the detection differ from it. A
        # detection matches, 1 true, when both are within the tolerances,
        # whether it is early or late. Otherwise it is 1 false and the event
        # 1 missed.
        for label, detection, match, want in [
            # Onset 0.1 s late, offset 0.4 s late.
            ("inside both tolerances", (1.1, 2.4), rule(0.2, 0.5), [1, 0, 0]),
            # Onset 0.3 s early, then 0.3 s late; the offset is the same.
            ("onset too early", (0.7, 2.0), rule(0.2, 0.5), [0, 1, 1]),
            ("onset too late", (1.3, 2.0), rule(0.2, 0.5), [0, 1, 1]),
            # Offset 0.6 s late, then 0.6 s early; the onset is the same.
            ("offset too late", (1.0, 2.6), rule(0.2, 0.5), [0, 1, 1]),
            ("offset too early", (1.0, 1.4), rule(0.2, 0.5), [0, 1, 1]),
            # Onset 0.2 s early and 0.2 s late, which is the tolerance, then
            # 0.21 s early and late.
            ("onset early by the tolerance", (0.8, 2.0), rule(0.2, 0), [1, 0, 0]),
            ("onset late by the tolerance", (1.2, 2.0), rule(0.2, 0), [1, 0, 0]),
            ("onset early past the tolerance", (0.79, 2.0), rule(0.2, 0), [0, 1, 1]),
            ("onset late past the tolerance", (1.21, 2.0), rule(0.2, 0), [0, 1, 1]),
            # Offset 0.5 s early and 0.5 s late, which is the tolerance, then
            # 0.51 s early and late.
            ("offset early by the tolerance", (1.0, 1.5), rule(0, 0.5), [1, 0, 0]),
            ("offset late by the tolerance", (1.0, 2.5), rule(0, 0.5), [1, 0, 0]),
            ("offset early past the tolerance", (1.0, 1.49), rule(0, 0.5), [0, 1, 1]),
            ("offset late past the tolerance", (1.0, 2.51), rule(0, 0.5), [0, 1, 1]),
            # Both the same, then the offset 0.001 s late.
            ("no tolerance, same bounds", (1.0, 2.0), rule(0, 0), [1, 0, 0]),
            ("no tolerance, other end", (1.0, 2.001), rule(0, 0), [0, 1, 1]),
        ]:
            with self.subTest(label):
                output = self.evaluate(
                    [event(1.0, 2.0)], [event(*detection, score=0.9)], match=match
                )
                self.assertEqual(self.counts(output["pooled"]), want)
        # In binary floating point 0.8 - 0.6 is above 0.2. The helper reads
        # decimal fractions, so by hand these onsets differ by the tolerance
        # and the detection matches.
        self.assertGreater(0.8 - 0.6, 0.2)
        output = self.evaluate(
            [event(0.6, 2.0)], [event(0.8, 2.0, score=0.9)], match=rule(0.2, 0)
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # The rule asks for no shared time: a short event next to its
        # reference event matches when both ends are within the tolerances.
        # By hand: both ends are 0.1 s apart, which is the tolerance.
        output = self.evaluate(
            [event(1.0, 1.1)], [event(1.1, 1.2, score=0.9)], match=rule(0.1, 0.1)
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])

    def test_a_reference_event_is_matched_at_most_once(self):
        event = self.event
        # By hand: two detections lie on one reference event. The one with the
        # higher score takes it, whichever comes first in the input. The
        # threshold 0.5 is between the scores, so the counts show which one it
        # was: 1 true if the score 0.9 took the event, and 1 false and 1 missed
        # if the score 0.4 did.
        on_event = [event(1.0, 2.0, score=0.9), event(1.1, 2.0, score=0.4)]
        for detections in (on_event, on_event[::-1]):
            output = self.evaluate([event(1.0, 2.0)], detections)
            self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # By hand: with the scores swapped the detection 1.1-2.0 takes the
        # event, and at the threshold 0.5 it is the only one counted: 1 true.
        # At a threshold of 0.3 the detection 1.0-2.0 is counted too. Its event
        # is taken, so it is a false positive.
        on_event = [event(1.0, 2.0, score=0.4), event(1.1, 2.0, score=0.9)]
        for detections in (on_event, on_event[::-1]):
            output = self.evaluate([event(1.0, 2.0)], detections)
            self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
            output = self.evaluate([event(1.0, 2.0)], detections, score_threshold=0.3)
            self.assertEqual(self.counts(output["pooled"]), [1, 1, 0])

    def test_events_of_any_length_and_order_are_found(self):
        event = self.event
        match = {"method": "iou", "threshold": 0.1}
        # By hand: a reference event of 100 s among short ones, listed first,
        # in the middle and last, and the short ones before and after it in
        # time. The detection 90-100 shares 10 s of 100 s with the long event,
        # IoU 1/10, and no time with the short ones at 150-151, 200-201 and
        # 300-301: 1 true, 3 missed. The helper looks for events near a
        # detection by their start, and the long event starts 90 s before it.
        short = [event(150, 151), event(200, 201), event(300, 301)]
        for place in range(4):
            with self.subTest(place=place):
                reference = short[:place] + [event(0, 100)] + short[place:]
                output = self.evaluate(
                    reference, [event(90, 100, score=0.9)], match=match
                )
                self.assertEqual(self.counts(output["pooled"]), [1, 0, 3])
        # The long event belongs to another label or another recording: the
        # detection then shares time with no event of its own. By hand:
        # 1 false, and the four reference events are missed.
        for other in ({"label": "call"}, {"recording": "b.wav"}):
            with self.subTest(other=other):
                reference = short + [event(0, 100, **other)]
                output = self.evaluate(
                    reference, [event(90, 100, score=0.9)], match=match
                )
                self.assertEqual(self.counts(output["pooled"]), [0, 1, 4])
        # By hand, under the onset and offset rule with 1 s for both: reference
        # events listed out of time order, and a detection for each, half a
        # second late. Every detection finds its event: 4 true.
        rule = {
            "method": "onset_offset",
            "onset_tolerance_s": 1,
            "offset_tolerance_s": 1,
        }
        starts = [300, 10, 200, 50]
        reference = [event(start, start + 2) for start in starts]
        detections = [
            event(start + 0.5, start + 2.5, score=0.9) for start in sorted(starts)
        ]
        output = self.evaluate(reference, detections, match=rule)
        self.assertEqual(self.counts(output["pooled"]), [4, 0, 0])

    def test_the_largest_overlap_is_taken(self):
        event = self.event
        match = {"method": "iou", "threshold": 0.2}
        reference = [event(0, 2), event(2, 4)]
        # By hand: the detection 1-4 has IoU 1/4 with the event 0-2 and 2/3
        # with the event 2-4, and takes the second. The detection 2-4 then
        # finds its event taken and shares no time with the other: 1 true,
        # 1 false, 1 missed. Taking the first event that fits would give 2
        # true.
        detections = [event(1, 4, score=0.9), event(2, 4, score=0.8)]
        output = self.evaluate(reference, detections, match=match)
        self.assertEqual(self.counts(output["pooled"]), [1, 1, 1])
        # The detection 1-3 has IoU 1/3 with both events and takes the one
        # that is listed first. The detection 0-2 then finds its event taken.
        detections = [event(1, 3, score=0.9), event(0, 2, score=0.8)]
        output = self.evaluate(reference, detections, match=match)
        self.assertEqual(self.counts(output["pooled"]), [1, 1, 1])
        # By hand: with the event 2-4 listed first the detection 1-3 takes that
        # one, and the detection 0-2 finds its own event free: 2 true.
        output = self.evaluate(reference[::-1], detections, match=match)
        self.assertEqual(self.counts(output["pooled"]), [2, 0, 0])

    def test_equal_scores_are_taken_in_input_order(self):
        event = self.event
        match = {"method": "iou", "threshold": 0.2}
        reference = [event(0, 2), event(2, 4)]
        # By hand: the wide detection 0.5-3 has IoU 1.5 / 3 = 1/2 with the
        # event 0-2 and 1 / 3.5 = 2/7 with the event 2-4. The narrow one
        # fits the event 0-2 alone. If the wide one goes first it takes the
        # event 0-2 and the narrow one is false. If the narrow one goes
        # first, the wide one takes the event 2-4.
        wide, narrow = event(0.5, 3, score=0.7), event(0, 2, score=0.7)
        output = self.evaluate(reference, [wide, narrow], match=match)
        self.assertEqual(self.counts(output["pooled"]), [1, 1, 1])
        output = self.evaluate(reference, [narrow, wide], match=match)
        self.assertEqual(self.counts(output["pooled"]), [2, 0, 0])
        # A higher score goes first wherever it is in the input.
        wide = event(0.5, 3, score=0.8)
        for detections in ([wide, narrow], [narrow, wide]):
            output = self.evaluate(reference, detections, match=match)
            self.assertEqual(self.counts(output["pooled"]), [1, 1, 1])

    def test_other_recordings_and_labels_never_match(self):
        event = self.event
        # By hand: the same second in another recording is one false detection
        # there and one missed event here.
        output = self.evaluate(
            [event(1, 2)], [event(1, 2, score=0.9, recording="b.wav")]
        )
        self.assertEqual(self.counts(output["pooled"]), [0, 1, 1])
        self.assertEqual(self.counts(output["recordings"]["a.wav"]), [0, 0, 1])
        self.assertEqual(self.counts(output["recordings"]["b.wav"]), [0, 1, 0])
        # By hand: the same second under another label is one missed song and
        # one false detection of the other label, also where only the case or
        # a space differs: labels are compared as written.
        for other in ("call", "Song", "song "):
            with self.subTest(other=other):
                output = self.evaluate(
                    [event(1, 2, "song")], [event(1, 2, other, score=0.9)]
                )
                self.assertEqual(sorted(output["labels"]), sorted(["song", other]))
                self.assertEqual(self.counts(output["labels"]["song"]), [0, 0, 1])
                self.assertEqual(self.counts(output["labels"][other]), [0, 1, 0])
                self.assertEqual(self.counts(output["pooled"]), [0, 1, 1])

    def test_results_per_label_and_counts_per_recording(self):
        event = self.event
        # By hand. a.wav: the song is found, the call is missed, and one call
        # detection is false. b.wav: the call is found and a second detection
        # on it is false; the song detection there has the score 0.2.
        reference = [
            event(1, 2, "song", recording="a.wav"),
            event(5, 6, "call", recording="a.wav"),
            event(1, 2, "call", recording="b.wav"),
        ]
        detections = [
            event(1, 2, "song", 0.9, "a.wav"),
            event(8, 9, "call", 0.8, "a.wav"),
            event(1, 2, "call", 0.7, "b.wav"),
            event(1, 2, "call", 0.6, "b.wav"),
            event(4, 5, "song", 0.2, "b.wav"),
        ]
        output = self.evaluate(reference, detections)
        self.assertEqual(list(output["labels"]), ["call", "song"])
        self.assertEqual(list(output["recordings"]), ["a.wav", "b.wav"])
        self.assertEqual(self.counts(output["labels"]["song"]), [1, 0, 0])
        self.assertEqual(self.counts(output["labels"]["call"]), [1, 2, 1])
        self.assertEqual(self.counts(output["pooled"]), [2, 2, 1])
        self.assertEqual(self.counts(output["recordings"]["a.wav"]), [1, 1, 1])
        self.assertEqual(self.counts(output["recordings"]["b.wav"]), [1, 1, 0])
        # call: precision 1/3, recall 1/2, F1 = 2 / (2 + 2 + 1) = 2/5.
        call = output["labels"]["call"]
        self.assertEqual(call["precision"], 1 / 3)
        self.assertEqual(call["recall"], 0.5)
        self.assertEqual(call["f1"], 0.4)
        # Its steps: 0.8 false, 0.7 true 1/2 * 1/2, 0.6 false: 1/4.
        self.assertEqual(call["average_precision"], 0.25)
        # song, 1 event: 0.9 true 1/1 * 1/1, then 0.2 false: 1.
        self.assertEqual(output["labels"]["song"]["average_precision"], 1.0)
        # pooled, 3 events: 0.9 true 1/3 * 1/1, 0.8 false, 0.7 true
        # 1/3 * 2/3, 0.6 and 0.2 false: 1/3 + 2/9 = 5/9.
        self.assertEqual(output["pooled"]["average_precision"], 5 / 9)

    def test_average_precision_by_hand(self):
        event = self.event
        reference = [event(10 * i, 10 * i + 1) for i in range(3)]
        true_9, true_8 = event(0, 1, score=0.9), event(10, 11, score=0.8)
        false_8, false_5 = event(4, 5, score=0.8), event(14, 15, score=0.5)
        # By hand, 3 reference events, one never found. Equal scores are one
        # step, because no threshold separates them:
        # 0.9: 1 true of 1, recall 1/3: 1/3 * 1/1.
        # 0.8: 2 true of 3, recall 2/3: 1/3 * 2/3.
        # 0.5: 2 true of 4, no gain.
        # 1/3 + 2/9 = 5/9. Taking the two 0.8 one at a time would give 2/3
        # with the true one first.
        for detections in (
            [true_9, true_8, false_8, false_5],
            [false_5, false_8, true_8, true_9],
        ):
            output = self.evaluate(reference, detections)
            self.assertEqual(output["pooled"]["average_precision"], 5 / 9)
            self.assertEqual(output["labels"]["song"]["average_precision"], 5 / 9)
            self.assertEqual(self.counts(output["pooled"]), [2, 2, 1])
        # The score threshold does not enter: the whole ranking is used.
        for threshold in (0, 0.85, 2):
            output = self.evaluate(
                reference, [true_9, true_8, false_8, false_5], score_threshold=threshold
            )
            self.assertEqual(output["pooled"]["average_precision"], 5 / 9)
        # Every event found by the top of the ranking gives 1, and false
        # detections below them change nothing.
        found = [event(10 * i, 10 * i + 1, score=0.9 - i / 10) for i in range(3)]
        output = self.evaluate(reference, found + [false_5])
        self.assertEqual(output["pooled"]["average_precision"], 1.0)
        # One false detection on top: 1/3 * (1/2 + 2/3 + 3/4) = 23/36.
        output = self.evaluate(reference, found + [event(4, 5, score=0.95)])
        self.assertEqual(output["pooled"]["average_precision"], 23 / 36)
        # Without a detection no step adds recall, and the sum is 0.
        output = self.evaluate(reference, [])
        self.assertEqual(output["pooled"]["average_precision"], 0.0)
        # Without a reference event recall has no denominator.
        output = self.evaluate([], [false_5])
        self.assertIsNone(output["pooled"]["average_precision"])

    def random_case(self, rng):
        """Return invented events that sit on whole seconds ten seconds apart.

        Two events share time only when they sit on the same second, and
        their IoU is then 1.
        """

        def events(count, scored):
            rows = []
            for _ in range(count):
                slot = 10 * rng.randint(0, 3)
                row = self.event(
                    slot,
                    slot + 1,
                    rng.choice(["song", "call"]),
                    rng.choice([0.2, 0.4, 0.6, 0.8]) if scored else None,
                    rng.choice(["a.wav", "b.wav"]),
                )
                rows.append(row)
            return rows

        return events(rng.randint(0, 8), False), events(rng.randint(0, 10), True)

    def test_counts_equal_a_slot_by_slot_count(self):
        # Independent calculation: with the events of random_case, the
        # detections on one second of one recording and label can take as
        # many reference events as lie there, highest scores first. Within
        # one score the order does not change how many are true at a
        # threshold, since equal scores are on the same side of it.
        rng = random.Random(11)
        for number in range(60):
            reference, detections = self.random_case(rng)
            threshold = rng.choice([0.1, 0.4, 0.5, 0.9])
            place = ("recording", "label", "start_s")

            def where(event):
                return tuple(event[key] for key in place)

            there = Counter(where(event) for event in reference)
            true = Counter()
            false = Counter()
            for slot in {where(event) for event in detections}:
                scores = [e["score"] for e in detections if where(e) == slot]
                for rank, score in enumerate(sorted(scores, reverse=True)):
                    if score >= threshold:
                        (true if rank < there[slot] else false)[slot] += 1
            with self.subTest(number, reference=reference, detections=detections):
                output = self.evaluate(reference, detections, score_threshold=threshold)
                for index, key in ((0, "recordings"), (1, "labels")):
                    names = {e[place[index]] for e in reference + detections}
                    self.assertEqual(set(output[key]), names)
                    for name, result in output[key].items():
                        tp, fp, events = (
                            sum(n for slot, n in tally.items() if slot[index] == name)
                            for tally in (true, false, there)
                        )
                        self.assertEqual(self.counts(result), [tp, fp, events - tp])
                self.assertEqual(
                    self.counts(output["pooled"]),
                    [
                        sum(true.values()),
                        sum(false.values()),
                        len(reference) - sum(true.values()),
                    ],
                )

    def test_average_precision_is_the_step_sum_over_thresholds(self):
        # Property from the definition: with P and R the precision and recall
        # at each distinct score taken as the threshold, highest first, average
        # precision is the sum of (R - previous R) * P. The sum is formed here
        # in fractions. P and R come from the counts the helper gives in one
        # run for each threshold, and test_counts_equal_a_slot_by_slot_count
        # checks such counts without the helper.
        rng = random.Random(12)
        defined = []
        for number in range(40):
            reference, detections = self.random_case(rng)
            output = self.evaluate(reference, detections)
            scores = sorted({e["score"] for e in detections}, reverse=True)
            runs = [
                self.evaluate(reference, detections, score_threshold=score)
                for score in scores
            ]
            groups = [("labels", name) for name in output["labels"]]
            for key, name in [("pooled", None), *groups]:
                steps = [run[key] if name is None else run[key][name] for run in runs]
                got = output[key] if name is None else output[key][name]
                events = got["true_positives"] + got["false_negatives"]
                with self.subTest(number, group=name or key):
                    defined.append(events > 0)
                    if events == 0:
                        self.assertIsNone(got["average_precision"])
                        continue
                    total, before = Fraction(0), Fraction(0)
                    for step in steps:
                        tp, fp, _ = self.counts(step)
                        if tp + fp == 0:
                            # No detection of this label is at or above this
                            # score, so the step adds no recall.
                            continue
                        recall = Fraction(tp, events)
                        total += (recall - before) * Fraction(tp, tp + fp)
                        before = recall
                    self.assertEqual(got["average_precision"], float(total))
                    # Property: average precision lies between 0 and 1.
                    self.assertTrue(0 <= got["average_precision"] <= 1)
        # The cases cover groups with and without reference events.
        self.assertGreater(sum(defined), 60)
        self.assertLess(sum(defined), len(defined))

    def test_order_of_the_input_does_not_matter_without_ties(self):
        # Property: the worked example has no equal scores and no equal
        # overlaps, so the order of the events changes nothing.
        want = run(self.NAME, **self.case())
        data = self.case()
        reordered = self.case(
            reference=data["reference"][::-1], detections=data["detections"][::-1]
        )
        self.assertEqual(run(self.NAME, **reordered), want)

    def test_events_from_the_converter(self):
        # The events that annotation-format-conversion writes have nine keys.
        # The keys that this helper does not read may hold anything.
        path = SKILLS / "annotation-format-conversion/examples/output.json"
        events = json.loads(read_utf8(path))["events"]
        self.assertEqual(len(events), 3)
        for event in events:
            self.assertEqual(tuple(event), EVENT_KEYS)
        # By construction: the detections are copies of the first two of the
        # three events, so 2 are found, none is false and 1 is missed.
        detections = [dict(event, score=0.9) for event in events[:2]]
        output = self.evaluate(events, detections)
        self.assertEqual(self.counts(output["pooled"]), [2, 0, 1])
        self.assertEqual(sorted(output["labels"]), ["call", "song"])
        self.assertEqual(list(output["recordings"]), ["meadow-01.wav"])
        # The optional keys may also be left out.
        bare = [{key: event[key] for key in REQUIRED_EVENT_KEYS} for event in events]
        self.assertEqual(self.evaluate(bare, detections), output)

    def test_score_at_the_threshold_counts(self):
        event = self.event
        reference = [event(1, 2)]
        # By hand: one detection on the one reference event. A score of 0.5
        # meets the threshold 0.5: 1 true. Scores of 0.49 and 0.3 are below it,
        # so the detection is not counted and the event is missed.
        for score, want in [(0.5, [1, 0, 0]), (0.49, [0, 0, 1]), (0.3, [0, 0, 1])]:
            with self.subTest(score=score):
                output = self.evaluate(reference, [event(1, 2, score=score)])
                self.assertEqual(self.counts(output["pooled"]), want)
        # A score may be any finite number, such as a logit. By hand: -1.5 is
        # above the threshold -2 and lies on the event, and -7 is below it:
        # 1 true.
        output = self.evaluate(
            reference,
            [event(1, 2, score=-1.5), event(5, 6, score=-7)],
            score_threshold=-2,
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # A whole number too large for a float is still a number. By hand: the
        # score equals the threshold and the bounds are the same: 1 true.
        huge = 10**400
        output = self.evaluate(
            [event(1, huge)], [event(1, huge, score=huge)], score_threshold=huge
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])

    def test_pass(self):
        # By hand: 4 true, 1 false, 1 missed: precision 4/5 and recall 4/5.
        for minimum in (0.8, 0.5, 0.001):
            with self.subTest(minimum=minimum):
                output = self.tally(
                    4, 1, 1, minimum_precision=minimum, minimum_recall=minimum
                )
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["pooled"]["precision"], 0.8)
                self.assertEqual(output["pooled"]["recall"], 0.8)
                self.assertEqual(output["labels"]["song"], output["pooled"])
        # The worked example passes with a minimum recall that the call meets.
        output = run(self.NAME, **self.case(minimum_recall=0.5))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        output = self.tally(3, 0, 0, minimum_precision=1, minimum_recall=1)
        self.assert_outcome(output, "pass")

    def test_finding_below_a_minimum_names_the_label(self):
        # By hand: 4 true, 1 false, 1 missed: precision 4/5 and recall 4/5.
        output = self.tally(4, 1, 1, minimum_precision=0.81, minimum_recall=0.8)
        self.assert_outcome(
            output,
            "finding",
            "label 'song': precision 0.800000 is below minimum_precision 0.810000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        output = self.tally(4, 1, 1, minimum_precision=0.8, minimum_recall=0.9)
        self.assert_outcome(
            output,
            "finding",
            "label 'song': recall 0.800000 is below minimum_recall 0.900000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        output = self.tally(4, 1, 1, minimum_precision=1, minimum_recall=1)
        self.assert_outcome(output, "finding", "precision 0.800000", "recall 0.800000")
        self.assertEqual(len(output["reasons"]), 2)
        # Every label is judged alone. Pooled, the worked example has the
        # recall 3/4, above the minimum that its calls miss.
        output = run(self.NAME, **self.case())
        self.assert_outcome(output, "finding", "label 'call': recall 0.500000")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["pooled"]["recall"], 0.75)
        output = run(self.NAME, **self.case(minimum_precision=0.7))
        self.assert_outcome(
            output,
            "finding",
            "label 'song': precision 0.666667 is below minimum_precision 0.700000",
            "label 'call': recall 0.500000 is below minimum_recall 0.600000",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_finding_for_recall_zero_without_a_detection(self):
        event = self.event
        # By hand: 2 reference events and no detection at the threshold: 0 true,
        # 0 false and 2 missed, so recall is 0/2 and precision 0/0 has no value.
        reference = [event(1, 2), event(5, 6)]
        for label, detections in [
            ("no detection", []),
            ("a detection below the threshold", [event(1, 2, score=0.4)]),
        ]:
            with self.subTest(label):
                output = self.evaluate(reference, detections, minimum_recall=0.5)
                self.assert_outcome(
                    output,
                    "finding",
                    "label 'song': recall 0.000000 is below minimum_recall 0.500000",
                    "minimum_precision is not declared",
                )
                result = output["labels"]["song"]
                self.assertEqual(self.counts(result), [0, 0, 2])
                self.assertEqual(result["recall"], 0.0)
                self.assertIsNone(result["precision"])
                self.assertIsNone(result["precision_interval"])
                self.assertIsNone(result["f1"])
        # With both minimums declared the precision that has no value is
        # named as well, and the outcome stays a finding.
        output = self.evaluate(
            reference, [], minimum_recall=0.5, minimum_precision=0.5
        )
        self.assert_outcome(
            output,
            "finding",
            "recall 0.000000 is below minimum_recall",
            "label 'song': precision is not defined, so minimum_precision was not",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_finding_for_precision_zero_without_a_reference_event(self):
        event = self.event
        # By hand: 2 detections at the threshold and no reference event: 0 true,
        # 2 false and 0 missed, so precision is 0/2 and recall 0/0 has no value.
        detections = [event(1, 2, score=0.9), event(5, 6, score=0.6)]
        output = self.evaluate([], detections, minimum_precision=0.5)
        self.assert_outcome(
            output,
            "finding",
            "label 'song': precision 0.000000 is below minimum_precision 0.500000",
            "minimum_recall is not declared",
        )
        result = output["labels"]["song"]
        self.assertEqual(self.counts(result), [0, 2, 0])
        self.assertEqual(result["precision"], 0.0)
        self.assertIsNone(result["recall"])
        self.assertIsNone(result["recall_interval"])
        self.assertIsNone(result["f1"])
        self.assertIsNone(result["average_precision"])
        output = self.evaluate(
            [], detections, minimum_precision=0.5, minimum_recall=0.5
        )
        self.assert_outcome(
            output,
            "finding",
            "precision 0.000000 is below minimum_precision",
            "label 'song': recall is not defined, so minimum_recall was not checked",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_f1_is_zero_when_nothing_is_true(self):
        # By hand: 0 true, 2 false, 3 missed. Precision 0/2 and recall 0/3
        # have values, and F1 = 2 * 0 / (0 + 2 + 3) = 0.
        result = self.tally(0, 2, 3)["pooled"]
        self.assertEqual(self.counts(result), [0, 2, 3])
        self.assertEqual(
            [result["precision"], result["recall"], result["f1"]], [0.0, 0.0, 0.0]
        )

    def test_undetermined_for_a_minimum_whose_metric_is_null(self):
        event = self.event
        limits = {"minimum_precision": 0.5, "minimum_recall": 0.5}
        # By hand: a song is found, so its precision is 1/1 and its recall 1/1.
        # The only call is a detection below the threshold: no call is detected
        # at the threshold and none is in the reference, so its counts are 0
        # and neither metric of the call has a value.
        reference = [event(1, 2, "song")]
        detections = [event(1, 2, "song", 0.9), event(5, 6, "call", 0.2)]
        output = self.evaluate(reference, detections, **limits)
        self.assert_outcome(
            output,
            "undetermined",
            "label 'call': precision is not defined, so minimum_precision was not",
            "label 'call': recall is not defined, so minimum_recall was not checked",
        )
        self.assertEqual(len(output["reasons"]), 2)
        call = output["labels"]["call"]
        self.assertEqual(self.counts(call), [0, 0, 0])
        for key in self.RESULT_KEYS[3:]:
            self.assertIsNone(call[key], key)
        # The numbers of the other label are still returned.
        self.assertEqual(output["labels"]["song"]["precision"], 1.0)
        self.assertEqual(output["labels"]["song"]["recall"], 1.0)
        # Reference events without a detection at the threshold: precision
        # has no value. Only its minimum is declared here. By hand: the one
        # song is missed, so recall is 0/1.
        output = self.evaluate(reference, [], minimum_precision=0.5)
        self.assert_outcome(
            output,
            "undetermined",
            "label 'song': precision is not defined",
            "minimum_recall is not declared",
        )
        self.assertEqual(len(output["reasons"]), 2)
        self.assertEqual(output["labels"]["song"]["recall"], 0.0)

    def test_undetermined_without_a_minimum(self):
        both = self.case()
        for label, drop, reasons in [
            ("no minimum precision", ["minimum_precision"], ["minimum_precision is"]),
            ("no minimum recall", ["minimum_recall"], ["minimum_recall is"]),
            (
                "neither",
                ["minimum_precision", "minimum_recall"],
                ["minimum_precision is not declared", "minimum_recall is not declared"],
            ),
        ]:
            absent = {key: value for key, value in both.items() if key not in drop}
            null = dict(both, **dict.fromkeys(drop))
            for form, data in (("absent", absent), ("null", null)):
                with self.subTest(label, form=form):
                    output = run(self.NAME, **data)
                    if drop == ["minimum_precision"]:
                        # The recall of the calls is still below its minimum.
                        self.assert_outcome(output, "finding", *reasons)
                        self.assertEqual(len(output["reasons"]), 2)
                    else:
                        self.assert_outcome(output, "undetermined", *reasons)
                        self.assertEqual(len(output["reasons"]), len(drop))
                    # The numbers are those of the worked example.
                    self.assertEqual(self.counts(output["pooled"]), [3, 1, 1])
                    self.assertEqual(output["labels"]["song"]["f1"], 0.8)

    def test_undetermined_when_both_lists_are_empty(self):
        # By construction: there is no event, so every count is 0 and no metric
        # has a value.
        output = self.evaluate([], [], minimum_precision=0.5, minimum_recall=0.5)
        self.assert_outcome(output, "undetermined", "both empty")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["labels"], {})
        self.assertEqual(output["recordings"], {})
        self.assertEqual(output["pooled"], self.result(0, 0, 0, *[None] * 6))
        output = self.evaluate([], [])
        self.assert_outcome(
            output, "undetermined", "both empty", "minimum_precision", "minimum_recall"
        )
        self.assertEqual(len(output["reasons"]), 3)

    def test_either_list_may_be_empty(self):
        event = self.event
        limits = {"minimum_precision": 0.5, "minimum_recall": 0.5}
        # By hand: one reference event and no detection is 1 missed, recall 0/1.
        # One detection and no reference event is 1 false, precision 0/1.
        output = self.evaluate([event(1, 2)], [], **limits)
        self.assert_outcome(output, "finding", "recall 0.000000")
        self.assertEqual(self.counts(output["pooled"]), [0, 0, 1])
        output = self.evaluate([], [event(1, 2, score=0.9)], **limits)
        self.assert_outcome(output, "finding", "precision 0.000000")
        self.assertEqual(self.counts(output["pooled"]), [0, 1, 0])

    def test_precedence_of_a_finding_over_a_null_metric(self):
        event = self.event
        # By hand: the song has 1 true and 1 missed: recall 1/2, below 0.6. The
        # call is detected and has no reference event, so its recall has no
        # value. Its precision 0/1 is a finding as well.
        reference = [event(1, 2, "song"), event(5, 6, "song")]
        detections = [event(1, 2, "song", 0.9), event(8, 9, "call", 0.9)]
        output = self.evaluate(
            reference, detections, minimum_precision=0.6, minimum_recall=0.6
        )
        self.assert_outcome(
            output,
            "finding",
            "label 'song': recall 0.500000 is below minimum_recall 0.600000",
            "label 'call': precision 0.000000 is below minimum_precision 0.600000",
            "label 'call': recall is not defined, so minimum_recall was not checked",
        )
        self.assertEqual(len(output["reasons"]), 3)
        # With the call detected below the threshold only, neither of its
        # metrics has a value. The finding of the song still decides.
        detections = [event(1, 2, "song", 0.9), event(8, 9, "call", 0.1)]
        output = self.evaluate(
            reference, detections, minimum_precision=0.6, minimum_recall=0.6
        )
        self.assert_outcome(
            output,
            "finding",
            "label 'song': recall 0.500000",
            "label 'call': precision is not defined",
            "label 'call': recall is not defined",
        )
        self.assertEqual(len(output["reasons"]), 3)
        # A finding comes first in the reasons.
        self.assertIn("is below", output["reasons"][0])

    def test_malformed_events(self):
        event = self.event
        good = event(1, 2, score=0.9)
        for label, bad in [
            ("start equal to end", dict(good, end_s=1)),
            ("start above end", dict(good, start_s=3)),
            ("a time as text", dict(good, start_s="1.0")),
            ("a time that is null", dict(good, end_s=None)),
            ("a time that is a boolean", dict(good, start_s=True)),
            ("a time that is not a number", dict(good, end_s=math.nan)),
            ("an infinite time", dict(good, end_s=math.inf)),
            ("a label that is null", dict(good, label=None)),
            ("a label that is a number", dict(good, label=3)),
            ("an empty label", dict(good, label="")),
            ("a blank label", dict(good, label="  ")),
            ("a recording that is null", dict(good, recording=None)),
            ("a blank recording", dict(good, recording=" ")),
            ("an event that is a list", ["a.wav", 1, 2, "song"]),
            ("an event that is null", None),
        ]:
            for key in ("reference", "detections"):
                with self.subTest(label, key=key):
                    data = self.case(**{key: [good, bad]})
                    with self.assertRaises(ValueError):
                        run(self.NAME, **data)
        for missing in REQUIRED_EVENT_KEYS:
            for key in ("reference", "detections"):
                with self.subTest(missing=missing, key=key):
                    bad = {k: v for k, v in good.items() if k != missing}
                    with self.assertRaises(KeyError):
                        run(self.NAME, **self.case(**{key: [good, bad]}))

    def test_malformed_scores(self):
        good = self.event(1, 2, score=0.9)
        without = self.event(1, 2)
        with self.assertRaises(KeyError):
            run(self.NAME, **self.case(detections=[good, without]))
        for label, score in [
            ("null", None),
            ("text", "0.9"),
            ("a boolean", True),
            ("not a number", math.nan),
            ("infinite", math.inf),
            ("a list", [0.9]),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(detections=[dict(good, score=score)]))
        # A reference event may carry a score, which takes no part.
        output = run(self.NAME, **self.case(reference=[dict(good, score=None)]))
        self.assertEqual(check_outcome(output), [])

    def test_optional_event_keys_take_no_part_and_are_checked(self):
        # By construction: one reference event and one detection at the same
        # time, so one true positive whatever the other keys hold. The events
        # are as annotation-format-conversion writes them, with all nine keys,
        # and they differ in the channel and in the frequency bounds.
        marked = dict(self.event(1, 2), low_hz=2000.0, high_hz=6000.0, channel=1)
        marked.update(score=None, source_row=2)
        found = dict(self.event(1, 2, score=0.9), low_hz=100, high_hz=None)
        found.update(channel=2, source_row=None)
        self.assertEqual(sorted(marked), sorted(EVENT_KEYS))
        self.assertEqual(sorted(found), sorted(EVENT_KEYS))
        output = self.evaluate([marked], [found])
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # A reference event may carry a score that is a number.
        output = self.evaluate([dict(marked, score=0.4)], [found])
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        for key, label, value in [
            ("low_hz", "text", "abc"),
            ("low_hz", "a boolean", True),
            ("high_hz", "not a number", math.nan),
            ("high_hz", "infinite", math.inf),
            ("high_hz", "a list", [6000]),
            ("channel", "text", "1"),
            ("channel", "a fraction", 1.5),
            ("channel", "a float", 1.0),
            ("channel", "a boolean", True),
            ("source_row", "text", "2"),
            ("source_row", "a fraction", 2.5),
            ("source_row", "a list", [2]),
        ]:
            for name, good in (("reference", marked), ("detections", found)):
                with self.subTest(key=key, value=label, events=name):
                    data = self.case(**{name: [good, dict(good, **{key: value})]})
                    with self.assertRaisesRegex(ValueError, f"^{name} 2: {key} must"):
                        run(self.NAME, **data)
        for label, value in [("text", "0.4"), ("not a number", math.nan)]:
            with self.subTest("a score on a reference event", value=label):
                data = self.case(reference=[dict(marked, score=value)])
                with self.assertRaisesRegex(ValueError, "^reference 1: score must"):
                    run(self.NAME, **data)

    def test_malformed_lists(self):
        for key in ("reference", "detections"):
            for label, value in [
                ("null", None),
                ("an object", {"1": self.event(1, 2, score=0.9)}),
                ("text", "events"),
                ("a number", 3),
            ]:
                with self.subTest(label, key=key):
                    with self.assertRaises(ValueError):
                        run(self.NAME, **self.case(**{key: value}))

    def test_malformed_match(self):
        tolerances = {"onset_tolerance_s": 0.2, "offset_tolerance_s": 0.2}
        for label, match in [
            ("an unknown method", {"method": "overlap", "threshold": 0.5}),
            ("a method that is null", {"method": None, "threshold": 0.5}),
            ("a method that is a list", {"method": ["iou"], "threshold": 0.5}),
            ("a method in capitals", {"method": "IoU", "threshold": 0.5}),
            ("null", None),
            ("text", "iou"),
            ("a list", ["iou", 0.5]),
            ("a threshold of zero", {"method": "iou", "threshold": 0}),
            ("a negative threshold", {"method": "iou", "threshold": -0.5}),
            ("a threshold above one", {"method": "iou", "threshold": 1.5}),
            ("a threshold as text", {"method": "iou", "threshold": "0.5"}),
            ("a threshold that is null", {"method": "iou", "threshold": None}),
            ("a threshold that is a boolean", {"method": "iou", "threshold": True}),
            (
                "a negative tolerance",
                {"method": "onset_offset", **tolerances, "onset_tolerance_s": -0.1},
            ),
            (
                "a tolerance that is null",
                {"method": "onset_offset", **tolerances, "offset_tolerance_s": None},
            ),
            (
                "an infinite tolerance",
                {"method": "onset_offset", **tolerances, "onset_tolerance_s": math.inf},
            ),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(match=match))
        for label, match in [
            ("no method", {"threshold": 0.5}),
            ("no threshold", {"method": "iou"}),
            ("no onset tolerance", {"method": "onset_offset", "offset_tolerance_s": 1}),
            ("no offset tolerance", {"method": "onset_offset", "onset_tolerance_s": 1}),
            ("the key of the other method", {"method": "onset_offset", "threshold": 1}),
        ]:
            with self.subTest(label):
                with self.assertRaises(KeyError):
                    run(self.NAME, **self.case(match=match))

    def test_malformed_settings(self):
        for key, values in [
            ("score_threshold", [None, "0.5", True, math.nan, math.inf, [0.5]]),
            ("confidence_level", [None, "0.95", True, 0, 1, 95, -0.5, math.nan]),
            ("minimum_precision", ["0.5", True, 0, -0.1, 1.01, 80, math.nan, [0.5]]),
            ("minimum_recall", ["0.5", False, 0, -0.1, 1.01, 80, math.inf, {}]),
        ]:
            for value in values:
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        run(self.NAME, **self.case(**{key: value}))
        # A minimum of the wrong kind is malformed even when no label exists.
        with self.assertRaises(ValueError):
            self.evaluate([], [], minimum_precision=2, minimum_recall=0.5)

    def test_missing_keys(self):
        required = "reference detections match score_threshold confidence_level"
        for key in required.split():
            with self.subTest(key=key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def test_command_reports_malformed_input(self):
        # By construction: the first and only detection ends before it starts.
        data = self.case(detections=[self.event(3, 2, score=0.9)])
        self.assert_command_rejects(data, "detections 1: start_s must be below end_s")


def logistic(t):
    """Return 1 / (1 + exp(-t)), written here without the helper."""
    return 1 / (1 + math.exp(-t))


def two_score_fit(low, high):
    """Return intercept, slope and its standard error for two score values.

    Each argument is (score, correct, incorrect). With two score values the
    two score equations, sum(y - p) = 0 and sum(x * (y - p)) = 0, hold only
    when the residuals sum to zero at each score, so the fitted probability
    at a score is the share of correct detections there. The line through
    the two logits is the fit. The variance of a logit is 1 / (n * p * (1 - p)),
    which is the inverse of the information that the n detections of one
    score carry, and the slope is the difference of two independent logits
    divided by the difference of the scores.
    """
    (x1, right1, wrong1), (x2, right2, wrong2) = low, high
    logit1, logit2 = math.log(right1 / wrong1), math.log(right2 / wrong2)
    slope = (logit2 - logit1) / (x2 - x1)
    weights = [r * w / (r + w) for r, w in ((right1, wrong1), (right2, wrong2))]
    error = math.sqrt(1 / weights[0] + 1 / weights[1]) / abs(x2 - x1)
    return logit1 - slope * x1, slope, error


def decimal_fit(rows):
    """Return intercept, slope and its standard error from arithmetic of 50 digits.

    Written here without the helper: plain Newton steps from zero on the
    scores as supplied, with no centring and no halving, until a step changes
    neither coefficient by 1e-40. The standard error is the square root of the
    slope's entry of the inverse of the information matrix.
    """
    with decimal.localcontext() as context:
        context.prec = 50
        points = [(Decimal(str(x)), y) for x, y in rows]
        a = b = Decimal(0)
        for _ in range(60):
            g0 = g1 = h00 = h01 = h11 = Decimal(0)
            for x, y in points:
                p = 1 / (1 + (-(a + b * x)).exp())
                g0, g1 = g0 + y - p, g1 + x * (y - p)
                w = p * (1 - p)
                h00, h01, h11 = h00 + w, h01 + w * x, h11 + w * x * x
            det = h00 * h11 - h01 * h01
            da, db = (h11 * g0 - h01 * g1) / det, (h00 * g1 - h01 * g0) / det
            a, b = a + da, b + db
            if max(abs(da), abs(db)) < Decimal("1e-40"):
                # The sums are those of the step before, 1e-40 away.
                return tuple(float(round(v, 9)) for v in (a, b, (h00 / det).sqrt()))
    raise AssertionError("the reference fit did not converge")


class ScoreThresholdCalibrationTests(InputCheckTests):
    """A score threshold from a logistic regression of correctness on the score."""

    NAME = "score-threshold-calibration"
    OUTPUT_KEYS = (
        "outcome reasons model species scale target_probability counts score_range "
        "intercept slope slope_standard_error threshold_score "
        "target_met_at_lowest_score"
    ).split()
    FIT_KEYS = "intercept slope slope_standard_error".split()
    MODEL = {
        "name": "BirdNET-Analyzer",
        "version": "2.4.0 with the BirdNET 2.4 model",
        "settings": {"sensitivity": 1.0, "overlap_s": 0.0, "min_conf": 0.01},
    }
    # The complete and the quasi-complete separation of the page of UCLA that
    # references/sources.md cites: the values of X1 where Y is 0 and where Y is 1.
    PUBLISHED_COMPLETE = ([1, 2, 3, 3], [5, 6, 10, 11])
    PUBLISHED_QUASI = ([1, 2, 3, 3], [3, 4, 5, 6, 10, 11])

    @staticmethod
    def rows(*groups):
        """Return validated rows from (score, correct, incorrect) groups."""
        rows = []
        for score, right, wrong in groups:
            rows += [[score, 1]] * right + [[score, 0]] * wrong
        return rows

    @staticmethod
    def labelled(wrong, right):
        """Return validated rows from the scores of each outcome."""
        return [[x, 0] for x in wrong] + [[x, 1] for x in right]

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "model": self.MODEL,
            "species": "Parus major",
            "scale": "logit",
            # One of four is correct at the score 0 and nine of ten at 3.
            "validated": [[0.0, 0], [0.0, 1], [0.0, 0], [0.0, 0]]
            + [[3.0, 1]] * 3
            + [[3.0, 0]]
            + [[3.0, 1]] * 6,
            "target_probability": 0.75,
        }
        data.update(changes)
        return data

    def calibrate(self, validated, target=0.5, **changes):
        """Run the helper on validated rows and check the form of the output."""
        data = self.case(validated=validated, target_probability=target, **changes)
        output = run(self.NAME, **data)
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertEqual(list(output["counts"]), ["correct", "incorrect"])
        self.assertEqual(len(output["score_range"]), 2)
        # A fit comes whole or not at all, and a threshold only with a fit.
        missing = [output[key] is None for key in self.FIT_KEYS]
        self.assertIn(missing, ([True] * 3, [False] * 3))
        if output["threshold_score"] is None:
            self.assertIsNone(output["target_met_at_lowest_score"])
            self.assertNotEqual(output["outcome"], "pass")
        else:
            self.assertIs(type(output["target_met_at_lowest_score"]), bool)
            self.assertEqual(output["outcome"], "pass")
            self.assertEqual(missing, [False] * 3)
        return output

    def assert_fit(self, output, intercept, slope, error, delta=1e-9):
        """Compare the fit, which the helper rounds to nine decimals."""
        for key, want in zip(self.FIT_KEYS, (intercept, slope, error)):
            self.assertAlmostEqual(output[key], want, delta=delta, msg=key)

    def test_worked_example(self):
        # By hand. One of 4 detections is correct at the score 0 and 9 of 10
        # at the score 3. With two score values the fit passes through the
        # share correct at each (see two_score_fit), so
        #     intercept + slope * 0 = ln((1/4) / (3/4)) = -ln 3
        #     intercept + slope * 3 = ln((9/10) / (1/10)) = ln 9 = 2 ln 3
        # which gives intercept = -ln 3 and slope = ln 3.
        # The target 0.75 has the logit ln 3, so the threshold is
        #     (ln 3 - (-ln 3)) / ln 3 = 2,
        # inside the validated scores 0 to 3.
        # Standard error of the slope, from the information matrix with the
        # weights p * (1 - p): 4 * 3/16 = 3/4 at the score 0 and
        # 10 * 9/100 = 9/10 at the score 3. Its entries are the sums of w,
        # w * x and w * x^2: 33/20, 27/10 and 81/10. The determinant is
        # 33/20 * 81/10 - (27/10)^2 = 2673/200 - 1458/200 = 243/40, and the
        # variance of the slope is (33/20) / (243/40) = 22/81.
        # The helper rounds the three numbers of the fit and the threshold to
        # nine decimals: ln 3 = 1.0986122886681..., and the square root of
        # 22/81 is 0.5211573066470...
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        want = {
            "outcome": "pass",
            "reasons": [],
            "model": self.MODEL,
            "species": "Parus major",
            "scale": "logit",
            "target_probability": 0.75,
            "counts": {"correct": 10, "incorrect": 4},
            "score_range": [0.0, 3.0],
            "intercept": -1.098612289,
            "slope": 1.098612289,
            "slope_standard_error": 0.521157307,
            "threshold_score": 2.0,
            "target_met_at_lowest_score": False,
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        for key in self.FIT_KEYS + ["threshold_score"]:
            self.assertIsInstance(output[key], float, key)
        # The rounded numbers are those of the derivation.
        self.assertEqual(want["slope"], round(math.log(3), 9))
        self.assertEqual(want["intercept"], round(-math.log(3), 9))
        self.assertEqual(want["slope_standard_error"], round(math.sqrt(22) / 9, 9))
        # The same numbers a second way, to check the derivation above.
        self.assert_fit(output, *two_score_fit((0, 1, 3), (3, 9, 1)))
        # The committed output was written from the same derivation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), want)

    def test_two_scores_have_a_closed_form(self):
        # By hand, the instance with 1 of 4 correct at the score 1 and 3 of 4
        # at the score 3: the logits are -ln 3 and ln 3, so the slope is
        # 2 ln 3 / 2 = ln 3 and the intercept -ln 3 - ln 3 * 1 = -2 ln 3. The
        # target 0.5 has the logit 0: threshold 2 ln 3 / ln 3 = 2. Each score
        # has the weight 4 * 3/16 = 3/4, so the variance of the slope is
        # (4/3 + 4/3) / 2^2 = 2/3.
        output = self.calibrate(self.rows((1, 1, 3), (3, 3, 1)), target=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assert_fit(output, -2 * math.log(3), math.log(3), math.sqrt(2 / 3))
        self.assertEqual(output["threshold_score"], 2.0)
        self.assertIs(output["target_met_at_lowest_score"], False)
        self.assertEqual(output["counts"], {"correct": 4, "incorrect": 4})
        self.assertEqual(output["score_range"], [1.0, 3.0])
        # Independent calculation: two_score_fit, for other counts, for
        # confidence scores, for negative scores and for scores far from zero.
        for scale, low, high in [
            ("logit", (-2.5, 2, 7), (4.5, 11, 2)),
            ("logit", (1000.25, 3, 5), (1001.75, 6, 1)),
            ("logit", (-0.001, 1, 1), (0.001, 5, 2)),
            ("confidence", (0.2, 2, 9), (0.9, 12, 1)),
            ("confidence", (0.0, 1, 6), (1.0, 30, 1)),
            # The higher score has the smaller share correct: a negative slope.
            ("logit", (1, 5, 2), (2, 3, 6)),
        ]:
            with self.subTest(low=low, high=high):
                output = self.calibrate(self.rows(low, high), scale=scale)
                intercept, slope, error = two_score_fit(low, high)
                # A slope of some hundreds loses digits that 1e-9 would ask for.
                self.assert_fit(output, intercept, slope, error, delta=1e-6)
                self.assertEqual(
                    output["counts"],
                    {"correct": low[1] + high[1], "incorrect": low[2] + high[2]},
                )
                self.assertEqual(output["score_range"], [low[0], high[0]])

    def test_fit_is_right_at_the_nine_decimals_reported(self):
        # Independent calculation: decimal_fit, the same Newton steps in
        # arithmetic of 50 digits. On each of these tables a float step near
        # the maximum lowers the log-likelihood by rounding alone. A fit that
        # stops on the halved step is wrong in the ninth decimal of the slope.
        for wrong, right in [
            (
                [-3.9, -4.46, -1.7, -4.98, -1.2, -1.43, -4.0, -4.61, -4.1, -3.3]
                + [-1.75, -3.4, -0.38, -1.2, -3.7, 1.1],
                [1.0, 2.47, 2.545, 0.25, 3.7, 4.9, 2.067, 1.09, 1.311, 3.98, 2.4],
            ),
            (
                [-4.37, -3.778, -3.1, 1.764, -4.1],
                [3.75, -0.7, 4.779, 0.34, 1.362, -1.242, 4.213, -2.5, 3.53, 1.9]
                + [-4.03, 0.8, -0.501, 0.493, 1.5, 0.7, 2.228, -1.4, 3.0, 3.929, 1.085],
            ),
            (
                [0.617, 0.27, 0.293, 0.0447, 0.2625],
                [0.77, 0.73, 0.5845, 0.78, 0.34, 0.66, 0.41, 0.57, 0.97, 0.7741]
                + [0.73, 0.414, 0.76],
            ),
            # The correct detections have the lower mean score: a negative slope.
            ([0.848, 0.9115, 0.5765, 0.0395], [0.6463, 0.5238]),
        ]:
            with self.subTest(wrong=wrong):
                rows = self.labelled(wrong, right)
                output = self.calibrate(rows)
                want = decimal_fit(rows)
                self.assertEqual([output[key] for key in self.FIT_KEYS], list(want))
        # The reference itself, by hand: the worked example has the fit
        # -ln 3, ln 3 and the square root of 22/81 (see test_worked_example).
        want = (-math.log(3), math.log(3), math.sqrt(22) / 9)
        self.assertEqual(
            decimal_fit(self.case()["validated"]), tuple(round(v, 9) for v in want)
        )

    def test_score_equations_hold_for_more_than_two_scores(self):
        # Property: at the maximum of the likelihood the residuals y - p, and
        # the residuals times the score, each sum to zero. The likelihood is
        # concave, so a fit that meets both equations is the fit.
        # Independent calculation: the standard error from the information
        # matrix of the scores as supplied, where the helper centres them, and
        # the sign of the slope from the mean scores of the two outcomes.
        rng = random.Random(11)
        fitted = positive = 0
        for number in range(60):
            scores = [rng.choice([-1.5, -0.5, 0.25, 1.0, 2.5, 4.0]) for _ in range(20)]
            rows = [[x, int(rng.random() < logistic(0.8 * x - 0.5))] for x in scores]
            target = rng.choice([0.3, 0.5, 0.7, 0.9])
            output = self.calibrate(rows, target=target)
            if output["intercept"] is None:
                continue
            fitted += 1
            with self.subTest(number):
                intercept, slope = output["intercept"], output["slope"]
                ps = [logistic(intercept + slope * x) for x, _ in rows]
                residuals = [y - p for (_, y), p in zip(rows, ps)]
                # The coefficients are rounded to nine decimals, so the sums
                # over 20 detections are zero to about seven.
                self.assertAlmostEqual(sum(residuals), 0, delta=1e-6)
                self.assertAlmostEqual(
                    sum(x * r for (x, _), r in zip(rows, residuals)), 0, delta=1e-6
                )
                sums = [
                    sum(p * (1 - p) * x**k for (x, _), p in zip(rows, ps))
                    for k in (0, 1, 2)
                ]
                variance = sums[0] / (sums[0] * sums[2] - sums[1] ** 2)
                self.assertAlmostEqual(
                    output["slope_standard_error"], math.sqrt(variance), delta=1e-7
                )
                right = [Fraction(str(x)) for x, y in rows if y]
                wrong = [Fraction(str(x)) for x, y in rows if not y]
                gap = sum(right) / len(right) - sum(wrong) / len(wrong)
                self.assertEqual(slope > 0, gap > 0)
                low, high = min(scores), max(scores)
                self.assertEqual(output["score_range"], [low, high])
                if gap <= 0:
                    self.assert_outcome(output, "finding", "at or below zero")
                    continue
                positive += 1
                # The fitted probability at the lowest and at the highest
                # validated score decides which of the three cases holds.
                bottom, top = (logistic(intercept + slope * x) for x in (low, high))
                threshold = output["threshold_score"]
                if target > top:
                    self.assert_outcome(output, "finding", "not reached")
                    self.assertIsNone(threshold)
                elif target < bottom:
                    self.assert_outcome(output, "pass")
                    self.assertEqual(threshold, low)
                    self.assertIs(output["target_met_at_lowest_score"], True)
                else:
                    self.assert_outcome(output, "pass")
                    self.assertTrue(low <= threshold <= high, threshold)
                    self.assertIs(output["target_met_at_lowest_score"], False)
                    # At the threshold the fitted probability is the target.
                    self.assertAlmostEqual(
                        logistic(intercept + slope * threshold), target, delta=1e-7
                    )
        # Most of the 60 tables overlap, and most slopes are positive.
        self.assertGreater(fitted, 40)
        self.assertGreater(positive, 30)

    def test_a_change_of_score_units_moves_the_threshold_with_it(self):
        # Property: with every score replaced by 2 * score + 5 the fitted
        # probabilities are the same, so the slope and its standard error
        # halve and the threshold becomes 2 * threshold + 5.
        wrong, right = [0.5, 1.0, 1.5, 2.5, 3.0], [1.25, 2.0, 2.75, 3.5, 4.0, 4.5]
        rows = self.labelled(wrong, right)
        moved = [[2 * x + 5, y] for x, y in rows]
        for target in (0.4, 0.6, 0.8):
            with self.subTest(target=target):
                first = self.calibrate(rows, target=target)
                second = self.calibrate(moved, target=target)
                self.assert_outcome(first, "pass")
                self.assert_outcome(second, "pass")
                # Each number is rounded to nine decimals in both runs.
                self.assertAlmostEqual(second["slope"], first["slope"] / 2, delta=1e-8)
                self.assertAlmostEqual(
                    second["slope_standard_error"],
                    first["slope_standard_error"] / 2,
                    delta=1e-8,
                )
                self.assertAlmostEqual(
                    second["intercept"],
                    first["intercept"] - 5 * first["slope"] / 2,
                    delta=1e-8,
                )
                want = 2 * first["threshold_score"] + 5
                self.assertAlmostEqual(second["threshold_score"], want, delta=1e-8)
        # The order of the rows does not matter either.
        first = self.calibrate(rows, target=0.6)
        second = self.calibrate(rows[::-1], target=0.6)
        self.assert_fit(second, *(first[key] for key in self.FIT_KEYS))

    def test_pass_with_a_threshold_inside_the_range(self):
        # By hand, from the fit of test_two_scores_have_a_closed_form,
        # logit(p) = -2 ln 3 + ln 3 * score: the threshold for the target p
        # is (ln(p / (1 - p)) + 2 ln 3) / ln 3 = 2 + ln(p / (1 - p)) / ln 3.
        # The fitted probability is 1/4 at the score 1 and 3/4 at the score
        # 3, so each target between them has its threshold between 1 and 3.
        rows = self.rows((1, 1, 3), (3, 3, 1))
        for target in (0.26, 0.3, 0.5, 0.6, 0.7, 0.74):
            with self.subTest(target=target):
                output = self.calibrate(rows, target=target)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                want = 2 + math.log(target / (1 - target)) / math.log(3)
                self.assertTrue(1 < want < 3, want)
                self.assertAlmostEqual(output["threshold_score"], want, delta=1e-8)
                self.assertIs(output["target_met_at_lowest_score"], False)
                self.assertEqual(output["target_probability"], target)

    def test_target_equal_to_the_probability_at_the_highest_score(self):
        # By hand: with two score values the fitted probability at the higher
        # score is the share correct there (see two_score_fit). A target equal
        # to that share is reached at exactly that score, which is validated:
        # a pass with the highest score as the threshold. In floating point
        # the line gives that score with a rounding remainder on either side,
        # and the helper compares at nine decimals.
        for scale, low, high in [
            ("logit", (1, 1, 3), (3, 3, 1)),
            ("logit", (0, 1, 3), (3, 9, 1)),
            ("confidence", (0.25, 1, 3), (0.75, 3, 1)),
            ("logit", (-2.5, 2, 7), (4.5, 11, 2)),
            ("confidence", (0.2, 2, 9), (0.9, 12, 1)),
            ("logit", (1000.25, 3, 5), (1001.75, 6, 1)),
        ]:
            with self.subTest(low=low, high=high):
                target = high[1] / (high[1] + high[2])
                output = self.calibrate(self.rows(low, high), target, scale=scale)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["threshold_score"], high[0])
                self.assertIs(output["target_met_at_lowest_score"], False)
        # By hand, for the first of them, logit(p) = -2 ln 3 + ln 3 * score with
        # the probability 3/4 at the score 3: the logit of p rises by
        # 1 / (p * (1 - p)) = 16/3 for each unit of p, so a target of 3/4 + e
        # is reached (16/3) * e / ln 3 = 4.85 * e above the score 3. With
        # e = 1e-11 that is 4.9e-11, nothing at nine decimals: a pass at 3.
        # With e = 1e-7 it is 4.9e-7: not reached.
        rows = self.rows((1, 1, 3), (3, 3, 1))
        output = self.calibrate(rows, target=0.75 + 1e-11)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 3.0)
        output = self.calibrate(rows, target=0.75 + 1e-7)
        self.assert_outcome(output, "finding", "not reached within")
        self.assertIsNone(output["threshold_score"])
        # A threshold is never above the highest validated score, also not by
        # rounding. By hand: with the highest score at 3.0000000003 the slope
        # is ln 3 to nine digits, and a target of 3/4 + 8e-11 is reached
        # 4.85 * 8e-11 = 3.9e-10 above it, at 3.00000000069. That is nothing at
        # nine decimals, so the target counts as reached at the highest score,
        # which is reported as 3.0. The score of the line itself would be
        # reported as 3.000000001, above every validated score.
        top = 3.0000000003
        output = self.calibrate(self.rows((1, 1, 3), (top, 3, 1)), 0.75 + 8e-11)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 3.0)
        self.assertLessEqual(output["threshold_score"], output["score_range"][1])

    def test_target_already_met_at_the_lowest_score(self):
        # By hand: the same fit gives the probability 1/4 at the lowest
        # validated score, 1. A target of 0.2 or 0.1 is met there already.
        # The line would reach it at 2 + ln(0.2 / 0.8) / ln 3 = 0.738, below
        # every validated score, and the helper does not extrapolate. A target
        # of 0.25 is met there too: the fitted probability equals it.
        rows = self.rows((1, 1, 3), (3, 3, 1))
        for target in (0.25, 0.2, 0.1, 0.001):
            with self.subTest(target=target):
                output = self.calibrate(rows, target=target)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["threshold_score"], 1.0)
                self.assertIs(output["target_met_at_lowest_score"], True)
                self.assertEqual(output["score_range"], [1.0, 3.0])
        # By hand: the logit of p rises by 1 / (p * (1 - p)) = 16/3 for each
        # unit of p at p = 1/4, so a target of 1/4 + 1e-7 is reached
        # (16/3) * 1e-7 / ln 3 = 4.85e-7 above the score 1. That is a
        # threshold of its own, and the target is not met at the lowest score.
        output = self.calibrate(rows, target=0.25 + 1e-7)
        self.assert_outcome(output, "pass")
        want = 1 + 16 / 3 * 1e-7 / math.log(3)
        self.assertAlmostEqual(output["threshold_score"], want, delta=2e-9)
        self.assertIs(output["target_met_at_lowest_score"], False)

    def test_model_version_and_settings_are_echoed(self):
        model = {
            "name": "detector-x",
            "version": "0.9.1",
            "settings": {"sensitivity": 1.25, "overlap_s": 1.5, "species_list": None},
        }
        rows = self.rows((1, 1, 3), (3, 3, 1))
        output = self.calibrate(rows, model=model, species="Strix aluco")
        self.assertEqual(output["model"], model)
        self.assertEqual(list(output["model"]), ["name", "version", "settings"])
        self.assertEqual(output["species"], "Strix aluco")
        self.assertEqual(output["scale"], "logit")
        # A detector without settings has an empty object, and keys of the
        # model that the helper does not know are not echoed.
        output = run(
            self.NAME,
            **self.case(model={"name": "d", "version": "1", "settings": {}, "x": 1}),
        )
        self.assertEqual(output["model"], {"name": "d", "version": "1", "settings": {}})
        # The model, the species and the scale are echoed for every outcome.
        output = self.calibrate([[0.5, 1], [0.5, 1]], scale="confidence")
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["model"], self.MODEL)
        self.assertEqual(output["species"], "Parus major")
        self.assertEqual(output["scale"], "confidence")

    def test_the_scale_is_not_converted(self):
        # The fit uses the scores as supplied. The same numbers under either
        # name of the scale give the same fit, and only the echo differs.
        rows = self.rows((0.25, 1, 3), (0.75, 3, 1))
        as_logit = self.calibrate(rows, scale="logit")
        as_confidence = self.calibrate(rows, scale="confidence")
        self.assertEqual(as_logit.pop("scale"), "logit")
        self.assertEqual(as_confidence.pop("scale"), "confidence")
        self.assertEqual(as_logit, as_confidence)
        # By hand: the logits -ln 3 and ln 3 lie 0.5 score units apart, so the
        # slope is 2 ln 3 / 0.5 = 4 ln 3 and the intercept
        # -ln 3 - 4 ln 3 * 0.25 = -2 ln 3. Each score has the weight 3/4:
        # variance (4/3 + 4/3) / 0.5^2 = 32/3.
        self.assert_fit(
            as_confidence, -2 * math.log(3), 4 * math.log(3), math.sqrt(32 / 3)
        )
        # By hand: the default target 0.5 has the logit 0, which the fit reaches
        # at the score 2 ln 3 / (4 ln 3) = 0.5.
        self.assertEqual(as_confidence["threshold_score"], 0.5)

    def test_few_detections_are_not_refused(self):
        # No published minimum sample exists, so four detections that overlap
        # are fitted. The standard error shows how little they say: it is
        # larger than the slope.
        output = self.calibrate(self.labelled([1, 3], [2, 4]), target=0.5)
        self.assert_outcome(output, "pass")
        self.assertGreater(output["slope"], 0)
        self.assertGreater(output["slope_standard_error"], output["slope"])
        # Property: the table is symmetric about the score 2.5, so the fitted
        # probability there is 1/2, the share of correct detections.
        self.assertEqual(output["threshold_score"], 2.5)

    def test_finding_for_a_negative_slope(self):
        # By hand: 3 of 4 correct at the score 1 and 1 of 4 at the score 3,
        # the mirror image of the closed-form instance: logits ln 3 and
        # -ln 3, slope -ln 3, intercept ln 3 + ln 3 = 2 ln 3.
        output = self.calibrate(self.rows((1, 3, 1), (3, 1, 3)), target=0.5)
        self.assert_outcome(output, "finding", "slope -1.098612 is at or below zero")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertIn("does not predict correctness", output["reasons"][0])
        self.assert_fit(output, 2 * math.log(3), -math.log(3), math.sqrt(2 / 3))
        self.assertIsNone(output["threshold_score"])
        self.assertIsNone(output["target_met_at_lowest_score"])
        # No target gives a threshold, also not one that the falling line meets.
        for target in (0.1, 0.5, 0.9):
            output = self.calibrate(self.rows((1, 3, 1), (3, 1, 3)), target=target)
            self.assert_outcome(output, "finding", "at or below zero")
            self.assertIsNone(output["threshold_score"])

    def test_finding_for_a_slope_of_zero(self):
        # By hand: the same share correct at both scores, 1 of 2. Both logits
        # are 0, so the slope and the intercept are 0. Each score has the
        # weight 2 * 1/4 = 1/2: variance (2 + 2) / 2^2 = 1.
        output = self.calibrate(self.rows((1, 1, 1), (3, 1, 1)))
        self.assert_outcome(output, "finding", "slope 0.000000 is at or below zero")
        self.assertEqual(output["slope"], 0.0)
        self.assertEqual(math.copysign(1, output["slope"]), 1)
        self.assert_fit(output, 0.0, 0.0, 1.0)
        self.assertIsNone(output["threshold_score"])
        # By hand: the correct detections at 0.1 and 0.7 and the incorrect
        # ones at 0.4 and 0.4 have the same mean score, so the slope is zero
        # and the intercept is the logit of the share correct, 0. In binary
        # floating point the two sums differ, so the fitted slope is a
        # rounding remainder of either sign. It is 0 at the nine decimals
        # reported, and is reported and judged as that.
        self.assertNotEqual(0.1 + 0.7, 0.4 + 0.4)
        for scale in ("confidence", "logit"):
            output = self.calibrate(self.labelled([0.4, 0.4], [0.1, 0.7]), scale=scale)
            self.assert_outcome(output, "finding", "slope 0.000000 is at or below zero")
            self.assertEqual(output["slope"], 0.0)
            self.assertEqual(output["intercept"], 0.0)
            # A rounded -0.0 would be equal to 0.0 and be printed with its sign.
            self.assertEqual(math.copysign(1, output["intercept"]), 1)
            self.assertIsNone(output["threshold_score"])
        # By hand: with the scores 0 and 10^12 the closed-form instance has
        # the slope 2 ln 3 / 10^12 = 2.2e-12, which is 0 at the nine decimals
        # that the helper reports. A slope that is reported as 0 counts as 0.
        output = self.calibrate(self.rows((0, 1, 3), (1e12, 3, 1)))
        self.assert_outcome(output, "finding", "slope 0.000000 is at or below zero")
        self.assertEqual(output["slope"], 0.0)
        self.assertIsNone(output["threshold_score"])
        # A target below the share correct is not "met at the lowest score"
        # when the score says nothing: 3 of 4 are correct at either score.
        # By hand: both logits are ln 3, and each score has the weight
        # 4 * 3/16 = 3/4: variance (4/3 + 4/3) / 2^2 = 2/3.
        output = self.calibrate(self.rows((1, 3, 1), (3, 3, 1)), target=0.5)
        self.assert_outcome(output, "finding", "at or below zero")
        self.assert_fit(output, math.log(3), 0.0, math.sqrt(2 / 3))
        self.assertIsNone(output["threshold_score"])

    def test_finding_for_reversed_separation(self):
        # By construction: labelled() gives one row for each score listed, so
        # the counts are the lengths of the two lists.
        for label, wrong, right in [
            ("complete", [5, 6, 10, 11], [1, 2, 3, 3]),
            ("a shared score", [3, 4, 5, 6, 10, 11], [1, 2, 3, 3]),
            ("two detections", [2], [1]),
        ]:
            with self.subTest(label):
                output = self.calibrate(self.labelled(wrong, right))
                self.assert_outcome(
                    output,
                    "finding",
                    "every correct detection scores at or below every incorrect one",
                )
                self.assertEqual(len(output["reasons"]), 1)
                self.assertIn("does not predict correctness", output["reasons"][0])
                for key in self.FIT_KEYS + ["threshold_score"]:
                    self.assertIsNone(output[key], key)
                self.assertEqual(
                    output["counts"], {"correct": len(right), "incorrect": len(wrong)}
                )

    def test_finding_for_a_target_that_is_not_reached(self):
        # By hand: the closed-form instance has the fitted probability 3/4
        # at its highest validated score, 3. A target of 0.9 would need the
        # score 2 + ln 9 / ln 3 = 4, which no validated detection has.
        rows = self.rows((1, 1, 3), (3, 3, 1))
        output = self.calibrate(rows, target=0.9)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "target_probability 0.900000 is above the fitted probability "
                "0.750000 at the highest validated score 3.000000: "
                "not reached within the validated range"
            ],
        )
        self.assertIsNone(output["threshold_score"])
        self.assertIsNone(output["target_met_at_lowest_score"])
        # The fit itself is returned.
        self.assert_fit(output, -2 * math.log(3), math.log(3), math.sqrt(2 / 3))
        for target in (0.76, 0.8, 0.99, 0.999999):
            with self.subTest(target=target):
                output = self.calibrate(rows, target=target)
                self.assert_outcome(output, "finding", "not reached within")
                self.assertIsNone(output["threshold_score"])

    def test_undetermined_for_one_outcome_class(self):
        for label, rows, only in [
            ("all correct", [[1, 1], [2, 1], [3, 1]], "correct"),
            ("all incorrect", [[1, 0], [2, 0], [3, 0]], "incorrect"),
            ("one detection", [[1, 1]], "correct"),
        ]:
            with self.subTest(label):
                output = self.calibrate(rows)
                self.assert_outcome(
                    output, "undetermined", f"every validated detection is {only}"
                )
                for key in self.FIT_KEYS + ["threshold_score"]:
                    self.assertIsNone(output[key], key)
                # What can be computed is returned. By construction: every row
                # has the one outcome, and the scores run from 1 to the number
                # of rows.
                counts = {"correct": 0, "incorrect": 0, only: len(rows)}
                self.assertEqual(output["counts"], counts)
                self.assertEqual(output["score_range"], [1.0, float(len(rows))])
        # One detection is one outcome and one score: both reasons are given.
        output = self.calibrate([[1, 1]])
        self.assertEqual(len(output["reasons"]), 2)
        self.assert_outcome(output, "undetermined", "every validated score is 1.000000")

    def test_undetermined_for_identical_scores(self):
        # By construction: three correct and two incorrect detections, all with
        # the score 0.5.
        output = self.calibrate(self.rows((0.5, 3, 2)), scale="confidence")
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            ["every validated score is 0.500000: no fit with one score"],
        )
        self.assertEqual(output["counts"], {"correct": 3, "incorrect": 2})
        self.assertEqual(output["score_range"], [0.5, 0.5])
        for key in self.FIT_KEYS + ["threshold_score"]:
            self.assertIsNone(output[key], key)

    def test_undetermined_for_separation_in_the_expected_direction(self):
        # By construction: labelled() gives one row for each score listed, so
        # the counts are the lengths of the two lists.
        for label, (wrong, right) in [
            # Published examples: the UCLA page gives these two tables and
            # says of each that the maximum likelihood estimate does not exist.
            ("published, complete", self.PUBLISHED_COMPLETE),
            ("published, quasi-complete", self.PUBLISHED_QUASI),
            ("two detections", ([1], [2])),
            ("a gap of nearly nothing", ([0.1, 0.2], [0.2000001, 0.9])),
            ("only the shared score is mixed", ([2, 2], [2, 3])),
        ]:
            with self.subTest(label):
                output = self.calibrate(self.labelled(wrong, right), target=0.9)
                self.assert_outcome(
                    output,
                    "undetermined",
                    "every incorrect detection scores at or below every correct one",
                )
                self.assertEqual(len(output["reasons"]), 1)
                self.assertIn("no finite fit exists", output["reasons"][0])
                for key in self.FIT_KEYS + ["threshold_score"]:
                    self.assertIsNone(output[key], key)
                self.assertEqual(
                    output["counts"], {"correct": len(right), "incorrect": len(wrong)}
                )
        # One incorrect detection above the lowest correct one ends the
        # separation, and the table has a fit.
        wrong, right = self.PUBLISHED_QUASI
        output = self.calibrate(self.labelled(wrong + [4.5], right), target=0.5)
        self.assert_outcome(output, "pass")
        self.assertGreater(output["slope"], 0)

    def test_identical_scores_give_one_reason(self):
        # Precedence does not apply to this skill. Each undetermined case is
        # a table without a fit, and a finding other than reversed separation
        # needs a fit. Reversed separation and separation in the expected
        # direction hold together only when all scores are identical, which
        # is reported as that and nothing else.
        output = self.calibrate([[2, 0], [2, 1]])
        self.assert_outcome(output, "undetermined", "every validated score is 2.000000")
        self.assertEqual(len(output["reasons"]), 1)

    def test_undetermined_when_the_fit_does_not_converge(self):
        # By construction: each table has both outcomes at more than one score
        # and is not separated, so it goes to the fit. The fit needs the sum of
        # the scores and the sum of their squares, and here one of them is
        # beyond the largest float, about 1.8e308: the squares of 1e200 and of
        # 2e154 are 1e400 and 4e308, and the four scores of the last table add
        # up to 5e308. No fit, and no error either: a score may be any finite
        # number.
        reason = "the fit did not converge, so no threshold can be given"
        for label, rows in [
            (
                "squares beyond a float",
                [[1e200, 1], [-1e200, 0], [0, 1], [5, 0], [1e200, 0], [-1e200, 1]],
            ),
            ("two scores", [[0, 0], [1e200, 1], [1e200, 0], [0, 1], [1e200, 1]]),
            ("a square just beyond a float", [[4e154, 1], [0, 0], [4e154, 0], [0, 1]]),
            ("a sum beyond a float", self.rows((1e308, 1, 1), (1.5e308, 1, 1))),
        ]:
            with self.subTest(label):
                output = self.calibrate(rows)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [reason])
                for key in self.FIT_KEYS + ["threshold_score"]:
                    self.assertIsNone(output[key], key)
                correct = sum(y for _, y in rows)
                self.assertEqual(
                    output["counts"],
                    {"correct": correct, "incorrect": len(rows) - correct},
                )
        # By hand, with two_score_fit: 2 of 3 are correct at the score -3e-162
        # and 1 of 3 at 2e-161, so each score has the weight 3 * 2/9 = 2/3 and
        # the variance of the slope is (3/2 + 3/2) / (2.3e-161)^2 = 5.7e321,
        # beyond a float. The helper has no finite number to report: no fit.
        rows = self.rows((-3e-162, 2, 1), (2e-161, 1, 2))
        self.assertGreater(Fraction(3) / Fraction("2.3e-161") ** 2, Fraction(2) ** 1024)
        output = self.calibrate(rows)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [reason])
        self.assertIsNone(output["slope"])
        # The command prints that outcome and does not fail.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            data = self.case(validated=[[1e200, 1], [0, 0], [1e200, 0], [0, 1]])
            path.write_text(json.dumps(data), encoding="utf-8")
            done = command(self.NAME, str(path))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(json.loads(done.stdout)["reasons"], [reason])

    def test_malformed_validated(self):
        good = self.rows((1, 1, 3), (3, 3, 1))
        for label, validated in [
            ("an empty list", []),
            ("null", None),
            ("an object", {"1.0": 1}),
            ("text", "1.0,1"),
            ("a row that is not a list", good + [{"score": 1, "outcome": 1}]),
            ("a row of one", good + [[1.0]]),
            ("a row of three", good + [[1.0, 1, 0]]),
            ("an outcome of 2", good + [[1.0, 2]]),
            ("an outcome of -1", good + [[1.0, -1]]),
            ("an outcome of 0.5", good + [[1.0, 0.5]]),
            ("an outcome written as 1.0", good + [[1.0, 1.0]]),
            ("an outcome that is a boolean", good + [[1.0, True]]),
            ("an outcome that is text", good + [[1.0, "1"]]),
            ("an outcome that is null", good + [[1.0, None]]),
            ("a score that is text", good + [["0.9", 1]]),
            ("a score that is null", good + [[None, 1]]),
            ("a score that is a boolean", good + [[True, 1]]),
            ("a score that is not a number", good + [[math.nan, 1]]),
            ("an infinite score", good + [[math.inf, 1]]),
            ("an integer beyond a float", good + [[10**400, 1]]),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(validated=validated))
        # The error names the row. By construction: good has 4 + 4 = 8 rows, so
        # the row added to it is the ninth.
        with self.assertRaisesRegex(ValueError, "validated 9: outcome must be 0 or 1"):
            run(self.NAME, **self.case(validated=good + [[1.0, 2]]))
        # A confidence score lies from 0 to 1. A logit score may be any number.
        for score in (1.5, -0.1, 12):
            with self.subTest(score=score):
                rows = good + [[score, 1]]
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(validated=rows, scale="confidence"))
                self.calibrate(rows, scale="logit")
        self.calibrate([[0, 0], [0, 1], [1, 1], [1, 0], [1, 1]], scale="confidence")

    def test_settings_that_json_cannot_hold(self):
        # The settings are echoed, so a value that is not JSON would make the
        # output something that is not JSON. json.loads reads NaN and Infinity
        # from a file, so the command meets them as well.
        full = self.MODEL
        for label, settings in [
            ("not a number", {"sensitivity": math.nan}),
            ("infinite", {"sensitivity": math.inf}),
            ("minus infinite", {"overlap_s": -math.inf}),
            ("not a number in a list", {"bands": [[150, math.nan]]}),
            ("not a number in an object", {"filter": {"low_hz": math.nan}}),
        ]:
            with self.subTest(label):
                data = self.case(model={**full, "settings": settings})
                with self.assertRaisesRegex(ValueError, "^model.settings must hold"):
                    run(self.NAME, **data)
                self.assert_command_rejects(data, "model.settings must hold JSON")
        # Only a caller of analyze can supply a value of no JSON type.
        with self.assertRaisesRegex(ValueError, "^model.settings must hold"):
            run(self.NAME, **self.case(model={**full, "settings": {"x": {1, 2}}}))
        # Every JSON type is accepted and comes back as it was given.
        settings = {"a": None, "b": True, "c": [1, 2.5, "x"], "d": {"e": 1e300}}
        output = run(self.NAME, **self.case(model={**full, "settings": settings}))
        self.assertEqual(output["model"]["settings"], settings)
        json.dumps(output, allow_nan=False)

    def test_malformed_target(self):
        for target in (0, 1, -0.1, 1.5, 90, None, "0.9", True, math.nan, [0.9]):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(target_probability=target))

    def test_malformed_model_species_and_scale(self):
        full = self.MODEL
        for label, changes in [
            ("a model version that is null", {"model": {**full, "version": None}}),
            ("a blank model version", {"model": {**full, "version": "  "}}),
            ("a model version as a number", {"model": {**full, "version": 2.4}}),
            ("a blank model name", {"model": {**full, "name": ""}}),
            ("settings that are null", {"model": {**full, "settings": None}}),
            ("settings that are a list", {"model": {**full, "settings": []}}),
            ("settings that are text", {"model": {**full, "settings": "default"}}),
            ("a model that is text", {"model": "BirdNET 2.4"}),
            ("a model that is null", {"model": None}),
            ("a species that is null", {"species": None}),
            ("a blank species", {"species": " "}),
            ("a species that is a list", {"species": ["Parus major"]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))
        # The scores here lie from 0 to 1, so that only the name of the scale
        # is wrong.
        rows = self.rows((0.25, 1, 3), (0.75, 3, 1))
        for scale in ("probability", "Logit", "LOGIT", " logit", "", None, ["logit"]):
            with self.subTest(scale=scale):
                with self.assertRaisesRegex(ValueError, "^scale must be logit or"):
                    run(self.NAME, **self.case(validated=rows, scale=scale))
        for key in ("name", "version", "settings"):
            with self.subTest(missing=key):
                model = dict(full)
                del model[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **self.case(model=model))

    def test_missing_keys(self):
        for key in "model species scale validated target_probability".split():
            with self.subTest(key=key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def test_command_reports_malformed_input(self):
        # By construction: the outcome of the second row is 2.
        data = self.case(validated=[[0.5, 1], [0.7, 2]])
        self.assert_command_rejects(data, "validated 2: outcome must be 0 or 1")


class ModelInputContractCheckTests(InputCheckTests):
    """The declared inputs of an audio model against its registry entry."""

    NAME = "model-input-contract-check"
    OUTPUT_KEYS = (
        "outcome reasons model mismatches skipped licenses mixed_checkpoints "
        "resampling_note"
    ).split()
    RATE = "model_input_sample_rate_hz"
    FIELDS = [RATE, "window_s", "channels", "embedding_size", "label_scheme"]
    LICENSES = ["code", "weights", "training_data"]
    # Registry values that stand for a value the pages do not give.
    NOT_STATED, VARIABLE = "not stated", "variable"
    CONFLICT = "primary sources conflict"
    PAGE = "https://example.org/invented-frog-net/1.2"
    MODEL = {"name": "Invented Frog Net", "version": "1.2"}
    # What the invented registry entry states. Every test but the schema test
    # passes a registry, so no expected value depends on the shipped one.
    STATED = {
        RATE: 22050,
        "window_s": 3.0,
        "channels": 1,
        "embedding_size": 256,
        "label_scheme": "Invented Frog List 2024",
    }
    TERMS = {
        "code": ("MIT", "https://example.org/invented-frog-net/code"),
        "weights": ("not stated", PAGE),
        "training_data": ("CC-BY-4.0", "https://example.org/invented-frog-net/data"),
    }
    # A declared value that differs from the stated one, for each field.
    OTHER = {
        RATE: 24000,
        "window_s": 2.0,
        "channels": 2,
        "embedding_size": 512,
        "label_scheme": "invented frog list 2021",
    }

    @staticmethod
    def cell(value, source=PAGE):
        return {"value": value, "source": source, "checked": "2026-01-31"}

    def entry(self, version="1.2", **values):
        """Return an invented registry entry; a keyword replaces a value."""
        contract = {key: self.cell(value) for key, value in self.STATED.items()}
        licenses = {key: self.cell(*pair) for key, pair in self.TERMS.items()}
        for key, value in values.items():
            (contract if key in contract else licenses)[key]["value"] = value
        return {
            "name": "Invented Frog Net",
            "version": version,
            "contract": contract,
            "licenses": licenses,
        }

    def registry(self, *entries, **values):
        entries = list(entries or [self.entry(**values)])
        return {"checked": "2026-01-31", "models": entries}

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "model": dict(self.MODEL),
            "declared": {
                **self.STATED,
                "window_s": 2.0,
                "label_scheme": "invented frog list 2024",
            },
            "recording_sample_rate_hz": 44100,
            "checkpoint_versions": ["1.2"],
            "registry": self.registry(),
        }
        data.update(changes)
        return data

    def compare(self, declared=None, registry=None, **changes):
        """Run the helper on declared inputs and check the form of the output.

        Without arguments the declared inputs agree with the registry entry.
        A keyword with the name of a contract field replaces what is declared.
        """
        declared = dict(self.STATED if declared is None else declared)
        for field in self.FIELDS:
            if field in changes:
                declared[field] = changes.pop(field)
        data = {
            "model": dict(self.MODEL),
            "declared": declared,
            "registry": self.registry() if registry is None else registry,
        }
        data.update(changes)
        output = run(self.NAME, **data)
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertEqual(list(output["model"]), ["name", "version"])
        # A field is compared and agrees, is a mismatch, or is skipped.
        wrong = [mismatch["field"] for mismatch in output["mismatches"]]
        listed = wrong + output["skipped"]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertLessEqual(set(listed), set(self.FIELDS))
        for names in (wrong, output["skipped"]):
            self.assertEqual(names, sorted(names, key=self.FIELDS.index))
        keys = ["field", "declared", "registry", "source"]
        for mismatch in output["mismatches"]:
            self.assertEqual(list(mismatch), keys)
        found = bool(wrong or output["mixed_checkpoints"])
        self.assertEqual(output["outcome"] == "finding", found)
        self.assertEqual(output["outcome"] == "pass", not output["reasons"])
        if output["outcome"] == "pass":
            self.assertEqual(listed, [])
        if output["licenses"] is None:
            # Without an entry nothing is compared.
            self.assertEqual(output["skipped"], self.FIELDS)
        else:
            self.assertEqual(list(output["licenses"]), self.LICENSES)
        self.assertIn(output["mixed_checkpoints"], (None, False, True))
        return output

    def shipped(self):
        path = SKILLS / self.NAME / "references/model-registry.json"
        return json.loads(read_utf8(path))

    def test_worked_example(self):
        # By hand, field by field against the invented entry of the example:
        #     model_input_sample_rate_hz   22050 declared, 22050 stated: agrees
        #     window_s                     2.0 declared, 3.0 stated: a mismatch
        #     channels                     1 and 1: agrees
        #     embedding_size               256 and 256: agrees
        #     label_scheme                 differs in capitals only: agrees
        # One mismatch, so the outcome is a finding with one reason, and no
        # comparison was skipped. The one checkpoint version is not a mix.
        # The recordings have 44100 Hz and the model takes 22050 Hz, so the
        # note on resampling is given. The three licences are echoed as the
        # entry has them, and "not stated" for the weights changes nothing.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        want = {
            "outcome": "finding",
            "reasons": ["window_s: declared 2.0, the registry has 3.0"],
            "model": {"name": "Invented Frog Net", "version": "1.2"},
            "mismatches": [
                {
                    "field": "window_s",
                    "declared": 2.0,
                    "registry": 3.0,
                    "source": self.PAGE,
                }
            ],
            "skipped": [],
            "licenses": {
                "code": self.cell("MIT", "https://example.org/invented-frog-net/code"),
                "weights": self.cell("not stated"),
                "training_data": self.cell(
                    "CC-BY-4.0", "https://example.org/invented-frog-net/data"
                ),
            },
            "mixed_checkpoints": False,
            "resampling_note": (
                "recording_sample_rate_hz 44100 differs from the model input "
                "rate 22050: resample before the model, and check whether a "
                "wrapper already does"
            ),
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        # The committed output was written from the same derivation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), want)

    def test_shipped_registry_schema(self):
        registry = self.shipped()
        self.assertEqual(list(registry), ["checked", "about", "models"])
        self.assertTrue(registry["about"].strip())
        self.assertIsInstance(registry["models"], list)
        self.assertTrue(registry["models"])
        seen, dates = set(), []
        for entry in registry["models"]:
            name, version = entry["name"], entry["version"]
            with self.subTest(model=name, version=version):
                self.assertLessEqual(set(entry) - {"note"}, set(self.entry()))
                self.assertLessEqual(set(self.entry()), set(entry))
                for value in (name, version):
                    self.assertIsInstance(value, str)
                    self.assertEqual(value, value.strip())
                    self.assertTrue(value)
                # A full version holds a number; a family name alone does not.
                self.assertRegex(version, r"[0-9]")
                key = (name.casefold(), version.casefold())
                self.assertNotIn(key, seen)
                seen.add(key)
                self.assertEqual(list(entry["contract"]), self.FIELDS)
                self.assertEqual(list(entry["licenses"]), self.LICENSES)
            for group in ("contract", "licenses"):
                for field, cell in entry[group].items():
                    with self.subTest(model=name, version=version, field=field):
                        self.assert_registry_cell(group, field, cell)
                        dates.append(cell["checked"])
        # The date of the registry is the date of its latest reading.
        self.assertEqual(registry["checked"], max(dates))

    def assert_registry_cell(self, group, field, cell):
        self.assertLessEqual({"value", "source", "checked"}, set(cell))
        self.assertLessEqual(set(cell), {"value", "source", "checked", "note"})
        self.assertIsInstance(cell["source"], str)
        self.assertRegex(cell["source"], r"^https://[^\s/]+\.[^\s/]+/\S*$")
        checked = date.fromisoformat(cell["checked"])
        self.assertEqual(checked.isoformat(), cell["checked"])
        self.assertLessEqual(checked, date.today() + timedelta(days=1))
        value = cell["value"]
        absent = {self.NOT_STATED}
        if group == "licenses":
            absent.add(self.CONFLICT)
        elif field == "window_s":
            absent.add(self.VARIABLE)
        if isinstance(value, str) and value in absent:
            # What the page does say is in the note.
            self.assertTrue(cell.get("note", "").strip())
            if value == self.CONFLICT:
                # The note names the second page.
                self.assertIn("https://", cell["note"])
        elif field in (self.RATE, "window_s"):
            self.assertIn(type(value), (int, float))
            self.assertTrue(0 < value < math.inf)
        elif field in ("channels", "embedding_size"):
            self.assertIs(type(value), int)
            self.assertGreater(value, 0)
        else:
            self.assertIsInstance(value, str)
            self.assertTrue(value.strip())
            self.assertNotIn(value, (self.NOT_STATED, self.VARIABLE, self.CONFLICT))
        if "note" in cell:
            self.assertIsInstance(cell["note"], str)
            self.assertTrue(cell["note"].strip())

    def test_shipped_registry_is_read_when_none_is_supplied(self):
        # Property: an input that declares what an entry states has no
        # mismatch. It passes when the entry states all five fields, and is
        # undetermined for exactly the fields the entry does not state.
        for entry in self.shipped()["models"]:
            model = {"name": entry["name"], "version": entry["version"]}
            stated = {
                field: cell["value"]
                for field, cell in entry["contract"].items()
                if cell["value"] not in (self.NOT_STATED, self.VARIABLE)
            }
            missing = [field for field in self.FIELDS if field not in stated]
            for label, extra in [("absent", {}), ("null", {"registry": None})]:
                with self.subTest(model=model, registry=label):
                    output = run(self.NAME, model=model, declared=stated, **extra)
                    self.assertEqual(check_outcome(output), [])
                    self.assertEqual(output["mismatches"], [])
                    self.assertEqual(output["skipped"], missing)
                    self.assertEqual(len(output["reasons"]), len(missing))
                    self.assertEqual(
                        output["outcome"], "undetermined" if missing else "pass"
                    )
                    self.assertEqual(output["licenses"], entry["licenses"])
        # A model that no registry would hold is not found in the shipped one.
        output = run(self.NAME, model=dict(self.MODEL), declared={})
        self.assert_outcome(output, "undetermined", "is not in the registry")

    def test_skill_states_the_date_and_the_models_of_the_registry(self):
        text = " ".join(read_utf8(SKILLS / self.NAME / "SKILL.md").split())
        registry = self.shipped()
        self.assertIn(f"checked on {registry['checked']}", text)
        for entry in registry["models"]:
            self.assertIn(f"{entry['name']} {entry['version']}", text)

    def test_pass(self):
        output = self.compare()
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["mismatches"], [])
        self.assertEqual(output["skipped"], [])
        self.assertEqual(output["model"], self.MODEL)
        # The three keys that are not checks are null when they are left out.
        self.assertIsNone(output["mixed_checkpoints"])
        self.assertIsNone(output["resampling_note"])
        # A whole number written as a float is the same number.
        output = self.compare(**{self.RATE: 22050.0, "window_s": 3, "channels": 1})
        self.assert_outcome(output, "pass")
        # One checkpoint version, also when it is listed twice, is not a mix.
        for versions in (["1.2"], ["1.2", "1.2"], ["v1.2 ", "V1.2"], None):
            with self.subTest(versions=versions):
                output = self.compare(checkpoint_versions=versions)
                self.assert_outcome(output, "pass")
                self.assertIs(
                    output["mixed_checkpoints"], None if versions is None else False
                )

    def test_licences_are_echoed_and_never_compared(self):
        # The weights licence of the invented entry is "not stated", and the
        # comparison passes all the same.
        output = self.compare()
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["licenses"],
            {key: self.cell(*pair) for key, pair in self.TERMS.items()},
        )
        self.assertEqual(output["licenses"]["weights"]["value"], self.NOT_STATED)
        for key in self.LICENSES:
            for value in (self.NOT_STATED, self.CONFLICT, "CC-BY-NC-SA-4.0", "none"):
                with self.subTest(key=key, value=value):
                    output = self.compare(registry=self.registry(**{key: value}))
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["reasons"], [])
                    self.assertEqual(output["licenses"][key]["value"], value)
        # A note of the entry is echoed with its licence.
        entry = self.entry()
        entry["licenses"]["weights"]["note"] = "two pages disagree"
        output = self.compare(registry=self.registry(entry))
        self.assertEqual(output["licenses"]["weights"]["note"], "two pages disagree")
        # The licences are echoed when a comparison fails or is skipped too.
        output = self.compare(window_s=2.0, channels=None)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["licenses"]["code"], self.cell(*self.TERMS["code"]))

    def test_finding_for_each_kind_of_mismatch(self):
        # By hand: one declared value is changed, so one field differs.
        shown = {
            self.RATE: ("24000", "22050"),
            "window_s": ("2.0", "3.0"),
            "channels": ("2", "1"),
            "embedding_size": ("512", "256"),
            "label_scheme": ('"invented frog list 2021"', '"Invented Frog List 2024"'),
        }
        for field in self.FIELDS:
            with self.subTest(field=field):
                output = self.compare(**{field: self.OTHER[field]})
                self.assert_outcome(output, "finding")
                declared, stated = shown[field]
                self.assertEqual(
                    output["reasons"],
                    [f"{field}: declared {declared}, the registry has {stated}"],
                )
                self.assertEqual(
                    output["mismatches"],
                    [
                        {
                            "field": field,
                            "declared": self.OTHER[field],
                            "registry": self.STATED[field],
                            "source": self.PAGE,
                        }
                    ],
                )
                self.assertEqual(output["skipped"], [])
        # All five at once: five reasons, in the order of the fields.
        output = self.compare(declared=self.OTHER)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            [mismatch["field"] for mismatch in output["mismatches"]], self.FIELDS
        )
        self.assertEqual(len(output["reasons"]), 5)
        # A difference far below one sample is still a difference: the helper
        # has no tolerance of its own.
        output = self.compare(window_s=3.0000001)
        self.assert_outcome(output, "finding", "window_s: declared 3.0000001")
        # A whole number too large for a float is still a number. The helper
        # does no arithmetic on a declared value, so it is compared as it is.
        # By hand: 10**400 is not 256, and it is written as 1 and 400 zeros.
        output = self.compare(embedding_size=10**400)
        shown = "embedding_size: declared 1" + "0" * 400 + ", the registry has 256"
        self.assertEqual(output["reasons"], [shown])

    def test_text_is_compared_without_case_and_spacing(self):
        for scheme in (
            "invented frog list 2024",
            "INVENTED FROG LIST 2024",
            "  Invented  Frog\tList 2024 ",
        ):
            with self.subTest(scheme=scheme):
                self.assert_outcome(self.compare(label_scheme=scheme), "pass")
        for scheme in ("Invented Frog List 2025", "Invented-Frog-List-2024", "2024"):
            with self.subTest(scheme=scheme):
                output = self.compare(label_scheme=scheme)
                self.assert_outcome(output, "finding", "label_scheme: declared")

    def test_finding_for_mixed_checkpoints(self):
        # By hand: "1.2", "1.1", "1.2" are two distinct versions, named in the
        # order first met, and "2.4", "2.3", "2.2" are three.
        output = self.compare(checkpoint_versions=["1.2", "1.1", "1.2"])
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"], ['checkpoint_versions lists 2 versions: "1.2", "1.1"']
        )
        self.assertIs(output["mixed_checkpoints"], True)
        # Nothing else is wrong: the declared inputs agree with the entry.
        self.assertEqual(output["mismatches"], [])
        self.assertEqual(output["skipped"], [])
        output = self.compare(checkpoint_versions=["2.4", "2.3", "2.2"])
        self.assert_outcome(output, "finding", "checkpoint_versions lists 3 versions")
        # The list is not compared with model.version: one version that is
        # not the one of the model is not a mix.
        output = self.compare(checkpoint_versions=["1.1"])
        self.assert_outcome(output, "pass")
        self.assertIs(output["mixed_checkpoints"], False)

    def test_resampling_note(self):
        note = (
            "recording_sample_rate_hz {} differs from the model input rate {}: "
            "resample before the model, and check whether a wrapper already does"
        )
        # By construction: the entry of the test registry states an input rate
        # of 22050 Hz, which is also the rate declared by default. The note
        # quotes the rate of the recordings next to the model input rate.
        # The note is not a check: the outcome stays a pass.
        output = self.compare(recording_sample_rate_hz=48000)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["resampling_note"], note.format(48000, 22050))
        output = self.compare(recording_sample_rate_hz=96000.5)
        self.assertEqual(output["resampling_note"], note.format(96000.5, 22050))
        for rate in (22050, 22050.0, None):
            with self.subTest(rate=rate):
                output = self.compare(recording_sample_rate_hz=rate)
                self.assert_outcome(output, "pass")
                self.assertIsNone(output["resampling_note"])
        # The model input rate is the one the registry states, also when the
        # declared rate differs from it.
        output = self.compare(**{self.RATE: 16000}, recording_sample_rate_hz=22050)
        self.assert_outcome(output, "finding", f"{self.RATE}: declared 16000")
        self.assertIsNone(output["resampling_note"])
        output = self.compare(**{self.RATE: 16000}, recording_sample_rate_hz=16000)
        self.assertEqual(output["resampling_note"], note.format(16000, 22050))
        # Without a stated rate the declared one is used.
        for registry in (self.registry(**{self.RATE: self.NOT_STATED}), {"models": []}):
            output = self.compare(registry=registry, recording_sample_rate_hz=44100)
            self.assert_outcome(output, "undetermined")
            self.assertEqual(output["resampling_note"], note.format(44100, 22050))
        # With neither rate there is nothing to compare the recordings with.
        output = self.compare(
            registry={"models": []},
            recording_sample_rate_hz=44100,
            **{self.RATE: None},
        )
        self.assertIsNone(output["resampling_note"])

    def test_undetermined_for_an_unknown_model(self):
        output = self.compare(model={"name": "Invented Toad Net", "version": "1.2"})
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [
                'model "Invented Toad Net" is not in the registry, which holds: '
                "Invented Frog Net 1.2"
            ],
        )
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertEqual(output["mismatches"], [])
        self.assertIsNone(output["licenses"])
        self.assertEqual(
            output["model"], {"name": "Invented Toad Net", "version": "1.2"}
        )
        # An empty registry holds no model.
        output = self.compare(registry={"models": []})
        self.assert_outcome(output, "undetermined", "which holds: no model")
        # Nothing is compared, so a declared value that the entry of another
        # model would contradict is no mismatch.
        output = self.compare(
            model={"name": "Invented Toad Net", "version": "1.2"}, window_s=2.0
        )
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["mismatches"], [])

    def test_undetermined_for_an_unknown_version(self):
        registry = self.registry(self.entry("1.1"), self.entry("1.2"))
        output = self.compare(model={**self.MODEL, "version": "1.3"}, registry=registry)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [
                'version "1.3" of model "Invented Frog Net" is not in the '
                "registry, which holds: Invented Frog Net 1.1, Invented Frog Net 1.2"
            ],
        )
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertIsNone(output["licenses"])
        # A version is not matched by its start: 1 is not 1.2.
        for version in ("1", "1.", "1.20", "1.2.0", "v1.2"):
            with self.subTest(version=version):
                output = self.compare(model={**self.MODEL, "version": version})
                self.assert_outcome(output, "undetermined", "is not in the registry")

    def test_undetermined_for_a_family_name(self):
        registry = self.registry(self.entry("1.1"), self.entry("1.2"))
        for label, model in [
            ("absent", {"name": "Invented Frog Net"}),
            ("null", {"name": "Invented Frog Net", "version": None}),
        ]:
            with self.subTest(version=label):
                output = self.compare(model=model, registry=registry)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [
                        'model.version is not given: "Invented Frog Net" names a '
                        'family, and the registry holds its versions "1.1", "1.2"'
                    ],
                )
                self.assertEqual(output["skipped"], self.FIELDS)
                self.assertIsNone(output["licenses"])
                self.assertEqual(
                    output["model"], {"name": "Invented Frog Net", "version": None}
                )
        # One version in the registry is not taken for the one that was meant.
        output = self.compare(model={"name": "Invented Frog Net"})
        self.assert_outcome(output, "undetermined", "model.version is not given")

    def test_undetermined_for_a_field_that_is_not_declared(self):
        for field in self.FIELDS:
            for label in ("absent", "null"):
                with self.subTest(field=field, declared=label):
                    declared = dict(self.STATED)
                    if label == "absent":
                        del declared[field]
                    else:
                        declared[field] = None
                    output = self.compare(declared=declared)
                    self.assert_outcome(output, "undetermined")
                    self.assertEqual(
                        output["reasons"],
                        [f"declared.{field} is not given: not compared"],
                    )
                    self.assertEqual(output["skipped"], [field])
                    self.assertEqual(output["mismatches"], [])
                    # The licences of the entry are returned all the same.
                    self.assertEqual(list(output["licenses"]), self.LICENSES)
        # Nothing declared: nothing compared, and no pass. By hand: one reason
        # for each of the five contract fields.
        output = self.compare(declared={})
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertEqual(len(output["reasons"]), 5)

    def test_undetermined_for_a_field_the_registry_does_not_state(self):
        for field in self.FIELDS:
            with self.subTest(field=field):
                registry = self.registry(**{field: self.NOT_STATED})
                output = self.compare(registry=registry)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [f"{field} is 'not stated' in the registry entry: not compared"],
                )
                self.assertEqual(output["skipped"], [field])
                self.assertEqual(output["mismatches"], [])
                # Neither declared nor stated: one reason, not two.
                output = self.compare(registry=registry, **{field: None})
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"], [f"declared.{field} is not given: not compared"]
                )
        # The two words are recognized in any letter case and spacing, as names
        # and label schemes are. Read as a value, "Not Stated" would be a label
        # scheme that differs from the declared one, which is a finding.
        for field, word in [
            ("label_scheme", "Not Stated"),
            ("label_scheme", "NOT  STATED"),
            ("label_scheme", " Variable "),
            ("window_s", "VARIABLE"),
            (self.RATE, "Not stated"),
        ]:
            with self.subTest(field=field, word=word):
                output = self.compare(registry=self.registry(**{field: word}))
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [f"{field} is '{word}' in the registry entry: not compared"],
                )
                self.assertEqual(output["skipped"], [field])
                self.assertEqual(output["mismatches"], [])
        # A rate that the registry does not state is no rate for the note.
        output = self.compare(
            registry=self.registry(**{self.RATE: "Not Stated"}),
            recording_sample_rate_hz=44100,
            **{self.RATE: None},
        )
        self.assertIsNone(output["resampling_note"])
        # A model that takes input of any length has no window to compare.
        output = self.compare(registry=self.registry(window_s=self.VARIABLE))
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            ["window_s is 'variable' in the registry entry: not compared"],
        )
        self.assertEqual(output["skipped"], ["window_s"])

    def test_finding_takes_precedence_over_undetermined(self):
        # By hand: the window differs and the channels are not declared, so
        # there is one finding and one undetermined check. Findings come first.
        for label, declared in [
            ("null", {**self.STATED, "window_s": 2.0, "channels": None}),
            ("absent", {**self.STATED, "window_s": 2.0}),
        ]:
            with self.subTest(channels=label):
                if label == "absent":
                    del declared["channels"]
                output = self.compare(declared=declared)
                self.assert_outcome(output, "finding")
                self.assertEqual(
                    output["reasons"],
                    [
                        "window_s: declared 2.0, the registry has 3.0",
                        "declared.channels is not given: not compared",
                    ],
                )
                self.assertEqual(output["skipped"], ["channels"])
                self.assertEqual(len(output["mismatches"]), 1)
        # A mismatch together with a field the registry does not state.
        output = self.compare(
            registry=self.registry(label_scheme=self.NOT_STATED), embedding_size=512
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "embedding_size: declared 512, the registry has 256",
                "label_scheme is 'not stated' in the registry entry: not compared",
            ],
        )
        # Mixed checkpoints of a model that the registry does not hold. By hand:
        # the list names two versions, which is one reason, and the missing
        # entry is the other.
        output = self.compare(
            model={"name": "Invented Toad Net", "version": "1.2"},
            checkpoint_versions=["1.2", "1.1"],
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(len(output["reasons"]), 2)
        self.assertIn("checkpoint_versions lists 2 versions", output["reasons"][0])
        self.assertIn("is not in the registry", output["reasons"][1])
        self.assertEqual(output["skipped"], self.FIELDS)
        # A mismatch and mixed checkpoints: two findings, the fields first. By
        # hand: the window differs from the entry, and the list names two
        # versions.
        output = self.compare(window_s=2.0, checkpoint_versions=["1.2", "1.1"])
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "window_s: declared 2.0, the registry has 3.0",
                'checkpoint_versions lists 2 versions: "1.2", "1.1"',
            ],
        )

    def test_the_exact_version_decides(self):
        # By hand: version 1.1 of the invented model takes 2 s windows and
        # version 1.2 takes 3 s. A pipeline that declares 2 s agrees with 1.1
        # and not with 1.2.
        registry = self.registry(self.entry("1.1", window_s=2.0), self.entry("1.2"))
        output = self.compare(
            model={**self.MODEL, "version": "1.1"}, registry=registry, window_s=2.0
        )
        self.assert_outcome(output, "pass")
        output = self.compare(registry=registry, window_s=2.0)
        self.assert_outcome(output, "finding", "window_s: declared 2.0")
        # Name and version are found without regard to case and spacing.
        for model in (
            {"name": "invented frog net", "version": "1.2"},
            {"name": " Invented  Frog Net ", "version": " 1.2 "},
        ):
            with self.subTest(model=model):
                output = self.compare(model=model, registry=registry)
                self.assert_outcome(output, "pass")
                # The model is echoed as it was given.
                self.assertEqual(output["model"], model)
        # Other keys of the model and of the declared inputs are ignored.
        output = self.compare(
            model={**self.MODEL, "settings": {"overlap_s": 0}},
            declared={**self.STATED, "hop_s": 1.5},
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["model"], self.MODEL)

    def test_only_the_entry_that_is_looked_up_is_validated(self):
        broken = {"name": "Invented Toad Net", "version": "0.9"}
        registry = self.registry(broken, self.entry())
        self.assert_outcome(self.compare(registry=registry), "pass")
        with self.assertRaises(KeyError):
            self.compare(model=broken, registry=registry)

    def test_malformed_registry_entry(self):
        # A looked-up entry that lacks a field, or a part of one.
        for group, fields in (("contract", self.FIELDS), ("licenses", self.LICENSES)):
            for field in fields:
                with self.subTest(lacks=field):
                    entry = self.entry()
                    del entry[group][field]
                    with self.assertRaises(KeyError):
                        self.compare(registry=self.registry(entry))
                for key in ("value", "source", "checked"):
                    with self.subTest(field=field, lacks=key):
                        entry = self.entry()
                        del entry[group][field][key]
                        with self.assertRaises(KeyError):
                            self.compare(registry=self.registry(entry))
                for key in ("source", "checked"):
                    for value in (None, "", " ", 20260131, ["https://example.org"]):
                        with self.subTest(field=field, key=key, value=value):
                            entry = self.entry()
                            entry[group][field][key] = value
                            with self.assertRaises(ValueError):
                                self.compare(registry=self.registry(entry))
                for cell in (None, 22050, "MIT", [22050]):
                    with self.subTest(field=field, cell=cell):
                        entry = self.entry()
                        entry[group][field] = cell
                        with self.assertRaises(ValueError):
                            self.compare(registry=self.registry(entry))
            with self.subTest(lacks=group):
                entry = self.entry()
                del entry[group]
                with self.assertRaises(KeyError):
                    self.compare(registry=self.registry(entry))
            for value in (None, [], "MIT"):
                with self.subTest(group=group, value=value):
                    entry = {**self.entry(), group: value}
                    with self.assertRaises(ValueError):
                        self.compare(registry=self.registry(entry))
        # A value of the wrong type in the entry.
        for field, value in [
            (self.RATE, "22050"),
            (self.RATE, None),
            (self.RATE, True),
            (self.RATE, 0),
            (self.RATE, -22050),
            (self.RATE, math.inf),
            (self.RATE, math.nan),
            (self.RATE, "unknown"),
            ("window_s", [3.0]),
            ("window_s", 0.0),
            ("channels", 1.0),
            ("channels", 0),
            ("channels", "mono"),
            ("embedding_size", 256.5),
            ("embedding_size", {"size": 256}),
            ("label_scheme", ""),
            ("label_scheme", 2024),
            ("label_scheme", None),
            ("weights", None),
            ("weights", ""),
            ("code", ["MIT"]),
            ("training_data", 4),
        ]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    self.compare(registry=self.registry(**{field: value}))

    def test_malformed_registry(self):
        entry = self.entry()
        shouted = {**entry, "name": "INVENTED FROG NET"}
        for label, registry in [
            ("a list", [entry]),
            ("text", "model-registry.json"),
            ("a number", 1),
            ("models that are null", {"models": None}),
            ("models that are an object", {"models": {"Invented Frog Net": entry}}),
            ("a model that is text", {"models": ["Invented Frog Net 1.2"]}),
            ("a model that is null", {"models": [None]}),
            ("a blank name", {"models": [{**entry, "name": " "}]}),
            ("a version as a number", {"models": [{**entry, "version": 1.2}]}),
            ("a version that is null", {"models": [{**entry, "version": None}]}),
            ("the same version twice", {"models": [entry, self.entry()]}),
            ("the same version in capitals", {"models": [entry, shouted]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.compare(registry=registry)
        # A pair that is listed twice is malformed whichever model is looked
        # up: here the other model, a model that is not in the registry, and
        # the family name without a version.
        other = {**self.entry("3.0"), "name": "Invented Toad Net"}
        registry = {"models": [entry, other, {**other, "version": " 3.0 "}]}
        for label, model in [
            ("the other model", self.MODEL),
            ("a model that is not held", {"name": "Invented Newt Net", "version": "1"}),
            ("the family name", {"name": "Invented Toad Net"}),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(
                    ValueError, "holds Invented Toad Net  3.0  more than once"
                ):
                    self.compare(registry=registry, model=model)
        # Two versions of one model, and one version of two models, are fine.
        registry = {"models": [entry, self.entry("1.3"), {**other, "version": "1.2"}]}
        self.assert_outcome(self.compare(registry=registry), "pass")
        for label, registry in [
            ("no models", {}),
            ("a model without a name", {"models": [{"version": "1.2"}]}),
            ("a model without a version", {"models": [{"name": "Invented Frog Net"}]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(KeyError):
                    self.compare(registry=registry)

    def test_malformed_model(self):
        name = "Invented Frog Net"
        for label, model in [
            ("null", None),
            ("text", "Invented Frog Net 1.2"),
            ("a list", ["Invented Frog Net", "1.2"]),
            ("a name that is null", {"name": None, "version": "1.2"}),
            ("a blank name", {"name": "  ", "version": "1.2"}),
            ("a name that is a number", {"name": 2, "version": "1.2"}),
            ("a version as a number", {"name": name, "version": 1.2}),
            ("a blank version", {"name": name, "version": ""}),
            ("a version that is a list", {"name": name, "version": ["1.2"]}),
            ("a version that is false", {"name": name, "version": False}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.compare(model=model)
        # A model without a name.
        for model in ({}, {"version": "1.2"}):
            with self.subTest(model=model):
                with self.assertRaises(KeyError):
                    self.compare(model=model)

    def test_malformed_declared(self):
        for field, value in [
            # A sample rate that is not a number.
            (self.RATE, "22050"),
            (self.RATE, "22.05 kHz"),
            (self.RATE, True),
            (self.RATE, [22050]),
            (self.RATE, 0),
            (self.RATE, -22050),
            (self.RATE, math.nan),
            (self.RATE, math.inf),
            ("window_s", "3 s"),
            ("window_s", 0),
            ("window_s", -3.0),
            ("window_s", False),
            ("channels", 1.0),
            ("channels", 1.5),
            ("channels", 0),
            ("channels", "mono"),
            ("channels", True),
            ("embedding_size", 256.0),
            ("embedding_size", -256),
            ("embedding_size", "256"),
            ("embedding_size", [256]),
            ("label_scheme", ""),
            ("label_scheme", "  "),
            ("label_scheme", 2024),
            ("label_scheme", ["Invented Frog List 2024"]),
            ("label_scheme", False),
        ]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    self.compare(**{field: value})
        for declared in (None, [], "22050", 22050):
            with self.subTest(declared=declared):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(declared=declared))
        # A declared value is checked although the model is not in the registry.
        with self.assertRaises(ValueError):
            self.compare(registry={"models": []}, **{self.RATE: "22050"})

    def test_malformed_optional_keys(self):
        for label, changes in [
            ("no checkpoint version", {"checkpoint_versions": []}),
            ("checkpoint versions as text", {"checkpoint_versions": "1.2"}),
            ("checkpoint versions as an object", {"checkpoint_versions": {"1.2": 3}}),
            ("a checkpoint version as a number", {"checkpoint_versions": [1.2]}),
            ("a null checkpoint version", {"checkpoint_versions": ["1.2", None]}),
            ("a blank checkpoint version", {"checkpoint_versions": ["1.2", " "]}),
            ("a recording rate as text", {"recording_sample_rate_hz": "44100"}),
            ("a recording rate of zero", {"recording_sample_rate_hz": 0}),
            ("a negative recording rate", {"recording_sample_rate_hz": -44100}),
            ("a recording rate that is a boolean", {"recording_sample_rate_hz": True}),
            ("a recording rate that is a list", {"recording_sample_rate_hz": [44100]}),
            ("an infinite recording rate", {"recording_sample_rate_hz": math.inf}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.compare(**changes)

    def test_missing_keys(self):
        for key in ("model", "declared"):
            with self.subTest(key=key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)
        # The three optional keys and the registry may be left out.
        data = self.case()
        for key in ("recording_sample_rate_hz", "checkpoint_versions"):
            del data[key]
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "window_s: declared 2.0")

    def test_command_finds_the_shipped_registry_from_another_directory(self):
        # The helper finds the registry next to the skill, wherever it is
        # started. The model is the first entry of the shipped registry.
        entry = self.shipped()["models"][0]
        data = {
            "model": {"name": entry["name"], "version": entry["version"]},
            "declared": {},
        }
        script = SKILLS / self.NAME / "scripts/analyze.py"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", str(script), str(file)],
                cwd=folder,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertEqual(output["licenses"], entry["licenses"])

    def test_command_reports_malformed_input(self):
        data = self.case(checkpoint_versions=[])
        self.assert_command_rejects(
            data, "checkpoint_versions must be a non-empty list"
        )


def expected_class(uploaded, cutoffs, complete):
    """Return the class of an evaluation item, worked out on dates.

    uploaded is a date or None. cutoffs holds the cutoff of every training
    source of the item's archive, each a date or None, and is empty when no
    source names the archive. This is written apart from the helper: it works
    on date objects and compares the upload with the latest cutoff only.
    """
    if not cutoffs:
        return "not-in-declared-sources" if complete is True else "unknown"
    dated = [cutoff for cutoff in cutoffs if cutoff is not None]
    if uploaded is not None and dated and uploaded <= max(dated):
        return "likely-seen"
    if uploaded is None or len(dated) < len(cutoffs):
        return "unknown"
    return "after-cutoff"


class PretrainingContaminationAuditTests(InputCheckTests):
    """Evaluation recordings against the training archives and cutoffs of a model."""

    NAME = "pretraining-contamination-audit"
    OUTPUT_KEYS = "outcome reasons model counts items".split()
    ITEM_KEYS = ["archive", "catalog_id", "uploaded", "class"]
    SEEN, UNKNOWN, AFTER, UNDECLARED = CLASSES = [
        "likely-seen",
        "unknown",
        "after-cutoff",
        "not-in-declared-sources",
    ]
    MODEL = {"name": "Invented Frog Net", "version": "1.2"}
    FROG, POND, MARSH = (
        "Invented Frog Archive",
        "Invented Pond Library",
        "Invented Marsh Collection",
    )
    CUTOFF = "2024-06-30"
    # An upload date before the cutoff, on it and after it.
    BEFORE, AFTER_DAY = "2023-11-05", "2024-09-12"
    # The four texts a reason can give, in the order the reasons are listed.
    WHY_SEEN = "uploaded on or before a cutoff of the archive"
    WHY_UNDECLARED = (
        "the archive is not in training_sources and sources_complete is not true"
    )
    WHY_UNDATED = "uploaded is null, so there is no date to compare"
    WHY_OPEN = "a cutoff of the archive is null and none is on or after the upload date"

    @staticmethod
    def item(archive, uploaded, catalog_id="IFA-1"):
        return {"archive": archive, "catalog_id": catalog_id, "uploaded": uploaded}

    @staticmethod
    def source(archive, cutoff):
        return {"archive": archive, "cutoff": cutoff}

    @staticmethod
    def reason(name, count, total, why, *archives):
        listed = ", ".join(f'"{archive}"' for archive in archives)
        return f"{name}, {count} of {total} items: {why}: {listed}"

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "model": dict(self.MODEL),
            "training_sources": [
                self.source(self.FROG, self.CUTOFF),
                self.source(self.POND, None),
            ],
            "sources_complete": True,
            "evaluation": [
                self.item("invented-frog-archive", self.BEFORE, "IFA-1041"),
                self.item(self.FROG, self.AFTER_DAY, "IFA-2210"),
                self.item(self.POND, "2022-03-01", "IPL-77"),
                self.item(self.MARSH, "2021-01-15", "IMC-5"),
            ],
        }
        data.update(changes)
        return data

    def audit(self, evaluation, sources=None, **changes):
        """Run the helper and check the form of the output.

        Without sources the model has one, the frog archive with CUTOFF. A
        keyword sets another key of the input, such as sources_complete.
        """
        if sources is None:
            sources = [self.source(self.FROG, self.CUTOFF)]
        data = {
            "model": dict(self.MODEL),
            "training_sources": sources,
            "evaluation": evaluation,
        }
        data.update(changes)
        output = run(self.NAME, **data)
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertEqual(list(output["model"]), ["name", "version"])
        # Every item is returned, in the order given, with exactly one class.
        self.assertEqual(len(output["items"]), len(evaluation))
        for got, given in zip(output["items"], evaluation):
            self.assertEqual(list(got), self.ITEM_KEYS)
            self.assertEqual({key: got[key] for key in self.ITEM_KEYS[:3]}, given)
            self.assertIn(got["class"], self.CLASSES)
        # The counts hold all four classes and add up to the items.
        self.assertEqual(list(output["counts"]), self.CLASSES)
        tally = Counter(got["class"] for got in output["items"])
        self.assertEqual(output["counts"], {name: tally[name] for name in self.CLASSES})
        # The outcome follows from the counts alone.
        seen, unknown = tally[self.SEEN], tally[self.UNKNOWN]
        want = "finding" if seen else "undetermined" if unknown else "pass"
        self.assertEqual(output["outcome"], want)
        self.assertEqual(output["outcome"] == "pass", not output["reasons"])
        # The reasons account for every likely-seen and every unknown item.
        named = Counter()
        for reason in output["reasons"]:
            name, count, total = re.fullmatch(
                r"([a-z-]+), (\d+) of (\d+) items: .+: \".+\"", reason
            ).groups()
            self.assertEqual(int(total), len(evaluation))
            self.assertGreater(int(count), 0)
            named[name] += int(count)
        want = {self.SEEN: seen, self.UNKNOWN: unknown}
        self.assertEqual(dict(named), {key: n for key, n in want.items() if n})
        # A finding is listed before every undetermined check.
        names = [reason.split(",")[0] for reason in output["reasons"]]
        self.assertEqual(names, sorted(names, key=self.CLASSES.index))
        return output

    def classes(self, evaluation, sources=None, **changes):
        output = self.audit(evaluation, sources, **changes)
        return [got["class"] for got in output["items"]]

    def test_worked_example(self):
        # By hand, item by item. The model has two training sources: the frog
        # archive with the cutoff 2024-06-30 and the pond library without a
        # cutoff. The list of sources is declared complete.
        #     IFA-1041  "invented-frog-archive" is the frog archive written
        #               another way; 2023-11-05 is before 2024-06-30:
        #               likely-seen
        #     IFA-2210  frog archive; 2024-09-12 is after 2024-06-30:
        #               after-cutoff
        #     IPL-77    pond library, whose cutoff is null: unknown
        #     IMC-5     the marsh collection is no training source, and the
        #               list is complete: not-in-declared-sources
        # One item of each class. One likely-seen item makes the outcome a
        # finding, and the unknown item is named after it.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        classes = [self.SEEN, self.AFTER, self.UNKNOWN, self.UNDECLARED]
        want = {
            "outcome": "finding",
            "reasons": [
                'likely-seen, 1 of 4 items: uploaded on or before a cutoff of the '
                'archive: "invented-frog-archive"',
                "unknown, 1 of 4 items: a cutoff of the archive is null and none "
                'is on or after the upload date: "Invented Pond Library"',
            ],
            "model": {"name": "Invented Frog Net", "version": "1.2"},
            "counts": {
                "likely-seen": 1,
                "unknown": 1,
                "after-cutoff": 1,
                "not-in-declared-sources": 1,
            },
            "items": [
                {**given, "class": name}
                for given, name in zip(self.case()["evaluation"], classes)
            ],
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        # The committed output was written from the same derivation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), want)

    def test_each_class(self):
        # By hand, one item each, against the frog archive with CUTOFF.
        frog = [self.source(self.FROG, self.CUTOFF)]
        for want, item, sources, complete in [
            (self.SEEN, self.item(self.FROG, self.BEFORE), frog, True),
            (self.AFTER, self.item(self.FROG, self.AFTER_DAY), frog, True),
            (self.UNKNOWN, self.item(self.FROG, None), frog, True),
            (
                self.UNKNOWN,
                self.item(self.FROG, self.BEFORE),
                [self.source(self.FROG, None)],
                True,
            ),
            (self.UNKNOWN, self.item(self.MARSH, self.BEFORE), frog, False),
            (self.UNDECLARED, self.item(self.MARSH, self.BEFORE), frog, True),
        ]:
            with self.subTest(want=want, item=item, complete=complete):
                output = self.audit([item], sources, sources_complete=complete)
                self.assertEqual(output["items"], [{**item, "class": want}])
                self.assertEqual(
                    output["counts"],
                    {name: int(name == want) for name in self.CLASSES},
                )
                self.assertEqual(output["model"], self.MODEL)

    def test_upload_on_the_day_of_the_cutoff_is_likely_seen(self):
        # By hand: the cutoff is the last day that counts as collected.
        for uploaded, want in [
            ("2024-06-29", self.SEEN),
            ("2024-06-30", self.SEEN),
            ("2024-07-01", self.AFTER),
            # Dates are compared as dates, across a month and a year.
            ("2024-01-31", self.SEEN),
            ("2023-12-31", self.SEEN),
            ("2025-01-01", self.AFTER),
            ("2024-10-01", self.AFTER),
            ("1999-12-31", self.SEEN),
        ]:
            with self.subTest(uploaded=uploaded):
                got = self.classes([self.item(self.FROG, uploaded)])
                self.assertEqual(got, [want])
        # A leap day is a date, and the day after it is 1 March.
        leap = [self.source(self.FROG, "2024-02-29")]
        for uploaded, want in [
            ("2024-02-28", self.SEEN),
            ("2024-02-29", self.SEEN),
            ("2024-03-01", self.AFTER),
        ]:
            with self.subTest(uploaded=uploaded):
                got = self.classes([self.item(self.FROG, uploaded)], leap)
                self.assertEqual(got, [want])

    def test_archive_names_match_without_case_and_punctuation(self):
        for name in (
            "invented frog archive",
            "INVENTED FROG ARCHIVE",
            "Invented-Frog-Archive",
            "invented_frog_archive",
            "InventedFrogArchive",
            "  Invented  Frog\tArchive ",
            "Invented Frog Archive.",
            "(Invented) Frog Archive!",
        ):
            with self.subTest(name=name):
                item = self.item(name, self.BEFORE)
                output = self.audit([item], sources_complete=True)
                # The name is echoed as it was given.
                self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
                # It matches the other way round too.
                sources = [self.source(name, self.CUTOFF)]
                got = self.classes([self.item(self.FROG, self.BEFORE)], sources)
                self.assertEqual(got, [self.SEEN])
        # Another name is another archive, however close.
        for name in (
            "Invented Frog Archive 2",
            "Invented Frog",
            "Frog Archive",
            "Invented Frog Archives",
            "invented-frog-archive.org",
            "Invented Toad Archive",
        ):
            with self.subTest(name=name):
                got = self.classes(
                    [self.item(name, self.BEFORE)], sources_complete=True
                )
                self.assertEqual(got, [self.UNDECLARED])

    def test_counts_per_class(self):
        # By hand: the frog archive has the cutoff 2024-06-30, the pond
        # library has none, and the list of sources is not declared complete.
        evaluation = [
            self.item(self.FROG, "2024-06-30", "IFA-1"),  # likely-seen
            self.item("invented frog archive", "2020-02-02", "IFA-2"),  # likely-seen
            self.item(self.FROG, "2024-07-01", "IFA-3"),  # after-cutoff
            self.item(self.FROG, None, "IFA-4"),  # unknown: no upload date
            self.item(self.POND, "2020-02-02", "IPL-1"),  # unknown: no cutoff
            self.item(self.POND, None, "IPL-2"),  # unknown: no upload date
            self.item(self.MARSH, "2020-02-02", "IMC-1"),  # unknown: not listed
            self.item(self.FROG, "2026-01-01", "IFA-5"),  # after-cutoff
            self.item(self.FROG, "2019-05-05", "IFA-6"),  # likely-seen
        ]
        sources = [self.source(self.FROG, self.CUTOFF), self.source(self.POND, None)]
        output = self.audit(evaluation, sources)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["counts"],
            {
                "likely-seen": 3,
                "unknown": 4,
                "after-cutoff": 2,
                "not-in-declared-sources": 0,
            },
        )
        self.assertEqual(
            [got["class"] for got in output["items"]],
            [
                self.SEEN,
                self.SEEN,
                self.AFTER,
                self.UNKNOWN,
                self.UNKNOWN,
                self.UNKNOWN,
                self.UNKNOWN,
                self.AFTER,
                self.SEEN,
            ],
        )
        # One reason for each cause, with the number of items it covers. An
        # archive is named once, as the first of those items wrote it.
        self.assertEqual(
            output["reasons"],
            [
                self.reason(self.SEEN, 3, 9, self.WHY_SEEN, self.FROG),
                self.reason(self.UNKNOWN, 1, 9, self.WHY_UNDECLARED, self.MARSH),
                self.reason(self.UNKNOWN, 2, 9, self.WHY_UNDATED, self.FROG, self.POND),
                self.reason(self.UNKNOWN, 1, 9, self.WHY_OPEN, self.POND),
            ],
        )
        # With the list declared complete the marsh item is cleared.
        output = self.audit(evaluation, sources, sources_complete=True)
        self.assertEqual(output["counts"]["unknown"], 3)
        self.assertEqual(output["counts"]["not-in-declared-sources"], 1)
        self.assertEqual(len(output["reasons"]), 3)

    def test_archive_listed_twice(self):
        # By hand. The item was uploaded on 2024-03-10, and its archive is a
        # training source twice, under two spellings. Every matching source
        # counts, whichever comes first.
        uploaded, before, after = "2024-03-10", "2023-12-31", "2024-06-30"
        for cutoffs, want in [
            # One source collected after the upload: likely-seen.
            ((before, after), self.SEEN),
            # No source is known to reach the upload, and one has no date.
            ((before, None), self.UNKNOWN),
            # A dated source reaches the upload; the other does not matter.
            ((after, None), self.SEEN),
            # Both sources were collected before the upload.
            ((before, before), self.AFTER),
        ]:
            for first, second in sorted(set(permutations(cutoffs)), key=str):
                for names in permutations([self.FROG, "invented-frog-archive"]):
                    with self.subTest(cutoffs=(first, second), names=names):
                        sources = [
                            self.source(names[0], first),
                            self.source(names[1], second),
                        ]
                        got = self.classes([self.item(self.FROG, uploaded)], sources)
                        self.assertEqual(got, [want])
        # Three sources, and the same spelling twice: neither is malformed.
        sources = [self.source(self.FROG, cutoff) for cutoff in (before, None, after)]
        got = self.classes([self.item(self.FROG, uploaded)], sources)
        self.assertEqual(got, [self.SEEN])
        sources = [self.source(self.FROG, cutoff) for cutoff in (before, before, None)]
        output = self.audit([self.item(self.FROG, uploaded)], sources)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.UNKNOWN, 1, 1, self.WHY_OPEN, self.FROG)],
        )

    def test_classes_agree_with_the_rules_on_dates(self):
        # Independent calculation: expected_class works on date objects and
        # on the latest cutoff. Every combination of an upload date and up to
        # three sources is tried, each as an archive of its own.
        day = date(2024, 3, 10)
        steps = [None, -400, -1, 0, 1, 400]
        cutoff_sets = [()]
        for size in (1, 2, 3):
            cutoff_sets += list(product(steps, repeat=size))
        self.assertEqual(len(cutoff_sets), 1 + 6 + 36 + 216)

        def iso(shift):
            return None if shift is None else (day + timedelta(days=shift)).isoformat()

        def as_date(text):
            return None if text is None else date.fromisoformat(text)

        for label, extra in [
            ("true", {"sources_complete": True}),
            ("false", {"sources_complete": False}),
            ("null", {"sources_complete": None}),
            ("absent", {}),
        ]:
            evaluation, sources, want = [], [self.source("Unused Archive", None)], []
            for number, shifts in enumerate(cutoff_sets):
                archive = f"Invented Archive {number}"
                sources += [self.source(archive, iso(shift)) for shift in shifts]
                for uploaded in (None, day.isoformat()):
                    evaluation.append(self.item(archive, uploaded, f"A{number}"))
                    want.append(
                        expected_class(
                            as_date(uploaded),
                            [as_date(iso(shift)) for shift in shifts],
                            extra.get("sources_complete"),
                        )
                    )
            with self.subTest(sources_complete=label):
                got = self.classes(evaluation, sources, **extra)
                self.assertEqual(got, want)
                # Every class occurs, the fourth only with a complete list.
                absent = set() if label == "true" else {self.UNDECLARED}
                self.assertEqual(set(want), set(self.CLASSES) - absent)

    def test_pass(self):
        # By hand: every item is cleared. The two frog items were uploaded after
        # the cutoff of their archive, 2024-06-30, and the two marsh items are
        # from an archive outside a list that is declared complete.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.FROG, "2024-07-01", "IFA-2"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
            self.item(self.MARSH, None, "IMC-2"),
        ]
        output = self.audit(evaluation, sources_complete=True)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["counts"]["after-cutoff"], 2)
        self.assertEqual(output["counts"]["not-in-declared-sources"], 2)
        # Each class alone passes too.
        for items in (evaluation[:2], evaluation[2:]):
            output = self.audit(items, sources_complete=True)
            self.assert_outcome(output, "pass")
        # Without a complete list the items after the cutoff still pass.
        for extra in ({}, {"sources_complete": None}, {"sources_complete": False}):
            with self.subTest(extra=extra):
                self.assert_outcome(self.audit(evaluation[:2], **extra), "pass")
        # One item that is not cleared is enough to lose the pass.
        for item, outcome in [
            (self.item(self.FROG, self.CUTOFF, "IFA-3"), "finding"),
            (self.item(self.FROG, None, "IFA-3"), "undetermined"),
        ]:
            with self.subTest(outcome=outcome):
                output = self.audit(evaluation + [item], sources_complete=True)
                self.assert_outcome(output, outcome)
        # The version of the model is optional and decides nothing.
        for model in ({"name": "Invented Frog Net"}, {**self.MODEL, "version": None}):
            with self.subTest(model=model):
                output = self.audit(evaluation[:2], model=model)
                self.assert_outcome(output, "pass")
                self.assertEqual(
                    output["model"], {"name": "Invented Frog Net", "version": None}
                )
        # A catalogue number may be a whole number, and is echoed as given.
        item = self.item(self.FROG, self.AFTER_DAY, 694038)
        output = self.audit([item])
        self.assert_outcome(output, "pass")
        self.assertEqual(output["items"][0]["catalog_id"], 694038)

    def test_finding_with_one_likely_seen_item(self):
        # By hand: of the three items only IFA-2 was uploaded before the cutoff.
        # IFA-1 was uploaded after it, and the marsh archive is outside a list
        # that is declared complete.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
        ]
        output = self.audit(evaluation, sources_complete=True)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.SEEN, 1, 3, self.WHY_SEEN, self.FROG)],
        )
        self.assertEqual(
            [got["class"] for got in output["items"]],
            [self.AFTER, self.SEEN, self.UNDECLARED],
        )
        # Items of two archives: both are named, each once, in the order met.
        # By hand: all four were uploaded before the cutoff of their archive.
        evaluation = [
            self.item(self.POND, self.BEFORE, "IPL-1"),
            self.item("invented frog archive", self.BEFORE, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
            self.item("INVENTED POND LIBRARY", self.BEFORE, "IPL-2"),
        ]
        sources = [
            self.source(self.FROG, self.CUTOFF),
            self.source(self.POND, self.CUTOFF),
        ]
        output = self.audit(evaluation, sources)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason(
                    self.SEEN, 4, 4, self.WHY_SEEN, self.POND, "invented frog archive"
                )
            ],
        )

    def test_undetermined_for_an_archive_that_is_not_declared(self):
        # By hand: the frog item was uploaded after the cutoff. The marsh archive
        # is not in training_sources, and the list is not declared complete:
        # 1 unknown item of 2.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
        ]
        for label, extra in [
            ("false", {"sources_complete": False}),
            ("null", {"sources_complete": None}),
            ("absent", {}),
        ]:
            with self.subTest(sources_complete=label):
                output = self.audit(evaluation, **extra)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [self.reason(self.UNKNOWN, 1, 2, self.WHY_UNDECLARED, self.MARSH)],
                )
                self.assertEqual(
                    [got["class"] for got in output["items"]],
                    [self.AFTER, self.UNKNOWN],
                )
        # An upload date does not help: there is no cutoff to compare it with.
        for uploaded in (None, "1990-01-01", "2030-01-01"):
            with self.subTest(uploaded=uploaded):
                got = self.classes([self.item(self.MARSH, uploaded)])
                self.assertEqual(got, [self.UNKNOWN])

    def test_undetermined_for_a_null_upload_date(self):
        # By hand: IFA-1 was uploaded after the cutoff, and IFA-2 has no upload
        # date to compare with it: 1 unknown item of 2.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.FROG, None, "IFA-2"),
        ]
        output = self.audit(evaluation, sources_complete=True)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.UNKNOWN, 1, 2, self.WHY_UNDATED, self.FROG)],
        )
        self.assertEqual(
            [got["class"] for got in output["items"]], [self.AFTER, self.UNKNOWN]
        )
        self.assertIsNone(output["items"][1]["uploaded"])
        # By hand: one item. Without an upload date and without a cutoff the
        # reason is the upload date: one reason, not two.
        output = self.audit(
            [self.item(self.FROG, None)], [self.source(self.FROG, None)]
        )
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.UNKNOWN, 1, 1, self.WHY_UNDATED, self.FROG)],
        )

    def test_undetermined_for_a_null_cutoff(self):
        # By hand: the one item was uploaded on 2023-11-05. No matching cutoff
        # is on or after that date, since 2023-01-01 is before it, and one is
        # null: 1 unknown item of 1.
        for sources in (
            [self.source(self.FROG, None)],
            [self.source(self.FROG, None), self.source(self.FROG, "2023-01-01")],
            [self.source(self.FROG, "2023-01-01"), self.source(self.FROG, None)],
        ):
            with self.subTest(sources=sources):
                output = self.audit(
                    [self.item(self.FROG, self.BEFORE)], sources, sources_complete=True
                )
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [self.reason(self.UNKNOWN, 1, 1, self.WHY_OPEN, self.FROG)],
                )
        # The null cutoff of another archive changes nothing for this item.
        sources = [self.source(self.FROG, "2023-01-01"), self.source(self.POND, None)]
        output = self.audit([self.item(self.FROG, self.BEFORE)], sources)
        self.assert_outcome(output, "pass")

    def test_finding_takes_precedence_over_undetermined(self):
        # By hand: one item was uploaded before the cutoff and one has no
        # upload date, so there is one finding and one undetermined check.
        evaluation = [
            self.item(self.FROG, None, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
        ]
        output = self.audit(evaluation)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason(self.SEEN, 1, 2, self.WHY_SEEN, self.FROG),
                self.reason(self.UNKNOWN, 1, 2, self.WHY_UNDATED, self.FROG),
            ],
        )
        self.assertEqual(
            [got["class"] for got in output["items"]], [self.UNKNOWN, self.SEEN]
        )
        # One likely-seen item with every kind of unknown: four reasons, the
        # finding first although its item is listed last. By hand, item by
        # item: the pond archive has a null cutoff, the marsh archive is not
        # declared, IFA-1 has no upload date and IFA-2 was uploaded before the
        # cutoff: 1 of 4 each.
        evaluation = [
            self.item(self.POND, self.BEFORE, "IPL-1"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
            self.item(self.FROG, None, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
        ]
        sources = [self.source(self.FROG, self.CUTOFF), self.source(self.POND, None)]
        output = self.audit(evaluation, sources)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason(self.SEEN, 1, 4, self.WHY_SEEN, self.FROG),
                self.reason(self.UNKNOWN, 1, 4, self.WHY_UNDECLARED, self.MARSH),
                self.reason(self.UNKNOWN, 1, 4, self.WHY_UNDATED, self.FROG),
                self.reason(self.UNKNOWN, 1, 4, self.WHY_OPEN, self.POND),
            ],
        )

    def test_malformed_dates(self):
        for value in (
            "20210701",
            "2021-7-1",
            "2021-07-1",
            "21-07-01",
            "2021/07/01",
            "01-07-2021",
            "2021-07",
            "2021",
            "July 2021",
            "2021-07-01T00:00:00",
            "2021-07-01 ",
            " 2021-07-01",
            "2021-07-01\n",
            "",
            "unknown",
            # A day that the calendar does not have.
            "2021-02-30",
            "2023-02-29",
            "2021-13-01",
            "2021-00-10",
            "2021-06-31",
            "0000-01-01",
            # Digits of another script.
            "٢٠٢١-٠٧-٠١",
            20210701,
            2021.0701,
            True,
            False,
            ["2021-07-01"],
            {"date": "2021-07-01"},
        ):
            with self.subTest(uploaded=value):
                with self.assertRaises(ValueError):
                    self.audit([self.item(self.FROG, value)])
            with self.subTest(cutoff=value):
                with self.assertRaises(ValueError):
                    self.audit(
                        [self.item(self.FROG, self.BEFORE)],
                        [self.source(self.FROG, value)],
                    )
        # The cutoff of a source that no item belongs to is checked as well.
        with self.assertRaises(ValueError):
            self.audit(
                [self.item(self.FROG, self.BEFORE)],
                [self.source(self.FROG, self.CUTOFF), self.source(self.POND, "2021")],
            )

    def test_malformed_items_and_sources(self):
        good_item = self.item(self.FROG, self.BEFORE)
        good_source = self.source(self.FROG, self.CUTOFF)
        # A missing key, also one that may be null.
        for key in ("archive", "catalog_id", "uploaded"):
            with self.subTest(item_lacks=key):
                item = dict(good_item)
                del item[key]
                with self.assertRaises(KeyError):
                    self.audit([good_item, item])
        for key in ("archive", "cutoff"):
            with self.subTest(source_lacks=key):
                source = dict(good_source)
                del source[key]
                with self.assertRaises(KeyError):
                    self.audit([good_item], [good_source, source])
        # An archive name that is not text, or holds no letter and no digit.
        for archive in (None, "", "  ", "--", "?!", 7, True, ["Invented Frog Archive"]):
            with self.subTest(archive=archive):
                with self.assertRaises(ValueError):
                    self.audit([{**good_item, "archive": archive}])
                with self.assertRaises(ValueError):
                    self.audit([good_item], [{**good_source, "archive": archive}])
        for catalog_id in (None, "", " ", True, 1.5, 694038.0, ["IFA-1"], {}):
            with self.subTest(catalog_id=catalog_id):
                with self.assertRaises(ValueError):
                    self.audit([{**good_item, "catalog_id": catalog_id}])
        # An item or a source that is not an object.
        for row in (None, "IFA-1", 1, ["Invented Frog Archive", "IFA-1", None]):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    self.audit([good_item, row])
                with self.assertRaises(ValueError):
                    self.audit([good_item], [good_source, row])

    def test_malformed_lists(self):
        good_item = self.item(self.FROG, self.BEFORE)
        good_source = self.source(self.FROG, self.CUTOFF)
        # An empty list checks nothing, so it is malformed and not a pass.
        for value in ([], None, {}, "IFA-1", 3, good_item):
            with self.subTest(evaluation=value):
                with self.assertRaises(ValueError):
                    self.audit(value)
            with self.subTest(training_sources=value):
                with self.assertRaises(ValueError):
                    run(
                        self.NAME,
                        model=dict(self.MODEL),
                        evaluation=[good_item],
                        training_sources=value,
                    )
        for key in ("model", "evaluation", "training_sources"):
            with self.subTest(lacks=key):
                data = self.case()
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)
        # sources_complete may be left out; the marsh item is then unknown.
        # By hand: with the pond item, whose archive has a null cutoff, 2 are.
        data = self.case()
        del data["sources_complete"]
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "sources_complete is not true")
        self.assertEqual(output["counts"]["unknown"], 2)
        self.assertEqual(output["model"], self.MODEL)
        self.assertEqual(self.audit([good_item], [good_source])["outcome"], "finding")

    def test_malformed_model_and_sources_complete(self):
        good_item = self.item(self.FROG, self.AFTER_DAY)
        name = "Invented Frog Net"
        for label, model in [
            ("null", None),
            ("text", "Invented Frog Net 1.2"),
            ("a list", ["Invented Frog Net", "1.2"]),
            ("a name that is null", {"name": None, "version": "1.2"}),
            ("a blank name", {"name": "  ", "version": "1.2"}),
            ("a name that is a number", {"name": 2, "version": "1.2"}),
            ("a version as a number", {"name": name, "version": 1.2}),
            ("a blank version", {"name": name, "version": ""}),
            ("a version that is false", {"name": name, "version": False}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.audit([good_item], model=model)
        for model in ({}, {"version": "1.2"}):
            with self.subTest(model=model):
                with self.assertRaises(KeyError):
                    self.audit([good_item], model=model)
        # sources_complete is true, false or null, and nothing that looks like one.
        for value in ("true", "yes", "", 1, 0, 1.0, [], [True], {}):
            with self.subTest(sources_complete=value):
                with self.assertRaises(ValueError):
                    self.audit([good_item], sources_complete=value)

    def test_command_reports_malformed_input(self):
        data = self.case()
        data["evaluation"][2]["uploaded"] = "20210701"
        self.assert_command_rejects(data, "evaluation 3: uploaded must be a date")


# The adapter's licence chart of the Creative Commons FAQ ("If I derive or adapt
# material offered under a Creative Commons license, which CC license(s) can I
# use?"), copied from the page cell by cell: for the licence of the original
# work, the adapter's licences whose cell is green, then those whose cell is
# yellow. Every other cell of the 49 is dark grey. PD stands for CC0 here.
CC_CHART = {
    "PD": ("BY BY-NC BY-NC-ND BY-NC-SA BY-ND BY-SA PD", ""),
    "BY": ("BY BY-NC BY-NC-ND BY-NC-SA BY-ND BY-SA", "PD"),
    "BY-NC": ("BY-NC BY-NC-ND BY-NC-SA", "BY BY-ND BY-SA PD"),
    "BY-NC-ND": ("", ""),
    "BY-NC-SA": ("BY-NC-SA", ""),
    "BY-ND": ("", ""),
    "BY-SA": ("BY-SA", ""),
}
# The versions of the six licences whose deeds were read, oldest first.
CC_VERSIONS = ("2.0", "2.5", "3.0", "4.0")
# The licences of a collection that the FAQ table puts in its column
# "Commercial Collection". NC material has no green cell in that column.
CC_COMMERCIAL_COLLECTION = ("BY", "BY-SA", "BY-ND")


def cc_name(kind, version):
    """Return the abbreviation Creative Commons gives a licence on its deed."""
    return "CC0 1.0" if kind == "PD" else f"CC {kind} {version}"


def cc_licenses():
    """Return every licence the skill recognizes, as (kind, version)."""
    kinds = [kind for kind in CC_CHART if kind != "PD"]
    return [*product(kinds, CC_VERSIONS), ("PD", "1.0")]


def expected_rules(kind, version, commercial, modify, share, out):
    """Return the rules that one record under a licence breaks, and what is open.

    out is the outbound licence as (kind, version), or None. This is written
    apart from the helper, from the sources: it works on the element names of
    the licence and on the chart above, and it compares versions by their place
    in the list.
    """
    elements = set() if kind == "PD" else set(kind.split("-"))
    rules, open_checks = [], 0
    if "NC" in elements and commercial:
        rules.append("commercial-use")
    if "ND" in elements and modify:
        if share:
            rules.append("modified-sharing")
        elif version != "4.0":
            rules.append("modification")
    elif modify and share:
        green, yellow = (cells.split() for cells in CC_CHART[kind])
        if out is None:
            # Open when some adapter's licence is not green for this original.
            open_checks += len(green) < len(CC_CHART)
        elif "SA" in elements and out[0] == kind:
            if CC_VERSIONS.index(out[1]) < CC_VERSIONS.index(version):
                rules.append("outbound-not-allowed")
        elif out[0] in yellow:
            rules.append("outbound-not-recommended")
        elif out[0] not in green:
            rules.append("outbound-not-allowed")
    if share and not modify:
        if out is None:
            # Open when some licence of a collection is closed to this original.
            open_checks += "NC" in elements
        elif out[0] == "PD":
            open_checks += 1
        elif "NC" in elements and out[0] in CC_COMMERCIAL_COLLECTION:
            rules.append("commercial-collection")
    return rules, open_checks


class CreativeCommonsLicensePropagationTests(InputCheckTests):
    """Licences of recordings against the intended use of a derived dataset."""

    NAME = "creative-commons-license-propagation"
    OUTPUT_KEYS = (
        "outcome reasons license_counts unrecognized_records conditions conflicts"
    ).split()
    CONDITIONS = ["attribution", "non_commercial", "no_derivatives", "share_alike"]
    CONFLICT_KEYS = ["rule", "license", "records"]
    # What a reason says for each rule, after the share of the records.
    WHY = {
        "commercial-use": "non-commercial: {} may not be used for a commercial purpose",
        "modified-sharing": "no-derivatives: {} may not be shared in modified form",
        "modification": "no-derivatives: {} may not be modified, shared or not",
        "outbound-not-allowed": "outbound licence: {out} may not be used for {}",
        "outbound-not-recommended": "outbound licence: {out} is not recommended for {}",
        "commercial-collection": (
            "non-commercial: {} may not go into a {out} collection"
        ),
        "mixed-share-alike": (
            "share-alike: {} and the records under the other share-alike licence "
            "fit no single outbound licence"
        ),
        "missing-recordist": "attribution: {} have no recordist to credit",
    }
    NO_LICENSE = "licence missing: {} of {} records: null"
    NOT_DECLARED = (
        "outbound licence: not declared, so {} of {} records were not checked "
        "against one"
    )
    PRIVATE = {"commercial": False, "modify": False, "redistribute": False}
    # A modified copy that is shared, and an unmodified copy that is shared.
    ADAPT = {"commercial": False, "modify": True, "redistribute": True}
    COLLECT = {"commercial": False, "modify": False, "redistribute": True}

    @classmethod
    def reason(cls, rule, count, total, license, out=None):
        share = f"{count} of {total} records under {license}"
        return cls.WHY[rule].format(share, out=out)

    @staticmethod
    def conflict(rule, license, records):
        return {"rule": rule, "license": license, "records": records}

    @staticmethod
    def records(licenses, recordist="A. Invented"):
        """Return one record for each licence, numbered from IBA-1."""
        return [
            {"id": f"IBA-{number}", "license": license, "recordist": recordist}
            for number, license in enumerate(licenses, 1)
        ]

    def case(self):
        """Return the input of the worked example."""
        licenses = [
            "CC BY 4.0",
            "//creativecommons.org/licenses/by-nc-sa/4.0/",
            "CC BY-NC-SA 4.0",
            "CC BY-NC-SA 3.0",
            "https://creativecommons.org/licenses/by-nc-nd/4.0/",
            "CC-BY-4.0",
        ]
        recordists = ["A. Invented", "B. Imagined", "B. Imagined", "C. Madeup"]
        recordists += ["D. Fictional", "A. Invented"]
        return {
            "records": [
                {"id": f"IBA-{number}", "license": license, "recordist": recordist}
                for number, license, recordist in zip(
                    range(101, 107), licenses, recordists
                )
            ],
            "intended_use": {**self.ADAPT, "outbound_license": "CC BY-NC-SA 4.0"},
        }

    def audit(self, licenses, use=None, recordist="A. Invented", **more):
        """Run the helper on one record for each licence and check the form.

        Without use the recordings are neither sold, modified nor passed on. A
        keyword sets another key of intended_use, such as outbound_license.
        """
        records = self.records(licenses, recordist)
        use = {**(self.PRIVATE if use is None else use), **more}
        output = run(self.NAME, records=records, intended_use=use)
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        # Every record is counted once, under a licence or as unrecognized.
        counts = output["license_counts"]
        self.assertEqual(list(counts), sorted(counts))
        self.assertTrue(all(type(n) is int and n > 0 for n in counts.values()))
        self.assertEqual(
            sum(counts.values()) + output["unrecognized_records"], len(records)
        )
        self.assertEqual(list(output["conditions"]), self.CONDITIONS)
        for value in output["conditions"].values():
            self.assertIs(type(value), bool)
        # A conflict names a licence of the manifest and no more records than
        # are under it.
        for conflict in output["conflicts"]:
            self.assertEqual(list(conflict), self.CONFLICT_KEYS)
            self.assertIn(conflict["rule"], self.WHY)
            self.assertTrue(1 <= conflict["records"] <= counts[conflict["license"]])
        # The reasons begin with one for each conflict, in the same order, and
        # what follows is an undetermined check.
        found = len(output["conflicts"])
        self.assertGreaterEqual(len(output["reasons"]), found)
        for conflict, reason in zip(output["conflicts"], output["reasons"]):
            share = f"{conflict['records']} of {len(records)} records under"
            self.assertIn(f"{share} {conflict['license']}", reason)
            label = self.WHY[conflict["rule"]].split(":")[0]
            self.assertTrue(reason.startswith(label + ": "), reason)
        open_checks = len(output["reasons"]) - found
        want = "finding" if found else "undetermined" if open_checks else "pass"
        self.assertEqual(output["outcome"], want)
        return output

    def rules(self, licenses, use=None, recordist="A. Invented", **more):
        output = self.audit(licenses, use, recordist, **more)
        return [conflict["rule"] for conflict in output["conflicts"]]

    def test_worked_example(self):
        # By hand. Six invented recordings are clipped and passed on in a
        # derived dataset under CC BY-NC-SA 4.0, not for a commercial purpose.
        # The six licence strings name four licences:
        #     IBA-101, IBA-106  CC BY 4.0, once with hyphens
        #     IBA-102, IBA-103  CC BY-NC-SA 4.0, once as an address
        #     IBA-104           CC BY-NC-SA 3.0
        #     IBA-105           CC BY-NC-ND 4.0, as an address
        # Between them the four carry all four conditions. In the adapter's
        # licence chart the row BY is green under BY-NC-SA. A modified copy of
        # BY-NC-SA material may be shared under the same licence in the same
        # version (4.0 to 4.0) or a later one (3.0 to 4.0). ND material may not
        # be shared in modified form at all, so IBA-105 is the one conflict.
        # No use is commercial and every record has a recordist.
        example = SKILLS / self.NAME / "examples"
        data = json.loads(read_utf8(example / "input.json"))
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        want = {
            "outcome": "finding",
            "reasons": [
                "no-derivatives: 1 of 6 records under CC BY-NC-ND 4.0 may not be "
                "shared in modified form"
            ],
            "license_counts": {
                "CC BY 4.0": 2,
                "CC BY-NC-ND 4.0": 1,
                "CC BY-NC-SA 3.0": 1,
                "CC BY-NC-SA 4.0": 2,
            },
            "unrecognized_records": 0,
            "conditions": {
                "attribution": True,
                "non_commercial": True,
                "no_derivatives": True,
                "share_alike": True,
            },
            "conflicts": [
                {"rule": "modified-sharing", "license": "CC BY-NC-ND 4.0", "records": 1}
            ],
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        # The committed output was written from the same derivation.
        self.assertEqual(json.loads(read_utf8(example / "output.json")), want)

    def test_identifier_and_url_forms_normalize_to_one_value(self):
        # By hand: the abbreviation and the canonical URL are on the deed of
        # each licence. Every string of a list names the licence of its key.
        forms = {
            "CC BY-NC-SA 4.0": [
                "CC BY-NC-SA 4.0",
                "cc by-nc-sa 4.0",
                "Cc By-Nc-Sa 4.0",
                "CC-BY-NC-SA-4.0",
                "cc-by-nc-sa 4.0",
                "  CC  BY-NC-SA\t4.0 ",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/",
                "https://creativecommons.org/licenses/by-nc-sa/4.0",
                "http://creativecommons.org/licenses/by-nc-sa/4.0/",
                "//creativecommons.org/licenses/by-nc-sa/4.0/",
                "https://www.creativecommons.org/licenses/by-nc-sa/4.0/",
                "HTTPS://CreativeCommons.org/licenses/BY-NC-SA/4.0/",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.en",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.pt-br",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en",
            ],
            "CC BY 2.5": [
                "CC BY 2.5",
                "CC-BY-2.5",
                "//creativecommons.org/licenses/by/2.5/",
            ],
            "CC0 1.0": [
                "CC0 1.0",
                "cc0 1.0",
                "CC0-1.0",
                "https://creativecommons.org/publicdomain/zero/1.0/",
                "//creativecommons.org/publicdomain/zero/1.0/deed.en",
                "https://creativecommons.org/publicdomain/zero/1.0/legalcode.en",
            ],
        }
        for name, strings in forms.items():
            for string in strings:
                with self.subTest(string=string):
                    output = self.audit([string])
                    self.assertEqual(output["license_counts"], {name: 1})
                    self.assertEqual(output["unrecognized_records"], 0)
        strings = [string for group in forms.values() for string in group]
        output = self.audit(strings)
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["license_counts"],
            {"CC BY 2.5": 3, "CC BY-NC-SA 4.0": 16, "CC0 1.0": 6},
        )
        # The outbound licence is read the same way: under each form of
        # CC BY-NC-SA 4.0 a modified copy of BY-NC-SA 4.0 material may be shared.
        for string in forms["CC BY-NC-SA 4.0"]:
            with self.subTest(outbound=string):
                output = self.audit(
                    ["CC BY-NC-SA 4.0"], self.ADAPT, outbound_license=string
                )
                self.assert_outcome(output, "pass")

    def test_versions_are_kept_apart(self):
        # By hand: 24 licences in four versions and CC0 1.0 are 25 values, each
        # given once as an abbreviation and once as an address.
        names = [cc_name(kind, version) for kind, version in cc_licenses()]
        self.assertEqual(len(set(names)), 25)
        addresses = [
            "https://creativecommons.org/publicdomain/zero/1.0/"
            if kind == "PD"
            else f"https://creativecommons.org/licenses/{kind.lower()}/{version}/"
            for kind, version in cc_licenses()
        ]
        output = self.audit(names + addresses)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {name: 2 for name in sorted(names)})
        self.assertEqual(output["unrecognized_records"], 0)
        # Two versions of one licence are two entries.
        output = self.audit(["CC BY-SA 3.0", "CC BY-SA 4.0", "CC BY-SA 3.0"])
        self.assertEqual(
            output["license_counts"], {"CC BY-SA 3.0": 2, "CC BY-SA 4.0": 1}
        )

    def test_public_domain_dedication_carries_no_conditions(self):
        # By hand, from the deed of CC0 1.0: "You can copy, modify, distribute
        # and perform the work, even for commercial purposes, all without
        # asking permission." No use conflicts, and no recordist is needed.
        for commercial, modify, share in product([False, True], repeat=3):
            use = {"commercial": commercial, "modify": modify, "redistribute": share}
            with self.subTest(use=use):
                output = self.audit(["CC0 1.0", "CC0-1.0"], use, recordist=None)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["conflicts"], [])
                self.assertEqual(
                    output["conditions"], dict.fromkeys(self.CONDITIONS, False)
                )
        # The row PD of the adapter's licence chart is green throughout.
        for kind, version in cc_licenses():
            out = cc_name(kind, version)
            with self.subTest(outbound=out):
                use = {"commercial": True, "modify": True, "redistribute": True}
                output = self.audit(["CC0 1.0"], use, None, outbound_license=out)
                self.assert_outcome(output, "pass")

    def test_combined_conditions(self):
        # By hand, from the list "Under the following terms" of each deed:
        # attribution, non-commercial, no-derivatives, share-alike.
        terms = {
            "BY": (True, False, False, False),
            "BY-SA": (True, False, False, True),
            "BY-NC": (True, True, False, False),
            "BY-NC-SA": (True, True, False, True),
            "BY-ND": (True, False, True, False),
            "BY-NC-ND": (True, True, True, False),
        }
        for kind, version in product(terms, CC_VERSIONS):
            with self.subTest(kind=kind, version=version):
                output = self.audit([cc_name(kind, version)])
                self.assertEqual(
                    output["conditions"], dict(zip(self.CONDITIONS, terms[kind]))
                )
        # A condition holds for the set when any record carries it.
        for licenses, want in [
            (["CC BY 4.0", "CC0 1.0"], (True, False, False, False)),
            (["CC BY-SA 3.0", "CC BY-NC-ND 2.5"], (True, True, True, True)),
            (["CC BY-NC 2.0", "CC BY 4.0", "CC BY-ND 4.0"], (True, True, True, False)),
            (["CC BY-NC-SA 4.0", "CC BY-SA 4.0"], (True, True, False, True)),
            (["CC0 1.0"], (False, False, False, False)),
            # A record without a recognized licence adds no condition.
            ([None, "All rights reserved"], (False, False, False, False)),
            ([None, "CC BY-ND 3.0"], (True, False, True, False)),
        ]:
            with self.subTest(licenses=licenses):
                output = self.audit(licenses)
                self.assertEqual(
                    output["conditions"], dict(zip(self.CONDITIONS, want))
                )

    def test_pass(self):
        # By hand: each case names the rule of the sources that clears it.
        every = [cc_name(kind, version) for kind, version in cc_licenses()]
        without_nd = [name for name in every if "-ND" not in name]
        without_nc = [name for name in every if "-NC" not in name]
        without_sa = [name for name in without_nd if "-SA" not in name]
        without_sa_or_nc = [name for name in without_sa if "-NC" not in name]
        commercial = {"commercial": True, "modify": True, "redistribute": True}
        for label, licenses, use, more in [
            # A use that is not commercial, with nothing changed or passed on,
            # meets every licence, also without a recordist.
            ("private use", every, self.PRIVATE, {"recordist": None}),
            # A changed copy that is not passed on: every licence without ND,
            # and the ND licences of version 4.0.
            (
                "private modification",
                without_nd + ["CC BY-ND 4.0", "CC BY-NC-ND 4.0"],
                {**self.PRIVATE, "modify": True},
                {"recordist": None},
            ),
            # Unmodified copies passed on are a collection. Without a licence
            # for the collection, every licence without NC allows it: the
            # table closes no licence of a collection to those originals.
            ("collection", without_nc, self.COLLECT, {}),
            (
                "collection, null",
                without_nc,
                self.COLLECT,
                {"outbound_license": None},
            ),
            (
                "non-commercial collection",
                every,
                self.COLLECT,
                {"outbound_license": "CC BY-NC 4.0"},
            ),
            (
                "commercial collection",
                without_nc,
                {**self.COLLECT, "commercial": True},
                {"outbound_license": "CC BY 4.0"},
            ),
            # Modified copies under CC BY-NC-SA 4.0: BY, BY-NC and CC0 material
            # are green in the chart, and BY-NC-SA material of any version may
            # move to version 4.0.
            (
                "adaptation under CC BY-NC-SA 4.0",
                [name for name in without_nd if "BY-SA" not in name],
                self.ADAPT,
                {"outbound_license": "CC BY-NC-SA 4.0"},
            ),
            # The row PD of the chart is green throughout, so for CC0 material
            # the outbound licence may stay open.
            ("adaptation, no outbound licence", ["CC0 1.0"], self.ADAPT, {}),
            # BY material is green under every licence but CC0.
            (
                "adaptation of BY material under CC BY 4.0",
                without_sa_or_nc,
                self.ADAPT,
                {"outbound_license": "CC BY 4.0"},
            ),
            (
                "commercial adaptation under CC BY-SA 4.0",
                [name for name in without_nc if "-ND" not in name],
                commercial,
                {"outbound_license": "CC BY-SA 4.0"},
            ),
        ]:
            with self.subTest(label):
                output = self.audit(licenses, use, **more)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["conflicts"], [])
                self.assertEqual(output["unrecognized_records"], 0)

    def test_finding_for_commercial_use_of_non_commercial_material(self):
        # By hand: NC material may not be used for a commercial purpose,
        # whether or not it is changed or passed on.
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            for modify, share in product([False, True], repeat=2):
                use = {"commercial": True, "modify": modify, "redistribute": share}
                with self.subTest(name=name, use=use):
                    rules = self.rules([name], use)
                    self.assertEqual("commercial-use" in rules, "-NC" in name)
        output = self.audit(
            ["CC BY-NC 4.0", "CC BY 4.0", "CC BY-NC 4.0", "CC BY-NC-ND 3.0"],
            {**self.PRIVATE, "commercial": True},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["conflicts"],
            [
                self.conflict("commercial-use", "CC BY-NC 4.0", 2),
                self.conflict("commercial-use", "CC BY-NC-ND 3.0", 1),
            ],
        )
        self.assertEqual(
            output["reasons"],
            [
                "non-commercial: 2 of 4 records under CC BY-NC 4.0 may not be used "
                "for a commercial purpose",
                "non-commercial: 1 of 4 records under CC BY-NC-ND 3.0 may not be "
                "used for a commercial purpose",
            ],
        )
        # The same manifest without a commercial purpose passes.
        self.assert_outcome(self.audit(["CC BY-NC 4.0", "CC BY 4.0"]), "pass")

    def test_finding_for_modified_no_derivatives_material(self):
        # By hand. A modified copy of ND material may not be shared, in any
        # version. Kept to oneself it is permitted by version 4.0 and by no
        # earlier version. An unmodified copy may be shared.
        for kind, version in product(("BY-ND", "BY-NC-ND"), CC_VERSIONS):
            name = cc_name(kind, version)
            with self.subTest(name=name):
                self.assertEqual(self.rules([name], self.ADAPT), ["modified-sharing"])
                private = self.rules([name], {**self.PRIVATE, "modify": True})
                self.assertEqual(private, [] if version == "4.0" else ["modification"])
                self.assertEqual(self.rules([name], self.COLLECT), [])
                # The outbound licence changes nothing for ND material.
                for out in ("CC BY-NC-ND 4.0", name, "CC0 1.0", "GPL-3.0"):
                    output = self.audit([name], self.ADAPT, outbound_license=out)
                    self.assertEqual(
                        output["conflicts"],
                        [self.conflict("modified-sharing", name, 1)],
                    )
        output = self.audit(
            ["CC BY-NC-ND 2.5", "CC BY-NC-ND 4.0", "CC BY-NC-ND 2.5"],
            {**self.PRIVATE, "modify": True},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "no-derivatives: 2 of 3 records under CC BY-NC-ND 2.5 may not be "
                "modified, shared or not"
            ],
        )
        # By hand: the ND record is the finding, with or without an outbound
        # licence. The BY record is green under CC BY 4.0. Without an outbound
        # licence its check is open, because CC0 is not recommended for it.
        licenses = ["CC BY-ND 4.0", "CC BY 4.0"]
        output = self.audit(licenses, self.ADAPT, outbound_license="CC BY 4.0")
        self.assert_outcome(output, "finding")
        nd = self.reason("modified-sharing", 1, 2, "CC BY-ND 4.0")
        self.assertEqual(output["reasons"], [nd])
        output = self.audit(licenses, self.ADAPT)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [nd, self.NOT_DECLARED.format(1, 2)])

    def test_finding_for_each_cell_of_the_adapters_licence_chart(self):
        # Published table: the 49 cells of the chart above, with every licence
        # in version 4.0 on both sides. A green cell is no conflict. A yellow
        # one is reported as not recommended. A grey one is not allowed; in the
        # two ND rows the conflict is the sharing of a modified copy itself.
        seen = Counter()
        for kind, out_kind in product(CC_CHART, repeat=2):
            name, out = cc_name(kind, "4.0"), cc_name(out_kind, "4.0")
            green, yellow = (cells.split() for cells in CC_CHART[kind])
            if out_kind in green:
                colour, want = "green", []
            elif out_kind in yellow:
                colour, want = "yellow", ["outbound-not-recommended"]
            elif "ND" in kind:
                colour, want = "grey", ["modified-sharing"]
            else:
                colour, want = "grey", ["outbound-not-allowed"]
            seen[colour] += 1
            with self.subTest(original=name, adapter=out):
                output = self.audit([name], self.ADAPT, outbound_license=out)
                self.assertEqual(
                    output["conflicts"],
                    [self.conflict(rule, name, 1) for rule in want],
                )
                self.assert_outcome(output, "finding" if want else "pass")
                if want and "ND" not in kind:
                    self.assertEqual(
                        output["reasons"], [self.reason(want[0], 1, 1, name, out)]
                    )
        # Counted on the page: 18 green, 5 yellow and 26 dark grey cells.
        self.assertEqual(seen, {"green": 18, "yellow": 5, "grey": 26})
        # By hand, the two texts.
        output = self.audit(["CC BY-NC 4.0"], self.ADAPT, outbound_license="CC BY 4.0")
        self.assertEqual(
            output["reasons"],
            [
                "outbound licence: CC BY 4.0 is not recommended for 1 of 1 records "
                "under CC BY-NC 4.0"
            ],
        )
        output = self.audit(
            ["CC BY-SA 4.0", "CC BY-SA 4.0"], self.ADAPT, outbound_license="CC-BY-4.0"
        )
        self.assertEqual(
            output["reasons"],
            [
                "outbound licence: CC BY 4.0 may not be used for 2 of 2 records "
                "under CC BY-SA 4.0"
            ],
        )
        # The chart names no version: the rows that are not share-alike hold
        # for every version of the original and of the adapter's licence.
        for version, out_version in product(CC_VERSIONS, repeat=2):
            with self.subTest(version=version, out_version=out_version):
                out = cc_name("BY-NC", out_version)
                self.assertEqual(
                    self.rules(
                        [cc_name("BY", version), cc_name("BY-NC", version)],
                        self.ADAPT,
                        outbound_license=out,
                    ),
                    [],
                )
                self.assertEqual(
                    self.rules(
                        [cc_name("BY-NC", version)],
                        self.ADAPT,
                        outbound_license=cc_name("BY", out_version),
                    ),
                    ["outbound-not-recommended"],
                )

    def test_share_alike_material_moves_to_the_same_or_a_later_version(self):
        # By hand, from the page "Compatible Licenses": a modified copy of
        # BY-SA or BY-NC-SA material may be shared under the same licence in
        # the same version or a later one, and under no earlier one.
        for kind in ("BY-SA", "BY-NC-SA"):
            for (old, version), (new, out_version) in product(
                enumerate(CC_VERSIONS), repeat=2
            ):
                name, out = cc_name(kind, version), cc_name(kind, out_version)
                with self.subTest(original=name, adapter=out):
                    rules = self.rules([name], self.ADAPT, outbound_license=out)
                    self.assertEqual(
                        rules, [] if new >= old else ["outbound-not-allowed"]
                    )
        # Written out: 3.0 may move to 4.0, and 4.0 may not move back.
        self.assert_outcome(
            self.audit(["CC BY-SA 3.0"], self.ADAPT, outbound_license="CC BY-SA 4.0"),
            "pass",
        )
        output = self.audit(
            ["CC BY-SA 4.0"], self.ADAPT, outbound_license="CC BY-SA 3.0"
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [self.reason("outbound-not-allowed", 1, 1, "CC BY-SA 4.0", "CC BY-SA 3.0")],
        )
        # Share-alike binds a modified copy that is shared, and nothing else.
        for use in (self.PRIVATE, self.COLLECT, {**self.PRIVATE, "modify": True}):
            with self.subTest(use=use):
                output = self.audit(
                    ["CC BY-SA 4.0"], use, outbound_license="CC BY 4.0"
                )
                self.assert_outcome(output, "pass")

    def test_finding_for_non_commercial_material_in_a_commercial_collection(self):
        # Published table of the FAQ ("If I create a collection ..."): every
        # original may go into a collection under BY-NC, BY-NC-SA or BY-NC-ND;
        # into one under BY, BY-SA or BY-ND every original but the three with
        # NC. By hand, the originals with a green cell in the commercial column:
        commercial_column = ["PD", "BY", "BY-ND", "BY-SA"]
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            for out_kind in ("BY", "BY-SA", "BY-ND", "BY-NC", "BY-NC-SA", "BY-NC-ND"):
                out = cc_name(out_kind, "4.0")
                allowed = "NC" in out_kind or kind in commercial_column
                with self.subTest(original=name, collection=out):
                    rules = self.rules([name], self.COLLECT, outbound_license=out)
                    want = [] if allowed else ["commercial-collection"]
                    self.assertEqual(rules, want)
        output = self.audit(
            ["CC BY-NC-SA 4.0", "CC BY 4.0"], self.COLLECT, outbound_license="CC BY 4.0"
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "non-commercial: 1 of 2 records under CC BY-NC-SA 4.0 may not go "
                "into a CC BY 4.0 collection"
            ],
        )

    def test_finding_for_two_share_alike_licences_in_one_modified_set(self):
        # By hand: BY-SA material must stay under BY-SA and BY-NC-SA material
        # under BY-NC-SA, so no single outbound licence fits both, whatever it
        # is. Without a declared licence that is a finding, not an open check.
        licenses = ["CC BY-SA 4.0", "CC BY-NC-SA 3.0", "CC BY-SA 4.0", "CC BY 4.0"]
        mixed = [
            self.conflict("mixed-share-alike", "CC BY-NC-SA 3.0", 1),
            self.conflict("mixed-share-alike", "CC BY-SA 4.0", 2),
        ]
        # The BY record fits most outbound licences and not CC0, so its check
        # is open: 1 of 4 records.
        for more in ({}, {"outbound_license": None}):
            with self.subTest(more=more):
                output = self.audit(licenses, self.ADAPT, **more)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["conflicts"], mixed)
                self.assertEqual(
                    output["reasons"],
                    [
                        "share-alike: 1 of 4 records under CC BY-NC-SA 3.0 and "
                        "the records under the other share-alike licence fit no "
                        "single outbound licence",
                        "share-alike: 2 of 4 records under CC BY-SA 4.0 and the "
                        "records under the other share-alike licence fit no single "
                        "outbound licence",
                        self.NOT_DECLARED.format(1, 4),
                    ],
                )
        # An outbound licence that is not recognized leaves the same finding.
        output = self.audit(licenses, self.ADAPT, outbound_license="GPL-3.0")
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"][2:], ['outbound licence: "GPL-3.0" is not recognized']
        )
        self.assertEqual(output["conflicts"], mixed)
        # A recognized one is looked up in the chart, which names the records
        # that it does not fit.
        for out, name, count in [
            ("CC BY-SA 4.0", "CC BY-NC-SA 3.0", 1),
            ("CC BY-NC-SA 4.0", "CC BY-SA 4.0", 2),
        ]:
            with self.subTest(outbound=out):
                output = self.audit(licenses, self.ADAPT, outbound_license=out)
                self.assertEqual(
                    output["conflicts"],
                    [self.conflict("outbound-not-allowed", name, count)],
                )
        # Two versions of one licence are not two licences: the check is open.
        output = self.audit(["CC BY-SA 3.0", "CC BY-SA 4.0"], self.ADAPT)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(2, 2)])
        # Unmodified, or not shared, the two licences sit side by side. By
        # hand: a collection under CC BY-NC 4.0 takes every original.
        for use, more in [
            (self.COLLECT, {"outbound_license": "CC BY-NC 4.0"}),
            (self.PRIVATE, {}),
            ({**self.PRIVATE, "modify": True}, {}),
        ]:
            with self.subTest(use=use):
                self.assert_outcome(self.audit(licenses, use, **more), "pass")

    def test_finding_for_required_attribution_without_a_recordist(self):
        # By hand: attribution is due when the material is shared. Every one
        # of the 24 licences requires it and CC0 does not.
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            with self.subTest(name=name):
                rules = self.rules([name], self.COLLECT, recordist=None)
                self.assertEqual(rules, [] if kind == "PD" else ["missing-recordist"])
                # Not shared, no attribution is due.
                self.assertEqual(self.rules([name], self.PRIVATE, recordist=None), [])
        records = self.records(["CC BY 4.0", "CC BY 4.0", "CC BY 4.0", "CC0 1.0"])
        for number in (0, 2, 3):
            records[number]["recordist"] = None
        output = run(self.NAME, records=records, intended_use=self.COLLECT)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["conflicts"], [self.conflict("missing-recordist", "CC BY 4.0", 2)]
        )
        self.assertEqual(
            output["reasons"],
            [
                "attribution: 2 of 4 records under CC BY 4.0 have no recordist to "
                "credit"
            ],
        )
        # A record whose licence is not known is not known to need a name.
        output = self.audit([None], self.COLLECT, recordist=None)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["conflicts"], [])

    def test_undetermined_for_a_null_licence(self):
        # By hand: no licence is never read as permission, whatever the use.
        # Two of the three records have none. The third is CC0 material, which
        # no use and no outbound licence conflicts with.
        for use in (self.PRIVATE, self.COLLECT, self.ADAPT):
            with self.subTest(use=use):
                output = self.audit(["CC0 1.0", None, None], use)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"], ["licence missing: 2 of 3 records: null"]
                )
                self.assertEqual(output["license_counts"], {"CC0 1.0": 1})
                self.assertEqual(output["unrecognized_records"], 2)
                self.assertEqual(output["conflicts"], [])
        for use in (self.PRIVATE, self.COLLECT):
            with self.subTest(use=use):
                output = self.audit(["CC BY 4.0", None, None], use)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"], ["licence missing: 2 of 3 records: null"]
                )
                self.assertEqual(output["license_counts"], {"CC BY 4.0": 1})
                self.assertEqual(output["unrecognized_records"], 2)
                self.assertEqual(output["conflicts"], [])
        output = self.audit([None])
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["license_counts"], {})
        self.assertEqual(output["unrecognized_records"], 1)

    def test_undetermined_for_an_unrecognized_string(self):
        # By hand: none of these is one of the 25 values whose deed was read.
        strings = [
            "All rights reserved",
            "GPL-3.0",
            "Creative Commons Attribution 4.0",
            # A licence without the letters CC, and one with more than a name.
            "BY-NC-SA 4.0",
            "CC BY-NC-SA 4.0 International",
            # Versions that were not read or do not exist.
            "CC BY-SA 1.0",
            "CC BY 5.0",
            "CC BY 4",
            "CC BY 4.0.1",
            "CC0 2.0",
            # Elements in an order or a mix that no licence has.
            "CC BY-SA-NC 4.0",
            "CC BY-ND-SA 4.0",
            "CC NC 4.0",
            # A ported licence, the Public Domain Mark, another site.
            "https://creativecommons.org/licenses/by/3.0/us/",
            "https://creativecommons.org/publicdomain/mark/1.0/",
            "https://example.org/licenses/by/4.0/",
            "https://creativecommons.org/licenses/by/4.0/extra",
            # An address without the two slashes, and one with a query string,
            # as the licence chooser of Creative Commons writes it.
            "creativecommons.org/licenses/by/4.0/",
            "https://creativecommons.org/licenses/by/4.0/?ref=chooser-v1",
        ]
        for string in strings:
            with self.subTest(string=string):
                output = self.audit([string, "CC BY 4.0"])
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [
                        "licence not recognized: 1 of 2 records: "
                        + json.dumps(string)
                    ],
                )
                self.assertEqual(output["license_counts"], {"CC BY 4.0": 1})
                self.assertEqual(output["unrecognized_records"], 1)
        # Each string is named once, as it was first written.
        output = self.audit(["GPL-3.0", "CC BY 4.0", "unknown", "GPL-3.0"])
        self.assertEqual(
            output["reasons"],
            ['licence not recognized: 3 of 4 records: "GPL-3.0", "unknown"'],
        )
        self.assertEqual(output["unrecognized_records"], 3)

    def test_undetermined_for_a_string_without_a_version(self):
        # By hand: each names one of the six licences or CC0, and no version.
        for string in (
            "CC BY-NC-SA",
            "cc-by",
            "CC BY-ND",
            "CC0",
            "https://creativecommons.org/licenses/by-sa/",
            "//creativecommons.org/licenses/by-nc",
            "https://creativecommons.org/publicdomain/zero/",
        ):
            with self.subTest(string=string):
                output = self.audit(["CC BY 4.0", string, "CC BY 3.0"])
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [
                        "licence without a version: 1 of 3 records: "
                        + json.dumps(string)
                    ],
                )
                self.assertEqual(
                    output["license_counts"], {"CC BY 3.0": 1, "CC BY 4.0": 1}
                )
                # The conditions of a licence without a version are not counted.
                self.assertFalse(output["conditions"]["non_commercial"])
                self.assertFalse(output["conditions"]["share_alike"])
        # One reason for each cause, in a fixed order. By hand: of the 6 records
        # two are null, one is not a Creative Commons licence and three have no
        # version, CC BY twice and CC BY-SA once. None is counted under a
        # licence, so all 6 are unrecognized.
        output = self.audit(["CC BY", None, "GPL-3.0", "CC BY-SA", None, "CC BY"])
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [
                "licence missing: 2 of 6 records: null",
                'licence not recognized: 1 of 6 records: "GPL-3.0"',
                'licence without a version: 3 of 6 records: "CC BY", "CC BY-SA"',
            ],
        )
        self.assertEqual(output["license_counts"], {})
        self.assertEqual(output["unrecognized_records"], 6)

    def test_undetermined_for_a_combination_that_is_not_in_the_table(self):
        # By hand: an outbound licence that is not a recognized licence is in
        # neither table, for a modified set and for a collection.
        for out, problem in [
            ("GPL-3.0", "is not recognized"),
            ("Free Art License 1.3", "is not recognized"),
            ("CC BY-SA 1.0", "is not recognized"),
            ("CC BY-NC-SA", "is without a version"),
            ("https://creativecommons.org/licenses/by-sa/", "is without a version"),
        ]:
            for use in (self.ADAPT, self.COLLECT):
                with self.subTest(outbound=out, use=use):
                    output = self.audit(
                        ["CC BY 4.0", "CC BY-SA 4.0"], use, outbound_license=out
                    )
                    self.assert_outcome(output, "undetermined")
                    self.assertEqual(
                        output["reasons"],
                        [f"outbound licence: {json.dumps(out)} {problem}"],
                    )
            # Nothing is passed on, so the outbound licence is not looked up.
            with self.subTest(outbound=out, use="private"):
                output = self.audit(["CC BY 4.0"], outbound_license=out)
                self.assert_outcome(output, "pass")
        # The collection table has no column for a collection under CC0.
        for name in ("CC BY 4.0", "CC BY-NC-ND 3.0", "CC0 1.0"):
            with self.subTest(name=name):
                output = self.audit([name], self.COLLECT, outbound_license="CC0 1.0")
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    ["outbound licence: a collection under CC0 1.0 is in no table"],
                )

    def test_undetermined_without_an_outbound_licence(self):
        # By hand, from the adapter's licence chart: a modified copy of
        # share-alike material must be shared under its own licence, CC0 is
        # not recommended for BY material, and the row PD is green throughout.
        # Without a declared licence the check is open for the two BY-NC-SA
        # records and the BY record, 3 of the 4, and not for the CC0 record.
        licenses = ["CC BY-NC-SA 4.0", "CC BY 4.0", "CC BY-NC-SA 2.5", "CC0 1.0"]
        counts = {
            "CC BY 4.0": 1,
            "CC BY-NC-SA 2.5": 1,
            "CC BY-NC-SA 4.0": 1,
            "CC0 1.0": 1,
        }
        # Absent and null mean the same.
        for more in ({}, {"outbound_license": None}):
            with self.subTest(more=more):
                output = self.audit(licenses, self.ADAPT, **more)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(3, 4)])
                self.assertEqual(output["conflicts"], [])
                # What could be computed is still returned.
                self.assertEqual(output["license_counts"], counts)
                self.assertTrue(output["conditions"]["share_alike"])
                # By hand, from the collection table: unmodified copies go into
                # a collection under any licence, but the NC originals not
                # into one under BY, BY-SA or BY-ND. Open for the two NC
                # records.
                output = self.audit(licenses, self.COLLECT, **more)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(2, 4)])
        # Declared, the same manifest passes.
        for use in (self.ADAPT, self.COLLECT):
            with self.subTest(use=use):
                output = self.audit(licenses, use, outbound_license="CC BY-NC-SA 4.0")
                self.assert_outcome(output, "pass")
        # Nothing is passed on, so no outbound licence is needed.
        for use in (self.PRIVATE, {**self.PRIVATE, "modify": True}):
            with self.subTest(use=use):
                self.assert_outcome(self.audit(licenses, use), "pass")
        # By hand: one BY-NC record. The chart marks CC BY 4.0 as permitted and
        # not recommended for a modified copy of it, and the collection table
        # closes a CC BY 4.0 collection to it. So the outcome hangs on the
        # outbound licence, and without one it is not a pass.
        for use, rule in [
            (self.ADAPT, "outbound-not-recommended"),
            (self.COLLECT, "commercial-collection"),
        ]:
            with self.subTest(use=use):
                output = self.audit(["CC BY-NC 4.0"], use)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(1, 1)])
                rules = self.rules(["CC BY-NC 4.0"], use, outbound_license="CC BY 4.0")
                self.assertEqual(rules, [rule])
        # An outbound licence that is not recognized is named as that, and
        # the records are not counted a second time.
        output = self.audit(["CC BY-NC 4.0"], self.ADAPT, outbound_license="GPL-3.0")
        self.assertEqual(
            output["reasons"], ['outbound licence: "GPL-3.0" is not recognized']
        )

    def test_finding_takes_precedence_over_undetermined(self):
        # By hand: one NC record meets a commercial purpose, and one record has
        # no licence. The finding is named first.
        output = self.audit(
            [None, "CC BY-NC 4.0"], {**self.PRIVATE, "commercial": True}
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason("commercial-use", 1, 2, "CC BY-NC 4.0"),
                self.NO_LICENSE.format(1, 2),
            ],
        )
        self.assertEqual(output["unrecognized_records"], 1)
        # Every kind of open check next to two findings. By hand: the modified
        # set is sold, so the one NC record conflicts with that and the one ND
        # record with being shared in modified form. Of the 6 records one has
        # no licence, one a string that is not recognized and one no version.
        # No outbound licence is declared, which leaves the check open for the
        # share-alike record and for the NC record, 2 of the 6. The ND record
        # is a finding under any outbound licence.
        output = self.audit(
            ["CC BY-SA 4.0", "unknown", "CC BY-NC 3.0", None, "CC BY", "CC BY-ND 4.0"],
            {"commercial": True, "modify": True, "redistribute": True},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason("commercial-use", 1, 6, "CC BY-NC 3.0"),
                self.reason("modified-sharing", 1, 6, "CC BY-ND 4.0"),
                self.NO_LICENSE.format(1, 6),
                'licence not recognized: 1 of 6 records: "unknown"',
                'licence without a version: 1 of 6 records: "CC BY"',
                self.NOT_DECLARED.format(2, 6),
            ],
        )
        # One record can break several rules; they are listed licence by
        # licence, in the order of the names. By hand, with 1 record each: the
        # BY-NC record is sold, goes out under CC BY 4.0, which the chart
        # permits and does not recommend, and has no recordist. The BY-NC-ND
        # record is sold, is shared in modified form and has no recordist.
        records = self.records(["CC BY-NC-ND 3.0", "CC BY-NC 4.0"], None)
        use = {"commercial": True, "modify": True, "redistribute": True}
        output = run(
            self.NAME,
            records=records,
            intended_use={**use, "outbound_license": "CC BY 4.0"},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["conflicts"],
            [
                self.conflict("commercial-use", "CC BY-NC 4.0", 1),
                self.conflict("outbound-not-recommended", "CC BY-NC 4.0", 1),
                self.conflict("missing-recordist", "CC BY-NC 4.0", 1),
                self.conflict("commercial-use", "CC BY-NC-ND 3.0", 1),
                self.conflict("modified-sharing", "CC BY-NC-ND 3.0", 1),
                self.conflict("missing-recordist", "CC BY-NC-ND 3.0", 1),
            ],
        )

    def test_every_licence_and_use_against_an_independent_reading(self):
        # Independent calculation: expected_rules above works on the element
        # names and on the chart as it is on the page. Every licence is run
        # under every use and every outbound licence, one record at a time.
        analyze = load(self.NAME)
        cases = 0
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            for commercial, modify, share in product([False, True], repeat=3):
                for out in [None] + cc_licenses():
                    use = {
                        "commercial": commercial,
                        "modify": modify,
                        "redistribute": share,
                        "outbound_license": out and cc_name(*out),
                    }
                    output = analyze(
                        {"records": self.records([name]), "intended_use": use}
                    )
                    rules, open_checks = expected_rules(
                        kind, version, commercial, modify, share, out
                    )
                    got = [conflict["rule"] for conflict in output["conflicts"]]
                    self.assertEqual(got, rules, (name, use))
                    self.assertEqual(
                        len(output["reasons"]), len(rules) + open_checks, (name, use)
                    )
                    want = "undetermined" if open_checks else "pass"
                    self.assertEqual(
                        output["outcome"], "finding" if rules else want, (name, use)
                    )
                    self.assertEqual(check_outcome(output), [])
                    cases += 1
        # 25 licences, 8 uses, 25 outbound licences and none.
        self.assertEqual(cases, 25 * 8 * 26)

    def test_malformed_records(self):
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.PRIVATE)
        # An empty list checks nothing, so it is malformed and not a pass.
        for value in ([], None, {}, "IBA-1", 3, good):
            with self.subTest(records=value):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=value, intended_use=use)
        # A record that is not an object.
        for row in (None, "IBA-1", 1, ["IBA-1", "CC BY 4.0", "A. Invented"]):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=[good, row], intended_use=use)
        # A missing key, also one that may be null.
        for key in ("id", "license", "recordist"):
            with self.subTest(lacks=key):
                row = {**good, "id": "IBA-2"}
                del row[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, records=[good, row], intended_use=use)
        # The same identifier twice, as text or as a number.
        for first, second in (("IBA-1", "IBA-1"), (7, 7)):
            with self.subTest(first=first):
                rows = [{**good, "id": first}, {**good, "id": second}]
                with self.assertRaises(ValueError):
                    run(self.NAME, records=rows, intended_use=use)
        for ident in (None, "", "  ", True, 1.5, 7.0, ["IBA-1"], {}):
            with self.subTest(id=ident):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=[{**good, "id": ident}], intended_use=use)
        # A licence or a recordist is text or null, and blank text is neither.
        for value in ("", "  ", 4.0, 4, True, False, ["CC BY 4.0"], {"name": "CC BY"}):
            for key in ("license", "recordist"):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        run(
                            self.NAME,
                            records=[{**good, key: value}],
                            intended_use=use,
                        )
        # A whole number is an identifier, and the number 7 is not the text "7".
        # By hand: three rows under CC BY 4.0, each with an identifier of its own.
        rows = [{**good, "id": 7}, {**good, "id": "7"}, {**good, "id": 0}]
        output = run(self.NAME, records=rows, intended_use=use)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 3})

    def test_malformed_intended_use(self):
        records = self.records(["CC BY 4.0"])
        with self.assertRaises(KeyError):
            run(self.NAME, records=records)
        with self.assertRaises(KeyError):
            run(self.NAME, intended_use=dict(self.PRIVATE))
        with self.assertRaises(KeyError):
            run(self.NAME)
        for value in (None, [], "redistribute", True, 1):
            with self.subTest(intended_use=value):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=records, intended_use=value)
        for key in ("commercial", "modify", "redistribute"):
            with self.subTest(lacks=key):
                use = dict(self.PRIVATE)
                del use[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, records=records, intended_use=use)
            # true or false, and nothing that looks like one.
            for value in (None, "true", "no", "", 1, 0, 1.0, [], [True], {}):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        run(
                            self.NAME,
                            records=records,
                            intended_use={**self.PRIVATE, key: value},
                        )
        # An outbound licence is text or null, also when it is not looked up.
        for value in ("", "  ", 4.0, True, False, ["CC BY 4.0"], {}):
            for use in (self.PRIVATE, self.ADAPT):
                with self.subTest(outbound_license=value, use=use):
                    with self.assertRaises(ValueError):
                        self.audit(["CC BY 4.0"], use, outbound_license=value)

    def test_command_reports_malformed_input(self):
        data = self.case()
        data["records"][3]["id"] = "IBA-101"
        self.assert_command_rejects(data, 'records 4: id "IBA-101" is listed twice')
