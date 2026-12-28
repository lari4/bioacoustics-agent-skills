---
name: grouped-split-design
description: "Build a stratified split in which each individual, site, recorder and date stays inside one test fold. Use when assigning clips to folds before a model is scored. Not for a split that already exists (use data-leakage-audit)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Grouped split design

Build a stratified split in which each individual, site, recorder and date stays inside one test fold.

## Input contract

Supply `factors`, `label`, `n_splits`, `seed` and `records`. `factors` is a
list of 1 to 8 field names. `label` is the name of the class field, and it
must not be one of the factors. Each record is an object with every factor
and the label. `records` holds 2 to 20000 objects. `n_splits` is a whole
number from 2 to 20. `seed` is a whole number from 0 to 4294967295. A further
key is ignored when it is itself a name and the object does not hold that
name twice. Names are read in Unicode NFC. Two names of one kind that differ
only in spaces or joiners are malformed. A date or an identifier written as
a JSON number is malformed: pass it as text.

`n_splits` squared, times the number of distinct labels, times the number of
groups, must be at most 80000. Two splits, one label and 20000 groups meet
that bound exactly. The helper has no caller-set cutoff for a group size or
for a missing label. Both checks always run.

The command reads the file as UTF-8. A byte order mark at its start is no
part of the text. A key that one object holds twice is malformed, and so is a
number a floating-point number does not hold. The rules are under "Helper"
in `docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Name every factor that must not sit on both sides of a fold: individual,
   site, recorder, date, or the subset the table actually has. Put the class
   in the label field.
2. Choose `n_splits` and `seed` before you look at the assignment.
3. Run the local check. It reads one JSON file and does not read audio.
4. Give the training script the `groups` list. A record belongs to the one
   group that contains each of its factor values. With a `finding`, read the
   reasons before training.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. The
example is invented. Seven records use the factors individual, site, recorder
and date. Three records are individual a at east on r1, dates d1, d2 and d3,
label song. Two are individual b at west on r2, dates d4 and d5, label call.
One is c at north on r3, date d6, label song. One is d at south on r4, date
d7, label call. `n_splits` is 2 and `seed` is 1.

Records that share a factor value are one group, including through a chain.
The three dates of a are one group, and so are the two dates of b. Nothing
links a, b, c and d, so there are four groups. In code-point order of their
factor values they are a, b, c and d, numbered 0, 1, 2 and 3. Labels in that
order are call then song. The class counts are call 0 and song 3 for group 0,
call 2 and song 0 for group 1, call 0 and song 1 for group 2, and call 1 and
song 0 for group 3.

The population standard deviation of a pure group's two class counts equals
half its size: 3/2, 1, 1/2 and 1/2. Groups 0 and 1 are placed first. Their
order does not depend on the seed. Groups 2 and 3 share a deviation, so the
seed orders them, and both orders are checked below. They land on the same
folds either way.

An empty pair of folds gives both sides the same score, so group 0 goes to
fold 0, the lower index. Adding group 1 to either fold scores 17/48. Fold 0
already holds 3 records and fold 1 holds 0, so group 1 goes to fold 1.

If group 2 is next, adding it to fold 0 scores 5/12 and adding it to fold 1
scores 7/24, so it goes to fold 1. Group 3 then scores 5/24 on fold 0 and
3/8 on fold 1, so it goes to fold 0. If group 3 is next instead, it scores
13/48 on fold 0 and 7/16 on fold 1, so it goes to fold 0, and group 2 then
scores 1/3 on fold 0 and 5/24 on fold 1, so it goes to fold 1.

Fold 0 tests groups 0 and 3: 3 song and 1 call, and trains on the other 1
song and 2 call. Fold 1 tests groups 1 and 2: 2 call and 1 song, and trains
on the other 1 call and 3 song. Every side has both labels. The equal-split
limit is 4, because 7 is odd, and the largest group has 3 records. The
outcome is `pass`.

Draws use only `random.Random(seed).random()`. The output holds:

- `record_count`, `group_count` and `label_count`.
- `n_splits`, `seed` and `fold_record_limit`. The limit is the larger fold
  size in the KFold note: one more than the quotient when the record count
  does not divide evenly, and the quotient when it does.
- `labels`, each label with its record count, in code-point order.
- `groups`, in code-point order of factor values. Each has `group`, `fold`,
  `records`, `factors` and the labels it actually holds. `factors` are in
  code-point order of the factor name, and the values are too.
- `folds`. Each has `fold`, `group_count`, `record_count` and every label
  with `test_records` and `train_records`.

The outcomes are:

- `finding`: some group has more records than `fold_record_limit`, or some
  test fold or its train side is missing a label that the table contains.
  The assignment is still returned. A group whose size equals the limit is
  not above it. `reasons` names every group above the limit, then the first 20
  missing labels, and then says in one line how many more there are. A label
  is written there as JSON writes text: in double quotes, with a backslash
  before a double quote and before a backslash. `folds` holds the counts of
  all of them.
- `pass`: no group is above the limit, and every test fold and every train
  side contains every label.

There is no `undetermined` result. A split that cannot be built is
malformed: `n_splits` above the number of groups, or above the record count
of every label, raises `ValueError` and returns nothing.

## Interpretation and handoff

A `pass` means the named factors do not cross a test fold and each fold's
test and train sides contain every supplied label. It does not mean the model
will generalize, and it does not score the model.

With a `finding`, do not ignore an oversized group by splitting its records.
Those records share a factor value, so splitting them puts that value on
both sides. A missing label means that fold cannot score that class, or
cannot train on it. Fewer folds, or a factor list that does not chain the
whole table into one group, is the usual next design.

Return the factor list, the seed, the group assignment and the reasons.
Keep identifiable recordings and sensitive locations private.

## Related skills

- `data-leakage-audit`: when a split already exists and the question is whether a group appears on both sides.
- `clustered-resampling-inference`: when the question is an interval or a p-value that keeps each individual's clips together, rather than which fold to train on.
- `linear-probe-evaluation`: when the question is whether a linear probe on exported predictions beats the majority baseline, rather than how to assign the folds.
- `recorder-site-shortcut-probe`: when the question is how much of a classification score a site or a recorder alone could explain, rather than which fold to train on.

## Gotchas

- The group rule is not in StratifiedGroupKFold. That class receives one
  group id per row. This helper builds the ids: records that share a value
  of any named factor are one group, and the link chains. The same spelling
  on two different factors does not link them. Two dates from one individual
  stay together. Two individuals from one site stay together, even when the
  question was only the individual.
- The placement follows the method body of StratifiedGroupKFold in
  scikit-learn 1.10.0, file `_split.py` at commit 052964d31. The class text
  says GroupKFold balances the number of distinct groups. The GroupKFold
  method in the same file weights folds by sample count when it does not
  shuffle, and splits the group list when it does. This helper follows the
  StratifiedGroupKFold method, not that sentence.
- The source ties fold scores with `np.isclose`. This helper computes a score
  with 50 digits and ties two scores that are equal at 40 decimals, so the
  noise in the last digits of the square roots does not choose a fold. A
  larger gap that `np.isclose` would ignore can choose a different fold than
  scikit-learn.
- The source shuffles with NumPy, and only when shuffle is true. This helper
  always permutes with `random.Random(seed).random()` before the stable
  deviation sort. The seed changes the order of groups that share a
  deviation. It does not reproduce a NumPy shuffle.
- A group larger than the equal-split fold is a finding, and it is still
  given a fold. GroupKFold does not raise for that group. A label missing
  from one side of a fold is a finding. The source only warns when the
  smallest class has fewer members than `n_splits`.
- Both checks always run, so the outcome is `pass` or `finding`. There is
  no caller-set limit to leave undeclared. A size equal to
  `fold_record_limit` does not fail.
- At most 8 factors, 20000 records and 20 splits. The product of the squared
  split count, the label count and the group count is at most 80000. The
  output lists groups and folds, not one row per record times per fold.
