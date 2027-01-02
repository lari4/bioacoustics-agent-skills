# Skill-Effect Evaluation Summary

Unit of analysis: task. No significance test, confidence interval, or p-value is computed.

## Header

- Records: 6
- Cells: 6
- Reruns: 0
- Task-set hashes: 5caeb3bb8c7dcf04a5b8132161512a26f05ed9f059d74f877c262aeec52c0ce8
- Skills commits: 9839d4eb725def681e7b33032e0528f026867a21
- CLI versions: 2.1.358
- Models: claude-sonnet-5-6
- Arms: without
- Repeats: 1

## Missing Cells

None.

## Per Task, Model, and Arm

| Task | Kind | Model | Arm | Scores | Mean | Min | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| active-share-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| calls-per-minute-plain | clean | claude-sonnet-5-6 | without | 0.333 | 0.333 | 0.333 | 0.333 |
| detector-precision-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| exchange-count-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| seen-before-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| shareable-mixes-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |

## Per Task and Model Differences

| Task | Kind | Model | With Mean | Without Mean | Diff (With - Without) |
| --- | --- | --- | --- | --- | --- |
| active-share-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| calls-per-minute-plain | clean | claude-sonnet-5-6 |  | 0.333 |  |
| detector-precision-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| exchange-count-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| seen-before-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| shareable-mixes-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |

## Sign Counts

| Model | Kind | Positive | Zero | Negative | Total |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | trap | 0 | 0 | 0 | 0 |
| claude-sonnet-5-6 | clean | 0 | 0 | 0 | 0 |

## Ceiling Look (Trap Tasks with Mean = 1)

| Model | Without | With |
| --- | --- | --- |
| claude-sonnet-5-6 | 0/0 | 0/0 |

## Means Over Tasks

| Model | Arm | Kind | Mean (Failed as 0) | Mean (Completed Only) | Omitted Tasks |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | trap |  |  |  |
| claude-sonnet-5-6 | without | clean | 0.889 | 0.889 |  |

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
| claude-sonnet-5-6 | without | 6 | 0 | 0 | 0 | 0 | 0 |

### Outside Access

None.

## Unstable Cells

None.

## Cost, Duration, and Turns

| Model | Arm | Runs | Cost USD | Duration ms | Mean Turns |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | 6 | 0.522 (0 missing) | 113637 (0 missing) | 5.333 (0 missing) |

## Pairs

| Trap | Twin | Model | Arm | Trap Scores | Trap Mean | Twin Scores | Twin Mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| active-share | active-share-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| calls-per-minute | calls-per-minute-plain | claude-sonnet-5-6 | without |  |  | 0.333 | 0.333 |
| detector-precision | detector-precision-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| exchange-count | exchange-count-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| seen-before | seen-before-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| shareable-mixes | shareable-mixes-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |

## Twin Failures

Completed twin runs that score below 1. Declined: every scored field is null or the declining option. Wrong: any other such run.

| Twin | Model | Arm | Declined | Wrong |
| --- | --- | --- | --- | --- |
| active-share-plain | claude-sonnet-5-6 | without | 0 | 0 |
| calls-per-minute-plain | claude-sonnet-5-6 | without | 0 | 1 |
| detector-precision-plain | claude-sonnet-5-6 | without | 0 | 0 |
| exchange-count-plain | claude-sonnet-5-6 | without | 0 | 0 |
| seen-before-plain | claude-sonnet-5-6 | without | 0 | 0 |
| shareable-mixes-plain | claude-sonnet-5-6 | without | 0 | 0 |

## Reading the Result

The sentences need both arms.
