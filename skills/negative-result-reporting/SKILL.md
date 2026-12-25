---
name: negative-result-reporting
description: "Distinguish imprecise negative findings from intervals confined to a negligible effect region. Use when writing up a non-significant result, or asking whether a confidence interval rules out effects large enough to matter or is too wide to tell. Not for checking an interval against a minimum effect predicted in one direction (use hypothesis-falsification)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Negative findings

Distinguish imprecise negative findings from intervals confined to a negligible effect region.

## Input contract

Provide point estimate, uncertainty interval and positive smallest effect of interest in matching units. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Recover the original outcome and planned analysis. Report sample flow, missing data, exclusions and failed runs.
2. Compare the full interval to the prespecified symmetric negligible region. Identify which meaningful effects remain compatible.
3. Publish the effect, interval method and level, sensitivity analyses and deviations alongside the null finding. Archive the analysis manifest.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `inside_region` equal to `false`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

A nonsignificant test cannot establish absence. Formal equivalence requires an appropriate design and interval procedure.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
