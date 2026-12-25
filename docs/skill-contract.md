# Skill contract

This page describes what a skill in this repository contains and what the test
suite checks. Read it before you add a skill or change the frontmatter of an
existing one. The rules are enforced by [tools/catalog.py](../tools/catalog.py),
[tools/checks.py](../tools/checks.py) and the tests. Rules that no test can
check are marked "checked in review".

New skills use template 2, described below. Skills marked `template: "1"` were
written before it. They follow the frontmatter, description and offline rules,
but not the section, sources and outcome rules.

## Add a skill

1. Create `skills/<name>/` with the [files listed below](#directory-layout).
2. Add an entry to [tests/cases.json](../tests/cases.json): the skill name, one
   key of the helper output and the value expected for the worked example, such
   as `"recording-gap-check": ["outcome", "finding"]`. The order of the entries
   is the order of the rows inside a README category.
3. Add tests for the cases the worked example does not cover.
4. Run `python3 tools/catalog.py`. It rewrites `skills/catalog.json` and the
   catalog section of the README. Do not edit those by hand.
5. Run `python3 -m unittest discover -s tests -v`.

A skill is installed by copying its directory, so it must work alone. A skill
never imports from `tools/` or from another skill. If two helpers need the same
small function, each keeps its own copy.

## Directory layout

```text
skills/<name>/
  SKILL.md
  LICENSE               exact copy of the repository licence
  scripts/analyze.py    offline standard-library helper
  examples/input.json   invented worked example
  examples/output.json  independently derived result
  references/sources.md one row per formula or threshold
```

`<name>` is lowercase letters and digits in groups joined by single hyphens, at
most 64 characters. More files may go in `references/`. `SKILL.md` must name
every file there by its path from the skill directory, such as
`references/sources.md`.

Links in Markdown files must start with `https://` or lead to an existing file.

## Frontmatter

```yaml
---
name: recording-gap-check
description: "Find gaps between consecutive recording files. Use when checking whether a recorder stopped during a deployment. Not for silence between callers (use turn-taking-analysis)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "2"
---
```

`name` must equal the directory name. `description` and all three `metadata`
keys are required. Include `license: MIT` too, although no test requires that
line.

The reader accepts a small part of YAML and rejects everything else:

- The first line of the file is `---`, and another `---` line closes the block.
- Each line is `key: value`. Blank lines are ignored. Tabs and comment lines
  are errors.
- The only top-level keys are `name`, `description`, `license` and `metadata`,
  in any order and each at most once.
- `description` is one line in double quotes, written as a JSON string. Write a
  double quote inside it as `\"`.
- Other values may be bare or in double quotes. An empty value is an error.
- `metadata` is a block of keys indented by two spaces, with nothing nested
  deeper.
- A number inside `metadata` must be quoted: `template: "2"`, not `template: 2`.

## Description

An agent reads the description to choose between similar skills. It says what
the skill does, when to use it and which skill to use instead:

```text
<summary>. Use when <triggers>. Not for <case> (use <skill>).
```

- At most 400 characters in total.
- The summary is everything before ` Use when `. It ends with a period and is
  the text shown in the README table. No two skills share a summary.
- ` Use when ` appears exactly once, with these capitals. The triggers end with
  a period. Write phrases a researcher would type.
- ` Not for ` appears exactly once after ` Use when `.
- Each case is followed directly by its pointer, `(use <skill>)`. Join several
  with ` or `, not with a comma. A period follows the last pointer, and nothing
  follows that period.
- A pointer names an existing skill other than this one.

Two descriptions that pass, for `confounder-detection` and for
`acoustic-feature-extraction`:

```text
Screen for imbalance in a categorical nuisance factor between two groups. Use when asking whether recorder model, site, season or another category is unevenly spread between two groups of calls, or which categories occur in only one group. Not for labels that depend on which animal is calling (use individual-identity-control).
```

```text
Extract interpretable spectral features from one annotated vocalization or frame. Use when measuring peak frequency, spectral centroid, spread or 85 percent rolloff of a call from its power spectrum. Not for computing the spectrum from raw samples (use spectrogram-analysis) or for embeddings from a trained model (use perch-embeddings).
```

Two that fail. The first says what the skill does and nothing else. The check
reports `expected one ' Use when ', found 0`:

```text
Find gaps between consecutive recording files.
```

The second names the other skill, but not as a pointer. The check reports
`the 'Not for' part has no '(use <skill>)' pointer`:

```text
Find gaps between consecutive recording files. Use when checking whether a recorder stopped during a deployment. Not for silence between callers, use turn-taking-analysis instead.
```

## Category

`metadata.category` is one of these. The README shows them in this order.

| Value | README title |
| --- | --- |
| `bioacoustics` | Bioacoustics |
| `animal-communication` | Animal communication |
| `research-quality` | Research quality |

A new category needs a line in `CATEGORIES` in `tools/catalog.py`, an update of
the test that lists the categories, and a row here.

## Status

`metadata.status` says how much has been checked. It is one of these:

| Value | What it claims |
| --- | --- |
| `checked` | The helper reproduces the worked example and rejects empty input. |
| `cross-taxon-example` | As `checked`, and the helper also gives an independently derived value on an invented example from another taxon. |
| `sources-pending` | Template 2 only. The tests pass, but at least one formula or threshold is not confirmed against a primary source. The README marks the skill. |

In template 2, `checked` and `cross-taxon-example` also claim that every row of
the sources table is confirmed.

Use `cross-taxon-example` only together with a row in `FIELD_EXAMPLES` in
`tests/test_skills.py`. The suite requires the two lists to match. A skill with
an unconfirmed source is `sources-pending`, so it cannot be in that list.

No status claims validation on field data. There is no `validated` value.

## SKILL.md sections

Copy this skeleton and replace the text. It describes an invented skill.

````markdown
---
name: recording-gap-check
description: "Find gaps between consecutive recording files. Use when checking whether a recorder stopped during a deployment. Not for silence between callers (use turn-taking-analysis)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "2"
---

# Recording gaps

Find gaps between consecutive recording files.

## Input contract

Supply `files`, a list of `[start_s, end_s]` on one clock, sorted by start, and
`max_gap_s`, the longest acceptable gap in seconds, or `null` if you have not
chosen one. Follow `examples/input.json`.

## Procedure

1. Read start times from the recorder log, not from file names.
2. Run the local check and list every gap above the limit.
3. Compare the gaps with the maintenance log before excluding any period.

The definitions and their sources are in `references/sources.md`.

## Local check

From this skill directory, run:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`.

## Interpretation and handoff

A gap shows that no file covers the period. It does not show why. Return the
gaps, the limit and the files that were excluded.

## Related skills

- `turn-taking-analysis`: when the question is silence between callers.
- `soundscape-analysis`: when comparing sites with unequal recording time.

## Gotchas

- A clock reset looks like a gap or an overlap.
````

The rules for the body:

- All six `##` sections are present, spelled as above, once each and in this
  order. Other headings are allowed. Lines inside a fenced code block are not
  read as headings.
- `## Related skills` holds only bullets of the form
  `` - `skill-name`: when to use it instead ``, at least one. A long bullet may
  continue on indented lines. Each skill named exists and is not this one.
- Words in backticks in other sections are not read as skill names.
- If the file states a minimum Python version in the form used in the README
  (`Python 3.<n>+`), it must be the lowest version tested in CI.

## Sources

Trace every formula and threshold to a primary source, and open that source
before you write the formula. Do not write one from memory (checked in review).
Record each in `references/sources.md`, one row per formula or threshold. The
rows below are invented:

```markdown
# Sources

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| gap = next start - previous end | Author (2001), equation 4 | 2026-01-31 | yes |
| clock error below 1 s per day | Author (2005), table 2 | 2026-01-31 | no: only the abstract is open |
```

- The file holds one table with exactly these four column names, and at least
  one row. Every cell is filled, and every row starts and ends with a pipe.
- `Checked` is the date you read the source, as `YYYY-MM-DD`.
- `Confirmed` is `yes`, or the word `no`, which may be followed by a reason.
  Both are lowercase.
- The skill has status `sources-pending` if at least one row says `no`, and
  another status if none does. The table above needs `sources-pending`.
- Every line that contains a pipe is read as part of the table. Write a pipe
  inside a cell as `\|`, and do not use pipes in the text around the table.

When a source is not confirmed, name the gap under `## Gotchas` as well (checked
in review).

## Helper

`scripts/analyze.py` defines `analyze(d)`, which takes the parsed input and
returns a dict. As a command it takes one JSON file and prints the result as
JSON. The command block at the end of
[an existing helper](../skills/turn-taking-analysis/scripts/analyze.py) can be
copied.

The exit code says whether a result was computed, not whether the data are good.
A helper exits 0 for every outcome below. It exits non-zero, with
`Input error: ...`, only when the input is unusable.

### Malformed input

Malformed input makes `analyze` raise `ValueError` or `KeyError`, and no other
exception. The suite checks this for an empty input. Test the other cases
yourself, including values of the wrong type.

A required key that is absent is malformed input. A key that is present with
`null` means "not available" and is not an error. It leads to `undetermined`
where the skill says so.

### Outcomes

The output has an `outcome` and a list of `reasons`:

```json
{
  "outcome": "finding",
  "reasons": ["gap 2 is 120.000 s, above max_gap_s 60.000"],
  "gaps_s": [0.0, 120.0]
}
```

| Outcome | Meaning |
| --- | --- |
| `finding` | A check ran and found a problem. |
| `undetermined` | The input is well formed, but a check could not be decided: a needed value is `null`, an applicable check was skipped, or the caller declared no limit for a numeric check. |
| `pass` | Every applicable check ran and none failed. |

- When several apply, `finding` comes before `undetermined`, and `undetermined`
  before `pass`.
- `reasons` is a list of strings. It names every finding and every undetermined
  check, not only the one that set the outcome. It may be empty only for `pass`.
- A numeric check passes only against a limit the caller declared. A helper has
  no built-in acceptance threshold.
- With `undetermined`, still return the numbers that could be computed.

For the invented skill above:

| Input | Result |
| --- | --- |
| longest gap 120 s, `max_gap_s` is 60 | `finding` |
| longest gap 120 s, `max_gap_s` is 300 | `pass` |
| longest gap 120 s, `max_gap_s` is `null` | `undetermined`, with `gaps_s` |
| `max_gap_s` is absent | `KeyError` |

The suite checks the form of `outcome` and `reasons` on the worked example only.
In your own tests, call `check_outcome` from `tools/checks.py` for the other
outcomes. Whether an outcome is the right one is for your tests and the review.

### Worked example

The suite runs the helper on `examples/input.json` and compares the whole output
with `examples/output.json`. Derive the expected values by hand, from a published
example or by an independent calculation. Never copy them from the helper output
(checked in review).

- The output has exactly the keys in `examples/output.json`, and lists have the
  same length.
- A number written as a float in `examples/output.json`, such as `2.0`, is
  compared to nine decimal places. Everything else is compared exactly, so do not
  write a computed float as `2`.
- The value in `tests/cases.json` is compared exactly. Use a count or the
  `outcome` there, never a computed float.
- Strings are compared exactly, so give numbers inside `reasons` a fixed format,
  such as three decimals.
- Round a value scaled by a large factor, such as parts per million, inside the
  helper, and state the number of decimals in `SKILL.md`.

### Allowed imports

Every Python file under `skills/` may import only these standard-library modules
and their submodules:

`bisect`, `cmath`, `collections`, `csv`, `datetime`, `decimal`, `fractions`,
`functools`, `heapq`, `io`, `itertools`, `json`, `math`, `operator`, `pathlib`,
`random`, `re`, `statistics`, `string`, `sys`.

Any other import fails the suite, including `os`, `subprocess`, `urllib` and
third-party packages. So do relative imports and direct calls to `__import__`,
`eval`, `exec` or `compile`. A method with such a name is fine, for example
`re.compile`.
