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
CASES = json.loads((ROOT / "tests/cases.json").read_text())
sys.path.insert(0, str(ROOT / "tools"))

from catalog import read_frontmatter  # noqa: E402
from checks import check_outcome, check_sources, check_template_v2  # noqa: E402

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
        for link in re.findall(r"\]\(([^)]+)\)", file.read_text()):
            if link.startswith("https://"):
                continue
            path = link.partition("#")[0]
            if path and not (file.parent / path).exists():
                broken.append(f"{file}: {link}")
    return broken


def stated_python(files):
    return {
        int(minor)
        for file in files
        for minor in re.findall(r"Python 3\.(\d+)\+", file.read_text())
    }


def ci_python(workflow):
    # Compare minor versions as numbers: as text, 3.9 sorts after 3.10.
    matrix = re.search(r"^\s*python: \[(.*)\]$", workflow, re.MULTILINE)
    return [int(minor) for minor in re.findall(r"'3\.(\d+)'", matrix[1])]


class SkillTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(set(CASES), {p.parent.name for p in SKILLS.glob("*/SKILL.md")})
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
                (root / name).write_text(text)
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
            page.write_text("[self](#section) [ok](page.md#section)")
            self.assertEqual(broken_links([page]), [])
            page.write_text("[self](#section) [broken](missing.md#section)")
            self.assertEqual(broken_links([page]), [f"{page}: missing.md#section"])

    def test_non_https_link_must_resolve(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.md"
            page.write_text("[web](https://example.org) [plain](http://example.org)")
            self.assertEqual(broken_links([page]), [f"{page}: http://example.org"])

    def test_stated_python_is_lowest_tested(self):
        # Plans under docs/plans/ quote older versions and are not scanned.
        files = [ROOT / "README.md", *sorted(SKILLS.glob("**/*.md"))]
        workflow = (ROOT / ".github/workflows/test.yml").read_text()
        self.assertEqual(stated_python(files), {min(ci_python(workflow))})

    def test_python_version_readers(self):
        self.assertEqual(ci_python("  python: ['3.13', '3.9', '3.10']\n"), [13, 9, 10])
        with tempfile.TemporaryDirectory() as folder:
            one, two = Path(folder) / "one.md", Path(folder) / "two.md"
            one.write_text("Needs Python 3.11+ here. Tested on Python 3.13.")
            two.write_text("Needs Python 3.9+.")
            self.assertEqual(stated_python([one]), {11})
            self.assertEqual(stated_python([one, two]), {9, 11})

    def test_field_examples(self):
        for name, taxon, key, want in FIELD_EXAMPLES:
            with self.subTest(skill=name):
                data = json.loads((ROOT / f"examples/{taxon}.json").read_text())
                self.assertEqual(run(name, **data)[key], want)

    def test_cross_taxon_status_matches_field_examples(self):
        claimed = []
        for name in CASES:
            front = read_frontmatter((SKILLS / name / "SKILL.md").read_text())
            if front.get("metadata", {}).get("status") == "cross-taxon-example":
                claimed.append(name)
        self.assertEqual(sorted(claimed), sorted(row[0] for row in FIELD_EXAMPLES))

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
        front = read_frontmatter((path / "SKILL.md").read_text())
        self.assertEqual(front["name"], name)
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
        self.assertTrue(0 < len(front["description"]) <= 1024)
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
        if front["metadata"]["template"] == "2":
            self.assertEqual(check_template_v2(path, set(CASES)), [])
            sources = (path / "references/sources.md").read_text()
            status = front["metadata"]["status"]
            self.assertEqual(check_sources(name, sources, status), [])
            self.assertEqual(check_outcome(name, out), [])
        with self.assertRaises((KeyError, ValueError)):
            run(name)

    return test


for name in CASES:
    setattr(SkillTests, "test_" + name.replace("-", "_"), example(name))
