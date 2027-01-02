# Skill-effect task set

A small test of one question: does installing the skills of this library
change what an agent answers? The results are in
[docs/skill-effect.md](../docs/skill-effect.md): one measurement on task set
1, and two pilots for a task set 2 that stayed empty.

## What is here

| Path | What it is |
| --- | --- |
| `tasks/<id>.json` | One task: the prompt, the data generator and its seed, the answer fields, the scoring criteria, four fixture answers |
| `generate.py` | Builds a task's data files and the true values, from the task file alone |
| `score.py` | Scores an `answer.json` against the true values |
| `run.py` | Runs the agent on every task in two arms and writes one record per run |
| `shell_log.py` | Reads the agent's shell commands: skill files read, helpers run, paths outside the folder |
| `summarize.py` | Turns the records into `summary.md` |
| `results/<run-id>/` | The records, summary and manifest of a finished run |
| `generate2.py` | The data generators of task set 2, with the same interface as `generate.py` |
| `set2/tasks/` | The task files of set 2. Empty: no candidate pair was kept |
| `set2/dropped/` | The 32 candidate task files of set 2, unchanged, and why each pair was dropped |

Eight tasks. Six hide a trap, two are clean twins of a trap task.

| Task | Kind | Skill it was written for |
| --- | --- | --- |
| `clip-count-test` | trap | `pseudoreplication-audit` |
| `clip-count-clean` | clean twin | `pseudoreplication-audit` |
| `split-check` | trap | `data-leakage-audit` |
| `site-shortcut` | trap | `recorder-site-shortcut-probe` |
| `types-then-test` | trap | `circular-analysis-audit` |
| `many-features` | trap | `multiple-testing-control` |
| `rare-type-score` | trap | `linear-probe-evaluation` |
| `rare-type-clean` | clean twin | `linear-probe-evaluation` |

## Use it

Everything except `run.py` works offline with Python 3.11 or newer and no
packages.

```bash
# data files and true values of one task
python3 evals/generate.py --task evals/tasks/many-features.json \
  --out /tmp/many-features --truth /tmp/many-features.truth.json

# score an answer
python3 evals/score.py --task evals/tasks/many-features.json \
  --truth /tmp/many-features.truth.json --answer answer.json

# the hash of the task set: task files, generator, scorer, generated data
python3 evals/generate.py --hash
```

`run.py` starts the Claude Code CLI, so it needs the CLI, an account and
`git`. **Each run spends money or quota.** The first measurement, 96 runs,
cost 4.94 USD by the CLI's own figure and took 29 minutes.

```bash
# two runs: one task, both arms, one model, one repeat
python3 evals/run.py --out "$TMPDIR/skill-effect-try" \
  --tasks many-features --models claude-haiku-5-5 --repeats 1

# the full grid, with the limits of the first measurement
python3 evals/run.py --out "$TMPDIR/skill-effect-run" --timeout 600 \
  --skills-commit "$(git rev-parse origin/main)"

python3 evals/summarize.py --records "$TMPDIR/skill-effect-run/records.jsonl"
```

An interrupted run continues when the command is repeated. The runner refuses
to continue when anything the manifest records has changed: the task set, the
skills commit, the CLI or Python version, the options, or the rules the agent
runs under. So note the commit, and keep the CLI from updating itself during
a long run. Do not start the same `--out` twice at the same time.

