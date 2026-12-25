import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import CATEGORIES, STATUSES, TEMPLATES, read_frontmatter  # noqa: E402
from checks import (  # noqa: E402
    check_description,
    check_metadata,
    check_offline,
    check_outcome,
    check_sources,
    check_template_v2,
)

NAMES = {"demo", "other", "third"}
SUMMARY = "Do a thing."
TRIGGERS = "Use when doing it or asking how."
POINTER = "Not for another thing (use other)."
METADATA = {"category": "bioacoustics", "status": "checked", "template": "1"}
SECTIONS = {
    "Input contract": "Give `start_s` and `other_field`.",
    "Procedure": "1. Read [the sources](references/sources.md).",
    "Local check": "```sh\n## Gotchas\npython3 scripts/analyze.py\n```",
    "Interpretation and handoff": "Return the result.",
    "Related skills": "- `other`: when asking for more.",
    "Gotchas": "- `end_s`: it is not a skill.",
}
SOURCES = """# Sources

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
"""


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


class TemplateTests(ProblemTests):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "demo"
        (self.folder / "references").mkdir(parents=True)
        (self.folder / "references/sources.md").write_text(SOURCES)

    def check(self, sections=SECTIONS, **changes):
        blocks = {**sections, **{k.replace("_", " "): v for k, v in changes.items()}}
        text = "".join(f"\n## {title}\n\n{body}\n" for title, body in blocks.items())
        (self.folder / "SKILL.md").write_text(f"# Demo\n{text}")
        return check_template_v2(self.folder, NAMES)

    def related(self, text):
        return self.check(Related_skills=text)

    def test_complete_skill(self):
        self.assertEqual(self.check(), [])

    def test_missing_section(self):
        for title in SECTIONS:
            with self.subTest(section=title):
                sections = {k: v for k, v in SECTIONS.items() if k != title}
                sections["Extra"] = "See references/sources.md."
                self.assert_problem(self.check(sections), f"missing section: {title}")

    def test_sections_out_of_order(self):
        self.assert_problem(
            self.check(dict(reversed(SECTIONS.items()))), "sections must appear once"
        )

    def test_repeated_section(self):
        self.assert_problem(
            self.check(Gotchas="None.\n\n## Procedure\n\nAgain."),
            "sections must appear once",
        )

    def test_related_skills(self):
        for text in [
            "- `other`: when asking.\n- `third`: when not asking.",
            "- `other`: when it is\n  long.\n\n- `third`: when `end_s` is known.",
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.related(text), [])

    def test_unknown_related_skill(self):
        self.assert_problem(
            self.related("- `other`: when asking.\n- `missing`: when not."),
            "related skill does not exist: missing",
        )

    def test_related_skill_is_itself(self):
        self.assert_problem(
            self.related("- `demo`: when asking."), "related skill is the skill itself"
        )

    def test_malformed_related_skills(self):
        for line in [
            "Use `other` when asking.",
            "- other: when asking.",
            "- `other`",
            "- `other`: ",
            "- `other` when asking.",
            "* `other`: when asking.",
        ]:
            with self.subTest(line=line):
                self.assert_problem(
                    self.related(f"- `third`: when asking.\n{line}"),
                    "Related skills: expected",
                )

    def test_empty_related_skills(self):
        self.assert_problem(self.related(""), "Related skills: no skill is named")

    def test_missing_sources(self):
        (self.folder / "references/sources.md").unlink()
        self.assert_problem(self.check(), "missing references/sources.md")
        (self.folder / "references").rmdir()
        self.assert_problem(self.check(), "missing references/sources.md")

    def test_unnamed_reference_file(self):
        (self.folder / "references/data").mkdir()
        (self.folder / "references/data/table.json").write_text("{}")
        message = "SKILL.md does not name references/data/table.json"
        self.assert_problem(self.check(), message)
        for text in ["table.json", "references/data/table.jsonl"]:
            with self.subTest(text=text):
                self.assert_problem(self.check(Gotchas=text), message)
        self.assertEqual(self.check(Gotchas="See references/data/table.json."), [])


