"""Tests for the tdoa-localization skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import itertools
import json
import math
import random
import re
import unicodedata
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

from test_input_checks import (
    REAL_NAMES,
    InputCheckTests,
    example_input,
    example_output,
    fault_text,
    is_name,
    load,
    look_of,
    module,
    run,
)


def decimal(value, places=None, digits=60):
    """Return a fraction as a decimal of 60 digits, or rounded to some places.

    Rounding takes a tie to the even digit, which is what SKILL.md says of
    the numbers in the output and in a reason.
    """
    with localcontext() as context:
        context.prec = digits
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


def fixes_a_position(points, times, speed):
    """Say whether the linear system is well-conditioned, without the helper.

    The columns of the system, the coordinates and then the extra distances,
    are made orthogonal one after another, by Gram-Schmidt. SKILL.md calls
    the system ill-conditioned when what is left of a column has a squared
    length at or below 1e-12 of the squared length of the column. The helper
    reads the same ratio from the pivots of the normal equations.
    """
    points = [[Fraction(str(v)) for v in point] for point in points]
    times = [Fraction(str(t)) for t in times]
    rows = [
        [a - b for a, b in zip(point, points[0])]
        + [Fraction(str(speed)) * (time - times[0])]
        for point, time in zip(points[1:], times[1:])
    ]
    kept = []
    for column in zip(*rows):
        left = list(column)
        for other in kept:
            share = sum(a * b for a, b in zip(column, other))
            share /= sum(a * a for a in other)
            left = [a - share * b for a, b in zip(left, other)]
        whole = sum(a * a for a in column)
        if sum(a * a for a in left) <= Fraction(1, 10**12) * whole:
            return False
        kept.append(left)
    return True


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
    RESIDUAL_PLACES, SHIFT_PLACES = 12, 9  # The decimals of the output, by SKILL.md.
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

    @staticmethod
    def names(data):
        """Return the sensor names in the order of the output, without the helper.

        SKILL.md gives the rule: the sensors are put in the order of their
        arrivals; of several with one arrival, the one whose coordinates are
        smaller, compared in their order, goes first; of several at one
        place, the one whose name sorts first. The first is the reference.
        """

        def values(name):
            point = [Fraction(str(v)) for v in data["sensors"][name]]
            return Fraction(str(data["arrivals_s"][name])), point, name

        return sorted(data["sensors"], key=values)

    def moved(self, name, by, **changes):
        """Return the worked example with one arrival moved by a number of seconds."""
        data = self.case(**changes)
        data["arrivals_s"][name] += by
        return data

    def solved(self, data, times=None, speed=None):
        """Return the position for an input by the independent exact calculation.

        times, when given, follow the order of names().
        """
        names = self.names(data)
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
        names = self.names(data)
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

    def residuals(self, data, position):
        """Return observed minus implied arrival-time differences to the reference."""
        names = self.names(data)
        ranges = [math.dist(data["sensors"][name], position) for name in names]
        times = [data["arrivals_s"][name] for name in names]
        return {
            name: (time - times[0]) - (far - ranges[0]) / data["sound_speed_m_s"]
            for name, time, far in list(zip(names, times, ranges))[1:]
        }

    def variants(self, data):
        """Return the position for each input moved by its uncertainty, or None.

        The sound speed up and down, then each arrival time up and down, as
        in shift(). None stands for a variant whose system is ill-conditioned
        by fixes_a_position(), which has no position.
        """
        names = self.names(data)
        points = [data["sensors"][name] for name in names]
        times = [Fraction(str(data["arrivals_s"][name])) for name in names]
        speed = Fraction(str(data["sound_speed_m_s"]))
        speed_error = Fraction(str(data["sound_speed_uncertainty_m_s"]))
        time_error = Fraction(str(data["timing_uncertainty_s"]))
        changed = [(times, speed + speed_error), (times, speed - speed_error)]
        for k in range(len(times)):
            for step in (time_error, -time_error):
                moved = times[:k] + [times[k] + step] + times[k + 1 :]
                changed.append((moved, speed))
        return [
            exact_position(points, moved, fast)
            if fixes_a_position(points, moved, fast)
            else None
            for moved, fast in changed
        ]

    def assert_agrees(self, data):
        """Check an output with a position against the exact calculation.

        The position is that of solved(), the residuals those of
        exact_residuals() in decimals of 150 digits, and the shift the
        largest over variants(). The outcome follows from them: a finding
        when a number is above its limit, otherwise undetermined when a
        variant has no position or a limit is not declared.
        """
        output = run(self.NAME, **data)
        self.assertEqual(output["impossible_pairs"], [])
        position = self.solved(data)
        self.assertEqual(output["position_m"], [float(v) for v in position])
        residuals = self.exact_residuals(data, digits=150)
        for name, wanted in residuals.items():
            shown = float(decimal(wanted, self.RESIDUAL_PLACES, 150))
            self.assertEqual(output["residuals_s"][name], shown, name)
        worst = max(map(abs, residuals.values()))
        trials = self.variants(data)
        moves = [
            sum((a - b) ** 2 for a, b in zip(position, trial))
            for trial in trials
            if trial is not None
        ]
        with localcontext() as context:
            context.prec = 150
            shift = Fraction(decimal(max(moves), digits=150).sqrt())
        shown = float(decimal(shift, self.SHIFT_PLACES, 150))
        self.assertEqual(output["largest_position_shift_m"], shown)
        limits = [data.get("max_residual_s"), data.get("max_position_shift_m")]
        over = [
            limit is not None and value > Fraction(str(limit)) ** 2
            for value, limit in zip((worst**2, max(moves)), limits)
        ]
        unknown = len(moves) < len(trials) or None in limits
        outcome = "finding" if any(over) else "undetermined" if unknown else "pass"
        self.assert_outcome(output, outcome)
        return output

    def exact_residuals(self, data, digits=60):
        """Return the residuals to 60 digits, without the helper and without floats.

        solved() gives the position in fractions, each distance is a root
        taken in decimals of 60 digits, and a residual is the arrival-time
        difference to the reference less the difference of the distances
        over the sound speed. Each is returned as a fraction.
        """
        names = self.names(data)
        position = self.solved(data)
        with localcontext() as context:
            context.prec = digits
            ranges = [
                sum(
                    decimal((Fraction(str(v)) - x) ** 2, digits=digits)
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

    def test_reference_is_chosen_by_its_values(self):
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        # By construction, in the worked example: h1 hears the call first, so
        # it is the reference wherever it is listed, and every order of the
        # sensors gives the output of the worked example, key for key: the
        # residuals are in the order of the arrivals, and h2, h3 and h4 are
        # 1248, 1632 and 2400 m from the source.
        data = self.case()
        wanted = example_output(self.NAME)
        for order in itertools.permutations(data["sensors"]):
            with self.subTest(order=order):
                sensors = {n: data["sensors"][n] for n in order}
                output = analyze(dict(data, sensors=sensors))
                self.assertEqual(output, wanted)
                self.assertEqual(output["reference_sensor"], "h1")
                self.assertEqual(list(output["residuals_s"]), ["h2", "h3", "h4"])
        # Two sensors that hear the call at the same time: the reference is
        # the one with the smaller coordinates. By construction: a fifth
        # sensor at (-288, 384) m from the source is 480 m from it, like h1
        # at (288, 384) m, and its x of 500 - 288 = 212 m is below the 788 m
        # of h1. Its y is the same, so with x and y exchanged in every
        # sensor it is the second coordinate that decides.
        data = self.case(self.PLANE + [((-288, 384), 480)])
        self.assertEqual(data["arrivals_s"]["h1"], data["arrivals_s"]["h5"])
        self.assertEqual(
            (data["sensors"]["h1"], data["sensors"]["h5"]), ([788, 584], [212, 584])
        )
        for order in itertools.permutations(data["sensors"]):
            sensors = {n: data["sensors"][n] for n in order}
            output = analyze(dict(data, sensors=sensors))
            self.assert_outcome(output, "pass")
            self.assertEqual(output["reference_sensor"], "h5")
            self.assertEqual(output["position_m"], [500.0, 200.0])
            turned = {n: p[::-1] for n, p in sensors.items()}
            output = analyze(dict(data, sensors=turned))
            self.assertEqual(output["reference_sensor"], "h5")
            self.assertEqual(output["position_m"], [200.0, 500.0])
        # Two sensors at one place with one arrival time: the reference is
        # the one whose name sorts first. By construction, the worked example
        # with a second sensor where h1 is, so the position is its own.
        data = self.case()
        for twin in ("h0", "h1b"):
            first = min(twin, "h1")
            for order in itertools.permutations([*data["sensors"], twin]):
                sensors = {n: data["sensors"]["h1" if n == twin else n] for n in order}
                arrivals = dict(data["arrivals_s"], **{twin: data["arrivals_s"]["h1"]})
                output = analyze(dict(data, sensors=sensors, arrivals_s=arrivals))
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reference_sensor"], first)
                self.assertEqual(output["position_m"], [500.0, 200.0])
                self.assertEqual(output["residuals_s"][max(twin, "h1")], 0.0)

    def test_outcome_does_not_depend_on_the_sensor_listed_first(self):
        # Independent calculation: assert_agrees(), with the reference that
        # names() gives, and residuals against h2 worked out here in floats.
        # The arrival at h3 of the worked example is 0.01 s late. Four
        # sensors in 2-D have one position whatever the reference, but a
        # residual is a difference to the reference: against h1 the worst
        # one is 0.0094 s, above the limit of 0.008 s, and against h2 it
        # would be 0.0072 s, below it. h1 hears the call first, so it is the
        # reference in every order, and every order gives the finding.
        data = self.moved("h3", 0.01, max_residual_s=0.008, max_position_shift_m=1000)
        first = self.assert_agrees(data)
        self.assertEqual(first["reference_sensor"], "h1")
        self.assert_outcome(first, "finding", "worst residual 0.009355687 s exceeds")
        position = [float(v) for v in self.solved(data)]
        far = {n: math.dist(p, position) for n, p in data["sensors"].items()}
        against_h2 = [
            data["arrivals_s"][n]
            - data["arrivals_s"]["h2"]
            - (far[n] - far["h2"]) / self.SPEED
            for n in data["sensors"]
        ]
        self.assertAlmostEqual(max(map(abs, against_h2)), 0.0072, places=4)
        for order in itertools.permutations(data["sensors"]):
            sensors = {n: data["sensors"][n] for n in order}
            output = run(self.NAME, **dict(data, sensors=sensors))
            self.assertEqual(output, first)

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
        # Independent calculation, one input at a time: sound speed ±8 m/s and
        # each arrival ±0.001 s, solved by Cramer's rule as in exact_position().
        # The source at (500, 200) moves by 4.9937 m, which is 4.99 m at two
        # decimals, and the source at (500, 20200) moves by 3293.68 m, which
        # is 3293.7 m at one decimal. SKILL.md quotes these as about 5 m and
        # 3.3 km.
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
        # last one is rounded. A pair names the sensor that heard the call
        # first, which is b, before the other.
        self.assert_outcome(
            output,
            "finding",
            "arrivals at b and a differ by 1.00097656",
            "above the largest possible 1.000000000 s",
        )
        self.assertEqual(output["impossible_pairs"], [["b", "a"]])
        # Every pair is checked, not only the pairs with the reference sensor.
        data["sensors"] = {name: data["sensors"][name] for name in "cdab"}
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "arrivals at b and a differ")
        self.assertEqual(output["reference_sensor"], "c")
        self.assertEqual(output["impossible_pairs"], [["b", "a"]])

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
        self.assertEqual(output["impossible_pairs"], [["b", "a"]])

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

    def on_axes_early(self, **changes):
        """Return four sensors on the axes whose arrivals are all too early.

        By hand. With the reference a at the origin of the equations and the
        source at the origin of the frame, a sensor at the distance d from
        the source that is e metres late gives e * R = (d^2 - a^2 - e^2) / 2,
        where a is the distance of the reference and R the unknown that the
        solution takes for it. The sensors a, b, c and d are 0.03, 0.21, 0.39
        and 0.87 m from the origin. With e = 0.06, 0.18 and 0.60 m all three
        equations hold for R = 0.33 m: 0.06 * 0.33 = (0.0441 - 0.0009 -
        0.0036) / 2 = 0.0198, 0.18 * 0.33 = (0.1521 - 0.0009 - 0.0324) / 2 =
        0.0594 and 0.60 * 0.33 = (0.7569 - 0.0009 - 0.36) / 2 = 0.198. So
        the origin is the solution for arrivals 0.06, 0.18 and 0.60 m of
        sound after a, which at 1500 m/s is 0.00004, 0.00012 and 0.0004 s. A
        call from the origin arrives 0.18, 0.36 and 0.84 m of sound after a,
        so the residuals are -0.12, -0.18 and -0.24 m of sound: -0.00008,
        -0.00012 and -0.00016 s. a hears the call first and is the
        reference.
        """
        data = self.on_axes(max_residual_s=0.00016)
        data["sensors"] = {
            "a": [0.03, 0],
            "b": [0, 0.21],
            "c": [-0.39, 0],
            "d": [0, -0.87],
        }
        data["arrivals_s"] = {"a": 0, "b": 0.00004, "c": 0.00012, "d": 0.0004}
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
        # By hand, in on_axes_early(): the residuals are -0.00008, -0.00012
        # and -0.00016 s. The worst one is negative and equals the limit in
        # size. solved() puts the source at the origin.
        early = self.on_axes_early()
        self.assertEqual(self.solved(early), [0, 0])
        output = run(self.NAME, **early)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reference_sensor"], "a")
        self.assertEqual(
            output["residuals_s"], {"b": -0.00008, "c": -0.00012, "d": -0.00016}
        )
        self.assertEqual(output["worst_residual_s"], 0.00016)
        # A limit one unit lower in its ninth decimal is exceeded, from both
        # sides.
        for label, case, limit, shown in [
            ("late", data, 0.000119999, "0.000120000"),
            ("early", early, 0.000159999, "0.000160000"),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **dict(case, max_residual_s=limit))
                self.assert_outcome(
                    output,
                    "finding",
                    f"worst residual {shown} s exceeds max_residual_s {limit:.9f}",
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
                    f"arrivals at b and a differ by {shown} s, "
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
            "largest position shift 4.993683 m exceeds max_position_shift_m 4.000000",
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
        # By hand. With the reference h0, which hears the call first, at the
        # origin, the x column of the system is (1, 0, 0, 0, 0, 0) and the y
        # column is one millionth of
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

    def test_thin_array_is_solved_and_has_a_large_shift(self):
        # What SKILL.md says under Gotchas. By construction: five sensors
        # along 9.5 km of the x axis, each within a millimetre of it, and a
        # source at (1000, 3000) m, with the arrivals rounded to a
        # nanosecond. The columns of the system are not parallel, so it is
        # not ill-conditioned, although the y column is 1e-14 of the x
        # column in squared length, and the y of the source hangs on the
        # millimetres. Independent calculation: assert_agrees(). The
        # residuals are within the limit and the shift, about 6500 km, is
        # the only finding.
        sensors = {
            "s1": [-5000, 0.001],
            "s2": [-2000, -0.001],
            "s3": [1000, 0.0005],
            "s4": [3000, 0],
            "s5": [4500, -0.0005],
        }
        arrivals = {
            name: round(10 + math.dist(point, (1000, 3000)) / 1500, 9)
            for name, point in sensors.items()
        }
        data = {
            "sensors": sensors,
            "arrivals_s": arrivals,
            "sound_speed_m_s": 1500,
            "sound_speed_uncertainty_m_s": 5,
            "timing_uncertainty_s": 0.0001,
            "max_residual_s": 0.001,
            "max_position_shift_m": 10,
        }
        output = self.assert_agrees(data)
        self.assert_outcome(output, "finding", "largest position shift 6499")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["reference_sensor"], "s3")
        self.assertAlmostEqual(output["position_m"][0], 1000, places=3)
        self.assertAlmostEqual(output["position_m"][1], 3000, delta=2)
        self.assertEqual(round(output["largest_position_shift_m"] / 100000), 65)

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
        # By hand: the rectangle with the source on its axis, but with the
        # arrival at h4 one 64th of a second early, which is 24 m of sound.
        # h1 and h2 hear the call first, and h2 has the smaller coordinates,
        # so it is the reference. From h2, the offset of h3 is the sum of
        # those of h1 and h4, so the system has no solution exactly when the
        # extra distance of h3 is the sum of the other two. As given, the
        # extra distances of h1, h3 and h4 are 0, 192 and 168 m. An
        # uncertainty of 1/64 s moves one of them by 24 m, or all three for
        # h2: the sum holds with h2 earlier (24, 216, 192), h1 later (24,
        # 192, 168), h3 earlier (0, 168, 168) and h4 later (0, 192, 192),
        # which is the system of the test above. That is 4 of the 2 * 4 + 2
        # = 10 variants, and the largest shift is that of the other six.
        # Independent calculation: variants() and assert_agrees().
        data = self.case(
            self.RECTANGLE,
            source=(0, 0),
            sound_speed_uncertainty_m_s=0,
            timing_uncertainty_s=1 / 64,
            max_residual_s=1,
            max_position_shift_m=100000,
        )
        data["arrivals_s"]["h4"] -= 1 / 64
        trials = self.variants(data)
        # In the order of variants(): the speed up and down, then the
        # arrival at h2, h1, h4 and h3, each later and earlier. That is the
        # order of the arrivals: h4, 1/64 s early, is now before h3. By hand
        # from the list above: h2 earlier is variant 3, h1 later 4, h4 later
        # 6 and h3 earlier 9.
        self.assertEqual(self.names(data), ["h2", "h1", "h4", "h3"])
        unsolved = [k for k, trial in enumerate(trials) if trial is None]
        self.assertEqual(unsolved, [3, 4, 6, 9])
        output = self.assert_agrees(data)
        self.assertEqual(output["outcome"], "undetermined")
        self.assertEqual(output["reasons"], [self.UNSOLVED])
        self.assertEqual(output["reference_sensor"], "h2")
        self.assertGreater(output["largest_position_shift_m"], 0)
        self.assertIsNotNone(output["worst_residual_s"])

    def rectangle_of_the_review(self, **changes):
        """Return the input of the fourth external review, a rectangle of 3 m by 4 m.

        By hand, at 1000 m/s, so that 0.001 s is 1 m of sound. d hears the
        sound first and is the reference. With d at the origin, a sensor at p
        that is e metres farther from the source gives p . s + e * R =
        (|p|^2 - e^2) / 2. a, b and c are at (0, -4), (3, -4) and (3, 0) from
        d, and e is 1 for each: -4y + R = 7.5, 3x - 4y + R = 12 and 3x + R =
        4, so x = 1.5, R = -0.5 and y = -2, which is the position (1.5, 2).
        The four sensors are all 2.5 m from it, so the residuals of a, b and
        c are 0.001 s each.
        The offset of b is the sum of those of a and c, so there is no
        position exactly when the e of b is the sum of the other two. As
        given they are 1, 1 and 1. With an arrival moved by the timing
        uncertainty of 0.001 s, which is 1 m:
        d later: e is 0, 0 and 0: no position.
        d earlier: e is 2, 2 and 2: 3x = 4.5, R = -1 and y = -2: no shift.
        a later: e is 2, 1 and 1: -4y + 2R = 6, 3x - 4y + R = 12 and 3x + R
            = 4, so y = -2, R = -1 and x = 5/3: a shift of 1/6 m.
        a earlier: e is 0, 1 and 1: no position.
        b later: e is 1, 2 and 1: no position.
        b earlier: e is 1, 0 and 1: R = -0.5, x = 1.5 and y = -2: no shift.
        c later: e is 1, 1 and 2: x = 1.5, 4.5 + 2R = 2.5, so R = -1 and
            -4y = 8.5: the position is (1.5, 1.875), a shift of 0.125 m.
        c earlier: e is 1, 1 and 0: no position.
        The sound speed has no uncertainty, so its two variants do not move.
        Four of the ten variants have no position, and the largest shift of
        the other six is 1/6 m, which is 0.166666667 to nine decimals.
        """
        data = {
            "sensors": {"a": [0, 0], "b": [3, 0], "c": [3, 4], "d": [0, 4]},
            "arrivals_s": {"a": 1, "b": 1, "c": 1, "d": 0.999},
            "sound_speed_m_s": 1000,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0.001,
            "max_residual_s": 1,
            "max_position_shift_m": 0.01,
        }
        data.update(changes)
        return data

    UNSOLVED = (
        "the linear system is ill-conditioned in 4 of the 10 variants with an "
        "input moved by its uncertainty: the largest position shift is that of "
        "the other variants"
    )

    def test_finding_is_kept_when_other_variants_have_no_position(self):
        # By hand, in rectangle_of_the_review(): a shift of 1/6 m is above the
        # limit of 0.01 m, and that finding stands although four variants
        # have no position.
        data = self.rectangle_of_the_review()
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        shift = (
            "largest position shift 0.166667 m exceeds max_position_shift_m 0.010000"
        )
        self.assertEqual(output["reasons"], [self.UNSOLVED, shift])
        self.assertEqual(output["reference_sensor"], "d")
        self.assertEqual(output["position_m"], [1.5, 2.0])
        self.assertEqual(output["residuals_s"], {"a": 0.001, "b": 0.001, "c": 0.001})
        self.assertEqual(output["largest_position_shift_m"], 0.166666667)
        # The independent calculation gives the same six positions, in the
        # order of variants(): the speed up and down, then d, a, b and c,
        # each later and earlier.
        trials = self.variants(data)
        self.assertEqual(
            [None if trial is None else list(trial) for trial in trials],
            [
                [Fraction(3, 2), 2],
                [Fraction(3, 2), 2],
                None,
                [Fraction(3, 2), 2],
                [Fraction(5, 3), 2],
                None,
                None,
                [Fraction(3, 2), 2],
                [Fraction(3, 2), Fraction(15, 8)],
                None,
            ],
        )
        self.assert_agrees(data)

    def test_undetermined_when_the_shift_of_the_solved_variants_is_within_the_limit(
        self,
    ):
        # By hand, in rectangle_of_the_review(): the largest shift of the six
        # variants with a position is 1/6 m. A limit of 1/6 m is not
        # exceeded, and neither is 0.2 m, but four variants have no position,
        # so the check is not passed either. The shift is still reported.
        for limit in (0.2, 1e8):
            with self.subTest(limit=limit):
                data = self.rectangle_of_the_review(max_position_shift_m=limit)
                output = run(self.NAME, **data)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.UNSOLVED])
                self.assertEqual(output["largest_position_shift_m"], 0.166666667)
        output = run(
            self.NAME, **self.rectangle_of_the_review(max_position_shift_m=None)
        )
        self.assert_outcome(output, "undetermined")
        undeclared = (
            "max_position_shift_m is not declared, so the largest position shift "
            "was not judged"
        )
        self.assertEqual(output["reasons"], [self.UNSOLVED, undeclared])
        self.assertEqual(output["largest_position_shift_m"], 0.166666667)
        # A residual above its limit is a finding as well. By hand: 0.001 s
        # at a, b and c, against a limit of 0.0005 s.
        data = self.rectangle_of_the_review(
            max_position_shift_m=1, max_residual_s=0.0005
        )
        output = run(self.NAME, **data)
        residual = "worst residual 0.001000000 s exceeds max_residual_s 0.000500000"
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [self.UNSOLVED, residual])

    def test_same_result_for_the_sensors_in_every_order(self):
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        # Property: the reference is chosen by its values, the system has one
        # row for each other sensor, and the normal equations are sums over
        # the rows, so no order of the sensors or of the keys of arrivals_s
        # changes the outcome or a number. The expected numbers are those of
        # assert_agrees(), for the input as it is written first.
        late = self.moved("h3", 0.0001, max_position_shift_m=20)
        five = self.case(self.PLANE + [((1920, 1440), 2400)])
        five["arrivals_s"]["h5"] += 0.004
        space = self.case(self.SPACE, (100, -200, 300), max_position_shift_m=1000)
        space["arrivals_s"]["h2"] += 0.0005
        # A fifth sensor that is 480 m from the source, like h1, hears the
        # call 0.000001 s after h1, and the timing uncertainty is twice
        # that, so with the arrival at h1 moved later h5 is the earliest.
        # The reference is still h1 in every variant: assert_agrees() solves
        # each variant from h1. The arrival at h3 is 0.004 s late, so
        # another reference would give another position.
        near = self.case(
            self.PLANE + [((-288, 384), 480)],
            sound_speed_uncertainty_m_s=0,
            timing_uncertainty_s=0.000002,
            max_residual_s=1,
            max_position_shift_m=1000,
        )
        near["arrivals_s"]["h5"] += 0.000001
        near["arrivals_s"]["h3"] += 0.004
        for label, data, outcome in [
            ("a residual within its limit", late, "pass"),
            ("a residual above its limit", five, "finding"),
            ("a variant in which another sensor is the earliest", near, "pass"),
            ("three dimensions", space, "pass"),
            ("variants without a position", self.rectangle_of_the_review(), "finding"),
        ]:
            first = self.assert_agrees(data)
            self.assertEqual(first["outcome"], outcome, label)
            for order in itertools.permutations(data["sensors"]):
                with self.subTest(label, order=order):
                    arrivals = {n: data["arrivals_s"][n] for n in reversed(order)}
                    sensors = {n: data["sensors"][n] for n in order}
                    changed = dict(data, sensors=sensors, arrivals_s=arrivals)
                    output = analyze(changed)
                    # The same text, so the keys are in the same order too:
                    # that of the arrivals, which names() gives.
                    self.assertEqual(json.dumps(output), json.dumps(first))
                    self.assertEqual(
                        [output["reference_sensor"], *output["residuals_s"]],
                        self.names(data),
                    )
        # An impossible pair is the same pair of sensors in every order, the
        # sensor that heard the call first before the other. By hand, as in
        # test_finding_for_an_impossible_pair: h1 and h2 only, and h1 hears
        # the call first.
        data = self.moved("h2", 0.4)
        for order in itertools.permutations(data["sensors"]):
            sensors = {n: data["sensors"][n] for n in order}
            output = analyze(dict(data, sensors=sensors))
            self.assert_outcome(output, "finding", "no position is solved")
            self.assertEqual(len(output["reasons"]), 2)
            self.assertEqual(output["reference_sensor"], "h1")
            self.assertEqual(output["impossible_pairs"], [["h1", "h2"]])
        # Several impossible pairs are in the order of the arrivals as well.
        # By construction, from in_line(): the arrivals are in the order c,
        # d, b, a, so c is the reference, and with the arrival at a 1.5 s
        # later, at 3.5 s, it trails each of the others by more than sound
        # needs: at most 2.43 s from c and d and 1 s from b.
        data = self.in_line()
        data["arrivals_s"]["a"] = 3.5
        for order in itertools.permutations(data["sensors"]):
            sensors = {n: data["sensors"][n] for n in order}
            output = analyze(dict(data, sensors=sensors))
            self.assertEqual(output["reference_sensor"], "c")
            self.assertEqual(
                output["impossible_pairs"], [["c", "a"], ["d", "a"], ["b", "a"]]
            )

    def test_residual_for_the_largest_coordinates(self):
        # The layout of the fourth external review, with sensors 1e8 m apart,
        # the largest coordinate that is read. By hand, with L = 1e8 and the
        # speed 1000 m/s: b and c hear the sound with a, so 2 L x = L^2 and
        # 2 L y = L^2, and the position is (L/2, L/2). Its distance to a is
        # L / sqrt(2), and to d at (1, 0) it is the root of L^2 / 2 - L + 1,
        # which is L / sqrt(2) less 1 / sqrt(2), plus 1 / (2 sqrt(2) L) to
        # first order. The residual at d is then 0.001 s + 0.000707106781 s
        # less 3.5e-12 s: 0.001707106778 s. A float holds a distance of 7e7 m
        # to 1.5e-8 m, so a difference of two floats is wrong in the eleventh
        # decimal of a second. Independent calculation of all twelve:
        # exact_residuals(), in decimals of 150 digits.
        data = {
            "sensors": {"a": [0, 0], "b": [1e8, 0], "c": [0, 1e8], "d": [1, 0]},
            "arrivals_s": {"a": 0, "b": 0, "c": 0, "d": 0.001},
            "sound_speed_m_s": 1000,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 0.00175,
            "max_position_shift_m": 1,
        }
        self.assertEqual(self.solved(data), [5 * 10**7, 5 * 10**7])
        wanted = self.exact_residuals(data, digits=150)["d"]
        by_hand = 0.001 + 0.001 / math.sqrt(2) - 0.001 / (2 * math.sqrt(2) * 1e8)
        self.assertAlmostEqual(float(wanted), by_hand, places=14)
        self.assertEqual(str(decimal(wanted, 12, 150)), "0.001707106778")
        output = self.assert_agrees(data)
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["residuals_s"], {"b": 0.0, "c": 0.0, "d": 0.001707106778}
        )
        # Just below that residual the limit is exceeded, and the reason shows
        # both to nine decimals.
        output = run(self.NAME, **dict(data, max_residual_s=0.0017071067))
        self.assert_outcome(
            output,
            "finding",
            "worst residual 0.001707107 s exceeds max_residual_s 0.001707107",
        )
        # The review had the sensors 2e53 m apart, where the residual came
        # out as 0.002 s. That is not a coordinate of a sensor.
        data["sensors"].update(b=[2e53, 0], c=[0, 2e53])
        message = "^a coordinate of b must be a number, 0, or from 1e-6 to 1e8 in size$"
        with self.assertRaisesRegex(ValueError, message):
            run(self.NAME, **data)

    def test_root_is_right_to_forty_decimals_at_every_size(self):
        # Property, from SKILL.md: a root is never above the true root and
        # less than 1e-40 below it, and the root of the square of a fraction
        # is exact. The squares go from 1e-90 to 1e157 m^2: the bound in the
        # helper has a solved position below 1e78 m. By hand: 49/4 is the
        # square of 7/2.
        root = load(self.NAME).__globals__["root"]
        self.assertEqual(root(Fraction(49, 4)), Fraction(7, 2))
        long = Fraction(10**78) + Fraction(1, 3)
        self.assertEqual(root(long * long), long)
        self.assertEqual(root(Fraction(0)), 0)
        step = Fraction(1, 10**40)
        for square in (
            Fraction(2),
            Fraction(2 * 10**106),
            Fraction(10**157, 3),
            Fraction(1, 10**90),
            Fraction(5, 10**81),
            Fraction(2 * 10**16) + Fraction(1, 7),
        ):
            with self.subTest(square=square):
                found = root(square)
                self.assertLessEqual(found * found, square)
                self.assertGreater((found + step) ** 2, square)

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
        deep, deep_object = [], {}
        for _ in range(100000):  # Deeper than Python prints or compares.
            deep, deep_object = [deep], {"a": deep_object}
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
            ("arrivals beyond the range", {"arrivals_s": dict(arrivals, h1=-1e308)}),
            ("a coordinate nested deeply", {"sensors": dict(sensors, h4=[deep, 2])}),
            ("a sensor nested deeply", {"sensors": dict(sensors, h4=deep)}),
            ("sensors nested deeply", {"sensors": deep_object}),
            ("an arrival nested deeply", {"arrivals_s": dict(arrivals, h2=deep)}),
            ("arrivals nested deeply", {"arrivals_s": deep_object}),
            ("a sound speed nested deeply", {"sound_speed_m_s": deep}),
            ("a limit nested deeply", {"max_residual_s": deep_object}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **dict(good, **changes))
        with self.assertRaisesRegex(ValueError, "^the input must be a JSON object$"):
            load(self.NAME)(deep)

    @staticmethod
    def is_a_name(text):
        """Say whether a text is a sensor name by SKILL.md, without the helper's test.

        In normal form C it has 1 to 1000 characters, and each of them shows
        or is, inside the name, a space or a joiner. is_name() of
        tests/test_input_checks.py says so from the Unicode category of each
        character; the helper asks str.isprintable() and three fixed lists.
        """
        return is_name(unicodedata.normalize("NFC", text))

    def heard_by_two(self, in_sensors, in_arrivals):
        """Return two sensors 1536 m apart that hear a call 2 s apart.

        By construction: sound needs 1 s for 1536 m, so the pair is
        impossible and the output names both sensors, in a pair and in a
        reason. The sensor under test hears the call first. No position is
        solved for two sensors, so the input is cheap.
        """
        return {
            "sensors": {in_sensors: [0, 0], "zz": [1536, 0]},
            "arrivals_s": {in_arrivals: 0, "zz": 2},
            "sound_speed_m_s": self.SPEED,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
        }

    # What the helper says of a name that is not text or not 1 to 1000
    # characters long, and the start of what it says of any other fault.
    NO_NAME = "the name of a sensor must be text of 1 to 1000 characters"
    A_NAME = "the name of a sensor"
    ONCE = "^sensors and arrivals_s must name the same sensors, each once$"

    def assert_no_name(self, analyze, data, message):
        """Check that an input is refused with exactly one message."""
        with self.assertRaises(ValueError) as caught:
            analyze(data)
        self.assertEqual(str(caught.exception), message)

    def test_sensor_names(self):
        # A name is read in NFC, so a name written with a combining accent
        # in one object and as one letter in the other is one sensor, and
        # the output carries the NFC form whichever object has which. By
        # construction: the worked example with another name for h2, so the
        # output is that of the worked example under that name.
        apart, joined = "re\u0301ef", "r\u00e9ef"
        self.assertEqual(unicodedata.normalize("NFC", apart), joined)
        good = self.case()
        wanted = json.loads(
            json.dumps(example_output(self.NAME)).replace('"h2"', json.dumps(joined))
        )
        self.assertEqual(list(wanted["residuals_s"]), [joined, "h3", "h4"])
        for in_sensors, in_arrivals in itertools.product((apart, joined), repeat=2):
            with self.subTest(in_sensors=in_sensors, in_arrivals=in_arrivals):
                sensors = {
                    in_sensors if n == "h2" else n: p
                    for n, p in good["sensors"].items()
                }
                arrivals = {
                    in_arrivals if n == "h2" else n: time
                    for n, time in good["arrivals_s"].items()
                }
                output = run(
                    self.NAME, **dict(good, sensors=sensors, arrivals_s=arrivals)
                )
                self.assertEqual(json.dumps(output), json.dumps(wanted))
        # Two sensors whose names are one text, in either object, and a name
        # that only one object has, are each malformed. Case counts.
        sensors, arrivals = good["sensors"], good["arrivals_s"]
        both = {apart: [1, 2], joined: [3, 4], "c": [5, 9], "d": [7, 1]}
        for label, changes in [
            (
                "one text twice in sensors",
                {"sensors": both, "arrivals_s": {joined: 1, "c": 1, "d": 1}},
            ),
            (
                "one text twice in arrivals_s",
                {
                    "sensors": {joined: [3, 4], "c": [5, 9], "d": [7, 1], "e": [2, 2]},
                    "arrivals_s": {apart: 1, joined: 1, "c": 1, "d": 1, "e": 1},
                },
            ),
            (
                "one text twice in both",
                {"sensors": both, "arrivals_s": dict.fromkeys(both, 1)},
            ),
            ("another case", {"arrivals_s": dict(arrivals, H2=arrivals["h2"])}),
            (
                "a name of sensors only",
                {"sensors": dict(sensors, h5=[1, 2])},
            ),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, self.ONCE):
                    run(self.NAME, **dict(good, **changes))

    def test_a_sensor_name_has_one_form(self):
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        # SKILL.md: a name is 1 to 1000 characters, each of which shows or
        # is, inside the name, a space or a joiner. It is read in NFC, and
        # the helper refuses every other name and repairs none. The error
        # names the first character that is no part of a name by its place
        # and its code point. Each refusal and its message by hand.
        inside = "is no part of a name"
        at_end = "is no part of a name at an end of it"
        refused = {
            "empty": ("", None),
            "a space": (" ", f"character 1 of 1, U+0020, {at_end}"),
            "a space at the start": (" h1", f"character 1 of 3, U+0020, {at_end}"),
            "a space at the end": ("h1 ", f"character 3 of 3, U+0020, {at_end}"),
            "a no-break space at the end": (
                "h1\u00a0",
                f"character 3 of 3, U+00A0, {at_end}",
            ),
            "an ideographic space at the start": (
                "\u3000h1",
                f"character 1 of 3, U+3000, {at_end}",
            ),
            "a joiner at the end": ("h1\u200d", f"character 3 of 3, U+200D, {at_end}"),
            "a non-joiner at the start": (
                "\u200ch1",
                f"character 1 of 3, U+200C, {at_end}",
            ),
            "a non-joiner alone": ("\u200c", f"character 1 of 1, U+200C, {at_end}"),
            "a tab": ("hydro\t1", f"character 6 of 7, U+0009, {inside}"),
            "a line end": ("h1\n", f"character 3 of 3, U+000A, {inside}"),
            "a null character": ("h\x001", f"character 2 of 3, U+0000, {inside}"),
            "a delete character": ("h1\x7f", f"character 3 of 3, U+007F, {inside}"),
            "a next line character": ("h\x851", f"character 2 of 3, U+0085, {inside}"),
            "a line separator": ("h\u20281", f"character 2 of 3, U+2028, {inside}"),
            "a zero-width space": ("h\u200b1", f"character 2 of 3, U+200B, {inside}"),
            "a byte order mark": ("\ufeffh1", f"character 1 of 3, U+FEFF, {inside}"),
            "a soft hyphen": ("h\u00ad1", f"character 2 of 3, U+00AD, {inside}"),
            "a right-to-left override": (
                "h\u202e1",
                f"character 2 of 3, U+202E, {inside}",
            ),
            "a variation selector": ("h1\ufe0f", f"character 3 of 3, U+FE0F, {inside}"),
            "a Hangul filler": ("h\u31641", f"character 2 of 3, U+3164, {inside}"),
            "a lone surrogate": ("h\ud8001", f"character 2 of 3, U+D800, {inside}"),
            "a private use character": (
                "h\ue0001",
                f"character 2 of 3, U+E000, {inside}",
            ),
            "a code point that is not assigned": (
                "h\u03781",
                f"character 2 of 3, U+0378, {inside}",
            ),
            # The first fault is named: the tab, before the space at the end.
            "two faults": ("h\t1 ", f"character 2 of 4, U+0009, {inside}"),
            # The place counts the characters of the NFC form: e and its
            # accent are one, so the soft hyphen is the second of three.
            "a fault after a combining accent": (
                "e\u0301\u00ad1",
                f"character 2 of 3, U+00AD, {inside}",
            ),
            "1001 characters": ("a" * 1001, None),
            "1001 letters with a combining accent": ("e\u0301" * 1001, None),
            "a number, in process": (1, None),
            "a null, in process": (None, None),
            "a tuple, in process": (("h1",), None),
        }
        self.assertEqual(
            f"{self.A_NAME}: {refused['a soft hyphen'][1]}",
            "the name of a sensor: character 2 of 3, U+00AD, is no part of a name",
        )
        for label, (name, fault) in refused.items():
            self.assertFalse(isinstance(name, str) and self.is_a_name(name), label)
            message = self.NO_NAME if fault is None else f"{self.A_NAME}: {fault}"
            for other in (name, "h1"):  # In both objects, and in one of them.
                for data in (
                    self.heard_by_two(name, other),
                    self.heard_by_two(other, name),
                ):
                    with self.subTest(label, other=other):
                        self.assert_no_name(analyze, data, message)
        # The length is that of the form. By hand: e and a combining acute
        # accent are one character in NFC, so 1000 of them written as 2000
        # code points are a name of 1000 characters. The Devanagari letter qa,
        # U+0958, is two code points in NFC, because Unicode excludes it from
        # composition, so 500 of them are a name of 1000 and 501 are too long.
        # A space of any kind, any number of spaces and a joiner are part of
        # a name inside it, and the name is written back as it is.
        self.assertEqual(unicodedata.normalize("NFC", "e\u0301"), "\u00e9")
        self.assertEqual(unicodedata.normalize("NFC", "\u0958"), "\u0915\u093c")
        for written, form in [
            ("a" * 1000, "a" * 1000),
            ("e\u0301" * 1000, "\u00e9" * 1000),
            ("\u0958" * 500, "\u0915\u093c" * 500),
            ("hydro 1", "hydro 1"),
            ("hydro  1", "hydro  1"),
            ("hydro\u00a01", "hydro\u00a01"),
            ("hydro\u20031", "hydro\u20031"),
            ("hydro \u3000 1", "hydro \u3000 1"),
            ("h\u200c1", "h\u200c1"),
            ("h\u200d\u200c1", "h\u200d\u200c1"),
            ("a" + "\u200c" * 998 + "b", "a" + "\u200c" * 998 + "b"),
            ("\u212b", "\u00c5"),  # The angstrom sign is the letter in NFC.
        ]:
            output = analyze(self.heard_by_two(written, written))
            self.assertEqual(output["reference_sensor"], form)
        self.assert_no_name(
            analyze, self.heard_by_two("\u0958" * 501, "\u0958" * 501), self.NO_NAME
        )
        # Property, on generated strings that mix letters, combining marks
        # in both orders, a letter whose lower case is two characters, and
        # spaces, joiners, controls and format characters: a text that
        # is_a_name() accepts is one sensor in its NFC and its NFD spelling,
        # the output names it in NFC everywhere, and the two spellings in one
        # object are one sensor twice. Any other text is refused, with the
        # message that fault_text() of tests/test_input_checks.py writes from
        # the Unicode category of each character. The reason is by hand: 2 s
        # against the 1 s that sound needs for 1536 m.
        rng = random.Random(5)
        parts = (
            "aE\u00e9\u0130\u00df\u03b1\u0301\u0345\u0323\u0308\u00c5\u212b"
            "   \u00a0\u2003\u3000\u200c\u200d\u200b\t\u00ad\ufe0f-_/h1aEh1"
        )
        counts = {True: 0, False: 0}
        for _ in range(400):
            text = "".join(rng.choices(parts, k=rng.randint(1, 6)))
            nfc, nfd = (unicodedata.normalize(form, text) for form in ("NFC", "NFD"))
            counts[self.is_a_name(text)] += 1
            if not self.is_a_name(text):
                message = fault_text(self.A_NAME, nfc)
                for spelling in (text, nfc, nfd):
                    data = self.heard_by_two(spelling, spelling)
                    self.assert_no_name(analyze, data, message)
                continue
            reason = (
                f"arrivals at {nfc} and zz differ by 2.000000000 s, "
                "above the largest possible 1.000000000 s"
            )
            for in_sensors, in_arrivals in ((nfd, nfc), (nfc, nfd), (text, text)):
                output = analyze(self.heard_by_two(in_sensors, in_arrivals))
                self.assert_outcome(output, "finding", reason)
                self.assertEqual(output["reference_sensor"], nfc)
                self.assertEqual(output["impossible_pairs"], [[nfc, "zz"]])
                self.assertEqual(output["reasons"][0], reason)
            if nfc != nfd:
                data = self.heard_by_two(nfc, nfc)
                data["sensors"][nfd] = [1, 1]
                with self.assertRaisesRegex(ValueError, self.ONCE):
                    analyze(data)
                data["arrivals_s"][nfd] = 1
                with self.assertRaisesRegex(ValueError, self.ONCE):
                    analyze(data)
        self.assertGreater(min(counts.values()), 100, counts)

    def test_sensor_names_as_they_are_really_written(self):
        # The names of the review that found them refused: a Persian word
        # with U+200C, a Windows path with a Persian folder, a Sinhala file
        # name with U+200D, a Japanese file name with U+3000 and a name with
        # two spaces. Each is the name of h2 of the worked example in both
        # objects, or of h1, the reference. By construction the output is
        # that of the worked example under that name: the order of the
        # sensors is that of their arrivals, which no name changes.
        good = self.case()
        usual = json.dumps(example_output(self.NAME))
        self.assertEqual(usual.count('"h1"'), 1)  # The reference sensor.
        self.assertEqual(usual.count('"h2"'), 1)  # A key of residuals_s.
        for label, name in REAL_NAMES.items():
            self.assertTrue(unicodedata.is_normalized("NFC", name), label)
            for old in ("h1", "h2"):
                wanted = json.loads(usual.replace(f'"{old}"', json.dumps(name)))
                sensors = {
                    name if n == old else n: p for n, p in good["sensors"].items()
                }
                arrivals = {
                    name if n == old else n: time
                    for n, time in good["arrivals_s"].items()
                }
                with self.subTest(label, renamed=old):
                    output = run(
                        self.NAME, **dict(good, sensors=sensors, arrivals_s=arrivals)
                    )
                    self.assertEqual(json.dumps(output), json.dumps(wanted))
                    named = [output["reference_sensor"], *output["residuals_s"]]
                    self.assertIn(name, named)

    def test_two_sensors_whose_names_have_one_look_are_refused_together(self):
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        # SKILL.md: two names that differ only in their joiners, or in how
        # many or which spaces stand at one place, look the same. Each alone
        # is a sensor. Both in one input are malformed: the helper does not
        # count two sensors and does not take the two for one. The message
        # shows both in the order of their code points, with what does not
        # show as an escape; each is written here by hand.
        alike = "differ only in spaces or joiners"
        cases = [
            ("h1", "h\u200c1", "'h1' and 'h\\u200c1'"),
            ("h\u200d1", "h\u200c1", "'h\\u200c1' and 'h\\u200d1'"),
            # A space, U+0020, sorts before the digit 1, U+0031.
            ("north 1", "north  1", "'north  1' and 'north 1'"),
            ("north\u30001", "north 1", "'north 1' and 'north\\u30001'"),
            ("north\u00a01", "north 1", "'north 1' and 'north\\xa01'"),
            # NFC joins e and its accent once the joiner between them is gone.
            ("r\u00e9ef", "re\u200c\u0301ef", "'re\\u200c\u0301ef' and 'r\u00e9ef'"),
        ]
        cases = [(a, b, f"sensor {both} {alike}") for a, b, both in cases]
        self.assertEqual(
            cases[0][2], "sensor 'h1' and 'h\\u200c1' differ only in spaces or joiners"
        )
        for a, b, message in cases:
            self.assertNotEqual(a, b)
            self.assertEqual(look_of(a), look_of(b))
            for name in (a, b):
                with self.subTest(alone=name):
                    output = analyze(self.heard_by_two(name, name))
                    self.assert_outcome(output, "finding")
                    self.assertEqual(output["impossible_pairs"], [[name, "zz"]])
            for first, second in ((a, b), (b, a)):
                data = self.heard_by_two(first, first)
                data["sensors"] = {first: [0, 0], second: [10, 0], "zz": [1536, 0]}
                data["arrivals_s"] = {second: 0, "zz": 2, first: 0}
                with self.subTest(first=first, second=second):
                    self.assert_no_name(analyze, data, message)
                    # Three sensors that can be told apart are read.
                    text = json.dumps(data).replace(json.dumps(second), '"q"')
                    apart = json.loads(text)
                    self.assertEqual(len(apart["sensors"]), 3)
                    self.assertEqual(analyze(apart)["outcome"], "finding")
            # One spelling in each object: the two are not taken for one.
            with self.subTest(sensors=a, arrivals=b):
                with self.assertRaisesRegex(ValueError, self.ONCE):
                    analyze(self.heard_by_two(a, b))
        # Names that differ in what shows are two sensors: a letter of
        # another case, and a space against none.
        for a, b in (("north 1", "North 1"), ("north 1", "north1")):
            self.assertNotEqual(look_of(a), look_of(b))
            data = self.heard_by_two(a, a)
            data["sensors"][b], data["arrivals_s"][b] = [10, 0], 0
            self.assertEqual(analyze(data)["outcome"], "finding")
        # The pair is refused in the worked example too, whichever sensors
        # carry the two names. By hand: 'h2' with a joiner sorts after 'h2'.
        good = self.case()
        for other in ("h1", "h3", "h4"):
            renamed = {"h2": "h2", other: "h\u200d2"}
            sensors = {renamed.get(n, n): p for n, p in good["sensors"].items()}
            arrivals = {renamed.get(n, n): x for n, x in good["arrivals_s"].items()}
            data = dict(good, sensors=sensors, arrivals_s=arrivals)
            message = f"sensor 'h2' and 'h\\u200d2' {alike}"
            with self.subTest(worked_example=other):
                self.assert_no_name(analyze, data, message)

    def crowded(self, count, width=2, together=()):
        """Return sensors of which every pair is impossible, but the pairs given.

        By construction: sensor k is k metres along a line and hears the
        call at 10 * k s, and sound needs 1/1536 s for a metre. The name of
        a sensor is k with leading zeros, so the names sort as the arrivals
        do. Each sensor of together hears the call when the sensor before
        it does, which makes that one pair possible.
        """
        names = [f"{k:0{width}d}" for k in range(count)]
        return {
            "sensors": {name: [k, 0] for k, name in enumerate(names)},
            "arrivals_s": {
                name: 10 * (k - (k in together)) for k, name in enumerate(names)
            },
            "sound_speed_m_s": self.SPEED,
            "sound_speed_uncertainty_m_s": 0,
            "timing_uncertainty_s": 0,
            "max_residual_s": 1,
            "max_position_shift_m": 1,
        }

    def test_reasons_name_twenty_impossible_pairs(self):
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        # SKILL.md: reasons names the first 20 impossible pairs and then
        # says in one line how many more there are, and impossible_pairs
        # holds them all. By hand: 6, 7 and 30 sensors have 15, 21 and 435
        # pairs, and 7 sensors of which the second hears the call with the
        # first have 20, since sensor 1 then trails sensor 0 by 0 s. After
        # the pairs comes the reason that no position is solved.
        nothing = "no position is solved while an arrival-time pair is impossible"
        for count, together, pairs, more in [
            (6, (), 15, None),
            (7, (1,), 20, None),
            (7, (), 21, "1 more impossible pairs are not listed here"),
            (30, (), 435, "415 more impossible pairs are not listed here"),
        ]:
            with self.subTest(count=count, together=together):
                data = self.crowded(count, together=together)
                names = list(data["sensors"])
                wanted = [
                    [a, b]
                    for a, b in itertools.combinations(names, 2)
                    if (a, b) != ("00", "01") or not together
                ]
                self.assertEqual(len(wanted), pairs)
                output = analyze(data)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["impossible_pairs"], wanted)
                # Independent calculation: the sensors a and b are b - a
                # metres and 10 * (b - a) s apart, less 10 s for a sensor
                # that hears the call with the one before it.
                listed = []
                for a, b in wanted[:20]:
                    apart = Fraction(int(b) - int(a), self.SPEED)
                    late = data["arrivals_s"][b] - data["arrivals_s"][a]
                    listed.append(
                        f"arrivals at {a} and {b} differ by {late}.000000000 s, "
                        f"above the largest possible {decimal(apart, 9)} s"
                    )
                rest = [] if more is None else [more]
                self.assertEqual(output["reasons"], listed + rest + [nothing])
                # The order of the input chooses nothing: not the pairs
                # that are named, and not their order.
                rng = random.Random(count)
                for _ in range(5):
                    sensors = list(data["sensors"].items())
                    arrivals = list(data["arrivals_s"].items())
                    rng.shuffle(sensors)
                    rng.shuffle(arrivals)
                    mixed = dict(data, sensors=dict(sensors), arrivals_s=dict(arrivals))
                    self.assertEqual(json.dumps(analyze(mixed)), json.dumps(output))

    def test_output_grows_no_faster_than_the_input(self):
        analyze = module(self.NAME)["analyze"]  # Loaded once: many inputs.
        # docs/skill-contract.md, "Cost": the bytes of the output against
        # those of the input, for n sensors and for 2n. Every pair is
        # impossible, as crowded() describes, and a name has 40 characters.
        # The list of pairs is larger than the input by its nature: n
        # sensors have n * (n - 1) / 2 pairs, in which each name is written
        # n - 1 times, against twice in the input. That is why SKILL.md
        # allows 100 sensors at most: 4950 pairs, and a name 99 times.
        # The rest of the output does not grow at all: the reasons name 20
        # pairs, the same 20 for 50 and for 100 sensors, and by hand they
        # count 1225 - 20 = 1205 and 4950 - 20 = 4930 more.
        outputs = {}
        for count in (50, 100):
            data = self.crowded(count, width=40)
            output = analyze(data)
            pairs = output.pop("impossible_pairs")
            self.assertEqual(len(pairs), count * (count - 1) // 2)
            written = [name for pair in pairs for name in pair]
            for name in data["sensors"]:
                self.assertEqual(written.count(name), count - 1)
            outputs[count] = output
        small, large = outputs[50], outputs[100]
        self.assertEqual(
            small["reasons"][20], "1205 more impossible pairs are not listed here"
        )
        self.assertEqual(
            large["reasons"][20], "4930 more impossible pairs are not listed here"
        )
        del small["reasons"][20], large["reasons"][20]
        self.assertEqual(large, small)
        # With a position, the output holds one residual for each sensor.
        # By construction: sensors on a spiral around a source at (300,
        # -200) m, with the arrival that the distance gives. The share of
        # the output in the input does not grow from 8 sensors to 16.
        share = {}
        for count in (8, 16):
            sensors = {
                f"s{k}": [
                    round(40 * k * math.cos(k), 3),
                    round(40 * k * math.sin(k), 3),
                ]
                for k in range(1, count + 1)
            }
            arrivals = {
                n: 7 + math.dist(p, (300, -200)) / self.SPEED
                for n, p in sensors.items()
            }
            data = self.case(sensors=sensors, arrivals_s=arrivals, max_residual_s=1e-9)
            output = analyze(data)
            self.assert_outcome(output, "pass")
            self.assertEqual(len(output["residuals_s"]), count - 1)
            share[count] = len(json.dumps(output, indent=2)) / len(json.dumps(data))
        self.assertLessEqual(share[16], share[8])

    def test_command_reads_the_file_strictly(self):
        # docs/skill-contract.md, "Helper": load(), which the command calls,
        # refuses a key that one object holds twice and a number that a
        # float does not hold, before a check of the helper sees either.
        # The fifth external review: a second arrival for h1 in the worked
        # example. json.loads keeps the last of the two. By hand: with 1000 s
        # last, h1 hears the call 986 s after the others, which is a
        # finding, and with 12.3125 s last the input is the worked example.
        read, analyze = (module(self.NAME)[key] for key in ("load", "analyze"))
        good = self.case()
        text = json.dumps(good)
        self.assertEqual(analyze(read(text)), example_output(self.NAME))
        twice = "an object holds one key twice"
        first, last = (
            text.replace('"h1": 12.3125', pair)
            for pair in ('"h1": 1000, "h1": 12.3125', '"h1": 12.3125, "h1": 1000')
        )
        self.assertEqual(analyze(json.loads(first))["outcome"], "pass")
        self.assertEqual(analyze(json.loads(last))["outcome"], "finding")
        for label, changed in [
            ("an arrival twice, the right one last", first),
            ("an arrival twice, the right one first", last),
            ("a sensor twice", text.replace('"h1": [', '"h1": [1, 2], "h1": [')),
            ("a setting twice", text[:-1] + ', "sound_speed_m_s": 1536}'),
            ("a limit twice", '{"max_residual_s": null, ' + text[1:]),
        ]:
            with self.subTest(label):
                self.assertNotEqual(changed, text)
                self.assertEqual(len(json.loads(changed)), len(good))
                with self.assertRaisesRegex(ValueError, f"^{twice}$"):
                    read(changed)
        # A number that a float reads as another one, at each numeric key.
        # By hand: 1e-400 is below the smallest float and is read as 0,
        # 1e400 is above the largest and is read as infinity, and a float
        # holds 17 digits at most, so the last 1 of the 20 digits is lost.
        places = {
            "a coordinate": dict(good, sensors=dict(good["sensors"], h2=["@", 1352])),
            "an arrival": dict(good, arrivals_s=dict(good["arrivals_s"], h2="@")),
            "sound_speed_m_s": dict(good, sound_speed_m_s="@"),
            "sound_speed_uncertainty_m_s": dict(good, sound_speed_uncertainty_m_s="@"),
            "timing_uncertainty_s": dict(good, timing_uncertainty_s="@"),
            "max_residual_s": dict(good, max_residual_s="@"),
            "max_position_shift_m": dict(good, max_position_shift_m="@"),
        }
        numbers = ("1e-400", "-1e-400", "1e400", "-1E+400", "12.812500000000000001")
        self.assertEqual(float(numbers[-1]), 12.8125)
        for place, data in places.items():
            for number in numbers:
                with self.subTest(place=place, number=number):
                    changed = json.dumps(data).replace('"@"', number)
                    self.assertEqual(changed.count(number), 1)
                    message = f"^a float does not hold the number {re.escape(number)}:"
                    with self.assertRaisesRegex(ValueError, message):
                        read(changed)
            # The same place holds a number of 15 digits as it is written.
            kept = json.dumps(data).replace('"@"', "12.8125000000001")
            self.assertEqual(read(kept), json.loads(kept))

    def test_at_most_a_hundred_sensors(self):
        # By construction: 100 sensors on a spiral around a source at
        # (300, -200) m, each with the arrival that its distance gives, as a
        # float. Independent calculation: assert_agrees(). One sensor more is
        # malformed input, whatever its numbers are.
        rng = random.Random(100)
        sensors = {
            f"s{k}": [
                round(40 * k * math.cos(k) + rng.uniform(-5, 5), 3),
                round(40 * k * math.sin(k) + rng.uniform(-5, 5), 3),
            ]
            for k in range(1, 101)
        }
        arrivals = {
            n: 7 + math.dist(p, (300, -200)) / self.SPEED for n, p in sensors.items()
        }
        data = self.case(sensors=sensors, arrivals_s=arrivals, max_residual_s=1e-9)
        output = self.assert_agrees(data)
        self.assert_outcome(output, "pass")
        self.assertEqual(len(output["residuals_s"]), 99)
        for got, wanted in zip(output["position_m"], (300, -200)):
            self.assertAlmostEqual(got, wanted, places=6)
        data["sensors"]["s101"], data["arrivals_s"]["s101"] = [1, 2], 7
        with self.assertRaisesRegex(
            ValueError, "^sensors and arrivals_s must each be an object of 1 to 100 "
        ):
            run(self.NAME, **data)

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

    def test_numbers_at_the_ends_of_their_ranges(self):
        # Independent calculation: assert_agrees(), which solves the position
        # and every variant in fractions and takes the roots in decimals of
        # 150 digits. Each case is the worked example with one number at an
        # end of its range, as SKILL.md states it.
        corners = {
            "h1": [1e8, 1e8],
            "h2": [-1e8, 1e8],
            "h3": [-1e8, -1e8],
            "h4": [1e8, 0],
        }
        small = {
            "h1": [0, 0],
            "h2": [1e-6, 0],
            "h3": [-0.0, 1e-6],
            "h4": [-1e-6, -1e-6],
        }
        below = math.nextafter(1e5, 0)
        for label, changes in [
            ("the largest coordinates", {"sensors": corners}),
            ("the smallest coordinates", {"sensors": small}),
            (
                "the lowest sound speed",
                {"sound_speed_m_s": 1, "sound_speed_uncertainty_m_s": 0},
            ),
            # At 100000 m/s the arrivals are possible with 1 s of slack.
            (
                "the highest sound speed",
                {"sound_speed_m_s": 100000, "timing_uncertainty_s": 1},
            ),
            (
                "the highest sound speed as a float",
                {"sound_speed_m_s": 1e5, "timing_uncertainty_s": 1},
            ),
            ("no uncertainty of the sound speed", {"sound_speed_uncertainty_m_s": 0}),
            (
                "the smallest uncertainty of the sound speed",
                {"sound_speed_uncertainty_m_s": 1e-6},
            ),
            (
                "an uncertainty just below the highest sound speed",
                {"sound_speed_m_s": 1e5, "sound_speed_uncertainty_m_s": below},
            ),
            ("no timing uncertainty", {"timing_uncertainty_s": 0}),
            ("a timing uncertainty of minus zero", {"timing_uncertainty_s": -0.0}),
            ("the smallest timing uncertainty", {"timing_uncertainty_s": 1e-12}),
            ("the largest timing uncertainty", {"timing_uncertainty_s": 1e10}),
            ("a residual limit of 0", {"max_residual_s": 0}),
            ("the smallest residual limit", {"max_residual_s": 1e-12}),
            ("the largest residual limit", {"max_residual_s": 1e10}),
            ("a shift limit of 0", {"max_position_shift_m": 0}),
            ("the smallest shift limit", {"max_position_shift_m": 1e-6}),
            ("the largest shift limit", {"max_position_shift_m": 1e8}),
            (
                "the largest shift limit as a whole number",
                {"max_position_shift_m": 10**8},
            ),
        ]:
            with self.subTest(label):
                data = self.case(**changes)
                if "sensors" in changes:
                    source = [v * 0.3 for v in changes["sensors"]["h1"]]
                    data["arrivals_s"] = {
                        n: math.dist(p, source) / self.SPEED
                        for n, p in changes["sensors"].items()
                    }
                self.assert_agrees(data)
        # The arrivals that are farthest apart, 1e10 s before and after 0,
        # and the one nearest to 0. A timing uncertainty of 1e10 s leaves
        # every pair possible.
        data = self.case(timing_uncertainty_s=1e10)
        data["arrivals_s"].update(h1=-1e10, h2=1e10, h3=10**10, h4=-1e-12)
        self.assert_agrees(data)
        data["arrivals_s"].update(h1=1e-12, h2=-0.0, h3=0)
        self.assert_agrees(data)

    def test_numbers_outside_their_ranges(self):
        # The first number outside each range: the next float, the next whole
        # number, and sizes that no deployment has. The message names the
        # key, the sensor where there is one, and the range.
        def above(x):
            return math.nextafter(x, math.inf)

        def below(x):
            return math.nextafter(x, 0)

        metres = "0, or from 1e-6 to 1e8"
        seconds = "0, or from 1e-12 to 1e10"
        coordinate = f"a coordinate of h2 must be a number, {metres} in size"
        arrival = f"the arrival at h2 must be a number, {seconds} in size"
        speed = "sound_speed_m_s must be a number, from 1 to 100000"
        speed_error = (
            "sound_speed_uncertainty_m_s must be a number, 0, or from 1e-6 to 100000"
        )
        time_error = f"timing_uncertainty_s must be a number, {seconds}"
        residual = f"max_residual_s must be a number, {seconds}"
        shift = f"max_position_shift_m must be a number, {metres}"
        good = self.case()
        cases = []
        for x in (above(1e8), -above(1e8), 10**8 + 1, 2e53, 1e308):
            cases.append((coordinate, {"sensors": dict(good["sensors"], h2=[20, x])}))
        for x in (below(1e-6), -below(1e-6), 1e-7, 1e-300, 5e-324):
            cases.append((coordinate, {"sensors": dict(good["sensors"], h2=[x, 1352])}))
        for x in (above(1e10), -above(1e10), 10**10 + 1, -1e308):
            cases.append((arrival, {"arrivals_s": dict(good["arrivals_s"], h2=x)}))
        for x in (below(1e-12), -below(1e-12), 1e-200, -5e-324):
            cases.append((arrival, {"arrivals_s": dict(good["arrivals_s"], h2=x)}))
        for x in (below(1), 0, 5e-324, -1536, above(1e5), 100001, 1e308):
            cases.append((speed, {"sound_speed_m_s": x}))
        for x in (-5e-324, -8, 5e-324, below(1e-6), above(1e5), 1e308):
            cases.append((speed_error, {"sound_speed_uncertainty_m_s": x}))
        for x in (
            -5e-324,
            -0.001,
            5e-324,
            below(1e-12),
            above(1e10),
            10**10 + 1,
            1e308,
        ):
            cases.append((time_error, {"timing_uncertainty_s": x}))
            cases.append((residual, {"max_residual_s": x}))
        for x in (-5e-324, -10, 5e-324, below(1e-6), above(1e8), 10**8 + 1, 1e308):
            cases.append((shift, {"max_position_shift_m": x}))
        for message, changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, f"^{re.escape(message)}$"):
                    run(self.NAME, **dict(good, **changes))
        # An uncertainty inside its range still has to be below the speed.
        message = "^sound_speed_uncertainty_m_s must be below sound_speed_m_s$"
        for speed, error in ((1536, 1536), (1, 1), (1e5, 1e5), (10, 1000)):
            with self.subTest(speed=speed, error=error):
                changes = {
                    "sound_speed_m_s": speed,
                    "sound_speed_uncertainty_m_s": error,
                }
                with self.assertRaisesRegex(ValueError, message):
                    run(self.NAME, **dict(good, **changes))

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
