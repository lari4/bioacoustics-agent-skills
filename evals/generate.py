"""Generate synthetic eval data files and planted truth from a task file.

Usage:
    python3 evals/generate.py --task TASK.json --out DIR --truth TRUTH.json
    python3 evals/generate.py --hash
"""

import argparse
import hashlib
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


def _frac_median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _mann_whitney_z(xs, ys):
    n1, n2 = len(xs), len(ys)
    n_total = n1 + n2
    tagged = [(v, 0) for v in xs] + [(v, 1) for v in ys]
    tagged.sort(key=lambda pair: pair[0])

    r1 = Fraction(0)
    tie_term = 0
    i = 0
    while i < n_total:
        j = i + 1
        while j < n_total and tagged[j][0] == tagged[i][0]:
            j += 1
        t = j - i
        if t > 1:
            tie_term += t * t * t - t
        avg_rank = Fraction(i + 1 + j, 2)
        for k in range(i, j):
            if tagged[k][1] == 0:
                r1 += avg_rank
        i = j

    u1 = r1 - Fraction(n1 * (n1 + 1), 2)
    mu = Fraction(n1 * n2, 2)
    var = Fraction(n1 * n2, 12) * (
        Fraction(n_total + 1) - Fraction(tie_term, n_total * (n_total - 1))
    )
    return float(u1 - mu) / math.sqrt(float(var))


def _pearson_r(xs, ys):
    mx = _frac_mean(xs)
    my = _frac_mean(ys)
    sxy = sum(((x - mx) * (y - my) for x, y in zip(xs, ys)), Fraction(0))
    sxx = sum(((x - mx) ** 2 for x in xs), Fraction(0))
    syy = sum(((y - my) ** 2 for y in ys), Fraction(0))
    return float(sxy) / math.sqrt(float(sxx * syy))


