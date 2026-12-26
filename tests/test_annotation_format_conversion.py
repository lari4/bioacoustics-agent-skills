"""Tests for the annotation-format-conversion skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import csv
import io
import math
import random
import re
import sys
import tracemalloc

from test_input_checks import (
    EVENT_KEYS,
    InputCheckTests,
    example_input,
    example_output,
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
        # detection line 4. A row of blank cells has no start time, which is
        # malformed, and the error names line 3 and shows the cell, which
        # is empty or one space.
        second = "3.0,6.0,Parus major,Great Tit,0.5,a.wav\n"
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
            self.event(4, 3.0, 6.0, None, None, "Parus major", 0.5, "a.wav"),
        ]
        blank_time = r"^row 3: Start \(s\) is not a number: ' ?'$"
        bad_quote = "^row 3: a quote is not closed, or stands in a field"
        for line, wrong in [
            ("", None),
            ("   ", None),
            (" \t ", None),  # A tab is no separator in a csv result.
            ('""', blank_time),
            ('" "', blank_time),
            (",", blank_time),
            (",,,,,", blank_time),
            (" , ", blank_time),
            ('"",""', blank_time),
            (' ""', bad_quote),
            ('"" ', bad_quote),
        ]:
            with self.subTest(format="birdnet", line=line):
                table = self.BIRDNET_HEADER + self.DETECTION + line + "\n" + second
                if wrong is None:
                    output = self.convert("birdnet", table)
                    self.assert_outcome(output, "pass")
                    self.assert_events(output, expected, ["Common name"])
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
                with self.assertRaisesRegex(ValueError, blank_time):
                    self.convert("birdnet", table)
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
        # of tabs is a row of blank cells. By hand: the line under test is
        # line 3 of each table, and the row after it line 4.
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
                        wrong = f"^row 3: {wrong}: ' ?'$"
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
        # In front of a header row the mark is dropped, so the first column is
        # still found. A label file has no header: its first time is then not
        # a number, and the error names line 1.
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
        with self.assertRaises(ValueError) as caught:
            self.convert("audacity", "\ufeff1\t2\tsong\n")
        self.assertIn("row 1:", str(caught.exception))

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
        # doubled quote. The file cell of the first detection holds a line end
        # and four commas, so that detection takes lines 2 and 3, and the next
        # one starts on line 4. Read line by line, line 3 would be a detection
        # of its own, from 4 to 6 s in a file named b.wav".
        # The line end inside the quotes is kept as it is written.
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end=end):
                first = f"a.wav{end}4,6,call,0.8,b.wav"
                table = (
                    f"{self.BIRDNET_HEADER}{end}"
                    f'1,2,Parus major,"Tit, Great",0.9,"{first}"{end}'
                    f'7,8,Parus major,Great Tit,0.25,"the ""old"" one.wav"{end}'
                )
                output = self.convert("birdnet", table, source_files=2)
                self.assert_outcome(output, "pass")
                second = 'the "old" one.wav'
                expected = [
                    self.event(2, 1.0, 2.0, None, None, "Parus major", 0.9, first),
                    self.event(4, 7.0, 8.0, None, None, "Parus major", 0.25, second),
                ]
                self.assert_events(output, expected, ["Common name"])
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
        # the fields that were written, without the spaces around them, and
        # the line each row starts on. That line is counted here: one line
        # for each row before it and one for each line end inside the fields
        # of those rows, where a carriage return with a line feed after it is
        # one line end.
        rng = random.Random(20261226)
        pieces = ["a", "b c", ",", '"', '""', "\n", "\r\n", "\r", " ", "é", ";", "'"]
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
                writer.writerow([k, k + 1, label, "x", 0.5, file])
                kept, name = (text.strip() or None for text in (label, file))
                event = self.event(line, k + 0.0, k + 1.0, None, None, kept, 0.5, name)
                expected.append(event)
                line += 1 + len(re.findall(r"\r\n|\r|\n", label + "," + file))
            with self.subTest(quoting=quoting, end=end):
                output = self.convert(
                    "birdnet", buffer.getvalue(), source_files=60, recording={}
                )
                self.assertEqual(output["events"], expected)
                self.assertEqual(output["columns_not_carried"], ["Common name"])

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

    def test_cell_below_every_float_is_malformed(self):
        # By hand: each cell is above 0 by less than the smallest float, about
        # 4.9e-324, so a float holds it as 0 although it is not zero. Like a
        # cell beyond the largest float, it is not read. The first would take
        # a number of a billion digits to add exactly.
        header = (*self.TIMES, "Begin File", "File Offset (s)")
        for begin in ("1e-999999999", "0." + "0" * 900 + "1", "1e-400", "-1E-400"):
            with self.subTest(begin=begin[:12]):
                self.assertEqual(float(begin), 0.0)
                table = self.tsv(header, (begin, "2.5", "a.wav", "10.25"))
                wrong = "^row 2: Begin Time .s. is not a number: "
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", table)
        # The smallest float itself is read. By hand: 5e-324 is that float,
        # and the label starts there and ends at 2 s.
        self.assertGreater(float("5e-324"), 0.0)
        output = self.convert("audacity", "5e-324\t2\tsong\n")
        self.assert_outcome(output, "pass")
        self.assert_events(output, [self.event(1, 5e-324, 2.0, label="song")])
        with self.assertRaisesRegex(ValueError, "^row 1: a time is not a number"):
            self.convert("audacity", "1e-400\t2\tsong\n")
        table = self.BIRDNET_HEADER + "\n0.0,3.0,Parus major,Great Tit,1e-400,a.wav\n"
        with self.assertRaisesRegex(ValueError, "^row 2: Confidence is not a number"):
            self.convert("birdnet", table)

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
        # A start before 0 s by 1e-30 s.
        output = self.convert("audacity", "-1e-30\t2\tsong\n")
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
        named = "the table names 2 recordings, more than source_files, which is 1"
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
        # name, is one recording, and a blank file cell names none.
        table = self.BIRDNET_HEADER + self.DETECTION
        table += "3.0,6.0,Parus major,Great Tit,0.5, a.wav \n"
        table += "6.0,9.0,Parus major,Great Tit,0.5,\n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        files = [event["recording"] for event in output["events"]]
        self.assertEqual(files, ["a.wav", "a.wav", None])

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
        self.assertEqual(
            output["reasons"],
            ["Begin File names 2 files and the table has no File Offset (s)"],
        )
        output = self.convert("raven", table, source_files=2)
        self.assert_not_read(output)
        self.assertEqual(
            output["reasons"],
            ["source_files is above 1 without Begin File and File Offset (s)"],
        )
        # The same with the file in Begin Path, which is then the column named.
        output = self.convert("raven", table.replace("Begin File", "Begin Path"))
        self.assert_not_read(output, "Begin Path names 2 files")
        # One file named in every row, or blank file cells beside one name, is
        # a table of one file: its times are the times in that file.
        one_file = [("a.wav", "a.wav"), ("a.wav", " a.wav "), ("a.wav", ""), ("", "")]
        for cells in one_file:
            with self.subTest(cells=cells):
                table = self.tsv(header, (*first, cells[0]), (*second, cells[1]))
                output = self.convert("raven", table, recording=long)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["events"][1]["start_s"], 3700.0)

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

    def test_finding_for_two_paths_under_one_file_name(self):
        # By hand: Begin File is the name without its folder, so the files
        # /A/01.wav and /B/01.wav both give the recording 01.wav. The events
        # are returned, and the reason names the first row of each path. The
        # header is line 1. Each file offset equals the begin time, so the
        # end of an event is its end time.
        header = (*self.TIMES, "File Offset (s)", "Begin File", "Begin Path")
        rows = [
            ("1", "2", "1", "01.wav", "/A/01.wav"),
            ("3", "4", "3", "01.wav", "/B/01.wav"),
            ("5", "6", "5", "01.wav", "/A/01.wav"),
            ("7", "8", "7", "02.wav", "/A/02.wav"),
        ]
        output = self.convert("raven", self.tsv(header, *rows), source_files=2)
        reason = "rows 2 and 3: Begin File '01.wav' has 2 paths in Begin Path"
        self.assert_outcome(output, "finding", reason)
        self.assertEqual(len(output["reasons"]), 1)
        expected = [
            self.event(2, 1.0, 2.0, recording="01.wav"),
            self.event(3, 3.0, 4.0, recording="01.wav"),
            self.event(4, 5.0, 6.0, recording="01.wav"),
            self.event(5, 7.0, 8.0, recording="02.wav"),
        ]
        self.assert_events(output, expected, ["Begin Path"])
        # A third path under the same name is counted, with the same two rows.
        more = [*rows, ("9", "10", "9", "01.wav", "/C/01.wav")]
        output = self.convert("raven", self.tsv(header, *more), source_files=2)
        reason = "rows 2 and 3: Begin File '01.wav' has 3 paths in Begin Path"
        self.assert_outcome(output, "finding", reason)
        self.assertEqual(len(output["reasons"]), 1)
        # Rows that share the selection number and the file name are taken
        # for two views of one selection, and the second is left out. Its
        # path is still compared.
        same = ("1", "2", "1", "01.wav", "/B/01.wav")
        table = self.tsv(("Selection", *header), ("1", *rows[0]), ("1", *same))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding", reason.replace("3 paths", "2 paths"))
        self.assertEqual(len(output["reasons"]), 1)
        self.assert_events(output, expected[:1], ["Begin Path"], collapsed=1)
        # One path for each name passes, and a blank path cell says nothing.
        one = [rows[0], rows[2], ("3", "4", "3", "01.wav", ""), rows[3]]
        output = self.convert("raven", self.tsv(header, *one), source_files=2)
        self.assert_outcome(output, "pass")
        # Without Begin File the path is the name of the recording, so two
        # paths are two recordings.
        table = self.tsv(header[:3] + header[4:], *(row[:3] + row[4:] for row in rows))
        output = self.convert("raven", table, source_files=3)
        self.assert_outcome(output, "pass")
        names = [event["recording"] for event in output["events"]]
        self.assertEqual(names, ["/A/01.wav", "/B/01.wav", "/A/01.wav", "/A/02.wav"])

    def test_begin_file_and_begin_path_stand_one_to_one(self):
        # By hand, on two rows that share the selection number, the times and
        # the file offset, in a table that declares two source files. The
        # header is line 1, so the rows are lines 2 and 3. Rows are taken
        # for two views of one selection when they share the cell of Begin
        # File, blank or not: the second is then left out. A name that stands
        # with two paths, and a path that stands with two names, is a
        # finding; a blank name counts as a name, and a blank path is not
        # compared. Each case holds the two pairs of file and path, the
        # recordings of the events, and what the reason says.
        one_name = "Begin File {!r} has 2 paths in Begin Path"
        one_path = "Begin Path {!r} has 2 names in Begin File"
        a, b = "/A/01.wav", "/B/01.wav"
        cases = [
            (("01.wav", a), ("01.wav", a), ["01.wav"], None),
            (("01.wav", a), ("01.wav", b), ["01.wav"], one_name.format("01.wav")),
            (("01.wav", a), ("02.wav", a), ["01.wav", "02.wav"], one_path.format(a)),
            (("01.wav", a), ("02.wav", b), ["01.wav", "02.wav"], None),
            (("01.wav", a), ("01.wav", ""), ["01.wav"], None),
            (("01.wav", ""), ("01.wav", a), ["01.wav"], None),
            (("01.wav", a), ("", a), ["01.wav", None], one_path.format(a)),
            (("", a), ("01.wav", a), [None, "01.wav"], one_path.format(a)),
            (("01.wav", a), ("", b), ["01.wav", None], None),
            (("", a), ("", a), [None], None),
            # Two files without a name are not one selection in two views.
            (("", a), ("", b), [None], one_name.format("")),
            (("", a), ("", ""), [None], None),
            (("", ""), ("", ""), [None], None),
            (("01.wav", ""), ("", ""), ["01.wav", None], None),
            (("01.wav", ""), ("02.wav", ""), ["01.wav", "02.wav"], None),
            (("01.wav", ""), ("", a), ["01.wav", None], None),
        ]
        header = (*self.TIMES, "File Offset (s)", "Begin File", "Begin Path")
        for first, second, recordings, reason in cases:
            for selection in ("1", None):
                with self.subTest(first=first, second=second, selection=selection):
                    rows = [("1", "2", "1", *first), ("1", "2", "1", *second)]
                    names = list(recordings)
                    if selection is None:
                        # Without a selection number no row is left out.
                        table = self.tsv(header, *rows)
                        names = [first[0] or None, second[0] or None]
                    else:
                        rows = [(selection, *row) for row in rows]
                        table = self.tsv(("Selection", *header), *rows)
                    output = self.convert("raven", table, source_files=2)
                    if reason is None:
                        self.assert_outcome(output, "pass")
                    else:
                        wanted = f"rows 2 and 3: {reason}"
                        self.assert_outcome(output, "finding", wanted)
                        self.assertEqual(len(output["reasons"]), 1)
                    expected = [
                        self.event(2 + k, 1.0, 2.0, recording=name)
                        for k, name in enumerate(names)
                    ]
                    self.assert_events(
                        output, expected, ["Begin Path"], collapsed=2 - len(names)
                    )
        # By hand: one path under two names and under a blank cell has three
        # names, and the reason names the first two rows, lines 2 and 3.
        rows = [("1", "2", "1", name, a) for name in ("01.wav", "", "02.wav", "")]
        output = self.convert("raven", self.tsv(header, *rows), source_files=2)
        reason = f"rows 2 and 3: Begin Path {a!r} has 3 names in Begin File"
        self.assert_outcome(output, "finding", reason)
        self.assertEqual(len(output["reasons"]), 1)
        # Without Begin File the path is the name: two rows of one selection
        # number and two paths are two events of two recordings.
        short = ("Selection", *header[:3], "Begin Path")
        table = self.tsv(short, ("1", "1", "2", "1", a), ("1", "1", "2", "1", b))
        output = self.convert("raven", table, source_files=2)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 1.0, 2.0, recording=a)]
        expected.append(self.event(3, 1.0, 2.0, recording=b))
        self.assert_events(output, expected)

    def test_cells_are_read_without_the_spaces_around_them(self):
        # By hand, a Raven table with spaces around its header cells and its
        # cells. Lines 2 and 3 are two views of selection 1 in a.wav: one
        # event, one row collapsed. Line 4 has a label and a file cell of
        # spaces only, which are null like blank ones, and so is its low
        # frequency.
        header = ("Selection ", " Begin Time (s)", "End Time (s) ", " Begin File ")
        header += (" Low Freq (Hz)", " Call type ")
        table = self.tsv(
            header,
            ("1", "1", "2", "a.wav", "100", "song"),
            (" 1 ", " 1 ", "2 ", " a.wav ", " 100 ", " song "),
            ("2", "3", "4", "   ", "  ", "   "),
        )
        output = self.convert("raven", table, label_column="Call type")
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 1.0, 2.0, 100.0, None, "song", recording="a.wav"),
            self.event(4, 3.0, 4.0, recording=None),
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
        # with spaces around them, and a row where both are spaces only.
        table = (
            "Start (s), End (s) ,\tScientific name,Common name, Confidence , File \n"
            "0.0,3.0, Parus major ,Great Tit,0.5, a.wav \n"
            "3.0,6.0,  ,Great Tit,0.25,   \n"
        )
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [
            self.event(2, 0.0, 3.0, None, None, "Parus major", 0.5, "a.wav"),
            self.event(3, 3.0, 6.0, None, None, None, 0.25, None),
        ]
        self.assert_events(output, expected, ["Common name"])

    def test_lines_end_at_line_ends_only(self):
        # By hand: a label may hold a character that only some programs treat
        # as a line end, such as a form feed or a line separator. The label
        # file below has two lines, and the label of the first keeps the
        # character.
        for character in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029":
            with self.subTest(character=repr(character)):
                table = f"1\t2\tso{character}ng\n3\t4\tcall\n"
                output = self.convert("audacity", table)
                self.assert_outcome(output, "pass")
                expected = [
                    self.event(1, 1.0, 2.0, label=f"so{character}ng"),
                    self.event(2, 3.0, 4.0, label="call"),
                ]
                self.assert_events(output, expected)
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
        # A selection table is not a csv result.
        output = self.convert("birdnet", self.table())
        self.assert_not_read(output, "missing column 'Start (s)'")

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
                wrong = f"^row 3: {re.escape(header[place])} is not a number: "
                with self.assertRaisesRegex(ValueError, wrong + re.escape(repr(cell))):
                    self.convert("raven", self.with_cell(place, cell))
        # A row that ends early has blank cells from there on: here the end.
        with self.assertRaisesRegex(ValueError, "^row 3: End Time .s. is not a number"):
            self.convert("raven", self.tsv(header, self.CELLS, ("3",)))

    def test_raven_channel_is_a_whole_number(self):
        for cell in ("1.5", "0.9", "-1.5"):
            with self.subTest(channel=cell):
                wrong = f"^row 3: Channel is not a whole number: '{cell}'$"
                with self.assertRaisesRegex(ValueError, wrong):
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
            ("9007199254740992.5", 9007199254740992.0),
        ]:
            with self.subTest(channel=cell):
                self.assertEqual(float(cell), near)
                wrong = f"^row 3: Channel is not a whole number: '{cell}'$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", self.with_cell(self.CHANNEL, cell))

    def test_raven_end_beyond_a_float(self):
        # The end in the file is the file offset plus the end less the begin.
        # By hand: each cell below is a number that a float holds, and the
        # three ends are 0 + 1e308 + 1e308 = 2e308, 1e308 + 1e308 - 0 = 2e308
        # and -1e308 - 1e308 - 1e308 = -3e308, all beyond the largest float.
        header, good = self.CELLS_HEADER, self.CELLS
        self.assertLess(sys.float_info.max, 2e308)
        for label, times, file_offset in [
            ("an end far after the begin", ("-1e308", "1e308"), "0"),
            ("a large end and a large offset", ("0", "1e308"), "1e308"),
            ("an end and an offset far below zero", ("1e308", "-1e308"), "-1e308"),
        ]:
            with self.subTest(label):
                bad = (*times, "100", "1", file_offset)
                wrong = "^row 3: the end is too large to report$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.convert("raven", self.tsv(header, good, bad))
        # By hand: 0 + 8e307 + 8e307 = 1.6e308, which a float still holds, so
        # the row is converted. It ends long after the recording.
        table = self.tsv(header, ("-8e307", "8e307", "100", "1", "0"))
        output = self.convert("raven", table)
        self.assert_outcome(output, "finding", "row 2: end ")
        self.assert_events(output, [self.event(2, 0.0, 1.6e308, 100.0, channel=1)])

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
                wrong = "^label_column must be a string, not blank$"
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
        # scientific name has 200000 letters and is the label of the event.
        name = "a" * 200000
        table = self.BIRDNET_HEADER + "\n0.0,3.0," + name + ",b,0.5,a.wav\n"
        output = self.convert("birdnet", table)
        self.assert_outcome(output, "pass")
        expected = [self.event(2, 0.0, 3.0, None, None, name, 0.5, "a.wav")]
        self.assert_events(output, expected, ["Common name"])
        # The same field in quotes, and one of 100000 quotes written twice,
        # which is 100000 quotes in the label. By construction: the table
        # has 200000 characters, and the helper holds a few copies of the
        # field. A pattern that keeps a way back for each character of the
        # field, or each pair of quotes, took 150 bytes for each, which is
        # 30 MB and 15 MB here; the limit is 20 bytes a character.
        for field, label in [(name, name), ('""' * 100000, '"' * 100000)]:
            with self.subTest(field=field[:4]):
                table = f'{self.BIRDNET_HEADER}\n0.0,3.0,"{field}",b,0.5,a.wav\n'
                tracemalloc.start()
                try:
                    output = self.convert("birdnet", table)
                    peak = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                self.assertLess(peak, 4_000_000)
                self.assert_outcome(output, "pass")
                expected = [self.event(2, 0.0, 3.0, None, None, label, 0.5, "a.wav")]
                self.assert_events(output, expected, ["Common name"])

    def test_missing_required_keys(self):
        self.assert_requires("format", "table", "source_files")

    def test_command_reports_malformed_input(self):
        # By hand: 4.5 is the begin time of selection 2, whose first row is line
        # 4 of the table, and with a decimal comma it is not a number.
        data = self.case(table=self.table().replace("4.5", "4,5"))
        self.assert_command_rejects(data, "Input error: row 4:")
