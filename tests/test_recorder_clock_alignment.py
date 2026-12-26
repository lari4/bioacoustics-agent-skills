"""Tests for the recorder-clock-alignment skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import itertools
import json
import math
import random
import re
from fractions import Fraction

from test_input_checks import InputCheckTests, example_input, module, run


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
    """Offset and drift between two recorder clocks."""

    NAME = "recorder-clock-alignment"
    OUTPUT_KEYS = (
        "outcome reasons span_s offset_at_first_event_s drift_ppm residuals_s "
        "residual_sd_s worst_residual_s"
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
                "residuals_s": [0.0, 0.0, 0.0, 0.0],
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

    def test_residual_of_each_pair(self):
        # By hand, from the derivation in displaced(): the residuals are 0.2,
        # -0.1, -0.4 and 0.3 s, each the time of the other clock less the
        # fitted line. They are fifths and tenths, and the output holds the
        # floats nearest to them. They follow the order of the pairs, not
        # that of the reference times.
        pairs = self.displaced()
        output = run(self.NAME, pairs=pairs, max_residual_s=0.5)
        self.assertEqual(output["residuals_s"], [0.2, -0.1, -0.4, 0.3])
        order = (2, 0, 3, 1)
        output = run(self.NAME, pairs=[pairs[k] for k in order], max_residual_s=0.5)
        self.assertEqual(output["residuals_s"], [-0.4, 0.2, 0.3, -0.1])
        # By hand, as in the test of three pairs below: 0.5, -1 and 0.5 s.
        # The sign is that of the pair: the middle event was timed 1 s
        # earlier than the line gives it.
        output = run(self.NAME, pairs=[[0, 0], [10, 10], [20, 23]])
        self.assertEqual(output["residuals_s"], [0.5, -1.0, 0.5])

    def test_standard_deviation_at_both_ends_of_the_range(self):
        # By hand, with the times in units of s seconds: reference times 0, 1
        # and 2, other times 0, 2 and 2. Mean time 1, mean of the others 4/3,
        # sum of squares 2, sum of products (-1)(-4/3) + 0 + (1)(2/3) = 2, so
        # the slope is 1 and the intercept 1/3. The residuals are -1/3, 2/3
        # and -1/3, their squares sum to 6/9 = 2/3, and the divisor is 3 - 2
        # = 1: the standard deviation is the root of 2/3 and the worst
        # residual 2/3, each times s. The times are the smallest and the
        # largest that the helper reads: 1e-12 s, and 2 * 5e9 s = 1e10 s.
        for s in (1e-12, 1.0, 5e9):
            with self.subTest(s=s):
                pairs = [[0, 0], [s, 2 * s], [2 * s, 2 * s]]
                output = run(self.NAME, pairs=pairs)
                self.assert_outcome(output, "undetermined", "not declared")
                ratio = output["residual_sd_s"] / s
                self.assertAlmostEqual(ratio, math.sqrt(2 / 3), places=12)
                self.assertAlmostEqual(output["worst_residual_s"] / s, 2 / 3, places=12)
                scaled = [r / s for r in output["residuals_s"]]
                for got, wanted in zip(scaled, (-1 / 3, 2 / 3, -1 / 3), strict=True):
                    self.assertAlmostEqual(got, wanted, places=12)

    def test_smallest_residual_that_the_range_allows(self):
        # By hand: three evenly spaced pairs on the line y = x, the last one
        # late by d. The deviations from that line are 0, 0 and d, and with
        # u = -1, 0, 1 their slope is d / 2 and their mean d / 3, so the
        # fitted deviations are -d/6, d/3 and 5d/6 and the residuals d/6,
        # -d/3 and d/6. Their squares sum to d^2 / 6, the divisor is 1, and
        # the standard deviation is d divided by the root of 6. Here d is
        # 4e-28 s, the step between two floats at 2e-12 s: the variance,
        # 2.7e-56 s^2, is a float with all its digits.
        late = math.nextafter(2e-12, 1)
        step = Fraction(str(late)) - Fraction(2, 10**12)
        self.assertEqual(step, Fraction(4, 10**28))
        output = run(self.NAME, pairs=[[0, 0], [1e-12, 1e-12], [2e-12, late]])
        ratio = output["residual_sd_s"] / 4e-28
        self.assertAlmostEqual(ratio, 1 / math.sqrt(6), places=12)
        self.assertAlmostEqual(output["worst_residual_s"] / 4e-28, 1 / 3, places=12)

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
        self.assertAlmostEqual(output["residual_sd_s"], math.sqrt(variance), places=12)
        self.assertAlmostEqual(
            output["worst_residual_s"], float(max(map(abs, residuals))), places=12
        )
        self.assertEqual(output["residuals_s"], [float(r) for r in residuals])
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

    def test_drift_is_rounded_from_the_exact_value(self):
        # By hand: the other clock gains 0.025 s over 1e10 s, from -5e9 s to
        # 5e9 s, so the drift is 0.025 / 1e10 * 1e6 = 0.0000025 ppm, exactly
        # halfway between 0.000002 and 0.000003. The tie goes to the even
        # digit, 0.000002. The float nearest to 0.0000025 lies above the tie
        # and would give 0.000003.
        pairs = [[-5000000000, -5000000000], [5000000000, 5000000000.025]]
        self.assertEqual(run(self.NAME, pairs=pairs)["drift_ppm"], 0.000002)

    def test_finding_for_a_clock_that_does_not_advance(self):
        # By hand. A clock that reads 5 s at every event: slope 0, so the
        # drift is (0 - 1) * 1e6 = -1000000 ppm, the offset at the first event
        # is 5 - 0 = 5 s, and every residual is 0, which a limit of 0 passes.
        # A clock that counts down by 1 s for each second: slope -1, so the
        # drift is (-1 - 1) * 1e6 = -2000000 ppm, and the residuals are 0 too.
        for label, pairs, drift in [
            ("stands still", [[0, 5], [1, 5], [2, 5]], -1000000.0),
            ("runs backwards", [[0, 5], [1, 4], [2, 3]], -2000000.0),
        ]:
            with self.subTest(label):
                output = run(self.NAME, pairs=pairs, max_residual_s=0)
                self.assert_outcome(
                    output,
                    "finding",
                    f"drift_ppm {drift:.6f} is at or below -1000000: "
                    "the other clock does not advance",
                )
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(output["drift_ppm"], drift)
                self.assertEqual(output["offset_at_first_event_s"], 5.0)
                self.assertEqual(output["worst_residual_s"], 0.0)

    def test_a_slow_clock_that_advances_is_not_a_finding(self):
        # By hand: the other clock counts 1 s for every 1000000 s, so the
        # slope is 0.000001 and the drift (0.000001 - 1) * 1e6 = -999999 ppm.
        # All three pairs lie on that line.
        pairs = [[0, 0], [1000000, 1], [2000000, 2]]
        output = run(self.NAME, pairs=pairs, max_residual_s=0)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["drift_ppm"], -999999.0)

    def test_the_drift_is_judged_as_it_is_reported(self):
        # By hand: 0.005 s for every 5e9 s is a slope of 1e-12 and a drift of
        # -1000000 + 0.000001 = -999999.999999 ppm, which six decimals hold,
        # so the rate in the conversion, 1 + drift_ppm / 1e6, stays above 0.
        # 0.002 s for every 5e9 s is a slope of 4e-13 and a drift of
        # -999999.9999996 ppm, reported as -1000000.000000: the conversion
        # would divide by zero, although the slope itself is above zero.
        output = run(self.NAME, pairs=[[0, 0], [5 * 10**9, 0.005], [10**10, 0.01]])
        self.assert_outcome(output, "undetermined", "max_residual_s is not declared")
        self.assertEqual(output["drift_ppm"], -999999.999999)
        self.assertGreater(1 + output["drift_ppm"] / 1e6, 0)
        output = run(self.NAME, pairs=[[0, 0], [5 * 10**9, 0.002], [10**10, 0.004]])
        self.assert_outcome(output, "finding", "drift_ppm -1000000.000000 is at or")
        self.assertEqual(output["drift_ppm"], -1000000.0)

    def test_a_finding_comes_before_the_undetermined_checks(self):
        # By hand: two pairs with the same reading, so the slope is 0 and the
        # drift -1000000 ppm. Two pairs leave no residual, and no limit is
        # declared: both are still named, after the finding.
        output = run(self.NAME, pairs=[[0, 3], [20000, 3]])
        self.assert_outcome(
            output,
            "finding",
            "drift_ppm -1000000.000000 is at or below -1000000",
            "2 pairs",
            "max_residual_s is not declared",
        )
        self.assertEqual(len(output["reasons"]), 3)
        self.assertTrue(output["reasons"][0].startswith("drift_ppm"))
        # The other finding alone. By hand: a clock that reads 7 s at the
        # reference times 0, 10000 and 20000 s and 8 s at 30000 s. Its
        # readings less 7 are the deviations w of displaced(), so the slope
        # is 0.3 s per 10000 s, the residuals are those of displaced(), worst
        # 0.4 s, and the drift is (0.00003 - 1) * 1e6 = -999970 ppm, which is
        # above -1000000.
        pairs = [[10000 * k, 7 + (k == 3)] for k in range(4)]
        output = run(self.NAME, pairs=pairs, max_residual_s=0.25)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.400000000 s exceeds max_residual_s 0.250000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["drift_ppm"], -999970.0)

    def test_the_conversion_in_skill_md_recovers_the_reference_times(self):
        # The formula under "Interpretation and handoff" in SKILL.md, applied
        # to the worked example, whose pairs lie on one line. By hand for the
        # event k: t_other - t_first - 3 = 20001 * k, and 20001 * k / 1.00005
        # = 20000 * k.
        data = example_input(self.NAME)
        output = run(self.NAME, **data)
        first = min(reference for reference, _ in data["pairs"])
        rate = 1 + output["drift_ppm"] / 1e6
        for reference, other in data["pairs"]:
            shift = other - first - output["offset_at_first_event_s"]
            self.assertAlmostEqual(first + shift / rate, reference, places=6)

    def test_the_numbers_that_the_conversion_takes_are_rounded(self):
        # What "Interpretation and handoff" in SKILL.md says of the formula:
        # the offset of the output is the float nearest to the fitted one
        # and the drift keeps six decimals, so a time converted with them
        # can be off the fitted line, and the line fitted again in exact
        # arithmetic converts without that difference.
        # By hand, for the pairs of the fifth external review: each time of
        # the other clock is its reference time plus 1700000000 - 0.0000001
        # s, since 1.00001 - 1.0000101 and 2 - 2.0000001 are both -0.0000001.
        # So the rate is 1, the residuals are 0 and the offset is
        # 1699999999.9999999 s. Floats of that size are 2**-22 s apart,
        # about 0.00000024 s, and 1700000000 is one of them, so it is the
        # float nearest to the offset, 0.0000001 s above it. The formula
        # then gives 0.0000001 + (1700000002 - 0.0000001 - 1700000000) / 1
        # = 2 s for the last pair, 0.0000001 s before its reference time.
        pairs = [
            [1e-7, 1700000000],
            [1.0000101, 1700000001.00001],
            [2.0000001, 1700000002],
        ]
        output = run(self.NAME, pairs=pairs, max_residual_s=0)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["offset_at_first_event_s"], 1700000000.0)
        self.assertEqual(output["drift_ppm"], 0.0)
        self.assertEqual(output["residuals_s"], [0.0, 0.0, 0.0])
        self.assertEqual(math.ulp(1700000000.0), 2**-22)
        first = Fraction("0.0000001")
        rate = 1 + Fraction(str(output["drift_ppm"])) / 10**6
        shown = Fraction(str(output["offset_at_first_event_s"]))
        converted = first + (1700000002 - first - shown) / rate
        self.assertEqual(converted, 2)
        self.assertEqual(Fraction("2.0000001") - converted, Fraction(1, 10**7))
        # Independent calculation: exact_line() fits the line again in
        # fractions, and with its offset and rate the formula returns the
        # reference time of each pair exactly.
        intercept, slope, residuals = exact_line(pairs)
        self.assertEqual(intercept, Fraction("1699999999.9999999"))
        self.assertEqual((slope, residuals), (1, [0, 0, 0]))
        for reference, other in pairs:
            again = first + (Fraction(str(other)) - first - intercept) / slope
            self.assertEqual(again, Fraction(str(reference)))
        # On generated lines with other drifts, spans and offsets, also
        # between a clock at 0 and one in epoch seconds: no float is nearer
        # to the offset of exact_line() than the one in the output, and the
        # drift of the output is within half of its last decimal, 0.0000005
        # ppm, of the exact one.
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        rng = random.Random(10)
        for _ in range(200):
            span = rng.choice([10, 86400, 2 * 10**6, 10**9, 8 * 10**9])
            rate = 1 + Fraction(rng.randrange(-(10**9), 10**9), 10**15)
            offset = Fraction(rng.randrange(-5000, 5000), 1000)
            offset += rng.choice([0, 0, self.START])
            pairs = [[x, float(offset + rate * x)] for x in (0, span // 2, span)]
            output = analyze({"pairs": pairs})
            intercept, slope, _ = exact_line(pairs)
            shown = output["offset_at_first_event_s"]
            for other in (
                math.nextafter(shown, -math.inf),
                math.nextafter(shown, math.inf),
            ):
                self.assertLessEqual(
                    abs(Fraction(shown) - intercept), abs(Fraction(other) - intercept)
                )
            drift = Fraction(str(output["drift_ppm"]))
            self.assertEqual(drift, round(drift, 6))
            self.assertLessEqual(abs(drift - (slope - 1) * 10**6), Fraction(5, 10**7))

    def test_same_result_for_the_pairs_in_every_order(self):
        # Independent calculation: exact_line() for the pairs of displaced(),
        # whose residuals are derived by hand there. Every order of the four
        # pairs gives the same outcome and the same numbers, and the
        # residual of a pair stays with that pair.
        pairs = self.displaced()
        offset, slope, residuals = exact_line(pairs)
        by_pair = {tuple(pair): float(r) for pair, r in zip(pairs, residuals)}
        self.assertEqual(list(by_pair.values()), [0.2, -0.1, -0.4, 0.3])
        for limit, outcome in (
            (0.4, "pass"),
            (0.39, "finding"),
            (None, "undetermined"),
        ):
            for order in itertools.permutations(pairs):
                output = run(self.NAME, pairs=list(order), max_residual_s=limit)
                self.assert_outcome(output, outcome)
                self.assertEqual(output["offset_at_first_event_s"], float(offset))
                self.assertEqual(output["drift_ppm"], float((slope - 1) * 10**6))
                self.assertEqual(output["worst_residual_s"], 0.4)
                wanted = [by_pair[tuple(pair)] for pair in order]
                self.assertEqual(output["residuals_s"], wanted)
        # Twelve pairs with times of many digits, in 200 random orders.
        rng = random.Random(11)
        pairs = [
            [
                self.START + 977.3 * k + rng.random(),
                self.START + 977.4 * k + rng.random(),
            ]
            for k in range(12)
        ]
        offset, slope, residuals = exact_line(pairs)
        by_pair = {tuple(pair): float(r) for pair, r in zip(pairs, residuals)}
        worst = max(abs(r) for r in residuals)
        # The limit is the float nearest to the worst residual, which is a
        # finding only if that float is below the residual itself.
        limit = float(worst)
        outcome = "finding" if worst > Fraction(str(limit)) else "pass"
        deviation = math.sqrt(sum(r * r for r in residuals) / (len(pairs) - 2))
        for _ in range(200):
            order = rng.sample(pairs, len(pairs))
            output = run(self.NAME, pairs=order, max_residual_s=limit)
            self.assert_outcome(output, outcome)
            self.assertEqual(output["offset_at_first_event_s"], float(offset))
            self.assertEqual(output["drift_ppm"], float(round((slope - 1) * 10**6, 6)))
            self.assertEqual(output["worst_residual_s"], limit)
            self.assertEqual(output["residual_sd_s"], deviation)
            self.assertEqual(
                output["residuals_s"], [by_pair[tuple(pair)] for pair in order]
            )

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
        self.assertIsNone(output["residuals_s"])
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
                    "residuals_s",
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
            ("times beyond the range", [[0, 0], [1e308, 1e308], [-1e308, 1e308]]),
            ("a time nested deeply", [good, [20000, self.nested(list)]]),
            ("a pair nested deeply", [good, self.nested(dict)]),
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

    @staticmethod
    def nested(kind, depth=100000):
        """Return lists in lists, or objects in objects, deeper than Python prints."""
        value = kind()
        for _ in range(depth):
            value = [value] if kind is list else {"a": value}
        return value

    def test_times_at_both_ends_of_the_range(self):
        # By construction: three pairs on the line y = x have a span of twice
        # the largest time, an offset of 0, a drift of 0 and no residual. The
        # largest time that is read is 1e10 s, and the smallest one that is
        # not 0 is 1e-12 s.
        for size in (1e10, 10**10, 1e-12, 1767225600.5):
            with self.subTest(size=size):
                pairs = [[0, 0], [size, size], [-size, -size]]
                output = run(self.NAME, pairs=pairs, max_residual_s=0)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["span_s"], 2 * size)
                self.assertEqual(output["offset_at_first_event_s"], 0.0)
                self.assertEqual(output["drift_ppm"], 0.0)
                self.assertEqual(output["residual_sd_s"], 0.0)
        # A zero of either sign is a time.
        output = run(self.NAME, pairs=[[-0.0, 0], [1, 1], [2, 2]], max_residual_s=0)
        self.assert_outcome(output, "pass")
        # The first numbers outside the range: the next float on either side,
        # the next whole number, and sizes that no recording has.
        message = (
            "^pair 2: each time must be a number that is 0, "
            "or from 1e-12 to 1e10 in size$"
        )
        for time in (
            math.nextafter(1e10, math.inf),
            10**10 + 1,
            -math.nextafter(1e10, math.inf),
            math.nextafter(1e-12, 0),
            -math.nextafter(1e-12, 0),
            5.5e-17,
            1e-200,
            5e-324,
            1e11,
            1.8e12,
            1e200,
        ):
            for place in (0, 1):
                with self.subTest(time=time, place=place):
                    pair = [1, 1]
                    pair[place] = time
                    with self.assertRaisesRegex(ValueError, message):
                        run(self.NAME, pairs=[[0, 0], pair, [2, 2]], max_residual_s=1)

    def test_limit_at_both_ends_of_the_range(self):
        # By hand, in the derivation of displaced(): the worst residual is
        # 0.4 s. It is above the smallest limit that is not 0, 1e-12 s, and
        # below the largest, 1e10 s.
        for limit, outcome in ((1e-12, "finding"), (1e10, "pass"), (10**10, "pass")):
            with self.subTest(limit=limit):
                output = run(self.NAME, pairs=self.displaced(), max_residual_s=limit)
                self.assert_outcome(output, outcome)
        message = (
            "^max_residual_s must be a number that is 0, or from 1e-12 to 1e10 in size$"
        )
        for limit in (
            math.nextafter(1e10, math.inf),
            10**10 + 1,
            math.nextafter(1e-12, 0),
            1e-13,
            5e-324,
            1e308,
            -1e11,
        ):
            with self.subTest(limit=limit):
                with self.assertRaisesRegex(ValueError, message):
                    run(self.NAME, pairs=self.displaced(), max_residual_s=limit)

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
            ("a list nested deeply", self.nested(list)),
            ("an object nested deeply", self.nested(dict)),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, "^max_residual_s must"):
                    run(self.NAME, pairs=self.displaced(), max_residual_s=limit)

    def test_command_reads_the_file_strictly(self):
        # docs/skill-contract.md, "Helper": load(), which the command calls,
        # refuses a number that a float does not hold and a key that one
        # object holds twice, before a check of the helper sees either.
        # By construction: three pairs of the line of the worked example,
        # 3 s ahead and gaining 1 s every 20000 s, so every residual is 0.
        read, analyze = (module(self.NAME)[key] for key in ("load", "analyze"))
        form = '{"pairs": [[%s, 3], [20000, %s], [40000, 40005]], "max_residual_s": %s}'
        good = form % (0, 20004, 0.005)
        self.assert_outcome(analyze(read(good)), "pass")
        self.assertEqual(read(good), json.loads(good))
        # The fifth external review: json.loads reads a limit of -1e-400 as
        # a zero, which the residuals of 0 s do not exceed, so the negative
        # limit gave a pass. By hand: 1e-400 is below the smallest float and
        # is read as 0, 1e400 is above the largest and is read as infinity,
        # and a float holds 17 digits at most, so the last 1 of the 20
        # digits is lost.
        review = form % (0, 20004, "-1e-400")
        self.assertEqual(analyze(json.loads(review))["outcome"], "pass")
        numbers = ("-1e-400", "1e-400", "1e400", "-1E+400", "20004.000000000000001")
        self.assertEqual(float(numbers[-1]), 20004.0)
        for number in numbers:
            for place, text in [
                ("a reference time", form % (number, 20004, 0.005)),
                ("a time of the other clock", form % (0, number, 0.005)),
                ("the limit", form % (0, 20004, number)),
            ]:
                with self.subTest(place=place, number=number):
                    message = f"^a float does not hold the number {re.escape(number)}:"
                    with self.assertRaisesRegex(ValueError, message):
                        read(text)
        # A number of 15 digits, epoch seconds with five decimals, is read
        # as it is written, at each place.
        kept = form % ("1767225600.12345", "1767225600.12345", "0.00500000000001")
        self.assertEqual(read(kept), json.loads(kept))
        self.assertEqual(
            Fraction(str(read(kept)["pairs"][0][0])), Fraction(176722560012345, 10**5)
        )
        # A key twice, in either order: json.loads keeps the last one.
        for limits in ('"max_residual_s": -1, ', '"max_residual_s": 0.005, '):
            twice = "{" + limits + good[1:]
            self.assertIn("max_residual_s", json.loads(twice))
            with self.assertRaisesRegex(ValueError, "^an object holds one key twice$"):
                read(twice)
        with self.assertRaisesRegex(ValueError, "^an object holds one key twice$"):
            read(good[:-1] + ', "pairs": []}')

    def test_command_reports_malformed_input(self):
        self.assert_command_rejects({"pairs": []})
