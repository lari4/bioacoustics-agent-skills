---
name: score-threshold-calibration
description: "Fit a per-species score threshold for a target probability that a detection is correct. Use when turning BirdNET or other detector scores into probabilities from hand-checked detections, or choosing the score above which a species is kept. Not for precision and recall against annotations (use detector-performance-evaluation) or for filtering at a chosen threshold (use birdnet-analysis)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Score threshold calibration

Fit a per-species score threshold for a target probability that a detection is
correct.

## Input contract

Supply five keys. Each is required and may not be `null`:

- `model`: an object with `name`, `version` and `settings`. `name` and
  `version` are names (see below). Give the version of the software and of
  the model, such as `2.4.0 with the BirdNET 2.4 model`. `settings` is an
  object with every setting that changes the scores, such as the sensitivity,
  the overlap and the minimum confidence of the export. Give `{}` only for a
  detector that has no settings. The helper echoes these three keys and does
  not interpret them. The values in `settings` may be of any JSON type. `NaN`
  and `Infinity` are not JSON. The objects and lists in `settings` stand at
  most eight levels deep, and `settings` itself is the first level. Other
  keys of `model` are ignored.
- `species`: the one species or class that all the detections belong to, as
  a name.
- `scale`: `logit` or `confidence`, the scale of the scores you supply. The
  helper fits the scores as they are and does not convert between the scales.
  With `confidence` every score lies from 0 to 1.
- `validated`: a list of `[score, outcome]` pairs, one for each detection that
  a person checked. `score` is a number from -1e12 to 1e12, which is
  -1000000000000 to 1000000000000. `outcome` is the number 1 for a correct
  detection and 0 for an incorrect one. It may be written `1.0` or `0.0`, as
  pandas writes a column that also holds nulls: the helper reads the whole
  number.
- `target_probability`: the lowest probability of being correct that a kept
  detection may have, a number above 0 and below 1, such as 0.9.

No key is optional. `target_probability` is the limit you declare, and the
helper has no limit of its own.

The range of a score is far wider than any detector writes: BirdNET logit
scores lie from about -4 to 7. A number outside it is malformed input, and
the helper answers for no such number. The range has no lower end in size,
because a classifier does write confidence scores such as 1e-38. What has a
limit is the resolution of the fit: where the fitted slope is too small for
the spread of the scores to be told from 0, the outcome is `undetermined`
and no fitted number is returned (see "The helper decides as follows").

A name is 1 to 1000 characters, and each of them is of one of three kinds.
The first is a character that shows. The second is a space: one of the 17
space characters of Unicode (General Category Zs), such as U+0020, the
no-break space U+00A0 and the ideographic space U+3000, and any number of
them may stand together. The third is a joiner, U+200C or U+200D, which the
spelling of Persian and Sinhala words needs. A space or a joiner stands
inside a name and at neither of its ends. Nothing else is part of a name: a
tab, a line end, a zero-width space, a soft hyphen, a byte-order mark and
every other control or format character, the characters that Unicode does
not draw and that Python still calls printable (the grapheme joiner U+034F,
the variation selectors, such as the U+FE0F of an emoji, the Hangul fillers
and the Khmer inherent vowels), and the blank Braille pattern U+2800.
Such a name is malformed: the helper does not trim or repair one. The error
names the first such character by its place and its code point: `species:
character 6 of 11, U+00AD, is no part of a name`, and `... is no part of a
name at an end of it` for a space or a joiner at an end. A name is read in
the Unicode form NFC, in which the 1000 characters and the place in an error
are counted, and the output carries it in that form: an accented letter
written as one character and the same letter written with a combining mark
are one name. The helper compares no name with another, so two names that
differ only in a joiner or in their spaces are each echoed as written, and
the case of the letters stays as it was written. Which characters show is
what the Python that runs the helper knows, so a character newer than its
Unicode tables does not show; the spaces and the joiners are fixed lists.
Text inside `settings` is no name: it is echoed as it was written.

The command reads the file as UTF-8. A byte order mark at its start, which
programs on Windows write, is no part of the text. The rest it reads more
strictly than JSON asks. A key that one object holds twice is malformed, and
so is a number with a decimal point or an exponent that a floating-point
number does not hold, such as `1e-400`, `1e400` or `0.10000000000000001`. The
rules are under "Helper" in `docs/skill-contract.md` of this repository.

An empty `validated` is malformed. There is no minimum number of pairs: no
published minimum exists, so the helper refuses nothing on the size of the
sample alone.

