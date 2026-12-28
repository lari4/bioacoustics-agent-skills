"""Tests for the acoustic-units-and-calibration skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import decimal
import itertools
import json
import math
import random
import re
import tempfile
from decimal import Decimal
from pathlib import Path

from test_input_checks import (
    InputCheckTests,
    command,
    example_input,
    example_output,
    load,
    run,
)


class AcousticUnitsAndCalibrationTests(InputCheckTests):
    """Sound levels from fractions of digital full scale.

    Every level is worked by hand from round numbers: a factor of 10 in voltage
    or pressure is 20 dB, and a factor of 10 in the window is 10 dB of exposure.
    """

    NAME = "acoustic-units-and-calibration"
    OUTPUT_KEYS = (
        "outcome reasons spl_rms_db spl_rms_reference spl_zero_to_peak_db "
        "spl_zero_to_peak_reference sel_db sel_reference averaging_window_s band_hz "
        "combined_uncertainty_db"
    ).split()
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

    @staticmethod
    def levels_term_by_term(data):
        """Return the three levels as the sum of terms that SKILL.md gives.

        Independent calculation: one logarithm for each factor, in decimals
        of 60 digits, added and then rounded once, a tie to the even digit.
        The helper takes one logarithm of one exact fraction.
        """
        with decimal.localcontext(prec=60):

            def db(x, factor=20):
                return factor * Decimal(str(x)).log10()

            value, unit = (data["sensitivity"][key] for key in ("value", "unit"))
            if unit == "mV/Pa":  # m mV/Pa is m / 1000 V/Pa.
                sensitivity = db(value) - 60 - 120
            else:
                sensitivity = Decimal(str(value)) - 120 * (unit == "dB re 1 V/Pa")
            halved = data["full_scale_convention"] == "peak-to-peak"
            scale = db(data["adc_full_scale_v"]) - db(2 if halved else 1)
            scale -= db(20 if data["medium"] == "air" else 1)
            scale -= sensitivity + Decimal(str(data["gain_db"]))
            rms = db(data["rms_fraction_fs"]) + scale
            peak = db(data["peak_fraction_fs"]) + scale
            exposure = rms + db(data["averaging_window_s"], 10)
            millionth = Decimal("0.000001")
            return [
                float(level.quantize(millionth, rounding=decimal.ROUND_HALF_EVEN))
                for level in (rms, peak, exposure)
            ]

    def test_worked_example(self):
        # By hand: 2 V peak to peak is 1 V zero to peak, so the RMS is 0.01 V,
        # which is -40 dB re 1 V, and the peak 0.1 V, which is -20 dB re 1 V.
        # Less the sensitivity of -180 dB re 1 V/µPa and the gain of 20 dB:
        # -40 + 180 - 20 = 120 and -20 + 180 - 20 = 140 dB re 1 µPa. The window
        # of 10 s adds 10 dB: an exposure level of 130 dB re 1 µPa² s. The
        # combined uncertainty is sqrt(0.09 + 0.16) = sqrt(0.25) = 0.5 dB.
        data = example_input(self.NAME)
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
        self.assertEqual(example_output(self.NAME), expected)

    def test_air_with_a_zero_to_peak_full_scale(self):
        # By hand, from AIR. 0.002 of 1 V is 0.002 V and 0.02 of 1 V is 0.02 V.
        # In air the reference is 20 µPa, and -40 dB re 1 V/Pa is -160 dB re
        # 1 V/µPa. 20 * log10(0.002 / 20) = -80, so the RMS level is
        # -80 - (-160) = 80 dB re 20 µPa. 20 * log10(0.02 / 20) = -60, so the
        # peak level is -60 - (-160) = 100 dB. A window of 100 s adds
        # 10 * log10(100) = 20 dB: the exposure level is 100 dB.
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

    def test_fixed_words_are_matched_exactly(self):
        # The medium, the convention and the unit are fixed words: another
        # case or another space is malformed, and so is the Greek mu where no
        # unit has it.
        def unit(text):
            return {"sensitivity": {"value": -180, "unit": text}}

        for label, changes in [
            ("a medium with a space before it", {"medium": " water"}),
            ("a medium with a line end", {"medium": "water\n"}),
            ("a medium with a no-break space", {"medium": "water\u00a0"}),
            ("a medium in capitals", {"medium": "WATER"}),
            ("a convention in capitals", {"full_scale_convention": "Peak-to-peak"}),
            ("a convention with spaces", {"full_scale_convention": "peak to peak"}),
            ("a convention with a tab", {"full_scale_convention": "peak-to-peak\t"}),
            ("a unit with a space after it", unit("dB re 1 V/\u00b5Pa ")),
            ("a unit with a space before it", unit(" mV/Pa")),
            ("a unit with two spaces", unit("dB  re 1 V/Pa")),
            ("a unit with a no-break space", unit("dB\u00a0re 1 V/Pa")),
            ("a unit without spaces", unit("dBre1V/Pa")),
            ("a unit in capitals", unit("DB RE 1 V/PA")),
            ("a unit in small letters", unit("mv/pa")),
            ("a unit with u for micro", unit("dB re 1 V/uPa")),
            ("a unit of mu alone", unit("\u03bc")),
            ("a unit with mu and capitals", unit("dB re 1 V/\u039cPa")),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))
        # A reason names the unit with the micro sign, whichever of the two
        # characters the input had. By hand: 5 dB is above zero.
        output = run(self.NAME, **self.case(**unit("dB re 1 V/\u03bcPa"), gain_db=20))
        data = self.case(sensitivity={"value": 5, "unit": "dB re 1 V/\u03bcPa"})
        self.assert_outcome(
            run(self.NAME, **data),
            "finding",
            "sensitivity 5.000000 dB re 1 V/\u00b5Pa is positive",
        )
        self.assert_outcome(output, "pass")

    def test_a_fixed_word_in_any_other_spelling_is_malformed(self):
        # Property, on generated spellings: each of the seven fixed words
        # with one change. A letter in the other case, a letter replaced by
        # one that looks the same, a character left out, or a character put
        # in at any place: spaces of five kinds, a zero-width space, a
        # byte-order mark and a combining accent. Every one is malformed
        # input, so the helper guesses no word. The one spelling that is
        # read is the Greek mu for the micro sign, which SKILL.md names. A
        # change that gives another fixed word is left out: the unit without
        # its micro sign is the unit re 1 V/Pa.
        analyze = load(self.NAME)
        alike = {"a": "\u0430", "e": "\u0435", "o": "\u043e", "p": "\u0440"}
        alike.update({"P": "\u0420", "V": "\u2164", "-": "\u2010", "/": "\u2215"})
        alike.update({"\u00b5": "u", "1": "l", "d": "\u0501", "B": "\u0392"})
        put_in = " \t\n\u00a0\u3000\u200b\ufeff\u0301"
        words = [("medium", word) for word in ("water", "air")]
        words += [("convention", word) for word in ("zero-to-peak", "peak-to-peak")]
        words += [("unit", w) for w in ("dB re 1 V/\u00b5Pa", "dB re 1 V/Pa", "mV/Pa")]
        self.assertEqual(len(words), 7)
        count = 0
        for key, word in words:
            spellings = {word.upper(), word.lower(), word.title(), word + word}
            for at, c in enumerate(word):
                for other in (c.swapcase(), alike.get(c, ""), ""):
                    spellings.add(word[:at] + other + word[at + 1 :])
                spellings |= {word[:at] + extra + word[at:] for extra in put_in}
            spellings |= {word + extra for extra in put_in}
            spellings -= {fixed for _, fixed in words}
            self.assertGreater(len(spellings), 30, word)
            for spelling in sorted(spellings):
                count += 1
                changes = {"medium": spelling}
                if key == "convention":
                    changes = {"full_scale_convention": spelling}
                if key == "unit":
                    changes = {"sensitivity": {"value": -40, "unit": spelling}}
                with self.subTest(word=word, spelling=spelling):
                    with self.assertRaises(ValueError):
                        analyze(self.case(**changes))
        self.assertGreater(count, 500)

    def test_minus_zero_is_zero(self):
        # By hand: -0.0 is the number 0. A band from 0 Hz, a gain of 0 dB and
        # a limit of 0 dB are written as 0.0, and the levels are those of the
        # worked example with a gain of 0 dB: 20 dB above 120, 140 and 130.
        # The combined uncertainty of 0.5 dB exceeds a limit of 0.
        data = self.case(band_hz=[-0.0, 10000], gain_db=-0.0, max_uncertainty_db=-0.0)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "combined uncertainty 0.500000 dB exceeds max_uncertainty_db 0.000000 dB",
        )
        self.assertEqual(self.levels(output), [140.0, 160.0, 150.0])
        self.assertEqual(output["band_hz"], [0.0, 10000.0])
        self.assertNotIn("-0.0", json.dumps(output))
        # A component of -0.0 dB is 0 dB, which meets a limit of 0 dB.
        data.update(uncertainties_db=[-0.0])
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["combined_uncertainty_db"], 0.0)
        self.assertNotIn("-0.0", json.dumps(output))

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

    def test_uncertainties_are_read_as_the_decimals_written(self):
        # By hand: 0.21^2 + 0.28^2 = 0.0441 + 0.0784 = 0.1225 = 0.35^2, and
        # 0.016^2 + 0.008^2 + 0.002^2 = 0.000256 + 0.000064 + 0.000004 =
        # 0.000324 = 0.018^2. Each sum equals its limit and does not exceed
        # it. In floats the first sum, 0.1225, is above the square of the
        # float nearest to 0.35, which is 0.12249999999999998.
        self.assertGreater(0.21**2 + 0.28**2, 0.35**2)
        for parts, limit in [([0.21, 0.28], 0.35), ([0.016, 0.008, 0.002], 0.018)]:
            with self.subTest(parts=parts):
                data = self.case(uncertainties_db=parts, max_uncertainty_db=limit)
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["combined_uncertainty_db"], limit)
        # By hand: 0.35 dB is above a limit of 0.349999 dB, by a millionth.
        data = self.case(uncertainties_db=[0.21, 0.28], max_uncertainty_db=0.349999)
        self.assert_outcome(
            run(self.NAME, **data),
            "finding",
            "combined uncertainty 0.350000 dB exceeds max_uncertainty_db 0.349999 dB",
        )
        # The comparison is made on the values as written and not on the six
        # decimals of the output. One component is its own combination.
        # 0.5000004 dB is above a limit of 0.5 dB, although both print as
        # 0.500000. 0.4999996 dB equals a limit of 0.4999996 dB, although it
        # is reported as 0.5 dB, which is above that limit.
        data = self.case(uncertainties_db=[0.5000004], max_uncertainty_db=0.5)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "combined uncertainty 0.500000 dB exceeds max_uncertainty_db 0.500000 dB",
        )
        self.assertEqual(output["combined_uncertainty_db"], 0.5)
        data = self.case(uncertainties_db=[0.4999996], max_uncertainty_db=0.4999996)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["combined_uncertainty_db"], 0.5)

    def test_combined_uncertainty_is_rounded_to_six_decimals(self):
        # By hand: sqrt(1 + 1) = 1.41421356..., which is 1.414214 at six
        # decimals. One component is its own combination: 0.0000035 lies
        # halfway between 0.000003 and 0.000004, and a tie goes up. The float
        # nearest to 0.0000035 lies below the tie and would give 0.000003.
        for parts, combined in [([1, 1], 1.414214), ([0.0000035], 0.000004)]:
            with self.subTest(parts=parts):
                data = self.case(uncertainties_db=parts, max_uncertainty_db=2)
                output = run(self.NAME, **data)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["combined_uncertainty_db"], combined)

    def test_levels_are_rounded_once_from_the_numbers_as_written(self):
        # By hand: in the worked example the RMS is 0.01 of 1 V and the
        # sensitivity -180 dB re 1 V/µPa, so the levels are 140, 160 and 150
        # dB less the gain, exactly. A gain with seven decimals puts each
        # level halfway between two numbers of six decimals, and the tie
        # goes to the even digit: 140 - 20.0000005 = 119.9999995 gives 120,
        # and 140 - 20.0000015 = 119.9999985 gives 119.999998. In floats the
        # difference lies a little to one side of the tie.
        for gain, want in [
            (20.0000005, [120.0, 140.0, 130.0]),
            (20.0000015, [119.999998, 139.999998, 129.999998]),
            (20.0000025, [119.999998, 139.999998, 129.999998]),
            (19.9999995, [120.0, 140.0, 130.0]),
            (19.9999985, [120.000002, 140.000002, 130.000002]),
            (19.9999975, [120.000002, 140.000002, 130.000002]),
        ]:
            with self.subTest(gain=gain):
                output = run(self.NAME, **self.case(gain_db=gain))
                self.assertEqual(self.levels(output), want)
        # The same with the half in the sensitivity, in either unit: by hand,
        # -180.0000005 dB re 1 V/µPa is -60.0000005 dB re 1 V/Pa, and the
        # RMS level is 120.0000005 dB, which gives 120.
        for value, unit in [
            (-180.0000005, "dB re 1 V/µPa"),
            (-60.0000005, "dB re 1 V/Pa"),
        ]:
            with self.subTest(unit):
                data = self.case(sensitivity={"value": value, "unit": unit})
                output = run(self.NAME, **data)
                self.assertEqual(self.levels(output), [120.0, 140.0, 130.0])
        # A level of exactly zero is 0.0. By hand: 0.001 of 1 V at 1 mV/Pa,
        # which is 1 V for 10^9 µPa, is 10^6 µPa: 120 dB re 1 µPa, less a
        # gain of 120 dB.
        data = self.case(rms_fraction_fs=0.001, peak_fraction_fs=0.001, gain_db=120)
        data.update(sensitivity={"value": 1, "unit": "mV/Pa"}, averaging_window_s=1)
        output = run(self.NAME, **data)
        self.assertEqual([str(level) for level in self.levels(output)], ["0.0"] * 3)

    def test_levels_equal_the_sum_of_their_terms(self):
        analyze = load(self.NAME)
        # Independent calculation, levels_term_by_term, on random inputs from
        # the whole of each range, with up to seven significant digits.
        rng = random.Random(41)

        def within(low, high):
            """Return a number between two powers of ten, in the notation of JSON."""
            exponent = rng.uniform(math.log10(low), math.log10(high))
            return min(max(float(f"{10**exponent:.{rng.randint(1, 7)}g}"), low), high)

        for number in range(300):
            peak = within(1e-12, 1)
            unit = rng.choice(["dB re 1 V/µPa", "dB re 1 V/Pa", "mV/Pa"])
            value = within(1e-9, 1e9) if unit == "mV/Pa" else -within(1e-3, 1e3)
            data = self.case(
                medium=rng.choice(["air", "water"]),
                rms_fraction_fs=min(within(1e-12, 1), peak),
                peak_fraction_fs=peak,
                adc_full_scale_v=within(1e-6, 1e6),
                full_scale_convention=rng.choice(["zero-to-peak", "peak-to-peak"]),
                gain_db=rng.choice([-1, 1]) * within(1e-3, 1e3),
                sensitivity={"value": value, "unit": unit},
                averaging_window_s=within(1e-12, 1e10),
            )
            with self.subTest(number, data=data):
                output = analyze(data)
                self.assertEqual(self.levels(output), self.levels_term_by_term(data))
        # levels_term_by_term gives the levels of the worked example, which
        # are derived by hand there.
        self.assertEqual(self.levels_term_by_term(self.case()), [120.0, 140.0, 130.0])
        self.assertEqual(self.levels_term_by_term(self.AIR), [80.0, 100.0, 100.0])

    def test_the_order_of_the_uncertainties_does_not_matter(self):
        analyze = load(self.NAME)
        # By hand: 0.01^2 + 0.04^2 + 0.08^2 = 0.0001 + 0.0016 + 0.0064 =
        # 0.0081 = 0.09^2, and 0.002^2 + 0.005^2 + 0.014^2 = 0.000004 +
        # 0.000025 + 0.000196 = 0.000225 = 0.015^2. Each sum equals its limit
        # in every order. A sum of the float squares is above the square of
        # the first limit in some orders and not in others.
        for *parts, limit in [(0.01, 0.04, 0.08, 0.09), (0.002, 0.005, 0.014, 0.015)]:
            for order in itertools.permutations(parts):
                with self.subTest(order=order):
                    data = self.case(uncertainties_db=list(order))
                    output = analyze(dict(data, max_uncertainty_db=limit))
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["combined_uncertainty_db"], limit)
        # Property: any order of a random list gives the same output, also
        # where the limit is the combined uncertainty of the first order.
        rng = random.Random(42)
        for number in range(200):
            parts = [
                float(f"{rng.uniform(0, 2):.{rng.randint(1, 6)}f}")
                for _ in range(rng.randint(1, 6))
            ]
            first = analyze(self.case(uncertainties_db=parts, max_uncertainty_db=2))
            limit = rng.choice([first["combined_uncertainty_db"], 0.5, 1])
            data = self.case(uncertainties_db=parts, max_uncertainty_db=limit)
            want = analyze(data)
            for _ in range(5):
                data["uncertainties_db"] = rng.sample(parts, len(parts))
                self.assertEqual(analyze(data), want, (number, parts))

    def test_an_uncertainty_has_no_smallest_size(self):
        # By hand: 1e-300 dB is above zero, so it exceeds a limit of 0 and
        # meets a limit of 1e-300. Its square, 1e-600, is below every float
        # above zero. Next to 0.3 and 0.4 dB it puts the sum of the squares
        # above 0.25, the square of a limit of 0.5.
        for parts, limit, outcome in [
            ([1e-300], 0, "finding"),
            ([1e-300], 1e-300, "pass"),
            ([5e-324], 0, "finding"),
            ([0, 0.0], 0, "pass"),
            ([0.3, 0.4], 0.5, "pass"),
            ([0.3, 0.4, 1e-300], 0.5, "finding"),
        ]:
            with self.subTest(parts=parts, limit=limit):
                data = self.case(uncertainties_db=parts, max_uncertainty_db=limit)
                output = run(self.NAME, **data)
                self.assert_outcome(output, outcome)
                # By hand: 0 or 0.5 at six decimals.
                combined = 0.5 if 0.3 in parts else 0.0
                self.assertEqual(output["combined_uncertainty_db"], combined)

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

    def test_a_count_may_be_written_with_a_decimal_point(self):
        # SKILL.md: clipped_samples is a whole number from 0 to 1e15, and a
        # number written 3.0 is the whole number 3: pandas writes a column
        # that also holds nulls that way. The output is that of the same
        # input with the whole number, so a reason prints 3 and not 3.0.
        # By hand: 1e15 as a float is the whole number 1000000000000000.
        for written, whole in [(3.0, 3), (1.0, 1), (1e15, 10**15), (2e3, 2000)]:
            self.assertIs(type(written), float)
            with self.subTest(written=written):
                output = run(self.NAME, **self.case(clipped_samples=written))
                wanted = run(self.NAME, **self.case(clipped_samples=whole))
                self.assertEqual(json.dumps(output), json.dumps(wanted))
                self.assertEqual(
                    output["reasons"],
                    [f"clipped_samples is {whole}: clipping distorts the signal"],
                )
        # No sample clipped, written 0.0 or -0.0, is the worked example.
        usual = json.dumps(example_output(self.NAME))
        for written in (0.0, -0.0):
            with self.subTest(written=written):
                output = run(self.NAME, **self.case(clipped_samples=written))
                self.assertEqual(json.dumps(output), usual)
        # Through the command, as a file holds the number: with a decimal
        # point and with an exponent.
        usual = json.dumps(self.case(), ensure_ascii=False)
        count = '"clipped_samples": '
        self.assertEqual(usual.count(count + "0,"), 1)
        for written in ("3.0", "3e0"):
            text = usual.replace(count + "0,", f"{count}{written},")
            with self.subTest(file=written):
                with tempfile.TemporaryDirectory() as folder:
                    file = Path(folder) / "input.json"
                    file.write_text(text, encoding="utf-8")
                    result = command(self.NAME, str(file))
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                self.assertEqual(
                    json.loads(result.stdout)["reasons"],
                    ["clipped_samples is 3: clipping distorts the signal"],
                )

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
        analyze = load(self.NAME)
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
                    analyze(self.case(**changes))

    def test_malformed_calibration_constants(self):
        analyze = load(self.NAME)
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
                "a sensitivity and a gain beyond a thousand decibels",
                dict(sensitivity(-1e308, "dB re 1 V/µPa"), gain_db=-1e308),
            ),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    analyze(self.case(**changes))

    def test_malformed_window_band_and_clipping_count(self):
        analyze = load(self.NAME)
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
            ("a large count with a fraction", {"clipped_samples": 0.5e15 + 0.5}),
            ("a negative count as a float", {"clipped_samples": -1.0}),
            ("a count above 1e15", {"clipped_samples": 10**15 + 1}),
            ("a count above 1e15 as a float", {"clipped_samples": 1e16}),
            ("a count that is not a number", {"clipped_samples": math.nan}),
            ("an infinite count", {"clipped_samples": math.inf}),
            ("a count as text with a point", {"clipped_samples": "3.0"}),
            ("a true count", {"clipped_samples": True}),
            ("a count as text", {"clipped_samples": "0"}),
            ("a boolean count", {"clipped_samples": False}),
            ("a count as a list", {"clipped_samples": [0]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    analyze(self.case(**changes))

    def test_malformed_uncertainties(self):
        analyze = load(self.NAME)
        for label, changes in [
            ("no component", {"uncertainties_db": []}),
            ("a negative component", {"uncertainties_db": [0.3, -0.4]}),
            ("a component as text", {"uncertainties_db": ["0.3", 0.4]}),
            ("a null component", {"uncertainties_db": [0.3, None]}),
            ("a boolean component", {"uncertainties_db": [True]}),
            ("a component not finite", {"uncertainties_db": [math.nan]}),
            ("components as a number", {"uncertainties_db": 0.5}),
            ("components as an object", {"uncertainties_db": {"gain": 0.3}}),
            ("components beyond their range", {"uncertainties_db": [1.5e308] * 2}),
            ("a negative limit", {"max_uncertainty_db": -1}),
            ("a limit as text", {"max_uncertainty_db": "1"}),
            ("a boolean limit", {"max_uncertainty_db": True}),
            ("a limit as a list", {"max_uncertainty_db": [1]}),
            ("a limit not finite", {"max_uncertainty_db": math.inf}),
            ("a limit past a float", {"max_uncertainty_db": 10**400}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    analyze(self.case(**changes))

    def test_values_that_must_be_above_zero(self):
        analyze = load(self.NAME)
        # Each message names the key and its range, so the error is the
        # helper's own check and not the one Python raises for the logarithm
        # of such a number. The gain is left out as well, so that no level
        # is computed at all.
        in_mv = {"unit": "mV/Pa"}
        share, volts = "from 1e-12 to 1", "from 1e-6 to 1e6"
        window, mv = "from 1e-12 to 1e10", "from 1e-9 to 1e9"
        for label, changes, name, rule in [
            ("a zero RMS", {"rms_fraction_fs": 0}, "rms_fraction_fs", share),
            ("a negative RMS", {"rms_fraction_fs": -0.01}, "rms_fraction_fs", share),
            ("a zero peak", {"peak_fraction_fs": 0}, "peak_fraction_fs", share),
            ("a negative peak", {"peak_fraction_fs": -0.1}, "peak_fraction_fs", share),
            ("a zero voltage", {"adc_full_scale_v": 0}, "adc_full_scale_v", volts),
            ("a negative voltage", {"adc_full_scale_v": -2}, "adc_full_scale_v", volts),
            ("a zero window", {"averaging_window_s": 0}, "averaging_window_s", window),
            (
                "a negative window",
                {"averaging_window_s": -10},
                "averaging_window_s",
                window,
            ),
            (
                "a zero value in mV/Pa",
                {"sensitivity": dict(in_mv, value=0)},
                "a sensitivity in mV/Pa",
                mv,
            ),
            (
                "a negative value in mV/Pa",
                {"sensitivity": dict(in_mv, value=-10)},
                "a sensitivity in mV/Pa",
                mv,
            ),
        ]:
            for gain in (20, None):
                with self.subTest(label, gain=gain):
                    data = self.case(gain_db=gain, **changes)
                    text = f"^{re.escape(name)} must be a number {rule}$"
                    with self.assertRaisesRegex(ValueError, text):
                        analyze(data)

    def test_both_ends_of_each_range(self):
        # The ranges are those of the Input contract in SKILL.md. For each,
        # the last number inside is accepted and the first one outside is
        # malformed, with a message that names the key and the range.
        analyze = load(self.NAME)
        after = math.nextafter

        def key(name):
            return lambda value: {name: value}

        def sensitivity(unit):
            return lambda value: {"sensitivity": {"value": value, "unit": unit}}

        decibels = "must be a number at most 1000 in size$"
        spread = "must be a number from 0 to 1000$"
        over, under = after(1000, math.inf), -after(1000, math.inf)
        for name, build, inside, outside, message in [
            (
                "rms_fraction_fs",
                key("rms_fraction_fs"),
                [1e-12, 0.1],
                [after(1e-12, 0), 5e-324, 0, -1e-12],
                "must be a number from 1e-12 to 1$",
            ),
            (
                "peak_fraction_fs",
                key("peak_fraction_fs"),
                [1, 1.0],
                [after(1, 2), 2, 1e308, 10**400],
                "must be a number from 1e-12 to 1$",
            ),
            (
                "adc_full_scale_v",
                key("adc_full_scale_v"),
                [1e-6, 1e6, 10**6],
                [after(1e-6, 0), after(1e6, math.inf), 10**6 + 1, 0, 10**400],
                "must be a number from 1e-6 to 1e6$",
            ),
            (
                "gain_db",
                key("gain_db"),
                [-1000, 1000, -1000.0, 1000.0],
                [under, over, 1001, -1001, 1e308, -(10**400)],
                decibels,
            ),
            (
                "a sensitivity in decibels",
                sensitivity("dB re 1 V/µPa"),
                [-1000, 1000, 1000.0],
                [under, over, 1001, -1e308],
                decibels,
            ),
            (
                "a sensitivity in decibels",
                sensitivity("dB re 1 V/Pa"),
                [-1000.0, 1000],
                [under, over, -1001],
                decibels,
            ),
            (
                "a sensitivity in mV/Pa",
                sensitivity("mV/Pa"),
                [1e-9, 1e9, 10**9],
                [after(1e-9, 0), after(1e9, math.inf), 10**9 + 1, 0, 5e-324],
                "must be a number from 1e-9 to 1e9$",
            ),
            (
                "averaging_window_s",
                key("averaging_window_s"),
                [1e-12, 1e10, 10**10],
                [after(1e-12, 0), after(1e10, math.inf), 10**10 + 1, 0],
                "must be a number from 1e-12 to 1e10$",
            ),
            (
                "each frequency of band_hz",
                lambda value: {"band_hz": [0, value]},
                [5e-324, 1e9, 10**9],
                [after(1e9, math.inf), 10**9 + 1, 1e308],
                "must be a number from 0 to 1e9$",
            ),
            (
                "each frequency of band_hz",
                lambda value: {"band_hz": [value, 1e9]},
                [0, 0.0, after(1e9, 0)],
                [-5e-324, -1, -(10**400)],
                "must be a number from 0 to 1e9$",
            ),
            (
                "clipped_samples",
                key("clipped_samples"),
                [0, 1, 10**15],
                [-1, 10**15 + 1, 10**400],
                "must be a whole number from 0 to 1e15$",
            ),
            (
                "each value of uncertainties_db",
                lambda value: {"uncertainties_db": [0.3, value]},
                [0, 0.0, 5e-324, 1000, 1000.0],
                [-5e-324, -1, over, 1001, 1e308],
                spread,
            ),
            (
                "max_uncertainty_db",
                key("max_uncertainty_db"),
                [0, 0.0, 1000, 1000.0],
                [-5e-324, over, 1001, 10**400],
                spread,
            ),
        ]:
            for value in inside:
                with self.subTest(name, inside=value):
                    self.assert_form(analyze(self.case(**build(value))))
            for value in outside:
                with self.subTest(name, outside=value):
                    text = f"^{re.escape(name)} {message}"
                    with self.assertRaisesRegex(ValueError, text):
                        analyze(self.case(**build(value)))
        # The lower end of a fraction of full scale, with the peak there too.
        data = self.case(rms_fraction_fs=1e-12, peak_fraction_fs=1e-12)
        self.assert_form(analyze(data))
        # By hand, with every number at the end that raises the level: full
        # scale 10^6 V zero to peak, RMS and peak at full scale, a
        # sensitivity of -1000 dB re 1 V/Pa, which is -1120 dB re 1 V/µPa,
        # and a gain of -1000 dB: 120 + 1120 + 1000 = 2240 dB re 1 µPa. A
        # window of 10^10 s adds 100 dB.
        highest = self.case(
            rms_fraction_fs=1,
            peak_fraction_fs=1,
            adc_full_scale_v=1e6,
            full_scale_convention="zero-to-peak",
            gain_db=-1000,
            sensitivity={"value": -1000, "unit": "dB re 1 V/Pa"},
            averaging_window_s=1e10,
        )
        self.assertEqual(self.levels(analyze(highest)), [2240.0, 2240.0, 2340.0])
        # By hand, at the other ends, in air: 10^-12 of 10^-6 V peak to peak
        # is 5 * 10^-19 V. At 10^9 mV/Pa, which is 1 V/µPa, that is
        # 5 * 10^-19 µPa, or 2.5 * 10^-20 of the reference 20 µPa:
        # 20 * log10(2.5) - 400 dB, less a gain of 1000 dB. A window of
        # 10^-12 s takes 120 dB off.
        lowest = self.case(
            medium="air",
            rms_fraction_fs=1e-12,
            peak_fraction_fs=1e-12,
            adc_full_scale_v=1e-6,
            gain_db=1000,
            sensitivity={"value": 1e9, "unit": "mV/Pa"},
            averaging_window_s=1e-12,
        )
        level = round(20 * math.log10(2.5) - 1400, 6)
        self.assertEqual(level, -1392.0412)
        self.assertEqual(
            self.levels(analyze(lowest)), [level, level, round(level - 120, 6)]
        )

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
        self.assert_requires("medium", "rms_fraction_fs", "peak_fraction_fs")

    def test_command_prints_the_references(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"spl_rms_reference": "dB re 1 µPa"', result.stdout)
        self.assertIn('"sel_reference": "dB re 1 µPa² s"', result.stdout)

    def test_numbers_and_keys_are_read_as_they_were_written(self):
        analyze = load(self.NAME)
        read = analyze.__globals__["load"]  # The helper's own reader of JSON text.
        data = self.case()
        places = [(key,) for key in "rms_fraction_fs peak_fraction_fs gain_db".split()]
        places += [(key,) for key in ("adc_full_scale_v", "averaging_window_s")]
        places += [("sensitivity", "value"), ("band_hz", 0), ("band_hz", 1)]
        places += [("uncertainties_db", 0), ("max_uncertainty_db",)]
        # By hand: a float reads 1e400 as infinity and 1e-400 as 0, and the
        # float nearest to the 20 digits is 0.12345678901234568. None of the
        # three is the number that was written, so each is malformed input
        # at every numeric key, before any range is asked. 0.25 is read.
        refused = ["1e400", "-1e400", "1e-400", "-1e-400", "0.12345678901234567891"]
        for place in places:
            holder = changed = json.loads(json.dumps(data))
            for key in place[:-1]:
                holder = holder[key]
            holder[place[-1]] = 987654321
            text = json.dumps(changed)
            self.assertEqual(text.count("987654321"), 1)
            for number in refused:
                with self.subTest(place=place, number=number):
                    message = f"^a float does not hold the number {number}"
                    with self.assertRaisesRegex(ValueError, message):
                        read(text.replace("987654321", number))
            holder[place[-1]] = 0.25
            self.assertEqual(read(text.replace("987654321", "0.25")), changed)
        # A key that one object holds twice, in the sensitivity and in the
        # input itself. json.loads alone keeps the second value.
        text = json.dumps(data)
        for label, once, twice in [
            ("the sensitivity", '"value": -180', '"value": 180, "value": -180'),
            ("the input", '"medium": "water"', '"medium": "air", "medium": "water"'),
        ]:
            with self.subTest(label):
                self.assertIn(once, text)
                repeated = text.replace(once, twice, 1)
                self.assertEqual(json.loads(repeated), data)
                message = "^an object holds one key twice$"
                with self.assertRaisesRegex(ValueError, message):
                    read(repeated)
        # A number of 17 digits that a float holds is read as it is written.
        # By hand: 0.30000000000000004^2 is above 0.09, the square of 0.3.
        text = json.dumps(self.case(uncertainties_db=[0.75], max_uncertainty_db=0.3))
        text = text.replace("0.75", "0.30000000000000004")
        self.assert_outcome(analyze(read(text)), "finding")

    def test_command_reports_malformed_input(self):
        data = self.case(medium="seawater")
        self.assert_command_rejects(data)
