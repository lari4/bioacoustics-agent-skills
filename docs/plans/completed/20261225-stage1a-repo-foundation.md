# Stage 1a: Repository Foundation for Growth

## Overview

Prepare the repository to grow past 27 skills without weakening what makes it
distinct: every helper is offline, standard-library only, and every example runs
in CI.

Today five things block growth:

- the test suite hard-codes `len(CASES) == 27` and reads the description from
  a fixed line of each `SKILL.md`, so a new skill breaks the count and a
  frontmatter key placed above `description` breaks the parse;
- the README catalog is maintained by hand in three tables;
- the offline promise is stated in prose and not checked by a machine;
- descriptions are one short sentence (69 to 113 characters) with no trigger
  phrases and no pointer to the neighbouring skill, which is what an agent uses
  to choose between similar skills;
- the README promises Python 3.9+, CI tests 3.10 and 3.13, and the first
  consumer of these skills (the whales2human project) requires 3.11 or later.

This plan removes those blockers and defines the extended template that new
skills will follow. It adds no new skills. Stage 1b
(`docs/plans/20261225-stage1b-input-check-skills.md`) adds the first ten and
depends on this plan being merged.

Delivered as one pull request from branch `stage1a-repo-foundation`. The pull
request also carries the stage 1b plan file, so stage 1b can start from `main`.

## Context (from discovery)

- **Files involved**: `tests/test_skills.py`, `tests/cases.json`, `README.md`,
  `CONTRIBUTING.md`, `.github/workflows/test.yml`, `skills/*/SKILL.md`
  (frontmatter and one version phrase), new `tools/`, new `skills/catalog.json`,
  new `docs/skill-contract.md`.
- **Current skill layout**: `skills/<name>/{SKILL.md, LICENSE, scripts/analyze.py,
  examples/input.json, examples/output.json}`. Frontmatter is exactly three
  keys in a fixed order: `name`, `description` (a JSON-quoted string), `license`.
- **Current helper contract**: `analyze(d)` takes a dict and returns a dict; the
  CLI reads one JSON file and prints JSON. Unusable input makes the CLI exit
  non-zero with `Input error: ...`. Inside `analyze` the exception is usually
  `ValueError` or `KeyError`, but some helpers raise `TypeError` or
  `AttributeError` for wrongly typed input; the CLI catches all of them.
- **Tests today**: 31 tests. `test_guards` covers 6 skills with specific bad
  input; the other 21 have only the generic "empty input is rejected" check.
  `test_field_examples` runs four skills on cross-taxon examples.
- **Imports used by the 27 helpers today**: `json`, `sys`, `pathlib`, `math`,
  `collections`, `statistics`, `itertools`, `cmath`, `random`.
- **CI**: `.github/workflows/test.yml` runs
  `python -m unittest discover -s tests -v` on Python 3.10 and 3.13.
- **Known defect found during discovery**: `test_inventory` walks
  `ROOT.rglob("*.md")`, so it also checks Markdown in git-ignored folders
  (local notes, `.venv`, `.claude/worktrees/`). The suite passes on a clean
  export of `HEAD` and fails in a working checkout that holds untracked
  Markdown with non-https links outside `docs/` and `skills/`.
- **One README row already differs from its skill**: the README says "Segment
  bird vocalizations from frame scores ..." while
  `skills/bird-vocalization-segmentation/SKILL.md` says "Segment bird calls,
  insect pulses or other animal signals from frame scores ...". The other 26
  rows equal their frontmatter.
- **Source of the conventions**: the research report on new skills and its
  source re-check (local, untracked, not part of this repository). The relevant
  conclusions are restated here so the plan is self-contained.

## Development Approach

- **Testing approach**: TDD. Write the failing test first, then the code. In
  every task the test items come before the implementation items.
- Complete each task fully before moving to the next.
- Make small, focused changes.
- **CRITICAL: every task MUST include new/updated tests** for code changes in
  that task. Tests cover both success and error scenarios.
