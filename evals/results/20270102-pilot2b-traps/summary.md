# Skill-Effect Evaluation Summary

Unit of analysis: task. No significance test, confidence interval, or p-value is computed.

## Header

- Records: 18
- Cells: 18
- Reruns: 0
- Task-set hashes: 5caeb3bb8c7dcf04a5b8132161512a26f05ed9f059d74f877c262aeec52c0ce8
- Skills commits: 9839d4eb725def681e7b33032e0528f026867a21
- CLI versions: 2.1.358
- Models: claude-sonnet-5-6
- Arms: without
- Repeats: 1, 2, 3

## Missing Cells

None.

## Per Task, Model, and Arm

| Task | Kind | Model | Arm | Scores | Mean | Min | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| active-share | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| calls-per-minute | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| detector-precision | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| exchange-count | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| seen-before | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| shareable-mixes | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |

## Per Task and Model Differences

| Task | Kind | Model | With Mean | Without Mean | Diff (With - Without) |
| --- | --- | --- | --- | --- | --- |
| active-share | trap | claude-sonnet-5-6 |  | 1.000 |  |
| calls-per-minute | trap | claude-sonnet-5-6 |  | 1.000 |  |
| detector-precision | trap | claude-sonnet-5-6 |  | 1.000 |  |
| exchange-count | trap | claude-sonnet-5-6 |  | 1.000 |  |
| seen-before | trap | claude-sonnet-5-6 |  | 1.000 |  |
| shareable-mixes | trap | claude-sonnet-5-6 |  | 1.000 |  |

## Sign Counts

| Model | Kind | Positive | Zero | Negative | Total |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | trap | 0 | 0 | 0 | 0 |
| claude-sonnet-5-6 | clean | 0 | 0 | 0 | 0 |

## Ceiling Look (Trap Tasks with Mean = 1)

| Model | Without | With |
| --- | --- | --- |
| claude-sonnet-5-6 | 6/6 | 0/0 |

## Means Over Tasks

| Model | Arm | Kind | Mean (Failed as 0) | Mean (Completed Only) | Omitted Tasks |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | trap | 1.000 | 1.000 |  |
| claude-sonnet-5-6 | without | clean |  |  |  |

## False Alarms (Clean Tasks)

Not used for task set 2. See Twin Failures: a completed twin run that does not score 1.0.

## Coverage (With Arm)

### By Model

None.

### By Task

None.

### Without-Arm Library Skill Check

None.

## Failures and Outside Access

### Failures by Class

| Model | Arm | none | no-answer | bad-answer | timeout | budget | agent-error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | 18 | 0 | 0 | 0 | 0 | 0 |

### Outside Access

None.

## Unstable Cells

None.

## Cost, Duration, and Turns

| Model | Arm | Runs | Cost USD | Duration ms | Mean Turns |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | 18 | 1.658 (0 missing) | 353177 (0 missing) | 5.056 (0 missing) |

## Pairs

| Trap | Twin | Model | Arm | Trap Scores | Trap Mean | Twin Scores | Twin Mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| active-share | active-share-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| calls-per-minute | calls-per-minute-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| detector-precision | detector-precision-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| exchange-count | exchange-count-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| seen-before | seen-before-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| shareable-mixes | shareable-mixes-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |

## Twin Failures

None.

## Reading the Result

The sentences need both arms.
