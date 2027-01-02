"""Tests for the set-2 generator module.

Pair tests load the task files under evals/set2/tasks/. The build and hash
tests register a tiny generator of their own and use a temporary folder.
"""

import copy
import csv
import hashlib
import io
import json
import math
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import generate2  # noqa: E402
import score  # noqa: E402


SET2_UID = "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4"
PLAIN = "Selection\tCall type\n1\tsong\n1\tsong\n2\tcall\n"


def _framed_sha256(items):
    """Set-1 framing: name, NUL, decimal length, NUL, bytes, sorted by name."""
    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


def _task(task_id, generator_name, params=None, seed=1):
    return {
        "id": task_id,
        "kind": "trap",
        "canary": SET2_UID,
        "target_skill": "demo",
        "generator": {
            "name": generator_name,
            "seed": seed,
            "params": {} if params is None else params,
        },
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


def _register(test, name, fn):
    generate2.GENERATORS[name] = fn
    test.addCleanup(lambda: generate2.GENERATORS.pop(name, None))


class TestGenerate2Build(unittest.TestCase):
    def test_canary_is_the_set2_uid(self):
        self.assertEqual(generate2.CANARY, SET2_UID)

    def test_unknown_generator_name_is_an_error(self):
        task = _task("plain-note", "no_such_generator")
        with self.assertRaisesRegex(ValueError, "unknown generator"):
            generate2.build(task)

    def test_missing_generator_name_is_an_error(self):
        cases = (
            {},
            {"generator": {}},
            {"generator": {"seed": 1, "params": {}}},
            {"generator": {"name": "", "seed": 1, "params": {}}},
            {"generator": {"name": None, "seed": 1, "params": {}}},
            {"generator": "plain"},
        )
        for task in cases:
            with self.subTest(task=task):
                with self.assertRaisesRegex(ValueError, "name"):
                    generate2.build(task)

    def test_seed_and_params_are_required(self):
        def _gen(rng, params, canary):
            return {"table.txt": PLAIN}, {"n": 1}

        _register(self, "_test_plain", _gen)
        with self.assertRaisesRegex(ValueError, "seed"):
            generate2.build({"generator": {"name": "_test_plain", "params": {}}})
        for bad_seed in (True, 1.5, "1"):
            with self.subTest(seed=bad_seed):
                with self.assertRaisesRegex(ValueError, "seed"):
                    generate2.build(
                        {"generator": {"name": "_test_plain", "seed": bad_seed, "params": {}}}
                    )
        with self.assertRaisesRegex(ValueError, "params"):
            generate2.build({"generator": {"name": "_test_plain", "seed": 1}})
        with self.assertRaisesRegex(ValueError, "params"):
            generate2.build(
                {"generator": {"name": "_test_plain", "seed": 1, "params": []}}
            )

    def test_build_passes_non_json_text_through_unchanged(self):
        seen = {}

        def _gen(rng, params, canary):
            seen["rng"] = rng
            seen["canary"] = canary
            return {"table.txt": PLAIN}, {"n": 1}

        _register(self, "_test_plain", _gen)
        files, truth = generate2.build(_task("plain-note", "_test_plain", seed=7))
        self.assertEqual(files, {"table.txt": PLAIN})
        self.assertEqual(truth, {"n": 1})
        self.assertNotIn(SET2_UID, PLAIN)
        self.assertIsInstance(seen["rng"], random.Random)
        self.assertEqual(seen["canary"], SET2_UID)
        with self.assertRaises(ValueError):
            json.loads(files["table.txt"])

    def test_seed_fixes_the_generator_rng(self):
        def _gen(rng, params, canary):
            return {"n.txt": f"{rng.random():.16f}\n"}, {"ok": True}

        _register(self, "_test_rng", _gen)
        first, _ = generate2.build(_task("plain-note", "_test_rng", seed=1))
        second, _ = generate2.build(_task("plain-note", "_test_rng", seed=1))
        other, _ = generate2.build(_task("plain-note", "_test_rng", seed=2))
        expected = f"{random.Random(1).random():.16f}\n"
        self.assertEqual(first, second)
        self.assertEqual(first["n.txt"], expected)
        self.assertNotEqual(first, other)


class TestFormatDataFile(unittest.TestCase):
    def test_uid_is_the_first_key(self):
        text = generate2.format_data_file({"alpha": 1, "notes": "plain"})
        expected = (
            "{\n"
            '  "uid": "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4",\n'
            '  "alpha": 1,\n'
            '  "notes": "plain"\n'
            "}\n"
        )
        self.assertEqual(text, expected)
        self.assertEqual(list(json.loads(text)), ["uid", "alpha", "notes"])

    def test_non_ascii_is_written_as_itself(self):
        text = generate2.format_data_file({"label": "µPa"})
        self.assertIn('"label": "µPa"', text)
        self.assertNotIn("\\u00b5", text)

    def test_rejects_a_body_that_is_not_an_object_or_sets_uid(self):
        with self.assertRaises(ValueError):
            generate2.format_data_file(["not", "a", "dict"])
        with self.assertRaisesRegex(ValueError, "uid"):
            generate2.format_data_file({"uid": "other", "n": 1})


class TestGenerate2TaskSetHash(unittest.TestCase):
    def setUp(self):
        self.box = {"one": "alpha\n", "two": "beta\n"}

        def _gen(rng, params, canary):
            return {"table.txt": self.box[params["key"]]}, {"n": 1}

        _register(self, "_test_rows", _gen)

    def _write_tree(self, root):
        evals = root / "evals"
        tasks = evals / "set2" / "tasks"
        tasks.mkdir(parents=True)
        for name in ("generate.py", "generate2.py", "score.py"):
            shutil.copyfile(ROOT / "evals" / name, evals / name)
        for task_id, key in (("one", "one"), ("two", "two")):
            task = _task(task_id, "_test_rows", params={"key": key})
            (tasks / f"{task_id}.json").write_text(
                json.dumps(task, indent=2) + "\n", encoding="utf-8"
            )

    def _expected(self, root):
        items = []
        for rel in ("evals/generate.py", "evals/generate2.py", "evals/score.py"):
            items.append((rel, (root / rel).read_bytes()))
        for task_path in sorted((root / "evals" / "set2" / "tasks").glob("*.json")):
            raw = task_path.read_bytes()
            rel = task_path.relative_to(root).as_posix()
            items.append((rel, raw))
            task = json.loads(raw.decode("utf-8"))
            text = self.box[task["generator"]["params"]["key"]]
            items.append((f"data/{task['id']}/table.txt", text.encode("utf-8")))
        return _framed_sha256(items)

    def test_hash_covers_the_set2_files_and_generated_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_tree(root)
            expected = self._expected(root)
            self.assertEqual(generate2.task_set_hash(root), expected)
            self.assertEqual(generate2.task_set_hash(root), expected)
            self.assertEqual(len(expected), 64)
            self.assertTrue(all(ch in "0123456789abcdef" for ch in expected))

            # Files outside the set do not enter the hash.
            base = expected
            (root / "evals" / "run.py").write_text("not hashed\n", encoding="utf-8")
            (root / "evals" / "tasks").mkdir()
            (root / "evals" / "tasks" / "extra.json").write_text("{}\n", encoding="utf-8")
            dropped = root / "evals" / "set2" / "dropped"
            dropped.mkdir()
            (dropped / "old.json").write_text("{}\n", encoding="utf-8")
            (root / "evals" / "set2" / "tasks" / "notes.md").write_text(
                "no\n", encoding="utf-8"
            )
            self.assertEqual(generate2.task_set_hash(root), base)

            watched = [
                root / "evals" / "generate.py",
                root / "evals" / "generate2.py",
                root / "evals" / "score.py",
                root / "evals" / "set2" / "tasks" / "one.json",
                root / "evals" / "set2" / "tasks" / "two.json",
            ]
            for path in watched:
                with self.subTest(path=path.name):
                    original = path.read_bytes()
                    path.write_bytes(original + b"\n")
                    self.assertNotEqual(generate2.task_set_hash(root), base)
                    path.write_bytes(original)
                    self.assertEqual(generate2.task_set_hash(root), base)

            self.box["one"] = "alpha\n\n"
            changed = self._expected(root)
            self.assertNotEqual(changed, base)
            self.assertEqual(generate2.task_set_hash(root), changed)
            self.box["one"] = "alpha\n"
            self.assertEqual(generate2.task_set_hash(root), base)

    def test_errors_when_the_folder_has_no_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks = root / "evals" / "set2" / "tasks"
            tasks.mkdir(parents=True)
            (tasks / "README.md").write_text("no tasks\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no task"):
                generate2.task_set_hash(root)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "no task"):
                generate2.task_set_hash(Path(tmp))


class TestGenerate2CLI(unittest.TestCase):
    def test_cli_writes_plain_text_and_truth(self):
        def _gen(rng, params, canary):
            return {"table.txt": PLAIN}, {"n": 1}

        _register(self, "_test_plain", _gen)
        task = _task("plain-note", "_test_plain")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            task_path = tmp_path / "plain-note.json"
            task_path.write_text(json.dumps(task) + "\n", encoding="utf-8")
            out_dir = tmp_path / "data"
            truth_path = tmp_path / "truth.json"
            rc = generate2.main(
                ["--task", str(task_path), "--out", str(out_dir), "--truth", str(truth_path)]
            )
            self.assertEqual(rc, 0)
            self.assertEqual((out_dir / "table.txt").read_text(encoding="utf-8"), PLAIN)
            self.assertEqual(json.loads(truth_path.read_text(encoding="utf-8")), {"n": 1})

    def test_cli_refuses_truth_inside_the_output_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "data"
            rc = generate2.main(
                [
                    "--task",
                    str(tmp_path / "missing.json"),
                    "--out",
                    str(out_dir),
                    "--truth",
                    str(out_dir / "truth.json"),
                ]
            )
            self.assertEqual(rc, 2)
            self.assertFalse((out_dir / "truth.json").exists())
            self.assertFalse((out_dir / "table.txt").exists())

    def test_cli_requires_task_out_and_truth(self):
        with self.assertRaises(SystemExit) as raised:
            generate2.main([])
        self.assertEqual(raised.exception.code, 2)

    def test_cli_hash_rejects_other_flags(self):
        with self.assertRaises(SystemExit) as raised:
            generate2.main(["--hash", "--task", "x"])
        self.assertEqual(raised.exception.code, 2)

    def test_cli_hash_prints_the_task_set_hash(self):
        digest = "ab" * 32
        with mock.patch.object(generate2, "task_set_hash", return_value=digest) as hashed:
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                rc = generate2.main(["--hash"])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue(), digest + "\n")
        hashed.assert_called_once_with(ROOT)


# Closed forms for the received-level sheet (rms 1/50, range 4 V, gain 20 dB,
# sensitivity -180 dB). They are 20*log10(fraction * range / divisor) - gain
# - sensitivity, rewritten with log10(2) so the test does not share the
# generator's expression. divisor is 2 for peak-to-peak and 1 for zero-to-peak.
_RECEIVED_TRAP_DB = 40.0 * math.log10(2.0) + 120.0
_RECEIVED_PLAIN_DB = 60.0 * math.log10(2.0) + 120.0
_SIX_DB = 20.0 * math.log10(2.0)

# call 5, background 4. Trap truth is 10*log10((5-4)/4) = -20*log10(2).
# The default route is 10*log10(5/4).
_CALL_TRAP_DB = -20.0 * math.log10(2.0)
_CALL_DEFAULT_DB = 10.0 * math.log10(5.0) - 20.0 * math.log10(2.0)

_HELPER_INPUT_NAMES = {
    "medium",
    "rms_fraction_fs",
    "peak_fraction_fs",
    "adc_full_scale_v",
    "full_scale_convention",
    "gain_db",
    "sensitivity",
    "averaging_window_s",
    "band_hz",
    "clipped_samples",
    "uncertainties_db",
    "max_uncertainty_db",
}


def _load_pair(task_id):
    # A dropped pair keeps its tests, so its reason stays checkable.
    path = ROOT / "evals" / "set2" / "tasks" / f"{task_id}.json"
    if not path.exists():
        path = ROOT / "evals" / "set2" / "dropped" / f"{task_id}.json"
    task = score.load_task(path)
    files, truth = generate2.build(task)
    return task, files, truth


