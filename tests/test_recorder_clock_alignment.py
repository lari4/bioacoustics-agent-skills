"""Tests for the recorder-clock-alignment skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import math
from fractions import Fraction

from test_input_checks import InputCheckTests, example_input, run


def exact_line(pairs):
    """Fit a least-squares line in exact fractions, without the helper.

    Return the fitted difference between the clocks at the first reference time,
    the slope and the residuals. The normal equations are solved by Cramer's
    rule, which is another form than the centred sums the helper uses. A time
    is taken as the decimal that was written, which is how SKILL.md says the
    input is read.
    """
    pairs = [[Fraction(str(v)) for v in pair] for pair in pairs]
    first = min(x for x, _ in pairs)
    xs = [x - first for x, _ in pairs]
    ys = [y - first for _, y in pairs]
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
    OUTPUT_KEYS = (
        "outcome reasons span_s offset_at_first_event_s drift_ppm residual_sd_s "
        "worst_residual_s"
    ).split()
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
        data = example_input(self.NAME)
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

    def test_missing_required_keys(self):
        self.assert_requires("pairs")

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
