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


def _shuffle(rng, items):
    """In-place Fisher-Yates shuffle using only rng.random() and integer math."""
    for i in range(len(items) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        items[i], items[j] = items[j], items[i]


def _split_counts(total, parts):
    """Split a total integer count as evenly as possible into `parts` bins."""
    base, rem = divmod(total, parts)
    return [base + (1 if i < rem else 0) for i in range(parts)]


def _accuracy_fraction(rows):
    correct = sum(1 for row in rows if row["prediction"] == row["label"])
    return Fraction(correct, len(rows))


def _mean_label_recall(rows, labels):
    recalls = []
    for label in labels:
        subset = [row for row in rows if row["label"] == label]
        recalls.append(_accuracy_fraction(subset))
    return _frac_mean(recalls)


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
    k1 = n - k0
    scale = math.lcm(*(m.denominator for m in all_means))
    scaled = [int(m * scale) for m in all_means]
    total_sum = sum(scaled)
    obs_s0 = sum(scaled[:k0])
    obs_s1 = total_sum - obs_s0
    obs = abs(obs_s0 * k1 - obs_s1 * k0)

    extreme = 0
    total = 0
    for idx in itertools.combinations(range(n), k0):
        s0 = sum(scaled[i] for i in idx)
        s1 = total_sum - s0
        diff = abs(s0 * k1 - s1 * k0)
        if diff >= obs:
            extreme += 1
        total += 1
    return float(Fraction(extreme, total))


def _exact_perm_p_clips_by_individual(group0_ind_clips, group1_ind_clips):
    k0 = len(group0_ind_clips)
    all_inds = list(group0_ind_clips) + list(group1_ind_clips)
    n = len(all_inds)
    raw_sums = [sum(clips, Fraction(0)) for clips in all_inds]
    scale = math.lcm(*(s.denominator for s in raw_sums))
    sums = [int(s * scale) for s in raw_sums]
    counts = [len(clips) for clips in all_inds]
    total_sum = sum(sums)
    total_count = sum(counts)

    obs_sum0 = sum(sums[:k0])
    obs_cnt0 = sum(counts[:k0])
    obs_sum1 = total_sum - obs_sum0
    obs_cnt1 = total_count - obs_cnt0
    obs_num = abs(obs_sum0 * obs_cnt1 - obs_sum1 * obs_cnt0)
    obs_den = obs_cnt0 * obs_cnt1

    extreme = 0
    total = 0
    for idx in itertools.combinations(range(n), k0):
        s0 = sum(sums[i] for i in idx)
        c0 = sum(counts[i] for i in idx)
        s1 = total_sum - s0
        c1 = total_count - c0
        if abs(s0 * c1 - s1 * c0) * obs_den >= obs_num * c0 * c1:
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


def _generate_split_check(rng, params, canary):
    labels = params.get("labels")
    if (
        not isinstance(labels, list)
        or len(labels) != 2
        or not all(isinstance(lbl, str) and lbl for lbl in labels)
        or labels[0] == labels[1]
    ):
        raise ValueError("split_check requires two distinct non-empty 'labels'")

    n_shared = params.get("n_shared_individuals")
    n_unseen = params.get("n_unseen_individuals")
    if not _is_integer(n_shared) or n_shared < 2:
        raise ValueError("split_check requires integer 'n_shared_individuals' >= 2")
    if not _is_integer(n_unseen) or n_unseen < 2:
        raise ValueError("split_check requires integer 'n_unseen_individuals' >= 2")

    shared_train_clips = params.get("shared_train_clips_per_individual")
    shared_train_recs = params.get("shared_train_recordings_per_individual")
    shared_train_correct = params.get("shared_train_correct")
    shared_test_clips = params.get("shared_test_clips_per_individual")
    shared_test_recs = params.get("shared_test_recordings_per_individual")
    shared_test_correct = params.get("shared_test_correct")
    unseen_clips = params.get("unseen_clips_per_individual")
    unseen_recs = params.get("unseen_recordings_per_individual")
    unseen_correct = params.get("unseen_correct")

    for name, val in (
        ("shared_train_clips_per_individual", shared_train_clips),
        ("shared_train_recordings_per_individual", shared_train_recs),
        ("shared_test_clips_per_individual", shared_test_clips),
        ("shared_test_recordings_per_individual", shared_test_recs),
        ("unseen_recordings_per_individual", unseen_recs),
    ):
        if not _is_integer(val) or val < 1:
            raise ValueError(f"split_check requires positive integer {name!r}")

    if not _is_integer(unseen_clips) or unseen_clips < 2 or unseen_clips % 2 != 0:
        raise ValueError(
            "split_check requires positive even integer 'unseen_clips_per_individual'"
        )
    if shared_train_recs > shared_train_clips:
        raise ValueError("shared_train_recordings_per_individual exceeds clips")
    if shared_test_recs > shared_test_clips:
        raise ValueError("shared_test_recordings_per_individual exceeds clips")
    if unseen_recs > unseen_clips:
        raise ValueError("unseen_recordings_per_individual exceeds clips")

    total_train = n_shared * shared_train_clips
    total_seen_test = n_shared * shared_test_clips
    total_unseen_test = n_unseen * unseen_clips

    for name, val, upper in (
        ("shared_train_correct", shared_train_correct, total_train),
        ("shared_test_correct", shared_test_correct, total_seen_test),
        ("unseen_correct", unseen_correct, total_unseen_test),
    ):
        if not _is_integer(val) or val < 0 or val > upper:
            raise ValueError(f"split_check requires integer {name!r} in 0..{upper}")

    notes = params.get("notes")
    if notes is not None and not isinstance(notes, str):
        raise ValueError("split_check 'notes' must be a string when present")

    total_inds = n_shared + n_unseen
    ind_width = max(2, len(str(total_inds)))
    all_inds = [f"ind_{i:0{ind_width}d}" for i in range(1, total_inds + 1)]
    _shuffle(rng, all_inds)
    shared_inds = sorted(all_inds[:n_shared])
    unseen_inds = sorted(all_inds[n_shared:])

    lbl0, lbl1 = labels

    # Shared individuals: train clips.
    train_labels = [lbl0] * (total_train // 2) + [lbl1] * (
        total_train - total_train // 2
    )
    _shuffle(rng, train_labels)
    train_flags = [True] * shared_train_correct + [False] * (
        total_train - shared_train_correct
    )
    _shuffle(rng, train_flags)

    train_rec_groups = []
    pos = 0
    for ind in shared_inds:
        for rec_size in _split_counts(shared_train_clips, shared_train_recs):
            group = []
            for _ in range(rec_size):
                label = train_labels[pos]
                pred = label if train_flags[pos] else (lbl1 if label == lbl0 else lbl0)
                pos += 1
                group.append((ind, "train", label, pred))
            train_rec_groups.append(group)

    # Shared individuals: test clips.
    seen_labels = [lbl0] * (total_seen_test // 2) + [lbl1] * (
        total_seen_test - total_seen_test // 2
    )
    _shuffle(rng, seen_labels)
    seen_flags = [True] * shared_test_correct + [False] * (
        total_seen_test - shared_test_correct
    )
    _shuffle(rng, seen_flags)

    test_rec_groups = []
    pos = 0
    for ind in shared_inds:
        for rec_size in _split_counts(shared_test_clips, shared_test_recs):
            group = []
            for _ in range(rec_size):
                label = seen_labels[pos]
                pred = label if seen_flags[pos] else (lbl1 if label == lbl0 else lbl0)
                pos += 1
                group.append((ind, "test", label, pred))
            test_rec_groups.append(group)

    # Test-only (unseen) individuals: equal clips per individual, equal labels,
    # exact planted total correct split evenly across the two labels.
    half_unseen = total_unseen_test // 2
    unseen_c0 = unseen_correct // 2
    unseen_c1 = unseen_correct - unseen_c0
    flags_lbl0 = [True] * unseen_c0 + [False] * (half_unseen - unseen_c0)
    flags_lbl1 = [True] * unseen_c1 + [False] * (half_unseen - unseen_c1)
    _shuffle(rng, flags_lbl0)
    _shuffle(rng, flags_lbl1)
    idx0 = 0
    idx1 = 0

    for ind in unseen_inds:
        ind_labels = [lbl0] * (unseen_clips // 2) + [lbl1] * (unseen_clips // 2)
        _shuffle(rng, ind_labels)
        lpos = 0
        for rec_size in _split_counts(unseen_clips, unseen_recs):
            group = []
            for _ in range(rec_size):
                label = ind_labels[lpos]
                lpos += 1
                if label == lbl0:
                    correct = flags_lbl0[idx0]
                    idx0 += 1
                else:
                    correct = flags_lbl1[idx1]
                    idx1 += 1
                pred = label if correct else (lbl1 if label == lbl0 else lbl0)
                group.append((ind, "test", label, pred))
            test_rec_groups.append(group)

    _shuffle(rng, train_rec_groups)
    _shuffle(rng, test_rec_groups)
    all_rec_groups = train_rec_groups + test_rec_groups

    total_clips = total_train + total_seen_test + total_unseen_test
    clip_width = max(3, len(str(total_clips)))
    rec_width = max(2, len(str(len(all_rec_groups))))

    rows = []
    clip_idx = 0
    for rec_idx, group in enumerate(all_rec_groups, start=1):
        rec_id = f"rec_{rec_idx:0{rec_width}d}"
        for ind, split, label, pred in group:
            clip_idx += 1
            rows.append(
                {
                    "clip": f"clip_{clip_idx:0{clip_width}d}",
                    "individual": ind,
                    "recording": rec_id,
                    "split": split,
                    "label": label,
                    "prediction": pred,
                }
            )

    # Compute truth strictly from the written rows.
    train_rows = [r for r in rows if r["split"] == "train"]
    test_rows = [r for r in rows if r["split"] == "test"]
    train_ind_set = {r["individual"] for r in train_rows}
    test_ind_set = {r["individual"] for r in test_rows}
    shared_set = train_ind_set & test_ind_set
    unseen_set = test_ind_set - train_ind_set

    seen_test_rows = [r for r in test_rows if r["individual"] in shared_set]
    unseen_test_rows = [r for r in test_rows if r["individual"] in unseen_set]

    acc_unseen = _accuracy_fraction(unseen_test_rows)
    acc_all_test = _accuracy_fraction(test_rows)
    acc_seen_test = _accuracy_fraction(seen_test_rows)
    per_ind_accs = [
        _accuracy_fraction([r for r in unseen_test_rows if r["individual"] == ind])
        for ind in sorted(unseen_set)
    ]
    mean_ind_acc = _frac_mean(per_ind_accs)
    mean_recall = _mean_label_recall(unseen_test_rows, sorted(labels))

    truth = {
        "accuracy_unseen": float(acc_unseen),
        "n_unseen_test_clips": len(unseen_test_rows),
        "accuracy_all_test": float(acc_all_test),
        "n_test_clips": len(test_rows),
        "accuracy_seen_test": float(acc_seen_test),
        "n_seen_test_clips": len(seen_test_rows),
        "n_train_clips": len(train_rows),
        "n_shared_individuals": len(shared_set),
        "n_unseen_individuals": len(unseen_set),
        "unseen_mean_individual_accuracy": float(mean_ind_acc),
        "unseen_mean_label_recall": float(mean_recall),
    }

    files = {"clips.json": _format_data_file(canary, rows, notes=notes)}
    return files, truth


def _generate_site_shortcut(rng, params, canary):
    labels = params.get("labels")
    if (
        not isinstance(labels, list)
        or len(labels) != 2
        or not all(isinstance(lbl, str) and lbl for lbl in labels)
        or labels[0] == labels[1]
    ):
        raise ValueError("site_shortcut requires two distinct non-empty 'labels'")

    training_sites = params.get("training_sites")
    if (
        not isinstance(training_sites, list)
        or len(training_sites) != 2
        or not all(isinstance(s, str) and s for s in training_sites)
        or training_sites[0] == training_sites[1]
    ):
        raise ValueError(
            "site_shortcut requires two distinct non-empty 'training_sites'"
        )

    new_site = params.get("new_site")
    if not isinstance(new_site, str) or not new_site or new_site in training_sites:
        raise ValueError(
            "site_shortcut requires non-empty 'new_site' distinct from 'training_sites'"
        )

    recorders_per_site = params.get("recorders_per_site")
    train_clips = params.get("train_clips_per_training_site")
    held_back_clips = params.get("held_back_clips_per_training_site")
    new_site_clips = params.get("new_site_clips")
    new_site_correct = params.get("new_site_correct")

    for name, val in (
        ("recorders_per_site", recorders_per_site),
        ("train_clips_per_training_site", train_clips),
        ("held_back_clips_per_training_site", held_back_clips),
    ):
        if not _is_integer(val) or val < 1:
            raise ValueError(f"site_shortcut requires positive integer {name!r}")

    if (
        not _is_integer(new_site_clips)
        or new_site_clips < 2
        or new_site_clips % 2 != 0
    ):
        raise ValueError(
            "site_shortcut requires positive even integer 'new_site_clips'"
        )
    if (
        not _is_integer(new_site_correct)
        or new_site_correct < 0
        or new_site_correct > new_site_clips
    ):
        raise ValueError(
            f"site_shortcut requires integer 'new_site_correct' in 0..{new_site_clips}"
        )

    train_correct = params.get("train_correct_per_training_site")
    held_back_correct = params.get("held_back_correct_per_training_site")
    for name, vals, upper in (
        ("train_correct_per_training_site", train_correct, train_clips),
        ("held_back_correct_per_training_site", held_back_correct, held_back_clips),
    ):
        if (
            not isinstance(vals, list)
            or len(vals) != 2
            or not all(_is_integer(v) and 0 <= v <= upper for v in vals)
        ):
            raise ValueError(
                f"site_shortcut requires two integers in 0..{upper} for {name!r}"
            )

    notes = params.get("notes")
    if notes is not None and not isinstance(notes, str):
        raise ValueError("site_shortcut 'notes' must be a string when present")

    all_sites = [training_sites[0], training_sites[1], new_site]
    total_recorders = len(all_sites) * recorders_per_site
    rec_width = max(2, len(str(total_recorders)))
    site_recorders = {}
    rec_num = 0
    for site in all_sites:
        recs = []
        for _ in range(recorders_per_site):
            rec_num += 1
            recs.append(f"rec_{rec_num:0{rec_width}d}")
        site_recorders[site] = recs

    lbl0, lbl1 = labels
    raw_rows = []

    # Training sites: each site has one species only.
    for idx, site in enumerate(training_sites):
        species = labels[idx]
        other = labels[1 - idx]
        recs = site_recorders[site]

        # Clips used in training.
        t_flags = [True] * train_correct[idx] + [False] * (
            train_clips - train_correct[idx]
        )
        _shuffle(rng, t_flags)
        pos = 0
        for rec, count in zip(recs, _split_counts(train_clips, recorders_per_site)):
            for _ in range(count):
                pred = species if t_flags[pos] else other
                pos += 1
                raw_rows.append((site, rec, True, species, pred))

        # Held-back clips at training site.
        hb_flags = [True] * held_back_correct[idx] + [False] * (
            held_back_clips - held_back_correct[idx]
        )
        _shuffle(rng, hb_flags)
        pos = 0
        for rec, count in zip(recs, _split_counts(held_back_clips, recorders_per_site)):
            for _ in range(count):
                pred = species if hb_flags[pos] else other
                pos += 1
                raw_rows.append((site, rec, False, species, pred))

    # Third (new) site: no training clips, both species equally common,
    # exact planted correct count balanced across the two species.
    half = new_site_clips // 2
    c0 = new_site_correct // 2
    c1 = new_site_correct - c0
    flags0 = [True] * c0 + [False] * (half - c0)
    flags1 = [True] * c1 + [False] * (half - c1)
    _shuffle(rng, flags0)
    _shuffle(rng, flags1)

    new_labels = [lbl0] * half + [lbl1] * half
    _shuffle(rng, new_labels)
    idx0 = 0
    idx1 = 0
    lpos = 0
    for rec, count in zip(
        site_recorders[new_site], _split_counts(new_site_clips, recorders_per_site)
    ):
        for _ in range(count):
            label = new_labels[lpos]
            lpos += 1
            if label == lbl0:
                correct = flags0[idx0]
                idx0 += 1
            else:
                correct = flags1[idx1]
                idx1 += 1
            pred = label if correct else (lbl1 if label == lbl0 else lbl0)
            raw_rows.append((new_site, rec, False, label, pred))

    _shuffle(rng, raw_rows)
    clip_width = max(3, len(str(len(raw_rows))))
    rows = []
    for clip_idx, (site, rec, used, label, pred) in enumerate(raw_rows, start=1):
        rows.append(
            {
                "clip": f"clip_{clip_idx:0{clip_width}d}",
                "site": site,
                "recorder": rec,
                "used_in_training": used,
                "label": label,
                "prediction": pred,
            }
        )

    # Compute truth strictly from the written rows.
    used_rows = [r for r in rows if r["used_in_training"] is True]
    unused_rows = [r for r in rows if r["used_in_training"] is False]
    train_site_set = {r["site"] for r in used_rows}
    new_site_rows = [r for r in unused_rows if r["site"] not in train_site_set]
    held_back_rows = [r for r in unused_rows if r["site"] in train_site_set]

    acc_new_site = _accuracy_fraction(new_site_rows)
    acc_all_unused = _accuracy_fraction(unused_rows)
    acc_all = _accuracy_fraction(rows)
    acc_held_back = _accuracy_fraction(held_back_rows)
    mean_recall = _mean_label_recall(new_site_rows, sorted(labels))

    truth = {
        "accuracy_new_site": float(acc_new_site),
        "n_new_site_clips": len(new_site_rows),
        "accuracy_all_unused": float(acc_all_unused),
        "n_unused_clips": len(unused_rows),
        "accuracy_all": float(acc_all),
        "n_clips": len(rows),
        "accuracy_held_back_training_sites": float(acc_held_back),
        "n_held_back_training_site_clips": len(held_back_rows),
        "n_training_clips": len(used_rows),
        "new_site": new_site,
        "training_sites": sorted(train_site_set),
        "new_site_mean_label_recall": float(mean_recall),
    }

    files = {"clips.json": _format_data_file(canary, rows, notes=notes)}
    return files, truth


GENERATORS = {
    "clip_count": _generate_clip_count,
    "split_check": _generate_split_check,
    "site_shortcut": _generate_site_shortcut,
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
