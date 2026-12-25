"""Tests for the skills in the data-readiness category.

Each skill has its own class below. Every expected number carries a comment that
names its route: by hand, a published example, or an independent calculation.
"""

import json
import math
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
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
        # loses 1 s every 40000 s, so the drift is -1 / 40000 = -25 ppm.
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
            "worst residual 0.400000 s exceeds max_residual_s 0.250000",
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
        # The same pairs: a worst residual of 0.4 s is within 0.5 s, although one
        # pair is off by a whole second.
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
            "worst residual 1.000000 s exceeds max_residual_s 0.750000",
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
            ("a pair of one", [good, [20000]]),
            ("a pair of three", [good, [20000, 20004, 1]]),
            ("an empty pair", [good, []]),
            ("a pair that is a string", [good, "ab"]),
            ("a pair that is an object", [good, {"a": 1, "b": 2}]),
            ("a pair that is a number", [good, 20000]),
            ("an integer beyond a float", [good, [10**400, 20004]]),
            ("times too large to report", [[0, 0], [1e308, 1e308], [-1e308, 1e308]]),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, pairs=pairs, max_residual_s=0.005)
        with self.assertRaises(KeyError):
            run(self.NAME, max_residual_s=0.005)

    def test_malformed_limit(self):
        for label, limit in [
            ("negative", -0.005),
            ("text", "0.005"),
            ("a boolean", True),
            ("not finite", float("nan")),
            ("a list", [0.005]),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, pairs=self.displaced(), max_residual_s=limit)

    def test_command_reports_malformed_input(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_text('{"pairs": []}', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", "scripts/analyze.py", str(file)],
                cwd=SKILLS / self.NAME,
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Input error: "), result.stderr)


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
    here the normal equations are solved by Cramer's rule.
    """
    points = [[Fraction(v) for v in point] for point in points]
    times = [Fraction(t) for t in times]
    speed = Fraction(speed)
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
        times = [Fraction(data["arrivals_s"][name]) for name in names]
        speed = Fraction(data["sound_speed_m_s"])
        speed_error = Fraction(data["sound_speed_uncertainty_m_s"])
        time_error = Fraction(data["timing_uncertainty_s"])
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
        # The first sensor listed is the reference. Consistent arrivals give the
        # same position whichever it is.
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
            f"arrivals at h1 and h2 differ by 0.900000 s, "
            f"above the largest possible {largest:.6f} s",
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
        self.assert_outcome(output, "finding", "h1 and h2", "h1 and h3", "h1 and h4")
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
        # Without any slack the limit is 1086.116 / 1536 = 0.707107 s.
        data = self.moved(
            "h2", 0.4, timing_uncertainty_s=0, sound_speed_uncertainty_m_s=0
        )
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "above the largest possible 0.707107 s")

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
        # with no slack at all.
        output = run(self.NAME, **self.in_line())
        self.assert_outcome(output, "pass")
        self.assertEqual(output["impossible_pairs"], [])
        self.assertEqual(output["position_m"], [3072.0, 0.0])
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertEqual(output["largest_position_shift_m"], 0.0)

    def test_difference_just_above_the_largest_possible(self):
        # By construction: the arrival at a is 1/1024 s later than sound allows.
        # a is 3728.0 m from c and 3734.1 m from d, which sound covers in 2.43 s,
        # and its arrival trails theirs by 1.38 and 1.19 s.
        data = self.in_line()
        data["arrivals_s"]["a"] += 1 / 1024
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "arrivals at a and b differ by 1.000977 s, "
            "above the largest possible 1.000000 s",
        )
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])
        # Every pair is checked, not only the pairs with the reference sensor.
        data["sensors"] = {name: data["sensors"][name] for name in "cdab"}
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "arrivals at a and b differ")
        self.assertEqual(output["reference_sensor"], "c")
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
            f"worst residual {worst:.6f} s exceeds max_residual_s 0.010000",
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
        # linear solution needs one more.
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
        # The arrival times are consistent to float rounding.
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
        # few for a position.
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
            "arrivals at a and b differ by 2.000000 s, "
            "above the largest possible 1.000000 s",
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
            "exceeds max_residual_s 0.010000",
            "max_position_shift_m is not declared",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_malformed_sensors_and_arrivals(self):
        good = self.case()
        sensors, arrivals = good["sensors"], good["arrivals_s"]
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
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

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
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", "scripts/analyze.py", str(file)],
                cwd=SKILLS / self.NAME,
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Input error: "), result.stderr)
