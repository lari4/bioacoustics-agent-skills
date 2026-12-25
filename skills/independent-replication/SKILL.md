---
name: independent-replication
description: "Check replication sample separation and agreement within a declared numeric tolerance. Use when comparing the effect in a new dataset with the original estimate, or checking whether two studies share animals, colonies or recordings. Not for overlap between training and test splits (use data-leakage-audit)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Independent replication

Check replication sample separation and agreement within a declared numeric tolerance.

## Input contract

Provide original and replication objects containing independent unit IDs and an effect on a common scale. Supply an absolute tolerance. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Freeze the original estimand, exclusion rules, code revision and tolerance. Have a separate analyst reconstruct the workflow.
2. Compare unit identifiers across datasets and reconcile recording provenance. Compute the signed difference in estimates.
3. Report intervals for each estimate and for their difference. Investigate population or equipment shifts before interpreting disagreement.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `disjoint` equal to `true`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

A deterministic rerun tests reproducibility. Point estimates within tolerance do not establish equivalence or independent provenance.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
