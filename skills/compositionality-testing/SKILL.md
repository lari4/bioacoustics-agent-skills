---
name: compositionality-testing
description: "Test generalization to unseen call combinations using paired predictions from competing models. Use when asking whether the outcome for a new call combination can be predicted from its component calls, or comparing an additive model with a baseline on held-out call pairs. Not for how often one call follows another in a sequence (use sequence-grammar-analysis)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Combination generalization

Test generalization to unseen call combinations using paired predictions from competing models.

## Input contract

Supply training pairs of component labels and test rows of left component, right component, observed numeric outcome, additive prediction and baseline prediction. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Hold out entire ordered combinations. Require both components in their respective training positions and exclude near-duplicate bouts.
2. Fit component and frequency-matched baseline models on training data only. Freeze predictions and compare held-out absolute errors.
3. Repeat over held-out combinations and callers. Test order-reversed controls and report uncertainty by combination.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `mae_gain` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Predictive improvement is compatible with several mechanisms. Semantic compositionality needs independent evidence of component meanings and receiver behavior.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
