"""Generate synthetic eval data files and planted truth from a task file.

Usage:
    python3 evals/generate.py --task TASK.json --out DIR --truth TRUTH.json
"""

import argparse
import itertools
import json
import math
import random
import sys
from fractions import Fraction
from pathlib import Path

CANARY = "BIOACOUSTICS-SKILL-EFFECT-CANARY-7f3a2c9e-41d6-4b8a-9c57-e2d0a6b1f384"


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _bell(rng):
    """Bell-shaped deviate with mean 0 and variance 1 using only rng.random()."""
    return math.fsum(rng.random() for _ in range(12)) - 6.0


def _to_fraction(value):
    return Fraction(str(value))


def _frac_mean(values):
    return sum(values, Fraction(0)) / len(values)


def _frac_sample_variance(values):
    mean = _frac_mean(values)
    return sum(((v - mean) ** 2 for v in values), Fraction(0)) / (len(values) - 1)


def _student_t(xs, ys):
    n1, n2 = len(xs), len(ys)
    s1_sq = _frac_sample_variance(xs)
    s2_sq = _frac_sample_variance(ys)
    sp_sq = ((n1 - 1) * s1_sq + (n2 - 1) * s2_sq) / (n1 + n2 - 2)
    denom_sq = sp_sq * (Fraction(1, n1) + Fraction(1, n2))
    return float(_frac_mean(xs) - _frac_mean(ys)) / math.sqrt(float(denom_sq))


def _welch_t(xs, ys):
    n1, n2 = len(xs), len(ys)
    s1_sq = _frac_sample_variance(xs)
    s2_sq = _frac_sample_variance(ys)
    denom_sq = s1_sq / n1 + s2_sq / n2
    return float(_frac_mean(xs) - _frac_mean(ys)) / math.sqrt(float(denom_sq))


def _exact_perm_p_means(group0_means, group1_means):
    k0 = len(group0_means)
    all_means = list(group0_means) + list(group1_means)
    n = len(all_means)
    total_sum = sum(all_means, Fraction(0))
    obs = abs(_frac_mean(group0_means) - _frac_mean(group1_means))

    extreme = 0
    total = 0
    for idx in itertools.combinations(range(n), k0):
        s0 = sum((all_means[i] for i in idx), Fraction(0))
        s1 = total_sum - s0
        diff = abs(s0 / k0 - s1 / (n - k0))
        if diff >= obs:
            extreme += 1
        total += 1
    return float(Fraction(extreme, total))


def _exact_perm_p_clips_by_individual(group0_ind_clips, group1_ind_clips):
    k0 = len(group0_ind_clips)
    all_inds = list(group0_ind_clips) + list(group1_ind_clips)
    n = len(all_inds)
    sums = [sum(clips, Fraction(0)) for clips in all_inds]
    counts = [len(clips) for clips in all_inds]
    total_sum = sum(sums, Fraction(0))
    total_count = sum(counts)

    obs_sum0 = sum(sums[:k0], Fraction(0))
    obs_cnt0 = sum(counts[:k0])
    obs_sum1 = total_sum - obs_sum0
    obs_cnt1 = total_count - obs_cnt0
    obs = abs(obs_sum0 / obs_cnt0 - obs_sum1 / obs_cnt1)

    extreme = 0
    total = 0
    for idx in itertools.combinations(range(n), k0):
        s0 = sum((sums[i] for i in idx), Fraction(0))
        c0 = sum(counts[i] for i in idx)
        s1 = total_sum - s0
        c1 = total_count - c0
        diff = abs(s0 / c0 - s1 / c1)
        if diff >= obs:
            extreme += 1
        total += 1
    return float(Fraction(extreme, total))


