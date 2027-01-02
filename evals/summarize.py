"""Summarize skill-effect evaluation records into metrics and Markdown.

Usage:
    python3 evals/summarize.py --records RUN/records.jsonl \\
        [--task-set 1|2] [--manifest RUN/manifest.json] \\
        [--tasks-dir DIR] [--out RUN/summary.md]

``--task-set`` selects set 1 (evals/tasks) or set 2 (evals/set2/tasks).
The default is 1. Set 2 adds a pair table, twin failures, and the fixed
wording of the measurement. Set 1 rendering is unchanged.
"""

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

DEFAULT_TASK_SET = 1
SONNET_MODEL = "claude-sonnet-5-6"
KINDS = ("trap", "clean")
FAILURE_CLASSES = (
    "none",
    "no-answer",
    "bad-answer",
    "timeout",
    "budget",
    "agent-error",
)


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _to_fraction(value):
    return Fraction(str(value))


def _mean_fractions(values):
    if not values:
        return None
    return sum(values, Fraction(0)) / len(values)


def _cell_id(record):
    cid = record.get("cell")
    if isinstance(cid, str) and cid:
        return cid
    return f"{record['task']}__{record['arm']}__{record['model']}__r{record['repeat']}"


def _cell_sort_key(cid):
    parts = cid.split("__")
    if len(parts) == 4 and parts[3].startswith("r") and parts[3][1:].isdigit():
        return (parts[0], parts[2], parts[1], int(parts[3][1:]), cid)
    return ("", "", "", 0, cid)


def _record_sort_key(record):
    return (
        record["task"],
        record["model"],
        record["arm"],
        int(record["repeat"]),
        _cell_id(record),
    )


def _normalize_tasks(tasks):
    if isinstance(tasks, dict):
        return tasks
    return {t["id"]: t for t in tasks}


def run_score(record):
    """Recompute exact Fraction score from criteria; 0 when failure != 'none'."""
    if record.get("failure") != "none":
        return Fraction(0)
    criteria = record.get("criteria") or []
    total_weight = sum((_to_fraction(c["weight"]) for c in criteria), Fraction(0))
    if total_weight == 0:
        return Fraction(0)
    passed_weight = sum(
        (_to_fraction(c["weight"]) for c in criteria if c.get("passed") is True),
        Fraction(0),
    )
    return passed_weight / total_weight


def _select_latest_attempts(records):
    by_cell = {}
    for rec in records:
        cid = _cell_id(rec)
        by_cell.setdefault(cid, []).append(rec)

    n_reruns = sum(1 for group in by_cell.values() if len(group) > 1)
    selected = []
    for group in by_cell.values():
        best = max(
            group,
            key=lambda r: (
                int(r.get("attempt", 0)),
                json.dumps(r, sort_keys=True, ensure_ascii=False),
            ),
        )
        selected.append(best)
    selected.sort(key=_record_sort_key)
    return selected, n_reruns


def _outside_kind(entry):
    if isinstance(entry, dict):
        return str(entry.get("kind", "unknown"))
    return str(entry)


def _stability_signature(record):
    if record.get("failure") != "none":
        return ("failed",)
    crit_pairs = tuple(
        sorted((c["id"], bool(c.get("passed"))) for c in (record.get("criteria") or []))
    )
    return ("completed", crit_pairs)


def _coverage_stats(group, tasks_map):
    n_runs = len(group)
    if n_runs == 0:
        return {
            "n_runs": 0,
            "target_loaded_count": 0,
            "target_loaded_share": None,
            "helper_run_count": 0,
            "helper_run_share": None,
            "any_skill_loaded_count": 0,
            "any_skill_loaded_share": None,
        }
    target_loaded = 0
    helper_run = 0
    any_loaded = 0
    for rec in group:
        target = tasks_map[rec["task"]]["target_skill"]
        loaded = rec.get("skills_loaded") or []
        helpers = rec.get("helpers_run") or []
        if target in loaded:
            target_loaded += 1
        if target in helpers:
            helper_run += 1
        if any(name != "skill-unknown" for name in loaded):
            any_loaded += 1
    return {
        "n_runs": n_runs,
        "target_loaded_count": target_loaded,
        "target_loaded_share": Fraction(target_loaded, n_runs),
        "helper_run_count": helper_run,
        "helper_run_share": Fraction(helper_run, n_runs),
        "any_skill_loaded_count": any_loaded,
        "any_skill_loaded_share": Fraction(any_loaded, n_runs),
    }


def _scored_fields(task):
    fields = []
    seen = set()
    for criterion in task.get("criteria") or []:
        field = criterion.get("field")
        if isinstance(field, str) and field not in seen:
            seen.add(field)
            fields.append(field)
    return fields


def _declining_map(task):
    raw = task.get("declining")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(
            "task 'declining' must be an object mapping field names to values"
        )
    known = set(task.get("answer_fields") or ())
    known.update(_scored_fields(task))
    for key in raw:
        if key not in known:
            raise ValueError(f"declining field {key!r} is not an answer field")
    return raw


def is_declined_answer(answer, task):
    """True when every scored field is null or that field's declining option.

    A task without a ``declining`` map has no declining option. A missing
    answer is null on every field.
    """
    declining = _declining_map(task)
    if not isinstance(answer, dict):
        return True
    for field in _scored_fields(task):
        value = answer.get(field, None)
        if value is None:
            continue
        if field in declining and value == declining[field]:
            continue
        return False
    return True


def twin_failure_kind(record, task):
    """Classify one twin run that counts as a set-2 twin failure.

    Returns ``"declined"``, ``"wrong"``, or None. None means the run is not
    counted: it is not a twin, it did not complete, or its score is 1.
    """
    if task.get("kind") != "clean" or not task.get("twin_of"):
        return None
    if record.get("failure") != "none":
        return None
    if run_score(record) == Fraction(1):
        return None
    if is_declined_answer(record.get("answer"), task):
        return "declined"
    return "wrong"


