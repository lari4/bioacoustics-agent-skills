"""Tests for the creative-commons-license-propagation skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import json
import random
import sys
import tempfile
import unicodedata
from collections import Counter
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
)


# The adapter's licence chart of the Creative Commons FAQ ("If I derive or adapt
# material offered under a Creative Commons license, which CC license(s) can I
# use?"), copied from the page cell by cell: for the licence of the original
# work, the adapter's licences whose cell is green, then those whose cell is
# yellow. Every other cell of the 49 is dark grey. PD stands for CC0 here.
CC_CHART = {
    "PD": ("BY BY-NC BY-NC-ND BY-NC-SA BY-ND BY-SA PD", ""),
    "BY": ("BY BY-NC BY-NC-ND BY-NC-SA BY-ND BY-SA", "PD"),
    "BY-NC": ("BY-NC BY-NC-ND BY-NC-SA", "BY BY-ND BY-SA PD"),
    "BY-NC-ND": ("", ""),
    "BY-NC-SA": ("BY-NC-SA", ""),
    "BY-ND": ("", ""),
    "BY-SA": ("BY-SA", ""),
}
# The versions of the six licences whose deeds were read, oldest first.
CC_VERSIONS = ("2.0", "2.5", "3.0", "4.0")
# The licences of a collection that the FAQ table puts in its column
# "Commercial Collection". NC material has no green cell in that column.
CC_COMMERCIAL_COLLECTION = ("BY", "BY-SA", "BY-ND")


def cc_name(kind, version):
    """Return the abbreviation Creative Commons gives a licence on its deed."""
    return "CC0 1.0" if kind == "PD" else f"CC {kind} {version}"


def cc_licenses():
    """Return every licence the skill recognizes, as (kind, version)."""
    kinds = [kind for kind in CC_CHART if kind != "PD"]
    return [*product(kinds, CC_VERSIONS), ("PD", "1.0")]


def expected_rules(kind, version, commercial, modify, share, out):
    """Return the rules that one record under a licence breaks, and what is open.

    out is the outbound licence as (kind, version), or None. This is written
    apart from the helper, from the sources: it works on the element names of
    the licence and on the chart above, and it compares versions by their place
    in the list.
    """
    elements = set() if kind == "PD" else set(kind.split("-"))
    rules, open_checks = [], 0
    if "NC" in elements and commercial:
        rules.append("commercial-use")
    if "ND" in elements and modify:
        if share:
            rules.append("modified-sharing")
        elif version != "4.0":
            rules.append("modification")
    elif modify and share:
        green, yellow = (cells.split() for cells in CC_CHART[kind])
        if out is None:
            # Open when some adapter's licence is not green for this original.
            open_checks += len(green) < len(CC_CHART)
        elif "SA" in elements and out[0] == kind:
            if CC_VERSIONS.index(out[1]) < CC_VERSIONS.index(version):
                rules.append("outbound-not-allowed")
        elif out[0] in yellow:
            rules.append("outbound-not-recommended")
        elif out[0] not in green:
            rules.append("outbound-not-allowed")
    if share and not modify:
        if out is None:
            # Open when some licence of a collection is closed to this original.
            open_checks += "NC" in elements
        elif out[0] == "PD":
            open_checks += 1
        elif "NC" in elements and out[0] in CC_COMMERCIAL_COLLECTION:
            rules.append("commercial-collection")
    return rules, open_checks


class CreativeCommonsLicensePropagationTests(InputCheckTests):
    """Licences of recordings against the intended use of a derived dataset."""

    NAME = "creative-commons-license-propagation"
    OUTPUT_KEYS = (
        "outcome reasons license_counts unrecognized_records conditions conflicts"
    ).split()
    CONDITIONS = ["attribution", "non_commercial", "no_derivatives", "share_alike"]
    CONFLICT_KEYS = ["rule", "license", "records"]
    # What a reason says for each rule, after the share of the records.
    WHY = {
        "commercial-use": "non-commercial: {} may not be used for a commercial purpose",
        "modified-sharing": "no-derivatives: {} may not be shared in modified form",
        "modification": "no-derivatives: {} may not be modified, shared or not",
        "outbound-not-allowed": "outbound licence: {out} may not be used for {}",
        "outbound-not-recommended": "outbound licence: {out} is not recommended for {}",
        "commercial-collection": (
            "non-commercial: {} may not go into a {out} collection"
        ),
        "mixed-share-alike": (
            "share-alike: {} and the records under the other share-alike licence "
            "fit no single outbound licence"
        ),
        "missing-recordist": "attribution: {} have no recordist to credit",
    }
    NO_LICENSE = "licence missing: {} of {} records: null"
    NOT_DECLARED = (
        "outbound licence: not declared, so {} of {} records were not checked "
        "against one"
    )
    PRIVATE = {"commercial": False, "modify": False, "redistribute": False}
    # A modified copy that is shared, and an unmodified copy that is shared.
    ADAPT = {"commercial": False, "modify": True, "redistribute": True}
    COLLECT = {"commercial": False, "modify": False, "redistribute": True}

    @classmethod
    def reason(cls, rule, count, total, license, out=None):
        share = f"{count} of {total} records under {license}"
        return cls.WHY[rule].format(share, out=out)

    @staticmethod
    def conflict(rule, license, records):
        return {"rule": rule, "license": license, "records": records}

    @staticmethod
    def records(licenses, recordist="A. Invented"):
        """Return one record for each licence, numbered from IBA-1."""
        return [
            {"id": f"IBA-{number}", "license": license, "recordist": recordist}
            for number, license in enumerate(licenses, 1)
        ]

    def case(self):
        """Return the input of the worked example."""
        licenses = [
            "CC BY 4.0",
            "//creativecommons.org/licenses/by-nc-sa/4.0/",
            "CC BY-NC-SA 4.0",
            "CC BY-NC-SA 3.0",
            "https://creativecommons.org/licenses/by-nc-nd/4.0/",
            "CC-BY-4.0",
        ]
        recordists = ["A. Invented", "B. Imagined", "B. Imagined", "C. Madeup"]
        recordists += ["D. Fictional", "A. Invented"]
        return {
            "records": [
                {"id": f"IBA-{number}", "license": license, "recordist": recordist}
                for number, license, recordist in zip(
                    range(101, 107), licenses, recordists
                )
            ],
            "intended_use": {**self.ADAPT, "outbound_license": "CC BY-NC-SA 4.0"},
        }

    def audit(self, licenses, use=None, recordist="A. Invented", **more):
        """Run the helper on one record for each licence and check the form.

        Without use the recordings are neither sold, modified nor passed on. A
        keyword sets another key of intended_use, such as outbound_license.
        """
        records = self.records(licenses, recordist)
        use = {**(self.PRIVATE if use is None else use), **more}
        output = module(self.NAME)["analyze"]({"records": records, "intended_use": use})
        self.assert_form(output)
        # Every record is counted once, under a licence or as unrecognized.
        counts = output["license_counts"]
        self.assertEqual(list(counts), sorted(counts))
        self.assertTrue(all(type(n) is int and n > 0 for n in counts.values()))
        self.assertEqual(
            sum(counts.values()) + output["unrecognized_records"], len(records)
        )
        self.assertEqual(list(output["conditions"]), self.CONDITIONS)
        for value in output["conditions"].values():
            self.assertIs(type(value), bool)
        # A conflict names a licence of the manifest and no more records than
        # are under it.
        for conflict in output["conflicts"]:
            self.assertEqual(list(conflict), self.CONFLICT_KEYS)
            self.assertIn(conflict["rule"], self.WHY)
            self.assertTrue(1 <= conflict["records"] <= counts[conflict["license"]])
        # The reasons begin with one for each conflict, in the same order, and
        # what follows is an undetermined check.
        found = len(output["conflicts"])
        self.assertGreaterEqual(len(output["reasons"]), found)
        for conflict, reason in zip(output["conflicts"], output["reasons"]):
            share = f"{conflict['records']} of {len(records)} records under"
            self.assertIn(f"{share} {conflict['license']}", reason)
            label = self.WHY[conflict["rule"]].split(":")[0]
            self.assertTrue(reason.startswith(label + ": "), reason)
        open_checks = len(output["reasons"]) - found
        want = "finding" if found else "undetermined" if open_checks else "pass"
        self.assertEqual(output["outcome"], want)
        return output

    def error(self, records, use=None, **more):
        """Return what the helper says of an input that is malformed."""
        use = {**(self.PRIVATE if use is None else use), **more}
        with self.assertRaises(ValueError) as caught:
            module(self.NAME)["analyze"]({"records": records, "intended_use": use})
        return str(caught.exception)

    @staticmethod
    def quoted(name):
        """Return a name as a reason shows it: in quotes, each backslash twice.

        Written apart from json.dumps, for a name that holds no quote and no
        control character.
        """
        return '"' + name.replace("\\", "\\\\") + '"'

    def rules(self, licenses, use=None, recordist="A. Invented", **more):
        output = self.audit(licenses, use, recordist, **more)
        return [conflict["rule"] for conflict in output["conflicts"]]

    def test_worked_example(self):
        # By hand. Six invented recordings are clipped and passed on in a
        # derived dataset under CC BY-NC-SA 4.0, not for a commercial purpose.
        # The six licence strings name four licences:
        #     IBA-101, IBA-106  CC BY 4.0, once with hyphens
        #     IBA-102, IBA-103  CC BY-NC-SA 4.0, once as an address
        #     IBA-104           CC BY-NC-SA 3.0
        #     IBA-105           CC BY-NC-ND 4.0, as an address
        # Between them the four carry all four conditions. In the adapter's
        # licence chart the row BY is green under BY-NC-SA. A modified copy of
        # BY-NC-SA material may be shared under the same licence in the same
        # version (4.0 to 4.0) or a later one (3.0 to 4.0). ND material may not
        # be shared in modified form at all, so IBA-105 is the one conflict.
        # No use is commercial and every record has a recordist.
        data = example_input(self.NAME)
        self.assertEqual(data, self.case())
        output = run(self.NAME, **data)
        self.assert_outcome(output, "finding")
        want = {
            "outcome": "finding",
            "reasons": [
                "no-derivatives: 1 of 6 records under CC BY-NC-ND 4.0 may not be "
                "shared in modified form"
            ],
            "license_counts": {
                "CC BY 4.0": 2,
                "CC BY-NC-ND 4.0": 1,
                "CC BY-NC-SA 3.0": 1,
                "CC BY-NC-SA 4.0": 2,
            },
            "unrecognized_records": 0,
            "conditions": {
                "attribution": True,
                "non_commercial": True,
                "no_derivatives": True,
                "share_alike": True,
            },
            "conflicts": [
                {"rule": "modified-sharing", "license": "CC BY-NC-ND 4.0", "records": 1}
            ],
        }
        self.assertEqual(list(output), list(want))
        self.assertEqual(output, want)
        # The committed output was written from the same derivation.
        self.assertEqual(example_output(self.NAME), want)

    def test_identifier_and_url_forms_normalize_to_one_value(self):
        # By hand: the abbreviation and the canonical URL are on the deed of
        # each licence. Every string of a list names the licence of its key.
        forms = {
            "CC BY-NC-SA 4.0": [
                "CC BY-NC-SA 4.0",
                "cc by-nc-sa 4.0",
                "Cc By-Nc-Sa 4.0",
                "CC-BY-NC-SA-4.0",
                "cc-by-nc-sa 4.0",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/",
                "https://creativecommons.org/licenses/by-nc-sa/4.0",
                "http://creativecommons.org/licenses/by-nc-sa/4.0/",
                "//creativecommons.org/licenses/by-nc-sa/4.0/",
                "https://www.creativecommons.org/licenses/by-nc-sa/4.0/",
                "HTTPS://CreativeCommons.org/licenses/BY-NC-SA/4.0/",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.en",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.pt-br",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en",
                # A language of several parts, and a slash after it.
                "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.zh-hans",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.sr-latn-rs/",
            ],
            "CC BY 2.5": [
                "CC BY 2.5",
                "CC-BY-2.5",
                "//creativecommons.org/licenses/by/2.5/",
            ],
            "CC0 1.0": [
                "CC0 1.0",
                "cc0 1.0",
                "CC0-1.0",
                "https://creativecommons.org/publicdomain/zero/1.0/",
                "//creativecommons.org/publicdomain/zero/1.0/deed.en",
                "https://creativecommons.org/publicdomain/zero/1.0/legalcode.en",
                "https://creativecommons.org/publicdomain/zero/1.0/deed.pt-br",
            ],
        }
        for name, strings in forms.items():
            for string in strings:
                with self.subTest(string=string):
                    output = self.audit([string])
                    self.assertEqual(output["license_counts"], {name: 1})
                    self.assertEqual(output["unrecognized_records"], 0)
        strings = [string for group in forms.values() for string in group]
        output = self.audit(strings)
        self.assert_outcome(output, "pass")
        self.assertEqual(
            output["license_counts"],
            {"CC BY 2.5": 3, "CC BY-NC-SA 4.0": 17, "CC0 1.0": 7},
        )
        # The outbound licence is read the same way: under each form of
        # CC BY-NC-SA 4.0 a modified copy of BY-NC-SA 4.0 material may be shared.
        for string in forms["CC BY-NC-SA 4.0"]:
            with self.subTest(outbound=string):
                output = self.audit(
                    ["CC BY-NC-SA 4.0"], self.ADAPT, outbound_license=string
                )
                self.assert_outcome(output, "pass")

    def test_versions_are_kept_apart(self):
        # By hand: 24 licences in four versions and CC0 1.0 are 25 values, each
        # given once as an abbreviation and once as an address.
        names = [cc_name(kind, version) for kind, version in cc_licenses()]
        self.assertEqual(len(set(names)), 25)
        addresses = [
            "https://creativecommons.org/publicdomain/zero/1.0/"
            if kind == "PD"
            else f"https://creativecommons.org/licenses/{kind.lower()}/{version}/"
            for kind, version in cc_licenses()
        ]
        output = self.audit(names + addresses)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {name: 2 for name in sorted(names)})
        self.assertEqual(output["unrecognized_records"], 0)
        # Two versions of one licence are two entries.
        output = self.audit(["CC BY-SA 3.0", "CC BY-SA 4.0", "CC BY-SA 3.0"])
        self.assertEqual(
            output["license_counts"], {"CC BY-SA 3.0": 2, "CC BY-SA 4.0": 1}
        )

    def test_public_domain_dedication_carries_no_conditions(self):
        # By hand, from the deed of CC0 1.0: "You can copy, modify, distribute
        # and perform the work, even for commercial purposes, all without
        # asking permission." No use conflicts, and no recordist is needed.
        for commercial, modify, share in product([False, True], repeat=3):
            use = {"commercial": commercial, "modify": modify, "redistribute": share}
            with self.subTest(use=use):
                output = self.audit(["CC0 1.0", "CC0-1.0"], use, recordist=None)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["conflicts"], [])
                self.assertEqual(
                    output["conditions"], dict.fromkeys(self.CONDITIONS, False)
                )
        # The row PD of the adapter's licence chart is green throughout.
        for kind, version in cc_licenses():
            out = cc_name(kind, version)
            with self.subTest(outbound=out):
                use = {"commercial": True, "modify": True, "redistribute": True}
                output = self.audit(["CC0 1.0"], use, None, outbound_license=out)
                self.assert_outcome(output, "pass")

    def test_combined_conditions(self):
        # By hand, from the list "Under the following terms" of each deed:
        # attribution, non-commercial, no-derivatives, share-alike.
        terms = {
            "BY": (True, False, False, False),
            "BY-SA": (True, False, False, True),
            "BY-NC": (True, True, False, False),
            "BY-NC-SA": (True, True, False, True),
            "BY-ND": (True, False, True, False),
            "BY-NC-ND": (True, True, True, False),
        }
        for kind, version in product(terms, CC_VERSIONS):
            with self.subTest(kind=kind, version=version):
                output = self.audit([cc_name(kind, version)])
                self.assertEqual(
                    output["conditions"], dict(zip(self.CONDITIONS, terms[kind]))
                )
        # A condition holds for the set when any record carries it.
        for licenses, want in [
            (["CC BY 4.0", "CC0 1.0"], (True, False, False, False)),
            (["CC BY-SA 3.0", "CC BY-NC-ND 2.5"], (True, True, True, True)),
            (["CC BY-NC 2.0", "CC BY 4.0", "CC BY-ND 4.0"], (True, True, True, False)),
            (["CC BY-NC-SA 4.0", "CC BY-SA 4.0"], (True, True, False, True)),
            (["CC0 1.0"], (False, False, False, False)),
            # A record without a recognized licence adds no condition.
            ([None, "All rights reserved"], (False, False, False, False)),
            ([None, "CC BY-ND 3.0"], (True, False, True, False)),
        ]:
            with self.subTest(licenses=licenses):
                output = self.audit(licenses)
                self.assertEqual(output["conditions"], dict(zip(self.CONDITIONS, want)))

    def test_pass(self):
        # By hand: each case names the rule of the sources that clears it.
        every = [cc_name(kind, version) for kind, version in cc_licenses()]
        without_nd = [name for name in every if "-ND" not in name]
        without_nc = [name for name in every if "-NC" not in name]
        without_sa = [name for name in without_nd if "-SA" not in name]
        without_sa_or_nc = [name for name in without_sa if "-NC" not in name]
        commercial = {"commercial": True, "modify": True, "redistribute": True}
        for label, licenses, use, more in [
            # A use that is not commercial, with nothing changed or passed on,
            # meets every licence, also without a recordist.
            ("private use", every, self.PRIVATE, {"recordist": None}),
            # A changed copy that is not passed on: every licence without ND,
            # and the ND licences of version 4.0.
            (
                "private modification",
                without_nd + ["CC BY-ND 4.0", "CC BY-NC-ND 4.0"],
                {**self.PRIVATE, "modify": True},
                {"recordist": None},
            ),
            # Unmodified copies passed on are a collection. Without a licence
            # for the collection, every licence without NC allows it: the
            # table closes no licence of a collection to those originals.
            ("collection", without_nc, self.COLLECT, {}),
            (
                "collection, null",
                without_nc,
                self.COLLECT,
                {"outbound_license": None},
            ),
            (
                "non-commercial collection",
                every,
                self.COLLECT,
                {"outbound_license": "CC BY-NC 4.0"},
            ),
            (
                "commercial collection",
                without_nc,
                {**self.COLLECT, "commercial": True},
                {"outbound_license": "CC BY 4.0"},
            ),
            # Modified copies under CC BY-NC-SA 4.0: BY, BY-NC and CC0 material
            # are green in the chart, and BY-NC-SA material of any version may
            # move to version 4.0.
            (
                "adaptation under CC BY-NC-SA 4.0",
                [name for name in without_nd if "BY-SA" not in name],
                self.ADAPT,
                {"outbound_license": "CC BY-NC-SA 4.0"},
            ),
            # The row PD of the chart is green throughout, so for CC0 material
            # the outbound licence may stay open.
            ("adaptation, no outbound licence", ["CC0 1.0"], self.ADAPT, {}),
            # BY material is green under every licence but CC0.
            (
                "adaptation of BY material under CC BY 4.0",
                without_sa_or_nc,
                self.ADAPT,
                {"outbound_license": "CC BY 4.0"},
            ),
            (
                "commercial adaptation under CC BY-SA 4.0",
                [name for name in without_nc if "-ND" not in name],
                commercial,
                {"outbound_license": "CC BY-SA 4.0"},
            ),
        ]:
            with self.subTest(label):
                output = self.audit(licenses, use, **more)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["reasons"], [])
                self.assertEqual(output["conflicts"], [])
                self.assertEqual(output["unrecognized_records"], 0)

    def test_finding_for_commercial_use_of_non_commercial_material(self):
        # By hand: NC material may not be used for a commercial purpose,
        # whether or not it is changed or passed on.
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            for modify, share in product([False, True], repeat=2):
                use = {"commercial": True, "modify": modify, "redistribute": share}
                with self.subTest(name=name, use=use):
                    rules = self.rules([name], use)
                    self.assertEqual("commercial-use" in rules, "-NC" in name)
        output = self.audit(
            ["CC BY-NC 4.0", "CC BY 4.0", "CC BY-NC 4.0", "CC BY-NC-ND 3.0"],
            {**self.PRIVATE, "commercial": True},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["conflicts"],
            [
                self.conflict("commercial-use", "CC BY-NC 4.0", 2),
                self.conflict("commercial-use", "CC BY-NC-ND 3.0", 1),
            ],
        )
        self.assertEqual(
            output["reasons"],
            [
                "non-commercial: 2 of 4 records under CC BY-NC 4.0 may not be used "
                "for a commercial purpose",
                "non-commercial: 1 of 4 records under CC BY-NC-ND 3.0 may not be "
                "used for a commercial purpose",
            ],
        )
        # The same manifest without a commercial purpose passes.
        self.assert_outcome(self.audit(["CC BY-NC 4.0", "CC BY 4.0"]), "pass")

    def test_finding_for_modified_no_derivatives_material(self):
        # By hand. A modified copy of ND material may not be shared, in any
        # version. Kept to oneself it is permitted by version 4.0 and by no
        # earlier version. An unmodified copy may be shared.
        for kind, version in product(("BY-ND", "BY-NC-ND"), CC_VERSIONS):
            name = cc_name(kind, version)
            with self.subTest(name=name):
                self.assertEqual(self.rules([name], self.ADAPT), ["modified-sharing"])
                private = self.rules([name], {**self.PRIVATE, "modify": True})
                self.assertEqual(private, [] if version == "4.0" else ["modification"])
                self.assertEqual(self.rules([name], self.COLLECT), [])
                # The outbound licence changes nothing for ND material.
                for out in ("CC BY-NC-ND 4.0", name, "CC0 1.0", "GPL-3.0"):
                    output = self.audit([name], self.ADAPT, outbound_license=out)
                    self.assertEqual(
                        output["conflicts"],
                        [self.conflict("modified-sharing", name, 1)],
                    )
        output = self.audit(
            ["CC BY-NC-ND 2.5", "CC BY-NC-ND 4.0", "CC BY-NC-ND 2.5"],
            {**self.PRIVATE, "modify": True},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "no-derivatives: 2 of 3 records under CC BY-NC-ND 2.5 may not be "
                "modified, shared or not"
            ],
        )
        # By hand: the ND record is the finding, with or without an outbound
        # licence. The BY record is green under CC BY 4.0. Without an outbound
        # licence its check is open, because CC0 is not recommended for it.
        licenses = ["CC BY-ND 4.0", "CC BY 4.0"]
        output = self.audit(licenses, self.ADAPT, outbound_license="CC BY 4.0")
        self.assert_outcome(output, "finding")
        nd = self.reason("modified-sharing", 1, 2, "CC BY-ND 4.0")
        self.assertEqual(output["reasons"], [nd])
        output = self.audit(licenses, self.ADAPT)
        self.assert_outcome(output, "finding")
        self.assertEqual(output["reasons"], [nd, self.NOT_DECLARED.format(1, 2)])

    def test_finding_for_each_cell_of_the_adapters_licence_chart(self):
        # Published table: the 49 cells of the chart above, with every licence
        # in version 4.0 on both sides. A green cell is no conflict. A yellow
        # one is reported as not recommended. A grey one is not allowed; in the
        # two ND rows the conflict is the sharing of a modified copy itself.
        seen = Counter()
        for kind, out_kind in product(CC_CHART, repeat=2):
            name, out = cc_name(kind, "4.0"), cc_name(out_kind, "4.0")
            green, yellow = (cells.split() for cells in CC_CHART[kind])
            if out_kind in green:
                colour, want = "green", []
            elif out_kind in yellow:
                colour, want = "yellow", ["outbound-not-recommended"]
            elif "ND" in kind:
                colour, want = "grey", ["modified-sharing"]
            else:
                colour, want = "grey", ["outbound-not-allowed"]
            seen[colour] += 1
            with self.subTest(original=name, adapter=out):
                output = self.audit([name], self.ADAPT, outbound_license=out)
                self.assertEqual(
                    output["conflicts"],
                    [self.conflict(rule, name, 1) for rule in want],
                )
                self.assert_outcome(output, "finding" if want else "pass")
                if want and "ND" not in kind:
                    self.assertEqual(
                        output["reasons"], [self.reason(want[0], 1, 1, name, out)]
                    )
        # Counted on the page: 18 green, 5 yellow and 26 dark grey cells.
        self.assertEqual(seen, {"green": 18, "yellow": 5, "grey": 26})
        # By hand, the two texts.
        output = self.audit(["CC BY-NC 4.0"], self.ADAPT, outbound_license="CC BY 4.0")
        self.assertEqual(
            output["reasons"],
            [
                "outbound licence: CC BY 4.0 is not recommended for 1 of 1 records "
                "under CC BY-NC 4.0"
            ],
        )
        output = self.audit(
            ["CC BY-SA 4.0", "CC BY-SA 4.0"], self.ADAPT, outbound_license="CC-BY-4.0"
        )
        self.assertEqual(
            output["reasons"],
            [
                "outbound licence: CC BY 4.0 may not be used for 2 of 2 records "
                "under CC BY-SA 4.0"
            ],
        )
        # The chart names no version: the rows that are not share-alike hold
        # for every version of the original and of the adapter's licence.
        for version, out_version in product(CC_VERSIONS, repeat=2):
            with self.subTest(version=version, out_version=out_version):
                out = cc_name("BY-NC", out_version)
                self.assertEqual(
                    self.rules(
                        [cc_name("BY", version), cc_name("BY-NC", version)],
                        self.ADAPT,
                        outbound_license=out,
                    ),
                    [],
                )
                self.assertEqual(
                    self.rules(
                        [cc_name("BY-NC", version)],
                        self.ADAPT,
                        outbound_license=cc_name("BY", out_version),
                    ),
                    ["outbound-not-recommended"],
                )

    def test_share_alike_material_moves_to_the_same_or_a_later_version(self):
        # By hand, from the page "Compatible Licenses": a modified copy of
        # BY-SA or BY-NC-SA material may be shared under the same licence in
        # the same version or a later one, and under no earlier one.
        for kind in ("BY-SA", "BY-NC-SA"):
            for (old, version), (new, out_version) in product(
                enumerate(CC_VERSIONS), repeat=2
            ):
                name, out = cc_name(kind, version), cc_name(kind, out_version)
                with self.subTest(original=name, adapter=out):
                    rules = self.rules([name], self.ADAPT, outbound_license=out)
                    self.assertEqual(
                        rules, [] if new >= old else ["outbound-not-allowed"]
                    )
        # Written out: 3.0 may move to 4.0, and 4.0 may not move back.
        self.assert_outcome(
            self.audit(["CC BY-SA 3.0"], self.ADAPT, outbound_license="CC BY-SA 4.0"),
            "pass",
        )
        output = self.audit(
            ["CC BY-SA 4.0"], self.ADAPT, outbound_license="CC BY-SA 3.0"
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [self.reason("outbound-not-allowed", 1, 1, "CC BY-SA 4.0", "CC BY-SA 3.0")],
        )
        # Share-alike binds a modified copy that is shared, and nothing else.
        for use in (self.PRIVATE, self.COLLECT, {**self.PRIVATE, "modify": True}):
            with self.subTest(use=use):
                output = self.audit(["CC BY-SA 4.0"], use, outbound_license="CC BY 4.0")
                self.assert_outcome(output, "pass")

    def test_finding_for_non_commercial_material_in_a_commercial_collection(self):
        # Published table of the FAQ ("If I create a collection ..."): every
        # original may go into a collection under BY-NC, BY-NC-SA or BY-NC-ND;
        # into one under BY, BY-SA or BY-ND every original but the three with
        # NC. By hand, the originals with a green cell in the commercial column:
        commercial_column = ["PD", "BY", "BY-ND", "BY-SA"]
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            for out_kind in ("BY", "BY-SA", "BY-ND", "BY-NC", "BY-NC-SA", "BY-NC-ND"):
                out = cc_name(out_kind, "4.0")
                allowed = "NC" in out_kind or kind in commercial_column
                with self.subTest(original=name, collection=out):
                    rules = self.rules([name], self.COLLECT, outbound_license=out)
                    want = [] if allowed else ["commercial-collection"]
                    self.assertEqual(rules, want)
        output = self.audit(
            ["CC BY-NC-SA 4.0", "CC BY 4.0"], self.COLLECT, outbound_license="CC BY 4.0"
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                "non-commercial: 1 of 2 records under CC BY-NC-SA 4.0 may not go "
                "into a CC BY 4.0 collection"
            ],
        )

    def test_finding_for_two_share_alike_licences_in_one_modified_set(self):
        # By hand: BY-SA material must stay under BY-SA and BY-NC-SA material
        # under BY-NC-SA, so no single outbound licence fits both, whatever it
        # is. Without a declared licence that is a finding, not an open check.
        licenses = ["CC BY-SA 4.0", "CC BY-NC-SA 3.0", "CC BY-SA 4.0", "CC BY 4.0"]
        mixed = [
            self.conflict("mixed-share-alike", "CC BY-NC-SA 3.0", 1),
            self.conflict("mixed-share-alike", "CC BY-SA 4.0", 2),
        ]
        # The BY record fits most outbound licences and not CC0, so its check
        # is open: 1 of 4 records.
        for more in ({}, {"outbound_license": None}):
            with self.subTest(more=more):
                output = self.audit(licenses, self.ADAPT, **more)
                self.assert_outcome(output, "finding")
                self.assertEqual(output["conflicts"], mixed)
                self.assertEqual(
                    output["reasons"],
                    [
                        "share-alike: 1 of 4 records under CC BY-NC-SA 3.0 and "
                        "the records under the other share-alike licence fit no "
                        "single outbound licence",
                        "share-alike: 2 of 4 records under CC BY-SA 4.0 and the "
                        "records under the other share-alike licence fit no single "
                        "outbound licence",
                        self.NOT_DECLARED.format(1, 4),
                    ],
                )
        # An outbound licence that is not recognized leaves the same finding.
        output = self.audit(licenses, self.ADAPT, outbound_license="GPL-3.0")
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"][2:], ['outbound licence: "GPL-3.0" is not recognized']
        )
        self.assertEqual(output["conflicts"], mixed)
        # A recognized one is looked up in the chart, which names the records
        # that it does not fit.
        for out, name, count in [
            ("CC BY-SA 4.0", "CC BY-NC-SA 3.0", 1),
            ("CC BY-NC-SA 4.0", "CC BY-SA 4.0", 2),
        ]:
            with self.subTest(outbound=out):
                output = self.audit(licenses, self.ADAPT, outbound_license=out)
                self.assertEqual(
                    output["conflicts"],
                    [self.conflict("outbound-not-allowed", name, count)],
                )
        # Two versions of one licence are not two licences: the check is open.
        output = self.audit(["CC BY-SA 3.0", "CC BY-SA 4.0"], self.ADAPT)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(2, 2)])
        # Unmodified, or not shared, the two licences sit side by side. By
        # hand: a collection under CC BY-NC 4.0 takes every original.
        for use, more in [
            (self.COLLECT, {"outbound_license": "CC BY-NC 4.0"}),
            (self.PRIVATE, {}),
            ({**self.PRIVATE, "modify": True}, {}),
        ]:
            with self.subTest(use=use):
                self.assert_outcome(self.audit(licenses, use, **more), "pass")

    def test_finding_for_required_attribution_without_a_recordist(self):
        # By hand: attribution is due when the material is shared. Every one
        # of the 24 licences requires it and CC0 does not.
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            with self.subTest(name=name):
                rules = self.rules([name], self.COLLECT, recordist=None)
                self.assertEqual(rules, [] if kind == "PD" else ["missing-recordist"])
                # Not shared, no attribution is due.
                self.assertEqual(self.rules([name], self.PRIVATE, recordist=None), [])
        records = self.records(["CC BY 4.0", "CC BY 4.0", "CC BY 4.0", "CC0 1.0"])
        for number in (0, 2, 3):
            records[number]["recordist"] = None
        output = run(self.NAME, records=records, intended_use=self.COLLECT)
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["conflicts"], [self.conflict("missing-recordist", "CC BY 4.0", 2)]
        )
        self.assertEqual(
            output["reasons"],
            ["attribution: 2 of 4 records under CC BY 4.0 have no recordist to credit"],
        )
        # A record whose licence is not known is not known to need a name.
        output = self.audit([None], self.COLLECT, recordist=None)
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["conflicts"], [])

    def test_undetermined_for_a_null_licence(self):
        # By hand: no licence is never read as permission, whatever the use.
        # Two of the three records have none. The third is CC0 material, which
        # no use and no outbound licence conflicts with.
        for use in (self.PRIVATE, self.COLLECT, self.ADAPT):
            with self.subTest(use=use):
                output = self.audit(["CC0 1.0", None, None], use)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"], ["licence missing: 2 of 3 records: null"]
                )
                self.assertEqual(output["license_counts"], {"CC0 1.0": 1})
                self.assertEqual(output["unrecognized_records"], 2)
                self.assertEqual(output["conflicts"], [])
        for use in (self.PRIVATE, self.COLLECT):
            with self.subTest(use=use):
                output = self.audit(["CC BY 4.0", None, None], use)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"], ["licence missing: 2 of 3 records: null"]
                )
                self.assertEqual(output["license_counts"], {"CC BY 4.0": 1})
                self.assertEqual(output["unrecognized_records"], 2)
                self.assertEqual(output["conflicts"], [])
        output = self.audit([None])
        self.assert_outcome(output, "undetermined")
        self.assertEqual(output["license_counts"], {})
        self.assertEqual(output["unrecognized_records"], 1)

    def test_undetermined_for_an_unrecognized_string(self):
        # By hand: none of these is one of the 25 values whose deed was read.
        strings = [
            "All rights reserved",
            "GPL-3.0",
            "Creative Commons Attribution 4.0",
            # A licence without the letters CC, and one with more than a name.
            "BY-NC-SA 4.0",
            "CC BY-NC-SA 4.0 International",
            # Versions that were not read or do not exist.
            "CC BY-SA 1.0",
            "CC BY 5.0",
            "CC BY 4",
            "CC BY 4.0.1",
            "CC0 2.0",
            # Elements in an order or a mix that no licence has.
            "CC BY-SA-NC 4.0",
            "CC BY-ND-SA 4.0",
            "CC NC 4.0",
            # A ported licence, the Public Domain Mark, another site.
            "https://creativecommons.org/licenses/by/3.0/us/",
            "https://creativecommons.org/publicdomain/mark/1.0/",
            "https://example.org/licenses/by/4.0/",
            "https://creativecommons.org/licenses/by/4.0/extra",
            # An address without the two slashes, and one with a query string,
            # as the licence chooser of Creative Commons writes it.
            "creativecommons.org/licenses/by/4.0/",
            "https://creativecommons.org/licenses/by/4.0/?ref=chooser-v1",
            # A language is letters, in parts with one hyphen between them:
            # not hyphens alone, a hyphen at an end, two hyphens together, a
            # dot without a language, an underscore or a digit.
            "https://creativecommons.org/publicdomain/zero/1.0/deed.---",
            "https://creativecommons.org/publicdomain/zero/1.0/legalcode.-",
            "https://creativecommons.org/licenses/by/4.0/deed.",
            "https://creativecommons.org/licenses/by/4.0/deed.en-",
            "https://creativecommons.org/licenses/by/4.0/deed.en-/",
            "https://creativecommons.org/licenses/by/4.0/deed.-en",
            "https://creativecommons.org/licenses/by/4.0/deed.pt--br",
            "https://creativecommons.org/licenses/by/4.0/deed.en_GB",
            "https://creativecommons.org/licenses/by/4.0/legalcode.es-419",
            # Without a version too: the address is not that of a licence.
            "https://creativecommons.org/licenses/by-sa/deed.-",
        ]
        for string in strings:
            with self.subTest(string=string):
                output = self.audit([string, "CC BY 4.0"])
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    ["licence not recognized: 1 of 2 records: " + json.dumps(string)],
                )
                self.assertEqual(output["license_counts"], {"CC BY 4.0": 1})
                self.assertEqual(output["unrecognized_records"], 1)
        # Each string is named once, and the strings are in the order of
        # their code points, not in that of the records: G is before u.
        output = self.audit(["unknown", "CC BY 4.0", "GPL-3.0", "unknown"])
        self.assertEqual(
            output["reasons"],
            ['licence not recognized: 3 of 4 records: "GPL-3.0", "unknown"'],
        )
        self.assertEqual(output["unrecognized_records"], 3)
        # The outbound licence is read the same way: an address of CC0 with
        # hyphens for a language is not CC0, and the use is not checked.
        address = "https://creativecommons.org/publicdomain/zero/1.0/deed.---"
        output = self.audit(["CC BY 4.0"], self.ADAPT, outbound_license=address)
        reason = "outbound licence: " + json.dumps(address) + " is not recognized"
        self.assert_outcome(output, "undetermined", reason)
        self.assertEqual(output["conflicts"], [])

    def test_undetermined_for_a_string_without_a_version(self):
        # By hand: each names one of the six licences or CC0, and no version.
        for string in (
            "CC BY-NC-SA",
            "cc-by",
            "CC BY-ND",
            "CC0",
            "https://creativecommons.org/licenses/by-sa/",
            "//creativecommons.org/licenses/by-nc",
            "https://creativecommons.org/publicdomain/zero/",
        ):
            with self.subTest(string=string):
                output = self.audit(["CC BY 4.0", string, "CC BY 3.0"])
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    [
                        "licence without a version: 1 of 3 records: "
                        + json.dumps(string)
                    ],
                )
                self.assertEqual(
                    output["license_counts"], {"CC BY 3.0": 1, "CC BY 4.0": 1}
                )
                # The conditions of a licence without a version are not counted.
                self.assertFalse(output["conditions"]["non_commercial"])
                self.assertFalse(output["conditions"]["share_alike"])
        # One reason for each cause, in a fixed order. By hand: of the 6 records
        # two are null, one is not a Creative Commons licence and three have no
        # version, CC BY twice and CC BY-SA once. None is counted under a
        # licence, so all 6 are unrecognized.
        output = self.audit(["CC BY", None, "GPL-3.0", "CC BY-SA", None, "CC BY"])
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            [
                "licence missing: 2 of 6 records: null",
                'licence not recognized: 1 of 6 records: "GPL-3.0"',
                'licence without a version: 3 of 6 records: "CC BY", "CC BY-SA"',
            ],
        )
        self.assertEqual(output["license_counts"], {})
        self.assertEqual(output["unrecognized_records"], 6)

    def test_undetermined_for_a_combination_that_is_not_in_the_table(self):
        # By hand: an outbound licence that is not a recognized licence is in
        # neither table, for a modified set and for a collection.
        for out, problem in [
            ("GPL-3.0", "is not recognized"),
            ("Free Art License 1.3", "is not recognized"),
            ("CC BY-SA 1.0", "is not recognized"),
            ("CC BY-NC-SA", "is without a version"),
            ("https://creativecommons.org/licenses/by-sa/", "is without a version"),
        ]:
            for use in (self.ADAPT, self.COLLECT):
                with self.subTest(outbound=out, use=use):
                    output = self.audit(
                        ["CC BY 4.0", "CC BY-SA 4.0"], use, outbound_license=out
                    )
                    self.assert_outcome(output, "undetermined")
                    self.assertEqual(
                        output["reasons"],
                        [f"outbound licence: {json.dumps(out)} {problem}"],
                    )
            # Nothing is passed on, so the outbound licence is not looked up.
            with self.subTest(outbound=out, use="private"):
                output = self.audit(["CC BY 4.0"], outbound_license=out)
                self.assert_outcome(output, "pass")
        # The collection table has no column for a collection under CC0.
        for name in ("CC BY 4.0", "CC BY-NC-ND 3.0", "CC0 1.0"):
            with self.subTest(name=name):
                output = self.audit([name], self.COLLECT, outbound_license="CC0 1.0")
                self.assert_outcome(output, "undetermined")
                self.assertEqual(
                    output["reasons"],
                    ["outbound licence: a collection under CC0 1.0 is in no table"],
                )

    def test_undetermined_without_an_outbound_licence(self):
        # By hand, from the adapter's licence chart: a modified copy of
        # share-alike material must be shared under its own licence, CC0 is
        # not recommended for BY material, and the row PD is green throughout.
        # Without a declared licence the check is open for the two BY-NC-SA
        # records and the BY record, 3 of the 4, and not for the CC0 record.
        licenses = ["CC BY-NC-SA 4.0", "CC BY 4.0", "CC BY-NC-SA 2.5", "CC0 1.0"]
        counts = {
            "CC BY 4.0": 1,
            "CC BY-NC-SA 2.5": 1,
            "CC BY-NC-SA 4.0": 1,
            "CC0 1.0": 1,
        }
        # Absent and null mean the same.
        for more in ({}, {"outbound_license": None}):
            with self.subTest(more=more):
                output = self.audit(licenses, self.ADAPT, **more)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(3, 4)])
                self.assertEqual(output["conflicts"], [])
                # What could be computed is still returned.
                self.assertEqual(output["license_counts"], counts)
                self.assertTrue(output["conditions"]["share_alike"])
                # By hand, from the collection table: unmodified copies go into
                # a collection under any licence, but the NC originals not
                # into one under BY, BY-SA or BY-ND. Open for the two NC
                # records.
                output = self.audit(licenses, self.COLLECT, **more)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(2, 4)])
        # Declared, the same manifest passes.
        for use in (self.ADAPT, self.COLLECT):
            with self.subTest(use=use):
                output = self.audit(licenses, use, outbound_license="CC BY-NC-SA 4.0")
                self.assert_outcome(output, "pass")
        # Nothing is passed on, so no outbound licence is needed.
        for use in (self.PRIVATE, {**self.PRIVATE, "modify": True}):
            with self.subTest(use=use):
                self.assert_outcome(self.audit(licenses, use), "pass")
        # By hand: one BY-NC record. The chart marks CC BY 4.0 as permitted and
        # not recommended for a modified copy of it, and the collection table
        # closes a CC BY 4.0 collection to it. So the outcome hangs on the
        # outbound licence, and without one it is not a pass.
        for use, rule in [
            (self.ADAPT, "outbound-not-recommended"),
            (self.COLLECT, "commercial-collection"),
        ]:
            with self.subTest(use=use):
                output = self.audit(["CC BY-NC 4.0"], use)
                self.assert_outcome(output, "undetermined")
                self.assertEqual(output["reasons"], [self.NOT_DECLARED.format(1, 1)])
                rules = self.rules(["CC BY-NC 4.0"], use, outbound_license="CC BY 4.0")
                self.assertEqual(rules, [rule])
        # An outbound licence that is not recognized is named as that, and
        # the records are not counted a second time.
        output = self.audit(["CC BY-NC 4.0"], self.ADAPT, outbound_license="GPL-3.0")
        self.assertEqual(
            output["reasons"], ['outbound licence: "GPL-3.0" is not recognized']
        )

    def test_finding_takes_precedence_over_undetermined(self):
        # By hand: one NC record meets a commercial purpose, and one record has
        # no licence. The finding is named first.
        output = self.audit(
            [None, "CC BY-NC 4.0"], {**self.PRIVATE, "commercial": True}
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason("commercial-use", 1, 2, "CC BY-NC 4.0"),
                self.NO_LICENSE.format(1, 2),
            ],
        )
        self.assertEqual(output["unrecognized_records"], 1)
        # Every kind of open check next to two findings. By hand: the modified
        # set is sold, so the one NC record conflicts with that and the one ND
        # record with being shared in modified form. Of the 6 records one has
        # no licence, one a string that is not recognized and one no version.
        # No outbound licence is declared, which leaves the check open for the
        # share-alike record and for the NC record, 2 of the 6. The ND record
        # is a finding under any outbound licence.
        output = self.audit(
            ["CC BY-SA 4.0", "unknown", "CC BY-NC 3.0", None, "CC BY", "CC BY-ND 4.0"],
            {"commercial": True, "modify": True, "redistribute": True},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["reasons"],
            [
                self.reason("commercial-use", 1, 6, "CC BY-NC 3.0"),
                self.reason("modified-sharing", 1, 6, "CC BY-ND 4.0"),
                self.NO_LICENSE.format(1, 6),
                'licence not recognized: 1 of 6 records: "unknown"',
                'licence without a version: 1 of 6 records: "CC BY"',
                self.NOT_DECLARED.format(2, 6),
            ],
        )
        # One record can break several rules; they are listed licence by
        # licence, in the order of the names. By hand, with 1 record each: the
        # BY-NC record is sold, goes out under CC BY 4.0, which the chart
        # permits and does not recommend, and has no recordist. The BY-NC-ND
        # record is sold, is shared in modified form and has no recordist.
        records = self.records(["CC BY-NC-ND 3.0", "CC BY-NC 4.0"], None)
        use = {"commercial": True, "modify": True, "redistribute": True}
        output = run(
            self.NAME,
            records=records,
            intended_use={**use, "outbound_license": "CC BY 4.0"},
        )
        self.assert_outcome(output, "finding")
        self.assertEqual(
            output["conflicts"],
            [
                self.conflict("commercial-use", "CC BY-NC 4.0", 1),
                self.conflict("outbound-not-recommended", "CC BY-NC 4.0", 1),
                self.conflict("missing-recordist", "CC BY-NC 4.0", 1),
                self.conflict("commercial-use", "CC BY-NC-ND 3.0", 1),
                self.conflict("modified-sharing", "CC BY-NC-ND 3.0", 1),
                self.conflict("missing-recordist", "CC BY-NC-ND 3.0", 1),
            ],
        )

    def test_every_licence_and_use_against_an_independent_reading(self):
        # Independent calculation: expected_rules above works on the element
        # names and on the chart as it is on the page. Every licence is run
        # under every use and every outbound licence, one record at a time.
        analyze = load(self.NAME)
        cases = 0
        for kind, version in cc_licenses():
            name = cc_name(kind, version)
            for commercial, modify, share in product([False, True], repeat=3):
                for out in [None] + cc_licenses():
                    use = {
                        "commercial": commercial,
                        "modify": modify,
                        "redistribute": share,
                        "outbound_license": out and cc_name(*out),
                    }
                    output = analyze(
                        {"records": self.records([name]), "intended_use": use}
                    )
                    rules, open_checks = expected_rules(
                        kind, version, commercial, modify, share, out
                    )
                    got = [conflict["rule"] for conflict in output["conflicts"]]
                    self.assertEqual(got, rules, (name, use))
                    self.assertEqual(
                        len(output["reasons"]), len(rules) + open_checks, (name, use)
                    )
                    want = "undetermined" if open_checks else "pass"
                    self.assertEqual(
                        output["outcome"], "finding" if rules else want, (name, use)
                    )
                    self.assert_form(output)
                    cases += 1
        # 25 licences, 8 uses, 25 outbound licences and none.
        self.assertEqual(cases, 25 * 8 * 26)

    # The 25 characters with the property White_Space in PropList.txt of the
    # Unicode Character Database, and the four separators U+001C to U+001F
    # that Python counts as white space too.
    WHITE_SPACE = (
        "\t\n\x0b\x0c\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
        "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
    )
    SEPARATORS = "\x1c\x1d\x1e\x1f"
    # The 17 of the 25 that are spaces, of the General Category Zs in
    # DerivedGeneralCategory.txt: a name holds them inside it.
    SPACES = (
        " \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
        "\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
    )
    # A name and an address of each kind that the helper reads, in lower case.
    SPELLINGS = (
        "cc by-nc-sa 4.0",
        "cc-by-nd-2.5",
        "cc0 1.0",
        "https://www.creativecommons.org/licenses/by-sa/3.0/legalcode.zh-hans",
        "//creativecommons.org/publicdomain/zero/1.0/deed.en",
        # Korean: the one k of a spelling, which the Kelvin sign could stand for.
        "http://creativecommons.org/licenses/by/4.0/deed.ko",
    )

    def read(self, value):
        """Return what the helper reads a licence as: its name, or None."""
        if not hasattr(type(self), "reader"):
            reader = load(self.NAME).__globals__["read"]
            type(self).reader = staticmethod(reader)
        found, problem = self.reader(value)
        self.assertEqual(found is None, problem is not None)
        return found and found.name

    def test_white_space_in_a_licence(self):
        self.assertEqual(len(self.WHITE_SPACE), 25)
        spaces = self.WHITE_SPACE + self.SEPARATORS
        # Python has no other white space.
        every = (chr(point) for point in range(sys.maxunicode + 1))
        found = "".join(char for char in every if char.isspace())
        self.assertEqual(found, "".join(sorted(spaces)))
        # 17 of the 29 are spaces, which a name holds inside it. The other 12
        # are tabs, line ends and separators, and no part of a name.
        self.assertEqual(len(set(self.SPACES)), 17)
        self.assertLessEqual(set(self.SPACES), set(spaces))
        self.assertEqual({unicodedata.category(c) for c in self.SPACES}, {"Zs"})
        others = [char for char in spaces if char not in self.SPACES]
        self.assertEqual(len(others), 12)
        good = self.records(["CC BY 4.0"])[0]

        def nfc(text):
            return unicodedata.normalize("NFC", text)

        # By the Unicode Character Database the en quad and the em quad are
        # the en space and the em space in NFC, the form a name is read in.
        self.assertEqual(nfc("\u2000\u2001"), "\u2002\u2003")
        for space in self.SPACES:
            code = f"U+{ord(nfc(space)):04X}"
            # A licence is read by its look: a space of any kind, and any
            # number of them, where the spelling has one space. By hand, from
            # the spelling with one plain space at each of these places.
            for written, name in (
                (f"CC{space}BY-NC-SA{space}4.0", "CC BY-NC-SA 4.0"),
                (f"cc-by-nc-sa{space}{space}4.0", "CC BY-NC-SA 4.0"),
                (f"CC BY{space} 4.0", "CC BY 4.0"),
                (f"CC {space}{space} BY 4.0", "CC BY 4.0"),
                (f"CC0{space}1.0", "CC0 1.0"),
            ):
                with self.subTest(written=written):
                    self.assertEqual(self.read(nfc(written)), name)
                    output = self.audit([written, name])
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["license_counts"], {name: 2})
                    self.assertEqual(output["unrecognized_records"], 0)
                    # As the outbound licence of material under that licence:
                    # the row of each of the three is green under itself.
                    output = self.audit([name], self.ADAPT, outbound_license=written)
                    self.assert_outcome(output, "pass")
            # No space stands where the spelling has none: inside a version,
            # an address or the letters CC, or in place of a hyphen of the
            # code. That is text that names no licence, listed in its form.
            for written in (
                f"CC BY 4.{space}0",
                f"C{space}C BY 4.0",
                f"CC{space}0 1.0",
                f"CC BY-NC{space}SA 4.0",
                f"//creativecommons.org/licenses/{space}by/3.0/",
                f"//creativecommons.org/licenses/by/3.0/{space}deed.en",
                f"all{space}rights reserved",
            ):
                with self.subTest(written=written):
                    self.assertIsNone(self.read(nfc(written)))
                    output = self.audit([written, "CC BY 4.0"])
                    self.assert_outcome(output, "undetermined")
                    want = f'licence not recognized: 1 of 2 records: "{nfc(written)}"'
                    self.assertEqual(output["reasons"], [want])
                    output = self.audit(
                        ["CC BY 4.0"], self.ADAPT, outbound_license=written
                    )
                    want = f'outbound licence: "{nfc(written)}" is not recognized'
                    self.assertEqual(output["reasons"], [want])
            # A space at an end is no part of a name: malformed, for a record
            # and for the outbound licence. By hand: CC BY 4.0 is 9 characters
            # and the address 38, so the space is the first or the last of 10
            # or of 39.
            address = "//creativecommons.org/licenses/by/3.0/"
            self.assertEqual((len("CC BY 4.0"), len(address)), (9, 38))
            for written, place in (
                (f"CC BY 4.0{space}", "10 of 10"),
                (f"{space}CC BY 4.0", "1 of 10"),
                (f"{space}{address}", "1 of 39"),
                (f"{address}{space}", "39 of 39"),
                (space, "1 of 1"),
            ):
                wrong = f"character {place}, {code}, is no part of a name"
                wrong += " at an end of it"
                with self.subTest(written=written):
                    found = self.error([{**good, "license": written}])
                    self.assertEqual(found, f"records 1: license: {wrong}")
                    found = self.error([good], self.ADAPT, outbound_license=written)
                    self.assertEqual(found, f"outbound_license: {wrong}")
        # Any other white space is no part of a name, wherever it stands: the
        # helper does not make a space of it, so the input is malformed. The
        # error names its place, counted from 1, and its code point.
        for other in others:
            for written in (
                f"CC{other}BY-NC-SA{other}4.0",
                f"CC BY 4.0{other}",
                f"{other}CC BY 4.0",
                f"CC BY{other} 4.0",
                f"{other}//creativecommons.org/licenses/by/3.0/",
                f"all{other}rights reserved",
            ):
                place = f"{written.index(other) + 1} of {len(written)}"
                wrong = f"character {place}, U+{ord(other):04X}, is no part of a name"
                with self.subTest(written=written):
                    self.assertEqual(nfc(written), written)
                    found = self.error([{**good, "license": written}])
                    self.assertEqual(found, f"records 1: license: {wrong}")
                    found = self.error([good], self.ADAPT, outbound_license=written)
                    self.assertEqual(found, f"outbound_license: {wrong}")
        # By hand, for the plain space: one space or one hyphen stands after
        # the letters CC and before the version, and two spaces look like one.
        for written, name in (
            ("CC BY-NC-SA 4.0", "CC BY-NC-SA 4.0"),
            ("cc-by-nc-sa 4.0", "CC BY-NC-SA 4.0"),
            ("CC0 1.0", "CC0 1.0"),
            ("CC  BY 4.0", "CC BY 4.0"),
            ("CC BY  4.0", "CC BY 4.0"),
        ):
            self.assertEqual(self.read(written), name)
        for written in (
            "CC BY-NC SA 4.0",
            "C C BY 4.0",
            "CC BY 4. 0",
            "CC 0 1.0",
            "CC - BY 4.0",
            "//creativecommons.org/licenses/ by/3.0/",
            "//creativecommons.org/licenses/by/3.0/ deed.en",
        ):
            with self.subTest(written=written):
                self.assertIsNone(self.read(written))
                output = self.audit([written, "CC BY 4.0"])
                self.assert_outcome(output, "undetermined")
                want = f'licence not recognized: 1 of 2 records: "{written}"'
                self.assertEqual(output["reasons"], [want])
        # A character that shows nothing and is neither white space nor a
        # joiner is malformed too: zero-width space, word joiner, byte-order
        # mark, soft hyphen, Mongolian vowel separator.
        for hidden in "\u200b\u2060\ufeff\u00ad\u180e":
            self.assertFalse(hidden.isspace())
            for written in (
                f"CC{hidden}BY 4.0",
                f"CC BY 4.0{hidden}",
                f"CC {hidden}BY 4.0",
            ):
                place = f"{written.index(hidden) + 1} of {len(written)}"
                wrong = f"character {place}, U+{ord(hidden):04X}, is no part of a name"
                with self.subTest(written=written):
                    self.assertIsNone(self.read(written))
                    found = self.error(self.records([written, "CC BY 4.0"]))
                    self.assertEqual(found, f"records 1: license: {wrong}")

    def test_a_licence_is_written_in_ascii(self):
        # The spellings are read as their licences. By hand, from the name or
        # the address of each.
        names = "CC BY-NC-SA 4.0,CC BY-ND 2.5,CC0 1.0,CC BY-SA 3.0,CC0 1.0,CC BY 4.0"
        read = [self.read(text) for text in self.SPELLINGS]
        self.assertEqual(read, names.split(","))

        # Property: a spelling in which one or more characters are replaced
        # by a character outside ASCII that is neither white space nor a
        # joiner names no licence, whatever lower case, upper case, case
        # folding or a compatibility form (NFKC) makes of that character. A
        # space and a joiner are left out because a licence is read by its
        # look: test_a_licence_is_read_by_its_look. Every code point
        # that one of these turns into ASCII text is put in each place where
        # that text stands: the long s for s, a letter of full width, a
        # ligature, a digit of another script. The ASCII letters around it
        # are tried in capitals too.
        def capitals(text):
            return "".join(c.upper() if c.isascii() else c for c in text)

        tried = Counter()
        for point in range(128, sys.maxunicode + 1):
            char = chr(point)
            if char.isspace() or 0xD800 <= point <= 0xDFFF:
                continue
            compatible = unicodedata.normalize("NFKC", char)
            alike = {char.lower(), char.upper(), char.casefold(), compatible}
            alike |= {compatible.lower(), compatible.casefold()}
            if char.isdecimal():
                alike.add(str(unicodedata.decimal(char)))
            alike = sorted(text.lower() for text in alike if text.isascii())
            for ascii_text in alike:
                for spelling in self.SPELLINGS:
                    start = spelling.find(ascii_text)
                    while ascii_text and start >= 0:
                        end = start + len(ascii_text)
                        written = spelling[:start] + char + spelling[end:]
                        self.assertIsNone(self.read(written), ascii(written))
                        self.assertIsNone(self.read(capitals(written)))
                        tried[ascii_text] += 1
                        start = spelling.find(ascii_text, start + 1)
        # The long s (U+017F) folds to s, and s is in every spelling but one.
        self.assertIsNone(self.read("CC BY-NC-\u017fA 4.0"))
        self.assertIsNone(self.read("//creativecommon\u017f.org/licenses/by/4.0/"))
        self.assertGreater(tried["s"], 10)
        # The Kelvin sign (U+212A) is k in lower case, and k is in one
        # spelling, once.
        self.assertEqual("\u212a".lower(), "k")
        kelvin = "http://creativecommons.org/licenses/by/4.0/deed.\u212ao"
        self.assertIsNone(self.read(kelvin))
        self.assertIsNone(self.read(kelvin.upper()))
        self.assertGreater(tried["k"], 0)
        self.assertGreater(tried["4"], 50)
        self.assertGreater(sum(tried.values()), 5000)
        # A character outside ASCII that is put in at any place, or that
        # replaces any character, does the same: 20000 seeded draws.
        rng = random.Random(81)
        draws = 0
        while draws < 20000:
            char = chr(rng.randrange(128, sys.maxunicode + 1))
            if char.isspace() or 0xD800 <= ord(char) <= 0xDFFF:
                continue
            if char in "\u200c\u200d":  # A joiner is no part of the look.
                continue
            spelling = rng.choice(self.SPELLINGS)
            place = rng.randrange(len(spelling) + 1)
            keep = place + rng.randrange(2)
            written = spelling[:place] + char + spelling[keep:]
            self.assertIsNone(self.read(written), ascii(written))
            draws += 1
        # Through the whole helper: the record is counted as unrecognized and
        # its licence is listed, and it is no outbound licence either.
        written = "CC BY-NC-\u017fA 4.0"
        output = self.audit([written, "CC BY 4.0"])
        self.assert_outcome(output, "undetermined")
        self.assertEqual(
            output["reasons"],
            ['licence not recognized: 1 of 2 records: "CC BY-NC-\u017fA 4.0"'],
        )
        output = self.audit(["CC BY-NC-SA 4.0"], self.ADAPT, outbound_license=written)
        self.assert_outcome(output, "undetermined")
        self.assertIn("is not recognized", output["reasons"][0])
        # The look of a licence does not make it one either: with two spaces
        # and a joiner the long s still is no s.
        for written in ("CC  BY-NC-\u017fA 4.0", "CC BY-NC-\u200c\u017fA\u00a04.0"):
            self.assertIsNone(self.read(written))
            output = self.audit([written, "CC BY 4.0"])
            self.assert_outcome(output, "undetermined")
            want = f'licence not recognized: 1 of 2 records: "{written}"'
            self.assertEqual(output["reasons"], [want])

    def test_text_with_a_character_that_is_no_part_of_a_name_is_malformed(self):
        # A zero-width space, a byte-order mark, a word joiner, a soft hyphen,
        # a line separator, a tab, marks of direction and a control character
        # print nothing and are no part of a name. A licence, a recordist or
        # an identifier of them is malformed, and so is one that holds one of
        # them at any place. A recordist of them would otherwise count as a
        # name to credit. Three more print nothing although Python calls them
        # printable: a variation selector, the grapheme joiner and the Hangul
        # filler. The error is that of fault_text() of
        # tests/test_input_checks.py, the second writing of the rule.
        good = self.records(["CC BY 4.0"])[0]
        hiddens = ("\u200b", "\ufeff", "\u2060", "\u00ad", "\u2028", "\t", "\x00")
        hiddens += ("\u200b\t\u00a0", "\u200e\u200f", "\x1c")
        unseen = ("\ufe0f", "\u034f", "\u3164")
        for hidden in hiddens:
            self.assertFalse(any(c.isprintable() and c != " " for c in hidden))
        for hidden in unseen:
            self.assertTrue(hidden.isprintable())
        for hidden in hiddens + unseen:
            for text in (hidden, hidden + "A", "A" + hidden, "A" + hidden + "B"):
                for key in ("id", "license", "recordist"):
                    with self.subTest(key=key, text=text):
                        wrong = fault_text(f"records 1: {key}", text)
                        self.assertFalse(wrong.endswith("at an end of it"))
                        found = self.error([{**good, key: text}], self.COLLECT)
                        self.assertEqual(found, wrong)
                with self.subTest(outbound=text):
                    wrong = fault_text("outbound_license", text)
                    found = self.error([good], self.ADAPT, outbound_license=text)
                    self.assertEqual(found, wrong)
        # By hand, one of them: the zero-width space is the second of three.
        wrong = "records 1: license: character 2 of 3, U+200B, is no part of a name"
        self.assertEqual(self.error([{**good, "license": "A\u200bB"}]), wrong)
        # A space of any kind and a joiner print nothing either, and are part
        # of a name inside it only. Alone or at an end of a text they are
        # malformed, with the words "at an end of it".
        insides = ("\u00a0", "\u3000", " ", "\u200c", "\u200d", "\u00a0\u200d ")
        for inside in insides:
            for text in (inside, inside + "A", "A" + inside):
                for key in ("id", "license", "recordist"):
                    with self.subTest(key=key, text=text):
                        wrong = fault_text(f"records 1: {key}", text)
                        self.assertTrue(wrong.endswith(" at an end of it"))
                        found = self.error([{**good, key: text}], self.COLLECT)
                        self.assertEqual(found, wrong)
                with self.subTest(outbound=text):
                    wrong = fault_text("outbound_license", text)
                    found = self.error([good], self.ADAPT, outbound_license=text)
                    self.assertEqual(found, wrong)
            # Between two letters it is part of a name. By hand: as a
            # recordist the name is one to credit, so shared material under
            # CC BY has what it needs; as an identifier it is one; as a
            # licence it names none and is listed as it is written.
            text = "A" + inside + "B"
            with self.subTest(name=text):
                output = self.audit(["CC BY 4.0"], self.COLLECT, recordist=text)
                self.assert_outcome(output, "pass")
                rows = [{**good, "id": text}, {**good, "id": "zz"}]
                output = run(self.NAME, records=rows, intended_use=self.PRIVATE)
                self.assert_outcome(output, "pass")
                self.assertEqual(output["license_counts"], {"CC BY 4.0": 2})
                output = self.audit([text, "CC BY 4.0"])
                want = f'licence not recognized: 1 of 2 records: "{text}"'
                self.assertEqual(output["reasons"], [want])
        # By hand, two of them: a no-break space after the name, and a joiner
        # before it.
        wrong = "character 12 of 12, U+00A0, is no part of a name at an end of it"
        found = self.error([{**good, "recordist": "A. Invented\u00a0"}])
        self.assertEqual(found, f"records 1: recordist: {wrong}")
        wrong = "character 1 of 6, U+200C, is no part of a name at an end of it"
        found = self.error([{**good, "id": "\u200cIBA-1"}])
        self.assertEqual(found, f"records 1: id: {wrong}")

    def test_identifiers_that_are_the_same(self):
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.PRIVATE)

        def audit(*idents):
            rows = [{**good, "id": ident} for ident in idents]
            return run(self.NAME, records=rows, intended_use=use)

        # By the Unicode Character Database: U+00E3 is the letter a followed
        # by the combining tilde U+0303, so the two texts are one identifier.
        composed, decomposed = "IBA-S\u00e3o-1", "IBA-Sa\u0303o-1"
        self.assertEqual(unicodedata.normalize("NFC", decomposed), composed)
        for first, second in ((composed, decomposed), (decomposed, composed)):
            with self.assertRaisesRegex(ValueError, "records 2: id .* listed twice"):
                audit(first, second)
        # U+212B, the angstrom sign, is the letter U+00C5 in NFC.
        with self.assertRaisesRegex(ValueError, "listed twice"):
            audit("\u212b-1", "\u00c5-1")
        # Everything else that is a name is another identifier: a capital,
        # a space between two words, an accent, a letter of full width, a
        # number against its digits. No two of these have one look.
        idents = ["IBA-1", "iba-1", "IBA 1", "IBA1", "IB\u00c1-1"]
        idents += ["IBA-\uff11", 1, "1", "01", 0, "0"]
        output = audit(*idents)
        self.assert_outcome(output, "pass")
        # By hand: eleven rows under CC BY 4.0.
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 11})
        # A space or a line end at an end, or a tab, does not make another
        # identifier: the row is malformed, beside IBA-1 or alone. By hand:
        # IBA-1 is 5 characters.
        at_end = "is no part of a name at an end of it"
        for ident, wrong in (
            ("IBA-1 ", f"character 6 of 6, U+0020, {at_end}"),
            (" IBA-1", f"character 1 of 6, U+0020, {at_end}"),
            ("IBA-1\u00a0", f"character 6 of 6, U+00A0, {at_end}"),
            ("IBA-1\n", "character 6 of 6, U+000A, is no part of a name"),
            ("IBA\t1", "character 4 of 5, U+0009, is no part of a name"),
        ):
            with self.subTest(ident=ident):
                with self.assertRaises(ValueError) as caught:
                    audit("IBA-1", ident)
                self.assertEqual(str(caught.exception), f"records 2: id: {wrong}")
                with self.assertRaises(ValueError) as caught:
                    audit(ident)
                self.assertEqual(str(caught.exception), f"records 1: id: {wrong}")
        # A no-break space inside it is part of an identifier. It is another
        # one than IBA-1, where a hyphen stands. Beside IBA 1 it is refused:
        # test_two_identifiers_with_one_look_are_refused_together.
        output = audit("IBA-1", "IBA\u00a01")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 2})
        # The message names the identifier in its form: a whole number as
        # it is, and text in NFC.
        with self.assertRaisesRegex(ValueError, 'records 2: id "IBA-S\u00e3o-1" is'):
            audit(composed, decomposed)
        self.assert_command_rejects(
            {"records": [{**good, "id": 7}, {**good, "id": 7}], "intended_use": use},
            "records 2: id 7 is listed twice",
        )

    def test_two_identifiers_with_one_look_are_refused_together(self):
        # Two identifiers that differ only in joiners or in spaces look the
        # same in a manifest, so the helper takes them neither for two
        # recordings nor for one: the input is malformed, and the error shows
        # both, the one that is first by its code points first, with what
        # does not show as an escape. By hand: a space, U+0020, is before
        # every digit, letter and other space, and a joiner after every
        # letter of these names; the en quad U+2000 is the en space U+2002
        # in NFC.
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.PRIVATE)

        def audit(*idents):
            rows = [{**good, "id": ident} for ident in idents]
            return run(self.NAME, records=rows, intended_use=use)

        def error(*idents):
            return self.error([{**good, "id": ident} for ident in idents])

        word = REAL_NAMES["a Persian word with U+200C"]
        self.assertEqual(word, "\u0645\u06cc\u200c\u062e\u0648\u0627\u0646\u062f")
        bare = "\u0645\u06cc\u062e\u0648\u0627\u0646\u062f"
        escaped = "\u0645\u06cc\\u200c\u062e\u0648\u0627\u0646\u062f"
        pairs = (
            ("IBA 1", "IBA  1", "id 'IBA  1' and 'IBA 1'"),
            ("IBA 1", "IBA\u00a01", "id 'IBA 1' and 'IBA\\xa01'"),
            ("IBA 1", "IBA\u30001", "id 'IBA 1' and 'IBA\\u30001'"),
            ("IBA\u20001", "IBA 1", "id 'IBA 1' and 'IBA\\u20021'"),
            ("IBA-1", "IBA\u200c-1", "id 'IBA-1' and 'IBA\\u200c-1'"),
            ("IBA-1", "IB\u200dA-1", "id 'IBA-1' and 'IB\\u200dA-1'"),
            ("IB\u200cA-1", "IB\u200dA-1", "id 'IB\\u200cA-1' and 'IB\\u200dA-1'"),
            ("rec  01.wav", "rec 01.wav", "id 'rec  01.wav' and 'rec 01.wav'"),
            (word, bare, f"id '{bare}' and '{escaped}'"),
            # A joiner between a letter and its accent keeps the two apart in
            # NFC. Without it they are the one letter U+00E9, and e is before
            # that letter.
            ("Jos\u00e9", "Jose\u200d\u0301", "id 'Jose\\u200d\u0301' and 'Jos\u00e9'"),
        )
        for one, other, shown in pairs:
            wrong = f"{shown} differ only in spaces or joiners"
            with self.subTest(one=one, other=other):
                self.assertNotEqual(one, other)
                self.assertEqual(look_of(one), look_of(other))
                # In either order of the records, and with records between.
                self.assertEqual(error(one, other), wrong)
                self.assertEqual(error(other, one), wrong)
                self.assertEqual(error("zz", one, "A", other, 1), wrong)
                self.assertEqual(error(other, 1, "zz", one, "A"), wrong)
                # Each alone is an identifier. By hand: two rows, CC BY 4.0.
                for ident in (one, other):
                    output = audit(ident, "zz")
                    self.assert_outcome(output, "pass")
                    self.assertEqual(output["license_counts"], {"CC BY 4.0": 2})
        # Three of one look are refused as well.
        found = error("IBA 1", "IBA\u00a01", "IBA  1")
        self.assertTrue(found.endswith(" differ only in spaces or joiners"), found)
        self.assertTrue(found.startswith("id '"), found)
        # The same identifier twice is listed twice, and the row says so.
        wrong = 'records 2: id "IBA  1" is listed twice'
        self.assertEqual(error("IBA  1", "IBA  1"), wrong)
        # Identifiers that differ in what shows are other identifiers,
        # whatever their spaces: a letter, a capital, a digit, a hyphen for a
        # space, and a space where the other has none. By hand: seven rows.
        idents = ["IBA 1", "IBB  1", "iba\u00a01", "IBA 2", "IBA-1", "IBA1", "I BA 1"]
        self.assertEqual(len({look_of(ident) for ident in idents}), 7)
        output = audit(*idents)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 7})
        # A whole number has no look: 1 beside the text "1" is another one.
        # By hand: four rows, and the looks of the two texts are 1 and 11.
        output = audit(1, "1", 11, "1\u200c1")
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 4})
        # Recordists are not told apart by the helper, so two of one look
        # are not refused. By hand: two rows with a recordist each.
        rows = [
            {**good, "id": "IBA-1", "recordist": "A. Invented"},
            {**good, "id": "IBA-2", "recordist": "A.  Invented"},
        ]
        output = run(self.NAME, records=rows, intended_use=dict(self.COLLECT))
        self.assert_outcome(output, "pass")
        # The command reports the pair in the same words.
        rows = [{**good, "id": "IBA 1"}, {**good, "id": "IBA\u00a01"}]
        wrong = "id 'IBA 1' and 'IBA\\xa01' differ only in spaces or joiners"
        self.assert_command_rejects(
            {"records": rows, "intended_use": use}, f"Input error: {wrong}\n"
        )

    def test_an_identifier_written_as_a_float_is_the_whole_number(self):
        # docs/skill-contract.md, "Numeric ranges": a whole number may be
        # written with a decimal point or an exponent, as pandas writes a
        # column of whole numbers that also holds a null. 7.0 is the
        # identifier 7, and an error names it as the whole number.
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.PRIVATE)

        def error(*idents):
            return self.error([{**good, "id": ident} for ident in idents])

        for first, second, shown in (
            (7, 7.0, "7"),
            (7.0, 7, "7"),
            (7.0, 7.0, "7"),
            (0, 0.0, "0"),
            (0, -0.0, "0"),
            (0.0, -0.0, "0"),
            (2000, 2e3, "2000"),
            (10**15, 1e15, "1000000000000000"),
        ):
            with self.subTest(first=first, second=second):
                wrong = f"records 2: id {shown} is listed twice"
                self.assertEqual(error(first, second), wrong)
        # Beside text it is another identifier, as the whole number 7 is. By
        # hand: six rows under CC BY 4.0, each with an identifier of its own.
        rows = [{**good, "id": ident} for ident in (7.0, "7", "7.0", 0.0, "0", 1e15)]
        output = run(self.NAME, records=rows, intended_use=use)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 6})
        # A float that is no whole number from 0 to 1e15 is malformed: a
        # fraction, a negative number, a number beyond the range, and what
        # is no number. By hand: 1e15 + 1 and 999999999999999.875 are exact
        # in a float.
        wrong = "records 1: id as a whole number must be from 0 to 1e15"
        bad = (1.5, 0.5, -0.5, -1.0, 1e16, 1e15 + 1, 999999999999999.875, 1e300)
        bad += (float("nan"), float("inf"), -float("inf"))
        for ident in bad:
            with self.subTest(id=ident):
                self.assertEqual(error(ident), wrong)
        # true is no whole number either, and no text.
        wrong = "records 1: id must be text of 1 to 1000 characters"
        for ident in (True, False):
            self.assertEqual(error(ident), wrong)
        # Through the command, as JSON writes them: 7.0 and 1e3.
        for first, second, shown in (("7", "7.0", "7"), ("1000", "1e3", "1000")):
            text = (
                '{"records": [{"id": %s, "license": null, "recordist": null}, '
                '{"id": %s, "license": null, "recordist": null}], "intended_use": '
                '{"commercial": false, "modify": false, "redistribute": false}}'
            ) % (first, second)
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder) / "input.json"
                file.write_text(text, encoding="utf-8")
                result = command(self.NAME, str(file))
            self.assertEqual(result.stdout, "")
            wrong = f"Input error: records 2: id {shown} is listed twice\n"
            self.assertEqual(result.stderr, wrong)

    def test_range_of_a_whole_number_identifier(self):
        # The range that SKILL.md states: a whole number from 0 to 1e15.
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.PRIVATE)
        rows = [{**good, "id": ident} for ident in (0, 1, 694038, 10**15 - 1, 10**15)]
        output = run(self.NAME, records=rows, intended_use=use)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 5})
        for ident in (-1, 10**15 + 1, -(10**15), 2**63, 10**400, -(10**400)):
            with self.subTest(id=ident):
                with self.assertRaisesRegex(ValueError, "from 0 to 1e15"):
                    run(self.NAME, records=[{**good, "id": ident}], intended_use=use)
        # The command reports it without a traceback. JSON holds a whole
        # number of any length.
        self.assert_command_rejects(
            {"records": [{**good, "id": 10**400}], "intended_use": use},
            "records 1: id as a whole number must be from 0 to 1e15",
        )

    def test_output_in_every_order_of_the_records(self):
        # Property: the whole output is the same for every order of the
        # records. Six records: two licences with a conflict, one of them
        # twice and once without a recordist, a null licence and two strings
        # that are not recognized. All 720 orders are run.
        analyze = module(self.NAME)["analyze"]
        rows = self.records(
            ["CC BY-NC 4.0", "CC BY-ND 3.0", "CC BY-NC 4.0", None, "zzz", "GPL-3.0"]
        )
        rows[2]["recordist"] = None
        use = {"commercial": True, "modify": True, "redistribute": True}
        first = analyze({"records": rows, "intended_use": use})
        self.assert_outcome(first, "finding")
        # By hand: commercial use of the 2 NC records, a modified copy of the
        # ND record, and one BY-NC record with no name to credit. No outbound
        # licence is declared, which leaves the 2 BY-NC records unchecked.
        self.assertEqual(
            [(c["rule"], c["license"], c["records"]) for c in first["conflicts"]],
            [
                ("commercial-use", "CC BY-NC 4.0", 2),
                ("missing-recordist", "CC BY-NC 4.0", 1),
                ("modified-sharing", "CC BY-ND 3.0", 1),
            ],
        )
        self.assertEqual(
            first["reasons"][3:],
            [
                "licence missing: 1 of 6 records: null",
                'licence not recognized: 2 of 6 records: "GPL-3.0", "zzz"',
                self.NOT_DECLARED.format(2, 6),
            ],
        )
        for order in permutations(rows):
            output = analyze({"records": list(order), "intended_use": use})
            self.assertEqual(output, first)
        # A row that is malformed is malformed wherever it stands, and so is
        # an identifier that two rows share, wherever the two are.
        for bad in ({**rows[0], "id": ""}, {**rows[0], "license": 4}, rows[4]):
            for place in range(len(rows) + 1):
                with self.subTest(place=place, bad=bad):
                    with self.assertRaises(ValueError):
                        listed = rows[:place] + [bad] + rows[place:]
                        analyze({"records": listed, "intended_use": use})

    def test_generated_manifests_in_random_orders(self):
        # Property, on 60 invented manifests in 6 random orders each: the
        # whole output is the same in every order.
        analyze = module(self.NAME)["analyze"]
        rng = random.Random(82)
        pool = [cc_name(*licence) for licence in cc_licenses()]
        pool += [None, "GPL-3.0", "CC BY", "all rights reserved", "cc by 4.0"]
        for _ in range(60):
            rows = self.records([rng.choice(pool) for _ in range(rng.randint(1, 12))])
            for row in rows:
                row["recordist"] = rng.choice(["A. Invented", None])
            use = {key: rng.random() < 0.5 for key in self.PRIVATE}
            out = rng.choice([None, None, "CC BY-SA 4.0", "CC0 1.0", "CC BY-NC 3.0"])
            use["outbound_license"] = out
            first = analyze({"records": rows, "intended_use": use})
            for _ in range(6):
                rng.shuffle(rows)
                again = analyze({"records": rows, "intended_use": use})
                self.assertEqual(again, first, (rows, use))

    def test_longest_text_that_is_no_licence(self):
        # A licence is a name of 1000 characters at most. Texts of that
        # length that each pattern reads to the end before it fails, because
        # they end in a character or a part that no licence has, are read as
        # no licence, and one character more is malformed. By hand: 2 records,
        # of which the one under CC BY 4.0 is recognized.
        texts = {
            "language": "//creativecommons.org/licenses/by/4.0/deed." + "a-" * 478,
            "elements": "cc by" + "-a" * 497 + "!",
            "code": "//creativecommons.org/licenses/" + "a-" * 484 + "!",
            "versions": "cc by 4" + ".0" * 496 + "!",
        }
        for label, text in texts.items():
            with self.subTest(label):
                self.assertLessEqual(len(text), 1000)
                text = text.rjust(1000, "/" if text[0] == "/" else "c")
                output = self.audit([text, "CC BY 4.0"])
                self.assertEqual(output["unrecognized_records"], 1)
                want = f'licence not recognized: 1 of 2 records: "{text}"'
                self.assertEqual(output["reasons"], [want])
                with self.assertRaisesRegex(ValueError, "records 1: license must"):
                    self.audit([text + "a", "CC BY 4.0"])
        # A licence with a language of many parts is still one: by the
        # pattern of an address, a language is letters in parts with a hyphen
        # between them.
        address = "//creativecommons.org/licenses/by/4.0/deed.a" + "-a" * 478
        self.assertEqual(len(address), 1000)
        self.assertEqual(self.audit([address])["license_counts"], {"CC BY 4.0": 1})

    def test_names_have_one_form_on_generated_texts(self):
        # docs/skill-contract.md, "Text", by property: 300 generated texts,
        # each as it was drawn, in NFC and in NFD, as each of the four names
        # the helper reads. is_name() of tests/test_input_checks.py says from
        # the Unicode category of each character whether the NFC text is a
        # name; the helper is not asked. None of the texts is a licence: the
        # letters they are drawn from hold no digit for a version.
        nfc, nfd = (
            lambda text, kind=kind: unicodedata.normalize(kind, text)
            for kind in ("NFC", "NFD")
        )
        analyze = module(self.NAME)["analyze"]
        texts = generated_texts(300, seed=83) + ["a" * 1000, "a" * 1001]
        texts += ["e\u0301" * 1000, "e\u0301" * 1001]  # 1000 and 1001 long in NFC.
        good = self.records(["CC BY 4.0"])[0]
        names = refused = 0
        for text in texts:
            name = nfc(text)
            spellings = (text, name, nfd(text))
            shown = json.dumps(name, ensure_ascii=False)
            # A licence without a version, by its look.
            if look_of(name).lower() in ("cc by", "cc-by"):
                continue
            if not is_name(name):
                refused += 1
                # What is wrong, from the second writing of the rule: the
                # length of the NFC text, or its first character that is no
                # part of a name.
                long = not 0 < len(name) <= 1000
                for spelling in spellings:
                    for key in (*("id", "license", "recordist"), "outbound_license"):
                        what = key if key[0] == "o" else f"records 1: {key}"
                        wrong = f"{what} must be text of 1 to 1000 characters"
                        wrong = wrong if long else fault_text(what, name)
                        with self.subTest(key=key, refused=spelling[:20]):
                            if key[0] == "o":
                                more = {"outbound_license": spelling}
                                found = self.error([good], self.ADAPT, **more)
                            else:
                                found = self.error([{**good, key: spelling}])
                            self.assertEqual(found, wrong)
                continue
            names += 1
            with self.subTest(name=name[:20], length=len(name)):
                # As a licence, by hand: the three spellings are one text
                # that names no licence, so 3 of the 4 records are not
                # recognized and the reason lists the NFC text once.
                output = self.audit([*spellings, "CC0 1.0"])
                want = f"licence not recognized: 3 of 4 records: {shown}"
                self.assertEqual(output["reasons"], [want])
                self.assertEqual(output["unrecognized_records"], 3)
                self.assertEqual(output["license_counts"], {"CC0 1.0": 1})
                for spelling in spellings:
                    # As the outbound licence it is named in NFC.
                    output = self.audit(
                        ["CC BY 4.0"], self.ADAPT, outbound_license=spelling
                    )
                    want = f"outbound licence: {shown} is not recognized"
                    self.assertEqual(output["reasons"], [want])
                    # As a recordist it is a name to credit: shared material
                    # under CC BY needs one, and has it.
                    output = self.audit(["CC BY 4.0"], self.COLLECT, recordist=spelling)
                    self.assert_outcome(output, "pass")
                    # As an identifier it is the identifier in NFC, so the
                    # row beside it has the same one.
                    rows = [{**good, "id": spelling}, {**good, "id": name}]
                    with self.assertRaises(ValueError) as caught:
                        analyze({"records": rows, "intended_use": dict(self.PRIVATE)})
                    wrong = f"records 2: id {shown} is listed twice"
                    self.assertEqual(str(caught.exception), wrong)
        # Both kinds were drawn.
        self.assertGreater(names, 100)
        self.assertGreater(refused, 80)

    def test_names_as_they_are_really_written(self):
        # REAL_NAMES of tests/test_input_checks.py holds the names of the
        # last review, which the helper refused: a Persian word and a Windows
        # path with the non-joiner U+200C, a Sinhala file name with the
        # joiner U+200D, a Japanese one with the ideographic space U+3000 and
        # a file name with two spaces. Each is a name.
        self.assertEqual(len(REAL_NAMES), 5)
        held = "".join(REAL_NAMES.values())
        for part in ("\u200c", "\u200d", "\u3000", "  ", "\\"):
            self.assertIn(part, held)
        analyze = module(self.NAME)["analyze"]
        # The output of the worked example, which test_worked_example derives.
        want = example_output(self.NAME)
        nd = (
            "no-derivatives: 1 of 6 records under CC BY-NC-ND 4.0 may not be "
            "shared in modified form"
        )
        self.assertEqual(want["reasons"], [nd])
        self.assertEqual(want["license_counts"]["CC BY 4.0"], 2)
        for label, name in REAL_NAMES.items():
            self.assertEqual(unicodedata.normalize("NFC", name), name)
            shown = self.quoted(name)
            # By hand: the output holds no identifier and no recordist, so
            # with the name as the identifier of a record, as its recordist
            # or as the recordist of every record it is the output of the
            # worked example.
            with self.subTest(label, key="id"):
                data = self.case()
                data["records"][0]["id"] = name
                self.assertEqual(analyze(data), want)
                # It is an identifier like any other: the same one twice.
                data["records"][5]["id"] = name
                wrong = f"records 6: id {shown} is listed twice"
                self.assertEqual(
                    self.error(data["records"], data["intended_use"]), wrong
                )
            with self.subTest(label, key="recordist"):
                data = self.case()
                data["records"][0]["recordist"] = name
                self.assertEqual(analyze(data), want)
                for row in data["records"]:
                    row["recordist"] = name
                self.assertEqual(analyze(data), want)
                # It is a name to credit: shared material under CC BY needs
                # one. With it the record passes, and without it does not.
                output = self.audit(["CC BY 4.0"], self.COLLECT, recordist=name)
                self.assert_outcome(output, "pass")
                rules = self.rules(["CC BY 4.0"], self.COLLECT, recordist=None)
                self.assertEqual(rules, ["missing-recordist"])
            # As the licence of IBA-101 it names no licence. By hand: one of
            # the two records under CC BY 4.0 is no longer counted there, the
            # conflict of IBA-105 stays, and one more reason lists the text
            # as it is written, in quotes as JSON writes it.
            with self.subTest(label, key="license"):
                data = self.case()
                data["records"][0]["license"] = name
                listed = f"licence not recognized: 1 of 6 records: {shown}"
                changed = {
                    **want,
                    "reasons": [nd, listed],
                    "license_counts": {**want["license_counts"], "CC BY 4.0": 1},
                    "unrecognized_records": 1,
                }
                output = analyze(data)
                self.assert_form(output)
                self.assertEqual(output, changed)
            # As the outbound licence it names none either. By hand: the
            # conflict of IBA-105 needs no outbound licence and stays, and
            # the last reason says that the outbound licence is not known.
            with self.subTest(label, key="outbound_license"):
                data = self.case()
                data["intended_use"]["outbound_license"] = name
                unknown = f"outbound licence: {shown} is not recognized"
                output = analyze(data)
                self.assert_form(output)
                self.assertEqual(output, {**want, "reasons": [nd, unknown]})
        # By hand, two of them as a reason shows them: the joiner is written
        # as it is, and each backslash of the path twice.
        word = REAL_NAMES["a Persian word with U+200C"]
        self.assertEqual(self.quoted(word), '"' + word + '"')
        path = REAL_NAMES["a Windows path with a Persian folder"]
        self.assertEqual(self.quoted(path).count("\\\\"), 4)
        self.assertEqual(self.quoted(path).replace("\\\\", "\\"), '"' + path + '"')
        # Through the command, from a file as a program on Windows writes it:
        # in UTF-8, the letters as they are, and a byte order mark first. The
        # five names are identifiers and recordists of the worked example.
        data = self.case()
        for row, name in zip(data["records"], REAL_NAMES.values()):
            row["id"] = row["recordist"] = name
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            text = json.dumps(data, ensure_ascii=False)
            file.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
            result = command(self.NAME, str(file))
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), want)

    def test_a_licence_is_read_by_its_look(self):
        # A licence is read by its look: without the joiners U+200C and
        # U+200D, and with each run of spaces as one space. For each of the
        # six licences in version 4.0 and for CC0 1.0, spellings with two and
        # three spaces, a no-break space, an ideographic space, three kinds
        # of space together and a joiner at five places are that licence, as
        # an abbreviation, with hyphens and as an address. Each has the look
        # of the plain spelling: look_of() of tests/test_input_checks.py says
        # so from the Unicode category of each character.
        analyze = module(self.NAME)["analyze"]

        def nfc(text):
            return unicodedata.normalize("NFC", text)

        def output_of(licence, flags, outbound):
            use = dict(zip(("commercial", "modify", "redistribute"), flags))
            use["outbound_license"] = outbound
            return analyze({"records": self.records([licence]), "intended_use": use})

        tried = 0
        for kind, version in [*product(list(CC_CHART)[1:], ["4.0"]), ("PD", "1.0")]:
            plain = cc_name(kind, version)
            code = "publicdomain/zero" if kind == "PD" else f"licenses/{kind.lower()}"
            address = f"https://creativecommons.org/{code}/{version}/"
            hyphens = plain.replace(" ", "-")
            first, last = plain.index(" "), plain.rindex(" ")
            written = {
                plain.replace(" ", "  "): plain,
                plain[:last] + "   " + plain[last + 1 :]: plain,
                plain.replace(" ", "\u00a0"): plain,
                plain[:first] + "\u3000" + plain[first + 1 :]: plain,
                plain[:last] + " \u2003\u00a0" + plain[last + 1 :]: plain,
                plain[:1] + "\u200d" + plain[1:]: plain,
                plain[:-2] + "\u200c" + plain[-2:]: plain,
                plain[:first] + "\u200c \u200d" + plain[first + 1 :]: plain,
                plain[:first] + " \u200d " + plain[first + 1 :]: plain,
                hyphens[:2] + "\u200d" + hyphens[2:]: hyphens,
                address[:16] + "\u200d" + address[16:]: address,
                address[:-1] + "\u200c/": address,
            }
            self.assertEqual(len(written), 12)
            for text, look in written.items():
                self.assertEqual(nfc(text), text)
                self.assertNotEqual(text, look)
                self.assertEqual(look_of(text), look)
            # What the licence gives, apart from the helper: its conditions
            # are the elements of its name, and expected_rules() above reads
            # its rules from the chart of the FAQ.
            elements = set() if kind == "PD" else set(kind.split("-"))
            conditions = {
                "attribution": "BY" in elements,
                "non_commercial": "NC" in elements,
                "no_derivatives": "ND" in elements,
                "share_alike": "SA" in elements,
            }
            for flags in product([False, True], repeat=3):
                for out in (None, (kind, version)):
                    rules, open_checks = expected_rules(kind, version, *flags, out)
                    declared = out and plain
                    same = output_of(plain, flags, declared)
                    # The licence of the record in each spelling, and then
                    # the outbound licence in each: the name of the licence,
                    # the conditions and the rules are those of the plain
                    # spelling, and so is the whole output.
                    outputs = [output_of(text, flags, declared) for text in written]
                    if out:
                        outputs += [output_of(plain, flags, text) for text in written]
                    for output in outputs:
                        self.assert_form(output)
                        self.assertEqual(output["license_counts"], {plain: 1})
                        self.assertEqual(output["unrecognized_records"], 0)
                        self.assertEqual(output["conditions"], conditions)
                        got = [conflict["rule"] for conflict in output["conflicts"]]
                        self.assertEqual(got, rules, (plain, flags, out))
                        self.assertEqual(
                            len(output["reasons"]), len(rules) + open_checks
                        )
                        self.assertEqual(output, same)
                        tried += 1
            # The look makes no licence of a text that is none. A space where
            # the spelling has none, of any kind, and a long s for an s: the
            # text is not recognized and is listed as it is written.
            texts = [
                address.replace(".org/", ".org/ "),
                address.replace(".org/", ".org/\u00a0"),
                address.replace(".org/", ".org/\u3000"),
                address[:5] + " " + address[5:],
                plain[:1] + " " + plain[1:],
                plain[:-2] + " " + plain[-2:],
                address.replace("commons", "common\u017f"),
                address.replace("commons", "common\u200d\u017f"),
            ]
            if "S" in plain:
                texts.append(plain.replace("S", "\u017f"))
                texts.append(plain.replace(" ", "  ").replace("S", "\u017f"))
            for text in texts:
                with self.subTest(no_licence=text):
                    self.assertEqual(nfc(text), text)
                    self.assertIsNone(self.read(text))
                    output = self.audit([text, plain])
                    want = f'licence not recognized: 1 of 2 records: "{text}"'
                    self.assertEqual(output["reasons"], [want])
                    self.assertEqual(output["license_counts"], {plain: 1})
                    self.assertEqual(output["unrecognized_records"], 1)
                    output = self.audit([plain], self.COLLECT, outbound_license=text)
                    want = f'outbound licence: "{text}" is not recognized'
                    self.assertEqual(output["reasons"], [want])
                    self.assertEqual(output["conflicts"], [])
            # A tab, a zero-width space and a soft hyphen are no part of a
            # name, so the input is malformed. By hand: the place of each,
            # counted from 1, in a text of that many characters.
            size, long = len(plain), len(address) + 1
            hyphen = plain[:first] + "\u00ad" + plain[first + 1 :]
            faults = (
                (plain.replace(" ", "\t"), first + 1, size, "U+0009"),
                (plain[:1] + "\u200b" + plain[1:], 2, size + 1, "U+200B"),
                (hyphen, first + 1, size, "U+00AD"),
                (address[:16] + "\u200b" + address[16:], 17, long, "U+200B"),
                (address + "\t", long, long, "U+0009"),
            )
            for text, place, length, point in faults:
                wrong = f"character {place} of {length}, {point}, is no part of a name"
                with self.subTest(malformed=text):
                    found = self.error(self.records([text]))
                    self.assertEqual(found, f"records 1: license: {wrong}")
                    found = self.error(
                        self.records([plain]), self.ADAPT, outbound_license=text
                    )
                    self.assertEqual(found, f"outbound_license: {wrong}")
            # The Kelvin sign U+212A is k in lower case, and the pattern of a
            # licence does not read it as the k of the language ko. A name is
            # read in NFC, though, and by the Unicode Character Database the
            # Kelvin sign is the letter K there: the helper sees the address
            # with a K, which is that licence.
            self.assertEqual(self.read(address + "deed.ko"), plain)
            self.assertIsNone(self.read(address + "deed.\u212ao"))
            self.assertEqual(nfc("\u212a"), "K")
            output = self.audit([address + "deed.\u212ao"])
            self.assertEqual(output["license_counts"], {plain: 1})
        # 7 licences, 8 uses and 12 spellings: as the licence of the record
        # without and with an outbound licence, and as the outbound licence.
        self.assertEqual(tried, 7 * 8 * 12 * 3)
        # A licence without a version is read by its look as well, and is
        # listed as it is written. By hand: one of two records.
        output = self.audit(["CC \u200c BY", "CC BY 4.0"])
        want = 'licence without a version: 1 of 2 records: "CC \u200c BY"'
        self.assertEqual(output["reasons"], [want])

    def test_the_error_names_the_character_and_its_place(self):
        # The error for a text that is no name gives the first character that
        # is no part of a name: its place, counted from 1, among the
        # characters of the text in NFC, and its code point in four digits or
        # more. For a space or a joiner at an end it ends in "at an end of
        # it". Each by hand: Jose with a combining accent is 4 characters in
        # NFC, U+FE0F is a variation selector, U+E0100 one above U+FFFF, and
        # A. Invented is 11 characters.
        good = self.records(["CC BY 4.0", "CC BY 4.0"])
        no_part = "is no part of a name"
        at_end = no_part + " at an end of it"
        cases = (
            ("license", "CC\tBY-SA 4", f"character 3 of 10, U+0009, {no_part}"),
            ("license", "CC BY 4.0\ufe0f", f"character 10 of 10, U+FE0F, {no_part}"),
            ("license", " \tCC BY 4.0", f"character 1 of 11, U+0020, {at_end}"),
            ("recordist", "Jose\u0301\tB", f"character 5 of 6, U+0009, {no_part}"),
            ("recordist", "A\tB\nC", f"character 2 of 5, U+0009, {no_part}"),
            ("recordist", "A. Invented ", f"character 12 of 12, U+0020, {at_end}"),
            ("recordist", "A. Invented\u3000", f"character 12 of 12, U+3000, {at_end}"),
            ("id", "IBA\u200b-7", f"character 4 of 6, U+200B, {no_part}"),
            ("id", "\u200dIBA-7", f"character 1 of 6, U+200D, {at_end}"),
            ("id", "A\U000e0100", f"character 2 of 2, U+E0100, {no_part}"),
            ("id", "\U0001f600\x7f", f"character 2 of 2, U+007F, {no_part}"),
            ("id", "a" * 999 + "\t", f"character 1000 of 1000, U+0009, {no_part}"),
        )
        for key, text, wrong in cases:
            with self.subTest(key=key, text=text[-12:]):
                rows = [good[0], {**good[1], key: text}]
                self.assertEqual(self.error(rows), f"records 2: {key}: {wrong}")
                found = self.error(good, self.ADAPT, outbound_license=text)
                self.assertEqual(found, f"outbound_license: {wrong}")
        # What is not text, is empty or is longer than 1000 characters has
        # no character to name: the error gives the form.
        form = "must be text of 1 to 1000 characters"
        for key, values in (
            ("license", ("", "a" * 1001, "\t" * 1001, 4, 4.0, True, [], {})),
            ("recordist", ("", "a" * 1001, "\t" * 1001, 4, 4.0, True, [], {})),
            ("id", ("", "a" * 1001, "\t" * 1001, None, True, [], {})),
        ):
            for value in values:
                with self.subTest(key=key, value=str(value)[:12]):
                    rows = [{**good[0], key: value}]
                    self.assertEqual(self.error(rows), f"records 1: {key} {form}")
                    if value is not None:
                        found = self.error(good, outbound_license=value)
                        self.assertEqual(found, f"outbound_license {form}")
        # The command prints the same line and no traceback.
        data = {"records": [{**good[0], "license": "CC\tBY-SA 4"}]}
        data["intended_use"] = dict(self.PRIVATE)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_text(json.dumps(data), encoding="utf-8")
            result = command(self.NAME, str(file))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        wrong = "records 1: license: character 3 of 10, U+0009, is no part of a name"
        self.assertEqual(result.stderr, f"Input error: {wrong}\n")

    def test_reviewer_input_and_the_order_of_licences_in_a_reason(self):
        # The input of the fifth external review: two licences that are not
        # recognized, one written with a tab and one with a space. The helper
        # put each in quotes before it sorted them, and listed the one with
        # the space first although a tab, U+0009, is before a space. A tab
        # is no part of a name, so the licence is now malformed. By hand: the
        # tab is the second of three characters.
        review = ["X\tC", "X C"]
        wrong = "records 1: license: character 2 of 3, U+0009, is no part of a name"
        self.assertEqual(self.error(self.records(review)), wrong)
        data = {"records": self.records(review), "intended_use": dict(self.PRIVATE)}
        self.assert_command_rejects(data, wrong)
        # The rule of the finding, with licences that are names. By hand: of
        # 12 records one has no licence, two name a licence without a version
        # and eight hold text that is no licence, one text twice. What is
        # wrong is listed in the order of its letters, and the licences of
        # each in the order of their code points: the quote, U+0022, is
        # before B, the space U+0020 before the no-break space U+00A0 and
        # that before the ideographic space U+3000, the full-width A, U+FF21,
        # before the Deseret letter U+10400, and C before c. In quotes the
        # order would be another: a quote is written \" and stands after B.
        # The three texts with a space have one look and are no licence by
        # it: each is listed as it is written, and none is left out.
        names = ['A"x', "ABx", "X C", "X\u00a0C", "X\u3000C", "\uff21", "\U00010400"]
        self.assertEqual(sorted(names), names)
        self.assertEqual(len({look_of(name) for name in names[2:5]}), 1)
        shown = [json.dumps(name, ensure_ascii=False) for name in names]
        self.assertNotEqual(sorted(shown), shown)
        self.assertNotEqual(sorted(names, key=json.dumps), names)
        want = [
            "licence missing: 1 of 12 records: null",
            f"licence not recognized: 8 of 12 records: {', '.join(shown)}",
            'licence without a version: 2 of 12 records: "CC BY", "cc-by-sa"',
        ]
        licences = [*names, 'A"x', None, "cc-by-sa", "CC BY", "CC0 1.0"]
        rng = random.Random(84)
        for _ in range(30):
            rng.shuffle(licences)
            output = self.audit(licences)
            self.assertEqual(output["reasons"], want)

    def test_output_grows_no_faster_than_the_input(self):
        # docs/skill-contract.md, "Cost". The output holds no record: a
        # licence that is not recognized is listed once, however many records
        # have it. By hand, in the bytes of the file as UTF-8 and of the
        # output as the command prints it, with every letter that is not
        # ASCII as an escape of 6 bytes: a letter of 2 bytes, such as U+00E9,
        # is 3 times its input, and a licence of them is the worst there is.
        analyze = module(self.NAME)["analyze"]

        def sizes(licenses):
            data = {"intended_use": dict(self.PRIVATE)}
            data["records"] = self.records(licenses)
            output = analyze(data)
            size_in = len(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return size_in, len(json.dumps(output, indent=2))

        grown = []
        for count in (40, 80):
            # Every record with a text of its own, of the longest there is.
            size_in, size_out = sizes(
                [f"{n:03d}".ljust(1000, "\u00e9") for n in range(count)]
            )
            with self.subTest(licences=count):
                self.assertLess(size_out, 3 * size_in)
                self.assertGreater(size_out, 2.5 * size_in)  # The bound is near.
            grown.append(size_out)
        self.assertLessEqual(grown[1], 2 * grown[0])
        # Every record with the same text: the reason lists it once, and
        # twice the records change two counts, of two digits each, and no
        # length.
        small, large = (sizes(["x" * 1000] * count)[1] for count in (40, 80))
        self.assertEqual(small, large)
        self.assertLess(small, 1000 + 400)

    def test_command_refuses_what_json_loads_lets_by(self):
        # docs/skill-contract.md, "Helper". A licence written twice in one
        # record: json.loads keeps the last one, so a commercial use of the
        # record would be a pass for one order of the two and a finding for
        # the other. The command refuses both orders.
        licences = ['"license": "CC BY 4.0"', '"license": "CC BY-NC 4.0"']
        text = (
            '{"records": [{"id": 1, %s, %s, "recordist": "A"}], "intended_use": '
            '{"commercial": true, "modify": false, "redistribute": false}}'
        )
        analyze = module(self.NAME)["analyze"]
        outcomes = set()
        for first, second in (licences, licences[::-1]):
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

    def test_malformed_records(self):
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.PRIVATE)
        # An empty list checks nothing, so it is malformed and not a pass.
        for value in ([], None, {}, "IBA-1", 3, good):
            with self.subTest(records=value):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=value, intended_use=use)
        # A record that is not an object.
        for row in (None, "IBA-1", 1, ["IBA-1", "CC BY 4.0", "A. Invented"]):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=[good, row], intended_use=use)
        # A missing key, also one that may be null.
        for key in ("id", "license", "recordist"):
            with self.subTest(lacks=key):
                row = {**good, "id": "IBA-2"}
                del row[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, records=[good, row], intended_use=use)
        # The same identifier twice, as text or as a number.
        for first, second in (("IBA-1", "IBA-1"), (7, 7)):
            with self.subTest(first=first):
                rows = [{**good, "id": first}, {**good, "id": second}]
                with self.assertRaises(ValueError):
                    run(self.NAME, records=rows, intended_use=use)
        for ident in (None, "", "  ", True, 1.5, -7.0, ["IBA-1"], {}):
            with self.subTest(id=ident):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=[{**good, "id": ident}], intended_use=use)
        # A licence or a recordist is text or null, and blank text is neither.
        for value in ("", "  ", 4.0, 4, True, False, ["CC BY 4.0"], {"name": "CC BY"}):
            for key in ("license", "recordist"):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        run(
                            self.NAME,
                            records=[{**good, key: value}],
                            intended_use=use,
                        )
        # A whole number is an identifier, and the number 7 is not the text "7".
        # By hand: three rows under CC BY 4.0, each with an identifier of its own.
        rows = [{**good, "id": 7}, {**good, "id": "7"}, {**good, "id": 0}]
        output = run(self.NAME, records=rows, intended_use=use)
        self.assert_outcome(output, "pass")
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 3})

    def test_missing_required_keys(self):
        self.assert_requires("records", "intended_use")

    def test_malformed_intended_use(self):
        records = self.records(["CC BY 4.0"])
        for value in (None, [], "redistribute", True, 1):
            with self.subTest(intended_use=value):
                with self.assertRaises(ValueError):
                    run(self.NAME, records=records, intended_use=value)
        for key in ("commercial", "modify", "redistribute"):
            with self.subTest(lacks=key):
                use = dict(self.PRIVATE)
                del use[key]
                with self.assertRaises(KeyError):
                    run(self.NAME, records=records, intended_use=use)
            # true or false, and nothing that looks like one.
            for value in (None, "true", "no", "", 1, 0, 1.0, [], [True], {}):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        run(
                            self.NAME,
                            records=records,
                            intended_use={**self.PRIVATE, key: value},
                        )
        # An outbound licence is text or null, also when it is not looked up.
        for value in ("", "  ", 4.0, True, False, ["CC BY 4.0"], {}):
            for use in (self.PRIVATE, self.ADAPT):
                with self.subTest(outbound_license=value, use=use):
                    with self.assertRaises(ValueError):
                        self.audit(["CC BY 4.0"], use, outbound_license=value)

    def test_command_reports_malformed_input(self):
        data = self.case()
        data["records"][3]["id"] = "IBA-101"
        self.assert_command_rejects(data, 'records 4: id "IBA-101" is listed twice')
