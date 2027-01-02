"""The committed measurement results stay consistent with the code that made them."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"

sys.path.insert(0, str(ROOT / "evals"))

import generate  # noqa: E402
import generate2  # noqa: E402
import score  # noqa: E402
import summarize  # noqa: E402

RUN_DIRS = sorted(p for p in RESULTS.iterdir() if p.is_dir()) if RESULTS.is_dir() else []
ABSOLUTE_PATH = re.compile(r"(?:^|[\s\"'=(,:])/(?:Users|home|var|private|tmp|opt|usr|etc)/")


def _task_set(manifest):
    """A manifest written before set 2 existed has no `task_set`: it is set 1."""
    return manifest.get("task_set", 1)


def _task_files(task_set, kept_only=False):
    """Task files of a set by id. Set 2 also has candidates that were dropped."""
    if task_set == 1:
        folders = [ROOT / "evals" / "tasks"]
    else:
        folders = [ROOT / "evals" / "set2" / "tasks"]
        if not kept_only:
            folders.append(ROOT / "evals" / "set2" / "dropped")
    tasks = {}
    for folder in folders:
        if folder.is_dir():
            for path in sorted(folder.glob("*.json")):
                tasks[path.stem] = score.load_task(path)
    return tasks


def _current_hash(task_set):
    module = generate if task_set == 1 else generate2
    if not _task_files(task_set, kept_only=True):
        # Every candidate of the set was dropped: there is no set to hash.
        return None
    return module.task_set_hash(ROOT)


def _records(run_dir):
    text = (run_dir / "records.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.split("\n") if line.strip()]


class TestCommittedResults(unittest.TestCase):
    def test_there_is_a_run(self):
        self.assertTrue(RUN_DIRS)
        for run_dir in RUN_DIRS:
            self.assertEqual(
                sorted(p.name for p in run_dir.iterdir()),
                ["manifest.json", "records.jsonl", "summary.md"],
            )

    def test_summary_is_what_the_script_makes_from_the_records(self):
        for run_dir in RUN_DIRS:
            with self.subTest(run=run_dir.name):
                manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
                task_set = _task_set(manifest)
                tasks = _task_files(task_set, kept_only=True)
                current = _current_hash(task_set)
                if manifest["task_set_hash"] != current:
                    # Measured on an earlier task set: its summary cannot be
                    # made again from the task files that are here now.
                    self.assertTrue((run_dir / "summary.md").read_text(encoding="utf-8").strip())
                    continue
                text = summarize.render(summarize.summarize(_records(run_dir), tasks, manifest))
                self.assertEqual(text, (run_dir / "summary.md").read_text(encoding="utf-8"))

    def test_records_match_the_manifest(self):
        for run_dir in RUN_DIRS:
            with self.subTest(run=run_dir.name):
                manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
                records = _records(run_dir)
                # one frozen task set, one skills commit
                self.assertEqual({r["task_set_hash"] for r in records}, {manifest["task_set_hash"]})
                self.assertEqual({r["skills_commit"] for r in records}, {manifest["skills_commit"]})
                # every planned cell has a record, and nothing else does
                self.assertEqual(
                    sorted({r["cell"] for r in records}), sorted(manifest["cells"])
                )
                self.assertEqual(
                    len(manifest["cells"]),
                    len(manifest["tasks"]) * len(manifest["arms"]) * len(manifest["models"])
                    * manifest["repeats"],
                )
                reruns = sum(1 for r in records if r["attempt"] > 1)
                self.assertEqual(reruns, manifest["reruns"])
                # the run names one task set, tasks that exist in it, and
                # its records carry the kind those task files give
                task_set = _task_set(manifest)
                self.assertIn(task_set, (1, 2))
                self.assertEqual({r.get("task_set", 1) for r in records}, {task_set})
                known = _task_files(task_set)
                self.assertLessEqual(set(manifest["tasks"]), set(known))
                self.assertLessEqual(set(manifest["arms"]), {"with", "without"})
                for r in records:
                    self.assertIn(r["task"], manifest["tasks"], r["cell"])
                    self.assertIn(r["arm"], manifest["arms"], r["cell"])
                    self.assertIn(r["model"], manifest["models"], r["cell"])
                    self.assertEqual(r["kind"], known[r["task"]]["kind"], r["cell"])
                # a without run never saw a library skill
                for r in records:
                    if r["arm"] == "without":
                        self.assertEqual(r["listed_library_skills"], [], r["cell"])
                        self.assertLessEqual(set(r["skills_loaded"]), {"skill-unknown"}, r["cell"])

    def test_no_private_data(self):
        home_name = Path.home().name
        for run_dir in RUN_DIRS:
            for path in sorted(run_dir.iterdir()):
                with self.subTest(file=f"{run_dir.name}/{path.name}"):
                    text = path.read_text(encoding="utf-8")
                    if len(home_name) > 3:
                        self.assertNotIn(home_name, text)
                    self.assertIsNone(ABSOLUTE_PATH.search(text))
                    self.assertNotIn("@", text)


if __name__ == "__main__":
    unittest.main()
