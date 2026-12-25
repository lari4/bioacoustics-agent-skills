---
name: context-signal-association
description: "Compare focal signal rates across behavioral contexts with unequal observation time. Use when comparing calls per minute during feeding, rest, flight or other behaviors, or when some behaviors were watched longer than others. Not for the share of recorded time with sound at each site (use soundscape-analysis) or for responses after a signal in matched windows (use animal-communication-analysis)."
license: MIT
metadata:
  category: animal-communication
  status: checked
  template: "1"
---

# Context rates

Compare focal signal rates across behavioral contexts with unequal observation time.

## Input contract

Use context, event count and usable seconds per row. Include observed zero-count windows. Use the field names and nesting in [the example](examples/input.json).
Confirm units and data provenance before starting. If required observations are missing,
request them or return a plan. Never substitute example values for study data.

## Procedure

1. Define contexts independently of audio labels. Blind annotators to call identity where possible.
2. Pool exposure within contexts and calculate calls per minute. Include a separate row for each valid observation window.
3. Repeat within animal and time of day. For inference use an exposure offset and account for overdispersion and repeated animals.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper.
Replace the example path with a prepared JSON file for actual analysis.

```sh
python3 scripts/analyze.py examples/input.json
```

The [worked result](examples/output.json) has `per_minute` equal to `{"flight":4,"rest":0}`.
Check that field before adapting the example. Read [the calculation](scripts/analyze.py)
when the data use different conventions. This helper implements the numerical or
structural check only. Complete the other steps separately.

## Interpretation and handoff

Rates pooled over different individuals can reverse within-animal patterns. Unknown context needs a separate sensitivity analysis.

Return the input provenance, independent unit, settings, result with units where
applicable, exclusions and limitations. Distinguish observed results from proposed
follow-up checks. Keep identifiable recordings and sensitive locations private.
