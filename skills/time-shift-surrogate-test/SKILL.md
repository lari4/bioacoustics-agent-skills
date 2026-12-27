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
`events` holds 2 to 400 objects, and the names are exactly two individuals.
Each individual has 1 to 200 songs. A song has `individual`, `start` and
`end`. A time is at most 1e10 seconds in size. `end` is after `start`. Songs
of one individual may abut and may not overlap. `seed` is a whole number from
0 to 4294967295.

`start` and `end` are the window. Leave either out, or give `null`, and it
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

1. Name the two singers and give each song a start and an end in the same
   window. Choose `method`, `statistic`, `resamples`, `seed` and `alpha`
   before you look at the p-value.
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
to 1 happens once in four for each direction, so both p-values are 1/4 and
both means are 1/4. `alpha` is 1/4. A p-value equal to `alpha` is not below
it, and 1/4 is not above 3/4. The outcome is `pass`.

The output holds:

- `method`, `statistic`, `resamples`, `seed`, `start`, `end` and `alpha`.
  An omitted `alpha` is `null`.
- `individuals`, in code-point order, each with its song count.
- `directions`, target a against reference b, then the swap. Each has
  `observed`, `expected` and `p_value`. `expected` is the mean of the
  randomized values. `p_value` is the share of those values that are greater
  than or equal to `observed`.

The outcomes are:

- `finding`: `alpha` was declared, and a direction has p strictly below
  `alpha` (the target begins during the reference more than the surrogates)
  or strictly above 1 - `alpha` (less than the surrogates).
- `undetermined`: `alpha` was not declared. Both directions are still returned.
- `pass`: `alpha` was declared and both p-values lie on the closed interval
  from `alpha` to 1 - `alpha`.

A count or a duration cannot be negative. An observed overlap of 0 is less
than or equal to every surrogate, so that p-value is 1. With any declared
`alpha` that is a finding of less overlap than chance.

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

A small p-value is more overlap than the surrogates. A p-value near 1 is
less. The paper's own study used 0.025 and 0.975. This helper does not.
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
- There is no built-in alpha. The study's 0.025 and 0.975 are not copied.
  A p-value equal to `alpha`, or equal to 1 - `alpha`, does not fail.
- An observed overlap of 0 has p-value 1 for every seed, because the
  statistic cannot be negative. That is avoidance under this rule, including
  when the surrogates are also all 0.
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
