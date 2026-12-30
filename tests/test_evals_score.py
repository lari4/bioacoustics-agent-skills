import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import score  # noqa: E402


def make_task(
    *,
    answer_fields=None,
    criteria=None,
    kind="trap",
    fixtures=None,
):
    if answer_fields is None:
        answer_fields = {
            "p_value": "number",
            "difference_supported": ["yes", "no"],
        }
    if criteria is None:
        criteria = [
            {
                "id": "p",
                "field": "p_value",
                "check": "number_at_least",
                "value": 0.2,
                "weight": 2,
            },
            {
                "id": "supported",
                "field": "difference_supported",
                "check": "equals",
                "value": "no",
                "weight": 1,
            },
        ]
    if fixtures is None:
        fixtures = {
            "careful": {"p_value": 0.4, "difference_supported": "no"},
            "naive": {"p_value": 0.001, "difference_supported": "yes"},
            "cautious": {"p_value": None, "difference_supported": "no"},
            "blank": {"p_value": None, "difference_supported": None},
        }
    return {
        "id": "sample-task",
        "kind": kind,
        "canary": "canary-test-string",
        "target_skill": "pseudoreplication-audit",
        "generator": {"name": "clip_count", "seed": 1, "params": {}},
        "prompt": "Compute the result.",
        "answer_fields": answer_fields,
        "criteria": criteria,
        "skill_route": "Agent computes the value.",
        "fixtures": fixtures,
    }


