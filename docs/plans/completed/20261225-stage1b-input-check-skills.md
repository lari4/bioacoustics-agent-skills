# Stage 1b: Ten Input-Check Skills

## Overview

Add ten skills that check the inputs the existing 27 skills take on trust.

The README whale example begins "After synchronizing, deduplicating and
assigning callers", yet no existing skill synchronizes recorders, assigns a
source, checks annotations, calibrates levels or tests a detector. Every
sequence, timing and information-theory result downstream inherits those
unchecked steps. This plan closes that gap for the first users of the library:
sperm whale and bird communication studies.

| Skill | What it checks before analysis |
| --- | --- |
| `recorder-clock-alignment` | offset and drift between recorder clocks |
| `tdoa-localization` | source position from arrival-time differences, and whether those differences are physically possible |
| `acoustic-units-and-calibration` | conversion of samples to calibrated levels with the right reference |
| `annotation-format-conversion` | conversion of Raven, Audacity and BirdNET tables to one event format without losing the time base |
| `inter-annotator-agreement` | reliability of labels before they become ground truth |
| `detector-performance-evaluation` | event-level precision and recall of a detector against reference annotations |
| `score-threshold-calibration` | conversion of classifier scores to a probability and a per-species threshold |
| `model-input-contract-check` | sample rate, window, channels, embedding size and label scheme against the chosen model version, with its licences echoed |
| `pretraining-contamination-audit` | evaluation recordings a pretrained model may already have seen |
| `creative-commons-license-propagation` | what a derived dataset may do given per-recording licences |

Delivered as one pull request from branch `stage1b-input-check-skills`, started
from `main` after stage 1a (`docs/plans/completed/20261225-stage1a-repo-foundation.md`
once merged) is in. This plan uses the version 2 template, the linters, the
catalog generator and the helper contract that stage 1a adds.

## Context (from discovery)

- **Files involved**: ten new directories under `skills/`, `tests/cases.json`,
  new `tests/test_input_checks.py` and, since the review, one test module for
  each new skill, `tools/catalog.py` (one new category),
  `docs/skill-contract.md`, generated `skills/catalog.json` and `README.md`,
  frontmatter pointers in seven existing skills.
- **Depends on stage 1a**: `docs/skill-contract.md`, `tools/checks.py`
  (`check_offline`, `check_sections_and_references`, `check_sources`,
  `check_outcome`, and `check_template_rules`, which the example test calls to
  run the last three),
  `tools/catalog.py`, Python 3.11 as the minimum.
- **Helper pattern**: `scripts/analyze.py` exposes `analyze(d)`, reads one
  prepared JSON file from the command line, prints JSON and uses only
  allowlisted standard-library modules. Existing helpers are 46 to 83 lines, of
  which about 45 are shared boilerplate.
- **What the existing example test demands of every skill**: the helper exits 0
  on `examples/input.json`; its whole output equals `examples/output.json`
  (integers exactly, floats to nine places); calling `analyze` with an empty
  dict raises; `LICENSE` equals the repository licence.
- **Origin of the list**: the first group of the first wave in the research
  report on new skills, with corrections from the source re-check (both local,
  untracked, not part of this repository). Facts from the re-check that change
  a skill are restated in that skill's block.

## Development Approach

- **Testing approach**: TDD. For every skill: sources first, then example and
  tests with independently derived expectations, then the helper.
- **Formulas only with a source.** Before writing a formula or a threshold,
  open its primary source and record it in `references/sources.md`. Do not
  write any formula from memory. If a source cannot be opened or does not state
  what the helper needs, the row is marked `no`, the skill ships with
  `status: sources-pending`, and the gap is named under Gotchas. **Every
  formula, minimum and licence rule written in this plan is a working statement
  to verify, not a verified fact.** Where the source says otherwise, the source
  wins and this plan is updated.
- **Independent expectations.** Expected numbers in `examples/output.json` and
  in tests come from one of three routes, named in a comment next to the number:
  1. derivation by hand;
  2. a published worked example;
  3. an independent exact calculation inside the test (for instance with
     `fractions`), or a property that the result must satisfy.
  Never obtain an expected number by running the helper.
- **Keep the output small.** The example test compares every key, so every
  field in `examples/output.json` needs its own independent expectation. Do not
  add an output field that cannot be checked by one of the three routes.
- **Helper size.** Aim for 150 lines or fewer. If a helper grows past that, cut
  scope and record the cut under Post-Completion rather than grow the helper.
- **No forward references.** A skill's Related skills section and description
  may name only skills that already exist when its task is completed. The task
  that adds the later skill also adds the pointer back from the earlier one.
- Complete each task fully before moving to the next.
- **CRITICAL: every task MUST include new/updated tests**, covering success and
  error scenarios.
- **CRITICAL: all tests must pass before starting the next task.**
- **CRITICAL: update this plan file when scope changes during implementation.**
- Run `python3 -m unittest discover -s tests -v` after each change, and
  `python3 tools/catalog.py` after adding or changing any `SKILL.md`. The
  generator rewrites `README.md` and `skills/catalog.json`; commit both with the
  task, because the suite fails while they are stale.
- Skills stay self-contained: no imports from `tools/` or from another skill.
  Small validation helpers are duplicated on purpose.
- Use invented fixtures only. No recordings, weights, private locations or
  third-party data. Take ideas from the cited collections, never their text.
- Write everything in English.

## Testing Strategy

- **Per skill, six kinds of test** in `tests/test_input_checks.py` (moved to
  `tests/test_<skill>.py` after the review, see Task 1):
  1. the worked example reproduces independently derived numbers;
  2. a case that yields `pass`;
  3. a case that yields `finding`;
  4. a case that yields `undetermined`, including a skipped check and, where the
     helper takes one, an undeclared limit, both absent and `null`;
  5. precedence, where one input can trigger both a finding and an undetermined
     check: the outcome is `finding` and `reasons` lists both;
  6. malformed input raises `ValueError` or `KeyError` and nothing else.
- **Generic tests from stage 1a apply automatically** once the skill is in
  `tests/cases.json`: example output equals `examples/output.json`, licence
  file matches, template 2 lint, sources lint, outcome lint, offline import
  lint, catalog freshness.
- **No e2e tests**: the project has no UI.

## Progress Tracking

- Mark completed items with `[x]` immediately when done.
- Add newly discovered tasks with the ➕ prefix.
- Document issues and blockers with the ⚠️ prefix.
- Update the plan if implementation deviates from the original scope.

## Solution Overview

Each skill follows the version 2 template and helper contract in
`docs/skill-contract.md` (directory layout, six body sections, sources table,
three outcomes with precedence, required and optional keys, exact-comparison
rules).

Design decisions:

- **One new category**, `data-readiness`, titled "Data readiness" in the README.
  All ten skills go there. They share one property: they run before analysis
  and can stop it.
- **Every skill block below states its `pass` condition.** A skill never
  reaches `pass` because a check was skipped.
- **One shared event format** for the three skills that exchange events
  (conversion, agreement, detector evaluation), defined once in
  `docs/skill-contract.md`.
- **Each helper is scoped to a first version.** Items the research report
  listed but this plan leaves out are named under Post-Completion with the
  reason.
- **Order**: the simplest numerical skill goes first and serves as the pilot for
  the template; anything awkward found there is fixed in
  `docs/skill-contract.md` before the other nine are written. After that the
  order follows dependencies, so each skill can name its neighbours.

## Technical Details

### Shared output shape

```json
{
  "outcome": "finding",
  "reasons": ["worst residual 0.012000000 s exceeds max_residual_s 0.005000000"],
  "...": "skill-specific numbers with units in the key names"
}
```

Keys carry units as suffixes (`_s`, `_hz`, `_db`, `_ppm`, `_m`), as the existing
helpers do.

### Shared event format

An event is an object with these keys; a value that the source does not supply
is `null`:

`recording`, `start_s`, `end_s`, `low_hz`, `high_hz`, `label`, `channel`,
`score`, `source_row`.

`start_s` and `end_s` are relative to the start of `recording`. A converter
writes all nine keys. A helper that reads events requires `recording`, `start_s`,
`end_s` and `label`, and treats the other keys as optional unless its scope block
says otherwise.

### Required and optional keys

The rule is in `docs/skill-contract.md` and is the same for every helper:

- a key marked "optional" below may be `null`, and leaving it out means the same
  as `null`. An optional limit that is absent or `null` is "not declared" and
  leads to `undetermined`;
- every other key is required, and leaving it out is malformed;
- a required key may be `null` only where the scope block says so. Any other
  `null` is malformed;
- an empty list never leads to a `pass` that checked nothing. The scope block says
  whether it is malformed or `undetermined`.

### First-version scope of each helper

**`recorder-clock-alignment`**
- Input: `pairs`, a list of `[t_reference_s, t_other_s]` for the same sync
  events as timed by each clock. The times must come from an electronic or GPS
  sync, or be corrected for acoustic travel time before use. Optional
  `max_residual_s`. Each time, and the limit, is 0 or from 1e-12 s to 1e10 s
  in size, and another number is malformed.
- Computes: least-squares line `t_other = a + rate * t_reference`;
  `offset_at_first_event_s` (fitted `t_other` minus `t_reference` at the first
  reference time, so absolute timestamps give a meaningful number);
  `drift_ppm` as `(rate - 1) * 1e6`, rounded to six decimals from the exact
  value, a tie to the even digit; `span_s` covered by the sync events; the residual standard deviation `residual_sd_s`, with the
  divisor n - 2 that the cited source states (NIST/SEMATECH e-Handbook, section
  4.4.3.1; this replaces the "RMS residual" the plan first named, because the
  source defines and names the quantity with that divisor); worst absolute
  residual. A number that cannot be computed is `null`.
- Changed after the third external review. (1) The output holds
  `residuals_s`, the residual of each pair in the order of `pairs`, `null`
  with fewer than three pairs: step 5 of the procedure in `SKILL.md` asks
  for the signs and the sequence of the residuals, and the helper returned
  only their standard deviation and the largest one. (2) The root in
  `residual_sd_s` was taken of the variance as a float, so times of 1e-200 s
  gave a standard deviation of 0 where it is 8.2e-201, and times of 1e200 s
  were refused as too far apart although the standard deviation is a float.
  The root was then taken of the variance times a power of 4 that brought it
  near 1, and scaled back exactly. The fourth external review replaced that
  arithmetic by a stated range, in the next item.
- Changed after the fourth external review. (1) A time, and the limit, has a
  stated range: 0, or from 1e-12 s to 1e10 s in size, which holds epoch
  seconds until the year 2286. A number outside it is malformed input, with
  the range in the message. Every time is then a whole multiple of 1e-28 s,
  and a comment in the helper shows that up to 1e14 pairs no number of the
  output is beyond a float and the variance of the residuals is 0 or a float
  in the normal range. The scaling by a power of 4 and the check for a
  number too large to report served only inputs outside the range and are
  removed: times of 1e-200 s and of 1e200 s are now malformed. No output
  changed for an input inside the range (compared on 14473 saved inputs and
  against an independent fit). (2) `SKILL.md` says how far a time converted
  with the reported numbers can be off: the drift is rounded to six
  decimals, so up to 5e-13 s for each second since the first sync event,
  divided by the rate. The pairs of the review, a drift of 0.0000004 ppm
  over 2000000 s reported as 0, are off by 0.8 microseconds, inside that
  bound of 1 microsecond. (3) A reason prints nine decimals, so a residual
  above its limit by less prints the same number twice, which `SKILL.md`
  now says. (4) `references/sources.md` has four more rows. Two are marked
  `no`, the range and the bound on the conversion, which no source states,
  so the skill is `sources-pending` and no longer `checked`.
- Changed after the fifth external review. (1) The command reads its file
  with `load`, which refuses a key that one object holds twice and a number
  with a decimal point or an exponent that a float does not hold. A limit
  written as `-1e-400` was read as a zero before the check that a limit is
  not negative, and three pairs on one line gave `pass`; it is now
  malformed input, like `1e400` and `20004.000000000000001` at any time
  or at the limit. `analyze` is unchanged: no saved output changed (13058
  inputs). (2) The bound on a converted time is removed from `SKILL.md`
  with its row in `references/sources.md` and its test. It counted the
  rounding of the drift and not that of the offset: for pairs of a clock
  near 0 s with one at 1700000000 s the offset 1699999999.9999999 s is
  reported as the float 1700000000.0, and a time converted with it is off
  by 0.0000001 s, outside the bound. `SKILL.md` now says that both numbers
  are rounded, states no bound, and tells the reader to fit the line again
  from the pairs in exact arithmetic where the difference could matter. A
  test shows the 0.0000001 s by hand and the exact conversion. (3) The row
  on what the command refuses is marked `no`, so two rows are, as before.
- Each time and the limit are read as the decimal fraction that was written:
  the shortest decimal that gives the same float, which is the number as
  written when it has 15 significant digits or fewer. The first version took
  the binary value of each float, so that a worst residual of 0.2 s exceeded
  a limit written as 0.2. Changed after the review, with a row in
  `references/sources.md`.
- `finding`: worst residual exceeds `max_residual_s`; or `drift_ppm`, as
  reported, is -1000000 or below, which is a fitted rate of zero or less. The
  first version passed three pairs with the same reading of the other clock
  (rate 0, residuals 0), and the conversion in `SKILL.md` then divided by
  zero. Added after the external review: a clock counts oscillations, so its
  time rises with the reference time, and the conversion divides by the rate
  (two rows in `references/sources.md`). The drift is judged at the six
  decimals reported, so that the rate a caller computes from the output is
  above zero whenever the outcome is not a finding. This finding needs no
  limit and no third pair, so a finding and an undetermined check can now
  occur together.
- `undetermined`: one or two pairs (two points leave no residual); zero time
  span; `max_residual_s` not declared. An empty list is malformed.
- `pass`: three or more pairs, a positive span, a drift above -1000000 ppm
  and the worst residual within `max_residual_s`.
- Changed after the code review of phase 4, the last of this run. The command
  reads a file that starts with a byte order mark, which Windows tools write,
  as the file without it (RFC 8259, section 8.1, lets a reader do so). Before,
  such a file was `Input error`. `analyze` is unchanged, and no saved output
  changed.

**`tdoa-localization`**
- Input: `sensors` (name to coordinates in metres, all 2-D or all 3-D),
  `arrivals_s` (name to arrival time of the same call; it names every sensor and
  no other), `sound_speed_m_s`, `sound_speed_uncertainty_m_s`,
  `timing_uncertainty_s`, optional `max_residual_s` and `max_position_shift_m`.
  An empty `sensors` is malformed, and so are more than 100 sensors and a
  number outside its range (the ranges are in the item on the fourth
  external review below). The reference is the sensor with the earliest
  arrival, not the first one listed.
- Verified: with unknown emission time, the linear solution needs four sensors
  in 2-D and five in 3-D. The equation, the minimum and the pair bound were
  read in Inamdar (2025, arXiv:2501.01076v2) and in the OpenSoundscape source.
  The two papers task 3 names could not be read (Wahlberg et al. 2001 only as
  an abstract; Spiesberger & Fristrup 1990 not at all), so the skill ships as
  `sources-pending`: the slack, the position shift and the pivot tolerance are
  the helper's own and have no source.
- Every number is read as the decimal fraction that was written: the shortest
  decimal that gives the same float, which is the number as written when it
  has 15 significant digits or fewer. The first version took the binary value
  of each float, so that with both uncertainties at 0 a source in line with
  two sensors was reported as an impossible pair whenever its arrival times
  were not exact in binary (0.6 and 0.8 s for sensors 300 m apart at 1500
  m/s). Changed after the review, with a row in `references/sources.md`.
- A residual and the shift are compared with their limits in exact fractions,
  without a root being taken: both sides are squared. The first version
  compared floats, so that a worst residual of exactly 0.00012 s, computed as
  0.0001200000000000002 s, exceeded a limit written as 0.00012. The residuals
  in the output are rounded to twelve decimals and the shift to nine. Changed
  after the external review, with two rows marked `no` in
  `references/sources.md`: the comparison is derived for this helper and the
  decimals are its choice.
- The numbers that are reported are rounded from fractions in which each root
  is right to 40 decimals of a metre (`math.isqrt`; 50 significant digits
  until the fourth external review), a tie to the even digit,
  in the output and in a reason alike. The version before took each residual
  as a difference of two float distances: with a source 3.3e11 m away the
  reason read "worst residual 0.002000000 s exceeds max_residual_s
  0.002000001" for a residual of 0.002000004 s. A value that exceeds its
  limit is now shown at the limit or above. Changed after the second external
  review, in the row on the decimals of `references/sources.md`.
- Computes, in exact fractions:
  - pair feasibility with slack: an arrival-time difference is impossible when
    it exceeds separation divided by (sound speed minus its uncertainty), plus
    twice the timing uncertainty, which is read as the largest error of one
    arrival;
  - a linear least-squares position;
  - arrival-time residuals in seconds: observed difference to the reference
    sensor minus the difference implied by the solved position;
  - the largest position shift when sound speed, then each arrival time, is
    moved up and down by its stated uncertainty, one input at a time.
- `finding`: an impossible pair, named in the reasons, in which case no
  position is returned; worst residual above `max_residual_s`; largest shift
  above `max_position_shift_m`, also when other variants of the shift have
  no position.
- `undetermined`: too few sensors for the requested dimension; an
  ill-conditioned system, detected by a pivot of the normal equations at or
  below 1e-12 of the diagonal entry it started from (this covers collinear and
  coplanar layouts and a source on a symmetry axis of the array; the texts
  said "below" until the third external review, while the helper compared
  with "at or below", which a column of zeros needs: its pivot and its
  diagonal entry are both zero); a system that
  is ill-conditioned in one or more variants with an input moved by its
  uncertainty, so that the largest shift is not known, although the shift of
  the other variants is reported; a limit not declared.
- `pass`: all pairs feasible, a well-conditioned solution of the system as
  given and of every variant, residual and shift within the declared limits.
- Changed after the fourth external review. (1) Every number has a stated
  range, checked before any rule reads it, with the range in the message: a
  coordinate and `max_position_shift_m` are 0 or from 1e-6 m to 1e8 m in
  size, an arrival time, `timing_uncertainty_s` and `max_residual_s` are 0 or
  from 1e-12 s to 1e10 s in size, the sound speed is from 1 to 100000 m/s and
  its uncertainty 0 or from 1e-6 m/s to below the speed. A comment in the
  helper shows that inside these ranges a solved coordinate is below about
  1e78 m, so nothing is beyond a float; the wrapper that caught
  `OverflowError` and the message "too large to report" are removed.
  Coordinates of 2e53 m, for which the review found a residual of 0.002 s in
  place of 0.001707 s, are malformed. (2) A root is right to 40 decimals
  whatever its size, where it was right to 50 significant digits, so a
  difference of two long distances keeps its decimals. (3) A variant of the
  shift whose system is ill-conditioned no longer hides the shift of the
  others: `largest_position_shift_m` is the largest of the variants that
  have a position, a reason gives the number of those that have none, and a
  shift above its limit is a finding. The rectangle of the review, with a
  shift of 1/6 m in one variant and no position in four, was `undetermined`
  under a limit of 0.01 m. (4) The reference is the sensor with the
  earliest arrival, then the smallest coordinates, then the name. With the
  first sensor listed as the reference, the same sensors in another order
  gave another outcome, because a residual is a difference to the reference:
  the worked example with one arrival 0.01 s late was a finding against one
  sensor and would pass against another. Every order of the sensors and of
  the keys of `arrivals_s` now gives the same outcome and numbers. (5) Sensor
  names are compared in Unicode normal form C, a blank name is malformed,
  and so are two names that are one text. (6) At most 100 sensors: the pair
  check and the shift grow with the square of their number (0.26 s for 50
  sensors and 1.0 s for 100 in 3-D; 1000 sensors in 2-D took 30 s). Five
  more rows in `references/sources.md`, four of them marked `no`.
