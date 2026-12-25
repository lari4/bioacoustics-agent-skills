import json
import re
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
CASES = json.loads((ROOT / "tests/cases.json").read_text())


def run(name, **kwargs):
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))["analyze"](kwargs)


class SkillTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(CASES), 27)
        self.assertEqual(set(CASES), {p.parent.name for p in SKILLS.glob("*/SKILL.md")})
        catalog = (ROOT / "README.md").read_text()
        for name in CASES:
            self.assertIn(f"(skills/{name}/SKILL.md)", catalog)
        for file in ROOT.rglob("*.md"):
            for path in re.findall(r"\]\(([^)]+)\)", file.read_text()):
                if not path.startswith("https://"):
                    self.assertTrue((file.parent / path).exists(), path)

    def test_field_examples(self):
        for name, taxon, key, want in [
            ("turn-taking-analysis", "whales", "gaps_s", [-0.25, 0.5]),
            (
                "soundscape-analysis",
                "frogs",
                "fraction",
                {"pond-west": 1 / 3, "pond-east": 0.5},
            ),
            ("acoustic-feature-extraction", "bats", "centroid_hz", 40000),
            (
                "bird-vocalization-segmentation",
                "insects",
                "intervals_s",
                [[0.002, 0.006], [0.01, 0.014]],
            ),
        ]:
            data = json.loads((ROOT / f"examples/{taxon}.json").read_text())
            self.assertEqual(run(name, **data)[key], want)

    def test_guards(self):
        for name, data in [
            ("acoustic-feature-extraction", dict(hz=[2, 3], power=[0, 0])),
            ("perch-embeddings", dict(query=[0, 0], references={"A": [1, 1]})),
            ("permutation-testing", dict(differences=[1] * 19)),
            ("multiple-testing-control", dict(p=[1.1], method="bh", alpha=0.05)),
            (
                "compositionality-testing",
                dict(train=[["a", "b"]], test=[["a", "b", 0, 1, 2]]),
            ),
            ("turn-taking-analysis", dict(events=[["a", 2, 3], ["b", 1, 2]])),
        ]:
            with self.assertRaises(ValueError):
                run(name, **data)

    def test_boundaries(self):
        self.assertIsNone(
            run("acoustic-noise-control", total=1, background=2)["snr_db"]
        )
        self.assertEqual(
            run("sequence-grammar-analysis", bouts=[["a"], ["b"]])["transitions"], 0
        )
        self.assertEqual(
            run("permutation-testing", differences=[0, 0])["p_two_sided"], 1
        )
        self.assertEqual(
            run(
                "multiple-testing-control",
                p=[0.04, 0.01, 0.03],
                method="bh",
                alpha=0.05,
            )["adjusted"],
            [0.04, 0.03, 0.04],
        )
        self.assertEqual(
            run(
                "bird-vocalization-segmentation",
                scores=[0.8, 0.4],
                hop=0.1,
                on=0.8,
                off=0.4,
                minimum=0.2,
            )["intervals_s"],
            [[0, 0.2]],
        )
        self.assertAlmostEqual(
            run("vocal-repertoire-discovery", labels=["a", "a", "b"], depth=2)[
                "expected_types"
            ],
            5 / 3,
        )


def example(name):
    def test(self):
        path = SKILLS / name
        text = (path / "SKILL.md").read_text()
        self.assertTrue(text.startswith(f"---\nname: {name}\n"))
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
        self.assertTrue(0 < len(json.loads(text.splitlines()[2][13:])) <= 1024)
        self.assertEqual(
            (path / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes()
        )
        out = json.loads(
            subprocess.check_output(
                [sys.executable, "-I", "scripts/analyze.py", "examples/input.json"],
                cwd=path,
            )
        )
        key, expected = CASES[name]
        self.assertEqual(out[key], expected)

        def compare(a, b):
            if isinstance(b, dict):
                self.assertEqual(set(a), set(b))
                for k in b:
                    compare(a[k], b[k])
            elif isinstance(b, list):
                self.assertEqual(len(a), len(b))
                for x, y in zip(a, b):
                    compare(x, y)
            elif isinstance(b, float):
                self.assertAlmostEqual(a, b, places=9)
            else:
                self.assertEqual(a, b)

        compare(out, json.loads((path / "examples/output.json").read_text()))
        with self.assertRaises((KeyError, ValueError)):
            run(name)

    return test


for name in CASES:
    setattr(SkillTests, "test_" + name.replace("-", "_"), example(name))
