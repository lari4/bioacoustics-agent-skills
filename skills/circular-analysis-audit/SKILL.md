---
name: circular-analysis-audit
description: "Find records that both chose an analysis setting and tested the result of that choice. Use when call types, clusters, features or a threshold were chosen on the data that the test then uses, or checking for double dipping. Not for animals or recordings shared between training and test splits (use data-leakage-audit)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Circular analysis audit

Find records that both chose an analysis setting and tested the result of that choice.

## Input contract

Supply `steps`, 2 to 50 objects. Each object is one step of the analysis.
`name` is text of 1 to 1000 characters. `role` is `selection` or `test`.
`records` is the list of records the step used, or `null` when that list is
not known. All steps together hold at most 100000 records. A `null` list
adds none of them. An empty list is malformed.

A record is a name or a whole number from 0 to 1e15. A whole number may be
written as `1.0` or `2e1`, and it is read as that integer. A name and a
number are never the same record: `"1"` and `1` are two records. Names are
read in Unicode NFC. Two names of one kind that differ only in spaces or
joiners are malformed. Every record is one kind. Step names and the names
in `depends_on` are another kind.

A test carries `depends_on`, the names of the selection steps whose choices
it uses. The list may be empty. A selection step must not carry
`depends_on`. A name listed twice in `depends_on` is malformed, and so is a
name that matches no step or that names a test. A record listed twice in
one step is malformed, and so is a second step with the same name. At least
one step must be a test.

Optionally supply `max_shared_share`, a number from 0 to 1. Leave it out or
give `null` when you have not chosen it. The helper has no limit of its own,
and the share is then not judged.

A further key is ignored when it is itself a name and the object does not
hold that name twice. The command reads the file as UTF-8. A byte order mark
at its start is no part of the text. A key that one object holds twice is
malformed, and so is a number with a decimal point or an exponent that a
floating-point number does not hold. The rules are under "Helper" in
`docs/skill-contract.md` of this repository.

The two bounds are checked before a set of records is built. Follow
`examples/input.json`.

## Procedure

1. List each step that chose a setting, such as a clustering or a threshold,
   and each step that tested the result.
2. Put the records each step used. Use `null` when the list is not known.
   Do not leave the list empty.
3. On each test, name every selection step whose choice the test uses,
   including a step that reaches the test only through another step. The
   helper does not follow a chain.
4. Choose `max_shared_share` before you look at the result. A limit of 0
   asks whether the test reuses any record that chose the setting.
5. Run the local check. It reads one JSON file and does not read audio.

The definitions and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. The
example is invented. Clustering, a selection, holds a, b and c. Threshold,
a selection, holds d and e. Evaluation, a test, holds a, b and f, and it
depends on both selections.

By hand the test has 3 records. It shares a and b with clustering, which is
2, so the share is 2/3. It shares nothing with threshold, so the share is
0/3 = 0. The limit is 0. 2/3 is above 0, and 0 is not. The record count is
3 + 2 + 3 = 8.

The helper reads the limit as the decimal that was written and compares in
exact fractions. A share of 1/2 does not exceed a limit written as 0.5. The
output holds:

- `step_count`: how many steps were read.
- `test_count`: how many of them are tests.
- `record_count`: the sum of the lengths of the known record lists.
- `pairs`: one object per test and per selection step it depends on, sorted
  by the test name and then the selection name, in Python string order.
  `test` and `selection` are those names in Unicode NFC. `shared_count` is
  how many records the two lists both hold. `test_record_count` is the
  length of the test list. `shared_share` is the first divided by the
  second. When the test list or the selection list is `null`, the share and
  the shared count are `null`. The test's own length is `null` only when
  the test list is `null`.

Each computed share is the float nearest to the fraction. A reason prints
six decimals of that float. A name in a reason is written as JSON writes
text: in double quotes, with a backslash before a double quote and before a
backslash. The outcomes are:

- `finding`: `max_shared_share` was declared, and a computed share exceeds
  it. A finding is reported even when another pair could not be judged. The
  counts that could be computed are still returned.
- `undetermined`: the limit was not declared; a test or a selection it
  depends on has `records` equal to `null`; or a test depends on no
  selection step. A null list on a selection that no test names does not
  by itself make the result undetermined.
- `pass`: every test names at least one selection, every such pair has two
  known lists, the limit was declared, and no share exceeds it.

A value equal to its limit does not fail. The comparison uses the fractions,
so a finding can print a share and a limit that look the same at six
decimals. Reasons name every finding and then every check that did not run,
in this order: pairs above the limit, pairs whose records are not known,
tests that depend on no selection, an undeclared limit. Each of the first
three lists 20 lines and then one line that counts the rest. The `pairs`
list still holds every pair.

## Interpretation and handoff

A `pass` means every computed share is within the limit you set, every test
named at least one selection, and none of those lists was unknown. It does
not mean the selection and the test are independent.

With a `finding`, do not treat that test as independent of that selection.
The records were used both to choose the setting and to test the result of
the choice.

An `undetermined` result still returns every number that could be computed.
A share that was not computed is `null`. Declare the missing limit, or say
which list was unknown, or name the selection steps the test actually uses.

Return the limit and why you chose it, and the whole output. The helper
does not echo the record lists.

## Related skills

- `data-leakage-audit`: when the question is whether the same animal or recording appears in both a training split and a test split.
- `unsupervised-unit-discovery`: when the question is how to find call types by clustering.
- `score-threshold-calibration`: when the question is which score to treat as a detection.
- `hypothesis-falsification`: when the question is whether an obtained interval meets a prediction.
- `cluster-validation-indices`: when the question is whether a clustering is separated and whether two partitions agree, rather than whether the records that chose the clusters also test them.

## Gotchas

- Four rows of `references/sources.md` are marked `no`. The shared share is
  computed here. No opened source defines it. Dependence is not followed
  through a chain. The caller lists every selection step, including one
  that affects the test only through another step. Neither opened source
  defines a chain. The numeric ranges, the six decimals and the 20-line
  cap are bounds of this helper. The command's refusal of a repeated key
  and of a number a float does not hold is the repository contract, and
  RFC 8259 was not reopened here. The tests check these.
- Disjoint records from the same individual are not independent.
  `data-leakage-audit` compares animals and recordings shared between
  training and test splits. A shared share of zero also misses the case
  Gao, Bien and Witten describe: assigning test observations to clusters
  defined on another set is still circular when the two record lists are
  disjoint. This helper does not catch that case.
- There is no built-in numeric threshold. Without a declared limit, known
  lists, and at least one selection on every test, the outcome cannot be
  `pass`.
- A whole number outside 0 to 1e15, a boolean, or a whole number a float
  does not hold is malformed. The message is a `ValueError`. The helper
  does not let that number become an `OverflowError`.
- A reason prints six decimals. The comparison uses the exact fractions,
  so a finding can show a share and a limit that look the same.
- At most 50 steps and 100000 records. The helper checks both bounds
  before it builds a set, and the share is a set intersection. The output
  has one pair per dependency, not one line per record.
