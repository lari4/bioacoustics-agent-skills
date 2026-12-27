---
name: bird-vocalization-segmentation
description: "Segment bird calls, insect pulses or other animal signals from frame scores with hysteresis and minimum duration. Use when turning frame-by-frame detector scores into call start and end times, setting onset and release thresholds, or dropping short events. Not for filtering BirdNET detections by confidence (use birdnet-analysis) or for reading annotation tables (use annotation-format-conversion)."
license: MIT
metadata:
  category: bioacoustics
  status: cross-taxon-example
  template: "1"
---

# Call boundaries

Segment bird calls, insect pulses or other animal signals from frame scores with hysteresis and minimum duration.

## Input contract

Supply evenly spaced frame scores, hop in seconds, onset and release thresholds and minimum duration. Frame zero starts at time zero. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Choose a target unit such as a syllable. Label overlapping sources separately on a calibration subset.
2. Tune onset and release on development recordings. Start at or above onset and close below release. Use half-open intervals.
3. Compare predicted and annotated events with one-to-one matching and a declared boundary tolerance. Report split and merged calls separately.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `count` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

A final open event closes at the score grid boundary. Check for truncation and adjust for centered frames before exporting annotations.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
