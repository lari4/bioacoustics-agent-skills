# Independent-Unit Skills: The Remaining Five

## Overview

Add the five skills that complete the second group of the first wave, the
skills that move inference from clips to independent units. Four of the nine
were merged in pull request 6. These are the other five:

| Skill | Question it answers | Core of the helper |
| --- | --- | --- |
| `linear-probe-evaluation` | Does a linear probe on frozen embeddings beat a trivial baseline when groups stay inside one fold? | balanced accuracy and macro-F1 from exported out-of-fold predictions, each as a gain over the majority baseline; a group in two folds is a finding |
| `recorder-site-shortcut-probe` | How much of a classifier's score could come from the recorder or the site? | accuracy of a lookup from recorder or site alone, as a gain over the majority baseline; the drop from pooled folds to leave-one-group-out |
| `circular-analysis-audit` | Were units, clusters or thresholds chosen on the records that later test them? | records shared between each selection step and the test that depends on it |
| `study-power-planning` | How many individuals and clips per individual does the smallest effect of interest need? | minimum detectable effect with the design effect, and the same number over a list of intraclass correlations |
| `cluster-validation-indices` | Is a clustering supported by the data and stable between runs? | silhouette from a distance matrix; adjusted Rand index between two partitions |

Each helper holds only this core. What the research report lists beyond it is
named under "Not in this plan" in the block of each skill.

Delivered as one pull request from branch `independent-unit-skills-rest`,
started from `origin/main` at 4875e32, in the worktree
`.claude/worktrees/independent-unit-skills-rest`. One task and one commit per
skill.

## Context (from discovery)

- **Files involved**: five new directories under `skills/`, five new modules
  `tests/test_<name>.py`, `tests/cases.json`, `tests/test_input_checks.py`,
  generated `skills/catalog.json` and `README.md`, the `SKILL.md` of four
  merged skills that gain a pointer, and `docs/skill-contract.md` where it
  quotes one of them.
- **Contract**: `docs/skill-contract.md`. Template 2, category
  `research-quality`. The suite enforces names, frontmatter, the description
  form, the six sections, the sources table, the imports and the worked
  example, through `tools/checks.py` and `tools/catalog.py`.
- **Pattern to copy**: `skills/pseudoreplication-audit/` and
  `tests/test_pseudoreplication_audit.py`. The test module subclasses
  `InputCheckTests` from `tests/test_input_checks.py` and takes `run`,
  `module`, `command`, `example_input` and `example_output` from it.
- **Two fixed lists in `tests/test_input_checks.py`** fail for a new helper
  until they are changed. `NAMED` (line 93) must equal, sorted, every skill
  whose helper defines `form`. A test in `NameTests` asserts that exactly nine
  helpers define `apart`, with a comment that says nine. Every loop over
  `NAMED` in that module then runs on the new helper too.
- **Helper size**: in `pseudoreplication-audit` about 110 of 267 lines are
  the copied block (name rules, `load`, the command). The four merged helpers
  are 267 to 357 lines against a target of 150.
- **Room in the old descriptions**: the descriptions of
  `unsupervised-unit-discovery`, `perch-embeddings`,
  `individual-identity-control`, `hypothesis-falsification` and
  `data-leakage-audit` have 1 to 39 free characters of 400. A pointer to a new
  skill does not fit. They stay as they are.
- **Origin of the list**: the second group of the first wave in the research
  report on new skills (local, untracked, not part of this repository). The
  report lists three to six calculations for each skill. This plan takes one
  or two.
- **What pull request 6 taught**: formulas were written before their sources
  were opened, so 24 of 36 source rows are `no`; a tie, a single cluster and
  an alpha too small for the resamples each gave a wrong `pass` or `finding`;
  three helpers raised `OverflowError` for a whole number beyond a float.
- **Baseline**: 828 tests pass on `origin/main` with Python 3.13. Python 3.11
  was not run during planning.

## Development Approach

- **Testing approach**: TDD. For every skill: sources first, then the worked
  example derived by hand, then `examples/output.json` and the tests, then the
  helper that passes them. No expected number is copied from helper output.
- **Source rule for a published formula**: it enters a helper only after its
  text was opened. When the primary source is closed, look for an open text
  of the same formula: a preprint, an author copy, or the source code of a
  reference implementation at a named version. Cite what was read. When no
  open text is found, the calculation stays out of the helper and is recorded
  in this plan with ⚠️. The silhouette, the adjusted Rand index, balanced
  accuracy, macro-F1 and the minimum detectable effect are published
  formulas.
- **Source rule for a measure the helper defines**: a count, a share or a
  difference that this helper introduces is a rule of the helper. Its row in
  `references/sources.md` is `no`, says that the helper defines it, and is
  named under `## Gotchas`, as the share of the most active unit is in
  `pseudoreplication-audit`. A source must still be opened and confirmed for
  the concept the measure stands for: what a circular analysis is, what a
  recorder or site shortcut is. The lookup gain, the held-out drop and the
  shared share are measures of this kind.
- **No forward references.** While Tasks 2 to 6 run, a description and a
  `## Related skills` section name only skills that exist at that point. The
  suite rejects a pointer to a skill that is not there. Task 7 adds the
  pointers that would have looked forward.
- **Size rule**: a helper is at most about 260 lines, of which about 110 are
  the copied block. When the core does not fit, cut a calculation and record
  it here. Do not drop an input check to save lines.
- **Carried over from the review of pull request 6**:
  - a whole number beyond a float raises `ValueError`, not `OverflowError`;
  - a name inside `reasons` is written as JSON writes text;
  - reasons of one kind stop at 20 and a line that counts the rest;
  - an input over the stated work bound is refused before the work starts;
  - the output has the same keys for every outcome, with `null` for a value
    that was not computed;
  - a comparison against a limit uses `Fraction(str(x))`, so a value equal to
    its limit does not fail;
  - no helper has a threshold of its own. Without a declared limit the
    outcome is `undetermined`.
- Complete each task before the next. Every task ends with the whole suite
  passing on Python 3.11 and 3.13.
- **CRITICAL: every skill task includes its tests**, for success, for each
  outcome and for malformed input.
- **CRITICAL: update this plan when scope changes**, including every
  calculation dropped by the source rule or the size rule.

## Testing Strategy

- **Unit tests**: one module per skill, `tests/test_<name>.py`, with a class
  that subclasses `InputCheckTests`. Each expected number carries a comment
  that names its route: by hand, or the float nearest to a fraction written in
  the test.
- **Per skill, at least**: the worked example; each of `finding`,
  `undetermined` and `pass`, checked with `check_outcome`; a value equal to
  its limit; both ends of every numeric range; absent, `null` and wrong-type
  values for every key; a duplicate key and an unrepresentable number through
  the command; output size for n and 2n rows.
- **Shared suite**: `tests/test_skills.py`, `tests/test_checks.py` and
  `tests/test_catalog.py` pick up a new skill from `tests/cases.json` and the
  catalog. `tests/test_input_checks.py` does not: each task for a helper that
  reads names adds the skill to `NAMED` in sorted order and, when the helper
  defines `apart`, raises the count of nine and its comment. Read every loop
  over `NAMED` in that module before writing the helper, because each of them
  will run on it.
- **e2e tests**: none. The repository has no UI.
- **Command**: `python3 -m unittest discover -s tests`, and the same under
  Python 3.11 with `mise exec python@3.11 -- python -m unittest discover -s
  tests`.

## Progress Tracking

- Mark completed items with `[x]` as soon as they are done.
- Add newly discovered tasks with ➕.
- Record blockers and dropped calculations with ⚠️.
- Keep the skill blocks under Technical Details in step with the code.

## Solution Overview

Five independent skills. None imports from another or from `tools/`. Each
keeps its own copy of `load` and the command block, as the contract requires.
The four that read names also keep their own copy of the name rules.
`study-power-planning` reads only numbers, has no name rules and stays out of
`NAMED`.

All five read one prepared JSON file and no audio, embeddings or models. Four
of them work on tables that another tool exported: predictions, fold
assignments, record lists, a distance matrix, cluster labels. That keeps each
helper inside the standard library and makes its result exact, because every
score there is a ratio of counts or of declared decimals.
`study-power-planning` is the exception: it needs normal quantiles, which are
floats, so its comparison rule is stated separately in its block.

The source check for all five skills runs first, as Task 1, so that a closed
source is found before any helper depends on it.

Order of the skill tasks: from the plainest arithmetic and the most open
sources to the least. A blocker in a later skill does not hold up an earlier
commit.

