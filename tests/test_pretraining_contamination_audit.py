"""Tests for the pretraining-contamination-audit skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import json
import math
import random
import re
import tempfile
import unicodedata
from collections import Counter
from datetime import date, timedelta
from functools import partial
from itertools import permutations, product
from pathlib import Path

from test_input_checks import (
    REAL_NAMES,
    InputCheckTests,
    command,
    example_input,
    example_output,
    fault_text,
    generated_texts,
    is_name,
    load,
    look_of,
    module,
    run,
    write_input,
)

NFC = partial(unicodedata.normalize, "NFC")
NFD = partial(unicodedata.normalize, "NFD")
# What the tests of the archive key draw names from. The marks have several
# combining classes, among them U+0345, the one mark that case folding turns
# into a letter. The letters hold those whose folding is longer than the
# letter (U+00DF, U+0130, U+01F0, U+0149, U+FB01), Greek letters with an iota
# subscript, letters with a second code point (the Kelvin, ohm and angstrom
# signs), Hangul as a syllable and as its three jamo, and digits.
MARKS = "\u0301\u0302\u0303\u0308\u030a\u0323\u0327\u0328\u0338\u0342\u0345"
MARKS += "\u031b\u05b0\u064b\u093c\u3099"
LETTERS = "aeoAEOsSkKiI\u0131\u0130\u00df\u1e9e\u01f0\u0149\ufb01\u017f"
LETTERS += "\u03b1\u0391\u03c9\u03b9\u1fb3\u1fb4\u1f80\u1fbc\u1fc7\u2126\u212a\u212b"
LETTERS += "\u00e3\u00c5\uac01\u1100\u1161\u11a8\u00e9\u0439\u0419\u05d0\u0928"
LETTERS += "\uff21\uff415\u0665\u00b2\u00bd"
# What a name is compared without: the space, punctuation and symbols.
SEPARATORS = " -_.,;:!?()/'\"&+=<>`^~\u2013\u2014\u00b7\u0387\u037e\u00a8\u00b4"
# What a name is compared without as well: every other kind of white space,
# and format characters such as the zero-width space and the byte-order mark.
# Of these a name may hold a space of the category Zs and the joiners U+200C
# and U+200D, between two other characters; the key is given any text.
SPACES = "".join(chr(code) for code in range(0x3001) if chr(code).isspace())
HIDDEN = SPACES.replace(" ", "") + "\u200b\u200c\u200d\u2060\ufeff\u00ad\u200e\u061c"


def generated_names(seed, count):
    """Return invented archive names of letters, marks and separators."""
    rng = random.Random(seed)
    names = []
    for _ in range(count):
        parts = ["a"]  # A name holds a letter or a digit.
        for _ in range(rng.randint(1, 6)):
            parts.append(rng.choice(LETTERS))
            parts.extend(rng.choices(MARKS, k=rng.choice([0, 0, 1, 1, 2, 3])))
            if rng.random() < 0.3:
                parts.append(rng.choice(SEPARATORS))
        names.append("".join(parts))
    return names


def with_separators(rng, name):
    """Return a name with separators put at up to four places, any place."""
    parts = list(name)
    for _ in range(rng.randint(1, 4)):
        parts.insert(rng.randint(0, len(parts)), rng.choice(SEPARATORS))
    return "".join(parts)


def as_name(text):
    """Return a text with single spaces between its words and none at its ends."""
    return " ".join(part for part in text.split(" ") if part)


def letters_marks_digits(name):
    """Return the decomposed name without its separators."""
    return "".join(c for c in NFD(name) if unicodedata.category(c)[0] in "LMN")


def expected_class(uploaded, cutoffs, complete):
    """Return the class of an evaluation item, worked out on dates.

    uploaded is a date or None. cutoffs holds the cutoff of every training
    source of the item's archive, each a date or None, and is empty when no
    source names the archive. This is written apart from the helper: it works
    on date objects and compares the upload with the latest cutoff only.
    """
    if not cutoffs:
        return "not-in-declared-sources" if complete is True else "unknown"
    dated = [cutoff for cutoff in cutoffs if cutoff is not None]
    if uploaded is not None and dated and uploaded <= max(dated):
        return "likely-seen"
    if uploaded is None or len(dated) < len(cutoffs):
        return "unknown"
    return "after-cutoff"


class PretrainingContaminationAuditTests(InputCheckTests):
    """Evaluation recordings against the training archives and cutoffs of a model."""

    NAME = "pretraining-contamination-audit"
    OUTPUT_KEYS = "outcome reasons model counts items".split()
    ITEM_KEYS = ["archive", "catalog_id", "uploaded", "class"]
    SEEN, UNKNOWN, AFTER, UNDECLARED = CLASSES = [
        "likely-seen",
        "unknown",
        "after-cutoff",
        "not-in-declared-sources",
    ]
    MODEL = {"name": "Invented Frog Net", "version": "1.2"}
    FROG, POND, MARSH = (
        "Invented Frog Archive",
        "Invented Pond Library",
        "Invented Marsh Collection",
    )
    CUTOFF = "2024-06-30"
    # An upload date before the cutoff, on it and after it.
    BEFORE, AFTER_DAY = "2023-11-05", "2024-09-12"
    # The four texts a reason can give, in the order the reasons are listed.
    WHY_SEEN = "uploaded on or before a cutoff of the archive"
    WHY_UNDECLARED = (
        "the archive is not in training_sources and sources_complete is not true"
    )
    WHY_UNDATED = "uploaded is null, so there is no date to compare"
    WHY_OPEN = "a cutoff of the archive is null and none is on or after the upload date"

    @staticmethod
    def item(archive, uploaded, catalog_id="IFA-1"):
        return {"archive": archive, "catalog_id": catalog_id, "uploaded": uploaded}

    @staticmethod
    def source(archive, cutoff):
        return {"archive": archive, "cutoff": cutoff}

    @staticmethod
    def reason(name, count, total, why, *archives):
        listed = ", ".join(f'"{archive}"' for archive in archives)
        return f"{name}, {count} of {total} items: {why}: {listed}"

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "model": dict(self.MODEL),
            "training_sources": [
                self.source(self.FROG, self.CUTOFF),
                self.source(self.POND, None),
            ],
            "sources_complete": True,
            "evaluation": [
                self.item("invented-frog-archive", self.BEFORE, "IFA-1041"),
                self.item(self.FROG, self.AFTER_DAY, "IFA-2210"),
                self.item(self.POND, "2022-03-01", "IPL-77"),
                self.item(self.MARSH, "2021-01-15", "IMC-5"),
            ],
        }
        data.update(changes)
        return data

    def audit(self, evaluation, sources=None, **changes):
        """Run the helper and check the form of the output.

        Without sources the model has one, the frog archive with CUTOFF. A
        keyword sets another key of the input, such as sources_complete.
        """
        if sources is None:
            sources = [self.source(self.FROG, self.CUTOFF)]
        data = {
            "model": dict(self.MODEL),
            "training_sources": sources,
            "evaluation": evaluation,
        }
        data.update(changes)
        output = module(self.NAME)["analyze"](data)
        self.assert_form(output)
        self.assertEqual(list(output["model"]), ["name", "version"])
        # Every item is returned, in the order given, with exactly one class.
        # Its names are in their form, NFC, and its date is as it was given.
        self.assertEqual(len(output["items"]), len(evaluation))
        for got, given in zip(output["items"], evaluation):
            self.assertEqual(list(got), self.ITEM_KEYS)
            want = {**given, "archive": NFC(given["archive"])}
            if isinstance(given["catalog_id"], str):
                want["catalog_id"] = NFC(given["catalog_id"])
            self.assertEqual({key: got[key] for key in self.ITEM_KEYS[:3]}, want)
            self.assertIn(got["class"], self.CLASSES)
        # The counts hold all four classes and add up to the items.
        self.assertEqual(list(output["counts"]), self.CLASSES)
        tally = Counter(got["class"] for got in output["items"])
        self.assertEqual(output["counts"], {name: tally[name] for name in self.CLASSES})
        # The outcome follows from the counts alone.
        seen, unknown = tally[self.SEEN], tally[self.UNKNOWN]
        want = "finding" if seen else "undetermined" if unknown else "pass"
        self.assertEqual(output["outcome"], want)
        self.assertEqual(output["outcome"] == "pass", not output["reasons"])
        # The reasons account for every likely-seen and every unknown item.
        named = Counter()
        for reason in output["reasons"]:
            name, count, total = re.fullmatch(
                r"([a-z-]+), (\d+) of (\d+) items: .+: \".+\"", reason
            ).groups()
            self.assertEqual(int(total), len(evaluation))
            self.assertGreater(int(count), 0)
            named[name] += int(count)
        want = {self.SEEN: seen, self.UNKNOWN: unknown}
        self.assertEqual(dict(named), {key: n for key, n in want.items() if n})
        # A finding is listed before every undetermined check.
        names = [reason.split(",")[0] for reason in output["reasons"]]
        self.assertEqual(names, sorted(names, key=self.CLASSES.index))
        return output

    def assert_refused(self, message, *arguments, **changes):
        """Check that the helper refuses an input with exactly this message."""
        with self.assertRaises(ValueError) as caught:
            self.audit(*arguments, **changes)
        self.assertEqual(str(caught.exception), message)

    def as_each_name(self, text):
        """Return a text as each name the helper reads: what the helper calls
        the place, and the arguments of audit() that put the text there."""
        item = self.item(self.FROG, self.BEFORE)
        source = self.source(self.FROG, self.CUTOFF)
        return [
            ("model.name", [[item]], {"model": {"name": text}}),
            ("model.version", [[item]], {"model": {"name": "Net", "version": text}}),
            ("evaluation 1: catalog_id", [[{**item, "catalog_id": text}]], {}),
            ("evaluation 1: archive", [[{**item, "archive": text}]], {}),
            (
                "training_sources 1: archive",
                [[item], [{**source, "archive": text}]],
                {},
            ),
        ]

    def classes(self, evaluation, sources=None, **changes):
        output = self.audit(evaluation, sources, **changes)
        return [got["class"] for got in output["items"]]

    def test_worked_example(self):
        # By hand, item by item. The model has two training sources: the frog
        # archive with the cutoff 2024-06-30 and the pond library without a
        # cutoff. The list of sources is declared complete.
        #     IFA-1041  "invented-frog-archive" is the frog archive written
        #               another way; 2023-11-05 is before 2024-06-30:
        #               likely-seen
        #     IFA-2210  frog archive; 2024-09-12 is after 2024-06-30:
        #               after-cutoff
        #     IPL-77    pond library, whose cutoff is null: unknown
        #     IMC-5     the marsh collection is no training source, and the
        #               list is complete: not-in-declared-sources
        # One item of each class. One likely-seen item makes the outcome a
        # finding, and the unknown item is named after it.
        data = example_input(self.NAME)
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        classes = [self.SEEN, self.AFTER, self.UNKNOWN, self.UNDECLARED]
        want = {
            "outcome": "finding",
            "reasons": [
                "likely-seen, 1 of 4 items: uploaded on or before a cutoff of the "
                'archive: "invented-frog-archive"',
                "unknown, 1 of 4 items: a cutoff of the archive is null and none "
                'is on or after the upload date: "Invented Pond Library"',
            ],
            "model": {"name": "Invented Frog Net", "version": "1.2"},
            "counts": {
                "likely-seen": 1,
                "unknown": 1,
                "after-cutoff": 1,
                "not-in-declared-sources": 1,
            },
            "items": [
                {**given, "class": name}
                for given, name in zip(self.case()["evaluation"], classes)
            ],
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        # The committed output was written from the same derivation.
        self.assertEqual(example_output(self.NAME), want)

    def test_each_class(self):
        # By hand, one item each, against the frog archive with CUTOFF.
        frog = [self.source(self.FROG, self.CUTOFF)]
        for want, item, sources, complete in [
            (self.SEEN, self.item(self.FROG, self.BEFORE), frog, True),
            (self.AFTER, self.item(self.FROG, self.AFTER_DAY), frog, True),
            (self.UNKNOWN, self.item(self.FROG, None), frog, True),
            (
                self.UNKNOWN,
                self.item(self.FROG, self.BEFORE),
                [self.source(self.FROG, None)],
                True,
            ),
            (self.UNKNOWN, self.item(self.MARSH, self.BEFORE), frog, False),
            (self.UNDECLARED, self.item(self.MARSH, self.BEFORE), frog, True),
        ]:
            with self.subTest(want=want, item=item, complete=complete):
                output = self.audit([item], sources, sources_complete=complete)
                self.assertEqual(output["items"], [{**item, "class": want}])
                self.assertEqual(
                    output["counts"],
                    {name: int(name == want) for name in self.CLASSES},
                )
                self.assertEqual(output["model"], self.MODEL)

    def test_upload_on_the_day_of_the_cutoff_is_likely_seen(self):
        # By hand: the cutoff is the last day that counts as collected.
        for uploaded, want in [
            ("2024-06-29", self.SEEN),
            ("2024-06-30", self.SEEN),
            ("2024-07-01", self.AFTER),
            # Dates are compared as dates, across a month and a year.
            ("2024-01-31", self.SEEN),
            ("2023-12-31", self.SEEN),
            ("2025-01-01", self.AFTER),
            ("2024-10-01", self.AFTER),
            ("1999-12-31", self.SEEN),
        ]:
            with self.subTest(uploaded=uploaded):
                got = self.classes([self.item(self.FROG, uploaded)])
                self.assertEqual(got, [want])
        # A leap day is a date, and the day after it is 1 March.
        leap = [self.source(self.FROG, "2024-02-29")]
        for uploaded, want in [
            ("2024-02-28", self.SEEN),
            ("2024-02-29", self.SEEN),
            ("2024-03-01", self.AFTER),
        ]:
            with self.subTest(uploaded=uploaded):
                got = self.classes([self.item(self.FROG, uploaded)], leap)
                self.assertEqual(got, [want])

    def test_archive_names_match_without_case_and_punctuation(self):
        for name in (
            "invented frog archive",
            "INVENTED FROG ARCHIVE",
            "Invented-Frog-Archive",
            "invented_frog_archive",
            "InventedFrogArchive",
            "Invented - Frog / Archive",
            "Invented Frog Archive.",
            "(Invented) Frog Archive!",
            # Two spaces together and a no-break space are spaces of a name.
            "Invented  Frog Archive",
            "Invented\u00a0Frog Archive",
        ):
            with self.subTest(name=name):
                item = self.item(name, self.BEFORE)
                output = self.audit([item], sources_complete=True)
                # The name is echoed with its case and its punctuation.
                self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
                # It matches the other way round too.
                sources = [self.source(name, self.CUTOFF)]
                got = self.classes([self.item(self.FROG, self.BEFORE)], sources)
                self.assertEqual(got, [self.SEEN])
        # Another name is another archive, however close.
        for name in (
            "Invented Frog Archive 2",
            "Invented Frog",
            "Frog Archive",
            "Invented Frog Archives",
            "invented-frog-archive.org",
            "Invented Toad Archive",
        ):
            with self.subTest(name=name):
                got = self.classes(
                    [self.item(name, self.BEFORE)], sources_complete=True
                )
                self.assertEqual(got, [self.UNDECLARED])
        # A name is not repaired: a space at an end, a tab, a line feed or a
        # zero-width space make the input malformed, in either list, and the
        # error names the first of them. With sources_complete set to true a
        # name that was taken for another archive would be
        # not-in-declared-sources, and the outcome a pass. By hand: the name
        # has 21 characters, "Invented" 8 and "Invented Frog" 13.
        part = "is no part of a name"
        end = f"U+0020, {part} at an end of it"
        for name, fault in [
            ("  Invented  Frog\tArchive ", f"character 1 of 25, {end}"),
            (" Invented Frog Archive", f"character 1 of 22, {end}"),
            ("Invented Frog Archive ", f"character 22 of 22, {end}"),
            ("Invented\tFrog Archive", f"character 9 of 21, U+0009, {part}"),
            ("Invented Frog\u200b Archive", f"character 14 of 22, U+200B, {part}"),
            ("Invented Frog Archive\n", f"character 22 of 22, U+000A, {part}"),
        ]:
            with self.subTest(name=name):
                self.assert_refused(
                    f"evaluation 1: archive: {fault}",
                    [self.item(name, self.BEFORE)],
                    sources_complete=True,
                )
                self.assert_refused(
                    f"training_sources 1: archive: {fault}",
                    [self.item(self.FROG, self.BEFORE)],
                    [self.source(name, self.CUTOFF)],
                    sources_complete=True,
                )

    def test_archive_names_match_in_either_unicode_form(self):
        # By the Unicode Character Database: the letter a with a tilde is the
        # code point U+00E3, or the letter a followed by the combining tilde
        # U+0303. The two are canonically equivalent, so both spellings name
        # one archive, in either list and in any letter case. With
        # sources_complete set to true a name that does not match would be
        # not-in-declared-sources, and the outcome a pass.
        # The output carries the name in NFC, with the one code point, and in
        # the case it was given: the capital of U+00E3 is U+00C3.
        composed, decomposed = "Arquivo S\u00e3o Paulo", "Arquivo Sa\u0303o Paulo"
        self.assertNotEqual(composed, decomposed)
        capitals = "ARQUIVO S\u00c3O PAULO"
        spellings = {
            composed: composed,
            decomposed: composed,
            "ARQUIVO SA\u0303O PAULO": capitals,
            capitals: capitals,
        }
        for declared in spellings:
            for used, written in spellings.items():
                with self.subTest(declared=declared, used=used):
                    item = self.item(used, self.BEFORE)
                    sources = [self.source(declared, self.CUTOFF)]
                    output = self.audit([item], sources, sources_complete=True)
                    want = [self.reason(self.SEEN, 1, 1, self.WHY_SEEN, written)]
                    self.assertEqual(output["reasons"], want)
                    want = [{**item, "archive": written, "class": self.SEEN}]
                    self.assertEqual(output["items"], want)
        # An accent is part of the name, however it is written: the name
        # without the tilde is another archive. So is a name whose accented
        # letter has no code point of its own, such as g with a tilde, next
        # to the name with a plain g.
        for declared, used in [
            (composed, "Arquivo Sao Paulo"),
            (decomposed, "Arquivo Sao Paulo"),
            ("Arquivo Sao Paulo", decomposed),
            ("Arquivo G\u0303 Paulo", "Arquivo G Paulo"),
            ("Arquivo G Paulo", "Arquivo g\u0303 Paulo"),
        ]:
            with self.subTest(declared=declared, used=used):
                item = self.item(used, self.BEFORE)
                sources = [self.source(declared, self.CUTOFF)]
                got = self.classes([item], sources, sources_complete=True)
                self.assertEqual(got, [self.UNDECLARED])
        # The same letter and mark match in either case.
        item = self.item("ARQUIVO G\u0303 PAULO", self.BEFORE)
        sources = [self.source("arquivo g\u0303 paulo", self.CUTOFF)]
        self.assertEqual(self.classes([item], sources), [self.SEEN])

    def test_marks_that_a_dropped_character_kept_apart(self):
        # By the Unicode Character Database: the combining circumflex U+0302
        # has the combining class 230 and the combining dot below U+0323 the
        # class 220, and NFD puts the lower class first. A space between the
        # two marks keeps them in the order written, in NFC too. A name is
        # compared without its spaces and punctuation, so with the space or
        # without it the name holds the same letter and the same two marks,
        # and it is one archive. With sources_complete set to true a name
        # that does not match would be not-in-declared-sources, and the
        # outcome a pass. The output carries each name in NFC: by the code
        # charts a with a circumflex and a dot below is U+1EAD, a with a
        # circumflex U+00E2, and the capital U+00C2.
        above, below = "\u0302", "\u0323"
        classes = (unicodedata.combining(above), unicodedata.combining(below))
        self.assertEqual(classes, (230, 220))
        together = "Arquivo a" + above + below
        self.assertEqual(
            unicodedata.normalize("NFD", together), "Arquivo a" + below + above
        )
        spellings = {
            together: "Arquivo \u1ead",
            "Arquivo a" + below + above: "Arquivo \u1ead",
            "ARQUIVO A" + above + " " + below: "ARQUIVO \u00c2 " + below,
        }
        # A no-break space, an ideographic space and the two joiners are
        # such gaps too: each is part of a name between two characters.
        for gap in " -.\u00a0\u3000\u200c\u200d":
            spellings["Arquivo a" + above + gap + below] = (
                "Arquivo \u00e2" + gap + below
            )
        for declared in spellings:
            for used, written in spellings.items():
                with self.subTest(declared=declared, used=used):
                    item = self.item(used, self.BEFORE)
                    sources = [self.source(declared, self.CUTOFF)]
                    output = self.audit([item], sources, sources_complete=True)
                    self.assert_outcome(output, "finding", "likely-seen, 1 of 1")
                    want = [{**item, "archive": written, "class": self.SEEN}]
                    self.assertEqual(output["items"], want)
        # A zero-width space between the marks is not such a gap: it is no
        # part of a name, and the input is malformed. By hand, in NFC:
        # "Arquivo " is 8 characters, the letter with its circumflex the
        # 9th, the zero-width space the 10th and the dot below the 11th.
        self.assert_refused(
            "evaluation 1: archive: character 10 of 11, U+200B, is no part of a name",
            [self.item("Arquivo a" + above + "\u200b" + below, self.BEFORE)],
        )
        # Other marks are another name. So are two marks of one class in
        # another order, which NFD keeps as written: the acute accent U+0301
        # and the circumflex are both of the class 230.
        acute = "\u0301"
        self.assertEqual(unicodedata.combining(acute), 230)
        for declared, used in [
            (together, "Arquivo a" + above),
            (together, "Arquivo a " + below),
            ("Arquivo a" + acute + above, "Arquivo a" + above + acute),
            ("Arquivo a" + acute + " " + above, "Arquivo a" + above + acute),
        ]:
            with self.subTest(declared=declared, used=used):
                item = self.item(used, self.BEFORE)
                sources = [self.source(declared, self.CUTOFF)]
                got = self.classes([item], sources, sources_complete=True)
                self.assertEqual(got, [self.UNDECLARED])

    @classmethod
    def setUpClass(cls):
        # The function of the helper that returns a name as it is compared.
        cls.key_of = staticmethod(load(cls.NAME).__globals__["archive_key"])

    def archive_key(self, name):
        return self.key_of(name, "archive")

    def test_archive_key_properties_on_generated_names(self):
        # Properties, on 2000 invented names: no expected value comes from
        # the helper. The pools are checked first against the Unicode data:
        # no separator holds a letter, a mark or a digit, also when it is
        # decomposed, every separator shows, and the white space is all that
        # Python knows. The function is given names as they are drawn: the
        # helper gives it the form of a name, which is the name in NFC, and
        # test_archive_key_of_a_form is about those.
        self.assertEqual(len(SPACES), 29)
        self.assertTrue(SEPARATORS.isprintable())
        for separator in SEPARATORS + HIDDEN:
            self.assertEqual(letters_marks_digits(separator), "", repr(separator))
        self.assertEqual({unicodedata.category(mark)[0] for mark in MARKS}, {"M"})
        classes = {unicodedata.combining(mark) for mark in MARKS}
        self.assertLessEqual({202, 216, 220, 230, 240, 1, 7, 8}, classes)
        rng = random.Random(41)
        names = generated_names(4, 2000)
        iota = 0
        for name in names:
            key = self.archive_key(name)
            bare = letters_marks_digits(name)
            with self.subTest(name=name):
                # A fixed point: the key of a key is that key.
                self.assertEqual(self.archive_key(key), key)
                # One key for the two Unicode forms and the name as written.
                self.assertEqual(self.archive_key(NFC(name)), key)
                self.assertEqual(self.archive_key(NFD(name)), key)
                # A separator at any place changes nothing, also inside a
                # combining sequence, in whichever form the name is written.
                for form in (name, NFC(name), NFD(name)):
                    other = with_separators(rng, form)
                    self.assertEqual(self.archive_key(other), key, repr(other))
                self.assertEqual(self.archive_key(bare), key)
                # Case is ignored: the folded name without its separators,
                # the folded key, and the name with the case of its ASCII
                # letters turned round.
                self.assertEqual(self.archive_key(bare.casefold()), key)
                self.assertEqual(self.archive_key(NFC(bare.casefold())), key)
                self.assertEqual(self.archive_key(key.casefold()), key)
                swapped = "".join(c.swapcase() if c.isascii() else c for c in name)
                self.assertEqual(self.archive_key(swapped), key)
                # Without an iota subscript the folded name as written has
                # the key as well. test_case_of_an_iota_subscript holds the
                # exception.
                if "\u0345" in bare:
                    iota += 1
                else:
                    self.assertEqual(self.archive_key(name.casefold()), key)
        # Both kinds of name were drawn.
        self.assertGreater(iota, 200)
        self.assertGreater(len(names) - iota, 200)

    def test_archive_key_on_every_character_that_normalization_changes(self):
        # Properties over the Unicode data of the Python that runs the test:
        # every character that has a decomposition, that case folding
        # changes, or that is a combining mark with a class, each after a
        # letter and before two marks of the classes 220 and 230. Every 37th
        # of the 11172 Hangul syllables is added: Unicode decomposes them by
        # a rule and lists no decomposition for them.
        chosen = [chr(code) for code in range(0xAC00, 0xD7A4, 37)]
        for code in range(0x110000):
            char = chr(code)
            if not 0xD800 <= code <= 0xDFFF and (
                unicodedata.decomposition(char)
                or char.casefold() != char
                or unicodedata.combining(char)
            ):
                chosen.append(char)
        self.assertGreater(len(chosen), 7500)
        for char in chosen:
            for name in ("a" + char, "a" + char + "\u0323\u0301", "a\u0345" + char):
                key = self.archive_key(name)
                if not (
                    self.archive_key(key) == key
                    and self.archive_key(NFC(name)) == key
                    and self.archive_key(NFD(name)) == key
                    and self.archive_key("-".join(name)) == key
                ):
                    self.fail(f"the key of {name!r} is not stable")

    def test_mark_that_case_folding_turns_into_a_letter(self):
        # By the Unicode Character Database: the iota subscript U+0345 is a
        # combining mark of the class 240, the acute accent U+0301 has the
        # class 230, and case folding turns U+0345 into the letter iota
        # U+03B9. So NFD puts the acute before the subscript, and the folded
        # name is alpha, acute, iota. A space between the two marks must not
        # change that: the name is one archive with the space or without it,
        # as the one code point U+1FB4, and in capitals. With
        # sources_complete set to true a name that does not match would be
        # not-in-declared-sources, and the outcome a pass.
        subscript, acute = "\u0345", "\u0301"
        classes = (unicodedata.combining(subscript), unicodedata.combining(acute))
        self.assertEqual(classes, (240, 230))
        self.assertEqual(subscript.casefold(), "\u03b9")
        self.assertEqual(NFC("\u03b1" + subscript + acute), "\u1fb4")
        spellings = [
            "Arquivo \u03b1" + subscript + acute,
            "Arquivo \u03b1" + acute + subscript,
            "Arquivo \u1fb4",
            "ARQUIVO \u0391" + subscript + acute,
            # The capitals of U+1FB4: alpha with tonos, then a capital iota.
            "ARQUIVO \u0386\u0399",
        ]
        self.assertEqual("\u1fb4".upper(), "\u0386\u0399")
        spellings += ["Arquivo \u03b1" + subscript + gap + acute for gap in " -."]
        for declared in spellings:
            for used in spellings:
                with self.subTest(declared=declared, used=used):
                    item = self.item(used, self.BEFORE)
                    sources = [self.source(declared, self.CUTOFF)]
                    output = self.audit([item], sources, sources_complete=True)
                    self.assert_outcome(output, "finding", "likely-seen, 1 of 1")
        # The acute on the iota is another name: alpha, iota, acute.
        for other in ("Arquivo \u03b1\u03b9" + acute, "Arquivo \u03b1\u03af"):
            with self.subTest(other=other):
                item = self.item(other, self.BEFORE)
                sources = [self.source(spellings[0], self.CUTOFF)]
                got = self.classes([item], sources, sources_complete=True)
                self.assertEqual(got, [self.UNDECLARED])

    def test_case_of_an_iota_subscript(self):
        # The one exception to "case is ignored", which SKILL.md states. By
        # the rules above the name U+1FB3 (alpha with an iota subscript),
        # hyphen, acute is alpha, acute, iota once the hyphen is gone and the
        # marks are in order. Python folds a name one code point at a time:
        # U+1FB3 becomes alpha and iota, and the acute that follows the
        # hyphen then counts with the iota. That is alpha, iota, acute, the
        # other name of the test above. The Unicode Standard folds a name
        # after it is decomposed for this reason, and the helper does too.
        name = "Arquivo \u1fb3-\u0301"
        folded = name.casefold()
        self.assertEqual(folded, "arquivo \u03b1\u03b9-\u0301")
        got = self.classes(
            [self.item(folded, self.BEFORE)],
            [self.source(name, self.CUTOFF)],
            sources_complete=True,
        )
        self.assertEqual(got, [self.UNDECLARED])
        # Folded after it is decomposed and without the hyphen, it matches.
        proper = NFD("Arquivo \u1fb3\u0301").casefold()
        self.assertEqual(proper, "arquivo \u03b1\u0301\u03b9")
        got = self.classes(
            [self.item(proper, self.BEFORE)], [self.source(name, self.CUTOFF)]
        )
        self.assertEqual(got, [self.SEEN])

    def test_symbol_that_is_written_with_a_mark_leaves_the_mark(self):
        # By the Unicode Character Database: the Greek dialytika tonos U+0385
        # is a symbol whose canonical decomposition is the diaeresis U+00A8,
        # also a symbol, and the combining acute U+0301. A name is compared
        # as its letters, marks and digits after it is decomposed, so the
        # symbol goes and its mark stays, as the mark after a space does.
        # The acute accent U+00B4 has no canonical decomposition and goes
        # whole.
        self.assertEqual(unicodedata.category("\u0385"), "Sk")
        self.assertEqual(NFD("\u0385"), "\u00a8\u0301")
        self.assertEqual(NFD("\u00b4"), "\u00b4")
        accented = ["Arquivo a" + tail for tail in ("\u0385", "\u00a8\u0301")]
        accented += ["Arquivo a \u0301", "Arquivo a\u0301", "Arquivo \u00e1"]
        plain = ["Arquivo a", "Arquivo a\u00b4", "Arquivo a\u00a8"]
        for names, others in ((accented, plain), (plain, accented)):
            for declared in names:
                sources = [self.source(declared, self.CUTOFF)]
                for used, want in [(n, self.SEEN) for n in names] + [
                    (n, self.UNDECLARED) for n in others
                ]:
                    with self.subTest(declared=declared, used=used):
                        item = self.item(used, self.BEFORE)
                        got = self.classes([item], sources, sources_complete=True)
                        self.assertEqual(got, [want])

    def test_generated_names_match_through_the_helper(self):
        # Property, on 300 invented names: a name and the same name in
        # another Unicode form, with separators put in and with its ASCII
        # letters in the other case is one archive, so an upload before the
        # cutoff is likely-seen although sources_complete is true. The name
        # with one more letter is another archive.
        rng = random.Random(43)
        for name in generated_names(5, 300):
            name = as_name(name)
            other = as_name(with_separators(rng, rng.choice((NFC, NFD))(name)))
            other = "".join(c.swapcase() if c.isascii() else c for c in other)
            with self.subTest(declared=name, used=other):
                sources = [self.source(name, self.CUTOFF)]
                items = [self.item(other, self.BEFORE), self.item(name + "b", None)]
                got = self.classes(items, sources, sources_complete=True)
                self.assertEqual(got, [self.SEEN, self.UNDECLARED])

    def test_archive_key_of_a_form(self):
        # Properties, on 1000 invented names: the helper makes the key from
        # the form of a name, and no expected value comes from it. The form
        # of a name written in NFD is the name in NFC, so both have one key.
        # The key of a key is that key, and so is the key of the form of a
        # key, where the key is short enough to be a name: a key is not in
        # NFC, and case folding can make it longer than the name.
        form_of = module(self.NAME)["form"]
        names = [as_name(name) for name in generated_names(6, 1000)]
        changed = 0
        for name in names:
            form = form_of(name, "archive")
            key = self.archive_key(form)
            with self.subTest(name=name):
                self.assertEqual(form, NFC(name))
                self.assertEqual(form_of(NFD(name), "archive"), form)
                self.assertEqual(self.archive_key(key), key)
                self.assertEqual(NFD(key), key)
                self.assertEqual(self.archive_key(form_of(key, "a key")), key)
                changed += key != form
        # Hardly any of the names is its own key.
        self.assertGreater(changed, 900)
        # By the code charts: the sharp s folds to ss, so the key of 1000 of
        # them is 2000 letters, which is a key and too long for a name.
        key = self.archive_key("\u00df" * 1000)
        self.assertEqual(key, "s" * 2000)
        self.assertEqual(self.archive_key(key), key)
        with self.assertRaises(ValueError):
            form_of(key, "a key")

    def test_text_with_a_character_that_does_not_show_is_malformed(self):
        # A no-break space, a zero-width space, a byte-order mark, a word
        # joiner, a soft hyphen, a line separator, a joiner and a control
        # character print nothing. A name of them is malformed, and so is a
        # name that holds one where it is no part of a name: it would look
        # like the name without it and be another. A space of any kind and
        # the joiners U+200C and U+200D are part of a name between two other
        # characters, so four of the texts are names:
        # test_names_as_they_are_really_written is about those. The words of
        # the error are those of fault_text() of tests/test_input_checks.py,
        # the rule written a second time, and by hand for three texts.
        between = {"N\u00a07", "N\u30007", "N\u200c7", "N\u200d7"}
        refused = 0
        for hidden in (
            *("\u00a0", "\u200b", "\ufeff", "\u2060", "\u00ad", "\u2028", "\x00"),
            *("\u3000", " \u200b\t\u00a0 ", "\u200e\u200f", "\t", "\n"),
            *("\u200c", "\u200d"),
        ):
            self.assertFalse(any(c.isprintable() and c != " " for c in hidden))
            for text in (hidden, hidden + "N7", "N7" + hidden, "N" + hidden + "7"):
                self.assertEqual(NFC(text), text)
                self.assertEqual(is_name(text), text in between)
                if text in between:
                    continue
                refused += 1
                with self.subTest(text=text):
                    for what, arguments, changes in self.as_each_name(text):
                        self.assert_refused(
                            fault_text(what, text), *arguments, **changes
                        )
        self.assertEqual(refused, 14 * 4 - 4)
        part = "is no part of a name"
        for text, fault in [
            ("N7\u00a0", f"character 3 of 3, U+00A0, {part} at an end of it"),
            ("\u200dN7", f"character 1 of 3, U+200D, {part} at an end of it"),
            ("N \u200b\t\u00a0 7", f"character 3 of 7, U+200B, {part}"),
        ]:
            for what, arguments, changes in self.as_each_name(text):
                with self.subTest(text=text, what=what):
                    self.assert_refused(f"{what}: {fault}", *arguments, **changes)

    def test_names_have_one_form_on_generated_texts(self):
        # docs/skill-contract.md, "Text", by property: 400 generated texts,
        # each as it was drawn, in NFC and in NFD, as each of the five names
        # the helper reads. is_name() of tests/test_input_checks.py says from
        # the Unicode category of each character whether the NFC text is a
        # name, and fault_text() what the helper says of one that is not; an
        # archive also needs a letter or a digit, which is read here from
        # the categories L and N. The helper is not asked.
        texts = generated_texts(400, seed=72) + ["a" * 1000, "a" * 1001]
        texts += ["e\u0301" * 1000, "e\u0301" * 1001]  # 1000 and 1001 long in NFC.
        # Names without a letter or a digit: punctuation, symbols and marks.
        texts += [
            '"',
            "\\",
            "- -",
            "?!",
            "\U0001f600",
            "\u0301",
            "\u0345",
            "\u00a8\u0301",
        ]
        show = partial(json.dumps, ensure_ascii=False)
        good_item = self.item(self.FROG, self.BEFORE)
        counted = Counter()
        for text in texts:
            name = NFC(text)
            spellings = (text, name, NFD(text))
            archive = any(unicodedata.category(c)[0] in "LN" for c in name)
            if not is_name(name):
                counted["refused"] += 1
                for spelling in spellings:
                    with self.subTest(refused=spelling[:20], length=len(spelling)):
                        for what, arguments, changes in self.as_each_name(spelling):
                            # The first character that is no part of the
                            # name, by its place in the NFC text.
                            wrong = f"{what} must be text of 1 to 1000 characters"
                            if 0 < len(name) <= 1000:
                                wrong = fault_text(what, name)
                            self.assert_refused(wrong, *arguments, **changes)
                continue
            # As the name and the version of the model and as a catalogue
            # number, the output carries the NFC text for every spelling.
            for spelling in spellings:
                with self.subTest(name=name[:20], length=len(name)):
                    output = self.audit(
                        [{**good_item, "catalog_id": spelling}],
                        model={"name": spelling, "version": spelling},
                    )
                    self.assertEqual(output["model"], {"name": name, "version": name})
                    self.assertEqual(output["items"][0]["catalog_id"], name)
            if not archive:
                counted["no letter"] += 1
                for spelling in spellings:
                    wrong = "evaluation 1: archive holds no letter or digit"
                    with self.assertRaisesRegex(ValueError, wrong):
                        self.audit([{**good_item, "archive": spelling}])
                    source = self.source(spelling, self.CUTOFF)
                    wrong = "training_sources 1: archive holds no letter or digit"
                    with self.assertRaisesRegex(ValueError, wrong):
                        self.audit([good_item], [source])
                continue
            counted["archive"] += 1
            # As an archive, by hand: the three spellings are one archive
            # with a cutoff after the three uploads, so all three items are
            # likely-seen, and the reason counts 3 items and lists one name,
            # the NFC text as JSON writes it. The items carry it too.
            items = [self.item(spelling, self.BEFORE) for spelling in spellings]
            with self.subTest(archive=name[:20], length=len(name)):
                output = self.audit(items, [self.source(NFD(text), self.CUTOFF)])
                want = f"likely-seen, 3 of 3 items: {self.WHY_SEEN}: {show(name)}"
                self.assertEqual(output["reasons"], [want])
                self.assertEqual(
                    [item["archive"] for item in output["items"]], [name] * 3
                )
        # Every kind was drawn.
        for kind in ("refused", "no letter", "archive"):
            self.assertGreater(counted[kind], 15, kind)

    def test_the_error_names_the_character_and_its_place(self):
        # The words of every helper for a text that is no name. By hand:
        # "record" has 6 characters, so the soft hyphen U+00AD is the 7th of
        # the 14 of the text. It is a format character, and a text with it
        # looks like the text without it.
        text = "record\u00ading.wav"
        fault = "character 7 of 14, U+00AD, is no part of a name"
        for what, arguments, changes in self.as_each_name(text):
            with self.subTest(what=what):
                self.assert_refused(f"{what}: {fault}", *arguments, **changes)
        # A row is named by its place in its list.
        item = self.item(self.FROG, self.BEFORE)
        source = self.source(self.FROG, self.CUTOFF)
        for key in ("archive", "catalog_id"):
            wrong = f"evaluation 2: {key}: {fault}"
            self.assert_refused(wrong, [item, {**item, key: text}])
        wrong = f"training_sources 2: archive: {fault}"
        self.assert_refused(wrong, [item], [source, self.source(text, None)])
        # The place is counted in NFC, in which the letter e and U+0301 are
        # one character, and the first such character is named: the tab, not
        # the line feed after it.
        self.assert_refused(
            "model.name: character 3 of 4, U+0009, is no part of a name",
            [item],
            model={"name": "e\u0301x\t\n"},
        )
        # The command prints the same words on one line.
        data = self.case()
        data["evaluation"][1]["catalog_id"] = text
        wrong = f"Input error: evaluation 2: catalog_id: {fault}\n"
        self.assert_command_rejects(data, wrong)

    def test_names_as_they_are_really_written(self):
        # The names of the review that found them refused, REAL_NAMES of
        # tests/test_input_checks.py: a Persian word with U+200C, a Windows
        # path with a Persian folder, a Sinhala file name with U+200D, a
        # Japanese one with U+3000 and one with two spaces. Each is the name
        # and the version of the model, the archive of the training source
        # and of the item, and the catalogue number. By hand, as with the
        # ASCII names of test_pass and test_finding_with_one_likely_seen_item:
        # the archive of the item is the one of the source, so an upload
        # after its cutoff is after-cutoff and the outcome a pass, and an
        # upload before it is likely-seen and the outcome a finding. Every
        # name is written back as it was given.
        show = partial(json.dumps, ensure_ascii=False)
        for label, text in REAL_NAMES.items():
            with self.subTest(name=label):
                model = {"name": text, "version": text}
                sources = [self.source(text, self.CUTOFF)]
                item = self.item(text, self.AFTER_DAY, text)
                output = self.audit([item], sources, model=model, sources_complete=True)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["model"], model)
                self.assertEqual(output["items"], [{**item, "class": self.AFTER}])
                item = self.item(text, self.BEFORE, text)
                output = self.audit([item], sources, model=model, sources_complete=True)
                self.assert_outcome(output, "finding")
                want = f"likely-seen, 1 of 1 items: {self.WHY_SEEN}: {show(text)}"
                self.assertEqual(output["reasons"], [want])
                self.assertEqual(output["model"], model)
                self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
        # The four short names of
        # test_text_with_a_character_that_does_not_show_is_malformed with a
        # space or a joiner between two characters. By hand: N and 7 are the
        # letters and digits of each, so each is the archive "N7".
        for text in ("N\u00a07", "N\u30007", "N\u200c7", "N\u200d7"):
            with self.subTest(text=ascii(text)):
                model = {"name": text, "version": text}
                item = self.item(text, self.BEFORE, text)
                sources = [self.source("N7", self.CUTOFF)]
                output = self.audit([item], sources, model=model, sources_complete=True)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["model"], model)
                self.assertEqual(output["items"], [{**item, "class": self.SEEN}])

    def test_archive_with_a_joiner_or_another_space_is_the_same_archive(self):
        # An archive is compared by its letters, marks and digits. A joiner,
        # U+200C or U+200D, is a format character, and a space of any kind
        # is a separator, so a name with one inside it, or with two spaces
        # together, is the archive without it, as a reader takes it to be:
        # look_of() of tests/test_input_checks.py gives the name without its
        # joiners and with each run of spaces as one space. With
        # sources_complete set to true a name that was taken for another
        # archive would be not-in-declared-sources, and the outcome a pass.
        # By hand: the upload is before the cutoff of the frog archive, so
        # the item is likely-seen and the outcome a finding, whichever list
        # holds the other spelling. The name is written back as it was given.
        for name in (
            "Invented  Frog Archive",
            "Invented\u00a0Frog Archive",
            "Invented\u3000Frog\u2003Archive",
            "Inven\u200cted Frog Archive",
            "Invented Frog \u200dArchive",
            "I\u200c\u200dnvented   Frog\u2009Archive",
        ):
            self.assertNotEqual(name, self.FROG)
            self.assertEqual(look_of(name), self.FROG)
            with self.subTest(name=ascii(name)):
                item = self.item(name, self.BEFORE)
                output = self.audit([item], sources_complete=True)
                self.assert_outcome(output, "finding")
                want = [self.reason(self.SEEN, 1, 1, self.WHY_SEEN, name)]
                self.assertEqual(output["reasons"], want)
                self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
                item = self.item(self.FROG, self.BEFORE)
                sources = [self.source(name, self.CUTOFF)]
                output = self.audit([item], sources, sources_complete=True)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
        # The names of the review, each against itself without its joiners
        # and spaces: one archive, in either list.
        for label, text in REAL_NAMES.items():
            bare = "".join(c for c in text if c not in "\u200c\u200d\u3000 ")
            self.assertNotEqual(bare, text)
            for declared, used in ((text, bare), (bare, text)):
                with self.subTest(name=label, declared=ascii(declared)):
                    item = self.item(used, self.BEFORE)
                    sources = [self.source(declared, self.CUTOFF)]
                    output = self.audit([item], sources, sources_complete=True)
                    self.assert_outcome(output, "finding")
                    self.assertEqual(output["counts"][self.SEEN], 1)
        # Spellings of one archive are counted together, and the reason
        # lists the one that is first by its code points. By hand: the name
        # with two spaces, because a space, U+0020, is before F and before
        # the no-break space U+00A0.
        names = [self.FROG, "Invented  Frog Archive", "Invented\u00a0Frog Archive"]
        want = [self.reason(self.SEEN, 3, 3, self.WHY_SEEN, names[1])]
        for order in permutations(names):
            items = [self.item(name, self.BEFORE, n) for n, name in enumerate(order)]
            output = self.audit(items, sources_complete=True)
            self.assertEqual(output["reasons"], want)
        # Another letter is another archive, with whichever space: by hand,
        # with sources_complete true the item is not-in-declared-sources.
        item = self.item("Invented\u3000Frog Archives", self.BEFORE)
        output = self.audit([item], sources_complete=True)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["items"][0]["class"], self.UNDECLARED)

    def test_a_whole_number_catalog_id_may_be_written_as_a_float(self):
        # SKILL.md: a catalogue number is text or a whole number from 0 to
        # 1e15, and a whole number may be written as a float, 1041.0 or 2e3,
        # as pandas writes a column that holds nulls. It is read as the
        # whole number and written back as one. By hand: -0.0 is the whole
        # number 0, and JSON writes the float as -0.0.
        good_item = self.item(self.FROG, self.BEFORE)
        for given, read in [
            (1041.0, "1041"),
            (694038.0, "694038"),
            (0.0, "0"),
            (-0.0, "0"),
            (2e3, "2000"),
            (1e15, "1" + "0" * 15),
        ]:
            with self.subTest(catalog_id=given):
                self.assertNotEqual(json.dumps(given), read)
                output = self.audit([{**good_item, "catalog_id": given}])
                got = output["items"][0]["catalog_id"]
                self.assertIs(type(got), int)
                self.assertEqual(json.dumps(got), read)
        # The command writes it so too: the file holds 1041.0.
        data = self.case()
        data["evaluation"][0]["catalog_id"] = 1041.0
        with tempfile.TemporaryDirectory() as folder:
            file = write_input(folder, data)
            self.assertIn(
                '"catalog_id": 1041.0', Path(file).read_text(encoding="utf-8")
            )
            result = command(self.NAME, file)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"catalog_id": 1041,', result.stdout)
        self.assertNotIn("1041.0", result.stdout)
        # A number that is not whole, NaN, an infinity and a whole number
        # outside the range are malformed. By hand: 1e15 + 2 is a float.
        wrong = "evaluation 2: catalog_id as a whole number must be from 0 to 1e15"
        outside = [1.5, 0.5, -0.5, 5e-324, math.nan, math.inf, -math.inf]
        outside += [-1.0, 1e16, 1e15 + 2, 1e300]
        for catalog_id in outside:
            with self.subTest(catalog_id=catalog_id):
                self.assert_refused(
                    wrong, [good_item, {**good_item, "catalog_id": catalog_id}]
                )

    def test_reviewer_input_and_the_order_of_archives_in_a_reason(self):
        # The input of the fifth external review: one archive written with a
        # tab and with a space. The helper put each name in quotes before it
        # chose the one that sorts first, and listed the name with the space
        # although a tab, U+0009, is before a space. A tab is no part of a
        # name, so the name is now malformed, and nothing is chosen.
        review = [self.item("X\tC", None, 1), self.item("X C", None, 2)]
        sources = [self.source("other", "2020-01-01")]
        wrong = "evaluation 1: archive: character 2 of 3, U+0009, is no part of a name"
        self.assert_refused(wrong, review, sources, sources_complete=False)
        data = {"model": self.MODEL, "training_sources": sources, "evaluation": review}
        self.assert_command_rejects(data, f"Input error: {wrong}\n")
        # The same input with spaces that are part of a name: two spaces and
        # a no-break space, U+00A0. By hand: the three names are one archive,
        # which no source names, so all 3 items are unknown, and the reason
        # lists the name that is first by its code points: the one with two
        # spaces, because a space, U+0020, is before C and before U+00A0.
        review = [
            self.item(name, None, n)
            for n, name in enumerate(["X\u00a0C", "X C", "X  C"])
        ]
        want = [f'unknown, 3 of 3 items: {self.WHY_UNDECLARED}: "X  C"']
        for items in permutations(review):
            output = self.audit(list(items), sources, sources_complete=False)
            self.assertEqual(output["reasons"], want)
        # The rule of the finding, with names that show. By hand: no source
        # names any of the six archives, so with sources_complete false all
        # 7 items are unknown for one cause, and the reason lists each
        # archive once, in the order of the code points of its name. X"C and
        # X-C are one archive, because a name is compared without its
        # punctuation, and the quote, U+0022, is before the hyphen, U+002D,
        # so X"C is listed. A"x is before ABx, and the full-width A, U+FF21,
        # before the Deseret letter U+10400. In quotes the order would be
        # another: a quote is written \" and stands after the hyphen and
        # after B.
        names = ['A"x', "ABx", 'X"C', "\uff21", "\U00010400"]
        self.assertEqual(sorted(names), names)
        shown = [json.dumps(name, ensure_ascii=False) for name in names]
        self.assertNotEqual(sorted(shown), shown)
        self.assertLess('X"C', "X-C")
        self.assertGreater(json.dumps('X"C'), json.dumps("X-C"))
        listed = ", ".join(shown)
        want = [f"unknown, 7 of 7 items: {self.WHY_UNDECLARED}: {listed}"]
        items = [
            self.item(name, None, n) for n, name in enumerate([*names, "X-C", "x.c"])
        ]
        rng = random.Random(73)
        for _ in range(30):
            rng.shuffle(items)
            output = self.audit(items, sources, sources_complete=False)
            self.assertEqual(output["reasons"], want)

    def test_output_grows_no_faster_than_the_input(self):
        # docs/skill-contract.md, "Cost". An item is written once in items,
        # and a reason lists its archive once at most, however many items
        # the archive has, so the output holds a name twice for each item
        # that the input holds. By hand, in the bytes of the file as UTF-8
        # and of the output as the command prints it, with an indent of 2
        # and every letter that is not ASCII as an escape of 6 bytes. The
        # letter with the most output for its input is one of 2 bytes, such
        # as U+00E9: 6 bytes in the item and 6 in the reason, 6 times its
        # input. The rest of an item is 52 bytes of the input or more and
        # 136 of the output or less, less than 3 times.
        analyze = module(self.NAME)["analyze"]

        def sizes(data):
            output = analyze(data)
            size_in = len(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return size_in, len(json.dumps(output, indent=2))

        sources = [self.source("other", "2020-01-01")]
        grown = []
        for count in (40, 80):
            # Every item in an archive of its own, with the longest name.
            items = [
                self.item(f"{n:03d}".ljust(1000, "\u00e9"), None, n)
                for n in range(count)
            ]
            data = {"model": self.MODEL, "training_sources": sources}
            size_in, size_out = sizes({**data, "evaluation": items})
            with self.subTest(archives=count):
                self.assertLess(size_out, 6 * size_in)
                self.assertGreater(size_out, 5 * size_in)  # The bound is near.
            grown.append(size_out)
        self.assertLessEqual(grown[1], 2 * grown[0])
        # All items in one archive: the reason lists the name once, so the
        # output is the items. By hand, for a name of 1000 ASCII letters: an
        # item is 1060 bytes of the input or more, with its date, and 1133
        # of the output or less, with a number of three digits: 6 for the
        # line that opens it, 1021 for the archive, 25 for the number, 32
        # for the date, 42 for the class and 7 for the line that closes it.
        # 1133 / 1060 < 1.07, and the rest of the output is less than 1400
        # bytes: the name once more and the fixed keys.
        grown = []
        for count in (40, 80):
            items = [self.item("a" * 1000, self.BEFORE, n) for n in range(count)]
            data = {"model": self.MODEL, "evaluation": items}
            data["training_sources"] = [self.source("A" * 1000, self.CUTOFF)]
            size_in, size_out = sizes(data)
            with self.subTest(items=count):
                self.assertLess(size_out, 1.07 * size_in + 1400)
            grown.append(size_out)
        self.assertLessEqual(grown[1], 2 * grown[0])

    def test_command_refuses_what_json_loads_lets_by(self):
        # docs/skill-contract.md, "Helper". A cutoff written twice in one
        # source: json.loads keeps the last one, so the upload of 2023-11-05
        # would be after the cutoff for one order of the two and
        # likely-seen for the other. The command refuses both orders.
        cutoffs = ['"cutoff": "2020-01-01"', '"cutoff": "2030-01-01"']
        text = (
            '{"model": {"name": "N"}, "training_sources": [{"archive": "A", %s, %s}], '
            '"evaluation": [{"archive": "A", "catalog_id": 1, "uploaded": "2023-11-05"}'
            "]}"
        )
        analyze = module(self.NAME)["analyze"]
        outcomes = set()
        for first, second in (cutoffs, cutoffs[::-1]):
            written = text % (first, second)
            outcomes.add(analyze(json.loads(written))["outcome"])
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder) / "input.json"
                file.write_text(written, encoding="utf-8")
                result = command(self.NAME, str(file))
            with self.subTest(first=first):
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                wrong = "Input error: an object holds one key twice"
                self.assertTrue(result.stderr.startswith(wrong), result.stderr)
        self.assertEqual(outcomes, {"pass", "finding"})

    def test_range_of_a_whole_number_catalog_id(self):
        # The range that SKILL.md states: 0 to 1e15. Both ends are accepted
        # and echoed as they were given; the first number outside each end
        # is malformed, and so is a whole number that no float holds.
        good_item = self.item(self.FROG, self.BEFORE)
        for catalog_id in (0, 1, 694038, 10**15):
            with self.subTest(catalog_id=catalog_id):
                output = self.audit([{**good_item, "catalog_id": catalog_id}])
                self.assertEqual(output["items"][0]["catalog_id"], catalog_id)
                self.assertIs(type(output["items"][0]["catalog_id"]), int)
        for catalog_id in (-1, 10**15 + 1, -(10**15), 2**63, 10**400, -(10**400)):
            with self.subTest(catalog_id=catalog_id):
                with self.assertRaisesRegex(ValueError, "from 0 to 1e15"):
                    self.audit([good_item, {**good_item, "catalog_id": catalog_id}])
        data = self.case()
        data["evaluation"][3]["catalog_id"] = 10**15 + 1
        self.assert_command_rejects(
            data, "evaluation 4: catalog_id as a whole number must be from 0 to 1e15"
        )

    def test_first_and_last_day_of_the_calendar(self):
        # The range of a date is that of the calendar Python reads: the years
        # 0001 to 9999. By hand: an upload on the first day is on or before
        # every cutoff, so it is likely-seen; an upload on the last day is
        # after the cutoff 2024-06-30 and on a cutoff of the last day.
        first, last = "0001-01-01", "9999-12-31"
        items = [self.item(self.FROG, first), self.item(self.FROG, last)]
        self.assertEqual(self.classes(items), [self.SEEN, self.AFTER])
        sources = [self.source(self.FROG, last)]
        self.assertEqual(self.classes(items, sources), [self.SEEN, self.SEEN])
        sources = [self.source(self.FROG, first)]
        self.assertEqual(self.classes(items, sources), [self.SEEN, self.AFTER])
        # An archive whose only cutoff is null clears no upload, not even
        # one on the first day of the calendar.
        sources = [self.source(self.FROG, None)]
        self.assertEqual(self.classes(items, sources), [self.UNKNOWN] * 2)
        for outside in ("0000-12-31", "10000-01-01", "9999-12-32", "0001-01-00"):
            with self.subTest(outside=outside):
                with self.assertRaises(ValueError):
                    self.audit([self.item(self.FROG, outside)])

    def test_outcome_in_every_order_of_the_rows(self):
        # Property: the class of an item, the counts, the outcome and the
        # reasons do not depend on the order of the sources or of the items,
        # and an item is echoed at the place it has in the input. The worked
        # example has all four classes; one more source and one more item
        # make it a null cutoff beside a dated one. Every order of the 3
        # sources and the 5 items is run: 6 * 120 inputs.
        data = self.case()
        dated = self.source("invented pond library", "2021-01-01")
        data["training_sources"].append(dated)
        data["evaluation"].append(self.item(self.POND, "2020-12-31", "IPL-78"))
        first = run(self.NAME, **data)
        by_id = {item["catalog_id"]: item["class"] for item in first["items"]}
        # By hand: IPL-78 was uploaded before the dated cutoff of the pond
        # library, and IPL-77 after it, with a null cutoff beside it.
        self.assertEqual((by_id["IPL-78"], by_id["IPL-77"]), (self.SEEN, self.UNKNOWN))
        for sources in permutations(data["training_sources"]):
            for evaluation in permutations(data["evaluation"]):
                output = self.audit(
                    list(evaluation), list(sources), sources_complete=True
                )
                got = {item["catalog_id"]: item["class"] for item in output["items"]}
                self.assertEqual(got, by_id)
                self.assertEqual(output["outcome"], first["outcome"])
                self.assertEqual(output["counts"], first["counts"])
                self.assertEqual(output["reasons"], first["reasons"])
                ids = [item["catalog_id"] for item in output["items"]]
                self.assertEqual(ids, [item["catalog_id"] for item in evaluation])
        # A row that is malformed is malformed wherever it stands.
        bad_rows = [
            ("evaluation", {**data["evaluation"][0], "uploaded": "2021"}),
            ("evaluation", {**data["evaluation"][0], "catalog_id": -1}),
            ("training_sources", self.source("?!", self.CUTOFF)),
            ("training_sources", self.source(self.FROG, "2021-02-30")),
        ]
        for key, bad in bad_rows:
            for place in range(len(data[key]) + 1):
                rows = data[key][:place] + [bad] + data[key][place:]
                with self.subTest(key=key, place=place, bad=bad):
                    with self.assertRaises(ValueError):
                        run(self.NAME, **{**data, key: rows})

    def test_generated_tables_in_random_orders(self):
        # Property, on 40 invented tables in 8 random orders each: the class
        # of every item is the one that expected_class gives on dates, which
        # is written apart from the helper, whatever the order of the rows,
        # and the reasons are the same text in every order. An archive is
        # written in up to three ways, so a reason has a spelling to choose.
        rng = random.Random(44)
        spellings = (str.upper, str.lower, str.title)
        days = [None, "2024-06-29", "2024-06-30", "2024-07-01", "2022-01-01"]
        for table in range(40):
            archives = [f"Invented Archive {n}" for n in range(rng.randint(1, 4))]
            sources = [
                self.source(rng.choice(archives), rng.choice(days))
                for _ in range(rng.randint(1, 8))
            ]
            evaluation = [
                self.item(
                    rng.choice(spellings)(rng.choice(archives)),
                    rng.choice(days),
                    f"A{n}",
                )
                for n in range(rng.randint(1, 12))
            ]
            complete = rng.choice([True, False, None])
            want = {}
            for item in evaluation:
                cutoffs = [
                    source["cutoff"] and date.fromisoformat(source["cutoff"])
                    for source in sources
                    if source["archive"].upper() == item["archive"].upper()
                ]
                uploaded = item["uploaded"] and date.fromisoformat(item["uploaded"])
                want[item["catalog_id"]] = expected_class(uploaded, cutoffs, complete)
            reasons = set()
            for _ in range(8):
                rng.shuffle(sources)
                rng.shuffle(evaluation)
                output = self.audit(evaluation, sources, sources_complete=complete)
                got = {item["catalog_id"]: item["class"] for item in output["items"]}
                self.assertEqual(got, want, (table, sources, evaluation))
                reasons.add(tuple(output["reasons"]))
            self.assertEqual(len(reasons), 1, (table, reasons))

    def test_an_item_is_not_compared_with_every_source_of_its_archive(self):
        # By hand: 400 sources name one archive with cutoffs from 2024-01-01
        # on, one day apart, and one more has a null cutoff. 400 items were
        # uploaded on 2025-06-01, after the latest cutoff, 2025-02-03, so the
        # null cutoff makes them unknown; one item of 2025-02-03 is
        # likely-seen.
        start = date(2024, 1, 1)
        sources = [
            self.source(self.FROG, (start + timedelta(days=n)).isoformat())
            for n in range(400)
        ]
        self.assertEqual(sources[-1]["cutoff"], "2025-02-03")
        sources.insert(200, self.source(self.FROG, None))
        evaluation = [self.item(self.FROG, "2025-06-01", f"A{n}") for n in range(400)]
        evaluation.append(self.item(self.FROG, "2025-02-03", "B"))
        output = self.audit(evaluation, sources)
        self.assertEqual(output["counts"][self.UNKNOWN], 400)
        self.assertEqual(output["counts"][self.SEEN], 1)
        # Property: the work grows with the rows, not with sources times
        # items. The date class of the helper is replaced by one that counts
        # its comparisons. 401 sources and 401 items gave 160400 comparisons
        # when each item went through every source of its archive; a few for
        # each row are enough.
        compared = []

        class Watched(date):
            def __ge__(self, other):
                compared.append(1)
                return super().__ge__(other)

            def __gt__(self, other):
                compared.append(1)
                return super().__gt__(other)

            def __lt__(self, other):
                compared.append(1)
                return super().__lt__(other)

            def __le__(self, other):
                compared.append(1)
                return super().__le__(other)

        analyze = load(self.NAME)
        self.assertIs(analyze.__globals__["date"], date)
        analyze.__globals__["date"] = Watched
        again = analyze(
            {
                "model": dict(self.MODEL),
                "training_sources": sources,
                "evaluation": evaluation,
            }
        )
        self.assertEqual(again, output)
        self.assertGreater(len(compared), 400)
        self.assertLess(len(compared), 4 * (len(sources) + len(evaluation)))

    def test_counts_per_class(self):
        # By hand: the frog archive has the cutoff 2024-06-30, the pond
        # library has none, and the list of sources is not declared complete.
        evaluation = [
            self.item(self.FROG, "2024-06-30", "IFA-1"),  # likely-seen
            self.item("invented frog archive", "2020-02-02", "IFA-2"),  # likely-seen
            self.item(self.FROG, "2024-07-01", "IFA-3"),  # after-cutoff
            self.item(self.FROG, None, "IFA-4"),  # unknown: no upload date
            self.item(self.POND, "2020-02-02", "IPL-1"),  # unknown: no cutoff
            self.item(self.POND, None, "IPL-2"),  # unknown: no upload date
            self.item(self.MARSH, "2020-02-02", "IMC-1"),  # unknown: not listed
            self.item(self.FROG, "2026-01-01", "IFA-5"),  # after-cutoff
            self.item(self.FROG, "2019-05-05", "IFA-6"),  # likely-seen
        ]
        sources = [self.source(self.FROG, self.CUTOFF), self.source(self.POND, None)]
        output = self.audit(evaluation, sources)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["counts"],
            {
                "likely-seen": 3,
                "unknown": 4,
                "after-cutoff": 2,
                "not-in-declared-sources": 0,
            },
        )
        self.assertEqual(
            [got["class"] for got in output["items"]],
            [
                self.SEEN,
                self.SEEN,
                self.AFTER,
                self.UNKNOWN,
                self.UNKNOWN,
                self.UNKNOWN,
                self.UNKNOWN,
                self.AFTER,
                self.SEEN,
            ],
        )
        # One reason for each cause, with the number of items it covers. An
        # archive is named once, and the archives of a reason are in the order
        # of their code points: Frog is before Pond.
        self.assertEqual(
            output["reasons"],
            [
                self.reason(self.SEEN, 3, 9, self.WHY_SEEN, self.FROG),
                self.reason(self.UNKNOWN, 1, 9, self.WHY_UNDECLARED, self.MARSH),
                self.reason(self.UNKNOWN, 2, 9, self.WHY_UNDATED, self.FROG, self.POND),
                self.reason(self.UNKNOWN, 1, 9, self.WHY_OPEN, self.POND),
            ],
        )
        # With the list declared complete the marsh item is cleared.
        output = self.audit(evaluation, sources, sources_complete=True)
        self.assertEqual(output["counts"]["unknown"], 3)
        self.assertEqual(output["counts"]["not-in-declared-sources"], 1)
        self.assertEqual(len(output["reasons"]), 3)

    def test_archive_listed_twice(self):
        # By hand. The item was uploaded on 2024-03-10, and its archive is a
        # training source twice, under two spellings. Every matching source
        # counts, whichever comes first.
        uploaded, before, after = "2024-03-10", "2023-12-31", "2024-06-30"
        for cutoffs, want in [
            # One source collected after the upload: likely-seen.
            ((before, after), self.SEEN),
            # No source is known to reach the upload, and one has no date.
            ((before, None), self.UNKNOWN),
            # A dated source reaches the upload; the other does not matter.
            ((after, None), self.SEEN),
            # Both sources were collected before the upload.
            ((before, before), self.AFTER),
        ]:
            for first, second in sorted(set(permutations(cutoffs)), key=str):
                for names in permutations([self.FROG, "invented-frog-archive"]):
                    with self.subTest(cutoffs=(first, second), names=names):
                        sources = [
                            self.source(names[0], first),
                            self.source(names[1], second),
                        ]
                        got = self.classes([self.item(self.FROG, uploaded)], sources)
                        self.assertEqual(got, [want])
        # Three sources, and the same spelling twice: neither is malformed.
        sources = [self.source(self.FROG, cutoff) for cutoff in (before, None, after)]
        got = self.classes([self.item(self.FROG, uploaded)], sources)
        self.assertEqual(got, [self.SEEN])
        sources = [self.source(self.FROG, cutoff) for cutoff in (before, before, None)]
        output = self.audit([self.item(self.FROG, uploaded)], sources)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.UNKNOWN, 1, 1, self.WHY_OPEN, self.FROG)],
        )

    def test_classes_agree_with_the_rules_on_dates(self):
        # Independent calculation: expected_class works on date objects and
        # on the latest cutoff. Every combination of an upload date and up to
        # three sources is tried, each as an archive of its own.
        day = date(2024, 3, 10)
        steps = [None, -400, -1, 0, 1, 400]
        cutoff_sets = [()]
        for size in (1, 2, 3):
            cutoff_sets += list(product(steps, repeat=size))
        self.assertEqual(len(cutoff_sets), 1 + 6 + 36 + 216)

        def iso(shift):
            return None if shift is None else (day + timedelta(days=shift)).isoformat()

        def as_date(text):
            return None if text is None else date.fromisoformat(text)

        for label, extra in [
            ("true", {"sources_complete": True}),
            ("false", {"sources_complete": False}),
            ("null", {"sources_complete": None}),
            ("absent", {}),
        ]:
            evaluation, sources, want = [], [self.source("Unused Archive", None)], []
            for number, shifts in enumerate(cutoff_sets):
                archive = f"Invented Archive {number}"
                sources += [self.source(archive, iso(shift)) for shift in shifts]
                for uploaded in (None, day.isoformat()):
                    evaluation.append(self.item(archive, uploaded, f"A{number}"))
                    want.append(
                        expected_class(
                            as_date(uploaded),
                            [as_date(iso(shift)) for shift in shifts],
                            extra.get("sources_complete"),
                        )
                    )
            with self.subTest(sources_complete=label):
                got = self.classes(evaluation, sources, **extra)
                self.assertEqual(got, want)
                # Every class occurs, the fourth only with a complete list.
                absent = set() if label == "true" else {self.UNDECLARED}
                self.assertEqual(set(want), set(self.CLASSES) - absent)

    def test_pass(self):
        # By hand: every item is cleared. The two frog items were uploaded after
        # the cutoff of their archive, 2024-06-30, and the two marsh items are
        # from an archive outside a list that is declared complete.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.FROG, "2024-07-01", "IFA-2"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
            self.item(self.MARSH, None, "IMC-2"),
        ]
        output = self.audit(evaluation, sources_complete=True)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["counts"]["after-cutoff"], 2)
        self.assertEqual(output["counts"]["not-in-declared-sources"], 2)
        # Each class alone passes too.
        for items in (evaluation[:2], evaluation[2:]):
            output = self.audit(items, sources_complete=True)
            self.assert_outcome(output, "pass")
        # Without a complete list the items after the cutoff still pass.
        for extra in ({}, {"sources_complete": None}, {"sources_complete": False}):
            with self.subTest(extra=extra):
                self.assert_outcome(self.audit(evaluation[:2], **extra), "pass")
        # One item that is not cleared is enough to lose the pass.
        for item, outcome in [
            (self.item(self.FROG, self.CUTOFF, "IFA-3"), "finding"),
            (self.item(self.FROG, None, "IFA-3"), "undetermined"),
        ]:
            with self.subTest(outcome=outcome):
                output = self.audit(evaluation + [item], sources_complete=True)
                self.assert_outcome(output, outcome)
        # The version of the model is optional and decides nothing.
        for model in ({"name": "Invented Frog Net"}, {**self.MODEL, "version": None}):
            with self.subTest(model=model):
                output = self.audit(evaluation[:2], model=model)
                self.assert_outcome(output, "pass")
                self.assertEqual(
                    output["model"], {"name": "Invented Frog Net", "version": None}
                )
        # A catalogue number may be a whole number, and is echoed as given.
        item = self.item(self.FROG, self.AFTER_DAY, 694038)
        output = self.audit([item])
        self.assert_outcome(output, "pass")
        self.assertEqual(output["items"][0]["catalog_id"], 694038)

    def test_finding_with_one_likely_seen_item(self):
        # By hand: of the three items only IFA-2 was uploaded before the cutoff.
        # IFA-1 was uploaded after it, and the marsh archive is outside a list
        # that is declared complete.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
        ]
        output = self.audit(evaluation, sources_complete=True)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.SEEN, 1, 3, self.WHY_SEEN, self.FROG)],
        )
        self.assertEqual(
            [got["class"] for got in output["items"]],
            [self.AFTER, self.SEEN, self.UNDECLARED],
        )
        # Items of two archives: both are named, each once, by value and not
        # by place. By hand: all four were uploaded before the cutoff of their
        # archive. A capital is before a small letter in the order of the code
        # points, so the spelling that sorts first is INVENTED POND LIBRARY for
        # one archive and Invented Frog Archive for the other, and of these
        # two the first has N where the second has n.
        evaluation = [
            self.item(self.POND, self.BEFORE, "IPL-1"),
            self.item("invented frog archive", self.BEFORE, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
            self.item("INVENTED POND LIBRARY", self.BEFORE, "IPL-2"),
        ]
        sources = [
            self.source(self.FROG, self.CUTOFF),
            self.source(self.POND, self.CUTOFF),
        ]
        output = self.audit(evaluation, sources)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason(
                    self.SEEN, 4, 4, self.WHY_SEEN, "INVENTED POND LIBRARY", self.FROG
                )
            ],
        )
        self.assertLess("INVENTED POND LIBRARY", self.FROG)
        # The same four items in every order give the same reasons.
        for order in permutations(evaluation):
            again = self.audit(list(order), sources)
            self.assertEqual(again["reasons"], output["reasons"])

    def test_undetermined_for_an_archive_that_is_not_declared(self):
        # By hand: the frog item was uploaded after the cutoff. The marsh archive
        # is not in training_sources, and the list is not declared complete:
        # 1 unknown item of 2.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
        ]
        for label, extra in [
            ("false", {"sources_complete": False}),
            ("null", {"sources_complete": None}),
            ("absent", {}),
        ]:
            with self.subTest(sources_complete=label):
                output = self.audit(evaluation, **extra)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [self.reason(self.UNKNOWN, 1, 2, self.WHY_UNDECLARED, self.MARSH)],
                )
                self.assertEqual(
                    [got["class"] for got in output["items"]],
                    [self.AFTER, self.UNKNOWN],
                )
        # An upload date does not help: there is no cutoff to compare it with.
        for uploaded in (None, "1990-01-01", "2030-01-01"):
            with self.subTest(uploaded=uploaded):
                got = self.classes([self.item(self.MARSH, uploaded)])
                self.assertEqual(got, [self.UNKNOWN])

    def test_undetermined_for_a_null_upload_date(self):
        # By hand: IFA-1 was uploaded after the cutoff, and IFA-2 has no upload
        # date to compare with it: 1 unknown item of 2.
        evaluation = [
            self.item(self.FROG, self.AFTER_DAY, "IFA-1"),
            self.item(self.FROG, None, "IFA-2"),
        ]
        output = self.audit(evaluation, sources_complete=True)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.UNKNOWN, 1, 2, self.WHY_UNDATED, self.FROG)],
        )
        self.assertEqual(
            [got["class"] for got in output["items"]], [self.AFTER, self.UNKNOWN]
        )
        self.assertIsNone(output["items"][1]["uploaded"])
        # By hand: one item. Without an upload date and without a cutoff the
        # reason is the upload date: one reason, not two.
        output = self.audit(
            [self.item(self.FROG, None)], [self.source(self.FROG, None)]
        )
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [self.reason(self.UNKNOWN, 1, 1, self.WHY_UNDATED, self.FROG)],
        )

    def test_undetermined_for_a_null_cutoff(self):
        # By hand: the one item was uploaded on 2023-11-05. No matching cutoff
        # is on or after that date, since 2023-01-01 is before it, and one is
        # null: 1 unknown item of 1.
        for sources in (
            [self.source(self.FROG, None)],
            [self.source(self.FROG, None), self.source(self.FROG, "2023-01-01")],
            [self.source(self.FROG, "2023-01-01"), self.source(self.FROG, None)],
        ):
            with self.subTest(sources=sources):
                output = self.audit(
                    [self.item(self.FROG, self.BEFORE)], sources, sources_complete=True
                )
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [self.reason(self.UNKNOWN, 1, 1, self.WHY_OPEN, self.FROG)],
                )
        # The null cutoff of another archive changes nothing for this item.
        sources = [self.source(self.FROG, "2023-01-01"), self.source(self.POND, None)]
        output = self.audit([self.item(self.FROG, self.BEFORE)], sources)
        self.assert_outcome(output, "pass")

    def test_finding_takes_precedence_over_undetermined(self):
        # By hand: one item was uploaded before the cutoff and one has no
        # upload date, so there is one finding and one undetermined check.
        evaluation = [
            self.item(self.FROG, None, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
        ]
        output = self.audit(evaluation)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason(self.SEEN, 1, 2, self.WHY_SEEN, self.FROG),
                self.reason(self.UNKNOWN, 1, 2, self.WHY_UNDATED, self.FROG),
            ],
        )
        self.assertEqual(
            [got["class"] for got in output["items"]], [self.UNKNOWN, self.SEEN]
        )
        # One likely-seen item with every kind of unknown: four reasons, the
        # finding first although its item is listed last. By hand, item by
        # item: the pond archive has a null cutoff, the marsh archive is not
        # declared, IFA-1 has no upload date and IFA-2 was uploaded before the
        # cutoff: 1 of 4 each.
        evaluation = [
            self.item(self.POND, self.BEFORE, "IPL-1"),
            self.item(self.MARSH, self.BEFORE, "IMC-1"),
            self.item(self.FROG, None, "IFA-1"),
            self.item(self.FROG, self.BEFORE, "IFA-2"),
        ]
        sources = [self.source(self.FROG, self.CUTOFF), self.source(self.POND, None)]
        output = self.audit(evaluation, sources)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason(self.SEEN, 1, 4, self.WHY_SEEN, self.FROG),
                self.reason(self.UNKNOWN, 1, 4, self.WHY_UNDECLARED, self.MARSH),
                self.reason(self.UNKNOWN, 1, 4, self.WHY_UNDATED, self.FROG),
                self.reason(self.UNKNOWN, 1, 4, self.WHY_OPEN, self.POND),
            ],
        )

    def test_malformed_dates(self):
        for value in (
            "20210701",
            "2021-7-1",
            "2021-07-1",
            "21-07-01",
            "2021/07/01",
            "01-07-2021",
            "2021-07",
            "2021",
            "July 2021",
            "2021-07-01T00:00:00",
            "2021-07-01 ",
            " 2021-07-01",
            "2021-07-01\n",
            "",
            "unknown",
            # A day that the calendar does not have.
            "2021-02-30",
            "2023-02-29",
            "2021-13-01",
            "2021-00-10",
            "2021-06-31",
            "0000-01-01",
            # Digits of another script.
            "٢٠٢١-٠٧-٠١",
            20210701,
            2021.0701,
            True,
            False,
            ["2021-07-01"],
            {"date": "2021-07-01"},
        ):
            with self.subTest(uploaded=value):
                with self.assertRaises(ValueError):
                    self.audit([self.item(self.FROG, value)])
            with self.subTest(cutoff=value):
                with self.assertRaises(ValueError):
                    self.audit(
                        [self.item(self.FROG, self.BEFORE)],
                        [self.source(self.FROG, value)],
                    )
        # The cutoff of a source that no item belongs to is checked as well.
        with self.assertRaises(ValueError):
            self.audit(
                [self.item(self.FROG, self.BEFORE)],
                [self.source(self.FROG, self.CUTOFF), self.source(self.POND, "2021")],
            )

    def test_malformed_items_and_sources(self):
        good_item = self.item(self.FROG, self.BEFORE)
        good_source = self.source(self.FROG, self.CUTOFF)
        # A missing key, also one that may be null.
        for key in ("archive", "catalog_id", "uploaded"):
            with self.subTest(item_lacks=key):
                item = dict(good_item)
                del item[key]
                with self.assertRaises(KeyError):
                    self.audit([good_item, item])
        for key in ("archive", "cutoff"):
            with self.subTest(source_lacks=key):
                source = dict(good_source)
                del source[key]
                with self.assertRaises(KeyError):
                    self.audit([good_item], [good_source, source])
        # An archive name that is not text, or holds no letter and no digit.
        # A combining mark alone is neither.
        for archive in (
            *(None, "", "  ", "--", "?!", 7, True, ["Invented Frog Archive"]),
            *("\u0303", "-\u0301 \u0303"),
        ):
            with self.subTest(archive=archive):
                with self.assertRaises(ValueError):
                    self.audit([{**good_item, "archive": archive}])
                with self.assertRaises(ValueError):
                    self.audit([good_item], [{**good_source, "archive": archive}])
        for catalog_id in (None, "", " ", True, 1.5, -1.0, ["IFA-1"], {}):
            with self.subTest(catalog_id=catalog_id):
                with self.assertRaises(ValueError):
                    self.audit([{**good_item, "catalog_id": catalog_id}])
        # An item or a source that is not an object.
        for row in (None, "IFA-1", 1, ["Invented Frog Archive", "IFA-1", None]):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    self.audit([good_item, row])
                with self.assertRaises(ValueError):
                    self.audit([good_item], [good_source, row])

    def test_malformed_lists(self):
        good_item = self.item(self.FROG, self.BEFORE)
        good_source = self.source(self.FROG, self.CUTOFF)
        # An empty list checks nothing, so it is malformed and not a pass.
        for value in ([], None, {}, "IFA-1", 3, good_item):
            with self.subTest(evaluation=value):
                with self.assertRaises(ValueError):
                    self.audit(value)
            with self.subTest(training_sources=value):
                with self.assertRaises(ValueError):
                    run(
                        self.NAME,
                        model=dict(self.MODEL),
                        evaluation=[good_item],
                        training_sources=value,
                    )

    def test_missing_required_keys(self):
        self.assert_requires("model", "evaluation", "training_sources")

    def test_sources_complete_may_be_left_out(self):
        # sources_complete may be left out; the marsh item is then unknown.
        # By hand: with the pond item, whose archive has a null cutoff, 2 are.
        data = self.case()
        del data["sources_complete"]
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "sources_complete is not true")
        self.assertEqual(output["counts"]["unknown"], 2)
        self.assertEqual(output["model"], self.MODEL)
        good_item = self.item(self.FROG, self.BEFORE)
        good_source = self.source(self.FROG, self.CUTOFF)
        self.assertEqual(self.audit([good_item], [good_source])["outcome"], "finding")

    def test_malformed_model_and_sources_complete(self):
        good_item = self.item(self.FROG, self.AFTER_DAY)
        name = "Invented Frog Net"
        for label, model in [
            ("null", None),
            ("text", "Invented Frog Net 1.2"),
            ("a list", ["Invented Frog Net", "1.2"]),
            ("a name that is null", {"name": None, "version": "1.2"}),
            ("a blank name", {"name": "  ", "version": "1.2"}),
            ("a name that is a number", {"name": 2, "version": "1.2"}),
            ("a version as a number", {"name": name, "version": 1.2}),
            ("a blank version", {"name": name, "version": ""}),
            ("a version that is false", {"name": name, "version": False}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.audit([good_item], model=model)
        for model in ({}, {"version": "1.2"}):
            with self.subTest(model=model):
                with self.assertRaises(KeyError):
                    self.audit([good_item], model=model)
        # sources_complete is true, false or null, and nothing that looks like one.
        for value in ("true", "yes", "", 1, 0, 1.0, [], [True], {}):
            with self.subTest(sources_complete=value):
                with self.assertRaises(ValueError):
                    self.audit([good_item], sources_complete=value)

    def test_command_reports_malformed_input(self):
        data = self.case()
        data["evaluation"][2]["uploaded"] = "20210701"
        self.assert_command_rejects(data, "evaluation 3: uploaded must be a date")
