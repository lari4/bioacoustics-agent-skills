"""Lint skills. Each check returns a list of problems, empty when all is well."""

import ast
import re
from datetime import date

from catalog import CATEGORIES, STATUSES, TEMPLATES

DESCRIPTION_LIMIT = 400
VOCABULARIES = {"category": CATEGORIES, "status": STATUSES, "template": TEMPLATES}

# Standard-library modules a skill may import. None opens a network connection
# or starts a process.
ALLOWED_MODULES = frozenset(
    (
        "bisect cmath collections csv datetime decimal fractions functools heapq io "
        "itertools json math operator pathlib random re statistics string sys"
    ).split()
)
# Builtins that would let a file import or run code the check cannot see.
FORBIDDEN_CALLS = frozenset(("__import__", "eval", "exec", "compile"))

# Version 2 template: body sections of SKILL.md, sources table, helper outcomes.
SECTIONS = (
    "Input contract",
    "Procedure",
    "Local check",
    "Interpretation and handoff",
    "Related skills",
    "Gotchas",
)
SOURCES_FILE = "references/sources.md"
SOURCES_HEADER = ["Formula or threshold", "Source", "Checked", "Confirmed"]
OUTCOMES = ("pass", "finding", "undetermined")


def ends_with_period(text):
    return re.fullmatch(r"\S.*\.", text) is not None


def pointer_problems(name, exclusions, known_names):
    # Splitting on a captured group gives: case, skill, case, skill, ..., ending.
    parts = re.split(r" \(use ([^()]*)\)", exclusions)
    cases, pointers, ending = parts[:-1:2], parts[1::2], parts[-1]
    if not pointers:
        return ["the 'Not for' part has no '(use <skill>)' pointer"]
    well_formed = (
        ending == "."
        and re.match(r"\S", cases[0])
        and all(re.match(r" or \S", case) for case in cases[1:])
    )
    problems = []
    if not well_formed:
        problems.append(
            "the 'Not for' part must read "
            "'<case> (use <skill>)[ or <case> (use <skill>)]... .'"
        )
    for pointer in pointers:
        if pointer == name:
            problems.append("pointer to itself")
        elif pointer not in known_names:
            problems.append(f"pointer to an unknown skill: {pointer}")
    return problems


def check_description(name, description, known_names):
    """Check '<summary> Use when <triggers>. Not for <case> (use <skill>).'"""
    problems = []
    if len(description) > DESCRIPTION_LIMIT:
        problems.append(
            f"description has {len(description)} characters, "
            f"at most {DESCRIPTION_LIMIT} allowed"
        )
    summary, *rest = description.split(" Use when ")
    if len(rest) != 1:
        problems.append(f"description: expected one ' Use when ', found {len(rest)}")
    else:
        if not ends_with_period(summary):
            problems.append("description: the summary must end with a period")
        triggers, *exclusions = rest[0].split(" Not for ")
        if not ends_with_period(triggers):
            problems.append("description: the 'Use when' part must end with a period")
        if len(exclusions) != 1:
            problems.append(
                "description: expected one ' Not for ' after ' Use when ', "
                f"found {len(exclusions)}"
            )
        else:
            problems += [
                f"description: {problem}"
                for problem in pointer_problems(name, exclusions[0], known_names)
            ]
    return [f"{name}: {problem}" for problem in problems]


def check_metadata(name, metadata):
    """Check that the required keys hold values from the closed vocabularies."""
    problems = []
    for key, allowed in VOCABULARIES.items():
        if key not in metadata:
            problems.append(f"missing metadata.{key}")
        elif metadata[key] not in allowed:
            problems.append(f"unknown metadata.{key}: {metadata[key]}")
    if metadata.get("status") == "sources-pending" and metadata.get("template") == "1":
        problems.append("status sources-pending is only for template 2")
    return [f"{name}: {problem}" for problem in problems]


def node_problems(node):
    if isinstance(node, ast.ImportFrom) and node.level:
        return [f"relative import: {'.' * node.level}{node.module or ''}"]
    if isinstance(node, ast.Call):
        called = node.func.id if isinstance(node.func, ast.Name) else None
        return [f"call to {called}"] if called in FORBIDDEN_CALLS else []
    if isinstance(node, ast.Import):
        modules = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        modules = [node.module]
    else:
        modules = []
    return [
        f"module outside the allowlist: {module}"
        for module in modules
        if module.split(".")[0] not in ALLOWED_MODULES
    ]


