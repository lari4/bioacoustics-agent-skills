"""Helpers run on the shapes of real annotation files and on published values.

Header lines, column names and licence strings are those of real tools and
pages. Every table row is made up, in the shape of a real file that was run
from a private copy. Every expected number is computed here from the fixture text or from the
stated formula. None is copied from a helper result. The notes on each file
are in tests/fixtures/real/SOURCES.md, and the results on the real files are
in docs/real-file-check.md.
"""

import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from test_input_checks import EVENT_KEYS, command, load, run, write_input

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "real"
# Wilson lower bound for k hits out of k at the 0.95 level.
# z = -inv_cdf(0.025) of the standard normal, and the lower end of the
# Wilson interval for p = 1 is 1 / (1 + z^2 / n). The upper end is 1.
WILSON_PERFECT = {1: 0.206549, 2: 0.34238, 3: 0.438503}
DURATION_MISSING = "recording.duration_s is not given: no end was checked"
RATE_MISSING = "recording.sample_rate_hz is not given: no frequency checked"
EMPTY = "the table has a header row and no data rows"
# MPL TM 645 gives hydrophone calibrations from 177.0 to 177.2 dB re 1 µPa/V.
# The lowest, 177.0, is entered as the reciprocal unit the helper accepts. The level is 20*log10(fraction * V0 / p0) - M - gain.
# fraction = 1, V0 = 1 V zero-to-peak, water p0 = 1 µPa, so the level is -M - gain.
HYDROPHONE_DB = -177.0
SHEET_GAIN_DB = -1.8  # The sign written next to "system gain" in the memo.
MAPPED_GAIN_DB = 1.8  # The sign that gives the memo's end-to-end level, ~175.


def text(name):
    """Return a fixture as text."""
    return (FIX / name).read_text(encoding="utf-8")


def table_rows(name):
    """Return the header and the data rows of a tab-separated fixture."""
    lines = text(name).splitlines()
    header = lines[0].split("\t")
    rows = [line.split("\t") for line in lines[1:] if line]
    return header, [dict(zip(header, row)) for row in rows]


def file_times(offset, begin, end):
    """Return start and end from a Raven file offset, as the skill states them.

    start_s is the file offset. end_s is the offset plus End Time (s) less
    Begin Time (s). The sum is exact on the digits of the cells, then the
    nearest float.
    """
    start = Fraction(offset)
    stop = start + Fraction(end) - Fraction(begin)
    return float(start), float(stop)


def point_finding(row, cell):
    """Return the finding for a label whose start cell equals its end cell."""
    shown = f"{float(Fraction(cell)):.9f}"
    return f"row {row}: start {shown} s is not before end {shown} s"


def convert(fmt, table, files=1, **extra):
    """Run the converter the way the tests call a helper."""
    data = {"format": fmt, "table": table, "source_files": files}
    data.update(extra)
    return run("annotation-format-conversion", **data)


def level_input(gain_db, sensitivity):
    """Return a full-scale water level with the memo's hydrophone value.

    1 V at full scale is the memo's 0 dB re 1 V. The window of 1 s is not in
    the memo: with that window the exposure level equals the RMS level. The
    band ends are the two frequencies the memo names (250 Hz and 1 kHz). The
    level formula does not use the band. Uncertainties are left out: the memo
    was not read for an uncertainty figure.
    """
    return dict(
        medium="water",
        rms_fraction_fs=1,
        peak_fraction_fs=1,
        adc_full_scale_v=1,
        full_scale_convention="zero-to-peak",
        gain_db=gain_db,
        sensitivity={"value": sensitivity, "unit": "dB re 1 V/µPa"},
        averaging_window_s=1,
        band_hz=[250, 1000],
        clipped_samples=0,
    )