## Technical Details

The input shapes and the bounds below are proposals. The task that builds a
skill may change one when the sources or the worked example call for it, and
records the change here. Each draft description passed `check_description`
in `tools/checks.py` during planning and names only skills that exist on
`origin/main`.

A field that holds a fold, a group, a cluster or a label is a name or a
whole number, in every skill below. Clustering and split tools export whole
numbers. The helper reads a whole number as the contract says, so `1.0` is
1, and a name and a number are never the same value.

### `linear-probe-evaluation`

- **Draft description** (398 characters): "Score a linear probe on frozen
  embeddings against the majority baseline on grouped folds. Use when
  reporting balanced accuracy or macro-F1 of a classifier trained on Perch,
  BirdNET or other embeddings, or asking whether it beats guessing the
  commonest class. Not for matching detections to annotated events (use
  detector-performance-evaluation) or for building the folds (use
  grouped-split-design)."
- **Input**: `predictions`, 1 to 100000 objects, one per clip, with `fold`,
  `group`, `label` and `predicted`. Each of those four is a name or a whole
  number from 0 to 1e15. Optional `min_balanced_accuracy_gain` and
  `min_macro_f1_gain`, each a number from -1 to 1, or absent or null.
- **Core**: scores are pooled: one confusion table over all out-of-fold
  predictions, not one per fold. From it, per-label recall, balanced
  accuracy and macro-F1. Macro-F1 is the averaged F1, the arithmetic mean
  of the per-class F1 scores. The baseline predicts the most frequent true
  label for every clip: its balanced accuracy is 1/K for K true labels,
  and its macro-F1 uses the same class set as the probe. Each gain is the
  score minus its baseline. Separately, the list of groups that appear in
  more than one fold.
- **Outcomes**: `finding` when a group is in two or more folds, or a gain is
  below its declared minimum; `undetermined` when a minimum is absent or
  null, when there is one fold, or when there is one true label; `pass` only
  when every check ran and none failed. A finding wins: one true label does
  not hide a gain below its minimum, and that result still cannot be a pass.
  One fold skips only the group check, `groups_in_two_folds` is then null,
  and the gains are still judged. A probe below the baseline has a negative
  gain and cannot pass a minimum of 0. A gain equal to its minimum does not
  fail. The comparison uses `Fraction(str(x))`.
- **Settled (Task 1)**: compute the averaged F1, Opitz and Burst equation
  (2). Their section 4 recommends it. Equation (3) is the other published
  formula and is not computed. A label predicted but never true is left
  out of balanced accuracy, because scikit-learn 1.8.0 drops a class whose
  confusion-matrix row sums to zero. It stays in macro-F1: equation (1)
  sets its F1 to 0 when a denominator is zero, and equation (2) still
  averages over all n classes. The class set is every label that occurs
  as a true label or as a prediction, and the baseline uses that same set,
  so the extra label contributes 0 to both macro-F1 scores. Opitz and Burst
  define the set as one classifier's own class set and do not discuss a
  baseline, so the shared set is a rule of the helper and will be a row
  marked `no`. The baseline's balanced accuracy stays 1/K, because that
  average runs over true labels only. A tie for the most frequent label is
  not stated by either source. The helper chooses the smallest tied label:
  a whole number before a name, whole numbers by value, names by NFC text
  in Python string order. That rule will be a row marked `no`. State each
  of these in `SKILL.md`.
- **Settled (Task 2)**: a fold, a group, a label or a prediction that is a
  whole number runs from 0 to 1e15 inclusive. A negative whole number is
  malformed. `1.0` and `2e1` are the integers they equal. The bound is the
  contract's count range, so a comparison never overflows a float; a whole
  number past it raises `ValueError`, not `OverflowError`. Reasons of the
  group check stop at 20, then one line says how many more groups are not
  listed. The list in the output still holds every such group. A reason
  prints six decimals of the float nearest to the fraction. There is no
  per-label table: the class set can be as large as the row bound, and the
  output would then grow with the input. Task 1 left the priority between
  one true label and a finding unstated; the outcome rule above is the one
  the helper uses.
- **Boundary**: `detector-performance-evaluation` matches detected events to
  annotated events in time. This skill scores one predicted label per clip.
- **Not in this plan**: scores per fold; a grouped bootstrap interval; a
  baseline from nuisance labels; fitting the probe.
- **Sources to open**: the comparative review at arXiv 2508.01277 named in the
  report; a primary text for balanced accuracy with more than two classes and
  one for macro-F1. Candidates named from memory and not yet opened: Opitz
  and Burst (2019, arXiv) for the two macro-F1 formulas, and the scikit-learn
  source of `balanced_accuracy_score` at a named release. Brodersen and
  colleagues (2010) treat two classes only, so that paper alone is not
  enough. The opened texts below correct nothing in those names. Brodersen
  and colleagues (2010) and Kelleher, Mac Namee and D'Arcy (2015) were not
  opened, so the two-class claim was not rechecked.
- **Sources read (Task 1), balanced accuracy**: the source writes "It is
  defined as the average of recall obtained on each class." The code sets
  `per_class` to the diagonal of the confusion matrix divided by the row
  sums, drops NaN entries, and returns their mean. `adjusted=False` is the
  unadjusted score. Recall of a class is that ratio, and balanced accuracy
  is the mean of the recalls that remain. Document: scikit-learn 1.8.0,
  released 2025-12-10, `sklearn/metrics/_classification.py`,
  `balanced_accuracy_score`, lines 2840-2932. Address:
  https://raw.githubusercontent.com/scikit-learn/scikit-learn/1.8.0/sklearn/metrics/_classification.py.
  Open substitute, the reference implementation at tag 1.8.0, read
  2026-12-28. No open published text of the multiclass formula was found.
  The two works the function cites were not opened.
- **Sources read (Task 1), macro-F1, both variants**: row i of the confusion
  matrix is the predicted class and column j is the true class. The source
  writes `P_i = m_ii / sum_x m_ix`, `R_i = m_ii / sum_x m_xi`,
  `F1_i = 2 * P_i * R_i / (P_i + R_i)`, and `P_i`, `R_i`, `F1_i` are 0 when
  the denominator is zero. That is equation (1). Equation (2), averaged F1,
  is `F_1 = (1/n) * sum_x F1_x`. Equation (3), F1 of averages, is the
  harmonic mean of the mean precision and the mean recall. n is the size of
  the class set `C = {1, ..., n}`. Here `P_i` is precision, `R_i` is recall,
  and the helper's macro-F1 is equation (2). Document: Juri Opitz and
  Sebastian Burst (2019), "Macro F1 and Macro F1", arXiv 1911.03347,
  sections Preliminaries, Averaged F1, F1 of averages, and section 4,
  Discussion and conclusion. Address:
  https://ar5iv.labs.arxiv.org/html/1911.03347.
  Primary source, opened, read 2026-12-28. The HTML shows no version number.
- **Sources read (Task 1), linear probing**: the source writes "in linear
  probing only the final layer of the model of the network will be trained"
  and "Linear probing trains a single linear layer on top of 1D embeddings".
  It does not state balanced accuracy or macro-F1. Document: Raphael
  Schwinger, Paria Vali Zadeh, Lukas Rauch, Mats Kurz, Tom Hauschild, Sam
  Lapp and Sven Tomforde, "Foundation Models for Bioacoustics - a
  Comparative Review", arXiv 2508.01277, introduction and the probing
  section. Address: https://ar5iv.labs.arxiv.org/html/2508.01277.
  Primary text of the review named above, opened, read 2026-12-28. Not a
  formula source.
- **Related skills at Task 2**: `perch-embeddings`, `grouped-split-design`,
  `data-leakage-audit`, `clustered-resampling-inference`.

### `recorder-site-shortcut-probe`

- **Draft description** (392 characters): "Measure how much of a
  classification score recorder or site alone could explain. Use when asking
  whether a classifier learned the microphone, the habitat or the background,
  or how far accuracy falls on a held-out site or recorder. Not for labels
  predicted by which animal is calling (use individual-identity-control) or
  for imbalance of a factor between two groups (use confounder-detection)."
- **Input**: `factor`, a name of 1 to 1000 characters, not equal to
  `label`, `predicted_pooled` or `predicted_held_out`; `rows`, 1 to 100000
  objects, one per clip, each with `label` and the factor value, and
  optionally `predicted_pooled` and `predicted_held_out`. Each of those is a
  name or a whole number from 0 to 1e15. A prediction column is all or
  nothing across rows. Optional `max_lookup_gain` and `max_held_out_drop`,
  each a number from 0 to 1, or absent or null.