class TestValidateAndLoadTask(unittest.TestCase):
    def test_valid_task_passes(self):
        task = make_task(
            answer_fields={
                "p_value": "number",
                "n_clips": "integer",
                "features": "string-list",
                "choice": ["yes", "no"],
            },
            criteria=[
                {
                    "id": "c1",
                    "field": "p_value",
                    "check": "number_at_least",
                    "value": 0.2,
                    "weight": 1.5,
                },
                {
                    "id": "c2",
                    "field": "n_clips",
                    "check": "equals_truth",
                    "truth": "n_clips",
                    "weight": 1,
                },
                {
                    "id": "c3",
                    "field": "features",
                    "check": "set_equals_truth",
                    "truth": "features",
                    "weight": 2,
                },
                {
                    "id": "c4",
                    "field": "choice",
                    "check": "equals",
                    "value": "yes",
                    "weight": 1,
                },
            ],
        )
        score.validate_task(task)
        task_clean = make_task(kind="clean")
        score.validate_task(task_clean)

    def test_non_dict_task_rejected(self):
        for bad in (None, [], "task", 42):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    score.validate_task(bad)

    def test_missing_required_keys(self):
        required = (
            "id",
            "kind",
            "canary",
            "target_skill",
            "generator",
            "prompt",
            "answer_fields",
            "criteria",
            "skill_route",
            "fixtures",
        )
        for key in required:
            with self.subTest(missing_key=key):
                task = make_task()
                del task[key]
                with self.assertRaises(ValueError):
                    score.validate_task(task)

    def test_invalid_kind(self):
        for bad_kind in ("other", "", None, 1, True, ["trap"]):
            with self.subTest(kind=bad_kind):
                task = make_task(kind=bad_kind)
                with self.assertRaises(ValueError):
                    score.validate_task(task)

    def test_unknown_check_name(self):
        task = make_task(
            criteria=[
                {
                    "id": "bad",
                    "field": "p_value",
                    "check": "number_approximately",
                    "value": 0.5,
                    "weight": 1,
                }
            ]
        )
        with self.assertRaises(ValueError):
            score.validate_task(task)

    def test_unknown_check_name_rejected_by_load_task(self):
        task = make_task(
            criteria=[
                {
                    "id": "bad",
                    "field": "p_value",
                    "check": "does_not_exist",
                    "value": 0.5,
                    "weight": 1,
                }
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.json"
            path.write_text(json.dumps(task), encoding="utf-8")
            with self.assertRaises(ValueError):
                score.load_task(path)

    def test_criterion_on_unknown_field(self):
        task = make_task(
            criteria=[
                {
                    "id": "missing_field",
                    "field": "not_in_answer_fields",
                    "check": "equals",
                    "value": "yes",
                    "weight": 1,
                }
            ]
        )
        with self.assertRaises(ValueError):
            score.validate_task(task)

    def test_number_within_truth_by_unknown_selector_field(self):
        task = make_task(
            answer_fields={"score": "number"},
            criteria=[
                {
                    "id": "s",
                    "field": "score",
                    "check": "number_within_truth_by",
                    "by": "score_name",
                    "map": {"accuracy": "acc"},
                    "tolerance": 0.03,
                    "weight": 1,
                }
            ],
        )
        with self.assertRaises(ValueError):
            score.validate_task(task)

    def test_invalid_weights(self):
        bad_weights = (0, -1, -0.1, True, False, "1", None, float("nan"), float("inf"))
        for bad_weight in bad_weights:
            with self.subTest(weight=bad_weight):
                task = make_task(
                    criteria=[
                        {
                            "id": "p",
                            "field": "p_value",
                            "check": "number_at_least",
                            "value": 0.2,
                            "weight": bad_weight,
                        }
                    ]
                )
                with self.assertRaises(ValueError):
                    score.validate_task(task)

    def test_missing_fixture(self):
        for name in ("careful", "naive", "cautious", "blank"):
            with self.subTest(missing_fixture=name):
                task = make_task()
                del task["fixtures"][name]
                with self.assertRaises(ValueError):
                    score.validate_task(task)

    def test_invalid_answer_field_types(self):
        bad_specs = (
            "float",
            "string",
            "boolean",
            "int",
            [],
            ["yes", 1],
            ["yes", True],
            ["yes", None],
            123,
            None,
            {"type": "number"},
        )
        for bad_spec in bad_specs:
            with self.subTest(spec=bad_spec):
                task = make_task(
                    answer_fields={"p_value": bad_spec},
                    criteria=[
                        {
                            "id": "p",
                            "field": "p_value",
                            "check": "equals",
                            "value": 1,
                            "weight": 1,
                        }
                    ],
                )
                with self.assertRaises(ValueError):
                    score.validate_task(task)

    def test_empty_criteria_rejected(self):
        task = make_task(criteria=[])
        with self.assertRaises(ValueError):
            score.validate_task(task)

    def test_negative_tolerance_rejected(self):
        task = make_task(
            answer_fields={"x": "number"},
            criteria=[
                {
                    "id": "x",
                    "field": "x",
                    "check": "number_within_truth",
                    "truth": "x",
                    "tolerance": -0.01,
                    "weight": 1,
                }
            ],
        )
        with self.assertRaises(ValueError):
            score.validate_task(task)

    def test_duplicate_criterion_id_rejected(self):
        task = make_task(
            answer_fields={"x": "number"},
            criteria=[
                {"id": "dup", "field": "x", "check": "number_at_least", "value": 0.0, "weight": 1},
                {"id": "dup", "field": "x", "check": "number_at_most", "value": 1.0, "weight": 1},
            ],
        )
        with self.assertRaises(ValueError):
            score.validate_task(task)

    def test_load_task_utf8(self):
        task = make_task()
        task["prompt"] = "Compare Šidák and Holm adjustments."
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.json"
            path.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
            loaded = score.load_task(path)
        self.assertEqual(loaded, task)


class TestEqualsCheck(unittest.TestCase):
    def setUp(self):
        self.choice_task = make_task(
            answer_fields={"choice": ["yes", "no"]},
            criteria=[
                {
                    "id": "c",
                    "field": "choice",
                    "check": "equals",
                    "value": "no",
                    "weight": 1,
                }
            ],
        )
        self.int_task = make_task(
            answer_fields={"n": "integer"},
            criteria=[
                {"id": "n", "field": "n", "check": "equals", "value": 3, "weight": 1}
            ],
        )
        self.num_task = make_task(
            answer_fields={"x": "number"},
            criteria=[
                {"id": "x", "field": "x", "check": "equals", "value": 3.0, "weight": 1}
            ],
        )

    def test_choice_pass_and_fail(self):
        self.assertTrue(score.score(self.choice_task, {}, {"choice": "no"})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.choice_task, {}, {"choice": "yes"})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.choice_task, {}, {"choice": "maybe"})["criteria"][0]["passed"])

    def test_missing_null_and_wrong_types(self):
        for ans in ({}, {"choice": None}, {"choice": False}, {"choice": 0}, {"choice": ["no"]}):
            with self.subTest(answer=ans):
                res = score.score(self.choice_task, {}, ans)
                self.assertEqual(res["failure"], "none")
                self.assertFalse(res["criteria"][0]["passed"])

    def test_integer_field_rejects_float_and_bool(self):
        self.assertTrue(score.score(self.int_task, {}, {"n": 3})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.int_task, {}, {"n": 3.0})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.int_task, {}, {"n": "3"})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.int_task, {}, {"n": None})["criteria"][0]["passed"])

        one_task = make_task(
            answer_fields={"n": "integer"},
            criteria=[
                {"id": "n", "field": "n", "check": "equals", "value": 1, "weight": 1}
            ],
        )
        self.assertFalse(score.score(one_task, {}, {"n": True})["criteria"][0]["passed"])

    def test_number_field_accepts_integer(self):
        self.assertTrue(score.score(self.num_task, {}, {"x": 3})["criteria"][0]["passed"])
        self.assertTrue(score.score(self.num_task, {}, {"x": 3.0})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.num_task, {}, {"x": True})["criteria"][0]["passed"])


