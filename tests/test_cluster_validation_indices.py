"""Tests for the cluster-validation-indices skill.

Every expected number carries a comment that names its route: by hand, with
the arithmetic, or the float nearest to a fraction written here. No expected
number was copied from the helper. The scaffold is in tests/test_input_checks.py.
"""

import json
import math
import random
import tempfile
from fractions import Fraction
from pathlib import Path

from test_input_checks import (
    REAL_NAMES,
    SKILLS,
    InputCheckTests,
    command,
    example_input,
    example_output,
    module,
)


SUMMARY = (
    "Score a clustering by its silhouette and by its agreement with a second "
    "partition of the same items."
)

# By hand. Items a to f sit at 0, 1, 2, 3, 4, 5. Clusters are a,b,c and d,e,f.
# a: (1+2)/2 = 3/2, (3+4+5)/3 = 4, (4 - 3/2) / 4 = 5/8
# b: (1+1)/2 = 1, (2+3+4)/3 = 3, (3 - 1) / 3 = 2/3
# c: (2+1)/2 = 3/2, (1+2+3)/3 = 2, (2 - 3/2) / 2 = 1/4
# d, e and f mirror c, b and a.
# (5/8 + 2/3 + 1/4) / 3 = (15/24 + 16/24 + 6/24) / 3 = 37/72.
# The second partition moves c. Pair counts: N11 = 4, N00 = 6, N01 = 2, N10 = 3.
# 2 * (6*4 - 2*3) / (8*6 + 9*7) = 36/111 = 12/37.
SCORES = (
    Fraction(5, 8),
    Fraction(2, 3),
    Fraction(1, 4),
    Fraction(1, 4),
    Fraction(2, 3),
    Fraction(5, 8),
)
MEAN = Fraction(37, 72)
ARI = Fraction(12, 37)


def line(**over):
    """Return the worked example, six items on a line, with keys replaced."""
    data = {
        "items": ["a", "b", "c", "d", "e", "f"],
        "distances": [
            [0, 1, 2, 3, 4, 5],
            [1, 0, 1, 2, 3, 4],
            [2, 1, 0, 1, 2, 3],
            [3, 2, 1, 0, 1, 2],
            [4, 3, 2, 1, 0, 1],
            [5, 4, 3, 2, 1, 0],
        ],
        "labels": ["low", "low", "low", "high", "high", "high"],
        "other_labels": ["low", "low", "high", "high", "high", "high"],
        "min_silhouette": 0.6,
        "min_adjusted_rand": 0.5,
    }
    data.update(over)
    return data


def blocks(count, within=1, between=2):
    """Return two equal clusters. Within-cluster distance is constant, and so is the other."""
    half = count // 2
    distances = []
    for i in range(count):
        row = []
        for j in range(count):
            if i == j:
                row.append(0)
            elif (i < half) == (j < half):
                row.append(within)
            else:
                row.append(between)
        distances.append(row)
    labels = [0] * half + [1] * half
    return {
        "items": [f"i{number:03d}" for number in range(count)],
        "distances": distances,
        "labels": labels,
        "other_labels": list(labels),
        "min_silhouette": 0.5,
        "min_adjusted_rand": 1,
    }


