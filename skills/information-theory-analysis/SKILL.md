---
name: information-theory-analysis
description: "Compute empirical entropy and mutual information in bits for paired categorical observations. Use when asking how many bits a call type shares with the next call, the context or the response, or computing Shannon entropy of paired labels. Not for the probability of each call following another (use sequence-grammar-analysis) or for calls per minute in each behavior (use context-signal-association)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Shared information

Compute empirical entropy and mutual information in bits for paired categorical observations.

## Input contract

Provide aligned categorical pairs, such as a call type and the following response. Use a fixed vocabulary. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Define how pairs are sampled, including silent opportunities where relevant. Check sample size against table sparsity.
2. Compute plug-in marginal and joint entropies with base-two logarithms. Derive mutual information by subtraction.
3. Compare with a block-aware permutation distribution and report sample size and occupied cells. Validate predictive gain on new recordings.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `mi_bits` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Sparse samples inflate empirical mutual information. Shared information does not specify direction, cause or meaning.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
