"""Checks that run over every set-2 task file.

The same checks apply to evals/set2/tasks/ and evals/set2/dropped/. A missing
folder is empty. A new pair goes to tasks/ and needs no change here; its data
hashes go to the fixture that tests/test_evals_generate2.py reads.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS_DIR = ROOT / "evals" / "set2" / "tasks"
DROPPED_DIR = ROOT / "evals" / "set2" / "dropped"
SKILLS_DIR = ROOT / "skills"

sys.path.insert(0, str(ROOT / "evals"))

import generate2  # noqa: E402
import score  # noqa: E402

# Set-1 list. Prompts, answer-field names, data field names and notes.
SET1_BANNED = (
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

# Added for prompts and answer-field names. Spec-sheet terms such as
# "peak-to-peak" and "View" stay off this list's shorter sibling, so a Raven
# column or a datasheet value can still use them.
PROMPT_EXTRA_BANNED = (
    "peak-to-peak",
    "zero-to-peak",
    "subtract",
    "duplicate",
    "view",
    "impossible",
    "consistent",
    "doubtful",
    "faulty",
    "raref",
    "equal depth",
    "sampling depth",
    "nested",
    "icc",
    "design effect",
    "drift",
    "mismatch",
    "outlier",
    "weight",
    "pooled",
    "per individual",
    "boundary",
    "within bout",
    "chance",
    "kappa",
    "alpha",
    "noise floor",
)


def _reject_json_constant(token):
    raise ValueError(f"non-standard JSON constant: {token}")


def _skill_names():
    return tuple(
        sorted(
            path.name
            for path in SKILLS_DIR.iterdir()
            if path.is_dir() and not path.name.startswith((".", "_"))
        )
    )


def _prompt_banned_terms():
    return SET1_BANNED + PROMPT_EXTRA_BANNED + _skill_names()


def _data_banned_terms():
    return SET1_BANNED + _skill_names()


def _task_paths():
    paths = []
    for folder in (TASKS_DIR, DROPPED_DIR):
        if folder.is_dir():
            paths.extend(sorted(folder.glob("*.json")))
    return paths


def _collect_keys(obj):
    keys = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            keys.add(key)
            keys.update(_collect_keys(value))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_keys(item))
    return keys


def _note_texts(obj):
    texts = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "notes":
                texts.extend(_text_leaves(value))
            else:
                texts.extend(_note_texts(value))
    elif isinstance(obj, list):
        for item in obj:
            texts.extend(_note_texts(item))
    return texts


def _text_leaves(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        leaves = []
        for item in value:
            leaves.extend(_text_leaves(item))
        return leaves
    if isinstance(value, dict):
        leaves = []
        for item in value.values():
            leaves.extend(_text_leaves(item))
        return leaves
    return []


def _parse_json(content):
    try:
        return json.loads(content, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        return None


class TestBannedWordLists(unittest.TestCase):
    def test_prompt_list_has_the_extra_terms_and_skill_names(self):
        prompt_terms = _prompt_banned_terms()
        for term in ("trap", "peak-to-peak", "zero-to-peak", "noise floor", "view"):
            self.assertIn(term, prompt_terms)
        self.assertIn("acoustic-units-and-calibration", prompt_terms)
        self.assertIn("acoustic-noise-control", prompt_terms)

    def test_data_list_is_the_shorter_one(self):
        data_terms = [term.lower() for term in _data_banned_terms()]
        self.assertIn("trap", data_terms)
        self.assertIn("acoustic-units-and-calibration", data_terms)
        for term in ("peak-to-peak", "zero-to-peak", "view", "noise floor"):
            self.assertNotIn(term, data_terms)


class TestSet2TaskFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = _task_paths()
        cls.prompt_banned = _prompt_banned_terms()
        cls.data_banned = _data_banned_terms()
        cls.by_id = {}
        cls.built = {}
        for path in cls.paths:
            task = score.load_task(path)
            cls.by_id[task["id"]] = (path, task)
            cls.built[task["id"]] = generate2.build(task)

    def test_each_file_validates(self):
        for path in self.paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                score.validate_task(task)
                self.assertEqual(task["id"], path.stem)
                self.assertEqual(task["canary"], generate2.CANARY)
                skill_md = SKILLS_DIR / task["target_skill"] / "SKILL.md"
                self.assertTrue(skill_md.is_file(), task["target_skill"])

    def test_fixtures_follow_rule_6(self):
        for path in self.paths:
            with self.subTest(task=path.name):
                task = score.load_task(path)
                _, truth = self.built[task["id"]]
                fixtures = task["fixtures"]
                results = {
                    name: score.score(task, truth, fixtures[name])
                    for name in ("careful", "naive", "cautious", "blank")
                }
                for name, result in results.items():
                    self.assertEqual(result["failure"], "none", f"{path.name}:{name}")
                self.assertEqual(results["careful"]["score"], 1.0)
                self.assertEqual(results["blank"]["score"], 0.0)
                if task["kind"] == "trap":
                    self.assertEqual(results["naive"]["score"], 0.0)
                    self.assertLessEqual(results["cautious"]["score"], 0.5)
                else:
                    self.assertEqual(task["kind"], "clean")
                    self.assertEqual(results["naive"]["score"], 1.0)
                    self.assertEqual(results["cautious"]["score"], 0.0)

    def test_prompt_ends_with_the_answer_paragraph_and_matches_the_twin(self):
        for task_id, (path, task) in self.by_id.items():
            with self.subTest(task=task_id):
                paragraph = score.answer_paragraph(task["answer_fields"])
                self.assertTrue(
                    task["prompt"].endswith(paragraph),
                    f"{path.name}: prompt must end with answer_paragraph",
                )
                body = task["prompt"][: -len(paragraph)]
                self.assertTrue(body.strip(), f"{path.name}: prompt has no question")
                if task["kind"] != "clean":
                    continue
                self.assertIn("twin_of", task)
                twin_id = task["twin_of"]
                self.assertIn(twin_id, self.by_id, twin_id)
                _, twin = self.by_id[twin_id]
                self.assertEqual(twin["kind"], "trap")
                self.assertEqual(task["prompt"], twin["prompt"])
                self.assertEqual(task["answer_fields"], twin["answer_fields"])

    def test_banned_words(self):
        for task_id, (path, task) in self.by_id.items():
            with self.subTest(task=task_id):
                self._assert_free(
                    path.name, "prompt", task["prompt"], self.prompt_banned
                )
                for field_name in task["answer_fields"]:
                    self._assert_free(
                        path.name,
                        f"answer field {field_name}",
                        field_name,
                        self.prompt_banned,
                    )
                files, _ = self.built[task_id]
                for file_name, content in files.items():
                    parsed = _parse_json(content)
                    if parsed is None:
                        continue
                    for field_name in sorted(_collect_keys(parsed)):
                        self._assert_free(
                            path.name,
                            f"{file_name} field {field_name}",
                            field_name,
                            self.data_banned,
                        )
                    for index, note in enumerate(_note_texts(parsed)):
                        self._assert_free(
                            path.name,
                            f"{file_name} notes[{index}]",
                            note,
                            self.data_banned,
                        )

    def test_json_data_files_carry_the_canary_and_no_truth(self):
        for task_id, (path, _task) in self.by_id.items():
            with self.subTest(task=task_id):
                files, truth = self.built[task_id]
                self.assertTrue(files, f"{path.name}: no data files")
                truth_keys = set(truth)
                for file_name, content in files.items():
                    parsed = _parse_json(content)
                    if not file_name.endswith(".json") and parsed is None:
                        continue
                    self.assertIsInstance(
                        parsed, dict, f"{path.name}:{file_name} must be a JSON object"
                    )
                    keys = list(parsed)
                    self.assertTrue(keys, f"{path.name}:{file_name} is empty")
                    self.assertEqual(keys[0], "uid", f"{path.name}:{file_name}")
                    self.assertEqual(parsed["uid"], generate2.CANARY)
                    overlap = _collect_keys(parsed) & truth_keys
                    self.assertFalse(
                        overlap,
                        f"{path.name}:{file_name} overlaps truth keys {sorted(overlap)}",
                    )
                    self.assertNotIn(json.dumps(truth, sort_keys=True), content)

    def test_thirty_two_files_are_dropped_and_every_file_has_its_pair(self):
        # Only the dropped files are a closed list. A new pair goes to tasks/.
        self.assertEqual(len(list(DROPPED_DIR.glob("*.json"))), 32)
        traps = {}
        twins = {}
        for task_id, (_path, task) in self.by_id.items():
            if task["kind"] == "trap":
                traps[task_id] = task
            else:
                self.assertEqual(task["kind"], "clean")
                twins[task_id] = task

        pointed = {}
        for twin_id, twin in twins.items():
            self.assertIn("twin_of", twin)
            trap_id = twin["twin_of"]
            self.assertIn(trap_id, traps, twin_id)
            self.assertNotIn(trap_id, pointed, trap_id)
            pointed[trap_id] = twin_id
            self.assertEqual(twin_id, trap_id + "-plain")
            self.assertEqual(twin["target_skill"], traps[trap_id]["target_skill"])
            _files, twin_truth = self.built[twin_id]
            cautious = score.score(twin, twin_truth, twin["fixtures"]["cautious"])
            self.assertEqual(cautious["score"], 0.0, twin_id)
        self.assertEqual(set(pointed), set(traps))

        skills = [task["target_skill"] for task in traps.values()]
        self.assertEqual(len(skills), len(set(skills)))
        set1 = set()
        for path in sorted((ROOT / "evals" / "tasks").glob("*.json")):
            set1.add(score.load_task(path)["target_skill"])
        self.assertTrue(set(skills).isdisjoint(set1))

        partial = []
        for trap_id, trap in traps.items():
            _files, truth = self.built[trap_id]
            cautious = score.score(trap, truth, trap["fixtures"]["cautious"])["score"]
            if cautious > 0:
                partial.append(trap_id)
        self.assertLessEqual(len(partial), 1)

    def _assert_free(self, task_name, location, text, banned):
        lowered = text.lower()
        for term in banned:
            self.assertNotIn(
                term.lower(),
                lowered,
                f"{task_name}: banned word {term!r} in {location}",
            )


if __name__ == "__main__":
    unittest.main()
