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
import score  # noqa: E402
import summarize  # noqa: E402

RUN_DIRS = sorted(p for p in RESULTS.iterdir() if p.is_dir()) if RESULTS.is_dir() else []
ABSOLUTE_PATH = re.compile(r"(?:^|[\s\"'=(,:])/(?:Users|home|var|private|tmp|opt|usr|etc)/")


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
        tasks = {
            p.stem: score.load_task(p) for p in sorted((ROOT / "evals" / "tasks").glob("*.json"))
        }
        current = generate.task_set_hash(ROOT)
        for run_dir in RUN_DIRS:
            with self.subTest(run=run_dir.name):
                manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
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