- **Core**: (1) accuracy of predicting each clip's label as the most frequent
  label of its factor value, the accuracy of the overall most frequent label,
  and their difference, the lookup gain; (2) accuracy of `predicted_pooled`
  minus accuracy of `predicted_held_out`, the held-out drop, where the second
  column comes from folds that hold out one whole factor value. Both are
  measures this helper defines.
- **Outcomes**: `finding` when there are two or more factor values and the
  lookup gain exceeds `max_lookup_gain`, or when both prediction columns
  are present and the held-out drop exceeds `max_held_out_drop`. A finding
  wins over a check that did not run. `undetermined` when the factor has
  one value (the lookup is not judged; the drop still is), when a limit is
  absent or null, or when a prediction column is absent (the drop is then
  null). `pass` only when every check ran and none failed. A negative drop
  does not exceed a limit of 0 or more. A value equal to its limit does not
  fail. The comparison uses `Fraction(str(x))`. One true label is not a
  separate undetermined case. A prediction column present in some rows only
  is malformed.
- **Settled (Task 1)**: the lookup is scored on the rows it was built from.
  Under Gotchas it is an upper bound, not a prediction on held-out rows.
  Leave-one-out is not used. No opened source defines this lookup, so the
  choice is a rule of the helper and will be a row marked `no`. A tie for
  the most frequent label of a factor value, and for the overall most
  frequent label, uses the same rule as `linear-probe-evaluation`. No
  opened source states it. It will be a row marked `no`.
- **Boundary**: `individual-identity-control` runs the same kind of lookup
  with the caller as the key and a separate test table. Here the key is
  equipment or place, and the second number comes from the model's own
  predictions on a held-out site or recorder.
- **Not in this plan**: the share of nearest neighbours from the same batch;
  two factors at once; running the folds.
- **Sources to open**, for the concept: Stowell and colleagues (2019),
  https://doi.org/10.1098/rsif.2018.0940; Roch and colleagues (2015),
  https://doi.org/10.1121/1.4904507.
- **Sources read (Task 1), concept**: the source writes "if one territory
  is close to a river and another is not, then a black-box classifier
  might use the sounds of the river itself or of the fauna living near the
  river to distinguish the two individuals, rather than the sounds that
  the individuals themselves make." The preceding sentence says studies
  "might have failed to separate effects of target signal and potentially
  confounding effects of particular recording conditions and background
  sound". That confirms a shortcut from the site and the background. It
  does not say the classifier learns the recorder. Document: Dan Stowell,
  Tereza Petrusková, Martin Šálek and Pavel Linhart (2019), "Automatic
  acoustic identification of individuals in multiple species: improving
  identification across recording conditions", Journal of the Royal Society
  Interface 16:20180940. Open text: Europe PMC full text of PMC6505557,
  the paragraph on acoustic confounds. Address:
  https://www.ebi.ac.uk/europepmc/webservices/rest/PMC6505557/fullTextXML.
  Primary paper, open full text, read 2026-12-28. The Royal Society PDF
  was closed: 403.
- **Sources read (Task 1), not opened**: Roch and colleagues (2015), doi
  10.1121/1.4904507. The publisher page returned 403 on 2026-12-28, and
  OpenAlex lists no open full text. The title in that metadata record is
  "Compensating for the effects of site and equipment variation on
  delphinid species identification from their echolocation clicks", Journal
  of the Acoustical Society of America 137(1):22-29. The metadata is not a
  reading. No opened full text says a classifier can learn the recorder or
  the microphone. The methods of Stowell name the authors' own microphone
  and recorder, and do not say the classifier learns them. The concept is
  confirmed for the site and the background. The stop rule does not fire.
  Added by the supervisor: Task 3 looks once more for an open text that
  says a classifier can learn the recorder or the microphone, such as a
  paper on device mismatch in acoustic classification. If none is opened,
  `references/sources.md` gets a row marked `no` for the recorder, with
  Roch and colleagues (2015) named as not opened, and `## Gotchas` says
  that the opened source speaks of the site and the background only.
- **Sources read (Task 1), helper's own measures**: lookup accuracy,
  majority accuracy, their difference (the lookup gain), and pooled
  accuracy minus held-out accuracy (the held-out drop). Each will be a row
  marked `no`.
- **Settled (Task 3)**: output keys, in order, for every outcome:
  `outcome`, `reasons`, `factor`, `row_count`, `factor_value_count`,
  `majority_label`, `majority_accuracy`, `lookup_accuracy`, `lookup_gain`,
  `lookups`, `pooled_accuracy`, `held_out_accuracy`, `held_out_drop`. A
  value that was not computed is null, not omitted. `lookups` is the list
  of `[factor value, chosen label]`, sorted by the tie order of the factor
  value, so a tie is visible. The accuracy uses the tied count, so the
  choice does not change it. With one factor value the gain is 0 and the
  lookup numbers are still returned. Reasons are a fixed set of at most
  four lines: the lookup finding, the drop finding, one factor value, an
  undeclared lookup maximum, absent prediction columns, an undeclared drop
  maximum. They do not grow with the rows, so the 20-line cap from the
  review of pull request 6 has nothing to apply to. A reason prints six
  decimals of the float nearest to the fraction, and a name as JSON writes
  text. A whole number runs from 0 to 1e15. `1.0` and `2e1` are those
  integers. A whole number past what a float holds raises `ValueError`,
  not `OverflowError`. The row bound is checked before any row is read.
  The lookup stays the upper bound settled in Task 1.
- **Sources read (Task 3), recorder**: looked again for an open text that
  says a classifier can learn the recorder or the microphone. Two
  device-mismatch papers were opened. Neither says that. Michał Kośmider,
  "Spectrum Correction: Acoustic Scene Classification with Mismatched
  Recording Devices", arXiv 2105.11856, section 1,
  https://ar5iv.labs.arxiv.org/html/2105.11856, read 2026-12-28, says
  models do not generalize across recording devices and that solutions
  make models less sensitive to characteristics of the recording device.
  Paul Primus, Hamid Eghbal-zadeh, David Eitelsebner, Khaled Koutini,
  Andreas Arzt and Gerhard Widmer, arXiv 1909.02869v1, section 1 and
  section 3, https://ar5iv.labs.arxiv.org/html/1909.02869v1, read
  2026-12-28, say time-aligned recordings differ only due to device
  characteristics. The HTML pages show no version beyond the arXiv
  identifiers. Their equations were not used. Roch and colleagues (2015)
  was not opened. The recorder row in `references/sources.md` stays `no`.
  `## Gotchas` says the opened source speaks of the site and the background
  only.
- **Related skills at Task 3**: `individual-identity-control`,
  `confounder-detection`, `grouped-split-design`, `linear-probe-evaluation`.

### `circular-analysis-audit`

- **Draft description** (318 characters): "Find records that both chose an
  analysis setting and tested the result of that choice. Use when call types,
  clusters, features or a threshold were chosen on the data that the test
  then uses, or checking for double dipping. Not for animals or recordings
  shared between training and test splits (use data-leakage-audit)."
- **Input**: `steps`, 2 to 50 objects with `name`, `role` (`selection` or
  `test`), `records` (a list of identifiers, or `null` when it is not known)
  and, for a test, `depends_on`, the names of the selection steps whose
  choices it uses; optional `max_shared_share`, from 0 to 1. All steps
  together hold at most 100000 records.
- **Core**: for each test and each selection step it depends on, the count of
  shared records and that count divided by the records of the test. The
  share is a measure this helper defines.
- **Outcomes**: `finding` when a test shares more of its records with a
  selection step than the declared share allows; `undetermined` when the
  share is not declared, when `records` is `null` in a test or in a step it
  depends on, or when a test depends on no step; `pass` otherwise.
- **Malformed input**: no test step; two steps with one name; a `depends_on`
  name that matches no step, or that names a test; `depends_on` on a
  selection step; an empty `records` list; a record listed twice in one step.
- **Cost**: the work is the sum, over each test and each step it depends on,
  of the smaller of the two record counts. With at most 50 steps and 100000
  records it stays within a fixed multiple of the input. The helper checks
  the two bounds before it builds a set.
- **Settled (Task 1)**: dependence is not followed through a chain. The
  caller lists every selection step a test depends on, including a step
  that affects the test only through another step. Neither opened source
  defines a chain of steps. Say so under Gotchas. This is a rule of the
  helper and will be a row marked `no`.