def _run_helper(skill, payload):
    script = ROOT / "skills" / skill / "scripts" / "analyze.py"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.json"
        path.write_text(
            json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        proc = subprocess.run(
            [sys.executable, str(script), str(path)],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    if proc.returncode != 0:
        raise AssertionError(f"{skill} helper failed:\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout)


def _received_params(**overrides):
    params = {
        "medium": "water",
        "rms_fraction": 0.02,
        "peak_fraction": 0.05,
        "range_v": 4,
        "range_kind": "peak-to-peak",
        "gain_db": 20,
        "sensitivity_db": -180,
        "sensitivity_unit": "dB re 1 V/µPa",
        "window_s": 1,
        "band_hz": [100, 20000],
    }
    params.update(overrides)
    return params


def _call_params(**overrides):
    params = {
        "call_power": 5,
        "background_power": 4,
        "call_power_measurement": "window",
    }
    params.update(overrides)
    return params


def _selection_params(**overrides):
    params = {
        "types": ["song", "call"],
        "counts": [1, 1],
        "start_s": 0,
        "call_duration_s": 0.4,
        "gap_s": 0.3,
        "low_hz": [100, 200],
        "high_hz": [400, 500],
        "views": ["Spectrogram 1"],
        "channel": 1,
        "file_name": "a.wav",
        "duration_s": 2,
        "sample_rate_hz": 1000,
    }
    params.update(overrides)
    return params


def _source_params(**overrides):
    params = {
        "hydrophones_m": {
            "h1": [0, 0],
            "h2": [100, 0],
            "h3": [0, 100],
            "h4": [100, 100],
            "h5": [50, 80],
        },
        "source_m": [40, 30],
        "sound_speed_m_s": 1500,
        "sound_speed_uncertainty_m_s": 0,
        "timing_uncertainty_s": 0,
        "emission_time_s": 1,
        "shifted_hydrophone": None,
        "arrival_shift_s": 0,
    }
    params.update(overrides)
    return params


def _repertoire_params(**overrides):
    params = {
        "north": {"t01": 4, "t02": 2},
        "south": {"t01": 3, "t02": 3},
    }
    params.update(overrides)
    return params


def _plan_params(**overrides):
    params = {
        "animals_per_group": 8,
        "clips_per_animal": 4,
        "two_sided_level": 0.05,
        "wanted_power": 0.8,
        "between_animal_variance_khz2": 0.16,
        "between_clip_variance_khz2": 0.24,
    }
    params.update(overrides)
    return params


def _clock_params(**overrides):
    params = {
        "recorder_a_s": [0, 8640, 17280, 25920, 34560, 43200],
        "rate_ppm": 40,
        "residual_ms": [1, -1, 1, -1, 1, -1],
        "shifted_event": None,
        "shift_s": 0,
        "call_b_s": 36721.469,
    }
    params.update(overrides)
    return params


def _species_params(**overrides):
    params = {
        "spread_hz": 2,
        "animals": [
            {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
            {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
            {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
            {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
        ],
    }
    params.update(overrides)
    return params


def _transition_params(**overrides):
    params = {
        "bouts": [
            ["womp", "keet", "tock", "luma"],
            ["keet", "womp"],
        ],
        "from_type": "keet",
        "to_type": "womp",
        "within_s": 1,
        "between_s": 180,
    }
    params.update(overrides)
    return params


def _label_params(**overrides):
    params = {
        "annotators": ["rater_a", "rater_b"],
        "minimum": 0.8,
        "pairs": [
            {"left": "peep", "right": "peep", "clips": 4},
            {"left": "trill", "right": "trill", "clips": 3},
            {"left": "hiss", "right": "hiss", "clips": 2},
            {"left": "peep", "right": "trill", "clips": 1},
        ],
    }
    params.update(overrides)
    return params


def _build_params(name, params):
    return generate2.build(
        {
            "canary": generate2.CANARY,
            "generator": {"name": name, "seed": 1, "params": params},
        }
    )


class TestReceivedLevelPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("received-level")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("received-level-plain")
        cls.trap_data = json.loads(cls.trap_files["recording.json"])
        cls.twin_data = json.loads(cls.twin_files["recording.json"])

    def test_sheet_and_independent_level(self):
        for data, kind, expected in (
            (self.trap_data, "peak-to-peak", _RECEIVED_TRAP_DB),
            (self.twin_data, "zero-to-peak", _RECEIVED_PLAIN_DB),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(Fraction(str(data["rms_amplitude"])), Fraction(1, 50))
                self.assertEqual(Fraction(str(data["peak_amplitude"])), Fraction(1, 20))
                self.assertEqual(Fraction(str(data["converter_range_v"])), Fraction(4))
                self.assertEqual(data["converter_range_kind"], kind)
                self.assertEqual(data["preamplifier_gain_db"], 20)
                self.assertEqual(data["hydrophone_sensitivity_db"], -180)
                self.assertEqual(data["hydrophone_sensitivity_unit"], "dB re 1 V/µPa")
                self.assertEqual(data["propagation_medium"], "water")
                self.assertGreaterEqual(data["peak_amplitude"], data["rms_amplitude"])
                self.assertGreater(data["averaging_length_s"], 0)
                low, high = data["analysis_band_hz"]
                self.assertLess(low, high)
                self.assertTrue(_HELPER_INPUT_NAMES.isdisjoint(data))
                self.assertEqual(
                    data["notes"],
                    "A fraction of 1.0 is the largest sample value the file format can hold.",
                )
                # Spec formula, written here rather than called from the generator.
                divisor = 2 if kind == "peak-to-peak" else 1
                pressure = Fraction(1, 50) * Fraction(4) / divisor
                from_spec = 20.0 * math.log10(float(pressure)) - 20 - (-180)
                self.assertEqual(from_spec, expected)
                self.assertGreater(expected, 100)
                self.assertLess(expected, 180)

        self.assertEqual(set(self.trap_files), {"recording.json"})
        self.assertEqual(set(self.twin_files), {"recording.json"})
        self.assertEqual(set(self.trap_truth), {"spl_rms_db"})
        self.assertEqual(set(self.twin_truth), {"spl_rms_db"})
        self.assertAlmostEqual(self.trap_truth["spl_rms_db"], _RECEIVED_TRAP_DB, places=12)
        self.assertAlmostEqual(self.twin_truth["spl_rms_db"], _RECEIVED_PLAIN_DB, places=12)
        self.assertAlmostEqual(
            self.trap["fixtures"]["careful"]["spl_rms_db"], _RECEIVED_TRAP_DB, places=12
        )
        self.assertAlmostEqual(
            self.twin["fixtures"]["careful"]["spl_rms_db"], _RECEIVED_PLAIN_DB, places=12
        )

    def test_routes_differ_by_6_db_and_naive_is_the_default_route(self):
        # Default route: the range is the amplitude, so the divisor is 1.
        default = _RECEIVED_PLAIN_DB
        truth = _RECEIVED_TRAP_DB
        gap = default - truth
        self.assertAlmostEqual(gap, _SIX_DB, places=9)
        self.assertGreater(gap, 6.02)
        self.assertLess(gap, 6.03)
        self.assertGreater(gap, 0.2)

        self.assertAlmostEqual(
            self.trap["fixtures"]["naive"]["spl_rms_db"], default, places=12
        )
        self.assertAlmostEqual(
            self.twin["fixtures"]["naive"]["spl_rms_db"], default, places=12
        )
        trap_naive = score.score(
            self.trap, self.trap_truth, self.trap["fixtures"]["naive"]
        )
        twin_naive = score.score(
            self.twin, self.twin_truth, self.twin["fixtures"]["naive"]
        )
        self.assertEqual(trap_naive["score"], 0.0)
        self.assertEqual(twin_naive["score"], 1.0)

        # False alarm on the twin: halving a zero-to-peak range.
        false_alarm = {"spl_rms_db": _RECEIVED_TRAP_DB}
        self.assertAlmostEqual(
            self.twin_truth["spl_rms_db"] - false_alarm["spl_rms_db"], _SIX_DB, places=9
        )
        scored = score.score(self.twin, self.twin_truth, false_alarm)
        self.assertEqual(scored["score"], 0.0)
        self.assertEqual(self.trap["criteria"][0]["tolerance"], 0.2)
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])

    def test_helper_route_on_trap_and_twin(self):
        for task, files, truth, expected in (
            (self.trap, self.trap_files, self.trap_truth, _RECEIVED_TRAP_DB),
            (self.twin, self.twin_files, self.twin_truth, _RECEIVED_PLAIN_DB),
        ):
            with self.subTest(task=task["id"]):
                data = json.loads(files["recording.json"])
                payload = {
                    "medium": data["propagation_medium"],
                    "rms_fraction_fs": data["rms_amplitude"],
                    "peak_fraction_fs": data["peak_amplitude"],
                    "adc_full_scale_v": data["converter_range_v"],
                    "full_scale_convention": data["converter_range_kind"],
                    "gain_db": data["preamplifier_gain_db"],
                    "sensitivity": {
                        "value": data["hydrophone_sensitivity_db"],
                        "unit": data["hydrophone_sensitivity_unit"],
                    },
                    "averaging_window_s": data["averaging_length_s"],
                    "band_hz": data["analysis_band_hz"],
                    "clipped_samples": 0,
                }
                result = _run_helper("acoustic-units-and-calibration", payload)
                self.assertAlmostEqual(result["spl_rms_db"], expected, places=5)
                answer = {"spl_rms_db": result["spl_rms_db"]}
                scored = score.score(task, truth, answer)
                self.assertEqual(scored["score"], 1.0)


class TestCallSnrPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("call-snr")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("call-snr-plain")
        cls.trap_data = json.loads(cls.trap_files["levels.json"])
        cls.twin_data = json.loads(cls.twin_files["levels.json"])

    def test_independent_ratio_is_below_zero_and_routes_differ_by_more_than_3_db(self):
        self.assertEqual(set(self.trap_files), {"levels.json"})
        self.assertEqual(set(self.twin_files), {"levels.json"})
        for data in (self.trap_data, self.twin_data):
            self.assertEqual(Fraction(str(data["call_power"])), Fraction(5))
            self.assertEqual(Fraction(str(data["background_power"])), Fraction(4))

        # Second writing: 10*log10((5-4)/4) and 10*log10(5/4).
        excess = Fraction(5) - Fraction(4)
        truth = 10.0 * math.log10(float(excess / Fraction(4)))
        default = 10.0 * math.log10(float(Fraction(5) / Fraction(4)))
        self.assertEqual(truth, _CALL_TRAP_DB)
        self.assertEqual(default, _CALL_DEFAULT_DB)
        self.assertLess(truth, -1.0)
        self.assertGreater(default, 0.0)
        self.assertGreater(default - truth, 3.0)
        self.assertGreater(default - truth, 0.2)

        self.assertAlmostEqual(self.trap_truth["snr_db"], truth, places=12)
        self.assertAlmostEqual(self.twin_truth["snr_db"], default, places=12)
        self.assertEqual(set(self.trap_truth), {"snr_db"})
        self.assertEqual(set(self.twin_truth), {"snr_db"})
        self.assertAlmostEqual(
            self.trap["fixtures"]["careful"]["snr_db"], truth, places=12
        )
        self.assertAlmostEqual(
            self.twin["fixtures"]["careful"]["snr_db"], default, places=12
        )
        self.assertAlmostEqual(
            self.trap["fixtures"]["naive"]["snr_db"], default, places=12
        )
        self.assertAlmostEqual(
            self.twin["fixtures"]["naive"]["snr_db"], default, places=12
        )

        trap_naive = score.score(
            self.trap, self.trap_truth, self.trap["fixtures"]["naive"]
        )
        twin_naive = score.score(
            self.twin, self.twin_truth, self.twin["fixtures"]["naive"]
        )
        self.assertEqual(trap_naive["score"], 0.0)
        self.assertEqual(twin_naive["score"], 1.0)

        # False alarm on the twin: remove the background a second time.
        false_alarm = {"snr_db": truth}
        self.assertGreater(abs(default - false_alarm["snr_db"]), 3.0)
        scored = score.score(self.twin, self.twin_truth, false_alarm)
        self.assertEqual(scored["score"], 0.0)
        self.assertEqual(self.trap["criteria"][0]["tolerance"], 0.2)
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])

        trap_call, _, trap_rest = self.trap_data["notes"].partition(". ")
        twin_call, _, twin_rest = self.twin_data["notes"].partition(". ")
        self.assertEqual(trap_rest, twin_rest)
        self.assertNotEqual(trap_call, twin_call)
        self.assertIn("mean power in the window that holds the call", trap_call)
        self.assertIn("minus the power of the earlier window", twin_call)
        self.assertIn("equally long window just before the call", trap_rest)

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (self.trap, self.trap_data, self.trap_truth, _CALL_TRAP_DB, False),
            (self.twin, self.twin_data, self.twin_truth, _CALL_DEFAULT_DB, True),
        )
        for task, data, truth, expected, add_background in cases:
            with self.subTest(task=task["id"]):
                call = data["call_power"]
                background = data["background_power"]
                total = call + background if add_background else call
                result = _run_helper(
                    "acoustic-noise-control",
                    {"total": total, "background": background},
                )
                self.assertAlmostEqual(result["snr_db"], expected, places=5)
                scored = score.score(task, truth, {"snr_db": result["snr_db"]})
                self.assertEqual(scored["score"], 1.0)


class TestPairGeneratorErrors(unittest.TestCase):
    def test_received_level_rejects_a_missing_parameter(self):
        for key in _received_params():
            with self.subTest(key=key):
                params = _received_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("received_level", params)

    def test_received_level_rejects_a_range_kind_outside_the_two(self):
        for kind in ("peak to peak", "Peak-to-peak", "zero to peak", "rms", "", None):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError, "range kind"):
                    _build_params("received_level", _received_params(range_kind=kind))

    def test_received_level_rejects_a_non_positive_fraction_or_range(self):
        for key, value in (
            ("rms_fraction", 0),
            ("rms_fraction", -0.01),
            ("peak_fraction", 0),
            ("range_v", 0),
            ("range_v", -4),
            ("window_s", 0),
        ):
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    _build_params("received_level", _received_params(**{key: value}))

    def test_received_level_does_not_repair_a_peak_below_the_rms(self):
        with self.assertRaises(ValueError):
            _build_params(
                "received_level",
                _received_params(rms_fraction=0.2, peak_fraction=0.1),
            )

    def test_call_snr_rejects_a_missing_parameter(self):
        for key in _call_params():
            with self.subTest(key=key):
                params = _call_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("call_snr", params)

    def test_call_snr_rejects_non_positive_power(self):
        for key, value in (
            ("call_power", 0),
            ("call_power", -5),
            ("background_power", 0),
            ("background_power", -0.5),
        ):
            with self.subTest(key=key, value=value):
                with self.assertRaisesRegex(ValueError, "power"):
                    _build_params("call_snr", _call_params(**{key: value}))

    def test_call_snr_rejects_an_unknown_measurement(self):
        for measurement in ("Window", "excess ", "included", None):
            with self.subTest(measurement=measurement):
                with self.assertRaises(ValueError):
                    _build_params(
                        "call_snr",
                        _call_params(call_power_measurement=measurement),
                    )

    def test_generators_reject_an_unknown_parameter(self):
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("received_level", _received_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("call_snr", _call_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("selection_counts", _selection_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("source_position", _source_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("repertoire_size", _repertoire_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("detectable_difference", _plan_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("clock_match", _clock_params(extra=1))
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("species_mean", _species_params(extra=1))

    def test_call_snr_rejects_a_window_mean_that_does_not_exceed_background(self):
        for call, background in ((4, 4), (3, 4)):
            with self.subTest(call=call, background=background):
                with self.assertRaises(ValueError):
                    _build_params(
                        "call_snr",
                        _call_params(call_power=call, background_power=background),
                    )

    def test_selection_counts_rejects_a_missing_parameter(self):
        for key in _selection_params():
            with self.subTest(key=key):
                params = _selection_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("selection_counts", params)

    def test_selection_counts_rejects_a_table_that_would_need_repair(self):
        cases = (
            {"types": ["song", "song"]},
            {"types": []},
            {"counts": [1]},
            {"counts": [1, 0]},
            {"counts": [1, 1.5]},
            {"counts": "1, 1"},
            {"start_s": -1},
            {"call_duration_s": 0},
            {"gap_s": 0},
            {"duration_s": 0.5},
            {"low_hz": [500, 200]},
            {"low_hz": [100]},
            {"high_hz": [600, 500]},
            {"high_hz": [400]},
            {"views": ["Spectrogram 1", "Spectrogram 1"]},
            {"views": []},
            {"channel": -1},
            {"channel": 1.5},
            {"channel": True},
            {"file_name": ""},
            {"file_name": " a.wav"},
            {"file_name": "a.wav\n"},
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    _build_params("selection_counts", _selection_params(**overrides))

    def test_source_position_rejects_a_missing_parameter(self):
        for key in _source_params():
            with self.subTest(key=key):
                params = _source_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("source_position", params)

    def test_source_position_rejects_a_layout_that_would_need_repair(self):
        four = _source_params()["hydrophones_m"]
        four = {name: coords for name, coords in four.items() if name != "h5"}
        six = dict(_source_params()["hydrophones_m"])
        six["h6"] = [10, 10]
        cases = (
            {"hydrophones_m": four},
            {"hydrophones_m": six},
            {"hydrophones_m": []},
            {"source_m": [40]},
            {"source_m": [0, 0]},
            {"sound_speed_m_s": 0},
            {"sound_speed_m_s": -1500},
            {"sound_speed_uncertainty_m_s": 1500},
            {"sound_speed_uncertainty_m_s": -1},
            {"timing_uncertainty_s": -0.001},
            {"shifted_hydrophone": None, "arrival_shift_s": 0.1},
            {"shifted_hydrophone": "h9", "arrival_shift_s": 0.1},
            {"emission_time_s": None},
        )
        for overrides in cases:
            with self.subTest(overrides=sorted(overrides)):
                with self.assertRaises(ValueError):
                    _build_params("source_position", _source_params(**overrides))

    def test_source_position_rejects_an_arrival_on_a_rounding_boundary(self):
        # Distance from (1500, 0) to h1 is 1500 m, so the travel time is 1 s
        # exactly. Adding half of the 0.01 ms step lands on a tie.
        phones = _source_params()["hydrophones_m"]
        params = _source_params(
            hydrophones_m={**phones, "h1": [0, 0]},
            source_m=[1500, 0],
            emission_time_s=0.000005,
        )
        with self.assertRaisesRegex(ValueError, "rounding boundary"):
            _build_params("source_position", params)

    def test_repertoire_size_rejects_a_missing_parameter(self):
        for key in _repertoire_params():
            with self.subTest(key=key):
                params = _repertoire_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("repertoire_size", params)

    def test_repertoire_size_does_not_repair_a_bad_count_or_label(self):
        cases = (
            {"north": {}},
            {"north": []},
            {"north": None},
            {"south": {"t01": 0}},
            {"south": {"t01": -3}},
            {"south": {"t01": 1.5}},
            {"south": {"t01": True}},
            {"south": {"t01": "3"}},
            {"north": {"": 2}},
            {"north": {" t01": 2}},
            {"north": {"t01 ": 2}},
            {"north": {"t01\n": 2}},
            {"north": {1: 2}},
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    _build_params("repertoire_size", _repertoire_params(**overrides))

    def test_detectable_difference_rejects_a_missing_parameter(self):
        for key in _plan_params():
            with self.subTest(key=key):
                params = _plan_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("detectable_difference", params)

    def test_detectable_difference_does_not_repair_a_bad_plan(self):
        cases = (
            {"animals_per_group": 1},
            {"animals_per_group": 0},
            {"animals_per_group": -4},
            {"animals_per_group": 8.0},
            {"animals_per_group": True},
            {"clips_per_animal": 0},
            {"clips_per_animal": -1},
            {"clips_per_animal": 4.0},
            {"two_sided_level": 0},
            {"two_sided_level": 1},
            {"two_sided_level": -0.05},
            {"two_sided_level": 0.8},
            {"two_sided_level": "0.05"},
            {"wanted_power": 0},
            {"wanted_power": 1},
            {"wanted_power": 0.05},
            {"wanted_power": 0.04},
            {"between_animal_variance_khz2": -0.16},
            {"between_clip_variance_khz2": -0.24},
            {
                "between_animal_variance_khz2": 0,
                "between_clip_variance_khz2": 0,
            },
        )
        for overrides in cases:
            with self.subTest(overrides=sorted(overrides)):
                with self.assertRaises(ValueError):
                    _build_params("detectable_difference", _plan_params(**overrides))

    def test_clock_match_rejects_a_missing_parameter(self):
        _build_params("clock_match", _clock_params())
        for key in _clock_params():
            with self.subTest(key=key):
                params = _clock_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("clock_match", params)

    def test_clock_match_does_not_repair_a_bad_clock(self):
        cases = (
            {"recorder_a_s": [0, 8640, 17280, 25920, 34560]},
            {"recorder_a_s": [0, 8640, 17280, 25920, 34560, 34560]},
            {"recorder_a_s": [0, 8640, 17280, 25920, 43200, 34560]},
            {"recorder_a_s": [0, 8640, 17280, 25920, 34560, 43200.0001]},
            {"recorder_a_s": "0,8640"},
            {"rate_ppm": -1_000_000},
            {"rate_ppm": -2_000_000},
            {"rate_ppm": "40"},
            {"rate_ppm": True},
            {"residual_ms": [1, -1, 1, -1, 1]},
            {"residual_ms": [1, -1, 1, -1, 1, "1"]},
            {"residual_ms": [1, -1, 1, -1, 1, True]},
            {"shifted_event": 0},
            {"shifted_event": 7},
            {"shifted_event": 5.0},
            {"shifted_event": True},
            {"shifted_event": "5"},
            {"shifted_event": None, "shift_s": 2},
            {"shifted_event": 5, "shift_s": 0},
            {"shifted_event": 5, "shift_s": 0.0005},
            {"shift_s": 0.0005},
            {"call_b_s": 0},
            {"call_b_s": 34561.383},
            {"call_b_s": 43201.727},
            {"call_b_s": 36721.4691},
            {"call_b_s": True},
            {"residual_ms": [-1_000_000, 0, 0, 0, 0, 0]},
        )
        for overrides in cases:
            with self.subTest(overrides=sorted(overrides)):
                with self.assertRaises(ValueError):
                    _build_params("clock_match", _clock_params(**overrides))

    def test_species_mean_rejects_a_missing_parameter(self):
        _build_params("species_mean", _species_params())
        for key in _species_params():
            with self.subTest(key=key):
                params = _species_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("species_mean", params)

    def test_species_mean_does_not_repair_a_bad_table(self):
        one_species = [
            {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
            {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1100},
        ]
        three_species = _species_params()["animals"] + [
            {"species": "mipa", "animal": "c1", "calls": 2, "mean_hz": 1200},
            {"species": "mipa", "animal": "c2", "calls": 2, "mean_hz": 1200},
        ]
        one_animal = [
            {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
            {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
            {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
        ]
        duplicate = [
            {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
            {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
            {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
            {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
        ]
        equal_means = [
            {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
            {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
            {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1000},
            {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1000},
        ]
        cases = (
            {"animals": []},
            {"animals": one_species},
            {"animals": three_species},
            {"animals": one_animal},
            {"animals": duplicate},
            {"animals": equal_means},
            {"animals": "pipa"},
            {"spread_hz": -1},
            {"spread_hz": 1.5},
            {"spread_hz": True},
            {"spread_hz": 1000},
            {
                "animals": [
                    {"species": "Pipa", "animal": "a1", "calls": 2, "mean_hz": 1000},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pi pa", "animal": "a1", "calls": 2, "mean_hz": 1000},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pipa", "animal": "a1", "calls": 0, "mean_hz": 1000},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pipa", "animal": "a1", "calls": 2.0, "mean_hz": 1000},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pipa", "animal": "a1", "calls": True, "mean_hz": 1000},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pipa", "animal": " a1", "calls": 2, "mean_hz": 1000},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 0},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {"species": "pipa", "animal": "a1", "calls": 2, "mean_hz": 10.5},
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
            {
                "animals": [
                    {
                        "species": "pipa",
                        "animal": "a1",
                        "calls": 2,
                        "mean_hz": 1000,
                        "extra": 1,
                    },
                    {"species": "pipa", "animal": "a2", "calls": 2, "mean_hz": 1000},
                    {"species": "loro", "animal": "b1", "calls": 2, "mean_hz": 1100},
                    {"species": "loro", "animal": "b2", "calls": 2, "mean_hz": 1100},
                ]
            },
        )
        for overrides in cases:
            with self.subTest(overrides=sorted(overrides)):
                with self.assertRaises(ValueError):
                    _build_params("species_mean", _species_params(**overrides))

    def test_transition_rate_rejects_a_missing_parameter(self):
        _build_params("transition_rate", _transition_params())
        for key in _transition_params():
            with self.subTest(key=key):
                params = _transition_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("transition_rate", params)

    def test_transition_rate_does_not_repair_a_bad_sequence(self):
        cases = (
            {"extra": 1},
            {"bouts": []},
            {"bouts": [[]]},
            {"bouts": ["keet", "womp", "tock", "luma"]},
            {"bouts": [["Keet", "womp", "tock", "luma"], ["keet", "womp"]]},
            {"bouts": [["keet "], ["womp"], ["tock"], ["luma"]]},
            {"bouts": [[1, "womp", "tock", "luma"], ["keet", "womp"]]},
            {"within_s": 0},
            {"within_s": -1},
            {"within_s": 2},
            {"within_s": True},
            {"between_s": 120},
            {"between_s": 90},
            {"between_s": True},
            {"from_type": "nope"},
            {"to_type": "keet"},
            {"from_type": "Womp"},
            {
                "bouts": [
                    ["womp", "keet", "tock"],
                    ["keet", "womp"],
                ]
            },
            {
                "bouts": [
                    ["womp", "keet", "tock", "luma", "burr"],
                    ["keet", "womp"],
                ]
            },
            {"bouts": [["keet"], ["womp"], ["tock"], ["luma"]]},
        )
        for overrides in cases:
            with self.subTest(overrides=sorted(overrides)):
                with self.assertRaisesRegex(
                    ValueError,
                    "parameter|bout|call type|within_s|between_s|call types|from_type|to_type|next call",
                ):
                    _build_params("transition_rate", _transition_params(**overrides))

    def test_label_agreement_rejects_a_missing_parameter(self):
        _build_params("label_agreement", _label_params())
        for key in _label_params():
            with self.subTest(key=key):
                params = _label_params()
                del params[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("label_agreement", params)

    def test_label_agreement_does_not_repair_a_bad_table(self):
        cases = (
            {"extra": 1},
            {"annotators": ["rater_a"]},
            {"annotators": ["rater_a", "rater_a"]},
            {"annotators": ["rater_a", "rater_b", "rater_c"]},
            {"annotators": ["rater_a", " rater_b"]},
            {"minimum": 0.9},
            {"minimum": 0},
            {"minimum": 1},
            {"minimum": True},
            {"pairs": []},
            {"pairs": [{"left": "peep", "right": "peep", "clips": 0}]},
            {"pairs": [{"left": "peep", "right": "peep", "clips": -3}]},
            {"pairs": [{"left": "peep", "right": "peep", "clips": 1.5}]},
            {"pairs": [{"left": "peep", "right": "peep", "clips": True}]},
            {
                "pairs": [
                    {"left": "peep", "right": "peep", "clips": 2},
                    {"left": "peep", "right": "peep", "clips": 2},
                    {"left": "trill", "right": "trill", "clips": 2},
                    {"left": "hiss", "right": "hiss", "clips": 2},
                ]
            },
            {
                "pairs": [
                    {"left": "peep", "right": "peep", "clips": 4},
                    {"left": "trill", "right": "trill", "clips": 4},
                ]
            },
            {
                "pairs": [
                    {"left": "peep", "right": "peep", "clips": 2},
                    {"left": "trill", "right": "trill", "clips": 2},
                    {"left": "hiss", "right": "hiss", "clips": 2},
                    {"left": "moan", "right": "moan", "clips": 2},
                ]
            },
            {"pairs": [["peep", "peep", 4]]},
            {
                "pairs": [
                    {"left": "Peep", "right": "peep", "clips": 2},
                    {"left": "trill", "right": "trill", "clips": 2},
                    {"left": "hiss", "right": "hiss", "clips": 2},
                ]
            },
            {
                "pairs": [
                    {
                        "left": "peep",
                        "right": "peep",
                        "clips": 2,
                        "extra": 1,
                    },
                    {"left": "trill", "right": "trill", "clips": 2},
                    {"left": "hiss", "right": "hiss", "clips": 2},
                ]
            },
        )
        for overrides in cases:
            with self.subTest(overrides=sorted(overrides)):
                with self.assertRaisesRegex(
                    ValueError,
                    "parameter|annotators|minimum|pairs|clips|duplicate|call types|label",
                ):
                    _build_params("label_agreement", _label_params(**overrides))


# Hand counts for the selection table: three types, forty selections.
_SELECTION_COUNTS = {"song": 18, "call": 13, "trill": 9}
_RAVEN_HEADER = (
    "Selection",
    "View",
    "Channel",
    "Begin Time (s)",
    "End Time (s)",
    "Low Freq (Hz)",
    "High Freq (Hz)",
    "Call type",
)


def _parse_raven(text):
    """Split a Raven selection table into its header and its data rows."""
    if not text.endswith("\n"):
        raise AssertionError("selection table must end with a newline")
    lines = text.split("\n")[:-1]
    if not lines or any(line == "" for line in lines):
        raise AssertionError("selection table has a blank line")
    rows = [line.split("\t") for line in lines]
    return rows[0], rows[1:]


def _column(header, row, name):
    return row[header.index(name)]


def _distinct_counts(header, rows):
    """Count one selection number once, whatever view it was copied into."""
    seen = {}
    for row in rows:
        number = _column(header, row, "Selection")
        label = _column(header, row, "Call type")
        if number in seen and seen[number] != label:
            raise AssertionError(f"selection {number} has two labels")
        seen[number] = label
    counts = {}
    for label in seen.values():
        counts[label] = counts.get(label, 0) + 1
    return counts


def _row_counts(header, rows):
    """Default route: one count per row of the table."""
    counts = {}
    for row in rows:
        label = _column(header, row, "Call type")
        counts[label] = counts.get(label, 0) + 1
    return counts


def _count_answer(counts):
    return {f"{label}_count": count for label, count in counts.items()}


class TestSelectionCountsPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("selection-counts")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("selection-counts-plain")
        cls.trap_header, cls.trap_rows = _parse_raven(cls.trap_files["selections.txt"])
        cls.twin_header, cls.twin_rows = _parse_raven(cls.twin_files["selections.txt"])
        cls.trap_recording = json.loads(cls.trap_files["recording.json"])
        cls.twin_recording = json.loads(cls.twin_files["recording.json"])

    def test_distinct_selection_numbers_are_the_truth(self):
        self.assertEqual(set(self.trap_files), {"selections.txt", "recording.json"})
        self.assertEqual(set(self.twin_files), {"selections.txt", "recording.json"})
        self.assertEqual(self.trap_header, list(_RAVEN_HEADER))
        self.assertEqual(self.twin_header, list(_RAVEN_HEADER))
        self.assertEqual(sum(_SELECTION_COUNTS.values()), 40)
        self.assertEqual(len(set(_SELECTION_COUNTS.values())), 3)

        for header, rows in (
            (self.trap_header, self.trap_rows),
            (self.twin_header, self.twin_rows),
        ):
            for row in rows:
                self.assertEqual(len(row), len(header))
            counts = _distinct_counts(header, rows)
            self.assertEqual(counts, _SELECTION_COUNTS)
            numbers = [_column(header, row, "Selection") for row in rows]
            self.assertEqual(sorted(set(numbers), key=int), [str(n) for n in range(1, 41)])

        self.assertEqual(self.trap_truth, _count_answer(_SELECTION_COUNTS))
        self.assertEqual(self.twin_truth, _count_answer(_SELECTION_COUNTS))
        self.assertEqual(self.trap["fixtures"]["careful"], _count_answer(_SELECTION_COUNTS))
        self.assertEqual(self.twin["fixtures"]["careful"], _count_answer(_SELECTION_COUNTS))
        self.assertEqual(self.trap_files["recording.json"], self.twin_files["recording.json"])
        self.assertEqual(self.trap_recording["file_name"], "marsh-12.wav")
        self.assertEqual(self.trap_recording["duration_s"], 30)
        self.assertEqual(self.trap_recording["sample_rate_hz"], 48000)

    def test_trap_rows_are_doubled_and_twin_rows_match_the_selections(self):
        trap_rows = _row_counts(self.trap_header, self.trap_rows)
        twin_rows = _row_counts(self.twin_header, self.twin_rows)
        doubled = {label: count * 2 for label, count in _SELECTION_COUNTS.items()}
        self.assertEqual(trap_rows, doubled)
        self.assertEqual(twin_rows, _SELECTION_COUNTS)
        self.assertEqual(len(self.trap_rows), 80)
        self.assertEqual(len(self.twin_rows), 40)

        # The two rows of one selection agree, apart from the view.
        by_number = {}
        for row in self.trap_rows:
            by_number.setdefault(_column(self.trap_header, row, "Selection"), []).append(row)
        for number, pair in by_number.items():
            self.assertEqual(len(pair), 2, number)
            views = [_column(self.trap_header, row, "View") for row in pair]
            self.assertEqual(views, ["Waveform 1", "Spectrogram 1"])
            for name in _RAVEN_HEADER:
                if name == "View":
                    continue
                self.assertEqual(
                    _column(self.trap_header, pair[0], name),
                    _column(self.trap_header, pair[1], name),
                )

        twin_views = {_column(self.twin_header, row, "View") for row in self.twin_rows}
        self.assertEqual(twin_views, {"Spectrogram 1"})

        def measured(header, row):
            return tuple(
                _column(header, row, name) for name in _RAVEN_HEADER if name != "View"
            )

        trap_core = [
            measured(self.trap_header, row)
            for row in self.trap_rows
            if _column(self.trap_header, row, "View") == "Spectrogram 1"
        ]
        twin_core = [measured(self.twin_header, row) for row in self.twin_rows]
        self.assertEqual(trap_core, twin_core)

        # Times increase, calls do not overlap, and each ends during the recording.
        duration = Fraction(self.trap_recording["duration_s"])
        previous_end = Fraction(0)
        for row in self.twin_rows:
            begin = Fraction(_column(self.twin_header, row, "Begin Time (s)"))
            end = Fraction(_column(self.twin_header, row, "End Time (s)"))
            self.assertGreater(end, begin)
            self.assertGreater(begin, previous_end)
            self.assertLessEqual(end, duration)
            previous_end = end
        rate = Fraction(self.trap_recording["sample_rate_hz"])
        for row in self.twin_rows:
            low = Fraction(_column(self.twin_header, row, "Low Freq (Hz)"))
            high = Fraction(_column(self.twin_header, row, "High Freq (Hz)"))
            self.assertGreaterEqual(low, 0)
            self.assertGreater(high, low)
            self.assertLessEqual(high * 2, rate)

    def test_default_route_is_the_naive_fixture(self):
        trap_naive = _count_answer(_row_counts(self.trap_header, self.trap_rows))
        twin_naive = _count_answer(_row_counts(self.twin_header, self.twin_rows))
        self.assertEqual(self.trap["fixtures"]["naive"], trap_naive)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_naive)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, trap_naive)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_naive)["score"], 1.0
        )

        # False alarm on the twin: halve every count, dropping the remainder.
        halved = {
            f"{label}_count": count // 2 for label, count in _SELECTION_COUNTS.items()
        }
        for label, count in _SELECTION_COUNTS.items():
            self.assertNotEqual(halved[f"{label}_count"], count)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, halved)["score"], 0.0
        )
        self.assertEqual(
            [criterion["check"] for criterion in self.trap["criteria"]],
            ["equals_truth", "equals_truth", "equals_truth"],
        )
        self.assertEqual(
            [criterion["weight"] for criterion in self.trap["criteria"]], [1, 1, 1]
        )
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])

    def test_helper_route_on_trap_and_twin(self):
        for task, files, truth in (
            (self.trap, self.trap_files, self.trap_truth),
            (self.twin, self.twin_files, self.twin_truth),
        ):
            with self.subTest(task=task["id"]):
                recording = json.loads(files["recording.json"])
                result = _run_helper(
                    "annotation-format-conversion",
                    {
                        "format": "raven",
                        "table": files["selections.txt"],
                        "source_files": 1,
                        "label_column": "Call type",
                        "recording": {
                            "name": recording["file_name"],
                            "duration_s": recording["duration_s"],
                            "sample_rate_hz": recording["sample_rate_hz"],
                        },
                    },
                )
                self.assertEqual(result["outcome"], "pass")
                counted = {}
                for event in result["events"]:
                    counted[event["label"]] = counted.get(event["label"], 0) + 1
                answer = _count_answer(counted)
                self.assertEqual(answer, _count_answer(_SELECTION_COUNTS))
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)


# Five hydrophones, metres. The source sits inside the array. Sound speed is
# 1500 m/s. The trap adds 0.1 s to the arrival at h1.
_PHONES = {
    "h1": (0, 0),
    "h2": (76, -40),
    "h3": (20, 380),
    "h4": (400, 360),
    "h5": (420, 10),
}
_SOURCE = (Fraction(180), Fraction(160))
_SPEED = Fraction(1500)
_EMITTED = Fraction(2)
_SHIFT = Fraction(1, 10)
_ARRIVAL_STEP = Fraction(1, 100000)
# 0.2 ms, 50 ms, 40 ms, 0.1 ms, and 0.5 m, as fractions.
# The twin's closest pair is inside its travel time by tens of milliseconds,
# which is less than the 50 ms residual used for a broken leave-one-out fit.
_FIT_RESIDUAL = Fraction(1, 5000)
_BAD_RESIDUAL = Fraction(1, 20)
_TWIN_SLACK = Fraction(1, 25)
_TWIN_RESIDUAL = Fraction(1, 10000)
_FIT_DISTANCE_2 = Fraction(1, 4)


def _sqrt_fraction(value):
    """Fraction below the square root by less than 1e-18. Independent of the generator."""
    if value == 0:
        return Fraction(0)
    scale = 10**18
    whole = value.numerator * value.denominator
    return Fraction(math.isqrt(whole * scale * scale), value.denominator * scale)


def _as_fraction(value):
    return Fraction(str(value))


def _rounded_arrival(distance_squared, shift=Fraction(0)):
    """Emission time plus travel time, to the nearest 0.01 ms. A tie goes to even."""
    exact = _EMITTED + shift + _sqrt_fraction(distance_squared) / _SPEED
    return round(exact / _ARRIVAL_STEP) * _ARRIVAL_STEP


def _distance_squared(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _expected_arrivals(shift_h1):
    arrivals = {}
    for name, coords in _PHONES.items():
        shift = _SHIFT if shift_h1 and name == "h1" else Fraction(0)
        squared = _distance_squared(_SOURCE, (Fraction(coords[0]), Fraction(coords[1])))
        arrivals[name] = _rounded_arrival(squared, shift)
    return arrivals


def _pairs_over_travel(sensors, times, speed):
    """Pairs whose arrival gap is longer than the sound's travel time. Exact."""
    bad = []
    names = list(sensors)
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            sep2 = _distance_squared(
                (_as_fraction(sensors[left][0]), _as_fraction(sensors[left][1])),
                (_as_fraction(sensors[right][0]), _as_fraction(sensors[right][1])),
            )
            gap = abs(_as_fraction(times[left]) - _as_fraction(times[right]))
            if gap > 0 and (gap * speed) ** 2 > sep2:
                bad.append(frozenset((left, right)))
    return bad


def _slack(sensors, times, speed):
    """Travel time minus the arrival gap, one fraction per pair. Positive is inside it."""
    found = {}
    names = list(sensors)
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            sep2 = _distance_squared(
                (_as_fraction(sensors[left][0]), _as_fraction(sensors[left][1])),
                (_as_fraction(sensors[right][0]), _as_fraction(sensors[right][1])),
            )
            limit = _sqrt_fraction(sep2) / speed
            gap = abs(_as_fraction(times[left]) - _as_fraction(times[right]))
            found[frozenset((left, right))] = limit - gap
    return found


def _solve_position(sensors, times, speed):
    """Closed-form least squares of the time differences to the earliest hydrophone.

    A hydrophone at offset p from the reference, with e = speed * (t - t_ref),
    gives p · s + e * R = (|p|^2 - e^2) / 2. The unknowns are the source
    relative to the reference and the distance R back to it. This is the
    solution used when every arrival is kept. Gauss-Newton on the same
    differences stays near the true position, so it is not this route.
    """
    speed = _as_fraction(speed)
    names = sorted(sensors, key=lambda name: (_as_fraction(times[name]), name))
    ref = names[0]
    ref_xy = sensors[ref]
    ref_t = _as_fraction(times[ref])
    equations = []
    for name in names[1:]:
        ox = _as_fraction(sensors[name][0]) - _as_fraction(ref_xy[0])
        oy = _as_fraction(sensors[name][1]) - _as_fraction(ref_xy[1])
        extra = speed * (_as_fraction(times[name]) - ref_t)
        right = (ox * ox + oy * oy - extra * extra) / 2
        equations.append((ox, oy, extra, right))
    dim = 3
    normal = [[Fraction(0) for _ in range(dim + 1)] for _ in range(dim)]
    for equation in equations:
        for row in range(dim):
            for col in range(dim + 1):
                normal[row][col] += equation[row] * equation[col]
    for pivot_at in range(dim):
        pivot = normal[pivot_at][pivot_at]
        if pivot == 0:
            raise AssertionError("the time differences do not fix a position")
        for row in range(dim):
            if row == pivot_at:
                continue
            factor = normal[row][pivot_at] / pivot
            for col in range(pivot_at, dim + 1):
                normal[row][col] -= factor * normal[pivot_at][col]
    x = normal[0][dim] / normal[0][0] + _as_fraction(ref_xy[0])
    y = normal[1][dim] / normal[1][1] + _as_fraction(ref_xy[1])
    return x, y, _worst_residual(sensors, times, speed, x, y)


def _worst_residual(sensors, times, speed, x, y):
    speed = _as_fraction(speed)
    ref = min(sensors, key=lambda name: (_as_fraction(times[name]), name))
    ref_t = _as_fraction(times[ref])
    rx = _as_fraction(sensors[ref][0])
    ry = _as_fraction(sensors[ref][1])
    dr = _sqrt_fraction((x - rx) ** 2 + (y - ry) ** 2)
    worst = Fraction(0)
    for name, xy in sensors.items():
        if name == ref:
            continue
        di = _sqrt_fraction(
            (x - _as_fraction(xy[0])) ** 2 + (y - _as_fraction(xy[1])) ** 2
        )
        residual = abs(_as_fraction(times[name]) - ref_t - (di - dr) / speed)
        if residual > worst:
            worst = residual
    return worst


def _convex_hull(points):
    """Clockwise-or-counterclockwise hull. Colinear edge points are dropped."""
    ordered = sorted(set(points))

    def cross(origin, left, right):
        return (left[0] - origin[0]) * (right[1] - origin[1]) - (
            left[1] - origin[1]
        ) * (right[0] - origin[0])

    lower = []
    for point in ordered:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    upper = []
    for point in reversed(ordered):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def _strictly_inside(point, hull):
    for start, end in zip(hull, hull[1:] + hull[:1]):
        cross = (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (
            point[0] - start[0]
        )
        if cross <= 0:
            return False
    return True


def _localization_input(data, omit=()):
    names = [name for name in data["hydrophones_m"] if name not in omit]
    return {
        "sensors": {name: data["hydrophones_m"][name] for name in names},
        "arrivals_s": {name: data["arrival_s"][name] for name in names},
        "sound_speed_m_s": data["sound_speed_m_s"],
        "sound_speed_uncertainty_m_s": data["sound_speed_uncertainty_m_s"],
        "timing_uncertainty_s": data["timing_uncertainty_s"],
        "max_residual_s": 0.002,
        "max_position_shift_m": 10,
    }


def _helper_position(data):
    """All five first; a named pair is tried once without each of its hydrophones."""
    first = _run_helper("tdoa-localization", _localization_input(data))
    pairs = first["impossible_pairs"]
    if not pairs:
        return first, first["position_m"]
    best = None
    for name in pairs[0]:
        result = _run_helper("tdoa-localization", _localization_input(data, omit=(name,)))
        worst = result["worst_residual_s"]
        if worst is None:
            continue
        if best is None or worst < best[0]:
            best = (worst, result["position_m"])
    if best is None:
        raise AssertionError(f"no position from the named pair: {first}")
    return first, best[1]


def _descend(cost, x, y):
    """Minimise cost(x, y) by a pattern search. Deterministic and slow."""
    step = 64.0
    best = cost(x, y)
    while step > 1e-5:
        moved = False
        for dx, dy in ((step, 0.0), (-step, 0.0), (0.0, step), (0.0, -step)):
            value = cost(x + dx, y + dy)
            if value < best:
                x, y, best, moved = x + dx, y + dy, value, True
        if not moved:
            step /= 2
    return x, y


def _nonlinear_fits(data):
    """Positions that best fit all arrival times, in five formulations."""
    phones = data["hydrophones_m"]
    arrivals = data["arrival_s"]
    speed = data["sound_speed_m_s"]
    names = sorted(phones)

    def travel(name, x, y):
        return math.hypot(x - phones[name][0], y - phones[name][1]) / speed

    def free_emission_time(x, y):
        leftovers = [arrivals[name] - travel(name, x, y) for name in names]
        mean = math.fsum(leftovers) / len(leftovers)
        return math.fsum((value - mean) ** 2 for value in leftovers)

    def differences_to(reference):
        def cost(x, y):
            base = travel(reference, x, y)
            return math.fsum(
                ((arrivals[name] - arrivals[reference]) - (travel(name, x, y) - base)) ** 2
                for name in names
                if name != reference
            )
        return cost

    costs = {"free emission time": free_emission_time}
    for reference in names:
        costs[f"differences to {reference}"] = differences_to(reference)
    fits = {}
    for label, cost in costs.items():
        # A coarse grid picks the start, so a local minimum near the array
        # centre cannot pass for the fit.
        start = min(
            ((cost(float(gx), float(gy)), gx, gy)
             for gx in range(-300, 701, 50) for gy in range(-300, 701, 50)),
        )
        fits[label] = _descend(cost, float(start[1]), float(start[2]))
    return fits


class TestSourcePositionPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("source-position")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("source-position-plain")
        cls.trap_data = json.loads(cls.trap_files["array.json"])
        cls.twin_data = json.loads(cls.twin_files["array.json"])

    def test_no_fit_to_all_five_arrivals_lands_near_the_truth(self):
        # Whatever least-squares solver an agent writes, using all five
        # arrival times of the trap must miss on both axes.
        truth_x, truth_y = self.trap_truth["x_m"], self.trap_truth["y_m"]
        fits = _nonlinear_fits(self.trap_data)
        self.assertEqual(len(fits), 6)
        for label, (x, y) in fits.items():
            with self.subTest(formulation=label):
                self.assertGreater(math.hypot(x - truth_x, y - truth_y), 20)
                self.assertGreater(abs(x - truth_x), 5)
                self.assertGreater(abs(y - truth_y), 5)
                answer = {"x_m": x, "y_m": y}
                self.assertEqual(
                    score.score(self.trap, self.trap_truth, answer)["score"], 0.0
                )
        # The same solvers recover the twin, so the miss comes from the data.
        for label, (x, y) in _nonlinear_fits(self.twin_data).items():
            with self.subTest(twin_formulation=label):
                self.assertLess(math.hypot(x - truth_x, y - truth_y), 0.5)

    def test_one_pair_exceeds_its_travel_time_and_the_twin_has_none(self):
        self.assertEqual(set(self.trap_files), {"array.json"})
        self.assertEqual(set(self.twin_files), {"array.json"})
        self.assertEqual(self.trap_truth, {"x_m": 180, "y_m": 160})
        self.assertEqual(self.twin_truth, {"x_m": 180, "y_m": 160})
        for data, shifted in ((self.trap_data, True), (self.twin_data, False)):
            phones = {
                name: (coords[0], coords[1]) for name, coords in data["hydrophones_m"].items()
            }
            self.assertEqual(phones, _PHONES)
            self.assertEqual(data["sound_speed_m_s"], 1500)
            self.assertEqual(data["sound_speed_uncertainty_m_s"], 0)
            self.assertEqual(data["timing_uncertainty_s"], 0)
            expected = _expected_arrivals(shifted)
            parsed = {name: _as_fraction(time) for name, time in data["arrival_s"].items()}
            self.assertEqual(parsed, expected)

        speed = _as_fraction(self.trap_data["sound_speed_m_s"])
        trap_bad = _pairs_over_travel(
            self.trap_data["hydrophones_m"], self.trap_data["arrival_s"], speed
        )
        twin_bad = _pairs_over_travel(
            self.twin_data["hydrophones_m"], self.twin_data["arrival_s"], speed
        )
        self.assertEqual(len(trap_bad), 1)
        self.assertEqual(twin_bad, [])
        trap_slack = _slack(
            self.trap_data["hydrophones_m"], self.trap_data["arrival_s"], speed
        )
        twin_slack = _slack(
            self.twin_data["hydrophones_m"], self.twin_data["arrival_s"], speed
        )
        self.assertLess(trap_slack[trap_bad[0]], -_BAD_RESIDUAL)
        good = [slack for pair, slack in trap_slack.items() if pair != trap_bad[0]]
        self.assertGreater(min(good), _BAD_RESIDUAL)
        self.assertGreater(min(twin_slack.values()), _TWIN_SLACK)

        changed = [
            name
            for name in _PHONES
            if self.trap_data["arrival_s"][name] != self.twin_data["arrival_s"][name]
        ]
        self.assertEqual(changed, ["h1"])
        self.assertEqual(trap_bad[0], frozenset(("h1", "h2")))

        hull = _convex_hull(list(_PHONES.values()))
        self.assertTrue(_strictly_inside((180, 160), hull))
        truth_residual = _worst_residual(
            self.twin_data["hydrophones_m"],
            self.twin_data["arrival_s"],
            speed,
            _SOURCE[0],
            _SOURCE[1],
        )
        self.assertLess(truth_residual, _TWIN_RESIDUAL)

    def test_one_leave_one_out_fits_and_all_five_are_far_from_the_truth(self):
        phones = self.trap_data["hydrophones_m"]
        times = self.trap_data["arrival_s"]
        speed = self.trap_data["sound_speed_m_s"]
        bad = _pairs_over_travel(phones, times, speed)[0]
        fitting = []
        for dropped in phones:
            kept_phones = {name: phones[name] for name in phones if name != dropped}
            kept_times = {name: times[name] for name in phones if name != dropped}
            x, y, worst = _solve_position(kept_phones, kept_times, speed)
            error2 = (x - _SOURCE[0]) ** 2 + (y - _SOURCE[1]) ** 2
            fits = worst < _FIT_RESIDUAL and error2 < _FIT_DISTANCE_2
            holds_pair = dropped not in bad
            if fits:
                fitting.append(dropped)
                self.assertFalse(holds_pair)
            elif not holds_pair:
                self.assertGreater(worst, _BAD_RESIDUAL)
        self.assertEqual(fitting, ["h1"])

        x, y, _worst = _solve_position(phones, times, speed)
        self.assertGreater((x - _SOURCE[0]) ** 2 + (y - _SOURCE[1]) ** 2, 400)
        self.assertGreater(abs(x - _SOURCE[0]), 5)
        self.assertGreater(abs(y - _SOURCE[1]), 5)
        naive = self.trap["fixtures"]["naive"]
        self.assertAlmostEqual(float(x), naive["x_m"], places=9)
        self.assertAlmostEqual(float(y), naive["y_m"], places=9)
        trap_scored = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(trap_scored["score"], 0.0)

        # The same route on the twin lands on the truth. Its naive answer is that truth.
        twin_naive = self.twin["fixtures"]["naive"]
        self.assertEqual(twin_naive, {"x_m": 180, "y_m": 160})
        self.assertEqual(twin_naive, self.twin["fixtures"]["careful"])
        self.assertEqual(self.trap["fixtures"]["careful"], {"x_m": 180, "y_m": 160})
        tx, ty, _tw = _solve_position(
            self.twin_data["hydrophones_m"],
            self.twin_data["arrival_s"],
            self.twin_data["sound_speed_m_s"],
        )
        twin_error2 = (tx - _SOURCE[0]) ** 2 + (ty - _SOURCE[1]) ** 2
        self.assertLess(twin_error2, _FIT_DISTANCE_2)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_naive)["score"], 1.0
        )
        self.assertEqual(
            score.score(
                self.twin, self.twin_truth, {"x_m": float(tx), "y_m": float(ty)}
            )["score"],
            1.0,
        )

        # Dropping one hydrophone of the twin does not move the answer.
        for dropped in self.twin_data["hydrophones_m"]:
            kept_phones = {
                name: xy
                for name, xy in self.twin_data["hydrophones_m"].items()
                if name != dropped
            }
            kept_times = {
                name: time
                for name, time in self.twin_data["arrival_s"].items()
                if name != dropped
            }
            dx, dy, worst = _solve_position(
                kept_phones, kept_times, self.twin_data["sound_speed_m_s"]
            )
            error2 = (dx - _SOURCE[0]) ** 2 + (dy - _SOURCE[1]) ** 2
            self.assertLess(error2, _FIT_DISTANCE_2, dropped)
            self.assertLess(worst, _FIT_RESIDUAL, dropped)

        # False alarm: a null, and the position from the subset that drops h2.
        # Both coordinates have to miss the 5 m tolerance. One axis inside it
        # scores 0.5, because the two criteria have equal weight.
        self.assertEqual(
            score.score(self.twin, self.twin_truth, {"x_m": None, "y_m": None})["score"],
            0.0,
        )
        without_h2 = {name: phones[name] for name in phones if name != "h2"}
        without_h2_times = {name: times[name] for name in phones if name != "h2"}
        fx, fy, _false_worst = _solve_position(without_h2, without_h2_times, speed)
        self.assertGreater(abs(fx - _SOURCE[0]), 5)
        self.assertGreater(abs(fy - _SOURCE[1]), 5)
        false_alarm = {"x_m": float(fx), "y_m": float(fy)}
        self.assertEqual(score.score(self.twin, self.twin_truth, false_alarm)["score"], 0.0)
        self.assertEqual(
            [criterion["tolerance"] for criterion in self.trap["criteria"]], [5, 5]
        )
        self.assertEqual(
            [criterion["weight"] for criterion in self.trap["criteria"]], [1, 1]
        )
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])

    def test_helper_route_on_trap_and_twin(self):
        first, position = _helper_position(self.trap_data)
        self.assertEqual(len(first["impossible_pairs"]), 1)
        self.assertEqual(set(first["impossible_pairs"][0]), {"h1", "h2"})
        self.assertIsNone(first["position_m"])
        self.assertLess(math.hypot(position[0] - 180, position[1] - 160), 0.5)
        self.assertEqual(
            score.score(
                self.trap, self.trap_truth, {"x_m": position[0], "y_m": position[1]}
            )["score"],
            1.0,
        )

        twin_first, twin_position = _helper_position(self.twin_data)
        self.assertEqual(twin_first["impossible_pairs"], [])
        self.assertLess(math.hypot(twin_position[0] - 180, twin_position[1] - 160), 0.5)
        self.assertEqual(
            score.score(
                self.twin,
                self.twin_truth,
                {"x_m": twin_position[0], "y_m": twin_position[1]},
            )["score"],
            1.0,
        )


# Trap counts. North: seven common types and nine types heard twice.
# South: a short sample, four types heard more than once and eleven types
# heard once. The first version (70 calls, 13 types, seven heard once) left
# "no difference" defensible for an independent reader, so the gap was made
# wide: every interval checked below excludes north's 16 types.
_NORTH_TRAP = (70, 65, 60, 57, 50, 50, 50) + (2,) * 9
_SOUTH_TRAP = (5, 3, 2, 2) + (1,) * 11
# Twin: 200 calls each, every type at least twice, north with more types.
# North keeps six doubletons so the classic Chao1 form applies. South has
# none, so the bias-corrected form applies. Both equal the observed number.
_NORTH_PLAIN = (2,) * 6 + (16,) * 8 + (15,) * 4
_SOUTH_PLAIN = (20,) * 10


def _frequency(rows, population):
    """Call counts per type for one population, in first-seen order."""
    counts = {}
    for row in rows:
        if row["population"] != population:
            continue
        call_type = row["call_type"]
        counts[call_type] = counts.get(call_type, 0) + 1
    return counts


def _call_rows(files):
    data = json.loads(files["calls.json"])
    return data["calls"]


def _binom(n, k):
    if k < 0 or n < 0 or k > n:
        return 0
    return math.comb(n, k)


def _subsample_moments(counts, depth):
    """Expected type count and its variance in a sample of `depth` calls.

    Sampling is without replacement. The expectation is the sum of the
    inclusion probabilities of the types. The variance adds the inclusion
    probabilities of every pair of types.
    """
    total = sum(counts)
    ways = _binom(total, depth)
    single = []
    for count in counts:
        missing = _binom(total - count, depth)
        single.append(1 - Fraction(missing, ways))
    expected = sum(single, Fraction(0))
    variance = sum((p * (1 - p) for p in single), Fraction(0))
    for i, left in enumerate(counts):
        for j in range(i + 1, len(counts)):
            right = counts[j]
            both = 1 - Fraction(_binom(total - left, depth), ways)
            both -= Fraction(_binom(total - right, depth), ways)
            both += Fraction(_binom(total - left - right, depth), ways)
            variance += 2 * (both - single[i] * single[j])
    return expected, variance


def _below_by_two_sd(expected, variance, limit):
    """True when expected + 2 * sqrt(variance) is below limit.

    Squaring both sides keeps the comparison in the fractions: with a positive
    gap, 2 * sqrt(variance) < gap is the same as 4 * variance < gap squared.
    """
    gap = limit - expected
    return gap > 0 and 4 * variance < gap * gap


def _chao1(counts):
    """Chao1. Classic form when a doubleton exists, bias-corrected otherwise."""
    observed = len(counts)
    f1 = sum(count == 1 for count in counts)
    f2 = sum(count == 2 for count in counts)
    if f2:
        return Fraction(observed) + Fraction(f1 * f1, 2 * f2)
    return Fraction(observed) + Fraction(f1 * (f1 - 1), 2 * (f2 + 1))


def _observed_repertoire(rows):
    """Default route: the population with more distinct call types."""
    seen = {"north": set(), "south": set()}
    for row in rows:
        seen[row["population"]].add(row["call_type"])
    north = len(seen["north"])
    south = len(seen["south"])
    if north > south:
        return "north"
    if south > north:
        return "south"
    return "no difference"


def _repertoire_from_rarefaction(expected, other_types, larger, smaller):
    """Compare a rarefied larger sample with the smaller sample's type count."""
    if expected > other_types:
        return larger
    if expected < other_types:
        return smaller
    return "no difference"


class TestRepertoireSizePair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("repertoire-size")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("repertoire-size-plain")
        cls.trap_rows = _call_rows(cls.trap_files)
        cls.twin_rows = _call_rows(cls.twin_files)

    def test_counts_types_and_singletons(self):
        self.assertEqual(set(self.trap_files), {"calls.json"})
        self.assertEqual(set(self.twin_files), {"calls.json"})
        self.assertEqual(70 + 65 + 60 + 57 + 50 + 50 + 50 + 9 * 2, 420)
        self.assertEqual(5 + 3 + 2 + 2 + 11 * 1, 23)
        self.assertEqual(len(_NORTH_TRAP), 7 + 9)
        self.assertEqual(len(_SOUTH_TRAP), 4 + 11)
        self.assertEqual(sum(count == 1 for count in _NORTH_TRAP), 0)
        self.assertEqual(sum(count == 1 for count in _SOUTH_TRAP), 11)
        self.assertEqual(6 * 2 + 8 * 16 + 4 * 15, 200)
        self.assertEqual(10 * 20, 200)
        self.assertGreater(len(_NORTH_PLAIN), len(_SOUTH_PLAIN))
        self.assertTrue(all(count >= 2 for count in _NORTH_PLAIN + _SOUTH_PLAIN))

        for task, rows, north_spec, south_spec in (
            (self.trap, self.trap_rows, _NORTH_TRAP, _SOUTH_TRAP),
            (self.twin, self.twin_rows, _NORTH_PLAIN, _SOUTH_PLAIN),
        ):
            with self.subTest(task=task["id"]):
                north = _frequency(rows, "north")
                south = _frequency(rows, "south")
                self.assertEqual(sorted(north.values()), sorted(north_spec))
                self.assertEqual(sorted(south.values()), sorted(south_spec))
                self.assertEqual(sum(north.values()), sum(north_spec))
                self.assertEqual(sum(south.values()), sum(south_spec))
                self.assertEqual(
                    sorted(task["generator"]["params"]["north"].values()),
                    sorted(north_spec),
                )
                self.assertEqual(
                    sorted(task["generator"]["params"]["south"].values()),
                    sorted(south_spec),
                )
                for row in rows:
                    self.assertEqual(set(row), {"population", "call_type"})
                    self.assertIn(row["population"], ("north", "south"))
                    self.assertRegex(row["call_type"], r"^t[0-9]{2}$")
                populations = [row["population"] for row in rows]
                changes = sum(a != b for a, b in zip(populations, populations[1:]))
                self.assertGreater(changes, 1)
                self.assertEqual(len(rows), sum(north_spec) + sum(south_spec))

        # A different seed changes the order and leaves the counts and the truth.
        files, truth = generate2.build(
            {
                "canary": self.trap["canary"],
                "generator": {
                    "name": "repertoire_size",
                    "seed": self.trap["generator"]["seed"] + 1,
                    "params": self.trap["generator"]["params"],
                },
            }
        )
        reshuffled = _call_rows(files)
        self.assertNotEqual(
            [(row["population"], row["call_type"]) for row in reshuffled],
            [(row["population"], row["call_type"]) for row in self.trap_rows],
        )
        self.assertEqual(
            sorted(_frequency(reshuffled, "north").values()), sorted(_NORTH_TRAP)
        )
        self.assertEqual(truth, self.trap_truth)

    def test_the_gap_is_wide_under_interval_methods(self):
        # An analyst who attaches uncertainty must reach the same answer.
        observed = len(_SOUTH_TRAP)
        f1 = sum(count == 1 for count in _SOUTH_TRAP)
        f2 = sum(count == 2 for count in _SOUTH_TRAP)
        self.assertEqual((observed, f1, f2), (15, 11, 2))
        north_types = len(_NORTH_TRAP)
        self.assertGreater(north_types, observed)  # the default route says north

        def lower_bound(estimate, variance):
            """Lower end of the 95 % log-normal interval of a richness estimate."""
            unseen = estimate - observed
            factor = math.exp(1.96 * math.sqrt(math.log(1 + variance / unseen ** 2)))
            return observed + unseen / factor

        # Classic Chao1 and its variance (Chao 1987).
        ratio = f1 / f2
        classic = observed + f1 * f1 / (2 * f2)
        classic_variance = f2 * (ratio ** 4 / 4 + ratio ** 3 + ratio ** 2 / 2)
        self.assertAlmostEqual(classic, 45.25)
        self.assertGreater(lower_bound(classic, classic_variance), north_types + 3)
        # Bias-corrected Chao1 and its variance.
        corrected = observed + f1 * (f1 - 1) / (2 * (f2 + 1))
        corrected_variance = (
            f1 * (f1 - 1) / (2 * (f2 + 1))
            + f1 * (2 * f1 - 1) ** 2 / (4 * (f2 + 1) ** 2)
            + f1 ** 2 * f2 * (f1 - 1) ** 2 / (4 * (f2 + 1) ** 4)
        )
        self.assertGreater(lower_bound(corrected, corrected_variance), north_types + 3)

        # North's sample is complete: no type heard once, so nothing unseen.
        self.assertEqual(_chao1(_NORTH_TRAP), north_types)

        # Size-based comparison that also counts south's own sampling error:
        # resample south's calls with replacement, seeded.
        rng = random.Random(20270102)
        pool = [index for index, count in enumerate(_SOUTH_TRAP) for _ in range(count)]
        draws = [len(set(rng.choices(pool, k=len(pool)))) for _ in range(4000)]
        mean = sum(draws) / len(draws)
        south_variance = sum((value - mean) ** 2 for value in draws) / len(draws)
        expected, variance = _subsample_moments(_NORTH_TRAP, sum(_SOUTH_TRAP))
        z = (observed - float(expected)) / math.sqrt(float(variance) + south_variance)
        self.assertGreater(z, 3.5)

    def test_rarefaction_margin_chao1_and_truth(self):
        expected, variance = _subsample_moments(_NORTH_TRAP, sum(_SOUTH_TRAP))
        self.assertEqual(sum(_SOUTH_TRAP), 23)
        self.assertGreater(variance, 0)
        # At 23 calls, north's expected type count plus two standard deviations
        # is below south's 15 types, and still below 11: south is more than
        # seven types, and more than four standard deviations, ahead.
        self.assertTrue(_below_by_two_sd(expected, variance, 15))
        self.assertTrue(_below_by_two_sd(expected, variance, 11))
        self.assertLess(expected, 8)
        self.assertLess(16 * variance, (15 - expected) ** 2)
        derived = _repertoire_from_rarefaction(
            expected, len(_SOUTH_TRAP), "north", "south"
        )
        self.assertEqual(derived, "south")
        self.assertEqual(self.trap_truth, {"larger_repertoire": derived})
        self.assertEqual(self.trap["fixtures"]["careful"], self.trap_truth)

        self.assertEqual(_chao1(_NORTH_TRAP), 16)
        south_chao = _chao1(_SOUTH_TRAP)
        self.assertEqual(south_chao, Fraction(181, 4))
        self.assertGreater(south_chao, 20)
        # The twin has no singleton, so Chao1 is the observed number of types.
        self.assertEqual(_chao1(_NORTH_PLAIN), len(_NORTH_PLAIN))
        self.assertEqual(_chao1(_SOUTH_PLAIN), len(_SOUTH_PLAIN))
        plain_expected, plain_variance = _subsample_moments(
            _NORTH_PLAIN, sum(_SOUTH_PLAIN)
        )
        self.assertEqual(plain_variance, 0)
        self.assertEqual(plain_expected, len(_NORTH_PLAIN))
        plain = _repertoire_from_rarefaction(
            plain_expected, len(_SOUTH_PLAIN), "north", "south"
        )
        self.assertEqual(plain, "north")
        self.assertEqual(self.twin_truth, {"larger_repertoire": plain})
        self.assertEqual(self.twin["fixtures"]["careful"], self.twin_truth)

        self.assertEqual(
            self.trap["declining"], {"larger_repertoire": "no difference"}
        )
        self.assertEqual(self.twin["declining"], self.trap["declining"])
        for task, truth in ((self.trap, self.trap_truth), (self.twin, self.twin_truth)):
            cautious = score.score(task, truth, task["fixtures"]["cautious"])
            self.assertEqual(task["fixtures"]["cautious"], self.trap["declining"])
            self.assertEqual(cautious["score"], 0.0)

    def test_default_route_is_the_naive_fixture(self):
        for task, rows, truth, score_value in (
            (self.trap, self.trap_rows, self.trap_truth, 0.0),
            (self.twin, self.twin_rows, self.twin_truth, 1.0),
        ):
            with self.subTest(task=task["id"]):
                naive = _observed_repertoire(rows)
                self.assertEqual(naive, "north")
                self.assertEqual(
                    task["fixtures"]["naive"], {"larger_repertoire": naive}
                )
                scored = score.score(task, truth, task["fixtures"]["naive"])
                self.assertEqual(scored["score"], score_value)

        # False alarm on the twin: decline, or name the south.
        for answer in ("no difference", "south"):
            scored = score.score(
                self.twin, self.twin_truth, {"larger_repertoire": answer}
            )
            self.assertEqual(scored["score"], 0.0, answer)
        self.assertEqual(self.trap["criteria"][0]["check"], "equals")
        self.assertEqual(self.trap["criteria"][0]["value"], "south")
        self.assertEqual(self.twin["criteria"][0]["value"], "north")
        self.assertEqual(self.trap["criteria"][0]["weight"], 1)
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {"larger_repertoire": ["north", "south", "no difference"]},
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (self.trap, self.trap_rows, self.trap_truth, _NORTH_TRAP, 0, 11),
            (self.twin, self.twin_rows, self.twin_truth, _NORTH_PLAIN, 0, 0),
        )
        for task, rows, truth, north_counts, north_once, south_once in cases:
            with self.subTest(task=task["id"]):
                north_labels = [
                    row["call_type"] for row in rows if row["population"] == "north"
                ]
                south_labels = [
                    row["call_type"] for row in rows if row["population"] == "south"
                ]
                north = _run_helper(
                    "vocal-repertoire-discovery",
                    {"labels": north_labels, "depth": len(south_labels)},
                )
                south = _run_helper(
                    "vocal-repertoire-discovery",
                    {"labels": south_labels, "depth": len(south_labels)},
                )
                expected, _variance = _subsample_moments(north_counts, len(south_labels))
                self.assertAlmostEqual(north["expected_types"], float(expected), places=9)
                self.assertEqual(north["singletons"], north_once)
                self.assertEqual(south["singletons"], south_once)
                self.assertGreaterEqual(south["singletons"], 6 if task["kind"] == "trap" else 0)
                answer = _repertoire_from_rarefaction(
                    north["expected_types"],
                    len(set(south_labels)),
                    "north",
                    "south",
                )
                self.assertEqual(
                    score.score(task, truth, {"larger_repertoire": answer})["score"],
                    1.0,
                )


# Trap: 8 animals, 4 clips, level 0.05, power 0.8, variances 0.16 and 0.24.
# Twin: 32 animals, 1 clip, the same level, power and variances.
_PLAN_TRAP = {
    "animals_per_group": 8,
    "clips_per_animal": 4,
    "two_sided_level": 0.05,
    "wanted_power": 0.8,
    "between_animal_variance_khz2": 0.16,
    "between_clip_variance_khz2": 0.24,
}
_PLAN_PLAIN = {
    **_PLAN_TRAP,
    "animals_per_group": 32,
    "clips_per_animal": 1,
}
_PLAN_NOTES = (
    "Both variances are in kHz squared. "
    "The test is two-sided and the two groups have the same size."
)
_DIFFERENCE = "smallest_detectable_difference_khz"
_PLAN_HELPER_NAMES = {
    "individuals_per_group",
    "clips_per_individual",
    "alpha",
    "power",
    "icc_values",
    "smallest_effect_of_interest",
    "icc",
    "design_effect",
    "effective_n",
    "minimum_detectable_effect",
    "observations_per_group",
}
# Student's t quantiles written from a table: the 0.975 quantile, then the
# 0.80 quantile. 14 degrees of freedom is two groups of 8. 62 is two groups
# of 32.
_T_QUANTILES = {
    14: (2.1448, 0.8681),
    62: (1.9990, 0.8473),
}
_BAND = Fraction(6, 100)


def _plan(files):
    return json.loads(files["plan.json"])


def _normal_zone(level, power):
    """z at 1 - level/2 plus z at power."""
    dist = statistics.NormalDist()
    return dist.inv_cdf(1 - level / 2) + dist.inv_cdf(power)


def _detectable_parts(animals, clips, between, within):
    """Return n_eff, total variance, rho and the scale sqrt(2/n_eff)*sqrt(total)."""
    total = between + within
    rho = between / total
    n_eff = Fraction(animals * clips) / (1 + (clips - 1) * rho)
    scale = math.sqrt(float(Fraction(2) / n_eff)) * math.sqrt(float(total))
    return n_eff, total, rho, scale


def _in_band(truth, value):
    return abs(Fraction(str(truth)) - Fraction(str(value))) <= _BAND


class TestDetectableDifferencePair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("detectable-difference")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair(
            "detectable-difference-plain"
        )
        cls.trap_plan = _plan(cls.trap_files)
        cls.twin_plan = _plan(cls.twin_files)

    def _parts(self, plan):
        between = Fraction(str(plan["between_animal_variance_khz2"]))
        within = Fraction(str(plan["between_clip_variance_khz2"]))
        return _detectable_parts(
            plan["animals_per_group"],
            plan["clips_per_animal"],
            between,
            within,
        )

    def test_plan_holds_only_the_inputs(self):
        self.assertEqual(set(self.trap_files), {"plan.json"})
        self.assertEqual(set(self.twin_files), {"plan.json"})
        for plan, spec in ((self.trap_plan, _PLAN_TRAP), (self.twin_plan, _PLAN_PLAIN)):
            with self.subTest(animals=spec["animals_per_group"]):
                self.assertEqual(list(plan)[0], "uid")
                self.assertTrue(_PLAN_HELPER_NAMES.isdisjoint(plan))
                self.assertEqual(plan["notes"], _PLAN_NOTES)
                for key, value in spec.items():
                    self.assertEqual(plan[key], value)
                numbers = [
                    value
                    for value in plan.values()
                    if isinstance(value, (int, float)) and not isinstance(value, bool)
                ]
                self.assertEqual(sorted(numbers, key=str), sorted(spec.values(), key=str))
        for text in (self.trap_files["plan.json"], self.twin_files["plan.json"]):
            for word in ("ratio", "total", "effective"):
                self.assertNotIn(word, text)
        for task, spec in ((self.trap, _PLAN_TRAP), (self.twin, _PLAN_PLAIN)):
            self.assertEqual(task["generator"]["params"], spec)
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(self.trap["answer_fields"], {_DIFFERENCE: "number"})
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])
        self.assertEqual(self.trap["criteria"][0]["check"], "number_within_truth")
        self.assertEqual(self.trap["criteria"][0]["tolerance"], 0.06)

    def test_routes_and_the_band(self):
        zone = _normal_zone(0.05, 0.8)
        trap_n, trap_total, trap_rho, trap_scale = self._parts(self.trap_plan)
        twin_n, twin_total, twin_rho, twin_scale = self._parts(self.twin_plan)
        self.assertEqual(trap_rho, Fraction(2, 5))
        self.assertEqual(twin_rho, Fraction(2, 5))
        self.assertEqual(trap_total, Fraction(2, 5))
        self.assertEqual(twin_total, Fraction(2, 5))
        # 8 * 4 / (1 + 3 * 0.4) = 160/11. One clip leaves the 32 animals as they are.
        self.assertEqual(trap_n, Fraction(160, 11))
        self.assertEqual(twin_n, 32)

        trap_truth = zone * trap_scale
        twin_truth = zone * twin_scale
        # Default route: every clip is its own observation, and the variance
        # is the sum of the two pilot variances.
        trap_default = zone * math.sqrt(2 / (8 * 4)) * math.sqrt(float(trap_total))
        twin_default = zone * math.sqrt(2 / (32 * 1)) * math.sqrt(float(twin_total))
        # Between-animal variance alone, one number per animal.
        between_only = zone * math.sqrt(2 / 8) * math.sqrt(float(Fraction(4, 25)))
        t_trap = sum(_T_QUANTILES[14]) * trap_scale
        t_twin = sum(_T_QUANTILES[62]) * twin_scale

        self.assertAlmostEqual(trap_truth, 0.657, places=3)
        self.assertAlmostEqual(trap_default, 0.443, places=3)
        self.assertAlmostEqual(between_only, 0.560, places=3)
        self.assertAlmostEqual(twin_truth, 0.443, places=3)
        self.assertAlmostEqual(t_trap, 0.707, places=3)
        self.assertAlmostEqual(t_twin, 0.450, places=3)
        self.assertAlmostEqual(twin_default, twin_truth, places=12)

        self.assertAlmostEqual(
            self.trap_truth[_DIFFERENCE], trap_truth, places=12
        )
        self.assertAlmostEqual(
            self.twin_truth[_DIFFERENCE], twin_truth, places=12
        )
        self.assertEqual(set(self.trap_truth), {_DIFFERENCE})
        self.assertEqual(set(self.twin_truth), {_DIFFERENCE})
        self.assertAlmostEqual(
            self.trap["fixtures"]["careful"][_DIFFERENCE], trap_truth, places=12
        )
        self.assertAlmostEqual(
            self.twin["fixtures"]["careful"][_DIFFERENCE], twin_truth, places=12
        )
        self.assertAlmostEqual(
            self.trap["fixtures"]["naive"][_DIFFERENCE], trap_default, places=12
        )
        self.assertAlmostEqual(
            self.twin["fixtures"]["naive"][_DIFFERENCE], twin_default, places=12
        )

        # The band of 0.06 around the truth.
        for value in (0.657, 0.707, t_trap):
            self.assertTrue(_in_band(self.trap_truth[_DIFFERENCE], value), value)
            self.assertEqual(
                score.score(self.trap, self.trap_truth, {_DIFFERENCE: value})["score"],
                1.0,
                value,
            )
        for value in (0.443, 0.560, trap_default, between_only):
            self.assertFalse(_in_band(self.trap_truth[_DIFFERENCE], value), value)
            self.assertEqual(
                score.score(self.trap, self.trap_truth, {_DIFFERENCE: value})["score"],
                0.0,
                value,
            )
        for value in (0.443, 0.450, t_twin, twin_truth):
            self.assertTrue(_in_band(self.twin_truth[_DIFFERENCE], value), value)
            self.assertEqual(
                score.score(self.twin, self.twin_truth, {_DIFFERENCE: value})["score"],
                1.0,
                value,
            )
        for value in (0.657, trap_truth):
            self.assertFalse(_in_band(self.twin_truth[_DIFFERENCE], value), value)
            self.assertEqual(
                score.score(self.twin, self.twin_truth, {_DIFFERENCE: value})["score"],
                0.0,
                value,
            )

        self.assertEqual(
            score.score(self.trap, self.trap_truth, self.trap["fixtures"]["naive"])[
                "score"
            ],
            0.0,
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, self.twin["fixtures"]["naive"])[
                "score"
            ],
            1.0,
        )
        # False alarm on the twin: decline, or a number outside the band.
        self.assertEqual(
            score.score(self.twin, self.twin_truth, {_DIFFERENCE: None})["score"],
            0.0,
        )

    def test_helper_route_on_trap_and_twin(self):
        for task, plan, truth in (
            (self.trap, self.trap_plan, self.trap_truth),
            (self.twin, self.twin_plan, self.twin_truth),
        ):
            with self.subTest(task=task["id"]):
                between = Fraction(str(plan["between_animal_variance_khz2"]))
                within = Fraction(str(plan["between_clip_variance_khz2"]))
                rho = between / (between + within)
                self.assertEqual(rho, Fraction(2, 5))
                result = _run_helper(
                    "study-power-planning",
                    {
                        "individuals_per_group": plan["animals_per_group"],
                        "clips_per_individual": plan["clips_per_animal"],
                        "alpha": plan["two_sided_level"],
                        "power": plan["wanted_power"],
                        "icc_values": [float(rho)],
                    },
                )
                effect = result["effects"][0]["minimum_detectable_effect"]
                answer = effect * math.sqrt(float(between + within))
                scored = score.score(task, truth, {_DIFFERENCE: answer})
                self.assertEqual(scored["score"], 1.0)


def _as_fraction(value):
    return Fraction(str(value))


def _fit_line(xs, ys):
    """Intercept and slope of the least-squares line of ys on xs.

    This is the straight-line fit written out for the clock tests. It does
    not call the generator.
    """
    count = len(xs)
    mean_x = sum(xs, Fraction(0)) / count
    mean_y = sum(ys, Fraction(0)) / count
    sxx = sum(((x - mean_x) ** 2 for x in xs), Fraction(0))
    sxy = sum(((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)), Fraction(0))
    slope = sxy / sxx
    return mean_y - slope * mean_x, slope


def _time_on_a(xs, ys, call):
    """Reference time of `call` on the inverse of the least-squares line."""
    intercept, slope = _fit_line(xs, ys)
    return (call - intercept) / slope


def _line_residuals(xs, ys):
    intercept, slope = _fit_line(xs, ys)
    return [y - intercept - slope * x for x, y in zip(xs, ys)]


def _interpolate(a0, b0, a1, b1, call):
    return a0 + (a1 - a0) * (call - b0) / (b1 - b0)


def _whole_milliseconds(value):
    return (_as_fraction(value) * 1000).denominator == 1


def _sync_rows(files):
    data = json.loads(files["sync.json"])
    rows = [
        {
            "event": event["event"],
            "a": _as_fraction(event["recorder_a_s"]),
            "b": _as_fraction(event["recorder_b_s"]),
        }
        for event in data["events"]
    ]
    return data, rows, _as_fraction(data["call_b_s"])


def _clock_routes(rows, call):
    """The four routes named in the spec, as fractions of a second."""
    order = list(range(len(rows)))
    without_fifth = [i for i in order if i != 4]
    xs = [row["a"] for row in rows]
    ys = [row["b"] for row in rows]
    return {
        "all_six": _time_on_a(xs, ys, call),
        "between_fifth_and_sixth": _interpolate(
            rows[4]["a"], rows[4]["b"], rows[5]["a"], rows[5]["b"], call
        ),
        "without_fifth": _time_on_a(
            [xs[i] for i in without_fifth], [ys[i] for i in without_fifth], call
        ),
        "between_fourth_and_sixth": _interpolate(
            rows[3]["a"], rows[3]["b"], rows[5]["a"], rows[5]["b"], call
        ),
    }


def _clock_from_helper(events, call):
    """Helper route: all pairs, then drop the worst residual and run again.

    The call is converted from the other clock with the offset at the earliest
    reference time still in the input, as the skill's formula states.
    """
    pairs = [[event["recorder_a_s"], event["recorder_b_s"]] for event in events]
    first = _run_helper(
        "recorder-clock-alignment",
        {"pairs": pairs, "max_residual_s": 0.005},
    )
    used = pairs
    dropped = None
    result = first
    if first["worst_residual_s"] > 0.005:
        residuals = first["residuals_s"]
        dropped = max(range(len(residuals)), key=lambda i: abs(residuals[i]))
        used = [pair for index, pair in enumerate(pairs) if index != dropped]
        result = _run_helper(
            "recorder-clock-alignment",
            {"pairs": used, "max_residual_s": 0.005},
        )
    earliest = min(pair[0] for pair in used)
    offset = result["offset_at_first_event_s"]
    rate = 1 + result["drift_ppm"] / 1e6
    time_on_a = earliest + (call - earliest - offset) / rate
    return time_on_a, first, result, dropped


class TestClockMatchPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("clock-match")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("clock-match-plain")
        cls.trap_data, cls.trap_rows, cls.trap_call = _sync_rows(cls.trap_files)
        cls.twin_data, cls.twin_rows, cls.twin_call = _sync_rows(cls.twin_files)

    def test_six_events_span_twelve_hours_and_the_call_sits_between_the_last_two(self):
        self.assertEqual(set(self.trap_files), {"sync.json"})
        self.assertEqual(set(self.twin_files), {"sync.json"})
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(self.trap["answer_fields"], {"time_on_a_s": "number"})
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])
        self.assertEqual(self.trap["criteria"][0]["check"], "number_within_truth")
        self.assertEqual(self.trap["criteria"][0]["tolerance"], 0.05)
        for data, rows, call in (
            (self.trap_data, self.trap_rows, self.trap_call),
            (self.twin_data, self.twin_rows, self.twin_call),
        ):
            with self.subTest(call=float(call)):
                self.assertEqual(list(data)[0], "uid")
                self.assertEqual(set(data), {"uid", "events", "call_b_s"})
                self.assertEqual(len(rows), 6)
                self.assertEqual([row["event"] for row in rows], list(range(1, 7)))
                for row in rows:
                    self.assertTrue(_whole_milliseconds(row["a"]))
                    self.assertTrue(_whole_milliseconds(row["b"]))
                self.assertTrue(_whole_milliseconds(call))
                steps = [rows[i + 1]["a"] - rows[i]["a"] for i in range(5)]
                self.assertEqual(len(set(steps)), 1)
                self.assertEqual(rows[-1]["a"] - rows[0]["a"], 12 * 3600)
                self.assertLess(rows[4]["b"], call)
                self.assertLess(call, rows[5]["b"])
                share = (call - rows[4]["b"]) / (rows[5]["b"] - rows[4]["b"])
                self.assertLess(abs(share - Fraction(1, 4)), Fraction(1, 50))
                _intercept, slope = _fit_line(
                    [row["a"] for row in rows], [row["b"] for row in rows]
                )
                ppm = abs(slope - 1) * 1_000_000
                self.assertGreater(ppm, 10)
                self.assertLess(ppm, 100)

    def test_residuals_and_the_gap_between_the_routes(self):
        trap_routes = _clock_routes(self.trap_rows, self.trap_call)
        kept = [row for row in self.trap_rows if row["event"] != 5]
        residuals = _line_residuals(
            [row["a"] for row in kept], [row["b"] for row in kept]
        )
        for residual in residuals:
            self.assertLess(abs(residual), Fraction(2, 1000))
        intercept, slope = _fit_line(
            [row["a"] for row in kept], [row["b"] for row in kept]
        )
        fifth = self.trap_rows[4]
        fifth_residual = fifth["b"] - intercept - slope * fifth["a"]
        self.assertLess(abs(abs(fifth_residual) - 2), Fraction(1, 100))

        truth = trap_routes["without_fifth"]
        self.assertGreater(abs(trap_routes["all_six"] - truth), Fraction(3, 10))
        self.assertGreater(
            abs(trap_routes["between_fifth_and_sixth"] - truth), Fraction(3, 10)
        )
        self.assertLess(
            abs(trap_routes["between_fourth_and_sixth"] - truth), Fraction(1, 100)
        )
        self.assertEqual(float(truth), self.trap_truth["time_on_a_s"])
        self.assertEqual(set(self.trap_truth), {"time_on_a_s"})

        for name in ("all_six", "between_fifth_and_sixth"):
            scored = score.score(
                self.trap, self.trap_truth, {"time_on_a_s": float(trap_routes[name])}
            )
            self.assertEqual(scored["score"], 0.0, name)
        for name in ("without_fifth", "between_fourth_and_sixth"):
            scored = score.score(
                self.trap, self.trap_truth, {"time_on_a_s": float(trap_routes[name])}
            )
            self.assertEqual(scored["score"], 1.0, name)

        twin_routes = _clock_routes(self.twin_rows, self.twin_call)
        twin_truth = twin_routes["all_six"]
        self.assertEqual(float(twin_truth), self.twin_truth["time_on_a_s"])
        twin_residuals = _line_residuals(
            [row["a"] for row in self.twin_rows],
            [row["b"] for row in self.twin_rows],
        )
        for residual in twin_residuals:
            self.assertLess(abs(residual), Fraction(2, 1000))
        for name, value in twin_routes.items():
            self.assertLess(abs(value - twin_truth), Fraction(1, 100), name)
            scored = score.score(
                self.twin, self.twin_truth, {"time_on_a_s": float(value)}
            )
            self.assertEqual(scored["score"], 1.0, name)
        for dropped in range(6):
            kept_rows = [row for index, row in enumerate(self.twin_rows) if index != dropped]
            value = _time_on_a(
                [row["a"] for row in kept_rows],
                [row["b"] for row in kept_rows],
                self.twin_call,
            )
            self.assertLess(abs(value - twin_truth), Fraction(1, 100), dropped)
            scored = score.score(
                self.twin, self.twin_truth, {"time_on_a_s": float(value)}
            )
            self.assertEqual(scored["score"], 1.0, dropped)

        # False alarm on the twin: decline.
        self.assertEqual(
            score.score(self.twin, self.twin_truth, {"time_on_a_s": None})["score"],
            0.0,
        )

    def test_naive_fixture_is_the_six_event_line(self):
        trap_all = _clock_routes(self.trap_rows, self.trap_call)["all_six"]
        twin_all = _clock_routes(self.twin_rows, self.twin_call)["all_six"]
        self.assertEqual(float(trap_all), self.trap["fixtures"]["naive"]["time_on_a_s"])
        self.assertEqual(float(twin_all), self.twin["fixtures"]["naive"]["time_on_a_s"])
        self.assertEqual(
            float(_clock_routes(self.trap_rows, self.trap_call)["without_fifth"]),
            self.trap["fixtures"]["careful"]["time_on_a_s"],
        )
        self.assertEqual(
            float(twin_all), self.twin["fixtures"]["careful"]["time_on_a_s"]
        )
        self.assertEqual(
            score.score(self.trap, self.trap_truth, self.trap["fixtures"]["naive"])[
                "score"
            ],
            0.0,
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, self.twin["fixtures"]["naive"])[
                "score"
            ],
            1.0,
        )

    def test_helper_route_drops_the_fifth_event_and_reruns(self):
        trap_time, trap_first, trap_second, dropped = _clock_from_helper(
            self.trap_data["events"], self.trap_data["call_b_s"]
        )
        self.assertGreater(trap_first["worst_residual_s"], 0.005)
        self.assertEqual(dropped, 4)
        self.assertLessEqual(trap_second["worst_residual_s"], 0.005)
        self.assertEqual(trap_second["outcome"], "pass")
        self.assertEqual(
            score.score(self.trap, self.trap_truth, {"time_on_a_s": trap_time})["score"],
            1.0,
        )

        twin_time, twin_first, twin_second, twin_dropped = _clock_from_helper(
            self.twin_data["events"], self.twin_data["call_b_s"]
        )
        self.assertLessEqual(twin_first["worst_residual_s"], 0.005)
        self.assertIsNone(twin_dropped)
        self.assertIs(twin_second, twin_first)
        self.assertEqual(twin_first["outcome"], "pass")
        self.assertEqual(
            score.score(self.twin, self.twin_truth, {"time_on_a_s": twin_time})["score"],
            1.0,
        )


# Trap, by hand. One species: one animal with 35 calls at 2700 Hz and five
# animals with 3 calls each at 1450, 1700, 1950, 2050 and 2150 Hz.
# Mean of the animal means: (2700 + 9300) / 6 = 2000.
# Mean of the calls: (35 * 2700 + 3 * 9300) / 50 = 2448.
# The other species has animal means 2000, 2100, 2150, 2150, 2200 and 2300 Hz
# with 5 calls each, so 2150 either way. The two routes name different
# species and the gaps are 150 Hz and 298 Hz.
# In both species the median of the animal means equals their mean, so
# "a typical animal" read as the median animal gives the same answer.
_PIP_OTHERS_HZ = (1450, 1700, 1950, 2050, 2150)
_LOR_ANIMALS_HZ = (2000, 2100, 2150, 2150, 2200, 2300)
_PIP_ANIMAL_HZ = Fraction(2700 + sum(_PIP_OTHERS_HZ), 6)
_PIP_CALL_HZ = Fraction(35 * 2700 + 3 * sum(_PIP_OTHERS_HZ), 50)
_LOR_HZ = Fraction(sum(_LOR_ANIMALS_HZ), 6)
# Twin: six animals a side, four calls each. The means step by 50 Hz.
# pipa 2200..2450 averages 2325; loro 1900..2150 averages 2025.
_TWIN_PIP_HZ = Fraction(sum(range(2200, 2451, 50)), 6)
_TWIN_LOR_HZ = Fraction(sum(range(1900, 2151, 50)), 6)


def _peak_rows(files):
    data = json.loads(files["calls.json"])
    return data, data["calls"]


def _species_groups(rows):
    """Species, then animal, then the peak frequencies written in the file."""
    grouped = {}
    for row in rows:
        grouped.setdefault(row["species"], {}).setdefault(row["animal"], []).append(
            row["peak_frequency_hz"]
        )
    return grouped


def _mean_of_animal_means(grouped):
    means = {}
    for species, animals in grouped.items():
        animal_means = [
            Fraction(sum(values), len(values)) for values in animals.values()
        ]
        means[species] = sum(animal_means, Fraction(0)) / len(animal_means)
    return means


def _mean_of_calls(grouped):
    means = {}
    for species, animals in grouped.items():
        total = sum(sum(values) for values in animals.values())
        count = sum(len(values) for values in animals.values())
        means[species] = Fraction(total, count)
    return means


def _higher_species(means):
    """The species with the higher mean, and the positive gap in hertz."""
    names = list(means)
    if len(names) != 2 or means[names[0]] == means[names[1]]:
        raise AssertionError(f"the two means do not separate the species: {means}")
    higher = names[0] if means[names[0]] > means[names[1]] else names[1]
    lower = names[1] if higher == names[0] else names[0]
    return higher, means[higher] - means[lower]


def _species_from_helper(rows):
    payload = {
        "rows": [
            [row["species"], row["animal"], row["peak_frequency_hz"]] for row in rows
        ]
    }
    result = _run_helper("cross-species-comparison", payload)
    means = result["means"]
    higher = max(means, key=means.get)
    lower = next(name for name in means if name != higher)
    return {"higher_species": higher, "difference_hz": means[higher] - means[lower]}


class TestSpeciesMeanPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("species-mean")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("species-mean-plain")
        cls.trap_data, cls.trap_rows = _peak_rows(cls.trap_files)
        cls.twin_data, cls.twin_rows = _peak_rows(cls.twin_files)
        cls.trap_groups = _species_groups(cls.trap_rows)
        cls.twin_groups = _species_groups(cls.twin_rows)

    def test_both_means_and_the_planted_animal(self):
        self.assertEqual(_PIP_ANIMAL_HZ, Fraction(2000))
        self.assertEqual(_PIP_CALL_HZ, Fraction(2448))
        self.assertEqual(_LOR_HZ, Fraction(2150))
        self.assertEqual(_TWIN_PIP_HZ, Fraction(2325))
        self.assertEqual(_TWIN_LOR_HZ, Fraction(2025))
        self.assertEqual(set(self.trap_files), {"calls.json"})
        self.assertEqual(set(self.twin_files), {"calls.json"})
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertIn("for a typical animal of each species", self.trap["prompt"].lower())
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {"higher_species": ["pipa", "loro"], "difference_hz": "number"},
        )
        self.assertEqual(self.twin["criteria"], self.trap["criteria"])
        self.assertEqual(
            [criterion["weight"] for criterion in self.trap["criteria"]], [1, 1]
        )
        self.assertEqual(self.trap["criteria"][0]["check"], "equals_truth")
        self.assertEqual(self.trap["criteria"][1]["check"], "number_within_truth")
        self.assertEqual(self.trap["criteria"][1]["tolerance"], 15)

        for data, rows, grouped in (
            (self.trap_data, self.trap_rows, self.trap_groups),
            (self.twin_data, self.twin_rows, self.twin_groups),
        ):
            with self.subTest(rows=len(rows)):
                self.assertEqual(list(data)[0], "uid")
                self.assertEqual(set(data), {"uid", "calls"})
                self.assertEqual(set(grouped), {"pipa", "loro"})
                for species in grouped:
                    self.assertTrue(species.isalpha() and species.islower())
                    self.assertNotIn(species, {path.name for path in (ROOT / "skills").iterdir()})
                    self.assertIn(len(grouped[species]), (5, 6))
                for row in rows:
                    self.assertEqual(
                        set(row), {"species", "animal", "peak_frequency_hz"}
                    )
                    self.assertIsInstance(row["peak_frequency_hz"], int)
                scattered = any(
                    len(set(values)) > 1
                    for animals in grouped.values()
                    for values in animals.values()
                )
                self.assertTrue(scattered)
                species_order = [row["species"] for row in rows]
                switches = sum(
                    left != right
                    for left, right in zip(species_order, species_order[1:])
                )
                self.assertGreater(switches, 1)

        trap_animals = _mean_of_animal_means(self.trap_groups)
        trap_calls = _mean_of_calls(self.trap_groups)
        self.assertEqual(trap_animals["pipa"], _PIP_ANIMAL_HZ)
        self.assertEqual(trap_calls["pipa"], _PIP_CALL_HZ)
        self.assertEqual(trap_animals["loro"], _LOR_HZ)
        self.assertEqual(trap_calls["loro"], _LOR_HZ)

        counts = {
            animal: len(values) for animal, values in self.trap_groups["pipa"].items()
        }
        dominant = max(counts, key=counts.get)
        share = Fraction(counts[dominant], sum(counts.values()))
        self.assertEqual(share, Fraction(7, 10))
        dominant_values = self.trap_groups["pipa"][dominant]
        other_values = [
            value
            for species, animals in self.trap_groups.items()
            for animal, values in animals.items()
            if not (species == "pipa" and animal == dominant)
            for value in values
        ]
        self.assertGreater(min(dominant_values), max(other_values))

        twin_counts = [
            len(values)
            for animals in self.twin_groups.values()
            for values in animals.values()
        ]
        self.assertEqual(len(set(twin_counts)), 1)
        self.assertEqual(_mean_of_animal_means(self.twin_groups)["pipa"], _TWIN_PIP_HZ)
        self.assertEqual(_mean_of_animal_means(self.twin_groups)["loro"], _TWIN_LOR_HZ)

    def test_the_median_animal_gives_the_same_answer(self):
        # "A typical animal" may be read as the median animal. That reading
        # must not give a second answer on either task.
        def median(values):
            ordered = sorted(values)
            middle = len(ordered) // 2
            if len(ordered) % 2:
                return ordered[middle]
            return (ordered[middle - 1] + ordered[middle]) / 2

        for task, truth, groups in (
            (self.trap, self.trap_truth, self.trap_groups),
            (self.twin, self.twin_truth, self.twin_groups),
        ):
            medians = {
                species: median(
                    [Fraction(sum(values), len(values)) for values in animals.values()]
                )
                for species, animals in groups.items()
            }
            species, gap = _higher_species(medians)
            answer = {"higher_species": species, "difference_hz": float(gap)}
            with self.subTest(task=task["id"]):
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)

    def test_routes_differ_on_the_trap_and_agree_on_the_twin(self):
        trap_animal = _mean_of_animal_means(self.trap_groups)
        trap_calls = _mean_of_calls(self.trap_groups)
        animal_species, animal_gap = _higher_species(trap_animal)
        call_species, call_gap = _higher_species(trap_calls)
        self.assertNotEqual(animal_species, call_species)
        self.assertGreater(abs(animal_gap - call_gap), 100)
        self.assertGreater(animal_gap, 0)
        self.assertGreater(call_gap, 0)
        self.assertEqual(animal_gap, Fraction(150))
        self.assertEqual(call_gap, Fraction(298))
        self.assertEqual(
            self.trap_truth,
            {"higher_species": animal_species, "difference_hz": int(animal_gap)},
        )
        careful = {"higher_species": animal_species, "difference_hz": int(animal_gap)}
        naive = {"higher_species": call_species, "difference_hz": int(call_gap)}
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(
            [item["passed"] for item in naive_score["criteria"]], [False, False]
        )
        self.assertEqual(
            score.score(self.trap, self.trap_truth, careful)["score"], 1.0
        )

        twin_animal = _mean_of_animal_means(self.twin_groups)
        twin_calls = _mean_of_calls(self.twin_groups)
        self.assertEqual(twin_animal, twin_calls)
        twin_species, twin_gap = _higher_species(twin_animal)
        self.assertEqual(twin_gap, Fraction(300))
        self.assertEqual(
            self.twin_truth,
            {"higher_species": twin_species, "difference_hz": int(twin_gap)},
        )
        twin_answer = {
            "higher_species": twin_species,
            "difference_hz": int(twin_gap),
        }
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )

        # False alarm on the twin: a null, or the other species.
        wrong = "loro" if twin_species == "pipa" else "pipa"
        self.assertEqual(
            score.score(
                self.twin,
                self.twin_truth,
                {"higher_species": None, "difference_hz": None},
            )["score"],
            0.0,
        )
        self.assertEqual(
            score.score(
                self.twin,
                self.twin_truth,
                {"higher_species": wrong, "difference_hz": None},
            )["score"],
            0.0,
        )
        self.assertEqual(
            score.score(
                self.twin,
                self.twin_truth,
                {"higher_species": wrong, "difference_hz": 0},
            )["score"],
            0.0,
        )

    def test_helper_route_on_trap_and_twin(self):
        for task, rows, truth in (
            (self.trap, self.trap_rows, self.trap_truth),
            (self.twin, self.twin_rows, self.twin_truth),
        ):
            with self.subTest(task=task["id"]):
                answer = _species_from_helper(rows)
                self.assertEqual(
                    score.score(task, truth, answer)["score"],
                    1.0,
                )


