# Sources

Every source below was opened on the date in the `Checked` column, unless its
row says that it could not be opened. Short names used in the rows:

- Krippendorff (2011): Krippendorff, K., "Computing Krippendorff's
  Alpha-Reliability", dated 2011.1.25,
  https://www.asc.upenn.edu/sites/default/files/2021-03/Computing%20Krippendorff%27s%20Alpha-Reliability.pdf ,
  repository record https://repository.upenn.edu/asc_papers/43 .
- Hayes and Krippendorff (2007): Hayes, A. F. and Krippendorff, K., "Answering
  the Call for a Standard Reliability Measure for Coding Data", Communication
  Methods and Measures 1(1), 77 to 89, https://doi.org/10.1080/19312450709336664 .
  The publisher's page answered 403. The copy read is the one headed
  "Manuscript as submitted to and published in Communication Methods and
  Measures",
  https://www.asc.upenn.edu/sites/default/files/2021-03/Answering%20the%20Call%20for%20a%20Standard%20Reliability%20Measure%20for%20Coding%20Data.pdf .
- Artstein and Poesio (2008): Artstein, R. and Poesio, M., "Inter-Coder
  Agreement for Computational Linguistics", Computational Linguistics 34(4),
  555 to 596, https://aclanthology.org/J08-4004.pdf .

