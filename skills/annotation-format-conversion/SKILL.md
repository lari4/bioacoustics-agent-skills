---
name: annotation-format-conversion
description: "Convert Raven, Audacity or BirdNET annotation tables to one event format and flag rows that cannot be right. Use when reading a Raven selection table, an Audacity label file or a BirdNET csv result, merging annotations from several tools, or checking events against the recording duration and sample rate. Not for filtering BirdNET detections by confidence (use birdnet-analysis)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Annotation format conversion

Convert Raven, Audacity or BirdNET annotation tables to one event format and
flag rows that cannot be right.

## Input contract

Supply three keys. Each is required and may not be `null`:

- `format`: `raven` for a Raven selection table, `audacity` for an Audacity
  label file, or `birdnet` for a csv result of BirdNET-Analyzer.
- `table`: the whole content of the file as one string, with its header row,
  tabs and line ends as they are.
- `source_files`: how many recordings the table covers, a whole number of 1 or
  more. You declare it. The helper cannot see it in the table.

Optionally supply:

- `recording`: an object with any of `name`, `duration_s` and `sample_rate_hz`.
  `name` goes into the events of a table that names no file. The other two are
  the limits the events are checked against, and each must be above zero. For
  a table that covers several recordings, give the longest duration and the
  highest sample rate among them.
- `label_column`: for `raven` only, the header of the annotation column that
  holds the class of each selection. Raven has no fixed column for it. Without
  this key every `label` is `null`.

Leave an optional key out or give `null` if you do not know the value. The
outcome is then `undetermined` where a check needs it.

What is read from each format:

- `raven`: tab-separated, with the columns found by their header in any order.
  `Begin Time (s)` and `End Time (s)` are required. `Selection`, `Channel`,
  `Low Freq (Hz)`, `High Freq (Hz)`, `File Offset (s)`, the file in
  `Begin File` or else `Begin Path`, and the column named by `label_column`
  are read when present.
- `audacity`: tab-separated without a header, read by position: start, end and
  the label text if there is one. A line that starts with a backslash holds
  the low and the high frequency of the label on the line above it. A
  frequency of -1 is undefined and becomes `null`.
- `birdnet`: comma-separated, with the columns found by their header in any
  order. `Start (s)`, `End (s)`, `Scientific name`, `Confidence` and `File`
  are all required. The label is the scientific name.

An unknown `format` is malformed, and so is a `table` that is empty or blank. A
time, frequency, channel, file offset or score that is not a number written
with a decimal point is malformed, and the error names the line of the table.
A blank time is malformed. A blank frequency, channel or label is `null`.

Follow `examples/input.json`.

## Procedure

1. Find out which program wrote the table, in which version and with which
   option. BirdNET-Analyzer writes a Raven selection table by default and a
   csv result with `--rtype csv`. Pass the selection table as `raven` with
   `label_column` set to `Scientific Name`.
2. Count the recordings that the table covers and set `source_files`. For a
   Raven table over several files, add the measurements Begin File and File
   Offset in Raven and save the table again.
3. Take the duration and the sample rate from the header of the audio file,
   not from the table.
4. Read the file as text and pass it unchanged. Do not open and save it in a
   spreadsheet first.
5. Run the local check.
6. Compare the number of events with the number of selections, labels or
   detections you expect, and read `rows_collapsed` and `columns_not_carried`.
7. Resolve each finding in the source table, then convert again.

The reading rules and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `pass`. That
invented Raven table lists three selections, each once for the waveform view
and once for the spectrogram view: six rows give three events.

The output holds:

- `events`: the events, in the order of the table. Each has nine keys:
  `recording`, `start_s`, `end_s`, `low_hz`, `high_hz`, `label`, `channel`,
  `score` and `source_row`. A value that the table does not supply is `null`.
  `source_row` is the line of `table` that the event was read from, counted
  from 1 with the header and blank lines included.
- `columns_not_carried`: the columns that the helper did not read, in the order
  of the table. For `audacity` these are positions, such as `column 4`.
- `rows_collapsed`: how many Raven rows were left out because an earlier row
  shows the same selection in another view.

