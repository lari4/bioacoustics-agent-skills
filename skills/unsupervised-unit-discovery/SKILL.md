---
name: unsupervised-unit-discovery
description: "Discover candidate vocal units by deterministic clustering of small embedding sets. Use when grouping unlabeled calls into candidate types, running k-means on embeddings or acoustic features, or checking whether clusters hold up for different k. Not for ranking clips by similarity to one example (use perch-embeddings) or for counting types in calls already labeled (use vocal-repertoire-discovery)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Candidate units

Discover candidate vocal units by deterministic clustering of small embedding sets.

## Input contract

Supply a rectangular matrix of feature rows in stable event order and an integer k. Normalize on training recordings first. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Split by animal or session before representation fitting. Remove duplicated and padded clips.
2. Initialize with the first row and then the most distant row from existing centers. Iterate nearest-center assignment and mean updates.
3. Repeat over k and row order. Compare co-assignment across runs and inspect medoids against identity, recorder and noise labels.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `assignments` equal to `[0,0,1,1]`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Euclidean clusters are exploratory. Empty clusters or insufficient distinct points require another k. A cluster need not encode meaning.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
