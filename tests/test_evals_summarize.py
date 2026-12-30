import json
import random
import re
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


if __name__ == "__main__":
    unittest.main()