These are malformed too: a `model` that is not an object or lacks one of its
three keys; a `version` given as a number; a `name`, a `version` or a
`species` that is no name, such as a blank one, one with a space at its end
or one of 1001 characters; `settings` that is not an object, holds `NaN` or
`Infinity` at any depth, or holds an object or a list on a ninth level; any
other `scale`; a pair that is not a list of two; a score that is not a
number or lies outside -1e12 to 1e12, such as 1000000000001, `NaN` or
`Infinity`, or a confidence score outside 0 to 1; an outcome other than the
numbers 0 and 1, including `true`, `0.5`, `2.0` and `"1"`; a
`target_probability` of 0, of 1 or outside them, or one that is not a number.

Follow `examples/input.json`.

## Procedure

1. Fix the species, the model version and the settings, and record them. A
   threshold fitted here belongs to these three and to the recording
   conditions of the validated detections.
2. Choose `target_probability` before you look at any result, and write down
   why.
3. Run the detector with the lowest minimum confidence it allows, so that
   low scores are present.
4. Draw a random sample of the detections of this species that spans the full
   range of scores. If correct detections are rare in it, add a second random
   sample from a higher range of scores and keep both.
5. Have a person check each sampled detection without sight of its score, and
   note 1 for correct and 0 for incorrect.
6. Decide which scale to supply. If you convert confidence scores to logit
   scores, use the conversion that belongs to the release that produced them
   (see Gotchas), and name the result `logit`.
7. Run the local check.
8. Read `slope` and `slope_standard_error` before `threshold_score`.
9. With a `pass`, keep the detections of this species whose score is at or
   above `threshold_score`, for this model version and these settings only.
   Validate again for another season, site or recorder.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. In that
invented example 14 detections have logit scores of 0 or 3. One of the 4 at
the score 0 is correct, and 9 of the 10 at the score 3. With only two score
values the fit passes through the share correct at each: 1/4 at the score 0
and 9/10 at the score 3. On the logit scale that is the line from -ln 3 to
2 ln 3, with the intercept -ln 3 and the slope ln 3. It reaches the target
0.75 at the score 2.

The helper fits ln(p / (1 - p)) = `intercept` + `slope` * score by maximum
likelihood, where p is the probability that a detection with that score is
correct. It uses Newton's method from a start at zero. A step that lowers the
log-likelihood is halved, up to 30 times. The fit is accepted when a full
Newton step changes neither coefficient by more than 1e-30, and that step is
taken. It is given up after 100 steps, or when 30 halvings do not raise the
log-likelihood.

The fit is made on standard scores: each score less the mean score, divided
by the largest distance of a score from that mean. They lie from -1 to 1
whatever the unit and the size of the scores, and the coefficients are turned
back into the unit of the scores afterwards. The helper reads each score as
the decimal that was written and works out the mean and the standard scores
in exact fractions. The command refuses a score that a float does not hold
(see the input contract), and a float holds every whole number of the range,
so no score is read as another number. A caller of `analyze` in Python
supplies floats, and each is taken as the shortest decimal that gives it.

The fit itself is worked out in decimal arithmetic of 100 digits, with the
scores taken in rising order. Every operation of that arithmetic is rounded
correctly, the exponential and the logarithm too, so the output does not
depend on the order of the detections, on the machine or on the version of
Python. The fitted numbers are right to many more digits than the 20
decimals that a decision is taken on (see below). The price is time: about a
second for 2000 different scores. The time grows in proportion to the number
of different scores, and a million detections of a few scores take about a
second as well.

The output holds:

- `model`, `species`, `scale` and `target_probability`: echoed from the input,
  the names in NFC and the numbers as floats.
- `counts`: the numbers of `correct` and `incorrect` validated detections.
- `score_range`: the lowest and the highest validated score, as floats. A
  score of `-0.0` is reported as `0.0`.
- `intercept` and `slope`: the fitted coefficients. The slope is the change of
  the log odds of a correct detection per unit of the score, on the scale you
  supplied. Positive means that a higher score is more often correct.
- `slope_standard_error`: the standard error of the slope, in the same unit.
  It is reported and decides nothing.
- `threshold_score`: the score from which detections are kept, in the unit
  of the scores. The rule that chooses it is the last one under "The helper
  decides as follows". It lies within `score_range`. The validated
  detections at or above it, as the number that is printed, are those whose
  score reaches the target. The fitted probability at it is at least
  `target_probability` less 0.0000000005.