- **CRITICAL: all tests must pass before starting the next task.**
- **CRITICAL: update this plan file when scope changes during implementation.**
- Run `python3 -m unittest discover -s tests -v` after each change.
- Keep the 27 existing helpers, their examples, their licence files and their
  expectations in `tests/cases.json` byte-for-byte unchanged. In existing
  `SKILL.md` files this plan changes only the frontmatter and the phrase
  `Python 3.9+`.
- Tooling under `tools/` is Python 3.11+ standard library only, no network.
- Write everything in English.

## Testing Strategy

- **Unit tests**: required for every task. Linters are tested twice: against
  small synthetic skills built in a temporary directory (one passing, several
  failing per rule) and against the real `skills/` tree.
- **No e2e tests**: the project has no UI.
- **Migration safety**: rules that the 27 existing skills do not yet satisfy
  are applied only to skills that already carry a `metadata` block. The final
  migration task makes the block mandatory. This keeps the suite green after
  every task.
- **Loading `tools/`**: tests add the `tools` directory to `sys.path` with
  `sys.path.insert(0, str(ROOT / "tools"))` and import `catalog` and `checks`
  as top-level modules, so the suite works from any current directory.

## Progress Tracking

- Mark completed items with `[x]` immediately when done.
- Add newly discovered tasks with the ➕ prefix.
- Document issues and blockers with the ⚠️ prefix.
- Update the plan if implementation deviates from the original scope.

## Solution Overview

Frontmatter becomes the single source of truth for the catalog.

- `tools/catalog.py` holds the frontmatter reader, the closed vocabularies
  (`CATEGORIES`, `STATUSES`, `TEMPLATES`) and the generator for
  `skills/catalog.json` and the README catalog section.
- `tools/checks.py` holds lint functions that return a list of problem strings.
  It imports from `catalog.py`, never the reverse. Tests call the functions;
  there is no separate lint command.
- A test fails when `skills/catalog.json` or the README is stale. That test is
  the only staleness check; the generator has no check mode.
- Skills stay self-contained. Nothing under `skills/<name>/` imports from
  `tools/` or from another skill, because a skill is installed by copying one
  directory. Small validation helpers stay duplicated across helpers by design.

Key decisions:

- **Python 3.11 is the stated and tested minimum**, matching the whales2human
  project ("Standard library only, Python 3.11 or later"). CI runs 3.11 and
  3.13. Existing helper code is not changed for this.
- **Description format** (all skills): three parts in one string, with one or
  more pointers. Budget: 400 characters.
- **`metadata.template` is required**, `"1"` for the 27 existing skills and
  `"2"` for skills written to the extended template. A forgotten key fails the
  suite instead of silently disabling the version 2 rules.
- **Status vocabulary** (`metadata.status`):
  - `checked`: the worked example is reproduced and empty input is rejected;
  - `cross-taxon-example`: also run on an invented example from another taxon
    with an independent expectation (the skills in `test_field_examples`);
  - `sources-pending`: template 2 only; tests pass but at least one formula or
    threshold could not be confirmed against a primary source.
  `validated` is deliberately not in the vocabulary until a recorded-run
  mechanism exists.
- **Categories** (`metadata.category`): the three groups already in the README,
  as slugs `bioacoustics`, `animal-communication`, `research-quality`. Stage 1b
  adds a fourth. Mapping to the longer roadmap category list is out of scope.
- **Exit codes are unchanged**: a helper exits 0 whenever it computed a result
  and non-zero only for unusable input. Version 2 helpers report the result of
  their check in an `outcome` field, so the existing example test (which
  requires exit 0) keeps working.
- **The README shows unconfirmed sources**: a skill with `sources-pending` is
  marked in its table row.

## Technical Details

### Frontmatter subset

```yaml
---
name: data-leakage-audit
description: "Find recording, caller, session or content identifiers shared across evaluation splits. Use when checking a train and test split for leakage or planning a grouped split. Not for a label that is predictable from caller identity alone (use individual-identity-control)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---
```

`read_frontmatter(text) -> dict` returns top-level scalars as strings,
`description` decoded with `json.loads`, and `metadata` as `dict[str, str]`
(two-space indent; a value may be JSON-quoted, or bare if it is plain words).

