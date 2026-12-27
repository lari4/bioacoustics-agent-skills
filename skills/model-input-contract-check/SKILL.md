---
name: model-input-contract-check
description: "Compare the declared inputs of an audio model with a registry entry for its exact version. Use when checking that sample rate, window length, channels, embedding size and label scheme fit BirdNET, Perch or another model before a run, or when looking up its licences. Not for planning a BirdNET run (use birdnet-analysis) or for ranking clips by Perch embeddings (use perch-embeddings)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Model input contract check

Compare the declared inputs of an audio model with a registry entry for its
exact version.

## Input contract

Supply two required keys. Neither may be `null`:

- `model`: an object with `name` and optionally `version`, each a name (see
  below). Give the full version, such as `2.4`. Leave `version` out or give
  `null` when you know only the family name, such as `BirdNET`. The outcome
  is then `undetermined`. Other keys of `model` are ignored.
- `declared`: an object with what your pipeline does. Each of its five keys is
  optional, and these five are the contract fields:
  - `model_input_sample_rate_hz`: the sample rate, in hertz, of the array that
    is handed to the model, after any resampling. A number above 0 and at
    most 1e9, which is 1000000000.
  - `window_s`: the length, in seconds, of one array handed to the model. A
    number above 0 and at most 1e10.
  - `channels`: the number of channels of that array. A whole number from 1
    to 1e15.
  - `embedding_size`: the length of the embedding vector that the rest of the
    pipeline expects. A whole number from 1 to 1e15.
  - `label_scheme`: the name of the scheme that the pipeline takes the class
    labels to follow.

  A contract field that is left out or `null` is not compared, and the outcome
  is `undetermined`. Other keys of `declared` are ignored, so a misspelled key
  counts as left out.

Three more keys are optional. They are not checks by themselves, so leaving
them out, or giving `null`, does not make the outcome `undetermined`:

- `recording_sample_rate_hz`: the sample rate of the recordings, a number
  above 0 and at most 1e9. It is used only for a note on resampling.
- `checkpoint_versions`: a list of the versions of the model files that
  produced the scores or embeddings of one analysis, each a name. An empty
  list is malformed.
- `registry`: a registry that replaces the one shipped with this skill, in
  the format of `references/model-registry.json`.

The helper reads a registry as follows. `models` is a list of entries. Each
entry has `name` and `version`, each a name, `contract` with the five
contract fields and `licenses` with `code`, `weights` and `training_data`.
Each of these eight is an object with `value`, `source` and `checked`, and may
have a `note`. `source` and `checked` are names, and a `note` is text of any
kind or `null`. The helper reads these four keys and no other key of a field.
A contract value is a number or a name of the kind described above, in the
same range, or `not stated`, or `variable` for a model that fixes no value.
These two words are recognized as names are matched (see Local check), by
their look and without regard to the case of their letters, and in no other
spelling. The shipped registry uses `variable` only for the window of a
model that takes input of any length. A licence value is any name.

The ranges are far wider than any model has, and a number outside its range
is malformed input. The helper only compares numbers, so no number is too
small for it. A whole number, declared or in a registry, may be written as a
float, such as `1.0` or `2e3`, as pandas writes a column that holds nulls.
It is read as the whole number and written back as one, so a declared
`256.0` is the `256` of an entry. `1.5` is no whole number.

A name is 1 to 1000 characters, each of one of three kinds:

- A character that shows. It is part of a name at any place.
- A space: the space U+0020 or one of the 16 other characters of the Unicode
  category Zs, such as the no-break space U+00A0 and the ideographic space
  U+3000 of a Japanese keyboard. Any number of them may stand together.
- A joiner: U+200C or U+200D, which Persian and Sinhala words are spelled
  with.

A space or a joiner is part of a name between two other characters and not
at either end of it. Everything else is no part of a name: a tab, a line
end, a zero-width space, a soft hyphen, a byte-order mark and every other
control or format character, and the characters that Unicode does not draw
and that Python still calls printable. These are the grapheme joiner U+034F,
the variation selectors (those of an emoji, of Mongolian and of a Han
variant alike), the Hangul fillers and the Khmer inherent vowels, and with
them the blank Braille pattern U+2800. A text with such a character is
malformed, and the error names the first one by its place and its code
point: `model.name: character 7 of 14, U+00AD, is no part of a name`, with
`at an end of it` after these words for a space or a joiner at an end. The
helper does not trim or repair a name, so ` 2.4` with a space before it is
not read as `2.4`. A name is read in the Unicode form NFC, in which the 1000
characters and the place in an error are counted, and the output carries it
in that form, with its spaces and joiners as they were written: an accented
letter written as one character and the same letter written with a
combining mark are one name. Which characters show is what the Python that
runs the helper knows, so a character newer than its Unicode tables does not
show. The spaces and the joiners are fixed lists.

The command reads the file more strictly than JSON asks. A key that one
object holds twice is malformed, and so is a number with a decimal point or
an exponent that a floating-point number does not hold, such as `1e-400`,
`1e400` or `0.10000000000000001`. The rule is under "Helper" in
`docs/skill-contract.md` of this repository. A file that starts with a byte
order mark, as programs on Windows write one, is read as the file without
it. The shipped registry is read by the same two rules, but a byte order
mark at its start is malformed.