- `target_met_at_lowest_score`: `true` when the fitted probability is at or
  above the target already at the lowest validated score. `threshold_score` is
  then that score, and the fit says nothing about lower scores. Otherwise
  `false`.

`intercept`, `slope` and `slope_standard_error` are rounded to nine decimals,
a tie going to the even digit. They are `null` when there is no fit, or when
one of them is beyond the largest float. `threshold_score` is the float
nearest to a number of nine decimals, or a validated score as it was
written. It and `target_met_at_lowest_score` are `null` unless the outcome is
`pass`.

The helper decides on the fit of 100 digits, not on the numbers it prints.
Each printed coefficient is the fitted one rounded to nine decimals and then
to the nearest float. A probability that you work out from the printed
`intercept` and `slope` agrees with the fit only as far as those two numbers
go. The log odds worked out from them at a score carry the rounding of the
intercept, the rounding of the slope times the size of the score, and the
rounding of your own arithmetic. Work that out before you rely on such a
probability: it is the whole result where the validated scores are large or
lie very close together (see Gotchas).

The helper decides as follows:

- The sign of the slope is exact. It is the sign of the mean score of the
  correct detections less the mean score of the incorrect ones, worked out in
  fractions from the scores as written. The fit only gives the size of the
  slope. A slope whose sign is zero is reported as exactly 0.
- A slope also counts as zero when it is reported as 0 at nine decimals,
  which is a slope at or below 0.0000000005.
- The fit has a resolution. The slope in standard scores is the change of
  the fitted log odds over the spread of the scores, which is the largest
  distance of a score from the mean score. Where the exact sign of the slope
  is not zero and the slope in standard scores is below 1e-20 in size, the
  fit cannot tell it from 0, and in the unit of the scores it can be a number
  of any size. No fit is reported then and the outcome is `undetermined`,
  also where the exact sign says that the slope is below zero. One correct
  detection at 0, an incorrect one at 1e-220 and one of each at 1e-110 have
  a slope of -2, which is -1e-110 in standard scores: no fit.
- A validated score reaches the target when the fitted probability at that
  score is at least `target_probability` less 0.0000000005, so a probability
  that equals the target at nine decimals reaches it. The target is "not
  reached" when the highest validated score does not reach it, and it is met
  at the lowest score when that score reaches it.
- Each of these comparisons is made in fractions, on the log odds, with the
  fit of 100 digits. The helper does not decide on a number within 1e-20 of
  its limit, because the fit cannot show that two numbers are equal: the
  outcome is then `undetermined`. This applies to a slope that close to
  0.0000000005, taken in standard scores, and to the log odds at a validated
  score that close to the log odds of the target less 0.0000000005. The
  second happens when the target is exactly 0.0000000005 above the share
  correct at one of two score values.
- `threshold_score` is the lowest validated score when the target is met
  there. Otherwise it is the first of three numbers that passes two tests.
  The numbers are the score at which the line reaches the target, rounded to
  nine decimals; that number plus 0.000000001; and the lowest validated score
  that reaches the target, as it was written, which always passes. The tests
  are that the number is above every validated score that does not reach the
  target and not above the lowest one that does, and that the fitted
  probability at it is at least the target less 0.0000000005, by more than
  1e-20 on the log odds. Both are made on the number as the output prints
  it: a float holds fewer than nine decimals of a score above ten million.
  A score at which the line reaches the target exactly halfway between two
  numbers of nine decimals, to within 1e-20 on the log odds, goes to the even
  one.

The outcomes are:

- `finding`: the score does not predict correctness, or the target is out of
  reach. That is one of:
  - the slope is at or below zero, or is 0 at the nine decimals reported. The
    fit is returned, and no threshold;
  - every correct detection scores at or below every incorrect one, and the
    scores are not all the same. No fit exists;
  - the target is above the fitted probability at the highest validated
    score at nine decimals, so that the line reaches it only at a higher
    score: "not reached within the validated range". The fit is returned, and
    no threshold. The helper never extrapolates, and it gives the highest
    score as the threshold only when that score reaches the target.
