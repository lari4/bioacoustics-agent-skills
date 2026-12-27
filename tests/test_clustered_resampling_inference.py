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
]


class ClusteredResamplingInferenceTests(InputCheckTests):
    """Cluster bootstrap intervals and cluster-label permutation p-values."""

    NAME = "clustered-resampling-inference"
    OUTPUT_KEYS = (
        "outcome reasons cluster_count observation_count label_low label_high "
        "observed_difference cluster_interval naive_interval cluster_p naive_p "
        "defined_cluster_resamples defined_naive_resamples resamples seed "
        "interval min_clusters alpha"
    ).split()

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        # By hand. Control values 0, 2 and 2, mean 4/3. Playback values 4 and
        # 8, mean 6. Difference 6 - 4/3 = 14/3.
        # The first cluster resample of seed 1 draws ann, cy and cy, checked
        # by replaying random.Random(1) below. Control is 0 and 2, mean 1.
        # Playback is 4, 8, 4 and 8, mean 6. Difference 5.
        # One resample is only control and is dropped. The other two equal
        # 14/3. Sorted defined values: 14/3, 14/3, 5. Level 0.5, three values,
        # tail share 1/4, integer part of 3/4 is 0, so the interval is the
        # first and the last: 14/3 to 5.
        # One of four cluster permutations has absolute difference at least
        # 14/3, so cluster_p = (1 + 1) / 5 = 2/5. The naive interval and
        # naive_p come from the same replay.
        data = example_input(self.NAME)
        output = run(self.NAME, **data)
        played = replay(WORKED, seed=1, resamples=4, level=0.5)
        self.assertEqual(played["observed"], Fraction(14, 3))
        self.assertEqual(played["cluster_stats"][0], Fraction(5))
        self.assertIsNone(played["cluster_stats"][1])
        self.assertEqual(played["cluster_span"], (Fraction(14, 3), Fraction(5)))
        self.assertEqual(played["naive_span"], (Fraction(8, 3), Fraction(22, 3)))
        self.assertEqual(played["cluster_p"], Fraction(2, 5))
        self.assertEqual(played["naive_p"], Fraction(3, 5))
        # The first naive resample draws observations 3, 0, 2, 3 and 1 of the
        # sorted list (control 0, control 2, control 2, playback 4, playback
        # 8): playback 4, control 0, control 2, playback 4, control 2.
        # Control mean 4/3, playback mean 4, difference 4 - 4/3 = 8/3, the
        # lower end of the naive interval.
        self.assertEqual(played["naive_stats"][0], Fraction(8, 3))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["observed_difference"], float(Fraction(14, 3)))
        self.assertEqual(
            output["cluster_interval"],
            [float(Fraction(14, 3)), float(Fraction(5))],
        )
        self.assertEqual(
            output["naive_interval"],
            [float(Fraction(8, 3)), float(Fraction(22, 3))],
        )
        self.assertEqual(output["cluster_p"], float(Fraction(2, 5)))
        self.assertEqual(output["naive_p"], float(Fraction(3, 5)))
        self.assertEqual(output["defined_cluster_resamples"], 3)
        self.assertEqual(output["defined_naive_resamples"], 3)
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
            ],
        }
        self.assertEqual(self.analyze(data), self.analyze(shuffled))

    def test_a_low_cluster_count_and_disagreeing_p_values_are_findings(self):
        low = run(self.NAME, **clusters_of(WORKED, resamples=4, min_clusters=4, alpha=0.25))
        self.assert_outcome(low, "finding", "cluster_count 3 is below min_clusters 4")
        self.assertEqual(len(low["reasons"]), 1)
        # cluster_p is 2/5 and naive_p is 3/5. 2/5 is below 0.5 and 3/5 is not.
        split = run(self.NAME, **clusters_of(WORKED, resamples=4, min_clusters=2, alpha=0.5))
        self.assert_outcome(
            split,
            "finding",
            "cluster_p 0.400000 is below alpha 0.500000 and naive_p 0.600000 is not below",
        )
        self.assertEqual(len(split["reasons"]), 1)

    def test_intervals_disagree_when_only_the_naive_end_is_zero(self):
        # Same draws as the worked example, with playback value 0 instead of
        # 4 and 8. Replaying the draws: the cluster interval is -4/3 to -1,
        # which excludes 0, and the naive interval is -4/3 to 0, which
        # includes 0. cluster_p is 4/5 and naive_p is 1, so neither is below
        # alpha 0.5.
        rows = [
            ("ann", "control", [0, 2]),
            ("bee", "control", [2]),
            ("cy", "playback", [0]),
        ]
        played = replay(rows, seed=1, resamples=4, level=0.5)
        self.assertEqual(played["cluster_span"], (Fraction(-4, 3), Fraction(-1)))
        self.assertEqual(played["naive_span"], (Fraction(-4, 3), Fraction(0)))
        self.assertEqual(played["cluster_p"], Fraction(4, 5))
        self.assertEqual(played["naive_p"], Fraction(1))
        output = run(
            self.NAME,
            **clusters_of(rows, resamples=4, min_clusters=2, alpha=0.5),
        )
        self.assert_outcome(
            output,
            "finding",
            "cluster interval -1.333333 to -1.000000 and naive interval "
            "-1.333333 to 0.000000 disagree on whether 0 is inside",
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
            ("interval", (0.5, 0.99), (math.nextafter(0.5, 0), math.nextafter(0.99, 1))),
            ("alpha", (1e-6, 1), (math.nextafter(1e-6, 0), math.nextafter(1.0, 2.0))),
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
        for value in (-1, 2**32, 1.5, True):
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
        for value in (0, 20001, 1.5, True):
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
        for value in (1, 10**15 + 1, 2.5, True):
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
