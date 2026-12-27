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
  to 1e15. It may be written as a float, such as 1.0, which is how pandas
  writes a column that holds a null: it is read as the whole number 1. A
  number such as 1.5 is malformed. You declare it: a table need not name its
  files, and a recording without an annotation is in no row. The helper
  compares it with the recordings that the rows are of.

Optionally supply:

- `recording`: an object with any of `name`, `duration_s` and `sample_rate_hz`.
  `name` is the recording of every row of a table that has no file column. It
  is a name, as "How text is read" below says, and a table that names its
  files does not read it. The other two are the limits the events are checked
  against: `duration_s` is above 0 and at most 1e10, and `sample_rate_hz` is
  above 0 and at most 1e9. For a table that covers several recordings, give
  the longest duration and the highest sample rate among them.
- `label_column`: for `raven` only, the header of the annotation column that
  holds the class of each selection. Raven has no fixed column for it. Without
  this key every `label` is `null`. The other two formats do not read it. It
  must be a name in every format: a text that is blank or is no name is
  malformed, and is not read as a key that was left out.

Leave an optional key out or give `null` if you do not know the value. The
outcome is then `undetermined` where a check needs it.

What is read from each format:

- `raven`: tab-separated, with the columns found by their header in any order.
  `Begin Time (s)` and `End Time (s)` are required. `Selection`, `Channel`,
  `Low Freq (Hz)`, `High Freq (Hz)`, `File Offset (s)`, `Begin File`,
  `Begin Path` and the column named by `label_column` are read when present.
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
  only inside such quotes, and only a column that is not read can hold one:
  it is no part of a number or of a name.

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
| `source_files` | a whole number from 1 to 1e15, also written as a float such as 1.0 |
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
together, and nowhere else. A cell is read without the white space at its
ends. A header row that ends in a separator has no column after it: the
header ends at its last cell that is not blank.

A line is blank, and is not a row, when it holds no separator, no quote and
white space at most. A line of tabs only in a Raven table or a label file, a
line of commas only in a csv result, and a line of a csv result that holds
`""` are rows of blank cells. Such a row has a blank time, which is
malformed input. In a table with a file column it has a blank file cell as
well, and the table is then not converted, before its times are read. A row
that is shorter than the header has blank cells from its end on.

How text is read:

- White space is what Unicode counts as such, the characters that
  `str.strip()` of Python removes: a space, a tab and a no-break space are
  white space, and a zero-width space, a joiner and a byte order mark are
  not. A text is blank when it is empty or holds white space only. That
  holds for a cell, a line, `table`, `label_column` and `recording.name`.
- A byte order mark at the start of `table` is dropped, in each format.
  Anywhere else it is a character like any other, and no part of a number
  or of a name.
- A name is a text of 1 to 1000 characters, each of one of three kinds: a
  character that shows, a space, or a joiner. These are names: a header
  cell, a cell of `Begin File`, `Begin Path`, `File` or `Selection`, a
  label, `label_column` and `recording.name`. The path of a file is a name
  like any other: it becomes the `recording` of events, and the helper that
  reads them applies the same rule.
- A character shows when `str.isprintable()` says so in the Python that
  runs the helper, but for the characters that Unicode does not draw and
  that Python still calls printable (the grapheme joiner U+034F, the
  variation selectors, the Hangul fillers and the Khmer inherent vowels) and
  the blank Braille pattern U+2800.
- A space is one of the 17 space characters of Unicode: U+0020, the no-break
  space U+00A0, U+1680, U+2000 to U+200A, U+202F, U+205F and the ideographic
  space U+3000, which a Japanese keyboard types. Any number of them may
  stand together: `rec  01.wav`, with two spaces, is a name.
- A joiner is U+200C or U+200D. Persian, Sinhala and Malayalam words are
  spelled with them.
- A space or a joiner stands inside a name and not at either of its ends.
  Nothing else is part of a name: a tab, a line end, a zero-width space, a
  soft hyphen, a byte order mark, a mark of direction and every other
  control or format character, a variation selector, a character for
  private use, and a character that Unicode added after that Python was
  made.
