"""Tests for the pretraining-contamination-audit skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import random
import re
import unicodedata
from collections import Counter
from datetime import date, timedelta
from functools import partial
from itertools import permutations, product

from test_input_checks import (
    InputCheckTests,
    example_input,
    example_output,
    load,
    run,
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
# Every kind of white space, format characters such as the zero-width space
# and the byte-order mark, and punctuation: what a name is compared without.
SPACES = "".join(chr(code) for code in range(0x3001) if chr(code).isspace())
SEPARATORS = SPACES + "\u200b\u200c\u200d\u2060\ufeff\u00ad\u200e\u061c"
SEPARATORS += "-_.,;:!?()/'\"&+=<>`^~\u2013\u2014\u00b7\u0387\u037e\u00a8\u00b4"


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
        output = run(self.NAME, **data)
        self.assert_form(output)
        self.assertEqual(list(output["model"]), ["name", "version"])
        # Every item is returned, in the order given, with exactly one class.
        self.assertEqual(len(output["items"]), len(evaluation))
        for got, given in zip(output["items"], evaluation):
            self.assertEqual(list(got), self.ITEM_KEYS)
            self.assertEqual({key: got[key] for key in self.ITEM_KEYS[:3]}, given)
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
                'likely-seen, 1 of 4 items: uploaded on or before a cutoff of the '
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
            "  Invented  Frog\tArchive ",
            "Invented Frog Archive.",
            "(Invented) Frog Archive!",
        ):
            with self.subTest(name=name):
                item = self.item(name, self.BEFORE)
                output = self.audit([item], sources_complete=True)
                # The name is echoed as it was given.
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

    def test_archive_names_match_in_either_unicode_form(self):
        # By the Unicode Character Database: the letter a with a tilde is the
        # code point U+00E3, or the letter a followed by the combining tilde
        # U+0303. The two are canonically equivalent, so both spellings name
        # one archive, in either list and in any letter case. With
        # sources_complete set to true a name that does not match would be
        # not-in-declared-sources, and the outcome a pass.
        composed, decomposed = "Arquivo S\u00e3o Paulo", "Arquivo Sa\u0303o Paulo"
        self.assertNotEqual(composed, decomposed)
        spellings = (composed, decomposed, decomposed.upper(), composed.upper())
        for declared in spellings:
            for used in spellings:
                with self.subTest(declared=declared, used=used):
                    item = self.item(used, self.BEFORE)
                    sources = [self.source(declared, self.CUTOFF)]
                    output = self.audit([item], sources, sources_complete=True)
                    self.assert_outcome(output, "finding", "likely-seen, 1 of 1")
                    self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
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
        # two marks keeps them in the order written. A name is compared
        # without its spaces and punctuation, so with the space or without it
        # the name holds the same letter and the same two marks, and it is
        # one archive. With sources_complete set to true a name that does not
        # match would be not-in-declared-sources, and the outcome a pass.
        above, below = "\u0302", "\u0323"
        classes = (unicodedata.combining(above), unicodedata.combining(below))
        self.assertEqual(classes, (230, 220))
        together = "Arquivo a" + above + below
        self.assertEqual(
            unicodedata.normalize("NFD", together), "Arquivo a" + below + above
        )
        spellings = [together, "Arquivo a" + below + above]
        spellings += ["Arquivo a" + above + gap + below for gap in " -.\u00a0"]
        spellings.append("ARQUIVO A" + above + " " + below)
        for declared in spellings:
            for used in spellings:
                with self.subTest(declared=declared, used=used):
                    item = self.item(used, self.BEFORE)
                    sources = [self.source(declared, self.CUTOFF)]
                    output = self.audit([item], sources, sources_complete=True)
                    self.assert_outcome(output, "finding", "likely-seen, 1 of 1")
                    self.assertEqual(output["items"], [{**item, "class": self.SEEN}])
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
        # decomposed, and the white space is all that Python knows.
        self.assertEqual(len(SPACES), 29)
        for separator in SEPARATORS:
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
        spellings += ["Arquivo \u03b1" + subscript + gap + acute for gap in " -\u00a0"]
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
            other = with_separators(rng, rng.choice((NFC, NFD))(name))
            other = "".join(c.swapcase() if c.isascii() else c for c in other)
            with self.subTest(declared=name, used=other):
                sources = [self.source(name, self.CUTOFF)]
                items = [self.item(other, self.BEFORE), self.item(name + "b", None)]
                got = self.classes(items, sources, sources_complete=True)
                self.assertEqual(got, [self.SEEN, self.UNDECLARED])

    def test_text_that_shows_nothing_is_blank(self):
        # A no-break space, a zero-width space, a byte-order mark, a word
        # joiner, a soft hyphen, a line separator and a control character
        # print nothing, so a text of them is blank, like a text of spaces.
        good_item = self.item(self.FROG, self.BEFORE)
        good_source = self.source(self.FROG, self.CUTOFF)
        for blank in (
            *("\u00a0", "\u200b", "\ufeff", "\u2060", "\u00ad", "\u2028", "\x00"),
            *("\u3000", " \u200b\t\u00a0 ", "\u200e\u200f"),
        ):
            self.assertFalse(any(c.isprintable() and c != " " for c in blank))
            with self.subTest(blank=blank):
                for model in ({"name": blank}, {"name": "Net", "version": blank}):
                    with self.assertRaises(ValueError):
                        self.audit([good_item], model=model)
                with self.assertRaises(ValueError):
                    self.audit([{**good_item, "catalog_id": blank}])
                with self.assertRaises(ValueError):
                    self.audit([{**good_item, "archive": blank}])
                with self.assertRaises(ValueError):
                    self.audit([good_item], [{**good_source, "archive": blank}])
        # One printable character among them makes a text.
        output = self.audit(
            [{**good_item, "catalog_id": "\u200b7\u00a0"}],
            model={"name": "\u200bN", "version": "\u00a01"},
        )
        self.assertEqual(output["model"], {"name": "\u200bN", "version": "\u00a01"})
        self.assertEqual(output["items"][0]["catalog_id"], "\u200b7\u00a0")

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
        for catalog_id in (None, "", " ", True, 1.5, 694038.0, ["IFA-1"], {}):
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
