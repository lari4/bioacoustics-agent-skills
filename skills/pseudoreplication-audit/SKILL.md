---
name: pseudoreplication-audit
description: "Name the independent unit and the effective sample size of nested observations. Use when asking how many individuals, sites or encounters a set of clips represents, or whether a reported test counted clips rather than units. Not for identifiers shared across evaluation splits (use data-leakage-audit) or for imbalance of a nuisance factor (use confounder-detection)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Pseudoreplication audit

Name the independent unit and the effective sample size of nested observations.

## Input contract

Supply `levels`, the nesting from the outside in, `unit`, the level a test
should treat as one replicate, `response`, the name of the numeric field, and
`observations`, one object per clip or measurement. `unit` must be one of the
levels. `response` must not be the name of a level. Each observation carries
every level and the response. A further key is ignored when it is itself a
name and the object does not hold that name twice. Names are read in Unicode
NFC. Two names of one kind that differ only in spaces or joiners are
malformed, because they would look like one unit and be counted as two.

A unit is the path of names from the outermost level through `unit`. The same
individual name under two sites is two units. The helper does not invent an
identifier that ignores the outer levels.

`levels` holds 1 to 8 names. `observations` holds 1 to 100000 objects. A
response is 0 or from 1e-6 to 1e6 in size, and it may be negative. Those
bounds keep every sum of squares inside a floating-point number. An empty
list of observations is malformed.

Optionally supply `test_n`, the sample size a test reported, `max_top_share`,
the largest acceptable share of observations in one unit, and
`min_effective_n`, the smallest acceptable effective sample size. Leave a key
out or give `null` when you have not chosen it. The helper has no limit of
its own, and the outcome is then `undetermined` for that check. `test_n` is a
whole number from 1 to 1e15. `max_top_share` is a number from 1e-6 to 1.
`min_effective_n` is a number from 1e-6 to 1e15. A value outside its range, a
boolean, or a sample size of 0 is malformed.

The command reads the file as UTF-8. A byte order mark at its start is no
part of the text. A key that one object holds twice is malformed, and so is a
number with a decimal point or an exponent that a floating-point number does
not hold. The rules are under "Helper" in `docs/skill-contract.md` of this
repository.

Follow `examples/input.json`.

## Procedure

1. List the nesting from the outside in, such as site, then individual, then
   bout. Put that list in `levels`, and set `unit` to the level the test
   should treat as one replicate.
2. Put one row in `observations` for each clip or measurement, with the label
   at every level and the numeric response.
3. If a paper reports a sample size, put it in `test_n`. Choose
   `max_top_share` and `min_effective_n` before you look at the result.
4. Run the local check. It reads one JSON file and does not read audio.
5. Read `unit_count`, `effective_n` and `top_share` before treating the clips
   as independent replicates.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. The
example is invented: six clips, three individuals, responses 1, 1, 1, 2, 2
and 4. By hand, N = 6 and k = 3, so the grand mean is 11/6.

```text
SSA = 3 * (1 - 11/6)^2 + 2 * (2 - 11/6)^2 + (4 - 11/6)^2
    = (75 + 2 + 169) / 36 = 41/6
```

The within-unit sum of squares is 0, so the repeatability is 1. The group
size n0 is (1/2) * (6 - (9 + 4 + 1) / 6) = 11/6. The design effect uses the
average cluster size N/k = 2, not n0: 1 + (2 - 1) * 1 = 2. The effective
sample size is 6/2 = 3, which is the number of units. The most active
individual has 3 of the 6 clips, a share of 1/2. `test_n` is 6, which is
larger than 3 units. The share equals `max_top_share` and the effective
sample size equals `min_effective_n`, so neither of those checks fails.

The helper reads each response and each limit as the decimal that was written
and compares in exact fractions. A share of 1/2 does not exceed a limit
written as 0.5. A number of up to 15 significant digits is always read so.
The command refuses a longer number unless it equals the shortest decimal
that gives the same float. `analyze` called in process takes a float for that
shortest decimal. The output holds:

- `level_counts`: one count per level, in the order of `levels`. The count is
  the number of distinct paths from the outside through that level.
