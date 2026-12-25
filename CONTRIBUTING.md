# Contributing

Write in English. Open a focused pull request with a scientific question, input
contract, assumptions, failure cases and a minimal reproducible example. State
the applicable taxa and explain how to validate the method on another population.

Keep each skill portable. Match the directory name to the frontmatter name,
include LICENSE, SKILL.md, scripts/analyze.py and examples/input.json and
output.json. Use original or explicitly permitted material. No weights, field
recordings, private locations or credentials. Add independent expectations in
tests/cases.json and a failure case for any new method. Update the catalog
and count checks, then run `python3 -m unittest discover -s tests -v`.

Distinguish software tests from field validation. Report known biases and
counterexamples. Contributions are submitted under the project MIT license.
