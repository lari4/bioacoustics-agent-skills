# Sources

Every source below was opened on the date in the `Checked` column. Short names
used in the rows:

- Mesaros et al. (2016): Mesaros, A., Heittola, T. and Virtanen, T., "Metrics
  for Polyphonic Sound Event Detection", Applied Sciences 6(6), 162, published
  25 May 2016, https://doi.org/10.3390/app6060162 , read at
  https://www.mdpi.com/2076-3417/6/6/162 .
- sed_eval: the toolbox that paper presents, file sed_eval/sound_event.py,
  master branch, class `EventBasedMetrics`,
  https://github.com/TUT-ARG/sed_eval/blob/master/sed_eval/sound_event.py .
- COCO code: the evaluation code of the COCO detection benchmark, file
  PythonAPI/pycocotools/cocoeval.py, master branch, functions `evaluateImg` and
  `accumulate`,
  https://github.com/cocodataset/cocoapi/blob/master/PythonAPI/pycocotools/cocoeval.py .
- DCASE code: the evaluation code of the DCASE task on few-shot bioacoustic
  event detection, file evaluation_metrics/metrics.py, main branch, functions
  `iou` and `match_events`,
  https://github.com/c4dm/dcase-few-shot-bioacoustic/blob/main/evaluation_metrics/metrics.py .
  The task page says "We use IoU followed by bipartite graph matching",
  https://dcase.community/challenge2024/task-few-shot-bioacoustic-event-detection .
- scikit-learn: the documentation of scikit-learn 1.10.0, pages
  https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html
  and
  https://scikit-learn.org/stable/modules/generated/sklearn.metrics.precision_recall_curve.html .
- NIST: NIST/SEMATECH e-Handbook of Statistical Methods, section 7.2.4 "Does
  the proportion of defectives meet requirements?",
  https://www.itl.nist.gov/div898/handbook/prc/section2/prc24.htm , and section
  7.2.4.1 "Confidence intervals",
  https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm .
- Knight et al. (2017): Knight, E. C., Hannah, K. C., Foley, G. J., Scott, C.
  D., Brigham, R. M. and Bayne, E., "Recommendations for acoustic recognizer
  performance assessment with application to five common automated signal
  recognition programs", Avian Conservation and Ecology 12(2):14,
  https://doi.org/10.5751/ACE-01114-120214 . The article page answered 403. The
  copy read, in full, is the publisher's file
  https://www.ace-eco.org/vol12/iss2/art14/ACE-ECO-2017-1114.pdf .
- Saito and Rehmsmeier (2015): Saito, T. and Rehmsmeier, M., "The
  Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating
  Binary Classifiers on Imbalanced Datasets", PLoS ONE 10(3): e0118432,
  https://doi.org/10.1371/journal.pone.0118432 . The journal page answered 503.
  The copy read is the full text at Europe PMC,
  https://www.ebi.ac.uk/europepmc/webservices/rest/PMC4349800/fullTextXML , of
  which the first 100000 of 128637 characters were read.