- **Boundary**: `data-leakage-audit` compares the splits of one model
  evaluation by identifier. This skill compares the steps of an analysis: the
  step that chose and the step that tested.
- **Not in this plan**: split-half replication of a cluster difference;
  overlap at the level of the individual or the site; a corrected p-value
  after clustering.
- **Sources to open**, for the concept: Kriegeskorte and colleagues (2009),
  https://doi.org/10.1038/nn.2303, for which an author manuscript may be in
  PubMed Central; Gao, Bien and Witten (2024),
  https://doi.org/10.1080/01621459.2022.2116331, for which a preprint may be
  on arXiv. Neither open copy was located yet. Both were located and read
  on 2026-12-28, as recorded below. The journal version of Gao was not the
  text read.
- **Sources read (Task 1), concept**: the source writes that "double
  dipping" is "the use of the same data set for selection and selective
  analysis" and that it "will give distorted descriptive statistics and
  invalid statistical inference whenever the results statistics are not
  inherently independent of the selection criteria under the null
  hypothesis." It also writes: "One way to ensure statistical independence
  of the results under the null hypothesis is to use an independent data
  set for the final analysis of the selected channels." And: "Using the
  same data to train and test a linear classifier can lead us to believe
  that there is information about the stimulus in regions where actually
  there is none." Document: Nikolaus Kriegeskorte and colleagues (2009),
  "Circular analysis in systems neuroscience – the dangers of double
  dipping", Nature Neuroscience 12(5):535-540. Open text: the author
  manuscript, abstract and introduction. Address:
  https://pmc.ncbi.nlm.nih.gov/articles/PMC2841687/.
  Primary source, opened, read 2026-12-28.
- **Sources read (Task 1), a case the share misses**: the source writes
  "this problem persists even if two separate and independent data sets
  are used to define the groups and to test for a difference in their
  means." Later: "by assigning test observations to clusters, we have once
  again used the data to select a null hypothesis to test" and "sample
  splitting does not provide a valid way to test the hypothesis". The
  helper's shared-record share is zero when the two sets are disjoint, so
  it does not catch that case. Say so under Gotchas. The corrected p-value
  stays under "Not in this plan". Document: Lucy L. Gao, Jacob Bien and
  Daniela Witten, "Selective Inference for Hierarchical Clustering",
  arXiv 2012.02936, abstract and section 1. Address:
  https://ar5iv.labs.arxiv.org/html/2012.02936.
  Open text of the paper named above, read 2026-12-28. The HTML shows no
  version number. The JASA article was not opened. An earlier request for
  the PMC XML of PMC11036349 returned HTTP 500.
- **Sources read (Task 1), helper's own measure**: the count of records
  shared by a test and one selection step it depends on, divided by the
  record count of the test. It will be a row marked `no`.
- **Related skills at Task 4**: `data-leakage-audit`,
  `unsupervised-unit-discovery`, `score-threshold-calibration`,
  `hypothesis-falsification`.
- **Settled (Task 4)**: a record is a name or a whole number from 0 to
  1e15. `1.0` and `2e1` are those integers. A step name is text. `"1"` and
  `1` are different records. A name listed twice in `depends_on` is
  malformed. An empty `depends_on` is undetermined, not malformed.
  `depends_on` equal to `null` on a test is malformed. A `null` record list
  does not count toward 100000 records. A selection with a null list that
  no test names does not by itself make the result undetermined. When both
  lists of a pair are null, the reason names the test. A finding is kept
  when another pair is undetermined. Without a declared limit a computed
  share is not a finding. The comparison uses `Fraction(str(x))`. A share
  equal to its limit does not fail. The output keys, in this order for
  every outcome, are `outcome`, `reasons`, `step_count`, `test_count`,
  `record_count` and `pairs`. Each pair holds `test`, `selection`,
  `shared_count`, `test_record_count` and `shared_share`, with `null` for a
  value that was not computed. Pairs are sorted by the test name and then
  the selection name. Reasons name findings, then pairs whose records are
  not known, then tests that depend on no selection, then an undeclared
  limit. Each of the first three lists 20 lines and then one line that
  counts the rest. The share is a set intersection. `sources.md` also
  records Gao's disjoint-cluster case as `yes`, and `no` rows for the
  chain, the numeric bounds and the command's load rules. The helper
  defines `apart`, so the count in `tests/test_input_checks.py` is twelve.

### `study-power-planning`

- **Draft description** (399 characters): "Compute the minimum detectable
  effect of a planned two-group study with clips nested in individuals. Use
  when deciding how many animals and clips per animal to record before a
  playback or comparison study, or what effect a planned sample can detect.
  Not for the effective sample size of collected data (use
  pseudoreplication-audit) or for judging an obtained interval (use
  hypothesis-falsification)."
- **Input**: `individuals_per_group`, a whole number from 2 to 1000000;
  `clips_per_individual`, a whole number from 1 to 1000000; `alpha`, from
  1e-12 to 0.5; `power`, above `alpha` and at most 1 - 1e-12; `icc_values`,
  1 to 20 numbers from 0 to 1; optionally `smallest_effect_of_interest`, in
  standard deviations, from 1e-6 to 1000. A `power` not above `alpha` is
  malformed. For this two-sided formula the sum of the quantiles is zero
  when power equals alpha/2, not when power equals alpha. The rejection is
  the input rule above: power must be above alpha.
- **Core**: a two-sided test of the difference of two means. For each
  intraclass correlation: the design effect, the effective sample size per
  group and the minimum detectable standardized difference. The source
  writes the sample size, and the helper solves it for the standardized
  difference. Equation (1) is `DE = 1 + (n - 1) * rho` and equation (2) is
  `m = [(Z_{1-alpha/2} + Z_{1-beta})^2 * 2 * sigma^2 / Delta^2] * DE`,
  written here in ASCII. The source prints rho as a Greek letter, and the
  subscripts as 1 minus alpha over 2 and 1 minus beta. `Z_x` is the x'th
  percentage point of the standard normal, `Delta` the difference in means,
  `sigma^2` the variance, `n` the individuals per cluster and `m` the
  observations per group. Here `n` is `clips_per_individual` and `m` is
  `individuals_per_group * clips_per_individual`. Pagel's `m` is the
  cluster size, so it matches this `n`, not this `m`. The effective sample
  size per group is `m / DE`. The helper reports
  `Delta / sigma = (Z_{1-alpha/2} + Z_{1-beta}) * sqrt(2 * DE / m)`,
  with `Z_{1-alpha/2} = -NormalDist().inv_cdf(alpha / 2)` and
  `Z_{1-beta} = -NormalDist().inv_cdf(1 - power)`. That rearrangement is
  the helper's. The opened text gives no worked number for equation (2).
- **Quantiles**: from `statistics.NormalDist`, both taken in the lower tail.
  `Z_{1-alpha/2} = -inv_cdf(alpha / 2)` and
  `Z_{1-beta} = -inv_cdf(1 - power)`. `statistics.NormalDist.inv_cdf` refuses
  0 and 1, and 1 minus a small enough alpha is 1 in a float. At the smallest
  allowed alpha, 1e-12, both tails return a number and they are not equal.
  The helper still uses the lower tail, so the probability passed in stays
  the small one.
- **Comparison rule**: each minimum detectable effect is rounded to three
  decimals, and the rounded number is compared with the limit, as the
  contract allows for a value that several operations produced. The worked
  example is chosen so that quantiles from a printed table settle the third
  decimal.
- **Outcomes**: `finding` when the rounded effect exceeds the smallest effect
  of interest at any listed correlation; `undetermined` when the smallest
  effect of interest is not declared; `pass` otherwise.
- **Settled (Task 1)**: the helper applies no small-sample correction.
  Rutterford, Copas and Eldridge write that when the number of clusters is
  small, normal approximations will likely underestimate the required
  sample size, and that the normal can be replaced by a t or a non-central
  t. They give no degrees of freedom for equation (2), and no count of
  clusters below which the warning starts. ⚠️ That replacement is not an
  evaluable formula in the opened text, so it is not part of the core.
  They also write that Snedecor and Cochran suggest adding one cluster per
  arm at the 5% level when the number of clusters is small. That addition
  is incorporated in Hayes equations 7, 8 and 14, a coefficient-of-variation
  form, and "could be added" to the other formulae. It is not written out
  for equation (2). The helper does not apply it. Under Gotchas: normal
  quantiles understate the detectable effect when the number of clusters
  is small, and the source gives no count below which the warning starts.
  That statement will be a row marked `no`.