- A text that is not blank and is no name, where a name is read, is
  malformed input. The error names the first character that is no part of
  the name, by its place and its code point: `row 2: File: character 7 of
  14, U+00AD, is no part of a name`, and `... is no part of a name at an end
  of it` for a joiner at an end. The place is counted from 1 in the name as
  it is read: in NFC, and for a cell without the white space at its ends.
  The helper does not repair the name: with a zero-width space taken out of
  a file name in one table and left in by another program, one recording
  would be two.
- A name is read in the Unicode form NFC, and its 1000 characters are
  counted in that form. That form is what is compared, counted and written:
  `recording`, `label` and `columns_not_carried` hold it. Nothing else is
  folded, and no space or joiner is taken out. Case counts: `begin time (s)`
  is not `Begin Time (s)`, and `A.wav` is not `a.wav`.
- A cell becomes a name without the white space at its ends. `label_column`
  and `recording.name` are not cells: with white space at an end they are
  malformed.
- Two names can differ and look the same: a joiner between two Latin
  letters does not show, and two spaces, or two kinds of space, look like
  one in a table. The look of a name is the name without its joiners and
  with each run of spaces as one U+0020, in NFC. Two cells of one file
  column (`Begin File`, `Begin Path`, `File`) that differ and have one look
  are malformed input, and so are two labels and two `Selection` cells: the
  helper neither counts them as two nor takes them for one. The error shows
  both, the first by code points first: `Begin File 'rec  01.wav' and
  'rec 01.wav' differ only in spaces or joiners`. Write the name one way in
  the source table. The file cells are compared before the recordings are
  counted, in every table whose header is in order. The labels and the
  `Selection` cells are compared in a table that is converted, with those of
  the rows that are collapsed. Names of two kinds are not compared with each
  other, and neither are header cells.
- A column that is not read, and whose name has the letters and digits of a
  column that is read, in another case, with other spaces or with other
  punctuation, is not left out in silence: the table is not converted, and
  the reason names both. Letters are compared there without case and
  without width, after the Unicode form NFKC and case folding.

The recording of a row is found by one rule, and the helper does not guess
it. A file column is `Begin File` or `Begin Path` in a Raven table and `File`
in a csv result.

- A table without a file column is of one recording: `recording.name`, or
  `null` when you did not give it. Every Audacity label file is such a table.
- A table with a file column names a file in every row, in each file column
  that it has. Where a Raven table has both `Begin File` and `Begin Path`,
  each name stands with one path and each path with one name. The recording
  of a row is then its `Begin File` cell, or its `Begin Path` cell where the
  table has no `Begin File`, or its `File` cell.
- Any other table is not converted: one with a blank file cell, with one
  name beside two paths, or with one path beside two names. The helper takes
  no name from another row, from a path or from `recording.name`.

The count of recordings, the rows that are taken for one selection, the need
for `File Offset (s)` and the `recording` of each event all follow from that
rule. The number of recordings is the number of different recordings among
the rows.

The outcome does not depend on the order of the rows, and neither does the
number of events or of rows collapsed. Every cell of a row is read before
the row is compared with another one, so a cell that is malformed is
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
  the order of the table, each by its name as it is read. A column without a
  name, under a blank header cell that is not the last, is listed as an
  empty text. For `audacity` these are positions, such as `column 4`, counted
  on label lines and on frequency lines alike: both are read up to their
  third cell. `Begin Path` is one of them where the table has `Begin File`
  as well: it is compared with the names and not carried.
- `rows_collapsed`: how many Raven rows were left out because an earlier row
  shows the same selection in another view.

The two times count from the start of the recording. Where a Raven table has
`File Offset (s)`, `start_s` is that offset and `end_s` is the offset plus
`End Time (s)` less `Begin Time (s)`. That sum is made exactly, on the digits
that the three cells hold, and then turned into a float. `recording` is the
recording of the row by the rule in the input contract, and `null` only
where the table has no file column and you gave no `recording.name`.
`channel` is the whole number Raven wrote. `score` is the BirdNET confidence.

