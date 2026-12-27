"""Tests for the score-threshold-calibration skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import decimal
import json
import math
import random
import runpy
import tempfile
import unicodedata
from decimal import Decimal
from fractions import Fraction

from test_input_checks import (
    REAL_NAMES,
    SKILLS,
    InputCheckTests,
    command,
    example_input,
    example_output,
    fault_text,
    is_name,
    load,
    run,
    write_input,
)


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


def decimal_line(rows, digits=50):
    """Return intercept, slope and its standard error as decimals of many digits.

    Written here without the helper: plain Newton steps from zero on the
    scores as supplied, with no centring and no halving, until a step changes
    neither coefficient by more than 1e-40 of its size. The standard error is
    the square root of the slope's entry of the inverse of the information
    matrix. The numbers are right to about 40 digits less those that the
    closeness of the scores costs: scores that agree in their first 8 digits
    cost 16.
    """
    with decimal.localcontext() as context:
        context.prec = digits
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
            small = Decimal("1e-40")
            if abs(da) <= small * (1 + abs(a)) and abs(db) <= small * (1 + abs(b)):
                # The sums are those of the step before, that close.
                return a, b, (h00 / det).sqrt()
    raise AssertionError("the reference fit did not converge")


def decimal_fit(rows, places=9):
    """Return the numbers of decimal_line as floats, rounded to some decimals."""
    return tuple(float(round(v, places)) for v in decimal_line(rows))


def decimal_logit(share):
    """Return ln(share / (1 - share)) of a fraction, as a decimal of 50 digits."""
    with decimal.localcontext() as context:
        context.prec = 50
        return (Decimal(share.numerator) / (share.denominator - share.numerator)).ln()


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
        self.assert_form(output)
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

    def assert_threshold(self, rows, target, output, digits=50):
        """Check a pass against decimal_line, the fit made here in decimals.

        A validated score reaches the target when the fitted probability
        there is at least the target less 0.0000000005, which is compared on
        the log odds. The threshold, read as the number that the output
        prints, must be above every validated score that does not reach the
        target and not above any that does, and the fitted probability at
        the threshold must reach the target in the same sense. Returns the
        score at which the line reaches the target itself.
        """
        a, b, _ = decimal_line(rows, digits)
        limit = decimal_logit(Fraction(str(target)) - Fraction(1, 2 * 10**9))
        scores = sorted({Decimal(str(x)) for x, _ in rows})
        reach = [x for x in scores if a + b * x >= limit]
        self.assertTrue(reach, "no validated score reaches the target")
        self.assert_outcome(output, "pass")
        shown = Decimal(str(output["threshold_score"]))
        self.assertLessEqual(shown, reach[0])
        for x in scores:
            if x < reach[0]:
                self.assertGreater(shown, x)
        self.assertGreaterEqual(a + b * shown, limit)
        self.assertIs(output["target_met_at_lowest_score"], reach[0] == scores[0])
        return (decimal_logit(Fraction(str(target))) - a) / b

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
        data = example_input(self.NAME)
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
        self.assertEqual(example_output(self.NAME), want)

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
        # the fitted probability has a rounding remainder on either side, and
        # the helper compares the two probabilities at nine decimals. With
        # scores a million apart that remainder, taken as a score, is more
        # than nine decimals of a score.
        for scale, low, high in [
            ("logit", (0.1, 1, 1), (1000000.1, 7, 2)),
            ("logit", (0.1, 3, 5), (1000000.0999999989, 5, 3)),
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
        # By hand, for the scores 1 and 3, logit(p) = -2 ln 3 + ln 3 * score
        # with the probability 3/4 at the score 3: a target of 3/4 + e is
        # above that probability by e. With e = 1e-11 that is nothing at nine
        # decimals: a pass at 3. With e = 1e-7 it is: not reached.
        rows = self.rows((1, 1, 3), (3, 3, 1))
        output = self.calibrate(rows, target=0.75 + 1e-11)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 3.0)
        output = self.calibrate(rows, target=0.75 + 1e-7)
        self.assert_outcome(output, "finding", "not reached within")
        self.assertIsNone(output["threshold_score"])
        # A threshold is never above the highest validated score, also not by
        # rounding. By hand: with the highest score at 3.0000000003 the fitted
        # probability there is 3/4, and a target of 3/4 + 8e-11 is above it by
        # nothing at nine decimals, so the target counts as reached at the
        # highest score, and the threshold is that score as it was written.
        # The logit of p rises by 1 / (p * (1 - p)) = 16/3 for each unit of p
        # and the slope is ln 3 to nine digits, so the line itself reaches the
        # target (16/3) * 8e-11 / ln 3 = 3.9e-10 higher, at 3.00000000069.
        # That would be reported as 3.000000001, above every validated score.
        top = 3.0000000003
        output = self.calibrate(self.rows((1, 1, 3), (top, 3, 1)), 0.75 + 8e-11)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], top)
        self.assertEqual(output["score_range"], [1, top])
        # The threshold of such a target is not always the highest score. By
        # hand, with two_score_fit: 1 of 4 is correct at 0 and 3 of 4 at
        # 0.10000000001, so the line reaches the target 0.75 at exactly
        # 0.10000000001, which is 0.1 at nine decimals. That number is above 0
        # and not above the highest score, so it is the first of the three
        # candidates of the rule in SKILL.md that lies between the two scores.
        # The slope is 2 ln 3 / 0.1 = 21.97, so the log odds at 0.1 are below
        # ln 3 by 21.97 * 1e-11 = 2.2e-10 and the fitted probability is below
        # 0.75 by 2.2e-10 * 3/16 = 4.1e-11, less than 0.0000000005: 0.1 passes
        # both tests and is the threshold. It selects the four detections at
        # the highest score, as that score would.
        top = 0.10000000001
        rows = self.rows((0, 1, 3), (top, 3, 1))
        output = self.calibrate(rows, 0.75, scale="confidence")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.1)
        self.assertIs(output["target_met_at_lowest_score"], False)
        self.assertEqual(sum(x >= output["threshold_score"] for x, _ in rows), 4)
        self.assertEqual(output["score_range"], [0, top])

    def test_threshold_at_an_end_of_the_range_is_a_validated_score(self):
        # By hand, with two score values (see two_score_fit): the worked
        # example with its score 3 written as 2.9999999997 has 9 of 10 correct
        # at that score, so a target of 0.9 is reached exactly there. A
        # threshold of 3.0, which is that score rounded to nine decimals,
        # would be above every validated detection and select none of them.
        top = 2.9999999997
        rows = [[top if x == 3 else x, y] for x, y in self.case()["validated"]]
        output = self.calibrate(rows, target=0.9)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["score_range"], [0, top])
        self.assertEqual(output["threshold_score"], top)
        self.assertIs(output["target_met_at_lowest_score"], False)
        # By hand: 1 of 4 is correct at the lowest score, so a target of 0.25
        # is met there already. Written as -0.0000000004 that score is 0 at
        # nine decimals, and the threshold is still the score as written.
        low = -0.0000000004
        rows = [[low if x == 0 else x, y] for x, y in self.case()["validated"]]
        for target in (0.25, 0.1):
            with self.subTest(target=target):
                output = self.calibrate(rows, target=target)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["threshold_score"], low)
                self.assertIs(output["target_met_at_lowest_score"], True)
        # By hand: 2 of 6 are correct at the score -3 and 4 of 11 at
        # -2.9999999997. A target of 4/11 + 1e-10 = 0.363636363736 is above
        # the fitted probability at the highest score by nothing at nine
        # decimals: a pass there. A target of 4/11 + 1e-9 = 0.363636364636 is
        # above it at nine decimals: not reached. The scores are 3e-10 apart,
        # which is nothing at nine decimals of a score, and still the target
        # is not met at the lowest one, where the probability is 1/3.
        rows = self.rows((-3, 2, 4), (-2.9999999997, 4, 7))
        output = self.calibrate(rows, target=0.363636363736)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], -2.9999999997)
        self.assertIs(output["target_met_at_lowest_score"], False)
        output = self.calibrate(rows, target=0.363636364636)
        self.assert_outcome(output, "finding", "not reached within")
        output = self.calibrate(rows, target=0.35)
        self.assert_outcome(output, "pass")
        self.assertIs(output["target_met_at_lowest_score"], False)
        self.assertTrue(-3 <= output["threshold_score"] <= -2.9999999997)
        # Property: a threshold inside the range has nine decimals and lies
        # between the lowest and the highest validated score.
        rows = self.rows((0.1234567891, 1, 3), (0.1234567899, 3, 1))
        for target in (0.3, 0.5, 0.7, 0.74, 0.749999):
            with self.subTest(target=target):
                output = self.calibrate(rows, target=target, scale="confidence")
                self.assert_outcome(output, "pass")
                threshold = output["threshold_score"]
                self.assertTrue(0.1234567891 <= threshold <= 0.1234567899, threshold)

    def test_threshold_selects_the_detections_that_reach_the_target(self):
        # By hand, with two score values (see two_score_fit): the fitted
        # probability at a score is the share correct there, a fraction. A
        # score reaches the target when that share is not below it at nine
        # decimals. Not reached at the higher score: a finding. Else the
        # validated detections at or above the threshold are those of the
        # scores that reach the target, however close the two scores are and
        # however the threshold is rounded.
        rng = random.Random(5)
        seen = set()
        for number in range(300):
            first = rng.choice([0.25, -3, 1.5, 1000000.1])
            gaps = ["0.0000000003", "0.0000000011", "0.0000001", "1", "1000000"]
            gap = rng.choice(gaps)
            second = float(Fraction(str(first)) + Fraction(gap))
            n1, n2 = rng.randint(2, 9), rng.randint(2, 9)
            k1 = rng.randint(1, n1 - 1)
            share2 = rng.choice([k for k in range(1, n2) if k * n1 > k1 * n2] or [0])
            if not share2:
                continue
            shares = Fraction(k1, n1), Fraction(share2, n2)
            near = rng.choice(shares) + Fraction(rng.choice(["0", "1e-10", "-1e-10"]))
            far = rng.choice(shares) + Fraction(rng.choice(["1e-9", "-1e-9", "0.05"]))
            target = float(rng.choice([near, far]))
            rows = self.rows((first, k1, n1 - k1), (second, share2, n2 - share2))
            output = self.calibrate(rows, target=target)
            reach = [round(Fraction(str(target)) - share, 9) <= 0 for share in shares]
            with self.subTest(number, rows=rows, target=target):
                if not reach[1]:
                    self.assert_outcome(output, "finding", "not reached within")
                    seen.add("not reached")
                    continue
                self.assert_outcome(output, "pass")
                threshold = output["threshold_score"]
                self.assertTrue(first <= threshold <= second, threshold)
                self.assertEqual(first >= threshold, reach[0])
                self.assertIs(output["target_met_at_lowest_score"], reach[0])
                seen.add(reach[0])
        self.assertEqual(seen, {"not reached", True, False})

    def test_scores_that_differ_in_the_seventh_decimal(self):
        # By hand, with two score values: 2 of 4 are correct at the score 0.25
        # and 3 of 4 at 0.2500001, so the logits are 0 and ln 3 and the slope
        # is ln 3 / 0.0000001 = 10986122.8866811 for each unit of score. The
        # line passes through the logit 0 at 0.25: intercept -slope / 4. The
        # weights are 4 * 1/4 = 1 and 4 * 3/16 = 3/4: the standard error is
        # the square root of 1 + 4/3, divided by 0.0000001. A target of 0.6
        # has the logit ln 1.5 and is reached ln 1.5 / ln 3 = 0.36907 of the
        # way from 0.25 to 0.2500001, at 0.250000036907, which is 0.250000037
        # at nine decimals. The difference of the two floats is not 0.0000001,
        # so a fit on floats is wrong from the fourth decimal of the slope on.
        slope = math.log(3) * 10**7
        rows = self.rows((0.25, 2, 2), (0.2500001, 3, 1))
        output = self.calibrate(rows, target=0.6, scale="confidence")
        self.assert_outcome(output, "pass")
        error = math.sqrt(7 / 3) * 10**7
        self.assert_fit(output, -slope / 4, slope, error, delta=1e-6)
        self.assertEqual(output["threshold_score"], 0.250000037)
        # The mirror image, 3 of 4 correct at the lower score: slope -ln 3 /
        # 0.0000001, and the line passes through the logit ln 3 at 0.25.
        rows = self.rows((0.25, 3, 1), (0.2500001, 2, 2))
        output = self.calibrate(rows, target=0.6, scale="confidence")
        self.assert_outcome(output, "finding", "slope -10986122.88668")
        self.assert_fit(output, math.log(3) + slope / 4, -slope, error, delta=1e-6)

    def test_threshold_is_the_number_that_the_output_prints(self):
        # By hand, with two score values (see two_score_fit): 1 of 4 is
        # correct at the score 100000000 and 3 of 4 at 100000000.00000001,
        # so the fitted probabilities are 0.25 and 0.75 and a target of 0.5
        # is reached between the two scores. They are floats next to each
        # other, so no float lies between them: the one threshold that
        # leaves out the lower score and keeps the higher one is the higher
        # score. The line reaches the target halfway, at 100000000.000000005
        # as a decimal, and the float nearest to that is the lower score,
        # which would select every detection.
        low, high = 100000000.0, 100000000.00000001
        self.assertEqual(math.nextafter(low, math.inf), high)
        self.assertEqual(float("100000000.000000005"), low)
        rows = self.rows((low, 1, 3), (high, 3, 1))
        output = self.calibrate(rows, target=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], high)
        self.assertEqual(json.dumps(output["threshold_score"]), "100000000.00000001")
        self.assertIs(output["target_met_at_lowest_score"], False)
        # The same at the largest score, 1e12, where a float holds three
        # decimals of a score: the floats next to each other are 2**-13,
        # about 0.00012, apart.
        high = 1000000000000.0
        low = math.nextafter(high, 0)
        self.assertEqual(high - low, 2**-13)
        output = self.calibrate(self.rows((low, 1, 3), (high, 3, 1)), target=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], high)

    def test_threshold_is_not_rounded_to_below_the_target(self):
        # By hand, with two score values: 1 of 4 is correct at the score 0.25
        # and 3 of 4 at 0.2500000014, so the line reaches the target 0.75 at
        # 0.2500000014, where the log odds are ln 3. Rounded to nine decimals
        # that is 0.250000001, which is 4/14 of the way back to 0.25: the log
        # odds there are ln 3 * (1 - 4/7) = 0.4708 and the probability is
        # 0.6156, far below the target. The next number of nine decimals,
        # 0.250000002, is above the validated score that reaches the target.
        # So the threshold is that score as it was written.
        self.assertAlmostEqual(logistic(math.log(3) * 3 / 7), 0.6156, places=4)
        rows = self.rows((0.25, 1, 3), (0.2500000014, 3, 1))
        output = self.calibrate(rows, target=0.75, scale="confidence")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.2500000014)
        self.assertIs(output["target_met_at_lowest_score"], False)
        # By hand: 1 of 4 is correct at the score 0 and 3 of 4 at 0.000000005,
        # so the log odds rise from -ln 3 to ln 3 and are 0, the target 0.5,
        # halfway, at 0.0000000025. That is a tie at nine decimals and goes
        # to the even digit, 0.000000002, where the log odds are -ln 3 / 5
        # and the probability is 0.4453, below the target. At 0.000000003 the
        # log odds are ln 3 / 5 and the probability is 0.5547: the threshold.
        self.assertAlmostEqual(logistic(-math.log(3) / 5), 0.4453, places=4)
        rows = self.rows((0, 1, 3), (0.000000005, 3, 1))
        output = self.calibrate(rows, target=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.000000003)
        # By hand: with the higher score at 0.0000000048 the line reaches
        # the target at 0.0000000024, which is 0.000000002 at nine decimals
        # and no tie. The log odds there are ln 3 * (2 * 2 / 4.8 - 1) =
        # -0.1831 and the probability is 0.4544, below the target, so the
        # threshold is the next number of nine decimals, 0.000000003, where
        # the log odds are ln 3 / 4 and the probability is 0.5682.
        self.assertAlmostEqual(logistic(-math.log(3) / 6), 0.4544, places=4)
        rows = self.rows((0, 1, 3), (0.0000000048, 3, 1))
        output = self.calibrate(rows, target=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.000000003)
        # By hand: with the scores 0 and 5 the line reaches the target at
        # 2.5, and no rounding is needed.
        output = self.calibrate(self.rows((0, 1, 3), (5, 3, 1)), target=0.5)
        self.assertEqual(output["threshold_score"], 2.5)

    def test_crossing_halfway_between_two_numbers_goes_to_the_even_one(self):
        # By hand, with two score values: 1 of 4 is correct at the score 0
        # and 3 of 4 at the higher score, so the log odds are -ln 3 and ln 3
        # and the line reaches the target 0.5 exactly halfway. With the
        # higher score at 1.000000001 that is 0.5000000005, halfway between
        # 0.5 and 0.500000001, and the even one is 0.5. The fit has 100
        # digits, and its digits after those would put the crossing on one
        # side or the other by chance. The slope is 2 ln 3 = 2.2, so at 0.5
        # the log odds are 1.1e-9 below 0 and the probability is 2.7e-10
        # below 0.5, which reaches the target at nine decimals.
        for high, even in [
            (1.000000001, 0.5),
            (1.000000003, 0.500000002),
            (1.000000005, 0.500000002),
            (3.000000001, 1.5),
            (3.000000007, 1.500000004),
        ]:
            with self.subTest(high=high):
                tie = Fraction(str(high)) / 2
                self.assertEqual(tie * 10**9 % 1, Fraction(1, 2))
                self.assertEqual(round(tie, 9), Fraction(str(even)))
                rows = self.rows((0, 1, 3), (high, 3, 1))
                output = self.calibrate(rows, target=0.5)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["threshold_score"], even)

    def test_three_scores_of_which_two_are_close(self):
        # By hand, from the two score equations, sum(y - p) = 0 and
        # sum(x * (y - p)) = 0, with r1 = 1 - 4 p1 at the score 0.25 (1 of 4
        # correct), r2 = 3 - 4 p2 at 0.250000005 (3 of 4) and r3 = 1 - p3 at
        # the score 1 (1 of 1): r1 + r2 + r3 = 0 and 0.25 r1 + 0.250000005 r2
        # + r3 = 0. The second less 0.25 times the first is 0.000000005 r2 =
        # -0.75 r3, and r3 is above 0, so r2 is below 0: the fitted
        # probability at 0.250000005 is above 3/4. Then r1 = -r2 - r3 is
        # above 0, and the probability at 0.25 is below 1/4. So the target
        # 0.75 is first reached at the validated score 0.250000005, and the
        # threshold lies above 0.25 and not above 0.250000005.
        # Independent calculation: decimal_line puts the line at the target
        # within 1e-20 of 0.250000005, and not above it. The slope is 4.4e8,
        # so r3 is about exp(-3e8) and the probability at 0.250000005 is
        # above 3/4 by as little. A fit in floats loses the difference of
        # the two scores in the determinant and returned the threshold 1.
        rows = self.rows((0.25, 1, 3), (0.250000005, 3, 1), (1, 1, 0))
        output = self.calibrate(rows, target=0.75, scale="confidence")
        crossing = self.assert_threshold(rows, 0.75, output)
        self.assertTrue(0 <= Decimal("0.250000005") - crossing < Decimal("1e-20"))
        self.assertEqual(output["threshold_score"], 0.250000005)
        a, b, error = decimal_line(rows)
        self.assertEqual(output["slope"], float(round(b, 9)))
        self.assertEqual(output["intercept"], float(round(a, 9)))
        self.assertEqual(output["slope_standard_error"], float(round(error, 9)))

    def test_undetermined_when_a_score_is_at_the_limit_of_the_target(self):
        # By hand, with two score values: 3 of 4 are correct at the score 1,
        # so the fitted probability there is exactly 0.75, whatever the share
        # at the score 0. A score reaches the target when the probability is
        # at least the target less 0.0000000005. With a target of
        # 0.7500000005 that limit is 0.75 itself. The fit is a number of 100
        # digits and cannot show that it is equal to its limit, so the helper
        # does not decide, and it says the same for both tables. In floats
        # the first table gave a finding and the second a pass.
        close = (
            "the fitted probability at the validated score 1.0 is too close "
            "to target_probability less 0.0000000005 to tell whether that score "
            "reaches the target"
        )
        for low in ((0, 1, 3), (0, 1, 4)):
            with self.subTest(low=low):
                rows = self.rows(low, (1, 3, 1))
                output = self.calibrate(rows, target=0.7500000005)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [close])
                # The fit is returned: by hand, see two_score_fit.
                self.assert_fit(output, *two_score_fit(low, (1, 3, 1)))
                # By hand: a target lower by 1e-10 has its limit below 0.75,
                # and the score 1 reaches it. The line is at that target
                # above the score 1 by less than nine decimals, so the
                # threshold is 1. A target higher by 1e-10 is not reached.
                output = self.calibrate(rows, target=0.7500000004)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["threshold_score"], 1.0)
                output = self.calibrate(rows, target=0.7500000006)
                self.assert_outcome(output, "finding", "not reached within")
        # By hand: 1 of 4 is correct at the score 0, so a target of
        # 0.2500000005 has its limit at the probability there, and the helper
        # cannot tell whether the target is met at the lowest score.
        output = self.calibrate(self.rows((0, 1, 3), (1, 3, 1)), target=0.2500000005)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [close.replace("score 1.0", "score 0.0")])

    def test_undetermined_when_the_slope_is_at_its_limit(self):
        # A slope is 0 at nine decimals when it is at or below 0.0000000005,
        # and the helper does not decide on a slope within 1e-20 of that
        # limit, taken in standard scores. The slope is a logarithm divided
        # by a difference of scores, and no table was found that puts it
        # that close, so the band is widened here to 0.01. By hand, with two
        # score values: 1 of 2 are correct at the score 0 and 11 of 21 at the
        # score 190000000, so the slope is ln(11/10) / 1.9e8 = 5.016e-10. The
        # mean score is 1.9e8 * 21/23 and the spread is the same, so the slope
        # in standard scores is ln(11/10) * 21/23 = 0.0870, and its limit
        # there is 0.0000000005 * 1.9e8 * 21/23 = 0.0867: within 0.01. The
        # band is the resolution of the fit as well, and 0.0870 is above it.
        top = 190000000
        rows = self.rows((0, 1, 1), (top, 11, 10))
        data = self.case(validated=rows, target_probability=0.5)
        self.assertLess(abs(math.log(1.1) - 5e-10 * top) * 21 / 23, 0.01)
        self.assertGreater(math.log(1.1) * 21 / 23, 0.01)
        analyze = load(self.NAME)
        self.assertEqual(analyze.__globals__["CLOSE"], Fraction(1, 10**20))
        self.assert_outcome(analyze(data), "pass")
        analyze.__globals__["CLOSE"] = Fraction(1, 100)
        output = analyze(data)
        self.assert_outcome(output, "undetermined")
        close = (
            "the fitted slope is too close to 0.0000000005 to tell whether it "
            "is 0 at the nine decimals reported"
        )
        self.assertEqual(output["reasons"], [close])
        self.assert_fit(output, *two_score_fit((0, 1, 1), (top, 11, 10)))
        self.assertIsNone(output["threshold_score"])
        # By hand: with 11 of 21 correct at the score 0 and 1 of 2 at the
        # score 1 the slope is below zero, which is exact: a finding, however
        # wide the band is.
        rows = self.rows((0, 11, 10), (1, 1, 1))
        output = analyze(self.case(validated=rows, target_probability=0.5))
        # A reason gives the slope as the output does: -ln 1.1 at nine decimals.
        self.assert_outcome(output, "finding", "slope -0.09531018 is at or below zero")

    def test_outcome_and_threshold_match_a_fit_in_decimals(self):
        # Independent calculation: decimal_line, plain Newton steps in
        # decimals of 80 digits on the scores as supplied. 240 seeded tables
        # of three to six scores: scores of up to three decimals, scores that
        # differ from the ninth to the twelfth decimal, and both kinds moved
        # up by a million. The target is a round number, or the fitted
        # probability at a validated score moved by nothing, by 1e-10 or by
        # 1e-9. A slope of zero at nine decimals is a finding, a target above
        # the probability at the highest score less 0.0000000005 is a
        # finding, and a pass has the threshold that assert_threshold checks.
        # In two tables of three the share correct rises with the score. A
        # table is left out where a score is within 1e-12 of the limit, on
        # the log odds.
        rng = random.Random(20261226)
        seen = {}
        for number in range(240):
            base = rng.choice([0, 0, 1000000])
            close = [Fraction(1, 10**k) for k in (9, 10, 11, 12)]
            step = rng.choice([Fraction(1, 1000)] * 2 + close)
            count = rng.randint(3, 6)
            places = rng.sample(range(1, 40), count)
            scores = [float(base + rng.choice([1, 250]) * step * k) for k in places]
            if len(set(scores)) < count:
                continue
            counts = [(rng.randint(1, 5), rng.randint(1, 5)) for _ in scores]
            if number % 3:  # The share correct rises with the score.
                counts.sort(key=lambda pair: Fraction(pair[0], sum(pair)))
            rows = self.rows(*((x, *pair) for x, pair in zip(sorted(scores), counts)))
            rng.shuffle(rows)
            try:
                a, b, _ = decimal_line(rows, 80)
            except (AssertionError, decimal.DecimalException):
                continue  # Plain Newton steps do not arrive from zero.
            at = Decimal(str(rng.choice(scores)))
            with decimal.localcontext() as context:
                context.prec = 50
                fitted = 1 / (1 + (-(a + b * at)).exp())
                moved = fitted + Decimal(rng.choice(["0", "1e-10", "-1e-10", "1e-9"]))
            target = rng.choice([0.5, 0.75, 0.9, float(round(moved, 12))])
            if not 0 < target < 1:
                continue
            limit = decimal_logit(Fraction(str(target)) - Fraction(1, 2 * 10**9))
            odds = [a + b * Decimal(str(x)) for x in sorted(scores)]
            if min(abs(t - limit) for t in odds) < Decimal("1e-12"):
                continue
            output = self.calibrate(rows, target=target)
            with self.subTest(number=number, rows=rows, target=target):
                wanted = [float(round(v, 9)) for v in decimal_line(rows, 80)]
                self.assertEqual([output[key] for key in self.FIT_KEYS], wanted)
                if round(b, 9) <= 0:
                    self.assert_outcome(output, "finding", "is at or below zero")
                elif odds[-1] < limit:
                    self.assert_outcome(output, "finding", "not reached within")
                else:
                    self.assert_threshold(rows, target, output, 80)
                kind = output["reasons"][0][:5] if output["reasons"] else "pass"
                seen[kind] = seen.get(kind, 0) + 1
        # Counted from the seeded draw: every kind of outcome is checked.
        self.assertEqual(seen, {"pass": 105, "targe": 83, "slope": 39})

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

    def test_the_order_of_the_rows_does_not_change_the_output(self):
        # Independent calculation: decimal_fit on the same table with the
        # scores written as 1 to 9, which is (score - 0.25) * 10^7. The
        # fitted probabilities are the same, so the slope and its standard
        # error are 10^7 times those of that fit, and the intercept is its
        # intercept less a quarter of the slope.
        wrong, right = [1, 2, 4, 5, 7], [3, 5, 6, 8, 9, 2]
        a, b, error = decimal_fit(self.labelled(wrong, right), places=20)
        wrong = [0.2500001, 0.2500002, 0.2500004, 0.2500005, 0.2500007]
        right = [0.2500003, 0.2500005, 0.2500006, 0.2500008, 0.2500009, 0.2500002]
        rows = self.labelled(wrong, right)
        first = self.calibrate(rows, target=0.6, scale="confidence")
        self.assert_outcome(first, "pass")
        slope = b * 10**7
        self.assert_fit(first, a - slope / 4, slope, error * 10**7, delta=1e-6)
        # Property: the detections in any order give the same output, digit
        # for digit. Sums of floats taken in the order of the rows differ in
        # their last digits, and with scores 0.0000008 apart that shows in the
        # decimals reported.
        shuffled = random.Random(3)
        for _ in range(40):
            shuffled.shuffle(rows)
            output = self.calibrate(rows, target=0.6, scale="confidence")
            self.assertEqual(output, first)
        # The same for tables of every outcome, each in 200 random orders,
        # compared as the text that the command prints: tied scores, a score
        # written as a whole number and as a float, both zeros, scores next
        # to each other as floats, and a score at the limit of the target.
        close = 100000000.0
        tables = {
            "the worked example": (self.case()["validated"], 0.75),
            "a slope below zero": (self.labelled([3, 4, 4, 6], [1, 2, 4, 5]), 0.5),
            "separated": (self.labelled([1, 2, 2], [2, 3, 5]), 0.5),
            "reversed": (self.labelled([2, 3, 5], [1, 2, 2]), 0.5),
            "one outcome and one score": ([[1, 1], [1.0, 1], [1, 1]], 0.5),
            "one number written in two ways": (
                [[1, 0], [1.0, 1], [3, 1], [3.0, 0], [3, 1], [1, 0], [2, 1]],
                0.6,
            ),
            "both zeros": (
                [
                    [-0.0, 1],
                    [0.0, 0],
                    [0, 1],
                    [-0.0, 0],
                    [-1, 0],
                    [2, 1],
                    [2, 0],
                    [2, 1],
                ],
                0.6,
            ),
            "floats next to each other": (
                self.rows((close, 1, 3), (math.nextafter(close, math.inf), 3, 1)),
                0.5,
            ),
            "at the limit": (self.rows((0, 1, 3), (1, 3, 1)), 0.7500000005),
        }
        analyze = load(self.NAME)
        outcomes = set()
        for label, (rows, target) in tables.items():
            with self.subTest(label):
                rows = list(rows)
                texts = set()
                for _ in range(200):
                    shuffled.shuffle(rows)
                    data = self.case(validated=rows, target_probability=target)
                    texts.add(json.dumps(analyze(data)))
                self.assertEqual(len(texts), 1)
                outcomes.add(json.loads(texts.pop())["outcome"])
        self.assertEqual(outcomes, {"pass", "finding", "undetermined"})
        # By hand: -0.0 and 0.0 are one score, and JSON prints them in two
        # ways. The lowest score is reported as 0.0 whichever row comes
        # first, so the output is the same text. With two score values: 1 of
        # 2 correct at 0 and 2 of 3 at the score 1, so a target of 0.5 is met
        # at the lowest score, which is the threshold.
        rows = [[-0.0, 1], [0.0, 0], [1, 1], [1, 1], [1, 0]]
        texts = set()
        for order in (rows, rows[1:] + rows[:1], rows[::-1]):
            output = self.calibrate(order)
            self.assert_outcome(output, "pass")
            texts.add(json.dumps(output))
            for zero in (output["score_range"][0], output["threshold_score"]):
                self.assertEqual((zero, math.copysign(1, zero)), (0.0, 1.0))
        self.assertEqual(len(texts), 1)

    def test_finding_for_a_negative_slope(self):
        # By hand: 3 of 4 correct at the score 1 and 1 of 4 at the score 3,
        # the mirror image of the closed-form instance: logits ln 3 and
        # -ln 3, slope -ln 3, intercept ln 3 + ln 3 = 2 ln 3.
        output = self.calibrate(self.rows((1, 3, 1), (3, 1, 3)), target=0.5)
        self.assert_outcome(output, "finding", "slope -1.098612289 is at or below zero")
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
        self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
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
            self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
            self.assertEqual(output["slope"], 0.0)
            self.assertEqual(output["intercept"], 0.0)
            # A rounded -0.0 would be equal to 0.0 and be printed with its sign.
            self.assertEqual(math.copysign(1, output["intercept"]), 1)
            self.assertIsNone(output["threshold_score"])
        # By hand: with the scores 0 and 10^12 the closed-form instance has
        # the slope 2 ln 3 / 10^12 = 2.2e-12, which is 0 at the nine decimals
        # that the helper reports. A slope that is reported as 0 counts as 0.
        # The intercept is the logit at the score 0, -ln 3.
        output = self.calibrate(self.rows((0, 1, 3), (1e12, 3, 1)))
        self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
        self.assertEqual(output["slope"], 0.0)
        self.assertAlmostEqual(output["intercept"], -math.log(3), delta=1e-9)
        self.assertIsNone(output["threshold_score"])
        # By hand: 3 of 4 are correct at 0.25 and 3 of 4 at 0.2500001, so both
        # logits are ln 3: slope 0, intercept ln 3, and each score has the
        # weight 4 * 3/16 = 3/4, so the standard error is the square root of
        # 4/3 + 4/3, divided by 0.0000001. The sums of a fit on these floats
        # leave a slope of a few 1e-9 of either sign, which is not 0 at nine
        # decimals.
        output = self.calibrate(
            self.rows((0.25, 3, 1), (0.2500001, 3, 1)), scale="confidence"
        )
        self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
        self.assertEqual(output["slope"], 0.0)
        self.assertEqual(math.copysign(1, output["slope"]), 1)
        self.assertAlmostEqual(output["intercept"], math.log(3), delta=1e-9)
        error = math.sqrt(8 / 3) * 10**7
        self.assertAlmostEqual(output["slope_standard_error"], error, delta=1e-6)
        self.assertIsNone(output["threshold_score"])
        # By hand: the correct detections at 0, 1 and 5 and the incorrect ones
        # at 1 and 3, each in units of 1e-9, have the same mean score, 2e-9.
        # With equal means the two score equations hold for a slope of 0 and
        # the intercept ln(3/2), the logit of the share correct, 3 of 5: the
        # residuals 2/5 and -3/5 sum to 3 * 2/5 - 2 * 3/5 = 0, and times the
        # score to (6 * 2/5 - 4 * 3/5) * 1e-9 = 0. The scores do not lie
        # evenly around their mean, so the float sums leave a slope that is
        # not 0, and divided by 1e-9 it shows in the decimals reported.
        # The scores are written out: 3 * 1e-9 is the float 3.0000000000000004e-09.
        for wrong, right in [
            ([1e-9, 3e-9], [0, 1e-9, 5e-9]),
            ([1e-12, 3e-12], [0, 1e-12, 5e-12]),
            ([1, 3], [0, 1, 5]),
        ]:
            with self.subTest(wrong=wrong):
                output = self.calibrate(self.labelled(wrong, right))
                self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
                self.assertEqual(output["slope"], 0.0)
                self.assertAlmostEqual(output["intercept"], math.log(1.5), delta=1e-9)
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
                "target_probability 0.9 is above the fitted probability "
                "0.750000000 at the highest validated score 3.0: "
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
        self.assert_outcome(output, "undetermined", "every validated score is 1.0:")

    def test_a_reason_gives_numbers_as_the_output_prints_them(self):
        # A score, the slope and the target stand in a reason as the output
        # prints them, and a fitted probability with nine decimals, so that
        # a reason does not round a number to another one. By construction:
        # every score is 1e-38, which six decimals would give as 0.000000.
        output = self.calibrate(self.rows((1e-38, 3, 2)), scale="confidence")
        self.assertEqual(
            output["reasons"], ["every validated score is 1e-38: no fit with one score"]
        )
        # By hand, with two_score_fit: 1 of 4 is correct at the score 0 and
        # 3 of 4 at 0.2500000001, so the fitted probability at the highest
        # score is 0.75. A target of 0.750000001 is above it by more than
        # 0.0000000005 and is not reached. At six decimals the target and
        # the probability would both read 0.750000.
        rows = self.rows((0, 1, 3), (0.2500000001, 3, 1))
        output = self.calibrate(rows, target=0.750000001, scale="confidence")
        self.assertEqual(
            output["reasons"],
            [
                "target_probability 0.750000001 is above the fitted probability "
                "0.750000000 at the highest validated score 0.2500000001: "
                "not reached within the validated range"
            ],
        )
        # By hand: a target of 0.7500000005 has its limit at that probability.
        output = self.calibrate(rows, target=0.7500000005, scale="confidence")
        self.assert_outcome(output, "undetermined")
        self.assertIn("validated score 0.2500000001 is too close", output["reasons"][0])
        # By hand, with two_score_fit: 3 of 4 are correct at the score 0 and
        # 1 of 4 at 10000000, so the slope is -2 ln 3 / 1e7 = -0.0000002197,
        # which is -0.00000022 at nine decimals and prints as -2.2e-07.
        output = self.calibrate(self.rows((0, 3, 1), (10000000, 1, 3)))
        self.assertEqual(output["slope"], -0.00000022)
        self.assertEqual(
            output["reasons"],
            [
                "slope -2.2e-07 is at or below zero: the score does not predict correctness"
            ],
        )

    def test_undetermined_for_identical_scores(self):
        # By construction: three correct and two incorrect detections, all with
        # the score 0.5.
        output = self.calibrate(self.rows((0.5, 3, 2)), scale="confidence")
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            ["every validated score is 0.5: no fit with one score"],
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
        self.assert_outcome(output, "undetermined", "every validated score is 2.0:")
        self.assertEqual(len(output["reasons"]), 1)

    def test_undetermined_when_the_fit_does_not_converge(self):
        # By construction: 1 of 4 is correct at the score 0 and 3 of 4 at the
        # score 1e-300, and one more detection, at -1e12, is incorrect. With
        # a slope above zero the fitted probability at -1e12 is 0 to more
        # digits than any arithmetic holds, so that detection is fitted as it
        # is, and the line is the one through the other two scores: slope
        # 2 ln 3 / 1e-300 = 2.2e300, which a float holds. The fit is made on
        # standard scores, in which the scores 0 and 1e-300 are 1e-312 of the
        # spread apart and the slope is about 2e312. Newton's method from
        # zero does not get there in 100 steps, and the helper says so. A
        # slope of 0, which a fit that stops early reports, is wrong. The
        # same with a score of -1 and two scores 1e-45 apart.
        reason = "the fit did not converge, so no threshold can be given"
        for far, near in ((-1e12, 1e-300), (-1, 1e-45)):
            with self.subTest(far=far):
                rows = self.rows((0, 1, 3), (near, 3, 1), (far, 0, 1))
                output = self.calibrate(rows)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [reason])
                for key in self.FIT_KEYS + ["threshold_score"]:
                    self.assertIsNone(output[key], key)
                self.assertEqual(output["score_range"], [far, near])
        # By hand: without the third score the two scores are the standard
        # scores -1 and 1, and the fit is that of two_score_fit: the slope
        # 2 ln 3 / 1e-300, to the 16 digits of a float. Only the higher
        # score reaches the target 0.75, so it is the threshold.
        output = self.calibrate(self.rows((0, 1, 3), (1e-300, 3, 1)), target=0.75)
        self.assert_outcome(output, "pass")
        self.assertAlmostEqual(output["slope"], 2 * math.log(3) * 1e300, delta=1e286)
        self.assertEqual(output["threshold_score"], 1e-300)
        # SKILL.md gives the scores 0 and 1e-30 next to -1 as a table that
        # is still fitted. By hand: the fitted probability at -1 is 0 to
        # some 1e30 digits, so the line is the one through the other two
        # scores, with the slope 2 ln 3 / 1e-30. Its fitted probability at
        # 1e-30 is below 3/4 by less than a target of 0.75 allows.
        rows = self.rows((0, 1, 3), (1e-30, 3, 1), (-1, 0, 1))
        output = self.calibrate(rows, target=0.75)
        self.assert_outcome(output, "pass")
        self.assertAlmostEqual(output["slope"], 2 * math.log(3) * 1e30, delta=1e16)
        self.assertEqual(output["threshold_score"], 1e-30)

    def test_undetermined_when_a_coefficient_is_beyond_a_float(self):
        # By hand, with two_score_fit: 1 of 4 is correct at the score 0 and 3
        # of 4 at 1e-320, so the slope is 2 ln 3 / 1e-320 = 2.2e320, beyond
        # the largest float, about 1.8e308. The helper has no finite number
        # to report: no fit, and no error either.
        reason = "a fitted coefficient is beyond the largest float"
        reason = f"{reason}, so no fit is reported"
        rows = self.rows((0, 1, 3), (1e-320, 3, 1))
        self.assertGreater(2 / Fraction("1e-320"), Fraction(2) ** 1024)
        output = self.calibrate(rows)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [reason])
        for key in self.FIT_KEYS + ["threshold_score"]:
            self.assertIsNone(output[key], key)
        self.assertEqual(output["counts"], {"correct": 4, "incorrect": 4})
        # The command prints that outcome and does not fail.
        with tempfile.TemporaryDirectory() as folder:
            done = command(self.NAME, write_input(folder, self.case(validated=rows)))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(json.loads(done.stdout)["reasons"], [reason])

    def test_scores_at_the_ends_of_the_range_are_fitted(self):
        # A score lies from -1e12 to 1e12, and scores at both ends of that
        # range are fitted with others, as floats and as whole numbers.
        zero = "slope 0.0 is at or below zero"
        for label, rows, intercept in [
            # By hand: 1 of 2 correct at each score, so both logits are 0.
            ("equal shares", [[1e12, 1], [0, 0], [1e12, 0], [0, 1]], 0.0),
            ("the whole range", self.rows((-(10**12), 1, 1), (10**12, 2, 2)), 0.0),
            # By hand: 1 of 2 correct at 0 and 2 of 3 at 1e12, so the slope
            # is ln 2 / 1e12, which is 0 at nine decimals, and the intercept
            # is the logit at the score 0.
            ("two scores", [[0, 0], [1e12, 1], [1e12, 0], [0, 1], [1e12, 1]], 0.0),
            # By hand: the correct detections have the mean score 0 and the
            # incorrect ones 5/3, so the slope is below zero. To first order
            # in the coefficients the two score equations give a slope of
            # -2.5 / 1e24, 0 at nine decimals, and an intercept of that
            # size. In floats -1e12 + 5 + 1e12 is 5 and the sum of the
            # squares, 4e24 + 25, is 4e24.
            (
                "a small score among large ones",
                [[1e12, 1], [-1e12, 0], [0, 1], [5, 0], [1e12, 0], [-1e12, 1]],
                0.0,
            ),
        ]:
            with self.subTest(label):
                output = self.calibrate(rows)
                self.assert_outcome(output, "finding", zero)
                self.assertEqual(output["slope"], 0.0)
                self.assertAlmostEqual(output["intercept"], intercept, delta=1e-9)
                self.assertIsNone(output["threshold_score"])
        # A score has no smallest size. By hand, with two_score_fit: 2 of 3
        # are correct at the score -3e-162 and 1 of 3 at 2e-161, so the
        # logits are ln 2 and -ln 2 and the slope is -2 ln 2 / 2.3e-161 =
        # -6.03e160. Each score has the weight 3 * 2/9 = 2/3, so the
        # standard error is the square root of 3/2 + 3/2, divided by
        # 2.3e-161: 7.53e160. Its square is beyond a float, and the standard
        # error itself is not.
        output = self.calibrate(self.rows((-3e-162, 2, 1), (2e-161, 1, 2)))
        self.assert_outcome(output, "finding", "slope -6.027")
        self.assertIn("e+160 is at or below zero", output["reasons"][0])
        slope, error = -2 * math.log(2) / 2.3e-161, math.sqrt(3) / 2.3e-161
        self.assertAlmostEqual(output["slope"], slope, delta=1e148)
        self.assertAlmostEqual(output["slope_standard_error"], error, delta=1e148)

    def test_a_score_has_a_range(self):
        # SKILL.md: a score is a number from -1e12 to 1e12. The first number
        # outside the range is malformed, written as a whole number or as a
        # float, and so is every larger one. math.nextafter gives the float
        # next to the limit. By construction the score is in the fifth row,
        # the first of the second score, and the error names that row.
        limit = 10**12
        wrong = (
            "^validated 5: score must be a number from -1000000000000 to 1000000000000$"
        )
        outside = [limit + 1, -limit - 1, math.nextafter(1e12, math.inf)]
        outside += [math.nextafter(-1e12, -math.inf), 2**53 + 1, 10**22, 1e22]
        outside += [-1e300, 1.7e308, 10**400, -(10**400)]
        for score in outside:
            with self.subTest(outside=score):
                rows = self.rows((0, 1, 3), (score, 3, 1))
                with self.assertRaisesRegex(ValueError, wrong):
                    run(self.NAME, **self.case(validated=rows))
        rows = self.rows((0, 1, 3), (limit + 1, 3, 1))
        self.assert_command_rejects(self.case(validated=rows), "validated 5: score")
        # By hand, with two_score_fit: the last numbers inside the range are
        # read as they are written, since a float holds every whole number
        # up to 1e12. With 1 of 4 correct at the lower score and 3 of 4 at
        # the higher one, 4 above it, the fit passes through 1/4 and 3/4.
        # Only the higher score reaches the target 0.75, which the line
        # reaches exactly there, so the threshold is the higher score.
        for low, high in [
            (limit - 4, limit),
            (-limit, -limit + 4),
            (1e12 - 4, 1e12),
            (-1e12, -1e12 + 4),
        ]:
            with self.subTest(low=low):
                self.assertEqual((int(float(low)), int(float(high))), (low, high))
                output = self.calibrate(self.rows((low, 1, 3), (high, 3, 1)), 0.75)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["score_range"], [low, high])
                self.assertEqual(output["threshold_score"], high)
                self.assertIs(type(output["threshold_score"]), float)
                self.assertIs(output["target_met_at_lowest_score"], False)
                # By hand: the slope is 2 ln 3 over the 4 between the scores.
                self.assertAlmostEqual(output["slope"], math.log(3) / 2, delta=1e-9)
        # The two ends in one table. By hand: the slope, 2 ln 3 / 2e12, is 0
        # at nine decimals.
        output = self.calibrate(self.rows((-limit, 1, 3), (limit, 3, 1)), 0.75)
        self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
        self.assertEqual(output["score_range"], [-1e12, 1e12])

    def test_a_step_is_tried_after_each_of_thirty_halvings(self):
        # By the rule in SKILL.md: a step that lowers the log-likelihood is
        # halved, up to 30 times, and the fit is given up when 30 halvings
        # do not raise it. The function that the iteration calls for the
        # log-likelihood and the step is replaced here by one with a first
        # step of (1, 1) and a log-likelihood that is not lower than at the
        # start only within some distance of it. With a distance of 2**-30
        # the step is taken after 30 halvings, as 2**-30, and it is the fit,
        # since the step from there is 0. That takes 31 trials: the full
        # step and each halving. With a distance of 2**-31 there is no fit.
        def fit_within(distance):
            module = load(self.NAME).__globals__
            tried = []

            def evaluate(a, b, groups):
                if a == 0:
                    return Decimal(0), (Decimal(1), Decimal(1)), Decimal(1)
                tried.append(a)
                value = Decimal(1 if a <= distance else -1)
                return value, (Decimal(0), Decimal(0)), Decimal(1)

            module["evaluate"] = evaluate
            return module["newton"]([]), tried

        fitted, tried = fit_within(Decimal(2) ** -30)
        self.assertEqual(fitted, (Decimal(2) ** -30, Decimal(2) ** -30, Decimal(1)))
        self.assertEqual(tried, [Decimal(2) ** -k for k in range(31)])
        fitted, tried = fit_within(Decimal(2) ** -31)
        self.assertIsNone(fitted)
        self.assertEqual(len(tried), 31)

    def test_printed_coefficients_of_scores_that_lie_close_together(self):
        # SKILL.md says how far the printed intercept and slope carry the
        # fit, and a gotcha gives this case. By hand, with two_score_fit in
        # decimals of 60 digits: 1 of 4 is correct at the score 0.25 and 3
        # of 4 at 0.25000000000000006, which is 6e-17 above it as written.
        # The logits are -ln 3 and ln 3, so the slope is 2 ln 3 / 6e-17 =
        # 3.66e16 and the intercept -ln 3 - slope * 0.25 = -9.16e15. A float
        # of that size holds even whole numbers only, so the log odds worked
        # out from the two printed numbers at the higher score are not ln 3.
        low, high = "0.25", "0.25000000000000006"
        with decimal.localcontext() as context:
            context.prec = 60
            slope = 2 * Decimal(3).ln() / (Decimal(high) - Decimal(low))
            intercept = -Decimal(3).ln() - slope * Decimal(low)
            printed = [float(round(Fraction(v), 9)) for v in (intercept, slope)]
            rebuilt = Decimal(printed[0]) + Decimal(printed[1]) * Decimal(high)
            probability = float(1 / (1 + (-rebuilt).exp()))
        # The same in floats, as a reader works it out: the product is the
        # even whole number next to it, the sum is 0 and the probability 0.5.
        in_floats = printed[0] + printed[1] * float(high)
        self.assertEqual(math.ulp(printed[0]), 2.0)
        rows = self.rows((float(low), 1, 3), (float(high), 3, 1))
        output = self.calibrate(rows, 0.75)
        # The outcome and the threshold come from the fit: only the higher
        # score reaches the target, with a fitted probability of 3/4.
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], float(high))
        self.assertEqual([output["intercept"], output["slope"]], printed)
        # The printed numbers give 0.55 there in exact arithmetic and 0.5
        # in floats, as the gotcha says.
        self.assertAlmostEqual(probability, 0.55, places=2)
        self.assertEqual(1 / (1 + math.exp(-in_floats)), 0.5)
        # By hand: in the worked example the printed numbers are -ln 3 and
        # ln 3 at nine decimals and the threshold is 2, so the log odds
        # worked out from them are ln 3 to within 0.0000000005 * (1 + 2)
        # and the rounding of floats near 1, which is below 0.000000002.
        output = run(self.NAME, **self.case())
        log_odds = output["intercept"] + output["slope"] * output["threshold_score"]
        self.assertAlmostEqual(log_odds, math.log(3), delta=2e-9)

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
        # output something that is not JSON. A caller of analyze can supply
        # NaN and infinity, which json.loads alone also reads from a file.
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
        # The command reads no such number from a file at all.
        self.assert_command_rejects(data, "a float does not hold the number NaN")
        # Only a caller of analyze can supply a value of no JSON type.
        with self.assertRaisesRegex(ValueError, "^model.settings must hold"):
            run(self.NAME, **self.case(model={**full, "settings": {"x": {1, 2}}}))
        # Every JSON type is accepted and comes back as it was given.
        settings = {"a": None, "b": True, "c": [1, 2.5, "x"], "d": {"e": 1e300}}
        output = run(self.NAME, **self.case(model={**full, "settings": settings}))
        self.assertEqual(output["model"]["settings"], settings)
        json.dumps(output, allow_nan=False)
        # The settings are no names: their text is echoed as it was written,
        # with its spaces, in its Unicode form, and of any length.
        settings = {" Note\t": " e\u0301  \u00a0\u200b", "list": "x" * 1001}
        output = run(self.NAME, **self.case(model={**full, "settings": settings}))
        self.assertEqual(output["model"]["settings"], settings)

    def test_malformed_target(self):
        wrong = "^target_probability must be a number above 0 and below 1$"
        targets = [0, 1, -0.1, 1.5, 90, None, "0.9", True, math.nan, [0.9]]
        targets += [0.0, -0.0, 1.0, math.inf, -math.inf, 10**400, {"p": 0.9}]
        for target in targets:
            with self.subTest(target=target):
                with self.assertRaisesRegex(ValueError, wrong):
                    run(self.NAME, **self.case(target_probability=target))
        # The ends of the range: the floats next to 0 and to 1 are targets.
        # By hand, for the worked example, where the fitted probability is
        # 1/4 at the lowest score, 0, and 9/10 at the highest: a target of
        # 5e-324 is met at the lowest score, and one of 1 - 1.1e-16 is not
        # reached.
        output = run(self.NAME, **self.case(target_probability=5e-324))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.0)
        self.assertIs(output["target_met_at_lowest_score"], True)
        self.assertEqual(output["target_probability"], 5e-324)
        target = math.nextafter(1, 0)
        output = run(self.NAME, **self.case(target_probability=target))
        self.assert_outcome(output, "finding", "not reached within")
        self.assertEqual(output["target_probability"], target)

    def test_settings_have_a_largest_depth(self):
        # SKILL.md: the objects and lists of model.settings stand at most
        # eight levels deep, and settings itself is the first level. By
        # construction nested(k, ...) has k levels of lists or of objects
        # around a number, each with as many members as width says.
        def nested(levels, kind, width=1):
            value = 1
            for _ in range(levels):
                if kind is list:
                    value = [value] * width
                else:
                    value = {str(n): value for n in range(width)}
            return value

        def case(settings):
            return self.case(model={**self.MODEL, "settings": settings})

        wrong = "^model.settings is nested deeper than 8 levels$"
        for kind in (list, dict):
            for width in (1, 3):
                with self.subTest(kind=kind.__name__, width=width):
                    inside = {"s": nested(7, kind, width)}
                    output = run(self.NAME, **case(inside))
                    self.assertEqual(output["model"]["settings"], inside)
                    with self.assertRaisesRegex(ValueError, wrong):
                        run(self.NAME, **case({"s": nested(8, kind, width)}))
        # Objects only: settings with seven objects inside it has eight levels.
        output = run(self.NAME, **case(nested(8, dict)))
        self.assertEqual(output["model"]["settings"], nested(8, dict))
        with self.assertRaisesRegex(ValueError, wrong):
            run(self.NAME, **case(nested(9, dict)))
        # One deep value among shallow ones, in a list in an object in a list.
        mixed = {"a": 1, "b": [2, {"c": [3, nested(4, list)], "d": None}], "e": {}}
        self.assertEqual(run(self.NAME, **case(mixed))["model"]["settings"], mixed)
        mixed["b"][1]["c"][1] = nested(5, list)
        with self.assertRaisesRegex(ValueError, wrong):
            run(self.NAME, **case(mixed))
        # A value nested deeper than Python reads by recursion is refused in
        # the same way: the depth is counted level by level.
        for kind in (list, dict):
            for levels in (600, 100000):
                with self.subTest(kind=kind.__name__, levels=levels):
                    with self.assertRaisesRegex(ValueError, wrong):
                        run(self.NAME, **case({"s": nested(levels, kind)}))
        # A caller of analyze can nest tuples, which JSON prints as lists.
        deep = 1
        for levels in range(1, 100001):
            deep = (deep,)
            if levels in (7, 8, 100000):
                with self.subTest(tuples=levels):
                    if levels == 7:
                        output = run(self.NAME, **case({"s": deep}))
                        self.assertEqual(output["model"]["settings"], {"s": deep})
                    else:
                        with self.assertRaisesRegex(ValueError, wrong):
                            run(self.NAME, **case({"s": deep}))
        # The input of the review: lists 600 deep, the innermost one wide.
        deep = [0] * 5000
        for _ in range(600):
            deep = [deep]
        self.assert_command_rejects(
            case({"s": deep}), "model.settings is nested deeper"
        )
        # At the largest depth the output stays in proportion to the input.
        # By construction: the command prints each value and each bracket of
        # the settings on a line of its own, behind two spaces for each
        # level. The members of settings stand behind 6 spaces and those of
        # a list on the eighth level behind 6 + 2 * 7 = 20, and a line ends
        # in a comma and a line end. Each line holds a value or a bracket
        # that takes a character of the input at least, so the output is at
        # most 23 times the input, written without spaces. 4**7 = 16384
        # numbers stand on the eighth level here.
        data = case({"s": nested(7, list, 4)})
        size = len(json.dumps(data, separators=(",", ":")))
        with tempfile.TemporaryDirectory() as folder:
            done = command(self.NAME, write_input(folder, data))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(
            json.loads(done.stdout)["model"]["settings"], data["model"]["settings"]
        )
        self.assertGreater(len(done.stdout), 5 * size)
        self.assertLessEqual(len(done.stdout), 23 * size)

    # What the helper says of a name that is not text or not 1 to 1000
    # characters long. Of any other text that is no name it names the first
    # character that is no part of one.
    NO_NAME = "must be text of 1 to 1000 characters"

    def named(self, analyze, text):
        """Return the three names of the output for one text in all three."""
        model = {**self.MODEL, "name": text, "version": text}
        # One row: no fit is made, so a run costs next to nothing.
        output = analyze(self.case(species=text, model=model, validated=[[0.5, 1]]))
        return output["species"], output["model"]["name"], output["model"]["version"]

    def test_a_name_has_one_form_and_the_output_carries_it(self):
        # docs/skill-contract.md, "Text": model.name, model.version and
        # species are names: 1 to 1000 characters, each of which shows or is,
        # inside the name, a space or a joiner. Nothing is trimmed or
        # repaired, and the error names the first character that is no part
        # of a name by its place in the NFC form and its code point. Each
        # message by hand; None stands for a text that is not 1 to 1000
        # characters long in NFC.
        inside = "is no part of a name"
        at_end = "is no part of a name at an end of it"
        refused = {
            "": None,
            "x" * 1001: None,
            "e\u0301" * 1001: None,
            # A space or a joiner alone or at an end.
            " ": f"character 1 of 1, U+0020, {at_end}",
            "\u00a0": f"character 1 of 1, U+00A0, {at_end}",
            "\u2003": f"character 1 of 1, U+2003, {at_end}",
            "\u3000": f"character 1 of 1, U+3000, {at_end}",
            " Parus major": f"character 1 of 12, U+0020, {at_end}",
            "Parus major ": f"character 12 of 12, U+0020, {at_end}",
            "Parus major\u200c": f"character 12 of 12, U+200C, {at_end}",
            "\u200dParus": f"character 1 of 6, U+200D, {at_end}",
            # White space that is no space (U+0009, U+000A, U+2028), control
            # characters (U+0000, U+0085), format characters (U+200B, U+FEFF,
            # U+2060, U+00AD), half of a surrogate pair (U+D800) and a
            # variation selector (U+FE0F).
            "\t\n": f"character 1 of 2, U+0009, {inside}",
            "\u2028": f"character 1 of 1, U+2028, {inside}",
            "\x00": f"character 1 of 1, U+0000, {inside}",
            "\x85": f"character 1 of 1, U+0085, {inside}",
            "\u200b": f"character 1 of 1, U+200B, {inside}",
            "\ufeff": f"character 1 of 1, U+FEFF, {inside}",
            "\u2060": f"character 1 of 1, U+2060, {inside}",
            "\u00ad": f"character 1 of 1, U+00AD, {inside}",
            "\ud800": f"character 1 of 1, U+D800, {inside}",
            "\u200b \ufeff\u00a0": f"character 1 of 4, U+200B, {inside}",
            "Parus\tmajor": f"character 6 of 11, U+0009, {inside}",
            "\u200bx": f"character 1 of 2, U+200B, {inside}",
            "Parus major\n": f"character 12 of 12, U+000A, {inside}",
            "\ufeffParus": f"character 1 of 6, U+FEFF, {inside}",
            "Pa\u00adrus": f"character 3 of 6, U+00AD, {inside}",
            "Parus\u00admajor": f"character 6 of 11, U+00AD, {inside}",
            "Parus\ufe0f": f"character 6 of 6, U+FE0F, {inside}",
            # The place is counted in NFC: a and its accent are one character.
            "Pa\u0301\u00adrus": f"character 3 of 6, U+00AD, {inside}",
        }
        self.assertEqual(  # The message that SKILL.md quotes.
            "species: " + refused["Parus\u00admajor"],
            "species: character 6 of 11, U+00AD, is no part of a name",
        )
        full, analyze = self.MODEL, load(self.NAME)
        for text, fault in refused.items():
            for label, changes in [
                ("model.name", {"model": {**full, "name": text}}),
                ("model.version", {"model": {**full, "version": text}}),
                ("species", {"species": text}),
            ]:
                wanted = f"{label}: {fault}" if fault else f"{label} {self.NO_NAME}"
                with self.subTest(label, text=ascii(text)[:40]):
                    with self.assertRaises(ValueError) as caught:
                        analyze(self.case(**changes))
                    self.assertEqual(str(caught.exception), wanted)
        # A name is echoed in the form NFC, in which the letter a with an
        # acute accent is U+00E1 (Unicode Character Database), and in no
        # other way changed: its case stays. 1000 characters is the last
        # length inside, and 1000 letters with a combining accent are 1000
        # characters in NFC.
        for text, want in [
            ("PARUS MAJOR", "PARUS MAJOR"),
            ("Pa\u0301rus", "P\u00e1rus"),
            ("P\u00e1rus", "P\u00e1rus"),
            ("\u0301", "\u0301"),
            ("x", "x"),
            ("x" * 1000, "x" * 1000),
            ("a\u0301" * 1000, "\u00e1" * 1000),
            # Any number of spaces of any kind, and a joiner, inside a name.
            ("Parus  major", "Parus  major"),
            ("Parus\u00a0major", "Parus\u00a0major"),
            ("Parus \u3000 major", "Parus \u3000 major"),
            ("Pa\u200crus\u200dmajor", "Pa\u200crus\u200dmajor"),
            ("x" + "\u200d" * 998 + "x", "x" + "\u200d" * 998 + "x"),
        ]:
            with self.subTest(text=ascii(text)[:40]):
                self.assertEqual(self.named(analyze, text), (want, want, want))
        # The same by property, on generated texts of letters, combining
        # marks (U+0345 among them), precomposed letters, kinds of space,
        # joiners and format characters: a text whose NFC form is a name by
        # is_name() of tests/test_input_checks.py, which reads the Unicode
        # category of each character, comes back as that form, from its NFC
        # and its NFD spelling alike. Any other text is refused with the
        # message that fault_text() of that module writes for model.name,
        # the first of the three names that the helper reads.
        letters = "abAB19 \u00e9\u00c5\u212b\u1fb3\u00df\uac00\u1100\u1161abAB19"
        letters += "\u0301\u0323\u0345\u0308  \t\u00a0\u2003\u200b\ufeff\u00ad\x00"
        letters += "\u200c\u200d\u3000\ufe0f"
        rng = random.Random(11)
        accepted = declined = 0
        for _ in range(250):
            text = "".join(rng.choice(letters) for _ in range(rng.randint(1, 7)))
            want = unicodedata.normalize("NFC", text)
            for spelling in ("NFC", "NFD"):
                other = unicodedata.normalize(spelling, text)
                if is_name(want):
                    accepted += 1
                    found = self.named(analyze, other)
                    self.assertEqual(found, (want,) * 3, ascii(text))
                else:
                    declined += 1
                    with self.assertRaises(ValueError) as caught:
                        self.named(analyze, other)
                    wanted = fault_text("model.name", want)
                    self.assertEqual(str(caught.exception), wanted, ascii(text))
        self.assertGreater(min(accepted, declined), 100)

    def test_names_as_they_are_really_written(self):
        # The names of the review that found them refused: a Persian word
        # with U+200C, a Windows path with a Persian folder, a Sinhala file
        # name with U+200D, a Japanese file name with U+3000 and a name with
        # two spaces. Each is the model, its version and the species of the
        # worked example at once. A name is echoed and takes no part in the
        # fit, so the output is the committed output of the worked example
        # with that name in the three places. The three hold one text here,
        # which is no fault: the helper compares no name with another.
        usual = example_output(self.NAME)
        for label, name in REAL_NAMES.items():
            self.assertTrue(unicodedata.is_normalized("NFC", name), label)
            data = example_input(self.NAME)
            data["model"].update(name=name, version=name)
            data["species"] = name
            wanted = json.loads(json.dumps(usual))
            wanted["model"].update(name=name, version=name)
            wanted["species"] = name
            with self.subTest(label):
                output = run(self.NAME, **data)
                self.assertEqual(json.dumps(output), json.dumps(wanted))
        # Two names with one look are two echoes, not a fault: by hand, the
        # model without the joiner and the species with it.
        data = example_input(self.NAME)
        data["model"]["name"], data["species"] = "Parus major", "Pa\u200crus  major"
        output = run(self.NAME, **data)
        self.assertEqual(output["model"]["name"], "Parus major")
        self.assertEqual(output["species"], "Pa\u200crus  major")
        self.assert_outcome(output, usual["outcome"])

    def test_an_outcome_may_be_written_with_a_decimal_point(self):
        # SKILL.md: an outcome is the number 1 or 0, and 1.0 and 0.0 are
        # those numbers: pandas writes a column that also holds nulls that
        # way. With every outcome of the worked example as a float, with
        # none, and with every second one, the output is the committed
        # output of the worked example, digit for digit. Minus zero is zero.
        usual = json.dumps(example_output(self.NAME))
        whole = example_input(self.NAME)["validated"]
        self.assertTrue(all(type(outcome) is int for _, outcome in whole))
        self.assertEqual({outcome for _, outcome in whole}, {0, 1})
        floats = [[score, float(outcome)] for score, outcome in whole]
        self.assertTrue(all(type(outcome) is float for _, outcome in floats))
        mixed = [a if n % 2 else b for n, (a, b) in enumerate(zip(whole, floats))]
        minus = [[score, outcome or -0.0] for score, outcome in floats]
        self.assertIn("-0.0", json.dumps(minus))
        tables = {"floats": floats, "mixed": mixed, "minus zero": minus}
        for label, validated in tables.items():
            with self.subTest(label):
                data = dict(example_input(self.NAME), validated=validated)
                self.assertEqual(json.dumps(run(self.NAME, **data)), usual)
        # Through the command, as a file holds them.
        text = json.dumps(dict(example_input(self.NAME), validated=floats))
        self.assertIn("[3.0, 1.0]", text)
        with tempfile.TemporaryDirectory() as folder:
            file = f"{folder}/input.json"
            with open(file, "w", encoding="utf-8") as out:
                out.write(text)
            done = command(self.NAME, file)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(json.dumps(json.loads(done.stdout)), usual)
        # Any other number, and what is no number, is no outcome.
        for label, outcome in [
            ("a half", 0.5),
            ("two as a float", 2.0),
            ("minus one as a float", -1.0),
            ("minus a half", -0.5),
            ("just above one", 1.0000000000000002),
            ("just above zero", 5e-324),
            ("not a number", math.nan),
            ("infinity", math.inf),
            ("true", True),
            ("false", False),
            ("text", "1"),
            ("text with a point", "1.0"),
            ("a list", [1.0]),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(
                    ValueError, "^validated 15: outcome must be 0 or 1$"
                ):
                    run(self.NAME, **self.case(validated=whole + [[1.0, outcome]]))

    def test_no_fit_below_the_resolution(self):
        # SKILL.md: the fit is made on standard scores, and a slope there
        # that is not 0 and below 1e-20 in size is below what the fit
        # resolves: `undetermined`, and no fitted number. By hand, from the
        # first Newton step off the fit without a slope, which the fit
        # differs from by a part of the size of the slope itself:
        #     slope = (c * i / n) * (mean correct - mean incorrect)
        #             / (p * (1 - p) * sum of (score - mean)^2)
        # with c correct and i incorrect detections of n and p = c / n. Here
        # c = i = 2: one detection at 0, one at e * s and two at s, one of
        # them correct. With the detection at e * s correct the two means
        # differ by e * s / 2, the squares sum to s^2 and p * (1 - p) is 1/4,
        # so the slope is 2 * e / s. The spread, the largest distance of a
        # score from the mean score s / 2, is s / 2, so the slope in standard
        # scores is e. With s = 1e-15: e = 1.5e-20 is above the resolution,
        # slope 2 * 1.5e-20 / 1e-15 = 0.00003, and e = 9e-21 is below it.
        # The intercept is of the size of e, 0 at nine decimals, and the
        # standard error is the root of 1 / ((1/4) * s^2), which is 2 / s.
        # With the detection at e * s incorrect the slope is the same with a
        # minus sign. The slope is also worked out by decimal_line.
        unresolved = (
            "the fitted log odds change by less than 1e-20 over the spread of the "
            "validated scores, which is below what the fit resolves: no fit is reported"
        )
        unit = Fraction("1e-15")
        for outcome, sign in ((1, 1), (0, -1)):
            for e, resolved in (("1.5e-20", True), ("2e-20", True), ("1e-19", True),
                                ("9e-21", False), ("5e-21", False), ("1e-25", False)):
                with self.subTest(outcome=outcome, e=e):
                    near = float(Fraction(e) * unit)
                    rows = [[0.0, 1 - outcome], [near, outcome]]
                    rows += [[float(unit), 1], [float(unit), 0]]
                    output = self.calibrate(rows, target=0.5)
                    slope = float(round(sign * 2 * Fraction(e) / unit, 9))
                    reference = Fraction(decimal_line(rows, 80)[1])
                    self.assertEqual(float(round(reference, 9)), slope)
                    if not resolved:
                        self.assert_outcome(output, "undetermined")
                        self.assertEqual(output["reasons"], [unresolved])
                        for key in self.FIT_KEYS + ["threshold_score"]:
                            self.assertIsNone(output[key], key)
                        continue
                    self.assertEqual(output["slope"], slope)
                    self.assertEqual(output["intercept"], 0.0)
                    self.assertEqual(output["slope_standard_error"], 2e15)
                    if sign < 0:
                        self.assert_outcome(output, "finding", f"slope {slope} is at")
                        continue
                    # The log odds at every score are within 2 * e of 0, far
                    # above those of 0.5 less 0.0000000005: met at the lowest.
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["threshold_score"], 0.0)
                    self.assertIs(output["target_met_at_lowest_score"], True)
        # The same table in the unit 1: the slope 2 * e is 0 at nine decimals
        # on the side that is resolved, a finding of either sign, and on the
        # other side nothing is reported. Before, a slope of 0.0 was.
        for outcome in (0, 1):
            rows = [[0.0, 1 - outcome], [2e-20, outcome], [1.0, 1], [1.0, 0]]
            output = self.calibrate(rows)
            self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
            rows[1][0] = 9e-21
            output = self.calibrate(rows)
            self.assert_outcome(output, "undetermined")
            self.assertEqual(output["reasons"], [unresolved])
            self.assertIsNone(output["slope"])
        # A slope whose exact sign is 0 is 0, and is reported: the moved
        # detection back at the score 0.
        output = self.calibrate([[0.0, 0], [0.0, 1], [1.0, 1], [1.0, 0]])
        self.assert_outcome(output, "finding", "slope 0.0 is at or below zero")
        self.assert_fit(output, 0.0, 0.0, 2.0)
        # The input of the review. By the formula above, with c = i = 2: the
        # correct detections at 0 and 1e-110 and the incorrect ones at 1e-220
        # and 1e-110 have means that differ by -5e-221, the squares sum to
        # 1e-220 and the slope is -5e-221 / (1e-220 / 4) = -2. The spread is
        # 5e-111, so in standard scores the slope is -1e-110: no fit, where a
        # slope of 0.0 was reported. decimal_line gives the -2 as well.
        rows = [[0, 1], [1e-220, 0], [1e-110, 1], [1e-110, 0]]
        reference = Fraction(decimal_line(rows, 300)[1])
        self.assertEqual(float(round(reference, 9)), -2.0)
        output = self.calibrate(rows, target=0.75, scale="confidence")
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [unresolved])
        for key in self.FIT_KEYS + ["threshold_score"]:
            self.assertIsNone(output[key], key)
        # No two scores need lie close together. By the formula: the correct
        # detections at 1e-300 and 1e-200 and two incorrect ones at 5e-201
        # have means that differ by 5e-301, the squares sum to 5e-401 and the
        # slope is 5e-301 / (5e-401 / 4) = 4e100, which a float holds. The
        # spread is 5e-201: 2e-100 in standard scores, and no fit.
        rows = [[1e-300, 1], [1e-200, 1], [5e-201, 0], [5e-201, 0]]
        reference = Fraction(decimal_line(rows, 450)[1])
        self.assertAlmostEqual(float(reference) / 4e100, 1, delta=1e-9)
        output = self.calibrate(rows)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [unresolved])
        # Scores that lie close together are fitted where the slope is large
        # enough. By hand, with two_score_fit: 1 of 4 correct at 0 and 3 of 4
        # at 1e-110 is the line with the slope 2 ln 3 / 1e-110, and in
        # standard scores, where the two scores are -1 and 1, the slope ln 3.
        output = self.calibrate(self.rows((0, 1, 3), (1e-110, 3, 1)), target=0.75)
        self.assert_outcome(output, "pass")
        slope = 2 * math.log(3) * 1e110
        self.assertAlmostEqual(output["slope"] / slope, 1, delta=1e-12)

    def test_the_output_does_not_grow_with_the_input(self):
        # docs/skill-contract.md, "Cost": the bytes of the output against the
        # bytes of the input, for n rows and for 2n. By construction the
        # output holds two counts and no row, so with the same six scores it
        # grows by a digit of each count at most, and the ratio falls: for a
        # pass, for a finding (three incorrect detections above all others
        # bring the slope below zero) and for no fit (one score of 1e-25
        # among them leaves it too small to resolve).
        def sizes(rows, **changes):
            data = self.case(validated=rows, **changes)
            output = run(self.NAME, **data)
            self.assert_form(output)
            return output["outcome"], len(json.dumps(output)), len(json.dumps(data))

        groups = [(-1.5, 1, 4), (0.2, 2, 3), (1.1, 2, 2), (2.4, 4, 1), (3.9, 5, 1)]
        table = self.rows(*groups) * 20
        for outcome, rows in [
            ("pass", table),
            ("finding", table + [[900.0, 0]] * 300),
            ("undetermined", [[0.0, 1], [1e-25, 0], [1.0, 1], [1.0, 0]] * 100),
        ]:
            with self.subTest(outcome=outcome):
                found, small, small_input = sizes(rows)
                self.assertEqual(found, outcome)
                found, large, large_input = sizes(rows * 2)
                self.assertEqual(found, outcome)
                self.assertGreater(large_input, 1.9 * small_input)
                self.assertLessEqual(large, small + 2)
        # A name is echoed once and is 1000 characters at the most, here
        # letters that JSON writes with six bytes each: the output is not
        # larger than the input.
        long = "\u00e9" * 1000
        model = {**self.MODEL, "name": long, "version": long}
        _, small, small_input = sizes(table, species=long, model=model)
        self.assertLess(small, small_input)
        # The settings are the only part of the input that is echoed whole,
        # and the command prints each of their values on a line of its own
        # behind 20 spaces at the most (see the test of their depth): at most
        # 23 bytes for each value or bracket, for 3**7 and for 4**7 numbers
        # on the eighth level alike.
        for width in (3, 4):
            deep = 1
            for _ in range(7):
                deep = [deep] * width
            data = self.case(model={**self.MODEL, "settings": {"s": deep}})
            printed = json.dumps(run(self.NAME, **data), indent=2)
            size = len(json.dumps(data, separators=(",", ":")))
            self.assertLessEqual(len(printed), 23 * size, width)

    def test_the_file_is_read_so_that_a_range_sees_what_was_written(self):
        # docs/skill-contract.md, "Helper": the command reads the file with
        # load, so that a range check sees the number that was written.
        # json.loads alone reads the score 1e-400 as 0 and 1e400 as infinity,
        # rounds a target of 19 decimals, and keeps the last of two keys. Each
        # text here is the worked example with one such change, and each is
        # refused where json.loads lets it through to a result.
        module = runpy.run_path(str(SKILLS / self.NAME / "scripts/analyze.py"))
        read, analyze = module["load"], module["analyze"]
        text = json.dumps(self.case())
        self.assert_outcome(analyze(read(text)), "pass")
        for number, old, new in [
            ("1e-400", "[0.0, 0]", "[1e-400, 0]"),
            ("-1e-400", "[0.0, 0]", "[-1e-400, 0]"),
            ("1e400", "[3.0, 0]", "[1e400, 0]"),
            ("0.7500000000000000001", ": 0.75}", ": 0.7500000000000000001}"),
            (None, '"scale": "logit"', '"scale": "confidence", "scale": "logit"'),
            (None, '"min_conf": 0.01', '"min_conf": 0.5, "min_conf": 0.01'),
        ]:
            with self.subTest(new=new):
                self.assertIn(old, text)
                changed = text.replace(old, new, 1)
                wrong = f"^a float does not hold the number {number}: 15 digits"
                if number is None:
                    wrong = "^an object holds one key twice$"
                with self.assertRaisesRegex(ValueError, wrong):
                    read(changed)
                if number != "1e400":  # The settings must hold JSON: no infinity.
                    self.assert_form(analyze(json.loads(changed)))
        # A score of 15 digits and one written from a float are read as
        # written, and -0.0 is the score 0.
        changed = text.replace("[0.0, 0]", "[-0.0, 0]")
        output = analyze(read(changed.replace("3.0", "2.99999999999999")))
        self.assertEqual(output["score_range"], [0.0, 2.99999999999999])
        self.assertEqual(math.copysign(1, output["score_range"][0]), 1)

    def test_threshold_between_scores_less_than_nine_decimals_apart(self):
        # By hand, with two score values (see two_score_fit): 1 of 4 is
        # correct at the score 0.2499999999 and 3 of 4 at 0.2500000001, so
        # the logits are -ln 3 and ln 3, and the line reaches the target
        # 0.5, whose logit is 0, halfway between the scores, at 0.25. That
        # is a number of nine decimals above the lower score and not above
        # the higher one, so it is the threshold: the validated scores are
        # 0.0000000002 apart, and the threshold is neither of them.
        rows = self.rows((0.2499999999, 1, 3), (0.2500000001, 3, 1))
        output = self.calibrate(rows, target=0.5, scale="confidence")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.25)
        self.assertNotIn(0.25, [score for score, _ in rows])
        # By hand: a target of 0.75 is the fitted probability at the higher
        # score, and the line reaches it there. Rounded to nine decimals
        # that score is 0.25, where the fitted probability is 1/2, and the
        # next number, 0.250000001, is above the higher score. So the
        # threshold is the higher score as it was written.
        output = self.calibrate(rows, target=0.75, scale="confidence")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.2500000001)
        # By hand: no number of nine decimals lies above 0.2499999991 and
        # not above 0.2499999999, since 0.249999999 is below both and 0.25
        # is above both. The threshold is then the higher validated score,
        # here for the target 0.5, which the line reaches between the two.
        rows = self.rows((0.2499999991, 1, 3), (0.2499999999, 3, 1))
        output = self.calibrate(rows, target=0.5, scale="confidence")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["threshold_score"], 0.2499999999)

    def test_log_odds_from_the_printed_coefficients(self):
        # SKILL.md names the roundings that the log odds worked out from the
        # printed intercept and slope carry. The bound here is worked out
        # from them: 0.0000000005 times one plus the size of the score, for
        # the nine decimals, and about 1e-16 times the sizes of the intercept
        # and of the slope times the score, for the digits of a float. By
        # hand, with two score values (see two_score_fit): 1 of 4 is correct
        # at the score 0 and 3 of 4 at 1e9. The intercept is -ln 3, printed
        # as -1.098612289. The slope is 2 ln 3 / 1e9 = 0.000000002197,
        # printed as 0.000000002. The log odds from the two printed numbers
        # at the score 1e9 are
        # -1.098612289 + 2 = 0.901387711, where the fit has ln 3 =
        # 1.098612289: off by 0.197224577, which is the 0.000000000197 that
        # the slope lost, times 1e9. The size of the intercept times 1e-16
        # is 1.1e-16 and says nothing about it.
        rows = self.rows((0, 1, 3), (1e9, 3, 1))
        output = self.calibrate(rows, target=0.5)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["intercept"], -1.098612289)
        self.assertEqual(output["slope"], 0.000000002)
        # By hand: the logit 0 of the target 0.5 lies halfway.
        self.assertEqual(output["threshold_score"], 500000000.0)
        off = math.log(3) - (output["intercept"] + output["slope"] * 1e9)
        self.assertAlmostEqual(off, 0.197224577, delta=1e-9)
        self.assertLessEqual(off, 0.0000000005 * (1 + 1e9))
        self.assertGreater(off, 1e9 * abs(output["intercept"]) * 1e-16)
        # Independent calculation, in decimals of 60 digits, of the same
        # two-score fit for scores of many sizes and for every count from 1
        # to 5: the log odds from the printed numbers at either score are
        # within that distance of the logit of the share correct there, with
        # 1.2e-16 for the digits of a float, which is half the distance
        # between two floats next to each other.
        rng = random.Random(12)
        tried = 0
        with decimal.localcontext() as context:
            context.prec = 60
            for exponent in range(-9, 12):
                for _ in range(8):
                    low = round(rng.uniform(-9, 9), 3) * 10.0**exponent
                    high = low + round(rng.uniform(0.001, 9), 3) * 10.0**exponent
                    counts = [rng.randint(1, 5) for _ in range(4)]
                    if high <= low or counts[2] * counts[1] <= counts[0] * counts[3]:
                        continue  # One score, or a slope that is not above zero.
                    logits = [
                        (Decimal(counts[0]) / counts[1]).ln(),
                        (Decimal(counts[2]) / counts[3]).ln(),
                    ]
                    table = self.rows((low, *counts[:2]), (high, *counts[2:]))
                    output = self.calibrate(table, target=0.5)
                    if output["slope"] is None:
                        continue
                    a, b = Decimal(output["intercept"]), Decimal(output["slope"])
                    for score, logit in zip((low, high), logits):
                        x = Decimal(str(score))
                        float_digits = Decimal("1.2e-16") * (abs(a) + abs(b * x))
                        nine_decimals = Decimal("5e-10") * (1 + abs(x))
                        self.assertLessEqual(
                            abs(a + b * x - logit),
                            nine_decimals + float_digits,
                            (low, high, counts),
                        )
                        tried += 1
        # The loop must not pass because it ran over nothing.
        self.assertGreater(tried, 100)

    def test_malformed_model_species_and_scale(self):
        full = self.MODEL
        for label, changes in [
            ("a model version that is null", {"model": {**full, "version": None}}),
            ("a blank model version", {"model": {**full, "version": "  "}}),
            ("a version before a space", {"model": {**full, "version": "2.4 "}}),
            ("a model name that is a list", {"model": {**full, "name": ["x"]}}),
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

    def test_missing_required_keys(self):
        required = "model species scale validated target_probability"
        self.assert_requires(*required.split())

    def test_command_reports_malformed_input(self):
        # By construction: the outcome of the second row is 2.
        data = self.case(validated=[[0.5, 1], [0.7, 2]])
        self.assert_command_rejects(data, "validated 2: outcome must be 0 or 1")
