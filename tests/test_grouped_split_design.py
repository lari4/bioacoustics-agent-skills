"""Tests for the grouped-split-design skill.

Expected folds are by hand from the population standard deviations, not from
the helper's stdout. The scaffold is in tests/test_input_checks.py.
"""

import json
import tempfile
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
            "test fold 0 is missing call",
            "train side of fold 0 is missing song",
            "test fold 1 is missing song",
            "train side of fold 1 is missing call",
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
        for value in (1, 21, 2.5, True):
            with self.subTest(n_splits=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, n_splits=value))
        self.assertEqual(analyze(dict(pair, n_splits=2.0))["n_splits"], 2)
        for value in (0, 2**32 - 1, 1.0):
            with self.subTest(seed=value):
                self.assertEqual(analyze(dict(pair, seed=value))["seed"], int(value))
        for value in (-1, 2**32, 1.5, True):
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