class ClusterValidationIndicesTests(InputCheckTests):
    """Silhouette of one partition and the adjusted Rand index against a second."""

    NAME = "cluster-validation-indices"
    OUTPUT_KEYS = (
        "outcome reasons item_count cluster_count other_cluster_count "
        "silhouettes clusters silhouette adjusted_rand"
    ).split()

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def scores_of(self, output):
        return [row["silhouette"] for row in output["silhouettes"]]

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # The fractions are SCORES, MEAN and ARI above. 37/72 is below 0.6
        # and 12/37 is below 0.5, so both limits fail. The float nearest to
        # each fraction is what the output holds.
        data = example_input(self.NAME)
        self.assertEqual(data, line())
        output = self.analyze(data)
        expected = {
            "outcome": "finding",
            "reasons": [
                "silhouette 0.513889 is below min_silhouette 0.600000",
                "adjusted Rand index 0.324324 is below min_adjusted_rand 0.500000",
            ],
            "item_count": 6,
            "cluster_count": 2,
            "other_cluster_count": 2,
            "silhouettes": [
                {"item": item, "label": label, "silhouette": float(score)}
                for item, label, score in zip(data["items"], data["labels"], SCORES)
            ],
            "clusters": [
                {"label": "high", "count": 3, "silhouette": float(MEAN)},
                {"label": "low", "count": 3, "silhouette": float(MEAN)},
            ],
            "silhouette": float(MEAN),
            "adjusted_rand": float(ARI),
        }
        self.assert_outcome(output, "finding", expected["reasons"][0], expected["reasons"][1])
        self.assertEqual(output, expected)
        self.assertEqual(output, example_output(self.NAME))
        # 37/72 is not 0.6, and 12/37 is not 0.5. Both comparisons are exact.
        self.assertLess(MEAN, Fraction(3, 5))
        self.assertLess(ARI, Fraction(1, 2))

    def test_identical_partitions_have_adjusted_rand_one(self):
        # By hand. The same two clusters of three: N11 = 6, N00 = 9, N01 = 0,
        # N10 = 0. 2 * (9*6) / (9*6 + 9*6) = 108/108 = 1.
        output = self.analyze(line(other_labels=line()["labels"], min_adjusted_rand=-1, min_silhouette=-1))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["adjusted_rand"], float(Fraction(1, 1)))
        self.assertEqual(output["silhouette"], float(MEAN))

    def test_renaming_labels_does_not_change_the_scores(self):
        # The index does not use the label names. 0 and 1 are the same
        # partition as low and high, and x and y are the same second partition.
        renamed = line(
            labels=[0, 0, 0, 1, 1, 1],
            other_labels=["x", "x", "y", "y", "y", "y"],
        )
        output = self.analyze(renamed)
        self.assertEqual(self.scores_of(output), [float(score) for score in SCORES])
        self.assertEqual(output["silhouette"], float(MEAN))
        self.assertEqual(output["adjusted_rand"], float(ARI))
        self.assertEqual(output["outcome"], "finding")

    def test_whole_number_labels_treat_negative_one_as_a_cluster(self):
        # -1 is three items of one cluster, not a label to drop. 1.0 is 1 and
        # 2e1 is 20. The groups are the worked example, so the scores are
        # SCORES, MEAN and ARI.
        numbered = line(labels=[-1, -1, -1, 0, 0, 0], other_labels=[-1, -1, 0, 0, 0, 0])
        output = self.analyze(numbered)
        self.assertEqual(output["cluster_count"], 2)
        self.assertEqual(self.scores_of(output), [float(score) for score in SCORES])
        self.assertEqual(output["adjusted_rand"], float(ARI))
        self.assertIsInstance(output["silhouettes"][0]["label"], int)
        self.assertEqual(output["silhouettes"][0]["label"], -1)
        written = line(labels=[1.0, 1.0, 1.0, 2e1, 2e1, 2e1], other_labels=[1, 1, 20, 20, 20, 20])
        found = self.analyze(written)
        self.assertEqual(found["clusters"][0]["label"], 1)
        self.assertEqual(found["clusters"][1]["label"], 20)
        self.assertIsInstance(found["clusters"][0]["label"], int)
        self.assertEqual(found["silhouette"], float(MEAN))

    def test_a_name_and_a_number_are_different_labels(self):
        # By hand. Four items, within 2 and between 4, would be one silhouette
        # of 1/2 if -1 and "-1" were one cluster of four, which is undefined.
        # They are two clusters of two: a(i) = 2, b(i) = 4, s(i) = (4-2)/4 = 1/2.
        output = self.analyze(
            {
                "items": ["a", "b", "c", "d"],
                "distances": [[0, 2, 4, 4], [2, 0, 4, 4], [4, 4, 0, 2], [4, 4, 2, 0]],
                "labels": [-1, -1, "-1", "-1"],
                "other_labels": [0, 0, 1, 1],
                "min_silhouette": -1,
                "min_adjusted_rand": -1,
            }
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["cluster_count"], 2)
        self.assertEqual(output["silhouette"], float(Fraction(1, 2)))

    def test_pass_when_both_scores_meet_their_limits(self):
        # 37/72 is above 1/2, and 12/37 is above 3/10. Neither is below.
        output = self.analyze(line(min_silhouette=0.5, min_adjusted_rand=0.3))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["silhouette"], float(MEAN))
        self.assertEqual(output["adjusted_rand"], float(ARI))
        self.assertGreater(MEAN, Fraction(1, 2))
        self.assertGreater(ARI, Fraction(3, 10))

    def test_each_limit_makes_its_own_finding(self):
        # The other limit is -1, which neither score is below.
        silhouette = self.analyze(line(min_silhouette=0.6, min_adjusted_rand=-1))
        self.assert_outcome(silhouette, "finding", "silhouette 0.513889 is below min_silhouette 0.600000")
        self.assertEqual(len(silhouette["reasons"]), 1)
        index = self.analyze(line(min_silhouette=-1, min_adjusted_rand=0.5))
        self.assert_outcome(index, "finding", "adjusted Rand index 0.324324 is below min_adjusted_rand 0.500000")
        self.assertEqual(len(index["reasons"]), 1)
        self.assertEqual(index["silhouette"], float(MEAN))

    def test_a_score_equal_to_its_limit_does_not_fail(self):
        # By hand. Two clusters of two, within 2 and between 4.
        # a(i) = 2, b(i) = 4, s(i) = (4 - 2) / 4 = 1/2 for every item.
        # The partitions are identical, so the adjusted Rand index is 1.
        # Both limits equal those scores.
        output = self.analyze(
            {
                "items": ["a", "b", "c", "d"],
                "distances": [[0, 2, 4, 4], [2, 0, 4, 4], [4, 4, 0, 2], [4, 4, 2, 0]],
                "labels": [0, 0, 1, 1],
                "other_labels": [0, 0, 1, 1],
                "min_silhouette": 0.5,
                "min_adjusted_rand": 1,
            }
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["silhouette"], float(Fraction(1, 2)))
        self.assertEqual(output["adjusted_rand"], float(Fraction(1, 1)))
        self.assertTrue(all(score == float(Fraction(1, 2)) for score in self.scores_of(output)))

    def test_an_undeclared_limit_is_undetermined(self):
        # The score is still returned. Leaving the key out matches null.
        for key in ("min_silhouette", "min_adjusted_rand"):
            absent = line()
            del absent[key]
            nulled = line(**{key: None})
            self.assertEqual(self.analyze(absent), self.analyze(nulled))
        silhouette = self.analyze(line(min_silhouette=None, min_adjusted_rand=-1))
        self.assert_outcome(silhouette, "undetermined", "min_silhouette is not declared")
        self.assertEqual(silhouette["silhouette"], float(MEAN))
        self.assertEqual(len(silhouette["reasons"]), 1)
        index = self.analyze(line(min_adjusted_rand=None, min_silhouette=-1))
        self.assert_outcome(index, "undetermined", "min_adjusted_rand is not declared")
        self.assertEqual(index["adjusted_rand"], float(ARI))
        self.assertEqual(len(index["reasons"]), 1)

    def test_one_cluster_leaves_the_silhouette_uncomputed(self):
        # By hand. One cluster against two clusters of three: every pair is
        # together in the first partition, N11 = 6, N01 = 9, N10 = 0, N00 = 0.
        # The numerator is 0 and the denominator is 9 * 15 = 135, so the index
        # is 0. The silhouette is null, not a number a limit of 0 could pass.
        output = self.analyze(
            line(
                labels=["low"] * 6,
                other_labels=["low", "low", "low", "high", "high", "high"],
                min_silhouette=0,
                min_adjusted_rand=-1,
            )
        )
        self.assert_outcome(output, "undetermined", "one cluster")
        self.assertIsNone(output["silhouette"])
        self.assertTrue(all(score is None for score in self.scores_of(output)))
        self.assertTrue(all(row["silhouette"] is None for row in output["clusters"]))
        self.assertEqual(output["cluster_count"], 1)
        self.assertEqual(output["adjusted_rand"], float(Fraction(0, 1)))
        self.assertEqual(len(output["reasons"]), 1)

    def test_all_singletons_leave_the_silhouette_uncomputed(self):
        # By hand. Six singletons against two clusters of three: N11 = 0,
        # N10 = 6, N01 = 0, N00 = 9. The numerator is 0 and the denominator
        # is 15 * 6 = 90, so the index is 0. A limit of 0 must not pass.
        output = self.analyze(
            line(
                labels=list("abcdef"),
                other_labels=["low", "low", "low", "high", "high", "high"],
                min_silhouette=0,
                min_adjusted_rand=-1,
            )
        )
        self.assert_outcome(output, "undetermined", "its own cluster")
        self.assertIsNone(output["silhouette"])
        self.assertTrue(all(score is None for score in self.scores_of(output)))
        self.assertEqual(output["cluster_count"], 6)
        self.assertEqual(output["adjusted_rand"], float(Fraction(0, 1)))
        self.assertNotEqual(output["outcome"], "pass")

    def test_absent_other_labels_leaves_the_index_uncomputed(self):
        # The silhouette is still judged. Here it is below 0.6, so the finding
        # is kept beside the check that did not run.
        given = line()
        del given["other_labels"]
        output = self.analyze(given)
        nulled = self.analyze(line(other_labels=None))
        self.assertEqual(output, nulled)
        self.assert_outcome(output, "finding", "silhouette 0.513889", "other_labels is not declared")
        self.assertIsNone(output["adjusted_rand"])
        self.assertIsNone(output["other_cluster_count"])
        self.assertEqual(output["silhouette"], float(MEAN))
        alone = self.analyze(line(other_labels=None, min_silhouette=-1))
        self.assert_outcome(alone, "undetermined", "other_labels is not declared")
        self.assertEqual(len(alone["reasons"]), 1)

    def test_a_zero_denominator_leaves_the_index_uncomputed(self):
        # Both partitions are one cluster. N11 = 15 and the other three pair
        # counts are 0, so the denominator is 0. The silhouette is also
        # uncomputed. Neither is the 1 that scikit-learn returns for this case.
        output = self.analyze(
            line(labels=["low"] * 6, other_labels=["low"] * 6, min_silhouette=0, min_adjusted_rand=0)
        )
        self.assert_outcome(output, "undetermined", "one cluster", "denominator is zero")
        self.assertIsNone(output["silhouette"])
        self.assertIsNone(output["adjusted_rand"])
        self.assertEqual(output["other_cluster_count"], 1)
        both = line(
            labels=list("abcdef"),
            other_labels=list("ABCDEF"),
            min_silhouette=0,
            min_adjusted_rand=0,
        )
        singletons = self.analyze(both)
        self.assert_outcome(singletons, "undetermined", "its own cluster", "denominator is zero")
        self.assertIsNone(singletons["adjusted_rand"])

    def test_a_singleton_beside_another_cluster_scores_zero(self):
        # By hand. a and b are a cluster and c is alone. Distances are 1, 2, 1
        # on positions 0, 1, 2.
        # a: a(a) = 1, b(a) = 2, s(a) = (2-1)/2 = 1/2
        # b: a(b) = 1, b(b) = 1, s(b) = 0
        # c: s(c) = 0, and that 0 enters the average.
        # Overall (1/2 + 0 + 0) / 3 = 1/6. The cluster of two averages to 1/4.
        # The average of the two cluster means would be 1/8, which this is not.
        output = self.analyze(
            {
                "items": ["a", "b", "c"],
                "distances": [[0, 1, 2], [1, 0, 1], [2, 1, 0]],
                "labels": [0, 0, 1],
                "other_labels": [0, 0, 1],
                "min_silhouette": -1,
                "min_adjusted_rand": -1,
            }
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(self.scores_of(output), [float(Fraction(1, 2)), 0.0, 0.0])
        self.assertEqual(output["silhouette"], float(Fraction(1, 6)))
        self.assertEqual(output["clusters"][0]["silhouette"], float(Fraction(1, 4)))
        self.assertEqual(output["clusters"][1]["silhouette"], 0.0)
        self.assertNotEqual(output["silhouette"], float(Fraction(1, 8)))

    def test_a_point_closer_to_the_other_cluster_is_negative(self):
        # By hand. a and b are one cluster and the distance between them is 4.
        # c is alone, at distance 1 from each. a(i) = 4 and b(i) = 1, so
        # s(i) = 1/4 - 1 = -3/4. The singleton is 0. Overall -1/2.
        output = self.analyze(
            {
                "items": ["a", "b", "c"],
                "distances": [[0, 4, 1], [4, 0, 1], [1, 1, 0]],
                "labels": [0, 0, 1],
                "other_labels": [0, 0, 1],
                "min_silhouette": -1,
                "min_adjusted_rand": 1,
            }
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(self.scores_of(output)[:2], [float(Fraction(-3, 4)), float(Fraction(-3, 4))])
        self.assertEqual(output["silhouette"], float(Fraction(-1, 2)))

    def test_three_clusters_use_the_nearest_other_cluster(self):
        # By hand. Items at 0, 1, 3, 4, 20 and 21, in three clusters of two.
        # Every a is 1. The averages to the two other clusters are:
        # at 0: 7/2 and 41/2, so (7/2 - 1) / (7/2) = 5/7
        # at 1: 5/2 and 39/2, so (5/2 - 1) / (5/2) = 3/5
        # at 3: 5/2 and 35/2, so 3/5
        # at 4: 7/2 and 33/2, so 5/7
        # at 20: 39/2 and 33/2, so (33/2 - 1) / (33/2) = 31/33
        # at 21: 41/2 and 35/2, so (35/2 - 1) / (35/2) = 33/35
        # The nearer cluster comes second for the last two. The mean is
        # (5/7 + 3/5 + 3/5 + 5/7 + 31/33 + 33/35) / 6 = 521/693.
        places = (0, 1, 3, 4, 20, 21)
        labels = [0, 0, 1, 1, 2, 2]
        output = self.analyze(
            line(
                distances=[[abs(one - two) for two in places] for one in places],
                labels=labels,
                other_labels=labels,
                min_silhouette=0.76,
                min_adjusted_rand=1,
            )
        )
        scores = [(5, 7), (3, 5), (3, 5), (5, 7), (31, 33), (33, 35)]
        self.assertEqual(self.scores_of(output), [float(Fraction(*score)) for score in scores])
        self.assertEqual(output["silhouette"], float(Fraction(521, 693)))
        self.assert_outcome(
            output, "finding", "silhouette 0.751804 is below min_silhouette 0.760000"
        )

    def test_two_duplicate_items_with_both_averages_zero(self):
        # By hand. Every off-diagonal distance is 0, and the clusters are two
        # and two. a(i) = 0 and b(i) = 0, so the middle branch sets s(i) = 0
        # instead of leaving 0/0 undefined. The overall silhouette is 0.
        # A limit of 0 does not fail. The partitions agree, so the index is 1.
        output = self.analyze(
            {
                "items": ["a", "b", "c", "d"],
                "distances": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
                "labels": [0, 0, 1, 1],
                "other_labels": [0, 0, 1, 1],
                "min_silhouette": 0,
                "min_adjusted_rand": 1,
            }
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["silhouette"], 0.0)
        self.assertTrue(all(score == 0.0 for score in self.scores_of(output)))
        self.assertEqual(output["adjusted_rand"], float(Fraction(1, 1)))

    def test_order_does_not_change_the_scores(self):
        base = line()
        seen = set()
        rng = random.Random(6)
        for _ in range(200):
            order = list(range(6))
            rng.shuffle(order)
            seen.add(tuple(order))
            data = {
                "items": [base["items"][i] for i in order],
                "distances": [[base["distances"][i][j] for j in order] for i in order],
                "labels": [base["labels"][i] for i in order],
                "other_labels": [base["other_labels"][i] for i in order],
                "min_silhouette": 0.6,
                "min_adjusted_rand": 0.5,
            }
            output = self.analyze(data)
            self.assertEqual(output["outcome"], "finding")
            self.assertEqual(output["silhouette"], float(MEAN))
            self.assertEqual(output["adjusted_rand"], float(ARI))
            by_item = {row["item"]: row["silhouette"] for row in output["silhouettes"]}
            self.assertEqual(by_item["a"], float(SCORES[0]))
            self.assertEqual(by_item["c"], float(SCORES[2]))
        self.assertGreater(len(seen), 100)

    def test_real_names_are_accepted_and_written_back(self):
        # By hand. Five names, clusters of three and two, within 1 and between
        # 2. a(i) = 1 and b(i) = 2, so every silhouette is (2-1)/2 = 1/2.
        names = list(REAL_NAMES.values())
        count = len(names)
        distances = []
        for i in range(count):
            row = []
            for j in range(count):
                if i == j:
                    row.append(0)
                elif (i < 3) == (j < 3):
                    row.append(1)
                else:
                    row.append(2)
            distances.append(row)
        output = self.analyze(
            {
                "items": names,
                "distances": distances,
                "labels": [0, 0, 0, 1, 1],
                "other_labels": [0, 0, 0, 1, 1],
                "min_silhouette": -1,
                "min_adjusted_rand": -1,
            }
        )
        self.assert_outcome(output, "pass")
        self.assertEqual([row["item"] for row in output["silhouettes"]], names)
        self.assertEqual(output["silhouette"], float(Fraction(1, 2)))

    def test_names_that_differ_only_in_spaces_or_joiners(self):
        items = line()
        items["items"] = ["a b", "a  b", "c", "d", "e", "f"]
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            self.analyze(items)
        # A joiner inside "low" has the same look as the other "low" labels.
        labels = line()
        labels["labels"][0] = "l\u200cow"
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            self.analyze(labels)
        repeated = line()
        repeated["items"][1] = "a"
        with self.assertRaisesRegex(ValueError, "an item name is repeated"):
            self.analyze(repeated)
        folded = line()
        folded["items"][0] = "é"
        folded["items"][1] = "e\u0301"
        with self.assertRaisesRegex(ValueError, "an item name is repeated"):
            self.analyze(folded)

    def test_a_character_that_is_no_part_of_a_name(self):
        given = line()
        given["items"][0] = "rec\u00adord"
        with self.assertRaises(ValueError) as caught:
            self.analyze(given)
        self.assertIn("U+00AD", str(caught.exception))
        self.assertIn("no part of a name", str(caught.exception))
        given = line()
        given["labels"][0] = " low"
        with self.assertRaisesRegex(ValueError, "at an end of it"):
            self.analyze(given)

    def test_the_matrix_must_be_square_symmetric_and_zero_on_the_diagonal(self):
        short = line()
        short["distances"] = short["distances"][:5]
        with self.assertRaisesRegex(ValueError, "square"):
            self.analyze(short)
        wide = line()
        wide["distances"][2] = wide["distances"][2][:5]
        with self.assertRaisesRegex(ValueError, "row 3 must hold 6"):
            self.analyze(wide)
        tilted = line()
        tilted["distances"][0][1] = 9
        with self.assertRaisesRegex(ValueError, "transpose"):
            self.analyze(tilted)
        diagonal = line()
        diagonal["distances"][0][0] = 1
        with self.assertRaisesRegex(ValueError, "must be 0"):
            self.analyze(diagonal)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        # Two items are inside the item bound. The only partitions are one
        # cluster or two singletons, so the silhouette is not computed.
        two = {
            "items": ["a", "b"],
            "distances": [[0, 1], [1, 0]],
            "labels": [0, 0],
            "other_labels": [0, 1],
            "min_silhouette": -1,
            "min_adjusted_rand": -1,
        }
        accepted = analyze(two)
        self.assert_outcome(accepted, "undetermined", "one cluster")
        self.assertEqual(accepted["item_count"], 2)
        for count in (0, 1):
            with self.subTest(items=count):
                with self.assertRaisesRegex(ValueError, "2 to 500"):
                    analyze({"items": ["a"] * count, "distances": "unread"})
        # 0, 1e-6 and 1e6 are inside. Just outside each end is not, and neither
        # is a negative distance. A result means the distance was accepted.
        for value in (0, 1e-6, 1e6, 1, 1.0):
            with self.subTest(distance=value):
                found = analyze(dict(two, distances=[[0, value], [value, 0]]))
                self.assertEqual(found["item_count"], 2)
        outside = (
            math.nextafter(1e-6, 0.0),
            math.nextafter(1e6, math.inf),
            -1,
            -1e-6,
            1e-7,
            1e6 + 1,
            10**400,
            -(10**400),
            math.inf,
            -math.inf,
            math.nan,
            True,
            "1",
        )
        for value in outside:
            with self.subTest(rejected=value):
                with self.assertRaises(ValueError) as caught:
                    analyze(dict(two, distances=[[0, value], [value, 0]]))
                self.assertNotIsInstance(caught.exception, OverflowError)
        for value in (-1, 1, 0, -1.0, 1.0, 0.5):
            with self.subTest(limit=value):
                found = analyze(line(min_silhouette=value, min_adjusted_rand=value))
                self.assertIn(found["outcome"], ("pass", "finding", "undetermined"))
        for value in (
            math.nextafter(-1.0, -2.0),
            math.nextafter(1.0, 2.0),
            1.1,
            -1.1,
            10**400,
            math.nan,
            math.inf,
            True,
            "0",
        ):
            with self.subTest(limit_rejected=value):
                with self.assertRaises(ValueError) as caught:
                    analyze(line(min_silhouette=value))
                self.assertNotIsInstance(caught.exception, OverflowError)
        # -1e15 and 1e15 are whole-number labels. One past each end is not.
        for value in (-(10**15), 10**15, -1, 0, 1.0, 2e1):
            with self.subTest(label=value):
                labels = [value, value, 0, 0, 0, 0]
                if value == 0:
                    labels = [0, 0, 0, 1, 1, 1]
                found = analyze(line(labels=labels, other_labels=labels, min_silhouette=-1, min_adjusted_rand=-1))
                self.assertEqual(found["silhouettes"][0]["label"], int(value) if value != 0 else 0)
        for value in (-(10**15) - 1, 10**15 + 1, 1.5, True, False, 10**400, -(10**400), math.nan):
            with self.subTest(label_rejected=value):
                with self.assertRaises(ValueError) as caught:
                    analyze(line(labels=[value, 0, 0, 0, 0, 0]))
                self.assertNotIsInstance(caught.exception, OverflowError)

    def test_five_hundred_items_are_inside_the_bound(self):
        # By hand. Two clusters of 250, within 1 and between 2.
        # a(i) = 249 * 1 / 249 = 1, b(i) = 250 * 2 / 250 = 2,
        # s(i) = (2 - 1) / 2 = 1/2. The partitions agree, so the index is 1.
        # The limits equal those scores.
        output = self.analyze(blocks(500))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["item_count"], 500)
        self.assertEqual(output["cluster_count"], 2)
        self.assertEqual(output["silhouette"], float(Fraction(1, 2)))
        self.assertEqual(output["adjusted_rand"], float(Fraction(1, 1)))
        self.assertEqual(len(output["silhouettes"]), 500)

    def test_over_the_item_bound_is_refused_before_the_matrix_is_read(self):
        # 501 names. The first would fail the name rule if it were read, and
        # the distances value would fail if the matrix were read. The length
        # is refused first.
        items = ["a "] + [f"i{number}" for number in range(500)]
        self.assertEqual(len(items), 501)
        with self.assertRaises(ValueError) as caught:
            self.analyze({"items": items, "distances": "not a matrix", "labels": None})
        self.assertIn("2 to 500", str(caught.exception))
        self.assertNotIn("character", str(caught.exception))
        self.assertNotIn("distance", str(caught.exception).lower())

    def test_label_lists_of_the_wrong_length(self):
        short = line()
        short["labels"] = short["labels"][:5]
        with self.assertRaisesRegex(ValueError, "labels must be a list of 6"):
            self.analyze(short)
        long = line()
        long["other_labels"] = long["other_labels"] + ["high"]
        with self.assertRaisesRegex(ValueError, "other_labels must be a list of 6"):
            self.analyze(long)

    def test_absent_null_and_wrong_type_for_every_key(self):
        self.assert_requires("items", "distances", "labels")
        analyze = self.analyze
        given = line()
        for key in ("items", "distances", "labels"):
            for value in (None, "text", 1, 1.5, True, {}):
                with self.subTest(key=key, value=type(value).__name__):
                    with self.assertRaises(ValueError):
                        analyze(dict(given, **{key: value}))
        for value in (None, 1, 1.5, True, []):
            bad = line()
            bad["items"][0] = value
            with self.subTest(item=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze(bad)
        for value in (None, 1.5, True, [], {}):
            bad = line()
            bad["labels"][0] = value
            with self.subTest(label=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze(bad)
        for value in ("0.5", True, False, [], {}):
            with self.subTest(limit=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze(line(min_silhouette=value))
                with self.assertRaises(ValueError):
                    analyze(line(min_adjusted_rand=value))
        for value in ("text", 1, 1.5, True, {}):
            with self.subTest(other=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze(line(other_labels=value))
        extra = line(note="ignored")
        self.assertEqual(analyze(line()), analyze(extra))
        collided = line()
        collided["é"] = 1
        collided["e\u0301"] = 2
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        wanted = (SKILLS / self.NAME / "examples/output.json").read_text(encoding="utf-8")
        self.assertEqual(result.stdout, wanted)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(line(min_silhouette=2), "min_silhouette")
        self.assert_command_rejects(line(labels=[1.5, 0, 0, 0, 0, 0]), "labels")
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
        deep = []
        for _ in range(100000):
            deep = [deep]
        given = line()
        given["labels"][0] = deep
        with self.assertRaises(ValueError):
            self.analyze(given)

    def test_the_output_does_not_grow_faster_than_the_input(self):
        # By hand for both sizes: two equal clusters, within 1 and between 2,
        # so every silhouette is 1/2 and the index of two identical partitions
        # is 1. The output is one row per item. The input is the whole matrix.
        def ratio(count):
            given = blocks(count)
            output = self.analyze(given)
            self.assertEqual(output["silhouette"], float(Fraction(1, 2)))
            self.assertEqual(output["adjusted_rand"], float(Fraction(1, 1)))
            self.assertEqual(len(output["silhouettes"]), count)
            return len(json.dumps(output)) / len(json.dumps(given))

        self.assertLessEqual(ratio(8), ratio(4))