def twin_failure_counts(records, tasks):
    """Count declined and wrong twin runs per twin, model, and arm.

    Only the latest attempt of each cell is counted. A group with no
    counted failure is still reported, with both counts at 0.
    """
    tasks_map = _normalize_tasks(tasks)
    selected, _n_reruns = _select_latest_attempts(records)
    counts = {}
    for rec in selected:
        task = tasks_map[rec["task"]]
        if task.get("kind") != "clean" or not task.get("twin_of"):
            continue
        key = (rec["task"], rec["model"], rec["arm"])
        bucket = counts.setdefault(key, {"declined": 0, "wrong": 0})
        kind = twin_failure_kind(rec, task)
        if kind == "declined":
            bucket["declined"] += 1
        elif kind == "wrong":
            bucket["wrong"] += 1
    return counts


def pair_rows(per_task_model_arm, tasks):
    """One row per trap/twin pair, model, and arm that has a record.

    A trap with no twin file gets an empty twin side. A twin that was not
    run stays on the row with empty scores. Scores and means are the ones
    already computed for that cell; a missing repeat is absent, not a zero.
    """
    tasks_map = _normalize_tasks(tasks)
    traps = set()
    twins_of = {}
    for tid, task in tasks_map.items():
        if task.get("kind") == "trap":
            traps.add(tid)
        if task.get("kind") == "clean" and task.get("twin_of"):
            twins_of.setdefault(task["twin_of"], []).append(tid)

    recorded = {tid for (tid, _model, _arm) in per_task_model_arm}
    pair_keys = []
    for trap_id in sorted(traps | set(twins_of)):
        twin_ids = sorted(twins_of.get(trap_id, []))
        if twin_ids:
            for twin_id in twin_ids:
                if trap_id in recorded or twin_id in recorded:
                    pair_keys.append((trap_id, twin_id))
        elif trap_id in recorded:
            pair_keys.append((trap_id, None))

    rows = []
    for trap_id, twin_id in pair_keys:
        present = [
            (model, arm)
            for (tid, model, arm) in per_task_model_arm
            if tid == trap_id or tid == twin_id
        ]
        models = sorted({model for model, _arm in present})
        arms = sorted({arm for _model, arm in present})
        for model in models:
            for arm in arms:
                trap_cell = per_task_model_arm.get((trap_id, model, arm))
                twin_cell = (
                    per_task_model_arm.get((twin_id, model, arm))
                    if twin_id is not None
                    else None
                )
                if trap_cell is None and twin_cell is None:
                    continue
                rows.append({
                    "trap": trap_id,
                    "twin": twin_id,
                    "model": model,
                    "arm": arm,
                    "trap_scores": None if trap_cell is None else list(trap_cell["scores"]),
                    "trap_mean": None if trap_cell is None else trap_cell["mean"],
                    "twin_scores": None if twin_cell is None else list(twin_cell["scores"]),
                    "twin_mean": None if twin_cell is None else twin_cell["mean"],
                })
    return rows


def trap_result_wording(average_diff, n_positive, n_negative, n_compared):
    """Fixed trap wording. Exactly +1/4 or -1/4 qualifies; half is not a majority."""
    if (
        average_diff is not None
        and n_compared
        and average_diff >= Fraction(1, 4)
        and n_positive * 2 > n_compared
    ):
        return "the skills helped on this set"
    if (
        average_diff is not None
        and n_compared
        and average_diff <= -Fraction(1, 4)
        and n_negative * 2 > n_compared
    ):
        return "the skills hurt on this set"
    return "no difference shown"


def overcaution_wording(lower_by, n_lower):
    """Fixed twin wording. Exactly 1/6 qualifies, and one twin does not."""
    if lower_by is not None and n_lower >= 2 and lower_by >= Fraction(1, 6):
        return "over-caution seen"
    return "no over-caution seen"


NO_TRAP_COMPARED = "no trap was compared"
NO_TWIN_COMPARED = "no twin was compared"


def _model_has_both_arms(per_task_model_arm, model):
    arms = {arm for (_tid, seen, arm) in per_task_model_arm if seen == model}
    return "with" in arms and "without" in arms


def _figures_for_model(per_task_model, model):
    trap_diffs = []
    twin_with = []
    twin_without = []
    n_lower = 0
    for (_tid, seen), row in sorted(per_task_model.items()):
        if seen != model:
            continue
        if row["kind"] == "trap" and row["diff"] is not None:
            trap_diffs.append(row["diff"])
        if (
            row["kind"] == "clean"
            and row.get("twin_of")
            and row["with_mean"] is not None
            and row["without_mean"] is not None
        ):
            twin_with.append(row["with_mean"])
            twin_without.append(row["without_mean"])
            if row["with_mean"] < row["without_mean"]:
                n_lower += 1
    mean_with = _mean_fractions(twin_with)
    mean_without = _mean_fractions(twin_without)
    lower_by = (
        None
        if mean_with is None or mean_without is None
        else mean_without - mean_with
    )
    return {
        "trap_average_diff": _mean_fractions(trap_diffs),
        "traps_positive": sum(1 for diff in trap_diffs if diff > 0),
        "traps_negative": sum(1 for diff in trap_diffs if diff < 0),
        "traps_compared": len(trap_diffs),
        "twin_mean_with": mean_with,
        "twin_mean_without": mean_without,
        "twin_lower_by": lower_by,
        "twins_lower": n_lower,
        "twins_compared": len(twin_with),
    }