- **Not in this plan**: seeded simulation of power; one-sided tests; paired
  and count designs; stimulus exemplars as a second random factor; unequal
  cluster sizes.
- **Sources to open**: Johnson and colleagues (2015),
  https://doi.org/10.1111/2041-210X.12306; a text that states the minimum
  detectable effect with the design effect. Candidate named from memory and
  not yet opened: Rutterford, Copas and Eldridge (2015), International Journal
  of Epidemiology. The design effect itself has a confirmed row in
  `skills/pseudoreplication-audit/references/sources.md` (Pagel and
  colleagues 2011); reopen it and record a new date. Rutterford, Copas and
  Eldridge (2015) is the right paper. Johnson does not state this formula.
- **Sources read (Task 1), design effect**: Pagel and colleagues (2011),
  Trials 12:151, Background: "The increase in variance due to clustering,
  or design effect, is given by 1 + (m - 1) ICC, where m is the average
  cluster size". With equal sizes, that m is `clips_per_individual`.
  Open text: Europe PMC full text of PMC3136407. Address:
  https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3136407/fullTextXML.
  Primary paper, reopened, read 2026-12-28. The PMC HTML was a challenge
  page and was not the text read. The same form is Rutterford equation (1),
  `DE = 1 + (n - 1) * rho`, attributed there to Donner, Birkett and Buck.
  Donner, Birkett and Buck was not opened.
- **Sources read (Task 1), minimum detectable effect**: Rutterford, Copas
  and Eldridge (2015), "Methods for sample size determination in cluster
  randomized trials", International Journal of Epidemiology 44(3):1051,
  equation (2), in the paragraphs that introduce the design effect. The
  formula is the one in the core above. Open text: Europe PMC full text of
  PMC4521133, which is the full text of this paper. Address:
  https://www.ebi.ac.uk/europepmc/webservices/rest/PMC4521133/fullTextXML.
  Primary paper, open full text, read 2026-12-28. The publisher HTML was
  closed: 403, at
  https://academic.oup.com/ije/article/44/3/1051/632956.
  No worked plug-in of equation (2) is in the opened text.
- **Sources read (Task 1), Johnson**: Paul C. D. Johnson, Sarah J. E. Barry,
  Heather M. Ferguson and Pie Müller (2015), "Power analysis for
  generalized linear mixed models in ecology and evolution", Methods in
  Ecology and Evolution 6(2):133. Open text: Europe PMC full text of
  PMC4394709, searched for this formula, and pages 1-4 of the Strathprints
  PDF. Addresses:
  https://www.ebi.ac.uk/europepmc/webservices/rest/PMC4394709/fullTextXML
  and
  https://strathprints.strath.ac.uk/63870/1/Johnson_etal_MEE_2015_Power_analysis_for_generalized_linear_mixed_models_in_ecology_and_evolution.pdf.
  Read 2026-12-28. The paper does not state this minimum detectable effect.
  It says analytical formulae exist for the simplest Gaussian GLMMs
  (Snijders and Bosker 1993) and that more general formulae are not
  available, and it recommends simulation. Snijders and Bosker (1993) was
  not opened. Simulation stays under "Not in this plan".
- **Sources read (Task 5), normal percentage points**: NIST/SEMATECH
  e-Handbook of Statistical Methods, section 1.3.6.7.1, "Cumulative
  Distribution Function of the Standard Normal Distribution". Critical
  values: p = 0.975, Z = +1.960; p = 0.900, Z = +1.282. Area from 0 to z,
  five decimals: 0.47441 at 1.95, 0.47500 at 1.96, 0.47558 at 1.97, 0.47615
  at 1.98, 0.39796 at 1.27, 0.39973 at 1.28, 0.40147 at 1.29, 0.40320 at
  1.30. Address:
  https://www.itl.nist.gov/div898/handbook/eda/section3/eda3671.htm.
  Read 2026-12-29. The opened Rutterford text has no worked number for
  equation (2), so the worked example is this table, not a published plug-in.
- **Sources read (Task 5), density**: NIST/SEMATECH e-Handbook, section
  1.3.6.6.1, "Normal Distribution". The standard density is
  exp(-x^2/2) / sqrt(2 * pi). The cumulative distribution and the percent
  point function have no closed form and are computed numerically. Address:
  https://www.itl.nist.gov/div898/handbook/eda/section3/eda3661.htm.
  Read 2026-12-29. The helper does not evaluate the density. The worked
  example differentiates the printed formula. The derivative is -x times
  the density, which is negative for x above 0, so a secant bounds a
  quantile between two tabulated areas.
- **Settled (Task 5)**: the output keys, in this order for every outcome,
  are `outcome`, `reasons`, `individuals_per_group`, `clips_per_individual`,
  `alpha`, `power`, `observations_per_group`, `smallest_effect_of_interest`
  and `effects`. `smallest_effect_of_interest` is null when the key is
  absent or null. Each effect holds `icc`, `design_effect`, `effective_n`
  and `minimum_detectable_effect`, sorted by the correlation.
  `design_effect` and `effective_n` are the floats nearest to the fractions.
  The minimum detectable effect is the computed float rounded half up to
  three decimals, and that rounded number is compared with
  `Fraction(str(x))`. The worked example is 8 individuals, 2 clips, alpha
  0.05, power 0.9, correlations 0, 0.5 and 1, and a limit of 1.5. The table
  puts the three effects in intervals that round to 1.146, 1.404 and 1.621.
  A factor of 1 makes the effect the sum of the quantiles, whose interval
  crosses 3.2415, so that edge does not pin one third decimal. The byte
  ratio of output to input rises from 5 correlations to 10, because each
  effect object is longer than the input number. The list is bounded at 20,
  and twice the list makes at most twice the output.
- **Related skills at Task 5**: `hypothesis-falsification`,
  `pseudoreplication-audit`, `clustered-resampling-inference`.

### `cluster-validation-indices`

- **Draft description** (384 characters): "Score a clustering by its
  silhouette and by its agreement with a second partition of the same items.
  Use when asking whether call types found by clustering are separated, or
  whether two runs, two values of k or two seeds give the same clusters. Not
  for running the clustering (use unsupervised-unit-discovery) or for
  agreement between human annotators (use inter-annotator-agreement)."
- **Input**: `items`, 2 to 500 names; `distances`, a square matrix in the
  order of `items`, each entry 0 or from 1e-6 to 1e6; `labels`, the cluster
  of each item, a name or a whole number from -1e15 to 1e15; optionally
  `other_labels`, a second partition; optional `min_silhouette` and
  `min_adjusted_rand`, each from -1 to 1. The contract has no range for a
  distance, so `SKILL.md` gives the reason for this one: it keeps every
  mean distance and every ratio inside a float. A label range of 0 to 1e15
  would refuse -1, so the whole-number range is -1e15 to 1e15. `1.0` and
  `2e1` are those integers. A name and a number are never the same label.
- **Core**: the silhouette of each item, its mean per cluster and overall;
  the adjusted Rand index between `labels` and `other_labels`.