These are malformed: a `model` or `declared` that is not an object; a `model`
without `name`; a name, a version, a label scheme, a checkpoint version, a
`source` or a `checked` that is no name, such as a blank one or one that is
not text; a declared value of the wrong type, such as a sample rate given
as text or as `true`, or `channels` given as `1.5`; a number that is 0,
negative, not finite or above its range; a registry that is not an object or
has no list `models`; an entry of it without `name` and `version`, or with
the name and version of another entry as names are matched, such as in
other capitals or with two spaces for one, or one that
lacks `contract`, `licenses`, one of the eight fields or one of their three
keys, or holds a value of the wrong type or outside its range, or a `note`
that is not text. Every entry is checked, whichever model is looked up: a
registry with one malformed entry is malformed.

Follow `examples/input.json`.

## Procedure

1. Write down what the pipeline does, from its code and not from memory: the
   rate, length and channels of the array that reaches the model, the size of
   the embedding it stores, and the label scheme it assumes.
2. Find the full version of the model in the file that is loaded, the loading
   call or the log of the run. A family name is not a version.
3. List in `checkpoint_versions` every version that produced scores or
   embeddings of the analysis.
4. Run the local check.
5. For each mismatch, open the page in `source` and decide whether the
   pipeline or the declaration is wrong. Fix it and run the check again.
6. Read the three licences before you use the model, and open their sources.
   The helper echoes them and does not judge them.

The shipped registry, `references/model-registry.json`, was checked on
2026-12-25. It holds BirdNET 2.4, BirdNET+ 3.0.1 (which BirdNET-Analyzer
calls BirdNET 3.0), Perch 2.0 and multispecies-whale 2. If the model has had a
release since that date, or the registry does not hold your version, open the
model page yourself, write an entry from what it states, with its address and
the date, and supply it in `registry`. Do not fill a field from memory: write
`not stated` where the page is silent.

