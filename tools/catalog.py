"""Read skill frontmatter, the single source of truth for the skill catalog."""

import json
import re

KEYS = ("name", "description", "license", "metadata")

# Slug to title, in the order the README shows the categories.
CATEGORIES = {
    "bioacoustics": "Bioacoustics",
    "animal-communication": "Animal communication",
    "research-quality": "Research quality",
}
STATUSES = ("checked", "cross-taxon-example", "sources-pending")
TEMPLATES = ("1", "2")


def frontmatter_lines(text):
    lines = text.split("\n")
    if lines[0] != "---":
        raise ValueError("frontmatter: missing opening ---")
    if "---" not in lines[1:]:
        raise ValueError("frontmatter: missing closing ---")
    return lines[1 : lines.index("---", 1)]


def json_string(key, value):
    try:
        decoded = json.loads(value)
    except ValueError:
        decoded = None
    if not isinstance(decoded, str):
        raise ValueError(f"frontmatter: {key} is not a valid JSON string: {value}")
    return decoded


def is_number(value):
    try:
        float(value)
    except ValueError:
        return False
    return True


def scalar(key, value):
    if not value:
        raise ValueError(f"frontmatter: missing value: {key}")
    if key == "description" or value.startswith('"'):
        return json_string(key, value)
    # YAML reads a bare 2 as a number; the Agent Skills specification defines
    # metadata as a map of string to string.
    if key.startswith("metadata.") and is_number(value):
        raise ValueError(f"frontmatter: {key} must be quoted: {value}")
    return value


def read_frontmatter(text):
    """Return the frontmatter of a SKILL.md text; metadata is a nested dict.

    Only the subset in use is accepted. Anything else raises ValueError, so a
    file is never half-read.
    """
    front = {}
    in_metadata = False
    for line in frontmatter_lines(text):
        if not line.strip():
            continue
        if "\t" in line:
            raise ValueError(f"frontmatter: tab character: {line!r}")
        if line.lstrip().startswith("#"):
            raise ValueError(f"frontmatter: comment line: {line!r}")
        match = re.fullmatch(r"( *)([^ :][^:]*):(?: (.*))?", line)
        if not match:
            raise ValueError(f"frontmatter: expected 'key: value': {line!r}")
        indent, key, value = len(match[1]), match[2], (match[3] or "").strip()
        if indent not in ((0, 2) if in_metadata else (0,)):
            raise ValueError(f"frontmatter: unexpected indentation: {line!r}")
        target, label = front, key
        if indent:
            target, label = front["metadata"], f"metadata.{key}"
        elif key not in KEYS:
            raise ValueError(f"frontmatter: unknown key: {key}")
        if key in target:
            raise ValueError(f"frontmatter: duplicate key: {label}")
        if not indent:
            in_metadata = key == "metadata"
        if label == "metadata":
            if value:
                raise ValueError("frontmatter: metadata must be a block")
            front["metadata"] = {}
        else:
            target[key] = scalar(label, value)
    for key in ("name", "description"):
        if key not in front:
            raise ValueError(f"frontmatter: missing {key}")
    if front.get("metadata") == {}:
        raise ValueError("frontmatter: empty metadata block")
    return front