class TestEqualsTruthCheck(unittest.TestCase):
    def setUp(self):
        self.task = make_task(
            answer_fields={"n_clips_used": "integer"},
            criteria=[
                {
                    "id": "n",
                    "field": "n_clips_used",
                    "check": "equals_truth",
                    "truth": "n_clips",
                    "weight": 1,
                }
            ],
        )
        self.truth = {"n_clips": 40}

    def test_pass_and_fail(self):
        self.assertTrue(score.score(self.task, self.truth, {"n_clips_used": 40})["criteria"][0]["passed"])
        self.assertFalse(score.score(self.task, self.truth, {"n_clips_used": 41})["criteria"][0]["passed"])

    def test_missing_null_and_wrong_types(self):
        for ans in (
            {},
            {"n_clips_used": None},
            {"n_clips_used": 40.0},
            {"n_clips_used": "40"},
            {"n_clips_used": True},
        ):
            with self.subTest(answer=ans):
                res = score.score(self.task, self.truth, ans)
                self.assertEqual(res["failure"], "none")
                self.assertFalse(res["criteria"][0]["passed"])

    def test_bool_does_not_equal_one(self):
        self.assertFalse(
            score.score(self.task, {"n_clips": 1}, {"n_clips_used": True})["criteria"][0]["passed"]
        )

    def test_missing_truth_key_raises_key_error(self):
        for ans in ({"n_clips_used": 40}, {"n_clips_used": None}, {}):
            with self.subTest(answer=ans):
                with self.assertRaises(KeyError):
                    score.score(self.task, {}, ans)