def check_offline(path, source):
    """Check that a Python file imports only allowed standard-library modules."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"{path}: does not parse: {error}"]
    return [
        f"{path}: line {node.lineno}: {problem}"
        for node in ast.walk(tree)
        for problem in node_problems(node)
    ]


def section_problems(titles):
    missing = [title for title in SECTIONS if title not in titles]
    problems = [f"missing section: {title}" for title in missing]
    found = [title for title in titles if title in SECTIONS]
    if found != [title for title in SECTIONS if title in titles]:
        problems.append(
            f"sections must appear once and in this order: {', '.join(SECTIONS)}"
        )
    return problems


def related_problems(name, body, known_names):
    # An indented line continues the bullet above it.
    lines = re.sub(r"\n +(?=\S)", " ", body).splitlines()
    lines = [line for line in lines if line.strip()]
    problems = [] if lines else ["Related skills: no skill is named"]
    for line in lines:
        match = re.fullmatch(r"- `([^`]+)`: \S.*", line)
        if not match:
            problems.append(
                "Related skills: expected '- `skill-name`: when to use it instead', "
                f"found {line!r}"
            )
        elif match[1] == name:
            problems.append("related skill is the skill itself")
        elif match[1] not in known_names:
            problems.append(f"related skill does not exist: {match[1]}")
    return problems


def reference_problems(folder, text):
    files = {
        file.relative_to(folder).as_posix()
        for file in folder.glob("references/**/*")
        if file.is_file()
    }
    problems = [] if SOURCES_FILE in files else [f"missing {SOURCES_FILE}"]
    for file in sorted(files):
        # The path must not be part of a longer one, such as table.jsonl.
        if not re.search(rf"(?<![\w/-]){re.escape(file)}(?![\w/-]|\.\w)", text):
            problems.append(f"SKILL.md does not name {file}")
    return problems


def check_template_v2(folder, known_names):
    """Check the SKILL.md sections and the references of a template 2 skill."""
    text = (folder / "SKILL.md").read_text(encoding="utf-8")
    # A line that starts with ## inside a code block is not a heading.
    prose = re.sub(r"^ *(```+|~~~+).*?^ *\1", "", text, flags=re.MULTILINE | re.DOTALL)
    parts = re.split(r"^## +(.+?) *$", prose, flags=re.MULTILINE)
    titles, bodies = parts[1::2], parts[2::2]
    problems = section_problems(titles)
    if "Related skills" in titles:
        related = bodies[titles.index("Related skills")]
        problems += related_problems(folder.name, related, known_names)
    problems += reference_problems(folder, text)
    return [f"{folder.name}: {problem}" for problem in problems]


def is_date(value):
    # fromisoformat also reads 20260131, so the shape is checked as well.
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None


def row_problems(cells):
    if len(cells) != len(SOURCES_HEADER) or not all(cells):
        return ["expected four filled cells between pipes"]
    checked, confirmed = cells[2:]
    problems = []
    if not is_date(checked):
        problems.append(f"Checked is not a YYYY-MM-DD date: {checked}")
    if not re.fullmatch(r"yes|no\b.*", confirmed):
        problems.append(f"Confirmed must be 'yes' or start with 'no': {confirmed}")
    return problems


def table_cells(line):
    """Split a table row on its pipes; an escaped pipe belongs to the cell."""
    before, *cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)]
    if before or not cells or cells.pop():
        return []
    return cells


def check_sources(name, text, status):
    """Check the table in references/sources.md and its agreement with the status."""
    # Every line with a pipe belongs to the table, so no row is skipped unread.
    table = [table_cells(line) for line in text.splitlines() if "|" in line]
    ruled = len(table) > 1 and all(re.fullmatch(":?-+:?", cell) for cell in table[1])
    if not ruled or len(table[1]) != 4 or table[0] != SOURCES_HEADER:
        header = " | ".join(SOURCES_HEADER)
        return [f"{name}: sources.md: expected one table with header | {header} |"]
    rows = table[2:]
    if not rows:
        return [f"{name}: sources.md: the table has no rows"]
    problems = [
        f"sources.md: row {number}: {problem}"
        for number, cells in enumerate(rows, 1)
        for problem in row_problems(cells)
    ]
    unconfirmed = any(cells and re.match(r"no\b", cells[-1]) for cells in rows)
    if unconfirmed and status != "sources-pending":
        problems.append("an unconfirmed row needs status sources-pending")
    if status == "sources-pending" and not unconfirmed:
        problems.append("status sources-pending needs an unconfirmed row")
    return [f"{name}: {problem}" for problem in problems]


def check_outcome(name, output):
    """Check the outcome and reasons in the output of a template 2 helper."""
    outcome, reasons = output.get("outcome"), output.get("reasons")
    problems = []
    if outcome not in OUTCOMES:
        problems.append(f"unknown outcome: {outcome}")
    if not isinstance(reasons, list) or not all(isinstance(r, str) for r in reasons):
        problems.append("reasons must be a list of strings")
    elif not reasons and outcome != "pass":
        problems.append(f"outcome {outcome} needs a reason")
    return [f"{name}: {problem}" for problem in problems]
