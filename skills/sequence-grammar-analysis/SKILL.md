---
name: sequence-grammar-analysis
description: "Measure first-order transition probabilities within annotated vocal bouts. Use when asking which call, note or syllable tends to follow which, or building a transition matrix from labeled sequences. Not for shuffled sequences to compare against (use null-model-design) or for call timing between animals (use turn-taking-analysis) or for agreement between annotators (use inter-annotator-agreement)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Transition structure

Measure first-order transition probabilities within annotated vocal bouts.

## Input contract

Provide a list of bouts, each a nonempty array of ordered call labels. Split at recording gaps. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Choose a bout separation rule independently of transition counts. Preserve repeats and define how to handle unknown tokens.
2. Count directed adjacent pairs only within bouts and normalize each source row by its outgoing count.
3. Compare to within-bout shuffles preserving label frequencies. Evaluate higher-order models by held-out log loss on new sessions.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `transitions` equal to `3`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Transition structure alone does not demonstrate grammar. Unobserved transitions may reflect low coverage.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
