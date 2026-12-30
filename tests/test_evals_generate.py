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
    total_sum = sum(all_means, Fraction(0))
    obs = abs(_mean(group0_means) - _mean(group1_means))

    extreme = 0
    total = 0
    for idx in itertools.combinations(range(n), k0):
        s0 = sum((all_means[i] for i in idx), Fraction(0))
        s1 = total_sum - s0
        diff = abs(s0 / k0 - s1 / (n - k0))
        if diff >= obs:
            extreme += 1
        total += 1
    return Fraction(extreme, total), total


def _exact_perm_p_clips_by_individual(group0_clips, group1_clips):
    k0 = len(group0_clips)
    all_inds = list(group0_clips) + list(group1_clips)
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
    return Fraction(extreme, total), total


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


class TestGeneratorCoreAndCLI(unittest.TestCase):
    def test_determinism_and_cwd_independence(self):
        task = score.load_task(CLIP_COUNT_TASK)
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