- **Outcomes**: `finding` when a score is below its declared limit;
  `undetermined` when a limit is not declared, when `labels` has one
  cluster (the silhouette's `b(i)` is then undefined), when `other_labels`
  is absent, or when the adjusted Rand denominator is zero; `pass`
  otherwise. A singleton among larger clusters has silhouette 0, and that 0
  enters the averages. When every item is its own cluster the silhouette
  check is `undetermined`: each value would be 0 by convention and no
  distance inside a cluster was measured, so a limit of 0 or below would
  pass a clustering that was not scored. Changed after Task 1 by the
  supervisor. scikit-learn 1.8.0 refuses the same case:
  `check_number_of_labels`, lines 31-45 of
  `sklearn/metrics/cluster/_unsupervised.py`, accepts 2 to n - 1 labels for
  n items. Read 2026-12-28. Rousseeuw's rule for a single object is kept
  for a singleton beside other clusters.
- **Settled (Task 1)**: an item alone in its cluster has `s(i) = 0`, and
  that 0 enters the average. Rousseeuw writes: "When cluster A contains
  only a single object it is unclear how a(i) should be defined, and then
  we simply set s(i) equal to zero." This needs another cluster, because
  `b(i)` is undefined when there is only one. When `a(i) = b(i)`, including
  both zero, the middle branch sets `s(i) = 0`, so the 0/0 ratio is not
  left undefined. A non-zero diagonal is malformed: scikit-learn 1.8.0
  raises `ValueError` for a precomputed matrix with a non-zero diagonal
  (lines 286-298). A zero diagonal is valid. Rousseeuw defines `a(i)` from
  the other objects, so the self-dissimilarity is not used. A matrix that
  is not symmetric is malformed. That is a rule of the helper and will be
  a row marked `no`. The formula uses one dissimilarity and does not say
  to average the two directions. The sentence "It was imposed that the
  dissimilarities had to be symmetric" describes the survey behind Table 1,
  not a general rejection rule. A zero denominator of the adjusted Rand
  index stays `undetermined`. Vinh states no value for it. scikit-learn
  1.8.0 returns 1.0 when there are no disagreeing pairs (lines 458-460),
  which covers that case and also ordinary identical partitions. The
  helper does not copy that guard. Ordinary identical partitions still
  give 1 from the displayed formula. That outcome will be a row marked
  `no`.
- **Noise label**: tools such as HDBSCAN write -1 for items in no cluster.
  The helper gives no label a special meaning. Say under Gotchas that the
  caller removes such items or accepts them as one cluster.
- **Boundary**: `inter-annotator-agreement` scores labels that people gave
  from a shared list. Here the two partitions have no shared label names,
  and the index does not depend on the names.
- **Not in this plan**: normalized mutual information; bootstrap stability by
  Jaccard similarity, which needs the clustering to be run again; scores over
  several values of k; a table of cluster against nuisance factor. Hennig
  (2007) was not opened, so the Jaccard item is not worded from that paper.
- **Sources to open**: Hubert and Arabie (1985),
  https://doi.org/10.1007/BF01908075; Hennig (2007),
  https://doi.org/10.1016/j.csda.2006.11.025, only to word what is left out.
  The report names no source for the silhouette. Candidates named from memory
  and not yet opened: Rousseeuw (1987), Journal of Computational and Applied
  Mathematics 20, for the silhouette; Vinh, Epps and Bailey (2010), Journal of
  Machine Learning Research 11, and the scikit-learn source at a named
  release, as open texts of the adjusted Rand index. Rousseeuw (1987) and
  Vinh, Epps and Bailey (2010) are the right papers. Hubert and Arabie
  (1985) and Hennig (2007) were not opened.
- **Sources read (Task 1), silhouette**: `a(i)` is the average
  dissimilarity of i to all other objects of its cluster A. `d(i, C)` is
  the average dissimilarity of i to all objects of another cluster C.
  `b(i)` is the minimum of those `d(i, C)`. Then `s(i) = 1 - a(i)/b(i)`
  if `a(i) < b(i)`, `s(i) = 0` if `a(i) = b(i)`, and
  `s(i) = b(i)/a(i) - 1` if `a(i) > b(i)`. One formula:
  `s(i) = (b(i) - a(i)) / max{a(i), b(i)}`. The average silhouette width
  of a cluster is the average of `s(i)` for objects in that cluster. The
  overall average is the average of `s(i)` over all objects. In Fig. 2
  that overall average is 0.28. Document: Peter J. Rousseeuw (1987),
  "Silhouettes: a graphical aid to the interpretation and validation of
  cluster analysis", Journal of Computational and Applied Mathematics
  20:53-65, section 2, pages 55-56, and page 59 for the averages. Open
  archive PDF. Address:
  https://wis.kuleuven.be/statdatascience/robust/papers/publications-1987/rousseeuw-silhouettes-jcam-sciencedirectopenarchiv.pdf.
  Primary source, opened, read 2026-12-28.
- **Sources read (Task 1), silhouette implementation**: scikit-learn 1.8.0,
  released 2025-12-10, `sklearn/metrics/cluster/_unsupervised.py`.
  `silhouette_score`, lines 64-67, writes `(b - a) / max(a, b)`.
  `silhouette_samples`, lines 315-323, divides within-cluster distances by
  the cluster size minus 1 and replaces NaN with 0. The comment says NaN
  values are for clusters of size 1 and should be 0. Lines 286-298 reject
  a non-zero diagonal. Address:
  https://raw.githubusercontent.com/scikit-learn/scikit-learn/1.8.0/sklearn/metrics/cluster/_unsupervised.py.
  Open substitute for the diagonal check and the singleton NaN, read
  2026-12-28. The formula's primary source is Rousseeuw.
- **Sources read (Task 1), adjusted Rand index**: `N11` is the number of
  pairs in the same cluster in both U and V, `N00` the pairs in different
  clusters in both, `N01` the pairs in the same cluster in U and different
  clusters in V, and `N10` the pairs in different clusters in U and the
  same cluster in V. The source writes
  `ARI(U, V) = 2 * (N00 * N11 - N01 * N10) / [(N00 + N01) * (N01 + N11) + (N00 + N10) * (N10 + N11)]`.
  "The ARI is bounded above by 1, and equals 0 when the RI equals its
  expected value". Document: Nguyen Xuan Vinh, Julien Epps and James Bailey
  (2010), "Information Theoretic Measures for Clusterings Comparison:
  Variants, Properties, Normalization and Correction for Chance", Journal
  of Machine Learning Research 11:2837-2854, page 2839. Address:
  https://jmlr.org/papers/volume11/vinh10a/vinh10a.pdf.
  Primary open text of the formula, opened, read 2026-12-28. Hubert and
  Arabie (1985), doi 10.1007/BF01908075, was not opened: the Springer page
  returned 503, and no open PDF was found. Vinh attributes the pair counts
  and the index to that paper.
- **Sources read (Task 1), adjusted Rand implementation**: scikit-learn
  1.8.0, `adjusted_rand_score`, lines 360-462, returns
  `2.0 * (tp * tn - fn * fp) / ((tp + fn) * (fn + tn) + (tp + fp) * (fp + tn))`,
  with `tp = N11`, `tn = N00`, `fn = N01` and `fp = N10`. Address:
  https://raw.githubusercontent.com/scikit-learn/scikit-learn/1.8.0/sklearn/metrics/cluster/_supervised.py.
  Tag 1.8.0, released 2025-12-10, read 2026-12-28. Supporting open
  implementation of the same formula.
- **Sources read (Task 1), not opened**: Hennig (2007), doi
  10.1016/j.csda.2006.11.025. A fetch of the discovery page returned a
  challenge page, not the paper, and no open PDF was found. It is not a
  formula of the core.
- **Related skills at Task 6**: `unsupervised-unit-discovery`,
  `inter-annotator-agreement`, `confounder-detection`,
  `circular-analysis-audit`.
- **Settled (Task 6)**: the output keys, in this order for every outcome,
  are `outcome`, `reasons`, `item_count`, `cluster_count`,
  `other_cluster_count`, `silhouettes`, `clusters`, `silhouette` and
  `adjusted_rand`. A score that was not computed is null. `silhouettes`
  follows the order of `items`. `clusters` is sorted by label: a whole
  number before a name, whole numbers by value, names by code point. With
  two items every partition is one cluster or two singletons, so the
  silhouette is not computed; the input is valid and the outcome is
  `undetermined`. The reasons are a fixed set of at most two lines, the
  silhouette check and then the adjusted Rand check, so the cap of 20 has
  nothing to apply to and a reason names no item. A limit is read with
  `Fraction(str(x))` and a distance is too, so a huge integer raises
  `ValueError` rather than `OverflowError`, and a score equal to its limit
  does not fail. A reason prints six decimals of the float nearest to the
  fraction. `pass` needs both scores and both limits, and neither score
  below its limit. A finding is kept when the other check did not run.
  The worked example is items a to f at positions 0 to 5, clusters of
  three, and a second partition that moves c. The silhouettes are 5/8,
  2/3, 1/4, 1/4, 2/3 and 5/8. The cluster means and the overall mean are
  37/72. The adjusted Rand index is 12/37. The limits 0.6 and 0.5 both
  fail.

## What Goes Where

- **Implementation Steps**: the source check, the five skills with their
  tests, the catalog update and the pointers from neighbouring skills, all in
  this repository.
- **Post-Completion**: review, a scientific reading of the formulas, and the
  calculations left out.

## Implementation Steps

### Task 1: Open the sources of all five skills

**Files:**
- Modify: `docs/plans/20261228-independent-unit-skills-rest.md`

This task writes no code and has no tests. Its result is the skill blocks
above, corrected.

- [x] for each skill, open every source named in its block and read the
      section that states each formula or concept of the core
- [x] where a source is closed, find an open text of the same formula or
      concept and read it; record which text was read, with its version or
      date and the section
- [x] record under each skill block, for each published formula of the core:
      the formula as the source writes it, the source and section, and the
      date
- [x] record under `recorder-site-shortcut-probe` and
      `circular-analysis-audit` the sentence of a source that states the
      concept, and list the measures that are the helper's own
- [x] settle each item under "To settle" and write the decision into the
      block
- [x] mark with ⚠️ every published formula for which no open text was found,
      and remove it from the core of that skill; if a skill loses its whole
      core, or no source confirms its concept, stop and report before Task 2
- [x] commit the plan

### Task 2: Add `linear-probe-evaluation`

**Files:**
- Create: `skills/linear-probe-evaluation/SKILL.md`
- Create: `skills/linear-probe-evaluation/LICENSE`
- Create: `skills/linear-probe-evaluation/scripts/analyze.py`
- Create: `skills/linear-probe-evaluation/examples/input.json`
- Create: `skills/linear-probe-evaluation/examples/output.json`
- Create: `skills/linear-probe-evaluation/references/sources.md`
- Create: `tests/test_linear_probe_evaluation.py`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] write `references/sources.md` from the Task 1 record, one row per
      formula and per number that `SKILL.md` quotes
