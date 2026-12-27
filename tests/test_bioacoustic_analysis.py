"""Tests for the bioacoustic-analysis skill.

Every expected number carries a comment that names its route: by hand, or an
independent calculation. The scaffold is in tests/test_input_checks.py.
"""

import json
import math
import tempfile
from fractions import Fraction
from pathlib import Path

from test_input_checks import InputCheckTests, command, example_input, run


# The worked example: samples 0, 0.5, -0.5, 1 and rate 4.
# By hand: duration 4/4 = 1 s, peak 1, mean (0 + 0.5 - 0.5 + 1) / 4 = 0.25,
# squares 0 + 0.25 + 0.25 + 1 = 1.5, mean square 1.5/4 = 0.375 = 3/8.
# One sample of the four has absolute value at least 0.999, so the share is 1/4.
WORKED = {"samples": [0, 0.5, -0.5, 1], "rate": 4}
UNDECLARED = [
    "max_peak is not declared, so the peak was not judged",
    "max_abs_dc is not declared, so the dc offset was not judged",
    "min_rms is not declared, so the rms was not judged",
    "max_near_clip_fraction is not declared, so the near-clip fraction was not judged",
]


def limits(**values):
    """Return the four limits, each 1 unless the caller sets it.

    A minimum root mean square of 0 is met by every recording. A maximum of 1
    is met by every sample, mean and near-clip share inside the input range.
    """
    found = {
        "max_peak": 1,
        "max_abs_dc": 1,
        "min_rms": 0,
        "max_near_clip_fraction": 1,
    }
    found.update(values)
    return found


