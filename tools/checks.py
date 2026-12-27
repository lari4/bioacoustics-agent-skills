"""Lint skills. Each check returns a list of problems, empty when all is well."""

import ast
import re
import sys
from datetime import date, timedelta
from itertools import takewhile

from catalog import USE_WHEN, VOCABULARIES, read_utf8, unknown_value

DESCRIPTION_LIMIT = 400

# Standard-library modules a skill may import. None opens a network connection
# or starts a process.
ALLOWED_MODULES = frozenset(
    (
        "bisect cmath collections csv datetime decimal fractions functools heapq io "
        "itertools json math operator pathlib random re statistics string sys "
        "unicodedata"
    ).split()
)
# Public names in allowed modules that happen to be called like another module.
SHARED_NAMES = frozenset(("collections.abc", "datetime.time", "sys.platform"))
# Builtins that would let a file import or run code the check cannot see.
FORBIDDEN_NAMES = frozenset(("__builtins__", "__import__", "eval", "exec", "compile"))

# Template 2: body sections of SKILL.md, sources table, helper outcomes.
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

HEADING = re.compile(r"##[ \t]+(.+?)[ \t]*")
LIST_MARKER = r"(?:[-*+]|[0-9]+[.)]) +"
# The line that opens a fenced code block, with any list markers before the fence.
# A backtick fence has no other backtick on its line; otherwise it is inline code.
FENCE = re.compile(rf"( *(?:{LIST_MARKER})*)(`{{3,}}(?!.*`)|~{{3,}})")
# An indented line that continues the bullet above it and is not a list item itself.
CONTINUATION = re.compile(rf" +(?=\S)(?!{LIST_MARKER})")


def pointer_problems(name, exclusions, known_names):
    # Splitting on a captured group gives: case, skill, case, skill, ..., ending.
    parts = re.split(r" \(use ([^()]*)\)", exclusions)
    cases, pointers, ending = parts[:-1:2], parts[1::2], parts[-1]
    if not pointers:
        return ["the 'Not for' part has no '(use <skill>)' pointer"]
    well_formed = (
        ending == "."
        and all(re.match(r" or \S", case) for case in cases[1:])
        # A second sentence, or a pointer in another spelling, would go unread.
        and not any(re.search(r"\. |\(\s*used?\b", case, re.I) for case in cases)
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
            f"description: {len(description)} characters, "
            f"at most {DESCRIPTION_LIMIT} allowed"
        )
    if description != " ".join(description.split()):
        problems.append("description: only single spaces may separate the words")
        return problems
    summary, *rest = description.split(USE_WHEN)
    if len(rest) != 1:
        problems.append(f"description: expected one '{USE_WHEN}', found {len(rest)}")
        return problems
    if summary.startswith(USE_WHEN.lstrip()):
        problems.append("description: a summary must come before 'Use when'")
    if not re.search(r".\.$", summary):
        problems.append("description: the summary must be text that ends with a period")
    triggers, *exclusions = rest[0].split(" Not for ")
    if not re.search(r".\.$", triggers):
        problems.append(
            "description: the 'Use when' part must be text that ends with a period"
        )
    if len(exclusions) != 1:
        problems.append(
            "description: expected one ' Not for ' after ' Use when ', "
            f"found {len(exclusions)}"
        )
        return problems
    return problems + [
        f"description: {problem}"
        for problem in pointer_problems(name, exclusions[0], known_names)
    ]


def check_metadata(metadata):
    """Check that the required keys hold values from the closed vocabularies."""
    problems = []
    for key, allowed in VOCABULARIES.items():
        if key not in metadata:
            problems.append(f"missing metadata.{key}")
        elif metadata[key] not in allowed:
            problems.append(unknown_value(key, metadata[key]))
    template = metadata.get("template", "2")  # A missing key is reported above.
    if metadata.get("status") == "sources-pending" and template != "2":
        problems.append("metadata.status: sources-pending is only for template 2")
    return problems


def is_allowed(module):
    return module.split(".")[0] in ALLOWED_MODULES


def is_forbidden_import(module, name):
    """Tell whether 'from module import name' takes a private name or a module.

    Allowed modules hold modules that are not allowed as attributes, such as
    random._os.
    """
    if f"{module}.{name}" in SHARED_NAMES:
        return False
    return name.startswith("_") or (
        name in sys.stdlib_module_names and not is_allowed(name)
    )


def node_problems(node):
    if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
        return [f"use of {node.id}"]
    modules, names = [], []
    if isinstance(node, ast.Import):
        modules = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        if node.level:
            return [f"relative import: {'.' * node.level}{node.module or ''}"]
        modules = [node.module]
        if is_allowed(node.module):
            names = [alias.name for alias in node.names]
    return [
        f"module outside the allowlist: {module}"
        for module in modules
        if not is_allowed(module)
    ] + [
        f"private or module name: {node.module}.{name}"
        for name in names
        if is_forbidden_import(node.module, name)
    ]