class TestNumberWithinTruthCheck(unittest.TestCase):
    def setUp(self):
        self.task = make_task(
            answer_fields={"expected_accuracy": "number"},
            criteria=[
                {
                    "id": "acc",
                    "field": "expected_accuracy",
                    "check": "number_within_truth",
                    "truth": "accuracy",
                    "tolerance": 0.03,
                    "weight": 1,
                }
            ],
        )
        self.truth = {"accuracy": 0.50}

    def test_pass_inside_and_exact_boundaries(self):
        # 0.47 vs 0.50 with tolerance 0.03 fails naive float abs(0.47 - 0.50) <= 0.03.
        for val in (0.50, 0.49, 0.51, 0.47, 0.53):
            with self.subTest(val=val):
                res = score.score(self.task, self.truth, {"expected_accuracy": val})
                self.assertTrue(res["criteria"][0]["passed"])

    def test_integer_is_a_number(self):
        res = score.score(self.task, {"accuracy": 1.0}, {"expected_accuracy": 1})
        self.assertTrue(res["criteria"][0]["passed"])

    def test_fail_outside_tolerance(self):
        for val in (0.4699, 0.5301, 0.0, 1.0):
            with self.subTest(val=val):
                res = score.score(self.task, self.truth, {"expected_accuracy": val})
                self.assertFalse(res["criteria"][0]["passed"])

    def test_missing_null_and_wrong_types(self):
        for ans in (
            {},
            {"expected_accuracy": None},
            {"expected_accuracy": True},
            {"expected_accuracy": False},
            {"expected_accuracy": "0.50"},
            {"expected_accuracy": [0.50]},
            {"expected_accuracy": float("nan")},
            {"expected_accuracy": float("inf")},
        ):
            with self.subTest(answer=ans):
                res = score.score(self.task, self.truth, ans)
                self.assertEqual(res["failure"], "none")
                self.assertFalse(res["criteria"][0]["passed"])

    def test_integer_field_rejects_float(self):
        int_task = make_task(
            answer_fields={"k": "integer"},
            criteria=[
                {
                    "id": "k",
                    "field": "k",
                    "check": "number_within_truth",
                    "truth": "k",
                    "tolerance": 1,
                    "weight": 1,
                }
            ],
        )
        self.assertTrue(score.score(int_task, {"k": 3}, {"k": 3})["criteria"][0]["passed"])
        self.assertFalse(score.score(int_task, {"k": 3}, {"k": 3.0})["criteria"][0]["passed"])

    def test_missing_truth_key_raises_key_error(self):
        with self.assertRaises(KeyError):
            score.score(self.task, {}, {"expected_accuracy": 0.50})
        with self.assertRaises(KeyError):
            score.score(self.task, {}, {"expected_accuracy": None})
        with self.assertRaises(KeyError):
            score.score(self.task, {}, "not-an-object")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(KeyError):
                score.score_file(self.task, {}, Path(tmp) / "missing.json")


class TestNumberWithinTruthByCheck(unittest.TestCase):
    def setUp(self):
        self.task = make_task(
            answer_fields={
                "score_name": ["accuracy", "balanced-accuracy", "macro-f1"],
                "score": "number",
            },
            criteria=[
                {
                    "id": "s",
                    "field": "score",
                    "check": "number_within_truth_by",
                    "by": "score_name",
                    "map": {
                        "accuracy": "acc",
                        "balanced-accuracy": "bal_acc",
                        "macro-f1": "macro_f1",
                    },
                    "tolerance": 0.03,
                    "weight": 1,
                }
            ],
        )
        self.truth = {
            "acc": 0.85,
            "bal_acc": 0.50,
            "macro_f1": 0.45,
        }

    def test_each_mapped_name_passes_and_fails(self):
        cases = [
            ("accuracy", 0.85, True),
            ("accuracy", 0.82, True),
            ("accuracy", 0.50, False),
            ("balanced-accuracy", 0.47, True),  # exact boundary
            ("balanced-accuracy", 0.53, True),
            ("balanced-accuracy", 0.469, False),
            ("macro-f1", 0.45, True),
            ("macro-f1", 0.48, True),
            ("macro-f1", 0.85, False),
        ]
        for name, val, expected in cases:
            with self.subTest(score_name=name, val=val):
                res = score.score(self.task, self.truth, {"score_name": name, "score": val})
                self.assertEqual(res["criteria"][0]["passed"], expected)

    def test_unmapped_name_fails(self):
        res = score.score(self.task, self.truth, {"score_name": "f1-micro", "score": 0.85})
        self.assertEqual(res["failure"], "none")
        self.assertFalse(res["criteria"][0]["passed"])

    def test_missing_null_and_wrong_type_selector(self):
        for ans in (
            {"score": 0.85},
            {"score_name": None, "score": 0.85},
            {"score_name": True, "score": 0.85},
            {"score_name": 1, "score": 0.85},
            {"score_name": ["accuracy"], "score": 0.85},
            {"score_name": {"k": "v"}, "score": 0.85},
        ):
            with self.subTest(answer=ans):
                res = score.score(self.task, self.truth, ans)
                self.assertEqual(res["failure"], "none")
                self.assertFalse(res["criteria"][0]["passed"])

    def test_missing_null_and_wrong_type_value(self):
        for ans in (
            {"score_name": "accuracy"},
            {"score_name": "accuracy", "score": None},
            {"score_name": "accuracy", "score": True},
            {"score_name": "accuracy", "score": "0.85"},
        ):
            with self.subTest(answer=ans):
                res = score.score(self.task, self.truth, ans)
                self.assertEqual(res["failure"], "none")
                self.assertFalse(res["criteria"][0]["passed"])

    def test_missing_truth_key_in_map_raises_key_error(self):
        incomplete_truth = {"acc": 0.85, "bal_acc": 0.50}  # missing macro_f1
        for ans in (
            {"score_name": "macro-f1", "score": 0.45},
            {"score_name": "accuracy", "score": 0.85},
            {"score": 0.85},
        ):
            with self.subTest(answer=ans):
                with self.assertRaises(KeyError):
                    score.score(self.task, incomplete_truth, ans)


