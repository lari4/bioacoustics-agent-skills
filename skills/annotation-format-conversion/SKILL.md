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
- `source_files`: how many recordings the table covers, a whole number from 1
  to 1e15. You declare it: a table need not name its files, and a recording
  without an annotation is in no row. The helper compares it with the
  recordings that the rows are of.

Optionally supply:

- `recording`: an object with any of `name`, `duration_s` and `sample_rate_hz`.
  `name` is the recording of every row that names no file, and is text that
  is not blank. The other two are the limits the events are checked against:
  `duration_s` is above 0 and at most 1e10, and `sample_rate_hz` is above 0
  and at most 1e9. For a table that covers several recordings, give the
  longest duration and the highest sample rate among them.
- `label_column`: for `raven` only, the header of the annotation column that
  holds the class of each selection. Raven has no fixed column for it. Without
  this key every `label` is `null`. The other two formats do not read it. It
  must be text that is not blank in every format: a blank text is malformed,
  and is not read as a key that was left out.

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
  are all required. The label is the scientific name. A field in double
  quotes may hold commas, line ends and quotes written twice, so one row may
  run over several lines of the table. A field is in quotes from its first
  character to its last, or it holds no quote. A line end is part of a field
  only inside such quotes.

An unknown `format` is malformed, and so is a `table` that is blank. A time,
frequency, channel, file offset or score that is not a number written with a
decimal point is malformed, and the error names the line of the table. A
number is written in the digits 0 to 9, with a sign, a decimal point and an
exponent if it has one: the digits of another script, such as Arabic-Indic
ones, are malformed, and so is an underscore between digits, and a number
written in more than 1000 characters. In a csv result a quote that is not
closed is malformed, and so is text between a closing quote and the next
comma, and a quote in a field that does not start with one, also after a
space; the error names the line on which that row starts. A blank time, file
offset or score is malformed, and so is a blank `recording.name` or
`label_column`. In a Raven table a blank frequency or channel is `null`. A
blank label is `null` in every format. In an Audacity frequency line a blank
frequency is malformed: write -1 for an undefined one.

Each number has a range. A number outside it is malformed, and the error
names the line, the column and the range:

| Number | Range |
| --- | --- |
| A time: `Begin Time (s)`, `End Time (s)`, `File Offset (s)`, the start and the end of a label, `Start (s)`, `End (s)` | 0, or from 1e-300 s to 1e10 s in size |
| A frequency: `Low Freq (Hz)`, `High Freq (Hz)`, the two of a frequency line | 0, or from 1e-300 Hz to 1e9 Hz in size |
| `Confidence` | 0, or from 1e-300 to 1e12 in size |
| `Channel` | a whole number from 0 to 1e15, as it is written: 1.00000000000000001 is not one |
| `source_files` | a whole number from 1 to 1e15 |
| `recording.duration_s` | above 0 and at most 1e10 |
| `recording.sample_rate_hz` | above 0 and at most 1e9 |

The size is the number without its sign: a start of -5 s is inside its
range, and is a finding. The largest time, 1e10 s, holds a time in seconds
since 1970 until the year 2286. The helper only compares and adds its
numbers, so a very small one does no harm, and a classifier can write a
score such as 1e-38. The smallest size, 1e-300, is there because the events
hold floats: the float of a number of that size or more is never 0, and a
float holds a cell such as 1e-400 as 0, although the cell is not zero. The
two limits are only compared, and have no smallest size. Inside these
ranges no sum goes beyond a float:
the largest is a file offset plus an end time less a begin time, 3e10 s in
size.

A line of the table ends at a line feed, at a carriage return, or at the two
together, and nowhere else. A cell is read from its first character that
shows to its last: white space and other characters that do not show are
not part of it at its ends, and are part of it between them. A header row
that ends in a separator has no column after it: the header ends at its last
cell that is not blank.

A line is blank, and is not a row, when it holds no separator, no quote and
no character that shows. A line of tabs only in a Raven table or a label
file, a line of commas only in a csv result, and a line of a csv result that
holds `""` are rows of blank cells. A blank time is malformed, so such a row
is malformed input. A row that is shorter than the header has blank cells
from its end on.

How text is compared:

- A text is blank when no character of it shows. White space of every kind,
  control characters and format characters do not show: a no-break space, a
  zero-width space and a byte order mark are examples. That holds for a
  cell, a line, `table`, `label_column` and `recording.name`. White space is
  what Unicode counts as such, not the space and the tab alone.
- A byte order mark at the start of `table` is dropped, in each format.
- A header cell is compared with the column names above and with
  `label_column` in one form: characters that do not show are left out, a
  run of white space is one space, the ends have none, and the text is in
  the Unicode form NFC. `label_column` is put in the same form. Case counts:
  `begin time (s)` is not `Begin Time (s)`.
- A column that is not read, and whose name has the letters and digits of a
  column that is read, in another case, with other spaces or with other
  punctuation, is not left out in silence: the table is not converted, and
  the reason names both. Letters are compared there without case and
  without width, after the Unicode form NFKC and case folding.
