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

## Recorder arrays · clocks and positions before turns

The gaps above assume one clock and known callers. With a hydrophone array, or
with microphones around a frog pond or a bird territory, check both first.

```sh
python3 skills/recorder-clock-alignment/scripts/analyze.py skills/recorder-clock-alignment/examples/input.json
python3 skills/tdoa-localization/scripts/analyze.py skills/tdoa-localization/examples/input.json
python3 skills/turn-taking-analysis/scripts/analyze.py examples/whales.json
```

Each command runs an invented example of its own. The helpers do not pass data
to each other, so carry the numbers across yourself.

1. Clocks. Expect `pass`: the second clock is 3 s ahead at the first sync event
   and gains 50 parts per million. That drift alone reaches 0.25 s after
   5000 s, the size of the overlap in step 3. Move every time to the reference
   clock before step 2.
2. Positions. Expect `pass`: four hydrophones place the source at (500, 200) m,
   and the stated errors in sound speed and timing move it by about 5 m. Leave
   the 3 s of step 1 in the arrival at any one hydrophone and the outcome is
   `finding`: two arrivals differ by more than the time sound needs between
   their hydrophones, and no position is solved.
3. Turns. Expect gaps of −0.25 s and +0.50 s, as above.

The source is 480 m from the first hydrophone, so the call left 0.3125 s
before it arrived there. Take the travel time off each call before comparing
callers at different distances. A position is not a name: saying which animal
called needs the positions of the animals from another data stream. An
`undetermined` outcome is not a pass. Fewer than three sync events, or three
hydrophones in a plane, cannot be checked this way, so do not go on as if they
had been. Sound speed changes with temperature, and in water with depth: put
that spread into its uncertainty.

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

## Birds · call types before a test of those types

Clusters of unlabeled calls are not yet call types. A test of a difference
between them is not independent of the clustering when it reuses the same
records. Score the clusters, and count the shared records, before reporting
the types.

```sh
python3 skills/unsupervised-unit-discovery/scripts/analyze.py skills/unsupervised-unit-discovery/examples/input.json
python3 skills/cluster-validation-indices/scripts/analyze.py skills/cluster-validation-indices/examples/input.json
python3 skills/circular-analysis-audit/scripts/analyze.py skills/circular-analysis-audit/examples/input.json
```

Each command runs an invented example of its own. The helpers do not pass data
to each other, so carry the numbers across yourself.

1. Types. Expect assignments 0, 0, 1 and 1, and 2 iterations. The centers are
   (0, 0.5) and (9, 8.5). A cluster here is a candidate type.
2. Scores. Expect `finding`: 6 items in 2 clusters, and the second partition
   also has 2 clusters. The silhouette of a is 0.625 and the silhouette of c
   is 0.25. Each cluster holds 3 items. The silhouette 0.513889 is below
   min_silhouette 0.600000, and the adjusted Rand index 0.324324 is below
   min_adjusted_rand 0.500000. Do not report the clusters as separated past
   those limits.
3. Records. Expect `finding`: 3 steps, 1 test and 8 records. The test
   evaluation shares 2 of 3 records with the selection clustering, share
   0.666667, above max_shared_share 0.000000. It shares 0 records with
   threshold, and that share is 0.0. A share of 0.0 with one selection does
   not make the test independent of the other.

The items scored above are not the rows that were clustered, and the records
are not those items. Run each check on the study's own files. Disjoint
records from the same individual are still not independent.

## Unknown taxa or weak labels

Start with recording quality, spectrograms and session-level activity.
Keep unknowns explicit. Defer caller-level, semantic and species-level claims
until there is independent evidence for the labels. For underwater recordings
keep hydrophone sensitivity and reference pressure separate from airborne
calibrations. Never pool uncalibrated digital levels across devices.
