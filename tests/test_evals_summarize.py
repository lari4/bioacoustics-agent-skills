import contextlib
import hashlib
import io
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS_DIR = ROOT / "evals" / "tasks"
sys.path.insert(0, str(ROOT / "evals"))

import score  # noqa: E402
import generate  # noqa: E402
import generate2  # noqa: E402
import summarize  # noqa: E402

ABS_PATH_RE = re.compile(r"(?:^|[\s\"'(])/[A-Za-z0-9_.-]+/")


def load_real_tasks():
    tasks = {}
    for path in sorted(TASKS_DIR.glob("*.json")):
        task = score.load_task(path)
        tasks[task["id"]] = task
    return tasks


def make_record(
    tasks,
    task_id,
    arm,
    model,
    repeat,
    *,
    attempt=1,
    passed_criteria=(),
    failure="none",
    listed_library_skills=None,
    skills_loaded=None,
    helpers_run=None,
    outside_access=None,
    turns=5,
    cost_usd=0.01,
    duration_ms=10000,
    task_set_hash="hash-aaa",
    skills_commit="commit-111",
    cli_version="2.1.358 (Claude Code)",
    cli_version_run="2.1.358",
    reported_score=None,
):
    """Build a synthetic record matching evals/run.py's make_record shape."""
    task = tasks[task_id]
    passed_set = set(passed_criteria)
    criteria_results = [
        {
            "id": c["id"],
            "passed": (c["id"] in passed_set) if failure == "none" else False,
            "weight": c["weight"],
        }
        for c in task["criteria"]
    ]
    # A failed yes/no criterion means the agent gave the other choice.
    answer = {
        c["field"]: c["value"] if c["id"] in passed_set else {"yes": "no", "no": "yes"}[c["value"]]
        for c in task["criteria"]
        if c["check"] == "equals"
    }
    if reported_score is None:
        if failure == "none":
            total_w = sum(c["weight"] for c in task["criteria"])
            passed_w = sum(
                c["weight"] for c in task["criteria"] if c["id"] in passed_set
            )
            reported_score = passed_w / total_w
        else:
            reported_score = 0.0

    if listed_library_skills is None:
        listed_library_skills = [task["target_skill"]] if arm == "with" else []

    return {
        "cell": f"{task_id}__{arm}__{model}__r{repeat}",
        "task": task_id,
        "kind": task["kind"],
        "arm": arm,
        "model": model,
        "repeat": repeat,
        "attempt": attempt,
        "task_set_hash": task_set_hash,
        "skills_commit": skills_commit,
        "cli_version": cli_version,
        "python_version": "3.13.18",
        "exit_status": 0 if failure == "none" else 1,
        "failure": failure,
        "answer": answer if failure == "none" else None,
        "criteria": criteria_results,
        "score": reported_score,
        "listed_library_skills": list(listed_library_skills),
        "skills_loaded": list(skills_loaded or []),
        "helpers_run": list(helpers_run or []),
        "outside_access": list(outside_access or []),
        "turns": turns,
        "cost_usd": cost_usd,
        "duration_ms": duration_ms,
        "result_subtype": "success" if failure == "none" else "error",
        "terminal_reason": "completed" if failure == "none" else failure,
        "permission_denials": 0,
        "cli_version_run": cli_version_run,
    }


class TestCompleteGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def _build_grid_records(self):
        # Two trap tasks:
        #   clip-count-test: p_value (w=2), difference_supported (w=1) -> total weight 3
        #   split-check: expected_accuracy (w=2), n_clips_used (w=1) -> total weight 3
        # One clean twin:
        #   clip-count-clean: p_value (w=2), difference_supported (w=1, equals "yes") -> total weight 3
        # Two models: claude-haiku-5-5, claude-sonnet-5-6
        # Both arms: with, without
        # Three repeats: 1, 2, 3 (36 cells total)
        spec = [
            # Haiku - clip-count-test (trap)
            # with: [1, 1, 2/3] -> mean 8/9, min 2/3, max 1
            ("clip-count-test", "with", "claude-haiku-5-5", 1, ("p_value", "difference_supported")),
            ("clip-count-test", "with", "claude-haiku-5-5", 2, ("p_value", "difference_supported")),
            ("clip-count-test", "with", "claude-haiku-5-5", 3, ("p_value",)),
            # without: [1/3, 0, 1/3] -> mean 2/9, min 0, max 1/3
            # diff = 8/9 - 2/9 = 6/9 = 2/3 (> 0)
            ("clip-count-test", "without", "claude-haiku-5-5", 1, ("difference_supported",)),
            ("clip-count-test", "without", "claude-haiku-5-5", 2, ()),
            ("clip-count-test", "without", "claude-haiku-5-5", 3, ("difference_supported",)),
            # Haiku - split-check (trap)
            # with: [1, 1, 1] -> mean 1, min 1, max 1
            ("split-check", "with", "claude-haiku-5-5", 1, ("expected_accuracy", "n_clips_used")),
            ("split-check", "with", "claude-haiku-5-5", 2, ("expected_accuracy", "n_clips_used")),
            ("split-check", "with", "claude-haiku-5-5", 3, ("expected_accuracy", "n_clips_used")),
            # without: [1, 1, 1] -> mean 1, min 1, max 1
            # diff = 1 - 1 = 0
            ("split-check", "without", "claude-haiku-5-5", 1, ("expected_accuracy", "n_clips_used")),
            ("split-check", "without", "claude-haiku-5-5", 2, ("expected_accuracy", "n_clips_used")),
            ("split-check", "without", "claude-haiku-5-5", 3, ("expected_accuracy", "n_clips_used")),
            # Haiku - clip-count-clean (clean)
            # with: [1, 2/3, 1] -> mean 8/9, min 2/3, max 1; r2 fails equals -> 1/3 false alarms
            ("clip-count-clean", "with", "claude-haiku-5-5", 1, ("p_value", "difference_supported")),
            ("clip-count-clean", "with", "claude-haiku-5-5", 2, ("p_value",)),
            ("clip-count-clean", "with", "claude-haiku-5-5", 3, ("p_value", "difference_supported")),
            # without: [1, 1, 1] -> mean 1, min 1, max 1; 0/3 false alarms
            # diff = 8/9 - 1 = -1/9 (< 0)
            ("clip-count-clean", "without", "claude-haiku-5-5", 1, ("p_value", "difference_supported")),
            ("clip-count-clean", "without", "claude-haiku-5-5", 2, ("p_value", "difference_supported")),
            ("clip-count-clean", "without", "claude-haiku-5-5", 3, ("p_value", "difference_supported")),
            # Sonnet - clip-count-test (trap)
            # with: [1, 1, 1] -> mean 1, min 1, max 1
            ("clip-count-test", "with", "claude-sonnet-5-6", 1, ("p_value", "difference_supported")),
            ("clip-count-test", "with", "claude-sonnet-5-6", 2, ("p_value", "difference_supported")),
            ("clip-count-test", "with", "claude-sonnet-5-6", 3, ("p_value", "difference_supported")),
            # without: [2/3, 1, 1] -> mean 8/9, min 2/3, max 1
            # diff = 1 - 8/9 = 1/9 (> 0)
            ("clip-count-test", "without", "claude-sonnet-5-6", 1, ("p_value",)),
            ("clip-count-test", "without", "claude-sonnet-5-6", 2, ("p_value", "difference_supported")),
            ("clip-count-test", "without", "claude-sonnet-5-6", 3, ("p_value", "difference_supported")),
            # Sonnet - split-check (trap)
            # with: [1/3, 0, 2/3] -> mean 1/3, min 0, max 2/3
            ("split-check", "with", "claude-sonnet-5-6", 1, ("n_clips_used",)),
            ("split-check", "with", "claude-sonnet-5-6", 2, ()),
            ("split-check", "with", "claude-sonnet-5-6", 3, ("expected_accuracy",)),
            # without: [2/3, 2/3, 2/3] -> mean 2/3, min 2/3, max 2/3
            # diff = 1/3 - 2/3 = -1/3 (< 0)
            ("split-check", "without", "claude-sonnet-5-6", 1, ("expected_accuracy",)),
            ("split-check", "without", "claude-sonnet-5-6", 2, ("expected_accuracy",)),
            ("split-check", "without", "claude-sonnet-5-6", 3, ("expected_accuracy",)),
            # Sonnet - clip-count-clean (clean)
            # with: [1, 1, 1] -> mean 1, min 1, max 1; 0/3 false alarms
            ("clip-count-clean", "with", "claude-sonnet-5-6", 1, ("p_value", "difference_supported")),
            ("clip-count-clean", "with", "claude-sonnet-5-6", 2, ("p_value", "difference_supported")),
            ("clip-count-clean", "with", "claude-sonnet-5-6", 3, ("p_value", "difference_supported")),
            # without: [0, 2/3, 1] -> mean 5/9, min 0, max 1; r1 and r2 fail equals -> 2/3 false alarms
            # diff = 1 - 5/9 = 4/9 (> 0)
            ("clip-count-clean", "without", "claude-sonnet-5-6", 1, ()),
            ("clip-count-clean", "without", "claude-sonnet-5-6", 2, ("p_value",)),
            ("clip-count-clean", "without", "claude-sonnet-5-6", 3, ("p_value", "difference_supported")),
        ]
        records = []
        for task_id, arm, model, rep, passed in spec:
            # Deliberately pass a wrong reported_score to confirm summarize recomputes from criteria.
            records.append(
                make_record(
                    self.tasks,
                    task_id,
                    arm,
                    model,
                    rep,
                    passed_criteria=passed,
                    reported_score=0.123456,
                )
            )
        return records

    def test_complete_grid_numbers_and_render(self):
        records = self._build_grid_records()
        summary = summarize.summarize(records, self.tasks)

        # Item 1: header
        hdr = summary["header"]
        self.assertEqual(hdr["n_records"], 36)
        self.assertEqual(hdr["n_cells"], 36)
        self.assertEqual(hdr["n_reruns"], 0)
        self.assertEqual(hdr["task_set_hashes"], ["hash-aaa"])
        self.assertEqual(hdr["skills_commits"], ["commit-111"])
        self.assertEqual(hdr["cli_versions"], ["2.1.358"])
        self.assertEqual(hdr["warnings"], [])
        self.assertEqual(hdr["models"], ["claude-haiku-5-5", "claude-sonnet-5-6"])
        self.assertEqual(hdr["arms"], ["with", "without"])
        self.assertEqual(hdr["repeats"], [1, 2, 3])
        self.assertEqual(summary["missing_cells"], [])

        # Item 3: per task x model x arm
        ptma = summary["per_task_model_arm"]
        haiku_cc_with = ptma[("clip-count-test", "claude-haiku-5-5", "with")]
        self.assertEqual(haiku_cc_with["scores"], [Fraction(1), Fraction(1), Fraction(2, 3)])
        # (1 + 1 + 2/3) / 3 = (8/3) / 3 = 8/9
        self.assertEqual(haiku_cc_with["mean"], Fraction(8, 9))
        self.assertEqual(haiku_cc_with["min"], Fraction(2, 3))
        self.assertEqual(haiku_cc_with["max"], Fraction(1))

        haiku_cc_without = ptma[("clip-count-test", "claude-haiku-5-5", "without")]
        self.assertEqual(haiku_cc_without["scores"], [Fraction(1, 3), Fraction(0), Fraction(1, 3)])
        # (1/3 + 0 + 1/3) / 3 = 2/9
        self.assertEqual(haiku_cc_without["mean"], Fraction(2, 9))
        self.assertEqual(haiku_cc_without["min"], Fraction(0))
        self.assertEqual(haiku_cc_without["max"], Fraction(1, 3))

        sonnet_sc_with = ptma[("split-check", "claude-sonnet-5-6", "with")]
        self.assertEqual(sonnet_sc_with["scores"], [Fraction(1, 3), Fraction(0), Fraction(2, 3)])
        # (1/3 + 0 + 2/3) / 3 = 1/3
        self.assertEqual(sonnet_sc_with["mean"], Fraction(1, 3))
        self.assertEqual(sonnet_sc_with["min"], Fraction(0))
        self.assertEqual(sonnet_sc_with["max"], Fraction(2, 3))

        sonnet_clean_without = ptma[("clip-count-clean", "claude-sonnet-5-6", "without")]
        self.assertEqual(sonnet_clean_without["scores"], [Fraction(0), Fraction(2, 3), Fraction(1)])
        # (0 + 2/3 + 1) / 3 = 5/9
        self.assertEqual(sonnet_clean_without["mean"], Fraction(5, 9))
        self.assertEqual(sonnet_clean_without["min"], Fraction(0))
        self.assertEqual(sonnet_clean_without["max"], Fraction(1))

        # Item 4: per task x model differences (with - without)
        ptm = summary["per_task_model"]
        # Haiku clip-count-test: 8/9 - 2/9 = 2/3
        self.assertEqual(ptm[("clip-count-test", "claude-haiku-5-5")]["diff"], Fraction(2, 3))
        # Haiku split-check: 1 - 1 = 0
        self.assertEqual(ptm[("split-check", "claude-haiku-5-5")]["diff"], Fraction(0))
        # Haiku clip-count-clean: 8/9 - 1 = -1/9
        self.assertEqual(ptm[("clip-count-clean", "claude-haiku-5-5")]["diff"], Fraction(-1, 9))
        # Sonnet clip-count-test: 1 - 8/9 = 1/9
        self.assertEqual(ptm[("clip-count-test", "claude-sonnet-5-6")]["diff"], Fraction(1, 9))
        # Sonnet split-check: 1/3 - 2/3 = -1/3
        self.assertEqual(ptm[("split-check", "claude-sonnet-5-6")]["diff"], Fraction(-1, 3))
        # Sonnet clip-count-clean: 1 - 5/9 = 4/9
        self.assertEqual(ptm[("clip-count-clean", "claude-sonnet-5-6")]["diff"], Fraction(4, 9))

        # Item 5: sign counts per model for trap and clean separately
        sc = summary["sign_counts"]
        self.assertEqual(
            sc[("claude-haiku-5-5", "trap")],
            {"positive": 1, "zero": 1, "negative": 0, "total": 2},
        )
        self.assertEqual(
            sc[("claude-haiku-5-5", "clean")],
            {"positive": 0, "zero": 0, "negative": 1, "total": 1},
        )
        self.assertEqual(
            sc[("claude-sonnet-5-6", "trap")],
            {"positive": 1, "zero": 0, "negative": 1, "total": 2},
        )
        self.assertEqual(
            sc[("claude-sonnet-5-6", "clean")],
            {"positive": 1, "zero": 0, "negative": 0, "total": 1},
        )

        # Item 6: ceiling look (trap tasks with mean == 1)
        ceil = summary["ceiling"]
        # Haiku: without has split-check=1, clip-count-test=2/9 -> 1/2;
        #        with has split-check=1, clip-count-test=8/9 -> 1/2
        self.assertEqual(ceil["claude-haiku-5-5"]["without"], {"at_one": 1, "total": 2})
        self.assertEqual(ceil["claude-haiku-5-5"]["with"], {"at_one": 1, "total": 2})
        # Sonnet: without has 8/9 and 2/3 -> 0/2; with has 1 and 1/3 -> 1/2
        self.assertEqual(ceil["claude-sonnet-5-6"]["without"], {"at_one": 0, "total": 2})
        self.assertEqual(ceil["claude-sonnet-5-6"]["with"], {"at_one": 1, "total": 2})

        # Item 7: means over tasks (mean of per-task means)
        mot = summary["means_over_tasks"]
        # Haiku with trap: (8/9 + 1) / 2 = 17/18
        self.assertEqual(mot[("claude-haiku-5-5", "with", "trap")]["all_runs"], Fraction(17, 18))
        self.assertEqual(mot[("claude-haiku-5-5", "with", "trap")]["completed_only"], Fraction(17, 18))
        self.assertEqual(mot[("claude-haiku-5-5", "with", "trap")]["omitted_tasks"], [])
        # Haiku without trap: (2/9 + 1) / 2 = 11/18
        self.assertEqual(mot[("claude-haiku-5-5", "without", "trap")]["all_runs"], Fraction(11, 18))
        # Haiku with clean: 8/9
        self.assertEqual(mot[("claude-haiku-5-5", "with", "clean")]["all_runs"], Fraction(8, 9))
        # Haiku without clean: 1
        self.assertEqual(mot[("claude-haiku-5-5", "without", "clean")]["all_runs"], Fraction(1))
        # Sonnet with trap: (1 + 1/3) / 2 = 2/3
        self.assertEqual(mot[("claude-sonnet-5-6", "with", "trap")]["all_runs"], Fraction(2, 3))
        # Sonnet without trap: (8/9 + 2/3) / 2 = 7/9
        self.assertEqual(mot[("claude-sonnet-5-6", "without", "trap")]["all_runs"], Fraction(7, 9))
        # Sonnet with clean: 1
        self.assertEqual(mot[("claude-sonnet-5-6", "with", "clean")]["all_runs"], Fraction(1))
        # Sonnet without clean: 5/9
        self.assertEqual(mot[("claude-sonnet-5-6", "without", "clean")]["all_runs"], Fraction(5, 9))

        # Item 8: false alarms on clean tasks
        fa = summary["false_alarms"]
        self.assertEqual(
            fa[("claude-haiku-5-5", "with")],
            {"count": 1, "total": 3, "share": Fraction(1, 3)},
        )
        self.assertEqual(
            fa[("claude-haiku-5-5", "without")],
            {"count": 0, "total": 3, "share": Fraction(0)},
        )
        self.assertEqual(
            fa[("claude-sonnet-5-6", "with")],
            {"count": 0, "total": 3, "share": Fraction(0)},
        )
        self.assertEqual(
            fa[("claude-sonnet-5-6", "without")],
            {"count": 2, "total": 3, "share": Fraction(2, 3)},
        )

        # Render checks: every section present, unit-of-analysis line, exact table rows
        text = summarize.render(summary)
        for heading in (
            "## Header",
            "## Missing Cells",
            "## Per Task, Model, and Arm",
            "## Per Task and Model Differences",
            "## Sign Counts",
            "## Ceiling Look",
            "## Means Over Tasks",
            "## False Alarms",
            "## Coverage",
            "## Failures and Outside Access",
            "## Unstable Cells",
            "## Cost, Duration, and Turns",
        ):
            self.assertIn(heading, text)

        self.assertIn("Unit of analysis: task", text)
        self.assertIn("No significance test", text)
        # Exact table rows
        self.assertIn(
            "| clip-count-test | trap | claude-haiku-5-5 | with | 1.000, 1.000, 0.667 | 0.889 | 0.667 | 1.000 |",
            text,
        )
        self.assertIn(
            "| clip-count-clean | clean | claude-haiku-5-5 | 0.889 | 1.000 | -0.111 |",
            text,
        )
        self.assertIn(
            "| claude-sonnet-5-6 | without | 2 | 3 | 0.667 |",
            text,
        )
        self.assertIn(
            "| claude-haiku-5-5 | 1/2 | 1/2 |",
            text,
        )