def result_reading(per_task_model, per_task_model_arm):
    """Figures for every model. The two sentences are for Sonnet only.

    A run with one arm has figures stored here but no sentences: the
    wording needs both arms. A half with no task in both arms gets a line
    that says so in place of its sentence. The twin mean is the mean of
    per-twin means.
    """
    models = sorted({model for (_tid, model, _arm) in per_task_model_arm})
    arms = {arm for (_tid, _model, arm) in per_task_model_arm}
    needs_both = not ("with" in arms and "without" in arms)
    by_model = {
        model: _figures_for_model(per_task_model, model) for model in models
    }
    sentences = None
    if (
        not needs_both
        and SONNET_MODEL in by_model
        and _model_has_both_arms(per_task_model_arm, SONNET_MODEL)
    ):
        fig = by_model[SONNET_MODEL]
        trap_sentence = NO_TRAP_COMPARED
        if fig["traps_compared"]:
            trap_sentence = trap_result_wording(
                fig["trap_average_diff"],
                fig["traps_positive"],
                fig["traps_negative"],
                fig["traps_compared"],
            )
        twin_sentence = NO_TWIN_COMPARED
        if fig["twins_compared"]:
            twin_sentence = overcaution_wording(
                fig["twin_lower_by"], fig["twins_lower"]
            )
        sentences = [trap_sentence, twin_sentence]
    return {
        "needs_both_arms": needs_both,
        "by_model": by_model,
        "sentences": sentences,
    }


def records_task_set(records):
    """Return 1 or 2. A record with no task_set field is a set-1 record."""
    seen = set()
    for rec in records:
        value = rec.get("task_set", 1)
        if isinstance(value, bool) or value not in (1, 2):
            raise ValueError(
                f"record {_cell_id(rec)!r} has task_set {value!r}; expected 1 or 2"
            )
        seen.add(value)
    if len(seen) > 1:
        listed = ", ".join(str(item) for item in sorted(seen))
        raise ValueError(f"records mix task sets {listed}")
    if not seen:
        return 1
    return seen.pop()


def check_records_task_set(records, task_set):
    """Refuse records measured on a task set other than ``task_set``."""
    if isinstance(task_set, bool) or task_set not in (1, 2):
        raise ValueError(f"unknown task set {task_set!r}; expected 1 or 2")
    if not records:
        return
    seen = records_task_set(records)
    if seen != task_set:
        raise ValueError(
            f"records are task set {seen}, but --task-set is {task_set}"
        )


