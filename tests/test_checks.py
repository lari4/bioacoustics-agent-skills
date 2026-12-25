import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import CATEGORIES, STATUSES, TEMPLATES, read_frontmatter  # noqa: E402
from checks import check_description, check_metadata, check_offline  # noqa: E402

NAMES = {"demo", "other", "third"}
SUMMARY = "Do a thing."
TRIGGERS = "Use when doing it or asking how."
POINTER = "Not for another thing (use other)."
METADATA = {"category": "bioacoustics", "status": "checked", "template": "1"}


class ProblemTests(unittest.TestCase):
    def assert_problem(self, problems, message):
        self.assertEqual(len(problems), 1, problems)
        self.assertRegex(problems[0], "^demo: ")
        self.assertIn(message, problems[0])


class DescriptionTests(ProblemTests):
    def check(self, *parts):
        return check_description("demo", " ".join(parts), NAMES)

    def test_one_pointer(self):
        self.assertEqual(self.check(SUMMARY, TRIGGERS, POINTER), [])

    def test_two_pointers(self):
        pointers = "Not for one thing (use other) or a second (big) one (use third)."
        self.assertEqual(self.check(SUMMARY, TRIGGERS, pointers), [])

    def test_summary_without_period(self):
        self.assert_problem(
            self.check("Do a thing", TRIGGERS, POINTER),
            "summary must end with a period",
        )

    def test_triggers_without_period(self):
        self.assert_problem(
            self.check(SUMMARY, "Use when doing it", POINTER),
            "'Use when' part must end with a period",
        )

    def test_missing_use_when(self):
        self.assert_problem(
            self.check(SUMMARY, POINTER), "expected one ' Use when ', found 0"
        )
        self.assert_problem(
            self.check(TRIGGERS, POINTER), "expected one ' Use when ', found 0"
        )

    def test_two_use_when(self):
        self.assert_problem(
            self.check(SUMMARY, TRIGGERS, TRIGGERS, POINTER),
            "expected one ' Use when ', found 2",
        )

    def test_missing_not_for(self):
        self.assert_problem(
            self.check(SUMMARY, TRIGGERS),
            "expected one ' Not for ' after ' Use when ', found 0",
        )

    def test_not_for_before_use_when(self):
        self.assert_problem(
            self.check(SUMMARY, POINTER, TRIGGERS),
            "expected one ' Not for ' after ' Use when ', found 0",
        )

    def test_two_not_for(self):
        self.assert_problem(
            self.check(SUMMARY, TRIGGERS, POINTER, POINTER),
            "expected one ' Not for ' after ' Use when ', found 2",
        )

    def test_no_pointer(self):
        self.assert_problem(
            self.check(SUMMARY, TRIGGERS, "Not for another thing."),
            "no '(use <skill>)'",
        )

    def test_malformed_pointers(self):
        for tail in [
            "Not for another thing (use other)",
            "Not for another thing (use other). See also more.",
            "Not for one thing (use other), a second (use third).",
            "Not for one thing (use other) or (use third).",
            "Not for  (use other).",
        ]:
            with self.subTest(tail=tail):
                self.assert_problem(
                    self.check(SUMMARY, TRIGGERS, tail), "'Not for' part must read"
                )

    def test_unknown_pointer(self):
        self.assert_problem(
            self.check(SUMMARY, TRIGGERS, "Not for another thing (use missing)."),
            "pointer to an unknown skill: missing",
        )

    def test_self_pointer(self):
        self.assert_problem(
            self.check(SUMMARY, TRIGGERS, "Not for another thing (use demo)."),
            "pointer to itself",
        )

    def test_every_pointer_is_checked(self):
        problems = self.check(
            SUMMARY, TRIGGERS, "Not for one (use missing) or two (use demo)."
        )
        self.assertEqual(len(problems), 2, problems)

    def test_length(self):
        rest = f" {TRIGGERS} {POINTER}"
        longest = "x" * (400 - len(rest) - 1) + "." + rest
        self.assertEqual(len(longest), 400)
        self.assertEqual(self.check(longest), [])
        self.assert_problem(
            self.check("x" + longest), "has 401 characters, at most 400"
        )


