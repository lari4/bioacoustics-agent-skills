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
  `end_s` and `label`. A time is a number of seconds, at most 1e10 in size.
- `detections`: a list of the events that the detector reported for the same
  recordings, in the same format. Each also needs `score`, a number where
  higher means more confident, at most 1e12 in size. Any scale will do, such
  as a confidence from 0 to 1 or a logit.
- `match`: the rule that says when a detection and a reference event are the
  same event. It is one of:
  - `{"method": "iou", "threshold": 0.5}`: the time the two share, divided by
    the time either covers, is at or above `threshold`. The threshold is above
    0 and at most 1.
  - `{"method": "onset_offset", "onset_tolerance_s": 0.2,
    "offset_tolerance_s": 0.2}`: the starts differ by no more than the first
    tolerance and the ends by no more than the second. Each tolerance is from
    0 to 1e10, in seconds.
- `score_threshold`: the counts use the detections whose score is at or above
  it. A number, at most 1e12 in size.
- `confidence_level`: the level of the intervals, above 0 and below 1, such as
  0.95. Every float between the two is allowed and is taken as it is
  written. The largest, 0.9999999999999999, has the quantile 8.30. Towards 0
  the quantile goes to 0 and both limits close on the proportion itself.

Optionally supply `minimum_precision` and `minimum_recall`, the lowest values
you accept for every label, each above 0 and at most 1. Leave one out or give
`null` if you have not chosen it. The outcome is then `undetermined`, unless
the other one is missed. The helper has no limit of its own.

Either list may be empty. If both are, there is no label to evaluate and the
outcome is `undetermined`.

Events match only within one recording and one label. Times count from the
start of the recording.

A `recording` and a `label` are names. A name is 1 to 1000 characters, and
each of them is of one of three kinds. The first is a character that shows:
Python's `str.isprintable()` says so for letters, marks, numbers, punctuation
and symbols. The second is a space: one of the 17 space characters of Unicode
(General Category Zs), such as U+0020, the no-break space U+00A0 and the
ideographic space U+3000, and any number of them may stand together, as in
the path of a file. The third is a joiner, U+200C or U+200D, which the
spelling of Persian and Sinhala words needs. A space or a joiner stands
inside a name and at neither of its ends. Nothing else is part of a name: a
tab, a line end, a zero-width space, a soft hyphen, a character for private
use and every other control or format character, a character that Unicode
does not draw and that Python still calls printable (the grapheme joiner
U+034F, a variation selector such as the U+FE0F of an emoji, a Hangul filler,
a Khmer inherent vowel), and the blank Braille pattern U+2800. A text with
one of these is malformed, and so is an empty one. The error names the first
such character by its place and its code point: `reference 1: recording:
character 7 of 14, U+00AD, is no part of a name`, and `... is no part of a
name at an end of it` for a space or a joiner at an end. The helper does not
trim or repair a name: `song ` with a space at its end is not read as `song`.
Which characters show is what the Python that runs the helper knows, so a
character newer than its Unicode tables does not show; the spaces and the
joiners are fixed lists.

The helper makes one change to a name. It reads it in Unicode normal form C
(NFC), so that two spellings that Unicode defines as the same text, such as
`é` as one character and as `e` with a combining accent, are one name. The
1000 characters and the place in an error are counted in that form, and
`labels`, `recordings` and `reasons` carry it. Case and the letters
themselves tell names apart: `song`, `Song` and `so ng` are three labels.

Two names can differ and look the same: `song` and `song` with a joiner
between two of its letters, or `rec 01.wav` with one space, with two, or with
another kind of space. Each of them alone is a name, and the output carries
it with its joiners and its spaces. Two recordings, or two labels, that
differ only in their joiners, or in how many or which spaces stand at one
place, are malformed together, wherever in the two lists they stand:
`recording 'rec  01.wav' and 'rec 01.wav' differ only in spaces or joiners`,
with what does not show written as an escape. The helper never counts the two
as two recordings or two labels, which would make a missed event and a false
detection of one event that was found, and never takes them for one. Write
the name one way.

A number is read as the decimal that is written, so 0.1 is one tenth. The
ranges have no smallest size: the helper only compares times and scores, and
two that differ in the last digit of a float are different.

The command reads the file as UTF-8. A byte order mark at its start, which
programs on Windows write, is no part of the text. The rest it reads more
strictly than JSON asks. A key that one object holds twice is malformed, and
so is a number with a decimal point or an exponent that a floating-point
number does not hold, such as `1e-400`, `1e400` or `0.10000000000000001`. The
rules are under "Helper" in `docs/skill-contract.md` of this repository.

The other keys of the shared event format are optional in an event and may be
`null`: `low_hz`, `high_hz`, `channel`, `source_row`, and `score` on a
reference event. They take no part in the matching, so two events of one
recording and label match whatever their channels and frequency bounds are.
One that is present and not `null` is still checked: a frequency is a number
of at most 1e9 in size, a score is a number of at most 1e12 in size, and a
channel or a source row is a whole number from 0 to 1e15. A whole number may
be written with a decimal point or an exponent, as pandas writes a column
that also holds nulls: `1.0` and `2e3` are whole numbers, and `1.5`, `true`
and `"1"` are not.