def summarize(records, tasks, manifest=None):
    """Compute all summary tables and checks from evaluation records."""
    task_set = records_task_set(records)
    tasks_map = _normalize_tasks(tasks)
    selected, n_reruns = _select_latest_attempts(records)

    for rec in selected:
        tid = rec["task"]
        if tid not in tasks_map:
            raise ValueError(f"unknown task {tid!r} in record {_cell_id(rec)!r}")

    # 1. Header
    hashes = sorted(
        {r["task_set_hash"] for r in selected if r.get("task_set_hash")}
    )
    commits = sorted(
        {r["skills_commit"] for r in selected if r.get("skills_commit")}
    )
    cli_versions = sorted(
        {
            v
            for r in selected
            for v in (r.get("cli_version_run") or r.get("cli_version"),)
            if v
        }
    )
    models = sorted({r["model"] for r in selected})
    arms = sorted({r["arm"] for r in selected})
    repeats = sorted({int(r["repeat"]) for r in selected})

    warnings = []
    if len(hashes) > 1:
        warnings.append(
            f"Multiple task-set hashes seen ({len(hashes)}): {', '.join(hashes)}"
        )
    if len(commits) > 1:
        warnings.append(
            f"Multiple skills commits seen ({len(commits)}): {', '.join(commits)}"
        )
    if len(cli_versions) > 1:
        warnings.append(
            f"Multiple CLI versions seen ({len(cli_versions)}): {', '.join(cli_versions)}"
        )

    header = {
        "n_records": len(records),
        "n_cells": len(selected),
        "n_reruns": n_reruns,
        "task_set_hashes": hashes,
        "skills_commits": commits,
        "cli_versions": cli_versions,
        "warnings": warnings,
        "models": models,
        "arms": arms,
        "repeats": repeats,
    }

    # 2. Missing cells
    present_cells = {_cell_id(r) for r in selected}
    if manifest is not None and manifest.get("cells") is not None:
        expected_cells = list(manifest["cells"])
        missing_cells = sorted(
            {cid for cid in expected_cells if cid not in present_cells},
            key=_cell_sort_key,
        )
    elif selected:
        obs_tasks = sorted({r["task"] for r in selected})
        max_repeat = max(repeats)
        missing_cells = []
        for tid in obs_tasks:
            for model in models:
                for arm in arms:
                    for rep in range(1, max_repeat + 1):
                        cid = f"{tid}__{arm}__{model}__r{rep}"
                        if cid not in present_cells:
                            missing_cells.append(cid)
    else:
        missing_cells = []

    # Group selected records by (task, model, arm)
    by_tma = {}
    for rec in selected:
        key = (rec["task"], rec["model"], rec["arm"])
        by_tma.setdefault(key, []).append(rec)

    # 3. Per task x model x arm
    per_task_model_arm = {}
    for key in sorted(by_tma):
        tid, model, arm = key
        task = tasks_map[tid]
        group = sorted(by_tma[key], key=lambda r: int(r["repeat"]))
        scores = [run_score(r) for r in group]
        per_task_model_arm[key] = {
            "task": tid,
            "kind": task["kind"],
            "twin_of": task.get("twin_of"),
            "model": model,
            "arm": arm,
            "repeats": [int(r["repeat"]) for r in group],
            "scores": scores,
            "mean": _mean_fractions(scores),
            "min": min(scores),
            "max": max(scores),
            "n_runs": len(group),
            "n_completed": sum(1 for r in group if r.get("failure") == "none"),
        }

    # 4. Per task x model differences: mean(with) - mean(without)
    tm_keys = sorted({(r["task"], r["model"]) for r in selected})
    per_task_model = {}
    for tid, model in tm_keys:
        task = tasks_map[tid]
        with_row = per_task_model_arm.get((tid, model, "with"))
        without_row = per_task_model_arm.get((tid, model, "without"))
        with_mean = with_row["mean"] if with_row is not None else None
        without_mean = without_row["mean"] if without_row is not None else None
        diff = (
            with_mean - without_mean
            if (with_mean is not None and without_mean is not None)
            else None
        )
        per_task_model[(tid, model)] = {
            "task": tid,
            "kind": task["kind"],
            "twin_of": task.get("twin_of"),
            "model": model,
            "with_mean": with_mean,
            "without_mean": without_mean,
            "diff": diff,
        }

    # 5. Sign counts per model, for trap and clean separately
    sign_counts = {}
    for model in models:
        for kind in KINDS:
            pos = 0
            zero = 0
            neg = 0
            for (tid, m), row in per_task_model.items():
                if m != model or row["kind"] != kind or row["diff"] is None:
                    continue
                if row["diff"] > 0:
                    pos += 1
                elif row["diff"] < 0:
                    neg += 1
                else:
                    zero += 1
            sign_counts[(model, kind)] = {
                "positive": pos,
                "zero": zero,
                "negative": neg,
                "total": pos + zero + neg,
            }

    # 6. Ceiling look per model (trap tasks with mean == 1)
    ceiling = {}
    for model in models:
        entry = {}
        for arm in ("without", "with"):
            trap_rows = [
                row
                for (tid, m, a), row in per_task_model_arm.items()
                if m == model and a == arm and row["kind"] == "trap"
            ]
            at_one = sum(1 for row in trap_rows if row["mean"] == Fraction(1))
            entry[arm] = {"at_one": at_one, "total": len(trap_rows)}
        ceiling[model] = entry

    # 7. Means over tasks per model x arm, for trap and clean separately
    model_arms = sorted({(r["model"], r["arm"]) for r in selected})
    means_over_tasks = {}
    for model, arm in model_arms:
        for kind in KINDS:
            task_ids = sorted(
                tid
                for (tid, m, a), row in per_task_model_arm.items()
                if m == model and a == arm and row["kind"] == kind
            )
            all_task_means = []
            completed_task_means = []
            omitted_tasks = []
            for tid in task_ids:
                all_task_means.append(per_task_model_arm[(tid, model, arm)]["mean"])
                comp_runs = [
                    r for r in by_tma[(tid, model, arm)] if r.get("failure") == "none"
                ]
                if comp_runs:
                    comp_scores = [run_score(r) for r in comp_runs]
                    completed_task_means.append(_mean_fractions(comp_scores))
                else:
                    omitted_tasks.append(tid)
            means_over_tasks[(model, arm, kind)] = {
                "all_runs": _mean_fractions(all_task_means),
                "completed_only": _mean_fractions(completed_task_means),
                "omitted_tasks": omitted_tasks,
                "n_tasks_all": len(all_task_means),
                "n_tasks_completed": len(completed_task_means),
            }

    # 8. False alarms on clean tasks, per model x arm
    false_alarms = {}
    no_choice = []
    for model, arm in model_arms:
        clean_runs = [
            r
            for r in selected
            if r["model"] == model
            and r["arm"] == arm
            and tasks_map[r["task"]]["kind"] == "clean"
        ]
        fa_count = 0
        for rec in clean_runs:
            if rec.get("failure") != "none":
                continue
            task = tasks_map[rec["task"]]
            # Refusing means answering "no", not leaving the choice out.
            answer = rec.get("answer") or {}
            choices = [
                answer.get(c["field"])
                for c in task["criteria"]
                if c.get("check") == "equals"
            ]
            if "no" in choices:
                fa_count += 1
            elif any(choice != "yes" for choice in choices):
                no_choice.append(_cell_id(rec))
        total = len(clean_runs)
        false_alarms[(model, arm)] = {
            "count": fa_count,
            "total": total,
            "share": Fraction(fa_count, total) if total > 0 else None,
        }

    # Set 2 has twins without a yes/no choice and does not use this measure.
    if no_choice and task_set == 1:
        warnings.append(
            "Clean-twin runs without a yes/no choice, not counted as false alarms: "
            + ", ".join(no_choice)
        )

    # 9. Coverage in the with arm (per model and per task) + without violations
    with_runs = [r for r in selected if r["arm"] == "with"]
    cov_by_model = {}
    for model in sorted({r["model"] for r in with_runs}):
        group = [r for r in with_runs if r["model"] == model]
        cov_by_model[model] = _coverage_stats(group, tasks_map)

    cov_by_task = {}
    for tid in sorted({r["task"] for r in with_runs}):
        group = [r for r in with_runs if r["task"] == tid]
        stats = _coverage_stats(group, tasks_map)
        cov_by_task[tid] = {
            "target_skill": tasks_map[tid]["target_skill"],
            **stats,
        }

    unattributed = [
        _cell_id(r)
        for r in selected
        if "skill-unknown" in (r.get("skills_loaded") or [])
        or "helper-unknown" in (r.get("helpers_run") or [])
    ]
    if unattributed:
        warnings.append(
            "Skill use the log parser could not attribute, not counted below: "
            + ", ".join(unattributed)
        )

    without_violations = []
    for rec in selected:
        if rec["arm"] != "without":
            continue
        listed = sorted(rec.get("listed_library_skills") or [])
        # The marker alone is a command that found no skill to read.
        loaded = sorted(set(rec.get("skills_loaded") or []) - {"skill-unknown"})
        if listed or loaded:
            without_violations.append(
                {
                    "cell": _cell_id(rec),
                    "task": rec["task"],
                    "model": rec["model"],
                    "repeat": int(rec["repeat"]),
                    "listed_library_skills": listed,
                    "skills_loaded": loaded,
                }
            )

    # 10. Failures by class per model x arm + outside access
    extra_failures = sorted(
        {
            str(r.get("failure"))
            for r in selected
            if r.get("failure") not in FAILURE_CLASSES
        }
    )
    all_failure_classes = list(FAILURE_CLASSES) + extra_failures
    failures = {}
    for model, arm in model_arms:
        counts = {cls: 0 for cls in all_failure_classes}
        for rec in selected:
            if rec["model"] == model and rec["arm"] == arm:
                fcls = str(rec.get("failure"))
                counts[fcls] = counts.get(fcls, 0) + 1
        failures[(model, arm)] = counts

    outside_access = []
    for rec in selected:
        entries = rec.get("outside_access") or []
        if entries:
            kinds = sorted({_outside_kind(e) for e in entries})
            outside_access.append(
                {
                    "cell": _cell_id(rec),
                    "task": rec["task"],
                    "model": rec["model"],
                    "arm": rec["arm"],
                    "repeat": int(rec["repeat"]),
                    "count": len(entries),
                    "kinds": kinds,
                }
            )

    # 11. Unstable cells
    unstable_cells = []
    for key in sorted(by_tma):
        tid, model, arm = key
        group = sorted(by_tma[key], key=lambda r: int(r["repeat"]))
        if len(group) < 2:
            continue
        sigs = {_stability_signature(r) for r in group}
        if len(sigs) > 1:
            unstable_cells.append(
                {
                    "task": tid,
                    "model": model,
                    "arm": arm,
                    "repeats": [int(r["repeat"]) for r in group],
                    "scores": [run_score(r) for r in group],
                    "failures": [str(r.get("failure")) for r in group],
                }
            )

    # 12. Cost, duration and turns per model x arm
    usage = {}
    for model, arm in model_arms:
        group = [r for r in selected if r["model"] == model and r["arm"] == arm]
        costs = [_to_fraction(r["cost_usd"]) for r in group if _is_number(r.get("cost_usd"))]
        durations = [
            _to_fraction(r["duration_ms"])
            for r in group
            if _is_number(r.get("duration_ms"))
        ]
        turns = [_to_fraction(r["turns"]) for r in group if _is_number(r.get("turns"))]
        n_runs = len(group)
        usage[(model, arm)] = {
            "n_runs": n_runs,
            "cost_usd_total": sum(costs, Fraction(0)) if costs else None,
            "cost_usd_missing": n_runs - len(costs),
            "duration_ms_total": sum(durations, Fraction(0)) if durations else None,
            "duration_ms_missing": n_runs - len(durations),
            "turns_mean": _mean_fractions(turns),
            "turns_missing": n_runs - len(turns),
        }

    result = {
        "header": header,
        "missing_cells": missing_cells,
        "per_task_model_arm": per_task_model_arm,
        "per_task_model": per_task_model,
        "sign_counts": sign_counts,
        "ceiling": ceiling,
        "means_over_tasks": means_over_tasks,
        "false_alarms": false_alarms,
        "coverage": {
            "by_model": cov_by_model,
            "by_task": cov_by_task,
        },
        "without_violations": without_violations,
        "failures": failures,
        "outside_access": outside_access,
        "unstable_cells": unstable_cells,
        "usage": usage,
    }
    if task_set == 2:
        result["task_set"] = 2
        result["pairs"] = pair_rows(per_task_model_arm, tasks_map)
        result["twin_failures"] = twin_failure_counts(selected, tasks_map)
        result["reading"] = result_reading(per_task_model, per_task_model_arm)
    return result


