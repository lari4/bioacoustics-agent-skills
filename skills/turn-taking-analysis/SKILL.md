---
name: turn-taking-analysis
description: "Quantify between-caller gaps and overlaps for adjacent vocalizations. Use when measuring the silence between one animal's call and the next caller, or counting overlaps between callers. Not for response rates after a signal (use animal-communication-analysis) or for the order of call types (use sequence-grammar-analysis) or for recorder clock offset and drift (use recorder-clock-alignment)."
license: MIT
metadata:
  category: animal-communication
  status: cross-taxon-example
  template: "1"
---

# Turn timing

Quantify between-caller gaps and overlaps for adjacent vocalizations.

## Input contract

Supply one synchronized session of onset-sorted rows containing caller, start and end seconds. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Estimate clock offsets between channels and record attribution uncertainty. Exclude duplicate detections of the same call.
2. For adjacent events from different callers, subtract the prior offset from the next onset. Keep negative gaps as overlaps.
3. Compare the gap distribution to caller-specific time shifts within sessions. Check the effect of excluding uncertain assignments.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `overlaps` equal to `1`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Nested calls can make adjacent pairs misleading. These gaps do not identify intentional responses.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
