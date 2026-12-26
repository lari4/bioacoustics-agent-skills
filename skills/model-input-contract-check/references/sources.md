# Sources

Every source below was opened on the date in the `Checked` column. The values
of `references/model-registry.json` were copied from these pages and from
nothing else. Short names used in the rows:

- BirdNET models page: the documentation of BirdNET-Analyzer, version 3.0.0
  (the `stable` documentation; release v3.0.0 is of 2 December 2026), page
  "Models", https://birdnet-team.github.io/BirdNET-Analyzer/stable/models.html .
- BirdNET upgrading pages: the same documentation, page "Upgrading from 2.4",
  https://birdnet-team.github.io/BirdNET-Analyzer/stable/upgrading.html , and
  page "Breaking changes in detail", section "Scores of the BirdNET 2.4 model",
  https://birdnet-team.github.io/BirdNET-Analyzer/stable/breaking-changes.html .
- BirdNET-Analyzer README: file README.md on the branch main, section
  "License", https://github.com/birdnet-team/BirdNET-Analyzer/blob/main/README.md .
- BirdNET 2.4 record: Kahl, S., Wood, C. and Klinck, H., "BirdNET Model V2.4",
  Zenodo, version 1, published 19 March 2025,
  https://zenodo.org/records/15050749 . Its description and its field "Rights"
  were read. The comment of 20 October 2023 that the BirdNET models page cites
  for the architecture,
  https://github.com/birdnet-team/BirdNET-Analyzer/issues/177#issuecomment-1772538736 ,
  was read too.
- BirdNET+ record: Lasseck, M., Eibl, M., Klinck, H. and Kahl, S., "BirdNET+
  V3.0 model files", Zenodo, version 3.0.1, published 19 November 2026,
  https://zenodo.org/records/24362980 . Its description and its field "Rights"
  were read.
- BirdNET+ repository: files README.md and docs/model.md on the branch main of
  https://github.com/birdnet-team/birdnet-V3.0-dev , which the BirdNET+ record
  names for more information, and the files MODEL_LICENSE.md and
  ACCEPTABLE_USE.md on the branch main of
  https://github.com/birdnet-team/model-converter , which the BirdNET models
  page links for the licence.
- Perch paper: van Merriënboer, B., Dumoulin, V., Hamer, J., Harrell, L.,
  Burns, A. and Denton, T., "Perch 2.0: The Bittern Lesson for Bioacoustics",
  arXiv:2508.04665v2, 5 January 2026, https://arxiv.org/html/2508.04665v2 .
  Sections 2.1 and 2.2 and Appendix A.2 were read, and the whole text was
  searched for a licence.
- Perch page: the model page "Perch" of Google on Kaggle, model card and
  variation `perch_v2`, version 2,
  https://www.kaggle.com/models/google/bird-vocalization-classifier . The page
  shows its text only in a browser, where it was read. The page of the
  variation `perch_v2_cpu` was not read.
- Perch Hoplite: file LICENSE on the branch main of
  https://github.com/google-research/perch-hoplite , the repository that the
  Perch page names for its inference wrappers.
- Whale page: the model page "multispecies-whale" of Google on Kaggle, created
  26 July 2024, model card and variation `default` of the framework TensorFlow
  2, version 2, https://www.kaggle.com/models/google/multispecies-whale . Read
  in a browser, like the Perch page.

