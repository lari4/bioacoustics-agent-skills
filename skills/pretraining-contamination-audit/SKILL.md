---
name: pretraining-contamination-audit
description: "Classify evaluation recordings by whether a pretrained model may have seen them in training. Use when checking whether test recordings from Xeno-canto, iNaturalist or another archive were uploaded before the training data cutoff of BirdNET, Perch or another model. Not for recordings shared between train and test splits (use data-leakage-audit) or for model inputs (use model-input-contract-check)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Pretraining contamination audit

Classify evaluation recordings by whether a pretrained model may have seen them
in training.

## Input contract

Supply three required keys. None may be `null`:

- `model`: an object with `name` and optionally `version`, each a name as
  described below. Both are echoed and decide nothing. Other keys of `model`
  are ignored.
- `evaluation`: the recordings you evaluate the model on, as a list of
  objects. An empty list is malformed. Each object has three required keys:
  - `archive`: the archive the recording was published in, as a name with at
    least one letter or digit.
  - `catalog_id`: its catalogue number in that archive, as a name or as a
    whole number from 0 to 1e15. It is echoed and not compared. A whole
    number may be written as a float, such as `1041.0`, as pandas writes a
    column that holds nulls: it is read as the whole number and written back
    as `1041`. A larger whole number is not exact in the floats that other
    readers of JSON use, so write a longer identifier as text.
  - `uploaded`: the day the recording was uploaded to the archive, as
    `YYYY-MM-DD`, from `0001-01-01` to `9999-12-31`. Give `null` when you do
    not know it. The key itself must be there.
- `training_sources`: what the documentation of the model says it was trained
  on, as a list of objects. An empty list is malformed. Each object has two
  required keys:
  - `archive`: the name of a training archive, as above.
  - `cutoff`: the last day on which data were collected from that archive
    for training, as `YYYY-MM-DD` in the same range. Give `null` when the
    documentation states no date. The key itself must be there. Where the
    documentation gives only a month, enter the last day of that month.

  The same archive may be listed more than once, for instance once for each
  training set that draws on it. Every entry of an archive counts, in any
  order.

One key is optional:

- `sources_complete`: `true` only when the documentation of the model lists
  every training archive. `false`, `null` and leaving the key out all mean
  that the list is not known to be complete.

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
helper does not trim or repair a name. A name is read in the Unicode form
NFC, in which the 1000 characters and the place in an error are counted,
and the output carries it in that form, with its spaces and joiners as they
were written: an accented letter written as one character and the same
letter written with a combining mark are one name.

Two archive names are the same when they hold the same letters, combining
marks and digits, whatever the case of the letters. So `Xeno-canto`,
`xeno canto` and `XenoCanto` are one archive. A joiner and a space of any
kind are none of the three, so two archive names that differ only in
joiners, in the number of their spaces or in the kind of a space are one
archive too, as a reader takes them to be. The name and the version of the
model and a `catalog_id` are echoed and compared with nothing. The helper
compares an archive in a second form, which is made for matching only and
is not in the output. It reaches that form in this order:

1. The name is decomposed (Unicode NFD). An accented letter may be written as
   one character or as a letter followed by a combining mark: both spellings
   are one name.
2. Every character that is not a letter, a mark or a digit is dropped, wherever
   it stands. A mark that is written after a space or a hyphen counts with the
   letter before it.
3. What is left is decomposed again, its case is folded, and the result is
   decomposed once more. This is how the Unicode Standard matches text without
   regard to case.

The second form of a name that is already in that form is that name. The
accent itself is part of the name, so `São Paulo` and `Sao Paulo` are two.
Nothing else is taken for the same: `xeno-canto.org` is another name, and so
is the second name of an archive that has two.

Two rare cases follow from the order of the steps:

- A symbol that Unicode writes with a combining mark leaves that mark behind.
  The Greek dialytika tonos (U+0385) is a diaeresis (U+00A8) with an acute
  accent, so `a` followed by U+0385 is the name `á`. The plain acute accent
  (U+00B4) and the diaeresis alone are dropped whole.
- Case folding turns the Greek iota subscript (U+0345) into the letter iota.
  The helper decomposes a name and drops its separators before it folds, so
  an accent on a letter with a subscript stays with that letter. A program
  that folds or capitalizes such a name without decomposing it first, as
  `str.casefold()` and `str.upper()` of Python do, can move the accent to
  the iota, and the result is another name. Enter a name as the archive
  writes it, not folded.

A date is accepted only as `YYYY-MM-DD`. These are malformed: `20210701`,
`2021-7-1`, `2021-07`, a date with a time, a year `0000`, and a day the
calendar does not have, such as `2021-02-30`. Also malformed: an item or a
source that is not an object or lacks a key; an archive that is not a name
or has no letter and no digit; a `catalog_id` that is neither a name nor a
whole number from 0 to 1e15, such as `1.5` or `-1`; a `sources_complete`
that is not `true`, `false` or `null`; a `model` that is not an object or
has no `name`; a model name or a version that is not a name.