Every number of a cell is read as the decimal that it writes, with all of
its digits. `duration_s` and `sample_rate_hz` are read as the decimals you
wrote: the command refuses a number of the input that a float does not give
back as it is written, and a file in which one object holds a key twice
(docs/skill-contract.md, "Helper"). It reads a file that starts with a byte
order mark, which programs on Windows write, as it reads one without. A
number of at most 15 significant digits that is 1e-307 or more in size is
never refused for that. Called from Python with a
float, `analyze` reads the shortest decimal that gives that float. Every
check below and every comparison of two rows is made on those decimals, so
two cells that differ only in digits that a float does not hold are still
two numbers, and an end that equals `duration_s` is not past it. The events hold the floats nearest to the cells, and a reason
shows those floats rounded, seconds to nine decimals and hertz to six. One
check is made on the floats: the start of an event is before its end only
when its `start_s` is below its `end_s`.

Raven rows that share `Selection`, `Channel` and the recording are one
selection. `Selection` is compared as a name, so 1 and 1.0 are two
selections there, and a row with a blank `Selection` is never taken for
another view. Two `Selection` cells that differ only in spaces or joiners
are malformed input, wherever in the table they stand. The first row of a
selection becomes the event. The others are
compared with it in the two times, the file offset, the two frequencies and,
when `label_column` is given, the label. Two cells that write one number,
such as 1 and 1.0, agree, and so do two labels that are one name.

The three keys are `null` when the table could not be converted. Of such a
table the helper reads the header, and the cells of the file columns where
the header is in order, and nothing else, in whatever order its rows stand.
A header cell or a file cell that is no name is malformed input there too.
Two file cells of one column that look alike are malformed input there
too. A cell that is not a number, a number outside its range, a label that
is no name, two labels or two `Selection` cells that look alike, a cell
after the last column and every finding of a row show only when the table
is converted again. The outcomes are:

- `finding`, with the events still returned, for one of these:
  - a row of a Raven table or of a csv result has a cell that is not blank
    after the last column of the header;
  - rows of one selection disagree in a time, the file offset, a frequency
    or the label;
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
  - a table with a file column has a row with a blank cell in it. The table
    is not converted. The reason names the column and the first such row,
    and says in how many more rows the cell is blank;
  - a Raven table has both `Begin File` and `Begin Path`, and one name
    stands with more than one path: two files of one name would become one
    recording. Or one path stands with more than one name: one file would
    become two recordings. The table is not converted. The reason names the
    first two rows that show it, once for each of the two columns;
  - the rows of a Raven table are of more than one recording and it has no
    `File Offset (s)`, whatever `source_files` says. The table is not
    converted;
  - the table has a header row and no data rows, so `events` is empty;
  - `duration_s` is not given;
  - `sample_rate_hz` is not given and an event has a frequency.
- `pass`: at least one event, and every check ran and found nothing. The
  frequency check counts only when an event has a frequency.

`reasons` lists the first 20 findings of each kind, and then one line for
each kind that has more, which says how many: `5 more rows that end past
the duration are not listed`. So 20 findings of one kind do not hide a
finding of another. The findings of rows, which are all the findings above
but the last one, are of eight kinds, named in those lines as:

- `rows with a cell after the last column`;
- `selections whose rows disagree`;
- `rows that start before the recording`;
- `rows whose start is not before the end`;
- `rows that end past the duration`;
- `rows with a frequency below zero`;
- `rows with the low frequency above the high one`;
- `rows with a frequency above half the sample rate`.

The findings stand in this order: the rows with a cell after the last
column, the selections that disagree, then the findings of each event in
the order of the table. The lines that count stand after them, in the
order in which their kinds first stand among the findings, and the finding
on `source_files` after those. The ninth kind is `columns named like one
that is read`, in a table that is not converted: 20 of those columns are
listed, and one line counts the rest. The outcome and the events cover
every row.

A reason gives seconds with nine decimals and hertz with six, so a time or
a duration below half of 1e-9 s in size shows as 0.000000000 there, with
its sign, and a frequency or a sample rate below half of 1e-6 Hz in size as
0.000000. The event holds its float. An error for a number shows the cell without the white space at its
ends, which has 1000 characters at most. An error for a text that is no
name shows none of the text: it gives the place and the code point of one
character, or says that the text has more than 1000 characters. An error
for two names that look alike shows both, of 1000 characters each at most.
A character that does not show is written in an error as Python writes it,
such as `\u200b`. An error for `format` does not show the value.

## Interpretation and handoff

