---
name: detector-performance-evaluation
description: "Score a detector against reference annotations with event-level precision, recall, F1 and average precision. Use when comparing detected events with hand-made annotations of the same recordings, or reporting precision and recall per label at a score threshold. Not for agreement between annotators (use inter-annotator-agreement) or for filtering BirdNET detections (use birdnet-analysis)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Detector performance evaluation

Score a detector against reference annotations with event-level precision,
recall, F1 and average precision.

## Input contract

Supply five keys. Each is required and may not be `null`:

- `reference`: a list of the events that an annotator marked, in the shared
  event format of this repository. Each event needs `recording`, `start_s`,
  `end_s` and `label`.
- `detections`: a list of the events that the detector reported for the same
  recordings, in the same format. Each also needs `score`, a finite number
  where higher means more confident. Any scale will do, such as a confidence
  from 0 to 1 or a logit.
- `match`: the rule that says when a detection and a reference event are the
  same event. It is one of:
  - `{"method": "iou", "threshold": 0.5}`: the time the two share, divided by
    the time either covers, is at or above `threshold`. The threshold is above
    0 and at most 1.
  - `{"method": "onset_offset", "onset_tolerance_s": 0.2,
    "offset_tolerance_s": 0.2}`: the starts differ by no more than the first
    tolerance and the ends by no more than the second. Each tolerance is 0 or
    more, in seconds.
- `score_threshold`: the counts use the detections whose score is at or above
  it. Any finite number.
- `confidence_level`: the level of the intervals, above 0 and below 1, such as
  0.95.

Optionally supply `minimum_precision` and `minimum_recall`, the lowest values
you accept for every label, each above 0 and at most 1. Leave one out or give
`null` if you have not chosen it. The outcome is then `undetermined`, unless
the other one is missed. The helper has no limit of its own.

Either list may be empty. If both are, there is no label to evaluate and the
outcome is `undetermined`.

Events match only within one recording and one label. Both are compared as
written, so `song` and `Song` are two labels. Times count from the start of
the recording.

The other keys of the shared event format are optional in an event and may be
`null`: `low_hz`, `high_hz`, `channel`, `source_row`, and `score` on a
reference event. They take no part in the matching, so two events of one
recording and label match whatever their channels and frequency bounds are.
One that is present and not `null` is still checked: a frequency or a score is
a finite number, and a channel or a source row is a whole number.

These are malformed: `reference` or `detections` that is not a list; an event
that is not an object; a `recording` or `label` that is not text or is blank;
a time that is not a finite number; `start_s` not below `end_s`; a detection
whose `score` is missing or not a finite number; an optional key of an event
that is neither `null` nor of the type given above; a `match` that is not an
object, has an unknown `method` or lacks a key of its method; a threshold,
tolerance, level or minimum outside the range given above.

An event without a label is malformed here. A converted Raven table has
`null` labels when no label column was named. Give those events a label first.

Follow `examples/input.json`.

## Procedure

1. Choose the test recordings before you look at any detector output. Take
   them from sites, days and animals that the detector was not built on.
2. Have the reference events annotated without sight of the detections.
3. Choose the match rule, `score_threshold`, `minimum_precision` and
   `minimum_recall` before you look at the result, and write down why.
4. Run the detector with the lowest score cut it allows, so that the list of
   detections is not already cut at the threshold you will report.
5. Bring both lists into the shared event format, with the same recording
   names and the same spelling of the labels.
6. Run the local check.
7. Read the counts per label and per recording before the pooled numbers.
8. With a `finding`, listen to the false positives and the missed events of
   the named label. If you then move the threshold on these recordings, the
   new numbers are no longer a test.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. In that
invented example two recordings hold four reference events, two songs and two
calls, and the detector reports five events. Both songs are found, and one
more song is reported where there is a call. One call is found. The other is
detected with a score of 0.3, below the threshold of 0.5, so the recall for
`call` is 0.5, below the declared 0.6.

The helper matches the events once, before any threshold is applied:

1. It takes the detections from the highest score down. Detections with equal
   scores are taken in the order of the input.
2. For each it looks at the reference events of the same recording and label
   that no detection has taken yet, and keeps those that meet the match rule.
3. The detection takes the one with the largest share of common time, whatever
   the method. Of several with the same share it takes the one listed first.
4. A detection that takes a reference event is a hit. A reference event is
   taken at most once.

The output holds:

- `labels`: an object with one entry per label that occurs in either list, in
  the order of the label names. Each entry holds:
  - `true_positives`: the hits with a score at or above `score_threshold`.
  - `false_positives`: the other detections with such a score.
  - `false_negatives`: the reference events that no such hit took. An event
    that only a detection below the threshold took is among them.
  - `precision`: true positives divided by all detections at or above the
    threshold. It is `null` when the label has no such detection.
  - `recall`: true positives divided by all reference events of the label. It
    is `null` when the label has no reference event.
  - `f1`: twice the true positives, divided by that number plus the false
    positives and the false negatives. It is `null` when precision or recall
    is `null`.
  - `precision_interval` and `recall_interval`: the lower and the upper limit
    of the Wilson interval at `confidence_level`, rounded to six decimals.
    Each is `null` when its metric is `null`.
  - `average_precision`: the sum, over the distinct scores from the highest
    down, of the recall gained at that score times the precision of all
    detections at or above it. It uses every detection and does not depend on
    `score_threshold`. It is 0 when the label has reference events and no
    detection, and `null` when it has no reference event.
