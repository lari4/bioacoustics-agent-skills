"""Tests for the tdoa-localization skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import math
import random
import re
import sys
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

from test_input_checks import (
    InputCheckTests,
    example_input,
    example_output,
    load,
    run,
)


def decimal(value, places=None):
    """Return a fraction as a decimal of 60 digits, or rounded to some places.

    Rounding takes a tie to the even digit, which is what SKILL.md says of
    the numbers in the output and in a reason.
    """
    with localcontext() as context:
        context.prec = 60
        value = Decimal(value.numerator) / Decimal(value.denominator)
        if places is None:
            return value
        return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)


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
    here the normal equations are solved by Cramer's rule. A number is taken as
    the decimal that was written, which is how SKILL.md says the input is read.
    """
    points = [[Fraction(str(v)) for v in point] for point in points]
    times = [Fraction(str(t)) for t in times]
    speed = Fraction(str(speed))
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
    OUTPUT_KEYS = (
        "outcome reasons reference_sensor impossible_pairs position_m residuals_s "
        "worst_residual_s largest_position_shift_m"
    ).split()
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

    def shift(self, data, root=True):
        """Return the largest position shift by the independent exact calculation.

        The sound speed, then each arrival time, is moved up and down by its
        uncertainty, one at a time, and the position is solved again. With
        root set to False the result is the square of the shift, as a fraction.
        """
        names = list(data["sensors"])
        times = [Fraction(str(data["arrivals_s"][name])) for name in names]
        speed = Fraction(str(data["sound_speed_m_s"]))
        speed_error = Fraction(str(data["sound_speed_uncertainty_m_s"]))
        time_error = Fraction(str(data["timing_uncertainty_s"]))
        others = []
        for sign in (1, -1):
            others.append(self.solved(data, speed=speed + sign * speed_error))
            for k in range(len(times)):
                changed = list(times)
                changed[k] += sign * time_error
                others.append(self.solved(data, times=changed))
        base = self.solved(data)
        squares = [sum((a - b) ** 2 for a, b in zip(base, other)) for other in others]
        return math.sqrt(max(squares)) if root else max(squares)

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

    def exact_residuals(self, data):
        """Return the residuals to 60 digits, without the helper and without floats.

        solved() gives the position in fractions, each distance is a root
        taken in decimals of 60 digits, and a residual is the arrival-time
        difference to the first sensor less the difference of the distances
        over the sound speed. Each is returned as a fraction.
        """
        names = list(data["sensors"])
        position = self.solved(data)
        with localcontext() as context:
            context.prec = 60
            ranges = [
                sum(
                    decimal((Fraction(str(v)) - x) ** 2)
                    for v, x in zip(data["sensors"][name], position)
                ).sqrt()
                for name in names
            ]
            times = [Decimal(str(data["arrivals_s"][name])) for name in names]
            speed = Decimal(str(data["sound_speed_m_s"]))
            return {
                name: Fraction((time - times[0]) - (far - ranges[0]) / speed)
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
        data = example_input(self.NAME)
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
        committed = example_output(self.NAME)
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
        # The first sensor listed is the reference. Property: consistent
        # arrivals give the same position whichever it is, here the source of
        # the worked example at (500, 200) m.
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
            f"arrivals at h1 and h2 differ by 0.900000000 s, "
            f"above the largest possible {largest:.9f} s",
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
        self.assert_outcome(
            output,
            "finding",
            "h1 and h2",
            "h1 and h3",
            "h1 and h4",
            "no position is solved",
        )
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
        self.assert_form(output)
        self.assertEqual(output["impossible_pairs"], [])
        self.assertIsNotNone(output["position_m"])
        # Without any slack the limit is 768 * sqrt(2) / 1536 = sqrt(2) / 2,
        # which is 0.707106781 s to nine decimals.
        data = self.moved(
            "h2", 0.4, timing_uncertainty_s=0, sound_speed_uncertainty_m_s=0
        )
        output = run(self.NAME, **data)
        self.assert_outcome(
            output, "finding", "above the largest possible 0.707106781 s"
        )

    def test_slack_larger_than_the_difference_flags_nothing(self):
        # By construction: the arrivals of the worked example differ by at most
        # 13.5625 - 12.3125 = 1.25 s, and two timing errors of 2 s allow 4 s
        # before any travel time. No pair is impossible, however short the
        # distance, and the position is still the source at (500, 200) m.
        output = run(self.NAME, **self.case(timing_uncertainty_s=2))
        self.assert_form(output)
        self.assertEqual(output["impossible_pairs"], [])
        self.assertEqual(output["position_m"], [500.0, 200.0])
        self.assertFalse(any("differ by" in reason for reason in output["reasons"]))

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
        # with no slack at all. The position and the residuals are exact by
        # construction, as in_line() describes. Property: both uncertainties
        # are 0, so no input is moved and the largest shift is 0.
        output = run(self.NAME, **self.in_line())
        self.assert_outcome(output, "pass")
        self.assertEqual(output["impossible_pairs"], [])
        self.assertEqual(output["position_m"], [3072.0, 0.0])
        self.assertEqual(output["worst_residual_s"], 0.0)
        self.assertEqual(output["largest_position_shift_m"], 0.0)

    def test_one_late_arrival_gives_residuals_of_one_sign(self):
        # Independent calculation: solved() gives the position by Cramer's rule
        # and residuals() the residuals at that position. The arrival at the
        # last sensor is 0.01 s late, and still its own residual is negative,
        # like the other two. The solution spreads one wrong arrival over every
        # sensor, so the sign of a residual does not point to the sensor at
        # fault, which SKILL.md says under Gotchas.
        data = self.moved("h4", 0.01, max_residual_s=1, max_position_shift_m=1000)
        expected = self.residuals(data, [float(v) for v in self.solved(data)])
        self.assertEqual(list(expected), ["h2", "h3", "h4"])
        self.assertTrue(all(value < -0.005 for value in expected.values()), expected)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        for name, value in expected.items():
            self.assertAlmostEqual(output["residuals_s"][name], value, places=9)

    def test_decimal_arrivals_of_a_source_in_line_are_not_flagged(self):
        # By construction: the source is at (-900, 0) m and the sound speed is
        # 1500 m/s. The sensors a, b and d are 900, 1200 and 750 m from it, and
        # c is 1500 m away (300 times the triangle 3-4-5), so a call emitted at
        # 0 s arrives at 0.6, 0.8, 1.0 and 0.5 s. The source is in line with a
        # and b, which are 300 m apart: their arrivals differ by 0.2 s, exactly
        # the time sound needs between them. The floats nearest to 0.6 and 0.8
        # differ by a little more than 0.2, so the binary values would flag the
        # pair. Property: both uncertainties are 0, so the largest shift is 0.
        data = {
            "sensors": {"a": [0, 0], "b": [300, 0], "c": [0, 1200], "d": [-900, 750]},
            "arrivals_s": {"a": 0.6, "b": 0.8, "c": 1.0, "d": 0.5},
            "sound_speed_m_s": 1500,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.001,
            "max_position_shift_m": 1,
        }
        # The same call on a clock that reads epoch seconds: a float holds
        # these times to about 0.0000002 s only.
        epoch = {"a": 1700000000.6, "b": 1700000000.8, "c": 1700000001.0}
        epoch["d"] = 1700000000.5
        for label, arrivals in [("from 0 s", data["arrivals_s"]), ("epoch", epoch)]:
            with self.subTest(label):
                output = run(self.NAME, **dict(data, arrivals_s=arrivals))
                self.assert_outcome(output, "pass")
                self.assertEqual(output["impossible_pairs"], [])
                self.assertEqual(output["position_m"], [-900.0, 0.0])
                self.assertAlmostEqual(output["worst_residual_s"], 0.0, places=12)
                self.assertEqual(output["largest_position_shift_m"], 0.0)
        # By construction: 0.001 s more at b is 0.001 s more than sound allows.
        late = dict(data, arrivals_s=dict(data["arrivals_s"], b=0.801))
        output = run(self.NAME, **late)
        self.assert_outcome(
            output,
            "finding",
            "arrivals at a and b differ by 0.201000000 s, "
            "above the largest possible 0.200000000 s",
        )
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])

    def test_difference_just_above_the_largest_possible(self):
        # By construction: the arrival at a is 1/1024 s later than sound allows.
        # a is 3728.0 m from c and 3734.1 m from d, which sound covers in 2.43 s,
        # and its arrival trails theirs by 1.38 and 1.19 s.
        data = self.in_line()
        data["arrivals_s"]["a"] += 1 / 1024
        output = run(self.NAME, **data)
        # By hand: 1 + 1/1024 = 1.0009765625 s. The reason gives nine decimals,
        # and the first eight are compared, which do not depend on how the
        # last one is rounded.
        self.assert_outcome(
            output,
            "finding",
            "arrivals at a and b differ by 1.00097656",
            "above the largest possible 1.000000000 s",
        )
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])
        # Every pair is checked, not only the pairs with the reference sensor.
        data["sensors"] = {name: data["sensors"][name] for name in "cdab"}
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "arrivals at a and b differ")
        self.assertEqual(output["reference_sensor"], "c")
        self.assertEqual(output["impossible_pairs"], [["a", "b"]])

    def test_timing_slack_is_twice_the_uncertainty_of_one_arrival(self):
        # By construction, from in_line(): sound needs exactly 1 s from b to a.
        # With a timing uncertainty of 0.25 s for each arrival the two arrivals
        # may differ by 1 + 2 * 0.25 = 1.5 s. The arrival at a moved 0.5 s later
        # differs from that at b by exactly 1.5 s, which is not above the
        # largest possible. One 1024th of a second more is above it. All the
        # numbers are exact in a float.
        # The other pairs with a stay possible: a is 3728.0 m from c and
        # 3734.1 m from d, which sound covers in 2.43 s, and its arrival trails
        # theirs by at most 2.501 - 0.625 = 1.876 s.
        data = self.in_line(timing_uncertainty_s=0.25, max_position_shift_m=None)
        data["arrivals_s"]["a"] += 0.5
        output = run(self.NAME, **data)
        self.assertEqual(output["impossible_pairs"], [])
        self.assertIsNotNone(output["position_m"])
        data["arrivals_s"]["a"] += 1 / 1024
        output = run(self.NAME, **data)
        self.assert_outcome(
            output, "finding", "above the largest possible 1.500000000 s"
        )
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
            f"worst residual {worst:.9f} s exceeds max_residual_s 0.010000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["impossible_pairs"], [])
        for got, wanted in zip(output["position_m"], position):
            self.assertAlmostEqual(got, wanted, places=9)
        self.assertEqual(sorted(output["residuals_s"]), ["h2", "h3", "h4"])
        # The helper rounds a residual to twelve decimals.
        for name, wanted in residuals.items():
            self.assertAlmostEqual(output["residuals_s"][name], wanted, delta=1e-12)
            self.assertEqual(output["residuals_s"][name], round(wanted, 12))
        self.assertAlmostEqual(output["worst_residual_s"], worst, delta=1e-12)
        # The same arrivals pass a limit above the worst residual.
        output = run(self.NAME, **dict(data, max_residual_s=0.05))
        self.assert_outcome(output, "pass")

    def on_axes(self, **changes):
        """Return four sensors on the axes around a source at the origin.

        The sensors a, b, c and d are 0.33, 0.39, 0.57 and 1.59 m from the
        origin, so at 1500 m/s a call from there arrives at b, c and d
        0.06 / 1500 = 0.00004 s, 0.24 / 1500 = 0.00016 s and 1.26 / 1500 =
        0.00084 s after it arrives at a. The arrivals given are 0.00008,
        0.00024 and 0.00096 s after a, which leaves 0.00004, 0.00008 and
        0.00012 s unexplained by a source at the origin.
        """
        data = {
            "sensors": {
                "a": [0.33, 0],
                "b": [0, 0.39],
                "c": [-0.57, 0],
                "d": [0, -1.59],
            },
            "arrivals_s": {"a": 0, "b": 0.00008, "c": 0.00024, "d": 0.00096},
            "sound_speed_m_s": 1500,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.00012,
            "max_position_shift_m": 0,
        }
        data.update(changes)
        return data

    def test_residual_equal_to_the_limit_does_not_exceed_it(self):
        # Independent calculation: solved() puts the source of on_axes() at
        # the origin, by Cramer's rule in fractions. By hand from there, as
        # in on_axes(): the residuals are 0.00004, 0.00008 and 0.00012 s, and
        # the worst one equals the limit. In floats the difference of the
        # roots gives 0.0001200000000000002 s, which is above the limit.
        # Property: both uncertainties are 0, so the largest shift is 0.
        data = self.on_axes()
        self.assertEqual(self.solved(data), [0, 0])
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        residuals = {"b": 0.00004, "c": 0.00008, "d": 0.00012}
        self.assertEqual(output["residuals_s"], residuals)
        self.assertEqual(output["worst_residual_s"], 0.00012)
        self.assertEqual(output["largest_position_shift_m"], 0.0)
        # By hand: with d listed first the residuals of a, b and c against d
        # are those against a less 0.00012 s: -0.00012, -0.00008 and -0.00004
        # s. The worst one is negative and equals the limit in size. The
        # position does not depend on the sensor that is listed first.
        order = ["d", "a", "b", "c"]
        turned = dict(
            data,
            sensors={name: data["sensors"][name] for name in order},
            arrivals_s={name: data["arrivals_s"][name] for name in order},
        )
        self.assertEqual(self.solved(turned), [0, 0])
        output = run(self.NAME, **turned)
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["residuals_s"], {"a": -0.00012, "b": -0.00008, "c": -0.00004}
        )
        self.assertEqual(output["worst_residual_s"], 0.00012)
        # A limit one unit lower in its ninth decimal is exceeded, from both
        # sides.
        for label, case in [("late", data), ("early", turned)]:
            with self.subTest(label):
                output = run(self.NAME, **dict(case, max_residual_s=0.000119999))
                self.assert_outcome(
                    output,
                    "finding",
                    "worst residual 0.000120000 s exceeds max_residual_s 0.000119999",
                )
                self.assertEqual(len(output["reasons"]), 1)

    def test_residual_is_judged_exactly_and_not_as_it_is_reported(self):
        # Independent calculation: solved() gives the position in fractions,
        # and the residuals are then worked out in decimals of 50 digits. The
        # arrival at d of on_axes() is 4e-16 s later, which leaves a worst
        # residual of about 0.0001200000000006 s. That is above the limit of
        # 0.0001200000000003 s, although the output rounds it to 0.00012 s,
        # which is below that limit.
        arrivals = {"a": 0, "b": 0.00008, "c": 0.00024, "d": 0.0009600000000004}
        data = self.on_axes(arrivals_s=arrivals, max_residual_s=0.0001200000000003)
        worst = max(map(abs, self.exact_residuals(data).values()))
        self.assertGreater(worst, Fraction("0.0001200000000006"))
        self.assertLess(worst, Fraction("0.0001200000000007"))
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.000120000 s exceeds max_residual_s 0.000120000",
        )
        self.assertEqual(output["worst_residual_s"], 0.00012)

    @staticmethod
    def off_line():
        """Return four sensors of which c is 0.000003 m off the line of the others.

        The arrivals fit no source, and the solved position is about 3.3e11 m
        away from the sensors, at x = 1500 m.
        """
        return {
            "sensors": {
                "a": [0, 0],
                "b": [1000, 0],
                "c": [2000, 0.000003],
                "d": [3000, 0],
            },
            "arrivals_s": {"a": 0, "b": 0.001, "c": 0.002, "d": 0},
            "sound_speed_m_s": 1500,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.002000001,
            "max_position_shift_m": 0,
        }

    def test_residual_in_a_reason_is_not_a_difference_of_floats(self):
        # Independent calculation: exact_residuals() works in fractions and
        # in decimals of 60 digits. The solved source of off_line() is about
        # 3.3e11 m away. A float holds a distance of that size to about
        # 0.00006 m, so the difference of two such floats, over 1500 m/s, is
        # wrong from the eighth decimal of a second on. The worst residual is
        # close to 0.002000004 s, above the limit of 0.002000001 s, and a
        # difference of floats gives 0.002 s for it, which is below that
        # limit.
        data = self.off_line()
        self.assertGreater(self.solved(data)[1], 3 * 10**11)
        residuals = self.exact_residuals(data)
        worst = max(map(abs, residuals.values()))
        self.assertEqual(str(decimal(worst, 9)), "0.002000004")
        floats = self.residuals(data, [float(v) for v in self.solved(data)])
        self.assertLess(max(map(abs, floats.values())), 0.002000001)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        reason = "worst residual 0.002000004 s exceeds max_residual_s 0.002000001"
        self.assertEqual(output["reasons"], [reason])
        for name, wanted in residuals.items():
            self.assertEqual(output["residuals_s"][name], float(decimal(wanted, 12)))
        self.assertEqual(output["worst_residual_s"], float(decimal(worst, 12)))

    def test_numbers_in_the_output_match_a_calculation_in_decimals(self):
        # Independent calculation: exact_residuals() and shift() work in
        # fractions and in decimals of 60 digits, on 150 seeded cases: the
        # worked example with each arrival moved by up to 0.02 s and each
        # limit drawn at random. The output holds each residual rounded to
        # twelve decimals and the shift to nine. A reason holds the number
        # it judges rounded to nine decimals of a second or six of a metre.
        # Property: a number that a reason says exceeds a limit is never
        # printed below that limit.
        rng = random.Random(20261226)
        text = r"(worst residual|largest position shift) (\S+) m?s? ?exceeds \S+ (\S+)"
        seen = set()
        for number in range(150):
            data = self.case(
                max_residual_s=round(rng.uniform(0, 0.02), rng.randint(3, 12)),
                max_position_shift_m=round(rng.uniform(0, 60), rng.randint(0, 9)),
            )
            for name in data["arrivals_s"]:
                data["arrivals_s"][name] += round(rng.uniform(-0.02, 0.02), 6)
            output = run(self.NAME, **data)
            if output["position_m"] is None:
                continue
            residuals = self.exact_residuals(data)
            worst = max(map(abs, residuals.values()))
            with localcontext() as context:
                context.prec = 60
                shift = Fraction(decimal(self.shift(data, root=False)).sqrt())
            with self.subTest(number=number):
                for name, wanted in residuals.items():
                    got = output["residuals_s"][name]
                    self.assertEqual(got, float(decimal(wanted, 12)))
                self.assertEqual(output["worst_residual_s"], float(decimal(worst, 12)))
                if output["largest_position_shift_m"] is None:
                    continue
                self.assertEqual(
                    output["largest_position_shift_m"], float(decimal(shift, 9))
                )
                judged = {
                    "worst residual": (worst, data["max_residual_s"], 9),
                    "largest position shift": (shift, data["max_position_shift_m"], 6),
                }
                found = {}
                for reason in output["reasons"]:
                    label, value, limit = re.fullmatch(text, reason).groups()
                    found[label] = (value, limit)
                    self.assertGreaterEqual(Decimal(value), Decimal(limit))
                for label, (value, limit, places) in judged.items():
                    limit = Fraction(str(limit))
                    self.assertEqual(label in found, value > limit, label)
                    if label in found:
                        wanted = (decimal(value, places), decimal(limit, places))
                        self.assertEqual(found[label], tuple(map(str, wanted)))
                        seen.add(label)
        self.assertEqual(seen, set(judged))

    def test_reason_never_prints_a_value_below_its_limit(self):
        # Property: the comparison with a limit is exact and the number in
        # the reason is a root to a number of digits, so a value that is
        # above its limit is shown at the limit or above, however coarse the
        # root is. Here the root of the helper is replaced by one in whole
        # metres. By hand: the solved source of off_line() is at x = 1500 m
        # and y = 333332583333.33 m, and its distances to the four sensors
        # are within 0.00001 m of that y, so all four are 333332583333 m in
        # whole metres. The residuals are then the arrival-time differences
        # themselves, 0.001, 0.002 and 0 s, and the worst is below the limit
        # of 0.002000001 s. The residual is above the limit, as in
        # test_residual_in_a_reason_is_not_a_difference_of_floats, and the
        # reason shows it at the limit.
        data = self.off_line()
        x, y = self.solved(data)
        self.assertEqual((x, math.floor(y)), (1500, 333332583333))
        self.assertTrue(Fraction(1, 4) < y % 1 < Fraction(1, 2))
        analyze = load(self.NAME)
        self.assertIn("root", analyze.__globals__)
        analyze.__globals__["root"] = lambda square: Fraction(math.isqrt(int(square)))
        self.assertEqual(analyze.__globals__["root"](Fraction(31, 2)), 3)
        output = analyze(data)
        self.assert_outcome(output, "finding")
        reason = "worst residual 0.002000001 s exceeds max_residual_s 0.002000001"
        self.assertEqual(output["reasons"], [reason])
        self.assertEqual(output["worst_residual_s"], 0.002)

    def test_numbers_in_a_reason_round_a_tie_to_the_even_digit(self):
        # By hand: the arrivals at a and b of in_line() are 1 s apart, the
        # largest difference that sound allows. With the arrival at a later
        # by 0.0000000015 s the difference is 1.0000000015 s, a tie between
        # 1.000000001 and 1.000000002, and it goes to the even digit, 2. With
        # 0.0000000065 s it is a tie between 6 and 7 and goes down, to 6. The
        # floats nearest to these two differences are a little below the
        # first and a little above the second, so a float prints 1 and 7.
        self.assertEqual(f"{1.0000000015:.9f}", "1.000000001")
        self.assertEqual(f"{1.0000000065:.9f}", "1.000000007")
        ties = [(2.0000000015, "1.000000002"), (2.0000000065, "1.000000006")]
        for arrival, shown in ties:
            with self.subTest(arrival=arrival):
                data = self.in_line()
                data["arrivals_s"]["a"] = arrival
                output = run(self.NAME, **data)
                self.assert_outcome(
                    output,
                    "finding",
                    f"arrivals at a and b differ by {shown} s, "
                    "above the largest possible 1.000000000 s",
                )

    def test_shift_equal_to_the_limit_does_not_exceed_it(self):
        # By construction: the sensors are 6, 9, 36 and 9 m from a source at
        # the origin, and at 1000 m/s the call arrives after 0.006, 0.009,
        # 0.036 and 0.009 s. Independent calculation: shift() solves each
        # system with one arrival moved by 0.0001 s, by Cramer's rule in
        # fractions, and the square of the largest move is exactly the square
        # of 51/160 = 0.31875 m. In floats the root of that square is
        # 0.31875000000000003 m, which is above the limit.
        data = {
            "sensors": {"a": [6, 0], "b": [0, 9], "c": [-36, 0], "d": [0, -9]},
            "arrivals_s": {"a": 0.006, "b": 0.009, "c": 0.036, "d": 0.009},
            "sound_speed_m_s": 1000,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0.0001,
            "max_residual_s": 0,
            "max_position_shift_m": 0.31875,
        }
        self.assertEqual(self.solved(data), [0, 0])
        self.assertEqual(self.shift(data, root=False), Fraction(51, 160) ** 2)
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["largest_position_shift_m"], 0.31875)
        self.assertEqual(output["worst_residual_s"], 0.0)
        output = run(self.NAME, **dict(data, max_position_shift_m=0.318749))
        self.assert_outcome(
            output,
            "finding",
            "largest position shift 0.318750 m exceeds max_position_shift_m 0.318749",
        )

    def test_residuals_and_shift_are_rounded_in_the_output(self):
        # Independent calculation, as in test_finding_above_the_residual_limit:
        # residuals() and shift() give the numbers, and the output holds them
        # with twelve and with nine decimals. Neither is a round number here.
        data = self.moved("h3", 0.05, max_residual_s=1, max_position_shift_m=1000)
        residuals = self.residuals(data, [float(v) for v in self.solved(data)])
        output = run(self.NAME, **data)
        for name, wanted in residuals.items():
            self.assertNotEqual(wanted, round(wanted, 12))
            self.assertEqual(output["residuals_s"][name], round(wanted, 12))
        self.assertNotEqual(self.shift(data), round(self.shift(data), 9))
        self.assertEqual(output["largest_position_shift_m"], round(self.shift(data), 9))

    def test_worst_residual_is_the_largest_in_size_when_all_are_negative(self):
        # Independent calculation, as in the test above, with the arrival at h3
        # moved 0.05 s earlier instead of later. No pair is impossible: h3 then
        # trails h1 by 0.7 s over 1886.1 m. Every residual is then below zero,
        # so the worst one is the most negative, taken without its sign.
        data = self.moved("h3", -0.05, max_residual_s=0.01, max_position_shift_m=1000)
        position = [float(v) for v in self.solved(data)]
        residuals = self.residuals(data, position)
        self.assertTrue(all(r < -0.001 for r in residuals.values()), residuals)
        worst = -min(residuals.values())
        self.assertGreater(worst, 0.04)
        output = run(self.NAME, **data)
        self.assert_outcome(
            output,
            "finding",
            f"worst residual {worst:.9f} s exceeds max_residual_s 0.010000000",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["impossible_pairs"], [])
        for name, wanted in residuals.items():
            self.assertAlmostEqual(output["residuals_s"][name], wanted, delta=1e-12)
        self.assertAlmostEqual(output["worst_residual_s"], worst, delta=1e-12)

    def test_raised_sound_speed_moves_the_position_farther_than_lowered(self):
        # By hand: with the unknown R replaced by speed * R, the left side of
        # every equation is free of the sound speed and the right side is
        # |p|^2 / 2 - speed^2 * dt^2 / 2. The solved position is therefore
        # s0 - speed^2 * v for two fixed vectors s0 and v. Raising the speed c
        # by e moves it by |v| * (2 c e + e^2), and lowering it moves it by
        # |v| * (2 c e - e^2), so the two shifts are in the ratio
        # (2 c + e) / (2 c - e) and the raised speed always gives the larger.
        # No layout can make the lowered speed decide the result, which is why
        # no test has one. Checked here by the independent exact calculation.
        for label, data in [
            ("the worked example", self.case(timing_uncertainty_s=0)),
            ("a wide uncertainty", self.case(sound_speed_uncertainty_m_s=384)),
            ("inconsistent arrivals", self.moved("h3", 0.05)),
            ("three dimensions", self.case(self.SPACE, (100, -200, 300))),
        ]:
            with self.subTest(label):
                data["timing_uncertainty_s"] = 0
                speed = Fraction(data["sound_speed_m_s"])
                error = Fraction(data["sound_speed_uncertainty_m_s"])
                base = self.solved(data)
                up, down = (
                    sum(
                        (a - b) ** 2
                        for a, b in zip(base, self.solved(data, speed=speed + sign))
                    )
                    for sign in (error, -error)
                )
                # The squares of the two shifts, compared exactly in fractions.
                ratio = (2 * speed + error) / (2 * speed - error)
                self.assertGreater(down, 0)
                self.assertEqual(up, down * ratio**2)
                output = run(self.NAME, **data)
                self.assertAlmostEqual(
                    output["largest_position_shift_m"], math.sqrt(up), places=9
                )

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
        # linear solution needs one more: four in 2-D and five in 3-D, the
        # minimum that references/sources.md records. By construction: the
        # layouts are cut to 3, 4 and 1 sensors.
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

    def test_pivot_at_the_tolerance_is_ill_conditioned(self):
        # By hand. With the first sensor at the origin, the x column of the
        # system is (1, 0, 0, 0, 0, 0) and the y column is one millionth of
        # (N, 999999, 1414, 24, 5, 1), where N = 999999999999 is the sum of
        # the squares of the other five: 999998000001 + 1999396 + 576 + 25 +
        # 1. The second pivot of the normal equations is the squared length
        # of the y column less its part along the x column, N in units of
        # 1e-12, and the diagonal entry it started from is N * N + N. Their
        # ratio is 1 / (N + 1), exactly 1e-12: at the tolerance, which counts
        # as ill-conditioned. With the last sensor at 0.000002 the ratio is
        # (N + 3) / (N * N + N + 3), above 1e-12, and a position is solved.
        # The two pivots do not depend on the arrival times. The ratio is
        # also worked out here, as the squared sine of the angle between the
        # two columns. A timing uncertainty of 1 s leaves no pair impossible.
        def case(last):
            ys = [999999.999999, 0.999999, 0.001414, 0.000024, 0.000005, last]
            sensors = {"h0": [0, 0], "h1": [1, ys[0]]}
            sensors.update((f"h{k}", [0, y]) for k, y in enumerate(ys[1:], 2))
            arrivals = dict(zip(sensors, [0, 0.5, 0.1, 0.2, 0.3, 0.4, 0.25]))
            data = self.case(sensors=sensors, arrivals_s=arrivals)
            data.update(sound_speed_uncertainty_m_s=0, timing_uncertainty_s=1)
            xs = [Fraction(1)] + [Fraction(0)] * 5
            ys = [Fraction(str(y)) for y in ys]
            cosine = sum(x * y for x, y in zip(xs, ys)) ** 2
            cosine /= sum(x * x for x in xs) * sum(y * y for y in ys)
            return data, 1 - cosine

        data, ratio = case(0.000001)
        self.assertEqual(ratio, Fraction(1, 10**12))
        output = run(self.NAME, **data)
        self.assert_outcome(output, "undetermined", "the position is not fixed")
        self.assertEqual(output["impossible_pairs"], [])
        self.assert_nothing_solved(output)
        data, ratio = case(0.000002)
        self.assertGreater(ratio, Fraction(1, 10**12))
        output = run(self.NAME, **data)
        self.assertEqual(output["impossible_pairs"], [])
        self.assertFalse(any("not fixed" in r for r in output["reasons"]))
        self.assertIsNotNone(output["position_m"])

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
        # By construction: the arrival times are the distances to a source at
        # (100, 300) m divided by the sound speed, consistent to float rounding.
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
        # By construction: PLANE[:3] has three sensors, and no limit is declared.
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
        # few for a position, which needs four in 2-D.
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
            "arrivals at a and b differ by 2.000000000 s, "
            "above the largest possible 1.000000000 s",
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
            "exceeds max_residual_s 0.010000000",
            "max_position_shift_m is not declared",
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_malformed_sensors_and_arrivals(self):
        good = self.case()
        sensors, arrivals = good["sensors"], good["arrivals_s"]
        places = sensors.items()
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
            ("every sensor in 1-D", {"sensors": {n: p[:1] for n, p in places}}),
            ("every sensor in 4-D", {"sensors": {n: p + p for n, p in places}}),
            ("no coordinates at all", {"sensors": dict.fromkeys(sensors, [])}),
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
            ("residual limit past a float", {"max_residual_s": 10**400}),
            ("sound speed past a float", {"sound_speed_m_s": 10**400}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_numbers_too_extreme_to_report(self):
        # By construction: the numbers are finite, so each passes the check of
        # its own type and range, but a result is beyond the largest float.
        # The smallest float above zero as the sound speed makes a residual,
        # which is a distance divided by the speed, about 1e326 s. Arrivals
        # that are 1e308 s apart, with a timing uncertainty as large, are not
        # an impossible pair, and the position they give is beyond a float:
        # solved() shows that, in fractions. Arrivals 2e308 s apart are an
        # impossible pair, and the reason cannot hold their difference.
        tiny = self.case(sound_speed_m_s=5e-324, sound_speed_uncertainty_m_s=0)
        apart = self.case(timing_uncertainty_s=1e308)
        apart["arrivals_s"]["h2"] = 1e308
        beyond = max(abs(x) for x in self.solved(apart))
        self.assertGreater(beyond, Fraction(sys.float_info.max))
        pair = self.case()
        pair["arrivals_s"].update(h1=-1e308, h2=1e308)
        for label, data in [
            ("a sound speed near zero", tiny),
            ("a position beyond a float", apart),
            ("a difference of arrivals beyond a float", pair),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, "too large to report"):
                    run(self.NAME, **data)
        # Coordinates of 1e200 m have squares beyond a float, and no result
        # is beyond one. Independent calculation: exact_residuals(), in
        # fractions and in decimals of 60 digits.
        far = self.case()
        far["sensors"] = {n: [v * 1e200 for v in p] for n, p in far["sensors"].items()}
        output = run(self.NAME, **far)
        self.assert_outcome(output, "finding", "worst residual", "largest position")
        for name, wanted in self.exact_residuals(far).items():
            self.assertEqual(output["residuals_s"][name], float(wanted))

    def test_missing_required_keys(self):
        self.assert_requires(
            "sensors",
            "arrivals_s",
            "sound_speed_m_s",
            "sound_speed_uncertainty_m_s",
            "timing_uncertainty_s",
        )

    def test_command_reports_malformed_input(self):
        data = self.case(sound_speed_m_s=0)
        self.assert_command_rejects(data)
