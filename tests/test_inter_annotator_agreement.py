"""Tests for the inter-annotator-agreement skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import json
import math
import random
import tempfile
import unicodedata
from collections import Counter
from fractions import Fraction
from itertools import permutations
from pathlib import Path

from test_input_checks import (
    REAL_NAMES,
    InputCheckTests,
    command,
    example_input,
    example_output,
    fault_text,
    generated_texts,
    is_name,
    load,
    look_of,
    module,
    run,
)


def exact_alpha(labels):
    """Return Krippendorff's nominal alpha as a fraction, without the helper.

    Return also the observed agreement and the number of items used. Every pair
    of ratings is compared one at a time, as alpha = 1 - Do / De is defined: Do
    counts the pairs within an item that differ, each item divided by its number
    of ratings less one, and De the pairs that differ among all ratings of the
    items used. The helper works from label counts in the agreement form
    instead. Alpha is None where De is 0, and so is the agreement where no item
    has two ratings.
    """
    items = [[x for x in item if x is not None] for item in zip(*labels.values())]
    items = [item for item in items if len(item) >= 2]
    if not items:
        return None, None, 0
    values = [x for item in items for x in item]
    n = len(values)
    observed = sum(
        Fraction(sum(a != b for a, b in permutations(item, 2)), len(item) - 1)
        for item in items
    ) / Fraction(n)
    expected = Fraction(sum(a != b for a, b in permutations(values, 2)), n * (n - 1))
    alpha = 1 - observed / expected if expected else None
    return alpha, 1 - observed, len(items)


class InterAnnotatorAgreementTests(InputCheckTests):
    """Agreement between annotators who labelled the same items.

    Precedence has no test: a finding needs an alpha and a declared minimum, and
    with those nothing is left undetermined.
    """

    NAME = "inter-annotator-agreement"
    AT_AN_END = "is no part of a name at an end of it"
    ALIKE = "differ only in spaces or joiners"
    OUTPUT_KEYS = (
        "outcome reasons alpha cohen_kappa cohen_kappa_reason observed_agreement "
        "disagreeing_pairs items_used items_dropped"
    ).split()
    # The reliability data of sections A, B and C of Krippendorff (2011),
    # "Computing Krippendorff's Alpha-Reliability": one character for each
    # rating, one string for each observer, and a dot for a missing rating.
    BINARY = {"meg": "0100000010", "owen": "1110010000"}
    NOMINAL = {"ben": "aabbdcccedda", "gerry": "babbbccceddd"}
    MISSING = {
        "a": "123321412...",
        "b": "1233224125.3",
        "c": ".3332342251.",
        "d": "12332441251.",
    }
    # Table 1 of Hayes and Krippendorff (2007), "Answering the Call for a
    # Standard Reliability Measure for Coding Data": 40 units, each written as
    # the judgments of observers 1 to 5, with a dot for a missing judgment.
    FORTY_UNITS = (
        "112.2 1101. 2333. .00.0 000.0 000.0 102.1 1.20. 222.2 2111. "
        ".100. 0000. 1222. 33223 111.1 111.1 212.2 1233. 1101. 000.0 "
        "0011. 00.00 2333. 0000. 12.22 0111. 00010 1212. 1122. 112.2 "
        "110.0 2121. 22.22 3222. 222.2 223.2 222.2 22.12 2222. 111.1"
    ).split()
    # Tables 1 and 4 of Artstein and Poesio (2008), "Inter-Coder Agreement for
    # Computational Linguistics": the number of items for each pair of labels,
    # coder A first and coder B second.
    TABLE_1 = {
        ("stat", "stat"): 20,
        ("ireq", "stat"): 20,
        ("stat", "ireq"): 10,
        ("ireq", "ireq"): 50,
    }
    TABLE_4 = {
        ("stat", "stat"): 46,
        ("ireq", "stat"): 6,
        ("ireq", "ireq"): 32,
        ("ireq", "chck"): 6,
        ("chck", "chck"): 10,
    }
    # Six invented clips and three raters. By hand: clip 5 has two ratings, so
    # n = 5 * 3 + 2 = 17 ratings: 10 a, 5 b and 2 c. Matching pairs, each clip
    # divided by its ratings less one: 6 / 2 = 3 for each of clips 1 to 4,
    # 2 / 1 = 2 for clip 5 and 2 / 2 = 1 for clip 6 (a, b, b): 15, so the
    # observed agreement is 15/17. Chance agreement is
    # (10 * 9 + 5 * 4 + 2 * 1) / (17 * 16) = 112/272 = 7/17, and
    # alpha = (15/17 - 7/17) / (1 - 7/17) = 8/10.
    FOUR_FIFTHS = {
        "r1": ["a", "a", "a", "b", "c", "a"],
        "r2": ["a", "a", "a", "b", "c", "b"],
        "r3": ["a", "a", "a", "b", None, "b"],
    }

    @staticmethod
    def ratings(rows):
        """Return rater lists from strings with one character for each rating."""
        return {
            rater: [None if x == "." else x for x in text]
            for rater, text in rows.items()
        }

    @staticmethod
    def from_table(cells):
        """Return the two rater lists that give a contingency table."""
        first, second = [], []
        for (a, b), count in cells.items():
            first += [a] * count
            second += [b] * count
        return {"coder_a": first, "coder_b": second}

    def case(self, **changes):
        """Return the input of the worked example: nine clips and three raters."""
        data = {
            "labels": {
                "rater_a": [
                    "song",
                    "song",
                    "song",
                    "call",
                    "noise",
                    "song",
                    None,
                    "call",
                    "song",
                ],
                "rater_b": [
                    "song",
                    "song",
                    "song",
                    "call",
                    "noise",
                    "song",
                    "song",
                    "noise",
                    None,
                ],
                "rater_c": [
                    "song",
                    "song",
                    "call",
                    "call",
                    "noise",
                    None,
                    "song",
                    None,
                    None,
                ],
            },
            "minimum_alpha": 0.8,
        }
        data.update(changes)
        return data

    def test_worked_example(self):
        # By hand. Clip 9 has one rating and is dropped. That leaves 8 clips and
        # n = 5 * 3 + 3 * 2 = 21 ratings: 12 song, 5 call and 4 noise.
        # Matching pairs, each clip divided by its ratings less one: 6 / 2 = 3
        # for each of clips 1, 2, 4 and 5, where three raters agree; 2 / 2 = 1
        # for clip 3 (song, song, call); 2 / 1 = 2 for each of clips 6 and 7
        # (song, song); 0 for clip 8 (call, noise). That is 17, so the observed
        # agreement is 17/21.
        # Chance agreement: (12 * 11 + 5 * 4 + 4 * 3) / (21 * 20) = 164/420
        # = 41/105.
        # alpha = (17/21 - 41/105) / (1 - 41/105) = (44/105) / (64/105) = 11/16
        # = 0.6875, below the declared 0.8.
        # Rating pairs that differ: each song of clip 3 with its call, which is
        # 2, and the call of clip 8 with its noise, which is 1.
        data = example_input(self.NAME)
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output,
            {
                "outcome": "finding",
                "reasons": ["alpha 0.687500 is below minimum_alpha 0.800000"],
                "alpha": 0.6875,
                "cohen_kappa": None,
                "cohen_kappa_reason": "3 raters: Cohen's kappa is defined for two",
                "observed_agreement": 17 / 21,
                "disagreeing_pairs": [["call", "song", 2], ["call", "noise", 1]],
                "items_used": 8,
                "items_dropped": 1,
            },
        )
        # The committed output was written from the same derivation.
        self.assertEqual(example_output(self.NAME), output)

    def test_published_alpha_examples(self):
        # Published examples: Krippendorff (2011) prints each alpha to three
        # decimals. The fraction is the expression printed with it, worked by
        # hand.
        for label, rows, exact, published in [
            # Section A: 1 - (20 - 1) * 4 / (14 * 6) = 1 - 76/84 = 2/21.
            ("binary", self.BINARY, Fraction(2, 21), 0.095),
            # Section B: (23 * 18 - 104) / (24 * 23 - 104) = 310/448, where
            # 104 = 4 * 3 + 6 * 5 + 6 * 5 + 6 * 5 + 2 * 1.
            ("two observers", self.NOMINAL, Fraction(155, 224), 0.692),
            # Section C: (39 * 32 - 344) / (40 * 39 - 344) = 904/1216, where
            # 344 = 9 * 8 + 13 * 12 + 10 * 9 + 5 * 4 + 3 * 2.
            ("missing data", self.MISSING, Fraction(113, 152), 0.743),
        ]:
            with self.subTest(label):
                output = run(self.NAME, labels=self.ratings(rows))
                self.assertEqual(round(output["alpha"], 3), published)
                self.assertEqual(output["alpha"], float(exact))

    def test_published_example_with_missing_ratings(self):
        # Section C of Krippendorff (2011): 4 observers, 12 units and 7 of the
        # 48 values missing. Unit 12 holds a lone value and "does not add to
        # this account", which leaves n = 40 pairable values in 11 units. The
        # diagonal of the printed coincidence matrix sums to
        # 7 + 10 + 8 + 4 + 3 = 32, so the observed agreement is 32/40.
        output = run(self.NAME, labels=self.ratings(self.MISSING), minimum_alpha=0.7)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["items_used"], 11)
        self.assertEqual(output["items_dropped"], 1)
        self.assertEqual(output["observed_agreement"], 0.8)
        # By hand from the data: unit 2 (2, 2, 3, 2) has three pairs of 2 with
        # 3, unit 8 (1, 1, 2, 1) three pairs of 1 with 2, and unit 6
        # (1, 2, 3, 4) one pair of each kind. The printed matrix holds the same
        # counts divided by the three other ratings of a unit: 4/3 for 1 with
        # 2 and for 2 with 3, and 1/3 for the other four.
        self.assertEqual(
            output["disagreeing_pairs"],
            [
                ["1", "2", 4],
                ["2", "3", 4],
                ["1", "3", 1],
                ["1", "4", 1],
                ["2", "4", 1],
                ["3", "4", 1],
            ],
        )
        self.assertIsNone(output["cohen_kappa"])
        self.assertIn("4 raters", output["cohen_kappa_reason"])

    def test_published_example_with_five_observers(self):
        # Published example: Hayes and Krippendorff (2007) report 159 judgments
        # in 40 units and, "if the data were treated as nominal data",
        # alpha = 0.4765. The row sums of their Figure 1 are the numbers of
        # judgments 0, 1, 2 and 3: 42, 48, 56 and 13. They guard the copy of
        # the table made here.
        units = self.FORTY_UNITS
        self.assertEqual(Counter(len(unit) for unit in units), {5: 40})
        self.assertEqual(
            Counter("".join(units).replace(".", "")),
            {"0": 42, "1": 48, "2": 56, "3": 13},
        )
        rows = {f"obs{k + 1}": [unit[k] for unit in units] for k in range(5)}
        output = run(self.NAME, labels=self.ratings(rows))
        self.assertEqual(round(output["alpha"], 4), 0.4765)
        self.assertEqual((output["items_used"], output["items_dropped"]), (40, 0))
        # The diagonal of Figure 1, printed to two decimals, sums to
        # 32.33 + 25.33 + 35.83 + 6.17 = 99.66 of the 159 judgments.
        self.assertAlmostEqual(output["observed_agreement"], 99.66 / 159, places=3)
        self.assertIsNone(output["cohen_kappa"])
        self.assertIn("5 raters", output["cohen_kappa_reason"])

    def test_published_examples_with_two_observers(self):
        # Sections A and B of Krippendorff (2011). The observed agreement is
        # the diagonal of the printed coincidence matrix over n: (10 + 2) / 20
        # and (2 + 4 + 6 + 4 + 2) / 24. The pairs are the off-diagonal cells.
        # Kappa is worked by hand with the formula of Artstein and Poesio
        # (2008), section 2.4.3.
        # A: the observers agree on 6 of 10 items. Meg gives 8 zeros and 2
        # ones, Owen 6 and 4, so chance agreement is (8 * 6 + 2 * 4) / 100
        # = 0.56 and kappa = (0.6 - 0.56) / (1 - 0.56) = 4/44 = 1/11.
        output = run(self.NAME, labels=self.ratings(self.BINARY))
        self.assertEqual(output["observed_agreement"], 0.6)
        self.assertEqual(output["disagreeing_pairs"], [["0", "1", 4]])
        self.assertEqual(output["cohen_kappa"], 1 / 11)
        self.assertIsNone(output["cohen_kappa_reason"])
        self.assertEqual((output["items_used"], output["items_dropped"]), (10, 0))
        # B: they agree on 9 of 12 items. Ben gives a, b, c, d, e 3, 2, 3, 3
        # and 1 times, Gerry 1, 4, 3, 3 and 1 times, so chance agreement is
        # (3 + 8 + 9 + 9 + 1) / 144 = 30/144 and kappa
        # = (108/144 - 30/144) / (114/144) = 78/114 = 13/19.
        output = run(self.NAME, labels=self.ratings(self.NOMINAL))
        self.assertEqual(output["observed_agreement"], 0.75)
        self.assertEqual(
            output["disagreeing_pairs"], [["a", "b", 1], ["a", "d", 1], ["b", "d", 1]]
        )
        self.assertEqual(output["cohen_kappa"], 13 / 19)
        self.assertIsNone(output["cohen_kappa_reason"])

    def test_published_kappa_examples(self):
        # Published examples: Artstein and Poesio (2008) print the observed
        # agreement, the chance agreement and kappa for both tables. The
        # fraction is their expression worked by hand.
        for label, table, agreement, exact, published, places in [
            # Ao = 0.7 and Ae = 0.3 * 0.4 + 0.7 * 0.6 = 0.54, so kappa
            # = (0.7 - 0.54) / (1 - 0.54) = 16/46, printed as 0.348.
            ("table 1", self.TABLE_1, 0.7, Fraction(8, 23), 0.348, 3),
            # Ao = 0.88 and Ae = .46 * .52 + .44 * .32 + .1 * .16 = 0.396, so
            # kappa = (0.88 - 0.396) / (1 - 0.396) = 484/604, printed as 0.8013.
            ("table 4", self.TABLE_4, 0.88, Fraction(121, 151), 0.8013, 4),
        ]:
            with self.subTest(label):
                labels = self.from_table(table)
                self.assertEqual(len(labels["coder_a"]), sum(table.values()))
                output = run(self.NAME, labels=labels)
                self.assertEqual(output["observed_agreement"], agreement)
                self.assertEqual(round(output["cohen_kappa"], places), published)
                self.assertEqual(output["cohen_kappa"], float(exact))
                self.assertIsNone(output["cohen_kappa_reason"])

    def test_alpha_equals_a_pair_by_pair_count(self):
        # Independent calculation: exact_alpha compares the ratings pair by
        # pair in fractions. The data are invented: 2 to 5 raters, 1 to 8
        # items, three labels and one rating in five missing.
        rng = random.Random(6)
        defined = []
        for number in range(60):
            raters, items = rng.randint(2, 5), rng.randint(1, 8)
            labels = {
                f"rater_{r}": [
                    rng.choice(["a", "a", "b", "c", None]) for _ in range(items)
                ]
                for r in range(raters)
            }
            alpha, agreement, used = exact_alpha(labels)
            defined.append(alpha is not None)
            with self.subTest(number, labels=labels):
                output = run(self.NAME, labels=labels)
                self.assert_form(output)
                self.assertEqual(output["items_used"], used)
                self.assertEqual(output["items_dropped"], items - used)
                if alpha is None:
                    self.assertIsNone(output["alpha"])
                else:
                    self.assertEqual(output["alpha"], float(alpha))
                    # Property: alpha is never above 1.
                    self.assertLessEqual(output["alpha"], 1)
                if agreement is None:
                    self.assertIsNone(output["observed_agreement"])
                else:
                    self.assertEqual(output["observed_agreement"], float(agreement))
        # The cases cover both an alpha and its absence.
        self.assertGreater(sum(defined), 30)
        self.assertLess(sum(defined), 60)

    def test_perfect_agreement_gives_one(self):
        # Property: no pair of ratings differs, so Do = 0 and alpha = 1. For
        # two raters the observed agreement is 1, so kappa = 1 as well.
        output = run(
            self.NAME,
            labels={"x": ["a", "b", "a", "c"], "y": ["a", "b", "a", "c"]},
            minimum_alpha=1,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["alpha"], 1.0)
        self.assertEqual(output["cohen_kappa"], 1.0)
        self.assertEqual(output["observed_agreement"], 1.0)
        self.assertEqual(output["disagreeing_pairs"], [])
        output = run(
            self.NAME,
            labels={
                "x": ["a", "b", None, "c"],
                "y": ["a", None, "a", "c"],
                "z": ["a", "b", "a", None],
            },
            minimum_alpha=1,
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["alpha"], 1.0)
        # By hand: each of the 4 items keeps two or more ratings, none is dropped.
        self.assertEqual((output["items_used"], output["items_dropped"]), (4, 0))

    def test_alpha_with_a_missing_rating(self):
        # By hand: item 3 has one rating and is dropped. The others are (a, a),
        # (b, b) and (a, b): n = 6 ratings, 3 a and 3 b. Matching pairs:
        # 2 + 2 + 0 = 4, so the observed agreement is 4/6. Chance agreement is
        # (3 * 2 + 3 * 2) / (6 * 5) = 2/5, and alpha
        # = (2/3 - 2/5) / (1 - 2/5) = (4/15) / (9/15) = 4/9.
        output = run(
            self.NAME, labels={"x": ["a", "b", "a", "a"], "y": ["a", "b", None, "b"]}
        )
        self.assertEqual(output["alpha"], 4 / 9)
        self.assertEqual(output["observed_agreement"], 2 / 3)
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 1]])
        self.assertEqual((output["items_used"], output["items_dropped"]), (3, 1))

    def test_systematic_disagreement_gives_a_negative_alpha(self):
        # By hand: one rater says a and the other b on both items. n = 4
        # ratings, 2 a and 2 b, and no pair matches. Chance agreement is
        # (2 * 1 + 2 * 1) / (4 * 3) = 1/3, so alpha = (0 - 1/3) / (2/3) = -1/2.
        # For kappa the raters share no label, so chance agreement is 0 and
        # kappa = (0 - 0) / (1 - 0) = 0.
        output = run(
            self.NAME, labels={"x": ["a", "a"], "y": ["b", "b"]}, minimum_alpha=0.01
        )
        self.assert_outcome(
            output, "finding", "alpha -0.500000 is below minimum_alpha 0.010000"
        )
        self.assertEqual(output["alpha"], -0.5)
        self.assertEqual(output["cohen_kappa"], 0.0)
        self.assertEqual(output["observed_agreement"], 0.0)
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 2]])

    def test_a_dominant_label_lowers_both_coefficients(self):
        # The case quoted under Gotchas, by hand. Of 100 clips both raters
        # call 96 noise, and each calls 2 other clips a call: they agree on
        # 96. Kappa: each rater gives 98 noise and 2 call, so chance agreement
        # is 0.98 * 0.98 + 0.02 * 0.02 = 0.9608 and kappa
        # = (0.96 - 0.9608) / (1 - 0.9608) = -8/392 = -1/49.
        # Alpha: n = 200 ratings, 196 noise and 4 call, so chance agreement is
        # (196 * 195 + 4 * 3) / (200 * 199) = 38232/39800 and alpha
        # = (38208 - 38232) / (39800 - 38232) = -24/1568 = -3/196.
        labels = self.from_table(
            {("noise", "noise"): 96, ("call", "noise"): 2, ("noise", "call"): 2}
        )
        output = run(self.NAME, labels=labels)
        self.assertEqual(output["observed_agreement"], 0.96)
        self.assertEqual(output["cohen_kappa"], float(Fraction(-1, 49)))
        self.assertEqual(output["alpha"], float(Fraction(-3, 196)))
        self.assertEqual(output["disagreeing_pairs"], [["call", "noise", 4]])

    def test_kappa_is_null_with_a_reason(self):
        two = {"x": ["a", "b", "a"], "y": ["a", "b", "b"]}
        for label, labels, reason in [
            ("three raters", dict(two, z=["a", "b", "a"]), "3 raters"),
            ("a missing rating", dict(two, y=["a", "b", None]), "a rating is missing"),
            # Both raters use one label, so chance agreement is 1 and kappa
            # would be 0 / 0.
            ("one label", {"x": ["a", "a"], "y": ["a", "a"]}, "chance agreement is 1"),
        ]:
            with self.subTest(label):
                output = run(self.NAME, labels=labels)
                self.assert_form(output)
                self.assertIsNone(output["cohen_kappa"])
                self.assertIn(reason, output["cohen_kappa_reason"])
        # By hand for the two complete raters: they agree on 2 of 3 items, x
        # gives 2 a and 1 b, y gives 1 a and 2 b, so chance agreement is
        # (2 * 1 + 1 * 2) / 9 = 4/9 and kappa = (6/9 - 4/9) / (5/9) = 2/5.
        output = run(self.NAME, labels=two)
        self.assertEqual(output["cohen_kappa"], 2 / 5)
        self.assertIsNone(output["cohen_kappa_reason"])

    def test_items_with_fewer_than_two_ratings_are_dropped(self):
        # By hand: items 3 and 4 have one rating and item 5 has none, so three
        # items are dropped. The two that are left are (a, b) and (b, b):
        # n = 4 ratings, 1 a and 3 b. Matching pairs: 0 + 2, so the observed
        # agreement is 2/4. Chance agreement is (1 * 0 + 3 * 2) / (4 * 3)
        # = 1/2, and alpha = (1/2 - 1/2) / (1 - 1/2) = 0.
        labels = {
            "x": ["a", "b", "c", None, None],
            "y": ["b", "b", None, "c", None],
            "z": [None, None, None, None, None],
        }
        output = run(self.NAME, labels=labels, minimum_alpha=0.5)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["alpha"], 0.0)
        self.assertEqual(output["observed_agreement"], 0.5)
        self.assertEqual((output["items_used"], output["items_dropped"]), (2, 3))
        # The label c occurs only in dropped items, so it is in no pair.
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 1]])

    def test_pass_at_the_minimum(self):
        # By hand, in the derivation at FOUR_FIFTHS: alpha is 4/5 and the
        # observed agreement 15/17. The a of clip 6 differs from each of its
        # two b, which is 2 rating pairs. The minimum is met when alpha equals
        # it.
        output = run(self.NAME, labels=self.FOUR_FIFTHS, minimum_alpha=0.8)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["alpha"], 0.8)
        self.assertEqual(output["observed_agreement"], 15 / 17)
        self.assertEqual(output["disagreeing_pairs"], [["a", "b", 2]])
        # The worked example passes against its own alpha and against less.
        # Its alpha is 11/16 = 0.6875 by hand, in test_worked_example.
        for minimum in (0.6875, 0.6, 0.001):
            with self.subTest(minimum=minimum):
                output = run(self.NAME, **self.case(minimum_alpha=minimum))
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["alpha"], 0.6875)

    def test_alpha_is_compared_as_the_number_in_the_result(self):
        # By hand: two raters and six clips. They agree on a for two clips and
        # on b for two, and differ on two. There are 12 ratings, 6 a and 6 b.
        # The observed agreement is 4/6 = 2/3. The expected agreement is
        # (6 * 5 + 6 * 5) / (12 * 11) = 60/132 = 5/11. So alpha is
        # (2/3 - 5/11) / (1 - 5/11) = (7/33) / (6/11) = 7/18 = 0.38888...
        # Floats between 0.25 and 0.5 are 2^-54, 5.6e-17, apart. The minimum
        # 0.3888888888888889 is above 7/18 by 1.1e-17, less than half of that,
        # so it is the float that the result holds, and the result meets it.
        # The minimum 0.38888888888888895 is above 7/18 by 6.1e-17: it is the
        # next float, and alpha is below it.
        labels = {"x": list("aabbab"), "y": list("aabbba")}
        self.assertEqual(7 / 18, 0.3888888888888889)
        self.assertLess(7 / 18, 0.38888888888888895)
        output = run(self.NAME, labels=labels, minimum_alpha=0.3888888888888889)
        self.assertEqual(output["alpha"], 0.3888888888888889)
        self.assertEqual(output["observed_agreement"], 2 / 3)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        output = run(self.NAME, labels=labels, minimum_alpha=0.38888888888888895)
        self.assert_outcome(output, "finding", "alpha 0.388889 is below")
        self.assertEqual(len(output["reasons"]), 1)

    def test_finding_below_the_minimum(self):
        # By hand: alpha is 0.8 in the derivation at FOUR_FIFTHS, and 0.6875 for
        # the worked example in the derivation of test_worked_example.
        output = run(self.NAME, labels=self.FOUR_FIFTHS, minimum_alpha=0.81)
        self.assert_outcome(
            output, "finding", "alpha 0.800000 is below minimum_alpha 0.810000"
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["alpha"], 0.8)
        output = run(self.NAME, **self.case(minimum_alpha=1))
        self.assert_outcome(
            output, "finding", "alpha 0.687500 is below minimum_alpha 1.000000"
        )

    def test_undetermined_for_a_single_label(self):
        # By hand: the raters differ only on item 3, which one of them left
        # out, so 2 items are used and 1 is dropped. Among the ratings that can
        # be paired there is one label, so De = 0 and alpha would be 0 / 0. The
        # observed agreement is still 4/4.
        labels = {"x": ["song", "song", "call"], "y": ["song", "song", None]}
        output = run(self.NAME, labels=labels, minimum_alpha=0.8)
        self.assert_outcome(output, "undetermined", "one label")
        self.assertEqual(len(output["reasons"]), 1)
        self.assertIsNone(output["alpha"])
        self.assertEqual(output["observed_agreement"], 1.0)
        self.assertEqual(output["disagreeing_pairs"], [])
        self.assertEqual((output["items_used"], output["items_dropped"]), (2, 1))

    def test_undetermined_when_no_item_remains(self):
        # By hand: no item has two ratings, so none is used and all are
        # dropped: both items of the first case and the one item of the second.
        for label, labels, dropped in [
            ("one rating each", {"x": ["song", None], "y": [None, "call"]}, 2),
            ("no rating", {"x": [None], "y": [None], "z": [None]}, 1),
        ]:
            with self.subTest(label):
                output = run(self.NAME, labels=labels, minimum_alpha=0.8)
                self.assert_outcome(output, "undetermined", "two or more ratings")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertIsNone(output["alpha"])
                self.assertIsNone(output["observed_agreement"])
                self.assertEqual(output["disagreeing_pairs"], [])
                self.assertEqual(output["items_used"], 0)
                self.assertEqual(output["items_dropped"], dropped)

    def test_undetermined_without_a_minimum(self):
        absent = self.case()
        del absent["minimum_alpha"]
        for label, data in [
            ("absent", absent),
            ("null", self.case(minimum_alpha=None)),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **data)
                self.assert_outcome(output, "undetermined", "minimum_alpha")
                self.assertEqual(len(output["reasons"]), 1)
                # The numbers are those of the worked example.
                self.assertEqual(output["alpha"], 0.6875)
                self.assertEqual(output["observed_agreement"], 17 / 21)
                self.assertEqual(output["items_used"], 8)

    def test_every_undetermined_check_is_named(self):
        labels = {"x": ["song", "song"], "y": ["song", "song"]}
        output = run(self.NAME, labels=labels)
        self.assert_outcome(output, "undetermined", "one label", "minimum_alpha")
        self.assertEqual(len(output["reasons"]), 2)

    def test_order_and_names_do_not_matter(self):
        # Property: alpha depends on neither the order of the raters, nor the
        # order of the items, nor the names of the labels.
        labels = self.case()["labels"]
        want = run(self.NAME, labels=labels)
        # By hand, in test_worked_example: alpha is 11/16, and call differs
        # from song in 2 rating pairs and from noise in 1. With the labels
        # renamed below, those are b with c and a with b.
        self.assertEqual(want["alpha"], 0.6875)
        reordered = {rater: labels[rater][::-1] for rater in sorted(labels)[::-1]}
        self.assertEqual(run(self.NAME, labels=reordered), want)
        names = {"song": "c", "call": "b", "noise": "a", None: None}
        renamed = {r: [names[x] for x in row] for r, row in labels.items()}
        output = run(self.NAME, labels=renamed)
        self.assertEqual(output["alpha"], want["alpha"])
        self.assertEqual(output["observed_agreement"], want["observed_agreement"])
        self.assertEqual(output["disagreeing_pairs"], [["b", "c", 2], ["a", "b", 1]])

    def test_many_labels_are_counted_without_copying_the_counts(self):
        # By hand: 3000 clips, and on each the two raters give two labels
        # that no other rating has. No pair of ratings within a clip agrees,
        # so the observed agreement is 0. No two ratings of the whole table
        # agree either, so the agreement by chance is 0, and alpha is
        # (0 - 0) / (1 - 0) = 0, which is below the minimum of 0.5. Cohen's
        # kappa is 0 in the same way: no label is used by both raters. Each
        # of the 3000 pairs of labels differs once.
        count = 3000
        labels = {
            "rater_a": [f"a{k:04d}" for k in range(count)],
            "rater_b": [f"b{k:04d}" for k in range(count)],
        }
        output = run(self.NAME, labels=labels, minimum_alpha=0.5)
        self.assert_outcome(output, "finding", "alpha 0.000000 is below minimum_alpha")
        self.assertEqual(output["alpha"], 0.0)
        self.assertEqual(output["observed_agreement"], 0.0)
        self.assertEqual(output["cohen_kappa"], 0.0)
        pairs = [[f"a{k:04d}", f"b{k:04d}", 1] for k in range(count)]
        self.assertEqual(output["disagreeing_pairs"], pairs)
        self.assertEqual((output["items_used"], output["items_dropped"]), (count, 0))
        # Property: the label counts of the table are added up in place. A
        # sum of counters makes a new counter of all the labels so far for
        # each clip, which is 3000 copies of up to 6000 labels here and took
        # 5 s for 8000 clips. The counter of the helper is replaced by one
        # that counts those additions, and there must be none.
        added = []

        class Watched(Counter):
            def __add__(self, other):
                added.append(1)
                return super().__add__(other)

        analyze = load(self.NAME)
        self.assertIs(analyze.__globals__["Counter"], Counter)
        analyze.__globals__["Counter"] = Watched
        again = analyze({"labels": labels, "minimum_alpha": 0.5})
        self.assertEqual(again, output)
        self.assertEqual(len(added), 0)

    def test_case_makes_another_label_and_a_space_at_an_end_is_refused(self):
        # A capital letter makes another label, and so does a space between
        # two words. By hand: the ratings of items 1 and 3 differ, one pair
        # each, and those of item 2 match: 2 matching ratings of 6, an
        # observed agreement of 1/3. The pairs stand in the order of their
        # code points: S (U+0053) before b, and a space before the letter o.
        labels = {"x": ["song", "call", "barn owl"], "y": ["Song", "call", "barnowl"]}
        output = run(self.NAME, labels=labels)
        pairs = [["Song", "song", 1], ["barn owl", "barnowl", 1]]
        self.assertEqual(output["disagreeing_pairs"], pairs)
        self.assertEqual(output["observed_agreement"], 1 / 3)
        # A space at an end is not another label and is not taken away
        # either: the table is malformed, and the error gives the place of
        # the space, counted from 1, and its code point.
        rating = "labels of rater 2: a rating that is not null"
        for label, place in [("call ", "5 of 5"), (" call", "1 of 5"), (" ", "1 of 1")]:
            with self.subTest(label=label):
                message = f"{rating}: character {place}, U+0020, {self.AT_AN_END}"
                with self.assertRaises(ValueError) as caught:
                    run(self.NAME, labels={"x": ["call"], "y": [label]})
                self.assertEqual(str(caught.exception), message)
        # Two spaces together are part of a label, which is written back with
        # both. By hand: one clip, two ratings that differ, one pair, in the
        # order of the code points: a space (U+0020) is before the letter l.
        output = run(self.NAME, labels={"x": ["call"], "y": ["barn  owl"]})
        self.assertEqual(output["disagreeing_pairs"], [["barn  owl", "call", 1]])
        # Beside the label with one space it is malformed: the two look the
        # same, and they are neither counted as two labels nor taken for one.
        message = f"label 'barn  owl' and 'barn owl' {self.ALIKE}"
        with self.assertRaises(ValueError) as caught:
            run(self.NAME, labels={"x": ["barn owl"], "y": ["barn  owl"]})
        self.assertEqual(str(caught.exception), message)

    def test_two_unicode_spellings_are_one_label(self):
        # By the Unicode Character Database: the letter a with a tilde is the
        # code point U+00E3, or the letter a followed by the combining tilde
        # U+0303, and the two are the same text. By hand: the raters then
        # agree on both clips, so no pair differs, the observed agreement is
        # 1, and with two labels in equal numbers alpha and kappa are 1.
        composed, decomposed = "S\u00e3o", "Sa\u0303o"
        self.assertNotEqual(composed, decomposed)
        self.assertEqual(unicodedata.normalize("NFC", decomposed), composed)
        labels = {"x": [composed, "call"], "y": [decomposed, "call"]}
        output = run(self.NAME, labels=labels, minimum_alpha=1)
        self.assert_outcome(output, "pass")
        self.assertEqual((output["alpha"], output["cohen_kappa"]), (1.0, 1.0))
        self.assertEqual(output["disagreeing_pairs"], [])
        # A label is reported in NFC, whichever spelling the raters used. By
        # hand: one clip, two ratings that differ, one pair.
        for first in (composed, decomposed):
            output = run(self.NAME, labels={"x": [first], "y": ["call"]})
            self.assertEqual(output["disagreeing_pairs"], [["S\u00e3o", "call", 1]])
        # The accent itself makes another label, and so does a capital.
        labels = {"x": [composed, "Sao"], "y": ["Sao", "sao"]}
        output = run(self.NAME, labels=labels)
        self.assertEqual(
            output["disagreeing_pairs"], [["Sao", "S\u00e3o", 1], ["Sao", "sao", 1]]
        )
        # Only what Unicode defines as the same text is one label. A letter
        # of full width and a ligature are other code points with a look of
        # their own, so they are other labels than A and fi.
        labels = {"x": ["\uff21", "\ufb01"], "y": ["A", "fi"]}
        output = run(self.NAME, labels=labels)
        self.assertEqual(
            output["disagreeing_pairs"], [["A", "\uff21", 1], ["fi", "\ufb01", 1]]
        )

    def test_generated_labels_in_either_unicode_form(self):
        # Property, on 150 invented tables: the result is the same whether
        # the labels are written in NFC, in NFD or each rating in one of the
        # two at random, and alpha is the one that exact_alpha gives for the
        # NFC labels, pair by pair and without the helper.
        rng = random.Random(61)
        analyze = module(self.NAME)["analyze"]
        marks = "\u0301\u0303\u0308\u0323\u0327\u0345\u031b"
        letters = "aeoAE\u03b1\u00e9\u00c5\u212b\uac01\u1fb3\u01f0"

        def label():
            text = ""
            for _ in range(rng.randint(1, 3)):
                text += rng.choice(letters)
                text += "".join(rng.choices(marks, k=rng.randint(0, 2)))
            return unicodedata.normalize("NFC", text)

        both = 0
        for _ in range(150):
            pool = [label() for _ in range(rng.randint(2, 4))]
            raters, items = rng.randint(2, 4), rng.randint(2, 7)
            table = {
                f"r{r}": [rng.choice(pool + [None]) for _ in range(items)]
                for r in range(raters)
            }
            want, agreement, used = exact_alpha(table)
            first = analyze({"labels": table})
            self.assertEqual(first["items_used"], used)
            self.assertEqual(first["alpha"], None if want is None else float(want))
            got = None if agreement is None else float(agreement)
            self.assertEqual(first["observed_agreement"], got)
            for form in ("NFD", "mixed"):
                other = {
                    rater: [
                        x
                        and unicodedata.normalize(
                            "NFD" if form == "NFD" or rng.random() < 0.5 else "NFC", x
                        )
                        for x in row
                    ]
                    for rater, row in table.items()
                }
                both += other != table
                self.assertEqual(analyze({"labels": other}), first, (form, table))
        # Most tables were written in two ways that differ.
        self.assertGreater(both, 150)

    def test_a_rating_with_a_character_that_does_not_show_is_malformed(self):
        # A zero-width space, a byte-order mark, a word joiner, a soft
        # hyphen, a line separator, a control character, a direction mark,
        # the grapheme joiner and a variation selector print nothing and are
        # no part of a name. A rating of one is malformed, and so is a label
        # that holds one: it would look like the label without it and be
        # counted as another one. The error gives the place of the first
        # such character, counted from 1, and its code point.
        good = ["song", "call"]
        rating = "labels of rater 2: a rating that is not null"
        for hidden, code in [
            *[("\u200b", "200B"), ("\ufeff", "FEFF"), ("\u2060", "2060")],
            *[("\u00ad", "00AD"), ("\u2028", "2028"), ("\x00", "0000")],
            *[("\u200e\u200f", "200E"), ("\t", "0009"), ("\n", "000A")],
            *[("\u034f", "034F"), ("\ufe0f", "FE0F"), ("\U000e0100", "E0100")],
        ]:
            for label, place in [
                (hidden, 1),
                (hidden + "call", 1),
                ("call" + hidden, 5),
                ("ca" + hidden + "ll", 3),
            ]:
                with self.subTest(label=label):
                    message = f"{rating}: character {place} of {len(label)}, U+{code}"
                    message += ", is no part of a name"
                    self.assertEqual(fault_text(rating, label), message)
                    with self.assertRaises(ValueError) as caught:
                        run(self.NAME, labels={"x": good, "y": ["song", label]})
                    self.assertEqual(str(caught.exception), message)
        # A space of any width and a joiner are part of a name, but not at
        # an end of it: a rating of one alone, or with one before or after
        # the word, is malformed.
        for inside, code in [
            *[(" ", "0020"), ("\u00a0", "00A0"), ("\u2003", "2003")],
            *[("\u3000", "3000"), ("\u200c", "200C"), ("\u200d", "200D")],
        ]:
            ends = [(inside, 1), (inside + "call", 1), ("call" + inside, 5)]
            for label, place in ends:
                with self.subTest(label=label):
                    message = f"{rating}: character {place} of {len(label)}, U+{code}"
                    message += f", {self.AT_AN_END}"
                    self.assertEqual(fault_text(rating, label), message)
                    with self.assertRaises(ValueError) as caught:
                        run(self.NAME, labels={"x": good, "y": ["song", label]})
                    self.assertEqual(str(caught.exception), message)
            # Inside the word it makes a label that is written back as it
            # is. A joiner makes a label with the look of `call`, so beside
            # `call` the table is malformed; a space makes a label of two
            # words, which is another label: one pair on clip 2, with `call`
            # first, since the letter l is before every space but U+0020.
            label = "ca" + inside + "ll"
            with self.subTest(label=label):
                if inside in "\u200c\u200d":
                    message = f"label 'call' and 'ca\\u{code.lower()}ll' {self.ALIKE}"
                    with self.assertRaises(ValueError) as caught:
                        run(self.NAME, labels={"x": good, "y": ["song", label]})
                    self.assertEqual(str(caught.exception), message)
                    table = {"x": ["song", "x"], "y": ["x", label]}
                    output = run(self.NAME, labels=table)
                    self.assertEqual(
                        output["disagreeing_pairs"],
                        [[label, "x", 1], ["song", "x", 1]],
                    )
                    continue
                output = run(self.NAME, labels={"x": good, "y": ["song", label]})
                pair = ["ca ll", "call"] if inside == " " else ["call", label]
                self.assertEqual(output["disagreeing_pairs"], [[*pair, 1]])

    def test_names_as_they_are_really_written(self):
        # The names of the review of phase 4, which the helper refused: a
        # Persian word with U+200C, a path with it, a Sinhala name with
        # U+200D, a Japanese file name with U+3000 and one with two spaces.
        # By hand, for a label k beside the label zz: clips 1 and 3 have two
        # ratings that match and clip 2 has two that differ, so the observed
        # agreement is 2/3 and one pair differs once. Of the 6 ratings 3 are
        # k and 3 are zz, so chance agreement is (3 * 2 + 3 * 2) / (6 * 5) =
        # 2/5 and alpha is (2/3 - 2/5) / (3/5) = 4/9. For kappa the first
        # rater gives k on 2 of 3 clips and the second on 1 of 3: chance
        # agreement is 2/9 + 2/9 = 4/9 and kappa is (2/3 - 4/9) / (5/9) = 2/5.
        analyze = module(self.NAME)["analyze"]

        def table(k, first="x"):
            return {"labels": {first: [k, k, "zz"], "y": [k, "zz", "zz"]}}

        plain = analyze(table("plain"))
        self.assert_outcome(plain, "undetermined")
        self.assertEqual(plain["alpha"], float(Fraction(4, 9)))
        self.assertEqual(plain["cohen_kappa"], float(Fraction(2, 5)))
        self.assertEqual(plain["observed_agreement"], 2 / 3)
        self.assertEqual(plain["disagreeing_pairs"], [["plain", "zz", 1]])
        self.assertEqual((plain["items_used"], plain["items_dropped"]), (3, 0))
        self.assertEqual(len(REAL_NAMES), 5)
        for label, name in REAL_NAMES.items():
            with self.subTest(name=label):
                # As a label: the result of the plain label, with the name
                # written back as it was given and the pair in the order of
                # the code points.
                want = dict(plain, disagreeing_pairs=[[*sorted([name, "zz"]), 1]])
                self.assertEqual(analyze(table(name)), want)
                # As the name of a rater, which the result does not hold.
                self.assertEqual(analyze(table("plain", first=name)), plain)
                # The command reads the name from a file and prints it.
                with tempfile.TemporaryDirectory() as folder:
                    file = Path(folder) / "input.json"
                    text = json.dumps(table(name, first=name), ensure_ascii=False)
                    self.assertIn(name, json.loads(text)["labels"])
                    file.write_text(text, encoding="utf-8")
                    result = command(self.NAME, str(file))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), want)

    def test_two_names_with_one_look_are_refused_together(self):
        # SKILL.md: two raters, or two labels, that differ only in their
        # joiners or in how many and which spaces stand at one place look the
        # same, and a table that holds both is malformed. By hand, each pair
        # in the order of its code points, as the error shows it: a space
        # (U+0020) is before the digit 0, a letter before U+00A0, U+200C and
        # U+3000, and the composed e with an accent (U+00E9) after the letter
        # e. The escapes are those of Python: a joiner and a wide space are
        # written by their code points.
        analyze = module(self.NAME)["analyze"]
        zwnj, zwj = "\u200c", "\u200d"
        pairs = [
            ("Ann", f"An{zwj}n", "'Ann' and 'An\\u200dn'"),
            ("rec  01.wav", "rec 01.wav", "'rec  01.wav' and 'rec 01.wav'"),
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
            with self.subTest(a=a, b=b):
                # Each name alone is a rater and a label. By hand: two raters
                # who agree on two clips with two labels: alpha is 1.
                for name in (a, b):
                    table = {name: [name, "zz"], "y": [name, "zz"]}
                    output = analyze({"labels": table})
                    self.assertEqual(output["alpha"], 1.0)
                    self.assertEqual(output["disagreeing_pairs"], [])
                for first, second in ((a, b), (b, a)):
                    # Two raters, with the same ratings and with others. As
                    # two raters with the same ratings they would agree with
                    # an alpha of 1: one annotator compared with themselves.
                    for ratings in (["x", "zz"], ["zz", "x"]):
                        table = {first: ["x", "zz"], second: ratings}
                        with self.assertRaises(ValueError) as caught:
                            analyze({"labels": table, "minimum_alpha": 0.8})
                        self.assertEqual(
                            str(caught.exception), f"rater {shown} {self.ALIKE}"
                        )
                    # Two labels: from two raters on one clip, where they
                    # would be a disagreement, from two raters on two clips,
                    # and both from one rater.
                    for table in (
                        {"x": [first, "zz"], "y": [second, "zz"]},
                        {"x": [first, "zz"], "y": ["zz", second]},
                        {"x": [first, second], "y": ["zz", None]},
                    ):
                        with self.assertRaises(ValueError) as caught:
                            analyze({"labels": table})
                        self.assertEqual(
                            str(caught.exception), f"label {shown} {self.ALIKE}"
                        )
        # The command says the same in one line.
        table = {"Ann": ["a", "b"], f"An{zwj}n": ["a", "b"]}
        self.assert_command_rejects(
            {"labels": table, "minimum_alpha": 0.8},
            f"Input error: rater 'Ann' and 'An\\u200dn' {self.ALIKE}\n",
        )
        # A rater and a label are two kinds of name: one may look like the
        # other. By hand: two raters who agree on two clips, alpha 1.
        table = {"a  b": ["a b", "zz"], "y": ["a b", "zz"]}
        self.assertEqual(analyze({"labels": table})["alpha"], 1.0)
        # Names that differ in what shows are told apart, as before: a
        # space where the other has none, a capital. By hand: one clip, two
        # ratings that differ, one pair.
        for a, b in [("a b", "ab"), ("Ab", "ab")]:
            self.assertNotEqual(look_of(a), look_of(b))
            output = analyze({"labels": {"x": [a], "y": [b]}})
            self.assertEqual(output["disagreeing_pairs"], [[a, b, 1]])

    def test_reviewer_input_a_hidden_character_makes_no_second_annotator(self):
        # The input of an earlier review: the rater `Ann` and the same name
        # with the grapheme joiner U+034F, which prints nothing, with the
        # same ratings. The helper took them for two raters who agree, with
        # an alpha of 1. U+034F is no part of a name, in a rater or a label,
        # and the error gives its place: character 3 of the 4.
        hidden = "An\u034fn"
        self.assertEqual(len(hidden), 4)
        table = {"Ann": ["a", "b"], hidden: ["a", "b"]}
        no_part = "character 3 of 4, U+034F, is no part of a name"
        with self.assertRaises(ValueError) as caught:
            run(self.NAME, labels=table, minimum_alpha=0.8)
        self.assertEqual(str(caught.exception), f"the name of a rater: {no_part}")
        self.assert_command_rejects(
            {"labels": table, "minimum_alpha": 0.8},
            f"Input error: the name of a rater: {no_part}\n",
        )
        with self.assertRaises(ValueError) as caught:
            run(self.NAME, labels={"x": ["Ann"], "y": [hidden]})
        message = f"labels of rater 2: a rating that is not null: {no_part}"
        self.assertEqual(str(caught.exception), message)
        # The same with a joiner, which is part of a name: the two names
        # look the same, and the pair is refused. With either name alone
        # beside another rater there are two raters. By hand: they agree on
        # two clips with two labels, so alpha is 1 and meets 0.8.
        joined = "An\u200dn"
        table = {"Ann": ["a", "b"], joined: ["a", "b"]}
        with self.assertRaises(ValueError) as caught:
            run(self.NAME, labels=table, minimum_alpha=0.8)
        self.assertEqual(
            str(caught.exception), f"rater 'Ann' and 'An\\u200dn' {self.ALIKE}"
        )
        for name in ("Ann", joined):
            pair = {name: ["a", "b"], "Zo\u00eb": ["a", "b"]}
            output = run(self.NAME, labels=pair, minimum_alpha=0.8)
            self.assert_outcome(output, "pass")
            self.assertEqual(output["alpha"], 1.0)

    def test_reviewer_input_one_annotator_under_two_spellings(self):
        # The input of the fifth external review. Unicode defines the two
        # names as the same text, one with the code point U+00E9 and one with
        # the letter e and the combining mark U+0301, and a dict holds them
        # as two keys. The table is one annotator compared with their own
        # ratings, which the helper took for two who agree, with an alpha of 1.
        labels = {"Andr\u00e9": ["a", "b"], "Andre\u0301": ["a", "b"]}
        self.assertEqual(len(labels), 2)
        self.assertEqual(
            len({unicodedata.normalize("NFC", name) for name in labels}), 1
        )
        with self.assertRaisesRegex(ValueError, "each under one name"):
            run(self.NAME, labels=labels, minimum_alpha=0.8)
        self.assert_command_rejects(
            {"labels": labels, "minimum_alpha": 0.8}, "each under one name"
        )
        # A third annotator does not make the two spellings two people.
        third = {**labels, "Zo\u00eb": ["a", "a"]}
        with self.assertRaisesRegex(ValueError, "each under one name"):
            run(self.NAME, labels=third, minimum_alpha=0.8)
        # Either spelling beside another annotator is one annotator. By hand:
        # both clips have two ratings that match, so the observed agreement
        # is 1; of the 4 ratings 2 are a and 2 are b, so chance agreement is
        # (2 * 1 + 2 * 1) / (4 * 3) = 1/3 and alpha is 1.
        for name in labels:
            pair = {name: ["a", "b"], "Zo\u00eb": ["a", "b"]}
            output = run(self.NAME, labels=pair, minimum_alpha=0.8)
            self.assert_outcome(output, "pass")
            self.assertEqual(output["alpha"], 1.0)

    def test_names_have_one_form_on_generated_texts(self):
        # docs/skill-contract.md, "Text", by property: 400 generated texts,
        # each as it was drawn, in NFC and in NFD, as a label and as the name
        # of a rater. is_name() of tests/test_input_checks.py says from the
        # Unicode category of each character whether the NFC text is a name;
        # the helper is not asked.
        analyze = module(self.NAME)["analyze"]
        nfc, nfd = (
            lambda text, kind=kind: unicodedata.normalize(kind, text)
            for kind in ("NFC", "NFD")
        )
        texts = generated_texts(400, seed=71) + ["a" * 1000, "a" * 1001]
        texts += ["e\u0301" * 1000, "e\u0301" * 1001]  # 1000 and 1001 long in NFC.
        names = refused = 0
        for text in texts:
            name = nfc(text)
            if not is_name(name) or name == "zz":
                refused += 1
                for spelling in (text, name, nfd(text)):
                    with self.subTest(refused=spelling[:20], length=len(spelling)):
                        with self.assertRaisesRegex(ValueError, "a rating that is not"):
                            analyze({"labels": {"x": ["zz"], "y": [spelling]}})
                        with self.assertRaisesRegex(ValueError, "the name of a rater"):
                            analyze({"labels": {spelling: ["zz"], "y": ["zz"]}})
                continue
            names += 1
            # By hand: on clip 1 the three spellings are one label, so its 3
            # pairs of ratings match; on clip 2 the label differs from zz
            # once and zz matches zz once. One pair of labels, the NFC text
            # and zz in the order of their code points, counted 2 times: the
            # ratings of two raters differ from it. The observed agreement
            # is (6 / 2 + 2 / 2) / 6 ratings = 2/3.
            table = {"x": [text, name], "y": [name, "zz"], "z": [nfd(text), "zz"]}
            with self.subTest(name=name[:20], length=len(name)):
                output = analyze({"labels": table})
                self.assertEqual(
                    output["disagreeing_pairs"], [[*sorted([name, "zz"]), 2]]
                )
                self.assertEqual(output["observed_agreement"], 2 / 3)
                # As the name of a rater each spelling is that rater, and the
                # two spellings in one table are one rater twice.
                for spelling in (text, name, nfd(text)):
                    renamed = {spelling: table["x"], "y": table["y"], "z": table["z"]}
                    self.assertEqual(analyze({"labels": renamed}), output)
                if name != nfd(text):
                    twice = {name: ["zz"], nfd(text): ["zz"], "y": ["zz"]}
                    with self.assertRaisesRegex(ValueError, "each under one name"):
                        analyze({"labels": twice})
        # Both kinds were drawn.
        self.assertGreater(names, 100)
        self.assertGreater(refused, 100)

    def test_pairs_are_in_the_order_of_code_points(self):
        # docs/skill-contract.md, "Text": text is put in order before it is
        # put in quotes. Five raters give one clip five labels, so every two
        # of the labels differ once: 10 pairs with a count of 1, in the order
        # of the labels. By the code charts: the quote is U+0022, B is U+0042
        # and the backslash U+005C, and the full-width A, U+FF21, is below
        # the Deseret letter U+10400.
        ordered = ['a"', "aB", "a\\", "\uff21", "\U00010400"]
        want = [[ordered[i], ordered[j], 1] for i in range(5) for j in range(i + 1, 5)]
        # The labels tell the orders apart: written as JSON, the quote is \"
        # and stands after B, and with escapes the Deseret letter is
        # \ud801\udc00 and stands before \uff21.
        for ascii_only in (True, False):
            shown = [json.dumps(label, ensure_ascii=ascii_only) for label in ordered]
            self.assertNotEqual(sorted(shown), shown)
        analyze = module(self.NAME)["analyze"]
        for order in (ordered, ordered[::-1], [ordered[k] for k in (2, 4, 0, 3, 1)]):
            labels = {f"r{n}": [label] for n, label in enumerate(order)}
            with self.subTest(order=order):
                self.assertEqual(analyze({"labels": labels})["disagreeing_pairs"], want)

    def test_output_grows_no_faster_than_the_input(self):
        # docs/skill-contract.md, "Cost". The worst input inside the stated
        # bounds: on every clip 50 raters give 50 labels that no other clip
        # has. A clip with k different labels has k ratings or more and
        # k (k - 1) / 2 pairs, so the limit of 50 labels on one item sets the
        # most pairs for each rating: 49 / 2. By hand, as json.dumps writes
        # them: a rating of L ASCII characters is L + 4 bytes of the input,
        # with its quotes, comma and space, and a pair is 2 L + 41 bytes of
        # the output with an indent of 2: 6 for the line that opens it,
        # L + 10 for each label, 8 for the count and 7 for the line that
        # closes it. The output is then less than 24.5 (2 L + 41) / (L + 4)
        # times the input: 24.5 * 49 / 8 < 151 for L = 4, and
        # 24.5 * 2041 / 1004 < 50 for the longest label, L = 1000.
        analyze = module(self.NAME)["analyze"]
        for length, factor, clips in ((4, 151, 20), (1000, 50, 1)):
            sizes = []
            for count in (clips, 2 * clips):
                labels = {
                    f"r{r:02d}": [
                        f"{c:02d}{r:02d}".ljust(length, "x") for c in range(count)
                    ]
                    for r in range(50)
                }
                output = analyze({"labels": labels})
                self.assertEqual(len(output["disagreeing_pairs"]), 1225 * count)
                size_in = len(json.dumps({"labels": labels}))
                size_out = len(json.dumps(output, indent=2))
                with self.subTest(length=length, clips=count):
                    self.assertLess(size_out, factor * size_in)
                sizes.append(size_out)
            # Twice the clips, at most twice the output.
            self.assertLessEqual(sizes[1], 2 * sizes[0])
        # Without the limit the pairs grow with the square of the raters of
        # one clip: 25 raters with a label each give 300 pairs and 50 give
        # 1225, four times as many for twice the input. 100 are refused.
        for raters, pairs in ((25, 300), (50, 1225), (100, None)):
            labels = {f"r{r:03d}": [f"l{r:03d}"] for r in range(raters)}
            with self.subTest(raters=raters):
                if pairs is None:
                    with self.assertRaisesRegex(ValueError, "more than 50 different"):
                        analyze({"labels": labels})
                else:
                    found = analyze({"labels": labels})["disagreeing_pairs"]
                    self.assertEqual(len(found), pairs)

    def test_command_refuses_what_json_loads_lets_by(self):
        # docs/skill-contract.md, "Helper". A rater written twice: json.loads
        # keeps the last list, so the result would depend on the order of two
        # lines of the file. A minimum above 1 by less than a float holds: a
        # float reads it as 1, which is inside the range.
        twice = '{"labels": {"x": ["a", "b"], "y": ["a", "b"], "x": ["b", "a"]}}'
        self.assertEqual(len(json.loads(twice)["labels"]), 2)
        above = '{"labels": {"x": ["a", "b"], "y": ["a", "b"]}, "minimum_alpha": %s}'
        self.assertEqual(json.loads(above % "1.00000000000000001")["minimum_alpha"], 1)
        for text, message in (
            (twice, "an object holds one key twice"),
            (above % "1.00000000000000001", "a float does not hold the number"),
            (above % "1e-400", "a float does not hold the number"),
        ):
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder) / "input.json"
                file.write_text(text, encoding="utf-8")
                result = command(self.NAME, str(file))
            with self.subTest(text=text):
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertTrue(
                    result.stderr.startswith("Input error: "), result.stderr
                )
                self.assertIn(message, result.stderr)

    def test_most_different_labels_on_one_item(self):
        # The limit that SKILL.md states: 50 different labels on one item.
        # By hand, for 50 raters who each give clip 1 a label of their own
        # and all give clip 2 the label x: clip 1 has no pair of ratings
        # that agrees and clip 2 only such pairs, which is 50 of the 100
        # ratings, so the observed agreement is 1/2. Each two labels of clip
        # 1 are one pair: 50 * 49 / 2 = 1225 pairs, each counted once. Among
        # all 100 ratings the ordered pairs that agree are the 50 * 49 of x,
        # so chance agreement is 2450 / (100 * 99) = 49/198 and
        # alpha = (1/2 - 49/198) / (1 - 49/198) = (50/198) / (149/198) = 50/149.
        def table(count, shared=0):
            raters = {f"r{n:02d}": [f"l{n:02d}", "x"] for n in range(count)}
            for n in range(shared):  # More raters who repeat a label of clip 1.
                raters[f"s{n:02d}"] = [f"l{n:02d}", "x"]
            return raters

        output = run(self.NAME, labels=table(50), minimum_alpha=0.5)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["observed_agreement"], 0.5)
        self.assertEqual(output["alpha"], 50 / 149)
        pairs = output["disagreeing_pairs"]
        self.assertEqual(len(pairs), 1225)
        self.assertEqual({count for _, _, count in pairs}, {1})
        self.assertEqual(len({(a, b) for a, b, _ in pairs}), 1225)
        # One label more on that clip is malformed, wherever the clip stands.
        with self.assertRaisesRegex(ValueError, "item 1 has more than 50 different"):
            run(self.NAME, labels=table(51))
        swapped = {rater: row[::-1] for rater, row in table(51).items()}
        with self.assertRaisesRegex(ValueError, "item 2 has more than 50 different"):
            run(self.NAME, labels=swapped)
        # The limit is on the labels of one item, not on the raters: 60
        # raters with 50 labels are accepted, and so are 51 raters of whom
        # two wrote one label in two Unicode forms, and a missing rating.
        self.assertEqual(run(self.NAME, labels=table(50, 10))["items_used"], 2)
        forms = table(51)
        forms["r00"][0], forms["r50"][0] = "S\u00e3o", "Sa\u0303o"
        self.assertEqual(run(self.NAME, labels=forms)["items_used"], 2)
        missing = table(51)
        missing["r50"][0] = None
        self.assertEqual(run(self.NAME, labels=missing)["items_used"], 2)
        self.assert_command_rejects(
            {"labels": table(51)}, "item 1 has more than 50 different labels"
        )

    def test_ends_of_the_range_of_the_minimum(self):
        # The range that SKILL.md states: above 0 and at most 1. By hand, in
        # FOUR_FIFTHS: alpha is 0.8, so it meets the smallest minimum a float
        # holds and fails a minimum of 1.
        labels = self.FOUR_FIFTHS
        for minimum, outcome in ((5e-324, "pass"), (1, "finding"), (1.0, "finding")):
            with self.subTest(minimum=minimum):
                output = run(self.NAME, labels=labels, minimum_alpha=minimum)
                self.assert_outcome(output, outcome)
        for minimum in (0, 0.0, -0.0, -5e-324, 1.0000000000000002, 2):
            with self.subTest(minimum=minimum):
                with self.assertRaisesRegex(ValueError, "above 0 and at most 1"):
                    run(self.NAME, labels=labels, minimum_alpha=minimum)

    def test_generated_tables_in_random_orders(self):
        # Property, on 60 invented tables in 6 random orders each: the whole
        # result is the same for every order of the raters and of the items.
        # With two raters and no missing rating kappa is there as well.
        rng = random.Random(62)
        analyze = module(self.NAME)["analyze"]
        kappas = 0
        for _ in range(60):
            raters, items = rng.randint(2, 5), rng.randint(1, 9)
            pool = ["song", "call", "noise", "Song", None][: rng.randint(2, 5)]
            table = {
                f"r{r}": [rng.choice(pool) for _ in range(items)] for r in range(raters)
            }
            first = analyze({"labels": table, "minimum_alpha": 0.5})
            kappas += first["cohen_kappa"] is not None
            for _ in range(6):
                names = list(table)
                order = list(range(items))
                rng.shuffle(names)
                rng.shuffle(order)
                other = {name: [table[name][n] for n in order] for name in names}
                again = analyze({"labels": other, "minimum_alpha": 0.5})
                self.assertEqual(again, first, (table, other))
        self.assertGreater(kappas, 5)
        # A rating that is malformed is malformed wherever it stands.
        good = {"x": ["song", "call", "song"], "y": ["song", "song", "call"]}
        for rater in good:
            for place in range(3):
                bad = {name: list(row) for name, row in good.items()}
                bad[rater][place] = 7
                with self.subTest(rater=rater, place=place):
                    with self.assertRaises(ValueError):
                        run(self.NAME, labels=bad)

    def test_malformed_labels(self):
        good = ["song", "call"]
        for label, labels in [
            ("no rater", {}),
            ("one rater", {"x": good}),
            ("null", None),
            ("a list of lists", [good, good]),
            ("lists of unequal length", {"x": good, "y": good + ["song"]}),
            ("no item", {"x": [], "y": []}),
            ("ratings that are null", {"x": good, "y": None}),
            ("ratings as one string", {"x": good, "y": "song call"}),
            ("ratings as an object", {"x": good, "y": {"1": "song", "2": "call"}}),
            ("a number as a label", {"x": good, "y": ["song", 2]}),
            ("a boolean as a label", {"x": good, "y": ["song", True]}),
            ("a list as a label", {"x": good, "y": ["song", ["call"]]}),
            ("an empty label", {"x": good, "y": ["song", ""]}),
            ("a blank label", {"x": good, "y": ["song", "  "]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, labels=labels, minimum_alpha=0.8)

    def test_malformed_minimum(self):
        for label, minimum in [
            ("text", "0.8"),
            ("a boolean", True),
            ("a list", [0.8]),
            ("zero", 0),
            ("a negative number", -0.5),
            ("above one", 1.01),
            ("a percentage", 80),
            ("not a number", math.nan),
            ("infinite", math.inf),
            ("negative and infinite", -math.inf),
            ("an integer beyond a float", 10**400),
            ("a negative integer beyond a float", -(10**400)),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(minimum_alpha=minimum))
        # The command reports it as an input error too, without a traceback.
        # JSON holds a whole number of any length.
        self.assert_command_rejects(
            self.case(minimum_alpha=10**400),
            "minimum_alpha must be a number above 0 and at most 1",
        )

    def test_missing_required_keys(self):
        self.assert_requires("labels")

    def test_command_reports_malformed_input(self):
        data = {"labels": {"x": ["song"], "y": ["song", "call"]}}
        self.assert_command_rejects(data, "differ in length")