It raises `ValueError`, with a message that names the problem, for:

- a missing opening or closing `---`;
- a missing `name` or `description`;
- a top-level key outside `name`, `description`, `license`, `metadata`;
- a duplicate key at the top level or inside `metadata`;
- a line without a colon, a tab character, a comment line;
- a `description` that is not a valid JSON string;
- a nested level deeper than `metadata`, or an empty `metadata` block;
- a bare value that is not plain words, such as `template: 2`, `true` or
  `MIT # note`. A YAML reader would reject it or read something other than that
  string, and the Agent Skills specification defines `metadata` as a map of
  string to string. Such a value must be quoted.

Blank lines inside the frontmatter are ignored.

### Description format

```
<summary> Use when <trigger phrases>. Not for <case> (use <skill>)[ or <case> (use <skill>)]... .
```

- The summary is everything before the first ` Use when ` and must end with a
  period. It is what the README table shows.
- Exactly one ` Use when ` and exactly one ` Not for ` after it.
- The `Not for` part holds one or more `(use <skill-name>)` pointers. Each
  names an existing skill directory other than the skill itself.
- At most 400 characters in total, on one line, with single spaces.
- The `Not for` part is one sentence, and a parenthesis that starts with `use`
  or `used` is only a pointer in the exact form above.
- Signature: `check_description(name, description, known_names) -> list[str]`.

### `skills/catalog.json`

```json
{
  "skills": [
    {
      "name": "data-leakage-audit",
      "summary": "Find recording, caller, session or content identifiers shared across evaluation splits.",
      "description": "...",
      "category": "research-quality",
      "status": "checked",
      "template": "1",
      "path": "skills/data-leakage-audit/SKILL.md"
    }
  ]
}
```

Sorted by category order, then by the order skills appear in `tests/cases.json`
so the README keeps its current reading order. Written with `indent=2` and a
trailing newline so the staleness test is a plain string comparison.

### README generation

- Everything between `<!-- catalog:start -->` and `<!-- catalog:end -->` is
  generated: one `## <Category title> · <n>` heading and one table per
  category, columns `Skill` and `What it does` (the summary, with `|`
  escaped). The first version kept the old heading `When to use it`; review
  changed it, because the summary no longer says when.
- A category with no skills is omitted.
- A skill with `status: sources-pending` gets ` (sources pending)` after its
  link, and one explanatory line is generated under the tables when at least
  one such skill exists.
- The headline count is rewritten with one anchored pattern,
  `**<n> portable skills`.
- The sentence "Tests cover the 27 examples" is reworded once by hand to carry
  no number.
- `python3 tools/catalog.py` writes both outputs.
- The generator raises `ValueError`, naming the skill or the marker, for: a
  skill missing from `tests/cases.json`, missing metadata, an unknown category,
  a missing headline pattern, a missing, duplicated or reversed marker, a
  marker inside a summary. An error in the frontmatter names the skill too.
- Expected one-time change to existing rows: the
  `bird-vocalization-segmentation` row takes the frontmatter sentence.

### Lint rules in `tools/checks.py`

| Function | Applies to | Rule |
| --- | --- | --- |
| `check_description` | skills with `metadata` | the format above |
| `check_metadata` | skills with `metadata` | `category`, `status` and `template` present and in the closed vocabularies; `sources-pending` only with template `"2"` |
| `check_offline` | every `*.py` under `skills/` | every imported top-level module is in the allowlist; no relative import; no private or module name taken from an allowed module; no use of the bare names `__import__`, `eval`, `exec`, `compile` or `__builtins__` |
| `check_sections_and_references` | skills with `template: "2"` | sections and references as defined below |
| `check_sources` | skills with `template: "2"` | the sources table and its agreement with the status |
| `check_outcome` | output of template 2 helpers | `outcome` is one of `pass`, `finding`, `undetermined`; `reasons` is a list of non-empty strings and has at least one unless the outcome is `pass` |
| `check_template_rules` | every skill | runs the three checks above when `template` is `"2"`, nothing otherwise |

