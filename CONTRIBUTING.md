# Contributing

Write in English. Open a focused pull request with a scientific question, input
contract, assumptions, failure cases and a minimal reproducible example. State
the applicable taxa and explain how to validate the method on another population.

New skills use template 2. The [skill contract](docs/skill-contract.md) defines
its files, frontmatter, sections, sources table and helper rules, and has a
skeleton to copy.

Keep each skill portable. Use original or explicitly permitted material. No
weights, field recordings, private locations or credentials. Add independent
expectations in tests/cases.json and a failure case for any new method. After
adding a skill or changing its frontmatter, run `python3 tools/catalog.py`, then
`python3 -m unittest discover -s tests -v`.

Distinguish software tests from field validation. Report known biases and
counterexamples. Contributions are submitted under the project MIT license.
