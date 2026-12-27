---
name: birdnet-analysis
description: "Plan BirdNET inference and filter exported detection windows for manual review. Use when setting up a BirdNET run, filtering exported detections at a chosen confidence threshold or planning manual checks. Not for clips similar to an example call (use perch-embeddings) or for call start and end times (use bird-vocalization-segmentation) or for choosing a threshold (use score-threshold-calibration)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "1"
---

# BirdNET detection review

Plan BirdNET inference and filter exported detection windows for manual review.

## Input contract

Use a locally authorized BirdNET release. Map exported file ID, start and end seconds, scientific name and confidence to rows in that order. Supply a threshold. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Record analyzer and model versions, language, overlap, location prior and license. Run the installed analyzer on a labeled pilot using its version-specific documentation.
2. Export detections and preserve raw scores. Select thresholds per species on development sites and run this filter separately per threshold.
3. Review random accepted and rejected windows blind to confidence. Match overlapping windows to annotated events before computing precision and recall.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `retained` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

This helper reads predictions only. Confidence is not calibrated presence probability. Overlapping windows are not independent animals.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.

[BirdNET Analyzer documentation and model terms](https://github.com/birdnet-team/BirdNET-Analyzer)