- `undetermined`: the helper cannot decide, for one of these reasons:
  - only one outcome was validated, all correct or all incorrect. No fit
    exists;
  - all scores are identical. No fit exists;
  - every incorrect detection scores at or below every correct one. The
    outcomes are separated, and the slope would grow without bound;
  - the iteration did not converge. No fit is returned. This happens where
    two scores lie so close together for the range of all the scores that
    the slope in standard scores is beyond what 100 steps reach, such as
    with 1 of 4 detections correct at the score 0, 3 of 4 at 1e-45 and one
    incorrect detection at -1. With 1e-30 in place of 1e-45 the fit is still
    made;
  - the slope is not 0 by its exact sign and is below the resolution of the
    fit, 1e-20 in standard scores. No fit is returned. This happens where the
    mean score of the correct detections and that of the incorrect ones are
    not equal and differ by far less than the scores are spread, such as
    with a score of 1e-25 beside scores of 0 and 1;
  - a fitted number is beyond the largest float, about 1.8e308. No fit is
    returned. The slope is that large with 1 of 4 detections correct at the
    score 0 and 3 of 4 at 1e-320;
  - the slope, or the log odds at a validated score, is within 1e-20 of the
    limit that decides. The fit is returned, and no threshold.
- `pass`: a fit with a positive slope, and a threshold inside the validated
  range.

No input leads to both a finding and an undetermined check, so `reasons` holds
one entry, or two when one outcome and one score are all there is. A reason
gives a score, the slope and the target as the output prints them, and a
fitted probability rounded to nine decimals.

## Interpretation and handoff

A `pass` shows that, on the validated detections, the fitted probability of a
correct detection reaches the target at `threshold_score`. It does not show
that the logistic curve fits the data, that the threshold is precisely known,
or that it holds for other recordings. The probability is that of a single
detection at exactly that score. Under the fit, a detection with a higher
score has a higher probability.

Read the slope against its standard error. A slope that is small against its
standard error comes with a threshold that another validation sample could
move far. The helper reports the standard error and does not gate on it.

A `finding` for a slope at or below zero, or for reversed separation, says
that a higher score does not go with a correct detection in this sample. Check
the labels and the species before you blame the detector: a swapped outcome
column gives the same picture.

A `finding` for a target that is not reached says that no validated score is
high enough. Validate detections with higher scores, or accept a lower target
and say so. Do not read a threshold off the line beyond the highest validated
score.

An `undetermined` outcome for separated outcomes is not bad news about the
detector. Every validated detection above some score is correct and every one
below it is incorrect, so the sample cannot say how fast the probability
rises. Validate more detections near the score where the outcomes meet.

Return the model, its version and settings, the species, the scale, the target
and why you chose it, how the validated detections were sampled and who
checked them, and the whole output.

## Related skills

- `detector-performance-evaluation`: when the question is precision and recall
  against reference annotations, which also counts the events that the
  detector missed.
- `birdnet-analysis`: when planning the BirdNET run, or filtering exported
  detections at a threshold that is already chosen.
- `perch-embeddings`: when the candidates come from ranking clips by embedding
  similarity and no classifier score exists yet.

## Gotchas

- Fourteen rows of `references/sources.md` are marked `no`. No source read
  gives the closed form for two score values that the worked example is
  derived from, or the rule that gives the sign of the slope, which the helper
  and the tests use; both follow from the score equations. Eleven rules are
  the helper's own: reversed separation is a finding, the slope is read at the
  nine decimals reported, no threshold is given outside the validated scores,
  the settings of the iteration, no decision on a number within 1e-20 of its
  limit, the resolution of the fit, the range of a score, the largest depth
  of the settings, the form of a name, an outcome written with a decimal
  point, and what the command refuses when it reads the file. That grouped
  detections make the standard error too small was not read in a source
  either.
- A threshold belongs to one species, one model version and one set of
  settings. Scores are not transferable among species or recording settings.
  Fit each species by itself, and fit again after a change of model version,
  sensitivity, recorder or sample rate.
- No published minimum validation sample exists. The guidelines this skill
  follows name no number of detections. A fit on a handful of detections
  returns a threshold all the same, so read `slope_standard_error`.
- Validated detections drawn only from high scores leave the fit without the
  scores where incorrect detections turn into correct ones. The helper then
  returns the lowest validated score at best and says nothing about lower
  ones. Sample across the full range. Note that an export cut at a minimum
  confidence has no detections below the cut: BirdNET drops confidences below
  0.01 by default.
- Scores supplied on another scale give another model. A line in the logit
  score is a different curve from a line in the confidence score, and the two
  thresholds do not convert into each other exactly. The guidelines prefer the
  logit scale, because high confidence scores are compressed near 1. Report
  the scale with the threshold.
