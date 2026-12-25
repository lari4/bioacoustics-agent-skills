---
name: acoustic-feature-extraction
description: "Extract interpretable spectral features from one annotated vocalization or frame. Use when measuring peak frequency, spectral centroid, spread or 85 percent rolloff of a call from its power spectrum. Not for computing the spectrum from raw samples (use spectrogram-analysis) or for embeddings from a trained model (use perch-embeddings)."
license: MIT
metadata:
  category: bioacoustics
  status: cross-taxon-example
  template: "1"
---

# Acoustic features

Extract interpretable spectral features from one annotated vocalization or frame.

## Input contract

Provide strictly increasing nonnegative frequency bins in Hz and matching linear power, using the same band for all examples. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Define the event and choose the channel and band before examining group differences.
2. Use linear power as weights. Compute the centroid, spread, dominant bin and 85 percent rolloff. Store feature units and extraction settings.
3. Compare estimates across matched SNR bins and alternative boundaries. Fit any downstream scaler on training data alone.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `centroid_hz` equal to `200`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

The strongest bin can be a harmonic. A centroid is not a fundamental frequency estimate. Silent spectra are undefined.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
