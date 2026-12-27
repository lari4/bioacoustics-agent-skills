---
name: data-leakage-audit
description: "Find recording, caller, session or content identifiers shared across evaluation splits. Use when checking whether the same animal, recording or session is in both training and test data, or rechecking a split after regrouping it. Not for how well caller ID alone predicts the label (use individual-identity-control) or for data a pretrained model may have seen (use pretraining-contamination-audit)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Split leakage

Find recording, caller, session or content identifiers shared across evaluation splits.

## Input contract

Use row objects containing split and every grouping key in fields. Include parent recording IDs for derived clips and stable content digests when available. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Define generalization goals and choose disjoint keys accordingly. Reconstruct parent IDs before augmenting, cutting or denoising.
2. Map each key value to its splits. Investigate every collision and check near-duplicates and time-overlapping clips separately.
3. Rebuild splits by connected groups. Refit preprocessing and model selection without the held-out groups and rerun the audit.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `collisions` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

No collisions means only the supplied identifiers passed. Incorrect IDs and transformations fitted on all data remain risks.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