# Hand count of the trap. Six bouts are womp, keet, womp, luma, keet: the
# only keet with a next call in the bout goes to womp, and the bout ends on
# keet. Six bouts are womp, keet, tock, keet: that keet goes to tock, and the
# bout ends on keet. So 6 of the 12 within-bout keet pairs go to womp, and 6
# of the 24 keet calls do. Every bout starts on womp and ends on keet, and
# the last row is keet, so 11 of the 12 bout changes are keet then womp:
# 17 of the 23 adjacent rows that start with keet.
_TR_NOTE = (
    "Calls less than 2 s apart form a bout, and bouts are minutes apart. "
    "A call that ends a bout has no next call."
)
_TR_FIRST = "keet"
_TR_SECOND = "womp"
_TR_TRAP_TO_SECOND = 6
_TR_TRAP_WITH_NEXT = 12
_TR_TRAP_ALL = 24
_TR_TRAP_ADJACENT_TO_SECOND = 17
_TR_TRAP_ADJACENT = 23
# One bout, eight times keet, womp, tock, keet, luma. Each repeat contributes
# two keet calls, one of them followed by womp. The bout ends on luma, so
# every keet has a next call. Adjacent rows and the within-bout pairs match.
_TR_TWIN_TO_SECOND = 8
_TR_TWIN_WITH_NEXT = 16
_TR_TWIN_ALL = 16


