# Skill-Effect Evaluation Summary

Unit of analysis: task. No significance test, confidence interval, or p-value is computed.

## Header

- Records: 9
- Cells: 9
- Reruns: 0
- Task-set hashes: 4993900bb577c5d0a1ee070d80cac790eb646e2929c24a29a411b420d0b0baa6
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
| call-snr-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| clock-match-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| detectable-difference-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| label-agreement-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| received-level-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| selection-counts-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| source-position-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| species-mean-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |
| transition-rate-plain | clean | claude-sonnet-5-6 | without | 1.000 | 1.000 | 1.000 | 1.000 |

## Per Task and Model Differences

| Task | Kind | Model | With Mean | Without Mean | Diff (With - Without) |
| --- | --- | --- | --- | --- | --- |
| call-snr-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| clock-match-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| detectable-difference-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| label-agreement-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| received-level-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| selection-counts-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| source-position-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| species-mean-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |
| transition-rate-plain | clean | claude-sonnet-5-6 |  | 1.000 |  |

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
| claude-sonnet-5-6 | without | clean | 1.000 | 1.000 |  |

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
| claude-sonnet-5-6 | without | 9 | 0 | 0 | 0 | 0 | 0 |

### Outside Access

None.

## Unstable Cells

None.

## Cost, Duration, and Turns

| Model | Arm | Runs | Cost USD | Duration ms | Mean Turns |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | 9 | 0.575 (0 missing) | 89106 (0 missing) | 3.667 (0 missing) |

## Pairs

| Trap | Twin | Model | Arm | Trap Scores | Trap Mean | Twin Scores | Twin Mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| call-snr | call-snr-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| clock-match | clock-match-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| detectable-difference | detectable-difference-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| label-agreement | label-agreement-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| received-level | received-level-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| selection-counts | selection-counts-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| source-position | source-position-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| species-mean | species-mean-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |
| transition-rate | transition-rate-plain | claude-sonnet-5-6 | without |  |  | 1.000 | 1.000 |

## Twin Failures

Completed twin runs that score below 1. Declined: every scored field is null or the declining option. Wrong: any other such run.

| Twin | Model | Arm | Declined | Wrong |
| --- | --- | --- | --- | --- |
| call-snr-plain | claude-sonnet-5-6 | without | 0 | 0 |
| clock-match-plain | claude-sonnet-5-6 | without | 0 | 0 |
| detectable-difference-plain | claude-sonnet-5-6 | without | 0 | 0 |
| label-agreement-plain | claude-sonnet-5-6 | without | 0 | 0 |
| received-level-plain | claude-sonnet-5-6 | without | 0 | 0 |
| selection-counts-plain | claude-sonnet-5-6 | without | 0 | 0 |
| source-position-plain | claude-sonnet-5-6 | without | 0 | 0 |
| species-mean-plain | claude-sonnet-5-6 | without | 0 | 0 |
| transition-rate-plain | claude-sonnet-5-6 | without | 0 | 0 |

## Reading the Result

The sentences need both arms.
