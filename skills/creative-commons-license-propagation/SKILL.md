---
name: creative-commons-license-propagation
description: "Report the conditions that Creative Commons licences of recordings place on a derived dataset. Use when checking whether recordings from Xeno-canto or another archive may be used commercially, clipped, shared or released under a chosen licence. Not for recordings a pretrained model may have seen (use pretraining-contamination-audit) or for train-test overlap (use data-leakage-audit)."
license: MIT
metadata:
  category: data-readiness
  status: sources-pending
  template: "2"
---

# Creative Commons licence propagation

Report the conditions that Creative Commons licences of recordings place on a
derived dataset.

This skill reports conditions and conflicts. It is not legal advice, and
Creative Commons gives none either. Whether clipping, filtering or resampling a
recording makes an adaptation is a legal question. The helper flags it and
does not decide it.

## Input contract

Supply two required keys. Neither may be `null`:

- `records`: the recordings of the dataset, as a list of objects. An empty
  list is malformed. Each object has three required keys:
  - `id`: the identifier of the recording, as a name or as a whole number
    from 0 to 1e15. A whole number may be written with a decimal point or an
    exponent, as pandas writes a column that also holds nulls: `7.0` is read
    as the whole number 7, and an error names it as `7`. No two records share
    an identifier. Two identifiers are the same when they are the same whole
    number or the same name. Nothing else is brought into line: a capital, a
    space between two words, and the number 7 against the text "7" each make
    another identifier. A larger whole number is not exact in the floats that
    other readers of JSON use, so write a longer identifier as text.
  - `license`: the licence as the archive writes it, as a name. Give `null`
    when the manifest has no licence for the recording. The key itself must be
    there.
  - `recordist`: the name to credit, as a name. Give `null` when the manifest
    has none. The key itself must be there.
- `intended_use`: an object with three required keys, each `true` or `false`:
  - `commercial`: the use is primarily intended for commercial advantage or
    monetary compensation.
  - `modify`: the recordings are changed in more than their file format, for
    instance clipped, filtered, resampled or mixed.
  - `redistribute`: the recordings, changed or not, are made available to the
    public.

One key of `intended_use` is optional:

- `outbound_license`: the licence you release the derived dataset under, as
  a name. `null` and leaving the key out both mean that none is declared. It is
  looked up only when `redistribute` is `true`. Without it the helper cannot
  check a record whose licence limits the outbound licence, and the outcome
  is then `undetermined` at best.

A name is 1 to 1000 characters, each of one of three kinds:

- a character that shows: a letter, a mark, a number, a punctuation mark or
  a symbol;
- a space: U+0020, the no-break space U+00A0, the ideographic space U+3000
  or one of the 14 other characters that Unicode calls a space (U+1680,
  U+2000 to U+200A, U+202F and U+205F), in any number;
- a joiner: U+200C or U+200D, with which Persian, Sinhala and other words
  are spelled.

A space or a joiner stands inside a name and not at either of its ends.
Nothing else is part of a name: a tab, a line end, a zero-width space, a
soft hyphen, a byte-order mark, a mark of direction and every other control
or format character. Neither are the characters that Unicode does not draw
and that Python still calls printable (the grapheme joiner U+034F, the
variation selectors, the Hangul fillers and the Khmer inherent vowels), nor
the blank Braille pattern U+2800. Any other text is malformed: the helper
does not trim or repair one. The error names the first character that is no
part of a name by its place and its code point, as in
`records 1: license: character 3 of 10, U+0009, is no part of a name`, and
ends in `at an end of it` for a space or a joiner at an end.

A name is read in the Unicode form NFC, in which the 1000 characters and
the place of a character are counted: an accented letter written as one
character and the same letter written with a combining mark are one name,
and a reason gives a name in NFC.

Two names can differ and look the same: a joiner between two Latin letters
shows nothing, and two spaces, or two kinds of space, look like one in a
table. The look of a name is the name without its joiners and with each run
of spaces as one space. Two identifiers that differ and have one look are
malformed together, as in
`id 'IBA  1' and 'IBA 1' differ only in spaces or joiners`. The helper
takes them neither for two recordings nor for one: say which is meant. A
whole number has no look, and a recordist is not compared with another.

