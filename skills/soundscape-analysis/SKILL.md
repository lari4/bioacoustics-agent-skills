---
name: soundscape-analysis
description: "Compare acoustic activity across sites after accounting for unequal recording effort. Use when comparing the share of recorded time with sound activity between ponds, reefs or forest plots, or when recorders ran for different lengths of time. Not for call rates in different behaviors such as resting or flight (use context-signal-association)."
license: MIT
metadata:
  category: bioacoustics
  status: cross-taxon-example
  template: "1"
---

# Soundscape effort

Compare acoustic activity across sites after accounting for unequal recording effort.

## Input contract

Use rows of site, usable seconds and active seconds for nonoverlapping observation windows. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Stratify by habitat, local hour and weather. Reconcile scheduled effort with actual recorder uptime.
2. Take the union of active intervals within each usable window. Sum active and usable time before division.
3. Report effort and fractions per site. Compare matched hours and resample independent days when adding uncertainty.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `sites` equal to `2`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Missing recordings are missing effort. Activity fractions depend on the detector and do not estimate abundance.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
