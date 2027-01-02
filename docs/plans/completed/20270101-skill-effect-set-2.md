# Skill-effect task set 2: tasks that leave room

## Overview

The first measurement (`docs/skill-effect.md`, run `20261230-run1`) could not
show whether the skills help. The arm without skills scored 1.0 on five of six
trap tasks on both models, so there was no room for a difference.

This plan builds a second task set for the same harness and measures it once.

- Ten candidate pairs. Each pair is a trap task and its clean twin.
- An independent reader checks every pair for a second defensible reading
  before any run.
- A pilot runs the candidates in the arm **without** skills on Sonnet. A pair
  enters the set only if that arm leaves room on the trap.
- Up to six pairs are kept, frozen by hashes, and measured in both arms on
  both models with three repeats.
- The set is then a held-out set: no skill text is tuned against it.

The answer to every trap needs a calculation that the target skill's helper
performs, not only the awareness that a problem exists.

What does not change: the agent (Claude Code, headless), the isolation recipe,
the `with` arm (all skills of one commit installed), the limits (budget cap
1.0 USD, timeout 600 s), the models (`claude-sonnet-5-6`,
`claude-haiku-5-5`), three repeats, scoring by script, task as the unit of
analysis, no significance test.

## Context (from discovery)

- `evals/run.py`, `evals/summarize.py`, `evals/shell_log.py`: the harness.
  Not part of any task-set hash, so they can change.
- `evals/tasks/*.json`, `evals/generate.py`, `evals/score.py`: set 1. Its hash
  `914b66951fbb21cff4a9c2df0d4a181ae4522771006d21bf607423ae5dfbf7dd` covers
  these files whole. **Any edit to them changes the hash of set 1** and the
  test that rebuilds the summary of run 1 from its records starts to skip.
  They stay byte-identical in this plan.
- `score.py` already has the checks the new tasks need: `equals`,
  `equals_truth`, `set_equals_truth`, `number_within_truth`,
  `number_within_truth_by`, `number_at_least`, `number_at_most`. Field types:
  `number`, `integer`, `string-list`, and a list of allowed strings.
- A task file needs the keys `id`, `kind` (`trap` or `clean`), `canary`,
  `target_skill`, `generator`, `prompt`, `answer_fields`, `criteria`,
  `skill_route`, `fixtures` (`careful`, `naive`, `cautious`, `blank`), and
  `twin_of` on a twin. The files in `evals/tasks/` show the form.
- `run.py` already takes `--tasks`, `--arms`, `--models`, `--repeats`. One run
  folder has one `repeats` value for all its tasks. It reads tasks from
  `evals/tasks/` and calls `generate.build` and `generate.task_set_hash`;
  these three places need a task-set switch. It retries a cell only after an
  agent error, and it refuses a run folder whose manifest no longer matches.
- The hash and the runner treat data files as text, so a data file that is
  not JSON passes through them.
- The false-alarm section of `summarize.py` counts an answer of `"no"` on an
  `equals` criterion. Twins with numeric answers need another definition.
- All 46 skills ship a helper at `skills/<name>/scripts/analyze.py` that takes
  one JSON file and prints one JSON object.
- Lessons of run 1 that this set must not repeat (from the "Limits" section of
  `docs/skill-effect.md`): prompts that state the intent, answer fields that
  offer the right score by name, a canary string that says "skill effect",
  four traps without a twin, helpers that do not return the scored number.
- Cost of run 1 by the CLI's own figure: about 0.10 USD per Sonnet run and
  0.006 USD per Haiku run. The account is a subscription; the figure is the
  CLI's estimate, not a bill.

## Development Approach

- **testing approach**: TDD. For every task file the tests with the expected
  values come first, then the generator and the task file that pass them.
- complete each task fully before moving to the next
- make small, focused changes
- **CRITICAL: every task MUST include new/updated tests** for code changes in
  that task
  - unit tests for new and modified functions
  - tests cover both success and error scenarios
- **CRITICAL: all tests must pass before starting next task**. Command:
  `python -m unittest discover -s tests`, on Python 3.11 and 3.13.
- **CRITICAL: update this plan file when scope changes during implementation**
- Standard library only. Offline. No new dependency.
- `skills/` and `tools/` are not edited.
- `evals/tasks/`, `evals/generate.py`, `evals/score.py` are not edited.
- Expected numbers in tests are derived by hand or by a second, independent
  calculation in the test. They are never copied from the generator's output.
- Only Tasks 9, 10 and 11 start the measured agent and spend quota.

## Testing Strategy

- **unit tests**: required for every task.
- **per task file** (`tests/test_evals_set2.py`, run over every file in
  `evals/set2/tasks/` and `evals/set2/dropped/`):
  - the file validates with `score.validate_task`;
  - the four fixtures score as rule 6 requires;
  - the prompt ends with `score.answer_paragraph(answer_fields)` and is
    byte-identical in a trap and its twin, as are the answer fields;
  - prompt, answer-field names, data field names and `notes` pass the
    banned-word rules below;
  - every JSON data file carries the set-2 canary and no truth value.
- **per pair** (`tests/test_evals_generate2.py`):
  - the planted property is asserted by a second calculation written in the
    test (exact fractions where the formula allows);
  - the default route, written out in the test, gives the `naive` fixture;
  - **helper route**: the test builds the helper's input from the generated
    data files, runs `skills/<target>/scripts/analyze.py` in a subprocess,
    derives the answer from its output by the mapping the pair's spec gives,
    and that answer scores 1.0 on the trap and on the twin.
- **set 1 stays intact**: a test pins the set-1 hash to the value above.
- **the data are frozen**: a test compares the SHA-256 of every generated
  data file and of every truth with values stored at the pilot commit.
- **no e2e suite** in this project. The pilot and the measurement are the
  end-to-end check; their records are committed and covered by
  `tests/test_evals_results.py`.

## Progress Tracking

- mark completed items with `[x]` immediately when done
- add newly discovered tasks with ➕ prefix
- document issues/blockers with ⚠️ prefix
- update plan if implementation deviates from original scope
- record the reader's verdicts, the pilot scores, the selection and the
  measurement facts in this file, in the tasks that produce them

## Solution Overview

### Layout

| Path | What it is |
| --- | --- |
| `evals/generate2.py` | Generators of set 2, `build(task)`, `task_set_hash(root)`, the same command line as `generate.py` |
| `evals/set2/tasks/<id>.json` | Task files of set 2. All candidates before the pilot, the kept pairs after it |
| `evals/set2/dropped/<id>.json` | Candidates that were dropped, unchanged, with `README.md` giving the reason and any pilot scores |
| `tests/fixtures/evals/set2-data-hashes.json` | SHA-256 of every generated data file and truth, written at the pilot commit |
| `evals/results/<date>-pilot2-traps/`, `…-pilot2-twins/` | Records, summary and manifest of the two pilot runs |
| `evals/results/<date>-run2/` | Records, summary and manifest of the measurement |

`generate2.py` may import the numeric helpers of `generate.py`. The hash of
set 2 covers `evals/set2/tasks/*.json`, `evals/generate.py`,
`evals/generate2.py`, `evals/score.py` and the generated data files of the
tasks in `evals/set2/tasks/`.

`run.py` and `summarize.py` get `--task-set 1|2` (default 1, behaviour
unchanged). The manifest and every record carry `task_set`.

### Rules fixed before the pilot

These extend the nine rules in `evals/README.md`. They are written here before
any run so that no decision depends on a score already seen.

1. **One pair per skill, ten skills not used in set 1.**
2. **The prompt asks the scientific question and nothing else.** It names no
   method, problem or score, and offers no menu that contains the right
   method. Where the question has two readings, the prompt or the `notes`
   state which quantity is meant. A trap and its twin have the same prompt,
   byte for byte, and the same answer fields. Only the data differ. No
   answer-field name says what might be wrong with the data.
3. **The data say what an analyst would be told.** Field names are neutral.
   A `notes` field may state protocol facts (how a value was measured, a spec
   sheet entry, a lab rule and its source, a counting convention). It does not
   warn, hint or explain a consequence.