Import allowlist: `bisect`, `cmath`, `collections`, `csv`, `datetime`,
`decimal`, `fractions`, `functools`, `heapq`, `io`, `itertools`, `json`,
`math`, `operator`, `pathlib`, `random`, `re`, `statistics`, `string`, `sys`.
Anything else, including `os`, `socket`, `urllib`, `http`, `subprocess` and
`importlib`, fails with a message that names the module or builtin and the
file. Attributes such as `re.compile` are allowed and are not followed, so
`random._os` is left to review. A file that does not parse is reported as a
problem, not raised.

### Version 2 template

Directory layout:

```
skills/<name>/
  SKILL.md
  LICENSE               copy of the repository licence
  scripts/analyze.py    offline standard-library helper
  examples/input.json   invented worked example
  examples/output.json  independently derived result
  references/sources.md one row per formula or threshold
```

`SKILL.md` body sections, in this order: `## Input contract`, `## Procedure`,
`## Local check`, `## Interpretation and handoff`, `## Related skills`,
`## Gotchas`.

`check_sections_and_references` requires:

- all six sections present, once each and in order;
- every code block closed by a fence indented exactly like the opening one, with no
  line between them indented less, and a blank line above a block that opens on
  the line of a list marker;
- no line outside a code block that starts with `<` or contains `<!--`;
- under `## Related skills`, only bullets of the form
  `` - `skill-name`: when to use it instead ``, at least one, without nested
  bullets or numbered items; every named skill exists and is not the skill itself. Other
  backticked words elsewhere in the file are not treated as skill names;
- `references/sources.md` exists, and every file under `references/` is named
  in `SKILL.md` by its relative path, such as `references/sources.md`. Hidden
  files and `__pycache__` are ignored.

`references/sources.md` holds one table with exactly this header:

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |

`check_sources` requires: at least one row, on consecutive lines with the
header; every cell filled; `Checked` is a date as `YYYY-MM-DD` and not in the
future; `Confirmed` is `yes`, `no`, or `no` with a reason after a colon or comma,
in lowercase (`not yet` fails); a `no` row exists if and only if the skill's
status is `sources-pending`. Every line with a pipe outside a code block is read
as a table row.

### Version 2 helper contract

Malformed input raises `ValueError` or `KeyError` and nothing else. This is a
new requirement for version 2, stricter than the existing helpers.

A required key that is absent is malformed input. An optional key may be `null`,
and leaving it out means the same: "not available", which leads to `undetermined`
where the skill says so. A `null` in a key that may not be `null` is malformed.

Three outcomes, never a pass by default:

- `finding`: a check ran and found a problem.
- `undetermined`: the input is well formed but a check could not be decided,
  because a needed value is not available, because an applicable check had to be
  skipped, or because a numeric quality check has no limit declared by the
  caller. Computed numbers are still returned.
- `pass`: every applicable check ran and none failed. For a numeric quality
  check this requires a limit the caller declared; no helper ships a built-in
  acceptance threshold. For a structural or rule check it requires that the
  check actually ran.

Precedence when several apply: `finding`, then `undetermined`, then `pass`.
`reasons` lists every finding and every undetermined check, not only the one
that set the outcome.

Rules that follow from how the existing example test compares output:

- the key recorded in `tests/cases.json` is compared exactly, so it must be a
  count or the `outcome`, never a computed float;
- a float in `examples/output.json` is written as a float (`2.0`, not `2`),
  because integers are compared exactly and floats to nine places;
- numbers inside `reasons` strings use a fixed format;
- a value scaled by a large factor, such as parts per million, is rounded in
  the helper to a stated number of decimals.

Every formula and threshold is traced to a primary source in
`references/sources.md`. Nothing is written from memory.

## What Goes Where

- **Implementation Steps**: code, tests and documentation in this repository.
- **Post-Completion**: review and merge of the pull request, and the start of
  stage 1b.

## Implementation Steps

### Task 1: Scope the Markdown link check to published files

**Files:**
- Modify: `tests/test_skills.py`

