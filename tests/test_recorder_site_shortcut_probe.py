"""Tests for the recorder-site-shortcut-probe skill.

Every expected number carries a comment that names its route: by hand from
the counts, or the float nearest to a fraction written here. The scaffold
is in tests/test_input_checks.py.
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
    "Measure how much of a classification score recorder or site alone "
    "could explain."
)

# The worked example, invented. Sites river and forest, labels a and b.
WORKED = (
    ("river", "a", "a", "b"),
    ("river", "a", "a", "b"),
    ("river", "a", "a", "a"),
    ("forest", "b", "b", "a"),
    ("forest", "b", "b", "a"),
    ("forest", "a", "a", "a"),
)
# Four clips. Lookup correct equals the majority count, and both prediction
# columns match the label, so both differences are 0.
EVEN = (
    ("river", "a", "a", "a"),
    ("river", "a", "a", "a"),
    ("forest", "a", "a", "a"),
    ("forest", "b", "b", "b"),
)
# The same labels as EVEN. Held-out matches none of them.
HELD_WRONG = (
    ("river", "a", "a", "b"),
    ("river", "a", "a", "b"),
    ("forest", "a", "a", "b"),
    ("forest", "b", "b", "a"),
)
# Held-out matches every label. Pooled matches three of five.
HELD_BETTER = (
    ("river", "a", "b", "a"),
    ("river", "a", "a", "a"),
    ("forest", "a", "a", "a"),
    ("forest", "a", "b", "a"),
    ("forest", "b", "b", "b"),
)
# Each site is pure. The gain is 1/2 and the drop is 0.
HALF = (
    ("river", "a", "a", "a"),
    ("river", "a", "a", "a"),
    ("forest", "b", "b", "b"),
    ("forest", "b", "b", "b"),
)
LIMITS = {"max_lookup_gain": 0, "max_held_out_drop": 0}


def table(*rows, **limits):
    """Return an input. Each row is (site, label, predicted_pooled, predicted_held_out)."""
    data = {
        "factor": "site",
        "rows": [
            {
                "site": site,
                "label": label,
                "predicted_pooled": pooled,
                "predicted_held_out": held,
            }
            for site, label, pooled, held in rows
        ],
    }
    data.update(limits)
    return data


def bare(*rows, **limits):
    """Return an input with no prediction column. Each row is (site, label)."""
    data = {
        "factor": "site",
        "rows": [{"site": site, "label": label} for site, label in rows],
    }
    data.update(limits)
    return data


def above(score_key, score, limit_key, limit):
    """The reason for a score above its maximum, at six decimals of each float."""
    return f"{score_key} {float(score):.6f} is above {limit_key} {float(limit):.6f}"


class RecorderSiteShortcutProbeTests(InputCheckTests):
    """Lookup gain of a recorder or a site, and the drop on a held-out value."""

    NAME = "recorder-site-shortcut-probe"
    OUTPUT_KEYS = (
        "outcome reasons factor row_count factor_value_count majority_label "
        "majority_accuracy lookup_accuracy lookup_gain lookups "
        "pooled_accuracy held_out_accuracy held_out_drop"
    ).split()

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand. N is 6. Label a is on four clips and b on two, so the
        # majority accuracy is 4/6 = 2/3. river is a, a, a, so its chosen
        # count is 3. forest is b, b, a, so its chosen count is 2. Lookup
        # accuracy is 5/6. The gain is 1/6. Pooled matches every label, so
        # its accuracy is 1. Held-out matches two of the six, so its
        # accuracy is 1/3. The drop is 2/3. Both are above 0.
        output = self.analyze(example_input(self.NAME))
        gain, drop = Fraction(1, 6), Fraction(2, 3)
        expected = {
            "outcome": "finding",
            "reasons": [
                above("lookup_gain", gain, "max_lookup_gain", 0),
                above("held_out_drop", drop, "max_held_out_drop", 0),
            ],
            "factor": "site",
            "row_count": 6,
            "factor_value_count": 2,
            "majority_label": "a",
            "majority_accuracy": float(Fraction(2, 3)),
            "lookup_accuracy": float(Fraction(5, 6)),
            "lookup_gain": float(gain),
            "lookups": [["forest", "b"], ["river", "a"]],
            "pooled_accuracy": float(Fraction(1, 1)),
            "held_out_accuracy": float(Fraction(1, 3)),
            "held_out_drop": float(drop),
        }
        self.assert_outcome(output, "finding", expected["reasons"][0])
        self.assertEqual(output, expected)
        self.assertEqual(output, example_output(self.NAME))

    def test_pass_when_both_differences_meet_their_limits(self):
        # By hand. N is 4. Label a is on three clips, so the majority
        # accuracy is 3/4. river contributes 2 and forest contributes 1,
        # so the lookup accuracy is 3/4 and the gain is 0. Both prediction
        # columns match every label, so each accuracy is 1 and the drop is 0.
        output = self.analyze(table(*EVEN, **LIMITS))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["row_count"], 4)
        self.assertEqual(output["factor_value_count"], 2)
        self.assertEqual(output["majority_label"], "a")
        self.assertEqual(output["majority_accuracy"], float(Fraction(3, 4)))
        self.assertEqual(output["lookup_accuracy"], float(Fraction(3, 4)))
        self.assertEqual(output["lookup_gain"], float(Fraction(0, 1)))
        self.assertEqual(output["lookups"], [["forest", "a"], ["river", "a"]])
        self.assertEqual(output["pooled_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(output["held_out_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(output["held_out_drop"], float(Fraction(0, 1)))

    def test_each_difference_is_a_finding_on_its_own(self):
        # By hand the worked sites have a lookup gain of 1/6. With every
        # prediction equal to the label, the drop is 0, which is not above 0.
        matched = tuple((site, label, label, label) for site, label, _p, _h in WORKED)
        lookup_only = self.analyze(table(*matched, **LIMITS))
        gain = Fraction(1, 6)
        self.assert_outcome(
            lookup_only, "finding", above("lookup_gain", gain, "max_lookup_gain", 0)
        )
        self.assertEqual(len(lookup_only["reasons"]), 1)
        self.assertEqual(lookup_only["lookup_gain"], float(gain))
        self.assertEqual(lookup_only["held_out_drop"], float(Fraction(0, 1)))
        # By hand HELD_WRONG has the same label counts as EVEN, so the gain
        # is 0. Pooled matches every label and held-out matches none, so the
        # drop is 1, which is above 0.
        drop_only = self.analyze(table(*HELD_WRONG, **LIMITS))
        self.assert_outcome(
            drop_only,
            "finding",
            above("held_out_drop", Fraction(1, 1), "max_held_out_drop", 0),
        )
        self.assertEqual(len(drop_only["reasons"]), 1)
        self.assertEqual(drop_only["lookup_gain"], float(Fraction(0, 1)))
        self.assertEqual(drop_only["pooled_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(drop_only["held_out_accuracy"], float(Fraction(0, 1)))
        self.assertEqual(drop_only["held_out_drop"], float(Fraction(1, 1)))

    def test_a_value_equal_to_its_limit_does_not_fail(self):
        # By hand. N is 4. Labels a and b have two clips each, so the tie
        # keeps a and the majority accuracy is 1/2. river is a twice and
        # forest is b twice, so the lookup accuracy is 1 and the gain is 1/2.
        # The limit 0.5 is the decimal 1/2. Pooled matches every label.
        # Held-out matches the second and the third, so its accuracy is 1/2
        # and the drop is 1/2, which equals its limit as well.
        gain = drop = Fraction(1, 2)
        self.assertFalse(gain > Fraction(str(0.5)))
        self.assertFalse(drop > Fraction(str(0.5)))
        rows = (
            ("river", "a", "a", "b"),
            ("river", "a", "a", "a"),
            ("forest", "b", "b", "b"),
            ("forest", "b", "b", "a"),
        )
        output = self.analyze(
            table(*rows, max_lookup_gain=0.5, max_held_out_drop=0.5)
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["lookup_gain"], float(gain))
        self.assertEqual(output["held_out_drop"], float(drop))
        self.assertEqual(output["majority_label"], "a")
        self.assertEqual(output["lookup_accuracy"], float(Fraction(1, 1)))

    def test_a_limit_that_prints_like_the_gain_can_still_fail(self):
        # By hand. Three clips, labels a, b and c, one each. The majority
        # tie keeps a, so the majority accuracy is 1/3. river holds a and b,
        # so its chosen count is 1, and forest holds c, so its chosen count
        # is 1. Lookup accuracy is 2/3 and the gain is 1/3. The limit is the
        # float nearest to 1/3. That float is below 1/3, so the fraction
        # comparison says the gain is above the limit. Both print as 0.333333.
        gain = Fraction(1, 3)
        limit = Fraction(str(float(gain)))
        self.assertGreater(gain, limit)
        self.assertFalse(float(gain) > float(limit))
        self.assertEqual(f"{float(gain):.6f}", f"{float(limit):.6f}")
        output = self.analyze(
            table(
                ("river", "a", "a", "a"),
                ("river", "b", "b", "b"),
                ("forest", "c", "c", "c"),
                max_lookup_gain=float(gain),
                max_held_out_drop=0,
            )
        )
        self.assert_outcome(
            output, "finding", above("lookup_gain", gain, "max_lookup_gain", limit)
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["lookup_gain"], float(gain))
        self.assertEqual(output["majority_accuracy"], float(Fraction(1, 3)))
        self.assertEqual(output["lookup_accuracy"], float(Fraction(2, 3)))

    def test_a_tie_keeps_the_smallest_label(self):
        # By hand. meadow holds b and a once each, so the tie keeps a and
        # the count stays 1. ridge holds a twice. The accuracy does not
        # depend on which tied label is kept. Names sort by the formed text.
        names = self.analyze(
            table(
                ("meadow", "b", "b", "b"),
                ("meadow", "a", "a", "a"),
                ("ridge", "a", "a", "a"),
                ("ridge", "a", "a", "a"),
                **LIMITS,
            )
        )
        self.assertEqual(names["lookups"], [["meadow", "a"], ["ridge", "a"]])
        self.assertEqual(names["lookup_accuracy"], float(Fraction(3, 4)))
        # A whole number comes before a name. 1 == True in Python, so the
        # type is checked. Site 1 holds 2 and "a" once each, so the tie
        # keeps 2.
        number = self.analyze(
            {
                "factor": "site",
                "rows": [
                    {"site": 1, "label": 2, "predicted_pooled": 2, "predicted_held_out": 2},
                    {"site": 1, "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                    {"site": "east", "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                    {"site": "east", "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                ],
                **LIMITS,
            }
        )
        self.assertEqual(number["lookups"], [[1, 2], ["east", "a"]])
        self.assertIsInstance(number["lookups"][0][0], int)
        self.assertIsInstance(number["lookups"][0][1], int)
        self.assertNotIsInstance(number["lookups"][0][1], bool)
        # Whole numbers sort by value. meadow holds 10 and 2 once each.
        values = self.analyze(
            {
                "factor": "site",
                "rows": [
                    {"site": "meadow", "label": 10, "predicted_pooled": 10, "predicted_held_out": 10},
                    {"site": "meadow", "label": 2, "predicted_pooled": 2, "predicted_held_out": 2},
                    {"site": "ridge", "label": 2, "predicted_pooled": 2, "predicted_held_out": 2},
                    {"site": "ridge", "label": 2, "predicted_pooled": 2, "predicted_held_out": 2},
                ],
                **LIMITS,
            }
        )
        self.assertEqual(values["lookups"], [["meadow", 2], ["ridge", 2]])
        self.assertIsInstance(values["lookups"][0][1], int)
        # The same rule chooses the overall majority. One clip of 1 and one
        # of "a": the tie keeps 1.
        overall = self.analyze(
            table((1, 1, 1, 1), ("east", "a", "a", "a"), **LIMITS)
        )
        self.assertEqual(overall["majority_label"], 1)
        self.assertIsInstance(overall["majority_label"], int)
        self.assertNotIsInstance(overall["majority_label"], bool)

    def test_an_undeclared_limit_is_undetermined(self):
        only_lookup = self.analyze(table(*EVEN, max_lookup_gain=0))
        self.assert_outcome(
            only_lookup,
            "undetermined",
            "max_held_out_drop is not declared, so held_out_drop was not judged",
        )
        self.assertEqual(len(only_lookup["reasons"]), 1)
        self.assertEqual(only_lookup["held_out_drop"], float(Fraction(0, 1)))
        only_drop = self.analyze(table(*EVEN, max_held_out_drop=0))
        self.assert_outcome(
            only_drop,
            "undetermined",
            "max_lookup_gain is not declared, so lookup_gain was not judged",
        )
        self.assertEqual(len(only_drop["reasons"]), 1)
        self.assertEqual(only_drop["lookup_gain"], float(Fraction(0, 1)))
        both = self.analyze(table(*EVEN))
        self.assertEqual(
            both["reasons"],
            [
                "max_lookup_gain is not declared, so lookup_gain was not judged",
                "max_held_out_drop is not declared, so held_out_drop was not judged",
            ],
        )
        self.assertEqual(both["outcome"], "undetermined")
        # null is the same as an absent key.
        again = table(*EVEN, max_lookup_gain=None, max_held_out_drop=None)
        self.assertEqual(self.analyze(again), both)
        # A gain above its limit is still a finding when the other limit is
        # absent. By hand the worked gain is 1/6 and the drop is 2/3.
        data = example_input(self.NAME)
        del data["max_held_out_drop"]
        output = self.analyze(data)
        self.assertEqual(
            output["reasons"],
            [
                above("lookup_gain", Fraction(1, 6), "max_lookup_gain", 0),
                "max_held_out_drop is not declared, so held_out_drop was not judged",
            ],
        )
        self.assertEqual(output["outcome"], "finding")
        self.assertEqual(output["held_out_drop"], float(Fraction(2, 3)))

    def test_absent_prediction_columns_leave_the_drop_null(self):
        # By hand the EVEN labels have a lookup gain of 0, so that check
        # passes. The drop was not computed.
        output = self.analyze(bare(("river", "a"), ("river", "a"), ("forest", "a"), ("forest", "b"), **LIMITS))
        self.assert_outcome(
            output,
            "undetermined",
            "predicted_pooled and predicted_held_out are absent, so the held-out drop was not computed",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertIsNone(output["pooled_accuracy"])
        self.assertIsNone(output["held_out_accuracy"])
        self.assertIsNone(output["held_out_drop"])
        self.assertEqual(output["lookup_gain"], float(Fraction(0, 1)))
        self.assertEqual(output["majority_accuracy"], float(Fraction(3, 4)))
        # One column on every row is not malformed. Its accuracy is returned
        # and the drop stays null. By hand these are the EVEN labels, so the
        # lookup gain is 0, and every pooled prediction matches.
        one = bare(
            ("river", "a"), ("river", "a"), ("forest", "a"), ("forest", "b"),
            max_lookup_gain=0, max_held_out_drop=0,
        )
        for row in one["rows"]:
            row["predicted_pooled"] = row["label"]
        partial = self.analyze(one)
        self.assert_outcome(
            partial,
            "undetermined",
            "predicted_held_out is absent, so the held-out drop was not computed",
        )
        self.assertEqual(len(partial["reasons"]), 1)
        self.assertEqual(partial["pooled_accuracy"], float(Fraction(1, 1)))
        self.assertIsNone(partial["held_out_accuracy"])
        self.assertIsNone(partial["held_out_drop"])
        # The other column alone, and a missing limit, are both named.
        other = bare(
            ("river", "a"), ("river", "a"), ("forest", "a"), ("forest", "b"),
            max_lookup_gain=0,
        )
        for row in other["rows"]:
            row["predicted_held_out"] = row["label"]
        named = self.analyze(other)
        self.assertEqual(
            named["reasons"],
            [
                "predicted_pooled is absent, so the held-out drop was not computed",
                "max_held_out_drop is not declared, so held_out_drop was not judged",
            ],
        )
        self.assertEqual(named["outcome"], "undetermined")
        self.assertEqual(named["held_out_accuracy"], float(Fraction(1, 1)))
        self.assertIsNone(named["pooled_accuracy"])
        # A lookup gain above its limit is still a finding. By hand the
        # worked sites without the prediction columns have a gain of 1/6.
        sites = bare(*((site, label) for site, label, _p, _h in WORKED), **LIMITS)
        finding = self.analyze(sites)
        self.assertEqual(finding["outcome"], "finding")
        self.assertEqual(
            finding["reasons"],
            [
                above("lookup_gain", Fraction(1, 6), "max_lookup_gain", 0),
                "predicted_pooled and predicted_held_out are absent, so the held-out drop was not computed",
            ],
        )
        self.assertEqual(finding["lookup_gain"], float(Fraction(1, 6)))
        self.assertIsNone(finding["held_out_drop"])

    def test_one_factor_value_skips_the_lookup(self):
        # By hand. Both clips are river. Labels a and b once each, so the
        # tie keeps a and both accuracies are 1/2. The gain is 0. It is
        # returned and not judged. Both predictions match, so the drop is 0.
        output = self.analyze(
            table(("river", "a", "a", "a"), ("river", "b", "b", "b"), **LIMITS)
        )
        self.assert_outcome(
            output,
            "undetermined",
            'factor "site" has 1 value, so the lookup was not judged',
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["factor_value_count"], 1)
        self.assertEqual(output["lookups"], [["river", "a"]])
        self.assertEqual(output["majority_label"], "a")
        self.assertEqual(output["lookup_gain"], float(Fraction(0, 1)))
        self.assertEqual(output["majority_accuracy"], float(Fraction(1, 2)))
        self.assertEqual(output["lookup_accuracy"], float(Fraction(1, 2)))
        self.assertEqual(output["held_out_drop"], float(Fraction(0, 1)))
        for key in self.OUTPUT_KEYS:
            self.assertIsNotNone(output[key], key)
        # An absent lookup limit is still named beside the one value.
        undeclared = self.analyze(
            table(("river", "a", "a", "a"), ("river", "b", "b", "b"), max_held_out_drop=0)
        )
        self.assertEqual(
            undeclared["reasons"],
            [
                'factor "site" has 1 value, so the lookup was not judged',
                "max_lookup_gain is not declared, so lookup_gain was not judged",
            ],
        )
        # A drop above its limit is still a finding. By hand pooled matches
        # both labels and held-out matches neither, so the drop is 1.
        low = self.analyze(
            table(("river", "a", "a", "b"), ("river", "b", "b", "a"), **LIMITS)
        )
        self.assert_outcome(low, "finding", "held_out_drop")
        self.assertEqual(
            low["reasons"],
            [
                above("held_out_drop", Fraction(1, 1), "max_held_out_drop", 0),
                'factor "site" has 1 value, so the lookup was not judged',
            ],
        )
        self.assertEqual(low["held_out_drop"], float(Fraction(1, 1)))
        self.assertEqual(low["lookup_gain"], float(Fraction(0, 1)))

    def test_a_negative_drop_is_not_a_finding(self):
        # By hand. N is 5. Label a is on four clips, so the majority
        # accuracy is 4/5. river contributes 2 and forest contributes 2,
        # so the lookup accuracy is 4/5 and the gain is 0. Pooled matches
        # three clips, accuracy 3/5. Held-out matches all five, accuracy 1.
        # The drop is 3/5 - 1 = -2/5, which is not above 0.
        output = self.analyze(table(*HELD_BETTER, **LIMITS))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["lookup_gain"], float(Fraction(0, 1)))
        self.assertEqual(output["pooled_accuracy"], float(Fraction(3, 5)))
        self.assertEqual(output["held_out_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(output["held_out_drop"], float(Fraction(-2, 5)))

    def test_a_factor_name_in_a_reason_is_written_as_json(self):
        name = 'the "mic" \\ é'
        output = self.analyze(
            {
                "factor": name,
                "rows": [{name: "river", "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"}],
                **LIMITS,
            }
        )
        self.assertEqual(
            output["reasons"],
            ['factor "the \\"mic\\" \\\\ é" has 1 value, so the lookup was not judged'],
        )
        self.assertEqual(output["factor"], name)

    def test_order_does_not_change_the_result(self):
        data = example_input(self.NAME)
        rows = list(data["rows"])
        for seed in range(8):
            random.Random(seed).shuffle(rows)
            shuffled = dict(data, rows=list(rows))
            self.assertEqual(self.analyze(data), self.analyze(shuffled))

    def test_composed_and_decomposed_accents_are_one_label(self):
        composed, decomposed = "\u00e9", "e\u0301"
        # The two spellings are one site and one label. By hand that label
        # is on two of the three clips, so it is the majority.
        output = self.analyze(
            table(
                (decomposed, decomposed, composed, composed),
                (composed, composed, decomposed, composed),
                ("forest", "b", "b", "b"),
                **LIMITS,
            )
        )
        self.assertEqual(output["factor_value_count"], 2)
        self.assertIn([composed, composed], output["lookups"])
        self.assertEqual(output["majority_label"], composed)

    def test_a_whole_number_and_a_name_are_different(self):
        # "1" and 1 are two labels. 1.0 is the same site as 1. 2e1 is 20,
        # and -0.0 is 0.
        output = self.analyze(
            table(("river", "1", "1", "1"), ("forest", 1, 1, 1), **LIMITS)
        )
        self.assertEqual(output["majority_label"], 1)
        self.assertIsInstance(output["majority_label"], int)
        self.assertEqual(output["lookups"], [["forest", 1], ["river", "1"]])
        same = self.analyze(
            {
                "factor": "site",
                "rows": [
                    {"site": 1, "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                    {"site": 1.0, "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                    {"site": 2, "label": "b", "predicted_pooled": "b", "predicted_held_out": "b"},
                ],
                **LIMITS,
            }
        )
        self.assertEqual(same["factor_value_count"], 2)
        self.assertEqual(same["lookups"][0][0], 1)
        written = self.analyze(
            {
                "factor": "site",
                "rows": [
                    {"site": 2e1, "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                    {"site": 20, "label": "b", "predicted_pooled": "b", "predicted_held_out": "b"},
                    {"site": -0.0, "label": "a", "predicted_pooled": "a", "predicted_held_out": "a"},
                    {"site": 0, "label": "b", "predicted_pooled": "b", "predicted_held_out": "b"},
                ],
                **LIMITS,
            }
        )
        self.assertEqual(written["factor_value_count"], 2)
        self.assertEqual([pair[0] for pair in written["lookups"]], [0, 20])

    def test_names_that_differ_only_by_spaces_or_joiners(self):
        with self.assertRaises(ValueError) as caught:
            self.analyze(table(("river", "a b", "a", "a"), ("forest", "a  b", "b", "b")))
        self.assertEqual(
            str(caught.exception),
            "label 'a  b' and 'a b' differ only in spaces or joiners",
        )
        with self.assertRaises(ValueError) as caught:
            self.analyze(table(("a b", "a", "a", "a"), ("a  b", "b", "b", "b")))
        self.assertEqual(
            str(caught.exception),
            "factor value 'a  b' and 'a b' differ only in spaces or joiners",
        )
        with self.assertRaises(ValueError) as caught:
            self.analyze(table(("river", "ab", "a\u200cb", "b"), ("forest", "c", "c", "c")))
        self.assertEqual(
            str(caught.exception),
            "label 'ab' and 'a\\u200cb' differ only in spaces or joiners",
        )

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for label in ("a ", "\u00ad"):
            message = fault_text("row 1: label", label)
            with self.subTest(label=label):
                with self.assertRaises(ValueError) as caught:
                    self.analyze(table(("river", label, "a", "a"), ("forest", "b", "b", "b")))
                self.assertEqual(str(caught.exception), message)

    def test_real_names_are_accepted(self):
        self.assertEqual(len(REAL_NAMES), 5)
        word = REAL_NAMES["a Persian word with U+200C"]
        output = self.analyze(table(("river", word, word, word), ("forest", word, word, word), **LIMITS))
        self.assertEqual(output["majority_label"], word)
        self.assertEqual(output["factor_value_count"], 2)
        rows = [(name, "a", "a", "a") for name in REAL_NAMES.values()]
        counted = self.analyze(table(*rows, **LIMITS))
        self.assertEqual(counted["row_count"], 5)
        self.assertEqual(counted["factor_value_count"], 5)

    def test_generated_names_follow_the_text_rule(self):
        texts = generated_texts(80, seed=71)
        texts += ["a" * 1000, "a" * 1001, "e\u0301" * 1000, "e\u0301" * 1001]
        names = refused = 0
        for text in texts:
            name = unicodedata.normalize("NFC", text)
            if not is_name(name):
                refused += 1
                with self.subTest(refused=text[:24], length=len(text)):
                    with self.assertRaises(ValueError):
                        self.analyze(table((text, "a", "a", "a"), ("forest", "b", "b", "b")))
                continue
            names += 1
            with self.subTest(name=name[:24], length=len(name)):
                output = self.analyze(
                    table((text, text, text, text), ("zzzz-fixed", "b", "b", "b"), **LIMITS)
                )
                self.assertIn([name, name], output["lookups"])
        self.assertGreater(names, 20)
        self.assertGreater(refused, 20)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        for value in (0, 1, 0.0, 1.0, 0.5):
            with self.subTest(maximum=value):
                analyze(table(*EVEN, max_lookup_gain=value, max_held_out_drop=value))
        outside = (
            math.nextafter(0.0, -1.0),
            math.nextafter(1.0, 2.0),
            10**400,
            -(10**400),
            math.inf,
            -math.inf,
            math.nan,
            True,
            False,
            "0",
            1.5,
            -0.1,
        )
        for value in outside:
            with self.subTest(maximum=value):
                with self.assertRaises(ValueError):
                    analyze(table(*EVEN, max_lookup_gain=value))
                with self.assertRaises(ValueError):
                    analyze(table(*EVEN, max_held_out_drop=value))
        # A whole number at either end, and the same number written as a
        # float, is a label and a factor value. It is written back as an int.
        for value in (0, 10**15, 1.0, 2e1, 6.0):
            with self.subTest(whole=value):
                output = analyze(
                    {
                        "factor": "site",
                        "rows": [
                            {
                                "site": value,
                                "label": value,
                                "predicted_pooled": value,
                                "predicted_held_out": value,
                            },
                            {
                                "site": "other",
                                "label": "a",
                                "predicted_pooled": "a",
                                "predicted_held_out": "a",
                            },
                        ],
                        **LIMITS,
                    }
                )
                self.assertEqual(output["lookups"][0], [int(value), int(value)])
                self.assertIsInstance(output["lookups"][0][0], int)
                self.assertNotIsInstance(output["lookups"][0][0], bool)
        for value in (-1, 10**15 + 1, 1.5, True, False, 10**400, -(10**400)):
            with self.subTest(rejected=value):
                for key in ("site", "label", "predicted_pooled", "predicted_held_out"):
                    bad = table(*EVEN, **LIMITS)
                    bad["rows"][0][key] = value
                    with self.assertRaises(ValueError) as caught:
                        analyze(bad)
                    self.assertNotIsInstance(caught.exception, OverflowError)
        # 1 and 100000 rows are inside. 0 and 100001 are outside, and the
        # length is refused before a row is read.
        self.assertEqual(
            analyze({"factor": "site", "rows": [{"site": "river", "label": "a"}], **LIMITS})[
                "row_count"
            ],
            1,
        )
        wide = table(
            *[
                (
                    "river" if i % 2 == 0 else "forest",
                    "a" if i % 4 < 2 else "b",
                    "a" if i % 4 < 2 else "b",
                    "a" if i % 4 < 2 else "b",
                )
                for i in range(100000)
            ],
            **LIMITS,
        )
        self.assertEqual(analyze(wide)["row_count"], 100000)
        with self.assertRaisesRegex(ValueError, "1 to 100000"):
            analyze({"factor": "site", "rows": []})
        bad = [{"site": "a ", "label": "a"}]
        bad += [{"site": "river", "label": "a"}] * 100000
        with self.assertRaises(ValueError) as caught:
            analyze({"factor": "site", "rows": bad})
        self.assertIn("1 to 100000", str(caught.exception))
        self.assertNotIn("character", str(caught.exception))

    def test_absent_null_and_wrong_type_for_every_key(self):
        self.assert_requires("factor", "rows")
        analyze = self.analyze
        for value in (None, 1, 1.5, True, []):
            with self.subTest(factor=value):
                with self.assertRaises(ValueError):
                    analyze({"factor": value, "rows": [{"site": "river", "label": "a"}]})
        for value in (None, "text", 1, 1.5, True, {}):
            with self.subTest(rows=value):
                with self.assertRaises(ValueError):
                    analyze({"factor": "site", "rows": value})
        bare_input = self.analyze(table(*EVEN))
        nulled = self.analyze(table(*EVEN, max_lookup_gain=None, max_held_out_drop=None))
        self.assertEqual(bare_input, nulled)
        for key in ("max_lookup_gain", "max_held_out_drop"):
            for value in ("0", True, False, [], {}):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        analyze(table(*EVEN, **{key: value}))
        for key in ("label", "site"):
            missing = table(*EVEN, **LIMITS)
            del missing["rows"][1][key]
            with self.subTest(lacks=key):
                with self.assertRaises(ValueError) as caught:
                    analyze(missing)
                self.assertEqual(str(caught.exception), f"row 2 lacks {key}")
        for key in ("label", "site", "predicted_pooled", "predicted_held_out"):
            for value in (None, True, 1.5, [], {}):
                bad = table(*EVEN, **LIMITS)
                bad["rows"][0][key] = value
                with self.subTest(key=key, value=type(value).__name__):
                    with self.assertRaises(ValueError):
                        analyze(bad)

    def test_a_null_prediction_column_is_an_absent_column(self):
        # Each set of columns gives the same output whether its keys are null
        # on every row or left out. By hand the worked lookup gain is 1/6,
        # which is above 0, so the finding stays without a prediction.
        for keys in (
            ("predicted_pooled",),
            ("predicted_held_out",),
            ("predicted_pooled", "predicted_held_out"),
        ):
            with self.subTest(keys=keys):
                nulled, absent = example_input(self.NAME), example_input(self.NAME)
                for one, two in zip(nulled["rows"], absent["rows"]):
                    for key in keys:
                        one[key] = None
                        del two[key]
                output = self.analyze(nulled)
                self.assertEqual(output, self.analyze(absent))
                self.assertEqual(output["outcome"], "finding")
                self.assertEqual(output["lookup_gain"], float(Fraction(1, 6)))
                self.assertIsNone(output["held_out_drop"])
        # null on some rows is a key on some rows, whichever row holds it.
        for key in ("predicted_pooled", "predicted_held_out"):
            for at in (0, -1):
                with self.subTest(key=key, at=at):
                    mixed = example_input(self.NAME)
                    mixed["rows"][at][key] = None
                    with self.assertRaisesRegex(ValueError, f"{key} is present in some rows only"):
                        self.analyze(mixed)

    def test_malformed_input(self):
        analyze = self.analyze
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        with self.assertRaisesRegex(ValueError, "must be a JSON object"):
            analyze({"factor": "site", "rows": ["a"], **LIMITS})
        # A factor that no row carries.
        with self.assertRaises(ValueError) as caught:
            analyze({"factor": "recorder", "rows": [{"label": "a", "site": "river"}]})
        self.assertEqual(str(caught.exception), "row 1 lacks recorder")
        for name in ("label", "predicted_pooled", "predicted_held_out"):
            with self.subTest(factor=name):
                with self.assertRaisesRegex(ValueError, f"factor must not be {name}"):
                    analyze({"factor": name, "rows": [{name: "a", "label": "a"}]})
        # A prediction column on some rows only.
        mixed = table(*EVEN, **LIMITS)
        del mixed["rows"][1]["predicted_pooled"]
        with self.assertRaisesRegex(ValueError, "predicted_pooled is present in some rows only"):
            analyze(mixed)
        mixed = table(*EVEN, **LIMITS)
        del mixed["rows"][0]["predicted_held_out"]
        with self.assertRaisesRegex(ValueError, "predicted_held_out is present in some rows only"):
            analyze(mixed)
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["rows"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        collided = json.loads(json.dumps(base))
        collided["rows"][0]["e\u0301"] = 1
        collided["rows"][0]["\u00e9"] = 2
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)
        spaced = json.loads(json.dumps(base))
        spaced["rows"][0][" a"] = 1
        with self.assertRaises(ValueError):
            analyze(spaced)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(
            dict(example_input(self.NAME), max_lookup_gain=2),
            "max_lookup_gain",
        )
        folded = example_input(self.NAME)
        folded["rows"][0]["label"] = 1.5
        self.assert_command_rejects(folded, "label")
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
            text = plain.decode("utf-8").rstrip()[:-1] + ', "zz": [-1e-400]}'
            file.write_text(text, encoding="utf-8")
            tiny = command(self.NAME, str(file))
            self.assertNotEqual(tiny.returncode, 0)
            self.assertEqual(tiny.stdout, "")
            self.assertIn("a float does not hold the number", tiny.stderr)
        # A label nested 100000 deep is a value of the wrong type. The helper
        # must not walk it, so this raises ValueError rather than RecursionError.
        deep = []
        for _ in range(100000):
            deep = [deep]
        data = example_input(self.NAME)
        data["rows"][0]["label"] = deep
        with self.assertRaises(ValueError):
            self.analyze(data)

    def test_the_output_does_not_grow_with_the_rows(self):
        def size(count):
            rows = tuple(
                (
                    "river" if i % 2 == 0 else "forest",
                    "a" if i % 4 < 2 else "b",
                    "a" if i % 4 < 2 else "b",
                    "a" if i % 4 < 2 else "b",
                )
                for i in range(count)
            )
            data = table(*rows, **LIMITS)
            output = self.analyze(data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(size(80), size(40))
