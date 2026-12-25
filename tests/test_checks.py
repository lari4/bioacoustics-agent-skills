import json
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import (  # noqa: E402
    CATEGORIES,
    START,
    STATUSES,
    build_catalog,
    read_frontmatter,
    read_utf8,
)
from checks import (  # noqa: E402
    ALLOWED_MODULES,
    OUTCOMES,
    check_description,
    check_metadata,
    check_offline,
    check_outcome,
    check_sections_and_references,
    check_sources,
    check_template_rules,
    rendered_lines,
    section_lines,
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
ROW = "| level = 20 log10(p / p0) | Author 2001, eq. 2 | 2026-01-31 | yes |\n"
PENDING = "| p0 | Author 2002 | 2026-01-31 | no: not in the open copy |\n"
LIST_MARKERS = ("- ", "* ", "+ ", "1. ", "1) ", "  - ", "- 1. ", "-\t")
# Each skill written before the data-readiness category, and the input check that
# its description points to.
INPUT_CHECKS = {
    "turn-taking-analysis": "recorder-clock-alignment",
    "birdnet-analysis": "score-threshold-calibration",
    "perch-embeddings": "model-input-contract-check",
    "data-leakage-audit": "pretraining-contamination-audit",
    "bioacoustic-analysis": "acoustic-units-and-calibration",
    "sequence-grammar-analysis": "inter-annotator-agreement",
    "bird-vocalization-segmentation": "annotation-format-conversion",
}


class ProblemTests(unittest.TestCase):
    def assert_problem(self, problems, message):
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(message, problems[0])


class DescriptionTests(ProblemTests):
    def check(self, *parts):
        return check_description("demo", " ".join(parts), NAMES)

    def test_valid(self):
        for pointers in [
            POINTER,
            "Not for one thing (use other) or a second (big) one (use third).",
            "Not for level 2.5 (user notes) or useful calls (use other).",
        ]:
            with self.subTest(pointers=pointers):
                self.assertEqual(self.check(SUMMARY, TRIGGERS, pointers), [])

    def test_one_problem(self):
        summary = "the summary must be text that ends with a period"
        triggers = "the 'Use when' part must be text that ends with a period"
        use_when = "expected one ' Use when ', found"
        not_for = "expected one ' Not for ' after ' Use when ', found"
        spaces = "only single spaces"
        for parts, message in [
            (("Do a thing", TRIGGERS, POINTER), summary),
            ((".", TRIGGERS, POINTER), summary),
            ((SUMMARY, "Use when doing it", POINTER), triggers),
            ((SUMMARY, "Use when .", POINTER), triggers),
            ((SUMMARY, POINTER), f"{use_when} 0"),
            ((TRIGGERS, POINTER), f"{use_when} 0"),
            ((SUMMARY, TRIGGERS, TRIGGERS, POINTER), f"{use_when} 2"),
            ((TRIGGERS, TRIGGERS, POINTER), "a summary must come before 'Use when'"),
            ((SUMMARY, TRIGGERS), f"{not_for} 0"),
            ((SUMMARY, POINTER, TRIGGERS), f"{not_for} 0"),
            ((SUMMARY, TRIGGERS, POINTER, POINTER), f"{not_for} 2"),
            ((SUMMARY, TRIGGERS, "Not for another thing."), "no '(use <skill>)'"),
            (("", SUMMARY, TRIGGERS, POINTER), spaces),
            ((SUMMARY, "", TRIGGERS, POINTER), spaces),
            ((SUMMARY, "Use when  doing it.", POINTER), spaces),
            ((SUMMARY, TRIGGERS, "", POINTER), spaces),
            ((SUMMARY, TRIGGERS, "Not for  (use other)."), spaces),
            ((SUMMARY, TRIGGERS, "Not for one\nthing (use other)."), spaces),
            (
                (SUMMARY, TRIGGERS, "Not for another thing (use missing)."),
                "pointer to an unknown skill: missing",
            ),
            (
                (SUMMARY, TRIGGERS, "Not for another thing (use demo)."),
                "pointer to itself",
            ),
        ]:
            with self.subTest(parts=parts):
                self.assert_problem(self.check(*parts), message)

    def test_malformed_pointers(self):
        for tail in [
            "Not for another thing (use other)",
            "Not for another thing (use other). See also more.",
            "Not for one thing (use other), a second (use third).",
            "Not for one thing (use other) or (use third).",
            "Not for one thing. Also a second (use other).",
            "Not for one thing (Use missing) (use third).",
            "Not for one thing(use missing) (use third).",
            "Not for one thing ( use missing ) (use third).",
            "Not for one thing (use other) or a second (used missing) (use third).",
        ]:
            with self.subTest(tail=tail):
                self.assert_problem(
                    self.check(SUMMARY, TRIGGERS, tail), "'Not for' part must read"
                )

    def test_every_pointer_is_checked(self):
        self.assertEqual(
            self.check(
                SUMMARY, TRIGGERS, "Not for one (use missing) or two (use demo)."
            ),
            [
                "description: pointer to an unknown skill: missing",
                "description: pointer to itself",
            ],
        )

    def test_length(self):
        rest = f" {TRIGGERS} {POINTER}"
        longest = "x" * (400 - len(rest) - 1) + "." + rest
        self.assertEqual(len(longest), 400)
        self.assertEqual(self.check(longest), [])
        self.assert_problem(
            self.check("x" + longest),
            "description: 401 characters, at most 400 allowed",
        )


class MetadataTests(ProblemTests):
    def check(self, **changes):
        metadata = {**METADATA, **changes}
        return check_metadata(
            {key: value for key, value in metadata.items() if value is not None}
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
                    self.check(**{key: value}),
                    f"unknown metadata.{key}: {value}; use one of: ",
                )

    def test_sources_pending_needs_template_2(self):
        message = "metadata.status: sources-pending is only for template 2"
        self.assert_problem(self.check(status="sources-pending"), message)
        self.assertIn(message, self.check(status="sources-pending", template="3"))
        self.assert_problem(
            self.check(status="sources-pending", template=None),
            "missing metadata.template",
        )


class OfflineTests(ProblemTests):
    def check(self, source):
        return check_offline("demo.py", source)

    def test_allowed_source(self):
        for source in [
            "",
            "import math as m",
            "import json, sys",
            "from collections import Counter as C",
            "from collections.abc import Mapping",
            "from datetime import datetime",
            "import unicodedata",
            'import re\nre.compile("x")',
            "evaluate(1)",
            # These names are also the names of modules that are not allowed.
            "from collections import abc",
            "from datetime import date, time",
            "from sys import platform",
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
            ("from numpy import os, _core", "numpy"),
            ("def f():\n    import http.client", "http.client"),
        ]:
            with self.subTest(source=source):
                self.assert_problem(
                    self.check(source), f"module outside the allowlist: {module}"
                )

    def test_module_reached_through_an_allowed_one(self):
        for source, name in [
            ("from random import _os as x", "random._os"),
            ("from random import choice, _os", "random._os"),
            ("from pathlib import os", "pathlib.os"),
        ]:
            with self.subTest(source=source):
                self.assert_problem(
                    self.check(source), f"private or module name: {name}"
                )

    def test_every_import_is_checked(self):
        self.assertEqual(
            self.check("import os, socket\nimport importlib"),
            [
                "demo.py: line 1: module outside the allowlist: os",
                "demo.py: line 1: module outside the allowlist: socket",
                "demo.py: line 2: module outside the allowlist: importlib",
            ],
        )

    def test_relative_import(self):
        for source, module in [
            ("from . import x", "."),
            ("from .json import x", ".json"),
            ("from .. import x", ".."),
        ]:
            with self.subTest(source=source):
                self.assertEqual(
                    self.check(source), [f"demo.py: line 1: relative import: {module}"]
                )

    def test_dynamic_code(self):
        for source, builtin in [
            ('__import__("x")', "__import__"),
            ('eval("1")', "eval"),
            ('exec("1")', "exec"),
            ('compile("1", "x", "eval")', "compile"),
            ('def f():\n    return [eval("1")]', "eval"),
            ('run = eval\nrun("1")', "eval"),
            ('list(map(eval, ["1"]))', "eval"),
            ('__builtins__.eval("1")', "__builtins__"),
        ]:
            with self.subTest(source=source):
                self.assert_problem(self.check(source), f"use of {builtin}")

    def test_source_that_does_not_parse(self):
        for source in ["def f(:", "x = 1\0", b"x = '\xff'"]:
            with self.subTest(source=source):
                self.assert_problem(self.check(source), "demo.py: does not parse")

    def test_null_byte_before_python_3_11_4(self):
        # Python 3.11.0 to 3.11.3 raise ValueError where later versions raise
        # SyntaxError, so the old error is raised here on every version.
        error = ValueError("source code string cannot contain null bytes")
        with mock.patch("checks.ast.parse", side_effect=error):
            self.assert_problem(self.check("x = 1\0"), "demo.py: does not parse")


class TemplateTests(ProblemTests):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "demo"
        self.write("references/sources.md", SOURCES + ROW)

    def write(self, name, text):
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text, encoding="utf-8")

    def check(self, sections=SECTIONS, **changes):
        blocks = {**sections, **{k.replace("_", " "): v for k, v in changes.items()}}
        text = "".join(f"\n## {title}\n\n{body}\n" for title, body in blocks.items())
        self.write("SKILL.md", f"# Demo\n{text}")
        return check_sections_and_references(self.folder, NAMES)

    def related(self, text):
        return self.check(Related_skills=text)

    def rules(self, output, **changes):
        metadata = {**METADATA, "template": "2", **changes}
        return check_template_rules(self.folder, metadata, output, NAMES)

    def test_complete_skill(self):
        self.assertEqual(self.check(), [])
        self.assertEqual(self.check({"Scope": "Any.", **SECTIONS, "Notes": "x"}), [])

    def test_missing_section(self):
        for title in SECTIONS:
            with self.subTest(section=title):
                sections = {k: v for k, v in SECTIONS.items() if k != title}
                sections["Extra"] = "See references/sources.md."
                self.assert_problem(
                    self.check(sections),
                    f"; found: {', '.join(k for k in SECTIONS if k != title)}",
                )

    def test_sections_out_of_order(self):
        self.assert_problem(
            self.check(dict(reversed(SECTIONS.items()))),
            "SKILL.md: expected each section once",
        )

    def test_repeated_section(self):
        for heading in ["## Procedure", "##\tProcedure"]:
            with self.subTest(heading=heading):
                self.assert_problem(
                    self.check(Gotchas=f"None.\n\n{heading}\n\nAgain."),
                    "expected each section once",
                )

    def test_heading_level_and_spaces(self):
        self.check()
        page = (self.folder / "SKILL.md").read_text(encoding="utf-8")
        for heading, count in [
            ("##  Procedure  ", 0),
            ("##\tProcedure\t", 0),
            ("### Procedure", 1),
        ]:
            with self.subTest(heading=heading):
                self.write("SKILL.md", page.replace("## Procedure", heading))
                problems = check_sections_and_references(self.folder, NAMES)
                self.assertEqual(len(problems), count, problems)

    def test_code_blocks(self):
        for block in [
            "~~~\n## Procedure\n```\n~~~",
            "1. Run:\n\n   ```sh\n   ## Procedure\n\n     x\n   ```\n\n2. Read.",
            "1. Run:\n   ```sh\n\t## Procedure\n   ```\n2. Read.",
            "````markdown\n```sh\n## Procedure\n```\n## Procedure\n````",
            "```\n```sh\n## Procedure\n```",
            "```\n## Procedure\n`````",
            "```x``` is inline.\n\n```sh\n## Procedure\n```",
        ]:
            with self.subTest(block=block):
                # The second block follows a heading that must stay visible.
                self.assertEqual(self.check(Local_check=block, Gotchas=block), [])

    def test_code_block_on_a_list_marker_line(self):
        for marker in LIST_MARKERS:
            for fence in ("```", "~~~~"):
                with self.subTest(marker=marker, fence=fence):
                    indent = " " * len(marker.expandtabs(4))
                    block = (
                        f"{marker}{fence}sh\n{indent}## Procedure\n"
                        f"{indent}{fence}\n{marker}Read the result."
                    )
                    self.assertEqual(self.check(Local_check=block, Gotchas=block), [])
        inline = "- ```x``` is inline.\n1. ```y``` too."
        self.assertEqual(self.check(Local_check=inline), [])

    def test_code_block_indentation(self):
        # Markdown ends the list item, and the block with it, at a line with less
        # indentation. The closing fence would then open a block that hides the
        # rest of the file. A closing fence with more indentation ends the block
        # for Markdown, so it may not pass for a line of code.
        for block, line in [
            ("1. Run:\n\n   ```sh\n   x\n```\n\n2. Read.", 5),
            ("1. Run:\n\n   ```sh\nx\n   ```\n\n2. Read.", 4),
            ("1. ```sh\nx\n   ```\n\n2. Read.", 2),
            ("1. ```sh\n   x\n  ```", 3),
            ("- ```sh\n  x\n```", 3),
            ("- ```sh\n  x\n\u00a0\n  ```", 3),
            ("```sh\nx\n  ```\n\n```sh\n```", 3),
        ]:
            with self.subTest(block=block):
                problems = self.check({"Setup": block, **SECTIONS})
                self.assertEqual(
                    problems,
                    [
                        f"SKILL.md: line {line + 4}: must be indented like the "
                        "opening fence of its code block"
                    ],
                )

    def test_list_code_block_needs_a_blank_line_above(self):
        # Directly under a paragraph, Markdown reads '2.' as more of its text.
        for above, line in [("Run:", 6), ("1. Run:", 6), ("```\n```", 7)]:
            with self.subTest(above=above):
                block = f"{above}\n2. ```sh\n   x\n   ```"
                self.assertEqual(
                    self.check({"Setup": block, **SECTIONS}),
                    [
                        f"SKILL.md: line {line}: a code block after a list marker "
                        "needs a blank line above it"
                    ],
                )

    def test_open_code_block(self):
        for block, line in [
            ("```sh\npython3 x.py\n~~~\n``", 28),
            # Only spaces and tabs may surround a closing fence.
            ("```sh\nx\n\u00a0```\n```\u00a0\ny\u2028```", 28),
            # Only the digits 0 to 9 make a list marker.
            ("\u0663. ```sh\n   x\n   ```", 30),
        ]:
            with self.subTest(block=block):
                self.assertEqual(
                    self.check(Gotchas=block),
                    [
                        f"SKILL.md: line {line}: this fence opens a code block that is "
                        "not closed; add a closing ``` or check the fences above it"
                    ],
                )

    def test_line_that_may_hide_text(self):
        start = (
            "a line must not start with '<'; "
            "start it with a word, or put the expression in backticks"
        )
        comment = (
            "a line must not contain '<!--'; "
            "delete the comment, or move it into a code block"
        )
        for text, line, message in [
            ("<!-- draft", 5, comment),
            ("A <!-- draft", 5, comment),
            ("`<!-- draft -->`", 5, comment),
            ("<div>\n```\n\n```", 5, start),
            ("  </p>", 5, start),
            ("The limit is\n<= 5 dB.", 6, start),
            ("<https://example.org>", 5, start),
        ]:
            with self.subTest(text=text):
                self.assertEqual(
                    self.check({"Setup": text, **SECTIONS}),
                    [f"SKILL.md: line {line}: {message}"],
                )
        for text in [
            "```html\n<!-- x -->\n<p>\n```",
            "A level < 5 dB or `<name>`.",
            "`<5 dB` is quiet.",
            "- <5 dB is quiet.",
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.check(Local_check=text), [])

    def test_related_skills(self):
        for text in [
            "- `other`: when asking.\n- `third`: when not asking.",
            "- `other`: when it is\n  long.\n\n- `third`: when `end_s` is known.",
            "- `other`: when the level is\n  -5 dB or less.",
            "- `other`: when the level is\n  1.5 dB or less.",
            "- `other`: when it is\n\tlong.",
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.related(text), [])

    def test_unknown_related_skill(self):
        self.assert_problem(
            self.related("- `other`: when asking.\n- `missing`: when not."),
            "SKILL.md: line 25: Related skills: no such skill: missing",
        )

    def test_related_skill_is_itself(self):
        self.assert_problem(
            self.related("- `demo`: when\n  asking."),
            "SKILL.md: line 24: Related skills: the skill names itself",
        )

    def test_malformed_related_skills(self):
        for line in [
            "Use `other` when asking.",
            "- other: when asking.",
            "- `other`",
            "- `other`: ",
            "- `other` when asking.",
            "* `other`: when asking.",
            "  - `missing`: when asking.",
            "  * `missing`: when asking.",
            "1. `missing`: when asking.",
            "  1. `missing`: when asking.",
            "   2) `missing`: when asking.",
            "  -\t`missing`: when asking.",
            "\t- `missing`: when asking.",
            "  1.\t`missing`: when asking.",
            "\n  A paragraph.",
        ]:
            with self.subTest(line=line):
                number = 26 if line.startswith("\n") else 25
                self.assert_problem(
                    self.related(f"- `third`: when asking.\n{line}"),
                    f"SKILL.md: line {number}: Related skills: expected '- `skill-name`",
                )

    def test_code_block_in_related_skills(self):
        bullet = "- `third`: when asking."
        for text, line in [
            (f"{bullet}\n```\n- `missing`: when asking.\n```", 25),
            (f"{bullet}\n\n```sh\npython3 scripts/analyze.py\n```", 26),
            (f"{bullet}\n\n  ~~~\n  Use `missing`.\n  ~~~", 26),
            (f"```\nUse `missing`.\n```\n\n{bullet}", 24),
            (f"- ```\n  x\n  ```\n\n{bullet}", 24),
            ("```\n\n```", 24),
        ]:
            with self.subTest(text=text):
                self.assert_problem(
                    self.related(text),
                    f"SKILL.md: line {line}: Related skills: a code block is not "
                    "allowed in this section",
                )

    def test_empty_related_skills(self):
        self.assert_problem(
            self.related(""), "SKILL.md: Related skills: no skill is named"
        )

    def test_missing_sources(self):
        (self.folder / "references/sources.md").unlink()
        self.assert_problem(self.check(), "missing references/sources.md")
        (self.folder / "references").rmdir()
        self.assert_problem(self.check(), "missing references/sources.md")

    def test_reference_file_is_not_named(self):
        self.write("references/data/table.json", "{}")
        message = "SKILL.md: does not name references/data/table.json"
        for text in [
            "None.",
            "table.json",
            "references/data/table.jsonl",
            "references/data/table.json.bak",
            "references/data/table.json-old",
            "references/data/table.json/x",
            "references/data/table_json",
            "other/references/data/table.json",
            "../references/data/table.json",
            "my-references/data/table.json",
        ]:
            with self.subTest(text=text):
                self.assert_problem(self.check(Gotchas=text), message)

    def test_reference_file_is_named(self):
        self.write("references/data/table.json", "{}")
        for text in [
            "See references/data/table.json.",
            "See [the table](./references/data/table.json).",
            "```sh\npython3 x.py references/data/table.json\n```",
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.check(Gotchas=text), [])

    def test_every_reference_file_is_checked(self):
        self.write("references/a.json", "{}")
        self.write("references/b.json", "{}")
        self.assertEqual(
            self.check(),
            [
                "SKILL.md: does not name references/a.json",
                "SKILL.md: does not name references/b.json",
            ],
        )

    def test_ignored_reference_files(self):
        self.write("references/.DS_Store", "")
        self.write("references/__pycache__/x.pyc", "")
        self.assertEqual(self.check(), [])

    def test_every_template_2_check_runs(self):
        output = {"outcome": "pass", "reasons": []}
        self.check()
        self.assertEqual(self.rules(output), [])
        unknown = {"outcome": "ok", "reasons": ["a"]}
        self.assert_problem(self.rules(unknown), "unknown outcome")
        self.assert_problem(
            self.rules(output, status="sources-pending"),
            "sources.md: status sources-pending needs an unconfirmed row",
        )
        (self.folder / "references/sources.md").unlink()
        self.assert_problem(self.rules(output), "missing references/sources.md")

    def test_file_that_is_not_utf_8(self):
        output = {"outcome": "pass", "reasons": []}
        for name in ("references/sources.md", "SKILL.md"):
            with self.subTest(file=name):
                self.check()
                with (self.folder / name).open("ab") as file:
                    file.write("Rüppell's warbler\n".encode("cp1252"))
                self.assert_problem(
                    self.rules(output), f"{Path(name).name} is not UTF-8: "
                )
                self.write("references/sources.md", SOURCES + ROW)

    def test_template_1_has_no_template_checks(self):
        self.assertEqual(self.rules({}, template="1"), [])


