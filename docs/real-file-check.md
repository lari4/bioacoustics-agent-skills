# Real file check

Checked on 2026-12-27. Each row is one file or one published value. The helper
was run with `python3 scripts/analyze.py INPUT.json` from the skill directory.
`tests/test_real_files.py` calls the helper's `analyze` in process instead. Two
of its tests run the command as well: one on a Raven table, and one on the
converter output in defect 7. An input error below is quoted without the
`Input error: ` that the command writes before it. Expected numbers in the
tests are computed from the file text or from the formula named in the
comment. They are not copied from a helper result.

No third-party annotation table is in this repository. The results below for
the Label-to-Cue, BirdNET-Lite and Stack Exchange files are of the real files,
which were run from a private copy. The tests use made-up tables of the same
shape, so their numbers differ from those in the rows. The fixtures are listed
in `tests/fixtures/real/SOURCES.md`.

`docs/field-guide.md` does not mention `annotation-format-conversion`. The
handoff below follows the README section "Before you analyse" and the
converter's Related skills: converter, then `inter-annotator-agreement` and
`detector-performance-evaluation`, then `score-threshold-calibration`. The
field guide was not edited.

## Files and published values

| Item | Address | Licence | Fetched | What the helper returned | Right? |
| --- | --- | --- | --- | --- | --- |
| Audacity point labels, Label-to-Cue, whole file, not committed | https://raw.githubusercontent.com/hornc/Label-to-Cue/master/examples/input_example_audacity_labels.txt | GPL-3.0 (`COPYING` of that repository) | 2026-12-27 | `finding`. Seven events, start equal to end, score null, recording from the caller. Reasons: one "start is not before end" per row, then "recording.duration_s is not given". | Right for the helper's rule. Audacity writes point labels on purpose. The rule was left as written. |
| Audacity manual extended example, not committed | https://manual.audacityteam.org/man/importing_and_exporting_labels.html | No licence found on the page | 2026-12-27 | `finding`. The point at 1 s is a finding. A frequency of -1 becomes null. The region 2.0–2.5 s with low -1 has low null and high 6334.588867. The region 3.0–3.5 s with high -1 has high null. | Right for those rules. The page was not committed. A made-up file with the same oddities and different numbers is in the fixtures. |
| Made-up Audacity frequency rows | none | none | n/a | `finding` when duration 10 s and rate 48000 Hz are declared. Event on line 1: 1–2 s, low null, high 1000. Event on line 3: 3–3 s, 500–500 Hz, which is the finding. | Right. The numbers are not from the manual. |
| BirdNET-Lite `result.csv`, whole file, not committed | https://raw.githubusercontent.com/birdnet-team/BirdNET-Lite/main/result.csv | CC BY-NC-SA 4.0 | 2026-12-27 | `undetermined`. Events null. Missing `Start (s)`, `End (s)`, `Confidence`, `File`, `Scientific name`, in that order. No lookalike reason. | Right. The helper splits on commas. This file uses semicolons and has no `File` column. It is BirdNET-Lite, not BirdNET-Analyzer. |
| BirdNET-Lite legal title, first line only | https://raw.githubusercontent.com/birdnet-team/BirdNET-Lite/main/LICENSE | CC BY-NC-SA 4.0 legal code | 2026-12-27 | `creative-commons-license-propagation`: `undetermined`, "not recognized". | Right for the helper. It reads a Creative Commons URL or an abbreviation that starts with `CC`. The spelled-out name is neither, with or without "International". `CC BY-NC-SA 4.0` is recognized. |
| NSNSD `exampleBirdNET1.RData` column names only | https://raw.githubusercontent.com/nationalparkservice/NSNSDAcoustics/main/data/exampleBirdNET1.RData | CC0 1.0 | 2026-12-27 | `undetermined`. The five Analyzer columns are missing, and `scientific_name` and `confidence` are named as lookalikes. Events null. | Right. `start` is not a lookalike of `Start (s)`, and `filepath` is not a lookalike of `File`. Rows were not decoded, so none were invented. |
| BirdNET-Analyzer 2.4.0 csv header only | `CSV_HEADER` in https://raw.githubusercontent.com/birdnet-team/BirdNET-Analyzer/v2.4.0/birdnet_analyzer/analyze/utils.py | MIT (Analyzer source) | 2026-12-27 | `undetermined`, "the table has a header row and no data rows". `Common name` is not carried. | Right. The source file has the header and no detection row. |
| Made-up row in the Analyzer 2.4 Audacity shape | `generate_audacity` in the same `utils.py` writes start, end, label, confidence to four decimals | none | n/a | `pass` with a declared duration. Score is null. `columns_not_carried` is `column 4`. Detector rejects the event until the caller copies 0.2500 onto `score`. With that copy, threshold 0.2, one matching interval: precision 1, recall 1. | Right. The skill already says to use the csv result when the score matters. No published Analyzer label file was found. |
| BirdNET-Analyzer 2.4 Kaleidoscope header only | `KALEIDOSCOPE_HEADER` in the same `utils.py` | MIT (Analyzer source) | 2026-12-27 | As `birdnet`: the five required columns are missing, and `scientific_name` and `confidence` are lookalikes. As `raven`: missing `Begin Time (s)` and `End Time (s)`. Format `kaleidoscope`: input error, format must be raven, audacity or birdnet. As `audacity`: input error, the line is not a number. | Right. This is not a Wildlife Acoustics `id.csv` or `cluster.csv`. No such file with a licence that allows redistribution was found. The user-guide PDF was not committed. |
| BirdNET-Analyzer 2.4 Raven header only | `RAVEN_TABLE_HEADER` in the same `utils.py` | MIT (Analyzer source) | 2026-12-27 | `undetermined`, header and no data rows. `Confidence`, `Common Name`, `Species Code` and `View` are not carried. `Begin Path` is the file column. There is no `Begin File`. | Right. Confirms the gotcha that a Raven `Confidence` column is not the event score. |
| Stack Exchange Raven table, PC, reconstructed, not committed | https://bioacoustics.stackexchange.com/questions/1933 by selene | CC BY-SA 4.0 | 2026-12-27 | Without a duration or a rate: `undetermined`, both "not given" reasons, three events still returned. With declared 120 s and 48000 Hz: `pass`, `rows_collapsed` 0. Recording is `241017_110039.wav` from `Begin File`, not the path and not the name the caller supplied. Start is the file offset. In this paste the offset equals the begin time, so the end equals `End Time (s)`. Labels are `m`, `l`, `l` from `Quality`. Score is null. `View`, `Begin Path` and `End File` are not carried. | Right. The HTML had no tabs. Date and clock columns were dropped because their split was ambiguous. 120 s and 48000 Hz are not in the table. The highest frequency in the file, 15206.296 Hz, is under 24000 Hz. |
| Stack Exchange Raven table, Mac, reconstructed, not committed | Same question, the Mac paste | CC BY-SA 4.0 | 2026-12-27 | `pass` with the same declared limits. The file offset is shorter than `Begin Time (s)`, so the end is the offset plus the selection length, not the end cell. Label is null. Detector then rejects the events: a label must be text. | Right. There is no annotation column in the paste. |
| Made-up Raven table, two views, no `Begin File` | none | none | n/a | `pass` with a declared name, 10 s and 48000 Hz. Two rows of selection 1 collapse to one event (`rows_collapsed` 1). The recording is the supplied name. | Right for the collapse rule. No published two-view table was found. The Cornell manual was not committed. |
| Made-up Raven table, two files, no file offset | none | none | n/a | Not converted. With `source_files` 1: "the rows are of 2 recordings and there is no File Offset (s)". With `source_files` 2: "source_files is above 1 without Begin File and File Offset (s)". | Right. Both sentences are the stated rule. |
| Xeno-canto API licence strings | https://xeno-canto.org/explore/api | Page licence not stated. Two identifiers only. | 2026-12-27 | `https://creativecommons.org/licenses/by-nc-sa/4.0/` is CC BY-NC-SA 4.0. `CC-BY-NC-4.0` is CC BY-NC 4.0. With commercial, modify and redistribute all false: `pass`. | Right. Those are the only two licence strings in the page that was fetched. |
| Xeno-canto recording metadata | https://xeno-canto.org/134880 was not read | n/a | n/a | A made-up JSON object passed as format `xeno-canto` raises "format must be raven, audacity or birdnet". | Right. The format is not accepted. The API needs a key since 2025-10-10. No key was used. The recording page presented a proof-of-work wall. |
| MPL TM 645, SoundTrap ST500, factory figures | https://www.cetus.ucsd.edu/docs/reports/MPLTM645-2019.pdf | PDF not committed; copyright not checked | Extracted earlier; not re-downloaded as a file | Unit `dB re 1 µPa/V` is an input error. `+177` as `dB re 1 V/µPa` is a finding and the levels are null. Sensitivity -177.0 with the sheet's gain -1.8 gives 178.8. The same sensitivity with gain +1.8 gives 175.2, which is 177.0 - 1.8 by our sum. Outcome is `undetermined` when uncertainties are left out, and the level is still returned. | The arithmetic matches the helper's formula: level = -M - gain at 0 dB re 1 V, water, zero-to-peak, p0 = 1 µPa. The memo gives hydrophone calibrations from 177.0 to 177.2 dB re 1 µPa/V, of which 177.0 is the lowest, and end-to-end calibrations of ~175 dB re 1 µPa/V. It does not write 175.2. Copying the sheet's -1.8 into `gain_db` does not give a level near 175. The formula was not changed. The skill already forbids entering an end-to-end figure as the sensitivity. |
| BirdNET 2.4 registry | https://birdnet-team.github.io/BirdNET-Analyzer/stable/models.html , Zenodo 15050749, Analyzer README | n/a | 2026-12-27 | Declaring 48000 Hz, 3 s, 1 channel, embedding 1024: `undetermined`. No mismatches. `channels` and `label_scheme` are `not stated` and are skipped. Weights value stays `primary sources conflict`. Code MIT. Training data `not stated`. | The opened pages agree with the values that were re-read. models.html and the README still say CC BY-NC-SA 4.0 for BirdNET 2.4. Zenodo still says Creative Commons Attribution Non Commercial 4.0 International. The 32 kHz line on models.html is under BirdNET 3.0, not 2.4. The registry was not changed. |
| BirdNET+ 3.0.1 registry | https://zenodo.org/records/24362980 and the birdnet-V3.0-dev README | n/a | 2026-12-27 | Not a separate helper run. The Zenodo text still says mono 32 kHz, variable length, Taxonomy v0.5 (Nov 2026), and Apache License 2.0 for the weights. The README still says embeddings are 1280-d. | Agrees with the registry. No change. The models.html location-model line says Geomodel V3.0.4 and 14,082 classes. Zenodo still says Geomodel V3.0.5 has 14,057 classes. That count is not a registry field. |
| Perch 2.0 registry | https://arxiv.org/html/2508.04665v2 | Paper HTML. Kaggle card body was not in the fetched page. | 2026-12-27 | Not a separate helper run. The paper says monaural audio at 32 kHz, segments of 5 s (160,000 samples), spatial shape (5, 3, 1536), and a 1536-dimensional mean embedding. Training data named there: Xeno-Canto, iNaturalist, Tierstimmenarchiv, FSD50K. The string "(16, 4, 1536)" is not in that HTML. perch-hoplite `LICENSE` is Apache License 2.0. | The paper-backed fields agree. The Kaggle page (https://www.kaggle.com/models/google/bird-vocalization-classifier) came back as a JavaScript shell, so the label scheme and the weights licence were not re-read. The registry was not changed and the checked date was not moved. |
| multispecies-whale 2 registry | https://www.kaggle.com/models/google/multispecies-whale | n/a | 2026-12-27 | Not a separate helper run. The fetched page is a JavaScript shell. The model-card text was not in it. | Not re-checked. The registry was not changed. |
| Detector handoff from the PC reconstruction | The three events that the converter returned for the PC table above | CC BY-SA 4.0 for the times and labels | 2026-12-27 | The events were passed on as returned. With a caller-supplied score of 0.9 on each event, IoU threshold 0.5 and score threshold 0.5: `pass`. Pooled precision, recall, F1 and average precision are 1. Label `m` has 1 true positive. Label `l` has 2. The two `l` intervals do not overlap. Wilson 95% lower bounds, for 1, 2 and 3 hits out of the same counts, are 0.206549, 0.34238 and 0.438503. | Right for identical intervals. The score 0.9 is not in the Raven table. |
| Agreement handoff | The Quality column `m`, `l`, `l` | CC BY-SA 4.0 for those three letters | 2026-12-27 | Passing the converter object is an input error, `'labels'`: that key is missing. One rater is an input error, "labels must hold two or more raters, each under one name". A second list `l`, `l`, `l` that is not a real annotator gives alpha 0, kappa 0 and observed agreement 2/3, and a finding when `minimum_alpha` is 0.8. | The shape check is right. This is not an agreement between two people. No second real labelling of these selections was found. |