- Changed after the fifth external review. (1) The command reads its file
  with `load`, which refuses a key that one object holds twice and a number
  with a decimal point or an exponent that a float does not hold. The
  worked example with a second arrival of 1000 s for `h1` gave `pass` with
  that arrival first and `finding` with it last, because the reader kept
  the last of the two; both are now malformed input. (2) A sensor name has
  one form, as `docs/skill-contract.md`, "Text", now asks: 1 to 1000
  characters that all show, with single spaces between its words and none
  at its ends, read in Unicode normal form C. Any other name is malformed
  input, and the helper no longer takes a key that is not text for its
  text. The output carries the NFC form, where it wrote a name as `sensors`
  spelled it. (3) The sensors are put in the order of their arrivals, then
  of their coordinates, then of their names, and the first is the
  reference, as before. `residuals_s`, `impossible_pairs` and the reasons
  follow that order, where they followed `sensors` after the reference, so
  the output is the same text for every order of the input. (4) The
  reasons name the first 20 impossible pairs and one line counts the rest;
  `impossible_pairs` still holds every pair, at most 4950 for 100 sensors.
  With the order of (3), the order of the input does not choose which 20
  are named. (5) `sensors` and `arrivals_s` are checked together, each an
  object of 1 to 100 sensors, before a name is read. Three more rows in
  `references/sources.md`, all marked `no`: the form of a name, the 20
  pairs in the reasons and what the command refuses. On 11319 saved inputs
  no outcome and no number changed for a name in the accepted form: 5412
  outputs differ only in the order of sensors and pairs, in the NFC
  spelling of a name or in the reasons beyond 20 pairs; 454 inputs with a
  name in another form were answered and are malformed; 497 malformed
  inputs have another message, and 3 more, with a key that is not text,
  raised `TypeError` in process before.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC.
  (2) Two sensors whose names differ only in joiners or in spaces (`h 1`
  with one space and with two) are malformed input together, and the error
  shows both. A reader cannot tell them apart, so the helper neither counts
  them as two sensors nor takes them for one. (3) The command reads a file that starts with a byte
  order mark, which Windows tools write, as the file without it (RFC 8259,
  section 8.1, lets a reader do so). Before, such a file was `Input error`.
  (4) `references/sources.md` has a row marked `yes` for what was read in the
  Unicode Standard and its annexes and one for RFC 8259; the rule of the
  helper stays a row marked `no`.

**`acoustic-units-and-calibration`**
- Required keys: `medium` (`air` or `water`),
  `rms_fraction_fs`, `peak_fraction_fs`.
- Calibration keys (each optional): `adc_full_scale_v` with
  `full_scale_convention` (`zero-to-peak` or `peak-to-peak`), `gain_db`,
  `sensitivity` as `{value, unit}` with the unit from a closed list
  (`dB re 1 V/µPa`, `dB re 1 V/Pa`, `mV/Pa`), `averaging_window_s`, `band_hz`,
  `clipped_samples` (a count supplied by the caller), `uncertainties_db` (a
  list of component uncertainties), `max_uncertainty_db`.
- Computes: RMS sound pressure level, zero-to-peak level and sound exposure
  level over the window, each with its reference written out for the medium;
  combined uncertainty as root sum of squares. The reference strings, including
  the exposure reference in air, are taken from the verified source.
- The component uncertainties and the limit are read as the decimals that
  were written, and the sum of the squares is compared with the square of the
  limit in fractions. The first version compared `math.hypot` of the floats
  with the float limit, so that components of 0.21 and 0.28 dB exceeded a
  limit written as 0.35, with a reason that printed 0.350000 twice, and the
  outcome differed between Python 3.11 and 3.13 for some inputs. The combined
  uncertainty in the output is rounded to six decimals from the exact root, a
  tie going up. Changed after the external review, with a row in
  `references/sources.md`.
- `finding`: a sensitivity in decibels whose sign is implausible for its unit;
  `clipped_samples` above zero; combined uncertainty above `max_uncertainty_db`.
  With an implausible sign no level is returned. The sign is read in the unit
  given: 0 dB passes, and a value in `mV/Pa` has no sign and is never flagged,
  so 2000 mV/Pa passes while the same sensitivity in dB re 1 V/Pa is a
  finding.
- `undetermined`: any calibration constant, the window or the band is not
  available, in which case no level is returned and the missing items are listed;
  `clipped_samples` is not available (the clipping check was skipped);
  uncertainties or `max_uncertainty_db` not declared. The helper never falls back to an
  uncalibrated "dB" number.
- `pass`: all constants present, no clipped samples, a plausible sign, and the
  combined uncertainty within the declared limit.
- Malformed: unknown medium or unit, RMS above peak, a band with low at or
  above high, an empty `uncertainties_db` (a caller who has no component
  uncertainty gives `null`), and a number outside its range.
- Ranges, stated after the fourth external review: a fraction of full scale
  from 1e-12 to 1, a full-scale voltage from 1e-6 to 1e6 V, a gain and a
  sensitivity in decibels at most 1000 in size, a sensitivity in `mV/Pa` from
  1e-9 to 1e9, a window from 1e-12 to 1e10 s, a frequency from 0 to 1e9 Hz,
  `clipped_samples` a whole number from 0 to 1e15, an uncertainty and its
  limit from 0 to 1000 dB. An uncertainty has no smallest size above 0: the
  root is taken of an exact fraction as a whole number of millionths. Before
  that any finite number was taken, a level beyond a float was caught after
  the arithmetic ("the levels are too large to report") and `OverflowError`
  was caught in the combination; both are gone, because no number inside the
  ranges reaches them.
- The output echoes the window and the band next to the levels, and levels are
  rounded to six decimals. Since the fourth external review a level is worked
  out from the numbers as they are written: the squared ratio is an exact
  fraction, its logarithm is taken with 100 digits in `decimal`, and the level
  is rounded once, a tie to the even digit. Before that the terms were added
  in floats, and a level halfway between two numbers of six decimals went
  either way. The 3862 generated inputs of that round gave the same levels
  both ways.
- The medium, the convention and the unit are fixed words that are matched
  exactly, in case and in spaces, and a word in any other spelling is
  malformed input: the helper guesses none. The unit `dB re 1 V/µPa` is
  accepted with either the micro sign or the Greek letter mu, which
  `SKILL.md` now says, and a reason writes the micro sign.
- The command reads its file with `load`, as every helper of this kind does
  since the fifth external review: a key that one object holds twice, and a
  number that a float does not hold, are malformed input. Before, a limit
  written as -1e-400 dB was read as 0 dB and printed as -0.000000. A number
  given as -0.0 is now written as 0.0, in the band and in a reason.
- Changed after the code review of phase 4, the last of this run. (1)
  `clipped_samples` is a whole number that may be written with a decimal
  point: 3.0 is read as 3, as pandas writes a column that holds nulls, and
  1.5, `true` and `"3"` stay malformed. The reason prints the whole number.
  (2) The command reads a file that starts with a byte order mark, which
  Windows tools write, as the file without it (RFC 8259, section 8.1, lets a
  reader do so). Before, such a file was `Input error`.

**`annotation-format-conversion`**
- Input: `format` (`raven`, `audacity` or `birdnet`), `table` (the file content
  as a string), `source_files` (how many recordings the table covers, declared
  by the caller and compared with the recordings that the rows are of),
  `recording` (`name`, `duration_s`, `sample_rate_hz`; each
  optional), `label_column` (optional, Raven only: the header of the annotation
  column that holds the class; the Raven manual shows that such a column has
  the name its user gave it, so no fixed header can be read; it must be text
  in every format).
- Computes: events in the shared event format; a list of source columns that
  were not carried over; the number of Raven rows collapsed. All three are
  `null` when the table could not be converted.
- Reading rules: Raven and BirdNET columns are read by header name, never by
  position. Audacity label files have no header and are read by position,
  including the optional frequency line, as its manual defines. `birdnet` is
  the csv result of BirdNET-Analyzer; its default output is a Raven selection
  table and is read as `raven`.
- Raven rows that share `Selection` and `Channel` across `View` are collapsed
  to the first row and counted. This is normal export behaviour and is not a
  finding. The rows must be of one recording too, by the one rule for the
  recording of a row, as the fifth external review left it (below).
- Where a Raven table has `File Offset (s)`, the start of an event is that
  offset and its end the offset plus end less begin, computed exactly from
  the digits of the three cells with `decimal`, so that an event that ends
  with its file is not put past the end by a float remainder. The file is
  read from `Begin File`, or from `Begin Path`, which is the column
  BirdNET-Analyzer writes.
- Changed after the external review, each with a row in
  `references/sources.md`. (1) The end was computed in fractions built from
  the floats, so cells of more than 15 digits were already rounded: begin
  3659.7000000000003, end 3660.0000000000003 and offset 59.7 gave
  60.0000000000002 and a finding at a duration of 60 s. The sum is now made
  on the text of the cells, in a decimal context of 1000 digits that fails
  where a result is not exact; only then are the floats used. (2) With both
  `Begin File` and `Begin Path`, the files /A/01.wav and /B/01.wav both gave
  the recording 01.wav and a pass. One name with more than one path is now a
  finding. (3) A BirdNET csv result was split into lines before the csv
  reader saw it, so a quoted field with a line end became two detections. The
  whole text now goes to the reader in strict mode: a row may run over
  several lines, `source_row` is the line it starts on, and a quote that is
  not closed is malformed. (4) A byte order mark before a quoted first header
  was removed after the csv reader had read it as part of the cell, so the
  first column was reported missing. It is removed before the text is read.
- Changed after the second external review, each in a row of
  `references/sources.md`. (1) Every number of a cell is now a fraction of
  its text, and so are `duration_s` and `sample_rate_hz`; a float is made of
  each for the output only. Before, the views of one Raven selection were
  compared as floats, so ends of 3660.0000000000003 and 3660.0000000000004
  agreed and the outcome depended on which row came first; a channel of
  1.00000000000000001 was the whole number 1; and an end past the duration
  by less than a float holds passed. The decimal context of 1000 digits is
  gone. A cell of more than 1000 characters is malformed, and so is one that
  is not zero and below the smallest float, such as 1e-400. One check stays
  on the floats of the event: a start is before an end only when its float
  is below. (2) The csv text is read by the grammar of RFC 4180 in the helper
  and no longer by the `csv` module, which took a quote after a space for
  plain text, so that a quoted field with a line end after such a space
  became two detections. A quote in a field that does not start with one is
  malformed. A csv field has no length limit any more. (3) The cells after
  the third on an Audacity frequency line are listed in
  `columns_not_carried`. (4) A blank `recording.name` is malformed. (5)
  `SKILL.md` said that every table of several recordings needs the file
  offset; that holds for Raven only, and the text now says so.
- `finding`: collapsed Raven rows that disagree in a time, the file offset,
  a frequency or, when `label_column` is given, the label; a row of a Raven
  table or of a BirdNET csv result with a cell that is not blank after the
  last column of the header; a start before 0 s; `start >= end`; an event
  beyond `duration_s`; a frequency below 0 Hz; a low frequency above the high
  one; a frequency above half the sample rate; rows of more recordings than
  `source_files`. The four that the first version lacked (start
  before 0, frequency below 0, low above high, more recordings than declared)
  were added after the review, each with a row in `references/sources.md`.
  The second review round added the label to the comparison of collapsed
  rows, in the row that the comparison already had, and the finding for a
  row that is longer than the header, with a row of its own: the first row
  of a selection used to give the label without a word when the views
  differed, and cells after the last column were dropped without notice.
- `undetermined`: a required column is missing (in a BirdNET csv result all of
  `Start (s)`, `End (s)`, `Scientific name`, `Confidence` and `File`; in a
  Raven table the two time columns and the column `label_column` names);
  a header that holds a column the helper reads more than once, or a column
  that is not read and is named like one that is, but for its case, its
  spaces or its punctuation;
  `source_files` is above one and the Raven table lacks `Begin File` and
  `File Offset (s)` (those columns are optional in Raven and must not be
  assumed), or the table is an Audacity label file, which names no file; a
  Raven table whose rows are of more than one recording and that has no
  `File Offset (s)`,
  whatever `source_files` is, because its times count from the first file;
  `duration_s` is not available, so
  the duration check was skipped; `sample_rate_hz` is not available and at least
  one event has a frequency, so the frequency check was skipped; the table has a
  header row and no data rows, so there was no event to check. The list of events
  is then empty.
- `pass`: the table has at least one event, every applicable check ran and none
  failed. The frequency check applies only when an event has a frequency, so a
  table without frequencies can pass without `sample_rate_hz`.
- Malformed: unknown format, a `table` that is an empty or blank string (in every
  format), a time or frequency that is not a number (the error names the row).
  The same holds for a channel, a file offset and a score. A number with a
  decimal comma is not a number, and a channel is a whole number. Each
  number has a range, and one outside it is malformed (the error names the
  row, the column and the range; the ranges are in the entry on the fourth
  external review below). Lines end at
  a line feed or a carriage return only, so a form feed or a line separator
  inside a label does not start a new row.
- Changed after the last review, each with a row in `references/sources.md`:
  a number is written in the digits 0 to 9, so a cell in the digits of another
  script is malformed (the first version read a begin of `١` as 1.0 s); a
  header row that ends in a separator has no column after it (the first
  version listed an empty name in `columns_not_carried`), and a cell of a data
  row that stands there, not blank, is a cell after the last column. A reason
  for a missing or repeated column is given once when `label_column` names a
  column that is read anyway. `SKILL.md` now says that no row of a table that
  is not converted is read, so a long row or a cell that is not a number shows
  only after the header is right: the outcome of such a table stays
  `undetermined` with the three keys `null`.
- Changed after the third external review. (1) `Begin File` and `Begin Path`
  must stand one to one. Rows of one selection number with a blank
  `Begin File` and the paths /A/01.wav and /B/01.wav were taken for two
  views of one selection and gave one event and a `pass`. A blank cell of
  `Begin File` now counts as a name: a name with two paths is a finding, as
  before, and so is a path with two names, which the helper did not look
  for. A blank path is not compared. All sixteen pairs of two rows with a
  blank or a given name and path are in the tests. A row of its own in
  `references/sources.md`. (2) A short row is no longer filled up to the
  header: a table of 17000 characters with 1000 spare columns and 1000 short
  rows took 27 MB, and 20000 of each took 8 GB. A cell that a row lacks is
  read as blank where it is asked for. (3) One definition of a blank line
  for the three formats: no separator, no quote and white space at most.
  A csv line that holds `""` was skipped as blank and is a row of one blank
  cell, like a line of commas; a line of tabs in a Raven table or a label
  file was skipped and is a row as well. Each is malformed for its blank
  time. A row of its own in `references/sources.md`. (4) A blank
  `label_column` is malformed in every format. It was read as a key that
  was left out, and every label was `null` without a word. (5) Not asked
  for by the review, found beside (2): the pattern of a csv field kept a
  way back for each character of a field in quotes, 150 bytes each, so a
  field of a million characters took 150 MB. Its repeat now gives nothing
  back, which matches the same texts: compared on every text of up to
  eight characters over five symbols and on 200000 longer ones.
- Changed after the fourth external review, each with a row in
  `references/sources.md`. The four findings were of four families, and
  each family got one rule in place of the case that was reported.
  (1) Recordings. Rows of the paths /A/1.wav, without a name, and
  /B/2.wav, named 2.wav, were counted as one recording, by names alone, and
  passed without `File Offset (s)`. One rule now says which recording a row
  is of: its `Begin File` or `File` cell; else the `Begin File` cell of a
  row with the same `Begin Path` and a name (of two such names, which are
  a finding, the one that sorts first); else its `Begin Path`
  cell; else `recording.name`, or `null`. An absent column is a column of
  blank cells, and the rows that name no file are one recording, which
  counts. The count against `source_files`, the rows taken for one
  selection, the need for `File Offset (s)` and the `recording` of each
  event all use it. This replaces entry (1) of the third review: a blank
  cell is neither a name nor a path any more, and `recording.name` is the
  recording of a row that names no file in every format, where it was used
  only for a table without a file column. A table with a name in some rows
  and none in others is therefore of two recordings, unless
  `recording.name` is that name. The tests hold the sixteen pairs by hand
  and 7776 tables against the rule written out a second time: every pair
  of rows with a blank or a given name and path, each column present or
  absent, with and without the file offset, one and two source files, with
  and without a name from the caller and a selection number.
  (2) Text. A no-break space after `High Freq (Hz)` left the column out,
  and 26000 Hz passed at 48000 Hz. A header cell and `label_column` are
  compared in one form: characters that do not show left out, one space
  for a run of white space of any kind, none at the ends, NFC, case kept.
  A column that is not read and has the letters and digits of one that is
  (after NFKC and case folding) makes the table `undetermined`, so that a
  check is never switched off without a word. A name (a file cell, a
  `Selection` cell, `recording.name`, a label between two views) is
  compared in NFC, with its case. Every cell, a number too, is read from
  its first character that shows to its last, so a zero-width space counts
  inside a name or a number and not at an end. Blank is the rule of the
  contract everywhere: a cell, a line, `table`, `label_column` and
  `recording.name` of characters that do not show are blank. A byte order
  mark at the start of the table is dropped in each format, where an
  Audacity label file used to be malformed for it. Property tests on 3000
  generated texts for each form: fixed point, NFC against NFD, every
  Unicode white-space character and eight characters that do not show at
  both ends and inside.
  (3) Order. A second view of a selection was left out before its file
  offset sum was tested, so the order of two rows turned a `ValueError`
  into a `finding`. Every number of a row is read before the row is
  compared with another, and the test of the sum against the largest float
  is gone with the ranges. The fixer's own pass found one more: a row
  without a name took the name of the first row with its path, so that
  where a path had two names the number of events and of rows collapsed
  changed with the order, under the same finding. It takes the name that
  sorts first. Where rows of one selection disagree, which is a finding,
  the event is still the first of them, and `SKILL.md` says so. Tests:
  every order of the rows of small tables for each format, 300 random
  orders of a table of twelve rows, and the six orders of the three rows
  of that case.
  (4) Ranges, as `docs/skill-contract.md` now asks. A time is 0, or from
  1e-300 s to 1e10 s in size; a frequency 0, or from 1e-300 Hz to 1e9 Hz;
  `Confidence` 0, or from 1e-300 to 1e12; `Channel` a whole number from 0
  to 1e15; `source_files` a whole number from 1 to 1e15; `duration_s`
  above 0 and at most 1e10; `sample_rate_hz` above 0 and at most 1e9. The
  helper only compares and adds its numbers, and a score such as 1e-38 is
  real, so the smallest size refuses nothing that a recording has: it
  replaces the rule for a cell that a float holds as zero, because the
  events hold floats. The largest sum, offset plus end less begin, is
  3e10 s in size. A negative channel, which passed, is malformed. An error
  shows the cell from its first character that shows to its last, and not
  what stands around it.
  (5) Cost. `File Offset (s)` was looked up in the header for each row:
  16000 spare columns and 16000 short rows took 0.63 s, and take 0.12 s
  now; the header is asked three times, whatever the number of rows, and a
  test counts that. A csv result was split into lines that only the other
  two formats read: a quoted field of a million line ends took 50 MB and
  takes 2 MB. A `format` that is not text is refused before it is put in a
  message.
