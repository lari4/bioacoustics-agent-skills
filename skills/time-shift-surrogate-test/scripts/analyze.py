"""Test whether one animal begins during another's songs more often than timing surrogates."""

import json
import random
import sys
import unicodedata
from fractions import Fraction
from functools import partial
from pathlib import Path

LONGEST = 1000
# What str.isprintable() lets by and Unicode does not draw, and the blank U+2800.
UNSEEN = {*"\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"}
UNSEEN |= {*map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}
# Inside a name and not at an end: a space (category Zs) and the two joiners.
SPACES = {0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000}
JOINERS = {0x200C: None, 0x200D: None}
show = partial(json.dumps, ensure_ascii=False)  # A name as it is written in JSON.
METHODS = ("sample-gaps", "keep-gaps", "keep-song-order")
STATISTICS = ("count", "duration")
DEFAULT_RESAMPLES = 1000
# 1000 resamples of two singers with 10 songs each. The overlap loops are that product.
MAX_WORK = 100000
TIME_LIMIT = 10**10
# The optional keys of the shared event format, which take no part in the test.
SIZES = {"low_hz": 10**9, "high_hz": 10**9, "score": 10**12}
WHOLES = ("channel", "source_row")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def form(value, what):
    """Return a name in the one form that is compared, counted and written: NFC."""
    text = unicodedata.normalize("NFC", value) if isinstance(value, str) else ""
    check(0 < len(text) <= LONGEST, f"{what} must be text of 1 to {LONGEST} characters")
    plain = text.isprintable() and text == text.strip() and UNSEEN.isdisjoint(text)
    for at, c in enumerate("" if plain else text, 1):
        inside = ord(c) in SPACES or ord(c) in JOINERS
        ok = 1 < at < len(text) if inside else c.isprintable() and c not in UNSEEN
        where = f"{what}: character {at} of {len(text)}, U+{ord(c):04X},"
        check(ok, f"{where} is no part of a name" + " at an end of it" * inside)
    return text


def apart(names, what):
    """Refuse two names of one kind that differ only in joiners or in spaces."""
    looks = {}
    for b in sorted(names):
        look = " ".join(b.translate(JOINERS).split())
        a = looks.setdefault(unicodedata.normalize("NFC", look), b)
        if a != b:
            raise ValueError(f"{what} {a!r} and {b!r} differ only in spaces or joiners")


def fields_of(obj, what):
    """Return the object with its keys in NFC, refusing a key that is not a name."""
    check(isinstance(obj, dict), f"{what} must be a JSON object")
    found = {}
    for key, value in obj.items():
        name = form(key, f"{what}: a key")
        check(name not in found, f"{what} holds the key {name!r} twice")
        found[name] = value
    return found


def numeric(value):
    """NaN and infinity are numbers here. Every range below refuses them."""
    return type(value) in (int, float)


def whole(value, what, low, high):
    check(
        numeric(value) and value % 1 == 0 and low <= value <= high,
        f"{what} must be a whole number from {low} to {high}",
    )
    return int(value)


def fraction_of(value):
    """The caller's decimal, not the binary value of the float."""
    return Fraction(str(value))


def moment(value, what):
    check(numeric(value) and abs(value) <= TIME_LIMIT, f"{what} must be a time from -1e10 to 1e10 seconds")
    return fraction_of(value)


def choice(value, what, allowed):
    check(isinstance(value, str) and value in allowed, f"{what} must be {' or '.join(allowed)}")
    return value


