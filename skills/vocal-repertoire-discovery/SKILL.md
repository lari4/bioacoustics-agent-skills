---
name: vocal-repertoire-discovery
description: "Estimate observed repertoire size and expected richness at equal sampling depth. Use when counting the call types recorded from an animal or site, comparing repertoire size when some animals have far more recorded calls than others, or running rarefaction on call labels. Not for finding candidate types in calls that have no labels yet (use unsupervised-unit-discovery)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Repertoire richness

Estimate observed repertoire size and expected richness at equal sampling depth.

## Input contract

Supply one label per annotated event and an integer rarefaction depth. Run separately by animal or site. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Freeze a label vocabulary and audit ambiguous events using independent annotators.
2. Count types and singletons. Set depth no higher than the smallest comparison sample and calculate expected richness under sampling without replacement.
3. Plot richness over increasing depths. Compare balanced animals and repeat after merging uncertain labels.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `types` equal to `2`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Rarefaction conditions on observed types. Missed calls, detection bias and temporal dependence can distort comparisons.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
