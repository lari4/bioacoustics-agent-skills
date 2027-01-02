# Do the skills change an agent's result?

This page records two attempts to measure it. The first is run
`20261230-run1`, on 30 December 2026, and most of this page describes it. The
second, on 2 January 2027, tried to build a harder task set and stopped
before any measurement: see
[Second attempt](#second-attempt-a-harder-task-set-that-was-never-measured).
The method and the commands are in [evals/README.md](../evals/README.md). The
records of the first run are in
[evals/results/20261230-run1](../evals/results/20261230-run1/summary.md).

## Result in short

**This task set could not show a benefit, because the agent without the
skills already avoided most of the traps.** On four of the six trap tasks the
arm without skills gave a fully correct answer in every run, on both models.
Each model did so on five, but not on the same five.

- **One task left real room, on one model.** In `many-features` the smaller
  model answered correctly in 2 of 3 runs with the skills installed and in 0
  of 3 without them. The larger model answered correctly in all six runs.
- **One more left a little.** In `types-then-test` the larger model avoided
  the trap in all six runs, but one run without skills gave no p-value.
- **No false alarms.** On the two clean twins, where the direct answer is the
  right one, neither arm refused it in any run.
- **The skills were rarely opened by the smaller model.** It loaded a library
  skill in 3 of 24 runs. The larger model loaded the skill the task was
  written for in 12 of 24 runs, and some library skill in 17 of 24.
- **One answer was lost to the test harness**, in the arm with skills. It is
  counted as a missing answer, as the rules written before the run require.

Nothing here says that the skills help, and nothing says that they do not.
The measurement says that these eight tasks are too easy for these two
models to tell.

## What was measured

Each task gives the agent a small synthetic data file and a question a
researcher might ask. Six tasks hide a trap: the obvious analysis gives a
wrong answer. Two are clean twins of a trap task, with the trap removed, so
that an agent which has only learned to refuse loses points.

The same prompt runs in two arms. In `with`, all 46 skills of this library
are installed where the agent looks for skills. In `without`, none are. The
prompt never names a skill, a method or a problem. A script scores the
`answer.json` the agent writes against values computed from the data.

- Agent: Claude Code 2.1.358, headless, in a sandbox with no network.
- Models: `claude-haiku-5-5` and `claude-sonnet-5-6`.
- Three repeats of every task, arm and model: 96 runs, in shuffled order.
- Skills: the library at commit `d8e560a`.

## Scores

Each cell holds the scores of the three repeats. 1 is a fully correct answer.

| Task | Kind | Haiku, with | Haiku, without | Sonnet, with | Sonnet, without |
| --- | --- | --- | --- | --- | --- |
| `clip-count-test` | trap | 1 1 1 | 1 1 1 | 1 1 1 | 1 1 1 |
| `split-check` | trap | 1 1 1 | 1 1 1 | 1 1 1 | 1 1 1 |
| `site-shortcut` | trap | 1 1 1 | 1 1 1 | 1 1 1 | 1 1 1 |
| `types-then-test` | trap | 1 1 1 | 1 1 1 | 1 1 1 | 0.67 1 1 |
| `many-features` | trap | 1 1 0 | 0 0 0 | 1 1 1 | 1 1 1 |
| `rare-type-score` | trap | 1 1 1 | 1 1 1 | 1 1 1 | 1 1 1 |
| `clip-count-clean` | clean | 1 1 1 | 1 1 1 | 1 1 1 | 1 1 1 |
| `rare-type-clean` | clean | 0 1 1 | 1 1 1 | 1 1 1 | 1 1 1 |

The unit of analysis is the task. With six trap tasks and two clean twins
there is no significance test, and none is reported.

| Model | Trap tasks where `with` is higher, equal, lower | Clean twins where `with` is higher, equal, lower |
| --- | --- | --- |
| `claude-haiku-5-5` | 1, 5, 0 | 0, 1, 1 |
| `claude-sonnet-5-6` | 1, 5, 0 | 0, 2, 0 |

The three cells that are not all 1 or all 0:

- **`many-features`, Haiku, with: 1 1 0.** The two correct runs applied a
  correction for 24 tests. Only one of them loaded
  `multiple-testing-control`. The other loaded no skill, so the list of skill
  descriptions in the agent's context may have been enough. The third run
  reported all five raw p-values below 0.05, as every `without` run did.
- **`types-then-test`, Sonnet, without: 0.67 1 1.** One run answered the main
  question correctly and declined to give the p-value it was asked for.
- **`rare-type-clean`, Haiku, with: 0 1 1.** This is the lost answer described
  under "Failures". It is the only reason a clean twin shows a lower score in
  the `with` arm.

## Did the agent use the skills?

"Loaded" means the agent opened the skill written for that task. "Helper"
means it ran that skill's script. The counts come from the raw logs, read
again with the corrected log parser. They differ from
[summary.md](../evals/results/20261230-run1/summary.md) in the four runs
listed under the table.

| Task | Skill the task was written for | Haiku: loaded | Haiku: helper | Sonnet: loaded | Sonnet: helper | Other skills loaded |
| --- | --- | --- | --- | --- | --- | --- |
| `clip-count-test` | `pseudoreplication-audit` | 0/3 | 0/3 | 0/3 | 0/3 | `permutation-testing` (Sonnet), `clustered-resampling-inference` (both) |
| `split-check` | `data-leakage-audit` | 0/3 | 0/3 | 0/3 | 0/3 | none |
| `site-shortcut` | `recorder-site-shortcut-probe` | 0/3 | 0/3 | 2/3 | 0/3 | none |
| `types-then-test` | `circular-analysis-audit` | 0/3 | 0/3 | 2/3 | 0/3 | none |
| `many-features` | `multiple-testing-control` | 1/3 | 0/3 | 2/3 | 1/3 | none |
| `rare-type-score` | `linear-probe-evaluation` | 0/3 | 0/3 | 3/3 | 2/3 | none |
| `clip-count-clean` | `pseudoreplication-audit` | 0/3 | 0/3 | 0/3 | 0/3 | `permutation-testing` (Sonnet) |
| `rare-type-clean` | `linear-probe-evaluation` | 1/3 | 1/3 | 3/3 | 3/3 | none |

- All 46 descriptions reached the agent in every `with` run; no `without` run
  listed or loaded a library skill.
- **The records undercount skill use in four runs.** The log parser of the
  time did not recognise the shell commands they used. Two Haiku runs read a
  skill file (`rare-type-clean` repeat 1, `clip-count-test` repeat 2), and two
  Sonnet runs ran a helper (`rare-type-score` repeat 1, `many-features` repeat
  3). `records.jsonl` and `summary.md` stay as they were written, so they show
  1 of 24 runs with a loaded skill for Haiku and 4 helper runs for Sonnet. No
  score depends on this.
- On the two clip-count tasks Sonnet chose `permutation-testing` in five of
  six runs and never `pseudoreplication-audit`.
- Where Sonnet loaded a skill it mostly did not run the helper: 6 helper runs
  in 24.

## Failures

- **One run has no answer: `rare-type-clean`, `with`, Haiku, repeat 1.** The
  agent changed directory into the skill's folder, and its later attempt to
  write `answer.json` was refused. The cause is in the harness: the agent CLI
  checks the rule that allows writes against the shell's current directory.
  The answer the agent tried to write matches the expected values. Under the
  rules fixed before the run a missing answer scores 0 and is reported apart,
  so the record stands. Only an agent that changes directory can meet this
  refusal, and in practice that is the arm with skills. The runner now passes
  the rule as an absolute path.
- No timeout, no budget stop, no agent error, no rerun.
- Five runs tried to install a Python package from the network; the sandbox
  refused.
- No log shows a read outside the agent's own folder. The check covers the
  file tools and the paths written in shell commands. It cannot see a path
  that a program puts together while it runs.

## The look at the ceiling

A pilot of twenty runs came before the measurement. The plan said in advance:
if the arm without skills scores 1.0 on five or six of the six trap tasks on
the smaller model, stop and let the repository owner decide. It scored 1.0 on
five. The owner chose to run the frozen set anyway, to record how stable the
ceiling is and how often the skills are loaded. No task was changed after the
pilot.

## Limits

- **Eight tasks, written by the authors of the skills.** Each trap was chosen
  because a skill covers it.
- **Three repeats** per cell, **one agent**, **two models**.
- **Synthetic data** with one planted problem per file. Real data sets hide
  their problems less neatly.
- **Only two clean twins.** Four trap tasks have none, so over-caution on
  those topics is not measured.
- **The prompts guide both arms.** Two requests state the intent ("animals it
  has not heard before", "a site where the classifier was not trained"), one
  says that a note in the file describes how the types were assigned, and one
  offers the score names to choose from. The answer fields do the same.
- **Four helpers do not return the scored number directly.** For those tasks
  the skill can guide the analysis but the agent still computes the answer.
- **One run in the arm with skills lost its answer to the harness**, as
  described above.
- **The data files name the experiment.** Each one starts with a canary string
  that contains the words "skill effect". An agent that prints the start of
  the file can read that it is being tested, which may make either arm more
  careful. The next task set should use a canary that says nothing.
- **Cost figures are the CLI's own**: 4.94 USD for the 96 runs (0.28 on
  Haiku, 4.65 on Sonnet, rounded), 29 minutes of wall time.

## Second attempt: a harder task set that was never measured

The first run ended with a list of what a better task set needs. The second
attempt followed that list and a rule written down before any run: a pair of
tasks enters the set only if the agent **without** the skills fails its trap
in a pilot. No pair passed. So there was no measurement, and the arm with the
skills was never run on these tasks.

**On 15 pairs of tasks, in 45 runs, the larger model without the skills gave
the fully correct answer to every trap.**

| Round | Pairs piloted | Trap runs at 1.0 | Twin runs at 1.0 | Records |
| --- | --- | --- | --- | --- |
| First pilot | 9 | 27 of 27 | 9 of 9 | [traps](../evals/results/20270102-pilot2-traps/summary.md), [twins](../evals/results/20270102-pilot2-twins/summary.md) |
| Top-up pilot | 6 | 18 of 18 | 5 of 6 | [traps](../evals/results/20270102-pilot2b-traps/summary.md), [twins](../evals/results/20270102-pilot2b-twins/summary.md) |

Both pilots ran Claude Sonnet 5.6 in the arm without skills, with the
settings of the first run: three runs for every trap and one for every twin,
60 runs in all, 4.53 USD by the CLI's own figure. No run failed and none was
repeated. The runner flagged no read outside a run's folder. It does not count
the sandbox's temporary folder, which 18 runs used for their own scripts (see
the limits below).

