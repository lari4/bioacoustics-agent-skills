"""Tests for the model-input-contract-check skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import json
import math
import random
import runpy
import subprocess
import sys
import tempfile
import unicodedata
from datetime import date, timedelta

from test_input_checks import (
    SKILLS,
    InputCheckTests,
    example_input,
    example_output,
    read_utf8,
    run,
    write_input,
)


class ModelInputContractCheckTests(InputCheckTests):
    """The declared inputs of an audio model against its registry entry."""

    NAME = "model-input-contract-check"
    OUTPUT_KEYS = (
        "outcome reasons model mismatches skipped licenses mixed_checkpoints "
        "resampling_note"
    ).split()
    RATE = "model_input_sample_rate_hz"
    FIELDS = [RATE, "window_s", "channels", "embedding_size", "label_scheme"]
    LICENSES = ["code", "weights", "training_data"]
    # Registry values that stand for a value the pages do not give.
    NOT_STATED, VARIABLE = "not stated", "variable"
    CONFLICT = "primary sources conflict"
    PAGE = "https://example.org/invented-frog-net/1.2"
    MODEL = {"name": "Invented Frog Net", "version": "1.2"}
    # What the invented registry entry states. Every test but the schema test
    # passes a registry, so no expected value depends on the shipped one.
    STATED = {
        RATE: 22050,
        "window_s": 3.0,
        "channels": 1,
        "embedding_size": 256,
        "label_scheme": "Invented Frog List 2024",
    }
    TERMS = {
        "code": ("MIT", "https://example.org/invented-frog-net/code"),
        "weights": ("not stated", PAGE),
        "training_data": ("CC-BY-4.0", "https://example.org/invented-frog-net/data"),
    }
    # A declared value that differs from the stated one, for each field.
    OTHER = {
        RATE: 24000,
        "window_s": 2.0,
        "channels": 2,
        "embedding_size": 512,
        "label_scheme": "invented frog list 2021",
    }

    @staticmethod
    def cell(value, source=PAGE):
        return {"value": value, "source": source, "checked": "2026-01-31"}

    def entry(self, version="1.2", **values):
        """Return an invented registry entry; a keyword replaces a value."""
        contract = {key: self.cell(value) for key, value in self.STATED.items()}
        licenses = {key: self.cell(*pair) for key, pair in self.TERMS.items()}
        for key, value in values.items():
            (contract if key in contract else licenses)[key]["value"] = value
        return {
            "name": "Invented Frog Net",
            "version": version,
            "contract": contract,
            "licenses": licenses,
        }

    def registry(self, *entries, **values):
        entries = list(entries or [self.entry(**values)])
        return {"checked": "2026-01-31", "models": entries}

    def case(self, **changes):
        """Return the input of the worked example."""
        data = {
            "model": dict(self.MODEL),
            "declared": {
                **self.STATED,
                "window_s": 2.0,
                "label_scheme": "invented frog list 2024",
            },
            "recording_sample_rate_hz": 44100,
            "checkpoint_versions": ["1.2"],
            "registry": self.registry(),
        }
        data.update(changes)
        return data

    def compare(self, declared=None, registry=None, **changes):
        """Run the helper on declared inputs and check the form of the output.

        Without arguments the declared inputs agree with the registry entry.
        A keyword with the name of a contract field replaces what is declared.
        """
        declared = dict(self.STATED if declared is None else declared)
        for field in self.FIELDS:
            if field in changes:
                declared[field] = changes.pop(field)
        data = {
            "model": dict(self.MODEL),
            "declared": declared,
            "registry": self.registry() if registry is None else registry,
        }
        data.update(changes)
        output = run(self.NAME, **data)
        self.assert_form(output)
        self.assertEqual(list(output["model"]), ["name", "version"])
        # A field is compared and agrees, is a mismatch, or is skipped.
        wrong = [mismatch["field"] for mismatch in output["mismatches"]]
        listed = wrong + output["skipped"]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertLessEqual(set(listed), set(self.FIELDS))
        for names in (wrong, output["skipped"]):
            self.assertEqual(names, sorted(names, key=self.FIELDS.index))
        keys = ["field", "declared", "registry", "source"]
        for mismatch in output["mismatches"]:
            self.assertEqual(list(mismatch), keys)
        found = bool(wrong or output["mixed_checkpoints"])
        self.assertEqual(output["outcome"] == "finding", found)
        self.assertEqual(output["outcome"] == "pass", not output["reasons"])
        if output["outcome"] == "pass":
            self.assertEqual(listed, [])
        if output["licenses"] is None:
            # Without an entry nothing is compared.
            self.assertEqual(output["skipped"], self.FIELDS)
        else:
            self.assertEqual(list(output["licenses"]), self.LICENSES)
        self.assertIn(output["mixed_checkpoints"], (None, False, True))
        return output

    def shipped(self):
        path = SKILLS / self.NAME / "references/model-registry.json"
        return json.loads(read_utf8(path))

    def test_worked_example(self):
        # By hand, field by field against the invented entry of the example:
        #     model_input_sample_rate_hz   22050 declared, 22050 stated: agrees
        #     window_s                     2.0 declared, 3.0 stated: a mismatch
        #     channels                     1 and 1: agrees
        #     embedding_size               256 and 256: agrees
        #     label_scheme                 differs in capitals only: agrees
        # One mismatch, so the outcome is a finding with one reason, and no
        # comparison was skipped. The one checkpoint version is not a mix.
        # The recordings have 44100 Hz and the model takes 22050 Hz, so the
        # note on resampling is given. The three licences are echoed as the
        # entry has them, and "not stated" for the weights changes nothing.
        data = example_input(self.NAME)
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        want = {
            "outcome": "finding",
            "reasons": ["window_s: declared 2.0, the registry has 3.0"],
            "model": {"name": "Invented Frog Net", "version": "1.2"},
            "mismatches": [
                {
                    "field": "window_s",
                    "declared": 2.0,
                    "registry": 3.0,
                    "source": self.PAGE,
                }
            ],
            "skipped": [],
            "licenses": {
                "code": self.cell("MIT", "https://example.org/invented-frog-net/code"),
                "weights": self.cell("not stated"),
                "training_data": self.cell(
                    "CC-BY-4.0", "https://example.org/invented-frog-net/data"
                ),
            },
            "mixed_checkpoints": False,
            "resampling_note": (
                "recording_sample_rate_hz 44100 differs from the model input "
                "rate 22050: resample before the model, and check whether a "
                "wrapper already does"
            ),
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        # The committed output was written from the same derivation.
        self.assertEqual(example_output(self.NAME), want)

    def test_shipped_registry_schema(self):
        registry = self.shipped()
        self.assertEqual(list(registry), ["checked", "about", "models"])
        self.assertTrue(registry["about"].strip())
        self.assertIsInstance(registry["models"], list)
        self.assertTrue(registry["models"])
        seen, dates = set(), []
        for entry in registry["models"]:
            name, version = entry["name"], entry["version"]
            with self.subTest(model=name, version=version):
                self.assertLessEqual(set(entry) - {"note"}, set(self.entry()))
                self.assertLessEqual(set(self.entry()), set(entry))
                for value in (name, version):
                    self.assertIsInstance(value, str)
                    self.assertEqual(value, value.strip())
                    self.assertTrue(value)
                # A full version holds a number; a family name alone does not.
                self.assertRegex(version, r"[0-9]")
                key = (name.casefold(), version.casefold())
                self.assertNotIn(key, seen)
                seen.add(key)
                self.assertEqual(list(entry["contract"]), self.FIELDS)
                self.assertEqual(list(entry["licenses"]), self.LICENSES)
            for group in ("contract", "licenses"):
                for field, cell in entry[group].items():
                    with self.subTest(model=name, version=version, field=field):
                        self.assert_registry_cell(group, field, cell)
                        dates.append(cell["checked"])
        # The date of the registry is the date of its latest reading.
        self.assertEqual(registry["checked"], max(dates))

    def assert_registry_cell(self, group, field, cell):
        self.assertLessEqual({"value", "source", "checked"}, set(cell))
        self.assertLessEqual(set(cell), {"value", "source", "checked", "note"})
        self.assertIsInstance(cell["source"], str)
        self.assertRegex(cell["source"], r"^https://[^\s/]+\.[^\s/]+/\S*$")
        checked = date.fromisoformat(cell["checked"])
        self.assertEqual(checked.isoformat(), cell["checked"])
        self.assertLessEqual(checked, date.today() + timedelta(days=1))
        value = cell["value"]
        absent = {self.NOT_STATED}
        if group == "licenses":
            absent.add(self.CONFLICT)
        elif field == "window_s":
            absent.add(self.VARIABLE)
        if isinstance(value, str) and value in absent:
            # What the page does say is in the note.
            self.assertTrue(cell.get("note", "").strip())
            if value == self.CONFLICT:
                # The note names the second page.
                self.assertIn("https://", cell["note"])
        elif field in (self.RATE, "window_s"):
            self.assertIn(type(value), (int, float))
            self.assertTrue(0 < value < math.inf)
        elif field in ("channels", "embedding_size"):
            self.assertIs(type(value), int)
            self.assertGreater(value, 0)
        else:
            self.assertIsInstance(value, str)
            self.assertTrue(value.strip())
            self.assertNotIn(value, (self.NOT_STATED, self.VARIABLE, self.CONFLICT))
        if "note" in cell:
            self.assertIsInstance(cell["note"], str)
            self.assertTrue(cell["note"].strip())

    def test_shipped_registry_is_read_when_none_is_supplied(self):
        # Property: an input that declares what an entry states has no
        # mismatch. It passes when the entry states all five fields, and is
        # undetermined for exactly the fields the entry does not state.
        for entry in self.shipped()["models"]:
            model = {"name": entry["name"], "version": entry["version"]}
            stated = {
                field: cell["value"]
                for field, cell in entry["contract"].items()
                if cell["value"] not in (self.NOT_STATED, self.VARIABLE)
            }
            missing = [field for field in self.FIELDS if field not in stated]
            for label, extra in [("absent", {}), ("null", {"registry": None})]:
                with self.subTest(model=model, registry=label):
                    output = run(self.NAME, model=model, declared=stated, **extra)
                    self.assert_form(output)
                    self.assertEqual(output["mismatches"], [])
                    self.assertEqual(output["skipped"], missing)
                    self.assertEqual(len(output["reasons"]), len(missing))
                    self.assertEqual(
                        output["outcome"], "undetermined" if missing else "pass"
                    )
                    self.assertEqual(output["licenses"], entry["licenses"])
        # A model that no registry would hold is not found in the shipped one.
        output = run(self.NAME, model=dict(self.MODEL), declared={})
        self.assert_outcome(output, "undetermined", "is not in the registry")

    def test_skill_states_the_date_and_the_models_of_the_registry(self):
        text = " ".join(read_utf8(SKILLS / self.NAME / "SKILL.md").split())
        registry = self.shipped()
        self.assertIn(f"checked on {registry['checked']}", text)
        for entry in registry["models"]:
            self.assertIn(f"{entry['name']} {entry['version']}", text)

    def test_pass(self):
        output = self.compare()
        self.assert_outcome(output, "pass")
        self.assertEqual(output["reasons"], [])
        self.assertEqual(output["mismatches"], [])
        self.assertEqual(output["skipped"], [])
        self.assertEqual(output["model"], self.MODEL)
        # The three keys that are not checks are null when they are left out.
        self.assertIsNone(output["mixed_checkpoints"])
        self.assertIsNone(output["resampling_note"])
        # A whole number written as a float is the same number.
        output = self.compare(**{self.RATE: 22050.0, "window_s": 3, "channels": 1})
        self.assert_outcome(output, "pass")
        # One checkpoint version, also when it is listed twice, is not a mix.
        for versions in (["1.2"], ["1.2", "1.2"], ["v1.2 ", "V1.2"], None):
            with self.subTest(versions=versions):
                output = self.compare(checkpoint_versions=versions)
                self.assert_outcome(output, "pass")
                self.assertIs(
                    output["mixed_checkpoints"], None if versions is None else False
                )

    def test_licences_are_echoed_and_never_compared(self):
        # The weights licence of the invented entry is "not stated", and the
        # comparison passes all the same.
        output = self.compare()
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["licenses"],
            {key: self.cell(*pair) for key, pair in self.TERMS.items()},
        )
        self.assertEqual(output["licenses"]["weights"]["value"], self.NOT_STATED)
        for key in self.LICENSES:
            for value in (self.NOT_STATED, self.CONFLICT, "CC-BY-NC-SA-4.0", "none"):
                with self.subTest(key=key, value=value):
                    output = self.compare(registry=self.registry(**{key: value}))
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["reasons"], [])
                    self.assertEqual(output["licenses"][key]["value"], value)
        # A note of the entry is echoed with its licence, and a note that is
        # null is echoed as null.
        for note in ("two pages disagree", "", None):
            with self.subTest(note=note):
                entry = self.entry()
                entry["licenses"]["weights"]["note"] = note
                output = self.compare(registry=self.registry(entry))
                self.assert_outcome(output, "pass")
                want = {**self.cell(*self.TERMS["weights"]), "note": note}
                self.assertEqual(output["licenses"]["weights"], want)
        # Of a licence the four keys value, source, checked and note are
        # echoed, each text, and no other key. So the output holds nothing
        # that JSON cannot hold and nothing that is nested: a note that is
        # not text is malformed, in a licence and in a contract field, and
        # NaN or a list under another key is not read.
        for group, fields in (("licenses", self.LICENSES), ("contract", self.FIELDS)):
            for field in fields:
                for note in (math.nan, math.inf, 1, True, ["a"], {"pages": ["a", 2]}):
                    with self.subTest(field=field, note=note):
                        entry = self.entry()
                        entry[group][field]["note"] = note
                        wrong = f"^registry model 1 {group}.{field}.note must be text$"
                        with self.assertRaisesRegex(ValueError, wrong):
                            self.compare(registry=self.registry(entry))
        entry = self.entry()
        for key in self.LICENSES:
            entry["licenses"][key]["pages"] = [math.nan, {"x": -math.inf}]
        entry["contract"]["window_s"]["pages"] = math.nan
        output = self.compare(registry=self.registry(entry))
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["licenses"],
            {key: self.cell(*pair) for key, pair in self.TERMS.items()},
        )
        json.dumps(output, allow_nan=False)
        # The licences are echoed when a comparison fails or is skipped too.
        output = self.compare(window_s=2.0, channels=None)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["licenses"]["code"], self.cell(*self.TERMS["code"]))

    def test_finding_for_each_kind_of_mismatch(self):
        # By hand: one declared value is changed, so one field differs.
        shown = {
            self.RATE: ("24000", "22050"),
            "window_s": ("2.0", "3.0"),
            "channels": ("2", "1"),
            "embedding_size": ("512", "256"),
            "label_scheme": ('"invented frog list 2021"', '"Invented Frog List 2024"'),
        }
        for field in self.FIELDS:
            with self.subTest(field=field):
                output = self.compare(**{field: self.OTHER[field]})
                self.assert_outcome(output, "finding")
                declared, stated = shown[field]
                self.assertEqual(
                    output["reasons"],
                    [f"{field}: declared {declared}, the registry has {stated}"],
                )
                self.assertEqual(
                    output["mismatches"],
                    [
                        {
                            "field": field,
                            "declared": self.OTHER[field],
                            "registry": self.STATED[field],
                            "source": self.PAGE,
                        }
                    ],
                )
                self.assertEqual(output["skipped"], [])
        # All five at once: five reasons, in the order of the fields.
        output = self.compare(declared=self.OTHER)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            [mismatch["field"] for mismatch in output["mismatches"]], self.FIELDS
        )
        self.assertEqual(len(output["reasons"]), 5)
        # A difference far below one sample is still a difference: the helper
        # has no tolerance of its own.
        output = self.compare(window_s=3.0000001)
        self.assert_outcome(output, "finding", "window_s: declared 3.0000001")
        # The largest count, 10**15, is compared as it is. By hand: it is not
        # 256, and it is written as 1 and 15 zeros.
        output = self.compare(embedding_size=10**15)
        shown = "embedding_size: declared 1" + "0" * 15 + ", the registry has 256"
        self.assertEqual(output["reasons"], [shown])

    def test_text_is_compared_without_case_and_spacing(self):
        for scheme in (
            "invented frog list 2024",
            "INVENTED FROG LIST 2024",
            "  Invented  Frog\tList 2024 ",
        ):
            with self.subTest(scheme=scheme):
                self.assert_outcome(self.compare(label_scheme=scheme), "pass")
        for scheme in ("Invented Frog List 2025", "Invented-Frog-List-2024", "2024"):
            with self.subTest(scheme=scheme):
                output = self.compare(label_scheme=scheme)
                self.assert_outcome(output, "finding", "label_scheme: declared")

    def test_text_is_compared_in_either_unicode_form(self):
        # By the Unicode Character Database: the letter o with an acute accent
        # is the code point U+00F3, or the letter o followed by the combining
        # acute accent U+0301. The two are canonically equivalent, so a label
        # scheme, a model name and a checkpoint version match in either
        # spelling, and in any letter case.
        composed, decomposed = "C\u00f3digo 2024", "Co\u0301digo 2024"
        self.assertNotEqual(composed, decomposed)
        spellings = (composed, decomposed, decomposed.upper())
        for stated in spellings:
            registry = self.registry(label_scheme=stated)
            for declared in spellings:
                with self.subTest(stated=stated, declared=declared):
                    output = self.compare(label_scheme=declared, registry=registry)
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["mismatches"], [])
        # The accent is part of the text: without it the scheme is another.
        output = self.compare(
            label_scheme="Codigo 2024", registry=self.registry(label_scheme=decomposed)
        )
        self.assert_outcome(output, "finding", "label_scheme: declared")
        entry = self.entry()
        entry["name"] = "Red " + composed
        model = {"name": "red " + decomposed, "version": entry["version"]}
        output = self.compare(model=model, registry=self.registry(entry))
        self.assert_outcome(output, "pass")
        output = self.compare(checkpoint_versions=[composed, decomposed])
        self.assertIs(output["mixed_checkpoints"], False)
        self.assert_outcome(output, "pass")

    def test_finding_for_mixed_checkpoints(self):
        # By hand: "1.2", "1.1", "1.2" are two distinct versions, named in the
        # order first met, and "2.4", "2.3", "2.2" are three.
        output = self.compare(checkpoint_versions=["1.2", "1.1", "1.2"])
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"], ['checkpoint_versions lists 2 versions: "1.2", "1.1"']
        )
        self.assertIs(output["mixed_checkpoints"], True)
        # Nothing else is wrong: the declared inputs agree with the entry.
        self.assertEqual(output["mismatches"], [])
        self.assertEqual(output["skipped"], [])
        output = self.compare(checkpoint_versions=["2.4", "2.3", "2.2"])
        self.assert_outcome(output, "finding", "checkpoint_versions lists 3 versions")
        # The list is not compared with model.version: one version that is
        # not the one of the model is not a mix.
        output = self.compare(checkpoint_versions=["1.1"])
        self.assert_outcome(output, "pass")
        self.assertIs(output["mixed_checkpoints"], False)

    def test_resampling_note(self):
        note = (
            "recording_sample_rate_hz {} differs from the model input rate {}: "
            "resample before the model, and check whether a wrapper already does"
        )
        # By construction: the entry of the test registry states an input rate
        # of 22050 Hz, which is also the rate declared by default. The note
        # quotes the rate of the recordings next to the model input rate.
        # The note is not a check: the outcome stays a pass.
        output = self.compare(recording_sample_rate_hz=48000)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["resampling_note"], note.format(48000, 22050))
        output = self.compare(recording_sample_rate_hz=96000.5)
        self.assertEqual(output["resampling_note"], note.format(96000.5, 22050))
        for rate in (22050, 22050.0, None):
            with self.subTest(rate=rate):
                output = self.compare(recording_sample_rate_hz=rate)
                self.assert_outcome(output, "pass")
                self.assertIsNone(output["resampling_note"])
        # The model input rate is the one the registry states, also when the
        # declared rate differs from it.
        output = self.compare(**{self.RATE: 16000}, recording_sample_rate_hz=22050)
        self.assert_outcome(output, "finding", f"{self.RATE}: declared 16000")
        self.assertIsNone(output["resampling_note"])
        output = self.compare(**{self.RATE: 16000}, recording_sample_rate_hz=16000)
        self.assertEqual(output["resampling_note"], note.format(16000, 22050))
        # Without a stated rate the declared one is used.
        for registry in (self.registry(**{self.RATE: self.NOT_STATED}), {"models": []}):
            output = self.compare(registry=registry, recording_sample_rate_hz=44100)
            self.assert_outcome(output, "undetermined")
            self.assertEqual(output["resampling_note"], note.format(44100, 22050))
        # With neither rate there is nothing to compare the recordings with.
        output = self.compare(
            registry={"models": []},
            recording_sample_rate_hz=44100,
            **{self.RATE: None},
        )
        self.assertIsNone(output["resampling_note"])

    def test_undetermined_for_an_unknown_model(self):
        output = self.compare(model={"name": "Invented Toad Net", "version": "1.2"})
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [
                'model "Invented Toad Net" is not in the registry, which holds: '
                "Invented Frog Net 1.2"
            ],
        )
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertEqual(output["mismatches"], [])
        self.assertIsNone(output["licenses"])
        self.assertEqual(
            output["model"], {"name": "Invented Toad Net", "version": "1.2"}
        )
        # An empty registry holds no model.
        output = self.compare(registry={"models": []})
        self.assert_outcome(output, "undetermined", "which holds: no model")
        # Nothing is compared, so a declared value that the entry of another
        # model would contradict is no mismatch.
        output = self.compare(
            model={"name": "Invented Toad Net", "version": "1.2"}, window_s=2.0
        )
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["mismatches"], [])

    def test_undetermined_for_an_unknown_version(self):
        registry = self.registry(self.entry("1.1"), self.entry("1.2"))
        output = self.compare(model={**self.MODEL, "version": "1.3"}, registry=registry)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [
                'version "1.3" of model "Invented Frog Net" is not in the '
                "registry, which holds: Invented Frog Net 1.1, Invented Frog Net 1.2"
            ],
        )
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertIsNone(output["licenses"])
        # A version is not matched by its start: 1 is not 1.2.
        for version in ("1", "1.", "1.20", "1.2.0", "v1.2"):
            with self.subTest(version=version):
                output = self.compare(model={**self.MODEL, "version": version})
                self.assert_outcome(output, "undetermined", "is not in the registry")

    def test_undetermined_for_a_family_name(self):
        registry = self.registry(self.entry("1.1"), self.entry("1.2"))
        for label, model in [
            ("absent", {"name": "Invented Frog Net"}),
            ("null", {"name": "Invented Frog Net", "version": None}),
        ]:
            with self.subTest(version=label):
                output = self.compare(model=model, registry=registry)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [
                        'model.version is not given: "Invented Frog Net" names a '
                        'family, and the registry holds its versions "1.1", "1.2"'
                    ],
                )
                self.assertEqual(output["skipped"], self.FIELDS)
                self.assertIsNone(output["licenses"])
                self.assertEqual(
                    output["model"], {"name": "Invented Frog Net", "version": None}
                )
        # One version in the registry is not taken for the one that was meant.
        output = self.compare(model={"name": "Invented Frog Net"})
        self.assert_outcome(output, "undetermined", "model.version is not given")

    def test_undetermined_for_a_field_that_is_not_declared(self):
        for field in self.FIELDS:
            for label in ("absent", "null"):
                with self.subTest(field=field, declared=label):
                    declared = dict(self.STATED)
                    if label == "absent":
                        del declared[field]
                    else:
                        declared[field] = None
                    output = self.compare(declared=declared)
                    self.assert_outcome(output, "undetermined")
                    self.assertEqual(
                        output["reasons"],
                        [f"declared.{field} is not given: not compared"],
                    )
                    self.assertEqual(output["skipped"], [field])
                    self.assertEqual(output["mismatches"], [])
                    # The licences of the entry are returned all the same.
                    self.assertEqual(list(output["licenses"]), self.LICENSES)
        # Nothing declared: nothing compared, and no pass. By hand: one reason
        # for each of the five contract fields.
        output = self.compare(declared={})
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertEqual(len(output["reasons"]), 5)

    def test_undetermined_for_a_field_the_registry_does_not_state(self):
        for field in self.FIELDS:
            with self.subTest(field=field):
                registry = self.registry(**{field: self.NOT_STATED})
                output = self.compare(registry=registry)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [f"{field} is 'not stated' in the registry entry: not compared"],
                )
                self.assertEqual(output["skipped"], [field])
                self.assertEqual(output["mismatches"], [])
                # Neither declared nor stated: one reason, not two.
                output = self.compare(registry=registry, **{field: None})
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"], [f"declared.{field} is not given: not compared"]
                )
        # The two words are recognized in any letter case and spacing, as names
        # and label schemes are. Read as a value, "Not Stated" would be a label
        # scheme that differs from the declared one, which is a finding.
        for field, word in [
            ("label_scheme", "Not Stated"),
            ("label_scheme", "NOT  STATED"),
            ("label_scheme", " Variable "),
            ("window_s", "VARIABLE"),
            (self.RATE, "Not stated"),
        ]:
            with self.subTest(field=field, word=word):
                output = self.compare(registry=self.registry(**{field: word}))
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [f"{field} is '{word}' in the registry entry: not compared"],
                )
                self.assertEqual(output["skipped"], [field])
                self.assertEqual(output["mismatches"], [])
        # A rate that the registry does not state is no rate for the note.
        output = self.compare(
            registry=self.registry(**{self.RATE: "Not Stated"}),
            recording_sample_rate_hz=44100,
            **{self.RATE: None},
        )
        self.assertIsNone(output["resampling_note"])
        # A model that takes input of any length has no window to compare.
        output = self.compare(registry=self.registry(window_s=self.VARIABLE))
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            ["window_s is 'variable' in the registry entry: not compared"],
        )
        self.assertEqual(output["skipped"], ["window_s"])

    def test_finding_takes_precedence_over_undetermined(self):
        # By hand: the window differs and the channels are not declared, so
        # there is one finding and one undetermined check. Findings come first.
        for label, declared in [
            ("null", {**self.STATED, "window_s": 2.0, "channels": None}),
            ("absent", {**self.STATED, "window_s": 2.0}),
        ]:
            with self.subTest(channels=label):
                if label == "absent":
                    del declared["channels"]
                output = self.compare(declared=declared)
                self.assert_outcome(output, "finding")
                self.assertEqual(
                    output["reasons"],
                    [
                        "window_s: declared 2.0, the registry has 3.0",
                        "declared.channels is not given: not compared",
                    ],
                )
                self.assertEqual(output["skipped"], ["channels"])
                self.assertEqual(len(output["mismatches"]), 1)
        # A mismatch together with a field the registry does not state.
        output = self.compare(
            registry=self.registry(label_scheme=self.NOT_STATED), embedding_size=512
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "embedding_size: declared 512, the registry has 256",
                "label_scheme is 'not stated' in the registry entry: not compared",
            ],
        )
        # Mixed checkpoints of a model that the registry does not hold. By hand:
        # the list names two versions, which is one reason, and the missing
        # entry is the other.
        output = self.compare(
            model={"name": "Invented Toad Net", "version": "1.2"},
            checkpoint_versions=["1.2", "1.1"],
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(len(output["reasons"]), 2)
        self.assertIn("checkpoint_versions lists 2 versions", output["reasons"][0])
        self.assertIn("is not in the registry", output["reasons"][1])
        self.assertEqual(output["skipped"], self.FIELDS)
        # A mismatch and mixed checkpoints: two findings, the fields first. By
        # hand: the window differs from the entry, and the list names two
        # versions.
        output = self.compare(window_s=2.0, checkpoint_versions=["1.2", "1.1"])
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "window_s: declared 2.0, the registry has 3.0",
                'checkpoint_versions lists 2 versions: "1.2", "1.1"',
            ],
        )

    def test_the_exact_version_decides(self):
        # By hand: version 1.1 of the invented model takes 2 s windows and
        # version 1.2 takes 3 s. A pipeline that declares 2 s agrees with 1.1
        # and not with 1.2.
        registry = self.registry(self.entry("1.1", window_s=2.0), self.entry("1.2"))
        output = self.compare(
            model={**self.MODEL, "version": "1.1"}, registry=registry, window_s=2.0
        )
        self.assert_outcome(output, "pass")
        output = self.compare(registry=registry, window_s=2.0)
        self.assert_outcome(output, "finding", "window_s: declared 2.0")
        # Name and version are found without regard to case and spacing.
        for model in (
            {"name": "invented frog net", "version": "1.2"},
            {"name": " Invented  Frog Net ", "version": " 1.2 "},
        ):
            with self.subTest(model=model):
                output = self.compare(model=model, registry=registry)
                self.assert_outcome(output, "pass")
                # The model is echoed as it was given.
                self.assertEqual(output["model"], model)
        # Other keys of the model and of the declared inputs are ignored.
        output = self.compare(
            model={**self.MODEL, "settings": {"overlap_s": 0}},
            declared={**self.STATED, "hop_s": 1.5},
        )
        self.assert_outcome(output, "pass")
        self.assertEqual(output["model"], self.MODEL)

    def test_every_entry_is_validated_whichever_is_looked_up(self):
        # A registry with an entry that is malformed is malformed, wherever
        # that entry stands and whichever model is looked up: the entry
        # itself, another one, a model that is not held, a family name.
        toad = {**self.entry("0.9"), "name": "Invented Toad Net"}
        models = [
            self.MODEL,
            {"name": "Invented Toad Net", "version": "0.9"},
            {"name": "Invented Newt Net", "version": "1"},
            {"name": "Invented Toad Net"},
        ]

        def broken(change):
            entry = json.loads(json.dumps(toad))
            change(entry)
            return entry

        cases = [
            ("no contract", KeyError, lambda e: e.pop("contract")),
            ("no licences", KeyError, lambda e: e.pop("licenses")),
            ("no window", KeyError, lambda e: e["contract"].pop("window_s")),
            ("no source", KeyError, lambda e: e["licenses"]["code"].pop("source")),
            (
                "a rate of 0",
                ValueError,
                lambda e: e["contract"][self.RATE].update(value=0),
            ),
            (
                "a blank date",
                ValueError,
                lambda e: e["licenses"]["code"].update(checked=" "),
            ),
            (
                "a note of 1",
                ValueError,
                lambda e: e["contract"]["channels"].update(note=1),
            ),
        ]
        for label, error, change in cases:
            for first in (True, False):
                entries = [broken(change), self.entry()]
                registry = self.registry(*(entries if first else entries[::-1]))
                for model in models:
                    with self.subTest(label, first=first, model=model):
                        with self.assertRaises(error):
                            self.compare(model=model, registry=registry)
        # The error names the entry by its place in the list.
        registry = self.registry(self.entry(), broken(cases[4][2]))
        wrong = f"^registry model 2 contract.{self.RATE}.value must be a positive"
        with self.assertRaisesRegex(ValueError, wrong):
            self.compare(registry=registry)
        # With the entry whole, each of the four models gets its outcome. By
        # hand: both entries state what is declared, so the two models that
        # are held pass; the third is not held and the fourth has no version.
        registry = self.registry(toad, self.entry())
        outcomes = [self.compare(model=m, registry=registry)["outcome"] for m in models]
        self.assertEqual(outcomes, ["pass", "pass", "undetermined", "undetermined"])

    def test_numbers_have_a_range(self):
        # SKILL.md states the range of each number: a sample rate is above 0
        # and at most 1e9 Hz, a window above 0 and at most 1e10 s, and the
        # two counts are whole numbers from 1 to 1e15. The last number inside
        # each range is read, declared and in the registry, and the first
        # one outside is malformed. math.nextafter gives the float next to
        # the limit; a whole number is written as it is.
        most = {self.RATE: 10**9, "window_s": 10**10}
        for field, limit in most.items():
            inside = [limit, float(limit), math.nextafter(limit, 0), 5e-324]
            outside = [limit + 1, math.nextafter(limit, math.inf), 10**400, 1e300]
            outside += [0, 0.0, -0.0, -5e-324, -1]
            for value in inside:
                with self.subTest(field=field, inside=value):
                    registry = self.registry(**{field: value})
                    output = self.compare(registry=registry, **{field: value})
                    self.assert_outcome(output, "pass")
            for value in outside:
                with self.subTest(field=field, outside=value):
                    wrong = (
                        f"{field}(.value)? must be a positive number, at most {limit}$"
                    )
                    with self.assertRaisesRegex(ValueError, "^declared." + wrong):
                        self.compare(**{field: value})
                    with self.assertRaisesRegex(
                        ValueError, "^registry model 1 contract." + wrong
                    ):
                        self.compare(registry=self.registry(**{field: value}))
        for field in ("channels", "embedding_size"):
            for value in (1, 10**15):
                with self.subTest(field=field, inside=value):
                    registry = self.registry(**{field: value})
                    output = self.compare(registry=registry, **{field: value})
                    self.assert_outcome(output, "pass")
            for value in (10**15 + 1, 2**53 + 1, 10**400, 0, -1):
                with self.subTest(field=field, outside=value):
                    wrong = (
                        f"{field}(.value)? must be a positive integer, at most 1"
                        + "0" * 15
                    )
                    with self.assertRaisesRegex(ValueError, "^declared." + wrong):
                        self.compare(**{field: value})
                    with self.assertRaisesRegex(
                        ValueError, "^registry model 1 contract." + wrong
                    ):
                        self.compare(registry=self.registry(**{field: value}))
        # The rate of the recordings has the range of a rate.
        output = self.compare(recording_sample_rate_hz=10**9)
        self.assertIn(
            "recording_sample_rate_hz 1000000000 differs", output["resampling_note"]
        )
        for value in (10**9 + 1, math.nextafter(1e9, math.inf), 1e300, 10**400):
            with self.subTest(recording=value):
                wrong = "^recording_sample_rate_hz must be a positive number, at most 1000000000$"
                with self.assertRaisesRegex(ValueError, wrong):
                    self.compare(recording_sample_rate_hz=value)
        # Inside the range two numbers are equal or not, with no tolerance
        # and no rounding: the float next to 1e9 below it is another rate.
        output = self.compare(
            registry=self.registry(**{self.RATE: 10**9}),
            **{self.RATE: math.nextafter(1e9, 0)},
        )
        self.assert_outcome(
            output, "finding", f"{self.RATE}: declared 999999999.9999999"
        )

    # Characters for the generated texts of the property tests: letters with
    # and without case, among them letters whose case folding is longer than
    # the letter (sharp s, dotted capital I, j with caron, the fi ligature,
    # Greek letters with the mark U+0345 written in), precomposed letters,
    # Hangul, and symbols that decompose into a symbol and a mark.
    LETTERS = list("abAB19zZ") + [
        chr(c)
        for c in (0xDF, 0x130, 0x131, 0x1F0, 0x3B1, 0x391, 0x1FB3, 0x1F80, 0x1FB4)
        + (0xE9, 0xC9, 0xFB01, 0x212B, 0x3C2, 0x3A3, 0x1E9E, 0xFF21, 0x149, 0x390)
        + (0x587, 0x1E96, 0xAC00, 0x1100, 0x1161, 0x11A8, 0x385, 0x1FEE, 0x2126)
    ]
    # Combining marks of several classes, U+0345 among them.
    MARKS = [chr(c) for c in (0x301, 0x302, 0x323, 0x345, 0x308, 0x327, 0x342, 0x334)]

    def generated_texts(self, count, seed):
        """Yield texts of letters, marks, white space and format characters."""
        spaces = [chr(c) for c in range(sys.maxunicode + 1) if chr(c).isspace()]
        # Format characters, and the control characters that are no white
        # space, such as U+0000 and U+007F.
        formats = [
            chr(c)
            for c in range(sys.maxunicode + 1)
            if unicodedata.category(chr(c)) in ("Cc", "Cf") and not chr(c).isspace()
        ]
        # By the Unicode Character Database: 25 or more white-space
        # characters, the no-break space among them, and the zero-width
        # space and the byte-order mark among the format characters.
        self.assertGreaterEqual(len(spaces), 25)
        self.assertIn("\u00a0", spaces)
        hidden = {"\u200b", "\ufeff", "\u2060", "\u00ad", "\x00", "\x7f"}
        self.assertLessEqual(hidden, set(formats))
        self.assertFalse(set(formats) & set(spaces))
        rng = random.Random(seed)
        kinds = [self.LETTERS, self.LETTERS, self.MARKS, self.MARKS, spaces, formats]
        for _ in range(count):
            length = rng.randint(1, 9)
            text = "".join(rng.choice(rng.choice(kinds)) for _ in range(length))
            yield text, rng, spaces, formats

    def test_the_form_that_text_is_compared_in_is_a_fixed_point(self):
        # Properties of fold, the one function that gives the form in which
        # names, versions, label schemes and checkpoint versions are
        # compared. They are stated in SKILL.md and need no expected value:
        # the form of a form is itself; the two Unicode forms of a text, NFC
        # and NFD, have one form; a format character put in anywhere changes
        # nothing, nor does a control character that is no white space, nor
        # does white space of any kind at the ends, nor the
        # kind and the number of the white-space characters between words.
        fold = runpy.run_path(str(SKILLS / self.NAME / "scripts/analyze.py"))["fold"]
        tried = 0
        for text, rng, spaces, formats in self.generated_texts(20000, 4):
            form = fold(text)
            self.assertEqual(fold(form), form, ascii(text))
            for name in ("NFC", "NFD"):
                other = unicodedata.normalize(name, text)
                self.assertEqual(fold(other), form, ascii(text))
            at = rng.randint(0, len(text))
            other = text[:at] + rng.choice(formats) + text[at:]
            self.assertEqual(fold(other), form, ascii(other))
            space = rng.choice(spaces)
            self.assertEqual(fold(space + text + space), form, ascii(text))
            words = text.split()
            if len(words) > 1:
                other = (space + rng.choice(spaces)).join(words)
                self.assertEqual(fold(other), form, ascii(other))
            tried += 1
        self.assertEqual(tried, 20000)
        # Every code point by itself and between two letters, so that no
        # character is left to chance.
        for code in range(sys.maxunicode + 1):
            for text in (chr(code), "a" + chr(code) + "\u0301"):
                form = fold(text)
                if fold(form) != form:
                    self.fail(f"not a fixed point: {ascii(text)}")
        # A number is compared as it is.
        self.assertEqual((fold(3), fold(2.5)), (3, 2.5))

    def test_text_that_differs_in_what_is_not_shown_is_the_same_text(self):
        # By the Unicode Character Database: U+200B (zero-width space),
        # U+FEFF (byte-order mark), U+2060 (word joiner) and U+00AD (soft
        # hyphen) are format characters, category Cf; U+0000 and U+007F
        # are control characters, category Cc; U+00A0 (no-break space),
        # U+2003 (em space), U+3000 (ideographic space) and the control
        # characters tab, line feed, U+001F and U+0085 are white space. A
        # name, a version, a label
        # scheme and a checkpoint version that differ only in these match.
        stated = "Invented Frog List 2024"
        for scheme in (
            "Invented\u00a0Frog List 2024",
            "Invented\u2003Frog\u3000List  2024\u00a0",
            "\ufeffInvented Frog List 2024",
            "Inven\u200bted Frog List\u2060 2024",
            "Invented Frog Lis\u00adt 2024",
            "Invented\tFrog\nList\x1f2024\x85",
            "Inv\x00ented Frog List\x7f 2024",
        ):
            with self.subTest(scheme=ascii(scheme)):
                self.assertNotEqual(scheme, stated)
                self.assert_outcome(self.compare(label_scheme=scheme), "pass")
        model = {"name": "\ufeffInvented\u00a0Frog Net\u200b", "version": "1.2\u200b"}
        self.assert_outcome(self.compare(model=model), "pass")
        output = self.compare(
            checkpoint_versions=["1.2", "1.2\u200b", "\ufeff1.2\u00a0"]
        )
        self.assertIs(output["mixed_checkpoints"], False)
        # The registry words for no value are read in the same form.
        registry = self.registry(window_s="Vari\u200bable\u00a0")
        output = self.compare(registry=registry)
        self.assert_outcome(
            output, "undetermined", "window_s is 'Vari\u200bable\u00a0'"
        )
        # A character that is shown still makes another text: a hyphen, and
        # a space inside a word.
        for scheme in ("Invented-Frog List 2024", "Invented Frog Li st 2024"):
            with self.subTest(scheme=scheme):
                output = self.compare(label_scheme=scheme)
                self.assert_outcome(output, "finding", "label_scheme: declared")
        # By the Unicode Character Database: U+0345 is a combining mark that
        # case folding turns into the letter iota, and its combining class,
        # 240, is above that of the acute accent U+0301, 230, so the two
        # marks after alpha are one text in either order. A form that folds
        # before it decomposes tells the two apart.
        first, second = "\u03b1\u0345\u0301", "\u03b1\u0301\u0345"
        self.assertEqual(
            unicodedata.normalize("NFD", first), unicodedata.normalize("NFD", second)
        )
        output = self.compare(
            label_scheme=first, registry=self.registry(label_scheme=second)
        )
        self.assert_outcome(output, "pass")
        output = self.compare(checkpoint_versions=[first, second, second.upper()])
        self.assertIs(output["mixed_checkpoints"], False)

    def test_blank_text_holds_no_character_that_is_shown(self):
        # docs/skill-contract.md: text is blank when it holds no printable
        # character other than a space. By the Unicode Character Database
        # these are white space (U+00A0, U+2003, U+2028, U+3000), control
        # characters (U+0000, U+0085) or format characters (U+200B, U+FEFF,
        # U+2060, U+00AD), alone or together.
        blank = ["", " ", "\t\n", "\u00a0", "\u2003", "\u2028", "\u3000", "\x00"]
        blank += ["\x85", "\u200b", "\ufeff", "\u2060", "\u00ad", "\u200b \ufeff\u00a0"]
        for text in blank:
            with self.subTest(text=ascii(text)):
                for changes in (
                    {"model": {"name": text, "version": "1.2"}},
                    {"model": {"name": "Invented Frog Net", "version": text}},
                    {"label_scheme": text},
                    {"checkpoint_versions": ["1.2", text]},
                    {"registry": self.registry(label_scheme=text)},
                    {"registry": self.registry(code=text)},
                    {"registry": self.registry({**self.entry(), "name": text})},
                ):
                    with self.assertRaisesRegex(ValueError, "must be non-empty text$"):
                        self.compare(**changes)
        # One character that is shown is enough, also a combining mark.
        for text in ("\u200ba", "\u0301", "\u00a0x\u00a0"):
            with self.subTest(text=ascii(text)):
                registry = self.registry(label_scheme=text)
                output = self.compare(registry=registry, label_scheme=text)
                self.assert_outcome(output, "pass")

    def test_the_order_of_the_entries_and_of_the_versions_decides_nothing(self):
        # Property: a registry is a set of entries and checkpoint_versions a
        # set of versions. In every order the outcome, the mismatches, the
        # skipped fields and the licences are the same. By hand for the
        # outcomes: version 1.1 states a 2 s window, 1.2 states 3 s and 1.3
        # does not state the channels; the pipeline declares 2 s.
        entries = [
            self.entry("1.1", window_s=2.0),
            self.entry("1.2"),
            self.entry("1.3", channels=self.NOT_STATED),
            {**self.entry("3.0"), "name": "Invented Toad Net"},
        ]
        want = {
            "1.1": "pass",
            "1.2": "finding",
            "1.3": "finding",
            "1.4": "undetermined",
        }
        rng = random.Random(7)
        for version, outcome in want.items():
            seen = set()
            for _ in range(60):
                rng.shuffle(entries)
                model = {**self.MODEL, "version": version}
                output = self.compare(
                    model=model, registry=self.registry(*entries), window_s=2.0
                )
                self.assertEqual(output["outcome"], outcome)
                kept = ("outcome", "mismatches", "skipped", "licenses")
                seen.add(json.dumps({key: output[key] for key in kept}))
            self.assertEqual(len(seen), 1, version)
        # By hand: three versions, 1.1, 1.2 and 1.3, each written two ways.
        versions = ["1.2", "1.2\u00a0", " 1.2", "1.3", "1.1", "1.3\u200b", "1.1"]
        for _ in range(60):
            rng.shuffle(versions)
            output = self.compare(checkpoint_versions=versions)
            self.assert_outcome(
                output, "finding", "checkpoint_versions lists 3 versions"
            )
        # The keys of declared in another order give the same output.
        declared = dict(reversed(list({**self.STATED, "window_s": 2.0}.items())))
        self.assertEqual(self.compare(declared=declared), self.compare(window_s=2.0))

    def test_the_work_grows_with_the_input_and_no_faster(self):
        # The form of a text is worked out by fold. Counted here: the
        # characters that fold is given in one run, with a model name of
        # 20000 characters and registries of 50 and 100 entries whose names
        # have 20 characters. By construction the looked-up name is folded
        # once and each entry adds the same work, so twice the entries add
        # less than twice the characters of the whole input. A form of the
        # looked-up name taken again for each entry would add 20000
        # characters for each of them.
        def folded_characters(entries):
            module = runpy.run_path(str(SKILLS / self.NAME / "scripts/analyze.py"))
            fold, total = module["fold"], [0]

            def counting(value):
                total[0] += len(value) if isinstance(value, str) else 0
                return fold(value)

            module["analyze"].__globals__["fold"] = counting
            models = [
                {**self.entry(), "name": f"Invented Model {n:05d}"}
                for n in range(entries)
            ]
            data = self.case(
                model={"name": "x" * 20000, "version": "1"},
                registry={"models": models},
            )
            output = module["analyze"](data)
            self.assertEqual(output["outcome"], "undetermined")
            return total[0], len(json.dumps(data))

        small, small_size = folded_characters(50)
        large, large_size = folded_characters(100)
        self.assertLess(large - small, 2 * (large_size - small_size))
        self.assertLess(large, 2 * large_size)
        # The reason lists the models that the registry holds, once: the
        # output is not larger than the input.
        models = [{**self.entry(), "name": f"Invented Model {n}"} for n in range(300)]
        data = self.case(
            model={"name": "x", "version": "1"}, registry={"models": models}
        )
        output = run(self.NAME, **data)
        self.assertLess(len(json.dumps(output)), len(json.dumps(data)))

    def test_malformed_registry_entry(self):
        # A looked-up entry that lacks a field, or a part of one.
        for group, fields in (("contract", self.FIELDS), ("licenses", self.LICENSES)):
            for field in fields:
                with self.subTest(lacks=field):
                    entry = self.entry()
                    del entry[group][field]
                    with self.assertRaises(KeyError):
                        self.compare(registry=self.registry(entry))
                for key in ("value", "source", "checked"):
                    with self.subTest(field=field, lacks=key):
                        entry = self.entry()
                        del entry[group][field][key]
                        with self.assertRaises(KeyError):
                            self.compare(registry=self.registry(entry))
                for key in ("source", "checked"):
                    for value in (None, "", " ", 20260131, ["https://example.org"]):
                        with self.subTest(field=field, key=key, value=value):
                            entry = self.entry()
                            entry[group][field][key] = value
                            with self.assertRaises(ValueError):
                                self.compare(registry=self.registry(entry))
                for cell in (None, 22050, "MIT", [22050]):
                    with self.subTest(field=field, cell=cell):
                        entry = self.entry()
                        entry[group][field] = cell
                        with self.assertRaises(ValueError):
                            self.compare(registry=self.registry(entry))
            with self.subTest(lacks=group):
                entry = self.entry()
                del entry[group]
                with self.assertRaises(KeyError):
                    self.compare(registry=self.registry(entry))
            for value in (None, [], "MIT"):
                with self.subTest(group=group, value=value):
                    entry = {**self.entry(), group: value}
                    with self.assertRaises(ValueError):
                        self.compare(registry=self.registry(entry))
        # A value of the wrong type in the entry.
        for field, value in [
            (self.RATE, "22050"),
            (self.RATE, None),
            (self.RATE, True),
            (self.RATE, 0),
            (self.RATE, -22050),
            (self.RATE, math.inf),
            (self.RATE, math.nan),
            (self.RATE, "unknown"),
            ("window_s", [3.0]),
            ("window_s", 0.0),
            ("channels", 1.0),
            ("channels", 0),
            ("channels", "mono"),
            ("embedding_size", 256.5),
            ("embedding_size", {"size": 256}),
            ("label_scheme", ""),
            ("label_scheme", 2024),
            ("label_scheme", None),
            ("weights", None),
            ("weights", ""),
            ("code", ["MIT"]),
            ("training_data", 4),
        ]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    self.compare(registry=self.registry(**{field: value}))

    def test_malformed_registry(self):
        entry = self.entry()
        shouted = {**entry, "name": "INVENTED FROG NET"}
        for label, registry in [
            ("a list", [entry]),
            ("text", "model-registry.json"),
            ("a number", 1),
            ("models that are null", {"models": None}),
            ("models that are an object", {"models": {"Invented Frog Net": entry}}),
            ("a model that is text", {"models": ["Invented Frog Net 1.2"]}),
            ("a model that is null", {"models": [None]}),
            ("a blank name", {"models": [{**entry, "name": " "}]}),
            ("a version as a number", {"models": [{**entry, "version": 1.2}]}),
            ("a version that is null", {"models": [{**entry, "version": None}]}),
            ("the same version twice", {"models": [entry, self.entry()]}),
            ("the same version in capitals", {"models": [entry, shouted]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.compare(registry=registry)
        # A pair that is listed twice is malformed whichever model is looked
        # up: here the other model, a model that is not in the registry, and
        # the family name without a version.
        other = {**self.entry("3.0"), "name": "Invented Toad Net"}
        registry = {"models": [entry, other, {**other, "version": " 3.0 "}]}
        for label, model in [
            ("the other model", self.MODEL),
            ("a model that is not held", {"name": "Invented Newt Net", "version": "1"}),
            ("the family name", {"name": "Invented Toad Net"}),
        ]:
            with self.subTest(label):
                with self.assertRaisesRegex(
                    ValueError, "holds Invented Toad Net  3.0  more than once"
                ):
                    self.compare(registry=registry, model=model)
        # Two versions of one model, and one version of two models, are fine.
        registry = {"models": [entry, self.entry("1.3"), {**other, "version": "1.2"}]}
        self.assert_outcome(self.compare(registry=registry), "pass")
        for label, registry in [
            ("no models", {}),
            ("a model without a name", {"models": [{"version": "1.2"}]}),
            ("a model without a version", {"models": [{"name": "Invented Frog Net"}]}),
        ]:
            with self.subTest(label):
                with self.assertRaises(KeyError):
                    self.compare(registry=registry)

    def test_malformed_model(self):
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
            ("a version that is a list", {"name": name, "version": ["1.2"]}),
            ("a version that is false", {"name": name, "version": False}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.compare(model=model)
        # A model without a name.
        for model in ({}, {"version": "1.2"}):
            with self.subTest(model=model):
                with self.assertRaises(KeyError):
                    self.compare(model=model)

    def test_malformed_declared(self):
        for field, value in [
            # A sample rate that is not a number.
            (self.RATE, "22050"),
            (self.RATE, "22.05 kHz"),
            (self.RATE, True),
            (self.RATE, [22050]),
            (self.RATE, 0),
            (self.RATE, -22050),
            (self.RATE, math.nan),
            (self.RATE, math.inf),
            ("window_s", "3 s"),
            ("window_s", 0),
            ("window_s", -3.0),
            ("window_s", False),
            ("channels", 1.0),
            ("channels", 1.5),
            ("channels", 0),
            ("channels", "mono"),
            ("channels", True),
            ("embedding_size", 256.0),
            ("embedding_size", -256),
            ("embedding_size", "256"),
            ("embedding_size", [256]),
            ("label_scheme", ""),
            ("label_scheme", "  "),
            ("label_scheme", 2024),
            ("label_scheme", ["Invented Frog List 2024"]),
            ("label_scheme", False),
        ]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    self.compare(**{field: value})
        for declared in (None, [], "22050", 22050):
            with self.subTest(declared=declared):
                with self.assertRaises(ValueError):
                    run(self.NAME, **self.case(declared=declared))
        # A declared value is checked although the model is not in the registry.
        with self.assertRaises(ValueError):
            self.compare(registry={"models": []}, **{self.RATE: "22050"})

    def test_malformed_optional_keys(self):
        for label, changes in [
            ("no checkpoint version", {"checkpoint_versions": []}),
            ("checkpoint versions as text", {"checkpoint_versions": "1.2"}),
            ("checkpoint versions as an object", {"checkpoint_versions": {"1.2": 3}}),
            ("a checkpoint version as a number", {"checkpoint_versions": [1.2]}),
            ("a null checkpoint version", {"checkpoint_versions": ["1.2", None]}),
            ("a blank checkpoint version", {"checkpoint_versions": ["1.2", " "]}),
            ("a recording rate as text", {"recording_sample_rate_hz": "44100"}),
            ("a recording rate of zero", {"recording_sample_rate_hz": 0}),
            ("a negative recording rate", {"recording_sample_rate_hz": -44100}),
            ("a recording rate that is a boolean", {"recording_sample_rate_hz": True}),
            ("a recording rate that is a list", {"recording_sample_rate_hz": [44100]}),
            ("an infinite recording rate", {"recording_sample_rate_hz": math.inf}),
        ]:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    self.compare(**changes)

    def test_missing_required_keys(self):
        self.assert_requires("model", "declared")

    def test_optional_keys_may_be_left_out(self):
        # The three optional keys and the registry may be left out.
        data = self.case()
        for key in ("recording_sample_rate_hz", "checkpoint_versions"):
            del data[key]
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding", "window_s: declared 2.0")

    def test_command_finds_the_shipped_registry_from_another_directory(self):
        # The helper finds the registry next to the skill, wherever it is
        # started. The model is the first entry of the shipped registry.
        entry = self.shipped()["models"][0]
        data = {
            "model": {"name": entry["name"], "version": entry["version"]},
            "declared": {},
        }
        script = SKILLS / self.NAME / "scripts/analyze.py"
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, "-I", str(script), write_input(folder, data)],
                cwd=folder,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["skipped"], self.FIELDS)
        self.assertEqual(output["licenses"], entry["licenses"])

    def test_command_reports_malformed_input(self):
        data = self.case(checkpoint_versions=[])
        self.assert_command_rejects(
            data, "checkpoint_versions must be a non-empty list"
        )