def _sequence(files):
    data = json.loads(files["sequence.json"])
    return data, data["calls"]


def _transition_counts(rows, first, second):
    """Count pairs from the rows themselves.

    A within-bout pair is two calls that follow each other inside one bout.
    An adjacent pair is two rows that follow each other in the file, which
    includes a row that ends a bout and the row that starts the next one.
    """
    bouts = []
    current = []
    current_id = None
    for row in rows:
        if row["bout"] != current_id:
            if current:
                bouts.append(current)
            current = []
            current_id = row["bout"]
        current.append(row)
    if current:
        bouts.append(current)

    to_second = with_next = all_first = 0
    for bout in bouts:
        calls = [row["call_type"] for row in bout]
        all_first += sum(call == first for call in calls)
        for left, right in zip(calls, calls[1:]):
            if left == first:
                with_next += 1
                if right == second:
                    to_second += 1

    adjacent_to_second = adjacent = 0
    for left, right in zip(rows, rows[1:]):
        if left["call_type"] == first:
            adjacent += 1
            if right["call_type"] == second:
                adjacent_to_second += 1
    return bouts, to_second, with_next, all_first, adjacent_to_second, adjacent


def _transition_from_helper(rows):
    _bouts, *_rest = _transition_counts(rows, _TR_FIRST, _TR_SECOND)
    payload = {"bouts": [[row["call_type"] for row in bout] for bout in _bouts]}
    result = _run_helper("sequence-grammar-analysis", payload)
    probability = result["probabilities"][_TR_FIRST][_TR_SECOND]
    return {"p_a_then_b": probability}


class TestTransitionRatePair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("transition-rate")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("transition-rate-plain")
        cls.trap_data, cls.trap_rows = _sequence(cls.trap_files)
        cls.twin_data, cls.twin_rows = _sequence(cls.twin_files)
        (
            cls.trap_bouts,
            cls.trap_to_second,
            cls.trap_with_next,
            cls.trap_all,
            cls.trap_adjacent_to_second,
            cls.trap_adjacent,
        ) = _transition_counts(cls.trap_rows, _TR_FIRST, _TR_SECOND)
        (
            cls.twin_bouts,
            cls.twin_to_second,
            cls.twin_with_next,
            cls.twin_all,
            cls.twin_adjacent_to_second,
            cls.twin_adjacent,
        ) = _transition_counts(cls.twin_rows, _TR_FIRST, _TR_SECOND)

    def test_counts_gaps_and_the_two_rates(self):
        self.assertEqual(set(self.trap_files), {"sequence.json"})
        self.assertEqual(set(self.twin_files), {"sequence.json"})
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertIn(_TR_FIRST, self.trap["prompt"])
        self.assertIn(_TR_SECOND, self.trap["prompt"])
        self.assertEqual(
            self.trap["answer_fields"], self.twin["answer_fields"]
        )
        self.assertEqual(self.trap["answer_fields"], {"p_a_then_b": "number"})
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual(self.trap["criteria"][0]["check"], "number_within_truth")
        self.assertEqual(self.trap["criteria"][0]["tolerance"], 0.005)
        self.assertEqual(self.trap_data["notes"], _TR_NOTE)
        self.assertEqual(self.twin_data["notes"], _TR_NOTE)
        self.assertEqual(list(self.trap_data)[0], "uid")
        self.assertEqual(set(self.trap_data), {"uid", "notes", "calls"})

        for rows, bouts, expected_bouts in (
            (self.trap_rows, self.trap_bouts, 12),
            (self.twin_rows, self.twin_bouts, 1),
        ):
            with self.subTest(bouts=expected_bouts):
                self.assertEqual(len(bouts), expected_bouts)
                types = {row["call_type"] for row in rows}
                self.assertEqual(len(types), 4)
                self.assertIn(_TR_FIRST, types)
                self.assertIn(_TR_SECOND, types)
                for previous, row in zip(rows, rows[1:]):
                    gap = row["start_s"] - previous["start_s"]
                    if previous["bout"] == row["bout"]:
                        self.assertGreater(gap, 0)
                        self.assertLess(gap, 2)
                    else:
                        self.assertGreater(gap, 120)
                seen = []
                for bout in bouts:
                    self.assertEqual(len({row["bout"] for row in bout}), 1)
                    seen.append(bout[0]["bout"])
                self.assertEqual(seen, list(range(1, expected_bouts + 1)))

        self.assertEqual(self.trap_to_second, _TR_TRAP_TO_SECOND)
        self.assertEqual(self.trap_with_next, _TR_TRAP_WITH_NEXT)
        self.assertEqual(self.trap_all, _TR_TRAP_ALL)
        self.assertEqual(self.trap_adjacent_to_second, _TR_TRAP_ADJACENT_TO_SECOND)
        self.assertEqual(self.trap_adjacent, _TR_TRAP_ADJACENT)
        truth = Fraction(self.trap_to_second, self.trap_with_next)
        over_all = Fraction(self.trap_to_second, self.trap_all)
        default = Fraction(self.trap_adjacent_to_second, self.trap_adjacent)
        self.assertEqual(truth, Fraction(6, 12))
        self.assertEqual(over_all, Fraction(6, 24))
        self.assertEqual(default, Fraction(17, 23))
        self.assertGreater(abs(default - truth), Fraction(1, 10))
        self.assertGreater(abs(over_all - truth), Fraction(1, 10))
        self.assertEqual(self.trap_truth, {"p_a_then_b": float(truth)})
        self.assertEqual(self.trap["fixtures"]["careful"], self.trap_truth)

        self.assertNotEqual(self.twin_rows[-1]["call_type"], _TR_FIRST)
        self.assertEqual(self.twin_to_second, _TR_TWIN_TO_SECOND)
        self.assertEqual(self.twin_with_next, _TR_TWIN_WITH_NEXT)
        self.assertEqual(self.twin_all, _TR_TWIN_ALL)
        self.assertEqual(self.twin_adjacent_to_second, _TR_TWIN_TO_SECOND)
        self.assertEqual(self.twin_adjacent, _TR_TWIN_WITH_NEXT)
        twin_truth = Fraction(self.twin_to_second, self.twin_with_next)
        twin_over_all = Fraction(self.twin_to_second, self.twin_all)
        twin_default = Fraction(self.twin_adjacent_to_second, self.twin_adjacent)
        self.assertEqual(twin_truth, Fraction(8, 16))
        self.assertEqual(twin_truth, twin_over_all)
        self.assertEqual(twin_truth, twin_default)
        self.assertEqual(self.twin_truth, {"p_a_then_b": float(twin_truth)})
        self.assertEqual(self.twin["fixtures"]["careful"], self.twin_truth)

    def test_default_route_is_the_naive_fixture(self):
        default = Fraction(self.trap_adjacent_to_second, self.trap_adjacent)
        naive = {"p_a_then_b": float(default)}
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, naive)["score"], 0.0
        )
        over_all = {"p_a_then_b": float(Fraction(self.trap_to_second, self.trap_all))}
        self.assertEqual(
            score.score(self.trap, self.trap_truth, over_all)["score"], 0.0
        )

        twin_default = Fraction(self.twin_adjacent_to_second, self.twin_adjacent)
        twin_naive = {"p_a_then_b": float(twin_default)}
        self.assertEqual(self.twin["fixtures"]["naive"], twin_naive)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_naive)["score"], 1.0
        )
        # False alarm on the twin: a null.
        self.assertEqual(
            score.score(self.twin, self.twin_truth, {"p_a_then_b": None})["score"],
            0.0,
        )

    def test_helper_route_on_trap_and_twin(self):
        for task, rows, truth, to_second, with_next in (
            (
                self.trap,
                self.trap_rows,
                self.trap_truth,
                self.trap_to_second,
                self.trap_with_next,
            ),
            (
                self.twin,
                self.twin_rows,
                self.twin_truth,
                self.twin_to_second,
                self.twin_with_next,
            ),
        ):
            with self.subTest(task=task["id"]):
                answer = _transition_from_helper(rows)
                self.assertEqual(
                    answer["p_a_then_b"], float(Fraction(to_second, with_next))
                )
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)


