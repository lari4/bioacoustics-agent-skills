---
name: individual-identity-control
description: "Detect caller-label confounding and estimate an identity-only classification baseline. Use when asking whether a call classifier could be recognizing individuals instead of call types, when some labels come from only one animal, or when scoring how well caller ID alone predicts the label. Not for callers or recordings shared between train and test splits (use data-leakage-audit)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Caller effects

Detect caller-label confounding and estimate an identity-only classification baseline.

## Input contract

Supply training and test rows of caller ID and target label using consistent pseudonyms. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Tabulate label support per caller. Identify labels found in only one individual and verify caller IDs across sessions.
2. Predict the most frequent training label for each caller. Fall back to the global majority for unseen callers. Ties use first occurrence.
3. Compare with a caller-disjoint acoustic evaluation. Report seen-caller coverage and repeat with devices or sites as IDs.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `accuracy` equal to `0.5`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

A high score indicates a shortcut opportunity. A low baseline cannot rule out subtler identity cues.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
