import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import read_frontmatter  # noqa: E402

BASE = ["name: demo", 'description: "Do a thing."', "license: MIT"]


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


if __name__ == "__main__":
    unittest.main()