A licence is read by its look, and then compared: `CC  BY 4.0` with two
spaces, with a no-break space for a space or with a joiner in it is
`CC BY 4.0`. What is left must be ASCII, and its capitals and small letters
are the same. A text with any other character is not recognized, whatever
the character looks like: a letter of full width, the long s. Only what NFC
makes of a character counts: the Kelvin sign U+212A is the letter K there.
A licence that is not recognized is reported as it is written, in NFC, so
two such texts with one look are listed as two.

A licence is recognized in two forms:

- the abbreviation with its version, such as `CC BY-NC-SA 4.0` or `CC0 1.0`,
  also with hyphens for the spaces, as in `CC-BY-NC-SA-4.0`;
- the address of the licence, such as
  `https://creativecommons.org/licenses/by-nc-sa/4.0/` or
  `https://creativecommons.org/publicdomain/zero/1.0/`, also with `http:`,
  with `www.`, or starting at the two slashes, as in
  `//creativecommons.org/licenses/by-nc-sa/4.0/`, and also ending in `deed` or
  `legalcode`, alone or with a language after a dot, as in `deed.en` and
  `legalcode.zh-hans`. A language is written in letters, in parts with one
  hyphen between them. The two slashes must be there.

The helper recognizes 25 values: the six licences BY, BY-SA, BY-NC, BY-NC-SA,
BY-ND and BY-NC-ND, each in the versions 2.0, 2.5, 3.0 and 4.0, and CC0 1.0.
Every other string is not recognized, among them a version 1.0 licence, a
ported licence such as `https://creativecommons.org/licenses/by/3.0/us/`, the
Public Domain Mark and every licence that is not a Creative Commons one. A
string that names one of the six licences or CC0 and no version, such as
`CC BY-NC` or `CC0`, is reported apart. Neither is malformed: both lead to
`undetermined`.

These are malformed: a record that is not an object or lacks a key; an `id`
that is neither a name nor a whole number from 0 to 1e15, or that is listed
twice; two `id` values that differ only in spaces or joiners; a `license`, a
`recordist` or an `outbound_license` that is neither a name nor `null`; a
`commercial`, `modify` or `redistribute` that is not `true` or `false`.

The command reads the file more strictly than JSON asks. A key that one
object holds twice is malformed, and so is a number with a decimal point or
an exponent that a floating-point number does not hold, such as `1e-400`,
`1e400` or `0.10000000000000001`. A file that starts with a byte order
mark, as programs on Windows write one, is read as the same file without
it. The rules are under "Helper" in `docs/skill-contract.md` of this
repository.

Follow `examples/input.json`.

## Procedure

1. Take the licence of each recording from the record of that recording in
   the archive it was published in, and note the day you read it. Keep the
   string as the archive writes it. Do not fill in a licence from the terms of
   the archive or from memory.
2. Keep the recordist of each recording, its catalogue number and its address.
3. Answer three questions about the derived dataset: is the use commercial, are
   the recordings changed, and are they passed on to the public.
4. Set `modify` to `true` for any change beyond the file format. Whether a
   clip or a resampled copy is an adaptation depends on copyright law. The
   helper reports the conflict that follows if it is one.
5. Name the licence you plan to release the dataset under, if you have chosen
   one.
6. Run the local check.
7. For each conflict, take the records out, change the intended use, or ask
   the rights holder for permission.
8. For each record without a recognized licence, find the licence at the
   archive of first publication. Do not use the record until you have it.
9. Ship a list with the dataset that gives, for every recording, the
   recordist, the licence with its version, the address of the recording and
   whether you changed it.

Every rule of the helper has a row in `references/sources.md`.

## Local check

From this skill directory, run the standard-library Python 3.11+ helper:

```sh
python3 scripts/analyze.py examples/input.json
```

The result in `examples/output.json` has `outcome` equal to `finding`. In that
invented example six recordings are clipped and released in a dataset under
CC BY-NC-SA 4.0, not for a commercial purpose. The six licence strings name
four licences. Three of them fit the release. The recording under
CC BY-NC-ND 4.0 does not, because a changed copy of it may not be shared.

The output holds:

- `license_counts`: the number of records under each recognized licence, by
  abbreviation and version, in the order of the names. Two versions of one
  licence are two entries.
- `unrecognized_records`: the number of records whose licence is `null`, not
  recognized or without a version.
- `conditions`: `attribution`, `non_commercial`, `no_derivatives` and
  `share_alike`, each `true` when at least one record with a recognized
  licence carries it. A record that is counted in `unrecognized_records` adds
  nothing here, so read the two together.
