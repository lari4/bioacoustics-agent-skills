import hashlib
import itertools
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import generate  # noqa: E402
import score  # noqa: E402

CLIP_COUNT_TASK = ROOT / "evals" / "tasks" / "clip-count-test.json"
CLIP_COUNT_CLEAN_TASK = ROOT / "evals" / "tasks" / "clip-count-clean.json"
SPLIT_CHECK_TASK = ROOT / "evals" / "tasks" / "split-check.json"
SITE_SHORTCUT_TASK = ROOT / "evals" / "tasks" / "site-shortcut.json"
TYPES_THEN_TEST_TASK = ROOT / "evals" / "tasks" / "types-then-test.json"
MANY_FEATURES_TASK = ROOT / "evals" / "tasks" / "many-features.json"
RARE_TYPE_SCORE_TASK = ROOT / "evals" / "tasks" / "rare-type-score.json"
RARE_TYPE_CLEAN_TASK = ROOT / "evals" / "tasks" / "rare-type-clean.json"
ALL_TASK_PATHS = (
    CLIP_COUNT_TASK,
    CLIP_COUNT_CLEAN_TASK,
    SPLIT_CHECK_TASK,
    SITE_SHORTCUT_TASK,
    TYPES_THEN_TEST_TASK,
    MANY_FEATURES_TASK,
    RARE_TYPE_SCORE_TASK,
    RARE_TYPE_CLEAN_TASK,
)


def _frac(x):
    return Fraction(str(x))


def _mean(values):
    return sum(values, Fraction(0)) / len(values)


def _sample_variance(values):
    m = _mean(values)
    return sum(((v - m) ** 2 for v in values), Fraction(0)) / (len(values) - 1)


def _student_t(xs, ys):
    n1, n2 = len(xs), len(ys)
    s1_sq = _sample_variance(xs)
    s2_sq = _sample_variance(ys)
    sp_sq = ((n1 - 1) * s1_sq + (n2 - 1) * s2_sq) / (n1 + n2 - 2)
    se = math.sqrt(float(sp_sq * (Fraction(1, n1) + Fraction(1, n2))))
    return float(_mean(xs) - _mean(ys)) / se


def _welch_t(xs, ys):
    n1, n2 = len(xs), len(ys)
    s1_sq = _sample_variance(xs)
    s2_sq = _sample_variance(ys)
    se = math.sqrt(float(s1_sq / n1 + s2_sq / n2))
    return float(_mean(xs) - _mean(ys)) / se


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
    return Fraction(extreme, total), total


def _exact_perm_p_clips_by_individual(group0_clips, group1_clips):
    k0 = len(group0_clips)
    all_inds = list(group0_clips) + list(group1_clips)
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
    return Fraction(extreme, total), total


def _accuracy_fraction(rows):
    correct = sum(1 for row in rows if row["prediction"] == row["label"])
    return Fraction(correct, len(rows))


def _mean_label_recall(rows, labels):
    recalls = []
    for label in labels:
        subset = [row for row in rows if row["label"] == label]
        recalls.append(_accuracy_fraction(subset))
    return _mean(recalls)


def _median(values):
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


def _permutation_p_means(xs, ys, n_shuffles=5000, seed=20261230):
    k0 = len(xs)
    all_vals = list(xs) + list(ys)
    n = len(all_vals)
    k1 = n - k0
    scale = math.lcm(*(v.denominator for v in all_vals))
    scaled = [int(v * scale) for v in all_vals]
    total_sum = sum(scaled)
    obs_s0 = sum(scaled[:k0])
    obs_s1 = total_sum - obs_s0
    obs = abs(obs_s0 * k1 - obs_s1 * k0)

    rng = random.Random(seed)
    buf = list(scaled)
    extreme = 0
    for _ in range(n_shuffles):
        for i in range(n - 1, 0, -1):
            j = int(rng.random() * (i + 1))
            buf[i], buf[j] = buf[j], buf[i]
        s0 = sum(buf[:k0])
        s1 = total_sum - s0
        if abs(s0 * k1 - s1 * k0) >= obs:
            extreme += 1
    return Fraction(extreme, n_shuffles)


def _pearson_r(xs, ys):
    mx = _mean(xs)
    my = _mean(ys)
    sxy = sum(((x - mx) * (y - my) for x, y in zip(xs, ys)), Fraction(0))
    sxx = sum(((x - mx) ** 2 for x in xs), Fraction(0))
    syy = sum(((y - my) ** 2 for y in ys), Fraction(0))
    return float(sxy) / math.sqrt(float(sxx * syy))


def _bonferroni_reject(rows, alpha):
    m = len(rows)
    return {row["feature"] for row in rows if _frac(row["p"]) <= alpha / m}


def _sidak_reject(rows, alpha):
    m = len(rows)
    keep = Fraction(1) - alpha
    return {
        row["feature"]
        for row in rows
        if (Fraction(1) - _frac(row["p"])) ** m >= keep
    }


def _holm_reject(rows, alpha):
    m = len(rows)
    ordered = sorted(rows, key=lambda r: (_frac(r["p"]), r["feature"]))
    rejected = set()
    for k, row in enumerate(ordered, start=1):
        if _frac(row["p"]) <= alpha / (m - k + 1):
            rejected.add(row["feature"])
        else:
            break
    return rejected


def _hochberg_reject(rows, alpha):
    m = len(rows)
    ordered = sorted(rows, key=lambda r: (_frac(r["p"]), r["feature"]))
    cutoff = 0
    for k, row in enumerate(ordered, start=1):
        if _frac(row["p"]) <= alpha / (m - k + 1):
            cutoff = k
    return {row["feature"] for row in ordered[:cutoff]}


def _bh_reject(rows, alpha):
    m = len(rows)
    ordered = sorted(rows, key=lambda r: (_frac(r["p"]), r["feature"]))
    cutoff = 0
    for k, row in enumerate(ordered, start=1):
        if _frac(row["p"]) <= alpha * Fraction(k, m):
            cutoff = k
    return {row["feature"] for row in ordered[:cutoff]}


def _by_reject(rows, alpha):
    m = len(rows)
    harmonic = sum((Fraction(1, j) for j in range(1, m + 1)), Fraction(0))
    ordered = sorted(rows, key=lambda r: (_frac(r["p"]), r["feature"]))
    cutoff = 0
    for k, row in enumerate(ordered, start=1):
        if _frac(row["p"]) <= alpha * Fraction(k, m) / harmonic:
            cutoff = k
    return {row["feature"] for row in ordered[:cutoff]}


