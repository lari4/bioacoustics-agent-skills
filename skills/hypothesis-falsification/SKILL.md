---
name: hypothesis-falsification
description: "Evaluate a preregistered directional prediction against an interval for the target effect. Use when asking whether a confidence interval reaches the minimum effect predicted in advance, or deciding before a study which result would count against the hypothesis. Not for asking whether an effect is negligible in either direction (use negative-result-reporting)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Falsification criteria

Evaluate a preregistered directional prediction against an interval for the target effect.

## Input contract

Use an effect oriented so larger values favor the hypothesis, an interval and a minimum predicted effect in the same units. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Freeze the population, contrast, minimum effect and confidence procedure before opening test results.
2. Check the interval against the predicted region. Distinguish an interval fully below the minimum from an interval spanning the boundary.
3. Record alternative mechanisms and design an independent test separating at least two explanations. Log any post hoc changes.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `status` equal to `"below_prediction"`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

This is a compatibility check conditional on measurement and model assumptions. It cannot prove a hypothesis.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
