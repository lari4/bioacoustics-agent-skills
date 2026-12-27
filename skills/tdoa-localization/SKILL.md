---
name: tdoa-localization
description: "Locate a sound source from arrival times at several sensors and check that the time differences are physically possible. Use when locating a calling animal with a hydrophone or microphone array, checking whether two arrivals can belong to one call, or asking how far sound-speed and timing error move a position. Not for offset and drift between recorder clocks (use recorder-clock-alignment)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# TDOA localization

Locate a sound source from arrival times at several sensors and check that the
time differences are physically possible. TDOA stands for time difference of
arrival.

## Input contract

Supply these five keys. All are required and none may be `null`.

- `sensors`: an object that maps each sensor name to its coordinates in metres,
  `[x, y]` for every sensor or `[x, y, z]` for every sensor, for 1 to 100
  sensors. Use one Cartesian frame, such as UTM eastings and northings, not
  latitude and longitude. A coordinate is 0, or from 1e-6 to 1e8 in size.
- `arrivals_s`: an object that maps each sensor name to the time in seconds at
  which the same call arrived there, all on one clock. Absolute timestamps such
  as epoch seconds are fine: a time is 0, or from 1e-12 to 1e10 in size. It
  must name every sensor and no other. Leave a sensor that did not record the
  call out of both objects.
- `sound_speed_m_s`: the sound speed you assume, from 1 to 100000.
- `sound_speed_uncertainty_m_s`: how far the true sound speed may be from it:
  0, or from 1e-6 to 100000, and below the sound speed.
- `timing_uncertainty_s`: how far each arrival time may be from the truth: 0,
  or from 1e-12 to 1e10. It covers the clock and the picking of the arrival.

Optionally supply `max_residual_s`, the largest acceptable residual in seconds,
which is 0, or from 1e-12 to 1e10, and `max_position_shift_m`, the largest
acceptable position shift in metres, which is 0, or from 1e-6 to 1e8. Leave a
limit out or give `null` if you have not chosen it. The outcome is then
`undetermined`. The helper has no limit of its own.

A number outside its range is malformed: the helper answers for no other. A
number that is not 0 has a smallest size because the solution divides by
differences of the inputs. Inside the ranges every comparison is exact and no
number of the output is beyond a floating-point number. An empty `sensors` is
malformed, and so are more than 100 sensors, and sensors that mix `[x, y]`
with `[x, y, z]` or have another number of coordinates. Fewer sensors than the
solution needs are well formed and give `undetermined`.

A sensor name is 1 to 1000 characters, and each of them is of one of three
kinds. The first is a character that shows. The second is a space: one of the
17 space characters of Unicode (General Category Zs), such as U+0020, the
no-break space U+00A0 and the ideographic space U+3000, and any number of
them may stand together. The third is a joiner, U+200C or U+200D, which the
spelling of Persian and Sinhala words needs. A space or a joiner stands
inside a name and at neither of its ends. Nothing else is part of a name: a
tab, a line end, a zero-width space, a soft hyphen or another control or
format character, a character that Unicode does not draw and that Python
still calls printable (the grapheme joiner U+034F, a variation selector such
as the U+FE0F of an emoji, a Hangul filler, a Khmer inherent vowel), and the
blank Braille pattern U+2800. Such a name is malformed, and so is an empty
one. The error names the first such character by its place and its code
point: `the name of a sensor: character 2 of 3, U+00AD, is no part of a
name`, and `... is no part of a name at an end of it` for a space or a joiner
at an end. The helper does not trim or repair a name. It reads a name in
Unicode normal form C, so a name written with a combining accent in one
object and as one letter in the other is one sensor. The 1000 characters and
the place in an error are counted in that form, and the output carries it.
Case counts: `H1` is not `h1`. Two names in one object that are one text in
that form are malformed. Which characters show is what the Python that runs
the helper knows; the spaces and the joiners are fixed lists.

Two names can differ and look the same: `h1` and `h1` with a joiner between
its two characters, or `north 1` with one space, with two, or with another
kind of space. Each of them alone is a sensor name. Two sensors whose names
differ only in their joiners, or in how many or which spaces stand at one
place, are malformed together: `sensor 'north  1' and 'north 1' differ only
in spaces or joiners`, with what does not show written as an escape. The
helper never counts the two as two sensors and never takes them for one.
Rename one of them.

The helper puts the sensors in the order of their arrivals. Of several with
one arrival the one with the smaller coordinates, compared in their order,
goes first, and of several at one place the one whose name sorts first by its
code points. The first sensor is the reference, against which the time
differences are taken. `residuals_s`, `impossible_pairs` and the reasons
follow that order, and a pair names its earlier sensor first. So the order of
the sensors, and of the keys of `arrivals_s`, changes nothing in the output.