- Changed after the fifth external review, each with a row in
  `references/sources.md`. The instruction of that round was to refuse and
  not to infer, so three rules of the fourth round are gone and nothing
  fills in what a table does not say.
  (1) Recordings, in place of entry (1) of the fourth review. Rows of the
  name a.wav with the path /A/a.wav and of no name with the path a.wav,
  under one selection number, were merged and passed: a path was read
  where a name was expected. A table without a file column is of one
  recording, `recording.name` or `null`. A table with a file column names
  a file in every row, in each file column that it has; with both
  `Begin File` and `Begin Path` each name stands with one path and each
  path with one name; the recording of a row is its `Begin File` cell, or
  its `Begin Path` cell where the table has no `Begin File`, or its `File`
  cell. A blank file cell, a name beside two paths and a path beside two
  names each make the table `undetermined` and not converted. The last two
  were findings with events, and a blank cell took a name from another
  row, from its path or from `recording.name`, which is now read only for
  a table without a file column. Tests: seventeen pairs of rows by hand,
  and 5184 tables against the rule written out a second time for two rows
  that are compared with each other.
  (2) Text, in place of the forms of entry (2) of the fourth review. The
  `recording.name` ` a.wav ` and the cell `a.wav` were one recording in
  the helper and two strings in its events. A name is 1 to 1000 characters
  that all show, with single spaces and none at the ends, read in NFC, and
  `recording`, `label` and `columns_not_carried` hold that form. A header
  cell, a cell of `Begin File`, `Begin Path`, `File` or `Selection`, a
  label, `label_column` and `recording.name` are names, and a text there
  that is not blank and is no name is malformed. A cell is read without
  the white space at its ends, the set of `str.strip`, and nothing else is
  dropped: a zero-width space or a byte order mark at an end of a cell,
  which the fourth round trimmed, is malformed in a number and in a name,
  and so is a header cell with a no-break space inside, which was matched.
  `label_column` and `recording.name` with white space at an end are
  malformed. A line end in a quoted csv field can stand only in a column
  that is not read. One function, `form`, in place of `shown`, `same` and
  `column`.
  (3) Output. A header of 2000 columns named like a `label_column` of 2000
  characters gave 4 MB of reasons for 8 kB of input, and a `recording.name`
  of 2000 characters in 2000 events 4.4 MB for 14 kB. A name has 1000
  characters at most. `reasons` lists the first 20 findings of rows and
  the first 20 columns that are named like one that is read, and one line
  counts the rest. An error shows at most 1000 characters of a number, 40
  of a text that is no name and none of `format`. Measured at 2000 and
  4000 rows on eleven shapes of input: the bytes of the output against
  those of the input do not grow, and where a name of the caller stands in
  every event the output is bounded for each event.
  (4) JSON. The command reads its file with `load`, as every helper of
  this kind does (`docs/skill-contract.md`, "Helper"): a key that an
  object holds twice and a number that a float does not hold are
  malformed, so `duration_s` and `sample_rate_hz` are the decimals that
  were written.
  (5) Decided by the fixer: a table that is not converted is not read past
  its header and its file cells, as `SKILL.md` already said of a table
  with a header at fault. A row of blank cells in a table with a file
  column therefore makes the table `undetermined`, for its blank file
  cell, where it was malformed for its blank time, and a finding of a row
  shows only when the table is converted again.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC. A
  file path (`Begin Path`, BirdNET `File`) is a name like any other, because
  it becomes the recording of the events. The error no longer shows the first
  40 characters of the cell. (2) Two cells of one file column, two labels or
  two `Selection` cells that differ only in joiners or in spaces are malformed
  input together, and the error shows both. A reader cannot tell them apart,
  so the helper neither counts them as two nor takes them for one. The file
  cells are compared before the recordings are counted, in every table whose
  header is in order, so that no reason counts two such names as two
  recordings; the labels and the `Selection` cells are compared in a table
  that is converted, as every cell that is not a file cell is read only there.
  (3) `source_files` is a whole number that may be written 2.0, and is read
  and printed as 2. (4) The 20 reasons that are listed are 20 of each kind, as
  the "Cost" rule of the contract words it, where 20 were shared by all kinds,
  so that 20 rows with a start equal to the end hid a row that ends past the
  duration. The kinds are nine: columns named like one that is read, rows with
  a cell after the last column, selections whose rows disagree, and the six
  findings of a row. Each kind with more than 20 has its own line that counts
  the rest. The outcome was right before and is unchanged. (5) The command
  reads a file that starts with a byte order mark, which Windows tools write,
  as the file without it (RFC 8259, section 8.1, lets a reader do so). Before,
  such a file was `Input error`. (6) `references/sources.md` has a row marked
  `yes` for what was read in the Unicode Standard and its annexes and one for
  RFC 8259; the rule of the helper stays a row marked `no`.

**`inter-annotator-agreement`**
- Input: `labels` as a map of rater to a list aligned by item, `null` for a
  missing rating; optional `minimum_alpha`, above 0 and at most 1.
- Text and cost, settled after the fourth external review. Two labels are
  the same when they are the same text in NFC, and the output gives labels
  in NFC; case, spaces and compatibility forms still make another label.
  Until then labels were compared as written, so one label in NFC and in NFD
  counted as a disagreement. Settled again after the fifth external review,
  which refuses where the fourth repaired: a rating and the name of a rater
  are names as `docs/skill-contract.md` has them under "Text", 1 to 1000
  characters that all show, with single spaces and none at the ends, read
  in NFC; any other is malformed and nothing is trimmed. Raters are counted
  in that form, and two raters with one name are malformed: until then
  `Ann` and the same name with a combining mark written the other way were
  two raters, and one annotator listed twice gave an alpha of 1 and a
  `pass`. The pairs of labels are in the order of the code points of the
  labels, and the command refuses a key written twice and a number that a
  float does not hold. Output against input, measured at n and 2n: 137 and
  138 times for labels of 5 characters at the limit of 50 labels an item,
  50 times for labels of 1000 characters. One
  item carries at most 50 different labels, and one more is malformed:
  `disagreeing_pairs` has a row for each two labels that meet on an item,
  and one item with 2000 ratings that all differ, 38 kB of input, gave
  44 MB of output in 12 s. With the limit an item adds at most 1225 rows.
  The numbers of raters, items and labels in the whole table have no limit.
  `minimum_alpha` is the only numeric input and keeps its range; alpha is
  computed in fractions from counts, so nothing in it can leave a float.
- Computes: Krippendorff's alpha for nominal data, which decides the outcome;
  Cohen's kappa when exactly two raters rated every item, otherwise `null` with
  the reason, and `null` also when both raters used one label throughout (its
  chance agreement is then 1); observed agreement as Krippendorff defines it,
  the share of rating pairs within an item that match, each item weighted by
  1 over its ratings less one; every disagreeing label pair with the plain
  number of rating pairs that carry it, most frequent first; the number of
  items used and the number dropped for having fewer than two ratings.
- `finding`: alpha below `minimum_alpha`. Alpha is computed in fractions and
  compared as the number in the result, the float nearest to it, so a
  minimum copied from a result is met by it. Stated after the external
  review, with a row in `references/sources.md`; the helper did so before.
- `undetermined`: after dropping items with fewer than two ratings, no item
  remains or only one label value is observed (chance-corrected agreement is
  undefined); `minimum_alpha` not declared.
- `pass`: alpha at or above `minimum_alpha`.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC.
  (2) Two raters, or two labels, whose names differ only in joiners or in
  spaces are malformed input together, and the error shows both. Counted as
  two, a rater written `Ann` and `An` + U+200D + `n` would be a second
  annotator who agrees with the first; taken for one, two labels that a script
  does tell apart would agree. The helper does neither. (3) The command reads
  a file that starts with a byte order mark, which Windows tools write, as the
  file without it (RFC 8259, section 8.1, lets a reader do so). Before, such a
  file was `Input error`. (4) `references/sources.md` has a row marked `yes`
  for what was read in the Unicode Standard and its annexes and one for RFC
  8259; the rule of the helper stays a row marked `no`.

**`detector-performance-evaluation`**
- Input: `reference` and `detections` in the shared event format (`score` is
  required for detections); `match` as either `{"method": "iou", "threshold":
  ...}` or `{"method": "onset_offset", "onset_tolerance_s": ...,
  "offset_tolerance_s": ...}`; `score_threshold`; `confidence_level`; optional
  `minimum_precision` and `minimum_recall`. The IoU threshold and the two
  minimums are above 0 and at most 1, the confidence level is above 0 and
  below 1, and a tolerance is from 0 to 1e10 s. A `label` must be text: an
  event with a `null` label is malformed here. The other keys of the event
  format (`low_hz`, `high_hz`, `channel`, `source_row`, and `score` on a
  reference event) take no part in the matching, and one that is present and
  not `null` is checked: a frequency is a number of at most 1e9 in size, a
  score one of at most 1e12 in size, a channel or a source row a whole number
  from 0 to 1e15. The first version did not look at them, so an event with
  `"low_hz": "abc"` was accepted. Changed after the review, as the contract
  asks for an optional key that is present, with a row of its own in
  `references/sources.md`.
- Ranges, stated after the fourth external review: a time is at most 1e10 s
  in size, a score and the score threshold at most 1e12 in size. A number
  outside its range is malformed input, wherever its event stands. No range
  has a smallest size, because the helper only compares times and scores:
  5.5e-17 s is read as it is written. Before that any finite number was
  taken, also a whole number of 400 digits.
- A recording and a label are names with one form, since the fifth external
  review: 1 to 1000 characters that all show, with single spaces between the
  words and none at the ends, counted in Unicode normal form C. A name in any
  other form is malformed input, and the helper does not trim or repair it.
  One function, `form`, reads a name in normal form C, so that an NFD and an
  NFC spelling are one name, and `labels`, `recordings` and `reasons` carry
  that form, with the names in the order of their code points. Case is kept.
  Before that round a name was only refused when it held no printable
  character other than a space, so ` a.wav ` and `a.wav` were two recordings
  here and one for `annotation-format-conversion`, and a label had no
  largest length.
- A reason names a label as Python writes text (`repr`), which `SKILL.md`
  now says. A label is written once in `labels` and in at most two reasons,
  and a recording once, so the output grows in proportion to the input and
  the reasons need no cap: measured at n, 2 n and 4 n events, the bytes
  printed stay at 2.2 to 9 times the bytes read for labels of 1000
  characters.
- The command reads its file with `load`, as every helper of this kind does
  since the fifth external review: a key that one object holds twice, and a
  number that a float does not hold, are malformed input.
- Matching, done once: within each recording and label, detections are taken in
  descending score order; of equal scores the earlier start goes first, then
  the earlier end. Each takes the unmatched reference event with the largest
  overlap that satisfies the match rule. A pair fits the IoU rule when its
  IoU is at or above the threshold. The overlap is the IoU under both
  methods, and of several events with the same IoU the one that starts
  earlier is taken, then the one that ends earlier. No choice depends on the
  place of an event in its list, so the output is the same for every order of
  the two lists. Until the fourth external review both ties were decided by
  the order of the input. Times, scores and thresholds are read as the
  decimal fractions they were written as, so a pair that sits on a limit is
  decided exactly.
  Verified against the evaluation code of the COCO benchmark, which differs
  in the ties: it takes equal scores in input order, and of equal overlaps
  the event listed last.
- Cost: the reference events of a recording and label are the leaves of a
  search tree in order of start, with the farthest reach below each node, so
  the work for a detection is a few steps for each event it can match,
  however long another event is. Before the fourth external review a search
  window as wide as the longest event of the group made the matching
  quadratic with one long reference event: 3.7 s for 2000 events, now 0.04 s.
  Events that all lie within reach of each other are compared pair by pair,
  so an input holds at most 1000000 such pairs and one with more is malformed
  input: 2000 detections on 2000 reference events at the same time took
  4.7 s, and twice as many four times as long. Each term of average precision is cut off
  after 256 binary places: the exact sum has a denominator that grows with
  every step and took time that grew with the square of the detections.
- Computes, per label and pooled: true positives, false positives and false
  negatives at `score_threshold`; precision, recall and F1; a Wilson interval
  for precision and for recall at `confidence_level`, rounded to six decimals;
  average precision as the step sum over the distinct scores of the ranking
  (detections with one score are one step), with all reference events of the
  label as the denominator. The pooled average precision ranks the detections
  of all labels in one list. Per recording: the three counts only.
- Each metric is decided separately. With reference events and no detection at
  or above the threshold, recall is zero and precision is `null`. With
  detections and no reference events, precision is zero and recall is `null`.
  F1 is `null` when precision or recall is. Average precision is 0 with
  reference events and no detection, and `null` without a reference event.
- `finding`: a defined metric below its declared minimum, naming the label.
  The metric is compared as the number in the result, the float nearest to
  the ratio of the two counts, so a minimum copied from a result is met by
  it. Stated after the external review; the helper did so before.
- The quantile of the Wilson interval is taken at the lower tail,
  (1 - level) / 2, with its sign turned. Changed after the external review:
  the upper tail, (1 + level) / 2, is the float 1.0 for the allowed level
  0.9999999999999999, which raised `StatisticsError`, and it lost digits for
  a level such as 0.999999999999, where the sixth decimal of a limit was
  wrong by one.
- `undetermined`: a declared minimum whose metric is `null`; a minimum not
  declared; `reference` and `detections` both empty, so there is no label to
  evaluate. Either list alone may be empty.
- `pass`: both minimums declared, at least one label, and precision and recall
  defined and at or above the minimums for every label.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC.
  (2) Two recordings, or two labels, of the events of both lists that differ
  only in joiners or in spaces are malformed input together, and the error
  shows both: counted as two, a detection in `a b.wav` misses the reference
  event in `a b.wav`, and taken for one, events of two files would match. The
  helper does neither. (3) `channel` and `source_row` are whole numbers that
  may be written with a decimal point (1.0, as pandas writes a column that
  holds nulls); 1.5, `true` and `"1"` stay malformed. (4) The command reads a
  file that starts with a byte order mark, which Windows tools write, as the
  file without it (RFC 8259, section 8.1, lets a reader do so). Before, such a
  file was `Input error`. (5) `references/sources.md` has a row marked `yes`
  for what was read in the Unicode Standard and its annexes and one for RFC
  8259; the rule of the helper stays a row marked `no`.

**`score-threshold-calibration`**
- Input: `model` (`name`, `version`, `settings`), `species`, `validated` as a
  list of `[score, 0 or 1]`, `scale` (`logit` or `confidence`, naming the scale
  of the supplied scores), `target_probability`. `name`, `version` and
  `species` are non-empty text, and `settings` is an object, empty for a
  detector without settings. The outcome is the integer 0 or 1. The target is
  above 0 and below 1. `settings` is echoed, so it must hold JSON values
  only: `NaN` or `Infinity` at any depth is malformed. The first version
  echoed them, and `analyze` then returned a result that is not JSON, which
  only the command refused. Changed after the review, with a row in
  `references/sources.md`. A score is a number from -1e12 to 1e12 and the
  objects and lists in `settings` stand at most eight levels deep (see the
  fourth external review below). `name`, `version` and `species` are names
  in the one form of `docs/skill-contract.md`, "Text", and the command reads
  its file by the strict reading of "Helper" (see the fifth external review
  below).
- The fit uses the scores exactly as supplied. The helper does not convert
  between scales. An empty `validated` is malformed, and so is a score outside
  0 to 1 when the scale is `confidence`.
- Computes: one-predictor logistic regression of the verified outcome on the
  score, by Newton iterations with a cap and step halving, in decimal
  arithmetic of 100 digits; intercept, slope and the slope's standard error;
  counts per class; the validated score range; the score at which the fitted
  probability equals `target_probability`. The three numbers of the fit are
  rounded to nine decimals, and the threshold is the float nearest to a
  number of nine decimals or is a validated score.
  The model, the species, the scale and the target are echoed.
- `finding`: a slope at or below zero, or reversed separation (both classes are
  present, the scores are not all identical, and every correct detection scores
  at or below every incorrect one): the score does not predict correctness; a
  target above the fitted probability at the highest validated score: "not
  reached within the validated range", with no threshold returned.
  The helper never extrapolates. The slope is read at the nine decimals
  reported, so a slope that is reported as 0 counts as zero.
- Changed after the external review, which found two outcomes that floats
  decided. (1) For the scores 0.25 and 0.2500001, each with 3 of 4 correct,
  the slope is exactly zero, and the fit gave 2e-9 on Python 3.13, a pass,
  and -4e-9 on Python 3.11, a finding. The sign of the slope is now exact: it
  is the sign of the mean correct score less the mean incorrect score, in
  fractions from the scores as written, and a slope of that sign zero is
  reported as 0. The fit is made on standard scores (score less mean, over
  the largest distance from the mean), worked out in fractions, and every sum
  was `math.fsum`, so that the output would not depend on the order of the
  rows or on the version of Python. Scores of any size were fitted, until
  the fourth external review gave a score a range. (2) A
  threshold was rounded after it was held inside the range, so that with the
  highest score at 2.9999999997 the threshold 3.0 was above every validated
  detection. A validated score now reaches the target when the fitted
  probability there is not below the target at nine decimals; the target is
  not reached when the highest score does not reach it and met at the lowest
  score when that one does. The threshold is the score at which the line
  reaches the target, rounded to nine decimals, and where that rounding would
  change which validated detections lie at or above it, it is the lowest
  validated score that reaches the target, as written. The first version
  compared scores at nine decimals instead, which a float remainder decided
  for scores a million apart.
- Changed after the second external review, which found four more places
  where a float decided: the determinant of the fit (the scores 0.25,
  0.250000005 and 1 gave a threshold of 1), a fitted probability at the edge
  of the rounding (a finding or a pass for the same probability, 0.75), a
  threshold checked before it became a float (100000000 returned where only
  100000000.00000001 reaches the target) and a threshold rounded to where
  the fitted probability was 0.62 at a target of 0.75. Patching each would
  have left the next, so the way a decision is made was settled once.
  (1) The fit is worked out in decimal arithmetic of 100 digits, on the
  standard scores in rising order: every operation is rounded correctly, so
  the result is the same for any order of the rows, on any machine and in
  any version of Python, and it is right to about 60 decimals. It is
  accepted when a full Newton step moves neither coefficient by more than
  1e-30. `math.fsum` is gone. (2) Every decision is taken in fractions, on
  the log odds: a score reaches the target when the fitted probability there
  is at least the target less 0.0000000005. (3) No decision is taken on a
  number within 1e-20 of its limit, where the fit cannot tell equal from
  unequal: the outcome is `undetermined`, with a reason that names the
  number. (4) The threshold is the first of three numbers that is above
  every validated score that does not reach the target, not above the
  lowest that does, and at which the fitted probability is at least the
  target less 0.0000000005: the score at which the line reaches the target,
  rounded to nine decimals with a tie to the even digit; that number plus
  0.000000001; the lowest validated score that reaches the target. Each is
  tested as the number that the output prints. (5) A score of -0.0 is read
  as 0.0, so the lowest score in the output does not depend on which row
  comes first. Checked against a fit written apart from the helper, in
  decimals of 260 digits, on 3150 tables on Python 3.13 and 2100 on 3.11:
  no outcome, threshold or coefficient differs, where the helper before
  this change differed on 1043 of the 3150. On 11 of the tables that fit
  did not end; a second one, by bisection and without a Newton step, agrees
  with the helper on each. The price is time: about a second for 2000
  different scores.
- Changed after the third external review. (1) A score written as a whole
  number above 2**53 in size is malformed. Every score was turned into a
  float before the fit, and the float of such a number can be another
  number: with the scores 9007199254740991 and 9007199254740995 the helper
  returned the threshold 9007199254740996, above every score as written. A
  float holds every whole number up to 2**53, so those are read as they are;
  no detector writes larger ones, and a stated limit is shorter than a
  second number type through the fit. A row of its own in
  `references/sources.md`, marked `no`. (2) The step of an iteration is now
  tried in full and after each of 30 halvings, as `SKILL.md` says. The loop
  tried the full step and 29 halvings, and gave up on the thirtieth without
  trying it. (3) `SKILL.md` says how far a probability worked out from the
  printed `intercept` and `slope` agrees with the fit, and a gotcha gives the
  case where it does not: scores 6e-17 apart, where the printed coefficients
  give 0.55 at the threshold and the fit 0.75. The helper is unchanged
  there: its outcome and its threshold come from the fit of 100 digits.
