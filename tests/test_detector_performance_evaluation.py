"""Tests for the detector-performance-evaluation skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import itertools
import json
import math
import random
import tempfile
import unicodedata
from collections import Counter
from fractions import Fraction
from pathlib import Path

from test_input_checks import (
    EVENT_KEYS,
    REAL_NAMES,
    REQUIRED_EVENT_KEYS,
    InputCheckTests,
    command,
    example_input,
    example_output,
    fault_text,
    first_fault,
    load,
    look_of,
    run,
)


def normal_quantile(p):
    """Return the standard normal quantile by bisection on math.erf.

    The helper takes it from statistics.NormalDist, which uses another method.
    """
    low, high = 0.0, 10.0
    for _ in range(200):
        middle = (low + high) / 2
        if (1 + math.erf(middle / math.sqrt(2))) / 2 < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def two_sided_quantile(level):
    """Return z with the share 1 - level of a standard normal outside -z to z.

    By bisection on math.erfc: the share outside -z to z is erfc(z / sqrt(2)).
    It serves a level so near 1 that (1 + level) / 2 is the float 1.0, which
    normal_quantile cannot tell from 1. The share is taken from the level as
    it is written.
    """
    outside = float(1 - Fraction(str(level)))
    low, high = 0.0, 40.0
    for _ in range(200):
        middle = (low + high) / 2
        if math.erfc(middle / math.sqrt(2)) > outside:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def wilson_limits(hits, n, level):
    """Return the Wilson limits as the roots of a quadratic, without the helper.

    The interval holds every proportion p that the test of NIST section 7.2.4
    does not reject: (hits / n - p)^2 <= z^2 * p * (1 - p) / n. Its limits are
    the roots of (n + z^2) * p^2 - (2 * hits + z^2) * p + hits^2 / n = 0. The
    helper uses the closed form of NIST section 7.2.4.1 instead. Both round
    to six decimals.
    """
    z = normal_quantile((1 + level) / 2)
    a, b, c = n + z * z, -(2 * hits + z * z), hits * hits / n
    root = math.sqrt(b * b - 4 * a * c)
    return [round((-b - root) / (2 * a), 6), round((-b + root) / (2 * a), 6)]


def is_name(text):
    """Say whether text is a name, by a second writing of the rule of SKILL.md.

    The helper asks str.isprintable and holds fixed lists of the spaces and
    the joiners. first_fault() of tests/test_input_checks.py goes by the
    Unicode category of each character instead: a letter, a mark, a number, a
    punctuation mark or a symbol (L, M, N, P, S) that Unicode draws is part
    of a name, and a space (Zs) or a joiner (U+200C, U+200D) is one anywhere
    but at an end. The 1000 characters are counted in normal form C, the form
    the helper reads.
    """
    text = unicodedata.normalize("NFC", text)
    return 0 < len(text) <= 1000 and first_fault(text) is None


def name_error(what, text):
    """Return the error that SKILL.md states for a text that is no name."""
    text = unicodedata.normalize("NFC", text) if isinstance(text, str) else ""
    if not 0 < len(text) <= 1000:
        return f"{what} must be text of 1 to 1000 characters"
    return fault_text(what, text)


class DetectorPerformanceEvaluationTests(InputCheckTests):
    """Event-level precision and recall of a detector against reference events."""

    NAME = "detector-performance-evaluation"
    OUTPUT_KEYS = "outcome reasons labels pooled recordings".split()
    COUNT_KEYS = "true_positives false_positives false_negatives".split()
    RESULT_KEYS = COUNT_KEYS + (
        "precision recall f1 precision_interval recall_interval average_precision"
    ).split()
    IOU = {"method": "iou", "threshold": 0.5}
    NOT_TEXT = "must be text of 1 to 1000 characters"
    AT_AN_END = "is no part of a name at an end of it"
    ALIKE = "differ only in spaces or joiners"

    @staticmethod
    def event(start, end, label="song", score=None, recording="a.wav"):
        """Return an event. With a score it is a detection."""
        event = {"recording": recording, "start_s": start, "end_s": end, "label": label}
        if score is not None:
            event["score"] = score
        return event

    def case(self, **changes):
        """Return the input of the worked example: four reference events."""
        event = self.event
        data = {
            "reference": [
                event(1.0, 2.0, "song", recording="pond-01.wav"),
                event(7.0, 8.0, "call", recording="pond-01.wav"),
                event(2.0, 3.0, "song", recording="pond-02.wav"),
                event(6.0, 7.0, "call", recording="pond-02.wav"),
            ],
            "detections": [
                event(1.2, 2.2, "song", 0.9, "pond-01.wav"),
                event(7.1, 8.1, "song", 0.8, "pond-01.wav"),
                event(7.0, 8.0, "call", 0.7, "pond-01.wav"),
                event(1.9, 3.1, "song", 0.6, "pond-02.wav"),
                event(6.2, 7.0, "call", 0.3, "pond-02.wav"),
            ],
            "match": {"method": "iou", "threshold": 0.5},
            "score_threshold": 0.5,
            "confidence_level": 0.95,
            "minimum_precision": 0.6,
            "minimum_recall": 0.6,
        }
        data.update(changes)
        return data

    def evaluate(self, reference, detections, **changes):
        """Run the helper with IoU 0.5, score threshold 0.5 and level 0.95."""
        data = {
            "reference": reference,
            "detections": detections,
            "match": self.IOU,
            "score_threshold": 0.5,
            "confidence_level": 0.95,
        }
        data.update(changes)
        output = run(self.NAME, **data)
        self.assert_form(output)
        for result in [output["pooled"], *output["labels"].values()]:
            self.assertEqual(list(result), self.RESULT_KEYS)
        for result in output["recordings"].values():
            self.assertEqual(list(result), self.COUNT_KEYS)
        return output

    def counts(self, result):
        """Return true positives, false positives and false negatives."""
        return [result[key] for key in self.COUNT_KEYS]

    def tally(self, hits, false, missed, **changes):
        """Run the helper on events that give the three counts for one label.

        Each reference event has its own second. A hit is a detection on the
        second of a reference event, and a false detection is far from all.
        """
        reference = [self.event(10 * i, 10 * i + 1) for i in range(hits + missed)]
        detections = [self.event(10 * i, 10 * i + 1, score=0.9) for i in range(hits)]
        detections += [
            self.event(10 * i + 5, 10 * i + 6, score=0.9) for i in range(false)
        ]
        return self.evaluate(reference, detections, **changes)

    def result(self, *values):
        return dict(zip(self.RESULT_KEYS, values))

    def assert_same(self, got, want, path="output"):
        """Compare two outputs in full: the keys in their order and every value.

        Floats are compared to twelve places, the rest exactly.
        """
        if isinstance(want, dict):
            self.assertEqual(list(got), list(want), path)
            for key in want:
                self.assert_same(got[key], want[key], f"{path}.{key}")
        elif isinstance(want, list):
            self.assertEqual(len(got), len(want), path)
            for n, (a, b) in enumerate(zip(got, want)):
                self.assert_same(a, b, f"{path}[{n}]")
        elif isinstance(want, float):
            self.assertIsInstance(got, float, path)
            self.assertAlmostEqual(got, want, places=12, msg=path)
        else:
            self.assertEqual(got, want, path)

    def test_worked_example(self):
        # By hand, with IoU = shared time / time covered by either event.
        # Matching, highest score first, within one recording and label:
        # 0.9 song 1.2-2.2 against song 1.0-2.0: 0.8 / 1.2 = 2/3, a match.
        # 0.8 song 7.1-8.1 in pond-01: the only event there is a call, and the
        #     song 1.0-2.0 shares no time with it: false.
        # 0.7 call 7.0-8.0 against call 7.0-8.0: IoU 1, a match.
        # 0.6 song 1.9-3.1 against song 2.0-3.0: 1.0 / 1.2 = 5/6, a match.
        # 0.3 call 6.2-7.0 against call 6.0-7.0: 0.8 / 1.0, a match, but the
        #     score is below the threshold 0.5.
        # At the threshold:
        # song: 2 true, 1 false, 0 missed: precision 2/3, recall 2/2,
        #     F1 = 2 * 2 / (2 * 2 + 1 + 0) = 4/5.
        # call: 1 true, 0 false, 1 missed: precision 1/1, recall 1/2,
        #     F1 = 2 / (2 + 0 + 1) = 2/3. Recall 0.5 is below the minimum 0.6.
        # pooled: 3 true, 1 false, 1 missed: precision 3/4, recall 3/4,
        #     F1 = 6 / (6 + 1 + 1) = 3/4.
        # pond-01: both events found and one false song. pond-02: the song
        #     found, the call missed.
        # Average precision, a step for each score, recall gain * precision:
        # song, 2 events: 0.9 true 1/2 * 1/1, 0.8 false, 0.6 true 1/2 * 2/3:
        #     1/2 + 1/3 = 5/6.
        # call, 2 events: 0.7 true 1/2 * 1/1, 0.3 true 1/2 * 2/2: 1.
        # pooled, 4 events: 0.9 true 1/4 * 1/1, 0.8 false, 0.7 true 1/4 * 2/3,
        #     0.6 true 1/4 * 3/4, 0.3 true 1/4 * 4/5:
        #     1/4 + 1/6 + 3/16 + 1/5 = (60 + 40 + 45 + 48) / 240 = 193/240.
        # The Wilson limits are an independent calculation: wilson_limits.
        data = example_input(self.NAME)
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")

        def limits(hits, n):
            return wilson_limits(hits, n, 0.95)

        want = {
            "outcome": "finding",
            "reasons": [
                'label "call": recall 0.500000 is below minimum_recall 0.600000'
            ],
            "labels": {
                "call": self.result(
                    1, 0, 1, 1.0, 0.5, 2 / 3, limits(1, 1), limits(1, 2), 1.0
                ),
                "song": self.result(
                    2, 1, 0, 2 / 3, 1.0, 0.8, limits(2, 3), limits(2, 2), 5 / 6
                ),
            },
            "pooled": self.result(
                3, 1, 1, 0.75, 0.75, 0.75, limits(3, 4), limits(3, 4), 193 / 240
            ),
            "recordings": {
                "pond-01.wav": dict(zip(self.COUNT_KEYS, (2, 1, 0))),
                "pond-02.wav": dict(zip(self.COUNT_KEYS, (1, 0, 1))),
            },
        }
        self.assert_same(output, want)
        # The fractions and the rounded limits are met to the last digit.
        self.assertEqual(output, want)
        # The limits, to check the copy made here: 1 of 1 gives
        # 1 / (1 + z^2) with z = 1.959964, which is 0.206549, to 1.
        self.assertEqual(limits(1, 1), [0.206549, 1.0])
        # The committed output was written from the same derivation.
        self.assertEqual(example_output(self.NAME), want)

    def test_wilson_limits_by_hand(self):
        # By hand from the quadratic at wilson_limits. With every one of n
        # found it is (n + z^2) p^2 - (2 n + z^2) p + n = 0, with the roots
        # n / (n + z^2) and 1. With none of n found it is
        # (n + z^2) p^2 - z^2 p = 0, with the roots 0 and z^2 / (n + z^2).
        z = normal_quantile(0.975)
        # Published value: z is -1.645 for a one-sided 95 % limit in NIST
        # section 7.2.4.1, which is the two-sided 90 % quantile.
        self.assertEqual(round(normal_quantile(0.95), 3), 1.645)
        for n in (1, 2, 7, 40):
            with self.subTest(n=n):
                found = self.tally(n, 0, 0)["pooled"]
                missed = self.tally(0, n, n)["pooled"]
                for key in ("precision_interval", "recall_interval"):
                    self.assertEqual(found[key], [round(n / (n + z * z), 6), 1.0])
                    self.assertEqual(
                        missed[key], [0.0, round(z * z / (n + z * z), 6)]
                    )
                    # Rounding a limit just below 0 must not leave -0.0, which
                    # is equal to 0.0 and is printed with its sign.
                    self.assertEqual(math.copysign(1, missed[key][0]), 1)

    def test_confidence_level_next_to_one_or_to_zero(self):
        # The level 0.9999999999999999 is below 1, so it is allowed, and
        # (1 + level) / 2 is the float 1.0. Independent calculation: z from
        # two_sided_quantile, which works on 1 - level, then the roots by hand
        # as in test_wilson_limits_by_hand: n / (n + z^2) and 1 with every one
        # of n found, 0 and z^2 / (n + z^2) with none.
        # At the level 0.999999999999 the float (1 + level) / 2 has lost the
        # last digits of the level, and a limit taken from it is wrong in the
        # sixth decimal for a sample of 8 or of 30.
        for level in (0.9999999999999999, 0.999999999999, 0.99999):
            z = two_sided_quantile(level)
            for n in (1, 8, 30, 40):
                with self.subTest(level=level, n=n):
                    found = self.tally(n, 0, 0, confidence_level=level)["pooled"]
                    missed = self.tally(0, n, n, confidence_level=level)["pooled"]
                    for key in ("precision_interval", "recall_interval"):
                        self.assertEqual(found[key], [round(n / (n + z * z), 6), 1.0])
                        self.assertEqual(
                            missed[key], [0.0, round(z * z / (n + z * z), 6)]
                        )
        # two_sided_quantile is itself checked against normal_quantile, the
        # bisection on math.erf, at the levels where both work.
        for level in (0.8, 0.9, 0.95, 0.99, 0.99999):
            with self.subTest(level=level):
                self.assertAlmostEqual(
                    two_sided_quantile(level),
                    normal_quantile((1 + level) / 2),
                    delta=1e-9,
                )
        # By hand: for a level of 1e-300 the quantile is below 1e-299, so both
        # limits are the proportion itself at six decimals: 4/5 and 4/6.
        output = self.tally(4, 1, 2, confidence_level=1e-300)["pooled"]
        self.assertEqual(output["precision_interval"], [0.8, 0.8])
        self.assertEqual(output["recall_interval"], [0.666667, 0.666667])

    def test_published_wilson_example(self):
        # Published example: NIST/SEMATECH e-Handbook, section 7.2.4.1, gives
        # the one-sided 95 % lower limit 0.09577 for a proportion of 0.13 in
        # a sample of 200. A one-sided 95 % limit is the limit of a two-sided
        # 90 % interval. Here 26 of 200 detections are true, so the precision
        # is 0.13.
        output = self.tally(26, 174, 0, confidence_level=0.9)
        self.assertEqual(self.counts(output["pooled"]), [26, 174, 0])
        self.assertEqual(output["pooled"]["precision"], 0.13)
        self.assertEqual(round(output["pooled"]["precision_interval"][0], 5), 0.09577)

    def test_wilson_limits_solve_the_test_equation(self):
        # Independent calculation and property: at each limit p the test
        # statistic of NIST section 7.2.4 equals the quantile, so
        # n * (hits / n - p)^2 = z^2 * p * (1 - p), and the observed
        # proportion lies between the limits.
        rng = random.Random(7)
        for number in range(40):
            hits, false, missed = (rng.randint(0, 12) for _ in range(3))
            level = rng.choice([0.8, 0.9, 0.95, 0.99])
            z = normal_quantile((1 + level) / 2)
            output = self.tally(hits, false, missed, confidence_level=level)
            for key, n in [("precision", hits + false), ("recall", hits + missed)]:
                interval = output["pooled"][f"{key}_interval"]
                with self.subTest(number, key=key, hits=hits, n=n, level=level):
                    if n == 0:
                        self.assertIsNone(interval)
                        self.assertIsNone(output["pooled"][key])
                        continue
                    self.assertEqual(output["pooled"][key], hits / n)
                    self.assertEqual(interval, wilson_limits(hits, n, level))
                    low, high = interval
                    self.assertTrue(0 <= low <= hits / n <= high <= 1, interval)
                    # The limits are rounded to six decimals, and n is at
                    # most 24, so the two sides differ by less than 0.0001.
                    for p in interval:
                        self.assertAlmostEqual(
                            n * (hits / n - p) ** 2, z * z * p * (1 - p), delta=1e-4
                        )

    def test_iou_matching(self):
        event = self.event
        # By hand, in the comment above each group of rows: the IoU of the pair
        # against the threshold. A match is 1 true, anything else 1 false and
        # 1 missed.
        for label, reference, detection, threshold, want in [
            # The events share 1 s of the 2 s they cover, IoU 1/2.
            ("at the threshold", (0.5, 1.5), (0.5, 2.5), 0.5, [1, 0, 0]),
            ("below the threshold", (0.5, 1.5), (0.5, 2.5), 0.51, [0, 1, 1]),
            # They share 1 s of 1.5 s, IoU 2/3.
            ("above the threshold", (0.5, 1.5), (0, 1.5), 0.66, [1, 0, 0]),
            ("below a higher threshold", (0.5, 1.5), (0, 1.5), 0.67, [0, 1, 1]),
            # They share 0.1 s of the 0.2 s they cover. In binary floating
            # point (0.3 - 0.2) / (0.3 - 0.1) is just below 1/2. The helper
            # reads the numbers as the decimal fractions they were written as.
            ("at the threshold in decimals", (0.2, 0.3), (0.1, 0.3), 0.5, [1, 0, 0]),
            # The same bounds give IoU 1.
            ("the same bounds", (0.5, 1.5), (0.5, 1.5), 1, [1, 0, 0]),
            # They share 0.9 s of the 1 s they cover, IoU 9/10.
            ("nearly the same bounds", (0.5, 1.5), (0.5, 1.4), 1, [0, 1, 1]),
            # Events that only touch share no time.
            ("touching", (0.5, 1.5), (1.5, 2.5), 0.01, [0, 1, 1]),
            ("touching, detection first", (1.5, 2.5), (0.5, 1.5), 0.01, [0, 1, 1]),
            # The reference event starts 0.5 s before the detection, and they
            # share 1.5 s of the 2 s they cover, IoU 3/4.
            ("reference starts first", (0.5, 2.5), (1.0, 2.5), 0.75, [1, 0, 0]),
            ("reference starts first, below", (0.5, 2.5), (1.0, 2.5), 0.76, [0, 1, 1]),
            # A long reference event that starts 90 s before a short detection
            # at its end: they share 10 s of 100 s, IoU 1/10.
            ("reference starts long before", (0, 100), (90, 100), 0.1, [1, 0, 0]),
            # A long detection around a short reference event: 1 s of 100 s.
            ("detection starts long before", (99, 100), (0, 100), 0.01, [1, 0, 0]),
        ]:
            with self.subTest(label):
                output = self.evaluate(
                    [event(*reference)],
                    [event(*detection, score=0.9)],
                    match={"method": "iou", "threshold": threshold},
                )
                self.assertEqual(self.counts(output["pooled"]), want)
        self.assertLess((0.3 - 0.2) / (0.3 - 0.1), 0.5)

    def test_onset_offset_matching(self):
        event = self.event

        def rule(onset, offset):
            return {
                "method": "onset_offset",
                "onset_tolerance_s": onset,
                "offset_tolerance_s": offset,
            }

        # By hand, against the reference event 1.0-2.0. Each row says by how
        # much the onset and the offset of the detection differ from it. A
        # detection matches, 1 true, when both are within the tolerances,
        # whether it is early or late. Otherwise it is 1 false and the event
        # 1 missed.
        for label, detection, match, want in [
            # Onset 0.1 s late, offset 0.4 s late.
            ("inside both tolerances", (1.1, 2.4), rule(0.2, 0.5), [1, 0, 0]),
            # Onset 0.3 s early, then 0.3 s late; the offset is the same.
            ("onset too early", (0.7, 2.0), rule(0.2, 0.5), [0, 1, 1]),
            ("onset too late", (1.3, 2.0), rule(0.2, 0.5), [0, 1, 1]),
            # Offset 0.6 s late, then 0.6 s early; the onset is the same.
            ("offset too late", (1.0, 2.6), rule(0.2, 0.5), [0, 1, 1]),
            ("offset too early", (1.0, 1.4), rule(0.2, 0.5), [0, 1, 1]),
            # Onset 0.2 s early and 0.2 s late, which is the tolerance, then
            # 0.21 s early and late.
            ("onset early by the tolerance", (0.8, 2.0), rule(0.2, 0), [1, 0, 0]),
            ("onset late by the tolerance", (1.2, 2.0), rule(0.2, 0), [1, 0, 0]),
            ("onset early past the tolerance", (0.79, 2.0), rule(0.2, 0), [0, 1, 1]),
            ("onset late past the tolerance", (1.21, 2.0), rule(0.2, 0), [0, 1, 1]),
            # Offset 0.5 s early and 0.5 s late, which is the tolerance, then
            # 0.51 s early and late.
            ("offset early by the tolerance", (1.0, 1.5), rule(0, 0.5), [1, 0, 0]),
            ("offset late by the tolerance", (1.0, 2.5), rule(0, 0.5), [1, 0, 0]),
            ("offset early past the tolerance", (1.0, 1.49), rule(0, 0.5), [0, 1, 1]),
            ("offset late past the tolerance", (1.0, 2.51), rule(0, 0.5), [0, 1, 1]),
            # Both the same, then the offset 0.001 s late.
            ("no tolerance, same bounds", (1.0, 2.0), rule(0, 0), [1, 0, 0]),
            ("no tolerance, other end", (1.0, 2.001), rule(0, 0), [0, 1, 1]),
        ]:
            with self.subTest(label):
                output = self.evaluate(
                    [event(1.0, 2.0)], [event(*detection, score=0.9)], match=match
                )
                self.assertEqual(self.counts(output["pooled"]), want)
        # In binary floating point 0.8 - 0.6 is above 0.2. The helper reads
        # decimal fractions, so by hand these onsets differ by the tolerance
        # and the detection matches.
        self.assertGreater(0.8 - 0.6, 0.2)
        output = self.evaluate(
            [event(0.6, 2.0)], [event(0.8, 2.0, score=0.9)], match=rule(0.2, 0)
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # The rule asks for no shared time: a short event next to its
        # reference event matches when both ends are within the tolerances.
        # By hand: both ends are 0.1 s apart, which is the tolerance.
        output = self.evaluate(
            [event(1.0, 1.1)], [event(1.1, 1.2, score=0.9)], match=rule(0.1, 0.1)
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])

    def test_a_reference_event_is_matched_at_most_once(self):
        event = self.event
        # By hand: two detections lie on one reference event. The one with the
        # higher score takes it, whichever comes first in the input. The
        # threshold 0.5 is between the scores, so the counts show which one it
        # was: 1 true if the score 0.9 took the event, and 1 false and 1 missed
        # if the score 0.4 did.
        on_event = [event(1.0, 2.0, score=0.9), event(1.1, 2.0, score=0.4)]
        for detections in (on_event, on_event[::-1]):
            output = self.evaluate([event(1.0, 2.0)], detections)
            self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # By hand: with the scores swapped the detection 1.1-2.0 takes the
        # event, and at the threshold 0.5 it is the only one counted: 1 true.
        # At a threshold of 0.3 the detection 1.0-2.0 is counted too. Its event
        # is taken, so it is a false positive.
        on_event = [event(1.0, 2.0, score=0.4), event(1.1, 2.0, score=0.9)]
        for detections in (on_event, on_event[::-1]):
            output = self.evaluate([event(1.0, 2.0)], detections)
            self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
            output = self.evaluate([event(1.0, 2.0)], detections, score_threshold=0.3)
            self.assertEqual(self.counts(output["pooled"]), [1, 1, 0])

    def test_events_of_any_length_and_order_are_found(self):
        event = self.event
        match = {"method": "iou", "threshold": 0.1}
        # By hand: a reference event of 100 s among short ones, listed first,
        # in the middle and last, and the short ones before and after it in
        # time. The detection 90-100 shares 10 s of 100 s with the long event,
        # IoU 1/10, and no time with the short ones at 150-151, 200-201 and
        # 300-301: 1 true, 3 missed. The helper looks for events near a
        # detection by their start, and the long event starts 90 s before it.
        short = [event(150, 151), event(200, 201), event(300, 301)]
        for place in range(4):
            with self.subTest(place=place):
                reference = short[:place] + [event(0, 100)] + short[place:]
                output = self.evaluate(
                    reference, [event(90, 100, score=0.9)], match=match
                )
                self.assertEqual(self.counts(output["pooled"]), [1, 0, 3])
        # The long event belongs to another label or another recording: the
        # detection then shares time with no event of its own. By hand:
        # 1 false, and the four reference events are missed.
        for other in ({"label": "call"}, {"recording": "b.wav"}):
            with self.subTest(other=other):
                reference = short + [event(0, 100, **other)]
                output = self.evaluate(
                    reference, [event(90, 100, score=0.9)], match=match
                )
                self.assertEqual(self.counts(output["pooled"]), [0, 1, 4])
        # By hand, under the onset and offset rule with 1 s for both: reference
        # events listed out of time order, and a detection for each, half a
        # second late. Every detection finds its event: 4 true.
        rule = {
            "method": "onset_offset",
            "onset_tolerance_s": 1,
            "offset_tolerance_s": 1,
        }
        starts = [300, 10, 200, 50]
        reference = [event(start, start + 2) for start in starts]
        detections = [
            event(start + 0.5, start + 2.5, score=0.9) for start in sorted(starts)
        ]
        output = self.evaluate(reference, detections, match=rule)
        self.assertEqual(self.counts(output["pooled"]), [4, 0, 0])

    def test_the_largest_overlap_is_taken(self):
        event = self.event
        match = {"method": "iou", "threshold": 0.2}
        reference = [event(0, 2), event(2, 4)]
        # By hand: the detection 1-4 has IoU 1/4 with the event 0-2 and 2/3
        # with the event 2-4, and takes the second. The detection 2-4 then
        # finds its event taken and shares no time with the other: 1 true,
        # 1 false, 1 missed. Taking the first event that fits would give 2
        # true.
        detections = [event(1, 4, score=0.9), event(2, 4, score=0.8)]
        output = self.evaluate(reference, detections, match=match)
        self.assertEqual(self.counts(output["pooled"]), [1, 1, 1])
        # By hand: the detection 1-3 has IoU 1/3 with both events and takes
        # the one that starts earlier, 0-2, wherever it is listed. The
        # detection 0-2 then finds its event taken and shares no time with
        # the other: 1 true, 1 false, 1 missed. Taking the event that is
        # listed first would give 2 true with the event 2-4 listed first.
        detections = [event(1, 3, score=0.9), event(0, 2, score=0.8)]
        for listed in (reference, reference[::-1]):
            with self.subTest("equal overlaps, starts differ", listed=listed):
                output = self.evaluate(listed, detections, match=match)
                self.assertEqual(self.counts(output["pooled"]), [1, 1, 1])
        # By hand: the events 0-2 and 0-8 start together. The detection 0-4
        # has IoU 2/4 with the first and 4/8 with the second, 1/2 both, and
        # takes the one that ends earlier, 0-2. A second detection on 0-8
        # then finds that event free: 2 true. A second detection on 0-2
        # finds its event taken and has IoU 2/8 with the other, below the
        # threshold of 0.3: 1 true, 1 false, 1 missed.
        match = {"method": "iou", "threshold": 0.3}
        reference = [event(0, 2), event(0, 8)]
        first = event(0, 4, score=0.9)
        for second, want in [(event(0, 8), [2, 0, 0]), (event(0, 2), [1, 1, 1])]:
            for listed in (reference, reference[::-1]):
                with self.subTest("equal overlaps and starts", second=second):
                    detections = [first, dict(second, score=0.8)]
                    output = self.evaluate(listed, detections, match=match)
                    self.assertEqual(self.counts(output["pooled"]), want)

    def test_equal_scores_are_taken_by_start_and_then_by_end(self):
        event = self.event
        match = {"method": "iou", "threshold": 0.2}
        reference = [event(0, 2), event(2, 4)]

        def pooled(*detections):
            output = self.evaluate(reference, list(detections), match=match)
            return self.counts(output["pooled"])

        # By hand: the wide detection 0.5-3 has IoU 1.5 / 3 = 1/2 with the
        # event 0-2 and 1 / 3.5 = 2/7 with the event 2-4. The narrow one
        # fits the event 0-2 alone. With one score the narrow one goes first,
        # because it starts earlier: it takes the event 0-2 and the wide one
        # takes the event 2-4, 2 true, in either order of the input. Taking
        # them in input order gives 1 true with the wide one listed first.
        wide, narrow = event(0.5, 3, score=0.7), event(0, 2, score=0.7)
        self.assertEqual(pooled(wide, narrow), [2, 0, 0])
        self.assertEqual(pooled(narrow, wide), [2, 0, 0])
        # By hand: a wide detection from -0.5 to 3 starts before the narrow
        # one and goes first. Its IoU is 2 / 3.5 = 4/7 with the event 0-2 and
        # 1 / 4.5 = 2/9 with the event 2-4, so it takes the event 0-2. The
        # narrow one finds that event taken and shares no time with the
        # other: 1 true, 1 false, 1 missed, in either order.
        early = event(-0.5, 3, score=0.7)
        self.assertEqual(pooled(early, narrow), [1, 1, 1])
        self.assertEqual(pooled(narrow, early), [1, 1, 1])
        # By hand: two detections start at 0 with one score, and the one that
        # ends earlier goes first. The detection 0-2 takes the event 0-2, and
        # the detection 0-5 takes the event 2-4 with IoU 2/5: 2 true. With
        # the long one first it would have IoU 2/5 with both events, take the
        # event 0-2, and leave the short one without an event.
        long = event(0, 5, score=0.7)
        self.assertEqual(pooled(long, narrow), [2, 0, 0])
        self.assertEqual(pooled(narrow, long), [2, 0, 0])
        # A higher score goes first wherever it is in the input. By hand: the
        # wide detection takes the event 0-2, and the narrow one has none.
        wide = event(0.5, 3, score=0.8)
        self.assertEqual(pooled(wide, narrow), [1, 1, 1])
        self.assertEqual(pooled(narrow, wide), [1, 1, 1])

    def test_other_recordings_and_labels_never_match(self):
        event = self.event
        # By hand: the same second in another recording is one false detection
        # there and one missed event here.
        output = self.evaluate(
            [event(1, 2)], [event(1, 2, score=0.9, recording="b.wav")]
        )
        self.assertEqual(self.counts(output["pooled"]), [0, 1, 1])
        self.assertEqual(self.counts(output["recordings"]["a.wav"]), [0, 0, 1])
        self.assertEqual(self.counts(output["recordings"]["b.wav"]), [0, 1, 0])
        # By hand: the same second under another label is one missed song and
        # one false detection of the other label, also where only the case, a
        # space between two words or a letter that looks the same differs
        # (the long s, U+017F): labels are compared as written.
        for other in ("call", "Song", "so ng", "\u017fong"):
            with self.subTest(other=other):
                output = self.evaluate(
                    [event(1, 2, "song")], [event(1, 2, other, score=0.9)]
                )
                self.assertEqual(sorted(output["labels"]), sorted(["song", other]))
                self.assertEqual(self.counts(output["labels"]["song"]), [0, 0, 1])
                self.assertEqual(self.counts(output["labels"][other]), [0, 1, 0])
                self.assertEqual(self.counts(output["pooled"]), [0, 1, 1])

    def test_results_per_label_and_counts_per_recording(self):
        event = self.event
        # By hand. a.wav: the song is found, the call is missed, and one call
        # detection is false. b.wav: the call is found and a second detection
        # on it is false; the song detection there has the score 0.2.
        reference = [
            event(1, 2, "song", recording="a.wav"),
            event(5, 6, "call", recording="a.wav"),
            event(1, 2, "call", recording="b.wav"),
        ]
        detections = [
            event(1, 2, "song", 0.9, "a.wav"),
            event(8, 9, "call", 0.8, "a.wav"),
            event(1, 2, "call", 0.7, "b.wav"),
            event(1, 2, "call", 0.6, "b.wav"),
            event(4, 5, "song", 0.2, "b.wav"),
        ]
        output = self.evaluate(reference, detections)
        self.assertEqual(list(output["labels"]), ["call", "song"])
        self.assertEqual(list(output["recordings"]), ["a.wav", "b.wav"])
        self.assertEqual(self.counts(output["labels"]["song"]), [1, 0, 0])
        self.assertEqual(self.counts(output["labels"]["call"]), [1, 2, 1])
        self.assertEqual(self.counts(output["pooled"]), [2, 2, 1])
        self.assertEqual(self.counts(output["recordings"]["a.wav"]), [1, 1, 1])
        self.assertEqual(self.counts(output["recordings"]["b.wav"]), [1, 1, 0])
        # call: precision 1/3, recall 1/2, F1 = 2 / (2 + 2 + 1) = 2/5.
        call = output["labels"]["call"]
        self.assertEqual(call["precision"], 1 / 3)
        self.assertEqual(call["recall"], 0.5)
        self.assertEqual(call["f1"], 0.4)
        # Its steps: 0.8 false, 0.7 true 1/2 * 1/2, 0.6 false: 1/4.
        self.assertEqual(call["average_precision"], 0.25)
        # song, 1 event: 0.9 true 1/1 * 1/1, then 0.2 false: 1.
        self.assertEqual(output["labels"]["song"]["average_precision"], 1.0)
        # pooled, 3 events: 0.9 true 1/3 * 1/1, 0.8 false, 0.7 true
        # 1/3 * 2/3, 0.6 and 0.2 false: 1/3 + 2/9 = 5/9.
        self.assertEqual(output["pooled"]["average_precision"], 5 / 9)

    def test_average_precision_by_hand(self):
        event = self.event
        reference = [event(10 * i, 10 * i + 1) for i in range(3)]
        true_9, true_8 = event(0, 1, score=0.9), event(10, 11, score=0.8)
        false_8, false_5 = event(4, 5, score=0.8), event(14, 15, score=0.5)
        # By hand, 3 reference events, one never found. Equal scores are one
        # step, because no threshold separates them:
        # 0.9: 1 true of 1, recall 1/3: 1/3 * 1/1.
        # 0.8: 2 true of 3, recall 2/3: 1/3 * 2/3.
        # 0.5: 2 true of 4, no gain.
        # 1/3 + 2/9 = 5/9. Taking the two 0.8 one at a time would give 2/3
        # with the true one first.
        for detections in (
            [true_9, true_8, false_8, false_5],
            [false_5, false_8, true_8, true_9],
        ):
            output = self.evaluate(reference, detections)
            self.assertEqual(output["pooled"]["average_precision"], 5 / 9)
            self.assertEqual(output["labels"]["song"]["average_precision"], 5 / 9)
            self.assertEqual(self.counts(output["pooled"]), [2, 2, 1])
        # The score threshold does not enter: the whole ranking is used.
        for threshold in (0, 0.85, 2):
            output = self.evaluate(
                reference, [true_9, true_8, false_8, false_5], score_threshold=threshold
            )
            self.assertEqual(output["pooled"]["average_precision"], 5 / 9)
        # Every event found by the top of the ranking gives 1, and false
        # detections below them change nothing.
        found = [event(10 * i, 10 * i + 1, score=0.9 - i / 10) for i in range(3)]
        output = self.evaluate(reference, found + [false_5])
        self.assertEqual(output["pooled"]["average_precision"], 1.0)
        # One false detection on top: 1/3 * (1/2 + 2/3 + 3/4) = 23/36.
        output = self.evaluate(reference, found + [event(4, 5, score=0.95)])
        self.assertEqual(output["pooled"]["average_precision"], 23 / 36)
        # Without a detection no step adds recall, and the sum is 0.
        output = self.evaluate(reference, [])
        self.assertEqual(output["pooled"]["average_precision"], 0.0)
        # Without a reference event recall has no denominator.
        output = self.evaluate([], [false_5])
        self.assertIsNone(output["pooled"]["average_precision"])

    def random_case(self, rng):
        """Return invented events that sit on whole seconds ten seconds apart.

        Two events share time only when they sit on the same second, and
        their IoU is then 1.
        """

        def events(count, scored):
            rows = []
            for _ in range(count):
                slot = 10 * rng.randint(0, 3)
                row = self.event(
                    slot,
                    slot + 1,
                    rng.choice(["song", "call"]),
                    rng.choice([0.2, 0.4, 0.6, 0.8]) if scored else None,
                    rng.choice(["a.wav", "b.wav"]),
                )
                rows.append(row)
            return rows

        return events(rng.randint(0, 8), False), events(rng.randint(0, 10), True)

    def test_counts_equal_a_slot_by_slot_count(self):
        # Independent calculation: with the events of random_case, the
        # detections on one second of one recording and label can take as
        # many reference events as lie there, highest scores first. Within
        # one score the order does not change how many are true at a
        # threshold, since equal scores are on the same side of it.
        rng = random.Random(11)
        for number in range(60):
            reference, detections = self.random_case(rng)
            threshold = rng.choice([0.1, 0.4, 0.5, 0.9])
            place = ("recording", "label", "start_s")

            def where(event):
                return tuple(event[key] for key in place)

            there = Counter(where(event) for event in reference)
            true = Counter()
            false = Counter()
            for slot in {where(event) for event in detections}:
                scores = [e["score"] for e in detections if where(e) == slot]
                for rank, score in enumerate(sorted(scores, reverse=True)):
                    if score >= threshold:
                        (true if rank < there[slot] else false)[slot] += 1
            with self.subTest(number, reference=reference, detections=detections):
                output = self.evaluate(reference, detections, score_threshold=threshold)
                for index, key in ((0, "recordings"), (1, "labels")):
                    names = {e[place[index]] for e in reference + detections}
                    self.assertEqual(set(output[key]), names)
                    for name, result in output[key].items():
                        tp, fp, events = (
                            sum(n for slot, n in tally.items() if slot[index] == name)
                            for tally in (true, false, there)
                        )
                        self.assertEqual(self.counts(result), [tp, fp, events - tp])
                self.assertEqual(
                    self.counts(output["pooled"]),
                    [
                        sum(true.values()),
                        sum(false.values()),
                        len(reference) - sum(true.values()),
                    ],
                )

    def test_average_precision_is_the_step_sum_over_thresholds(self):
        # Property from the definition: with P and R the precision and recall
        # at each distinct score taken as the threshold, highest first, average
        # precision is the sum of (R - previous R) * P. The sum is formed here
        # in fractions. P and R come from the counts the helper gives in one
        # run for each threshold, and test_counts_equal_a_slot_by_slot_count
        # checks such counts without the helper.
        rng = random.Random(12)
        defined = []
        for number in range(40):
            reference, detections = self.random_case(rng)
            output = self.evaluate(reference, detections)
            scores = sorted({e["score"] for e in detections}, reverse=True)
            runs = [
                self.evaluate(reference, detections, score_threshold=score)
                for score in scores
            ]
            groups = [("labels", name) for name in output["labels"]]
            for key, name in [("pooled", None), *groups]:
                steps = [run[key] if name is None else run[key][name] for run in runs]
                got = output[key] if name is None else output[key][name]
                events = got["true_positives"] + got["false_negatives"]
                with self.subTest(number, group=name or key):
                    defined.append(events > 0)
                    if events == 0:
                        self.assertIsNone(got["average_precision"])
                        continue
                    total, before = Fraction(0), Fraction(0)
                    for step in steps:
                        tp, fp, _ = self.counts(step)
                        if tp + fp == 0:
                            # No detection of this label is at or above this
                            # score, so the step adds no recall.
                            continue
                        recall = Fraction(tp, events)
                        total += (recall - before) * Fraction(tp, tp + fp)
                        before = recall
                    self.assertEqual(got["average_precision"], float(total))
                    # Property: average precision lies between 0 and 1.
                    self.assertTrue(0 <= got["average_precision"] <= 1)
        # The cases cover groups with and without reference events.
        self.assertGreater(sum(defined), 60)
        self.assertLess(sum(defined), len(defined))

    def test_the_order_of_the_input_never_matters(self):
        analyze = load(self.NAME)
        event = self.event
        rules = [
            {"method": "iou", "threshold": 0.2},
            {"method": "onset_offset", "onset_tolerance_s": 1, "offset_tolerance_s": 4},
        ]
        # Property: every order of the two lists gives the same output. The
        # events hold each kind of tie: detections with one score, with one
        # score and one start, and two that are equal; reference events with
        # the same IoU for one detection, and two that are equal.
        reference = [event(0, 2), event(2, 4), event(0, 8), event(2, 4)]
        detections = [
            event(1, 3, score=0.7),
            event(0, 4, score=0.7),
            event(0, 2, score=0.7),
            event(1, 3, score=0.7),
        ]
        for rule in rules:
            data = self.case(reference=reference, detections=detections, match=rule)
            want = analyze(data)
            for first in itertools.permutations(reference):
                for second in itertools.permutations(detections):
                    data.update(reference=list(first), detections=list(second))
                    self.assertEqual(analyze(data), want, (first, second))
        # The same on random events of whole seconds, where ties are common,
        # in five random orders each.
        rng = random.Random(14)
        for number in range(300):
            rows = [
                [
                    event(
                        start := rng.randint(0, 5),
                        start + rng.randint(1, 3),
                        rng.choice(["song", "song", "call"]),
                        rng.choice([0.5, 0.7]) if scored else None,
                        rng.choice(["a.wav", "a.wav", "b.wav"]),
                    )
                    for _ in range(rng.randint(0, 7))
                ]
                for scored in (False, True)
            ]
            data = self.case(match=rng.choice(rules))
            data.update(reference=rows[0], detections=rows[1])
            want = analyze(data)
            for _ in range(5):
                shuffled = [rng.sample(row, len(row)) for row in rows]
                data.update(reference=shuffled[0], detections=shuffled[1])
                self.assertEqual(analyze(data), want, (number, shuffled))

    def test_a_malformed_event_is_malformed_wherever_it_stands(self):
        event = self.event
        good = event(1, 2, score=0.9)
        for label, bad in [
            ("a time outside its range", dict(good, end_s=1e11)),
            ("a start at the end", dict(good, start_s=2)),
            ("a blank label", dict(good, label="\u00a0")),
            ("a score outside its range", dict(good, score=-1e13)),
            ("a channel below zero", dict(good, channel=-1)),
        ]:
            for key in ("reference", "detections"):
                for place in range(5):
                    with self.subTest(label, key=key, place=place):
                        rows = [dict(good, start_s=n / 10) for n in range(4)]
                        rows.insert(place, bad)
                        data = self.case(**{key: rows})
                        text = f"^{key} {place + 1}: "
                        with self.assertRaisesRegex(ValueError, text):
                            run(self.NAME, **data)

    def test_both_ends_of_each_range(self):
        # The ranges are those of the Input contract in SKILL.md. For each,
        # the last number inside is accepted and the first one outside is
        # malformed, with a message that names the key and the range.
        analyze = load(self.NAME)
        after, event = math.nextafter, self.event
        good = event(1, 2, score=0.9)
        tolerances = {"onset_tolerance_s": 1, "offset_tolerance_s": 1}

        def in_event(key):
            return lambda value: {"detections": [good, dict(good, **{key: value})]}

        def in_match(key):
            if key == "threshold":
                return lambda value: {"match": {"method": "iou", "threshold": value}}
            return lambda value: {
                "match": {"method": "onset_offset", **tolerances, key: value}
            }

        def setting(key):
            return lambda value: {key: value}

        seconds, score, hertz = (
            f"must be a number, at most {size} in size$"
            for size in ("1e10", "1e12", "1e9")
        )
        tolerance = "must be a number, from 0 to 1e10$"
        unit = "must be a number, above 0 and at most 1$"
        whole = "must be a whole number from 0 to 1e15$"
        beyond = {size: after(size, math.inf) for size in (1e9, 1e10, 1e12)}
        for name, build, inside, outside, message in [
            (
                "detections 2: start_s",
                in_event("start_s"),
                [-1e10, -(10**10)],
                [-beyond[1e10], -(10**10) - 1, -1e308, -(10**400)],
                seconds,
            ),
            (
                "detections 2: end_s",
                in_event("end_s"),
                [1e10, 10**10],
                [beyond[1e10], 10**10 + 1, 1e308, 10**400],
                seconds,
            ),
            (
                "detections 2: score",
                in_event("score"),
                [-1e12, 1e12, -(10**12), 10**12],
                [-beyond[1e12], beyond[1e12], 10**12 + 1, -(10**12) - 1, 10**400],
                score,
            ),
            (
                "score_threshold",
                setting("score_threshold"),
                [-1e12, 1e12, 10**12],
                [-beyond[1e12], beyond[1e12], 10**12 + 1, -(10**400)],
                score,
            ),
            (
                "detections 2: low_hz",
                in_event("low_hz"),
                [-1e9, 1e9, 10**9],
                [-beyond[1e9], beyond[1e9], 10**9 + 1],
                hertz,
            ),
            (
                "detections 2: high_hz",
                in_event("high_hz"),
                [-1e9, 1e9, -(10**9)],
                [-beyond[1e9], beyond[1e9], -(10**9) - 1],
                hertz,
            ),
            (
                "detections 2: channel",
                in_event("channel"),
                [0, 10**15],
                [-1, 10**15 + 1, 10**400],
                whole,
            ),
            (
                "detections 2: source_row",
                in_event("source_row"),
                [0, 10**15],
                [-1, 10**15 + 1],
                whole,
            ),
            (
                "match.onset_tolerance_s",
                in_match("onset_tolerance_s"),
                [0, 0.0, 1e10, 10**10],
                [-5e-324, beyond[1e10], 10**10 + 1],
                tolerance,
            ),
            (
                "match.offset_tolerance_s",
                in_match("offset_tolerance_s"),
                [0, 5e-324, 1e10],
                [-5e-324, -1, beyond[1e10]],
                tolerance,
            ),
            (
                "match.threshold",
                in_match("threshold"),
                [5e-324, 1, 1.0],
                [0, 0.0, -5e-324, after(1, 2), 2],
                unit,
            ),
            (
                "confidence_level",
                setting("confidence_level"),
                [5e-324, after(1, 0)],
                [0, 0.0, 1, 1.0, after(1, 2)],
                "must be a number, above 0 and below 1$",
            ),
            (
                "minimum_precision",
                setting("minimum_precision"),
                [5e-324, 1, 1.0],
                [0, 0.0, after(1, 2)],
                unit,
            ),
            (
                "minimum_recall",
                setting("minimum_recall"),
                [5e-324, 1],
                [0, -5e-324, after(1, 2), 2],
                unit,
            ),
        ]:
            for value in inside:
                with self.subTest(name, inside=value):
                    self.assert_form(analyze(self.case(**build(value))))
            for value in outside:
                with self.subTest(name, outside=value):
                    with self.assertRaisesRegex(ValueError, f"^{name} {message}"):
                        analyze(self.case(**build(value)))
        # By hand: an event as long as the range of a time, found by a
        # detection with the same bounds: 1 true.
        whole_range = event(-1e10, 1e10)
        output = self.evaluate([whole_range], [dict(whole_range, score=0.9)])
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])

    def test_times_that_differ_in_the_last_digit_are_different(self):
        # The ranges have no smallest size. By hand, with an IoU threshold of
        # 1 only a detection with the bounds of the reference event matches.
        # 0.30000000000000004 is the float of 0.1 + 0.2, and 5.5e-17 is the
        # kind of residue that such a sum leaves at zero.
        event = self.event
        reference = [event(0, 0.3)]
        for start, end, want in [
            (0, 0.3, [1, 0, 0]),
            (0, 0.30000000000000004, [0, 1, 1]),
            (5.5e-17, 0.3, [0, 1, 1]),
            (-5e-324, 0.3, [0, 1, 1]),
        ]:
            with self.subTest(start=start, end=end):
                output = self.evaluate(
                    reference,
                    [event(start, end, score=0.9)],
                    match={"method": "iou", "threshold": 1},
                )
                self.assertEqual(self.counts(output["pooled"]), want)
        # By hand, under the other rule: an onset that is 5.5e-17 s late is
        # outside a tolerance of 0 and of 5.4e-17 s, and inside one of
        # 5.5e-17 s.
        for onset, want in [(0, [0, 1, 1]), (5.4e-17, [0, 1, 1]), (5.5e-17, [1, 0, 0])]:
            with self.subTest(onset=onset):
                rule = {"onset_tolerance_s": onset, "offset_tolerance_s": 0}
                output = self.evaluate(
                    reference,
                    [event(5.5e-17, 0.3, score=0.9)],
                    match=dict(rule, method="onset_offset"),
                )
                self.assertEqual(self.counts(output["pooled"]), want)

    def test_two_unicode_spellings_are_one_name(self):
        analyze = load(self.NAME)
        event = self.event
        nfc, nfd = (
            lambda text, form=form: unicodedata.normalize(form, text)
            for form in ("NFC", "NFD")
        )
        # Property, on generated names: an event named in NFD and a detection
        # named in NFC are in one recording and have one label, so the
        # detection is true, and both names are written once, in NFC. A name
        # is one to three words with single spaces between them. The words
        # mix letters with and without a composed form, letters whose case
        # folding is longer than the letter, Hangul jamo that NFC joins, a
        # letter above U+FFFF, both quotes, a backslash and combining marks
        # in any order.
        letters = "aeoAO\u00e9\u00c5\u01c6\u1e9b\u212b\u2126\u00df\u0149\ufb01\u0390"
        letters += "\u1100\u1161\U0001f426'\"\\"
        marks = "\u0301\u0308\u0323\u0345\u0327\u031b"
        rng = random.Random(15)
        differing = 0
        for number in range(300):
            words = [rng.choices(letters + marks, k=rng.randint(0, 5)) for _ in "123"]
            name = " ".join("x" + "".join(word) for word in words[rng.randint(0, 2) :])
            self.assertTrue(is_name(name), name)
            differing += nfc(name) != nfd(name)
            data = self.case(
                reference=[event(1, 2, nfd(name), recording=nfd(name))],
                detections=[event(1, 2, nfc(name), 0.9, nfc(name))],
            )
            with self.subTest(number, name=name):
                output = analyze(data)
                self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
                self.assertEqual(list(output["labels"]), [nfc(name)])
                self.assertEqual(list(output["recordings"]), [nfc(name)])
                # The name as it was generated, in neither form, is the same
                # name again, and so is the name that the helper wrote: the
                # form of a form is that form.
                for again in (name, *output["labels"]):
                    data["detections"][0].update(label=again, recording=again)
                    self.assertEqual(analyze(data), output)
        # The loop must not pass because the two forms were the same.
        self.assertGreater(differing, 100)
        # Case is kept, and so are a space between two words and a letter
        # that only looks the same: the long s, a fullwidth s and a Cyrillic
        # o. By construction: eight labels on one second, and a detection of
        # the first one alone: eight labels, 1 true and 7 missed.
        names = ["song", "Song", "SONG", "so ng", "s ong"]
        names += ["\u017fong", "\uff53ong", "s\u043eng"]
        output = self.evaluate(
            [event(1, 2, name) for name in names], [event(1, 2, "song", 0.9)]
        )
        self.assertEqual(sorted(output["labels"]), sorted(names))
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 7])
        self.assertEqual(self.counts(output["labels"]["song"]), [1, 0, 0])

    def test_a_name_in_any_other_form_is_malformed(self):
        analyze = load(self.NAME)
        # The other event of the list: no text below has the look of its names.
        good = self.event(1, 2, "zz", 0.9, "zz")
        # By hand, one case for each part of the rule of SKILL.md: a name is
        # 1 to 1000 characters, each of which shows or is, inside the name, a
        # space or a joiner. A case is a name (None) or holds the end of the
        # error, with the place of the first character that is no part of a
        # name, counted from 1, and its code point. U+0958 is a letter that
        # normal form C writes as two code points, and U+FFFF is no character.
        self.assertEqual(unicodedata.normalize("NFC", "\u0958"), "\u0915\u093c")

        def at(place, of, code, end=""):
            return f": character {place} of {of}, U+{code}, is no part of a name{end}"

        no_text, end = f" {self.NOT_TEXT}", " at an end of it"
        cases = [
            (no_text, "no character", ""),
            (at(1, 1, "0020", end), "a space alone", " "),
            (at(1, 5, "0020", end), "a space at the start", " song"),
            (at(5, 5, "0020", end), "a space at the end", "song "),
            (at(5, 5, "00A0", end), "a no-break space at the end", "song\u00a0"),
            (at(1, 5, "3000", end), "an ideographic space first", "\u3000song"),
            (at(5, 5, "200D", end), "a joiner at the end", "song\u200d"),
            (at(1, 5, "200C", end), "a non-joiner at the start", "\u200csong"),
            (at(1, 1, "200D", end), "a joiner alone", "\u200d"),
            (at(3, 5, "0009"), "a tab", "so\tng"),
            (at(5, 5, "000A"), "a line feed", "song\n"),
            (at(5, 5, "000D"), "a carriage return", "song\r"),
            (at(3, 5, "2028"), "a line separator", "so\u2028ng"),
            (at(3, 5, "200B"), "a zero-width space", "so\u200bng"),
            (at(1, 5, "FEFF"), "a byte-order mark", "\ufeffsong"),
            (at(3, 5, "00AD"), "a soft hyphen", "so\u00adng"),
            (at(7, 14, "00AD"), "a soft hyphen", "record\u00ading.wav"),
            (at(1, 5, "202E"), "a right-to-left override", "\u202esong"),
            (at(3, 5, "0000"), "a null character", "so\x00ng"),
            (at(3, 5, "001B"), "an escape character", "so\x1bng"),
            (at(5, 5, "007F"), "a delete character", "song\x7f"),
            (at(3, 5, "E000"), "a character for private use", "so\ue000ng"),
            (at(3, 5, "D800"), "half of a surrogate pair", "so\ud800ng"),
            (at(3, 5, "FFFF"), "no character", "so\uffffng"),
            (at(5, 5, "FE0F"), "a variation selector", "song\ufe0f"),
            (at(3, 5, "034F"), "the grapheme joiner", "so\u034fng"),
            (at(3, 5, "3164"), "a Hangul filler", "so\u3164ng"),
            # The first of two is named, and NFC makes one character of e and
            # its accent, so the tab is the second character of three.
            (at(2, 6, "000A"), "two faults", "a\nb\tc\u200d"),
            (at(2, 3, "0009"), "a tab after an accent", "e\u0301\tb"),
            (no_text, "1001 characters", "x" * 1001),
            (no_text, "1001 accented letters", "e\u0301" * 1001),
            (no_text, "501 letters that NFC writes as 1002", "\u0958" * 501),
            (no_text, "1001 tabs", "\t" * 1001),
            (None, "one character", "x"),
            (None, "a space between two words", "so ng"),
            (None, "two spaces in a row", "so  ng"),
            (None, "a no-break space", "so\u00a0ng"),
            (None, "an em space", "so\u2003ng"),
            (None, "an ideographic space", "so\u3000ng"),
            (None, "a zero-width joiner", "so\u200dng"),
            (None, "a zero-width non-joiner", "so\u200cng"),
            (None, "a joiner beside a space", "so\u200c ng"),
            (None, "1000 characters", "x" * 1000),
            (None, "1000 accented letters in 2000 code points", "e\u0301" * 1000),
            (None, "500 letters that NFC writes as 1000", "\u0958" * 500),
            (None, "998 joiners between two letters", "a" + "\u200c" * 998 + "b"),
            (None, "a letter above U+FFFF", "\U0001f426"),
            (None, "both quotes and a backslash", "it's \"so\\ng\""),
        ]
        cases += [(None, label, name) for label, name in REAL_NAMES.items()]
        # The second writing of the rule gives the same for each case by hand.
        for tail, label, text in cases:
            self.assertEqual(is_name(text), tail is None, label)
            if tail is not None:
                self.assertEqual(name_error("k", text), f"k{tail}", label)
        # Property, on generated text: the helper takes a text as a name when
        # the second writing of the rule, is_name above, does, and for no
        # other, and its error is the one that name_error above writes. The
        # texts mix what shows, spaces and joiners with what is no part of a
        # name.
        shown = "abX e\u0301\u0345\u00e9\u212b\u00df\u1100\u1161\U0001f426'\"\\"
        shown += "  \u00a0\u2003\u3000\u200c\u200d"
        unseen = "\t\n\r\u2028\u200b\ufeff\u00ad\x00\x7f\ue000\ud800\u034f\ufe0f"
        rng = random.Random(16)
        for number in range(400):
            letters = shown if number % 2 else shown + unseen
            text = "".join(rng.choice(letters) for _ in range(rng.randint(0, 6)))
            tail = None if is_name(text) else name_error("", text)
            cases.append((tail, f"generated text {number}", text))
        names = sum(tail is None for tail, _, _ in cases)
        self.assertGreater(names, 100)
        self.assertGreater(len(cases) - names, 100)
        for tail, label, text in cases:
            for key in ("recording", "label"):
                for rows in ("reference", "detections"):
                    data = self.case(reference=[], detections=[])
                    data[rows] = [good, dict(good, **{key: text})]
                    with self.subTest(label, key=key, rows=rows):
                        if tail is not None:
                            with self.assertRaises(ValueError) as caught:
                                analyze(data)
                            message = f"{rows} 2: {key}{tail}"
                            self.assertEqual(str(caught.exception), message)
                            continue
                        # The name comes out as it was read, in NFC.
                        names = analyze(data)[f"{key}s"]
                        self.assertIn(unicodedata.normalize("NFC", text), names)

    def test_names_as_they_are_really_written(self):
        analyze = load(self.NAME)
        event = self.event
        # The names of the review of phase 4, which the helper refused: a
        # Persian word with U+200C, a path with it, a Sinhala name with
        # U+200D, a Japanese file name with U+3000 and one with two spaces.
        # By construction, with one name as the recording and the label of
        # every event: the first detection is its reference event, the second
        # overlaps none, and one reference event has no detection. By hand: 1
        # true, 1 false, 1 missed, so precision and recall are 1/2, which
        # meets a minimum of 0.5.
        def events(name):
            reference = [event(1, 2, name, None, name), event(5, 6, name, None, name)]
            detections = [event(1, 2, name, 0.9, name), event(8, 9, name, 0.8, name)]
            return self.case(
                reference=reference,
                detections=detections,
                minimum_precision=0.5,
                minimum_recall=0.5,
            )

        plain = analyze(events("plain.wav"))
        self.assert_outcome(plain, "pass")
        self.assertEqual(self.counts(plain["pooled"]), [1, 1, 1])
        self.assertEqual(plain["pooled"]["precision"], 0.5)
        self.assertEqual(plain["pooled"]["recall"], 0.5)
        self.assertEqual(len(REAL_NAMES), 5)
        for label, name in REAL_NAMES.items():
            with self.subTest(name=label):
                output = analyze(events(name))
                # The result of the plain name under this one, written back
                # as it was given: with its joiner, its wide space, its two
                # spaces.
                want = dict(
                    plain,
                    labels={name: plain["labels"]["plain.wav"]},
                    recordings={name: plain["recordings"]["plain.wav"]},
                )
                self.assertEqual(output, want)
                self.assertEqual(list(output["recordings"]), [name])
                # The command reads the name from a file and prints it.
                text = json.dumps(events(name), ensure_ascii=False)
                self.assertIn(name, json.loads(text)["reference"][0]["recording"])
                result = self.command_on(text)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), want)

    def test_two_names_with_one_look_are_refused_together(self):
        analyze = load(self.NAME)
        event = self.event
        # SKILL.md: two recordings, or two labels, that differ only in their
        # joiners or in how many and which spaces stand at one place look the
        # same, and an input that holds both is malformed. By hand, each pair
        # in the order of its code points, as the error shows it: a space
        # (U+0020) is before the digit 0, a letter before U+00A0, U+200C and
        # U+3000, and the composed e with an accent (U+00E9) after the letter
        # e. The escapes are those of Python: a joiner and a wide space are
        # written by their code points.
        zwnj, zwj = "\u200c", "\u200d"
        pairs = [
            ("rec  01.wav", "rec 01.wav", "'rec  01.wav' and 'rec 01.wav'"),
            ("song", f"so{zwnj}ng", "'song' and 'so\\u200cng'"),
            (f"so{zwnj}ng", f"so{zwj}ng", "'so\\u200cng' and 'so\\u200dng'"),
            ("a b", "a\u00a0b", "'a b' and 'a\\xa0b'"),
            ("a b", "a\u3000b", "'a b' and 'a\\u3000b'"),
            ("a b", f"a {zwj}b", "'a b' and 'a \\u200db'"),
            (f"e{zwnj}\u0301b", "\u00e9b", "'e\\u200c\u0301b' and '\u00e9b'"),
        ]
        for name in REAL_NAMES.values():
            other = name.replace(zwnj, "").replace(zwj, "")
            other = other.replace("\u3000", " ").replace("  ", " ")
            pairs.append((*sorted((name, other)), None))
        self.assertEqual(len(pairs), 12)
        for a, b, shown in pairs:
            self.assertNotEqual(a, b)
            self.assertEqual(look_of(a), look_of(b))
            self.assertLess(a, b)
            shown = shown or f"{a!r} and {b!r}"
            for key in ("recording", "label"):
                message = f"{key} {shown} {self.ALIKE}"

                def named(name, score=None, at=1, key=key):
                    return dict(event(at, at + 1, "zz", score, "zz"), **{key: name})

                with self.subTest(a=a, b=b, key=key):
                    # Each name alone is a name: one detection on its event.
                    for name in (a, b):
                        output = self.evaluate([named(name)], [named(name, 0.9)])
                        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
                        self.assertEqual(list(output[f"{key}s"]), [name])
                    # One in each list, in either order, and both in one
                    # list. Counted as two names the first would be a false
                    # detection and a missed event.
                    for reference, detections in [
                        ([named(a)], [named(b, 0.9)]),
                        ([named(b)], [named(a, 0.9)]),
                        ([named(a), named(b, at=5)], []),
                        ([named(b), named(a, at=5)], []),
                        ([], [named(a, 0.9), named(b, 0.8, at=5)]),
                        ([], [named(b, 0.9), named(a, 0.8, at=5)]),
                    ]:
                        data = self.case(reference=reference, detections=detections)
                        with self.assertRaises(ValueError) as caught:
                            analyze(data)
                        self.assertEqual(str(caught.exception), message)
        # The command says the same in one line.
        data = self.case(
            reference=[event(1, 2, recording="rec 01.wav")],
            detections=[event(1, 2, score=0.9, recording="rec  01.wav")],
        )
        message = f"recording 'rec  01.wav' and 'rec 01.wav' {self.ALIKE}"
        result = self.command_on(json.dumps(data))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, f"Input error: {message}\n")
        # A recording and a label are two kinds of name: one may look like
        # the other. By construction one detection on its event.
        output = self.evaluate(
            [event(1, 2, "x  y", recording="x y")],
            [event(1, 2, "x  y", 0.9, "x y")],
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        self.assertEqual(list(output["labels"]), ["x  y"])
        self.assertEqual(list(output["recordings"]), ["x y"])
        # Names that differ in what shows are told apart, as before: a
        # letter more, a capital, a space where the other has none.
        for a, b in [("ab", "a b"), ("ab", "Ab"), ("a b", "a  bb")]:
            self.assertNotEqual(look_of(a), look_of(b))
            output = self.evaluate([event(1, 2, a)], [event(1, 2, b, 0.9)])
            self.assertEqual(self.counts(output["pooled"]), [0, 1, 1])

    def test_reviewer_input_a_recording_with_spaces_at_its_ends(self):
        # The input of the fifth external review: annotation-format-conversion
        # took a recording.name of ` a.wav ` and a file cell of `a.wav` for
        # one recording and wrote the two names as they were, and this helper
        # counted two recordings: precision and recall 0.5 where they are 1.
        # A name is not trimmed here. The event with the spaces is malformed,
        # and the error names the first space: character 1 of the 7.
        event = self.event
        reference = [event(1, 2, recording="a.wav"), event(5, 6, recording="a.wav")]
        detections = [
            event(1, 2, score=0.9, recording="a.wav"),
            event(5, 6, score=0.9, recording=" a.wav "),
        ]
        self.assertEqual(len(" a.wav "), 7)
        message = f"detections 2: recording: character 1 of 7, U+0020, {self.AT_AN_END}"
        with self.assertRaises(ValueError) as caught:
            self.evaluate(reference, detections)
        self.assertEqual(str(caught.exception), message)
        self.assert_command_rejects(
            self.case(reference=reference, detections=detections), message
        )
        # Written one way, the two detections are the two events.
        detections[1]["recording"] = "a.wav"
        output = self.evaluate(reference, detections)
        self.assertEqual(self.counts(output["pooled"]), [2, 0, 0])
        self.assertEqual(list(output["recordings"]), ["a.wav"])

    def test_names_are_written_in_the_order_of_their_code_points(self):
        event = self.event
        # By hand, from the code points: Z is U+005A, a is U+0061, e with an
        # accent is U+00E9 in normal form C, the fullwidth yen sign is U+FFE5
        # and the bird is U+1F426. The input gives the accented letter as e
        # and a combining accent, which starts with U+0065. JSON writes the
        # bird as two halves, \ud83d\udc26, which sort before \uffe5 as text.
        written = ["\U0001f426", "e\u0301", "a", "\uffe5", "Z"]
        ordered = ["Z", "a", "\u00e9", "\uffe5", "\U0001f426"]
        reference = [event(1, 2, name, recording=name) for name in written]
        output = self.evaluate(reference, [], minimum_recall=0.5)
        self.assertEqual(list(output["labels"]), ordered)
        self.assertEqual(list(output["recordings"]), ordered)
        # By hand: each label has one reference event and no detection, so
        # its recall is 0 of 1, below 0.5. The reasons follow the labels.
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"][:5],
            [
                f'label "{name}": recall 0.000000 is below minimum_recall 0.500000'
                for name in ordered
            ],
        )
        # The command prints the names in the same order, with what is not
        # ASCII escaped after the order was made.
        data = self.case(reference=reference, detections=[])
        result = self.command_on(json.dumps(data, ensure_ascii=False))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(json.loads(result.stdout)["labels"]), ordered)
        yen, bird = '"\\uffe5": {', '"\\ud83d\\udc26": {'
        self.assertLess(result.stdout.index(yen), result.stdout.index(bird))

    def test_a_reason_names_a_label_as_json_writes_text(self):
        # By hand, from the rule that SKILL.md gives: double quotes around
        # the label, a backslash before a double quote and before a
        # backslash, and every other character as it stands in `labels`: a
        # letter with an accent, a space and a joiner. Of the 17 spaces NFC
        # writes U+2000 and U+2001 as U+2002 and U+2003: 15 are left.
        spaces = [c for c in map(chr, range(0x3001)) if unicodedata.category(c) == "Zs"]
        spaces = [c for c in spaces if unicodedata.is_normalized("NFC", c)]
        self.assertEqual(len(spaces), 15)
        inside = [*spaces, "\u200c", "\u200d"]
        for label, written in [
            ("song", '"song"'),
            ("it's", '"it\'s"'),
            ('a "b"', r'"a \"b\""'),
            (r"a\b", r'"a\\b"'),
            ("'\"", r'''"'\""'''),
            ("\u00e9\U0001f426", '"\u00e9\U0001f426"'),
            # One of these is a path with four backslashes.
            *((x, '"' + x.replace("\\", r"\\") + '"') for x in REAL_NAMES.values()),
            *((f"a{c}b", f'"a{c}b"') for c in inside),
        ]:
            with self.subTest(label=label):
                # One reference event and no detection: a recall of 0 of 1.
                reference = [self.event(1, 2, label)]
                output = self.evaluate(reference, [], minimum_recall=1)
                reason = f"label {written}: recall 0.000000 is below minimum_recall"
                self.assertEqual(output["reasons"][0], f"{reason} 1.000000")
                # A metric without a value names the label in the same way.
                reason = f"label {written}: precision is not defined"
                output = self.evaluate(reference, [], minimum_precision=1)
                self.assertTrue(output["reasons"][0].startswith(reason))
                self.assertEqual(list(output["labels"]), [label])

    def test_the_output_grows_no_faster_than_the_input(self):
        analyze = load(self.NAME)
        event = self.event

        def long(sign, i):  # A name of 1000 characters, its own for each i.
            return sign * 996 + f"{i:04d}"

        # The bytes that the command prints against the bytes of the input,
        # for n events and for 2 n, as docs/skill-contract.md, "Cost", asks.
        # Each kind is the worst inside the bounds: every event has a label
        # of its own, which the output writes three times, once in `labels`
        # and once in each of two reasons. By construction a label has one
        # reference event that no detection finds, so its recall is 0 of 1,
        # below 0.6, and its precision is 0 of 1 or has no value. The ratio
        # for 2 n is that for n to a hundredth: the match rule and the
        # settings are a smaller part of the longer input. An output that
        # grew with the product of two sizes would double it.
        kinds = {
            "names of 1000 characters": lambda i: (
                [event(1, 2, long("x", i), recording=long("r", i))],
                [],
            ),
            "labels of 1000 accented letters": lambda i: (
                [event(1, 2, long("\u00e9", i))],
                [],
            ),
            "labels of 1000 backslashes": lambda i: (
                [event(1, 2, long("\\", i))],
                [event(5, 6, long("\\", i), 0.9)],
            ),
            "short labels below both minimums": lambda i: (
                [event(1, 2, f"l{i}")],
                [event(5, 6, f"l{i}", 0.9)],
            ),
        }
        for label, rows in kinds.items():
            ratios = []
            for n in (20, 40):
                pairs = [rows(i) for i in range(n)]
                data = self.case(
                    reference=[e for r, _ in pairs for e in r],
                    detections=[e for _, d in pairs for e in d],
                )
                given = json.dumps(data, ensure_ascii=False).encode("utf-8")
                output = analyze(data)
                printed = json.dumps(output, indent=2).encode("utf-8")
                self.assertEqual(len(output["labels"]), n, label)
                self.assertEqual(len(output["reasons"]), 2 * n, label)
                ratios.append(len(printed) / len(given))
            with self.subTest(label, ratios=ratios):
                self.assertLessEqual(ratios[1], 1.01 * ratios[0])

    def test_the_work_does_not_grow_with_one_long_event(self):
        # The comparisons of a detection with a reference event are counted,
        # not timed. By construction: n events ten seconds apart, each with a
        # detection of its own, so each detection shares time with one event.
        # An event or a detection as long as the recording shares time with
        # all of them. Each case allows three comparisons for a detection,
        # where a search that widens with the longest event makes about
        # n * n / 2, which is 80000 for n = 400.
        analyze = load(self.NAME)
        calls = Counter()
        real = analyze.__globals__["iou"]

        def counted(a, b):
            calls["iou"] += 1
            return real(a, b)

        analyze.__globals__["iou"] = counted
        event = self.event
        for n in (200, 400):
            short = [event(10 * i, 10 * i + 1) for i in range(n)]
            found = [dict(e, score=0.5 + i / (2 * n)) for i, e in enumerate(short)]
            long = event(0, 10 * n)
            for label, reference, detections, threshold, true in [
                ("short events alone", short, found, 0.5, n),
                ("a long reference event", [long] + short, found, 0.5, n),
                ("a long reference event, low IoU", short + [long], found, 1e-9, n),
                # The long detection has the highest score. Its IoU with an
                # event is 1 / (10 n), below 0.5: it takes none.
                ("a long detection", short, [dict(long, score=2)] + found, 0.5, n),
                # With a low threshold it takes the first event, and the
                # detection of that event takes the long reference event.
                (
                    "both, low IoU",
                    [long] + short,
                    found + [dict(long, score=2)],
                    1e-9,
                    n + 1,
                ),
            ]:
                with self.subTest(label, n=n):
                    calls.clear()
                    data = self.case(reference=reference, detections=detections)
                    data["match"] = {"method": "iou", "threshold": threshold}
                    output = analyze(data)
                    self.assertEqual(output["pooled"]["true_positives"], true)
                    self.assertLessEqual(calls["iou"], 3 * len(detections))
                    self.assertGreaterEqual(calls["iou"], n)

    def test_the_most_pairs_of_events_within_reach(self):
        # By hand: 1000 detections and 1000 reference events on the same
        # second are 1000 * 1000 = 1000000 pairs within reach, the most that
        # is read. Every pair has an IoU of 1, so each detection takes a
        # reference event of its own: 1000 hits, and nothing is left over.
        # One more reference event makes 1001000 pairs, which is malformed
        # input.
        analyze = load(self.NAME)
        event = self.event
        reference = [event(0, 1) for _ in range(1000)]
        detections = [event(0, 1, score=0.5 + n / 2000) for n in range(1000)]
        data = self.case(reference=reference, detections=detections)
        pooled = analyze(data)["pooled"]
        counts = [pooled[key] for key in self.COUNT_KEYS]
        self.assertEqual(counts, [1000, 0, 0])
        message = "^more than 1000000 pairs of events are within reach$"
        data = self.case(reference=reference + [event(0.5, 2)], detections=detections)
        with self.assertRaisesRegex(ValueError, message):
            analyze(data)
        # The rest is checked with the number set to 10000, on 100 times as
        # few pairs: 100 * 100 pairs are read and 100 * 101 are not, wherever
        # the event that is too many stands and whichever list is reversed.
        self.assertEqual(analyze.__globals__["MOST"], 1000000)
        analyze.__globals__["MOST"] = 10000
        message = "^more than 10000 pairs of events are within reach$"
        reference, detections = reference[:100], detections[:100]
        data = self.case(reference=reference, detections=detections)
        self.assertEqual(analyze(data)["pooled"]["true_positives"], 100)
        for label, more, found in [
            ("one more event at the end", reference + [event(0.5, 2)], detections),
            ("one more at the start", [event(0.5, 2)] + reference, detections[::-1]),
        ]:
            with self.subTest(label):
                data = self.case(reference=more, detections=found)
                with self.assertRaisesRegex(ValueError, message):
                    analyze(data)
        # Reach is by recording and by label. 140 events and 140 detections
        # on one second are 140 * 140 = 19600 pairs, too many. With half of
        # them under another label, or in another recording, they are
        # 2 * 70 * 70 = 9800 pairs, and every detection takes an event.
        reference = [event(0, 1) for _ in range(140)]
        detections = [event(0, 1, score=0.5 + n / 280) for n in range(140)]
        with self.assertRaisesRegex(ValueError, message):
            analyze(self.case(reference=reference, detections=detections))
        for change in ({"label": "call"}, {"recording": "b.wav"}):
            with self.subTest(change=change):
                halves, found = (
                    [dict(e, **change) for e in rows[:70]] + rows[70:]
                    for rows in (reference, detections)
                )
                output = analyze(self.case(reference=halves, detections=found))
                self.assertEqual(self.counts(output["pooled"]), [140, 0, 0])

    def test_average_precision_of_a_long_ranking_is_the_exact_sum(self):
        # Independent calculation in fractions, from the definition: 300
        # detections with 300 scores, the one at rank k true or false at
        # random, and 7 more reference events that no detection finds. Each
        # true detection adds 1 / total of recall at the precision
        # (true so far) / k. The exact sum has a denominator of several
        # hundred binary digits. The helper cuts each term off after 256
        # binary places, and the float it returns is still that of the sum.
        event = self.event
        for seed in range(5):
            rng = random.Random(seed)
            hits = [rng.random() < 0.5 for _ in range(300)]
            total = sum(hits) + 7
            places = [k for k in range(307) if k >= 300 or hits[k]]
            reference = [event(10 * k, 10 * k + 1) for k in places]
            detections = [event(10 * k, 10 * k + 1, score=300 - k) for k in range(300)]
            exact, true = Fraction(0), 0
            for k, hit in enumerate(hits, 1):
                true += hit
                exact += Fraction(hit, total) * Fraction(true, k)
            self.assertGreater(exact.denominator.bit_length(), 256)
            with self.subTest(seed=seed):
                output = self.evaluate(reference, detections)
                self.assertEqual(output["pooled"]["average_precision"], float(exact))
                got = output["labels"]["song"]["average_precision"]
                self.assertEqual(got, float(exact))

    def test_events_from_the_converter(self):
        # The events that annotation-format-conversion writes have nine keys.
        # The five that take no part in the matching hold what it wrote.
        events = example_output("annotation-format-conversion")["events"]
        self.assertEqual(len(events), 3)
        for event in events:
            self.assertEqual(tuple(event), EVENT_KEYS)
        # By construction: the detections are copies of the first two of the
        # three events, so 2 are found, none is false and 1 is missed.
        detections = [dict(event, score=0.9) for event in events[:2]]
        output = self.evaluate(events, detections)
        self.assertEqual(self.counts(output["pooled"]), [2, 0, 1])
        self.assertEqual(sorted(output["labels"]), ["call", "song"])
        self.assertEqual(list(output["recordings"]), ["meadow-01.wav"])
        # The optional keys may also be left out.
        bare = [{key: event[key] for key in REQUIRED_EVENT_KEYS} for event in events]
        self.assertEqual(self.evaluate(bare, detections), output)

    def test_score_at_the_threshold_counts(self):
        event = self.event
        reference = [event(1, 2)]
        # By hand: one detection on the one reference event. A score of 0.5
        # meets the threshold 0.5: 1 true. Scores of 0.49 and 0.3 are below it,
        # so the detection is not counted and the event is missed.
        for score, want in [(0.5, [1, 0, 0]), (0.49, [0, 0, 1]), (0.3, [0, 0, 1])]:
            with self.subTest(score=score):
                output = self.evaluate(reference, [event(1, 2, score=score)])
                self.assertEqual(self.counts(output["pooled"]), want)
        # A score may be any finite number, such as a logit. By hand: -1.5 is
        # above the threshold -2 and lies on the event, and -7 is below it:
        # 1 true.
        output = self.evaluate(
            reference,
            [event(1, 2, score=-1.5), event(5, 6, score=-7)],
            score_threshold=-2,
        )
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # A whole number at the end of its range is read exactly. By hand:
        # the score 10^12 equals the threshold and the bounds are the same,
        # 1 true. A score one lower is below the threshold: the event is
        # missed.
        most, far = 10**12, 10**10
        for score, want in [(most, [1, 0, 0]), (most - 1, [0, 0, 1])]:
            with self.subTest(score=score):
                output = self.evaluate(
                    [event(1, far)], [event(1, far, score=score)], score_threshold=most
                )
                self.assertEqual(self.counts(output["pooled"]), want)

    def test_pass(self):
        # By hand: 4 true, 1 false, 1 missed: precision 4/5 and recall 4/5.
        for minimum in (0.8, 0.5, 0.001):
            with self.subTest(minimum=minimum):
                output = self.tally(
                    4, 1, 1, minimum_precision=minimum, minimum_recall=minimum
                )
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["pooled"]["precision"], 0.8)
                self.assertEqual(output["pooled"]["recall"], 0.8)
                self.assertEqual(output["labels"]["song"], output["pooled"])
        # The worked example passes with a minimum recall that the call meets.
        output = run(self.NAME, **self.case(minimum_recall=0.5))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        output = self.tally(3, 0, 0, minimum_precision=1, minimum_recall=1)
        self.assert_outcome(output, "pass")

    def test_finding_below_a_minimum_names_the_label(self):
        # By hand: 4 true, 1 false, 1 missed: precision 4/5 and recall 4/5.
        output = self.tally(4, 1, 1, minimum_precision=0.81, minimum_recall=0.8)
        self.assert_outcome(
            output,
            "finding",
            'label "song": precision 0.800000 is below minimum_precision 0.810000',
        )
        self.assertEqual(len(output["reasons"]), 1)
        output = self.tally(4, 1, 1, minimum_precision=0.8, minimum_recall=0.9)
        self.assert_outcome(
            output,
            "finding",
            'label "song": recall 0.800000 is below minimum_recall 0.900000',
        )
        self.assertEqual(len(output["reasons"]), 1)
        output = self.tally(4, 1, 1, minimum_precision=1, minimum_recall=1)
        self.assert_outcome(output, "finding", "precision 0.800000", "recall 0.800000")
        self.assertEqual(len(output["reasons"]), 2)
        # Every label is judged alone. Pooled, the worked example has the
        # recall 3/4, above the minimum that its calls miss.
        output = run(self.NAME, **self.case())
        self.assert_outcome(output, "finding", 'label "call": recall 0.500000')
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["pooled"]["recall"], 0.75)
        output = run(self.NAME, **self.case(minimum_precision=0.7))
        self.assert_outcome(
            output,
            "finding",
            'label "song": precision 0.666667 is below minimum_precision 0.700000',
            'label "call": recall 0.500000 is below minimum_recall 0.600000',
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_a_metric_is_compared_as_the_number_in_the_result(self):
        # By hand: 5/7 is 0.714285714285714285714... Floats between 0.5 and 1
        # are 2^-53, 1.11e-16, apart. The minimum 0.7142857142857143 is above
        # 5/7 by 1.4e-17, less than half of that, so it is the float that the
        # result holds for 5 of 7, and the result meets it. The minimum
        # 0.7142857142857144 is above 5/7 by 1.14e-16: it is the next float,
        # and 5 of 7 is below it.
        self.assertEqual(5 / 7, 0.7142857142857143)
        self.assertLess(5 / 7, 0.7142857142857144)
        for key, tally in [("precision", (5, 2, 0)), ("recall", (5, 0, 2))]:
            other = {f"minimum_{m}": 0.5 for m in ("precision", "recall")}
            with self.subTest(key=key):
                limits = {**other, f"minimum_{key}": 0.7142857142857143}
                output = self.tally(*tally, **limits)
                self.assertEqual(output["pooled"][key], 0.7142857142857143)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                limits = {**other, f"minimum_{key}": 0.7142857142857144}
                output = self.tally(*tally, **limits)
                self.assert_outcome(output, "finding", f'label "song": {key} 0.714286')
                self.assertEqual(len(output["reasons"]), 1)

    def test_finding_for_recall_zero_without_a_detection(self):
        event = self.event
        # By hand: 2 reference events and no detection at the threshold: 0 true,
        # 0 false and 2 missed, so recall is 0/2 and precision 0/0 has no value.
        reference = [event(1, 2), event(5, 6)]
        for label, detections in [
            ("no detection", []),
            ("a detection below the threshold", [event(1, 2, score=0.4)]),
        ]:
            with self.subTest(label):
                output = self.evaluate(reference, detections, minimum_recall=0.5)
                self.assert_outcome(
                    output,
                    "finding",
                    'label "song": recall 0.000000 is below minimum_recall 0.500000',
                    "minimum_precision is not declared",
                )
                result = output["labels"]["song"]
                self.assertEqual(self.counts(result), [0, 0, 2])
                self.assertEqual(result["recall"], 0.0)
                self.assertIsNone(result["precision"])
                self.assertIsNone(result["precision_interval"])
                self.assertIsNone(result["f1"])
        # With both minimums declared the precision that has no value is
        # named as well, and the outcome stays a finding.
        output = self.evaluate(
            reference, [], minimum_recall=0.5, minimum_precision=0.5
        )
        self.assert_outcome(
            output,
            "finding",
            "recall 0.000000 is below minimum_recall",
            'label "song": precision is not defined, so minimum_precision was not',
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_finding_for_precision_zero_without_a_reference_event(self):
        event = self.event
        # By hand: 2 detections at the threshold and no reference event: 0 true,
        # 2 false and 0 missed, so precision is 0/2 and recall 0/0 has no value.
        detections = [event(1, 2, score=0.9), event(5, 6, score=0.6)]
        output = self.evaluate([], detections, minimum_precision=0.5)
        self.assert_outcome(
            output,
            "finding",
            'label "song": precision 0.000000 is below minimum_precision 0.500000',
            "minimum_recall is not declared",
        )
        result = output["labels"]["song"]
        self.assertEqual(self.counts(result), [0, 2, 0])
        self.assertEqual(result["precision"], 0.0)
        self.assertIsNone(result["recall"])
        self.assertIsNone(result["recall_interval"])
        self.assertIsNone(result["f1"])
        self.assertIsNone(result["average_precision"])
        output = self.evaluate(
            [], detections, minimum_precision=0.5, minimum_recall=0.5
        )
        self.assert_outcome(
            output,
            "finding",
            "precision 0.000000 is below minimum_precision",
            'label "song": recall is not defined, so minimum_recall was not checked',
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_f1_is_zero_when_nothing_is_true(self):
        # By hand: 0 true, 2 false, 3 missed. Precision 0/2 and recall 0/3
        # have values, and F1 = 2 * 0 / (0 + 2 + 3) = 0.
        result = self.tally(0, 2, 3)["pooled"]
        self.assertEqual(self.counts(result), [0, 2, 3])
        self.assertEqual(
            [result["precision"], result["recall"], result["f1"]], [0.0, 0.0, 0.0]
        )

    def test_undetermined_for_a_minimum_whose_metric_is_null(self):
        event = self.event
        limits = {"minimum_precision": 0.5, "minimum_recall": 0.5}
        # By hand: a song is found, so its precision is 1/1 and its recall 1/1.
        # The only call is a detection below the threshold: no call is detected
        # at the threshold and none is in the reference, so its counts are 0
        # and neither metric of the call has a value.
        reference = [event(1, 2, "song")]
        detections = [event(1, 2, "song", 0.9), event(5, 6, "call", 0.2)]
        output = self.evaluate(reference, detections, **limits)
        self.assert_outcome(
            output,
            "undetermined",
            'label "call": precision is not defined, so minimum_precision was not',
            'label "call": recall is not defined, so minimum_recall was not checked',
        )
        self.assertEqual(len(output["reasons"]), 2)
        call = output["labels"]["call"]
        self.assertEqual(self.counts(call), [0, 0, 0])
        for key in self.RESULT_KEYS[3:]:
            self.assertIsNone(call[key], key)
        # The numbers of the other label are still returned.
        self.assertEqual(output["labels"]["song"]["precision"], 1.0)
        self.assertEqual(output["labels"]["song"]["recall"], 1.0)
        # Reference events without a detection at the threshold: precision
        # has no value. Only its minimum is declared here. By hand: the one
        # song is missed, so recall is 0/1.
        output = self.evaluate(reference, [], minimum_precision=0.5)
        self.assert_outcome(
            output,
            "undetermined",
            'label "song": precision is not defined',
            "minimum_recall is not declared",
        )
        self.assertEqual(len(output["reasons"]), 2)
        self.assertEqual(output["labels"]["song"]["recall"], 0.0)

    def test_undetermined_without_a_minimum(self):
        both = self.case()
        for label, drop, reasons in [
            ("no minimum precision", ["minimum_precision"], ["minimum_precision is"]),
            ("no minimum recall", ["minimum_recall"], ["minimum_recall is"]),
            (
                "neither",
                ["minimum_precision", "minimum_recall"],
                ["minimum_precision is not declared", "minimum_recall is not declared"],
            ),
        ]:
            absent = {key: value for key, value in both.items() if key not in drop}
            null = dict(both, **dict.fromkeys(drop))
            for form, data in (("absent", absent), ("null", null)):
                with self.subTest(label, form=form):
                    output = run(self.NAME, **data)
                    if drop == ["minimum_precision"]:
                        # The recall of the calls is still below its minimum.
                        self.assert_outcome(output, "finding", *reasons)
                        self.assertEqual(len(output["reasons"]), 2)
                    else:
                        self.assert_outcome(output, "undetermined", *reasons)
                        self.assertEqual(len(output["reasons"]), len(drop))
                    # The numbers are those of the worked example.
                    self.assertEqual(self.counts(output["pooled"]), [3, 1, 1])
                    self.assertEqual(output["labels"]["song"]["f1"], 0.8)

    def test_undetermined_when_both_lists_are_empty(self):
        # By construction: there is no event, so every count is 0 and no metric
        # has a value.
        output = self.evaluate([], [], minimum_precision=0.5, minimum_recall=0.5)
        self.assert_outcome(output, "undetermined", "both empty")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["labels"], {})
        self.assertEqual(output["recordings"], {})
        self.assertEqual(output["pooled"], self.result(0, 0, 0, *[None] * 6))
        output = self.evaluate([], [])
        self.assert_outcome(
            output, "undetermined", "both empty", "minimum_precision", "minimum_recall"
        )
        self.assertEqual(len(output["reasons"]), 3)

    def test_either_list_may_be_empty(self):
        event = self.event
        limits = {"minimum_precision": 0.5, "minimum_recall": 0.5}
        # By hand: one reference event and no detection is 1 missed, recall 0/1.
        # One detection and no reference event is 1 false, precision 0/1.
        output = self.evaluate([event(1, 2)], [], **limits)
        self.assert_outcome(output, "finding", "recall 0.000000")
        self.assertEqual(self.counts(output["pooled"]), [0, 0, 1])
        output = self.evaluate([], [event(1, 2, score=0.9)], **limits)
        self.assert_outcome(output, "finding", "precision 0.000000")
        self.assertEqual(self.counts(output["pooled"]), [0, 1, 0])

    def test_precedence_of_a_finding_over_a_null_metric(self):
        event = self.event
        # By hand: the song has 1 true and 1 missed: recall 1/2, below 0.6. The
        # call is detected and has no reference event, so its recall has no
        # value. Its precision 0/1 is a finding as well.
        reference = [event(1, 2, "song"), event(5, 6, "song")]
        detections = [event(1, 2, "song", 0.9), event(8, 9, "call", 0.9)]
        output = self.evaluate(
            reference, detections, minimum_precision=0.6, minimum_recall=0.6
        )
        self.assert_outcome(
            output,
            "finding",
            'label "song": recall 0.500000 is below minimum_recall 0.600000',
            'label "call": precision 0.000000 is below minimum_precision 0.600000',
            'label "call": recall is not defined, so minimum_recall was not checked',
        )
        self.assertEqual(len(output["reasons"]), 3)
        # With the call detected below the threshold only, neither of its
        # metrics has a value. The finding of the song still decides.
        detections = [event(1, 2, "song", 0.9), event(8, 9, "call", 0.1)]
        output = self.evaluate(
            reference, detections, minimum_precision=0.6, minimum_recall=0.6
        )
        self.assert_outcome(
            output,
            "finding",
            'label "song": recall 0.500000',
            'label "call": precision is not defined',
            'label "call": recall is not defined',
        )
        self.assertEqual(len(output["reasons"]), 3)
        # A finding comes first in the reasons.
        self.assertIn("is below", output["reasons"][0])

    def test_malformed_events(self):
        event = self.event
        good = event(1, 2, score=0.9)
        for label, bad in [
            ("start equal to end", dict(good, end_s=1)),
            ("start above end", dict(good, start_s=3)),
            ("a time as text", dict(good, start_s="1.0")),
            ("a time that is null", dict(good, end_s=None)),
            ("a time that is a boolean", dict(good, start_s=True)),
            ("a time that is not a number", dict(good, end_s=math.nan)),
            ("an infinite time", dict(good, end_s=math.inf)),
            ("a label that is null", dict(good, label=None)),
            ("a label that is a number", dict(good, label=3)),
            ("an empty label", dict(good, label="")),
            ("a blank label", dict(good, label="  ")),
            ("a recording that is null", dict(good, recording=None)),
            ("a blank recording", dict(good, recording=" ")),
            ("an event that is a list", ["a.wav", 1, 2, "song"]),
            ("an event that is null", None),
        ]:
            for key in ("reference", "detections"):
                with self.subTest(label, key=key):
                    data = self.case(**{key: [good, bad]})
                    with self.assertRaises(ValueError):
                        run(self.NAME, **data)
        for missing in REQUIRED_EVENT_KEYS:
            for key in ("reference", "detections"):
                with self.subTest(missing=missing, key=key):
                    bad = {k: v for k, v in good.items() if k != missing}
                    with self.assertRaises(KeyError):
                        run(self.NAME, **self.case(**{key: [good, bad]}))

    def test_malformed_scores(self):
        good = self.event(1, 2, score=0.9)
        without = self.event(1, 2)
        with self.assertRaises(KeyError):
            run(self.NAME, **self.case(detections=[good, without]))
        for label, score in [
            ("null", None),
            ("text", "0.9"),
            ("a boolean", True),
            ("not a number", math.nan),
            ("infinite", math.inf),
            ("a list", [0.9]),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(detections=[dict(good, score=score)]))
        # A reference event may carry a score, which takes no part.
        output = run(self.NAME, **self.case(reference=[dict(good, score=None)]))
        self.assert_form(output)

    def test_optional_event_keys_take_no_part_and_are_checked(self):
        # By construction: one reference event and one detection at the same
        # time, so one true positive whatever the other keys hold. The events
        # are as annotation-format-conversion writes them, with all nine keys,
        # and they differ in the channel and in the frequency bounds.
        marked = dict(self.event(1, 2), low_hz=2000.0, high_hz=6000.0, channel=1)
        marked.update(score=None, source_row=2)
        found = dict(self.event(1, 2, score=0.9), low_hz=100, high_hz=None)
        found.update(channel=2, source_row=None)
        self.assertEqual(sorted(marked), sorted(EVENT_KEYS))
        self.assertEqual(sorted(found), sorted(EVENT_KEYS))
        output = self.evaluate([marked], [found])
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        # A reference event may carry a score that is a number.
        output = self.evaluate([dict(marked, score=0.4)], [found])
        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
        for key, label, value in [
            ("low_hz", "text", "abc"),
            ("low_hz", "a boolean", True),
            ("high_hz", "not a number", math.nan),
            ("high_hz", "infinite", math.inf),
            ("high_hz", "a list", [6000]),
            ("channel", "a list", [1]),
            ("source_row", "a list", [2]),
            ("source_row", "an object", {"row": 2}),
        ]:
            for name, good in (("reference", marked), ("detections", found)):
                with self.subTest(key=key, value=label, events=name):
                    data = self.case(**{name: [good, dict(good, **{key: value})]})
                    with self.assertRaisesRegex(ValueError, f"^{name} 2: {key} must"):
                        run(self.NAME, **data)
        for label, value in [("text", "0.4"), ("not a number", math.nan)]:
            with self.subTest("a score on a reference event", value=label):
                data = self.case(reference=[dict(marked, score=value)])
                with self.assertRaisesRegex(ValueError, "^reference 1: score must"):
                    run(self.NAME, **data)

    def test_a_whole_number_may_be_written_as_a_float(self):
        # SKILL.md: a channel and a source row are whole numbers from 0 to
        # 1e15, and one may be written with a decimal point or an exponent,
        # as pandas writes a column that also holds nulls. By construction
        # one reference event and one detection at the same time: one true
        # positive, whatever the two keys hold. By hand: 1e15 is the float of
        # 10**15, the last number of the range, and 1e16 and 10**15 + 1 are
        # the first ones outside it; 1.5 and 0.5 have a fraction; -0.0 is 0.
        marked = dict(self.event(1, 2), channel=1, source_row=2)
        found = dict(self.event(1, 2, score=0.9), channel=1, source_row=2)
        whole = [0, 1, 10**15, 0.0, -0.0, 1.0, 2.0, 12.0, 1e15, 2e3]
        other = [
            ("a fraction", 1.5),
            ("a fraction below one", 0.5),
            ("a boolean", True),
            ("a boolean", False),
            ("text", "1"),
            ("text with a point", "1.0"),
            ("not a number", math.nan),
            ("infinite", math.inf),
            ("negative and infinite", -math.inf),
            ("a negative float", -1.0),
            ("a negative whole number", -1),
            ("a float above the range", 1e16),
            ("the first whole number above the range", 10**15 + 1),
            ("the next float above the range", math.nextafter(1e15, math.inf)),
        ]
        self.assertEqual(math.nextafter(1e15, math.inf), 1e15 + 0.125)
        for key in ("channel", "source_row"):
            for name, good in (("reference", marked), ("detections", found)):
                for value in whole:
                    with self.subTest(key=key, events=name, whole=value):
                        data = self.case(reference=[marked], detections=[found])
                        data[name] = [dict(good, **{key: value})]
                        output = run(self.NAME, **data)
                        self.assertEqual(self.counts(output["pooled"]), [1, 0, 0])
                for label, value in other:
                    with self.subTest(key=key, events=name, value=label):
                        data = self.case(**{name: [good, dict(good, **{key: value})]})
                        message = f"{name} 2: {key} must be a whole number"
                        message += " from 0 to 1e15"
                        with self.assertRaises(ValueError) as caught:
                            run(self.NAME, **data)
                        self.assertEqual(str(caught.exception), message)
        # The command reads 1.0 from a file as the float that it is.
        text = json.dumps(self.case(reference=[marked], detections=[found]))
        self.assertEqual(text.count('"channel": 1,'), 2)
        text = text.replace('"channel": 1,', '"channel": 1.0,')
        text = text.replace('"source_row": 2', '"source_row": 2.0')
        self.assertIs(type(json.loads(text)["reference"][0]["source_row"]), float)
        result = self.command_on(text)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["pooled"]["true_positives"], 1)
        result = self.command_on(text.replace('"channel": 1.0,', '"channel": 1.5,', 1))
        message = "reference 1: channel must be a whole number from 0 to 1e15"
        self.assertEqual(result.stderr, f"Input error: {message}\n")

    def test_malformed_lists(self):
        for key in ("reference", "detections"):
            for label, value in [
                ("null", None),
                ("an object", {"1": self.event(1, 2, score=0.9)}),
                ("text", "events"),
                ("a number", 3),
            ]:
                with self.subTest(label, key=key):
                    with self.assertRaises(ValueError):
                        run(self.NAME, **self.case(**{key: value}))

    def test_malformed_match(self):
        tolerances = {"onset_tolerance_s": 0.2, "offset_tolerance_s": 0.2}
        for label, match in [
            ("an unknown method", {"method": "overlap", "threshold": 0.5}),
            ("a method that is null", {"method": None, "threshold": 0.5}),
            ("a method that is a list", {"method": ["iou"], "threshold": 0.5}),
            ("a method in capitals", {"method": "IoU", "threshold": 0.5}),
            ("null", None),
            ("text", "iou"),
            ("a list", ["iou", 0.5]),
            ("a threshold of zero", {"method": "iou", "threshold": 0}),
            ("a negative threshold", {"method": "iou", "threshold": -0.5}),
            ("a threshold above one", {"method": "iou", "threshold": 1.5}),
            ("a threshold as text", {"method": "iou", "threshold": "0.5"}),
            ("a threshold that is null", {"method": "iou", "threshold": None}),
            ("a threshold that is a boolean", {"method": "iou", "threshold": True}),
            (
                "a negative tolerance",
                {"method": "onset_offset", **tolerances, "onset_tolerance_s": -0.1},
            ),
            (
                "a tolerance that is null",
                {"method": "onset_offset", **tolerances, "offset_tolerance_s": None},
            ),
            (
                "an infinite tolerance",
                {"method": "onset_offset", **tolerances, "onset_tolerance_s": math.inf},
            ),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(match=match))
        for label, match in [
            ("no method", {"threshold": 0.5}),
            ("no threshold", {"method": "iou"}),
            ("no onset tolerance", {"method": "onset_offset", "offset_tolerance_s": 1}),
            ("no offset tolerance", {"method": "onset_offset", "onset_tolerance_s": 1}),
            ("the key of the other method", {"method": "onset_offset", "threshold": 1}),
        ]:
            with self.subTest(label):
                with self.assertRaises(KeyError):
                    run(self.NAME, **self.case(match=match))

    def test_malformed_settings(self):
        for key, values in [
            ("score_threshold", [None, "0.5", True, math.nan, math.inf, [0.5]]),
            ("confidence_level", [None, "0.95", True, 0, 1, 95, -0.5, math.nan]),
            ("minimum_precision", ["0.5", True, 0, -0.1, 1.01, 80, math.nan, [0.5]]),
            ("minimum_recall", ["0.5", False, 0, -0.1, 1.01, 80, math.inf, {}]),
        ]:
            for value in values:
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        run(self.NAME, **self.case(**{key: value}))
        # A minimum of the wrong kind is malformed even when no label exists.
        with self.assertRaises(ValueError):
            self.evaluate([], [], minimum_precision=2, minimum_recall=0.5)

    def test_missing_required_keys(self):
        required = "reference detections match score_threshold confidence_level"
        self.assert_requires(*required.split())

    def command_on(self, text):
        """Run the command on a file that holds the text and return the result."""
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_text(text, encoding="utf-8")
            return command(self.NAME, str(file))

    def test_numbers_and_keys_are_read_as_they_were_written(self):
        analyze = load(self.NAME)
        read = analyze.__globals__["load"]  # The helper's own reader of JSON text.
        tolerances = {"onset_tolerance_s": 0.2, "offset_tolerance_s": 0.2}
        data = self.case(match=dict(tolerances, method="onset_offset", threshold=0.5))
        data["reference"][0].update(low_hz=100, high_hz=200, score=0.5)
        keys = "start_s end_s low_hz high_hz score".split()
        places = [("reference", 0, key) for key in keys]
        places += [("detections", 0, key) for key in ("start_s", "end_s", "score")]
        places += [("match", key) for key in (*tolerances, "threshold")]
        places += [(key,) for key in "score_threshold confidence_level".split()]
        places += [(key,) for key in ("minimum_precision", "minimum_recall")]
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
        # A key that one object holds twice, in an event, in the match rule
        # and in the input itself. json.loads alone keeps the second value.
        text = json.dumps(self.case())
        for label, once, twice in [
            ("an event", '"label": "song"', '"label": "call", "label": "song"'),
            ("the match rule", '"method": "iou"', '"method": "iou", "method": "iou"'),
            ("the input", '"minimum_recall"', '"minimum_recall": 1, "minimum_recall"'),
        ]:
            with self.subTest(label):
                self.assertIn(once, text)
                repeated = text.replace(once, twice, 1)
                self.assertEqual(json.loads(repeated), self.case())
                message = "^an object holds one key twice$"
                with self.assertRaisesRegex(ValueError, message):
                    read(repeated)
        # The command reads its file that way, and says so in one line.
        for label, changed, message in [
            ("a repeated key", repeated, "an object holds one key twice"),
            (
                "a number that a float reads as 0",
                text.replace('"start_s": 1.0', '"start_s": -1e-400', 1),
                "a float does not hold the number -1e-400: 15 digits at most",
            ),
            (
                "a label of half a surrogate pair",
                text.replace('"label": "song"', '"label": "\\ud800"', 1),
                "reference 1: label: character 1 of 1, U+D800, is no part of a name",
            ),
        ]:
            with self.subTest(label):
                self.assertNotEqual(changed, text)
                result = self.command_on(changed)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, f"Input error: {message}\n")

    def test_command_reports_malformed_input(self):
        # By construction: the first and only detection ends before it starts.
        data = self.case(detections=[self.event(3, 2, score=0.9)])
        self.assert_command_rejects(data, "detections 1: start_s must be below end_s")