def read(d):
    found = fields_of(d, "the input")
    for key in ("method", "statistic", "seed", "events"):
        if key not in found:
            raise KeyError(key)
    method = choice(found["method"], "method", METHODS)
    statistic = choice(found["statistic"], "statistic", STATISTICS)
    seed = whole(found["seed"], "seed", 0, 2**32 - 1)
    resamples = found.get("resamples")
    resamples = DEFAULT_RESAMPLES if resamples is None else whole(resamples, "resamples", 1, 5000)
    alpha = found.get("alpha")
    if alpha is not None:
        check(numeric(alpha) and 1e-6 <= alpha <= 0.5, "alpha must be a number from 1e-6 to 0.5")
        alpha = fraction_of(alpha)
    rows = found["events"]
    check(isinstance(rows, list) and 2 <= len(rows) <= 400, "events must be a list of 2 to 400 objects")
    events = []
    recordings = set()
    for number, row in enumerate(rows, 1):
        cells = fields_of(row, f"event {number}")
        for key in ("recording", "start_s", "end_s", "label"):
            if key not in cells:
                raise KeyError(key)
        recordings.add(form(cells["recording"], f"event {number}: recording"))
        name = form(cells["label"], f"event {number}: label")
        start = moment(cells["start_s"], f"event {number}: start_s")
        end = moment(cells["end_s"], f"event {number}: end_s")
        check(end > start, f"event {number}: end_s must be after start_s")
        for key, size in SIZES.items():
            value = cells.get(key)
            ok = value is None or numeric(value) and abs(value) <= size
            check(ok, f"event {number}: {key} must be a number, at most {size} in size")
        for key in WHOLES:
            if cells.get(key) is not None:
                whole(cells[key], f"event {number}: {key}", 0, 10**15)
        events.append((name, start, end))
    apart(recordings, "recording")
    check(
        len(recordings) == 1,
        f"events must come from one recording, not {len(recordings)}: "
        "their times count from the start of it",
    )
    apart([name for name, _start, _end in events], "label")
    grouped = {}
    for name, start, end in events:
        grouped.setdefault(name, []).append((start, end))
    check(len(grouped) == 2, "the labels of events must name exactly 2 individuals")
    animals = []
    for name in sorted(grouped):
        songs = sorted(grouped[name])
        check(1 <= len(songs) <= 200, f"individual {name} must have 1 to 200 songs")
        animals.append((name, songs))
    given_start = found.get("start")
    given_end = found.get("end")
    start = moment(given_start, "start") if given_start is not None else min(song[0] for _name, songs in animals for song in songs)
    end = moment(given_end, "end") if given_end is not None else max(song[1] for _name, songs in animals for song in songs)
    check(start <= end, "start must be at most end")
    prepared = []
    for name, songs in animals:
        gaps = [songs[0][0] - start]
        for earlier, later in zip(songs, songs[1:]):
            gaps.append(later[0] - earlier[1])
        gaps.append(end - songs[-1][1])
        if gaps[0] < 0:
            raise ValueError(f"start is after a song of {name}")
        if gaps[-1] < 0:
            raise ValueError(f"end is before a song of {name}")
        if any(gap < 0 for gap in gaps[1:-1]):
            raise ValueError(f"{name} has overlapping songs")
        lengths = [song[1] - song[0] for song in songs]
        prepared.append((name, songs, lengths, gaps))
    counts = [len(songs) for _name, songs, _lengths, _gaps in prepared]
    check(
        resamples * counts[0] * counts[1] <= MAX_WORK,
        "resamples times the two song counts must be at most 100000",
    )
    return method, statistic, seed, resamples, alpha, start, end, prepared