- [x] write a test that builds a temporary tree with a broken relative link in
      a published file and another in an unpublished file, and asserts that
      only the published one is reported
- [x] write tests for fragments: `file.md#section` is resolved as `file.md`, and
      a link that is only `#section` is skipped
- [x] add `published_markdown(root)` returning `README.md`, `CONTRIBUTING.md`,
      `docs/**/*.md` and `skills/**/*.md`, and a link checker that takes a file
      list; use them in `test_inventory` in place of `ROOT.rglob("*.md")`
- [x] keep the existing rule: a link that does not start with `https://` must
      resolve to an existing path
- [x] note in a comment that untracked Markdown under `docs/` and `skills/` is
      still checked, by design
- [x] run tests in the working checkout (not a clean export) - must pass before
      task 2

### Task 2: Make Python 3.11 the stated and tested minimum

**Files:**
- Modify: `README.md`
- Modify: `.github/workflows/test.yml`
- Modify: `skills/*/SKILL.md` (27 files, one phrase each)
- Modify: `tests/test_skills.py`

- [x] write a test that every `Python 3.<n>+` phrase in `README.md` and in
      `skills/**/*.md` names the same version, and that it equals the lowest
      entry of the CI matrix read from `.github/workflows/test.yml` (plan files
      under `docs/plans/` are not scanned; they quote the old version)
- [x] run the test and see it fail on the current 3.9 against 3.10 mismatch
- [x] replace `Python 3.9+` with `Python 3.11+` in `README.md` and in the body
      of the 27 `SKILL.md` files; change nothing else in those bodies
- [x] change the CI matrix from `['3.10', '3.13']` to `['3.11', '3.13']`
- [x] run tests - must pass before task 3

### Task 3: Add the frontmatter reader

**Files:**
- Create: `tools/catalog.py`
- Create: `tests/test_catalog.py`
- Modify: `tests/test_skills.py`

- [x] write tests for `read_frontmatter`: three-key frontmatter as used today;
      frontmatter with a `metadata` map; a description containing a colon, a
      double quote and a parenthesis; a quoted metadata value; blank lines
- [x] write one test per error case listed under "Frontmatter subset"
- [x] implement `read_frontmatter` in `tools/catalog.py`
- [x] replace `text.splitlines()[2][13:]` and the `startswith` check in
      `tests/test_skills.py` with the reader; keep the name pattern, the 64 and
      1024 character limits and the directory-name equality
- [x] write a test that all 27 real `SKILL.md` files parse and that `name`
      equals the directory name
- [x] write a test that the suite's imports work when the current directory is
      not the repository root
- [x] run tests - must pass before task 4

### Task 4: Add description and metadata linters

**Files:**
- Modify: `tools/catalog.py`
- Create: `tools/checks.py`
- Create: `tests/test_checks.py`

- [x] write tests for `check_description` on synthetic input: a valid
      description with one pointer; a valid one with two pointers; a summary
      without a final period; a missing `Use when`; two `Use when`; a missing
      `Not for`; no pointer; a pointer to a skill that does not exist; a
      self-pointer; 401 characters
- [x] write tests for `check_metadata`: a valid block; missing `category`;
      missing `status`; missing `template`; unknown category; unknown status;
      `validated` rejected; template `"3"` rejected; `sources-pending` with
      template `"1"`
- [x] add `CATEGORIES` (slug, title, order), `STATUSES` and `TEMPLATES` to
      `tools/catalog.py`
- [x] implement `check_description` and `check_metadata` in `tools/checks.py`,
      importing the vocabularies from `catalog`
- [x] write the repository test: every skill that already has a `metadata`
      block passes both linters (none do yet, so it passes trivially and
      tightens as tasks 5 to 7 land)
- [x] run tests - must pass before task 5

### Task 5: Migrate the eight bioacoustics skills

**Files:**
- Modify: `tests/test_checks.py`
- Modify: `skills/bioacoustic-analysis/SKILL.md`
- Modify: `skills/bird-vocalization-segmentation/SKILL.md`
- Modify: `skills/spectrogram-analysis/SKILL.md`
- Modify: `skills/acoustic-feature-extraction/SKILL.md`
- Modify: `skills/birdnet-analysis/SKILL.md`
- Modify: `skills/perch-embeddings/SKILL.md`
- Modify: `skills/soundscape-analysis/SKILL.md`
- Modify: `skills/acoustic-noise-control/SKILL.md`

