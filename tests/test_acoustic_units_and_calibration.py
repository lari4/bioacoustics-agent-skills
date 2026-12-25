"""Tests for the acoustic-units-and-calibration skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import math
import re

from test_input_checks import (
    InputCheckTests,
    command,
    example_input,
    example_output,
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

    def test_uncertainties_are_read_as_the_decimals_written(self):
        # By hand: 0.21^2 + 0.28^2 = 0.0441 + 0.0784 = 0.1225 = 0.35^2, and
        # 0.016^2 + 0.008^2 + 0.002^2 = 0.000256 + 0.000064 + 0.000004 =
        # 0.000324 = 0.018^2. Each sum equals its limit and does not exceed
        # it. In floats the root of the first sum is the float above the one
        # nearest to 0.35.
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
        self.assert_requires("medium", "rms_fraction_fs", "peak_fraction_fs")

    def test_command_prints_the_references(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"spl_rms_reference": "dB re 1 µPa"', result.stdout)
        self.assertIn('"sel_reference": "dB re 1 µPa² s"', result.stdout)

    def test_command_reports_malformed_input(self):
        data = self.case(medium="seawater")
        self.assert_command_rejects(data)
