---
name: clustered-resampling-inference
description: "Compare cluster bootstrap intervals and cluster-label permutation p-values with the naive observation-level results. Use when several clips from one playback, site or individual should stay together in an interval or a p-value. Not for an exact sign-flip of paired differences (use permutation-testing) or for an effective sample size (use pseudoreplication-audit)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Clustered resampling inference

Compare cluster bootstrap intervals and cluster-label permutation p-values with the naive observation-level results.

## Input contract

Supply `clusters`, `seed` and `interval`. Each cluster has `name`, `label` and
`values`, the numbers from that cluster. The clusters must use exactly two
labels. `clusters` holds 2 to 2000 objects. Each `values` list holds 1 to
10000 numbers, and together the clusters hold 2 to 20000 observations. A
value is 0 or from 1e-6 to 1e6 in size, and it may be negative. A further key
is ignored when it is itself a name and the object does not hold that name
twice. Names are read in Unicode NFC. Two names of one kind that differ only
in spaces or joiners are malformed.

`seed` is a whole number from 0 to 4294967295. `interval` is the central
level of the bootstrap interval, from 0.5 to 0.99. Optionally supply
`resamples`, `min_clusters` and `alpha`. Leave `resamples` out or give `null`
to use 999. `resamples` is a whole number from 1 to 20000, and `resamples`
times the number of observations is at most 200000, so the default allows at
most 200 observations. `min_clusters` is a whole number from 2 to 1e15.
`alpha` is a number from 1e-6 to 1. Leave `min_clusters` or `alpha` out, or
give `null`, when you have not chosen it. The helper has no minimum and no
alpha of its own. `min_clusters` counts the clusters of both labels
together. A label with a single cluster is accepted, and the outcome is then
never `pass`.

Before any draw, clusters are sorted by name and the values inside a cluster
are sorted from low to high. The result does not depend on the order in the
file. The difference is the mean of the label that is later in code-point
order minus the mean of the label that is earlier. Observations are pooled,
so a cluster with more values weighs more.