In the rows, a unit is an item, m_u is the number of ratings of unit u, n the
number of ratings in all units that have two or more, n_c the number of those
ratings that carry label c, and o_cc the coincidences of label c with itself.

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| Alpha = 1 - Do / De, where Do is the observed disagreement and De the disagreement expected by chance | Krippendorff (2011), the general form of alpha, with Do taken from the coincidences within units and De from the totals n_c. Hayes and Krippendorff (2007) state no formula: "we do not provide mathematical details of the measures" | 2026-12-25 | yes |
| Coincidences with missing ratings: each pair of ratings in unit u counts 1 / (m_u - 1), and a unit with one rating is left out, so n counts only the ratings that can be paired | Krippendorff (2011), section C: the coincidence of c and k is the sum over units of the number of c-k pairs in unit u divided by m_u - 1; "each unit contains m_u(m_u–1) coincidences"; a lone value "does not add to this account" | 2026-12-25 | yes |
| Nominal alpha: labels differ or they do not, so alpha = (Ao - Ae) / (1 - Ae), with the observed agreement Ao = (sum of o_cc) / n and the chance agreement Ae = (sum of n_c * (n_c - 1)) / (n * (n - 1)) | Krippendorff (2011), sections B and C: alpha = ((n - 1) * sum of o_cc - sum of n_c * (n_c - 1)) / (n * (n - 1) - sum of n_c * (n_c - 1)), which the paper also writes as (Ao - Ae) / (1 - Ae) | 2026-12-25 | yes |
| Alpha is 1 for perfect agreement and 0 where agreement is what chance would give. It takes any number of raters and missing ratings | Krippendorff (2011): "when observers agree perfectly, observed disagreement Do=0 and alpha=1"; "When observers agree as if chance had produced the results, Do=De and alpha=0". Hayes and Krippendorff (2007): alpha "can be used with any number of observers with or without missing data" | 2026-12-25 | yes |
| Published values of nominal alpha that the tests reproduce: 0.095, 0.692 and 0.743 | Krippendorff (2011), the worked examples of sections A (two observers, binary data), B (two observers, five labels) and C (four observers, 7 of 48 values missing) | 2026-12-25 | yes |
| Published value of nominal alpha that the tests reproduce: 0.4765 for 159 judgments of 40 units by five observers | Hayes and Krippendorff (2007), Table 1 and Figure 1: "If the data were treated as nominal data, alpha = 0.4765" | 2026-12-25 | yes |
| With one label among the ratings that can be paired, alpha has no value | No source read states it. It follows from the nominal form above: n_c = n gives Ae = 1 and the division is 0 by 0 | 2026-12-25 | no: follows from the formula, not read in a source |
| Cohen's kappa = (Ao - Ae) / (1 - Ae) for two raters, where Ao is the share of items on which they agree and Ae is the sum over labels of the product of the two raters' own shares of that label. Published values that the tests reproduce: 0.348 and 0.8013 | Artstein and Poesio (2008), sections 2.3 and 2.4: Ao is "the number of items on which the coders agree divided by the total number of items", and for kappa the chance agreement takes each coder's own distribution. The values are their worked examples for Tables 1 and 4. The survey credits the coefficient to Cohen (1960) | 2026-12-25 | yes |
| The definition of kappa in Cohen (1960) itself | Not read. Cohen, J., "A coefficient of agreement for nominal scales", Educational and Psychological Measurement 20(1), 37 to 46, https://doi.org/10.1177/001316446002000104 . The publisher's page answered 403, and OpenAlex and Semantic Scholar list no open copy. The row above rests on a peer-reviewed survey | 2026-12-25 | no: the paper could not be opened |
| Kappa is for two raters | Hayes and Krippendorff (2007): kappa "retains the limitations of percent agreement to two observers and nominal data". Artstein and Poesio (2008), section 2.4, define it for two coders | 2026-12-25 | yes |
| With both raters using one and the same label, kappa has no value | No source read states it. It follows from the kappa row: Ae = 1 and the division is 0 by 0 | 2026-12-25 | no: follows from the formula, not read in a source |
| `disagreeing_pairs` counts, for each two labels, the pairs of ratings of one item that carry them | No source. Krippendorff (2011) tabulates the same pairs in a coincidence matrix, each divided by m_u - 1. The plain count is this helper's choice, made so that the numbers are whole | 2026-12-25 | no: defined for this helper, not read in a source |
| Alpha is compared with `minimum_alpha` as the number in the result: the float nearest to the exact alpha, against the minimum as it was given. Neither is rounded first | No source. Alpha is computed in fractions and turned into a float once, so the number in the result is the same on every Python version. A minimum copied from a result is met by that result; the exact alpha 7 / 18 would be below the minimum 0.3888888888888889 by 1.1e-17 | 2026-12-26 | no: chosen for this helper, not read in a source |
| Two labels are the same when they are the same text in the Unicode form NFC, and labels are reported in that form. Case, spaces and compatibility forms such as a letter of full width are not brought into line | No source for the rule: no source on agreement that was read says how the spelling of a label is compared. Canonical equivalence is in Unicode Standard Annex #15, "Unicode Normalization Forms", Unicode 18.0.0, revision 58, 12 August 2026, https://www.unicode.org/reports/tr15/ , which names Normalization Form C "Canonical Decomposition, followed by Canonical Composition" | 2026-12-26 | no: chosen for this helper, not read in a source |
| One item carries at most 50 different labels, so that it adds at most 50 * 49 / 2 = 1225 rows to `disagreeing_pairs` | No source. docs/skill-contract.md of this repository, section "Cost", asks for a bound on the input where the output is a list of pairs. Before the limit one item with 2000 ratings that all differ, 38 kB of input, gave 44 MB of output | 2026-12-26 | no: chosen for this helper, not read in a source |
| A label is blank when it holds no printable character other than a space | No source for the rule; it is in docs/skill-contract.md of this repository, section "Text". What is printable is in the Python 3.13.18 documentation, library reference, "Built-in Types", `str.isprintable`, https://docs.python.org/3.13/library/stdtypes.html : "The printable characters are those which in the Unicode character database (see unicodedata) have a general category in group Letter, Mark, Number, Punctuation, or Symbol (L, M, N, P, or S); plus the ASCII space 0x20. Nonprintable characters are those in group Separator or Other (Z or C), except the ASCII space" | 2026-12-26 | no: a rule of this project; only the meaning of printable is read in the source |
| Skewed labels: chance-corrected agreement can be low while the observed agreement is high | Artstein and Poesio (2008), section 3.2: when the data are skewed to one category, "chance-corrected agreement may be low even though Ao is high", and kappa then measures "the coders' ability to agree on the rare category" | 2026-12-25 | yes |
| The items have to be independent of each other, and so do the raters | Hayes and Krippendorff (2007): "the units of analysis whose properties are to be recorded or described must be independent of each other", and the observers are "working independently of each other" | 2026-12-25 | yes |
| Cut-offs in use are conventions: 0.8 for good reliability and 0.67 to 0.8 for tentative conclusions | Artstein and Poesio (2008), section 4.1.3, report the convention of Krippendorff (1980): "K > .8 as good reliability, with .67 < K < .8 allowing tentative conclusions". They add that "deciding what counts as an adequate level of agreement for a specific purpose is still little more than a black art", and in section 5.3: "we doubt that a single cutoff point is appropriate for all purposes". Krippendorff (1980) was not opened | 2026-12-25 | yes |

Read for context and used for no formula: Artstein and Poesio (2008), section
2.6.1, say that alpha "uses an unbiased estimator" of the chance agreement, and
Hayes and Krippendorff (2007) say that for two observers and nominal data alpha
"is asymptotically equal to Scott's pi". Alpha and kappa therefore differ on
the same two raters: alpha pools their labels and kappa keeps them apart.

The helper takes no acceptance threshold from any source. The caller declares
`minimum_alpha`.
