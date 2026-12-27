---
name: acoustic-units-and-calibration
description: "Convert digital full-scale levels to calibrated sound levels with explicit references, or name the missing calibration constant. Use when reporting SPL, peak level or sound exposure level, checking hydrophone or microphone sensitivity, gain and ADC range, or comparing levels in air and water. Not for clipping, DC offset or low level in uncalibrated recordings (use bioacoustic-analysis)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Acoustic units and calibration

Convert digital full-scale levels to calibrated sound levels with explicit
references, or name the missing calibration constant.

## Input contract

Supply these three keys. All are required and none may be `null`.

- `medium`: `air` or `water`. It fixes the reference of every level.
- `rms_fraction_fs`: the root mean square of the samples in one window and one
  frequency band, as a fraction of digital full scale, from 1e-12 to 1. Full
  scale is 1, the largest magnitude a sample can have.
- `peak_fraction_fs`: the largest magnitude of a sample in the same window and
  band, as a fraction of full scale, from 1e-12 to 1. It is not below the RMS.

Supply what you know of the rest. Each key is optional.

- `adc_full_scale_v`: the input voltage at which the converter reaches full
  scale, from 1e-6 to 1e6 volts.
- `full_scale_convention`: `zero-to-peak` if that voltage is measured from zero
  to the positive limit, `peak-to-peak` if it is the whole swing from the
  negative limit to the positive one.
- `gain_db`: the total gain between the transducer and the converter, in
  decibels, at most 1000 in size. Give 0 if there is none, and a negative
  number for an attenuator.
- `sensitivity`: an object with `value` and `unit`. The unit is one of
  `dB re 1 V/µPa`, `dB re 1 V/Pa` and `mV/Pa`. A value in decibels is at most
  1000 in size, and a value in `mV/Pa` is from 1e-9 to 1e9.
- `averaging_window_s`: the length of the window, from 1e-12 to 1e10 seconds.
- `band_hz`: `[low_hz, high_hz]`, the band the samples were limited to. Each
  frequency is from 0 to 1e9 hertz, and the low one is below the high one.
- `clipped_samples`: how many samples of the window you counted at full scale,
  a whole number from 0 to 1e15. It may be written `3.0`, as pandas writes a
  column that also holds nulls: the helper reads the whole number 3. `1.5`,
  `true` and `"1"` are malformed.
- `uncertainties_db`: a list of the component uncertainties in decibels, each a
  standard uncertainty from 0 to 1000: one for the sensitivity, one for the
  gain and so on. An empty list is malformed. Give `null` if you have none.
- `max_uncertainty_db`: the largest acceptable combined uncertainty in
  decibels, from 0 to 1000.

Leave a key out or give `null` if you do not know its value. The outcome is then
`undetermined`. The helper assumes no constant: not a gain of 0 dB, not a full
scale of 1 V. It has no limit of its own.

The medium, the convention and the unit are fixed words. Write each exactly
as above, in the same case and with the same single spaces: `Water`, or a unit
with a space at its end, is malformed. The helper guesses no word from
another spelling. The one exception is the `µ` of `dB re 1 V/µPa`. Unicode
has two characters for it, the micro sign U+00B5 and the Greek letter mu
U+03BC, and the helper takes either. A reason writes the unit with the micro
sign.

An unknown medium, unit or convention is malformed. So are a number outside
the range given above, an RMS above the peak, and a band with its low
frequency at or above its high one. A range that starts above 0 keeps the
logarithm of every level finite. An uncertainty has no smallest size above 0:
the helper reads 1e-300 as it is written. A number given as -0.0 is 0 and is
written as 0.0.