The command reads the file as UTF-8. A byte order mark at its start is no
part of the text. A key that one object holds twice is malformed, and so is a
number a floating-point number does not hold. The rules are under "Helper"
in `docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Give each independent unit one cluster: one individual, one site or one
   playback. Put every clip from that unit in its `values`, and put the
   group label on the cluster, not on each clip.
2. Choose `interval`, `resamples`, `min_clusters` and `alpha` before you look
   at the result. `min_clusters` is the smallest number of clusters you still
   want to interpret. `alpha` is the p-value you will compare.
3. Run the local check. It reads one JSON file and does not read audio.
4. Read the cluster interval and `cluster_p` beside the naive ones. A naive
   result that is more decisive is not a substitute for the cluster result.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. The
example is invented. In name order the clusters are ann with control values
0 and 2, bee with control value 2, cy with playback values 4 and 8, and dee
with playback value 6. `seed` is 5, `resamples` is 4, `interval` is 0.5, `min_clusters` is 2 and
`alpha` is 0.25.

By hand, the control mean is (0 + 2 + 2) / 3 = 4/3 and the playback mean is
(4 + 8 + 6) / 3 = 6, so the difference is 14/3. The first cluster resample of
seed 5 draws cy, cy, dee and dee. It has no control and is dropped. The
second draws each cluster once, 14/3. The third draws dee, cy, dee and ann:
control is 0 and 2, mean 1, and playback is 6, 4, 8 and 6, mean 6, so the
difference is 5. The fourth draws bee, ann, cy and cy: control mean 4/3 and
playback mean 6, again 14/3. The three defined differences sorted are 14/3,
14/3 and 5. At level 0.5 the tail share is 1/4, the integer part of
(1/4) * 3 is 0, and the interval is the first and the last defined value,
14/3 to 5. The four naive resamples of the six observations give 6, 6, 4 and
22/5. The integer part of (1/4) * 4 is 1, so the naive interval is the second
and the third in order, 22/5 to 6. Both stand above 0.

The four cluster-label permutations have absolute differences 1/2, 2, 1/2 and
2, and the four observation-label permutations 2/3, 2/3, 2/3 and 2. None is
at least 14/3, so `cluster_p` and `naive_p` are both (1 + 0) / 5 = 1/5. Both
are below 0.25. Each label has 2 clusters, and 4 clusters is not below 2. The
outcome is `pass`.

Draws use only `random.Random(seed).random()`. An index among n items is the
integer part of that draw times n. Permutations are Fisher-Yates from the
last position. The stream is the cluster bootstrap, then the naive
bootstrap, then the cluster permutations, then the observation permutations.
A dropped resample still consumes its draws. The output holds:

- `cluster_count` and `observation_count`. `cluster_count_low` and
  `cluster_count_high` are the clusters of `label_low` and of `label_high`.
- `label_low` and `label_high`, in code-point order, and
  `observed_difference`, the signed difference of their means.
- `cluster_interval` and `naive_interval`: the rank interval, or `null` when
  every resample of that kind missed a label. Defined counts are
  `defined_cluster_resamples` and `defined_naive_resamples`.
- `cluster_p` and `naive_p`: (1 + hits) / (1 + resamples), where a hit is a
  permutation whose absolute difference is at least the observed absolute
  difference. The 1 counts the observed assignment.
- `resamples`, `seed`, `interval`, `min_clusters` and `alpha`, echoing what
  was used. An omitted limit is `null`.

Each number is the float nearest to the fraction. A reason prints six
decimals. A label is written there as JSON writes text: in double quotes, with
a backslash before a double quote and before a backslash. The outcomes are:

- `finding`: `cluster_count` is below `min_clusters`; or both intervals were
  compared and they disagree on whether 0 is inside; or `alpha` was declared
  and the two p-values disagree on whether the p-value is below `alpha`.
  Counts and both results are still returned.
- `undetermined`: `min_clusters` or `alpha` was not declared, or a bootstrap
  produced no resample that kept both labels, so that interval is `null` and
  was not compared; or a label has a single cluster, so the intervals were not
  compared; or `alpha` is at or below 1 / (1 + `resamples`), the smallest
  p-value there can be, so the p-values were not judged.
- `pass`: both limits were declared, both intervals were compared, the
  intervals agree about 0, the p-values agree about `alpha`, and the cluster
  count is not below `min_clusters`.

A p-value equal to `alpha` is not below it. An interval endpoint of 0 is
inside the interval. Both comparisons use the fractions.

## Interpretation and handoff

A `pass` means the cluster result and the naive result agree at the limits
you set, and you have at least as many clusters as you required. It does not
mean the difference is real, and it does not replace a model that keeps the
clusters.

Whatever the outcome, if `cluster_count_low` or `cluster_count_high` is 1, do
not report the cluster interval as a result. It is too narrow, and with one
cluster in each label its width is zero. Say that the label has one cluster
and that the intervals were not compared, and add clusters.

With a `finding`, and at least two clusters in each label, report the cluster
interval and `cluster_p`, not the naive ones. A naive interval that excludes 0
while the cluster interval includes it is the usual cost of treating clips as
replicates. A cluster count below `min_clusters` means you asked not to
interpret so few clusters; the intervals are still computed.

An `undetermined` result still returns every number that could be computed.
Declare the missing limit. Raise `resamples` if every resample missed a label
or if no p-value could fall below `alpha`. Return the clusters, the seed, the
limits and why you chose them, and the whole output.

## Related skills

- `permutation-testing`: when the data are paired differences and the test is the exact sign flip of at most 18 pairs.
- `pseudoreplication-audit`: when the question is how many independent units the clips represent, rather than an interval or a p-value.
- `grouped-split-design`: when the question is which clips may share a test fold, rather than an interval or a p-value.
- `linear-probe-evaluation`: when the question is whether a linear probe on frozen embeddings beats the majority baseline on grouped folds, rather than an interval or a p-value.

## Gotchas

- Field and Welsh define the cluster bootstrap as simple random sampling of
  whole clusters with replacement, each of the g clusters with probability
  1/g, and no permutation inside a selected cluster. The text read here does
  not state a percentile interval, a p-value, a naive observation bootstrap,
  or a minimum number of clusters. Those rows in `references/sources.md` are
  marked `no`, and so are the two rows of the paper itself: the direct PDF
  download returned 403, and the definition was read only from the PDF text a
  search index returned.
- A label with one cluster has no variance between clusters to resample.
  Every resample that keeps the label holds copies of that one cluster, so its
  mean never moves. With one cluster in each label the cluster interval has
  width zero, whatever the spread inside the clusters. The interval is still
  returned, and it is not compared with the naive one.
- The smallest p-value is 1 / (1 + `resamples`). An `alpha` of 0.05 needs at
  least 20 resamples, and the bound on the product then allows at most 10000
  observations.
- Mundry and Sommer, in the abstract that is open, say that a discriminant
  analysis of several calls from each subject is pseudoreplication and that
  a permutation procedure is the alternative. The steps of that procedure
  are not in the text opened here. This helper permutes two labels for a
  difference of means. It does not run a discriminant analysis.
- Their variance results are stated for equal cluster sizes. This helper
  keeps an unequal cluster whole and pools its values. It does not report
  those variances.
- A resample that misses a label is dropped, not redrawn. The interval is
  the rank interval of the resamples that kept both labels. With three
  defined resamples and level 0.5 that is the lowest and the highest.
- There is no built-in minimum and no built-in alpha. Without both, the
  outcome cannot be `pass`. The paper says the cluster bootstrap becomes
  consistent as the number of clusters increases, and the text read here
  gives no cutoff. `min_clusters` is the cutoff you declare.
- The p-value adds the observed assignment in the numerator and the
  denominator. It is not the share of permutations alone, and it is not the
  exact enumeration that `permutation-testing` uses.
- The reported difference keeps its sign. The p-value uses the absolute
  difference, so a permutation that flips the sign by the same amount counts.
- Reasons print six decimals. The comparison uses the exact fractions, so a
  p-value can sit below `alpha` while both print the same at six decimals.
- At most 2000 clusters, 20000 observations and 20000 resamples, and the
  product of resamples and observations is at most 200000. The output does
  not grow with either size. The reasons are a fixed set.
