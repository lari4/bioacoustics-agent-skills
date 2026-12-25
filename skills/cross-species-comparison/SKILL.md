---
name: cross-species-comparison
description: "Compare a common acoustic trait across species while weighting individuals equally. Use when comparing peak frequency, call duration or another measured trait between species, or when some individuals contributed more calls than others. Not for measuring spectral features of a call (use acoustic-feature-extraction) or for imbalance in recorder or site between two groups (use confounder-detection)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Species comparisons

Compare a common acoustic trait across species while weighting individuals equally.

## Input contract

Supply species, individual ID and numeric trait per observation in common units. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Check equivalent behaviors, comparable frequency response and annotation rules. Specify the population sampled for each species.
2. Average repeated events within individuals, then average individual means within each species. Report individual counts.
3. Compare matched contexts and inspect sensitivity to outlying individuals. For evolutionary inference account for phylogenetic covariance.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `means` equal to `{"A":3,"B":1}`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Similar acoustics cannot establish homologous function. Two species alone provide limited evolutionary evidence.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
