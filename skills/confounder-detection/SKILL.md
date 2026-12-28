---
name: confounder-detection
description: "Screen for imbalance in a categorical nuisance factor between two groups. Use when asking whether recorder model, site, season or another category is unevenly spread between two groups of calls, or which categories occur in only one group. Not for labels that depend on which animal is calling (use individual-identity-control) or for a score a site could explain (use recorder-site-shortcut-probe)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Covariate overlap

Screen for imbalance in a categorical nuisance factor between two groups.

## Input contract

Supply group and factor rows such as behavior and recorder model. Run once per prespecified factor. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Draw plausible causal paths first. Distinguish prior causes from mediators and selection variables.
2. Compute total variation between empirical factor distributions and list levels present in just one group.
3. Restrict to common support or collect matched data. Compare adjusted and unadjusted estimates and document changes to the target population.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `total_variation` equal to `0.5`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Imbalance flags a potential shortcut. Balanced marginal factors can hide joint imbalance and unmeasured confounding.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