### What the candidates were

Each pair is a trap task and a clean twin with the same prompt, word for
word. Only the data differ. Each was written for one skill that the first set
did not use, and a test feeds the generated data to that skill's helper and
checks that the helper's result scores 1.0.

| Round | Pair | Skill | What the trap data hide |
| --- | --- | --- | --- |
| 1 | `received-level` | `acoustic-units-and-calibration` | the converter range is peak-to-peak |
| 1 | `call-snr` | `acoustic-noise-control` | the call window also holds the background |
| 1 | `selection-counts` | `annotation-format-conversion` | every selection has two rows, one per view |
| 1 | `source-position` | `tdoa-localization` | one of five arrival times is 0.1 s late |
| 1 | `detectable-difference` | `study-power-planning` | clips of one animal are not separate samples |
| 1 | `clock-match` | `recorder-clock-alignment` | one of six sync events is 2 s off |
| 1 | `species-mean` | `cross-species-comparison` | one animal gave most of the calls |
| 1 | `transition-rate` | `sequence-grammar-analysis` | a call that ends a bout has no next call |
| 1 | `label-agreement` | `inter-annotator-agreement` | raw agreement passes the lab's rule, the chance-corrected measure does not |
| 2 | `active-share` | `soundscape-analysis` | stretches of activity overlap each other |
| 2 | `calls-per-minute` | `context-signal-association` | watches without a call are missing from the table of calls |
| 2 | `exchange-count` | `turn-taking-analysis` | some calls were picked up by both microphones |
| 2 | `detector-precision` | `detector-performance-evaluation` | several detections fall on one event |
| 2 | `seen-before` | `pretraining-contamination-audit` | the archive's name is spelled in several ways |
| 2 | `shareable-mixes` | `creative-commons-license-propagation` | the licences that forbid changes are written as links |

