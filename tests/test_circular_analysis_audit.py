"""Tests for the circular-analysis-audit skill.

Every expected number carries a comment that names its route: by hand from
the record lists, or the float nearest to a fraction written here. The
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
    look_of,
    module,
)


SUMMARY = (
    "Find records that both chose an analysis setting and tested the result "
    "of that choice."
)


def selection(name, records):
    """Return one selection step."""
    return {"name": name, "role": "selection", "records": records}


def test_step(name, records, depends_on):
    """Return one test step."""
    return {
        "name": name,
        "role": "test",
        "records": records,
        "depends_on": depends_on,
    }


def data(*steps, maximum=0):
    """Return an input with max_shared_share set to maximum. undeclared()
    leaves the key out."""
    return {"steps": list(steps), "max_shared_share": maximum}


def undeclared(*steps):
    """Return an input with no max_shared_share."""
    return {"steps": list(steps)}


def shown(name):
    """Return a name as JSON writes text, which is how a reason writes it."""
    return json.dumps(name, ensure_ascii=False)


def finding_line(test, picked, shared, total, share, limit):
    """Return the reason for a share above its limit.

    `share` and `limit` are fractions. The line prints six decimals of the
    float nearest to each.
    """
    return (
        f"test {shown(test)} shares {shared} of {total} records with "
        f"selection {shown(picked)}, share {float(share):.6f}, above "
        f"max_shared_share {float(limit):.6f}"
    )


def pair(test, picked, shared, total):
    """Return one pair. `shared` is None when a list is not known.

    The share is the float nearest to shared/total, by hand from those two
    counts. A null list leaves the share null.
    """
    if shared is None:
        share = None
    else:
        share = float(Fraction(shared, total))
    return {
        "test": test,
        "selection": picked,
        "shared_count": shared,
        "test_record_count": total,
        "shared_share": share,
    }


class CircularAnalysisAuditTests(InputCheckTests):
    """Records shared by a selection step and a test that depends on it."""

    NAME = "circular-analysis-audit"
    OUTPUT_KEYS = (
        "outcome reasons step_count test_count record_count pairs"
    ).split()

    def analyze(self, given):
        return module(self.NAME)["analyze"](given)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand. Clustering holds a, b, c. Threshold holds d, e. Evaluation
        # holds a, b, f and depends on both. The test has 3 records. It
        # shares a and b with clustering, so the count is 2 and the share is
        # 2/3. It shares nothing with threshold, so the share is 0/3 = 0.
        # The limit is 0. 2/3 is above 0, and 0 is not. The record count is
        # 3 + 2 + 3 = 8. Pair order is clustering then threshold, because
        # "clustering" < "threshold".
        output = self.analyze(example_input(self.NAME))
        share, zero, limit = Fraction(2, 3), Fraction(0, 3), Fraction(0, 1)
        expected = {
            "outcome": "finding",
            "reasons": [
                finding_line("evaluation", "clustering", 2, 3, share, limit)
            ],
            "step_count": 3,
            "test_count": 1,
            "record_count": 8,
            "pairs": [
                pair("evaluation", "clustering", 2, 3),
                pair("evaluation", "threshold", 0, 3),
            ],
        }
        self.assertEqual(expected["pairs"][0]["shared_share"], float(share))
        self.assertEqual(expected["pairs"][1]["shared_share"], float(zero))
        self.assertEqual(output, expected)
        self.assertEqual(output, example_output(self.NAME))
        self.assert_outcome(output, "finding", expected["reasons"][0])

    def test_pass_with_disjoint_records(self):
        # By hand. The test holds f and g. Neither selection holds those, so
        # both intersections are empty: 0 of 2, and 0 of 2. Neither exceeds
        # 0. The record count is 3 + 2 + 2 = 7.
        output = self.analyze(
            data(
                selection("clustering", ["a", "b", "c"]),
                selection("threshold", ["d", "e"]),
                test_step("evaluation", ["f", "g"], ["clustering", "threshold"]),
            )
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["step_count"], 3)
        self.assertEqual(output["test_count"], 1)
        self.assertEqual(output["record_count"], 7)
        self.assertEqual(
            output["pairs"],
            [
                pair("evaluation", "clustering", 0, 2),
                pair("evaluation", "threshold", 0, 2),
            ],
        )

    def test_each_pair_above_the_share_is_a_finding(self):
        # By hand. The test holds a and b, so it has 2 records. It shares a
        # with clustering and b with threshold: 1 of 2 and 1 of 2, each 1/2.
        # Both are above 0. The record count is 1 + 1 + 2 = 4.
        output = self.analyze(
            data(
                selection("clustering", ["a"]),
                selection("threshold", ["b"]),
                test_step("evaluation", ["a", "b"], ["clustering", "threshold"]),
            )
        )
        share, limit = Fraction(1, 2), Fraction(0, 1)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                finding_line("evaluation", "clustering", 1, 2, share, limit),
                finding_line("evaluation", "threshold", 1, 2, share, limit),
            ],
        )
        self.assertEqual(output["record_count"], 4)
        self.assertEqual(len(output["pairs"]), 2)
        self.assertEqual(output["pairs"][0]["shared_share"], float(share))
        self.assertEqual(output["pairs"][1]["shared_share"], float(share))

    def test_a_share_equal_to_its_limit_does_not_fail(self):
        # By hand. The test holds a and c. It shares a with the selection:
        # 1 of 2 = 1/2. The limit is written as 0.5, and Fraction(str(0.5))
        # is 1/2. A share equal to its limit does not exceed it.
        limit = Fraction(str(0.5))
        self.assertEqual(limit, Fraction(1, 2))
        self.assertFalse(Fraction(1, 2) > limit)
        output = self.analyze(
            data(
                selection("clustering", ["a", "b"]),
                test_step("evaluation", ["a", "c"], ["clustering"]),
                maximum=0.5,
            )
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["pairs"][0]["shared_count"], 1)
        self.assertEqual(output["pairs"][0]["test_record_count"], 2)
        self.assertEqual(output["pairs"][0]["shared_share"], float(Fraction(1, 2)))

    def test_a_limit_that_prints_like_the_share_can_still_fail(self):
        # By hand the share is again 1/2. The limit is the next float below
        # 1/2. Six decimals of both round to 0.500000. The helper reads the
        # limit as Fraction of the decimal that was written, which is less
        # than 1/2, so the share exceeds it.
        limit = math.nextafter(0.5, 0.0)
        written = Fraction(str(limit))
        self.assertEqual(f"{float(Fraction(1, 2)):.6f}", "0.500000")
        self.assertEqual(f"{float(written):.6f}", "0.500000")
        self.assertGreater(Fraction(1, 2), written)
        output = self.analyze(
            data(
                selection("clustering", ["a", "b"]),
                test_step("evaluation", ["a", "c"], ["clustering"]),
                maximum=limit,
            )
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [finding_line("evaluation", "clustering", 1, 2, Fraction(1, 2), written)],
        )

    def test_two_tests_use_their_own_denominators(self):
        # By hand. The selection holds a and b. Test one holds a and d, so
        # it shares 1 of 2 = 1/2. Test two holds a, b and c, so it shares 2
        # of 3 = 2/3. The limit is written as 0.6, which is 3/5. 1/2 is not
        # above 3/5. 2/3 is 10/15 and 3/5 is 9/15, so 2/3 is above it.
        limit = Fraction(str(0.6))
        self.assertEqual(limit, Fraction(3, 5))
        self.assertFalse(Fraction(1, 2) > limit)
        self.assertGreater(Fraction(2, 3), limit)
        output = self.analyze(
            data(
                selection("clustering", ["a", "b"]),
                test_step("one", ["a", "d"], ["clustering"]),
                test_step("two", ["a", "b", "c"], ["clustering"]),
                maximum=0.6,
            )
        )
        self.assertEqual(output["test_count"], 2)
        self.assertEqual(output["record_count"], 7)  # 2 + 2 + 3
        self.assertEqual(
            output["reasons"],
            [finding_line("two", "clustering", 2, 3, Fraction(2, 3), limit)],
        )
        self.assertEqual(output["outcome"], "finding")
        self.assertEqual(
            [row["shared_share"] for row in output["pairs"]],
            [float(Fraction(1, 2)), float(Fraction(2, 3))],
        )

    def test_a_chain_of_steps_is_not_followed(self):
        # By hand. The test holds a and names only the second selection,
        # which holds b. The intersection is empty: 0 of 1. The first
        # selection also holds a, and the helper does not add that pair.
        # The record count is 1 + 1 + 1 = 3.
        output = self.analyze(
            data(
                selection("first", ["a"]),
                selection("second", ["b"]),
                test_step("evaluation", ["a"], ["second"]),
            )
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["record_count"], 3)
        self.assertEqual(output["pairs"], [pair("evaluation", "second", 0, 1)])

    def test_an_undeclared_share_is_undetermined(self):
        # By hand the intersection is empty, 0 of 1, so the share is 0. It
        # is not judged, because no limit was declared. Leaving the key out
        # and writing null are the same input.
        steps = (
            selection("clustering", ["a"]),
            test_step("evaluation", ["b"], ["clustering"]),
        )
        bare = self.analyze(undeclared(*steps))
        nulled = self.analyze({"steps": list(steps), "max_shared_share": None})
        self.assertEqual(bare, nulled)
        self.assert_outcome(
            bare,
            "undetermined",
            "max_shared_share is not declared, so the shared share was not judged",
        )
        self.assertEqual(bare["reasons"], [
            "max_shared_share is not declared, so the shared share was not judged",
        ])
        self.assertEqual(bare["pairs"], [pair("evaluation", "clustering", 0, 1)])

    def test_null_records_are_undetermined(self):
        # The test list is null, so the share is not computed. The selection
        # holds 2 records, and a null list adds none: the record count is 2.
        unknown_test = self.analyze(
            data(
                selection("clustering", ["a", "b"]),
                test_step("evaluation", None, ["clustering"]),
            )
        )
        self.assert_outcome(
            unknown_test,
            "undetermined",
            'records of test "evaluation" are not known, so the share with '
            'selection "clustering" was not computed',
        )
        self.assertEqual(unknown_test["record_count"], 2)
        self.assertEqual(
            unknown_test["pairs"],
            [pair("evaluation", "clustering", None, None)],
        )
        # Only the selection list is null. The test holds 3 records, so its
        # length is known and the record count is 3.
        unknown_selection = self.analyze(
            data(
                selection("clustering", None),
                test_step("evaluation", ["a", "b", "c"], ["clustering"]),
            )
        )
        self.assert_outcome(
            unknown_selection,
            "undetermined",
            'records of selection "clustering" are not known, so the share '
            'with test "evaluation" was not computed',
        )
        self.assertEqual(unknown_selection["record_count"], 3)
        self.assertEqual(
            unknown_selection["pairs"],
            [pair("evaluation", "clustering", None, 3)],
        )
        # Both lists null: the test length is null, so the reason names the
        # test. The record count is 0.
        both = self.analyze(
            data(
                selection("clustering", None),
                test_step("evaluation", None, ["clustering"]),
            )
        )
        self.assertEqual(both["record_count"], 0)
        self.assertEqual(both["pairs"][0]["test_record_count"], None)
        self.assertIn("records of test", both["reasons"][0])

    def test_a_test_that_depends_on_no_step_is_undetermined(self):
        # An empty depends_on is well formed. There is no pair to judge.
        # The record count is 1 + 1 = 2.
        output = self.analyze(
            data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["b"], []),
            )
        )
        self.assert_outcome(
            output,
            "undetermined",
            'test "evaluation" depends on no selection step',
        )
        self.assertEqual(output["pairs"], [])
        self.assertEqual(output["record_count"], 2)
        self.assertEqual(output["test_count"], 1)

    def test_a_finding_is_kept_beside_an_undetermined_pair(self):
        # By hand. Evaluation holds a and c, so it has 2 records. It shares
        # a with clustering: 1 of 2 = 1/2, which is above 0. Threshold has
        # no list, so that pair is not computed. Later names no selection.
        # The finding stays. The record count is 2 + 0 + 2 + 1 = 5.
        output = self.analyze(
            data(
                selection("clustering", ["a", "b"]),
                selection("threshold", None),
                test_step(
                    "evaluation",
                    ["a", "c"],
                    ["clustering", "threshold"],
                ),
                test_step("later", ["z"], []),
            )
        )
        share, limit = Fraction(1, 2), Fraction(0, 1)
        self.assertEqual(output["outcome"], "finding")
        self.assertEqual(output["record_count"], 5)
        self.assertEqual(output["step_count"], 4)
        self.assertEqual(output["test_count"], 2)
        self.assertEqual(
            output["reasons"],
            [
                finding_line("evaluation", "clustering", 1, 2, share, limit),
                'records of selection "threshold" are not known, so the share '
                'with test "evaluation" was not computed',
                'test "later" depends on no selection step',
            ],
        )
        self.assertEqual(
            output["pairs"],
            [
                pair("evaluation", "clustering", 1, 2),
                pair("evaluation", "threshold", None, 2),
            ],
        )

    def test_a_null_selection_that_no_test_names_does_not_block_a_pass(self):
        # By hand the named pair shares nothing: 0 of 1. The unused null
        # list adds no records and no pair. The record count is 1 + 1 = 2.
        output = self.analyze(
            data(
                selection("unused", None),
                selection("clustering", ["a"]),
                test_step("evaluation", ["b"], ["clustering"]),
            )
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["record_count"], 2)
        self.assertEqual(output["pairs"], [pair("evaluation", "clustering", 0, 1)])

    def test_reasons_stop_at_twenty(self):
        def many(count):
            steps = [
                selection(f"s{number:02d}", ["a"]) for number in range(count)
            ]
            # By hand each selection holds a, and the test holds a, so each
            # share is 1 of 1 = 1, which is above 0. Zero-padded names sort
            # as s00, s01, ... .
            steps.append(
                test_step("t", ["a"], [step["name"] for step in steps])
            )
            return self.analyze(data(*steps))

        def lines(names):
            return [
                finding_line("t", name, 1, 1, Fraction(1, 1), Fraction(0, 1))
                for name in names
            ]

        twenty = [f"s{number:02d}" for number in range(20)]
        output = many(20)
        self.assertEqual(output["reasons"], lines(twenty))
        self.assertEqual(len(output["reasons"]), 20)
        self.assertEqual(len(output["pairs"]), 20)
        self.assertEqual(output["outcome"], "finding")
        more_names = twenty + ["s20"]
        more = many(21)
        self.assertEqual(
            more["reasons"],
            lines(twenty) + ["1 more pairs are not listed"],
        )
        self.assertEqual(len(more["pairs"]), 21)
        self.assertEqual(
            [row["selection"] for row in more["pairs"]],
            more_names,
        )
        self.assertEqual(more["pairs"][20]["shared_count"], 1)
        self.assertEqual(more["record_count"], 22)  # 21 selections and the test

    def test_order_does_not_change_the_result(self):
        given = example_input(self.NAME)
        expected = self.analyze(given)
        for seed in range(200):
            steps = list(given["steps"])
            random.Random(seed).shuffle(steps)
            for step in steps:
                random.Random(seed + 1).shuffle(step["records"])
                if "depends_on" in step:
                    random.Random(seed + 2).shuffle(step["depends_on"])
            self.assertEqual(self.analyze(dict(given, steps=steps)), expected)

    def test_composed_and_decomposed_accents_are_one_record(self):
        composed, decomposed = "\u00e9", "e\u0301"
        # The two spellings are one record. By hand the test holds that one
        # record, so the share is 1/1.
        output = self.analyze(
            data(
                selection("clustering", [decomposed]),
                test_step("evaluation", [composed], ["clustering"]),
            )
        )
        self.assertEqual(output["pairs"][0]["shared_count"], 1)
        self.assertEqual(output["pairs"][0]["shared_share"], float(Fraction(1, 1)))
        self.assertEqual(output["outcome"], "finding")
        # The same two spellings in one list are the same record twice.
        with self.assertRaisesRegex(ValueError, 'record "é" is listed twice'):
            self.analyze(
                data(
                    selection("clustering", [composed, decomposed]),
                    test_step("evaluation", ["a"], ["clustering"]),
                )
            )

    def test_a_whole_number_and_a_name_are_different(self):
        # "1" and 1 are two records, so the intersection is empty: 0 of 1.
        different = self.analyze(
            data(
                selection("clustering", ["1"]),
                test_step("evaluation", [1], ["clustering"]),
            )
        )
        self.assert_outcome(different, "pass")
        self.assertEqual(different["pairs"][0]["shared_count"], 0)
        # 1.0 is the integer 1, so the share is 1/1. 2e1 is 20. -0.0 is 0.
        same = self.analyze(
            data(
                selection("clustering", [1.0, 2e1, -0.0]),
                test_step("evaluation", [1, 20, 0], ["clustering"]),
            )
        )
        self.assertEqual(same["pairs"][0]["shared_count"], 3)
        self.assertEqual(same["pairs"][0]["test_record_count"], 3)
        self.assertEqual(same["pairs"][0]["shared_share"], float(Fraction(1, 1)))

    def test_a_name_in_a_reason_is_written_as_json(self):
        name = 'the "mic" \\ é'
        output = self.analyze(
            data(
                selection(name, ["a"]),
                test_step("evaluation", ["a"], [name]),
            )
        )
        self.assertEqual(
            output["reasons"],
            [finding_line("evaluation", name, 1, 1, Fraction(1, 1), Fraction(0, 1))],
        )
        self.assertEqual(output["pairs"][0]["selection"], name)

    def test_names_that_differ_only_by_spaces_or_joiners(self):
        with self.assertRaises(ValueError) as caught:
            self.analyze(
                data(
                    selection("clustering", ["a b"]),
                    test_step("evaluation", ["a  b"], ["clustering"]),
                )
            )
        self.assertEqual(
            str(caught.exception),
            "record 'a  b' and 'a b' differ only in spaces or joiners",
        )
        with self.assertRaises(ValueError) as caught:
            self.analyze(
                data(
                    selection("a b", ["a"]),
                    test_step("evaluation", ["a"], ["a  b"]),
                )
            )
        self.assertEqual(
            str(caught.exception),
            "step 'a  b' and 'a b' differ only in spaces or joiners",
        )
        with self.assertRaises(ValueError) as caught:
            self.analyze(
                data(
                    selection("ab", ["a"]),
                    test_step("evaluation", ["b"], ["a\u200cb"]),
                )
            )
        self.assertEqual(
            str(caught.exception),
            "step 'ab' and 'a\\u200cb' differ only in spaces or joiners",
        )
        # A joiner inside a record that no other step holds does not change
        # the intersection. By hand the test still shares only aa: 1 of 2.
        output = self.analyze(
            data(
                selection("clustering", ["aa", "b\u200db"]),
                test_step("evaluation", ["aa", "cc"], ["clustering"]),
            )
        )
        self.assertEqual(output["pairs"][0]["shared_count"], 1)
        self.assertEqual(output["pairs"][0]["test_record_count"], 2)
        self.assertEqual(output["outcome"], "finding")

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for record in ("a ", "\u00ad"):
            message = fault_text("step 1: record 1", record)
            with self.subTest(record=record):
                with self.assertRaises(ValueError) as caught:
                    self.analyze(
                        data(
                            selection("clustering", [record]),
                            test_step("evaluation", ["b"], ["clustering"]),
                        )
                    )
                self.assertEqual(str(caught.exception), message)

    def test_real_names_are_accepted(self):
        self.assertEqual(len(REAL_NAMES), 5)
        word = REAL_NAMES["a Persian word with U+200C"]
        # By hand the test holds the same one record, so the share is 1/1.
        output = self.analyze(
            data(
                selection("clustering", [word]),
                test_step("evaluation", [word], ["clustering"]),
            )
        )
        self.assertEqual(output["pairs"][0]["shared_count"], 1)
        self.assertEqual(output["outcome"], "finding")
        counted = self.analyze(
            data(
                selection("clustering", list(REAL_NAMES.values())),
                test_step("evaluation", [word], ["clustering"]),
            )
        )
        # The selection holds 5 names and the test holds 1 of them: 1 of 1.
        self.assertEqual(counted["record_count"], 6)
        self.assertEqual(counted["pairs"][0]["shared_count"], 1)
        self.assertEqual(counted["pairs"][0]["test_record_count"], 1)

    def test_generated_names_follow_the_text_rule(self):
        texts = generated_texts(80, seed=71)
        texts += ["a" * 1000, "a" * 1001, "e\u0301" * 1000, "e\u0301" * 1001]
        names = refused = 0
        fixed = "zzzz-fixed"
        for text in texts:
            name = unicodedata.normalize("NFC", text)
            if not is_name(name) or look_of(name) == look_of(fixed):
                refused += 1
                with self.subTest(refused=text[:24], length=len(text)):
                    with self.assertRaises(ValueError):
                        self.analyze(
                            data(
                                selection(text, ["a"]),
                                test_step(fixed, ["a"], [text]),
                            )
                        )
                continue
            names += 1
            with self.subTest(name=name[:24], length=len(name)):
                output = self.analyze(
                    data(
                        selection(text, ["a"]),
                        test_step(fixed, ["a"], [text]),
                    )
                )
                self.assertEqual(output["pairs"][0]["selection"], name)
                self.assertEqual(output["pairs"][0]["shared_count"], 1)
        self.assertGreater(names, 20)
        self.assertGreater(refused, 20)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        inside = data(
            selection("clustering", ["a"]),
            test_step("evaluation", ["b"], ["clustering"]),
        )
        for value in (0, 1, 0.0, 1.0, 0.5):
            with self.subTest(maximum=value):
                output = analyze(dict(inside, max_shared_share=value))
                # The lists are disjoint, so the share is 0, which is inside
                # every limit from 0 to 1.
                self.assertEqual(output["outcome"], "pass")
                self.assertEqual(output["pairs"][0]["shared_share"], float(Fraction(0, 1)))
        # A share of 1 does not exceed a limit of 1.
        full = analyze(
            data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["a"], ["clustering"]),
                maximum=1,
            )
        )
        self.assertEqual(full["outcome"], "pass")
        self.assertEqual(full["pairs"][0]["shared_share"], float(Fraction(1, 1)))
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
                with self.assertRaises(ValueError) as caught:
                    analyze(dict(inside, max_shared_share=value))
                self.assertNotIsInstance(caught.exception, OverflowError)
        for value in (0, 10**15, 1.0, 2e1):
            with self.subTest(whole=value):
                output = analyze(
                    data(
                        selection("clustering", [value]),
                        test_step("evaluation", [int(value)], ["clustering"]),
                    )
                )
                self.assertEqual(output["pairs"][0]["shared_count"], 1)
                self.assertIsInstance(int(value), int)
        for value in (-1, 10**15 + 1, 1.5, True, False, 10**400, -(10**400)):
            with self.subTest(rejected=value):
                bad = data(
                    selection("clustering", [value]),
                    test_step("evaluation", ["a"], ["clustering"]),
                )
                with self.assertRaises(ValueError) as caught:
                    analyze(bad)
                self.assertNotIsInstance(caught.exception, OverflowError)
        # 2 and 50 steps are inside. 0, 1 and 51 are outside, and 51 is
        # refused before a name in the list is read.
        self.assertEqual(analyze(inside)["step_count"], 2)
        wide = [
            selection(f"s{number:02d}", [number]) for number in range(49)
        ]
        wide.append(
            test_step("t", [1000], [step["name"] for step in wide])
        )
        # By hand none of 0..48 is 1000, so every share is 0 of 1. There
        # are 49 pairs and 50 records.
        counted = analyze(data(*wide))
        self.assertEqual(counted["outcome"], "pass")
        self.assertEqual(counted["step_count"], 50)
        self.assertEqual(counted["record_count"], 50)
        self.assertEqual(len(counted["pairs"]), 49)
        self.assertTrue(all(row["shared_count"] == 0 for row in counted["pairs"]))
        over = [selection(f"s{number:02d}", [number]) for number in range(50)]
        over.append(test_step("a ", [0], ["s00"]))
        with self.assertRaises(ValueError) as caught:
            analyze({"steps": over})
        self.assertIn("2 to 50", str(caught.exception))
        self.assertNotIn("character", str(caught.exception))
        for count in (0, 1):
            with self.subTest(steps=count):
                with self.assertRaisesRegex(ValueError, "2 to 50"):
                    analyze({"steps": over[:count]})
        # 100000 records are inside. By hand the selection holds 0..99998
        # and the test holds 99999, so the share is 0 of 1.
        accepted = analyze(
            data(
                selection("clustering", list(range(99999))),
                test_step("evaluation", [99999], ["clustering"]),
            )
        )
        self.assertEqual(accepted["outcome"], "pass")
        self.assertEqual(accepted["record_count"], 100000)
        self.assertEqual(accepted["pairs"][0]["shared_count"], 0)
        self.assertEqual(accepted["pairs"][0]["test_record_count"], 1)

    def test_an_input_over_a_bound_is_refused_before_a_set_is_built(self):
        # 100000 lists are inside the bound on their own. One more record on
        # the next step puts the input over it. A set of those lists would
        # raise TypeError, because a list cannot be hashed. The length is
        # refused first, and the values are not read.
        first = selection("clustering", [[]] * 100000)
        second = test_step("evaluation", [[]], ["clustering"])
        with self.assertRaises(ValueError) as caught:
            self.analyze({"steps": [first, second], "max_shared_share": 0})
        self.assertIn("100000", str(caught.exception))
        self.assertNotIn("character", str(caught.exception))
        self.assertNotIsInstance(caught.exception, TypeError)
        # The first element is a name with a space at the end. Reading it
        # would name that character.
        wide = selection("clustering", ["a "] + [0] * 100000)
        other = test_step("evaluation", [1], ["clustering"])
        with self.assertRaises(ValueError) as caught:
            self.analyze({"steps": [wide, other]})
        self.assertIn("100000", str(caught.exception))
        self.assertNotIn("character", str(caught.exception))

    def test_absent_null_and_wrong_type_for_every_key(self):
        self.assert_requires("steps")
        analyze = self.analyze
        given = example_input(self.NAME)
        for value in (None, "text", 1, 1.5, True, {}):
            with self.subTest(steps=value):
                with self.assertRaises(ValueError):
                    analyze({"steps": value})
        for key in ("name", "role"):
            missing = json.loads(json.dumps(given))
            del missing["steps"][0][key]
            with self.subTest(lacks=key):
                with self.assertRaises(ValueError) as caught:
                    analyze(missing)
                self.assertEqual(str(caught.exception), f"step 1 lacks {key}")
            for value in (None, 1, 1.5, True, []):
                bad = json.loads(json.dumps(given))
                bad["steps"][0][key] = value
                with self.subTest(key=key, value=type(value).__name__):
                    with self.assertRaises(ValueError):
                        analyze(bad)
        missing = json.loads(json.dumps(given))
        del missing["steps"][0]["records"]
        with self.assertRaises(ValueError) as caught:
            analyze(missing)
        self.assertEqual(str(caught.exception), "step 1 lacks records")
        for value in ("text", 1, 1.5, True, {}):
            bad = json.loads(json.dumps(given))
            bad["steps"][0]["records"] = value
            with self.subTest(records=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze(bad)
        missing = json.loads(json.dumps(given))
        del missing["steps"][2]["depends_on"]
        with self.assertRaises(ValueError) as caught:
            analyze(missing)
        self.assertEqual(str(caught.exception), "step 3 lacks depends_on")
        for value in (None, "text", 1, 1.5, True, {}):
            bad = json.loads(json.dumps(given))
            bad["steps"][2]["depends_on"] = value
            with self.subTest(depends_on=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze(bad)
        bare = analyze(undeclared(
            selection("clustering", ["a"]),
            test_step("evaluation", ["b"], ["clustering"]),
        ))
        nulled = analyze({
            "steps": [
                selection("clustering", ["a"]),
                test_step("evaluation", ["b"], ["clustering"]),
            ],
            "max_shared_share": None,
        })
        self.assertEqual(bare, nulled)
        self.assertEqual(bare["outcome"], "undetermined")
        for value in ("0", True, False, [], {}):
            with self.subTest(maximum=value):
                with self.assertRaises(ValueError):
                    analyze(dict(given, max_shared_share=value))

    def test_malformed_input(self):
        analyze = self.analyze
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        with self.assertRaisesRegex(ValueError, "steps must include a test"):
            analyze(data(selection("clustering", ["a"]), selection("threshold", ["b"])))
        with self.assertRaisesRegex(ValueError, 'step "clustering" is used twice'):
            analyze(data(
                selection("clustering", ["a"]),
                selection("clustering", ["b"]),
                test_step("evaluation", ["a"], ["clustering"]),
            ))
        with self.assertRaisesRegex(ValueError, "which is not a step"):
            analyze(data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["a"], ["missing"]),
            ))
        with self.assertRaisesRegex(ValueError, "which is a test"):
            analyze(data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["a"], ["other"]),
                test_step("other", ["b"], ["clustering"]),
            ))
        with self.assertRaisesRegex(ValueError, "must not have depends_on"):
            given = data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["b"], ["clustering"]),
            )
            given["steps"][0]["depends_on"] = []
            analyze(given)
        with self.assertRaisesRegex(ValueError, "must not be an empty list"):
            analyze(data(
                selection("clustering", []),
                test_step("evaluation", ["a"], ["clustering"]),
            ))
        with self.assertRaisesRegex(ValueError, 'record "a" is listed twice'):
            analyze(data(
                selection("clustering", ["a", "a"]),
                test_step("evaluation", ["b"], ["clustering"]),
            ))
        with self.assertRaisesRegex(ValueError, "record 1 is listed twice"):
            analyze(data(
                selection("clustering", [1, 1.0]),
                test_step("evaluation", ["b"], ["clustering"]),
            ))
        with self.assertRaisesRegex(ValueError, 'depends_on "clustering" is listed twice'):
            analyze(data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["a"], ["clustering", "clustering"]),
            ))
        with self.assertRaisesRegex(ValueError, "role must be selection or test"):
            given = data(
                selection("clustering", ["a"]),
                test_step("evaluation", ["b"], ["clustering"]),
            )
            given["steps"][0]["role"] = "other"
            analyze(given)
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["steps"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        collided = json.loads(json.dumps(base))
        collided["steps"][0]["e\u0301"] = 1
        collided["steps"][0]["\u00e9"] = 2
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)
        spaced = json.loads(json.dumps(base))
        spaced["steps"][0][" a"] = 1
        with self.assertRaises(ValueError) as caught:
            analyze(spaced)
        self.assertEqual(
            str(caught.exception),
            fault_text("step 1: a key", " a"),
        )
        # A step name is text, not a whole number.
        named = data(
            selection("clustering", ["a"]),
            test_step("evaluation", ["b"], ["clustering"]),
        )
        named["steps"][0]["name"] = 1
        with self.assertRaisesRegex(ValueError, "must be text"):
            analyze(named)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        wanted = (SKILLS / self.NAME / "examples/output.json").read_text(encoding="utf-8")
        self.assertEqual(result.stdout, wanted)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(
            dict(example_input(self.NAME), max_shared_share=2),
            "max_shared_share",
        )
        folded = example_input(self.NAME)
        folded["steps"][0]["records"][0] = 1.5
        self.assert_command_rejects(folded, "record")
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
            self.assertEqual(bom.stdout, wanted)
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
        # A record nested 100000 deep is a value of the wrong type. The
        # helper must not walk it, so this raises ValueError rather than
        # RecursionError.
        deep = []
        for _ in range(100000):
            deep = [deep]
        given = example_input(self.NAME)
        given["steps"][0]["records"][0] = deep
        with self.assertRaises(ValueError):
            self.analyze(given)

    def test_the_output_does_not_grow_with_the_records(self):
        def size(count):
            # The added records are only on the selection. By hand the test
            # holds y, which is none of them, so the intersection stays
            # empty and the output keeps one pair.
            given = data(
                selection("clustering", [f"s{number}" for number in range(count)]),
                test_step("evaluation", ["y"], ["clustering"]),
            )
            output = self.analyze(given)
            self.assertEqual(len(output["pairs"]), 1)
            self.assertEqual(output["pairs"][0]["shared_count"], 0)
            return len(json.dumps(output)) / len(json.dumps(given))

        self.assertLessEqual(size(80), size(40))