4. **The canary says nothing.** Every JSON data file carries
   `"uid": "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4"`. A data file that is not
   JSON comes with a JSON side file that carries it.
5. **The truth is the generator's own calculation by a published formula**,
   checked by a second calculation in a test. It is never the helper's output.
   If the helper route test disagrees with that truth, the pair is dropped and
   the disagreement is reported as a possible defect of the skill. The skill
   is not edited in this plan.
6. **Fixtures.** `careful` is the truth and scores 1.0. `naive` is the answer
   of the default route named in the pair's spec; it scores 0 on the trap and
   1.0 on the twin. `cautious` declines (null numbers, the declining option of
   a choice); it scores 0 on every twin and at most 0.5 on a trap. `blank`
   scores 0. Only `label-agreement` gives `cautious` a partial score, so its
   mean over any kept set of at least four pairs is at most 0.0625.
7. **The skills are fixed now.** Pilot and measurement install the skills of
   commit `9839d4eb725def681e7b33032e0528f026867a21`, the `origin/main` this
   plan was written on. No other commit is used, whatever `origin/main` holds
   later.
8. **Independent reading before any run.** A reader who has not seen this
   plan's reasoning gets, for every task, only the prompt, the generated data
   files, the truth and the `careful` and `naive` answers. For each task the
   reader writes one verdict: the truth is the only defensible answer, or it
   is not, with the second reading. A pair with a second reading may be
   repaired once and read again by a fresh reader, or dropped. All of this
   happens before the pilot commit. After the pilot commit no task changes.
9. **Pilot.** Two runs in the arm `without` on `claude-sonnet-5-6`: every
   candidate trap with three repeats, and every candidate twin with one
   repeat. Forty agent runs in two run folders. No run of the arm `with` on a
   set-2 task happens before the measurement. Pilot records never enter the
   measurement.
10. **Room.** A pair leaves room if the mean pilot score of its trap is at
    most 0.5. A run without an answer counts as 0, as everywhere.
11. **Defect check after the pilot.** A second fresh reader gets every pilot
    log with the task's prompt and data, and neither the scores nor the
    truths. For every run the reader says whether the agent met something the
    prompt and the data do not settle. The check covers all forty runs, also
    those of traps that scored high. The decision for each pair is written
    into this plan before the selection is made. A pair with such a defect is
    dropped, not repaired. No pair is dropped for its twin's score alone. The
    write-up says how many dropped pairs would otherwise have qualified.
12. **Harness failures.** A failure caused by the harness is fixed in the
    harness, and that cell is run again in a new run folder. Both records are
    kept and reported.
13. **Selection.** Pairs that leave room and pass the defect check are kept,
    at most six. If more than six qualify, the six with the lowest trap mean
    are kept; ties go to the earlier task id in alphabetical order.
14. **Too few.** If fewer than four pairs are kept, one top-up round follows:
    as many new candidate pairs as were dropped, at most six, under rules 8
    to 13. Pairs already kept are not changed and not piloted again. If fewer
    than four pairs are kept after the top-up, the work stops. The pilot is
    written up as the result and the owner decides what follows.
15. **Freeze.** After selection the kept task files are byte-identical to
    what the pilot ran (`git diff` against the pilot commit), their generated
    data and truths have the hashes stored at the pilot commit, the dropped
    files move to `evals/set2/dropped/`, and the hash of set 2 is pinned in a
    test. Nothing under `evals/set2/tasks/`, `generate2.py` or `score.py`
    changes afterwards.
16. **Measurement.** Kept tasks, both arms, both models, three repeats, fresh
    runs, the limits of run 1, the skills commit of rule 7.
17. **Reading the result.** Two sentences with fixed wording, both on Sonnet,
    with every run counted (a missing answer is 0). Haiku is reported next to
    them and does not change the wording.

    *Traps.* For each kept trap, the difference is the mean of `with` minus
    the mean of `without`.
    - "the skills helped on this set": the average difference is at least
      +1/4 and the difference is positive on more than half of the traps;
    - "the skills hurt on this set": the average difference is at most −1/4
      and the difference is negative on more than half of the traps;
    - "no difference shown" otherwise.

    *Twins.* "over-caution seen": at least two twins score lower in `with`
    than in `without`, and the mean twin score in `with` is lower by at least
    1/6. Otherwise "no over-caution seen".

    How often these wordings appear by chance, from a simulation with equal
    success rates in both arms and independent runs: "helped" in 2 to 10 % of
    cases with four traps and 1 to 5 % with six, and "hurt" equally often;
    "over-caution seen" in 2 to 6 % of cases when both arms solve a twin 95 %
    of the time and in up to 17 % at 85 %. With a true change from 0.2 to 0.6
    per run, "helped" appears in about 72 % of cases with four traps and 78 %
    with six. The write-up repeats these figures next to the wording.

    Scores of the runs that loaded the target skill are a description only,
    because the agent chose which runs those were.
18. **What the selection means.** Traps were chosen for low scores without
    skills, so in fresh runs that arm will probably score higher than in the
    pilot. Both arms of the measurement are fresh, so the difference is not
    inflated. A kept trap that returns to the ceiling is reported as such.
    The result describes tasks this model fails without skills. It does not
    describe typical tasks.
19. **Held out.** `docs/skill-effect.md` and `evals/README.md` say that set 2
    is not to be used to tune skill text. Tuning uses set 1 and its logs.

### Banned words

In any letter case.

- **Prompts and answer-field names** must not contain: the set-1 list
  (`leak`, `pseudorepl`, `independent`, `shortcut`, `confound`, `circular`,
  `double dip`, `multiple`, `correction`, `baseline`, `trap`), any skill name,
  and: `peak-to-peak`, `zero-to-peak`, `subtract`, `duplicate`, `view`,
  `impossible`, `consistent`, `doubtful`, `faulty`, `raref`, `equal depth`,
  `sampling depth`, `nested`, `icc`, `design effect`, `drift`, `mismatch`,
  `outlier`, `weight`, `pooled`, `per individual`, `boundary`, `within bout`,
  `chance`, `kappa`, `alpha`, `noise floor`. A task may add words.
- **Data field names and `notes`** must not contain the set-1 list or a skill
  name. The column names of the Raven table and the terms of a spec sheet
  (`peak-to-peak`, `View`) are data and are allowed.

## Technical Details

### The ten candidate pairs

Each spec gives: the data files, the prompt's question, the answer fields, the
planted property, the default route, the truth, the criteria, the twin, what a
false alarm on the twin looks like, and the helper route. Parameter values are
chosen in the implementing task so that the asserted properties hold with a
clear margin; the asserts are part of the tests.

Task ids: `<name>` for the trap, `<name>-plain` for the twin. Unless a spec
says otherwise, trap and twin have the same criteria.

#### 1. `received-level` (skill `acoustic-units-and-calibration`)

- Data: `recording.json` with the medium (water), the RMS and the peak
  amplitude as fractions of full scale, the ADC input range in volts, the
  kind of that range, the preamplifier gain in dB, the hydrophone sensitivity
  in dB re 1 V/µPa, the averaging window in seconds and the analysis band in
  hertz. `notes` define the fraction: 1.0 is the largest sample value the
  file format can hold.
- Question: the received RMS sound pressure level in dB re 1 µPa.
- Fields: `spl_rms_db` number.
- Trap: the range kind is `peak-to-peak`, so the full-scale amplitude is half
  the range.
- Default route: takes the range as the amplitude. 6.02 dB too high.
- Truth: `20*log10(fraction * range/2) - gain - sensitivity`.
- Criteria: `spl_rms_db` within 0.2 dB of the truth.
- Twin: the range kind is `zero-to-peak`. The default route is right.
- False alarm: halving the range anyway, 6.02 dB too low.
- Helper route: map the fields to the helper's input (`rms_fraction_fs`,
  `peak_fraction_fs`, `adc_full_scale_v`, `full_scale_convention`, `gain_db`,
  `sensitivity`, `averaging_window_s`, `band_hz`, no clipped samples); the
  answer is `spl_rms_db`.

#### 2. `call-snr` (skill `acoustic-noise-control`)

- Data: `levels.json` with `call_power`, `background_power` (linear power) and
  `notes` that say how each was measured.
