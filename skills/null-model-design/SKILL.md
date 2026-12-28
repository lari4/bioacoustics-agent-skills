---
name: null-model-design
description: "Generate a seeded null sequence preserving label counts and length within each bout. Use when shuffling call, note or syllable labels within each song or bout, or building a random baseline for call order. Not for a p-value from paired differences (use permutation-testing) or for transition probabilities in the observed sequences (use sequence-grammar-analysis)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Constrained shuffles

Generate a seeded null sequence preserving label counts and length within each bout.

## Input contract

Provide labeled bouts and an integer seed from 0 to the largest float, about 1.8e308. A negative seed is refused: the generator drops the sign, so -17 would repeat the shuffle of 17. Declare the statistic and exchangeability assumption separately. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Specify which structure should disappear and which nuisance structure should survive. Split bouts at context changes.
2. Permute labels independently within each bout. Verify lengths and counts against input and count blocks with any possible variation.
3. Repeat with distinct recorded seeds for a null distribution. Consider circular shifts instead if local autocorrelation should be preserved.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `variable_bouts` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Within-bout shuffling destroys run lengths and transition structure. Constant bouts contribute no randomization.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
