import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import (  # noqa: E402
    END,
    START,
    build_catalog,
    generate,
    read_frontmatter,
    render_readme,
)

BASE = ["name: demo", 'description: "Do a thing."', "license: MIT"]
README = f"""# Skills

**9 portable skills for sounds.**

{START}
old table
{END}

## Verification
"""


def page(*lines):
    return "\n".join(["---", *lines, "---", "", "# Demo", ""])


class FrontmatterTests(unittest.TestCase):
    def assert_rejected(self, text, message):
        with self.assertRaisesRegex(ValueError, message):
            read_frontmatter(text)

    def test_three_keys(self):
        self.assertEqual(
            read_frontmatter(page(*BASE)),
            {"name": "demo", "description": "Do a thing.", "license": "MIT"},
        )

    def test_metadata_map(self):
        front = read_frontmatter(
            page(*BASE, "metadata:", "  category: bioacoustics", "  status: checked")
        )
        self.assertEqual(
            front["metadata"], {"category": "bioacoustics", "status": "checked"}
        )

    def test_key_order_is_free(self):
        front = read_frontmatter(page("metadata:", "  status: checked", *BASE))
        self.assertEqual(front["metadata"], {"status": "checked"})
        self.assertEqual(front["name"], "demo")

    def test_description_punctuation(self):
        front = read_frontmatter(
            page("name: demo", r'description: "Say \"hi\": once (use other)."')
        )
        self.assertEqual(front["description"], 'Say "hi": once (use other).')

    def test_quoted_metadata_value(self):
        front = read_frontmatter(page(*BASE, "metadata:", '  template: "1"'))
        self.assertEqual(front["metadata"], {"template": "1"})

    def test_blank_lines(self):
        front = read_frontmatter(
            page("", *BASE, "", "metadata:", "", "  status: checked", "")
        )
        self.assertEqual(front["name"], "demo")
        self.assertEqual(front["metadata"], {"status": "checked"})

    def test_body_is_ignored(self):
        text = page(*BASE) + "\tnot frontmatter\n---\n# heading\n"
        self.assertEqual(read_frontmatter(text)["name"], "demo")

    def test_missing_opening(self):
        self.assert_rejected("\n".join([*BASE, "---"]), "missing opening ---")
        self.assert_rejected("", "missing opening ---")

    def test_missing_closing(self):
        self.assert_rejected("\n".join(["---", *BASE]), "missing closing ---")

    def test_missing_name(self):
        self.assert_rejected(page(*BASE[1:]), "missing name")

    def test_missing_description(self):
        self.assert_rejected(page(BASE[0], BASE[2]), "missing description")

    def test_unknown_key(self):
        self.assert_rejected(page(*BASE, "version: x"), "unknown key: version")

    def test_duplicate_key(self):
        self.assert_rejected(page(*BASE, "name: again"), "duplicate key: name")
        self.assert_rejected(
            page("metadata:", "  status: a", *BASE, "metadata:", "  status: b"),
            "duplicate key: metadata",
        )

    def test_duplicate_metadata_key(self):
        self.assert_rejected(
            page(*BASE, "metadata:", "  status: a", "  status: b"),
            "duplicate key: metadata.status",
        )

    def test_line_without_colon(self):
        self.assert_rejected(page(*BASE, "stray"), "expected 'key: value': 'stray'")
        self.assert_rejected(page("name:demo", *BASE[1:]), "expected 'key: value'")

    def test_tab(self):
        self.assert_rejected(page(*BASE, "metadata:", "\tstatus: a"), "tab character")

    def test_comment(self):
        self.assert_rejected(page(*BASE, "# note: x"), "comment line")
        self.assert_rejected(
            page(*BASE, "metadata:", "  # note: x", "  status: a"), "comment line"
        )

    def test_description_not_json_string(self):
        for value in ["Do a thing.", '"open', "'single'", "5", '["a"]', '"a" b']:
            with self.subTest(value=value):
                self.assert_rejected(
                    page("name: demo", f"description: {value}"),
                    "description is not a valid JSON string",
                )

    def test_metadata_value_not_json_string(self):
        self.assert_rejected(
            page(*BASE, "metadata:", '  template: "1'),
            "metadata.template is not a valid JSON string",
        )

    def test_nested_too_deep(self):
        self.assert_rejected(
            page(*BASE, "metadata:", "  status: a", "    deep: b"),
            "unexpected indentation",
        )
        self.assert_rejected(
            page(*BASE, "metadata:", "  status:", "    deep: b"),
            "missing value: metadata.status",
        )

    def test_indentation_outside_metadata(self):
        self.assert_rejected(page(*BASE, "  status: a"), "unexpected indentation")

    def test_empty_metadata(self):
        self.assert_rejected(page(*BASE, "metadata:"), "empty metadata")
        self.assert_rejected(page("metadata:", *BASE), "empty metadata")

    def test_inline_metadata(self):
        self.assert_rejected(page(*BASE, "metadata: {}"), "metadata must be a block")

    def test_missing_value(self):
        self.assert_rejected(page("name:", *BASE[1:]), "missing value: name")

    def test_bare_number_in_metadata(self):
        for value in ["2", "-1", "1.5", "1e3"]:
            with self.subTest(value=value):
                self.assert_rejected(
                    page(*BASE, "metadata:", f"  template: {value}"),
                    "metadata.template must be quoted",
                )

    def test_real_skills(self):
        files = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(files)
        for file in files:
            with self.subTest(skill=file.parent.name):
                front = read_frontmatter(file.read_text(encoding="utf-8"))
                self.assertEqual(front["name"], file.parent.name)

    def test_suite_imports_from_another_directory(self):
        # Discovery imports every test module; -k then runs one cheap test, so
        # this test does not start itself again.
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover"]
                + ["-s", str(ROOT / "tests"), "-k", "test_three_keys"],
                cwd=folder,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)