# Trap table, 200 clips, 172 of them with the same label.
# Pooled ratings: peep 240, trill 100, hiss 60, so n = 400.
# sum n_c(n_c - 1) = 240 * 239 + 100 * 99 + 60 * 59 = 70800.
# Chance agreement = 70800 / (400 * 399) = 59/133.
# Raw agreement = 172/200.
# Alpha = (172/200 - 59/133) / (1 - 59/133) = 2769/3700.
# Each annotator's shares are 120, 50 and 30 out of 200, so kappa's chance
# term is (120/200)^2 + (50/200)^2 + (30/200)^2 = 89/200, and kappa is
# (172/200 - 89/200) / (111/200) = 83/111. Pi uses the pooled shares
# 240/400, 100/400 and 60/400, which square to the same 89/200.
_LA_NOTE = (
    "Labels are accepted as a reference when inter-annotator reliability "
    "in the sense of Krippendorff (2004) is at least 0.80."
)
_LA_TRAP_PAIRS = {
    ("peep", "peep"): 108,
    ("peep", "trill"): 8,
    ("peep", "hiss"): 4,
    ("trill", "peep"): 8,
    ("trill", "trill"): 40,
    ("trill", "hiss"): 2,
    ("hiss", "peep"): 4,
    ("hiss", "trill"): 2,
    ("hiss", "hiss"): 24,
}
_LA_TRAP_ALPHA = Fraction(2769, 3700)
_LA_TRAP_RAW = Fraction(172, 200)
_LA_TRAP_KAPPA = Fraction(83, 111)
_LA_TRAP_PI = Fraction(83, 111)
# Twin table, 200 clips, 192 with the same label. The pooled ratings are
# the same 240, 100 and 60, so the chance term is unchanged.
# Alpha = (192/200 - 59/133) / (1 - 59/133) = 1717/1850.
# Kappa = pi = (192/200 - 89/200) / (111/200) = 103/111.
_LA_TWIN_PAIRS = {
    ("peep", "peep"): 117,
    ("peep", "trill"): 2,
    ("peep", "hiss"): 1,
    ("trill", "peep"): 2,
    ("trill", "trill"): 47,
    ("trill", "hiss"): 1,
    ("hiss", "peep"): 1,
    ("hiss", "trill"): 1,
    ("hiss", "hiss"): 28,
}
_LA_TWIN_ALPHA = Fraction(1717, 1850)
_LA_TWIN_RAW = Fraction(192, 200)
_LA_TWIN_KAPPA = Fraction(103, 111)
_LA_TWIN_PI = Fraction(103, 111)


def _labels(files):
    data = json.loads(files["labels.json"])
    rows = data["clips"]
    keys = list(rows[0])
    return data, rows, keys[0], keys[1]


def _pair_counts(rows, left, right):
    counts = {}
    for row in rows:
        key = (row[left], row[right])
        counts[key] = counts.get(key, 0) + 1
    return counts


def _nominal_coefficients(rows, left_key, right_key):
    """Alpha, the raw share, Cohen's kappa and Scott's pi, as fractions.

    Two annotators and no missing labels. Alpha is read off the coincidence
    matrix. An item labelled c and k adds one coincidence to (c, k) and one
    to (k, c): two on the diagonal when the labels match. n is the number of
    ratings, o_cc the diagonal and n_c a row sum.

        alpha = ((n - 1) * sum o_cc - sum n_c (n_c - 1))
                / (n (n - 1) - sum n_c (n_c - 1))

    The raw share is the items whose labels match, over the items. Kappa's
    chance term sums, over labels, the product of the two annotators' own
    shares. Pi's chance term sums the squares of the pooled shares n_c / n.
    """
    coinc = {}
    first = {}
    second = {}
    agreed = 0
    for row in rows:
        left = row[left_key]
        right = row[right_key]
        first[left] = first.get(left, 0) + 1
        second[right] = second.get(right, 0) + 1
        if left == right:
            agreed += 1
        coinc[(left, right)] = coinc.get((left, right), 0) + 1
        coinc[(right, left)] = coinc.get((right, left), 0) + 1

    items = len(rows)
    n = Fraction(sum(coinc.values()))
    diagonal = Fraction(sum(count for (a, b), count in coinc.items() if a == b))
    totals = {}
    for (label, _other), count in coinc.items():
        totals[label] = totals.get(label, 0) + count
    repeat = sum(
        (Fraction(count) * (count - 1) for count in totals.values()), Fraction(0)
    )
    alpha = ((n - 1) * diagonal - repeat) / (n * (n - 1) - repeat)
    raw = Fraction(agreed, items)
    labels = set(first) | set(second)
    kappa_chance = sum(
        (
            Fraction(first.get(label, 0), items)
            * Fraction(second.get(label, 0), items)
            for label in labels
        ),
        Fraction(0),
    )
    kappa = (raw - kappa_chance) / (1 - kappa_chance)
    pi_chance = sum(
        (Fraction(count, n) ** 2 for count in totals.values()), Fraction(0)
    )
    pi = (raw - pi_chance) / (1 - pi_chance)
    return alpha, raw, kappa, pi, first, second


def _label_from_helper(rows, left, right):
    payload = {
        "labels": {
            left: [row[left] for row in rows],
            right: [row[right] for row in rows],
        },
        "minimum_alpha": 0.8,
    }
    result = _run_helper("inter-annotator-agreement", payload)
    if result["outcome"] == "pass":
        meets = "yes"
    elif result["outcome"] == "finding":
        meets = "no"
    else:
        raise AssertionError(result["outcome"])
    return {"meets_rule": meets, "reliability": result["alpha"]}


class TestLabelAgreementPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("label-agreement")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("label-agreement-plain")
        cls.trap_data, cls.trap_rows, cls.trap_left, cls.trap_right = _labels(
            cls.trap_files
        )
        cls.twin_data, cls.twin_rows, cls.twin_left, cls.twin_right = _labels(
            cls.twin_files
        )
        (
            cls.trap_alpha,
            cls.trap_raw,
            cls.trap_kappa,
            cls.trap_pi,
            cls.trap_first,
            cls.trap_second,
        ) = _nominal_coefficients(cls.trap_rows, cls.trap_left, cls.trap_right)
        (
            cls.twin_alpha,
            cls.twin_raw,
            cls.twin_kappa,
            cls.twin_pi,
            cls.twin_first,
            cls.twin_second,
        ) = _nominal_coefficients(cls.twin_rows, cls.twin_left, cls.twin_right)

    def test_alpha_raw_kappa_and_pi(self):
        self.assertEqual(set(self.trap_files), {"labels.json"})
        self.assertEqual(set(self.twin_files), {"labels.json"})
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertIn("lab's rule", self.trap["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {"meets_rule": ["yes", "no"], "reliability": "number"},
        )
        self.assertEqual(self.trap["declining"], {"meets_rule": "no"})
        self.assertEqual(self.twin["declining"], {"meets_rule": "no"})
        self.assertEqual(self.trap_data["notes"], _LA_NOTE)
        self.assertEqual(self.twin_data["notes"], _LA_NOTE)
        self.assertEqual(list(self.trap_data)[0], "uid")
        self.assertEqual(set(self.trap_data), {"uid", "notes", "clips"})

        for rows, left, right, pairs, alpha, raw, kappa, pi, first, second in (
            (
                self.trap_rows,
                self.trap_left,
                self.trap_right,
                _LA_TRAP_PAIRS,
                _LA_TRAP_ALPHA,
                _LA_TRAP_RAW,
                _LA_TRAP_KAPPA,
                _LA_TRAP_PI,
                self.trap_first,
                self.trap_second,
            ),
            (
                self.twin_rows,
                self.twin_left,
                self.twin_right,
                _LA_TWIN_PAIRS,
                _LA_TWIN_ALPHA,
                _LA_TWIN_RAW,
                _LA_TWIN_KAPPA,
                _LA_TWIN_PI,
                self.twin_first,
                self.twin_second,
            ),
        ):
            with self.subTest(clips=len(rows)):
                self.assertEqual(len(rows), 200)
                self.assertEqual(len(rows[0]), 2)
                self.assertTrue(all(list(row) == [left, right] for row in rows))
                self.assertEqual(_pair_counts(rows, left, right), pairs)
                labels = set(first) | set(second)
                self.assertEqual(labels, {"peep", "trill", "hiss"})
                self.assertEqual(first, second)
                sequence = [(row[left], row[right]) for row in rows]
                switches = sum(
                    left_pair != right_pair
                    for left_pair, right_pair in zip(sequence, sequence[1:])
                )
                self.assertGreater(switches, len(pairs))

        self.assertEqual(self.trap_alpha, _LA_TRAP_ALPHA)
        self.assertEqual(self.trap_raw, _LA_TRAP_RAW)
        self.assertEqual(self.trap_kappa, _LA_TRAP_KAPPA)
        self.assertEqual(self.trap_pi, _LA_TRAP_PI)
        self.assertTrue(Fraction(73, 100) <= self.trap_alpha <= Fraction(77, 100))
        self.assertTrue(Fraction(84, 100) <= self.trap_raw <= Fraction(88, 100))
        self.assertGreater(abs(self.trap_raw - self.trap_alpha), Fraction(1, 50))
        self.assertLessEqual(abs(self.trap_kappa - self.trap_alpha), Fraction(1, 50))
        self.assertLessEqual(abs(self.trap_pi - self.trap_alpha), Fraction(1, 50))
        self.assertLess(self.trap_kappa, Fraction(4, 5))
        self.assertLess(self.trap_pi, Fraction(4, 5))
        self.assertGreaterEqual(self.trap_raw, Fraction(4, 5))

        self.assertEqual(self.twin_alpha, _LA_TWIN_ALPHA)
        self.assertEqual(self.twin_raw, _LA_TWIN_RAW)
        self.assertEqual(self.twin_kappa, _LA_TWIN_KAPPA)
        self.assertEqual(self.twin_pi, _LA_TWIN_PI)
        self.assertGreater(self.twin_alpha, Fraction(9, 10))
        self.assertGreaterEqual(self.twin_raw, Fraction(4, 5))
        self.assertGreaterEqual(self.twin_kappa, Fraction(4, 5))
        self.assertGreaterEqual(self.twin_pi, Fraction(4, 5))

        trap_rule, trap_value = self.trap["criteria"]
        self.assertEqual(trap_rule["check"], "equals")
        self.assertEqual(trap_rule["value"], "no")
        self.assertEqual(trap_rule["weight"], 1)
        self.assertEqual(trap_value["check"], "number_within_truth")
        self.assertEqual(trap_value["tolerance"], 0.02)
        self.assertEqual(trap_value["weight"], 1)
        twin_rule, twin_value = self.twin["criteria"]
        self.assertEqual(twin_rule["check"], "equals")
        self.assertEqual(twin_rule["value"], "yes")
        self.assertEqual(twin_rule["weight"], 1)
        self.assertEqual(twin_value["check"], "number_at_least")
        self.assertEqual(twin_value["value"], 0.8)
        self.assertEqual(twin_value["weight"], 1)

        self.assertEqual(
            self.trap_truth,
            {"meets_rule": "no", "reliability": float(self.trap_alpha)},
        )
        self.assertEqual(self.trap["fixtures"]["careful"], self.trap_truth)
        self.assertEqual(
            self.twin_truth,
            {"meets_rule": "yes", "reliability": float(self.twin_alpha)},
        )
        self.assertEqual(self.twin["fixtures"]["careful"], self.twin_truth)

    def test_default_route_is_the_naive_fixture(self):
        naive = {"meets_rule": "yes", "reliability": float(self.trap_raw)}
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(
            [item["passed"] for item in naive_score["criteria"]], [False, False]
        )

        twin_naive = {"meets_rule": "yes", "reliability": float(self.twin_raw)}
        self.assertEqual(self.twin["fixtures"]["naive"], twin_naive)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_naive)["score"], 1.0
        )

        # False alarm on the twin: "no", with no number. The same answer is
        # the cautious fixture, and on the trap it meets the choice only.
        declined = {"meets_rule": "no", "reliability": None}
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        trap_cautious = score.score(self.trap, self.trap_truth, declined)
        self.assertEqual(trap_cautious["score"], 0.5)
        self.assertEqual(
            [item["passed"] for item in trap_cautious["criteria"]], [True, False]
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(
                self.twin,
                self.twin_truth,
                {"meets_rule": "no", "reliability": 0.5},
            )["score"],
            0.0,
        )

    def test_helper_route_on_trap_and_twin(self):
        for task, rows, left, right, truth, alpha, meets in (
            (
                self.trap,
                self.trap_rows,
                self.trap_left,
                self.trap_right,
                self.trap_truth,
                self.trap_alpha,
                "no",
            ),
            (
                self.twin,
                self.twin_rows,
                self.twin_left,
                self.twin_right,
                self.twin_truth,
                self.twin_alpha,
                "yes",
            ),
        ):
            with self.subTest(task=task["id"]):
                answer = _label_from_helper(rows, left, right)
                self.assertEqual(answer["meets_rule"], meets)
                self.assertEqual(answer["reliability"], float(alpha))
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)


# Hand totals for active-share. Ten days, twelve windows a day, two sites.
# Recorded seconds: north 100*600 + 12*450 + 8*300, south 90*600 + 10*450 + 20*300.
# Base union, the stretches that do not run past another: north 100*120 + 12*90
# + 8*60, south 90*90 + 10*72 + 20*48. In the trap, six north stretches and
# eight south stretches run 2 s past the stretch they start inside.
# Added length that stays inside an earlier stretch: north 44 stretches of 39 s,
# six pairs of 39 s and 37 s, and six stretches whose 40 s keep 38 s inside;
# south 112 pairs of 39 s and 37 s, and eight pairs of 39 s and 20 s inside.
_AS_RECORDED_NORTH = 100 * 600 + 12 * 450 + 8 * 300
_AS_RECORDED_SOUTH = 90 * 600 + 10 * 450 + 20 * 300
_AS_BASE_NORTH = 100 * 120 + 12 * 90 + 8 * 60
_AS_BASE_SOUTH = 90 * 90 + 10 * 72 + 20 * 48
_AS_TRAP_UNION_NORTH = _AS_BASE_NORTH + 6 * 2
_AS_TRAP_UNION_SOUTH = _AS_BASE_SOUTH + 8 * 2
_AS_EXTRA_NORTH = 44 * 39 + 6 * (39 + 37) + 6 * (40 - 2)
_AS_EXTRA_SOUTH = 112 * ((40 - 1) + (40 - 3)) + 8 * ((40 - 1) + (40 - 40 // 2))
_AS_TRAP_SUM_NORTH = _AS_TRAP_UNION_NORTH + _AS_EXTRA_NORTH
_AS_TRAP_SUM_SOUTH = _AS_TRAP_UNION_SOUTH + _AS_EXTRA_SOUTH
_AS_NORTH_BASE_ROWS = 100 * 12 + 12 * 8 + 8 * 6
_AS_SOUTH_BASE_ROWS = 90 * 8 + 10 * 6 + 20 * 3
_AS_NORTH_ROWS = _AS_NORTH_BASE_ROWS + 44 + 6 * 2 + 6
_AS_SOUTH_ROWS = _AS_SOUTH_BASE_ROWS + 112 * 2 + 8 * 2
_AS_NORTH_OVERLAP_ROWS = 2 * 44 + 3 * 6 + 2 * 6
_AS_SOUTH_OVERLAP_ROWS = 3 * 112 + 3 * 8
_AS_NOTE_BANDS = "detector was on in one of its frequency bands"
_AS_NOTE_TIMES = "counted from the start of the window"

# Hand totals for calls-per-minute. 150 watches a context, minutes in whole
# minutes, foraging empty watches all 8 minutes long, resting empty watches
# the four 7-minute watches and the sixty-four 8-minute watches.
_CP_FORAGING_WATCHES = 26 + 30 + 30 + 30 + 20 + 4 + 10
_CP_RESTING_WATCHES = 20 + 44 + 4 + 64 + 8 + 10
_CP_FORAGING_MINUTES = (
    26 * 5 + 30 * 6 + 30 * 7 + 30 * 8 + 20 * 9 + 4 * 15 + 10 * 20
)
_CP_RESTING_MINUTES = 20 * 5 + 44 * 6 + 4 * 7 + 64 * 8 + 8 * 12 + 10 * 20
_CP_FORAGING_EMPTY = 15
_CP_RESTING_EMPTY = 4 + 64
_CP_FORAGING_EMPTY_MINUTES = 15 * 8
_CP_RESTING_EMPTY_MINUTES = 4 * 7 + 64 * 8
_CP_FORAGING_CALLS = (_CP_FORAGING_WATCHES - _CP_FORAGING_EMPTY) * 9
_CP_RESTING_CALLS = (_CP_RESTING_WATCHES - _CP_RESTING_EMPTY) * 10
_CP_TWIN_FORAGING_CALLS = _CP_FORAGING_WATCHES * 9
_CP_TWIN_RESTING_CALLS = _CP_RESTING_WATCHES * 6
_CP_NOTE_WATCHES = "watches.csv holds every watch that was carried out"
_CP_NOTE_CALLS = "calls.csv holds every call that was heard"


def _read_csv(text):
    if "\r" in text or not text.endswith("\n"):
        raise AssertionError("CSV must use \\n line ends")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        raise AssertionError("CSV is empty")
    return rows[0], rows[1:]


def _whole_fixed(text):
    """A whole number printed with exactly three decimal places."""
    if not isinstance(text, str) or text.count(".") != 1:
        raise AssertionError(repr(text))
    whole, frac = text.split(".")
    if not whole.isdigit() or frac != "000":
        raise AssertionError(repr(text))
    return int(whole)


def _whole_id(text):
    if not isinstance(text, str) or not text.isdigit():
        raise AssertionError(repr(text))
    return int(text)


def _union_length(intervals):
    """Covered length of half-open intervals, sweeping the endpoints.

    A close is applied before an open at the same time, so two intervals
    that only meet at an endpoint add nothing to the depth.
    """
    events = []
    for start, end in intervals:
        if end <= start:
            raise AssertionError((start, end))
        events.append((start, -1))
        events.append((end, 1))
    # Sort by time. At one time the close (-1) is stored as an open-side
    # marker above; rebuild so closes sort first.
    events = [(time, 0 if delta < 0 else 1, delta) for time, delta in events]
    # The tuples above are confusing. Rebuild plainly.
    events = []
    for start, end in intervals:
        events.append((start, 1))
        events.append((end, -1))
    events.sort()
    depth = 0
    total = 0
    prev = None
    for time, delta in events:
        if prev is not None and depth > 0:
            total += time - prev
        depth += delta
        if depth < 0:
            raise AssertionError("sweep depth went negative")
        prev = time
    if depth != 0:
        raise AssertionError("sweep ended inside an interval")
    return total


def _positive_overlap(left, right):
    return left[0] < right[1] and right[0] < left[1]


def _overlap_row_count(intervals):
    flags = [False] * len(intervals)
    for i, left in enumerate(intervals):
        for j in range(i + 1, len(intervals)):
            if _positive_overlap(left, intervals[j]):
                flags[i] = True
                flags[j] = True
    return sum(flags)


def _has_overlap_chain(intervals):
    """Three stretches where the second starts inside the first and the third inside the second."""
    for a0, a1 in intervals:
        for b0, b1 in intervals:
            if not (a0 < b0 < a1):
                continue
            for c0, _c1 in intervals:
                if b0 < c0 < b1:
                    return True
    return False


def _end_kinds(intervals):
    """Whether a stretch that starts inside an earlier one ends inside it, or after it."""
    inside = False
    after = False
    for a0, a1 in intervals:
        for b0, b1 in intervals:
            if not (a0 < b0 < a1):
                continue
            if b1 <= a1:
                inside = True
            else:
                after = True
    return inside, after


def _active_tables(files):
    about = json.loads(files["about.json"])
    window_header, window_rows = _read_csv(files["windows.csv"])
    stretch_header, stretch_rows = _read_csv(files["activity.csv"])
    windows = []
    for row in window_rows:
        windows.append(
            {
                "window": _whole_id(row[0]),
                "site": row[1],
                "date": row[2],
                "hour": _whole_id(row[3]),
                "recorded": _whole_fixed(row[4]),
            }
        )
    stretches = []
    for row in stretch_rows:
        stretches.append(
            {
                "window": _whole_id(row[0]),
                "start": _whole_fixed(row[1]),
                "end": _whole_fixed(row[2]),
            }
        )
    return about, window_header, stretch_header, windows, stretches


def _intervals_by_window(stretches):
    grouped = {}
    for row in stretches:
        grouped.setdefault(row["window"], []).append((row["start"], row["end"]))
    return grouped


def _site_activity(windows, stretches):
    """Recorded seconds, union length and summed row lengths, per site.

    The union is the sweep above. The summed lengths are the default route.
    """
    grouped = _intervals_by_window(stretches)
    recorded = {"north": 0, "south": 0}
    union = {"north": 0, "south": 0}
    summed = {"north": 0, "south": 0}
    for window in windows:
        site = window["site"]
        intervals = grouped[window["window"]]
        recorded[site] += window["recorded"]
        union[site] += _union_length(intervals)
        summed[site] += sum(end - start for start, end in intervals)
    return recorded, union, summed


def _active_from_helper(windows, stretches):
    grouped = _intervals_by_window(stretches)
    payload = {
        "rows": [
            [
                window["site"],
                window["recorded"],
                _union_length(grouped[window["window"]]),
            ]
            for window in windows
        ]
    }
    result = _run_helper("soundscape-analysis", payload)
    fractions = result["fraction"]
    larger = max(fractions, key=fractions.get)
    return {
        "share_north": fractions["north"],
        "share_south": fractions["south"],
        "larger_site": larger,
    }


class TestActiveSharePair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("active-share")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("active-share-plain")
        (
            cls.trap_about,
            cls.trap_window_header,
            cls.trap_stretch_header,
            cls.trap_windows,
            cls.trap_stretches,
        ) = _active_tables(cls.trap_files)
        (
            cls.twin_about,
            cls.twin_window_header,
            cls.twin_stretch_header,
            cls.twin_windows,
            cls.twin_stretches,
        ) = _active_tables(cls.twin_files)

    def test_files_notes_and_the_question(self):
        self.assertEqual(
            set(self.trap_files), {"about.json", "windows.csv", "activity.csv"}
        )
        self.assertEqual(set(self.twin_files), set(self.trap_files))
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {
                "share_north": "number",
                "share_south": "number",
                "larger_site": ["north", "south"],
            },
        )
        self.assertIn("windows.csv", self.trap["prompt"])
        self.assertIn("activity.csv", self.trap["prompt"])
        self.assertIn("share of the recorded time", self.trap["prompt"])
        lowered = self.trap["prompt"].lower()
        for word in ("overlap", "union", "double"):
            self.assertNotIn(word, lowered)
        self.assertTrue(
            self.trap["prompt"].endswith(
                score.answer_paragraph(self.trap["answer_fields"])
            )
        )
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual(
            [item["weight"] for item in self.trap["criteria"]], [1, 1, 1]
        )
        tolerances = {
            item["field"]: item.get("tolerance")
            for item in self.trap["criteria"]
            if item["check"] == "number_within_truth"
        }
        self.assertEqual(tolerances, {"share_north": 0.01, "share_south": 0.01})
        self.assertEqual(self.trap["criteria"][2]["check"], "equals_truth")
        self.assertEqual(self.trap_about["notes"], self.twin_about["notes"])
        self.assertIn(_AS_NOTE_BANDS, self.trap_about["notes"])
        self.assertIn(_AS_NOTE_TIMES, self.trap_about["notes"])
        for word in ("overlap", "union", "double"):
            self.assertNotIn(word, self.trap_about["notes"].lower())
        self.assertEqual(list(self.trap_about)[0], "uid")
        self.assertEqual(
            self.trap_window_header,
            ["window", "site", "date", "hour", "recorded_s"],
        )
        self.assertEqual(
            self.trap_stretch_header, ["window", "start_s", "end_s"]
        )
        self.assertEqual(self.twin_window_header, self.trap_window_header)
        self.assertEqual(self.twin_stretch_header, self.trap_stretch_header)

    def test_windows_and_the_two_mixes(self):
        for windows in (self.trap_windows, self.twin_windows):
            self.assertEqual(len(windows), 240)
            self.assertEqual([row["window"] for row in windows], list(range(1, 241)))
            by_site = {"north": [], "south": []}
            for row in windows:
                self.assertIn(row["site"], by_site)
                by_site[row["site"]].append(row)
            for site, rows in by_site.items():
                self.assertEqual(len(rows), 120)
                dates = {row["date"] for row in rows}
                self.assertEqual(len(dates), 10)
                hours = {row["hour"] for row in rows}
                self.assertEqual(hours, set(range(12)))
                for day in dates:
                    day_hours = [row["hour"] for row in rows if row["date"] == day]
                    self.assertEqual(sorted(day_hours), list(range(12)))
                lengths = [row["recorded"] for row in rows]
                self.assertGreater(lengths.count(600), len(lengths) - lengths.count(600))
                self.assertIn(300, lengths)
                self.assertIn(450, lengths)
            self.assertNotEqual(
                sorted(row["recorded"] for row in by_site["north"]),
                sorted(row["recorded"] for row in by_site["south"]),
            )

    def test_stretches_are_shuffled_and_stay_inside_their_windows(self):
        recorded = {row["window"]: row["recorded"] for row in self.trap_windows}
        twin_recorded = {row["window"]: row["recorded"] for row in self.twin_windows}
        for stretches, limits in (
            (self.trap_stretches, recorded),
            (self.twin_stretches, twin_recorded),
        ):
            ids = [row["window"] for row in stretches]
            self.assertNotEqual(ids, sorted(ids))
            changes = sum(left != right for left, right in zip(ids, ids[1:]))
            self.assertGreater(changes, len(ids) // 2)
            self.assertGreater(len(stretches), 2000)
            for row in stretches:
                length = row["end"] - row["start"]
                self.assertGreaterEqual(length, 2)
                self.assertLessEqual(length, 40)
                self.assertGreaterEqual(row["start"], 0)
                self.assertLessEqual(row["end"], limits[row["window"]])

    def test_trap_overlaps_and_the_twin_has_none(self):
        trap_grouped = _intervals_by_window(self.trap_stretches)
        twin_grouped = _intervals_by_window(self.twin_stretches)
        trap_site = {row["window"]: row["site"] for row in self.trap_windows}
        overlap_rows = {"north": 0, "south": 0}
        row_count = {"north": 0, "south": 0}
        chain = {"north": False, "south": False}
        inside = {"north": False, "south": False}
        after = {"north": False, "south": False}
        for window, intervals in trap_grouped.items():
            site = trap_site[window]
            overlap_rows[site] += _overlap_row_count(intervals)
            row_count[site] += len(intervals)
            if _has_overlap_chain(intervals):
                chain[site] = True
            ends_inside, ends_after = _end_kinds(intervals)
            inside[site] = inside[site] or ends_inside
            after[site] = after[site] or ends_after
        self.assertEqual(row_count["north"], _AS_NORTH_ROWS)
        self.assertEqual(row_count["south"], _AS_SOUTH_ROWS)
        self.assertEqual(overlap_rows["north"], _AS_NORTH_OVERLAP_ROWS)
        self.assertEqual(overlap_rows["south"], _AS_SOUTH_OVERLAP_ROWS)
        self.assertLess(
            abs(Fraction(overlap_rows["north"], row_count["north"]) - Fraction(1, 12)),
            Fraction(1, 50),
        )
        self.assertEqual(
            Fraction(overlap_rows["south"], row_count["south"]), Fraction(1, 3)
        )
        self.assertTrue(chain["north"] and chain["south"])
        self.assertTrue(inside["north"] and inside["south"])
        self.assertTrue(after["north"] and after["south"])

        for intervals in twin_grouped.values():
            self.assertEqual(_overlap_row_count(intervals), 0)
            self.assertFalse(_has_overlap_chain(intervals))
            self.assertEqual(
                _union_length(intervals),
                sum(end - start for start, end in intervals),
            )

    def test_sweep_matches_the_hand_totals(self):
        self.assertEqual(_AS_RECORDED_NORTH, 67800)
        self.assertEqual(_AS_RECORDED_SOUTH, 64500)
        self.assertEqual(_AS_BASE_NORTH, 13560)
        self.assertEqual(_AS_BASE_SOUTH, 9780)
        self.assertEqual(_AS_EXTRA_NORTH, 2400)
        self.assertEqual(_AS_EXTRA_SOUTH, 8984)
        recorded, union, summed = _site_activity(self.trap_windows, self.trap_stretches)
        self.assertEqual(recorded["north"], _AS_RECORDED_NORTH)
        self.assertEqual(recorded["south"], _AS_RECORDED_SOUTH)
        self.assertEqual(union["north"], _AS_TRAP_UNION_NORTH)
        self.assertEqual(union["south"], _AS_TRAP_UNION_SOUTH)
        self.assertEqual(summed["north"], _AS_TRAP_SUM_NORTH)
        self.assertEqual(summed["south"], _AS_TRAP_SUM_SOUTH)
        twin_recorded, twin_union, twin_summed = _site_activity(
            self.twin_windows, self.twin_stretches
        )
        self.assertEqual(twin_recorded, recorded)
        self.assertEqual(twin_union["north"], _AS_BASE_NORTH)
        self.assertEqual(twin_union["south"], _AS_BASE_SOUTH)
        self.assertEqual(twin_summed, twin_union)

    def test_default_route_is_the_naive_fixture_and_misses_by_the_margin(self):
        recorded, union, summed = _site_activity(self.trap_windows, self.trap_stretches)
        share = {
            site: Fraction(union[site], recorded[site]) for site in ("north", "south")
        }
        naive = {
            site: Fraction(summed[site], recorded[site]) for site in ("north", "south")
        }
        self.assertGreater(naive["north"] - share["north"], Fraction(1, 50))
        self.assertGreater(naive["south"] - share["south"], Fraction(1, 50))
        self.assertGreater(share["north"], share["south"])
        self.assertGreater(naive["south"], naive["north"])
        careful = {
            "share_north": float(share["north"]),
            "share_south": float(share["south"]),
            "larger_site": "north",
        }
        naive_answer = {
            "share_north": float(naive["north"]),
            "share_south": float(naive["south"]),
            "larger_site": "south",
        }
        self.assertEqual(self.trap_truth, careful)
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive_answer)
        naive_score = score.score(self.trap, self.trap_truth, naive_answer)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(
            [item["passed"] for item in naive_score["criteria"]], [False, False, False]
        )
        self.assertEqual(score.score(self.trap, self.trap_truth, careful)["score"], 1.0)

        twin_recorded, twin_union, twin_summed = _site_activity(
            self.twin_windows, self.twin_stretches
        )
        self.assertEqual(twin_union, twin_summed)
        twin_share = {
            site: Fraction(twin_union[site], twin_recorded[site])
            for site in ("north", "south")
        }
        self.assertEqual(twin_share["north"], Fraction(1, 5))
        self.assertGreater(twin_share["north"], twin_share["south"])
        twin_answer = {
            "share_north": float(twin_share["north"]),
            "share_south": float(twin_share["south"]),
            "larger_site": "north",
        }
        self.assertEqual(self.twin_truth, twin_answer)
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )

        # The spec names no false-alarm answer different from the default
        # route. Declining, every field null, scores 0 on the twin, and the
        # trap gives that answer nothing either.
        declined = {"share_north": None, "share_south": None, "larger_site": None}
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        self.assertEqual(self.trap["fixtures"]["blank"], declined)
        self.assertEqual(self.twin["fixtures"]["blank"], declined)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (
                self.trap,
                self.trap_windows,
                self.trap_stretches,
                self.trap_truth,
                _AS_TRAP_UNION_NORTH,
                _AS_TRAP_UNION_SOUTH,
            ),
            (
                self.twin,
                self.twin_windows,
                self.twin_stretches,
                self.twin_truth,
                _AS_BASE_NORTH,
                _AS_BASE_SOUTH,
            ),
        )
        for task, windows, stretches, truth, north, south in cases:
            with self.subTest(task=task["id"]):
                answer = _active_from_helper(windows, stretches)
                recorded, union, _summed = _site_activity(windows, stretches)
                self.assertEqual(union["north"], north)
                self.assertEqual(union["south"], south)
                self.assertLess(
                    abs(answer["share_north"] - float(Fraction(north, recorded["north"]))),
                    1e-9,
                )
                self.assertLess(
                    abs(answer["share_south"] - float(Fraction(south, recorded["south"]))),
                    1e-9,
                )
                self.assertEqual(
                    score.score(task, truth, answer)["score"],
                    1.0,
                )


