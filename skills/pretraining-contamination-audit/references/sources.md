# Sources

Every source below was opened on the date in the `Checked` column. Short names
used in the rows:

- BirdNET+ record: Lasseck, M., Eibl, M., Klinck, H. and Kahl, S., "BirdNET+
  V3.0 model files", Zenodo, version 3.0.1, published 19 November 2026,
  https://zenodo.org/records/24362980 . Its whole description was read.
- Perch paper: van Merriënboer, B., Dumoulin, V., Hamer, J., Harrell, L.,
  Burns, A. and Denton, T., "Perch 2.0: The Bittern Lesson for Bioacoustics",
  arXiv:2508.04665v2, 5 January 2026, https://arxiv.org/html/2508.04665v2 .
  Sections 2.1 and 2.5 and the paragraph "Method" of Appendix C.2 were read,
  and the whole text was searched for a date, a cutoff, held-out recordings,
  overlap and statements on the training data.
- BirdNET 2.4 record: Kahl, S., Wood, C. and Klinck, H., "BirdNET Model V2.4",
  Zenodo, version 1, published 19 March 2025,
  https://zenodo.org/records/15050749 . Its whole description was read.
- Xeno-canto API page: "Application Programming Interface (API v3)",
  https://xeno-canto.org/explore/api , the page the Perch paper names as the
  origin of its Xeno-canto data. The example response and the list of fields
  were read.