The source of every registry value and of every rule is in
`references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. In that
invented example a pipeline declares a 2 s window for version 1.2 of an
invented model whose registry entry states 3 s. The other four fields agree;
the label scheme differs in capitals only. The recordings have 44100 Hz and
the model takes 22050 Hz, so the note on resampling is given.

The helper finds the entry whose name and version equal those of `model`. It
compares each declared contract field with the value of the entry. Numbers
must be equal, with no tolerance: 3 equals 3.0, and 2.9999999 does not.

Names are matched by their look and without regard to the case of their
letters, and in no other way. This holds for model names, versions, label
schemes, checkpoint versions and the words `not stated` and `variable`. Two
names that a reader could not tell apart are one name. The look of a name
is the name without its joiners and with each run of spaces as one space
U+0020: `BirdNET  Analyzer` with two spaces, or with a no-break space, is
`BirdNET Analyzer`, and a version with a joiner in it is the version
without it. Two names are the same when their second forms are equal. The
second form is for matching only and is made from the look of the name as
it was read, in NFC: the look is decomposed (Unicode form NFD), its case is
folded, so capitals and small letters are the same, and the result is
decomposed again. The second form of a second form is itself. Nothing else
is ignored: `v2.4` is not `2.4`, `BirdNET-Analyzer` is not
`BirdNET Analyzer`, and `BirdNETAnalyzer`, without the space, is neither.
The output carries each name as it was written, not its look. How the case
of a letter folds comes from the Unicode data of the Python that runs the
helper.

The order of the entries in a registry, of the keys in an object and of the
versions in `checkpoint_versions` changes nothing in the output but the
order in which a reason lists the models and versions of the registry, which
is that of its entries. A reason names each checkpoint version once, in the
first of its spellings by code point, and the versions in the order of
their code points.

The output holds:

- `model`: the `name` and `version` as given, in NFC; `version` is `null`
  when it was not given.
- `mismatches`: one object for each contract field that differs, with
  `field`, the `declared` value, the `registry` value and the `source` of the
  registry value. The values keep the units of their fields, hertz and
  seconds, a name is in NFC, and the number of channels and the embedding
  size are whole numbers, also when they were written as floats.
- `skipped`: the contract fields that were not compared, in the order above.
- `licenses`: the `code`, `weights` and `training_data` fields of the entry,
  each with its `value`, `source` and `checked` in NFC, and its `note` as it
  was written where it has one. No other key of a field is echoed. `null`
  when no entry was found. A value may be `not stated`, or
  `primary sources conflict` when two primary pages name different licences.
  No licence value changes the outcome.
- `mixed_checkpoints`: `true` when `checkpoint_versions` lists more than one
  version, `false` when it lists one, also several times or in spellings
  that are matched as one name, and `null` when the list was not given. The
  list is not compared with `model.version`.
- `resampling_note`: text when `recording_sample_rate_hz` differs from the
  model input rate, otherwise `null`. The model input rate is the one the
  entry states, or the declared one when no entry states a rate. The note
  decides nothing.

The outcomes are:

- `finding`: a declared contract field differs from the entry, or
  `checkpoint_versions` lists more than one version.
- `undetermined`: a comparison could not be made, for one of these reasons:
  - the model is not in the registry, or not in that version;
  - `model.version` was not given;
  - a contract field was not declared;
  - the entry has `not stated` or `variable` for a contract field.

  Without an entry no field is compared, and `skipped` lists all five. The
  reason names the models and versions that the registry holds, so a name
  written another way can be found there.
- `pass`: all five contract fields were compared and agree, and
  `checkpoint_versions` was not given or lists one version.

`reasons` names every mismatch, then mixed checkpoints, then every comparison
that was skipped.

## Interpretation and handoff

A `pass` shows that five declared numbers and names agree with what the model
page stated on the date in the registry. It does not show that the pipeline
does what was declared, that the model suits the species or the recorder, or
that the licence allows the use.

A `finding` for a mismatch says that the declaration and the registry differ.
It does not say which is right. A model page can be wrong or out of date, so
open the source before you change the pipeline.

A `finding` for mixed checkpoints says that scores or embeddings of more than
one version are in one analysis. Run all recordings again with one version
before you compare them.

An `undetermined` outcome for a field that the registry does not state is a
fact about the model page, not about your pipeline. Look for the value in the
model files or ask the authors, and report that the page is silent.

A weights licence of `primary sources conflict` or `not stated` is not
permission. Ask the publisher which licence applies before you redistribute
the model or use it commercially.

Return the model name and full version, the declared values and where each
was read, the registry date, the whole output, and for each licence the page
that states it.

## Related skills

- `birdnet-analysis`: when planning a BirdNET run or filtering its exported
  detections, after the inputs fit the model.
- `perch-embeddings`: when extracting Perch embeddings or ranking clips by
  their similarity, after the inputs fit the model.
- `pretraining-contamination-audit`: when asking whether the model may have
  seen the evaluation recordings in training.

## Gotchas

- Ten rows of `references/sources.md` are marked `no`. The rules of the
  comparison are the helper's own: no tolerance for numbers, and names by
  their look and without regard to case. So are the rule that a field the
  registry does not state, or states as `variable`, makes the outcome
  `undetermined`, the note on resampling, the range of each number, the form
  of a name, what the command refuses when it reads the file, the four keys
  of a registry field that are read, the check of every entry of a registry,
  and the spelling and the order in which checkpoint versions are named. The
  source read says for BirdNET 2.4 and BirdNET 3.0 that results of two
  versions must not be mixed; the helper applies this to every model.
- A registry of your own is checked whole. One entry with a missing field or
  a sample rate written as text makes every lookup fail with an input error
  that names the entry by its place in the list, also a lookup of another
  model. Correct the entry or take it out.
- The registry holds what a page stated on one day. A new release can change
  the files and keep the name: version 3.0.1 of BirdNET+ replaced 3.0 six days
  later with the same weights, and renamed an output of some of its files.
- A wrapper may resample without saying so. BirdNET-Analyzer resamples
  recordings whose sample rate is not that of the model. Its version 3.0.0
  resamples segment by segment and with another resampler than its version
  2.4.0, and scores recordings below 44.1 kHz differently with BirdNET 2.4:
  on twenty field recordings at 32 kHz about one detection in six above a
  confidence of 0.25 was found by only one of the two software versions.
  Declare the rate of the array that reaches the model, and record which
  software and which version of it resampled.
- The loading call decides which files run, not the title of the model page.
  The Perch page describes the variation `perch_v2`, which needs a GPU, names
  a second variation, `perch_v2_cpu`, and lists two versions of the first.
  Its example code picks one of them by a name or by a handle that ends in a
  version number. Read the version off the call in your own code.
- A model page can contradict itself. The Perch page gives the shape of the
  embedding before pooling as (5, 3, 1536) in one place and as (16, 4, 1536)
  in another. The whale model page says the model outputs 12 scores and, in
  its description of the output, that the number of classes is 1.
- The licence of the code is not the licence of the weights. BirdNET-Analyzer
  is under the MIT licence, while the BirdNET 2.4 model is under a
  non-commercial Creative Commons licence. Its pages disagree on which one:
  the documentation says CC BY-NC-SA 4.0 and the Zenodo record of the model
  files says CC BY-NC 4.0.
- None of the four model pages states a licence for the training data. A
  licence for the weights says nothing about the recordings they were
  trained on.
- BirdNET+ 3.0.1 takes input of any length, so the registry has `variable`
  for its window and the outcome is `undetermined`. Its page adds that some
  exported files take exactly 3 s, and BirdNET-Analyzer runs it on 3 s
  segments. Report the window you used and the file you loaded.
- `not stated` means that the pages read do not state the value. The model
  may still have one: the BirdNET 2.4 pages give no number of channels.
- A label scheme is compared as a name. Two pipelines that both declare
  `iNaturalist taxonomy` can still differ in the version of that taxonomy and
  in the class list.
- The embedding size does not identify the model. BirdNET+ 3.0.1 and the
  whale model both have 1280.
