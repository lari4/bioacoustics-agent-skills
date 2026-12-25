"""Read skill frontmatter and generate the skill catalog from it.

Run `python3 tools/catalog.py` to rewrite skills/catalog.json and the catalog
section of README.md.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = "<!-- catalog:start -->"
END = "<!-- catalog:end -->"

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


def catalog_entry(name, text):
    front = read_frontmatter(text)
    metadata = front.get("metadata", {})
    for key in ("category", "status", "template"):
        if key not in metadata:
            raise ValueError(f"{name}: missing metadata.{key}")
    if metadata["category"] not in CATEGORIES:
        raise ValueError(f"{name}: unknown category: {metadata['category']}")
    return {
        "name": name,
        "summary": front["description"].split(" Use when ")[0],
        "description": front["description"],
        "category": metadata["category"],
        "status": metadata["status"],
        "template": metadata["template"],
        "path": f"skills/{name}/SKILL.md",
    }


def build_catalog(root):
    """Return one entry per skill, by category, then in tests/cases.json order."""
    cases = list(json.loads((root / "tests/cases.json").read_text(encoding="utf-8")))
    skills = []
    for file in root.glob("skills/*/SKILL.md"):
        name = file.parent.name
        if name not in cases:
            raise ValueError(f"{name}: missing from tests/cases.json")
        skills.append(catalog_entry(name, file.read_text(encoding="utf-8")))
    categories = list(CATEGORIES)
    return sorted(
        skills,
        key=lambda skill: (
            categories.index(skill["category"]),
            cases.index(skill["name"]),
        ),
    )


def catalog_row(skill):
    mark = " (sources pending)" if skill["status"] == "sources-pending" else ""
    summary = skill["summary"].replace("|", "\\|")
    return f"| [{skill['name']}]({skill['path']}){mark} | {summary} |"


def catalog_section(skills):
    blocks = []
    for slug, title in CATEGORIES.items():
        rows = [catalog_row(skill) for skill in skills if skill["category"] == slug]
        if rows:
            table = ["| Skill | When to use it |", "| --- | --- |", *rows]
            blocks += [f"## {title} · {len(rows)}", "\n".join(table)]
    if any(skill["status"] == "sources-pending" for skill in skills):
        blocks.append(
            "Sources pending: at least one formula or threshold is not yet "
            "confirmed against a primary source."
        )
    return "\n\n".join(blocks)


def render_readme(text, skills):
    """Return the README text with a current headline count and catalog section."""
    for marker in (START, END):
        if text.count(marker) != 1:
            raise ValueError(
                f"README.md: expected one {marker}, found {text.count(marker)}"
            )
    if text.index(END) < text.index(START):
        raise ValueError(f"README.md: {END} is above {START}")
    before, rest = text.split(START)
    after = rest.split(END)[1]
    text = f"{before}{START}\n\n{catalog_section(skills)}\n\n{END}{after}"
    text, found = re.subn(
        r"^\*\*\d+ portable skills",
        f"**{len(skills)} portable skills",
        text,
        flags=re.MULTILINE,
    )
    if found != 1:
        raise ValueError(
            f"README.md: expected one headline '**<n> portable skills', found {found}"
        )
    return text


def generate(root):
    """Return the text of each generated file, keyed by path relative to root."""
    skills = build_catalog(root)
    readme = (root / "README.md").read_text(encoding="utf-8")
    return {
        "skills/catalog.json": json.dumps(
            {"skills": skills}, indent=2, ensure_ascii=False
        )
        + "\n",
        "README.md": render_readme(readme, skills),
    }


if __name__ == "__main__":
    for path, content in generate(ROOT).items():
        (ROOT / path).write_text(content, encoding="utf-8")
        print(f"wrote {path}")
