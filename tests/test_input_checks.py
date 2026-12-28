"""Scaffold and cross-skill tests for the skills on template 2.

Each skill has its own module, tests/test_<skill>.py, which imports what it
needs from here: load(), run(), command(), the worked example, InputCheckTests
and the keys of the shared event format. The modules find this one when the
tests are discovered in tests/, as python3 -m unittest discover -s tests does
from the root of the repository. Add -p "test_<skill>.py" to run one module.
"""

import functools
import json
import random
import re
import runpy
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

from catalog import build_catalog, read_utf8  # noqa: E402
from checks import check_outcome  # noqa: E402

# The shared event format, in the order docs/skill-contract.md lists the keys.
EVENT_KEYS = (
    "recording",
    "start_s",
    "end_s",
    "low_hz",
    "high_hz",
    "label",
    "channel",
    "score",
    "source_row",
)
# The keys a helper that reads events requires. The others are optional.
REQUIRED_EVENT_KEYS = ("recording", "start_s", "end_s", "label")


def load(name):
    """Return the analyze function of the helper of a skill."""
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))["analyze"]


@functools.lru_cache(maxsize=None)
def module(name):
    """Return the names that the helper of a skill defines, run once."""
    return runpy.run_path(str(SKILLS / name / "scripts/analyze.py"))


def outcome_of(analyze, data):
    """Return what a helper gives as JSON text, or the class of what it raises.

    Malformed input raises ValueError or KeyError. Any other exception is not
    caught here, and fails the test that called.
    """
    try:
        return json.dumps(analyze(data), ensure_ascii=True, allow_nan=False)
    except (ValueError, KeyError) as error:
        return type(error).__name__


def places(node, path=()):
    """Yield the path of every value in a JSON value, the value itself first."""
    yield path
    if isinstance(node, (dict, list)):
        pairs = node.items() if isinstance(node, dict) else enumerate(node)
        for key, value in pairs:
            yield from places(value, (*path, key))


def put(data, path, value):
    """Return a copy of a JSON value with another value at a path."""
    changed = json.loads(json.dumps(data))
    if not path:
        return value
    parent = changed
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    return changed


# The skills whose helper reads names, and what holds free text that is only
# echoed: the settings of a model, which are any JSON, and the note of a
# registry field. docs/skill-contract.md, "Text", is not about those.
NAMED = (
    "annotation-format-conversion",
    "circular-analysis-audit",
    "cluster-validation-indices",
    "clustered-resampling-inference",
    "creative-commons-license-propagation",
    "detector-performance-evaluation",
    "grouped-split-design",
    "inter-annotator-agreement",
    "linear-probe-evaluation",
    "model-input-contract-check",
    "pretraining-contamination-audit",
    "pseudoreplication-audit",
    "recorder-site-shortcut-probe",
    "score-threshold-calibration",
    "tdoa-localization",
    "time-shift-surrogate-test",
)


def free_text(name, path):
    """Say whether a place of a worked example holds text that is only echoed."""
    if name == "score-threshold-calibration":
        return path[:2] == ("model", "settings")
    return name == "model-input-contract-check" and path[-1:] == ("note",)


def generated_texts(count, seed=20261226):
    """Return texts that mix what the Text rule is about.

    Letters, combining marks (U+0345 folds to a letter), letters whose NFC
    form is another code point (the angstrom sign) or whose case folding is
    longer (sharp s, dotted capital I), Hangul jamo that NFC joins, a letter
    above U+FFFF, four kinds of space and the two joiners, which are part of
    a name inside it, and characters that are no part of one: a tab, a line
    feed, a zero-width space, a soft hyphen, a byte-order mark, and five that
    str.isprintable() lets by: the grapheme joiner, a variation selector of
    each block, a Hangul filler and the blank Braille pattern.
    """
    shown = "abcXY e\u0301\u0323\u0345\u00e9\u212b\u00df\u0130\u1100\u1161"
    shown += "\U0001f600 \"\\" + "abcXY" + " \u00a0\u2003\u3000\u200c\u200d"
    hidden = "\t\n\u200b\u00ad\ufeff\u034f\ufe0f\U000e0100\u3164\u2800"
    rng = random.Random(seed)
    texts = []
    for n in range(count):
        letters = shown if n % 3 else shown + hidden  # One in three may hide one.
        texts.append("".join(rng.choice(letters) for _ in range(rng.randint(1, 8))))
    return texts


# Letters, marks and one symbol that Unicode does not draw. The ranges are
# the lines of DerivedCoreProperties.txt for Default_Ignorable_Code_Point
# whose characters are of the categories Lo and Mn (the other lines are of Cf
# and Cn, which no category below lets by), copied by hand, and U+2800, the
# Braille pattern without a dot.
NOT_DRAWN = (
    (0x034F, 0x034F),  # COMBINING GRAPHEME JOINER
    (0x115F, 0x1160),  # HANGUL CHOSEONG FILLER, HANGUL JUNGSEONG FILLER
    (0x17B4, 0x17B5),  # KHMER VOWEL INHERENT AQ, AA
    (0x180B, 0x180D),  # MONGOLIAN FREE VARIATION SELECTOR ONE to THREE
    (0x180F, 0x180F),  # MONGOLIAN FREE VARIATION SELECTOR FOUR
    (0x2800, 0x2800),  # BRAILLE PATTERN BLANK
    (0x3164, 0x3164),  # HANGUL FILLER
    (0xFE00, 0xFE0F),  # VARIATION SELECTOR-1 to -16
    (0xFFA0, 0xFFA0),  # HALFWIDTH HANGUL FILLER
    (0xE0100, 0xE01EF),  # VARIATION SELECTOR-17 to -256
)


# Names as they are really written, from the review that found them refused:
# Persian is spelled with the zero-width non-joiner U+200C and Sinhala with
# the zero-width joiner U+200D, a Japanese keyboard types the ideographic
# space U+3000, and a folder may be called with two spaces in a row.
REAL_NAMES = {
    "a Persian word with U+200C": "\u0645\u06cc\u200c\u062e\u0648\u0627\u0646\u062f",
    "a Windows path with a Persian folder": (
        "C:\\Users\\Ali\\\u0636\u0628\u0637\u200c\u0647\u0627\\rec1.wav"
    ),
    "a Sinhala file name with U+200D": (
        "\u0dc1\u0dca\u200d\u0dbb\u0dd3 \u0dbd\u0d82\u0d9a\u0dcf.wav"
    ),
    "a Japanese file name with U+3000": "\u9332\u97f3\u300001.wav",
    "a file name with two spaces": "rec  01.wav",
}
JOINERS = "\u200c\u200d"