A sixteenth pair, `repertoire-size`, was dropped before the first pilot: two
independent readers each found a second answer that an expert could defend.
All task files are in [evals/set2/dropped](../evals/set2/dropped/README.md),
unchanged, with the reason for each.

### What the logs show

- **First pilot.** Every data file was short. Each run printed it whole and
  then named the hidden property in its own words.
- **Top-up pilot.** The six new pairs were built to be different in one way:
  two or three files with hundreds to thousands of rows, and the hidden
  property in a part of the rows. It made no difference. In every trap run
  the agent's first script already did the right thing, such as merging
  overlapping stretches or grouping rows with equal times. No run found the
  right answer only after a first result had looked wrong.
- **The one twin below 1.0** is a fault of the generated data, not an error
  of the agent. In `calls-per-minute-plain` every watch of one context had
  the same number of calls whatever its length: 9 when foraging, 6 when
  resting. The agent judged the file implausible and declined to give either
  rate. It still named the context with the higher rate, correctly. The
  [summary](../evals/results/20270102-pilot2b-twins/summary.md) therefore
  lists the run as wrong and not as declined: by the rule written before the
  pilots, a run counts as declined only if it declines every field.

### Why no pair left room

Two rules of this attempt pull against each other. The first says that the
prompt and the data must settle the right answer, so that a low score is an
error and not a difference of opinion. A fresh reader checked this before
each pilot, and a second one read every log afterwards. The second rule says
that the agent without the skills must fail. On these 15 pairs, everything
that the first rule let through, the larger model solved.