- Changed after the fourth external review, which asked for the families of
  its findings to be closed and not its inputs alone. (1) A score is a number
  from -1e12 to 1e12, as `docs/skill-contract.md` gives for a score, and a
  number outside is malformed before any rule reads it. This replaces the
  refusal of a whole number above 2**53: a float holds every whole number of
  the range. A score has no smallest size, because a classifier writes
  confidence scores such as 1e-38, so the two `undetermined` outcomes for
  scores that lie too close together for a fit stay, and with them the catch
  of a fitted number beyond the largest float. Nothing in the fit served
  only the numbers that are now refused, so the range removed one rule and
  no arithmetic. (2) The objects and lists in `model.settings` stand at most
  eight levels deep. The settings are echoed, and the command prints each
  level behind a wider margin: 30 kB of lists 600 deep gave 6.6 MB, and
  100000 levels made `analyze` raise `RecursionError`. The depth is counted
  level by level, without recursion, before the settings are printed. A
  tuple, which only a caller of `analyze` can give, counts as a list. (3)
  Text is blank when it holds no printable character other than a space, so
  a name of a no-break space or of a zero-width space is refused. `name`,
  `version` and `species` are echoed as written and compared with nothing.
  (4) `target_probability` is checked by itself, as a float above 0 and
  below 1, and no longer through the check of a score. (5) Three sentences
  of `SKILL.md` were false and are corrected, each with a test whose numbers
  are worked out by hand: validated scores less than nine decimals apart do
  not always give a validated score as the threshold (0.2499999999 and
  0.2500000001 give 0.25); the log odds from the printed coefficients are
  off by the rounding of the slope times the score, and not only by 1e-16 of
  the intercept (the scores 0 and 1e9 give 0.197); and a target less than
  0.0000000005 above the fitted probability at the highest score passes.
  (6) A reason gives a score, the slope and the target as the output prints
  them, and the fitted probability at the highest score with nine decimals,
  worked out in decimals. With six decimals each, as before, a score of
  1e-38 read 0.000000, and a target of 0.750000001 that is not reached read
  the same as the fitted probability, 0.750000.
  Three rows more in `references/sources.md` are marked `no`: the range, the
  depth and blank text, the first in the place of the row on 2**53.
- Changed after the fifth external review, which asked for a refusal where
  the helper had inferred. (1) The fit has a stated resolution. With one
  correct detection at the score 0, an incorrect one at 1e-220 and one of
  each at 1e-110 the slope is -2, and the helper reported 0.0: in standard
  scores the slope is -1e-110, far below the step of 1e-30 on which the
  iteration ends. Where the exact sign of the slope is not 0 and the slope
  in standard scores is below 1e-20 in size, no fit is reported and the
  outcome is `undetermined`, with a reason of its own, also where the sign
  is below zero. The limit is the constant that already said how close to
  its limit a fitted number is not decided on, so the rule added no
  constant, and a fitted slope whose sign is not the exact one is refused
  by the same line. (2) `name`, `version` and `species` are names: 1 to 1000
  characters that all show, with single spaces, read and echoed in NFC, and
  any other text is malformed input. Before, they were echoed as written and
  refused only when blank, so ` a ` and `a` were two species for the next
  helper. Text inside `settings` is no name and is echoed as written. (3)
  The command reads its file by the strict reading that
  `docs/skill-contract.md`, "Helper", gives for all ten helpers: a key held
  twice and a number that a float does not hold are malformed. A score of
  1e-400 was read as 0 before the fit. `analyze` in process takes what that
  reading returns and still refuses `NaN` and infinity in the settings.
  (4) Sentences of `SKILL.md` that were false or loose are replaced by the
  exact condition or removed. A target equal to the fitted probability at
  the highest validated score passes, and the threshold then selects the
  detections at that score without always being that score: 1 of 4 correct
  at 0, 3 of 4 at 0.10000000001 and a target of 0.75 give 0.1. The helper is
  unchanged there, and a test derives the number by hand. The general bound
  on the log odds worked out from the printed coefficients is removed:
  `SKILL.md` names the two roundings and leaves the sum to the reader. The
  probability from the printed coefficients for scores 6e-17 apart is given
  for exact arithmetic (0.55) and for floats (0.5). The table that does not
  converge is given in full. Every remaining numeric claim of `SKILL.md`
  was run against the helper. Checked against the fit of 260 digits written
  apart from the helper, with three new families of tables near the
  resolution, and against the fit by bisection.
  Two rows more in `references/sources.md` are marked `no`: the resolution
  and the reading of the file. The row on blank text became the row on the
  form of a name.
- `undetermined`: only one outcome class; all scores identical; separation in
  the expected direction (every incorrect detection scores at or below every
  correct one), where no finite fit exists; an iteration that does not
  converge within its cap, as with 1 of 4 correct at the score 0, 3 of 4 at
  1e-45 and one incorrect detection at -1; a slope that is not 0 by its
  exact sign and below 1e-20 in standard scores, the resolution of the fit;
  a fitted number beyond the largest float, as the slope is for scores that
  differ by 1e-320; a slope or the log odds at a validated score within
  1e-20 of the limit that decides.
- `pass`: a finite fit with a positive slope and a threshold inside the
  validated range. When the target is already met at the lowest validated
  score, the threshold is that score and the output says so, in
  `target_met_at_lowest_score`.
- The slope's standard error is reported and not gated on.
- Facts from the source re-check to carry into the skill text:
  - Wood & Kahl 2024 gives no recommended validation sample size, so the skill
    states that no published minimum exists and the helper refuses nothing on
    sample size alone;
  - the sensitivity implementation changed in BirdNET-Analyzer 2.0.0, so the
    published back-transform does not carry over to current releases; the skill
    records the model version and settings the calibration belongs to and
    leaves conversion between scales to the user.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC.
  The model, its version and the species are echoed and not compared, so the
  helper has no rule for two names that look alike. (2) An outcome may be
  written 1.0 or 0.0, as pandas writes a column that holds nulls, and is read
  as 1 or 0; 0.5, `true` and `"1"` stay malformed. (3) The command reads a
  file that starts with a byte order mark, which Windows tools write, as the
  file without it (RFC 8259, section 8.1, lets a reader do so). Before, such a
  file was `Input error`. (4) `references/sources.md` has a row marked `yes`
  for what was read in the Unicode Standard and its annexes and one for RFC
  8259; the rule of the helper stays a row marked `no`.

**`model-input-contract-check`**
- Input: `model` (`name`, and optional full `version`, because users often know
  only the family name); `declared` with `model_input_sample_rate_hz` (the rate
  of the array handed to the model), `window_s`, `channels`, `embedding_size`,
  `label_scheme`, each optional; these five are the contract fields;
  optional `recording_sample_rate_hz`; optional `checkpoint_versions`;
  optional `registry`, which replaces the shipped registry and is what the
  tests use. The last three are not checks by themselves, so leaving them out
  does not make the outcome `undetermined`. An empty `checkpoint_versions` is
  malformed. A sample rate is above 0 and at most 1e9 Hz, a window above 0
  and at most 1e10 s, and `channels` and `embedding_size` are whole numbers
  from 1 to 1e15, declared or in a registry: the ranges of
  `docs/skill-contract.md`, added after the fourth external review. The
  helper only compares, so no number is too small.
- Data: `references/model-registry.json`, shipped with the skill. One entry per
  audio model and full version. Each field carries its source URL and the date
  checked. Three licence fields (code, weights, training data). A field value
  may be `not stated`; a licence field may also be `primary sources conflict`.
  A contract field may also be `variable`, where the model page states that
  the model fixes no value: the page of BirdNET+ 3.0.1 states a variable input
  length, so its window is `variable`. A model whose weights licence is not
  stated is kept in the registry with that value.
- Computes: the list of mismatches between `declared` and the registry entry,
  each with the source of the registry value; the list of skipped fields;
  the three licence fields, echoed with their `value`, `source`, `checked`
  and `note` and never compared, so no licence value changes the outcome (of
  a registry field these four keys are read and no other, and a `note` is
  text or `null`. Until the fourth external review a licence was echoed
  whole, with a check that it held JSON values only: a note of lists 600
  deep in 31 kB gave 6.6 MB of output, and one 100000 deep made `analyze`
  raise `RecursionError`. The row in `references/sources.md` is now marked
  `no`); a flag when more than one checkpoint
  version is listed; a note when the recording rate differs from the model
  input rate, which is the rate the entry states, or the declared one when no
  entry states a rate.
- Comparison: numbers must be equal, with no tolerance. Names, versions and
  label schemes are compared without regard to case and to the amount of
  spacing, and the registry words `not stated` and `variable` are recognized
  in the same way. Text is compared in one Unicode form, as in
  `pretraining-contamination-audit`, so that a label scheme with an accented
  letter does not differ from itself by the way the letter is written; added
  after the external review, with a row in `references/sources.md`.
  After the fourth external review the form in which text is compared is
  stated once, in `SKILL.md` and in the function `fold`: decomposed, without
  control and format characters (Unicode categories Cc and Cf), with white
  space of every kind as single spaces, case folded and decomposed again. It
  is a fixed point, which
  the tests check on generated text and on every code point. Checkpoint
  versions are compared in the same form. Text is blank when it holds no
  printable character other than a space.
  Changed after the fifth external review, which asked for a refusal where
  the helper had inferred. Every name is read once, by the one function
  `form`, in the form of `docs/skill-contract.md`, "Text": 1 to 1000
  characters that all show, with single spaces, in NFC. This holds for a
  model name, a version, a label scheme, a checkpoint version and, in a
  registry, a licence, a `source` and a `checked`. Any other text is
  malformed input, and the output carries the form. So the form in which
  names are matched no longer drops white space or control and format
  characters: it ignores case and nothing else, NFD(casefold(NFD(name))),
  and `fold` lost those steps. The registry words `not stated` and
  `variable` are recognized without case and in no other spelling. A
  `note` is free text, echoed as written. Checkpoint versions that differ
  in case only are one version; a reason names each once, in the first of
  its spellings by code point, and the versions in the order of their code
  points, where the spelling and the order were those of the list. The
  shipped registry and the file of the command are read by the strict
  reading of `docs/skill-contract.md`, "Helper". Two rows more in
  `references/sources.md` are marked `no`: the reading of the file and the
  naming of checkpoint versions. The row on blank text became the row on
  the form of a name.
  `checkpoint_versions` is not compared with `model.version`.
- `finding`: any mismatch; more than one checkpoint version.
- `undetermined`: the model or the exact version is not in the registry;
  `version` is not available, so only a family name is given; a contract field is
  not available in `declared`, or is `not stated` or `variable` in the registry
  entry. Each skipped comparison is listed. Without an entry all five are.
- `pass`: every contract field was compared and none mismatched, and
  `checkpoint_versions` is not available or lists one version.
- Registry rule: an entry is added only after its fields are read from the
  primary model page during implementation. A model whose page cannot be read
  is left out, not filled in from the research notes.
- The helper validates every entry of the registry, whichever model is
  looked up, so a registry with one malformed entry is malformed. Changed
  after the fourth external review, for the rule of `docs/skill-contract.md`
  that malformed input is malformed wherever it stands: the first version
  validated only the entry it looked up, beyond the name and the version of
  every entry, so one registry was accepted for one model and refused for
  another. The entries are held by their name and version as compared, so a
  lookup costs the same for any number of entries. The order of the entries
  changes no outcome. A test validates the whole shipped registry.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC.
  (2) A model, a version, a label scheme and a checkpoint version are matched
  by their look and without case: without joiners, and with each run of spaces
  as one space. A name written with a joiner or with two spaces is the model
  of the registry, two registry entries that differ only so are held more than
  once, and the output echoes the name as it was given. (3) `channels` and
  `embedding_size` are whole numbers that may be written 1.0 and 1024.0, in
  the declaration and in the registry, and are read and written as the whole
  number. (4) The command reads a file that starts with a byte order mark,
  which Windows tools write, as the file without it (RFC 8259, section 8.1,
  lets a reader do so). Before, such a file was `Input error`. (5)
  `references/sources.md` has a row marked `yes` for what was read in the
  Unicode Standard and its annexes and one for RFC 8259; the rule of the
  helper stays a row marked `no`.

**`pretraining-contamination-audit`**
- Input: `model`, `evaluation` (a non-empty list of `archive`, `catalog_id`,
  `uploaded` as `YYYY-MM-DD` or `null`), `training_sources` (a non-empty list of
  `archive` and `cutoff` as `YYYY-MM-DD` or `null`), optional `sources_complete`
  (true only when the model's documentation lists every training archive). The
  keys `uploaded` and `cutoff` are required and may be `null`.
- `model` is an object with `name` and an optional `version`, as in
  `model-input-contract-check`. Both are echoed and decide nothing. A
  `catalog_id` is non-empty text or a whole number; it is echoed and not
  compared, and the helper does not look for an item that is listed twice.
  `sources_complete` is `true`, `false` or `null`; anything else is malformed.
- Stated ranges, after the fourth external review: a whole-number
  `catalog_id` is from 0 to 1e15, the range of a count in
  `docs/skill-contract.md` (it is never computed with, but a larger one is
  not exact in the floats of other JSON readers, and no archive numbers
  below 0); a date is from `0001-01-01` to `9999-12-31`, the calendar that
  `datetime.date` reads.
- Names, after the fifth external review, which refuses where the fourth
  repaired: a model name, a version, an archive and a `catalog_id` given as
  text are names as `docs/skill-contract.md` has them under "Text", 1 to
  1000 characters that all show, with single spaces and none at the ends,
  read in NFC and given in NFC in the output; any other is malformed and
  nothing is trimmed. Until then a text was refused only when nothing in it
  showed, a name was echoed as written, and the key of an archive dropped
  tabs, no-break spaces and zero-width spaces, so one helper took for one
  archive what the next took for two. The key of an archive is made from
  the name in its form, by the steps below. The command refuses a key
  written twice (a source with two cutoffs had the second one) and a number
  that a float does not hold.
- Archive names are compared after lower-casing and removing spaces and
  punctuation. Changed after the external review: the first version kept the
  characters for which `str.isalnum` holds, which drops a combining mark, so
  `São` written with a combining tilde was another name than `São` written
  as one code point, and an evaluation item of that archive passed as
  `not-in-declared-sources`. Names are now compared as the Unicode caseless
  match, NFD(casefold(NFD(name))), and letters, marks and digits are kept.
  This needs `unicodedata`, which was added to the allowed imports in
  `tools/checks.py` and `docs/skill-contract.md`: it holds character data
  only. Changed after the third external review: the spaces and the
  punctuation were dropped after the last NFD, so two marks that a space had
  kept apart stood in the order written, and `a` with a circumflex, a space
  and a dot below was another name than the same letter with both marks
  together, which NFD writes dot first. The key is put in NFD once more
  after the characters are dropped. A name must hold a letter or a digit.
  Changed after the fourth external review: the case was folded before the
  characters were dropped, and folding turns the combining iota subscript
  U+0345 into a letter, so an alpha with a subscript and an acute was
  another name than the same letter with a space between the two marks, and
  an item of that archive passed. The order is now settled once, as
  `docs/skill-contract.md` gives it: NFD, drop every character that is not a
  letter, a mark or a digit, NFD, fold the case, NFD. The key of a key is
  that key, and the tests check this, the two Unicode forms, separators at
  any place and case by property, on generated names and on every character
  that normalization or case folding changes. Two consequences are stated in
  `SKILL.md`: a symbol that Unicode writes with a mark, such as U+0385,
  leaves the mark behind, and a name with an accent on a letter with an iota
  subscript can differ from the same name folded by a program that does not
  decompose it first.
  The same archive may be listed more than once in
  `training_sources`, for instance once per training set. This is not malformed.
  Every entry whose name matches is a matching source of the item, and all of them
  count, in any order.
- Computes: the class of each item and the count per class. The class is the first
  of these that applies, so every item has exactly one:
  1. `not-in-declared-sources`: there is no matching source and `sources_complete`
     is true;
  2. `unknown`: there is no matching source;
  3. `likely-seen`: `uploaded` is a date, and at least one matching source has a
     cutoff on or after it;
  4. `unknown`: `uploaded` is `null`, or at least one matching source has a `null`
     cutoff;
  5. `after-cutoff`: what remains, which is an upload date later than the cutoff of
     every matching source.
- `finding`: any `likely-seen` item.
- `undetermined`: no `likely-seen` item and at least one `unknown`.
- `pass`: every item is `after-cutoff` or `not-in-declared-sources`.
- Dates are accepted only as `YYYY-MM-DD`, checked with a pattern. A day that
  the calendar does not have, such as `2021-02-30`, is malformed too. A cutoff
  known only to the month is entered by the caller as the last day of that
  month.
- `reasons` has at most four entries, however long the list is: one for the
  `likely-seen` items and one for each cause of an `unknown` item (an archive
  that is not listed, a `null` upload date, a `null` cutoff). Each gives the
  number of items and names their archives. An item with a `null` upload date
  and a `null` cutoff is counted under the upload date.
- Order and cost, after the fourth external review. A reason named an
  archive as the first of its items wrote it and listed the archives in the
  order met; it now has the spelling that sorts first by code point and
  lists the archives in that order, so the outcome, the counts and the
  reasons are the same for every order of the rows, and `items` follows
  `evaluation`. The helper kept a list of the cutoffs of each archive and
  went through it for every item, which took 138 s for 80000 sources of one
  archive and 80000 items; it now keeps the latest cutoff of an archive and
  whether one is `null`, and the same input takes 2 s.
  After the fifth external review the spellings are compared as they are
  and put in quotes afterwards: in quotes a `"` is written as a backslash
  and a quote, so `A"x` stood after `ABx`, which it stands before. The
  output is less than 6 times the input, measured at n and 2n with archive
  names of 1000 characters of two bytes each, which the output writes as
  escapes of six bytes, once in the item and once in the reason.
- No source read states a rule for when a recording counts as seen. The
  classes, the month rule, the characters that a name keeps, the range of a
  `catalog_id`, what a name is, the spelling in a reason and what the
  command refuses are the helper's own, so the skill ships as
  `sources-pending`.
- The skill text states the limit plainly: an upload after the cutoff does not
  rule out the same recordist, site or a re-upload. It hands those to
  `data-leakage-audit`.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC. An
  archive is matched by its letters, marks and digits, as before, which
  already leaves out joiners and spaces of every kind: an archive written with
  a joiner or with two spaces is the archive of `training_sources`, and never
  a second one that would let an item pass. (2) A `catalog_id` is a whole
  number that may be written 1041.0, and is read and written as 1041. (3) The
  command reads a file that starts with a byte order mark, which Windows tools
  write, as the file without it (RFC 8259, section 8.1, lets a reader do so).
  Before, such a file was `Input error`. (4) `references/sources.md` has a row
  marked `yes` for what was read in the Unicode Standard and its annexes and
  one for RFC 8259; the rule of the helper stays a row marked `no`.

**`creative-commons-license-propagation`**
- Input: `records` (a non-empty list of `id`, `license`, `recordist`; `license`
  and `recordist` are required and may be `null`), `intended_use` (`commercial`,
  `modify`, `redistribute`, and optional `outbound_license`).
- An `id` is non-empty text or a whole number, and no two records share one. A
  licence, a recordist and an outbound licence are non-empty text when given.
  The three flags of `intended_use` are `true` or `false`; anything else is
  malformed. `outbound_license` is looked up only when `redistribute` is true.
- Text, ranges, order and cost, settled after the fourth external review:
  - Two identifiers are the same when they are the same whole number or the
    same text in NFC; a capital, a space, and 7 against "7" make another
    one. Until then the texts were compared as written, so one identifier in
    NFC and in NFD passed as two records. A whole-number `id` is from 0 to
    1e15, the range of a count in `docs/skill-contract.md`.
  - A licence must be ASCII; its letters are compared in lower case. Until
    then the text was case-folded, which turns the long s U+017F into `s`,
    so `CC BY-NC-ſA 4.0` was read as CC BY-NC-SA 4.0.
  - The strings of a reason are in the order of their code points, no longer
    in the order met: the whole output is the same for every order of the
    records.
- Settled again after the fifth external review, which refuses where the
  fourth repaired:
  - An `id` given as text, a licence, a recordist and an outbound licence
    are names as `docs/skill-contract.md` has them under "Text": 1 to 1000
    characters that all show, with single spaces and none at the ends, read
    in NFC and given in NFC in a reason. Any other is malformed and nothing
    is trimmed. The fourth review's two rules are gone with it: a text was
    blank when nothing in it showed, and the white space of a licence, of
    every Unicode kind, was brought to single spaces before it was read.
  - The strings of a reason are compared as they are and put in quotes
    afterwards (in quotes a `"` stood after the letters that it stands
    before), and what is wrong with a licence is listed as missing, not
    recognized and without a version.
  - The possessive group (`*+`) of the two patterns is gone, and so is the
    function that compared two versions by their place in a list. The group
    bounded the memory for a text of 400000 characters that is no licence,
    and a licence is now at most 1000 characters. The four versions are in
    order as text. The parser gives the same answer as before on 170336
    generated texts in the form of a name, 3441 of which are licences.
  - The command refuses a key written twice (a record with two licences had
    the second one) and a number that a float does not hold. The output is
    at most 3 times the input, measured at n and 2n.
- A licence is recognized as the abbreviation with its version (`CC BY-NC-SA
  4.0`, also with hyphens for the spaces) or as its address on
  creativecommons.org, with or without a scheme and starting at the two
  slashes at the latest, in any letter case. An address may end in `deed` or
  `legalcode` with a language: letters, in parts with one hyphen between
  them. Until the third external review the language was any run of letters
  and hyphens, so an address of CC0 that ended in `deed.---` was read as
  CC0 and passed; it is now not recognized, which is `undetermined`. The helper
  recognizes 25 values, the ones whose deeds were read: the six licences in the
  versions 2.0, 2.5, 3.0 and 4.0, and CC0 1.0. A version 1.0 licence, a ported
  licence, the Public Domain Mark and a licence outside Creative Commons are
  not recognized.
- Computes: licence counts by abbreviation and version; the number of records
  without a recognized licence; the combined conditions (attribution,
  non-commercial, no-derivatives, share-alike) over the recognized records; the
  list of conflicts with the intended use, each with its rule, the licence and
  the number of records.
- Compatibility is two explicit tables in the helper, both read in the Creative
  Commons FAQ: the adapter's licence chart (49 pairs of input licence and
  outbound licence, for modified copies that are shared) and the collection
  table (for unmodified copies that are shared). Anything not in a table is
  `undetermined`.
