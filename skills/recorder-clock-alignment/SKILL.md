---
name: recorder-clock-alignment
description: "Estimate the offset and drift between two recorder clocks from shared sync events. Use when checking whether two recorders or hydrophones kept the same time, how many parts per million one clock drifted against another, or whether sync pulses fit a straight line before comparing arrival times. Not for gaps and overlaps between callers once the clocks agree (use turn-taking-analysis)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Recorder clock alignment

Estimate the offset and drift between two recorder clocks from shared sync events.

## Input contract

Supply `pairs`, a list of `[t_reference_s, t_other_s]`. Each pair is one sync
event: the time the reference clock gave it and the time the other clock gave
it, both in seconds. Absolute timestamps such as epoch seconds are fine, and the
pairs may be in any order. Take the better clock as the reference, for instance
one that follows GPS time.

The times must come from an electronic or GPS sync signal that reaches both
recorders at the same moment. If the sync event is a sound, first subtract its
travel time to each recorder. Sound takes about two thirds of a second per
kilometre in sea water and about three seconds per kilometre in air.

Optionally supply `max_residual_s`, the largest acceptable distance in seconds
between a sync event and the fitted line. Leave it out or give `null` if you have
not chosen a limit. The outcome is then `undetermined`. The helper has no limit
of its own. A negative limit is malformed.

Each time, and the limit, is 0 or from 1e-12 to 1e10 in size. A number outside
that range is malformed: the helper answers for no other. 1e10 s holds epoch
seconds until the year 2286. A time that is not 0 has a smallest size because
the fit divides by differences of the times. Inside the range every
comparison is exact and no number of the output is beyond a floating-point
number.

`pairs` is required and may not be `null`. An empty list is malformed, and so is
a pair that is not two numbers. One pair, two pairs, and pairs that all have
the same reference time are well formed and give `undetermined`, unless the
two pairs show a clock that does not advance, which is a `finding`.

The command reads the file as UTF-8. A byte order mark at its start, which
programs on Windows write, is no part of the text. The rest it reads more
strictly than JSON asks. A key that one object holds twice is malformed, and
so is a number with a decimal point or an exponent that a floating-point
number does not hold, such as `1e-400`, `1e400` or `0.10000000000000001`. The
rules are under "Helper" in `docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. List the sync events that both recorders registered. Pair them by identity,
   such as the count of a pulse, not by the nearest time: a pair matched to the
   neighbouring pulse is wrong by a whole pulse interval.
2. Correct acoustic sync events for travel time, and note the sound speed and
   distances you used.
3. Choose `max_residual_s` from the timing accuracy the analysis needs, before
   you look at the residuals.
4. Run the local check.
5. Read `residuals_s` before the offset and drift. It follows the order of
   `pairs`, so read it in the order of the reference times: sort it with the
   pairs if they are listed in another order. One large residual points to a
   mis-paired event or a clock that jumped. Residuals that bend from one sign
   to the other and back point to drift that changed during the deployment.
   Then fit shorter periods separately.
6. Convert times only inside the span of the sync events.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. In that
invented example the other clock is 3 s ahead at the first event and gains 1 s
every 20000 s, which is 50 parts per million.

The helper fits the least-squares line `t_other = a + rate * t_reference`. It
reads each time and the limit as the decimal number that was written and
computes in exact fractions. Whole seconds of epoch time then lose nothing, and
a worst residual of 0.2 s does not exceed a limit written as 0.2. A number of
up to 15 significant digits, which is epoch seconds with five decimals, is
always read so. The command refuses a longer number unless it equals the
shortest decimal that gives the same float. `analyze` called in process takes
a float for that shortest decimal. The output holds:

- `span_s`: the reference time from the first sync event to the last.
- `offset_at_first_event_s`: fitted `t_other` minus `t_reference` at the earliest
  reference time. Positive means the other clock is ahead.
- `drift_ppm`: `(rate - 1) * 1e6`, rounded to six decimals from the exact
  value, a tie to the even digit. Positive means the other clock runs fast.
  At -1000000 the other clock stands still, and below that it runs backwards.
- `residuals_s`: the residual of each pair, in the order of `pairs`: its
  `t_other` less the fitted line at its `t_reference`. A positive residual
  means that the other clock gave the event a later time than the line does.
- `residual_sd_s`: the residual standard deviation, which is the square root of
  the sum of squared residuals divided by the number of pairs less two.
- `worst_residual_s`: the largest absolute residual. This is the number compared
  with `max_residual_s`.

Each number is the float nearest to the fraction that was computed. The root
in `residual_sd_s` is taken in floats, of the exact sum, so its last digit
may be off by one.

A number that could not be computed is `null`, and so is `residuals_s` with
fewer than three pairs. The outcomes are:

- `finding`: the worst residual exceeds `max_residual_s`; or `drift_ppm`, as
  it is reported, is -1000000 or below. The rate `1 + drift_ppm / 1e6` is then
  zero or negative: the other clock does not advance while the reference
  clock does, and the line converts no time. This needs no limit, and two
  pairs are enough for it. The fit is still returned.
- `undetermined`: the pairs span no reference time, so no line can be fitted;
  there are two pairs, which fix the line and leave no residual; or
  `max_residual_s` is not declared. Offset and drift are still returned when a
  line could be fitted.
- `pass`: three or more pairs, a positive span, a `drift_ppm` above -1000000
  and a worst residual at or below `max_residual_s`.

Both comparisons are exact. The residual and its limit are compared as the
fractions they are, so a residual that equals the limit does not exceed it.
The drift is judged at the six decimals it is reported with, so a rate that
the reported drift turns into zero is a finding too. A reason gives the
residual and its limit with nine decimals, so a residual that exceeds its
limit by less than that prints the same number twice, and it is still a
finding.

## Interpretation and handoff

A `pass` shows that one straight line describes the sync events to within the
declared limit. It does not show that the clocks agreed that closely between the
sync events, and it shows nothing outside their span. The result is relative: an
error of the reference clock is not visible.

With a `finding`, do not use the line. Find the pair or the period that causes
it first. A drift of -1000000 ppm or below does not describe a clock: look for
sync events paired in the wrong order, a column that holds something other
than a time, or a clock that restarted between the events.

To move a time from the other clock to the reference clock, set it equal to
the fitted line and solve for the reference time. With `t_first` the earliest
reference time among the pairs:

```text
t_reference = t_first
    + (t_other - t_first - offset_at_first_event_s) / (1 + drift_ppm / 1e6)