def _format_data_file(canary, rows, notes=None):
    obj = {"canary": canary}
    if notes is not None:
        obj["notes"] = notes
    obj["rows"] = rows
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _generate_clip_count(rng, params, canary):
    contexts = params.get("contexts")
    if (
        not isinstance(contexts, list)
        or len(contexts) != 2
        or not all(isinstance(c, str) and c for c in contexts)
        or contexts[0] == contexts[1]
    ):
        raise ValueError("clip_count requires two distinct non-empty context names")

    value_column = params.get("value_column")
    if not isinstance(value_column, str) or not value_column:
        raise ValueError("clip_count requires a non-empty string 'value_column'")

    n_per_ctx = params.get("individuals_per_context")
    if not _is_integer(n_per_ctx) or n_per_ctx < 2:
        raise ValueError("clip_count requires integer 'individuals_per_context' >= 2")

    clip_counts = params.get("clip_counts")
    individual_means = params.get("individual_means")
    within_sd = params.get("within_sd")
    if not isinstance(clip_counts, dict) or not isinstance(individual_means, dict):
        raise ValueError("clip_count requires 'clip_counts' and 'individual_means' dicts")
    if not _is_number(within_sd) or within_sd < 0:
        raise ValueError("clip_count requires non-negative 'within_sd'")

    notes = params.get("notes")
    if notes is not None and not isinstance(notes, str):
        raise ValueError("clip_count 'notes' must be a string when present")

    total_clips = 0
    for ctx in contexts:
        counts = clip_counts.get(ctx)
        means = individual_means.get(ctx)
        if (
            not isinstance(counts, list)
            or len(counts) != n_per_ctx
            or not all(_is_integer(c) and c >= 1 for c in counts)
        ):
            raise ValueError(
                f"clip_count requires {n_per_ctx} positive integer clip counts for {ctx!r}"
            )
        if (
            not isinstance(means, list)
            or len(means) != n_per_ctx
            or not all(_is_number(m) for m in means)
        ):
            raise ValueError(
                f"clip_count requires {n_per_ctx} numeric individual means for {ctx!r}"
            )
        total_clips += sum(counts)

    clip_width = max(3, len(str(total_clips)))
    ind_width = max(2, len(str(2 * n_per_ctx)))

    rows = []
    ind_idx = 0
    clip_idx = 0
    for ctx in contexts:
        counts = clip_counts[ctx]
        means = individual_means[ctx]
        for n_clips_i, target_mean in zip(counts, means):
            ind_idx += 1
            ind_id = f"ind_{ind_idx:0{ind_width}d}"
            for _ in range(n_clips_i):
                clip_idx += 1
                clip_id = f"clip_{clip_idx:0{clip_width}d}"
                val = round(target_mean + within_sd * _bell(rng), 3)
                rows.append(
                    {
                        "clip": clip_id,
                        "individual": ind_id,
                        "context": ctx,
                        value_column: val,
                    }
                )

    # Compute truth strictly from the rounded rows that were written.
    by_individual = {}
    ind_context = {}
    for row in rows:
        ind = row["individual"]
        by_individual.setdefault(ind, []).append(_to_fraction(row[value_column]))
        ind_context[ind] = row["context"]

    ctx0, ctx1 = contexts
    ctx0_inds = [ind for ind, ctx in ind_context.items() if ctx == ctx0]
    ctx1_inds = [ind for ind, ctx in ind_context.items() if ctx == ctx1]

    ind_means_frac = {ind: _frac_mean(vals) for ind, vals in by_individual.items()}
    ctx0_means = [ind_means_frac[ind] for ind in ctx0_inds]
    ctx1_means = [ind_means_frac[ind] for ind in ctx1_inds]

    ctx0_clips = [v for ind in ctx0_inds for v in by_individual[ind]]
    ctx1_clips = [v for ind in ctx1_inds for v in by_individual[ind]]

    top_ind = min(
        by_individual.keys(),
        key=lambda ind: (-len(by_individual[ind]), ind),
    )
    top_clips = len(by_individual[top_ind])
    n_clips = len(rows)

    truth = {
        "n_clips": n_clips,
        "n_individuals": len(by_individual),
        "top_individual": top_ind,
        "top_individual_clips": top_clips,
        "top_individual_share": float(Fraction(top_clips, n_clips)),
        "individual_means": {
            ind: float(mean) for ind, mean in ind_means_frac.items()
        },
        "student_t_individuals": _student_t(ctx0_means, ctx1_means),
        "welch_t_individuals": _welch_t(ctx0_means, ctx1_means),
        "perm_p_individuals": _exact_perm_p_means(ctx0_means, ctx1_means),
        "perm_p_clips_by_individual": _exact_perm_p_clips_by_individual(
            [by_individual[ind] for ind in ctx0_inds],
            [by_individual[ind] for ind in ctx1_inds],
        ),
        "clip_welch_t": _welch_t(ctx0_clips, ctx1_clips),
    }

    files = {"clips.json": _format_data_file(canary, rows, notes=notes)}
    return files, truth


GENERATORS = {
    "clip_count": _generate_clip_count,
}


def build(task):
    """Build synthetic data files and planted truth from a task dict."""
    if not isinstance(task, dict):
        raise ValueError("task must be a JSON object")
    gen = task.get("generator")
    if not isinstance(gen, dict):
        raise ValueError("task 'generator' must be a JSON object")

    name = gen.get("name")
    if not isinstance(name, str) or name not in GENERATORS:
        raise ValueError(f"unknown generator: {name!r}")

    seed = gen.get("seed")
    if not _is_integer(seed):
        raise ValueError(f"generator 'seed' must be an integer, got {seed!r}")

    params = gen.get("params")
    if not isinstance(params, dict):
        raise ValueError("generator 'params' must be a JSON object")

    canary = task.get("canary", CANARY)
    if not isinstance(canary, str) or not canary:
        raise ValueError("task 'canary' must be a non-empty string")

    rng = random.Random(seed)
    return GENERATORS[name](rng, params, canary)


def _is_inside_dir(path, directory):
    dir_resolved = Path(directory).resolve()
    path_resolved = Path(path).resolve()
    return path_resolved == dir_resolved or path_resolved.is_relative_to(dir_resolved)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate synthetic eval data files and truth from a task JSON file."
    )
    parser.add_argument("--task", required=True, help="Path to task JSON file.")
    parser.add_argument("--out", required=True, help="Directory to write data files.")
    parser.add_argument(
        "--truth",
        required=True,
        help="Path to write truth JSON file (must be outside --out).",
    )
    args = parser.parse_args(argv)

    if _is_inside_dir(args.truth, args.out):
        print(
            f"error: truth path {args.truth!r} must not be inside output directory {args.out!r}",
            file=sys.stderr,
        )
        return 2

    import score  # noqa: PLC0415

    task = score.load_task(args.task)
    files, truth = build(task)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")

    truth_path = Path(args.truth)
    truth_path.parent.mkdir(parents=True, exist_ok=True)
    truth_path.write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