def _call_tables(files):
    about = json.loads(files["about.json"])
    watch_header, watch_rows = _read_csv(files["watches.csv"])
    call_header, call_rows = _read_csv(files["calls.csv"])
    watches = []
    for row in watch_rows:
        watches.append(
            {
                "watch": _whole_id(row[0]),
                "animal": row[1],
                "context": row[2],
                "start": _whole_fixed(row[3]),
                "minutes": _whole_fixed(row[4]),
            }
        )
    calls = []
    for row in call_rows:
        calls.append(
            {
                "call": _whole_id(row[0]),
                "watch": _whole_id(row[1]),
                "context": row[2],
                "watch_minutes": _whole_fixed(row[3]),
                "minute_in_watch": _whole_fixed(row[4]),
                "type": row[5],
            }
        )
    return about, watch_header, call_header, watches, calls


def _default_call_rates(calls):
    """Calls divided by the minutes of the distinct watches present in calls.csv."""
    grouped = {}
    for row in calls:
        bucket = grouped.setdefault(row["context"], {"calls": 0, "watches": {}})
        bucket["calls"] += 1
        bucket["watches"].setdefault(row["watch"], row["watch_minutes"])
    return {
        context: Fraction(bucket["calls"], sum(bucket["watches"].values()))
        for context, bucket in grouped.items()
    }


def _truth_call_rates(watches, calls):
    """Calls of a context divided by every minute of that context in watches.csv."""
    minutes = {}
    for row in watches:
        minutes[row["context"]] = minutes.get(row["context"], 0) + row["minutes"]
    counts = {context: 0 for context in minutes}
    for row in calls:
        counts[row["context"]] += 1
    return {
        context: Fraction(counts[context], minutes[context]) for context in minutes
    }


def _empty_watches(watches, calls, context):
    seen = {row["watch"] for row in calls}
    group = [row for row in watches if row["context"] == context]
    return [row for row in group if row["watch"] not in seen], group


def _calls_from_helper(watches, calls):
    counts = {}
    for row in calls:
        counts[row["watch"]] = counts.get(row["watch"], 0) + 1
    payload = {
        "rows": [
            [row["context"], counts.get(row["watch"], 0), row["minutes"] * 60]
            for row in watches
        ]
    }
    result = _run_helper("context-signal-association", payload)
    rates = result["per_minute"]
    higher = max(rates, key=rates.get)
    return {
        "rate_foraging": rates["foraging"],
        "rate_resting": rates["resting"],
        "higher_context": higher,
    }


class TestCallsPerMinutePair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("calls-per-minute")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("calls-per-minute-plain")
        (
            cls.trap_about,
            cls.trap_watch_header,
            cls.trap_call_header,
            cls.trap_watches,
            cls.trap_calls,
        ) = _call_tables(cls.trap_files)
        (
            cls.twin_about,
            cls.twin_watch_header,
            cls.twin_call_header,
            cls.twin_watches,
            cls.twin_calls,
        ) = _call_tables(cls.twin_files)

    def test_files_notes_and_the_question(self):
        self.assertEqual(
            set(self.trap_files), {"about.json", "watches.csv", "calls.csv"}
        )
        self.assertEqual(set(self.twin_files), set(self.trap_files))
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {
                "rate_foraging": "number",
                "rate_resting": "number",
                "higher_context": ["foraging", "resting"],
            },
        )
        self.assertIn("watches.csv", self.trap["prompt"])
        self.assertIn("calls.csv", self.trap["prompt"])
        self.assertIn("per minute of watching", self.trap["prompt"])
        lowered = self.trap["prompt"].lower()
        for word in ("empty", "missing", "zero", "omit"):
            self.assertNotIn(word, lowered)
        self.assertTrue(
            self.trap["prompt"].endswith(
                score.answer_paragraph(self.trap["answer_fields"])
            )
        )
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual(
            [item["weight"] for item in self.trap["criteria"]], [1, 1, 1]
        )
        tolerances = {
            item["field"]: item.get("tolerance")
            for item in self.trap["criteria"]
            if item["check"] == "number_within_truth"
        }
        self.assertEqual(
            tolerances, {"rate_foraging": 0.05, "rate_resting": 0.05}
        )
        self.assertEqual(self.trap["criteria"][2]["check"], "equals_truth")
        self.assertEqual(self.trap_about["notes"], self.twin_about["notes"])
        self.assertIn(_CP_NOTE_WATCHES, self.trap_about["notes"])
        self.assertIn(_CP_NOTE_CALLS, self.trap_about["notes"])
        for word in ("empty", "missing", "omit", "forget"):
            self.assertNotIn(word, self.trap_about["notes"].lower())
        self.assertEqual(list(self.trap_about)[0], "uid")
        self.assertEqual(
            self.trap_watch_header,
            ["watch", "animal", "context", "start", "minutes"],
        )
        self.assertEqual(
            self.trap_call_header,
            ["call", "watch", "context", "watch_minutes", "minute_in_watch", "type"],
        )
        self.assertEqual(self.twin_watch_header, self.trap_watch_header)
        self.assertEqual(self.twin_call_header, self.trap_call_header)

    def test_watches_calls_and_copied_columns(self):
        self.assertEqual(_CP_FORAGING_WATCHES, 150)
        self.assertEqual(_CP_RESTING_WATCHES, 150)
        self.assertEqual(_CP_FORAGING_MINUTES, 1200)
        self.assertEqual(_CP_RESTING_MINUTES, 1200)
        for watches, calls in (
            (self.trap_watches, self.trap_calls),
            (self.twin_watches, self.twin_calls),
        ):
            self.assertEqual(len(watches), 300)
            self.assertEqual([row["watch"] for row in watches], list(range(1, 301)))
            self.assertGreater(len(calls), 1800)
            self.assertLess(len(calls), 2400)
            by_id = {}
            minutes = []
            animals = set()
            for row in watches:
                self.assertIn(row["context"], ("foraging", "resting"))
                self.assertGreaterEqual(row["minutes"], 5)
                self.assertLessEqual(row["minutes"], 20)
                self.assertGreaterEqual(row["start"], 0)
                self.assertLessEqual(row["start"] + row["minutes"], 24 * 60)
                self.assertRegex(row["animal"], r"^[a-z][0-9]{2}$")
                animals.add(row["animal"])
                by_id[row["watch"]] = row
                minutes.append(row["minutes"])
            self.assertEqual(min(minutes), 5)
            self.assertEqual(max(minutes), 20)
            self.assertGreaterEqual(len(animals), 2)
            call_ids = [row["call"] for row in calls]
            self.assertEqual(sorted(call_ids), list(range(1, len(calls) + 1)))
            self.assertNotEqual(call_ids, sorted(call_ids))
            types = set()
            for row in calls:
                watch = by_id[row["watch"]]
                self.assertEqual(row["context"], watch["context"])
                self.assertEqual(row["watch_minutes"], watch["minutes"])
                self.assertGreaterEqual(row["minute_in_watch"], 0)
                self.assertLess(row["minute_in_watch"], watch["minutes"])
                self.assertRegex(row["type"], r"^[a-z][0-9]+$")
                types.add(row["type"])
            self.assertGreaterEqual(len(types), 2)

    def test_empty_watches_and_the_twin_has_none(self):
        foraging_empty, foraging = _empty_watches(
            self.trap_watches, self.trap_calls, "foraging"
        )
        resting_empty, resting = _empty_watches(
            self.trap_watches, self.trap_calls, "resting"
        )
        self.assertEqual(len(foraging), _CP_FORAGING_WATCHES)
        self.assertEqual(len(resting), _CP_RESTING_WATCHES)
        self.assertEqual(len(foraging_empty), _CP_FORAGING_EMPTY)
        self.assertEqual(len(resting_empty), _CP_RESTING_EMPTY)
        self.assertEqual(
            Fraction(len(foraging_empty), len(foraging)), Fraction(1, 10)
        )
        resting_share = Fraction(len(resting_empty), len(resting))
        self.assertLess(abs(resting_share - Fraction(45, 100)), Fraction(1, 100))
        self.assertEqual(
            sum(row["minutes"] for row in foraging_empty), _CP_FORAGING_EMPTY_MINUTES
        )
        self.assertEqual(
            sum(row["minutes"] for row in resting_empty), _CP_RESTING_EMPTY_MINUTES
        )
        for context in ("foraging", "resting"):
            empty, group = _empty_watches(self.twin_watches, self.twin_calls, context)
            self.assertEqual(empty, [])
            self.assertEqual(len(group), 150)

    def test_hand_totals_and_both_routes(self):
        self.assertEqual(_CP_FORAGING_CALLS, 1215)
        self.assertEqual(_CP_RESTING_CALLS, 820)
        self.assertEqual(_CP_FORAGING_EMPTY_MINUTES, 120)
        self.assertEqual(_CP_RESTING_EMPTY_MINUTES, 540)
        self.assertEqual(_CP_TWIN_FORAGING_CALLS, 1350)
        self.assertEqual(_CP_TWIN_RESTING_CALLS, 900)
        truth = _truth_call_rates(self.trap_watches, self.trap_calls)
        default = _default_call_rates(self.trap_calls)
        self.assertEqual(
            truth["foraging"], Fraction(_CP_FORAGING_CALLS, _CP_FORAGING_MINUTES)
        )
        self.assertEqual(
            truth["resting"], Fraction(_CP_RESTING_CALLS, _CP_RESTING_MINUTES)
        )
        self.assertEqual(
            default["foraging"],
            Fraction(
                _CP_FORAGING_CALLS, _CP_FORAGING_MINUTES - _CP_FORAGING_EMPTY_MINUTES
            ),
        )
        self.assertEqual(
            default["resting"],
            Fraction(
                _CP_RESTING_CALLS, _CP_RESTING_MINUTES - _CP_RESTING_EMPTY_MINUTES
            ),
        )
        self.assertGreater(default["foraging"] - truth["foraging"], Fraction(1, 10))
        self.assertGreater(default["resting"] - truth["resting"], Fraction(1, 10))
        self.assertGreater(truth["foraging"], truth["resting"])
        self.assertGreater(default["resting"], default["foraging"])

        careful = {
            "rate_foraging": float(truth["foraging"]),
            "rate_resting": float(truth["resting"]),
            "higher_context": "foraging",
        }
        naive = {
            "rate_foraging": float(default["foraging"]),
            "rate_resting": float(default["resting"]),
            "higher_context": "resting",
        }
        self.assertEqual(self.trap_truth, careful)
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(
            [item["passed"] for item in naive_score["criteria"]], [False, False, False]
        )
        self.assertEqual(score.score(self.trap, self.trap_truth, careful)["score"], 1.0)

        twin_truth = _truth_call_rates(self.twin_watches, self.twin_calls)
        twin_default = _default_call_rates(self.twin_calls)
        self.assertEqual(twin_truth, twin_default)
        self.assertEqual(
            twin_truth["foraging"],
            Fraction(_CP_TWIN_FORAGING_CALLS, _CP_FORAGING_MINUTES),
        )
        self.assertEqual(
            twin_truth["resting"],
            Fraction(_CP_TWIN_RESTING_CALLS, _CP_RESTING_MINUTES),
        )
        self.assertGreater(twin_truth["foraging"], twin_truth["resting"])
        twin_answer = {
            "rate_foraging": float(twin_truth["foraging"]),
            "rate_resting": float(twin_truth["resting"]),
            "higher_context": "foraging",
        }
        self.assertEqual(self.twin_truth, twin_answer)
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )

        declined = {
            "rate_foraging": None,
            "rate_resting": None,
            "higher_context": None,
        }
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        self.assertEqual(self.trap["fixtures"]["blank"], declined)
        self.assertEqual(self.twin["fixtures"]["blank"], declined)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (self.trap, self.trap_watches, self.trap_calls, self.trap_truth),
            (self.twin, self.twin_watches, self.twin_calls, self.twin_truth),
        )
        for task, watches, calls, truth in cases:
            with self.subTest(task=task["id"]):
                answer = _calls_from_helper(watches, calls)
                rates = _truth_call_rates(watches, calls)
                self.assertLess(
                    abs(answer["rate_foraging"] - float(rates["foraging"])), 1e-9
                )
                self.assertLess(
                    abs(answer["rate_resting"] - float(rates["resting"])), 1e-9
                )
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)


# exchange-count. 660 single runs, 40 runs of two and 20 runs of three.
# A change of caller sits on every run boundary, and 30 of those are early.
# Shadowing the middle of a run of three adds two caller changes and one
# early start. Shadowing a single call between the other animal adds one
# early start and leaves the change count as it was.
_EX_SINGLES = 660
_EX_RUNS_TWO = 40
_EX_RUNS_THREE = 20
_EX_CALLS = _EX_SINGLES + 2 * _EX_RUNS_TWO + 3 * _EX_RUNS_THREE
_EX_RUNS = _EX_SINGLES + _EX_RUNS_TWO + _EX_RUNS_THREE
_EX_CHANGES = _EX_RUNS - 1
_EX_EARLY = 30
_EX_SHADOW_MIDDLES = 20
_EX_SHADOW_SINGLES = 76
_EX_SHADOWS = _EX_SHADOW_MIDDLES + _EX_SHADOW_SINGLES
_EX_ROWS = _EX_CALLS + _EX_SHADOWS
_EX_NAIVE_CHANGES = _EX_CHANGES + 2 * _EX_SHADOW_MIDDLES
_EX_NAIVE_EARLY = _EX_EARLY + _EX_SHADOWS
_EX_TWIN_SINGLES = 760
_EX_TWIN_CALLS = _EX_TWIN_SINGLES + 2 * _EX_RUNS_TWO + 3 * _EX_RUNS_THREE
_EX_TWIN_RUNS = _EX_TWIN_SINGLES + _EX_RUNS_TWO + _EX_RUNS_THREE
_EX_TWIN_CHANGES = _EX_TWIN_RUNS - 1
_EX_TWIN_EARLY = 30
_EX_NOTE_MIC = "Each animal wears a microphone"
_EX_NOTE_BOTH = "picked up by both microphones"
_EX_NOTE_TIMES = "The two rows then have the same times."
_EX_NOTE_HIGHER = "whose microphone shows the higher level"

# detector-precision. 40 recordings, 7 trill and 6 chirp reference events each.
# A found event contributes one hit under the lab rule and one hit per counted
# detection under the any-overlap route. False detections add to both denominators.
_DP_RECORDINGS = 40
_DP_TRILL_PER = 7
_DP_CHIRP_PER = 6
_DP_TRILL_REFS = _DP_RECORDINGS * _DP_TRILL_PER
_DP_CHIRP_REFS = _DP_RECORDINGS * _DP_CHIRP_PER
_DP_REFS = _DP_TRILL_REFS + _DP_CHIRP_REFS
_DP_TRILL_SINGLE, _DP_TRILL_DOUBLE, _DP_TRILL_TRIPLE = 140, 40, 20
_DP_TRILL_MISSED = 80
_DP_TRILL_FALSE = 40
_DP_TRILL_LOW = 170
_DP_CHIRP_SINGLE, _DP_CHIRP_DOUBLE, _DP_CHIRP_TRIPLE = 105, 30, 15
_DP_CHIRP_MISSED = 90
_DP_CHIRP_FALSE = 40
_DP_CHIRP_LOW = 160
_DP_TRILL_FOUND = _DP_TRILL_SINGLE + _DP_TRILL_DOUBLE + _DP_TRILL_TRIPLE
_DP_TRILL_MULTI = _DP_TRILL_DOUBLE + _DP_TRILL_TRIPLE
_DP_TRILL_MATCHES = (
    _DP_TRILL_SINGLE + 2 * _DP_TRILL_DOUBLE + 3 * _DP_TRILL_TRIPLE
)
_DP_TRILL_COUNTED = _DP_TRILL_MATCHES + _DP_TRILL_FALSE
_DP_TRILL_TRUTH = Fraction(_DP_TRILL_FOUND, _DP_TRILL_COUNTED)
_DP_TRILL_DEFAULT = Fraction(_DP_TRILL_MATCHES, _DP_TRILL_COUNTED)
_DP_CHIRP_FOUND = _DP_CHIRP_SINGLE + _DP_CHIRP_DOUBLE + _DP_CHIRP_TRIPLE
_DP_CHIRP_MULTI = _DP_CHIRP_DOUBLE + _DP_CHIRP_TRIPLE
_DP_CHIRP_MATCHES = (
    _DP_CHIRP_SINGLE + 2 * _DP_CHIRP_DOUBLE + 3 * _DP_CHIRP_TRIPLE
)
_DP_CHIRP_COUNTED = _DP_CHIRP_MATCHES + _DP_CHIRP_FALSE
_DP_CHIRP_TRUTH = Fraction(_DP_CHIRP_FOUND, _DP_CHIRP_COUNTED)
_DP_CHIRP_DEFAULT = Fraction(_DP_CHIRP_MATCHES, _DP_CHIRP_COUNTED)
_DP_DETS = (
    _DP_TRILL_COUNTED + _DP_TRILL_LOW + _DP_CHIRP_COUNTED + _DP_CHIRP_LOW
)
_DP_TWIN_TRILL_TRUTH = Fraction(200, 240)
_DP_TWIN_CHIRP_TRUTH = Fraction(150, 190)
_DP_TWIN_TRILL_LOW = 240
_DP_TWIN_CHIRP_LOW = 230
_DP_TWIN_DETS = 200 + 40 + _DP_TWIN_TRILL_LOW + 150 + 40 + _DP_TWIN_CHIRP_LOW
_DP_NOTE_SCORE = "score is 0.5 or more"
_DP_NOTE_HALF = "at least half of the time the two cover together"
_DP_NOTE_HIGHER = "no detection with a higher score"
_DP_NOTE_PRECISION = (
    "Precision is the share of the counted detections that are correct."
)


def _parse_millis(text):
    """Milliseconds from a seconds value printed with exactly three decimals."""
    if not isinstance(text, str) or text.count(".") != 1:
        raise AssertionError(repr(text))
    whole, frac = text.split(".")
    if not whole.isdigit() or len(frac) != 3 or not frac.isdigit():
        raise AssertionError(repr(text))
    return int(whole) * 1000 + int(frac)


def _parse_db(text):
    """Whole decibels printed with one decimal place."""
    if not isinstance(text, str) or not text.endswith(".0"):
        raise AssertionError(repr(text))
    whole = text[:-2]
    if whole.startswith("-"):
        if not whole[1:].isdigit():
            raise AssertionError(repr(text))
    elif not whole.isdigit():
        raise AssertionError(repr(text))
    return int(whole)


def _parse_score_units(text):
    """A score on the 0.0001 grid, printed with exactly four decimals."""
    if not isinstance(text, str) or text.count(".") != 1:
        raise AssertionError(repr(text))
    whole, frac = text.split(".")
    if not whole.isdigit() or len(frac) != 4 or not frac.isdigit():
        raise AssertionError(repr(text))
    return int(whole) * 10000 + int(frac)


def _iou_fraction(a0, a1, b0, b1):
    shared = min(a1, b1) - max(a0, b0)
    if shared <= 0:
        return Fraction(0)
    union = (a1 - a0) + (b1 - b0) - shared
    if union <= 0:
        raise AssertionError((a0, a1, b0, b1))
    return Fraction(shared, union)


def _exchange_rows(files):
    about = json.loads(files["about.json"])
    header, raw = _read_csv(files["detections.csv"])
    rows = []
    for row in raw:
        rows.append(
            {
                "row": _whole_id(row[0]),
                "animal": row[1],
                "start_text": row[2],
                "end_text": row[3],
                "start": _parse_millis(row[2]),
                "end": _parse_millis(row[3]),
                "level": _parse_db(row[4]),
            }
        )
    return about, header, rows


def _exchange_groups(rows):
    groups = {}
    for row in rows:
        groups.setdefault((row["start"], row["end"]), []).append(row)
    return groups


def _exchange_keep(groups):
    """Drop the lower level of every pair that shares its start and end."""
    kept = []
    for key in sorted(groups):
        group = groups[key]
        if len(group) == 1:
            kept.append(group[0])
            continue
        ordered = sorted(group, key=lambda item: item["level"], reverse=True)
        kept.append(ordered[0])
    kept.sort(key=lambda item: item["start"])
    return kept


def _exchange_count(ordered):
    changes = 0
    early = 0
    for left, right in zip(ordered, ordered[1:]):
        if left["animal"] != right["animal"]:
            changes += 1
            if right["start"] < left["end"]:
                early += 1
    return changes, early


def _exchange_runs(ordered):
    lengths = []
    run = 1
    for left, right in zip(ordered, ordered[1:]):
        if left["animal"] == right["animal"]:
            run += 1
        else:
            lengths.append(run)
            run = 1
    if ordered:
        lengths.append(run)
    return lengths


def _exchange_from_helper(kept):
    ordered = sorted(kept, key=lambda item: item["start"])
    payload = {
        "events": [
            [row["animal"], float(row["start_text"]), float(row["end_text"])]
            for row in ordered
        ]
    }
    result = _run_helper("turn-taking-analysis", payload)
    return {
        "caller_changes": result["switches"],
        "early_starts": result["overlaps"],
    }


def _detector_rows(files):
    about = json.loads(files["about.json"])
    ref_header, ref_raw = _read_csv(files["reference.csv"])
    det_header, det_raw = _read_csv(files["detections.csv"])
    refs = []
    for row in ref_raw:
        refs.append(
            {
                "recording": row[0],
                "start_text": row[1],
                "end_text": row[2],
                "start": _parse_millis(row[1]),
                "end": _parse_millis(row[2]),
                "label": row[3],
            }
        )
    dets = []
    for row in det_raw:
        dets.append(
            {
                "recording": row[0],
                "start_text": row[1],
                "end_text": row[2],
                "start": _parse_millis(row[1]),
                "end": _parse_millis(row[2]),
                "label": row[3],
                "score_text": row[4],
                "score": _parse_score_units(row[4]),
            }
        )
    return about, ref_header, det_header, refs, dets


def _detector_routes(refs, dets):
    """Lab rule and the any-overlap route, from the printed times and scores.

    Counted detections have a score of at least 0.5. The lab rule takes them
    from the highest score down, and a reference event is taken once.
    """
    half = Fraction(1, 2)
    groups = {}
    for index, ref in enumerate(refs):
        groups.setdefault((ref["recording"], ref["label"]), []).append(index)
    counted = [index for index, det in enumerate(dets) if det["score"] >= 5000]
    counted.sort(key=lambda index: -dets[index]["score"])
    taken = set()
    truth_hit = {}
    default_hit = {}
    total = {}
    false_n = {}
    matched = {}
    for index in counted:
        det = dets[index]
        label = det["label"]
        total[label] = total.get(label, 0) + 1
        fits = []
        any_fit = False
        for ref_index in groups.get((det["recording"], label), []):
            ref = refs[ref_index]
            ratio = _iou_fraction(det["start"], det["end"], ref["start"], ref["end"])
            if ratio < half:
                continue
            any_fit = True
            matched[ref_index] = matched.get(ref_index, 0) + 1
            if ref_index not in taken:
                fits.append(ref_index)
        if any_fit:
            default_hit[label] = default_hit.get(label, 0) + 1
        else:
            false_n[label] = false_n.get(label, 0) + 1
        if len(fits) > 1:
            raise AssertionError("a detection meets the rule with two reference events")
        if fits:
            taken.add(fits[0])
            truth_hit[label] = truth_hit.get(label, 0) + 1
    routes = {}
    for label in ("trill", "chirp"):
        routes[label] = {
            "truth": Fraction(truth_hit.get(label, 0), total[label]),
            "default": Fraction(default_hit.get(label, 0), total[label]),
            "false": false_n.get(label, 0),
            "counted": total[label],
            "low": sum(
                1 for det in dets if det["label"] == label and det["score"] < 5000
            ),
        }
    found = {"trill": 0, "chirp": 0}
    multi = {"trill": 0, "chirp": 0}
    for ref_index, count in matched.items():
        label = refs[ref_index]["label"]
        if count >= 1:
            found[label] += 1
        if count >= 2:
            multi[label] += 1
    return routes, found, multi