class RealFileTests(unittest.TestCase):
    """Tables in real shapes, published licence strings and one calibration memo."""

    def test_audacity_point_labels(self):
        table = text("audacity/point-labels-made-up.txt")
        rows = [line.split("\t") for line in table.splitlines() if line]
        self.assertEqual(len(rows), 4)  # Four labels, counted in the file.
        result = convert(
            "audacity", table, recording={"name": "made-up"}
        )
        # Audacity writes a point label with the same start and end. The
        # helper's rule says the start is not before the end, so the outcome
        # is a finding. Duration was not in the file, so that reason is
        # listed as well, after the findings.
        expected = [point_finding(i, row[0]) for i, row in enumerate(rows, 1)]
        self.assertEqual(result["outcome"], "finding")
        self.assertEqual(result["reasons"], expected + [DURATION_MISSING])
        self.assertEqual(result["columns_not_carried"], [])
        self.assertEqual(result["rows_collapsed"], 0)
        self.assertEqual(len(result["events"]), len(rows))
        for number, (event, row) in enumerate(zip(result["events"], rows), 1):
            self.assertEqual(list(event), list(EVENT_KEYS))
            start = float(Fraction(row[0]))
            self.assertEqual(event["recording"], "made-up")
            self.assertEqual(event["start_s"], start)
            self.assertEqual(event["end_s"], start)  # The two cells are the same text.
            self.assertEqual(event["label"], row[2])
            self.assertIsNone(event["score"])
            self.assertEqual(event["source_row"], number)

    def test_one_point_label_is_rejected_by_detector(self):
        # Smallest input that shows the handoff failure: the first line.
        line = text("audacity/point-labels-made-up.txt").splitlines()[0]
        result = convert(
            "audacity", line + "\n", recording={"name": "made-up"}
        )
        # No duration was declared, so that reason follows the finding.
        self.assertEqual(
            result["reasons"], [point_finding(1, "0.000000"), DURATION_MISSING]
        )
        with self.assertRaisesRegex(ValueError, "start_s must be below end_s"):
            run(
                "detector-performance-evaluation",
                reference=result["events"],
                detections=[{**result["events"][0], "score": 1}],
                match={"method": "iou", "threshold": 0.5},
                score_threshold=0.5,
                confidence_level=0.95,
            )

    def test_audacity_frequency_rows_made_up(self):
        table = text("audacity/frequency-rows-made-up.txt")
        result = convert(
            "audacity",
            table,
            recording={"name": "made-up.wav", "duration_s": 10, "sample_rate_hz": 48000},
        )
        # Line 2 holds -1 and 1000 Hz for the label on line 1. -1 is undefined.
        # Line 4 holds 500 Hz twice for the point label on line 3.
        self.assertEqual(result["outcome"], "finding")
        self.assertEqual(result["reasons"], [point_finding(3, "3.000000")])
        first, second = result["events"]
        self.assertEqual(first["start_s"], float(Fraction("1.000000")))
        self.assertEqual(first["end_s"], float(Fraction("2.000000")))
        self.assertIsNone(first["low_hz"])
        self.assertEqual(first["high_hz"], float(Fraction("1000.000000")))
        self.assertEqual(first["label"], "call")
        self.assertEqual(first["source_row"], 1)
        self.assertEqual(second["source_row"], 3)
        self.assertEqual(second["low_hz"], float(Fraction("500.000000")))
        self.assertEqual(second["high_hz"], float(Fraction("500.000000")))

    def test_birdnet_lite_semicolon_file_is_not_a_comma_table(self):
        table = text("birdnet/lite-shape-made-up.csv")
        lines = table.splitlines()
        self.assertEqual(len(lines), 4)  # Header plus three detections.
        self.assertNotIn(",", lines[0])
        result = convert("birdnet", table)
        # The comma reader sees each semicolon line as one field. None of the
        # five required headers is a column. The order is the helper's own: it
        # is the BIRDNET tuple in its analyze.py, and SKILL.md states no order.
        missing = [
            "Start (s)",
            "End (s)",
            "Confidence",
            "File",
            "Scientific name",
        ]
        self.assertEqual(result["outcome"], "undetermined")
        self.assertEqual(
            result["reasons"], [f"missing column {name!r}" for name in missing]
        )
        self.assertIsNone(result["events"])
        self.assertIsNone(result["columns_not_carried"])
        self.assertIsNone(result["rows_collapsed"])

    def test_nsnsd_rdata_names_are_not_analyzer_headers(self):
        table = text("birdnet/nsnsd-rdata-names.csv")
        header = table.strip().split(",")
        self.assertIn("scientific_name", header)
        self.assertIn("confidence", header)
        self.assertNotIn("Start (s)", header)
        result = convert("birdnet", table)
        # scientific_name has the letters of "Scientific name", and confidence
        # those of "Confidence", so the table is not converted. "start" does
        # not match "Start (s)": that header keeps its s once the parentheses
        # are removed. "filepath" does not match "File".
        alike = [
            "column 'scientific_name' is not read: it is not 'Scientific name'",
            "column 'confidence' is not read: it is not 'Confidence'",
        ]
        missing = [
            f"missing column {name!r}"
            for name in ("Start (s)", "End (s)", "Confidence", "File", "Scientific name")
        ]
        self.assertEqual(result["outcome"], "undetermined")
        self.assertEqual(result["reasons"], missing + alike)
        self.assertIsNone(result["events"])

    def test_analyzer_csv_header_with_no_detections(self):
        result = convert("birdnet", text("birdnet/analyzer-v24-csv-header.csv"))
        self.assertEqual(result["outcome"], "undetermined")
        self.assertEqual(result["reasons"], [EMPTY])
        self.assertEqual(result["events"], [])
        # Common name is not one of the five columns the converter reads.
        self.assertEqual(result["columns_not_carried"], ["Common name"])
        self.assertEqual(result["rows_collapsed"], 0)

    def test_analyzer_audacity_shape_drops_the_fourth_column(self):
        table = text("birdnet/analyzer-v24-audacity-shape-made-up.txt")
        cells = table.splitlines()[0].split("\t")
        self.assertEqual(cells[3], "0.2500")  # Written to four decimals, as the writer does.
        result = convert(
            "audacity",
            table,
            recording={"name": "made-up.wav", "duration_s": 10},
        )
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result["columns_not_carried"], ["column 4"])
        event = result["events"][0]
        self.assertEqual(event["label"], "Species example")
        self.assertIsNone(event["score"])  # The fourth cell is not the score.
        self.assertEqual(event["start_s"], 0.0)
        self.assertEqual(event["end_s"], 3.0)
        with self.assertRaisesRegex(ValueError, "score must be a number"):
            run(
                "detector-performance-evaluation",
                reference=[event],
                detections=[event],
                match={"method": "iou", "threshold": 0.5},
                score_threshold=0.5,
                confidence_level=0.95,
            )
        # The caller copies the fourth cell. The helper did not.
        detection = {**event, "score": float(Fraction(cells[3]))}
        scored = run(
            "detector-performance-evaluation",
            reference=[event],
            detections=[detection],
            match={"method": "iou", "threshold": 0.5},
            # 0.2 is below the 0.25 copied from column 4. It is not in the file.
            score_threshold=0.2,
            confidence_level=0.95,
            minimum_precision=0.5,
            minimum_recall=0.5,
        )
        # One detection, the same interval as the one reference event: IoU is 1.
        # 0.25 is above 0.2, so it is kept.
        self.assertEqual(scored["outcome"], "pass")
        self.assertEqual(scored["pooled"]["true_positives"], 1)
        self.assertEqual(scored["pooled"]["false_positives"], 0)
        self.assertEqual(scored["pooled"]["false_negatives"], 0)
        self.assertEqual(scored["pooled"]["precision"], 1)
        self.assertEqual(scored["pooled"]["recall"], 1)

    def test_kaleidoscope_header_is_not_a_supported_format(self):
        table = text("kaleidoscope/analyzer-v24-kaleidoscope-header.csv")
        as_birdnet = convert("birdnet", table)
        alike = [
            "column 'scientific_name' is not read: it is not 'Scientific name'",
            "column 'confidence' is not read: it is not 'Confidence'",
        ]
        missing = [
            f"missing column {name!r}"
            for name in ("Start (s)", "End (s)", "Confidence", "File", "Scientific name")
        ]
        self.assertEqual(as_birdnet["reasons"], missing + alike)
        self.assertIsNone(as_birdnet["events"])
        as_raven = convert("raven", table)
        self.assertEqual(
            as_raven["reasons"],
            ["missing column 'Begin Time (s)'", "missing column 'End Time (s)'"],
        )
        with self.assertRaisesRegex(ValueError, "format must be raven, audacity or birdnet"):
            convert("kaleidoscope", table)
        with self.assertRaisesRegex(ValueError, "is not a number"):
            convert("audacity", table)

    def test_raven_offset_equal_to_the_begin_time(self):
        header, rows = table_rows("raven/offset-equals-begin-made-up.txt")
        self.assertEqual(len(rows), 3)
        bare = convert("raven", text("raven/offset-equals-begin-made-up.txt"), label_column="Quality")
        self.assertEqual(bare["outcome"], "undetermined")
        self.assertEqual(bare["reasons"], [DURATION_MISSING, RATE_MISSING])
        self.assertEqual(bare["columns_not_carried"], ["View", "Begin Path", "End File"])
        self.assertEqual(bare["rows_collapsed"], 0)
        self.assertEqual(len(bare["events"]), len(rows))
        # 120 s and 48000 Hz are not in the table. The highest high frequency
        # in the file is 14800.250 Hz, under half of 48000, and every end is
        # under 120 s. The supplied name is ignored: Begin File is present.
        result = convert(
            "raven",
            text("raven/offset-equals-begin-made-up.txt"),
            label_column="Quality",
            recording={"name": "not-used.wav", "duration_s": 120, "sample_rate_hz": 48000},
        )
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["rows_collapsed"], 0)
        self.assertEqual(len(result["events"]), len(rows))
        # The header is line 1, so the first selection is on line 2.
        for number, (event, row) in enumerate(zip(result["events"], rows), 2):
            start, end = file_times(row["File Offset (s)"], row["Begin Time (s)"], row["End Time (s)"])
            # In this table the offset is the begin time with fewer decimals.
            self.assertEqual(Fraction(row["File Offset (s)"]), Fraction(row["Begin Time (s)"]))
            self.assertEqual(event["recording"], row["Begin File"])
            self.assertNotEqual(event["recording"], "not-used.wav")
            self.assertEqual(event["start_s"], start)
            self.assertEqual(event["end_s"], end)
            self.assertEqual(event["end_s"], float(Fraction(row["End Time (s)"])))
            self.assertEqual(event["low_hz"], float(Fraction(row["Low Freq (Hz)"])))
            self.assertEqual(event["high_hz"], float(Fraction(row["High Freq (Hz)"])))
            self.assertEqual(event["label"], row["Quality"])
            self.assertEqual(event["channel"], 1)
            self.assertIsNone(event["score"])
            self.assertEqual(event["source_row"], number)
            self.assertEqual(list(event), list(EVENT_KEYS))

    def test_raven_rounded_offset_and_no_label(self):
        _, rows = table_rows("raven/rounded-offset-made-up.txt")
        result = convert(
            "raven",
            text("raven/rounded-offset-made-up.txt"),
            recording={"duration_s": 120, "sample_rate_hz": 48000},
        )
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result["rows_collapsed"], 0)
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(result["events"]), len(rows))
        for event, row in zip(result["events"], rows):
            start, end = file_times(
                row["File Offset (s)"], row["Begin Time (s)"], row["End Time (s)"]
            )
            # The offset has fewer decimals than Begin Time, so the end is not the end cell.
            self.assertNotEqual(Fraction(row["File Offset (s)"]), Fraction(row["Begin Time (s)"]))
            self.assertEqual(event["start_s"], start)
            self.assertEqual(event["end_s"], end)
            self.assertIsNone(event["label"])
            self.assertEqual(event["recording"], row["Begin File"])
        with self.assertRaisesRegex(ValueError, "label must be text"):
            run(
                "detector-performance-evaluation",
                reference=result["events"],
                detections=[],
                match={"method": "iou", "threshold": 0.5},
                score_threshold=0.5,
                confidence_level=0.95,
            )

    def test_analyzer_raven_header_does_not_carry_confidence(self):
        result = convert("raven", text("raven/analyzer-v24-raven-header.txt"))
        self.assertEqual(result["outcome"], "undetermined")
        self.assertEqual(result["reasons"], [EMPTY])
        self.assertEqual(result["events"], [])
        self.assertEqual(
            result["columns_not_carried"],
            ["View", "Common Name", "Species Code", "Confidence"],
        )

    def test_two_views_collapse_when_they_agree(self):
        result = convert(
            "raven",
            text("raven/two-views-made-up.txt"),
            recording={"name": "made-up.wav", "duration_s": 10, "sample_rate_hz": 48000},
        )
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result["rows_collapsed"], 1)  # Two rows, one selection.
        self.assertEqual(len(result["events"]), 1)
        self.assertEqual(result["columns_not_carried"], ["View"])
        event = result["events"][0]
        self.assertEqual(event["recording"], "made-up.wav")
        self.assertEqual(event["start_s"], 1.25)
        self.assertEqual(event["end_s"], 1.75)
        self.assertEqual(event["source_row"], 2)  # The first view. The header is line 1.
        self.assertIsNone(event["label"])

    def test_two_recordings_without_a_file_offset_are_not_converted(self):
        table = text("raven/multi-file-no-offset-made-up.txt")
        one = convert("raven", table, files=1)
        self.assertEqual(one["outcome"], "undetermined")
        self.assertEqual(
            one["reasons"],
            ["the rows are of 2 recordings and there is no File Offset (s)"],
        )
        self.assertIsNone(one["events"])
        two = convert("raven", table, files=2)
        self.assertEqual(
            two["reasons"],
            ["source_files is above 1 without Begin File and File Offset (s)"],
        )

    def test_user_command_on_a_raven_table(self):
        data = {
            "format": "raven",
            "table": text("raven/offset-equals-begin-made-up.txt"),
            "source_files": 1,
            "label_column": "Quality",
        }
        with tempfile.TemporaryDirectory() as folder:
            path = write_input(folder, data)
            done = command("annotation-format-conversion", path)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), load("annotation-format-conversion")(data))

    def test_detector_accepts_raven_events_when_the_caller_adds_scores(self):
        _, rows = table_rows("raven/offset-equals-begin-made-up.txt")
        reference = convert(
            "raven",
            text("raven/offset-equals-begin-made-up.txt"),
            label_column="Quality",
            recording={"duration_s": 120, "sample_rate_hz": 48000},
        )["events"]
        # The events go on as the converter returned them, with every key and
        # with both frequencies. What they must hold is read from the file.
        self.assertEqual(len(reference), len(rows))
        for event, row in zip(reference, rows):
            times = file_times(
                row["File Offset (s)"], row["Begin Time (s)"], row["End Time (s)"]
            )
            self.assertEqual(list(event), list(EVENT_KEYS))
            self.assertEqual((event["start_s"], event["end_s"]), times)
            self.assertEqual(event["label"], row["Quality"])
            self.assertEqual(event["low_hz"], float(Fraction(row["Low Freq (Hz)"])))
            self.assertEqual(event["high_hz"], float(Fraction(row["High Freq (Hz)"])))
        # The two "l" selections do not overlap: 42.901020304 s is before 43.08 s.
        self.assertLess(reference[1]["end_s"], reference[2]["start_s"])
        # 0.9 is not in the Raven table. The table has no score column.
        detections = [{**event, "score": 0.9} for event in reference]
        result = run(
            "detector-performance-evaluation",
            reference=reference,
            detections=detections,
            match={"method": "iou", "threshold": 0.5},
            score_threshold=0.5,
            confidence_level=0.95,
            minimum_precision=0.5,
            minimum_recall=0.5,
        )
        # Each detection is the same interval and label as one reference event,
        # and 0.9 is above 0.5, so each is a true positive. IoU of an interval
        # with itself is 1, which is above 0.5.
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result["reasons"], [])
        pooled = result["pooled"]
        self.assertEqual(pooled["true_positives"], 3)
        self.assertEqual(pooled["false_positives"], 0)
        self.assertEqual(pooled["false_negatives"], 0)
        self.assertEqual(pooled["precision"], 1)
        self.assertEqual(pooled["recall"], 1)
        self.assertEqual(pooled["f1"], 1)  # 2*3 / (2*3 + 0 + 0)
        self.assertEqual(pooled["average_precision"], 1)  # Every detection hits.
        self.assertEqual(pooled["precision_interval"], [WILSON_PERFECT[3], 1.0])
        self.assertEqual(pooled["recall_interval"], [WILSON_PERFECT[3], 1.0])
        # One "m" and two "l" labels, from the Quality column, in file order.
        self.assertEqual(result["labels"]["m"]["true_positives"], 1)
        self.assertEqual(result["labels"]["l"]["true_positives"], 2)
        self.assertEqual(result["labels"]["m"]["precision_interval"], [WILSON_PERFECT[1], 1.0])
        self.assertEqual(result["labels"]["l"]["recall_interval"], [WILSON_PERFECT[2], 1.0])
        self.assertEqual(
            result["recordings"]["made-up.wav"],
            {"true_positives": 3, "false_positives": 0, "false_negatives": 0},
        )

    def test_converter_output_is_not_an_agreement_input(self):
        converted = convert(
            "raven",
            text("raven/offset-equals-begin-made-up.txt"),
            label_column="Quality",
        )
        with self.assertRaises(KeyError):
            run("inter-annotator-agreement", **converted)
        # The user command ends the same input with one line of text.
        with tempfile.TemporaryDirectory() as folder:
            done = command("inter-annotator-agreement", write_input(folder, converted))
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stderr.strip(), "Input error: 'labels'")
        _, rows = table_rows("raven/offset-equals-begin-made-up.txt")
        qualities = [row["Quality"] for row in rows]
        self.assertEqual(qualities, ["m", "l", "l"])
        with self.assertRaisesRegex(ValueError, "two or more raters"):
            run("inter-annotator-agreement", labels={"rater-1": qualities})
        # The second list is not a second annotator. Alpha is 0 because the second
        # list is "l" three times: two items agree and one does not, and the
        # chance agreement of those margins is the same 2/3.
        # observed = 2/3. Chance for kappa is (1*0 + 2*3) / 9 = 2/3.
        # For alpha, n = 6 ratings, same-label pairs of the totals are 5*4 = 20,
        # and 20 / (6*5) = 2/3, so alpha is 0 as well.
        result = run(
            "inter-annotator-agreement",
            labels={"rater-1": qualities, "not-a-second-annotator": ["l", "l", "l"]},
            minimum_alpha=0.8,
        )
        self.assertEqual(result["outcome"], "finding")
        self.assertEqual(result["alpha"], 0.0)
        self.assertEqual(result["cohen_kappa"], 0.0)
        self.assertEqual(result["observed_agreement"], float(Fraction(2, 3)))
        self.assertEqual(result["disagreeing_pairs"], [["l", "m", 1]])
        self.assertEqual(result["items_used"], 3)
        self.assertEqual(result["items_dropped"], 0)
        self.assertEqual(
            result["reasons"],
            ["alpha 0.000000 is below minimum_alpha 0.800000"],
        )

    def test_xeno_canto_api_licence_strings_are_recognized(self):
        url, short = text("xeno-canto/api-licence-strings.txt").splitlines()
        self.assertEqual(url, "https://creativecommons.org/licenses/by-nc-sa/4.0/")
        self.assertEqual(short, "CC-BY-NC-4.0")
        # redistribute is false, so a missing recordist is not a conflict.
        # The API page that held these strings does not name a recordist.
        result = run(
            "creative-commons-license-propagation",
            intended_use={"commercial": False, "modify": False, "redistribute": False},
            records=[
                {"id": 1, "recordist": None, "license": url},
                {"id": 2, "recordist": None, "license": short},
            ],
        )
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["unrecognized_records"], 0)
        self.assertEqual(
            result["license_counts"], {"CC BY-NC 4.0": 1, "CC BY-NC-SA 4.0": 1}
        )
        self.assertEqual(
            result["conditions"],
            {
                "attribution": True,
                "non_commercial": True,
                "no_derivatives": False,
                "share_alike": True,
            },
        )

    def test_creative_commons_legal_title_is_not_the_short_form(self):
        title = text("birdnet/lite-license-title.txt").strip()
        self.assertIn("International", title)
        result = run(
            "creative-commons-license-propagation",
            intended_use={"commercial": False, "modify": False, "redistribute": False},
            records=[{"id": 1, "recordist": None, "license": title}],
        )
        self.assertEqual(result["outcome"], "undetermined")
        self.assertEqual(result["unrecognized_records"], 1)
        self.assertEqual(result["license_counts"], {})
        self.assertEqual(
            result["reasons"],
            [f"licence not recognized: 1 of 1 records: {json.dumps(title)}"],
        )
        # The spelled-out name is not a form the helper reads, so the last word
        # is not the cause. The abbreviation of the same licence is read.
        for name, counts in (
            (title.removesuffix(" International"), {}),
            ("CC BY-NC-SA 4.0", {"CC BY-NC-SA 4.0": 1}),
        ):
            other = run(
                "creative-commons-license-propagation",
                intended_use={"commercial": False, "modify": False, "redistribute": False},
                records=[{"id": 1, "recordist": None, "license": name}],
            )
            self.assertEqual(other["license_counts"], counts, name)

    def test_xeno_canto_is_not_a_converter_format(self):
        # Not a fetched recording. The API was not called.
        made_up = '{"lic": "https://creativecommons.org/licenses/by-nc-sa/4.0/"}'
        with self.assertRaisesRegex(ValueError, "format must be raven, audacity or birdnet"):
            convert("xeno-canto", made_up)

    def test_mpl_tm_645_sign_mapping(self):
        # Copied sign: M = -177.0 and gain = -1.8. Level = -M - gain = 178.8.
        copied = run("acoustic-units-and-calibration", **level_input(SHEET_GAIN_DB, HYDROPHONE_DB))
        self.assertEqual(copied["outcome"], "undetermined")
        self.assertEqual(copied["spl_rms_db"], 178.8)
        self.assertEqual(copied["spl_zero_to_peak_db"], 178.8)  # The peak fraction is also 1.
        self.assertEqual(copied["sel_db"], 178.8)  # The window is 1 s.
        self.assertEqual(copied["spl_rms_reference"], "dB re 1 µPa")
        self.assertEqual(
            copied["reasons"],
            ["uncertainties_db and max_uncertainty_db not declared, so the uncertainty was not judged"],
        )
        # Mapped sign: gain entered as +1.8. Level = 177.0 - 1.8 = 175.2 by
        # this sum. The memo itself gives its end-to-end calibrations as
        # "~175 dB re 1 µPa/V" and does not write 175.2. This is not the sign
        # the memo writes next to "system gain".
        mapped = run(
            "acoustic-units-and-calibration", **level_input(MAPPED_GAIN_DB, HYDROPHONE_DB)
        )
        self.assertEqual(mapped["spl_rms_db"], 175.2)
        positive = run("acoustic-units-and-calibration", **level_input(0, 177.0))
        self.assertEqual(positive["outcome"], "finding")
        self.assertIsNone(positive["spl_rms_db"])
        self.assertIsNone(positive["spl_zero_to_peak_db"])
        self.assertIsNone(positive["sel_db"])
        self.assertIn("is positive", positive["reasons"][0])
        bad = level_input(0, -177.0)
        bad["sensitivity"] = {"value": 177.0, "unit": "dB re 1 µPa/V"}
        with self.assertRaisesRegex(ValueError, "sensitivity unit must be one of"):
            run("acoustic-units-and-calibration", **bad)

    def test_birdnet_24_registry_matches_the_pages_that_were_opened(self):
        # 48000 Hz, 3 s and embedding 1024 are the BirdNET 2.4 lines on
        # https://birdnet-team.github.io/BirdNET-Analyzer/stable/models.html .
        # Channels and the label scheme are "not stated" in the shipped
        # registry, so the outcome stays undetermined when they are declared.
        result = run(
            "model-input-contract-check",
            model={"name": "BirdNET", "version": "2.4"},
            declared={
                "model_input_sample_rate_hz": 48000,
                "window_s": 3,
                "channels": 1,
                "embedding_size": 1024,
                "label_scheme": "a scheme",
            },
        )
        self.assertEqual(result["outcome"], "undetermined")
        self.assertEqual(result["mismatches"], [])
        self.assertEqual(result["skipped"], ["channels", "label_scheme"])
        self.assertEqual(
            result["reasons"],
            [
                "channels is 'not stated' in the registry entry: not compared",
                "label_scheme is 'not stated' in the registry entry: not compared",
            ],
        )
        self.assertEqual(result["licenses"]["weights"]["value"], "primary sources conflict")
        self.assertEqual(result["licenses"]["code"]["value"], "MIT")
        self.assertEqual(result["licenses"]["training_data"]["value"], "not stated")


if __name__ == "__main__":
    unittest.main()
