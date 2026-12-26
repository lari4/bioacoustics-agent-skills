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
  `[x, y]` for every sensor or `[x, y, z]` for every sensor. Use one Cartesian
  frame, such as UTM eastings and northings, not latitude and longitude.
- `arrivals_s`: an object that maps each sensor name to the time in seconds at
  which the same call arrived there, all on one clock. Absolute timestamps such
  as epoch seconds are fine. It must name every sensor and no other. Leave a
  sensor that did not record the call out of both objects.
- `sound_speed_m_s`: the sound speed you assume, above zero.
- `sound_speed_uncertainty_m_s`: how far the true sound speed may be from it, at
  least 0 and below the sound speed.
- `timing_uncertainty_s`: how far each arrival time may be from the truth, at
  least 0. It covers the clock and the picking of the arrival.

Optionally supply `max_residual_s`, the largest acceptable residual in seconds,
and `max_position_shift_m`, the largest acceptable position shift in metres.
Leave a limit out or give `null` if you have not chosen it. The outcome is then
`undetermined`. The helper has no limit of its own. A negative limit is
malformed.

An empty `sensors` is malformed, and so are sensors that mix `[x, y]` with
`[x, y, z]` or have another number of coordinates. Numbers so extreme that a
result, or a number in a reason, is beyond the largest floating-point number
are malformed too, such as a sound speed next to zero. Fewer sensors than the solution needs are well formed and give
`undetermined`. The first sensor listed is the reference: time differences are
taken against it.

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
more than the number of dimensions: four in 2-D and five in 3-D.

The helper reads every number as the decimal that was written and makes the
pair check, the solution and the comparison with both limits in exact
fractions, so arrivals written as 0.6 and 0.8 s differ by exactly 0.2 s. This
holds for a number of up to 15 significant digits, which is epoch seconds with
five decimals. A longer number is read as the shortest decimal that gives the
same float.

A distance is the square root of a fraction, and the helper compares without
taking the root: it squares both sides. A residual or a shift that equals its
limit therefore never exceeds it. For the numbers that it reports, the helper
takes each root to 50 significant digits, as a fraction, so a residual is not
a difference of two floats, which would lose its digits where the source is
far from the sensors. The residuals and the shift in the output are those
fractions rounded to twelve decimals of a second and to nine of a metre, a
tie going to the even digit. The comparison is not made on these rounded
numbers. The output holds:

- `reference_sensor`: the first sensor listed.
- `impossible_pairs`: every pair of sensors whose arrival times differ by more
  than the largest possible difference. A difference equal to it is not listed.
- `position_m`: the source position, in the frame of the sensors.
- `residuals_s`: for each sensor other than the reference, the observed arrival
  time difference to the reference less the difference that the position
  implies. Positive means the call arrived later than the position explains.
- `worst_residual_s`: the largest absolute residual. This is the quantity
  compared with `max_residual_s`.
- `largest_position_shift_m`: how far the position moves, at most, when the
  sound speed and then each arrival time is moved up and down by its
  uncertainty, one input at a time. This is the quantity compared with
  `max_position_shift_m`.

A number that could not be computed is `null`. The outcomes are:

- `finding`: a pair is impossible, the worst residual exceeds `max_residual_s`,
  or the largest shift exceeds `max_position_shift_m`. With an impossible pair
  no position is returned.
- `undetermined`: there are too few sensors; the linear system is
  ill-conditioned, so the layout and the arrival times do not fix the position;
  the system becomes ill-conditioned when an input is moved by its uncertainty,
  so no shift can be given; or a limit is not declared. The system counts as
  ill-conditioned when a pivot of its normal equations is at or below 1e-12 of
  the diagonal entry it started from.
- `pass`: no pair is impossible, a position was solved, and both the worst
  residual and the largest shift are at or below their declared limits.

A reason gives seconds with nine decimals and metres with six, rounded from
the same fractions, a tie going to the even digit. A residual or a shift that
exceeds its limit by less than that prints the same number twice, and it is
still a finding. A value that exceeds its limit is never printed below it.

## Interpretation and handoff

A `pass` shows that the arrival times fit one position to within the declared
residual, and that the stated errors in sound speed and timing move that
position by no more than the declared distance. It does not show that the
position is right: a wrong sensor position, a clock offset shared by several
sensors, or a second caller can fit as well.

The shift is not a confidence region. It moves one input at a time and leaves
the sensor positions where they are. Report it as "the position moves by up to
this much", not as a standard error.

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

- Five rows of `references/sources.md` are marked `no`: the slack in the pair
  check, the one-at-a-time position shift, the tolerance for an
  ill-conditioned system, the comparison of a root with a limit by squaring,
  and the decimals of the output. Wahlberg, Møhl and Madsen (2001) could be
  read only as an abstract, and Spiesberger and Fristrup (1990) could not be
  opened. So the first three are this helper's own simple checks, not a
  published error analysis. The last two are arithmetic of this helper.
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
  same uncertainties move a source inside the array by 5 m and a source 20 km
  to the north by 3.3 km.
- Some layouts fix no position at all: sensors on one line in 2-D or in one
  plane in 3-D, and a source on an axis of symmetry of a four-sensor rectangle.
  The helper reports these as ill-conditioned.
- The same call must be found on every sensor. An arrival taken from another
  call can still give possible pairs and a position, and that position is
  wrong. Only the residuals can show it.
- A difference equal to the largest possible one is not flagged. With both
  uncertainties at 0 the comparison is exact in the decimals that were written.
  An arrival time that was computed and carries a rounding error in its last
  digit can then flag a source that lies in line with two sensors, and so can
  epoch seconds with more than five decimals, which a float does not hold.
  Declare the real timing uncertainty.
- The residuals do not say which sensor is wrong. The solution treats the
  distance from the source to the reference as one more unknown and spreads one
  wrong arrival over every sensor. In the layout of the worked example an
  arrival that is 0.01 s late at one sensor gives residuals of one sign at all
  three sensors, negative ones when the late sensor is the last listed.
- The linear solution does not minimize the residuals. It is exact for
  consistent arrivals. For noisy ones, OpenSoundscape uses it as the starting
  point of an optimizer that does minimize them.