def first_fault(text):
    """Return what is no part of a name in a text, or None for a name.

    The rule of docs/skill-contract.md, "Text", written a second time,
    character by character from the Unicode category of each. A letter, a
    mark, a number, a punctuation mark or a symbol shows (L, M, N, P, S)
    unless it is one of NOT_DRAWN. A space (Zs) and the two joiners are part
    of a name anywhere but at its ends. The fault is the place of the first
    other character, counted from 1, its code point, and whether it is a
    space or a joiner at an end.
    """
    for at, c in enumerate(text, 1):
        inside = unicodedata.category(c) == "Zs" or c in JOINERS
        if inside and at in (1, len(text)):
            return at, ord(c), True
        hidden = any(first <= ord(c) <= last for first, last in NOT_DRAWN)
        if not inside and (unicodedata.category(c)[0] not in "LMNPS" or hidden):
            return at, ord(c), False
    return None


def fault_text(what, text):
    """Return the error of form() for a text of 1 to 1000 characters that is no name."""
    at, code, end = first_fault(text)
    tail = " at an end of it" if end else ""
    return f"{what}: character {at} of {len(text)}, U+{code:04X}, is no part of a name{tail}"


def is_name(text):
    """Say whether a text is a name: 1 to 1000 characters and none at fault."""
    return 0 < len(text) <= 1000 and first_fault(text) is None


def look_of(name):
    """Return the look of a name, written a second time: the name without its
    joiners and with each run of spaces as one U+0020, in NFC."""
    seen = []
    for c in name:
        if unicodedata.category(c) == "Zs":
            if seen[-1:] != [" "]:
                seen.append(" ")
        elif c not in JOINERS:
            seen.append(c)
    return unicodedata.normalize("NFC", "".join(seen))


def run(name, **data):
    """Return what the helper of a skill gives for the keyword arguments as input."""
    return load(name)(data)


def command(name, *arguments):
    """Run the helper of a skill as a command, from the skill directory."""
    return subprocess.run(
        [sys.executable, "-I", "scripts/analyze.py", *arguments],
        cwd=SKILLS / name,
        capture_output=True,
        encoding="utf-8",
    )


def example_input(name):
    """Return the input of the worked example of a skill."""
    return json.loads(read_utf8(SKILLS / name / "examples/input.json"))


def example_output(name):
    """Return the committed output of the worked example of a skill."""
    return json.loads(read_utf8(SKILLS / name / "examples/output.json"))


def write_input(folder, data):
    """Write an input as input.json in a folder and return the path as text."""
    file = Path(folder) / "input.json"
    file.write_text(json.dumps(data), encoding="utf-8")
    return str(file)


class InputCheckTests(unittest.TestCase):
    NAME = None  # The skill a class tests.
    OUTPUT_KEYS = None  # The keys of its output, in order, for every outcome.

    def assert_command_rejects(self, data, *texts):
        """Check that the command of the skill reports an input as unusable.

        It exits non-zero and prints no result. Its message starts with
        "Input error: " and holds each of the texts given.
        """
        with tempfile.TemporaryDirectory() as folder:
            result = command(self.NAME, write_input(folder, data))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Input error: "), result.stderr)
        for text in texts:
            self.assertIn(text, result.stderr)

    def assert_requires(self, *keys):
        """Check that the helper needs each of the keys and needs an input.

        The worked example without one of the keys raises KeyError, and so
        does an input without any key.
        """
        for key in keys:
            with self.subTest(lacks=key):
                data = example_input(self.NAME)
                del data[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, **data)
        with self.assertRaises(KeyError):
            run(self.NAME)

    def assert_form(self, output):
        """Check the outcome and the reasons, and that the keys are the same
        for every outcome, as docs/skill-contract.md asks."""
        self.assertEqual(check_outcome(output), [])
        self.assertEqual(list(output), self.OUTPUT_KEYS)

    def assert_outcome(self, output, outcome, *reasons):
        """Check the form of the output, its outcome and its reasons.

        Each text given in reasons must be part of at least one reason.
        """
        self.assert_form(output)
        self.assertEqual(output["outcome"], outcome, output["reasons"])
        for text in reasons:
            self.assertTrue(
                any(text in reason for reason in output["reasons"]),
                f"no reason contains {text!r}: {output['reasons']}",
            )


class ScaffoldTests(InputCheckTests):
    """The outcome assertion does what the skill tests rely on."""

    OUTPUT_KEYS = ["outcome", "reasons"]

    def test_outcome_assertion_accepts(self):
        self.assert_outcome({"outcome": "pass", "reasons": []}, "pass")
        self.assert_outcome(
            {"outcome": "finding", "reasons": ["gap 2 is long", "no limit"]},
            "finding",
            "no limit",
            "gap 2",
        )

    def test_outcome_assertion_rejects(self):
        finding = {"outcome": "finding", "reasons": ["gap 2 is long", "no limit"]}
        for label, output, outcome, reasons in [
            ("another outcome", finding, "undetermined", []),
            ("a reason that is absent", finding, "finding", ["gap 3"]),
            # The two texts are in different reasons, so neither holds this one.
            ("a text across two reasons", finding, "finding", ["long no limit"]),
            ("no reason", {"outcome": "finding", "reasons": []}, "finding", []),
            ("no reasons key", {"outcome": "pass"}, "pass", []),
            ("an unknown outcome", {"outcome": "ok", "reasons": ["a"]}, "ok", []),
            ("not an object", ["pass"], "pass", []),
            ("one key more", {"outcome": "pass", "reasons": [], "x": 1}, "pass", []),
            ("another order", {"reasons": [], "outcome": "pass"}, "pass", []),
        ]:
            with self.subTest(label):
                with self.assertRaises(AssertionError):
                    self.assert_outcome(output, outcome, *reasons)


