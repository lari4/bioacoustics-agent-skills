"""Tests for the clustered-resampling-inference skill.

Every expected number carries a comment that names its route: by hand from
the means, or the same draws made here with random.Random(seed).random() and
not with the helper. The scaffold is in tests/test_input_checks.py.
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
    "Compare cluster bootstrap intervals and cluster-label permutation "
    "p-values with the naive observation-level results."
)


def clusters_of(rows, **extra):
    """Return an input. rows are (name, label, values)."""
    data = {
        "clusters": [
            {"name": name, "label": label, "values": list(values)}
            for name, label, values in rows
        ],
        "seed": 1,
        "interval": 0.5,
    }
    data.update(extra)
    return data


def draw_index(rng, count):
    return int(rng.random() * count)


def permute(rng, labels):
    items = list(labels)
    for i in range(len(items) - 1, 0, -1):
        j = draw_index(rng, i + 1)
        items[i], items[j] = items[j], items[i]
    return items


def difference(pairs, labels):
    pools = {label: [] for label in labels}
    for label, value in pairs:
        pools[label].append(value)
    if any(not pools[label] for label in labels):
        return None
    means = [sum(pools[label], Fraction(0)) / len(pools[label]) for label in labels]
    return means[1] - means[0]


def replay(rows, seed, resamples, level):
    """Replay the draws in SKILL.md without the helper.

    rows are already in name order, and each values list is sorted. The
    arithmetic is exact fractions. Index and Fisher-Yates match the helper.
    """
    clusters = [
        (name, label, [Fraction(value) for value in values])
        for name, label, values in rows
    ]
    labels = tuple(sorted({label for _name, label, _values in clusters}))
    observations = [
        (label, value) for _name, label, values in clusters for value in values
    ]
    observed = difference(
        [(label, value) for _name, label, values in clusters for value in values],
        labels,
    )
    rng = random.Random(seed)
    group = len(clusters)
    cluster_stats = []
    for _replicate in range(resamples):
        chosen = [clusters[draw_index(rng, group)] for _draw in range(group)]
        pairs = [(label, value) for _name, label, values in chosen for value in values]
        cluster_stats.append(difference(pairs, labels))
    count = len(observations)
    naive_stats = []
    for _replicate in range(resamples):
        chosen = [observations[draw_index(rng, count)] for _draw in range(count)]
        naive_stats.append(difference(chosen, labels))
    observed_abs = abs(observed)
    cluster_labels = [label for _name, label, _values in clusters]
    cluster_hits = 0
    for _replicate in range(resamples):
        perm = permute(rng, cluster_labels)
        pairs = [
            (perm[index], value)
            for index, (_name, _label, values) in enumerate(clusters)
            for value in values
        ]
        if abs(difference(pairs, labels)) >= observed_abs:
            cluster_hits += 1
    observation_labels = [label for label, _value in observations]
    naive_hits = 0
    for _replicate in range(resamples):
        perm = permute(rng, observation_labels)
        pairs = [(perm[index], observations[index][1]) for index in range(count)]
        if abs(difference(pairs, labels)) >= observed_abs:
            naive_hits += 1

    def span(stats):
        defined = sorted(stat for stat in stats if stat is not None)
        if not defined:
            return None
        lower = int(((1 - Fraction(str(level))) / 2) * len(defined))
        upper = len(defined) - 1 - lower
        return (defined[lower], defined[upper])

    return {
        "observed": observed,
        "cluster_stats": cluster_stats,
        "naive_stats": naive_stats,
        "cluster_span": span(cluster_stats),
        "naive_span": span(naive_stats),
        "cluster_p": Fraction(1 + cluster_hits, 1 + resamples),
        "naive_p": Fraction(1 + naive_hits, 1 + resamples),
    }


WORKED = [
    ("ann", "control", [0, 2]),
    ("bee", "control", [2]),
    ("cy", "playback", [4, 8]),
    ("dee", "playback", [6]),
]


class ClusteredResamplingInferenceTests(InputCheckTests):
    """Cluster bootstrap intervals and cluster-label permutation p-values."""

    NAME = "clustered-resampling-inference"
    OUTPUT_KEYS = (
        "outcome reasons cluster_count cluster_count_low cluster_count_high "
        "observation_count label_low label_high "
        "observed_difference cluster_interval naive_interval cluster_p naive_p "
        "defined_cluster_resamples defined_naive_resamples resamples seed "
        "interval min_clusters alpha"
    ).split()

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand. Control values 0, 2 and 2, mean 4/3. Playback values 4, 8
        # and 6, mean 6. Difference 6 - 4/3 = 14/3.
        # The cluster resamples of seed 5, by the indexes below: cy, cy, dee,
        # dee (no control, dropped); cy, dee, ann, bee (all, 14/3); dee, cy,
        # dee, ann (control mean 1, playback 6, 4, 8, 6, mean 6, so 5); bee,
        # ann, cy, cy (4/3 and 6, 14/3). Sorted 14/3, 14/3, 5, tail share
        # 1/4, integer part of 3/4 is 0: 14/3 to 5.
        # The naive resamples of 0, 2, 2, 4, 8, 6 by index: 0 1 1 5 4 0 is
        # 7 - 1 = 6; 4 0 3 0 0 5 is 6 - 0 = 6; 1 1 5 5 1 5 is 6 - 2 = 4;
        # 3 4 1 5 4 5 is 32/5 - 2 = 22/5. The integer part of 4/4 is 1: the
        # second and the third of 4, 22/5, 6, 6.
        # No permutation of either kind reaches 14/3, so both p are 1/5.
        rng = random.Random(5)
        drawn = [[draw_index(rng, 4) for _ in range(4)] for _ in range(4)]
        self.assertEqual(drawn, [[2, 2, 3, 3], [2, 3, 0, 1], [3, 2, 3, 0], [1, 0, 2, 2]])
        drawn = [[draw_index(rng, 6) for _ in range(6)] for _ in range(4)]
        self.assertEqual(
            drawn,
            [[0, 1, 1, 5, 4, 0], [4, 0, 3, 0, 0, 5], [1, 1, 5, 5, 1, 5], [3, 4, 1, 5, 4, 5]],
        )
        played = replay(WORKED, seed=5, resamples=4, level=0.5)
        self.assertEqual(
            played["cluster_stats"], [None, Fraction(14, 3), Fraction(5), Fraction(14, 3)]
        )
        self.assertEqual(played["naive_stats"], [6, 6, 4, Fraction(22, 5)])
        output = run(self.NAME, **example_input(self.NAME))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["observed_difference"], float(Fraction(14, 3)))
        self.assertEqual(output["cluster_interval"], [float(Fraction(14, 3)), 5.0])
        self.assertEqual(output["naive_interval"], [4.4, 6.0])
        self.assertEqual(output["cluster_p"], 0.2)
        self.assertEqual(output["naive_p"], 0.2)
        self.assertEqual(output["defined_cluster_resamples"], 3)
        self.assertEqual(output["defined_naive_resamples"], 4)
        self.assertEqual(output, example_output(self.NAME))

    def test_order_does_not_change_the_result(self):
        data = example_input(self.NAME)
        shuffled = {
            "interval": data["interval"],
            "seed": data["seed"],
            "alpha": data["alpha"],
            "min_clusters": data["min_clusters"],
            "resamples": data["resamples"],
            "clusters": [
                {"values": [8, 4], "label": "playback", "name": "cy"},
                {"name": "ann", "values": [2, 0], "label": "control"},
                {"label": "control", "name": "bee", "values": [2]},
                {"label": "playback", "values": [6], "name": "dee"},
            ],
        }
        self.assertEqual(self.analyze(data), self.analyze(shuffled))

    def test_a_low_cluster_count_and_disagreeing_p_values_are_findings(self):
        low = run(
            self.NAME, **clusters_of(WORKED, seed=5, resamples=4, min_clusters=5, alpha=0.25)
        )
        self.assert_outcome(low, "finding", "cluster_count 4 is below min_clusters 5")
        self.assertEqual(len(low["reasons"]), 1)
        # Seed 1: one of four cluster permutations reaches 14/3, the observed
        # labels themselves, so cluster_p is 2/5. No observation permutation
        # does, so naive_p is 1/5.
        split = run(self.NAME, **clusters_of(WORKED, resamples=4, min_clusters=2, alpha=0.25))
        self.assert_outcome(
            split,
            "finding",
            "cluster_p 0.400000 is not below alpha 0.250000 and naive_p 0.200000 is below",
        )
        self.assertEqual(len(split["reasons"]), 1)

    def test_a_p_value_equal_to_alpha_is_not_below_it(self):
        # Seed 1 has cluster_p 2/5 and naive_p 1/5: at alpha 0.4 only the
        # naive one is below. Seed 0 has 4/5 and 2/5: at 0.4 neither is.
        first = run(self.NAME, **clusters_of(WORKED, resamples=4, min_clusters=2, alpha=0.4))
        self.assertEqual((first["cluster_p"], first["naive_p"]), (0.4, 0.2))
        self.assert_outcome(first, "finding", "cluster_p 0.400000 is not below alpha 0.400000")
        second = run(
            self.NAME, **clusters_of(WORKED, seed=0, resamples=4, min_clusters=2, alpha=0.4)
        )
        self.assertEqual((second["cluster_p"], second["naive_p"]), (0.8, 0.4))
        self.assert_outcome(second, "pass")

    def test_too_few_resamples_for_alpha_is_undetermined(self):
        # The smallest p-value of 4 resamples is 1/5. Equal to alpha is not
        # below it, so no data could give a p-value below 0.2.
        for alpha, outcome in ((0.2, "undetermined"), (0.21, "pass"), (0.05, "undetermined")):
            output = run(
                self.NAME,
                **clusters_of(WORKED, seed=5, resamples=4, min_clusters=2, alpha=alpha),
            )
            with self.subTest(alpha=alpha):
                self.assertEqual((output["cluster_p"], output["naive_p"]), (0.2, 0.2))
                self.assert_outcome(output, outcome)
                self.assertEqual(
                    output["reasons"],
                    []
                    if outcome == "pass"
                    else [
                        "the smallest p-value of 4 resamples, 0.200000, is not below "
                        f"alpha {alpha:.6f}, so the p-values were not judged"
                    ],
                )
        # The bound on the product forces it: 13200 observations allow 15.
        rows = [
            (f"c{i:02d}", "control" if i < 6 else "playback", [i % 3 + (i >= 6)] * 1100)
            for i in range(12)
        ]
        large = run(self.NAME, **clusters_of(rows, resamples=15, min_clusters=2, alpha=0.05))
        self.assertNotEqual(large["outcome"], "pass")
        self.assertTrue(any("smallest p-value of 15" in r for r in large["reasons"]))

    def test_a_label_with_one_cluster_is_not_compared(self):
        # Every resample that keeps both labels holds a and b once or more,
        # so its difference is the observed one: by hand 6 - 2 = 4, and
        # 106/3 - 103/3 = 1. The interval has width 0 and excludes 0. In the
        # second table the naive interval includes 0, and that disagreement
        # is no finding, because nothing varied between clusters.
        for low, high, difference_ in (([1, 2, 3], [4, 5, 9], 4), ([1, 2, 100], [0, 1, 105], 1)):
            output = run(
                self.NAME,
                **clusters_of(
                    [("a", "control", low), ("b", "playback", high)],
                    interval=0.95,
                    min_clusters=2,
                    alpha=0.05,
                ),
            )
            with self.subTest(high=high):
                self.assertEqual(output["cluster_interval"], [difference_, difference_])
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [
                        f'label "{label}" has 1 cluster, so the cluster interval holds no '
                        "variance between its clusters and was not compared"
                        for label in ("control", "playback")
                    ],
                )
        self.assertLess(output["naive_interval"][0], 0)
        self.assertGreater(output["naive_interval"][1], 0)
        # One label with one cluster is enough, on either side, and the total
        # may be far above min_clusters.
        for single, many in (("control", "playback"), ("playback", "control")):
            rows = [("a", single, [1, 5])] + [(f"m{i}", many, [i]) for i in range(9)]
            output = run(self.NAME, **clusters_of(rows, resamples=30, min_clusters=10, alpha=0.05))
            counts = [output["cluster_count_low"], output["cluster_count_high"]]
            with self.subTest(single=single):
                self.assertEqual(counts, [1, 9] if single == "control" else [9, 1])
                self.assertEqual(output["cluster_count"], 10)
                self.assertNotEqual(output["outcome"], "pass")
                self.assertTrue(any(f'label "{single}" has 1 cluster' in r for r in output["reasons"]))
                self.assertFalse(any("disagree" in r for r in output["reasons"]))

    def test_a_label_in_a_reason_is_written_as_json(self):
        rows = [("a", 'say "hi"', [1, 2]), ("b", "é \\", [1, 3])]
        output = run(self.NAME, **clusters_of(rows, resamples=9, min_clusters=2, alpha=0.5))
        named = [reason.partition(" has 1 cluster")[0] for reason in output["reasons"]]
        self.assertEqual(named[:2], ['label "say \\"hi\\""', 'label "é \\\\"'])

    def test_the_interval_leaves_out_its_tails(self):
        # Seed 5, 200 resamples, level 0.9. Counted once outside this module
        # and the helper: 173 cluster and 195 naive resamples keep both
        # labels, so the lower index is the integer part of 173/20 = 8 and of
        # 195/20 = 9. The naive differences run from 2 to 22/3, and the
        # tenth from either end are 5/2 and 20/3.
        played = replay(WORKED, seed=5, resamples=200, level=0.9)
        naive = sorted(stat for stat in played["naive_stats"] if stat is not None)
        self.assertEqual((len(naive), naive[0], naive[-1]), (195, 2, Fraction(22, 3)))
        self.assertEqual((naive[9], naive[-10]), (Fraction(5, 2), Fraction(20, 3)))
        output = run(self.NAME, **clusters_of(WORKED, seed=5, resamples=200, interval=0.9))
        self.assertEqual(output["naive_interval"], [2.5, float(Fraction(20, 3))])
        self.assertEqual(output["cluster_interval"], [4.0, 5.0])
        self.assertEqual(output["defined_cluster_resamples"], 173)

    def test_intervals_disagree_when_only_the_naive_end_is_zero(self):
        # Replaying the draws of seed 1: the cluster interval is 1 to 8/3,
        # which excludes 0, and the naive interval is 0 to 12/5, which
        # includes it. Both p-values are 3/5, so neither is below alpha 0.5.
        rows = [
            ("ann", "control", [0, 2]),
            ("bee", "control", [2]),
            ("cy", "playback", [0, 3]),
            ("dee", "playback", [4]),
        ]
        played = replay(rows, seed=1, resamples=4, level=0.5)
        self.assertEqual(played["cluster_span"], (Fraction(1), Fraction(8, 3)))
        self.assertEqual(played["naive_span"], (Fraction(0), Fraction(12, 5)))
        self.assertEqual((played["cluster_p"], played["naive_p"]), (Fraction(3, 5), Fraction(3, 5)))
        output = run(
            self.NAME,
            **clusters_of(rows, resamples=4, min_clusters=2, alpha=0.5),
        )
        self.assert_outcome(
            output,
            "finding",
            "cluster interval 1.000000 to 2.666667 and naive interval "
            "0.000000 to 2.400000 disagree on whether 0 is inside",
        )
        self.assertEqual(len(output["reasons"]), 1)
        # The same disagreement is still a finding when alpha was not declared,
        # and that missing limit is reported after the finding.
        missing = run(self.NAME, **clusters_of(rows, resamples=4, min_clusters=2))
        self.assertEqual(missing["outcome"], "finding")
        self.assertIn("disagree on whether 0 is inside", missing["reasons"][0])
        self.assertIn("alpha is not declared", missing["reasons"][1])

    def test_missing_limits_and_a_bootstrap_that_keeps_one_label(self):
        bare = run(self.NAME, **clusters_of(WORKED, resamples=4))
        self.assert_outcome(bare, "undetermined", "min_clusters is not declared")
        self.assertEqual(bare["cluster_p"], float(Fraction(2, 5)))
        self.assertIsNone(bare["min_clusters"])
        self.assertIsNone(bare["alpha"])
        self.assertEqual(
            bare["reasons"],
            [
                "min_clusters is not declared, so the number of clusters was not judged",
                "alpha is not declared, so the p-values were not judged",
            ],
        )
        # null is the same as an absent key. The default of resamples is 999,
        # so this comparison sets it.
        again = clusters_of(WORKED, resamples=4, min_clusters=None, alpha=None)
        self.assertEqual(self.analyze(again), bare)
        # Seed 0, two clusters, one resample: the first two draws of
        # random.Random(0) are both index 1, so both copies are the second
        # cluster and the cluster interval is null.
        rng = random.Random(0)
        self.assertEqual([draw_index(rng, 2), draw_index(rng, 2)], [1, 1])
        dropped = run(
            self.NAME,
            **clusters_of(
                [("a", "control", [1]), ("b", "playback", [2])],
                seed=0,
                resamples=1,
                min_clusters=2,
                alpha=0.25,
            ),
        )
        self.assert_outcome(
            dropped,
            "undetermined",
            "no cluster resample kept both labels",
        )
        self.assertIsNone(dropped["cluster_interval"])
        self.assertEqual(dropped["defined_cluster_resamples"], 0)

    def test_the_default_resamples_is_999(self):
        output = run(
            self.NAME,
            **clusters_of(
                [("a", "control", [1]), ("b", "playback", [2])],
                seed=0,
                min_clusters=2,
                alpha=1,
            ),
        )
        self.assertEqual(output["resamples"], 999)
        played = replay(
            [("a", "control", [1]), ("b", "playback", [2])],
            seed=0,
            resamples=999,
            level=0.5,
        )
        self.assertEqual(output["cluster_p"], float(played["cluster_p"]))
        self.assertEqual(output["naive_p"], float(played["naive_p"]))
        again = clusters_of(
            [("a", "control", [1]), ("b", "playback", [2])],
            seed=0,
            resamples=None,
            min_clusters=2,
            alpha=1,
        )
        self.assertEqual(self.analyze(again)["resamples"], 999)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        base = clusters_of(WORKED, resamples=1, min_clusters=2, alpha=1)
        for value in (0, 1e-6, -1e-6, 1e6, -1e6):
            with self.subTest(value=value):
                rows = [("a", "control", [value]), ("b", "playback", [value])]
                self.assertEqual(analyze(clusters_of(rows, resamples=1, min_clusters=2, alpha=1))["observation_count"], 2)
        for value in (
            math.nextafter(1e-6, 0),
            math.nextafter(-1e-6, 0),
            math.nextafter(1e6, math.inf),
            math.nextafter(-1e6, -math.inf),
            True,
            "1",
            10**400,
            math.nan,
            math.inf,
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(clusters_of([("a", "control", [value]), ("b", "playback", [1])], resamples=1))
        wide = [("a", "control", [1] * 10000), ("b", "playback", [1] * 10000)]
        self.assertEqual(
            analyze(clusters_of(wide, resamples=1, min_clusters=2, alpha=1))["observation_count"],
            20000,
        )
        with self.assertRaises(ValueError):
            analyze(clusters_of([("a", "control", [1] * 10001), ("b", "playback", [1])], resamples=1))
        many = [(f"c{i:04d}", "control" if i % 2 == 0 else "playback", [1]) for i in range(2000)]
        self.assertEqual(analyze(clusters_of(many, resamples=1, min_clusters=2, alpha=1))["cluster_count"], 2000)
        with self.assertRaises(ValueError):
            analyze(clusters_of(many[:1], resamples=1))
        with self.assertRaises(ValueError):
            analyze(clusters_of(many + [("zz", "control", [1])], resamples=1))
        for key, inside, outside in (
            ("interval", (0.5, 0.99), (math.nextafter(0.5, 0), math.nextafter(0.99, 1), 10**400)),
            ("alpha", (1e-6, 1), (math.nextafter(1e-6, 0), math.nextafter(1.0, 2.0), 10**400, math.nan)),
        ):
            for value in inside:
                with self.subTest(key=key, value=value):
                    analyze(dict(base, **{key: value}))
            for value in outside:
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        analyze(dict(base, **{key: value}))
        for value in (0, 2**32 - 1, 1.0):
            with self.subTest(seed=value):
                self.assertEqual(analyze(dict(base, seed=value))["seed"], int(value))
        for value in (-1, 2**32, 1.5, True, 10**400):
            with self.subTest(seed=value):
                with self.assertRaises(ValueError):
                    analyze(dict(base, seed=value))
        for value in (1, 20000, 4.0):
            with self.subTest(resamples=value):
                data = clusters_of(
                    [("a", "control", [1]), ("b", "playback", [2])],
                    resamples=value,
                    min_clusters=2,
                    alpha=1,
                )
                if value == 20000:
                    data["clusters"][0]["values"] = [1] * 5
                    data["clusters"][1]["values"] = [2] * 5
                self.assertEqual(analyze(data)["resamples"], int(value))
        for value in (0, 20001, 1.5, True, 10**400):
            with self.subTest(resamples=value):
                with self.assertRaises(ValueError):
                    analyze(dict(base, resamples=value))
        # 20000 resamples times 10 observations is the last legal product.
        # 20000 times 11 is the first product the helper refuses.
        legal = clusters_of(
            [("a", "control", [1] * 5), ("b", "playback", [2] * 5)],
            resamples=20000,
            min_clusters=2,
            alpha=1,
        )
        self.assertEqual(analyze(legal)["observation_count"], 10)
        with self.assertRaisesRegex(ValueError, "at most 200000"):
            analyze(
                clusters_of(
                    [("a", "control", [1] * 6), ("b", "playback", [2] * 5)],
                    resamples=20000,
                )
            )
        for value in (2, 10**15, 2.0):
            with self.subTest(min_clusters=value):
                self.assertEqual(
                    analyze(dict(base, min_clusters=value))["min_clusters"],
                    int(value),
                )
        for value in (1, 10**15 + 1, 2.5, True, 10**400):
            with self.subTest(min_clusters=value):
                with self.assertRaises(ValueError):
                    analyze(dict(base, min_clusters=value))

    def test_malformed_input(self):
        self.assert_requires("clusters", "seed", "interval")
        analyze = self.analyze
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        with self.assertRaisesRegex(ValueError, "exactly two labels"):
            analyze(clusters_of([("a", "control", [1]), ("b", "control", [2])]))
        with self.assertRaisesRegex(ValueError, "exactly two labels"):
            analyze(
                clusters_of(
                    [
                        ("a", "control", [1]),
                        ("b", "playback", [2]),
                        ("c", "other", [3]),
                    ]
                )
            )
        with self.assertRaisesRegex(ValueError, "repeated"):
            analyze(clusters_of([("a", "control", [1]), ("a", "playback", [2])]))
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            analyze(clusters_of([("a b", "control", [1]), ("a  b", "playback", [2])]))
        with self.assertRaisesRegex(ValueError, "lacks values"):
            analyze(
                {
                    "clusters": [
                        {"name": "a", "label": "control"},
                        {"name": "b", "label": "playback", "values": [1]},
                    ],
                    "seed": 1,
                    "interval": 0.5,
                }
            )
        with self.assertRaisesRegex(ValueError, "must be a JSON object"):
            analyze(dict(clusters_of(WORKED), clusters=["a", "b"]))
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["clusters"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        collided = json.loads(json.dumps(base))
        collided["clusters"][0]["e\u0301"] = 1
        collided["clusters"][0]["\u00e9"] = 2
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for label in ("a ", "\u00ad"):
            what = "cluster 1: name"
            with self.subTest(label=label):
                message = fault_text(what, label)
                with self.assertRaises(ValueError) as caught:
                    run(
                        self.NAME,
                        **clusters_of([(label, "control", [1]), ("b", "playback", [2])]),
                    )
                self.assertEqual(str(caught.exception), message)

    def test_real_names_and_generated_names(self):
        self.assertEqual(len(REAL_NAMES), 5)
        rows = [
            (name, "control" if i == 0 else "playback", [1])
            for i, name in enumerate(REAL_NAMES.values())
        ]
        # Two labels: the first name is control and the rest are playback.
        output = run(self.NAME, **clusters_of(rows, resamples=1, min_clusters=2, alpha=1))
        self.assertEqual(output["cluster_count"], 5)
        analyze = self.analyze
        texts = generated_texts(80, seed=71) + ["a" * 1000, "a" * 1001]
        names = refused = 0
        for text in texts:
            name = unicodedata.normalize("NFC", text)
            if not is_name(name) or name in ("control", "playback"):
                refused += 1
                with self.assertRaises(ValueError):
                    analyze(clusters_of([(text, "control", [1]), ("b", "playback", [2])]))
                continue
            names += 1
            found = analyze(
                clusters_of(
                    [(text, "control", [1]), ("b", "playback", [2])],
                    resamples=1,
                    min_clusters=2,
                    alpha=1,
                )
            )
            self.assertEqual(found["cluster_count"], 2)
        self.assertGreater(names, 20)
        self.assertGreater(refused, 10)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(dict(example_input(self.NAME), seed=-1), "seed")
        usage = command(self.NAME)
        self.assertNotEqual(usage.returncode, 0)
        self.assertEqual(usage.stdout, "")
        self.assertIn("Usage:", usage.stderr)
        missing = command(self.NAME, "no-such-file.json")
        self.assertNotEqual(missing.returncode, 0)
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
        deep = []
        for _ in range(100000):
            deep = [deep]
        data = example_input(self.NAME)
        data["clusters"][0]["values"] = [deep]
        with self.assertRaises(ValueError):
            self.analyze(data)

    def test_the_output_does_not_grow_with_the_clusters(self):
        def size(count):
            rows = [
                (f"c{i:04d}", "control" if i % 2 == 0 else "playback", [i % 5])
                for i in range(count)
            ]
            data = clusters_of(rows, resamples=2, min_clusters=2, alpha=1)
            output = self.analyze(data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(size(40), size(20))