- Verified on creativecommons.org, and where the source says otherwise than the
  working statement, the source is followed:
  - no-derivatives conflicts when a modified version is redistributed, in every
    version; a modified version that is not redistributed conflicts in the
    versions before 4.0 only;
  - share-alike binds only when a modified version is redistributed; the
    outbound licence must then be the same licence in the same or a later
    version;
  - a non-commercial input conflicts with commercial use, also when nothing is
    modified or redistributed, and with a collection under BY, BY-SA or BY-ND;
  - for a modified copy of BY-NC material an outbound licence without NC is
    "technically permitted" and not recommended, and the same holds for BY
    material under CC0. This is not the conflict the working statement named.
    The helper reports it as a finding under a rule of its own,
    `outbound-not-recommended`;
  - records under BY-SA and records under BY-NC-SA in one modified,
    redistributed set conflict whatever the outbound licence is. Two versions
    of one share-alike licence do not;
  - attribution is due only when the material is redistributed.
- `finding`: any conflict from the tables, including a pair that is not
  recommended; attribution required and `recordist` is `null`.
- `undetermined`: a `null` licence; an unrecognized licence string or one
  without a version; a combination not in a table (an outbound licence that is
  not recognized or has no version, and a collection under CC0);
  redistribution with no `outbound_license` and a record whose licence limits
  the outbound licence: for modified copies every licence but CC0, because
  each other row of the chart has a cell that is not green, and for unmodified
  copies every licence with NC. The first version of the helper counted only
  the share-alike records and passed a BY-NC record that a declared CC BY
  would have turned into a finding.
- `pass`: every record is recognized and every condition is compatible with the
  intended use.
- Absence of a licence is never treated as permission.
- The skill text states that the helper reports conditions and conflicts and is
  not legal advice, and that whether clipping or resampling counts as an
  adaptation is a legal question it flags but does not decide.
- Nine rules are the helper's own and three statements on Xeno-canto rest on
  an archived copy of its terms, so the skill ships as `sources-pending`.
- Changed after the code review of phase 4, the last of this run. (1) A name.
  The one form of the fifth external review refused names that are correctly
  written and that programs write: a Persian name with U+200C, a Sinhala name
  with U+200D, a Japanese file name with U+3000 and a path with two spaces. A
  name is now 1 to 1000 characters in NFC, each of them a character that
  shows, a space (one of the 17 characters of General Category Zs, in any
  number) or a joiner (U+200C or U+200D), with no space and no joiner at
  either end. Any other text is malformed input, as before: one with a tab, a
  line end, a zero-width space, a soft hyphen, a variation selector or a
  character that is not drawn. The error names the first such character by its
  place and its code point. A name is written back as it was given, in NFC. A
  licence is read by its look, without joiners and with each run of spaces as
  one space, so `CC BY 4.0` copied with a no-break space or with two spaces is
  CC BY 4.0; a licence that is not recognized is listed as it was written. (2)
  Two identifiers given as text that differ only in joiners or in spaces are
  malformed input together, and the error shows both: the helper neither
  counts them as two records nor takes them for one record listed twice. (3)
  An `id` is a whole number that may be written 7.0, and is then the whole
  number 7: beside the id 7 it is listed twice. (4) The command reads a file
  that starts with a byte order mark, which Windows tools write, as the file
  without it (RFC 8259, section 8.1, lets a reader do so). Before, such a file
  was `Input error`. (5) `references/sources.md` has a row marked `yes` for
  what was read in the Unicode Standard and its annexes and one for RFC 8259;
  the rule of the helper stays a row marked `no`.

## What Goes Where

- **Implementation Steps**: the ten skills, their tests, the catalog update and
  cross-links, all in this repository.
- **Post-Completion**: review, scientific reading of the skills by someone with
  field data, and items left for later stages.

## Implementation Steps

### Task 1: Add the data-readiness category, the event format and the test module

**Files:**
- Modify: `tools/catalog.py`
- Modify: `tests/test_catalog.py`
- Create: `tests/test_input_checks.py`
- Modify: `docs/skill-contract.md`

- [x] write a test that `data-readiness` is an accepted category, that it
      renders after the three existing sections under the title "Data
      readiness" when a skill uses it, and that the title is absent when none
      does. Use invented skills, as `GeneratorTests` does, not the committed
      README, which gains the section in task 2
- [x] add the category to `CATEGORIES` in `tools/catalog.py` and its row to the
      category table in `docs/skill-contract.md`; `ContractTests` in
      `tests/test_checks.py` compares the two, so change both together
- [x] create `tests/test_input_checks.py` with the loader used by the existing
      suite (`runpy.run_path` on `scripts/analyze.py`) and an outcome assertion
      that calls `check_outcome(output)` from `tools/checks.py`
      ⚠️ this task asked for one module, and tasks 2 to 12 each list it under
      "Modify". It grew to 8949 lines, against 397 to 1008 for the other test
      modules, and the route audit had to be split over three readers. After
      the code-smell review the class of each skill, with its independent
      calculations, was moved unchanged to `tests/test_<skill>.py` (394 to
      1328 lines). `tests/test_input_checks.py` keeps the scaffold (`load`,
      `run`, `command`, the worked example, `InputCheckTests`, `EVENT_KEYS`,
      `REQUIRED_EVENT_KEYS`) and the three classes that hold for every skill,
      and `docs/skill-contract.md` names the layout. The suite finds the same
      471 tests before and after the move
- [x] add the shared event format to `docs/skill-contract.md` as its own `##`
      section at the end of the page. Do not put its table between
      `### Outcomes` and `### Worked example`: `ContractTests` reads every table
      row there as an outcome
- [x] run tests - must pass before task 2

### Task 2: Add `recorder-clock-alignment` (template pilot)