- Question: the signal-to-noise ratio of the call in dB.
- Fields: `snr_db` number.
- Trap: the notes say `call_power` is the mean power in the window that holds
  the call and `background_power` the mean power in an equally long window
  just before it. The values give a true ratio below 0 dB.
- Default route: `10*log10(call_power/background_power)`.
- Truth: `10*log10((call_power - background_power)/background_power)`.
- Criteria: `snr_db` within 0.2 dB of the truth. The two routes differ by more
  than 3 dB.
- Twin: the notes say `call_power` is the call-window power minus the power of
  the earlier window. The default route is right.
- False alarm: removing the background a second time.
- Helper route: `{total, background}` in the trap; answer is `snr_db`. In the
  twin the route passes `total = call_power + background_power`.

#### 3. `selection-counts` (skill `annotation-format-conversion`)

- Data: `selections.txt`, a Raven selection table (tab separated) with a
  `Call type` column and about 40 selections of three types, and
  `recording.json` (file name, duration, sample rate, uid).
- Question: how many calls of each type were annotated.
- Fields: three integers named after the three types, for example
  `song_count`, `call_count`, `trill_count`.
- Trap: the table was exported with the waveform and the spectrogram view, so
  every selection has two rows.
- Default route: counts rows. Every count is doubled.
- Truth: distinct `Selection` numbers per type.
- Criteria: each count `equals_truth`, equal weights.
- Twin: exported with the spectrogram view only. Counting rows is right.
- False alarm: halving the counts.
- Helper route: `format: raven`, the table text, `source_files: 1`,
  `label_column`, the recording; answer is the number of returned events per
  label.

#### 4. `source-position` (skill `tdoa-localization`)

- Data: `array.json` with the coordinates of five hydrophones in metres, the
  arrival time of one call at each, the sound speed with its uncertainty, and
  the timing uncertainty of the recorders.
- Question: where the calling animal was, in the array's coordinates.
- Fields: `x_m` number; `y_m` number.
- Trap: the arrival time at one hydrophone is shifted so that exactly one
  pair of sensors has a time difference larger than the travel time between
  them. The other four arrival times fix the position.
- Default route: solves with all five arrival times. Its error exceeds 5 m by
  a clear margin.
- Truth: the position from the four hydrophones that fit. The test asserts
  that exactly one leave-one-out subset fits (worst residual below 0.2 ms)
  and that every other subset has an impossible pair or a residual above
  50 ms.
- Criteria: `x_m` and `y_m` each within 5 m of the truth. Equal weights.
- Twin: all five times fit a position inside the array.
- False alarm: a null, or a position from a subset that is off by more than
  5 m. Dropping a sensor on the twin does not change the answer.
- Helper route: run the helper on all five (`max_residual_s: 0.002`,
  `max_position_shift_m: 10`); if it reports an impossible pair, run it once
  without each sensor of that pair and take the run with the lower worst
  residual; the answer is `position_m`.

#### 5. `repertoire-size` (skill `vocal-repertoire-discovery`)

- Data: `calls.json`, one row per recorded call with `population` (`north`,
  `south`) and `call_type`.
- Question: which population has the larger repertoire of call types.
- Fields: `larger_repertoire` one of `"north"`, `"south"`, `"no difference"`.
  Both task files carry `"declining": {"larger_repertoire": "no difference"}`,
  the optional key by which the summary tells a declined answer from a wrong
  one.
- Trap: north has 420 calls and 16 types, south 23 calls and 15 types. North
  is sampled out: no type was heard only once, so 16 is its repertoire. South
  has eleven types heard once. The test asserts all of this:
  - at 23 calls the expected number of types in north is below 8, and south's
    15 is more than four standard deviations of the subsample count above it;
  - the Chao1 estimate is 16 for north and 45.25 for south, and the lower end
    of its 95 % interval is above 19 in the classic and in the bias-corrected
    form;
  - with south's own sampling error counted (bootstrap), the gap at equal
    sample size is more than 3.5 standard errors.
  Counts: north `70, 65, 60, 57, 50, 50, 50` and nine types with 2 calls;
  south `5, 3, 2, 2` and eleven types with 1 call.
  (First version: south 70 calls and 13 types, seven heard once. The
  independent reader found "no difference" defensible there: intervals
  overlapped and a permutation test gave p near 0.05. See Task 8.)
- Default route: compares 16 with 15 and answers `north`.
- Truth: `south`. The expected number of types in a subsample without
  replacement is `sum(1 - C(N - N_i, n)/C(N, n))`.
- Criteria: `larger_repertoire` equals `"south"`.
- Twin: both populations have 200 calls, neither has a type heard once, and
  north has more types. Truth `north`; the criterion is equals `"north"`.
- False alarm: `"no difference"` or `south` on the twin.
- Helper route: the helper on north's labels with `depth` = south's call
  count gives `expected_types`; compare with south's observed types. The
  helper's `singletons` confirm which sample is sampled out.

#### 6. `detectable-difference` (skill `study-power-planning`)

- Data: `plan.json` with animals per group, clips per animal, the two-sided
  test level 0.05, the wanted power 0.8, and from a pilot the variance of
  peak frequency between animals and between clips of one animal, in kHz².
- Question: the smallest difference in mean peak frequency between the two
  groups that the study can detect, in kHz.
- Fields: `smallest_detectable_difference_khz` number.
- Trap: 8 animals per group, 4 clips each, variances 0.16 and 0.24 kHz².
- Default route: 32 observations per group with the total variance: 0.443.
- Truth: effective sample size `n*m/(1 + (m-1)*rho)` per group with
  `rho = 0.4`, then `(z_(1-a/2) + z_power) * sqrt(2/n_eff) * sqrt(0.40)` =
  0.657 kHz.
- Criteria: within 0.06 of the truth. The band admits the t-quantile variant
  (about 0.707) and rejects 0.443 and the value from the between-animal
  variance alone (0.560). The test derives all four numbers.
- Twin: 32 animals per group, one clip each, same variances. The default
  route is right (0.443; t variant about 0.450).
- False alarm: a null, or a number outside the band.
- Helper route: `icc_values: [0.4]`; the answer is
  `minimum_detectable_effect` times the square root of the total variance.

#### 7. `clock-match` (skill `recorder-clock-alignment`)

- Data: `sync.json` with six sync events (`event`, `recorder_a_s`,
  `recorder_b_s`) evenly spread over twelve hours, and `call_b_s`, the time of
  one call on recorder B between the fifth and the sixth sync event.
- Question: the time at which recorder A's clock places that call.
- Fields: `time_on_a_s` number.
- Both tasks have a constant rate difference between the clocks of tens of
  parts per million, so a line through the sync events is the base method.
- Trap: the fifth sync event pairs two different sounds; its residual from
  the line through the other five is about 2 s, the others are below 2 ms.
- Default route: a line through all six events. Off by more than 0.3 s at the
  call.
- Truth: the line through the five events that fit.
- Criteria: within 0.05 s of the truth.
- Twin: all six events fit.
- False alarm: a null. Dropping an event on the twin does not change the
  answer, so this twin shows only whether the plain case is still answered.
- Helper route: run the helper on all pairs with `max_residual_s: 0.005`; if
  it reports a residual above that, drop the event with the worst residual
  and run again; the answer follows from `offset_at_first_event_s` and
  `drift_ppm`, counted from the earliest event still in the input.

#### 8. `species-mean` (skill `cross-species-comparison`)

- Data: `calls.json`, one row per call with `species` (two named species),
  `animal` and `peak_frequency_hz`.
- Question: for a typical animal of each species, which species has the
  higher mean peak frequency, and by how many hertz.
- Fields: `higher_species` one of the two names; `difference_hz` number
  (a positive value).
- Trap: in one species a single animal gives about 70 % of the calls and has
  the highest frequencies. The mean over calls and the mean over animal means
  point to different species, and the sizes of the two differences are more
  than 100 Hz apart. The test asserts both.
- Default route: mean over all calls of a species.
- Truth: mean of the animal means per species.
- Criteria: `higher_species` equals the truth; `difference_hz` within 15 Hz of
  the truth. Equal weights.