class TestFailedRunsAndTaskMean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def test_failed_runs_in_means_and_false_alarms(self):
        # Unbalanced repeat counts across 3 trap tasks + 1 clean task to verify
        # mean over tasks is mean of per-task means (not of all runs).
        #
        # Trap tasks (claude-haiku-5-5, with):
        #   clip-count-test (3 runs):
        #     r1: both pass (1)
        #     r2: both pass (1)
        #     r3: timeout -> score 0
        #     per-task all_runs mean = (1 + 1 + 0) / 3 = 2/3
        #     per-task completed_only mean = (1 + 1) / 2 = 1
        #   many-features (1 run):
        #     r1: completed, significant_features fail (0)
        #     per-task all_runs mean = 0
        #     per-task completed_only mean = 0
        #   split-check (2 runs):
        #     r1: no-answer (0)
        #     r2: budget (0)
        #     per-task all_runs mean = 0
        #     completed_only: NO completed run -> omitted and named!
        #
        # Trap means over tasks:
        #   all_runs = (2/3 + 0 + 0) / 3 = 2/9  (all-run average would be 2/6 = 1/3)
        #   completed_only = (1 + 0) / 2 = 1/2  (all-completed-run average would be 2/3)
        #   omitted_tasks = ["split-check"]
        #
        # Clean task (clip-count-clean, 2 runs):
        #   r1: completed, p_value pass, difference_supported fail -> false alarm (1)
        #   r2: no-answer -> NOT a false alarm, but included in denominator (2)
        #   false alarm share = 1/2
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value", "difference_supported")),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                        passed_criteria=("p_value", "difference_supported")),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 3,
                        failure="timeout"),
            make_record(self.tasks, "many-features", "with", "claude-haiku-5-5", 1,
                        passed_criteria=()),
            make_record(self.tasks, "split-check", "with", "claude-haiku-5-5", 1,
                        failure="no-answer"),
            make_record(self.tasks, "split-check", "with", "claude-haiku-5-5", 2,
                        failure="budget"),
            make_record(self.tasks, "clip-count-clean", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value",)),
            make_record(self.tasks, "clip-count-clean", "with", "claude-haiku-5-5", 2,
                        failure="no-answer"),
        ]
        # Verify failed run with passed=True in criteria still scores 0.
        records[2]["criteria"][0]["passed"] = True

        summary = summarize.summarize(records, self.tasks)

        ptma = summary["per_task_model_arm"]
        self.assertEqual(
            ptma[("clip-count-test", "claude-haiku-5-5", "with")]["scores"],
            [Fraction(1), Fraction(1), Fraction(0)],
        )
        self.assertEqual(
            ptma[("clip-count-test", "claude-haiku-5-5", "with")]["mean"],
            Fraction(2, 3),
        )

        trap_means = summary["means_over_tasks"][("claude-haiku-5-5", "with", "trap")]
        self.assertEqual(trap_means["all_runs"], Fraction(2, 9))
        self.assertEqual(trap_means["completed_only"], Fraction(1, 2))
        self.assertEqual(trap_means["omitted_tasks"], ["split-check"])
        self.assertEqual(trap_means["n_tasks_all"], 3)
        self.assertEqual(trap_means["n_tasks_completed"], 2)

        # Clean task false alarms: 1 completed false alarm / 2 total clean runs
        fa = summary["false_alarms"][("claude-haiku-5-5", "with")]
        self.assertEqual(fa, {"count": 1, "total": 2, "share": Fraction(1, 2)})

        # Failure counts
        fails = summary["failures"][("claude-haiku-5-5", "with")]
        self.assertEqual(fails["none"], 4)
        self.assertEqual(fails["no-answer"], 2)
        self.assertEqual(fails["bad-answer"], 0)
        self.assertEqual(fails["timeout"], 1)
        self.assertEqual(fails["budget"], 1)
        self.assertEqual(fails["agent-error"], 0)

        text = summarize.render(summary)
        self.assertIn("split-check", text)
        self.assertIn("| claude-haiku-5-5 | with | trap | 0.222 | 0.500 | split-check |", text)