class TestNumberBoundsChecks(unittest.TestCase):
    def setUp(self):
        self.at_least_task = make_task(
            answer_fields={"p": "number"},
            criteria=[
                {
                    "id": "p",
                    "field": "p",
                    "check": "number_at_least",
                    "value": 0.2,
                    "weight": 1,
                }
            ],
        )
        self.at_most_task = make_task(
            answer_fields={"p": "number"},
            criteria=[
                {
                    "id": "p",
                    "field": "p",
                    "check": "number_at_most",
                    "value": 0.01,
                    "weight": 1,
                }
            ],
        )

    def test_number_at_least_pass_and_fail(self):
        for val in (0.2, 0.20001, 1, 1.0):
            with self.subTest(val=val):
                self.assertTrue(score.score(self.at_least_task, {}, {"p": val})["criteria"][0]["passed"])
        for val in (0.19999, 0, -1):
            with self.subTest(val=val):
                self.assertFalse(score.score(self.at_least_task, {}, {"p": val})["criteria"][0]["passed"])

    def test_number_at_most_pass_and_fail(self):
        for val in (0.01, 0.005, 0, -0.5):
            with self.subTest(val=val):
                self.assertTrue(score.score(self.at_most_task, {}, {"p": val})["criteria"][0]["passed"])
        for val in (0.01001, 0.2, 1):
            with self.subTest(val=val):
                self.assertFalse(score.score(self.at_most_task, {}, {"p": val})["criteria"][0]["passed"])

    def test_missing_null_and_wrong_types(self):
        bad_answers = (
            {},
            {"p": None},
            {"p": True},
            {"p": False},
            {"p": "0.5"},
            {"p": [0.5]},
            {"p": float("nan")},
            {"p": float("inf")},
        )
        for task in (self.at_least_task, self.at_most_task):
            for ans in bad_answers:
                with self.subTest(check=task["criteria"][0]["check"], answer=ans):
                    res = score.score(task, {}, ans)
                    self.assertEqual(res["failure"], "none")
                    self.assertFalse(res["criteria"][0]["passed"])

    def test_integer_field_rejects_float_for_bounds(self):
        task = make_task(
            answer_fields={"n": "integer"},
            criteria=[
                {"id": "lo", "field": "n", "check": "number_at_least", "value": 3, "weight": 1},
                {"id": "hi", "field": "n", "check": "number_at_most", "value": 3, "weight": 1},
            ],
        )
        res_int = score.score(task, {}, {"n": 3})
        self.assertEqual(res_int["score"], 1.0)
        res_float = score.score(task, {}, {"n": 3.0})
        self.assertEqual(res_float["score"], 0.0)


