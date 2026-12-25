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
        # peak, 1 V, which is 0 dB re 1 V: 0 + 180 - 20 = 160 dB for both.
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
                self.assertEqual(output["combined_uncertainty_db"], 0.5)

    def test_finding_for_clipped_samples(self):
        output = run(self.NAME, **self.case(clipped_samples=3))
        self.assert_outcome(
            output, "finding", "clipped_samples is 3: clipping distorts the signal"
        )
        self.assertEqual(len(output["reasons"]), 1)
        # The levels of the worked example are still returned.
        self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])

    def test_finding_for_uncertainty_above_the_limit(self):
        # By hand: the combined uncertainty of the worked example is 0.5 dB.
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
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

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

    def test_input_that_is_not_an_object(self):
        analyze = runpy.run_path(str(SKILLS / self.NAME / "scripts/analyze.py"))[
            "analyze"
        ]
        for value in ([], None, "water", 1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)

    def test_command_prints_the_references(self):
        result = subprocess.run(
            [sys.executable, "-I", "scripts/analyze.py", "examples/input.json"],
            cwd=SKILLS / self.NAME,
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"spl_rms_reference": "dB re 1 µPa"', result.stdout)
        self.assertIn('"sel_reference": "dB re 1 µPa² s"', result.stdout)

    def test_command_reports_malformed_input(self):
        data = self.case(medium="seawater")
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


class AnnotationFormatConversionTests(InputCheckTests):
    """Annotation tables of three programs turned into the shared event format.

    Every expected event is read off an invented table by hand. A value is the
    cell it was copied from. Only the end of an event in a table that covers
    several files is computed: the file offset plus the end less the begin.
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
        self.assertEqual(list(output), self.OUTPUT_KEYS)
        self.assertEqual(output["events"], events)
        for event in output["events"]:
            self.assertEqual(list(event), list(EVENT_KEYS))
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

    def test_finding_for_a_start_at_or_after_the_end(self):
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
        self.assert_outcome(output, "finding", "row 3: end 60.5 s is past the duration")
        self.assertEqual(len(output["reasons"]), 1)

    def test_finding_for_a_frequency_above_half_the_sample_rate(self):
        # Half of 48000 Hz is 24000 Hz.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        for label, low, high, named in [
            ("the high frequency", "1000", "24000.5", "24000.5 Hz"),
            ("the low frequency alone", "30000", "", "30000.0 Hz"),
        ]:
            with self.subTest(label):
                rows = [("1", "2", "1000", "2000"), ("3", "4", low, high)]
                output = self.convert("raven", self.tsv(header, *rows))
                self.assert_outcome(output, "finding", f"row 3: {named} is above half")
                self.assertEqual(len(output["reasons"]), 1)
        output = self.convert("audacity", "1\t2\tsong\n\\\t1000\t24000.5\n")
        self.assert_outcome(output, "finding", "row 1: 24000.5 Hz is above half")

    def test_every_finding_is_named(self):
        # Line 3 disagrees with line 2, line 4 is a point past the duration,
        # and line 2 reaches above half the sample rate.
        first, second = ("1", "1", "2", "30000"), ("1", "1", "3", "30000")
        header = ("Selection", *self.TIMES, "High Freq (Hz)")
        table = self.tsv(header, first, second, ("2", "61", "61", ""))
        output = self.convert("raven", table)
        self.assert_outcome(
            output,
            "finding",
            "rows 2 and 3",
            "row 2: 30000.0 Hz is above half",
            "row 4: start 61.0 s is not before end 61.0 s",
            "row 4: end 61.0 s is past the duration 60 s",
        )
        self.assertEqual(len(output["reasons"]), 4)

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
        # Each table has a good row on line 2 and the bad one on line 3.
        header = (*self.TIMES, "Low Freq (Hz)", "Channel", "File Offset (s)")
        good = ("1", "2", "100", "1", "1")
        for label, bad in [
            ("a word as a time", ("soon", "4")),
            ("a decimal comma", ("3,5", "4")),
            ("a blank time", ("", "4")),
            ("a short row", ("3",)),
            ("a time that is not finite", ("3", "inf")),
            ("a time that is not a number", ("nan", "4")),
            ("a time with an underscore", ("3", "4_0")),
            ("a word as a frequency", ("3", "4", "low")),
            ("a decimal comma in a frequency", ("3", "4", "100,5")),
            ("a word as a channel", ("3", "4", "100", "left")),
            ("a word as a file offset", ("3", "4", "100", "1", "x")),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError) as caught:
                    self.convert("raven", self.tsv(header, good, bad))
                self.assertIn("row 3:", str(caught.exception))
        for label, table, row in [
            ("a header row", "start\tend\tlabel\n1\t2\tsong\n", 1),
            ("a decimal comma", "1\t2\tsong\n3,4\t5,6\tcall\n", 2),
            ("a label line with one cell", "1\t2\tsong\n3\n", 2),
            ("a word as a frequency", "1\t2\tsong\n\\\tlow\t2000\n", 2),
            ("one frequency", "1\t2\tsong\n\\\t1000\n", 2),
            ("frequencies before any label", "\\\t1000\t2000\n1\t2\tsong\n", 1),
            ("two frequency lines", "1\t2\tsong\n\\\t1\t2\n\\\t1\t2\n", 3),
        ]:
            with self.subTest(label, format="audacity"):
                with self.assertRaises(ValueError) as caught:
                    self.convert("audacity", table)
                self.assertIn(f"row {row}:", str(caught.exception))
        for label, bad in [
            ("a word as a time", "3.0,soon,Parus major,Great Tit,0.5,a.wav"),
            ("a word as a score", "3.0,6.0,Parus major,Great Tit,high,a.wav"),
            ("a blank score", "3.0,6.0,Parus major,Great Tit,,a.wav"),
        ]:
            with self.subTest(label, format="birdnet"):
                table = self.BIRDNET_HEADER + self.DETECTION + bad + "\n"
                with self.assertRaises(ValueError) as caught:
                    self.convert("birdnet", table)
                self.assertIn("row 3:", str(caught.exception))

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
            ("a zero sample rate", {"recording": {"sample_rate_hz": 0}}),
            ("a sample rate of nan", {"recording": {"sample_rate_hz": math.nan}}),
            ("a sample rate as text", {"recording": {"sample_rate_hz": "48000"}}),
            ("a label column that is a number", {"label_column": 9}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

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

    def test_input_that_is_not_an_object(self):
        analyze = runpy.run_path(str(SKILLS / self.NAME / "scripts/analyze.py"))[
            "analyze"
        ]
        for value in ([], None, "raven", 1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)

    def test_command_reports_malformed_input(self):
        data = self.case(table=self.table().replace("4.5", "4,5"))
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
        self.assertTrue(result.stderr.startswith("Input error: row 4:"), result.stderr)
