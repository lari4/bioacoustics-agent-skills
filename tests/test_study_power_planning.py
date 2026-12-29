"""Tests for the study-power-planning skill.

Every expected number carries a comment that names its route: by hand from
the printed normal table, or the float nearest to a fraction written here.
No expected effect was copied from the helper. The scaffold is in
tests/test_input_checks.py.
"""

import json
import math
import tempfile
from fractions import Fraction
from pathlib import Path

from test_input_checks import (
    SKILLS,
    InputCheckTests,
    command,
    example_input,
    example_output,
    module,
)


NAME = "study-power-planning"
SUMMARY = (
    "Compute the minimum detectable effect of a planned two-group study "
    "with clips nested in individuals."
)

# Written from the hand derivation, not from the helper. The command prints
# this text on Python 3.11 and on Python 3.13.
PINNED = """\
{
  "outcome": "finding",
  "reasons": [
    "minimum_detectable_effect 1.621 at icc 1.000000 exceeds smallest_effect_of_interest 1.500000"
  ],
  "individuals_per_group": 8,
  "clips_per_individual": 2,
  "alpha": 0.05,
  "power": 0.9,
  "observations_per_group": 16,
  "smallest_effect_of_interest": 1.5,
  "effects": [
    {
      "icc": 0.0,
      "design_effect": 1.0,
      "effective_n": 16.0,
      "minimum_detectable_effect": 1.146
    },
    {
      "icc": 0.5,
      "design_effect": 1.5,
      "effective_n": 10.666666666666666,
      "minimum_detectable_effect": 1.404
    },
    {
      "icc": 1.0,
      "design_effect": 2.0,
      "effective_n": 8.0,
      "minimum_detectable_effect": 1.621
    }
  ]
}
"""


def planned(**over):
    """Return the worked example with the given keys replaced."""
    data = example_input(NAME)
    data.update(over)
    return data