class SourcesTests(ProblemTests):
    ROW = "| level = 20 log10(p / p0) | Author 2001, eq. 2 | 2026-01-31 | yes |\n"
    PENDING = "| p0 | Author 2002 | 2026-01-31 | no: not in the open copy |\n"

    def check(self, *rows, status="checked", head=SOURCES):
        return check_sources("demo", head + "".join(rows), status)

    def test_valid(self):
        self.assertEqual(self.check(self.ROW), [])
        self.assertEqual(self.check(self.ROW, "\nA closing note.\n"), [])
        for confirmed in ["no", "no: page is gone", "no, only the abstract is open"]:
            with self.subTest(confirmed=confirmed):
                row = self.ROW.replace("| yes |", f"| {confirmed} |")
                self.assertEqual(
                    self.check(self.ROW, row, status="sources-pending"), []
                )

    def test_escaped_pipe(self):
        row = self.ROW.replace("20 log10(p / p0)", "\\|p\\|")
        self.assertEqual(self.check(row), [])

    def test_wrong_header(self):
        for head in [
            "",
            "# Sources\n",
            SOURCES.replace("Confirmed", "Verified"),
            SOURCES.replace("| Formula or threshold | Source", "| Source"),
            SOURCES.replace("| --- | --- | --- | --- |\n", ""),
        ]:
            with self.subTest(head=head):
                row = self.ROW if head else ""
                self.assert_problem(
                    self.check(row, head=head), "sources.md: expected one table"
                )

    def test_no_rows(self):
        for status in ("checked", "sources-pending"):
            with self.subTest(status=status):
                self.assert_problem(self.check(status=status), "the table has no rows")

    def test_malformed_row(self):
        for row in [
            "| a | b | 2026-01-31 |\n",
            "| a |  | 2026-01-31 | yes |\n",
            "| a | b | 2026-01-31 | yes | c |\n",
            "a | b | 2026-01-31 | yes\n",
        ]:
            with self.subTest(row=row):
                self.assert_problem(
                    self.check(self.ROW, row), "row 2: expected four filled cells"
                )

    def test_bad_date(self):
        for date in ["31.01.2026", "20260131", "2026-1-31", "2026-02-30", "today"]:
            with self.subTest(date=date):
                self.assert_problem(
                    self.check(self.ROW.replace("2026-01-31", date)),
                    f"row 1: Checked is not a YYYY-MM-DD date: {date}",
                )

    def test_unknown_confirmed(self):
        for confirmed in ["maybe", "Yes", "yes, mostly", "not yet", "No"]:
            with self.subTest(confirmed=confirmed):
                self.assert_problem(
                    self.check(self.ROW.replace("| yes |", f"| {confirmed} |")),
                    f"row 1: Confirmed must be 'yes' or start with 'no': {confirmed}",
                )

    def test_unconfirmed_row_needs_pending_status(self):
        for status in ("checked", "cross-taxon-example"):
            with self.subTest(status=status):
                self.assert_problem(
                    self.check(self.ROW, self.PENDING, status=status),
                    "an unconfirmed row needs status sources-pending",
                )

    def test_pending_status_needs_unconfirmed_row(self):
        self.assert_problem(
            self.check(self.ROW, status="sources-pending"),
            "status sources-pending needs an unconfirmed row",
        )


class OutcomeTests(ProblemTests):
    def check(self, **output):
        return check_outcome("demo", output)

    def test_valid(self):
        self.assertEqual(self.check(outcome="pass", reasons=[]), [])
        for outcome in ("pass", "finding", "undetermined"):
            with self.subTest(outcome=outcome):
                self.assertEqual(
                    self.check(outcome=outcome, reasons=["a", "b"], count=1), []
                )

    def test_unknown_outcome(self):
        for outcome in ["fail", "Pass", None, True, ["pass"]]:
            with self.subTest(outcome=outcome):
                self.assert_problem(
                    self.check(outcome=outcome, reasons=["a"]), "unknown outcome"
                )
        self.assert_problem(self.check(reasons=["a"]), "unknown outcome: None")

    def test_reasons_not_a_list_of_strings(self):
        self.assert_problem(self.check(outcome="pass"), "reasons must be a list")
        for reasons in ["a", None, ["a", 1], [None], {"a": 1}]:
            with self.subTest(reasons=reasons):
                self.assert_problem(
                    self.check(outcome="finding", reasons=reasons),
                    "reasons must be a list of strings",
                )

    def test_reasons_required(self):
        for outcome in ("finding", "undetermined"):
            with self.subTest(outcome=outcome):
                self.assert_problem(
                    self.check(outcome=outcome, reasons=[]),
                    f"outcome {outcome} needs a reason",
                )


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
