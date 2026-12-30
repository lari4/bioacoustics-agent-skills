# Do the skills change an agent's result?

This page records the first attempt to measure it: run `20261230-run1`, on
30 December 2026. The method and the commands are in
[evals/README.md](../evals/README.md). The records are in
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

## What would make the next measurement informative

- Tasks that the arm without skills fails. The pilot rule above is the test:
  a task belongs in the set only if it leaves room.
- Tasks where the answer needs a calculation that the skill's helper does,
  not only the awareness that a problem exists.
- A clean twin for every trap task.
- A second task set that is hashed and set aside before any skill text is
  tuned against the first.