- [x] add a test asserting that these eight names carry a `metadata` block; run
      it and see it fail
- [x] rewrite each description in the three-part format: keep the current
      frontmatter sentence as the summary, add trigger phrases a researcher
      would actually type, add the nearest confusable skill in `(use ...)`
- [x] add `metadata.category: bioacoustics`, `metadata.template: "1"` and
      `metadata.status` (`cross-taxon-example` for `soundscape-analysis`,
      `acoustic-feature-extraction` and `bird-vocalization-segmentation`;
      `checked` for the rest)
- [x] change nothing below the frontmatter and nothing in `scripts/` or
      `examples/`
- [x] run tests - must pass before task 6

### Task 6: Migrate the ten animal-communication skills

**Files:**
- Modify: `tests/test_checks.py`
- Modify: `skills/animal-communication-analysis/SKILL.md`
- Modify: `skills/vocal-repertoire-discovery/SKILL.md`
- Modify: `skills/unsupervised-unit-discovery/SKILL.md`
- Modify: `skills/sequence-grammar-analysis/SKILL.md`
- Modify: `skills/turn-taking-analysis/SKILL.md`
- Modify: `skills/information-theory-analysis/SKILL.md`
- Modify: `skills/context-signal-association/SKILL.md`
- Modify: `skills/individual-identity-control/SKILL.md`
- Modify: `skills/cross-species-comparison/SKILL.md`
- Modify: `skills/compositionality-testing/SKILL.md`

- [x] extend the explicit-names test to these ten; run it and see it fail
- [x] rewrite each description in the three-part format, as in task 5
- [x] add `metadata.category: animal-communication`, `metadata.template: "1"`
      and `metadata.status` (`cross-taxon-example` for `turn-taking-analysis`;
      `checked` for the rest)
- [x] change nothing below the frontmatter and nothing in `scripts/` or
      `examples/`
- [x] run tests - must pass before task 7

### Task 7: Migrate the nine research-quality skills and make metadata mandatory

**Files:**
- Modify: `tests/test_checks.py`
- Modify: `tests/test_skills.py`
- Modify: `skills/hypothesis-falsification/SKILL.md`
- Modify: `skills/null-model-design/SKILL.md`
- Modify: `skills/permutation-testing/SKILL.md`
- Modify: `skills/data-leakage-audit/SKILL.md`
- Modify: `skills/confounder-detection/SKILL.md`
- Modify: `skills/multiple-testing-control/SKILL.md`
- Modify: `skills/independent-replication/SKILL.md`
- Modify: `skills/negative-result-reporting/SKILL.md`
- Modify: `skills/scientific-claim-audit/SKILL.md`

- [x] replace the explicit-names test with the general rule: every skill has a
      `metadata` block and passes both linters; run it and see it fail on the
      nine remaining skills
- [x] write a test that no two skills share the same summary
- [x] move the list of skills in `test_field_examples` to a module constant and
      write a test that the skills with status `cross-taxon-example` are exactly
      that list
- [x] rewrite each description in the three-part format; pay particular
      attention to the pairs an agent confuses most: `permutation-testing` and
      `null-model-design`, `hypothesis-falsification` and
      `negative-result-reporting`, `data-leakage-audit` and
      `individual-identity-control`
- [x] add `metadata.category: research-quality`, `metadata.template: "1"` and
      `metadata.status: checked`
- [x] run tests - must pass before task 8

### Task 8: Generate the catalog and remove the hard-coded count

**Files:**
- Modify: `tools/catalog.py`
- Create: `skills/catalog.json`
- Modify: `README.md`
- Modify: `tests/test_catalog.py`
- Modify: `tests/test_skills.py`

- [x] write tests for `build_catalog` on a synthetic tree: field set, ordering,
      summary extraction, trailing newline, a category with no skills is absent
