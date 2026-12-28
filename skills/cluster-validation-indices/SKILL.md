---
name: cluster-validation-indices
description: "Score a clustering by its silhouette and by its agreement with a second partition of the same items. Use when asking whether call types found by clustering are separated, or whether two runs, two values of k or two seeds give the same clusters. Not for running the clustering (use unsupervised-unit-discovery) or for agreement between human annotators (use inter-annotator-agreement)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Cluster validation indices

Score a clustering by its silhouette and by its agreement with a second partition of the same items.

## Input contract

Supply `items`, 2 to 500 names, in the order of the distance matrix. Supply
`distances`, one row per item and one entry per item. An entry is 0 or from
1e-6 to 1e6. The diagonal is 0. The matrix is symmetric. Those bounds keep
every mean and every ratio inside a floating-point number. 0 is a real
distance between two items, and it is the only distance allowed on the
diagonal. A negative distance, a distance between 0 and 1e-6, and a distance
above 1e6 are malformed.

Supply `labels`, the cluster of each item, in the same order. Optionally
supply `other_labels`, a second partition of the same items. Leave
`other_labels` out, or give `null`, when you have no second partition. A
label is a name or a whole number from -1e15 to 1e15. `1.0` and `2e1` are
the integers they equal. `-1` is an ordinary label. A name and a number are
never the same label, so `-1` and `"-1"` are two clusters. Names are read in
Unicode NFC. Two names of one kind that differ only in spaces or joiners are
malformed. An item name that repeats after that reading is malformed.

Optionally supply `min_silhouette` and `min_adjusted_rand`, each a number
from -1 to 1. Leave a key out or give `null` when you have not chosen it.
The helper has no limit of its own, and the outcome is then `undetermined`
for that check.