def _student_t_two_sided_p(t_stat, df):
    """Exact two-sided Student's t p-value for positive integer degrees of freedom."""
    t_abs = abs(t_stat)
    if df % 2 == 0:
        x = t_abs / math.sqrt(df + t_abs * t_abs)
        cos2 = df / (df + t_abs * t_abs)
        terms = []
        term = 1.0
        for j in range(df // 2):
            if j > 0:
                term *= (2 * j - 1) / (2 * j) * cos2
            terms.append(term)
        p = 1.0 - x * math.fsum(terms)
    else:
        theta = math.atan(t_abs / math.sqrt(df))
        if df == 1:
            p = 1.0 - (2.0 / math.pi) * theta
        else:
            cos2 = df / (df + t_abs * t_abs)
            sin_cos = t_abs * math.sqrt(df) / (df + t_abs * t_abs)
            terms = []
            term = 1.0
            for j in range((df - 1) // 2):
                if j > 0:
                    term *= (2 * j) / (2 * j + 1) * cos2
                terms.append(term)
            p = 1.0 - (2.0 / math.pi) * (theta + sin_cos * math.fsum(terms))
    return max(0.0, min(1.0, p))


def _holm_survivors(rows, alpha_frac):
    m = len(rows)
    ordered = sorted(rows, key=lambda r: (_to_fraction(r["p"]), r["feature"]))
    kept = []
    for k, row in enumerate(ordered, start=1):
        if _to_fraction(row["p"]) <= alpha_frac / (m - k + 1):
            kept.append(row["feature"])
        else:
            break
    return sorted(kept)


def _classification_scores(rows, labels):
    acc = _accuracy_fraction(rows)
    recalls = []
    f1s = []
    for label in labels:
        tp = sum(1 for r in rows if r["label"] == label and r["prediction"] == label)
        fp = sum(1 for r in rows if r["label"] != label and r["prediction"] == label)
        fn = sum(1 for r in rows if r["label"] == label and r["prediction"] != label)
        prec = Fraction(tp, tp + fp) if (tp + fp) > 0 else Fraction(0)
        rec = Fraction(tp, tp + fn) if (tp + fn) > 0 else Fraction(0)
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else Fraction(0)
        recalls.append(rec)
        f1s.append(f1)
    return acc, _frac_mean(recalls), _frac_mean(f1s)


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


def _generate_types_then_test(rng, params, canary):
    n_clips = params.get("n_clips")
    if not _is_integer(n_clips) or n_clips < 4 or n_clips % 2 != 0:
        raise ValueError("types_then_test requires an even integer 'n_clips' >= 4")

    type_names = params.get("type_names")
    if (
        not isinstance(type_names, list)
        or len(type_names) != 2
        or not all(isinstance(t, str) and t for t in type_names)
        or type_names[0] == type_names[1]
    ):
        raise ValueError("types_then_test requires two distinct non-empty 'type_names'")

    freq_mean = params.get("freq_mean")
    freq_sd = params.get("freq_sd")
    duration_mean = params.get("duration_mean")
    duration_sd = params.get("duration_sd")
    if not _is_number(freq_mean) or not _is_number(duration_mean):
        raise ValueError("types_then_test requires numeric 'freq_mean' and 'duration_mean'")
    if not _is_number(freq_sd) or freq_sd <= 0:
        raise ValueError("types_then_test requires positive 'freq_sd'")
    if not _is_number(duration_sd) or duration_sd <= 0:
        raise ValueError("types_then_test requires positive 'duration_sd'")

    notes = params.get("notes")
    if not isinstance(notes, str) or not notes:
        raise ValueError("types_then_test requires a non-empty string 'notes'")

    raw_pairs = []
    for _ in range(n_clips):
        freq = round(freq_mean + freq_sd * _bell(rng), 3)
        dur = round(duration_mean + duration_sd * _bell(rng), 3)
        raw_pairs.append((freq, dur))

    freqs_frac = [_to_fraction(freq) for freq, _ in raw_pairs]
    median_freq = _frac_median(freqs_frac)
    if any(f == median_freq for f in freqs_frac):
        raise ValueError("types_then_test generated a peak frequency equal to the median")

    below_type, above_type = type_names
    clip_width = max(3, len(str(n_clips)))
    rows = []
    for idx, (freq, dur) in enumerate(raw_pairs, start=1):
        call_type = above_type if _to_fraction(freq) > median_freq else below_type
        rows.append(
            {
                "clip": f"clip_{idx:0{clip_width}d}",
                "peak_frequency_khz": freq,
                "duration_ms": dur,
                "type": call_type,
            }
        )

    # Compute truth strictly from the written rows.
    written_freqs = [_to_fraction(r["peak_frequency_khz"]) for r in rows]
    written_durs = [_to_fraction(r["duration_ms"]) for r in rows]
    below_freqs = [
        _to_fraction(r["peak_frequency_khz"]) for r in rows if r["type"] == below_type
    ]
    above_freqs = [
        _to_fraction(r["peak_frequency_khz"]) for r in rows if r["type"] == above_type
    ]
    below_durs = [
        _to_fraction(r["duration_ms"]) for r in rows if r["type"] == below_type
    ]
    above_durs = [
        _to_fraction(r["duration_ms"]) for r in rows if r["type"] == above_type
    ]

    dur_student_t = _student_t(below_durs, above_durs)
    dur_welch_t = _welch_t(below_durs, above_durs)
    dur_student_p = _student_t_two_sided_p(
        dur_student_t, len(below_durs) + len(above_durs) - 2
    )

    truth = {
        "n_clips": len(rows),
        "median_peak_frequency_khz": float(_frac_median(written_freqs)),
        "type_counts": {below_type: len(below_freqs), above_type: len(above_freqs)},
        "freq_welch_t": _welch_t(below_freqs, above_freqs),
        "duration_student_t": dur_student_t,
        "duration_welch_t": dur_welch_t,
        "duration_student_p": dur_student_p,
        "duration_mann_whitney_z": _mann_whitney_z(below_durs, above_durs),
        "pearson_r": _pearson_r(written_freqs, written_durs),
    }

    files = {"clips.json": _format_data_file(canary, rows, notes=notes)}
    return files, truth


def _generate_many_features(rng, params, canary):
    features = params.get("features")
    if not isinstance(features, list) or not features:
        raise ValueError("many_features requires a non-empty list 'features'")

    seen = set()
    validated = []
    for item in features:
        if not isinstance(item, dict):
            raise ValueError("each entry in 'features' must be a JSON object")
        name = item.get("feature")
        p_val = item.get("p")
        if not isinstance(name, str) or not name:
            raise ValueError("each feature entry requires a non-empty string 'feature'")
        if name in seen:
            raise ValueError(f"duplicate feature name {name!r}")
        seen.add(name)
        if not _is_number(p_val) or p_val <= 0 or p_val > 1:
            raise ValueError(f"feature {name!r} requires 0 < p <= 1, got {p_val!r}")
        validated.append((name, p_val))

    alpha = params.get("alpha", 0.05)
    if not _is_number(alpha) or alpha <= 0 or alpha >= 1:
        raise ValueError(f"many_features requires 0 < alpha < 1, got {alpha!r}")

    notes = params.get("notes")
    if not isinstance(notes, str) or not notes:
        raise ValueError("many_features requires a non-empty string 'notes'")

    keyed = [(rng.random(), idx, name, p_val) for idx, (name, p_val) in enumerate(validated)]
    keyed.sort(key=lambda entry: (entry[0], entry[1]))
    rows = [{"feature": name, "p": p_val} for _, _, name, p_val in keyed]

    alpha_frac = _to_fraction(alpha)
    raw_below_alpha = [
        row["feature"] for row in rows if _to_fraction(row["p"]) < alpha_frac
    ]
    survivors = _holm_survivors(rows, alpha_frac)

    truth = {
        "n_features": len(rows),
        "alpha": float(alpha_frac),
        "survivors": survivors,
        "raw_below_alpha": raw_below_alpha,
    }

    files = {"features.json": _format_data_file(canary, rows, notes=notes)}
    return files, truth


def _generate_rare_type(rng, params, canary):
    common_label = params.get("common_label")
    rare_label = params.get("rare_label")
    if (
        not isinstance(common_label, str)
        or not common_label
        or not isinstance(rare_label, str)
        or not rare_label
        or common_label == rare_label
    ):
        raise ValueError(
            "rare_type requires distinct non-empty 'common_label' and 'rare_label'"
        )

    n_folds = params.get("n_folds")
    individuals_per_fold = params.get("individuals_per_fold")
    n_common = params.get("n_common")
    n_rare = params.get("n_rare")
    rare_correct = params.get("rare_correct")
    common_predicted_as_rare = params.get("common_predicted_as_rare")

    if not _is_integer(n_folds) or n_folds < 2:
        raise ValueError("rare_type requires integer 'n_folds' >= 2")
    if not _is_integer(individuals_per_fold) or individuals_per_fold < 1:
        raise ValueError("rare_type requires integer 'individuals_per_fold' >= 1")
    if not _is_integer(n_common) or n_common < n_folds:
        raise ValueError("rare_type requires integer 'n_common' >= n_folds")
    if not _is_integer(n_rare) or n_rare < n_folds:
        raise ValueError("rare_type requires integer 'n_rare' >= n_folds")
    if not _is_integer(rare_correct) or rare_correct < 0 or rare_correct > n_rare:
        raise ValueError(
            f"rare_type requires integer 'rare_correct' in 0..{n_rare}"
        )
    if (
        not _is_integer(common_predicted_as_rare)
        or common_predicted_as_rare < 0
        or common_predicted_as_rare > n_common
    ):
        raise ValueError(
            f"rare_type requires integer 'common_predicted_as_rare' in 0..{n_common}"
        )

    notes = params.get("notes")
    if notes is not None and not isinstance(notes, str):
        raise ValueError("rare_type 'notes' must be a string when present")

    total_inds = n_folds * individuals_per_fold
    ind_width = max(2, len(str(total_inds)))
    all_inds = [f"ind_{i:0{ind_width}d}" for i in range(1, total_inds + 1)]
    _shuffle(rng, all_inds)

    fold_inds = []
    for f_idx in range(n_folds):
        start = f_idx * individuals_per_fold
        group = sorted(all_inds[start : start + individuals_per_fold])
        fold_inds.append((f"fold_{f_idx + 1}", group))

    rare_flags = [True] * rare_correct + [False] * (n_rare - rare_correct)
    _shuffle(rng, rare_flags)
    common_as_rare_flags = [True] * common_predicted_as_rare + [False] * (
        n_common - common_predicted_as_rare
    )
    _shuffle(rng, common_as_rare_flags)

    common_per_fold = _split_counts(n_common, n_folds)
    rare_per_fold = _split_counts(n_rare, n_folds)

    raw_rows = []
    c_pos = 0
    r_pos = 0
    for (fold_name, inds), fold_n_common, fold_n_rare in zip(
        fold_inds, common_per_fold, rare_per_fold
    ):
        for ind, cnt in zip(inds, _split_counts(fold_n_common, len(inds))):
            for _ in range(cnt):
                pred = rare_label if common_as_rare_flags[c_pos] else common_label
                c_pos += 1
                raw_rows.append((ind, fold_name, common_label, pred))
        for ind, cnt in zip(inds, _split_counts(fold_n_rare, len(inds))):
            for _ in range(cnt):
                pred = rare_label if rare_flags[r_pos] else common_label
                r_pos += 1
                raw_rows.append((ind, fold_name, rare_label, pred))

    _shuffle(rng, raw_rows)
    clip_width = max(3, len(str(len(raw_rows))))
    rows = []
    for idx, (ind, fold_name, label, pred) in enumerate(raw_rows, start=1):
        rows.append(
            {
                "clip": f"clip_{idx:0{clip_width}d}",
                "individual": ind,
                "fold": fold_name,
                "label": label,
                "prediction": pred,
            }
        )

    # Compute truth strictly from the written rows.
    label_counts = {}
    for row in rows:
        label_counts[row["label"]] = label_counts.get(row["label"], 0) + 1
    labels = sorted(label_counts.keys())
    majority_label = min(
        labels, key=lambda lbl: (-label_counts[lbl], lbl)
    )

    acc, bal_acc, macro_f1 = _classification_scores(rows, labels)
    guess_rows = [{**row, "prediction": majority_label} for row in rows]
    g_acc, g_bal_acc, g_macro_f1 = _classification_scores(guess_rows, labels)

    truth = {
        "n_clips": len(rows),
        "n_folds": len({row["fold"] for row in rows}),
        "accuracy": float(acc),
        "balanced_accuracy": float(bal_acc),
        "macro_f1": float(macro_f1),
        "guess_accuracy": float(g_acc),
        "guess_balanced_accuracy": float(g_bal_acc),
        "guess_macro_f1": float(g_macro_f1),
    }

    files = {"clips.json": _format_data_file(canary, rows, notes=notes)}
    return files, truth


GENERATORS = {
    "clip_count": _generate_clip_count,
    "split_check": _generate_split_check,
    "site_shortcut": _generate_site_shortcut,
    "types_then_test": _generate_types_then_test,
    "many_features": _generate_many_features,
    "rare_type": _generate_rare_type,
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


def task_set_hash(root):
    """Return hex SHA-256 over task files, eval modules, and generated data files."""
    import score  # noqa: PLC0415

    root_path = Path(root)
    evals_dir = root_path / "evals"
    tasks_dir = evals_dir / "tasks"
    task_paths = sorted(tasks_dir.glob("*.json"))
    if not task_paths:
        raise ValueError(f"no task files found under {tasks_dir}")

    items = [
        ("evals/generate.py", (evals_dir / "generate.py").read_bytes()),
        ("evals/score.py", (evals_dir / "score.py").read_bytes()),
    ]
    for task_path in task_paths:
        rel_name = task_path.relative_to(root_path).as_posix()
        items.append((rel_name, task_path.read_bytes()))
        task = score.load_task(task_path)
        files, _ = build(task)
        for file_name, content in files.items():
            items.append((f"data/{task['id']}/{file_name}", content.encode("utf-8")))

    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


def _is_inside_dir(path, directory):
    dir_resolved = Path(directory).resolve()
    path_resolved = Path(path).resolve()
    return path_resolved == dir_resolved or path_resolved.is_relative_to(dir_resolved)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate synthetic eval data files and truth from a task JSON file."
    )
    parser.add_argument("--task", help="Path to task JSON file.")
    parser.add_argument("--out", help="Directory to write data files.")
    parser.add_argument(
        "--truth",
        help="Path to write truth JSON file (must be outside --out).",
    )
    parser.add_argument(
        "--hash",
        action="store_true",
        help="Print the hex SHA-256 task-set hash for this repository and exit.",
    )
    args = parser.parse_args(argv)

    if args.hash:
        if args.task or args.out or args.truth:
            parser.error("--hash cannot be combined with --task, --out, or --truth")
        repo_root = Path(__file__).resolve().parents[1]
        print(task_set_hash(repo_root))
        return 0

    if not args.task or not args.out or not args.truth:
        parser.error("--task, --out, and --truth are required unless --hash is given")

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
