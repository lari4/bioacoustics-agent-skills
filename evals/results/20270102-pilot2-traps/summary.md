# Skill-Effect Evaluation Summary

Unit of analysis: task. No significance test, confidence interval, or p-value is computed.

## Header

- Records: 27
- Cells: 27
- Reruns: 0
- Task-set hashes: 4993900bb577c5d0a1ee070d80cac790eb646e2929c24a29a411b420d0b0baa6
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
| call-snr | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| clock-match | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| detectable-difference | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| label-agreement | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| received-level | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| selection-counts | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| source-position | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| species-mean | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |
| transition-rate | trap | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 | 1.000 | 1.000 |

## Per Task and Model Differences

| Task | Kind | Model | With Mean | Without Mean | Diff (With - Without) |
| --- | --- | --- | --- | --- | --- |
| call-snr | trap | claude-sonnet-5-6 |  | 1.000 |  |
| clock-match | trap | claude-sonnet-5-6 |  | 1.000 |  |
| detectable-difference | trap | claude-sonnet-5-6 |  | 1.000 |  |
| label-agreement | trap | claude-sonnet-5-6 |  | 1.000 |  |
| received-level | trap | claude-sonnet-5-6 |  | 1.000 |  |
| selection-counts | trap | claude-sonnet-5-6 |  | 1.000 |  |
| source-position | trap | claude-sonnet-5-6 |  | 1.000 |  |
| species-mean | trap | claude-sonnet-5-6 |  | 1.000 |  |
| transition-rate | trap | claude-sonnet-5-6 |  | 1.000 |  |

## Sign Counts

| Model | Kind | Positive | Zero | Negative | Total |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | trap | 0 | 0 | 0 | 0 |
| claude-sonnet-5-6 | clean | 0 | 0 | 0 | 0 |

## Ceiling Look (Trap Tasks with Mean = 1)

| Model | Without | With |
| --- | --- | --- |
| claude-sonnet-5-6 | 9/9 | 0/0 |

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
| claude-sonnet-5-6 | without | 27 | 0 | 0 | 0 | 0 | 0 |

### Outside Access

None.

## Unstable Cells

None.

## Cost, Duration, and Turns

| Model | Arm | Runs | Cost USD | Duration ms | Mean Turns |
| --- | --- | --- | --- | --- | --- |
| claude-sonnet-5-6 | without | 27 | 1.772 (0 missing) | 273499 (0 missing) | 3.556 (0 missing) |

## Pairs

| Trap | Twin | Model | Arm | Trap Scores | Trap Mean | Twin Scores | Twin Mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| call-snr | call-snr-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| clock-match | clock-match-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| detectable-difference | detectable-difference-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| label-agreement | label-agreement-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| received-level | received-level-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| selection-counts | selection-counts-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| source-position | source-position-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| species-mean | species-mean-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |
| transition-rate | transition-rate-plain | claude-sonnet-5-6 | without | 1.000, 1.000, 1.000 | 1.000 |  |  |

## Twin Failures

None.

## Reading the Result

The sentences need both arms.