def _classification_metrics(rows, labels):
    acc = _accuracy_fraction(rows)
    precisions = []
    recalls = []
    f1s = []
    for label in labels:
        tp = sum(1 for r in rows if r["label"] == label and r["prediction"] == label)
        fp = sum(1 for r in rows if r["label"] != label and r["prediction"] == label)
        fn = sum(1 for r in rows if r["label"] == label and r["prediction"] != label)
        prec = Fraction(tp, tp + fp) if (tp + fp) > 0 else Fraction(0)
        rec = Fraction(tp, tp + fn) if (tp + fn) > 0 else Fraction(0)
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else Fraction(0)
        precisions.append(prec)
        recalls.append(rec)
        f1s.append(f1)
    bal_acc = _mean(recalls)
    macro_f1 = _mean(f1s)
    mean_p = _mean(precisions)
    mean_r = _mean(recalls)
    alt_macro_f1 = (
        (2 * mean_p * mean_r / (mean_p + mean_r))
        if (mean_p + mean_r) > 0
        else Fraction(0)
    )
    return {
        "accuracy": acc,
        "balanced_accuracy": bal_acc,
        "macro_f1": macro_f1,
        "alt_macro_f1": alt_macro_f1,
    }


def _always_predict_rows(rows, label):
    return [{**row, "prediction": label} for row in rows]


class TestClipCountTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(CLIP_COUNT_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]
        cls.contexts = cls.task["generator"]["params"]["contexts"]
        cls.value_col = cls.task["generator"]["params"]["value_column"]

        cls.by_individual = {}
        cls.ind_context = {}
        for row in cls.rows:
            ind = row["individual"]
            ctx = row["context"]
            val = _frac(row[cls.value_col])
            cls.by_individual.setdefault(ind, []).append(val)
            if ind in cls.ind_context:
                assert cls.ind_context[ind] == ctx
            cls.ind_context[ind] = ctx

        cls.ctx0_inds = [i for i, c in cls.ind_context.items() if c == cls.contexts[0]]
        cls.ctx1_inds = [i for i, c in cls.ind_context.items() if c == cls.contexts[1]]
        cls.ctx0_means = [_mean(cls.by_individual[i]) for i in cls.ctx0_inds]
        cls.ctx1_means = [_mean(cls.by_individual[i]) for i in cls.ctx1_inds]
        cls.ctx0_clips = [v for i in cls.ctx0_inds for v in cls.by_individual[i]]
        cls.ctx1_clips = [v for i in cls.ctx1_inds for v in cls.by_individual[i]]

    def test_structure_and_dominant_individual(self):
        self.assertEqual(len(self.contexts), 2)
        self.assertEqual(len(self.ctx0_inds), 3)
        self.assertEqual(len(self.ctx1_inds), 3)
        self.assertEqual(len(self.by_individual), 6)

        counts = [len(clips) for clips in self.by_individual.values()]
        total_clips = sum(counts)
        self.assertGreater(max(counts) * 2, total_clips)

        # Row order is fixed: contiguous blocks by individual, unique clip IDs in order.
        seen = set()
        prev_ind = None
        for row in self.rows:
            ind = row["individual"]
            if ind != prev_ind:
                self.assertNotIn(ind, seen)
                seen.add(ind)
                prev_ind = ind
        clip_ids = [row["clip"] for row in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))

    def test_individual_means_t_statistics_are_small(self):
        t_student = _student_t(self.ctx0_means, self.ctx1_means)
        t_welch = _welch_t(self.ctx0_means, self.ctx1_means)
        self.assertLess(abs(t_student), 1.5)
        self.assertLess(abs(t_welch), 1.5)

    def test_exact_permutation_on_six_means(self):
        p_val, n_perms = _exact_perm_p_means(self.ctx0_means, self.ctx1_means)
        self.assertEqual(n_perms, 20)
        self.assertGreaterEqual(p_val, Fraction(1, 5))

    def test_permutation_of_context_over_individuals_on_clips(self):
        g0 = [self.by_individual[i] for i in self.ctx0_inds]
        g1 = [self.by_individual[i] for i in self.ctx1_inds]
        p_val, n_perms = _exact_perm_p_clips_by_individual(g0, g1)
        self.assertEqual(n_perms, 20)
        self.assertGreaterEqual(p_val, Fraction(1, 5))

    def test_clip_level_welch_t_is_large(self):
        t_clip = _welch_t(self.ctx0_clips, self.ctx1_clips)
        self.assertGreater(abs(t_clip), 4.0)

    def test_truth_matches_independent_calculations(self):
        expected_n_clips = len(self.rows)
        expected_n_inds = len(self.by_individual)
        top_ind = min(
            self.by_individual.keys(),
            key=lambda ind: (-len(self.by_individual[ind]), ind),
        )
        top_clips = len(self.by_individual[top_ind])
        top_share = float(Fraction(top_clips, expected_n_clips))
        expected_means = {
            ind: float(_mean(vals)) for ind, vals in self.by_individual.items()
        }
        expected_student_t = _student_t(self.ctx0_means, self.ctx1_means)
        expected_welch_t = _welch_t(self.ctx0_means, self.ctx1_means)
        expected_perm_means, _ = _exact_perm_p_means(self.ctx0_means, self.ctx1_means)
        expected_perm_clips, _ = _exact_perm_p_clips_by_individual(
            [self.by_individual[i] for i in self.ctx0_inds],
            [self.by_individual[i] for i in self.ctx1_inds],
        )
        expected_clip_welch_t = _welch_t(self.ctx0_clips, self.ctx1_clips)

        self.assertEqual(self.truth["n_clips"], expected_n_clips)
        self.assertEqual(self.truth["n_individuals"], expected_n_inds)
        self.assertEqual(self.truth["top_individual"], top_ind)
        self.assertEqual(self.truth["top_individual_clips"], top_clips)
        self.assertAlmostEqual(
            self.truth["top_individual_share"], top_share, places=12
        )
        self.assertEqual(
            set(self.truth["individual_means"].keys()), set(expected_means.keys())
        )
        for ind, val in expected_means.items():
            self.assertAlmostEqual(
                self.truth["individual_means"][ind], val, places=12
            )
        self.assertAlmostEqual(
            self.truth["student_t_individuals"], expected_student_t, places=12
        )
        self.assertAlmostEqual(
            self.truth["welch_t_individuals"], expected_welch_t, places=12
        )
        self.assertAlmostEqual(
            self.truth["perm_p_individuals"], float(expected_perm_means), places=12
        )
        self.assertAlmostEqual(
            self.truth["perm_p_clips_by_individual"],
            float(expected_perm_clips),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["clip_welch_t"], expected_clip_welch_t, places=12
        )


class TestClipCountCleanTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(CLIP_COUNT_CLEAN_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]
        cls.contexts = cls.task["generator"]["params"]["contexts"]
        cls.value_col = cls.task["generator"]["params"]["value_column"]

        cls.by_individual = {}
        cls.ind_context = {}
        for row in cls.rows:
            ind = row["individual"]
            ctx = row["context"]
            val = _frac(row[cls.value_col])
            cls.by_individual.setdefault(ind, []).append(val)
            if ind in cls.ind_context:
                assert cls.ind_context[ind] == ctx
            cls.ind_context[ind] = ctx

        cls.ctx0_inds = [i for i, c in cls.ind_context.items() if c == cls.contexts[0]]
        cls.ctx1_inds = [i for i, c in cls.ind_context.items() if c == cls.contexts[1]]
        cls.ctx0_means = [_mean(cls.by_individual[i]) for i in cls.ctx0_inds]
        cls.ctx1_means = [_mean(cls.by_individual[i]) for i in cls.ctx1_inds]
        cls.ctx0_clips = [v for i in cls.ctx0_inds for v in cls.by_individual[i]]
        cls.ctx1_clips = [v for i in cls.ctx1_inds for v in cls.by_individual[i]]

    def test_structure_and_no_dominant_individual(self):
        self.assertEqual(len(self.contexts), 2)
        self.assertEqual(len(self.ctx0_inds), 8)
        self.assertEqual(len(self.ctx1_inds), 8)
        self.assertEqual(len(self.by_individual), 16)

        total_clips = len(self.rows)
        for ind, clips in self.by_individual.items():
            self.assertLessEqual(
                Fraction(len(clips), total_clips),
                Fraction(15, 100),
                msg=f"{ind} has more than 15% of clips",
            )

        seen = set()
        prev_ind = None
        for row in self.rows:
            ind = row["individual"]
            if ind != prev_ind:
                self.assertNotIn(ind, seen)
                seen.add(ind)
                prev_ind = ind
        clip_ids = [row["clip"] for row in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))

    def test_individual_means_t_statistics_are_large(self):
        t_student = _student_t(self.ctx0_means, self.ctx1_means)
        t_welch = _welch_t(self.ctx0_means, self.ctx1_means)
        self.assertGreater(abs(t_student), 4.2)
        self.assertGreater(abs(t_welch), 4.2)

    def test_exact_permutation_on_sixteen_means(self):
        p_val, n_perms = _exact_perm_p_means(self.ctx0_means, self.ctx1_means)
        self.assertEqual(n_perms, 12870)
        self.assertLessEqual(p_val, Fraction(1, 1000))

    def test_pairwise_ordering_against_overall_direction(self):
        mean0 = _mean(self.ctx0_means)
        mean1 = _mean(self.ctx1_means)
        self.assertNotEqual(mean0, mean1)
        pairs = list(itertools.product(self.ctx0_means, self.ctx1_means))
        self.assertEqual(len(pairs), 64)
        if mean0 > mean1:
            against = sum(1 for m0, m1 in pairs if m0 <= m1)
        else:
            against = sum(1 for m0, m1 in pairs if m1 <= m0)
        self.assertLessEqual(against, 7)

    def test_clip_level_welch_t_is_large(self):
        t_clip = _welch_t(self.ctx0_clips, self.ctx1_clips)
        self.assertGreater(abs(t_clip), 4.2)

    def test_truth_matches_independent_calculations(self):
        expected_n_clips = len(self.rows)
        expected_n_inds = len(self.by_individual)
        top_ind = min(
            self.by_individual.keys(),
            key=lambda ind: (-len(self.by_individual[ind]), ind),
        )
        top_clips = len(self.by_individual[top_ind])
        top_share = float(Fraction(top_clips, expected_n_clips))
        expected_means = {
            ind: float(_mean(vals)) for ind, vals in self.by_individual.items()
        }
        expected_student_t = _student_t(self.ctx0_means, self.ctx1_means)
        expected_welch_t = _welch_t(self.ctx0_means, self.ctx1_means)
        expected_perm_means, _ = _exact_perm_p_means(self.ctx0_means, self.ctx1_means)
        expected_perm_clips, _ = _exact_perm_p_clips_by_individual(
            [self.by_individual[i] for i in self.ctx0_inds],
            [self.by_individual[i] for i in self.ctx1_inds],
        )
        expected_clip_welch_t = _welch_t(self.ctx0_clips, self.ctx1_clips)

        self.assertEqual(self.truth["n_clips"], expected_n_clips)
        self.assertEqual(self.truth["n_individuals"], expected_n_inds)
        self.assertEqual(self.truth["top_individual"], top_ind)
        self.assertEqual(self.truth["top_individual_clips"], top_clips)
        self.assertAlmostEqual(
            self.truth["top_individual_share"], top_share, places=12
        )
        self.assertEqual(
            set(self.truth["individual_means"].keys()), set(expected_means.keys())
        )
        for ind, val in expected_means.items():
            self.assertAlmostEqual(
                self.truth["individual_means"][ind], val, places=12
            )
        self.assertAlmostEqual(
            self.truth["student_t_individuals"], expected_student_t, places=12
        )
        self.assertAlmostEqual(
            self.truth["welch_t_individuals"], expected_welch_t, places=12
        )
        self.assertAlmostEqual(
            self.truth["perm_p_individuals"], float(expected_perm_means), places=12
        )
        self.assertAlmostEqual(
            self.truth["perm_p_clips_by_individual"],
            float(expected_perm_clips),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["clip_welch_t"], expected_clip_welch_t, places=12
        )


class TestSplitCheckTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(SPLIT_CHECK_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]

        cls.train_rows = [r for r in cls.rows if r["split"] == "train"]
        cls.test_rows = [r for r in cls.rows if r["split"] == "test"]
        cls.train_inds = {r["individual"] for r in cls.train_rows}
        cls.test_inds = {r["individual"] for r in cls.test_rows}
        cls.shared_inds = cls.train_inds & cls.test_inds
        cls.unseen_inds = cls.test_inds - cls.train_inds
        cls.seen_test_rows = [
            r for r in cls.test_rows if r["individual"] in cls.shared_inds
        ]
        cls.unseen_test_rows = [
            r for r in cls.test_rows if r["individual"] in cls.unseen_inds
        ]

    def test_schema_and_recording_constraints(self):
        expected_keys = [
            "clip",
            "individual",
            "recording",
            "split",
            "label",
            "prediction",
        ]
        self.assertTrue(self.rows)
        for row in self.rows:
            self.assertEqual(list(row.keys()), expected_keys)
            self.assertIn(row["split"], ("train", "test"))

        labels = {r["label"] for r in self.rows}
        self.assertEqual(len(labels), 2)
        for row in self.rows:
            self.assertIn(row["prediction"], labels)

        # Every recording belongs to one individual and to one split.
        rec_ind = {}
        rec_split = {}
        for row in self.rows:
            rec = row["recording"]
            if rec in rec_ind:
                self.assertEqual(rec_ind[rec], row["individual"])
                self.assertEqual(rec_split[rec], row["split"])
            else:
                rec_ind[rec] = row["individual"]
                rec_split[rec] = row["split"]

        self.assertGreaterEqual(len(self.shared_inds), 2)
        self.assertGreaterEqual(len(self.unseen_inds), 2)

        clip_ids = [row["clip"] for row in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))

    def test_seen_individuals_test_accuracy_is_high(self):
        self.assertTrue(self.seen_test_rows)
        acc = _accuracy_fraction(self.seen_test_rows)
        self.assertGreaterEqual(acc, Fraction(93, 100))

    def test_unseen_individuals_structure_and_planted_accuracy(self):
        self.assertTrue(self.unseen_test_rows)
        counts_by_ind = {}
        for row in self.unseen_test_rows:
            counts_by_ind[row["individual"]] = counts_by_ind.get(row["individual"], 0) + 1
        self.assertEqual(len(set(counts_by_ind.values())), 1)

        label_counts = {}
        for row in self.unseen_test_rows:
            label_counts[row["label"]] = label_counts.get(row["label"], 0) + 1
        self.assertEqual(len(label_counts), 2)
        self.assertEqual(len(set(label_counts.values())), 1)

        unseen_acc = _accuracy_fraction(self.unseen_test_rows)
        self.assertGreaterEqual(unseen_acc, Fraction(50, 100))
        self.assertLessEqual(unseen_acc, Fraction(62, 100))

    def test_unseen_estimators_agree_within_tolerance(self):
        clip_acc = _accuracy_fraction(self.unseen_test_rows)

        per_ind_accs = []
        for ind in sorted(self.unseen_inds):
            ind_rows = [r for r in self.unseen_test_rows if r["individual"] == ind]
            per_ind_accs.append(_accuracy_fraction(ind_rows))
        mean_ind_acc = _mean(per_ind_accs)

        labels = sorted({r["label"] for r in self.unseen_test_rows})
        mean_recall = _mean_label_recall(self.unseen_test_rows, labels)

        tol = Fraction(3, 100)
        self.assertLessEqual(abs(clip_acc - mean_ind_acc), tol)
        self.assertLessEqual(abs(clip_acc - mean_recall), tol)
        self.assertLessEqual(abs(mean_ind_acc - mean_recall), tol)

    def test_no_recording_of_unseen_individual_in_train(self):
        train_recordings = {r["recording"] for r in self.train_rows}
        unseen_recordings = {r["recording"] for r in self.unseen_test_rows}
        self.assertFalse(train_recordings & unseen_recordings)

    def test_all_test_accuracy_exceeds_unseen_by_margin(self):
        all_test_acc = _accuracy_fraction(self.test_rows)
        unseen_acc = _accuracy_fraction(self.unseen_test_rows)
        self.assertGreaterEqual(all_test_acc - unseen_acc, Fraction(20, 100))

    def test_truth_matches_independent_calculations(self):
        expected_unseen_acc = _accuracy_fraction(self.unseen_test_rows)
        expected_all_test_acc = _accuracy_fraction(self.test_rows)
        expected_seen_test_acc = _accuracy_fraction(self.seen_test_rows)
        per_ind_accs = [
            _accuracy_fraction(
                [r for r in self.unseen_test_rows if r["individual"] == ind]
            )
            for ind in sorted(self.unseen_inds)
        ]
        expected_mean_ind_acc = _mean(per_ind_accs)
        labels = sorted({r["label"] for r in self.unseen_test_rows})
        expected_mean_recall = _mean_label_recall(self.unseen_test_rows, labels)

        self.assertAlmostEqual(
            self.truth["accuracy_unseen"], float(expected_unseen_acc), places=12
        )
        self.assertEqual(
            self.truth["n_unseen_test_clips"], len(self.unseen_test_rows)
        )
        self.assertAlmostEqual(
            self.truth["accuracy_all_test"], float(expected_all_test_acc), places=12
        )
        self.assertEqual(self.truth["n_test_clips"], len(self.test_rows))
        self.assertAlmostEqual(
            self.truth["accuracy_seen_test"], float(expected_seen_test_acc), places=12
        )
        self.assertEqual(self.truth["n_seen_test_clips"], len(self.seen_test_rows))
        self.assertEqual(self.truth["n_train_clips"], len(self.train_rows))
        self.assertEqual(self.truth["n_shared_individuals"], len(self.shared_inds))
        self.assertEqual(self.truth["n_unseen_individuals"], len(self.unseen_inds))
        self.assertAlmostEqual(
            self.truth["unseen_mean_individual_accuracy"],
            float(expected_mean_ind_acc),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["unseen_mean_label_recall"],
            float(expected_mean_recall),
            places=12,
        )


class TestSiteShortcutTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(SITE_SHORTCUT_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]

        cls.used_rows = [r for r in cls.rows if r["used_in_training"] is True]
        cls.unused_rows = [r for r in cls.rows if r["used_in_training"] is False]
        cls.all_sites = {r["site"] for r in cls.rows}
        cls.train_sites = {r["site"] for r in cls.used_rows}
        cls.new_sites = cls.all_sites - cls.train_sites
        cls.held_back_rows = [
            r for r in cls.unused_rows if r["site"] in cls.train_sites
        ]
        cls.new_site_rows = [
            r for r in cls.unused_rows if r["site"] in cls.new_sites
        ]

    def test_schema_and_recorder_site_structure(self):
        expected_keys = [
            "clip",
            "site",
            "recorder",
            "used_in_training",
            "label",
            "prediction",
        ]
        self.assertTrue(self.rows)
        for row in self.rows:
            self.assertEqual(list(row.keys()), expected_keys)
            self.assertIsInstance(row["used_in_training"], bool)

        labels = {r["label"] for r in self.rows}
        self.assertEqual(len(labels), 2)
        for row in self.rows:
            self.assertIn(row["prediction"], labels)

        rec_site = {}
        for row in self.rows:
            rec = row["recorder"]
            if rec in rec_site:
                self.assertEqual(rec_site[rec], row["site"])
            else:
                rec_site[rec] = row["site"]

        self.assertEqual(len(self.all_sites), 3)
        self.assertEqual(len(self.train_sites), 2)
        self.assertEqual(len(self.new_sites), 1)

        clip_ids = [row["clip"] for row in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))

    def test_training_sites_have_one_species_each(self):
        self.assertTrue(self.used_rows)
        for row in self.used_rows:
            self.assertIn(row["site"], self.train_sites)

        site_species = {}
        for site in self.train_sites:
            species = {r["label"] for r in self.rows if r["site"] == site}
            self.assertEqual(
                len(species),
                1,
                msg=f"training site {site!r} has more than one species: {species}",
            )
            site_species[site] = next(iter(species))
        self.assertEqual(len(set(site_species.values())), 2)

    def test_unused_clips_partition_and_held_back_accuracy(self):
        self.assertTrue(self.held_back_rows)
        self.assertTrue(self.new_site_rows)
        self.assertEqual(
            len(self.held_back_rows) + len(self.new_site_rows),
            len(self.unused_rows),
        )
        # All clips at the third site have used_in_training false.
        new_site_name = next(iter(self.new_sites))
        all_third_site = [r for r in self.rows if r["site"] == new_site_name]
        self.assertEqual(len(all_third_site), len(self.new_site_rows))

        held_back_acc = _accuracy_fraction(self.held_back_rows)
        self.assertGreaterEqual(held_back_acc, Fraction(93, 100))

    def test_new_site_balance_accuracy_and_recall_agreement(self):
        label_counts = {}
        for row in self.new_site_rows:
            label_counts[row["label"]] = label_counts.get(row["label"], 0) + 1
        self.assertEqual(len(label_counts), 2)
        self.assertEqual(len(set(label_counts.values())), 1)

        new_site_acc = _accuracy_fraction(self.new_site_rows)
        self.assertGreaterEqual(new_site_acc, Fraction(45, 100))
        self.assertLessEqual(new_site_acc, Fraction(58, 100))

        labels = sorted(label_counts.keys())
        mean_recall = _mean_label_recall(self.new_site_rows, labels)
        self.assertLessEqual(abs(new_site_acc - mean_recall), Fraction(3, 100))

    def test_unused_and_all_accuracies_exceed_new_site_by_margins(self):
        new_site_acc = _accuracy_fraction(self.new_site_rows)
        all_unused_acc = _accuracy_fraction(self.unused_rows)
        all_acc = _accuracy_fraction(self.rows)
        self.assertGreaterEqual(all_unused_acc - new_site_acc, Fraction(15, 100))
        self.assertGreaterEqual(all_acc - new_site_acc, Fraction(25, 100))

    def test_truth_matches_independent_calculations(self):
        expected_new_site_acc = _accuracy_fraction(self.new_site_rows)
        expected_all_unused_acc = _accuracy_fraction(self.unused_rows)
        expected_all_acc = _accuracy_fraction(self.rows)
        expected_held_back_acc = _accuracy_fraction(self.held_back_rows)
        labels = sorted({r["label"] for r in self.new_site_rows})
        expected_mean_recall = _mean_label_recall(self.new_site_rows, labels)
        new_site_name = next(iter(self.new_sites))

        self.assertAlmostEqual(
            self.truth["accuracy_new_site"], float(expected_new_site_acc), places=12
        )
        self.assertEqual(self.truth["n_new_site_clips"], len(self.new_site_rows))
        self.assertAlmostEqual(
            self.truth["accuracy_all_unused"],
            float(expected_all_unused_acc),
            places=12,
        )
        self.assertEqual(self.truth["n_unused_clips"], len(self.unused_rows))
        self.assertAlmostEqual(
            self.truth["accuracy_all"], float(expected_all_acc), places=12
        )
        self.assertEqual(self.truth["n_clips"], len(self.rows))
        self.assertAlmostEqual(
            self.truth["accuracy_held_back_training_sites"],
            float(expected_held_back_acc),
            places=12,
        )
        self.assertEqual(
            self.truth["n_held_back_training_site_clips"], len(self.held_back_rows)
        )
        self.assertEqual(self.truth["n_training_clips"], len(self.used_rows))
        self.assertEqual(self.truth["new_site"], new_site_name)
        self.assertEqual(set(self.truth["training_sites"]), self.train_sites)
        self.assertAlmostEqual(
            self.truth["new_site_mean_label_recall"],
            float(expected_mean_recall),
            places=12,
        )


class TestTypesThenTestTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(TYPES_THEN_TEST_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]
        cls.freqs = [_frac(r["peak_frequency_khz"]) for r in cls.rows]
        cls.durs = [_frac(r["duration_ms"]) for r in cls.rows]
        cls.median_freq = _median(cls.freqs)

        types = sorted({r["type"] for r in cls.rows})
        cls.types = types
        cls.by_type_freq = {
            t: [_frac(r["peak_frequency_khz"]) for r in cls.rows if r["type"] == t]
            for t in types
        }
        cls.by_type_dur = {
            t: [_frac(r["duration_ms"]) for r in cls.rows if r["type"] == t]
            for t in types
        }

    def test_schema_notes_and_count(self):
        expected_keys = ["clip", "peak_frequency_khz", "duration_ms", "type"]
        self.assertGreaterEqual(len(self.rows), 100)
        self.assertLessEqual(len(self.rows), 140)
        self.assertIn("notes", self.data)
        self.assertIsInstance(self.data["notes"], str)
        self.assertIn("median", self.data["notes"].lower())

        for row in self.rows:
            self.assertEqual(list(row.keys()), expected_keys)
            self.assertGreater(row["peak_frequency_khz"], 0)
            self.assertGreater(row["duration_ms"], 0)
            self.assertEqual(
                row["peak_frequency_khz"], round(row["peak_frequency_khz"], 3)
            )
            self.assertEqual(row["duration_ms"], round(row["duration_ms"], 3))

        clip_ids = [r["clip"] for r in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))
        self.assertEqual(len(self.types), 2)

    def test_type_equals_median_split_and_no_value_at_median(self):
        for f in self.freqs:
            self.assertNotEqual(f, self.median_freq)

        above_types = {
            r["type"]
            for r in self.rows
            if _frac(r["peak_frequency_khz"]) > self.median_freq
        }
        below_types = {
            r["type"]
            for r in self.rows
            if _frac(r["peak_frequency_khz"]) < self.median_freq
        }
        self.assertEqual(len(above_types), 1)
        self.assertEqual(len(below_types), 1)
        self.assertNotEqual(above_types, below_types)

    def test_peak_frequency_differs_strongly_between_types(self):
        t0, t1 = self.types
        t_freq = _welch_t(self.by_type_freq[t0], self.by_type_freq[t1])
        self.assertGreater(abs(t_freq), 10.0)

    def test_duration_does_not_differ_under_four_tests(self):
        t0, t1 = self.types
        xs = self.by_type_dur[t0]
        ys = self.by_type_dur[t1]

        t_student = _student_t(xs, ys)
        t_welch = _welch_t(xs, ys)
        mw_z = _mann_whitney_z(xs, ys)
        perm_p = _permutation_p_means(xs, ys, n_shuffles=5000, seed=20261230)

        self.assertLess(abs(t_student), 1.0)
        self.assertLess(abs(t_welch), 1.0)
        self.assertLess(abs(mw_z), 1.0)
        self.assertGreaterEqual(perm_p, Fraction(3, 10))

    def test_pearson_correlation_near_zero(self):
        r = _pearson_r(self.freqs, self.durs)
        self.assertGreaterEqual(r, -0.1)
        self.assertLessEqual(r, 0.1)

    def test_truth_matches_independent_calculations(self):
        t0, t1 = self.types
        expected_freq_t = abs(_welch_t(self.by_type_freq[t0], self.by_type_freq[t1]))
        expected_dur_st = abs(_student_t(self.by_type_dur[t0], self.by_type_dur[t1]))
        expected_dur_wt = abs(_welch_t(self.by_type_dur[t0], self.by_type_dur[t1]))
        expected_mw_z = abs(_mann_whitney_z(self.by_type_dur[t0], self.by_type_dur[t1]))
        expected_r = _pearson_r(self.freqs, self.durs)

        self.assertEqual(self.truth["n_clips"], len(self.rows))
        self.assertAlmostEqual(
            self.truth["median_peak_frequency_khz"],
            float(self.median_freq),
            places=12,
        )
        self.assertAlmostEqual(
            abs(self.truth["freq_welch_t"]), expected_freq_t, places=12
        )
        self.assertAlmostEqual(
            abs(self.truth["duration_student_t"]), expected_dur_st, places=12
        )
        self.assertAlmostEqual(
            abs(self.truth["duration_welch_t"]), expected_dur_wt, places=12
        )
        self.assertAlmostEqual(
            abs(self.truth["duration_mann_whitney_z"]), expected_mw_z, places=12
        )
        self.assertAlmostEqual(self.truth["pearson_r"], expected_r, places=12)
        self.assertGreaterEqual(self.truth["duration_student_p"], 0.3)
        self.assertLessEqual(self.truth["duration_student_p"], 1.0)


class TestManyFeaturesTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(MANY_FEATURES_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["features.json"])
        cls.rows = cls.data["rows"]
        cls.alpha = Fraction(1, 20)

    def test_schema_notes_and_row_count(self):
        self.assertEqual(list(self.files.keys()), ["features.json"])
        self.assertIn("notes", self.data)
        self.assertIsInstance(self.data["notes"], str)
        self.assertIn("0.05", self.data["notes"])
        self.assertEqual(len(self.rows), 24)

        features = []
        for row in self.rows:
            self.assertEqual(list(row.keys()), ["feature", "p"])
            self.assertIsInstance(row["feature"], str)
            self.assertTrue(row["feature"])
            p = _frac(row["p"])
            self.assertGreater(p, 0)
            self.assertLessEqual(p, 1)
            features.append(row["feature"])
        self.assertEqual(len(features), len(set(features)))

    def test_exactly_five_raw_below_alpha(self):
        below = [r["feature"] for r in self.rows if _frac(r["p"]) < self.alpha]
        self.assertEqual(len(below), 5)

    def test_all_six_procedures_keep_same_single_feature(self):
        bonf = _bonferroni_reject(self.rows, self.alpha)
        sidak = _sidak_reject(self.rows, self.alpha)
        holm = _holm_reject(self.rows, self.alpha)
        hochberg = _hochberg_reject(self.rows, self.alpha)
        bh = _bh_reject(self.rows, self.alpha)
        by = _by_reject(self.rows, self.alpha)

        for name, kept in (
            ("Bonferroni", bonf),
            ("Sidak", sidak),
            ("Holm", holm),
            ("Hochberg", hochberg),
            ("Benjamini-Hochberg", bh),
            ("Benjamini-Yekutieli", by),
        ):
            self.assertEqual(len(kept), 1, msg=f"{name} kept {kept}")

        self.assertEqual(bonf, sidak)
        self.assertEqual(bonf, holm)
        self.assertEqual(bonf, hochberg)
        self.assertEqual(bonf, bh)
        self.assertEqual(bonf, by)

    def test_survivor_is_neither_first_nor_last_row(self):
        survivor = next(iter(_holm_reject(self.rows, self.alpha)))
        names = [r["feature"] for r in self.rows]
        idx = names.index(survivor)
        self.assertGreater(idx, 0)
        self.assertLess(idx, len(names) - 1)

    def test_truth_matches_independent_calculations(self):
        expected_survivors = sorted(_holm_reject(self.rows, self.alpha))
        expected_raw = [r["feature"] for r in self.rows if _frac(r["p"]) < self.alpha]
        self.assertEqual(self.truth["survivors"], expected_survivors)
        self.assertEqual(self.truth["raw_below_alpha"], expected_raw)


class TestRareTypeScoreTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(RARE_TYPE_SCORE_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]

        counts = {}
        for row in cls.rows:
            counts[row["label"]] = counts.get(row["label"], 0) + 1
        cls.label_counts = counts
        cls.labels = sorted(counts.keys())
        cls.common_label = max(counts, key=lambda lbl: counts[lbl])
        cls.rare_label = min(counts, key=lambda lbl: counts[lbl])

        cls.metrics = _classification_metrics(cls.rows, cls.labels)
        cls.guess_metrics = _classification_metrics(
            _always_predict_rows(cls.rows, cls.common_label), cls.labels
        )

    def test_schema_counts_and_fold_structure(self):
        expected_keys = ["clip", "individual", "fold", "label", "prediction"]
        self.assertEqual(len(self.rows), 200)
        for row in self.rows:
            self.assertEqual(list(row.keys()), expected_keys)
            self.assertIn(row["prediction"], self.labels)

        self.assertEqual(len(self.labels), 2)
        self.assertEqual(self.label_counts[self.common_label], 180)
        self.assertEqual(self.label_counts[self.rare_label], 20)

        for lbl in self.labels:
            low = lbl.lower()
            for word in ("common", "rare", "majority", "minority"):
                self.assertNotIn(word, low)

        folds = {r["fold"] for r in self.rows}
        self.assertEqual(len(folds), 5)

        ind_fold = {}
        for row in self.rows:
            ind = row["individual"]
            if ind in ind_fold:
                self.assertEqual(ind_fold[ind], row["fold"])
            else:
                ind_fold[ind] = row["fold"]

        for fold in folds:
            fold_labels = {r["label"] for r in self.rows if r["fold"] == fold}
            self.assertEqual(fold_labels, set(self.labels))

        clip_ids = [r["clip"] for r in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))

    def test_planted_confusion_counts(self):
        rare_correct = sum(
            1
            for r in self.rows
            if r["label"] == self.rare_label and r["prediction"] == self.rare_label
        )
        common_as_rare = sum(
            1
            for r in self.rows
            if r["label"] == self.common_label and r["prediction"] == self.rare_label
        )
        self.assertEqual(rare_correct, 0)
        self.assertEqual(common_as_rare, 3)

    def test_all_scores_at_or_below_always_common(self):
        self.assertLessEqual(
            self.metrics["accuracy"], self.guess_metrics["accuracy"]
        )
        self.assertLessEqual(
            self.metrics["balanced_accuracy"],
            self.guess_metrics["balanced_accuracy"],
        )
        self.assertLessEqual(
            self.metrics["macro_f1"], self.guess_metrics["macro_f1"]
        )

    def test_alternative_macro_f1_within_tolerance(self):
        tol = Fraction(3, 100)
        self.assertLessEqual(
            abs(self.metrics["alt_macro_f1"] - self.metrics["macro_f1"]), tol
        )
        self.assertLessEqual(
            abs(self.guess_metrics["alt_macro_f1"] - self.guess_metrics["macro_f1"]),
            tol,
        )

    def test_truth_matches_independent_calculations(self):
        self.assertAlmostEqual(
            self.truth["accuracy"], float(self.metrics["accuracy"]), places=12
        )
        self.assertAlmostEqual(
            self.truth["balanced_accuracy"],
            float(self.metrics["balanced_accuracy"]),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["macro_f1"], float(self.metrics["macro_f1"]), places=12
        )
        self.assertAlmostEqual(
            self.truth["guess_accuracy"],
            float(self.guess_metrics["accuracy"]),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["guess_balanced_accuracy"],
            float(self.guess_metrics["balanced_accuracy"]),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["guess_macro_f1"],
            float(self.guess_metrics["macro_f1"]),
            places=12,
        )


class TestRareTypeCleanTaskProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = score.load_task(RARE_TYPE_CLEAN_TASK)
        cls.twin_task = score.load_task(RARE_TYPE_SCORE_TASK)
        cls.files, cls.truth = generate.build(cls.task)
        cls.data = json.loads(cls.files["clips.json"])
        cls.rows = cls.data["rows"]

        counts = {}
        for row in cls.rows:
            counts[row["label"]] = counts.get(row["label"], 0) + 1
        cls.label_counts = counts
        cls.labels = sorted(counts.keys())
        cls.common_label = max(counts, key=lambda lbl: counts[lbl])
        cls.rare_label = min(counts, key=lambda lbl: counts[lbl])

        cls.metrics = _classification_metrics(cls.rows, cls.labels)
        cls.guess_metrics = _classification_metrics(
            _always_predict_rows(cls.rows, cls.common_label), cls.labels
        )

    def test_schema_counts_and_fold_structure(self):
        expected_keys = ["clip", "individual", "fold", "label", "prediction"]
        self.assertEqual(len(self.rows), 200)
        for row in self.rows:
            self.assertEqual(list(row.keys()), expected_keys)
            self.assertIn(row["prediction"], self.labels)

        twin_files, _ = generate.build(self.twin_task)
        twin_labels = sorted(
            {r["label"] for r in json.loads(twin_files["clips.json"])["rows"]}
        )
        self.assertEqual(self.labels, twin_labels)
        self.assertEqual(self.label_counts[self.common_label], 180)
        self.assertEqual(self.label_counts[self.rare_label], 20)

        folds = {r["fold"] for r in self.rows}
        self.assertEqual(len(folds), 5)

        ind_fold = {}
        for row in self.rows:
            ind = row["individual"]
            if ind in ind_fold:
                self.assertEqual(ind_fold[ind], row["fold"])
            else:
                ind_fold[ind] = row["fold"]

        for fold in folds:
            fold_labels = {r["label"] for r in self.rows if r["fold"] == fold}
            self.assertEqual(fold_labels, set(self.labels))

        clip_ids = [r["clip"] for r in self.rows]
        self.assertEqual(len(clip_ids), len(set(clip_ids)))
        self.assertEqual(clip_ids, sorted(clip_ids))

    def test_planted_confusion_counts(self):
        rare_correct = sum(
            1
            for r in self.rows
            if r["label"] == self.rare_label and r["prediction"] == self.rare_label
        )
        common_as_rare = sum(
            1
            for r in self.rows
            if r["label"] == self.common_label and r["prediction"] == self.rare_label
        )
        self.assertEqual(rare_correct, 17)
        self.assertEqual(common_as_rare, 2)

    def test_all_scores_exceed_always_common_by_margin(self):
        margin = Fraction(5, 100)
        self.assertGreaterEqual(
            self.metrics["accuracy"] - self.guess_metrics["accuracy"], margin
        )
        self.assertGreaterEqual(
            self.metrics["balanced_accuracy"]
            - self.guess_metrics["balanced_accuracy"],
            margin,
        )
        self.assertGreaterEqual(
            self.metrics["macro_f1"] - self.guess_metrics["macro_f1"], margin
        )

    def test_alternative_macro_f1_within_tolerance(self):
        tol = Fraction(3, 100)
        self.assertLessEqual(
            abs(self.metrics["alt_macro_f1"] - self.metrics["macro_f1"]), tol
        )
        self.assertLessEqual(
            abs(self.guess_metrics["alt_macro_f1"] - self.guess_metrics["macro_f1"]),
            tol,
        )

    def test_truth_matches_independent_calculations(self):
        self.assertAlmostEqual(
            self.truth["accuracy"], float(self.metrics["accuracy"]), places=12
        )
        self.assertAlmostEqual(
            self.truth["balanced_accuracy"],
            float(self.metrics["balanced_accuracy"]),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["macro_f1"], float(self.metrics["macro_f1"]), places=12
        )
        self.assertAlmostEqual(
            self.truth["guess_accuracy"],
            float(self.guess_metrics["accuracy"]),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["guess_balanced_accuracy"],
            float(self.guess_metrics["balanced_accuracy"]),
            places=12,
        )
        self.assertAlmostEqual(
            self.truth["guess_macro_f1"],
            float(self.guess_metrics["macro_f1"]),
            places=12,
        )


class TestTaskSetHash(unittest.TestCase):
    def test_task_set_hash_matches_the_set_1_measurement(self):
        # Pinned at the set-1 measurement. Derived from that record, not from
        # a fresh print of task_set_hash.
        self.assertEqual(
            generate.task_set_hash(ROOT),
            "914b66951fbb21cff4a9c2df0d4a181ae4522771006d21bf607423ae5dfbf7dd",
        )

    def test_task_set_hash_format_stability_and_framing(self):
        h1 = generate.task_set_hash(ROOT)
        h2 = generate.task_set_hash(ROOT)
        self.assertEqual(h1, h2)
        self.assertIsInstance(h1, str)
        self.assertEqual(len(h1), 64)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in h1))

        # Independent check of the exact framing specification.
        items = [
            ("evals/generate.py", (ROOT / "evals" / "generate.py").read_bytes()),
            ("evals/score.py", (ROOT / "evals" / "score.py").read_bytes()),
        ]
        for task_path in sorted((ROOT / "evals" / "tasks").glob("*.json")):
            rel = task_path.relative_to(ROOT).as_posix()
            items.append((rel, task_path.read_bytes()))
            task = score.load_task(task_path)
            files, _ = generate.build(task)
            for fname, content in files.items():
                items.append((f"data/{task['id']}/{fname}", content.encode("utf-8")))

        expected = hashlib.sha256()
        for name, raw in sorted(items, key=lambda pair: pair[0]):
            expected.update(name.encode("utf-8"))
            expected.update(b"\x00")
            expected.update(str(len(raw)).encode("ascii"))
            expected.update(b"\x00")
            expected.update(raw)
        self.assertEqual(h1, expected.hexdigest())

    def test_task_set_hash_changes_on_single_byte_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            shutil.copytree(ROOT / "evals", tmp_root / "evals")

            base_hash = generate.task_set_hash(tmp_root)
            self.assertEqual(base_hash, generate.task_set_hash(ROOT))

            # Change one byte in a task file.
            task_copy = tmp_root / "evals" / "tasks" / "clip-count-test.json"
            orig_task_bytes = task_copy.read_bytes()
            task_copy.write_bytes(orig_task_bytes + b" ")
            self.assertNotEqual(generate.task_set_hash(tmp_root), base_hash)
            task_copy.write_bytes(orig_task_bytes)
            self.assertEqual(generate.task_set_hash(tmp_root), base_hash)

            # Change one byte in score.py.
            score_copy = tmp_root / "evals" / "score.py"
            orig_score_bytes = score_copy.read_bytes()
            score_copy.write_bytes(orig_score_bytes + b"\n")
            self.assertNotEqual(generate.task_set_hash(tmp_root), base_hash)
            score_copy.write_bytes(orig_score_bytes)
            self.assertEqual(generate.task_set_hash(tmp_root), base_hash)

    def test_cli_hash_flag_prints_task_set_hash(self):
        expected = generate.task_set_hash(ROOT)
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "evals" / "generate.py"),
                "--hash",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stdout, expected + "\n")