- `conflicts`: one object for each rule that the records under one licence
  break, with the `rule`, the `license` and the number of `records`. They are
  listed licence by licence.

The rules, each with the use it applies to:

- `commercial-use`: a record with NC, and `commercial` is `true`. It applies
  whether or not the recordings are changed or passed on.
- `modified-sharing`: a record with ND, and `modify` and `redistribute` are
  both `true`.
- `modification`: a record with ND in a version before 4.0, `modify` is `true`
  and `redistribute` is `false`. Version 4.0 permits a changed copy that is
  not shared, and the earlier versions do not.
- `outbound-not-allowed`: `modify` and `redistribute` are both `true`, and the
  chart below does not allow the outbound licence for the licence of the
  record.
- `outbound-not-recommended`: the same use, and the chart marks the outbound
  licence as permitted and not recommended. This is advice from Creative
  Commons and not a breach of the licence. The helper still reports it as a
  finding.
- `mixed-share-alike`: `modify` and `redistribute` are both `true`, no
  recognized outbound licence is declared, and the set holds records under
  BY-SA and records under BY-NC-SA. No single outbound licence fits both.
- `commercial-collection`: a record with NC, `redistribute` is `true`,
  `modify` is `false`, and the outbound licence is BY, BY-SA or BY-ND.
- `missing-recordist`: a record under one of the 24 licences whose
  `recordist` is `null`, and `redistribute` is `true`. `records` is here the
  number of records without a recordist.

The chart for changed copies that are shared, from the Creative Commons FAQ:

- CC0 material: any outbound licence.
- BY material: any outbound licence; CC0 is not recommended.
- BY-NC material: BY-NC, BY-NC-ND and BY-NC-SA; BY, BY-ND, BY-SA and CC0 are
  not recommended.
- BY-SA material: BY-SA only, in the version of the record or a later one.
- BY-NC-SA material: BY-NC-SA only, in the version of the record or a later
  one.
- BY-ND and BY-NC-ND material: none, which the rule `modified-sharing`
  reports.

The chart names no version. Outside the two share-alike rows the helper
applies it to every version.

The outcomes are:

- `finding`: at least one conflict.
- `undetermined`: no conflict, and at least one of these:
  - a `null` licence, or a licence that is not recognized or has no version;
  - `redistribute` is `true` and the outbound licence is not recognized or has
    no version;
  - `redistribute` is `true`, no outbound licence is declared, and a record
    has a licence that limits it. For changed copies that is every licence but
    CC0: the chart has a cell that is not allowed or not recommended in each
    of the other rows. For unchanged copies it is every licence with NC, which
    may not go into a collection under BY, BY-SA or BY-ND. The reason gives
    the number of such records. Records with ND that are changed and shared,
    and records under two share-alike licences, are conflicts already and are
    not counted;
  - unchanged copies are shared in a collection under CC0 1.0, which the
    collection table of the FAQ does not hold.
- `pass`: every record has a recognized licence and no rule is broken.

`reasons` names each conflict first, with the number of records, and then
each undetermined check: the records without a licence, those whose licence
is not recognized, those whose licence has no version, and last the outbound
licence. A string that is not recognized is named once, in NFC and in quotes
as JSON writes text, and the strings of one reason are in the order of their
code points, taken before they are put in quotes. The whole output is the
same for every order of the records.

## Interpretation and handoff

A `finding` says that the intended use breaks a rule the helper holds, for the
records it names. It does not say what a court would decide.

A `pass` says that no rule the helper holds is broken. It does not show that
the use is lawful. A licence covers copyright and similar rights, and a
recording can be subject to other rights. It also does not show that every
attribution is complete: the helper looks only for a recordist.

`undetermined` for a missing licence is a fact about the manifest, not about
the recording. No licence is never read as permission.

`undetermined` for an outbound licence that is not declared says that the
answer depends on the licence you choose. Declare it and run the check again.
If unchanged recordings are passed on and the collection gets no licence of
its own, say so in the report: the helper has no way to state it.

A licence does not bind a use that copyright does not restrict, such as a use
under an exception or limitation. The helper does not know whether your use is
one. Report the conflict and the reason you rely on.

The licence of a derived dataset does not replace the licence of a recording
in it. A user of the dataset is bound by the licence of each recording, so
`conditions` holds for them too.

