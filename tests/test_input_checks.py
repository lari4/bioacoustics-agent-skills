"""Scaffold and cross-skill tests for the skills in the data-readiness category.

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
    "creative-commons-license-propagation",
    "detector-performance-evaluation",
    "inter-annotator-agreement",
    "model-input-contract-check",
    "pretraining-contamination-audit",
    "score-threshold-calibration",
    "tdoa-localization",
)


def free_text(name, path):
    """Say whether a place of a worked example holds text that is only echoed."""
    if name == "score-threshold-calibration":
        return path[:2] == ("model", "settings")
    return name == "model-input-contract-check" and path[-1:] == ("note",)


def generated_texts(count, seed=20261226):
    """Return texts that mix what the Text rule is about.

    Letters, a space, combining marks (U+0345 folds to a letter), letters
    whose NFC form is another code point (the angstrom sign) or whose case
    folding is longer (sharp s, dotted capital I), Hangul jamo that NFC joins,
    a letter above U+FFFF, and characters that do not show: a tab, a line
    feed, a no-break space, a zero-width space, a soft hyphen, a byte-order
    mark, and five that str.isprintable() lets by: the grapheme joiner, a
    variation selector of each block, a Hangul filler and the blank Braille
    pattern.
    """
    shown = "abcXY e\u0301\u0323\u0345\u00e9\u212b\u00df\u0130\u1100\u1161"
    shown += "\U0001f600 \"\\"
    hidden = "\t\n\u00a0\u200b\u00ad\ufeff\u034f\ufe0f\U000e0100\u3164\u2800"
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


def is_name(text):
    """The rule of docs/skill-contract.md, "Text", written a second time.

    Character by character, from the Unicode category of each: a letter, a
    mark, a number, a punctuation mark or a symbol shows (L, M, N, P, S)
    unless it is one of NOT_DRAWN, and of the separators only the space
    (U+0020) does. No space stands at an end or beside another one.
    """
    if not 0 < len(text) <= 1000:
        return False
    for at, c in enumerate(text):
        if c == " ":
            if at in (0, len(text) - 1) or text[at - 1] == " ":
                return False
        elif unicodedata.category(c)[0] not in "LMNPS":
            return False
        elif any(first <= ord(c) <= last for first, last in NOT_DRAWN):
            return False
    return True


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
    """What holds for the helper of every skill in the data-readiness category."""

    @classmethod
    def setUpClass(cls):
        # Not in the class body: a catalog that cannot be built would then stop
        # the import of this module and of every module that imports it.
        cls.NAMES = sorted(
            skill["name"]
            for skill in build_catalog(ROOT)
            if skill["category"] == "data-readiness"
        )

    def test_there_are_input_checks(self):
        # The loops below must not pass because they ran over nothing.
        self.assertGreaterEqual(len(self.NAMES), 10)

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

        def places(node, path=()):
            yield path
            if isinstance(node, (dict, list)):
                pairs = node.items() if isinstance(node, dict) else enumerate(node)
                for key, value in pairs:
                    yield from places(value, (*path, key))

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

    # What can stand at or in a text without showing: white space, a format
    # character, and four that str.isprintable() lets by (the grapheme
    # joiner, a variation selector, a Hangul filler, the blank Braille
    # pattern). The last two need a space in the text: two spaces together
    # and another kind of space.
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
        lambda text: text.replace(" ", "  ", 1),
        lambda text: text.replace(" ", "\u2003", 1),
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
        # Every text of every worked example, with something that does not
        # show put at its ends or between its characters. A helper may refuse
        # the input, give the result it gives for the text as it was, or say
        # that it could not decide. It never reads the text as another name
        # and goes on to a pass or a finding of its own.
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
            for number, decorate in enumerate(self.DECORATED[:11]):
                with self.subTest(skill=name, decoration=number):
                    found = outcome_of(analyze, renamed(decorate(first)))
                    self.assertEqual(found, "ValueError")

    def names(self):
        """Return the data-readiness skills, with a check that all ten are there."""
        found = sorted(
            skill["name"]
            for skill in build_catalog(ROOT)
            if skill["category"] == "data-readiness"
        )
        self.assertGreaterEqual(len(found), 10)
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