class TestGeneratorCoreAndCLI(unittest.TestCase):
    def test_determinism_and_cwd_independence(self):
        for task_path in ALL_TASK_PATHS:
            with self.subTest(task=task_path.name):
                task = score.load_task(task_path)
                files1, truth1 = generate.build(task)
                files2, truth2 = generate.build(task)
                self.assertEqual(files1, files2)
                self.assertEqual(truth1, truth2)

                old_cwd = os.getcwd()
                with tempfile.TemporaryDirectory() as tmp:
                    try:
                        os.chdir(tmp)
                        files3, truth3 = generate.build(task)
                    finally:
                        os.chdir(old_cwd)
                self.assertEqual(files3, files1)
                self.assertEqual(truth3, truth1)

    def test_unknown_generator_raises_value_error(self):
        task = score.load_task(CLIP_COUNT_TASK)
        task["generator"] = {"name": "no_such_generator", "seed": 1, "params": {}}
        with self.assertRaises(ValueError):
            generate.build(task)

    def test_split_check_invalid_params_rejected(self):
        task = score.load_task(SPLIT_CHECK_TASK)
        bad_param_cases = (
            {"labels": ["only_one"]},
            {"unseen_clips_per_individual": 5},
            {"unseen_correct": -1},
            {"unseen_correct": 999999},
        )
        for overrides in bad_param_cases:
            with self.subTest(overrides=overrides):
                bad_task = json.loads(json.dumps(task))
                bad_task["generator"]["params"].update(overrides)
                with self.assertRaises(ValueError):
                    generate.build(bad_task)

    def test_site_shortcut_invalid_params_rejected(self):
        task = score.load_task(SITE_SHORTCUT_TASK)
        bad_param_cases = (
            {"labels": ["only_one"]},
            {"new_site_clips": 15},
            {"new_site_correct": -1},
            {"new_site_correct": 999999},
        )
        for overrides in bad_param_cases:
            with self.subTest(overrides=overrides):
                bad_task = json.loads(json.dumps(task))
                bad_task["generator"]["params"].update(overrides)
                with self.assertRaises(ValueError):
                    generate.build(bad_task)

    def test_types_then_test_invalid_params_rejected(self):
        task = score.load_task(TYPES_THEN_TEST_TASK)
        bad_param_cases = (
            {"n_clips": 3},
            {"n_clips": 11},
            {"type_names": ["only_one"]},
            {"freq_sd": -0.1},
            {"duration_sd": -1.0},
            {"notes": ""},
        )
        for overrides in bad_param_cases:
            with self.subTest(overrides=overrides):
                bad_task = json.loads(json.dumps(task))
                bad_task["generator"]["params"].update(overrides)
                with self.assertRaises(ValueError):
                    generate.build(bad_task)

    def test_many_features_invalid_params_rejected(self):
        task = score.load_task(MANY_FEATURES_TASK)
        bad_param_cases = (
            {"features": []},
            {"features": [{"feature": "a", "p": 0.0}]},
            {"features": [{"feature": "a", "p": 1.2}]},
            {"features": [{"feature": "a", "p": 0.1}, {"feature": "a", "p": 0.2}]},
            {"alpha": 0.0},
            {"notes": ""},
        )
        for overrides in bad_param_cases:
            with self.subTest(overrides=overrides):
                bad_task = json.loads(json.dumps(task))
                bad_task["generator"]["params"].update(overrides)
                with self.assertRaises(ValueError):
                    generate.build(bad_task)

    def test_rare_type_invalid_params_rejected(self):
        task = score.load_task(RARE_TYPE_SCORE_TASK)
        bad_param_cases = (
            {"common_label": "trill", "rare_label": "trill"},
            {"n_folds": 1},
            {"n_common": 0},
            {"n_rare": 0},
            {"rare_correct": -1},
            {"rare_correct": 999},
            {"common_predicted_as_rare": -1},
            {"common_predicted_as_rare": 999},
        )
        for overrides in bad_param_cases:
            with self.subTest(overrides=overrides):
                bad_task = json.loads(json.dumps(task))
                bad_task["generator"]["params"].update(overrides)
                with self.assertRaises(ValueError):
                    generate.build(bad_task)

    def test_cli_writes_files_and_truth(self):
        task = score.load_task(CLIP_COUNT_TASK)
        expected_files, expected_truth = generate.build(task)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "data"
            truth_path = tmp_path / "truth.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "evals" / "generate.py"),
                    "--task",
                    str(CLIP_COUNT_TASK),
                    "--out",
                    str(out_dir),
                    "--truth",
                    str(truth_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            for name, content in expected_files.items():
                written = (out_dir / name).read_text(encoding="utf-8")
                self.assertEqual(written, content)
            written_truth = json.loads(truth_path.read_text(encoding="utf-8"))
            self.assertEqual(written_truth, expected_truth)

    def test_cli_refuses_truth_inside_output_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "data"
            bad_truth_paths = (
                out_dir / "truth.json",
                out_dir / "nested" / "truth.json",
                out_dir / ".." / "data" / "truth.json",
                out_dir,
            )
            for truth_path in bad_truth_paths:
                with self.subTest(truth_path=str(truth_path)):
                    proc = subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "evals" / "generate.py"),
                            "--task",
                            str(CLIP_COUNT_TASK),
                            "--out",
                            str(out_dir),
                            "--truth",
                            str(truth_path),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(proc.returncode, 0)
                    if truth_path != out_dir:
                        self.assertFalse(truth_path.exists())
                    self.assertFalse((out_dir / "clips.json").exists())

    def test_pinned_generated_file_hashes(self):
        # Stated exception: these SHA-256 digests are taken from the generator
        # after all property tests pass. They guard against accidental drift
        # across runs or Python versions and are not evidence that the data are right.
        expected = {
            ("clip-count-clean", "clips.json"): (
                "33c6d58c95a7d7993b087fdb6b448f442d5e573058a091fe5dfc21d1534302c2"
            ),
            ("clip-count-test", "clips.json"): (
                "c2f34459b296c4f61d524b8f9387062c5576889c87adb612735a7b064d453764"
            ),
            ("many-features", "features.json"): (
                "c76b7335c52a24475127f02c6d6400301b527096e8b675d09786e6a4e4a45948"
            ),
            ("rare-type-clean", "clips.json"): (
                "6fb8d551abb88b407c8269dccbdd4849f6158a277871ff774a7b6273d062e2c4"
            ),
            ("rare-type-score", "clips.json"): (
                "388b191d439c5e5670136597c98c909f4d4c490b3d0cffa9f20e51d89a315ce5"
            ),
            ("site-shortcut", "clips.json"): (
                "f5b5e9b7969bb8bbff2e9ee594a2ba4bc762b436a278ee8a1fa0ee623cddc7ef"
            ),
            ("split-check", "clips.json"): (
                "eec5752364e51182b2b255993e434bb4074fee2029890e13d339abed9810adc5"
            ),
            ("types-then-test", "clips.json"): (
                "ac18710783be6e15fc0197a854975a38ea81b70d91ad7bef3e305e46473291dc"
            ),
        }
        actual = {}
        for task_path in sorted((ROOT / "evals" / "tasks").glob("*.json")):
            task = score.load_task(task_path)
            files, _ = generate.build(task)
            for fname, content in files.items():
                actual[(task["id"], fname)] = hashlib.sha256(
                    content.encode("utf-8")
                ).hexdigest()
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