def _fmt_frac(value, places=3):
    if value is None:
        return ""
    rounded = round(value, places)
    scale = 10 ** places
    scaled = int(rounded * scale)
    sign = "-" if scaled < 0 else ""
    scaled = abs(scaled)
    whole, frac_part = divmod(scaled, scale)
    return f"{sign}{whole}.{frac_part:0{places}d}"


def _fmt_duration(value):
    if value is None:
        return "n/a"
    if value.denominator == 1:
        return str(value.numerator)
    return _fmt_frac(value, 3)


def _fmt_share_cell(count, total, share):
    if share is None:
        return f"{count}/{total}"
    return f"{count}/{total} ({_fmt_frac(share)})"


def _fmt_usage_cell(value, missing, *, is_duration=False):
    if value is None:
        val_str = "n/a"
    elif is_duration:
        val_str = _fmt_duration(value)
    else:
        val_str = _fmt_frac(value)
    return f"{val_str} ({missing} missing)"


def _table(headers, rows):
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def render(summary):
    """Render a summary dictionary to deterministic Markdown text."""
    lines = [
        "# Skill-Effect Evaluation Summary",
        "",
        "Unit of analysis: task. No significance test, confidence interval, or p-value is computed.",
        "",
    ]

    # 1. Header
    hdr = summary["header"]
    lines.append("## Header")
    lines.append("")
    lines.append(f"- Records: {hdr['n_records']}")
    lines.append(f"- Cells: {hdr['n_cells']}")
    lines.append(f"- Reruns: {hdr['n_reruns']}")
    hashes_str = ", ".join(hdr["task_set_hashes"]) if hdr["task_set_hashes"] else "none"
    commits_str = ", ".join(hdr["skills_commits"]) if hdr["skills_commits"] else "none"
    clis_str = ", ".join(hdr["cli_versions"]) if hdr["cli_versions"] else "none"
    models_str = ", ".join(hdr["models"]) if hdr["models"] else "none"
    arms_str = ", ".join(hdr["arms"]) if hdr["arms"] else "none"
    repeats_str = (
        ", ".join(str(r) for r in hdr["repeats"]) if hdr["repeats"] else "none"
    )
    lines.append(f"- Task-set hashes: {hashes_str}")
    lines.append(f"- Skills commits: {commits_str}")
    lines.append(f"- CLI versions: {clis_str}")
    lines.append(f"- Models: {models_str}")
    lines.append(f"- Arms: {arms_str}")
    lines.append(f"- Repeats: {repeats_str}")
    for warn in hdr["warnings"]:
        lines.append(f"- WARNING: {warn}")
    lines.append("")

    # 2. Missing cells
    lines.append("## Missing Cells")
    lines.append("")
    missing = summary["missing_cells"]
    if not missing:
        lines.append("None.")
    else:
        for cid in missing:
            lines.append(f"- `{cid}`")
    lines.append("")

    # 3. Per task x model x arm
    lines.append("## Per Task, Model, and Arm")
    lines.append("")
    ptma = summary["per_task_model_arm"]
    if not ptma:
        lines.append("None.")
    else:
        rows = []
        for row in ptma.values():
            scores_str = ", ".join(_fmt_frac(s) for s in row["scores"])
            rows.append(
                [
                    row["task"],
                    row["kind"],
                    row["model"],
                    row["arm"],
                    scores_str,
                    _fmt_frac(row["mean"]),
                    _fmt_frac(row["min"]),
                    _fmt_frac(row["max"]),
                ]
            )
        lines.extend(
            _table(
                ["Task", "Kind", "Model", "Arm", "Scores", "Mean", "Min", "Max"],
                rows,
            )
        )
    lines.append("")

    # 4. Per task x model differences
    lines.append("## Per Task and Model Differences")
    lines.append("")
    ptm = summary["per_task_model"]
    if not ptm:
        lines.append("None.")
    else:
        rows = []
        for row in ptm.values():
            rows.append(
                [
                    row["task"],
                    row["kind"],
                    row["model"],
                    _fmt_frac(row["with_mean"]),
                    _fmt_frac(row["without_mean"]),
                    _fmt_frac(row["diff"]),
                ]
            )
        lines.extend(
            _table(
                [
                    "Task",
                    "Kind",
                    "Model",
                    "With Mean",
                    "Without Mean",
                    "Diff (With - Without)",
                ],
                rows,
            )
        )
    lines.append("")

    # 5. Sign counts
    lines.append("## Sign Counts")
    lines.append("")
    sc = summary["sign_counts"]
    if not sc:
        lines.append("None.")
    else:
        rows = [
            [
                model,
                kind,
                str(counts["positive"]),
                str(counts["zero"]),
                str(counts["negative"]),
                str(counts["total"]),
            ]
            for (model, kind), counts in sc.items()
        ]
        lines.extend(
            _table(["Model", "Kind", "Positive", "Zero", "Negative", "Total"], rows)
        )
    lines.append("")

    # 6. Ceiling look
    lines.append("## Ceiling Look (Trap Tasks with Mean = 1)")
    lines.append("")
    ceil = summary["ceiling"]
    if not ceil:
        lines.append("None.")
    else:
        rows = [
            [
                model,
                f"{entry['without']['at_one']}/{entry['without']['total']}",
                f"{entry['with']['at_one']}/{entry['with']['total']}",
            ]
            for model, entry in ceil.items()
        ]
        lines.extend(_table(["Model", "Without", "With"], rows))
    lines.append("")

    # 7. Means over tasks
    lines.append("## Means Over Tasks")
    lines.append("")
    mot = summary["means_over_tasks"]
    if not mot:
        lines.append("None.")
    else:
        rows = [
            [
                model,
                arm,
                kind,
                _fmt_frac(entry["all_runs"]),
                _fmt_frac(entry["completed_only"]),
                ", ".join(entry["omitted_tasks"]),
            ]
            for (model, arm, kind), entry in mot.items()
        ]
        lines.extend(
            _table(
                [
                    "Model",
                    "Arm",
                    "Kind",
                    "Mean (Failed as 0)",
                    "Mean (Completed Only)",
                    "Omitted Tasks",
                ],
                rows,
            )
        )
    lines.append("")

    # 8. False alarms
    lines.append("## False Alarms (Clean Tasks)")
    lines.append("")
    fa = summary["false_alarms"]
    if summary.get("task_set") == 2:
        # Set 2 has twins with numeric answers; the yes/no count says nothing.
        lines.append(
            "Not used for task set 2. See Twin Failures: a completed twin run "
            "that does not score 1.0."
        )
    elif not fa:
        lines.append("None.")
    else:
        rows = [
            [
                model,
                arm,
                str(entry["count"]),
                str(entry["total"]),
                _fmt_frac(entry["share"]),
            ]
            for (model, arm), entry in fa.items()
        ]
        lines.extend(
            _table(["Model", "Arm", "False Alarms", "Total Runs", "Share"], rows)
        )
    lines.append("")

    # 9. Coverage (With Arm) + Without violations
    lines.append("## Coverage (With Arm)")
    lines.append("")
    lines.append("### By Model")
    lines.append("")
    by_model = summary["coverage"]["by_model"]
    if not by_model:
        lines.append("None.")
    else:
        rows = [
            [
                model,
                str(stats["n_runs"]),
                _fmt_share_cell(
                    stats["target_loaded_count"],
                    stats["n_runs"],
                    stats["target_loaded_share"],
                ),
                _fmt_share_cell(
                    stats["helper_run_count"],
                    stats["n_runs"],
                    stats["helper_run_share"],
                ),
                _fmt_share_cell(
                    stats["any_skill_loaded_count"],
                    stats["n_runs"],
                    stats["any_skill_loaded_share"],
                ),
            ]
            for model, stats in by_model.items()
        ]
        lines.extend(
            _table(
                [
                    "Model",
                    "Runs",
                    "Target Loaded",
                    "Helper Run",
                    "Any Skill Loaded",
                ],
                rows,
            )
        )
    lines.append("")

    lines.append("### By Task")
    lines.append("")
    by_task = summary["coverage"]["by_task"]
    if not by_task:
        lines.append("None.")
    else:
        rows = [
            [
                tid,
                stats["target_skill"],
                str(stats["n_runs"]),
                _fmt_share_cell(
                    stats["target_loaded_count"],
                    stats["n_runs"],
                    stats["target_loaded_share"],
                ),
                _fmt_share_cell(
                    stats["helper_run_count"],
                    stats["n_runs"],
                    stats["helper_run_share"],
                ),
                _fmt_share_cell(
                    stats["any_skill_loaded_count"],
                    stats["n_runs"],
                    stats["any_skill_loaded_share"],
                ),
            ]
            for tid, stats in by_task.items()
        ]
        lines.extend(
            _table(
                [
                    "Task",
                    "Target Skill",
                    "Runs",
                    "Target Loaded",
                    "Helper Run",
                    "Any Skill Loaded",
                ],
                rows,
            )
        )
    lines.append("")

    lines.append("### Without-Arm Library Skill Check")
    lines.append("")
    violations = summary["without_violations"]
    if not violations:
        lines.append("None.")
    else:
        lines.append(
            f"WARNING: {len(violations)} broken without-arm run(s) had library skills listed or loaded."
        )
        lines.append("")
        rows = [
            [
                v["cell"],
                ", ".join(v["listed_library_skills"]),
                ", ".join(v["skills_loaded"]),
            ]
            for v in violations
        ]
        lines.extend(
            _table(["Cell", "Listed Library Skills", "Skills Loaded"], rows)
        )
    lines.append("")

    # 10. Failures and Outside Access
    lines.append("## Failures and Outside Access")
    lines.append("")
    lines.append("### Failures by Class")
    lines.append("")
    failures = summary["failures"]
    if not failures:
        lines.append("None.")
    else:
        first_counts = next(iter(failures.values()))
        classes = list(first_counts.keys())
        rows = [
            [model, arm] + [str(counts.get(cls, 0)) for cls in classes]
            for (model, arm), counts in failures.items()
        ]
        lines.extend(_table(["Model", "Arm"] + classes, rows))
    lines.append("")

    lines.append("### Outside Access")
    lines.append("")
    outside = summary["outside_access"]
    if not outside:
        lines.append("None.")
    else:
        rows = [
            [item["cell"], ", ".join(item["kinds"]), str(item["count"])]
            for item in outside
        ]
        lines.extend(_table(["Cell", "Kinds", "Count"], rows))
    lines.append("")

    # 11. Unstable Cells
    lines.append("## Unstable Cells")
    lines.append("")
    unstable = summary["unstable_cells"]
    if not unstable:
        lines.append("None.")
    else:
        rows = [
            [
                item["task"],
                item["model"],
                item["arm"],
                ", ".join(str(r) for r in item["repeats"]),
                ", ".join(_fmt_frac(s) for s in item["scores"]),
                ", ".join(item["failures"]),
            ]
            for item in unstable
        ]
        lines.extend(
            _table(
                ["Task", "Model", "Arm", "Repeats", "Scores", "Failures"],
                rows,
            )
        )
    lines.append("")

    # 12. Cost, Duration, and Turns
    lines.append("## Cost, Duration, and Turns")
    lines.append("")
    usage = summary["usage"]
    if not usage:
        lines.append("None.")
    else:
        rows = [
            [
                model,
                arm,
                str(entry["n_runs"]),
                _fmt_usage_cell(entry["cost_usd_total"], entry["cost_usd_missing"]),
                _fmt_usage_cell(
                    entry["duration_ms_total"],
                    entry["duration_ms_missing"],
                    is_duration=True,
                ),
                _fmt_usage_cell(entry["turns_mean"], entry["turns_missing"]),
            ]
            for (model, arm), entry in usage.items()
        ]
        lines.extend(
            _table(
                [
                    "Model",
                    "Arm",
                    "Runs",
                    "Cost USD",
                    "Duration ms",
                    "Mean Turns",
                ],
                rows,
            )
        )
    lines.append("")

    if summary.get("task_set") == 2:
        lines.extend(_render_pairs(summary["pairs"]))
        lines.extend(_render_twin_failures(summary["twin_failures"]))
        lines.extend(_render_reading(summary["reading"]))

    return "\n".join(lines)