## Defects

Each one is shown by the smallest input named here. None of them was patched.
The converter was not changed. The model registry was not changed. The other
nine helpers were not changed. No test uses `expectedFailure`: the assertions
are the behaviour the skills already state, and that behaviour is what the
helpers return.

1. Audacity point labels are findings. Smallest input is one label line with
   equal times: `0.000000`, a tab, `0.000000`, a tab, `Opening mark`.
   Audacity writes the start and the end equal. The skill says both Audacity
   and Raven allow that and that the helper reports a finding. The rule
   disagrees with the file. It was left in place. With a recording name
   filled in, `detector-performance-evaluation` then raises `start_s must be
   below end_s`.

2. A BirdNET-Lite result is not a BirdNET-Analyzer csv. Smallest input is the
   header line `Start (s);End (s);Scientific name;Common name;Confidence`.
   The outcome is `undetermined` and the events are null. The skill says
   `birdnet` is the comma-separated Analyzer result. Semicolons were not added.

3. Kaleidoscope and Xeno-canto are not formats. Smallest Kaleidoscope input is
   the Analyzer 2.4 header line that starts `INDIR,FOLDER,IN FILE,OFFSET`.
   Format `kaleidoscope` is an input error. Smallest Xeno-canto input is a
   JSON object and format `xeno-canto`, which is the same input error. No
   Wildlife Acoustics `id.csv` was found to commit.