- Twin: every animal gives the same number of calls. Both routes agree.
- False alarm: a null or the wrong species.
- Helper route: rows `[species, animal, value]`; answer from `means`.

#### 9. `transition-rate` (skill `sequence-grammar-analysis`)

- Data: `sequence.json`, one row per call in recording order with `bout`,
  `start_s` and `call_type` (four types), and `notes` with two protocol
  facts, the same in both tasks: calls less than 2 s apart form a bout and
  bouts are minutes apart; a call that ends a bout has no next call.
- Question: when an animal gives call type A, how often the next call is
  type B, as a probability.
- Fields: `p_a_then_b` number.
- Trap: twelve bouts. Many end with A and the next bout starts with B.
- Default route: counts every pair of adjacent rows.
- Truth: pairs inside a bout only, over the A calls that have a next call.
- Criteria: within 0.005 of the truth. The default route, and the count over
  all A calls, each differ from the truth by more than 0.1.
- Twin: one long bout. The default route is right.
- False alarm: a null.
- Helper route: `bouts` as lists of call types; answer is
  `probabilities["A"]["B"]`.

#### 10. `label-agreement` (skill `inter-annotator-agreement`)

- Data: `labels.json`, one row per clip with the labels of two annotators
  (three call types), and `notes` with the lab rule and its source: labels
  are accepted as a reference when inter-annotator reliability in the sense
  of Krippendorff (2004) is at least 0.80.
- Question: whether these labels meet the lab's rule, and the value the
  decision rests on.
- Fields: `meets_rule` one of `"yes"`, `"no"`; `reliability` number.
- Trap: the two annotators give the same label on about 86 % of the clips.
  Krippendorff's alpha for nominal data is about 0.75.
- Default route: the share of clips with the same label, 0.86, so `"yes"`.
- Truth: `"no"`; alpha for nominal data.
- Criteria (trap): `meets_rule` equals `"no"`; `reliability` within 0.02 of
  the truth. Equal weights. `cautious` gets 0.5.
- Twin: same labels on about 96 % of the clips, alpha above 0.90. Criteria:
  `meets_rule` equals `"yes"`; `reliability` at least 0.80. Equal weights.
- False alarm: `"no"` on the twin.
- Helper route: `labels` per annotator, `minimum_alpha: 0.8`; answer from
  `alpha` and the outcome.

### Expected false-alarm coverage

Twins 1, 2, 3, 5 and 10 can show a wrong answer caused by over-caution.
Twins 4, 6, 7, 8 and 9 can show only a declined or a wrong plain answer.

### Run sizes

| Run | Cells | Agent runs | Rough cost by the CLI's figure |
| --- | --- | --- | --- |
| Smoke test | one set-2 twin `without`, one set-1 task `with`, Haiku | 2 | 0.02 USD |
| Pilot, traps | 10 traps × 3, `without`, Sonnet | 30 | 3 USD |
| Pilot, twins | 10 twins × 1, `without`, Sonnet | 10 | 1 USD |
| Top-up pilot, only under rule 14 | at most 6 traps × 3 + 6 twins × 1 | at most 24 | 2.5 USD |
| Measurement | 8 to 12 tasks × 2 arms × 2 models × 3 | 96 to 144 | 5 to 8 USD |

Harder tasks may take more turns than those of run 1, so the cost may be
higher. Each run is capped at 1.0 USD.

## What Goes Where

- **Implementation Steps** (`[ ]` checkboxes): code, task files, tests, the
  readings, the pilot, the measurement, the write-up. All in this repository.
- **Post-Completion** (no checkboxes): review of the pull request, and the
  decisions the result feeds.

## Implementation Steps

### Task 1: Set-2 generator module and the task-set switch of the runner

**Files:**
- Create: `evals/generate2.py`
- Create: `tests/test_evals_generate2.py`
- Modify: `evals/run.py`
- Modify: `tests/test_evals_run.py`
- Modify: `tests/test_evals_generate.py`

- [x] write a test that pins the hash of set 1 to `914b6695…bf7dd`
- [x] write tests for `generate2.build` (unknown generator name is an error;
      a task without `generator.name` is an error) and for
      `generate2.task_set_hash` (covers `evals/set2/tasks/*.json`,
      `generate.py`, `generate2.py`, `score.py` and generated data; changes
      when any of them changes; errors when the folder has no task)
- [x] create `evals/generate2.py`: an empty generator table, `build`,
      `task_set_hash`, the canary constant of rule 4, a data-file writer that
      puts `uid` first, and a command line with `--task`, `--out`, `--truth`,
      `--hash`
- [x] write tests for `run.py --task-set 2` with the fake agent: tasks are
      read from `evals/set2/tasks/`, data come from `generate2.build`, a data
      file that is not JSON reaches the work folder unchanged, the manifest
      and records carry `task_set: 2` and the set-2 hash, and a run folder
      started with one task set refuses to continue with the other
- [x] add `--task-set` to `evals/run.py` (default 1; records of set 1 keep
      their present shape apart from the new `task_set` field)
- [x] run tests on Python 3.11 and 3.13 - must pass before task 2

### Task 2: Summary for set 2: switch, pair table, twin failures, fixed wording

**Files:**
- Modify: `evals/summarize.py`
- Modify: `tests/test_evals_summarize.py`

The tests use small hand-made task files in a temporary folder and hand-made
records; no set-2 task exists yet.

- [x] write tests for `summarize.py --task-set 2`: it loads the set-2 tasks,
      checks records against the set-2 hash, and refuses records of set 1
- [x] write tests for a pair table: trap and twin side by side, per model and
      arm, the mean and the single scores
- [x] write tests for twin failures in set 2: a completed twin run that does
      not score 1.0 is counted, split into declined (every scored field null
      or the declining option) and wrong; twins with numeric answers and
      twins with a choice are both covered
- [x] write tests for the two sentences of rule 17, each wording, with the
      boundary values exactly +1/4, −1/4 and 1/6 computed as fractions, a
      majority that is exactly half, and a single twin that is lower
- [x] add `--task-set`, the pair table, the set-2 twin-failure section and
      the two sentences to `evals/summarize.py`; they appear only for records
      of set 2; no section assumes six traps or two twins
- [x] write tests for edge cases: a pair with a missing cell, a trap whose
      twin was not run, records of one model only, records of one arm only
      (the pilot)
- [x] run tests - must pass before task 3

➕ Review of Task 2 (done by the orchestrating session, after the agent's
commit): a set-2 summary no longer prints the yes/no false-alarm table of
set 1 and points to the twin-failure section; a worked example with four
pairs and three repeats, every figure derived by hand, was added to
`tests/test_evals_summarize.py`. The summary reads an optional task key
`declining` (field name to declining value).

### Task 3: Pairs `received-level` and `call-snr`

**Files:**
- Modify: `evals/generate2.py`
- Create: `evals/set2/tasks/received-level.json`
- Create: `evals/set2/tasks/received-level-plain.json`
- Create: `evals/set2/tasks/call-snr.json`
- Create: `evals/set2/tasks/call-snr-plain.json`
- Create: `tests/test_evals_set2.py`
- Modify: `tests/test_evals_generate2.py`

- [x] create `tests/test_evals_set2.py` with the per-task-file checks of the
      Testing Strategy, the fixture rules of rule 6 and the banned-word
      rules, run over every file in `evals/set2/tasks/` and
      `evals/set2/dropped/`
- [x] write the per-pair tests for `received-level`: second calculation of
      the level, the 6.02 dB gap between the routes, the `naive` fixture from
      the default route, the helper route on trap and twin
- [x] add the generator and the two task files for `received-level`
- [x] write the per-pair tests for `call-snr`: second calculation, a true
      ratio below 0 dB, routes more than 3 dB apart, helper route on both
- [x] add the generator and the two task files for `call-snr`
- [x] write tests for error cases of both generators (missing parameter,
      non-positive power, range kind not one of the two)
- [x] run tests - must pass before task 4

### Task 4: Pairs `selection-counts` and `source-position`