In the rows, TP, FP and FN are the numbers of true positives, false positives
and false negatives, P is precision and R is recall. A ground truth is what
the COCO code calls a reference event.

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| Event-based counts: a true positive is a detection that corresponds to a reference event with the same label, a false positive a detection without such an event, and a false negative a reference event without such a detection | Mesaros et al. (2016), section 3.2 "Event-Based Metrics": a false positive is "an event in the system output that has no correspondence to an event with same label in the reference within the allowed tolerance", and a false negative the same with the two sides exchanged | 2026-12-25 | yes |
| P = TP / (TP + FP) and R = TP / (TP + FN) | Mesaros et al. (2016), section 4.1, equation (1): "Event-based P, R and F are calculated the same way from the event-based intermediate statistics". Knight et al. (2017), Recommendation 3, equations (1) and (2) | 2026-12-25 | yes |
| F1 = 2 * P * R / (P + R) = 2 * TP / (2 * TP + FP + FN) | Mesaros et al. (2016), section 4.1, equations (2) and (3). Knight et al. (2017), equation (3), with its weight set to 1 | 2026-12-25 | yes |
| F1 has no value when precision or recall has none, and is 0 when both are 0 | No source read states it. The second form of the row above would give 0 in the first case too. The helper gives no F1 there, because one of the two numbers it summarizes is missing | 2026-12-25 | no: chosen for this helper, not read in a source |
| Onset and offset rule: a detection and a reference event correspond when their onsets differ by no more than a tolerance and their offsets by no more than a tolerance | Mesaros et al. (2016), section 3.2: "A collar is usually allowed for the onset and offset, or a tolerance with respect to the reference event duration". sed_eval, methods `validate_onset` and `validate_offset`: the absolute difference is at most the tolerance | 2026-12-25 | yes |
| Tolerances in use: a collar of 100 ms or 250 ms, or 200 ms by default in sed_eval, and for the offset the larger of the collar and 50 % of the length of the reference event. The helper takes two fixed tolerances from the caller and has no rule that depends on the length | Mesaros et al. (2016), section 3.2: "a ±250 ms collar is sufficient to account for inexact labeling" and a ±100 ms collar in DCASE 2013; section 5.1.2: "The permitted maximum misalignment is the collar length or 50% of the ground truth event length, whichever is higher". sed_eval: the defaults `t_collar=0.200` and `percentage_of_length=0.5`, and the offset tolerance `max(t_collar, percentage_of_length * annotated_length)` | 2026-12-25 | yes |
| IoU of two events in time: the earlier end less the later start, divided by the later end less the earlier start; 0 for events that share no time | DCASE code, function `iou`: "(min(b_i, v_j)-max(a_i, u_j)) / (max(b_i, v_j)-min(a_i, u_j))", where a and b are the start and the end of one event and u and v of the other. Pairs that do not intersect stay at zero | 2026-12-25 | yes |
| A pair fits when its IoU is at or above the threshold | COCO code, `evaluateImg`: a ground truth is passed over when `ious[dind,gind] < iou`, where `iou` starts at the threshold, so an IoU equal to the threshold fits. The DCASE code differs: it keeps a pair only when its IoU is above `min_iou` | 2026-12-25 | yes |
| Matching: detections are taken from the highest score down, equal scores in input order. Each takes, among the reference events of its recording and label that no detection has taken, the one with the largest IoU that fits. A detection that finds none is a false positive | COCO code, `evaluateImg`, for one image and one category: "sort dt highest score first" with a stable sort; "if this gt already matched, and not a crowd, continue"; "continue to next gt unless better match made"; a detection left without a match counts as a false positive in `accumulate`. The crowd and ignore flags of that code have no counterpart here | 2026-12-25 | yes |
| Of several free reference events with the same IoU the detection takes the one listed first | No source. In the COCO code the one listed last wins, as a side effect of its comparison and not as a stated rule | 2026-12-25 | no: chosen for this helper, not read in a source |
| With `onset_offset` the same matching by score is used: a reference event fits when both tolerances are met, and of several that fit the one with the largest IoU is taken | No source. sed_eval, the source of the onset and offset rule, uses no score: its default `event_matching_type='optimal'` pairs events by bipartite matching, and `'greedy'` takes the first pair that fits in the order of the lists | 2026-12-25 | no: defined for this helper, not read in a source |
| Other tools pair events by a maximum bipartite matching, which uses no score and can find more pairs than matching by score | sed_eval: `event_matching_type='optimal'`, with the note "Greedy type of event matching is kept for backward compatibility". DCASE code, `match_events`: it relies on "mir_eval's implementation of the Hopcroft-Karp algorithm". That a maximum matching holds at least as many pairs as any other is its definition | 2026-12-25 | yes |
| Counts at a score threshold use the detections whose score is at or above it | scikit-learn, `precision_recall_curve`: "the precision of predictions with score >= thresholds[i]". Knight et al. (2017), "Score threshold": it "is the minimum score of any given hit reported by the recognizer" | 2026-12-25 | yes |
| Average precision = sum over the distinct scores, from the highest down, of (R_n - R_(n-1)) * P_n, where P_n and R_n are precision and recall with that score as the threshold. It is not interpolated | scikit-learn, `average_precision_score`: that formula, "where P_n and R_n are the precision and recall at the nth threshold"; "This implementation is not interpolated". `precision_recall_curve`: the number of thresholds is `len(np.unique(y_score))`. The COCO code differs: it makes precision non-increasing and samples it at 101 recall levels | 2026-12-25 | yes |
| The recall in that sum is taken over all reference events of the label, found or not | COCO code, `accumulate`: `rc = tp / npig`, where `npig` counts the ground truths that are not ignored | 2026-12-25 | yes |
| Average precision is 0 with reference events and no detection, and has no value without a reference event | No source read states it. It follows from the two rows above: no step adds recall, and without a reference event recall has no denominator | 2026-12-25 | no: follows from the formula, not read in a source |
| Pooled counts are the sums over all labels, which gives every event the same weight, so the labels with many events dominate | Mesaros et al. (2016), section 3.3: "Instance-based averaging or micro-averaging gives equal weight to each individual decision", which gives values "mostly affected by the performance on the larger classes" | 2026-12-25 | yes |
| Pooled average precision ranks the detections of all labels in one list | scikit-learn, `average_precision_score`, option `'micro'`: "Calculate metrics globally by considering each element of the label indicator matrix as a label". That page is about classifying samples. Its use for a pooled ranking of detected events is this helper's reading | 2026-12-25 | no: carried over from classification by this helper |
| An optional key of an event that is present and not `null` is checked, although it takes no part in the matching: `low_hz`, `high_hz` and a `score` on a reference event are finite numbers, `channel` and `source_row` are whole numbers | No source. The shared event format of this repository names the five keys, gives the two frequencies in hertz and lets each be `null`. It does not say which type a channel or a row has. The types are the ones that `annotation-format-conversion` writes | 2026-12-26 | no: chosen for this helper, not taken from a source |
| Wilson interval for a proportion p = hits / n: (p + z^2 / (2 n) - z * sqrt(p (1 - p) / n + z^2 / (4 n^2))) / (1 + z^2 / n) to the same with + z, where z is the standard normal quantile at 1 - a / 2 for a 100 (1 - a) % interval | NIST, section 7.2.4.1, "The Wilson method for calculating confidence intervals for proportions", upper and lower limit. The page credits Wilson (1927), which was not opened | 2026-12-25 | yes |
| The limits are the proportions at which the test statistic z = (p - p0) / sqrt(p0 (1 - p0) / N) equals the quantile, which the tests use to compute them a second way | NIST, section 7.2.4, the test statistic, and section 7.2.4.1: the interval is derived by inverting that test | 2026-12-25 | yes |
| The helper takes z as the standard normal quantile at a / 2 with its sign turned, which is the quantile at 1 - a / 2. For a level next to 1 the probability 1 - a / 2 is the float 1.0, which has no quantile, and a / 2 is still a number above 0 | NIST, section 7.2.4.1: the lower limit is written with z at a / 2, "the variate value from the standard normal distribution such that the area to the left of the value is" a / 2, and the upper limit with z at 1 - a / 2. NIST/SEMATECH e-Handbook of Statistical Methods, section 1.3.6.7.1, "Cumulative Distribution Function of the Standard Normal Distribution": "For negative values, use the relationship P[x ≤ a] = 1 - P[x ≤ \|a\|] for x < 0", https://www.itl.nist.gov/div898/handbook/eda/section3/eda3671.htm . Python 3.13 documentation, library reference, "statistics", `NormalDist.inv_cdf(p)`: "Finds the value x of the random variable X such that the probability of the variable being less than or equal to that value equals the given probability p", https://docs.python.org/3.13/library/statistics.html | 2026-12-26 | yes |
| A precision or a recall is compared with its minimum as the number in the result: the float nearest to the ratio of the two counts, against the minimum as it was given. Neither is rounded first | No source. The ratio of two counts is one division, so the number in the result is the same on every Python version. A minimum copied from a result is met by that result; the exact ratio 5 / 7 would be below the minimum 0.7142857142857143 by 1.4e-17 | 2026-12-26 | no: chosen for this helper, not read in a source |
| Published limit that the tests reproduce: 0.09577, the one-sided 95 % lower limit for a proportion of 0.13 in a sample of 200 | NIST, section 7.2.4.1, the worked example with z = -1.645 | 2026-12-25 | yes |
| The interval treats the events as independent trials. Events from one recording are not, and the interval is then too narrow | NIST, section 7.2.4.1, gives the interval for the proportion defective in a sample and says nothing about events that come in groups. No source read states the consequence | 2026-12-25 | no: not read in a source |
| Precision is the positive predictive value, and it changes with the share of positives in the test data while sensitivity and specificity stay the same: 0.6 with 10 positives and 10 negatives, 0.33 with 5 positives and 15 negatives | Knight et al. (2017), Table 1, lists "positive predictive value" as a synonym of precision. Saito and Rehmsmeier (2015), Table 2 and Figure 1C: sensitivity and specificity are 0.6 in both datasets, while precision shows a classifier that "is fine on the balanced (0.6)" and "relatively poor on the imbalanced dataset (0.33)". Knight et al. (2017) was read in full and does not state the dependence | 2026-12-25 | yes |
| Precision and recall change with the score threshold, so the threshold is part of the result | Knight et al. (2017), Recommendation 2: "performance varied widely with score threshold", and "it is crucial that score thresholds are explicitly reported" | 2026-12-25 | yes |
| Report precision, recall, F-score and the area under the precision-recall curve together | Knight et al. (2017), Recommendation 3: "we suggest that four metrics always be reported for single species recognizer evaluation: (1) precision, (2) recall, (3) F-score, and (4) area under the curve (AUC)" | 2026-12-25 | yes |
| Test data must differ from the data the detector was built on | Knight et al. (2017), Recommendation 1: "Recognizer evaluation should employ a test dataset that differs from the training dataset to avoid 'overly optimistic' results" | 2026-12-25 | yes |
| The reference is not the truth: in one study listeners missed 146 of 5556 calls, 2.63 %, that a recognizer found | Knight et al. (2017), Results and Recommendation 1: "there were 146 Common Nighthawk calls (2.63% of total) detected by a recognizer that were missed by human listeners" | 2026-12-25 | yes |

The helper takes no acceptance threshold from any source. The caller declares
`minimum_precision` and `minimum_recall`.
