---
name: linear-probe-evaluation
description: "Score a linear probe on frozen embeddings against the majority baseline on grouped folds. Use when reporting balanced accuracy or macro-F1 of a classifier trained on Perch, BirdNET or other embeddings, or asking whether it beats guessing the commonest class. Not for matching detections to annotated events (use detector-performance-evaluation) or for building the folds (use grouped-split-design)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Linear probe evaluation

Score a linear probe on frozen embeddings against the majority baseline on grouped folds.

## Input contract

Supply `predictions`, one object per clip, with `fold`, `group`, `label` and
`predicted`. `label` is the true class. `predicted` is the class the probe
assigned. The helper scores the rows you supply. It does not fit a probe and
it does not read embeddings.

Each of those four fields is a name or a whole number from 0 to 1e15. A whole
number may be written as `1.0` or `2e1`, and it is read as that integer. A
name and a number are never the same value: `"1"` and `1` are two classes.
Names are read in Unicode NFC. Two names of one kind that differ only in
spaces or joiners are malformed. Folds are one kind, groups are another, and
true labels and predictions are one kind together.

`predictions` holds 1 to 100000 objects. An empty list is malformed. The
length is checked before any row is read.

Optionally supply `min_balanced_accuracy_gain` and `min_macro_f1_gain`, each
a number from -1 to 1. Leave a key out or give `null` when you have not
chosen it. The helper has no limit of its own, and that gain is then not
judged.

