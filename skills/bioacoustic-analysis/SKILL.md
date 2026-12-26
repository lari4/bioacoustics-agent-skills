---
name: bioacoustic-analysis
description: "Audit recording quality before comparing animal calls or selecting field recordings. Use when checking field recordings for clipping, DC offset or low level, asking whether a recording is usable, or deciding which files to exclude. Not for measuring how far a call rises above background noise (use acoustic-noise-control) or for SPL and other calibrated levels (use acoustic-units-and-calibration)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "1"
---

# Recording quality

Audit recording quality before comparing animal calls or selecting field recordings.

## Input contract

Use normalized mono samples in [-1,1] and the original sample rate in Hz. Keep channels separate and record any gain changes. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Inventory recorder, site, date, effort and channel. Check clock drift against a shared event.
2. Inspect peak, RMS, DC offset and near-full-scale fraction by recording. Flag long flat runs and compare both quiet and active windows.
3. Review flagged windows against field notes before excluding them. Summarize exclusions by site and device.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `duration_s` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Full-scale samples are a clipping warning. Digital levels cannot establish sound pressure without calibration.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
