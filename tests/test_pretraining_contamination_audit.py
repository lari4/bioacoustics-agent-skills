"""Tests for the pretraining-contamination-audit skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import re
import unicodedata
from collections import Counter
from datetime import date, timedelta
from itertools import permutations, product

from test_input_checks import InputCheckTests, example_input, example_output, run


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
        # archive is named once, as the first of those items wrote it.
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
        # Items of two archives: both are named, each once, in the order met.
        # By hand: all four were uploaded before the cutoff of their archive.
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
                    self.SEEN, 4, 4, self.WHY_SEEN, self.POND, "invented frog archive"
                )
            ],
        )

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