def permute(rng, items):
    """Fisher-Yates from the last index. The only draw is random()."""
    items = list(items)
    for i in range(len(items) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        items[i], items[j] = items[j], items[i]
    return items


def spaced(rng, total, n_songs):
    """Spacings of n uniform points on the total silence, with the ends fixed."""
    points = sorted(Fraction(rng.random()) * total for _ in range(n_songs))
    edges = [Fraction(0), *points, total]
    return [edges[i + 1] - edges[i] for i in range(n_songs + 1)]


def place(lengths, gaps, origin):
    songs = []
    cursor = origin
    for index, length in enumerate(lengths):
        cursor += gaps[index]
        songs.append((cursor, cursor + length))
        cursor += length
    return songs


def directed(target, reference):
    """Positive overlap only: the target song begins during the reference song.

    song.DoSongsOverlap sets the flag to 1 and then, if the onsets are equal,
    overwrites it to -1. A negative duration is dropped, so a shared onset
    does not count.
    """
    total = Fraction(0)
    count = 0
    for t0, t1 in target:
        piece = Fraction(0)
        for r0, r1 in reference:
            flag = 0
            if r0 <= t0 and r1 > t0:
                flag = 1
            if t0 <= r0 and t1 > r0:
                flag = -1
            if flag == 1 or flag == -1:
                span = (min(r1, t1) - max(r0, t0)) * flag
                if span > 0:
                    piece += span
        if piece > 0:
            count += 1
            total += piece
    return count, total


def one_surrogate(rng, method, lengths, gaps):
    if method != "keep-song-order" and len(lengths) > 1:
        lengths = permute(rng, lengths)
    if method == "sample-gaps":
        gaps = spaced(rng, sum(gaps, Fraction(0)), len(lengths))
    else:
        gaps = permute(rng, gaps)
    return lengths, gaps


def decimals(value):
    """Six decimals of the float nearest to an exact value, for a reason line."""
    return f"{float(value):.6f}"


def analyze(d):
    method, statistic, seed, resamples, alpha, start, end, animals = read(d)
    rng = random.Random(seed)
    # Name order, then every resample of that singer, matching the package's
    # loop over individuals and then over randomizations. Names, not who sang first.
    surrogates = {name: [] for name, _songs, _lengths, _gaps in animals}
    for name, _songs, lengths, gaps in animals:
        for _replicate in range(resamples):
            song_lengths, gap_lengths = one_surrogate(rng, method, lengths, gaps)
            surrogates[name].append(place(song_lengths, gap_lengths, start))
    observed_songs = {name: songs for name, songs, _lengths, _gaps in animals}
    directions = []
    findings, unknown = [], []
    # A p-value here is a share of the surrogates and can be 0. By chance alone
    # the observed value lies beyond all of them about once in 1 + resamples
    # times, so an alpha that is not above this cannot be judged.
    chance = Fraction(1, 1 + resamples)
    judged = alpha is not None and chance < alpha
    if alpha is None:
        unknown.append("no alpha was declared")
    elif not judged:
        unknown.append(
            f"{resamples} resamples are too few for alpha {decimals(alpha)}: by chance alone "
            f"no surrogate reaches the observed value with a probability of {decimals(chance)}, "
            "so the p-values were not judged"
        )
    names = [name for name, _songs, _lengths, _gaps in animals]
    for target, reference in ((names[0], names[1]), (names[1], names[0])):
        obs_count, obs_duration = directed(observed_songs[target], observed_songs[reference])
        observed = obs_count if statistic == "count" else obs_duration
        stats = []
        for songs in surrogates[target]:
            count, duration = directed(songs, observed_songs[reference])
            stats.append(count if statistic == "count" else duration)
        hits = sum(stat >= observed for stat in stats)
        p = Fraction(hits, resamples)
        # The other tail has a count of its own. Surrogates that tie with the
        # observed value are in both, so 1 - p is not the share at or below it.
        p_less = Fraction(sum(stat <= observed for stat in stats), resamples)
        mean = sum((Fraction(stat) for stat in stats), Fraction(0)) / resamples
        pair = show(target), show(reference)
        if judged and p == p_less == 1:
            unknown.append(
                f"every surrogate of {pair[0]} against {pair[1]} equals the observed "
                "value, so this direction was not decided"
            )
        if judged and p < alpha:
            findings.append(
                f"{pair[0]} overlaps {pair[1]} more than chance: "
                f"p {decimals(p)} is below alpha {decimals(alpha)}"
            )
        if judged and p_less < alpha:
            findings.append(
                f"{pair[0]} overlaps {pair[1]} less than chance: "
                f"p {decimals(p_less)} is below alpha {decimals(alpha)}"
            )
        directions.append(
            {
                "target": target,
                "reference": reference,
                "observed": int(observed) if statistic == "count" else float(observed),
                "expected": float(mean),
                "p_value": float(p),
                "p_value_less": float(p_less),
            }
        )
    return {
        "outcome": "finding" if findings else "undetermined" if unknown else "pass",
        "reasons": findings + unknown,
        "method": method,
        "statistic": statistic,
        "resamples": resamples,
        "seed": seed,
        "start": float(start),
        "end": float(end),
        "alpha": None if alpha is None else float(alpha),
        "individuals": [
            {"individual": name, "songs": len(songs)} for name, songs, _lengths, _gaps in animals
        ],
        "directions": directions,
    }


def load(text):
    """Return the input from JSON text, with two things refused that json.loads lets by:
    a key that one object holds twice, and a number that a float does not hold, such
    as 1e-400, which it reads as 0, 1e400 as infinity and 0.10000000000000001 as 0.1."""

    def one(pairs):
        check(len(dict(pairs)) == len(pairs), "an object holds one key twice")
        return dict(pairs)

    def num(number):
        x, digits = float(number), number.lower().partition("e")[0].strip("-0.")
        ok = not digits or x * 0 == 0 != x and Fraction(number) == Fraction(str(x))
        check(ok, f"a float does not hold the number {number[:25]}: 15 digits at most")
        return x

    return json.loads(text, object_pairs_hook=one, parse_float=num, parse_constant=num)


# What a file, its JSON or the input can raise: each ends in one line of text.
ERRORS = (OSError, ValueError, TypeError, LookupError, AttributeError, ArithmeticError)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 analyze.py INPUT.json")
    try:
        result = analyze(load(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (*ERRORS, RecursionError) as error:  # JSON nested deeper than Python reads.
        sys.exit(f"Input error: {error}")
