"""Tests for the pseudoreplication-audit skill.

Every expected number carries a comment that names its route: by hand from
the sums of squares, or the float nearest to a fraction written here. The
scaffold is in tests/test_input_checks.py.
"""

import json
import math
import random
import tempfile
import unicodedata
from fractions import Fraction
from pathlib import Path

from test_input_checks import (
    REAL_NAMES,
    SKILLS,
    InputCheckTests,
    command,
    example_input,
    example_output,
    fault_text,
    generated_texts,
    is_name,
    module,
    run,
)


SUMMARY = (
    "Name the independent unit and the effective sample size of nested observations."
)


def rows_of(pairs, **extra):
    """Return an input whose one level is the individual and whose response is value."""
    data = {
        "levels": ["individual"],
        "unit": "individual",
        "response": "value",
        "observations": [
            {"individual": name, "value": value} for name, value in pairs
        ],
    }
    data.update(extra)
    return data


class PseudoreplicationAuditTests(InputCheckTests):
    """Independent units and the effective sample size of nested observations."""

    NAME = "pseudoreplication-audit"
    OUTPUT_KEYS = (
        "outcome reasons unit level_counts observation_count unit_count "
        "cluster_size_mean group_size_n0 icc design_effect effective_n "
        "top_unit top_count top_share test_n"
    ).split()

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand. Individuals a, b and c have responses 1, 1, 1; 2, 2; and 4.
        # N = 6, k = 3, grand mean 11/6.
        # SSA = 3 * (1 - 11/6)^2 + 2 * (2 - 11/6)^2 + (4 - 11/6)^2
        #     = (3 * 25 + 2 * 1 + 169) / 36 = 246/36 = 41/6.
        # SSW = 0, so the repeatability is 1.
        # n0 = (1/2) * (6 - (9 + 4 + 1) / 6) = (1/2) * (6 - 7/3) = 11/6.
        # The design effect uses m = N/k = 2, not n0: 1 + (2 - 1) * 1 = 2.
        # effective_n = 6/2 = 3. The top share is 3/6 = 1/2.
        # test_n 6 is larger than 3 units. The share equals 0.5 and
        # effective_n equals 3, so neither of those limits fails.
        data = example_input(self.NAME)
        output = run(self.NAME, **data)
        expected = {
            "outcome": "finding",
            "reasons": ['test_n 6 is larger than the 3 units at level "individual"'],
            "unit": "individual",
            "level_counts": [{"level": "individual", "count": 3}],
            "observation_count": 6,
            "unit_count": 3,
            "cluster_size_mean": float(Fraction(2, 1)),
            "group_size_n0": float(Fraction(11, 6)),
            "icc": float(Fraction(1, 1)),
            "design_effect": float(Fraction(2, 1)),
            "effective_n": float(Fraction(3, 1)),
            "top_unit": ["a"],
            "top_count": 3,
            "top_share": float(Fraction(1, 2)),
            "test_n": 6,
        }
        self.assert_outcome(output, "finding", expected["reasons"][0])
        self.assertEqual(output, expected)
        self.assertEqual(output, example_output(self.NAME))

    def test_balanced_repeatability_can_pass(self):
        # By hand. a is 0, 2 (mean 1) and b is 4, 6 (mean 5). Grand mean 3.
        # SSA = 2 * (1 - 3)^2 + 2 * (5 - 3)^2 = 16. SSW = 4 * 1^2 = 4.
        # MSA = 16, MSW = 2, n0 = 2.
        # ICC = (16 - 2) / (16 + (2 - 1) * 2) = 14/18 = 7/9.
        # m = 2, design effect = 1 + 7/9 = 16/9, effective_n = 4 / (16/9) = 9/4.
        # test_n equals the 2 units, the share 2/4 equals 0.5, and 9/4 is not
        # below 2, so the outcome is pass.
        output = run(
            self.NAME,
            **rows_of([("a", 0), ("a", 2), ("b", 4), ("b", 6)], test_n=2, max_top_share=0.5, min_effective_n=2),
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["icc"], float(Fraction(7, 9)))
        self.assertEqual(output["design_effect"], float(Fraction(16, 9)))
        self.assertEqual(output["effective_n"], float(Fraction(9, 4)))
        self.assertEqual(output["group_size_n0"], 2.0)
        self.assertEqual(output["cluster_size_mean"], 2.0)
        self.assertEqual(output["top_share"], 0.5)

    def test_a_level_in_a_reason_is_written_as_json(self):
        # The quotes show where the name ends, whatever the name holds.
        level = 'the "bird" \\ é'
        output = run(
            self.NAME,
            levels=[level],
            unit=level,
            response="v",
            observations=[{level: "a", "v": 1}, {level: "b", "v": 2}],
            test_n=3,
        )
        self.assertEqual(
            output["reasons"][0],
            'test_n 3 is larger than the 2 units at level "the \\"bird\\" \\\\ é"',
        )
        self.assertEqual(output["unit"], level)

    def test_unequal_units_use_n0_and_not_the_mean_size(self):
        # By hand. a is 0, 2, 1, 5 (mean 2), b is 4, 7 (mean 11/2), c is 3.
        # N = 7, k = 3, the sum is 22.
        # SSA = 8^2/4 + 11^2/2 + 3^2 - 22^2/7 = 171/2 - 484/7 = 229/14.
        # SSW = (4 + 0 + 1 + 9) + 2 * (3/2)^2 = 37/2.
        # MSA = 229/28, MSW = (37/2) / 4 = 37/8.
        # n0 = (1/2) * (7 - (16 + 4 + 1) / 7) = 2, below N/k = 7/3.
        # ICC = (229/28 - 37/8) / (229/28 + 37/8) = (458 - 259) / (458 + 259)
        #     = 199/717. With 7/3 in place of n0 it would be 0.2477.
        # Design effect = 1 + (7/3 - 1) * 199/717 = 2947/2151, and
        # effective_n = 7 * 2151/2947 = 2151/421.
        rows = [("a", 0), ("a", 2), ("a", 1), ("a", 5), ("b", 4), ("b", 7), ("c", 3)]
        output = run(self.NAME, **rows_of(rows, test_n=3, max_top_share=0.6, min_effective_n=5))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["group_size_n0"], 2.0)
        self.assertEqual(output["icc"], float(Fraction(199, 717)))
        self.assertEqual(output["design_effect"], float(Fraction(2947, 2151)))
        self.assertEqual(output["effective_n"], float(Fraction(2151, 421)))

    def test_repeatability_of_zero_leaves_the_design_effect_at_one(self):
        # By hand. a is 0, 2 (mean 1) and b is 0, 0 (mean 0). Grand mean 1/2.
        # SSA = 2 * (1/2)^2 + 2 * (1/2)^2 = 1. SSW = 1 + 1 = 2.
        # MSA = 1, MSW = 1, n0 = 2. ICC = (1 - 1) / (1 + 1) = 0.
        # m = 2, design effect = 1, effective_n = 4.
        output = run(
            self.NAME,
            **rows_of(
                [("a", 0), ("a", 2), ("b", 0), ("b", 0)],
                test_n=2,
                max_top_share=0.5,
                min_effective_n=4,
            ),
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["icc"], 0.0)
        self.assertEqual(output["design_effect"], 1.0)
        self.assertEqual(output["effective_n"], 4.0)

    def test_share_and_effective_sample_size_each_make_a_finding(self):
        # By hand, three units with responses 1, 1, 1; 2; and 3. SSW = 0, so
        # the repeatability is 1. m = 5/3, design effect = 5/3, and
        # effective_n = 5 / (5/3) = 3. The top share is 3/5.
        share = run(
            self.NAME,
            **rows_of(
                [("a", 1), ("a", 1), ("a", 1), ("b", 2), ("c", 3)],
                test_n=3,
                max_top_share=0.5,
                min_effective_n=1,
            ),
        )
        self.assert_outcome(
            share,
            "finding",
            "top_share 0.600000 exceeds max_top_share 0.500000",
        )
        self.assertEqual(share["effective_n"], float(Fraction(3, 1)))
        self.assertEqual(len(share["reasons"]), 1)
        # The balanced case above has effective_n 9/4. A minimum of 3 is above it.
        low = run(
            self.NAME,
            **rows_of(
                [("a", 0), ("a", 2), ("b", 4), ("b", 6)],
                test_n=2,
                max_top_share=0.5,
                min_effective_n=3,
            ),
        )
        self.assert_outcome(
            low,
            "finding",
            "effective_n 2.250000 is below min_effective_n 3.000000",
        )
        self.assertEqual(len(low["reasons"]), 1)

    def test_a_limit_that_prints_like_the_share_can_still_fail(self):
        # By hand. Three units of two equal responses each: means 0, 3 and 6,
        # grand mean 3. SSA = 2 * 9 + 2 * 9 = 36, SSW = 0, so the repeatability
        # is 1. m = 2, design effect = 2, effective_n = 3. The top share is
        # 2/6 = 1/3. The limit 0.333333 is 333333/1000000, which is below 1/3.
        # Both print as 0.333333 at six decimals, and the share still exceeds it.
        output = run(
            self.NAME,
            **rows_of(
                [("a", 0), ("a", 0), ("b", 3), ("b", 3), ("c", 6), ("c", 6)],
                test_n=3,
                max_top_share=0.333333,
                min_effective_n=1,
            ),
        )
        self.assert_outcome(
            output,
            "finding",
            "top_share 0.333333 exceeds max_top_share 0.333333",
        )
        self.assertEqual(output["top_share"], float(Fraction(1, 3)))
        self.assertGreater(Fraction(1, 3), Fraction("0.333333"))

    def test_missing_limits_are_undetermined_and_a_large_test_n_still_wins(self):
        bare = run(self.NAME, **rows_of([("a", 0), ("a", 2), ("b", 4), ("b", 6)]))
        self.assert_outcome(bare, "undetermined", "test_n is not declared")
        self.assertEqual(bare["icc"], float(Fraction(7, 9)))
        self.assertEqual(bare["effective_n"], float(Fraction(9, 4)))
        self.assertIsNone(bare["test_n"])
        # The worked example without either numeric limit: one finding, then
        # the two checks that were not declared. The repeatability is defined.
        data = example_input(self.NAME)
        del data["max_top_share"]
        del data["min_effective_n"]
        output = run(self.NAME, **data)
        self.assertEqual(
            output["reasons"],
            [
                'test_n 6 is larger than the 3 units at level "individual"',
                "max_top_share is not declared, so top_share was not judged",
                "min_effective_n is not declared, so effective_n was not judged",
            ],
        )
        self.assertEqual(output["outcome"], "finding")
        # null is the same as an absent key.
        again = dict(example_input(self.NAME))
        again["max_top_share"] = None
        again["min_effective_n"] = None
        self.assertEqual(self.analyze(again), output)

    def test_undefined_and_negative_repeatability(self):
        one = run(
            self.NAME,
            **rows_of([("a", 1), ("a", 1)], test_n=1, max_top_share=1, min_effective_n=1),
        )
        self.assert_outcome(one, "undetermined", "fewer than 2 units")
        self.assertIsNone(one["group_size_n0"])
        self.assertIsNone(one["icc"])
        self.assertIsNone(one["design_effect"])
        self.assertIsNone(one["effective_n"])
        self.assertEqual(one["cluster_size_mean"], 2.0)
        # Two singletons. n0 = (2 - (1 + 1) / 2) / 1 = 1. The within sum of
        # squares has no degree of freedom.
        singles = run(
            self.NAME,
            **rows_of([("a", 1), ("b", 4)], test_n=2, max_top_share=1, min_effective_n=1),
        )
        self.assert_outcome(singles, "undetermined", "every unit has one observation")
        self.assertEqual(singles["group_size_n0"], 1.0)
        self.assertIsNone(singles["icc"])
        # a is 5, 5 and b is 5. SSA = 0 and SSW = 0.
        # n0 = 3 - (4 + 1) / 3 = 4/3.
        flat = run(
            self.NAME,
            **rows_of(
                [("a", 5), ("a", 5), ("b", 5)],
                test_n=2,
                max_top_share=1,
                min_effective_n=1,
            ),
        )
        self.assert_outcome(flat, "undetermined", "the response does not vary")
        self.assertEqual(flat["group_size_n0"], float(Fraction(4, 3)))
        self.assertIsNone(flat["effective_n"])
        # By hand. a is 0, 10 and b is 10, 0. Both means are 5, so SSA = 0.
        # SSW = 4 * 5^2 = 100. MSA = 0, MSW = 50, n0 = 2.
        # ICC = (0 - 50) / (0 + 50) = -1. The design effect is not applied.
        negative = run(
            self.NAME,
            **rows_of(
                [("a", 0), ("a", 10), ("b", 10), ("b", 0)],
                test_n=2,
                max_top_share=0.5,
                min_effective_n=1,
            ),
        )
        self.assert_outcome(negative, "undetermined", "icc -1.000000 is below 0")
        self.assertEqual(negative["icc"], -1.0)
        self.assertEqual(negative["group_size_n0"], 2.0)
        self.assertEqual(negative["cluster_size_mean"], 2.0)
        self.assertIsNone(negative["design_effect"])
        self.assertIsNone(negative["effective_n"])
        self.assertEqual(negative["outcome"], "undetermined")

    def test_the_same_name_under_two_sites_is_two_units(self):
        # By hand. east/a once, west/a twice and west/b once, responses 1, 1, 1
        # and 4. Three units, not two individuals. SSW = 0, so the repeatability
        # is 1. n0 = (4 - (1 + 4 + 1) / 4) / 2 = (4 - 3/2) / 2 = 5/4.
        # m = 4/3, which is above n0. Design effect = 4/3. effective_n = 3.
        # The top path is west/a, with share 2/4 = 1/2.
        observations = [
            {"individual": "a", "site": "east", "value": 1},
            {"value": 1, "individual": "a", "site": "west"},
            {"site": "west", "individual": "a", "value": 1},
            {"site": "west", "value": 4, "individual": "b"},
        ]
        output = run(
            self.NAME,
            levels=["site", "individual"],
            unit="individual",
            response="value",
            observations=observations,
            test_n=3,
            max_top_share=0.5,
            min_effective_n=3,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["unit_count"], 3)
        self.assertEqual(
            output["level_counts"],
            [
                {"level": "site", "count": 2},
                {"level": "individual", "count": 3},
            ],
        )
        self.assertEqual(output["group_size_n0"], float(Fraction(5, 4)))
        self.assertEqual(output["cluster_size_mean"], float(Fraction(4, 3)))
        self.assertLess(output["group_size_n0"], output["cluster_size_mean"])
        self.assertEqual(output["icc"], 1.0)
        self.assertEqual(output["design_effect"], float(Fraction(4, 3)))
        self.assertEqual(output["effective_n"], 3.0)
        self.assertEqual(output["top_unit"], ["west", "a"])
        self.assertEqual(output["top_count"], 2)
        self.assertEqual(output["top_share"], 0.5)

    def test_order_does_not_change_the_result_and_a_tie_follows_the_name(self):
        data = example_input(self.NAME)
        order = list(data["observations"])
        random.Random(1).shuffle(order)
        shuffled = dict(data, observations=order)
        self.assertEqual(self.analyze(data), self.analyze(shuffled))
        # Both units have two observations. b is listed first. The tie keeps a,
        # which is first by code point. Responses are constant inside each unit,
        # so the repeatability is 1, m = 2, the design effect is 2 and
        # effective_n is 2. The share is 1/2.
        tied = rows_of(
            [("b", 1), ("b", 1), ("a", 2), ("a", 2)],
            test_n=2,
            max_top_share=0.5,
            min_effective_n=2,
        )
        output = self.analyze(tied)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["top_unit"], ["a"])
        self.assertEqual(output["top_count"], 2)

    def test_composed_and_decomposed_accents_are_one_unit(self):
        composed, decomposed = "\u00e9", "e\u0301"
        output = run(
            self.NAME,
            **rows_of([(decomposed, 1), (composed, 1), ("b", 4)], test_n=2, max_top_share=1, min_effective_n=1),
        )
        self.assertEqual(output["unit_count"], 2)
        self.assertEqual(output["top_unit"], [composed])
        self.assertEqual(output["top_count"], 2)

    def test_names_that_differ_only_by_spaces_are_refused(self):
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            run(self.NAME, **rows_of([("a b", 1), ("a  b", 2)]))
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            run(
                self.NAME,
                levels=["a b", "a  b"],
                unit="a b",
                response="value",
                observations=[{"a b": "x", "a  b": "y", "value": 1}],
            )

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for label in ("a ", "\u00ad"):
            what = "observation 1: individual"
            with self.subTest(label=label):
                message = fault_text(what, label)
                with self.assertRaises(ValueError) as caught:
                    run(self.NAME, **rows_of([(label, 1)]))
                self.assertEqual(str(caught.exception), message)

    def test_real_names_are_accepted_and_counted(self):
        self.assertEqual(len(REAL_NAMES), 5)
        labels = [(name, 1) for name in REAL_NAMES.values()]
        output = run(self.NAME, **rows_of(labels, test_n=5, max_top_share=1, min_effective_n=1))
        self.assertEqual(output["unit_count"], 5)
        self.assertEqual(output["observation_count"], 5)
        analyze = self.analyze
        for label, name in REAL_NAMES.items():
            with self.subTest(name=label):
                data = {
                    "levels": [name],
                    "unit": name,
                    "response": "value",
                    "observations": [{name: "a", "value": 1}, {name: "b", "value": 2}],
                    "test_n": 2,
                    "max_top_share": 1,
                    "min_effective_n": 1,
                }
                found = analyze(data)
                self.assertEqual(found["unit"], name)
                self.assertEqual(found["unit_count"], 2)

    def test_generated_names_follow_the_text_rule(self):
        analyze = self.analyze
        texts = generated_texts(200, seed=71)
        texts += ["a" * 1000, "a" * 1001, "e\u0301" * 1000, "e\u0301" * 1001]
        names = refused = 0
        for text in texts:
            name = unicodedata.normalize("NFC", text)
            spellings = (
                text,
                name,
                unicodedata.normalize("NFD", text),
            )
            if not is_name(name):
                refused += 1
                for spelling in spellings:
                    with self.subTest(refused=spelling[:24], length=len(spelling)):
                        with self.assertRaises(ValueError):
                            analyze(rows_of([(spelling, 1)]))
                continue
            names += 1
            with self.subTest(name=name[:24], length=len(name)):
                output = analyze(rows_of([(text, 1), (spellings[2], 1)]))
                self.assertEqual(output["unit_count"], 1)
                self.assertEqual(output["top_unit"], [name])
        self.assertGreater(names, 40)
        self.assertGreater(refused, 40)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        limits = {"test_n": 2, "max_top_share": 1, "min_effective_n": 1}
        inside_responses = (0, 1e-6, -1e-6, 1e6, -1e6)
        for value in inside_responses:
            with self.subTest(response=value):
                output = analyze(rows_of([("a", value), ("b", value)], **limits))
                self.assertEqual(output["observation_count"], 2)
        outside_responses = (
            math.nextafter(1e-6, 0),
            math.nextafter(-1e-6, 0),
            math.nextafter(1e6, math.inf),
            math.nextafter(-1e6, -math.inf),
            10**400,
            math.inf,
            math.nan,
        )
        for value in outside_responses:
            with self.subTest(response=value):
                with self.assertRaises(ValueError):
                    analyze(rows_of([("a", value)], **limits))
        for value in (True, False, "1"):
            with self.subTest(response=value):
                with self.assertRaises(ValueError):
                    analyze(rows_of([("a", value)], **limits))
        # 1 and 100000 observations are inside. 0 and 100001 are outside.
        self.assertEqual(analyze(rows_of([("a", 1)], test_n=1, max_top_share=1, min_effective_n=1))["observation_count"], 1)
        wide = [("a" if i % 2 == 0 else "b", 1) for i in range(100000)]
        self.assertEqual(
            analyze(rows_of(wide, test_n=2, max_top_share=1, min_effective_n=1))["observation_count"],
            100000,
        )
        with self.assertRaises(ValueError):
            analyze(rows_of([], **limits))
        with self.assertRaises(ValueError):
            analyze(dict(rows_of([("a", 1)]), observations=[None] * 100001))
        levels = [f"L{i}" for i in range(1, 9)]
        row = {level: "a" for level in levels}
        row["value"] = 1
        eight = analyze(
            {
                "levels": levels,
                "unit": "L8",
                "response": "value",
                "observations": [row],
                "test_n": 1,
                "max_top_share": 1,
                "min_effective_n": 1,
            }
        )
        self.assertEqual([item["level"] for item in eight["level_counts"]], levels)
        with self.assertRaises(ValueError):
            analyze(dict(rows_of([("a", 1)]), levels=[]))
        with self.assertRaises(ValueError):
            analyze(dict(rows_of([("a", 1)]), levels=[f"L{i}" for i in range(1, 10)]))
        base = rows_of([("a", 1), ("b", 2)])
        for key, inside, outside in (
            ("max_top_share", (1e-6, 1), (math.nextafter(1e-6, 0), math.nextafter(1.0, 2.0), 10**400)),
            ("min_effective_n", (1e-6, 1e15), (math.nextafter(1e-6, 0), 10**15 + 1, 10**400, math.nan)),
        ):
            for value in inside:
                with self.subTest(key=key, value=value):
                    analyze(dict(base, **{key: value}))
            for value in outside:
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        analyze(dict(base, **{key: value}))
        for value in (1, 10**15, 6.0, 2e1):
            with self.subTest(test_n=value):
                output = analyze(dict(base, test_n=value, max_top_share=1, min_effective_n=1))
                self.assertEqual(output["test_n"], int(value))
        for value in (0, 10**15 + 1, 6.5, 1.5, True, False, 10**400):
            with self.subTest(test_n=value):
                with self.assertRaises(ValueError):
                    analyze(dict(base, test_n=value))

    def test_malformed_input(self):
        self.assert_requires("levels", "unit", "response", "observations")
        analyze = self.analyze
        data = example_input(self.NAME)
        data["levels"] = None
        with self.assertRaises(ValueError):
            analyze(data)
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        with self.assertRaisesRegex(ValueError, "response must not"):
            run(
                self.NAME,
                levels=["individual"],
                unit="individual",
                response="individual",
                observations=[{"individual": "a", "individual_ignored": 1}],
            )
        with self.assertRaisesRegex(ValueError, "unit must be one of the levels"):
            run(self.NAME, **dict(rows_of([("a", 1)]), unit="site"))
        with self.assertRaisesRegex(ValueError, "a level name is repeated"):
            run(
                self.NAME,
                levels=["site", "site"],
                unit="site",
                response="value",
                observations=[{"site": "a", "value": 1}],
            )
        with self.assertRaisesRegex(ValueError, "must be a JSON object"):
            run(self.NAME, **dict(rows_of([("a", 1)]), observations=["a"]))
        with self.assertRaisesRegex(ValueError, "lacks site"):
            run(
                self.NAME,
                levels=["site", "individual"],
                unit="individual",
                response="value",
                observations=[{"individual": "a", "value": 1}],
            )
        # An extra name is ignored. The worked example is unchanged.
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["observations"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        # Two keys that form one name, and a key that is not a name.
        collided = json.loads(json.dumps(base))
        collided["observations"][0]["e\u0301"] = 1
        collided["observations"][0]["\u00e9"] = 2
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)
        spaced = json.loads(json.dumps(base))
        spaced["observations"][0][" a"] = 1
        with self.assertRaises(ValueError):
            analyze(spaced)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(dict(example_input(self.NAME), test_n=0), "test_n")
        usage = command(self.NAME)
        self.assertNotEqual(usage.returncode, 0)
        self.assertEqual(usage.stdout, "")
        self.assertIn("Usage:", usage.stderr)
        missing = command(self.NAME, "no-such-file.json")
        self.assertNotEqual(missing.returncode, 0)
        self.assertEqual(missing.stdout, "")
        self.assertTrue(missing.stderr.startswith("Input error: "), missing.stderr)
        plain = (SKILLS / self.NAME / "examples/input.json").read_bytes()
        mark = b"\xef\xbb\xbf"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_bytes(mark + plain)
            bom = command(self.NAME, str(file))
            self.assertEqual(bom.returncode, 0, bom.stderr)
            self.assertEqual(json.loads(bom.stdout), example_output(self.NAME))
            text = plain.decode("utf-8").rstrip()[:-1] + ', "zz": {"a": 1, "a": 1}}'
            file.write_text(text, encoding="utf-8")
            doubled = command(self.NAME, str(file))
            self.assertNotEqual(doubled.returncode, 0)
            self.assertEqual(doubled.stdout, "")
            self.assertIn("one key twice", doubled.stderr)
        # A response nested 100000 deep is a value of the wrong type. The
        # helper must not walk it, so this raises ValueError rather than
        # RecursionError.
        deep = []
        for _ in range(100000):
            deep = [deep]
        data = example_input(self.NAME)
        data["observations"][0]["value"] = deep
        with self.assertRaises(ValueError):
            self.analyze(data)

    def test_the_output_does_not_grow_with_the_observations(self):
        def size(count):
            data = rows_of(
                [("a" if i % 2 == 0 else "b", i % 5) for i in range(count)],
                test_n=2,
                max_top_share=1,
                min_effective_n=1,
            )
            output = self.analyze(data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(size(80), size(40))
