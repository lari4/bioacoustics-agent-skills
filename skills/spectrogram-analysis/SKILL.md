---
name: spectrogram-analysis
description: "Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt. Use when computing a spectrogram from raw samples, choosing a window length for short pulses or tonal calls, or checking a call for harmonics or aliasing. Not for centroid, peak frequency or rolloff from a spectrum you already have (use acoustic-feature-extraction)."
license: MIT
metadata:
  category: bioacoustics
  status: sources-pending
  template: "2"
---

# Spectral structure

Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt.

## Input contract

Supply `samples`, one mono excerpt, and `rate`, the sample rate in hertz.
Each sample is a number from -1e10 to 1e10, so a normalized excerpt and a
16-bit, 24-bit or 32-bit integer excerpt all fit. `samples` has from 1 to
1000000 values. `rate` is a number from 1e-12 to 1e9.

`window` is the frame length in samples, a whole number from 4 to 1024, and
no longer than `samples`. `hop` is the frame shift in samples, a whole number
from 1 to `window`. A whole number may be written as `4` or `4.0`. The product
`len(samples) * window * window` must be at most `4000000 * hop`: that is the
work of one squared magnitude per bin of every frame. The helper is a direct
DFT for short excerpts. For a longer file, use an FFT implementation, or cut
out the excerpt that holds the call.

A number outside its range, an empty list, or a value that is not a number is
malformed.

The helper judges two quantities only against limits you declare. Leave a
limit out or give `null` and that check is `undetermined`.

- `max_bin_hz`: the largest acceptable bin spacing, in hertz. A number from 0 to 1e9.
- `max_hop_s`: the largest acceptable hop, in seconds. A number from 0 to 1e10.

The helper has no limit of its own. Follow `examples/input.json`. That example
declares neither limit.

Frame zero starts at time zero. A tail shorter than `window` is not a frame.

The command reads the file as UTF-8. A byte order mark at its start is no part
of the text. A key that one object holds twice is malformed, and so is a number
with a decimal point or an exponent that a floating-point number does not hold,
such as `1e-400`, `1e400` or `0.10000000000000001`.

## Procedure

1. Check the target band against Nyquist. Choose the window from the shortest
   feature and from the frequency separation the question needs, and set
   `max_bin_hz` and `max_hop_s` before you look at the spectrogram.
2. Run the local check. Read `bin_hz` and `hop_s` before the power.
3. Repeat with a second window length. Inspect harmonics, aliasing and
   background bands before tracing a contour.

The definitions and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `undetermined`.
In that invented example there are 8 samples at 8000 Hz, the window is 4 and
the hop is 2, so the frames start at samples 0, 2 and 4: three frames. The
bin spacing is 8000/4 = 2000 Hz and the hop is 2/8000 = 0.00025 s.

Each frame is four samples of the excerpt `[0, 1, 0, -1]` or of
`[0, -1, 0, 1]`. The mean of either is 0. The Hann window is 0 at both ends,
so one sample remains. In exact arithmetic its weight is
`0.5 * (1 - cos(2π/3)) = 0.75`, and the squared magnitude of a one-sample
DFT is the square of that weight, 0.5625, in every kept bin. `math.cos` is
not exactly `-1/2`, so the reported power is the square of the float weight.

The output holds:

- `frames`: the number of frames, a whole number from 1.
- `bin_hz`: the spacing of the DFT bins, `rate / window`, in hertz. Positive.
- `hop_s`: the time from the start of one frame to the start of the next,
  `hop / rate`, in seconds. Positive.
- `power`: one row for each frame and, in each row, one number for each bin.
  `power[m][k]` is the squared magnitude of bin k in frame m, both counted
  from 0. Frame m starts at `m * hop_s` seconds and lasts `window / rate`
  seconds. Bin k lies at `k * bin_hz` hertz, and k runs from 0 to the whole
  part of `window / 2`. The unit is the square of the unit of the samples.
  Zero or positive.

`rate`, each limit, `bin_hz` and `hop_s` are exact fractions of the decimals
that were written. `window` and `hop` are whole numbers. The sums in a bin
use `math.fsum`. The outcomes are:

- `finding`: a declared limit is missed. The spectrogram is still returned.
- `undetermined`: the input is well formed, and at least one limit is not
  declared, and no declared limit is missed.
- `pass`: both limits are declared and neither is missed.

A value equal to its limit does not exceed it. A reason prints `bin_hz` and
`hop_s` with nine decimals.

## Interpretation and handoff

A `pass` means the bin spacing and the hop are within the limits you
declared. It does not mean the call is free of harmonics or aliasing. The
power is the squared magnitude of the DFT of the mean-removed, Hann-windowed
frame. It is not divided by the window length, so it is not a periodogram.
Bins above `window / 2` are not returned.

An `undetermined` outcome is a result. Do not treat it as a pass. Choose the
limits and run the check again.

Return the excerpt, the rate, the window, the hop, the limits and why you
chose them, and the whole output. Keep identifiable recordings and sensitive
locations private.

## Related skills

- `acoustic-feature-extraction`: when the spectrum is already computed and
  the question is the centroid, the peak frequency or the rolloff.
- `bioacoustic-analysis`: when the question is clipping, DC offset or a low
  level in the excerpt, before a spectrogram is worth computing.

## Gotchas

- Rows in `references/sources.md` are marked `no`. Removing the mean of each
  frame, keeping only bins `0` through `window / 2`, dropping a short tail,
  the numeric ranges, the work bound, and what the command refuses when it
  reads the file were not read as rules in a source.
- The squared magnitude is not divided by the window length. A periodogram
  of the same frame is this power divided by `window`.
- The Hann window used here is zero at both ends. A periodic Hann window,
  with the cosine over `window` rather than `window - 1`, is a different
  sequence.
- One channel per call. A stereo excerpt averaged into one list mixes the
  two spectra.
- `bin_hz` is the spacing of the DFT bins, which is the rate divided by the
  window. It is not the width of the Hann main lobe.
