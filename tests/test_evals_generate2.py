"""Tests for the set-2 generator module.

Pair tests load the task files under evals/set2/tasks/. The build and hash
tests register a tiny generator of their own and use a temporary folder.
"""

import hashlib
import io
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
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
    path = ROOT / "evals" / "set2" / "tasks" / f"{task_id}.json"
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

    def test_call_snr_rejects_a_window_mean_that_does_not_exceed_background(self):
        for call, background in ((4, 4), (3, 4)):
            with self.subTest(call=call, background=background):
                with self.assertRaises(ValueError):
                    _build_params(
                        "call_snr",
                        _call_params(call_power=call, background_power=background),
                    )