class EveryInputCheckTests(unittest.TestCase):
    """What holds for the helper of every template 2 skill, of any category."""

    @classmethod
    def setUpClass(cls):
        # Not in the class body: a catalog that cannot be built would then stop
        # the import of this module and of every module that imports it.
        cls.NAMES = sorted(
            skill["name"]
            for skill in build_catalog(ROOT)
            if skill["template"] == "2"
        )

    def test_there_are_input_checks(self):
        # The loops below must not pass because they ran over nothing, or
        # over one category only: the two oldest skills, ten data-readiness
        # skills and the four on independent units.
        self.assertGreaterEqual(len(self.NAMES), 16)
        for name in ("spectrogram-analysis", "time-shift-surrogate-test"):
            self.assertIn(name, self.NAMES)

    def test_input_that_is_not_an_object(self):
        for name in self.NAMES:
            analyze = load(name)
            for value in ([], None, "text", 1, 1.5, True):
                with self.subTest(skill=name, value=value):
                    with self.assertRaises(ValueError):
                        analyze(value)

    def test_command_block_is_the_same_in_every_helper(self):
        # docs/skill-contract.md, "Helper": each helper carries its own copy
        # of load() and of the command block. The copies are compared as text
        # from "def load(text):" to the end, so the tests of load() below
        # hold for every command. One helper prints with ensure_ascii=False,
        # for the units of its output, on two lines of its own.
        own = (
            "        sys.stdout.reconfigure(encoding=\"utf-8\")"
            "  # The references hold µ and ².\n"
            "        print(json.dumps(result, indent=2, ensure_ascii=False,"
            " allow_nan=False))\n"
        )
        usual = "        print(json.dumps(result, indent=2, allow_nan=False))\n"
        blocks = {}
        for name in self.NAMES:
            text = read_utf8(SKILLS / name / "scripts/analyze.py")
            self.assertEqual(text.count("\ndef load(text):\n"), 1, name)
            block = text[text.index("\ndef load(text):\n") :]
            if name == "acoustic-units-and-calibration":
                self.assertEqual(block.count(own), 1)
                block = block.replace(own, usual)
            blocks[name] = block
        self.assertEqual(len(set(blocks.values())), 1, sorted(blocks))
        (block,) = set(blocks.values())
        self.assertIn("analyze(load(Path(sys.argv[1]).read_text(", block)
        self.assertNotIn("json.loads(Path", block)

    def test_load_refuses_what_json_loads_changes(self):
        # docs/skill-contract.md, "Helper". json.loads alone keeps the last of
        # two equal keys and reads each of these numbers as another one,
        # before any range check of a helper sees it. By hand: 1e-400 is
        # below the smallest float, 4.9e-324, and 1e400 above the largest,
        # 1.8e308; 0.1 followed by fifteen zeros and a 1 lies nearer to the
        # float of 0.1 than to its neighbour 0.10000000000000002; 2**53 + 1 is
        # 9007199254740993 and a float holds only even whole numbers there.
        refused = [
            '{"a": 1, "a": 2}',
            '{"a": 1, "a": 1}',
            '{"a": 1, "b": {"c": [], "c": []}}',
            '[{"x": null, "y": 1, "x": null}]',
            '{"a": 1, "\\u0061": 2}',  # The escape writes the same key.
            "1e400",
            "-1e400",
            "1e-400",
            "-1e-400",
            "[0.0000000001e-400]",
            "0.10000000000000001",
            "0.1000000000000000000000000001",
            "9007199254740993.0",
            "1e23456789012345678901234567890",
            "1e-23456789012345678901234567890",
            '{"a": [1.5, {"b": 1E-9999}]}',
            "NaN",
            "Infinity",
            "-Infinity",
            '{"a": NaN}',
        ]
        # Read as the number that is written: the text and its value by hand.
        kept = {
            "0.1": Fraction(1, 10),
            "1.50": Fraction(3, 2),
            "-0.0": 0,
            "0e400": 0,
            "0.000e-999999999999": 0,
            "1E5": 100000,
            "1e22": 10**22,
            "5e-324": Fraction(5, 10**324),
            "1700000000.123456": Fraction(1700000000123456, 10**6),
            "0.30000000000000004": Fraction(30000000000000004, 10**17),
            "123456789012345.6": Fraction(1234567890123456, 10),
            "0.1e1": 1,
        }
        for name in self.NAMES:
            read = module(name)["load"]
            for text in refused:
                with self.subTest(skill=name, refused=text):
                    with self.assertRaises(ValueError):
                        read(text)
            for text, value in kept.items():
                with self.subTest(skill=name, kept=text):
                    found = read(text)
                    self.assertIs(type(found), float)
                    self.assertEqual(Fraction(str(found)), value)
            # A whole number is exact at any size, and the rest of JSON is
            # read as json.loads reads it.
            self.assertEqual(read("1" + "0" * 39 + "7"), 10**40 + 7)
            usual = '{"a": [1, -2, true, null, "x\\u00e9"], "b": {"a": 0.5}}'
            self.assertEqual(read(usual), json.loads(usual))

    def test_command_refuses_what_load_refuses(self):
        # The worked example of each skill with one more key at the top that
        # no helper reads. A key twice or a number that a float does not hold
        # is malformed wherever it stands, so the command must stop on it.
        added = {
            "a key twice": '"zz": {"a": 1, "a": 1}',
            "a number that a float reads as 0": '"zz": [-1e-400]',
        }
        with tempfile.TemporaryDirectory() as folder:
            for name in self.NAMES:
                text = read_utf8(SKILLS / name / "examples/input.json").rstrip()
                self.assertTrue(text.endswith("}"), name)
                for label, pair in added.items():
                    file = Path(folder) / "input.json"
                    file.write_text(f"{text[:-1]}, {pair}}}", encoding="utf-8")
                    # Without the fault the file is read: json.loads accepts it.
                    self.assertIn("zz", json.loads(read_utf8(file)))
                    with self.subTest(skill=name, case=label):
                        result = command(name, str(file))
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, "")
                        self.assertTrue(result.stderr.startswith("Input error: "))
                        self.assertNotIn("Traceback", result.stderr)

    def test_command_reads_a_file_that_starts_with_a_byte_order_mark(self):
        # docs/skill-contract.md, "Helper": programs on Windows write the
        # three bytes EF BB BF before the text, and the command takes them as
        # no part of it: the worked example prints its output. One mark is
        # taken; a second one is a character where JSON allows none.
        mark = b"\xef\xbb\xbf"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            for name in self.NAMES:
                plain = (SKILLS / name / "examples/input.json").read_bytes()
                self.assertFalse(plain.startswith(mark), name)
                wanted = read_utf8(SKILLS / name / "examples/output.json")
                file.write_bytes(mark + plain)
                self.assertEqual(file.read_bytes()[:4], mark + b"{")
                with self.subTest(skill=name, marks=1):
                    result = command(name, str(file))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, wanted)
                file.write_bytes(mark + mark + plain)
                with self.subTest(skill=name, marks=2):
                    result = command(name, str(file))
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")
                    self.assertTrue(result.stderr.startswith("Input error: "))
                    self.assertNotIn("Traceback", result.stderr)

    def test_value_nested_deeper_than_python_reads(self):
        # docs/skill-contract.md, "Cost": whichever key holds it, a value that
        # is nested deeper than Python reads is malformed input. Each place of
        # each worked example takes an array in an array and an object in an
        # object, 100000 deep. Python prints, compares and copies a value by
        # recursion and stops with RecursionError at about 1000 levels, so a
        # helper may do none of these before it has checked the type. Where
        # the helper returns a result, the result has to print as well: it
        # then holds no value of the caller that is nested as deep.
        def nested(inner, wrap):
            for _ in range(100000):
                inner = wrap(inner)
            return inner

        deep = {
            "arrays": nested([], lambda inner: [inner]),
            "objects": nested({}, lambda inner: {"a": inner}),
        }
        with self.assertRaises(RecursionError):
            repr(deep["arrays"])
        for name in self.NAMES:
            analyze = load(name)
            data = example_input(name)
            if name == "model-input-contract-check":
                # The example brings its own registry. Each cell of it gets
                # one more key, as a caller may add a remark to a licence, so
                # that such a key is a place as well.
                for model in data["registry"]["models"]:
                    for group in ("licenses", "contract"):
                        for cell in model[group].values():
                            cell["remark"] = "added by the test"
            text = json.dumps(data)
            tried = 0
            for path in places(data):
                for kind, value in deep.items():
                    changed = json.loads(text)
                    parent = changed
                    for key in path[:-1]:
                        parent = parent[key]
                    if path:
                        parent[path[-1]] = value
                    else:
                        changed = value
                    tried += 1
                    with self.subTest(skill=name, place=path, of=kind):
                        try:
                            result = analyze(changed)
                        except (ValueError, KeyError):
                            continue
                        json.dumps(result, indent=2, allow_nan=False)
            # The loop must not pass because it ran over nothing.
            self.assertGreaterEqual(tried, 10, name)

    def test_command_without_a_readable_input(self):
        # The branches of the command block that analyze() is not part of: the
        # number of arguments, a file that cannot be read, a file that is not
        # JSON and JSON that Python does not read. None may print a result or
        # end in a traceback. By construction: Python reads nested arrays to
        # a depth of about 1000 on version 3.11 and about 10000 on 3.13, and
        # raises RecursionError beyond it; 100000 is beyond both.
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            not_text = Path(folder) / "not-text.json"
            not_text.write_bytes(b"\xff\xfe\xff")
            missing = str(Path(folder) / "missing.json")
            deep = Path(folder) / "deep.json"
            deep.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
            with self.assertRaises(RecursionError):
                json.loads(read_utf8(deep))
            # A whole number of more than 4300 digits is not read either.
            long = Path(folder) / "long.json"
            long.write_text("1" * 5000, encoding="utf-8")
            cases = [
                ("no argument", [], "Usage: "),
                ("two arguments", [str(broken), str(broken)], "Usage: "),
                ("a missing file", [missing], "Input error: "),
                ("a file that is not JSON", [str(broken)], "Input error: "),
                ("a file that is not UTF-8", [str(not_text)], "Input error: "),
                ("JSON nested too deeply", [str(deep)], "Input error: "),
                ("a whole number too long", [str(long)], "Input error: "),
            ]
            for name in self.NAMES:
                for label, arguments, start in cases:
                    with self.subTest(skill=name, case=label):
                        result = command(name, *arguments)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, "")
                        self.assertTrue(result.stderr.startswith(start), result.stderr)
                        self.assertNotIn("Traceback", result.stderr)