class BioacousticAnalysisTests(InputCheckTests):
    """Recording quality: duration, peak, dc offset, rms and near-clip share."""

    NAME = "bioacoustic-analysis"
    OUTPUT_KEYS = (
        "outcome reasons duration_s peak dc rms near_clip_fraction"
    ).split()

    def test_worked_example(self):
        data = example_input(self.NAME)
        self.assertEqual(data, WORKED)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], UNDECLARED)
        # By hand, as in the comment above WORKED. 3/8 is a float exactly, so
        # the reported root is the correctly rounded square root of 3/8.
        self.assertEqual(output["duration_s"], 1.0)
        self.assertEqual(output["peak"], 1.0)
        self.assertEqual(output["dc"], 0.25)
        self.assertEqual(output["rms"], math.sqrt(0.375))
        self.assertEqual(output["near_clip_fraction"], 0.25)

    def test_pass_when_every_limit_holds_with_equality(self):
        # By hand, from WORKED: the peak is 1, the absolute mean is 0.25 and
        # the near-clip share is 0.25. The mean square 0.375 is not below
        # 0.5 squared, which is 0.25. Equality is not a miss.
        output = run(
            self.NAME,
            **WORKED,
            max_peak=1,
            max_abs_dc=0.25,
            min_rms=0.5,
            max_near_clip_fraction=0.25,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])

    def test_equality_holds_in_the_decimals_that_were_written(self):
        # By hand: (0.1 + 0.2) / 2 = 0.15, and (0.01 + 0.49) / 2 = 0.25, whose
        # root is 0.5. Floats give 0.15000000000000002 and a sum of squares of
        # 0.49999999999999994, so a comparison of floats would miss both limits.
        self.assertGreater(math.fsum([0.1, 0.2]) / 2, 0.15)
        output = run(self.NAME, samples=[0.1, 0.2], rate=1, **limits(max_abs_dc=0.15))
        self.assert_outcome(output, "pass")
        self.assertLess(math.fsum([0.1 * 0.1, 0.7 * 0.7]) / 2, 0.5 ** 2)
        output = run(self.NAME, samples=[0.1, 0.7], rate=1, **limits(min_rms=0.5))
        self.assert_outcome(output, "pass")

    def test_near_clip_fraction_above_its_limit(self):
        # By hand: one of the two samples is at least 0.999, so the share is
        # 1/2, above 0.4. The other three limits hold.
        output = run(
            self.NAME, samples=[1, 0], rate=1, **limits(max_near_clip_fraction=0.4)
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            ["near_clip_fraction 0.500000 exceeds max_near_clip_fraction 0.400000"],
        )

    def test_square_comparison_for_the_root_mean_square(self):
        # By hand: two samples of 0.5. The mean square is 0.25 and the root
        # mean square is 0.5. A limit of 0.5 meets it. The next float above
        # 0.5 has a square above 0.25, so the mean square is below that limit.
        level = {"samples": [0.5, 0.5], "rate": 1}
        output = run(self.NAME, **level, **limits(min_rms=0.5))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["rms"], 0.5)
        above = math.nextafter(0.5, 1)
        output = run(self.NAME, **level, **limits(min_rms=above))
        self.assert_outcome(output, "finding", "is below min_rms")

    def test_finding_wins_over_a_limit_that_is_not_declared(self):
        # By hand, from WORKED: the peak is 1, which is above 0.5. The dc
        # limit and the near-clip limit hold. min_rms is absent.
        output = run(
            self.NAME,
            **WORKED,
            max_peak=0.5,
            max_abs_dc=1,
            max_near_clip_fraction=1,
        )
        self.assert_outcome(output, "finding", "exceeds max_peak", "min_rms is not declared")
        self.assertEqual(
            output["reasons"],
            [
                "peak 1.000000 exceeds max_peak 0.500000",
                "min_rms is not declared, so the rms was not judged",
            ],
        )

    def test_null_limit_is_the_same_as_leaving_it_out(self):
        output = run(self.NAME, **WORKED, **{**limits(), "max_peak": None})
        self.assert_outcome(output, "undetermined", "max_peak is not declared")
        self.assertEqual(len(output["reasons"]), 1)

    def test_negative_mean_is_judged_by_its_absolute_value(self):
        # By hand: samples -1 and 0. The mean is -0.5 and its absolute value
        # is 0.5. The peak is 1. No sample reaches 0.999.
        data = {"samples": [-1, 0], "rate": 2, **limits(max_abs_dc=0.5)}
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["dc"], -0.5)
        output = run(self.NAME, **{**data, "max_abs_dc": 0.4})
        self.assert_outcome(output, "finding", "absolute dc 0.500000 exceeds max_abs_dc")

    def test_near_clip_boundary(self):
        # 0.999 is the level in references/sources.md. The next float below it
        # is a smaller decimal, so it is not near a clip. One sample, so the
        # share is 1 or 0.
        output = run(self.NAME, samples=[0.999], rate=1, **limits())
        self.assertEqual(output["near_clip_fraction"], 1.0)
        below = math.nextafter(0.999, 0)
        self.assertLess(Fraction(str(below)), Fraction("0.999"))
        output = run(self.NAME, samples=[below], rate=1, **limits())
        self.assertEqual(output["near_clip_fraction"], 0.0)

    def test_sample_order_and_key_order_do_not_change_the_result(self):
        base = {**WORKED, **limits(max_peak=0.5)}
        first = run(self.NAME, **base)
        for samples in (
            [1, -0.5, 0.5, 0],
            [0.5, 1, 0, -0.5],
            [-0.5, 0, 1, 0.5],
        ):
            self.assertEqual(run(self.NAME, **{**base, "samples": samples}), first)
        reordered = {
            "max_near_clip_fraction": 1,
            "samples": [1, -0.5, 0.5, 0],
            "min_rms": 0,
            "rate": 4,
            "max_abs_dc": 1,
            "max_peak": 0.5,
        }
        self.assertEqual(run(self.NAME, **reordered), first)

    def test_both_ends_of_each_range(self):
        def accepted(**data):
            output = run(self.NAME, **{**limits(), **data})
            self.assertIn(output["outcome"], ("pass", "finding", "undetermined"))
            return output

        accepted(samples=[1], rate=1)
        accepted(samples=[-1], rate=1)
        accepted(samples=[0], rate=1e-12)
        accepted(samples=[0], rate=1e9)
        accepted(samples=[0], rate=1, **limits(max_peak=0, max_abs_dc=0, min_rms=1))
        # By hand: one sample at the slowest rate lasts 1/1e-12 = 1e12 s, and
        # one sample at 1e9 Hz lasts 1/1e9 s.
        self.assertEqual(accepted(samples=[0], rate=1e-12)["duration_s"], 1e12)
        self.assertEqual(
            accepted(samples=[0], rate=1e9)["duration_s"],
            float(Fraction(1, 10**9)),
        )
        # No largest count. By hand: 1008000 samples at 48000 Hz last
        # 1008000/48000 = 21 s, the other numbers are 0, and every limit of
        # limits() holds.
        wide = accepted(samples=[0] * 1008000, rate=48000)
        self.assert_outcome(wide, "pass")
        self.assertEqual(wide["duration_s"], 21.0)
        self.assertEqual(wide["rms"], 0.0)
        # The smallest sample that is not 0, of either sign. By hand: the root
        # of the mean of equal squares is the size of the sample, and the
        # float result is within one last digit of it.
        for size in (1e-100, -1e-100):
            small = accepted(samples=[size, size], rate=1)
            self.assertEqual(small["peak"], 1e-100)
            self.assertEqual(small["dc"], size)
            self.assertLessEqual(abs(small["rms"] - 1e-100), math.ulp(1e-100))
        # The smallest 32-bit float, 2**-149, is a sample.
        self.assertEqual(accepted(samples=[2.0**-149], rate=1)["peak"], 2.0**-149)
        outside = [
            ({"samples": [math.nextafter(1, 2)], "rate": 1}, "samples"),
            ({"samples": [math.nextafter(-1, -2)], "rate": 1}, "samples"),
            ({"samples": [math.nextafter(1e-100, 0)], "rate": 1}, "at least 1e-100"),
            ({"samples": [math.nextafter(-1e-100, 0)], "rate": 1}, "at least 1e-100"),
            ({"samples": [1e-200], "rate": 1}, "at least 1e-100"),
            ({"samples": [0], "rate": math.nextafter(1e-12, 0)}, "rate"),
            ({"samples": [0], "rate": math.nextafter(1e9, math.inf)}, "rate"),
            ({"samples": [0], "rate": 1, "max_peak": math.nextafter(1, 2)}, "max_peak"),
            ({"samples": [0], "rate": 1, "min_rms": math.nextafter(0, -1)}, "min_rms"),
            ({"samples": [], "rate": 1}, "samples"),
        ]
        for data, text in outside:
            with self.subTest(data=data):
                with self.assertRaises(ValueError) as caught:
                    run(self.NAME, **data, **{k: v for k, v in limits().items() if k not in data})
                self.assertIn(text, str(caught.exception))

    def test_required_keys_and_wrong_types(self):
        self.assert_requires("samples", "rate")
        for value in (None, "0", [0], {"k": 0}, True, float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    run(self.NAME, samples=[value], rate=1)
                with self.assertRaises(ValueError):
                    run(self.NAME, samples=[0], rate=value)
        with self.assertRaises(ValueError):
            run(self.NAME, samples=[0], rate=1, max_peak=True)

    def test_output_grows_no_faster_than_the_input(self):
        # Two recordings of zeros, the second twice as long. The output holds
        # the same keys either way; only the duration number changes.
        def ratio(n):
            data = {"samples": [0] * n, "rate": 1, **limits()}
            output = run(self.NAME, **data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(ratio(200), ratio(100))

    def test_command_rejects_a_bad_file_and_reads_a_mark(self):
        self.assert_command_rejects({"samples": [], "rate": 4}, "samples")
        self.assert_command_rejects({"samples": [0], "rate": "4"}, "rate")
        mark = b"\xef\xbb\xbf"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            plain = (
                Path(__file__).parents[1] / "skills" / self.NAME / "examples/input.json"
            ).read_bytes()
            file.write_bytes(mark + plain)
            result = command(self.NAME, str(file))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"outcome": "undetermined"', result.stdout)