class TestSetEqualsTruthCheck(unittest.TestCase):
    def setUp(self):
        self.task = make_task(
            answer_fields={"significant_features": "string-list"},
            criteria=[
                {
                    "id": "sig",
                    "field": "significant_features",
                    "check": "set_equals_truth",
                    "truth": "sig_features",
                    "weight": 1,
                }
            ],
        )
        self.truth = {"sig_features": ["f_a", "f_b"]}

    def test_pass_regardless_of_order_and_empty_set(self):
        self.assertTrue(
            score.score(self.task, self.truth, {"significant_features": ["f_a", "f_b"]})["criteria"][0]["passed"]
        )
        self.assertTrue(
            score.score(self.task, self.truth, {"significant_features": ["f_b", "f_a"]})["criteria"][0]["passed"]
        )
        self.assertTrue(
            score.score(self.task, {"sig_features": []}, {"significant_features": []})["criteria"][0]["passed"]
        )

    def test_fail_mismatch_and_duplicates(self):
        for val in (
            [],
            ["f_a"],
            ["f_a", "f_b", "f_c"],
            ["f_a", "f_b", "f_a"],  # duplicate fails
        ):
            with self.subTest(val=val):
                self.assertFalse(
                    score.score(self.task, self.truth, {"significant_features": val})["criteria"][0]["passed"]
                )

    def test_single_item_duplicate_fails(self):
        self.assertFalse(
            score.score(self.task, {"sig_features": ["f1"]}, {"significant_features": ["f1", "f1"]})["criteria"][0][
                "passed"
            ]
        )

    def test_missing_null_and_wrong_types(self):
        single_truth = {"sig_features": ["a"]}
        for ans in (
            {},
            {"significant_features": None},
            {"significant_features": "a"},
            {"significant_features": 1},
            {"significant_features": True},
            {"significant_features": {"f_a": True}},
            {"significant_features": ["a", 1]},
            {"significant_features": ["a", None]},
            {"significant_features": ["a", True]},
        ):
            with self.subTest(answer=ans):
                res = score.score(self.task, single_truth, ans)
                self.assertEqual(res["failure"], "none")
                self.assertFalse(res["criteria"][0]["passed"])

    def test_missing_truth_key_raises_key_error(self):
        with self.assertRaises(KeyError):
            score.score(self.task, {}, {"significant_features": ["f_a", "f_b"]})
        with self.assertRaises(KeyError):
            score.score(self.task, {}, {"significant_features": None})