These are malformed: `reference` or `detections` that is not a list; an event
that is not an object; a `recording` or `label` that is not text or is not a
name as given above; two recordings or two labels that differ only in joiners
or spaces; a time that is not a number or is outside its range; `start_s` not
below `end_s`; a detection whose `score` is missing, not a number or outside
its range; an optional key of an event that is neither `null` nor as given
above; a `match` that is not an object, has an unknown `method` or lacks a
key of its method; a threshold, tolerance, level or minimum outside the range
given above. A number outside its range is malformed wherever the event
stands in its list.

An event without a label is malformed here. `annotation-format-conversion`
writes a `null` label for a blank label cell, and for every event of a Raven
table when no label column was named. Give those events a label first.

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

1. It takes the detections from the highest score down. Of detections with
   equal scores the one that starts earlier goes first, and of those the one
   that ends earlier.
2. For each it looks at the reference events of the same recording and label
   that no detection has taken yet, and keeps those that meet the match rule.
3. The detection takes the one with the largest share of common time, whatever
   the method. Of several with the same share it takes the one that starts
   earlier, and of those the one that ends earlier.
4. A detection that takes a reference event is a hit. A reference event is
   taken at most once.

No step looks at the place of an event in its list, so the output is the same
for every order of `reference` and of `detections`. Two events that are equal
in everything a step compares can stand in for each other.

The time and the memory grow about in proportion to the number of events. One
long event, a low IoU threshold or many labels do not change that. What would
is a pile of events that all lie within reach of each other in one recording
and label: many events on the same seconds, or an onset tolerance as long as
the recording. A detection and a reference event are within reach when each
starts before the other ends under the IoU rule, and when their starts are
no farther apart than the onset tolerance under the other rule. Every such
pair is looked at, so the helper reads at most 1000000 of them in one input:
1000 detections on 1000 reference events at the same time are the most, and
an input with more is malformed input, with the message "more than 1000000
pairs of events are within reach". Split such an input by recording or by
label and evaluate each part.

The output grows in proportion to the input as well. A label is written once
in `labels` and in at most two reasons, and a recording once in `recordings`.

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
    Each is `null` when its metric is `null`. The limits are worked out in
    floats, which hold about 15 digits, so a limit that lies within 1e-12 of
    the middle between two six-decimal numbers can be rounded either way.
  - `average_precision`: the sum, over the distinct scores from the highest
    down, of the recall gained at that score times the precision of all
    detections at or above it. It uses every detection and does not depend on
    `score_threshold`. It is 0 when the label has reference events and no
    detection, and `null` when it has no reference event. Each term of the
    sum is cut off after 256 binary places, about 77 digits, before the sum
    is given as a float.
- `pooled`: the same nine values with the events of all labels counted
  together. The matching is unchanged, so a detection still matches only an
  event with its own label. The pooled average precision puts the detections
  of all labels in one ranking.
- `recordings`: an object with one entry per recording that occurs in either
  list, in the order of the names, with the three counts only.

The outcome is decided label by label. The pooled values do not enter it. The
outcomes are:

- `finding`: for at least one label, a precision or a recall that has a value
  is below its declared minimum. Each such label is named in `reasons`, as
  Python writes text: in single quotes, or in double quotes when the label
  holds a single quote and no double one, with a backslash before a
  backslash, and before a single quote of a label that holds both kinds. The
  value compared is the number in the result, which is the float nearest to
  the ratio of the two counts. A minimum copied from a result, such as
  0.7142857142857143 for 5 of 7, is therefore met by that result. `reasons`
  prints both numbers with six decimals, so a value just below its minimum
  can print the same as the minimum.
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

- Thirteen rows of `references/sources.md` are marked `no`. No source read
  states how to match by score under the `onset_offset` rule, which detection
  goes first and which reference event wins in a tie, that F1 has no value
  when precision or recall has none, the two edge cases of average precision,
  or that a metric is compared with its minimum as the number in the result.
  The pooled average precision carries a definition from classification over
  to events. That events within a recording make the intervals too narrow was
  not read in a source either. Which type and range an optional key of an
  event has, the ranges of the other numbers, what a name is, that two names
  which differ only in joiners or spaces are malformed together, the 256
  binary places of average precision, the largest number of pairs of events
  within reach and what the command refuses when it reads the file are this
  helper's own rules.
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
- With equal scores the detection that starts earlier is taken first. That
  is a rule of this helper and not of the detector, and another rule could
  give other counts. Detectors that give few distinct scores make such ties
  common. The COCO code takes equal scores in the order of its input, so its
  counts can differ from these and can change when the rows are sorted.
- Names are not cleaned. `Song` and `song` are two labels, and `a.wav` and
  `A.WAV` are two recordings. A name with a space at an end or with a tab is
  malformed input and is not repaired. So are two names that differ only in
  joiners or spaces, such as `rec 01.wav` and the same with two spaces: the
  helper takes them neither for two names nor for one. Only the two Unicode
  spellings of one accented letter are read as the same. Bring the names of
  both lists to one spelling before the check.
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
