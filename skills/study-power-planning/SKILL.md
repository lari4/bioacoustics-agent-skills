---
name: study-power-planning
description: "Compute the minimum detectable effect of a planned two-group study with clips nested in individuals. Use when deciding how many animals and clips per animal to record before a playback or comparison study, or what effect a planned sample can detect. Not for the effective sample size of collected data (use pseudoreplication-audit) or for judging an obtained interval (use hypothesis-falsification)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Study power planning

Compute the minimum detectable effect of a planned two-group study with clips nested in individuals.

## Input contract

Supply `individuals_per_group`, a whole number from 2 to 1000000, and
`clips_per_individual`, a whole number from 1 to 1000000. The two groups have
the same size. `1.0` and `2e1` are whole numbers. A count of `1.5`, a boolean,
or a count outside its range is malformed.

Supply `alpha`, from 1e-12 to 0.5, and `power`, above `alpha` and at most
1 - 1e-12. The test is two-sided. A power that is not above alpha is
malformed. For this formula the sum of the two quantiles is zero when power
equals alpha/2, which is already outside that rule.

Supply `icc_values`, 1 to 20 correlations from 0 to 1. Twenty is the bound
because each correlation is printed as its own effect. An empty list, a 21st
correlation, or a correlation outside 0 to 1 is malformed. The length is
checked before any correlation is read.

Optionally supply `smallest_effect_of_interest`, in standard deviations, from
1e-6 to 1000. Leave the key out, or give `null`, when you have not chosen it.
The helper has no limit of its own, and the outcome is then `undetermined`.

A further key is ignored. The command reads the file as UTF-8. A byte order
mark at its start is no part of the text. A key that one object holds twice
is malformed, and so is a number with a decimal point or an exponent that a
floating-point number does not hold. The rules are under "Helper" in
`docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Choose the individuals per group and the clips per individual before you
   record. Both groups have that same size.
2. Choose `alpha` and `power` for a two-sided test of the difference of two
   means.
3. List the intraclass correlations you want to plan for, from 0 to 1. Use
   more than one when the correlation is not known yet.
4. Choose `smallest_effect_of_interest` in standard deviations before you look
   at the result. Leave it out if you only want the detectable effects.
5. Run the local check. It reads one JSON file and does not read audio.
6. Read `minimum_detectable_effect` at each correlation before you treat the
   planned sample as large enough.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. The
example is derived by hand: 8 individuals, 2 clips, alpha 0.05, power 0.9,
correlations 0, 0.5 and 1, and a smallest effect of 1.5. The normal areas are
the printed table in NIST/SEMATECH section 1.3.6.7.1. The sum of the quantile
at 0.975 and the quantile at 0.900 lies in an interval that does not change
the third decimal of any of the three effects. There are 16 observations per
group. At correlation 0 the design effect is 1 and the effective sample size
is 16. At 0.5 the design effect is 3/2 and the effective sample size is 32/3.
At 1 the design effect is 2 and the effective sample size is 8. The rounded
effects are 1.146, 1.404 and 1.621. Only 1.621 exceeds 1.5.

Each minimum detectable effect is the computed float rounded half up to three
decimal places. The comparison uses that rounded number, read back as the
fraction it prints. A rounded effect equal to the limit does not fail. An
effect below 0.0005 rounds to 0.000 and does not exceed a positive limit.

The output holds these keys for every outcome:

- `individuals_per_group` and `clips_per_individual`: the whole numbers that
  were read.
- `alpha` and `power`: the numbers that were read.
- `observations_per_group`: the individuals times the clips.
- `smallest_effect_of_interest`: the number that was read, or `null` when it
  was not declared.
- `effects`: one object per correlation, sorted by the correlation. A
  repeated correlation is repeated in the output. Each object holds `icc`,
  `design_effect`, `effective_n` and `minimum_detectable_effect`.
  `design_effect` and `effective_n` are the floats nearest to the fractions.
  The effect is the rounded value above.

A reason prints three decimals of the effect and six decimals of the
correlation and of the limit. The outcomes are:

- `finding`: the rounded effect exceeds `smallest_effect_of_interest` at any
  listed correlation. Every such correlation is named. There are at most 20.
- `undetermined`: `smallest_effect_of_interest` was not declared. The effects
  are still returned.
- `pass`: the limit was declared and no rounded effect exceeds it.

## Interpretation and handoff

A `pass` means every listed correlation has a rounded detectable effect at or
below the smallest effect you set. It does not mean the study is worth
running, and it does not replace a model that keeps the nesting.

With a `finding`, the planned sample cannot detect an effect as small as the
one you set, at the correlation named in `reasons`. Add individuals, or accept
a larger effect, and run the check again. Clips beyond the first one do not
help once the correlation is 1: the effective sample size is then the number
of individuals.

An `undetermined` result still returns every effect. Declare the smallest
effect of interest before you call the plan large enough.

Return the counts, alpha, power, the correlations, the limit and why you chose
it, and the whole output. The result is for two groups of equal size. It is
not a sample size for unequal clusters, a paired test, or a count outcome.

## Related skills

- `hypothesis-falsification`: when the question is whether an interval that was already obtained reaches a minimum effect declared in advance.
- `pseudoreplication-audit`: when the question is the effective sample size of clips that were already recorded.
- `clustered-resampling-inference`: when the question is an interval or a p-value that keeps every clip of one individual together.

## Gotchas

- Six rows of `references/sources.md` are marked `no`. The solved form, the
  minimum detectable effect as a standardized difference, is this helper's
  rearrangement of the sample-size equation. The opened text does not write
  that solved form. The lower tail is also this helper's choice: both
  quantiles are minus the quantile of a small probability. Each small
  probability, alpha / 2 and 1 - power, is formed from the decimal that was
  written, so a power of 0.999999999999 leaves a tail of 1e-12. No opened
  text says which tail to evaluate. The rounding half up to three decimals, and
  the comparison of that rounded number, are the comparison rule of this
  helper. No source sets them. The numeric ranges, including 1 to 20
  correlations, are bounds of this helper. No source states them. The
  command's refusal of a repeated key and of a number a float does not hold,
  and its ignoring of one leading byte order mark, follow the repository
  contract. That text was not reopened here. The tests check these rules.
- No small-sample correction is applied. Normal quantiles understate the
  detectable effect when the number of clusters is small, and the source
  gives no count below which that starts. One extra cluster per arm is not
  added. That row is marked `no`.
- The design effect uses equal cluster sizes. Clips per individual is the
  cluster size. The helper does not take a mean cluster size, and it does
  not plan unequal groups.
- The test is two-sided. A one-sided quantile is a different calculation,
  and this helper will not guess it.
- There is no built-in numeric threshold. Without
  `smallest_effect_of_interest` the outcome cannot be `pass`.
- A value equal to its limit does not fail. The comparison reads the rounded
  effect and the limit as fractions, so a finding can print an effect that
  was produced by a float below the limit.
- At correlation 0 the result is the unclustered study with the same number
  of observations per group. At correlation 1 it is the study with one clip
  per individual. With one clip per individual the effect does not rise with
  the correlation. With more than one, it does not fall.
- At most 1000000 individuals and 1000000 clips. The design effect is at most
  the clips per individual and there are at least 2 individuals, so 2 * DE / m
  and its square root are at most 1. The output grows by one effect object
  per correlation, and the list stops at 20.
