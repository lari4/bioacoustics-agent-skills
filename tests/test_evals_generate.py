import itertools
import json
import math
import os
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
ALL_TASK_PATHS = (
    CLIP_COUNT_TASK,
    CLIP_COUNT_CLEAN_TASK,
    SPLIT_CHECK_TASK,
    SITE_SHORTCUT_TASK,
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


if __name__ == "__main__":
    unittest.main()