The command reads the file more strictly than JSON asks. A key that one
object holds twice is malformed, and so is a number with a decimal point or
an exponent that a floating-point number does not hold, such as `1e-400`,
`1e400` or `0.10000000000000001`. The rule is under "Helper" in
`docs/skill-contract.md` of this repository. A file that starts with a byte
order mark, as programs on Windows write one, is read as the file without
it.

The helper does not look for a recording that is listed twice. Each entry of
`evaluation` is classified and counted.

Follow `examples/input.json`.

## Procedure

1. Name the model and its full version. The training data change from one
   version to the next.
2. Open the documentation of that version and list every archive it names as
   a training source, with the day its data were collected up to. Enter `null`
   where the documentation gives no date. Do not fill in a date from memory.
3. Set `sources_complete` to `true` only if the documentation says that the
   list is the whole training data.
4. For each evaluation recording, look up the archive it was published in,
   its catalogue number there and the day it was uploaded. Take the day of
   upload, not the day of recording. Write each archive the way you wrote it
   in `training_sources`.
5. Run the local check.
6. Take the `likely-seen` recordings out of the evaluation set, or report the
   result with and without them.
7. Resolve each `unknown` recording by finding the missing date, or treat it
   as `likely-seen`.
8. Hand the `after-cutoff` recordings to `data-leakage-audit` with their
   recordists and sites. An upload date cannot show those.

What two model sources stated when they were read on 2026-12-25:

- BirdNET+ 3.0.1, from its Zenodo record. Data from five public archives were
  collected up to these days: Macaulay Library 2026-03-17, iNaturalist
  2026-01-12, Xeno-canto 2026-01-06, Animal Sound Archive Berlin
  (Tierstimmenarchiv) 2025-04-23 and Observation.org 2024-12-28. The record
  adds that the training data also included non-public collections, which it
  does not name. The list is therefore not complete.
- Perch 2.0, from its paper. The model was trained on four datasets:
  Xeno-canto and iNaturalist, both downloaded in March 2025; the
  Tierstimmenarchiv, collected in April 2025; and FSD50K, for which the paper
  gives no date. Entered by the rule above, the cutoffs are 2025-03-31,
  2025-03-31, 2025-04-30 and `null`. The paper names these four datasets and
  no other.

Read the documentation again for any other version, and for these two if they
have been revised since that date. Every statement above and every rule of the
helper has a row in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. In that
invented example a model was trained on one archive up to 2024-06-30 and on a
second archive without a stated date, and the list is declared complete. Of
four evaluation recordings, one was uploaded to the first archive before the
cutoff, one after it, one comes from the second archive and one from an
archive that is not a training source. Each gets another class.

The helper gives every item exactly one class, the first of these that
applies:

1. `not-in-declared-sources`: no training source names the archive of the
   item, and `sources_complete` is `true`.
2. `unknown`: no training source names the archive.
3. `likely-seen`: `uploaded` is a date, and at least one training source of
   the archive has a cutoff on or after it. An upload on the day of the cutoff
   counts.
4. `unknown`: `uploaded` is `null`, or at least one training source of the
   archive has a `null` cutoff.
5. `after-cutoff`: what remains. The item was uploaded later than the cutoff
   of every training source of its archive.

The output holds:

- `model`: the `name` and `version` in NFC; `version` is `null` when it was
  not given.
- `counts`: the number of items in each of the four classes. All four keys are
  always there.
- `items`: one object for each entry of `evaluation`, in the same order, with
  its `archive` and `catalog_id` in NFC, `uploaded` as given and its `class`.
  A `catalog_id` that is a whole number is written as one, also when it was
  given as a float.

The outcomes are:

- `finding`: at least one item is `likely-seen`.
- `undetermined`: no item is `likely-seen` and at least one is `unknown`.
- `pass`: every item is `after-cutoff` or `not-in-declared-sources`.

`reasons` has at most four entries, in this order: one for the `likely-seen`
items, and one for each cause of an `unknown` item, which are an archive that
is not in `training_sources`, a `null` upload date, and a `null` cutoff. Each
gives the number of items and names their archives, each once and in quotes
as JSON writes text. Where the items of a reason write one archive in several
ways, the reason has the spelling that sorts first by its code points, and it
lists the archives in that order too. The order is that of the names
themselves, before they are put in quotes. The outcome, the counts and the
reasons are therefore the same for every order of the rows; `items` follows
the order of `evaluation`. An item with a `null` upload date and a `null`
cutoff is counted under the upload date.

## Interpretation and handoff

`likely-seen` says that the recording was in the archive when the training
data were collected. It does not prove that the model was trained on it. The
builders of Perch 2.0 took only research-grade recordings from iNaturalist and
removed all bat recordings. Treat a `likely-seen` recording as seen unless the
documentation shows that it was left out.

