import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import build_catalog, read_frontmatter, read_utf8  # noqa: E402
from checks import check_template_rules  # noqa: E402

CASES = json.loads(read_utf8(ROOT / "tests/cases.json"))

# Skill, taxon file in examples/, output field, independently derived value.
FIELD_EXAMPLES = [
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
]


def run(name, **kwargs):
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))["analyze"](kwargs)


def published_markdown(root):
    # Local notes, virtual environments and nested worktrees are not published.
    # Untracked Markdown under docs/ and skills/ is still checked, by design.
    return [
        root / "README.md",
        root / "CONTRIBUTING.md",
        *sorted((root / "docs").glob("**/*.md")),
        *sorted((root / "skills").glob("**/*.md")),
    ]


def broken_links(files):
    broken = []
    for file in files:
        try:
            text = read_utf8(file)
        except ValueError as error:
            broken.append(f"{file}: {error}")
            continue
        for link in re.findall(r"\]\(([^)]+)\)", text):
            if link.startswith("https://"):
                continue
            path = link.partition("#")[0]
            if path and not (file.parent / path).exists():
                broken.append(f"{file}: {link}")
    return broken


class SkillTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(set(CASES), {p.parent.name for p in SKILLS.glob("*/SKILL.md")})

    def test_suite_imports_from_another_directory(self):
        # Discovery imports every test module; -k then runs one cheap test, so
        # this test does not start itself again. The pattern ends at the name:
        # a bare word would also select every test whose name contains it.
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover"]
                + ["-s", str(ROOT / "tests"), "-k", "*.SkillTests.test_inventory"],
                cwd=folder,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)

    def test_published_links_resolve(self):
        self.assertEqual(broken_links(published_markdown(ROOT)), [])

    def test_links_only_in_published_markdown(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            published = {
                "README.md": "[ok](docs/guide.md) [web](https://example.org/x)",
                "CONTRIBUTING.md": "[ok](README.md)",
                "docs/guide.md": "[ok](../README.md)",
                "docs/plans/plan.md": "[ok](../guide.md)",
                "skills/one/SKILL.md": "[broken](missing.md)",
            }
            unpublished = {
                "NOTES.md": "[broken](missing.md)",
                ".claude/worktrees/copy/README.md": "[broken](missing.md)",
            }
            for name, text in {**published, **unpublished}.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            files = published_markdown(root)
            self.assertEqual(
                sorted(f.relative_to(root).as_posix() for f in files),
                sorted(published),
            )
            self.assertEqual(
                broken_links(files), [f"{root / 'skills/one/SKILL.md'}: missing.md"]
            )

    def test_link_fragments(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.md"
            page.write_text("[self](#section) [ok](page.md#a)", encoding="utf-8")
            self.assertEqual(broken_links([page]), [])
            page.write_text("[self](#section) [broken](no.md#a)", encoding="utf-8")
            self.assertEqual(broken_links([page]), [f"{page}: no.md#a"])

    def test_non_https_link_must_resolve(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.md"
            page.write_text(
                "[web](https://example.org) [plain](http://example.org)",
                encoding="utf-8",
            )
            self.assertEqual(broken_links([page]), [f"{page}: http://example.org"])

    def test_page_that_is_not_utf_8(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.md"
            page.write_bytes("Rüppell's warbler".encode("cp1252"))
            problems = broken_links([page])
            self.assertEqual(len(problems), 1, problems)
            self.assertIn(f"{page}: page.md is not UTF-8: ", problems[0])

    def test_stated_python_is_lowest_tested(self):
        # Plans under docs/plans/ quote older versions and are not scanned.
        files = [ROOT / "README.md", *sorted(SKILLS.glob("**/*.md"))]
        text = "\n".join(read_utf8(file) for file in files)
        workflow = read_utf8(ROOT / ".github/workflows/test.yml")
        matrix = re.search(r"^\s*python: \[(.*)\]$", workflow, re.MULTILINE)
        # Compare minor versions as numbers: as text, 3.9 sorts after 3.10.
        tested = [int(minor) for minor in re.findall(r"'3\.(\d+)'", matrix[1])]
        stated = {int(minor) for minor in re.findall(r"Python 3\.(\d+)\+", text)}
        self.assertEqual(stated, {min(tested)})

    def test_field_examples(self):
        for name, taxon, key, want in FIELD_EXAMPLES:
            with self.subTest(skill=name):
                data = json.loads(read_utf8(ROOT / f"examples/{taxon}.json"))
                self.assertEqual(run(name, **data)[key], want)

    def test_cross_taxon_status_matches_field_examples(self):
        claimed = {
            skill["name"]
            for skill in build_catalog(ROOT)
            if skill["status"] == "cross-taxon-example"
        }
        # A skill may have examples from several taxa, so the names are a set.
        self.assertEqual(claimed, {row[0] for row in FIELD_EXAMPLES})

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
        front = read_frontmatter(read_utf8(path / "SKILL.md"))
        self.assertEqual(front["name"], name)
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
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

        compare(out, json.loads(read_utf8(path / "examples/output.json")))
        self.assertEqual(
            check_template_rules(path, front["metadata"], out, set(CASES)), []
        )
        with self.assertRaises((KeyError, ValueError)):
            run(name)

    return test


for name in CASES:
    setattr(SkillTests, "test_" + name.replace("-", "_"), example(name))
