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
from test_input_checks import example_input  # noqa: E402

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


def guide_section(title):
    """Return the one section of docs/field-guide.md whose heading starts with title."""
    guide = read_utf8(ROOT / "docs/field-guide.md")
    sections = re.split(r"^## ", guide, flags=re.MULTILINE)[1:]
    (section,) = [part for part in sections if part.startswith(title)]
    return section


# A line that Markdown can take for the fence of a code block: three or more
# backticks or tildes after any indentation, list markers and quote marks.
GUIDE_FENCE = re.compile(r"(?:[ \t>]|(?:[-*+]|[0-9]+[.)])[ \t])*(?:`{3,}|~{3,})")


def guide_commands(text=None):
    """Return the commands of docs/field-guide.md, one list per code block.

    A command is the skill it runs and the input file, as the guide writes them.
    A block opens with the line ```sh and closes with the line ```. Any other
    line in a block raises ValueError, and so does any other way of writing
    code: another fence, such as one of tildes or one that is indented, a line
    outside a block that is indented by four or more columns, which Markdown
    shows as code without a fence, and a line outside a block that holds
    scripts/analyze.py, as a command in running text or in HTML would. A line
    that is not read here would not be run by the tests either.
    docs/skill-contract.md states the rule. Given a text, such as one section
    of the guide, its blocks are read.
    """
    guide = read_utf8(ROOT / "docs/field-guide.md") if text is None else text
    command = re.compile(r"python3 skills/([a-z0-9-]+)/scripts/analyze\.py (\S+)")
    blocks, block = [], None
    for number, line in enumerate(guide.split("\n"), 1):
        where = f"docs/field-guide.md line {number}"
        if block is None:
            if line == "```sh":
                block = []
            elif GUIDE_FENCE.match(line):
                raise ValueError(f"{where}: a code block opens with ```sh: {line!r}")
            elif len(line[: len(line) - len(line.lstrip())].expandtabs(4)) >= 4:
                raise ValueError(f"{where}: indented as a code block: {line!r}")
            elif "scripts/analyze.py" in line:
                raise ValueError(f"{where}: a command outside a ```sh block: {line!r}")
        elif line == "```":
            blocks.append(block)
            block = None
        elif match := command.fullmatch(line):
            block.append(match.groups())
        else:
            raise ValueError(f"{where}: not a helper command: {line!r}")
    if block is not None:
        raise ValueError("docs/field-guide.md: the last code block is not closed")
    return blocks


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

    def test_field_guide_commands_run(self):
        # Each command is run as the guide writes it, from the repository root.
        commands = [command for block in guide_commands() for command in block]
        self.assertTrue(commands)
        for name, data in commands:
            with self.subTest(skill=name, input=data):
                result = subprocess.run(
                    [sys.executable, "-I", f"skills/{name}/scripts/analyze.py", data],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIsInstance(json.loads(result.stdout), dict)

    def test_field_guide_reads_every_code_block(self):
        run_it = "python3 skills/turn-taking-analysis/scripts/analyze.py a.json"
        found = [("turn-taking-analysis", "a.json")]
        text = f"Text.\n\n```sh\n{run_it}\n{run_it}\n```\n\n```sh\n{run_it}\n```\n"
        self.assertEqual(guide_commands(text), [found * 2, found])
        self.assertEqual(guide_commands("No block, and `code` in a line.\n"), [])
        # Each of these is a code block in Markdown, or a line that the reader
        # of the guide would not run as written. None may be passed over.
        refused = {
            "another line in a block": f"```sh\ncd foo\n{run_it}\n```\n",
            "a comment in a block": f"```sh\n# first\n{run_it}\n```\n",
            "a flag": f"```sh\n{run_it} --fast\n```\n",
            "a blank line in a block": f"```sh\n{run_it}\n\n```\n",
            "a fence of tildes": "~~~sh\ncd foo\n~~~\n",
            "a fence of tildes, no word": "~~~\ncd foo\n~~~\n",
            "an indented fence": "   ```sh\n   cd foo\n   ```\n",
            "a fence after a tab": "\t```sh\ncd foo\n```\n",
            "a fence in a list item": "- ```sh\n  cd foo\n  ```\n",
            "a fence in a numbered item": "1. ```sh\n   cd foo\n   ```\n",
            "a fence in a quote": "> ```sh\n> cd foo\n> ```\n",
            "a fence in a quote in a list": "- > ```sh\n  > cd foo\n",
            "a longer fence": "````sh\ncd foo\n````\n",
            "another word": "```bash\ncd foo\n```\n",
            "no word": "```\ncd foo\n```\n",
            "a space before the word": "``` sh\ncd foo\n```\n",
            "a word after sh": "```sh copy\ncd foo\n```\n",
            "a carriage return": f"```sh\r\n{run_it}\r\n```\r\n",
            "a block that is not closed": f"```sh\n{run_it}\n",
            "a closing fence with a space": f"```sh\n{run_it}\n``` \n",
            # Code without a fence: Markdown shows a line that is indented by
            # four columns or more as a code block.
            "four spaces": f"Text.\n\n    {run_it}\n",
            "four spaces at the start": f"    {run_it}\n",
            "a tab": f"Text.\n\n\t{run_it}\n",
            "two spaces and a tab": f"Text.\n\n  \t{run_it}\n",
            "four spaces, not a command": "Text.\n\n    cd foo\n",
            "five spaces in a list": f"- Item.\n\n     {run_it}\n",
            # A command that is not in a block at all.
            "a command in a line": f"Run `{run_it}` first.\n",
            "a command alone on a line": f"{run_it}\n",
            "a command in HTML": f"<pre>\n{run_it}\n</pre>\n",
            "a command in one line of HTML": f"<pre><code>{run_it}</code></pre>\n",
            "a command after three spaces": f"   {run_it}\n",
        }
        # Up to three columns of indentation are not code.
        self.assertEqual(guide_commands("1. Item.\n   More of it.\n  Text.\n"), [])
        for case, text in refused.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                guide_commands(text)

    def test_field_guide_array_commands_and_prose(self):
        # The scenario runs two data-readiness skills and then an analysis: its
        # one code block holds these three commands, on the examples that the
        # numbers of the two tests below are taken from.
        section = guide_section("Recorder arrays")
        self.assertEqual(
            guide_commands(section),
            [
                [
                    (name, f"skills/{name}/examples/input.json")
                    for name in ("recorder-clock-alignment", "tdoa-localization")
                ]
                + [("turn-taking-analysis", "examples/whales.json")]
            ],
        )
        # The numbers that the scenario states. Each is derived in one of the
        # two tests below, and the text of the guide has to state the same
        # number.
        stated = " ".join(section.split())
        for number in (
            "the second clock is 3 s ahead at the first sync event",
            "gains 50 parts per million",
            "reaches 0.25 s after 5000 s",
            "place the source at (500, 200) m",
            "move it by about 5 m",
            "Leave the 3 s of step 1 in the arrival",
            "gaps of −0.25 s and +0.50 s",
            "The source is 480 m from the first hydrophone",
            "the call left 0.3125 s before it arrived there",
        ):
            with self.subTest(stated=number):
                self.assertIn(number, stated)

    def test_field_guide_array_clock(self):
        clock = run(
            "recorder-clock-alignment", **example_input("recorder-clock-alignment")
        )
        self.assertEqual(clock["outcome"], "pass")
        # By construction of the example: the second clock reads 3 s more at the
        # first sync event and gains 1 s in every 20000 s, which is 50 ppm.
        self.assertEqual(clock["offset_at_first_event_s"], 3)
        self.assertEqual(clock["drift_ppm"], 50)
        # By hand: 50 ppm over 5000 s is 5000 * 50 / 1e6 = 0.25 s, the size of
        # the overlap in examples/whales.json.
        drift_s = clock["drift_ppm"] * 5000 / 1e6
        self.assertEqual(drift_s, 0.25)
        whales = json.loads(read_utf8(ROOT / "examples/whales.json"))
        # The second gap, +0.50 s, is the value of FIELD_EXAMPLES above.
        self.assertEqual(run("turn-taking-analysis", **whales)["gaps_s"][0], -drift_s)

    def test_field_guide_array_position(self):
        array = example_input("tdoa-localization")
        located = run("tdoa-localization", **array)
        self.assertEqual(located["outcome"], "pass")
        # By construction of the example: the source is at (500, 200) m.
        self.assertEqual(located["position_m"], [500, 200])
        # The shift is checked by an independent calculation in
        # tests/test_tdoa_localization.py. The guide rounds it to a whole metre.
        self.assertEqual(round(located["largest_position_shift_m"]), 5)
        # By hand: the first hydrophone is at (788, 584) m, which is 288 m and
        # 384 m from the source, so 480 m away (3 : 4 : 5, times 96). At
        # 1536 m/s the call needs 480 / 1536 = 0.3125 s to get there.
        self.assertEqual(located["reference_sensor"], "h1")
        self.assertEqual(array["sensors"]["h1"], [788, 584])
        self.assertEqual((788 - 500) ** 2 + (584 - 200) ** 2, 480**2)
        self.assertEqual(480 / array["sound_speed_m_s"], 0.3125)

        # The 3 s of the clock example, which the test above derives, left in
        # the arrival at one hydrophone.
        # By hand: the two hydrophones farthest apart, h3 and h4, are 3072 m
        # and 768 m apart along the axes, so about 3167 m. No two arrivals of
        # one call can then differ by more than 3167 / (1536 - 8) + 2 * 0.001,
        # about 2.074 s. Before the change h1 hears the call first and h2 0.5 s
        # later, so the changed arrival is at least 3 s after that of h1, or,
        # for h1 itself, 2.5 s after that of h2.
        for name in array["sensors"]:
            with self.subTest(late=name):
                arrivals = dict(array["arrivals_s"])
                arrivals[name] += 3
                late = run("tdoa-localization", **{**array, "arrivals_s": arrivals})
                self.assertEqual(late["outcome"], "finding")
                self.assertIn(
                    sorted({"h1", "h2" if name == "h1" else name}),
                    [sorted(pair) for pair in late["impossible_pairs"]],
                )
                self.assertIsNone(late["position_m"])

    def test_field_guide_call_types(self):
        # The scenario clusters calls, scores the clusters, then counts records
        # shared by the selection and the test. Each command runs the worked
        # example of its own skill. The phrases are the numbers the guide states.
        section = guide_section("Birds · call types")
        self.assertEqual(
            guide_commands(section),
            [
                [
                    (name, f"skills/{name}/examples/input.json")
                    for name in (
                        "unsupervised-unit-discovery",
                        "cluster-validation-indices",
                        "circular-analysis-audit",
                    )
                ]
            ],
        )
        stated = " ".join(section.split())
        for number in (
            "assignments 0, 0, 1 and 1",
            "2 iterations",
            "centers are (0, 0.5) and (9, 8.5)",
            "Expect `finding`: 6 items in 2 clusters",
            "the second partition also has 2 clusters",
            "The silhouette of a is 0.625",
            "the silhouette of c is 0.25",
            "Each cluster holds 3 items",
            "silhouette 0.513889 is below min_silhouette 0.600000",
            "adjusted Rand index 0.324324 is below min_adjusted_rand 0.500000",
            "Expect `finding`: 3 steps, 1 test and 8 records",
            "shares 2 of 3 records with the selection clustering",
            "share 0.666667, above max_shared_share 0.000000",
            "shares 0 records with threshold",
            "that share is 0.0",
        ):
            with self.subTest(stated=number):
                self.assertIn(number, stated)

        units = run(
            "unsupervised-unit-discovery",
            **example_input("unsupervised-unit-discovery"),
        )
        # By construction of the example: two pairs of points, two iterations.
        self.assertEqual(units["assignments"], [0, 0, 1, 1])
        self.assertEqual(units["iterations"], 2)
        self.assertEqual(units["centers"], [[0, 0.5], [9, 8.5]])

        scored = run(
            "cluster-validation-indices",
            **example_input("cluster-validation-indices"),
        )
        self.assertEqual(scored["outcome"], "finding")
        self.assertEqual(scored["item_count"], 6)
        self.assertEqual(scored["cluster_count"], 2)
        self.assertEqual(scored["other_cluster_count"], 2)
        by_item = {row["item"]: row["silhouette"] for row in scored["silhouettes"]}
        self.assertEqual(by_item["a"], 0.625)
        self.assertEqual(by_item["c"], 0.25)
        self.assertEqual([row["count"] for row in scored["clusters"]], [3, 3])
        # The guide quotes the six decimals the reasons print.
        self.assertEqual(
            scored["reasons"],
            [
                "silhouette 0.513889 is below min_silhouette 0.600000",
                "adjusted Rand index 0.324324 is below min_adjusted_rand 0.500000",
            ],
        )

        audited = run(
            "circular-analysis-audit", **example_input("circular-analysis-audit")
        )
        self.assertEqual(audited["outcome"], "finding")
        self.assertEqual(audited["step_count"], 3)
        self.assertEqual(audited["test_count"], 1)
        self.assertEqual(audited["record_count"], 8)
        clustering, threshold = audited["pairs"]
        self.assertEqual(clustering["selection"], "clustering")
        self.assertEqual(clustering["shared_count"], 2)
        self.assertEqual(clustering["test_record_count"], 3)
        self.assertEqual(threshold["selection"], "threshold")
        self.assertEqual(threshold["shared_count"], 0)
        self.assertEqual(threshold["shared_share"], 0.0)
        self.assertEqual(
            audited["reasons"],
            [
                "test \"evaluation\" shares 2 of 3 records with selection "
                "\"clustering\", share 0.666667, above max_shared_share 0.000000"
            ],
        )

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
