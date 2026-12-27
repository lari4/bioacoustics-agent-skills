---
name: perch-embeddings
description: "Plan Perch embedding extraction and retrieve similar examples from exported vectors. Use when finding clips that sound like an example call, ranking clips by embedding similarity, or planning the extraction. Not for grouping unlabeled calls into types (use unsupervised-unit-discovery) or for BirdNET detections (use birdnet-analysis) or for checking model inputs (use model-input-contract-check)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "1"
---

# Perch retrieval

Plan Perch embedding extraction and retrieve similar examples from exported vectors.

## Input contract

Use a query vector and an ID-to-vector mapping from one Perch checkpoint, layer, sample-rate convention and pooling strategy. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Check model terms and record checkpoint, resampler, window alignment and padding. Use the model documentation to extract embeddings locally and retain clip IDs.
2. Separate reference and query recordings by session. L2-normalize nonzero embeddings and rank references by cosine similarity.
3. Measure retrieval at a fixed k on independently labeled queries. Compare same-device and cross-device retrieval and inspect hard negatives.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `nearest` equal to `"b"`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

The helper ranks existing vectors only. Similarity can reflect background, equipment or identity. Never mix incompatible checkpoints.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.

[Perch project](https://github.com/google-research/perch) · [Perch model terms](https://www.kaggle.com/models/google/bird-vocalization-classifier)
