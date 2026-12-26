import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from catalog import (  # noqa: E402
    END,
    START,
    build_catalog,
    generate,
    read_frontmatter,
    read_utf8,
    render_readme,
    write_files,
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

    def test_plain_words(self):
        front = read_frontmatter(
            page(*BASE[:2], "license: Apache-2.0 or later", "metadata:", "  a_b: nan")
        )
        self.assertEqual(front["license"], "Apache-2.0 or later")
        self.assertEqual(front["metadata"], {"a_b": "nan"})

    def test_quoted_value_that_is_not_plain(self):
        for value in ["2", "true", "MIT: see LICENSE", "a # b", "'a'"]:
            with self.subTest(value=value):
                front = read_frontmatter(
                    page(*BASE[:2], f"license: {json.dumps(value)}")
                )
                self.assertEqual(front["license"], value)

    def test_spaces_around_a_value(self):
        front = read_frontmatter(page("name:  demo ", "   ", *BASE[1:]))
        self.assertEqual(front["name"], "demo")

    def test_rejected(self):
        meta = [*BASE, "metadata:"]
        for label, text, message in [
            ("no opening", "\n".join([*BASE, "---"]), "missing opening ---"),
            ("empty file", "", "missing opening ---"),
            ("no closing", "\n".join(["---", *BASE]), "missing closing ---"),
            ("no name", page(*BASE[1:]), "missing name"),
            ("no description", page(BASE[0], BASE[2]), "missing description"),
            ("unknown key", page(*BASE, "version: x"), "unknown key: version"),
            ("same key", page(*BASE, "name: again"), "duplicate key: name"),
            (
                "same block",
                page("metadata:", "  status: a", *BASE, "metadata:", "  status: b"),
                "duplicate key: metadata",
            ),
            (
                "same nested key",
                page(*meta, "  status: a", "  status: b"),
                "duplicate key: metadata.status",
            ),
            ("no colon", page(*BASE, "stray"), "expected 'key: value': 'stray'"),
            ("no space", page("name:demo", *BASE[1:]), "expected 'key: value'"),
            ("list item", page(*meta, "  - a: b"), "expected 'key: value'"),
            ("quoted key", page('"name": demo', *BASE[1:]), "expected 'key: value'"),
            ("tab indent", page(*meta, "\tstatus: a"), "tab character"),
            ("tab in value", page("name: de\tmo", *BASE[1:]), "tab character"),
            ("comment", page(*BASE, "# note: x"), "comment line"),
            (
                "nested comment",
                page(*meta, "  # note: x", "  status: a"),
                "comment line",
            ),
            (
                "too deep",
                page(*meta, "  status: a", "    deep: b"),
                "unexpected indentation",
            ),
            (
                "block in metadata",
                page(*meta, "  status:", "    deep: b"),
                "missing value: metadata.status",
            ),
            (
                "indent outside metadata",
                page(*BASE, "  status: a"),
                "unexpected indentation",
            ),
            (
                "indent after metadata",
                page("metadata:", "  status: a", *BASE, "  b: c"),
                "unexpected indentation",
            ),
            ("empty block at the end", page(*meta), "empty metadata"),
            ("empty block at the start", page("metadata:", *BASE), "empty metadata"),
            (
                "inline metadata",
                page(*BASE, "metadata: {}"),
                "metadata must be a block",
            ),
            ("no value", page("name:", *BASE[1:]), "missing value: name"),
            (
                "quotes around nothing",
                page(*BASE[:2], 'license: ""'),
                "empty value: license",
            ),
            (
                "quotes around nothing in metadata",
                page(*meta, '  status: ""'),
                "empty value: metadata.status",
            ),
            (
                "quotes around spaces",
                page(*meta, '  status: "  "'),
                "empty value: metadata.status",
            ),
            (
                "quotes around an escaped space",
                page(*BASE[:2], r'license: "\t"'),
                "empty value: license",
            ),
            (
                "empty description",
                page("name: demo", 'description: ""'),
                "empty value: description",
            ),
            (
                "open quote in metadata",
                page(*meta, '  template: "1'),
                "metadata.template is not a valid JSON string",
            ),
        ]:
            with self.subTest(label):
                self.assert_rejected(text, message)

    def test_description_not_json_string(self):
        for value in ["Do a thing.", '"open', "'single'", "5", '["a"]', '"a" b']:
            with self.subTest(value=value):
                self.assert_rejected(
                    page("name: demo", f"description: {value}"),
                    "description is not a valid JSON string",
                )

    def test_half_of_a_surrogate_pair(self):
        front = read_frontmatter(page(BASE[0], r'description: "A \ud83d\ude00."'))
        self.assertEqual(front["description"], "A \U0001f600.")
        for value in [r'"A \ud83d."', r'"A \ude00."', r'"A \ude00\ud83d."']:
            with self.subTest(value=value):
                message = f"has half of a surrogate pair: {re.escape(value)}"
                self.assert_rejected(
                    page(BASE[0], f"description: {value}"), f"description {message}"
                )
                self.assert_rejected(
                    page(*BASE, "metadata:", f"  status: {value}"),
                    f"metadata.status {message}",
                )

    def test_bare_value_that_yaml_reads_differently(self):
        for value in [
            "2",
            "-1",
            "1.5",
            "1e3",
            "0x1F",
            ".inf",
            "true",
            "No",
            "null",
            "~",
            "MIT: see LICENSE",
            "MIT # c",
            "@x",
            "*a",
            "'MIT'",
            "[a]",
            "a  b",
        ]:
            with self.subTest(value=value):
                message = f"must be quoted: {re.escape(value)}"
                self.assert_rejected(
                    page(*BASE[:2], f"license: {value}"), f"license {message}"
                )
                self.assert_rejected(
                    page(*BASE, "metadata:", f"  template: {value}"),
                    f"metadata.template {message}",
                )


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

    def assert_build_fails(self, pages, message, cases=None):
        with self.assertRaisesRegex(ValueError, message):
            self.build(pages, cases)

    def assert_render_fails(self, readme, message):
        with self.assertRaisesRegex(ValueError, message):
            render_readme(readme, [])

    def run_entry_point(self):
        (self.root / "tools").mkdir()
        script = shutil.copy(ROOT / "tools/catalog.py", self.root / "tools")
        return subprocess.run([sys.executable, script], capture_output=True, text=True)

    def contents(self):
        files = [path for path in self.root.rglob("*") if path.is_file()]
        return {path: path.read_bytes() for path in files}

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

    def test_case_without_a_skill_is_left_out(self):
        skills = self.build({"demo": skill_page("demo")}, cases=["gone", "demo"])
        self.assertEqual([skill["name"] for skill in skills], ["demo"])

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
            {"demo": skill_page("demo")}, "demo: missing from tests/cases.json", []
        )

    def test_unreadable_frontmatter_names_the_skill(self):
        self.assert_build_fails(
            {"demo": page(*BASE, "# c")}, "^demo: frontmatter: comment line"
        )

    def test_file_that_is_not_utf_8(self):
        for name, message in [
            ("skills/demo/SKILL.md", "^demo: SKILL.md is not UTF-8: "),
            ("README.md", "^README.md is not UTF-8: "),
            ("tests/cases.json", "^cases.json is not UTF-8: "),
        ]:
            with self.subTest(file=name):
                self.write_tree({"demo": skill_page("demo")})
                with (self.root / name).open("ab") as file:
                    file.write("Rüppell's warbler\n".encode("cp1252"))
                with self.assertRaisesRegex(ValueError, message):
                    generate(self.root)

    def test_missing_metadata(self):
        self.assert_build_fails(
            {"demo": page(*BASE)}, "demo: missing metadata.category"
        )
        for key in ("category", "status", "template"):
            with self.subTest(key=key):
                self.assert_build_fails(
                    {"demo": skill_page("demo", **{key: None})},
                    f"demo: missing metadata.{key}",
                )

    def test_unknown_category(self):
        self.assert_build_fails(
            {"demo": skill_page("demo", category="botany")},
            "demo: unknown metadata.category: botany; use one of: bioacoustics, ",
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

| Skill | What it does |
| --- | --- |
| [skill-0](skills/skill-0/SKILL.md) | Do a thing. |
| [skill-1](skills/skill-1/SKILL.md) | Do more. |

## Research quality · 1

| Skill | What it does |
| --- | --- |
| [skill-2](skills/skill-2/SKILL.md) | Do a thing. |

""",
        )

    def test_data_readiness_category(self):
        skills = self.build({"demo": skill_page("demo", category="data-readiness")})
        self.assertEqual(skills[0]["category"], "data-readiness")

    def test_data_readiness_section_is_last(self):
        # The skills are written in the reverse of the README order, so the
        # order of the sections comes from the categories and not from the cases.
        text = self.render(
            {"category": "data-readiness"},
            {"category": "research-quality"},
            {"category": "animal-communication"},
            {},
        )
        section = text.split(START)[1].split(END)[0]
        self.assertEqual(
            re.findall(r"^## (.+) · \d+$", section, re.MULTILINE),
            [
                "Bioacoustics",
                "Animal communication",
                "Research quality",
                "Data readiness",
            ],
        )
        self.assertTrue(
            section.endswith(
                """
## Data readiness · 1

| Skill | What it does |
| --- | --- |
| [skill-0](skills/skill-0/SKILL.md) | Do a thing. |

"""
            )
        )

    def test_data_readiness_title_needs_a_skill(self):
        text = self.render(
            {}, {"category": "animal-communication"}, {"category": "research-quality"}
        )
        self.assertIn("## Research quality · 1", text)
        self.assertNotIn("Data readiness", text)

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
        self.assertIn(
            "| Do a \\| b \\| c. |", self.render({"summary": "Do a | b | c."})
        )

    def test_marker_in_a_summary(self):
        for marker in (START, END):
            with self.subTest(marker=marker):
                with self.assertRaisesRegex(
                    ValueError, f"skill-1: the summary contains {marker}"
                ):
                    self.render({}, {"summary": f"Do {marker}."})

    def test_readme_sources_pending(self):
        self.assertNotIn("ources pending", self.render({}))
        text = self.render({}, {"status": "sources-pending", "template": "2"})
        self.assertIn("| [skill-0](skills/skill-0/SKILL.md) | ", text)
        self.assertIn("| [skill-1](skills/skill-1/SKILL.md) (sources pending) | ", text)
        self.assertEqual(text.count("\nSources pending: "), 1)

    def test_readme_headline_errors(self):
        headline = "**9 portable skills"
        self.assert_render_fails(
            README.replace(headline, "**Skills"), "expected one headline .*, found 0"
        )
        self.assert_render_fails(
            f"{README}\n{headline}**\n", "expected one headline .*, found 2"
        )

    def test_readme_count_inside_a_line_is_kept(self):
        line = "It once had **5 portable skills**.\n"
        text = self.render({}, readme=README + line)
        self.assertIn("**1 portable skills for", text)
        self.assertTrue(text.endswith(line))

    def test_readme_marker_errors(self):
        for marker in (START, END):
            with self.subTest(marker=marker):
                self.assert_render_fails(
                    README.replace(marker, ""), f"expected one {marker}, found 0"
                )
                self.assert_render_fails(
                    README + marker, f"expected one {marker}, found 2"
                )
        swapped = README.replace(START, "x").replace(END, START).replace("x", END)
        self.assert_render_fails(swapped, f"{END} is above {START}")

    def test_entry_point_writes_both_files(self):
        self.write_tree({"demo": skill_page("demo")})
        expected = generate(self.root)
        before = set(self.contents())
        result = self.run_entry_point()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            set(self.contents()) - before,
            {self.root / "skills/catalog.json", self.root / "tools/catalog.py"},
        )
        self.assertEqual(set(expected), {"skills/catalog.json", "README.md"})
        for name, text in expected.items():
            # Bytes, so that line endings are compared too.
            self.assertEqual((self.root / name).read_bytes(), text.encode("utf-8"))

    def test_entry_point_failure_changes_no_file(self):
        self.write_tree({"demo": skill_page("demo", "Do a \ud83d thing.")})
        (self.root / "skills/catalog.json").write_text("old", encoding="utf-8")
        before = self.contents()
        result = self.run_entry_point()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ValueError: demo: frontmatter: description has", result.stderr)
        after = self.contents()
        self.assertEqual({path: after[path] for path in before}, before)

    def test_failed_write_changes_no_file(self):
        def fail_halfway(path, data):
            with path.open("wb") as file:
                file.write(data[: len(data) // 2])
            if path.name.startswith("b"):
                raise OSError("disk full")

        for name in ("a.txt", "b.txt"):
            (self.root / name).write_text("old", encoding="utf-8")
        before = self.contents()
        with self.assertRaises(UnicodeEncodeError):
            write_files(self.root, {"a.txt": "new", "b.txt": "\ud83d"})
        self.assertEqual(self.contents(), before)
        with mock.patch.object(Path, "write_bytes", fail_halfway):
            with self.assertRaisesRegex(OSError, "disk full"):
                write_files(self.root, {"a.txt": "new", "b.txt": "new"})
        self.assertEqual(self.contents(), before)

    def test_committed_files_are_current(self):
        for name, text in generate(ROOT).items():
            with self.subTest(file=name):
                self.assertEqual(
                    read_utf8(ROOT / name),
                    text,
                    f"{name} is stale, run python3 tools/catalog.py",
                )