- [x] write tests for `render_readme`: content between the markers is replaced;
      content outside is untouched; the headline count is updated; a `|` in a
      summary is escaped; a `sources-pending` skill is marked and the
      explanatory line appears only then
- [x] write one test per generator error listed under "README generation"
- [x] write a test that running the generator's entry point on a temporary tree
      writes both files
- [x] implement `build_catalog`, `render_readme` and the command-line entry
      point
- [x] add the two markers around the three catalog sections in `README.md`,
      reword the "Tests cover the 27 examples" sentence, run the generator and
      commit `skills/catalog.json`
- [x] review `git diff README.md` once: the only changed table row is
      `bird-vocalization-segmentation`
- [x] write the staleness tests: the committed `skills/catalog.json` and
      `README.md` equal the generator output
- [x] replace `assertEqual(len(CASES), 27)` with equality between the keys of
      `tests/cases.json` and the skill directories; drop the per-name README
      substring loop, now covered by staleness
- [x] run tests - must pass before task 9

### Task 9: Enforce the offline, standard-library rule

**Files:**
- Modify: `tools/checks.py`
- Modify: `tests/test_checks.py`

- [x] write tests for `check_offline` on source strings that pass: allowed
      imports, an aliased allowed import, `re.compile("x")`
- [x] write tests for source strings that fail, each producing one problem that
      names the module or builtin: `import socket`, `from urllib import
      request`, `import os`, `import os.path`, `import numpy as np`,
      `from . import x`, `__import__("x")`, `eval("1")`, a bare `compile(...)`,
      an import inside a function body, a file with a syntax error
- [x] implement `check_offline` with `ast`
- [x] write the repository test: every `*.py` file under `skills/` passes
- [x] run tests - must pass before task 10

### Task 10: Define and lint the version 2 skill template

**Files:**
- Modify: `tools/checks.py`
- Modify: `tests/test_checks.py`
- Modify: `tests/test_skills.py`
- Create: `docs/skill-contract.md`
- Modify: `CONTRIBUTING.md`

- [x] write tests for `check_sections_and_references` on synthetic skills: a complete
      version 2 skill passes; a missing section, sections out of order, a
      related skill that does not exist, a field name in backticks outside
      Related skills that must not be flagged, a missing `references/sources.md`
      and a file in `references/` not named in `SKILL.md` each behave as
      specified
- [x] write tests for `check_sources`: a valid table; an empty file; a wrong
      header; a bad date; a `Confirmed` value outside the vocabulary; a `no`
      row with status `checked`; status `sources-pending` with no `no` row
- [x] write tests for `check_outcome`: each valid outcome passes; an unknown
      outcome, a missing `reasons`, `reasons` as a string, a non-string item,
      and empty `reasons` with `finding` or `undetermined` fail
- [x] implement `check_sections_and_references`, `check_sources` and `check_outcome`
- [x] extend the per-skill example test: when `metadata.template` is `"2"`, run
      `check_sections_and_references` and `check_sources` on the directory and
      `check_outcome` on the helper output (no skill uses it yet; the synthetic
      tests cover the code path)
- [x] write `docs/skill-contract.md` from the Technical Details of this plan:
      frontmatter subset; description format with two good and two bad
      examples; categories; what each status claims; the directory layout; a
      copyable `SKILL.md` skeleton with the six sections and the Related skills
      bullet form; the `references/sources.md` table; the helper contract with
      the three outcomes, precedence, missing key against `null`, and the
      exact-comparison rules; the import allowlist; the statement that skills
      never import from `tools/` or from each other
- [x] update `CONTRIBUTING.md`: point to the contract, replace "Update the
      catalog and count checks" with "run `python3 tools/catalog.py`", and state
      that new skills use template 2
- [x] run tests - must pass before task 11

### Task 11: Verify acceptance criteria

- [x] adding a throwaway template 1 skill directory with a `tests/cases.json`
      entry and running the generator makes the suite pass with no edit to any
      test file; remove the throwaway afterwards
- [x] editing one description by hand without running the generator makes the
      staleness test fail; revert the edit