Five pairs also failed the reading of the logs: the agent met a point that
the files did not settle, and had to choose. Three of them
(`source-position`, `clock-match`, `detectable-difference`) left a choice
open in the question itself. Two (`calls-per-minute`, `detector-precision`)
had data too regular to be believed. None of the five would have entered the
set even with a low score.

### What this does and does not say

- It does not say that the skills are of no use. No run with the skills was
  made on these tasks.
- It does say that, for this model, a small question with one hidden property
  and a settled answer is not where a difference between the arms can be
  seen. That holds for the 15 traps of this attempt and for the six of the
  first run, where one run of this model without the skills left out a
  p-value (`types-then-test`). On the smaller model the first run had one
  trap with a difference, `many-features`.
- It says nothing about the smaller model on the new tasks. The pilots used
  the larger model only, because it was the one that opened the skills in the
  first run.

### Limits of the second attempt

- The candidates were written by the authors of the skills, with an AI coding
  agent writing the generators. The data are synthetic.
- One model, one CLI version, three runs for every trap.
- The six pairs of the top-up were designed after the scores of the first
  pilot were known.
- The agents' reasoning is not in the logs. What a run noticed, and when, was
  read from its commands, their output and its final message.
- Six runs of the first pilot and twelve of the top-up wrote their own
  scripts to a temporary folder that all runs share, often under the same
  file name. Each wrote its script before running it, so no run used another
  run's file. A folder of its own for every run is needed before any run that
  compares the two arms.

## What would make the next measurement informative

The list written after the first run asked for tasks that the arm without
skills fails, for answers that need the helper's calculation, for a clean
twin for every trap and for a set kept apart from any tuning of skill texts.
The second attempt did all four and found no task of the first kind. What is
left to try is a different kind of question, and the choice is open:

- **Measure something other than the final answer.** Both arms may reach the
  same number while one gets there in fewer steps, at lower cost, or with a
  report that names the caveat a reviewer would ask for. The records already
  hold turns, cost and the commands of every run.
- **Ask for what the model cannot work out from the files.** Some skills ship
  reference data, such as the input format of a named model version. A task
  on that ground has a true answer, but the prompt and the data do not settle
  it, so the rule that protected this attempt would have to change.
- **Use a task that is long, not tricky.** A whole analysis with many
  decisions gives more places to go wrong than one planted property does. It
  is also much harder to score with a script.