A list of the wrong length is malformed, and so is an empty `items` list.
A further key is ignored when it is itself a name and the object does not
hold that name twice. The command reads the file as UTF-8. A byte order mark
at its start is no part of the text. A key that one object holds twice is
malformed, and so is a number with a decimal point or an exponent that a
floating-point number does not hold. The rules are under "Helper" in
`docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Put one name in `items` for each call that was clustered, and put the
   distance matrix in that same order.
2. Put the cluster of each item in `labels`. Put a second run, a second k
   or a second seed in `other_labels` when you have one.
3. Choose `min_silhouette` and `min_adjusted_rand` before you look at the
   result. Leave a limit out if you only want the number.
4. Run the local check. It reads one JSON file and does not run the
   clustering.
5. Read `silhouette` and `adjusted_rand` before treating the clusters as
   supported.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. The
example is invented: items a to f sit at positions 0, 1, 2, 3, 4 and 5, so
the distances are whole numbers. The clusters are a, b, c and d, e, f. The
second partition moves c into the second cluster. By hand:

```text
a: (1 + 2) / 2 = 3/2, (3 + 4 + 5) / 3 = 4, (4 - 3/2) / 4 = 5/8
b: (1 + 1) / 2 = 1,   (2 + 3 + 4) / 3 = 3, (3 - 1) / 3 = 2/3
c: (2 + 1) / 2 = 3/2, (1 + 2 + 3) / 3 = 2, (2 - 3/2) / 2 = 1/4
```

d, e and f mirror c, b and a. The cluster means and the overall mean are
(5/8 + 2/3 + 1/4) / 3 = 37/72. The pair counts are N11 = 4, N00 = 6,
N01 = 2 and N10 = 3, so the adjusted Rand index is
2 * (6 * 4 - 2 * 3) / (8 * 6 + 9 * 7) = 36/111 = 12/37. 37/72 is below 0.6
and 12/37 is below 0.5, so both limits fail.

The helper reads each distance and each limit as the decimal that was
written and compares in exact fractions. A silhouette of 1/2 does not fall
below a limit written as 0.5. Sums use fractions, so Python 3.11 and 3.13
agree. A number of up to 15 significant digits is always read so. The
command refuses a longer number unless it equals the shortest decimal that
gives the same float. `analyze` called in process takes a float for that
shortest decimal. The output holds these keys for every outcome:

- `item_count`: how many items were read.
- `cluster_count`: how many distinct labels `labels` holds.
- `other_cluster_count`: how many distinct labels `other_labels` holds, or
  `null` when that partition was not supplied.
- `silhouettes`: one object per item, in the order of `items`. Each holds
  `item`, `label` and `silhouette`. The silhouette is `null` when it was
  not computed.
- `clusters`: one object per label in `labels`, sorted by the label. A
  whole number comes before a name, whole numbers by value, names by their
  code points. Each holds `label`, `count` and `silhouette`. The mean is
  the average of the item silhouettes in that cluster, or `null` when they
  were not computed.
- `silhouette`: the average of every item silhouette, or `null`. This is
  not the average of the cluster means.
- `adjusted_rand`: the adjusted Rand index, or `null` when it was not
  computed.

Each computed number is the float nearest to the fraction. A reason prints
six decimals of that float. The outcomes are:

- `finding`: `silhouette` was computed and is below `min_silhouette`, or
  `adjusted_rand` was computed and is below `min_adjusted_rand`. A finding
  is reported even when the other check could not be judged. The numbers
  that could be computed are still returned.
- `undetermined`: a limit was not declared; `labels` has one cluster, so
  `b(i)` is undefined; every item is its own cluster; `other_labels` was
  not supplied; or the adjusted Rand denominator is zero. With two items
  the only partitions are one cluster or two singletons, so the silhouette
  is not computed.
- `pass`: both scores were computed, both limits were declared, and neither
  score is below its limit.

A value equal to its limit does not fail. The comparison uses the fractions,
so a finding can print two numbers that look the same at six decimals. An
item alone in a cluster beside another cluster has silhouette 0, and that 0
enters the averages. When `a(i)` equals `b(i)`, including when both are 0,
the silhouette is 0. One cluster and a clustering of only singletons do not
use that 0: their silhouettes are `null`.

## Interpretation and handoff

A `pass` means the silhouette and the adjusted Rand index are each at least
the limit you set. It does not mean the clusters are the call types, and it
does not mean a different k would score worse.

With a `finding`, do not report the clustering as separated, or the two
partitions as the same, past the limit that failed. The number is still the
one to quote.

An `undetermined` result still returns every score that could be computed.
Declare the missing limit, or say why a score could not be computed. A
silhouette that was not computed is not a 0 that passes a limit of 0.

Return the limits and why you chose them, and the whole output. The helper
does not echo the distance matrix.

## Related skills

- `unsupervised-unit-discovery`: when the question is running the clustering.
- `inter-annotator-agreement`: when the question is agreement between people who used one shared list of labels.
- `confounder-detection`: when the question is whether a nuisance factor is unbalanced between groups.
- `circular-analysis-audit`: when the question is whether the items that were clustered are also the items that test a difference between those clusters.

## Gotchas

- Six rows of `references/sources.md` are marked `no`. A matrix that is not
  symmetric is rejected here. Rousseeuw's sentence about symmetry describes
  the survey behind his Table 1, not a general rule, and the formula uses
  one dissimilarity. One cluster and a clustering of only singletons leave
  the silhouette uncomputed, with nulls rather than the conventional 0, so
  a limit of 0 cannot pass a clustering that was not scored. scikit-learn
  raises for those two cases instead. A zero adjusted Rand denominator is
  left uncomputed. Vinh states no value for it, and this helper does not
  copy the 1.0 that scikit-learn returns when no pair disagrees. Ordinary
  identical partitions still give 1 from the displayed formula. No label
  has a special meaning, and -1 is an ordinary cluster. The numeric ranges,
  the order of the cluster rows, and the six decimals are bounds of this
  helper. No source states them. The command's refusal of a repeated key
  and of a number a float does not hold, and its ignoring of one leading
  byte order mark, follow the repository contract. That text was not
  reopened here. The tests check these rules.
- Both scores are computed on the items that were clustered. They do not
  say that a difference between those clusters was tested on other items.
  Use `circular-analysis-audit` for that question.
- A tool such as HDBSCAN writes -1 for items in no cluster. This helper
  does not drop them and does not ignore them. Remove them before the
  check, or accept them as one cluster.
- There is no built-in numeric threshold. Without both limits, a second
  partition, and a silhouette that can be computed, the outcome cannot be
  `pass`.
- The reasons are a fixed set of at most two lines: one for the silhouette
  and one for the adjusted Rand index. They do not grow with the items.
- At most 500 items. The helper reads the matrix once per row. The output
  grows by one silhouette per item, and the input holds the whole matrix.