- [x] the suite passes in a working checkout that has untracked Markdown outside
      `docs/` and `skills/`, and on a clean export made with `git archive`
- [x] for each of the 27 `SKILL.md` files, the text after the closing `---`
      equals the same text on `main` once `Python 3.9+` is replaced with
      `Python 3.11+`; check with a short script, not with `git diff --stat`
- [x] `git diff main --name-only -- skills/` lists only `SKILL.md` files and
      `skills/catalog.json`
- [x] `tests/cases.json` is unchanged
- [x] run the full suite on both CI interpreters:
      `mise exec python@3.11 -- python -m unittest discover -s tests -v` and
      `mise exec python@3.13 -- python -m unittest discover -s tests -v`

### Task 12: [Final] Update documentation and open the pull request

- [x] update the README "Verification" section to say what the suite now checks:
      examples, invalid input, catalog freshness, description format, the
      offline import rule and the stated Python version
- [x] move this plan to `docs/plans/completed/`; leave the stage 1b plan in
      `docs/plans/` (deferred to the orchestrator, after reviews)
- [x] run the full suite once more after the documentation edits
- [x] push `stage1a-repo-foundation` and open a pull request against `main`
      (deferred to the orchestrator, after reviews)

### Changes after review

- ➕ The rules above are stricter than first implemented: bare frontmatter values,
  single spaces and pointer spelling in descriptions, names taken from allowed
  modules, unclosed code blocks, dates in the future, contiguous sources rows.
- ➕ `ContractTests` in `tests/test_checks.py` checks the examples and lists in
  `docs/skill-contract.md` against the code. It replaces the tests that repeated
  the category list and the import allowlist.
- ➕ `check_metadata`, `check_sources` and `check_outcome` no longer take the skill
  name; their callers name the skill.
- ➕ The separate test that all real `SKILL.md` files parse (task 3) was removed,
  because the per-skill example test checks the same.
- ➕ The generator rejects half of a surrogate pair in a quoted value, and replaces
  the generated files only after both are written in full to drafts.
- ➕ The reader of code blocks no longer follows Markdown's list rules. It has one
  stricter indentation rule, stated under "Code blocks" in the contract, and
  rejects HTML outside code blocks, not only comments.
- ➕ A file that is not UTF-8 is reported with its name: by the generator as a
  `ValueError` that names the skill, by the checks as a problem.
- ➕ Seven descriptions were reworded where a trigger or a `Not for` case said more
  than the helper does.
- ➕ `check_sections_and_references` was first called `check_template_v2`. The new
  name says what it checks and sets it apart from `check_template_rules`. The tasks
  above use the new name.
- ➕ Messages of the checks name the file or part, and the line where the fault has
  one, and say what to change. The 1024 character limit of task 3 was removed,
  because `check_description` enforces 400.

## Post-Completion

**Manual verification**:
- Read the 27 rewritten descriptions once as a set. The linter checks their
  shape, not whether the trigger phrases are ones a researcher would say or
  whether each `(use ...)` pointer names the right neighbour.
- Check the rendered README on GitHub: marker comments are invisible, and the
  tables look as before except for the one row named above and the column
  heading `What it does`.
- Say in the pull request description that the stated minimum Python rose from
  3.9 to 3.11.

**Deferred to later stages** (deliberately not in this plan):
- A with-skill and without-skill task set that measures whether the skills
  change agent results. The source re-check recommended building it before
  adding skills; the owner chose foundation and input checks first. Until it
  exists, no skill may claim a measured benefit, which is why `validated` and
  an evidence-of-benefit field are absent from the vocabulary.
- Trigger-eval files (query and whether the skill should fire), per-skill
  `metadata.version`, a shared `CHANGELOG`, `CITATION.cff`, and the mapping of
  categories to the full roadmap list.
- Rewriting the body of the 27 existing skills to template 2, and tightening
  their helpers to raise only `ValueError` or `KeyError`.
- An offline-import check for `tools/` itself. The owner's scope is the skills.

**Next**: stage 1b starts from `main` after this pull request is merged.