A further key is ignored when it is itself a name and the object does not
hold that name twice. The command reads the file as UTF-8. A byte order mark
at its start is no part of the text. A key that one object holds twice is
malformed, and so is a number with a decimal point or an exponent that a
floating-point number does not hold. The rules are under "Helper" in
`docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Export one row per clip from the out-of-fold predictions. Put the fold,
   the group, the true label and the predicted label in the four fields.
2. Choose both minima before you look at the result. A minimum of 0 asks
   only that the probe is not below the baseline. A probe that always
   predicts the commonest class has gains of exactly 0 and meets it. To ask
   whether the probe beats the baseline, declare minima above 0.
3. Run the local check. It reads one JSON file and does not read audio.
4. Read both gains, and the list of groups that appear in more than one
   fold, before reporting that the probe beat the baseline.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. The
example is invented: seven clips, labels a, b and c, two folds, and group
east in both folds. By hand, the true counts are a 4, b 2 and c 1. The
predicted counts are a 3, b 3 and c 1. The correct counts are a 2, b 2 and
c 0.

Recall is 1/2, 1 and 0. Balanced accuracy is the mean of those recalls,
(1/2 + 1 + 0) / 3 = 1/2. The baseline predicts a for every clip, so its
recall is 1 for a and 0 for b and for c, and its balanced accuracy is 1/3.
The gain is 1/2 - 1/3 = 1/6.

Precision is 2/3, 2/3 and 0. The F1 scores are 4/7, 4/5 and 0, from
2 * P * R / (P + R), which is 0 when a denominator is 0. Macro-F1 is the
mean, (4/7 + 4/5 + 0) / 3 = 16/35. The baseline's F1 scores on the same
three classes are 8/11, 0 and 0, so its macro-F1 is 8/33. The gain is
16/35 - 8/33 = 248/1155.

Both gains are above 0. The only finding is that east is in two folds.

The helper reads each minimum as the decimal that was written and compares
in exact fractions. A gain of 1/2 does not fall below a minimum written as
0.5. The output holds:

- `clip_count`: the number of rows.
- `fold_count`: the number of distinct folds.
- `true_label_count`: how many labels occur as a true label. Call this K.
- `class_count`: how many labels occur as a true label or as a prediction.
  A label that is predicted and never true is in this count.
- `majority_label`: the most frequent true label. A tie keeps the smallest:
  a whole number before a name, whole numbers by value, names by their
  formed text in Python string order. The order of the rows does not decide.
- `balanced_accuracy`: the mean recall of the true labels. A label that is
  predicted and never true is left out, because its true count is 0.
- `baseline_balanced_accuracy`: 1/K. The baseline's recall is 1 for the
  majority label and 0 for every other true label.
- `balanced_accuracy_gain`: the probe's balanced accuracy minus the baseline.
  It is negative when the probe is below the baseline.
- `macro_f1`: the mean of the per-class F1 over the shared class set. This
  is the averaged F1. A class with F1 0 stays in the mean.
- `baseline_macro_f1`: the same mean for a classifier that predicts the
  majority label for every clip, on that same class set.
- `macro_f1_gain`: the probe's macro-F1 minus the baseline. It is negative
  when the probe is below the baseline.
- `groups_in_two_folds`: every group that occurs with more than one distinct
  fold, in the same order as the tie break. The list holds every such group.
  It is `null` when there is one fold, because that check did not run. It is
  an empty list when the check ran and no group was shared.

Each computed score is the float nearest to the fraction. A reason prints
six decimals of that float. A name in a reason is written as JSON writes
text: in double quotes, with a backslash before a double quote and before a
backslash. A whole number is written as digits, without quotes. The outcomes
are:

- `finding`: a group is in two or more folds, or a gain is below its
  declared minimum. A finding is reported even when another check could not
  be judged. The counts and the scores are still returned.
- `undetermined`: a minimum was not declared; there is one fold, so a group
  in two folds was not checked; or there is one true label, so the result
  cannot be a pass. One fold skips only the group check. The gains are still
  judged. One true label does not hide a gain that is below its minimum.
- `pass`: both minima were declared, both gains meet them, there are at
  least two folds and no group is in two of them, and there are at least
  two true labels.

A value equal to its limit does not fail. The comparison uses the fractions,
so a finding can print two numbers that look the same at six decimals.
Reasons name every finding and then every check that did not run, in this
order: the shared groups, a balanced-accuracy gain below its minimum, a
macro-F1 gain below its minimum, one fold, one true label, then a minimum
that was not declared. Group lines stop at 20, and the next line counts the
rest: `1 more groups are not listed`.

## Interpretation and handoff

A `pass` means both gains meet the minima you set, every group stays inside
one fold, and there is more than one true label. With minima of 0 or below
it does not mean the probe beat the baseline, because a gain of 0 passes. It
does not mean the probe was trained without leakage of another kind, and it
does not replace a grouped interval.

With a `finding`, do not report the probe as having beaten the baseline, and
do not treat a shared group as a grouped split. A negative gain is a probe
below the baseline. A minimum of 0 makes that a finding.

An `undetermined` result still returns every score. Declare the missing
minimum, or say why one fold or one true label kept the result from being a
pass. Balanced accuracy on one true label is the recall of that label, and
the baseline is 1, so a recall below 1 is a negative gain.

Return the minima and why you chose them, and the whole output. The helper
does not echo the rows.

## Related skills

- `perch-embeddings`: when the question is the embedding of a clip, not the score of a classifier trained on embeddings.
- `grouped-split-design`: when the question is how to build folds that keep each group inside one fold.
- `data-leakage-audit`: when the question is whether the same recording or individual appears on both sides of a split.
- `clustered-resampling-inference`: when the question is an interval that keeps every clip of one group together.
- `recorder-site-shortcut-probe`: when the question is how much of a classification score a site or a recorder alone could explain, rather than whether the probe beats the majority baseline.

## Gotchas

- Six rows of `references/sources.md` are marked `no`. The shared class set,
  the tie break, the gain, and the group check are rules of this helper. No
  opened source defines them. The numeric ranges, the six decimals and the
  20 group lines are bounds of this helper. The command's refusal of a
  repeated key, of a number a float does not hold, and of a second byte
  order mark is the repository contract, and RFC 8259 was not reopened
  here. The tests check these.
- The baseline's balanced accuracy is 1/K because the average runs over true
  labels only. An extra predicted label contributes 0 to both macro-F1
  scores and is left out of balanced accuracy. Opitz and Burst define the
  class set as one classifier's own set and do not discuss a baseline.
- Equation (3), the F1 of averages, is not computed. The macro-F1 here is
  the averaged F1, their equation (2).
- The scores are one confusion table over all rows, not one table per fold.
- There is no built-in numeric threshold. Without both minima the outcome
  cannot be `pass`.
- One true label cannot be a `pass`. A gain below its minimum is still a
  finding, and both reasons are returned.
- One fold makes `groups_in_two_folds` null. The gains are still returned
  and still judged.
- A reason prints six decimals. The comparison uses the exact fractions, so
  a finding can show a gain and a minimum that look the same.
- At most 100000 rows. The helper reads them once. The group list can name
  one group per row; the reasons of that check stop at 20 lines plus a count.