The command reads the file as UTF-8. A byte order mark at its start, which
programs on Windows write, is no part of the text. The rest it reads more
strictly than JSON asks. A key that one object holds twice is malformed, and
so is a number with a decimal point or an exponent that a floating-point
number does not hold, such as `1e-400`, `1e400` or `0.10000000000000001`. The
rules are under "Helper" in `docs/skill-contract.md` of this repository.

Follow `examples/input.json`.

## Procedure

1. Put all arrival times on one clock. Check the recorder clocks against each
   other first.
2. Make sure each arrival is the same call. Match calls by their shape or their
   place in a sequence, not by the nearest time.
3. Give the sensor positions in metres in one frame. Use two dimensions only
   when the source and the sensors are close to one plane.
4. State the sound speed for the water or air of the recording, and how wrong
   it may be. State how wrong one arrival time may be.
5. Choose `max_residual_s` and `max_position_shift_m` from the accuracy the
   analysis needs, before you look at the result.
6. Run the local check.
7. Read `impossible_pairs` first. A pair listed there does not belong to one
   call from one place, or a clock or a sensor position is wrong. No position
   is solved until it is fixed.
8. Then read the residuals, and last the position with its shift.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. In that
invented example four hydrophones are 480, 1248, 1632 and 2400 m from a source
at (500, 200) m, and the sound speed is 1536 m/s.

The helper first checks every pair of sensors. Two arrivals of one call cannot
differ by more than the time sound needs between the two sensors. With the
stated uncertainties the largest possible difference is

```text
separation / (sound_speed_m_s - sound_speed_uncertainty_m_s)
    + 2 * timing_uncertainty_s
```

Then it solves the position. For each sensor other than the reference there is
one linear equation in the position and in the distance from the source to the
reference. The helper takes the least-squares solution. It needs two sensors
more than the number of dimensions: four in 2-D and five in 3-D. The pair
check and the position shift take time that grows with the square of the
number of sensors, about a second for 100 sensors, which is why more are
malformed.

The helper reads every number as the decimal that was written and makes the
pair check, the solution and the comparison with both limits in exact
fractions, so arrivals written as 0.6 and 0.8 s differ by exactly 0.2 s. A
number of up to 15 significant digits, which is epoch seconds with five
decimals, is always read so. The command refuses a longer number unless it
equals the shortest decimal that gives the same float. `analyze` called in
process takes a float for that shortest decimal.

A distance is the square root of a fraction, and the helper compares without
taking the root: it squares both sides. A residual or a shift that equals its
limit therefore never exceeds it. For the numbers that it reports, the helper
takes each root to 40 decimals of a metre, as a fraction, whatever its size,
so a residual is not a difference of two floats, which would lose its digits
where the source is far from the sensors. The residuals and the shift in the
output are those fractions rounded to twelve decimals of a second and to nine
of a metre, a tie going to the even digit. The comparison is not made on
these rounded numbers. The output holds:

- `reference_sensor`: the sensor with the earliest arrival, chosen as
  `## Input contract` says.
- `impossible_pairs`: every pair of sensors whose arrival times differ by more
  than the largest possible difference. A difference equal to it is not listed.
  `reasons` names the first 20 of these pairs and then says in one line how
  many more there are. This list holds them all. Its size grows with the
  square of the number of sensors, which is one more reason for the limit of
  100: they have at most 4950 pairs, so a name is written at most 99 times.
- `position_m`: the source position, in the frame of the sensors.
- `residuals_s`: for each sensor other than the reference, the observed arrival
  time difference to the reference less the difference that the position
  implies. Positive means the call arrived later than the position explains.
- `worst_residual_s`: the largest absolute residual. This is the quantity
  compared with `max_residual_s`.
- `largest_position_shift_m`: how far the position moves, at most, when the
  sound speed and then each arrival time is moved up and down by its
  uncertainty, one input at a time. That is two variants for the sound speed
  and two for each sensor, all with the same reference sensor. A variant whose
  system is ill-conditioned has no position: the shift is then the largest of
  the other variants, and a reason says how many of them have none. This is
  the quantity compared with `max_position_shift_m`.

A number that could not be computed is `null`. The outcomes are:

- `finding`: a pair is impossible, the worst residual exceeds `max_residual_s`,
  or the largest shift exceeds `max_position_shift_m`. With an impossible pair
  no position is returned. A shift above its limit is a finding also when
  other variants have no position.
- `undetermined`: there are too few sensors; the linear system is
  ill-conditioned, so the layout and the arrival times do not fix the position;
  the system is ill-conditioned in one or more variants with an input moved by
  its uncertainty, so the largest shift is not known, although that of the
  other variants is reported; or a limit is not declared. The system counts as
  ill-conditioned when a pivot of its normal equations is at or below 1e-12 of
  the diagonal entry it started from.
- `pass`: no pair is impossible, a position was solved in the system as given
  and in every variant, and both the worst residual and the largest shift are
  at or below their declared limits.

A reason gives seconds with nine decimals and metres with six, rounded from
the same fractions, a tie going to the even digit. A residual or a shift that
exceeds its limit by less than that prints the same number twice, and it is
still a finding. A value that exceeds its limit is never printed below it.

