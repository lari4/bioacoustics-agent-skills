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
alpha of its own.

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
0 and 2, bee with control value 2, and cy with playback values 4 and 8.
`seed` is 1, `resamples` is 4, `interval` is 0.5, `min_clusters` is 2 and
`alpha` is 0.25.

By hand, the control mean is (0 + 2 + 2) / 3 = 4/3 and the playback mean is
(4 + 8) / 2 = 6, so the difference is 14/3. The first cluster resample of
seed 1 draws ann, cy and cy. Control is then 0 and 2, mean 1, and playback
is 4, 8, 4 and 8, mean 6, so the difference is 5. One later resample draws
only control and is dropped. The other two equal 14/3. The three defined
differences sorted are 14/3, 14/3 and 5. At level 0.5 the tail share is 1/4,
the integer part of (1/4) * 3 is 0, and the interval is the first and the
last defined value, 14/3 to 5. The naive interval, from resampling the five
observations, is 8/3 to 22/3. Both stand above 0.

One of the four cluster-label permutations has absolute difference at least
14/3, so `cluster_p` is (1 + 1) / 5 = 2/5. Two of the four observation-label
permutations do, so `naive_p` is 3/5. Neither is below 0.25, and 3 clusters
is not below 2. The outcome is `pass`.

Draws use only `random.Random(seed).random()`. An index among n items is the
integer part of that draw times n. Permutations are Fisher-Yates from the
last position. The stream is the cluster bootstrap, then the naive
bootstrap, then the cluster permutations, then the observation permutations.
A dropped resample still consumes its draws. The output holds:

- `cluster_count` and `observation_count`.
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
decimals. The outcomes are:

- `finding`: `cluster_count` is below `min_clusters`; or both intervals were
  computed and they disagree on whether 0 is inside; or `alpha` was declared
  and the two p-values disagree on whether the p-value is below `alpha`.
  Counts and both results are still returned.
- `undetermined`: `min_clusters` or `alpha` was not declared, or a bootstrap
  produced no resample that kept both labels, so that interval is `null` and
  was not compared.
- `pass`: both limits were declared, both intervals were computed, the
  intervals agree about 0, the p-values agree about `alpha`, and the cluster
  count is not below `min_clusters`.

A p-value equal to `alpha` is not below it. An interval endpoint of 0 is
inside the interval. Both comparisons use the fractions.

## Interpretation and handoff

A `pass` means the cluster result and the naive result agree at the limits
you set, and you have at least as many clusters as you required. It does not
mean the difference is real, and it does not replace a model that keeps the
clusters.

With a `finding`, report the cluster interval and `cluster_p`, not the naive
ones. A naive interval that excludes 0 while the cluster interval includes it
is the usual cost of treating clips as replicates. A cluster count below
`min_clusters` means you asked not to interpret so few clusters; the
intervals are still computed.

An `undetermined` result still returns every number that could be computed.
Declare the missing limit, or raise `resamples`, if every resample missed a
label. Return the clusters, the seed, the limits and why you chose them, and
the whole output.

## Related skills

- `permutation-testing`: when the data are paired differences and the test is the exact sign flip of at most 18 pairs.
- `pseudoreplication-audit`: when the question is how many independent units the clips represent, rather than an interval or a p-value.
- `grouped-split-design`: when the question is which clips may share a test fold, rather than an interval or a p-value.

## Gotchas

- Field and Welsh define the cluster bootstrap as simple random sampling of
  whole clusters with replacement, each of the g clusters with probability
  1/g, and no permutation inside a selected cluster. The text read here does
  not state a percentile interval, a p-value, a naive observation bootstrap,
  or a minimum number of clusters. Those rows in `references/sources.md` are
  marked `no`. The direct PDF download returned 403; the definition was read
  from the PDF text a search index returned.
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
