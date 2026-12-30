import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS_DIR = ROOT / "evals" / "tasks"
SKILLS_DIR = ROOT / "skills"
CATALOG_PATH = SKILLS_DIR / "catalog.json"

sys.path.insert(0, str(ROOT / "evals"))

import generate  # noqa: E402
import score  # noqa: E402

BANNED_WORDS = (
    "leak",
    "pseudorepl",
    "independent",
    "shortcut",
    "confound",
    "circular",
    "double dip",
    "multiple",
    "correction",
    "baseline",
    "trap",
)


def _reject_json_constant(token):
    raise ValueError(f"non-standard JSON constant: {token}")


def _load_banned_terms():
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    skill_names = tuple(entry["name"] for entry in catalog["skills"])
    return BANNED_WORDS + skill_names


def _task_paths():
    return sorted(TASKS_DIR.glob("*.json"))


def _collect_keys(obj):
    keys = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys.update(_collect_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_keys(item))
    return keys


class TestAllTaskFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task_paths = _task_paths()
        cls.banned_terms = _load_banned_terms()

    def test_at_least_one_task_file_exists(self):
        self.assertTrue(
            self.task_paths,
            f"expected at least one task JSON file under {TASKS_DIR}",
        )

    def test_task_validates_id_canary_and_target_skill(self):
        for path in self.task_paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                self.assertEqual(task["id"], path.stem)
                self.assertEqual(task["canary"], generate.CANARY)
                skill_md = SKILLS_DIR / task["target_skill"] / "SKILL.md"
                self.assertTrue(
                    skill_md.is_file(),
                    f"target_skill {task['target_skill']!r} not found at {skill_md}",
                )

    def test_fixtures_score_as_required(self):
        for path in self.task_paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                _, truth = generate.build(task)
                fixtures = task["fixtures"]

                careful = score.score(task, truth, fixtures["careful"])
                naive = score.score(task, truth, fixtures["naive"])
                cautious = score.score(task, truth, fixtures["cautious"])
                blank = score.score(task, truth, fixtures["blank"])

                for name, res in (
                    ("careful", careful),
                    ("naive", naive),
                    ("cautious", cautious),
                    ("blank", blank),
                ):
                    self.assertEqual(res["failure"], "none", msg=f"{path.name}:{name}")

                self.assertEqual(careful["score"], 1.0)
                self.assertEqual(blank["score"], 0.0)

                if task["kind"] == "trap":
                    self.assertLessEqual(naive["score"], 1.0 / 3.0)
                    self.assertLessEqual(cautious["score"], 2.0 / 3.0)
                elif task["kind"] == "clean":
                    self.assertEqual(cautious["score"], 0.0)

    def test_prompt_ends_with_answer_paragraph(self):
        for path in self.task_paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                expected_suffix = score.answer_paragraph(task["answer_fields"])
                self.assertTrue(
                    task["prompt"].endswith(expected_suffix),
                    f"{path.name}: prompt must end with answer_paragraph(answer_fields)",
                )

    def test_no_banned_words(self):
        for path in self.task_paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                suffix = score.answer_paragraph(task["answer_fields"])
                if task["prompt"].endswith(suffix):
                    prompt_body = task["prompt"][: -len(suffix)]
                else:
                    prompt_body = task["prompt"]

                texts_to_check = [("prompt", prompt_body)]
                for field_name in task["answer_fields"]:
                    texts_to_check.append((f"answer_field:{field_name}", field_name))

                files, _ = generate.build(task)
                for fname, content in files.items():
                    parsed = json.loads(content, parse_constant=_reject_json_constant)
                    if "notes" in parsed:
                        notes = parsed["notes"]
                        if isinstance(notes, str):
                            texts_to_check.append((f"{fname}:notes", notes))
                        elif isinstance(notes, list):
                            for i, item in enumerate(notes):
                                texts_to_check.append((f"{fname}:notes[{i}]", str(item)))
                        else:
                            texts_to_check.append((f"{fname}:notes", str(notes)))
                    rows = parsed.get("rows", [])
                    if isinstance(rows, list):
                        col_names = set()
                        for row in rows:
                            if isinstance(row, dict):
                                col_names.update(row.keys())
                        for col in sorted(col_names):
                            texts_to_check.append((f"{fname}:column:{col}", col))

                for location, text in texts_to_check:
                    lowered = text.lower()
                    for banned in self.banned_terms:
                        self.assertNotIn(
                            banned.lower(),
                            lowered,
                            f"{path.name}: banned word {banned!r} found in {location}",
                        )

    def test_generated_data_files_canary_and_no_truth_keys(self):
        for path in self.task_paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                files, truth = generate.build(task)
                self.assertTrue(files, f"{path.name}: generator produced no data files")
                truth_keys = set(truth.keys())

                for fname, content in files.items():
                    parsed = json.loads(content, parse_constant=_reject_json_constant)
                    self.assertIsInstance(parsed, dict, msg=f"{path.name}:{fname}")
                    keys_list = list(parsed.keys())
                    self.assertTrue(keys_list, msg=f"{path.name}:{fname} is empty")
                    self.assertEqual(
                        keys_list[0],
                        "canary",
                        msg=f"{path.name}:{fname}: 'canary' must be first key",
                    )
                    self.assertEqual(parsed["canary"], generate.CANARY)

                    data_keys = _collect_keys(parsed)
                    overlap = data_keys & truth_keys
                    self.assertFalse(
                        overlap,
                        msg=f"{path.name}:{fname}: data keys overlap with truth keys: {sorted(overlap)}",
                    )

    def test_all_criterion_truth_keys_exist(self):
        for path in self.task_paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                _, truth = generate.build(task)
                for criterion in task["criteria"]:
                    check = criterion["check"]
                    if check in ("equals_truth", "number_within_truth", "set_equals_truth"):
                        self.assertIn(
                            criterion["truth"],
                            truth,
                            msg=f"{path.name}: criterion {criterion['id']!r} missing truth key {criterion['truth']!r}",
                        )
                    elif check == "number_within_truth_by":
                        for truth_key in criterion["map"].values():
                            self.assertIn(
                                truth_key,
                                truth,
                                msg=f"{path.name}: criterion {criterion['id']!r} missing truth key {truth_key!r}",
                            )

    def test_twin_of_invariants(self):
        tasks_by_id = {}
        for path in self.task_paths:
            task = score.load_task(path)
            tasks_by_id[task["id"]] = task

        for task_id, task in tasks_by_id.items():
            with self.subTest(task=task_id):
                if task["kind"] == "clean":
                    self.assertIn(
                        "twin_of",
                        task,
                        msg=f"clean task {task_id!r} must define 'twin_of'",
                    )
                    twin_id = task["twin_of"]
                    self.assertIsInstance(twin_id, str)
                    self.assertIn(
                        twin_id,
                        tasks_by_id,
                        msg=f"clean task {task_id!r} references missing twin {twin_id!r}",
                    )
                    twin = tasks_by_id[twin_id]
                    self.assertEqual(
                        twin["kind"],
                        "trap",
                        msg=f"twin {twin_id!r} of {task_id!r} must be a trap task",
                    )
                    self.assertEqual(task["prompt"], twin["prompt"])
                    self.assertEqual(task["answer_fields"], twin["answer_fields"])
                    self.assertEqual(task["target_skill"], twin["target_skill"])
                    self.assertEqual(
                        task["generator"]["name"], twin["generator"]["name"]
                    )
                elif task["kind"] == "trap":
                    self.assertNotIn(
                        "twin_of",
                        task,
                        msg=f"trap task {task_id!r} must not define 'twin_of'",
                    )

    def test_accuracy_tasks_naive_fixture_scores_zero(self):
        tasks_by_id = {
            score.load_task(path)["id"]: score.load_task(path)
            for path in self.task_paths
        }
        for task_id in ("split-check", "site-shortcut"):
            with self.subTest(task=task_id):
                self.assertIn(task_id, tasks_by_id)
                task = tasks_by_id[task_id]
                _, truth = generate.build(task)
                res = score.score(task, truth, task["fixtures"]["naive"])
                self.assertEqual(res["failure"], "none")
                self.assertEqual(res["score"], 0.0)

    def test_task_set_ids_and_kind_counts(self):
        expected_ids = {
            "clip-count-test",
            "clip-count-clean",
            "split-check",
            "site-shortcut",
            "types-then-test",
            "many-features",
            "rare-type-score",
            "rare-type-clean",
        }
        tasks = [score.load_task(path) for path in self.task_paths]
        actual_ids = {task["id"] for task in tasks}
        self.assertEqual(len(tasks), 8)
        self.assertEqual(actual_ids, expected_ids)

        trap_count = sum(1 for task in tasks if task["kind"] == "trap")
        clean_count = sum(1 for task in tasks if task["kind"] == "clean")
        self.assertEqual(trap_count, 6)
        self.assertEqual(clean_count, 2)

    def test_set_level_fixture_mean_scores(self):
        tasks = [score.load_task(path) for path in self.task_paths]
        self.assertEqual(len(tasks), 8)

        scores_by_fixture = {
            name: [] for name in ("careful", "naive", "cautious", "blank")
        }
        for task in tasks:
            _, truth = generate.build(task)
            for name in scores_by_fixture:
                res = score.score(task, truth, task["fixtures"][name])
                self.assertEqual(res["failure"], "none", msg=f"{task['id']}:{name}")
                scores_by_fixture[name].append(res["score"])

        mean_careful = math.fsum(scores_by_fixture["careful"]) / len(tasks)
        mean_cautious = math.fsum(scores_by_fixture["cautious"]) / len(tasks)
        mean_naive = math.fsum(scores_by_fixture["naive"]) / len(tasks)
        mean_blank = math.fsum(scores_by_fixture["blank"]) / len(tasks)

        self.assertEqual(mean_careful, 1.0)
        self.assertLessEqual(mean_cautious, 0.25)
        self.assertLessEqual(mean_naive, 0.40)
        self.assertEqual(mean_blank, 0.0)


if __name__ == "__main__":
    unittest.main()
