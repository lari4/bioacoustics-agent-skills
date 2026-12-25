---
name: animal-communication-analysis
description: "Compare responses after a focal signal against matched control opportunities. Use when asking whether animals respond more often after a call than in matched control windows, or comparing paired signal and control playback trials scored as response or no response. Not for gaps and overlaps between callers (use turn-taking-analysis) or for call rates by behavior (use context-signal-association)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Response probability

Compare responses after a focal signal against matched control opportunities.

## Input contract

Use independent matched pairs of binary outcomes ordered as signal then control. Define a response window in seconds in the study protocol. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Identify sender, potential receiver, observable time and a response criterion without looking at outcomes.
2. Match control windows within comparable sessions, excluding overlaps and periods when the receiver was absent. Tabulate discordant pairs.
3. Report the paired risk difference and both discordant counts. Check results with an alternative prespecified latency window.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `difference` equal to `0.5`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Contemporaneous responses can arise from a common stimulus. Repeated pairs from one animal require clustered inference.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