class SourcesTests(ProblemTests):
    def check(self, *rows, status="checked", head=SOURCES):
        return check_sources(head + "".join(rows), status)

    def test_valid(self):
        self.assertEqual(self.check(ROW), [])
        self.assertEqual(self.check(ROW, "\nA closing note.\n"), [])
        self.assertEqual(self.check(ROW, "\n```sh\na | b\n```\n"), [])
        # Markdown still reads a line indented by up to three columns as a row.
        self.assertEqual(self.check(ROW, f"   {ROW}"), [])
        for marker in LIST_MARKERS:
            with self.subTest(marker=marker):
                indent = " " * len(marker.expandtabs(4))
                block = f"{marker}```sh\n{indent}a | b\n{indent}```\n\n"
                head = f"{block}## Table\n{SOURCES}"
                self.assertEqual(self.check(ROW, head=head), [])
                self.assertEqual(self.check(ROW, f"\n{block}## Notes\n"), [])
        ruler = "| :-- | --: | :-: | - |"
        head = SOURCES.replace("| --- | --- | --- | --- |", ruler)
        self.assertEqual(self.check(ROW, head=head), [])
        for confirmed in ["no", "no: page is gone", "no, only the abstract is open"]:
            with self.subTest(confirmed=confirmed):
                row = ROW.replace("| yes |", f"| {confirmed} |")
                self.assertEqual(self.check(ROW, row, status="sources-pending"), [])

    def test_escaped_pipe(self):
        row = ROW.replace("20 log10(p / p0)", "\\|p\\|")
        self.assertEqual(self.check(row), [])

    def test_not_one_table(self):
        ruler = "| --- | --- | --- | --- |\n"
        for text in [
            "",
            "# Sources\n",
            SOURCES.replace("Confirmed", "Verified") + ROW,
            SOURCES.replace("| Formula or threshold | Source", "| Source") + ROW,
            SOURCES.replace(ruler, "") + ROW,
            SOURCES.replace(ruler, "| --- | --- | --- |\n") + ROW,
            SOURCES.replace(ruler, ruler.replace("\n", " --- |\n")) + ROW,
            SOURCES.replace(ruler, "| --- | --- | --- | x |\n") + ROW,
            f"```\n{SOURCES}{ROW}```\n",
            f"{SOURCES}{ROW}\nMore.\n\n{ROW}",
            f"{SOURCES}{ROW}\n{SOURCES}{ROW}",
            f"{SOURCES}{ROW}```\nx\n```\n{ROW}",
        ]:
            with self.subTest(text=text):
                self.assert_problem(
                    check_sources(text, "checked"), "sources.md: expected one table"
                )

    def test_table_line_indented_as_code(self):
        message = "a table line must not be indented by four or more columns"
        for indent in ["    ", "\t", "  \t", "      "]:
            with self.subTest(indent=indent):
                # The only unconfirmed row is the one that Markdown shows as code.
                self.assert_problem(
                    self.check(ROW, indent + PENDING, status="sources-pending"),
                    f"sources.md: line 6: {message}",
                )
                self.assert_problem(
                    self.check(ROW, indent + ROW), f"sources.md: line 6: {message}"
                )
        table = "".join(f"    {line}\n" for line in (SOURCES + ROW).splitlines()[2:])
        self.assertEqual(
            check_sources(f"# Sources\n\n{table}", "checked"),
            [
                f"sources.md: line {number}: {message}, where Markdown shows it as code"
                for number in (3, 4, 5)
            ],
        )

    def test_hidden_table(self):
        self.assert_problem(
            self.check(ROW, "-->\n", head=f"<!--\n{SOURCES}"),
            "sources.md: line 1: a line must not contain '<!--'",
        )
        self.assert_problem(
            self.check(ROW, "\n```\n"),
            "sources.md: line 7: this fence opens a code block that is not closed",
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
            "x | a | b | 2026-01-31 | yes |\n",
            "| a | b | 2026-01-31 | yes | x\n",
        ]:
            with self.subTest(row=row):
                self.assertEqual(
                    self.check(ROW, row, ROW, row),
                    [
                        f"sources.md: line {number}: "
                        "expected 4 filled cells between pipes"
                        for number in (6, 8)
                    ],
                )

    def test_bad_date(self):
        for value in [
            "31.01.2026",
            "20260131",
            "2026-1-31",
            "2026-02-30",
            "2026-W05-6",
            "today",
        ]:
            with self.subTest(value=value):
                self.assert_problem(
                    self.check(ROW.replace("2026-01-31", value)),
                    f"line 5: Checked is not a YYYY-MM-DD date: {value}",
                )

    def test_future_date(self):
        today = date.today()
        for value in [str(today), str(today + timedelta(days=1))]:
            with self.subTest(value=value):
                self.assertEqual(self.check(ROW.replace("2026-01-31", value)), [])
        for value in ["9999-01-31", str(today + timedelta(days=3))]:
            with self.subTest(value=value):
                self.assert_problem(
                    self.check(ROW.replace("2026-01-31", value)),
                    f"line 5: Checked is in the future: {value}",
                )

    def test_unknown_confirmed(self):
        for confirmed in [
            "maybe",
            "Yes",
            "yes, mostly",
            "not yet",
            "No",
            "no-one",
            "no? yes",
            "no:",
            "no reason",
        ]:
            with self.subTest(confirmed=confirmed):
                self.assert_problem(
                    self.check(ROW.replace("| yes |", f"| {confirmed} |")),
                    "line 5: Confirmed must be 'yes', 'no' or 'no: <reason>': "
                    f"{confirmed}",
                )

    def test_unconfirmed_row_needs_pending_status(self):
        for status in ("checked", "cross-taxon-example"):
            with self.subTest(status=status):
                self.assert_problem(
                    self.check(ROW, PENDING, status=status),
                    "sources.md: line 6: an unconfirmed row needs status "
                    "sources-pending",
                )

    def test_pending_status_needs_unconfirmed_row(self):
        self.assert_problem(
            self.check(ROW, status="sources-pending"),
            "sources.md: status sources-pending needs an unconfirmed row",
        )