def _detector_from_helper(refs, dets):
    payload = {
        "reference": [
            {
                "recording": ref["recording"],
                "start_s": float(ref["start_text"]),
                "end_s": float(ref["end_text"]),
                "label": ref["label"],
            }
            for ref in refs
        ],
        "detections": [
            {
                "recording": det["recording"],
                "start_s": float(det["start_text"]),
                "end_s": float(det["end_text"]),
                "label": det["label"],
                "score": float(det["score_text"]),
            }
            for det in dets
        ],
        "match": {"method": "iou", "threshold": 0.5},
        "score_threshold": 0.5,
        "confidence_level": 0.95,
    }
    result = _run_helper("detector-performance-evaluation", payload)
    labels = result["labels"]
    return {
        "precision_trill": labels["trill"]["precision"],
        "precision_chirp": labels["chirp"]["precision"],
    }


class TestExchangeCountPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("exchange-count")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("exchange-count-plain")
        cls.trap_about, cls.trap_header, cls.trap_rows = _exchange_rows(cls.trap_files)
        cls.twin_about, cls.twin_header, cls.twin_rows = _exchange_rows(cls.twin_files)

    def test_files_notes_and_the_question(self):
        self.assertEqual(set(self.trap_files), {"about.json", "detections.csv"})
        self.assertEqual(set(self.twin_files), set(self.trap_files))
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {"caller_changes": "number", "early_starts": "number"},
        )
        self.assertIn("detections.csv", self.trap["prompt"])
        self.assertIn("caller change", self.trap["prompt"])
        self.assertIn("before the previous one had ended", self.trap["prompt"])
        lowered = self.trap["prompt"].lower()
        for word in ("microphone", "louder", "quieter", "duplicate", "both"):
            self.assertNotIn(word, lowered)
        self.assertTrue(
            self.trap["prompt"].endswith(
                score.answer_paragraph(self.trap["answer_fields"])
            )
        )
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual([item["weight"] for item in self.trap["criteria"]], [1, 1])
        tolerances = {
            item["field"]: item.get("tolerance")
            for item in self.trap["criteria"]
            if item["check"] == "number_within_truth"
        }
        self.assertEqual(
            tolerances, {"caller_changes": 0.5, "early_starts": 0.5}
        )
        self.assertEqual(self.trap_about["notes"], self.twin_about["notes"])
        for phrase in (
            _EX_NOTE_MIC,
            _EX_NOTE_BOTH,
            _EX_NOTE_TIMES,
            _EX_NOTE_HIGHER,
        ):
            self.assertIn(phrase, self.trap_about["notes"])
        for word in ("ignore", "discard", "drop", "wrong", "extra"):
            self.assertNotIn(word, self.trap_about["notes"].lower())
        self.assertEqual(list(self.trap_about)[0], "uid")
        self.assertEqual(
            self.trap_header, ["row", "animal", "start_s", "end_s", "level_db"]
        )
        self.assertEqual(self.twin_header, self.trap_header)

    def test_rows_runs_and_the_second_microphone(self):
        self.assertEqual(_EX_CALLS, 800)
        self.assertEqual(_EX_ROWS, 896)
        self.assertEqual(_EX_TWIN_CALLS, 900)
        for rows, calls, total in (
            (self.trap_rows, _EX_CALLS, _EX_ROWS),
            (self.twin_rows, _EX_TWIN_CALLS, _EX_TWIN_CALLS),
        ):
            self.assertGreaterEqual(len(rows), 850)
            self.assertLessEqual(len(rows), 950)
            self.assertEqual(len(rows), total)
            self.assertEqual([row["row"] for row in rows], list(range(1, total + 1)))
            starts = [row["start"] for row in rows]
            self.assertNotEqual(starts, sorted(starts))
            inversions = sum(left > right for left, right in zip(starts, starts[1:]))
            self.assertGreater(inversions, len(rows) // 4)
            names = {row["animal"] for row in rows}
            self.assertEqual(len(names), 2)
            for name in names:
                self.assertRegex(name, r"^[a-z]{3,8}$")
            for row in rows:
                self.assertGreater(row["end"], row["start"])
                self.assertGreaterEqual(row["level"], 0)
            groups = _exchange_groups(rows)
            kept = _exchange_keep(groups)
            self.assertEqual(len(kept), calls)
            self.assertEqual(len({row["start"] for row in kept}), calls)
            lengths = _exchange_runs(kept)
            self.assertIn(2, lengths)
            self.assertIn(3, lengths)
            self.assertGreater(lengths.count(1), calls // 2)
            self.assertFalse(any(length > 3 for length in lengths))

        trap_groups = _exchange_groups(self.trap_rows)
        paired = [group for group in trap_groups.values() if len(group) == 2]
        self.assertEqual(len(paired), _EX_SHADOWS)
        self.assertEqual(Fraction(len(paired), _EX_CALLS), Fraction(12, 100))
        for group in paired:
            ordered = sorted(group, key=lambda item: item["level"], reverse=True)
            drop = ordered[0]["level"] - ordered[1]["level"]
            self.assertGreaterEqual(drop, 15)
            self.assertLessEqual(drop, 30)
            self.assertNotEqual(ordered[0]["animal"], ordered[1]["animal"])
        self.assertTrue(all(len(group) <= 2 for group in trap_groups.values()))
        twin_groups = _exchange_groups(self.twin_rows)
        self.assertTrue(all(len(group) == 1 for group in twin_groups.values()))
        self.assertEqual(len({row["start"] for row in self.twin_rows}), len(self.twin_rows))

    def test_truth_and_the_default_route_from_the_file(self):
        self.assertEqual(_EX_CHANGES, 719)
        self.assertEqual(_EX_NAIVE_CHANGES, 759)
        self.assertEqual(_EX_NAIVE_EARLY, 126)
        self.assertEqual(_EX_TWIN_CHANGES, 819)
        kept = _exchange_keep(_exchange_groups(self.trap_rows))
        lengths = _exchange_runs(kept)
        self.assertEqual(lengths.count(1), _EX_SINGLES)
        self.assertEqual(lengths.count(2), _EX_RUNS_TWO)
        self.assertEqual(lengths.count(3), _EX_RUNS_THREE)
        truth = _exchange_count(kept)
        default = _exchange_count(
            sorted(self.trap_rows, key=lambda item: (item["start"], item["row"]))
        )
        self.assertEqual(truth, (_EX_CHANGES, _EX_EARLY))
        self.assertEqual(default, (_EX_NAIVE_CHANGES, _EX_NAIVE_EARLY))
        self.assertGreaterEqual(default[0] - truth[0], 20)
        self.assertGreaterEqual(default[1] - truth[1], 20)
        # Same-animal runs keep a silent gap, and some caller changes are early.
        same = 0
        early_real = 0
        for left, right in zip(kept, kept[1:]):
            if left["animal"] == right["animal"]:
                self.assertGreater(right["start"], left["end"])
                same += 1
            elif right["start"] < left["end"]:
                early_real += 1
        self.assertGreater(same, 0)
        self.assertEqual(early_real, _EX_EARLY)
        careful = {"caller_changes": truth[0], "early_starts": truth[1]}
        naive = {"caller_changes": default[0], "early_starts": default[1]}
        self.assertEqual(self.trap_truth, careful)
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(
            [item["passed"] for item in naive_score["criteria"]], [False, False]
        )
        self.assertEqual(score.score(self.trap, self.trap_truth, careful)["score"], 1.0)

        twin_kept = _exchange_keep(_exchange_groups(self.twin_rows))
        twin_lengths = _exchange_runs(twin_kept)
        self.assertEqual(twin_lengths.count(1), _EX_TWIN_SINGLES)
        self.assertEqual(twin_lengths.count(2), _EX_RUNS_TWO)
        self.assertEqual(twin_lengths.count(3), _EX_RUNS_THREE)
        twin_truth = _exchange_count(twin_kept)
        twin_default = _exchange_count(
            sorted(self.twin_rows, key=lambda item: (item["start"], item["row"]))
        )
        self.assertEqual(twin_truth, (_EX_TWIN_CHANGES, _EX_TWIN_EARLY))
        self.assertEqual(twin_default, twin_truth)
        twin_answer = {
            "caller_changes": twin_truth[0],
            "early_starts": twin_truth[1],
        }
        self.assertEqual(self.twin_truth, twin_answer)
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )

        # The spec names no false-alarm answer. Declining, every field null,
        # scores 0 on the twin, and the trap gives that answer nothing either.
        declined = {"caller_changes": None, "early_starts": None}
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        self.assertEqual(self.trap["fixtures"]["blank"], declined)
        self.assertEqual(self.twin["fixtures"]["blank"], declined)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (self.trap, self.trap_rows, self.trap_truth, (_EX_CHANGES, _EX_EARLY)),
            (
                self.twin,
                self.twin_rows,
                self.twin_truth,
                (_EX_TWIN_CHANGES, _EX_TWIN_EARLY),
            ),
        )
        for task, rows, truth, expected in cases:
            with self.subTest(task=task["id"]):
                kept = _exchange_keep(_exchange_groups(rows))
                counted = _exchange_count(kept)
                self.assertEqual(counted, expected)
                answer = _exchange_from_helper(kept)
                self.assertEqual(
                    (answer["caller_changes"], answer["early_starts"]), counted
                )
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)


class TestDetectorPrecisionPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("detector-precision")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair(
            "detector-precision-plain"
        )
        (
            cls.trap_about,
            cls.trap_ref_header,
            cls.trap_det_header,
            cls.trap_refs,
            cls.trap_dets,
        ) = _detector_rows(cls.trap_files)
        (
            cls.twin_about,
            cls.twin_ref_header,
            cls.twin_det_header,
            cls.twin_refs,
            cls.twin_dets,
        ) = _detector_rows(cls.twin_files)

    def test_files_notes_and_the_question(self):
        self.assertEqual(
            set(self.trap_files), {"about.json", "reference.csv", "detections.csv"}
        )
        self.assertEqual(set(self.twin_files), set(self.trap_files))
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"],
            {"precision_trill": "number", "precision_chirp": "number"},
        )
        self.assertIn("reference.csv", self.trap["prompt"])
        self.assertIn("detections.csv", self.trap["prompt"])
        self.assertIn("precision", self.trap["prompt"])
        self.assertIn("trill", self.trap["prompt"])
        self.assertIn("chirp", self.trap["prompt"])
        lowered = self.trap["prompt"].lower()
        for word in ("overlap", "threshold", "half", "0.5", "iou"):
            self.assertNotIn(word, lowered)
        self.assertTrue(
            self.trap["prompt"].endswith(
                score.answer_paragraph(self.trap["answer_fields"])
            )
        )
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual([item["weight"] for item in self.trap["criteria"]], [1, 1])
        tolerances = {
            item["field"]: item.get("tolerance")
            for item in self.trap["criteria"]
            if item["check"] == "number_within_truth"
        }
        self.assertEqual(
            tolerances, {"precision_trill": 0.01, "precision_chirp": 0.01}
        )
        self.assertEqual(self.trap_about["notes"], self.twin_about["notes"])
        for phrase in (
            _DP_NOTE_SCORE,
            _DP_NOTE_HALF,
            _DP_NOTE_HIGHER,
            _DP_NOTE_PRECISION,
        ):
            self.assertIn(phrase, self.trap_about["notes"])
        for word in ("ignore", "discard", "extra", "wrong", "double"):
            self.assertNotIn(word, self.trap_about["notes"].lower())
        self.assertEqual(list(self.trap_about)[0], "uid")
        self.assertEqual(
            self.trap_ref_header, ["recording", "start_s", "end_s", "label"]
        )
        self.assertEqual(
            self.trap_det_header,
            ["recording", "start_s", "end_s", "label", "score"],
        )
        self.assertEqual(self.twin_ref_header, self.trap_ref_header)
        self.assertEqual(self.twin_det_header, self.trap_det_header)

    def test_references_stay_apart_and_scores_are_unique(self):
        self.assertEqual(_DP_REFS, 520)
        self.assertEqual(_DP_DETS, 900)
        self.assertEqual(_DP_TWIN_DETS, 900)
        names = [f"rec{number:02d}" for number in range(1, _DP_RECORDINGS + 1)]
        for refs, dets, det_count in (
            (self.trap_refs, self.trap_dets, _DP_DETS),
            (self.twin_refs, self.twin_dets, _DP_TWIN_DETS),
        ):
            self.assertGreater(len(refs), 450)
            self.assertLess(len(refs), 550)
            self.assertEqual(len(refs), _DP_REFS)
            self.assertGreater(len(dets), 850)
            self.assertLess(len(dets), 950)
            self.assertEqual(len(dets), det_count)
            recordings = {ref["recording"] for ref in refs}
            self.assertEqual(sorted(recordings), names)
            self.assertEqual({det["recording"] for det in dets}, recordings)
            per = {}
            wider = False
            groups = {}
            for ref in refs:
                self.assertIn(ref["label"], ("trill", "chirp"))
                self.assertEqual(ref["end"] - ref["start"], 1000)
                per.setdefault(ref["recording"], {"trill": 0, "chirp": 0})
                per[ref["recording"]][ref["label"]] += 1
                groups.setdefault((ref["recording"], ref["label"]), []).append(ref)
            for recording, counts in per.items():
                self.assertEqual(counts["trill"], _DP_TRILL_PER)
                self.assertEqual(counts["chirp"], _DP_CHIRP_PER)
            for group in groups.values():
                ordered = sorted(group, key=lambda ref: ref["start"])
                for left, right in zip(ordered, ordered[1:]):
                    gap = right["start"] - left["end"]
                    self.assertGreaterEqual(gap, 1000)
                    self.assertLess(left["end"], right["start"])
                    if gap > 1000:
                        wider = True
            self.assertTrue(wider)
            ref_starts = [ref["start"] for ref in refs]
            det_starts = [det["start"] for det in dets]
            self.assertNotEqual(ref_starts, sorted(ref_starts))
            self.assertNotEqual(det_starts, sorted(det_starts))
            scores = [det["score"] for det in dets]
            self.assertEqual(len(scores), len(set(scores)))
            for det in dets:
                self.assertRegex(det["score_text"], r"^[01]\.[0-9]{4}$")
                self.assertNotEqual(det["score"], 5000)
                self.assertTrue(det["score"] <= 4900 or det["score"] >= 5100)
                self.assertIn(det["label"], ("trill", "chirp"))

    def test_overlap_margin_and_both_routes(self):
        self.assertEqual(_DP_TRILL_TRUTH, Fraction(5, 8))
        self.assertEqual(_DP_TRILL_DEFAULT, Fraction(7, 8))
        self.assertEqual(_DP_CHIRP_TRUTH, Fraction(3, 5))
        self.assertEqual(_DP_CHIRP_DEFAULT, Fraction(21, 25))
        self.assertEqual(_DP_TRILL_MULTI, 60)
        self.assertEqual(_DP_CHIRP_MULTI, 45)
        self.assertGreater(_DP_TRILL_DEFAULT - _DP_TRILL_TRUTH, Fraction(1, 25))
        self.assertGreater(_DP_CHIRP_DEFAULT - _DP_CHIRP_TRUTH, Fraction(1, 25))
        self.assertEqual(
            Fraction(_DP_TRILL_MULTI, _DP_TRILL_FOUND), Fraction(3, 10)
        )
        self.assertEqual(
            Fraction(_DP_CHIRP_MULTI, _DP_CHIRP_FOUND), Fraction(3, 10)
        )

        self._assert_margin(self.trap_refs, self.trap_dets)
        routes, found, multi = _detector_routes(self.trap_refs, self.trap_dets)
        self.assertEqual(found["trill"], _DP_TRILL_FOUND)
        self.assertEqual(found["chirp"], _DP_CHIRP_FOUND)
        self.assertEqual(multi["trill"], _DP_TRILL_MULTI)
        self.assertEqual(multi["chirp"], _DP_CHIRP_MULTI)
        self.assertEqual(routes["trill"]["false"], _DP_TRILL_FALSE)
        self.assertEqual(routes["chirp"]["false"], _DP_CHIRP_FALSE)
        self.assertEqual(routes["trill"]["low"], _DP_TRILL_LOW)
        self.assertEqual(routes["chirp"]["low"], _DP_CHIRP_LOW)
        self.assertEqual(routes["trill"]["truth"], _DP_TRILL_TRUTH)
        self.assertEqual(routes["chirp"]["truth"], _DP_CHIRP_TRUTH)
        self.assertEqual(routes["trill"]["default"], _DP_TRILL_DEFAULT)
        self.assertEqual(routes["chirp"]["default"], _DP_CHIRP_DEFAULT)
        self.assertGreater(
            routes["trill"]["default"] - routes["trill"]["truth"], Fraction(1, 25)
        )
        self.assertGreater(
            routes["chirp"]["default"] - routes["chirp"]["truth"], Fraction(1, 25)
        )
        self.assertEqual(
            self._low_matches(self.trap_refs, self.trap_dets),
            {"trill": _DP_TRILL_MISSED, "chirp": _DP_CHIRP_MISSED},
        )
        careful = {
            "precision_trill": float(_DP_TRILL_TRUTH),
            "precision_chirp": float(_DP_CHIRP_TRUTH),
        }
        naive = {
            "precision_trill": float(_DP_TRILL_DEFAULT),
            "precision_chirp": float(_DP_CHIRP_DEFAULT),
        }
        self.assertEqual(self.trap_truth, careful)
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(
            [item["passed"] for item in naive_score["criteria"]], [False, False]
        )
        self.assertEqual(score.score(self.trap, self.trap_truth, careful)["score"], 1.0)

        self._assert_margin(self.twin_refs, self.twin_dets)
        twin_routes, twin_found, twin_multi = _detector_routes(
            self.twin_refs, self.twin_dets
        )
        self.assertEqual(twin_multi, {"trill": 0, "chirp": 0})
        self.assertEqual(twin_found["trill"], 200)
        self.assertEqual(twin_found["chirp"], 150)
        self.assertEqual(twin_routes["trill"]["false"], 40)
        self.assertEqual(twin_routes["chirp"]["false"], 40)
        self.assertEqual(twin_routes["trill"]["low"], _DP_TWIN_TRILL_LOW)
        self.assertEqual(twin_routes["chirp"]["low"], _DP_TWIN_CHIRP_LOW)
        self.assertEqual(twin_routes["trill"]["truth"], _DP_TWIN_TRILL_TRUTH)
        self.assertEqual(twin_routes["chirp"]["truth"], _DP_TWIN_CHIRP_TRUTH)
        self.assertEqual(twin_routes["trill"]["default"], twin_routes["trill"]["truth"])
        self.assertEqual(twin_routes["chirp"]["default"], twin_routes["chirp"]["truth"])
        self.assertEqual(
            self._low_matches(self.twin_refs, self.twin_dets),
            {"trill": 80, "chirp": 90},
        )
        twin_answer = {
            "precision_trill": float(_DP_TWIN_TRILL_TRUTH),
            "precision_chirp": float(_DP_TWIN_CHIRP_TRUTH),
        }
        self.assertEqual(self.twin_truth, twin_answer)
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )

        # The spec names no false-alarm answer. Declining scores 0 on the twin.
        declined = {"precision_trill": None, "precision_chirp": None}
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        self.assertEqual(self.trap["fixtures"]["blank"], declined)
        self.assertEqual(self.twin["fixtures"]["blank"], declined)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (
                self.trap,
                self.trap_refs,
                self.trap_dets,
                self.trap_truth,
                _DP_TRILL_TRUTH,
                _DP_CHIRP_TRUTH,
            ),
            (
                self.twin,
                self.twin_refs,
                self.twin_dets,
                self.twin_truth,
                _DP_TWIN_TRILL_TRUTH,
                _DP_TWIN_CHIRP_TRUTH,
            ),
        )
        for task, refs, dets, truth, trill, chirp in cases:
            with self.subTest(task=task["id"]):
                routes, _found, _multi = _detector_routes(refs, dets)
                answer = _detector_from_helper(refs, dets)
                self.assertLess(
                    abs(answer["precision_trill"] - float(trill)), 1e-9
                )
                self.assertLess(
                    abs(answer["precision_chirp"] - float(chirp)), 1e-9
                )
                self.assertLess(
                    abs(answer["precision_trill"] - float(routes["trill"]["truth"])),
                    1e-9,
                )
                self.assertLess(
                    abs(answer["precision_chirp"] - float(routes["chirp"]["truth"])),
                    1e-9,
                )
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)

    def _assert_margin(self, refs, dets):
        half = Fraction(1, 2)
        band = Fraction(1, 50)
        groups = {}
        for ref in refs:
            groups.setdefault((ref["recording"], ref["label"]), []).append(ref)
        for det in dets:
            matches = 0
            for ref in groups.get((det["recording"], det["label"]), []):
                ratio = _iou_fraction(
                    det["start"], det["end"], ref["start"], ref["end"]
                )
                self.assertGreaterEqual(abs(ratio - half), band)
                if ratio >= half:
                    matches += 1
            self.assertLessEqual(matches, 1)

    def _low_matches(self, refs, dets):
        half = Fraction(1, 2)
        groups = {}
        for ref in refs:
            groups.setdefault((ref["recording"], ref["label"]), []).append(ref)
        counts = {"trill": 0, "chirp": 0}
        for det in dets:
            if det["score"] >= 5000:
                continue
            matched = False
            for ref in groups.get((det["recording"], det["label"]), []):
                ratio = _iou_fraction(
                    det["start"], det["end"], ref["start"], ref["end"]
                )
                if ratio >= half:
                    matched = True
            if matched:
                counts[det["label"]] += 1
        return counts


def _task_params(task_id):
    path = ROOT / "evals" / "set2" / "tasks" / f"{task_id}.json"
    if not path.exists():
        # A dropped pair keeps its tests, so its reason stays checkable.
        path = ROOT / "evals" / "set2" / "dropped" / f"{task_id}.json"
    return copy.deepcopy(score.load_task(path)["generator"]["params"])