A row on a registry value names the model, its version and the fields. Where a
row says that a value is not stated, the pages named in that row were read and
do not state it.

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| BirdNET 2.4: the model takes audio at 48000 Hz in windows of 3 s | BirdNET models page, section "BirdNET 2.4": "48 kHz sampling rate and 3-second segments; recordings with another sampling rate are resampled" | 2026-12-25 | yes |
| BirdNET 2.4: embedding size 1024 | BirdNET models page: "EfficientNetB0-like backbone with an embedding size of 1024". BirdNET 2.4 record: "a final embedding size of 1,024" | 2026-12-25 | yes |
| BirdNET 2.4: the number of channels and the label scheme are `not stated` | BirdNET models page and BirdNET 2.4 record. They give 6,522 classes, of them 6,511 species and 11 classes of other sounds, and 27 label languages. They give no number of channels and name no taxonomy. The cited comment on the architecture gives neither | 2026-12-25 | yes |
| BirdNET 2.4 licences: code MIT; weights `primary sources conflict`; training data `not stated` | Code: BirdNET-Analyzer README, "The source code for this project is licensed under the MIT License". Weights: BirdNET models page and BirdNET-Analyzer README, "BirdNET 2.4 and the older BirdNET models are licensed under the Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License (CC BY-NC-SA 4.0)"; BirdNET 2.4 record, field "Rights": "Creative Commons Attribution Non Commercial 4.0 International". Training data: none of the three states a licence | 2026-12-25 | yes |
| BirdNET+ 3.0.1: the model takes audio at 32000 Hz with 1 channel, and its window is `variable` | BirdNET+ record, "Input and output": "Mono audio at 32 kHz, variable length. TFLite models are most accurate on 3-second segments; Core ML models and the TensorFlow SavedModel take exactly 3 s." BirdNET+ repository, README: "Any length works, but about 2–12 s matches training best." BirdNET models page, on how BirdNET-Analyzer runs the model: "32 kHz sampling rate and 3-second segments; recordings with another sampling rate are resampled" | 2026-12-25 | yes |
| BirdNET+ 3.0.1: embedding size 1280; label scheme "BirdNET+ Taxonomy v0.5" | BirdNET+ repository, README: "Two outputs: predictions (scores, one per class) and embeddings (1280-d)". BirdNET models page: "embedding size of 1280". BirdNET+ record: "Labels linked to the BirdNET+ Taxonomy v0.5 (Nov 2026): BirdNET ID, scientific name, iNaturalist ID, eBird code, and common names in 36 languages" | 2026-12-25 | yes |
| BirdNET+ 3.0.1 licences: code MIT; weights Apache-2.0; training data `not stated` | Code: BirdNET+ repository, README, "The source code is licensed under the MIT License". Weights: BirdNET+ record, "Model weights are licensed under the Apache License 2.0 (MODEL_LICENSE.txt). Please read ACCEPTABLE_USE.txt before using the models", and its field "Rights": "Apache License 2.0"; MODEL_LICENSE.md says of the acceptable use policy that "that document is guidance and does not add conditions to this license". Training data: the record names five public archives and "non-public collections" and states no licence | 2026-12-25 | yes |
| BirdNET+: version 3.0.1 is a new export of the weights of version 3.0, six days later, and renames an output of some files | BirdNET+ repository, README: "Version 3.0.1 (November 19, 2026) replaces the first release (3.0, November 13, 2026). Weights, classes, and labels are unchanged; all models were exported again with conversion fixes", and "The second output of the FP16 ONNX models is named `embeddings` (was `embeddings_out`), as in the FP32 model" | 2026-12-25 | yes |
| Perch 2.0: the model takes audio at 32000 Hz with 1 channel in windows of 5 s; embedding size 1536 | Perch paper, section 2.2: "The model frontend consumes monaural audio sampled at 32 kHz and produces a log mel-spectrogram. The frontend takes in audio segments of length 5 s (160,000 samples)", and "We average over the spatial dimensions to obtain a single 1536-dimensional mean embedding". Perch page: "The model consumes 5-second segments of audio sampled at 32kHz" and "The model outputs 1536-dimensional embeddings" | 2026-12-25 | yes |
| Perch 2.0: label scheme "iNaturalist taxonomy" | Perch page: "The predicted classes are detailed in the assets/labels.csv file, following the iNaturalist taxonomy." Perch paper, section 2.1: "we manually mapped the classes from Xeno-Canto and the Tierstimmenarchiv into the iNaturalist classes", and "In total the data contains 14,795 different classes" | 2026-12-25 | yes |
| Perch 2.0 licences: code Apache-2.0; weights Apache-2.0; training data `not stated` | Code: Perch Hoplite, file LICENSE, "Apache License Version 2.0, January 2004". Weights: Perch page, heading "License", "Licensed under the Apache License, Version 2.0", and the variation `perch_v2` is listed with "License Apache 2.0". Training data: the Perch page says the model "was trained on a combination of publicly available audio from Xeno-Canto, iNaturalist, Animal Sound Archive, and FSD50k"; neither it nor the Perch paper states a licence for that data | 2026-12-25 | yes |
| multispecies-whale 2: the model takes audio at 24000 Hz with 1 channel in windows of 5 s; embedding size 1280 | Whale page, "Overview": "when applied to a 5-second context window of 24kHz mono audio, outputs 12 scores". "Inputs": a tensor "of shape [batch_size, num_samples, num_channels], where it is required that num_channels = 1". "Advanced": the attribute `features` "produces feature vectors of shape [batch_size, 1280]" | 2026-12-25 | yes |
| multispecies-whale 2: label scheme `not stated`; licences: code `not stated`, weights Apache-2.0, training data `not stated` | Whale page. It lists the 12 classes by index, "0: Oo, 1: Mn, 2: Eg, 3: Be, 4: Upcall, 5: Bp, 6: Call, 7: Gunshot, 8: Echolocation, 9: Bm, 10: Whistle, 11: Ba", and names no scheme. "Terms of Use": "(The official license remains Apache 2.0.)"; the variation is listed with "License Apache 2.0". It names no licence for source code, and it cites the training data sets without a licence | 2026-12-25 | yes |
| The versions of one model family differ in the contract, so a family name does not fix it | BirdNET models page: BirdNET 3.0 has "32 kHz sampling rate" and "embedding size of 1280", BirdNET 2.4 has "48 kHz sampling rate" and "an embedding size of 1024", and of the older V2.3: "Embedding size of 1024 instead of 320" | 2026-12-25 | yes |
| Results of BirdNET 2.4 and of BirdNET 3.0 are not mixed in one project | BirdNET upgrading pages, "Do not mix results of BirdNET 3.0 and BirdNET 2.4": "Analyze all recordings of a project with the same model". Also "A classifier works only with the model it was trained on", and of embedding databases: "Search scores of the two kinds of database cannot be compared" | 2026-12-25 | yes |
| More than one checkpoint version in one analysis is a finding, for every model | The row above states it for two BirdNET models. No source read states it for models in general | 2026-12-25 | no: the helper applies a rule read for BirdNET to every model |
| Software resamples without being asked, and the resampler changes the scores | BirdNET models page: "recordings with another sampling rate are resampled". BirdNET upgrading pages: "The birdnet library resamples and band-pass filters the audio segment by segment. v2.4.0 did both on the whole file, with another resampler", and "On twenty field recordings at 32 kHz, about one detection in six above a confidence of 0.25 was found by only one of the two versions"; recordings at 44.1 kHz and above give the detections of v2.4.0. Perch page: "For audio with other sample rates, you can try resampling, pitch shifting (which has worked well for bats in some cases), or feeding in the audio in its native sample rate as an array of 160,000 values" | 2026-12-25 | yes |
| One model page describes several sets of files, and the loading call picks one | Perch page: "This version of the model requires Tensorflow >=2.20 and a GPU", "The perch_v2_cpu variant will run on a CPU", and under "Versions": "1 - Original release" and "2 - Same as original release, but fixes a directory structure issue". Its examples load the model by the name 'perch_v2' or by a handle that ends in /perch_v2/2. BirdNET+ repository, README: ten model files share one name, and "Report the model file and precision with your results so they stay reproducible" | 2026-12-25 | yes |
| A model page can contradict itself | Perch page: the embeddings before pooling "have dimensions (5, 3, 1536)" under "Model Details", and "with shape (16, 4, 1536)" in the description of the variation. Whale page: "outputs 12 scores" under "Overview", and "where it will always be true that num_classes = 1" under "Outputs" | 2026-12-25 | yes |
| Numbers are compared for equality, with no tolerance. Names, versions, label schemes and checkpoint versions are compared without regard to case, to the kind and the amount of white space and to control and format characters (Unicode categories Cc and Cf, such as a zero-width space, a byte-order mark and a soft hyphen), and the registry words `not stated` and `variable` are recognized in the same way | No source. The helper has no acceptance threshold of its own, so it accepts no difference between two numbers. That white space of every kind and control and format characters do not tell two names apart is chosen for this helper: a name copied from a web page carries them unseen | 2026-12-26 | no: chosen for this helper, not read in a source |
| Text that differs only in how an accented letter is written, as one code point or as a letter followed by a combining mark, is the same text. Text is decomposed before control and format characters are dropped and spaces are joined, and the result is compared as NFD(casefold(NFD(text))). That form is a fixed point: the tests check on generated text, and on every code point, that the form of a form is itself and that the NFC and NFD spellings of a text have one form | Unicode Standard Annex #15, "Unicode Normalization Forms", Unicode 18.0.0, revision 58, 12 August 2026, https://www.unicode.org/reports/tr15/ : canonical equivalence, with Normalization Form D as "Canonical Decomposition"; its Figure 1 shows the letter C with a cedilla as one code point and as the letter C followed by a combining cedilla. Python 3.13 documentation, "Unicode HOWTO", section "Comparing Strings", https://docs.python.org/3.13/howto/unicode.html : "the same set of characters can be represented by different sequences of code points", and for a caseless comparison the code `NFD(NFD(s1).casefold()) == NFD(NFD(s2).casefold())`, with NFD twice "Because there are a few characters that make casefold() return a non-normalized string, so the result needs to be normalized again". Library reference, "unicodedata", `unicodedata.normalize`, https://docs.python.org/3.13/library/unicodedata.html | 2026-12-26 | yes |
| Of a field of a registry entry the keys `value`, `source`, `checked` and `note` are read, and a licence is echoed with these four and no other key. A `note` is text or `null` | No source. Chosen for this helper, so that the output holds no value of the caller that is nested or that JSON cannot hold, as `docs/skill-contract.md`, "Cost", asks. Before, a licence was echoed whole, and the command prints each level of a nested value behind a wider margin: an input of 31 kB with a note of lists 600 deep gave an output of 6.6 MB | 2026-12-26 | no: chosen for this helper, not read in a source |
| A sample rate is above 0 and at most 1e9 Hz, a window above 0 and at most 1e10 s, and the number of channels and the embedding size are whole numbers from 1 to 1e15, declared or in a registry. A number outside its range is malformed input. No number is too small, because the helper only compares | No source. The ranges are those that `docs/skill-contract.md`, "Numeric ranges", gives for a rate in hertz, a time in seconds and a count. The largest values in the shipped registry are 48000 Hz, 5 s, 1 channel and an embedding of 1536 | 2026-12-26 | no: chosen for this helper, not read in a source |
| Text is blank when it holds no character that is shown, which is no printable character other than a space | No source. The rule is that of `docs/skill-contract.md`, "Text". Which characters are printable is decided by `str.isprintable` of the Python that runs the helper, from its Unicode Character Database | 2026-12-26 | no: chosen for this helper, not read in a source |
| Every entry of a registry is checked, whichever model is looked up, so a registry with one malformed entry is malformed. The order of the entries changes no outcome | No source. `docs/skill-contract.md`, "Order": malformed input is malformed wherever it stands. Before, only the entry that was looked up was checked beyond its name and version, so the same registry was accepted for one model and refused for another | 2026-12-26 | no: chosen for this helper, not read in a source |
| A contract field that the registry has as `not stated`, or a window it has as `variable`, is not compared, and the outcome is `undetermined` | No source. The BirdNET+ record states a variable length and also that some files take exactly 3 s, so the name and the version of the model do not fix a window | 2026-12-25 | no: chosen for this helper, not read in a source |
| The note on resampling is given when the sample rate of the recordings differs from the model input rate, and it decides nothing | No source for the rule. That resampling happens and matters is in the row on resampling above | 2026-12-25 | no: chosen for this helper, not read in a source |

Not read, so used for nothing: the page of the Kaggle variation `perch_v2_cpu`;
the code of the birdnet library that BirdNET-Analyzer 3.0.0 runs on; the
contents of the model files of any of the four models. The research notes
that proposed this skill were not used for any registry value.

The helper takes no acceptance threshold from any source. It compares what the
caller declares with what a model page states.