- [x] build an invented example with three labels of unequal size, two folds
      and one group in both folds, small enough to derive every count by hand;
      write `examples/input.json` and `examples/output.json` from the hand
      derivation
- [x] write tests: the worked example; `pass` with both gains met; `finding`
      for each gain and for a shared group; a gain equal to its minimum; a
      probe that scores below the baseline against a minimum of 0
- [x] write tests: `undetermined` for each undeclared minimum, for one fold
      and for one true label; a label predicted but never true, as settled in
      Task 1; every output key present with `null` where not computed
- [x] write tests for malformed input: empty `predictions`, a missing field,
      a label of the wrong type, a minimum outside -1 to 1, a fold given as
      `1.5`, names that differ only in spaces or joiners, 100000 rows and
      100001
- [x] add the skill to `NAMED` in `tests/test_input_checks.py`; if the helper
      defines `apart`, raise the count and its comment
- [x] implement `scripts/analyze.py` within the size rule; counts and scores
      in `fractions`
- [x] write `SKILL.md` with the draft description, checked again: all six
      sections, the output keys under `## Local check`, the hand derivation,
      the gaps under `## Gotchas`
- [x] add the `tests/cases.json` entry after `time-shift-surrogate-test`; run
      `python3 tools/catalog.py`
- [x] run the suite on Python 3.11 and 3.13 - must pass before Task 3
- [x] commit: `feat: add linear-probe-evaluation`

### Task 3: Add `recorder-site-shortcut-probe`

**Files:**
- Create: `skills/recorder-site-shortcut-probe/SKILL.md`
- Create: `skills/recorder-site-shortcut-probe/LICENSE`
- Create: `skills/recorder-site-shortcut-probe/scripts/analyze.py`
- Create: `skills/recorder-site-shortcut-probe/examples/input.json`
- Create: `skills/recorder-site-shortcut-probe/examples/output.json`
- Create: `skills/recorder-site-shortcut-probe/references/sources.md`
- Create: `tests/test_recorder_site_shortcut_probe.py`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] write `references/sources.md` from the Task 1 record: `yes` rows for
      the concept, `no` rows that say the helper defines the lookup gain and
      the held-out drop
- [x] build an invented example in which the site predicts the label better
      than the majority does and the held-out accuracy falls; derive both
      accuracies and both differences by hand; write the two example files
- [x] write tests: the worked example; `pass`; `finding` for the lookup gain
      and for the held-out drop; a value equal to its limit; a tie for the
      most frequent label of a factor value
- [x] write tests: `undetermined` for each undeclared limit, for absent
      prediction columns and for a factor with one value; a held-out accuracy
      above the pooled one gives a negative drop and no finding
- [x] write tests for malformed input: `factor` that no row carries; `factor`
      equal to `label`, `predicted_pooled` or `predicted_held_out`; a
      prediction column present in some rows only; empty `rows`; wrong types;
      100000 rows and 100001
- [x] add the skill to `NAMED` in `tests/test_input_checks.py`; if the helper
      defines `apart`, raise the count and its comment
- [x] implement `scripts/analyze.py` within the size rule
- [x] write `SKILL.md` with the draft description, checked again; state the
      bound that a lookup scored on its own rows gives, or the leave-one-out
      rule, as settled in Task 1; name the helper's own measures under
      `## Gotchas`
- [x] add the `tests/cases.json` entry; run `python3 tools/catalog.py`
- [x] run the suite on Python 3.11 and 3.13 - must pass before Task 4
- [x] commit: `feat: add recorder-site-shortcut-probe`

### Task 4: Add `circular-analysis-audit`

**Files:**
- Create: `skills/circular-analysis-audit/SKILL.md`
- Create: `skills/circular-analysis-audit/LICENSE`
- Create: `skills/circular-analysis-audit/scripts/analyze.py`
- Create: `skills/circular-analysis-audit/examples/input.json`
- Create: `skills/circular-analysis-audit/examples/output.json`
- Create: `skills/circular-analysis-audit/references/sources.md`
- Create: `tests/test_circular_analysis_audit.py`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] write `references/sources.md` from the Task 1 record: `yes` rows for
      the definition of a circular analysis and for what the sources say an
      independent test set must be, a `no` row that says the helper defines
      the shared share
- [x] build an invented example: a clustering step and a threshold step, and
      a test that depends on both and shares records with one; count the
      shared records by hand; write the two example files
- [x] write tests: the worked example; `pass` with disjoint records; `finding`
      above the share; a share equal to its limit; a test that depends on two
      steps reports each pair
- [x] write tests: `undetermined` for an undeclared share, for `records`
      equal to `null` in a test and in a step that a test depends on, and for
      a test that depends on no step; a finding is still reported beside an
      undetermined pair
- [x] write tests for each case under "Malformed input" in the skill block,
      and for both bounds: 50 steps and 51, 100000 records and 100001
- [x] write a test that the reasons stop at 20 and a count line, and one that
      an input over a bound is refused before a set is built
- [x] add the skill to `NAMED` in `tests/test_input_checks.py`; if the helper
      defines `apart`, raise the count and its comment
- [x] implement `scripts/analyze.py` within the size rule; set intersection
      only, no pairwise loop over records
- [x] write `SKILL.md` with the draft description, checked again; say under
      Gotchas that disjoint records from the same individual are not
      independent and name `data-leakage-audit`
- [x] add the `tests/cases.json` entry; run `python3 tools/catalog.py`
- [x] run the suite on Python 3.11 and 3.13 - must pass before Task 5
- [x] commit: `feat: add circular-analysis-audit`

### Task 5: Add `study-power-planning`

**Files:**
- Create: `skills/study-power-planning/SKILL.md`
- Create: `skills/study-power-planning/LICENSE`
- Create: `skills/study-power-planning/scripts/analyze.py`
- Create: `skills/study-power-planning/examples/input.json`
- Create: `skills/study-power-planning/examples/output.json`
- Create: `skills/study-power-planning/references/sources.md`
- Create: `tests/test_study_power_planning.py`
- Modify: `tests/cases.json`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] write `references/sources.md` from the Task 1 record, with a row for
      the rounding to three decimals, which is a rule of this helper
- [x] take the worked example from a published example in the source that was
      read, or derive it by hand with quantiles from a printed normal table;
      check that the third decimal of each effect does not depend on the
      digits the table leaves out; write the two example files
- [x] write tests: the worked example; a correlation of 0 gives the
      unclustered value; a correlation of 1 gives the value for one clip per
      individual; the effect never falls as the correlation rises, and rises
      when there is more than one clip per individual
- [x] write tests: `finding` when the effect at any listed correlation
      exceeds the smallest effect of interest; `pass`; `undetermined` when it
      is not declared; a rounded effect equal to the limit does not fail
- [x] write tests for valid edges: `1.0` and `2e1` read as whole numbers;
      `alpha` of 1e-12, which the lower-tail quantile must handle; `power` of
      1 - 1e-12; both ends of each count
- [x] write tests for malformed input: `alpha` of 0 or above 0.5, `power`
      equal to or below `alpha`, a count of `1.5`, a correlation outside 0 to
      1, 21 correlations, an empty list
