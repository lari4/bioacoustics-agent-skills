# Skill contract

This page describes what a skill in this repository contains and what the test
suite checks. Read it before you add a skill or change the frontmatter of an
existing one. The suite enforces the rules on names, frontmatter, descriptions,
sections, sources, imports and the worked example, with
[tools/catalog.py](../tools/catalog.py) and [tools/checks.py](../tools/checks.py).
Rules marked "checked in review" are not tested.

New skills use template 2, described below (checked in review). Skills marked
`template: "1"` were written before it. They follow the frontmatter, description
and offline rules, but not the section, sources and outcome rules.

## Add a skill

1. Create `skills/<name>/` with the [files listed below](#directory-layout).
2. Add an entry to [tests/cases.json](../tests/cases.json): the skill name, one
   key of the helper output and the value expected for the worked example, such
   as `"recording-gap-check": ["outcome", "finding"]`. The order of the entries
   is the order of the rows inside a README category.
3. Add tests for the cases the worked example does not cover (checked in
   review). Put them in a module under `tests/` and load the helper with
   `runpy.run_path`, as `run` in
   [tests/test_skills.py](../tests/test_skills.py) does. A `data-readiness`
   skill has a module of its own, `tests/test_<name>.py` with the hyphens of
   the name as underscores. It takes `run`, the worked example and the
   assertions of `InputCheckTests` from
   [tests/test_input_checks.py](../tests/test_input_checks.py).
4. For a `data-readiness` skill, link it once in the README section "Before you
   analyse" and name it in at least one other skill, in the description as
   `(use <name>)` or under `## Related skills`. The README section is written
   by hand and `tools/catalog.py` does not rewrite it. The suite checks both.
5. Run `python3 tools/catalog.py`. It rewrites `skills/catalog.json`, and the
   skill count and catalog section of the README. Do not edit those by hand.
   Run it after step 4: a description that names the new skill is copied into
   the catalog.
6. Run `python3 -m unittest discover -s tests -v`.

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
`references/sources.md` or `./references/sources.md`. A path in a code block
counts. Files whose name starts with a dot are ignored.

Save Markdown files and `examples/output.json` as UTF-8.

Links in Markdown files must start with `https://` or lead to an existing file.
The check takes any `]` followed directly by a parenthesis for a link, even in
code, so write a formula as `X[k] (t)`, with a space.

In `docs/field-guide.md` every code block is a `sh` block: it opens with a
line of three backticks and the word `sh`, and closes with a line of three
backticks, with nothing before or after them. It holds only helper commands of
the form
`python3 skills/<name>/scripts/analyze.py <input>`, one on each line. The
suite runs each of them from the repository root. Any other line in such a
block, such as a `cd`, a comment or a flag, fails the suite. So does any other
way of writing code in the guide: a fence of tildes, one that is indented or
stands after a list marker or a quote mark, one of more than three backticks,
one with another word after it, a line outside a block that is indented by
four or more columns, which Markdown shows as code without a fence, and a
line outside a block that holds `scripts/analyze.py`, as a command in running
text or in HTML would. The suite would not run any of these.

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
- Each line is `key: value`. A key is letters, digits, `_` and `-`, and starts
  with a letter. Blank lines are ignored. Tabs and comments are errors.
- The only top-level keys are `name`, `description`, `license` and `metadata`,
  in any order and each at most once.
- `description` is one line in double quotes, written as a JSON string. Write a
  double quote inside it as `\"`. A `\u` escape that is only half of a surrogate
  pair is an error, here and in every other quoted value.
- Any other value may be bare if it is plain words: letters, digits, `.`, `_` and
  `-`, starting with a letter, with single spaces between words. Everything else
  needs double quotes, as do the words `true`, `false`, `null`, `yes`, `no`,
  `on` and `off`. Write `template: "2"`, not `template: 2`. An empty value is
  an error, and so are quotes around nothing or around spaces only.
- `metadata` is a block of keys indented by two spaces, with nothing nested
  deeper.

## Description

An agent reads the description to choose between similar skills. It says what
the skill does, when to use it and which skill to use instead:

```text
<summary>. Use when <triggers>. Not for <case> (use <skill>).
```

- At most 400 characters in total, on one line, with single spaces between words.
- The summary is everything before ` Use when `. It ends with a period and is
  the text shown in the README table. No two skills share a summary.
- ` Use when ` appears exactly once, with these capitals. The triggers end with
  a period. Write phrases a researcher would type (checked in review).
- ` Not for ` appears exactly once after ` Use when `.
- Each case is followed directly by its pointer, `(use <skill>)`. Join several
  with ` or `, not with a comma. A period follows the last pointer, and nothing
  follows that period.
- The ` Not for ` part is one sentence, so no case contains a period followed by a
  space. Parentheses that start with `use` or `used` are only for pointers.
- A pointer names an existing skill other than this one.

Two descriptions that pass, for `confounder-detection` and for
`acoustic-feature-extraction`:

```text
Screen for imbalance in a categorical nuisance factor between two groups. Use when asking whether recorder model, site, season or another category is unevenly spread between two groups of calls, or which categories occur in only one group. Not for labels that depend on which animal is calling (use individual-identity-control) or for a score a site could explain (use recorder-site-shortcut-probe).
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
| `data-readiness` | Data readiness |

A `data-readiness` skill checks an input before the analysis and can stop it.
The suite requires that the README section "Before you analyse" links each of
them once and no other skill, and that another skill names each of them.

Seven skills written before this category point to a `data-readiness` skill in
their description, with `(use <name>)`. `INPUT_CHECKS` in
[tests/test_checks.py](../tests/test_checks.py) lists the seven pairs, and a
test keeps each pointer in place. Change the list when you move a pointer.

A new category needs a line in `CATEGORIES` in `tools/catalog.py` and a row here.
A test compares the two.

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
`tests/test_skills.py`. The suite requires the two lists to match. A row holds the
skill, a taxon, one key of the helper output and its expected value. The input is
`examples/<taxon>.json` at the repository root, not in the skill directory, and
the value is compared exactly. A skill with an unconfirmed source is
`sources-pending`, so it cannot be in that list.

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
optionally `max_gap_s`, the longest acceptable gap in seconds. Leave it out or
give `null` if you have not chosen a limit. The outcome is then `undetermined`.
Follow `examples/input.json`.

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
  read as headings, so if the suite does not find a section that is there, look
  for a code block above it that is not closed.
- Every fenced code block is closed and follows the
  [indentation rule](#code-blocks) below.
- Outside code blocks, no line starts with `<`, indented or not, and none contains
  `<!--`. HTML can hide the text after it from the reader. If a line would start
  with an expression such as `<5 dB`, start it with a word or put the expression
  in backticks.
- `## Related skills` holds only bullets of the form
  `` - `skill-name`: when to use it instead ``, at least one. A long bullet may
  continue on indented lines, but it has no bullets or numbered items of its own.
  The section has no code block. Each skill named exists and is not this one.
- Words in backticks in other sections are not read as skill names.
- The six sections have no place of their own for the output. Describe it under
  `## Local check`: each key with its unit and what its sign means, and the input
  that leads to each outcome (checked in review). The skeleton is too short to
  show this. See
  [recorder-clock-alignment](../skills/recorder-clock-alignment/SKILL.md).
- If the file states a minimum Python version in the form used in the README
  (`Python 3.<n>+`), it must be the lowest version tested in CI.

### Code blocks

Indent the closing fence exactly as far as the opening fence, and every line
between them at least as far. Only blank lines may have less. If the block opens on
the line of a list marker, count the marker as indentation and leave a blank line
above that line, also between list items and under a heading. This example is
correct:

````markdown
1. Run the local check:

   ```sh
   python3 scripts/analyze.py examples/input.json
   ```

2. ```sh
   python3 scripts/analyze.py my-files.json
   ```
````

Markdown tolerates some other layouts, but in many of them the block ends early and
its closing fence opens a new block, which hides the rest of the page. A tab counts
up to the next multiple of four columns. A line inside the block that holds only the
fence character, at least as many times as the opening fence, is taken for the
closing fence. To show such a line in a block, give the block a longer fence.

The suite checks the sections, related skills and references of a `SKILL.md`, and
the table of `references/sources.md`, only when the file has no fault in its code
blocks and no line that starts with `<` or contains `<!--`. After you fix such a
fault, run the suite again.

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
  one row. The rows are on consecutive lines. Every cell is filled, and every row
  starts and ends with a pipe. No line of the table is indented by four or more
  columns, where Markdown shows it as code.
- `Checked` is the date you read the source, as `YYYY-MM-DD`. It is not in the
  future; one day ahead is accepted, for authors in an earlier time zone than the
  test machine.
- `Confirmed` is `yes`, `no`, or `no` with a reason after a colon or a comma, such
  as `no: only the abstract is open`. Both words are lowercase.
- The skill has status `sources-pending` if at least one row says `no`, and
  another status if none does. The table above needs `sources-pending`.
- Every line outside a code block that contains a pipe is read as part of the
  table. Write a pipe inside a cell as `\|`, and do not use pipes in the text
  around the table.
- A number that `SKILL.md` quotes outside a formula gets a row too, such as a
  typical sound speed under `## Gotchas` (checked in review).
- In the `Source` cell, name the document, its date or version and the section
  you read, and write the address as plain text (checked in review).
- The rules for [code blocks](#code-blocks) and HTML are the same as in `SKILL.md`.

When a source is not confirmed, name the gap under `## Gotchas` as well (checked
in review).

## Helper

`scripts/analyze.py` defines `analyze(d)`, which takes the parsed input and
returns a dict. As a command it takes one JSON file and prints the result as
JSON. The command block at the end of
[an existing helper](../skills/recorder-clock-alignment/scripts/analyze.py) can
be copied, with the function `load` above it. It turns every exception that a
file, its JSON or the input can raise into `Input error`, including the
`RecursionError` that Python raises for JSON nested deeper than it reads, about
1000 levels on version 3.11. The module docstring of a new helper is the
summary of the skill, word for word (checked in review).

`load` reads the JSON text and refuses two things that `json.loads` alone
lets by. Each is malformed input, wherever it stands in the file:

- A key that one object holds twice. `json.loads` keeps the last of the two,
  so the result would depend on the order of two lines.
- A number with a decimal point or an exponent that a float does not hold. A
  float reads `1e-400` as 0, `1e400` as infinity and `0.10000000000000001` as
  0.1, each before a range is checked, and `NaN` and `Infinity` are no JSON.
  The test is that the shortest decimal that gives the same float, `str(x)`,
  is the number that was written. A number of at most 15 significant digits
  and from 1e-307 to 1e308 in size always passes, and so does a number that
  Python or JavaScript wrote from a float. A whole number is read exactly.
  Python refuses to read a number of more than 4300 digits, whole or not,
  and that ends in `Input error` as well.

So a range check and a comparison see the number that the caller wrote, and
`Fraction(str(x))` is that number. The helpers of the skills still on template 1
read their file with `json.loads` alone.

The command reads its file as UTF-8, and a byte order mark at the start of
the file is no part of the text: programs on Windows write one, and RFC 8259,
section 8.1, lets a reader ignore it. The command block opens the file with
`encoding="utf-8-sig"`, which reads a file with the mark and one without. The
helpers of the skills still on template 1 refuse a file that starts with the
mark.

`analyze(d)` called in process takes what `load` returns. It cannot see what
`load` refuses: a dict holds no key twice, and a float that never was text
is taken for the shortest decimal that gives it, so `0.1 + 0.2` is
0.30000000000000004 and `-0.0` is zero. NaN and infinity are outside every
range, and are malformed input there too.

The helper must run on every Python version in the CI matrix, currently 3.11 and
3.13. The suite runs it from the skill directory as
`python -I scripts/analyze.py examples/input.json`.

Exit 0 means the helper computed a result, even if that result is `finding`. A
helper exits 0 for every outcome below. It exits non-zero, with
`Input error: ...`, only when the input is unusable (checked in review).

### Malformed input

Malformed input makes `analyze` raise `ValueError` or `KeyError`, and no other
exception. The suite checks this for an empty input. Test the other cases
yourself, including values of the wrong type (checked in review).

`## Input contract` says which keys are optional and which may be `null`. Any
other key is required and may not be `null`. The rules are (checked in review):

- An optional key may be `null`, and leaving it out means the same as `null`: the
  value is not available. This is not an error. It leads to `undetermined` where
  the skill says so.
- A required key that is absent is malformed, even if the key may be `null`.
- A `null` in a key that may not be `null` is malformed.
- An empty list never leads to a `pass` that checked nothing. `## Input contract`
  says whether it is malformed or leads to `undetermined`.
- An optional key that is present and not `null` is checked like a required one.
  A limit of the wrong type is malformed, and so is one that cannot be a limit,
  such as a negative tolerance. Neither leads to `undetermined`.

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
| `undetermined` | The input is well formed, but a check could not be decided: a needed value is not available, an applicable check was skipped, or the caller declared no limit for a numeric check. |
| `pass` | Every applicable check ran and none failed. |

- When several apply, report `finding` if there is any finding, otherwise
  `undetermined`, otherwise `pass`.
- `reasons` is a list of strings, none of them empty. The list itself may be empty
  only for `pass`.
- `reasons` names every finding and every undetermined check, not only the one that
  set the outcome (checked in review). Where a helper lists only a stated
  number of the reasons of one kind (see [Cost](#cost)), the line that counts
  the others stands for them.
- A numeric check passes only against a limit the caller declared. A helper has
  no built-in acceptance threshold (checked in review).
- With `undetermined`, still return the numbers that could be computed (checked in
  review).
- The output has the same keys for every outcome. A value that could not be
  computed is `null`, not left out, so a caller can tell it from a key that the
  helper never writes (checked in review).

For the invented skill above, where `files` is required and `max_gap_s` is
optional:

| Input | Result |
| --- | --- |
| longest gap 120 s, `max_gap_s` is 60 | `finding` |
| longest gap 120 s, `max_gap_s` is 300 | `pass` |
| longest gap 120 s, `max_gap_s` is `null` or absent | `undetermined`, with `gaps_s` |
| `files` is absent | `KeyError` |
| `files` is `null` | `ValueError` |

The suite checks the form of `outcome` and `reasons` on the worked example only.
In your own tests, use `check_outcome(output)` from `tools/checks.py` for the other
outcomes. It returns a list of problems, empty when the form is right. Put `tools/`
on `sys.path` before the import, as the existing test modules do. Whether an outcome
is the right one is for your tests and the review.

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
  `outcome` there, never a computed float (checked in review).
- Strings are compared exactly, so give numbers inside `reasons` a fixed format,
  such as three decimals (checked in review).
- Round a value scaled by a large factor, such as parts per million, inside the
  helper, and state the number of decimals in `SKILL.md` (checked in review).
- A float keeps about 16 digits, and an absolute timestamp such as epoch seconds
  uses ten of them before the decimal point. The product of two such times loses
  the fraction of a second. Subtract the first time before multiplying, or
  compute in `fractions`. An example that is exact by construction then prints
  exactly (checked in review).
- `Fraction(0.6)` is the binary value of the float, a little below 0.6. Where a
  comparison has to hold in the decimals the caller wrote, such as a value
  that equals its limit, build the fraction from the text of the number,
  `Fraction(str(x))`, and say so in `SKILL.md` (checked in review).
- Do not decide an outcome on a float that several operations produced: a
  sum, a root, a fitted value, a time rebuilt from a rounded one. Its last
  digits are noise, and a value that equals its limit becomes a finding.
  Settle one rule for the helper and state it in `SKILL.md`: compare exact
  values, for instance squares in `fractions` where the formula has a root,
  or compare the number as the result holds it, at the decimals it is
  reported with (checked in review).
- `sum()` of floats gives other last digits on Python 3.12 and later than on
  3.11. Where an outcome or a reported number depends on a sum, use
  `math.fsum` or `fractions`, so that both versions of the CI matrix agree
  (checked in review).

### Numeric ranges

A helper answers for the numbers that a recording can have, and for no
others. JSON holds whole numbers of any size and floats up to 1.8e308, and
arithmetic that is right for all of them is long and is never used.

- `## Input contract` states the range of every numeric input. The helper
  raises `ValueError` for a number outside its range before any rule reads
  it, and the message names the key and the range (checked in review).
- Use the ranges below, unless the skill has a reason for another one, which
  `SKILL.md` then gives (checked in review).
- A helper that divides by a difference of its inputs, or takes a root of a
  sum of them, also states the smallest size of a number that is not zero:
  1e-12 for a time in seconds and 1e-6 for a coordinate in metres. A float
  keeps 17 significant digits, so every input is then a whole multiple of one
  unit, 1e-28 s for a time, and it can be shown that no result leaves the
  range of a float. A helper that only compares its inputs needs no smallest
  size. One that writes each number as a float may state one, so that no
  number that is not zero is written as 0 (`annotation-format-conversion`
  reads no cell below 1e-300 in size). A helper for which a very small number
  is real, such as a softmax score of 1e-38, states no smallest size. It
  states the resolution of its calculation instead, and returns
  `undetermined`, with a reason of its own and without the number, for a
  result below it: `score-threshold-calibration` fits on standard scores,
  which lie from -1 to 1, and reports no fit when the slope there is not 0
  and below 1e-20 in size. A result that a float cannot hold is
  `undetermined` in the same way.
- Inside the ranges every outcome is decided exactly, and every number in
  the output is the exact value, rounded as `SKILL.md` says. Say in a comment
  why no result is beyond a float. An input that the contract accepts never
  ends in `ValueError` because a result overflowed (checked in review).
- A whole number, such as a count, a channel, a row or an identifier, may be
  written with a decimal point or an exponent: `1.0` and `2e3` are whole
  numbers, and pandas writes a column of whole numbers that also holds nulls
  that way ("Because NaN is a float, this forces an array of integers with
  any missing values to become floating point", pandas user guide, "Nullable
  integer data type"). `1.5`, `true` and `"1"` are not whole numbers. The
  test is
  `type(x) in (float, int) and x % 1 == 0`. The helper reads such a number
  as the whole number, and writes it as one where the output carries it.
  `## Input contract` says so for each such key (checked in review).
- Test both ends of each range: the last number inside it and the first one
  outside (checked in review).

| Quantity | Range |
| --- | --- |
| A time, a duration or a tolerance, in seconds | at most 1e10 in size, which holds epoch seconds until the year 2286 |
| A coordinate, in metres | at most 1e8 in size, which holds UTM and Earth-centred coordinates |
| A sound speed, in metres per second | from 1 to 100000 |
| A frequency or a sample rate, in hertz | at most 1e9 |
| A level, a gain or an uncertainty, in decibels | at most 1000 in size |
| A score of a detector or a classifier | at most 1e12 in size |
| A count | a whole number from 0 to 1e15 |

### Text

A name is text by which a helper tells two things apart, or that it writes
back: a recording, a label, an annotator, a sensor, an archive, a licence, a
model, a version, an identifier.

- A helper accepts a name in one form and refuses every other form as
  malformed input. A name is 1 to 1000 characters, and each of them is of one
  of three kinds:
  - A character that shows. `str.isprintable()` says so, but for 267 letters
    and marks that it lets by and Unicode does not draw (the property
    Default_Ignorable_Code_Point: the grapheme joiner U+034F, the variation
    selectors, the Hangul fillers, the Khmer inherent vowels) and the blank
    Braille pattern U+2800. A helper holds these 268 as `UNSEEN`.
  - A space: one of the 17 characters of the General Category Zs, by which
    the Unicode Standard identifies its space characters (version 16.0,
    section 6.2.3). They are U+0020, the no-break space U+00A0, U+1680, U+2000
    to U+200A, U+202F, U+205F and the ideographic space U+3000, which a
    Japanese keyboard types. A helper holds them as `SPACES`. Any number of
    them may stand together: a path holds its folders as they are called.
  - A joiner: U+200C or U+200D, the two characters of the property
    Join_Control. They are part of the spelling of Persian, Sinhala and
    Malayalam words, the three examples of Unicode Technical Standard #39,
    section 3.1.1: a blanket exclusion of them "makes it impossible to create
    identifiers with the correct visual appearance for common words or
    phrases in those languages". A helper holds them as `JOINERS`.

  A space or a joiner stands inside a name and not at either of its ends.
  Nothing else is part of a name: a tab, a line end, a zero-width space, a
  soft hyphen, a byte-order mark, a mark of direction and every other
  control or format character, a variation selector, and a character that is
  for private use or not assigned. The error names the first such character
  by its place and its code point, in the same words in every helper:
  `reference 1: recording: character 7 of 14, U+00AD, is no part of a name`,
  and `... is no part of a name at an end of it` for a space or a joiner at
  an end. The place counts the characters of the name in NFC. The rule ends
  there: two letters that look alike, such as a Latin and a Cyrillic `a`,
  are other names, and the reader looks for those. The helper does not trim,
  fold or repair a name: a name that one helper repairs and the next does
  not is two names (checked in review).
- Two names can differ and look the same. A joiner asks for another shape of
  the letters beside it, and "request a difference in display but do not
  guarantee it" is what Unicode Standard Annex #31, section 2.3, says of
  the joiners; between two Latin letters none shows. Two spaces, or two kinds
  of space, look like one wherever a name is read in a table or on a web
  page. So the look of a name is the name without its joiners and with each
  run of spaces as one U+0020, in NFC. A helper that counts or compares the
  names of one kind, such as recordings, labels, annotators, sensors or
  identifiers, refuses an input in which two of them differ and have one
  look, as malformed input. The error shows both, with what does not show
  written as an escape: `recording 'rec  01.wav' and 'rec 01.wav' differ
  only in spaces or joiners`. The helper never counts the two as two things
  and never takes them for one: which of them is meant is for the caller to
  say. One function does it, `apart`. A helper that matches a name against a
  list without regard to case, such as a model, an archive or a licence,
  matches it by its look as well and says so in `SKILL.md` (checked in
  review).
- A name is read in the Unicode form NFC, with `unicodedata.normalize`, so
  that an accented letter is the same name as one code point and as a letter
  with a combining mark. This is the only change a helper makes to a name.
  It makes it once, where the name is read, before anything is counted,
  compared or echoed, and the output carries that form: what one helper
  writes, the next one reads as the same name. One function of the helper
  does it, `form`, and `form(form(x))` is `form(x)` (checked in review).
- Two keys of one object that have the same form, such as two sensors or
  two annotators, are malformed input (checked in review).
- Text is put in order by the code points of its form, as Python compares
  `str`, and never after it was put in quotes or escaped for JSON (checked in
  review).
- A helper that matches a kind of name without regard to case, such as a
  model or an archive, makes a second form of the first one, for matching
  only, and states in `SKILL.md` what it ignores. The name is decomposed
  first, then loses what the rule ignores, such as separators, and is then
  folded: `NFD(casefold(NFD(kept(NFD(text)))))`. Folding first turns the
  combining mark U+0345 into a letter, and dropping separators before the
  first decomposition splits a symbol from the mark it is written with. The
  second form is a fixed point as well. The output carries the first form
  (checked in review).
- A cell of a table becomes a name when it is read:
  `annotation-format-conversion` takes a cell without the white space at its
  ends, the Unicode set that `str.strip()` uses, and applies the rule above
  to what is left. A cell of white space only is blank. The path of a file
  is a name like any other: it becomes the recording of an event, and the
  helper that reads the event applies the same rule.
- Which characters show is what the Python that runs the helper knows. A
  character that is newer than its Unicode tables does not show. The spaces
  and the joiners are fixed lists, the same in every Python.
- Test the rule by property, on generated strings that mix combining marks,
  letters whose case folding is longer than the letter, joiners and every
  kind of space, and not on the strings of one bug. Keep names as they are
  really written among the tests: a Persian word with U+200C, a Sinhala one
  with U+200D, a Japanese file name with U+3000 and a path with two spaces
  in a row. Then give the output of a helper to the helper that reads it
  next, and check that they count the same names (checked in review).

### Order

- The outcome does not depend on the order of rows, pairs, items or keys.
  Where a rule has to choose between two items that are alike, it chooses by
  their values, not by their place in the input (checked in review).
- Malformed input is malformed wherever it stands. Check every row before a
  rule can skip it, for example before two rows are merged (checked in
  review). One case is apart: a table that a helper does not convert,
  because its header or its file cells do not say what the rows are, is
  `undetermined` with that reason, and its other cells are not read. What
  they hold is reported when the table is one that the helper reads.
  `SKILL.md` names the faults that end the reading there.
- A finding that one row or one variant of a calculation establishes is not
  withdrawn because another one could not be decided. The result is `finding`
  and `reasons` names both (checked in review).
- Test by shuffling: the same rows in every order, or in a few hundred random
  orders, give the same outcome (checked in review).

### Cost

- The time and the memory that a helper takes grow no faster than about in
  proportion to the bytes of its input. A membership test on a list, a sum
  that copies its total, or a search window that one long event widens, each
  inside a loop over the rows, makes it quadratic (checked in review).
- A value of the caller that is echoed in the output has a stated largest
  depth, and a deeper one is malformed input: `json.dumps` with an indent
  prints a line for each level, and Python stops with `RecursionError` at
  about 1000 levels (checked in review).
- `analyze` raises `ValueError`, and not `RecursionError`, for a value that
  is nested deeper than Python reads, whichever key holds it. Do not build a
  message from a value before its type is checked.
- Where the output or the work is larger than the input by its nature, such
  as a list of the pairs that disagree or a comparison of every pair of
  events at the same time, `## Input contract` bounds the number that sets
  its size, and an input beyond it is malformed input: 100 sensors in
  `tdoa-localization`, 50 different labels on one item in
  `inter-annotator-agreement`, 1000000 pairs of events within reach of each
  other in `detector-performance-evaluation` (checked in review).
- What is printed is bounded like the time. No part of the output grows with
  the product of two sizes of the input. A name is at most 1000 characters
  (see [Text](#text)), so a name that the output repeats, for each event or
  each pair, costs a bounded number of bytes each time. Where the reasons of
  one kind could outgrow the input, such as one for each row of a table or
  one for each pair of sensors, the helper lists the first 20 and then one
  line that says how many more there are. The outcome and the other keys of
  the output still cover all of them (checked in review).
- Measure it: the bytes of the output against the bytes of the input, for an
  input of n rows and one of 2n. The ratio must not grow (checked in review).

### Allowed imports

Every Python file under `skills/` may import only these standard-library modules
and their submodules:

`bisect`, `cmath`, `collections`, `csv`, `datetime`, `decimal`, `fractions`,
`functools`, `heapq`, `io`, `itertools`, `json`, `math`, `operator`, `pathlib`,
`random`, `re`, `statistics`, `string`, `sys`, `unicodedata`.

Any other import fails the suite, including `os`, `subprocess`, `urllib` and
third-party packages. These fail too:

- a relative import;
- a private name, or a module that is not allowed, taken from an allowed one, such as
  `from random import _os`;
- any use of the bare names `__import__`, `eval`, `exec`, `compile` or
  `__builtins__`, called or not. An attribute with such a name is fine, for example
  `re.compile`.

The check reads import statements and bare names. It does not follow attributes, such
as `random._os`, so look for those in review.

## Shared event format

An event is an annotation or a detection with a start and an end in one
recording. A helper that writes or reads events uses this format, so that the
output of one skill can be the input of another. An event is a JSON object with
these keys:

| Key | Required | Value |
| --- | --- | --- |
| `recording` | yes | Name of the recording that holds the event. |
| `start_s` | yes | Start of the event, in seconds from the start of `recording`. |
| `end_s` | yes | End of the event, in seconds from the start of `recording`. |
| `low_hz` | no | Lower frequency bound of the event, in hertz. |
| `high_hz` | no | Upper frequency bound of the event, in hertz. |
| `label` | yes | Class given to the event, such as a species or a call type. |
| `channel` | no | Channel of the recording the event was marked on. |
| `score` | no | Score that a detector or classifier gave the event. |
| `source_row` | no | Row of the source table the event was read from. |

- A helper that converts another format to this one writes all nine keys. A value
  that the source does not supply is `null`.
- A helper that reads events requires the four keys marked `yes`. The other five
  are optional, unless its `## Input contract` says otherwise. The rules for
  [required and optional keys](#malformed-input) apply to each event.
- Both times count from the start of the recording, never from the start of a
  deployment or of a table that covers several files.
- A test compares the table above with `EVENT_KEYS` and `REQUIRED_EVENT_KEYS`
  in [tests/test_input_checks.py](../tests/test_input_checks.py). Change both
  together.
