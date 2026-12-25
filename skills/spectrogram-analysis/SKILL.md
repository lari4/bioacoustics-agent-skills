---
name: spectrogram-analysis
description: "Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt. Use when computing a spectrogram from raw samples, choosing window length and hop for short pulses or tonal calls, or checking a call for harmonics or aliasing. Not for centroid, peak frequency or rolloff from a spectrum you already have (use acoustic-feature-extraction)."
license: MIT
metadata:
  category: bioacoustics
  status: checked
  template: "1"
---

# Spectral structure

Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt.

## Input contract

Use one mono excerpt, rate in Hz, window length and hop in samples. Use short excerpts for this reference DFT. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Check the target band against Nyquist. Choose window duration by the shortest feature and frequency separation of interest.
2. Remove frame means, apply the Hann taper and compare ridges using common display limits. Record bin spacing and time origin.
3. Repeat with a second window length. Inspect harmonics, aliasing and background bands before tracing a contour.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `frames` equal to `3`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Output is unnormalized squared DFT magnitude. DC removal, taper and discarded partial frames affect energy. Use an FFT implementation for long files.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
