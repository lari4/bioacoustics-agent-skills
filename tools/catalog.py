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
# Indentation, key and value. The value is absent in 'metadata:'.
LINE = re.compile(r"( *)([A-Za-z][A-Za-z0-9_-]*):(?: (.*))?")
# A bare value must be plain words, so that every YAML reader takes it as this
# same string. Numbers, comments, quotes and YAML syntax need double quotes, and
# so do the words YAML reads as a boolean or null.
PLAIN = re.compile(r"[A-Za-z][A-Za-z0-9._-]*( [A-Za-z0-9._-]+)*")
YAML_WORDS = ("true", "false", "null", "yes", "no", "on", "off")

# Slug to title, in the order the README shows the categories.
CATEGORIES = {
    "bioacoustics": "Bioacoustics",
    "animal-communication": "Animal communication",
    "research-quality": "Research quality",
    "data-readiness": "Data readiness",
}
STATUSES = ("checked", "cross-taxon-example", "sources-pending")
TEMPLATES = ("1", "2")
# The required metadata keys and the values each may hold.
VOCABULARIES = {"category": CATEGORIES, "status": STATUSES, "template": TEMPLATES}

# In a description, the text before this phrase is the summary.
USE_WHEN = " Use when "


def read_utf8(path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path.name} is not UTF-8: {error}") from error


def frontmatter_lines(text):
    lines = text.split("\n")
    if lines[0] != "---":
        raise ValueError("frontmatter: missing opening ---")
    if "---" not in lines[1:]:
        raise ValueError("frontmatter: missing closing ---")
    return lines[1 : lines.index("---", 1)]


def json_string(label, value):
    try:
        decoded = json.loads(value)
    except ValueError:
        decoded = None
    if not isinstance(decoded, str):
        raise ValueError(f"frontmatter: {label} is not a valid JSON string: {value}")
    # JSON accepts such an escape, but no UTF-8 file can hold the character.
    if re.search("[\ud800-\udfff]", decoded):
        raise ValueError(f"frontmatter: {label} has half of a surrogate pair: {value}")
    return decoded


def scalar(label, value):
    if not value:
        raise ValueError(f"frontmatter: missing value: {label}")
    if label == "description" or value.startswith('"'):
        decoded = json_string(label, value)
        # Quotes around nothing, or around spaces only, hold no value either.
        if not decoded.strip():
            raise ValueError(f"frontmatter: empty value: {label}")
        return decoded
    if not PLAIN.fullmatch(value) or value.lower() in YAML_WORDS:
        raise ValueError(f"frontmatter: {label} must be quoted: {value}")
    return value


def add(target, key, label, value):
    if key in target:
        raise ValueError(f"frontmatter: duplicate key: {label}")
    target[key] = value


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
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"frontmatter: expected 'key: value': {line!r}")
        indent, key, value = len(match[1]), match[2], (match[3] or "").strip()
        if indent == 2 and in_metadata:
            label = f"metadata.{key}"
            add(front["metadata"], key, label, scalar(label, value))
        elif indent:
            raise ValueError(f"frontmatter: unexpected indentation: {line!r}")
        elif key not in KEYS:
            raise ValueError(f"frontmatter: unknown key: {key}")
        elif key == "metadata" and value:
            raise ValueError("frontmatter: metadata must be a block")
        else:
            in_metadata = key == "metadata"
            add(front, key, key, {} if in_metadata else scalar(key, value))
    for key in ("name", "description"):
        if key not in front:
            raise ValueError(f"frontmatter: missing {key}")
    if front.get("metadata") == {}:
        raise ValueError("frontmatter: empty metadata block")
    return front


def unknown_value(key, value):
    """Return the message for a metadata value outside its vocabulary."""
    return (
        f"unknown metadata.{key}: {value}; use one of: {', '.join(VOCABULARIES[key])}"
    )


def catalog_entry(name, file):
    try:
        front = read_frontmatter(read_utf8(file))
    except ValueError as error:
        raise ValueError(f"{name}: {error}") from error
    metadata = front.get("metadata", {})
    for key in VOCABULARIES:
        if key not in metadata:
            raise ValueError(f"{name}: missing metadata.{key}")
    if metadata["category"] not in CATEGORIES:
        raise ValueError(f"{name}: {unknown_value('category', metadata['category'])}")
    return {
        "name": name,
        "summary": front["description"].split(USE_WHEN)[0],
        "description": front["description"],
        "category": metadata["category"],
        "status": metadata["status"],
        "template": metadata["template"],
        "path": f"skills/{name}/SKILL.md",
    }


def build_catalog(root):
    """Return one entry per skill, by category, then in tests/cases.json order."""
    cases = json.loads(read_utf8(root / "tests/cases.json"))
    files = {file.parent.name: file for file in root.glob("skills/*/SKILL.md")}
    missing = sorted(set(files) - set(cases))
    if missing:
        raise ValueError(f"{', '.join(missing)}: missing from tests/cases.json")
    skills = [catalog_entry(name, files[name]) for name in cases if name in files]
    # The sort is stable, so the order of the cases holds inside a category.
    return sorted(skills, key=lambda skill: list(CATEGORIES).index(skill["category"]))


def catalog_row(skill):
    mark = " (sources pending)" if skill["status"] == "sources-pending" else ""
    summary = skill["summary"].replace("|", "\\|")
    return f"| [{skill['name']}]({skill['path']}){mark} | {summary} |"


def catalog_section(skills):
    blocks = []
    for slug, title in CATEGORIES.items():
        rows = [catalog_row(skill) for skill in skills if skill["category"] == slug]
        if rows:
            table = ["| Skill | What it does |", "| --- | --- |", *rows]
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
        for skill in skills:
            if marker in skill["summary"]:
                raise ValueError(f"{skill['name']}: the summary contains {marker}")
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
    readme = read_utf8(root / "README.md")
    return {
        "skills/catalog.json": json.dumps(
            {"skills": skills}, indent=2, ensure_ascii=False
        )
        + "\n",
        "README.md": render_readme(readme, skills),
    }


def write_files(root, files):
    """Write the text of each file, keyed by path relative to root.

    Everything is encoded and written to drafts before the first file is
    replaced, so a failure never leaves a file cut short.
    """
    encoded = {root / path: text.encode("utf-8") for path, text in files.items()}
    drafts = {path: path.with_name(f"{path.name}.tmp") for path in encoded}
    try:
        for path, draft in drafts.items():
            draft.write_bytes(encoded[path])
        for path, draft in drafts.items():
            draft.replace(path)
    finally:
        for draft in drafts.values():
            draft.unlink(missing_ok=True)


if __name__ == "__main__":
    generated = generate(ROOT)
    write_files(ROOT, generated)
    for path in generated:
        print(f"wrote {path}")
