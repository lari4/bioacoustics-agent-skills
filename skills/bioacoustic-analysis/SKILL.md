---
name: bioacoustic-analysis
description: "Audit recording quality before comparing animal calls or selecting field recordings. Use when checking field recordings for clipping, DC offset or low level, asking whether a recording is usable, or deciding which files to exclude. Not for measuring how far a call rises above background noise (use acoustic-noise-control) or for SPL and other calibrated levels (use acoustic-units-and-calibration)."
license: MIT
metadata:
  category: bioacoustics
  status: sources-pending
  template: "2"
---

# Recording quality

Audit recording quality before comparing animal calls or selecting field recordings.

## Input contract

Supply `samples`, the normalized mono samples of one recording, and `rate`, the
sample rate in hertz. Each sample is a number from -1 to 1, and one that is not
0 is at least 1e-100 in size: `rms` is the root of a mean of squares, and the
square of a smaller number would lose its digits. Every 32-bit float sample is
0 or larger than that. `rate` is a number from 1e-12 to 1e9. `samples` has at
least one value and no largest count. The time and the memory grow in proportion
to the count: a minute at 48000 Hz, 2.9 million samples, took 17 s and 0.6 GB
on a laptop. Split a recording that is too long for that into consecutive
blocks of equal length and run each one against the same limits. The numbers
then describe a block and not the file.

A number outside its range, an empty list, or a value that is not a number is
malformed. Keep channels in separate calls, and record any gain change with
the file.

The helper judges four quantities only against limits you declare. Each limit
is optional. Leave it out or give `null` and that check is `undetermined`. A
limit that is present must be a number from 0 to 1. A negative limit, or one
above 1, is malformed.

- `max_peak`: the largest acceptable absolute sample.
- `max_abs_dc`: the largest acceptable absolute mean.
- `min_rms`: the smallest acceptable root-mean-square level.
- `max_near_clip_fraction`: the largest acceptable share of samples whose
  absolute value is at least 0.999.

The helper has no limit of its own. Follow `examples/input.json`. That example
declares none of the four limits.

The command reads the file as UTF-8. A byte order mark at its start is no part
of the text. A key that one object holds twice is malformed, and so is a number
with a decimal point or an exponent that a floating-point number does not hold,
such as `1e-400`, `1e400` or `0.10000000000000001`.

## Procedure

1. Inventory the recorder, site, date, effort and channel. Check the clock
   against a shared event before comparing files.
2. Run the local check on each file, with limits chosen before you look at
   the numbers.
3. Look at the waveform for long flat runs, and compare quiet and active
   windows. The helper does neither. A recording clipped below 0.999, such as
   by an analog stage that limits at 0.8, has a `near_clip_fraction` of 0 and
   can end in `pass`, and its flat tops show the clipping.
4. Review every `finding` and every flat run against the field notes before
   excluding a file. Summarize exclusions by site and device.

The definitions and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `undetermined`.
In that invented example the samples are 0, 0.5, -0.5 and 1 at 4 Hz, so the
duration is 4/4 = 1 s, the peak is 1, the mean is 0.25, the mean square is
0.375 and one sample of the four has absolute value at least 0.999.

Each sample and each limit is read as the decimal that was written. The sums
are exact fractions of those decimals. The output holds:

- `duration_s`: the number of samples divided by `rate`, in seconds. Positive.
- `peak`: the largest absolute sample. Positive means the same as negative
  here, because the sign is removed.
- `dc`: the mean of the samples, in the same full-scale units. Positive means
  the waveform sits above zero.
- `rms`: the square root of the mean of the squared samples, including the
  mean. It is not a level with the mean removed.
- `near_clip_fraction`: the share of samples whose absolute value is at least
  0.999. It is from 0 to 1.

`rms` is the square root, taken in floating point, of the float nearest to
that exact mean square. The mean square is at most 1, so this root is at most
1. Its last digit can be off by one from the true square root. In the worked
example the mean square is 3/8, which a float holds exactly, so that root is
the correctly rounded square root of 3/8. The other four numbers are the
floats nearest to the exact fractions. A comparison does not use those
floats. `peak`, `dc` and `near_clip_fraction` are compared as exact fractions,
so a value equal to its limit does not exceed it. `min_rms` is compared by
squares: the mean square is below the limit only when it is below the square
of the limit. A reason prints each number with six decimals, so a value that
exceeds its limit by less than that can show the same digits twice and still
be a finding.

The outcomes are:

- `finding`: a declared limit is missed. The numbers are still returned.
- `undetermined`: the samples are well formed, and at least one limit is not
  declared, and no declared limit is missed.
- `pass`: all four limits are declared and none is missed.

## Interpretation and handoff

A `pass` means the four declared limits all hold. It does not mean the
recording is fit for an analysis you did not limit. Full-scale samples are
allowed: a peak of 1 is a finding only when `max_peak` is below 1. Digital
full-scale units are not sound pressure.

An `undetermined` outcome is a result. Do not drop the file, and do not treat
it as a pass. Choose the limits and run the check again.

Return the file, the gain, the channel, the limits and why you chose them,
and the whole output. Keep identifiable recordings and sensitive locations
private.

## Related skills

- `acoustic-noise-control`: when the question is how far a call rises above
  the background.
- `acoustic-units-and-calibration`: when the levels must be sound pressure
  rather than full-scale digital values.

## Gotchas

- Rows in `references/sources.md` are marked `no`. The near-clip level 0.999,
  the numeric ranges, and what the command refuses when it reads the file are
  not taken from a measurement source.
- The root mean square here keeps the mean. A root mean square with the mean
  removed is smaller whenever the mean is not zero.
- A sample of 1 or -1 is inside the range. It is not, by itself, a finding.
- One channel per call. A stereo file averaged into one list hides a clipped
  channel.
- The duration is the sample count divided by the rate, which is the length of
  the sampled block, not the time from the first sample to the last.
