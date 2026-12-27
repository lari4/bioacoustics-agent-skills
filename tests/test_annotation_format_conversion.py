"""Tests for the annotation-format-conversion skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import csv
import io
import itertools
import json
import math
import random
import re
import sys
import tracemalloc
import unicodedata
from pathlib import Path

from test_input_checks import (
    EVENT_KEYS,
    REAL_NAMES,
    InputCheckTests,
    example_input,
    example_output,
    fault_text,
    first_fault,
    load,
    look_of,
    run,
)


class AnnotationFormatConversionTests(InputCheckTests):
    """Annotation tables of three programs turned into the shared event format.

    Every expected event is read off an invented table by hand. A value is the
    cell it was copied from. Only the end of an event in a table that covers
    several files is computed: the file offset plus the end less the begin.
    The line numbers in reasons and error texts, and the number of rows
    collapsed, are counted by hand on the table of the test. Its lines are
    numbered from 1: a header row is line 1, and a label file has no header.
    """

    NAME = "annotation-format-conversion"
    OUTPUT_KEYS = "outcome reasons events columns_not_carried rows_collapsed".split()
    RECORDING = {"name": "meadow-01.wav", "duration_s": 60, "sample_rate_hz": 48000}
    HEADER = (
        "Selection",
        "View",
        "Channel",
        "Begin Time (s)",
        "End Time (s)",
        "Low Freq (Hz)",
        "High Freq (Hz)",
        "Delta Time (s)",
        "Call type",
    )
    # The worked example: three selections, each listed once for the waveform
    # view and once for the spectrogram view. The table lines are numbered from
    # 1 and the header is line 1, so the selections start on lines 2, 4 and 6.
    SELECTIONS = (
        ("1", "1", "1.25", "1.75", "2000.0", "6000.0", "0.5", "song"),
        ("2", "1", "4.5", "5.0", "1500.0", "4500.0", "0.5", "call"),
        ("3", "1", "8.0", "9.5", "3000.0", "8000.0", "1.5", "song"),
    )
    TIMES = ("Begin Time (s)", "End Time (s)")
    BIRDNET_HEADER = "Start (s),End (s),Scientific name,Common name,Confidence,File"
    # One detection of a csv result, on line 2 under the header.
    DETECTION = "\n0.0,3.0,Parus major,Great Tit,0.5,a.wav\n"

    @staticmethod
    def tsv(*rows):
        """Return rows of cells as tab-separated lines."""
        return "".join("\t".join(row) + "\n" for row in rows)

    def table(self):
        """Return the selection table of the worked example."""
        rows = [self.HEADER]
        for selection, *rest in self.SELECTIONS:
            for view in ("Waveform 1", "Spectrogram 1"):
                rows.append((selection, view, *rest))
        return self.tsv(*rows)

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "format": "raven",
            "table": self.table(),
            "source_files": 1,
            "label_column": "Call type",
            "recording": dict(self.RECORDING),
        }
        data.update(changes)
        return data

    def convert(self, fmt, table, **changes):
        """Convert a table of one recording without a label column."""
        data = {"format": fmt, "table": table, "source_files": 1}
        data["recording"] = dict(self.RECORDING)
        data.update(changes)
        return run(self.NAME, **data)

    @staticmethod
    def event(
        row,
        start,
        end,
        low=None,
        high=None,
        label=None,
        score=None,
        recording="meadow-01.wav",
        channel=None,
    ):
        """Return an event read from a line of a table, with null where unsaid."""
        values = (recording, start, end, low, high, label, channel, score, row)
        return dict(zip(EVENT_KEYS, values))

    def assert_events(self, output, events, not_carried=(), collapsed=0):
        """Check the events, the columns left out and the rows collapsed.

        By hand: a table that lists each selection once has no row to collapse,
        which is the default here.
        """
        self.assert_form(output)
        self.assertEqual(output["events"], events)
        for event in output["events"]:
            self.assertEqual(list(event), list(EVENT_KEYS))
            # A channel is a whole number, written as 1 and not as 1.0.
            self.assertIn(type(event["channel"]), (int, type(None)))
        self.assertEqual(output["columns_not_carried"], list(not_carried))
        self.assertEqual(output["rows_collapsed"], collapsed)

    def assert_not_read(self, output, *reasons):
        """Check an output for a table that could not be converted."""
        self.assert_outcome(output, "undetermined", *reasons)
        for key in self.OUTPUT_KEYS[2:]:
            self.assertIsNone(output[key])

    def example_events(self):
        # By hand: the first row of each selection, with its line number. The
        # second row of each, three rows in all, is the same selection in the
        # other view.
        return [
            self.event(2, 1.25, 1.75, 2000.0, 6000.0, "song", channel=1),
            self.event(4, 4.5, 5.0, 1500.0, 4500.0, "call", channel=1),
            self.event(6, 8.0, 9.5, 3000.0, 8000.0, "song", channel=1),
        ]

    def test_worked_example(self):
        data = example_input(self.NAME)
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "pass")
        # View is never read. Delta Time is a measurement with no event key.
        self.assert_events(
            output, self.example_events(), ["View", "Delta Time (s)"], collapsed=3
        )
        # The committed output was written from the same reading of the table.
        self.assertEqual(example_output(self.NAME), output)

    def test_raven_columns_in_a_shuffled_order(self):
        # The same table with its columns reversed, so that the label and a
        # measurement stand to the left of the times. The events do not change.
        rows = [line.split("\t") for line in self.table().splitlines()]
        table = self.tsv(*(row[::-1] for row in rows))
        self.assertTrue(table.startswith("Call type\tDelta Time (s)\tHigh Freq (Hz)"))
        output = run(self.NAME, **self.case(table=table))
        self.assert_outcome(output, "pass")
        self.assert_events(
            output, self.example_events(), ["Delta Time (s)", "View"], collapsed=3
        )

    def test_raven_table_without_frequencies(self):
        # The two columns a selection table cannot do without. No event has a
        # frequency, so the sample rate is not needed for a pass.
        table = self.tsv(self.TIMES, ("1.25", "1.75"), ("4.5", "5"))
        expected = [self.event(2, 1.25, 1.75), self.event(3, 4.5, 5.0)]
        for label, recording in [
            ("no sample rate", {"name": "meadow-01.wav", "duration_s": 60}),
            ("a null sample rate", dict(self.RECORDING, sample_rate_hz=None)),
        ]:
            with self.subTest(label):
                output = self.convert("raven", table, recording=recording)
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected)

    def test_raven_label_column_is_optional(self):
        # Without label_column, or with null, the labels are null and the
        # annotation column is among those not carried over.
        for label, data in [
            ("absent", {"table": self.table()}),
            ("null", {"table": self.table(), "label_column": None}),
        ]:
            with self.subTest(label):
                output = self.convert("raven", **data)
                self.assert_outcome(output, "pass")
                self.assertEqual({e["label"] for e in output["events"]}, {None})
                not_carried = ["View", "Delta Time (s)", "Call type"]
                self.assertEqual(output["columns_not_carried"], not_carried)

    def test_raven_blank_cells_and_blank_lines(self):
        # A blank frequency, channel or label cell is null. A blank line is not
        # a row, and it still counts in the line numbers: the second selection
        # is on line 4. Windows line ends change nothing.
        header = ("Selection", "Channel", *self.TIMES)
        header += ("Low Freq (Hz)", "High Freq (Hz)", "Call type")
        first = ("1", "", "1.25", "1.75", "", "6000", "")
        table = self.tsv(header, first, (), ("2", "2", "4.5", "5"))
        expected = [
            self.event(2, 1.25, 1.75, None, 6000.0),
            self.event(4, 4.5, 5.0, channel=2),
        ]
        for label, text in [("unix", table), ("windows", table.replace("\n", "\r\n"))]:
            with self.subTest(label):
                output = self.convert("raven", text, label_column="Call type")
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected)

    def test_a_line_with_a_separator_or_a_quote_is_a_row(self):
        # A line is blank, and no row, when it holds no separator, no quote
        # and white space at most. By hand: the header is line 1, the first
        # detection line 2, the line under test line 3 and the second
        # detection line 4. A row of blank cells of a csv result names no
        # file, so the table is not converted: File is blank in line 3 and
        # in no other row.
        second = "3.0,6.0,Parus major,Great Tit,0.5,a.wav\n"
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
            self.event(4, 3.0, 6.0, None, None, "Parus major", 0.5, "a.wav"),
        ]
        blank_row = "File is blank in row 3 and in 0 more rows"
        bad_quote = "^row 3: a quote is not closed, or stands in a field"
        for line, wrong in [
            ("", None),
            ("   ", None),
            (" \t ", None),  # A tab is no separator in a csv result.
            ('""', blank_row),
            ('" "', blank_row),
            (",", blank_row),
            (",,,,,", blank_row),
            (" , ", blank_row),
            ('"",""', blank_row),
            (' ""', bad_quote),
            ('"" ', bad_quote),
        ]:
            with self.subTest(format="birdnet", line=line):
                table = self.BIRDNET_HEADER + self.DETECTION + line + "\n" + second
                if wrong is None:
                    output = self.convert("birdnet", table)
                    self.assert_outcome(output, "pass")
                    self.assert_events(output, expected, ["Common name"])
                elif wrong == blank_row:
                    output = self.convert("birdnet", table)
                    self.assert_not_read(output)
                    self.assertEqual(output["reasons"], [blank_row])
                else:
                    with self.assertRaisesRegex(ValueError, wrong):
                        self.convert("birdnet", table)
        # The same at the end of a table that has no line end after it, and
        # with Windows line ends.
        for table in (
            self.BIRDNET_HEADER + self.DETECTION + '""',
            (self.BIRDNET_HEADER + self.DETECTION + '""\n').replace("\n", "\r\n"),
        ):
            with self.subTest(table=table):
                output = self.convert("birdnet", table)
                self.assert_not_read(output)
                self.assertEqual(output["reasons"], [blank_row])
        # By hand: a first line of spaces is no row, so the header is line 2
        # and the detection line 3. A first line that holds "" is the header
        # row, and it names none of the five columns.
        table = self.BIRDNET_HEADER + self.DETECTION
        output = self.convert("birdnet", "  \n" + table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [dict(expected[0], source_row=3)], ["Common name"])
        output = self.convert("birdnet", '""\n' + table)
        columns = ("Start (s)", "End (s)", "Confidence", "File", "Scientific name")
        self.assert_not_read(output, *(f"missing column {c!r}" for c in columns))
        self.assertEqual(len(output["reasons"]), 5)
        # A Raven table and a label file: a tab is the separator, so a line
        # of tabs is a row of blank cells. A blank time is malformed, and
        # the error names the line and shows the cell, which is empty: a
        # cell is read without the white space at its ends. By hand: the
        # line under test is line 3 of each table, and the row after it
        # line 4.
        raven = self.tsv(self.TIMES, ("1", "2")) + "{}\n" + self.tsv(("3", "4"))
        labels = "1\t2\tsong\n\n{}\n3\t4\tcall\n"
        raven_events = [self.event(2, 1.0, 2.0), self.event(4, 3.0, 4.0)]
        label_events = [
            self.event(1, 1.0, 2.0, label="song"),
            self.event(4, 3.0, 4.0, label="call"),
        ]
        for line, row in [
            ("", False),
            ("  ", False),
            ("\x0c", False),  # A form feed is white space, and no line end.
            ("\t", True),
            ("\t\t\t", True),
            (" \t ", True),
        ]:
            for fmt, table, events, wrong in [
                ("raven", raven, raven_events, "Begin Time \\(s\\) is not a number"),
                ("audacity", labels, label_events, "a time is not a number"),
            ]:
                with self.subTest(format=fmt, line=line):
                    if row:
                        wrong = f"^row 3: {wrong}: ''$"
                        with self.assertRaisesRegex(ValueError, wrong):
                            self.convert(fmt, table.format(line))
                    else:
                        output = self.convert(fmt, table.format(line))
                        self.assert_outcome(output, "pass")
                        self.assert_events(output, events)
        # By hand: a first line of tabs is the header row of a Raven table,
        # and it names neither of the two columns that are required.
        output = self.convert("raven", "\t\t\n" + self.tsv(self.TIMES, ("1", "2")))
        self.assert_not_read(output, *(f"missing column {c!r}" for c in self.TIMES))

    def test_a_short_row_takes_no_memory_for_the_columns_it_lacks(self):
        # By construction: a header of 1000 columns after those that are
        # read, and 1000 rows that stop before them. The table has about
        # 17000 characters. Filled up to the header, the rows would hold a
        # million cells, which takes 8 MB for the references alone. As they
        # are, 1000 rows of two or five cells and 1000 events of nine keys
        # take well under 4 MB: about 1 MB was measured, and the limit here
        # leaves room for another interpreter. By hand: each event is the
        # row it was read from, the frequency column that the short Raven
        # row lacks gives null, and the 1000 columns are not carried over.
        spare = [f"c{k}" for k in range(1000)]
        raven = self.tsv((*self.TIMES, "Low Freq (Hz)", *spare), *[("1", "2")] * 1000)
        birdnet = "Start (s),End (s),Scientific name,Confidence,File"
        birdnet = ",".join((birdnet, *spare))
        birdnet += "\n" + "0,3,Parus major,0.5,a.wav\n" * 1000
        detection = self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")
        for fmt, table, first in [
            ("raven", raven, self.event(2, 1.0, 2.0)),
            ("birdnet", birdnet, detection),
        ]:
            with self.subTest(format=fmt):
                self.assertLess(len(table), 40000)
                tracemalloc.start()
                try:
                    output = self.convert(fmt, table)
                    peak = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                self.assertLess(peak, 4_000_000)
                self.assert_outcome(output, "pass")
                expected = [dict(first, source_row=2 + k) for k in range(1000)]
                self.assert_events(output, expected, spare)

    def test_byte_order_mark(self):
        # At the start of a table the mark is dropped in each format, so the
        # first column of a header and the first time of a label file are
        # still read. Anywhere else it is a character of the cell it is in,
        # and one that does not show: no number and no name holds it.
        output = run(self.NAME, **self.case(table="\ufeff" + self.table()))
        self.assert_outcome(output, "pass")
        self.assert_events(
            output, self.example_events(), ["View", "Delta Time (s)"], collapsed=3
        )
        table = "\ufeff" + self.BIRDNET_HEADER + self.DETECTION
        self.assert_outcome(self.convert("birdnet", table), "pass")
        # The same header with each name in quotes: the mark stands before
        # the first quote, and the first column is still found.
        quoted = ",".join(f'"{name}"' for name in self.BIRDNET_HEADER.split(","))
        output = self.convert("birdnet", "\ufeff" + quoted + self.DETECTION)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])
        # By hand: the label of line 1 starts at 1 s and ends at 2 s.
        output = self.convert("audacity", "\ufeff1\t2\tsong\n")
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(1, 1.0, 2.0, label="song")])
        # By hand: a mark in front of line 2, at an end of the start time or
        # inside the end time of line 1, is part of a cell that is then not
        # a number. In the label of line 1 it is the third of the five
        # characters of a text that is then no name.
        for table, wrong in [
            ("1\t2\tsong\n\ufeff3\t4\tcall\n", "row 2: a time is not a number: "),
            ("1\t2\ufeff\tsong\n", "row 1: a time is not a number: "),
            ("1\t2\ufeff5\tsong\n", "row 1: a time is not a number: "),
            (
                "1\t2\tso\ufeffng\n",
                "row 1: the label: character 3 of 5, U+FEFF, is no part of a name",
            ),
            ("\ufeff\ufeff1\t2\tsong\n", "row 1: a time is not a number: "),
        ]:
            with self.subTest(table=table):
                with self.assertRaisesRegex(ValueError, "^" + re.escape(wrong)):
                    self.convert("audacity", table)
        # A table that holds the mark and nothing else is blank.
        for fmt in ("raven", "audacity", "birdnet"):
            with self.subTest(format=fmt):
                with self.assertRaisesRegex(ValueError, "^table must be a string"):
                    self.convert(fmt, "\ufeff \n")

    def test_raven_rows_of_another_channel_are_not_collapsed(self):
        # Selection 1 is listed for two views on each of two channels: four
        # rows, two events, two rows collapsed.
        rows = [
            ("1", "Waveform 1", "1", "1.25", "1.75"),
            ("1", "Waveform 1", "2", "1.25", "1.75"),
            ("1", "Spectrogram 1", "1", "1.25", "1.75"),
            ("1", "Spectrogram 1", "2", "1.25", "1.75"),
        ]
        header = ("Selection", "View", "Channel", *self.TIMES)
        output = self.convert("raven", self.tsv(header, *rows))
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 1.25, 1.75, channel=1),
            self.event(3, 1.25, 1.75, channel=2),
        ]
        self.assert_events(output, expected, ["View"], collapsed=2)

    def test_raven_rows_without_a_selection_number_are_not_collapsed(self):
        # Without a Selection column nothing says that two rows are one
        # selection, so each row is an event.
        table = self.tsv(self.TIMES, ("1.25", "1.75"), ("1.25", "1.75"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 1.25, 1.75), self.event(3, 1.25, 1.75)]
        self.assert_events(output, expected)

    def test_raven_table_of_several_files(self):
        # A table over two files of 3600 s each. Begin Time counts from the
        # start of the first file and File Offset from the start of the file
        # that holds the selection. By hand: the first event keeps 10.25 to 11.
        # The second starts at its offset 1.5 and lasts 3603 - 3601.5 = 1.5 s,
        # so it ends at 3.
        header = ("Selection", "View", "Channel", *self.TIMES)
        rows = [
            ("1", "Spectrogram 1", "1", "10.25", "11", "a.wav", "10.25"),
            ("2", "Spectrogram 1", "1", "3601.5", "3603", "b.wav", "1.5"),
        ]
        recording = {"duration_s": 3600, "sample_rate_hz": 48000}
        for column in ("Begin File", "Begin Path"):
            with self.subTest(column):
                table = self.tsv((*header, column, "File Offset (s)"), *rows)
                output = self.convert(
                    "raven", table, source_files=2, recording=recording
                )
                self.assert_outcome(output, "pass")
                expected = [
                    self.event(2, 10.25, 11.0, channel=1, recording="a.wav"),
                    self.event(3, 1.5, 3.0, channel=1, recording="b.wav"),
                ]
                self.assert_events(output, expected, ["View"])

    def test_raven_table_written_by_birdnet(self):
        # The columns of the selection table that BirdNET-Analyzer 3.0.0
        # writes, over two files of 60 s. By hand: the detection in the second
        # file starts at its offset 3 and lasts 66 - 63 = 3 s, so it ends at 6.
        header = ("Selection", *self.TIMES, "Common Name", "Scientific Name")
        header += ("Species Code", "Confidence", "View", "Channel", "File Offset (s)")
        header += ("Low Freq (Hz)", "High Freq (Hz)", "Begin Path")
        name = ("Great Tit", "Parus major", "code-a", "0.9123", "Spectrogram 1", "1")
        table = self.tsv(
            header,
            ("1", "0.0", "3.0", *name, "0.0", "0", "15000", "/data/a.wav"),
            ("2", "63.0", "66.0", *name, "3.0", "0", "15000", "/data/b.wav"),
        )
        output = self.convert(
            "raven", table, source_files=2, label_column="Scientific Name"
        )
        self.assert_outcome(output, "pass")
        tit = "Parus major"
        expected = [
            self.event(2, 0.0, 3.0, 0.0, 15000.0, tit, None, "/data/a.wav", 1),
            self.event(3, 3.0, 6.0, 0.0, 15000.0, tit, None, "/data/b.wav", 1),
        ]
        not_carried = ["Common Name", "Species Code", "Confidence", "View"]
        self.assert_events(output, expected, not_carried)

    def test_raven_selection_numbers_restart_in_each_file(self):
        # Two tables joined into one: selection 1 of a.wav and selection 1 of
        # b.wav are two selections, not two views of one.
        table = self.tsv(
            ("Selection", *self.TIMES, "Begin File", "File Offset (s)"),
            ("1", "10.25", "11", "a.wav", "10.25"),
            ("1", "3601.5", "3603", "b.wav", "1.5"),
        )
        output = self.convert("raven", table, source_files=2)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["rows_collapsed"], 0)
        files = [event["recording"] for event in output["events"]]
        self.assertEqual(files, ["a.wav", "b.wav"])

    def test_birdnet_columns_in_a_shuffled_order(self):
        # A csv result with its columns in another order, one more column, and
        # a quoted common name that holds a comma. The score and the file of
        # each row go into the event; a detection has no frequency, so the
        # null sample rate does not stand in the way of a pass.
        table = (
            "week,File,Confidence,Common name,End (s),Scientific name,Start (s)\n"
            'x,a.wav,0.9123,"Tit, Great",3.0,Parus major,0.0\n'
            "x,b.wav,0.25,Blue Tit,9.0,Cyanistes caeruleus,6.0\n"
        )
        recording = {"duration_s": 60, "sample_rate_hz": None}
        output = self.convert("birdnet", table, source_files=2, recording=recording)
        self.assert_outcome(output, "pass")
        blue = "Cyanistes caeruleus"
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.9123, "a.wav"),
            self.event(3, 6.0, 9.0, None, None, blue, 0.25, "b.wav"),
        ]
        self.assert_events(output, expected, ["week", "Common name"])

    def test_birdnet_columns_in_the_documented_order(self):
        output = self.convert("birdnet", self.BIRDNET_HEADER + self.DETECTION)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])

    def test_birdnet_field_in_quotes(self):
        # By hand: a field in double quotes may hold a line end, a comma and a
        # doubled quote. The common name of the first detection holds a line
        # end and four commas, so that detection takes lines 2 and 3, and the
        # next one starts on line 4. Read line by line, line 3 would be a
        # detection of its own, from 4 to 6 s in a file named b.wav". The
        # column is not read, so what it holds is not checked.
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end=end):
                first = f"Tit{end}4,6,call,0.8,b.wav"
                table = (
                    f"{self.BIRDNET_HEADER}{end}"
                    f'1,2,Parus major,"{first}",0.9,"a, b.wav"{end}'
                    f'7,8,Parus major,Great Tit,0.25,"the ""old"" one.wav"{end}'
                )
                output = self.convert("birdnet", table, source_files=2)
                self.assert_outcome(output, "pass")
                second = 'the "old" one.wav'
                expected = [
                    self.event(2, 1.0, 2.0, None, None, "Parus major", 0.9, "a, b.wav"),
                    self.event(4, 7.0, 8.0, None, None, "Parus major", 0.25, second),
                ]
                self.assert_events(output, expected, ["Common name"])
                # A line end inside the file or the name of a detection is
                # no part of a name: malformed, on line 2. By hand: it is
                # the second character of the cell, which has an `a`, the
                # line end of one or two characters and a `b`.
                for column in ("File", "Scientific name"):
                    cells = {"File": "a.wav", "Scientific name": "Parus major"}
                    cells[column] = f'"a{end}b"'
                    row = f"1,2,{cells['Scientific name']},x,0.9,{cells['File']}"
                    wrong = f"^row 2: {column}: character 2 of {len(end) + 2}, "
                    wrong += f"U\\+{ord(end[0]):04X}, is no part of a name$"
                    with self.assertRaisesRegex(ValueError, wrong):
                        self.convert("birdnet", f"{self.BIRDNET_HEADER}\n{row}\n")
        # A blank line is no detection, and the lines after it keep their
        # numbers: the detection is on line 4.
        output = self.convert("birdnet", self.BIRDNET_HEADER + "\n\n" + self.DETECTION)
        expected = [self.event(4, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])

    def test_malformed_birdnet_quotes_name_the_row(self):
        # By hand: the header is on line 1 and a good detection on line 2. The
        # bad one starts on line 3, and the error names that line also when
        # the reader meets the fault further down.
        for label, bad in [
            (
                "a quote that is not closed",
                '3.0,6.0,Parus major,Great Tit,0.5,"a.wav\n',
            ),
            (
                "a quote that is not closed, with lines after it",
                '3.0,6.0,Parus major,"Great Tit,0.5,a.wav\n6.0,9.0,x,y,0.5,a.wav\n',
            ),
            (
                "text after a closing quote",
                '3.0,6.0,Parus major,"Great" Tit,0.5,a.wav\n',
            ),
        ]:
            with self.subTest(label):
                table = self.BIRDNET_HEADER + self.DETECTION + bad
                with self.assertRaisesRegex(ValueError, "^row 3: "):
                    self.convert("birdnet", table)

    def test_birdnet_quote_outside_a_field_in_quotes(self):
        # By hand: the header is on line 1, and the row with the quote starts
        # on line 2. A field is in quotes from its first character to its
        # last, or it holds no quote (RFC 4180). In each table below a quote
        # stands elsewhere. Read as plain text, the quote after the space
        # would end its field at the line end, and line 3 would be a
        # detection of its own, from 4 to 6 s in a file named b.wav".
        row = "1,3,Parus major,Great Tit,0.9,"
        for label, file in [
            ("a space before the opening quote", ' "a.wav\n4,6,call,x,0.8,b.wav"'),
            ("a tab before the opening quote", '\t"a.wav\n4,6,call,x,0.8,b.wav"'),
            ("a quote inside a plain field", 'a"b.wav'),
            ("a quote at the end of a plain field", 'a.wav"'),
            ("a space after the closing quote", '"a.wav" '),
            ("a lone quote", '"'),
        ]:
            with self.subTest(label):
                table = f"{self.BIRDNET_HEADER}\n{row}{file}\n"
                wrong = "^row 2: a quote is not closed, or stands in a field"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("birdnet", table, source_files=2)
        # The header row is read in the same way.
        table = self.BIRDNET_HEADER.replace("File", ' "File"') + self.DETECTION
        with self.assertRaisesRegex(ValueError, "^row 1: a quote is not closed"):
            self.convert("birdnet", table)
        # By hand: without a quote a line end ends the row, whatever stands
        # around it, so these are two detections, on lines 2 and 3.
        table = f"{self.BIRDNET_HEADER}\n{row} a.wav \n4,6,call,x,0.8, b.wav\n"
        output = self.convert("birdnet", table, source_files=2)
        expected = [
            self.event(2, 1.0, 3.0, None, None, "Parus major", 0.9, "a.wav"),
            self.event(3, 4.0, 6.0, None, None, "call", 0.8, "b.wav"),
        ]
        self.assert_events(output, expected, ["Common name"])
        # A field in quotes may be empty, and a quote written twice inside
        # quotes is one quote. By hand: the label is blank, so it is null.
        table = f'{self.BIRDNET_HEADER}\n1,3,"",Great Tit,0.9,"a ""b"".wav"\n'
        output = self.convert("birdnet", table)
        expected = [self.event(2, 1.0, 3.0, None, None, None, 0.9, 'a "b".wav')]
        self.assert_events(output, expected, ["Common name"])

    def test_birdnet_reads_what_a_csv_writer_writes(self):
        # Independent calculation: the csv writer of Python writes the rows,
        # and puts a field in quotes where it holds a comma, a quote or a
        # line end, or puts every field in quotes. The helper must give back
        # the fields that were written and the line each row starts on.
        # That line is counted here: one line for each row before it and
        # one for each line end inside the fields of those rows, where a
        # carriage return with a line feed after it is one line end. A line
        # end can stand in the common name only, which is not read: in a
        # label or a file it does not show, which is malformed. The label
        # and the file are joined of pieces without a space at an end, so
        # each is a name as it is written.
        rng = random.Random(20261226)
        pieces = ["a", "b c", ",", '"', '""', "é", ";", "'"]
        ends = ["\n", "\r\n", "\r", " "]
        for quoting, end in [
            (csv.QUOTE_MINIMAL, "\r\n"),
            (csv.QUOTE_ALL, "\n"),
            (csv.QUOTE_ALL, "\r"),
            (csv.QUOTE_NONNUMERIC, "\r\n"),
        ]:
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, quoting=quoting, lineterminator=end)
            writer.writerow(self.BIRDNET_HEADER.split(","))
            expected, line = [], 2
            for k in range(60):
                label, file = (
                    "".join(rng.choices(pieces, k=rng.randint(1, 6))) for _ in range(2)
                )
                common = "".join(rng.choices(pieces + ends, k=rng.randint(1, 6)))
                writer.writerow([k, k + 1, label, common, 0.5, file])
                event = self.event(line, k + 0.0, k + 1.0, None, None, label, 0.5, file)
                expected.append(event)
                line += 1 + len(re.findall(r"\r\n|\r|\n", common))
            with self.subTest(quoting=quoting, end=end):
                output = self.convert(
                    "birdnet", buffer.getvalue(), source_files=60, recording={}
                )
                self.assertEqual(output["events"], expected)
                self.assertEqual(output["columns_not_carried"], ["Common name"])
            # The loop must not pass on fields that never hold a line end.
            self.assertGreater(line, 62 + 20)

    def test_audacity_by_position_without_frequency_lines(self):
        # No header: the first line is a label. The third column is the label
        # text and may be left out. No label has a frequency, so the sample
        # rate is not needed for a pass.
        table = "2.15\t3.5\tsong\n3.4\t6.1\n7\t8\tcall one\n"
        expected = [
            self.event(1, 2.15, 3.5, label="song"),
            self.event(2, 3.4, 6.1),
            self.event(3, 7.0, 8.0, label="call one"),
        ]
        for label, recording in [
            ("no sample rate", {"name": "meadow-01.wav", "duration_s": 60}),
            ("a null sample rate", dict(self.RECORDING, sample_rate_hz=None)),
        ]:
            with self.subTest(label):
                output = self.convert("audacity", table, recording=recording)
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected)

    def test_audacity_with_frequency_lines(self):
        # A line that starts with a backslash holds the low and the high
        # frequency of the label above it, and -1 where one is undefined. The
        # label on line 5 has no such line. The events keep the line number of
        # the label line.
        table = (
            "2\t2.5\tsong\n"
            "\\\t1484.669312\t2969.338523\n"
            "3\t3.5\tlow undefined\n"
            "\\\t-1.000000\t6334.588867\n"
            "4\t4.5\tno frequencies\n"
            "5\t5.5\thigh undefined\n"
            "\\\t8908.015625\t-1.000000\n"
        )
        output = self.convert("audacity", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(1, 2.0, 2.5, 1484.669312, 2969.338523, "song"),
            self.event(3, 3.0, 3.5, None, 6334.588867, "low undefined"),
            self.event(5, 4.0, 4.5, label="no frequencies"),
            self.event(6, 5.0, 5.5, 8908.015625, None, "high undefined"),
        ]
        self.assert_events(output, expected)

    def test_audacity_columns_past_the_third_are_not_carried(self):
        # A label file with a fourth and a fifth column, which the label format
        # does not define.
        table = "0.0\t3.0\tParus major\t0.9123\tx\n1\t2\tb\n"
        output = self.convert("audacity", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(1, 0.0, 3.0, label="Parus major"),
            self.event(2, 1.0, 2.0, label="b"),
        ]
        self.assert_events(output, expected, ["column 4", "column 5"])
        # By hand: a frequency line is read by position too, the backslash and
        # the two frequencies. Its fourth and fifth cells are not carried
        # either, also where no label line has that many cells.
        for label, line, columns in [
            ("one cell more", "\\\t100\t500\textra", ["column 4"]),
            ("two cells more", "\\\t100\t500\ta\tb", ["column 4", "column 5"]),
            ("no cell more", "\\\t100\t500", []),
        ]:
            with self.subTest(label):
                output = self.convert("audacity", f"1\t2\tcall\n{line}\n")
                self.assert_outcome(output, "pass")
                expected = [self.event(1, 1.0, 2.0, 100.0, 500.0, "call")]
                self.assert_events(output, expected, columns)

    def test_recording_name_is_optional(self):
        # Without a name, a table that names no file gives events whose
        # recording is null.
        for label, recording in [
            ("absent", {"duration_s": 60}),
            ("null", {"name": None, "duration_s": 60}),
        ]:
            with self.subTest(label):
                output = self.convert("audacity", "1\t2\tsong\n", recording=recording)
                self.assert_outcome(output, "pass")
                expected = [self.event(1, 1.0, 2.0, label="song", recording=None)]
                self.assertEqual(output["events"], expected)

    def test_events_at_the_limits_pass(self):
        # An event that ends with the recording and reaches half the sample
        # rate is inside both limits.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        table = self.tsv(header, ("58.5", "60", "1000", "24000"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 58.5, 60.0, 1000.0, 24000.0)])

    def test_finding_when_collapsed_rows_disagree(self):
        # The spectrogram row of selection 2, on line 5, is changed. The first
        # row is still the one that is kept.
        for label, column, value in [
            ("in the begin time", 3, "4.25"),
            ("in the end time", 4, "5.5"),
            ("in the low frequency", 5, "1000.0"),
            ("in the high frequency", 6, "5000.0"),
        ]:
            with self.subTest(label):
                rows = [line.split("\t") for line in self.table().splitlines()]
                rows[4][column] = value
                output = run(self.NAME, **self.case(table=self.tsv(*rows)))
                self.assert_outcome(output, "finding", "rows 4 and 5")
                self.assertEqual(len(output["reasons"]), 1)
                self.assert_events(
                    output, self.example_events(), ["View", "Delta Time (s)"], 3
                )

    def test_finding_when_collapsed_rows_disagree_in_the_file_offset(self):
        # By hand: lines 2 and 3 are two views of selection 1 with the same
        # times, and with file offsets of 1 and 7. The start of the event is
        # the offset, so the rows disagree. The first row is kept: it starts
        # at 1 and lasts 11 - 10 = 1 s.
        header = ("Selection", "View", *self.TIMES, "File Offset (s)")
        first = ("1", "Waveform 1", "10", "11", "1")
        second = ("1", "Spectrogram 1", "10", "11")
        output = self.convert("raven", self.tsv(header, first, (*second, "7")))
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], ["rows 2 and 3 of one selection disagree"])
        self.assert_events(output, [self.event(2, 1.0, 2.0)], ["View"], collapsed=1)
        # With the same offset the two rows are one selection and nothing more.
        output = self.convert("raven", self.tsv(header, first, (*second, "1.0")))
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0)], ["View"], collapsed=1)

    def test_finding_when_collapsed_rows_disagree_in_the_label(self):
        # By hand: line 5 is the spectrogram row of selection 2. Its waveform
        # row, on line 4, holds the label "call" in the last column. The first
        # row is the one that is kept, so the events do not change.
        not_carried = ["View", "Delta Time (s)"]
        rows = [line.split("\t") for line in self.table().splitlines()]
        cells = [rows[line - 1][8] for line in (1, 4, 5)]
        self.assertEqual(cells, ["Call type", "call", "call"])
        for label, cell in [("another label", "song"), ("a blank label", "")]:
            with self.subTest(label):
                rows[4][8] = cell
                output = run(self.NAME, **self.case(table=self.tsv(*rows)))
                self.assert_outcome(output, "finding")
                reasons = ["rows 4 and 5 of one selection disagree"]
                self.assertEqual(output["reasons"], reasons)
                self.assert_events(output, self.example_events(), not_carried, 3)
        # Spaces around a label are not part of it.
        rows[4][8] = " call "
        output = run(self.NAME, **self.case(table=self.tsv(*rows)))
        self.assert_outcome(output, "pass")
        self.assert_events(output, self.example_events(), not_carried, 3)
        # Without label_column the column is not read, so it is not compared.
        rows[4][8] = "song"
        output = self.convert("raven", self.tsv(*rows))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["rows_collapsed"], 3)
        self.assertEqual({e["label"] for e in output["events"]}, {None})

    def test_finding_for_a_row_longer_than_the_header(self):
        # By hand: the header on line 1 has two columns, and line 3 has a third
        # cell that stands under no column. Each row still gives an event, read
        # from the cells under the header.
        after = "a cell stands after the last column of the header"
        events = [self.event(2, 1.0, 2.0), self.event(3, 3.0, 4.0)]
        table = self.tsv(self.TIMES, ("1", "2"), ("3", "4", "x"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [f"row 3: {after}"])
        self.assert_events(output, events)
        # Every such row is named, also one that is collapsed: here lines 2 and
        # 3, two views of selection 1 that agree in the columns of the header.
        header = ("Selection", *self.TIMES)
        table = self.tsv(header, ("1", "1", "2", "x"), ("1", "1", "2", "", "y"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [f"row 2: {after}", f"row 3: {after}"])
        self.assert_events(output, [self.event(2, 1.0, 2.0)], collapsed=1)
        # Blank cells after the last column, as a tab at the end of a line
        # leaves them, are not a finding.
        table = self.tsv(self.TIMES, ("1", "2", ""), ("3", "4", " ", ""))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, events)
        # A csv result: the file name on line 3 holds a comma. Without quotes
        # the row has seven cells under a header of six, and the file is read
        # as "b". In quotes the name is one cell.
        for label, file, recording, reasons in [
            ("without quotes", "b,1.wav", "b", [f"row 3: {after}"]),
            ("in quotes", '"b,1.wav"', "b,1.wav", []),
        ]:
            with self.subTest(label):
                late = f"3.0,6.0,Parus major,Great Tit,0.25,{file}\n"
                table = self.BIRDNET_HEADER + self.DETECTION + late
                output = self.convert("birdnet", table, source_files=2)
                self.assert_outcome(output, "finding" if reasons else "pass")
                self.assertEqual(output["reasons"], reasons)
                expected = [
                    self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
                    self.event(3, 3.0, 6.0, None, None, "Parus major", 0.25, recording),
                ]
                self.assert_events(output, expected, ["Common name"])
        # A table that is not converted has no rows to report: none is read,
        # so a cell that is not a number is not an error either.
        for row in ("1\t2", "soon\t2", "\t\tx"):
            with self.subTest(row=row):
                output = self.convert("raven", f"Begin Time (s)\n{row}\n")
                self.assert_not_read(output)
                self.assertEqual(output["reasons"], ["missing column 'End Time (s)'"])
        twice = self.BIRDNET_HEADER + ",File\n"
        output = self.convert("birdnet", twice + "soon,3,Parus major,,0.5,a,b,c\n")
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"], ["column 'File' is in the header more than once"]
        )

    def test_header_that_ends_in_a_separator(self):
        # By hand: the header names three columns and ends in a tab, and so
        # does each row. Nothing stands after the last column, and the column
        # that was not read is Note alone.
        header = (*self.TIMES, "Note", "")
        events = [self.event(2, 1.0, 2.0), self.event(3, 3.0, 4.0)]
        table = self.tsv(header, ("1", "2", "x", ""), ("3", "4", "y", " "))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, events, ["Note"])
        # Two tabs at the end, and blank cells of spaces, name no column either.
        table = self.tsv((*header, " ", ""), ("1", "2", "x"), ("3", "4", "y"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, events, ["Note"])
        # A cell under the separator belongs to no column, like any cell after
        # the last column of the header.
        table = self.tsv(header, ("1", "2", "x", "z"), ("3", "4", "y", ""))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        after = "row 2: a cell stands after the last column of the header"
        self.assertEqual(output["reasons"], [after])
        self.assert_events(output, events, ["Note"])
        # A csv result whose header and row end in a comma.
        table = self.BIRDNET_HEADER + "," + self.DETECTION.rstrip() + ",\n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])
        # A blank cell inside the header is a column without a name. It is
        # listed, since its cells are not carried over.
        table = self.tsv(("Begin Time (s)", "", "End Time (s)"), ("1", "x", "2"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0)], [""])

    def test_finding_for_a_start_at_or_after_the_end(self):
        # By hand: the label file has two lines. The second label is a point or
        # ends before it starts, and both lines still give an event.
        for label, start, end in [("a point", "4.5", "4.5"), ("reversed", "5", "4.5")]:
            with self.subTest(label):
                table = f"1\t2\tsong\n{start}\t{end}\tcall\n"
                output = self.convert("audacity", table)
                self.assert_outcome(output, "finding", "row 2: start")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(len(output["events"]), 2)

    def test_finding_for_an_event_past_the_duration(self):
        # The recording lasts 60 s and the detection on line 3 ends at 60.5 s.
        late = "57.5,60.5,Parus major,Great Tit,0.5,a.wav\n"
        output = self.convert("birdnet", self.BIRDNET_HEADER + self.DETECTION + late)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            ["row 3: end 60.500000000 s is past the duration 60.000000000 s"],
        )

    def test_finding_for_a_frequency_above_half_the_sample_rate(self):
        # Half of 48000 Hz is 24000 Hz. By hand: under the header on line 1 the
        # rows are lines 2 and 3, and the frequency is on line 3. In the label
        # file the frequency line belongs to the label on line 1.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        for label, low, high, named in [
            ("the high frequency", "1000", "24000.5", "24000.500000"),
            ("the low frequency alone", "30000", "", "30000.000000"),
        ]:
            with self.subTest(label):
                rows = [("1", "2", "1000", "2000"), ("3", "4", low, high)]
                output = self.convert("raven", self.tsv(header, *rows))
                self.assert_outcome(output, "finding")
                above = "Hz is above half the sample rate 48000.000000 Hz"
                self.assertEqual(output["reasons"], [f"row 3: {named} {above}"])
        output = self.convert("audacity", "1\t2\tsong\n\\\t1000\t24000.5\n")
        self.assert_outcome(output, "finding", "row 1: 24000.500000 Hz is above half")
        self.assertEqual(len(output["reasons"]), 1)

    def test_raven_file_relative_end_is_exact(self):
        # By hand: the end in its file is the file offset plus the end time
        # less the begin time, 59.7 + 3660.0 - 3659.7 = 60.0 and
        # 1.3 + 61.9 - 61.3 = 1.9. Each event ends with a recording of that
        # length, so it is inside the duration. In binary floating point both
        # sums come out a little above, which would be a finding.
        self.assertGreater(59.7 + (3660.0 - 3659.7), 60.0)
        self.assertGreater(1.3 + (61.9 - 61.3), 1.9)
        header = (*self.TIMES, "Begin File", "File Offset (s)")
        # The sum is made on the digits of the cells and not on the floats
        # that they are read as. By hand: 3660.0000000000003 less
        # 3659.7000000000003 is 0.3, and 59.7 + 0.3 = 60.0; no float holds
        # either time, and the two nearest floats are 0.3000000000001819
        # apart. A cell may be written with an exponent: 3E-1 less 1e-1 is
        # 0.2, and 0.1 + 0.2 = 0.3.
        self.assertEqual(3660.0000000000003 - 3659.7000000000003, 0.3000000000001819)
        for begin, end, offset, duration, want in [
            ("3659.7", "3660.0", "59.7", 60.0, 60.0),
            ("61.3", "61.9", "1.3", 1.9, 1.9),
            ("3659.7000000000003", "3660.0000000000003", "59.7", 60.0, 60.0),
            ("1e-1", "3E-1", "0.1", 0.3, 0.3),
        ]:
            with self.subTest(begin=begin):
                table = self.tsv(header, (begin, end, "b.wav", offset))
                output = self.convert(
                    "raven", table, source_files=2, recording={"duration_s": duration}
                )
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                expected = [self.event(2, float(offset), want, recording="b.wav")]
                self.assert_events(output, expected)
        # By hand: 0.1 + 0.3 - 0.2 = 0.2, where the floats give a little less.
        self.assertLess(0.1 + (0.3 - 0.2), 0.2)
        table = self.tsv(header, ("0.2", "0.3", "a.wav", "0.1"))
        output = self.convert("raven", table)
        self.assertEqual(output["events"][0]["end_s"], 0.2)
        # The sum is exact for a cell of up to 1000 characters. By hand: with
        # the begin time written as 1 and 997 zeros after the point the end
        # is 10.25 + 2.5 - 1 = 11.75. With a 1 after those zeros it is below
        # 11.75 by 1e-998, and the float nearest to that is 11.75 too. The
        # second cell has 1000 characters.
        for begin in ("1." + "0" * 997, "1." + "0" * 997 + "1"):
            with self.subTest(digits=len(begin)):
                table = self.tsv(header, (begin, "2.5", "a.wav", "10.25"))
                output = self.convert("raven", table, recording={"duration_s": 11.75})
                self.assert_outcome(output, "pass")
                event = self.event(2, 10.25, 11.75, recording="a.wav")
                self.assert_events(output, [event])
        # A cell of 1001 characters is not read, whatever number it writes,
        # and spaces around a number do not count.
        for begin in ("1." + "0" * 999, "0" * 1001, "1." + "0" * 4500):
            with self.subTest(characters=len(begin)):
                table = self.tsv(header, (begin, "2.5", "a.wav", "10.25"))
                long = r"^row 2: Begin Time \(s\) has more than 1000 characters$"
                with self.assertRaisesRegex(ValueError, long):
                    self.convert("raven", table)
        table = self.tsv(header, (" " * 600 + "1" + " " * 600, "2.5", "a.wav", "10.25"))
        output = self.convert("raven", table)
        self.assert_events(output, [self.event(2, 10.25, 11.75, recording="a.wav")])
        # By hand: a zero may be written with any exponent, and the end is
        # then 10.25 + 2.5 - 0 = 12.75.
        table = self.tsv(header, ("0e-999999999", "2.5", "a.wav", "10.25"))
        output = self.convert("raven", table)
        self.assert_events(output, [self.event(2, 10.25, 12.75, recording="a.wav")])

    def test_every_number_of_a_table_has_a_range(self):
        # SKILL.md, "Input contract": a time is 0, or from 1e-300 s to 1e10
        # s in size; a frequency is 0, or from 1e-300 Hz to 1e9 Hz in size;
        # a score is 0, or from 1e-300 to 1e12 in size. By hand: `inside`
        # holds the last number of the range at each end, in several
        # spellings, several spellings of zero, and 1e-38, which is a score
        # that a classifier can write; `outside` holds the first numbers
        # past each end and numbers as far out as a cell can write. The
        # fraction of 1e999999999 would have a billion digits, the float of
        # 1e-400 is 0, and 1e-901 takes 903 characters.
        def cells(power):
            top = "1" + "0" * power
            inside = [f"1e{power}", f"-1e{power}", top, f"+1E+{power}", f"{top}.000"]
            inside += ["1e-300", "-1e-300", "0." + "0" * 299 + "1", "1E-300"]
            inside += ["10e-301", "1e-38"]
            inside += ["0", "-0.0", "0e999999999", "0e-999999999", ".0", "0."]
            outside = [f"{top}.000000000001", f"1.0000000000000000001e{power}"]
            outside += [f"-{top}.5", f"1e{power + 1}", "1e308", "-1e308"]
            outside += ["1e999999999", "0." + "0" * 300 + "9" * 17, "1e-301"]
            outside += ["-1e-301"]
            outside += ["1e-400", "-1E-400", "1e-999999999", "0." + "0" * 900 + "1"]
            return inside, outside

        analyze = load(self.NAME)
        raven, one = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)"), ("1", "2")
        high = (*one, "", "{}")
        offset = self.tsv((*self.TIMES, "File Offset (s)"), ("1", "1", "{}"))
        csv_header = self.BIRDNET_HEADER + "\n"
        # The format, the name in the error, the largest size as a power of
        # ten, the table with {} for the cell, its line and its event key.
        # By hand: the row with the file offset begins and ends at 1 s, so
        # its event ends at the offset plus 1 less 1, which is the offset.
        places = [
            ("raven", "Begin Time (s)", 10, self.tsv(raven, ("{}", "2")), 2, "start_s"),
            ("raven", "End Time (s)", 10, self.tsv(raven, ("1", "{}")), 2, "end_s"),
            ("raven", "Low Freq (Hz)", 9, self.tsv(raven, (*one, "{}")), 2, "low_hz"),
            ("raven", "High Freq (Hz)", 9, self.tsv(raven, high), 2, "high_hz"),
            ("raven", "File Offset (s)", 10, offset, 2, "end_s"),
            ("audacity", "a time", 10, "{}\t2\tsong\n", 1, "start_s"),
            ("audacity", "a time", 10, "1\t{}\tsong\n", 1, "end_s"),
            ("audacity", "a frequency", 9, "1\t2\tsong\n\\\t{}\t4\n", 2, "low_hz"),
            ("audacity", "a frequency", 9, "1\t2\tsong\n\\\t3\t{}\n", 2, "high_hz"),
            ("birdnet", "Start (s)", 10, csv_header + "{},3,a,b,0.5,c\n", 2, "start_s"),
            ("birdnet", "End (s)", 10, csv_header + "0,{},a,b,0.5,c\n", 2, "end_s"),
            ("birdnet", "Confidence", 12, csv_header + "0,3,a,b,{},c\n", 2, "score"),
        ]
        tried = 0
        for fmt, name, power, table, line, key in places:
            inside, outside = cells(power)
            for cell in inside:
                with self.subTest(format=fmt, name=name, key=key, inside=cell):
                    data = {"format": fmt, "table": table.format(cell)}
                    output = analyze(dict(data, source_files=1))
                    # The float that Python reads the cell as.
                    self.assertEqual(output["events"][0][key], float(cell))
                    tried += 1
            for cell in outside:
                with self.subTest(format=fmt, name=name, key=key, outside=cell[:30]):
                    data = {"format": fmt, "table": table.format(cell)}
                    wrong = f"^row {line}: {re.escape(name)} must be 0 or from "
                    wrong += f"1e-300 to 1e{power} in size: {re.escape(repr(cell))}$"
                    with self.assertRaisesRegex(ValueError, wrong):
                        analyze(dict(data, source_files=1))
                    tried += 1
        # By hand: 12 places with 17 cells inside and 14 cells outside each.
        self.assertEqual(tried, 12 * 31)
        # The end in its file is the file offset plus the end less the
        # begin. By hand: at the ends of the range that is 1e10 + 1e10 +
        # 1e10 = 3e10 s and -3e10 s, far inside what a float holds, so no
        # sum of three cells has to be refused.
        header = (*self.TIMES, "File Offset (s)")
        for row, start, end in [
            (("-1e10", "1e10", "1e10"), 1e10, 3e10),
            (("1e10", "-1e10", "-1e10"), -1e10, -3e10),
        ]:
            with self.subTest(row=row):
                output = self.convert("raven", self.tsv(header, row))
                self.assert_events(output, [self.event(2, start, end)])
        # By hand: the smallest time that is not zero is after 0 s, so a
        # label from 0 s to 1e-300 s has an extent.
        output = self.convert("audacity", "0\t1e-300\tsong\n")
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(1, 0.0, 1e-300, label="song")])

    def test_every_number_of_the_declaration_has_a_range(self):
        # SKILL.md, "Input contract": source_files is a whole number from 1
        # to 1e15, also written as a float, as pandas writes a column that
        # holds a null. By hand: a csv result of one file passes with either
        # end, written either way.
        table = self.BIRDNET_HEADER + self.DETECTION
        for files in (1, 10**15, 1.0, 2.0, 1e15):
            with self.subTest(source_files=files):
                output = self.convert("birdnet", table, source_files=files)
                self.assert_outcome(output, "pass")
        # A float is read as the whole number that it is, and a reason
        # shows it without `.0`. By hand: lines 2 and 3 are of a.wav and
        # of b.wav, two recordings, which is more than 1 and not more than
        # 2; with line 4, of c.wav, they are three, more than 2.
        rows = [f"0,3,Parus major,b,0.5,{name}.wav" for name in "abc"]
        two = "\n".join((self.BIRDNET_HEADER, *rows[:2]))
        three = "\n".join((self.BIRDNET_HEADER, *rows))
        many = "the rows are of {} recordings, more than source_files, which is {}"
        for files, table_of, reason in [
            (1.0, two, many.format(2, 1)),
            (2.0, two, None),
            (2.0, three, many.format(3, 2)),
            (1e15, three, None),
        ]:
            for written in (files, int(files)):
                with self.subTest(source_files=written, table=table_of):
                    output = self.convert("birdnet", table_of, source_files=written)
                    if reason is None:
                        self.assert_outcome(output, "pass")
                    else:
                        self.assert_outcome(output, "finding")
                        self.assertEqual(output["reasons"], [reason])
        # 2.0 is above 1 like 2: a label file names no file, and a Raven
        # table without Begin File and File Offset (s) does not either.
        for files in (2, 2.0):
            with self.subTest(source_files=files, format="audacity"):
                output = self.convert("audacity", "1\t2\tsong\n", source_files=files)
                self.assert_not_read(output)
                reason = "source_files is above 1 and labels name no file"
                self.assertEqual(output["reasons"], [reason])
                output = self.convert(
                    "raven", self.tsv(self.TIMES, ("1", "2")), source_files=files
                )
                self.assert_not_read(output)
                reason = (
                    "source_files is above 1 without Begin File and File Offset (s)"
                )
                self.assertEqual(output["reasons"], [reason])
        # No whole number, or one outside the range: a float with a
        # fraction, however small, the first float above 1e15, 1e16, what
        # is not finite, and a truth value or a text that could be read as 1.
        wrong = "^source_files must be a whole number from 1 to 1e15$"
        outside = [0, -1, 10**15 + 1, 10**400, 0.0, -0.0, -1.0, 1.5, 2.5, 0.5]
        outside += [math.nextafter(1.0, 2.0), math.nextafter(1e15, math.inf), 1e16]
        outside += [math.nan, math.inf, -math.inf, True, False, "1", "1.0", [1], None]
        for files in outside:
            with self.subTest(source_files=files):
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("birdnet", table, source_files=files)
        # recording.duration_s is above 0 and at most 1e10. By hand: a label
        # that ends at 1e10 s is not past the largest duration, written as
        # a float or as a whole number, and a label that ends at 1e-300 s is
        # past the smallest float.
        label = "1\t1e10\tsong\n"
        for duration in (1e10, 10**10):
            with self.subTest(duration_s=duration):
                recording = {"duration_s": duration}
                output = self.convert("audacity", label, recording=recording)
                self.assert_outcome(output, "pass")
        recording = {"duration_s": 5e-324}
        output = self.convert("audacity", "0\t1e-300\tsong\n", recording=recording)
        self.assert_outcome(output, "finding", "row 1: end 0.000000000 s is past")
        wrong = r"^recording\.duration_s must be above 0 and at most 1e10$"
        above = math.nextafter(1e10, math.inf)  # The first float after 1e10.
        outside = [0, 0.0, -1, -1e-300, above, 10**10 + 1, 1e11, math.inf]
        outside += [-math.inf, math.nan, 10**400, True, "60", [60]]
        for duration in outside:
            with self.subTest(duration_s=duration):
                recording = {"duration_s": duration}
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("audacity", "1\t2\tsong\n", recording=recording)
        # recording.sample_rate_hz is above 0 and at most 1e9. By hand: half
        # of the largest rate is 5e8 Hz. A frequency of 5e8 Hz is not above
        # it, and one of 500000000.000000001 Hz is.
        for rate in (1e9, 10**9):
            for high, outcome in (("5e8", "pass"), ("500000000.000000001", "finding")):
                with self.subTest(sample_rate_hz=rate, high=high):
                    table = f"1\t2\tsong\n\\\t100\t{high}\n"
                    recording = {"duration_s": 60, "sample_rate_hz": rate}
                    output = self.convert("audacity", table, recording=recording)
                    self.assert_outcome(output, outcome)
        wrong = r"^recording\.sample_rate_hz must be above 0 and at most 1e9$"
        above = math.nextafter(1e9, math.inf)
        for rate in (0, -48000, above, 10**9 + 1, 1e10, math.inf, math.nan, 10**400):
            with self.subTest(sample_rate_hz=rate):
                recording = {"duration_s": 60, "sample_rate_hz": rate}
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("audacity", "1\t2\tsong\n", recording=recording)

    def test_checks_are_made_on_the_digits_of_the_cells(self):
        # By hand: each pair of cells below differs after more digits than a
        # float holds, so both cells are read as one float, and the check is
        # made on the cells as they are written.
        # An end of 60.00000000000000001 s is past a duration of 60 s.
        self.assertEqual(float("60.00000000000000001"), 60.0)
        output = self.convert("audacity", "1\t60.00000000000000001\tsong\n")
        reason = "row 1: end 60.000000000 s is past the duration 60.000000000 s"
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [reason])
        self.assertEqual(output["events"][0]["end_s"], 60.0)
        # The duration is read as the decimal that was written: an end of
        # 0.3 s is not past a duration of 0.3 s, though the float 0.3 is a
        # little below that decimal, and an end of 0.30000000000000001 s is.
        for end, outcome in (("0.3", "pass"), ("0.30000000000000001", "finding")):
            with self.subTest(end=end):
                self.assertEqual(float(end), 0.3)
                recording = {"name": "a.wav", "duration_s": 0.3}
                table = f"0.1\t{end}\tsong\n"
                output = self.convert("audacity", table, recording=recording)
                self.assert_outcome(output, outcome)
        # A frequency of 24000.000000000001 Hz is above half of 48000 Hz.
        self.assertEqual(float("24000.000000000001"), 24000.0)
        output = self.convert("audacity", "1\t2\tsong\n\\\t100\t24000.000000000001\n")
        self.assert_outcome(output, "finding", "row 1: 24000.000000 Hz is above half")
        # A low frequency above the high one by 1e-19 Hz.
        low, high = "1000.0000000000000000001", "1000"
        self.assertEqual(float(low), float(high))
        output = self.convert("audacity", f"1\t2\tsong\n\\\t{low}\t{high}\n")
        self.assert_outcome(output, "finding", "row 1: low frequency 1000.000000 Hz")
        # A frequency a little below -1 is not the -1 that stands for an
        # undefined one: it is a frequency below zero.
        self.assertEqual(float("-1.0000000000000000001"), -1.0)
        table = "1\t2\tsong\n\\\t-1.0000000000000000001\t500\n"
        output = self.convert("audacity", table)
        self.assert_outcome(output, "finding", "row 1: frequency -1.000000 Hz is below")
        self.assertEqual(output["events"][0]["low_hz"], -1.0)
        for undefined in ("-1", "-1.0", "-1e0", "-10E-1", " -1.000 "):
            with self.subTest(undefined=undefined):
                table = f"1\t2\tsong\n\\\t{undefined}\t500\n"
                output = self.convert("audacity", table)
                self.assert_outcome(output, "pass")
                event = self.event(1, 1.0, 2.0, None, 500.0, "song")
                self.assert_events(output, [event])
        # A start before 0 s by 1e-300 s, the smallest time that a cell holds.
        output = self.convert("audacity", "-1e-300\t2\tsong\n")
        self.assert_outcome(output, "finding", "row 1: start -0.000000000 s is before")
        # The one check on the floats of the event: a start and an end that
        # share a float leave an event without extent, whatever digits follow.
        start, end = "1.0000000000000000001", "1.0000000000000000002"
        self.assertEqual(float(start), float(end))
        output = self.convert("audacity", f"{start}\t{end}\tsong\n")
        reason = "row 1: start 1.000000000 s is not before end 1.000000000 s"
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [reason])

    def test_finding_when_collapsed_rows_differ_beyond_a_float(self):
        # By hand: lines 2 and 3 are two views of selection 1 in a.wav. Their
        # end times, 3660.0000000000003 and 3660.0000000000004, are read as
        # one float and are two numbers: the rows disagree, in either order.
        # The end in the file is 59.7 + end - 3659.7000000000003, which is
        # 60.0 for the first end and 60.0000000000001 for the second, past
        # the 60 s of the recording. Only the row that comes first is checked
        # against the duration, so the second reason depends on the order and
        # the outcome does not.
        ends = ("3660.0000000000003", "3660.0000000000004")
        self.assertEqual(float(ends[0]), float(ends[1]))
        header = ("Selection", "View", *self.TIMES, "File Offset (s)", "Begin File")
        rows = [
            ("1", view, "3659.7000000000003", end, "59.7", "a.wav")
            for view, end in zip(("Spectrogram 1", "Waveform 1"), ends)
        ]
        disagree = "rows 2 and 3 of one selection disagree"
        past = "row 2: end 60.000000000 s is past the duration 60.000000000 s"
        for label, order, reasons in [
            ("the end inside the recording first", rows, [disagree]),
            ("the end past the recording first", rows[::-1], [disagree, past]),
        ]:
            with self.subTest(label):
                output = self.convert("raven", self.tsv(header, *order))
                self.assert_outcome(output, "finding")
                self.assertEqual(output["reasons"], reasons)
                self.assertEqual(output["rows_collapsed"], 1)
        # The same for each other number that the views are compared in. By
        # hand: the two cells of a pair are one float and two numbers.
        header = (*header, "Low Freq (Hz)", "High Freq (Hz)")
        good = ("1", "Waveform 1", "1", "2", "0.5", "a.wav", "100", "200")
        for label, place, cell in [
            ("the begin time", 2, "1.00000000000000000001"),
            ("the file offset", 4, "0.50000000000000000001"),
            ("the low frequency", 6, "100.00000000000000001"),
            ("the high frequency", 7, "200.00000000000000001"),
        ]:
            with self.subTest(label):
                self.assertEqual(float(cell), float(good[place]))
                other = (*good[:place], cell, *good[place + 1 :])
                output = self.convert("raven", self.tsv(header, good, other))
                self.assert_outcome(output, "finding", disagree)
        # Rows that write one number in two ways agree. By hand: 1.0, 1 and
        # 10e-1 are all 1, and 2E2 is 200.
        other = ("1", "View 2", "10e-1", "2.000", "5e-1", "a.wav", "100.0", "2E2")
        output = self.convert("raven", self.tsv(header, good, other))
        self.assert_outcome(output, "pass")
        self.assertEqual(output["rows_collapsed"], 1)

    def test_finding_for_a_start_before_the_recording(self):
        # By hand: a time counts from the start of the recording, so no event
        # starts before 0. The label on line 2 starts 5 s before it.
        output = self.convert("audacity", "0\t2\tsong\n-5.0\t1\tcall\n")
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            ["row 2: start -5.000000000 s is before the start of the recording"],
        )
        self.assertEqual(len(output["events"]), 2)
        # A Raven row with a negative file offset, and a detection that starts
        # before 0. By hand: the Raven event lasts 4 - 3 = 1 s from -0.5.
        table = self.tsv((*self.TIMES, "File Offset (s)"), ("3", "4", "-0.5"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding", "row 2: start -0.500000000 s is before")
        self.assert_events(output, [self.event(2, -0.5, 0.5)])
        early = self.BIRDNET_HEADER + "\n-1.5,1.5,Parus major,Great Tit,0.5,a.wav\n"
        output = self.convert("birdnet", early)
        self.assert_outcome(output, "finding", "row 2: start -1.500000000 s is before")
        self.assertEqual(len(output["reasons"]), 1)

    def test_finding_for_a_frequency_that_cannot_be(self):
        # By hand: the row on line 3 has a high frequency below zero, which is
        # also below its low frequency. Both are named.
        header = (*self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        good = ("1", "2", "0", "2000")
        table = self.tsv(header, good, ("3", "4", "900", "-100"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "row 3: frequency -100.000000 Hz is below zero",
                "row 3: low frequency 900.000000 Hz is above the high one, "
                "-100.000000 Hz",
            ],
        )
        self.assertEqual(len(output["events"]), 2)
        for label, low, high, reasons in [
            ("low above high", "500", "100", ["row 3: low frequency 500.000000 Hz"]),
            ("a low frequency below zero", "-0.5", "100", ["row 3: frequency -0.5"]),
            ("a negative low frequency alone", "-20", "", ["row 3: frequency -20.0"]),
            ("a negative high frequency alone", "", "-20", ["row 3: frequency -20.0"]),
            # A band without width and a band from 0 Hz are possible.
            ("low equal to high", "500", "500", []),
            ("from zero", "0", "0", []),
            ("a low frequency alone", "500", "", []),
        ]:
            with self.subTest(label):
                table = self.tsv(header, good, ("3", "4", low, high))
                output = self.convert("raven", table)
                self.assertEqual(len(output["reasons"]), len(reasons))
                self.assert_outcome(output, "finding" if reasons else "pass", *reasons)
        # In a label file -1 stands for a frequency that is undefined. Any
        # other negative number is a frequency below zero.
        output = self.convert("audacity", "1\t2\tsong\n\\\t-1\t-1.000000\n")
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(1, 1.0, 2.0, label="song")])
        output = self.convert("audacity", "1\t2\tsong\n\\\t-2\t3000\n")
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"], ["row 1: frequency -2.000000 Hz is below zero"]
        )

    def test_source_files_against_the_files_that_the_table_names(self):
        # By hand: each table has one row for a.wav on line 2 and one for b.wav
        # on line 3, so it names two recordings. Declared to cover one, that
        # is a finding. Two or more files may be declared: a file without an
        # annotation is in no row.
        raven = self.tsv(
            (*self.TIMES, "Begin File", "File Offset (s)"),
            ("10.25", "11", "a.wav", "10.25"),
            ("3601.5", "3603", "b.wav", "1.5"),
        )
        birdnet = (
            self.BIRDNET_HEADER
            + self.DETECTION
            + "3.0,6.0,Parus major,Great Tit,0.5,b.wav\n"
        )
        named = "the rows are of 2 recordings, more than source_files, which is 1"
        long = {"duration_s": 3600}
        for fmt, table in [("raven", raven), ("birdnet", birdnet)]:
            with self.subTest(fmt):
                output = self.convert(fmt, table, recording=long)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["reasons"], [named])
                files = [event["recording"] for event in output["events"]]
                self.assertEqual(files, ["a.wav", "b.wav"])
                for count in (2, 3):
                    output = self.convert(
                        fmt, table, source_files=count, recording=long
                    )
                    self.assert_outcome(output, "pass")
        # One file named in several rows, with and without spaces around the
        # name, is one recording, and each event holds the name without them.
        table = self.BIRDNET_HEADER + self.DETECTION
        table += "3.0,6.0,Parus major,Great Tit,0.5, a.wav \n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        files = [event["recording"] for event in output["events"]]
        self.assertEqual(files, ["a.wav", "a.wav"])
        # SKILL.md, "The recording of a row": a table that has a file column
        # names a file in every row, or it is not converted. By hand: line 4
        # has a blank file cell and no other line has. The helper does not
        # take the row for one of a.wav, whatever name the caller gives.
        table += "6.0,9.0,Parus major,Great Tit,0.5,\n"
        for name in (None, "meadow-01.wav", "a.wav"):
            for count in (1, 2):
                with self.subTest(name=name, source_files=count):
                    recording = dict(long, name=name)
                    output = self.convert(
                        "birdnet", table, source_files=count, recording=recording
                    )
                    self.assert_not_read(output)
                    blank = "File is blank in row 4 and in 0 more rows"
                    self.assertEqual(output["reasons"], [blank])
        # By hand: no row names a file, on lines 2 and 3.
        table = self.BIRDNET_HEADER + "\n0,3,Parus major,Great Tit,0.5,\n" * 2
        output = self.convert("birdnet", table, recording=long)
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"], ["File is blank in row 2 and in 1 more rows"]
        )

    def test_undetermined_for_a_raven_table_of_two_files_without_an_offset(self):
        # By hand: the table names a.wav on line 2 and b.wav on line 3 and has
        # no File Offset. Its times then count from the start of the first
        # file: the selection in b.wav would start at 3700 s of a file that is
        # read as its own. The table is not converted, whatever is declared.
        header = (*self.TIMES, "Begin File")
        first, second = ("10.25", "11"), ("3700", "3701")
        table = self.tsv(header, (*first, "a.wav"), (*second, "b.wav"))
        long = {"duration_s": 7200}
        output = self.convert("raven", table, recording=long)
        self.assert_not_read(output)
        without = "the rows are of 2 recordings and there is no File Offset (s)"
        self.assertEqual(output["reasons"], [without])
        output = self.convert("raven", table, source_files=2)
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"],
            ["source_files is above 1 without Begin File and File Offset (s)"],
        )
        # The same with the file in Begin Path, which is then the column named.
        output = self.convert("raven", table.replace("Begin File", "Begin Path"))
        self.assert_not_read(output)
        self.assertEqual(output["reasons"], [without])
        # One file named in every row is a table of one recording: its times
        # are the times in that file.
        for cells in [("a.wav", "a.wav"), ("a.wav", " a.wav ")]:
            with self.subTest(cells=cells):
                table = self.tsv(header, (*first, cells[0]), (*second, cells[1]))
                output = self.convert("raven", table, recording=long)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["events"][1]["start_s"], 3700.0)
                names = [event["recording"] for event in output["events"]]
                self.assertEqual(names, ["a.wav", "a.wav"])
        # By hand: a row with a blank file cell, on line 3, is not taken
        # for a row of a.wav or of the recording that the caller names: the
        # table is not converted, and the reason is the blank cell and not
        # a count of recordings. With both cells blank it is lines 2 and 3.
        table = self.tsv(header, (*first, "a.wav"), (*second, ""))
        for name in (None, "a.wav", "b.wav"):
            with self.subTest(name=name):
                recording = dict(long, name=name)
                output = self.convert("raven", table, recording=recording)
                self.assert_not_read(output)
                blank = "Begin File is blank in row 3 and in 0 more rows"
                self.assertEqual(output["reasons"], [blank])
        table = self.tsv(header, (*first, ""), (*second, " "))
        output = self.convert("raven", table, recording=long)
        self.assert_not_read(output)
        blank = "Begin File is blank in row 2 and in 1 more rows"
        self.assertEqual(output["reasons"], [blank])

    def test_undetermined_for_a_header_that_names_a_column_twice(self):
        # By hand: of two columns with one name only one could be read, and the
        # table does not say which is meant. A table is not converted when
        # that holds for a column the helper reads.
        row = ("1", "2", "3", "4")
        for named, more in [
            ("Begin Time (s)", {}),
            ("End Time (s)", {}),
            ("Low Freq (Hz)", {}),
            ("High Freq (Hz)", {}),
            ("File Offset (s)", {}),
            ("Selection", {}),
            ("Channel", {}),
            ("Begin File", {}),
            ("Begin Path", {}),
            ("Call", {"label_column": "Call"}),
        ]:
            with self.subTest(named):
                # The two time columns, and the named column until it is there
                # twice.
                header = [*self.TIMES, named, named][-4:]
                output = self.convert("raven", self.tsv(header, row), **more)
                self.assert_not_read(output)
                twice = f"column {named!r} is in the header more than once"
                self.assertEqual(output["reasons"], [twice])
        header = self.BIRDNET_HEADER + ",File"
        output = self.convert("birdnet", header + self.DETECTION.rstrip() + ",b.wav\n")
        self.assert_not_read(output, "column 'File' is in the header more than once")
        # label_column may name a column that the helper reads anyway. The
        # column is then named once, whether it is there twice or not at all.
        for named in ("Begin Time (s)", "End Time (s)", "Channel", "Begin File"):
            with self.subTest(label_column=named):
                header = [*self.TIMES, named, named][-4:]
                table = self.tsv(header, row)
                output = self.convert("raven", table, label_column=named)
                self.assert_not_read(output)
                twice = f"column {named!r} is in the header more than once"
                self.assertEqual(output["reasons"], [twice])
        table = self.tsv(("Begin Time (s)", "Note"), ("1", "x"))
        output = self.convert("raven", table, label_column="End Time (s)")
        self.assert_not_read(output)
        self.assertEqual(output["reasons"], ["missing column 'End Time (s)'"])
        # A column that is not read may be there twice. Both are listed.
        table = self.tsv((*self.TIMES, "Note", "Note"), row)
        output = self.convert("raven", table)
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0)], ["Note", "Note"])
        # So may an annotation column that label_column does not name.
        table = self.tsv((*self.TIMES, "Call", "Call"), row)
        self.assert_outcome(self.convert("raven", table), "pass")

    def test_raven_file_column_is_begin_file_before_begin_path(self):
        # By hand: with both columns the name is read from Begin File, and
        # Begin Path is a column that is not carried over, in either order.
        cells = {"Begin File": "a.wav", "Begin Path": "/data/a.wav"}
        for header in [("Begin File", "Begin Path"), ("Begin Path", "Begin File")]:
            with self.subTest(header=header):
                row = ("1", "2", *(cells[column] for column in header))
                output = self.convert("raven", self.tsv((*self.TIMES, *header), row))
                self.assert_outcome(output, "pass")
                expected = [self.event(2, 1.0, 2.0, recording="a.wav")]
                self.assert_events(output, expected, ["Begin Path"])

    def test_a_table_with_begin_path_alone_names_its_recordings_by_path(self):
        # By hand: without Begin File the path is the name of the recording,
        # so two paths are two recordings, and three paths three. Each file
        # offset equals the begin time, so the end of an event is its end
        # time. The header is line 1.
        header = (*self.TIMES, "File Offset (s)", "Begin Path")
        rows = [
            ("1", "2", "1", "/A/01.wav"),
            ("3", "4", "3", "/B/01.wav"),
            ("5", "6", "5", "/A/01.wav"),
            ("7", "8", "7", "/A/02.wav"),
        ]
        output = self.convert("raven", self.tsv(header, *rows), source_files=3)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2 + k, float(row[0]), float(row[1]), recording=row[3])
            for k, row in enumerate(rows)
        ]
        self.assert_events(output, expected)
        output = self.convert("raven", self.tsv(header, *rows), source_files=2)
        many = "the rows are of 3 recordings, more than source_files, which is 2"
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [many])

    def test_begin_file_and_begin_path_stand_one_to_one(self):
        # SKILL.md, "The recording of a row". By hand, on two rows that
        # share the selection number, the times and the file offset, in a
        # table that declares two source files and a recording named
        # meadow-01.wav. The header is line 1, so the rows are lines 2 and
        # 3. A table with both columns is converted when every row has a
        # name and a path, each name stands with one path and each path
        # with one name. A row is then of the recording in its Begin File
        # cell, and rows of one selection number and one recording are two
        # views, of which the second is left out. Any other table is not
        # converted: the helper does not take a name from another row, a
        # path for a name, or the name of the caller for a blank cell. Each
        # case holds the two pairs of file and path, and either the
        # recording of each row or the reasons.
        blank = "{} is blank in row {} and in {} more rows"
        two = "rows 2 and 3: one cell of {} stands with two of {}"
        file, path = "Begin File", "Begin Path"
        a, b = "/A/01.wav", "/B/01.wav"
        cases = [
            (("01.wav", a), ("01.wav", a), ["01.wav", "01.wav"]),
            (("01.wav", a), ("02.wav", b), ["01.wav", "02.wav"]),
            # Two files of one name in two folders would be one recording.
            (("01.wav", a), ("01.wav", b), [two.format(file, path)]),
            # One file under two names would be two recordings.
            (("01.wav", a), ("02.wav", a), [two.format(path, file)]),
            (("01.wav", a), ("01.wav", ""), [blank.format(path, 3, 0)]),
            (("01.wav", ""), ("01.wav", a), [blank.format(path, 2, 0)]),
            (("01.wav", a), ("", a), [blank.format(file, 3, 0)]),
            (("", a), ("01.wav", a), [blank.format(file, 2, 0)]),
            (("01.wav", a), ("", b), [blank.format(file, 3, 0)]),
            (("", a), ("", a), [blank.format(file, 2, 1)]),
            (("", a), ("", b), [blank.format(file, 2, 1)]),
            (("", a), ("", ""), [blank.format(file, 2, 1), blank.format(path, 3, 0)]),
            (("", ""), ("", ""), [blank.format(file, 2, 1), blank.format(path, 2, 1)]),
            (
                ("01.wav", ""),
                ("", ""),
                [blank.format(file, 3, 0), blank.format(path, 2, 1)],
            ),
            (("01.wav", ""), ("02.wav", ""), [blank.format(path, 2, 1)]),
            (
                ("01.wav", ""),
                ("", a),
                [blank.format(file, 3, 0), blank.format(path, 2, 0)],
            ),
            # The fifth external review: a path that reads like the name.
            (("a.wav", "/A/a.wav"), ("", "a.wav"), [blank.format(file, 3, 0)]),
        ]
        header = (*self.TIMES, "File Offset (s)", "Begin File", "Begin Path")
        for first, second, result in cases:
            for selection in ("1", None):
                with self.subTest(first=first, second=second, selection=selection):
                    rows = [("1", "2", "1", *first), ("1", "2", "1", *second)]
                    if selection is None:
                        # Without a selection number no row is left out.
                        table = self.tsv(header, *rows)
                    else:
                        rows = [(selection, *row) for row in rows]
                        table = self.tsv(("Selection", *header), *rows)
                    output = self.convert("raven", table, source_files=2)
                    if " " in result[0]:  # A reason, and not a file name.
                        self.assert_not_read(output)
                        self.assertEqual(output["reasons"], result)
                        continue
                    names = list(result)
                    if selection and names[0] == names[1]:
                        del names[1]
                    self.assert_outcome(output, "pass")
                    expected = [
                        self.event(2 + k, 1.0, 2.0, recording=name)
                        for k, name in enumerate(names)
                    ]
                    self.assert_events(
                        output, expected, ["Begin Path"], collapsed=2 - len(names)
                    )
        # By hand: a third folder under the same name changes nothing: the
        # reason names the first two rows that show it, lines 2 and 3, and
        # one reason is given for the column. The path of line 5 stands
        # under two names as well, with line 2.
        rows = [
            ("1", "2", "1", "01.wav", a),
            ("3", "4", "3", "01.wav", b),
            ("5", "6", "5", "01.wav", "/C/01.wav"),
            ("7", "8", "7", "02.wav", a),
        ]
        output = self.convert("raven", self.tsv(header, *rows), source_files=2)
        self.assert_not_read(output)
        reasons = [two.format(file, path)]
        reasons.append(
            "rows 2 and 5: one cell of Begin Path stands with two of Begin File"
        )
        self.assertEqual(output["reasons"], reasons)
        # Without Begin File the path is the name: two rows of one selection
        # number and two paths are two events of two recordings.
        short = ("Selection", *header[:3], "Begin Path")
        table = self.tsv(short, ("1", "1", "2", "1", a), ("1", "1", "2", "1", b))
        output = self.convert("raven", table, source_files=2)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 1.0, 2.0, recording=a)]
        expected.append(self.event(3, 1.0, 2.0, recording=b))
        self.assert_events(output, expected)
        # The fourth external review. By hand: line 2 has no name and the
        # path /A/1.wav, line 3 the name 2.wav and the path /B/2.wav. No row
        # says which recording line 2 is of, with File Offset (s) or
        # without, for one source file and for two.
        header = ("Selection", *self.TIMES, "Begin File", "Begin Path")
        rows = [("1", "1", "2", "", "/A/1.wav"), ("2", "3", "4", "2.wav", "/B/2.wav")]
        offset = self.tsv(
            (*header, "File Offset (s)"), (*rows[0], "1"), (*rows[1], "3")
        )
        for table, files in [(self.tsv(header, *rows), 1), (offset, 1), (offset, 2)]:
            with self.subTest(table=table, source_files=files):
                output = self.convert("raven", table, source_files=files)
                self.assert_not_read(output)
                self.assertEqual(output["reasons"], [blank.format(file, 2, 0)])

    def test_one_rule_says_which_recording_a_raven_row_is_of(self):
        # SKILL.md, "The recording of a row", written out a second time as
        # an independent calculation, for two rows and by comparing them
        # with each other: whether the table is converted, with which
        # reasons, the recording of each event, the count of recordings,
        # the rows that are merged and the need for File Offset (s). Every
        # pair of rows with a blank or a given name and a blank or a given
        # path, alike or not, is tried with each of the two columns present
        # or absent, with and without File Offset (s), for one and for two
        # source files, with and without a name from the caller, and with
        # and without a selection number. The header is line 1 and the rows
        # are lines 2 and 3. Each row begins at 1 s and ends at 2 s, with a
        # file offset of 1 s.
        analyze = load(self.NAME)
        cells = [(n, p) for n in ("", "01.wav", "02.wav") for p in ("", "/A/1", "/B/1")]
        tried = converted = 0
        choices = itertools.product(
            cells,
            cells,
            [(True, True), (True, False), (False, True), (False, False)],
            (True, False),
            (1, 2),
            (None, "01.wav"),
            (True, False),
        )
        columns = ("Begin File", "Begin Path")
        for first, second, present, offset, files, given, selection in choices:
            there = [k for k in (0, 1) if present[k]]
            # The cells that the table has, for each of its two rows.
            rows = [[row[k] for k in there] for row in (first, second)]
            refused = []
            if files > 1 and not (there and offset):
                refused = ["source_files is above 1 without Begin File and File Offset"]
            for at, k in enumerate(there) if not refused else ():
                blank = [line for line, row in zip((2, 3), rows) if not row[at]]
                if blank:
                    more = f"and in {len(blank) - 1} more rows"
                    refused.append(f"{columns[k]} is blank in row {blank[0]} {more}")
            if not refused and len(there) == 2:
                (file_2, path_2), (file_3, path_3) = rows
                if file_2 == file_3 and path_2 != path_3:
                    refused.append(
                        "one cell of Begin File stands with two of Begin Path"
                    )
                if path_2 == path_3 and file_2 != file_3:
                    refused.append(
                        "one cell of Begin Path stands with two of Begin File"
                    )
            # A table with a file column names each row in the first of them.
            recordings = [row[0] for row in rows] if there else [given, given]
            count = len(set(recordings))
            if not refused and count > 1 and not offset:
                refused = [f"the rows are of {count} recordings and there is no"]
            reasons = []
            if count > files:
                reasons.append(f"the rows are of {count} recordings, more than")
            header = ["Selection"] * selection + [*self.TIMES]
            header += ["File Offset (s)"] * offset
            header += [columns[k] for k in there]
            lines = [
                ["1"] * selection + ["1", "2"] + ["1"] * offset + row for row in rows
            ]
            data = {"format": "raven", "table": self.tsv(header, *lines)}
            data.update(source_files=files, recording={"name": given, "duration_s": 60})
            case = dict(first=first, second=second, present=present, offset=offset)
            with self.subTest(**case, files=files, given=given, selection=selection):
                output = analyze(data)
                tried += 1
                if refused:
                    self.assert_not_read(output, *refused)
                    self.assertEqual(len(output["reasons"]), len(refused))
                    continue
                converted += 1
                merged = selection and recordings[0] == recordings[1]
                self.assert_outcome(output, "finding" if reasons else "pass", *reasons)
                self.assertEqual(len(output["reasons"]), len(reasons))
                names = [event["recording"] for event in output["events"]]
                self.assertEqual(names, recordings[: 2 - merged])
                self.assertEqual(output["rows_collapsed"], int(merged))
                not_carried = ["Begin Path"] if len(there) == 2 else []
                self.assertEqual(output["columns_not_carried"], not_carried)
        # By hand: 9 * 9 pairs of rows, 4 sets of columns, 2 * 2 * 2 * 2
        # other choices. The loop must not pass because every table was
        # refused. Converted for certain are, with File Offset (s) and one
        # source file: the 81 pairs without a file column, the 4 pairs of
        # two names with Begin File alone, the 4 pairs of two paths with
        # Begin Path alone, and with both columns the 4 pairs of one row
        # twice and the 4 pairs that differ in both cells, each for 2 names
        # of the caller and with and without a selection number.
        self.assertEqual(tried, 81 * 4 * 16)
        self.assertGreaterEqual(converted, (81 + 4 * 9 + 4 * 9 + 8) * 4)

    def test_cells_are_read_without_the_spaces_around_them(self):
        # By hand, a Raven table with spaces around its header cells and its
        # cells. Lines 2 and 3 are two views of selection 1 in a.wav: one
        # event, one row collapsed. Line 4 has a label and a low frequency
        # of spaces only, which are blank: both are null. Each file offset
        # equals the begin time, so each event ends at its end time.
        header = ("Selection ", " Begin Time (s)", "End Time (s) ", " Begin File ")
        header += (" Low Freq (Hz)", " Call type ", " File Offset (s) ")
        table = self.tsv(
            header,
            ("1", "1", "2", "a.wav", "100", "song", "1"),
            (" 1 ", " 1 ", "2 ", " a.wav ", " 100 ", " song ", " 1 "),
            ("2", "3", "4", "  a.wav", "  ", "   ", "3"),
        )
        output = self.convert("raven", table, label_column="Call type", source_files=2)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 1.0, 2.0, 100.0, None, "song", recording="a.wav"),
            self.event(4, 3.0, 4.0, recording="a.wav"),
        ]
        self.assert_events(output, expected, collapsed=1)
        # A label file: spaces around the backslash and the label, and a label
        # of spaces only.
        table = "1\t2\t song \n \\ \t1000\t2000\n3\t4\t   \n"
        output = self.convert("audacity", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(1, 1.0, 2.0, 1000.0, 2000.0, "song"),
            self.event(3, 3.0, 4.0),
        ]
        self.assert_events(output, expected)
        # A csv result: spaces and a tab around header cells, a file and a name
        # with spaces around them, and a row where the name is spaces only.
        table = (
            "Start (s), End (s) ,\tScientific name,Common name, Confidence , File \n"
            "0.0,3.0, Parus major ,Great Tit,0.5, a.wav \n"
            "3.0,6.0,  ,Great Tit,0.25,a.wav   \n"
        )
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
            self.event(3, 3.0, 6.0, None, None, None, 0.25, "a.wav"),
        ]
        self.assert_events(output, expected, ["Common name"])

    def test_lines_end_at_line_ends_only(self):
        # By hand: a cell may hold a character that only some programs treat
        # as a line end, such as a form feed or a line separator. The label
        # file below has two lines. In a fourth cell, which is not read, the
        # character changes nothing. In the label it is no part of a name,
        # which is malformed, and the error names line 1 and the third of
        # the five characters of the label: read as two lines, the label of
        # line 1 would be `so`, and line 2 would be at fault.
        for character in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029":
            with self.subTest(character=repr(character)):
                table = f"1\t2\tsong\tno{character}te\n3\t4\tcall\n"
                output = self.convert("audacity", table)
                self.assert_outcome(output, "pass")
                expected = [
                    self.event(1, 1.0, 2.0, label="song"),
                    self.event(2, 3.0, 4.0, label="call"),
                ]
                self.assert_events(output, expected, ["column 4"])
                table = f"1\t2\tso{character}ng\n3\t4\tcall\n"
                wrong = "^row 1: the label: character 3 of 5, "
                wrong += f"U\\+{ord(character):04X}, is no part of a name$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("audacity", table)
        # The three line ends: a line feed, a carriage return with a line
        # feed, and a carriage return alone. By hand: the labels are on lines
        # 1 and 3, with a blank line between them.
        expected = [
            self.event(1, 1.0, 2.0, label="a"),
            self.event(3, 3.0, 4.0, label="b"),
        ]
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end=repr(end)):
                table = end.join(["1\t2\ta", "", "3\t4\tb", ""])
                output = self.convert("audacity", table)
                self.assert_events(output, expected)

    def test_every_finding_is_named(self):
        # Line 3 disagrees with line 2, line 4 is a point past the duration
        # with a fifth cell under a header of four, and line 2 reaches above
        # half the sample rate.
        first, second = ("1", "1", "2", "30000"), ("1", "1", "3", "30000")
        header = ("Selection", *self.TIMES, "High Freq (Hz)")
        table = self.tsv(header, first, second, ("2", "61", "61", "", "x"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "row 4: a cell stands after the last column of the header",
                "rows 2 and 3 of one selection disagree",
                "row 2: 30000.000000 Hz is above half the sample rate 48000.000000 Hz",
                "row 4: start 61.000000000 s is not before end 61.000000000 s",
                "row 4: end 61.000000000 s is past the duration 60.000000000 s",
            ],
        )

    def test_undetermined_for_a_missing_required_column(self):
        for label, table, named in [
            ("no end time", "Begin Time (s)\n1\n", "End Time (s)"),
            ("no begin time", "End Time (s)\n1\n", "Begin Time (s)"),
            ("no header", "1\t2\n3\t4\n", "Begin Time (s)"),
        ]:
            with self.subTest(label):
                output = self.convert("raven", table)
                self.assert_not_read(output, f"missing column {named!r}")
        # The column that label_column names is required as well.
        table = self.tsv(self.TIMES, ("1", "2"))
        output = self.convert("raven", table, label_column="Call type")
        self.assert_not_read(output, "missing column 'Call type'")
        for named in self.BIRDNET_HEADER.split(","):
            if named != "Common name":
                with self.subTest(named):
                    header = self.BIRDNET_HEADER.replace(named, "Other")
                    output = self.convert("birdnet", header + self.DETECTION)
                    self.assert_not_read(output, f"missing column {named!r}")
                    self.assertEqual(len(output["reasons"]), 1)
        # A selection table is not a csv result: read as one, its header is
        # one cell that holds tabs, and a tab is no part of a name. By
        # hand: the first tab stands after the nine letters of Selection,
        # and the cell is the nine names of the header with eight tabs. A
        # csv result is no selection table either: its header is one cell
        # that names neither of the two columns.
        cell = len("\t".join(self.HEADER))
        self.assertEqual(cell, 104)
        wrong = (
            "row 1: a header cell: character 10 of 104, U+0009, is no part of a name"
        )
        with self.assertRaises(ValueError) as caught:
            self.convert("birdnet", self.table())
        self.assertEqual(str(caught.exception), wrong)
        output = self.convert("raven", self.BIRDNET_HEADER + self.DETECTION)
        self.assert_not_read(output)
        missing = [f"missing column {c!r}" for c in self.TIMES]
        self.assertEqual(output["reasons"], missing)

    def test_every_missing_column_is_named(self):
        output = self.convert("raven", "Selection\tView\n1\tWaveform 1\n")
        self.assert_not_read(output, "'Begin Time (s)'", "'End Time (s)'")
        self.assertEqual(len(output["reasons"]), 2)

    def test_undetermined_for_several_files_without_the_file_columns(self):
        # Without the file of each row and its offset in that file, the times
        # of a table over several files cannot be counted from the start of
        # each recording.
        header = ("Selection", *self.TIMES)
        row = ("1", "3601.5", "3603")
        for label, more, cells in [
            ("neither column", (), ()),
            ("the file alone", ("Begin File",), ("b.wav",)),
            ("the offset alone", ("File Offset (s)",), ("1.5",)),
        ]:
            with self.subTest(label):
                table = self.tsv((*header, *more), (*row, *cells))
                output = self.convert("raven", table, source_files=2)
                self.assert_not_read(output, "source_files is above 1")
                self.assertEqual(len(output["reasons"]), 1)
                # The same table is read when it is declared to cover one file.
                output = self.convert("raven", table, recording={"duration_s": 7200})
                self.assert_outcome(output, "pass")
        # A label file has no place for a file name.
        output = self.convert("audacity", "1\t2\tsong\n", source_files=2)
        self.assert_not_read(output, "source_files is above 1")

    def test_undetermined_without_a_duration(self):
        for label, recording in [
            ("absent", {"name": "meadow-01.wav", "sample_rate_hz": 48000}),
            ("null", dict(self.RECORDING, duration_s=None)),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **self.case(recording=recording))
                self.assert_outcome(output, "undetermined", "recording.duration_s")
                self.assertEqual(len(output["reasons"]), 1)
                self.assert_events(
                    output, self.example_events(), ["View", "Delta Time (s)"], 3
                )
        # Without the recording object nothing about the recording is declared.
        data = {"format": "audacity", "table": "1\t2\tsong\n", "source_files": 1}
        for label, more in [("no recording", {}), ("null", {"recording": None})]:
            with self.subTest(recording=label):
                output = run(self.NAME, **data, **more)
                self.assert_outcome(output, "undetermined", "recording.duration_s")
                self.assertEqual(len(output["reasons"]), 1)
                expected = [self.event(1, 1.0, 2.0, label="song", recording=None)]
                self.assert_events(output, expected)

    def test_undetermined_without_a_sample_rate_for_a_frequency(self):
        for label, recording in [
            ("absent", {"name": "meadow-01.wav", "duration_s": 60}),
            ("null", dict(self.RECORDING, sample_rate_hz=None)),
        ]:
            with self.subTest(label):
                output = run(self.NAME, **self.case(recording=recording))
                self.assert_outcome(output, "undetermined", "recording.sample_rate_hz")
                self.assertEqual(len(output["reasons"]), 1)
                self.assert_events(
                    output, self.example_events(), ["View", "Delta Time (s)"], 3
                )

    def test_undetermined_for_a_table_with_only_a_header_row(self):
        # By construction: no data row, so no event and no row to collapse.
        for label, fmt, table in [
            ("raven", "raven", "\t".join(self.HEADER) + "\n"),
            ("raven with blank lines", "raven", "\t".join(self.HEADER) + "\n\n  \n"),
            ("birdnet", "birdnet", self.BIRDNET_HEADER + "\n"),
        ]:
            with self.subTest(label):
                output = self.convert(fmt, table)
                self.assert_outcome(output, "undetermined", "no data rows")
                self.assertEqual(len(output["reasons"]), 1)
                self.assertEqual(output["events"], [])
                self.assertEqual(output["rows_collapsed"], 0)

    def test_every_undetermined_check_is_named(self):
        output = run(self.NAME, **self.case(recording=None))
        self.assert_outcome(
            output, "undetermined", "recording.duration_s", "recording.sample_rate_hz"
        )
        self.assertEqual(len(output["reasons"]), 2)

    def test_a_check_without_an_event_is_not_named(self):
        # By construction: nothing is declared about the recording. A table
        # without a data row, or one that is not converted, has no end and no
        # frequency that could have been checked, so its one reason is its own.
        no_rows = "the table has a header row and no data rows"
        for label, fmt, table, reason in [
            ("raven, header only", "raven", "\t".join(self.HEADER) + "\n", no_rows),
            ("birdnet, header only", "birdnet", self.BIRDNET_HEADER + "\n", no_rows),
            (
                "raven, a column missing",
                "raven",
                "Begin Time (s)\tLow Freq (Hz)\n1\t100\n",
                "missing column 'End Time (s)'",
            ),
        ]:
            for recording in (None, {}):
                with self.subTest(label, recording=recording):
                    output = self.convert(fmt, table, recording=recording)
                    self.assert_outcome(output, "undetermined")
                    self.assertEqual(output["reasons"], [reason])
        # By hand: the label on line 1 has a low frequency and no high one,
        # and the label on line 3 has neither. One frequency is enough for the
        # sample rate to be needed, whichever of the two it is.
        no_rate = "recording.sample_rate_hz is not given: no frequency checked"
        for label, pair in [("low alone", "1000\t-1"), ("high alone", "-1\t1000")]:
            with self.subTest(label):
                table = f"1\t2\tsong\n\\\t{pair}\n3\t4\tcall\n"
                output = self.convert("audacity", table, recording={"duration_s": 60})
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [no_rate])
                self.assertEqual(len(output["events"]), 2)
        # Without a frequency in any event the sample rate is not needed.
        output = self.convert(
            "audacity", "1\t2\tsong\n3\t4\tcall\n", recording={"duration_s": 60}
        )
        self.assert_outcome(output, "pass")

    def test_finding_takes_precedence_over_a_null_duration(self):
        # The event on line 2 ends before it starts, and no duration is given.
        table = self.tsv(self.TIMES, ("5", "4.5"))
        output = self.convert("raven", table, recording={"duration_s": None})
        self.assert_outcome(output, "finding", "row 2: start", "recording.duration_s")
        self.assertEqual(len(output["reasons"]), 2)
        self.assertIn("row 2", output["reasons"][0])

    def test_malformed_format_and_table(self):
        for label, changes in [
            ("an unknown format", {"format": "kaleidoscope"}),
            ("a format in capitals", {"format": "Raven"}),
            ("a null format", {"format": None}),
            ("a format that is a list", {"format": ["raven"]}),
            ("a null table", {"table": None}),
            ("a table that is a list", {"table": ["Begin Time (s)\tEnd Time (s)"]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))
        for fmt in ("raven", "audacity", "birdnet"):
            for label, table in [("empty", ""), ("blank", " \n\t\n")]:
                with self.subTest(format=fmt, table=label):
                    with self.assertRaises(ValueError):
                        self.convert(fmt, table)

    # A Raven table for the cells that are not numbers: this header on line 1,
    # this row on line 2 and a row with one other cell on line 3.
    CELLS_HEADER = (*TIMES, "Low Freq (Hz)", "Channel", "File Offset (s)")
    CELLS = ("1", "2", "100", "1", "1")
    CHANNEL = 3  # The place of the channel in that row.

    def with_cell(self, place, cell):
        """Return that table with one cell of line 3 replaced.

        The bad row differs from the good one in that cell alone, so that
        nothing else in it can be at fault.
        """
        bad = (*self.CELLS[:place], cell, *self.CELLS[place + 1 :])
        return self.tsv(self.CELLS_HEADER, self.CELLS, bad)

    def test_malformed_raven_cells_name_the_row(self):
        # By hand: the bad cell is on line 3, and the error names that line and
        # the column of the cell.
        header = self.CELLS_HEADER
        begin, end, low, channel, offset = range(5)
        for label, place, cell in [
            ("a word as a time", begin, "soon"),
            ("a decimal comma", begin, "3,5"),
            ("a blank time", begin, ""),
            ("a begin time of spaces", begin, "  "),
            ("a blank end time", end, ""),
            ("a time that is not finite", end, "inf"),
            ("a time that is minus infinity", begin, "-inf"),
            ("a time that is not a number", begin, "nan"),
            ("a time with an underscore", end, "4_0"),
            ("a time as a fraction", end, "5/2"),
            # float() reads the digits of every script: these are 3, 4.5 and 100.
            ("a time in Arabic-Indic digits", begin, "\u0663"),
            ("a time in Devanagari digits", end, "\u096a.\u096b"),
            ("a frequency in fullwidth digits", low, "\uff11\uff10\uff10"),
            ("a channel in Arabic-Indic digits", channel, "\u0661"),
            ("a word as a frequency", low, "low"),
            ("a decimal comma in a frequency", low, "100,5"),
            ("a frequency that is not finite", low, "inf"),
            ("a word as a channel", channel, "left"),
            ("a word as a file offset", offset, "x"),
            ("a blank file offset", offset, ""),
        ]:
            with self.subTest(label):
                # The error shows the cell without the white space around it.
                wrong = f"^row 3: {re.escape(header[place])} is not a number: "
                wrong += re.escape(repr(cell.strip())) + "$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", self.with_cell(place, cell))
        # A row that ends early has blank cells from there on: here the end.
        with self.assertRaisesRegex(ValueError, "^row 3: End Time .s. is not a number"):
            self.convert("raven", self.tsv(header, self.CELLS, ("3",)))

    def test_raven_channel_is_a_whole_number(self):
        whole = "^row 3: Channel must be a whole number from 0 to 1e15$"
        for cell in ("1.5", "0.9", "-1.5", "-1", "1e-12", "1e-300"):
            with self.subTest(channel=cell):
                with self.assertRaisesRegex(ValueError, whole):
                    self.convert("raven", self.with_cell(self.CHANNEL, cell))
        # By hand: it may be written as 2.0, and the event then has channel 2.
        # Line 2 is on channel 1 and line 3 on channel 2. Each starts at its
        # file offset of 1 s and lasts 2 - 1 = 1 s.
        output = self.convert("raven", self.with_cell(self.CHANNEL, "2.0"))
        events = [self.event(n, 1.0, 2.0, 100.0, channel=n - 1) for n in (2, 3)]
        self.assert_events(output, events)
        # By hand: 20e-1 is 2 as well.
        output = self.convert("raven", self.with_cell(self.CHANNEL, "20e-1"))
        self.assert_events(output, events)
        # The cell is judged as it is written. By hand: each of these is not
        # a whole number, and the float nearest to it is one.
        for cell, near in [
            ("1.00000000000000001", 1.0),
            ("2.0000000000000000000000001", 2.0),
            ("0.99999999999999999999", 1.0),
            ("999999999999999.01", 999999999999999.0),
        ]:
            with self.subTest(channel=cell):
                self.assertEqual(float(cell), near)
                with self.assertRaisesRegex(ValueError, whole):
                    self.convert("raven", self.with_cell(self.CHANNEL, cell))
        # SKILL.md, "Input contract": a channel is a whole number from 0 to
        # 1e15. By hand: 0 and 1e15 are the two ends, and the event of line
        # 3 has that channel; the next whole number after 1e15 is outside.
        top = 10**15
        for cell, channel in [("0", 0), ("-0", 0), ("1e15", top), (str(top), top)]:
            with self.subTest(channel=cell):
                output = self.convert("raven", self.with_cell(self.CHANNEL, cell))
                self.assertEqual(output["events"][1]["channel"], channel)
                self.assertIs(type(output["events"][1]["channel"]), int)
        for cell in ("1000000000000001", "1e16", "-1e16", "1000000000000000.5"):
            with self.subTest(channel=cell):
                wrong = "^row 3: Channel must be 0 or from 1e-300 to 1e15 in size: "
                with self.assertRaisesRegex(ValueError, wrong + repr(cell) + "$"):
                    self.convert("raven", self.with_cell(self.CHANNEL, cell))

    def test_malformed_audacity_lines_name_the_row(self):
        # By hand: a label file has no header, and the error names the line
        # with the fault, counted from 1.
        for label, table, wrong in [
            ("a header row", "start\tend\tlabel\n1\t2\tsong\n", "row 1: a time is"),
            ("a decimal comma", "1\t2\tsong\n3,4\t5,6\tcall\n", "row 2: a time is"),
            ("a label line with one cell", "1\t2\tsong\n3\n", "row 2: a time is"),
            ("a blank start", "1\t2\tsong\n\t3\tcall\n", "row 2: a time is"),
            ("an end that is not finite", "1\tinf\tsong\n", "row 1: a time is"),
            ("Arabic-Indic digits", "\u0661\t\u0662\tsong\n", "row 1: a time is"),
            (
                "a word as a frequency",
                "1\t2\tsong\n\\\tlow\t2000\n",
                "row 2: a frequency is not a number: 'low'",
            ),
            ("one frequency", "1\t2\tsong\n\\\t1000\n", "row 2: a frequency is"),
            # A blank frequency is not an undefined one, which is written -1.
            (
                "a blank low frequency",
                "1\t2\tsong\n\\\t\t6000.0\n",
                "row 2: a frequency is not a number: ''",
            ),
            (
                "frequencies before any label",
                "\\\t1000\t2000\n1\t2\tsong\n",
                "row 1: frequencies without a label line before them",
            ),
            (
                "two frequency lines",
                "1\t2\tsong\n\\\t1\t2\n\\\t1\t2\n",
                "row 3: frequencies without a label line before them",
            ),
            (
                "two frequency lines with spaces",
                "1\t2\tsong\n \\ \t1\t2\n \\ \t1\t2\n",
                "row 3: frequencies without a label line before them",
            ),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(ValueError, "^" + re.escape(wrong)):
                    self.convert("audacity", table)

    def test_malformed_birdnet_cells_name_the_row(self):
        # By hand: the header is on line 1, a good detection on line 2 and the
        # bad one on line 3.
        for label, bad, wrong in [
            (
                "a word as a time",
                "3.0,soon,Parus major,Great Tit,0.5,a.wav",
                "row 3: End (s) is not a number: 'soon'",
            ),
            (
                "a blank start",
                ",6.0,Parus major,Great Tit,0.5,a.wav",
                "row 3: Start (s) is not a number: ''",
            ),
            (
                "a word as a score",
                "3.0,6.0,Parus major,Great Tit,high,a.wav",
                "row 3: Confidence is not a number: 'high'",
            ),
            (
                "a blank score",
                "3.0,6.0,Parus major,Great Tit,,a.wav",
                "row 3: Confidence is not a number: ''",
            ),
            (
                "a score that is not a number",
                "3.0,6.0,Parus major,Great Tit,nan,a.wav",
                "row 3: Confidence is not a number: 'nan'",
            ),
            (
                "a score in Arabic-Indic digits",
                "3.0,6.0,Parus major,Great Tit,\u0660.\u0665,a.wav",
                "row 3: Confidence is not a number: '\u0660.\u0665'",
            ),
        ]:
            with self.subTest(label):
                table = self.BIRDNET_HEADER + self.DETECTION + bad + "\n"
                with self.assertRaisesRegex(ValueError, "^" + re.escape(wrong) + "$"):
                    self.convert("birdnet", table)

    def test_malformed_declarations(self):
        for label, changes in [
            ("no source file", {"source_files": 0}),
            ("a fraction of a file", {"source_files": 1.5}),
            ("a boolean count", {"source_files": True}),
            ("a count as text", {"source_files": "1"}),
            ("a null count", {"source_files": None}),
            ("a recording that is a list", {"recording": []}),
            ("a recording that is a name", {"recording": "meadow-01.wav"}),
            ("a name that is a number", {"recording": {"name": 1}}),
            ("an empty name", {"recording": {"name": ""}}),
            ("a name of spaces", {"recording": {"name": "   "}}),
            ("a zero duration", {"recording": {"duration_s": 0}}),
            ("a negative duration", {"recording": {"duration_s": -60}}),
            ("a duration as text", {"recording": {"duration_s": "60"}}),
            ("a boolean duration", {"recording": {"duration_s": True}}),
            ("an infinite duration", {"recording": {"duration_s": math.inf}}),
            ("a duration past a float", {"recording": {"duration_s": 10**400}}),
            ("a zero sample rate", {"recording": {"sample_rate_hz": 0}}),
            ("a sample rate of nan", {"recording": {"sample_rate_hz": math.nan}}),
            ("a sample rate as text", {"recording": {"sample_rate_hz": "48000"}}),
            ("a sample rate past a float", {"recording": {"sample_rate_hz": 10**400}}),
            ("a label column that is a number", {"label_column": 9}),
            ("a label column that is a list", {"label_column": ["Call type"]}),
            ("an empty label column", {"label_column": ""}),
            ("a label column of spaces", {"label_column": "  "}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))
        # label_column is read for a Raven table only. Present, it must be a
        # string that is not blank in every format: an empty one is not the
        # same as a key that was left out, which gives events without a label.
        tables = {"audacity": "1\t2\tsong\n", "raven": self.table()}
        tables["birdnet"] = self.BIRDNET_HEADER + self.DETECTION
        for fmt, table in tables.items():
            with self.subTest(format=fmt):
                wrong = "^label_column must be text without white space at its "
                wrong += "ends, not blank$"
                for value in (5, "", " ", "\t"):
                    with self.assertRaisesRegex(ValueError, wrong):
                        self.convert(fmt, table, label_column=value)
                output = self.convert(fmt, table, label_column=None)
                self.assert_outcome(output, "pass")
        for fmt in ("audacity", "birdnet"):
            output = self.convert(fmt, tables[fmt], label_column="Call type")
            self.assert_outcome(output, "pass")
        # By hand: without the key the six rows of the worked example give
        # its three events with a label of null, and the column is not
        # carried over.
        output = self.convert("raven", self.table())
        self.assert_outcome(output, "pass")
        expected = [dict(event, label=None) for event in self.example_events()]
        not_carried = ["View", "Delta Time (s)", "Call type"]
        self.assert_events(output, expected, not_carried, collapsed=3)
        # The other optional keys given as empty text are malformed as well.
        for changes in ({"recording": ""}, {"recording": {"duration_s": ""}}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(**changes))

    def test_a_csv_field_of_any_length_is_read(self):
        # By hand: the header is line 1, so the long row is line 2. Its
        # common name has 200000 letters. That column is not read, so its
        # cells have no largest length, and the row is read like any other.
        name = "a" * 200000
        table = f"{self.BIRDNET_HEADER}\n0.0,3.0,Parus major,{name},0.5,a.wav\n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])
        # The same field in quotes, and one of 100000 quotes written twice.
        # By construction: the table has 200000 characters, and the helper
        # holds a few copies of the field. A pattern that keeps a way back
        # for each character of the field, or each pair of quotes, took 150
        # bytes for each, which is 30 MB and 15 MB here; the limit is 20
        # bytes a character.
        for field in (name, '""' * 100000):
            with self.subTest(field=field[:4]):
                row = f'0.0,3.0,Parus major,"{field}",0.5,a.wav'
                table = f"{self.BIRDNET_HEADER}\n{row}\n"
                tracemalloc.start()
                try:
                    output = self.convert("birdnet", table)
                    peak = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                self.assertLess(peak, 4_000_000)
                self.assert_outcome(output, "pass")
                self.assert_events(output, expected, ["Common name"])

    def outcome_of(self, analyze, data):
        """Return the outcome of a table, or the class of the error it raises."""
        try:
            return analyze(data)["outcome"]
        except (ValueError, KeyError) as error:
            return type(error)

    def test_outcome_does_not_depend_on_the_order_of_the_rows(self):
        # docs/skill-contract.md, "Order". By hand, for a Raven table of two
        # source files: a and b are two views of selection 1 in a.wav that
        # agree; c is a view of it that ends later; d is a selection that
        # starts after it ends; e is selection 1 of b.wav; f has a word as
        # its end time and g an end time outside its range. Views that
        # agree pass, a view that disagrees and a start after the end are
        # findings, and a cell that is not read is an error wherever its
        # row stands: before the fourth external review a second view was
        # left out before its cells were all read.
        analyze = load(self.NAME)
        header = ("Selection", *self.TIMES, "File Offset (s)", "Begin File")
        a = b = ("1", "1", "2", "1", "a.wav")
        c = ("1", "1", "3", "1", "a.wav")
        d = ("2", "5", "4", "5", "a.wav")
        e = ("1", "1", "2", "1", "b.wav")
        f = ("1", "1", "soon", "1", "a.wav")
        g = ("1", "1", "1e11", "1", "a.wav")
        low = ("1", "1", "2", "1", "a.wav", "x")  # A word as a low frequency.
        cases = [
            ((a, b), "pass"),
            ((a, b, e), "pass"),
            ((a, c), "finding"),
            ((a, b, c), "finding"),
            ((a, d), "finding"),
            ((a, b, d, e), "finding"),
            ((a, b, c, d, e), "finding"),
            ((a, f), ValueError),
            ((a, g), ValueError),
            ((a, b, f), ValueError),
            ((a, c, f), ValueError),
            ((d, e, g), ValueError),
            ((a, b, c, d, f), ValueError),
            ((a, low), ValueError),
        ]
        for rows, want in cases:
            width = max(map(len, rows))
            columns = (*header, "Low Freq (Hz)")[:width]
            for order in itertools.permutations(rows):
                with self.subTest(rows=rows, order=order):
                    data = {"format": "raven", "table": self.tsv(columns, *order)}
                    data.update(source_files=2, recording={"duration_s": 60})
                    self.assertEqual(self.outcome_of(analyze, data), want)
        # A table that is not converted is not read, in any order. By hand:
        # two recordings without File Offset (s), and a word as an end time.
        header = ("Selection", *self.TIMES, "Begin File")
        rows = [("1", "1", "2", "a.wav"), ("1", "1", "2", "b.wav")]
        rows.append(("1", "1", "soon", "a.wav"))
        for order in itertools.permutations(rows):
            with self.subTest(order=order):
                data = {"format": "raven", "table": self.tsv(header, *order)}
                data.update(source_files=1, recording={"duration_s": 60})
                self.assertEqual(self.outcome_of(analyze, data), "undetermined")
        # The same for a table whose rows cannot be attributed. By hand:
        # one path under two names, a row without a name, and a word as an
        # end time.
        header = ("Selection", *self.TIMES, "File Offset (s)")
        header += ("Begin File", "Begin Path")
        rows = [
            ("1", "1", "2", "1", "a.wav", "/x"),
            ("2", "1", "2", "1", "b.wav", "/x"),
        ]
        rows += [("1", "1", "2", "1", "", "/x"), ("3", "1", "soon", "1", "a.wav", "/x")]
        for order in itertools.permutations(rows):
            with self.subTest(order=order):
                data = {"format": "raven", "table": self.tsv(header, *order)}
                data.update(source_files=2, recording={"duration_s": 60})
                self.assertEqual(self.outcome_of(analyze, data), "undetermined")
        # A label file is read by line, and a frequency line belongs to the
        # label line above it, so the two move together. By hand: a label
        # with its frequencies, a label without, a label that starts where
        # it ends, and a label with a word as its end time.
        good = ["1\t2\tsong\n\\\t100\t200\n", "3\t4\tcall\n"]
        point, word = "5\t5\tsong\n", "7\tsoon\tsong\n"
        for units, want in [
            (good, "pass"),
            ([*good, point], "finding"),
            ([*good, word], ValueError),
            ([*good, point, word], ValueError),
        ]:
            for order in itertools.permutations(units):
                with self.subTest(units=units, order=order):
                    data = {"format": "audacity", "table": "".join(order)}
                    data.update(source_files=1, recording=dict(self.RECORDING))
                    self.assertEqual(self.outcome_of(analyze, data), want)
        # A csv result. By hand: two detections of a.wav, one of b.wav,
        # which is a second recording where one source file is declared,
        # one that ends before it starts, and one with a score of nan.
        good = ["0,3,Parus major,b,0.5,a.wav", "3,6,Parus major,b,0.9,a.wav"]
        other = "0,3,Parus major,b,0.5,b.wav"
        back, bad = "9,6,Parus major,b,0.5,a.wav", "6,9,Parus major,b,nan,a.wav"
        for rows, want in [
            (good, "pass"),
            ([*good, other], "finding"),
            ([*good, back], "finding"),
            ([*good, bad], ValueError),
            ([*good, other, back, bad], ValueError),
        ]:
            for order in itertools.permutations(rows):
                with self.subTest(rows=rows, order=order):
                    table = "\n".join((self.BIRDNET_HEADER, *order)) + "\n"
                    data = {"format": "birdnet", "table": table}
                    data.update(source_files=1, recording={"duration_s": 60})
                    self.assertEqual(self.outcome_of(analyze, data), want)

    def test_a_long_table_in_random_orders(self):
        # By hand: selections 1 to 4 of a.wav in two views each, which
        # agree, three rows without a selection number, and selection 9,
        # which starts after it ends. In any order that is 4 + 3 + 1 = 8
        # events, 4 rows collapsed and one finding. With one more row that
        # has a word as its begin time the table is not read in any order.
        analyze = load(self.NAME)
        header = ("Selection", *self.TIMES, "Begin File", "File Offset (s)")
        rows = []
        for k in range(1, 5):
            rows += [(str(k), str(k), str(k + 1), "a.wav", str(k))] * 2
        rows += [("", "10", "11", "a.wav", "10")] * 3
        rows.append(("9", "20", "19", "a.wav", "20"))
        bad = ("5", "soon", "31", "a.wav", "30")
        shuffled = random.Random(20261226)
        seen = set()
        for _ in range(300):
            order = shuffled.sample(rows, len(rows))
            seen.add(tuple(order))
            data = {"format": "raven", "table": self.tsv(header, *order)}
            data.update(source_files=1, recording={"duration_s": 60})
            output = analyze(data)
            self.assert_outcome(output, "finding", "start 20.000000000 s is not before")
            self.assertEqual(len(output["reasons"]), 1)
            self.assertEqual(len(output["events"]), 8)
            self.assertEqual(output["rows_collapsed"], 4)
            at = shuffled.randrange(len(order) + 1)
            data["table"] = self.tsv(header, *order[:at], bad, *order[at:])
            with self.assertRaisesRegex(ValueError, "Begin Time .s. is not a number"):
                analyze(data)
        # The loop must not pass because it tried one order 300 times.
        self.assertGreater(len(seen), 290)

    # Every character that Python takes for white space, and characters that
    # are no part of a name: format characters, among them the byte order
    # mark, the zero-width space and two marks of direction, two control
    # characters, and a variation selector, which str.isprintable() lets by.
    WHITE = [chr(code) for code in range(sys.maxunicode + 1) if chr(code).isspace()]
    UNSEEN = ["\ufeff", "\u200b", "\u2060", "\u200e", "\u202e", "\u00ad", "\x00"]
    UNSEEN += ["\x7f", "\ufe0f"]
    # The spaces of Unicode, which are the white space of the category Zs,
    # and the two joiners: part of a name inside it and not at its ends.
    SPACES = [w for w in WHITE if unicodedata.category(w) == "Zs"]
    JOINERS = ["\u200c", "\u200d"]
    # Letters with and without marks, letters whose case folding is longer
    # than the letter, combining marks, digits and punctuation.
    LETTERS = list("aAeEkKs(/.-_1") + ["\u00e9", "\u00c5", "\u212b", "\u2126", "\u01c6"]
    LETTERS += ["\u00df", "\u1e9e", "\u0130", "\ufb01", "\u1fb3", "\u03b9", "\u1e69"]
    LETTERS += ["\u0301", "\u0308", "\u0323", "\u0345", "\u0327", "\uff28"]

    def texts(self, count, alphabet):
        """Return generated texts of up to twelve characters of an alphabet."""
        generated = random.Random(20261226)
        return [
            "".join(generated.choices(alphabet, k=generated.randrange(13)))
            for _ in range(count)
        ]

    @staticmethod
    def core(text):
        """Return a text without the white space at its ends, in NFC."""
        start, stop = 0, len(text)
        while start < stop and text[start].isspace():
            start += 1
        while stop > start and text[stop - 1].isspace():
            stop -= 1
        return unicodedata.normalize("NFC", text[start:stop])

    @classmethod
    def name_form(cls, text):
        """Return the form of a name, None for a blank one, ValueError otherwise.

        docs/skill-contract.md, "Text", written out a second time: the text
        without the white space at its ends, in NFC, is a name when it has at
        most 1000 characters and first_fault of the scaffold, which goes by
        the Unicode category of each character, finds none at fault.
        """
        core = cls.core(text)
        if len(core) > 1000 or first_fault(core):
            return ValueError
        return core or None

    @classmethod
    def refusal(cls, where, text):
        """Return the error for a text that is not blank and is no name."""
        core = cls.core(text)
        if len(core) > 1000:
            return f"{where} must be at most 1000 characters"
        return fault_text(where, core)

    def test_a_name_has_one_form(self):
        # docs/skill-contract.md, "Text". By property, against the second
        # writing above, on generated texts that mix letters, combining
        # marks, spaces, joiners, every kind of white space and characters
        # that are no part of a name: a text is either refused in both of
        # its Unicode spellings, with one error that names the first such
        # character, or both give one form. That form is a fixed point, is
        # in NFC, and does not change with white space at either end.
        self.assertGreaterEqual(len(self.WHITE), 25)
        for known in "\t\n\x0b\x0c\x1c\x85\u00a0\u2028\u3000":
            self.assertIn(known, self.WHITE)
        # By hand, from the list of docs/skill-contract.md: the 17 spaces.
        spaces = " \u00a0\u1680\u202f\u205f\u3000"
        spaces += "".join(map(chr, range(0x2000, 0x200B)))
        self.assertEqual(sorted(self.SPACES), sorted(spaces))
        self.assertEqual(self.SPACES[0], " ")
        form = load(self.NAME).__globals__["form"]
        generated = random.Random(4)
        plain = self.texts(3000, self.LETTERS + [" "] * 4)
        inside = self.texts(3000, self.LETTERS + self.SPACES + self.JOINERS * 4)
        hostile = self.LETTERS + self.WHITE + self.UNSEEN + self.JOINERS
        hostile = self.texts(3000, hostile)
        kinds = {"name": 0, "blank": 0, "refused": 0}
        held = {"another space": 0, "two spaces in a row": 0, "a joiner": 0}
        held["a joiner at an end"] = 0
        for text in plain + inside + hostile:
            with self.subTest(text=text):
                want = self.name_form(text)
                spellings = [
                    text,
                    *(unicodedata.normalize(s, text) for s in ("NFC", "NFD")),
                ]
                if want is ValueError:
                    kinds["refused"] += 1
                    wrong = self.refusal("x", text)
                    held["a joiner at an end"] += wrong.endswith("at an end of it")
                    for spelling in spellings:
                        with self.assertRaises(ValueError) as caught:
                            form(spelling, "x")
                        self.assertEqual(str(caught.exception), wrong)
                    continue
                kinds["name" if want else "blank"] += 1
                ends = generated.choice(self.WHITE), generated.choice(self.WHITE)
                for spelling in (*spellings, ends[0] + text + ends[1]):
                    self.assertEqual(form(spelling, "x"), want)
                if want:
                    self.assertEqual(form(want, "x"), want)
                    self.assertEqual(unicodedata.normalize("NFC", want), want)
                    spaces = [c in self.SPACES for c in want]
                    held["another space"] += any(c in want for c in self.SPACES[1:])
                    pairs = itertools.pairwise(spaces)
                    held["two spaces in a row"] += any(map(all, pairs))
                    held["a joiner"] += any(j in want for j in self.JOINERS)
        # The loop must not pass on texts of one kind, or on names without
        # what the rule is about.
        for kind, count in (kinds | held).items():
            self.assertGreater(count, 400, kind)
        # By hand: case and every character of a name count. A space of
        # any kind, several of them and a joiner inside a name are part of
        # it and are not changed.
        self.assertEqual(form(" cafe\u0301.wav\u3000", "x"), "caf\u00e9.wav")
        self.assertEqual(form("\u00a0a b\u2003", "x"), "a b")
        self.assertNotEqual(form("A.wav", "x"), form("a.wav", "x"))
        for name in ("a\u00a0b", "a  b", "a\u3000b", "a \u00a0\u3000b", "a\u200cb"):
            self.assertEqual(form(name, "x"), name)
        for name in ("a\u200d\u200cb", "a \u200d b", *REAL_NAMES.values()):
            self.assertEqual(form(name, "x"), name)
        for blank in ("", " ", "\u00a0", "\u2003\t", "\x1c\n"):
            self.assertIsNone(form(blank, "x"))
        # Not blank and no name: a character that is no part of one,
        # wherever it stands, white space inside that is no space, a
        # joiner at an end, also beside a space, and a text of more than
        # 1000 characters. By hand: the error names the first such
        # character by its place, counted from 1 in NFC, and its code
        # point.
        refused = [
            ("a\u200b.wav", "character 2 of 6, U+200B, is no part of a name"),
            ("\ufeffa.wav", "character 1 of 6, U+FEFF, is no part of a name"),
            ("a.wav\u200b", "character 6 of 6, U+200B, is no part of a name"),
            ("\u200b", "character 1 of 1, U+200B, is no part of a name"),
            ("\x00", "character 1 of 1, U+0000, is no part of a name"),
            ("\x7f", "character 1 of 1, U+007F, is no part of a name"),
            ("a\tb", "character 2 of 3, U+0009, is no part of a name"),
            ("a\nb", "character 2 of 3, U+000A, is no part of a name"),
            ("a\u2028b", "character 2 of 3, U+2028, is no part of a name"),
            ("a\u00adb", "character 2 of 3, U+00AD, is no part of a name"),
            ("\u2060", "character 1 of 1, U+2060, is no part of a name"),
            ("a\ufe0f", "character 2 of 2, U+FE0F, is no part of a name"),
            ("a\u034fb\u200b", "character 2 of 4, U+034F, is no part of a name"),
            ("e\u0301\u200bx", "character 2 of 3, U+200B, is no part of a name"),
            ("a\U000e0001", "character 2 of 2, U+E0001, is no part of a name"),
        ]
        end = "is no part of a name at an end of it"
        refused += [
            ("\u200ca", f"character 1 of 2, U+200C, {end}"),
            ("a\u200d", f"character 2 of 2, U+200D, {end}"),
            ("\u200d", f"character 1 of 1, U+200D, {end}"),
            ("a \u200d", f"character 3 of 3, U+200D, {end}"),
            (" \u200d a ", f"character 1 of 3, U+200D, {end}"),
            ("a\tb\u200d", "character 2 of 4, U+0009, is no part of a name"),
        ]
        for text, wrong in refused:
            with self.subTest(refused=text):
                with self.assertRaises(ValueError) as caught:
                    form(text, "row 5: File")
                self.assertEqual(str(caught.exception), f"row 5: File: {wrong}")
        for text in ("a" * 1001, "e\u0301" * 1001, "\u200b" * 1001):
            with self.subTest(refused=text[:9]):
                with self.assertRaises(ValueError) as caught:
                    form(text, "row 5: File")
                wrong = "row 5: File must be at most 1000 characters"
                self.assertEqual(str(caught.exception), wrong)
        # By hand: the length is counted in NFC. 1000 letters e, each with a
        # combining acute accent, are 2000 code points and 1000 characters.
        self.assertEqual(form("a" * 1000, "x"), "a" * 1000)
        self.assertEqual(form("e\u0301" * 1000, "x"), "\u00e9" * 1000)

    # Each place where the helper reads a name. In the Raven table the header
    # is line 1 and the row line 2; the csv result holds the text on line 2
    # and the label file on line 1.
    CELLS_OF_NAMES = ("Selection", "Begin File", "Begin Path", "Call", "a header cell")
    CELLS_OF_NAMES += ("the label", "File", "Scientific name")
    NAMES_OF_THE_CALLER = ("label_column", "recording.name")
    # The key of an event that carries the name read at a place.
    CARRIED = {"Begin File": "recording", "Call": "label", "the label": "label"}
    CARRIED.update({"File": "recording", "Scientific name": "label"})
    CARRIED["recording.name"] = "recording"

    def name_at(self, place, text):
        """Return the input with a text at a place where a name is read."""
        header = ["Selection", *self.TIMES, "File Offset (s)"]
        header += ["Begin File", "Begin Path", "Call", "Note"]
        row = ["7", "1", "2", "1", "a.wav", "/d/a.wav", "song", "x"]
        data = {"format": "raven", "source_files": 1, "label_column": "Call"}
        data["recording"] = {"duration_s": 60}
        if place in ("Selection", "Begin File", "Begin Path", "Call"):
            row[header.index(place)] = text
        elif place == "a header cell":
            header[-1] = text
        elif place == "label_column":
            header[6], data["label_column"] = text, text
        elif place == "recording.name":
            del header[4:6], row[4:6]
            data["recording"]["name"] = text
        data["table"] = self.tsv(header, row)
        if place == "the label":
            data.update(format="audacity", table=f"1\t2\t{text}\n")
        elif place in ("File", "Scientific name"):
            cells = {"File": "a.wav", "Scientific name": "Parus major"}
            cells[place] = text
            table = f'0,3,"{cells["Scientific name"]}",b,0.5,"{cells["File"]}"\n'
            data.update(format="birdnet", table=self.BIRDNET_HEADER + "\n" + table)
        return data

    def carried(self, output, place):
        """Return the name that the output carries for a place, or None."""
        if place == "a header cell":
            return output["columns_not_carried"][-1]
        key = self.CARRIED.get(place)
        return output["events"][0][key] if key else None

    def where(self, place):
        """Return how an error names a place where a name is read."""
        if place in self.NAMES_OF_THE_CALLER:
            return place
        if place in ("a header cell", "the label"):
            return f"row 1: {place}"
        return f"row 2: {place}"

    def test_every_name_is_read_in_that_form(self):
        # docs/skill-contract.md, "Text": every name that the helper reads
        # is put in its one form where it is read, and that form is what
        # the output carries. By hand: `cafe` with a combining accent, a
        # space and `x` is `café x` with one letter é; a cell is found with
        # any white space at its ends. A name of the caller is not a cell:
        # with white space at an end it is malformed. A selection number, a
        # path beside a name and label_column are compared and not carried.
        analyze = load(self.NAME)
        written, want = "cafe\u0301 x", "caf\u00e9 x"
        in_a_line = [w for w in self.WHITE if w not in "\t\n\r"]
        names = [(written, want), (want, want), ("a" * 1000, "a" * 1000)]
        # By hand: 1000 characters are a name, counted in NFC.
        names.append(("e\u0301" * 1000, "\u00e9" * 1000))
        # A space of any kind and a joiner are part of a name inside it,
        # and so are several together. By hand, from UnicodeData.txt: NFC
        # writes the en quad U+2000 as the en space U+2002 and the em quad
        # U+2001 as the em space U+2003, and every other space as it is.
        for s in self.SPACES + self.JOINERS:
            same = {"\u2000": "\u2002", "\u2001": "\u2003"}.get(s, s)
            self.assertEqual(unicodedata.normalize("NFC", s), same)
            names.append((f"a{s}b", f"a{same}b"))
            names.append((f"a{s}{s} {s}b", f"a{same}{same} {same}b"))
        # No name: a character that is no part of one at either end or
        # inside, white space inside that is no space, a joiner at an end
        # and 1001 characters. The error names the place and, but for the
        # length, the first such character: `refusal` above says which.
        hostile = [f"a{w}b" for w in in_a_line if w not in self.SPACES]
        for u in self.UNSEEN:
            hostile += [u + written, written + u, f"ca{u}fe", u]
        for j in self.JOINERS:
            hostile += [j + written, written + j, j, f"{j}a b{j}"]
        hostile += ["a" * 1001, "e\u0301" * 1001]
        self.assertEqual(len(names), 4 + 2 * 19)
        self.assertEqual(len(hostile), 9 + 4 * 9 + 4 * 2 + 2)
        for place in self.CELLS_OF_NAMES + self.NAMES_OF_THE_CALLER:
            where = self.where(place)
            shows = place == "a header cell" or place in self.CARRIED
            for text, form in names:
                with self.subTest(place=place, text=text[:9]):
                    output = analyze(self.name_at(place, text))
                    self.assert_outcome(output, "pass")
                    self.assertEqual(
                        self.carried(output, place), form if shows else None
                    )
            for w in in_a_line:
                with self.subTest(place=place, around=w):
                    data = self.name_at(place, f"{w}{written}{w} {w}")
                    if place in self.NAMES_OF_THE_CALLER:
                        ends = f"^{re.escape(place)} must be text without white space"
                        with self.assertRaisesRegex(ValueError, ends):
                            analyze(data)
                        continue
                    output = analyze(data)
                    self.assert_outcome(output, "pass")
                    self.assertEqual(
                        self.carried(output, place), want if shows else None
                    )
            for text in hostile:
                with self.subTest(place=place, text=text[:9]):
                    with self.assertRaises(ValueError) as caught:
                        analyze(self.name_at(place, text))
                    self.assertEqual(str(caught.exception), self.refusal(where, text))

    def test_names_as_they_are_really_written_are_converted(self):
        # The last review: a Persian word and a Persian folder with the
        # zero-width non-joiner U+200C, a Sinhala file name with the joiner
        # U+200D, a Japanese file name with the ideographic space U+3000
        # and a file name with two spaces in a row were refused. Each is a
        # name at every place where one is read, and the output carries it
        # as it is written: it is in NFC and has no white space at an end.
        analyze = load(self.NAME)
        self.assertEqual(len(REAL_NAMES), 5)
        for said, name in REAL_NAMES.items():
            self.assertEqual(unicodedata.normalize("NFC", name), name)
            self.assertEqual(name.strip(), name)
            for place in self.CELLS_OF_NAMES + self.NAMES_OF_THE_CALLER:
                with self.subTest(name=said, place=place):
                    output = analyze(self.name_at(place, name))
                    self.assert_outcome(output, "pass")
                    shows = place == "a header cell" or place in self.CARRIED
                    self.assertEqual(
                        self.carried(output, place), name if shows else None
                    )
            # By hand: a table with Begin Path and no Begin File, whose
            # label column is called by the name as well. The path is the
            # recording of the event of line 2, and no column is left out.
            with self.subTest(name=said, place="Begin Path alone"):
                table = self.tsv(
                    (*self.TIMES, "Begin Path", name), ("1", "2", name, name)
                )
                output = self.convert("raven", table, label_column=name)
                self.assert_outcome(output, "pass")
                event = self.event(2, 1.0, 2.0, label=name, recording=name)
                self.assert_events(output, [event])
        # By hand: the five names as the files and the species of five
        # detections of one csv result, on lines 2 to 6. No two of them
        # look alike, so they are five recordings and five labels.
        rows = [
            f'{k},{k + 1},"{name}",b,0.5,"{name}"'
            for k, name in enumerate(REAL_NAMES.values())
        ]
        table = "\n".join((self.BIRDNET_HEADER, *rows))
        output = self.convert("birdnet", table, source_files=5)
        self.assert_outcome(output, "pass")
        events = [
            self.event(2 + k, float(k), k + 1.0, None, None, name, 0.5, name)
            for k, name in enumerate(REAL_NAMES.values())
        ]
        self.assert_events(output, events, ["Common name"])

    def test_two_names_that_look_alike_are_refused_together(self):
        # docs/skill-contract.md, "Text": two names of one kind that differ
        # and have one look, which is the name without its joiners and
        # with each run of spaces as one space, are neither two things nor
        # one: the input is malformed, and the error shows both, the one
        # that is first by code points first, with what does not show
        # written as an escape. By hand, for each pair: where the two
        # first differ, the space U+0020 is before every letter and digit,
        # and a letter is before U+00A0, U+200C, U+200D, U+2003 and U+3000.
        analyze = load(self.NAME)
        pairs = [
            ("rec 01.wav", "rec  01.wav", r"'rec  01.wav' and 'rec 01.wav'"),
            ("ab", "a\u200cb", r"'ab' and 'a\u200cb'"),
            ("a\u200db", "ab", r"'ab' and 'a\u200db'"),
            ("a\u200cb", "a\u200db", r"'a\u200cb' and 'a\u200db'"),
            ("a\u00a0b", "a b", r"'a b' and 'a\xa0b'"),
            ("a b", "a\u3000b", r"'a b' and 'a\u3000b'"),
            # Without its joiner the first is `e` and a combining accent,
            # which is the one letter of the second in NFC.
            ("e\u200c\u0301", "\u00e9", "'e\\u200c\u0301' and '\u00e9'"),
            # In NFD and with an em space: the error shows the form in NFC.
            (
                "caf\u00e9 x",
                "cafe\u0301\u2003x",
                "'caf\u00e9 x' and 'caf\u00e9\\u2003x'",
            ),
            # Names as they are really written, beside the same name
            # without its joiner, or with one space for two.
            (
                REAL_NAMES["a file name with two spaces"],
                "rec 01.wav",
                r"'rec  01.wav' and 'rec 01.wav'",
            ),
            (
                REAL_NAMES["a Japanese file name with U+3000"],
                "\u9332\u97f3 01.wav",
                "'\u9332\u97f3 01.wav' and '\u9332\u97f3\\u300001.wav'",
            ),
            (
                REAL_NAMES["a Persian word with U+200C"],
                "\u0645\u06cc\u062e\u0648\u0627\u0646\u062f",
                (
                    "'\u0645\u06cc\u062e\u0648\u0627\u0646\u062f' and "
                    "'\u0645\u06cc\\u200c\u062e\u0648\u0627\u0646\u062f'"
                ),
            ),
        ]

        def tables(a, b):
            """Return, for each kind of name, the inputs whose lines 2 and 3 (in a
            label file 1 and 2) hold the names a and b of that kind."""
            offset = (*self.TIMES, "File Offset (s)")
            raven = {"format": "raven", "source_files": 2}
            one = {"format": "raven", "source_files": 1}  # No file column.
            csv_rows = '0,3,"{}",b,0.5,"{}"\n3,6,"{}",b,0.5,"{}"\n'
            birdnet = {"format": "birdnet", "source_files": 2}

            def tsv(header, *last):
                rows = [("1", "2", "1", last[0]), ("3", "4", "3", last[1])]
                return self.tsv((*offset, *header), *rows)

            def csv_result(*cells):
                return self.BIRDNET_HEADER + "\n" + csv_rows.format(*cells)

            # Two recordings are named by the file column that holds them.
            yield "Begin File", dict(raven, table=tsv(["Begin File"], a, b))
            yield "Begin Path", dict(raven, table=tsv(["Begin Path"], a, b))
            yield "File", dict(birdnet, table=csv_result("x", a, "x", b))
            yield "label", dict(one, table=tsv(["Call"], a, b), label_column="Call")
            yield "label", dict(birdnet, table=csv_result(a, "f.wav", b, "f.wav"))
            labels = f"1\t2\t{a}\n3\t4\t{b}\n"
            yield "label", {"format": "audacity", "table": labels, "source_files": 1}
            yield "Selection", dict(one, table=tsv(["Selection"], a, b))

        for first, second, shown in pairs:
            form = [unicodedata.normalize("NFC", name) for name in (first, second)]
            self.assertNotEqual(*form)
            self.assertEqual(look_of(form[0]), look_of(form[1]))
            for a, b in ((first, second), (second, first)):
                for kind, data in tables(a, b):
                    with self.subTest(kind=kind, a=a, b=b, format=data["format"]):
                        wrong = f"{kind} {shown} differ only in spaces or joiners"
                        with self.assertRaises(ValueError) as caught:
                            analyze(dict(data, recording={"duration_s": 60}))
                        self.assertEqual(str(caught.exception), wrong)
            # Each of the two is a name: beside a name of another look,
            # or beside itself in the other Unicode spelling, the table is
            # converted and the events hold the form of each cell.
            other = unicodedata.normalize("NFD", first)
            for a, b in ((first, "zz"), ("zz", second), (first, other)):
                for kind, data in tables(a, b):
                    if kind == "Selection" and b == other:
                        continue  # Two rows of one selection whose times differ.
                    with self.subTest(kind=kind, a=a, b=b, format=data["format"]):
                        output = analyze(dict(data, recording={"duration_s": 60}))
                        self.assert_outcome(output, "pass")
                        self.assertEqual(len(output["events"]), 2)
                        if kind != "Selection":
                            key = "label" if kind == "label" else "recording"
                            names = [event[key] for event in output["events"]]
                            want = [unicodedata.normalize("NFC", x) for x in (a, b)]
                            self.assertEqual(names, want)
        # Names of two kinds are not compared: a recording, a label and a
        # selection that look alike are no pair. By hand: one event.
        header = ("Selection", *self.TIMES, "Begin File", "Call")
        table = self.tsv(header, ("a b", "1", "2", "a\u00a0b", "a  b"))
        output = self.convert("raven", table, label_column="Call")
        self.assert_outcome(output, "pass")
        event = self.event(2, 1.0, 2.0, label="a  b", recording="a\u00a0b")
        self.assert_events(output, [event])
        # A pair is malformed whatever else the rows hold: here line 3 is
        # a point as well, which alone is a finding.
        table = self.BIRDNET_HEADER + "\n0,3,x,b,0.5,ab\n3,3,x,b,0.5,a\u200cb\n"
        wrong = r"File 'ab' and 'a\u200cb' differ only in spaces or joiners"
        with self.assertRaises(ValueError) as caught:
            self.convert("birdnet", table, source_files=2)
        self.assertEqual(str(caught.exception), wrong)
        # More than two names of one look: the error shows the first two
        # by code points, whatever the order of the rows. By hand: `a b`
        # is before `a\xa0b`, which is before `a\u2003b`.
        for order in itertools.permutations(("a\u2003b", "a b", "a\u00a0b")):
            with self.subTest(order=order):
                table = "".join(f"1\t2\t{label}\n" for label in order)
                wrong = r"label 'a b' and 'a\xa0b' differ only in spaces or joiners"
                with self.assertRaises(ValueError) as caught:
                    self.convert("audacity", table)
                self.assertEqual(str(caught.exception), wrong)
        # The error shows two names of 1000 characters at most, each
        # character written as six at most here. By hand: `x`, 998 joiners
        # and `y` beside `xy`.
        long = "x" + "\u200d" * 998 + "y"
        table = f"1\t2\txy\n3\t4\t{long}\n"
        with self.assertRaises(ValueError) as caught:
            self.convert("audacity", table)
        wrong = (
            "label 'xy' and 'x"
            + "\\u200d" * 998
            + "y' differ only in spaces or joiners"
        )
        self.assertEqual(str(caught.exception), wrong)
        # The cells of a file column are compared before the recordings
        # are counted, so a table that would not be converted for another
        # reason is refused as well, and no reason counts the two as two
        # recordings. Here: two file cells without a file offset.
        rows = ("1", "2", "ab"), ("3", "4", "a\u200cb")
        wrong = r"Begin File 'ab' and 'a\u200cb' differ only in spaces or joiners"
        with self.assertRaises(ValueError) as caught:
            self.convert("raven", self.tsv((*self.TIMES, "Begin File"), *rows))
        self.assertEqual(str(caught.exception), wrong)
        # `Begin Path` beside `Begin File` is compared too. By hand: the
        # two paths first differ after `/a `, where a space is before `b`.
        both = (*self.TIMES, "File Offset (s)", "Begin File", "Begin Path")
        wrong = "Begin Path '/a  b/f' and '/a b/f' differ only in spaces or joiners"
        for names in (("x.wav", "y.wav"), ("x.wav", "x.wav")):
            with self.subTest(names=names):
                rows = [("1", "2", "1", names[0], "/a b/f")]
                rows.append(("3", "4", "3", names[1], "/a  b/f"))
                with self.assertRaises(ValueError) as caught:
                    self.convert("raven", self.tsv(both, *rows), source_files=2)
                self.assertEqual(str(caught.exception), wrong)
        # The label of a view that is left out is compared as well, with the
        # label of its own selection and with that of another one, wherever
        # its row stands. By hand: rows of selection 1 share their times, and
        # `a  b` is before `a b` by code points. In some orders only labels
        # that are left out look alike. A label that is alone in its look
        # leaves the finding that the views of selection 1 disagree.
        header = ("Selection", *self.TIMES, "Call")
        wrong = "label 'a  b' and 'a b' differ only in spaces or joiners"
        for labels, alike in [
            ((("1", "a b"), ("1", "a  b")), True),
            ((("1", "x"), ("1", "a b"), ("2", "a  b")), True),
            ((("1", "x"), ("1", "a b"), ("1", "a  b")), True),
            ((("1", "x"), ("1", "a b"), ("2", "y"), ("2", "a  b")), True),
            ((("1", ""), ("1", "a b"), ("2", "a  b")), True),
            ((("1", "x"), ("1", "a b"), ("2", "a b")), False),
            ((("1", "a b"), ("1", ""), ("2", "a c")), False),
        ]:
            for order in itertools.permutations(labels):
                with self.subTest(order=order):
                    rows = [(one, one, "9", label) for one, label in order]
                    data = {"format": "raven", "table": self.tsv(header, *rows)}
                    data.update(source_files=1, label_column="Call")
                    data.update(recording={"duration_s": 60})
                    if alike:
                        with self.assertRaises(ValueError) as caught:
                            analyze(data)
                        self.assertEqual(str(caught.exception), wrong)
                    else:
                        self.assert_outcome(analyze(data), "finding", "disagree")
        # A file cell and a path that look alike are of two kinds.
        rows = [("1", "2", "1", "a b", "a  b")]
        self.assert_outcome(self.convert("raven", self.tsv(both, *rows)), "pass")
        # The labels and the `Selection` cells are read only in a table
        # that is converted, as every cell that is not a file cell: here
        # source_files is above 1 and the table names no file.
        rows = ("ab", "1", "2", "ab"), ("a\u200cb", "3", "4", "a\u200cb")
        table = self.tsv(("Selection", *self.TIMES, "Call"), *rows)
        output = self.convert("raven", table, source_files=2, label_column="Call")
        self.assert_not_read(output)
        reason = "source_files is above 1 without Begin File and File Offset (s)"
        self.assertEqual(output["reasons"], [reason])

    def test_the_error_for_a_name_gives_the_place_and_the_code_point(self):
        # docs/skill-contract.md, "Text": the error for a text that is no
        # name says what to change, in the same words wherever the name is
        # read. By hand: `meadow`, a soft hyphen and `-01.wav` are 6 + 1 +
        # 7 = 14 characters, and the soft hyphen U+00AD is the seventh.
        analyze = load(self.NAME)
        for place in self.CELLS_OF_NAMES + self.NAMES_OF_THE_CALLER:
            for text, wrong in [
                (
                    "meadow\u00ad-01.wav",
                    "character 7 of 14, U+00AD, is no part of a name",
                ),
                # The place is counted in NFC: é is one character.
                (
                    "cafe\u0301\u200b.wav",
                    "character 5 of 9, U+200B, is no part of a name",
                ),
                # The first of two is named.
                ("a\u200b\x00b", "character 2 of 4, U+200B, is no part of a name"),
                # A code point above U+FFFF has five digits.
                ("ab\U000e0001", "character 3 of 3, U+E0001, is no part of a name"),
                (
                    "\u200dab",
                    "character 1 of 3, U+200D, is no part of a name at an end of it",
                ),
                (
                    "ab\u200c",
                    "character 3 of 3, U+200C, is no part of a name at an end of it",
                ),
            ]:
                with self.subTest(place=place, text=text):
                    with self.assertRaises(ValueError) as caught:
                        analyze(self.name_at(place, text))
                    self.assertEqual(
                        str(caught.exception), f"{self.where(place)}: {wrong}"
                    )
        # A cell is read without the white space around it, and the place
        # is counted in what is left: by hand, the tab-separated cell
        # `  a<U+00AD>b ` is three characters, the soft hyphen the second.
        table = self.tsv((*self.TIMES, "Begin File"), ("1", "2", "  a\u00adb\u3000"))
        wrong = "row 2: Begin File: character 2 of 3, U+00AD, is no part of a name"
        with self.assertRaises(ValueError) as caught:
            self.convert("raven", table)
        self.assertEqual(str(caught.exception), wrong)

    def test_a_header_is_found_with_white_space_around_it_and_refused_otherwise(self):
        # The fourth external review: a no-break space after High Freq (Hz)
        # left the column out, and its check with it. By hand: 26000 Hz is
        # above half of 48000 Hz, which is the one finding of line 2, and
        # every column is carried. Each kind of white space stands at
        # either end of the name: the cell is read without it. No column
        # is left out in silence in any other case. With another space, or
        # two, in place of the space inside the name, and with a joiner
        # inside a word, the cell is another name with the letters of High
        # Freq (Hz): the table is not converted, and the reason shows the
        # name in NFC. With white space that is no space in that place,
        # with a character that is no part of a name at either end or
        # inside a word, and with a joiner at an end, the header cell is
        # no name, which is malformed. A tab and the two line ends cannot
        # stand in a cell of a tab-separated line.
        analyze = load(self.NAME)
        reason = "row 2: 26000.000000 Hz is above half the sample rate 48000.000000 Hz"
        raven = (*self.TIMES, "Low Freq (Hz)")
        in_a_line = [w for w in self.WHITE if w not in "\t\n\r"]
        name = "High Freq (Hz)"
        cell = (
            "row 1: a header cell: character {} of {}, U+{:04X}, is no part of a name"
        )
        found, other, refused = [], ["High  Freq (Hz)"], {}
        for w in in_a_line:
            found += [name + w, w + name, f"{w} {name}{w}{w}"]
            if w in self.SPACES:
                other += [name.replace(" ", w, 1)] * (w != " ")
            else:
                # By hand: the fifth of the 14 characters of the name.
                refused[name.replace(" ", w, 1)] = cell.format(5, 14, ord(w))
        for u in self.UNSEEN + self.JOINERS:
            # By hand: 15 characters with the one more, which is the last,
            # the first or the third of them.
            end = " at an end of it" if u in self.JOINERS else ""
            refused[name + u] = cell.format(15, 15, ord(u)) + end
            refused[u + name] = cell.format(1, 15, ord(u)) + end
            if u in self.JOINERS:
                other.append(f"Hi{u}gh Freq (Hz)")
            else:
                refused[f"Hi{u}gh Freq (Hz)"] = cell.format(3, 15, ord(u))
        self.assertEqual((len(found), len(other)), (3 * 26, 1 + 16 + 2))
        self.assertEqual(len(refused), 9 + 3 * 9 + 2 * 2)
        for name in found + other + [*refused]:
            with self.subTest(name=name):
                table = self.tsv((*raven, name), ("1", "2", "100", "26000"))
                data = {"format": "raven", "table": table, "source_files": 1}
                data["recording"] = dict(self.RECORDING)
                if name in refused:
                    with self.assertRaises(ValueError) as caught:
                        analyze(data)
                    self.assertEqual(str(caught.exception), refused[name])
                    continue
                output = analyze(data)
                if name in other:
                    spelled = unicodedata.normalize("NFC", name)
                    near = f"column {spelled!r} is not read: it is not 'High Freq (Hz)'"
                    self.assert_not_read(output)
                    self.assertEqual(output["reasons"], [near])
                    continue
                self.assert_outcome(output, "finding")
                self.assertEqual(output["reasons"], [reason])
                self.assert_events(output, [self.event(2, 1.0, 2.0, 100.0, 26000.0)])
        # A csv header in quotes may hold a tab and a line end as well. By
        # hand: the score of the detection on the line after the header is
        # 0.5; the header takes two lines where it holds a line end. A
        # character that is no white space is the first of the twelve of
        # the cell.
        for w in self.WHITE + self.UNSEEN + self.JOINERS:
            with self.subTest(confidence=w):
                quoted = f'"{w}Confidence{w}"'
                header = self.BIRDNET_HEADER.replace("Confidence", quoted)
                data = {"format": "birdnet", "table": header + self.DETECTION}
                data.update(source_files=1, recording=dict(self.RECORDING))
                if w not in self.WHITE:
                    end = " at an end of it" if w in self.JOINERS else ""
                    with self.assertRaises(ValueError) as caught:
                        analyze(data)
                    wrong = cell.format(1, 12, ord(w)) + end
                    self.assertEqual(str(caught.exception), wrong)
                    continue
                output = analyze(data)
                self.assert_outcome(output, "pass")
                self.assertEqual([e["score"] for e in output["events"]], [0.5])
                self.assertEqual(output["columns_not_carried"], ["Common name"])
        # label_column is a name in the same form as a header cell: the two
        # Unicode spellings of it are one column. It is not a cell: white
        # space at its ends is malformed.
        header = (*self.TIMES, " Call type\u00a0", "Espe\u0301ce")
        table = self.tsv(header, ("1", "2", "song", "tit"))
        for label, text in [
            ("Call type", "song"),
            ("Esp\u00e9ce", "tit"),
            ("Espe\u0301ce", "tit"),
        ]:
            with self.subTest(label_column=label):
                output = self.convert("raven", table, label_column=label)
                self.assert_outcome(output, "pass")
                self.assertEqual([e["label"] for e in output["events"]], [text])
        for label in ("Call type ", " Call type", "Call type\u00a0", "\u3000Call type"):
            with self.subTest(label_column=label):
                wrong = "^label_column must be text without white space at its ends"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", table, label_column=label)

    def test_a_column_named_in_another_case_is_not_left_out_in_silence(self):
        # SKILL.md, "Text": the case of a header counts. A column whose
        # name is one of those read but for its case, its spaces or its
        # punctuation is not read, and the table is then not converted: the
        # column would be left out, and the check on it with it. By hand:
        # each name below has the letters and digits of High Freq (Hz).
        raven = (*self.TIMES, "Low Freq (Hz)")
        for name, form in [
            ("high freq (hz)", "high freq (hz)"),
            ("HIGH FREQ (HZ)", "HIGH FREQ (HZ)"),
            ("High Freq(Hz)", "High Freq(Hz)"),
            ("High_Freq_(Hz)", "High_Freq_(Hz)"),
            ("HighFreq (Hz)", "HighFreq (Hz)"),
            ("\uff28igh Freq (Hz)", "\uff28igh Freq (Hz)"),  # A fullwidth H.
        ]:
            with self.subTest(name=name):
                table = self.tsv((*raven, name), ("1", "2", "100", "26000"))
                output = self.convert("raven", table)
                self.assert_not_read(output)
                near = f"column {form!r} is not read: it is not 'High Freq (Hz)'"
                self.assertEqual(output["reasons"], [near])
        # A required column in another case is missing as well.
        table = self.tsv(("begin time (s)", "End Time (s)"), ("1", "2"))
        output = self.convert("raven", table)
        self.assert_not_read(output)
        reasons = ["missing column 'Begin Time (s)'"]
        near = "column 'begin time (s)' is not read: it is not 'Begin Time (s)'"
        reasons.append(near)
        self.assertEqual(output["reasons"], reasons)
        # So are a column of a csv result and the column that label_column
        # names.
        header = self.BIRDNET_HEADER.replace("File", "file")
        output = self.convert("birdnet", header + self.DETECTION)
        self.assert_not_read(output)
        reasons = ["missing column 'File'"]
        reasons.append("column 'file' is not read: it is not 'File'")
        self.assertEqual(output["reasons"], reasons)
        output = run(self.NAME, **self.case(label_column="call type"))
        self.assert_not_read(output)
        reasons = ["missing column 'call type'"]
        reasons.append("column 'Call type' is not read: it is not 'call type'")
        self.assertEqual(output["reasons"], reasons)
        # A column with other letters is a column that is not carried. By
        # hand: the row then has no high frequency, and 100 Hz passes.
        for name in ("High Freq (kHz)", "Highest Freq (Hz)", "Peak Freq (Hz)", "", "?"):
            with self.subTest(name=name):
                row = ("1", "2", "100", "26000", "x")
                output = self.convert("raven", self.tsv((*raven, name, "Note"), row))
                self.assert_outcome(output, "pass")
                self.assert_events(
                    output, [self.event(2, 1.0, 2.0, 100.0)], [name, "Note"]
                )
        # A label column without a letter or a digit has no such form, and
        # a blank header cell or another sign is not taken for it.
        table = self.tsv((*self.TIMES, "#", "", "?"), ("1", "2", "song", "x", "y"))
        output = self.convert("raven", table, label_column="#")
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0, label="song")], ["", "?"])

    def test_twenty_reasons_of_one_kind_are_listed_and_the_rest_counted(self):
        # docs/skill-contract.md, "Cost": the helper lists the first 20
        # reasons of one kind and then says how many more there are. By
        # hand: each row is a point at 1 s, which is one finding, on lines
        # 2 to n + 1 under the header. Every row is still an event.
        point = "row {}: start 1.000000000 s is not before end 1.000000000 s"
        more = "more rows whose start is not before the end are not listed"
        for n, rest in [(19, 0), (20, 0), (21, 1), (25, 5), (500, 480)]:
            with self.subTest(findings=n):
                output = self.convert("raven", self.tsv(self.TIMES, *[("1", "1")] * n))
                self.assert_outcome(output, "finding")
                listed = [point.format(2 + k) for k in range(min(n, 20))]
                if rest:
                    listed.append(f"{rest} {more}")
                self.assertEqual(output["reasons"], listed)
                self.assertEqual(len(output["events"]), n)
        # By hand: 25 points in two files of a csv result that is declared
        # to cover one. The finding on the count of recordings and the
        # reason for a duration that is not given are of another kind, and
        # stand after the line that counts.
        rows = [f"1,1,Parus major,b,0.5,{'ab'[k % 2]}.wav" for k in range(25)]
        table = "\n".join((self.BIRDNET_HEADER, *rows))
        output = self.convert("birdnet", table, recording=None)
        self.assert_outcome(output, "finding")
        listed = [point.format(2 + k) for k in range(20)]
        listed.append(f"5 {more}")
        listed.append(
            "the rows are of 2 recordings, more than source_files, which is 1"
        )
        listed.append("recording.duration_s is not given: no end was checked")
        self.assertEqual(output["reasons"], listed)
        # By hand: 25 columns that are named like High Freq (Hz) but for
        # their case. The table is not converted.
        near = "column 'high freq (hz)' is not read: it is not 'High Freq (Hz)'"
        for n, rest in [(20, 0), (21, 1), (25, 5)]:
            with self.subTest(columns=n):
                header = (*self.TIMES, *["high freq (hz)"] * n)
                output = self.convert("raven", self.tsv(header, ("1", "2")))
                listed = [near] * 20
                if rest:
                    alike = "columns named like one that is read are not listed"
                    listed.append(f"{rest} more {alike}")
                self.assert_not_read(output)
                self.assertEqual(output["reasons"], listed)

    # The eight kinds of findings of rows, each with a row that has that
    # one finding and no other in a recording of 60 s at 48000 Hz, the text
    # of the finding after its row, and the words of the line that counts
    # those that are not listed. A row is a selection number, a begin and
    # an end time, a low and a high frequency, and then nothing or one cell
    # more. The first two kinds are found when the table is read, and stand
    # before the findings of the events.
    ROW_KINDS = (
        (
            ("1", "2", "100", "200", "x"),
            "a cell stands after the last column of the header",
            "rows with a cell after the last column",
        ),
        (
            ("1", "2", "100", "200"),  # And a second row that ends at 3 s.
            "of one selection disagree",
            "selections whose rows disagree",
        ),
        (
            ("-1", "2", "100", "200"),
            "start -1.000000000 s is before the start of the recording",
            "rows that start before the recording",
        ),
        (
            ("1", "1", "100", "200"),
            "start 1.000000000 s is not before end 1.000000000 s",
            "rows whose start is not before the end",
        ),
        (
            ("1", "61", "100", "200"),
            "end 61.000000000 s is past the duration 60.000000000 s",
            "rows that end past the duration",
        ),
        (
            ("1", "2", "-5", "200"),
            "frequency -5.000000 Hz is below zero",
            "rows with a frequency below zero",
        ),
        (
            ("1", "2", "300", "200"),
            "low frequency 300.000000 Hz is above the high one, 200.000000 Hz",
            "rows with the low frequency above the high one",
        ),
        (
            ("1", "2", "100", "30000"),
            "30000.000000 Hz is above half the sample rate 48000.000000 Hz",
            "rows with a frequency above half the sample rate",
        ),
    )

    def rows_of_kinds(self, kinds):
        """Return a Raven table with one finding of a kind for each number of
        `kinds`, in that order, and the text of each finding.

        By hand: the header is line 1 and the rows follow from line 2. Each
        finding is of a selection of its own, numbered by its first line. A
        selection that disagrees takes two lines, the second of which ends
        at 3 s and not at 2 s.
        """
        header = ("Selection", *self.TIMES, "Low Freq (Hz)", "High Freq (Hz)")
        rows, texts = [header], []
        for kind in kinds:
            cells, text, _ = self.ROW_KINDS[kind]
            line = len(rows) + 1
            rows.append((str(line), *cells))
            if kind == 1:
                rows.append((str(line), "1", "3", "100", "200"))
                texts.append(f"rows {line} and {line + 1} {text}")
            else:
                texts.append(f"row {line}: {text}")
        return self.tsv(*rows), texts

    def test_each_kind_of_finding_has_its_own_twenty(self):
        # docs/skill-contract.md, "Cost", and the last review: the 20 were
        # counted over all the kinds together, so 20 point labels hid a
        # later end past the duration. By hand, for n findings of each of
        # the eight kinds of a row, with the kinds in the table in the
        # order 7 to 0: the first 20 of each are listed, the cells after
        # the last column first, then the selections that disagree, then
        # the others in the order of the table, and after them one line
        # for each kind counts the rest, the kinds in the order in which
        # their first findings are listed. The table has 8n events and n
        # rows collapsed.
        order = (0, 1, 7, 6, 5, 4, 3, 2)
        for n in (1, 20, 21, 25, 60):
            with self.subTest(findings_of_each_kind=n):
                kinds = [kind for kind in range(7, -1, -1) for _ in range(n)]
                table, texts = self.rows_of_kinds(kinds)
                by_kind = {
                    k: [t for j, t in zip(kinds, texts) if j == k] for k in order
                }
                listed = [text for k in order for text in by_kind[k][:20]]
                for k in order:
                    if n > 20:
                        listed.append(
                            f"{n - 20} more {self.ROW_KINDS[k][2]} are not listed"
                        )
                output = self.convert("raven", table)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["reasons"], listed)
                self.assertEqual(len(output["events"]), 8 * n)
                self.assertEqual(output["rows_collapsed"], n)
        # By hand: with 60 of each kind, 160 findings are listed and
        # eight lines count 40 each. The last counts the kind whose rows
        # are the last of the events in the table, the starts before 0 s.
        self.assertEqual(len(listed), 8 * 20 + 8)
        counted = "40 more rows that start before the recording are not listed"
        self.assertEqual(listed[-1], counted)
        # One kind above 20 hides no other kind. By hand: 30 findings of
        # one kind on the first lines, then 3 of each of the seven others
        # in the order 0 to 7. The first 20 of the one kind and all 21 of
        # the others are listed: the three cells after the last column
        # first, then the three selections that disagree, then the
        # findings of the events in the order of the table. One line
        # counts the other 10.
        for many in range(8):
            with self.subTest(many=many):
                others = [kind for kind in range(8) if kind != many for _ in range(3)]
                table, texts = self.rows_of_kinds([many] * 30 + others)
                of_many, others = texts[:20], texts[30:]
                if many == 0:
                    listed = of_many + others
                elif many == 1:
                    listed = others[:3] + of_many + others[3:]
                else:
                    listed = others[:6] + of_many + others[6:]
                listed.append(f"10 more {self.ROW_KINDS[many][2]} are not listed")
                output = self.convert("raven", table)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["reasons"], listed)
        # A table with 20 findings at most of each kind lists them all, in
        # the order of the table. By hand: 20 points on the even lines
        # from 2 to 40 and 20 ends past the duration on the odd lines from
        # 3 to 41. With one more end past the duration, on line 42, the 40
        # are listed as before and one line counts the one.
        kinds = [3, 4] * 20
        table, texts = self.rows_of_kinds(kinds)
        self.assertEqual(texts[0], "row 2: " + self.ROW_KINDS[3][1])
        self.assertEqual(texts[39], "row 41: " + self.ROW_KINDS[4][1])
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], texts)
        table, more = self.rows_of_kinds([*kinds, 4])
        self.assertEqual(more[:40], texts)
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding")
        counted = "1 more rows that end past the duration are not listed"
        self.assertEqual(output["reasons"], [*texts, counted])
        # One row with two findings has one of each kind. By hand: 21 rows
        # that are a point at 61 s, past the duration of 60 s. The first 20
        # rows show both findings, and each kind counts the last row.
        header = ("Selection", *self.TIMES)
        rows = [(str(k), "61", "61") for k in range(21)]
        output = self.convert("raven", self.tsv(header, *rows))
        listed = []
        for line in range(2, 22):
            listed.append(
                f"row {line}: start 61.000000000 s is not before end 61.000000000 s"
            )
            listed.append(
                f"row {line}: end 61.000000000 s is past the duration 60.000000000 s"
            )
        listed.append("1 more rows whose start is not before the end are not listed")
        listed.append("1 more rows that end past the duration are not listed")
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], listed)
        # The input of the review, a label file: 20 points on lines 1 to
        # 20, then a label on line 21 that ends at 61 s. Its finding is
        # listed, and with a 21st point before it, it is listed still.
        late = "row {}: end 61.000000000 s is past the duration 60.000000000 s"
        point = "row {}: start 1.000000000 s is not before end 1.000000000 s"
        output = self.convert("audacity", "1\t1\tx\n" * 20 + "1\t61\tx\n")
        self.assert_outcome(output, "finding")
        listed = [point.format(line) for line in range(1, 21)]
        self.assertEqual(output["reasons"], [*listed, late.format(21)])
        output = self.convert("audacity", "1\t1\tx\n" * 21 + "1\t61\tx\n")
        self.assert_outcome(output, "finding")
        counted = "1 more rows whose start is not before the end are not listed"
        self.assertEqual(output["reasons"], [*listed, late.format(22), counted])

    def test_the_output_grows_no_faster_than_the_input(self):
        # docs/skill-contract.md, "Cost": the bytes of the output against
        # the bytes of the input, for n rows and for 2n, on the inputs that
        # print the most inside the stated bounds. The ratio must not grow;
        # one part in twenty is left for row numbers that get longer. By
        # construction: a name and a label of 1000 characters in every row
        # of a csv result; a point in every row, which is a finding each; a
        # header of columns that are named like one that is read, beside a
        # label_column of 1000 characters, as in the fifth external review;
        # and a label line with n cells after its label.
        analyze = load(self.NAME)
        long = "n" * 1000

        def ratio(data):
            printed = json.dumps(analyze(data), indent=2)
            return len(printed) / len(json.dumps(data))

        def csv_result(n):
            rows = [f"{k},{k + 1},{long},b,0.5,{long}" for k in range(n)]
            return {
                "format": "birdnet",
                "table": "\n".join((self.BIRDNET_HEADER, *rows)),
            }

        def points(n):
            return {"format": "raven", "table": self.tsv(self.TIMES, *[("1", "1")] * n)}

        def columns(n):
            table = self.tsv(["x"] * n, ["1"] * n)
            return {"format": "raven", "table": table, "label_column": "X" + "-" * 999}

        def cells(n):
            return {"format": "audacity", "table": "1\t2\tsong" + "\tx" * n + "\n"}

        for shape, n in [(csv_result, 40), (points, 400), (columns, 400), (cells, 400)]:
            with self.subTest(shape=shape.__name__):
                small, large = (
                    ratio(dict(shape(rows), source_files=1)) for rows in (n, 2 * n)
                )
                self.assertLessEqual(large, small * 1.05)
        # A name that the caller gives once stands in every event, so the
        # output of n label lines is not bounded by a factor of the input.
        # It is bounded for each event. By hand: an event prints its nine
        # keys, and with a name of 1000 characters no more than this one
        # does, which is written out here with the longest row number.
        name = {"name": long, "duration_s": 60}
        event = self.event(10**6, 0.0, 1.0, recording=long)
        most = len(json.dumps({"events": [event]}, indent=2))
        sizes = []
        for n in (100, 200):
            data = {"format": "audacity", "table": "0\t1\n" * n, "source_files": 1}
            sizes.append(len(json.dumps(analyze(dict(data, recording=name)), indent=2)))
        self.assertLessEqual(sizes[1] - sizes[0], 100 * most)
        self.assertGreater(sizes[1] - sizes[0], 100 * 1000)

    def test_the_inputs_of_the_fifth_external_review(self):
        # By hand, for each of its four inputs to this helper.
        analyze = load(self.NAME)
        # A name and a path were read as one kind of text: line 3 has no
        # name and the path a.wav, and was merged with line 2, of a.wav in
        # the folder /A. A table with a blank file cell is not converted.
        head = ("Selection", "Channel", *self.TIMES, "Begin File", "Begin Path")
        rows = [
            ("1", "1", "0", "1", "a.wav", "/A/a.wav"),
            ("1", "1", "0", "1", "", "a.wav"),
        ]
        data = {"format": "raven", "table": self.tsv(head, *rows), "source_files": 1}
        output = analyze(dict(data, recording={"duration_s": 10}))
        self.assert_not_read(output)
        blank = "Begin File is blank in row 3 and in 0 more rows"
        self.assertEqual(output["reasons"], [blank])
        # The name ` a.wav ` of the caller and the cell a.wav were one
        # recording inside the helper and two strings in its events. The
        # name is now malformed, and a blank File cell takes no name.
        table = self.BIRDNET_HEADER + "\n0,1,x,x,0.9,a.wav\n2,3,x,x,0.9,\n"
        data = {"format": "birdnet", "table": table, "source_files": 1}
        wrong = "^recording.name must be text without white space at its ends"
        with self.assertRaisesRegex(ValueError, wrong):
            analyze(dict(data, recording={"name": " a.wav ", "duration_s": 10}))
        output = analyze(dict(data, recording={"name": "a.wav", "duration_s": 10}))
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"], ["File is blank in row 3 and in 0 more rows"]
        )
        # One recording is one string for the helper that reads the events
        # next: a cell with spaces around it, and the name of the caller
        # for a table that has no file column.
        table = self.BIRDNET_HEADER + "\n0,1,x,x,0.9,a.wav\n2,3,x,x,0.9, a.wav \n"
        output = analyze(dict(data, table=table, recording={"duration_s": 10}))
        self.assert_outcome(output, "pass")
        names = [event["recording"] for event in output["events"]]
        table = self.tsv(self.TIMES, ("0", "1"))
        output = analyze(
            dict(data, format="raven", table=table, recording={"name": "a.wav"})
        )
        names += [event["recording"] for event in output["events"]]
        self.assertEqual(names, ["a.wav", "a.wav", "a.wav"])
        # A header of 2000 columns x and a label_column of X with 2000
        # hyphens gave 2003 reasons, each with the label_column in it: 4 MB
        # for 8 kB. The label_column is now too long. By hand, with 999
        # hyphens, which is 1000 characters: the column is missing, 20 of
        # the 2000 columns that are named like it are listed, and one line
        # counts the other 1980.
        data = {"format": "raven", "table": "\t".join(["x"] * 2000) + "\n"}
        data["source_files"] = 1
        wrong = "^label_column must be at most 1000 characters$"
        with self.assertRaisesRegex(ValueError, wrong):
            analyze(dict(data, label_column="X" + "-" * 2000))
        label = "X" + "-" * 999
        output = analyze(dict(data, label_column=label))
        self.assert_not_read(output)
        reasons = [f"missing column {c!r}" for c in (*self.TIMES, label)]
        reasons += [f"column 'x' is not read: it is not {label!r}"] * 20
        reasons.append("1980 more columns named like one that is read are not listed")
        self.assertEqual(output["reasons"], reasons)
        # A recording.name of 2000 characters stood in each of 2000 events:
        # 4.4 MB for 14 kB. A name has 1000 characters at most.
        data = {"format": "audacity", "table": "0\t1\n" * 2000, "source_files": 1}
        wrong = r"^recording\.name must be at most 1000 characters$"
        with self.assertRaisesRegex(ValueError, wrong):
            analyze(dict(data, recording={"name": "n" * 2000}))
        with self.assertRaisesRegex(ValueError, wrong):
            analyze(dict(data, recording={"name": "n" * 1001}))

    def test_a_cell_is_read_without_the_white_space_at_its_ends(self):
        # SKILL.md, "How text is read". By hand: line 3 is line 2 with
        # white space at both ends of every cell, so the two lines are two
        # views of selection 7 that agree: one event with the cells of line
        # 2 and one row collapsed. Every kind of white space that a
        # tab-separated line can hold is tried.
        analyze = load(self.NAME)
        around = [w for w in self.WHITE if w not in "\t\n\r"]
        self.assertGreaterEqual(len(around), 22)
        header = ("Selection", *self.TIMES, "Low Freq (Hz)", "Channel")
        header += ("Begin File", "Call")
        plain = ("7", "1", "2", "100", "3", "a.wav", "song")
        event = self.event(2, 1.0, 2.0, 100.0, None, "song", None, "a.wav", 3)
        labels = "1\t2\tsong\n\\\t100\t200\n"
        label = self.event(1, 1.0, 2.0, 100.0, 200.0, "song")
        detection = ("0", "3", "Parus major", "b", "0.5", "a.wav")
        found = self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav")
        data = {"source_files": 1, "recording": dict(self.RECORDING)}
        for w in around:
            with self.subTest(around=w):
                row = [f"{w}{cell}{w} {w}" for cell in plain]
                table = self.tsv(header, plain, row)
                output = analyze(
                    dict(data, format="raven", table=table, label_column="Call")
                )
                self.assert_outcome(output, "pass")
                self.assert_events(output, [event], collapsed=1)
                # A label file, with its frequency line, and a csv result.
                table = "\n".join(
                    "\t".join(f"{w} {cell}{w}" for cell in line.split("\t"))
                    for line in labels.splitlines()
                )
                output = analyze(dict(data, format="audacity", table=table))
                self.assert_outcome(output, "pass")
                self.assert_events(output, [label])
                table = ",".join(f"{w}{cell} {w}" for cell in detection)
                table = self.BIRDNET_HEADER + "\n" + table
                output = analyze(dict(data, format="birdnet", table=table))
                self.assert_outcome(output, "pass")
                self.assert_events(output, [found], ["Common name"])
                # Inside a number it is part of the cell, which is then not
                # a number: here in the begin time, the frequency and the
                # channel of line 2.
                for place in (1, 3, 4):
                    bad = list(plain)
                    bad[place] = f"1{w}0"
                    wrong = f"^row 2: {re.escape(header[place])} is not a number: "
                    with self.assertRaisesRegex(ValueError, wrong):
                        analyze(dict(data, format="raven", table=self.tsv(header, bad)))
        # A character that is no part of a name is no white space, and
        # neither is a joiner. At either end of a cell it is part of the
        # cell, and no number and no name holds it there: the input is
        # malformed, and the error names the line and the column of the
        # one cell that has it. By hand: the selection number, the file
        # and the label are names, and the character is the first or the
        # last of the cell, which is one longer with it. The other cells
        # are numbers, and the error shows the cell as Python writes it.
        for u in self.UNSEEN + self.JOINERS:
            end = " at an end of it" if u in self.JOINERS else ""
            for place, cell in enumerate(plain):
                for bad, at in ((u + cell, 1), (cell + u, len(cell) + 1)):
                    with self.subTest(unseen=u, place=place, cell=bad):
                        row = [*plain[:place], bad, *plain[place + 1 :]]
                        table = self.tsv(header, row)
                        wrong = f"row 2: {header[place]} is not a number: {bad!r}"
                        if header[place] in ("Selection", "Begin File", "Call"):
                            wrong = f"row 2: {header[place]}: character {at} of "
                            wrong += f"{len(cell) + 1}, U+{ord(u):04X}, "
                            wrong += f"is no part of a name{end}"
                        with self.assertRaises(ValueError) as caught:
                            analyze(
                                dict(
                                    data,
                                    format="raven",
                                    table=table,
                                    label_column="Call",
                                )
                            )
                        self.assertEqual(str(caught.exception), wrong)
            for fmt, table, wrong in [
                ("audacity", f"1{u}\t2\tsong\n", "row 1: a time is not a number"),
                (
                    "audacity",
                    f"1\t2\tsong\n\\{u}\t1\t2\n",
                    "row 2: a time is not a number",
                ),
                (
                    "birdnet",
                    f"{self.BIRDNET_HEADER}\n0,3{u},Parus major,b,0.5,a.wav\n",
                    "row 2: End (s) is not a number",
                ),
            ]:
                with self.subTest(unseen=u, format=fmt, table=table):
                    with self.assertRaisesRegex(ValueError, "^" + re.escape(wrong)):
                        analyze(dict(data, format=fmt, table=table))

    def test_an_error_message_has_a_largest_length(self):
        # docs/skill-contract.md, "Cost". By hand: a cell is read without
        # the white space at its ends, and that is what an error shows, not
        # the 100000 characters of white space around it.
        analyze = load(self.NAME)
        around = " " * 50000, "\u00a0 " * 25000
        number = "row 2: Begin Time (s) "
        for cell, wrong in [
            ("1,5", number + "is not a number: '1,5'"),
            ("1e11", number + "must be 0 or from 1e-300 to 1e10 in size: '1e11'"),
            # More than 1000 characters are not shown at all.
            ("\u200b" * 1001, number + "has more than 1000 characters"),
            ("1" * 1001, number + "has more than 1000 characters"),
        ]:
            with self.subTest(cell=cell[:9]):
                table = self.tsv(self.TIMES, (cell.join(around), "2"))
                with self.assertRaises(ValueError) as caught:
                    analyze({"format": "raven", "table": table, "source_files": 1})
                self.assertEqual(str(caught.exception), wrong)
        # By hand: the longest message for a number shows 1000 characters,
        # each written as ten: U+E0001 is a format character, shown as
        # \U000e0001. With the 39 characters before the cell and its two
        # quotes that is 10041.
        table = self.tsv(self.TIMES, ("\U000e0001" * 1000, "2"))
        with self.assertRaises(ValueError) as caught:
            analyze({"format": "raven", "table": table, "source_files": 1})
        self.assertEqual(len(str(caught.exception)), 39 + 2 + 10 * 1000)
        # A text that is no name is not shown at all: the error names one
        # place and one code point, or the largest length. By hand: the
        # zero-width space is the second of 1000 characters, and a text of
        # 5002 characters is too long before one of them is looked at.
        base = dict(self.case(), label_column=None)
        file = (*self.TIMES, "Begin File")
        for text, wrong in [
            (
                "a\u200b" + "b" * 998,
                ": character 2 of 1000, U+200B, is no part of a name",
            ),
            ("a\u200b" + "b" * 5000, " must be at most 1000 characters"),
        ]:
            label = f"1\t2\t{text}\n"
            for change, where in [
                ({"table": self.tsv(file, ("1", "2", text))}, "row 2: Begin File"),
                ({"table": label, "format": "audacity"}, "row 1: the label"),
                ({"table": self.tsv((*self.TIMES, text))}, "row 1: a header cell"),
                ({"recording": {"name": text}}, "recording.name"),
                ({"label_column": text}, "label_column"),
            ]:
                with self.subTest(where=where, characters=len(text)):
                    with self.assertRaises(ValueError) as caught:
                        run(self.NAME, **dict(base, **change))
                    self.assertEqual(str(caught.exception), where + wrong)
        # The value of format is not shown: it is not one of the three.
        with self.assertRaises(ValueError) as caught:
            run(self.NAME, **self.case(format="x" * 100000))
        self.assertEqual(
            str(caught.exception), "format must be raven, audacity or birdnet"
        )

    def test_skill_md_counts_the_rows_that_no_source_states(self):
        # The first gotcha of SKILL.md gives the number of rows of
        # references/sources.md that are marked `no`, and how many of them
        # are rules of this helper: all but the one on the decimal comma.
        # The rows are counted here in the table itself.
        skill = Path(__file__).resolve().parents[1] / "skills" / self.NAME
        table = (skill / "references/sources.md").read_text(encoding="utf-8")
        rows = [line.split("|") for line in table.splitlines() if line[:2] == "| "]
        marks = [row[-2].strip() for row in rows[2:]]  # After the two head lines.
        self.assertEqual({mark.split(":")[0] for mark in marks}, {"yes", "no"})
        without = sum(mark.startswith("no") for mark in marks)
        words = "sixteen seventeen eighteen nineteen twenty twenty-one".split()
        count, rules = words[without - 16], words[without - 17]
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        said = f"- {count.capitalize()} rows of `references/sources.md` are marked"
        self.assertIn(said + " `no`.", text)
        self.assertIn(f"The other {rules} are rules of this helper", text)

    def test_names_and_labels_in_two_spellings_are_one(self):
        # By hand: lines 2 and 3 are two views of selection 1. The file and
        # the label are written with one letter in NFD on line 2, and in
        # NFC with white space around them on line 3: one recording, one
        # event, one row collapsed and no disagreement. The event carries
        # the form of the name, which is in NFC, and not the cell of line 2.
        header = ("Selection", *self.TIMES, "Begin File", "Call")
        table = self.tsv(
            header,
            ("1", "1", "2", "cafe\u0301.wav", "aigue\u0308"),
            ("1\u2003", "1", "2", "\u3000caf\u00e9.wav\u00a0", " aigu\u00eb\u2009"),
        )
        output = self.convert("raven", table, label_column="Call")
        self.assert_outcome(output, "pass")
        event = self.event(2, 1.0, 2.0, label="aigu\u00eb", recording="caf\u00e9.wav")
        self.assert_events(output, [event], collapsed=1)
        # A csv result of one source file: the two spellings are one
        # recording, with white space at an end as well, and each event
        # holds the name in NFC. By hand: a name in another case is another
        # name, and two recordings are a finding. A zero-width space is
        # part of no name, at an end or inside: malformed, on line 3. The
        # error names its place among the nine characters of the name in
        # NFC, the first or the fourth.
        many = "the rows are of 2 recordings, more than source_files, which is 1"
        for second, count in [
            ("cafe\u0301.wav", 1),
            ("\u2003cafe\u0301.wav\u00a0", 1),
            ("Caf\u00e9.wav", 2),
            ("\u200bcaf\u00e9.wav", "1 of 9"),
            ("caf\u200be\u0301.wav", "4 of 9"),
        ]:
            with self.subTest(second=second):
                table = self.BIRDNET_HEADER + "\n0,3,a,b,0.5,caf\u00e9.wav\n"
                table += f"3,6,a,b,0.5,{second}\n"
                if isinstance(count, str):
                    wrong = (
                        f"row 3: File: character {count}, U+200B, is no part of a name"
                    )
                    with self.assertRaises(ValueError) as caught:
                        self.convert("birdnet", table)
                    self.assertEqual(str(caught.exception), wrong)
                    continue
                output = self.convert("birdnet", table)
                names = [event["recording"] for event in output["events"]]
                if count == 1:
                    self.assert_outcome(output, "pass")
                    self.assertEqual(names, ["caf\u00e9.wav"] * 2)
                else:
                    self.assert_outcome(output, "finding")
                    self.assertEqual(output["reasons"], [many])
                    self.assertEqual(names, ["caf\u00e9.wav", "Caf\u00e9.wav"])
        # A name with two paths is found whatever spelling the name has. By
        # hand: lines 2 and 3 name one file in NFC and in NFD, under the
        # folders /A and /B, and the table is not converted.
        paths = (*self.TIMES, "File Offset (s)", "Begin File", "Begin Path")
        first = ("1", "2", "1", "caf\u00e9.wav", "/A/cafe\u0301.wav")
        second = ("3", "4", "3", "cafe\u0301.wav", "/B/caf\u00e9.wav")
        output = self.convert("raven", self.tsv(paths, first, second))
        reason = "rows 2 and 3: one cell of Begin File stands with two of Begin Path"
        self.assert_not_read(output)
        self.assertEqual(output["reasons"], [reason])
        # One path in two spellings is one path. By hand: lines 2 and 3 are
        # of one recording, named in two spellings and in NFC in the events.
        second = ("3", "4", "3", "cafe\u0301.wav", "/A/caf\u00e9.wav")
        output = self.convert("raven", self.tsv(paths, first, second))
        self.assert_outcome(output, "pass")
        names = [event["recording"] for event in output["events"]]
        self.assertEqual(names, ["caf\u00e9.wav"] * 2)
        # recording.name is read in the same form. By hand: the table has
        # no file column, so its row is of the recording that the caller
        # names in NFD, and the event holds that name in NFC.
        recording = {"name": "cafe\u0301.wav", "duration_s": 60}
        output = self.convert(
            "raven", self.tsv(self.TIMES, ("1", "2")), recording=recording
        )
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(2, 1.0, 2.0, recording="caf\u00e9.wav")])
        # A text of white space is blank wherever it stands: a label cell
        # of it is null, and it is no label_column, no recording.name and
        # no table.
        header = ("Selection", *self.TIMES, "Call")
        for blank in (" ", "\u00a0", "\u2003\u3000", "\x1c\x0c"):
            with self.subTest(blank=blank):
                table = self.tsv(header, ("1", "1", "2", blank))
                output = self.convert("raven", table, label_column="Call")
                self.assert_outcome(output, "pass")
                self.assert_events(output, [self.event(2, 1.0, 2.0)])
                for changes in (
                    {"label_column": blank},
                    {"recording": {"name": blank}},
                    {"table": blank},
                    {"table": f"{blank}\n {blank}\n"},
                ):
                    with self.assertRaises(ValueError):
                        run(self.NAME, **self.case(**changes))

    def test_the_header_is_not_searched_for_each_row(self):
        # docs/skill-contract.md, "Cost", and the fourth external review: a
        # membership test on the header for each row made a table of wide
        # header and short rows cost rows times columns. By construction:
        # the header that the reader gets counts each `in` on it. By hand:
        # it is asked for Begin File, Begin Path and File Offset (s), three
        # times in all, however many rows the table has.
        counts = []
        for rows in (10, 1000):
            helper = load(self.NAME).__globals__

            class Header(list):
                asked = 0

                def __contains__(self, name):
                    Header.asked += 1
                    return super().__contains__(name)

            def counted(*arguments, inner=helper["table_rows"]):
                header, *rest = inner(*arguments)
                return (Header(header), *rest)

            helper["table_rows"] = counted
            spare = [f"c{k}" for k in range(50)]
            table = self.tsv((*self.TIMES, *spare), *[("1", "2")] * rows)
            data = {"format": "raven", "table": table, "source_files": 1}
            output = helper["analyze"](dict(data, recording={"duration_s": 60}))
            self.assert_outcome(output, "pass")
            self.assertEqual(len(output["events"]), rows)
            counts.append(Header.asked)
        self.assertEqual(counts, [3, 3])

    def test_a_csv_field_of_many_lines_takes_no_memory_for_its_lines(self):
        # By construction: the common name of line 2 is in quotes and holds
        # 100000 line ends, so the record ends on line 100002 and the next
        # one is line 100003. The table has about 200000 characters. A list
        # of its lines, which a csv result has no use for, took 50 bytes a
        # line more: the limit here is 20 bytes a character. The column is
        # not read, so its line ends are in no name.
        name = "a\n" * 100000
        table = f'{self.BIRDNET_HEADER}\n0.0,3.0,Parus major,"{name}",0.5,a.wav\n'
        table += "3.0,6.0,Parus major,b,0.5,a.wav\n"
        tracemalloc.start()
        try:
            output = self.convert("birdnet", table)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 4_000_000)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
            self.event(100003, 3.0, 6.0, None, None, "Parus major", 0.5, "a.wav"),
        ]
        self.assert_events(output, expected, ["Common name"])

    def test_missing_required_keys(self):
        self.assert_requires("format", "table", "source_files")

    def test_command_reports_malformed_input(self):
        # By hand: 4.5 is the begin time of selection 2, whose first row is line
        # 4 of the table, and with a decimal comma it is not a number.
        data = self.case(table=self.table().replace("4.5", "4,5"))
        self.assert_command_rejects(data, "Input error: row 4:")