```

The divisor is the rate that `drift_ppm` gives. Apply the formula only when
`drift_ppm` is a number and the outcome is not a `finding`. The rate is then
above zero, so the division is defined, and a later time of the other clock
gives a later reference time. Where the pairs span 0 s of reference time, as
one pair does, `drift_ppm` and `offset_at_first_event_s` are `null`: no line
was fitted, and there is nothing to convert with.

The formula takes two numbers of the output, and both are rounded:
`offset_at_first_event_s` is the float nearest to the fitted offset, and
`drift_ppm` keeps six decimals. A time converted with them can therefore be
off the fitted line, and this skill states no bound for the difference. The
first rounding is coarser for a larger offset, such as the one between a
clock that counts from 0 and a clock in epoch seconds. The second adds up
with the time since the first sync event. The residuals have neither: the
helper computes them from the fitted line itself.

Where the difference could matter, do not convert with the output. Fit the
line again from the pairs in exact arithmetic, with the formulas in
`references/sources.md`, and convert with its offset and rate.

Return the pairs and where they came from, any travel-time correction, the limit
and why you chose it, and the whole output. An `undetermined` outcome is a result
too: a deployment with fewer than three sync events cannot have its alignment
checked.

## Related skills

- `turn-taking-analysis`: when the clocks agree and the question is the gaps and
  overlaps between callers.
- `tdoa-localization`: when the clocks agree and the question is where the
  source of a call was.

## Gotchas

- Two rows of `references/sources.md` are marked `no`: the range of the times
  and of the limit, and what the command refuses when it reads the file. No
  source states either. Both are rules of this helper, checked by its tests.
- An acoustic sync event includes travel time: about two thirds of a second per
  kilometre in sea water. Uncorrected, it enters the offset in full.
- Least squares pulls the line towards a wrong pair, so its residual is smaller
  than its error. With four evenly spaced pairs and the last one wrong by 1 s,
  the worst residual is 0.4 s, and it belongs to the pair before.
- Three pairs barely reveal a mis-paired event. Their residuals always keep the
  same proportions, whichever pair is wrong: 1 to -2 to 1 with even spacing. An
  end pair wrong by 3 s leaves a worst residual of 1 s, on the middle pair.
- Drift follows temperature, so a recorder that warms by day and cools at night
  does not drift at one rate. Drift inside a recording can be nonlinear. A
  straight line then leaves a curved pattern in the residuals.
- A clock may restart from a default date after a power cycle. That is a step,
  not a drift. Fit the periods before and after it separately.
- Do not extrapolate. Before the first sync event and after the last one the line
  is not checked by anything.
- Where the sample rate comes from the same oscillator as the clock, times inside
  a file stretch by the same drift.