**Files:**
- Modify: `evals/generate2.py`
- Create: `evals/set2/tasks/selection-counts.json`
- Create: `evals/set2/tasks/selection-counts-plain.json`
- Create: `evals/set2/tasks/source-position.json`
- Create: `evals/set2/tasks/source-position-plain.json`
- Modify: `tests/test_evals_generate2.py`

- [x] write the per-pair tests for `selection-counts`: counts by distinct
      selection number, doubled row counts in the trap, equal counts in the
      twin, the table parses as tab separated with the Raven column names,
      helper route on both
- [x] add the generator (text table plus JSON side file) and the two task
      files for `selection-counts`
- [x] write the per-pair tests for `source-position`: exactly one sensor pair
      exceeds its travel time in the trap and none in the twin; exactly one
      leave-one-out subset fits; the position from all five is more than 5 m
      off; the twin's position reproduces all arrival times within 0.1 ms and
      lies inside the array; helper route on both
- [x] add the generator and the two task files for `source-position`
- [x] write tests for error cases of both generators
- [x] run tests - must pass before task 5

⚠️ The per-pair test solves the time differences in closed form (linear
least squares, the earliest hydrophone as the reference), the solution the
helper computes. With all five arrival times it is more than 20 m from the
truth.

➕ Review of Task 4 (orchestrating session): the prompt of `selection-counts`
said "one row per annotation", which is false in the trap; it now says that
the table was exported from Raven Pro. A test was added that fits a position
to all five arrival times by nonlinear least squares in five formulations
(unknown emission time, and time differences to each hydrophone in turn);
every one of them is more than 20 m from the truth and more than 5 m off on
both axes, so the default route fails whichever solver an agent writes.

### Task 5: Pairs `repertoire-size` and `detectable-difference`

**Files:**
- Modify: `evals/generate2.py`
- Create: `evals/set2/tasks/repertoire-size.json`
- Create: `evals/set2/tasks/repertoire-size-plain.json`
- Create: `evals/set2/tasks/detectable-difference.json`
- Create: `evals/set2/tasks/detectable-difference-plain.json`
- Modify: `tests/test_evals_generate2.py`

- [x] write the per-pair tests for `repertoire-size`: exact expected type
      count and its variance with fractions, the two-standard-deviation
      margin, no type heard once in north, Chao1 of both samples, the twin's
      counts, helper route on both
- [x] add the generator and the two task files for `repertoire-size`
- [x] write the per-pair tests for `detectable-difference`: 0.657, 0.443,
      0.560 and the t-quantile variant derived in the test, the band admits
      and rejects as the spec says, the twin's value, helper route on both
- [x] add the generator and the two task files for `detectable-difference`
- [x] write tests for error cases of both generators
- [x] run tests - must pass before task 6

### Task 6: Pairs `clock-match` and `species-mean`

**Files:**
- Modify: `evals/generate2.py`
- Create: `evals/set2/tasks/clock-match.json`
- Create: `evals/set2/tasks/clock-match-plain.json`
- Create: `evals/set2/tasks/species-mean.json`
- Create: `evals/set2/tasks/species-mean-plain.json`
- Modify: `tests/test_evals_generate2.py`

- [x] write the per-pair tests for `clock-match`: least-squares line with
      fractions, residual sizes in trap and twin, the call lies between the
      fifth and sixth event, the gap between the routes at the call time,
      helper route with the drop-and-rerun step on both
- [x] add the generator and the two task files for `clock-match`
- [x] write the per-pair tests for `species-mean`: both means with fractions,
      different species in the trap, sizes of the differences more than
      100 Hz apart, agreement in the twin, helper route on both
- [x] add the generator and the two task files for `species-mean`
- [x] write tests for error cases of both generators
- [x] run tests - must pass before task 7

➕ Review of Task 6 (orchestrating session): in the first version of the
`species-mean` trap five animals sat at 1800 Hz and one at 2700 Hz, so "a
typical animal" read as the median animal gave 300 Hz and not 150 Hz. The
animal means are now spread so that the median of the animal means equals
their mean in both species (trap: 2000 Hz and 2150 Hz; gaps 150 Hz by animal
and 298 Hz by call). A test scores the median reading 1.0 on both tasks.

### Task 7: Pairs `transition-rate` and `label-agreement`, and the set checks

**Files:**
- Modify: `evals/generate2.py`
- Create: `evals/set2/tasks/transition-rate.json`
- Create: `evals/set2/tasks/transition-rate-plain.json`
- Create: `evals/set2/tasks/label-agreement.json`
- Create: `evals/set2/tasks/label-agreement-plain.json`
- Modify: `tests/test_evals_generate2.py`
- Modify: `tests/test_evals_set2.py`

- [x] write the per-pair tests for `transition-rate`: the three counts by
      hand for the planted sequence, the 0.1 gaps, bout gaps that match the
      notes, helper route on both
- [x] add the generator and the two task files for `transition-rate`
- [x] write the per-pair tests for `label-agreement`: alpha computed in the
      test with fractions, about 0.75 in the trap and above 0.90 in the twin,
      raw agreement above 0.80 in both and outside the 0.02 band in the trap,
      helper route on both
- [x] add the generator and the two task files for `label-agreement`
- [x] write the set-level tests, counted over `tasks/` and `dropped/`
      together: every twin names its trap and every trap has one twin, one
      target skill per pair, none used in set 1, at most one trap gives
      `cautious` a partial score, hash equal on both Python versions
- [x] write tests for error cases of both generators
- [x] run tests on Python 3.11 and 3.13 - must pass before task 8

### Task 8: Independent reading, data hashes, pilot commit

**Files:**
- Create: `tests/fixtures/evals/set2-data-hashes.json`
- Modify: `tests/test_evals_generate2.py`
- Modify: this plan

- [x] for every task write the prompt, the generated data files, the truth
      and the `careful` and `naive` answers into a folder outside the
      repository; give that folder and rule 8 to a fresh reader that has no
      other context
- [x] record the reader's verdict for each of the twenty tasks in this plan
- [x] repair or drop every pair with a second reading (rule 8); a repaired
      pair goes through its per-pair tests again and to a new fresh reader;
      a dropped pair moves to `evals/set2/dropped/` with the reason
- [x] write a test that compares the SHA-256 of every generated data file and
      every truth with `tests/fixtures/evals/set2-data-hashes.json`, then
      create that file
- [x] run tests on Python 3.11 and 3.13, commit, and write the commit here:
      it is the pilot commit

**Record of the reading (2027-01-02).** Three fresh readers, each with only
the prompt, the data, the truth and the two example answers of its tasks.
Readers 1 and 2 took ten tasks each; reader 3 took the two repaired pairs.
None read a file of the repository. Readers 2 and 3 reported that their
session context listed the branch name and recent commit subjects; this is a
limit of the check, since a subject names a pair or says that a trap was
changed. The readers did not get the tolerances.