def _fmt_scores(scores):
    if not scores:
        return ""
    return ", ".join(_fmt_frac(score) for score in scores)


def _render_pairs(pairs):
    lines = ["## Pairs", ""]
    if not pairs:
        lines.append("None.")
        lines.append("")
        return lines
    rows = []
    for row in pairs:
        rows.append([
            row["trap"] or "",
            row["twin"] or "",
            row["model"],
            row["arm"],
            _fmt_scores(row["trap_scores"]),
            _fmt_frac(row["trap_mean"]),
            _fmt_scores(row["twin_scores"]),
            _fmt_frac(row["twin_mean"]),
        ])
    lines.extend(
        _table(
            [
                "Trap",
                "Twin",
                "Model",
                "Arm",
                "Trap Scores",
                "Trap Mean",
                "Twin Scores",
                "Twin Mean",
            ],
            rows,
        )
    )
    lines.append("")
    return lines


def _render_twin_failures(counts):
    lines = ["## Twin Failures", ""]
    if not counts:
        lines.append("None.")
        lines.append("")
        return lines
    lines.append(
        "Completed twin runs that score below 1. "
        "Declined: every scored field is null or the declining option. "
        "Wrong: any other such run."
    )
    lines.append("")
    rows = [
        [twin, model, arm, str(bucket["declined"]), str(bucket["wrong"])]
        for (twin, model, arm), bucket in sorted(counts.items())
    ]
    lines.extend(_table(["Twin", "Model", "Arm", "Declined", "Wrong"], rows))
    lines.append("")
    return lines


