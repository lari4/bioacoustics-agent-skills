---
name: time-shift-surrogate-test
description: "Test whether one animal begins during another's songs more often than timing surrogates. Use when comparing observed overlap with gap-preserving or gap-resampling nulls for two singers. Not for shuffling call labels inside a bout (use null-model-design)."
license: MIT
metadata:
  category: research-quality
  status: sources-pending
  template: "2"
---

# Time-shift surrogate test

Test whether one animal begins during another's songs more often than timing surrogates.

## Input contract

Supply `method`, `statistic`, `seed` and `events`. `method` is `sample-gaps`,
`keep-gaps` or `keep-song-order`. `statistic` is `count` or `duration`.
`seed` is a whole number from 0 to 4294967295.

`events` holds 2 to 400 songs in the shared event format of
`docs/skill-contract.md`. A song has `recording`, `start_s`, `end_s` and
`label`. `label` names the singer, and the labels are exactly two individuals
with 1 to 200 songs each. All songs come from one recording, because the times
count from its start: two recordings are malformed. A time is at most 1e10
seconds in size. `end_s` is after `start_s`. Songs of one individual may abut
and may not overlap. `low_hz`, `high_hz`, `score`, `channel` and `source_row`
are optional and may be `null`. They take no part in the test. One that is
given is checked: a frequency is at most 1e9 in size, a score at most 1e12,
and a channel or a row is a whole number from 0 to 1e15.

`start` and `end` are the window, in seconds from the start of the same
recording. Leave either out, or give `null`, and it
becomes the earliest onset or the latest offset in the table. A song outside
the window is malformed. `resamples` is a whole number from 1 to 5000. Leave
it out, or give `null`, to use 1000. `resamples` times the two song counts
must be at most 100000. `alpha` is a number from 1e-6 to 0.5. Leave it out,
or give `null`, and the p-values are not judged.

A further key is ignored when it is itself a name and the object does not
hold that name twice. Names are read in Unicode NFC. Two names of one kind
that differ only in spaces or joiners are malformed. The command reads the
file as UTF-8. A byte order mark at its start is no part of the text. A key
that one object holds twice is malformed, and so is a number a floating-point
number does not hold. The rules are under "Helper" in `docs/skill-contract.md`
of this repository.

Times and `alpha` are read with `Fraction` of the decimal text, so a value
the caller wrote as 0.25 is exactly 1/4. Draws use only
`random.Random(seed).random()`.

Follow `examples/input.json`.

## Procedure

1. Put the name of the singer in `label` and give each song a start and an
   end in the same recording. Choose `method`, `statistic`, `resamples`,
   `seed` and `alpha` before you look at the p-value. `alpha` must be above
   1 / (1 + `resamples`), or no p-value is judged.
2. Run the local check. It reads one JSON file and does not read audio.
3. Read both directions. The target is the singer who was randomized. The
   reference stays as observed. With a `finding`, the reasons say which
   direction fell outside `alpha`.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. The
example is invented. The window is 0 to 20. Individual a sings [0, 2] and
[3, 4]. Individual b sings [1, 5]. `method` is `keep-song-order`, `statistic`
is `count`, `resamples` is 4, `seed` is 1 and `alpha` is 0.25.

The gaps of a are the leading 0, the 1 between the songs, and the trailing
16: [0, 1, 16]. The gaps of b are the leading 1 and the trailing 15: [1, 15].
Song order and song durations stay as observed. Each replicate permutes that
singer's gaps with Fisher-Yates from the last index. An index is the integer
part of one `random()` draw times the number of items still in play. Singers
are taken in code-point order, a then b, and all four replicates of a are
drawn before b.

The index pairs, applied to a fresh copy of the observed gaps, are:

- a: (2, 0) then (1, 1); (2, 2) then (1, 0); (2, 1) then (1, 0); (2, 1) then (1, 1).
- b: (1, 0); (1, 0); (1, 1); (1, 0).

The first draw of `Random(1)` is 0.13436424411240122. Times 3 it is just
above 0.4, so the integer part is 0, and the first swap of a exchanges the
ends of [0, 1, 16]. The four gap lists are [16, 1, 0], [1, 0, 16],
[16, 0, 1] and [0, 16, 1] for a, and [15, 1], [15, 1], [1, 15] and [15, 1]
for b.

A reassembled song starts at the window start plus the gaps before it plus
the song durations before it. a's four performances are [16, 18] then
[19, 20]; [1, 3] then [3, 4]; [16, 18] then [18, 19]; and [0, 2] then
[18, 19]. b's four performances are [15, 19], [15, 19], [1, 5] and [15, 19].

A target song counts when its onset falls strictly inside a reference song.
An onset that equals the reference onset does not count: the comparison sets
the pair one way and then overwrites it the other way, and only a positive
duration is kept. Against the observed b at [1, 5], a's four counts are
0, 1, 0 and 0. The 1 is the song that starts at 3. The song that starts at 1
shares b's onset and does not count. Against the observed a, b's four counts
are 0, 0, 1 and 0. The 1 is the song that starts at 1, inside a's [0, 2].

The observed counts are both 1. a's second song starts at 3, inside b. b
starts at 1, inside a's first song. A randomized count greater than or equal
to 1 happens once in four for each direction, so both values of `p_value` are
1/4 and both means are 1/4. All four counts are less than or equal to 1, so
both values of `p_value_less` are 1. `alpha` is 1/4. A p-value equal to
`alpha` is not below it, and neither is 1. The outcome is `pass`.

The output holds:

- `method`, `statistic`, `resamples`, `seed`, `start`, `end` and `alpha`.
  An omitted `alpha` is `null`.