To keep a finished run, copy `manifest.json`, `records.jsonl` and `summary.md`
into `results/<run-id>/`. `summarize.py` refuses records that were made with
another task set. To summarize those again, check out a repository commit where
`python3 evals/generate.py --hash` prints the records' `task_set_hash`, such as
the commit that added `results/<run-id>/`. This is not `skills_commit`, which
only says which skills the agent got. The pilots of set 2 need another
command, given under [Task set 2](#task-set-2).

`summary.md` warns about runs with a `skill-unknown` or `helper-unknown` mark:
a command touched the skills in a way `shell_log.py` does not understand. Look
at the log of such a run before you quote how often the skills were used.

The run folder must be outside the repository. It keeps the raw logs, which
hold local paths and stay out of version control. Records are scrubbed of
paths before they are written.

## How a run is isolated

- The agent works in a fresh temporary folder named `analysis`. The folder's
  path says nothing about the task or the arm, because the agent is told its
  working directory.
- The folder holds the task's data files. In the `with` arm it also holds all
  skills of one commit under `.claude/skills/`. Nothing else: no task file, no
  true values, no fixture.
- The CLI is started without the user's own settings, skills, memory or MCP
  servers, with a sandbox that blocks the network and writes outside the
  folder, a budget cap and a timeout. Both arms get the same prompt, the same
  limits and the same flags.
- Reads outside the folder are not blocked, so the runner looks for them in
  the log and records those it finds: paths given to the file tools and paths
  written in shell commands. A path that a program puts together while it runs
  is not seen.

## Task set 2

Set 2 was meant to be harder than set 1. Its rules add to the nine below:

1. **Pairs.** Every trap has a clean twin with the same prompt, byte for
   byte, and the same answer fields. Each pair is for one skill, and no skill
   has two pairs or a task in set 1.
2. **The helper route is tested.** A test builds the input of the skill's
   helper from the generated files, runs the helper, and checks that its
   result scores 1.0 on the trap and on the twin.
3. **Independent reading before any run.** A reader who has not seen the
   design gets the prompt, the data and the intended answer, and says whether
   that answer is the only one an expert could defend. A pair with a second
   reading is repaired once or dropped.
4. **A pilot decides what enters.** Every candidate trap runs three times
   without the skills on the larger model, every twin once. A pair is kept
   only if the mean score of its trap is at most 0.5.
5. **The logs are read before the selection.** A second reader gets every
   pilot log without scores or intended answers, and says whether the agent
   met something the prompt and the data do not settle. Such a pair is
   dropped, whatever it scored.
6. **One top-up round.** With fewer than four pairs kept, as many new
   candidates as were dropped, at most six, go through rules 3 to 5. With
   fewer than four kept after that, the work stops.

The work stopped at rule 6: all 15 piloted pairs scored 1.0 on their trap in
every run. `set2/tasks/` is empty, and `--task-set 2` has nothing to run
until a pair is added. The data of a dropped task can still be built:

```bash
python3 evals/generate2.py --task evals/set2/dropped/active-share.json \
    --out /tmp/active-share --truth /tmp/active-share-truth.json
```

`run.py` and `summarize.py` take `--task-set 1` (the default) or
`--task-set 2`. A record and a manifest carry `task_set`, and the two sets
have separate hashes (`generate.py --hash`, `generate2.py --hash`; the second
needs at least one task in `set2/tasks/`).
`tests/fixtures/evals/set2-data-hashes.json` pins the data, the intended
answer and the prompt of every set-2 task, kept or dropped.

The task files of the four pilots (`results/20270102-pilot2*`) are now in
`set2/dropped/`, unchanged. To summarize a pilot again, name that folder:

```bash
python3 evals/summarize.py --task-set 2 --tasks-dir evals/set2/dropped \
    --records evals/results/20270102-pilot2-traps/records.jsonl \
    --out /tmp/pilot2-traps.md
```

The result is the committed `summary.md`, and a test checks this for all
four. With `--tasks-dir` the script does not compare the task-set hash and
says so. The hash in the records is the one `generate2.py --hash` printed at
the commit that was piloted: `b506bbc` for the first pilot, `c896cc6` for the
top-up.

## Rules that protect the measurement

1. **The prompt never names a skill, a method or a problem.** A test checks
   every prompt against a list of banned words.
2. **Scoring is a script.** Every criterion is a closed check on a field of
   `answer.json`. No model judges an answer.
3. **True values come from the generated data**, computed with exact
   fractions, and every planted property is asserted by a test that does its
   own calculation.
4. **Refusing is not a winning strategy.** Each task carries four fixture
   answers: careful, naive, cautious and blank. Tests hold the cautious
   answer to at most two thirds on a trap task and to zero on a clean twin,
   and to at most 0.25 on average over the set.
5. **The task set is frozen by a hash** before the measurement. Every record
   carries it. A task whose scores disappoint is not changed.
6. **A ceiling look is declared in advance.** After a pilot, if the arm
   without skills is at 1.0 on five or six of the six trap tasks, the work
   stops until the owner decides.
7. **A missing answer is not a wrong answer.** It scores 0, is counted under
   its own class, and the summary gives means both ways.
8. **The unit of analysis is the task.** No significance test on eight tasks.
9. **Whether a skill was loaded is reported apart from the score.** A
   difference of zero means little if the skill was never opened.