def skill_page(name, summary="Do a thing.", **changes):
    metadata = {"category": "bioacoustics", "status": "checked", "template": "1"}
    metadata.update(changes)
    description = f"{summary} Use when asked. Not for more (use other)."
    lines = [f"  {k}: {json.dumps(v)}" for k, v in metadata.items() if v is not None]
    return page(
        f"name: {name}", f"description: {json.dumps(description)}", "metadata:", *lines
    )


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write_tree(self, pages, cases=None):
        """Write skills given as name to page; cases default to the same order."""
        files = {f"skills/{name}/SKILL.md": text for name, text in pages.items()}
        files["tests/cases.json"] = json.dumps(
            {name: ["count", 1] for name in (pages if cases is None else cases)}
        )
        files["README.md"] = README
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")

    def build(self, pages, cases=None):
        self.write_tree(pages, cases)
        return build_catalog(self.root)

    def render(self, *pages, readme=README):
        names = [f"skill-{number}" for number in range(len(pages))]
        skills = self.build(
            {name: skill_page(name, **page) for name, page in zip(names, pages)}
        )
        return render_readme(readme, skills)

    def assert_build_fails(self, message, pages, cases=None):
        with self.assertRaisesRegex(ValueError, message):
            self.build(pages, cases)

    def assert_render_fails(self, message, readme):
        with self.assertRaisesRegex(ValueError, message):
            render_readme(readme, [])

    def test_catalog_fields(self):
        self.assertEqual(
            self.build({"demo": skill_page("demo", "Do it: once.")}),
            [
                {
                    "name": "demo",
                    "summary": "Do it: once.",
                    "description": "Do it: once. Use when asked. "
                    "Not for more (use other).",
                    "category": "bioacoustics",
                    "status": "checked",
                    "template": "1",
                    "path": "skills/demo/SKILL.md",
                }
            ],
        )

    def test_catalog_order(self):
        # Category order first, then the order of tests/cases.json.
        pages = {
            "a": skill_page("a", category="research-quality"),
            "b": skill_page("b"),
            "c": skill_page("c"),
        }
        skills = self.build(pages, cases=["a", "c", "b"])
        self.assertEqual([skill["name"] for skill in skills], ["c", "b", "a"])

    def test_catalog_file_format(self):
        self.write_tree({"demo": skill_page("demo", "Do it – once.")})
        text = generate(self.root)["skills/catalog.json"]
        self.assertTrue(
            text.startswith('{\n  "skills": [\n    {\n      "name": "demo"')
        )
        self.assertTrue(text.endswith("}\n"))
        self.assertIn("Do it – once.", text)
        self.assertEqual(json.loads(text), {"skills": build_catalog(self.root)})

    def test_skill_missing_from_cases(self):
        self.assert_build_fails(
            "demo: missing from tests/cases.json", {"demo": skill_page("demo")}, []
        )

    def test_missing_metadata(self):
        self.assert_build_fails(
            "demo: missing metadata.category", {"demo": page(*BASE)}
        )
        for key in ("category", "status", "template"):
            with self.subTest(key=key):
                self.assert_build_fails(
                    f"demo: missing metadata.{key}",
                    {"demo": skill_page("demo", **{key: None})},
                )

    def test_unknown_category(self):
        self.assert_build_fails(
            "demo: unknown category: botany",
            {"demo": skill_page("demo", category="botany")},
        )

    def test_readme_section(self):
        text = self.render(
            {}, {"summary": "Do more."}, {"category": "research-quality"}
        )
        section = text.split(START)[1].split(END)[0]
        self.assertEqual(
            section,
            """

## Bioacoustics · 2

| Skill | When to use it |
| --- | --- |
| [skill-0](skills/skill-0/SKILL.md) | Do a thing. |
| [skill-1](skills/skill-1/SKILL.md) | Do more. |

## Research quality · 1

| Skill | When to use it |
| --- | --- |
| [skill-2](skills/skill-2/SKILL.md) | Do a thing. |

""",
        )

    def test_readme_outside_markers(self):
        text = self.render({}, {})
        self.assertEqual(
            text.split(START)[0],
            README.split(START)[0].replace("**9 portable", "**2 portable"),
        )
        self.assertEqual(text.split(END)[1], README.split(END)[1])

    def test_readme_is_stable(self):
        text = self.render({})
        self.assertEqual(render_readme(text, build_catalog(self.root)), text)

    def test_readme_pipe_is_escaped(self):
        self.assertIn("| Do a \\| b. |", self.render({"summary": "Do a | b."}))

    def test_readme_sources_pending(self):
        self.assertNotIn("ources pending", self.render({}))
        text = self.render({}, {"status": "sources-pending", "template": "2"})
        self.assertIn("| [skill-0](skills/skill-0/SKILL.md) | ", text)
        self.assertIn("| [skill-1](skills/skill-1/SKILL.md) (sources pending) | ", text)
        self.assertEqual(text.count("\nSources pending: "), 1)

    def test_readme_headline_errors(self):
        headline = "**9 portable skills"
        self.assert_render_fails(
            "expected one headline .*, found 0", README.replace(headline, "**Skills")
        )
        self.assert_render_fails(
            "expected one headline .*, found 2", f"{README}\n{headline}**\n"
        )

    def test_readme_marker_errors(self):
        for marker in (START, END):
            with self.subTest(marker=marker):
                self.assert_render_fails(
                    f"expected one {marker}, found 0", README.replace(marker, "")
                )
                self.assert_render_fails(
                    f"expected one {marker}, found 2", README + marker
                )
        swapped = README.replace(START, "x").replace(END, START).replace("x", END)
        self.assert_render_fails(f"{END} is above {START}", swapped)

    def test_entry_point_writes_both_files(self):
        self.write_tree({"demo": skill_page("demo")})
        (self.root / "tools").mkdir()
        script = shutil.copy(ROOT / "tools/catalog.py", self.root / "tools")
        expected = generate(self.root)
        subprocess.run([sys.executable, script], check=True, capture_output=True)
        self.assertEqual(set(expected), {"skills/catalog.json", "README.md"})
        for name, text in expected.items():
            self.assertEqual((self.root / name).read_text(encoding="utf-8"), text)

    def test_committed_files_are_current(self):
        for name, text in generate(ROOT).items():
            with self.subTest(file=name):
                self.assertEqual(
                    (ROOT / name).read_text(encoding="utf-8"),
                    text,
                    f"{name} is stale, run python3 tools/catalog.py",
                )


if __name__ == "__main__":
    unittest.main()