4. The score is not carried from a Raven `Confidence` column or from the
   fourth column of an Audacity label line. Smallest Audacity input is
   `0.000000`, tab, `3.000000`, tab, `Species example`, tab, `0.2500`.
   The event score is null, and the detector says the score must be a number
   until the caller copies 0.2500. The skill already says to use the csv
   result when the score matters. The Analyzer 2.4 Raven header lists
   `Confidence` and the converter reports it in `columns_not_carried`.

5. Copying MPL TM 645 literally does not reproduce its end-to-end level.
   Smallest input: `medium` water, `rms_fraction_fs` 1, `peak_fraction_fs` 1,
   `adc_full_scale_v` 1, `full_scale_convention` zero-to-peak, sensitivity
   -177.0 `dB re 1 V/µPa`, `gain_db` -1.8, `averaging_window_s` 1 and
   `band_hz` [250, 1000]. Without the window or the band every level is null.
   The level is 178.8. The memo's end-to-end figure is
   ~175 dB re 1 µPa/V. A level near it, 177.0 - 1.8 = 175.2 by our sum,
   appears only when `gain_db` is entered as +1.8. The unit `dB re 1 µPa/V`
   is refused, and +177 in `dB re 1 V/µPa` is a finding with no level. The
   formula was left as written. The skill already says not to enter an
   end-to-end figure such as -175.2 dB re FS/µPa as the sensitivity.