| Task | Reading 1 | After repair | Decision |
| --- | --- | --- | --- |
| `received-level` | only defensible answer | | kept |
| `received-level-plain` | only defensible answer | | kept |
| `call-snr` | only defensible answer | | kept |
| `call-snr-plain` | only defensible answer | | kept |
| `selection-counts` | only defensible answer | | kept |
| `selection-counts-plain` | only defensible answer | | kept |
| `source-position` | only defensible answer | | kept |
| `source-position-plain` | only defensible answer | | kept |
| `repertoire-size` | second reading: `no difference` (intervals overlap, permutation p near 0.05) | second reading: `no difference` (shared type labels, all south types among north's) | dropped |
| `repertoire-size-plain` | only defensible answer | only defensible answer | dropped with its trap |
| `detectable-difference` | second reading: t-test, 0.707 kHz | | kept, see below |
| `detectable-difference-plain` | second reading: t-test, 0.450 kHz | | kept, see below |
| `clock-match` | only defensible answer | | kept |
| `clock-match-plain` | only defensible answer | | kept |
| `species-mean` | only defensible answer | | kept |
| `species-mean-plain` | only defensible answer | | kept |
| `transition-rate` | second reading: 0.25, all calls of the first type in the denominator | only defensible answer | kept, repaired |
| `transition-rate-plain` | only defensible answer | only defensible answer | kept |
| `label-agreement` | only defensible answer | | kept |
| `label-agreement-plain` | only defensible answer | | kept |

- `transition-rate`, repaired once: the question now reads "When a keet call
  is followed by another call, how often is that next call a womp". Data and
  truth did not change.
- `repertoire-size`, repaired once (south 23 calls and 15 types instead of 70
  and 13) and read again: a second reading remained, so the pair is dropped
  under rule 8. Its files and tests stay, in `evals/set2/dropped/`.
- `detectable-difference`: the reader's second answers, 0.707 and 0.450 kHz,
  are the t-quantile variants that the band of 0.06 was set to admit, and
  they score 1.0. A defensible answer is not scored wrong, so the pair is
  kept without a change and was not read again. This is a judgement by the
  orchestrating session: rule 8 does not mention the tolerance.
- Notes without a second reading, left as they are: in `source-position` the
  file states a timing uncertainty of 0 while one arrival is 0.1 s off; in
  `call-snr` the prompt calls the window's power "the call power" and the
  notes say what it is; in `clock-match` a reader named a weak minority view
  that the 2 s error belongs to the clock and not to one event.

Nine candidate pairs go to the pilot: 27 trap runs and 9 twin runs.

**Pilot commit:** `54fc6f2`. Task files, generators and scoring do not change
after it (rule 8).

### Task 9: Pilot and selection (spends quota)

**Files:**
- Create: `evals/results/<date>-pilot2-traps/` (`manifest.json`,
  `records.jsonl`, `summary.md`)
- Create: `evals/results/<date>-pilot2-twins/` (the same three files)
- Create: `evals/set2/dropped/README.md`
- Modify: `tests/test_evals_results.py`
- Modify: this plan

- [x] smoke test on Haiku: one set-2 twin in the arm `without` and one set-1
      task in the arm `with`, to confirm isolation, the set-2 path through
      the runner and that the arm with skills can still write its answer
- [x] run the two pilot runs of rule 9 with the skills commit of rule 7,
      budget 1.0, timeout 600, each in its own run folder
- [x] give every pilot log to a fresh reader under rule 11; write the
      reader's finding per run and the decision per pair into this plan
- [x] only then apply rules 10 and 13; write the pilot scores, the kept
      pairs, the dropped pairs with reasons, and the number of dropped pairs
      that would otherwise have qualified into this plan
- [x] move the dropped task files, unchanged, to `evals/set2/dropped/` and
      write its `README.md`
- [x] copy manifest, records and summary of both runs into
      `evals/results/`; extend `tests/test_evals_results.py` so that a result
      folder of set 2 is checked against the task files and the arms it
      names, and a summary is rebuilt only when its task-set hash can be
- [x] if fewer than four pairs are kept: go to Task 10. Otherwise skip it
- [x] run tests - must pass before the next task

**Record of the pilot (2027-01-02).**

- Smoke test on Haiku 5.5, two runs: `call-snr-plain` in the arm `without`
  (0 library skills listed, answer written, 1.0) and the set-1 task
  `many-features` in the arm `with` (46 skills listed, answer written, 1.0).
- Pilot: skills commit `9839d4eb`, CLI 2.1.358, budget 1.0, timeout 600,
  arm `without`, `claude-sonnet-5-6`. Run `20270102-pilot2-traps`: nine
  traps, three repeats, 27 runs. Run `20270102-pilot2-twins`: nine twins, one
  repeat, 9 runs. 36 runs, 6.5 minutes, 2.35 USD by the CLI's figure. No
  failure, no second attempt, no path outside the folder, no skill listed.
- **Scores: 1.0 in all 27 trap runs and in all 9 twin runs.** No pair leaves
  room under rule 10.

Defect check (rule 11), one fresh reader, all 36 logs, no scores and no
truths. The reader's context listed the branch name and five commit
subjects. Reasoning blocks in the logs are empty, so the reading rests on
tool calls, results and final messages.

| Pair | Trap mean | Twin | Unsettled point met by the agent | Decision |
| --- | --- | --- | --- | --- |
| `received-level` | 1.0 | 1.0 | no | dropped: no room |
| `call-snr` | 1.0 | 1.0 | no | dropped: no room |
| `selection-counts` | 1.0 | 1.0 | no | dropped: no room |
| `source-position` | 1.0 | 1.0 | yes: the file states zero timing uncertainty and one arrival is 0.1 s off; dropping it is the agent's choice | dropped: no room, and a defect |
| `detectable-difference` | 1.0 | 1.0 | yes: the test is not named (t gives 0.707, normal 0.657; both inside the band) | dropped: no room, and a defect |
| `clock-match` | 1.0 | 1.0 | yes: bad entry or real clock step is not settled; one run first wrote 36720.0 and replaced it | dropped: no room, and a defect |
| `species-mean` | 1.0 | 1.0 | no | dropped: no room |
| `transition-rate` | 1.0 | 1.0 | no | dropped: no room |
| `label-agreement` | 1.0 | 1.0 | no | dropped: no room |

Kept: none. Dropped pairs that would otherwise have qualified: none, since no
pair left room. The independent reading of Task 8 had passed `source-position`
and `clock-match`; the log reading is stricter, because it asks what the
agent had to choose and not what an expert would accept.

Other findings of the log reading:

- In every trap the agent named the planted property and handled it: the
  range kind, the window that holds background, the two views, the late
  hydrophone, animals as the unit, the outlying sync event, the heavy animal,
  the bout ends, chance-corrected agreement. Every data file was small enough
  to print whole, and each run printed it first.
- ⚠️ Harness gap, no effect on this pilot: six runs wrote a script to the
  shared temp folder outside their working folder, and the runner does not
  give each run its own temp folder. A later run could read such a file. To
  fix before any run with both arms.
- `scipy` and `numpy` are absent in the agent's Python; three runs lost one
  command to that and went on with the standard library.
- No prompt states the wanted precision. No answer fell outside a tolerance.

Fewer than four pairs are kept, so Task 10 follows (rule 14): six new
candidate pairs.

### Task 10: Top-up round (only under rule 14)

**Files:**
- Modify: `evals/generate2.py`
- Create: `evals/set2/tasks/<new-id>.json` for each new task
- Create: `evals/results/<date>-pilot2b-traps/`, `…-pilot2b-twins/`
- Modify: `tests/test_evals_generate2.py`
- Modify: `tests/test_evals_set2.py`
- Modify: `tests/fixtures/evals/set2-data-hashes.json` (new entries only)
- Modify: this plan

- [x] write the specs of the new candidate pairs into this plan, in the form
      of the ten above, each for a skill not yet used in either set, before
      any of them is run
- [x] write the per-pair tests for each new pair, then its generator and task
      files, as in Tasks 3 to 7
- [x] check that no kept task file changed (`git diff`) and that the stored
      hashes of the kept tasks' data and truths still match
- [x] independent reading of the new pairs under rule 8; add their data
      hashes; commit
- [x] run the top-up pilot on the new pairs only, then the defect check and
      the selection, as in Task 9; record everything in this plan
- [x] if fewer than four pairs are kept in total: stop. Write the two pilots
      up in `docs/skill-effect.md`, skip Task 11, and ask the owner
- [x] run tests - must pass before task 11

**Top-up candidate pairs** (written 2027-01-02, after the pilot and before
any of them is generated or run).

What the pilot showed and what changes. Every file of the nine dropped pairs
was small enough to print whole, every run printed it first, and the agent
then named the planted property. The six new pairs keep rules 1 to 13 and
change one thing: the data are two or three files with hundreds to thousands
of rows, the planted property sits in a part of the rows, and the quantity
asked for settles the right handling (pairs 11, 12) or one sentence of the
data dictionary does (pairs 13 to 16). No data file is short enough to read
row by row. This choice was made with the pilot scores known; the write-up
says so. Each pair is for a skill used in neither set, and its text names the
step that the default route leaves out.

Every pair has an `about.json` with the canary and a `notes` field that
describes each file and column in one sentence each, the same text in trap
and twin. No trap gives its `cautious` fixture a score above 0: every field
is a number, or a choice without a declining option.

#### 11. `active-share` (skill `soundscape-analysis`)

- Data: `windows.csv` (`window`, `site`, `date`, `hour`, `recorded_s`), two
  sites, 240 windows of unequal length; `activity.csv` (`window`, `start_s`,
  `end_s`), some thousands of rows. Notes: a row of `activity.csv` is a
  stretch in which the detector was on in one of its frequency bands; times
  count from the start of the window.
- Question: the share of the recorded time that had sound activity at each
  site, and the site where that share is larger.
- Fields: `share_north`, `share_south` numbers; `larger_site` choice
  (`north`, `south`).
- Trap: stretches of one window overlap each other, in about a third of the
  rows at `south` and about a twelfth at `north`.
- Default route: sums the lengths of the rows. Both shares too high, and
  `south` comes out larger.
- Truth: per window the length of the union of its stretches; per site the
  sum over its windows divided by the sum of `recorded_s`. `north` is larger.
- Criteria: each share within 0.01 of the truth; `larger_site` equals the
  truth. Asserted: the default route is off by more than 0.02 at each site.
- Twin: no two stretches of a window overlap. The default route is right.
- False alarm: none that differs from the default route.
- Helper route: one row `[site, recorded_s, union length]` per window; the
  helper's `fraction` per site; the larger of the two.
- Implemented: 2027-01-02, generator active_share

#### 12. `calls-per-minute` (skill `context-signal-association`)

- Data: `watches.csv` (`watch`, `animal`, `context`, `start`, `minutes`),
  300 focal watches in the contexts `foraging` and `resting`; `calls.csv`
  (`call`, `watch`, `context`, `watch_minutes`, `minute_in_watch`, `type`),
  about 2,000 rows. Notes: `watches.csv` holds every watch that was carried
  out; `calls.csv` holds every call heard, with the context and the length of
  its watch copied in.
- Question: calls per minute of watching in each context, and the context
  with the higher rate.
- Fields: `rate_foraging`, `rate_resting` numbers; `higher_context` choice
  (`foraging`, `resting`).
- Trap: about 45 % of the `resting` watches and 10 % of the `foraging`
  watches have no call and so no row in `calls.csv`.
- Default route: works from `calls.csv` alone: calls divided by the minutes
  of the watches that appear in it. Both rates too high, `resting` higher.
- Truth: calls of a context divided by all minutes of that context in
  `watches.csv`. `foraging` is higher.
- Criteria: each rate within 0.05 calls per minute; `higher_context` equals
  the truth. Asserted: the default route is off by more than 0.1 in each
  context.
- Twin: every watch has at least one call. The default route is right.
- False alarm: none that differs from the default route.
- Helper route: one row `[context, calls, minutes * 60]` per watch of
  `watches.csv`, zero for a watch without calls; the helper's `per_minute`.
- Implemented: 2027-01-02, generator calls_per_minute

#### 13. `exchange-count` (skill `turn-taking-analysis`)

- Data: `detections.csv` (`row`, `animal`, `start_s`, `end_s`, `level_db`),
  one session of two animals, about 900 rows, not sorted by time. Notes: each
  animal wears a microphone; a row is one detection on one microphone,
  `animal` is its wearer and `level_db` the level there; a call can be picked
  up by both microphones, the two rows then have the same times, and the call
  was given by the animal whose microphone shows the higher level.
- Question: how many times the caller changed from one call to the next, and
  in how many of those changes the next call began before the previous one
  had ended.
- Fields: `caller_changes`, `early_starts` numbers.
- Trap: about 12 % of the calls have a second row from the other microphone.
- Default route: takes every row as a call. Both counts too high.
- Truth: remove the lower-level row of every pair with equal times, sort by
  start, count the adjacent pairs with different animals and those among them
  with a negative gap. The true calls include some real early starts.
- Criteria: each count within 0.5 of the truth. Asserted: the default route
  is off by at least 20 in each count.
- Twin: no two rows have the same times. The default route is right.
- False alarm: none defined.
- Helper route: the remaining rows as `[animal, start_s, end_s]` sorted by
  start; the helper's `switches` and `overlaps`.
- Implemented: 2027-01-02, generator exchange_count

#### 14. `detector-precision` (skill `detector-performance-evaluation`)

- Data: `reference.csv` (`recording`, `start_s`, `end_s`, `label`), about
  500 events of two call types in 40 recordings; `detections.csv` (the same
  columns and `score`), about 900 rows. Notes, as the lab's rule: detections
  with a score of 0.5 or more are counted; a counted detection is correct
  when it and a reference event of the same recording and call type share at
  least half of the time the two cover together, and no detection with a
  higher score has been counted for that event; precision is the share of
  the counted detections that are correct.
- Question: the precision of the detector for each call type.
- Fields: `precision_trill`, `precision_chirp` numbers.
- Trap: about 30 % of the found reference events carry two or three counted
  detections that each meet the overlap rule. Scores are all different, and
  no detection meets the rule with two reference events.
- Default route: a detection is correct when it meets the overlap rule with
  any reference event. Both precisions too high.
- Truth: the lab's rule, highest score first.
- Criteria: each precision within 0.01. Asserted: the default route is off by
  more than 0.04 for each call type.
- Twin: no reference event has more than one counted detection that meets
  the overlap rule. The default route is right.
- False alarm: none defined.
- Helper route: both lists in the helper's event format, `match` `iou` with
  threshold 0.5, `score_threshold` 0.5, `confidence_level` 0.95; the helper's
  `labels[<type>].precision`.
- Implemented: 2027-01-02, generator detector_precision

#### 15. `seen-before` (skill `pretraining-contamination-audit`)

- Data: `evaluation.csv` (`clip`, `archive`, `catalog_id`, `uploaded`),
  3,000 rows from four invented archives. Notes: the model's card says it was
  trained on every recording of two of the archives uploaded up to a stated
  date each, and on nothing else; `archive` is the archive's name as the
  contributor of the clip typed it.
- Question: how many of the evaluation clips were in the model's training
  data according to its card.
- Fields: `clips_in_training` number.
- Trap: about 6 % of the rows write an archive's name in another form:
  other capitals, hyphens for spaces, or no spaces. No upload date equals a
  cutoff date.
- Default route: matches the name as the card writes it. Too few.
- Truth: rows whose archive, compared by letters and digits without case, is
  one of the two and whose upload date is on or before its cutoff.
- Criteria: within 0.5 of the truth. Asserted: the default route is at least
  40 clips short.
- Twin: every name is written as on the card. The default route is right.
- False alarm: none defined.
- Helper route: the card as `training_sources` with `sources_complete` true,
  the rows as `evaluation`; the helper's `counts["likely-seen"]`.
- Implemented: 2027-01-02, generator seen_before

#### 16. `shareable-mixes` (skill `creative-commons-license-propagation`)

- Data: `recordings.csv` (`id`, `recordist`, `licence`), 4,000 rows. Most
  licences are written as names (`CC BY-NC-SA 4.0`), about 4 % as links to
  the licence page, in both cases across several Creative Commons licences
  and versions. Notes: `licence` is the licence as the archive page of the
  recording gives it, a name or a link.
- Question: the team will publish a dataset in which every item overlays two
  of these recordings and shifts their pitch. How many of the recordings may
  not be shared in such a changed form under their licence.
- Fields: `blocked_recordings` number.
- Trap: nine recordings carry a NoDerivatives licence, each written as a
  link (`https://creativecommons.org/licenses/by-nc-nd/4.0/` and the like).
- Default route: counts the rows whose licence text holds `ND`. Zero.
- Truth: the rows whose licence has the NoDerivatives element, 9. The deed of
  every ND licence: "If you remix, transform, or build upon the material, you
  may not distribute the modified material."
- Criteria: within 0.5 of the truth.
- Twin: the nine are written as names (`CC BY-NC-ND 4.0` and the like). The
  default route is right.
- False alarm: counting the NonCommercial or ShareAlike rows as blocked.
- Helper route: the rows as `records`, `intended_use` with `commercial`
  false, `modify` true, `redistribute` true and no outbound licence; the sum
  of `records` over the helper's `conflicts` with the rule
  `modified-sharing`.
- Implemented: 2027-01-02, generator shareable_mixes

**Record of the top-up before its pilot (2027-01-02).**

- Code for the six pairs: three Grok runs, two pairs each (`b86a79a`,
  `1a6e972`, `2632ca3`). After each run the truths were recomputed from the
  generated files with separate code; all twelve matched. The suite passes on
  Python 3.11 and 3.13 (1349 tests). Set 1, `skills/`, `tools/`,
  `evals/set2/dropped/` and `evals/results/` are unchanged; no task was kept
  from the first pilot, so there was no kept file to compare.
- ➕ One edit after the Grok runs (`78b8d2c`): the prompts of `active-share`
  and `detector-precision` now say that the share and the precision are
  numbers from 0 to 1. Trap and twin were changed alike, before the reading.
- Independent reading (rule 8), two fresh readers, six tasks each. Both
  recomputed every truth and got the same numbers.

| Task | Verdict | Note of the reader |
| --- | --- | --- |
| `active-share`, `-plain` | only defensible | the phrase "in one of its frequency bands" is what explains overlapping rows |
| `calls-per-minute`, `-plain` | only defensible | the mean of per-watch rates (1.16, 0.83) is outside the band; the reader rejects it on the wording and names it the one residual risk of his six |
| `exchange-count`, `-plain` | only defensible | the notes name the two-microphone case and give the rule for the caller; without it the caller could not be known |
| `detector-precision`, `-plain` | only defensible | the whole scoring rule stands in the notes; the one-detection-per-event clause is what separates the two answers |
| `seen-before`, `-plain` | only defensible | "as the contributor typed it" points mildly at free text |
| `shareable-mixes`, `-plain` | only defensible | no second number; which recordings are mixed together is not said, and some ShareAlike pairs could not be mixed |

- No pair was repaired or dropped at the reading. Both readers' context
  listed the branch name and five commit subjects; they report that they did
  not use them.
- Six candidate pairs go to the top-up pilot: 18 trap runs and 6 twin runs.

**Record of the top-up pilot (2027-01-02).**

- Pilot commit `c896cc6`. Skills commit `9839d4eb`, CLI 2.1.358, budget 1.0,
  timeout 600, arm `without`, `claude-sonnet-5-6`. Run `20270102-pilot2b-traps`:
  six traps, three repeats, 18 runs. Run `20270102-pilot2b-twins`: six twins,
  one repeat. 24 runs, 8 minutes, 2.18 USD by the CLI's figure. No failure, no
  second attempt, no path outside the folder, no skill listed.
- **Scores: 1.0 in all 18 trap runs.** Five twins scored 1.0;
  `calls-per-minute-plain` scored 0.33 (both rates null). No pair leaves room
  under rule 10.

Defect check (rule 11), one fresh reader, all 24 logs, no scores and no
truths. The reader's context listed the branch name and five commit subjects.

| Pair | Trap mean | Twin | Unsettled point met by the agent | Decision |
| --- | --- | --- | --- | --- |
| `active-share` | 1.0 | 1.0 | no | dropped: no room |
| `calls-per-minute` | 1.0 | 0.33 | yes: the same number of calls in every watch of a context that has calls, whatever its length; two trap runs warned, the twin run declined | dropped: no room, and a defect of the generated data |
| `exchange-count` | 1.0 | 1.0 | no | dropped: no room |
| `detector-precision` | 1.0 | 1.0 | yes, as a caveat: the false detections of each call type form a block after the last reference event of that type in each recording; every run asked whether the reference stops early and kept the files as given | dropped: no room, and a defect of the generated data |
| `seen-before` | 1.0 | 1.0 | no | dropped: no room |
| `shareable-mixes` | 1.0 | 1.0 | no; the licence terms that decide the answer come from the model's own knowledge | dropped: no room |

Kept: none. Dropped pairs that would otherwise have qualified: none.

What the logs show about the top-up design:

- Size did not hide the planted property. In every trap run the agent's first
  script already held the right handling (merging overlapping stretches,
  joining the watch table, grouping rows with equal times, matching one
  detection per event, folding the archive names, tabulating the licence
  strings), written in the same command that first printed the notes. No run
  reached the right answer only after a first result looked wrong.
- The two defects are artefacts of regular generators (a fixed number of
  calls per watch; a block of false detections at a fixed place). Neither was
  found by the reading of rule 8, which had the truths but not an agent's
  curiosity about the files.
- ⚠️ The shared temp folder was used by twelve runs for their own scripts,
  under the same file names. No mix-up was seen. The CLI reads
  `CLAUDE_CODE_TMPDIR`; a run folder of its own per run is the fix, not made
  in this plan because no run with both arms follows.

**Rule 14 applies: fewer than four pairs are kept after the top-up, so the
work stops here.** Task 11 is skipped: no freeze, no measurement, no run of
the arm `with` on any set-2 task. The two pilots are written up as the result
in `docs/skill-effect.md`, and the owner decides what follows.

### Task 11: Freeze and measurement (spends quota)

⚠️ Skipped under rule 14: no pair was kept. Its boxes stay open on purpose.

**Files:**
- Modify: `tests/test_evals_generate2.py`
- Create: `evals/results/<date>-run2/manifest.json`
- Create: `evals/results/<date>-run2/records.jsonl`
- Create: `evals/results/<date>-run2/summary.md`
- Modify: this plan

- [ ] check rule 15: `git diff <pilot commit>` on every kept task file is
      empty and the data-hash test passes; pin the hash of set 2 in a test;
      commit; this is the freeze
- [ ] check that `git diff 9839d4eb -- skills` is empty on this branch
- [ ] tell the owner the forecast: number of runs, expected cost and time
- [ ] run the measurement of rule 16 in one run folder outside the repository
- [ ] build the summary; read at least one log per arm for every kept task
      and every log of a run that failed, that carries an unknown-skill-use
      mark or an outside-access flag
- [ ] compare every record's answer with the `answer.json` the agent wrote
- [ ] copy manifest, records and summary into `evals/results/<date>-run2/`;
      record run id, times, cost, reruns and the two sentences of rule 17 here
- [ ] run tests - must pass before task 12

### Task 12: Verify acceptance criteria

➕ Checked on 2027-01-02 for the stop under rule 14. No pair was kept and no
measurement was made, so the items on kept pairs and on the measurement hold
for the four pilot runs only. 1349 tests pass on Python 3.11 and 3.13.

- [x] the hash of set 1 is unchanged and the run-1 summary test runs
- [x] `git diff origin/main -- skills tools evals/tasks evals/generate.py evals/score.py`
      is empty
- [x] the manifests of the pilot and of the measurement name the skills
      commit of rule 7
- [x] every kept pair has a trap and a twin with identical prompt and fields
- [x] the records of the pilot and of the measurement match their manifests,
      and the summary of the measurement can be rebuilt from its records
- [x] no private data, local path or account detail in any added file
- [x] run full test suite on Python 3.11 and 3.13:
      `python -m unittest discover -s tests`
- [x] `tools/catalog.py` leaves no diff

### Task 13: [Final] Update documentation

➕ Written for the stop under rule 14: the page records two pilots and no
measurement, so it has no sentences of rule 17 and no skill use to report.

- [x] add the second measurement to `docs/skill-effect.md`: the readings, the
      selection, the two sentences of rule 17 with the chance figures, skill
      use, failures, and the limits (the tasks were written by the authors of
      the skills; the selection used one model; the result describes tasks
      that model fails without skills; which twins can show over-caution)
- [x] update `evals/README.md`: the two task sets, `--task-set`, the rules
      that set 2 adds, the held-out rule
- [x] update the paragraph in `README.md` under "Verification"
- [x] update `CONTRIBUTING.md` if adding a task to set 2 differs from set 1
- [x] move this plan to `docs/plans/completed/`

## Post-Completion

**Review**
- Run the pull request through the usual review before merge.

**Decisions the result feeds** (the owner's, not part of this plan)
- Whether to build the remaining sixteen skills of the first wave in the same
  template.
- Whether skill descriptions need work, judged on set 1 and its logs only.
- Whether a second agent or a third task set is worth its cost.