The two times count from the start of the recording. Where a Raven table has
`File Offset (s)`, `start_s` is that offset and `end_s` is the offset plus
`End Time (s)` less `Begin Time (s)`. `recording` is the file column of the
table if it has one, and `recording.name` otherwise. `channel` is the number
Raven wrote. `score` is the BirdNET confidence.

Raven rows that share `Selection` and `Channel` are one selection. Where the
table names a file, they must share the file as well. The first of them
becomes the event.

The three keys are `null` when the table could not be converted. The outcomes
are:

- `finding`: rows of one selection disagree in time or frequency; the start of
  an event is not before its end; an event ends after `duration_s`; or a
  frequency is above half of `sample_rate_hz`. The events are still returned.
- `undetermined`: a required column is missing; `source_files` is above 1 and
  the table does not give the file and the file offset of each row, which an
  Audacity label file never does; the table has a header row and no data rows,
  so `events` is empty; `duration_s` is not given; or `sample_rate_hz` is not
  given and an event has a frequency.
- `pass`: at least one event, and every check ran and found nothing. The
  frequency check counts only when an event has a frequency.

## Interpretation and handoff

A `pass` shows that the table could be read and that no event contradicts the
declared duration and sample rate. It does not show that the labels are right,
that the table belongs to this recording, or that `source_files` is true.

An event is ready for a helper that reads events only when its `recording` and
its `label` are not `null`. Give `recording.name` or `label_column`, or fill
them in by `source_row`.

With a `finding`, do not pass the events on. The reason names the lines.

Return the name and version of the program that wrote the table, the declared
`source_files`, duration and sample rate and where they came from, and the
whole output. Say what `columns_not_carried` held if a later step needs it.

## Related skills

- `birdnet-analysis`: when the converted events are BirdNET detections that
  still have to be filtered by confidence or checked by hand.
- `bird-vocalization-segmentation`: when there are no annotations yet and the
  call start and end times have to come from frame scores.
- `inter-annotator-agreement`: when two or more annotators labelled the same
  items and the question is how far their labels agree.
- `detector-performance-evaluation`: when the converted events are a reference
  and the detections of a detector, and the question is how many events the
  detector found.

## Gotchas

- Three rows of `references/sources.md` are marked `no`. No source read says
  which decimal separator Raven writes on a computer set to a decimal comma.
  The finding for rows of one selection that disagree, and the finding for an
  event without extent, are rules of this helper and not of a source. The
  Raven rows rest on the manual for version 1.4 and on an undated article.
- Time in a Raven table over several files counts from the start of the first
  file. Only `File Offset (s)` counts from the start of the file that holds
  the selection. Used as file times, the cumulative times are wrong by the
  summed length of all earlier files.
- Raven lists one selection once for each view. Counting rows as events counts
  each call twice with a waveform and a spectrogram view. The helper collapses
  such rows only when the table has a `Selection` column.
- The helper reads a decimal point only. A decimal comma is malformed input,
  and the error names the line. Audacity always writes a point. Replace the
  commas in the numeric columns alone, since labels and paths may hold commas.
- Raven Pro is being replaced by Raven Workbench. The reading rules here were
  checked for Raven Pro. A table from Raven Workbench may differ, and a missing
  column then shows as `undetermined`.
- Audacity point labels and Raven point selections have the same start and
  end. Both programs allow them, and the helper reports each as a finding.
  Drop them or give them an extent on purpose.
- The Raven table that BirdNET-Analyzer writes holds the score in a column
  named `Confidence`, which is not carried over. Use the csv result when the
  score matters. Its Audacity output has the score in a fourth column.
- With several recordings one duration cannot fit all. An event that passes
  may still end after its own, shorter recording.
- A selection that runs from one file into the next gets the name of the file
  it starts in and an end past the end of that file.
- A selection table has no fixed column for the class. Check the spelling of
  `label_column` against the header: a name that is not there gives
  `undetermined`.
- A byte order mark at the start of an Audacity label file makes its first
  time unreadable, and the helper reports line 1. Remove the mark. In front of
  a header row it is ignored.