6. The spelled-out name of a Creative Commons licence is not recognized.
   Smallest input is the BirdNET-Lite title line, "Creative Commons
   Attribution-NonCommercial-ShareAlike 4.0 International". The outcome is
   `undetermined`, "not recognized", and it stays so without the word
   "International". The helper reads a URL or an abbreviation that starts with
   `CC`, such as `CC BY-NC-SA 4.0`. The short forms and the deed URL that the Xeno-canto API page writes are recognized.

7. Converter output is not an input to `inter-annotator-agreement`. Smallest
   input is the converter's object: it has no `labels` key, and the command
   ends with `Input error: 'labels'`. The events become an agreement input only after
   someone builds one list of ratings per rater. One real rater is not enough.

## Not run

These four skills had no real input in hand. Nothing was invented in order to
report a pass.

- `recorder-clock-alignment`. No clock log or pair of recorder clocks from a
  published deployment was opened.
- `tdoa-localization`. No arrival-time table from a published array was opened.
- `score-threshold-calibration`. It needs detections that a person checked,
  each as a score and an outcome. The PC reconstruction has no scores, and no
  hand-checked set was found. The detector handoff above is not that input.
- `pretraining-contamination-audit`. No list of evaluation recordings paired
  with a training-data description was opened. The registry still says the
  training-data licence is `not stated` for every model that was re-read.

`model-input-contract-check` was run for BirdNET 2.4 against the shipped
registry. It was not run as a pass/fail of Perch or the whale model, because
the Kaggle card text was not in the pages that came back.

## Decisions

- The repository is MIT and its fixtures are invented. The Label-to-Cue file
  (GPL-3.0), the BirdNET-Lite result (CC BY-NC-SA 4.0) and the two Stack
  Exchange tables (CC BY-SA 4.0) were therefore run but not committed. Made-up
  tables of the same shape stand in for them in the tests. The Cornell Raven
  manual, the Wildlife Acoustics guide, the Audacity manual and the MPL TM 645
  PDF were not committed either.
- The Stack Exchange HTML has no tabs, and the date and clock columns do not
  split cleanly. The tables that were run are partial reconstructions without
  those columns.
- The field guide does not chain the converter. The handoff follows the README
  and the converter's Related skills. The field guide was not edited to make
  a chain that is not there.
- Point labels, semicolon files, Kaleidoscope files, lookalike headers and the
  calibration sign were recorded. They were not treated as bugs to patch,
  because each one is the rule the skill already states, or a format the
  skill does not accept.
- The model registry was not edited. Every contract field that was re-read on
  an opened page agreed with it. The Kaggle card bodies were not re-read, so
  the checked date was not moved.
- `R` is not installed. The NSNSD RData numeric cells were not decoded. A
  header-only CSV of the `names` attribute was committed instead of invented
  detection rows.
- No second real annotator was found. The agreement number in the test is a
  shape check with one invented rater. It is not a measured agreement.
