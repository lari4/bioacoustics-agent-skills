---
name: recorder-site-shortcut-probe
description: "Measure how much of a classification score recorder or site alone could explain. Use when asking whether a classifier learned the microphone, the habitat or the background, or how far accuracy falls on a held-out site or recorder. Not for labels predicted by which animal is calling (use individual-identity-control) or for imbalance of a factor between two groups (use confounder-detection)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Recorder site shortcut probe

Measure how much of a classification score recorder or site alone could explain.

## Input contract

Supply `factor`, the name of the nuisance field, and `rows`, one object per
clip. Each row carries `label` and the factor field. It may also carry
`predicted_pooled` and `predicted_held_out`. The second of those is the
model's own prediction from folds that hold out one whole factor value. The
helper scores the rows you supply. It does not fit a classifier and it does
not run the folds.

`factor` is a name of 1 to 1000 characters. It must not be `label`,
`predicted_pooled` or `predicted_held_out`. A factor name that no row carries
is malformed.

Each of `label`, the factor value, and a prediction that is present is a
name or a whole number from 0 to 1e15. A whole number may be written as
`1.0` or `2e1`, and it is read as that integer. A name and a number are
never the same value: `"1"` and `1` are two labels. Names are read in
Unicode NFC. Two names of one kind that differ only in spaces or joiners are
malformed. Labels and predictions are one kind together. Factor values are
another kind. A label and a factor value that differ only in spaces are
allowed.

`rows` holds 1 to 100000 objects. An empty list is malformed. The length is
checked before any row is read. A prediction column present in some rows
only is malformed. One column on every row and the other on none is
accepted, and the drop is then not computed. A prediction that is `null` is
the same as one that is left out, so a column that is `null` on every row is
an absent column.

Optionally supply `max_lookup_gain` and `max_held_out_drop`, each a number
from 0 to 1. Leave a key out or give `null` when you have not chosen it. The
helper has no limit of its own, and that check is then not judged.