- `observation_count` and `unit_count`: N and the number of units.
- `cluster_size_mean`: N / k, the average the design effect uses.
- `group_size_n0`: the ANOVA group size. It is `null` only when there are
  fewer than 2 units. It is 1 when every unit has one observation, and the
  repeatability is then `null`.
- `icc`: the ANOVA repeatability. It may be negative. It is `null` when it
  is not defined.
- `design_effect` and `effective_n`: N / k in the design effect, then N
  divided by that effect. Both are `null` when `icc` is `null` or below 0.
- `top_unit`, `top_count` and `top_share`: the unit with the most
  observations, how many, and that count divided by N. The same count on two
  units keeps the path that is first by code point.
- `test_n`: the whole number that was read, or `null`.

Each computed number is the float nearest to the fraction. A reason prints
six decimals of that float. The name of a level is written there as JSON
writes text: in double quotes, with a backslash before a double quote and
before a backslash. The outcomes are:

- `finding`: `test_n` is larger than `unit_count`; or `top_share` exceeds
  `max_top_share`; or `effective_n` was computed and is below
  `min_effective_n`. A finding is reported even when another check could not
  be judged. The counts and the repeatability are still returned.
- `undetermined`: `test_n`, `max_top_share` or `min_effective_n` was not
  declared; fewer than 2 units; every unit has one observation; the response
  does not vary; or `icc` is below 0, so the design effect, which is stated
  for a correlation from 0 to 1, was not applied.
- `pass`: all three checks ran, none failed, and `icc` is from 0 to 1, so
  `effective_n` was computed.

A value equal to its limit does not fail. The comparison uses the fractions,
so a finding can print two numbers that look the same at six decimals.

## Interpretation and handoff

A `pass` means the reported sample size is not larger than the number of
units, the most active unit is within the share you allowed, and the
effective sample size is at least the minimum you set. It does not mean the
study was well designed, and it does not replace a model that keeps the
nesting.

With a `finding`, do not treat the clips as independent replicates. Report
`unit_count` and `effective_n` beside the sample size the test used. When
`icc` is 1, `effective_n` is the number of units: the clips inside a unit add
nothing.

An `undetermined` result still returns every count that could be computed.
Declare the missing limit, or say why the repeatability could not support a
design effect. A negative repeatability is a number, and this helper does not
turn it into a design effect.

Return the levels, which level was the unit, the limits and why you chose
them, and the whole output. The helper does not echo the response values.

## Related skills

- `data-leakage-audit`: when the question is whether the same recording or individual appears on both sides of an evaluation split.
- `confounder-detection`: when the question is whether a nuisance factor is unbalanced between the classes of a comparison.
- `clustered-resampling-inference`: when the question is an interval or a p-value that keeps every clip of one individual together.
- `study-power-planning`: when the question is how many individuals and clips per individual to record before a study, rather than the effective sample size of clips already recorded.

## Gotchas

- Three rows of `references/sources.md` are marked `no`. The share of the most
  active unit is computed here, and the open abstract of Machlis, Dodd and
  Fentress does not define it. The numeric ranges and what the command
  refuses when it reads the file are rules of this helper. No source states
  them. The tests check both.
- A negative ANOVA repeatability is reported. `design_effect` and
  `effective_n` are then `null`. The design-effect sources state a
  correlation from 0 to 1.
- The same name under two outer labels is two units. Collapsing those rows
  into one individual is a different question, and this helper will not guess
  it.
- n0 can be lower than N/k when the units have different sizes. The design
  effect uses N/k. At a repeatability of 1 the effective sample size is the
  number of units either way.
- There is no built-in numeric threshold. Without `test_n` and both limits
  the outcome cannot be `pass`. The comparison of `test_n` with the number of
  units needs no second threshold: a larger N is the fault named by Hurlbert.
- The most active unit is chosen by its count, then by the code points of the
  formed names. The order of the rows does not decide a tie.
- Extra samples from one experimental unit are not extra degrees of freedom
  for a test of that unit. `effective_n` is not a corrected degrees of
  freedom for a named test. It is N divided by the design effect.
- A reason prints six decimals. The comparison uses the exact fractions, so a
  finding can show a share and a limit that look the same.
- At most 100000 observations and 8 levels. The helper reads them once. The
  output does not grow with the number of observations, and the reasons are a
  fixed set of at most six lines.
