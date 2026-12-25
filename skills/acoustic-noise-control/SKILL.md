---
name: acoustic-noise-control
description: "Estimate excess signal power using matched background windows and flag noise-limited measurements. Use when estimating the signal-to-noise ratio of a call, subtracting background power, or deciding whether a call is too faint against wind, rain or ship noise to measure. Not for clipping, DC offset or other recording faults (use bioacoustic-analysis)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "1"
---

# Background noise

Estimate excess signal power using matched background windows and flag noise-limited measurements.

## Input contract

Supply total event-window power and matched background power in linear units for equal bandwidth and gain. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Select nearby call-free windows of comparable duration. Exclude interference from other callers and log wind or rain.
2. Assume additive uncorrelated signal and noise. Subtract mean background power before converting the ratio to decibels.
3. Repeat with alternate background windows and report unresolved cases per group. Archive the unfiltered measurements.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `snr_db` equal to `10`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

If total power does not exceed background, report unresolved SNR. Changing gain or correlated noise invalidates subtraction.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