def check_offline(path, source):
    """Check that a Python file imports only allowed standard-library modules.

    The check reads import statements and bare names. It does not follow
    attributes, such as random._os.
    """
    try:
        tree = ast.parse(source)
    # Python 3.11.0 to 3.11.3 raise ValueError for a null byte, not SyntaxError.
    except (SyntaxError, ValueError) as error:
        return [f"{path}: does not parse: {error}"]
    return [
        f"{path}: line {node.lineno}: {problem}"
        for node in ast.walk(tree)
        for problem in node_problems(node)
    ]


def rendered_lines(text):
    """Return the lines of a Markdown text with fenced code blanked, and problems.

    A problem is anything that could hide the text after it from a reader but not
    from the checks. The rules are stricter than Markdown, so that no list or
    paragraph around a block has to be followed. The first block that breaks them
    ends the reading.
    """
    lines, problems, fence, opened, indent, above = [], [], "", 0, 0, ""
    # Not splitlines, which also splits at characters Markdown keeps in a line.
    for number, line in enumerate(text.split("\n"), 1):
        spaced = line.expandtabs(4)
        mark = spaced.strip(" ")
        depth = len(spaced) - len(spaced.lstrip(" "))
        opening = FENCE.match(spaced)
        if fence:
            closes = mark.startswith(fence) and set(mark) == {fence[0]}
            if (closes and depth != indent) or (mark and depth < indent):
                problem = "must be indented like the opening fence of its code block"
                return lines, [*problems, f"line {number}: {problem}"]
            if closes:
                fence = ""
            line = ""
        elif opening:
            opened = number
            before, fence = opening.groups()
            indent = len(before)
            if before.strip() and above:
                problem = "a code block after a list marker needs a blank line above it"
                return lines, [*problems, f"line {number}: {problem}"]
            line = ""
        elif "<!--" in line:
            problems.append(
                f"line {number}: a line must not contain '<!--'; "
                "delete the comment, or move it into a code block"
            )
        elif mark.startswith("<"):
            problems.append(
                f"line {number}: a line must not start with '<'; "
                "start it with a word, or put the expression in backticks"
            )
        lines.append(line)
        above = mark
    if fence:
        problems.append(
            f"line {opened}: this fence opens a code block that is not closed; "
            f"add a closing {fence} or check the fences above it"
        )
    return lines, problems


def section_lines(lines, title):
    """Return the numbered lines between a heading and the next one."""
    numbered = iter(enumerate(lines, 1))
    for _, line in numbered:
        heading = HEADING.fullmatch(line)
        if heading and heading[1] == title:
            break
    return takewhile(lambda item: not HEADING.fullmatch(item[1]), numbered)


def related_problems(name, written, lines, known_names):
    """Check the bullets of Related skills.

    written holds the lines of the page as they are in the file, and lines the
    same lines with fenced code blanked.
    """
    bullets, above = [], ""
    for number, line in section_lines(lines, "Related skills"):
        # Only a line of a code block differs from the line that was written.
        if line != written[number - 1]:
            problem = (
                "a code block is not allowed in this section; "
                "write its text as a bullet or move the block"
            )
            return [f"line {number}: Related skills: {problem}"]
        # A tab after a list marker counts as the space that Markdown reads.
        if above.strip() and CONTINUATION.match(line.expandtabs(4)):
            bullets[-1][1] += f" {line.strip()}"
        elif line.strip():
            bullets.append([number, line])
        above = line
    if not bullets:
        return ["Related skills: no skill is named"]
    problems = []
    for number, bullet in bullets:
        label = f"line {number}: Related skills"
        match = re.fullmatch(r"- `([^`]+)`: \S.*", bullet)
        if not match:
            problems.append(
                f"{label}: expected '- `skill-name`: when to use it instead', "
                f"found {bullet!r}"
            )
        elif match[1] == name:
            problems.append(f"{label}: the skill names itself")
        elif match[1] not in known_names:
            problems.append(f"{label}: no such skill: {match[1]}")
    return problems


def is_junk(path):
    """Tell whether a path is one that systems create and git ignores."""
    return any(part.startswith(".") or part == "__pycache__" for part in path.parts)


def reference_problems(folder, text):
    paths = [file.relative_to(folder) for file in folder.glob("references/**/*")]
    files = {
        path.as_posix()
        for path in paths
        if (folder / path).is_file() and not is_junk(path)
    }
    problems = [] if SOURCES_FILE in files else [f"missing {SOURCES_FILE}"]
    for file in sorted(files):
        # The path must not be part of a longer one, such as table.jsonl. It may
        # start with ./ as a relative link does.
        named = rf"(?<![\w./-])(?:\./)?{re.escape(file)}(?![\w/-]|\.\w)"
        if not re.search(named, text):
            problems.append(f"SKILL.md: does not name {file}")
    return problems


