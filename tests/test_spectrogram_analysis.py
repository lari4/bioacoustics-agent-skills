"""Tests for the spectrogram-analysis skill.

Every expected number carries a comment that names its route: by hand, or an
independent calculation. The scaffold is in tests/test_input_checks.py.
"""

import json
import math
from fractions import Fraction

from test_input_checks import InputCheckTests, example_input, run


# The worked example: eight samples of a two-sample square wave at 8000 Hz.
# By hand: frames start at samples 0, 2 and 4, so there are 3 frames.
# bin_hz = 8000/4 = 2000. hop_s = 2/8000 = 1/4000 = 0.00025.
WORKED = {
    "samples": [0, 1, 0, -1, 0, 1, 0, -1],
    "rate": 8000,
    "window": 4,
    "hop": 2,
}
UNDECLARED = [
    "max_bin_hz is not declared, so the bin spacing was not judged",
    "max_hop_s is not declared, so the hop was not judged",
]


def limits(**values):
    """Return both limits wide enough for the worked example, unless overridden.

    2000 Hz is the worked bin spacing and 0.00025 s is the worked hop.
    """
    found = {"max_bin_hz": 2000, "max_hop_s": 0.00025}
    found.update(values)
    return found


class SpectrogramAnalysisTests(InputCheckTests):
    """A small Hann-windowed spectrogram and its bin spacing and hop."""

    NAME = "spectrogram-analysis"
    OUTPUT_KEYS = "outcome reasons frames bin_hz hop_s power".split()

    def test_worked_example(self):
        data = example_input(self.NAME)
        self.assertEqual(data, WORKED)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], UNDECLARED)
        self.assertEqual(output["frames"], 3)
        self.assertEqual(output["bin_hz"], 2000.0)
        self.assertEqual(output["hop_s"], 0.00025)
        # Exact arithmetic: cos(2π/3) = -1/2, so the Hann weight at index 1
        # is 0.5 * (1 - (-1/2)) = 0.75 and its square is 0.5625. math.cos is
        # not exactly -1/2. The endpoints of the window are zero, so one
        # sample remains, and every bin of a one-sample DFT has power equal
        # to the square of that float weight. The second frame is the
        # negation of the first, which does not change a squared magnitude.
        weight = 0.5 - 0.5 * math.cos(math.tau / 3)
        bin_power = weight * weight
        self.assertEqual(output["power"], [[bin_power] * 3] * 3)

    def test_power_of_frames_that_are_not_alike(self):
        # By hand, for the first frame 1, 2, 0, 3: the mean is 6/4 = 1.5, which
        # leaves -0.5, 0.5, -1.5, 1.5. The Hann weights are 0, 3/4, 3/4, 0, so
        # the DFT is of 0, 3/8, -9/8, 0. Bin 0 is 3/8 - 9/8 = -3/4. In bin 1
        # the factors of samples 1 and 2 are -i and -1, which gives
        # 9/8 - 3i/8. In bin 2 they are -1 and 1, which gives -3/2. The squared
        # magnitudes are 9/16, 81/64 + 9/64 = 45/32 and 9/4. The second frame
        # is constant, so nothing is left of it without its mean.
        output = run(
            self.NAME, samples=[1, 2, 0, 3, 5, 5, 5, 5], rate=1, window=4, hop=4, **limits()
        )
        self.assertEqual(output["frames"], 2)
        for row, wanted in zip(output["power"], ([9 / 16, 45 / 32, 9 / 4], [0, 0, 0])):
            self.assertEqual(len(row), 3)
            for found, value in zip(row, wanted):
                self.assertAlmostEqual(found, value, places=12)

    def test_equality_holds_in_the_decimals_that_were_written(self):
        # By hand: 1.1 / 5 = 0.22 Hz. The quotient of the floats is
        # 0.22000000000000003, which would miss the limit.
        self.assertGreater(1.1 / 5, 0.22)
        output = run(
            self.NAME, samples=[0] * 5, rate=1.1, window=5, hop=1, max_bin_hz=0.22, max_hop_s=1
        )
        self.assert_outcome(output, "pass")

    def test_pass_when_both_limits_hold_with_equality(self):
        output = run(self.NAME, **WORKED, **limits())
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["frames"], 3)

    def test_finding_wins_over_a_limit_that_is_not_declared(self):
        # By hand: the bin spacing is 2000 Hz, which is above 1000 Hz.
        output = run(self.NAME, **WORKED, max_bin_hz=1000)
        self.assert_outcome(output, "finding", "exceeds max_bin_hz", "max_hop_s is not declared")
        self.assertEqual(
            output["reasons"],
            [
                "bin_hz 2000.000000000 exceeds max_bin_hz 1000.000000000",
                "max_hop_s is not declared, so the hop was not judged",
            ],
        )

    def test_null_limit_is_the_same_as_leaving_it_out(self):
        output = run(self.NAME, **WORKED, **{**limits(), "max_hop_s": None})
        self.assert_outcome(output, "undetermined", "max_hop_s is not declared")
        self.assertEqual(len(output["reasons"]), 1)

    def test_sample_order_changes_the_power_and_not_the_outcome(self):
        # The Hann window is zero at an endpoint, so a 1 there is removed and
        # the same 1 one sample later is kept. The bin spacing and the hop do
        # not read the sample values, so the outcome stays a pass.
        passed = run(self.NAME, **WORKED, **limits())
        moved = [0, 1, 0, -1, 1, 0, 0, -1]
        output = run(self.NAME, **{**WORKED, "samples": moved}, **limits())
        self.assert_outcome(output, "pass")
        self.assertEqual(output["bin_hz"], passed["bin_hz"])
        self.assertEqual(output["hop_s"], passed["hop_s"])
        self.assertNotEqual(output["power"], passed["power"])
        reordered = {
            "hop": 2,
            "max_hop_s": 0.00025,
            "samples": WORKED["samples"],
            "window": 4,
            "rate": 8000,
            "max_bin_hz": 2000,
        }
        self.assertEqual(run(self.NAME, **reordered), passed)

    def test_whole_numbers_and_both_ends_of_each_range(self):
        # 4.0 is a whole number. By hand the window is the whole excerpt, so
        # there is one frame, the bin spacing is 1000/4 = 250 Hz and the hop
        # is 4/1000 = 0.004 s.
        output = run(
            self.NAME,
            samples=[0, 0, 0, 0],
            rate=1000,
            window=4.0,
            hop=4.0,
            max_bin_hz=250,
            max_hop_s=0.004,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["frames"], 1)
        self.assertEqual(output["bin_hz"], 250.0)
        self.assertEqual(output["hop_s"], 0.004)
        output = run(
            self.NAME,
            samples=[1e10, -1e10, 1e10, -1e10],
            rate=1e-12,
            window=4,
            hop=1,
            max_bin_hz=1e9,
            max_hop_s=1e10,
        )
        # The hop is 1/1e-12 = 1e12 s, above the largest limit the helper
        # reads, 1e10 s. The bin spacing 1e-12/4 is within 1e9.
        self.assert_outcome(output, "finding", "exceeds max_hop_s")
        # hop is one sample and the rate is 1e-12 Hz, so the hop lasts 1e12 s.
        self.assertEqual(output["hop_s"], 1e12)
        output = run(
            self.NAME,
            samples=[0, 0, 0, 0],
            rate=1e9,
            window=4,
            hop=4,
            **{"max_bin_hz": 1e9, "max_hop_s": 0},
        )
        # The hop is 4/1e9 s, which is above a limit of 0. The bin spacing
        # 1e9/4 is within 1e9.
        self.assert_outcome(output, "finding", "exceeds max_hop_s")
        self.assertEqual(output["bin_hz"], float(Fraction(10**9, 4)))
        outside = [
            ({"samples": [math.nextafter(1e10, math.inf), 0, 0, 0]}, "samples"),
            ({"samples": [math.nextafter(-1e10, -math.inf), 0, 0, 0]}, "samples"),
            ({"rate": math.nextafter(1e-12, 0)}, "rate"),
            ({"rate": math.nextafter(1e9, math.inf)}, "rate"),
            ({"window": 3}, "window"),
            ({"window": 1025}, "window"),
            ({"window": 4.5}, "window"),
            ({"hop": 0}, "hop"),
            ({"hop": 5}, "hop"),
            ({"max_bin_hz": -1}, "max_bin_hz"),
            ({"max_hop_s": math.nextafter(1e10, math.inf)}, "max_hop_s"),
            ({"samples": []}, "samples"),
        ]
        base = {"samples": [0, 0, 0, 0], "rate": 1, "window": 4, "hop": 4}
        for change, text in outside:
            with self.subTest(change=change):
                with self.assertRaises(ValueError) as caught:
                    run(self.NAME, **{**base, **change})
                self.assertIn(text, str(caught.exception))

    def test_samples_of_32_bit_integers(self):
        # The two ends of a signed 32-bit integer are inside the range. By
        # hand: the mean is -1/4 and the outer samples have weight 0.
        ends = [0, 2**31 - 1, -(2**31), 0]
        output = run(self.NAME, samples=ends, rate=1, window=4, hop=4, **limits())
        # Bin 0 is 3/4 * (2**31 - 1 + 1/4 - 2**31 + 1/4) = 3/4 * -1/2 = -3/8.
        self.assertAlmostEqual(output["power"][0][0], 9 / 64, places=5)
        # Bin 2 is 3/4 * (-(2**31 - 3/4) + (-(2**31) + 1/4)) = 3/4 * (1 - 2**32).
        wanted = float(Fraction(9, 16) * (2**32 - 1) ** 2)
        self.assertLess(abs(output["power"][0][2] - wanted), 1e-12 * wanted)

    def test_work_bound(self):
        # By hand: 4000 samples, window 1000, hop 1000.
        # steps = 4000 * 1000 * 1000 = 4e9 and 4000000 * 1000 = 4e9, so the
        # bound holds with equality. Frames start at 0, 1000, 2000 and 3000.
        inside = [0] * 4000
        output = run(
            self.NAME,
            samples=inside,
            rate=1,
            window=1000,
            hop=1000,
            max_bin_hz=1,
            max_hop_s=1000,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["frames"], 4)
        self.assertEqual(output["power"], [[0.0] * 501] * 4)
        with self.assertRaises(ValueError) as caught:
            run(self.NAME, samples=[0] * 4001, rate=1, window=1000, hop=1000)
        self.assertIn("4000000", str(caught.exception))

    def test_required_keys_and_wrong_types(self):
        self.assert_requires("samples", "rate", "window", "hop")
        for value in (None, "0", [0], {"k": 0}, True, float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    run(self.NAME, samples=[0, 0, 0, value], rate=1, window=4, hop=4)

    def test_output_grows_no_faster_than_the_input(self):
        # docs/skill-contract.md, "Cost". The power holds three bins for every
        # four samples when the window and the hop are 4, so the output is
        # larger than the input by a constant factor, not by a factor that
        # grows with the length. Doubling the excerpt doubles the frames.
        # From 128 samples to 256 the output/input ratio is still rising
        # toward that constant, which is the linear case: a square would
        # about quadruple the output.
        def sizes(n):
            data = {
                "samples": [0] * n,
                "rate": 1,
                "window": 4,
                "hop": 4,
                "max_bin_hz": 1,
                "max_hop_s": 4,
            }
            output = run(self.NAME, **data)
            return len(json.dumps(data)), len(json.dumps(output))

        small_in, small_out = sizes(128)
        large_in, large_out = sizes(256)
        self.assertLess(large_out, 2.2 * small_out)
        self.assertGreater(large_in, 1.5 * small_in)
        # The share approaches a constant. It is higher at 256 than at 128,
        # and the step down from the doubling above shows the rise is slowing.
        share_128 = small_out / small_in
        share_256 = large_out / large_in
        earlier_in, earlier_out = sizes(64)
        rise_early = earlier_out / earlier_in
        self.assertLess(share_256 - share_128, share_128 - rise_early)
