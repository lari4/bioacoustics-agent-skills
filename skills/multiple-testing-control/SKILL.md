---
name: multiple-testing-control
description: "Adjust a complete family of p-values with Holm or Benjamini-Hochberg corrections. Use when many call features, call types or sites were each tested and the p-values need correcting, or choosing between family-wise error and false discovery rate control. Not for computing a p-value from paired differences (use permutation-testing)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Multiple testing

Adjust a complete family of p-values with Holm or Benjamini-Hochberg corrections.

## Input contract

Supply a list of raw p-values in hypothesis order, a method of holm or bh and a decision level alpha between zero and one. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Define the family and error target before inspecting significance. Include all planned comparisons, including unfavorable outcomes.
2. Use Holm for family-wise error control or BH for false discovery rate under independence or suitable positive dependence.
3. Return adjusted values in original order with raw values, hypothesis names and effect sizes. Preserve the family definition for replication.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `reject` equal to `[true,false,false]`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Adjustment cannot repair invalid tests, selective reporting or tuning hypotheses on evaluation data.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