def check_sections_and_references(folder, known_names):
    """Check the SKILL.md sections and the references of a template 2 skill."""
    try:
        text = read_utf8(folder / "SKILL.md")
    except ValueError as error:
        return [str(error)]
    lines, problems = rendered_lines(text)
    if problems:
        return [f"SKILL.md: {problem}" for problem in problems]
    titles = [match[1] for match in map(HEADING.fullmatch, lines) if match]
    found = [title for title in titles if title in SECTIONS]
    if found != list(SECTIONS):
        problems.append(
            "expected each section once, outside code blocks and in this order: "
            f"{', '.join(SECTIONS)}; found: {', '.join(found)}"
        )
    if "Related skills" in found:
        written = text.split("\n")
        problems += related_problems(folder.name, written, lines, known_names)
    return [
        *(f"SKILL.md: {problem}" for problem in problems),
        *reference_problems(folder, text),
    ]


def date_problems(value):
    try:
        checked = date.fromisoformat(value)
    except ValueError:
        checked = None
    # fromisoformat also reads other forms, such as 20260131.
    if checked is None or checked.isoformat() != value:
        return [f"Checked is not a YYYY-MM-DD date: {value}"]
    # The author's day may already have started where the suite runs a day behind.
    if checked > date.today() + timedelta(days=1):
        return [f"Checked is in the future: {value}"]
    return []


def row_problems(cells):
    if len(cells) != len(SOURCES_HEADER) or not all(cells):
        return [f"expected {len(SOURCES_HEADER)} filled cells between pipes"]
    checked, confirmed = cells[2:]
    problems = date_problems(checked)
    if not re.fullmatch(r"yes|no([:,] .+)?", confirmed):
        problems.append(f"Confirmed must be 'yes', 'no' or 'no: <reason>': {confirmed}")
    return problems


def table_cells(line):
    """Split a table row on its pipes; an escaped pipe belongs to the cell."""
    cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)]
    if cells[0] or cells[-1]:
        return []
    return cells[1:-1]


def check_sources(text, status):
    """Check the table in references/sources.md and its agreement with the status."""
    lines, problems = rendered_lines(text)
    if problems:
        return [f"sources.md: {problem}" for problem in problems]
    # Every line with a pipe belongs to the table, so no row is skipped unread.
    numbers = [number for number, line in enumerate(lines) if "|" in line]
    # Markdown shows a line indented by four columns as code, not as a table row.
    indented = [
        number for number in numbers if lines[number].expandtabs(4).startswith("    ")
    ]
    if indented:
        return [
            f"sources.md: line {number + 1}: a table line must not be indented by "
            "four or more columns, where Markdown shows it as code"
            for number in indented
        ]
    table = [table_cells(lines[number]) for number in numbers]
    if (
        len(table) < 2
        or table[0] != SOURCES_HEADER
        or len(table[1]) != len(SOURCES_HEADER)
        or not all(re.fullmatch(":?-+:?", cell) for cell in table[1])
        or numbers[-1] - numbers[0] != len(numbers) - 1
    ):
        return [
            "sources.md: expected one table on consecutive lines, no pipe outside "
            f"it, and the header | {' | '.join(SOURCES_HEADER)} |"
        ]
    rows = [(number + 1, cells) for number, cells in zip(numbers, table)][2:]
    if not rows:
        return ["sources.md: the table has no rows"]
    problems = [
        f"sources.md: line {number}: {problem}"
        for number, cells in rows
        for problem in row_problems(cells)
    ]
    if problems:
        return problems
    unconfirmed = [number for number, cells in rows if cells[-1] != "yes"]
    if unconfirmed and status != "sources-pending":
        return [
            f"sources.md: line {number}: an unconfirmed row needs status sources-pending"
            for number in unconfirmed
        ]
    if status == "sources-pending" and not unconfirmed:
        return ["sources.md: status sources-pending needs an unconfirmed row"]
    return []


def check_outcome(output):
    """Check the outcome and reasons in the output of a template 2 helper."""
    if not isinstance(output, dict):
        return ["output: expected a JSON object"]
    outcome, reasons = output.get("outcome"), output.get("reasons")
    problems = []
    if outcome not in OUTCOMES:
        problems.append(
            f"output: unknown outcome: {outcome}; use one of: {', '.join(OUTCOMES)}"
        )
    if not isinstance(reasons, list) or not all(
        isinstance(reason, str) and reason.strip() for reason in reasons
    ):
        problems.append("output: reasons must be a list of non-empty strings")
    elif not reasons and outcome != "pass":
        problems.append(f"output: outcome {outcome} needs a reason")
    return problems


def check_template_rules(folder, metadata, output, known_names):
    """Run the checks that the template of a skill asks for; template 1 has none."""
    if metadata["template"] != "2":
        return []
    problems = check_sections_and_references(folder, known_names)
    problems += check_outcome(output)
    sources = folder / SOURCES_FILE
    if sources.is_file():
        try:
            problems += check_sources(read_utf8(sources), metadata["status"])
        except ValueError as error:
            problems.append(str(error))
    return problems