A row that says a source is silent means that the text named in that row was
read and does not state the item.

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| BirdNET+ 3.0.1: five public training archives, each with the day its data were collected up to: Macaulay Library 2026-03-17, iNaturalist 2026-01-12, Xeno-canto 2026-01-06, Animal Sound Archive Berlin 2025-04-23, Observation.org 2024-12-28 | BirdNET+ record: "Training data from large public archives, collected up to: Macaulay Library: 17 Mar 2026; iNaturalist: 12 Jan 2026; Xeno-canto: 6 Jan 2026; Animal Sound Archive Berlin (Tierstimmenarchiv): 23 Apr 2025; Observation.org: 28 Dec 2024" (a list in the record, joined here with semicolons) | 2026-12-25 | yes |
| BirdNET+ 3.0.1: the list of training sources is not complete, and the unnamed part has no date | BirdNET+ record: "Training data also included non-public collections (e.g., validated snippets from collaborators)." The record names none of these collections and gives no date for them | 2026-12-25 | yes |
| BirdNET+ 3.0.1: silent on whether evaluation recordings were kept out of training | BirdNET+ record. It reports average precision on the WABAD soundscapes and does not say whether WABAD, or any other evaluation set, was excluded from the training data. It states no rule for which recordings of an archive were used before the stated day | 2026-12-25 | yes |
| Perch 2.0: four training datasets, and no other | Perch paper, section 2.1: "We train on a combination of four labeled audio datasets: Xeno-Canto (Vellinga and Planqué, 2005), iNaturalist (iNaturalist contributors, 2025), the Tierstimmenarchiv (Frommolt, 1996) and FSD50K (Fonseca et al., 2022)." | 2026-12-25 | yes |
| Perch 2.0: Xeno-canto and iNaturalist downloaded in March 2025, the Tierstimmenarchiv in April 2025; the paper gives the month and no day | Perch paper, section 2.1: "Our training datasets for iNaturalist and Xeno-Canto were downloaded in March 2025", and of the Tierstimmenarchiv: "We collected these recordings from the website" (https://suche.tierstimmenarchiv.de/) "in April 2025." | 2026-12-25 | yes |
| Perch 2.0: silent on a date for FSD50K, on recordings held out of training and on overlap with its evaluation sets | Perch paper. FSD50K is cited as Fonseca et al. (2022) with no date of download and no version. The paper tests on BirdSet and BEANS (section 2.5) and does not say whether any of their recordings were removed from the training data. The removals it states are others: "We also removed all bat recordings from the datasets" | 2026-12-25 | yes |
| Perch 2.0: the iNaturalist recordings were taken from GBIF, and only those of research grade | Perch paper, section 2.1: "the iNaturalist data was obtained by collecting the ‘research-grade’ audio examples reported to the Global Biodiversity Information Facility (GBIF)" | 2026-12-25 | yes |
| The authors of a model paper point out where a compared model was trained on the evaluation data | Perch paper, Appendix C.2, "Method": "Note that the published SurfPerch model was trained on the ReefSet data, and similarly a large portion of the NOAA PIPAN labeled audio data was used to train the Multispecies Whale model", and "The data for DCLDE 2026 is previously unseen for all models" | 2026-12-25 | yes |
| The training data differ between the versions of one model | BirdNET+ record, "Key changes vs. BirdNET V2.4": "Much larger and more diverse training dataset". Perch paper, section 1: "Compared to previous iterations of the Perch model we use additional training data (including non-avian taxa; Section 2.1)" | 2026-12-25 | yes |
| One archive goes by two names | BirdNET+ record: "Animal Sound Archive Berlin (Tierstimmenarchiv)". Perch paper, section 2.1: "The Tierstimmenarchiv (Animal Sound Archive) is a repository from the Berlin Natural History Museum." | 2026-12-25 | yes |
| A model record can name no training archive and no date at all | BirdNET 2.4 record. Its description gives the architecture, the embedding size and "over 6,000 bird species", and names no training archive and no date | 2026-12-25 | yes |
| Xeno-canto gives two dates for a recording, and `uploaded` is the day of upload | Xeno-canto API page, list of fields: "date: the date that the recording was made" and "uploaded: the date that the recording was uploaded to xeno-canto". Its example response has "date": "2021-12-23" and "uploaded": "2021-12-27" | 2026-12-25 | yes |
| An item uploaded on or before a cutoff of its archive is `likely-seen`, the day of the cutoff included | No source for the rule. The BirdNET+ record says its data were "collected up to" a day, which includes that day. Neither model source says that every recording an archive held by that day was used, and the Perch paper shows that some were not (research grade only, bats removed) | 2026-12-25 | no: chosen for this helper, not read in a source |
| A cutoff known only to the month is entered as the last day of that month | No source. The Perch paper gives a month, so the day is not known; the last day counts every upload of that month as possibly downloaded | 2026-12-25 | no: chosen for this skill, not read in a source |
| A `null` upload date or a `null` cutoff gives `unknown`; an archive that is not listed gives `unknown`, or `not-in-declared-sources` when the list is declared complete; a cutoff on or after the upload decides before a `null` cutoff does | No source. The helper does not read a missing date as an early or a late one | 2026-12-25 | no: chosen for this helper, not read in a source |
| Archive names are compared without spaces and punctuation: only the letters, the marks and the digits of a name are kept, which are the general categories L, M and N. A name must hold a letter or a digit | No source for the rule. Python 3.13 documentation, library reference, "unicodedata", `unicodedata.category(chr)`: "Returns the general category assigned to the character chr as string", from the Unicode Character Database, "compiled from the UCD version 15.1.0", https://docs.python.org/3.13/library/unicodedata.html | 2026-12-26 | no: chosen for this helper, not read in a source |
| Two archive names that differ only in letter case, or only in how an accented letter is written (one code point, or a letter followed by a combining mark), are one name. The names are compared as NFD(casefold(NFD(name))) | Unicode Standard Annex #15, "Unicode Normalization Forms", Unicode 18.0.0, revision 58, 12 August 2026, https://www.unicode.org/reports/tr15/ : canonical equivalence, with Normalization Form D as "Canonical Decomposition" and Form C as "Canonical Decomposition, followed by Canonical Composition"; its Figure 1 shows the letter C with a cedilla as one code point and as the letter C followed by a combining cedilla. Python 3.13 documentation, "Unicode HOWTO", section "Comparing Strings", https://docs.python.org/3.13/howto/unicode.html : "the same set of characters can be represented by different sequences of code points", and for a caseless comparison the code `NFD(NFD(s1).casefold()) == NFD(NFD(s2).casefold())`, with NFD twice "Because there are a few characters that make casefold() return a non-normalized string, so the result needs to be normalized again. See section 3.13 of the Unicode Standard". Section 3.13 itself was not opened | 2026-12-26 | yes |
| The marks of a name are compared after its spaces and punctuation are dropped: the letters, marks and digits that are kept are put in NFD once more. A mark written after a space then counts with the letter before that space, and two marks that the space kept apart stand in the order of their combining classes, as they do where nothing stood between them | No source for the rule. The order of marks is in Unicode Standard Annex #15, as in the row above, section 1.3 "Description of the Normalization Process": "Once a string has been fully decomposed, any sequences of combining marks that it contains are put into a well-defined order", by an algorithm that "sorts sequences of combining marks based on the value of their Canonical_Combining_Class (ccc) property". Without the dropped character the two marks are one sequence | 2026-12-26 | no: a rule of this helper; only the order of marks is read in the source |

Not read, so used for nothing: the files MODEL_LICENSE.txt and
ACCEPTABLE_USE.txt of the BirdNET+ record; the repository the record names for
more information; the model page of Perch on Kaggle; the papers of BirdSet,
BEANS, WABAD and FSD50K; the terms and the data dumps of any archive other than
the Xeno-canto API page. The research notes that proposed this skill were not
used for any date.

The helper takes no acceptance threshold from any source. It compares the
upload dates and the cutoffs that the caller supplies.