- `pooled`: the same nine values with the events of all labels counted
  together. The matching is unchanged, so a detection still matches only an
  event with its own label. The pooled average precision puts the detections
  of all labels in one ranking.
- `recordings`: an object with one entry per recording that occurs in either
  list, in the order of the names, with the three counts only.

The outcome is decided label by label. The pooled values do not enter it. The
outcomes are:

- `finding`: for at least one label, a precision or a recall that has a value
  is below its declared minimum. Each such label is named in `reasons`. The
  value compared is the number in the result, which is the float nearest to
  the ratio of the two counts. A minimum copied from a result, such as
  0.7142857142857143 for 5 of 7, is therefore met by that result.
- `undetermined`: no value is below its minimum, and a declared minimum could
  not be checked because the metric of some label is `null`; or a minimum is
  not declared; or both lists are empty.
- `pass`: both minimums are declared, there is at least one label, and for
  every label precision and recall have a value at or above the minimum.

With a `finding`, `reasons` lists the missed minimums first and then what
could not be checked.

## Interpretation and handoff

A `pass` shows that on these recordings, with this match rule and at this
score threshold, every label reached the precision and the recall you
required. It does not show that the same holds on other recordings, at
another threshold or under another match rule. It does not show that the
reference is right: a call that the annotator missed makes a correct detection
a false positive.

Precision belongs to the test set as much as to the detector. It depends on
how many target events the recordings hold among everything else. A test set
picked because it is rich in calls gives a higher precision than recordings
from the field, where the calls are rare.

Read the two intervals as a lower bound on the uncertainty. They treat the
events as independent, and events from one recording are not.

With a `finding`, do not use the counts of the named label from this detector
at this threshold as if they were counts of the animal.

Return the match rule, `score_threshold`, `confidence_level`, both minimums
and why you chose them, how the test recordings were chosen and who annotated
them, and the whole output. An `undetermined` outcome is a result too: a label
that the detector never reported has no precision, and a label that the
reference lacks has no recall.

## Related skills

- `annotation-format-conversion`: when the reference or the detections are
  still in Raven, Audacity or BirdNET files and have to be read into the
  shared event format first.
- `inter-annotator-agreement`: when the question is whether the reference
  itself can be trusted, because two or more annotators labelled the same
  items.
- `birdnet-analysis`: when the detector is BirdNET and its detections have to
  be filtered at a chosen confidence or checked by hand.
- `data-leakage-audit`: when the test recordings may share animals, sessions
  or recordings with the data the detector was trained on.
- `score-threshold-calibration`: when the question is which score threshold
  gives a detection of one species a chosen probability of being correct,
  from detections that a person checked.

## Gotchas

- Eight rows of `references/sources.md` are marked `no`. No source read states
  how to match by score under the `onset_offset` rule, which reference event
  wins when two share the same amount of time, that F1 has no value when
  precision or recall has none, the two edge cases of average precision, or
  that a metric is compared with its minimum as the number in the result.
  The pooled average precision carries a definition from classification over
  to events. That events within a recording make the intervals too narrow was
  not read in a source either. Which type an optional key of an event has is
  this helper's own rule.
- Precision on a curated test set does not transfer to the field. In one
  published illustration the same classifier, with the same sensitivity and
  specificity, has a precision of 0.6 where half the cases are positive and
  0.33 where a quarter are. Measure precision on recordings sampled the way
  the detector will be used, or report it as a property of this test set.
- Events cluster within recordings, so the intervals are too narrow. Calls
  from one bout share the caller, the distance and the background, and a
  detector tends to find all of them or none. Read `recordings` to see whether
  a few files carry the result.
- A threshold tuned on the test set is not tested by it. If you tried several
  values of `score_threshold` on these recordings and kept the best, the
  numbers at that value are too good. Choose the threshold on other
  recordings.
- A detector export that is already cut at a minimum confidence truncates the
  ranking. Average precision then covers only the part of the ranking above
  the cut, and the recall it could gain below the cut counts as nothing.
  Counts at a `score_threshold` below the cut are counts at the cut.
- The matching follows the scores and is not the best possible pairing. A
  wide detection with a high score can take the reference event that a
  narrower one needed. Tools that pair events by bipartite matching, such as
  sed_eval and the DCASE evaluation code, can find more pairs on the same
  data, so do not compare numbers across tools.
- With equal scores the order of the input decides which detection is taken
  first, and that can change the counts. Detectors that give few distinct
  scores make this common.
- The offset tolerance is fixed. sed_eval allows the larger of a collar and
  half the length of the reference event, which is more lenient for long
  events. The helper has no rule that depends on the length.
- A detection that spans two reference events takes one of them, and the
  other is missed. Two detections on one reference event give one hit and one
  false positive. Merged and split events therefore count as errors.
- Frequency and channel are ignored. Two events at the same time in different
  bands or on different channels match if their labels are the same.
- Average precision here is not interpolated. Values from tools that smooth
  the curve or sample it at fixed recall levels, such as the COCO code,
  differ.
- The pooled average precision needs scores that mean the same for every
  label. If each label has its own score scale, read the values per label.
- The reference is not the truth. In one study a recognizer found 146 calls,
  2.63 % of the total, that the listeners had missed. Such calls count as
  false positives here.
- With few events the intervals are wide, and they are still the narrow end
  of what is plausible. One hit out of one gives a recall of 1 and a 95 %
  interval from 0.21 to 1.
