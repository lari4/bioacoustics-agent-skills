# Contributing

Write in English. Open a focused pull request with a scientific question, input
contract, assumptions, failure cases and a minimal reproducible example. State
the applicable taxa and explain how to validate the method on another population.

New skills use template 2. The [skill contract](docs/skill-contract.md) defines
its files, frontmatter, sections, sources table and helper rules, and has a
skeleton to copy.

Keep each skill portable. Use original or explicitly permitted material. No
weights, field recordings, private locations or credentials. Add the independently
derived value of the worked example to `tests/cases.json`, and tests for the failure
cases of any new method under `tests/`. After adding a skill or changing its
frontmatter, run `python3 tools/catalog.py`, then
`python3 -m unittest discover -s tests -v`. The first command rewrites
`skills/catalog.json` and the README tables. Do not edit those by hand.

To add a task to the [skill-effect task set](evals/README.md), add
`evals/tasks/<id>.json` and, if needed, a generator in `evals/generate.py`.
The prompt must read as a researcher's request and must not name a skill, a
method or a problem. Give the task four fixture answers (careful, naive,
cautious, blank), and add tests under `tests/` that recompute every planted
property from the generated rows. Three existing tests pin the current set:
update the task ids and counts in `tests/test_evals_tasks.py`, and, once the
property tests pass, add the new data file's SHA-256 to
`tests/test_evals_generate.py`. Pair a trap task with a clean twin where
you can. A new or changed task changes the task-set hash, so results of
earlier runs stay tied to the set they were measured on.

A task for set 2 goes to `evals/set2/tasks/` as a pair, a trap and its clean
twin, with its generator in `evals/generate2.py`. It has to pass the rules of
set 2 in `evals/README.md` before it is run with the skills installed: the
independent reading, the pilot without skills and the reading of the pilot
logs. Before the pilot, add the pair's entries to
`tests/fixtures/evals/set2-data-hashes.json` with the command in the
docstring of `set2_data_hashes` in `tests/test_evals_generate2.py`; the
entries of other tasks must not change. Do not change a file in
`evals/set2/dropped/`; a test pins each one.

Distinguish software tests from field validation. Report known biases and
counterexamples. Contributions are submitted under the project MIT license.
