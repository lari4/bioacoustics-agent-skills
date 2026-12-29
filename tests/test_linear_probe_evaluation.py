"""Tests for the linear-probe-evaluation skill.

Every expected number carries a comment that names its route: by hand from
the confusion counts, or the float nearest to a fraction written here. The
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
    "Score a linear probe on frozen embeddings against the majority baseline "
    "on grouped folds."
)

# The worked example, invented. True counts a 4, b 2, c 1.
WORKED = (
    (1, "east", "a", "a"),
    (2, "east", "a", "a"),
    (1, "west", "a", "b"),
    (1, "west", "a", "c"),
    (1, "west", "b", "b"),
    (2, "north", "b", "b"),
    (2, "north", "c", "a"),
)
# The same label pairs, with no group in two folds.
SEPARATED = (
    (1, "west", "a", "a"),
    (1, "west", "a", "a"),
    (1, "west", "a", "b"),
    (1, "west", "a", "c"),
    (1, "west", "b", "b"),
    (2, "north", "b", "b"),
    (2, "north", "c", "a"),
)
# Two labels, both correct, two groups, no group shared. A tie keeps "a".
PERFECT = (
    (1, "g1", "a", "a"),
    (1, "g1", "b", "b"),
    (2, "g2", "a", "a"),
    (2, "g2", "b", "b"),
)
MEET = {"min_balanced_accuracy_gain": 0, "min_macro_f1_gain": 0}


def table(*rows, **limits):
    """Return an input with one object per row of (fold, group, label, predicted)."""
    data = {
        "predictions": [
            {"fold": fold, "group": group, "label": label, "predicted": predicted}
            for fold, group, label, predicted in rows
        ]
    }
    data.update(limits)
    return data


def line(gain_key, gain, limit_key, limit):
    """The reason for a gain below its minimum, at six decimals of each float."""
    return (
        f"{gain_key} {float(gain):.6f} is below {limit_key} {float(limit):.6f}"
    )


class LinearProbeEvaluationTests(InputCheckTests):
    """Balanced accuracy and macro-F1 of a probe against the majority baseline."""

    NAME = "linear-probe-evaluation"
    OUTPUT_KEYS = (
        "outcome reasons clip_count fold_count true_label_count class_count "
        "majority_label balanced_accuracy baseline_balanced_accuracy "
        "balanced_accuracy_gain macro_f1 baseline_macro_f1 macro_f1_gain "
        "groups_in_two_folds"
    ).split()

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand. Recall is 2/4, 2/2 and 0/1, so balanced accuracy is
        # (1/2 + 1 + 0) / 3 = 1/2. The baseline is 1/3. The gain is 1/6.
        # F1 is 4/7, 4/5 and 0, so macro-F1 is 16/35. The baseline F1 of a
        # is 8/11 and the other two are 0, so the baseline macro-F1 is 8/33.
        # The gain is 248/1155. Both gains are above 0. east is in two folds.
        output = self.analyze(example_input(self.NAME))
        expected = {
            "outcome": "finding",
            "reasons": ['group "east" is in 2 folds'],
            "clip_count": 7,
            "fold_count": 2,
            "true_label_count": 3,
            "class_count": 3,
            "majority_label": "a",
            "balanced_accuracy": float(Fraction(1, 2)),
            "baseline_balanced_accuracy": float(Fraction(1, 3)),
            "balanced_accuracy_gain": float(Fraction(1, 6)),
            "macro_f1": float(Fraction(16, 35)),
            "baseline_macro_f1": float(Fraction(8, 33)),
            "macro_f1_gain": float(Fraction(248, 1155)),
            "groups_in_two_folds": ["east"],
        }
        self.assert_outcome(output, "finding", expected["reasons"][0])
        self.assertEqual(output, expected)
        self.assertEqual(output, example_output(self.NAME))
        # The same label pairs with the groups separated have the same scores.
        separated = self.analyze(table(*SEPARATED, **MEET))
        for key in self.OUTPUT_KEYS:
            if key not in ("outcome", "reasons", "groups_in_two_folds"):
                self.assertEqual(separated[key], expected[key], key)
        self.assert_outcome(separated, "pass")
        self.assertEqual(separated["groups_in_two_folds"], [])

    def test_pass_when_both_gains_meet_their_minima(self):
        # By hand. Recall is 1 and 1, so balanced accuracy is 1 and the
        # baseline is 1/2. The gain is 1/2. Macro-F1 is 1. The baseline F1
        # of a is 2/3 and of b is 0, so the baseline macro-F1 is 1/3. The
        # gain is 2/3. Both are above 0. No group is shared.
        output = self.analyze(table(*PERFECT, **MEET))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["clip_count"], 4)
        self.assertEqual(output["fold_count"], 2)
        self.assertEqual(output["true_label_count"], 2)
        self.assertEqual(output["class_count"], 2)
        self.assertEqual(output["majority_label"], "a")
        self.assertEqual(output["balanced_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(output["baseline_balanced_accuracy"], float(Fraction(1, 2)))
        self.assertEqual(output["balanced_accuracy_gain"], float(Fraction(1, 2)))
        self.assertEqual(output["macro_f1"], float(Fraction(1, 1)))
        self.assertEqual(output["baseline_macro_f1"], float(Fraction(1, 3)))
        self.assertEqual(output["macro_f1_gain"], float(Fraction(2, 3)))
        self.assertEqual(output["groups_in_two_folds"], [])

    def test_each_gain_is_a_finding_on_its_own(self):
        # By hand the separated table has the worked scores. The balanced
        # accuracy gain is 1/6. A minimum of 0.2 is 1/5, and 1/6 is below it.
        # The macro-F1 gain is 248/1155, which is above 0.
        low_accuracy = self.analyze(
            table(*SEPARATED, min_balanced_accuracy_gain=0.2, min_macro_f1_gain=0)
        )
        gain, limit = Fraction(1, 6), Fraction(str(0.2))
        self.assertLess(gain, limit)
        self.assert_outcome(
            low_accuracy,
            "finding",
            line("balanced_accuracy_gain", gain, "min_balanced_accuracy_gain", limit),
        )
        self.assertEqual(len(low_accuracy["reasons"]), 1)
        self.assertEqual(low_accuracy["balanced_accuracy_gain"], float(gain))
        # The macro-F1 gain 248/1155 is below 1/2. The other gain is above 0.
        low_macro = self.analyze(
            table(*SEPARATED, min_balanced_accuracy_gain=0, min_macro_f1_gain=0.5)
        )
        macro_gain, macro_limit = Fraction(248, 1155), Fraction(str(0.5))
        self.assertLess(macro_gain, macro_limit)
        self.assert_outcome(
            low_macro,
            "finding",
            line("macro_f1_gain", macro_gain, "min_macro_f1_gain", macro_limit),
        )
        self.assertEqual(len(low_macro["reasons"]), 1)
        self.assertEqual(low_macro["macro_f1_gain"], float(macro_gain))

    def test_a_shared_group_is_a_finding(self):
        # east is in folds 1, 2 and 3. The count is the number of folds.
        output = self.analyze(
            table(
                (1, "east", "a", "a"),
                (2, "east", "b", "b"),
                (3, "east", "a", "a"),
                **MEET,
            )
        )
        self.assert_outcome(output, "finding", 'group "east" is in 3 folds')
        self.assertEqual(output["reasons"], ['group "east" is in 3 folds'])
        self.assertEqual(output["groups_in_two_folds"], ["east"])
        # A whole number sorts before a name. Both groups are in two folds.
        ordered = self.analyze(
            table(
                (1, 2, "a", "a"),
                (2, 2, "b", "b"),
                (1, "east", "a", "a"),
                (2, "east", "b", "b"),
                **MEET,
            )
        )
        self.assertEqual(
            ordered["reasons"],
            ['group 2 is in 2 folds', 'group "east" is in 2 folds'],
        )
        self.assertEqual(ordered["groups_in_two_folds"], [2, "east"])
        self.assertIsInstance(ordered["groups_in_two_folds"][0], int)

    def test_a_gain_equal_to_its_minimum_does_not_fail(self):
        # By hand the perfect table has a balanced-accuracy gain of 1/2.
        # The minimum 0.5 is the decimal 1/2, so the gain is not below it.
        # The macro-F1 gain is 2/3, which is above 0.
        exact = Fraction(1, 2)
        self.assertFalse(exact < Fraction(str(0.5)))
        output = self.analyze(
            table(*PERFECT, min_balanced_accuracy_gain=0.5, min_macro_f1_gain=0)
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["balanced_accuracy_gain"], float(exact))
        # By hand, both clips predicted a. Recall is 1 and 0, so balanced
        # accuracy is 1/2, the baseline is 1/2 and the gain is 0. Macro-F1
        # is 1/3 and the baseline is the same prediction, so that gain is 0.
        zero = self.analyze(
            table((1, "g1", "a", "a"), (2, "g2", "b", "a"), **MEET)
        )
        self.assert_outcome(zero, "pass")
        self.assertEqual(zero["balanced_accuracy"], float(Fraction(1, 2)))
        self.assertEqual(zero["balanced_accuracy_gain"], float(Fraction(0, 1)))
        self.assertEqual(zero["macro_f1"], float(Fraction(1, 3)))
        self.assertEqual(zero["macro_f1_gain"], float(Fraction(0, 1)))

    def test_a_limit_that_prints_like_the_gain_can_still_fail(self):
        # By hand. Eleven clips of a, two of them predicted a, and one clip
        # of b predicted b. Recall is 2/11 and 1. Balanced accuracy is
        # (2/11 + 1) / 2 = 13/22. The baseline is 1/2. The gain is 1/11.
        # The minimum is the float nearest to 1/11. Its decimal is above
        # 1/11, so the fraction comparison fails. The two floats are equal,
        # so a comparison of the floats would not. Both print as 0.090909.
        gain = Fraction(1, 11)
        limit = Fraction(str(float(gain)))
        self.assertLess(gain, limit)
        self.assertFalse(float(gain) < float(limit))
        self.assertEqual(f"{float(gain):.6f}", f"{float(limit):.6f}")
        rows = [(1, "ga", "a", "a")] * 2 + [(1, "ga", "a", "b")] * 9
        rows.append((2, "gb", "b", "b"))
        output = self.analyze(
            table(*rows, min_balanced_accuracy_gain=float(gain), min_macro_f1_gain=-1)
        )
        self.assert_outcome(
            output,
            "finding",
            line("balanced_accuracy_gain", gain, "min_balanced_accuracy_gain", limit),
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertEqual(output["balanced_accuracy_gain"], float(gain))
        self.assertEqual(output["balanced_accuracy"], float(Fraction(13, 22)))

    def test_a_probe_below_the_baseline_fails_a_minimum_of_zero(self):
        # By hand. Neither clip is correct. Recall is 0 and 0, so balanced
        # accuracy is 0 and the gain over 1/2 is -1/2. Both F1 scores are 0,
        # so macro-F1 is 0. The baseline macro-F1 is 1/3 and the gain is -1/3.
        output = self.analyze(
            table((1, "g1", "a", "b"), (2, "g2", "b", "a"), **MEET)
        )
        accuracy, macro = Fraction(-1, 2), Fraction(-1, 3)
        self.assert_outcome(
            output,
            "finding",
            line("balanced_accuracy_gain", accuracy, "min_balanced_accuracy_gain", 0),
            line("macro_f1_gain", macro, "min_macro_f1_gain", 0),
        )
        self.assertEqual(
            output["reasons"],
            [
                line("balanced_accuracy_gain", accuracy, "min_balanced_accuracy_gain", 0),
                line("macro_f1_gain", macro, "min_macro_f1_gain", 0),
            ],
        )
        self.assertEqual(output["balanced_accuracy"], float(Fraction(0, 1)))
        self.assertEqual(output["balanced_accuracy_gain"], float(accuracy))
        self.assertEqual(output["macro_f1"], float(Fraction(0, 1)))
        self.assertEqual(output["baseline_macro_f1"], float(Fraction(1, 3)))
        self.assertEqual(output["macro_f1_gain"], float(macro))
        self.assertEqual(output["groups_in_two_folds"], [])

    def test_an_undeclared_minimum_is_undetermined(self):
        only_accuracy = self.analyze(
            table(*PERFECT, min_balanced_accuracy_gain=0)
        )
        self.assert_outcome(
            only_accuracy,
            "undetermined",
            "min_macro_f1_gain is not declared, so macro_f1_gain was not judged",
        )
        self.assertEqual(len(only_accuracy["reasons"]), 1)
        self.assertEqual(only_accuracy["macro_f1_gain"], float(Fraction(2, 3)))
        only_macro = self.analyze(table(*PERFECT, min_macro_f1_gain=0))
        self.assert_outcome(
            only_macro,
            "undetermined",
            "min_balanced_accuracy_gain is not declared, so balanced_accuracy_gain was not judged",
        )
        self.assertEqual(len(only_macro["reasons"]), 1)
        both = self.analyze(table(*PERFECT))
        self.assertEqual(
            both["reasons"],
            [
                "min_balanced_accuracy_gain is not declared, so balanced_accuracy_gain was not judged",
                "min_macro_f1_gain is not declared, so macro_f1_gain was not judged",
            ],
        )
        self.assertEqual(both["outcome"], "undetermined")
        # null is the same as an absent key.
        again = table(
            *PERFECT,
            min_balanced_accuracy_gain=None,
            min_macro_f1_gain=None,
        )
        self.assertEqual(self.analyze(again), both)
        # A shared group is still a finding when neither minimum is declared.
        data = example_input(self.NAME)
        del data["min_balanced_accuracy_gain"]
        del data["min_macro_f1_gain"]
        output = self.analyze(data)
        self.assertEqual(
            output["reasons"],
            [
                'group "east" is in 2 folds',
                "min_balanced_accuracy_gain is not declared, so balanced_accuracy_gain was not judged",
                "min_macro_f1_gain is not declared, so macro_f1_gain was not judged",
            ],
        )
        self.assertEqual(output["outcome"], "finding")
        self.assertEqual(output["balanced_accuracy_gain"], float(Fraction(1, 6)))

    def test_one_fold_skips_the_group_check(self):
        # By hand, the same perfect scores as two clips of two labels:
        # balanced-accuracy gain 1/2, macro-F1 gain 2/3. Both groups are in
        # the only fold, and that check does not run.
        output = self.analyze(
            table((1, "g1", "a", "a"), (1, "g2", "b", "b"), **MEET)
        )
        self.assert_outcome(
            output,
            "undetermined",
            "there is 1 fold, so a group in two folds was not checked",
        )
        self.assertEqual(len(output["reasons"]), 1)
        self.assertIsNone(output["groups_in_two_folds"])
        self.assertEqual(output["balanced_accuracy_gain"], float(Fraction(1, 2)))
        self.assertEqual(output["macro_f1_gain"], float(Fraction(2, 3)))
        for key in self.OUTPUT_KEYS:
            if key != "groups_in_two_folds":
                self.assertIsNotNone(output[key], key)
        # A gain below its minimum is still a finding. The group list stays null.
        # By hand the gain is -1/2 and the macro-F1 gain is -1/3, as below.
        low = self.analyze(
            table((1, "g1", "a", "b"), (1, "g2", "b", "a"), **MEET)
        )
        self.assert_outcome(low, "finding", "there is 1 fold")
        self.assertEqual(low["reasons"][-1], "there is 1 fold, so a group in two folds was not checked")
        self.assertIsNone(low["groups_in_two_folds"])
        self.assertEqual(low["balanced_accuracy_gain"], float(Fraction(-1, 2)))

    def test_one_true_label_cannot_be_a_pass(self):
        # By hand. Both clips are a and both are predicted a. Recall is 1,
        # the baseline is 1 and both gains are 0. The result cannot be a pass.
        met = self.analyze(
            table((1, "g1", "a", "a"), (2, "g2", "a", "a"), **MEET)
        )
        self.assert_outcome(
            met,
            "undetermined",
            "there is 1 true label, so the result cannot be a pass",
        )
        self.assertEqual(len(met["reasons"]), 1)
        self.assertEqual(met["true_label_count"], 1)
        self.assertEqual(met["class_count"], 1)
        self.assertEqual(met["balanced_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(met["baseline_balanced_accuracy"], float(Fraction(1, 1)))
        self.assertEqual(met["balanced_accuracy_gain"], float(Fraction(0, 1)))
        self.assertEqual(met["macro_f1"], float(Fraction(1, 1)))
        self.assertEqual(met["macro_f1_gain"], float(Fraction(0, 1)))
        self.assertEqual(met["groups_in_two_folds"], [])
        # By hand. One of two clips is correct, so the recall is 1/2 and the
        # gain over the baseline 1 is -1/2. The predicted label b is never
        # true. F1 of a is 2/3 and F1 of b is 0, so macro-F1 is 1/3. The
        # baseline macro-F1 is 1/2 and the gain is -1/6. Both gains fail a
        # minimum of 0, and the one-label check is still reported.
        low = self.analyze(
            table((1, "g1", "a", "a"), (2, "g2", "a", "b"), **MEET)
        )
        self.assert_outcome(low, "finding", "there is 1 true label")
        self.assertEqual(
            low["reasons"],
            [
                line(
                    "balanced_accuracy_gain",
                    Fraction(-1, 2),
                    "min_balanced_accuracy_gain",
                    0,
                ),
                line("macro_f1_gain", Fraction(-1, 6), "min_macro_f1_gain", 0),
                "there is 1 true label, so the result cannot be a pass",
            ],
        )
        self.assertEqual(low["true_label_count"], 1)
        self.assertEqual(low["class_count"], 2)
        self.assertEqual(low["balanced_accuracy"], float(Fraction(1, 2)))
        self.assertEqual(low["balanced_accuracy_gain"], float(Fraction(-1, 2)))
        self.assertEqual(low["macro_f1"], float(Fraction(1, 3)))
        self.assertEqual(low["baseline_macro_f1"], float(Fraction(1, 2)))
        self.assertEqual(low["macro_f1_gain"], float(Fraction(-1, 6)))
        self.assertEqual(low["groups_in_two_folds"], [])

    def test_a_label_predicted_but_never_true_stays_in_macro_f1(self):
        # By hand. True counts a 2 and b 2. Predicted counts a 2, b 1 and c 1.
        # Correct counts a 2, b 1 and c 0. c is predicted and never true, so
        # balanced accuracy averages the two true recalls, (1 + 1/2) / 2 = 3/4,
        # not a mean that includes c. The gain over 1/2 is 1/4. F1 is 1, 2/3
        # and 0, so macro-F1 over the three classes is 5/9. The baseline
        # macro-F1 is 2/9 and the gain is 1/3.
        output = self.analyze(
            table(
                (1, "g1", "a", "a"),
                (1, "g1", "a", "a"),
                (2, "g2", "b", "b"),
                (2, "g2", "b", "c"),
                **MEET,
            )
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["true_label_count"], 2)
        self.assertEqual(output["class_count"], 3)
        self.assertEqual(output["majority_label"], "a")
        self.assertEqual(output["balanced_accuracy"], float(Fraction(3, 4)))
        self.assertEqual(output["baseline_balanced_accuracy"], float(Fraction(1, 2)))
        self.assertEqual(output["balanced_accuracy_gain"], float(Fraction(1, 4)))
        self.assertEqual(output["macro_f1"], float(Fraction(5, 9)))
        self.assertEqual(output["baseline_macro_f1"], float(Fraction(2, 9)))
        self.assertEqual(output["macro_f1_gain"], float(Fraction(1, 3)))

    def test_the_majority_tie_keeps_the_smallest(self):
        # Equal counts. A whole number comes before a name, numbers by value,
        # names by the formed text. 1 == True in Python, so the type is checked.
        number = self.analyze(
            table((1, "g1", 1, 1), (2, "g2", "a", "a"), **MEET)
        )
        self.assertEqual(number["majority_label"], 1)
        self.assertIsInstance(number["majority_label"], int)
        self.assertNotIsInstance(number["majority_label"], bool)
        self.assertEqual(number["true_label_count"], 2)
        names = self.analyze(
            table((1, "g1", "b", "b"), (2, "g2", "a", "a"), **MEET)
        )
        self.assertEqual(names["majority_label"], "a")
        values = self.analyze(
            table((1, "g1", 10, 10), (2, "g2", 2, 2), **MEET)
        )
        self.assertEqual(values["majority_label"], 2)
        self.assertIsInstance(values["majority_label"], int)

    def test_a_whole_number_and_a_name_are_different(self):
        # "1" and 1 are two classes. 1.0 is the same fold as 1, so the group
        # is not shared. 2e1 is 20, and -0.0 is 0.
        split = self.analyze(
            table((1, "g1", "1", "1"), (2, "g2", 1, 1), **MEET)
        )
        self.assertEqual(split["true_label_count"], 2)
        self.assertEqual(split["class_count"], 2)
        self.assertEqual(split["majority_label"], 1)
        self.assertIsInstance(split["majority_label"], int)
        same_fold = self.analyze(
            table((1, "g", "a", "a"), (1.0, "g", "b", "b"), (2, "h", "a", "a"), **MEET)
        )
        self.assertEqual(same_fold["fold_count"], 2)
        self.assertEqual(same_fold["groups_in_two_folds"], [])
        self.assert_outcome(same_fold, "pass")
        written = self.analyze(
            table((2e1, "g", "a", "a"), (20, "g", "b", "b"), (1, "h", "a", "a"), **MEET)
        )
        self.assertEqual(written["fold_count"], 2)
        self.assertEqual(written["groups_in_two_folds"], [])
        zero = self.analyze(
            table((0, "g", "a", "a"), (-0.0, "g", "b", "b"), (1, "h", "a", "a"), **MEET)
        )
        self.assertEqual(zero["fold_count"], 2)
        self.assertEqual(zero["groups_in_two_folds"], [])

    def test_order_does_not_change_the_result(self):
        data = example_input(self.NAME)
        rows = list(data["predictions"])
        for seed in range(8):
            random.Random(seed).shuffle(rows)
            shuffled = dict(data, predictions=list(rows))
            self.assertEqual(self.analyze(data), self.analyze(shuffled))

    def test_composed_and_decomposed_accents_are_one_label(self):
        composed, decomposed = "\u00e9", "e\u0301"
        output = self.analyze(
            table((1, "g1", decomposed, composed), (2, "g2", "b", "b"), **MEET)
        )
        self.assertEqual(output["true_label_count"], 2)
        self.assertEqual(output["class_count"], 2)
        self.assertEqual(output["balanced_accuracy"], float(Fraction(1, 1)))

    def test_a_group_name_in_a_reason_is_written_as_json(self):
        name = 'the "bird" \\ é'
        output = self.analyze(
            table((1, name, "a", "a"), (2, name, "b", "b"), **MEET)
        )
        self.assertEqual(
            output["reasons"][0],
            'group "the \\"bird\\" \\\\ é" is in 2 folds',
        )
        self.assertEqual(output["groups_in_two_folds"], [name])

    def test_group_reasons_stop_at_twenty(self):
        def shared(count):
            rows = []
            for number in range(count):
                rows.append((1, number, "a", "a"))
                rows.append((2, number, "b", "b"))
            return self.analyze(
                table(
                    *rows,
                    min_balanced_accuracy_gain=-1,
                    min_macro_f1_gain=-1,
                )
            )

        # By hand each group is in two folds. A minimum of -1 is the bottom
        # of the range, and a gain is not below it.
        twenty = shared(20)
        self.assertEqual(
            twenty["reasons"],
            [f"group {number} is in 2 folds" for number in range(20)],
        )
        self.assertEqual(twenty["groups_in_two_folds"], list(range(20)))
        self.assertEqual(len(twenty["reasons"]), 20)
        more = shared(21)
        self.assertEqual(
            more["reasons"],
            [f"group {number} is in 2 folds" for number in range(20)]
            + ["1 more groups are not listed"],
        )
        self.assertEqual(more["groups_in_two_folds"], list(range(21)))
        self.assertEqual(more["outcome"], "finding")

    def test_names_that_differ_only_by_spaces_or_joiners(self):
        with self.assertRaises(ValueError) as caught:
            self.analyze(
                table((1, "g1", "a b", "a"), (2, "g2", "a  b", "b"))
            )
        self.assertEqual(
            str(caught.exception),
            "label 'a  b' and 'a b' differ only in spaces or joiners",
        )
        with self.assertRaises(ValueError) as caught:
            self.analyze(table((1, "g", "a b", "a  b")))
        self.assertEqual(
            str(caught.exception),
            "label 'a  b' and 'a b' differ only in spaces or joiners",
        )
        with self.assertRaises(ValueError) as caught:
            self.analyze(table((1, "g1", "ab", "a"), (2, "g2", "a\u200cb", "b")))
        self.assertEqual(
            str(caught.exception),
            "label 'ab' and 'a\\u200cb' differ only in spaces or joiners",
        )

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for label in ("a ", "\u00ad"):
            message = fault_text("prediction 1: label", label)
            with self.subTest(label=label):
                with self.assertRaises(ValueError) as caught:
                    self.analyze(table((1, "g", label, "a")))
                self.assertEqual(str(caught.exception), message)

    def test_real_names_are_accepted(self):
        self.assertEqual(len(REAL_NAMES), 5)
        word = REAL_NAMES["a Persian word with U+200C"]
        output = self.analyze(
            table((1, "g1", word, word), (2, "g2", word, word), **MEET)
        )
        self.assertEqual(output["majority_label"], word)
        self.assertEqual(output["true_label_count"], 1)
        rows = [
            (number, name, "a", "a")
            for number, name in enumerate(REAL_NAMES.values())
        ]
        counted = self.analyze(table(*rows, **MEET))
        self.assertEqual(counted["clip_count"], 5)
        self.assertEqual(counted["fold_count"], 5)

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
                        self.analyze(table((1, "g", text, "a")))
                continue
            names += 1
            with self.subTest(name=name[:24], length=len(name)):
                output = self.analyze(
                    table((1, "g1", text, text), (2, "g2", text, text), **MEET)
                )
                self.assertEqual(output["majority_label"], name)
                self.assertEqual(output["true_label_count"], 1)
        self.assertGreater(names, 20)
        self.assertGreater(refused, 20)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        inside_limits = (-1, 1, -1.0, 1.0, 0, 0.5)
        for value in inside_limits:
            with self.subTest(minimum=value):
                analyze(
                    table(
                        *PERFECT,
                        min_balanced_accuracy_gain=value,
                        min_macro_f1_gain=value,
                    )
                )
        outside_limits = (
            math.nextafter(-1.0, -math.inf),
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
        )
        for value in outside_limits:
            with self.subTest(minimum=value):
                with self.assertRaises(ValueError):
                    analyze(table(*PERFECT, min_balanced_accuracy_gain=value))
                with self.assertRaises(ValueError):
                    analyze(table(*PERFECT, min_macro_f1_gain=value))
        # A whole number at either end, and the same number written as a float,
        # is a label. Counts are equal, so the tie keeps the number, and it is
        # written back as an int. 1.0 collapses onto the other fold, which is 1.
        for value in (0, 10**15, 1.0, 2e1, 6.0):
            with self.subTest(whole=value):
                output = analyze(
                    table((value, "g1", value, value), (1, "g2", "a", "a"), **MEET)
                )
                self.assertEqual(output["majority_label"], int(value))
                self.assertIsInstance(output["majority_label"], int)
                self.assertNotIsInstance(output["majority_label"], bool)
        for value in (-1, 10**15 + 1, 1.5, True, False, 10**400, -(10**400)):
            with self.subTest(rejected=value):
                with self.assertRaises(ValueError) as caught:
                    analyze(table((value, "g", "a", "a")))
                self.assertNotIsInstance(caught.exception, OverflowError)
                with self.assertRaises(ValueError):
                    analyze(table((1, value, "a", "a")))
                with self.assertRaises(ValueError):
                    analyze(table((1, "g", value, "a")))
                with self.assertRaises(ValueError):
                    analyze(table((1, "g", "a", value)))
        # 1 and 100000 rows are inside. 0 and 100001 are outside, and the
        # length is refused before a row is read.
        self.assertEqual(
            analyze(table((1, "g", "a", "a"), **MEET))["clip_count"],
            1,
        )
        wide = table(
            *[
                (1 if i % 2 == 0 else 2, "g1" if i % 2 == 0 else "g2", "a" if i % 4 < 2 else "b", "a" if i % 4 < 2 else "b")
                for i in range(100000)
            ],
            **MEET,
        )
        self.assertEqual(analyze(wide)["clip_count"], 100000)
        with self.assertRaisesRegex(ValueError, "1 to 100000"):
            analyze({"predictions": []})
        bad = [{"fold": "a ", "group": "g", "label": "a", "predicted": "a"}]
        bad += [{"fold": 1, "group": "g", "label": "a", "predicted": "a"}] * 100000
        with self.assertRaises(ValueError) as caught:
            analyze({"predictions": bad})
        self.assertIn("1 to 100000", str(caught.exception))
        self.assertNotIn("character", str(caught.exception))

    def test_absent_null_and_wrong_type_for_every_key(self):
        self.assert_requires("predictions")
        analyze = self.analyze
        for value in (None, "text", 1, 1.5, True, {}):
            with self.subTest(predictions=value):
                with self.assertRaises(ValueError):
                    analyze({"predictions": value, **MEET})
        bare = self.analyze(table(*PERFECT))
        nulled = self.analyze(
            table(*PERFECT, min_balanced_accuracy_gain=None, min_macro_f1_gain=None)
        )
        self.assertEqual(bare, nulled)
        for key in ("min_balanced_accuracy_gain", "min_macro_f1_gain"):
            for value in ("0", True, False, [], {}):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        analyze(table(*PERFECT, **{key: value}))
        for key in ("fold", "group", "label", "predicted"):
            missing = table(*PERFECT, **MEET)
            del missing["predictions"][1][key]
            with self.subTest(lacks=key):
                with self.assertRaises(ValueError) as caught:
                    analyze(missing)
                self.assertEqual(str(caught.exception), f"prediction 2 lacks {key}")
            for value in (None, True, 1.5, [], {}):
                bad = table(*PERFECT, **MEET)
                bad["predictions"][0][key] = value
                with self.subTest(key=key, value=type(value).__name__):
                    with self.assertRaises(ValueError):
                        analyze(bad)

    def test_malformed_input(self):
        analyze = self.analyze
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        with self.assertRaisesRegex(ValueError, "must be a JSON object"):
            analyze({"predictions": ["a"], **MEET})
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["predictions"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        collided = json.loads(json.dumps(base))
        collided["predictions"][0]["e\u0301"] = 1
        collided["predictions"][0]["\u00e9"] = 2
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)
        spaced = json.loads(json.dumps(base))
        spaced["predictions"][0][" a"] = 1
        with self.assertRaises(ValueError):
            analyze(spaced)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(
            dict(example_input(self.NAME), min_balanced_accuracy_gain=2),
            "min_balanced_accuracy_gain",
        )
        folded = example_input(self.NAME)
        folded["predictions"][0]["fold"] = 1.5
        self.assert_command_rejects(folded, "fold")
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
        data["predictions"][0]["label"] = deep
        with self.assertRaises(ValueError):
            self.analyze(data)

    def test_the_output_does_not_grow_with_the_rows(self):
        def size(count):
            rows = tuple(
                (
                    1 if i % 2 == 0 else 2,
                    "g1" if i % 2 == 0 else "g2",
                    "a" if i % 4 < 2 else "b",
                    "a" if i % 4 < 2 else "b",
                )
                for i in range(count)
            )
            data = table(*rows, **MEET)
            output = self.analyze(data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(size(80), size(40))
