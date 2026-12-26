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
    InputCheckTests,
    command,
    example_input,
    example_output,
    generated_texts,
    is_name,
    load,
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
    # A name and an address of each kind that the helper reads, in lower case.
    SPELLINGS = (
        "cc by-nc-sa 4.0",
        "cc-by-nd-2.5",
        "cc0 1.0",
        "https://www.creativecommons.org/licenses/by-sa/3.0/legalcode.zh-hans",
        "//creativecommons.org/publicdomain/zero/1.0/deed.en",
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
        good = self.records(["CC BY 4.0"])[0]
        use = dict(self.ADAPT)
        analyze = module(self.NAME)["analyze"]
        for space in spaces.replace(" ", ""):
            # A licence is a name: one space stands between two of its words,
            # and no other white space is in it or at its ends. The helper
            # does not make a space of it, so the input is malformed, for a
            # record and for the outbound licence.
            for written in (
                f"CC{space}BY-NC-SA{space}4.0",
                f"CC BY 4.0{space}",
                f"{space}CC BY 4.0",
                f"CC BY{space} 4.0",
                f"{space}//creativecommons.org/licenses/by/3.0/",
                f"all{space}rights reserved",
            ):
                with self.subTest(written=written):
                    rows = [{**good, "license": written}]
                    wrong = "records 1: license must be text of 1 to 1000"
                    with self.assertRaisesRegex(ValueError, wrong):
                        analyze({"records": rows, "intended_use": use})
                    declared = {**use, "outbound_license": written}
                    with self.assertRaisesRegex(ValueError, "^outbound_license must"):
                        analyze({"records": [good], "intended_use": declared})
                    # The pattern of a licence takes it for no space either.
                    self.assertIsNone(self.read(written), repr(written))
        # A space at an end, or two together, are malformed in the same way.
        for written in (" CC BY 4.0", "CC BY 4.0 ", "CC  BY 4.0", "CC BY  4.0", " "):
            with self.subTest(written=written):
                with self.assertRaisesRegex(ValueError, "records 1: license must"):
                    self.audit([written])
                with self.assertRaisesRegex(ValueError, "^outbound_license must"):
                    self.audit(["CC BY 4.0"], self.ADAPT, outbound_license=written)
        # By hand: one space or one hyphen stands after the letters CC and
        # before the version. A space is not a hyphen of the code, and none
        # is inside an address, a version or the letters CC: those are text
        # that names no licence, and the record is counted as unrecognized.
        for written, name in (
            ("CC BY-NC-SA 4.0", "CC BY-NC-SA 4.0"),
            ("cc-by-nc-sa 4.0", "CC BY-NC-SA 4.0"),
            ("CC0 1.0", "CC0 1.0"),
        ):
            self.assertEqual(self.read(written), name)
        for written in (
            "CC BY-NC SA 4.0",
            "C C BY 4.0",
            "CC BY 4. 0",
            "CC 0 1.0",
            "//creativecommons.org/licenses/ by/3.0/",
            "//creativecommons.org/licenses/by/3.0/ deed.en",
        ):
            with self.subTest(written=written):
                self.assertIsNone(self.read(written))
                output = self.audit([written, "CC BY 4.0"])
                self.assert_outcome(output, "undetermined")
                want = f'licence not recognized: 1 of 2 records: "{written}"'
                self.assertEqual(output["reasons"], [want])
        # A character that shows nothing and is not white space is malformed
        # too: zero-width space, word joiner, byte-order mark, soft hyphen.
        for hidden in "\u200b\u2060\ufeff\u00ad\u180e":
            self.assertFalse(hidden.isspace())
            for written in (
                f"CC{hidden}BY 4.0",
                f"CC BY 4.0{hidden}",
                f"CC {hidden}BY 4.0",
            ):
                with self.subTest(written=written):
                    self.assertIsNone(self.read(written))
                    with self.assertRaisesRegex(ValueError, "records 1: license must"):
                        self.audit([written, "CC BY 4.0"])

    def test_a_licence_is_written_in_ascii(self):
        # The spellings are read as their licences. By hand, from the name or
        # the address of each.
        names = "CC BY-NC-SA 4.0,CC BY-ND 2.5,CC0 1.0,CC BY-SA 3.0,CC0 1.0"
        read = [self.read(text) for text in self.SPELLINGS]
        self.assertEqual(read, names.split(","))

        # Property: a spelling in which one or more characters are replaced
        # by a character outside ASCII that is not white space names no
        # licence, whatever lower case, upper case, case folding or a
        # compatibility form (NFKC) makes of that character. Every code point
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

    def test_text_with_a_character_that_does_not_show_is_malformed(self):
        # A no-break space, a zero-width space, a byte-order mark, a word
        # joiner, a soft hyphen, a line separator and a control character
        # print nothing. A licence, a recordist or an identifier of them is
        # malformed, and so is one that holds one of them. A recordist of
        # them would otherwise count as a name to credit.
        good = self.records(["CC BY 4.0"])[0]
        analyze = module(self.NAME)["analyze"]
        hiddens = ("\u00a0", "\u200b", "\ufeff", "\u2060", "\u00ad", "\u2028")
        hiddens += ("\x00", "\u3000", " \u200b\t\u00a0 ", "\u200e\u200f", "\x1c")
        for hidden in hiddens:
            self.assertFalse(any(c.isprintable() and c != " " for c in hidden))
            for text in (hidden, hidden + "A", "A" + hidden, "A" + hidden + "B"):
                for key in ("id", "license", "recordist"):
                    with self.subTest(key=key, text=text):
                        data = {"records": [{**good, key: text}]}
                        data["intended_use"] = dict(self.COLLECT)
                        wrong = f"records 1: {key} must be text of 1 to 1000"
                        with self.assertRaisesRegex(ValueError, wrong):
                            analyze(data)
                with self.subTest(outbound=text):
                    with self.assertRaisesRegex(ValueError, "^outbound_license must"):
                        self.audit(["CC BY 4.0"], self.ADAPT, outbound_license=text)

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
        # number against its digits.
        idents = ["IBA-1", "iba-1", "IBA 1", "IBA1", "IB\u00c1-1"]
        idents += ["IBA-\uff11", 1, "1", "01", 0, "0"]
        output = audit(*idents)
        self.assert_outcome(output, "pass")
        # By hand: eleven rows under CC BY 4.0.
        self.assertEqual(output["license_counts"], {"CC BY 4.0": 11})
        # A space at an end or a no-break space does not make another
        # identifier: the row is malformed, beside IBA-1 or alone.
        for ident in ("IBA-1 ", " IBA-1", "IBA\u00a01", "IBA-1\n"):
            with self.subTest(ident=ident):
                with self.assertRaisesRegex(ValueError, "records 2: id must be text"):
                    audit("IBA-1", ident)
                with self.assertRaisesRegex(ValueError, "records 1: id must be text"):
                    audit(ident)
        # The message names the identifier in its form: a whole number as
        # it is, and text in NFC.
        with self.assertRaisesRegex(ValueError, 'records 2: id "IBA-S\u00e3o-1" is'):
            audit(composed, decomposed)
        self.assert_command_rejects(
            {"records": [{**good, "id": 7}, {**good, "id": 7}], "intended_use": use},
            "records 2: id 7 is listed twice",
        )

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
            if name.lower() in ("cc by", "cc-by"):  # A licence without a version.
                continue
            if not is_name(name):
                refused += 1
                for spelling in spellings:
                    for key in ("id", "license", "recordist"):
                        with self.subTest(key=key, refused=spelling[:20]):
                            data = {"records": [{**good, key: spelling}]}
                            data["intended_use"] = dict(self.COLLECT)
                            wrong = f"records 1: {key} must be text of 1 to 1000"
                            with self.assertRaisesRegex(ValueError, wrong):
                                analyze(data)
                    use = {**self.ADAPT, "outbound_license": spelling}
                    with self.assertRaisesRegex(ValueError, "^outbound_license must"):
                        analyze({"records": [good], "intended_use": use})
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

    def test_reviewer_input_and_the_order_of_licences_in_a_reason(self):
        # The input of the fifth external review: two licences that are not
        # recognized, one written with a tab and one with a space. The helper
        # put each in quotes before it sorted them, and listed the one with
        # the space first although a tab, U+0009, is before a space. A tab
        # does not show, so the licence is now malformed.
        review = ["X\tC", "X C"]
        with self.assertRaisesRegex(ValueError, "records 1: license must be text"):
            self.audit(review)
        data = {"records": self.records(review), "intended_use": dict(self.PRIVATE)}
        self.assert_command_rejects(data, "records 1: license must be text")
        # The rule of the finding, with licences that show. By hand: of 9
        # records one has no licence, two name a licence without a version
        # and five hold text that is no licence, one text twice. What is
        # wrong is listed in the order of its letters, and the licences of
        # each in the order of their code points: the quote, U+0022, is
        # before B, the full-width A, U+FF21, before the Deseret letter
        # U+10400, and C before c. In quotes the order would be another: a
        # quote is written \" and stands after B.
        names = ['A"x', "ABx", "\uff21", "\U00010400"]
        self.assertEqual(sorted(names), names)
        shown = [json.dumps(name, ensure_ascii=False) for name in names]
        self.assertNotEqual(sorted(shown), shown)
        self.assertNotEqual(sorted(names, key=json.dumps), names)
        want = [
            "licence missing: 1 of 9 records: null",
            f"licence not recognized: 5 of 9 records: {', '.join(shown)}",
            'licence without a version: 2 of 9 records: "CC BY", "cc-by-sa"',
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
        for ident in (None, "", "  ", True, 1.5, 7.0, ["IBA-1"], {}):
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