class MetadataTests(ProblemTests):
    def check(self, **changes):
        metadata = {**METADATA, **changes}
        return check_metadata(
            "demo", {key: value for key, value in metadata.items() if value is not None}
        )

    def test_valid(self):
        self.assertEqual(self.check(), [])
        self.assertEqual(self.check(status="sources-pending", template="2"), [])

    def test_missing_key(self):
        for key in METADATA:
            with self.subTest(key=key):
                self.assert_problem(
                    self.check(**{key: None}), f"missing metadata.{key}"
                )

    def test_unknown_value(self):
        for key, value in [
            ("category", "botany"),
            ("status", "done"),
            ("status", "validated"),
            ("template", "3"),
        ]:
            with self.subTest(key=key, value=value):
                self.assert_problem(
                    self.check(**{key: value}), f"unknown metadata.{key}: {value}"
                )

    def test_sources_pending_needs_template_2(self):
        self.assert_problem(
            self.check(status="sources-pending"),
            "sources-pending is only for template 2",
        )

    def test_vocabularies(self):
        self.assertEqual(
            list(CATEGORIES),
            ["bioacoustics", "animal-communication", "research-quality"],
        )
        self.assertEqual(
            set(STATUSES), {"checked", "cross-taxon-example", "sources-pending"}
        )
        self.assertEqual(set(TEMPLATES), {"1", "2"})


class OfflineTests(ProblemTests):
    def check(self, source):
        return check_offline("demo", source)

    def test_allowed_modules(self):
        for module in (
            "bisect cmath collections csv datetime decimal fractions functools heapq "
            "io itertools json math operator pathlib random re statistics string sys"
        ).split():
            with self.subTest(module=module):
                self.assertEqual(self.check(f"import {module}"), [])

    def test_allowed_source(self):
        for source in [
            "",
            "import math as m",
            "import json, sys",
            "from collections import Counter as C",
            "from collections.abc import Mapping",
            'import re\nre.compile("x")',
            "evaluate(1)",
        ]:
            with self.subTest(source=source):
                self.assertEqual(self.check(source), [])

    def test_module_outside_allowlist(self):
        for source, module in [
            ("import socket", "socket"),
            ("from urllib import request", "urllib"),
            ("from urllib.request import urlopen", "urllib.request"),
            ("import os", "os"),
            ("import os.path", "os.path"),
            ("import numpy as np", "numpy"),
            ("import json, subprocess", "subprocess"),
            ("import mathematics", "mathematics"),
            ("def f():\n    import http.client", "http.client"),
        ]:
            with self.subTest(source=source):
                self.assert_problem(
                    self.check(source), f"module outside the allowlist: {module}"
                )

    def test_every_import_is_checked(self):
        problems = self.check("import os, socket\nimport importlib")
        self.assertEqual(len(problems), 3, problems)

    def test_relative_import(self):
        for source, module in [
            ("from . import x", "."),
            ("from .json import x", ".json"),
            ("from .. import x", ".."),
        ]:
            with self.subTest(source=source):
                self.assert_problem(self.check(source), f"relative import: {module}")

    def test_dynamic_code(self):
        for source, builtin in [
            ('__import__("x")', "__import__"),
            ('eval("1")', "eval"),
            ('exec("1")', "exec"),
            ('compile("1", "x", "eval")', "compile"),
            ('def f():\n    return [eval("1")]', "eval"),
        ]:
            with self.subTest(source=source):
                self.assert_problem(self.check(source), f"call to {builtin}")

    def test_problem_names_the_line(self):
        self.assert_problem(self.check("import json\nimport os"), "line 2")

    def test_source_that_does_not_parse(self):
        for source in ["def f(:", "x = 1\0", b"x = '\xff'"]:
            with self.subTest(source=source):
                self.assert_problem(self.check(source), "does not parse")


class RepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = {
            file.parent.name: read_frontmatter(file.read_text(encoding="utf-8"))
            for file in sorted(SKILLS.glob("*/SKILL.md"))
        }

    def test_every_skill_passes(self):
        for name, front in self.skills.items():
            with self.subTest(skill=name):
                self.assertEqual(check_metadata(name, front.get("metadata", {})), [])
                self.assertEqual(
                    check_description(name, front["description"], set(self.skills)), []
                )

    def test_every_python_file_is_offline(self):
        files = sorted(SKILLS.rglob("*.py"))
        self.assertTrue(files)
        for file in files:
            path = file.relative_to(ROOT).as_posix()
            with self.subTest(file=path):
                self.assertEqual(check_offline(path, file.read_bytes()), [])

    def test_summaries_are_unique(self):
        names = {}
        for name, front in self.skills.items():
            summary = front["description"].split(" Use when ")[0]
            names.setdefault(summary, []).append(name)
        self.assertEqual([group for group in names.values() if len(group) > 1], [])


if __name__ == "__main__":
    unittest.main()
