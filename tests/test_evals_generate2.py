"""Tests for the set-2 generator module.

The generator table starts empty. These tests register a tiny generator of
their own and build task files in a temporary folder. No set-2 task file
lives in the repository yet.
"""

import hashlib
import io
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import generate2  # noqa: E402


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