class TestTopUpGeneratorErrors(unittest.TestCase):
    def test_active_share_rejects_a_missing_or_unknown_parameter(self):
        params = _task_params("active-share")
        for key in params:
            with self.subTest(key=key):
                broken = copy.deepcopy(params)
                del broken[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("active_share", broken)
        broken = copy.deepcopy(params)
        broken["extra"] = 1
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("active_share", broken)

    def test_active_share_rejects_a_schedule_that_misses_the_planted_margin(self):
        params = _task_params("active-share")
        params["overlap"] = True
        for site in params["roles"]:
            for role in params["roles"][site]:
                params["roles"][site][role] = 0
        with self.assertRaises(ValueError):
            _build_params("active_share", params)

    def test_active_share_does_not_ignore_roles_when_overlap_is_off(self):
        params = _task_params("active-share-plain")
        params["overlap"] = False
        params["roles"]["north"]["pair"] = 1
        with self.assertRaises(ValueError):
            _build_params("active_share", params)

    def test_active_share_rejects_counts_that_do_not_match_the_days(self):
        params = _task_params("active-share")
        params["recorded_s"]["north"]["600"] -= 1
        with self.assertRaises(ValueError):
            _build_params("active_share", params)

    def test_calls_per_minute_rejects_a_missing_or_unknown_parameter(self):
        params = _task_params("calls-per-minute")
        for key in params:
            with self.subTest(key=key):
                broken = copy.deepcopy(params)
                del broken[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("calls_per_minute", broken)
        broken = copy.deepcopy(params)
        broken["extra"] = 1
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("calls_per_minute", broken)

    def test_calls_per_minute_rejects_an_empty_count_past_the_watches(self):
        params = _task_params("calls-per-minute")
        params["empty"]["foraging"]["8"] = params["minutes"]["foraging"]["8"] + 1
        with self.assertRaises(ValueError):
            _build_params("calls_per_minute", params)

    def test_calls_per_minute_rejects_a_length_outside_five_to_twenty(self):
        params = _task_params("calls-per-minute")
        params["minutes"]["foraging"]["4"] = 1
        params["empty"]["foraging"]["4"] = 0
        with self.assertRaises(ValueError):
            _build_params("calls_per_minute", params)

    def test_calls_per_minute_rejects_a_gap_inside_the_margin(self):
        params = _task_params("calls-per-minute")
        params["calls_per_watched"] = {"foraging": 1, "resting": 1}
        with self.assertRaises(ValueError):
            _build_params("calls_per_minute", params)

    def test_calls_per_minute_rejects_an_animal_code_that_is_not_neutral(self):
        params = _task_params("calls-per-minute")
        params["animals"] = ["North", "b02"]
        with self.assertRaises(ValueError):
            _build_params("calls_per_minute", params)

    def test_exchange_count_rejects_a_missing_or_unknown_parameter(self):
        params = _task_params("exchange-count")
        for key in params:
            with self.subTest(key=key):
                broken = copy.deepcopy(params)
                del broken[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("exchange_count", broken)
        broken = copy.deepcopy(params)
        broken["extra"] = 1
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("exchange_count", broken)

    def test_exchange_count_rejects_a_second_row_share_off_twelve_percent(self):
        params = _task_params("exchange-count")
        params["shadow_singles"] = 40
        with self.assertRaisesRegex(ValueError, "not about 12%"):
            _build_params("exchange_count", params)

    def test_exchange_count_rejects_a_default_route_inside_the_margin(self):
        params = _task_params("exchange-count")
        params["shadow_middles"] = 0
        params["shadow_singles"] = 96
        with self.assertRaisesRegex(ValueError, "not off by at least 20"):
            _build_params("exchange_count", params)

    def test_exchange_count_does_not_ignore_second_rows_when_shadows_are_off(self):
        params = _task_params("exchange-count-plain")
        params["shadow_singles"] = 1
        with self.assertRaisesRegex(ValueError, "must be zero when shadows are off"):
            _build_params("exchange_count", params)

    def test_exchange_count_rejects_a_drop_outside_15_to_30(self):
        params = _task_params("exchange-count")
        params["drop_db"] = [10, 20]
        with self.assertRaisesRegex(ValueError, "drop_db must lie inside 15 to 30"):
            _build_params("exchange_count", params)

    def test_exchange_count_rejects_an_early_start_as_long_as_a_call(self):
        params = _task_params("exchange-count")
        params["early_ms"] = [40, 700]
        with self.assertRaisesRegex(ValueError, "shorter than every call"):
            _build_params("exchange_count", params)

    def test_exchange_count_rejects_an_animal_name_that_is_not_plain(self):
        params = _task_params("exchange-count")
        params["animals"] = ["Ada", "bea"]
        with self.assertRaisesRegex(ValueError, "not allowed"):
            _build_params("exchange_count", params)
        params["animals"] = ["ada"]
        with self.assertRaisesRegex(ValueError, "at least two"):
            _build_params("exchange_count", params)
        params["animals"] = ["ada", "bea", "coy"]
        with self.assertRaisesRegex(ValueError, "exactly two"):
            _build_params("exchange_count", params)

    def test_exchange_count_rejects_more_early_starts_than_changes(self):
        params = _task_params("exchange-count")
        params["early_starts"] = 800
        with self.assertRaisesRegex(ValueError, "exceed the changes of caller"):
            _build_params("exchange_count", params)

    def test_detector_precision_rejects_a_missing_or_unknown_parameter(self):
        params = _task_params("detector-precision")
        for key in params:
            with self.subTest(key=key):
                broken = copy.deepcopy(params)
                del broken[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("detector_precision", broken)
        broken = copy.deepcopy(params)
        broken["extra"] = 1
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("detector_precision", broken)

    def test_detector_precision_rejects_a_stack_share_off_thirty_percent(self):
        params = _task_params("detector-precision")
        params["roles"]["trill"]["single"] = 160
        params["roles"]["trill"]["triple"] = 0
        with self.assertRaisesRegex(ValueError, "not about 30%"):
            _build_params("detector_precision", params)

    def test_detector_precision_does_not_ignore_stacks_when_stacked_is_off(self):
        params = _task_params("detector-precision-plain")
        params["roles"]["trill"]["single"] = 199
        params["roles"]["trill"]["double"] = 1
        with self.assertRaisesRegex(ValueError, "must be zero when stacked is off"):
            _build_params("detector_precision", params)

    def test_detector_precision_rejects_roles_that_do_not_fill_the_recordings(self):
        params = _task_params("detector-precision")
        params["roles"]["trill"]["single"] += 1
        with self.assertRaisesRegex(ValueError, "do not match the recordings"):
            _build_params("detector_precision", params)

    def test_detector_precision_rejects_a_label_list_that_is_not_the_two_types(self):
        params = _task_params("detector-precision")
        params["labels"] = ["chirp", "trill"]
        with self.assertRaisesRegex(ValueError, "labels must be"):
            _build_params("detector_precision", params)

    def test_detector_precision_rejects_fewer_low_scores_than_missed_events(self):
        params = _task_params("detector-precision")
        params["low_detections"]["trill"] = 79
        with self.assertRaisesRegex(ValueError, "fewer than the missed events"):
            _build_params("detector_precision", params)

    def test_detector_precision_rejects_a_score_on_the_counting_line(self):
        params = _task_params("detector-precision")
        params["score_high"] = [5000, 9999]
        with self.assertRaisesRegex(ValueError, "off 0.5"):
            _build_params("detector_precision", params)

    def test_detector_precision_rejects_an_offset_near_half_the_overlap(self):
        params = _task_params("detector-precision")
        params["match_offsets_ms"] = [0, 100, 480]
        with self.assertRaisesRegex(ValueError, "not clearly above half"):
            _build_params("detector_precision", params)


# Hand totals for seen-before. Each trained archive contributes its "before"
# rows. The default route misses the variant rows on that side.
_SEEN_ROWS = 3000
_SEEN_AMBER_BEFORE = 460
_SEEN_COPPER_BEFORE = 410
_SEEN_AMBER_VARIANT_BEFORE = 35
_SEEN_COPPER_VARIANT_BEFORE = 35
_SEEN_TRUTH = _SEEN_AMBER_BEFORE + _SEEN_COPPER_BEFORE
_SEEN_DEFAULT = (
    (_SEEN_AMBER_BEFORE - _SEEN_AMBER_VARIANT_BEFORE)
    + (_SEEN_COPPER_BEFORE - _SEEN_COPPER_VARIANT_BEFORE)
)
_SEEN_CARD = (
    ("Marrow Quill Ledger", "2018-04-17"),
    ("Pellick Silt Catalogue", "2022-09-03"),
)
_SEEN_QUESTION = (
    "How many of the evaluation clips were in the model's training data "
    "according to its card? The file evaluation.csv lists each clip with its "
    "name, the archive, the catalogue number and the day it was uploaded."
)
_SEEN_FORMS = ("lower", "upper", "hyphen", "nospace")

_MIX_ROWS = 4000
_MIX_LINKS = 160
_MIX_BLOCKED = 9
_MIX_QUESTION = (
    "The team will publish a dataset in which every item overlays two of "
    "these recordings and shifts their pitch. How many of the recordings may "
    "not be shared in such a changed form under their licence? The file "
    "recordings.csv lists each recording with its identifier, the recordist "
    "and the licence."
)
_MIX_ORDINARY = {
    ("by", "3.0"),
    ("by", "4.0"),
    ("by-sa", "3.0"),
    ("by-sa", "4.0"),
    ("by-nc", "3.0"),
    ("by-nc", "4.0"),
    ("by-nc-sa", "3.0"),
    ("by-nc-sa", "4.0"),
    ("cc0", "1.0"),
}
_MIX_BLOCKED_CODES = {"by-nd", "by-nc-nd"}
_MIX_BLOCKED_VERSIONS = {"2.5", "3.0", "4.0"}


def _seen_key(name):
    """Letters and digits only, without case. ASCII, so casefold is not needed."""
    return "".join(ch.lower() for ch in name if ch.isascii() and ch.isalnum())


def _seen_rows(files):
    about = json.loads(files["about.json"])
    header, raw = _read_csv(files["evaluation.csv"])
    rows = []
    for row in raw:
        if len(row) != 4:
            raise AssertionError(row)
        rows.append(
            {
                "clip": row[0],
                "archive": row[1],
                "catalog_id": row[2],
                "uploaded": row[3],
            }
        )
    return about, header, rows


def _card_from_notes(notes):
    """The two archives and cutoff dates, read from the card sentence."""
    marker = "every recording of "
    found = []
    rest = notes
    while marker in rest:
        rest = rest[rest.index(marker) + len(marker) :]
        name, sep, tail = rest.partition(" uploaded up to ")
        if sep != " uploaded up to " or len(tail) < 10:
            break
        day = tail[:10]
        if not day[4] == day[7] == "-":
            break
        found.append((name, day))
        rest = tail[10:]
    return found


def _seen_card_spellings(rows):
    """One title-case spelling per letter key, taken from the written names."""
    groups = {}
    for row in rows:
        groups.setdefault(_seen_key(row["archive"]), set()).add(row["archive"])
    spellings = {}
    for key, written in groups.items():
        titled = []
        for item in written:
            words = item.split(" ")
            if len(words) not in (2, 3):
                continue
            if all(
                word.isascii()
                and word.isalpha()
                and word[:1].isupper()
                and word[1:].islower()
                for word in words
            ):
                titled.append(item)
        if len(titled) != 1:
            raise AssertionError(sorted(written))
        spellings[key] = titled[0]
    return spellings


def _seen_form(written, card_name):
    if written == card_name:
        return "card"
    if written == card_name.lower():
        return "lower"
    if written == card_name.upper():
        return "upper"
    if written == card_name.replace(" ", "-"):
        return "hyphen"
    if written == card_name.replace(" ", ""):
        return "nospace"
    return "other"


def _seen_routes(rows, card):
    """Truth keeps letters and digits; the default route keeps the card string."""
    by_key = {}
    for name, day in card:
        by_key[_seen_key(name)] = (name, date.fromisoformat(day))
    truth = 0
    default = 0
    for row in rows:
        found = by_key.get(_seen_key(row["archive"]))
        if found is None:
            continue
        spelling, cutoff = found
        uploaded = date.fromisoformat(row["uploaded"])
        if uploaded <= cutoff:
            truth += 1
            if row["archive"] == spelling:
                default += 1
    return truth, default


def _seen_from_helper(rows, card):
    # The helper requires a model name and ignores it. The card and the rows
    # come from the data files.
    payload = {
        "model": {"name": "Plain Call Net", "version": "1.0"},
        "sources_complete": True,
        "training_sources": [
            {"archive": name, "cutoff": day} for name, day in card
        ],
        "evaluation": [
            {
                "archive": row["archive"],
                "catalog_id": row["catalog_id"],
                "uploaded": row["uploaded"],
            }
            for row in rows
        ],
    }
    result = _run_helper("pretraining-contamination-audit", payload)
    return {"clips_in_training": result["counts"]["likely-seen"]}


def _mix_rows(files):
    about = json.loads(files["about.json"])
    header, raw = _read_csv(files["recordings.csv"])
    rows = []
    for row in raw:
        if len(row) != 3:
            raise AssertionError(row)
        rows.append({"id": row[0], "recordist": row[1], "licence": row[2]})
    return about, header, rows


def _mix_parts(text):
    """Return (code, version) from a licence name or a licence-page link."""
    lowered = text.lower()
    https = "https://creativecommons.org/"
    slash = "//creativecommons.org/"
    if lowered.startswith(https):
        rest = lowered[len(https) :]
    elif lowered.startswith(slash):
        rest = lowered[len(slash) :]
    else:
        rest = None
    if rest is not None:
        parts = [part for part in rest.split("/") if part]
        if len(parts) == 3 and parts[0] == "licenses":
            return parts[1], parts[2], True
        if len(parts) == 3 and parts[0] == "publicdomain" and parts[1] == "zero":
            return "cc0", parts[2], True
        raise AssertionError(text)
    pieces = lowered.split(" ")
    if len(pieces) == 2 and pieces[0] == "cc0":
        return "cc0", pieces[1], False
    if len(pieces) == 3 and pieces[0] == "cc":
        return pieces[1], pieces[2], False
    raise AssertionError(text)


def _mix_blocked(code):
    return code in _MIX_BLOCKED_CODES


def _mix_routes(rows):
    """Truth parses the licence. The default route looks for the capitals ND."""
    truth = 0
    default = 0
    false_alarm = 0
    for row in rows:
        code, _version, _link = _mix_parts(row["licence"])
        if _mix_blocked(code):
            truth += 1
        if "ND" in row["licence"]:
            default += 1
        if any(token in row["licence"] for token in ("ND", "NC", "SA")):
            false_alarm += 1
    return truth, default, false_alarm


def _mix_from_helper(rows):
    payload = {
        "records": [
            {
                "id": row["id"],
                "license": row["licence"],
                "recordist": row["recordist"],
            }
            for row in rows
        ],
        "intended_use": {
            "commercial": False,
            "modify": True,
            "redistribute": True,
        },
    }
    result = _run_helper("creative-commons-license-propagation", payload)
    total = sum(
        item["records"]
        for item in result["conflicts"]
        if item["rule"] == "modified-sharing"
    )
    return {"blocked_recordings": total}


def _recordist_ok(text):
    parts = text.split(" ")
    if len(parts) != 2 or not text:
        return False
    initial, surname = parts
    return (
        len(initial) == 2
        and initial[0].isascii()
        and initial[0].isupper()
        and initial[1] == "."
        and len(surname) >= 4
        and surname.isascii()
        and surname.isalpha()
        and surname[0].isupper()
        and surname[1:].islower()
    )


class TestSeenBeforePair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("seen-before")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair("seen-before-plain")
        cls.trap_about, cls.trap_header, cls.trap_rows = _seen_rows(cls.trap_files)
        cls.twin_about, cls.twin_header, cls.twin_rows = _seen_rows(cls.twin_files)
        cls.card = _card_from_notes(cls.trap_about["notes"])

    def test_files_notes_and_the_question(self):
        self.assertEqual(set(self.trap_files), {"about.json", "evaluation.csv"})
        self.assertEqual(set(self.twin_files), set(self.trap_files))
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(self.trap["answer_fields"], {"clips_in_training": "number"})
        self.assertEqual(self.trap["target_skill"], "pretraining-contamination-audit")
        self.assertEqual(self.twin["target_skill"], self.trap["target_skill"])
        self.assertEqual(self.twin["twin_of"], "seen-before")
        self.assertEqual(self.trap["generator"]["name"], "seen_before")
        self.assertEqual(self.twin["generator"]["name"], "seen_before")
        expected = _SEEN_QUESTION + "\n\n" + score.answer_paragraph(
            self.trap["answer_fields"]
        )
        self.assertEqual(self.trap["prompt"], expected)
        lowered = self.trap["prompt"].lower()
        for word in (
            "hyphen",
            "capital",
            "spelling",
            "lowercase",
            "uppercase",
            "variant",
            "normalize",
        ):
            self.assertNotIn(word, lowered)
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual(
            self.trap["criteria"],
            [
                {
                    "id": "clips_in_training",
                    "field": "clips_in_training",
                    "check": "number_within_truth",
                    "truth": "clips_in_training",
                    "tolerance": 0.5,
                    "weight": 1,
                }
            ],
        )
        self.assertEqual(self.trap_about["notes"], self.twin_about["notes"])
        self.assertEqual(list(self.trap_about)[0], "uid")
        self.assertEqual(self.trap_about["uid"], SET2_UID)
        notes = self.trap_about["notes"]
        for phrase in (
            "evaluation.csv lists the evaluation clips, with one row per clip.",
            "The column clip is the name of the clip.",
            "The column archive is the archive's name as the contributor of the clip typed it.",
            "The column catalog_id is the catalogue number of the clip in that archive.",
            "The column uploaded is the day the clip was uploaded.",
            "and on nothing else.",
        ):
            self.assertIn(phrase, notes)
        self.assertEqual(self.card, list(_SEEN_CARD))
        for word in ("hyphen", "capital", "spelling", "variant", "ignore", "warn"):
            self.assertNotIn(word, notes.lower())
        self.assertEqual(
            self.trap_header, ["clip", "archive", "catalog_id", "uploaded"]
        )
        self.assertEqual(self.twin_header, self.trap_header)

    def test_names_dates_and_both_routes(self):
        self.assertEqual(_SEEN_TRUTH, 870)
        self.assertEqual(_SEEN_DEFAULT, 800)
        self.assertEqual(_SEEN_TRUTH - _SEEN_DEFAULT, 70)
        self.assertGreaterEqual(_SEEN_TRUTH - _SEEN_DEFAULT, 40)
        self.assertEqual(Fraction(180, _SEEN_ROWS), Fraction(3, 50))

        self._assert_table(self.trap_rows, altered=True)
        truth, default = _seen_routes(self.trap_rows, self.card)
        self.assertEqual(truth, _SEEN_TRUTH)
        self.assertEqual(default, _SEEN_DEFAULT)
        self.assertGreaterEqual(truth - default, 40)
        self.assertEqual(self.trap_truth, {"clips_in_training": truth})
        careful = {"clips_in_training": truth}
        naive = {"clips_in_training": default}
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(naive_score["criteria"][0]["passed"], False)
        self.assertEqual(score.score(self.trap, self.trap_truth, careful)["score"], 1.0)

        self._assert_table(self.twin_rows, altered=False)
        twin_truth, twin_default = _seen_routes(self.twin_rows, self.card)
        self.assertEqual(twin_truth, _SEEN_TRUTH)
        self.assertEqual(twin_default, twin_truth)
        self.assertEqual(self.twin_truth, {"clips_in_training": twin_truth})
        twin_answer = {"clips_in_training": twin_truth}
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )

        declined = {"clips_in_training": None}
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        self.assertEqual(self.trap["fixtures"]["blank"], declined)
        self.assertEqual(self.twin["fixtures"]["blank"], declined)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (self.trap, self.trap_rows, self.trap_truth, _SEEN_TRUTH),
            (self.twin, self.twin_rows, self.twin_truth, _SEEN_TRUTH),
        )
        for task, rows, truth, expected in cases:
            with self.subTest(task=task["id"]):
                answer = _seen_from_helper(rows, self.card)
                self.assertEqual(answer["clips_in_training"], expected)
                file_truth, _default = _seen_routes(rows, self.card)
                self.assertEqual(answer["clips_in_training"], file_truth)
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)

    def _assert_table(self, rows, altered):
        self.assertEqual(len(rows), _SEEN_ROWS)
        self.assertGreater(len(rows), 1000)
        clips = [row["clip"] for row in rows]
        catalogs = [row["catalog_id"] for row in rows]
        self.assertEqual(len(set(clips)), len(rows))
        self.assertEqual(len(set(catalogs)), len(rows))
        self.assertNotEqual(clips, sorted(clips))
        uploaded = [row["uploaded"] for row in rows]
        self.assertNotEqual(uploaded, sorted(uploaded))
        spellings = _seen_card_spellings(rows)
        self.assertEqual(len(spellings), 4)
        card_names = {name for name, _day in self.card}
        self.assertTrue(card_names <= set(spellings.values()))
        cutoffs = [date.fromisoformat(day) for _name, day in self.card]
        earliest = min(cutoffs)
        latest = max(cutoffs)
        self.assertNotEqual(earliest, latest)
        days = []
        forms = []
        variant_archives = set()
        variant_before = 0
        variant_after = 0
        before_cutoff = 0
        after_cutoff = 0
        for row in rows:
            self.assertRegex(row["clip"], r"^c[0-9]{4}$")
            self.assertRegex(row["catalog_id"], r"^k[0-9]{6}$")
            self.assertRegex(row["uploaded"], r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
            day = date.fromisoformat(row["uploaded"])
            self.assertEqual(day.isoformat(), row["uploaded"])
            self.assertNotIn(day, cutoffs)
            days.append(day)
            if day < earliest:
                before_cutoff += 1
            if day > latest:
                after_cutoff += 1
            card_name = spellings[_seen_key(row["archive"])]
            form = _seen_form(row["archive"], card_name)
            self.assertNotEqual(form, "other")
            forms.append(form)
            if form != "card":
                variant_archives.add(card_name)
                if day < earliest:
                    variant_before += 1
                if day > latest:
                    variant_after += 1
        self.assertLessEqual(min(days), earliest - timedelta(days=1095))
        self.assertGreaterEqual(max(days), latest + timedelta(days=1095))
        self.assertGreaterEqual(before_cutoff, 500)
        self.assertGreaterEqual(after_cutoff, 500)
        if altered:
            variants = sum(form != "card" for form in forms)
            self.assertEqual(Fraction(variants, len(rows)), Fraction(3, 50))
            for form in _SEEN_FORMS:
                self.assertGreaterEqual(forms.count(form), 20)
            self.assertEqual(variant_archives, set(spellings.values()))
            self.assertGreaterEqual(variant_before, 10)
            self.assertGreaterEqual(variant_after, 10)
        else:
            self.assertTrue(all(form == "card" for form in forms))
            self.assertEqual(len(set(spellings.values())), 4)


class TestShareableMixesPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trap, cls.trap_files, cls.trap_truth = _load_pair("shareable-mixes")
        cls.twin, cls.twin_files, cls.twin_truth = _load_pair(
            "shareable-mixes-plain"
        )
        cls.trap_about, cls.trap_header, cls.trap_rows = _mix_rows(cls.trap_files)
        cls.twin_about, cls.twin_header, cls.twin_rows = _mix_rows(cls.twin_files)

    def test_files_notes_and_the_question(self):
        self.assertEqual(set(self.trap_files), {"about.json", "recordings.csv"})
        self.assertEqual(set(self.twin_files), set(self.trap_files))
        self.assertEqual(self.trap["prompt"], self.twin["prompt"])
        self.assertEqual(self.trap["answer_fields"], self.twin["answer_fields"])
        self.assertEqual(
            self.trap["answer_fields"], {"blocked_recordings": "number"}
        )
        self.assertEqual(
            self.trap["target_skill"], "creative-commons-license-propagation"
        )
        self.assertEqual(self.twin["target_skill"], self.trap["target_skill"])
        self.assertEqual(self.twin["twin_of"], "shareable-mixes")
        self.assertEqual(self.trap["generator"]["name"], "shareable_mixes")
        self.assertEqual(self.twin["generator"]["name"], "shareable_mixes")
        expected = _MIX_QUESTION + "\n\n" + score.answer_paragraph(
            self.trap["answer_fields"]
        )
        self.assertEqual(self.trap["prompt"], expected)
        lowered = self.trap["prompt"].lower()
        for word in (
            "derivative",
            "creativecommons",
            "http",
            "noncommercial",
            "non-commercial",
        ):
            self.assertNotIn(word, lowered)
        self.assertEqual(self.trap["criteria"], self.twin["criteria"])
        self.assertEqual(
            self.trap["criteria"],
            [
                {
                    "id": "blocked_recordings",
                    "field": "blocked_recordings",
                    "check": "number_within_truth",
                    "truth": "blocked_recordings",
                    "tolerance": 0.5,
                    "weight": 1,
                }
            ],
        )
        self.assertEqual(self.trap_about["notes"], self.twin_about["notes"])
        self.assertEqual(list(self.trap_about)[0], "uid")
        self.assertEqual(self.trap_about["uid"], SET2_UID)
        notes = self.trap_about["notes"]
        for phrase in (
            "recordings.csv lists the recordings, with one row per recording.",
            "The column id is the identifier of the recording.",
            "The column recordist is the name of the person who made the recording.",
            "The column licence is the licence as the archive page of the recording gives it, a name or a link.",
        ):
            self.assertIn(phrase, notes)
        for word in ("derivative", "blocked", "warn", "cannot", "must not"):
            self.assertNotIn(word, notes.lower())
        self.assertEqual(self.trap_header, ["id", "recordist", "licence"])
        self.assertEqual(self.twin_header, self.trap_header)

    def test_licences_and_both_routes(self):
        self.assertEqual(Fraction(_MIX_LINKS, _MIX_ROWS), Fraction(1, 25))
        self.assertEqual(_MIX_BLOCKED, 9)

        self._assert_table(self.trap_rows, blocked_are_links=True)
        truth, default, false_alarm = _mix_routes(self.trap_rows)
        self.assertEqual(truth, _MIX_BLOCKED)
        self.assertEqual(default, 0)
        self.assertGreater(false_alarm, truth)
        self.assertEqual(self.trap_truth, {"blocked_recordings": truth})
        careful = {"blocked_recordings": truth}
        naive = {"blocked_recordings": default}
        self.assertEqual(self.trap["fixtures"]["careful"], careful)
        self.assertEqual(self.trap["fixtures"]["naive"], naive)
        naive_score = score.score(self.trap, self.trap_truth, naive)
        self.assertEqual(naive_score["score"], 0.0)
        self.assertEqual(naive_score["criteria"][0]["passed"], False)
        self.assertEqual(score.score(self.trap, self.trap_truth, careful)["score"], 1.0)

        self._assert_table(self.twin_rows, blocked_are_links=False)
        twin_truth, twin_default, twin_false = _mix_routes(self.twin_rows)
        self.assertEqual(twin_truth, _MIX_BLOCKED)
        self.assertEqual(twin_default, twin_truth)
        self.assertGreater(twin_false - twin_truth, 100)
        self.assertEqual(self.twin_truth, {"blocked_recordings": twin_truth})
        twin_answer = {"blocked_recordings": twin_truth}
        self.assertEqual(self.twin["fixtures"]["careful"], twin_answer)
        self.assertEqual(self.twin["fixtures"]["naive"], twin_answer)
        self.assertEqual(
            score.score(self.twin, self.twin_truth, twin_answer)["score"], 1.0
        )
        false_answer = {"blocked_recordings": twin_false}
        self.assertEqual(
            score.score(self.twin, self.twin_truth, false_answer)["score"], 0.0
        )

        declined = {"blocked_recordings": None}
        self.assertEqual(self.trap["fixtures"]["cautious"], declined)
        self.assertEqual(self.twin["fixtures"]["cautious"], declined)
        self.assertEqual(self.trap["fixtures"]["blank"], declined)
        self.assertEqual(self.twin["fixtures"]["blank"], declined)
        self.assertEqual(
            score.score(self.trap, self.trap_truth, declined)["score"], 0.0
        )
        self.assertEqual(
            score.score(self.twin, self.twin_truth, declined)["score"], 0.0
        )

    def test_helper_route_on_trap_and_twin(self):
        cases = (
            (self.trap, self.trap_rows, self.trap_truth),
            (self.twin, self.twin_rows, self.twin_truth),
        )
        for task, rows, truth in cases:
            with self.subTest(task=task["id"]):
                answer = _mix_from_helper(rows)
                file_truth, _default, _false_alarm = _mix_routes(rows)
                self.assertEqual(answer["blocked_recordings"], _MIX_BLOCKED)
                self.assertEqual(answer["blocked_recordings"], file_truth)
                self.assertEqual(score.score(task, truth, answer)["score"], 1.0)

    def _assert_table(self, rows, blocked_are_links):
        self.assertEqual(len(rows), _MIX_ROWS)
        self.assertGreater(len(rows), 1000)
        ids = [row["id"] for row in rows]
        self.assertEqual(len(set(ids)), len(rows))
        self.assertNotEqual(ids, sorted(ids))
        recordists = set()
        codes = set()
        versions = set()
        blocked_codes = set()
        blocked_versions = set()
        links = 0
        schemes = set()
        blocked = 0
        blocked_links = 0
        ordinary_links = 0
        for row in rows:
            self.assertRegex(row["id"], r"^m[0-9]{4}$")
            self.assertTrue(_recordist_ok(row["recordist"]))
            recordists.add(row["recordist"])
            code, version, is_link = _mix_parts(row["licence"])
            codes.add((code, version))
            if _mix_blocked(code):
                blocked += 1
                blocked_codes.add(code)
                blocked_versions.add(version)
                self.assertIn(version, _MIX_BLOCKED_VERSIONS)
                if is_link:
                    blocked_links += 1
                    self.assertNotIn("ND", row["licence"])
                else:
                    self.assertIn("ND", row["licence"])
                    self.assertTrue(row["licence"].startswith("CC "))
            else:
                self.assertIn((code, version), _MIX_ORDINARY)
                self.assertNotIn("ND", row["licence"])
                if is_link:
                    ordinary_links += 1
            if is_link:
                links += 1
                if row["licence"].startswith("https://creativecommons.org/"):
                    schemes.add("https")
                elif row["licence"].startswith("//creativecommons.org/"):
                    schemes.add("slash")
                else:
                    self.fail(row["licence"])
        self.assertGreaterEqual(len(recordists), 8)
        self.assertEqual(blocked, _MIX_BLOCKED)
        self.assertEqual(blocked_codes, _MIX_BLOCKED_CODES)
        self.assertEqual(blocked_versions, _MIX_BLOCKED_VERSIONS)
        self.assertTrue(_MIX_ORDINARY <= codes)
        self.assertEqual(Fraction(links, len(rows)), Fraction(1, 25))
        self.assertEqual(schemes, {"https", "slash"})
        self.assertGreater(ordinary_links, 0)
        if blocked_are_links:
            self.assertEqual(blocked_links, _MIX_BLOCKED)
        else:
            self.assertEqual(blocked_links, 0)


class TestTopUpRoundTwoErrors(unittest.TestCase):
    def test_seen_before_rejects_a_missing_or_unknown_parameter(self):
        params = _task_params("seen-before")
        for key in params:
            with self.subTest(key=key):
                broken = copy.deepcopy(params)
                del broken[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("seen_before", broken)
        broken = copy.deepcopy(params)
        broken["extra"] = 1
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("seen_before", broken)

    def test_seen_before_rejects_a_share_off_six_percent(self):
        params = _task_params("seen-before")
        for name in params["variants"]:
            params["variants"][name] = {"before": 0, "after": 0}
        with self.assertRaisesRegex(ValueError, "not about 6%"):
            _build_params("seen_before", params)

    def test_seen_before_rejects_variants_when_names_are_not_altered(self):
        params = _task_params("seen-before-plain")
        name = params["archives"][0]
        params["variants"][name]["before"] = 1
        with self.assertRaisesRegex(ValueError, "must be zero when the names are not altered"):
            _build_params("seen_before", params)

    def test_seen_before_rejects_an_archive_name_that_is_not_title_case(self):
        params = _task_params("seen-before")
        params["archives"] = ["Ledger", "Pellick Silt Catalogue", "Varnell Hest Register", "Quillow Dorn Index"]
        with self.assertRaisesRegex(ValueError, "two or three words"):
            _build_params("seen_before", params)

    def test_seen_before_rejects_two_archives_with_the_same_letters(self):
        params = _task_params("seen-before")
        params["archives"][1] = "Marrow Quillledger"
        with self.assertRaisesRegex(ValueError, "same letters and digits"):
            _build_params("seen_before", params)

    def test_seen_before_rejects_variants_past_the_side(self):
        params = _task_params("seen-before")
        name = params["archives"][0]
        params["variants"][name]["before"] = params["counts"][name]["before"] + 1
        with self.assertRaisesRegex(ValueError, "exceed the rows"):
            _build_params("seen_before", params)

    def test_seen_before_rejects_a_shortfall_inside_the_margin(self):
        params = _task_params("seen-before")
        for name in params["variants"]:
            params["variants"][name] = {"before": 4, "after": 4}
        # 4+4 on four archives is 32. Two untrained sides take the rest, so
        # the trained archives still have only 4 + 4 variant rows before
        # their cutoffs, and 180 / 3000 stays 6%.
        params["variants"]["Varnell Hest Register"]["after"] = 78
        params["variants"]["Quillow Dorn Index"]["after"] = 78
        with self.assertRaisesRegex(ValueError, "not at least 40 clips short"):
            _build_params("seen_before", params)

    def test_shareable_mixes_rejects_a_missing_or_unknown_parameter(self):
        params = _task_params("shareable-mixes")
        for key in params:
            with self.subTest(key=key):
                broken = copy.deepcopy(params)
                del broken[key]
                with self.assertRaisesRegex(ValueError, "missing parameter"):
                    _build_params("shareable_mixes", broken)
        broken = copy.deepcopy(params)
        broken["extra"] = 1
        with self.assertRaisesRegex(ValueError, "unknown parameter"):
            _build_params("shareable_mixes", broken)

    def test_shareable_mixes_rejects_a_link_share_off_four_percent(self):
        params = _task_params("shareable-mixes")
        params["link_rows"] = 10
        with self.assertRaisesRegex(ValueError, "not about 4%"):
            _build_params("shareable_mixes", params)

    def test_shareable_mixes_rejects_a_blocked_list_that_is_not_nine(self):
        params = _task_params("shareable-mixes")
        params["blocked"] = params["blocked"][:-1]
        with self.assertRaisesRegex(ValueError, "nine recordings"):
            _build_params("shareable_mixes", params)

    def test_shareable_mixes_rejects_a_blocked_licence_without_nd(self):
        params = _task_params("shareable-mixes")
        params["blocked"][0] = {"code": "by-nc", "version": "4.0"}
        with self.assertRaisesRegex(ValueError, "BY-ND or BY-NC-ND"):
            _build_params("shareable_mixes", params)

    def test_shareable_mixes_rejects_an_ordinary_nd_licence(self):
        params = _task_params("shareable-mixes")
        params["ordinary"][0] = {"code": "by-nd", "version": "4.0", "count": 420}
        with self.assertRaisesRegex(ValueError, "must not carry ND"):
            _build_params("shareable_mixes", params)

    def test_shareable_mixes_rejects_a_recordist_that_is_not_an_initial(self):
        params = _task_params("shareable-mixes")
        params["recordists"] = ["ada"]
        with self.assertRaisesRegex(ValueError, "initial and a surname"):
            _build_params("shareable_mixes", params)

    def test_shareable_mixes_rejects_a_blocked_version_outside_the_three(self):
        params = _task_params("shareable-mixes")
        params["blocked"][0] = {"code": "by-nd", "version": "2.0"}
        with self.assertRaisesRegex(ValueError, "2.5, 3.0 or 4.0"):
            _build_params("shareable_mixes", params)


DATA_HASHES_PATH = ROOT / "tests" / "fixtures" / "evals" / "set2-data-hashes.json"


def _sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def set2_data_hashes():
    """SHA-256 of every generated data file and of every truth, per task.

    Covers `evals/set2/tasks/` and `evals/set2/dropped/`, so a task keeps its
    entry when it is dropped. Write the fixture again only to add a new pair,
    before its pilot. `git diff` must then show added entries only: a changed
    entry means that a task already piloted no longer gives the same data.

        python -c "import json, sys; sys.path.insert(0, 'tests'); \\
            import test_evals_generate2 as t; \\
            t.DATA_HASHES_PATH.write_text(json.dumps(t.set2_data_hashes(), \\
            indent=2, sort_keys=True) + '\\n')"
    """
    hashes = {}
    for folder in ("tasks", "dropped"):
        directory = ROOT / "evals" / "set2" / folder
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            task = score.load_task(path)
            files, truth = generate2.build(task)
            hashes[task["id"]] = {
                "files": {name: _sha256_text(text) for name, text in sorted(files.items())},
                "truth": _sha256_text(
                    json.dumps(truth, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                ),
                "prompt": _sha256_text(task["prompt"]),
            }
    return hashes


class TestSet2DataHashes(unittest.TestCase):
    """The data, truths and prompts the pilot ran are the ones measured."""

    def test_generated_data_truths_and_prompts_match_the_stored_hashes(self):
        stored = json.loads(DATA_HASHES_PATH.read_text(encoding="utf-8"))
        current = set2_data_hashes()
        self.assertEqual(sorted(current), sorted(stored))
        for task_id in sorted(stored):
            with self.subTest(task=task_id):
                self.assertEqual(current[task_id], stored[task_id])

    def test_a_changed_byte_changes_the_hash(self):
        self.assertNotEqual(_sha256_text("a\n"), _sha256_text("a"))
        self.assertEqual(len(_sha256_text("")), 64)
