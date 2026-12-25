---
name: permutation-testing
description: "Compute an exact two-sided sign-flip p-value for a small paired study. Use when testing paired differences, such as playback minus control for each animal, with at most 18 pairs, or looking for an exact alternative to a paired t-test. Not for shuffling call order within bouts (use null-model-design) or for correcting many p-values (use multiple-testing-control)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Paired permutation test

Compute an exact two-sided sign-flip p-value for a small paired study.

## Input contract

Supply one finite signed difference per independent exchangeable pair, up to 18 pairs. Use the same contrast direction throughout. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Choose the paired unit before testing. Aggregate repeated calls within independent units. Justify swap symmetry under the null.
2. Enumerate every within-pair swap including the observed assignment. Count absolute sums at least as large as observed, including ties.
3. Report the mean difference, pair count, exact tail count and total assignments. Correct across the planned hypothesis family.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `p_two_sided` equal to `0.25`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

This test requires independent sign flips under the null. Do not apply it to autocorrelated windows or unmatched groups.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