- The published conversion, logit = ln(confidence / (1 - confidence)) /
  sensitivity, describes BirdNET-Analyzer before version 2.0.0. In release
  1.5.1 the value in that formula is 2 minus the `--sensitivity` given on the
  command line. From 2.0.0 on, sensitivity shifts the curve and no longer
  scales it, so the formula is wrong for any sensitivity other than 1. The
  helper leaves the conversion to you, and `references/sources.md` gives both
  forms.
- A confidence of exactly 1 or 0 has no finite logit. Scores are also clipped
  inside BirdNET-Analyzer, so the highest confidences stand for a range of
  logit scores.
- The version of BirdNET-Analyzer and the version of the BirdNET model are two
  numbers. Analyzer 2.4.0 and model 2.4 are not the same thing. Record both in
  `model.version`.
- Scores of the BirdNET app cannot be converted back to logit scores, because
  the app averages several scores.
- Other software does not stop at separated outcomes. R's `glm` returns a very
  large slope with a warning, and a threshold computed from it looks precise.
  The helper returns `undetermined` instead.
- A target near the fitted probability at the highest validated score sits
  on the limit. That score reaches the target when the fitted probability
  there is at least the target less 0.0000000005. The outcome is a finding
  when the probability is lower than that, and `undetermined` when the log
  odds of the two are within 1e-20 of each other. When only the highest
  score reaches the target, `threshold_score` selects the detections at that
  score and is not always that score: with 1 of 4 correct at 0, 3 of 4 at
  0.10000000001 and a target of 0.75 it is 0.1, the score at which the line
  reaches the target, at nine decimals. Choose the target before the fit and
  do not tune it to the edge.
- The threshold is not always the score at which the line reaches the target
  as you would round it. Where the fitted probability at that rounded score
  would fall short of the target at nine decimals, the helper gives the next
  number, or the validated score that reaches the target. It gives that
  validated score where neither of the two numbers passes both tests of the
  rule under "Local check". That happens with scores less than 0.000000001
  apart: between 0.2499999991 and 0.2499999999 there is no number of nine
  decimals. Such scores can still have one between them. With 1 of 4 correct
  at 0.2499999999, 3 of 4 at 0.2500000001 and a target of 0.5 the threshold
  is 0.25, which is neither validated score.
- The printed `intercept` and `slope` do not always carry the fit. Where the
  validated scores lie close together the two are huge and of opposite sign,
  and their sum at a score has lost its digits. With 1 of 4 correct at the
  score 0.25, 3 of 4 correct at 0.25000000000000006 and a target of 0.75,
  the intercept is printed as about -9.2e15 and the slope as about 3.7e16.
  The probability worked out from them at the threshold is 0.55 in exact
  arithmetic and 0.5 in floats, where the fit has 0.75. The outcome and the
  threshold come from the fit and are right.
- Large scores cost the printed `slope` its digits in another way: it is
  rounded to nine decimals. With 1 of 4 correct at the score 0, 3 of 4 at the
  score 1000000000 and a target of 0.5, the slope 0.000000002197 is printed
  as 0.000000002, and the log odds worked out from the printed numbers at the
  higher score are 0.90, where the fit has 1.10. Before you work out a
  probability from the printed coefficients at a score, work out how far the
  log odds can be off: the rounding of the slope, up to 0.0000000005, times
  the size of the score, here 0.5, and the rounding of floats as large as
  the intercept and the slope times the score. In the example before this
  one they are about 9e15, where two floats next to each other are 2 apart.
- A slope that the fit does not resolve is no slope of zero. One score far
  smaller than the others, such as 1e-25 beside scores of 0 and 1, can leave
  the two mean scores so nearly equal that the slope is below 1e-20 over the
  spread of the scores. The helper then reports no fit, where a slope of
  0.0 would be wrong: in the unit of the scores the slope can be large.
  Check whether such a score is a real score or a rounding remainder.
- The slope is read at nine decimals. Scores in a unit so large that the slope
  is below 5e-10 for each unit, such as logit scores multiplied by 1e10, give
  a finding for a slope of zero although the score does predict correctness.
  Supply the scores as the detector writes them.
- The sign of the slope comes from the scores as written, so two mean scores
  that differ in the sixteenth digit give a slope that is not zero. A score
  that your own arithmetic produced, such as 0.1 + 0.7 where 0.8 is meant,
  carries such a digit. Supply the scores as the detector wrote them.
- The validated detections of one recording or one night are not independent.
  The standard error treats them as if they were, so it is too small when a
  few recordings supply most of the sample.
- The fit is a straight line on the logit scale. If the share of correct
  detections does not rise steadily with the score, the threshold is wrong
  where the line bends away from the data. The helper does not test the shape.
