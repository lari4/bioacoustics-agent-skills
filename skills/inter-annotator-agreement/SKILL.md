---
name: inter-annotator-agreement
description: "Measure how far annotators agree on the labels of the same items with Krippendorff's alpha and Cohen's kappa. Use when two or more people or models labelled the same calls, clips or segments, testing a labelling scheme before annotating a whole dataset, or reporting label reliability. Not for reading annotation files from different tools into one event table (use annotation-format-conversion)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Inter-annotator agreement

Measure how far annotators agree on the labels of the same items with
Krippendorff's alpha and Cohen's kappa.

## Input contract

Supply `labels`, an object that maps each rater to a list of ratings. A rater is
a person or a model. Every list has the same length and the same order:
position 1 of every list is the same item, position 2 the next, and so on. An
item is whatever was labelled, such as one call, one clip or one segment, and it
was fixed before the raters saw it.

A rating is the label, or `null` where that rater gave the item no label. A
label and the name of a rater are names. A name is 1 to 1000 characters, and
each of them is of one of three kinds. The first is a character that shows:
a letter, a mark, a number, a punctuation mark or a symbol. The second is a
space: one of the 17 space characters of Unicode (General Category Zs), such
as U+0020, the no-break space U+00A0 and the ideographic space U+3000, and
any number of them may stand together. The third is a joiner, U+200C or
U+200D, which the spelling of Persian and Sinhala words needs. A space or a
joiner stands inside a name and at neither of its ends. Nothing else is part
of a name: a tab, a line end, a zero-width space, a soft hyphen, a byte-order
mark and every other control or format character, a character that Unicode
does not draw and that Python still calls printable (the grapheme joiner
U+034F, a variation selector such as the U+FE0F of an emoji, a Hangul filler,
a Khmer inherent vowel), and the blank Braille pattern U+2800. A text with
one of these is malformed, and so is an empty one. The error names the first
such character by its place and its code point: `the name of a rater:
character 3 of 4, U+034F, is no part of a name`, and `... is no part of a
name at an end of it` for a space or a joiner at an end. The helper does not
trim or repair a name. Which characters show is what the Python that runs the
helper knows; the spaces and the joiners are fixed lists.

A name is read in the Unicode form NFC, in which the 1000 characters and the
place in an error are counted: an accented letter written as one character
and the same letter written with a combining mark are one label, and the
output gives every label in NFC. Two raters whose names are one name in NFC
are malformed: they would be one annotator compared with their own ratings.
Nothing else is brought into line, so `song` and `Song` are two labels, and a
letter of full width is another label than the plain letter. Bring the
spelling into line first.

Two names can differ and look the same: `Ann` and `Ann` with a joiner between
two of its letters, or `barn owl` with one space, with two, or with another
kind of space. Each of them alone is a name, and the output carries a label
with its joiners and its spaces. Two raters, or two labels, that differ only
in their joiners, or in how many or which spaces stand at one place, are
malformed together, whichever raters gave the two labels: `label 'barn  owl'
and 'barn owl' differ only in spaces or joiners`, with what does not show
written as an escape. The helper never counts the two as two raters, who
could be one annotator compared with their own ratings, or as two labels,
which would be a disagreement that no reader of the table can see, and never
takes them for one. Write the name one way.

One item carries at most 50 different labels. `disagreeing_pairs` has a row
for each two labels that meet on an item, so one item adds at most 1225 rows,
which is at most 24.5 for each of its ratings. The numbers of raters, of
items and of labels in the whole table have no limit.

Optionally supply `minimum_alpha`, the lowest alpha you accept, above 0 and at
most 1. Leave it out or give `null` if you have not chosen one. The outcome is
then `undetermined`. The helper has no limit of its own.

`labels` is required and may not be `null`. These are malformed: fewer than two
raters; two raters with one name; two raters or two labels that differ only
in joiners or spaces; lists of unequal length; lists with no item; a rating
that is neither a name nor `null`; an item with more than 50
different labels; a `minimum_alpha` that is not a number, is 0 or less, or is
above 1. Alpha cannot exceed 1, so a higher limit could never be met. Chance
gives 0, so a limit of 0 or less would ask for nothing.

The command reads the file as UTF-8. A byte order mark at its start, which
programs on Windows write, is no part of the text. The rest it reads more
strictly than JSON asks. A key that one object holds twice is malformed, and
so is a number with a decimal point or an exponent that a floating-point
number does not hold, such as `1e-400`, `1e400` or `0.10000000000000001`. The
rules are under "Helper" in `docs/skill-contract.md` of this repository.

A rater with no rating at all is well formed, and so is an item that nobody
rated.

Follow `examples/input.json`.

## Procedure

1. Write down the labels and what tells them apart before anyone rates.
2. Choose the items. Every rater gets the same items, taken from as many
   recordings, animals and days as the dataset has.
3. Have the raters work alone, without seeing the labels of the others.
4. Choose `minimum_alpha` before you look at the result, and write down why.
5. Line the ratings up by item, with `null` where a rater skipped one.
6. Run the local check.
7. Read `items_dropped` and `disagreeing_pairs` before you read alpha.
8. With a `finding`, settle with the raters what distinguishes the labels they
   confuse most. Then measure again on items they have not discussed.

The formulas and their sources are in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. In that
invented example three raters labelled nine clips. One clip has a single rating
and is dropped. Alpha over the other eight is 0.6875, below the declared 0.8.

The output holds:

- `alpha`: Krippendorff's alpha for nominal labels. It is 1 when no two ratings
  of an item differ, 0 when the raters agree as often as chance would have it,
  and below 0 when they agree less often than that. It alone decides the
  outcome.
- `cohen_kappa`: Cohen's kappa, given when there are exactly two raters and
  neither skipped an item. Otherwise it is `null`.
- `cohen_kappa_reason`: why `cohen_kappa` is `null`: the number of raters, a
  missing rating, or two raters who both used one label throughout. It is
  `null` when kappa has a value.
- `observed_agreement`: the share of rating pairs within an item that carry the
  same label, from 0 to 1, with no correction for chance. Each item weighs its
  pairs by 1 over its number of ratings less one. For two raters without a
  missing rating it is the share of items they agree on.
- `disagreeing_pairs`: a list of `[label, label, count]`. The count is the
  number of rating pairs within an item that carry these two labels. An item
  rated `song`, `song`, `call` adds 2 to the pair of `call` and `song`. The most
  frequent pair comes first, and equal counts are in the order of the labels,
  which is that of their code points: a capital stands before a small letter.
- `items_used`: the items with two or more ratings.
- `items_dropped`: the items with one rating or none. They enter no number
  above.

`alpha` is `null` when it cannot be computed, and `observed_agreement` is `null`
when no item is used. The outcomes are:

- `finding`: `alpha` is below `minimum_alpha`. The value compared is the
  number in the result, which is the float nearest to the exact alpha. A
  minimum copied from a result, such as 0.3888888888888889 for an alpha of
  7/18, is therefore met by that result. The reason gives both numbers to six
  decimal places, where two numbers that differ further on read alike: take
  the numbers from `alpha` and from your input.
- `undetermined`: no item has two or more ratings; the ratings of the items
  used all carry one label, so that agreement beyond chance is undefined; or
  `minimum_alpha` is not declared.
- `pass`: `alpha` is at or above `minimum_alpha`.

## Interpretation and handoff

A `pass` shows that, on these items, the raters agree beyond chance at least as
far as you required. It does not show that the labels are right: raters who
share a mistake agree. It does not show that the same holds for other raters,
other label sets or other recordings.

Alpha and kappa differ on the same two raters. Alpha asks what chance would
give if both drew from the pooled labels, and kappa lets each rater keep their
own label shares. Report which one you used and do not swap them between
studies.

With a `finding`, do not treat the labels as one consistent set. Analyses that
count labels or transitions between them inherit the disagreement.

Return the number of raters and items, how the items were chosen,
`minimum_alpha` and why you chose it, and the whole output. An `undetermined`
outcome is a result too: a sample in which every rating is the same label
cannot show that the raters tell the labels apart.

## Related skills

- `annotation-format-conversion`: when the ratings are still in Raven, Audacity
  or BirdNET files and have to be read into one event format first.
- `sequence-grammar-analysis`: when the labels are agreed and the question is
  which label tends to follow which.
- `vocal-repertoire-discovery`: when the labels are agreed and the question is
  how many call types there are.
- `detector-performance-evaluation`: when one side is a detector and the other
  a reference annotation, and the events have to be matched in time first.

## Gotchas

- Nine rows of `references/sources.md` are marked `no`. Cohen (1960), the
  paper that defines kappa, could not be opened, so the kappa formula rests on
  a peer-reviewed survey that presents it. That alpha and kappa have no value
  when only one label occurs follows from the formulas and was not read in a
  source. The plain count in `disagreeing_pairs` is this helper's own, and so
  are the rule that alpha is compared with its minimum as the number in the
  result, what a name is and that it is read in NFC and brought into line in
  nothing else, that two names which differ only in joiners or spaces are
  malformed together, the rule that two raters with one name are malformed,
  the limit of 50 different labels on one item, and what the command refuses
  when it reads the file.
- Two names that look the same can still be two names. A Latin `a` and a
  Cyrillic `а` are two letters, and a character that a font draws as a
  blank is a character. The helper refuses what Unicode says is not drawn,
  and two names that differ only in joiners or spaces. Beyond that it does
  not judge what a name looks like.
- Kappa and alpha can be low while the raters agree on nearly every item. This
  happens when one label dominates: chance alone then makes them agree on most
  items, and what is left measures agreement on the rare label. Two raters who
  each call 98 of 100 clips `noise` and never pick the same clip as `call`
  agree on 96 clips, and both coefficients are just below 0. Read
  `observed_agreement` next to alpha, and include enough of the rare labels.
- Items from one recording are not independent. The coefficients assume items
  that are independent of each other. Calls cut from one bout share the caller,
  the background and often the label, so many such items hold less evidence
  than their number suggests.
- Raters who talk are not independent either. Ratings made after a discussion
  of the same items measure the discussion.
- Cut-offs are conventions. A survey of agreement coefficients reports 0.8 for
  good reliability and 0.67 to 0.8 for tentative conclusions, and doubts that
  one cut-off suits all purposes. Declare `minimum_alpha` yourself and give the
  reason.
- A dropped item is not a disagreement. If raters skip the items they find
  hard, alpha describes the easy ones. Check `items_dropped`.
- The helper needs the same items for every rater. Where each rater drew their
  own call boundaries, the events do not line up, and matching them by overlap
  is a decision that this helper does not make.
- Alpha here treats every confusion alike. It has no notion of labels that are
  close, such as two variants of one call type.
- The helper reports no confidence interval around alpha.