## Interpretation and handoff

A `pass` shows that the arrival times fit one position to within the declared
residual, and that moving the sound speed or any one arrival time by its stated
uncertainty, with the other inputs unchanged, moves that position by no more
than the declared distance. It does not show that the position is right: a wrong
sensor position, a clock offset shared by several sensors, or a second caller
can fit as well.

The shift is not a confidence region, and it is not a limit on the total error.
It moves one input at a time and leaves the sensor positions where they are.
Errors in several inputs at once can move the position further. In the worked
example the shift is 4.99 m, but a sound speed of 1544 m/s together with an
arrival at `h4` that is 0.001 s later, both within the stated uncertainties,
moves the position by 6.82 m. Report the shift as "an error in one input moves
the position by up to this much", not as a standard error.

With a `finding` for an impossible pair, go back to the arrivals of the named
sensors. With a `finding` for a residual or a shift, do not use the position to
decide which animal called.

Return the sensor positions and how they were measured, the sound speed and
both uncertainties with their reasons, the limits and why you chose them, and
the whole output. An `undetermined` outcome is a result too: an array of three
hydrophones in a plane cannot be checked this way.

## Related skills

- `recorder-clock-alignment`: when the recorder clocks have not been checked
  against each other. Do that before this skill.
- `turn-taking-analysis`: when the calls have been assigned to callers and the
  question is the gaps and overlaps between them.
- `individual-identity-control`: when positions are used to say which animal
  called, and call labels may follow the caller.

## Gotchas

- Twelve rows of `references/sources.md` are marked `no`: the slack in the
  pair check, the one-at-a-time position shift, the tolerance for an
  ill-conditioned system, the comparison of a root with a limit by squaring,
  the decimals of the output, the ranges of the numbers, the largest number of
  sensors, the order of the sensors and the reference sensor, the shift when
  a variant has no position, the form of a sensor name, the 20 pairs that the
  reasons name, and what the command refuses when it reads the file.
  Wahlberg, Møhl and Madsen (2001) was read again on 2026-12-27 only as an
  abstract: the publisher's page says "Available to Purchase". The abstract
  describes a linear error propagation, not the one-at-a-time re-solves this
  helper makes. Spiesberger and Fristrup (1990) was not opened. So the first
  three are this helper's own simple checks, not a published error analysis.
  The other nine are arithmetic and rules of this helper.
- The shift leaves out sensor position error. In the one array study whose
  abstract could be read, that error had the largest impact on the position.
- Sound speed is not one number. In sea water it is about 1500 m/s and rises by
  about 4 m/s per degree Celsius and 17 m/s per kilometre of depth. In air it
  goes from 331 m/s at 0 degrees Celsius to 343 m/s at 20 degrees. Put that
  spread into `sound_speed_uncertainty_m_s`.
- A 2-D solution is biased when the source is above or below the plane of the
  sensors. The path to a sensor is then longer than its horizontal part, and
  the solution reads the whole path as horizontal.
- Geometry is poor outside the array. In the layout of the worked example the
  same uncertainties, applied to one input at a time, move a source inside the
  array by 5 m and a source 20 km to the north by 3.3 km.
- Some layouts fix no position at all: sensors on one line in 2-D or in one
  plane in 3-D, and a source on an axis of symmetry of a four-sensor rectangle.
  The helper reports these as ill-conditioned.
- The test for an ill-conditioned system compares each column of the system
  with its own length, so an array that is thin is not caught by it. Five
  sensors spread over 9.5 km along a line and within a millimetre of it give
  a position, and uncertainties of 5 m/s and 0.0001 s move it by 6500 km.
  Only `max_position_shift_m` shows that.
- The reference is the sensor that hears the call first. A residual is a
  difference to it, so with another reference the same arrivals have other
  residuals, and with more sensors than the solution needs another position
  too. Where two sensors hear the call at nearly the same time, a small change
  of one arrival changes the reference and with it every residual.
- The same call must be found on every sensor. An arrival taken from another
  call can still give possible pairs and a position, and that position is
  wrong. Only the residuals can show it.
- A difference equal to the largest possible one is not flagged. With both
  uncertainties at 0 the comparison is exact in the decimals that were written.
  An arrival time that was computed and carries a rounding error in its last
  digit can then flag a source that lies in line with two sensors. Declare
  the real timing uncertainty.
- The residuals do not say which sensor is wrong. The solution treats the
  distance from the source to the reference as one more unknown and spreads one
  wrong arrival over every sensor. In the layout of the worked example an
  arrival that is 0.01 s late at one sensor gives residuals of one sign at all
  three sensors, negative ones when the late sensor is the farthest one.
- The linear solution does not minimize the residuals. It is exact for
  consistent arrivals. For noisy ones, OpenSoundscape uses it as the starting
  point of an optimizer that does minimize them.