`after-cutoff` says that the upload date is later than every stated cutoff of
the archive, and nothing more. It does not rule out a recording by the same
recordist or at the same site that was uploaded earlier, or an older recording
that was uploaded again. Check those with `data-leakage-audit`.

`not-in-declared-sources` rests on your statement that the list of training
sources is complete. It is as good as the documentation behind that statement.

`unknown` is a fact about the documentation of the model or about the metadata
of the recording, not about the recording. An evaluation on `unknown`
recordings is neither clean nor contaminated.

A `pass` does not show that the evaluation is fair. It shows that no supplied
upload date is on or before a supplied cutoff.

Return the model name and full version, the page each training source and
cutoff was read from and the day it was read, the statement that
`sources_complete` rests on, the counts, and the `likely-seen` and `unknown`
items by archive and catalogue number.

## Related skills

- `model-input-contract-check`: when checking sample rate, window, channels,
  embedding size and label scheme against the exact version of the model, or
  looking up its licences.
- `data-leakage-audit`: when looking for recordists, sites, recordings or
  animals shared between two sets of recordings, which an upload date cannot
  show.
- `perch-embeddings`: when extracting Perch embeddings or ranking clips by
  their similarity, after the evaluation recordings are cleared.
- `creative-commons-license-propagation`: when asking what the licences of
  the recordings allow a derived dataset to do, which an upload date cannot
  show.

## Gotchas

- Ten rows of `references/sources.md` are marked `no`. No source read states
  the rule that an upload on or before a cutoff makes a recording
  `likely-seen`, the rule that a month stands for its last day, what a `null`
  date or an unlisted archive leads to, that archive names are compared
  without spaces and punctuation, that a mark written after a space counts
  with the letter before it, that a symbol leaves its mark behind, the range
  of a whole-number `catalog_id`, what a name is, which spelling of an
  archive a reason gives, or what the command refuses when it reads the
  file. These are the helper's own.
- Which characters show, and which are letters, marks and digits, comes from
  the Unicode data of the Python that runs the helper. A letter of a script
  that was added to Unicode after that version does not show there, and a
  name that holds it is malformed. The spaces and the joiners of a name are
  fixed lists.
- Two names that look the same can still be two names. A Latin `a` and a
  Cyrillic `а` are two letters, and a character that a font draws as a
  blank is a character. The helper refuses what Unicode says is not drawn,
  but for the two joiners, and compares an archive without its joiners and
  spaces; beyond that it does not judge what a name looks like.
- A joiner can be the only difference between two words: the Unicode
  source read gives a Persian word that means "names of" without U+200C and
  "a letter" with it. The helper compares an archive without its joiners,
  so two archives whose names differ only in a joiner are one archive for
  it, as two names that differ only in a hyphen are.
- A recording that was uploaded again carries the later date and looks unseen.
  The same holds for a copy in a second archive. Enter the archive and the
  date of the first publication when you can find them.
- An archive can reach a model through another one. The builders of Perch 2.0
  took their iNaturalist recordings from GBIF. A recording you downloaded from
  GBIF may be an iNaturalist recording, so name the archive it was published
  in.
- One archive goes by two names. The BirdNET+ record writes "Animal Sound
  Archive Berlin (Tierstimmenarchiv)" and the Perch paper "The
  Tierstimmenarchiv (Animal Sound Archive)". The helper takes two names for
  two archives, so use one spelling in both lists.
- A recording by the same recordist or at the same site as a training
  recording is `after-cutoff` when it was uploaded later. This check does not
  see that tie. `data-leakage-audit` does, when you give it recordist and site
  as grouping keys.
- Some models publish no cutoff. The Zenodo record of BirdNET 2.4 names no
  training archive and no date. The Perch paper gives no date for FSD50K, and
  the BirdNET+ record gives none for its non-public collections. Enter `null`
  and accept `unknown`. Do not put the release date of the model in its place
  without saying so.
- A list of sources that is not complete cannot clear an archive. With
  BirdNET+ 3.0.1 a recording from an archive outside the five named ones is
  `unknown`, because the non-public collections are not named.
- Neither model source says whether the recordings of its evaluation sets
  were kept out of the training data. The BirdNET+ record reports results on
  the WABAD soundscapes and the Perch paper on BirdSet and BEANS, and both are
  silent on overlap with the training archives.
- The day of upload is not the day of recording. Xeno-canto gives both, as
  `uploaded` and `date`, and in the example of its API page they are four days
  apart. A recording made years before the cutoff and uploaded after it is
  `after-cutoff`.
- A month given as its last day counts every upload of that month as possibly
  collected. That is the cautious reading, and it can mark a recording
  `likely-seen` that was uploaded after the download.
- The helper knows no model. It compares the dates you typed, so a cutoff
  copied from the wrong version gives a confident wrong answer.
