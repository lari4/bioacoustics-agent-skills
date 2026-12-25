# Choosing a workflow across taxa

All fixtures below are invented. The times, bands and thresholds illustrate data
contracts, not recommended biological defaults. Run from the repository root.

## Whales and dolphins · caller exchanges

```sh
python3 skills/turn-taking-analysis/scripts/analyze.py examples/whales.json
```

Expect gaps of −0.25 s and +0.50 s. The middle same-caller pair contributes
no switch. Correct clock drift, propagation delay and multipath before assigning
turns. With uncertain caller identity, analyze bout structure instead. For
sperm whale codas, compare within-bout transitions to constrained shuffles;
retain social-unit and encounter IDs when splitting data.

## Frogs · chorus activity

```sh
python3 skills/soundscape-analysis/scripts/analyze.py examples/frogs.json
```

West has 60 active seconds out of 180 usable seconds. East has 30 out of 60.
Compare matched temperatures, rainfall and local times. A dense chorus can
saturate a detector. Active time cannot tell us how many frogs called.

## Bats · pulse spectra

```sh
python3 skills/acoustic-feature-extraction/scripts/analyze.py examples/bats.json
```

The centroid and peak are both 40 kHz. Verify native ultrasonic bandwidth,
microphone response, alias protection and any time-expansion factor. The
example assumes native frequencies already restored. Record flight pass IDs;
pulses in one pass are correlated. Never feed an ultrasonic signal into a
bird model simply because a sample-rate conversion is available.

## Insects · pulse boundaries

```sh
python3 skills/bird-vocalization-segmentation/scripts/analyze.py examples/insects.json
```

The historical skill name uses birds. Its hysteresis logic accepts any
frame-score stream. Here it returns [0.002, 0.006) and [0.010, 0.014) seconds.
Distinguish carrier frequency from pulse rate. Validate the grid against manual
annotations and consider temperature-dependent timing.

## Birds · motifs and repertoires

```sh
python3 skills/sequence-grammar-analysis/scripts/analyze.py skills/sequence-grammar-analysis/examples/input.json
```

Three transitions are counted. There is no link between the two bouts.
Keep territory, date and individual IDs. Check whether a model can recognize
the recorder instead of the motif. Use BirdNET only for supported target classes
and validate Perch representations on the population of interest.

## Unknown taxa or weak labels

Start with recording quality, spectrograms and session-level activity.
Keep unknowns explicit. Defer caller-level, semantic and species-level claims
until there is independent evidence for the labels. For underwater recordings
keep hydrophone sensitivity and reference pressure separate from airborne
calibrations. Never pool uncalibrated digital levels across devices.