- [x] pin the whole output of the example as literal text in a test, so that
      Python 3.11 and 3.13 are each compared with the same digits
- [x] implement `scripts/analyze.py` within the size rule; no name rules, and
      no entry in `NAMED`
- [x] write `SKILL.md` with the draft description, checked again; state that
      the test is two-sided, the rounding and the comparison rule, that the
      result is for equal cluster sizes, and what Task 1 settled for small
      groups
- [x] add the `tests/cases.json` entry; run `python3 tools/catalog.py`
- [x] run the suite on Python 3.11 and 3.13 - must pass before Task 6
- [x] commit: `feat: add study-power-planning`

### Task 6: Add `cluster-validation-indices`

**Files:**
- Create: `skills/cluster-validation-indices/SKILL.md`
- Create: `skills/cluster-validation-indices/LICENSE`
- Create: `skills/cluster-validation-indices/scripts/analyze.py`
- Create: `skills/cluster-validation-indices/examples/input.json`
- Create: `skills/cluster-validation-indices/examples/output.json`
- Create: `skills/cluster-validation-indices/references/sources.md`
- Create: `tests/test_cluster_validation_indices.py`
- Modify: `tests/cases.json`
- Modify: `tests/test_input_checks.py`
- Regenerate: `README.md`, `skills/catalog.json`

- [x] write `references/sources.md` from the Task 1 record, with a row for
      the range of a distance, which is a rule of this helper
- [x] build an invented example of six items on a line with whole-number
      distances, two clusters and a second partition that moves one item;
      derive each silhouette and the adjusted Rand index by hand in fractions;
      write the two example files
- [x] write tests: the worked example; identical partitions give an adjusted
      Rand index of 1; a partition under a renaming of its labels gives the
      same scores; labels as whole numbers, with -1 as an ordinary label;
      `pass`; `finding` for each limit; a score equal to its limit
- [x] write tests: `undetermined` for each undeclared limit, for one cluster,
      for all singletons, for absent `other_labels` and for a zero
      denominator of the adjusted Rand index; an item alone in its cluster
      and two duplicate items, each as settled in Task 1
- [x] write tests for malformed input: a matrix that is not square, a row of
      the wrong length, a negative distance, a distance below 1e-6 and above
      1e6, the asymmetric and non-zero-diagonal cases as settled in Task 1,
      label lists of the wrong length, 500 items and 501
- [x] write a test that an input over the item bound is refused before the
      matrix is read
- [x] add the skill to `NAMED` in `tests/test_input_checks.py`; if the helper
      defines `apart`, raise the count and its comment
- [x] implement `scripts/analyze.py` within the size rule; one pass over the
      matrix, sums in `fractions`
- [x] write `SKILL.md` with the draft description, checked again; say under
      Gotchas that both scores are computed on the items that were clustered
      and name `circular-analysis-audit`; state the noise-label rule
- [x] add the `tests/cases.json` entry; run `python3 tools/catalog.py`
- [x] run the suite on Python 3.11 and 3.13 - must pass before Task 7
- [x] commit: `feat: add cluster-validation-indices`

### Task 7: Point to the new skills from their neighbours

**Files:**
- Modify: `skills/pseudoreplication-audit/SKILL.md`
- Modify: `skills/clustered-resampling-inference/SKILL.md`
- Modify: `skills/grouped-split-design/SKILL.md`
- Modify: `skills/confounder-detection/SKILL.md`
- Modify: `docs/skill-contract.md`
- Modify: `skills/linear-probe-evaluation/SKILL.md`
- Modify: `skills/circular-analysis-audit/SKILL.md`
- Regenerate: `README.md`, `skills/catalog.json`

The descriptions of `unsupervised-unit-discovery`, `perch-embeddings`,
`individual-identity-control`, `hypothesis-falsification` and
`data-leakage-audit` are not changed.

- [x] in the three template 2 skills from pull request 6, add a
      `## Related skills` bullet: `pseudoreplication-audit` to
      `study-power-planning`, `clustered-resampling-inference` to
      `linear-probe-evaluation`, `grouped-split-design` to
      `linear-probe-evaluation` and to `recorder-site-shortcut-probe`
- [x] add the pointers that would have looked forward: in
      `linear-probe-evaluation` a bullet for `recorder-site-shortcut-probe`,
      in `circular-analysis-audit` a bullet for `cluster-validation-indices`
- [x] add a pointer to the description of `confounder-detection`, which has
      72 free characters. Candidate, 71 characters: ` or for a score a site
      could explain (use recorder-site-shortcut-probe)` before the final
      period. `docs/skill-contract.md` quotes this description under
      "## Description" and a test compares the two, so change both in this
      commit
- [x] check by search that each of the five new skills is named by at least
      one other skill; no test requires this for `research-quality`
- [x] run `python3 tools/catalog.py`, then the suite on Python 3.11 and 3.13
- [x] commit: `docs: point to the five new skills from their neighbours`

### Task 8: Verify acceptance criteria

- [x] all five skills exist, are template 2 and `research-quality`, and each
      has a test module and a `tests/cases.json` entry
- [x] every row for a published formula in every `references/sources.md` is
      `yes`; every `no` row is a rule or a measure of the helper and says so;
      each `no` row is named under `## Gotchas`
- [x] the status of each skill follows from its rows: `sources-pending` when
      a row is `no`, `checked` otherwise
- [x] no expected number in an example or a test came from helper output:
      each has a derivation in `SKILL.md` or a comment in the test
- [x] `NAMED` holds the four new helpers that read names and not
      `study-power-planning`; the count of helpers with `apart` and its
      comment agree with the code
- [x] `wc -l skills/*/scripts/analyze.py` for the five: each within the size
      rule, or the excess is recorded here with its reason
      ⚠️ 291, 259, 273, 185 and 268 lines, in the order of Tasks 2 to 6.
      Three are over about 260, by 8 to 31 lines. In each the copied block
      (name rules, `load`, the command) and the input checks take the
      space, and no check was dropped to save lines
- [x] for each helper, the bytes of output for n rows and for 2n rows: the
      ratio to the input does not grow
- [x] `python3 tools/catalog.py` leaves no diff
- [x] the suite passes on Python 3.13 and, with `mise exec python@3.11`, on
      Python 3.11
- [x] every calculation dropped along the way is listed in this plan with ⚠️

### Task 9: [Final] Update documentation and open the pull request

**Files:**
- Modify: `docs/field-guide.md`
- Modify: `tests/test_skills.py`
- Modify: `docs/skill-contract.md` (only if a rule was added or found wrong)
- Move: `docs/plans/20261228-independent-unit-skills-rest.md` to
  `docs/plans/completed/`

- [x] add one scenario to `docs/field-guide.md` that chains two of the new
      skills with an existing one. Every code block is a `sh` block that
      holds only lines of the form
      `python3 skills/<name>/scripts/analyze.py <input>`, run on the examples
      of the skills
- [x] add a test to `tests/test_skills.py` for the numbers the scenario
      states, against the helpers and against the text of the guide, as the
      tests of the array scenario do
- [x] update `docs/skill-contract.md` if a rule was added or found wrong
      during the work: at least a row for a distance in the table of numeric
      ranges, if the range of `cluster-validation-indices` is to be reused
      (no rule was added: the range of a distance is used by one skill
      and is stated in its `SKILL.md`. The only change to the contract is
      the quoted description of `confounder-detection`, in Task 7)
- [x] run the suite on Python 3.11 and 3.13
- [x] move this plan to `docs/plans/completed/`
- [x] push the branch and open the pull request against `main`; in its
      description give the table of skills, every row marked `no` with its
      reason, every calculation left out, and the helper line counts

## Post-Completion

**Review**:
- A multi-agent review of the pull request. If the major findings do not fall
  after about three rounds, stop and ask before another round.
- A scientific reading of the five formula sets by someone who uses them on
  field data. The suite checks arithmetic against hand derivations, not
  whether the chosen formula is the right one for a study.

**Left for later stages**:
- The calculations under "Not in this plan" in each skill block: scores per
  fold and grouped bootstrap intervals for a probe, neighbour shares by
  batch, split-half replication, simulated power for paired and count
  designs, normalized mutual information, bootstrap stability of clusters,
  scores over k.
- Pointers to the new skills from the five template 1 skills whose
  descriptions are full. They need shorter descriptions, which is a change to
  how those skills are chosen.
- The source debts of the four skills merged in pull request 6.
- The other two groups of the first wave and the with-skill and
  without-skill task set.