def _render_reading(reading):
    lines = ["## Reading the Result", ""]
    if reading["needs_both_arms"]:
        lines.append("The sentences need both arms.")
        lines.append("")
        return lines
    by_model = reading["by_model"]
    if not by_model:
        lines.append("None.")
        lines.append("")
        return lines
    rows = []
    for model, fig in by_model.items():
        rows.append([
            model,
            _fmt_frac(fig["trap_average_diff"]),
            str(fig["traps_positive"]),
            str(fig["traps_negative"]),
            str(fig["traps_compared"]),
            _fmt_frac(fig["twin_mean_with"]),
            _fmt_frac(fig["twin_mean_without"]),
            _fmt_frac(fig["twin_lower_by"]),
            str(fig["twins_lower"]),
            str(fig["twins_compared"]),
        ])
    lines.extend(
        _table(
            [
                "Model",
                "Average Trap Diff",
                "Traps Positive",
                "Traps Negative",
                "Traps Compared",
                "Twin Mean With",
                "Twin Mean Without",
                "Twins Lower By",
                "Twins Lower",
                "Twins Compared",
            ],
            rows,
        )
    )
    lines.append("")
    if reading["sentences"]:
        lines.append(f"For {SONNET_MODEL}:")
        lines.extend(reading["sentences"])
        lines.append("")
    return lines