- `individuals`, in code-point order, each with its song count.
- `directions`, target a against reference b, then the swap. Each has
  `observed`, `expected`, `p_value` and `p_value_less`. With `count`,
  `observed` is the number of target songs that begin inside a reference song.
  With `duration` it is the seconds for which those songs overlap the
  reference. A target song that began before the reference song adds nothing,
  so 0 is not the absence of overlap: for a [0, 9] and b [1, 10] it is 0 with
  a as the target and 8 with b. `expected` is the mean of the randomized
  values, in the same unit. `p_value` is the share of those values that are
  greater than or equal to `observed`, and `p_value_less` the share that are
  less than or equal to it. A value that ties with `observed` is in both.

A reason names a singer as JSON writes text: in double quotes, with a
backslash before a double quote and before a backslash. The outcomes are:

- `finding`: the p-values were judged, and a direction has `p_value` strictly
  below `alpha` (more than the surrogates) or `p_value_less` strictly below
  `alpha` (less than the surrogates). What is more or less is the chosen
  statistic. With `count`, more or fewer songs of the target begin inside a
  reference song. With `duration`, the songs that begin there overlap the
  reference for more or fewer seconds, and their number can be the same.
- `undetermined`: `alpha` was not declared; or it is not above
  1 / (1 + `resamples`), so no p-value was judged; or every surrogate of a
  direction equals the observed value, so that direction could not be decided.
  Both directions are still returned.
- `pass`: the p-values were judged, both directions could be decided, and
  none of the four p-values is below `alpha`.

## Interpretation and handoff

A `pass` means neither direction fell outside the declared `alpha` under the
chosen null. It does not mean the overlap was intentional, and it does not
mean the animals were ignoring each other.

`sample-gaps` keeps the song durations and the total silence, and it draws
new gap lengths. `keep-gaps` also keeps each gap length and permutes them
with the songs. `keep-song-order` keeps the song order as well and permutes
only the gaps. A singer whose timing drifts through the recording is closer
to `keep-song-order`. A singer with a free gap length is closer to
`sample-gaps`.

A small `p_value` is more overlap than the surrogates. A small `p_value_less`
is less. A `p_value` near 1 alone is not less overlap: it is also what many
ties give. The paper's own study used 0.025 and 0.975. This helper does not.
Declare the `alpha` you will stand behind.

Return the method, the statistic, the seed, the resamples, both directions
and the reasons. Keep identifiable recordings and sensitive locations private.

## Related skills

- `null-model-design`: when the question is the order of labels inside a bout, which ignores the timing of the songs.
- `turn-taking-analysis`: when the question is the size of the gaps and overlaps, not a comparison with a timing surrogate.

## Gotchas

- The paper says a randomized overlap greater than observed. The function
  body of song.Simulate counts greater than or equal. This helper follows
  the function body. A surrogate that lands on the observed value counts
  toward the p-value.
- A shared onset does not count. The code flags the pair and then overwrites
  that flag when the onsets are equal, and a negative duration is dropped.
  The paper's sentence does not state the equal case.
- A p-value here is a plain share of the surrogates, as in the package, so it
  can be 0. With few surrogates that happens by chance: the observed value
  lies beyond all of them about once in 1 + `resamples` times. An `alpha` that
  is not above that share is therefore `undetermined`. The default of 1000
  resamples serves an `alpha` of 0.001 and more, and 0.05 needs at least 20.
  Just above the limit one p-value can fall below `alpha` by chance almost
  twice as often as `alpha` says, so use many more resamples than the least.
- Two directions with two tails are four comparisons with `alpha`. There is
  no correction for that, so a `finding` by chance is more frequent than
  `alpha`. Declare a smaller `alpha` when that matters.
- There is no built-in alpha. The study's 0.025 and 0.975 are not copied.
  A p-value equal to `alpha` does not fail.
- The paper reads the high end of its one p-value as avoidance. That holds
  only when ties are rare. A count takes few values, and an observed overlap
  of 0 always has `p_value` 1, so this helper counts the lower tail by itself.
  Two singers with little song in a long window overlap in no surrogate and
  not in the recording: that is `undetermined`, not avoidance.
- `label` is the singer, not the call type. The output of
  `annotation-format-conversion` can be used as it is only when the
  annotators wrote the individual in the label column. Otherwise replace the
  label by the singer, and keep one recording.
- The package also states a duty-cycle expectation, N of one singer times
  the duty cycle of the other, and a duration form that multiplies the two
  duty cycles by the window. Those are not this test. song.PhaseProfile
  returns a grid of circular shifts of a digitized performance and states
  no p-value. This helper does not turn that grid into a test.
- The package draws with R's sample and runif, and it walks singers in the
  order they first appear after a sort by onset. This helper uses
  `random.Random(seed).random()` only, and it walks singers in code-point
  order of their names. The same seed does not reproduce the R package.
  SampleGaps sorts the same uniform spacings the code describes, but the
  uniforms are these draws, not R's.
- Exactly two individuals. The package scores every pair in a larger file.
  Split that file into pairs. At most 400 songs, 200 for each singer and
  5000 resamples, and the product of the resamples and the two song counts
  is at most 100000. The output has two directions, not one row per
  surrogate.
- A song duration or a gap is an exact fraction of the decimals that were
  read. The largest window that the contract accepts is 2e10 seconds wide,
  and a duration sum uses at most 200 times 200 pieces of that width, which
  is 8e14 and still inside the integers a float holds exactly. The outcome
  compares the fractions. The printed float is the nearest float to that
  fraction.