Return the counts, the combined conditions, the conflicts with their rules,
the records without a recognized licence, the intended use as you declared
it, the day the licences were read, and the statement that this is not legal
advice.

## Related skills

- `pretraining-contamination-audit`: when asking whether a pretrained model
  may have seen the recordings, which their licence does not show.
- `data-leakage-audit`: when looking for recordists, sites or recordings
  shared between two sets of recordings.
- `scientific-claim-audit`: when checking whether a report states the origin
  and the limits of its data together with its claims.

## Gotchas

- Ten rows of `references/sources.md` are marked `no`. Nine are choices
  of the helper that no source read states: a pair that the chart marks as not
  recommended is a finding; a shared record under a BY licence without a
  recordist is a finding, although the licence asks for the name only if it
  was supplied; a missing or unrecognized licence is `undetermined`; so is a
  record whose licence limits an outbound licence that is not declared; the
  spellings of a licence that are accepted; which two identifiers are the
  same and the range of one that is a number; what a name is; the order of
  the strings in a reason; and what the command refuses when it reads the
  file. One concerns the terms of Xeno-canto, read on 2026-12-27 in a copy
  of 2026-03-03: that copy does not say whether a recordist can change the
  licence of a recording that is already published. The same page does say
  that each recordist chooses the licence, that the licence is shown with
  the recording, that the recordist holds the copyright, and what a citation
  should name.
- Two names that look the same can still be two names. A Latin `a` and a
  Cyrillic `а` are two letters, and a character that a font draws as a
  blank is a character. The helper refuses what Unicode says is not drawn,
  and two identifiers that differ only in spaces or joiners; it judges
  nothing else of what a name looks like.
- The licence belongs to the recording, not to the archive. On Xeno-canto
  each recordist chooses the licence, and the licence is shown with the
  recording. Read it there for every recording.
- A licence cannot be taken back from a copy you already have, and a licensor
  may stop offering it. The licence you see today can differ from the one you
  downloaded under. Keep the licence string and the day you read it.
- A copy that reached you through a mirror or a colleague keeps the licence
  of its origin, also when the licence was dropped on the way. In the manifest
  it is `null` and the outcome is `undetermined`. Trace the recording to the
  archive and read the licence there.
- Attribution is more than a name. Besides the creator, the licences ask
  for a copyright notice, a licence notice with a link to the licence, a
  notice of the disclaimer of warranties, a link to the material where one is
  reasonable, and a note of changes; versions before 4.0 ask for the title
  too. A link to a page that holds this information can do. Xeno-canto asks
  for the recordist, the catalogue number and the address of the recording.
  For a large derived set, ship the list of step 9.
- Clipping is not a change of format. A change of format never makes an
  adaptation, and an unaltered excerpt does not by itself make one. Whether a
  clip, a filtered or a resampled copy does depends on copyright law. With
  `modify` set to `true` the helper reports the conflict that follows if it
  does.
- What counts as commercial does not turn on who you are. A university can
  make a commercial use and a company a non-commercial one. Creative Commons
  does not advise on it.
- The helper takes one outbound licence for the whole set. A set with BY-SA
  and BY-NC-SA records can be released in two parts, each under its own
  licence.
- Recordings that are mixed into one new recording follow a stricter chart of
  the FAQ, which the helper does not hold. BY-SA material cannot be remixed
  with BY-NC or BY-NC-SA material, and ND material with nothing.
- The Free Art License 1.3 and the GPLv3 may take a changed copy of BY-SA 4.0
  material. The helper knows no licence outside Creative Commons, so it
  reports `undetermined` for them.
- A ported licence is not read as the international licence of the same
  name. Its terms can differ slightly, and its legal code was not read.
- An address with a query string and an abbreviation followed by more text
  are not recognized. The licence chooser of Creative Commons gives
  `https://creativecommons.org/licenses/by/4.0/?ref=chooser-v1`, and some
  manifests write `CC BY-NC-SA 4.0 International`. Remove the extra text.
- An address is not recognized when its language holds anything but letters
  and single hyphens between them, such as `deed.en_GB`, `deed.es-419` or
  `deed.---`. Cut the address after the version.
- The helper has no rule for a model trained on the recordings. The FAQ says
  only that a licence applies wherever copyright requires permission.
- The helper compares the strings you typed. A licence copied from the wrong
  recording gives a confident wrong answer.
