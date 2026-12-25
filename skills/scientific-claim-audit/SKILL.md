---
name: scientific-claim-audit
description: "Trace manuscript claims to evidence and flag unsupported causal or semantic language. Use when checking a draft paper for claims without evidence, causal wording the study design does not support, or statements about what a call means. Not for checking one prediction against its interval (use hypothesis-falsification) or for reporting a non-significant result (use negative-result-reporting)."
license: MIT
metadata:
  category: research-quality
  status: checked
  template: "1"
---

# Claim audit

Trace manuscript claims to evidence and flag unsupported causal or semantic language.

## Input contract

Provide claim objects with unique id, text, kind, evidence IDs and checks. Kinds are descriptive, association, causal or semantic. evidence_ids lists available artifacts. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Split compound statements into atomic claims. Link each to a versioned table, figure or analysis and a specific population.
2. Verify artifact references and required review tags. For causal claims inspect identification assumptions. For meaning claims check receiver evidence and alternatives.
3. Read each artifact, confirm numbers and units, and downgrade wording when evidence is indirect. Require independent human review for strong claims.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `flagged` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Tags are author assertions. Passing this structural audit cannot verify the content of evidence or establish scientific truth.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
