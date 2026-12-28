"""Tests for the grouped-split-design skill.

Expected folds are by hand from the population standard deviations, not from
the helper's stdout. The scaffold is in tests/test_input_checks.py.
"""

import json
import tempfile
import time
import unicodedata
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
)


SUMMARY = (
    "Build a stratified split in which each individual, site, recorder "
    "and date stays inside one test fold."
)

OUTPUT_KEYS = [
    "outcome",
    "reasons",
    "record_count",
    "group_count",
    "label_count",
    "n_splits",
    "seed",
    "fold_record_limit",
    "labels",
    "groups",
    "folds",
]


def design(records, **extra):
    """Return an input. records are (individual, site, label) unless overridden."""
    data = {
        "factors": ["individual", "site"],
        "label": "label",
        "n_splits": 2,
        "seed": 1,
        "records": [
            {"individual": individual, "site": site, "label": label}
            for individual, site, label in records
        ],
    }
    data.update(extra)
    return data


class GroupedSplitDesignTests(InputCheckTests):
    NAME = "grouped-split-design"
    OUTPUT_KEYS = OUTPUT_KEYS

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        output = self.analyze(example_input(self.NAME))
        self.assertEqual(output, example_output(self.NAME))
        # By hand. Shared factor values chain into four groups: a (3 song),
        # b (2 call), c (1 song), d (1 call). Population std of a pure group
        # is half its size, so the order is a, b, then c and d. a goes to
        # fold 0. b scores 17/48 on either fold and goes to the empty one,
        # fold 1. Either order of c and d then puts c on fold 1 and d on
        # fold 0. ceil(7/2) = 4, and no group is above 4.
        self.assertEqual(output["outcome"], "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["fold_record_limit"], 4)
        self.assertEqual([group["fold"] for group in output["groups"]], [0, 1, 1, 0])
        self.assertEqual(output["folds"][0]["record_count"], 4)
        self.assertEqual(output["folds"][0]["labels"][0]["test_records"], 1)
        self.assertEqual(output["folds"][0]["labels"][0]["train_records"], 2)
        self.assertEqual(output["folds"][1]["labels"][1]["test_records"], 1)
        self.assertEqual(output["folds"][1]["labels"][1]["train_records"], 3)

    def test_order_does_not_change_the_result(self):
        original = example_input(self.NAME)
        shuffled = json.loads(json.dumps(original))
        shuffled["records"].reverse()
        shuffled["factors"].reverse()
        shuffled["records"][0] = {
            key: shuffled["records"][0][key] for key in reversed(list(shuffled["records"][0]))
        }
        self.assertEqual(self.analyze(original), self.analyze(shuffled))

    def test_a_shared_factor_chains_and_a_repeated_spelling_does_not(self):
        # a shares a site with b, and b shares a recorder with c, so all
        # three are one group. n_splits 2 cannot place one group on two folds.
        chained = {
            "factors": ["individual", "site", "recorder"],
            "label": "label",
            "n_splits": 2,
            "seed": 1,
            "records": [
                {"individual": "a", "site": "east", "recorder": "r1", "label": "song"},
                {"individual": "b", "site": "east", "recorder": "r2", "label": "song"},
                {"individual": "c", "site": "west", "recorder": "r2", "label": "call"},
            ],
        }
        with self.assertRaisesRegex(ValueError, "greater than the 1 groups"):
            self.analyze(chained)
        # "east" is an individual on one record and a site on the other.
        # Those are different factors, so the records stay two groups.
        separate = design(
            [("east", "north", "song"), ("west", "east", "song")],
            seed=0,
        )
        output = self.analyze(separate)
        self.assertEqual(output["group_count"], 2)
        self.assertEqual(output["outcome"], "pass")

    def test_nfc_merges_one_individual(self):
        data = design(
            [("a\u0301", "s1", "song"), ("\u00e1", "s2", "song"), ("b", "s3", "call")]
        )
        output = self.analyze(data)
        self.assertEqual(output["group_count"], 2)
        sizes = sorted(group["records"] for group in output["groups"])
        self.assertEqual(sizes, [1, 2])

    def test_an_oversized_group_and_a_missing_label(self):
        # Five records. Four share an individual, so one group has 4. The
        # equal-split limit is ceil(5/2) = 3. The other group is one call.
        # The heavy group is placed first and the call goes to the empty
        # fold, so each side misses one label.
        data = design(
            [
                ("big", "s", "song"),
                ("big", "s", "song"),
                ("big", "s", "song"),
                ("big", "s", "song"),
                ("small", "t", "call"),
            ]
        )
        output = self.analyze(data)
        self.assert_outcome(
            output,
            "finding",
            "group 0 has 4 records, above the 3 a test fold of an equal split can hold",
            'test fold 0 is missing "call"',
            'train side of fold 0 is missing "song"',
            'test fold 1 is missing "song"',
            'train side of fold 1 is missing "call"',
        )
        self.assertEqual(output["fold_record_limit"], 3)
        # A group of exactly the limit is not above it. Two groups of 2,
        # limit 2. Each fold still misses one label, and the size is silent.
        even = design(
            [("a", "s1", "song"), ("a", "s1", "song"), ("b", "s2", "call"), ("b", "s2", "call")]
        )
        sized = self.analyze(even)
        self.assertEqual(sized["fold_record_limit"], 2)
        self.assertTrue(all("above the" not in reason for reason in sized["reasons"]))
        self.assertEqual(sized["outcome"], "finding")

    def test_too_few_groups_or_labels_is_malformed(self):
        with self.assertRaisesRegex(ValueError, "greater than the 2 groups"):
            self.analyze(design([("a", "s1", "song"), ("b", "s2", "call")], n_splits=3))
        four = design(
            [
                ("a", "s1", "song"),
                ("b", "s2", "call"),
                ("c", "s3", "chirp"),
                ("d", "s4", "whine"),
            ]
        )
        with self.assertRaisesRegex(ValueError, "records of every label"):
            self.analyze(four)
        # song has two records, so 2 is not greater than every label's count.
        kept = design(
            [("a", "s1", "song"), ("b", "s2", "song"), ("c", "s3", "call")]
        )
        self.assertEqual(self.analyze(kept)["outcome"], "finding")

    def test_the_seed_changes_a_tie(self):
        # Four singletons, two song and two call, all with the same deviation.
        # Seed 0 permutes them to 1, 0, 2, 3 and the folds are 1, 0, 0, 1.
        # Seed 1 permutes them to 3, 1, 2, 0 and the folds are 0, 1, 1, 0.
        # Both were placed by hand from the fold scores.
        rows = [("a", "s1", "song"), ("b", "s2", "song"), ("c", "s3", "call"), ("d", "s4", "call")]
        first = self.analyze(design(rows, seed=0))
        second = self.analyze(design(rows, seed=1))
        self.assertEqual([group["fold"] for group in first["groups"]], [1, 0, 0, 1])
        self.assertEqual([group["fold"] for group in second["groups"]], [0, 1, 1, 0])

    def folds_of(self, counts, n_splits):
        """Return the fold of each group. counts are one row of records for
        each label, for each group."""
        records = [
            {"individual": f"g{group}", "label": f"l{label}"}
            for group, row in enumerate(counts)
            for label, number in enumerate(row)
            for _ in range(number)
        ]
        output = self.analyze(
            {"factors": ["individual"], "label": "label", "n_splits": n_splits, "seed": 1, "records": records}
        )
        return [group["fold"] for group in output["groups"]], output

    def test_the_score_divides_by_the_class_and_takes_the_root(self):
        # By hand. Three folds, class totals 9 and 6. The squared deviations
        # of the groups are 8, 1/2, 2 and 0, so the order is 0, 2, 1, 3 for
        # every seed. Group 0 (5, 1) goes to fold 0. Group 2 (0, 2) scores
        # the same on folds 1 and 2 and goes to fold 1. Group 1 (3, 2) goes to
        # fold 2: class counts 5, 0, 3 and 1, 2, 2 spread least.
        # Group 3 (1, 1) then has, with s = sqrt(6)/3 = 0.8165:
        #   fold 0: 6, 0, 3 and 2, 2, 2: (3s / 9 + 0) / 2 = 0.1361
        #   fold 1: 5, 1, 3 and 1, 3, 2: (2s / 9 + s / 6) / 2 = 0.1588
        #   fold 2: 5, 0, 4 and 1, 2, 3: (2.1602 / 9 + s / 6) / 2 = 0.1880
        # so it goes to fold 0. Without the class totals folds 0 and 1 tie at
        # 3s / 2 and fold 1 holds fewer records. Without the root fold 0 has
        # 6/81 = 0.0741 and fold 1 has 8/243 + 2/108 = 0.0514. Either fault
        # puts it on fold 1.
        folds, _output = self.folds_of([(5, 1), (3, 2), (0, 2), (1, 1)], 3)
        self.assertEqual(folds, [0, 2, 1, 0])

    def test_equal_scores_are_a_tie_and_not_rounding_noise(self):
        # Class totals 4, 6, 3 and 3. By hand, when group 2 is placed, both
        # folds score 5/24 and hold 4 records, so the lower index wins. The
        # sums of the 50-digit roots differ in the last digit there.
        folds, output = self.folds_of([(2, 1, 0, 1), (2, 0, 1, 1), (0, 2, 1, 1), (0, 3, 1, 0)], 2)
        self.assertEqual(folds, [0, 1, 0, 0])
        self.assert_outcome(output, "finding", 'test fold 1 is missing "l1"')

    def test_only_the_first_20_missing_labels_are_listed(self):
        # Two groups on two folds, each with labels of its own: every label is
        # missing from one test fold and from the train side of the other. 10
        # labels are 20 reasons, all listed. 11 are 22, so 2 are counted.
        def split(labels):
            rows = [("a" if i % 2 else "b", "s" + str(i % 2), f"l{i:03d}") for i in range(labels)]
            return self.analyze(design(rows + [rows[0]]))

        exact = split(10)
        self.assertEqual(len(exact["reasons"]), 20)
        self.assertTrue(all('missing "l' in reason for reason in exact["reasons"]))
        over = split(11)
        self.assertEqual(len([r for r in over["reasons"] if 'missing "l0' in r]), 20)
        self.assertEqual(over["reasons"][-1], "2 more missing labels are not listed here")
        many = split(400)
        self.assertEqual(many["reasons"][-1], "780 more missing labels are not listed here")
        # The folds still carry every count: 800 sides without a label.
        rows = [row for fold in many["folds"] for row in fold["labels"]]
        zeros = sum(row[key] == 0 for row in rows for key in ("test_records", "train_records"))
        self.assertEqual(zeros, 800)
        self.assert_form(over)

    def test_a_label_in_a_reason_is_written_as_json(self):
        # Without quotes this label reads as a second fault.
        label = 'song of fold 1 "é" \\'
        reasons = self.analyze(design([("a", "s", label), ("a", "s", label), ("b", "t", "x")]))[
            "reasons"
        ]
        self.assertEqual(
            sorted(reason for reason in reasons if "song" in reason),
            [
                'test fold 1 is missing "song of fold 1 \\"é\\" \\\\"',
                'train side of fold 0 is missing "song of fold 1 \\"é\\" \\\\"',
            ],
        )

    def test_an_oversized_group_is_named_before_the_missing_labels(self):
        rows = [("a", "s", f"l{i:02d}") for i in range(30)] + [("b", "t", "l00")]
        reasons = self.analyze(design(rows))["reasons"]
        self.assertIn("has 30 records, above the 16", reasons[0])
        self.assertEqual(len(reasons), 1 + 20 + 1)

    def test_an_input_over_the_bound_is_refused_before_the_work(self):
        # 20000 groups times 10000 labels. The loop over the groups costs
        # that product, minutes, and the refusal must not wait for it. The
        # limit is wide: reading 20000 records takes well under a second.
        records = [
            {"individual": f"g{i:05d}", "label": f"l{i // 2:05d}"} for i in range(20000)
        ]
        data = {"factors": ["individual"], "label": "label", "n_splits": 2, "seed": 1, "records": records}
        start = time.perf_counter()
        with self.assertRaisesRegex(ValueError, "at most 80000"):
            self.analyze(data)
        self.assertLess(time.perf_counter() - start, 20)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        pair = design([("a", "s1", "song"), ("b", "s2", "song")], seed=0)
        self.assertEqual(analyze(pair)["record_count"], 2)
        wide = [
            {"individual": f"{i:05d}", "label": "song"}
            for i in range(20000)
        ]
        self.assertEqual(
            analyze(
                {
                    "factors": ["individual"],
                    "label": "label",
                    "n_splits": 2,
                    "seed": 0,
                    "records": wide,
                }
            )["record_count"],
            20000,
        )
        with self.assertRaises(ValueError):
            analyze(design([("a", "s1", "song")]))
        with self.assertRaises(ValueError):
            analyze(
                {
                    "factors": ["individual"],
                    "label": "label",
                    "n_splits": 2,
                    "seed": 0,
                    "records": wide + [{"individual": "extra", "label": "song"}],
                }
            )
        factors = [f"f{i}" for i in range(8)]
        eight = {
            "factors": factors,
            "label": "label",
            "n_splits": 2,
            "seed": 0,
            "records": [
                {**{factor: f"{factor}-a" for factor in factors}, "label": "song"},
                {**{factor: f"{factor}-b" for factor in factors}, "label": "song"},
            ],
        }
        self.assertEqual(analyze(eight)["group_count"], 2)
        with self.assertRaises(ValueError):
            analyze(dict(eight, factors=[]))
        with self.assertRaises(ValueError):
            analyze(dict(eight, factors=factors + ["f8"]))
        many = [
            {"individual": f"g{i:02d}", "label": "song"} for i in range(20)
        ]
        self.assertEqual(
            analyze(
                {
                    "factors": ["individual"],
                    "label": "label",
                    "n_splits": 20,
                    "seed": 1,
                    "records": many,
                }
            )["n_splits"],
            20,
        )
        for value in (1, 21, 2.5, True, 10**400):
            with self.subTest(n_splits=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, n_splits=value))
        self.assertEqual(analyze(dict(pair, n_splits=2.0))["n_splits"], 2)
        for value in (0, 2**32 - 1, 1.0):
            with self.subTest(seed=value):
                self.assertEqual(analyze(dict(pair, seed=value))["seed"], int(value))
        for value in (-1, 2**32, 1.5, True, 10**400):
            with self.subTest(seed=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, seed=value))
        # 5 squared times 4 labels times 800 groups is 80000, the last legal
        # product. 801 groups is the first product the helper refuses.
        def product(count):
            records = []
            for i in range(count):
                if i < 5:
                    label = "a"
                else:
                    label = "bcd"[(i - 5) % 3]
                records.append({"individual": f"p{i:04d}", "label": label})
            return {
                "factors": ["individual"],
                "label": "label",
                "n_splits": 5,
                "seed": 1,
                "records": records,
            }

        self.assertEqual(analyze(product(800))["group_count"], 800)
        with self.assertRaisesRegex(ValueError, "at most 80000"):
            analyze(product(801))

    def test_malformed_input(self):
        self.assert_requires("factors", "label", "n_splits", "seed", "records")
        analyze = self.analyze
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        with self.assertRaisesRegex(ValueError, "repeated"):
            analyze(dict(design([("a", "s1", "song"), ("b", "s2", "call")]), factors=["site", "site"]))
        with self.assertRaisesRegex(ValueError, "label uses a factor name"):
            analyze(dict(design([("a", "s1", "song"), ("b", "s2", "call")]), label="site"))
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            analyze(design([("a b", "s1", "song"), ("a  b", "s2", "call")]))
        with self.assertRaisesRegex(ValueError, "lacks site"):
            analyze(
                {
                    "factors": ["individual", "site"],
                    "label": "label",
                    "n_splits": 2,
                    "seed": 1,
                    "records": [
                        {"individual": "a", "label": "song"},
                        {"individual": "b", "site": "s2", "label": "call"},
                    ],
                }
            )
        with self.assertRaisesRegex(ValueError, "must be a JSON object"):
            analyze(dict(design([("a", "s1", "song"), ("b", "s2", "call")]), records=["a", "b"]))
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["records"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        collided = json.loads(json.dumps(base))
        collided["records"][0]["e\u0301"] = "1"
        collided["records"][0]["\u00e9"] = "2"
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for label in ("a ", "\u00ad"):
            what = "record 1: individual"
            with self.subTest(label=label):
                message = fault_text(what, label)
                with self.assertRaises(ValueError) as caught:
                    self.analyze(design([(label, "s1", "song"), ("b", "s2", "call")]))
                self.assertEqual(str(caught.exception), message)

    def test_real_names_and_generated_names(self):
        self.assertEqual(len(REAL_NAMES), 5)
        records = [
            {"individual": name, "label": "song"} for name in REAL_NAMES.values()
        ]
        output = self.analyze(
            {
                "factors": ["individual"],
                "label": "label",
                "n_splits": 2,
                "seed": 1,
                "records": records,
            }
        )
        self.assertEqual(output["group_count"], 5)
        texts = generated_texts(80, seed=71) + ["a" * 1000, "a" * 1001]
        names = refused = 0
        for text in texts:
            name = unicodedata.normalize("NFC", text)
            if not is_name(name) or name == "anchor":
                refused += 1
                with self.assertRaises(ValueError):
                    self.analyze(
                        {
                            "factors": ["individual"],
                            "label": "label",
                            "n_splits": 2,
                            "seed": 1,
                            "records": [
                                {"individual": text, "label": "song"},
                                {"individual": "anchor", "label": "song"},
                            ],
                        }
                    )
                continue
            names += 1
            found = self.analyze(
                {
                    "factors": ["individual"],
                    "label": "label",
                    "n_splits": 2,
                    "seed": 1,
                    "records": [
                        {"individual": text, "label": "song"},
                        {"individual": "anchor", "label": "song"},
                    ],
                }
            )
            self.assertEqual(found["group_count"], 2)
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
        data["records"][0]["individual"] = deep
        with self.assertRaises(ValueError):
            self.analyze(data)

    def test_the_output_does_not_grow_with_the_product(self):
        def size(count):
            records = [
                {"individual": f"c{i:04d}", "label": "song"} for i in range(count)
            ]
            data = {
                "factors": ["individual"],
                "label": "label",
                "n_splits": 2,
                "seed": 1,
                "records": records,
            }
            output = self.analyze(data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(size(40), size(20))