- A name is compared from its first character that shows to its last, like
  every cell, and in NFC. A name is a cell of `Begin File`, `Begin Path` or
  `File`, a cell of `Selection`, `recording.name`, and a label where two
  rows of one selection are compared. Nothing else is folded: case counts,
  and so does a character that does not show between the two ends of a
  name. An event holds the cell as it is written between those two ends,
  and `recording.name` as you gave it.

The recording of a row is found by one rule. The count of recordings, the
rows that are taken for one selection, the need for `File Offset (s)` and the
`recording` of each event all follow from it. It is the first of these that
the row has:

1. the cell of `Begin File` in a Raven table, or of `File` in a csv result;
2. in a Raven table, the `Begin File` cell of a row that has the same
   `Begin Path` and a `Begin File` cell that is not blank. Where such rows
   give the path two names, which is a finding, it is the name that sorts
   first, and not the one of the row that stands first;
3. the cell of `Begin Path`;
4. `recording.name`, or `null` when you did not give it. The rows that reach
   this step name no file, and are of one recording.

A column that the table does not have is a column of blank cells, so every
line of an Audacity label file is of the recording of step 4. The number of
recordings is the number of different recordings among the rows, the one of
step 4 included.

The outcome does not depend on the order of the rows, and neither does the
number of events or of rows collapsed. Every number of a row is read before
the row is compared with another one, so a cell that is not a number is
malformed wherever its row stands. In an Audacity label file a frequency
line belongs to the label line above it, and the two move together. The
events stand in the order of the table, and where rows of one selection
disagree, which is a finding, the event is the first of them.

Follow `examples/input.json`.

## Procedure

1. Find out which program wrote the table, in which version and with which
   option. BirdNET-Analyzer writes a Raven selection table by default and a
   csv result with `--rtype csv`. Pass the selection table as `raven` with
   `label_column` set to `Scientific Name`. That holds for version 3.0.0. The
   table of version 2.4.0 has `Common Name` and `Species Code` and no
   `Scientific Name`, so name one of those two.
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
  from 1 with the header and blank lines included. For a row of a csv result
  that runs over several lines it is the first of them.
- `columns_not_carried`: the columns that no key of an event comes from, in
  the order of the table, each in the form in which a header cell is
  compared. For `audacity` these are positions, such as `column 4`, counted
  on label lines and on frequency lines alike: both are read up to their
  third cell. `Begin Path` is one of them where the table has `Begin File`
  as well, although a row with a blank `Begin File` cell may take its
  recording from it.
- `rows_collapsed`: how many Raven rows were left out because an earlier row
  shows the same selection in another view.

The two times count from the start of the recording. Where a Raven table has
`File Offset (s)`, `start_s` is that offset and `end_s` is the offset plus
`End Time (s)` less `Begin Time (s)`. That sum is made exactly, on the digits
that the three cells hold, and then turned into a float. `recording` is the
recording of the row by the rule in the input contract, and `null` only for a
row that names no file when you gave no `recording.name`. `channel` is the
whole number Raven wrote. `score` is the BirdNET confidence.

Every number of a cell is read as the decimal that it writes, with all of
its digits. `duration_s` and `sample_rate_hz` are read as the
decimals you wrote. That holds for up to 15 significant digits, and a longer
one is read as the shortest decimal that gives the same float. Every check
below and every comparison of two rows is made on those decimals, so two
cells that differ only in digits that a float does not hold are still two
numbers, and an end that equals `duration_s` is not past it. The events hold
the floats nearest to the cells, and a reason shows those floats rounded,
seconds to nine decimals and hertz to six. One check is made on the floats:
the start of an event is before its end only when its `start_s` is below its
`end_s`.

Raven rows that share `Selection`, `Channel` and the recording are one
selection. `Selection` is compared as a name, so 1 and 1.0 are two
selections there, and a row with a blank `Selection` is never taken for
another view. The first row of a selection becomes the event. The others are
compared with it in the two times, the file offset, the two frequencies and,
when `label_column` is given, the label. Two cells that write one number,
such as 1 and 1.0, agree, and so do two labels that are one name.

The three keys are `null` when the table could not be converted. No row of
such a table is read, in whatever order its rows stand: a cell that is not a
number, a number outside its range, a cell after the last column and every
finding of a row show only when the table is converted again. The outcomes
are:

- `finding`, with the events still returned, for one of these:
  - rows of one selection disagree in a time, the file offset, a frequency
    or the label;
  - a Raven table has both `Begin File` and `Begin Path`, and one name in
    `Begin File` stands with more than one path: two files of one name would
    become one recording. Or one path stands with more than one name: one
    file would become two recordings. Only rows that hold both cells are
    compared: a blank cell is neither a name nor a path. The reason names
    the first row of two of the paths, or of two of the names;
  - a row of a Raven table or of a csv result has a cell that is not blank
    after the last column of the header;
  - an event starts before 0 s, or its start is not before its end. Two
    times that are read as one float count as equal here;
  - an event ends after `duration_s`;
  - a frequency is below 0 Hz, the low frequency is above the high one, or a
    frequency is above half of `sample_rate_hz`;
  - the rows are of more recordings than `source_files`.