class OutcomeTests(ProblemTests):
    def check(self, **output):
        return check_outcome(output)

    def test_valid(self):
        self.assertEqual(self.check(outcome="pass", reasons=[]), [])
        for outcome in ("pass", "finding", "undetermined"):
            with self.subTest(outcome=outcome):
                self.assertEqual(
                    self.check(outcome=outcome, reasons=["a", "b"], count=1), []
                )

    def test_output_is_not_an_object(self):
        for output in [None, [], "pass", 1]:
            with self.subTest(output=output):
                self.assert_problem(
                    check_outcome(output), "output: expected a JSON object"
                )

    def test_unknown_outcome(self):
        for outcome in ["fail", "Pass", None, True, ["pass"]]:
            with self.subTest(outcome=outcome):
                self.assert_problem(
                    self.check(outcome=outcome, reasons=["a"]),
                    f"output: unknown outcome: {outcome}; use one of: pass, ",
                )
        self.assert_problem(self.check(reasons=["a"]), "unknown outcome: None")

    def test_reasons_not_a_list_of_strings(self):
        self.assert_problem(self.check(outcome="pass"), "reasons must be a list")
        for reasons in ["a", None, ["a", 1], [None], {"a": 1}, [""], ["a", " "]]:
            with self.subTest(reasons=reasons):
                self.assert_problem(
                    self.check(outcome="finding", reasons=reasons),
                    "output: reasons must be a list of non-empty strings",
                )

    def test_reasons_required(self):
        for outcome in ("finding", "undetermined"):
            with self.subTest(outcome=outcome):
                self.assert_problem(
                    self.check(outcome=outcome, reasons=[]),
                    f"output: outcome {outcome} needs a reason",
                )


class RepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = build_catalog(ROOT)

    def test_every_skill_passes(self):
        names = {skill["name"] for skill in self.skills}
        self.assertTrue(names)
        for skill in self.skills:
            with self.subTest(skill=skill["name"]):
                self.assertEqual(check_metadata(skill), [])
                self.assertEqual(
                    check_description(skill["name"], skill["description"], names), []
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
        for skill in self.skills:
            names.setdefault(skill["summary"], []).append(skill["name"])
        self.assertEqual([group for group in names.values() if len(group) > 1], [])

    def named_skills(self, skill):
        """Return the skills that the pointers and the Related skills name."""
        names = set(re.findall(r" \(use ([^()]*)\)", skill["description"]))
        lines, _ = rendered_lines(read_utf8(ROOT / skill["path"]))
        for _, line in section_lines(lines, "Related skills"):
            names.update(re.findall(r"^- `([^`]+)`: ", line))
        return names

    def test_every_input_check_is_named_by_another_skill(self):
        named = set()
        for skill in self.skills:
            named |= self.named_skills(skill) - {skill["name"]}
        checks = [s["name"] for s in self.skills if s["category"] == "data-readiness"]
        self.assertTrue(checks)
        self.assertEqual([name for name in checks if name not in named], [])

    def test_existing_skills_point_to_input_checks(self):
        skills = {skill["name"]: skill for skill in self.skills}
        for name, check in INPUT_CHECKS.items():
            with self.subTest(skill=name):
                self.assertNotEqual(skills[name]["category"], "data-readiness")
                self.assertIn(f" (use {check})", skills[name]["description"])
                self.assertEqual(skills[check]["category"], "data-readiness")

    def test_readme_names_every_input_check(self):
        # The section is written by hand, so it stands above the generated
        # catalog, which tools/catalog.py replaces. It links each input check
        # once and no other skill.
        written = read_utf8(ROOT / "README.md").split(START)[0]
        heading = "\n## Before you analyse\n"
        self.assertEqual(written.count(heading), 1)
        section = written.split(heading)[1].split("\n## ")[0]
        linked = re.findall(r"\]\(skills/([^/)]+)/SKILL\.md\)", section)
        checks = [s["name"] for s in self.skills if s["category"] == "data-readiness"]
        self.assertTrue(checks)
        self.assertEqual(sorted(linked), sorted(checks))


class ContractTests(ProblemTests):
    """The examples and lists in docs/skill-contract.md agree with the checks."""

    @classmethod
    def setUpClass(cls):
        cls.text = read_utf8(ROOT / "docs/skill-contract.md")
        cls.skills = {skill["name"]: skill for skill in build_catalog(ROOT)}
        cls.names = {*cls.skills, "recording-gap-check"}

    def part(self, start, end):
        """Return the text between two headings of the contract."""
        return self.text.split(f"\n{start}\n")[1].split(f"\n{end}\n")[0]

    def blocks(self, start, end, language):
        """Return the code blocks in one language between two headings."""
        pattern = rf"^(`{{3,}}){language}\n(.*?)^\1$"
        found = re.findall(pattern, self.part(start, end), re.MULTILINE | re.DOTALL)
        return [text for _, text in found]

    def test_statuses_and_outcomes(self):
        for start, end, allowed in [
            ("## Status", "## SKILL.md sections", STATUSES),
            ("### Outcomes", "### Worked example", OUTCOMES),
        ]:
            with self.subTest(heading=start):
                text = self.part(start, end)
                rows = re.findall(r"^\| `(\S+)` \| ", text, re.MULTILINE)
                self.assertEqual(sorted(rows), sorted(allowed))

    def test_categories(self):
        rows = re.findall(
            r"^\| `(\S+)` \| (.+) \|$",
            self.part("## Category", "## Status"),
            re.MULTILINE,
        )
        self.assertEqual(rows, list(CATEGORIES.items()))

    def test_allowed_imports(self):
        text = self.text.split("\n### Allowed imports\n")[1]
        listed = re.search(r"^`bisect`[^.]*\.$", text, re.MULTILINE)[0]
        self.assertEqual(set(re.findall(r"`(\w+)`", listed)), ALLOWED_MODULES)

    def test_descriptions(self):
        *_, first, second, no_trigger, no_pointer = self.blocks(
            "## Description", "## Category", "text"
        )
        for name, text in [
            ("confounder-detection", first),
            ("acoustic-feature-extraction", second),
        ]:
            with self.subTest(skill=name):
                self.assertEqual(text.strip(), self.skills[name]["description"])
        for text, message in [
            (no_trigger, "expected one ' Use when ', found 0"),
            (no_pointer, "the 'Not for' part has no '(use <skill>)' pointer"),
        ]:
            with self.subTest(message=message):
                self.assertIn(f"`{message}`", self.text)
                self.assert_problem(
                    check_description("demo", text.strip(), self.names), message
                )

    def test_code_block_example(self):
        example = self.blocks("### Code blocks", "## Sources", "markdown")[0]
        lines, problems = rendered_lines(example)
        self.assertEqual(problems, [])
        self.assertEqual(
            [line for line in lines if line.strip()], ["1. Run the local check:"]
        )
        for number, line in enumerate(example.splitlines()):
            if line.startswith("   "):
                with self.subTest(line=line):
                    edited = example.splitlines()
                    edited[number] = line[1:]
                    self.assertTrue(rendered_lines("\n".join(edited))[1])

    def test_skeleton(self):
        page = self.blocks("## SKILL.md sections", "## Sources", "markdown")[0]
        sources = self.blocks("## Sources", "## Helper", "markdown")[0]
        output = self.blocks("### Outcomes", "### Worked example", "json")[0]
        front = read_frontmatter(page)
        frontmatter = self.blocks("## Frontmatter", "## Description", "yaml")[0]
        self.assertEqual(read_frontmatter(frontmatter), front)
        self.assertEqual(check_metadata(front["metadata"]), [])
        self.assertEqual(
            check_description(front["name"], front["description"], self.names), []
        )
        with tempfile.TemporaryDirectory() as folder:
            skill = Path(folder) / front["name"]
            (skill / "references").mkdir(parents=True)
            (skill / "SKILL.md").write_text(page, encoding="utf-8")
            (skill / "references/sources.md").write_text(sources, encoding="utf-8")
            metadata = {**front["metadata"], "status": "sources-pending"}
            problems = check_template_rules(
                skill, metadata, json.loads(output), self.names
            )
            self.assertEqual(problems, [])
