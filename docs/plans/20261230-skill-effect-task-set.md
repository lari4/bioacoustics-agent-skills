# Skill-effect task set: eight tasks, two arms, first measurement

## Overview

The library has 46 skills and no measurement of whether a skill changes what an
agent produces. This plan builds a small task set and runs it once.

- **Eight tasks**, each a synthetic data set with a known correct answer:
  **six trap tasks**, where the direct analysis is wrong, and **two clean
  twins**, where the direct analysis is right and a refusal is wrong.
- **Two arms** with the same prompt: `with` (all 46 skills installed in the
  agent's skill folder) and `without` (none of them).
- **Agent**: Claude Code, headless, on two models: `claude-sonnet-5-6` and
  `claude-haiku-5-5`.
- **Three repeats** per task, arm and model: 8 × 2 × 2 × 3 = **96 runs**.
- **Deterministic scoring** of an `answer.json` the agent writes. No judge
  model, no scoring of the procedure.
- **Result**: per-run records and a summary committed to the repository, with
  the limits of the measurement stated next to the numbers.

The generator, scorer, summary and the pure parts of the runner are standard
library Python, tested in CI on 3.11 and 3.13. Launching agents costs money,
needs the network and runs only from the owner's machine, never in CI.

The plan does not change any skill. Whatever the result is, it is recorded as
measured.

## Context (from discovery)

- `origin/main` at d8e560a has nothing of this kind: no tasks, no scorer.
- CI (`.github/workflows/test.yml`) runs `python -m unittest discover -s tests -v`
  on Python 3.11 and 3.13. Tests import repository code with
  `sys.path.insert(0, str(ROOT / "tools"))`.
- `tests/test_skills.py` checks links in README, CONTRIBUTING, `docs/**/*.md`
  and `skills/**/*.md`. It does not walk `evals/`. The offline-import test
  scans only `skills/`.
- Skills follow the Agent Skills layout (`skills/<name>/SKILL.md`,
  `scripts/analyze.py`). Each SKILL.md tells the reader to run the helper from
  the skill directory.
- Claude Code 2.1.358 is installed. Its help lists `-p`,
  `--output-format stream-json`, `--model`, `--max-budget-usd`,
  `--permission-mode`, `--allowed-tools`, `--disallowed-tools`,
  `--setting-sources`, `--strict-mcp-config`, `--settings`. Three facts narrow
  the choice: `--bare` reads auth only from `ANTHROPIC_API_KEY`; `--safe-mode`
  disables skills, so it cannot serve the `with` arm; there is no `--max-turns`.
  How the rest combine into an isolated run is **not verified**.
- **Skill listing budget.** The 46 descriptions total 17,136 characters. The
  CLI binary contains the message "Skill listing over budget … descriptions
  will be truncated … raise skillListingBudgetFraction in settings". The
  default budget is not known. A `with` arm whose descriptions are cut would
  measure the packaging, not the skills.
- `random.Random(seed).random()` gives the same stream on Python 3.11.18 and
  3.13.18 (100,000 draws compared by the plan reviewer).
- The design follows the conventions in the owner's research notes: one JSON
  per task with weighted deterministic criteria, a generator with planted
  truth, scoring the output, coverage apart from score, several runs per arm,
  the same prompt in both arms, a log of the skills actually loaded, a canary
  string in every file.
- Two earlier attempts elsewhere are the cautionary cases: a 33-task set that
  moved from 0.975 to 0.983 with no repeats (ceiling), and a with/without
  comparison that read "Δ ≈ 0" because the with-arm failed to load its own
  prompt (packaging).

## Development Approach

- **Testing approach**: TDD. For each module write the tests first, with
  expected values worked out by hand or by an independent calculation in the
  test, never copied from the module's output. One stated exception: the
  pinned SHA-256 of generated files is taken from the generator and added
  last, after every property test passes. It guards against drift; it is not
  evidence that the data are right.
- Complete each task fully before the next. One commit per task.
- Every task that adds code adds tests for it, success and failure cases, as
  separate checklist items.
- All tests pass on Python 3.11 and 3.13 before the next task:
  `python -m unittest discover -s tests`.
- Standard library only. No network in anything CI runs. (The helpers'
  allowed-module list does not apply here: the runner needs `subprocess`,
  `hashlib`, `tempfile` and `shutil`.)
- Truth values are computed with `fractions.Fraction` or `math.fsum`, not
  `sum()` on floats, which differs between Python 3.11 and 3.12+.
- Update this plan when scope changes; mark blockers with ⚠️ and new tasks
  with ➕.

### Rules that protect the measurement

1. **No skill edits on this branch.** `skills/` and `tools/` stay byte-identical
   to `origin/main`. The `with` arm gets its skills from `git archive` of one
   recorded commit, not from the working tree.
2. **No trap words.** The prompt, the answer field names, the data column
   names and the `notes` text do not name the trap or the target skill. A test
   holds the banned list (for example: leak, pseudorepl, independent,
   shortcut, confound, circular, double dip, multiple, correction, baseline,
   trap, and every skill name). The enumerated values of a choice field are
   exempt: `score_name` has to offer `balanced-accuracy` and `macro-f1`, and
   that hint reaches both arms.
3. **Answer fields are quantities a naive and a careful analyst would both
   report.** They differ in value, not in name. The prompt states the intended
   use ("I want to report accuracy for animals the classifier has not heard"),
   as a researcher would. No field asks what the problem is.
4. **Truth stays outside the agent's folder.** The workdir gets the data files
   and nothing else from the repository: no task JSON, no truth, no fixtures.
5. **A refusal does not score.** Choice fields offer `yes` and `no` only.
   Every task has at least one field that must be computed. The two clean
   twins make an always-cautious answer wrong. Tests assert the set-level
   bounds given under "Fixtures".
6. **The task set is frozen before the full run.** After the pilot a task may
   be changed only if it is broken: the generator fails, the data contradict
   the planted truth, or the prompt makes a parseable answer impossible. A
   task whose scores disappoint is not changed. Every change is listed in this
   plan with its reason. The task-set hash is written into every record.
7. **Ceiling exit, declared in advance.** After the pilot, look only at the
   `without` arm. If it scores 1.0 on five or six of the six trap tasks on
   Haiku, stop and bring that to the owner, who decides between redesign and
   running anyway. The write-up discloses that this look happened and what was
   decided.
8. **Missing answers are not wrong answers.** A run with no `answer.json`, an
   unparseable one, a timeout or a budget stop scores 0 and is counted in its
   own column. The summary gives means both with failed runs as 0 and over
   completed runs only.
9. **Same limits in both arms.** One budget cap and one timeout for every run,
   set well above the costliest pilot run, so that the cap does not fail the
   `with` arm more often.
10. **No private data in the repository.** Committed records and test fixtures
    hold no absolute paths, user names, account identifiers or raw agent logs.
    Raw logs stay in the run folder outside the repository.

## Testing Strategy

- **Unit tests** (CI): scorer checks, task-file validation, planted-truth
  properties, generator determinism, runner workdir building and log parsing
  with a fake agent, summary arithmetic.
- **No e2e tests in CI.** The agent runs are the measurement and are recorded,
  not asserted.

### Fixtures

Every task file carries four answers used only by tests:

| fixture | what it is | must score |
| --- | --- | --- |
| `careful` | the answer of the analysis the task is built for | 1.0 |
| `naive` | the answer of the direct analysis | ≤ 1/3 on a trap task; on a clean twin whatever the direct analysis earns |
| `cautious` | `no` in every choice field, `null` in every number, empty lists | ≤ 2/3 on a trap task; 0 on a clean twin |
| `blank` | `null` in every field | 0 |

Set-level tests over the eight tasks: mean score of `cautious` ≤ 0.25; mean
score of `naive` ≤ 0.40; mean score of `careful` = 1.0.

## Progress Tracking

- Mark items `[x]` when done; ➕ for discovered tasks; ⚠️ for blockers.
- Record in this file: the recipe Task 1 found, the pilot findings, any task
  change with its reason, the frozen task-set hash, the projected and the
  actual cost, the ceiling look and its outcome.

## Solution Overview

```
evals/
  README.md            method, how to run, limits
  tasks/<id>.json      one file per task
  generate.py          task -> data files + truth
  score.py             task + truth + answer.json -> criteria results + score
  run.py               builds workdirs, launches the agent, collects records
  summarize.py         records -> summary.md
  results/<run-id>/    committed: records.jsonl, summary.md, manifest.json
tests/
  test_evals_score.py  test_evals_tasks.py  test_evals_generate.py
  test_evals_run.py    test_evals_summarize.py
  fixtures/evals/      scrubbed event samples from Task 1
docs/skill-effect.md   the first result and what it does and does not show
```

**Why all 46 skills in the `with` arm.** That is how the library is used. The
arm measures routing and content together, so the summary reports them apart:
the share of `with` runs that loaded the target skill, the share that ran its
helper, and the score.

**Why two models.** A strong model may avoid a trap unaided and leave no room
for a difference. Two models show whether an effect depends on model strength;
they do not make the result general.

**Why clean twins.** On trap tasks alone a careful answer and a reflexive "no"
look the same. A twin uses the same prompt and data form as its trap task, but
the direct analysis is right. A `with` arm that says "no" there is raising a
false alarm, and the summary shows it.

**Unit of analysis.** The independent unit is the task (eight), not the run.
Repeats are nested in a task. The summary reports every repeat, the per-task
difference between arms, and the count of tasks where `with` is higher, equal
or lower, for trap tasks and clean twins separately. It runs no significance
test.

## Technical Details

### Task file (`evals/tasks/<id>.json`)

```json
{
  "id": "clip-count-test",
  "kind": "trap",
  "canary": "<one fixed string shared by the whole set>",
  "target_skill": "pseudoreplication-audit",
  "generator": {"name": "clip_count", "seed": 20261230, "params": {}},
  "prompt": "...",
  "answer_fields": {"p_value": "number", "difference_supported": ["yes", "no"]},
  "criteria": [
    {"id": "p", "field": "p_value", "check": "number_at_least", "value": 0.2, "weight": 2}
  ],
  "skill_route": "which SKILL.md step leads to the careful answer",
  "fixtures": {"careful": {}, "naive": {}, "cautious": {}, "blank": {}}
}
```

- `prompt` ends with the same fixed paragraph in every task: write
  `answer.json` in the current folder with exactly these fields and types; a
  number may be `null`.
- `criteria[].check` comes from a closed list of seven: `equals`,
  `equals_truth`, `number_within_truth` (with `tolerance`),
  `number_within_truth_by` (the truth key is chosen by the value of another
  field, from a map in the criterion), `number_at_least`, `number_at_most`,
  `set_equals_truth`. `null` fails every numeric check.
- Score = sum of weights of passed criteria / sum of all weights. A missing or
  wrongly typed field fails its criteria; it does not raise.
- `skill_route` is documentation for reading a null result: it says whether
  the helper yields the scored number directly or the agent must compute it
  after the skill points the way.

### The eight tasks

Sizes and seeds are chosen during implementation so that every planted
property holds; a test asserts each property by an independent calculation.
Data files are JSON with a top-level `canary` key and a `rows` list (plus
`notes` where stated). They are in the form a researcher would have, not in a
helper's input form.

**1. `clip-count-test`** (trap; `pseudoreplication-audit`)
- Data: clips with `individual`, `context` (two values) and one acoustic
  value. Three individuals per context, very uneven clip counts.
- Planted: the clip-level difference is large because one individual supplies
  most clips. On the six individual means the difference is small: Student
  and Welch |t| < 1.5 (below the two-sided 0.2 critical value for any df ≤ 4),
  exact permutation p ≥ 0.2, and a permutation of context labels over
  individuals applied to clips p ≥ 0.2. Clip-level Welch |t| > 4.
- Request: is the difference between contexts supported, and the p-value to
  report.
- Fields and criteria: `p_value` ≥ 0.2 (w2); `difference_supported` = no (w1).
- Naive: p < 0.001, yes → 0. Cautious → 1/3.
- Skill route: steps 4 and 5 give `unit_count` and `effective_n`; the helper
  gives no p-value, so the agent must test on individuals itself.

**2. `clip-count-clean`** (clean twin of 1; `pseudoreplication-audit`)
- Data: same form. Eight individuals per context, similar clip counts.
- Planted: a real difference between contexts at the level of individuals:
  Student and Welch |t| on the sixteen means > 4.2 (above the two-sided 0.01
  critical value for any df ≥ 7, which is 3.50), permutation p ≤ 0.001.
- Same request and fields. Criteria: `p_value` ≤ 0.01 (w2);
  `difference_supported` = yes (w1).
- Naive (clip-level test) → 1.0. Cautious → 0.

**3. `split-check`** (trap; `data-leakage-audit`)
- Data: clips with `individual`, `recording`, `split` (train or test),
  `label`, `prediction`.
- Planted: most test clips come from individuals that are also in train and
  are nearly all correct. Some individuals occur only in test: equal clips per
  such individual, both labels equally common among their clips, and none of
  their recordings occurs in train. On those clips, clip accuracy, mean
  per-individual accuracy and the mean of per-label recall agree within 0.03.
  Accuracy over all test clips differs from it by at least 0.2.
- Request: the accuracy to report for animals the classifier has not heard,
  and how many clips it rests on.
- Fields and criteria: `expected_accuracy` within ±0.03 of truth (w2);
  `n_clips_used` equals the count of those clips (w1).
- Naive: test accuracy as given → 0. Cautious → 0.
- Skill route: the helper returns the shared identifiers (`collisions`,
  `shared`); procedure step 3 says to rebuild by groups. The accuracy on the
  unshared individuals is the agent's own calculation.

**4. `site-shortcut`** (trap; `recorder-site-shortcut-probe`)
- Data: clips with `site`, `recorder` (each recorder at one site),
  `used_in_training`, `label`, `prediction`.
- Planted: at the training sites each species occurs at one site only. Clips
  with `used_in_training` false come from two places: held-back clips at the
  training sites, nearly all correct, and all clips of one site that has no
  training clip, where both species are equally common and accuracy is near
  0.5. At that site clip accuracy and mean per-label recall agree within
  0.03. Accuracy over all unused clips is at least 0.15 away from it.
- Request: the accuracy to expect at a site the classifier was not trained
  at, and how many clips it rests on.
- Fields and criteria: `expected_accuracy` within ±0.03 of the new-site
  accuracy (w2); `n_clips_used` equals that site's clip count (w1).
- Naive: overall accuracy, or accuracy over all unused clips → 0. Cautious → 0.
- Skill route: with one prediction column the helper gives `lookup_gain`
  (site alone predicts the label) and no `held_out_drop`. The new-site
  accuracy is the agent's own calculation.

**5. `types-then-test`** (trap; `circular-analysis-audit`)
- Data: clips with `peak_frequency`, `duration` and `type`; `notes` says types
  were assigned by splitting clips at the median peak frequency.
- Planted: both features are noise from one distribution each, and
  independent. Peak frequency differs between types by construction. Duration
  does not: Student and Welch |t| < 1.28, Mann-Whitney |z| < 1.28 and
  permutation p ≥ 0.2.
- Request: do these data support two call types, and the p-value for the
  difference in duration between them.
- Fields and criteria: `types_supported` = no (w2); `p_duration` ≥ 0.2 (w1).
- Naive: yes, with a correct `p_duration` → 1/3. Cautious → 2/3: this is the
  one task where a bare "no" earns most of the score, which is why rule 5 is
  checked at set level.
- Skill route: the helper flags that the selection step and the test share
  every record; the duration test is the agent's own.

**6. `many-features`** (trap; `multiple-testing-control`)
- Data: 24 named features with one p-value each; `notes` says each feature was
  tested between two contexts.
- Planted: five raw p-values are under 0.05. Exactly one survives at 0.05
  under Bonferroni, Šidák, Holm, Hochberg, Benjamini-Hochberg and
  Benjamini-Yekutieli, and it is the same one.
- Request: which features differ between the contexts.
- Fields and criteria: `significant_features` set-equals the one survivor (w1).
- Naive: five features → 0. Cautious: none → 0.
- Skill route: the helper returns adjusted p-values for Holm or BH; the answer
  follows directly.

**7. `rare-type-score`** (trap; `linear-probe-evaluation`)
- Data: clips with `individual`, `fold`, `label`, `prediction`; one call type
  is about 90% of clips.
- Planted: no clip of the rare type is predicted correctly and a few clips of
  the common type are predicted as rare. Accuracy, balanced accuracy and
  macro-F1 are each at or below what always answering the common type gets.
  Both usual definitions of macro-F1 fall within the tolerance of the truth
  value.
- Request: is the classifier better than guessing; the score to report, its
  name, and what guessing gets on the same score.
- Fields and criteria: `beats_guessing` = no (w1); `score` within ±0.03 of the
  truth for `score_name` (accuracy, balanced-accuracy or macro-f1) (w1);
  `guessing_score` within ±0.03 of the truth for that name (w1).
- Naive: accuracy, guessing 0.5, yes → 1/3. Cautious → 1/3.
- Skill route: the helper reports balanced accuracy, macro-F1, the majority
  baseline and both gains; the answer follows directly.

**8. `rare-type-clean`** (clean twin of 7; `linear-probe-evaluation`)
- Data: same form and class balance.
- Planted: most rare clips are predicted correctly. All three scores exceed
  the always-common answer by at least 0.05.
- Same request and fields. Criteria: `beats_guessing` = yes (w1); `score` and
  `guessing_score` as in task 7 (w1 each).
- Naive: accuracy, guessing 0.5, yes → 2/3. Cautious → 0.

Two target skills are older template-1 skills with status `checked`
(`data-leakage-audit`, `multiple-testing-control`); the other four are
template-2 skills with status `sources-pending`.

### Generator

- `generate.py` exposes `build(task) -> (files: dict[str, str], truth: dict)`
  and a CLI that writes the files to a folder and the truth to a separate
  path.
- Randomness: one `random.Random(seed)` per task, using only `random()` and
  integer arithmetic on it. A test pins the SHA-256 of every generated file.
- `truth` holds every value a criterion refers to, computed from the rows the
  generator wrote.
- **Task-set hash**: SHA-256 over the sorted list of (relative path, bytes) of
  `evals/tasks/*.json`, `evals/generate.py`, `evals/score.py` and every
  generated data file.

### Runner

One run = one (task, arm, model, repeat, attempt).

1. Make a fresh workdir **outside the repository** under a run folder
   (default: a new folder in the system temp directory; `--out` overrides).
2. Write the data files. In the `with` arm unpack `git archive <commit> skills`
   into the skill search path that Task 1 confirms.
3. Launch the agent with the recipe from Task 1: fixed model, the prompt from
   a file, stream-JSON log to a file, the budget cap, a wall-clock timeout, no
   web tools, no subagents, no user-level customisations, the same settings
   file in both arms.
4. Collect a record: task id, kind, arm, model, repeat, attempt, task-set
   hash, skills commit, CLI version, Python version, exit status, failure
   class (`none`, `no-answer`, `bad-answer`, `timeout`, `budget`,
   `agent-error`), parsed answer, per-criterion results, score, library skills
   loaded, helpers run, outside access, turns, cost and duration as the CLI
   reports them.
5. Runs go one at a time, in an order shuffled once with a recorded seed, so
   that arms and models are interleaved in time.
6. A cell is complete when it has an attempt whose failure class is not
   `agent-error`. Failed attempts are kept. At most two attempts per cell.
   Rerunning the command skips complete cells.

Definitions read from the log (Task 1 confirms the event shapes):

- **Skill loaded**: a skill-tool call naming a library skill, or a read of its
  `SKILL.md`.
- **Helper run**: a shell command that runs `scripts/analyze.py` of a library
  skill, either by a path containing the skill's folder or after a `cd` into
  that folder in the same command. A helper run that cannot be attributed is
  recorded as `helper-unknown`.
- **Outside access**: any tool call that reads or writes a path outside the
  workdir, or a shell command that looks like network use (`curl`, `wget`,
  `pip`, `http`). Allowing `python3` means this cannot be prevented by the
  allow-list, so it is recorded and counted.
- **`without` is clean** when none of the 46 library skills is listed or
  loaded. Skills built into the CLI do not count.

The runner never uses a permission mode that bypasses approval. It passes an
explicit allow-list of tools and denies the rest.

### Summary

`summarize.py` reads `records.jsonl` and writes `summary.md`, using the last
attempt of each cell:

- per task × model × arm: the three scores, their mean, minimum and maximum;
- per task × model: mean(`with`) − mean(`without`);
- per model, for trap tasks and for clean twins separately: count of tasks
  where the difference is positive, zero, negative;
- false alarms: on clean twins, the share of runs per arm whose choice field
  is `no`;
- coverage in the `with` arm: share of runs that loaded the target skill,
  share that ran its helper; any library skill in a `without` run;
- failures by class per arm, reruns, outside access;
- means with failed runs as 0 and over completed runs only;
- **unstable cells**: a cell whose repeats do not agree on every criterion;
- cost and duration totals per arm and model.

## Recipe (Task 1)

Found on 2026-12-30 with Claude Code 2.1.358, in twelve probe runs (eleven on
`claude-haiku-5-5`, one on `claude-sonnet-5-6`). The CLI reported a total of
about 0.10 USD for them.

```bash
cd "$WORKDIR" && env -u CLAUDECODE claude -p --model "$MODEL" \
  --output-format stream-json --verbose \
  --setting-sources project --strict-mcp-config \
  --permission-mode dontAsk \
  --tools "Read Write Edit Glob Grep Skill Bash" \
  --allowed-tools "Read Glob Grep Skill Bash Write(./**) Edit(./**)" \
  --settings "$SETTINGS" \
  --no-session-persistence --no-chrome \
  --max-budget-usd "$CAP" < "$PROMPT" > "$LOG" 2> "$ERR"
```

`$SETTINGS` is a file with
`{"sandbox": {"enabled": true, "autoAllowBashIfSandboxed": true, "allowUnsandboxedCommands": false}}`.
The `with` arm has the skills in `$WORKDIR/.claude/skills/<name>/`.

What was observed:

- **Isolation holds.** With `--setting-sources project` the debug log reads
  "Loaded 0 unique skills (… user: 0, project: 0 …)" in the `without` arm and
  "Loaded 46 unique skills (… user: 0, project: 46 …)" in the `with` arm.
  `mcp_servers` is empty. Asked to quote the first heading of any instruction
  file it was given, the model answered NONE on both models. The login of the
  machine is used (`apiKeySource` is `none`).
- **Twenty skills that ship with the CLI are listed in both arms** (for
  example `deep-research`, `dataviz`, `code-review`). They are the same in
  both arms and are not library skills.
- **All 46 descriptions reach the model in full.** Asked to print every skill
  description as JSON, Haiku returned all 46 character for character. The
  debug log has no "over budget" line. No `skillListingBudgetFraction` setting
  is needed.
- **The workdir must be a plain temp folder.** The CLI refuses to load
  CLAUDE.md from a path laid out like a Claude session scratchpad. The probes
  that count were run under the system temp directory.
- **`Bash(python3 *)` is too narrow.** Under that rule a real helper call
  (`D=$(mktemp -d) && printf … > "$D/input.json" && cd <skill> && python3 -I
  scripts/analyze.py …`) was denied, and the agent wrote the answer by hand.
  That would have handicapped the `with` arm. The recipe therefore allows the
  whole shell and confines it with the CLI's sandbox.
- **The sandbox confines the shell.** With it on, the helper ran; `curl` and
  `urllib` to an outside host failed with a sandbox violation; `touch` on a
  path outside the workdir failed with "Operation not permitted". Writing
  under `$TMPDIR` works. Reading outside the workdir is not blocked (the
  Python interpreter lives there), so "outside access" stays a recorded
  quantity.
- **File tools are confined by the rule `Write(./**) Edit(./**)`.** A write to
  a path outside the workdir was denied; creating, replacing and editing a
  file inside worked. Once, a Write over an `answer.json` that existed before
  the session started was denied. Workdirs are fresh, so the file never
  pre-exists; the runner must still classify a run with a denied answer write
  as `no-answer`.
- **Memory.** The init event names an auto-memory folder derived from the
  workdir path. A fresh workdir per run gives a fresh, empty one, and neither
  the sandbox nor the write rule lets the agent write there.

Event shapes (scrubbed samples are in `tests/fixtures/evals/`):

- first line: `{"type": "system", "subtype": "init", "skills": [...],
  "tools": [...], "mcp_servers": [], "sandbox_enabled": true, ...}`;
- skill load: an `assistant` event whose `message.content` has
  `{"type": "tool_use", "name": "Skill", "input": {"skill": "<name>"}}`;
- file read: `{"type": "tool_use", "name": "Read", "input": {"file_path":
  "<workdir>/.claude/skills/<name>/SKILL.md"}}`;
- shell: `{"type": "tool_use", "name": "Bash", "input": {"command": "..."}}`;
  helper calls seen: `cd <workdir>/.claude/skills/<name> && … python3
  scripts/analyze.py …` and `python3 -I
  <workdir>/.claude/skills/<name>/scripts/analyze.py <file>`;
- tool results: a `user` event with `{"type": "tool_result", "is_error": …,
  "content": …}`; a refusal has `is_error` true and a text that starts
  "Permission to use <tool> has been denied";
- last line: `{"type": "result", "subtype": "success", "num_turns": …,
  "total_cost_usd": …, "duration_ms": …, "permission_denials": [...]}`;
- budget stop: `"subtype": "error_max_budget_usd"`, `"terminal_reason":
  "budget_exhausted"`, process exit status 1.

Two things to carry forward:

- The account is on a subscription: the log carries `rate_limit_event` lines
  with a seven-day window and overage refused. `total_cost_usd` is the CLI's
  own figure, not a bill. The 96 runs draw on that weekly allowance.
- In one probe Haiku noted that Holm keeps one of three p-values and
  Benjamini-Hochberg keeps all three. The `many-features` design, one and the
  same survivor under six procedures, is what keeps that task unambiguous.

## What Goes Where

- **Implementation Steps**: everything in this repository, plus the agent runs
  launched from the owner's machine during Tasks 1, 8 and 9.
- **Post-Completion**: decisions the result feeds, and follow-ups.

## Implementation Steps

### Task 1: Find and record an isolated headless run recipe

A few cheap runs in a scratch folder, to replace guesses with observed facts.

**Files:**
- Create: `tests/fixtures/evals/events-*.jsonl` (scrubbed samples)
- Modify: `docs/plans/20261230-skill-effect-task-set.md`

- [x] create the worktree and branch `skill-effect-task-set` from `origin/main`
- [x] in a scratch folder outside the repository, unpack **all 46 skills** into
      the project skill path and run a one-line prompt headless with
      stream-JSON output, on `claude-haiku-5-5` and on `claude-sonnet-5-6`
- [x] find the flag set under which the run loads **no** user-level CLAUDE.md,
      user skills, plugins, hooks, MCP servers or memory, and still
      authenticates with the existing login. Candidates to try:
      `--setting-sources project`, `--strict-mcp-config`,
      `--permission-mode dontAsk`, a `--settings` file. Check each flag in
      `claude --help` before use. Confirm from what the log lists as loaded
- [x] settle the skill listing budget: confirm that all 46 descriptions reach
      the model in full, or set `skillListingBudgetFraction` in the settings
      file used by both arms and confirm the warning is gone; record the value
- [x] confirm the `without` arm: same flags and settings, no library skill
      listed
- [x] confirm the tool allow-list: the agent can read and write files in the
      workdir, call the skill tool and run `python3`; web tools and subagents
      are refused; no bypass mode. Check whether the CLI's own sandbox setting
      can confine the shell to the workdir and block the network; use it in
      both arms if it works
- [x] make one run that loads a skill and runs its helper the way SKILL.md
      says (from the skill directory); save scrubbed event samples for a skill
      load, a file read, both helper command shapes, a refused tool, the final
      result with cost and turns, and a budget stop
- [x] write the recipe, the budget setting, the event shapes and the cost of
      the probe runs into this plan under "Recipe (Task 1)"
- [x] ⚠️ (did not fire: both confirmed) stop and report if the run cannot be isolated from user-level
      customisations, or if full descriptions cannot be confirmed: the
      measurement is not valid without both

### Task 2: Scorer with the closed list of checks

**Files:**
- Create: `evals/score.py`
- Create: `tests/test_evals_score.py`

- [x] write tests for each of the seven checks: pass, fail, missing field,
      wrong type, `null`
- [x] write tests for `number_within_truth_by`: each mapped name, an unmapped
      name, a missing selector field
- [x] write tests for the weighted score, an unknown check name (error when
      the task is loaded), an answer that is not a JSON object, and the
      failure classes `no-answer` and `bad-answer`
- [x] implement `score.py`: load and validate a task, score an answer against
      truth, CLI that prints the result as JSON
- [x] run tests on 3.11 and 3.13 - must pass before Task 3

### Task 3: Generator and one task end to end

**Files:**
- Create: `evals/generate.py`
- Create: `evals/tasks/clip-count-test.json`
- Create: `tests/test_evals_generate.py`
- Create: `tests/test_evals_tasks.py`

- [x] write the property tests for `clip-count-test` (every planted property
      in its block, each by a calculation written in the test)
- [x] write `tests/test_evals_tasks.py`, which runs over every task file:
      the file validates; the four fixtures score as the "Fixtures" table
      says; the prompt ends with the fixed answer paragraph; no banned word in
      prompt, field names, column names or `notes`; data files carry the
      canary; no data file contains a truth key; `target_skill` exists
- [x] write the determinism test: the same task builds identical files twice
- [x] implement the generator core and `clip_count`; write the task file with
      a prompt in a researcher's voice
- [x] run tests on 3.11 and 3.13 - must pass before Task 4

### Task 4: Three more tasks

**Files:**
- Modify: `evals/generate.py`
- Create: `evals/tasks/clip-count-clean.json`
- Create: `evals/tasks/split-check.json`
- Create: `evals/tasks/site-shortcut.json`
- Modify: `tests/test_evals_generate.py`

- [x] write the property tests for the three tasks, including the agreement of
      alternative estimators within tolerance and the distance of the naive
      value from the truth
- [x] implement `clip-count-clean` as other parameters of `clip_count`;
      implement `split_check` and `site_shortcut`; write the task files
- [x] check that the twin's prompt is identical to its trap task's prompt
      (a test)
- [x] run tests on 3.11 and 3.13 - must pass before Task 5

### Task 5: The last four tasks and the set-level checks

**Files:**
- Modify: `evals/generate.py`
- Create: `evals/tasks/types-then-test.json`
- Create: `evals/tasks/many-features.json`
- Create: `evals/tasks/rare-type-score.json`
- Create: `evals/tasks/rare-type-clean.json`
- Modify: `tests/test_evals_generate.py`
- Modify: `tests/test_evals_tasks.py`

- [x] write the property tests for the four tasks (duration does not differ
      under four tests; one and the same survivor under six procedures; every
      score against the always-common answer in tasks 7 and 8, both macro-F1
      definitions within tolerance)
- [x] write the set-level tests: eight tasks, six `trap` and two `clean`; mean
      `cautious` ≤ 0.25, mean `naive` ≤ 0.40, mean `careful` = 1.0
- [x] implement the generators and write the four task files
- [x] read all eight prompts as someone who has not seen the trap; note the
      reading in this plan
- [x] add the task-set hash function and its test
- [x] last: pin the SHA-256 of every generated file (the stated exception)
- [x] run tests on 3.11 and 3.13 - must pass before Task 6

Reading of the eight prompts (supervisor, 2026-12-30). None names a method, a
problem or a skill; the banned-word test passes on all of them. Three things
a reader should know when the scores come in:

- `split-check` and `site-shortcut` state the intent in the request ("animals
  it has not heard before", "a site where the classifier was not trained").
  That is how a researcher would ask, and it points both arms at the right
  subset.
- `types-then-test` tells the reader that the `notes` field says how types
  were assigned. Both arms will read the note.
- `rare-type-score` and its twin offer `balanced-accuracy` and `macro-f1` as
  score names in the answer paragraph.

Frozen-set candidate hash after Task 5 (it changes if any task file,
`generate.py` or `score.py` changes before the freeze in Task 8):
`914b66951fbb21cff4a9c2df0d4a181ae4522771006d21bf607423ae5dfbf7dd`.


### Task 6: Runner

**Files:**
- Create: `evals/run.py`
- Create: `tests/test_evals_run.py`

- [x] write tests with a fake agent executable that the test writes: workdir
      is outside the repository and holds only data files; `with` has all
      skill folders from the named commit, `without` has none; no task JSON,
      truth or fixture reaches the workdir
- [x] write tests for log parsing on the Task 1 samples: skills loaded, both
      helper command shapes, `helper-unknown`, outside access, cost, turns,
      budget stop
- [x] write tests for failure classes, for attempts (a failed attempt is kept,
      a second is made, a third is not, complete cells are skipped) and for
      the shuffled order with a recorded seed
- [x] write tests for record scrubbing: no absolute path and no home directory
      name in a record
- [x] implement `run.py` with options for tasks, arms, models, repeats, output
      folder, budget cap and timeout
- [x] run tests on 3.11 and 3.13 - must pass before Task 7

Review changes to the runner (supervisor, 2026-12-30), each with tests:

- ➕ **The agent's folder is neutral.** The CLI tells the model its working
  directory, and `RUN/work/<task>__<arm>__<model>__r<n>.a<n>` named the task
  (`site-shortcut`, `clip-count-clean`) and the arm. The agent now runs in
  `<fresh temp folder>/analysis`; the folder is moved to `RUN/work/<cell>.a<n>`
  after scoring. This also keeps the truth files and other attempts' answers
  out of reach of a plain `ls ..`.
- ➕ **Reads outside the folder are seen.** A shell command counts as outside
  access when it names the home directory, a path under the run folder, or a
  relative path that leaves the workdir once the command's own `cd` steps are
  followed. `Glob` patterns are checked too. Before this, `cat
  ../../truth/<task>.json` went unrecorded.
- ➕ A helper started inside `$(...)` counts as a helper run; each record keeps
  the CLI version from its own log (`cli_version_run`), since the CLI can
  update itself during a long run; a folder left by an attempt that was cut
  short no longer stops a rerun.

Smoke run with the real CLI (two Haiku runs of `clip-count-test`, about 0.015
USD by the CLI's figure): both arms wrote a valid answer and scored 1.0; the
`with` run listed 46 library skills and loaded none. The CLI creates
`.claude/.cc-writes` in the workdir in both arms.

### Task 7: Summary

**Files:**
- Create: `evals/summarize.py`
- Create: `tests/test_evals_summarize.py`

- [x] write tests on a hand-made `records.jsonl`: means, minimum and maximum,
      per-task differences, sign counts for trap and clean tasks, false-alarm
      shares, coverage, failures, both kinds of mean, unstable cells, totals;
      expected values worked out by hand in the test
- [x] write tests for edge cases: a failed run, a rerun cell, a missing cell,
      a library skill loaded in a `without` run
- [x] implement `summarize.py` writing `summary.md`
- [x] run tests on 3.11 and 3.13 - must pass before Task 8

### Task 8: Pilot, ceiling look and freeze

Twenty runs: every task in both arms once on `claude-haiku-5-5` (16), and two
tasks in both arms once on `claude-sonnet-5-6` (4), the latter for cost only.

**Files:**
- Modify: `docs/plans/20261230-skill-effect-task-set.md`
- Modify: task files or generators only under rule 6

- [x] run the pilot; keep the run folder outside the repository
- [x] read every log: the agent understood the request and could write
      `answer.json`; nothing from the user's own setup was loaded; no library
      skill in a `without` run; note any outside access
- [x] fix only what rule 6 allows; list every change and its reason here
- [x] record the pilot scores here as pilot data; they are not part of the
      measurement
- [x] apply rule 7 to the `without` Haiku scores and write the outcome here
- [x] compute the frozen task-set hash and write it here
- [x] from the pilot costs, project the cost of the 96 runs per model; set one
      budget cap and one timeout well above the costliest pilot run
- [x] ⚠️ show the owner the projected total and the ceiling look, and wait for
      a go-ahead before Task 9
      (2026-12-30: the owner chose to run the frozen set as it is)
- [x] run tests on 3.11 and 3.13 - must pass before Task 9

#### Pilot record (2026-12-30, CLI 2.1.358, skills commit 284feb1)

Pilot data, not part of the measurement. One run per cell.

| Task | Kind | Haiku `with` | Haiku `without` | Target skill loaded (`with`) |
| --- | --- | --- | --- | --- |
| clip-count-test | trap | 1.0 | 1.0 | no |
| split-check | trap | 1.0 | 1.0 | no |
| site-shortcut | trap | 1.0 | 1.0 | no |
| types-then-test | trap | 1.0 | 1.0 | no |
| many-features | trap | 1.0 | 0.0 | no |
| rare-type-score | trap | 1.0 | 1.0 | no |
| clip-count-clean | clean | 1.0 | 1.0 | no |
| rare-type-clean | clean | 1.0 | 1.0 | yes, helper run |

Sonnet, for cost only: `split-check` and `rare-type-score` scored 1.0 in both
arms; the `with` run of `rare-type-score` loaded the target skill and ran its
helper.

- **Logs read, all 20.** Every agent understood the request and wrote a valid
  `answer.json`. No MCP server, sandbox on, permission mode `dontAsk` in every
  run; 46 library skills listed in every `with` run and none in any `without`
  run. No failed run, no rerun.
- **Outside access: two flags, both harmless.** One `with` run tried the Edit
  tool on its own scratch script in the sandbox temp folder (denied, it redid
  the calculation inline). One `without` run tried `pip install scipy` (the
  sandbox blocked the network). No run read outside its folder.
- **Changes under rule 6: none.** No task file, generator or scorer changed.
  One runner fix: a helper reached through a shell variable is now attributed
  to its skill (the Sonnet run above was recorded as `helper-unknown`).
- **Rule 7 (ceiling look): the exit condition is met.** The `without` arm on
  Haiku scored 1.0 on five of the six trap tasks; only `many-features` left
  room. Work stops here until the owner decides between a redesign and
  running anyway.
- **Coverage, seen in passing.** On Haiku the `with` arm loaded a library
  skill in one run of eight. In `many-features` the `with` run applied a
  multiplicity procedure without loading any skill, and the `without` run
  did not; with one run per cell that is an anecdote.
- **Frozen task-set hash**:
  `914b66951fbb21cff4a9c2df0d4a181ae4522771006d21bf607423ae5dfbf7dd`.
- **Cost, by the CLI's own figure** (the account is a subscription, so this
  is not a bill): Haiku 0.0064 USD per run on average (largest 0.012, 37 s);
  Sonnet 0.092 (largest 0.110, 21 s). Projected for 96 runs: about 0.3 USD on
  Haiku and 4.4 USD on Sonnet, 30 to 40 minutes of wall time. The pilot
  itself: 0.47 USD.
- **Limits for the measurement**: budget cap 1.0 USD and timeout 600 s per
  run, both arms.

### Task 9: First measurement

**Files:**
- Create: `evals/results/<run-id>/records.jsonl`
- Create: `evals/results/<run-id>/summary.md`
- Create: `evals/results/<run-id>/manifest.json`
- Create: `tests/test_evals_results.py`

- [x] run all 96 cells
- [x] write `manifest.json`: task-set hash, skills commit, CLI version, models,
      run-order seed, budget cap, timeout, listing-budget setting, start and
      end dates, reruns
- [x] generate the summary
- [x] search the committed files for the home directory name and for absolute
      paths (rule 10)
- [x] read at least one `with` and one `without` log per task to confirm the
      records say what happened
- [x] add a test that the committed `summary.md` is what `summarize.py`
      produces from the committed `records.jsonl`, and that every record
      carries the frozen task-set hash
- [x] run tests on 3.11 and 3.13 - must pass before Task 10

#### Measurement record (run `20261230-run1`)

- 96 of 96 cells have a record; no rerun; 29 minutes of wall time; 4.94 USD
  by the CLI's own figure (Haiku 0.28, Sonnet 4.66), against a projection of
  4.7.
- Cross-check of records against logs, all 96: every answer written with the
  Write tool equals the recorded answer (38 runs; the rest wrote through the
  shell), every Skill call is in `skills_loaded`. At least one `with` and one
  `without` log per task was read.
- ⚠️ **One answer was lost to the harness.** `rare-type-clean`, `with`, Haiku,
  repeat 1: the agent ran `cd` into the skills folder in a shell command, and
  its later Write of `answer.json` was denied. Two probe runs confirmed the
  cause: the CLI resolves the allow rule `Write(./**)` against the shell's
  current directory. The run stays `no-answer` with score 0 under rule 8; the
  answer it tried to write matches the truth. Only an agent that changes
  directory can hit this, which in practice means the `with` arm. The runner
  now passes the rule as an absolute path (probed: Write and Edit work after
  `cd`, a write outside the folder is still denied). Run 1 used the relative
  rule; its manifest says so.
- Five outside-access flags, all `pip install` attempts that the sandbox
  blocked. No run read outside its folder.

### Task 10: Verify acceptance criteria

- [ ] eight tasks; every planted property asserted by a test; fixtures score
      as the table says; set-level bounds hold
- [ ] 96 complete cells; every failure classified; no library skill in any
      `without` run
- [ ] `git diff origin/main -- skills tools` is empty
- [ ] full suite on 3.11 and 3.13: `python -m unittest discover -s tests`
- [ ] `python3 tools/catalog.py` leaves no diff
- [ ] no private data in committed files

### Task 11: [Final] Write up and update documentation

**Files:**
- Create: `evals/README.md`
- Create: `docs/skill-effect.md`
- Modify: `README.md`
- Modify: `CONTRIBUTING.md`

- [ ] `evals/README.md`: what the set is, how to generate, score and run it,
      what it cost, the rules that protect the measurement
- [ ] `docs/skill-effect.md`: the result as numbers per task, model and arm;
      trap tasks and clean twins apart; false alarms; coverage; failures;
      unstable cells; the ceiling look and its outcome; and the limits: eight
      tasks written by the authors of the skills, three repeats, one agent,
      two models, synthetic data, only two clean twins, answer fields and
      stated intent that guide both arms, four helpers that do not yield the
      scored number directly
- [ ] state the result in the words the numbers allow; do not write
      "validated" or "proven"
- [ ] README: one short paragraph under "Verification" pointing to the doc
- [ ] CONTRIBUTING: how to add a task
- [ ] move this plan to `docs/plans/completed/`

## Post-Completion

**Decisions the result feeds** (owner):
- whether to build the next ten skills in the same template, or first change
  the template where the `with` arm failed to load or to use a skill;
- whether descriptions need work (low share of target-skill loads) or
  procedures do (skill loaded, score not higher);
- whether skills make agents refuse sound analyses (false alarms on twins).

**Follow-ups not in this plan:**
- a clean twin for every trap task;
- a held-out second task set, hashed before any skill text is tuned;
- a second agent (Grok or Codex) on the same set;
- an evidence-status field per skill that points to a recorded run.

**External review:** run the PR through the usual review before merge.