The command reads the file as UTF-8. A byte order mark at its start, which
programs on Windows write, is no part of the text. The rest it reads more
strictly than JSON asks. A key that one object holds twice is malformed, and
so is a number with a decimal point or an exponent that a floating-point
number does not hold, such as `1e-400`, `1e400` or `0.10000000000000001`. The
rules are under "Helper" in `docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Find each calibration constant in the documents of the recorder and the
   transducer: the datasheet, the calibration certificate and the recorder
   settings. Note where each one came from.
2. Check how the full-scale voltage is stated: zero to peak, or peak to peak.
3. Check the unit and the sign of the sensitivity. A figure for the whole
   chain, called end to end, is not a transducer sensitivity. See the Gotchas.
4. Take the RMS and the peak from the same window and the same band, and count
   the samples at full scale in that window.
5. List the component uncertainties as standard uncertainties in decibels.
   Choose `max_uncertainty_db` from the accuracy the comparison needs, before
   you look at the result.
6. Run the local check.
7. Read the reasons first. If a constant is missing, find it. Do not replace
   the missing level with an uncalibrated "dB" number.
8. Report each level with its reference, its window and its band.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. In that
invented example a hydrophone of -180 dB re 1 V/µPa feeds a 20 dB amplifier and
a converter with a full scale of 2 V peak to peak, in water. An RMS of 0.01 of
full scale over 10 s is 120 dB re 1 µPa.

The helper computes each level as

```text
V0    = adc_full_scale_v        for zero-to-peak
V0    = adc_full_scale_v / 2    for peak-to-peak
level = 20 * log10(fraction * V0 / p0) - M - gain_db
```

where M is the sensitivity in dB re 1 V/µPa and p0 is the reference pressure in
micropascals: 1 in water and 20 in air. A sensitivity in dB re 1 V/Pa is
lowered by 120 dB first, and one in mV/Pa is turned into decibels. The output
holds:

- `spl_rms_db`: the sound pressure level of the RMS, with
  `spl_rms_reference`: `dB re 1 µPa` in water, `dB re 20 µPa` in air.
- `spl_zero_to_peak_db`: the level of the peak, with
  `spl_zero_to_peak_reference`, the same reference.
- `sel_db`: the sound exposure level over the window, which is the RMS level
  plus `10 * log10(averaging_window_s)`, with `sel_reference`: `dB re 1 µPa² s`
  in water, `dB re (20 µPa)² s` in air.
- `averaging_window_s` and `band_hz`: the window and the band as given. The
  levels hold for these and for no other.
- `combined_uncertainty_db`: the square root of the sum of the squared
  `uncertainties_db`. This is the quantity compared with
  `max_uncertainty_db`.

The levels and the combined uncertainty are rounded to six decimals. Each
level is worked out from the numbers as they are written, so 0.01 is one
hundredth: the ratio inside the logarithm is an exact fraction, its logarithm
is taken to 100 digits, and the level is rounded once, a tie to the even
digit. The combined uncertainty is rounded from its exact value, and a tie
goes up. A number that could not be computed is `null`. The three references
are always written out.

The comparison with `max_uncertainty_db` is exact, and it is not made on the
rounded number. The helper reads each component and the limit as the decimal
number that was written and compares the sum of the squares with the square
of the limit, in fractions. Components of 0.21 and 0.28 dB then combine to
0.35 dB and do not exceed a limit written as 0.35. The command reads every
number that it does not refuse as it is written. A float that never was text
is taken for the shortest decimal that gives it. The outcomes are:

- `finding`: a sensitivity in decibels is above zero, which is implausible for
  its unit; `clipped_samples` is above zero; or the combined uncertainty
  exceeds `max_uncertainty_db`. With an implausible sign no level is returned.
  A sensitivity of exactly 0 dB passes the sign check, and a value in `mV/Pa`
  is not checked for its size at all.
- `undetermined`: the full-scale voltage, its convention, the gain, the
  sensitivity, the window or the band is not available, and then no level is
  returned; `clipped_samples` is not available; or the uncertainties or their
  limit are not declared. Each reason names the key.
- `pass`: every constant is present, the sign is plausible, no sample is
  clipped, and the combined uncertainty is at or below its declared limit.

A reason gives the combined uncertainty and the limit with six decimals. A
combined uncertainty that exceeds its limit by less than that prints the same
number twice, and it is still a finding.

## Interpretation and handoff

A `pass` shows that the levels follow from the declared constants and that
their stated uncertainty is within the limit. It does not show that the
constants are right: the helper cannot see the datasheet or the samples.

A `finding` for the sign means the sensitivity is probably entered with the
wrong sign or in the wrong unit. A `finding` for clipping means the levels are
returned but describe a distorted signal. A `finding` for the uncertainty means
the levels are too uncertain for the comparison you declared.

Write a level as, for example, "120 dB re 1 µPa, RMS over 10 s, 100 Hz to
10 kHz", never as "120 dB". Give the combined uncertainty as a standard
uncertainty next to it.

Return the constants and where each came from, the window and the band, the
component uncertainties, the limit and why you chose it, and the whole output.
An `undetermined` outcome is a result too: a recording without a known
sensitivity supports relative comparisons within itself, not a sound pressure
level.

## Related skills

- `bioacoustic-analysis`: when the question is whether a recording is usable at
  all, from clipping, DC offset or low level, without any calibration.
- `acoustic-noise-control`: when the question is how far a call rises above the
  background, which needs matched windows and not an absolute level.

## Gotchas

- Six rows of `references/sources.md` are marked `no`. The sign check is this
  helper's own screen, taken from examples and not from a rule in a source.
  Clause 3.2 of ISO 18405:2017, which defines the three levels, was still not
  opened on 2026-12-27. Equations 4 and 22 to 25 of Appendix S1 of Merchant
  et al. (2015) were read that day and agree with this helper for a fraction
  of full scale: equation 4 adds a bit-depth term only for integer samples,
  which this helper does not take, and equation 23 is the zero-to-peak level
  that it computes from the peak fraction. Equation 22 is the peak-to-peak
  level, which it does not compute. The line numbered 18 was not recovered.
  The level formulas rest on the parts of the standard that are open, on the
  ASA/ANSI terminology database and on published code. The range of each
  number, the two spellings of `µ`, the way a level is rounded and what the
  command refuses when it reads the file are this helper's own rules.
- The ranges are wide so that no real value is refused, and they do not show
  that a value is plausible. A full scale of 1e6 V and a sensitivity of
  -1000 dB are accepted.
- Air and water have different references. The same pressure reads 26 dB higher
  re 1 µPa than re 20 µPa. Never compare a level in air with a level in water
  without both references written out.
- A level without its window and band cannot be compared with another. The RMS
  level of a short call falls as the window grows past the call, and the
  exposure level of steady noise rises with the window.
- Sensitivity and gain depend on frequency. The helper applies one value to the
  whole band. Use the value for the band you measured, and narrow the band if
  the response is not flat across it.
- Some recorders publish one end-to-end figure in place of the three constants,
  and its sign depends on which way the ratio is written: -175.2 dB re FS/µPa
  and 175.2 dB re µPa/FS are the same calibration. Do not enter such a figure as
  `sensitivity`. This helper does not take one.
- A peak-to-peak full scale entered as zero to peak makes every level 6 dB too
  high. Find out which of the two the datasheet means before you enter it.
- `uncertainties_db` must hold standard uncertainties of components that do not
  vary together. Divide an expanded uncertainty from a certificate by its
  coverage factor first.
- `clipped_samples` is your count. A `peak_fraction_fs` of 1 with a count of 0
  is accepted as given.
- The sign check does not prove a positive sensitivity wrong. It means more
  than one volt per pascal or per micropascal, which no example in the sources
  shows. Confirm against the certificate.
- The sign check reads the sign of a decibel value and nothing else, so its
  result depends on the unit. A value in `mV/Pa` is never flagged: 2000 mV/Pa
  passes, although the same sensitivity written as 6.02 dB re 1 V/Pa is a
  finding. And -100 dB re 1 V/µPa passes, although it is 20 dB re 1 V/Pa.
- Only the zero-to-peak level is computed. A peak-to-peak level needs both the
  highest and the lowest sample, which one peak fraction does not give.