A `pass` shows that the table could be read and that no event contradicts the
declared duration and sample rate. It does not show that the labels are right,
that the table belongs to this recording, or that `source_files` is true: the
helper can only count the recordings that the rows name.

An event is ready for a helper that reads events only when its `recording` and
its `label` are not `null`. Give `recording.name` or `label_column`, or fill
them in by `source_row`. Both are names in the form of "How text is read", so
two events of one recording hold the same text.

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
  comma. The other eighteen are rules of this helper and not of a source:
  the findings for rows of one selection that disagree, for a row with a
  cell after the last column of the header, for an event without extent, for
  a start before 0 s, for a frequency below 0 Hz, for a low frequency above
  the high one and for more recordings than `source_files`, the refusal of a
  header that holds a column twice, the refusal of a number in the digits of
  another script or of more than 1000 characters, the reading of a header
  that ends in a separator, which lines count as blank, the range of each
  number, the rule for the recording of a row, which text is blank and what
  white space is, what a name is, the form it is read in and the refusal of
  two names that look alike, the refusal of a column that is named like one
  that is read, the 20 reasons of one kind that are listed, and what the
  command refuses when it reads the file. The
  Raven rows rest on the manual for version 1.4
  and on an undated article.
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
- A table with a file column and one blank cell in it is not converted,
  whatever `recording.name` says: the helper cannot know which file that row
  is of. Fill in the cell in the source table. `recording.name` is read only
  for a table without a file column, and is not compared with the names in
  one that has them.
- A number outside its range is malformed. A time in milliseconds since
  1970 is above 1e10: convert it to seconds first. A sample rate above
  1e9 Hz is refused as well, and so is a cell such as 1e-400, which a float
  holds as 0.
- A spreadsheet that saves a table may write rows of tabs or of commas only
  under the last row. Each is a row of blank cells. It is malformed input,
  and the error names its line, or in a table with a file column the table
  is not converted, and the reason names the line. Delete those lines.
- A Raven table whose rows are of two recordings and that has no
  `File Offset (s)` is not converted, also with `source_files` set to 1. Its
  times count from the start of the first file. Add the measurement File
  Offset in Raven and save the table again.
- `recording` is the cell of `Begin File` where a Raven table has that
  column, and that cell is a name without its folder. Recordings in two
  folders may share a name. The helper sees that only where the table has
  `Begin Path` as well, and then does not convert the table. Without it,
  check the names yourself before you match events by `recording`.
- A table with `Begin Path` and no `Begin File` gives the path as
  `recording`, and a csv result gives what its `File` column holds. The
  helper does not look inside a name, so the events of one recording from
  two tables may hold a name in one and a path in the other. Make them alike
  before you match events by `recording`.
- A line end inside a quoted field of a csv result is part of that field, so
  one quote that is not closed takes in every line up to the next quote. The
  helper then reports the row as malformed, or reads a long cell in a column
  that is not read and fewer rows than the file has. Look at the line that
  the error names and at the quotes before it, and compare the number of
  events with the number of detections.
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
- A character that is no part of a name is no part of a number either,
  wherever it stands. A zero-width space or a soft hyphen in a file name, a
  variation selector after a sign in a label, and a byte order mark that is
  not the first character of the table each make the input malformed. The
  error names the line and the column, and for a name the place of the
  character and its code point. Remove the character in the source table.
  White space at the ends of a cell is not part of the cell.
- A no-break space, an ideographic space, two spaces in a row and a joiner
  inside a name are part of it, and the events hold them. A file name with
  one space and the same name with two are then two names with one look,
  and a table that holds both, as recordings or as labels, is malformed:
  the error shows both. Decide which is meant and write it one way. The
  helper looks for such a pair in each file column of a table whose header
  is in order, and among the labels and the `Selection` cells of a table
  that is converted.
- A label or a file name of more than 1000 characters is malformed, and so
  is a header cell of that length.
- Which characters show depends on the Python that runs the helper. A
  letter or a sign that Unicode added after that version of Python was made
  does not show there, and a name that holds it is malformed. The spaces
  and the joiners are fixed lists, the same in every Python.
- Two file names that differ in case are two recordings, as on a file system
  that tells them apart.
- An Audacity label file lists a position in `columns_not_carried` for every
  cell after the third of its longest line, so a line with many tabs gives a
  long list.