- `undetermined`, for one of these:
  - a required column is missing, or the header holds one of the columns
    listed in the input contract more than once, `Begin Path` included when
    the table has `Begin File`. The table is not converted;
  - the header holds a column that is not read and that is named like one
    that is, but for its case, its spaces or its punctuation. The table is
    not converted;
  - `source_files` is above 1 and a Raven table does not have `Begin File`
    or `Begin Path`, and `File Offset (s)`, as columns, or the table is an
    Audacity label file, which names no file. The table is not converted. A
    csv result needs no file offset: its times count from the start of the
    file named in each row;
  - the rows of a Raven table are of more than one recording and it has no
    `File Offset (s)`, whatever `source_files` says. The table is not
    converted;
  - the table has a header row and no data rows, so `events` is empty;
  - `duration_s` is not given;
  - `sample_rate_hz` is not given and an event has a frequency.
- `pass`: at least one event, and every check ran and found nothing. The
  frequency check counts only when an event has a frequency.

A reason gives seconds with nine decimals and hertz with six, so a time or
a duration below half of 1e-9 s shows as 0.000000000 there, and a frequency
or a sample rate below half of 1e-6 Hz as 0.000000. The event holds its
float. An error for a cell shows the cell from its first character that
shows to its last.

## Interpretation and handoff

A `pass` shows that the table could be read and that no event contradicts the
declared duration and sample rate. It does not show that the labels are right,
that the table belongs to this recording, or that `source_files` is true: the
helper can only count the recordings that the rows name.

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

- Nineteen rows of `references/sources.md` are marked `no`. No source read
  says which decimal separator Raven writes on a computer set to a decimal
  comma. The other eighteen are rules of this helper and not of a source: the
  findings for rows of one selection that disagree, for one file name with
  several paths, for one path with several file names, for a row with a cell
  after the last column of the header, for an event without extent, for a
  start before 0 s, for a frequency below 0 Hz, for a low frequency above
  the high one and for more recordings than `source_files`, the refusal of a
  header that holds a column twice, the refusal of a number in the digits of
  another script or of more than 1000 characters, the reading of a header
  that ends in a separator, which lines count as blank, the range of each
  number, the rule for the recording of a row, which text is blank and the
  form in which a header cell is compared, the refusal of a column that is
  named like one that is read, and the form in which names are compared. The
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
- A row with a blank file cell is of the recording that `recording.name`
  names, or of one recording without a name. Beside rows that name a file
  that is one recording more, unless `recording.name` is that file: a Raven
  table without `File Offset (s)` is then not converted, and where the
  recordings are more than `source_files` that is a finding. Fill in the
  cells, or give the name of the file as `recording.name` when every row
  that names none is of it.
- A number outside its range is malformed. A time in milliseconds since
  1970 is above 1e10: convert it to seconds first. A sample rate above
  1e9 Hz is refused as well, and so is a cell such as 1e-400, which a float
  holds as 0.
- A spreadsheet that saves a table may write rows of tabs or of commas only
  under the last row. Each is a row of blank cells and is malformed input,
  and the error names its line. Delete those lines.
- A Raven table whose rows are of two recordings and that has no
  `File Offset (s)` is not converted, also with `source_files` set to 1. Its
  times count from the start of the first file. Add the measurement File
  Offset in Raven and save the table again.
- `recording` is the cell of `Begin File` where a row of a Raven table has
  one, and that cell is a name without its folder. Recordings in two
  folders may share a name. The helper sees that only where the table has
  `Begin Path` as well. Without it, check the names yourself before you match
  events by `recording`.
- A line end inside a quoted field of a csv result is part of that field, so
  one quote that is not closed takes in every line up to the next quote. The
  helper then reports the row as malformed or reads a long cell. Look at the
  line that the error names and at the quotes before it.
- A csv result with a quote inside a field that is not in quotes is malformed,
  such as a file named `a "x".wav` that was written as it is. The helper
  cannot tell such a field from one whose opening quote follows a space, and
  that one would take in the next lines. Put the field in quotes and write
  each quote inside it twice.
- A tab inside a cell of a Raven table, or a comma in a cell of a csv result
  that is not in quotes, moves every later cell of that row one column on. The
  helper reports the row when a cell then stands after the last column of the
  header, and it still reads the event from the moved cells. Where a moved
  cell is not a number in a column of numbers, the input is malformed instead.
  Correct the row in the source table.
- A selection table has no fixed column for the class. Check the spelling of
  `label_column` against the header: a name that is not there gives
  `undetermined`, and so does a name in another case.
- The helper reads a column only under its name as the input contract writes
  it. A table from another program or a hand-made one may write
  `begin time (s)` or `Low Freq(Hz)`: the table is then not converted, and
  the reason names the column and the name that is read. Rename the column.
- A character that does not show counts inside a name and inside a number,
  and not at their ends. A zero-width space between the letters of `a.wav`
  in one row makes it another recording than `a.wav`, and one between the
  digits of a time makes the time malformed.
- Two file names that differ in case are two recordings, as on a file system
  that tells them apart.
- An Audacity label file lists a position in `columns_not_carried` for every
  cell after the third of its longest line, so a line with many tabs gives a
  long list.