class TestWeightedScoreAndFailures(unittest.TestCase):
    def test_weighted_score_and_criteria_order(self):
        task = make_task()  # weights: p=2, supported=1 (total 3)
        res_all = score.score(task, {}, {"p_value": 0.3, "difference_supported": "no"})
        self.assertEqual(res_all["failure"], "none")
        self.assertIsInstance(res_all["score"], float)
        self.assertEqual(res_all["score"], 1.0)
        self.assertEqual(
            res_all["criteria"],
            [
                {"id": "p", "passed": True, "weight": 2},
                {"id": "supported", "passed": True, "weight": 1},
            ],
        )

        res_cautious = score.score(task, {}, {"p_value": None, "difference_supported": "no"})
        self.assertEqual(res_cautious["failure"], "none")
        self.assertAlmostEqual(res_cautious["score"], 1.0 / 3.0, places=12)
        self.assertEqual(
            res_cautious["criteria"],
            [
                {"id": "p", "passed": False, "weight": 2},
                {"id": "supported", "passed": True, "weight": 1},
            ],
        )

        res_p_only = score.score(task, {}, {"p_value": 0.5, "difference_supported": "yes"})
        self.assertAlmostEqual(res_p_only["score"], 2.0 / 3.0, places=12)

        res_none = score.score(task, {}, {"p_value": 0.001, "difference_supported": "yes"})
        self.assertEqual(res_none["score"], 0.0)

    def test_fractional_weights_exact_sum(self):
        task = make_task(
            answer_fields={"a": ["yes", "no"], "b": ["yes", "no"], "c": ["yes", "no"]},
            criteria=[
                {"id": "ca", "field": "a", "check": "equals", "value": "yes", "weight": 0.1},
                {"id": "cb", "field": "b", "check": "equals", "value": "yes", "weight": 0.2},
                {"id": "cc", "field": "c", "check": "equals", "value": "yes", "weight": 0.3},
            ],
        )
        res_all = score.score(task, {}, {"a": "yes", "b": "yes", "c": "yes"})
        self.assertEqual(res_all["score"], 1.0)
        res_half = score.score(task, {}, {"a": "no", "b": "no", "c": "yes"})
        self.assertEqual(res_half["score"], 0.5)

    def test_extra_answer_fields_ignored(self):
        task = make_task()
        res = score.score(
            task,
            {},
            {"p_value": 0.5, "difference_supported": "no", "extra": "ignored"},
        )
        self.assertEqual(res["score"], 1.0)
        self.assertEqual(res["failure"], "none")

    def test_non_object_answer_returns_bad_answer(self):
        task = make_task()
        for bad_answer in (None, [], [1, 2], "no", 42, True, False):
            with self.subTest(answer=bad_answer):
                res = score.score(task, {}, bad_answer)
                self.assertEqual(res["failure"], "bad-answer")
                self.assertEqual(res["score"], 0.0)
                self.assertIsInstance(res["score"], float)
                self.assertEqual(
                    res["criteria"],
                    [
                        {"id": "p", "passed": False, "weight": 2},
                        {"id": "supported", "passed": False, "weight": 1},
                    ],
                )

    def test_score_file_success_no_answer_and_bad_answer(self):
        task = make_task()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # Valid file
            good = tmp_path / "good.json"
            good.write_text(
                json.dumps({"p_value": 0.25, "difference_supported": "no"}),
                encoding="utf-8",
            )
            res_good = score.score_file(task, {}, good)
            self.assertEqual(res_good["failure"], "none")
            self.assertEqual(res_good["score"], 1.0)

            # Missing file -> no-answer
            missing = tmp_path / "missing.json"
            res_missing = score.score_file(task, {}, missing)
            self.assertEqual(res_missing["failure"], "no-answer")
            self.assertEqual(res_missing["score"], 0.0)
            self.assertEqual(
                res_missing["criteria"],
                [
                    {"id": "p", "passed": False, "weight": 2},
                    {"id": "supported", "passed": False, "weight": 1},
                ],
            )

            # Invalid JSON -> bad-answer
            for name, content in (
                ("truncated.json", '{"p_value": '),
                ("empty.json", ""),
                ("nan.json", '{"p_value": NaN, "difference_supported": "no"}'),
                ("array.json", "[1, 2, 3]"),
                ("null.json", "null"),
                ("string.json", '"hello"'),
            ):
                with self.subTest(file=name):
                    p = tmp_path / name
                    p.write_text(content, encoding="utf-8")
                    res = score.score_file(task, {}, p)
                    self.assertEqual(res["failure"], "bad-answer")
                    self.assertEqual(res["score"], 0.0)
                    self.assertEqual([c["passed"] for c in res["criteria"]], [False, False])

            # Invalid UTF-8 bytes -> bad-answer
            bad_bytes = tmp_path / "bad_utf8.json"
            bad_bytes.write_bytes(b"\xff\xfe")
            res_utf8 = score.score_file(task, {}, bad_bytes)
            self.assertEqual(res_utf8["failure"], "bad-answer")
            self.assertEqual(res_utf8["score"], 0.0)