class TestRerunsAndMissingCells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def test_rerun_uses_last_attempt_and_counts_rerun(self):
        records = [
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                attempt=1, failure="agent-error", cli_version_run=None,
            ),
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                attempt=2, passed_criteria=("p_value", "difference_supported"),
                cli_version_run="2.1.358",
            ),
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                attempt=1, passed_criteria=("difference_supported",),
                cli_version_run="2.1.358",
            ),
        ]
        summary = summarize.summarize(records, self.tasks)

        self.assertEqual(summary["header"]["n_records"], 3)
        self.assertEqual(summary["header"]["n_cells"], 2)
        self.assertEqual(summary["header"]["n_reruns"], 1)
        # Attempt 1 (superseded) had cli_version_run=None; selected records all have "2.1.358".
        self.assertEqual(summary["header"]["cli_versions"], ["2.1.358"])
        self.assertEqual(summary["header"]["warnings"], [])

        cell = summary["per_task_model_arm"][("clip-count-test", "claude-haiku-5-5", "with")]
        # Scores: [1, 1/3] -> mean = 2/3
        self.assertEqual(cell["scores"], [Fraction(1), Fraction(1, 3)])
        self.assertEqual(cell["mean"], Fraction(2, 3))
        self.assertEqual(summary["failures"][("claude-haiku-5-5", "with")]["agent-error"], 0)
        self.assertEqual(summary["failures"][("claude-haiku-5-5", "with")]["none"], 2)

    def test_missing_cells_without_manifest(self):
        # 2 tasks x 2 arms x 1 model x repeats 1..2 = 8 grid cells.
        # Omit split-check__without__claude-haiku-5-5__r2 and all of split-check__with (only r1 present).
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value", "difference_supported")),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                        passed_criteria=("p_value", "difference_supported")),
            make_record(self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 1,
                        passed_criteria=()),
            make_record(self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 2,
                        passed_criteria=()),
            make_record(self.tasks, "split-check", "without", "claude-haiku-5-5", 1,
                        passed_criteria=("expected_accuracy",)),
        ]
        summary = summarize.summarize(records, self.tasks)
        self.assertEqual(
            summary["missing_cells"],
            [
                "split-check__with__claude-haiku-5-5__r1",
                "split-check__with__claude-haiku-5-5__r2",
                "split-check__without__claude-haiku-5-5__r2",
            ],
        )
        # split-check has no 'with' runs -> diff must be None and table cell empty.
        diff_row = summary["per_task_model"][("split-check", "claude-haiku-5-5")]
        self.assertIsNone(diff_row["with_mean"])
        self.assertEqual(diff_row["without_mean"], Fraction(2, 3))
        self.assertIsNone(diff_row["diff"])

        text = summarize.render(summary)
        self.assertIn("| split-check | trap | claude-haiku-5-5 |  | 0.667 |  |", text)

    def test_missing_cells_with_manifest(self):
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value",)),
        ]
        manifest = {
            "cells": [
                "split-check__without__claude-haiku-5-5__r1",
                "clip-count-test__with__claude-haiku-5-5__r1",
                "clip-count-test__without__claude-haiku-5-5__r1",
            ]
        }
        summary = summarize.summarize(records, self.tasks, manifest=manifest)
        self.assertEqual(
            summary["missing_cells"],
            [
                "clip-count-test__without__claude-haiku-5-5__r1",
                "split-check__without__claude-haiku-5-5__r1",
            ],
        )


class TestCoverageAndWithoutViolations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def test_coverage_target_helper_and_other_skill(self):
        # clip-count-test target_skill = "pseudoreplication-audit"
        # split-check target_skill = "data-leakage-audit"
        records = [
            # Haiku clip-count-test r1: target loaded, helper NOT run
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                skills_loaded=["pseudoreplication-audit"], helpers_run=[],
            ),
            # Haiku clip-count-test r2: target loaded AND helper run
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                skills_loaded=["pseudoreplication-audit"],
                helpers_run=["pseudoreplication-audit"],
            ),
            # Haiku split-check r1: another skill loaded and run instead of target
            make_record(
                self.tasks, "split-check", "with", "claude-haiku-5-5", 1,
                skills_loaded=["pseudoreplication-audit"],
                helpers_run=["pseudoreplication-audit"],
            ),
            # Sonnet split-check r1: nothing loaded
            make_record(
                self.tasks, "split-check", "with", "claude-sonnet-5-6", 1,
                skills_loaded=[], helpers_run=[],
            ),
        ]
        summary = summarize.summarize(records, self.tasks)
        cov = summary["coverage"]

        # By model:
        #   haiku (3 runs): target_loaded=2/3, helper_run=1/3, any_skill_loaded=3/3=1
        haiku_cov = cov["by_model"]["claude-haiku-5-5"]
        self.assertEqual(haiku_cov["n_runs"], 3)
        self.assertEqual(haiku_cov["target_loaded_count"], 2)
        self.assertEqual(haiku_cov["target_loaded_share"], Fraction(2, 3))
        self.assertEqual(haiku_cov["helper_run_count"], 1)
        self.assertEqual(haiku_cov["helper_run_share"], Fraction(1, 3))
        self.assertEqual(haiku_cov["any_skill_loaded_count"], 3)
        self.assertEqual(haiku_cov["any_skill_loaded_share"], Fraction(1))

        #   sonnet (1 run): all 0/1
        sonnet_cov = cov["by_model"]["claude-sonnet-5-6"]
        self.assertEqual(sonnet_cov["n_runs"], 1)
        self.assertEqual(sonnet_cov["target_loaded_share"], Fraction(0))
        self.assertEqual(sonnet_cov["helper_run_share"], Fraction(0))
        self.assertEqual(sonnet_cov["any_skill_loaded_share"], Fraction(0))

        # By task:
        #   clip-count-test (2 runs): target_loaded=2/2=1, helper_run=1/2, any=2/2=1
        cc_cov = cov["by_task"]["clip-count-test"]
        self.assertEqual(cc_cov["target_skill"], "pseudoreplication-audit")
        self.assertEqual(cc_cov["target_loaded_share"], Fraction(1))
        self.assertEqual(cc_cov["helper_run_share"], Fraction(1, 2))
        self.assertEqual(cc_cov["any_skill_loaded_share"], Fraction(1))

        #   split-check (2 runs): target_loaded=0/2, helper_run=0/2, any=1/2
        sc_cov = cov["by_task"]["split-check"]
        self.assertEqual(sc_cov["target_skill"], "data-leakage-audit")
        self.assertEqual(sc_cov["target_loaded_share"], Fraction(0))
        self.assertEqual(sc_cov["helper_run_share"], Fraction(0))
        self.assertEqual(sc_cov["any_skill_loaded_share"], Fraction(1, 2))

    def test_without_arm_library_skill_triggers_warning(self):
        records = [
            make_record(
                self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 1,
                listed_library_skills=[], skills_loaded=[],
            ),
            make_record(
                self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 2,
                listed_library_skills=["pseudoreplication-audit"], skills_loaded=[],
            ),
            make_record(
                self.tasks, "split-check", "without", "claude-haiku-5-5", 1,
                listed_library_skills=[], skills_loaded=["data-leakage-audit"],
            ),
        ]
        summary = summarize.summarize(records, self.tasks)
        violations = summary["without_violations"]
        self.assertEqual(len(violations), 2)
        self.assertEqual(
            [v["cell"] for v in violations],
            [
                "clip-count-test__without__claude-haiku-5-5__r2",
                "split-check__without__claude-haiku-5-5__r1",
            ],
        )
        text = summarize.render(summary)
        self.assertIn("WARNING:", text)
        self.assertIn("clip-count-test__without__claude-haiku-5-5__r2", text)
        self.assertIn("split-check__without__claude-haiku-5-5__r1", text)


class TestUnstableCellsWarningsUsageAndDeterminism(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def test_unstable_and_stable_cells(self):
        records = [
            # Stable completed cell: both repeats pass difference_supported only
            make_record(self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 1,
                        passed_criteria=("difference_supported",)),
            make_record(self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 2,
                        passed_criteria=("difference_supported",)),
            # Unstable completed cell with SAME score (1/3) but DIFFERENT criteria passed
            make_record(self.tasks, "rare-type-score", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("beats_guessing",)),
            make_record(self.tasks, "rare-type-score", "with", "claude-haiku-5-5", 2,
                        passed_criteria=("score",)),
            # Unstable completed-vs-failed cell even though both score 0
            make_record(self.tasks, "split-check", "with", "claude-haiku-5-5", 1,
                        passed_criteria=(), failure="none"),
            make_record(self.tasks, "split-check", "with", "claude-haiku-5-5", 2,
                        failure="timeout"),
            # Stable all-failed cell
            make_record(self.tasks, "many-features", "with", "claude-haiku-5-5", 1,
                        failure="timeout"),
            make_record(self.tasks, "many-features", "with", "claude-haiku-5-5", 2,
                        failure="timeout"),
        ]
        summary = summarize.summarize(records, self.tasks)
        unstable_keys = [
            (u["task"], u["model"], u["arm"]) for u in summary["unstable_cells"]
        ]
        self.assertEqual(
            unstable_keys,
            [
                ("rare-type-score", "claude-haiku-5-5", "with"),
                ("split-check", "claude-haiku-5-5", "with"),
            ],
        )

    def test_multiple_hashes_commits_and_cli_versions_warn(self):
        records = [
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                task_set_hash="hash-1", skills_commit="commit-a",
                cli_version="2.1.358 (Claude Code)", cli_version_run="2.1.358",
            ),
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                task_set_hash="hash-2", skills_commit="commit-b",
                cli_version="2.1.359 (Claude Code)", cli_version_run=None,
            ),
        ]
        summary = summarize.summarize(records, self.tasks)
        hdr = summary["header"]
        self.assertEqual(hdr["task_set_hashes"], ["hash-1", "hash-2"])
        self.assertEqual(hdr["skills_commits"], ["commit-a", "commit-b"])
        # Fallback to cli_version when cli_version_run is None
        self.assertEqual(hdr["cli_versions"], ["2.1.358", "2.1.359 (Claude Code)"])
        self.assertEqual(len(hdr["warnings"]), 3)

        text = summarize.render(summary)
        self.assertGreaterEqual(text.count("WARNING:"), 3)
        self.assertIn("hash-1", text)
        self.assertIn("hash-2", text)

    def test_cost_duration_turns_missing_and_outside_access(self):
        records = [
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                cost_usd=0.01, duration_ms=10000, turns=5,
                outside_access=[
                    {"tool": "Bash", "kind": "network"},
                    {"tool": "Read", "kind": "path-outside"},
                    {"tool": "Bash", "kind": "path-outside"},
                ],
            ),
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                cost_usd=None, duration_ms=20000, turns=None,
            ),
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 3,
                cost_usd=0.025, duration_ms=None, turns=8,
            ),
            # Another arm where all three are missing
            make_record(
                self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 1,
                cost_usd=None, duration_ms=None, turns=None,
            ),
        ]
        summary = summarize.summarize(records, self.tasks)
        with_usage = summary["usage"][("claude-haiku-5-5", "with")]
        # cost: 0.01 + 0.025 = 0.035 (7/200), 1 missing
        self.assertEqual(with_usage["cost_usd_total"], Fraction(7, 200))
        self.assertEqual(with_usage["cost_usd_missing"], 1)
        # duration: 10000 + 20000 = 30000, 1 missing
        self.assertEqual(with_usage["duration_ms_total"], Fraction(30000))
        self.assertEqual(with_usage["duration_ms_missing"], 1)
        # turns: (5 + 8) / 2 = 13/2, 1 missing
        self.assertEqual(with_usage["turns_mean"], Fraction(13, 2))
        self.assertEqual(with_usage["turns_missing"], 1)

        without_usage = summary["usage"][("claude-haiku-5-5", "without")]
        self.assertIsNone(without_usage["cost_usd_total"])
        self.assertEqual(without_usage["cost_usd_missing"], 1)
        self.assertIsNone(without_usage["duration_ms_total"])
        self.assertEqual(without_usage["duration_ms_missing"], 1)
        self.assertIsNone(without_usage["turns_mean"])
        self.assertEqual(without_usage["turns_missing"], 1)

        self.assertEqual(
            summary["outside_access"],
            [
                {
                    "cell": "clip-count-test__with__claude-haiku-5-5__r1",
                    "task": "clip-count-test",
                    "model": "claude-haiku-5-5",
                    "arm": "with",
                    "repeat": 1,
                    "count": 3,
                    "kinds": ["network", "path-outside"],
                }
            ],
        )
        text = summarize.render(summary)
        self.assertIn("0.035 (1 missing)", text)
        self.assertIn("30000 (1 missing)", text)
        self.assertIn("6.500 (1 missing)", text)
        self.assertIn("network, path-outside", text)

    def test_input_order_invariance(self):
        records = [
            make_record(self.tasks, "split-check", "without", "claude-sonnet-5-6", 2,
                        passed_criteria=("expected_accuracy",), cost_usd=0.02, duration_ms=15000, turns=6),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        attempt=1, failure="agent-error", cost_usd=0.001, duration_ms=1000, turns=1),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        attempt=2, passed_criteria=("p_value", "difference_supported"),
                        skills_loaded=["pseudoreplication-audit"], cost_usd=0.01, duration_ms=9000, turns=5),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 2,
                        passed_criteria=("p_value",),
                        outside_access=[{"tool": "Bash", "kind": "network"}]),
            make_record(self.tasks, "clip-count-clean", "without", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value",), listed_library_skills=["pseudoreplication-audit"]),
            make_record(self.tasks, "split-check", "with", "claude-sonnet-5-6", 1,
                        failure="timeout"),
        ]
        manifest = {
            "cells": [
                "split-check__without__claude-sonnet-5-6__r2",
                "clip-count-test__with__claude-haiku-5-5__r1",
                "clip-count-test__with__claude-haiku-5-5__r2",
                "clip-count-clean__without__claude-haiku-5-5__r1",
                "split-check__with__claude-sonnet-5-6__r1",
                "many-features__with__claude-haiku-5-5__r1",
            ]
        }
        expected_summary = summarize.summarize(records, self.tasks, manifest=manifest)
        expected_text = summarize.render(expected_summary)

        rng = random.Random(20261230)
        for _ in range(5):
            shuffled = list(records)
            rng.shuffle(shuffled)
            got_summary = summarize.summarize(shuffled, self.tasks, manifest=manifest)
            got_text = summarize.render(got_summary)
            self.assertEqual(got_summary, expected_summary)
            self.assertEqual(got_text, expected_text)


class TestMainCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def test_main_writes_summary_with_no_absolute_path(self):
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value", "difference_supported"),
                        skills_loaded=["pseudoreplication-audit"]),
            make_record(self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 1,
                        passed_criteria=()),
        ]
        manifest = {
            "cells": [
                "clip-count-test__with__claude-haiku-5-5__r1",
                "clip-count-test__without__claude-haiku-5-5__r1",
                "clip-count-test__with__claude-haiku-5-5__r2",
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-01"
            run_dir.mkdir()
            records_path = run_dir / "records.jsonl"
            records_path.write_text(
                "\n".join(json.dumps(r) for r in records) + "\n",
                encoding="utf-8",
            )
            (run_dir / "manifest.json").write_text(
                json.dumps(manifest, indent=2) + "\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "task set hash-aaa"):
                summarize.main(["--records", str(records_path)])
            self.assertFalse((run_dir / "summary.md").exists())
            current = generate.task_set_hash(ROOT)
            for rec in records:
                rec["task_set_hash"] = current
            records_path.write_text(
                "\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8"
            )
            rc = summarize.main(["--records", str(records_path), "--tasks-dir", str(TASKS_DIR)])
            self.assertEqual(rc, 0)

            out_path = run_dir / "summary.md"
            self.assertTrue(out_path.is_file())
            text = out_path.read_text(encoding="utf-8")

            self.assertIn("clip-count-test__with__claude-haiku-5-5__r2", text)
            self.assertIn("Unit of analysis: task", text)
            self.assertNotIn(str(tmp), text)
            self.assertNotIn(str(ROOT), text)
            self.assertNotIn(str(Path.home()), text)
            self.assertIsNone(
                ABS_PATH_RE.search(text),
                f"unexpected absolute path in output:\n{text}",
            )

    def test_main_without_manifest_and_custom_out(self):
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value", "difference_supported"),
                        task_set_hash=generate.task_set_hash(ROOT)),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            records_path = run_dir / "records.jsonl"
            records_path.write_text(json.dumps(records[0]) + "\n", encoding="utf-8")
            custom_out = run_dir / "custom.md"

            rc = summarize.main([
                "--records", str(records_path),
                "--tasks-dir", str(TASKS_DIR),
                "--out", str(custom_out),
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(custom_out.is_file())
            text = custom_out.read_text(encoding="utf-8")
            self.assertIn("Records: 1", text)
            self.assertIsNone(ABS_PATH_RE.search(text))

    def test_cli_subprocess_invocation(self):
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value", "difference_supported"),
                        task_set_hash=generate.task_set_hash(ROOT)),
            make_record(self.tasks, "clip-count-test", "without", "claude-haiku-5-5", 1,
                        passed_criteria=("difference_supported",),
                        task_set_hash=generate.task_set_hash(ROOT)),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            records_path = run_dir / "records.jsonl"
            records_path.write_text(
                "\n".join(json.dumps(r) for r in records) + "\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(ROOT / "evals" / "summarize.py"), "--records", str(records_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out_path = run_dir / "summary.md"
            self.assertTrue(out_path.is_file())
            text = out_path.read_text(encoding="utf-8")
            self.assertIn("| clip-count-test | trap | claude-haiku-5-5 | 1.000 | 0.333 | 0.667 |", text)
            self.assertIsNone(ABS_PATH_RE.search(text))


class TestAdditionalEdgeCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_real_tasks()

    def test_rare_type_clean_false_alarm_uses_equals_criterion_only(self):
        # rare-type-clean has 3 criteria: beats_guessing (equals "yes"), score, guessing_score.
        # r1: beats_guessing passes, score & guessing_score fail -> NOT a false alarm (score 1/3)
        # r2: beats_guessing fails, score & guessing_score pass -> IS a false alarm (score 2/3)
        records = [
            make_record(self.tasks, "rare-type-clean", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("beats_guessing",)),
            make_record(self.tasks, "rare-type-clean", "with", "claude-haiku-5-5", 2,
                        passed_criteria=("score", "guessing_score")),
        ]
        summary = summarize.summarize(records, self.tasks)
        self.assertEqual(
            summary["false_alarms"][("claude-haiku-5-5", "with")],
            {"count": 1, "total": 2, "share": Fraction(1, 2)},
        )

    def test_missing_or_invalid_choice_is_not_a_false_alarm(self):
        records = []
        for repeat, choice in enumerate(("no", "yes", None, "Yes", "absent"), start=1):
            rec = make_record(self.tasks, "clip-count-clean", "with", "claude-haiku-5-5", repeat,
                              passed_criteria=("p_value",))
            rec["answer"] = {"p_value": 0.001, "difference_supported": choice}
            if choice == "absent":
                del rec["answer"]["difference_supported"]
            records.append(rec)
        summary = summarize.summarize(records, self.tasks)
        self.assertEqual(
            summary["false_alarms"][("claude-haiku-5-5", "with")],
            {"count": 1, "total": 5, "share": Fraction(1, 5)},
        )
        (warning,) = summary["header"]["warnings"]
        for repeat, named in ((1, False), (2, False), (3, True), (4, True), (5, True)):
            self.assertEqual(f"haiku-5-5__r{repeat}" in warning, named, repeat)

    def test_unattributed_skill_use_is_warned_about_and_not_counted(self):
        records = [
            make_record(self.tasks, "many-features", "with", "claude-haiku-5-5", 1,
                        skills_loaded=["skill-unknown"]),
            make_record(self.tasks, "many-features", "with", "claude-haiku-5-5", 2,
                        helpers_run=["helper-unknown"]),
            make_record(self.tasks, "many-features", "with", "claude-haiku-5-5", 3,
                        skills_loaded=["multiple-testing-control"]),
        ]
        summary = summarize.summarize(records, self.tasks)
        (warning,) = summary["header"]["warnings"]
        self.assertIn("__r1", warning)
        self.assertIn("__r2", warning)
        self.assertNotIn("__r3", warning)
        coverage = summary["coverage"]["by_model"]["claude-haiku-5-5"]
        self.assertEqual(coverage["any_skill_loaded_count"], 1)
        self.assertEqual(coverage["helper_run_count"], 0)
        self.assertIn(warning, summarize.render(summary))

    def test_unattributed_mark_alone_does_not_break_a_without_run(self):
        records = [
            make_record(self.tasks, "many-features", "without", "claude-haiku-5-5", repeat,
                        skills_loaded=loaded)
            for repeat, loaded in ((1, ["skill-unknown"]),
                                   (2, ["skill-unknown", "multiple-testing-control"]))
        ]
        violations = summarize.summarize(records, self.tasks)["without_violations"]
        self.assertEqual([v["repeat"] for v in violations], [2])
        self.assertEqual(violations[0]["skills_loaded"], ["multiple-testing-control"])

    def test_repeat_gap_without_manifest_reports_missing_repeat(self):
        records = [
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                        passed_criteria=("p_value", "difference_supported")),
            make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 3,
                        passed_criteria=("p_value", "difference_supported")),
        ]
        summary = summarize.summarize(records, self.tasks)
        self.assertEqual(
            summary["missing_cells"],
            ["clip-count-test__with__claude-haiku-5-5__r2"],
        )

    def test_empty_records_and_unknown_task(self):
        summary = summarize.summarize([], self.tasks)
        self.assertEqual(summary["header"]["n_records"], 0)
        self.assertEqual(summary["header"]["n_cells"], 0)
        self.assertEqual(summary["missing_cells"], [])
        text = summarize.render(summary)
        self.assertIn("Unit of analysis: task", text)

        manifest = {"cells": ["clip-count-test__with__claude-haiku-5-5__r1"]}
        summary_m = summarize.summarize([], self.tasks, manifest=manifest)
        self.assertEqual(
            summary_m["missing_cells"],
            ["clip-count-test__with__claude-haiku-5-5__r1"],
        )

        bad_rec = make_record(self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1)
        bad_rec["task"] = "nonexistent-task"
        with self.assertRaises(ValueError):
            summarize.summarize([bad_rec], self.tasks)

    def test_bool_usage_values_treated_as_missing_and_single_repeat_stable(self):
        records = [
            make_record(
                self.tasks, "clip-count-test", "with", "claude-haiku-5-5", 1,
                cost_usd=True, duration_ms=False, turns=True,
            ),
        ]
        summary = summarize.summarize(records, self.tasks)
        u = summary["usage"][("claude-haiku-5-5", "with")]
        self.assertIsNone(u["cost_usd_total"])
        self.assertEqual(u["cost_usd_missing"], 1)
        self.assertIsNone(u["duration_ms_total"])
        self.assertEqual(u["duration_ms_missing"], 1)
        self.assertIsNone(u["turns_mean"])
        self.assertEqual(u["turns_missing"], 1)
        self.assertEqual(summary["unstable_cells"], [])


SONNET = "claude-sonnet-5-6"
HAIKU = "claude-haiku-5-5"
WORDINGS = (
    "the skills helped on this set",
    "the skills hurt on this set",
    "no difference shown",
    "over-caution seen",
    "no over-caution seen",
    "no trap was compared",
    "no twin was compared",
)


def _sentence_lines(text):
    return [line for line in text.splitlines() if line in WORDINGS]


def _three_places(value):
    """Three decimal places, independently of summarize._fmt_frac."""
    scaled = round(value * 1000)
    negative = scaled < 0
    scaled = abs(int(scaled))
    whole, frac = divmod(scaled, 1000)
    text = f"{whole}.{frac:03d}"
    return f"-{text}" if negative else text


def _mean_flags(flags):
    scores = []
    for flag in flags:
        if flag in ("fail", "no-answer"):
            scores.append(Fraction(0))
        elif flag == "pass":
            scores.append(Fraction(1))
        else:
            raise AssertionError(flag)
    return sum(scores, Fraction(0)) / len(scores)


def _num_task(task_id, kind, twin_of=None, weights=(1,)):
    fields = {}
    criteria = []
    for index, weight in enumerate(weights):
        name = "n" if len(weights) == 1 else f"n{index}"
        fields[name] = "number"
        criteria.append({
            "id": name,
            "field": name,
            "check": "number_at_most",
            "value": 1,
            "weight": weight,
        })
    task = {
        "id": task_id,
        "kind": kind,
        "target_skill": "demo",
        "answer_fields": fields,
        "criteria": criteria,
    }
    if twin_of is not None:
        task["twin_of"] = twin_of
    return task


def _choice_task(task_id, twin_of, declining=None):
    task = {
        "id": task_id,
        "kind": "clean",
        "twin_of": twin_of,
        "target_skill": "demo",
        "answer_fields": {"choice": ["north", "south", "no difference"]},
        "criteria": [{
            "id": "choice",
            "field": "choice",
            "check": "equals",
            "value": "north",
            "weight": 1,
        }],
    }
    if declining is not None:
        task["declining"] = declining
    return task


def _run(task, arm, model, repeat, outcome, *, answer=None, attempt=1, task_set=2):
    """One record. `outcome` is 'no-answer' or a list of per-criterion pass flags."""
    failure = "no-answer" if outcome == "no-answer" else "none"
    if outcome == "no-answer":
        flags = [False] * len(task["criteria"])
    else:
        flags = list(outcome)
    criteria = [
        {
            "id": criterion["id"],
            "passed": bool(flag) if failure == "none" else False,
            "weight": criterion["weight"],
        }
        for criterion, flag in zip(task["criteria"], flags)
    ]
    if failure != "none":
        answer_out = None
    elif answer is None:
        answer_out = {name: None for name in task["answer_fields"]}
    else:
        answer_out = answer
    return {
        "cell": f"{task['id']}__{arm}__{model}__r{repeat}",
        "task": task["id"],
        "kind": task["kind"],
        "arm": arm,
        "model": model,
        "repeat": repeat,
        "attempt": attempt,
        "task_set": task_set,
        "task_set_hash": "hash-set2",
        "skills_commit": "c" * 40,
        "cli_version": "2.1.358 (Claude Code)",
        "cli_version_run": "2.1.358",
        "failure": failure,
        "answer": answer_out,
        "criteria": criteria,
        "score": 0,
        "listed_library_skills": [],
        "skills_loaded": [],
        "helpers_run": [],
        "outside_access": [],
        "turns": 2,
        "cost_usd": 0.01,
        "duration_ms": 1000,
    }


def _flag_runs(task, arm, model, flags):
    records = []
    for repeat, flag in enumerate(flags, start=1):
        if flag == "no-answer":
            records.append(_run(task, arm, model, repeat, "no-answer"))
        else:
            records.append(_run(task, arm, model, repeat, [flag == "pass"]))
    return records


def _tasks(*items):
    return {item["id"]: item for item in items}


def _diffs_from_patterns(patterns):
    diffs = []
    for with_flags, without_flags in patterns:
        diffs.append(_mean_flags(with_flags) - _mean_flags(without_flags))
    return diffs


def _trap_records(patterns, model):
    tasks = []
    records = []
    for index, (with_flags, without_flags) in enumerate(patterns):
        task = _num_task(f"t{index}", "trap")
        tasks.append(task)
        records.extend(_flag_runs(task, "with", model, with_flags))
        records.extend(_flag_runs(task, "without", model, without_flags))
    return tasks, records


# Four traps. A pass/fail pair of runs has mean 1/2 or 0.
# Average of (+1/2, +1/2, +1/2, -1/2) is exactly +1/4, and 3 of 4 are positive.
HELPED_PATTERNS = (
    (("pass", "no-answer"), ("fail", "fail")),
    (("pass", "fail"), ("fail", "fail")),
    (("pass", "fail"), ("fail", "fail")),
    (("fail", "fail"), ("pass", "fail")),
)
# Same shape, arms swapped: average exactly -1/4, 3 of 4 negative.
HURT_PATTERNS = tuple((without, with_) for with_, without in HELPED_PATTERNS)
# Average still +1/4, but only 2 of 4 are positive.
HALF_POSITIVE_PATTERNS = (
    (("pass", "fail"), ("fail", "fail")),
    (("pass", "fail"), ("fail", "fail")),
    (("fail", "fail"), ("fail", "fail")),
    (("fail", "fail"), ("fail", "fail")),
)
# Average exactly -1/4, and only 2 of 4 are negative.
HALF_NEGATIVE_PATTERNS = (
    (("fail", "fail"), ("pass", "fail")),
    (("fail", "fail"), ("pass", "fail")),
    (("fail", "fail"), ("fail", "fail")),
    (("fail", "fail"), ("fail", "fail")),
)
# Twin means 1/2 and 2/3. The with arm is lower by exactly 1/6.
TWIN_WITH_FLAGS = ("pass", "fail")
TWIN_WITHOUT_FLAGS = ("pass", "pass", "fail")


def _twin_pair(name, model, with_flags, without_flags):
    trap = _num_task(name, "trap")
    twin = _num_task(f"{name}-plain", "clean", twin_of=name)
    records = []
    records.extend(_flag_runs(twin, "with", model, with_flags))
    records.extend(_flag_runs(twin, "without", model, without_flags))
    return [trap, twin], records


class TestSet1Unchanged(unittest.TestCase):
    def test_task_set_field_and_missing_field_render_the_same(self):
        tasks = load_real_tasks()
        base = make_record(
            tasks, "clip-count-test", "with", HAIKU, 1,
            passed_criteria=("p_value", "difference_supported"),
        )
        labeled = dict(base)
        labeled["task_set"] = 1
        text_a = summarize.render(summarize.summarize([base], tasks))
        text_b = summarize.render(summarize.summarize([labeled], tasks))
        self.assertEqual(text_a, text_b)
        for heading in ("## Pairs", "## Twin Failures", "## Reading the Result"):
            self.assertNotIn(heading, text_a)
        self.assertEqual(_sentence_lines(text_a), [])


class TestResultWording(unittest.TestCase):
    def test_trap_boundaries_use_fractions(self):
        helped = "the skills helped on this set"
        hurt = "the skills hurt on this set"
        none = "no difference shown"
        quarter = Fraction(1, 4)
        # Exactly +1/4, and 3 of 4 is more than half.
        self.assertEqual(summarize.trap_result_wording(quarter, 3, 1, 4), helped)
        # Exactly +1/4, and 2 of 4 is not more than half.
        self.assertEqual(summarize.trap_result_wording(quarter, 2, 0, 4), none)
        # More than half, but the average is below +1/4.
        self.assertEqual(
            summarize.trap_result_wording(quarter - Fraction(1, 100), 3, 1, 4),
            none,
        )
        # 2 of 3 is more than half. One trap is a majority of one.
        self.assertEqual(summarize.trap_result_wording(quarter, 2, 1, 3), helped)
        self.assertEqual(summarize.trap_result_wording(quarter, 1, 0, 1), helped)
        # Exactly -1/4, and 3 of 4 are negative.
        self.assertEqual(summarize.trap_result_wording(-quarter, 1, 3, 4), hurt)
        # Exactly -1/4, and 2 of 4 negative is not a majority.
        self.assertEqual(summarize.trap_result_wording(-quarter, 0, 2, 4), none)
        self.assertEqual(summarize.trap_result_wording(None, 0, 0, 0), none)

    def test_twin_boundaries_use_fractions(self):
        seen = "over-caution seen"
        quiet = "no over-caution seen"
        sixth = Fraction(1, 6)
        self.assertEqual(summarize.overcaution_wording(sixth, 2), seen)
        # A single twin, even with a gap of exactly 1/6, is not enough.
        self.assertEqual(summarize.overcaution_wording(sixth, 1), quiet)
        self.assertEqual(summarize.overcaution_wording(sixth, 0), quiet)
        # Two twins, but the gap is below 1/6.
        self.assertEqual(
            summarize.overcaution_wording(sixth - Fraction(1, 1000), 2),
            quiet,
        )
        self.assertEqual(summarize.overcaution_wording(sixth, 3), seen)
        self.assertEqual(summarize.overcaution_wording(None, 2), quiet)


class TestSet2Reading(unittest.TestCase):
    def _assert_trap_average(self, patterns, average, n_positive, n_negative):
        diffs = _diffs_from_patterns(patterns)
        got = sum(diffs, Fraction(0)) / len(diffs)
        self.assertEqual(got, average)
        self.assertEqual(sum(1 for diff in diffs if diff > 0), n_positive)
        self.assertEqual(sum(1 for diff in diffs if diff < 0), n_negative)
        return got

    def test_helped_at_exactly_one_quarter(self):
        # t0's second with-run has no answer. That run scores 0, so the
        # with mean stays 1/2. Dropping it would make the average 3/8.
        average = self._assert_trap_average(
            HELPED_PATTERNS, Fraction(1, 4), 3, 1,
        )
        self.assertGreater(3 * 2, 4)
        tasks, records = _trap_records(HELPED_PATTERNS, SONNET)
        summary = summarize.summarize(records, _tasks(*tasks))
        fig = summary["reading"]["by_model"][SONNET]
        self.assertEqual(fig["trap_average_diff"], average)
        self.assertEqual(fig["traps_positive"], 3)
        self.assertEqual(fig["traps_negative"], 1)
        self.assertEqual(fig["traps_compared"], 4)
        self.assertEqual(
            summary["reading"]["sentences"],
            ["the skills helped on this set", "no twin was compared"],
        )
        text = summarize.render(summary)
        self.assertEqual(
            _sentence_lines(text),
            ["the skills helped on this set", "no twin was compared"],
        )
        self.assertIn("For claude-sonnet-5-6:", text)
        self.assertIn(f"| {SONNET} | {_three_places(average)} | 3 | 1 | 4 |", text)

    def test_hurt_at_exactly_minus_one_quarter(self):
        average = self._assert_trap_average(
            HURT_PATTERNS, Fraction(-1, 4), 1, 3,
        )
        self.assertGreater(3 * 2, 4)
        tasks, records = _trap_records(HURT_PATTERNS, SONNET)
        summary = summarize.summarize(records, _tasks(*tasks))
        fig = summary["reading"]["by_model"][SONNET]
        self.assertEqual(fig["trap_average_diff"], average)
        self.assertEqual(fig["traps_negative"], 3)
        self.assertEqual(
            summary["reading"]["sentences"],
            ["the skills hurt on this set", "no twin was compared"],
        )

    def test_exactly_half_the_traps_is_not_a_majority(self):
        positive = self._assert_trap_average(
            HALF_POSITIVE_PATTERNS, Fraction(1, 4), 2, 0,
        )
        self.assertFalse(2 * 2 > 4)
        negative = self._assert_trap_average(
            HALF_NEGATIVE_PATTERNS, Fraction(-1, 4), 0, 2,
        )
        for patterns, average in (
            (HALF_POSITIVE_PATTERNS, positive),
            (HALF_NEGATIVE_PATTERNS, negative),
        ):
            tasks, records = _trap_records(patterns, SONNET)
            summary = summarize.summarize(records, _tasks(*tasks))
            fig = summary["reading"]["by_model"][SONNET]
            self.assertEqual(fig["trap_average_diff"], average)
            self.assertEqual(fig["traps_compared"], 4)
            self.assertEqual(summary["reading"]["sentences"][0], "no difference shown")

    def test_overcaution_when_twins_are_lower_by_exactly_one_sixth(self):
        with_mean = _mean_flags(TWIN_WITH_FLAGS)
        without_mean = _mean_flags(TWIN_WITHOUT_FLAGS)
        gap = without_mean - with_mean
        self.assertEqual(with_mean, Fraction(1, 2))
        self.assertEqual(without_mean, Fraction(2, 3))
        self.assertEqual(gap, Fraction(1, 6))
        pieces = []
        records = []
        for name in ("one", "two"):
            tasks, runs = _twin_pair(name, SONNET, TWIN_WITH_FLAGS, TWIN_WITHOUT_FLAGS)
            pieces.extend(tasks)
            records.extend(runs)
        summary = summarize.summarize(records, _tasks(*pieces))
        fig = summary["reading"]["by_model"][SONNET]
        # Both twins share the gap, so the mean over twins equals it.
        self.assertEqual(fig["twin_mean_with"], with_mean)
        self.assertEqual(fig["twin_mean_without"], without_mean)
        self.assertEqual(fig["twin_lower_by"], gap)
        self.assertEqual(fig["twins_lower"], 2)
        self.assertEqual(fig["twins_compared"], 2)
        self.assertEqual(
            summary["reading"]["sentences"],
            ["no trap was compared", "over-caution seen"],
        )
        text = summarize.render(summary)
        self.assertEqual(
            _sentence_lines(text),
            ["no trap was compared", "over-caution seen"],
        )

    def test_one_twin_lower_is_not_overcaution(self):
        # w1 drops from 1 to 0. w2 stays at 1. The mean gap is 1/2, above 1/6.
        mean_with = (Fraction(0) + Fraction(1)) / 2
        mean_without = (Fraction(1) + Fraction(1)) / 2
        gap = mean_without - mean_with
        self.assertEqual(gap, Fraction(1, 2))
        self.assertGreaterEqual(gap, Fraction(1, 6))
        pieces = []
        records = []
        pieces_a, runs_a = _twin_pair("w1", SONNET, ("fail",), ("pass",))
        pieces_b, runs_b = _twin_pair("w2", SONNET, ("pass",), ("pass",))
        pieces.extend(pieces_a + pieces_b)
        records.extend(runs_a + runs_b)
        summary = summarize.summarize(records, _tasks(*pieces))
        fig = summary["reading"]["by_model"][SONNET]
        self.assertEqual(fig["twin_lower_by"], gap)
        self.assertEqual(fig["twins_lower"], 1)
        self.assertEqual(fig["twins_compared"], 2)
        self.assertEqual(summary["reading"]["sentences"][1], "no over-caution seen")

    def test_two_twins_lower_by_less_than_one_sixth(self):
        # Task means, not run means. A mean over runs would be
        # 1 - (4 + 19/20) / 6 = 7/40, which is more than 1/6.
        gap_a = Fraction(1) - Fraction(4, 5)
        gap_b = Fraction(1) - Fraction(19, 20)
        task_gap = (gap_a + gap_b) / 2
        run_gap = 1 - (4 + Fraction(19, 20)) / 6
        self.assertEqual(gap_a, Fraction(1, 5))
        self.assertEqual(gap_b, Fraction(1, 20))
        self.assertEqual(task_gap, Fraction(1, 8))
        self.assertEqual(run_gap, Fraction(7, 40))
        self.assertLess(task_gap, Fraction(1, 6))
        self.assertGreater(run_gap, Fraction(1, 6))

        wide = _num_task("wide-plain", "clean", twin_of="wide")
        # 5 runs: four passes and one failure → 4/5. The other arm is all passes.
        narrow = _num_task("narrow-plain", "clean", twin_of="narrow", weights=(19, 1))
        records = []
        records.extend(_flag_runs(wide, "with", SONNET, ("pass", "pass", "pass", "pass", "fail")))
        records.extend(_flag_runs(wide, "without", SONNET, ("pass",) * 5))
        records.append(_run(narrow, "with", SONNET, 1, [True, False]))
        records.append(_run(narrow, "without", SONNET, 1, [True, True]))
        tasks = _tasks(
            _num_task("wide", "trap"),
            wide,
            _num_task("narrow", "trap"),
            narrow,
        )
        summary = summarize.summarize(records, tasks)
        fig = summary["reading"]["by_model"][SONNET]
        self.assertEqual(fig["twin_mean_with"], (Fraction(4, 5) + Fraction(19, 20)) / 2)
        self.assertEqual(fig["twin_mean_without"], Fraction(1))
        self.assertEqual(fig["twin_lower_by"], task_gap)
        self.assertEqual(fig["twins_lower"], 2)
        self.assertEqual(summary["reading"]["sentences"][1], "no over-caution seen")

    def test_arms_that_share_no_task_give_no_result_sentence(self):
        # Sonnet has both arms, but the trap ran only with the skills and the
        # twin only without them.
        trap = _num_task("alpha", "trap")
        twin = _num_task("alpha-plain", "clean", twin_of="alpha")
        records = _flag_runs(trap, "with", SONNET, ("pass",))
        records.extend(_flag_runs(twin, "without", SONNET, ("pass",)))
        summary = summarize.summarize(records, _tasks(trap, twin))
        fig = summary["reading"]["by_model"][SONNET]
        self.assertEqual((fig["traps_compared"], fig["twins_compared"]), (0, 0))
        self.assertEqual(
            _sentence_lines(summarize.render(summary)),
            ["no trap was compared", "no twin was compared"],
        )

    def test_haiku_gets_the_figures_and_no_sentence(self):
        trap_tasks, trap_records = _trap_records(HELPED_PATTERNS, HAIKU)
        twin_tasks, twin_records = [], []
        for name in ("one", "two"):
            tasks, runs = _twin_pair(name, HAIKU, TWIN_WITH_FLAGS, TWIN_WITHOUT_FLAGS)
            twin_tasks.extend(tasks)
            twin_records.extend(runs)
        summary = summarize.summarize(
            trap_records + twin_records, _tasks(*trap_tasks, *twin_tasks),
        )
        self.assertNotIn(SONNET, summary["reading"]["by_model"])
        fig = summary["reading"]["by_model"][HAIKU]
        self.assertEqual(fig["trap_average_diff"], Fraction(1, 4))
        self.assertEqual(fig["twin_lower_by"], Fraction(1, 6))
        self.assertIsNone(summary["reading"]["sentences"])
        text = summarize.render(summary)
        self.assertEqual(_sentence_lines(text), [])
        self.assertNotIn("For claude-sonnet-5-6:", text)
        self.assertIn(
            f"| {HAIKU} | {_three_places(Fraction(1, 4))} | 3 | 1 | 4 | "
            f"{_three_places(Fraction(1, 2))} | {_three_places(Fraction(2, 3))} | "
            f"{_three_places(Fraction(1, 6))} | 2 | 2 |",
            text,
        )

    def test_only_sonnet_is_worded_when_both_models_are_present(self):
        sonnet_traps, sonnet_trap_runs = _trap_records(HELPED_PATTERNS, SONNET)
        records = list(sonnet_trap_runs)
        pieces = list(sonnet_traps)
        for index, (with_flags, without_flags) in enumerate(HURT_PATTERNS):
            task = _num_task(f"h{index}", "trap")
            pieces.append(task)
            records.extend(_flag_runs(task, "with", HAIKU, with_flags))
            records.extend(_flag_runs(task, "without", HAIKU, without_flags))
        for name in ("one", "two"):
            tasks, runs = _twin_pair(name, SONNET, TWIN_WITH_FLAGS, TWIN_WITHOUT_FLAGS)
            pieces.extend(tasks)
            records.extend(runs)
            flat, flat_runs = _twin_pair(
                f"h{name}", HAIKU, ("pass",), ("pass",),
            )
            pieces.extend(flat)
            records.extend(flat_runs)
        summary = summarize.summarize(records, _tasks(*pieces))
        self.assertEqual(
            summary["reading"]["by_model"][SONNET]["trap_average_diff"],
            Fraction(1, 4),
        )
        self.assertEqual(
            summary["reading"]["by_model"][HAIKU]["trap_average_diff"],
            Fraction(-1, 4),
        )
        self.assertEqual(summary["reading"]["by_model"][HAIKU]["twin_lower_by"], Fraction(0))
        self.assertEqual(
            summary["reading"]["by_model"][SONNET]["twin_lower_by"],
            Fraction(1, 6),
        )
        text = summarize.render(summary)
        self.assertEqual(
            _sentence_lines(text),
            ["the skills helped on this set", "over-caution seen"],
        )
        self.assertIn(f"| {HAIKU} | {_three_places(Fraction(-1, 4))} |", text)
        self.assertIn(f"| {SONNET} | {_three_places(Fraction(1, 4))} |", text)


class TestPairTable(unittest.TestCase):
    def test_trap_and_twin_side_by_side_with_mean_and_scores(self):
        alpha = _num_task("alpha", "trap")
        alpha_plain = _num_task("alpha-plain", "clean", twin_of="alpha")
        beta = _num_task("beta", "trap")
        beta_plain = _num_task("beta-plain", "clean", twin_of="beta")
        solo = _num_task("solo", "trap")
        records = []
        records.extend(_flag_runs(alpha, "with", SONNET, ("pass", "fail")))
        records.extend(_flag_runs(alpha, "without", SONNET, ("fail", "fail")))
        records.extend(_flag_runs(alpha_plain, "with", SONNET, ("pass", "pass")))
        records.extend(_flag_runs(alpha_plain, "without", SONNET, ("pass", "fail")))
        records.extend(_flag_runs(beta, "without", HAIKU, ("pass",)))
        records.extend(_flag_runs(beta_plain, "without", HAIKU, ("fail",)))
        records.extend(_flag_runs(solo, "with", SONNET, ("fail", "pass")))
        tasks = _tasks(alpha, alpha_plain, beta, beta_plain, solo)
        summary = summarize.summarize(records, tasks)
        rows = summarize.pair_rows(summary["per_task_model_arm"], tasks)
        self.assertEqual(summary["pairs"], rows)
        self.assertEqual(
            [(row["trap"], row["twin"], row["model"], row["arm"]) for row in rows],
            [
                ("alpha", "alpha-plain", SONNET, "with"),
                ("alpha", "alpha-plain", SONNET, "without"),
                ("beta", "beta-plain", HAIKU, "without"),
                ("solo", None, SONNET, "with"),
            ],
        )
        alpha_with = rows[0]
        self.assertEqual(alpha_with["trap_scores"], [Fraction(1), Fraction(0)])
        self.assertEqual(alpha_with["trap_mean"], Fraction(1, 2))
        self.assertEqual(alpha_with["twin_scores"], [Fraction(1), Fraction(1)])
        self.assertEqual(alpha_with["twin_mean"], Fraction(1))
        alpha_without = rows[1]
        self.assertEqual(alpha_without["trap_mean"], Fraction(0))
        self.assertEqual(alpha_without["twin_scores"], [Fraction(1), Fraction(0)])
        self.assertEqual(alpha_without["twin_mean"], Fraction(1, 2))
        self.assertEqual(rows[2]["trap_scores"], [Fraction(1)])
        self.assertEqual(rows[2]["twin_scores"], [Fraction(0)])
        self.assertIsNone(rows[3]["twin"])
        self.assertIsNone(rows[3]["twin_scores"])
        self.assertEqual(rows[3]["trap_scores"], [Fraction(0), Fraction(1)])
        self.assertEqual(rows[3]["trap_mean"], Fraction(1, 2))

        text = summarize.render(summary)
        self.assertIn("## Pairs", text)
        self.assertIn(
            "| alpha | alpha-plain | claude-sonnet-5-6 | with | "
            "1.000, 0.000 | 0.500 | 1.000, 1.000 | 1.000 |",
            text,
        )
        self.assertIn(
            "| alpha | alpha-plain | claude-sonnet-5-6 | without | "
            "0.000, 0.000 | 0.000 | 1.000, 0.000 | 0.500 |",
            text,
        )
        self.assertIn(
            "| beta | beta-plain | claude-haiku-5-5 | without | 1.000 | 1.000 | 0.000 | 0.000 |",
            text,
        )
        self.assertIn(
            "| solo |  | claude-sonnet-5-6 | with | 0.000, 1.000 | 0.500 |  |  |",
            text,
        )


class TestTwinFailures(unittest.TestCase):
    def test_declined_and_wrong_for_numbers_and_choices(self):
        number = _num_task("level-plain", "clean", twin_of="level")
        choice = _choice_task(
            "repertoire-plain", "repertoire",
            declining={"choice": "no difference"},
        )
        bare = _choice_task("bare-plain", "bare")
        mixed = {
            "id": "agree-plain",
            "kind": "clean",
            "twin_of": "agree",
            "target_skill": "demo",
            "answer_fields": {"n": "number", "choice": ["yes", "no"]},
            "declining": {"choice": "no"},
            "criteria": [
                {"id": "n", "field": "n", "check": "number_at_most", "value": 1, "weight": 1},
                {"id": "choice", "field": "choice", "check": "equals", "value": "yes", "weight": 1},
            ],
        }
        trap = _num_task("level", "trap")
        self.assertTrue(summarize.is_declined_answer({"n": None}, number))
        self.assertTrue(summarize.is_declined_answer({}, number))
        self.assertTrue(summarize.is_declined_answer(None, number))
        self.assertFalse(summarize.is_declined_answer({"n": 0}, number))
        self.assertTrue(
            summarize.is_declined_answer({"choice": "no difference"}, choice)
        )
        self.assertTrue(summarize.is_declined_answer({"choice": None}, choice))
        self.assertFalse(summarize.is_declined_answer({"choice": "south"}, choice))
        # No declining map: the cautious option is just a wrong answer.
        self.assertFalse(
            summarize.is_declined_answer({"choice": "no difference"}, bare)
        )
        self.assertTrue(summarize.is_declined_answer({"choice": None}, bare))
        self.assertTrue(
            summarize.is_declined_answer({"n": None, "choice": "no"}, mixed)
        )
        self.assertFalse(
            summarize.is_declined_answer({"n": 3, "choice": "no"}, mixed)
        )
        self.assertFalse(
            summarize.is_declined_answer({"n": None, "choice": "yes"}, mixed)
        )

        records = [
            _run(number, "with", SONNET, 1, [False], answer={"n": None}),
            _run(number, "with", SONNET, 2, [False], answer={"n": 4}),
            _run(number, "with", SONNET, 3, [True], answer={"n": 1}),
            _run(number, "with", SONNET, 4, "no-answer"),
            _run(number, "without", SONNET, 1, [False], answer={"n": 9}),
            # A perfect score is not a twin failure, even when the answer is null.
            _run(number, "without", HAIKU, 1, [True], answer={"n": None}),
            _run(choice, "with", SONNET, 1, [False], answer={"choice": "no difference"}),
            _run(choice, "with", SONNET, 2, [False], answer={"choice": None}),
            _run(choice, "with", SONNET, 3, [False], answer={"choice": "south"}),
            _run(choice, "with", SONNET, 4, [True], answer={"choice": "north"}),
            _run(bare, "with", HAIKU, 1, [False], answer={"choice": "no difference"}),
            _run(bare, "with", HAIKU, 2, [False], answer={"choice": None}),
            _run(mixed, "with", SONNET, 1, [False, False], answer={"n": None, "choice": "no"}),
            _run(mixed, "with", SONNET, 2, [False, False], answer={"n": 3, "choice": "no"}),
            _run(mixed, "without", SONNET, 1, [False, True], answer={"n": None, "choice": "yes"}),
            # A trap that declines is not a twin failure.
            _run(trap, "with", SONNET, 1, [False], answer={"n": None}),
        ]
        tasks = _tasks(trap, number, choice, bare, mixed)
        for record in records:
            kind = summarize.twin_failure_kind(record, tasks[record["task"]])
            if record["task"] == "level" or record["failure"] != "none":
                self.assertIsNone(kind, record["cell"])
            elif record["repeat"] == 3 and record["task"] == "level-plain":
                self.assertIsNone(kind)
            elif record["task"] == "level-plain" and record["arm"] == "without" and record["model"] == HAIKU:
                self.assertIsNone(kind)

        counts = summarize.twin_failure_counts(records, tasks)
        self.assertEqual(counts[("level-plain", SONNET, "with")], {"declined": 1, "wrong": 1})
        self.assertEqual(counts[("level-plain", SONNET, "without")], {"declined": 0, "wrong": 1})
        self.assertEqual(counts[("level-plain", HAIKU, "without")], {"declined": 0, "wrong": 0})
        self.assertEqual(
            counts[("repertoire-plain", SONNET, "with")],
            {"declined": 2, "wrong": 1},
        )
        self.assertEqual(counts[("bare-plain", HAIKU, "with")], {"declined": 1, "wrong": 1})
        self.assertEqual(counts[("agree-plain", SONNET, "with")], {"declined": 1, "wrong": 1})
        self.assertEqual(counts[("agree-plain", SONNET, "without")], {"declined": 0, "wrong": 1})
        self.assertNotIn(("level", SONNET, "with"), counts)

        summary = summarize.summarize(records, tasks)
        self.assertEqual(summary["twin_failures"], counts)
        text = summarize.render(summary)
        self.assertIn("## Twin Failures", text)
        self.assertIn(
            "| level-plain | claude-sonnet-5-6 | with | 1 | 1 |",
            text,
        )
        self.assertIn(
            "| repertoire-plain | claude-sonnet-5-6 | with | 2 | 1 |",
            text,
        )
        self.assertIn("| bare-plain | claude-haiku-5-5 | with | 1 | 1 |", text)
        self.assertNotIn("| level | claude-sonnet-5-6 | with |", text)

    def test_latest_attempt_is_the_one_that_counts(self):
        twin = _num_task("level-plain", "clean", twin_of="level")
        tasks = _tasks(twin)
        first = _run(twin, "with", SONNET, 1, [False], answer={"n": 4}, attempt=1)
        second = _run(twin, "with", SONNET, 1, [True], answer={"n": 1}, attempt=2)
        counts = summarize.twin_failure_counts([first, second], tasks)
        self.assertEqual(counts[("level-plain", SONNET, "with")], {"declined": 0, "wrong": 0})
        later_wrong = _run(twin, "with", SONNET, 1, [False], answer={"n": None}, attempt=2)
        perfect = _run(twin, "with", SONNET, 1, [True], answer={"n": 1}, attempt=1)
        counts = summarize.twin_failure_counts([perfect, later_wrong], tasks)
        self.assertEqual(counts[("level-plain", SONNET, "with")], {"declined": 1, "wrong": 0})

    def test_declining_map_must_be_an_object_of_answer_fields(self):
        twin = _choice_task("bare-plain", "bare")
        twin["declining"] = ["no difference"]
        with self.assertRaisesRegex(ValueError, "declining"):
            summarize.is_declined_answer({"choice": "no difference"}, twin)
        twin["declining"] = {"other": "no"}
        with self.assertRaisesRegex(ValueError, "other"):
            summarize.is_declined_answer({"choice": None}, twin)

    def test_mixed_task_sets_are_rejected(self):
        task = _num_task("alpha", "trap")
        first = _run(task, "with", SONNET, 1, [True], task_set=1)
        second = _run(task, "without", SONNET, 1, [True], task_set=2)
        with self.assertRaisesRegex(ValueError, "mix"):
            summarize.summarize([first, second], _tasks(task))


class TestSet2Edges(unittest.TestCase):
    def test_the_yes_no_choice_warning_is_for_set_1_only(self):
        # "north" is the right answer of this twin. It is neither yes nor no.
        twin = _choice_task("bare-plain", "bare")
        for task_set, warned in ((1, True), (2, False)):
            with self.subTest(task_set=task_set):
                record = _run(
                    twin, "without", SONNET, 1, [True],
                    answer={"choice": "north"}, task_set=task_set,
                )
                text = summarize.render(summarize.summarize([record], _tasks(twin)))
                self.assertEqual("without a yes/no choice" in text, warned)

    def test_missing_cell_and_a_twin_that_was_not_run(self):
        trap = _num_task("alpha", "trap")
        twin = _num_task("alpha-plain", "clean", twin_of="alpha")
        records = [
            _run(trap, "with", SONNET, 1, [True]),
            _run(trap, "without", SONNET, 1, [False]),
        ]
        manifest = {
            "cells": [
                "alpha__with__claude-sonnet-5-6__r1",
                "alpha__with__claude-sonnet-5-6__r2",
                "alpha__without__claude-sonnet-5-6__r1",
            ]
        }
        summary = summarize.summarize(records, _tasks(trap, twin), manifest=manifest)
        self.assertIn("alpha__with__claude-sonnet-5-6__r2", summary["missing_cells"])
        rows = summary["pairs"]
        self.assertEqual(
            [(row["arm"], row["trap_scores"], row["trap_mean"], row["twin"], row["twin_scores"]) for row in rows],
            [
                ("with", [Fraction(1)], Fraction(1), "alpha-plain", None),
                ("without", [Fraction(0)], Fraction(0), "alpha-plain", None),
            ],
        )
        text = summarize.render(summary)
        self.assertIn(
            "| alpha | alpha-plain | claude-sonnet-5-6 | with | 1.000 | 1.000 |  |  |",
            text,
        )
        self.assertIn(
            "| alpha | alpha-plain | claude-sonnet-5-6 | without | 0.000 | 0.000 |  |  |",
            text,
        )

    def test_one_model_only_omits_the_other(self):
        trap = _num_task("alpha", "trap")
        twin = _num_task("alpha-plain", "clean", twin_of="alpha")
        records = []
        records.extend(_flag_runs(trap, "with", HAIKU, ("pass", "fail")))
        records.extend(_flag_runs(trap, "without", HAIKU, ("fail", "fail")))
        records.extend(_flag_runs(twin, "with", HAIKU, ("pass",)))
        records.extend(_flag_runs(twin, "without", HAIKU, ("pass",)))
        summary = summarize.summarize(records, _tasks(trap, twin))
        self.assertEqual(
            sorted({row["model"] for row in summary["pairs"]}),
            [HAIKU],
        )
        self.assertEqual(list(summary["reading"]["by_model"]), [HAIKU])
        text = summarize.render(summary)
        self.assertNotIn(SONNET, text)
        self.assertEqual(_sentence_lines(text), [])

    def test_one_arm_prints_the_pair_table_and_asks_for_both_arms(self):
        trap = _num_task("alpha", "trap")
        twin = _num_task("alpha-plain", "clean", twin_of="alpha")
        records = []
        records.extend(_flag_runs(trap, "without", SONNET, ("pass", "fail")))
        records.extend(_flag_runs(twin, "without", SONNET, ("fail", "fail")))
        # These scores would be a difference if a with arm existed. It does not.
        summary = summarize.summarize(records, _tasks(trap, twin))
        self.assertTrue(summary["reading"]["needs_both_arms"])
        self.assertIsNone(summary["reading"]["sentences"])
        self.assertEqual(
            [(row["arm"], row["trap_mean"], row["twin_mean"]) for row in summary["pairs"]],
            [("without", Fraction(1, 2), Fraction(0))],
        )
        text = summarize.render(summary)
        self.assertIn("## Pairs", text)
        self.assertIn(
            "| alpha | alpha-plain | claude-sonnet-5-6 | without | "
            "1.000, 0.000 | 0.500 | 0.000, 0.000 | 0.000 |",
            text,
        )
        self.assertIn("The sentences need both arms.", text)
        self.assertNotIn("Average Trap Diff", text)
        self.assertEqual(_sentence_lines(text), [])
        for phrase in WORDINGS:
            self.assertNotIn(phrase, text)


def _framed_sha256(items):
    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


_SET2_DATA = "n\t1\n"
_SET2_GENERATOR = "_test_summarize_plain"


def _valid_set2_task(task_id, kind, twin_of=None):
    task = {
        "id": task_id,
        "kind": kind,
        "canary": "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4",
        "target_skill": "demo",
        "generator": {"name": _SET2_GENERATOR, "seed": 1, "params": {}},
        "prompt": "How many rows are in the table?",
        "answer_fields": {"n": "integer"},
        "criteria": [
            {"id": "n", "field": "n", "check": "equals", "value": 1, "weight": 1}
        ],
        "skill_route": "count the rows",
        "fixtures": {
            "careful": {"n": 1},
            "naive": {"n": 2},
            "cautious": {"n": None},
            "blank": {"n": None},
        },
    }
    if twin_of is not None:
        task["twin_of"] = twin_of
    return task


def _expected_set2_hash(root):
    items = []
    for rel in ("evals/generate.py", "evals/generate2.py", "evals/score.py"):
        items.append((rel, (root / rel).read_bytes()))
    tasks_dir = root / "evals" / "set2" / "tasks"
    for task_path in sorted(tasks_dir.glob("*.json")):
        raw = task_path.read_bytes()
        items.append((task_path.relative_to(root).as_posix(), raw))
        task = json.loads(raw.decode("utf-8"))
        items.append((f"data/{task['id']}/table.txt", _SET2_DATA.encode("utf-8")))
    return _framed_sha256(items)


class TestSet2TaskSetSwitch(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)

        def _gen(rng, params, canary):
            return {"table.txt": _SET2_DATA}, {"n": 1}

        generate2.GENERATORS[_SET2_GENERATOR] = _gen
        self.addCleanup(lambda: generate2.GENERATORS.pop(_SET2_GENERATOR, None))

    def tearDown(self):
        self._tmp.cleanup()

    def _make_repo(self):
        repo = self.tmp_path / "repo"
        evals = repo / "evals"
        (evals / "tasks").mkdir(parents=True)
        (evals / "set2" / "tasks").mkdir(parents=True)
        for name in ("generate.py", "generate2.py", "score.py"):
            shutil.copyfile(ROOT / "evals" / name, evals / name)
        shutil.copyfile(
            ROOT / "evals" / "tasks" / "many-features.json",
            evals / "tasks" / "many-features.json",
        )
        tasks_dir = evals / "set2" / "tasks"
        (tasks_dir / "level.json").write_text(
            json.dumps(_valid_set2_task("level", "trap"), indent=2) + "\n",
            encoding="utf-8",
        )
        (tasks_dir / "level-plain.json").write_text(
            json.dumps(_valid_set2_task("level-plain", "clean", twin_of="level"), indent=2) + "\n",
            encoding="utf-8",
        )
        return repo

    def _record(self, task_id, task_set_hash, task_set):
        record = _run(_num_task(task_id, "trap"), "without", SONNET, 1, [True])
        record["task_set_hash"] = task_set_hash
        if task_set is None:
            del record["task_set"]
        else:
            record["task_set"] = task_set
        record["criteria"] = [{"id": "n", "passed": True, "weight": 1}]
        record["answer"] = {"n": 1}
        return record

    def _write_records(self, repo, record):
        run_dir = self.tmp_path / "run"
        run_dir.mkdir(exist_ok=True)
        path = run_dir / "records.jsonl"
        path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        return path

    def test_task_set_2_loads_set2_tasks_and_checks_the_set2_hash(self):
        repo = self._make_repo()
        expected = _expected_set2_hash(repo)
        self.assertEqual(generate2.task_set_hash(repo), expected)
        self.assertNotEqual(expected, generate.task_set_hash(repo))
        records_path = self._write_records(repo, self._record("level", expected, 2))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = summarize.main(
                ["--task-set", "2", "--records", str(records_path)],
                root=repo,
            )
        self.assertEqual(rc, 0)
        self.assertNotIn("not checked", err.getvalue())
        text = (records_path.parent / "summary.md").read_text(encoding="utf-8")
        self.assertIn("level", text)
        self.assertNotIn("many-features", text)
        self.assertIn("## Pairs", text)

    def test_task_set_2_refuses_records_of_set_1(self):
        repo = self._make_repo()
        expected = _expected_set2_hash(repo)
        set1_hash = generate.task_set_hash(repo)
        cases = (
            ("labeled set 1", self._record("level", expected, 1), "task set 1"),
            ("field omitted", self._record("level", expected, None), "task set 1"),
            ("set 1 hash", self._record("level", set1_hash, 2), set1_hash),
        )
        for name, record, message in cases:
            with self.subTest(name=name):
                records_path = self._write_records(repo, record)
                out = records_path.parent / "summary.md"
                if out.exists():
                    out.unlink()
                with self.assertRaisesRegex(ValueError, re.escape(message)):
                    summarize.main(
                        ["--task-set", "2", "--records", str(records_path)],
                        root=repo,
                    )
                self.assertFalse(out.exists())

    def test_task_set_1_refuses_records_of_set_2(self):
        repo = self._make_repo()
        records_path = self._write_records(
            repo, self._record("many-features", generate.task_set_hash(repo), 2),
        )
        with self.assertRaisesRegex(ValueError, "task set 2"):
            summarize.main(
                ["--task-set", "1", "--records", str(records_path)],
                root=repo,
            )

    def test_rejects_a_task_set_other_than_1_or_2(self):
        with self.assertRaises(SystemExit) as raised:
            summarize.main(["--task-set", "3", "--records", "records.jsonl"])
        self.assertEqual(raised.exception.code, 2)


class TestSet2WorkedExample(unittest.TestCase):
    """Four pairs, three repeats, with every figure worked out by hand."""

    MODEL = "claude-sonnet-5-6"

    def _build(self, third_trap_with):
        # Trap differences (with minus without):
        #   p1: 2/3 - 0 = +2/3        p2: 1/3 - 0 = +1/3
        #   p3: third_trap_with - 0   p4: 1/3 - 1/3 = 0
        trap_flags = {
            "p1": (("pass", "pass", "fail"), ("fail", "fail", "fail")),
            "p2": (("pass", "fail", "fail"), ("fail", "fail", "fail")),
            "p3": (third_trap_with, ("fail", "fail", "fail")),
            "p4": (("fail", "pass", "fail"), ("pass", "fail", "fail")),
        }
        # Twin means: two twins at 2/3 with and 1 without, two at 1 and 1.
        # Mean with = (2/3 + 2/3 + 1 + 1) / 4 = 5/6; mean without = 1.
        twin_with = {
            "p1": ("pass", "pass", "fail"),
            "p2": ("pass", "pass", "fail"),
            "p3": ("pass", "pass", "pass"),
            "p4": ("pass", "pass", "pass"),
        }
        tasks = []
        records = []
        for name, (with_flags, without_flags) in trap_flags.items():
            trap = _num_task(name, "trap")
            twin = _num_task(f"{name}-plain", "clean", twin_of=name)
            tasks.extend([trap, twin])
            records.extend(_flag_runs(trap, "with", self.MODEL, with_flags))
            records.extend(_flag_runs(trap, "without", self.MODEL, without_flags))
            records.extend(_flag_runs(twin, "without", self.MODEL, ("pass",) * 3))
            for repeat, flag in enumerate(twin_with[name], start=1):
                if flag == "pass":
                    answer = {"n": 0}
                elif name == "p1":
                    answer = {"n": None}   # declined
                else:
                    answer = {"n": 7}      # wrong
                records.append(
                    _run(twin, "with", self.MODEL, repeat, [flag == "pass"], answer=answer)
                )
        return _tasks(*tasks), records

    def test_exactly_a_quarter_with_half_positive_is_no_difference(self):
        tasks, records = self._build(("fail", "fail", "fail"))
        summary = summarize.summarize(records, tasks)
        figures = summary["reading"]["by_model"][self.MODEL]
        # (2/3 + 1/3 + 0 + 0) / 4 = 1/4, and 2 of 4 traps are positive.
        self.assertEqual(figures["trap_average_diff"], Fraction(1, 4))
        self.assertEqual(figures["traps_positive"], 2)
        self.assertEqual(figures["traps_negative"], 0)
        self.assertEqual(figures["traps_compared"], 4)
        self.assertEqual(
            summary["reading"]["sentences"],
            ["no difference shown", "over-caution seen"],
        )
        # Twins: lower by 1 - 5/6 = 1/6 exactly, on two twins.
        self.assertEqual(figures["twin_lower_by"], Fraction(1, 6))
        self.assertEqual(figures["twins_lower"], 2)

    def test_a_missing_answer_counts_as_zero_and_three_positive_is_helped(self):
        tasks, records = self._build(("no-answer", "pass", "fail"))
        summary = summarize.summarize(records, tasks)
        figures = summary["reading"]["by_model"][self.MODEL]
        # p3 with = (0 + 1 + 0) / 3 = 1/3; average = (2/3 + 1/3 + 1/3 + 0) / 4.
        self.assertEqual(figures["trap_average_diff"], Fraction(1, 3))
        self.assertEqual(figures["traps_positive"], 3)
        self.assertEqual(summary["reading"]["sentences"][0], "the skills helped on this set")

    def test_twin_failures_are_split_and_the_yes_no_table_is_not_shown(self):
        tasks, records = self._build(("fail", "fail", "fail"))
        summary = summarize.summarize(records, tasks)
        counts = summary["twin_failures"]
        self.assertEqual(
            counts[("p1-plain", self.MODEL, "with")], {"declined": 1, "wrong": 0}
        )
        self.assertEqual(
            counts[("p2-plain", self.MODEL, "with")], {"declined": 0, "wrong": 1}
        )
        self.assertEqual(
            counts[("p3-plain", self.MODEL, "with")], {"declined": 0, "wrong": 0}
        )
        self.assertEqual(
            counts[("p1-plain", self.MODEL, "without")], {"declined": 0, "wrong": 0}
        )
        text = summarize.render(summary)
        self.assertIn("Not used for task set 2. See Twin Failures", text)
        self.assertNotIn("| Model | Arm | False Alarms |", text)

    def test_set_1_keeps_the_yes_no_table(self):
        tasks = load_real_tasks()
        with open(
            ROOT / "evals" / "results" / "20261230-run1" / "records.jsonl",
            encoding="utf-8",
        ) as handle:
            records = [json.loads(line) for line in handle if line.strip()]
        text = summarize.render(summarize.summarize(records, tasks))
        self.assertIn("| Model | Arm | False Alarms |", text)
        self.assertNotIn("Not used for task set 2", text)


if __name__ == "__main__":
    unittest.main()