class StudyPowerPlanningTests(InputCheckTests):
    """Minimum detectable effect of a two-group study with equal clusters."""

    NAME = NAME
    OUTPUT_KEYS = (
        "outcome reasons individuals_per_group clips_per_individual alpha "
        "power observations_per_group smallest_effect_of_interest effects"
    ).split()

    def analyze(self, given):
        return module(self.NAME)["analyze"](given)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand from NIST/SEMATECH section 1.3.6.7.1, read 2026-12-29.
        # Each five-decimal area is within 0.000005 of the true area. The
        # standard density, printed in section 1.3.6.6.1, is
        # exp(-x^2/2) / sqrt(2 * pi). Its derivative is -x times that
        # density, so the density falls as z grows and a secant bounds it.
        # Z at 0.975 is in (1.959912, 1.960090): area 0.47500 at 1.96, the
        # secant to 0.47558 at 1.97, and the secant from 1.97 to 0.47615
        # at 1.98. Z at 0.900 is in (1.281488, 1.281599): area 0.39973 at
        # 1.28 is below 0.40000 and 0.40147 at 1.29 is above it; the
        # secants use 0.39796 at 1.27 and 0.40320 at 1.30.
        # The sum of the quantiles is in (3.241401, 3.241689).
        # m = 8 * 2 = 16. The square-root factors below were bounded by
        # integer squares to within 1e-18, and that width is inside the
        # margin to the rounding boundary.
        # ICC 0: DE = 1, effective n = 16, factor = sqrt(1/8).
        # The product is in (1.146008, 1.146110), which rounds half up
        # to 1.146.
        # ICC 0.5: DE = 3/2, effective n = 32/3, factor = sqrt(3/16).
        # The product is in (1.403567, 1.403693), which rounds half up
        # to 1.404.
        # ICC 1: DE = 2, effective n = 8, factor = 1/2.
        # The product is in (1.620700, 1.620845), which rounds half up
        # to 1.621.
        # 1.621 exceeds 1.5. 1.146 and 1.404 do not.
        output = self.analyze(example_input(self.NAME))
        self.assertEqual(output, example_output(self.NAME))
        self.assertEqual(output, json.loads(PINNED))
        self.assertIs(type(output["individuals_per_group"]), int)
        self.assertIs(type(output["clips_per_individual"]), int)
        self.assertEqual(output["observations_per_group"], 8 * 2)
        effects = output["effects"]
        self.assertEqual(effects[0]["design_effect"], float(Fraction(1)))
        self.assertEqual(effects[0]["effective_n"], float(Fraction(16)))
        self.assertEqual(effects[0]["minimum_detectable_effect"], 1.146)
        self.assertEqual(effects[1]["design_effect"], float(Fraction(3, 2)))
        self.assertEqual(effects[1]["effective_n"], float(Fraction(32, 3)))
        self.assertEqual(effects[1]["minimum_detectable_effect"], 1.404)
        self.assertEqual(effects[2]["design_effect"], float(Fraction(2)))
        self.assertEqual(effects[2]["effective_n"], float(Fraction(8)))
        self.assertEqual(effects[2]["minimum_detectable_effect"], 1.621)
        self.assert_outcome(
            output,
            "finding",
            "1.621",
            "icc 1.000000",
            "1.500000",
        )

    def test_pinned_example_text(self):
        # The same digits on every Python. The literal is the derivation.
        written = (SKILLS / self.NAME / "examples/output.json").read_text(
            encoding="utf-8"
        )
        self.assertEqual(written, PINNED)
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, PINNED)

    def test_a_correlation_of_0_is_the_unclustered_study(self):
        # ICC 0 has DE = 1, so 8 individuals and 2 clips are the same design
        # as 16 individuals and 1 clip: m = 16 and the factor is sqrt(1/8).
        # The product interval (1.146008, 1.146110) rounds to 1.146.
        clustered = self.analyze(planned(icc_values=[0]))
        plain = self.analyze(
            planned(individuals_per_group=16, clips_per_individual=1, icc_values=[0])
        )
        self.assertEqual(clustered["effects"], plain["effects"])
        self.assertEqual(plain["effects"][0]["design_effect"], float(Fraction(1)))
        self.assertEqual(plain["effects"][0]["effective_n"], float(Fraction(16)))
        self.assertEqual(plain["effects"][0]["minimum_detectable_effect"], 1.146)
        self.assertEqual(plain["observations_per_group"], 16)

    def test_a_correlation_of_1_is_one_clip_per_individual(self):
        # ICC 1 and 2 clips: DE = 2, m = 16, factor = 1/2, effective n = 8.
        # Eight individuals and one clip: DE = 1, m = 8, factor = 1/2.
        # The product interval (1.620700, 1.620845) rounds to 1.621.
        nested = self.analyze(planned(icc_values=[1]))
        single = self.analyze(
            planned(individuals_per_group=8, clips_per_individual=1, icc_values=[0])
        )
        self.assertEqual(nested["effects"][0]["design_effect"], float(Fraction(2)))
        self.assertEqual(nested["effects"][0]["effective_n"], float(Fraction(8)))
        self.assertEqual(single["effects"][0]["design_effect"], float(Fraction(1)))
        self.assertEqual(single["effects"][0]["effective_n"], float(Fraction(8)))
        self.assertEqual(nested["effects"][0]["minimum_detectable_effect"], 1.621)
        self.assertEqual(
            nested["effects"][0]["minimum_detectable_effect"],
            single["effects"][0]["minimum_detectable_effect"],
        )

    def test_the_effect_does_not_fall_as_the_correlation_rises(self):
        # One clip: DE stays 1, so the effect is the same at every
        # correlation. m = 8 and the factor is 1/2, which rounds to 1.621.
        flat = self.analyze(planned(clips_per_individual=1, icc_values=[0, 1]))
        self.assertEqual(flat["effects"][0]["minimum_detectable_effect"], 1.621)
        self.assertEqual(
            flat["effects"][0]["minimum_detectable_effect"],
            flat["effects"][1]["minimum_detectable_effect"],
        )
        # Two clips: the three table intervals rise, 1.146 < 1.404 < 1.621.
        rising = self.analyze(planned())
        effects = [row["minimum_detectable_effect"] for row in rising["effects"]]
        self.assertEqual(effects, [1.146, 1.404, 1.621])
        # A tenth-step grid is not pinned in the middle. The effect is an
        # increasing function of the correlation, so the rounded values do
        # not fall. The ends are the pinned 1.146 and 1.621.
        grid = self.analyze(planned(icc_values=[index / 10 for index in range(11)]))
        found = [row["minimum_detectable_effect"] for row in grid["effects"]]
        self.assertEqual(found, sorted(found))
        self.assertEqual(found[0], 1.146)
        self.assertEqual(found[5], 1.404)
        self.assertEqual(found[10], 1.621)
        self.assertLess(found[0], found[10])

    def test_order_does_not_change_the_result(self):
        shuffled = self.analyze(planned(icc_values=[1, 0, 0.5, 0]))
        ordered = self.analyze(planned(icc_values=[0, 0, 0.5, 1]))
        self.assertEqual(shuffled, ordered)
        self.assertEqual(len(ordered["effects"]), 4)
        self.assertEqual(ordered["effects"][0]["icc"], float(Fraction(0)))
        self.assertEqual(ordered["effects"][1]["icc"], float(Fraction(0)))

    def test_finding_when_any_correlation_exceeds_the_limit(self):
        # 1.621 exceeds 1.5, and the other two rounded effects do not.
        one = self.analyze(planned())
        self.assert_outcome(one, "finding", "1.621")
        self.assertEqual(len(one["reasons"]), 1)
        # A limit of 1 is below 1.146, 1.404 and 1.621, so all three fail.
        # The lines follow the correlations, and the limit prints as 1.000000.
        three = self.analyze(planned(smallest_effect_of_interest=1))
        self.assertEqual(
            three["reasons"],
            [
                "minimum_detectable_effect 1.146 at icc 0.000000 exceeds "
                "smallest_effect_of_interest 1.000000",
                "minimum_detectable_effect 1.404 at icc 0.500000 exceeds "
                "smallest_effect_of_interest 1.000000",
                "minimum_detectable_effect 1.621 at icc 1.000000 exceeds "
                "smallest_effect_of_interest 1.000000",
            ],
        )
        self.assert_outcome(three, "finding")

    def test_pass_and_a_rounded_effect_equal_to_its_limit(self):
        # 1.621 equals the largest rounded effect, so it does not fail.
        # 1.146 and 1.404 are below it.
        matched = self.analyze(planned(smallest_effect_of_interest=1.621))
        self.assert_outcome(matched, "pass")
        self.assertEqual(matched["reasons"], [])
        # The same rule for the other two rounded effects, each alone.
        only_zero = self.analyze(
            planned(icc_values=[0], smallest_effect_of_interest=1.146)
        )
        only_half = self.analyze(
            planned(icc_values=[0.5], smallest_effect_of_interest=1.404)
        )
        self.assert_outcome(only_zero, "pass")
        self.assert_outcome(only_half, "pass")
        # 1.621 exceeds 1.6208. The table interval lies above 1.6205, so the
        # effect rounds to 1.621, and the comparison uses that rounded number.
        above = self.analyze(planned(icc_values=[1], smallest_effect_of_interest=1.6208))
        self.assert_outcome(above, "finding", "1.621", "1.620800")

    def test_undetermined_when_the_limit_is_not_declared(self):
        absent = example_input(self.NAME)
        del absent["smallest_effect_of_interest"]
        for given in (absent, planned(smallest_effect_of_interest=None)):
            output = self.analyze(given)
            self.assert_outcome(output, "undetermined", "not declared")
            self.assertIsNone(output["smallest_effect_of_interest"])
            self.assertEqual(output["effects"], example_output(self.NAME)["effects"])

    def test_whole_numbers_written_as_1_point_0_and_2e1(self):
        # 1.0 and 2e1 are whole numbers. The output writes them as ints.
        # m = 20 * 1 = 20. The limit 1000 is above every effect this helper
        # can report: the factor is at most 1 and both quantiles are finite
        # inside the allowed range.
        output = self.analyze(
            planned(
                individuals_per_group=2e1,
                clips_per_individual=1.0,
                icc_values=[0],
                smallest_effect_of_interest=1000,
            )
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["individuals_per_group"], 20)
        self.assertIs(type(output["individuals_per_group"]), int)
        self.assertEqual(output["clips_per_individual"], 1)
        self.assertIs(type(output["clips_per_individual"]), int)
        self.assertEqual(output["observations_per_group"], 20)
        self.assertEqual(output["effects"][0]["design_effect"], float(Fraction(1)))
        self.assertEqual(output["effects"][0]["effective_n"], float(Fraction(20)))

    def test_one_minus_power_is_taken_from_the_decimal_that_was_written(self):
        # power 0.999999999999 leaves a tail of 1e-12. The float difference
        # 1 - 0.999999999999 is 9.99978e-13, which is another quantile.
        # By an independent route, bisection on 0.5 * erfc(z / sqrt(2)):
        # the tail 1e-12 gives z = 7.034483825, and 9.99978e-13 gives
        # 7.034486910. Z at 0.975 is 1.959963985, so the sums are 8.994447810
        # and 8.994450895. With 3 individuals of 17 clips and a correlation of
        # 0.5: DE = 1 + 16 * 0.5 = 9, m = 51, factor sqrt(18 / 51) =
        # 0.594088526. The products are 5.343498 and 5.343500, which round to
        # 5.343 and to 5.344. The first is the effect.
        z = 7.034483825301132
        self.assertAlmostEqual(0.5 * math.erfc(z / math.sqrt(2)) / 1e-12, 1, places=9)
        output = self.analyze(
            planned(
                individuals_per_group=3,
                clips_per_individual=17,
                alpha=0.05,
                power=0.999999999999,
                icc_values=[0.5],
            )
        )
        self.assertEqual(output["effects"][0]["minimum_detectable_effect"], 5.343)

    def test_both_ends_of_every_range(self):
        # Counts at each end. The design effect and the effective sample
        # size are exact fractions. The third decimal of a very large or
        # very small study is not pinned. A limit of 1000 does not fail:
        # the solved factor is at most 1.
        ends = (
            (2, 1, 0, Fraction(1), Fraction(2)),
            (2, 1, 1, Fraction(1), Fraction(2)),
            (1000000, 1, 0, Fraction(1), Fraction(1000000)),
            (2, 1000000, 0, Fraction(1), Fraction(2000000)),
            (2, 1000000, 1, Fraction(1000000), Fraction(2)),
            (1000000, 1000000, 0, Fraction(1), Fraction(10**12)),
            (1000000, 1000000, 1, Fraction(1000000), Fraction(1000000)),
        )
        for individuals, clips, icc, design, effective in ends:
            output = self.analyze(
                planned(
                    individuals_per_group=individuals,
                    clips_per_individual=clips,
                    icc_values=[icc],
                    smallest_effect_of_interest=1000,
                )
            )
            row = output["effects"][0]
            with self.subTest(individuals=individuals, clips=clips, icc=icc):
                self.assert_outcome(output, "pass")
                self.assertEqual(output["observations_per_group"], individuals * clips)
                self.assertEqual(row["design_effect"], float(design))
                self.assertEqual(row["effective_n"], float(effective))
                self.assertIs(type(row["minimum_detectable_effect"]), float)
        # Two individuals and one clip: the factor is 1, so the effect is
        # the sum of the quantiles. That sum is in (3.241401, 3.241689),
        # which crosses 3.2415. The third decimal is 3.241 or 3.242.
        edge = self.analyze(
            planned(
                individuals_per_group=2,
                clips_per_individual=1,
                icc_values=[1],
                smallest_effect_of_interest=1000,
            )
        )
        self.assertIn(edge["effects"][0]["minimum_detectable_effect"], (3.241, 3.242))
        # alpha of 1e-12 and of 0.5, and power of 1 - 1e-12 and just above
        # alpha. Each call has to return a finite effect. The third decimal
        # is not pinned: a tail of 1e-12 is past the last rows of the table.
        accepted = (
            {"alpha": 1e-12, "power": 0.9},
            {"alpha": 0.5, "power": 0.9},
            {"alpha": 0.05, "power": 1 - 1e-12},
            {"alpha": 0.5, "power": math.nextafter(0.5, 1)},
            {"alpha": 1e-12, "power": 1 - 1e-12},
        )
        for values in accepted:
            output = self.analyze(
                planned(**values, icc_values=[0], smallest_effect_of_interest=1000)
            )
            effect = output["effects"][0]["minimum_detectable_effect"]
            with self.subTest(values=values):
                self.assert_outcome(output, "pass")
                self.assertEqual(output["alpha"], values["alpha"])
                self.assertEqual(output["power"], values["power"])
                self.assertTrue(math.isfinite(effect))
                self.assertGreater(effect, 0)
        # Twenty correlations are inside. Zero is the smallest effect, and
        # 1.146 exceeds a limit of 1, so every row is a finding. There is
        # no 21st line.
        wide = self.analyze(
            planned(
                icc_values=[index / 19 for index in range(20)],
                smallest_effect_of_interest=1,
            )
        )
        self.assertEqual(len(wide["effects"]), 20)
        self.assertEqual(len(wide["reasons"]), 20)
        self.assertEqual(wide["effects"][0]["minimum_detectable_effect"], 1.146)
        self.assertEqual(wide["effects"][-1]["minimum_detectable_effect"], 1.621)
        self.assert_outcome(wide, "finding")

    def test_malformed_input(self):
        analyze = self.analyze
        self.assert_requires(
            "individuals_per_group",
            "clips_per_individual",
            "alpha",
            "power",
            "icc_values",
        )
        with self.assertRaises(ValueError):
            analyze([])
        for value in (1, 1000001, 1.5, True, False, 10**400, -1, math.inf, math.nan):
            with self.subTest(individuals=value):
                with self.assertRaises(ValueError) as caught:
                    analyze(planned(individuals_per_group=value))
                self.assertNotIsInstance(caught.exception, OverflowError)
                self.assertIn("whole number", str(caught.exception))
        for value in (0, 1000001, 1.5, True, False, 10**400, math.nan):
            with self.subTest(clips=value):
                with self.assertRaises(ValueError) as caught:
                    analyze(planned(clips_per_individual=value))
                self.assertNotIsInstance(caught.exception, OverflowError)
                self.assertIn("whole number", str(caught.exception))
        for value in (
            0,
            -1,
            math.nextafter(1e-12, 0),
            math.nextafter(0.5, 1),
            1,
            True,
            False,
            "0.05",
            None,
            math.nan,
            math.inf,
        ):
            with self.subTest(alpha=value):
                with self.assertRaisesRegex(ValueError, "1e-12 to 0.5"):
                    analyze(planned(alpha=value))
        for value in (0.05, 0.04, 1, math.nextafter(1 - 1e-12, 2), True, None, math.nan):
            with self.subTest(power=value):
                with self.assertRaisesRegex(ValueError, "above alpha"):
                    analyze(planned(power=value))
        for value in (-0.1, 1.1, math.nextafter(0, -1), math.nextafter(1, 2), True, "0", None):
            with self.subTest(icc=value):
                with self.assertRaisesRegex(ValueError, "icc 1 must be a number from 0 to 1"):
                    analyze(planned(icc_values=[value]))
        for value in (None, "text", 1, 1.5, True, {}):
            with self.subTest(icc_values=type(value).__name__):
                with self.assertRaisesRegex(ValueError, "1 to 20"):
                    analyze(planned(icc_values=value))
        with self.assertRaisesRegex(ValueError, "1 to 20"):
            analyze(planned(icc_values=[]))
        marked = [0] * 20 + ["NOT-READ"]
        with self.assertRaisesRegex(ValueError, "1 to 20") as caught:
            analyze(planned(icc_values=marked))
        self.assertNotIn("NOT-READ", str(caught.exception))
        # null is not a wrong type here: it means the limit was not declared.
        for value in (True, False, "1.5", [], math.nan):
            with self.subTest(limit=value):
                with self.assertRaises(ValueError):
                    analyze(planned(smallest_effect_of_interest=value))
        for value in (0, 1e-7, math.nextafter(1e-6, 0), 1000.1, 10**400):
            with self.subTest(limit=value):
                with self.assertRaisesRegex(ValueError, "1e-6 to 1000"):
                    analyze(planned(smallest_effect_of_interest=value))
        # An extra key is ignored. A deep value in a checked place is a
        # type error, and the helper does not walk it.
        self.assertEqual(self.analyze(planned(note="ignored")), self.analyze(planned()))
        deep = []
        for _ in range(100000):
            deep = [deep]
        with self.assertRaises(ValueError):
            analyze(planned(alpha=deep))
        with self.assertRaises(ValueError):
            analyze(planned(icc_values=[deep]))

    def test_command(self):
        self.assert_command_rejects(planned(alpha=0), "1e-12 to 0.5")
        self.assert_command_rejects(planned(power=0.05), "above alpha")
        self.assert_command_rejects(planned(individuals_per_group=1.5), "whole number")
        self.assert_command_rejects(planned(icc_values=[1.5]), "from 0 to 1")
        self.assert_command_rejects(planned(icc_values=[]), "1 to 20")
        usage = command(self.NAME)
        self.assertNotEqual(usage.returncode, 0)
        self.assertEqual(usage.stdout, "")
        self.assertIn("Usage:", usage.stderr)
        plain = (SKILLS / self.NAME / "examples/input.json").read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            text = plain.decode("utf-8").rstrip()[:-1] + ', "zz": {"a": 1, "a": 1}}'
            file.write_text(text, encoding="utf-8")
            doubled = command(self.NAME, str(file))
            self.assertNotEqual(doubled.returncode, 0)
            self.assertEqual(doubled.stdout, "")
            self.assertIn("one key twice", doubled.stderr)
            text = plain.decode("utf-8").rstrip()[:-1] + ', "zz": [-1e-400]}'
            file.write_text(text, encoding="utf-8")
            tiny = command(self.NAME, str(file))
            self.assertNotEqual(tiny.returncode, 0)
            self.assertEqual(tiny.stdout, "")
            self.assertIn("a float does not hold the number", tiny.stderr)

    def test_the_output_grows_no_faster_than_the_list(self):
        # One effect object per correlation. The object is longer than the
        # number in the input, so the ratio of the byte counts rises toward
        # a constant. Twice the list must not make more than twice the
        # output. Twenty is the bound that keeps that larger output finite.
        sizes = []
        for count in (5, 10):
            given = planned(icc_values=[0] * count, smallest_effect_of_interest=1000)
            output = self.analyze(given)
            self.assertEqual(len(output["effects"]), count)
            self.assertEqual(output["reasons"], [])
            self.assertEqual(output["outcome"], "pass")
            sizes.append(len(json.dumps(output, indent=2)))
        self.assertLessEqual(sizes[1], 2 * sizes[0])