class NameTests(unittest.TestCase):
    """docs/skill-contract.md, "Text": one form of a name, in every helper."""

    # What makes a text no name: a space or a joiner at an end, a line end,
    # a format character, and four that str.isprintable() lets by (the
    # grapheme joiner, a variation selector, a Hangul filler, the blank
    # Braille pattern).
    DECORATED = (
        lambda text: text + " ",
        lambda text: " " + text,
        lambda text: text + "\n",
        lambda text: text + "\u00a0",
        lambda text: text + "\u200b",
        lambda text: "\ufeff" + text + "\ufeff",
        lambda text: text[:1] + "\u00ad" + text[1:],
        lambda text: text + "\u034f",
        lambda text: text + "\ufe0f",
        lambda text: text[:1] + "\u3164" + text[1:],
        lambda text: "\u2800" + text,
        lambda text: text + "\u200d",
        lambda text: "\u200c" + text,
    )
    # What makes a name another name with the same look: a joiner or a space
    # inside it. The last two need a space in the text: two spaces together
    # and another kind of space.
    ALIKE = (
        lambda text: text[:1] + "\u200c" + text[1:] if len(text) > 1 else text,
        lambda text: text[:-1] + "\u200d" + text[-1:] if len(text) > 1 else text,
        lambda text: text.replace(" ", "  ", 1),
        lambda text: text.replace(" ", "\u2003", 1),
        lambda text: text.replace(" ", "\u00a0\u3000", 1),
    )

    def test_form_is_the_stated_rule_in_every_helper(self):
        # Each helper has its own copy of form(). On generated texts, in the
        # spelling drawn and in NFC and NFD, each copy gives what is_name()
        # above says, which is written from the Unicode category of each
        # character and not with str.isprintable(): the NFC form of a text
        # that is a name in NFC, and ValueError for any other. The form of a
        # form is that form.
        nfc = functools.partial(unicodedata.normalize, "NFC")
        texts = generated_texts(1500) + ["", " ", "a" * 1000, "a" * 1001]
        texts += ["e\u0301" * 1000, "\u0958" * 500]  # NFC: 1000 and 1500 long.
        texts += REAL_NAMES.values()
        texts += ["a" + "\u200c" * 998 + "b", "a" + " " * 999 + "b"]  # 1000, 1001.
        nfd = functools.partial(unicodedata.normalize, "NFD")
        spellings = {s for t in texts for s in (t, nfc(t), nfd(t))}
        refused = "refused"
        expected = {s: nfc(s) if is_name(nfc(s)) else refused for s in spellings}
        # Both kinds are in the sample.
        self.assertGreater(sum(v != refused for v in expected.values()), 400)
        self.assertGreater(sum(v == refused for v in expected.values()), 400)
        for name in NAMED:
            form = module(name)["form"]
            # The converter reads cells of a table: a cell is taken without
            # the white space at its ends, and a blank cell is None.
            cells = name == "annotation-format-conversion"
            for text in spellings:
                wanted = expected[text]
                if cells:
                    cell = nfc(text.strip())
                    wanted = (cell if is_name(cell) else refused) if cell else None
                try:
                    found = form(text, "a name")
                except ValueError:
                    found = refused
                with self.subTest(skill=name, text=text):
                    self.assertEqual(found, wanted)
                    if found not in (refused, None):
                        self.assertEqual(form(found, "a name"), found)
            for value in (None, 1, 1.5, True, ["a"], {"a": 1}, b"a"):
                if cells:
                    break  # A cell is always text: the table is split into them.
                with self.subTest(skill=name, value=value):
                    with self.assertRaises(ValueError):
                        form(value, "a name")

    def test_names_as_they_are_really_written(self):
        # The names of the review that found them refused: each is a name in
        # every helper and is written back as it is. By hand: each is in NFC
        # already, so the form is the text itself, with its joiner, its
        # ideographic space or its two spaces.
        for name in NAMED:
            form = module(name)["form"]
            for label, text in REAL_NAMES.items():
                self.assertTrue(unicodedata.is_normalized("NFC", text), label)
                with self.subTest(skill=name, name=label):
                    self.assertEqual(form(text, "a name"), text)
        held = "".join(REAL_NAMES.values())
        for character in ("\u200c", "\u200d", "\u3000", "  "):
            self.assertIn(character, held)

    def test_the_spaces_and_the_joiners_of_every_helper(self):
        # docs/skill-contract.md, "Text": the spaces are the characters of
        # the General Category Zs and the joiners those of Join_Control. By
        # hand from PropList.txt and DerivedGeneralCategory.txt of Unicode
        # 14.0 and 15.1, which agree: 17 spaces and 2 joiners. The helpers
        # hold fixed lists, so the Python that runs them does not matter;
        # its own tables give the same 17 on 3.11 and on 3.13.
        spaces = {0x20, 0xA0, 0x1680, 0x202F, 0x205F, 0x3000}
        spaces |= {0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005}
        spaces |= {0x2006, 0x2007, 0x2008, 0x2009, 0x200A}
        self.assertEqual(len(spaces), 17)
        every = map(chr, range(sys.maxunicode + 1))
        zs = {ord(c) for c in every if unicodedata.category(c) == "Zs"}
        self.assertEqual(zs, spaces)
        for name in NAMED:
            names = module(name)
            with self.subTest(skill=name):
                self.assertEqual(names["SPACES"], spaces)
                self.assertEqual(set(names["JOINERS"]), {0x200C, 0x200D})
                # A table for str.translate that drops the two.
                self.assertEqual("a\u200cb\u200dc".translate(names["JOINERS"]), "abc")

    def test_no_helper_that_reads_names_is_left_out(self):
        # The loops over NAMED hold for a new helper only when it is listed.
        reads = [s["name"] for s in build_catalog(ROOT) if "form" in module(s["name"])]
        self.assertEqual(sorted(reads), list(NAMED))

    def test_the_error_names_the_character_and_its_place(self):
        # The same words in every helper: the place of the first character
        # that is no part of a name, counted from 1 in the NFC form, of how
        # many, and its code point; "at an end of it" for a space or a
        # joiner at an end. The expected text of each case is written by
        # hand; fault_text() above then gives it for generated texts.
        by_hand = {
            "record\u00ading.wav": "character 7 of 14, U+00AD, is no part of a name",
            "a\tb": "character 2 of 3, U+0009, is no part of a name",
            "ab\u200b": "character 3 of 3, U+200B, is no part of a name",
            "\ufeffab": "character 1 of 3, U+FEFF, is no part of a name",
            "bird \u2764\ufe0f": "character 7 of 7, U+FE0F, is no part of a name",
            "a\U000e0100": "character 2 of 2, U+E0100, is no part of a name",
            "ab\u200c": "character 3 of 3, U+200C, is no part of a name at an end of it",
            "\u200dab": "character 1 of 3, U+200D, is no part of a name at an end of it",
            "\u200c": "character 1 of 1, U+200C, is no part of a name at an end of it",
            # NFC makes one character of the first two, so the tab is the second.
            "e\u0301\tb": "character 2 of 3, U+0009, is no part of a name",
            # The first fault is named, not the last.
            "a\nb\tc\u200d": "character 2 of 6, U+000A, is no part of a name",
        }
        ends = {
            " ab": "character 1 of 3, U+0020, is no part of a name at an end of it",
            "ab\u3000": "character 3 of 3, U+3000, is no part of a name at an end of it",
            "\u00a0": "character 1 of 1, U+00A0, is no part of a name at an end of it",
        }
        nfc = functools.partial(unicodedata.normalize, "NFC")
        for text, wanted in {**by_hand, **ends}.items():
            self.assertEqual(fault_text("x", nfc(text)), f"x: {wanted}", text)
        generated = [nfc(t) for t in generated_texts(600, seed=9)]
        generated = [t for t in generated if first_fault(t)]
        self.assertGreater(len(generated), 150)
        for name in NAMED:
            form = module(name)["form"]
            cells = name == "annotation-format-conversion"
            cases = dict(by_hand) if cells else {**by_hand, **ends}
            cases.update({text: fault_text("", text)[2:] for text in generated})
            for text, wanted in cases.items():
                if cells and text.strip() != text:
                    continue  # A cell is read without the white space at its ends.
                with self.subTest(skill=name, text=text):
                    with self.assertRaises(ValueError) as caught:
                        form(text, "row 2: File")
                    self.assertEqual(str(caught.exception), f"row 2: File: {wanted}")
            # A text that is not 1 to 1000 characters long is refused whole.
            for text in ("", "a" * 1001, "\u00ad" * 1001):
                if cells and not text:
                    continue  # A blank cell is None, and no error.
                with self.subTest(skill=name, length=len(text)):
                    with self.assertRaises(ValueError) as caught:
                        form(text, "k")
                    limit = "at most 1000" if cells else "text of 1 to 1000"
                    self.assertEqual(str(caught.exception), f"k must be {limit} characters")

    def test_two_names_with_one_look_are_refused_together(self):
        # docs/skill-contract.md, "Text": apart() of a helper refuses names
        # of one kind of which two differ and have one look, and takes every
        # other set. look_of() above is the second writing of the look. By
        # hand: 'ab' and 'a' + U+200C + 'b', 'a b' and 'a  b', 'a b' and 'a' +
        # U+3000 + 'b' have one look each; 'ab' and 'a b' do not, and 'a b'
        # twice is one name.
        zwnj, wide = "\u200c", "\u3000"
        same_look = [("ab", f"a{zwnj}b"), ("a b", "a  b"), ("a b", f"a{wide}b")]
        same_look += [(f"a{zwnj}b", "a\u200db"), ("\u00e9b", f"e{zwnj}\u0301b")]
        told_apart = [("ab", "a b"), ("a b", "a b"), ("ab", "Ab"), ("a", "b")]
        for a, b in same_look:
            self.assertEqual(look_of(a), look_of(b))
            self.assertNotEqual(a, b)
        for a, b in told_apart:
            self.assertTrue(a == b or look_of(a) != look_of(b))
        nfc = functools.partial(unicodedata.normalize, "NFC")
        names = [t for t in map(nfc, generated_texts(900, seed=12)) if is_name(t)]
        rng = random.Random(12)
        pairs = same_look + told_apart
        for name in names[:300]:
            other = rng.choice(self.ALIKE)(name)
            pairs.append((name, other if is_name(other) else rng.choice(names)))
        alike = [look_of(a) == look_of(b) and a != b for a, b in pairs]
        self.assertGreater(sum(alike), 100)
        self.assertGreater(len(alike) - sum(alike), 50)
        have = [name for name in NAMED if "apart" in module(name)]
        # By hand: the thirteen helpers that count or compare names of one kind.
        self.assertEqual(len(have), 13)
        for name in have:
            apart = module(name)["apart"]
            for (a, b), refused in zip(pairs, alike):
                with self.subTest(skill=name, a=a, b=b):
                    if not refused:
                        self.assertIsNone(apart([a, b, "zz"], "label"))
                        continue
                    first, second = sorted((a, b))
                    wanted = f"label {first!r} and {second!r} differ only in spaces"
                    for order in ([a, b, "zz"], ["zz", b, a]):
                        with self.assertRaises(ValueError) as caught:
                            apart(order, "label")
                        self.assertEqual(str(caught.exception), f"{wanted} or joiners")
        # The escapes that the message shows, by hand.
        with self.assertRaises(ValueError) as caught:
            module(have[0])["apart"](["a\u200cb", "ab"], "recording")
        wanted = "recording 'ab' and 'a\\u200cb' differ only in spaces or joiners"
        self.assertEqual(str(caught.exception), wanted)

    def test_a_character_that_is_not_drawn_is_no_part_of_a_name(self):
        # Every code point of NOT_DRAWN and the two beside each range, after
        # a letter: form() refuses the first and takes the second, in every
        # helper. A helper holds the set as UNSEEN; it is the set of the
        # ranges above, each of which Python calls printable.
        drawn = lambda cp: not any(lo <= cp <= hi for lo, hi in NOT_DRAWN)
        inside = {cp for lo, hi in NOT_DRAWN for cp in range(lo, hi + 1)}
        beside = {cp for lo, hi in NOT_DRAWN for cp in (lo - 1, hi + 1) if drawn(cp)}
        self.assertEqual(len(inside), 268)  # 1+2+2+3+1+1+1+16+1+240, by hand.
        self.assertTrue(all(chr(cp).isprintable() for cp in inside))
        for name in NAMED:
            names = module(name)
            self.assertEqual(names["UNSEEN"], set(map(chr, inside)), name)
            for cp in sorted(inside | beside):
                text = "a" + chr(cp)
                wanted = cp in beside and is_name(unicodedata.normalize("NFC", text))
                try:
                    found = names["form"](text, "a name") is not None
                except ValueError:
                    found = False
                with self.subTest(skill=name, code_point=hex(cp)):
                    self.assertEqual(found, wanted)
        # By hand: U+034E and U+0350 are combining marks that are drawn, and
        # U+2801 is the Braille pattern of one dot.
        self.assertLessEqual({0x034E, 0x0350, 0x2801}, beside)

    def test_text_that_differs_only_in_what_does_not_show(self):
        # Every text of every worked example, with something that is no part
        # of a name put at its ends or between its characters. A helper may
        # refuse the input, give the result it gives for the text as it was,
        # or say that it could not decide. It never reads the text as another
        # name and goes on to a pass or a finding of its own.
        tried = 0
        for name in self.names():
            analyze = module(name)["analyze"]
            data = example_input(name)
            plain = outcome_of(analyze, data)
            for path in places(data):
                value = functools.reduce(lambda node, key: node[key], path, data)
                if not isinstance(value, str) or free_text(name, path):
                    continue
                for number, decorate in enumerate(self.DECORATED):
                    changed = decorate(value)
                    if changed == value:
                        continue
                    tried += 1
                    found = outcome_of(analyze, put(data, path, changed))
                    undecided = found.startswith('{"outcome": "undetermined"')
                    ok = found in ("ValueError", "KeyError", plain) or undecided
                    with self.subTest(skill=name, place=path, decoration=number):
                        self.assertTrue(ok, found[:300])
        self.assertGreater(tried, 500)

    def test_text_that_differs_only_in_a_joiner_or_a_space_inside_it(self):
        # Every text of every worked example, at one place, with a joiner or
        # a space put inside it: another name with the same look. Where the
        # example holds the text as it was among the names of the same kind,
        # the helper refuses the two together. Where the name stands alone or
        # is matched by its look, the outcome is the one of the example, or
        # the helper could not decide: such a name never turns a finding into
        # a pass.
        tried, together = 0, 0
        for name in self.names():
            analyze = module(name)["analyze"]
            data = example_input(name)
            plain = json.loads(outcome_of(analyze, data))["outcome"]
            for path in places(data):
                value = functools.reduce(lambda node, key: node[key], path, data)
                if not isinstance(value, str) or free_text(name, path):
                    continue
                for number, decorate in enumerate(self.ALIKE):
                    changed = decorate(value)
                    if changed == value:
                        continue
                    tried += 1
                    try:
                        found = analyze(put(data, path, changed))["outcome"]
                    except (ValueError, KeyError) as error:
                        together += "differ only in spaces or joiners" in str(error)
                        continue
                    with self.subTest(skill=name, place=path, decoration=number):
                        self.assertIn(found, (plain, "undetermined"))
        self.assertGreater(tried, 300)
        # By construction the examples repeat their recordings and labels.
        self.assertGreater(together, 50)

    def test_two_unicode_spellings_of_one_text_give_one_result(self):
        # Every text of every worked example is replaced by a generated one,
        # once in NFC and once in NFD. Unicode defines the two as the same
        # text, so the whole output is the same, or both are malformed.
        nfc, nfd = (
            functools.partial(unicodedata.normalize, kind) for kind in ("NFC", "NFD")
        )
        texts = [t for t in generated_texts(400) if nfc(t) != nfd(t)][:8]
        self.assertEqual(len(texts), 8)
        self.assertTrue(any(is_name(nfc(t)) for t in texts))
        accepted = 0
        for name in self.names():
            analyze = module(name)["analyze"]
            data = example_input(name)
            for path in places(data):
                value = functools.reduce(lambda node, key: node[key], path, data)
                if not isinstance(value, str) or free_text(name, path):
                    continue
                for text in texts:
                    one = outcome_of(analyze, put(data, path, nfc(text)))
                    two = outcome_of(analyze, put(data, path, nfd(text)))
                    accepted += one not in ("ValueError", "KeyError")
                    with self.subTest(skill=name, place=path, text=text):
                        self.assertEqual(one, two)
        # Not only inputs that both spellings make malformed.
        self.assertGreater(accepted, 50)

    def test_keys_that_are_names(self):
        # The objects whose keys are names: the sensors and their arrivals,
        # and the raters. A key in another Unicode spelling is the same key,
        # so the output is the same; a key that differs in what does not
        # show is malformed; and two keys of one object with one form are
        # malformed, although a dict holds them as two.
        cases = {
            "tdoa-localization": ("sensors", "arrivals_s"),
            "inter-annotator-agreement": ("labels",),
        }
        for name, objects in cases.items():
            analyze = module(name)["analyze"]
            data = example_input(name)
            first = next(iter(data[objects[0]]))

            def renamed(key, also=None, data=data, objects=objects, first=first):
                changed = json.loads(json.dumps(data))
                for holder in objects:
                    held = changed[holder]
                    value = held[first]
                    pairs = [(key if k == first else k, v) for k, v in held.items()]
                    changed[holder] = dict(pairs + ([(also, value)] if also else []))
                return changed

            one = outcome_of(analyze, renamed("r\u00e9ef"))
            self.assertNotIn(one, ("ValueError", "KeyError"), name)
            with self.subTest(skill=name, case="NFD"):
                self.assertEqual(outcome_of(analyze, renamed("re\u0301ef")), one)
            with self.subTest(skill=name, case="both spellings"):
                both = renamed("r\u00e9ef", also="re\u0301ef")
                self.assertEqual(len(both[objects[0]]), len(data[objects[0]]) + 1)
                self.assertEqual(outcome_of(analyze, both), "ValueError")
            for number, decorate in enumerate(self.DECORATED):
                with self.subTest(skill=name, decoration=number):
                    found = outcome_of(analyze, renamed(decorate(first)))
                    self.assertEqual(found, "ValueError")
            # A key with a joiner or two spaces inside it is a name. It is the
            # only change, so the outcome is that of the example. Beside the
            # key as it was, the two have one look: malformed.
            usual = json.loads(outcome_of(analyze, data))["outcome"]
            for key in (first[:1] + "\u200c" + first[1:], first + "  x", "\u3000".join(first)):
                alike = key.replace("\u200c", "\u200d").replace("  ", "\u00a0")
                alike = alike.replace("\u3000", " \u3000")
                self.assertNotEqual(alike, key)
                with self.subTest(skill=name, key=key):
                    self.assertEqual(analyze(renamed(key))["outcome"], usual)
                    with self.assertRaisesRegex(ValueError, "differ only in spaces or"):
                        analyze(renamed(key, also=alike))

    def names(self):
        """Return the skills on template 2, with a check that no fewer than twelve are there."""
        found = sorted(
            skill["name"]
            for skill in build_catalog(ROOT)
            if skill["template"] == "2"
        )
        self.assertGreaterEqual(len(found), 12)
        self.assertLessEqual(set(NAMED), set(found))
        return found