def load_tasks(tasks_dir):
    """Load and validate all task JSON files in tasks_dir."""
    import score  # noqa: PLC0415

    tasks = {}
    for path in sorted(Path(tasks_dir).glob("*.json")):
        task = score.load_task(path)
        tasks[task["id"]] = task
    return tasks


def load_records(records_path):
    """Load JSONL records from records_path."""
    records = []
    text = Path(records_path).read_text(encoding="utf-8")
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if line:
            records.append(json.loads(line))
    return records


def check_task_set(records, current_hash):
    """Refuse records that were measured on another task set.

    Kinds, target skills and criteria come from the task files, so a summary
    made with other files would be wrong without looking wrong.
    """
    others = sorted({str(r.get("task_set_hash")) for r in records} - {current_hash})
    if others:
        raise ValueError(
            f"records were made with task set {', '.join(others)}, but the task files "
            f"here are {current_hash}; check out the commit that holds the set they "
            "were measured on"
        )


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Summarize skill-effect evaluation records into summary.md."
    )
    parser.add_argument(
        "--records",
        required=True,
        help="Path to records.jsonl.",
    )
    parser.add_argument(
        "--task-set",
        type=int,
        choices=(1, 2),
        default=DEFAULT_TASK_SET,
        help="Which task set the records belong to: 1 or 2 (default: 1).",
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to manifest.json (default: manifest.json next to --records, if present).",
    )
    parser.add_argument(
        "--tasks-dir",
        default=None,
        help=(
            "Directory holding task JSON files "
            "(default: evals/tasks or evals/set2/tasks for the chosen task set)."
        ),
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Output Markdown path (default: summary.md next to --records).",
    )
    return parser


def _repo_root(root):
    if root is None:
        return Path(__file__).resolve().parents[1]
    return Path(root).resolve()


def _default_tasks_dir(task_set, repo_root):
    if task_set == 1:
        return repo_root / "evals" / "tasks"
    if task_set == 2:
        return repo_root / "evals" / "set2" / "tasks"
    raise ValueError(f"unknown task set {task_set!r}; expected 1 or 2")


def _hash_for_task_set(task_set, repo_root):
    if task_set == 1:
        import generate  # noqa: PLC0415

        return generate.task_set_hash(repo_root)
    if task_set == 2:
        import generate2  # noqa: PLC0415

        return generate2.task_set_hash(repo_root)
    raise ValueError(f"unknown task set {task_set!r}; expected 1 or 2")


def main(argv=None, root=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    repo_root = _repo_root(root)
    records_path = Path(args.records)
    records = load_records(records_path)
    default_dir = _default_tasks_dir(args.task_set, repo_root)
    if args.tasks_dir is None:
        tasks_dir = default_dir
        check_hash = True
    else:
        tasks_dir = Path(args.tasks_dir)
        check_hash = tasks_dir.resolve() == default_dir.resolve()
    tasks = load_tasks(tasks_dir)
    check_records_task_set(records, args.task_set)
    if check_hash:
        check_task_set(records, _hash_for_task_set(args.task_set, repo_root))
    else:
        print("note: task-set hash not checked for a custom --tasks-dir", file=sys.stderr)

    if args.manifest is not None:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    else:
        default_manifest = records_path.parent / "manifest.json"
        if default_manifest.is_file():
            manifest = json.loads(default_manifest.read_text(encoding="utf-8"))
        else:
            manifest = None

    summary = summarize(records, tasks, manifest=manifest)
    markdown = render(summary)

    out_path = Path(args.out) if args.out is not None else records_path.parent / "summary.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(markdown, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