A further key is ignored when it is itself a name and the object does not
hold that name twice. The command reads the file as UTF-8. A byte order mark
at its start is no part of the text. A key that one object holds twice is
malformed, and so is a number with a decimal point or an exponent that a
floating-point number does not hold. The rules are under "Helper" in
`docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Name the nuisance field, such as site or recorder, in `factor`.
2. Put one row per clip, with the true label, the factor value, and, when
   you have them, the pooled prediction and the prediction from a fold that
   held that factor value out.
3. Choose both maxima before you look at the result. A maximum of 0 asks
   whether the factor beats the majority, and whether accuracy falls on the
   held-out factor.
4. Run the local check. It reads one JSON file and does not read audio.
5. Read `lookup_gain` and `held_out_drop` before treating the score as free
   of a site or recorder shortcut.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. The
example is invented: six clips, factor `site`. Three clips are river with
label a. Two are forest with label b. One is forest with label a. The pooled
prediction matches every label. The held-out prediction matches the third
river clip and the forest clip labelled a, and misses the other four.

By hand, N is 6. Label a is on four clips and b on two, so the majority
label is a and the majority accuracy is 4/6 = 2/3. river is a, a, a, so its
chosen count is 3. forest is b, b, a, so its chosen label is b and its
chosen count is 2. The lookup is correct on five clips. Lookup accuracy is
5/6. The lookup gain is 5/6 - 4/6 = 1/6. Pooled accuracy is 1. Held-out
accuracy is 2/6 = 1/3. The held-out drop is 1 - 1/3 = 2/3. Both differences
are above 0.

The helper reads each maximum as the decimal that was written and compares
in exact fractions. A gain of 1/2 does not exceed a maximum written as 0.5.
The output holds:

- `factor`: the factor name, in Unicode NFC.
- `row_count`: N, the number of rows.
- `factor_value_count`: how many distinct factor values occur.
- `majority_label`: the most frequent true label. A tie keeps the smallest:
  a whole number before a name, whole numbers by value, names by their
  formed text in Python string order. The order of the rows does not decide.
- `majority_accuracy`: that label's count divided by N.
- `lookup_accuracy`: the sum of the chosen counts, one per factor value,
  divided by N. For each factor value the chosen label is its most frequent
  true label, with the same tie break.
- `lookup_gain`: lookup accuracy minus majority accuracy. It is never
  negative. The lookup is scored on the rows it was built from.
- `lookups`: one pair per factor value, the value and then the chosen label,
  in the same order as the tie break. The list holds the chosen label only
  and does not show whether it was tied. To find a tie, count the labels in
  the rows. The accuracy uses the tied count, so the choice does not change it.
- `pooled_accuracy`: the count of rows whose `predicted_pooled` equals the
  label, divided by N. It is `null` when that column is absent.
- `held_out_accuracy`: the same count for `predicted_held_out`. It is `null`
  when that column is absent.
- `held_out_drop`: pooled accuracy minus held-out accuracy. It is `null`
  when either column is absent. It is negative when the held-out column is
  the more accurate of the two.

Each computed number is the float nearest to the fraction. A reason prints
six decimals of that float. A name in a reason is written as JSON writes
text: in double quotes, with a backslash before a double quote and before a
backslash. A whole number is written as digits, without quotes. The outcomes
are:

- `finding`: there are two or more factor values and `lookup_gain` exceeds
  `max_lookup_gain`, or both prediction columns are present and
  `held_out_drop` exceeds `max_held_out_drop`. A finding is reported even
  when another check could not be judged. The counts and the scores are
  still returned.
- `undetermined`: the factor has one value, so the lookup was not judged; a
  maximum was not declared; or a prediction column is absent, so the drop
  was not computed. One factor value skips only the lookup judgment. The
  drop is still judged. An absent column skips only the drop. The lookup is
  still judged when the factor has two or more values.
- `pass`: the factor has at least two values, both maxima were declared,
  both prediction columns are present, and neither difference exceeds its
  maximum.

A value equal to its limit does not fail. The comparison uses the fractions,
so a finding can print two numbers that look the same at six decimals.
Reasons name every finding and then every check that did not run, in this
order: the lookup gain, the held-out drop, one factor value, an undeclared
lookup maximum, absent prediction columns, an undeclared drop maximum. The
reasons are a fixed set of at most four lines. They do not grow with the
rows. A negative drop does not exceed a maximum of 0 or more, so it is not
a finding. One true label is not a separate check.

## Interpretation and handoff

A `pass` means the lookup gain and the held-out drop are within the maxima
you set, both prediction columns were supplied, and the factor has more
than one value. It does not mean the classifier ignored the microphone, the
habitat or the background.

With a `finding`, do not treat the score as free of a site or recorder
shortcut. The lookup was scored on the rows it was built from, so the gain
is an upper bound, not a prediction on held-out rows. A negative drop means
the held-out column was more accurate than the pooled column. A maximum of
0 makes a positive drop a finding and leaves a negative drop as no finding.

An `undetermined` result still returns every number that could be computed.
A missing accuracy and the drop are `null`. Declare the missing maximum, or
say why one factor value or a missing column kept the result from being a
pass.

Return the factor, the maxima and why you chose them, and the whole output.
The helper does not echo the rows.

## Related skills

- `individual-identity-control`: when the question is whether the label is predicted by which animal is calling.
- `confounder-detection`: when the question is whether a factor is unbalanced between two groups.
- `grouped-split-design`: when the question is how to build folds that keep each site or recorder inside one fold.
- `linear-probe-evaluation`: when the question is whether a linear probe on frozen embeddings beats the majority baseline.

## Gotchas

- Six rows of `references/sources.md` are marked `no`. The opened text of
  Stowell and colleagues speaks of the site and the background only. It
  does not say the classifier learns the recorder. Two open device-mismatch
  texts were read, and neither says a classifier learns the recorder or the
  microphone. Roch and colleagues (2015) was not opened. The lookup gain,
  including scoring the lookup on its own rows, the tie break, and the
  held-out drop are rules of this helper. No opened source defines them.
  The numeric ranges, the six decimals and the four reason lines are bounds
  of this helper. The command's refusal of a repeated key and of a number a
  float does not hold is the repository contract, and RFC 8259 was not
  reopened here. The tests check these.
- The lookup is an upper bound. Leave-one-out is not used. A gain above its
  maximum says the factor could explain that much of the labels on these
  same rows. It does not say how the model would score a new site.
- A tie keeps the smallest label, and `lookups` shows the choice. The
  accuracy uses the tied count, so another choice among the tied labels
  would print the same accuracy.
- There is no built-in numeric threshold. Without both maxima, both
  prediction columns and two factor values, the outcome cannot be `pass`.
- One factor value makes the lookup gain 0. The lookup is still not judged,
  and the drop is still judged. A drop above its maximum is a finding, and
  both reasons are returned.
- A prediction column on some rows only is malformed. A column on every row,
  with the other column on none, leaves the drop and the missing accuracy
  `null`.
- A whole number outside 0 to 1e15, a boolean, or a whole number a float
  does not hold is malformed. The message is a `ValueError`. The helper
  does not let that number become an `OverflowError`.
- A reason prints six decimals. The comparison uses the exact fractions, so
  a finding can show a gain and a maximum that look the same.
- At most 100000 rows. The helper reads them once. The lookup list names
  one factor value per distinct value. The reasons do not grow with the
  rows, and there are at most four of them.