class ChainTests(unittest.TestCase):
    """What one helper writes, the next one reads as the same names."""

    def test_events_of_the_converter_are_the_events_of_the_detector(self):
        # A csv result and a Raven table whose file and label cells are drawn
        # from spellings of a few names: with white space at the ends of the
        # cell and in NFC or NFD. The converter counts its recordings; its
        # events go to the detector as the reference and, with a score, as
        # the detections. By construction every detection is its own
        # reference event and no two events of a recording overlap, so
        # precision and recall are 1, and the detector has to find the same
        # recordings and labels: by hand, the set of the NFC spellings.
        convert = module("annotation-format-conversion")["analyze"]
        evaluate = module("detector-performance-evaluation")["analyze"]
        names = ["a.wav", "r\u00e9ef 1.wav", "\u212b.wav", "B.WAV", "b.wav"]
        labels = ["Parus major", "\u00e9", "x"]
        nfc, nfd = (
            functools.partial(unicodedata.normalize, kind) for kind in ("NFC", "NFD")
        )
        rng = random.Random(5)

        def spelled(text):
            text = rng.choice((nfc, nfd, str))(text)
            ends = rng.choice(("", " ", "\u00a0")), rng.choice(("", " ", "\u2003"))
            return ends[0] + text + ends[1]

        for kind in ("birdnet", "raven"):
            rows, used, classes = [], set(), set()
            for n in range(60):
                file, label = rng.choice(names), rng.choice(labels)
                used.add(nfc(file))
                classes.add(nfc(label))
                start = 10 * n  # Events of 5 s, 10 s apart: none overlap.
                if kind == "birdnet":
                    cells = (start, start + 5, spelled(label), "c", 0.9, spelled(file))
                    rows.append(",".join(map(str, cells)))
                else:
                    cells = (n + 1, 1, start, start + 5, start, spelled(file))
                    rows.append("\t".join(map(str, (*cells, spelled(label)))))
            if kind == "birdnet":
                head = "Start (s),End (s),Scientific name,Common name,Confidence,File"
            else:
                head = "Selection\tChannel\tBegin Time (s)\tEnd Time (s)"
                head += "\tFile Offset (s)\tBegin File\tSpecies"
            data = {
                "format": kind,
                "table": "\n".join([head, *rows]) + "\n",
                "source_files": len(used),
                "recording": {"duration_s": 1000},
            }
            if kind == "raven":
                data["label_column"] = "Species"
            converted = convert(data)
            with self.subTest(table=kind):
                self.assertEqual(converted["outcome"], "pass", converted["reasons"])
                events = converted["events"]
                self.assertEqual(len(events), 60)
                self.assertEqual({e["recording"] for e in events}, used)
                self.assertEqual({e["label"] for e in events}, classes)
                result = evaluate(
                    {
                        "reference": events,
                        "detections": [dict(e, score=0.9) for e in events],
                        "match": {"method": "iou", "threshold": 0.5},
                        "score_threshold": 0.5,
                        "confidence_level": 0.95,
                        "minimum_precision": 1,
                        "minimum_recall": 1,
                    }
                )
                self.assertEqual(result["outcome"], "pass", result["reasons"])
                self.assertEqual(set(result["recordings"]), used)
                self.assertEqual(set(result["labels"]), classes)
                self.assertEqual(result["pooled"]["precision"], 1)
                self.assertEqual(result["pooled"]["recall"], 1)
                # One more recording than source_files is a finding of the
                # converter, so its count is the count of these names.
                less = convert(dict(data, source_files=len(used) - 1))
                self.assertEqual(less["outcome"], "finding")

    def test_names_as_they_are_really_written_go_through_the_chain(self):
        # Each name of REAL_NAMES is the file of a BirdNET csv result and of a
        # Raven table, where it is also the folder of the path, and the label
        # of both. The converter writes it to its events as it is, and the
        # detector reads the events as the reference and, with a score, as
        # the detections: one recording and one label under that name, and by
        # construction every detection is its own reference event. Beside the
        # same name written with one plain space, or without its joiner, the
        # two have one look, and both helpers refuse the input.
        convert = module("annotation-format-conversion")["analyze"]
        evaluate = module("detector-performance-evaluation")["analyze"]
        rest = {
            "match": {"method": "iou", "threshold": 0.5},
            "score_threshold": 0.5,
            "confidence_level": 0.95,
            "minimum_precision": 1,
            "minimum_recall": 1,
        }
        csv_head = "Start (s),End (s),Scientific name,Common name,Confidence,File\n"
        tsv_head = "Selection\tBegin Time (s)\tEnd Time (s)\tBegin File\tBegin Path"
        tsv_head += "\tFile Offset (s)\tSpecies\n"
        for label, name in REAL_NAMES.items():
            alike = name.replace("\u200c", "").replace("\u200d", "")
            alike = alike.replace("\u3000", " ").replace("  ", " ")
            self.assertNotEqual(alike, name)
            self.assertEqual(look_of(alike), look_of(name))
            tables = {
                "birdnet": csv_head + f"0.0,3.0,{name},x,0.9,{name}\n"
                f"3.0,6.0,{name},x,0.8,{name}\n",
                "raven": tsv_head + f"1\t1.0\t2.0\t{name}\t{name}/{name}\t1.0\t{name}\n"
                f"2\t4.0\t5.0\t{name}\t{name}/{name}\t4.0\t{name}\n",
            }
            for kind, table in tables.items():
                data = {"format": kind, "table": table, "source_files": 1}
                data["recording"] = {"duration_s": 10}
                if kind == "raven":
                    data["label_column"] = "Species"
                with self.subTest(name=label, table=kind):
                    converted = convert(data)
                    self.assertEqual(converted["outcome"], "pass", converted["reasons"])
                    events = converted["events"]
                    self.assertEqual([e["recording"] for e in events], [name, name])
                    self.assertEqual([e["label"] for e in events], [name, name])
                    scored = [dict(e, score=0.9) for e in events]
                    result = evaluate({"reference": events, "detections": scored, **rest})
                    self.assertEqual(result["outcome"], "pass", result["reasons"])
                    self.assertEqual(list(result["recordings"]), [name])
                    self.assertEqual(list(result["labels"]), [name])
                    self.assertEqual(result["pooled"]["true_positives"], 2)
                    # The last cell of the table under the other spelling,
                    # the file of the csv result and the label of the Raven
                    # table: two names with one look. The converter names
                    # the file column that holds the two recordings.
                    at = table.rindex(name)
                    other = table[:at] + alike + table[at + len(name) :]
                    kind_of = "File" if kind == "birdnet" else "label"
                    with self.assertRaisesRegex(ValueError, f"^{kind_of} .* differ only"):
                        convert(dict(data, table=other, source_files=2))
                    for key in ("recording", "label"):
                        other = [dict(scored[0], **{key: alike}), scored[1]]
                        with self.assertRaisesRegex(ValueError, f"^{key} .* differ only"):
                            evaluate({"reference": events, "detections": other, **rest})
        # The model that one helper echoes is the model of the next two, and
        # a rater and a sensor are names by the same rule: with the Persian
        # word as the name, each helper gives the outcome of its example.
        word = REAL_NAMES["a Persian word with U+200C"]
        check = module("model-input-contract-check")["analyze"]
        data = example_input("model-input-contract-check")
        usual = check(data)["outcome"]
        data["registry"]["models"][0]["name"] = data["model"]["name"] = word
        checked = check(data)
        self.assertEqual(checked["outcome"], usual)
        self.assertEqual(checked["model"]["name"], word)
        for name in ("score-threshold-calibration", "pretraining-contamination-audit"):
            given = example_input(name)
            wanted = module(name)["analyze"](given)["outcome"]
            given["model"] = dict(given["model"], **checked["model"])
            found = module(name)["analyze"](given)
            with self.subTest(next=name):
                self.assertEqual(found["outcome"], wanted)
                self.assertEqual(found["model"]["name"], word)

    def test_a_name_is_a_name_for_every_helper(self):
        # A name that one helper accepts and writes is accepted by every
        # other one and written the same: the model that
        # model-input-contract-check echoes is the model of
        # score-threshold-calibration and of pretraining-contamination-audit.
        forms = {name: module(name)["form"] for name in NAMED[1:]}
        for text in generated_texts(600):
            found = set()
            for name, form in forms.items():
                try:
                    found.add(form(text, "a name"))
                except ValueError:
                    found.add(None)
            with self.subTest(text=text):
                self.assertEqual(len(found), 1, found)
        check = module("model-input-contract-check")["analyze"]
        data = example_input("model-input-contract-check")
        entry = data["registry"]["models"][0]
        entry["name"], entry["version"] = "Re\u0301ef Net", "v\u00e9 1"
        data["model"] = {"name": "R\u00e9ef Net", "version": "ve\u0301 1"}
        model = check(data)["model"]
        # By hand: the NFC spelling of each, which is what was not written.
        self.assertEqual(model, {"name": "R\u00e9ef Net", "version": "v\u00e9 1"})
        for name in ("score-threshold-calibration", "pretraining-contamination-audit"):
            given = example_input(name)
            given["model"] = dict(given["model"], **model)
            echoed = module(name)["analyze"](given)["model"]
            with self.subTest(next=name):
                self.assertEqual({k: echoed[k] for k in model}, model)


class EventFormatTests(unittest.TestCase):
    """The shared event format in docs/skill-contract.md agrees with this module."""

    def test_event_keys(self):
        text = read_utf8(ROOT / "docs/skill-contract.md")
        section = text.split("\n## Shared event format\n")[1].split("\n## ")[0]
        rows = re.findall(r"^\| `(\w+)` \| (\w+) \| ", section, re.MULTILINE)
        self.assertEqual([key for key, _ in rows], list(EVENT_KEYS))
        self.assertEqual({needed for _, needed in rows}, {"yes", "no"})
        required = [key for key, needed in rows if needed == "yes"]
        self.assertEqual(required, list(REQUIRED_EVENT_KEYS))
