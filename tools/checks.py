"""Lint skills. Each check returns a list of problems, empty when all is well."""

import ast
import re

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