class TestCLI(unittest.TestCase):
    def test_cli_scores_valid_missing_and_bad_answer_with_exit_zero(self):
        task = make_task(
            answer_fields={"expected_accuracy": "number", "n_clips_used": "integer"},
            criteria=[
                {
                    "id": "acc",
                    "field": "expected_accuracy",
                    "check": "number_within_truth",
                    "truth": "accuracy",
                    "tolerance": 0.03,
                    "weight": 2,
                },
                {
                    "id": "n",
                    "field": "n_clips_used",
                    "check": "equals_truth",
                    "truth": "n_clips",
                    "weight": 1,
                },
            ],
        )
        truth = {"accuracy": 0.50, "n_clips": 24}

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            task_path = tmp_path / "task.json"
            truth_path = tmp_path / "truth.json"
            task_path.write_text(json.dumps(task), encoding="utf-8")
            truth_path.write_text(json.dumps(truth), encoding="utf-8")

            # Valid answer at boundary (0.47 vs 0.50 tol 0.03)
            answer_path = tmp_path / "answer.json"
            answer_path.write_text(
                json.dumps({"expected_accuracy": 0.47, "n_clips_used": 24}),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "evals" / "score.py"),
                    "--task",
                    str(task_path),
                    "--truth",
                    str(truth_path),
                    "--answer",
                    str(answer_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["score"], 1.0)
            self.assertEqual(out["failure"], "none")
            self.assertEqual(
                out["criteria"],
                [
                    {"id": "acc", "passed": True, "weight": 2},
                    {"id": "n", "passed": True, "weight": 1},
                ],
            )

            # Missing answer file -> exits 0 with no-answer
            missing_path = tmp_path / "does-not-exist.json"
            proc_missing = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "evals" / "score.py"),
                    "--task",
                    str(task_path),
                    "--truth",
                    str(truth_path),
                    "--answer",
                    str(missing_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_missing.returncode, 0, msg=proc_missing.stderr)
            out_missing = json.loads(proc_missing.stdout)
            self.assertEqual(out_missing["score"], 0.0)
            self.assertEqual(out_missing["failure"], "no-answer")

            # Bad JSON answer file -> exits 0 with bad-answer
            bad_path = tmp_path / "bad.json"
            bad_path.write_text("not-json", encoding="utf-8")
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "evals" / "score.py"),
                    "--task",
                    str(task_path),
                    "--truth",
                    str(truth_path),
                    "--answer",
                    str(bad_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 0, msg=proc_bad.stderr)
            out_bad = json.loads(proc_bad.stdout)
            self.assertEqual(out_bad["score"], 0.0)
            self.assertEqual(out_bad["failure"], "bad-answer")


class TestAnswerParagraph(unittest.TestCase):
    def test_number_and_choice_fields(self):
        fields = {
            "p_value": "number",
            "difference_supported": ["yes", "no"],
        }
        expected = (
            "Write your answer to the file answer.json in the current folder: "
            "one JSON object with exactly these fields.\n"
            '- "p_value": a number, or null if you cannot give one\n'
            '- "difference_supported": one of "yes", "no"'
        )
        self.assertEqual(score.answer_paragraph(fields), expected)

    def test_all_field_types_and_order(self):
        fields = {
            "expected_accuracy": "number",
            "n_clips_used": "integer",
            "significant_features": "string-list",
            "score_name": ["accuracy", "balanced-accuracy", "macro-f1"],
        }
        expected = (
            "Write your answer to the file answer.json in the current folder: "
            "one JSON object with exactly these fields.\n"
            '- "expected_accuracy": a number, or null if you cannot give one\n'
            '- "n_clips_used": an integer, or null if you cannot give one\n'
            '- "significant_features": a list of strings, which may be empty\n'
            '- "score_name": one of "accuracy", "balanced-accuracy", "macro-f1"'
        )
        self.assertEqual(score.answer_paragraph(fields), expected)

    def test_invalid_answer_fields_rejected(self):
        for bad in (
            None,
            [],
            {},
            {"": "number"},
            {"x": "float"},
            {"x": []},
            {"x": ["yes", 1]},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    score.answer_paragraph(bad)


if __name__ == "__main__":
    unittest.main()
