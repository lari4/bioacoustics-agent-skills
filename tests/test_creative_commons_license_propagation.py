"""Tests for the creative-commons-license-propagation skill.

Every expected number carries a comment that names its route: by hand, a
published example, or an independent calculation. The scaffold is in
tests/test_input_checks.py.
"""

import json
from collections import Counter
from itertools import product

from test_input_checks import InputCheckTests, example_input, example_output, load, run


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
        output = run(self.NAME, records=records, intended_use=use)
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
                "  CC  BY-NC-SA\t4.0 ",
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
            {"CC BY 2.5": 3, "CC BY-NC-SA 4.0": 18, "CC0 1.0": 7},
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
                self.assertEqual(
                    output["conditions"], dict(zip(self.CONDITIONS, want))
                )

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
                output = self.audit(
                    ["CC BY-SA 4.0"], use, outbound_license="CC BY 4.0"
                )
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
            [
                "attribution: 2 of 4 records under CC BY 4.0 have no recordist to "
                "credit"
            ],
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
                    [
                        "licence not recognized: 1 of 2 records: "
                        + json.dumps(string)
                    ],
                )
                self.assertEqual(output["license_counts"], {"CC BY 4.0": 1})
                self.assertEqual(output["unrecognized_records"], 1)
        # Each string is named once, as it was first written.
        output = self.audit(["GPL-3.0", "CC BY 4.0", "unknown", "GPL-3.0"])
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