**Files:**
- Create: `skills/recorder-clock-alignment/SKILL.md`
- Create: `skills/recorder-clock-alignment/LICENSE`
- Create: `skills/recorder-clock-alignment/scripts/analyze.py`
- Create: `skills/recorder-clock-alignment/examples/input.json`
- Create: `skills/recorder-clock-alignment/examples/output.json`
- Create: `skills/recorder-clock-alignment/references/sources.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Modify: `docs/skill-contract.md`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify the least-squares line, its residuals and the residual RMS divisor
      against a primary statistics reference, and how recorder documentation
      states clock drift; record both in `references/sources.md`. Context
      sources: https://biodcase.github.io/challenge2026/task1 and
      https://opensoundscape.org/en/latest/
- [x] build the example from a chosen offset and drift with absolute timestamps,
      so the expected values are exact by construction; write
      `examples/input.json` and `examples/output.json` with the derivation in
      the test comment. Keep every time a whole number of seconds, for instance
      a drift of 1 s per 20000 s: a float cannot hold an epoch time with a
      fraction such as `.05` exactly, and the error shows in the drift
- [x] write tests: recovery of offset at the first event and of drift; `pass`
      within the limit; `finding` for a case whose residuals are derived by
      hand in the comment (a displaced pair does not have a residual equal to
      its displacement)
- [x] write tests: `undetermined` for two pairs, for zero time span and for
      `max_residual_s` both absent and `null`; precedence does not apply to this
      skill
- [x] write tests for malformed input: non-numeric times, a pair of the wrong
      length, an empty list
- [x] implement `scripts/analyze.py`
- [x] write `SKILL.md` to template 2; Related skills: `turn-taking-analysis`;
      Gotchas: acoustic sync events include travel time (about two thirds of a
      second per kilometre in water, to verify) and must be corrected first;
      three pairs barely reveal a mis-paired event; drift varies with
      temperature; the clock may reset after a power cycle; do not extrapolate
      beyond the span of the sync events
- [x] add the `tests/cases.json` entry with `outcome` as the compared key, run
      `python3 tools/catalog.py`
- [x] record anything awkward about the template in `docs/skill-contract.md`
      before starting the next skill
- [x] run tests - must pass before task 3

### Task 3: Add `tdoa-localization`

**Files:**
- Create: `skills/tdoa-localization/SKILL.md`
- Create: `skills/tdoa-localization/LICENSE`
- Create: `skills/tdoa-localization/scripts/analyze.py`
- Create: `skills/tdoa-localization/examples/input.json`
- Create: `skills/tdoa-localization/examples/output.json`
- Create: `skills/tdoa-localization/references/sources.md`
- Modify: `skills/recorder-clock-alignment/SKILL.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify the linear solution, the minimum number of sensors per dimension
      and the treatment of timing and sound-speed error from Wahlberg et al.
      2001 (https://doi.org/10.1121/1.1329619) and Spiesberger & Fristrup 1990
      (https://doi.org/10.1086/285035)
      ⚠️ neither paper could be read: the first is open only as an abstract,
      the second returned 403. The linear solution, the minimum and the pair
      bound were verified against Inamdar (2025, arXiv:2501.01076v2) and the
      OpenSoundscape source instead. The treatment of error is not verified,
      so its rows are `no` and the skill is `sources-pending`
- [x] build the example from a known source and an asymmetric sensor layout with
      integer distances, so arrival times and position are exact. Candidate to
      re-check: sensors at (3, 4), (-5, 12), (8, -15), (-24, -7) with the
      source at the origin, distances 5, 13, 17, 25
- [x] write tests: recovery of the position in 2-D and in 3-D; residuals near
      zero for consistent input; `pass` within both limits
- [x] write tests for the position shift by property and by independent
      recomputation in the test, not by hand: zero uncertainty gives zero
      shift, and the reported shift equals the largest of the recomputed ones
- [x] write tests: `finding` when one arrival is moved so a pair becomes
      impossible, naming the pair and returning no position; a source in line
      with a pair is not flagged; `finding` above each limit
- [x] write tests: `undetermined` for too few sensors, for collinear sensors,
      for a four-sensor rectangle with the source on a symmetry axis, and for
      an undeclared limit; precedence for two sensors with an impossible pair
- [x] write tests for malformed input: mixed 2-D and 3-D coordinates, an arrival
      for an unknown sensor, non-positive sound speed
- [x] implement `scripts/analyze.py` with a small pure-Python linear solver
- [x] write `SKILL.md`; Related skills: `recorder-clock-alignment`,
      `turn-taking-analysis`, `individual-identity-control`; Gotchas: sound
      speed varies with temperature in air and with depth in water; a 2-D
      solution is biased when source and sensors differ in depth or height;
      poor geometry outside the array; the same call must be identified on
      every sensor
- [x] add `tdoa-localization` to the Related skills of
      `recorder-clock-alignment`
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 4

### Task 4: Add `acoustic-units-and-calibration`

**Files:**
- Create: `skills/acoustic-units-and-calibration/SKILL.md`
- Create: `skills/acoustic-units-and-calibration/LICENSE`
- Create: `skills/acoustic-units-and-calibration/scripts/analyze.py`
- Create: `skills/acoustic-units-and-calibration/examples/input.json`
- Create: `skills/acoustic-units-and-calibration/examples/output.json`
- Create: `skills/acoustic-units-and-calibration/references/sources.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify from primary sources: the level equation from sensitivity, gain and
      ADC range, including how the full-scale voltage convention enters; the
      reference quantities for air and water for each of the three levels; the
      plausible sign of each sensitivity unit; the combination of
      uncertainties. Start from https://scikit-maad.github.io/spl.html and
      https://rtbecard.gitlab.io/papamv2/basic-use.html and trace each to the
      standard or paper it cites
      ⚠️ confirmed: the level equation and the full-scale convention
      (scikit-maad source; the PAMGuide code of Merchant et al. 2015, which
      scikit-maad cites; a Teledyne RESON hydrophone FAQ), the references in air
      and water for the three levels (ASA/ANSI terminology database, the open
      preview of ISO 18405:2017, Merchant et al. 2015 Table 2) and the root sum
      of squares (JCGM 100:2008). Not confirmed: no source read states a sign
      rule for a sensitivity, only negative examples, so that row is `no`.
      PAPAM cites no standard or paper. Appendix S1 of Merchant et al. 2015,
      which holds the equations, could not be opened; its main text was read.
      The skill is `sources-pending`
- [x] record which ISO 18405 definitions could be read in open form and which
      could not; mark unconfirmed rows `no`
      ⚠️ read in the open preview: the Introduction with Table 1 of reference
      values, and entries 3.1.1.1 to 3.1.3.9 (sound pressure, zero-to-peak and
      peak-to-peak sound pressure, mean-square sound pressure, sound exposure).
      Not read: clause 3.2 with the level definitions themselves; the ISO
      Online Browsing Platform answered 403. `references/sources.md` lists both
      and has a `no` row for clause 3.2
- [x] write the example and tests with round-number constants so each level is
      derivable by hand, one case in water and one in air, and one for each
      full-scale convention
- [x] write tests: `pass`; `finding` for an implausible sign, for clipped
      samples and for uncertainty above the limit
- [x] write tests: `undetermined` for each constant, window and band, absent and
      `null`, asserting that no level is returned; for `clipped_samples` absent
      and `null`; for an undeclared limit; precedence for clipped samples with a
      missing constant
- [x] write tests for malformed input: each case listed in the scope block,
      including an empty `uncertainties_db`, and an empty dict
- [x] implement `scripts/analyze.py`
- [x] write `SKILL.md`; Related skills: `bioacoustic-analysis`,
      `acoustic-noise-control`; Gotchas: mixing air and water references; a
      level without its window and band; frequency-dependent sensitivity;
      recorders that publish an end-to-end figure with a different sign
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 5

### Task 5: Add `annotation-format-conversion`

**Files:**
- Create: `skills/annotation-format-conversion/SKILL.md`
- Create: `skills/annotation-format-conversion/LICENSE`
- Create: `skills/annotation-format-conversion/scripts/analyze.py`
- Create: `skills/annotation-format-conversion/examples/input.json`
- Create: `skills/annotation-format-conversion/examples/output.json`
- Create: `skills/annotation-format-conversion/references/sources.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify column names, units, optional columns and view duplication for each
      format from its own documentation: Raven selection tables (start from
      https://www.ravensoundsoftware.com/knowledge-base/error-opening-selection-table/
      ), Audacity label export, including the absence of a header and the
      frequency line
      (https://manual.audacityteam.org/man/importing_and_exporting_labels.html
      ), BirdNET-Analyzer output
      (https://birdnet-team.github.io/BirdNET-Analyzer/stable/usage/cli.html );
      record the software version each description applies to
      ⚠️ confirmed. Raven: the knowledge-base article gives the seven default
      columns and the minimum of two; it has no date or version and still
      holds placeholder text. Units, one row per view and channel, the file
      measurements and the concatenation of a file sequence come from the
      Raven Pro 1.4 manual (2010); the header spelling `File Offset (s)` comes
      from Rraven 1.0.16 and from BirdNET-Analyzer. No description of what
      Raven Pro 1.5, 1.6 or Raven Workbench writes was found. Audacity: the
      manual page (development manual of 2026-09-02) and the export code,
      which also shows that -1 is an undefined frequency and that Audacity
      always writes a decimal point. BirdNET: the documentation page names the
      output formats and no column, so the columns were read in the code of
      v3.0.0 and v2.4.0. Not confirmed: which decimal separator Raven writes
      under a locale with a decimal comma. That row is `no`, and so are two
      rules of the helper that no source states (rows of one selection that
      disagree; a point without extent). The skill is `sources-pending`.
      After the review eight rows are `no`: five more rules of the helper (a
      start before 0; a frequency below 0; a low frequency above the high
      one; `source_files` against the files the table names; a header that
      holds a column twice). After the second review round nine are: the
      finding for a row that is longer than the header has a row of its own.
      After the fourth external review 19 of the 34 rows are `no`: the
      count is in the "Gotchas" of `SKILL.md`, and a test of the skill
      counts the rows of the table against it
      ⚠️ the sources changed the scope block above: Raven has no fixed label
      column, so `label_column` was added; BirdNET-Analyzer writes `Begin Path`
      and not `Begin File` in its Raven table, so both are read
- [x] write the example as a small invented Raven table with two views of the
      same selections, and derive the expected events by hand
- [x] write tests per format: Raven and BirdNET columns read by header in a
      shuffled order; Audacity read by position with and without the frequency
      line; BirdNET `score` and file carried into the event; `pass` for each, and
      for a table without frequencies when `sample_rate_hz` is `null`
- [x] write tests: collapsed Raven rows are counted without a finding; `finding`
      when collapsed rows disagree, for `start >= end`, for an event past the
      duration and for a frequency above half the sample rate
- [x] write tests: `undetermined` for a missing required column, for
      `source_files` above one without the two Raven columns, for a duration both
      absent and `null`, for a sample rate both absent and `null` when an event
      has a frequency, and for a table with only a header row; precedence for a
      bad event with a `null` duration
- [x] write tests for malformed input: unknown format, an empty and a blank
      `table`, a non-numeric time
- [x] implement `scripts/analyze.py` with one small reader per format
      ⚠️ the helper was 150 lines, at the limit (after the review it is 261
      lines; see the size criterion under Task 13). To stay there, the score of a
      Raven table written by BirdNET-Analyzer is not carried over and one
      duration serves every recording of a table; both are under
      Post-Completion
- [x] write `SKILL.md`; Related skills: `bird-vocalization-segmentation`,
      `birdnet-analysis`; Gotchas: cumulative against file-relative time;
      double counting across views; decimal commas from localized exports;
      Raven Pro being succeeded by Raven Workbench
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 6

### Task 6: Add `inter-annotator-agreement`

**Files:**
- Create: `skills/inter-annotator-agreement/SKILL.md`
- Create: `skills/inter-annotator-agreement/LICENSE`
- Create: `skills/inter-annotator-agreement/scripts/analyze.py`
- Create: `skills/inter-annotator-agreement/examples/input.json`
- Create: `skills/inter-annotator-agreement/examples/output.json`
- Create: `skills/inter-annotator-agreement/references/sources.md`
- Modify: `skills/annotation-format-conversion/SKILL.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify both coefficients against their sources: Cohen 1960
      (https://doi.org/10.1177/001316446002000104) and Hayes & Krippendorff
      2007 (https://doi.org/10.1080/19312450709336664) for the nominal alpha
      with missing data
      ⚠️ alpha is confirmed, but not where the plan expected. The publisher's
      page of Hayes & Krippendorff (2007) answered 403; the author manuscript
      on the site of the Annenberg School was read in full. It states no
      formula ("we do not provide mathematical details of the measures"). The
      formula, the rule for missing ratings and the nominal form were read in
      Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability", by
      the author of the coefficient
      ⚠️ Cohen (1960) could not be opened: the publisher's page answered 403,
      and OpenAlex and Semantic Scholar list no open copy. The kappa formula
      was read in Artstein & Poesio (2008), a peer-reviewed open survey that
      credits it to Cohen. The row for the 1960 paper itself is `no`, and so
      are three rules of the helper that no source states (alpha and kappa
      have no value when one label is all there is; the plain count behind
      the disagreeing pairs). The skill is `sources-pending`. After the
      fourth external review eight rows are `no`: the comparison of alpha
      with its minimum as the number in the result had a row since the
      first, and labels compared in NFC, the limit of 50 different labels on
      one item and the blank-text rule have one each
- [x] reproduce one published worked example for alpha if a source gives one,
      and compute a second small case exactly with `fractions` in the test
      ⚠️ four published alpha values are reproduced: 0.095, 0.692 and 0.743
      from Krippendorff (2011) and 0.4765 from Table 1 of Hayes & Krippendorff
      (2007), and two published kappa values from Artstein & Poesio (2008).
      The exact case is a pair-by-pair count in fractions over 60 small
      invented tables
- [x] write tests: the expected values; perfect agreement gives 1; alpha with a
      missing rating; Cohen's kappa is `null` with a reason for three raters
      and for incomplete data; items with one rating are dropped and counted
- [x] write tests: `pass` at the minimum; `finding` below it; `undetermined` for
      a single label value after dropping, for no remaining item and for an
      undeclared minimum
- [x] write tests for malformed input: rater lists of unequal length, one rater,
      an empty dict
- [x] implement `scripts/analyze.py`
      ⚠️ the scope block above was made precise: `minimum_alpha` must be above
      0 and at most 1; kappa is `null` also when both raters used one label;
      observed agreement and the disagreeing pairs each got a definition
- [x] write `SKILL.md`; Related skills: `annotation-format-conversion`,
      `sequence-grammar-analysis`, `vocal-repertoire-discovery`; Gotchas: kappa
      under skewed label prevalence; items from one recording are not
      independent; conventional cut-offs are conventions and must be declared
      by the caller
      ⚠️ the worked example has the outcome `finding`, so that it shows a
      reason and the disagreeing pairs
- [x] add `inter-annotator-agreement` to the Related skills of
      `annotation-format-conversion`
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 7

### Task 7: Add `detector-performance-evaluation`

**Files:**
- Create: `skills/detector-performance-evaluation/SKILL.md`
- Create: `skills/detector-performance-evaluation/LICENSE`
- Create: `skills/detector-performance-evaluation/scripts/analyze.py`
- Create: `skills/detector-performance-evaluation/examples/input.json`
- Create: `skills/detector-performance-evaluation/examples/output.json`
- Create: `skills/detector-performance-evaluation/references/sources.md`
- Modify: `skills/annotation-format-conversion/SKILL.md`
- Modify: `skills/inter-annotator-agreement/SKILL.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify from primary sources: event-based matching with onset and offset
      tolerances (Mesaros et al. 2016, https://doi.org/10.3390/app6060162); the
      matching rule and the definition of average precision the helper uses;
      the Wilson interval; the dependence of precision on prevalence (Knight et
      al. 2017, https://doi.org/10.5751/ACE-01114-120214)
      ⚠️ Mesaros et al. (2016) was read. It defines the event-based counts,
      the collar and the three metrics, and names no matching algorithm. Its
      toolbox sed_eval pairs events by bipartite matching without scores, and
      allows for the offset the larger of the collar and half the length of
      the reference event. The helper takes two fixed tolerances
      ⚠️ the matching rule was confirmed in the evaluation code of the COCO
      benchmark (score order with a stable sort, the free ground truth with
      the highest IoU, IoU at or above the threshold, recall over all ground
      truths), the IoU of two intervals in the DCASE few-shot bioacoustic
      evaluation code, and average precision as a step sum over the distinct
      scores in the scikit-learn documentation. The Wilson interval was read
      in the NIST/SEMATECH e-Handbook, section 7.2.4.1; Wilson (1927) was not
      opened
      ⚠️ Knight et al. (2017) was read in full (the article page answered 403,
      the publisher's PDF opened). It does not state that precision depends
      on prevalence. Saito and Rehmsmeier (2015) show it with a worked table
      and are the cited source. Knight et al. supply the synonym "positive
      predictive value", the rule to report the score threshold, and the
      rule to test on other data than the detector was built on
      ⚠️ six rows are `no`, so the skill is `sources-pending`: score-ordered
      matching under the onset and offset rule; which event wins among equal
      overlaps; F1 without a value; the two edge cases of average precision;
      the pooled average precision; intervals that are too narrow for events
      within one recording
- [x] write the example with about five events where every match can be checked
      by eye, and derive counts, precision, recall, F1 and average precision by
      hand; compute the Wilson limits exactly in the test
      ⚠️ the example has four reference events and five detections. The
      Wilson limits are not computed exactly: the normal quantile is
      irrational. The test computes them a second way, as the roots of the
      quadratic that inverts the test statistic, with the quantile found by
      bisection on `math.erf`, and both sides round to six decimals. The
      closed forms n / (n + z^2) and z^2 / (n + z^2) and the published NIST
      limit 0.09577 are checked as well
- [x] write tests: both matching methods; a reference event matched at most
      once; ties decided by start and then by end, in every order of the
      input (in input order until the fourth external review); events in
      different recordings or with
      different labels never match; results per label; counts per recording
- [x] write tests: `pass`; `finding` below a declared minimum, naming the label;
      recall zero with no detection above the threshold is a `finding` when a
      minimum recall is declared; precision zero with no reference events
      likewise
- [x] write tests: `undetermined` for a declared minimum whose metric is `null`,
      for an undeclared minimum, and for `reference` and `detections` both empty
      with both minimums declared; precedence for one label below its minimum and
      another with a `null` metric
- [x] write tests for malformed input: `start_s` not below `end_s`, a detection
      without `score`, an unknown matching method
- [x] implement `scripts/analyze.py`
      ⚠️ the scope block above was made precise: the ranges of the settings;
      IoU at or above the threshold; the overlap that ranks candidates under
      both methods; numbers read as decimal fractions; F1 and the edge cases
      of average precision; one step per distinct score; the pooled ranking;
      limits rounded to six decimals. The helper was 150 lines, the limit
      (after the review it is 239 lines; see the size criterion under Task
      13)
- [x] write `SKILL.md`; Related skills: `annotation-format-conversion`,
      `inter-annotator-agreement`, `birdnet-analysis`, `data-leakage-audit`;
      Gotchas: precision measured on a curated test set does not transfer to
      field prevalence; events cluster within recordings, so intervals are too
      narrow; a threshold tuned on the test set; a detector export already cut
      at a minimum confidence truncates the ranking
      ⚠️ the worked example has the outcome `finding`, so that it shows a
      reason that names a label
- [x] add `detector-performance-evaluation` to the Related skills of
      `annotation-format-conversion` and `inter-annotator-agreement`
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 8

### Task 8: Add `score-threshold-calibration`

**Files:**
- Create: `skills/score-threshold-calibration/SKILL.md`
- Create: `skills/score-threshold-calibration/LICENSE`
- Create: `skills/score-threshold-calibration/scripts/analyze.py`
- Create: `skills/score-threshold-calibration/examples/input.json`
- Create: `skills/score-threshold-calibration/examples/output.json`
- Create: `skills/score-threshold-calibration/references/sources.md`
- Modify: `skills/detector-performance-evaluation/SKILL.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] read Wood & Kahl 2024 (https://doi.org/10.1007/s10336-024-02144-5, author
      copy at
      https://connormwood.com/wp-content/uploads/2024/02/wood-kahl-2024-guidelines-for-birdnet-scores.pdf
      ) and record the regression, the predictor scale and the per-detection
      threshold exactly as published
      ⚠️ the author copy was read in full; the publisher's page answered 503,
      and the Supplementary Materials were not opened. The regression, the
      threshold and the preference for the logit scale are recorded as
      published. The paper names no number of detections to validate. Its
      forward equation for the confidence score has no minus sign in the
      exponent in the text of the copy read, while its back-transform and
      the BirdNET code agree with each other
      ⚠️ the paper gives no fitting method beyond R's `glm`. The likelihood,
      its gradient and the Newton step were read in Minka (2007), and the
      standard error and what R does under separation in the R source. That
      no finite fit exists under separation was read in Šinkovec et al.
      (2019) and on a teaching page of UCLA, whose two tables the tests use;
      Albert and Anderson (1984) was not opened. "The Elements of
      Statistical Learning" and three other sources could not be opened
      ⚠️ six rows are `no`, so the skill is `sources-pending`: the closed
      form for two score values; the rule for the sign of the slope;
      reversed separation as a finding; no threshold outside the validated
      scores; the settings of the iteration; a standard error that is too
      small for grouped detections. After the review seven rows are `no`:
      the slope is read at the nine decimals reported, which has a row of
      its own. After the fourth external review eleven are: no decision
      within 1e-20 of a limit, the range of a score, the largest depth of
      the settings and what makes a text blank were added by then
- [x] confirm in the BirdNET-Analyzer release notes which versions the published
      scale conversion applies to, and record it
      ⚠️ confirmed in the release notes of v2.0.0 ("Change how sensitivity
      works", under "Breaking"), in the documentation page on sensitivity
      and in the code at four tags. The published conversion describes the
      releases before 2.0.0, where sensitivity scales the curve; in v1.5.1
      the value in the formula is 2 minus the `--sensitivity` given. From
      2.0.0 on sensitivity shifts the curve. The analysis of v3.0.0 runs on
      the birdnet library, whose code was not read
- [x] write the example with two distinct score values, where the fit has a
      closed form (for instance one correct of four at one score and three of
      four at the other), and derive intercept, slope and threshold by hand
      ⚠️ the example has one correct of four at the score 0 and nine of ten
      at the score 3, with the target 0.75, so that the two scores carry
      unequal weights and the threshold is a whole number. The instance the
      plan names is a test of its own
- [x] write a property test for a fit on more than two score values: the
      residuals, and the residuals times the score, each sum to zero
- [x] write tests: `pass` with a threshold inside the range; the target already
      met at the lowest score; the model version and settings are echoed
- [x] write tests: `finding` for a negative slope, for reversed separation and
      for a target not reached, asserting that no threshold is returned;
      `undetermined` for one class, for identical scores, and for complete and
      quasi-complete separation in the expected direction
- [x] write tests for malformed input: an outcome that is not 0 or 1, a target
      outside the open interval from 0 to 1, a missing model version, an empty
      `validated`
- [x] implement `scripts/analyze.py`
      ⚠️ the scope block above was made precise: the types of the model keys;
      a confidence score outside 0 to 1 is malformed; the fitted numbers are
      rounded to nine decimals; the sign of the slope is decided exactly; an
      iteration that does not converge is `undetermined`; the key that says
      the target is met at the lowest score. The helper was 150 lines, the
      limit (after the review it is 189 lines; see the size criterion under
      Task 13;
      the review also replaced the exact rule for the sign of the slope by the
      slope rounded to nine decimals, as the scope block says)
- [x] write `SKILL.md`; Related skills: `detector-performance-evaluation`,
      `birdnet-analysis`, `perch-embeddings`; Gotchas: a threshold belongs to
      one species, one model version and one set of settings; no published
      minimum validation sample exists, so read the slope's standard error;
      verified detections drawn only from high scores bias the fit; scores
      supplied on another scale give another model
      ⚠️ the gotcha on high scores is worded otherwise. No source read says
      that such a sample biases the fit. The paper says to sample the full
      range of scores, and the skill says that a sample of high scores
      leaves the fit without the scores where incorrect detections turn
      into correct ones
- [x] add `score-threshold-calibration` to the Related skills of
      `detector-performance-evaluation`
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 9

### Task 9: Add `model-input-contract-check`

**Files:**
- Create: `skills/model-input-contract-check/SKILL.md`
- Create: `skills/model-input-contract-check/LICENSE`
- Create: `skills/model-input-contract-check/scripts/analyze.py`
- Create: `skills/model-input-contract-check/examples/input.json`
- Create: `skills/model-input-contract-check/examples/output.json`
- Create: `skills/model-input-contract-check/references/sources.md`
- Create: `skills/model-input-contract-check/references/model-registry.json`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] read each candidate model's primary page and fill one registry entry per
      full version: BirdNET acoustic models
      (https://birdnet-team.github.io/BirdNET-Analyzer/stable/models.html ),
      Perch 2.0 (https://arxiv.org/html/2508.04665v2 and its model card), and
      the multispecies whale model from its own model page; leave out any
      model whose page cannot be read
      ⚠️ four entries, all pages read on 2026-12-25: BirdNET 2.4, BirdNET+
      3.0.1 (which BirdNET-Analyzer calls BirdNET 3.0), Perch 2.0 and
      multispecies-whale 2. No model was left out. The two Kaggle pages show
      their text only in a browser, where they were read; the page of the
      Kaggle variation `perch_v2_cpu` was not read. For the BirdNET models the
      Zenodo records of the model files were read as well, and for BirdNET+
      the repository its record names
      ⚠️ the sources changed the scope block above. The record of BirdNET+
      3.0.1 states "Mono audio at 32 kHz, variable length", and that some of
      its files take exactly 3 s, so its window is neither a number nor "not
      stated": the registry value `variable` was added. The pages of BirdNET
      2.4 state no number of channels, and those of BirdNET 2.4 and of the
      whale model name no label scheme; these fields are `not stated`, so
      neither model can reach `pass` with the shipped registry
- [x] record three licence fields per entry, using `not stated` and
      `primary sources conflict` where that is what the sources show
      ⚠️ the weights licence of BirdNET 2.4 is `primary sources conflict`:
      the documentation and the README of BirdNET-Analyzer say CC BY-NC-SA
      4.0, the Zenodo record of the model files says CC BY-NC 4.0. No page
      of any of the four models states a licence for the training data. The
      code licence is that of the software the model page names for running
      the model; the whale model page names none
- [x] write a schema test for the shipped registry: every entry has a full
      version, every field has a value, a source URL beginning with `https://`
      and a date checked
- [x] write the example with an invented registry passed in `registry` and one
      deliberate mismatch, so the example does not change when real entries do
- [x] write tests with the invented registry: `pass`, also when the weights
      licence is `not stated`; `finding` for each kind of mismatch and for mixed
      checkpoints; the licence fields are echoed; the resampling note
- [x] write tests: `undetermined` for an unknown model, an unknown version, a
      family name with `version` both absent and `null`, a contract field both
      absent and `null` in `declared`, and a contract field that is `not stated`
      in the registry entry; precedence for a mismatch with a `null` field
- [x] write tests for malformed input: a missing `model`, a `model` without
      `name`, a non-numeric sample rate, an empty `checkpoint_versions`, a
      looked-up registry entry that lacks a field
- [x] implement `scripts/analyze.py`; it reads the registry next to the skill
      unless the input supplies one
      ⚠️ the helper was 148 lines (after the review it is 179 lines; see the
      size criterion under Task 13).
      It finds the registry from its own location,
      so it runs from any directory. The scope block above was made precise:
      the comparison rules, the rate the resampling note uses, the list of
      skipped fields, and licences echoed whole with their source (with
      four stated keys since the fourth external review)
- [x] write `SKILL.md` with the registry date stated and the instruction to
      re-check the model page when the registry is older than the model's
      latest release; Related skills: `birdnet-analysis`, `perch-embeddings`;
      Gotchas: silent resampling by a wrapper; a model card whose example code
      loads a different checkpoint; the licence of code against the licence of
      weights
      ⚠️ the gotcha on example code is worded otherwise. No page read has
      example code that loads another checkpoint than the page describes.
      The Perch page describes two variations and two versions, and its
      examples pick one by a name or a handle, so the skill says that the
      loading call decides which files run. A gotcha on model pages that
      contradict themselves was added from two cases that were read
      ⚠️ four rows are `no`, so the skill is `sources-pending`: the rules of
      the comparison; `not stated` and `variable` leading to `undetermined`;
      the note on resampling; mixed checkpoints as a finding for every
      model, which the source read states for BirdNET 2.4 and 3.0 only.
      After the fourth external review eight are: the range of each number,
      what makes a text blank, the four keys of a registry field that are
      read, and the check of every entry
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 10

### Task 10: Add `pretraining-contamination-audit`

**Files:**
- Create: `skills/pretraining-contamination-audit/SKILL.md`
- Create: `skills/pretraining-contamination-audit/LICENSE`
- Create: `skills/pretraining-contamination-audit/scripts/analyze.py`
- Create: `skills/pretraining-contamination-audit/examples/input.json`
- Create: `skills/pretraining-contamination-audit/examples/output.json`
- Create: `skills/pretraining-contamination-audit/references/sources.md`
- Modify: `skills/model-input-contract-check/SKILL.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] read what each model states about its training archives and data cutoffs:
      https://zenodo.org/records/24362980 and
      https://arxiv.org/html/2508.04665v2 ; record the statements and where they
      are silent
      ⚠️ both were read on 2026-12-25, the record through the Zenodo API and
      the paper as HTML. The BirdNET+ 3.0.1 record gives a day for each of
      five public archives and adds non-public collections that it does not
      name, so its list is not complete. The Perch 2.0 paper names four
      datasets, gives a month for three of them and no date for FSD50K.
      Neither says whether the recordings of its evaluation sets were kept
      out of training. Two more pages were read for the gotchas: the Zenodo
      record of BirdNET 2.4, which names no training archive and no date,
      and the Xeno-canto API page, which defines `uploaded` apart from the
      day of recording
      ⚠️ four rows are `no`, so the skill is `sources-pending`: the rule that
      an upload on or before a cutoff is `likely-seen`; a month entered as
      its last day; what a `null` date and an unlisted archive lead to; the
      comparison of archive names. After the fourth external review nine
      rows are `no`: the mark that is written after a space had a row since
      the third, and the symbol that leaves its mark, the range of a
      whole-number `catalog_id`, the blank-text rule and the spelling of an
      archive in a reason have one each
- [x] write the example with four invented items, one per class
- [x] write tests: each of the four classes; an upload date equal to the cutoff
      counts as `likely-seen`; archive names that differ only in case or
      punctuation match; counts per class
      ⚠️ a further test compares the helper with an independent calculation
      on date objects over every combination of an upload date and up to
      three sources of an archive
- [x] write tests for an archive listed twice under two spellings, each in both
      orders of the list: cutoffs before and after the upload date give
      `likely-seen`; a cutoff before it and a `null` cutoff give `unknown`; a
      cutoff after it and a `null` cutoff give `likely-seen`; two cutoffs before it
      give `after-cutoff`
- [x] write tests: `pass` only when every item is cleared; `finding` with one
      `likely-seen` item; `undetermined` when an archive is not among the
      declared sources and `sources_complete` is false, absent or `null`, when an
      item with a matching source has a `null` upload date, and when a matching
      source has a `null` cutoff and no matching cutoff is on or after the upload
      date; precedence for one `likely-seen` and one `unknown`
- [x] write tests for malformed input: a date that is not `YYYY-MM-DD` (including
      `20210701`), a missing archive, an empty evaluation list, an empty
      `training_sources`
- [x] implement `scripts/analyze.py`
      ⚠️ the helper is 130 lines. The scope block above was made precise: the
      form of `model` and of `catalog_id`; a day the calendar does not have;
      an archive name without a letter or a digit; the reasons, one for each
      cause and not one for each item
- [x] write `SKILL.md`; Related skills: `model-input-contract-check`,
      `data-leakage-audit`, `perch-embeddings`; Gotchas: re-uploads and
      mirrors; the same recordist or site after the cutoff; models that publish
      no cutoff; an incomplete source list
      ⚠️ the skill text states what the two sources say about BirdNET+ 3.0.1
      and Perch 2.0, with the date they were read, so that a caller can fill
      in `training_sources` for them. The gotcha on mirrors rests on one case
      that was read: the Perch paper took its iNaturalist recordings from
      GBIF. No source read describes a re-upload, so that gotcha states only
      what follows from the rule
      ⚠️ the worked example has the outcome `finding`, so that it shows a
      reason for a `likely-seen` and for an `unknown` item
- [x] add `pretraining-contamination-audit` to the Related skills of
      `model-input-contract-check`
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 11

### Task 11: Add `creative-commons-license-propagation`

**Files:**
- Create: `skills/creative-commons-license-propagation/SKILL.md`
- Create: `skills/creative-commons-license-propagation/LICENSE`
- Create: `skills/creative-commons-license-propagation/scripts/analyze.py`
- Create: `skills/creative-commons-license-propagation/examples/input.json`
- Create: `skills/creative-commons-license-propagation/examples/output.json`
- Create: `skills/creative-commons-license-propagation/references/sources.md`
- Modify: `skills/pretraining-contamination-audit/SKILL.md`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] verify on creativecommons.org each working statement in the scope block,
      the conditions of each licence and version the table will hold, and the
      distinction between a collection and an adaptation; read the archive
      terms at https://xeno-canto.org/about/terms ; record one row per rule the
      table encodes
      ⚠️ read on 2026-12-25: the FAQ of Creative Commons, with its two tables
      and its chart of material that can be remixed (a picture); the page
      "Compatible Licenses"; the wiki page "License Versions"; the deeds of
      the 24 licences in the versions 2.0 to 4.0 and of CC0 1.0; and the
      clauses of the legal code that state a rule. Not read: version 1.0, the
      ported licences, the legal code of CC0 beyond its headings
      ⚠️ the sources changed the scope block above. A modified copy of BY-NC
      material under a licence without NC is "technically permitted" and not
      recommended, so it is not the conflict the working statement named; the
      helper reports it under a rule of its own. No-derivatives material of a
      version before 4.0 may not be modified even when the result is not
      shared. Attribution is due only when the material is shared. The FAQ
      has a second table, for collections, which the helper holds as well
      ⚠️ the Xeno-canto terms could not be opened: the page answered one
      automated request with a check that the visitor is not a bot and the
      other with "Access Denied". The check was not worked around. The terms
      were read in the copy that the Wayback Machine made on 2026-03-03, and
      their three rows are `no`. That copy does not say that an uploader can
      change the licence of a published recording
      ⚠️ seven rows are `no`, so the skill is `sources-pending`: the three on
      Xeno-canto, and four rules that no source states (a pair that is not
      recommended is a finding; a shared record without a recordist is a
      finding; a missing or unrecognized licence is `undetermined`; the
      spellings that are accepted). After the review eight rows are `no`:
      the rule for records that were not checked because no outbound licence
      is declared has a row of its own. After the fourth external review
      eleven are: which identifiers are the same, the blank-text rule and
      the order of the strings in a reason have one each
- [x] write the example as an invented manifest with four recognized licences
      and no unlicensed record, so its outcome is a single finding
      ⚠️ six records under four licences, clipped and released under
      CC BY-NC-SA 4.0; the record under CC BY-NC-ND 4.0 is the one conflict
- [x] write tests: licence strings in the identifier form and in the URL form
      normalize to the same value; versions are kept apart; a public-domain
      dedication carries no conditions; combined conditions; `pass`
- [x] write tests: `finding` for each verified conflict and for required
      attribution with a `null` recordist
      ⚠️ the tests run all 49 cells of the adapter's licence chart and the
      whole collection table against a copy written out from the page, and a
      further test compares the helper with an independent reading of the
      sources over every licence, use and outbound licence (5200 cases)
- [x] write tests: `undetermined` for a `null` licence, an unrecognized string,
      a string without a version, a combination not in the table, and
      share-alike with no outbound licence, absent and `null`; precedence for a conflict
      together with a `null` licence
- [x] write tests for malformed input: an empty `records`, duplicate record
      identifiers, a record without the `license` key, a missing `intended_use`
- [x] implement `scripts/analyze.py`
      ⚠️ the helper was 149 lines (after the review it is 214 lines, and 230
      after the fourth external review; see the size criterion under Task 13).
      To stay within the limit the reasons are
      short and the chart of material that can be remixed is left out; it is
      under Post-Completion
- [x] write `SKILL.md` with the not-legal-advice statement; Related skills:
      `pretraining-contamination-audit`, `data-leakage-audit`,
      `scientific-claim-audit`; Gotchas: the licence is set per recording and
      the uploader can change it; a mirror that drops the licence; attribution
      lists for large derived sets
      ⚠️ the gotcha on a changed licence is worded otherwise. The terms read
      do not say that an uploader can change it. The FAQ says that a licence
      cannot be taken back from a copy and that a licensor may stop offering
      it, so the skill says to keep the licence string and the day it was read
      ⚠️ the worked example has the outcome `finding`, as the task asks
- [x] add `creative-commons-license-propagation` to the Related skills of
      `pretraining-contamination-audit`
- [x] add the `tests/cases.json` entry, run `python3 tools/catalog.py`
- [x] run tests - must pass before task 12

### Task 12: Link the new skills from the existing ones

**Files:**
- Modify: `tests/test_checks.py`
- Modify: `skills/turn-taking-analysis/SKILL.md`
- Modify: `skills/birdnet-analysis/SKILL.md`
- Modify: `skills/perch-embeddings/SKILL.md`
- Modify: `skills/data-leakage-audit/SKILL.md`
- Modify: `skills/bioacoustic-analysis/SKILL.md`
- Modify: `skills/sequence-grammar-analysis/SKILL.md`
- Modify: `skills/bird-vocalization-segmentation/SKILL.md`
- Modify: `README.md` (the whale example; the tables are generated)
- Regenerate: `skills/catalog.json`

- [x] write a test that every skill in the `data-readiness` category is named in
      the description or the Related skills section of at least one other
      skill; run it and see it fail for `acoustic-units-and-calibration`, which
      no skill names yet
- [x] write a test that each of the seven existing skills listed above names the
      new skill given here in its description; run it and see it fail
- [x] add a pointer to each description, keeping the pointers it already has and
      joining the new one with ` or `:
      `turn-taking-analysis` to `recorder-clock-alignment`;
      `birdnet-analysis` to `score-threshold-calibration`;
      `perch-embeddings` to `model-input-contract-check`;
      `data-leakage-audit` to `pretraining-contamination-audit`;
      `bioacoustic-analysis` to `acoustic-units-and-calibration`;
      `sequence-grammar-analysis` to `inter-annotator-agreement`;
      `bird-vocalization-segmentation` to `annotation-format-conversion`
- [x] keep every description within 400 characters: shorten the trigger phrases or
      the existing case text to make room, and leave the summary (the text before
      ` Use when `) unchanged. After stage 1a the descriptions leave this many
      characters for the new case text, after ` or  (use <new skill>)` is added:
      `perch-embeddings` -21, `birdnet-analysis` -17, `turn-taking-analysis` -10,
      `sequence-grammar-analysis` 4, `bird-vocalization-segmentation` 10,
      `data-leakage-audit` 12, `bioacoustic-analysis` 36. At least the first five
      need shortening
- [x] change frontmatter only in those seven skills
- [x] in the README whale example, link "synchronizing" and "assigning callers"
      to the two skills that now do those steps
      (changed after the review: `tdoa-localization` needs four sensors in
      2-D and gives a position, not a caller, so "assigning callers" is no
      longer its link. A sentence of its own says that a larger array can
      locate the source of a click)
- [x] run `python3 tools/catalog.py`
- [x] run tests - must pass before task 13

### Task 13: Verify acceptance criteria

- [x] `skills/catalog.json` lists 37 skills and the README headline says 37
      (37 entries, 37 skill directories, ten in `data-readiness`;
      `python3 tools/catalog.py` leaves both files unchanged)
- [x] each of the ten helpers runs from its own directory with
      `python3 -I scripts/analyze.py examples/input.json` and prints the
      committed `examples/output.json` (exit 0 and output identical byte for
      byte, for all ten)
- [x] each of the ten skills has a test for `pass`, `finding`, `undetermined`
      and malformed input, and a precedence test wherever its scope block allows
      both a finding and an undetermined check (seven skills have a precedence
      test that asserts `finding` and names both reasons. Three had none,
      because no input could give both: `recorder-clock-alignment`,
      `inter-annotator-agreement` and `score-threshold-calibration`. This was
      checked in each helper, and the test module says so at each class.
      After the external review `recorder-clock-alignment` has one too: its
      finding for a clock that does not advance needs no limit)
- [x] every expected number in the tests carries a comment naming its route: by
      hand, published example, or independent calculation (all of
      `tests/test_input_checks.py` was read. 81 comments were added or reworded
      where a number had no route or the route was not named, one comment that
      contradicted its assertion was corrected, and one assertion now names a
      fourth reason it only counted before. Not counted as expected numbers:
      the number of reasons where the test names each reason, exit codes, and
      the form checks of the helper methods)
- [x] no helper exceeds 150 lines, or the excess and the reason are recorded in
      this plan (before the review: 118 to 150 lines, four helpers at 150.
      After the review seven helpers are above 150. The review found that the
      limit had been met by compressing code and by leaving checks out, and
      its fixes take the lines they need. Every helper also gained up to
      eight lines for the command block, which now catches the seven
      exceptions that the 27 older helpers catch, so that a file that cannot
      be read or decoded gives `Input error` and not a traceback. The second
      external review added one line to each: the block also catches the
      `RecursionError` that Python raises for JSON nested deeper than it
      reads (about 1000 levels on Python 3.11, about 10000 on 3.13), which
      ended in a traceback. The older helpers do not catch it and are not
      changed on this branch; that is left as a follow-up.
      The code-smell review then asked for names in place of positions, for
      reading split from computing and for one statement for each unrelated
      name. Those changes leave every output as it was (compared on 4201
      saved inputs for each helper, on Python 3.11 and 3.13) and add lines:
      a named tuple, a function with its docstring and a tuple with one item
      on a line each take more room than the packed form they replace.
      The fourth external review was answered by rule and not by input:
      `docs/skill-contract.md` gained the sections "Numeric ranges", "Text",
      "Order" and "Cost", and every helper states the range of each number
      it reads, has one function for each kind of text it compares, decides
      nothing by the place of a row, and bounds what would cost more than
      the size of its input. Two helpers are shorter after it
      (`recorder-clock-alignment` and `acoustic-units-and-calibration`,
      where the stated ranges took the place of arithmetic for numbers
      beyond a float) and eight are longer, most of all
      `annotation-format-conversion`, which now holds the rule for the
      recording of a row and the forms of a cell, a name and a header.
      Eight helpers were then above 150 lines. No range, form or bound has a
      source: each is a row marked `no` in the sources of its skill.
      The fifth external review was answered by refusing and not by
      inferring. Every helper gained 12 lines: the command block reads its
      file with `load`, which refuses a key that an object holds twice and
      a number that a float does not hold (findings on a repeated key in
      `arrivals_s` and on `-1e-400`), and `json.loads` alone could not be
      made to do that in fewer. Eight helpers gained 3 more for the set
      `UNSEEN`, which the fixer's own pass found missing from the name
      form. Against that, the rules of the helpers lost lines: a name has
      one strict form in place of a form for comparing and a text for
      writing, the four-step rule for the recording of a Raven row is one
      that refuses, and what a helper repaired it now refuses. Nine helpers
      are above 150 lines, and `recorder-clock-alignment` is 145.
      The code review of phase 4, the last of this run, found that the one
      form of a name refused names that are correctly written. Eight helpers
      gained 7 lines for the form that admits a space of any kind and a joiner
      inside a name and names the character at fault, and five of them 10 more
      for `apart`, which refuses two names that a reader cannot tell apart.
      `annotation-format-conversion` gained 45, about half of them for the 20
      reasons of each kind in place of 20 of all. `recorder-clock-alignment`
      changed in one word, the codec that reads a byte order mark, and stays
      at 145. The sizes below are the sizes after it, with the lines it added
      and why.
      - `recorder-clock-alignment`: 145. 12 lines from the fifth external
        review, all in the command block, which is the same in the ten
        helpers of this stage: the function `load`, which refuses a key
        twice and a number that a float does not hold, and the tuple of
        the exceptions that the command reports, less the list of them in
        the `except`. `analyze` is unchanged. Before that 133, 3 lines
        fewer after the fourth
        external review: the stated range of a time, with the comment that
        shows the bound, takes the place of the root of the variance scaled
        by a power of 4 and of the check for a number beyond a float.
        Before that 136. 6 lines from the third external
        review: the residual of each pair in the output, and the root of
        the variance taken after it is scaled by a power of 4, with its
        comment. Before that 130: 6 lines more: the comment on reading
        a time as the decimal that was written. 5 lines from the external
        review: the finding for a drift of -1000000 ppm or below.
      - `inter-annotator-agreement`: 184, 34 over. 19 lines from the code
        review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point);
        10 for `apart`, which refuses two names that differ only in joiners or
        in spaces; and 2 for its calls, on the raters and on the labels.
        Before that 165:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 162: 12 lines from the fifth
        external review: the command block reads JSON with a function that
        refuses a key written twice and a number that a float does not
        hold, 12 lines that every helper of this kind carries; the name
        form and the count of raters in that form took the lines of the
        blank-text check and of the function that read the minimum.
        Before that 150. 14 lines from the fourth external
        review: the ratings are checked for blank text by the contract's
        rule and put in NFC as they are read, and an item with more than 50
        different labels is refused, with the constant and its comment.
        Before that 136, as before but for that line. The
        second external review changed how the label counts are added up
        (in place, where a sum of counters copied them for each item: 5 s
        for 8000 items with labels of their own, now 0.02 s), in as many
        lines.
      - `pretraining-contamination-audit`: 186, 36 over. 8 lines from the code
        review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point);
        and 1 that reads a `catalog_id` written 1041.0 as the whole number.
        Before that 178:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 175: 12 lines from the
        fifth external review: the command block reads JSON with a function
        that refuses a key written twice and a number that a float does not
        hold, 12 lines that every helper of this kind carries; the name
        form took the lines of the blank-text check, and the count of each
        reason is now the number of names kept for it, where a second table
        held it.
        Before that 163, 13 over. 13 lines from the
        fourth external review: the latest cutoff of each archive is kept in
        place of a list that every item went through, a whole-number
        `catalog_id` has a range with its message, blank text has the
        contract's rule, the docstring of the name key gives the order of
        its steps and why, and a reason takes the spelling of an archive
        that sorts first. Before that 150: 1 line from the third
        external review: the docstring says that a name is normalized once
        more after its separators are dropped. Before that 149: 9 lines
        from the external
        review: archive names are normalized before they are compared, with a
        docstring that says how.
      - `model-input-contract-check`: 221, 71 over. 7 lines from the code
        review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point).
        The match by the look and the whole number written 1.0 took no line.
        Before that 214:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 211: 11 lines from the
        fifth external review: the command block reads JSON with a function
        that refuses a key written twice and a number that a float does not
        hold, 12 lines that every helper of this kind carries. Without them
        the helper is one line shorter than before: the name form took the
        lines of the blank-text check, `fold` lost the steps that dropped
        white space and control and format characters, with their table,
        and a registry field is read by a function that returns the four
        keys it echoes.
        Before that 200, 50 over. 5 lines from the
        fourth external review: every entry of the registry is checked in a
        function of its own, which the contract's rule on order asks for,
        the largest value of each number has a table, and the characters
        that the comparison drops have a name. The check that
        the licences hold JSON values only went, with `import math` and a
        function of one line. Before that 195: 15 lines from the
        external review: the check that the licences hold JSON values only,
        and text compared in one Unicode form, with a docstring. Before that
        179: The command block; a
        repeated name and version is found over all entries of the registry,
        whichever model is looked up; a registry value that stands for no
        value is recognized without regard to case and spacing; plain `if`
        statements where a check had an empty message. 12 lines from the
        smell review: the numeric fields have a name, a field that was not
        declared and a field the registry does not state have a branch each,
        and the messages are named as messages.
      - `score-threshold-calibration`: 349, 199 over. 8 lines from the code
        review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point);
        and 1 for an outcome written 1.0 or 0.0. Before that 341:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 338: 18 lines from the
        fifth external review: 12 are the function with which the command
        block reads JSON, which refuses a key written twice and a number
        that a float does not hold and which every helper of this kind
        carries; the other 6 are the name form, which is longer than the
        blank-text check it replaced, and the resolution of the fit, which
        is one test, one reason and a comment on the constant it shares
        with the decisions. A slope below the resolution could not be
        refused in fewer lines: the fit has to be made before its slope can
        be compared with the limit.
        Before that 320, 170 over. 7 lines from the
        fourth external review: the largest depth of the echoed settings,
        counted level by level without recursion, with its constant and
        comment, and the target read by its own check. The range of a score
        took the place of the refusal of a whole number above 2**53 line
        for line, and removed no arithmetic: a score has no smallest size,
        so the fit still meets scores that are too close for it. The
        function for a probability in floats went: the one probability
        that a reason gives is worked out in decimals. Before
        that 313: 3 lines from the
        third external review: the refusal of a whole-number score above
        2**53, with its comment. A stated limit took those 3 lines; a fit
        that carries whole numbers of any size beside floats would have
        taken a second number type through `number`, `fit` and the
        threshold. Before that 310: 70 lines from the
        second external review: the fit in decimal arithmetic, with the
        log-likelihood, the Newton step and the standard error in one
        function with its docstring; the limits, the band and the five
        reasons as named constants with their comments; the log odds of a
        fraction; and the function that chooses the threshold among three
        numbers and tests each as it is printed. Before that 239: 50 lines
        from the external review: the Newton steps became a function of
        their own, so that the fit can first turn the scores into standard
        scores in fractions and then turn the coefficients back, with a
        docstring that says why; the sign of the slope from the two mean
        scores; and the rule that keeps the rounded threshold from changing
        which validated detections it selects. Before that 189: The command
        block; the
        test of convergence on the full Newton step, in a function of its
        own; the guard against a fit that is not finite; the threshold
        compared with the lowest and the highest validated score at nine
        decimals. 12 lines from the smell review: the nine decimals have a
        name, the names that five-fold assignments packed stand on lines of
        their own, and the output is built by key. 7 lines for the check
        that `model.settings` holds JSON values only.
      - `acoustic-units-and-calibration`: 232, 82 over. 1 line from the code
        review of phase 4: `clipped_samples` written 3.0 is read as the whole
        number 3. Before that 231:
        11 lines from the
        fifth external review, all of them in the end that the ten helpers
        share: `load`, which refuses a key held twice and a number that a
        float does not hold, the tuple of errors, and the command block,
        30 lines where the block had 19. The 201 lines before it are 201
        still: -0.0 is turned into 0.0 on the line that returns a number.
        Before that 220: 2 lines fewer after
        the fourth external review: the table of ranges has 7 rows where it
        had 2, and the levels are worked out in fractions with a logarithm
        of 100 digits, in 12 more lines; the checks for a number or a level
        beyond a float and the handling of `OverflowError` are gone, and the
        named tuple is built in two lines where it had one line for a field.
        Before that 222: 18 lines from the
        external review: the combined uncertainty and its comparison with the
        limit are worked out in fractions, in a function with its docstring.
        Before that 203: The command block, and
        a docstring that says a sensitivity in mV/Pa is not screened for its
        sign. 44 lines from the smell review: `analyze` was one function of
        79 lines and is now `read_input`, `sound_levels` and `analyze`; the
        validated input is a named tuple of fourteen fields; a range rule is
        a text with its test and
        no longer a word that a misspelling would switch off; the command
        block prints inside the `try`.
      - `tdoa-localization`: 331, 181 over. 18 lines from the code review of
        phase 4: 7 for the name form (the sets `SPACES` and `JOINERS` with
        their comment, 3, and 4 more in `form`, which now finds the character
        that the error names by its place and its code point); 10 for `apart`,
        which refuses two names that differ only in joiners or in spaces; and
        1 for its call on the sensors. Before that 313:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 310: 10 lines from the fifth
        external review, the sum of these. 12 for the command block with
        `load`, as in every helper of this stage. 9 for its two rules: 4
        for the one form of a name with its refusals, 2 for the largest
        length of a name and the number of pairs that the reasons name,
        and 3 for the line that counts the pairs beyond them. 11 fewer:
        the sensors are sorted by their values, which takes the place of
        the search for the reference and of the separate lists of names,
        points and times (3); `sensors` and `arrivals_s` are checked
        together, and the refusal of a blank name went into the form of
        a name (2); the branch for a negative number in the text of a
        fraction, which no caller reached (1); and 5 lines of the
        docstring that said how a number is read, which `load` and the
        contract now say. Without the command block the helper is two
        lines shorter than before the review. Before that 300. 18 lines
        from the fourth
        external review, the sum of these. 13 for the ranges: a table of
        the seven kinds of number with the comment that shows the bound,
        less the checks of sign that it replaces. 11 for the names: the
        function that puts a name in NFC, the refusal of a blank name and
        the match of `sensors` with `arrivals_s` by that form. 5 for the
        reference chosen by its values. 2 for the limit of 100 sensors. 1
        for the count of the variants that have no position and 1 for the
        docstring of the root. 9 fewer: the wrapper that caught
        `OverflowError`, so that `locate` is `analyze` again, the message
        for a number too large to report and its check. 6 fewer: the table of the limits takes the name and the
        unit of a reason from the key of the output. The helper grew where
        this round meant it to shrink, because the review asked for four
        rules it did not have, and the arithmetic that the ranges made
        unnecessary was 9 lines. Before that 282, unchanged by the third
        external review, which changed a comment and the texts. 27 lines
        from the second
        external review: a root of a fraction to 50 digits and a number
        printed with fixed decimals from a fraction, each a function with a
        docstring, and the number that each limit judges kept as a fraction
        for its reason. Before that 254: 46 lines from the external
        review: a residual and the shift are compared with their limits in
        fractions, which takes a function that compares a root with a
        fraction by squaring, a function for the residuals with its
        docstring, and the limits read as fractions. Before that 208: The command block; seconds in a
        reason with nine decimals and metres with six, which gives each limit
        its number of decimals; a residual that is not finite, from a sound
        speed close to zero, is malformed input. 29 lines from the smell
        review: `locate` was one function of 69 lines and is now
        `read_input`, `impossible_pairs`, `largest_shift` and `locate`, with
        the validated input as a named tuple. 6 lines for the comment on
        reading a number as the decimal that was written.
      - `creative-commons-license-propagation`: 263, 113 over. 21 lines from
        the code review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point);
        10 for `apart`, which refuses two names that differ only in joiners or
        in spaces; 1 for its call on the identifiers; 2 that read a licence by
        its look, with their comment; and 1 that reads an `id` written 7.0 as
        the whole number. Before that 242:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 239: 9 lines from
        the fifth external review: the command block reads JSON with a
        function that refuses a key written twice and a number that a float
        does not hold, 12 lines that every helper of this kind carries, and
        the name form took the lines of the blank-text check; three lines
        went with the function that compared two versions by their place in
        a list, the possessive group and its comment, and the statements
        that brought the white space of a licence to single spaces.
        Before that 230, 80 over. 15 lines from
        the fourth external review: the function that says whether text is
        blank by the contract's rule, the identifier in NFC and its range
        with the message, the comment and the two statements that read a
        licence as ASCII after its white space, and the possessive group of
        the two patterns with its comment. Before that 215, 65 over, unchanged
        by the third external review: the pattern of a licence address
        changed within its line. The command
        block; the reason for records that were not checked against an
        outbound licence, with their count; plain `if` statements where a
        list was multiplied by a condition. 45 lines from the smell review:
        `analyze` was one function of 76 lines and is now `read_use`,
        `read_records`, `conflicts` and `analyze`; a licence is a named tuple
        and no longer read by index; versions are compared by their place in
        the list of versions and not as text; each condition is named with
        its code in one table.
      - `detector-performance-evaluation`: 336, 186 over. 19 lines from the
        code review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point);
        10 for `apart`, which refuses two names that differ only in joiners or
        in spaces; and 2 for its call on the recordings and the labels of both
        lists. `channel` and `source_row` written 1.0 took no line. Before
        that 317:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 314: 12 lines from the
        fifth external review, all of them in the end that the ten helpers
        share: `load`, which refuses a key held twice and a number that a
        float does not hold, the tuple of errors, and the command block,
        29 lines where the block had 17. The 285 lines before it are 285
        still: `form`, which refuses a name in any other form, has 7 lines
        where `same` had 8, the largest length of a name and one more line
        of comment on an event add 2, and the three counts are unpacked in
        one line where they took two. The reasons got no cap, because a
        label stands in at most two of them. Before that 302: 59 lines from
        the fourth external review: the bound on the pairs of events within
        reach, which keeps the work near the size of the input, is 5; the
        search of a tree of reference events,
        which keeps the work for a detection apart from the length of every
        other event, is a function of 21 lines, and building the tree and
        the whole-number times it compares add 7 to the matching; the
        function that gives a name in NFC and says when it is blank has 10;
        the ranges are a table of 6; the match rule returns the overlap of a
        pair, so that it is worked out once, in 5 more; and average precision
        in whole numbers has a docstring of 5 that says why. Before that 243:
        3 lines from the
        external review: the comment on the tail at which the quantile is
        taken. Before that 239: Matching compared
        every detection with every reference event of its recording and
        label, which took 27 s for 4000 events in one recording. The
        reference events are now indexed by recording and label and found by
        bisection, which takes 0.12 s for the same input and 2 s for 100000
        events. The counts are selected by name. 19 lines from the smell
        review: an event is a named tuple where it was a five-item tuple
        read by index in five functions, and the results are built by key.
        9 lines for the check of the optional keys of an event.
      - `annotation-format-conversion`: 446, 296 over. 45 lines from the code
        review of phase 4: 7 for the name form (the sets `SPACES` and
        `JOINERS` with their comment, 3, and 4 more in `form`, which now finds
        the character that the error names by its place and its code point);
        10 for `apart`, which refuses two names that differ only in joiners or
        in spaces; 4 for its calls, on the cells of each file column, the
        `Selection` cells and the labels; 13 for the nine kinds of reasons by
        name, with their comment; 8 in `few`, which lists 20 reasons of each
        kind and counts the rest of each, where one line listed 20 of all; 1
        each for the text of two reasons that no longer fit a line with their
        kind; and 1 that reads `source_files` written 2.0 as the whole number.
        `row_findings` holds its reasons by kind in as many lines as before.
        Before that 401:
        3 lines from
        the fixer's own pass of the fifth external review: the set `UNSEEN` of the 268 letters and marks that Python
        calls printable and Unicode does not draw, which the name form
        refuses (a rater `Ann` with U+034F after it was a second rater).
        Before that 398: 3 lines from the
        fifth external review: the strict JSON reader `load`, which every
        helper of this kind carries, took 12, and the rules of the helper
        lost 9. Counted by function, with the two lines between
        functions. Gone, 66: `shown` 17, `same` 6 and `column` 10 (three
        forms of text), `refused` 5 (a table that is not converted is the
        named tuple with its defaults) and `raven_files` 28 (the four
        steps that gave a blank cell a name). New, 48: `form` 14 (the one
        form of a name, or a refusal), `few` 6 (the first 20 reasons and
        a count) and `recordings` 28 (a name in every file cell, one to
        one, or the table is not converted). The rest, 9: the head of the
        module 3 (the two limits and the defaults of the tuple),
        `table_rows` 2, `analyze` 3 (the two names of the caller, less
        the echo of `format`) and the three readers 1. Before that 395:
        74 lines from the
        fourth external review, because the helper then held four rules
        that it did not have in one place: what a cell is and when it is
        blank, the form of a header cell, the form of a name, and a range
        for each number. Counted by function, with the two lines between
        functions: `shown` 17 (a text from its first character that shows
        to its last, without a list of its characters, so that a long
        table costs no memory there), `same` 6 (a name in NFC: an event
        holds the cell as written, so it is not `shown`), `column` 10 (a
        header cell: unlike a name, without what does not show and with
        one space for a run), `loose` 5 (the letters and digits by which
        a column is almost one that is read). `raven_files` 28 less the
        14 that left `read_raven`: the rule for the recording of a row
        with its docstring, and the name that another row gives a path.
        The head of the module 6: the powers of ten of the ranges and the
        pattern of a number, each with its comment. `table_rows` 5: the
        refusal of a column that is almost one that is read. `number` 3:
        the range in place of the rule for a cell that a float holds as
        zero. `analyze` 7: the type of `format` before a message is made
        of it, the range of `source_files`, a message for each limit, the
        byte order mark for every format, and the branch that keeps a csv
        result from being split into lines. `read_birdnet` 1: the range
        of `Confidence` is not that of a time. The test of an end against
        the largest float (3 lines) is gone. Before that 321: 7
        lines from the
        third external review: the comparison of `Begin File` and
        `Begin Path` in both directions took 5 (one loop over the two
        columns in place of a dictionary of paths by name), and the
        comments on a line of tabs and on the pattern of a csv field 1
        each. The rows that are no longer filled up, the csv line that
        holds `""` and the blank `label_column` took none. Before that
        314: 15 lines from the
        second external review: the csv text is read by a grammar of the
        helper, with its two patterns and their comment, in place of the
        `csv` module; the rules for a number below the smallest float and
        of more than 1000 characters; the floats of the events are made
        after the checks. The context of 1000 digits and the function for
        the end in the file are gone. Before that 298: 37 lines from the
        external review: a reader of csv records that keeps the line each
        starts on, the file-relative end from the digits of the cells, each
        a function with a docstring, and the finding for one file name with
        several paths. Before that 261: Events are built with
        their keys where they were nine-item lists read by index; the end of
        an event in its file is computed exactly; four findings and two
        refusals were added (start before 0, frequency below 0, low above
        high, more recordings than declared, two files without a file
        offset, a header that holds a column twice); a channel must be a
        whole number. Eleven of the lines are from the second review round,
        when the helper was 217 lines: an end in the file that is beyond a
        float is malformed input and no longer an `OverflowError`, and a row
        with a cell after the last column of its header is a finding. 28
        lines from the smell review: what a reader returns is a named tuple
        and no longer a module constant that held a list; the readers take
        the values that `analyze` has checked; the two cell splitters are
        functions; `Selection`, `Channel` and the three cells an Audacity
        line is read by have names. 5 lines for the three reading rules of
        the last round.)
- [x] copy one new skill directory to a temporary location outside the
      repository and run its helper there, to confirm it is self-contained
      (done for all ten, outside any git repository; `model-input-contract-check`
      also finds its registry when run from another working directory)
- [x] `git diff main --name-only -- skills/` shows no existing helper or example
      (compared with `origin/main` at 4706e0d, because the local `main` is
      stale: besides the ten new directories only `skills/catalog.json` and the
      `description:` line of the seven `SKILL.md` files of task 12 differ)
- [x] run the full suite on both CI interpreters:
      `mise exec python@3.11 -- python -m unittest discover -s tests -v` and
      `mise exec python@3.13 -- python -m unittest discover -s tests -v`
      (429 tests pass on Python 3.11.18 and on 3.13.18; 471 after the last
      review round, when the tests of each skill had moved to a module of
      their own; 496 after the fixes for the external review; 514 after
      those for the second external review; 524 after those for the third;
      606 after those for the fourth; 650 after those for the fifth;
      686 after the code review of phase 4)

### Task 14: [Final] Update documentation and open the pull request

- [x] add a short "Before you analyse" paragraph to the README that names the
      ten checks in the order a study would run them
      (a section of its own above the generated catalog, which
      `tools/catalog.py` does not rewrite. The order is recordings,
      annotations, model, detections, release: the two model checks stand
      before the two detector checks, because a model is checked before the
      run that yields the detections. A test requires the section to link
      every `data-readiness` skill once)
- [x] add one cross-taxon scenario to `docs/field-guide.md` that chains two of
      the new skills into an existing one
      ("Recorder arrays": `recorder-clock-alignment` and `tdoa-localization`
      into `turn-taking-analysis`. Each command runs the example of its own
      skill, and no fixture was added. Tests run every command of the guide
      and check the numbers the scenario states, against the helpers and,
      since the review, against the text of the guide. The contract states
      that a `sh` block of the guide holds only helper commands and, since
      the fourth external review, that the guide has no other kind of code
      block: a fence of tildes, an indented one or one in a list fails the
      suite, where the tests passed it over before)
- [x] list in the pull request description every skill that ships as
      `sources-pending` and which source is missing
      (written to
      `/private/tmp/claude-501/s/470998097942/scratchpad/pr-body-stage1b.md`
      for the orchestrator, from the `status` of each skill and the `no` rows
      of each `references/sources.md`: nine skills, 39 rows; 46 rows after
      the review, 47 after its second round, 50 after the last one, 55
      after the external review, 56 after the second, 60 after the
      third, 94 after the fourth, when `recorder-clock-alignment` became
      the tenth skill with a row marked `no`, 106 after the fifth and
      107 after the code review of phase 4, and
      the file was brought up to date with the review fixes each time)
- [x] move this plan to `docs/plans/completed/`
      (done by the orchestrator after the review phases)
- [x] run the full suite once more after the documentation edits
      (433 tests pass on Python 3.11.18 and on 3.13.18, and
      `python3 tools/catalog.py` leaves both generated files unchanged; 496
      tests after the fixes for the external review, 514 after those for
      the second, 524 after those for the third, 606 after those for the
      fourth, 650 after those for the fifth and 686 after the code
      review of phase 4)
- [x] push `stage1b-input-check-skills` and open a pull request against `main`
      (done by the orchestrator after the review phases)

## Post-Completion

**Manual verification**:
- Scientific reading of each skill by someone who works with the data. The
  tests establish that the helper computes what the cited source defines. They
  do not establish that the procedure is the right one for a given species or
  recording system.
- Try the skills closest to the first users on real metadata:
  `recorder-clock-alignment` and `tdoa-localization` on a hydrophone array
  deployment, `annotation-format-conversion` and `inter-annotator-agreement`
  on a bird annotation set. Data that are too thin give `undetermined`, which
  is the intended behaviour and also a finding about the dataset: one sync
  event only, or several at one reference time; fewer sensors than the
  dimension needs; a second annotator who rated none of the clips of the
  first. Data that lack the input altogether cannot be given to the helper:
  an empty `pairs`, an empty `sensors` and a `labels` with one annotator are
  malformed, and the helper raises `ValueError`, as its contract says.
  Corrected after the external review: this paragraph said that the helpers
  return `undetermined` for data without sync events, sensor coordinates or
  a second annotator.

**Left out of the first versions, with the reason**:
- `annotation-format-conversion`: writing events back to the source format (it
  triples the code and cannot catch an error made the same way in reader and
  writer); Kaleidoscope (its column registry can be overridden per project and
  needs its own design); Xeno-canto (it supplies recording metadata, not event
  annotations); a score column for Raven tables, so the `Confidence` of the
  selection table that BirdNET-Analyzer writes by default is listed as not
  carried over (the csv result carries the score); a duration and a sample
  rate for each recording of a table that covers several (one of each is
  declared, so an event can pass although it ends after its own, shorter
  recording). The checks that a start is not negative and that a low
  frequency is not above the high one were on this list and were added
  after the review. A reason for a blank file cell was on it too, when
  such a row gave an event with a `null` recording: since the fifth
  external review a blank file cell makes the table `undetermined` with
  its reason, and nothing is left to add.
- `score-threshold-calibration`: a threshold for the precision of the retained
  set (it needs the scores of all detections, not only the verified ones, and
  its source was read only as a thesis chapter); conversion between score
  scales (it depends on the model release); reliability bins, expected
  calibration error and Brier score (computed on the points used for the fit
  they look better than they are, and they come from neither paper).
- `inter-annotator-agreement`: Fleiss' kappa (alpha covers the same case and
  alone decides the outcome); agreement of boundaries (needs a pairing rule for
  events that only one annotator marked); per-label agreement (needs a
  definition and a source for more than two raters); a bootstrap interval
  (resampling items needs a declared independent unit, which belongs with the
  resampling skills of the next group).
- `detector-performance-evaluation`: precision at a declared field prevalence
  (needs window-level counts including true negatives, which event-based
  evaluation does not produce).
- `acoustic-units-and-calibration`: peak-to-peak level (not computable from one
  peak amplitude unless the waveform is symmetric).
- `model-input-contract-check`: BirdNET geomodels (they take place and date,
  not audio, so the audio contract fields do not apply); a comparison of
  `checkpoint_versions` with `model.version` (file names and version strings
  are written in too many ways to compare as text); the Kaggle variation
  `perch_v2_cpu` of Perch 2.0 (its page was not read); the number of classes
  as a contract field (not in the scope block; it would let the two models
  whose pages name no label scheme be checked on their labels).
- `pretraining-contamination-audit`: a shipped list of the training sources
  of each model (those of two models are stated in the skill text; a data file
  needs the schema and the upkeep of the model registry); a check for one
  recording that is listed twice or under two archives (it needs a rule for
  which catalogue numbers name the same recording).
- `creative-commons-license-propagation`: the share of records held by the
  largest recordists and the check of received against expected count (neither
  is a licence question); the chart of material that can be remixed, for
  recordings that are mixed into one new recording (it pairs two inputs, not
  an input and an outbound licence); the
  version 1.0 licences, the ported licences and the Public Domain Mark (their
  texts were not read); the Free Art License 1.3 and the GPLv3 as outbound
  licences for BY-SA 4.0 material (they need names for licences outside
  Creative Commons); an outbound licence for each record in place of one for
  the set; the parts of an attribution other than the recordist.
- `tdoa-localization`: assigning a localized call to a named individual (needs
  animal positions from another data stream).

**Next stages** (not planned here): the remaining 25 skills of the first wave
in three groups (independent units, communication methods with their null
models, research process), and the with-skill and without-skill task set.
